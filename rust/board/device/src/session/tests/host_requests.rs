//! Host request tests: immediate replies, driven confirmation, waiting on the panel, cancellation.

use super::*;

/// A request that needs no screen is answered on the line: the answer, then the
/// acknowledgement, and no screen.
#[test]
fn a_request_of_the_host_that_needs_no_screen_is_answered_on_the_line() {
    let mut s = session("menu.main");
    let (flow, out) = ask(&mut s, r#"{"cmd":"host","request":"fingerprint"}"#);
    assert_eq!(flow, Flow::Open);
    assert_eq!(out.len(), 2);
    assert_eq!(
        out[0],
        json!({"event": "host", "seq": 0, "result": "73c5da0a"})
    );
    assert_eq!(
        out[1],
        json!({"event": "ack", "cmd": "host", "ok": true, "error": null, "seq": 0})
    );
    assert!(!s.model().in_host_request());
}

/// With a confirm label the request is driven to its end, every screen on the way is
/// sent, and the answer comes before the acknowledgement.
#[test]
fn a_request_with_a_confirm_label_is_driven_to_its_end() {
    let mut s = session("menu.main");
    let (request, signed) = example_sign();
    let line = json!({"cmd": "host", "request": request, "confirm": "Confirm"}).to_string();
    let (flow, out) = ask(&mut s, &line);
    assert_eq!(flow, Flow::Open);
    let shown: Vec<&str> = out
        .iter()
        .filter(|e| e["event"] == "screen")
        .map(|e| e["template"].as_str().unwrap())
        .collect();
    assert_eq!(
        shown,
        ["transaction", "menu"],
        "no alert on the way: {out:?}"
    );
    let answer = &out[out.len() - 2];
    assert_eq!(answer["event"], "host");
    assert_eq!(answer["result"], signed);
    let ack = out.last().unwrap();
    assert_eq!(
        (ack["event"].clone(), ack["ok"].clone(), ack["cmd"].clone()),
        (json!("ack"), json!(true), json!("host"))
    );
    assert_eq!(ack["seq"], out[0]["seq"].as_u64().unwrap() + 1);
    assert_eq!(s.model().state, "menu.main");
    assert!(!s.model().in_host_request());
}

/// Without a confirm label the request waits for the user: its screen is sent, a tap on
/// the panel goes on, and the answer comes before the acknowledgement of the tap that
/// finished it. While it waits, the next request is refused.
#[test]
fn a_request_without_a_confirm_label_waits_for_the_user() {
    let mut s = session("menu.main");
    let (flow, out) = ask(
        &mut s,
        r#"{"cmd":"host","request":"sign cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V"}"#,
    );
    assert_eq!(flow, Flow::Open);
    assert_eq!(out.len(), 2);
    assert_eq!(
        (out[0]["event"].clone(), out[0]["template"].clone()),
        (json!("screen"), json!("transaction"))
    );
    assert_eq!(out[1]["event"], "ack");
    let (flow, refused) = ask(&mut s, r#"{"cmd":"host","request":"fingerprint"}"#);
    assert_eq!((flow, refused.len()), (Flow::Open, 1));
    assert_eq!(refused[0]["ok"], false);
    // a finger taps Cancel
    let out = tap_button(&mut s, "Cancel");
    assert_eq!(out.len(), 3, "{out:?}");
    assert_eq!(out[0]["event"], "screen");
    assert_eq!(out[1]["event"], "host");
    assert_eq!(out[1]["result"], "error: User cancelled");
    assert_eq!(out[1]["seq"], out[2]["seq"]);
    assert_eq!(out[2]["event"], "ack");
    assert_eq!(s.model().state, "menu.main");
    // the request is over: the next one is taken
    let (_, out) = ask(&mut s, r#"{"cmd":"host","request":"fingerprint"}"#);
    assert_eq!(out[0]["result"], "73c5da0a");
}

/// A request whose screens answer nothing by themselves (the words a host sends are
/// shown, and confirmed or turned down on the device) is answered all the same when the
/// user is done, and the line is free for the next one.
#[test]
fn a_request_that_only_the_user_decides_is_answered_when_the_user_is_done() {
    let words = "import_mnemonic abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
    let mut s = session("menu.main");
    let (flow, out) = ask(
        &mut s,
        &json!({ "cmd": "host", "request": words }).to_string(),
    );
    assert_eq!(flow, Flow::Open);
    assert_eq!(out.len(), 2);
    assert_eq!(
        (out[0]["event"].clone(), out[0]["template"].clone()),
        (json!("screen"), json!("mnemonic_prompt"))
    );
    assert_eq!(out[1]["event"], "ack");
    let (_, refused) = ask(&mut s, r#"{"cmd":"host","request":"fingerprint"}"#);
    assert_eq!((refused.len(), refused[0]["ok"].clone()), (1, json!(false)));
    let out = tap_button(&mut s, "Cancel");
    assert_eq!(out.len(), 3, "{out:?}");
    assert_eq!(
        out[1],
        json!({"event": "host", "seq": out[2]["seq"], "result": "error: User cancelled"})
    );
    assert_eq!(s.model().state, "menu.main");
    let (_, out) = ask(&mut s, r#"{"cmd":"host","request":"fingerprint"}"#);
    assert_eq!(out[0]["result"], "73c5da0a", "the line is free again");

    // confirmed: the words are the key from now on, and the host hears a success
    let mut s = session("menu.main");
    ask(
        &mut s,
        &json!({ "cmd": "host", "request": words }).to_string(),
    );
    let out = tap_button(&mut s, "Confirm");
    assert_eq!(out.len(), 3, "{out:?}");
    assert_eq!(out[1]["result"], "success");
    assert_eq!(out[2]["ok"], true);
    assert_eq!(s.model().state, "menu.main");
}

/// A label the user turns down on the panel is not the device's label.
#[test]
fn a_label_turned_down_on_the_panel_is_not_the_label() {
    let mut s = session("menu.main");
    ask(&mut s, r#"{"cmd":"host","request":"setlabel Bar"}"#);
    let out = tap_button(&mut s, "Cancel");
    assert_eq!(out[1]["result"], "error: User cancelled");
    let (_, out) = ask(&mut s, r#"{"cmd":"host","request":"getlabel"}"#);
    assert_eq!(out[0]["result"], "Specter-DIY");
}

/// A sign request confirmed on the panel does not show its alert: USB answers with the
/// PSBT itself, so the screen under the request comes back, with the answer.
#[test]
fn a_sign_request_confirmed_on_the_panel_shows_no_alert() {
    let mut s = session("menu.main");
    let (_, signed) = example_sign();
    ask(
        &mut s,
        r#"{"cmd":"host","request":"sign cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V"}"#,
    );
    let out = tap_button(&mut s, "Confirm");
    assert_eq!(out.len(), 3, "{out:?}");
    assert_eq!(out[0]["template"], "menu");
    assert_eq!(out[1]["result"], signed);
    assert_eq!(out[2]["ok"], true);
    assert!(!s.model().in_host_request());
}

/// A confirm label no screen of the request offers is refused: the request stays where
/// it is, waiting for the user.
#[test]
fn a_confirm_label_no_screen_offers_is_refused_and_the_request_waits() {
    let mut s = session("menu.main");
    let line = r#"{"cmd":"host","request":"sign cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V","confirm":"Nope"}"#;
    let (flow, out) = ask(&mut s, line);
    assert_eq!(flow, Flow::Open);
    assert_eq!(out[0]["event"], "screen");
    let ack = out.last().unwrap();
    assert_eq!(
        (ack["event"].clone(), ack["ok"].clone(), ack["cmd"].clone()),
        (json!("ack"), json!(false), json!("host"))
    );
    assert!(s.model().in_host_request(), "still waiting for the user");
    let out = tap_button(&mut s, "Cancel");
    assert_eq!(out[1]["result"], "error: User cancelled");
}
