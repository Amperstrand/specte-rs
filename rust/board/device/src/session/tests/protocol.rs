//! Line protocol tests: opening screen, commands, sequencing, errors, noise, quit, trace bound.

use super::*;

#[test]
fn the_first_screen_is_the_one_the_model_boots_into() {
    let mut s = session("boot");
    let event: J = serde_json::from_str(&s.opening()).expect("JSON");
    assert_eq!(event["event"], "screen");
    assert_eq!(event["seq"], 1);
    assert_eq!(event["title"], "Choose your PIN code");
    assert_eq!(
        s.model().state,
        "pin.setup.choose",
        "no PIN set: the setup screen"
    );
    assert!(s.take_screen().is_some(), "the panel has a screen to draw");
    assert!(s.take_screen().is_none(), "and it is told once");
}

#[test]
fn a_click_answers_with_the_new_screen_then_an_acknowledgement() {
    let mut s = session("menu.main");
    let (flow, out) = ask(&mut s, r#"{"cmd":"click","text":"Wallets"}"#);
    assert_eq!(flow, Flow::Open);
    assert_eq!(out.len(), 2);
    assert_eq!(out[0]["event"], "screen");
    assert_eq!(out[0]["seq"], 1);
    assert_eq!(
        out[1],
        json!({"event": "ack", "cmd": "click", "ok": true, "error": null, "seq": 1})
    );
    assert_eq!(s.model().state, "wallets.list");
    assert!(s.take_screen().is_some(), "the new screen is drawn");
}

#[test]
fn a_command_the_model_refuses_answers_once_and_the_sequence_stays() {
    let mut s = session("menu.main");
    s.opening();
    assert!(s.take_screen().is_some(), "the first screen");
    let (_, out) = ask(&mut s, r#"{"cmd":"click","text":"No such button"}"#);
    assert_eq!(out.len(), 1);
    assert_eq!(out[0]["event"], "ack");
    assert_eq!(out[0]["cmd"], "click");
    assert_eq!(out[0]["ok"], false);
    assert_eq!(out[0]["seq"], 1, "the sequence did not move");
    assert_eq!(
        out[0]["error"],
        "no transition for \"click\" in state \"menu.main\""
    );
    assert!(s.take_screen().is_none(), "nothing new to draw");
}

#[test]
fn an_unknown_command_is_refused() {
    let mut s = session("menu.main");
    let (_, out) = ask(&mut s, r#"{"cmd":"fly"}"#);
    assert_eq!(
        out,
        [json!({"event": "ack", "cmd": "fly", "ok": false, "error": "unknown command", "seq": 0})]
    );
}

#[test]
fn screen_is_sent_again_with_the_next_sequence() {
    let mut s = session("menu.main");
    let (_, out) = ask(&mut s, r#"{"cmd":"screen"}"#);
    assert_eq!(out.len(), 2);
    assert_eq!(
        (
            out[0]["event"].clone(),
            out[0]["seq"].clone(),
            out[1]["seq"].clone()
        ),
        (json!("screen"), json!(1), json!(1))
    );
    let (_, again) = ask(&mut s, r#"{"cmd":"screen"}"#);
    assert_eq!(again[0]["seq"], 2);
    assert_eq!(s.model().state, "menu.main");
}

#[test]
fn a_bare_value_is_set_as_the_legacy_console_takes_it() {
    let mut s = session("menu.main");
    // with the carriage return a terminal adds
    let (_, out) = ask(&mut s, "\"Wallets\"\r");
    assert_eq!(out.len(), 2);
    assert_eq!(out[1]["ok"], true);
    assert_eq!(s.model().state, "wallets.list");
}

#[test]
fn a_line_that_is_not_json_is_answered_not_ignored() {
    let mut s = session("menu.main");
    let (_, out) = ask(&mut s, "hello");
    assert_eq!(out.len(), 1);
    assert_eq!(out[0]["event"], "ack");
    assert_eq!(out[0]["ok"], false);
    assert_eq!(out[0]["line"], "hello");
    assert!(out[0]["error"]
        .as_str()
        .unwrap()
        .starts_with("bad command: "));
}

#[test]
fn an_empty_line_and_line_noise_are_ignored() {
    let mut s = session("menu.main");
    for line in ["", "\0 \t\r\n", "\0\0"] {
        assert_eq!(ask(&mut s, line), (Flow::Open, vec![]), "{line:?}");
    }
}

#[test]
fn quit_ends_the_session() {
    let mut s = session("menu.main");
    let (flow, out) = ask(&mut s, "quit");
    assert_eq!(flow, Flow::Quit);
    assert_eq!(
        out,
        [json!({"event": "ack", "cmd": "quit", "ok": true, "error": null, "seq": 0})]
    );
}

#[test]
fn the_way_the_model_keeps_is_bounded() {
    let mut s = session("pin.setup.choose");
    for _ in 0..WAY_KEPT + 20 {
        ask(&mut s, r#"{"cmd":"digits","value":"1"}"#);
    }
    assert_eq!(s.model().trace.len(), WAY_KEPT);
    assert_eq!(s.model().trace.last().unwrap().state, "pin.setup.choose");
}

#[test]
fn a_pin_command_from_the_harness_is_taken_as_it_is() {
    // on a masked screen a refused click stays refused when it comes over the line:
    // only a finger's tap is read as "submit"
    let mut s = session("pin.setup.choose");
    let (_, out) = ask(&mut s, r#"{"cmd":"click","text":"Next"}"#);
    assert_eq!(out.len(), 1);
    assert_eq!(
        (out[0]["ok"].clone(), out[0]["cmd"].clone()),
        (json!(false), json!("click"))
    );
    let (_, out) = ask(&mut s, r#"{"cmd":"pin","value":"1234"}"#);
    assert_eq!(out.len(), 2);
    assert_eq!(out[1]["ok"], true);
    assert_eq!(s.model().state, "pin.setup.confirm");
}
