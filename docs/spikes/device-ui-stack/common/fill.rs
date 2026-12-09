//! Representative data of every widget kind the window can show, laid out like the screens the
//! view model (`specte_model::snapshot_widgets`) derives from the compiled spec: the boxes,
//! colours and font sizes below are the ones of rust/model/spec.json (theme.colors,
//! theme.layout, theme.styles, theme.fonts, the `menu`, `pin`, `xpub`, `progress`, `exit_dialog`
//! and `mnemonic` templates). The data is representative, not a recorded snapshot.
//!
//! Widget kinds the compiled window lacks (the v1/v2/v3 variants) are not built either, so no
//! dead data code inflates those builds (`window_has_*` cfgs come from build.rs).
#![allow(clippy::needless_range_loop)]

use alloc::string::ToString;
use alloc::vec;
use alloc::vec::Vec;
use slint::{Color, Image, ModelRc, Rgb8Pixel, SharedPixelBuffer, VecModel};

use crate::probe::{Btn, DeviceWindow, Lbl, Mbox, PadKey, Qr, Spinner, Sw, Ta};

// ---- theme colours (spec.json theme.colors; theme.network_colors.regtest for the top bar)
pub const BACKGROUND: u32 = 0x192432;
pub const TOPBAR: u32 = 0x00caf1;
pub const BUTTON: u32 = 0x506072;
pub const TEXT_BUTTON: u32 = 0xeeeeee;
pub const TEXT: u32 = 0xffffff;
pub const TEXT_SECONDARY: u32 = 0x8b9aa5;
pub const SECTION: u32 = 0x7f8fa4;
pub const SUCCESS: u32 = 0x00d100;
pub const QR_CARD: u32 = 0xffffff;
pub const QR_MODULE: u32 = 0x000000;
pub const KEY_BG: u32 = 0x192432; // button_map_background

pub fn c(rgb: u32) -> Color {
    Color::from_rgb_u8((rgb >> 16) as u8, (rgb >> 8) as u8, rgb as u8)
}

/// One screen of widgets, as `specte_sim::render::show` receives it (`ScreenWidgets`).
#[derive(Default)]
pub struct Screen {
    pub name: &'static str,
    pub topbar: u32,
    pub labels: Vec<Lbl>,
    pub buttons: Vec<Btn>,
    pub switches: Vec<Sw>,
    pub areas: Vec<Ta>,
    pub keys: Vec<PadKey>,
    pub qrs: Vec<Qr>,
    pub arcs: Vec<Spinner>,
    pub mboxes: Vec<Mbox>,
}

fn label(
    x: i32,
    y: i32,
    w: i32,
    h: i32,
    text: &str,
    size: f32,
    color: u32,
    center: bool,
    wrap: bool,
    char_wrap: bool,
    opacity: f32,
) -> Lbl {
    Lbl {
        x: x as f32,
        y: y as f32,
        w: w as f32,
        h: h as f32,
        text: text.into(),
        size,
        color: c(color),
        center,
        wrap,
        char_wrap,
        opacity,
    }
}

/// A style of the theme: (font px, colour, centred).
fn style(name: &str) -> (f32, u32, bool) {
    match name {
        "title" => (28.0, TEXT, true),
        "hint" => (16.0, TEXT_SECONDARY, true),
        "small" => (16.0, TEXT, true),
        "body" => (22.0, TEXT, true),
        "warning" => (22.0, 0xff9a00, true),
        _ => (22.0, TEXT, true),
    }
}

fn label_styled(x: i32, y: i32, w: i32, h: i32, text: &str, style_name: &str, wrap: bool) -> Lbl {
    let (size, color, center) = style(style_name);
    let char_wrap = wrap && !text.chars().any(char::is_whitespace);
    label(x, y, w, h, text, size, color, center, wrap, char_wrap, 1.0)
}

fn button(x: i32, y: i32, w: i32, h: i32, text: &str) -> Btn {
    Btn {
        x: x as f32,
        y: y as f32,
        w: w as f32,
        h: h as f32,
        text: text.into(),
        color: c(BUTTON),
        text_color: c(TEXT_BUTTON),
        enabled: true,
    }
}

/// One key of a button map: `key` is what a tap sends, `text` what is drawn (the theme's
/// symbol_glyphs map the LVGL symbols to plain glyphs: U+2713 OK, U+2715 delete, U+2190 back).
fn pad_key(x: i32, y: i32, w: i32, h: i32, key: &str, text: &str) -> PadKey {
    PadKey {
        x: x as f32,
        y: y as f32,
        w: w as f32,
        h: h as f32,
        key: key.into(),
        text: text.into(),
        size: 22.0,
        color: c(KEY_BG),
        text_color: c(TEXT_BUTTON),
    }
}

/// A button map the way `snapshot_widgets` tiles it: `cols` keys of one width per row.
fn keypad(s: &mut Screen, x: i32, y: i32, w: i32, h: i32, keys: &[(&str, &str)], cols: i32) {
    #[cfg(window_has_keys)]
    {
        let rows = ((keys.len() as i32) + cols - 1) / cols;
        let (kw, kh) = (w / cols, h / rows);
        for (i, (key, text)) in keys.iter().enumerate() {
            s.keys.push(pad_key(x + (i as i32 % cols) * kw, y + (i as i32 / cols) * kh, kw, kh, key, text));
        }
    }
    let _ = (s, x, y, w, h, keys, cols);
}

/// A synthetic QR-like image (finder patterns and a deterministic module pattern), the size the
/// adapter's `qr_image` would produce: `zoom` px per module, the quiet zone in the card colour.
/// The real code comes from `specte_model::qr::encode`, which is not part of this build.
fn qr_image(n: usize, quiet: usize, zoom: u32) -> (Image, u32) {
    let total = n + 2 * quiet;
    let side = total as u32 * zoom;
    let mut buffer = SharedPixelBuffer::<Rgb8Pixel>::new(side, side);
    let (card, dark) = (Rgb8Pixel::new(0xff, 0xff, 0xff), Rgb8Pixel::new(0, 0, 0));
    let finder = |x: usize, y: usize| -> bool {
        // three 7x7 finder patterns with their light separators (corners: top-left, top-right, bottom-left)
        let mut hit = false;
        for (ox, oy) in [(0usize, 0usize), (n - 7, 0), (0, n - 7)] {
            let (dx, dy) = (x as isize - ox as isize, y as isize - oy as isize);
            if (0..8).contains(&dx) && (0..8).contains(&dy) {
                hit = hit || (dx < 7 && dy < 7 && (dx as usize).min(dy as usize).min(6 - dx as usize).min(6 - dy as usize) != 1);
            }
        }
        hit
    };
    let mut rng: u32 = 0x9e37_79b9;
    for (i, px) in buffer.make_mut_slice().iter_mut().enumerate() {
        let (mx, my) = ((i as u32 % side) / zoom, (i as u32 / side) / zoom);
        let in_code = mx as usize >= quiet && my as usize >= quiet && (mx as usize) < quiet + n && (my as usize) < quiet + n;
        let dark_module = if in_code {
            let (cx, cy) = (mx as usize - quiet, my as usize - quiet);
            if finder(cx, cy) {
                true
            } else {
                rng = rng.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
                rng >> 31 == 1
            }
        } else {
            false
        };
        *px = if dark_module { dark } else { card };
    }
    (Image::from_rgb8(buffer), side)
}

/// Adds a QR card the way `snapshot_widgets` does: the code fills the shorter side with whole
/// modules, centred in the card (`theme.layout.qr_quiet_zone`, `qr_radius`).
fn qr_card(s: &mut Screen, x: i32, y: i32, w: i32, h: i32) {
    #[cfg(window_has_qrs)]
    {
        let (n, quiet) = (29usize, 4usize); // a version 3 code
        let total = (n + 2 * quiet) as i32;
        let zoom = (w.min(h) / total).max(1);
        let ms = zoom * total;
        let (image, side) = qr_image(n, quiet, zoom as u32);
        assert_eq!(side as i32, ms);
        s.qrs.push(Qr {
            x: x as f32,
            y: y as f32,
            w: w as f32,
            h: h as f32,
            card: c(QR_CARD),
            radius: 10.0,
            mx: (x + (w - ms) / 2) as f32,
            my: (y + (h - ms) / 2) as f32,
            ms: ms as f32,
            image,
        });
    }
    let _ = (s, x, y, w, h);
}

/// A switch row: the caption runs from its box up to the switch (`layout.switches`).
fn switch_row(s: &mut Screen, caption: &str, y_label: i32, y_switch: i32, on: bool, action: &str) {
    let (x, y, w, h) = (370, y_switch, 60, 30);
    #[cfg(window_has_labels)]
    s.labels.push(label_styled(40, y_label, x - 40, 24, caption, "body", false));
    #[cfg(window_has_switches)]
    s.switches.push(Sw {
        x: x as f32,
        y: y as f32,
        w: w as f32,
        h: h as f32,
        is_on: on,
        track: c(BUTTON),
        track_on: c(SUCCESS),
        knob: c(TEXT),
        action: action.into(),
    });
    let _ = (s, caption, y_label, y_switch, on, action, x, y, w, h);
}

// ---- the screens

/// The main menu (`menus` + the `menu` template): title, note, section headers, full-width
/// buttons at an 85 px pitch, a Back button at the bottom.
pub fn menu() -> Screen {
    let mut s = Screen { name: "menu", topbar: TOPBAR, ..Default::default() };
    #[cfg(window_has_labels)]
    {
        s.labels.push(label_styled(20, 20, 440, 31, "What do you want to do?", "title", false));
        s.labels.push(label_styled(20, 56, 440, 18, "Regtest", "hint", false));
        s.labels.push(label_styled(20, 70, 440, 18, "WALLETS", "hint", false));
    }
    #[cfg(window_has_buttons)]
    for (i, t) in ["Add wallet", "Wallets", "Standard wallet"].iter().enumerate() {
        s.buttons.push(button(20, 105 + 85 * i as i32, 440, 70, t));
    }
    #[cfg(window_has_labels)]
    s.labels.push(label_styled(20, 360, 440, 18, "DEVICE", "hint", false));
    #[cfg(window_has_buttons)]
    {
        s.buttons.push(button(20, 395, 440, 70, "Settings"));
        s.buttons.push(button(20, 700, 440, 70, "Back"));
    }
    s
}

/// The PIN screen (`pin` template): title, subtitle, the masked text area, a 3x4 shuffled
/// keypad of 160x120 keys, Next and Cancel as a button pair. No network bar on this one.
pub fn pin() -> Screen {
    let mut s = Screen { name: "pin", topbar: BACKGROUND, ..Default::default() };
    #[cfg(window_has_labels)]
    {
        s.labels.push(label_styled(20, 20, 440, 31, "Enter PIN", "title", false));
        s.labels.push(label_styled(20, 61, 440, 18, "Enter your PIN.", "hint", false));
        s.labels.push(label_styled(20, 171, 440, 24, "12 words", "body", false));
    }
    #[cfg(window_has_areas)]
    s.areas.push(Ta {
        x: 20.0,
        y: 109.0,
        w: 440.0,
        h: 31.0, // a 31 px box is roboto_28 (font_filling)
        text: "\u{25cf}\u{25cf}\u{25cf}".into(),
        size: 28.0,
        color: c(TEXT),
        spacing: 15.0, // theme.layout.text_areas.pin.letter_spacing
    });
    keypad(
        &mut s,
        0,
        220,
        480,
        480,
        &[
            ("3", "3"),
            ("7", "7"),
            ("1", "1"),
            ("9", "9"),
            ("0", "0"),
            ("5", "5"),
            ("2", "2"),
            ("8", "8"),
            ("6", "6"),
            ("\u{f00d}", "\u{2715}"),
            ("4", "4"),
            ("", ""), // the blank cell: no key, no tap
        ],
        3,
    );
    #[cfg(window_has_buttons)]
    {
        s.buttons.push(button(250, 700, 210, 70, "Next")); // with_cancel: the right half of the pair
        s.buttons.push(button(20, 700, 210, 70, "Cancel"));
    }
    s
}

/// The master key screen (`xpub` template): title, a 320x320 QR card, the xpub under it as a
/// char-wrapping message, two switch rows, three buttons.
pub fn xpub() -> Screen {
    let mut s = Screen { name: "xpub", topbar: TOPBAR, ..Default::default() };
    #[cfg(window_has_labels)]
    s.labels.push(label_styled(20, 20, 440, 31, "Master key", "title", false));
    qr_card(&mut s, 80, 80, 320, 320);
    #[cfg(window_has_labels)]
    s.labels.push(label_styled(
        20,
        420,
        440,
        48,
        "[73c5da0a/84h/0h]xpub6BhbfArahzo9sGCgypzTBUXcVHCqoCR2kymYAyRYZw2zpc4eh7a8BSnUoGBAqUjzAFNknrQRtD2iV43ArBbCnCeJWBgr5epmk9rmiPEUq4",
        "small",
        true,
    ));
    switch_row(&mut s, "Show derivation path", 500, 497, true, "toggle");
    switch_row(&mut s, "Use SLIP-132", 560, 557, false, "");
    #[cfg(window_has_buttons)]
    {
        s.buttons.push(button(20, 610, 210, 70, "Save"));
        s.buttons.push(button(250, 610, 210, 70, "Create new"));
        s.buttons.push(button(20, 700, 440, 70, "Close"));
    }
    s
}

/// The progress screen (`progress` template): the spinner ring at (140,150,200,200), a
/// wrapping message, the read-out in the title style, a Close button.
pub fn progress() -> Screen {
    let mut s = Screen { name: "progress", topbar: TOPBAR, ..Default::default() };
    #[cfg(window_has_arcs)]
    s.arcs.push(Spinner {
        x: 140.0,
        y: 150.0,
        w: 200.0,
        h: 200.0,
        width: 20.0, // theme.layout.arc_width
        color: c(TEXT),
        track: c(BUTTON),
    });
    #[cfg(window_has_labels)]
    {
        s.labels.push(label_styled(20, 470, 440, 0, "Signing the transaction, do not disconnect the device.", "body", true));
        s.labels.push(label_styled(20, 524, 440, 31, "Processing", "title", false));
    }
    #[cfg(window_has_buttons)]
    s.buttons.push(button(20, 700, 440, 70, "Close"));
    s
}

/// The exit dialog (`exit_dialog` template over `modal.mnemonic_exit`): the message box over
/// the darkened screen (overlay 50 %), its two buttons in a row under the text.
pub fn exit_dialog() -> Screen {
    let mut s = Screen { name: "exit_dialog", topbar: TOPBAR, ..Default::default() };
    let text = "Are you sure you want to exit?\n\nEverything you entered will be forgotten!";
    // the panel height the view model computes: 5 lines * 24 + 2 * 20 + 70 + 20
    #[cfg(window_has_mboxes)]
    s.mboxes.push(Mbox {
        x: 40.0,
        y: 275.0,
        w: 400.0,
        h: 250.0,
        text: text.into(),
        size: 22.0,
        color: c(TEXT),
        panel: c(BUTTON),
        radius: 10.0,
        overlay: 0.5,
    });
    #[cfg(window_has_buttons)]
    {
        s.buttons.push(button(40, 435, 200, 70, "No"));
        s.buttons.push(button(240, 435, 200, 70, "Yes"));
    }
    s
}

/// The mnemonic word table (`mnemonic` template): 12 rows x (index | word) x 2 pairs, the
/// indices at the theme's table_index_opacity (40 %).
pub fn mnemonic_table() -> Screen {
    let mut s = Screen { name: "mnemonic", topbar: TOPBAR, ..Default::default() };
    #[cfg(window_has_labels)]
    {
        s.labels.push(label_styled(20, 20, 440, 31, "Mnemonic", "title", false));
        s.labels.push(label_styled(20, 56, 440, 18, "These 24 words restore your wallet", "hint", false));
        let words = [
            "abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract", "absurd", "abuse", "access", "accident",
            "account", "accuse", "acid", "acoustic", "acquire", "across", "act", "action", "actor", "actress", "actual", "adapt",
        ];
        for (i, word) in words.iter().enumerate() {
            let pair = i / 12;
            let (cx, cy) = (20 + pair as i32 * 220, 81 + (i % 12) as i32 * 26);
            s.labels.push(label(cx, cy, 40, 26, &(i + 1).to_string(), 22.0, TEXT, true, false, false, 0.4));
            s.labels.push(label(cx + 40, cy, 180, 26, word, 22.0, TEXT, true, false, false, 1.0));
        }
    }
    #[cfg(window_has_buttons)]
    s.buttons.push(button(20, 700, 440, 70, "Close"));
    s
}

/// All screens, in the order the target loop and the host harness render them.
pub fn screens() -> Vec<Screen> {
    vec![menu(), pin(), xpub(), progress(), exit_dialog(), mnemonic_table()]
}

/// Fills the window the way `specte_sim::render::show` does (one `VecModel` per kind).
/// `fill_sparse` (the `sparse` feature) sets labels and buttons only, on the full window.
pub fn apply(ui: &DeviceWindow, s: &Screen) {
    ui.set_bg(c(BACKGROUND));
    ui.set_topbar(c(s.topbar));
    #[cfg(window_has_labels)]
    ui.set_labels(ModelRc::new(VecModel::from(s.labels.clone())));
    #[cfg(window_has_buttons)]
    ui.set_buttons(ModelRc::new(VecModel::from(s.buttons.clone())));
    #[cfg(all(window_has_switches, not(fill_sparse)))]
    ui.set_switches(ModelRc::new(VecModel::from(s.switches.clone())));
    #[cfg(all(window_has_areas, not(fill_sparse)))]
    ui.set_areas(ModelRc::new(VecModel::from(s.areas.clone())));
    #[cfg(all(window_has_keys, not(fill_sparse)))]
    ui.set_keys(ModelRc::new(VecModel::from(s.keys.clone())));
    #[cfg(all(window_has_qrs, not(fill_sparse)))]
    ui.set_qrs(ModelRc::new(VecModel::from(s.qrs.clone())));
    #[cfg(all(window_has_arcs, not(fill_sparse)))]
    ui.set_arcs(ModelRc::new(VecModel::from(s.arcs.clone())));
    #[cfg(all(window_has_mboxes, not(fill_sparse)))]
    ui.set_mboxes(ModelRc::new(VecModel::from(s.mboxes.clone())));
}
