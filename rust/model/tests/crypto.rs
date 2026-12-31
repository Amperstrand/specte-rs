//! The seam between the model and the wallet: what the model asks of a `Crypto` and
//! when, replayed with a wallet that writes down every call and answers what the test
//! says. Whether the recorded answers match the stories is `stories.rs`.

use specte_model::*;
use std::cell::Cell;
use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};

/// What the wallet was asked, in order.
#[derive(Clone, Default)]
struct Log(Arc<Mutex<Vec<String>>>);

impl Log {
    /// Notes one call of the wallet.
    fn push(&self, call: impl Into<String>) {
        self.0.lock().unwrap().push(call.into());
    }
    /// Every call so far, in order.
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
    /// The words `generate` and `phrase` answer with.
    made: String,
    /// Whether `phrase` is refused.
    refuses_phrase: bool,
    /// Whether `slip77` is refused: a device without a key.
    refuses_slip77: bool,
    /// Whether the request of a message signature can be read at all.
    refuses_message: bool,
    /// The address screen of the wallet, for the wallet list of the device.
    address: Option<ShownAddress>,
    /// The index the wallet refuses the address of.
    address_refused_at: Option<u32>,
    /// What a request that shows an address answers: the screen it opens, or its refusal.
    address_request: Result<Option<ShownAddress>, String>,
    /// Whether the device is locked: as the real wallet, nothing is answered meanwhile.
    locked: Cell<bool>,
    /// Whether a passphrase gives another key than the one loaded, as the real wallet says.
    another_key: Cell<bool>,
    /// Whether every command of the host is refused, as a device without a key refuses.
    refuses_answer: bool,
}

impl Fake {
    /// The refusal of the legacy for a request to a locked device.
    fn ready(&self) -> Result<(), String> {
        if self.locked.get() {
            Err("error: Device is locked".into())
        } else {
            Ok(())
        }
    }
}

impl Crypto for Fake {
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        self.ready()?;
        self.log.push(format!("answer {command} {args} {network}"));
        if self.refuses_answer {
            return Err("error: Device is locked".into());
        }
        Ok(format!("answered {command}"))
    }
    fn sign_message(&self, request: &str, network: &str) -> Result<String, String> {
        self.ready()?;
        self.log.push(format!("sign_message {request} {network}"));
        Ok("a signature".into())
    }
    fn wallet_address(
        &self,
        wallet: &str,
        index: u32,
        branch: u32,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.ready()?;
        self.log.push(format!(
            "wallet address {wallet} {index} {branch} {network}"
        ));
        if self.address_refused_at == Some(index) {
            return Err("error: Invalid index 2147483648".into());
        }
        Ok(self.address.clone())
    }
    fn show_address(
        &self,
        command: &str,
        args: &str,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.ready()?;
        self.log
            .push(format!("show address {command} {args} {network}"));
        self.address_request.clone()
    }
    fn show_message(&self, request: &str, network: &str) -> Result<ShownMessage, String> {
        self.ready()?;
        self.log.push(format!("show {request} {network}"));
        if self.refuses_message {
            return Err("error: Not my fingerprint".into());
        }
        // the text whole, between two rules, as the wallet gives it
        Ok(ShownMessage {
            path: "m/0/1".into(),
            message: "Message:\n\n__________________________________\nhello\n__________________________________"
                .into(),
        })
    }
    fn xpub_export(&self, derivation: &str, network: &str) -> Result<Option<ShownXpub>, String> {
        // asked as the real wallet is: the key of the derivation and the fingerprint of the
        // device, each through `answer`, so that a refusal there refuses here
        let canonical = self.answer("xpub", derivation, network)?;
        let fingerprint = self.answer("fingerprint", "", network)?;
        Ok(Some(ShownXpub {
            canonical,
            slip132: String::new(),
            origin: format!("[{fingerprint}{}]", derivation.trim_start_matches('m')),
        }))
    }
    fn slip77(&self) -> Result<String, String> {
        self.ready()?;
        self.log.push("slip77".to_string());
        if self.refuses_slip77 {
            Err("error: Device is locked".into())
        } else {
            Ok("a wif".into())
        }
    }
    fn check_wallet(&self, name: &str, descriptor: &str) -> Result<bool, String> {
        self.ready()?;
        self.log.push(format!("check {name} {descriptor}"));
        self.ours.clone()
    }
    fn add_wallet(&mut self, name: &str, descriptor: &str) -> Result<(), String> {
        self.ready()?;
        self.log.push(format!("add {name} {descriptor}"));
        Ok(())
    }
    fn rename_wallet(&mut self, from: &str, to: &str) {
        self.log.push(format!("rename {from} {to}"));
    }
    fn remove_wallet(&mut self, name: &str) {
        self.log.push(format!("remove {name}"));
    }
    fn generate(&mut self, words: usize) -> Result<String, String> {
        self.log.push(format!("generate {words}"));
        Ok(self.made.clone())
    }
    fn phrase(&self) -> Result<String, String> {
        if self.locked.get() {
            // the words of a locked key are refused, as the real wallet refuses them
            return Err("error: Device is locked".into());
        }
        self.log.push("phrase".to_string());
        if self.refuses_phrase {
            Err("error: Invalid mnemonic".into())
        } else {
            Ok(self.made.clone())
        }
    }
    fn load_mnemonic(&mut self, words: &str) -> Result<(), String> {
        self.log.push(format!("load {words}"));
        if self.words_load {
            // a key that is loaded ends the lock, as the real wallet's does
            self.locked.set(false);
            Ok(())
        } else {
            Err("error: Invalid mnemonic".into())
        }
    }
    fn load_kept(&mut self, from: &str) -> Result<(), String> {
        self.log.push(format!("kept {from}"));
        Ok(())
    }
    fn set_passphrase(&mut self, passphrase: &str) -> Result<bool, String> {
        self.ready()?;
        self.log.push(format!("passphrase {passphrase}"));
        Ok(self.another_key.get())
    }

    fn mnemonic_is_valid(&self, words: &str) -> bool {
        // no word list here: BIP-39's counts say whether there is anything to read
        self.log.push(format!("valid {words}"));
        let count = words.split_whitespace().count();
        count.is_multiple_of(3) && (12..=24).contains(&count)
    }
    fn unload(&mut self) {
        self.log.push("unload".to_string());
        self.locked.set(false);
    }
    fn lock(&mut self) {
        self.log.push("lock".to_string());
        self.locked.set(true);
    }
    fn unlock(&mut self) {
        self.log.push("unlock".to_string());
        self.locked.set(false);
    }
    fn is_locked(&self) -> bool {
        self.locked.get()
    }
    fn review(&mut self, psbt: &str, network: &str) -> Result<Review, String> {
        self.ready()?;
        self.log.push(format!("review {psbt} {network}"));
        self.review.clone()
    }
    fn sign(&mut self, sighash: Sighash, _confirmed: [u8; 32]) -> Result<String, String> {
        self.ready()?;
        self.log.push(format!("sign {sighash:?}"));
        self.signature.clone()
    }
    fn cancel(&mut self) {
        self.log.push("cancel".to_string());
    }
}

const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
/// The phrase the spec records for its test mnemonic: what the model shows where no
/// wallet names words.
const RECORDED: &str = WORDS;
const PSBT: &str = "cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V";
const DESCRIPTOR: &str = "wpkh([73c5da0a/44h/1h/0h]tpubDC5/0/*)";
const REQUEST: &str = "addwallet Legacy&wpkh([73c5da0a/44h/1h/0h]tpubDC5/0/*)";
const DUPLICATE: &str = "error: Wallet with this descriptor already exists";

/// A wallet for a test: it answers `ours`, `review` and `words_load` as told, and
/// signs without complaint.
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
        made: String::new(),
        refuses_phrase: false,
        refuses_slip77: false,
        refuses_message: false,
        address: None,
        address_refused_at: None,
        address_request: Ok(None),
        locked: Cell::new(false),
        another_key: Cell::new(true),
        refuses_answer: false,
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

/// The passphrase entered in the settings reaches the wallet when the user is done with
/// it, and only then: as the legacy derives the key again there (`set_mnemonic(password=pwd)`,
/// src/specter.py:419-424). Where that gives another key the wallets are the default one.
#[test]
fn the_passphrase_of_the_settings_derives_the_key_again() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    model
        .act(&Action::Click("Settings".into()))
        .expect("the settings");
    model
        .act(&Action::Click("Enter passphrase".into()))
        .expect("the screen");
    model
        .act(&Action::Text("correct horse battery staple".into()))
        .expect("typing");
    assert_eq!(log.so_far(), Vec::<String>::new(), "nothing before Done");
    model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("Done");
    assert_eq!(
        log.so_far(),
        ["passphrase correct horse battery staple".to_string()]
    );
    assert_eq!(
        (
            model.state.as_str(),
            model.str_var("passphrase_set").as_str()
        ),
        ("settings", "true")
    );
    assert_eq!(
        model.vars.get("wallets"),
        Some(&Var::List(vec!["Default".into()]))
    );
}

/// Nothing typed is an empty passphrase, the key of the words alone again: the screen starts
/// over where it is entered again (`get_input`, src/gui/async_gui.py:85-97, and
/// `InputScreen.__init__`, src/gui/screens/input.py:134-135), so the wallet is asked for
/// nothing, whatever was typed on the screen before.
#[test]
fn nothing_typed_is_the_key_of_the_words_alone_again() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    for said in ["correct horse battery staple", ""] {
        model
            .act(&Action::Click("Settings".into()))
            .expect("the settings");
        model
            .act(&Action::Click("Enter passphrase".into()))
            .expect("the screen");
        if !said.is_empty() {
            model.act(&Action::Text(said.into())).expect("typing");
        }
        model
            .act(&Action::Click("\u{F00C} Done".into()))
            .expect("Done");
        model
            .act(&Action::Click("\u{F053} Back".into()))
            .expect("Back to the menu");
    }
    assert_eq!(
        log.so_far(),
        [
            "passphrase correct horse battery staple".to_string(),
            "passphrase ".to_string()
        ]
    );
    assert_eq!(model.state, "menu.main");
}

/// Where the passphrase gives the key that is loaded the wallets stay, as they live under
/// the fingerprint of the key in the legacy (src/apps/wallets/manager.py:83-99).
#[test]
fn the_same_key_again_keeps_the_wallets() {
    let log = Log::default();
    let same = wallet(&log, Ok(true), one_input(), true);
    same.another_key.set(false);
    let (mut model, log) = model_at("input.passphrase", same);
    let kept = Var::List(vec!["Default".into(), "Legacy".into()]);
    model.vars.insert("wallets".to_string(), kept.clone());
    model
        .act(&Action::Text("correct horse battery staple".into()))
        .expect("typing");
    model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("Done");
    assert_eq!(
        log.so_far(),
        ["passphrase correct horse battery staple".to_string()]
    );
    assert_eq!(model.vars.get("wallets"), Some(&kept));
}

/// A request of the host shown over the passphrase screen does not lose what was typed: the
/// legacy loads the same screen again when a popup closes (`close_popup`,
/// src/gui/async_gui.py:62-65), and its text area keeps its text.
#[test]
fn a_request_over_the_passphrase_screen_keeps_what_was_typed() {
    let log = Log::default();
    let (mut model, log) = model_at(
        "input.passphrase",
        wallet(&log, Ok(true), one_input(), true),
    );
    model
        .act(&Action::Text("correct horse battery staple".into()))
        .expect("typing");
    assert_eq!(
        model.host_begin(REQUEST).expect("a screen").state,
        "wallet.confirm"
    );
    let back = model
        .act(&Action::Click("Confirm".into()))
        .expect("the request is answered");
    assert_eq!(back.state, "input.passphrase");
    model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("Done");
    // the passphrase typed is what the wallet is asked for. After it the model asks the card
    // for the wallets of the key that comes of it (`kept`): this wallet answers every key
    // with the same fingerprint, so the wallet the request added is loaded again
    assert_eq!(
        log.so_far()
            .into_iter()
            .filter(|call| call.starts_with("passphrase "))
            .collect::<Vec<_>>(),
        ["passphrase correct horse battery staple"]
    );
}

/// Back asks the wallet for no passphrase.
#[test]
fn back_on_the_passphrase_screen_asks_for_nothing() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    model
        .act(&Action::Click("Settings".into()))
        .expect("the settings");
    model
        .act(&Action::Click("Enter passphrase".into()))
        .expect("the screen");
    model
        .act(&Action::Text("correct horse battery staple".into()))
        .expect("typing");
    model
        .act(&Action::Click("\u{F053} Back".into()))
        .expect("Back");
    assert_eq!(log.so_far(), Vec::<String>::new());
    assert_eq!(model.state, "settings");
    assert_ne!(
        model.str_var("passphrase_set"),
        "true",
        "nothing is set as done"
    );
}

/// A request of the host shown over the passphrase screen does not lose what was typed, when
/// its screens lead to others before they close: the legacy keeps the screen under the popup
/// and loads it again at the end (`open_popup`, `close_popup`, src/gui/async_gui.py:54-65).
#[test]
fn a_request_over_the_passphrase_screen_that_shows_more_keeps_what_was_typed() {
    let log = Log::default();
    let (mut model, log) = model_at(
        "input.passphrase",
        wallet(&log, Ok(false), one_input(), true),
    );
    model
        .act(&Action::Text("correct horse battery staple".into()))
        .expect("typing");
    assert_eq!(
        model.host_begin(REQUEST).expect("a screen").state,
        "prompt.wallet_nokey"
    );
    assert_eq!(
        model
            .act(&Action::Click("Confirm".into()))
            .expect("all the same")
            .state,
        "wallet.confirm"
    );
    let back = model
        .act(&Action::Click("Confirm".into()))
        .expect("the request is answered");
    assert_eq!(back.state, "input.passphrase");
    model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("Done");
    // as above: the passphrase typed, and then the card asked for the wallets of the key
    assert_eq!(
        log.so_far()
            .into_iter()
            .filter(|call| call.starts_with("passphrase "))
            .collect::<Vec<_>>(),
        ["passphrase correct horse battery staple"]
    );
}

/// What is typed on a screen walked to from over the passphrase screen takes nothing from
/// what was typed there: each screen of the legacy is one of its own and keeps its own text
/// area (`InputScreen`, src/gui/screens/input.py:109-135).
#[test]
fn a_screen_walked_to_from_over_the_passphrase_screen_takes_nothing_from_it() {
    let log = Log::default();
    let mut fake = wallet(&log, Ok(true), one_input(), true);
    fake.address_request = Ok(Some(default_address(
        2,
        1,
        "bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw",
    )));
    let (mut model, log) = model_at("input.passphrase", fake);
    model
        .act(&Action::Text("correct horse battery staple".into()))
        .expect("typing");
    assert_eq!(
        model
            .host_begin("showaddr wpkh m/84h/1h/0h/0/0")
            .expect("an address")
            .state,
        "wallet.address"
    );
    assert_eq!(
        model
            .act(&Action::Click("\u{F013} Settings".into()))
            .expect("the settings of the wallet")
            .state,
        "wallet.menu"
    );
    assert_eq!(
        model
            .act(&Action::Click("\u{F040} Change the name".into()))
            .expect("the rename")
            .state,
        "wallet.rename"
    );
    model
        .act(&Action::Text("Renamed".into()))
        .expect("typing a name");
    // Done on the name leaves the wallet as its Close does, onto the screen the request came
    // over: the name screen pushes no wallets list (#132)
    assert_eq!(
        model
            .act(&Action::Click("\u{F00C} Done".into()))
            .expect("Done")
            .state,
        "input.passphrase"
    );
    model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("Done");
    assert_eq!(
        log.so_far().pop(),
        Some("passphrase correct horse battery staple".to_string())
    );
}

/// A wallet that refuses, as one that the user locked does, refuses the tap: the screen
/// stays and nothing is set as done.
#[test]
fn a_passphrase_the_wallet_refuses_is_refused() {
    let log = Log::default();
    let locked = wallet(&log, Ok(true), one_input(), true);
    locked.locked.set(true);
    let (mut model, _) = model_at("input.passphrase", locked);
    let wallets = model.vars.get("wallets").cloned();
    model
        .act(&Action::Text("correct horse battery staple".into()))
        .expect("typing");
    assert_eq!(
        model.act(&Action::Click("\u{F00C} Done".into())),
        Err("error: Device is locked".to_string())
    );
    assert_eq!(model.state, "input.passphrase", "the screen stays");
    assert_ne!(model.str_var("passphrase_set"), "true");
    assert_eq!(model.vars.get("wallets"), wallets.as_ref());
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
        Err("error: Invalid mnemonic".to_string())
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
    // the wallet said the words make a key before the screen; nothing is loaded before the user confirmed
    assert_eq!(log.so_far(), [format!("valid {WORDS}")]);
    let back = model.act(&Action::Click("Confirm".into())).expect("loaded");
    assert_eq!(back.state, "menu.main");
    assert_eq!(
        log.so_far(),
        [
            format!("valid {WORDS}"),
            format!("load {WORDS}"),
            "cancel".to_string()
        ],
        "the request is closed with it"
    );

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

/// The wipe ends the lock, as it ends everything the wallet holds: after it the host is
/// answered again, once a PIN is set. The device starts over with the wipe, and the legacy
/// reboots there (`wipe`, src/specter.py:624-627, that ends in a hard reset): its hosts are
/// off from the start of the device (`Host.enabled`, src/hosts/core.py:44) until the PIN is
/// set or entered (`unlock`, src/keystore/ram.py:289-299) and a menu enables them again
/// (src/specter.py:243-247). Until then the host gets the line of a locked device.
#[test]
fn the_wipe_ends_the_lock() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    model
        .act(&Action::Click("Lock device".into()))
        .expect("locked");
    assert!(model.host_begin("setlabel Bar").is_none());
    assert_eq!(
        model.host_result.as_deref(),
        Some("error: Device is locked")
    );
    model.state = "prompt.wipe".into();
    model
        .vars
        .insert("mnemonic_loaded".to_string(), Var::Bool(true));
    model.act(&Action::Click("Confirm".into())).expect("wiped");
    assert_eq!(log.so_far(), ["lock", "unload"]);
    // the wallet is asked nothing anymore, and the device is closed as at its first start
    assert!(model.host_begin("setlabel Bar").is_none());
    assert_eq!(
        model.host_result.as_deref(),
        Some("error: Device is locked")
    );
    assert_eq!(log.so_far(), ["lock", "unload"]);
    for pin in ["1111", "1111"] {
        model.act(&Action::Pin(pin.into())).expect("a PIN is set");
    }
    let screen = model.host_begin("setlabel Bar").expect("the screen");
    assert_eq!(screen.state, "prompt.setlabel");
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
            // the card keeps the wallet, in the folder of the key: the wallet is asked for
            // the fingerprint of it (`kept`)
            "answer fingerprint  regtest".to_string(),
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
        !log.so_far().iter().any(|c| c.starts_with("sign")),
        "nothing signed before the user: {:?}",
        log.so_far()
    );

    model.act(&Action::Click("Confirm".into())).expect("signed");
    assert_eq!(model.state, "alert.tx_signed");
    assert_eq!(model.host_result.as_deref(), Some("signed psbt"));
    assert_eq!(
        log.so_far(),
        [
            format!("review {PSBT} regtest"),
            "sign Provided".to_string()
        ]
    );
}

/// The same past the prompts of the flow, and over USB, where the alert is not shown.
#[test]
fn a_signature_that_fails_ends_the_request_every_way() {
    const REFUSED: &str = "error: We didn't add any signatures!";
    let read = Ok(Review {
        inputs: 1,
        unknown_wallet: true,
        ..Review::default()
    });
    let log = Log::default();
    let (mut model, log) = model_at(
        "menu.main",
        Fake {
            signature: Err(REFUSED.to_string()),
            ..wallet(&log, Ok(true), read.clone(), true)
        },
    );
    assert_eq!(
        model
            .host_begin(&format!("sign {PSBT}"))
            .expect("a screen")
            .state,
        "prompt.unknown_wallet"
    );
    model
        .act(&Action::Click("Confirm".into()))
        .expect("the prompt");
    assert_eq!(model.state, "tx.confirm");
    assert!(model.host_result.is_none());
    let last = model
        .act(&Action::Click("Confirm".into()))
        .expect("the signature");
    assert_eq!((last.state.as_str(), last.popup), ("menu.main", false));
    assert_eq!(model.host_result.as_deref(), Some(REFUSED));
    assert!(!model.in_host_request());
    assert_eq!(log.so_far().last().map(String::as_str), Some("cancel"));

    let log = Log::default();
    let (mut model, _) = model_at(
        "menu.main",
        Fake {
            signature: Err(REFUSED.to_string()),
            ..wallet(&log, Ok(true), read, true)
        },
    );
    model
        .host(&format!("sign {PSBT}"), Some("Confirm"))
        .expect("the request ends");
    assert_eq!(model.host_result.as_deref(), Some(REFUSED));
    // the screen returned is the first one the user has to answer; the request is over
    assert_eq!(model.host_result.as_deref(), Some(REFUSED));
    assert_eq!(model.state, "menu.main");
    assert!(!model.in_host_request());
}

/// A quote or a backslash in the name of a wallet is escaped in what `listwallets`
/// answers, as JSON quotes it.
#[test]
fn wallet_names_are_quoted_as_json_quotes_them() {
    let log = Log::default();
    let (mut model, _) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    model.vars.insert(
        "wallets".to_string(),
        Var::List(vec![
            "Default".into(),
            "My \"Wallet\"".into(),
            "Back\\slash".into(),
            "\u{c9}coin".into(),
            "Tab\there".into(),
        ]),
    );
    assert!(model.host_begin("listwallets").is_none());
    assert_eq!(
        model.host_result.as_deref(),
        Some("[\"Default\", \"My \\\"Wallet\\\"\", \"Back\\\\slash\", \"\\u00c9coin\", \"Tab\\there\"]")
    );
}

/// "Only sign ALL" goes past the warning while an input still has the default type:
/// the flag of the review is what the row asks for. The choice is the wallet's at the
/// signature.
#[test]
fn only_sign_all_is_there_while_an_input_keeps_the_default_type() {
    let read = Review {
        inputs: 2,
        custom_sighash: true,
        only_custom_sighash: false,
        ..Review::default()
    };
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), Ok(read), true));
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
    model.act(&Action::Click("Confirm".into())).expect("signed");
    assert_eq!(
        log.so_far(),
        [
            format!("review {PSBT} regtest"),
            "sign DefaultOnly".to_string()
        ]
    );
}

/// The choice of the prompt about sighash flags does not outlive its request: the next
/// one is asked for again, and signed with what its user chose.
#[test]
fn the_sighash_choice_is_forgotten_with_its_request() {
    let custom = Review {
        inputs: 2,
        custom_sighash: true,
        only_custom_sighash: false,
        ..Review::default()
    };
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), Ok(custom), true));
    model.host_begin(&format!("sign {PSBT}")).expect("a screen");
    model
        .act(&Action::Click("Only sign ALL".into()))
        .expect("only ALL");
    assert_eq!(model.str_var("sighash"), "ALL");
    model.act(&Action::Click("Confirm".into())).expect("signed");
    model.act(&Action::Click("Close".into())).expect("closed");
    assert_eq!(model.str_var("sighash"), "");
    assert!(log.so_far().contains(&"sign DefaultOnly".to_string()));

    model.host_begin(&format!("sign {PSBT}")).expect("a screen");
    assert_eq!(model.state, "prompt.sighash", "asked again");
    model
        .act(&Action::Click("Proceed anyway".into()))
        .expect("anyway");
    model.act(&Action::Click("Confirm".into())).expect("signed");
    assert_eq!(
        log.so_far()
            .iter()
            .filter(|c| c.starts_with("sign "))
            .count(),
        2
    );
    assert!(log.so_far().contains(&"sign Provided".to_string()));
}

/// `slip77` opens the prompt the command table names; what the wallet answers is the
/// answer of the host, a refusal when it gives none. A device without a key refuses
/// before any screen, as the legacy does.
#[test]
fn the_blinding_key_is_asked_for_on_its_prompt() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    let first = model.host_begin("slip77").expect("a screen");
    assert_eq!(first.state, "prompt.slip77");
    // asked whether there is a key: nothing is answered before the user
    assert_eq!(log.so_far(), ["slip77".to_string()]);
    assert!(model.host_result.is_none());
    model
        .act(&Action::Click("Confirm".into()))
        .expect("confirmed");
    assert_eq!(model.host_result.as_deref(), Some("a wif"));
    assert_eq!(
        log.so_far(),
        ["slip77", "slip77", "cancel"].map(String::from)
    );

    model.host_begin("slip77").expect("a screen");
    model
        .act(&Action::Click("Cancel".into()))
        .expect("cancelled");
    assert_eq!(model.host_result.as_deref(), Some("error: User cancelled"));
    // a Cancel answers no key: of the three calls, two ask whether there is a key
    assert_eq!(
        log.so_far()
            .iter()
            .filter(|c| c.as_str() == "slip77")
            .count(),
        3
    );

    let log = Log::default();
    let mut fake = wallet(&log, Ok(true), one_input(), true);
    fake.refuses_slip77 = true;
    let (mut model, log) = model_at("menu.main", fake);
    assert!(model.host_begin("slip77").is_none());
    assert_eq!(model.state, "menu.main");
    assert!(!model.in_host_request());
    assert_eq!(
        model.host_result.as_deref(),
        Some("error: Device is locked")
    );
    assert_eq!(log.so_far(), ["slip77".to_string()]);
}

/// The prompt of a message signature shows what the wallet read of the request, the path
/// of the title and the message; a request the wallet cannot read opens no screen.
#[test]
fn the_prompt_of_a_message_signature_shows_the_message() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    let first = model
        .host_begin("signmessage 73c5da0a/0/1 ascii:hello")
        .expect("a screen");
    assert_eq!(first.state, "prompt.signmessage");
    assert_eq!(first.title, "Sign message with private key at m/0/1?");
    // the text of the legacy and nothing else: the state shows what the wallet gives
    assert_eq!(
        first.message,
        "Message:\n\n__________________________________\nhello\n__________________________________"
    );
    assert_eq!(model.str_var("path"), "m/0/1");
    // the wallet gives the text whole, between two rules, as the legacy shows it
    assert_eq!(
        model.str_var("message"),
        "Message:\n\n__________________________________\nhello\n__________________________________"
    );
    assert_eq!(
        log.so_far().last().map(String::as_str),
        Some("show 73c5da0a/0/1 ascii:hello regtest")
    );

    let log = Log::default();
    let mut fake = wallet(&log, Ok(true), one_input(), true);
    fake.refuses_message = true;
    let (mut model, log) = model_at("menu.main", fake);
    assert!(model
        .host_begin("signmessage 73c5da0a/0/1 ascii:hello")
        .is_none());
    assert_eq!(model.state, "menu.main");
    assert!(!model.in_host_request());
    assert_eq!(
        model.host_result.as_deref(),
        Some("error: Not my fingerprint")
    );
    assert_eq!(
        log.so_far(),
        ["show 73c5da0a/0/1 ascii:hello regtest".to_string()]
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
    const REFUSED: &str = "error: taproot-denied: taproot is not this wallet's";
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

/// What the wallet refuses to sign when asked is not signed: its refusal is the answer,
/// and the screen that says the transaction is signed does not stay up. The request ends
/// as one the user backed out of: nothing of it is left for a later tap.
#[test]
fn what_the_wallet_refuses_to_sign_is_not_signed() {
    const REFUSED: &str = "error: key-mismatch: the key is not the one the input names";
    let log = Log::default();
    let (mut model, log) = model_at(
        "menu.main",
        Fake {
            signature: Err(REFUSED.to_string()),
            ..wallet(&log, Ok(true), one_input(), true)
        },
    );
    let first = model.host_begin(&format!("sign {PSBT}")).expect("a screen");
    assert_eq!(first.state, "tx.confirm");
    assert!(model.host_result.is_none());
    let last = model
        .act(&Action::Click("Confirm".into()))
        .expect("the end of the screens");
    assert_eq!(last.state, "menu.main");
    assert!(!last.popup);
    assert_eq!(model.host_result.as_deref(), Some(REFUSED));
    assert!(!model.in_host_request());
    assert_eq!(
        log.so_far(),
        [
            format!("review {PSBT} regtest"),
            "sign Provided".to_string(),
            "cancel".to_string()
        ]
    );
}

/// The confirmation screen shows what the wallet read: the amounts in the title, the
/// first page of the transaction as rows, and every row of it (not only those a screen
/// holds). The switch of the details (`toggle`) shows the second page in its place, and
/// the next tap the first again.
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
    let pages = |model: &Model| {
        snapshot_widgets(&model.spec, model, &snap)
            .pages
            .into_iter()
            .map(|page| {
                page.rows
                    .into_iter()
                    .map(|row| row.text)
                    .collect::<Vec<_>>()
            })
            .collect::<Vec<_>>()
    };
    let shown = pages(&model);
    assert_eq!(
        shown,
        [vec![
            "bcrt1q somewhere".to_string(),
            "Fee: 1000 satoshi (1.00%)".to_string()
        ]],
        "the details are down"
    );
    // the switch of the details shows the second page, and again the first
    assert_eq!(
        model
            .act(&Action::Click("toggle".into()))
            .expect("toggled")
            .state,
        "tx.confirm"
    );
    assert_eq!(pages(&model), [vec!["2 INPUTS".to_string()]]);
    assert_eq!(model.vars.get("details"), Some(&Var::Bool(true)));
    assert!(model.in_host_request(), "the request is still open");
    model
        .act(&Action::Click("toggle".into()))
        .expect("toggled back");
    assert_eq!(
        pages(&model),
        [vec![
            "bcrt1q somewhere".to_string(),
            "Fee: 1000 satoshi (1.00%)".to_string()
        ]]
    );
}

/// A page longer than its box gives every row to the renderer and a window of them to the
/// screen; the window moves by the rows of the page and stops at its last row. What the
/// model lays out is what the box holds, and what stands below is reached by scrolling.
#[test]
fn a_long_page_is_scrolled_by_rows_and_never_loses_a_line() {
    let lines: Vec<String> = (0..60).map(|i| format!("line {i}")).collect();
    let read = Review {
        inputs: 1,
        summary: "0.00100000 tBTC\nfrom \"Default\"".into(),
        page: lines.clone(),
        page2: lines.clone(),
        ..Review::default()
    };
    let log = Log::default();
    let (mut model, _) = model_at("menu.main", wallet(&log, Ok(true), Ok(read), true));
    model
        .host_begin(&format!("sign {PSBT}"))
        .expect("the confirmation");
    let page = |model: &Model| {
        snapshot_widgets(&model.spec, model, &model.snapshot())
            .pages
            .remove(0)
    };
    let texts = |page: &PageVm| {
        page.visible()
            .iter()
            .map(|row| row.text.clone())
            .collect::<Vec<_>>()
    };
    let first = page(&model);
    assert_eq!(first.rows.len(), 60, "every line is a row of the page");
    assert!(first.shown < 60, "the box holds {} rows", first.shown);
    assert_eq!(first.first, 0);
    assert_eq!(texts(&first)[0], "line 0");
    // a screen with three lines of title: the page ends where the template puts it
    assert_eq!(first.y + first.h, 114 + 576);
    assert!(first.y > 114, "the page stands under the title that grew");

    // the last screenful: the last line is on it, and nothing moves it further
    while model.scroll(first.shown as i64) {}
    let last = page(&model);
    assert_eq!(last.first, 60 - last.shown);
    assert_eq!(texts(&last).last().map(String::as_str), Some("line 59"));
    assert!(!model.scroll(1), "at the end of the page");

    // the page of the details has a position of its own
    model.act(&Action::Click("toggle".into())).expect("toggled");
    assert_eq!(page(&model).first, 0, "the other page starts at its top");
    assert!(model.scroll(3));
    assert_eq!(page(&model).first, 3);
    // a screen with no page does not scroll
    model
        .act(&Action::Click("Cancel".into()))
        .expect("cancelled");
    assert!(!model.scroll(3), "{}", model.state);
}

/// The recorded answers read nothing, so the title of the confirmation is the one of the
/// spec, its placeholder included: what the stories of the spec and of the generated tier
/// expect of a device that replays the recorded answers. The firmware shows there what it
/// read, an amount and the wallet it came from, as the wallet behind the device does.
#[test]
fn the_confirmation_of_the_recorded_answers_keeps_the_title_of_the_spec() {
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    let mut model = Model::new(Spec::load(), "menu.main", vars);
    let snap = model
        .host_begin(&format!("sign {PSBT}"))
        .expect("the confirmation");
    assert_eq!(snap.state, "tx.confirm");
    assert_eq!(snap.title, "Inputs:\n{{inputs summary}}");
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

/// A request whose screens give no answer of their own ends the way the user left it, as
/// the simulator ends it: confirmed is a success, backed out is the user's cancel. Either
/// way the request is closed whole, and the wallet hears of it. The legacy firmware closes
/// its popup the same way; its USB host answers a confirmed import "error: User cancelled"
/// all the same, the key loaded: the answer here is the one of the command table of the spec.
#[test]
fn a_request_with_no_answer_of_its_own_ends_the_way_the_user_left_it() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    let depth = model.stack.len();
    model.host_begin(WORDS).expect("the screen");
    assert!(model.in_host_request());
    let back = model.act(&Action::Click("Cancel".into())).expect("left");
    assert_eq!(
        (back.state.as_str(), model.stack.len()),
        ("menu.main", depth),
        "no screen left on the stack"
    );
    assert_eq!(model.host_result.as_deref(), Some("error: User cancelled"));
    assert!(!model.in_host_request());
    assert_eq!(
        log.so_far(),
        [format!("valid {WORDS}"), "cancel".to_string()],
        "nothing was loaded"
    );
    assert_eq!(
        model.str_var("import words"),
        "",
        "the words the host sent are not kept"
    );
    assert!(!back.popup, "the screen the request ended on is no popup");

    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    let depth = model.stack.len();
    model.host_begin(WORDS).expect("the screen");
    let back = model.act(&Action::Click("Confirm".into())).expect("loaded");
    // the row of the import screen goes to the menu, not through `$pop`: the request is
    // closed all the same, and the screen the popup opened over stays on the stack
    assert_eq!(
        (back.state.as_str(), model.stack.len()),
        ("menu.main", depth + 1)
    );
    assert!(!model.in_host_request(), "the request is over");
    assert_eq!(model.host_result.as_deref(), Some("success"));
    assert!(!back.popup, "the menu is no popup");
    assert_eq!(
        model.str_var("import words"),
        "",
        "the wallet has the words, not the model"
    );
    assert_eq!(
        log.so_far(),
        [
            format!("valid {WORDS}"),
            format!("load {WORDS}"),
            "cancel".to_string()
        ]
    );
}

/// Every way a key comes to the device reaches the wallet by its source: made on the
/// device, typed or sent as words, or kept for the device on a card or a file.
#[test]
fn a_key_reaches_the_wallet_by_where_it_comes_from() {
    // made on the device: the wallet is asked when the screen opens, and its Done makes
    // the words it showed the key
    let log = Log::default();
    let (mut model, log) = model_at(
        "menu.init",
        Fake {
            made: WORDS.into(),
            ..wallet(&log, Ok(true), one_input(), true)
        },
    );
    let made = model
        .act(&Action::Click("Generate new key".into()))
        .expect("the screen");
    assert_eq!(made.state, "mnemonic.new");
    assert_eq!(
        model.str_var("new key words"),
        WORDS,
        "the screen shows the words the wallet made"
    );
    assert_eq!(log.so_far(), ["generate 12".to_string()]);
    let done = model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("made");
    assert_eq!(done.state, "menu.main");
    assert_eq!(
        log.so_far(),
        ["generate 12".to_string(), format!("load {WORDS}")]
    );
    assert_eq!(
        model.str_var("new key words"),
        "",
        "the words are the wallet's once the key is made: the model keeps none"
    );

    // where the wallet names no words the screen shows the recorded phrase, which is then the key
    let log = Log::default();
    let (mut model, log) = model_at("menu.init", wallet(&log, Ok(true), one_input(), true));
    model
        .act(&Action::Click("Generate new key".into()))
        .expect("the screen");
    assert_eq!(model.str_var("new key words"), RECORDED);
    model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("made");
    assert_eq!(
        log.so_far(),
        ["generate 12".to_string(), format!("load {RECORDED}")]
    );

    // kept for the device, on a card or in a file
    let log = Log::default();
    let (mut model, log) = model_at(
        "alert.card_key_loaded",
        wallet(&log, Ok(true), one_input(), true),
    );
    model.act(&Action::Click("OK".into())).expect("loaded");
    assert_eq!(log.so_far(), ["kept card".to_string()]);

    let log = Log::default();
    let (mut model, log) = model_at(
        "alert.key_loaded_storage",
        wallet(&log, Ok(true), one_input(), true),
    );
    model.act(&Action::Click("OK".into())).expect("loaded");
    assert_eq!(log.so_far(), ["kept storage".to_string()]);

    // a wipe takes the phrase with the key
    let log = Log::default();
    let (mut model, _) = model_at("prompt.wipe", wallet(&log, Ok(true), one_input(), true));
    model
        .vars
        .insert("new key words".to_string(), Var::Str(WORDS.into()));
    model.act(&Action::Click("Confirm".into())).expect("wiped");
    assert_eq!(
        model.str_var("new key words"),
        "",
        "no phrase is left to show"
    );
}

/// The words of a new key are asked for with the count the screen shows, asked again
/// when the user changes the count, and what was shown is what becomes the key.
#[test]
fn a_new_key_is_asked_for_with_the_count_of_words_the_screen_shows() {
    let made: String = "zoo ".repeat(23) + "vote";
    let made = made.as_str();
    let log = Log::default();
    let (mut model, log) = model_at(
        "menu.init",
        Fake {
            made: made.into(),
            ..wallet(&log, Ok(true), one_input(), true)
        },
    );
    model
        .act(&Action::Click("Generate new key".into()))
        .expect("the screen");
    assert_eq!(model.words_shown("mnemonic.new").len(), 12);
    assert_eq!(log.so_far(), ["generate 12".to_string()]);
    model
        .act(&Action::Click("toggle".into()))
        .expect("24 words asked for");
    assert_eq!(model.words_shown("mnemonic.new").len(), 24);
    assert_eq!(
        log.so_far(),
        ["generate 12".to_string(), "generate 24".to_string()]
    );
    model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("made");
    assert_eq!(log.so_far()[2..], [format!("load {made}")]);
    assert_eq!(
        model.str_var("new key words"),
        "",
        "the words are the wallet's now"
    );

    // a wallet with fewer words than were asked for: the words it has are the key, not
    // a longer phrase nobody saw
    let log = Log::default();
    let (mut model, log) = model_at(
        "menu.init",
        Fake {
            made: WORDS.into(),
            ..wallet(&log, Ok(true), one_input(), true)
        },
    );
    model
        .act(&Action::Click("Generate new key".into()))
        .expect("the screen");
    model
        .act(&Action::Click("toggle".into()))
        .expect("24 words asked for");
    assert_eq!(model.words_shown("mnemonic.new").len(), 12);
    model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("made");
    assert_eq!(log.so_far()[2..], [format!("load {WORDS}")]);
}

/// The table of an import shows the words the host sent, as they were sent, and the
/// export of a key the words the wallet holds for the device.
#[test]
fn a_mnemonic_table_shows_the_words_of_its_own_screen() {
    let log = Log::default();
    let (mut model, _) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    model.host_begin(WORDS).expect("the screen");
    assert_eq!(model.phrase_for("mnemonic.imported"), WORDS);
    assert_eq!(
        model.phrase_for("mnemonic.export"),
        RECORDED,
        "no key of the device yet"
    );
    assert!(
        model.host_begin("fingerprint").is_none(),
        "over: the first request ends without a screen"
    );
    assert_eq!(
        model.phrase_for("mnemonic.imported"),
        RECORDED,
        "the words of the import are gone with it"
    );

    // the export of the key shows the words the wallet holds for the device, as many as
    // there are, wherever the model is: it is the wallet that is asked, each time
    let made: String = "zoo ".repeat(23) + "vote";
    let log = Log::default();
    let (model, _) = model_at(
        "menu.main",
        Fake {
            made: made.clone(),
            ..wallet(&log, Ok(true), one_input(), true)
        },
    );
    assert_eq!(model.words_shown("mnemonic.export").len(), 24);
    let log = Log::default();
    let (model, _) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    assert_eq!(
        model.phrase_for("mnemonic.export"),
        RECORDED,
        "a wallet that names no words: the recorded phrase"
    );
    let log = Log::default();
    let (model, _) = model_at(
        "menu.main",
        Fake {
            refuses_phrase: true,
            ..wallet(&log, Ok(true), one_input(), true)
        },
    );
    assert_eq!(
        model.words_shown("mnemonic.export"),
        Vec::<String>::new(),
        "a wallet that refuses the export: no words, never another key's"
    );
}

/// An import loads what its screen showed: the words the host sent, all of them, and
/// not words typed on the device under the popup. A load the wallet refuses leaves them
/// on the screen, which still can be turned down.
#[test]
fn an_import_loads_what_its_screen_showed() {
    // words typed on the recover screen, under a popup of the host
    let log = Log::default();
    let (mut model, log) = model_at(
        "mnemonic.recover",
        wallet(&log, Ok(true), one_input(), true),
    );
    model.vars.insert(
        "recover_text".to_string(),
        Var::Str("typed on the device".into()),
    );
    model.host_begin(WORDS).expect("the screen");
    model.act(&Action::Click("Confirm".into())).expect("loaded");
    assert_eq!(
        log.so_far(),
        [
            format!("valid {WORDS}"),
            format!("load {WORDS}"),
            "cancel".to_string()
        ],
        "what the import screen showed"
    );

    // a phrase of 24 words is shown whole, and loaded whole
    let made: String = "zoo ".repeat(23) + "vote";
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    model
        .host_begin(&format!("import_mnemonic {made}"))
        .expect("the screen");
    assert_eq!(model.words_shown("mnemonic.imported").len(), 24);
    model.act(&Action::Click("Confirm".into())).expect("loaded");
    assert_eq!(
        log.so_far()[..2],
        [format!("valid {made}"), format!("load {made}")]
    );

    // a load the wallet refuses: the screen stays, and the words with it
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), false));
    model.host_begin(WORDS).expect("the screen");
    assert!(
        model.act(&Action::Click("Confirm".into())).is_err(),
        "refused"
    );
    assert_eq!(model.state, "mnemonic.imported");
    assert!(model.host_result.is_none(), "a refusal is no answer");
    assert!(model.in_host_request(), "and no end of the request");
    assert_eq!(
        model.phrase_for("mnemonic.imported"),
        WORDS,
        "the words the user is asked about are still shown"
    );
    model.act(&Action::Click("Cancel".into())).expect("left");
    assert_eq!(model.str_var("import words"), "");
    assert_eq!(
        log.so_far(),
        [
            format!("valid {WORDS}"),
            format!("load {WORDS}"),
            "cancel".to_string()
        ]
    );
}

/// A return to the screen of a new key (a popup of the host over it, closed) makes no
/// new key: the words the user may have written down stay. They go with the screen.
#[test]
fn a_return_to_the_screen_of_a_new_key_makes_no_new_key() {
    let log = Log::default();
    let (mut model, log) = model_at(
        "menu.init",
        Fake {
            made: WORDS.into(),
            ..wallet(&log, Ok(true), one_input(), true)
        },
    );
    model
        .act(&Action::Click("Generate new key".into()))
        .expect("the screen");
    model.host_begin("setlabel Bar").expect("the screen");
    assert_eq!(
        model.str_var("new key words"),
        WORDS,
        "kept under the popup"
    );
    model.act(&Action::Click("Cancel".into())).expect("closed");
    assert_eq!(model.state, "mnemonic.new");
    assert_eq!(
        log.so_far(),
        ["generate 12".to_string(), "cancel".to_string()]
    );
    assert_eq!(model.words_shown("mnemonic.new").len(), 12);
    model
        .act(&Action::Click("\u{F053} Back".into()))
        .expect("back");
    assert_eq!(model.str_var("new key words"), "", "gone with the screen");
}

/// The export of the key shows the words the wallet holds for the device however it is
/// reached: after a wrong PIN, from the SD card screens and the QR screens, each under a
/// popup of the host. On the PIN pad of the way no popup of the host opens: the key is
/// locked there until the PIN, as the keystore of the legacy locks itself before it asks
/// (`show_mnemonic`), and a request of the host is refused meanwhile. The words are never
/// the model's on the way.
#[test]
fn the_export_shows_the_words_of_the_wallet_however_it_is_reached() {
    let made: String = "zoo ".repeat(23) + "vote";
    let shown = |model: &Model| model.words_shown("mnemonic.export").join(" ");
    let start = |log: &Log| {
        let (mut model, _) = model_at(
            "prompt.mnemonic_warning",
            Fake {
                made: made.clone(),
                ..wallet(log, Ok(true), one_input(), true)
            },
        );
        model.stack.push("settings".into());
        model
            .vars
            .insert("pin".to_string(), Var::Str("123456".into()));
        model.vars.insert("attempts_left".to_string(), Var::Int(3));
        model
            .act(&Action::Click("Confirm".into()))
            .expect("on the way");
        model
    };

    let log = Log::default();
    let mut model = start(&log);
    assert_eq!(
        log.so_far(),
        ["phrase".to_string(), "lock".to_string()],
        "asked once, where the way begins, and locked for the PIN"
    );
    assert_eq!(model.state, "pin.enter");
    assert!(
        model
            .vars
            .values()
            .all(|v| !matches!(v, Var::Str(s) if s == &made)),
        "the words are not the model's on the way"
    );
    // a wrong PIN, the PIN
    model.act(&Action::Pin("000000".into())).expect("wrong");
    assert_eq!(model.state, "alert.pin_error");
    model
        .act(&Action::Click("OK".into()))
        .expect("back to the pad");
    model.act(&Action::Pin("123456".into())).expect("the PIN");
    assert_eq!(
        (model.state.as_str(), shown(&model).as_str()),
        ("mnemonic.export", made.as_str())
    );
    // the SD card: its warning under a popup, and the alert of what was saved
    model
        .act(&Action::Click("Save to SD card (plaintext)".into()))
        .expect("the warning");
    model.host_begin("setlabel Bar").expect("the screen");
    model.act(&Action::Click("Cancel".into())).expect("closed");
    assert_eq!(model.state, "prompt.mnemonic_sd_warning");
    model.act(&Action::Click("Confirm".into())).expect("saved");
    assert_eq!(model.state, "alert.mnemonic_saved");
    model
        .act(&Action::Click("\u{F053} Back".into()))
        .expect("back to the export");
    assert_eq!(model.state, "mnemonic.export");
    assert_eq!(shown(&model), made);
    // the QR code: its format under a popup, and the code itself
    model
        .act(&Action::Click("Show as QR code".into()))
        .expect("the formats");
    model.host_begin("setlabel Bar").expect("the screen");
    model.act(&Action::Click("Cancel".into())).expect("closed");
    assert_eq!(model.state, "menu.mnemonic_qr_format");
    model
        .act(&Action::Click("SeedQR (digits)".into()))
        .expect("the code");
    assert_eq!(model.state, "qr.mnemonic");
    model
        .act(&Action::Click("Close".into()))
        .expect("back to the export");
    assert_eq!(
        (model.state.as_str(), shown(&model).as_str()),
        ("mnemonic.export", made.as_str())
    );
    // OK leaves the export for the settings: the alert of the save pushed nothing, so the one
    // entry under the export is the one OK takes (#177)
    model.act(&Action::Click("OK".into())).expect("left");
    assert_eq!(model.state, "settings", "one OK leaves the export");

    // the legacy keeps its host on over that pad and serves what needs no key: the port
    // refuses every request until the PIN
    let log = Log::default();
    let mut model = start(&log);
    let depth = model.stack.len();
    for request in [WORDS.to_string(), "setlabel Bar".to_string()] {
        assert!(model.host_begin(&request).is_none(), "{request}");
        assert_eq!(
            model.host_result.as_deref(),
            Some("error: Device is locked")
        );
    }
    assert!(!model.in_host_request());
    assert_eq!(model.stack.len(), depth, "nothing opened over the PIN pad");
    assert_eq!(model.state, "pin.enter");
    model.act(&Action::Pin("123456".into())).expect("the PIN");
    assert_eq!(
        log.so_far(),
        [
            "phrase".to_string(),
            "lock".to_string(),
            "unlock".to_string()
        ]
    );
    assert_eq!(
        (model.state.as_str(), shown(&model).as_str()),
        ("mnemonic.export", made.as_str())
    );
    model.host_begin("setlabel Bar").expect("the screen");
    model.act(&Action::Click("Cancel".into())).expect("closed");
    assert_eq!(model.state, "mnemonic.export");
}

/// A wallet that cannot give the phrase of the key refuses the way to the export where it
/// begins: no PIN is asked for on the way to a screen with nothing of the device's.
#[test]
fn a_wallet_without_the_phrase_refuses_the_way_to_the_export() {
    let log = Log::default();
    let (mut model, _) = model_at(
        "prompt.mnemonic_warning",
        Fake {
            refuses_phrase: true,
            ..wallet(&log, Ok(true), one_input(), true)
        },
    );
    let depth = model.stack.len();
    assert_eq!(
        model.act(&Action::Click("Confirm".into())),
        Err("error: Invalid mnemonic".to_string())
    );
    assert_eq!(model.state, "prompt.mnemonic_warning", "the screen stays");
    assert_eq!(model.stack.len(), depth, "nothing pushed for the way");
    assert_eq!(log.so_far(), ["phrase".to_string()]);
}

/// A wallet confirmed on the device, made from the device's own key, reaches the wallet
/// like one the host asked for, with nothing of an earlier request of the host in it.
#[test]
fn a_wallet_made_on_the_device_reaches_the_wallet_too() {
    let log = Log::default();
    let (mut model, log) = model_at("wallet.confirm", wallet(&log, Ok(true), one_input(), true));
    model
        .vars
        .insert("new_wallet_name".into(), Var::Str("Mine".into()));
    model.act(&Action::Click("Confirm".into())).expect("added");
    // not a request of the host: there is no request to close
    assert_eq!(
        log.so_far(),
        ["add Mine ".to_string()],
        "no descriptor: the device's own key"
    );

    // a request the table answered just before is not the wallet's descriptor
    let log = Log::default();
    let (mut model, log) = model_at("wallet.confirm", wallet(&log, Ok(true), one_input(), true));
    assert!(model.host_begin("xpub m/44h/1h/0h").is_none());
    model
        .vars
        .insert("new_wallet_name".into(), Var::Str("Mine".into()));
    model.act(&Action::Click("Confirm".into())).expect("added");
    let calls = log.so_far();
    assert_eq!(
        &calls[calls.len() - 1..],
        &["add Mine ".to_string()],
        "{calls:?}"
    );
}

/// A request that comes while one is open is not begun: the open one goes on, the screen
/// it was over is still under it, and the wallet is asked nothing. The user ends the open
/// one as ever, and the screen under it is back.
#[test]
fn a_request_over_an_open_one_is_refused_and_the_open_one_keeps_its_screen() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    let depth = model.stack.len();
    let first = model.host_begin("setlabel Bar").expect("the screen");
    assert!(first.popup);
    let (screen, under) = (model.state.clone(), model.stack.len());
    assert!(model.host_begin("fingerprint").is_none());
    assert_eq!(model.busy_answer(), Some(Model::BUSY));
    assert_eq!(
        (model.state.as_str(), model.stack.len()),
        (screen.as_str(), under)
    );
    assert!(model.in_host_request());
    assert!(model.snapshot().popup);
    assert_eq!(model.host_result, None, "nothing is answered for the first");
    assert!(
        log.so_far().is_empty(),
        "the wallet is asked nothing while the request waits: {:?}",
        log.so_far()
    );
    // the user ends the open one: the screen under it is back, and the wallet knows it
    model
        .act(&Action::Click("Cancel".into()))
        .expect("cancelled");
    assert_eq!(
        (model.state.as_str(), model.stack.len()),
        ("menu.main", depth)
    );
    assert!(!model.in_host_request());
    assert!(!model.snapshot().popup);
    assert_eq!(log.so_far(), ["cancel".to_string()]);
}

/// Once a sign request is over nothing is left that a later sign on the device could sign.
#[test]
fn a_sign_on_the_device_after_a_usb_sign_signs_nothing_of_it() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    model.host_begin(&format!("sign {PSBT}")).expect("a screen");
    model.act(&Action::Click("Confirm".into())).expect("signed");
    assert_eq!(model.host_result.as_deref(), Some("signed psbt"));
    // the user closes the alert: the request is over
    model.act(&Action::Click("Close".into())).expect("closed");
    assert!(!model.in_host_request());
    assert_eq!(
        model.host_result.as_deref(),
        Some("signed psbt"),
        "closed with what was signed"
    );
    // a sign of the device's own (a PSBT from the QR scanner) ends on the same alert, on
    // the same model: nothing of the request over is left to sign
    model.state = "tx.confirm".into();
    let later = model
        .act(&Action::Click("Confirm".into()))
        .expect("the alert");
    assert_eq!(later.state, "alert.tx_signed");
    assert!(
        model.host_result.is_none(),
        "no host is waiting for this one"
    );
    assert_eq!(
        log.so_far()
            .iter()
            .filter(|c| c.starts_with("sign"))
            .count(),
        1,
        "{:?}",
        log.so_far()
    );
}

/// What the wallet read for a request does not outlive the request: the lines of the
/// transaction screen and the flags of its warnings go with it.
#[test]
fn what_the_wallet_read_does_not_outlive_the_request() {
    let read = Review {
        unknown_wallet: true,
        page: vec!["Fee: 1000 satoshi".into()],
        ..one_input().unwrap()
    };
    let log = Log::default();
    let (mut model, _) = model_at("menu.main", wallet(&log, Ok(true), Ok(read), true));
    assert_eq!(
        model
            .host_begin(&format!("sign {PSBT}"))
            .expect("a screen")
            .state,
        "prompt.unknown_wallet"
    );
    assert_eq!(model.vars.get("num_inputs"), Some(&Var::Int(1)));
    model
        .act(&Action::Click("Cancel".into()))
        .expect("cancelled");
    assert!(!model.in_host_request(), "the request is over");
    for var in [
        "inputs summary",
        "num_inputs",
        "page lines",
        "page2 lines",
        "custom sighash list",
        "signed_inputs",
        "page scroll",
        "page2 scroll",
        "details",
    ] {
        assert!(
            !model.vars.contains_key(var),
            "{var}: {:?}",
            model.vars.get(var)
        );
    }
}

/// A wallet the host sends with no name in it is "Untitled", as `Wallet.parse` of the
/// device names it, and all of the payload is its descriptor (#470).
#[test]
fn a_wallet_the_host_sends_without_a_name_is_untitled() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    let first = model
        .host_begin(&format!("addwallet {DESCRIPTOR}"))
        .expect("a screen");
    assert_eq!(first.title, "Add wallet \"Untitled\"?");
    assert_eq!(log.so_far(), [format!("check Untitled {DESCRIPTOR}")]);
}

/// The name of a wallet the host sends stands before the last `&`, as on the device, so a
/// name may hold one; the blanks at its ends are not part of it, and an empty name is no
/// name: the two are the port's own (#470).
#[test]
fn a_name_may_hold_an_ampersand_and_an_empty_one_is_untitled() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    for (payload, name) in [
        (format!("Tom & Jerry&{DESCRIPTOR}"), "Tom & Jerry"),
        (format!("a&b&{DESCRIPTOR}"), "a&b"),
        (format!("  spaced  &{DESCRIPTOR}"), "spaced"),
        (format!("&{DESCRIPTOR}"), "Untitled"),
        (format!("   &{DESCRIPTOR}"), "Untitled"),
    ] {
        let first = model
            .host_begin(&format!("addwallet {payload}"))
            .expect("a screen");
        assert_eq!(first.title, format!("Add wallet \"{name}\"?"), "{payload}");
        // the log holds what was asked since the model was made: the check of this request is its last line
        assert_eq!(
            log.so_far().pop(),
            Some(format!("check {name} {DESCRIPTOR}")),
            "{payload}"
        );
        // one request at a time: this one is over before the next begins
        model
            .act(&Action::Click("Cancel".into()))
            .expect("not added");
        assert!(!model.in_host_request(), "{payload}");
    }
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

/// What the legacy simulator showed on the address screens of its probe of 2026-12-08.
fn default_address(index: u32, branch: u32, address: &str) -> ShownAddress {
    ShownAddress {
        wallet: "Default".into(),
        index,
        branch,
        address: address.into(),
        policy: "Native Segwit, single key".into(),
    }
}

/// The screen of an address lists the line of the policy among the labels of its screen
/// event, as the legacy's does (`add_label(wallet.policy)`, src/apps/wallets/screens.py:
/// 27): the line is what the wallet said of the wallet, so a story can expect it where
/// the wallet computes it. Where the wallet says the policy and no address (the recorded
/// answers), the line is said and the address shown before stays. Where it says nothing
/// of the place, the screen has no line of its own.
#[test]
fn the_address_screen_lists_the_line_of_the_policy() {
    let a0 = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";
    let mut fake = wallet(&Log::default(), Ok(true), one_input(), true);
    fake.address = Some(default_address(0, 0, a0));
    let (mut model, _) = model_at("wallet.address", fake);
    model
        .vars
        .insert("wallet.name".into(), Var::Str("Default".into()));
    model
        .act(&Action::Click("\u{F054}".into()))
        .expect("the next index");
    assert_eq!(model.str_var("address"), a0);
    // the policy, and the address in groups of six letters as the legacy writes it
    assert_eq!(
        model.trace.last().unwrap().labels,
        ["Native Segwit, single key", format_addr(a0, 6, 4).as_str()]
    );

    // the policy and no address: the line is said, the address shown before stays
    let mut fake = wallet(&Log::default(), Ok(true), one_input(), true);
    fake.address = Some(ShownAddress {
        address: String::new(),
        ..default_address(1, 0, a0)
    });
    let (mut model, _) = model_at("wallet.address", fake);
    model
        .vars
        .insert("wallet.name".into(), Var::Str("Default".into()));
    model
        .vars
        .insert("address".into(), Var::Str("of the tables".into()));
    model
        .act(&Action::Click("\u{F054}".into()))
        .expect("the next index");
    assert_eq!(model.str_var("address"), "of the tables");
    assert_eq!(
        model.trace.last().unwrap().labels,
        [
            "Native Segwit, single key",
            format_addr("of the tables", 6, 4).as_str()
        ]
    );

    // nothing known of the place: no line
    let (mut model, _) = model_at(
        "wallet.address",
        wallet(&Log::default(), Ok(true), one_input(), true),
    );
    model
        .vars
        .insert("wallet.name".into(), Var::Str("Default".into()));
    model
        .act(&Action::Click("\u{F054}".into()))
        .expect("the next index");
    assert!(model.trace.last().unwrap().labels.is_empty());
}

/// The address screen of the device shows what the wallet derives for the index it is
/// at, and asks again for the next one; where the wallet knows no address nothing is set.
#[test]
fn the_address_screen_shows_what_the_wallet_derives() {
    let a0 = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";
    let mut fake = wallet(&Log::default(), Ok(true), one_input(), true);
    fake.address = Some(default_address(0, 0, a0));
    let (mut model, log) = model_at("wallet.address", fake);
    model
        .vars
        .insert("wallet.name".into(), Var::Str("Default".into()));
    // nothing is known before the screen is entered or moved on
    assert_eq!(model.str_var("address"), "");
    model
        .act(&Action::Click("\u{F054}".into()))
        .expect("the next index");
    assert_eq!(model.str_var("address"), a0);
    assert_eq!(model.str_var("policy"), "Native Segwit, single key");
    model
        .act(&Action::Click("\u{F053}".into()))
        .expect("the index before");
    // the wallet was asked for the index the screen had moved to, both times
    assert_eq!(
        log.so_far(),
        [
            "wallet address Default 1 0 regtest",
            "wallet address Default 0 0 regtest"
        ]
    );
    // where the wallet knows no address (the recorded answers) nothing is set: the
    // screen keeps what its tables wrote
    let (mut model, _) = model_at(
        "wallet.address",
        wallet(&Log::default(), Ok(true), one_input(), true),
    );
    model
        .vars
        .insert("wallet.name".into(), Var::Str("Default".into()));
    model
        .vars
        .insert("address".into(), Var::Str("of the tables".into()));
    model
        .vars
        .insert("policy".into(), Var::Str("of the tables".into()));
    model
        .act(&Action::Click("\u{F054}".into()))
        .expect("the next index");
    assert_eq!(
        (
            model.str_var("address").as_str(),
            model.str_var("policy").as_str()
        ),
        ("of the tables", "of the tables")
    );

    // a place the wallet refuses leaves the screen no address: the one it showed before
    // is not shown under this place, and the place before shows it again
    let mut fake = wallet(&Log::default(), Ok(true), one_input(), true);
    fake.address = Some(default_address(0, 0, a0));
    fake.address_refused_at = Some(2);
    let (mut model, _) = model_at("wallet.address", fake);
    model
        .vars
        .insert("wallet.name".into(), Var::Str("Default".into()));
    model
        .act(&Action::Click("\u{F054}".into()))
        .expect("the next index");
    model
        .act(&Action::Click("\u{F054}".into()))
        .expect("the refused index");
    assert_eq!(
        (
            model.str_var("address").as_str(),
            model.str_var("policy").as_str()
        ),
        ("", "")
    );
    model
        .act(&Action::Click("\u{F053}".into()))
        .expect("the index before");
    assert_eq!(
        (
            model.str_var("address").as_str(),
            model.str_var("policy").as_str()
        ),
        (a0, "Native Segwit, single key")
    );
}

/// A request to show an address opens the screen of the wallet that owns it, with what
/// the wallet says, and answers the address however the screen closes; a verified one
/// answers success; one the wallet refuses opens nothing and answers its line.
#[test]
fn a_request_to_show_an_address_opens_the_screen_of_the_wallet() {
    let address = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";
    let mut fake = wallet(&Log::default(), Ok(true), one_input(), true);
    fake.address_request = Ok(Some(default_address(2, 1, address)));
    let (mut model, log) = model_at("menu.main", fake);
    let first = model
        .host_begin("showaddr wpkh m/84h/1h/0h/0/0")
        .expect("a screen");
    assert!(first.popup);
    assert_eq!(first.state, "wallet.address");
    assert_eq!(
        (
            model.str_var("wallet.name").as_str(),
            model.vars.get("index").cloned(),
            model.str_var("branch").as_str()
        ),
        ("Default", Some(Var::Int(2)), "Change")
    );
    assert_eq!(model.str_var("address"), address);
    model.act(&Action::Click("Close".into())).expect("closed");
    assert_eq!(model.host_result.as_deref(), Some(address));
    assert_eq!(
        log.so_far(),
        [
            "show address showaddr wpkh m/84h/1h/0h/0/0 regtest",
            "cancel"
        ]
    );

    let mut fake = wallet(&Log::default(), Ok(true), one_input(), true);
    fake.address_request = Ok(Some(default_address(1, 0, address)));
    let (mut model, _) = model_at("menu.main", fake);
    assert!(
        model
            .host_begin(&format!("bitcoin:{address}?index=1"))
            .expect("a screen")
            .popup
    );
    model.act(&Action::Click("Close".into())).expect("closed");
    assert_eq!(model.host_result.as_deref(), Some("success"));

    let mut fake = wallet(&Log::default(), Ok(true), one_input(), true);
    fake.address_request = Err("error: Can't find wallet owning address bcrt1qabc".into());
    let (mut model, log) = model_at("menu.main", fake);
    assert!(model.host_begin("showaddr pkh m/84h/1h/0h/0/0").is_none());
    assert_eq!(
        model.host_result.as_deref(),
        Some("error: Can't find wallet owning address bcrt1qabc")
    );
    assert_eq!(
        log.so_far(),
        ["show address showaddr pkh m/84h/1h/0h/0/0 regtest"]
    );
}

/// A request to show an address over the address screen of the device writes its own
/// wallet, place and address into the variables the screen shows; the screen under the
/// popup has its own back when the popup closes, in what it shows and in the wallet a
/// row of the device acts on.
#[test]
fn a_request_over_the_address_screen_leaves_it_as_it_was() {
    let a0 = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";
    let other = "bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw";
    let mut fake = wallet(&Log::default(), Ok(true), one_input(), true);
    fake.address = Some(default_address(0, 0, a0));
    fake.address_request = Ok(Some(ShownAddress {
        wallet: "Nested".into(),
        index: 2,
        branch: 1,
        address: other.into(),
        policy: "Nested Segwit, single key".into(),
    }));
    let (mut model, log) = model_at("wallet.address", fake);
    model
        .vars
        .insert("wallet.name".into(), Var::Str("Default".into()));
    model
        .act(&Action::Click("\u{F054}".into()))
        .expect("the next index");
    let before = model.trace.last().unwrap().clone();
    let shown = |model: &Model| {
        (
            model.str_var("wallet.name"),
            model.vars.get("index").cloned(),
            model.str_var("branch"),
            model.str_var("address"),
            model.str_var("policy"),
        )
    };
    let mine = (
        "Default".to_string(),
        Some(Var::Int(1)),
        "Receiving".to_string(),
        a0.to_string(),
        "Native Segwit, single key".to_string(),
    );
    assert_eq!(shown(&model), mine);
    let first = model
        .host_begin("showaddr wpkh m/84h/1h/0h/1/2")
        .expect("a screen");
    assert!(first.popup);
    assert_eq!(
        shown(&model),
        (
            "Nested".to_string(),
            Some(Var::Int(2)),
            "Change".to_string(),
            other.to_string(),
            "Nested Segwit, single key".to_string(),
        )
    );
    let closed = model.act(&Action::Click("Close".into())).expect("closed");
    // the screen the popup covered is back, with what it showed
    assert_eq!(
        (closed.popup, closed.state.as_str()),
        (false, "wallet.address")
    );
    assert_eq!(
        (
            closed.title.as_str(),
            closed.note.as_str(),
            closed.message.as_str()
        ),
        (
            before.title.as_str(),
            before.note.as_str(),
            before.message.as_str()
        )
    );
    assert_eq!(shown(&model), mine);
    // the host has the address of the request
    assert_eq!(model.host_result.as_deref(), Some(other));
    // the way on is the device's own, and so is the wallet a row of the device acts on
    model
        .act(&Action::Click("\u{F054}".into()))
        .expect("the next index");
    assert_eq!(
        (
            model.str_var("wallet.name").as_str(),
            model.vars.get("index").cloned(),
            model.str_var("address").as_str()
        ),
        ("Default", Some(Var::Int(2)), a0)
    );
    model
        .act(&Action::Click("\u{F013} Settings".into()))
        .expect("the menu of the wallet");
    model
        .act(&Action::Click("\u{F014} Delete wallet".into()))
        .expect("the prompt");
    assert!(model.trace.last().unwrap().message.contains("\"Default\""));
    model
        .act(&Action::Click("Confirm".into()))
        .expect("deleted");
    assert_eq!(
        log.so_far(),
        [
            "wallet address Default 1 0 regtest",
            "show address showaddr wpkh m/84h/1h/0h/1/2 regtest",
            "cancel",
            "wallet address Default 2 0 regtest",
            "remove Default"
        ]
    );
}

/// The wallet the device is on, with its address shown at its first index.
fn on_the_address_screen(fake: Fake) -> Model {
    let mut model = model_at("wallet.address", fake).0;
    model
        .vars
        .insert("wallet.name".into(), Var::Str("Default".into()));
    model
        .act(&Action::Click("\u{F054}".into()))
        .expect("the next index");
    model
}

/// What a request to show an address gives: an address of another wallet of the device,
/// on its change branch.
fn request_address() -> ShownAddress {
    ShownAddress {
        wallet: "Nested".into(),
        index: 2,
        branch: 1,
        address: "bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw".into(),
        policy: "Nested Segwit, single key".into(),
    }
}

/// A popup of a request to show an address over the address screen of the device: the
/// wallet and the place the request names are on it.
fn address_popup(model: &mut Model, request: &str) -> Snapshot {
    let first = model.host_begin(request).expect("a screen");
    assert!(first.popup && first.state == "wallet.address");
    assert_eq!(
        (
            model.str_var("wallet.name").as_str(),
            model.vars.get("index").cloned(),
            model.str_var("branch").as_str()
        ),
        ("Nested", Some(Var::Int(2)), "Change")
    );
    first
}

/// A way out of the popup that is not Close (Settings) ends on a screen of the wallet
/// the device is on: the wallet of the request is gone from it at once, in what is
/// returned and in what is kept of the screen.
#[test]
fn a_way_out_of_the_popup_is_the_device_s_own() {
    let a0 = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";
    let other = "bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw";
    let mut fake = wallet(&Log::default(), Ok(true), one_input(), true);
    fake.address = Some(default_address(0, 0, a0));
    fake.address_request = Ok(Some(request_address()));
    let mut model = on_the_address_screen(fake);
    address_popup(&mut model, "showaddr wpkh m/84h/1h/0h/1/2");
    let out = model
        .act(&Action::Click("\u{F013} Settings".into()))
        .expect("the menu of the wallet");
    assert_eq!((out.popup, out.state.as_str()), (false, "wallet.menu"));
    assert_eq!(model.str_var("wallet.name"), "Default");
    assert!(out.title.contains("Default"), "{}", out.title);
    assert!(!out.title.contains("Nested"), "{}", out.title);
    assert_eq!(model.trace.last().unwrap().title, out.title);
    assert_eq!(model.snapshot().title, out.title);
    // the host has the address of the request, whatever closed its screen
    assert_eq!(model.host_result.as_deref(), Some(other));
    assert!(!model.in_host_request());
}

/// A request over one still open is not begun, and one over a screen that has no wallet
/// ends as the first one does: the screen the device was on has its own back when each
/// request is over.
#[test]
fn a_request_over_a_request_and_over_a_screen_without_a_wallet() {
    fn own(model: &Model) -> (String, Option<Var>, String, String) {
        (
            model.str_var("wallet.name").to_string(),
            model.vars.get("index").cloned(),
            model.str_var("branch").to_string(),
            model.str_var("address").to_string(),
        )
    }
    let a0 = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";
    let other = "bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw";
    let mut fake = wallet(&Log::default(), Ok(true), one_input(), true);
    fake.address = Some(default_address(0, 0, a0));
    fake.address_request = Ok(Some(request_address()));
    let mut model = on_the_address_screen(fake);
    address_popup(&mut model, "showaddr wpkh m/84h/1h/0h/1/2");
    // a request over the request that waits is not begun: nothing of the screen under it moves
    assert!(model.host_begin("showaddr wpkh m/84h/1h/0h/1/3").is_none());
    assert_eq!(model.busy_answer(), Some(Model::BUSY));
    assert!(model.in_host_request());
    // the first is over as any request is, and the next is begun as the first was
    model.act(&Action::Click("Close".into())).expect("closed");
    assert!(!model.in_host_request());
    address_popup(&mut model, "showaddr wpkh m/84h/1h/0h/1/3");
    model.act(&Action::Click("Close".into())).expect("closed");
    assert_eq!(
        own(&model),
        (
            "Default".to_string(),
            Some(Var::Int(1)),
            "Receiving".to_string(),
            a0.to_string()
        )
    );
    // the host has the address of the last request
    assert_eq!(model.host_result.as_deref(), Some(other));
    assert!(!model.in_host_request());

    let mut fake = wallet(&Log::default(), Ok(true), one_input(), true);
    fake.address_request = Ok(Some(request_address()));
    let (mut model, _) = model_at("menu.main", fake);
    // the five variables of a wallet's screen (the request also leaves `import words`,
    // empty, as every request does)
    let before: Vec<(String, Option<Var>)> =
        ["wallet.name", "index", "branch", "address", "policy"]
            .iter()
            .map(|name| (name.to_string(), model.vars.get(*name).cloned()))
            .collect();
    let first = model
        .host_begin("showaddr wpkh m/84h/1h/0h/1/2")
        .expect("a screen");
    assert_eq!(first.state, "wallet.address");
    let closed = model.act(&Action::Click("Close".into())).expect("closed");
    assert_eq!((closed.popup, closed.state.as_str()), (false, "menu.main"));
    let after: Vec<(String, Option<Var>)> = ["wallet.name", "index", "branch", "address", "policy"]
        .iter()
        .map(|name| (name.to_string(), model.vars.get(*name).cloned()))
        .collect();
    assert_eq!(after, before);
}

/// The popup of a request to add a wallet names the wallet of the request; the screen
/// of the wallet the device is on has its own wallet back when the request is over,
/// whether the user confirmed, cancelled, or the wallet refused before any popup.
#[test]
fn the_popup_of_a_request_to_add_a_wallet_leaves_the_wallet_of_the_device() {
    let a0 = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";
    for (ours, tap) in [
        (Ok(true), "Confirm"),
        (Ok(true), "Cancel"),
        (Ok(false), "Confirm"),
    ] {
        let mut fake = wallet(&Log::default(), ours, one_input(), true);
        fake.address = Some(default_address(0, 0, a0));
        let mut model = on_the_address_screen(fake);
        let title = model.snapshot().title;
        let first = model.host_begin(REQUEST).expect("a screen");
        if first.state == "prompt.wallet_nokey" {
            model
                .act(&Action::Click("Confirm".into()))
                .expect("goes on");
        }
        assert_eq!(model.state, "wallet.confirm");
        assert_eq!(model.str_var("wallet.name"), "Legacy");
        let back = model.act(&Action::Click(tap.into())).expect("closed");
        assert_eq!(
            (back.popup, back.state.as_str(), back.title.as_str()),
            (false, "wallet.address", title.as_str())
        );
        assert_eq!(model.str_var("wallet.name"), "Default");
        assert!(!model.in_host_request());
        // the way on is the device's own: the next index is of its wallet
        model
            .act(&Action::Click("\u{F054}".into()))
            .expect("the next index");
        assert_eq!(
            (
                model.str_var("wallet.name").as_str(),
                model.vars.get("index").cloned(),
                model.str_var("address").as_str()
            ),
            ("Default", Some(Var::Int(2)), a0)
        );
    }

    // refused before any popup: nothing is written over the wallet of the device
    let mut fake = wallet(
        &Log::default(),
        Err(DUPLICATE.to_string()),
        one_input(),
        true,
    );
    fake.address = Some(default_address(0, 0, a0));
    let mut model = on_the_address_screen(fake);
    assert!(model.host_begin(REQUEST).is_none());
    assert_eq!(model.str_var("wallet.name"), "Default");
    assert_eq!(model.str_var("address"), a0);
}

/// A payload with a marker of a descriptor is a wallet to add, as the wallets app of
/// the legacy reads it; with a `?` in it the index is named, and it is an address to
/// verify.
#[test]
fn a_descriptor_is_known_by_its_markers() {
    let (mut model, _) = model_at(
        "menu.main",
        wallet(&Log::default(), Ok(true), one_input(), true),
    );
    for descriptor in [
        "wsh(sortedmulti(1,[73c5da0a/48h/1h/0h]tpubDC5/0/*,[73c5da0a/48h/1h/1h]tpubDC6/0/*))",
        "sh(wpkh([73c5da0a/49h/1h/0h]tpubDC5/0/*))",
        "tr([73c5da0a/86h/1h/0h]tpubDC5/0/*)",
        "wpkh([73c5da0a/84h/1h/0h]tpubDC5/0/*)&Named",
    ] {
        let first = model.host_begin(descriptor).expect("a screen");
        assert_eq!(first.state, "wallet.confirm", "{descriptor}");
        model.act(&Action::Click("Cancel".into())).expect("closed");
    }
    assert_eq!(
        model
            .host_begin("wsh(sortedmulti(1,x))?index=1")
            .expect("a screen")
            .state,
        "wallet.address"
    );
    model.act(&Action::Click("Close".into())).expect("closed");
}

/// The model on a state with the recorded answers of the spec behind it, as a fresh
/// regtest device.
fn recorded_at(state: &str) -> Model {
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    Model::with_crypto(
        Spec::load(),
        state,
        vars,
        Box::new(SystemClock),
        Box::new(VectorCrypto::new(&Spec::load())),
    )
}

/// A request to verify an address is known by its payload, as the wallets app of the
/// legacy claims it before the import does; one that names no index is refused first.
#[test]
fn a_request_to_verify_an_address_is_known_by_its_payload() {
    let (mut model, _) = recovered(wallet(&Log::default(), Ok(true), one_input(), true));
    let a0 = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";
    let first = model
        .host_begin(&format!("bitcoin:{a0}?index=0"))
        .expect("a screen");
    assert_eq!(first.state, "wallet.address");
    model.act(&Action::Click("Close".into())).expect("closed");
    assert_eq!(model.host_result.as_deref(), Some("success"));
    // a payload that says `index=` in its first 40 bytes is claimed the same way
    assert_eq!(
        model
            .host_begin("bcrt1qabc?index=1")
            .expect("a screen")
            .state,
        "wallet.address"
    );
    model.act(&Action::Click("Close".into())).expect("closed");
    // an `&` does not make a descriptor of it when a `?` is in it: the index is named
    assert_eq!(
        model
            .host_begin(&format!("bitcoin:{a0}?index=1&foo=bar"))
            .expect("a screen")
            .state,
        "wallet.address"
    );
    model.act(&Action::Click("Close".into())).expect("closed");
    // a mnemonic is the import's
    assert_eq!(
        model.host_begin(WORDS).expect("a screen").state,
        "mnemonic.imported"
    );
}

/// With the recorded answers the screen of an address is the one of the tables: its
/// placeholders, and the answer the command table gives; a request to verify an address
/// that names no index is refused before any screen, with the line of the legacy.
#[test]
fn the_recorded_answers_keep_the_screen_of_the_tables() {
    let a0 = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";
    let mut model = recorded_at("menu.main");
    let first = model
        .host_begin("showaddr wpkh m/84h/1h/0h/0/0")
        .expect("a screen");
    assert_eq!(first.state, "wallet.address");
    assert_eq!(model.str_var("address"), "");
    model.act(&Action::Click("Close".into())).expect("closed");
    assert_eq!(model.host_result.as_deref(), Some("success"));
    assert!(model.host_begin(&format!("bitcoin:{a0}")).is_none());
    assert_eq!(
        model.host_result.as_deref(),
        Some("error: Can't verify address with unknown index")
    );
}

/// "Lock device" asks the wallet to lock, and from then on no request of the host opens a
/// screen or is answered, neither the ones the wallet refuses nor the ones the model would
/// show or answer by itself (the words of an import or of a backup, a label, the list of
/// the wallets, a message to sign): the key of a locked device is not replaced by a
/// request. The PIN asks it to unlock, and the same request opens its screen.
#[test]
fn a_locked_device_shows_nothing_of_the_host_until_the_pin() {
    let log = Log::default();
    let mut fake = wallet(&log, Ok(true), one_input(), true);
    fake.address_request = Ok(Some(request_address()));
    let (mut model, _) = model_at("menu.main", fake);
    let locked = model
        .act(&Action::Click("Lock device".into()))
        .expect("locked");
    assert_eq!((locked.state.as_str(), locked.popup), ("pin.enter", false));
    assert_eq!(model.stack, ["menu.main"]);
    for request in [
        "showaddr wpkh m/84h/1h/0h/1/2".to_string(),
        REQUEST.to_string(),
        format!("sign {PSBT}"),
        "listwallets".to_string(),
        "getlabel".to_string(),
        "setlabel Mission".to_string(),
        format!("signmessage m/84h/1h/0h/0/0 ascii:{WORDS}"),
        format!("bip39: {WORDS}"),
        WORDS.to_string(),
    ] {
        assert!(model.host_begin(&request).is_none(), "{request}");
        assert_eq!(
            model.host_result.as_deref(),
            Some("error: Device is locked"),
            "{request}"
        );
        assert!(!model.in_host_request());
    }
    assert_eq!(model.state, "pin.enter");
    assert_ne!(
        model.str_var("label"),
        "Mission",
        "the label is not changed"
    );
    assert!(model.str_var("import words").is_empty());
    assert_eq!(log.so_far(), ["lock"]);
    model
        .vars
        .insert("pin".to_string(), Var::Str("123456".into()));
    let unlocked = model.act(&Action::Pin("123456".into())).expect("the PIN");
    assert_eq!(unlocked.state, "menu.main");
    assert_eq!(log.so_far(), ["lock", "unlock"]);
    let screen = model
        .host_begin("showaddr wpkh m/84h/1h/0h/1/2")
        .expect("a screen");
    assert_eq!(screen.state, "wallet.address");
}

/// The screen of a master public key asks the wallet for the key of the device at the
/// derivation the user chose, as the host asks with `xpub`, and for the fingerprint of the
/// device: the code and its caption are read from what it answered.
#[test]
fn a_master_public_key_screen_shows_the_key_of_the_derivation() {
    let log = Log::default();
    let (mut model, _) = model_at("xpubs.menu", wallet(&log, Ok(true), one_input(), true));
    let shown = model
        .act(&Action::Click("Single key".into()))
        .expect("the key");
    assert_eq!(shown.state, "xpub.show");
    assert_eq!(
        log.so_far(),
        [
            "answer xpub m/84h/1h/0h regtest",
            "answer fingerprint  regtest"
        ]
    );
    assert_eq!(model.str_var("xpub.canonical"), "answered xpub");
    assert_eq!(
        model.str_var("xpub.origin"),
        "[answered fingerprint/84h/1h/0h]"
    );
    assert_eq!(
        model.snapshot().message,
        "[answered fingerprint/84h/1h/0h]answered xpub"
    );
    model.act(&Action::Click("Close".into())).expect("closed");
    model
        .act(&Action::Click("Show more keys".into()))
        .expect("more keys");
    let shown = model
        .act(&Action::Click("Single Nested Segwit\nm/49h/1h/0h".into()))
        .expect("the key");
    assert_eq!(shown.state, "xpub.show");
    assert_eq!(
        log.so_far()[2..],
        [
            "answer xpub m/49h/1h/0h regtest",
            "answer fingerprint  regtest"
        ]
    );
}

/// A wallet that refuses the derivation leaves the screen no key and no code: what the
/// screen showed for another path is not shown for this one, and the origin is gone with it.
#[test]
fn a_refused_derivation_leaves_no_code_on_the_screen() {
    let log = Log::default();
    let mut fake = wallet(&log, Ok(true), one_input(), true);
    fake.refuses_answer = true;
    let (mut model, _) = model_at("xpubs.menu", fake);
    model.vars.insert(
        "xpub.canonical".to_string(),
        Var::Str("tpubOfAnotherKey".into()),
    );
    model.vars.insert(
        "xpub.origin".to_string(),
        Var::Str("[73c5da0a/84h/1h/0h]".into()),
    );
    model
        .vars
        .insert("xpub.path_on".to_string(), Var::Bool(true));
    let shown = model
        .act(&Action::Click("Single key".into()))
        .expect("the key");
    assert_eq!(shown.state, "xpub.show");
    assert_eq!(shown.message, "");
    assert_eq!(model.str_var("xpub.canonical"), "");
    assert_eq!(model.str_var("xpub.origin"), "");
    assert!(snapshot_widgets(&model.spec, &model, &model.snapshot())
        .qrs
        .is_empty());
}

/// The backup request of the legacy, `bip39:` and a phrase: the panel lists the words of
/// the request, and Confirm makes them the key of the device; the words are nobody's once
/// the request is over.
#[test]
fn the_backup_of_the_legacy_loads_the_words_of_its_request() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    let screen = model
        .host_begin(&format!("bip39: {WORDS}"))
        .expect("the prompt");
    assert_eq!(screen.state, "prompt.backup");
    assert_eq!(model.host_cmd(), "backup");
    assert_eq!(
        model.words_shown("prompt.backup"),
        WORDS.split_whitespace().collect::<Vec<_>>()
    );
    let back = model.act(&Action::Click("Confirm".into())).expect("loaded");
    assert_eq!(back.state, "menu.main");
    assert_eq!(model.host_result.as_deref(), Some("success"));
    assert_eq!(
        log.so_far()[..2],
        [format!("valid {WORDS}"), format!("load {WORDS}")]
    );
    assert_eq!(model.vars.get("mnemonic_loaded"), Some(&Var::Bool(true)));
    assert_eq!(
        model.vars.get("wallets"),
        Some(&Var::List(vec!["Default".to_string()]))
    );
    assert_eq!(model.str_var("mnemonic"), "", "the words are the wallet's");
    assert_eq!(model.str_var("payload"), "");
}

/// The word `backup` alone, with or without anything after it, is the request of no app
/// of the legacy, as any request that is not a mnemonic is: no panel, and the line of its
/// host with what is left of the request after its first 240 bytes (#176).
#[test]
fn the_bare_word_backup_is_the_request_of_no_app() {
    let log = Log::default();
    let (mut model, _) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    let nothing = "error: Can't find matching app for this request:\n\n b''";
    assert!(model.host_begin("backup").is_none());
    assert_eq!(model.host_result.as_deref(), Some(nothing));
    assert!(model.host_begin(&format!("backup {WORDS}")).is_none());
    assert_eq!(model.host_result.as_deref(), Some(nothing));
    // over 240 bytes the line holds the hundred bytes that follow them
    assert!(model
        .host_begin(&format!("nonsense {}zzzzz", "x".repeat(231)))
        .is_none());
    assert_eq!(
        model.host_result.as_deref(),
        Some("error: Can't find matching app for this request:\n\n b'zzzzz'")
    );
    assert_eq!(model.state, "menu.main");
    assert!(!model.in_host_request());
}

/// An import reads the first line of the request as the words, as the legacy does (cut at
/// a carriage return, then at a line feed). The other forms of a mnemonic its import knows
/// (a digital one of digits, raw bytes) are not in this build: they are refused as a
/// request no app knows.
#[test]
fn an_import_reads_the_first_line_of_the_request() {
    let log = Log::default();
    let (mut model, _) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    let screen = model
        .host_begin(&format!("{WORDS}\r\nthe rest of a file"))
        .expect("the words of the first line");
    assert_eq!(screen.state, "mnemonic.imported");
    assert_eq!(model.str_var("import words"), WORDS);
    // one request at a time: the import is over before the next request is read
    model.act(&Action::Click("Cancel".into())).expect("left");
    assert!(!model.in_host_request());
    let digits = "0000".repeat(12);
    assert!(model.host_begin(&digits).is_none());
    let line = "error: Can't find matching app for this request:\n\n b''";
    assert_eq!(model.host_result.as_deref(), Some(line));
    assert!(!model.in_host_request());
}

/// Words that make no key get no prompt from the backup request: the backup app of the
/// legacy refuses them with its line before any screen. An import refuses what makes no
/// key as a request no app knows, without a screen (the tests before this one).
#[test]
fn words_that_make_no_key_get_no_prompt() {
    let log = Log::default();
    let (mut model, _) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    assert!(model.host_begin("bip39: abandon abandon abandon").is_none());
    assert_eq!(
        model.host_result.as_deref(),
        Some("error: Invalid mnemonic!")
    );
    assert_eq!(model.state, "menu.main");
}

/// The words of an import reach the wallet as the legacy cut them from the request,
/// blanks included (`bip39.mnemonic_is_valid` strips nothing, src/specter.py:666-670):
/// whether they make a key is the wallet's to say, and the device refuses a blank before
/// or after them (`docs/research/experiments/2026-12-18-invalid-mnemonics/alignment.md`).
#[test]
fn an_import_hands_the_wallet_the_words_as_cut() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    let padded = format!(" {WORDS}\t");
    // the wallet of this test counts words and trims nothing: twelve words make a key
    let screen = model
        .host_begin(&padded)
        .expect("twelve words for the wallet of the test");
    assert_eq!(screen.state, "mnemonic.imported");
    assert_eq!(model.str_var("import words"), padded);
    assert_eq!(log.so_far()[..1], [format!("valid {padded}")]);
}

/// The backup strips the words as the device does before it judges them
/// (`stream.read().strip()`, src/apps/backup.py:23): the blanks of ASCII, and only those
/// (measured on the oracle, 2026-12-18: U+00A0, U+2028 and U+3000 stay, where the
/// `str::trim` of Rust would take them).
#[test]
fn the_backup_strips_the_blanks_of_the_device_and_no_others() {
    let log = Log::default();
    let (mut model, log) = model_at("menu.main", wallet(&log, Ok(true), one_input(), true));
    let screen = model
        .host_begin(&format!("bip39: \t{WORDS}\r\n"))
        .expect("the prompt");
    assert_eq!(screen.state, "prompt.backup");
    assert_eq!(log.so_far()[..1], [format!("valid {WORDS}")]);
    assert_eq!(model.str_var("mnemonic"), WORDS);
    // a no-break space is not a blank of the device: it stays with the first word
    // one request at a time: the prompt is over before the next request is read
    model.act(&Action::Click("Cancel".into())).expect("left");
    assert!(!model.in_host_request());
    let kept = format!("\u{a0}{WORDS}");
    model
        .host_begin(&format!("bip39: {kept}"))
        .expect("the wallet of this test counts words");
    // the cancel of the prompt between the two is the line in between
    assert_eq!(log.so_far()[2..], [format!("valid {kept}")]);
}

/// The table of BIP-85 lists what the app derives from the key, and never the words of
/// another key: a wallet that holds words and derives nothing shows none (the test vector
/// stands in for no derivation), and where nothing is known of a key the flow holds what
/// the legacy derives from the test mnemonic at the index the stories take.
#[test]
fn with_a_key_of_the_device_no_table_shows_the_test_vector() {
    let log = Log::default();
    let mut fake = wallet(&log, Ok(true), one_input(), true);
    fake.made = WORDS.into();
    let (model, _) = model_at("bip85.mnemonic", fake);
    assert_eq!(model.phrase_for("bip85.mnemonic"), "");
    let (model, _) = model_at(
        "bip85.mnemonic",
        wallet(&Log::default(), Ok(true), one_input(), true),
    );
    assert_eq!(model.phrase_for("bip85.mnemonic"), "");
    // the way of the stories, with the recorded answers: 12 words at index 0 are what the
    // legacy derives from the test mnemonic; at another index nothing is known, and the
    // words of the test mnemonic itself are not shown in their place
    let mut model = recorded_at("bip85.menu");
    model
        .act(&Action::Click("12-word mnemonic".into()))
        .expect("the entry");
    model
        .act(&Action::Key("\u{F00C}".into()))
        .expect("the default index");
    assert_eq!(model.state, "bip85.mnemonic");
    assert_eq!(
        model.phrase_for("bip85.mnemonic"),
        "prosper short ramp prepare exchange stove life snack client enough purpose fold"
    );
    let mut model = recorded_at("bip85.menu");
    model
        .act(&Action::Click("12-word mnemonic".into()))
        .expect("the entry");
    model.act(&Action::Digits("1".into())).expect("an index");
    model
        .act(&Action::Key("\u{F00C}".into()))
        .expect("the index");
    assert_eq!(model.phrase_for("bip85.mnemonic"), "");
}

#[test]
fn drawing_screens_without_a_word_table_never_asks_the_wallet_for_the_phrase() {
    fn calls_of_phrase(log: &Log) -> usize {
        log.so_far()
            .iter()
            .filter(|entry| entry.as_str() == "phrase")
            .count()
    }
    fn draw(model: &mut Model, log: &Log, state: &str) -> (usize, Vec<String>) {
        let before = calls_of_phrase(log);
        model.state = state.to_string();
        let snap = model.snapshot();
        let vm = snapshot_widgets(&model.spec, &model, &snap);
        let labels: Vec<String> = vm.labels.iter().map(|l| l.text.clone()).collect();
        (calls_of_phrase(log) - before, labels)
    }
    fn lists(labels: &[String], words: &[&str]) -> bool {
        words
            .iter()
            .all(|word| labels.iter().any(|label| label == *word))
    }

    let made: String = "zoo ".repeat(11) + "vote";
    let wallet_words: Vec<&str> = made.split_whitespace().collect();
    let own_words: Vec<&str> = WORDS.split_whitespace().collect();
    let log = Log::default();
    let mut fake = wallet(&log, Ok(true), one_input(), true);
    fake.made = made.clone();
    let (mut model, log) = model_at("menu.main", fake);

    let with_words = [
        "bip85.mnemonic",
        "mnemonic.export",
        "mnemonic.imported",
        "mnemonic.new",
        "mnemonic.recover",
        "prompt.backup",
    ];
    let mut states: Vec<String> = model.spec.states.keys().cloned().collect();
    states.sort();
    let without_words: Vec<String> = states
        .iter()
        .filter(|state| !with_words.contains(&state.as_str()))
        .cloned()
        .collect();
    for screen in [
        "pin.setup.choose",
        "pin.enter",
        "menu.init",
        "menu.main",
        "wallets.list",
        "wallet.address",
        "settings",
        "tx.confirm",
        "prompt.mnemonic_warning",
        "prompt.setlabel",
    ] {
        assert!(
            without_words.iter().any(|state| state == screen),
            "{screen} is a state of the spec"
        );
    }
    assert_eq!(states.len(), without_words.len() + with_words.len());

    for state in &without_words {
        let (asked, _) = draw(&mut model, &log, state);
        assert_eq!(
            asked, 0,
            "drawing {state} asks the wallet for no phrase: {asked} calls"
        );
    }
    assert_eq!(calls_of_phrase(&log), 0);

    for (state, name) in [
        ("bip85.mnemonic", "bip85 value"),
        ("mnemonic.imported", "import words"),
        ("mnemonic.new", "new key words"),
        ("mnemonic.recover", "recover_text"),
        ("prompt.backup", "mnemonic"),
    ] {
        model.vars.insert(name.to_string(), Var::Str(WORDS.into()));
        model.vars.insert("words".to_string(), Var::Int(12));
        let (asked, labels) = draw(&mut model, &log, state);
        assert_eq!(
            asked, 0,
            "drawing {state} asks the wallet for no phrase: its words are its own"
        );
        assert!(
            lists(&labels, &own_words),
            "{state} draws the words of its own"
        );
    }
    assert_eq!(calls_of_phrase(&log), 0);

    for _ in 0..2 {
        let (asked, labels) = draw(&mut model, &log, "mnemonic.export");
        assert_eq!(
            asked, 1,
            "drawing mnemonic.export asks the wallet for its phrase once"
        );
        assert!(
            lists(&labels, &wallet_words),
            "the export draws the words of the wallet"
        );
    }
    assert_eq!(
        calls_of_phrase(&log),
        2,
        "in all: the two draws of the export, and nothing else"
    );
}

/// The keyboard of the passphrase screen types into the text the wallet is asked for: a key
/// of it goes into the passphrase, a digit as the device sends one, and Done gives the wallet
/// what was typed, as the `text` row does (`specte_model::keyboard`; SPECTER-KEYBOARD-05).
#[test]
fn done_after_the_keys_of_the_keyboard_gives_the_wallet_what_was_typed() {
    let log = Log::default();
    let same = wallet(&log, Ok(true), one_input(), true);
    same.another_key.set(false);
    let (mut model, log) = model_at("input.passphrase", same);
    for key in ["q", "\u{F077}", "w"] {
        model
            .act(&Action::Key(key.into()))
            .expect("a key of the keyboard");
        assert_eq!(model.state, "input.passphrase");
    }
    model
        .act(&Action::Digits("9".into()))
        .expect("a digit of the keyboard");
    assert_eq!(model.str_var("passphrase"), "qW9");
    model
        .act(&Action::Key("\u{F053}".into()))
        .expect("the backspace");
    assert_eq!(model.str_var("passphrase"), "qW");
    model
        .act(&Action::Key("\u{F00C} Done".into()))
        .expect("Done");
    assert_eq!(model.state, "menu.main");
    assert_eq!(log.so_far(), ["passphrase qW".to_string()]);
}

/// The Back key of the keyboard lets the text go of with the screen and nothing is asked of
/// the wallet, as the legacy's Back does (`InputScreen.cb`, src/gui/screens/input.py:186-187).
#[test]
fn the_back_key_of_the_keyboard_lets_the_passphrase_go() {
    let log = Log::default();
    let (mut model, log) = model_at(
        "input.passphrase",
        wallet(&log, Ok(true), one_input(), true),
    );
    model
        .act(&Action::Key("a".into()))
        .expect("a key of the keyboard");
    model
        .act(&Action::Key("\u{F053} Back".into()))
        .expect("the Back key leaves");
    assert_eq!(model.state, "menu.main");
    assert_eq!(
        model.str_var("passphrase"),
        "",
        "the text went with the screen"
    );
    assert!(log.so_far().is_empty(), "nothing was asked of the wallet");
}
