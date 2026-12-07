//! The seam between the model and the wallet: what the model asks of a `Crypto` and
//! when, replayed with a wallet that writes down every call and answers what the test
//! says. Whether the recorded answers match the stories is `stories.rs`.

use specte_model::*;
use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};

/// What the wallet was asked, in order.
#[derive(Clone, Default)]
struct Log(Arc<Mutex<Vec<String>>>);

impl Log {
    fn push(&self, call: impl Into<String>) {
        self.0.lock().unwrap().push(call.into());
    }
    fn so_far(&self) -> Vec<String> {
        self.0.lock().unwrap().clone()
    }
}

/// A wallet that writes down what it is asked and answers what it was told.
struct Fake {
    log: Log,
    ours: Result<bool, String>,
    words_load: bool,
    review: Result<Review, String>,
    signature: Result<String, String>,
}

impl Crypto for Fake {
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        self.log.push(format!("answer {command} {args} {network}"));
        Ok(format!("answered {command}"))
    }
    fn check_wallet(&self, name: &str, descriptor: &str) -> Result<bool, String> {
        self.log.push(format!("check {name} {descriptor}"));
        self.ours.clone()
    }
    fn add_wallet(&mut self, name: &str, descriptor: &str) -> Result<(), String> {
        self.log.push(format!("add {name} {descriptor}"));
        Ok(())
    }
    fn rename_wallet(&mut self, from: &str, to: &str) {
        self.log.push(format!("rename {from} {to}"));
    }
    fn remove_wallet(&mut self, name: &str) {
        self.log.push(format!("remove {name}"));
    }
    fn load_mnemonic(&mut self, words: &str) -> Result<(), String> {
        self.log.push(format!("load {words}"));
        if self.words_load {
            Ok(())
        } else {
            Err("error: Wallet error: KeyStoreError".into())
        }
    }
    fn unload(&mut self) {
        self.log.push("unload".to_string());
    }
    fn review(&mut self, psbt: &str, network: &str) -> Result<Review, String> {
        self.log.push(format!("review {psbt} {network}"));
        self.review.clone()
    }
    fn sign(&mut self) -> Result<String, String> {
        self.log.push("sign".to_string());
        self.signature.clone()
    }
    fn cancel(&mut self) {
        self.log.push("cancel".to_string());
    }
}

const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const PSBT: &str = "cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V";
const DESCRIPTOR: &str = "wpkh([73c5da0a/44h/1h/0h]tpubDC5/0/*)";
const REQUEST: &str = "addwallet Legacy&wpkh([73c5da0a/44h/1h/0h]tpubDC5/0/*)";
const DUPLICATE: &str = "error: Wallet error: Wallet with this descriptor already exists";

fn wallet(
    log: &Log,
    ours: Result<bool, String>,
    review: Result<Review, String>,
    words_load: bool,
) -> Fake {
    Fake {
        log: log.clone(),
        ours,
        words_load,
        review,
        signature: Ok("signed psbt".into()),
    }
}

/// What the wallet reads in a PSBT with one input and nothing to warn about.
fn one_input() -> Result<Review, String> {
    Ok(Review {
        inputs: 1,
        ..Review::default()
    })
}

/// The model on a state with the wallet behind it, as a fresh testnet device.
fn model_at(state: &str, wallet: Fake) -> (Model, Log) {
    let log = wallet.log.clone();
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    (
        Model::with_crypto(
            Spec::load(),
            state,
            vars,
            Box::new(SystemClock),
            Box::new(wallet),
        ),
        log,
    )
}

/// A device that comes up without a PIN and recovers the test mnemonic.
fn recovered(wallet: Fake) -> (Model, Log) {
    let (mut model, log) = model_at("boot", wallet);
    model.act(&Action::Pin("1234".into())).expect("pin");
    model.act(&Action::Pin("1234".into())).expect("pin again");
    model
        .act(&Action::Click("Enter recovery phrase".into()))
        .expect("the screen");
    model
        .act(&Action::Mnemonic(WORDS.into()))
        .expect("the words");
    (model, log)
}

/// The model never says a key is loaded that the wallet could not make: the tap that
/// would is refused and the screen stays.
#[test]
fn a_key_the_wallet_cannot_load_is_not_loaded() {
    let log = Log::default();
    let (mut model, log) = recovered(wallet(&log, Ok(true), one_input(), false));
    assert_eq!(model.state, "mnemonic.recover");
    assert_eq!(
        model.act(&Action::Click("\u{F00C} Done".into())),
        Err("error: Wallet error: KeyStoreError".to_string())
    );
    assert_eq!(model.state, "mnemonic.recover", "the screen stays");
    assert_ne!(model.vars.get("mnemonic_loaded"), Some(&Var::Bool(true)));
    assert_eq!(log.so_far(), [format!("load {WORDS}")]);
}

/// The words the user typed reach the wallet before the model says a key is loaded.
#[test]
fn the_typed_words_reach_the_wallet() {
    let log = Log::default();
    let (mut model, log) = recovered(wallet(&log, Ok(true), one_input(), true));
    model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("loaded");
    assert_eq!(model.state, "menu.main");
    assert_eq!(model.vars.get("mnemonic_loaded"), Some(&Var::Bool(true)));
    assert_eq!(log.so_far(), [format!("load {WORDS}")]);
}

/// Words the host sends are loaded like words the user typed, once the user confirmed
/// them; a PSBT or a descriptor that comes without its command word is read the same.
#[test]
fn a_request_told_by_its_payload_is_read_the_same() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    let first = model.host_begin(WORDS).expect("the screen");
    assert_eq!(first.state, "mnemonic.imported");
    assert_eq!(model.host_cmd(), "import_mnemonic");
    assert!(log.so_far().is_empty(), "nothing before the user confirmed");
    let back = model.act(&Action::Click("Confirm".into())).expect("loaded");
    assert_eq!(back.state, "menu.main");
    assert_eq!(log.so_far(), [format!("load {WORDS}")]);

    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    assert_eq!(
        model.host_begin(PSBT).expect("a screen").state,
        "tx.confirm"
    );
    assert_eq!(log.so_far(), [format!("review {PSBT} regtest")]);

    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    assert_eq!(
        model
            .host_begin("Legacy&wpkh([73c5da0a/44h/1h/0h]tpubDC5/0/*)")
            .expect("a screen")
            .state,
        "wallet.confirm"
    );
    assert_eq!(log.so_far(), [format!("check Legacy {DESCRIPTOR}")]);
    model.act(&Action::Click("Confirm".into())).expect("added");
    assert_eq!(log.so_far()[1], format!("add Legacy {DESCRIPTOR}"));
}

/// A wipe reaches the wallet: the key is gone, with every wallet.
#[test]
fn a_wipe_unloads_the_wallet() {
    let log = Log::default();
    let (mut model, log) = model_at("prompt.wipe", wallet(&log, Ok(true), one_input(), true));
    model
        .vars
        .insert("mnemonic_loaded".to_string(), Var::Bool(true));
    model.act(&Action::Click("Confirm".into())).expect("wiped");
    assert_eq!(model.vars.get("mnemonic_loaded"), Some(&Var::Bool(false)));
    assert_eq!(log.so_far(), ["unload".to_string()]);
}

/// Whether the keys of a wallet are the device's is the wallet's to say; the wallet
/// gets the wallet when the user confirmed and not before.
#[test]
fn adding_a_wallet_is_the_wallets_to_decide() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    let first = model.host_begin(REQUEST).expect("a screen");
    assert_eq!(first.state, "wallet.confirm");
    assert_eq!(first.title, "Add wallet \"Legacy\"?");
    assert_eq!(
        log.so_far(),
        [format!("check Legacy {DESCRIPTOR}")],
        "nothing before the user"
    );
    let back = model.act(&Action::Click("Confirm".into())).expect("added");
    assert_eq!(model.host_result.as_deref(), Some("success"));
    assert_eq!(
        back.state, "menu.main",
        "back to where the request came from"
    );
    assert_eq!(
        log.so_far(),
        [
            format!("check Legacy {DESCRIPTOR}"),
            format!("add Legacy {DESCRIPTOR}"),
            "cancel".to_string()
        ]
    );

    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(false), one_input(), true));
    assert_eq!(
        model.host_begin(REQUEST).expect("a screen").state,
        "prompt.wallet_nokey",
        "none of the keys is ours: a warning first"
    );
    let next = model
        .act(&Action::Click("Confirm".into()))
        .expect("goes on");
    assert_eq!(next.state, "wallet.confirm");
    assert_eq!(
        log.so_far(),
        [format!("check Legacy {DESCRIPTOR}")],
        "still nothing added"
    );
    model.act(&Action::Click("Confirm".into())).expect("added");
    assert_eq!(log.so_far()[1], format!("add Legacy {DESCRIPTOR}"));

    let log = Log::default();
    let (mut model, log) = model_at(
        "menu.main",
        wallet(&log, Err(DUPLICATE.to_string()), one_input(), true),
    );
    assert!(model.host_begin(REQUEST).is_none(), "nothing to confirm");
    assert_eq!(model.host_result.as_deref(), Some(DUPLICATE));
    assert!(!model.in_host_request());
    assert_eq!(model.state, "menu.main");
    assert_eq!(log.so_far(), [format!("check Legacy {DESCRIPTOR}")]);
}

/// Every warning a review raises comes up in the order of the pipeline, and nothing
/// is signed before the user went through all of them.
#[test]
fn the_warnings_come_in_order_and_nothing_is_signed_before_the_end() {
    let read = Review {
        inputs: 1,
        custom_sighash: true,
        only_custom_sighash: false,
        unknown_wallet: true,
        sighash_list: "Input 0: SINGLE".into(),
        ..Review::default()
    };
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), Ok(read), true));
    let first = model.host_begin(&format!("sign {PSBT}")).expect("a screen");
    assert_eq!(first.state, "prompt.sighash");
    assert!(
        first.message.contains("Input 0: SINGLE"),
        "{}",
        first.message
    );
    assert_eq!(log.so_far(), [format!("review {PSBT} regtest")]);

    model
        .act(&Action::Click("Proceed anyway".into()))
        .expect("goes on");
    assert_eq!(
        model.state, "prompt.unknown_wallet",
        "nothing is signed yet, so the already-signed warning is skipped"
    );
    assert!(model.host_result.is_none());
    model
        .act(&Action::Click("Confirm".into()))
        .expect("goes on");
    assert_eq!(model.state, "tx.confirm");
    assert!(
        !log.so_far().iter().any(|c| c == "sign"),
        "nothing signed before the user: {:?}",
        log.so_far()
    );

    model.act(&Action::Click("Confirm".into())).expect("signed");
    assert_eq!(model.state, "alert.tx_signed");
    assert_eq!(model.host_result.as_deref(), Some("signed psbt"));
    assert_eq!(
        log.so_far(),
        [format!("review {PSBT} regtest"), "sign".to_string()]
    );
}

/// "Only sign ALL" goes past the warning while an input still has the default type:
/// the flag of the review is what the row asks for.
#[test]
fn only_sign_all_is_there_while_an_input_keeps_the_default_type() {
    let read = Review {
        inputs: 2,
        custom_sighash: true,
        only_custom_sighash: false,
        ..Review::default()
    };
    let log = Log::default();
    let (mut model, _log) = model_at("menu.main", wallet(&log, Ok(true), Ok(read), true));
    model.host_begin(&format!("sign {PSBT}")).expect("a screen");
    assert_eq!(model.state, "prompt.sighash");
    assert_eq!(model.vars.get("num_inputs"), Some(&Var::Int(2)));
    assert_eq!(model.vars.get("signed_inputs"), Some(&Var::Int(0)));
    model
        .act(&Action::Click("Only sign ALL".into()))
        .expect("only ALL");
    assert_eq!(
        model.state, "tx.confirm",
        "2 inputs, none signed: the already-signed warning is skipped"
    );
}

/// An input list where everything is signed asks whether to go on at all.
#[test]
fn an_already_signed_transaction_is_warned_about() {
    let read = Review {
        inputs: 1,
        signed: 1,
        ..Review::default()
    };
    let log = Log::default();
    let (mut model, _) = model_at("menu.main", wallet(&log, Ok(true), Ok(read), true));
    assert_eq!(
        model
            .host_begin(&format!("sign {PSBT}"))
            .expect("a screen")
            .state,
        "prompt.already_signed"
    );
}

/// A user that backs out of the confirmation signs nothing, and the wallet is told so.
#[test]
fn a_cancelled_request_signs_nothing() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    model.host_begin(&format!("sign {PSBT}")).expect("a screen");
    let back = model
        .act(&Action::Click("Cancel".into()))
        .expect("cancelled");
    assert_eq!(back.state, "menu.main");
    assert_eq!(model.host_result.as_deref(), Some("error: User cancelled"));
    assert!(!model.in_host_request());
    assert_eq!(
        log.so_far(),
        [format!("review {PSBT} regtest"), "cancel".to_string()]
    );
}

/// A request the wallet refuses to sign gets no screen: the refusal is the answer.
#[test]
fn a_refused_request_shows_nothing() {
    const REFUSED: &str = "error: Wallet error: taproot-denied: taproot is not this wallet's";
    let log = Log::default();
    let (mut model, log) = model_at(
        "menu.main",
        wallet(&log, Ok(true), Err(REFUSED.to_string()), true),
    );
    assert!(model.host_begin(&format!("sign {PSBT}")).is_none());
    assert_eq!(model.host_result.as_deref(), Some(REFUSED));
    assert_eq!(model.state, "menu.main");
    assert!(!model.in_host_request());
    assert_eq!(log.so_far(), [format!("review {PSBT} regtest")]);
}

/// What the wallet refuses to sign when asked is not signed: its refusal is the answer.
#[test]
fn what_the_wallet_refuses_to_sign_is_not_signed() {
    const REFUSED: &str =
        "error: Wallet error: key-mismatch: the key is not the one the input names";
    let log = Log::default();
    let (mut model, log) = model_at(
        "menu.main",
        Fake {
            signature: Err(REFUSED.to_string()),
            ..wallet(&log, Ok(true), one_input(), true)
        },
    );
    model.host_begin(&format!("sign {PSBT}")).expect("a screen");
    model
        .act(&Action::Click("Confirm".into()))
        .expect("the end of the screens");
    assert_eq!(model.state, "alert.tx_signed");
    assert_eq!(model.host_result.as_deref(), Some(REFUSED));
    assert_eq!(
        log.so_far(),
        [format!("review {PSBT} regtest"), "sign".to_string()]
    );
}

/// The confirmation screen shows what the wallet read: the amounts in the title, the
/// first page of the transaction; the details switch brings up the second.
#[test]
fn the_confirmation_shows_what_the_wallet_read() {
    let read = Review {
        inputs: 2,
        summary: "0.00100000 tBTC\nfrom \"Default\"".into(),
        page: vec![
            "bcrt1q somewhere".into(),
            "Fee: 1000 satoshi (1.00%)".into(),
        ],
        page2: vec!["2 INPUTS".into()],
        ..Review::default()
    };
    let log = Log::default();
    let (mut model, _) = model_at("menu.main", wallet(&log, Ok(true), Ok(read), true));
    let snap = model
        .host_begin(&format!("sign {PSBT}"))
        .expect("the confirmation");
    assert_eq!(snap.state, "tx.confirm");
    assert_eq!(snap.title, "Inputs:\n0.00100000 tBTC\nfrom \"Default\"");
    let texts = |model: &Model| {
        snapshot_widgets(&model.spec, model, &snap)
            .labels
            .into_iter()
            .map(|l| l.text)
            .collect::<Vec<_>>()
    };
    let shown = texts(&model);
    assert!(
        shown.contains(&"Fee: 1000 satoshi (1.00%)".to_string()),
        "{shown:?}"
    );
    assert!(
        !shown.contains(&"2 INPUTS".to_string()),
        "the details are down: {shown:?}"
    );
    model.vars.insert("details".into(), Var::Bool(true));
    let shown = texts(&model);
    assert!(shown.contains(&"2 INPUTS".to_string()), "{shown:?}");
    assert!(
        !shown.contains(&"Fee: 1000 satoshi (1.00%)".to_string()),
        "the summary is down: {shown:?}"
    );
}

/// The answers that need no screen go to the wallet with the request and the network.
#[test]
fn an_answer_without_a_screen_comes_from_the_wallet() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    assert!(model.host_begin("xpub m/44h/1h/0h").is_none());
    assert_eq!(model.host_result.as_deref(), Some("answered xpub"));
    assert_eq!(
        log.so_far(),
        ["answer xpub m/44h/1h/0h regtest".to_string()]
    );
}

/// Renaming and deleting a wallet on the device reaches the wallet.
#[test]
fn renaming_and_deleting_a_wallet_reach_the_wallet() {
    let log = Log::default();
    let (mut model, log) = model_at("wallet.rename", wallet(&log, Ok(true), one_input(), true));
    model
        .vars
        .insert("wallet.name".to_string(), Var::Str("Default".into()));
    model
        .vars
        .insert("wallets".to_string(), Var::List(vec!["Default".into()]));
    model.act(&Action::Text("Foo".into())).expect("typed");
    assert!(log.so_far().is_empty(), "nothing before Done");
    model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("renamed");
    assert_eq!(
        model.vars.get("wallets"),
        Some(&Var::List(vec!["Foo".into()]))
    );
    assert_eq!(log.so_far(), ["rename Default Foo".to_string()]);

    let log = Log::default();
    let (mut model, log) = model_at(
        "prompt.wallet_delete",
        wallet(&log, Ok(true), one_input(), true),
    );
    model
        .vars
        .insert("wallet.name".to_string(), Var::Str("Foo".into()));
    model
        .vars
        .insert("wallets".to_string(), Var::List(vec!["Foo".into()]));
    model
        .act(&Action::Click("Confirm".into()))
        .expect("deleted");
    assert_eq!(model.vars.get("wallets"), Some(&Var::List(vec![])));
    assert_eq!(log.so_far(), ["remove Foo".to_string()]);
}

/// With no wallet given, the recorded answers of the spec answer.
#[test]
fn the_recorded_wallet_answers_where_no_wallet_is_given() {
    let spec = Spec::load();
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(true));
    let mut model = Model::new(spec, "menu.main", vars);
    assert!(model.host_begin("fingerprint").is_none());
    assert_eq!(model.host_result.as_deref(), Some("73c5da0a"));
    model.host_begin("xpub m/44h/1h/0h");
    assert!(
        model.host_result.as_deref().unwrap().starts_with("tpub"),
        "{:?}",
        model.host_result
    );
    model.host_begin("getrandom");
    assert_eq!(model.host_result.as_deref(), Some("success"));
}
