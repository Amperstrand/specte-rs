//! The `qr` line of the console: a frame the scanner read reaches the session, and the
//! device does with the code what the camera host of the legacy does (#294;
//! `Session::scan`; `rust/model/tests/qr_scan.rs` is what the model does with it). This is
//! the same device as the harness drives it, line by line.
//!
//! The frames are the ones the legacy made (`rust/qr-encode/tests/support/legacy_frames.rs`).

#![allow(dead_code)]

mod legacy {
    include!("../../../qr-encode/tests/support/legacy_frames.rs");
}
mod support {
    include!("../../../model/tests/support/commands.rs");
}
use serde_json::{json, Value as J};
use specte_device::{Flow, Session};
use specte_model::*;
use support::{PIN, WORDS};

/// The clock of the host, as the tests of the session have it.
struct Ticking(u64);

impl Clock for Ticking {
    fn now_ns(&mut self) -> u64 {
        self.0 += 1;
        self.0
    }
}

/// Send one line; the flow it ends with, and the lines that come back, parsed.
fn ask(session: &mut Session, line: &J) -> (Flow, Vec<J>) {
    let mut out = Vec::new();
    let flow = session.command(line.to_string().as_bytes(), &mut out, &mut ());
    (
        flow,
        out.iter()
            .map(|l| serde_json::from_str(l).expect("JSON"))
            .collect(),
    )
}

/// The screens among the lines that came back.
fn screens(out: &[J]) -> Vec<&J> {
    out.iter().filter(|l| l["event"] == "screen").collect()
}

/// The acknowledgement of the command among the lines that came back: what it
/// acknowledges, whether the device took it, and what it said where it did not.
fn ack<'a>(out: &'a [J]) -> (&'a str, bool, &'a J) {
    let ack = out
        .iter()
        .find(|l| l["event"] == "ack")
        .expect("an acknowledgement");
    (
        ack["cmd"].as_str().expect("the command"),
        ack["ok"].as_bool().expect("taken or not"),
        &ack["error"],
    )
}

/// What a screen says, as the console hears of it.
fn said(screen: &J) -> (&str, &str, &str, &J, Vec<&str>) {
    (
        screen["screen"].as_str().expect("a screen"),
        screen["title"].as_str().expect("a title"),
        screen["message"].as_str().expect("a message"),
        &screen["labels"],
        screen["buttons"]
            .as_array()
            .expect("buttons")
            .iter()
            .map(|b| b["text"].as_str().expect("a label"))
            .collect(),
    )
}

/// Whether any line tells a host of an answer.
fn to_a_host(out: &[J]) -> usize {
    out.iter().filter(|l| l["event"] == "host").count()
}

/// A device on its main menu, its key typed on the way, as the harness drives it: the
/// wallet of the recorded answers, which signs what the spec records for `sign`.
fn unlocked() -> Session {
    let spec = Spec::load();
    let mut vars = std::collections::BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("pin".to_string(), Var::Str(PIN.into()));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let mut session = Session::new(Model::with_crypto(
        spec,
        "boot",
        vars,
        Box::new(Ticking(0)),
        Box::new(VectorCrypto::new(&Spec::load())),
    ));
    ask(&mut session, &json!({"cmd": "pin", "value": PIN}));
    ask(&mut session, &json!({"cmd": "pin", "value": PIN}));
    ask(
        &mut session,
        &json!({"cmd": "click", "text": "Enter recovery phrase"}),
    );
    ask(&mut session, &json!({"cmd": "mnemonic", "value": WORDS}));
    ask(&mut session, &json!({"cmd": "click", "text": "<DONE>"}));
    assert_eq!(session.model().state, "menu.main");
    session
}

/// The device with a scan open, and everything the console heard on the way.
fn scanning() -> (Session, Vec<J>) {
    let mut session = unlocked();
    let (flow, out) = ask(
        &mut session,
        &json!({"cmd": "click", "text": "Scan QR code"}),
    );
    assert_eq!(flow, Flow::Open);
    assert_eq!(ack(&out), ("click", true, &J::Null));
    let first = screens(&out)[0];
    assert_eq!(
        said(first),
        (
            first["screen"].as_str().expect("a screen"),
            "Scanning...",
            "Point scanner to the QR code",
            &json!([]),
            vec!["Cancel"]
        )
    );
    assert_eq!(
        first["template"], "progress",
        "the screen the spec gives the scan (`spec/screens.json`)"
    );
    assert_eq!(session.model().state, "qr.scan");
    (session, out)
}

/// One frame the scanner sent, end of line and all (`EOL`, src/hosts/qr.py:161-164).
fn frame(session: &mut Session, text: &str, heard: &mut Vec<J>) -> Vec<J> {
    let (flow, out) = ask(
        session,
        &json!({"cmd": "qr", "frame": format!("\r\n{text}\r\n")}),
    );
    assert_eq!(flow, Flow::Open);
    assert_eq!(ack(&out), ("qr", true, &J::Null), "{out:?}");
    heard.extend(out.iter().cloned());
    out
}

#[test]
fn a_frame_reaches_the_scan_and_its_code_opens_the_review_whose_answer_is_a_code_on_the_panel() {
    let (mut session, mut heard) = scanning();
    // the same transaction over USB: the review, and the answer on the console once confirmed
    let over_usb = {
        let mut usb = unlocked();
        let (_, out) = ask(
            &mut usb,
            &json!({"cmd": "host", "request": format!("sign {}", legacy::TEXT)}),
        );
        assert_eq!(usb.model().state, "tx.confirm");
        let review = out[0].clone();
        let (_, out) = ask(&mut usb, &json!({"cmd": "click", "text": "Confirm"}));
        (review, to_a_host(&out))
    };
    // a code in one frame is the request as it is: the review `sign` opens over USB,
    // screen for screen
    let out = frame(&mut session, legacy::TEXT, &mut heard);
    assert_eq!(screens(&out).len(), 1, "{out:?}");
    let (camera, usb) = (screens(&out)[0], &over_usb.0);
    for what in [
        "screen", "template", "title", "note", "message", "labels", "buttons",
    ] {
        assert_eq!(camera[what], usb[what], "{what}");
    }
    assert_eq!(
        camera["popup"], false,
        "the screens of the camera are screens, not popups"
    );
    assert_eq!(session.model().state, "tx.confirm");

    // confirmed: the alert of the code, and a code on it
    let (flow, out) = ask(&mut session, &json!({"cmd": "click", "text": "Confirm"}));
    heard.extend(out.iter().cloned());
    assert_eq!(flow, Flow::Open);
    assert_eq!(session.model().state, "alert.tx_signed");
    assert_eq!(said(screens(&out)[0]).1, "Transaction is signed!");
    assert!(
        session.model().signed_psbt_frame().is_some(),
        "the alert shows a code"
    );

    let (flow, out) = ask(&mut session, &json!({"cmd": "click", "text": "Close"}));
    heard.extend(out.iter().cloned());
    assert_eq!(flow, Flow::Open);
    assert_eq!(session.model().state, "menu.main");
    assert!(!session.model().has_signed_psbt());
    // the answer went to the camera as a code: nothing was said to a host over the console
    assert_eq!(
        to_a_host(&heard),
        0,
        "the camera's answer is the code alone: {heard:?}"
    );
    assert_eq!(over_usb.1, 1, "over USB the answer is the console's");
}

#[test]
fn the_parts_of_a_code_are_shown_as_they_come_and_the_last_reads_the_code_whole() {
    const READ: &str = "#00F100 \u{F00C}# ";
    const MISSING: &str = "#FF9A00 \u{F00D}# ";
    let (mut session, mut heard) = scanning();
    for (frame_text, parts) in [
        (legacy::LONG_TEXT[2], vec![MISSING, MISSING, READ, MISSING]),
        (legacy::LONG_TEXT[0], vec![READ, MISSING, READ, MISSING]),
        (legacy::LONG_TEXT[3], vec![READ, MISSING, READ, READ]),
    ] {
        let out = frame(&mut session, frame_text, &mut heard);
        let shown = screens(&out);
        assert_eq!(shown.len(), 1, "{out:?}");
        let (_, title, message, labels, buttons) = said(shown[0]);
        assert_eq!(title, "Scanning...", "the screen of the scan stays");
        assert_eq!(message, "Point scanner to the QR code");
        assert_eq!(
            labels,
            &json!([parts.join(" ")]),
            "a mark for each part of the code"
        );
        assert_eq!(buttons, ["Cancel"]);
        assert_eq!(session.model().state, "qr.scan");
    }
    frame(&mut session, legacy::LONG_TEXT[1], &mut heard);
    assert_eq!(session.model().state, "tx.confirm");
    assert_eq!(to_a_host(&heard), 0);
}

#[test]
fn a_frame_that_changes_nothing_is_refused_and_the_acknowledgement_says_why() {
    // no scan is open: the frame is no command of the device
    let mut session = unlocked();
    let (_, out) = ask(&mut session, &json!({"cmd": "qr", "frame": legacy::TEXT}));
    assert!(screens(&out).is_empty(), "{out:?}");
    let (cmd, ok, error) = ack(&out);
    assert_eq!((cmd, ok), ("qr", false));
    assert!(
        error
            .as_str()
            .unwrap_or_default()
            .contains("no scan is open"),
        "{out:?}"
    );
    assert_eq!(session.model().state, "menu.main");

    // nothing was read: the scan stays, and nothing moves
    let (mut session, _) = scanning();
    let before = session.model().snapshot();
    let (_, out) = ask(&mut session, &json!({"cmd": "qr", "frame": " \r\n"}));
    assert!(screens(&out).is_empty(), "{out:?}");
    assert_eq!(ack(&out), ("qr", false, &json!("the scanner read nothing")));
    assert_eq!(session.model().snapshot().title, before.title);
    assert_eq!(session.model().state, "qr.scan");
}

#[test]
fn a_code_no_app_knows_is_the_alert_of_the_host_and_its_ok_is_the_menu() {
    let (mut session, mut heard) = scanning();
    let out = frame(&mut session, "hello world", &mut heard);
    assert_eq!(session.model().state, "error");
    assert_eq!(said(screens(&out)[0]).1, "Host error");
    let (_, out) = ask(&mut session, &json!({"cmd": "click", "text": "OK"}));
    assert_eq!(ack(&out), ("click", true, &J::Null));
    assert_eq!(session.model().state, "menu.main");
    assert_eq!(to_a_host(&heard), 0);
}
