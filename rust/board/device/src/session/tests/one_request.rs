//! One request at a time on the device, whichever host brought it. The session refuses a
//! second request of the console while one of the console waits; the model refuses any request
//! while one waits, so a request of the console is refused under a request of the camera as
//! well: the screen under the user's finger is not changed by another host, and the host that
//! asked is answered at once with the line the legacy has for a device that cannot take a
//! command (`error: Device is busy`).

use super::*;

/// A sign request without a confirm label: its screen is sent, and the request waits for the user.
const SIGN: &str = r#"{"cmd":"host","request":"sign cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V"}"#;

/// The device on the review of the transaction the camera read: the code was scanned from
/// the main menu, and the request waits for the user.
fn scanned() -> (Session, String) {
    let (parts, signed) = parts_of(24);
    let mut s = session("menu.main");
    s.opening();
    ask(&mut s, r#"{"cmd":"click","text":"Scan QR code"}"#);
    for part in &parts[..parts.len() - 1] {
        ask(&mut s, &json!({ "cmd": "qr", "frame": part }).to_string());
    }
    let (_, out) = ask(
        &mut s,
        &json!({ "cmd": "scan", "frame": parts[parts.len() - 1] }).to_string(),
    );
    assert_eq!(out[0]["template"], "transaction", "{out:?}");
    assert!(s.model().in_host_request());
    (s, signed)
}

/// A request of the camera waits for the user. A request of the console comes meanwhile, with
/// and without a confirm label: it is not begun. The console is answered `Device is busy` at
/// once, no screen changes, and the Confirm the user gives is the camera's: its alert with the
/// code of what was signed, and no answer to the console.
#[test]
fn a_request_of_the_console_while_one_of_the_camera_waits_is_refused() {
    let (mut s, signed) = scanned();
    let waiting = s.model().snapshot();
    assert!(
        !s.host_open,
        "the camera brought the request: the console waits for nothing"
    );

    for request in [SIGN, r#"{"cmd":"host","request":"fingerprint"}"#] {
        let (_, out) = ask(&mut s, request);
        assert_eq!(
            out.last().unwrap()["ok"],
            true,
            "the command is taken, and answered at once: {out:?}"
        );
        let answered = out
            .iter()
            .find(|e| e["event"] == "host")
            .expect("the console has its answer");
        assert_eq!(answered["result"], json!("error: Device is busy"));
        assert!(
            out.iter().all(|e| e["event"] != "screen"),
            "no screen comes up over the camera's: {out:?}"
        );
        assert!(s.model().in_host_request(), "the camera's still waits");
        assert_eq!(s.model().snapshot(), waiting, "where it was");
    }

    // with a confirm label, the request is refused the same way, and the label is not driven
    let (_, out) = ask(
        &mut s,
        &json!({ "cmd": "host", "request": "fingerprint", "confirm": "Confirm" }).to_string(),
    );
    assert_eq!(
        (out[0]["event"].clone(), out[0]["result"].clone()),
        (json!("host"), json!("error: Device is busy")),
        "{out:?}"
    );
    assert_eq!(out.last().unwrap()["ok"], false, "{out:?}");
    assert!(s.model().in_host_request());
    assert_eq!(s.model().snapshot(), waiting);

    // the user confirms what the camera brought
    let (_, out) = ask(&mut s, r#"{"cmd":"click","text":"Confirm"}"#);
    assert_eq!(out[0]["template"], "qr_alert", "{out:?}");
    assert!(
        out.iter().all(|e| e["event"] != "host"),
        "the answer goes to the camera: {out:?}"
    );
    assert_eq!(s.model().host_result.as_deref(), Some(signed.as_str()));
}

/// The refusal is the model's, not the session's alone: a carrier that reaches the model around
/// the session finds it too, where it found the legacy's replacement before (a request still
/// open was over before the new one began).
#[test]
fn a_request_that_reaches_the_model_around_the_session_is_refused_as_well() {
    let (mut s, _) = scanned();
    let waiting = s.model().snapshot();

    let model = s.model_mut();
    assert!(
        model
            .host_begin("import_mnemonic abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about")
            .is_none(),
        "not begun"
    );
    assert_eq!(model.busy_answer(), Some(specte_model::Model::BUSY));
    assert_eq!(model.snapshot(), waiting);
    assert!(model.in_host_request());
}
