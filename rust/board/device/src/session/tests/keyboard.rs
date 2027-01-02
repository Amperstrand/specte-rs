//! The keyboard of a text screen under a finger, through [`Session::touch`] as the loop of the
//! firmware hands a reading over: a tap on a key types it, on the key the panel drew; a digit
//! key is sent as the device sends the digit of a keypad; the edge of a key is the key and the
//! pixel after it the next key; a finger that crosses to another key, that is down before the
//! panel was read, or that comes up on another screen taps nothing; a tap where no key is, is
//! silent. Before the keyboard these screens drew no key, and no tap typed anything
//! (SPECTER-KEYBOARD-05).
//!
//! A tap re-draws the screen (its text changed), and a screen drawn is one a finger that is
//! down at its first reading may have gone down before it was there (#515): so, as on the
//! device, the panel is read empty between two taps.

use super::*;
use crate::pointer::{Phase, Pointer, PointerEvent, Sample, Slide, MOVE_PX};
use specte_model::keyboard::{BACK, DONE};
use specte_model::KeyVm;

/// The panel tells the touch controller that the finger is at (`x`, `y`), or that it left
/// (`None`): one reading ([`Session::touch`]). The event the device made of it, and what it said.
fn finger(
    s: &mut Session,
    pointer: &mut Pointer,
    slide: &mut Slide,
    at: Option<(i64, i64)>,
) -> (Option<PointerEvent>, Vec<J>) {
    let reading = at.map(|(x, y)| Sample {
        x: x as i32,
        y: y as i32,
    });
    let mut out = Vec::new();
    let event = s.touch(pointer, slide, reading, &mut out);
    (event, parsed(out))
}

/// The panel read empty once: what the loop reads between two taps.
fn lifted(s: &mut Session, pointer: &mut Pointer, slide: &mut Slide) {
    let (event, said) = finger(s, pointer, slide, None);
    assert!(
        event.is_none() && said.is_empty(),
        "a panel without a finger tells nothing"
    );
}

/// A finger taps at (`x`, `y`): the panel is read empty, the finger comes down and goes up
/// without moving. What the device said when it went up.
fn tap_at(s: &mut Session, pointer: &mut Pointer, slide: &mut Slide, at: (i64, i64)) -> Vec<J> {
    lifted(s, pointer, slide);
    let (down, said) = finger(s, pointer, slide, Some(at));
    assert_eq!(
        down.map(|e| e.phase),
        Some(Phase::Down),
        "the finger is down"
    );
    assert!(
        said.is_empty(),
        "a finger that comes down presses nothing yet: {said:?}"
    );
    let (up, said) = finger(s, pointer, slide, None);
    assert_eq!(
        up.map(|e| (e.phase, e.tap)),
        Some((Phase::Up, true)),
        "the finger came up where it went down: a tap"
    );
    said
}

/// The key `key` of the screen as the panel draws it.
fn key_named(s: &Session, key: &str) -> KeyVm {
    s.screen()
        .keys
        .iter()
        .find(|k| k.key == key)
        .cloned()
        .unwrap_or_else(|| panic!("the key {key:?} is drawn"))
}

/// A finger taps the key `key` where the panel draws it: what the device said.
fn tap_key(s: &mut Session, pointer: &mut Pointer, slide: &mut Slide, key: &str) -> Vec<J> {
    let k = key_named(s, key);
    tap_at(s, pointer, slide, centre(k.x, k.y, k.w, k.h))
}

/// A finger taps each of the keys, in turn.
fn type_keys(s: &mut Session, keys: &[&str]) {
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    for key in keys {
        let said = tap_key(s, &mut pointer, &mut slide, key);
        assert_eq!(
            said.len(),
            2,
            "a screen and an acknowledgement per key: {said:?}"
        );
    }
}

/// What the device said of a key: its command and whether it was taken.
fn ack_of(said: &[J]) -> (String, bool) {
    let ack = said
        .iter()
        .find(|e| e["event"] == "ack")
        .expect("an acknowledgement");
    (
        ack["cmd"].as_str().unwrap_or_default().to_string(),
        ack["ok"] == true,
    )
}

const PASSPHRASE: &str = "input.passphrase";

#[test]
fn a_finger_types_on_the_keyboard_of_the_passphrase_screen() {
    let mut s = session(PASSPHRASE);
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    tap_key(&mut s, &mut pointer, &mut slide, "h");
    tap_key(&mut s, &mut pointer, &mut slide, "u");
    let said = tap_key(&mut s, &mut pointer, &mut slide, "n");
    assert_eq!(ack_of(&said), ("key".to_string(), true));
    type_keys(&mut s, &["t", "e", "r"]);
    assert_eq!(s.model().str_var("passphrase"), "hunter");
    // the screen shows what was typed
    assert_eq!(s.screen().areas[0].text, "hunter");
    assert_eq!(s.screen().areas[0].masked, false);
    // a digit of the keyboard goes into the same text, sent as the device sends a digit
    let said = tap_key(&mut s, &mut pointer, &mut slide, "5");
    assert_eq!(ack_of(&said), ("digits".to_string(), true));
    assert_eq!(s.model().str_var("passphrase"), "hunter5");
    assert_eq!(s.model().str_var("account_input"), "");
    // space, and the backspace
    let space = key_named(&s, "[    space    ]");
    tap_at(
        &mut s,
        &mut pointer,
        &mut slide,
        centre(space.x, space.y, space.w, space.h),
    );
    tap_key(&mut s, &mut pointer, &mut slide, "\u{F053}");
    assert_eq!(s.model().str_var("passphrase"), "hunter5");
    assert_eq!(s.model().state, PASSPHRASE, "the screen stays while typing");
}

#[test]
fn the_shift_and_the_pages_under_a_finger() {
    let mut s = session(PASSPHRASE);
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    tap_key(&mut s, &mut pointer, &mut slide, "\u{F077}");
    assert_eq!(
        key_named(&s, "q").text,
        "Q",
        "the letters are upper case on the screen"
    );
    tap_key(&mut s, &mut pointer, &mut slide, "q");
    assert_eq!(s.model().str_var("passphrase"), "Q");
    tap_key(&mut s, &mut pointer, &mut slide, "\u{F077}");
    assert_eq!(key_named(&s, "q").text, "q");
    tap_key(&mut s, &mut pointer, &mut slide, "q");
    assert_eq!(s.model().str_var("passphrase"), "Qq");
    tap_key(&mut s, &mut pointer, &mut slide, "#@");
    assert_eq!(key_named(&s, "!").text, "!");
    assert_eq!(
        s.screen().keys.iter().filter(|k| k.key == "q").count(),
        0,
        "the letters are not on the page of the symbols"
    );
    tap_key(&mut s, &mut pointer, &mut slide, "!");
    tap_key(&mut s, &mut pointer, &mut slide, "aA");
    tap_key(&mut s, &mut pointer, &mut slide, "z");
    assert_eq!(s.model().str_var("passphrase"), "Qq!z");
}

#[test]
fn the_edge_of_a_key_is_the_key_and_the_pixel_after_it_the_next_key() {
    let mut s = session(PASSPHRASE);
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    let one = key_named(&s, "1");
    let two = key_named(&s, "2");
    assert_eq!((one.x, one.w, two.x), (0, 48, 48));
    let row = one.y + one.h / 2;
    // the first pixel of the box is the first key, its last pixel too, and the next is the next key
    tap_at(&mut s, &mut pointer, &mut slide, (0, row));
    tap_at(&mut s, &mut pointer, &mut slide, (47, row));
    tap_at(&mut s, &mut pointer, &mut slide, (48, row));
    assert_eq!(s.model().str_var("passphrase"), "112");
    // the last key of a row takes what the division left, up to the last pixel of the box
    let ell = key_named(&s, "l");
    assert_eq!(
        (ell.x, ell.w),
        (9 * 48, 48),
        "the last key of the third row"
    );
    tap_at(&mut s, &mut pointer, &mut slide, (479, ell.y + ell.h / 2));
    assert_eq!(s.model().str_var("passphrase"), "112l");
    // the top pixel of the box is the first row and the last pixel of the screen the last row
    tap_at(&mut s, &mut pointer, &mut slide, (239, 480));
    assert_eq!(s.model().str_var("passphrase"), "112l5");
    tap_at(&mut s, &mut pointer, &mut slide, (239, 799));
    assert_eq!(
        s.model().str_var("passphrase"),
        "112l5 ",
        "the space key, the last row"
    );
}

#[test]
fn a_tap_where_no_key_is_is_silent() {
    let mut s = session(PASSPHRASE);
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    // the text area, the title, the note: above the keyboard
    for at in [(240, 185), (240, 30), (240, 80), (10, 470), (240, 479)] {
        let said = tap_at(&mut s, &mut pointer, &mut slide, at);
        assert!(said.is_empty(), "{at:?} is no widget: {said:?}");
    }
    assert_eq!(s.model().state, PASSPHRASE);
    assert_eq!(s.model().str_var("passphrase"), "");
}

#[test]
fn a_finger_that_crosses_to_another_key_taps_nothing() {
    let mut s = session(PASSPHRASE);
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    let (q, w) = (key_named(&s, "q"), key_named(&s, "w"));
    let (qx, qy) = centre(q.x, q.y, q.w, q.h);
    let (wx, wy) = centre(w.x, w.y, w.w, w.h);
    lifted(&mut s, &mut pointer, &mut slide);
    let (down, _) = finger(&mut s, &mut pointer, &mut slide, Some((qx, qy)));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    let (moved, _) = finger(&mut s, &mut pointer, &mut slide, Some((wx, wy)));
    assert_eq!(
        moved.map(|e| e.phase),
        Some(Phase::Move),
        "the finger is on the next key"
    );
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| (e.phase, e.tap)),
        Some((Phase::Up, false)),
        "a finger that slid does not tap"
    );
    assert!(said.is_empty(), "{said:?}");
    assert_eq!(s.model().str_var("passphrase"), "");
}

#[test]
fn a_finger_down_before_the_panel_was_read_taps_nothing() {
    let mut s = session(PASSPHRASE);
    // a tap draws the screen again: a finger down at the first reading after that belongs to
    // no screen (#515), and its lift is no tap
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    tap_key(&mut s, &mut pointer, &mut slide, "a");
    let q = key_named(&s, "q");
    let at = centre(q.x, q.y, q.w, q.h);
    let (down, _) = finger(&mut s, &mut pointer, &mut slide, Some(at));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(up.map(|e| e.tap), Some(false));
    assert!(said.is_empty(), "{said:?}");
    assert_eq!(
        s.model().str_var("passphrase"),
        "a",
        "nothing was typed by the stale finger"
    );
    // read empty once, the same place types
    tap_at(&mut s, &mut pointer, &mut slide, at);
    assert_eq!(s.model().str_var("passphrase"), "aq");
}

#[test]
fn a_finger_that_comes_up_on_another_screen_taps_nothing() {
    let mut s = session(PASSPHRASE);
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    let q = key_named(&s, "q");
    let at = centre(q.x, q.y, q.w, q.h);
    lifted(&mut s, &mut pointer, &mut slide);
    let (down, _) = finger(&mut s, &mut pointer, &mut slide, Some(at));
    assert_eq!(down.map(|e| e.phase), Some(Phase::Down));
    // under the resting finger the console leaves the screen
    ask(&mut s, r#"{"cmd":"click","text":"Back"}"#);
    assert_eq!(s.model().state, "menu.main");
    let (up, said) = finger(&mut s, &mut pointer, &mut slide, None);
    assert_eq!(
        up.map(|e| e.tap),
        Some(false),
        "a lift on another screen than the press"
    );
    assert!(
        said.is_empty(),
        "the menu under the finger is not tapped: {said:?}"
    );
    assert_eq!(s.model().state, "menu.main");
}

#[test]
fn done_under_a_finger_submits_what_was_typed() {
    let mut s = session(PASSPHRASE);
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    type_keys(&mut s, &["a", "b", "c"]);
    let said = tap_key(&mut s, &mut pointer, &mut slide, "\u{F00C} Done");
    // the console hears the key that was tapped; the model makes it the click on Done
    assert_eq!(ack_of(&said), ("key".to_string(), true));
    assert_eq!(
        s.model().state,
        "menu.main",
        "Done left the screen (the stack is empty here)"
    );
    assert_eq!(
        s.model().str_var("passphrase"),
        "",
        "the passphrase left with the screen"
    );
    assert!(s.screen().keys.is_empty(), "the menu has no keyboard");
}

#[test]
fn done_on_a_name_without_a_name_stays_and_the_warning_follows_the_finger() {
    let mut s = session("storage.name");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    let warning = |s: &Session| -> String {
        s.screen()
            .labels
            .iter()
            .find(|l| l.text.starts_with("Enter at least"))
            .map(|l| l.text.clone())
            .unwrap_or_default()
    };
    assert_eq!(warning(&s), "", "no warning while nothing was typed");
    let space = key_named(&s, "[    space    ]");
    tap_at(
        &mut s,
        &mut pointer,
        &mut slide,
        centre(space.x, space.y, space.w, space.h),
    );
    assert_eq!(s.model().str_var("seed name"), " ");
    assert_eq!(warning(&s), "Enter at least 1 non-space character");
    let said = tap_key(&mut s, &mut pointer, &mut slide, "\u{F00C} Done");
    assert_eq!(ack_of(&said), ("key".to_string(), true), "the key is taken");
    assert_eq!(
        s.model().state,
        "storage.name",
        "and the screen stays: a space is no name"
    );
    tap_key(&mut s, &mut pointer, &mut slide, "a");
    assert_eq!(warning(&s), "", "a name is there: no warning");
    assert_eq!(s.model().str_var("seed name"), " a");
    let said = tap_key(&mut s, &mut pointer, &mut slide, "\u{F00C} Done");
    assert_eq!(ack_of(&said), ("key".to_string(), true));
    assert_ne!(s.model().state, "storage.name", "Done leaves the screen");
    assert_eq!(
        s.model().str_var("seed name"),
        "a",
        "the name as Done returns it, stripped"
    );
}

#[test]
fn the_console_key_command_types_as_a_finger_does() {
    let mut by_command = session(PASSPHRASE);
    let (_, said) = ask(&mut by_command, r#"{"cmd":"key","value":"q"}"#);
    assert_eq!(said.len(), 2, "{said:?}");
    let (mut by_finger, mut pointer, mut slide) =
        (session(PASSPHRASE), Pointer::new(MOVE_PX), Slide::new());
    tap_key(&mut by_finger, &mut pointer, &mut slide, "q");
    assert_eq!(by_command.model().str_var("passphrase"), "q");
    assert_eq!(by_finger.model().str_var("passphrase"), "q");
    ask(&mut by_command, r#"{"cmd":"digits","value":"7"}"#);
    assert_eq!(by_command.model().str_var("passphrase"), "q7");
    ask(&mut by_command, r#"{"cmd":"key","value":"\uF053"}"#);
    assert_eq!(by_command.model().str_var("passphrase"), "q");
    // a key that is no key of the page shown is refused, and nothing is typed
    let (_, said) = ask(&mut by_command, r#"{"cmd":"key","value":"!"}"#);
    assert_eq!(by_command.model().str_var("passphrase"), "q");
    assert_eq!(
        said.iter()
            .find(|e| e["event"] == "ack")
            .map(|e| e["ok"].clone()),
        Some(json!(false)),
        "{said:?}"
    );
}

// ------------------------------------------------------- the recovery keyboard
//
// The keyboard of the recovery screen (`mnemonic.recover`) and its row of suggestions under a
// finger, as the legacy's `RecoverMnemonicScreen` acts (src/gui/screens/mnemonic.py:167-386).
// The phrase is the vector of BIP-39 the tree holds (vectors/external/bip39.json,
// trezor/python-mnemonic b57a5ad, `bip39.to_seed/mnemonic-01`).

const V12: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const NEXT_WORD: &str = "Next word";

/// A finger taps the suggestion `word` where the panel draws it.
fn tap_suggestion(s: &mut Session, pointer: &mut Pointer, slide: &mut Slide, word: &str) {
    let said = tap_key(s, pointer, slide, word);
    assert_eq!(ack_of(&said), ("key".to_string(), true), "{word}");
}

/// A finger types the twelve words of the vector: eleven by a tap on their suggestion, the
/// last letter by letter.
fn type_vector(s: &mut Session, pointer: &mut Pointer, slide: &mut Slide) {
    for _ in 0..11 {
        tap_suggestion(s, pointer, slide, "abandon");
    }
    type_keys(s, &["a", "b", "o", "u", "t"]);
}

#[test]
fn a_finger_types_a_recovery_phrase_and_done_takes_it_where_bip39_knows_it() {
    let (mut s, mut pointer, mut slide) = (
        session("mnemonic.recover"),
        Pointer::new(MOVE_PX),
        Slide::new(),
    );
    // nothing typed: the row suggests the first four words of the list, which share it — the
    // four buttons of the legacy's map; the `""` after them ends the map and is no button
    let first = key_named(&s, "abandon");
    assert_eq!((first.x, first.y, first.w, first.h), (0, 490, 120, 50));
    assert_eq!((first.text.as_str(), first.enabled), ("abandon", true));
    assert_eq!(
        key_named(&s, "q").text,
        "Q",
        "the letters of the keyboard draw themselves in upper case"
    );
    tap_suggestion(&mut s, &mut pointer, &mut slide, "abandon");
    assert_eq!(s.model().str_var("recover_text"), "abandon ");
    // the table shows the word
    let texts: Vec<&str> = s.screen().labels.iter().map(|l| l.text.as_str()).collect();
    assert!(
        texts.contains(&"abandon") && texts.contains(&"1"),
        "{texts:?}"
    );
    // the keyboard types its letters in lower case
    type_keys(&mut s, &["a", "b", "a"]);
    assert_eq!(s.model().str_var("recover_text"), "abandon aba");
    // four suggestions for "aba", then one cell of the row for "aband"
    type_keys(&mut s, &["n", "d"]);
    assert_eq!(
        key_named(&s, "abandon").w,
        480,
        "one candidate is one button of the row, as in the legacy's map"
    );
    assert!(
        s.screen().keys.iter().all(|k| k.key != "ability"),
        "ability is not suggested for aband"
    );
    // Next word completes the only candidate
    assert!(key_named(&s, NEXT_WORD).enabled);
    tap_key(&mut s, &mut pointer, &mut slide, NEXT_WORD);
    assert_eq!(s.model().str_var("recover_text"), "abandon abandon ");
    // from the start: the twelve words of the vector, and Done takes them
    let (mut s, mut pointer, mut slide) = (
        session("mnemonic.recover"),
        Pointer::new(MOVE_PX),
        Slide::new(),
    );
    type_vector(&mut s, &mut pointer, &mut slide);
    // the last word is the one typed, letter by letter: nothing follows it in the table until
    // "Next word" or a suggestion ends it (`MnemonicTable.add_char`, `autocomplete_word`)
    assert_eq!(
        s.model().str_var("recover_text"),
        format!("{}about", "abandon ".repeat(11))
    );
    // Done is a key now: it takes the phrase, and the screen it leaves to is the main menu
    assert!(key_named(&s, DONE).enabled);
    let said = tap_key(&mut s, &mut pointer, &mut slide, DONE);
    assert_eq!(ack_of(&said), ("key".to_string(), true));
    assert_eq!(s.model().state, "menu.main");
    assert_eq!(
        s.model().str_var("recover_text"),
        "",
        "the words left with the screen"
    );
}

/// A row without keys lays out nothing: where no word of the list begins as the word being
/// typed, the row of suggestions is empty, the keyboard is whole, and a tap in the row reaches
/// nothing.
#[test]
fn the_row_of_suggestions_is_empty_where_no_word_begins_so_and_a_tap_in_it_is_silent() {
    let mut s = session("mnemonic.recover");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    let row = |s: &Session| -> Vec<String> {
        s.screen()
            .keys
            .iter()
            .filter(|k| k.y == 490)
            .map(|k| k.key.clone())
            .collect()
    };
    // four words begin with "qu"
    type_keys(&mut s, &["q", "u"]);
    assert_eq!(row(&s), ["quality", "quantum", "quarter", "question"]);
    // "quw": no word of the list begins so — the row holds no key, and the keyboard is whole
    type_keys(&mut s, &["w"]);
    assert_eq!(s.model().str_var("recover_text"), "quw");
    assert!(row(&s).is_empty(), "{:?}", row(&s));
    assert_eq!(s.screen().keys.len(), 30, "the keyboard is still drawn");
    // a tap in the empty row reaches nothing: nothing is said, nothing changes
    let said = tap_at(&mut s, &mut pointer, &mut slide, (240, 515));
    assert!(said.is_empty(), "{said:?}");
    assert_eq!(s.model().str_var("recover_text"), "quw");
    // the backspace takes the letter, and the suggestions are back
    tap_key(&mut s, &mut pointer, &mut slide, "\u{F053}");
    assert_eq!(s.model().str_var("recover_text"), "qu");
    assert!(row(&s).iter().any(|k| k == "quality"), "{:?}", row(&s));
}

#[test]
fn an_inactive_key_takes_the_tap_and_does_nothing_with_it() {
    let mut s = session("mnemonic.recover");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    // nothing typed: Next word and Done are shown inactive
    assert!(!key_named(&s, NEXT_WORD).enabled);
    assert!(!key_named(&s, DONE).enabled);
    // a tap on either is taken — nothing is said, nothing under it is reached, nothing changes
    for key in [NEXT_WORD, DONE] {
        let said = tap_key(&mut s, &mut pointer, &mut slide, key);
        assert!(said.is_empty(), "{key}: {said:?}");
    }
    assert_eq!(s.model().state, "mnemonic.recover");
    assert_eq!(s.model().str_var("recover_text"), "");
    // and an action of the console that names an inactive key is refused: the key, and the
    // click its row would take
    for line in [
        r#"{"cmd":"key","value":"Next word"}"#,
        r#"{"cmd":"key","value":"\uF00C Done"}"#,
        r#"{"cmd":"click","text":"\uF00C Done"}"#,
    ] {
        let (_, said) = ask(&mut s, line);
        let ack = said
            .iter()
            .find(|e| e["event"] == "ack")
            .expect("an answer");
        assert_eq!(ack["ok"], json!(false), "{line}: {said:?}");
    }
    assert_eq!(s.model().state, "mnemonic.recover");
    // once the word being typed is whole, the same key is one a finger can press
    type_keys(&mut s, &["a", "b", "a", "n", "d", "o", "n"]);
    assert!(key_named(&s, NEXT_WORD).enabled);
    assert!(!key_named(&s, DONE).enabled, "one word is no phrase");
    tap_key(&mut s, &mut pointer, &mut slide, NEXT_WORD);
    assert_eq!(s.model().str_var("recover_text"), "abandon ");
}

#[test]
fn back_asks_before_it_leaves_a_phrase_and_the_answer_keeps_or_drops_it() {
    let mut s = session("mnemonic.recover");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    // nothing typed: Back leaves at once
    tap_key(&mut s, &mut pointer, &mut slide, BACK);
    assert_eq!(s.model().state, "menu.init");
    // a word typed: Back asks, and the question is a modal box with its two answers
    let mut s = session("mnemonic.recover");
    type_keys(&mut s, &["a", "b"]);
    tap_key(&mut s, &mut pointer, &mut slide, BACK);
    assert_eq!(s.model().state, "modal.mnemonic_exit");
    assert!(
        s.screen()
            .mboxes
            .iter()
            .any(|m| m.text.contains("Are you sure you want to exit?")),
        "{:?}",
        s.screen().mboxes
    );
    let stayed = tap_button(&mut s, "No, stay here");
    assert_eq!(stayed.len(), 2, "{stayed:?}");
    assert_eq!(s.model().state, "mnemonic.recover");
    assert_eq!(s.model().str_var("recover_text"), "ab", "the words stay");
    assert!(!key_named(&s, DONE).enabled);
    tap_key(&mut s, &mut pointer, &mut slide, BACK);
    assert_eq!(s.model().state, "modal.mnemonic_exit");
    tap_button(&mut s, "Yes, leave");
    assert_eq!(s.model().state, "menu.init");
    assert_eq!(
        s.model().str_var("recover_text"),
        "",
        "the words are forgotten"
    );
}

#[test]
fn the_fix_button_comes_on_the_screen_for_a_phrase_it_can_fix() {
    let mut s = session("mnemonic.recover");
    let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
    // nothing to fix: the button is off the screen, and no tap reaches it
    let fix = s
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == "fix")
        .expect("the button")
        .clone();
    assert!(fix.x < 0, "{fix:?}");
    // twelve words of the list with the checksum broken
    for _ in 0..11 {
        tap_suggestion(&mut s, &mut pointer, &mut slide, "abandon");
    }
    type_keys(&mut s, &["a", "b", "a", "n", "d", "o", "n"]);
    assert!(!key_named(&s, DONE).enabled);
    let fix = s
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == "fix")
        .expect("the button")
        .clone();
    assert_eq!((fix.x, fix.y), (173, 335), "under the table, on the left");
    assert!(fix.enabled);
    let said = tap_button(&mut s, "fix");
    assert_eq!(said.len(), 2, "{said:?}");
    assert_eq!(s.model().state, "mnemonic.recover");
    assert_eq!(
        s.model().str_var("recover_text"),
        V12,
        "the phrase with the checksum of its entropy"
    );
    assert!(key_named(&s, DONE).enabled);
    // the button is off the screen again: a tap where it stood is the table, and silent
    let fix = s
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == "fix")
        .expect("the button")
        .clone();
    assert!(fix.x < 0, "{fix:?}");
    let said = tap_at(&mut s, &mut pointer, &mut slide, (200, 360));
    assert!(said.is_empty(), "{said:?}");
    assert_eq!(s.model().str_var("recover_text"), V12);
}
