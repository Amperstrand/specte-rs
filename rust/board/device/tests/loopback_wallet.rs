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
    real.load_words(WORDS)
        .expect("the key of the test mnemonic");
    let wallet: Box<dyn specte_model::Crypto> =
        Box::new(TimedCrypto::new(Box::new(real), Box::new(|| 0), stats));
    let spec = Spec::load();
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".to_string()));
    vars.insert(
        "wallets".to_string(),
        Var::List(vec!["Default".to_string()]),
    );
    let mut session = Session::new(Model::with_crypto(
        spec,
        "wallets.list",
        vars,
        Box::new(FixedClock),
        wallet,
    ));
    let mut board = TestBoard {
        mode: WalletMode::Real,
        stats: Some(stats),
    };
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

    let answered = said(
        &mut session,
        &mut board,
        r#"{"cmd":"click","text":"Confirm"}"#,
    );
    assert!(
        answered.contains(r#""event":"host""#) && answered.contains("success"),
        "{answered}"
    );

    said(
        &mut session,
        &mut board,
        r#"{"cmd":"click","text":"Savings"}"#,
    );
    said(
        &mut session,
        &mut board,
        r#"{"cmd":"click","text":"\uf013 Settings"}"#,
    );
    said(
        &mut session,
        &mut board,
        r#"{"cmd":"click","text":"Show detailed information"}"#,
    );
    let info = session.model().snapshot();
    // the title is the name of the wallet, and the labels are what stands beside it
    assert_eq!(info.state, "wallet.info");
    assert_eq!(info.title, "Savings");
    assert_eq!(info.labels, ["Policy: Native Segwit, single key"]);
}

#[test]
fn fresh_start_and_non_table_screens_never_ask_the_real_wallet_for_phrase() {
    const PIN: &str = "1234";
    let spec = Spec::load();
    let words = spec
        .test_vector("phrase")
        .expect("spec keeps test phrase")
        .to_string();
    let expected_words: Vec<&str> = words.split_whitespace().collect();

    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".to_string()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));

    let stats: &'static Stats = Box::leak(Box::default());
    let real = RealCrypto::with_entropy(Network::Regtest, Box::new(StubEntropy));
    let wallet: Box<dyn specte_model::Crypto> =
        Box::new(TimedCrypto::new(Box::new(real), Box::new(|| 0), stats));
    let mut session = Session::new(Model::with_crypto(
        spec,
        "boot",
        vars,
        Box::new(FixedClock),
        wallet,
    ));
    let mut board = TestBoard {
        mode: WalletMode::Real,
        stats: Some(stats),
    };

    let run = |session: &mut Session, board: &mut TestBoard, line: &str| -> Vec<J> {
        let mut out = Vec::new();
        session.command(line.as_bytes(), &mut out, board);
        out.into_iter()
            .map(|raw| serde_json::from_str(&raw).expect("valid json event"))
            .collect()
    };
    let command = |session: &mut Session, board: &mut TestBoard, cmd: J| -> Vec<J> {
        run(session, board, &cmd.to_string())
    };
    let status = |session: &mut Session, board: &mut TestBoard| -> J {
        run(session, board, "!status").pop().expect("status event")
    };
    let phrase_calls = |st: &J| -> u64 { st["crypto"]["phrase"]["calls"].as_u64().unwrap_or(0) };
    let click = |session: &mut Session, board: &mut TestBoard, text: &str| {
        command(session, board, json!({"cmd": "click", "text": text}));
    };
    let pin = |session: &mut Session, board: &mut TestBoard| {
        command(session, board, json!({"cmd": "pin", "value": PIN}));
    };

    run(&mut session, &mut board, r#"{"cmd":"screen"}"#);
    command(
        &mut session,
        &mut board,
        json!({"cmd": "host", "request": "fingerprint"}),
    );
    let before_pin = status(&mut session, &mut board);
    let asked_before_pin: Vec<&str> = before_pin["crypto"]
        .as_object()
        .expect("crypto object")
        .keys()
        .map(String::as_str)
        .collect();
    assert!(
        asked_before_pin.iter().all(|k| *k == "is_locked"),
        "before the PIN only is_locked may be asked; got {asked_before_pin:?}"
    );
    assert_eq!(phrase_calls(&before_pin), 0);

    pin(&mut session, &mut board);
    pin(&mut session, &mut board);
    click(&mut session, &mut board, "Enter recovery phrase");
    command(
        &mut session,
        &mut board,
        json!({"cmd": "mnemonic", "value": words}),
    );
    click(&mut session, &mut board, "\u{f00c} Done");
    let at_menu = status(&mut session, &mut board);
    assert_eq!(
        at_menu["crypto"]["load_mnemonic"]["calls"].as_u64(),
        Some(1)
    );
    assert_eq!(
        phrase_calls(&at_menu),
        0,
        "at main menu before any tap: {at_menu}"
    );

    click(&mut session, &mut board, "Wallets");
    click(&mut session, &mut board, "Default");
    click(&mut session, &mut board, "Close");
    click(&mut session, &mut board, "\u{f053} Back");
    click(&mut session, &mut board, "Settings");
    click(&mut session, &mut board, "Show recovery phrase");
    let before_export_confirm = status(&mut session, &mut board);
    assert_eq!(
        phrase_calls(&before_export_confirm),
        0,
        "walking menus, wallet address, settings and warning must not call phrase: {before_export_confirm}"
    );

    click(&mut session, &mut board, "Confirm");
    let at_export_pin = status(&mut session, &mut board);
    assert_eq!(
        phrase_calls(&at_export_pin),
        1,
        "only the wallet_before pre-check on Confirm should call phrase, not drawing pin.enter: {at_export_pin}"
    );

    pin(&mut session, &mut board);
    let at_export = status(&mut session, &mut board);
    assert_eq!(
        phrase_calls(&at_export),
        2,
        "drawing mnemonic.export calls phrase once: {at_export}"
    );
    let shown_words: Vec<&str> = session
        .screen()
        .labels
        .iter()
        .filter(|l| l.w == 180)
        .map(|l| l.text.as_str())
        .collect();
    assert_eq!(shown_words, expected_words);
}
