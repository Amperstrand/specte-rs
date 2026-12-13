//! The scanner of the camera host on the board: a frame it read reaches the session, and
//! the device does with the code what it does with the frame of the `qr` line of the
//! console (#57; `tests/scan.rs`; `specte_device::scanner`). The half that touches no
//! hardware is run here as the firmware runs it; the frames are the ones the legacy made
//! (`rust/qr-encode/tests/support/legacy_frames.rs`), as the module of the rig sends them:
//! a text, an end of line.

#![allow(dead_code)]

mod legacy {
    include!("../../../qr-encode/tests/support/legacy_frames.rs");
}
mod support {
    include!("../../../model/tests/support/commands.rs");
}
use serde_json::{json, Value as J};
use specte_device::{Flow, Scanner, ScannerSaid, ScannerTold, Session};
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

/// The acknowledgement among the lines that came back: what it acknowledges, whether the
/// device took it, and what it said where it did not.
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

/// The device with a scan open.
fn scanning() -> Session {
    let mut session = unlocked();
    let (flow, out) = ask(
        &mut session,
        &json!({"cmd": "click", "text": "Scan QR code"}),
    );
    assert_eq!(flow, Flow::Open);
    assert_eq!(ack(&out), ("click", true, &J::Null));
    assert_eq!(session.model().state, "qr.scan");
    session
}

/// The scanner said it reads codes: a GM65, as the firmware names the model the crate
/// detected.
fn reading() -> Scanner {
    let mut scanner = Scanner::new();
    scanner.said(ScannerSaid::Reading { model: "GM65" });
    scanner
}

/// One frame the module sent, end of line and all (`EOL`, src/hosts/qr.py:161-164). The
/// lines that came back, parsed.
fn read(scanner: &mut Scanner, session: &mut Session, text: &str) -> Vec<J> {
    let mut out = Vec::new();
    let handed = scanner.read(session, format!("\r\n{text}\r\n").as_bytes(), &mut out);
    assert!(handed, "a scan is open: the frame goes to the session");
    out.iter()
        .map(|l| serde_json::from_str(l).expect("JSON"))
        .collect()
}

#[test]
fn a_frame_the_scanner_read_is_what_the_qr_line_brings_and_its_line_comes_first() {
    // the same transaction over the console line, and over USB: the review, screen for screen
    let over_line = {
        let mut line = scanning();
        let (_, out) = ask(&mut line, &json!({"cmd": "qr", "frame": legacy::TEXT}));
        let review = out[0].clone();
        let (_, out) = ask(&mut line, &json!({"cmd": "click", "text": "Confirm"}));
        (
            review,
            said(screens(&out)[0]).1.to_string(),
            line.model().state.clone(),
        )
    };
    let over_usb = {
        let mut usb = unlocked();
        let (_, out) = ask(
            &mut usb,
            &json!({"cmd": "host", "request": format!("sign {}", legacy::TEXT)}),
        );
        (out[0].clone(), to_a_host(&out))
    };

    let mut scanner = reading();
    let mut session = scanning();
    let out = read(&mut scanner, &mut session, legacy::TEXT);
    assert_eq!(
        out[0],
        json!({"event": "scanner", "frame": 1, "bytes": legacy::TEXT.len()}),
        "{out:?}"
    );
    let (camera, usb) = (screens(&out)[0], &over_usb.0);
    for what in [
        "screen", "template", "title", "note", "message", "labels", "buttons",
    ] {
        assert_eq!(camera[what], usb[what], "{what}");
        assert_eq!(camera[what], over_line.0[what], "{what}");
    }
    assert_eq!(ack(&out), ("qr", true, &J::Null), "{out:?}");
    assert_eq!(
        out.last().unwrap()["event"],
        "ack",
        "the acknowledgement closes the answer"
    );
    assert_eq!(session.model().state, "tx.confirm");

    // confirmed: the alert of the code, and a code on it
    let (flow, out) = ask(&mut session, &json!({"cmd": "click", "text": "Confirm"}));
    assert_eq!(flow, Flow::Open);
    assert_eq!(session.model().state, over_line.2);
    assert_eq!(said(screens(&out)[0]).1, over_line.1);
    assert!(
        session.model().signed_psbt_frame().is_some(),
        "the alert shows a code"
    );
    // the answer went to the camera as a code: nothing was said to a host over the console
    assert_eq!(to_a_host(&out), 0);
    assert_eq!(
        scanner.told(),
        ScannerTold {
            said: ScannerSaid::Reading { model: "GM65" },
            read: 1,
            handed: 1,
            no_scan: 0,
            unreadable: 0,
            too_long: 0,
            uart_errors: 0,
        }
    );
}

#[test]
fn the_parts_of_a_code_come_from_the_scanner_as_they_do_from_the_console() {
    const READ: &str = "#00F100 \u{F00C}# ";
    const MISSING: &str = "#FF9A00 \u{F00D}# ";
    let mut scanner = reading();
    let mut session = scanning();
    for (n, (text, parts)) in [
        (legacy::LONG_TEXT[2], vec![MISSING, MISSING, READ, MISSING]),
        (legacy::LONG_TEXT[0], vec![READ, MISSING, READ, MISSING]),
        (legacy::LONG_TEXT[3], vec![READ, MISSING, READ, READ]),
    ]
    .into_iter()
    .enumerate()
    {
        let out = read(&mut scanner, &mut session, text);
        let shown = screens(&out);
        assert_eq!(shown.len(), 1, "{out:?}");
        let (_, title, message, labels, buttons) = said(shown[0]);
        assert_eq!(
            (title, message),
            ("Scanning...", "Point scanner to the QR code")
        );
        assert_eq!(
            labels,
            &json!([parts.join(" ")]),
            "a mark for each part of the code"
        );
        assert_eq!(buttons, ["Cancel"]);
        assert_eq!(
            out[0]["frame"],
            n + 1,
            "the console numbers the frames since the boot"
        );
        assert_eq!(session.model().state, "qr.scan");
    }
    read(&mut scanner, &mut session, legacy::LONG_TEXT[1]);
    assert_eq!(session.model().state, "tx.confirm");
}

#[test]
fn the_three_forms_of_the_legacy_are_read_from_the_scanner() {
    // the codes the journey of the camera shows (`docs/verification.md`, `--journey qr-sign`).
    // A fountain code is read whole before its last frame: what comes after the scan is over
    // is a frame where no scan is open.
    for parts in [
        [legacy::TEXT].as_slice(),
        [legacy::BCUR].as_slice(),
        legacy::CRYPTO.as_slice(),
    ] {
        let mut scanner = reading();
        let mut session = scanning();
        let mut read_n = 0;
        for text in parts {
            if session.model().state != "qr.scan" {
                break;
            }
            read(&mut scanner, &mut session, text);
            read_n += 1;
        }
        assert_eq!(
            session.model().state,
            "tx.confirm",
            "{read_n} frames of {}",
            parts.len()
        );
    }
    assert_eq!(legacy::CRYPTO.len(), 14);
}

#[test]
fn a_frame_read_where_no_scan_is_open_changes_nothing_says_nothing_and_is_counted() {
    let mut scanner = reading();
    let mut session = unlocked();
    let (before, seq) = (session.model().snapshot().title, session.seq());
    let mut out = Vec::new();
    assert!(!scanner.read(&mut session, legacy::TEXT.as_bytes(), &mut out));
    assert!(out.is_empty(), "nothing is said: {out:?}");
    assert_eq!(session.model().state, "menu.main");
    assert_eq!(session.model().snapshot().title, before);
    assert_eq!(session.seq(), seq, "the sequence does not move");

    // and a frame that comes once the scan is open is the first the session hears
    let (flow, opened) = ask(
        &mut session,
        &json!({"cmd": "click", "text": "Scan QR code"}),
    );
    assert_eq!(
        (flow, ack(&opened)),
        (Flow::Open, ("click", true, &J::Null))
    );
    let out = read(&mut scanner, &mut session, legacy::TEXT);
    assert_eq!(
        out[0]["frame"], 2,
        "the frame read before is counted, and not handed over"
    );
    assert_eq!(session.model().state, "tx.confirm");
    let told = scanner.told();
    assert_eq!((told.read, told.handed, told.no_scan), (2, 1, 1));
}

#[test]
fn what_is_not_the_text_of_a_code_is_not_read() {
    let mut scanner = reading();
    let mut session = scanning();
    for frame in [&b"\xff\xfe\xc3"[..], b"", b" \r\n", &[0xed, 0xa0, 0x80][..]] {
        let mut out = Vec::new();
        assert!(!scanner.read(&mut session, frame, &mut out), "{frame:?}");
        assert!(out.is_empty(), "{frame:?}: {out:?}");
    }
    assert_eq!(session.model().state, "qr.scan", "the scan stays as it was");
    let told = scanner.told();
    assert_eq!(
        (told.read, told.handed, told.no_scan, told.unreadable),
        (4, 0, 0, 4)
    );
}

#[test]
fn a_code_too_long_for_the_reader_and_an_error_of_its_uart_are_counted_and_the_scan_stays() {
    let mut scanner = reading();
    let session = scanning();
    let mut out = Vec::new();
    scanner.too_long(&mut out);
    assert_eq!(
        out.iter().map(String::as_str).collect::<Vec<_>>(),
        [r#"{"event":"scanner","lost":"too long"}"#]
    );
    scanner.uart_error();
    scanner.uart_error();
    assert_eq!(session.model().state, "qr.scan");
    assert_eq!(
        scanner.told(),
        ScannerTold {
            said: ScannerSaid::Reading { model: "GM65" },
            read: 0,
            handed: 0,
            no_scan: 0,
            unreadable: 0,
            too_long: 1,
            uart_errors: 2,
        }
    );
}

#[test]
fn what_the_board_keeps_is_what_the_scanner_had_said() {
    let mut scanner = Scanner::new();
    let kept = scanner.told();
    scanner.said(ScannerSaid::Reading { model: "M3Y" });
    let mut session = scanning();
    read(&mut scanner, &mut session, legacy::TEXT);
    assert_eq!(
        kept.said,
        ScannerSaid::Starting,
        "a copy: it does not move with the scanner"
    );
    assert_eq!(scanner.told().said, ScannerSaid::Reading { model: "M3Y" });
}

/// A board that keeps what the scanner said, as the firmware's `Facts` does.
struct Keeping(ScannerTold);

impl specte_device::Board for Keeping {
    fn status(&mut self) -> J {
        json!({ "scanner": self.0.status_json() })
    }

    fn identity(&mut self) -> J {
        json!({ "scanner": self.0.is_reading() })
    }
}

fn lines_of(told: ScannerTold, session: &mut Session) -> (String, J, J) {
    let mut board = Keeping(told);
    let mut out = Vec::new();
    session.command(b"!status", &mut out, &mut board);
    let status: J = serde_json::from_str(&out[0]).expect("JSON");
    out.clear();
    session.command(b"!identity", &mut out, &mut board);
    let identity: J = serde_json::from_str(&out[0]).expect("JSON");
    (
        told.said_line().as_str().to_string(),
        status["scanner"].clone(),
        identity["scanner"].clone(),
    )
}

#[test]
fn the_console_the_status_and_the_identity_say_what_the_scanner_is() {
    let mut session = unlocked();
    let starting = Scanner::new().told();
    assert_eq!(
        lines_of(starting, &mut session),
        (
            "scanner: waiting for the module to answer".to_string(),
            json!({
                "reading": false,
                "model": null,
                "error": null,
                "frames": { "read": 0, "handed": 0, "no_scan": 0, "unreadable": 0, "too_long": 0, "uart_errors": 0 },
            }),
            json!(false),
        )
    );
    assert!(
        !starting.is_reading(),
        "the identity says `false` until the module answered"
    );

    let mut scanner = Scanner::new();
    scanner.said(ScannerSaid::Reading { model: "GM65" });
    let (line, status, identity) = lines_of(scanner.told(), &mut session);
    assert_eq!(line, "scanner: GM65, reading");
    assert_eq!(
        status,
        json!({
            "reading": true,
            "model": "GM65",
            "error": null,
            "frames": { "read": 0, "handed": 0, "no_scan": 0, "unreadable": 0, "too_long": 0, "uart_errors": 0 },
        })
    );
    assert_eq!(
        identity,
        json!(true),
        "a tool asks the identity for whether codes are read by the reader"
    );
    assert!(scanner.told().is_reading());

    for (said, line, error) in [
        (
            ScannerSaid::Absent,
            "scanner: absent (nothing answered where the scanner would be)",
            J::Null,
        ),
        (
            ScannerSaid::DidNotAnswer("the module did not start: configuration failed"),
            "scanner: not reading (the module did not start: configuration failed)",
            json!("the module did not start: configuration failed"),
        ),
    ] {
        let mut scanner = Scanner::new();
        scanner.said(said);
        let (said_line, status, identity) = lines_of(scanner.told(), &mut session);
        assert_eq!(said_line, line);
        assert_eq!(status["reading"], false);
        assert_eq!(status["error"], error);
        assert_eq!(status["model"], J::Null);
        assert_eq!(identity, json!(false));
        assert!(!scanner.told().is_reading());
    }
}
