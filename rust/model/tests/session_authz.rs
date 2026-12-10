//! The gate of the device towards its host, in every place of a session: closed from the start
//! until the PIN is set or entered, closed again by "Lock device" and by the way to the export
//! of the key, opened by the PIN. The legacy disables its hosts meanwhile (`Host.enabled`,
//! src/hosts/core.py:44; `enable` from its menus, src/specter.py:243-247, :334-338; `disable`
//! from `lock`, :629-635).
//!
//! Replayed with the recorded answers of the spec and with a wallet that writes down every
//! call. The same places with the real wallet, and the table of every answer, are in the tests
//! of the wallet (`rust/crypto/tests/session_authz.rs`).

mod support {
    include!("support/commands.rs");
}
use specte_model::*;
use std::sync::{Arc, Mutex};
use support::*;

fn recorded(spec: &Spec) -> Box<dyn Crypto> {
    Box::new(VectorCrypto::new(spec))
}

/// The clock of the host.
fn clock() -> Box<dyn Clock> {
    Box::new(SystemClock)
}

/// Every command, asked of a device at `place`.
fn ask_all(
    place: Place,
    wallet: &dyn Fn(&Spec) -> Box<dyn Crypto>,
) -> Vec<(&'static str, Model, String, Option<String>)> {
    commands(AN_ADDRESS)
        .into_iter()
        .map(|(cmd, request)| {
            let mut model = at(place, wallet, clock);
            let state = model.state.clone();
            let screens = model.trace.len();
            let (screen, answer) = asked(&mut model, &request, go(cmd));
            assert_eq!(
                model.state,
                state,
                "{cmd} moved the device from {}",
                state_of(place)
            );
            assert_eq!(
                model.trace.len(),
                screens,
                "{cmd} drew a screen over {}",
                state_of(place)
            );
            assert!(!model.in_host_request(), "{cmd} left a request open");
            (cmd, model, answer, screen)
        })
        .collect()
}

/// What every command gets in a place where the legacy has its hosts disabled.
fn refused_everywhere(place: Place, wallet: &dyn Fn(&Spec) -> Box<dyn Crypto>) {
    for (cmd, model, answer, screen) in ask_all(place, wallet) {
        assert!(
            model.host_closed(),
            "{cmd}: the device is not closed at {}",
            slug(place)
        );
        assert_eq!(answer, REFUSAL, "{cmd} at {}", slug(place));
        assert_eq!(screen, None, "{cmd} opened a screen at {}", slug(place));
        for secret in [FINGERPRINT, XPUB, WORDS, "abandon"] {
            assert!(
                !answer.contains(secret),
                "{cmd} at {} answers {answer}",
                slug(place)
            );
        }
    }
}

#[test]
fn every_command_is_refused_while_the_device_is_closed_and_no_screen_opens() {
    for place in CLOSED {
        refused_everywhere(place, &recorded);
    }
}

#[test]
fn the_device_is_closed_to_its_host_until_the_pin_is_set() {
    let mut model = booted(false, recorded(&Spec::load()), clock);
    assert!(model.host_closed());
    assert_eq!(model.state, "pin.setup.choose");
    // a PIN that does not match leaves the device closed
    pin(&mut model, "1111");
    pin(&mut model, "2222");
    assert_eq!(model.state, "alert.pin_mismatch");
    assert!(model.host_closed());
    refused_everywhere(Place::NoPin, &recorded);
    tap(&mut model, "Back");
    pin(&mut model, PIN);
    pin(&mut model, PIN);
    assert_eq!(model.state, "menu.init");
    // the PIN is set: the keystore is unlocked (`unlock`, src/keystore/ram.py:289-294)
    assert!(!model.host_closed());
    let (screen, answer) = asked(&mut model, "fingerprint", "Confirm");
    assert_eq!((screen.as_deref(), answer.as_str()), (None, FINGERPRINT));
}

#[test]
fn a_pin_set_at_the_start_opens_the_device_only_when_it_is_entered() {
    let mut model = booted(true, recorded(&Spec::load()), clock);
    assert!(model.host_closed());
    // a wrong PIN: the device stays closed, and comes back to ask again
    pin(&mut model, "0000");
    assert_eq!(model.state, "alert.pin_error");
    assert!(model.host_closed());
    assert_eq!(asked(&mut model, WORDS, "Confirm").1, REFUSAL);
    tap(&mut model, "OK");
    assert_eq!(model.state, "pin.enter");
    assert!(model.host_closed());
    pin(&mut model, PIN);
    assert_eq!(model.state, "menu.init");
    assert!(!model.host_closed());
}

#[test]
fn lock_device_closes_the_device_until_the_pin_is_entered_again() {
    let mut model = at(Place::Locked, &recorded, clock);
    refused_everywhere(Place::Locked, &recorded);
    // a wrong PIN after the lock keeps it closed
    pin(&mut model, "0000");
    assert_eq!(model.state, "alert.pin_error");
    assert!(model.host_closed());
    assert_eq!(asked(&mut model, "getlabel", "Confirm").1, REFUSAL);
    tap(&mut model, "OK");
    pin(&mut model, PIN);
    assert_eq!(model.state, "menu.main");
    assert!(!model.host_closed());
    // the main menu is shown again after `unlock`: the host is enabled (src/specter.py:334-338)
    assert_eq!(asked(&mut model, "fingerprint", "Confirm").1, FINGERPRINT);
}

#[test]
fn the_way_to_the_export_closes_the_device_until_the_pin() {
    let mut model = at(Place::ExportPin, &recorded, clock);
    assert_eq!(model.state, "pin.enter");
    refused_everywhere(Place::ExportPin, &recorded);
    pin(&mut model, PIN);
    assert_eq!(model.state, "mnemonic.export");
    assert!(!model.host_closed());
    // Cancel on the warning leaves the device as it was: nothing is locked (src/keystore/ram.py:371)
    let mut model = at(Place::Unlocked, &recorded, clock);
    tap(&mut model, "Settings");
    tap(&mut model, "Show recovery phrase");
    tap(&mut model, "Cancel");
    assert!(!model.host_closed());
}

#[test]
fn a_wipe_closes_the_device_as_at_its_first_start() {
    let mut model = at(Place::Unlocked, &recorded, clock);
    assert!(!model.host_closed());
    tap(&mut model, "Settings");
    // the device settings are the menu of the wipe: the way there closes nothing by itself
    tap(&mut model, "Device settings");
    tap(&mut model, "Wipe the device");
    // while the wipe is asked about the device is not closed: the legacy answers its host there
    assert!(!model.host_closed());
    tap(&mut model, "Cancel");
    assert!(!model.host_closed());
    tap(&mut model, "Device settings");
    tap(&mut model, "Wipe the device");
    assert!(!model.host_closed());
    tap(&mut model, "Confirm");
    assert!(
        model.host_closed(),
        "nothing is asked once the device is wiped"
    );
    assert_eq!(model.state, "pin.setup.choose");
    assert!(model.host_closed());
    refused_everywhere(Place::NoPin, &recorded);
}

#[test]
fn a_model_that_starts_past_the_pin_is_open_and_one_on_its_screens_is_closed() {
    for open in [
        "menu.init",
        "menu.main",
        "settings",
        "pin.change.old",
        "wallets.list",
    ] {
        let model = Model::new(Spec::load(), open, Default::default());
        assert!(!model.host_closed(), "{open}");
    }
    for closed in [
        "boot",
        "pin.setup.choose",
        "pin.setup.confirm",
        "alert.pin_mismatch",
        "pin.enter",
        "alert.pin_error",
        "alert.pin_attempts_warning",
        "alert.critical_wipe",
    ] {
        let model = Model::new(Spec::load(), closed, Default::default());
        assert!(
            model.host_closed(),
            "{closed}: the device is on {}",
            model.state
        );
    }
}

#[test]
fn the_device_is_closed_exactly_where_the_legacy_disables_its_hosts() {
    for place in PLACES {
        let model = at(place, &recorded, clock);
        assert_eq!(
            model.host_closed(),
            CLOSED.contains(&place),
            "{}",
            slug(place)
        );
    }
}

#[test]
fn a_request_the_user_backs_out_of_changes_nothing() {
    for place in [Place::EnteredNoKey, Place::Unlocked] {
        let mut model = at(place, &recorded, clock);
        let label = model.str_var("label");
        let (screen, answer) = asked(&mut model, "setlabel Foo", leave("setlabel"));
        assert_eq!(screen.as_deref(), Some("prompt.setlabel"));
        assert!(answer.starts_with("error"), "{}: {answer}", slug(place));
        assert!(!model.in_host_request(), "{}", slug(place));
        assert_eq!(model.str_var("label"), label, "{}", slug(place));
    }
}

#[test]
fn in_the_open_places_the_host_is_answered() {
    // the recorded answers stand for the key: the gate refuses nothing where the legacy has its
    // USB host enabled (the main menu, src/specter.py:334-338)
    for place in [Place::Unlocked, Place::UnlockedAgain] {
        let mut model = at(place, &recorded, clock);
        assert_eq!(asked(&mut model, "fingerprint", "Confirm").1, FINGERPRINT);
        let (screen, answer) = asked(&mut model, SIGN, "Confirm");
        assert_eq!(screen.as_deref(), Some("tx.confirm"));
        assert!(answer.starts_with("cHNi"), "{answer}");
        assert!(!answer.contains("error"), "{answer}");
    }
}

/// A wallet without a key that writes down every call of the model.
#[derive(Clone, Default)]
struct Pen(Arc<Mutex<Vec<String>>>);

impl Pen {
    fn said(&self, call: &str) {
        self.0.lock().unwrap().push(call.to_string());
    }
    fn calls(&self) -> Vec<String> {
        self.0.lock().unwrap().clone()
    }
}

macro_rules! noted {
    ($self:ident, $($arg:tt)*) => {{
        $self.said(&format!($($arg)*));
        Err(String::from("the pen has no key"))
    }};
}

impl Crypto for Pen {
    fn answer(&self, command: &str, _: &str, _: &str) -> Result<String, String> {
        noted!(self, "answer {command}")
    }
    fn sign_message(&self, _: &str, _: &str) -> Result<String, String> {
        noted!(self, "sign_message")
    }
    fn show_message(&self, _: &str, _: &str) -> Result<ShownMessage, String> {
        noted!(self, "show_message")
    }
    fn wallet_address(
        &self,
        wallet: &str,
        _: u32,
        _: u32,
        _: &str,
    ) -> Result<Option<ShownAddress>, String> {
        noted!(self, "wallet_address {wallet}")
    }
    fn show_address(
        &self,
        command: &str,
        _: &str,
        _: &str,
    ) -> Result<Option<ShownAddress>, String> {
        noted!(self, "show_address {command}")
    }
    fn slip77(&self) -> Result<String, String> {
        noted!(self, "slip77")
    }
    fn check_wallet(&self, name: &str, _: &str) -> Result<bool, String> {
        noted!(self, "check_wallet {name}")
    }
    fn add_wallet(&mut self, name: &str, _: &str) -> Result<(), String> {
        noted!(self, "add_wallet {name}")
    }
    fn rename_wallet(&mut self, from: &str, to: &str) {
        self.said(&format!("rename_wallet {from} {to}"));
    }
    fn remove_wallet(&mut self, name: &str) {
        self.said(&format!("remove_wallet {name}"));
    }
    fn generate(&mut self, words: usize) -> Result<String, String> {
        noted!(self, "generate {words}")
    }
    /// None, as the wallet of the recorded answers: the screen shows the recorded words.
    fn phrase(&self) -> Result<String, String> {
        self.said("phrase");
        Ok(String::new())
    }
    /// The pen takes a key as the recorded wallet does; it has none to answer with.
    fn load_mnemonic(&mut self, words: &str) -> Result<(), String> {
        self.said(&format!("load_mnemonic {words}"));
        Ok(())
    }
    fn set_passphrase(&mut self, passphrase: &str) -> Result<bool, String> {
        noted!(self, "set_passphrase {passphrase}")
    }
    fn mnemonic_is_valid(&self, words: &str) -> bool {
        self.said(&format!("mnemonic_is_valid {words}"));
        true
    }
    fn load_kept(&mut self, from: &str) -> Result<(), String> {
        noted!(self, "load_kept {from}")
    }
    fn unload(&mut self) {
        self.said("unload");
    }
    fn lock(&mut self) {
        self.said("lock");
    }
    fn unlock(&mut self) {
        self.said("unlock");
    }
    fn is_locked(&self) -> bool {
        false
    }
    fn review(&mut self, psbt: &str, _: &str) -> Result<Review, String> {
        noted!(self, "review {psbt}")
    }
    fn sign(&mut self, _: Sighash) -> Result<String, String> {
        noted!(self, "sign")
    }
    fn cancel(&mut self) {
        self.said("cancel");
    }
}

fn pen(pen: &Pen) -> impl Fn(&Spec) -> Box<dyn Crypto> + '_ {
    move |_| Box::new(pen.clone())
}

#[test]
fn nothing_is_asked_of_the_wallet_while_the_device_is_closed() {
    // not the words of an import, not a label, not a signature, not a derivation: the gate of
    // the model stands before every call of the wallet
    for place in CLOSED {
        let calls = Pen::default();
        let mut model = at(place, &pen(&calls), clock);
        calls.0.lock().unwrap().clear();
        assert!(model.host_closed(), "{}", slug(place));
        for (cmd, request) in commands(AN_ADDRESS) {
            let (screen, answer) = asked(&mut model, &request, go(cmd));
            assert_eq!(answer, REFUSAL, "{cmd} at {}", slug(place));
            assert_eq!(screen, None, "{cmd} at {}", slug(place));
            assert!(
                calls.calls().is_empty(),
                "{cmd} at {} asked the wallet: {:?}",
                slug(place),
                calls.calls()
            );
        }
    }
}

#[test]
fn a_request_still_open_is_over_when_the_next_one_arrives() {
    let calls = Pen::default();
    let mut model = at(Place::Unlocked, &pen(&calls), clock);
    // a request no wallet reads opens its screen and waits
    assert!(model.host_begin(OTHER_WORDS).is_some());
    assert!(model.in_host_request());
    assert_eq!(model.state, "mnemonic.imported");
    // the next request ends it: its words are gone with it, and no key came of them
    calls.0.lock().unwrap().clear();
    assert!(!model.host_begin("getlabel").is_some());
    assert!(!model.in_host_request());
    assert_eq!(model.str_var("import words"), "");
    assert!(
        !calls
            .calls()
            .iter()
            .any(|call| call.starts_with("load_mnemonic")),
        "{:?}",
        calls.calls()
    );
}
