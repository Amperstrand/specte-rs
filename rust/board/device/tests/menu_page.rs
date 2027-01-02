//! The rows of a menu end at the bottom of its page: nothing of a row is drawn under the Back
//! button pinned below the page, and a tap where a row ran under the button lands on the button
//! alone (specte-rs #608).
//!
//! The legacy's `Menu` puts its rows in an `lv.page` that ends a padding above the Back button
//! (`self.page.set_height(h - 100)`, src/gui/screens/menu.py:52-54; the button at 700,
//! src/gui/common.py:140), and a page cuts what runs past it. The menu of the master public keys
//! has eight rows: the last, `Export multiple accounts`, stands at 660 (src/apps/xpubs/xpubs.py:36-46).
//!
//! The session is the one the firmware runs, with the vector wallet of the spec, and the renderer
//! the one of the board (`specte-render`); what is asserted of the pixels is read back from the
//! panel's own framebuffer.

use std::collections::BTreeMap;

use embedded_graphics::geometry::Size;
use embedded_graphics::pixelcolor::Rgb888;
use embedded_graphics::prelude::RgbColor;
use specte_device::Session;
use specte_model::{Clock, Model, Spec, VectorCrypto};
use specte_render::{draw, parse_color, Canvas};

/// A clock that does not move: no screen here waits for one.
struct Still;

impl Clock for Still {
    fn now_ns(&mut self) -> u64 {
        0
    }
}

/// The device on a screen, with the vector wallet of the spec.
fn on(state: &str) -> Session {
    let spec = Spec::load();
    let crypto = VectorCrypto::new(&spec);
    Session::new(Model::with_crypto(
        spec,
        state,
        BTreeMap::new(),
        Box::new(Still),
        Box::new(crypto),
    ))
}

/// The screen the panel drew, as the renderer of the board draws it.
fn pixels_of(session: &Session) -> Vec<Rgb888> {
    let mut pixels = vec![Rgb888::BLACK; 480 * 800];
    draw(
        &mut Canvas::new(&mut pixels, Size::new(480, 800)).expect("the panel's size"),
        session.screen(),
    );
    pixels
}

/// How many pixels of the cell (`x`, `y`, `w`, `h`) of the screen are not of the ground.
fn ink_in(pixels: &[Rgb888], cell: (usize, usize, usize, usize), ground: Rgb888) -> usize {
    let (x, y, w, h) = cell;
    (y..y + h)
        .flat_map(|row| (x..x + w).map(move |column| (column, row)))
        .filter(|(column, row)| pixels[row * 480 + column] != ground)
        .count()
}

/// The box of the button of that text, as the device says of its screen.
fn box_of(session: &Session, text: &str) -> (i64, i64, i64, i64) {
    let b = session
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == text)
        .unwrap_or_else(|| panic!("the button {text}"));
    (b.x, b.y, b.w, b.h)
}

/// Whether the device took each tap on a button, in their order: the acknowledgements of the
/// clicks.
fn took(out: &[String]) -> Vec<bool> {
    out.iter()
        .filter_map(|line| serde_json::from_str::<serde_json::Value>(line).ok())
        .filter(|event| event["event"] == "ack" && event["cmd"] == "click")
        .map(|event| event["ok"] == true)
        .collect()
}

#[test]
fn the_last_row_of_the_menu_is_cut_above_back_and_their_taps_are_their_own() {
    let mut session = on("menu.main");
    let mut out = Vec::new();
    // `Master public keys` on the home menu: the centre of its box [20, 190, 440, 70]
    session.tap(240, 225, &mut out);
    assert_eq!(
        session.model().state,
        "xpubs.menu",
        "the menu of the master public keys"
    );
    assert_eq!(took(&out), [true]);

    // the rows end at the bottom of the page, 680: the last row is drawn to there, and Back
    // is whole below it (specte-rs #608: the row was [20, 660, 440, 70], 30 px of it under Back)
    assert_eq!(
        box_of(&session, "Export all keys for this account"),
        (20, 575, 440, 70)
    );
    assert_eq!(
        box_of(&session, "Export multiple accounts"),
        (20, 660, 440, 20)
    );
    assert_eq!(box_of(&session, "Back"), (20, 700, 440, 70));

    // read back from the pixels: the ground of the screen between the last row and Back, where
    // the row ran under the button; and the words of the row inside the part of it that is left
    let pixels = pixels_of(&session);
    let ground = parse_color(&session.screen().background);
    assert_eq!(
        ink_in(&pixels, (30, 684, 420, 12), ground),
        0,
        "nothing drawn between 680 and 700"
    );
    let row = session
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == "Export multiple accounts")
        .expect("the last row");
    let panel = parse_color(&row.color);
    assert!(
        ink_in(&pixels, (20, 660, 440, 20), panel) > 20,
        "the words of the row are drawn inside the 20 px the page leaves it"
    );

    // a tap in the strip where the two met is a tap on Back, the one button drawn there: the
    // home menu again; the row that is left takes its own row
    session.tap(240, 715, &mut out);
    assert_eq!(took(&out), [true, true]);
    assert_eq!(session.model().state, "menu.main", "a tap at 715 is Back");
    session.tap(240, 225, &mut out);
    assert_eq!(session.model().state, "xpubs.menu");
    session.tap(240, 670, &mut out);
    assert_eq!(took(&out), [true, true, true, true]);
    assert_eq!(
        session.model().state,
        "numeric.account_start",
        "a tap at 670 is the export of several accounts (src/apps/xpubs/xpubs.py:111)"
    );
}
