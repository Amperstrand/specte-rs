//! Panel tap tests: buttons, empty areas, keypad digits, PIN submission, clear/backspace, switches.

use super::*;

fn tap_key(s: &mut Session, key: &str) -> Vec<J> {
    let k = s
        .screen()
        .keys
        .iter()
        .find(|k| k.key == key)
        .expect("the key");
    let (x, y) = centre(k.x, k.y, k.w, k.h);
    let mut out = Vec::new();
    s.tap(x, y, &mut out);
    parsed(out)
}

fn tap_switch(s: &mut Session, rank: usize) -> Vec<J> {
    let switch = s.screen().switches[rank].clone();
    let (x, y) = centre(switch.x, switch.y, switch.w, switch.h);
    let mut out = Vec::new();
    s.tap(x, y, &mut out);
    parsed(out)
}

#[test]
fn a_tap_on_a_button_does_what_the_command_does() {
    let mut by_tap = session("menu.main");
    let tapped = tap_button(&mut by_tap, "Wallets");
    let mut by_command = session("menu.main");
    let (_, commanded) = ask(&mut by_command, r#"{"cmd":"click","text":"Wallets"}"#);
    assert_eq!(tapped, commanded);
    assert_eq!(by_tap.model().state, "wallets.list");
}

#[test]
fn a_tap_that_lands_on_nothing_is_silent() {
    let mut s = session("menu.main");
    for (x, y) in [(-5, -5), (470, 2)] {
        let mut out = Vec::new();
        s.tap(x, y, &mut out);
        assert!(out.is_empty(), "({x}, {y}) is no widget");
    }
    assert_eq!(s.model().state, "menu.main");
}

#[test]
fn a_tap_on_a_key_of_the_keypad_types_the_digit() {
    let mut s = session("pin.setup.choose");
    let seven = s
        .screen()
        .keys
        .iter()
        .find(|k| k.key == "7")
        .expect("a 7")
        .clone();
    let (x, y) = centre(seven.x, seven.y, seven.w, seven.h);
    let mut out = Vec::new();
    s.tap(x, y, &mut out);
    // the keypad does not move while the screen stays: the same place is the 7 again
    s.tap(x, y, &mut out);
    assert_eq!(s.model().typed(), "77");
    let out = parsed(out);
    assert_eq!(out.len(), 4, "a screen and an acknowledgement per tap");
    assert_eq!(
        (
            out[1]["cmd"].clone(),
            out[1]["ok"].clone(),
            out[1]["seq"].clone()
        ),
        (json!("digits"), json!(true), json!(1))
    );
    assert_eq!(out[3]["seq"], 2);
    assert_eq!(s.screen().areas[0].text, "\u{25cf}\u{25cf}");
}

#[test]
fn a_tap_on_next_of_a_pin_screen_submits_the_digits_typed() {
    let mut s = session("pin.setup.choose");
    let mut out = Vec::new();
    for digit in ["1", "2", "3", "4"] {
        let k = s
            .screen()
            .keys
            .iter()
            .find(|k| k.key == digit)
            .expect("the key")
            .clone();
        let (x, y) = centre(k.x, k.y, k.w, k.h);
        s.tap(x, y, &mut out);
    }
    assert_eq!(s.model().typed(), "1234");
    let next = s
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == "Next")
        .expect("Next")
        .clone();
    let (x, y) = centre(next.x, next.y, next.w, next.h);
    let before = out.len();
    s.tap(x, y, &mut out);
    assert_eq!(s.model().state, "pin.setup.confirm");
    let out = parsed(out.split_off(before));
    // one acknowledgement, for the PIN: the refused click is not reported
    assert_eq!(out.len(), 2);
    assert_eq!(out[0]["event"], "screen");
    assert_eq!(
        out[1],
        json!({"event": "ack", "cmd": "pin", "ok": true, "error": null, "seq": 5})
    );
    // the next screen starts empty
    assert_eq!(
        (
            s.model().typed().as_str(),
            s.screen().areas[0].text.as_str()
        ),
        ("", "")
    );
}

#[test]
fn a_tap_on_next_of_an_empty_pin_submits_the_empty_pin_as_the_legacy_screen_does() {
    // neither the legacy PIN screen nor the model looks at the length: an empty entry goes through
    let mut s = session("pin.setup.choose");
    let out = tap_button(&mut s, "Next");
    assert_eq!(
        out.len(),
        2,
        "a screen and one acknowledgement, for the PIN"
    );
    assert_eq!(out[1]["cmd"], "pin");
    assert_eq!(out[1]["ok"], true);
    assert_eq!(s.model().state, "pin.setup.confirm");
}

#[test]
fn a_tap_on_the_clear_key_starts_the_entry_over() {
    let mut s = session("pin.setup.choose");
    tap_key(&mut s, "1");
    tap_key(&mut s, "2");
    assert_eq!(s.model().typed(), "12");
    let out = tap_key(&mut s, "\u{F00D}");
    assert_eq!(out[1]["cmd"], "key");
    assert_eq!(
        (s.model().typed().as_str(), s.model().state.as_str()),
        ("", "pin.setup.choose")
    );
}

#[test]
fn the_clear_key_as_a_command_starts_the_entry_over_too() {
    let mut s = session("pin.setup.choose");
    ask(&mut s, r#"{"cmd":"digits","value":"12"}"#);
    assert_eq!(s.model().typed(), "12");
    let (_, out) = ask(&mut s, "{\"cmd\":\"key\",\"value\":\"\u{F00D}\"}");
    assert_eq!(
        (out[1]["ok"].clone(), out[1]["cmd"].clone()),
        (json!(true), json!("key"))
    );
    assert_eq!(s.model().typed(), "");
}

/// A tap on the left arrow of a numeric keypad takes the last digit of the entry: the
/// console says the screen, then `key`, and the screen stays, as the legacy's
/// `NumericScreen` does (src/gui/screens/input.py:459-460).
#[test]
fn a_tap_on_the_left_arrow_takes_the_last_digit() {
    let mut s = session("numeric.account");
    ask(&mut s, r#"{"cmd":"digits","value":"12"}"#);
    assert_eq!(s.model().str_var("account_input"), "12");
    let out = tap_key(&mut s, "\u{F053}");
    assert_eq!(
        out.len(),
        2,
        "a screen and one acknowledgement, for the key"
    );
    assert_eq!(
        (
            out[0]["event"].clone(),
            out[1]["cmd"].clone(),
            out[1]["ok"].clone()
        ),
        (json!("screen"), json!("key"), json!(true))
    );
    assert_eq!(
        (
            s.screen().areas[0].text.as_str(),
            s.model().str_var("account_input").as_str(),
            s.model().state.as_str()
        ),
        ("1", "1", "numeric.account")
    );
}

#[test]
fn a_tap_on_a_switch_sends_the_toggle_row_of_its_state() {
    let mut s = session("mnemonic.new");
    assert_eq!(s.screen().switches[0].action, "toggle");
    assert!(!s.screen().switches[0].on);
    let out = tap_switch(&mut s, 0);
    assert!(s.screen().switches[0].on, "the switch turned");
    assert_eq!(s.model().state, "mnemonic.new", "the screen stays");
    assert_eq!(out.len(), 2);
    assert_eq!(
        (out[1]["cmd"].clone(), out[1]["ok"].clone()),
        (json!("click"), json!(true))
    );
    // the row sets the word count to 24, it does not flip back: a second tap leaves it on
    let out = tap_switch(&mut s, 0);
    assert!(s.screen().switches[0].on);
    assert_eq!(out[1]["ok"], true);
}

#[test]
fn a_switch_the_model_has_no_row_for_is_refused_as_its_command_is() {
    // The QR scanner settings toggle through `toggle` rows, which the model has no action for;
    // the simulator's window answers the same way. Recorded for the model's owner.
    let mut s = session("host.settings.qr");
    let switch = s.screen().switches[0].clone();
    assert_eq!(switch.action, "toggle");
    let mut by_command = session("host.settings.qr");
    let (_, commanded) = ask(&mut by_command, r#"{"cmd":"click","text":"toggle"}"#);
    assert_eq!(commanded.len(), 1);
    assert_eq!(commanded[0]["ok"], false);
    assert_eq!(tap_switch(&mut s, 0), commanded);
    assert_eq!(
        s.screen().switches[0].on,
        switch.on,
        "the switch did not turn"
    );
}
