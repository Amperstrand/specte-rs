//! The wallet choice of the loopback: the real wallet is the default, `--wallet=real` selects
//! the same default, and `--wallet=recorded` selects the recorded answers (`VectorCrypto`).

use std::collections::BTreeMap;

use serde_json::{json, Value as J};
use specte_crypto::{Entropy, Network, RealCrypto};
use specte_device::timed::{Stats, TimedCrypto};
use specte_device::wallet::{REAL_FLAG, RECORDED_FLAG};
use specte_device::{Board, Session, WalletMode};
use specte_model::{Clock, Model, Spec, Var, VectorCrypto};

struct FixedClock;

impl Clock for FixedClock {
    fn now_ns(&mut self) -> u64 {
        1
    }
}

struct StubEntropy;

impl Entropy for StubEntropy {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        for (i, b) in bytes.iter_mut().enumerate() {
            *b = (i as u8).wrapping_add(1);
        }
        true
    }
}

struct TestBoard {
    mode: WalletMode,
    stats: Option<&'static Stats>,
}

impl Board for TestBoard {
    fn status(&mut self) -> J {
        json!({
            "sd": false,
            "crypto": Stats::status_field(self.stats),
        })
    }

    fn identity(&mut self) -> J {
        json!({
            "board": "loopback",
            "wallet": self.mode.is_real(),
            "crypto": self.mode.crypto_name(),
        })
    }
}

fn identity_and_status(mode: WalletMode) -> (J, J) {
    let spec = Spec::load();
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".to_string()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));

    let stats: Option<&'static Stats> = mode.is_real().then(|| &*Box::leak(Box::default()));
    let wallet: Box<dyn specte_model::Crypto> = match stats {
        Some(stats) => {
            let real = RealCrypto::with_entropy(Network::Regtest, Box::new(StubEntropy));
            Box::new(TimedCrypto::new(Box::new(real), Box::new(|| 0), stats))
        }
        None => Box::new(VectorCrypto::new(&spec)),
    };
    let mut session = Session::new(Model::with_crypto(
        spec,
        "boot",
        vars,
        Box::new(FixedClock),
        wallet,
    ));
    let mut board = TestBoard { mode, stats };

    let mut out = Vec::new();
    session.command(b"!identity", &mut out, &mut board);
    let ident: J = serde_json::from_str(out.last().expect("identity event")).expect("json");
    out.clear();
    session.command(b"!status", &mut out, &mut board);
    let status: J = serde_json::from_str(out.last().expect("status event")).expect("json");
    (ident, status)
}

#[test]
fn default_wallet_mode_is_real_and_recorded_is_explicit() {
    assert_eq!(WalletMode::from_args(["regtest"]), Ok(WalletMode::Real));
    assert_eq!(WalletMode::from_args([""; 0]), Ok(WalletMode::Real));
    assert_eq!(WalletMode::from_args([REAL_FLAG]), Ok(WalletMode::Real));
    assert_eq!(
        WalletMode::from_args(["regtest", RECORDED_FLAG]),
        Ok(WalletMode::Recorded)
    );
    assert_eq!(
        WalletMode::from_args([REAL_FLAG, RECORDED_FLAG]),
        Ok(WalletMode::Recorded)
    );
    assert_eq!(
        WalletMode::from_args([RECORDED_FLAG, REAL_FLAG]),
        Ok(WalletMode::Real)
    );
    assert!(WalletMode::from_args(["--wallet=fake"]).is_err());

    assert!(WalletMode::Real.is_real());
    assert_eq!(WalletMode::Real.crypto_name(), "specte-wallet");
    assert!(!WalletMode::Recorded.is_real());
    assert_eq!(WalletMode::Recorded.crypto_name(), "recorded");
}

#[test]
fn session_identity_and_status_reflect_the_wallet_mode() {
    let (ident, status) = identity_and_status(WalletMode::from_args(["regtest"]).unwrap());
    assert_eq!(ident["wallet"], true);
    assert_eq!(ident["crypto"], "specte-wallet");
    assert!(status["crypto"].is_object());

    let (ident, status) =
        identity_and_status(WalletMode::from_args(["regtest", RECORDED_FLAG]).unwrap());
    assert_eq!(ident["wallet"], false);
    assert_eq!(ident["crypto"], "recorded");
    assert!(status["crypto"].is_null());
}

/// Over the console of the loopback, with the real wallet behind the figures of the board
/// (`TimedCrypto`, as the loopback holds it): a request `addwallet` opens the screen that
/// asks to confirm the wallet, and its labels hold the line of the policy of the wallet
/// asked about, read from its descriptor before the wallet is the device's (#332). The
/// wallet, once added, says the same line on the screen of its details (#329).
#[test]
fn a_wallet_asked_about_shows_its_policy_over_the_console() {
    const WORDS: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
    const TPUB44: &str = "tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba";
    let stats: &'static Stats = Box::leak(Box::default());
    let mut real = RealCrypto::with_entropy(Network::Regtest, Box::new(StubEntropy));
    real.load_words(WORDS).expect("the key of the test mnemonic");
    let wallet: Box<dyn specte_model::Crypto> =
        Box::new(TimedCrypto::new(Box::new(real), Box::new(|| 0), stats));
    let spec = Spec::load();
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".to_string()));
    vars.insert("wallets".to_string(), Var::List(vec!["Default".to_string()]));
    let mut session = Session::new(Model::with_crypto(
        spec,
        "wallets.list",
        vars,
        Box::new(FixedClock),
        wallet,
    ));
    let mut board = TestBoard { mode: WalletMode::Real, stats: Some(stats) };
    let mut said = |session: &mut Session, board: &mut TestBoard, line: &str| -> String {
        let mut out = Vec::new();
        session.command(line.as_bytes(), &mut out, board);
        println!("> {line}");
        for answer in &out {
            println!("< {answer}");
        }
        out.join("\n")
    };

    let request = format!("addwallet Savings&wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)");
    let line = format!(r#"{{"cmd":"host","request":"{request}"}}"#);
    said(&mut session, &mut board, &line);
    let shown = session.model().snapshot();
    assert_eq!(shown.state, "wallet.confirm");
    assert_eq!(shown.title, "Add wallet \"Savings\"?");
    assert_eq!(shown.labels, ["Policy: Native Segwit, single key"]);

    let answered = said(&mut session, &mut board, r#"{"cmd":"click","text":"Confirm"}"#);
    assert!(answered.contains(r#""event":"host""#) && answered.contains("success"), "{answered}");

    said(&mut session, &mut board, r#"{"cmd":"click","text":"Savings"}"#);
    said(&mut session, &mut board, r#"{"cmd":"click","text":"\uf013 Settings"}"#);
    said(&mut session, &mut board, r#"{"cmd":"click","text":"Show detailed information"}"#);
    let info = session.model().snapshot();
    // the title is the name of the wallet, and the labels are what stands beside it
    assert_eq!(info.state, "wallet.info");
    assert_eq!((info.title.as_str(), info.labels.as_slice()), ("Savings", ["Policy: Native Segwit, single key"].as_slice()));
}
