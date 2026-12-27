//! The label rows the spec writes as they are shown, read back from the pixels of the board.
//!
//! The session is the one the firmware runs and the renderer is the one of the board
//! (`specte-render`); what the tests assert they read from the pixels: a row that was not
//! drawn leaves its box of the ground colour, and a row that is drawn puts ink there.
//! Nothing here asks the view model what it holds.
//!
//! The content is the legacy's: "Use 24 words" beside the switch of a new mnemonic, a label
//! made without `add_label` (src/gui/screens/mnemonic.py:75-79), the hint under it (`:101-102`),
//! and "m/" before the derivation path (src/gui/screens/input.py:348-351).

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

/// The device on a state, and its screen as the panel drew it.
fn on(state: &str) -> (Session, Vec<Rgb888>) {
    let spec = Spec::load();
    let crypto = VectorCrypto::new(&spec);
    let session = Session::new(Model::with_crypto(
        spec,
        state,
        BTreeMap::new(),
        Box::new(Still),
        Box::new(crypto),
    ));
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

/// The words beside the switch and the hint under it are on the panel of a new mnemonic.
#[test]
fn a_new_mnemonic_screen_shows_use_24_words_and_its_hint() {
    let (session, pixels) = on("mnemonic.new");
    let ground = parse_color(&session.screen().background);
    assert!(
        ink_in(&pixels, (120, 453, 160, 24), ground) > 20,
        "'Use 24 words' is drawn in the row of its box"
    );
    assert!(
        ink_in(&pixels, (20, 640, 440, 36), ground) > 20,
        "the hint is drawn in the row of its box"
    );
}

/// The derivation path begins after "m/".
#[test]
fn a_derivation_path_screen_shows_m_over_its_entry() {
    let (session, pixels) = on("derivation.input");
    let ground = parse_color(&session.screen().background);
    assert!(
        ink_in(&pixels, (20, 170, 40, 31), ground) > 10,
        "'m/' is drawn before the entry"
    );
}
