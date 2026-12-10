//! The console of the device and the gate towards its host: what a request of the host gets
//! from the first screen of the device, and what becomes of a request open when the device
//! starts over. The gate itself is replayed in `rust/model/tests/session_authz.rs` and in
//! `rust/crypto/tests/session_authz.rs`; this is the same device as the harness drives it,
//! line by line.

#![allow(dead_code)]

mod support {
    include!("../../../model/tests/support/commands.rs");
}
use serde_json::{json, Value as J};
use specte_crypto::{Entropy, RealCrypto};
use specte_device::{Flow, Session};
use specte_model::*;
use support::*;

/// The clock of the host, as the tests of the session have it.
struct Ticking(u64);

impl Clock for Ticking {
    fn now_ns(&mut self) -> u64 {
        self.0 += 1;
        self.0
    }
}

/// The entropy of the host, as the loopback has it: `/dev/urandom`, whole or not at all.
struct Random;

impl Entropy for Random {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        use std::io::Read;
        std::fs::File::open("/dev/urandom")
            .and_then(|mut file| file.read_exact(bytes))
            .is_ok()
    }
}

/// A device on its first screen, with the wallet of the recorded answers (`real` is false)
/// or the real one, a PIN set or none.
fn device(pin_set: bool, real: bool) -> Session {
    let spec = Spec::load();
    let crypto: Box<dyn Crypto> = match real {
        false => Box::new(VectorCrypto::new(&spec)),
        true => Box::new(RealCrypto::with_entropy(
            specte_crypto::Network::Regtest,
            Box::new(Random),
        )),
    };
    let mut vars = std::collections::BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(pin_set));
    vars.insert("pin".to_string(), Var::Str(PIN.into()));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    Session::new(Model::with_crypto(
        spec,
        "boot",
        vars,
        Box::new(Ticking(0)),
        crypto,
    ))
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

/// Send one control line of the spike (`!wipe`, `!reset`); the flow and the lines back.
fn spike(session: &mut Session, line: &[u8]) -> (Flow, Vec<J>) {
    let mut out = Vec::new();
    let flow = session.command(line, &mut out, &mut ());
    (
        flow,
        out.iter()
            .map(|l| serde_json::from_str(l).expect("JSON"))
            .collect(),
    )
}

/// What the device answered the host, in order.
fn answered(out: &[J]) -> Vec<String> {
    out.iter()
        .filter(|l| l["event"] == "host")
        .map(|l| l["result"].as_str().unwrap_or_default().to_string())
        .collect()
}

/// How many screens the device drew.
fn screens(out: &[J]) -> usize {
    out.iter().filter(|l| l["event"] == "screen").count()
}

#[test]
fn from_its_pin_pad_the_device_answers_the_host_with_the_refusal_alone() {
    for real in [false, true] {
        for pin_set in [false, true] {
            for (cmd, request) in commands(AN_ADDRESS) {
                let mut session = device(pin_set, real);
                let screen = session.model().state.clone();
                let (flow, out) = ask(&mut session, &json!({"cmd": "host", "request": request}));
                assert_eq!(flow, Flow::Open, "real {real}, pin set {pin_set}, {cmd}");
                assert_eq!(
                    answered(&out),
                    [REFUSAL.to_string()],
                    "real {real}, pin set {pin_set}, {cmd}"
                );
                assert_eq!(
                    screens(&out),
                    0,
                    "real {real}, pin set {pin_set}, {cmd} drew a screen: {out:?}"
                );
                assert_eq!(
                    out.iter().filter(|l| l["event"] == "ack").count(),
                    1,
                    "{out:?}"
                );
                assert_eq!(
                    session.model().state,
                    screen,
                    "real {real}, pin set {pin_set}, {cmd}"
                );
            }
        }
    }
}

#[test]
fn a_locked_device_answers_the_refusal_until_the_pin_is_entered() {
    // the real wallet, a key typed by the user, then "Lock device"
    let mut session = device(false, true);
    ask(&mut session, &json!({"cmd": "pin", "value": PIN}));
    ask(&mut session, &json!({"cmd": "pin", "value": PIN}));
    ask(
        &mut session,
        &json!({"cmd": "click", "text": "Enter recovery phrase"}),
    );
    ask(&mut session, &json!({"cmd": "mnemonic", "value": WORDS}));
    ask(&mut session, &json!({"cmd": "click", "text": "<DONE>"}));
    assert_eq!(
        answered(
            &ask(
                &mut session,
                &json!({"cmd": "host", "request": "fingerprint"})
            )
            .1
        ),
        [FINGERPRINT.to_string()]
    );
    ask(
        &mut session,
        &json!({"cmd": "click", "text": "Lock device"}),
    );
    assert_eq!(session.model().state, "pin.enter");
    for (cmd, request) in commands(AN_ADDRESS) {
        let (_, out) = ask(&mut session, &json!({"cmd": "host", "request": request}));
        assert_eq!(answered(&out), [REFUSAL.to_string()], "{cmd}");
        assert_eq!(screens(&out), 0, "{cmd}");
    }
    ask(&mut session, &json!({"cmd": "pin", "value": PIN}));
    assert_eq!(session.model().state, "menu.main");
    assert_eq!(
        answered(
            &ask(
                &mut session,
                &json!({"cmd": "host", "request": "fingerprint"})
            )
            .1
        ),
        [FINGERPRINT.to_string()]
    );
}

#[test]
fn a_request_open_refuses_the_next_and_the_wipe_is_a_reset() {
    let mut session = device(false, false);
    ask(&mut session, &json!({"cmd": "pin", "value": PIN}));
    ask(&mut session, &json!({"cmd": "pin", "value": PIN}));
    // a request that waits for the user opens its screen and is not answered yet
    let (flow, out) = ask(
        &mut session,
        &json!({"cmd": "host", "request": OTHER_WORDS}),
    );
    assert_eq!(flow, Flow::Open);
    assert!(answered(&out).is_empty(), "{out:?}");
    assert_eq!(session.model().state, "mnemonic.imported");
    // the next request is refused while the first one waits
    let (flow, out) = ask(
        &mut session,
        &json!({"cmd": "host", "request": "fingerprint"}),
    );
    assert_eq!(flow, Flow::Open);
    assert!(answered(&out).is_empty(), "{out:?}");
    assert!(
        out.iter().any(|l| l["event"] == "ack" && l["ok"] == false),
        "{out:?}"
    );
    // `!wipe` is a flow of reset. On a flow that is not `Open` the firmware flushes the console
    // and makes a system reset (`rust/board/firmware/src/main.rs`, after the loop of a session),
    // so the request that is open ends with the session: no test drives that reset here. What is
    // asserted is the flow, and that a session that follows starts as at the first start of the
    // device (a new one is built for it).
    let (flow, out) = spike(&mut session, b"!wipe");
    assert_eq!(flow, Flow::Reset);
    assert!(out.iter().any(|l| l["wiping"] == true), "{out:?}");
    let mut session = device(false, false);
    let (_, out) = ask(
        &mut session,
        &json!({"cmd": "host", "request": "fingerprint"}),
    );
    assert_eq!(answered(&out), [REFUSAL.to_string()], "{out:?}");
    // the reset line ends the session the same way
    let mut session = device(false, false);
    assert!(matches!(spike(&mut session, b"!reset").0, Flow::Reset));
}
