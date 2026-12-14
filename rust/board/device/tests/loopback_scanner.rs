//! The source of codes of the loopback (`--scanner=<host>:<port>`, `examples/loopback/scanner.rs`)
//! and what the device does with what it read.
//!
//! The port is the example's own, read here by path as the example reads it, and the device
//! is the one the example builds (`examples/loopback/common.rs`), behind the recorded answers;
//! the frames are the ones the legacy made
//! (`rust/qr-encode/tests/support/legacy_frames.rs`), the ones `tests/scanner.rs` reads at the
//! session. What runs here is the arm the main loop of the loopback has for a frame, which is
//! the arm the firmware's loop has (`gm65::News::Frame`, `firmware/src/main.rs`):
//! `Scanner::read`. The module, its UART and its driver are not here and are not run: no board
//! is touched.

#![allow(dead_code)]

mod legacy {
    include!("../../../qr-encode/tests/support/legacy_frames.rs");
}
mod support {
    include!("../../../model/tests/support/commands.rs");
}

#[path = "../examples/loopback/common.rs"]
mod common;
#[path = "../examples/loopback/scanner.rs"]
mod scanner;

use std::io::Write as _;
use std::net::TcpStream;
use std::sync::mpsc::{self, RecvTimeoutError};
use std::thread;
use std::time::Duration;

use serde_json::{json, Value as J};
// the root names the example's root has, for the modules it reads by path
use common::{say, DeviceArgs, Incoming};
use scanner::News;
use specte_device::{Flow, Scanner, Session};
use specte_model::MAX_FRAME_BYTES;
use support::{PIN, WORDS};

/// One line of the console, as the main loop gives it to the session: the flow it ends with,
/// and the lines that came back, parsed. As in the loop, the screen the session came to is
/// taken at the end of the line, so that what a frame leaves is the frame's own.
fn drive(panel: &mut common::Panel, session: &mut Session, line: &[u8]) -> (Flow, Vec<J>) {
    let mut out = Vec::new();
    let flow = session.command(line, &mut out, panel);
    let _ = session.take_screen();
    (flow, parsed(&mut out))
}

fn ask(panel: &mut common::Panel, session: &mut Session, line: &J) -> (Flow, Vec<J>) {
    drive(panel, session, line.to_string().as_bytes())
}

fn parsed(out: &mut Vec<String>) -> Vec<J> {
    let lines = out
        .iter()
        .map(|line| serde_json::from_str(line).expect("JSON"))
        .collect();
    out.clear();
    lines
}

/// What the source read, as the main loop takes it: the arm the firmware has for a frame,
/// then what the board keeps of the scanner. The lines, parsed, and whether the session has
/// a screen to show again.
fn heard(
    panel: &mut common::Panel,
    session: &mut Session,
    scanner: &mut Scanner,
    news: News,
) -> (Vec<J>, bool) {
    let mut out = Vec::new();
    scanner::heard(scanner, session, news, &mut out);
    let fresh = session.take_screen().is_some();
    panel.keeps_of_scanner(scanner.told());
    (parsed(&mut out), fresh)
}

/// A control line of the console through the panel, which is the board of the loopback: its
/// event, parsed.
fn control(panel: &mut common::Panel, session: &mut Session, line: &str) -> J {
    let (_, out) = drive(panel, session, line.as_bytes());
    assert_eq!(out.len(), 1, "{line}: {out:?}");
    out.into_iter().next().expect("the event")
}

/// The screens among the lines that came back.
fn screens(out: &[J]) -> Vec<&J> {
    out.iter()
        .filter(|line| line["event"] == "screen")
        .collect()
}

/// The acknowledgement among the lines that came back: what it acknowledges, whether the
/// device took it, and what it said where it did not.
fn ack(out: &[J]) -> (&str, bool, &J) {
    let ack = out
        .iter()
        .find(|line| line["event"] == "ack")
        .expect("an acknowledgement");
    (
        ack["cmd"].as_str().expect("the command"),
        ack["ok"].as_bool().expect("taken or not"),
        &ack["error"],
    )
}

/// The device the loopback builds for `--scanner=`, on its main menu: the panel as its board,
/// the recorded answers, and a scanner told what the loop tells it once the source is bound.
fn device() -> (common::Panel, Session, Scanner) {
    let args = DeviceArgs::parse(&[
        "regtest".to_string(),
        "--wallet=recorded".to_string(),
        "--scanner=127.0.0.1:0".to_string(),
    ]);
    assert_eq!(
        args.scanner.as_deref(),
        Some("127.0.0.1:0"),
        "the example reads the address of the source"
    );
    let (mut panel, mut session) = common::build_device("loopback", &args);
    let mut scanner = Scanner::new();
    scanner.said(scanner::said("127.0.0.1:0"));
    panel.keeps_of_scanner(scanner.told());
    ask(
        &mut panel,
        &mut session,
        &json!({"cmd": "pin", "value": PIN}),
    );
    ask(
        &mut panel,
        &mut session,
        &json!({"cmd": "pin", "value": PIN}),
    );
    ask(
        &mut panel,
        &mut session,
        &json!({"cmd": "click", "text": "Enter recovery phrase"}),
    );
    ask(
        &mut panel,
        &mut session,
        &json!({"cmd": "mnemonic", "value": WORDS}),
    );
    ask(
        &mut panel,
        &mut session,
        &json!({"cmd": "click", "text": "<DONE>"}),
    );
    assert_eq!(session.model().state, "menu.main");
    (panel, session, scanner)
}

/// The same device with a scan open.
fn with_a_scan_open() -> (common::Panel, Session, Scanner) {
    let (mut panel, mut session, scanner) = device();
    let (_, out) = ask(
        &mut panel,
        &mut session,
        &json!({"cmd": "click", "text": "Scan QR code"}),
    );
    assert_eq!(ack(&out), ("click", true, &J::Null));
    assert_eq!(session.model().state, "qr.scan");
    (panel, session, scanner)
}

fn a_frame(text: &str) -> News {
    // as the module sends it: a text, an end of line, which the port leaves to the device
    News::Frame(format!("{text}\r\n").into_bytes())
}

/// What the port said of what a host wrote, or nothing within ten seconds.
fn next(rx: &mpsc::Receiver<Incoming>) -> News {
    match rx.recv_timeout(Duration::from_secs(10)) {
        Ok(Incoming::Scan(news)) => news,
        Ok(_) => panic!("not of the scanner"),
        Err(why) => panic!("nothing came of the port: {why}"),
    }
}

#[test]
fn the_port_makes_a_code_of_the_bytes_up_to_an_end_of_line() {
    let mut codes = scanner::Codes::default();
    assert_eq!(
        codes.push(b"one\ntwo\n"),
        [News::Frame(b"one".to_vec()), News::Frame(b"two".to_vec())]
    );
    // in pieces, as a socket brings them: a code is one however it arrives
    assert!(codes.push(b"p1of2 cHN").is_empty());
    assert_eq!(
        codes.push(b"iP...\n").remove(0),
        News::Frame(b"p1of2 cHNiP...".to_vec())
    );
    // any bytes are a code: a carriage return, a zero, what is not UTF-8; what is the text
    // of one is the device's to say
    assert_eq!(
        codes.push(b"\x00\xff\r\n\n"),
        [
            News::Frame(b"\x00\xff\r".to_vec()),
            News::Frame(b"".to_vec())
        ]
    );
    // without an end of line nothing is a code yet
    assert!(codes.push(b"not finished").is_empty());
    assert_eq!(
        codes.push(b" yet\n").remove(0),
        News::Frame(b"not finished yet".to_vec())
    );
}

#[test]
fn a_code_over_the_limit_is_let_go_of_whole_and_the_one_after_it_is_read() {
    // the port holds a frame beyond what a scan takes (8,192 against 4,000)
    let limit = scanner::LIMIT;
    let mut codes = scanner::Codes::default();
    let at_the_limit = vec![b'A'; limit];
    let mut bytes = at_the_limit.clone();
    bytes.push(b'\n');
    assert_eq!(codes.push(&bytes).remove(0), News::Frame(at_the_limit));
    // one byte more: the code is let go of, and nothing of it comes through
    let mut bytes = vec![b'B'; limit + 1];
    bytes.push(b'\n');
    assert_eq!(codes.push(&bytes), [News::TooLong]);
    // what follows the limit is dropped to the end of the code, not read as the next one
    let mut bytes = vec![b'C'; limit + 1];
    bytes.extend_from_slice(b"tail\nafter\n");
    assert_eq!(
        codes.push(&bytes),
        [News::TooLong, News::Frame(b"after".to_vec())]
    );
    // a flood with no end brings nothing, and what comes after it is read from its own start
    let flood = vec![b'x'; 1 << 20];
    for _ in 0..64 {
        assert!(codes.push(&flood).is_empty());
    }
    assert_eq!(
        codes.push(b"\nok\n"),
        [News::TooLong, News::Frame(b"ok".to_vec())]
    );
}

#[test]
fn the_port_reads_what_a_host_writes_and_says_it_in_order() {
    let stdout = std::io::stdout();
    let listener = {
        let mut said = stdout.lock();
        scanner::bind("127.0.0.1:0", &mut said)
    };
    let address = listener.local_addr().expect("an address");
    let (tx, rx) = mpsc::channel::<Incoming>();
    let server = thread::spawn(move || scanner::serve(listener, tx));

    let mut host = TcpStream::connect(address).expect("the first connection");
    host.write_all(b"first\r\nsecond\n").expect("written");
    host.write_all(&vec![b'x'; scanner::LIMIT + 1])
        .expect("written");
    host.write_all(b"\n").expect("written");
    assert_eq!(next(&rx), News::Frame(b"first\r".to_vec()));
    assert_eq!(next(&rx), News::Frame(b"second".to_vec()));
    assert_eq!(next(&rx), News::TooLong);

    // a second connection waits for the first: the module is one stream of codes
    let mut later = TcpStream::connect(address).expect("the second connection");
    later.write_all(b"later\n").expect("written");
    assert!(
        matches!(
            rx.recv_timeout(Duration::from_millis(300)),
            Err(RecvTimeoutError::Timeout)
        ),
        "nothing of the second connection before the first closed"
    );
    drop(host);
    assert_eq!(next(&rx), News::Frame(b"later".to_vec()));

    // a code left without its end when its connection closed is dropped with it
    later.write_all(b"unfinished").expect("written");
    drop(later);
    let mut again = TcpStream::connect(address).expect("the third connection");
    again.write_all(b"again\n").expect("written");
    assert_eq!(next(&rx), News::Frame(b"again".to_vec()));

    // the device gone, the port ends with it
    drop(rx);
    again.write_all(b"nobody\n").expect("written");
    server.join().expect("the thread of the port");
}

#[test]
fn a_frame_from_the_port_opens_the_review_as_the_qr_line_does_and_the_board_says_what_it_read() {
    let (mut panel, mut session, mut scanner) = device();
    // what the board says of its scanner once the source is bound, as the firmware's does
    assert_eq!(
        scanner.told().said_line().as_str(),
        "scanner: a source of frames on 127.0.0.1:0, reading"
    );
    assert_eq!(
        control(&mut panel, &mut session, "!identity")["scanner"],
        json!(true)
    );
    assert_eq!(
        control(&mut panel, &mut session, "!status")["scanner"],
        json!({
            "reading": true,
            "model": "a source of frames on 127.0.0.1:0",
            "error": null,
            "frames": { "read": 0, "handed": 0, "no_scan": 0, "unreadable": 0, "too_long": 0, "uart_errors": 0 },
        })
    );

    // where no scan is open a frame changes nothing, says nothing, and is counted
    let (before, seq) = (session.model().state.clone(), session.seq());
    let (out, fresh) = heard(
        &mut panel,
        &mut session,
        &mut scanner,
        a_frame(legacy::TEXT),
    );
    assert!(out.is_empty(), "{out:?}");
    assert!(!fresh, "nothing is to be shown again");
    assert_eq!(
        (session.model().state.clone(), session.seq()),
        (before, seq)
    );
    assert_eq!(
        control(&mut panel, &mut session, "!status")["scanner"]["frames"]["no_scan"],
        json!(1)
    );

    // the review, as the `qr` line brings it, and the answer as a code
    ask(
        &mut panel,
        &mut session,
        &json!({"cmd": "click", "text": "Scan QR code"}),
    );
    let (out, fresh) = heard(
        &mut panel,
        &mut session,
        &mut scanner,
        a_frame(legacy::TEXT),
    );
    assert!(fresh, "the panel is shown again");
    assert_eq!(
        out[0],
        json!({"event": "scanner", "frame": 2, "bytes": legacy::TEXT.len()}),
        "the line of the scanner comes first"
    );
    let review = screens(&out)[0];
    assert_eq!(review["template"], json!("transaction"));
    assert_eq!(
        review["buttons"]
            .as_array()
            .expect("buttons")
            .iter()
            .map(|button| button["text"].as_str().expect("a label"))
            .collect::<Vec<_>>(),
        ["Cancel", "Confirm"]
    );
    assert_eq!(ack(&out), ("qr", true, &J::Null), "{out:?}");
    assert_eq!(out.last().unwrap()["event"], "ack");
    assert_eq!(session.model().state, "tx.confirm");
    let (_, out) = ask(
        &mut panel,
        &mut session,
        &json!({"cmd": "click", "text": "Confirm"}),
    );
    assert!(
        session.model().signed_psbt_frame().is_some(),
        "the alert shows a code"
    );
    assert!(
        out.iter().all(|line| line["event"] != "host"),
        "the answer went as a code: nothing was said to a host, {out:?}"
    );
    let frames = control(&mut panel, &mut session, "!status")["scanner"]["frames"].clone();
    assert_eq!(
        (
            frames["read"].clone(),
            frames["handed"].clone(),
            frames["no_scan"].clone()
        ),
        (json!(2), json!(1), json!(1))
    );

    // the other two forms of the legacy reach the review from the port as well. A fountain
    // code is read whole before its last frame: what comes after is a frame with no scan open.
    for parts in [[legacy::BCUR].as_slice(), legacy::CRYPTO.as_slice()] {
        let (mut panel, mut session, mut scanner) = with_a_scan_open();
        let mut read_n = 0;
        for text in parts {
            if session.model().state != "qr.scan" {
                break;
            }
            let (out, _) = heard(&mut panel, &mut session, &mut scanner, a_frame(text));
            assert_eq!(out[0]["frame"], json!(read_n + 1), "{out:?}");
            read_n += 1;
        }
        assert_eq!(
            session.model().state,
            "tx.confirm",
            "{read_n} frames of {}",
            parts.len()
        );
    }
}

#[test]
fn a_frame_beyond_what_a_scan_takes_ends_it_with_the_alert_and_the_device_answers_on() {
    let (mut panel, mut session, mut scanner) = with_a_scan_open();
    // one byte past the bound of a scan: within what the port holds, as no code of the board's
    // reader is
    let long = format!("p1of2 {}B", "A".repeat(MAX_FRAME_BYTES - 6));
    assert_eq!(long.len(), MAX_FRAME_BYTES + 1);
    assert!(long.len() < scanner::LIMIT);
    let (out, fresh) = heard(&mut panel, &mut session, &mut scanner, a_frame(&long));
    assert!(fresh, "the alert is shown");
    assert_eq!(
        out[0],
        json!({"event": "scanner", "frame": 1, "bytes": long.len()})
    );
    assert_eq!(
        (out[1]["event"].clone(), out[1]["title"].clone()),
        (json!("screen"), json!("Error!"))
    );
    let (cmd, ok, error) = ack(&out);
    assert_eq!((cmd, ok), ("qr", false));
    let error = error.as_str().expect("why");
    assert!(
        error.starts_with("Something unexpected happened...\n\ntoo long: "),
        "{error}"
    );
    assert_eq!(out[1]["message"], json!(error), "the line of the alert");
    assert_eq!(session.model().state, "error");
    assert_eq!(session.model().scan_progress(), None, "the scan is over");

    // the device answers on: the alert closes to the menu, and a scan opens and reads
    let (_, out) = ask(
        &mut panel,
        &mut session,
        &json!({"cmd": "click", "text": "OK"}),
    );
    assert_eq!(out[0]["template"], json!("menu"));
    assert_eq!(session.model().state, "menu.main");
    ask(
        &mut panel,
        &mut session,
        &json!({"cmd": "click", "text": "Scan QR code"}),
    );
    let (out, _) = heard(
        &mut panel,
        &mut session,
        &mut scanner,
        a_frame(legacy::TEXT),
    );
    assert_eq!(out[0]["frame"], json!(2));
    assert_eq!(session.model().state, "tx.confirm");

    // a code the port let go of is told and counted, and the scan stays as it was
    let (out, fresh) = heard(&mut panel, &mut session, &mut scanner, News::TooLong);
    assert_eq!(out, [json!({"event": "scanner", "lost": "too long"})]);
    assert!(!fresh);
    assert_eq!(session.model().state, "tx.confirm");
    assert_eq!(
        control(&mut panel, &mut session, "!status")["scanner"]["frames"],
        json!({"read": 2, "handed": 2, "no_scan": 0, "unreadable": 0, "too_long": 1, "uart_errors": 0})
    );
    assert_eq!(
        control(&mut panel, &mut session, "!identity")["scanner"],
        json!(true)
    );
}

#[test]
fn a_device_without_a_source_says_nothing_of_a_scanner() {
    // the lines of a device started without `--scanner=` are as they were: no field of the
    // scanner in its status or its identity
    let args = DeviceArgs::parse(&["regtest".to_string(), "--wallet=recorded".to_string()]);
    assert!(args.scanner.is_none());
    let (mut panel, mut session) = common::build_device("loopback", &args);
    let status = control(&mut panel, &mut session, "!status");
    let keys: Vec<&str> = status
        .as_object()
        .expect("an object")
        .keys()
        .map(String::as_str)
        .collect();
    assert_eq!(
        keys,
        ["crypto", "event", "screen", "sd", "seq", "template"],
        "{status}"
    );
    let identity = control(&mut panel, &mut session, "!identity");
    assert!(identity.get("scanner").is_none(), "{identity}");
    // and the port of the wire is read as it was
    let args = DeviceArgs::parse(&[
        "regtest".to_string(),
        "--usb=127.0.0.1:8789".to_string(),
        "--scanner=127.0.0.1:8790".to_string(),
    ]);
    assert_eq!(args.usb.as_deref(), Some("127.0.0.1:8789"));
    assert_eq!(args.scanner.as_deref(), Some("127.0.0.1:8790"));
    assert_eq!(args.network, "regtest");
}
