//! The keys of a screen's keypad in what the device says of its screen. The legacy's trace
//! lists the keys of a keyboard among the buttons, each marked a key ("keyboard (btnm) keys
//! behave like buttons for the user", hil/trace_board.py:465-473). The device said the buttons
//! of the state alone: on the screen of a custom derivation it said no control, where the
//! legacy said `Back`.

use std::collections::BTreeMap;

use serde_json::{json, Value as J};
use specte_device::{Board, Session};
use specte_model::{Clock, Model, Spec, VectorCrypto};

/// A clock that does not move: no screen here waits for one.
struct Still;

impl Clock for Still {
    fn now_ns(&mut self) -> u64 {
        0
    }
}

struct TestBoard;

impl Board for TestBoard {
    fn status(&mut self) -> J {
        json!({ "sd": false })
    }

    fn identity(&mut self) -> J {
        json!({ "board": "loopback", "wallet": false, "crypto": "vector" })
    }
}

/// The device on a screen.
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

/// What the console hears, once the harness sends the line.
fn hears(session: &mut Session, line: &str) -> Vec<J> {
    let mut out = Vec::new();
    session.command(line.as_bytes(), &mut out, &mut TestBoard);
    out.into_iter()
        .map(|raw| serde_json::from_str(&raw).expect("a json event"))
        .collect()
}

/// The screen the console hears of.
fn screen(session: &mut Session) -> J {
    let events = hears(session, r#"{"cmd":"screen"}"#);
    events
        .into_iter()
        .find(|e| e["event"] == "screen")
        .expect("a screen event")
}

/// The keys among the buttons of an event: what was said of the keypad.
fn keys_of(event: &J) -> Vec<String> {
    event["buttons"]
        .as_array()
        .expect("the buttons")
        .iter()
        .filter(|b| b["key"].as_bool() == Some(true))
        .map(|b| b["text"].as_str().unwrap_or("").to_string())
        .collect()
}

#[test]
fn the_device_says_the_keys_of_its_keypad_as_the_legacy_does() {
    let mut session = on("derivation.input");
    let event = screen(&mut session);
    // the keys in the order they stand on the screen, each marked a key
    assert_eq!(
        keys_of(&event),
        [
            "1", "2", "3", "\u{F053}", "4", "5", "6", "h", "7", "8", "9", "/", "Back", "0",
            "\u{F00D}", "\u{F00C}"
        ]
    );
    // the word among them is a control a harness finds, as on the legacy's screen
    assert!(event["buttons"]
        .as_array()
        .expect("the buttons")
        .iter()
        .any(|b| b["text"] == json!("Back") && b["key"] == json!(true) && b["value"].is_null()));
}

#[test]
fn the_device_says_the_pin_pad_as_the_legacy_does_and_not_the_order_it_rolled() {
    let mut session = on("pin.setup.choose");
    let event = screen(&mut session);
    // "shuffled digits: the order is secret by design, only the keys are known"
    // (hil/trace_board.py:496-498): the digits ascending, then the clear key
    assert_eq!(
        keys_of(&event),
        ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "\u{F00D}"]
    );
}

#[test]
fn a_screen_without_a_keypad_says_its_buttons_alone() {
    let mut session = on("menu.main");
    let event = screen(&mut session);
    assert!(keys_of(&event).is_empty());
    assert!(event["buttons"]
        .as_array()
        .expect("the buttons")
        .iter()
        .all(|b| b["key"].is_null()));
}

#[test]
fn the_back_the_device_says_is_the_back_that_leaves_the_screen() {
    let mut session = on("derivation.input");
    let event = screen(&mut session);
    assert!(keys_of(&event).contains(&"Back".to_string()));
    hears(&mut session, r#"{"cmd":"key","value":"Back"}"#);
    assert_ne!(
        session.model().state,
        "derivation.input",
        "the key the device said leaves the screen"
    );
}
