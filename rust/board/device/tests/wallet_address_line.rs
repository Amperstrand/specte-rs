//! The line of the address on the screen of a wallet, read back from the pixels of the board.
//!
//! The session is the one the firmware runs (the model, and the real wallet behind the model's
//! `Crypto` seam, with the key of the test mnemonic), the renderer is the one of the board
//! (`specte-render`), and what the test asserts it reads from the pixels: the address is drawn
//! under its code, in the box the spec gives the line, and nothing is there where the device has
//! no key.
//!
//! The content is the legacy's: the message of the screen of a wallet is its address in groups
//! of six letters, four to a line (`format_addr(addr, words=4)`, src/apps/wallets/screens.py:20).

use std::collections::BTreeMap;

use embedded_graphics::geometry::Size;
use embedded_graphics::pixelcolor::Rgb888;
use embedded_graphics::prelude::RgbColor;
use specte_crypto::{Entropy, Network, RealCrypto};
use specte_device::Session;
use specte_model::{format_addr, Clock, Model, Spec, Var};
use specte_render::{draw, font_for, parse_color, Canvas};

/// A clock that does not move: no screen here waits for one.
struct Still;

impl Clock for Still {
    fn now_ns(&mut self) -> u64 {
        0
    }
}

/// The test mnemonic of the spec.
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

/// Where the key of the device comes from when it is made: the same bytes every time.
struct Fixed;

impl Entropy for Fixed {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        bytes.fill(0x5a);
        true
    }
}

/// The device on the screen of the `Default` wallet, as entering it leaves it, and its screen as
/// the panel drew it. Without a key the wallet refuses the place, and the screen has no address.
fn on_the_wallet(with_a_key: bool) -> (Session, Vec<Rgb888>) {
    let spec = Spec::load();
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(Fixed));
    if with_a_key {
        crypto
            .load_words(WORDS)
            .expect("the key of the test mnemonic");
    }
    let mut model = Model::with_crypto(
        spec,
        "wallet.address",
        BTreeMap::from([
            ("network".to_string(), Var::Str("regtest".into())),
            ("wallet.name".to_string(), Var::Str("Default".into())),
        ]),
        Box::new(Still),
        Box::new(crypto),
    );
    // what reaching the screen does (src/apps/wallets/screens.py:99-126, `update_address`)
    model.show_wallet_address();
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

/// The box the spec gives the line of the address.
const LINE: (usize, usize, usize, usize) = (20, 478, 440, 48);

#[test]
fn the_screen_of_a_wallet_shows_the_line_of_its_address() {
    let (session, pixels) = on_the_wallet(true);
    let address = session.model().str_var("address");
    assert!(!address.is_empty(), "the wallet gave an address");
    assert_eq!(address, "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk");
    let ground = parse_color(&session.screen().background);
    assert!(
        ink_in(&pixels, LINE, ground) > 100,
        "the address in groups of six letters is drawn under its code: {}",
        format_addr(&address, 6, 4)
    );
}

#[test]
fn without_a_key_the_screen_shows_no_line() {
    let (session, pixels) = on_the_wallet(false);
    assert!(session.model().str_var("address").is_empty());
    let ground = parse_color(&session.screen().background);
    assert_eq!(ink_in(&pixels, LINE, ground), 0);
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

/// The arrows beside the code are buttons of the screen, and a tap on the one to the right takes
/// the next address: the panel sends the glyph it drew, and the model reads it as the symbol the
/// row names. On the first address the arrow to the left is inactive, as the legacy sets its
/// button (`set_state(lv.btn.STATE.INA)`, src/apps/wallets/screens.py:53-54, :99-104), drawn
/// half transparent, and a tap on it sends nothing (specte-rs #584: the arrows were not drawn,
/// and a tap there hit nothing; #594: it was drawn active and the tap refused).
#[test]
fn a_tap_on_the_arrow_beside_the_code_takes_the_next_address() {
    let (mut session, pixels) = on_the_wallet(true);
    let first = session.model().str_var("address");
    // the panel drew an arrow in each box, read back from the pixels: a button is a solid panel
    // of its colour, so inside its box, off the rounded corners, a pixel of another colour is
    // of its glyph (`button`, rust/board/render/src/draw.rs)
    for (x, y) in [(0usize, 253usize), (410, 253)] {
        let panel = parse_color(
            &session
                .screen()
                .buttons
                .iter()
                .find(|b| b.x as usize == x && b.y as usize == y)
                .expect("the box of an arrow")
                .color,
        );
        assert!(
            ink_in(&pixels, (x + 12, y + 12, 70 - 24, 70 - 24), panel) > 0,
            "an arrow drawn in the box at ({x}, {y})"
        );
    }
    let mut out = Vec::new();
    // the centres of the boxes `next` [410, 253, 70, 70] and `prev` [0, 253, 70, 70] of the
    // template
    session.tap(445, 288, &mut out);
    assert_eq!(session.model().vars.get("index"), Some(&Var::Int(1)));
    assert_ne!(session.model().str_var("address"), first);
    session.tap(35, 288, &mut out);
    assert_eq!(session.model().str_var("address"), first);
    assert_eq!(session.model().vars.get("index"), Some(&Var::Int(0)));
    assert_eq!(took(&out), [true, true]);
    // back on the first address the arrow to the left is not a button that can be pressed:
    // the box is half transparent, and a tap on it is not a click at all -- nothing is sent
    let left = session
        .screen()
        .buttons
        .iter()
        .find(|b| b.x == 0 && b.y == 253)
        .expect("the box of the arrow to the left")
        .clone();
    assert!(!left.enabled);
    let ground = parse_color(&session.screen().background);
    let solid = parse_color(&left.color);
    assert_ne!(
        pixels[288 * 480 + 12],
        solid,
        "the box is drawn half transparent"
    );
    assert_ne!(pixels[288 * 480 + 12], ground, "and it is drawn");
    session.tap(35, 288, &mut out);
    assert_eq!(session.model().vars.get("index"), Some(&Var::Int(0)));
    assert_eq!(took(&out), [true, true], "nothing was sent for the tap");
}

/// The warning the legacy shows under an address beyond the gap of its wallet
/// (`update_address`, src/apps/wallets/screens.py:113-117).
const GAP: &str = "This address exceeds the gap limit.\nYour watching wallet may not track balance received to it!";

/// The screen of the `Default` wallet with that warning, as the panel drew it.
fn on_the_wallet_beyond_the_gap() -> (Session, Vec<Rgb888>) {
    let spec = Spec::load();
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(Fixed));
    crypto
        .load_words(WORDS)
        .expect("the key of the test mnemonic");
    let mut model = Model::with_crypto(
        spec,
        "wallet.address",
        BTreeMap::from([
            ("network".to_string(), Var::Str("regtest".into())),
            ("wallet.name".to_string(), Var::Str("Default".into())),
        ]),
        Box::new(Still),
        Box::new(crypto),
    );
    model.show_wallet_address();
    // no path of the port sets it today (it keeps no gaps): the state, by hand
    model
        .vars
        .insert("warning".to_string(), Var::Str(GAP.into()));
    let session = Session::new(model);
    let mut pixels = vec![Rgb888::BLACK; 480 * 800];
    draw(
        &mut Canvas::new(&mut pixels, Size::new(480, 800)).expect("the panel's size"),
        session.screen(),
    );
    (session, pixels)
}

#[test]
fn the_warning_of_the_gap_is_cut_with_three_dots_on_the_panel() {
    // The second line of the warning is 58 characters. A glyph of the port at 16 px is 9
    // wide (`font_for`), so the line is 522 px in a row of 440, and the renderer cuts it
    // with three dots; the legacy, in a proportional font of 16, shows it whole (407 px).
    // The ledger says it (`DIV.label-cut-where-the-legacy-wraps`, specte-rs #623); this
    // reads the pixels, so that the day the row wraps, or the font narrows, it is red.
    let (session, pixels) = on_the_wallet_beyond_the_gap();
    let ground = parse_color(&session.screen().background);
    let glyph = font_for(16).character_size.width as i64;
    let long = GAP.lines().nth(1).expect("two lines").chars().count() as i64;
    assert_eq!((glyph, long, long * glyph), (9, 58, 522));
    let warning = session
        .screen()
        .labels
        .iter()
        .find(|l| l.text == GAP)
        .expect("the warning");
    let (y, h) = (warning.y as usize, warning.h as usize);
    assert_eq!(
        (warning.x, warning.w as i64, y as i64, h as i64),
        (20, 440, 541, 36)
    );
    // two lines of 18 in the box; the second is drawn in 45 glyphs and three dots, 432 px,
    // centred in the row: from x 24 to 456
    let second = (20, y + 18, 440, 18);
    assert!(
        ink_in(&pixels, second, ground) > 300,
        "the second line is drawn"
    );
    assert_eq!(
        ink_in(&pixels, (20, y + 18, 4, 18), ground),
        0,
        "nothing before x 24"
    );
    assert_eq!(
        ink_in(&pixels, (456, y + 18, 4, 18), ground),
        0,
        "nothing after x 456"
    );
    // and the line begins at x 24: the `Y` has ink in the first two columns of the line,
    // so with the two margins the width is 432 and no cut of fewer characters passes
    assert!(
        ink_in(&pixels, (24, y + 18, 2, 18), ground) > 0,
        "the line begins at x 24"
    );
    // the last three glyphs are dots: ink in the foot of the line alone, none above it
    let (foot, above) = ((429, y + 18 + 10, 27, 8), (429, y + 18, 27, 10));
    assert!(
        ink_in(&pixels, foot, ground) > 0,
        "the dots have ink in the foot of the line"
    );
    assert_eq!(
        ink_in(&pixels, above, ground),
        0,
        "no letter stands over the dots"
    );
}
