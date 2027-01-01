//! A tap on the Krux frontend lands by its place on the panel, and the panel draws what a
//! tap chooses between.
//!
//! The frontend says what a tap on each thing it drew does, by the row, by the key and by
//! the button a cell names (`App::tap_button`, `App::tap_key`): the two halves of a prompt
//! of the upstream are regions, and the keys of its keypad are letters. So the session asks
//! the frontend, as it does for the SeedSigner frontend; it does not look for the button of
//! the text that was tapped, as the widgets of the Specter frontend let it.
//!
//! Found in the review of the lane, where none of this was seen (the stories take no tap,
//! and the comparison reads the record of the screen, not the widgets the panel draws):
//! a tap on a Krux screen was found by its text, so a tap on a prompt was refused and a tap
//! on a letter of the keypad with it; the regions of a prompt were crossed, a tap on No
//! answering Yes; a tap on "<" or ">" of the pad of a setting did what Go does; and the
//! words of a prompt, the mark of the answer chosen and the status bar were in the record
//! alone, never on the panel.

#![cfg(feature = "krux")]

use core::sync::atomic::{AtomicU64, Ordering};

use specte_crypto::{Network, RealCrypto};
use specte_device::Session;
use specte_krux::Ui;
use specte_krux::layout::Draw;
use specte_krux::theme;
use specte_model::Clock;

/// The test mnemonic of the stories.
const TWELVE: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

const PRESS: &str = r#"{"cmd":"button","value":"PRESS"}"#;
const KEY1: &str = r#"{"cmd":"button","value":"KEY1"}"#;

struct Stepping;
impl Clock for Stepping {
    fn now_ns(&mut self) -> u64 {
        static STEP: AtomicU64 = AtomicU64::new(0);
        STEP.fetch_add(3_000_000_000, Ordering::Relaxed) + 3_000_000_000
    }
}

/// A line of the console, taken.
fn console_line(session: &mut Session, text: &str) {
    let mut lines: Vec<String> = Vec::new();
    session.command(text.as_bytes(), &mut lines, &mut ());
    assert!(lines.iter().any(|l| l.contains(r#""ok":true"#)), "`{text}` was not taken: {lines:?}");
}

/// The name of the screen that is up.
fn screen_state(session: &Session) -> &'static str {
    session.krux_state().expect("the Krux frontend is up")
}

/// A tap on the panel at (`x`, `y`), as the console, the window and the page make it: it lands
/// on something, and nothing it says is a refusal.
fn tap(session: &mut Session, at: (i64, i64)) -> Vec<String> {
    let mut lines: Vec<String> = Vec::new();
    session.tap(at.0, at.1, &mut lines);
    assert!(
        !lines.is_empty() && !lines.iter().any(|l| l.contains(r#""ok":false"#)),
        "the tap at {at:?} landed on nothing or was refused: {lines:?}"
    );
    lines
}

/// Where the screen that is up draws a word: the place of its first letter.
fn place(session: &Session, word: &str) -> (i64, i64) {
    let draws = session.krux_draws().expect("the Krux frontend is up");
    draws
        .iter()
        .rev()
        .find_map(|d| match d {
            Draw::Text { x, y, text } if text.as_str() == word => Some((*x, *y)),
            _ => None,
        })
        .unwrap_or_else(|| panic!("`{word}` is not drawn: {draws:?}"))
}

/// The button of the screen that is up whose text is `text`, and the centre of its box.
fn button(session: &Session, text: &str) -> ((i64, i64), String) {
    let screen = session.screen();
    let found = screen.buttons.iter().find(|b| b.text == text).unwrap_or_else(|| panic!("no button `{text}` on this screen"));
    ((found.x + found.w / 2, found.y + found.h / 2), found.color.clone())
}

fn within(x: i64, y: i64, w: i64, h: i64, px: i64, py: i64) -> bool {
    px >= x && px < x + w && py >= y && py < y + h
}

/// A session of the Krux frontend, the disclaimer acknowledged and its buttons awake: the
/// Login menu is up.
fn login() -> Session {
    let ui = Ui::new(Box::new(RealCrypto::new(Network::Main)), Box::new(Stepping), "main", theme::WIDTH, theme::HEIGHT).acknowledged();
    let mut session = Session::with_krux(ui);
    let _ = session.opening();
    assert_eq!(screen_state(&session), "menu.login");
    // the first press of a button only wakes the buttons, as on the device
    console_line(&mut session, PRESS);
    assert_eq!(screen_state(&session), "menu.login", "the first press wakes the buttons and does nothing else");
    session
}

/// The same, the test mnemonic read: the Home menu is up.
fn home() -> Session {
    let mut session = login();
    console_line(&mut session, &format!(r#"{{"cmd":"mnemonic","value":"{TWELVE}"}}"#));
    assert_eq!(screen_state(&session), "menu.home");
    session
}

/// A session at the prompt of Reboot, the last row of the Home menu.
fn at_reboot_prompt() -> Session {
    let mut session = home();
    for _ in 0..5 {
        console_line(&mut session, KEY1);
    }
    console_line(&mut session, PRESS);
    assert_eq!(screen_state(&session), "home.reboot");
    session
}

#[test]
fn a_tap_on_a_half_of_a_prompt_answers_that_half() {
    let mut session = at_reboot_prompt();
    let no = place(&session, "No");
    tap(&mut session, no);
    assert_eq!(screen_state(&session), "menu.home", "a tap on No comes back to the menu");

    let mut session = at_reboot_prompt();
    let yes = place(&session, "Yes");
    tap(&mut session, yes);
    assert_eq!(screen_state(&session), "power.off", "a tap on Yes reboots, as the button that says Yes does");
}

#[test]
fn the_panel_draws_the_words_of_a_prompt_and_the_answer_chosen() {
    let session = at_reboot_prompt();
    // the answer is Yes at first, and the buttons are awake: Yes is the one marked
    let (yes_at, yes_color) = button(&session, "Yes");
    let (no_at, no_color) = button(&session, "No");
    assert_eq!(yes_color, theme::GO, "Yes is the answer: it is marked in its colour");
    assert_eq!(no_color, theme::BACKGROUND, "No is not the answer: it is not marked");
    // each word is tapped inside its own region
    assert!(within(0, 0, theme::WIDTH / 2, theme::HEIGHT, yes_at.0, yes_at.1), "Yes is on the left of the panel: {yes_at:?}");
    assert!(within(theme::WIDTH / 2, 0, theme::WIDTH / 2, theme::HEIGHT, no_at.0, no_at.1), "No is on the right: {no_at:?}");
    assert!(place(&session, "Yes").0 < theme::WIDTH / 2 && place(&session, "No").0 >= theme::WIDTH / 2, "the words are drawn where their regions are");
}

#[test]
fn a_tap_on_a_key_of_the_keypad_types_a_letter() {
    let mut session = home();
    // Wallet, then its Passphrase, which asks before its menu opens
    console_line(&mut session, KEY1);
    console_line(&mut session, KEY1);
    console_line(&mut session, PRESS);
    assert_eq!(screen_state(&session), "menu.wallet");
    console_line(&mut session, KEY1);
    console_line(&mut session, PRESS);
    assert_eq!(screen_state(&session), "wallet.passphrase.ask");
    let yes = place(&session, "Yes");
    tap(&mut session, yes);
    assert_eq!(screen_state(&session), "menu.passphrase", "a tap on Yes opens the menu of the passphrase");
    // a tap puts the buttons to sleep: the first press wakes them
    console_line(&mut session, PRESS);
    assert_eq!(screen_state(&session), "menu.passphrase");
    console_line(&mut session, PRESS);
    assert_eq!(screen_state(&session), "passphrase.entry");

    // the centre of the first key the buffer takes that no button lies over
    let at = {
        let screen = session.screen();
        screen
            .keys
            .iter()
            .filter(|k| !k.key.is_empty())
            .find_map(|k| {
                let centre = (k.x + k.w / 2, k.y + k.h / 2);
                let under_a_button = screen.buttons.iter().any(|b| within(b.x, b.y, b.w, b.h, centre.0, centre.1));
                (!under_a_button).then_some(centre)
            })
            .expect("the keypad draws a key the buffer takes")
    };
    let lines = tap(&mut session, at);
    assert!(
        lines.iter().any(|l| l.contains("typed=1")),
        "a tap on a letter of the keypad types it: {lines:?}"
    );
}

#[test]
fn a_tap_on_the_pad_of_a_setting_is_the_button_it_names() {
    let mut session = login();
    // Settings, its Default Wallet, and the Network
    console_line(&mut session, KEY1);
    console_line(&mut session, KEY1);
    console_line(&mut session, PRESS);
    assert_eq!(screen_state(&session), "menu.settings");
    console_line(&mut session, PRESS);
    assert_eq!(screen_state(&session), "menu.settings.default_wallet");
    console_line(&mut session, PRESS);
    assert_eq!(screen_state(&session), "settings.value");
    let (next, _) = button(&session, ">");
    tap(&mut session, next);
    assert_eq!(screen_state(&session), "settings.value", "a tap on > turns the value and stays, as PAGE does");
    let (prev, _) = button(&session, "<");
    tap(&mut session, prev);
    assert_eq!(screen_state(&session), "settings.value", "a tap on < turns the value back, as PAGE_PREV does");
    let (go, _) = button(&session, "Go");
    tap(&mut session, go);
    assert_eq!(screen_state(&session), "menu.settings.default_wallet", "a tap on Go keeps the value, as PRESS does");
}
