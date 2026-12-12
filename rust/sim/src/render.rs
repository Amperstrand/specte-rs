//! The Slint adapter. One generic window (ui/app.slint) renders the view model
//! that `specte_model::snapshot_widgets` derives from the spec (template +
//! theme) and the snapshot. Nothing here knows about individual screens: the
//! layout comes from the compiled spec, so a change in spec/ changes the
//! rendering without touching Rust. Another toolkit renders the same data.

use slint::{ComponentHandle, Model, ModelRc, VecModel};
use slint::platform::software_renderer::{MinimalSoftwareWindow, RepaintBufferType};
use slint::platform::{Platform, PlatformError, WindowAdapter};
use specte_model::ScreenWidgets;
use std::cell::RefCell;
use std::rc::Rc;

slint::include_modules!();

/// No windowing system: frames are rendered on demand into a pixel buffer.
struct Headless {
    window: Rc<MinimalSoftwareWindow>,
}

impl Platform for Headless {
    fn create_window_adapter(&self) -> Result<Rc<dyn WindowAdapter>, PlatformError> {
        Ok(self.window.clone())
    }
}

pub struct Renderer {
    ui: DeviceWindow,
    window: Rc<MinimalSoftwareWindow>,
}

thread_local! {
    static RENDERER: RefCell<Option<Renderer>> = const { RefCell::new(None) };
    /// where a reading of a pointer on the window goes: `Some` is where the finger is,
    /// `None` that it left
    static FINGER: RefCell<Option<Box<dyn FnMut(Option<(f32, f32)>)>>> = const { RefCell::new(None) };
}

/// Where the readings of a pointer on the window go (`finger-down`, `finger-move`,
/// `finger-up` of ui/app.slint): through the gesture of the board. Called on the thread the
/// window is drawn on, from inside the event of the pointer.
pub fn set_finger(take: impl FnMut(Option<(f32, f32)>) + 'static) {
    FINGER.with(|f| *f.borrow_mut() = Some(Box::new(take)));
}

fn finger_is(reading: Option<(f32, f32)>) {
    FINGER.with(|f| {
        if let Some(take) = f.borrow_mut().as_mut() {
            take(reading);
        }
    });
}

fn color(hex: &str) -> slint::Color {
    let n = |i: usize| u32::from_str_radix(hex.get(i..i + 2).unwrap_or("00"), 16).unwrap_or(0) as u8;
    match hex.as_bytes() {
        [b'#', r1, r2, g1, g2, b1, b2, ..] if r1.is_ascii_hexdigit() && g2.is_ascii_hexdigit() && b2.is_ascii_hexdigit() => {
            let _ = (r2, g1, b1);
            slint::Color::from_rgb_u8(n(1), n(3), n(5))
        }
        _ => slint::Color::from_rgb_u8(0, 0, 0),
    }
}

fn rgb(hex: &str) -> slint::Rgb8Pixel {
    let n = |i: usize| u32::from_str_radix(hex.get(i..i + 2).unwrap_or("00"), 16).unwrap_or(0) as u8;
    slint::Rgb8Pixel::new(n(1), n(3), n(5))
}

/// The modules of a QR code as a square of whole pixels: `zoom` px per module, the quiet zone
/// around the code in the card colour.
fn qr_image(qr: &specte_model::QrVm) -> slint::SharedPixelBuffer<slint::Rgb8Pixel> {
    let (side, zoom) = (qr.ms.max(0) as u32, qr.zoom.max(1) as u32);
    let mut buffer = slint::SharedPixelBuffer::<slint::Rgb8Pixel>::new(side, side);
    let (card, dark) = (rgb(&qr.card), rgb(&qr.module));
    let (lo, hi) = (qr.quiet as u32, qr.quiet as u32 + qr.n as u32);
    // the space "Toggle transcribe" leaves around every module (see the renderer of the board)
    let inset = (qr.spacing.max(0) as u32).min(zoom / 2);
    for (i, px) in buffer.make_mut_slice().iter_mut().enumerate() {
        let (px_x, px_y) = (i as u32 % side, i as u32 / side);
        let (x, y) = (px_x / zoom, px_y / zoom);
        let apart = px_x % zoom < inset || px_y % zoom < inset || px_x % zoom >= zoom - inset || px_y % zoom >= zoom - inset;
        let on = (lo..hi).contains(&x) && (lo..hi).contains(&y)
            && qr.modules[((y - lo) * qr.n as u32 + (x - lo)) as usize]
            && !(inset > 0 && apart);
        *px = if on { dark } else { card };
    }
    buffer
}

/// Must run on the main thread (Slint requires it).
pub fn init(width: u32, height: u32) {
    let window = MinimalSoftwareWindow::new(RepaintBufferType::NewBuffer);
    window.set_size(slint::LogicalSize::new(width as f32, height as f32));
    slint::platform::set_platform(Box::new(Headless { window: window.clone() })).expect("Slint platform");
    let ui = DeviceWindow::new().expect("DeviceWindow");
    ui.window().set_size(slint::LogicalSize::new(width as f32, height as f32));
    ui.show().expect("show");
    let weak = ui.as_weak();
    ui.on_button_clicked(move |i| {
        // on-screen buttons act through the same queue as harness clicks
        if let Some(u) = weak.upgrade() {
            if let Some(b) = u.get_buttons().row_data(i.max(0) as usize) {
                crate::QUEUE.with(|q| q.borrow_mut().push_back(b.text.to_string()));
            }
        }
    });
    let weak = ui.as_weak();
    ui.on_switch_clicked(move |i| {
        // a tap on a switch repeats the toggle row of its state, through the same queue
        if let Some(u) = weak.upgrade() {
            if let Some(sw) = u.get_switches().row_data(i.max(0) as usize) {
                crate::QUEUE.with(|q| q.borrow_mut().push_back(sw.action.to_string()));
            }
        }
    });
    let weak = ui.as_weak();
    ui.on_key_clicked(move |i| {
        // a keypad tap queues the key as the harness names it: the value of a `digits` (a digit) or `key` command
        if let Some(u) = weak.upgrade() {
            if let Some(k) = u.get_keys().row_data(i.max(0) as usize) {
                crate::QUEUE.with(|q| q.borrow_mut().push_back(k.key.to_string()));
            }
        }
    });
    ui.on_finger_down(move |x, y| finger_is(Some((x, y))));
    ui.on_finger_move(move |x, y| finger_is(Some((x, y))));
    ui.on_finger_up(move || finger_is(None));
    RENDERER.with(|r| *r.borrow_mut() = Some(Renderer { ui, window }));
}

/// A pointer comes down on the window at (`x`, `from`), goes straight to (`x`, `to`) and
/// leaves: the three events of a drag, as a windowing system brings them.
pub fn drag_on_window(x: f32, from: f32, to: f32) {
    let window = RENDERER.with(|r| r.borrow().as_ref().map(|r| r.window.clone())).expect("the renderer");
    // not borrowed from here on: what the drag moves draws through the renderer again
    use slint::platform::PointerEventButton;
    use slint::platform::WindowEvent;
    let (button, at) = (PointerEventButton::Left, slint::LogicalPosition::new(x, from));
    window.dispatch_event(WindowEvent::PointerPressed { position: at, button });
    window.dispatch_event(WindowEvent::PointerMoved { position: slint::LogicalPosition::new(x, to) });
    window.dispatch_event(WindowEvent::PointerReleased { position: slint::LogicalPosition::new(x, to), button });
}

pub fn show(vm: &ScreenWidgets, width: u32, height: u32) {
    let labels: Vec<Lbl> = vm.labels.iter().map(|l| Lbl {
        x: l.x as f32, y: l.y as f32, w: l.w as f32, h: l.h as f32,
        text: l.text.clone().into(), size: l.size as f32, color: color(&l.color),
        center: l.center, wrap: l.wrap, char_wrap: l.char_wrap, opacity: l.opacity as f32 / 100.0,
    }).collect();
    let buttons: Vec<Btn> = vm.buttons.iter().map(|b| Btn {
        x: b.x as f32, y: b.y as f32, w: b.w as f32, h: b.h as f32,
        text: b.text.clone().into(), color: color(&b.color), text_color: color(&b.text_color), enabled: b.enabled,
    }).collect();
    let switches: Vec<Sw> = vm.switches.iter().map(|sw| Sw {
        x: sw.x as f32, y: sw.y as f32, w: sw.w as f32, h: sw.h as f32,
        is_on: sw.on, track: color(&sw.track), track_on: color(&sw.track_on), knob: color(&sw.knob),
        action: sw.action.clone().into(),
    }).collect();
    let areas: Vec<Ta> = vm.areas.iter().map(|ta| Ta {
        x: ta.x as f32, y: ta.y as f32, w: ta.w as f32, h: ta.h as f32,
        text: ta.text.clone().into(), size: ta.size as f32, color: color(&ta.color), spacing: ta.spacing as f32,
    }).collect();
    let keys: Vec<PadKey> = vm.keys.iter().map(|k| PadKey {
        x: k.x as f32, y: k.y as f32, w: k.w as f32, h: k.h as f32,
        key: k.key.clone().into(), text: k.text.clone().into(), size: k.size as f32, color: color(&k.color), text_color: color(&k.text_color),
    }).collect();
    let qrs: Vec<Qr> = vm.qrs.iter().map(|qr| Qr {
        x: qr.x as f32, y: qr.y as f32, w: qr.w as f32, h: qr.h as f32,
        card: color(&qr.card), radius: qr.radius as f32,
        mx: qr.mx as f32, my: qr.my as f32, ms: qr.ms as f32,
        image: slint::Image::from_rgb8(qr_image(qr)),
    }).collect();
    let arcs: Vec<Spinner> = vm.arcs.iter().map(|a| Spinner {
        x: a.x as f32, y: a.y as f32, w: a.w as f32, h: a.h as f32,
        width: a.width as f32, color: color(&a.color), track: color(&a.track),
    }).collect();
    let mboxes: Vec<Mbox> = vm.mboxes.iter().map(|m| Mbox {
        x: m.x as f32, y: m.y as f32, w: m.w as f32, h: m.h as f32,
        text: m.text.clone().into(), size: m.size as f32, color: color(&m.color), panel: color(&m.panel),
        radius: m.radius as f32, overlay: m.overlay as f32 / 100.0,
    }).collect();
    let pages: Vec<Page> = vm.pages.iter().map(|p| Page {
        x: p.x as f32, y: p.y as f32, w: p.w as f32, h: p.h as f32,
        rows: ModelRc::new(VecModel::from(p.rows.iter().map(|r| PageRow {
            text: r.text.clone().into(), warning: r.warning,
        }).collect::<Vec<_>>())),
        first: p.first as i32, shown: p.shown as i32, size: p.size as f32, line_h: p.line_h as f32,
        color: color(&p.color), warned: color(&p.warned), thumb: color(&p.thumb),
    }).collect();
    RENDERER.with(|r| {
        if let Some(r) = r.borrow_mut().as_mut() {
            r.ui.set_bg(color(&vm.background));
            r.ui.set_topbar(color(&vm.topbar));
            r.ui.set_labels(ModelRc::new(VecModel::from(labels)));
            r.ui.set_buttons(ModelRc::new(VecModel::from(buttons)));
            r.ui.set_switches(ModelRc::new(VecModel::from(switches)));
            r.ui.set_areas(ModelRc::new(VecModel::from(areas)));
            r.ui.set_keys(ModelRc::new(VecModel::from(keys)));
            r.ui.set_qrs(ModelRc::new(VecModel::from(qrs)));
            r.ui.set_arcs(ModelRc::new(VecModel::from(arcs)));
            r.ui.set_mboxes(ModelRc::new(VecModel::from(mboxes)));
            r.ui.set_pages(ModelRc::new(VecModel::from(pages)));
            r.window.set_size(slint::LogicalSize::new(width as f32, height as f32));
            r.window.request_redraw();
            slint::platform::update_timers_and_animations();
            if std::env::var_os("SPECTE_DEBUG_VM").is_some() {
                let n = r.ui.get_labels().row_count();
                eprintln!("[slint] labels in model: {n} buttons: {} first={:?} size={:?}", r.ui.get_buttons().row_count(),
                    r.ui.get_labels().row_data(0).map(|l| (l.x, l.y, l.w, l.h, l.size, l.text.to_string())),
                    r.window.size());
            }
        }
    });
}

/// PNG screenshot of the current frame.
pub fn screenshot(path: &str, width: u32, height: u32) -> Result<(), String> {
    let mut drawn = false;
    let buffer = frame(width, height)?;
    let file = crate::png::encode(width, height, buffer.as_bytes()).map_err(|e| e.to_string())?;
    std::fs::write(path, file).map_err(|e| e.to_string())
}

/// The current frame, rendered on demand into a pixel buffer (what `screenshot` writes).
pub fn frame(width: u32, height: u32) -> Result<slint::SharedPixelBuffer<slint::Rgb8Pixel>, String> {
    let mut buffer = slint::SharedPixelBuffer::<slint::Rgb8Pixel>::new(width, height);
    let mut drawn = false;
    RENDERER.with(|r| {
        if let Some(r) = r.borrow_mut().as_mut() {
            r.window.request_redraw();
            drawn = r.window.draw_if_needed(|renderer| {
                renderer.render(buffer.make_mut_slice(), width as usize);
            });
        }
    });
    if !drawn {
        return Err("renderer not initialised or nothing to draw".into());
    }
    Ok(buffer)
}

/// Label of an on-screen button press, consumed by the command loop.
pub fn take_clicked() -> Option<String> {
    crate::QUEUE.with(|q| q.borrow_mut().pop_front())
}

#[cfg(test)]
mod render_tests {
    use super::*;
    use specte_model::{Model, Spec, Var};

    fn rgb(frame: &slint::SharedPixelBuffer<slint::Rgb8Pixel>, x: usize, y: usize) -> [u8; 3] {
        let p = frame.as_bytes();
        let i = (y * frame.width() as usize + x) * 3;
        [p[i], p[i + 1], p[i + 2]]
    }

    fn hex(s: &str) -> [u8; 3] {
        [u8::from_str_radix(&s[1..3], 16).unwrap(), u8::from_str_radix(&s[3..5], 16).unwrap(), u8::from_str_radix(&s[5..7], 16).unwrap()]
    }

    /// A drawn colour against its theme colour: the software renderer blends at 8 bit per channel.
    fn near(a: [u8; 3], b: [u8; 3]) -> bool {
        a.iter().zip(b).all(|(x, y)| x.abs_diff(y) <= 3)
    }

    #[test]
    fn draws_the_spinner_the_exit_dialog_and_the_thumb_of_a_page() {
        // the two widget types the window lacked: the arc of the progress screen (progress.py:19:
        // angles 0 to 30, a box of 200 centred 150 px above the middle) and the message box of the
        // exit dialog (mnemonic.py:359: the screen under it darkened by half; mnemonic.py:380-387)
        let theme = Spec::load().theme["colors"].clone();
        let (w, h) = (480u32, 800u32);
        std::fs::create_dir_all("build/render-test").expect("build dir");
        init(w, h);
        let background = hex(theme["background"].as_str().unwrap());
        let surface = hex(theme["button"].as_str().unwrap());
        let text = hex(theme["text"].as_str().unwrap());
        for state in ["progress.card_wait", "modal.mnemonic_exit"] {
            let spec = Spec::load();
            let mut vars = std::collections::BTreeMap::new();
            vars.insert("network".to_string(), Var::Str("regtest".into()));
            let mut model = Model::new(spec, state, vars);
            let vm = specte_model::snapshot_widgets(&model.spec, &model, &model.snapshot());
            show(&vm, w, h);
            let path = format!("build/render-test/{}.png", state.replace('.', "_"));
            screenshot(&path, w, h).expect("screenshot");
            let frame = frame(w, h).expect("frame");
            if state.starts_with("progress") {
                // the ring at the left of the box is the track, the segment at its right the text
                // colour, the middle of the box the background
                assert!(near(rgb(&frame, 150, 250), surface), "ring {:?}", rgb(&frame, 150, 250));
                assert!(near(rgb(&frame, 328, 234), text), "segment {:?}", rgb(&frame, 328, 234));
                assert!(near(rgb(&frame, 240, 250), background), "middle {:?}", rgb(&frame, 240, 250));
            } else {
                // the screen around the box is the background darkened by half, the box is the
                // surface colour, and its buttons lie in a row under the text
                let dim = background.map(|c| c / 2);
                assert!(near(rgb(&frame, 240, 100), dim), "overlay {:?} against {:?}", rgb(&frame, 240, 100), dim);
                assert!(near(rgb(&frame, 60, 300), surface), "panel {:?}", rgb(&frame, 60, 300));
                assert_eq!(vm.buttons.len(), 2);
                assert!(vm.buttons[1].x > vm.buttons[0].x && vm.buttons[1].y == vm.buttons[0].y);
            }
        }

        // the page of a review longer than its box: the rows of the window inside the box,
        // and the thumb beside it, which says where the window is (the thumb stood inside
        // what the box clips, and was never drawn)
        let spec = Spec::load();
        let thumb = hex(spec.theme["colors"]["text_secondary"].as_str().unwrap());
        let mut vars = std::collections::BTreeMap::new();
        vars.insert("network".to_string(), Var::Str("regtest".into()));
        vars.insert("inputs summary".to_string(), Var::Str("0.10000000 tBTC\nfrom \"Default\"".into()));
        vars.insert("page lines".to_string(), Var::List((0..29).map(|at| format!("{at}: 0.10000000 tBTC to")).collect()));
        vars.insert("page2 lines".to_string(), Var::List(Vec::new()));
        let mut model = Model::new(spec, "tx.confirm", vars);
        let vm = specte_model::snapshot_widgets(&model.spec, &model, &model.snapshot());
        let page = vm.pages[0].clone();
        assert!(page.rows.len() > page.shown && page.shown > 0, "{} rows, {} shown", page.rows.len(), page.shown);
        show(&vm, w, h);
        screenshot("build/render-test/tx_confirm.png", w, h).expect("screenshot");
        let pixels = frame(w, h).expect("frame");
        let (x, top, bottom) = (page.x as usize + page.w as usize + 11, page.y as usize, page.y as usize + page.h as usize - 10);
        assert!(near(rgb(&pixels, x, top + 10), thumb), "the thumb at the top of its way: {:?}", rgb(&pixels, x, top + 10));
        assert!(near(rgb(&pixels, x - 8, top + 10), background), "the page's background between the rows and the thumb: {:?}", rgb(&pixels, x - 8, top + 10));
        assert!(!near(rgb(&pixels, x, bottom), thumb), "the thumb is not at the bottom while the window is at the top");
        // the window at the end of the page: the thumb at the bottom of its way
        assert!(model.scroll(page.rows.len() as i64), "the page scrolls to its end");
        let vm = specte_model::snapshot_widgets(&model.spec, &model, &model.snapshot());
        show(&vm, w, h);
        screenshot("build/render-test/tx_confirm_end.png", w, h).expect("screenshot");
        let pixels = frame(w, h).expect("frame");
        assert!(near(rgb(&pixels, x, bottom), thumb), "the thumb at the bottom of its way: {:?}", rgb(&pixels, x, bottom));
        assert!(!near(rgb(&pixels, x, top + 10), thumb), "the thumb left the top of its way");

        // a drag of the mouse on the page of the window: the pointer of the window goes
        // through the gesture of the board, and the page follows it a row for a row. The
        // renderer of a process is one, so this is checked here and not in a test of its own.
        let mut app = crate::App {
            model,
            seq: 0,
            gui: std::sync::Mutex::new(None),
            render: true,
            width: w,
            height: h,
            gesture: crate::Gesture::new(),
            stepped: None,
        };
        while app.model.scroll(-1) {}
        let held = std::sync::Arc::new(std::sync::Mutex::new(app));
        let of = held.clone();
        set_finger(move |reading| crate::finger(&of, reading));
        let shown = |held: &std::sync::Arc<std::sync::Mutex<crate::App>>| {
            let a = held.lock().unwrap();
            specte_model::snapshot_widgets(&a.model.spec, &a.model, &a.model.snapshot()).pages.remove(0)
        };
        let (page, rows) = (shown(&held), page.rows.len());
        let (drag_x, drag_y) = ((page.x + page.w / 2) as f32, (page.y + page.h / 2) as f32);
        assert_eq!(page.first, 0, "the page at its top");
        let line = page.line_h as f32;
        // two rows down the page in one drag, read from the frame: the thumb left the top
        drag_on_window(drag_x, drag_y, drag_y - 2.0 * line);
        assert_eq!(shown(&held).first, 2, "two rows for two rows of the way");
        let pixels = frame(w, h).expect("frame");
        assert!(!near(rgb(&pixels, x, top + 10), thumb), "the thumb left the top of its way: {:?}", rgb(&pixels, x, top + 10));
        assert_eq!(rows, shown(&held).rows.len(), "the page is the same page");
        // a drag up the page: half a row moves nothing, a row brings a row back
        drag_on_window(drag_x, drag_y, drag_y + line / 2.0);
        assert_eq!(shown(&held).first, 2, "half a row of the way is no row");
        drag_on_window(drag_x, drag_y, drag_y + line * 1.5);
        assert_eq!(shown(&held).first, 1, "the half row before and this one and a half");
        // far past the top of the page: the page stays at it
        drag_on_window(drag_x, drag_y, drag_y + 400.0);
        assert_eq!(shown(&held).first, 0, "never above the first row");

        let bands = |pixels: &slint::SharedPixelBuffer<slint::Rgb8Pixel>, y_lo: usize, y_hi: usize| {
            let mut out = Vec::new();
            let mut open: Option<usize> = None;
            for y in y_lo..y_hi {
                let lit = (20..460).any(|x| !near(rgb(pixels, x, y), background));
                match (lit, open) {
                    (true, None) => open = Some(y),
                    (false, Some(start)) => {
                        out.push((start, y));
                        open = None;
                    }
                    _ => {}
                }
            }
            if let Some(start) = open {
                out.push((start, y_hi));
            }
            out
        };

        let mut vars = std::collections::BTreeMap::new();
        vars.insert("network".to_string(), Var::Str("regtest".into()));
        vars.insert("file".to_string(), Var::Str("sparrow.signed.73c5da0a.psbt".into()));
        let model = Model::new(Spec::load(), "prompt.sd_saved", vars);
        let vm = specte_model::snapshot_widgets(&model.spec, &model, &model.snapshot());
        show(&vm, w, h);
        screenshot("build/render-test/prompt_sd_saved.png", w, h).expect("screenshot");
        let pixels = frame(w, h).expect("frame");
        let sd_bands = bands(&pixels, 10, 340);
        assert_eq!(sd_bands.len(), 4, "title + 3 separated message bands: {sd_bands:?}");
        assert!(sd_bands[0].1 <= 60, "title ends above message box: {sd_bands:?}");
        assert!(sd_bands[1].0 >= 100, "two leading blank lines before first line: {sd_bands:?}");
        assert!(sd_bands[2].0 - sd_bands[1].1 >= 20, "blank line before filename: {sd_bands:?}");
        assert!(sd_bands[3].0 - sd_bands[2].1 >= 20, "blank line before question: {sd_bands:?}");

        let mut vars = std::collections::BTreeMap::new();
        vars.insert("network".to_string(), Var::Str("regtest".into()));
        vars.insert("file".to_string(), Var::Str("73c5da0a-84h-1h-0h.txt".into()));
        let model = Model::new(Spec::load(), "alert.xpub_saved", vars);
        let vm = specte_model::snapshot_widgets(&model.spec, &model, &model.snapshot());
        show(&vm, w, h);
        let pixels = frame(w, h).expect("frame");
        let xpub_bands = bands(&pixels, 10, 260);
        assert_eq!(xpub_bands.len(), 3, "title + 2 separated message bands: {xpub_bands:?}");
        assert!(xpub_bands[0].1 <= 60, "title ends above message box: {xpub_bands:?}");
        assert!(xpub_bands[1].0 >= 60, "message starts at or below its box top: {xpub_bands:?}");
        assert!(xpub_bands[2].0 - xpub_bands[1].1 >= 20, "blank line between message lines: {xpub_bands:?}");
    }
}
