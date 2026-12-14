use super::*;
use alloc::collections::BTreeMap;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use specte_model::{Clock, Model, Spec, Var, VectorCrypto};

use crate::frame::Frame;
use crate::session::{Board, Session};

struct DummyClock;
impl Clock for DummyClock {
    fn now_ns(&mut self) -> u64 {
        0
    }
}

struct TestBoard {
    card: CardSaid,
    live_present: bool,
}

impl Board for TestBoard {
    fn status(&mut self) -> J {
        json!({
            "sd": self.card.status_sd(self.live_present),
        })
    }

    fn identity(&mut self) -> J {
        let mut event = json!({
            "board": "test",
            "sd": self.card.is_ready(),
        });
        if let (J::Object(event), J::Object(card)) = (&mut event, self.card.identity_json()) {
            event.extend(card);
        }
        event
    }

    fn framebuffer(&mut self) -> Result<Frame<'_>, String> {
        Err("none".to_string())
    }

    fn now_ms(&mut self) -> u64 {
        0
    }
}

fn session_status_and_identity(card: CardSaid, live_present: bool) -> (J, J) {
    let spec = Spec::load();
    let crypto = Box::new(VectorCrypto::new(&spec));
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let model = Model::with_crypto(spec, "boot", vars, Box::new(DummyClock), crypto);
    let mut session = Session::new(model);
    let mut board = TestBoard { card, live_present };

    let mut out = Vec::new();
    session.command(b"!status", &mut out, &mut board);
    assert_eq!(out.len(), 1);
    let status: J = serde_json::from_str(&out[0]).expect("valid status JSON");

    out.clear();
    session.command(b"!identity", &mut out, &mut board);
    assert_eq!(out.len(), 1);
    let identity: J = serde_json::from_str(&out[0]).expect("valid identity JSON");

    (status, identity)
}

#[test]
fn status_and_identity_report_sd_true_only_when_card_present_and_answered() {
    let (status, identity) = session_status_and_identity(CardSaid::Ready { blocks: 2048 }, true);
    assert_eq!(status["event"], "status");
    assert_eq!(status["sd"], true);
    assert_eq!(identity["event"], "identity");
    assert_eq!(identity["sd"], true);
    assert_eq!(identity["card"]["slot"], "sdmmc");
    assert_eq!(identity["card"]["blocks"], 2048);

    let (status_removed, identity_removed) =
        session_status_and_identity(CardSaid::Ready { blocks: 2048 }, false);
    assert_eq!(status_removed["sd"], false);
    assert_eq!(identity_removed["sd"], true);

    let (status_absent, identity_absent) = session_status_and_identity(CardSaid::Absent, false);
    assert_eq!(status_absent["sd"], false);
    assert_eq!(identity_absent["sd"], false);
    assert_eq!(identity_absent["card"], "absent");

    let (status_failed, identity_failed) =
        session_status_and_identity(CardSaid::DidNotAnswer(SlotError::Timeout), true);
    assert_eq!(status_failed["sd"], false);
    assert_eq!(identity_failed["sd"], false);
    assert_eq!(identity_failed["card"]["error"], "slot request timed out");
}

#[test]
fn probe_distinguishes_ready_absent_and_did_not_answer() {
    let shared = LocalShared::new();
    let worker = Worker::new(shared.clone());
    let host = ScriptedHost::new(true, 100).with_on_wake(move || {
        let mut wbuf = [0u8; BLOCK_BYTES];
        if let Some(job) = worker.take(&mut wbuf) {
            match job.request {
                Request::Acquire => {
                    worker.finish(job.id, Reply::Acquired { blocks: 4096 }, None);
                }
                Request::Release => {
                    worker.finish(job.id, Reply::Ok, None);
                }
                _ => unreachable!(),
            }
        }
    });
    let mut client = Client::new(shared, host);
    let said = CardSaid::probe(&mut client);
    assert_eq!(said, CardSaid::Ready { blocks: 4096 });
    assert!(said.is_ready());
    assert_eq!(
        said.boot_line().as_str(),
        "card: sdmmc 4-bit, 4096 blocks (2097152 bytes)"
    );

    let shared2 = LocalShared::new();
    let host2 = ScriptedHost::new(true, 500);
    let mut client2 = Client::new(shared2, host2).with_timeouts(1_000, 1_000);
    let said2 = CardSaid::probe(&mut client2);
    assert_eq!(said2, CardSaid::DidNotAnswer(SlotError::Timeout));
    assert!(!said2.is_ready());
    assert_eq!(
        said2.boot_line().as_str(),
        "card: absent (slot request timed out)"
    );
}
