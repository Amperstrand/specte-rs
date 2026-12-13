//! QR scan frame tests: `qr`/`scan` commands, multi-part assembly, and scan refusals.

use super::*;

/// A frame is taken on the scan screen alone, under either of its two names. There, a
/// part read leaves the screen and is said on the acknowledgement; a code read whole
/// shows the review of the request it is; its confirmation shows the alert with the code
/// of what was signed, which stays up until the user closes it. No `host` event is
/// sent: the answer goes to the camera.
#[test]
fn a_frame_is_taken_on_the_scan_screen_alone_under_either_name() {
    let mut s = session("menu.main");
    s.opening();
    let (parts, signed) = parts_of(24);
    let line = |name: &str, frame: &str| json!({"cmd": name, "frame": frame}).to_string();
    // no scan is open: the acknowledgement alone, under either name
    for name in ["qr", "scan"] {
        let (_, out) = ask(&mut s, &line(name, &parts[0]));
        assert_eq!(out.len(), 1, "{out:?}");
        assert_eq!(
            out[0],
            json!({"event": "ack", "cmd": name, "ok": false, "error": "no scan is open: the scanner reads nothing here", "refused": "no scan", "part": 0, "of": 0, "seq": 1}),
            "{name}"
        );
    }
    assert_eq!(s.seq(), 1, "nothing was shown");

    let (_, out) = ask(&mut s, r#"{"cmd":"click","text":"Scan QR code"}"#);
    assert_eq!(
        (
            out[0]["template"].clone(),
            out[0]["title"].clone(),
            out[0]["popup"].clone()
        ),
        (json!("progress"), json!("Scanning..."), json!(true))
    );
    let n = parts.len();
    assert!(n > 2, "the example in parts: {n}");
    for (at, part) in parts.iter().enumerate().take(n - 1) {
        let name = if at % 2 == 0 { "scan" } else { "qr" };
        let (_, out) = ask(&mut s, &line(name, part));
        assert_eq!(out.len(), 2, "{out:?}");
        assert_eq!(
            (out[0]["event"].clone(), out[0]["template"].clone()),
            (json!("screen"), json!("progress"))
        );
        assert_eq!(
            out[1],
            json!({"event": "ack", "cmd": name, "ok": true, "error": null, "seq": out[0]["seq"], "part": at + 1, "of": n}),
            "part {}",
            at + 1
        );
    }
    let (_, out) = ask(&mut s, &line("scan", &parts[n - 1]));
    assert_eq!(out.len(), 2, "{out:?}");
    assert_eq!(
        out[0]["template"], "transaction",
        "the code is whole: the review"
    );
    assert_eq!(
        out[1],
        json!({"event": "ack", "cmd": "scan", "ok": true, "error": null, "seq": out[0]["seq"], "complete": true})
    );
    assert!(s.model().in_host_request());

    // the scan is over with the code: nothing is read any more
    let (_, out) = ask(&mut s, &line("qr", &parts[0]));
    assert_eq!(
        (out.len(), out[0]["refused"].clone()),
        (1, json!("no scan"))
    );

    let (_, out) = ask(&mut s, r#"{"cmd":"click","text":"Confirm"}"#);
    assert_eq!(out.len(), 2, "{out:?}");
    assert_eq!(
        (out[0]["template"].clone(), out[0]["title"].clone()),
        (json!("qr_alert"), json!("Transaction is signed!"))
    );
    assert_eq!(
        out.iter().filter(|l| l["event"] == "host").count(),
        0,
        "the answer goes to the camera"
    );
    assert_eq!(s.model().host_result.as_deref(), Some(signed.as_str()));
    assert!(
        s.model().has_signed_psbt(),
        "the alert shows the code of what was signed"
    );
    assert_eq!(s.screen().qrs.len(), 1, "the code is on the screen");

    let (_, out) = ask(&mut s, r#"{"cmd":"click","text":"Close"}"#);
    assert_eq!(out[0]["template"], "menu");
    assert!(!s.model().has_signed_psbt(), "left, the code is nobody's");
    assert_eq!(
        s.model().host_result.as_deref(),
        Some(signed.as_str()),
        "the answer stays what it was"
    );
}

/// A frame not taken says why on its acknowledgement, with how far the code was. A
/// frame that changes nothing (no scan, nothing to read) is the acknowledgement alone,
/// and the sequence stays. A frame of another code (`conflict`) or read wrong
/// (`unreadable`), and a frame beyond what a scan takes, end the scan with the alert of
/// the host, as the legacy's way ends: the alert comes first, the acknowledgement
/// carries its line, and its OK is the menu.
#[test]
fn a_frame_not_taken_says_why_and_ends_the_scan_as_the_host_does() {
    let (parts, _) = parts_of(24);
    let (other, _) = parts_of(40);
    let n = parts.len();
    let line = |frame: &str| json!({"cmd": "scan", "frame": frame}).to_string();

    // nothing changes: the acknowledgement alone, and the sequence stays
    let mut s = session("menu.main");
    s.opening();
    ask(&mut s, r#"{"cmd":"click","text":"Scan QR code"}"#);
    let out = ask(&mut s, &line(" \r\n")).1;
    assert_eq!(out.len(), 1, "{out:?}");
    assert_eq!(
        out[0],
        json!({"event": "ack", "cmd": "scan", "ok": false, "error": "the scanner read nothing", "refused": "empty", "part": 0, "of": 0, "seq": s.seq()})
    );
    assert_eq!(s.model().state, "qr.scan");

    // the scan ends with the alert of the host
    let not_taken = [
        (other[0].clone(), "conflict"),
        (format!("p1of{n} !!!! not a code"), "unreadable"),
        (String::from("UR:CRYPTO-HDKEY/LPADAOCF"), "unreadable"),
        (String::from("hello world"), "conflict"),
        ("x".repeat(specte_model::MAX_FRAME_BYTES + 1), "too long"),
    ];
    for (frame, why) in not_taken {
        let mut s = session("menu.main");
        s.opening();
        ask(&mut s, r#"{"cmd":"click","text":"Scan QR code"}"#);
        ask(&mut s, &line(&parts[0]));
        let seq = s.seq();
        let (_, out) = ask(&mut s, &line(&frame));
        assert_eq!(out.len(), 2, "{why}: {out:?}");
        assert_eq!(
            (out[0]["event"].clone(), out[0]["seq"].clone()),
            (json!("screen"), json!(seq + 1))
        );
        let said = &out[1];
        assert_eq!(
            (
                said["event"].clone(),
                said["cmd"].clone(),
                said["ok"].clone(),
                said["refused"].clone(),
                said["part"].clone(),
                said["of"].clone(),
                said["seq"].clone(),
            ),
            (
                json!("ack"),
                json!("scan"),
                json!(false),
                json!(why),
                json!(1),
                json!(n),
                json!(seq + 1)
            ),
            "{why}"
        );
        // the acknowledgement carries the line of the alert
        let error = said["error"].as_str().expect("why");
        assert_eq!(
            out[0]["message"].as_str(),
            Some(error),
            "the line of the alert: {why}"
        );
        if why == "too long" {
            assert!(
                error.starts_with("Something unexpected happened...\n\ntoo long: "),
                "{error}"
            );
            assert_eq!(out[0]["title"], json!("Error!"));
        }
        assert_eq!(s.model().state, "error", "{why}");
        assert_eq!(
            s.model().scan_progress(),
            None,
            "the scan is over, and its parts with it"
        );
        let (_, out) = ask(&mut s, r#"{"cmd":"click","text":"OK"}"#);
        assert_eq!(
            (out[0]["template"].clone(), out[1]["ok"].clone()),
            (json!("menu"), json!(true)),
            "{why}"
        );
    }
}
