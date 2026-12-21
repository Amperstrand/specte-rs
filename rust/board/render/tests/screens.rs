//! The screens of the port, drawn on the host and looked at. Pixels are asserted in the tests
//! below, and the pictures are written out to be seen: one file per test, and one sheet holding
//! every state of the spec.
//! `SPECTE_RENDER_OUT` names the directory (a folder in the system's temporary directory
//! otherwise).

use std::collections::BTreeMap;
use std::path::PathBuf;

use embedded_graphics::geometry::{Dimensions, Point, Size};
use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use embedded_graphics::prelude::DrawTarget;
use embedded_graphics::primitives::Rectangle;
use embedded_graphics::Pixel;
use specte_model::{
    snapshot_widgets, Action, HoldVm, MemoryCard, Model, ScreenWidgets, Spec, Storage, Var,
};
use specte_render::{draw, parse_color, present, Canvas, HOLD_LINE, TOP_BAR};

const W: u32 = 480;
const H: u32 = 800;

const BACKGROUND: Rgb888 = Rgb888::new(0x19, 0x24, 0x32);
const BUTTON: Rgb888 = Rgb888::new(0x50, 0x60, 0x72);
const TEXT: Rgb888 = Rgb888::new(0xEE, 0xEE, 0xEE);
const NOTE: Rgb888 = Rgb888::new(0x8B, 0x9A, 0xA5);

/// The variables a model is started with in these tests: the network.
fn vars() -> BTreeMap<String, Var> {
    BTreeMap::from([("network".to_string(), Var::Str("regtest".into()))])
}

/// A drawn screen: the model's view model and its pixels.
struct Picture {
    state: String,
    vm: ScreenWidgets,
    pixels: Vec<Rgb888>,
}

/// The model in `state`, after `steps` of the harness (`click:Next`, `digits:12`), drawn.
fn picture(state: &str, steps: &[&str]) -> Picture {
    picture_with(state, steps, &[])
}

/// The same, with variables of the model set first (what a wallet would have put there).
fn picture_with(state: &str, steps: &[&str], variables: &[(&str, &str)]) -> Picture {
    let mut vars = vars();
    for (key, value) in variables {
        vars.insert((*key).to_string(), Var::Str((*value).to_string()));
    }
    let mut model = Model::new(Spec::load(), state, vars);
    for step in steps {
        let (kind, value) = step.split_once(':').unwrap_or((step, ""));
        let action = match kind {
            "click" => Action::Click(value.into()),
            "pin" => Action::Pin(value.into()),
            "digits" => Action::Digits(value.into()),
            "key" => Action::Key(value.into()),
            "type" => Action::Text(value.into()),
            other => panic!("no step {other}"),
        };
        model.act(&action).unwrap_or_else(|e| panic!("{step}: {e}"));
    }
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let pixels = render(&vm);
    Picture {
        state: model.state.clone(),
        vm,
        pixels,
    }
}

fn render(vm: &ScreenWidgets) -> Vec<Rgb888> {
    let mut pixels = vec![Rgb888::BLACK; (W * H) as usize];
    draw(&mut Canvas::new(&mut pixels, Size::new(W, H)).unwrap(), vm);
    pixels
}

impl Picture {
    fn at(&self, x: i32, y: i32) -> Rgb888 {
        self.pixels[y as usize * W as usize + x as usize]
    }

    /// How many pixels in the box `[x0, x1)` by `[y0, y1)` have exactly `color`.
    fn count(&self, color: Rgb888, x0: i32, y0: i32, x1: i32, y1: i32) -> usize {
        (y0..y1)
            .flat_map(|y| (x0..x1).map(move |x| (x, y)))
            .filter(|(x, y)| self.at(*x, *y) == color)
            .count()
    }

    /// The pixels of exactly `color` in the box, as `[left, top, right, bottom]` of them.
    fn extent(
        &self,
        color: Rgb888,
        x0: i32,
        y0: i32,
        x1: i32,
        y1: i32,
    ) -> Option<(i32, i32, i32, i32)> {
        let mut found = (y0..y1)
            .flat_map(|y| (x0..x1).map(move |x| (x, y)))
            .filter(|(x, y)| self.at(*x, *y) == color);
        let (l, t) = found.next()?;
        let mut box_ = (l, t, l, t);
        for (x, y) in found {
            box_.0 = box_.0.min(x);
            box_.1 = box_.1.min(y);
            box_.2 = box_.2.max(x);
            box_.3 = box_.3.max(y);
        }
        Some(box_)
    }
}

fn near(a: Rgb888, b: Rgb888) -> bool {
    [a.r(), a.g(), a.b()]
        .iter()
        .zip([b.r(), b.g(), b.b()])
        .all(|(x, y)| x.abs_diff(y) <= 3)
}

fn out_dir() -> PathBuf {
    std::env::var_os("SPECTE_RENDER_OUT")
        .map(PathBuf::from)
        .unwrap_or_else(|| std::env::temp_dir().join("specte-render"))
}

fn save(name: &str, pixels: &[Rgb888], size: Size) -> PathBuf {
    let dir = out_dir();
    std::fs::create_dir_all(&dir).unwrap();
    let path = dir.join(format!("{name}.png"));
    let mut pixels = pixels.to_vec();
    let canvas = Canvas::new(&mut pixels, size).unwrap();
    let file = specte_render::png::encode(&canvas).unwrap();
    // a picture is a small part of its pixels, also the fullest one: the encoder that wrote
    // these files before stored them as they were, and a page of the review was 1,152,953 bytes
    assert!(
        file.len() * 10 < pixels.len() * 3,
        "{} is {} bytes for {} bytes of pixels",
        path.display(),
        file.len(),
        pixels.len() * 3
    );
    std::fs::write(&path, file).unwrap();
    path
}

#[test]
fn the_first_screen_of_a_new_device() {
    let p = picture("boot", &[]);
    assert_eq!(p.state, "pin.setup.choose");
    assert_eq!(
        (
            p.vm.template.as_str(),
            p.vm.background.as_str(),
            p.vm.topbar.as_str()
        ),
        ("pin", "#192432", "#192432")
    );
    let path = save("first-screen", &p.pixels, Size::new(W, H));
    eprintln!("written {}", path.display());

    // The background and the bar of the network, one colour here, everywhere nothing is drawn.
    assert_eq!(
        (p.at(479, 799), p.at(240, 2), p.at(5, 7), p.at(479, 710)),
        (BACKGROUND, BACKGROUND, BACKGROUND, BACKGROUND)
    );

    // The title: white, inside its box, and white nowhere else, the entry being empty.
    assert!(p.count(Rgb888::WHITE, 20, 20, 460, 51) > 100);
    assert_eq!(
        p.count(Rgb888::WHITE, 0, 0, W as i32, H as i32),
        p.count(Rgb888::WHITE, 20, 20, 460, 51)
    );
    // The note: its own grey, inside its box.
    assert!(p.count(NOTE, 20, 141, 460, 159) > 50);
    assert_eq!(
        p.count(NOTE, 0, 0, W as i32, H as i32),
        p.count(NOTE, 20, 141, 460, 159)
    );

    // The keypad: every key paints its box; a key that sends something shows it in white, the
    // blank cell shows nothing.
    assert_eq!(p.vm.keys.len(), 12);
    for k in &p.vm.keys {
        assert_eq!(p.at(k.x as i32 + 3, k.y as i32 + 3), parse_color(&k.color));
        let shown = p.count(
            TEXT,
            k.x as i32,
            k.y as i32,
            (k.x + k.w) as i32,
            (k.y + k.h) as i32,
        );
        if k.key.is_empty() {
            assert_eq!((shown, k.text.as_str()), (0, ""), "the blank cell");
        } else {
            assert!(shown > 0, "key {:?} shows nothing", k.key);
        }
    }

    // Next: its box in the button colour, rounded at the corners, its text in white.
    let next = &p.vm.buttons[0];
    assert_eq!(
        (next.x, next.y, next.w, next.h, next.text.as_str()),
        (20, 700, 440, 70, "Next")
    );
    assert_eq!(p.at(24, 704), BUTTON);
    assert_eq!(
        (p.at(20, 700), p.at(459, 700), p.at(20, 769), p.at(459, 769)),
        (BACKGROUND, BACKGROUND, BACKGROUND, BACKGROUND)
    );
    assert!(p.count(TEXT, 20, 700, 460, 770) > 50);
}

#[test]
fn the_digits_typed_show_as_dots_centred_in_the_entry() {
    let empty = picture("boot", &[]);
    let three = picture("boot", &["digits:1", "digits:2", "digits:3"]);
    let cleared = picture(
        "boot",
        &["digits:1", "digits:2", "digits:3", "key:\u{F00D}"],
    );
    assert_eq!(
        (three.state.as_str(), cleared.state.as_str()),
        ("pin.setup.choose", "pin.setup.choose")
    );
    let entry = (20, 109, 460, 140);
    assert_eq!(
        empty.count(Rgb888::WHITE, entry.0, entry.1, entry.2, entry.3),
        0
    );
    assert_eq!(
        cleared.count(Rgb888::WHITE, entry.0, entry.1, entry.2, entry.3),
        0
    );

    // A dot is 19 px wide at 28 px, 15 px of letter space between two: 87 px for three, centred.
    let (l, t, r, b) = three
        .extent(Rgb888::WHITE, entry.0, entry.1, entry.2, entry.3)
        .expect("the dots");
    assert_eq!((r - l + 1, b - t + 1), (87, 19));
    assert_eq!(l, 196, "left");
    // Each dot is round, around the centre of its line: rows 114 to 132.
    assert_eq!(t, 114);
    let path = save("pin-three-digits", &three.pixels, Size::new(W, H));
    eprintln!("written {}", path.display());
}

#[test]
fn a_button_that_cannot_be_pressed_is_half_transparent() {
    let mut vm = picture("boot", &[]).vm;
    vm.buttons[0].enabled = false;
    let mut pixels = vec![Rgb888::BLACK; (W * H) as usize];
    draw(&mut Canvas::new(&mut pixels, Size::new(W, H)).unwrap(), &vm);
    let half = |under: u8, over: u8| ((under as u32 * 128 + over as u32 * 127 + 127) / 255) as u8;
    let dim = Rgb888::new(half(0x19, 0x50), half(0x24, 0x60), half(0x32, 0x72));
    assert_eq!(pixels[704 * W as usize + 24], dim);
}

#[test]
fn the_spinner_and_the_exit_dialog_where_the_simulator_asserts_them() {
    let theme = Spec::load().theme["colors"].clone();
    let (background, surface) = (
        parse_color(theme["background"].as_str().unwrap()),
        parse_color(theme["button"].as_str().unwrap()),
    );
    let spinner = picture("progress.card_wait", &[]);
    save("spinner", &spinner.pixels, Size::new(W, H));
    let arc = &spinner.vm.arcs[0];
    let (track, segment) = (parse_color(&arc.track), parse_color(&arc.color));
    assert_eq!(
        (arc.x, arc.y, arc.w, arc.h),
        (140, 150, 200, 200),
        "a box of 200, centred 150 px above the middle"
    );
    // The ring at the left of its box is the track, the segment at its right in its own colour,
    // the middle of the box the background.
    assert!(
        near(spinner.at(150, 250), track),
        "ring {:?}",
        spinner.at(150, 250)
    );
    assert_eq!(spinner.at(328, 234), segment, "segment");
    assert_eq!(spinner.at(240, 250), background, "middle");
    // The segment is the short stroke just above three o'clock: the ring below three o'clock
    // and further up is the track, and no line runs from the middle out.
    assert!(
        near(spinner.at(328, 266), track),
        "below three o'clock {:?}",
        spinner.at(328, 266)
    );
    assert!(
        near(spinner.at(304, 184), track),
        "further up {:?}",
        spinner.at(304, 184)
    );
    assert_eq!(spinner.at(285, 250), background, "no spoke");

    let dialog = picture("modal.mnemonic_exit", &[]);
    save("exit-dialog", &dialog.pixels, Size::new(W, H));
    // The screen around the box is the background darkened by half; the box is the surface.
    let dim = |c: u8| ((c as u32 * 128 + 127) / 255) as u8;
    let dimmed = Rgb888::new(
        dim(background.r()),
        dim(background.g()),
        dim(background.b()),
    );
    assert!(
        near(dialog.at(240, 100), dimmed),
        "overlay {:?} against {:?}",
        dialog.at(240, 100),
        dimmed
    );
    assert!(
        near(dialog.at(60, 300), surface),
        "panel {:?}",
        dialog.at(60, 300)
    );
    assert_eq!(dialog.vm.buttons.len(), 2);
}

#[test]
fn a_wrapping_label_stays_inside_its_width() {
    let p = picture("alert.bip85_bytes", &[]);
    // The spec gives a label that wraps no height (the legacy label grows with its text): the
    // text starts at the top of the box and runs down, never outside its width.
    let label =
        p.vm.labels
            .iter()
            .find(|l| l.wrap)
            .expect("a wrapping label");
    assert_eq!(
        (label.h, label.text.as_str()),
        (0, "Only 16-64 bytes can be generated with BIP-85")
    );
    let color = parse_color(&label.color);
    let band = label.y as i32 + 3 * specte_render::line_height(label.size as i32);
    let (l, t, r, b) = p
        .extent(color, 0, label.y as i32, W as i32, band as i32)
        .expect("the label's text");
    assert!(
        l >= label.x as i32 && r < (label.x + label.w) as i32,
        "text from {l} to {r}, box {}..{}",
        label.x,
        label.x + label.w
    );
    // The first line starts in the box's first line: two pixels under its top the 20 px glyphs
    // of a 22 px line begin, and the capitals two pixels lower.
    assert!(
        (label.y as i32 + 2..label.y as i32 + 6).contains(&t),
        "text from {t}, box from {}",
        label.y
    );
    assert!(
        b < label.y as i32 + 2 * specte_render::line_height(label.size as i32),
        "two lines at most: bottom {b}"
    );
    save("wrapped-label", &p.pixels, Size::new(W, H));
}

#[test]
fn a_message_keeps_its_blank_lines_as_the_legacy_draws_them() {
    let lit_rows = |p: &Picture, rows: usize| -> Vec<bool> {
        let label =
            p.vm.labels
                .iter()
                .find(|l| l.wrap)
                .expect("the message label");
        let color = parse_color(&label.color);
        let step = specte_render::line_height(label.size as i32);
        let top = label.y as i32;
        (0..rows)
            .map(|row| {
                let y0 = top + row as i32 * step;
                p.count(
                    color,
                    label.x as i32,
                    y0,
                    (label.x + label.w) as i32,
                    y0 + step,
                ) > 0
            })
            .collect()
    };

    let saved = picture_with(
        "prompt.sd_saved",
        &[],
        &[("file", "sparrow.signed.73c5da0a.psbt")],
    );
    save("prompt-sd-saved", &saved.pixels, Size::new(W, H));
    assert_eq!(
        lit_rows(&saved, 8),
        [false, false, true, false, true, false, true, false],
        "prompt.sd_saved: two leading blank lines and one between each sentence"
    );

    let alert = picture_with("alert.mnemonic_saved", &[], &[("first word", "abandon")]);
    save("alert-mnemonic-saved", &alert.pixels, Size::new(W, H));
    assert_eq!(
        lit_rows(&alert, 6),
        [true, false, true, false, true, false],
        "alert.mnemonic_saved: one blank line around the file name"
    );

    let leading = picture("prompt.card_delete", &[]);
    assert_eq!(
        lit_rows(&leading, 4),
        [false, false, true, false],
        "prompt.card_delete: two leading blank lines before the question"
    );
}

#[test]
fn a_qr_code_and_a_switch() {
    // a screen whose address nothing holds draws no code: the placeholder is not a payload
    assert!(picture("wallet.address", &[]).vm.qrs.is_empty());
    let qr = picture_with(
        "wallet.address",
        &[],
        &[("address", "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk")],
    );
    let code = &qr.vm.qrs[0];
    save("qr-code", &qr.pixels, Size::new(W, H));
    // The card in its colour around the code, and both kinds of modules inside it.
    assert_eq!(
        qr.at(code.x as i32 + 4, code.y as i32 + 4),
        parse_color(&code.card)
    );
    let dark = qr.count(
        parse_color(&code.module),
        code.mx as i32,
        code.my as i32,
        (code.mx + code.ms) as i32,
        (code.my + code.ms) as i32,
    );
    assert!(
        dark > 0 && dark < (code.ms * code.ms) as usize,
        "{dark} dark pixels"
    );

    let on = picture("host.settings.qr", &[]);
    save("switches", &on.pixels, Size::new(W, H));
    for s in &on.vm.switches {
        // The track shows at the end the knob is not.
        let track = parse_color(if s.on { &s.track_on } else { &s.track });
        let free_end = if s.on { s.x + 2 } else { s.x + s.w - 3 };
        assert_eq!(on.at(free_end as i32, (s.y + s.h / 2) as i32), track);
        let knob_x = if s.on {
            s.x + s.w - s.h / 2
        } else {
            s.x + s.h / 2
        };
        assert_eq!(
            on.at(knob_x as i32, (s.y + s.h / 2) as i32),
            parse_color(&s.knob)
        );
        // The knob stays in the box: the row under the box, across the knob, is the screen.
        let knob = if s.on {
            s.x + s.w - s.h..s.x + s.w
        } else {
            s.x..s.x + s.h
        };
        for y in [s.y as i32 - 1, (s.y + s.h) as i32] {
            let drawn = knob
                .clone()
                .filter(|x| on.at(*x as i32, y) != parse_color(&on.vm.background))
                .count();
            assert_eq!(
                drawn, 0,
                "the switch at ({}, {}) draws on row {y}",
                s.x, s.y
            );
        }
    }
}

/// A panel that keeps what it is given.
#[derive(Default)]
struct Panel(Vec<Rgb888>);

impl DrawTarget for Panel {
    type Color = Rgb888;
    type Error = ();

    fn draw_iter<I>(&mut self, pixels: I) -> Result<(), ()>
    where
        I: IntoIterator<Item = Pixel<Rgb888>>,
    {
        self.0.extend(pixels.into_iter().map(|Pixel(_, c)| c));
        Ok(())
    }
}

impl Dimensions for Panel {
    fn bounding_box(&self) -> Rectangle {
        Rectangle::new(Point::zero(), Size::new(W, H))
    }
}

/// The screens of a code draw their title and their note, as the legacy does (#198): on a
/// `QRWithSD` the title stands at the top, the note under it, and the code and its message
/// follow the note by the height of it; the buttons are where the legacy puts them.
#[test]
fn a_screen_of_a_code_draws_its_title_and_its_note() {
    const WIF: &str = "L5ZHSrU5auKHKJuK4KnyJM85gERCxjRnBTBe7ZTBdFmSCUjPNArr";
    let wif = picture_with(
        "bip85.wif",
        &[],
        &[("bip85 value", WIF), ("qr_message", WIF)],
    );
    let path = save("code-with-note", &wif.pixels, Size::new(W, H));
    let white = parse_color("#FFFFFF");
    assert!(wif.count(white, 20, 20, 460, 51) > 0, "the title is drawn");
    assert!(wif.count(NOTE, 20, 56, 460, 74) > 0, "the note is drawn");
    let code = &wif.vm.qrs[0];
    // the code follows the note: its box is 80 px down, the note is 18 px and 5 px under it
    assert_eq!((code.y, code.h), (103, 350));
    assert!(
        wif.count(
            parse_color(&code.module),
            code.mx as i32,
            code.my as i32,
            (code.mx + code.ms) as i32,
            (code.my + code.ms) as i32
        ) > 0
    );
    // the message under the code, and the buttons: the save over the close
    let labels: Vec<(i32, &str)> = wif
        .vm
        .labels
        .iter()
        .map(|l| (l.y as i32, l.text.as_str()))
        .collect();
    assert_eq!(
        labels,
        [(20, "Derived private key"), (56, "index: 0"), (473, WIF)]
    );
    let buttons: Vec<(i32, &str)> = wif
        .vm
        .buttons
        .iter()
        .map(|b| (b.y as i32, b.text.as_str()))
        .collect();
    assert_eq!(buttons, [(610, "Save to SD card"), (700, "Close")]);
    // a QRAlert without "Toggle transcribe": Close alone, at the bottom, not in the box of the transcribe button
    let alert = picture_with(
        "wallet.export.qr",
        &[],
        &[("wallet.name", "Default"), ("qr_message", "{}")],
    );
    save("code-without-note", &alert.pixels, Size::new(W, H));
    let buttons: Vec<(i32, &str)> = alert
        .vm
        .buttons
        .iter()
        .map(|b| (b.y as i32, b.text.as_str()))
        .collect();
    assert_eq!(buttons, [(700, "Close")]);
    assert_eq!(
        (alert.vm.qrs[0].y, alert.vm.qrs[0].x, alert.vm.qrs[0].w),
        (80, 65, 350)
    );
    assert!(
        alert.count(NOTE, 20, 56, 460, 74) == 0,
        "no note on this one"
    );
    assert!(path.ends_with("code-with-note.png"));
}

/// "Toggle transcribe" sets the modules of the code apart, as the legacy does
/// (src/gui/screens/qralert.py:28-29: the border of the code grows to 3 px): every dark module
/// is drawn that much smaller on every side, in the same box, and nothing else moves.
#[test]
fn toggle_transcribe_sets_the_modules_apart() {
    const DIGITS: &str = "000000000000000000000000000000000000000000000003";
    let plain = picture_with("qr.mnemonic", &[], &[("qr_message", DIGITS)]);
    let spaced = picture_with(
        "qr.mnemonic",
        &["click:Toggle transcribe"],
        &[("qr_message", DIGITS)],
    );
    save("code-transcribe", &spaced.pixels, Size::new(W, H));
    let (a, b) = (&plain.vm.qrs[0], &spaced.vm.qrs[0]);
    assert_eq!((a.spacing, b.spacing), (0, 3));
    assert_eq!(
        (a.x, a.y, a.w, a.h, a.mx, a.my, a.ms, a.zoom),
        (b.x, b.y, b.w, b.h, b.mx, b.my, b.ms, b.zoom)
    );
    assert_eq!(a.modules, b.modules);
    let dark = |p: &Picture, q: &specte_model::QrVm| {
        p.count(
            parse_color(&q.module),
            q.mx as i32,
            q.my as i32,
            (q.mx + q.ms) as i32,
            (q.my + q.ms) as i32,
        )
    };
    let (whole, apart) = (dark(&plain, a), dark(&spaced, b));
    assert!(
        apart > 0 && apart < whole / 2,
        "{apart} dark pixels apart, {whole} whole"
    );
    // the labels and the buttons are where they were
    let same = |p: &Picture| {
        let labels =
            p.vm.labels
                .iter()
                .map(|l| (l.x, l.y, l.w, l.h, l.text.clone()))
                .collect::<Vec<_>>();
        let buttons =
            p.vm.buttons
                .iter()
                .map(|b| (b.x, b.y, b.w, b.h, b.text.clone()))
                .collect::<Vec<_>>();
        (labels, buttons)
    };
    assert_eq!(same(&plain), same(&spaced));
}

#[test]
fn present_hands_the_panel_every_pixel_in_its_order() {
    let p = picture("boot", &[]);
    let mut copy = p.pixels.clone();
    let canvas = Canvas::new(&mut copy, Size::new(W, H)).unwrap();
    let mut panel = Panel::default();
    present(&canvas, &mut panel).unwrap();
    assert_eq!(panel.0.len(), (W * H) as usize);
    assert_eq!(panel.0, p.pixels);
    // A canvas over too few pixels is refused, not drawn past its end.
    let mut short = vec![Rgb888::BLACK; 7];
    assert!(Canvas::new(&mut short, Size::new(4, 2)).is_none());
}

#[test]
fn every_state_of_the_spec_draws_into_one_sheet() {
    let states: Vec<String> = Spec::load().states.keys().cloned().collect();
    let (cols, tile) = (12u32, Size::new(W / 4, H / 4));
    let rows = (states.len() as u32).div_ceil(cols);
    let mut pixels = vec![Rgb888::BLACK; (cols * tile.width * rows * tile.height) as usize];
    let (mut seen, mut bars) = (Vec::new(), 0);
    {
        let mut sheet = Canvas::new(
            &mut pixels,
            Size::new(cols * tile.width, rows * tile.height),
        )
        .unwrap();
        for (i, state) in states.iter().enumerate() {
            let p = picture(state, &[]);
            seen.push(p.state.clone());
            // Where the spec gives a screen a network bar, it is the bar's colour for its height
            // and the screen's colour from there on.
            if p.vm.topbar != p.vm.background && p.vm.mboxes.is_empty() {
                bars += 1;
                let (bar, rest) = (parse_color(&p.vm.topbar), parse_color(&p.vm.background));
                assert!(
                    (0..TOP_BAR as i32).all(|y| p.at(240, y) == bar),
                    "{}: bar",
                    p.state
                );
                assert_eq!(
                    p.at(240, TOP_BAR as i32),
                    rest,
                    "{}: below the bar",
                    p.state
                );
            }
            let (ox, oy) = (
                (i as u32 % cols) * tile.width,
                (i as u32 / cols) * tile.height,
            );
            for y in 0..tile.height {
                for x in 0..tile.width {
                    let c = p.at((x * 4) as i32, (y * 4) as i32);
                    sheet.fill(
                        Rectangle::new(
                            Point::new((ox + x) as i32, (oy + y) as i32),
                            Size::new(1, 1),
                        ),
                        c,
                    );
                }
            }
        }
    }
    let path = save(
        "every-state",
        &pixels,
        Size::new(cols * tile.width, rows * tile.height),
    );
    eprintln!(
        "written {} ({} states, {} with a network bar)",
        path.display(),
        seen.len(),
        bars
    );
    assert!(bars > 0);
}

#[test]
fn the_alert_of_a_saved_xpub_keeps_the_blank_line_before_the_file() {
    // The message of the state is a sentence, a blank line and the file:
    // "Public keys are saved to the file:\n\n{{file}}". This test asserts the two bands of it
    // on the pixels of the panel; the first Rust executor's own test, which asserted them in
    // its window, left the tree with `rust/sim` (D16).
    let alert = picture_with(
        "alert.xpub_saved",
        &[],
        &[("file", "73c5da0a-84h-1h-0h.txt")],
    );
    save("alert-xpub-saved", &alert.pixels, Size::new(W, H));
    let label = alert
        .vm
        .labels
        .iter()
        .find(|l| l.wrap)
        .expect("the message label");
    let color = parse_color(&label.color);
    let step = specte_render::line_height(label.size as i32);
    let top = label.y as i32;
    let lit = |row: i32| {
        alert.count(
            color,
            label.x as i32,
            top + row * step,
            (label.x + label.w) as i32,
            top + (row + 1) * step,
        ) > 0
    };
    assert_eq!(
        [lit(0), lit(1), lit(2)],
        [true, false, true],
        "alert.xpub_saved: one blank line between the sentence and the file"
    );
    // the title ends above where the message begins: the message over its three rows
    let title = alert
        .vm
        .labels
        .iter()
        .find(|l| !l.wrap && l.text == "Saved!")
        .expect("the title");
    let drawn =
        |color: Rgb888, x0: i32, y0: i32, x1: i32, y1: i32| alert.extent(color, x0, y0, x1, y1);
    let title = drawn(
        parse_color(&title.color),
        title.x as i32,
        title.y as i32,
        (title.x + title.w) as i32,
        (title.y + title.h) as i32,
    )
    .expect("the title is drawn");
    let message = drawn(
        color,
        label.x as i32,
        top,
        (label.x + label.w) as i32,
        top + 3 * step,
    )
    .expect("the message is drawn");
    assert!(
        title.3 < message.1,
        "the title ends above the message: {title:?} against {message:?}"
    );
}

#[test]
fn the_thumb_of_a_page_says_where_the_window_is() {
    // The page of a review longer than its box: a thumb at the right of the box for the part
    // of the page that is on the screen, at the top of its way while the window is at the top
    // and at the bottom of its way while the window is at the end. This test asserts it of the
    // panel, which draws the thumb (`rust/board/render/src/draw.rs`); the first Rust executor's
    // own test, which asserted it of its window, left the tree with `rust/sim` (D16).
    let lines = (0..29)
        .map(|at| format!("{at}: 0.10000000 tBTC to"))
        .collect::<Vec<_>>();
    let mut vars = vars();
    vars.insert(
        "inputs summary".to_string(),
        Var::Str("0.10000000 tBTC\nfrom \"Default\"".into()),
    );
    vars.insert("page lines".to_string(), Var::List(lines));
    vars.insert("page2 lines".to_string(), Var::List(Vec::new()));
    let mut model = Model::new(Spec::load(), "tx.confirm", vars);
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let page = vm.pages[0].clone();
    assert!(
        page.rows.len() > page.shown && page.shown > 0,
        "{} rows, {} shown",
        page.rows.len(),
        page.shown
    );
    let start = Picture {
        state: String::from("tx.confirm"),
        vm: vm.clone(),
        pixels: render(&vm),
    };
    save("tx-confirm-thumb", &start.pixels, Size::new(W, H));
    // the column through the middle of the thumb (6 px wide, 8 px right of the box), over the
    // box and a little beyond it on both sides, so that a thumb drawn out of the box is seen
    let thumb = parse_color(&page.thumb);
    let (x, top, bottom) = (
        (page.x + page.w + 11) as i32,
        page.y as i32,
        (page.y + page.h) as i32,
    );
    let column = |p: &Picture| p.extent(thumb, x, top - 8, x + 1, bottom + 8);
    let (_, t, _, b) = column(&start).expect("a thumb is drawn beside the page");
    assert!(
        t == top && b < bottom - 1,
        "the thumb at the top of its way while the window is at the top: {t} to {b} in a box of {top} to {bottom}"
    );
    assert!(
        b - t + 1 >= 40,
        "the thumb is at least 40 px high: {}",
        b - t + 1
    );
    // the thumb stands 8 px right of the box: none of it in the gap
    let (left, right) = ((page.x + page.w) as i32, (page.x + page.w + 8) as i32);
    assert_eq!(
        start.count(thumb, left + 2, t, right, b + 1),
        0,
        "the gap between the box and the thumb"
    );

    assert!(
        model.scroll(page.rows.len() as i64),
        "the page scrolls to its end"
    );
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(
        vm.pages[0].first,
        vm.pages[0].rows.len() - vm.pages[0].shown,
        "the window is at the end of the page"
    );
    let end = Picture {
        state: String::from("tx.confirm"),
        vm: vm.clone(),
        pixels: render(&vm),
    };
    save("tx-confirm-thumb-end", &end.pixels, Size::new(W, H));
    let (_, t, _, b) = column(&end).expect("the thumb is still drawn");
    assert!(
        t > top && b == bottom - 1,
        "the thumb at the bottom of its way while the window is at the end: {t} to {b} in a box of {top} to {bottom}"
    );
}

#[test]
fn wallet_policy_labels_draw_the_same_text_as_snapshot_labels() {
    let policy = "Native Segwit, single key";
    let prefixed = format!("Policy: {policy}");

    let info_vars = BTreeMap::from([
        ("network".to_string(), Var::Str("regtest".into())),
        ("wallet.name".to_string(), Var::Str("Default".into())),
        ("policy".to_string(), Var::Str(policy.into())),
    ]);
    let info_model = Model::new(Spec::load(), "wallet.info", info_vars);
    let info_snap = info_model.snapshot();
    let info_vm = snapshot_widgets(&info_model.spec, &info_model, &info_snap);
    let info = Picture {
        state: info_model.state.clone(),
        pixels: render(&info_vm),
        vm: info_vm,
    };
    let path = save("wallet-info", &info.pixels, Size::new(W, H));
    eprintln!("written {}", path.display());
    assert_eq!(info_snap.labels, [prefixed.clone()]);
    let info_labels: Vec<(i64, &str)> = info
        .vm
        .labels
        .iter()
        .map(|l| (l.y, l.text.as_str()))
        .collect();
    assert_eq!(info_labels, [(20, "Default"), (75, prefixed.as_str())]);
    let info_policy = &info.vm.labels[1];
    assert!(
        info.count(
            parse_color(&info_policy.color),
            info_policy.x as i32,
            info_policy.y as i32,
            (info_policy.x + info_policy.w) as i32,
            (info_policy.y + info_policy.h) as i32,
        ) > 0
    );

    let confirm_vars = BTreeMap::from([
        ("network".to_string(), Var::Str("regtest".into())),
        ("new_wallet_name".to_string(), Var::Str("Savings".into())),
        ("policy".to_string(), Var::Str(policy.into())),
    ]);
    let confirm_model = Model::new(Spec::load(), "wallet.confirm", confirm_vars);
    let confirm_snap = confirm_model.snapshot();
    let confirm_vm = snapshot_widgets(&confirm_model.spec, &confirm_model, &confirm_snap);
    let confirm = Picture {
        state: confirm_model.state.clone(),
        pixels: render(&confirm_vm),
        vm: confirm_vm,
    };
    assert_eq!(confirm_snap.labels, [prefixed.clone()]);
    let confirm_labels: Vec<(i64, &str)> = confirm
        .vm
        .labels
        .iter()
        .map(|l| (l.y, l.text.as_str()))
        .collect();
    assert_eq!(
        confirm_labels,
        [(20, "Add wallet \"Savings\"?"), (75, prefixed.as_str())]
    );
    let confirm_policy = &confirm.vm.labels[1];
    assert!(
        confirm.count(
            parse_color(&confirm_policy.color),
            confirm_policy.x as i32,
            confirm_policy.y as i32,
            (confirm_policy.x + confirm_policy.w) as i32,
            (confirm_policy.y + confirm_policy.h) as i32,
        ) > 0
    );

    let addr_vars = BTreeMap::from([
        ("network".to_string(), Var::Str("regtest".into())),
        ("wallet.name".to_string(), Var::Str("Default".into())),
        ("branch".to_string(), Var::Str("Receiving".into())),
        ("index".to_string(), Var::Int(0)),
        ("policy".to_string(), Var::Str(policy.into())),
    ]);
    let addr_model = Model::new(Spec::load(), "wallet.address", addr_vars);
    let addr_snap = addr_model.snapshot();
    let addr_vm = snapshot_widgets(&addr_model.spec, &addr_model, &addr_snap);
    let addr = Picture {
        state: addr_model.state.clone(),
        pixels: render(&addr_vm),
        vm: addr_vm,
    };
    assert_eq!(addr_snap.labels, [policy.to_string()]);
    assert!(addr.vm.labels.iter().any(|l| l.y == 55 && l.text == policy));
    assert!(addr
        .vm
        .labels
        .iter()
        .all(|l| !l.text.starts_with("Policy: ")));
    assert!(addr.count(NOTE, 20, 55, 460, 73) > 0);
}

#[test]
fn sd_select_file_draws_file_buttons_and_full_empty_section_header() {
    let mut card = MemoryCard::default();
    card.write("sparrow.psbt", b"cHNidP8B").unwrap();
    card.write("fingerprint.txt", b"fingerprint").unwrap();
    card.write("notes.md", b"ignored").unwrap();
    let mut vars = vars();
    vars.insert("mnemonic_loaded".to_string(), Var::Bool(true));
    vars.insert("wallets".to_string(), Var::List(vec!["Default".into()]));
    let mut model = Model::new(Spec::load(), "menu.main", vars);
    model.set_card(Box::new(card));
    let snap = model
        .act(&Action::Click("Open SD card file".into()))
        .unwrap();
    assert_eq!(snap.state, "sd.select_file");
    let vm = snapshot_widgets(&model.spec, &model, &snap);
    let pic = Picture {
        state: model.state.clone(),
        pixels: render(&vm),
        vm,
    };
    save("sd-select-file", &pic.pixels, Size::new(W, H));

    for name in ["sparrow.psbt", "fingerprint.txt", "Cancel"] {
        let btn = pic
            .vm
            .buttons
            .iter()
            .find(|b| b.text == name)
            .unwrap_or_else(|| panic!("missing button {name}"));
        assert!(
            pic.count(
                BUTTON,
                btn.x as i32,
                btn.y as i32,
                (btn.x + btn.w) as i32,
                (btn.y + btn.h) as i32
            ) > 10_000,
            "{name} button fill"
        );
        assert!(
            pic.count(
                TEXT,
                btn.x as i32,
                btn.y as i32,
                (btn.x + btn.w) as i32,
                (btn.y + btn.h) as i32
            ) > 100,
            "{name} button text"
        );
    }

    let empty = pic
        .vm
        .labels
        .iter()
        .find(|l| l.text == ".JSON FILES - NO FILES")
        .expect("full empty section header");
    let (l, _, r, _) = pic
        .extent(
            NOTE,
            empty.x as i32,
            empty.y as i32,
            (empty.x + empty.w) as i32,
            (empty.y + empty.h) as i32,
        )
        .expect("empty section header drawn");
    assert!(
        r - l > 180,
        "full header width drawn: {} px ({l}..={r})",
        r - l
    );
}

/// The hold on Confirm of the review, looked at (#535): the ten blocks across the top of the
/// screen at the marks a finger passes, and the words after a short tap. The pictures are
/// written out one by one (`hold-confirm-*`) and beside each other, half size
/// (`hold-to-confirm`). And what makes the top of the screen the place for the blocks, so
/// that they are not on the button they belong to: the rows they lie in are the screen's own
/// on every screen of the spec, so they cover nothing, and the button is far below them,
/// where a finger that holds it (a pad about as wide as the button is tall) cannot reach the
/// blocks.
#[test]
fn a_hold_on_confirm_is_looked_at_and_its_blocks_lie_on_the_background_of_every_screen() {
    let lines = (0..29)
        .map(|at| format!("{at}: 0.10000000 tBTC to"))
        .collect::<Vec<_>>();
    let mut vars = vars();
    vars.insert(
        "inputs summary".to_string(),
        Var::Str("0.10000000 tBTC\nfrom \"Default\"".into()),
    );
    vars.insert("page lines".to_string(), Var::List(lines));
    vars.insert("page2 lines".to_string(), Var::List(Vec::new()));
    let model = Model::new(Spec::load(), "tx.confirm", vars);
    let mut vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let confirm = vm
        .buttons
        .iter()
        .position(|b| b.text == "Confirm")
        .expect("the Confirm button of the review");
    let marks: [(u32, Option<&'static str>); 5] = [
        (0, None),
        (200, None),
        (500, None),
        (980, None),
        (0, Some("hold to confirm")),
    ];
    let names = [
        "hold-confirm-before",
        "hold-confirm-200",
        "hold-confirm-500",
        "hold-confirm-980",
        "hold-confirm-words",
    ];
    let (tile_w, tile_h) = (W / 2, H / 2);
    let mut sheet_pixels = vec![Rgb888::BLACK; (tile_w * 5 * tile_h) as usize];
    {
        let mut sheet = Canvas::new(&mut sheet_pixels, Size::new(tile_w * 5, tile_h)).unwrap();
        for (i, (done, words)) in marks.iter().enumerate() {
            vm.hold = if i == 0 {
                None
            } else {
                Some(HoldVm {
                    button: confirm,
                    done: *done,
                    words: *words,
                })
            };
            let pixels = render(&vm);
            save(names[i], &pixels, Size::new(W, H));
            for y in 0..tile_h {
                for x in 0..tile_w {
                    sheet.fill(
                        Rectangle::new(
                            Point::new((i as u32 * tile_w + x) as i32, y as i32),
                            Size::new(1, 1),
                        ),
                        pixels[(y * 2 * W + x * 2) as usize],
                    );
                }
            }
        }
    }
    save(
        "hold-to-confirm",
        &sheet_pixels,
        Size::new(tile_w * 5, tile_h),
    );

    // the blocks are far above the button they belong to
    let button = &vm.buttons[confirm];
    assert!(
        button.y >= i64::from(TOP_BAR + HOLD_LINE) + 400,
        "Confirm is at y = {}; the blocks end at y = {}",
        button.y,
        TOP_BAR + HOLD_LINE
    );

    // and on every screen of the spec the rows it lies in are the screen's own
    let spec = Spec::load();
    let mut looked_at = 0;
    for state in spec.states.keys() {
        let p = picture(state, &[]);
        // a message box covers the top of the screen, the bar of the network with it
        if !p.vm.mboxes.is_empty() {
            continue;
        }
        looked_at += 1;
        let own = p.at(240, TOP_BAR as i32);
        assert_eq!(
            p.at(0, TOP_BAR as i32),
            own,
            "{state}: the row under the bar"
        );
        for y in TOP_BAR..TOP_BAR + HOLD_LINE {
            for x in (0..W).step_by(4) {
                assert_eq!(
                    p.at(x as i32, y as i32),
                    own,
                    "{state}: something is drawn under the bar of the network at ({x}, {y})"
                );
            }
        }
    }
    assert!(looked_at > 100, "{looked_at} screens looked at");
}
