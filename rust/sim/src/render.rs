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
    for (i, px) in buffer.make_mut_slice().iter_mut().enumerate() {
        let (x, y) = ((i as u32 % side) / zoom, (i as u32 / side) / zoom);
        let on = (lo..hi).contains(&x) && (lo..hi).contains(&y)
            && qr.modules[((y - lo) * qr.n as u32 + (x - lo)) as usize];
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
    RENDERER.with(|r| *r.borrow_mut() = Some(Renderer { ui, window }));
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
    let mut buffer = slint::SharedPixelBuffer::<slint::Rgb8Pixel>::new(width, height);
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
    std::fs::write(path, crate::png::encode(width, height, 3, buffer.as_bytes())).map_err(|e| e.to_string())
}

/// Label of an on-screen button press, consumed by the command loop.
pub fn take_clicked() -> Option<String> {
    crate::QUEUE.with(|q| q.borrow_mut().pop_front())
}
