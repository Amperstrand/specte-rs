//! The controls of a screen of settings, read back from the pixels of the board: the label of
//! a control and, under it, its hint (`HostSettings`, src/gui/screens/settings.py:6-22), and
//! what the device says of them.
//!
//! The row of the hint carried no `repeat` in the spec: no state met it, nothing drew it, and
//! the device did not say it.

use specte_device::Session;
use specte_model::{Clock, Model, Spec, VectorCrypto};
use specte_render::{draw, parse_color, Canvas};
use std::collections::BTreeMap;

use embedded_graphics::geometry::Size;
use embedded_graphics::pixelcolor::Rgb888;
use embedded_graphics::prelude::RgbColor;

/// A clock that does not move: no screen here waits for one.
struct Still;

impl Clock for Still {
    fn now_ns(&mut self) -> u64 {
        0
    }
}

const USB_HINT: &str = "This setting will completely enable or disable this communication channel and remove corresponding button from the main menu";

/// The label the legacy puts over the switch of a control, as its code writes it
/// (src/gui/screens/settings.py:26).
const OFF_ON: &str = " OFF                              ON  ";

/// The device on the screen of the USB setting, and its screen as the panel drew it.
fn on_the_setting() -> (Session, Vec<Rgb888>) {
    let spec = Spec::load();
    let crypto = VectorCrypto::new(&spec);
    let model = Model::with_crypto(
        spec,
        "host.settings.usb",
        BTreeMap::new(),
        Box::new(Still),
        Box::new(crypto),
    );
    let session = Session::new(model);
    let mut pixels = vec![Rgb888::BLACK; 480 * 800];
    draw(
        &mut Canvas::new(&mut pixels, Size::new(480, 800)).expect("the panel's size"),
        session.screen(),
    );
    (session, pixels)
}

/// How many pixels of the cell (`x`, `y`, `w`, `h`) of the screen are not of the ground.
fn ink_in(pixels: &[Rgb888], cell: (usize, usize, usize, usize), ground: Rgb888) -> usize {
    let (x, y, w, h) = cell;
    (y..y + h)
        .flat_map(|row| (x..x + w).map(move |column| (column, row)))
        .filter(|(column, row)| pixels[row * 480 + column] != ground)
        .count()
}

#[test]
fn the_screen_of_a_setting_shows_the_hint_of_its_control() {
    let (session, pixels) = on_the_setting();
    // the device says the label, the hint, and the label over the switch
    assert_eq!(
        session.model().snapshot().labels,
        ["Enable USB communication", USB_HINT, OFF_ON]
    );
    // and the panel draws the hint in the box the spec gives its row, 58 px high (the
    // legacy's 2 px between two lines counted in it): three lines 18 px apart on the
    // pixels of the panel (`DIV.label-lines-without-the-space-between`)
    let ground = parse_color(&session.screen().background);
    assert!(
        ink_in(&pixels, (20, 130, 440, 58), ground) > 40,
        "the hint is drawn under the label of the control"
    );
    // the third line has ink of its own (the first code drew one line, cut with dots)
    assert!(
        ink_in(&pixels, (20, 166, 440, 18), ground) > 100,
        "the third line of the hint is drawn"
    );
    // and nothing under the box until the switch (10 px): no line drawn past it
    assert_eq!(
        ink_in(&pixels, (0, 188, 480, 10), ground),
        0,
        "the gap under the hint is empty"
    );
}

#[test]
fn the_label_over_the_switch_of_a_control_is_on_the_panel_at_both_ends_of_the_row() {
    // `add_label(" OFF ... ON ")` centred on the switch (settings.py:26-27): with the
    // bitmap font of the renderer (10 px a character at 22) the text of 38 characters is
    // 380 px wide in the row of 440: OFF stands at 60-90 and ON at 390-410, at the height
    // of the switch. The cells are where the font of the port puts the words, not where
    // the legacy's roboto_22 puts them (OFF at 128-167 and ON at 317-347 over a switch at
    // 207-273, on the oracle: the row `switch-of-a-control-of-the-settings`)
    let (session, pixels) = on_the_setting();
    let ground = parse_color(&session.screen().background);
    let over = session.screen();
    let label = over
        .labels
        .iter()
        .find(|l| l.text == OFF_ON)
        .expect("the label over the switch");
    assert_eq!((label.x, label.y, label.w, label.h), (20, 201, 440, 24));
    assert!(
        ink_in(&pixels, (50, 201, 50, 24), ground) > 10,
        "OFF is drawn at 60-90"
    );
    assert!(
        ink_in(&pixels, (380, 201, 40, 24), ground) > 10,
        "ON is drawn at 390-410"
    );
}
