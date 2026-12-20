//! The gate of the device towards its host, in every place of a session: closed from the start
//! until the PIN is set or entered, closed again by "Lock device", by the way to the export of
//! the key and by the way to another smartcard, opened by the PIN. The legacy disables its hosts meanwhile (`Host.enabled`,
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

/// Every command, asked one after the other of the device `model` is on.
fn ask_each(model: &mut Model) -> Vec<(&'static str, String, Option<String>)> {
    commands(AN_ADDRESS)
        .into_iter()
        .map(|(cmd, request)| {
            let state = model.state.clone();
            let screens = model.trace.len();
            let (screen, answer) = asked(model, &request, go(cmd));
            assert_eq!(model.state, state, "{cmd} moved the device from {state}");
            assert_eq!(
                model.trace.len(),
                screens,
                "{cmd} drew a screen over {state}"
            );
            assert!(!model.in_host_request(), "{cmd} left a request open");
            (cmd, answer, screen)
        })
        .collect()
}

/// What every command gets from the device `model` is on: the refusal, and nothing else. No
/// signature, no xpub, no fingerprint, no descriptor and no mnemonic leaves: the line of a
/// locked device is the whole of the answer, and no screen opens.
fn refused_everywhere(model: &mut Model) {
    assert!(
        model.host_closed(),
        "the device is not closed on {}",
        model.state
    );
    for (cmd, answer, screen) in ask_each(model) {
        assert_eq!(answer, REFUSAL, "{cmd} on a closed device");
        assert_eq!(screen, None, "{cmd} opened a screen on a closed device");
    }
}

#[test]
fn every_command_is_refused_while_the_device_is_closed_and_no_screen_opens() {
    for place in CLOSED {
        let mut model = at(place, &recorded, clock);
        refused_everywhere(&mut model);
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
    refused_everywhere(&mut model);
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
    refused_everywhere(&mut model);
    tap(&mut model, "OK");
    assert_eq!(model.state, "pin.enter");
    refused_everywhere(&mut model);
    pin(&mut model, PIN);
    assert_eq!(model.state, "menu.init");
    assert!(!model.host_closed());
}

#[test]
fn lock_device_closes_the_device_until_the_pin_is_entered_again() {
    let mut model = at(Place::Locked, &recorded, clock);
    refused_everywhere(&mut model);
    // a wrong PIN after the lock keeps it closed: on its alert, and on the PIN pad it comes
    // back to
    pin(&mut model, "0000");
    assert_eq!(model.state, "alert.pin_error");
    refused_everywhere(&mut model);
    tap(&mut model, "OK");
    assert_eq!(model.state, "pin.enter");
    refused_everywhere(&mut model);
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
    refused_everywhere(&mut model);
    pin(&mut model, PIN);
    assert_eq!(model.state, "mnemonic.export");
    assert!(!model.host_closed());
    // Cancel on the warning leaves the device as it was: nothing is locked (src/keystore/ram.py:368-372)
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
    refused_everywhere(&mut model);
}

#[test]
fn the_way_to_another_smartcard_closes_the_device_until_the_pin() {
    // the keystore of a card locks itself before it asks for the PIN of the card that is in
    // place: `lock`, `unlock`, `lock` again (src/keystore/memorycard.py:415-417)
    let mut model = at(Place::Unlocked, &recorded, clock);
    to_card_switch(&mut model);
    assert_eq!(model.state, "prompt.card_switch");
    // while the switch is asked about, nothing is closed
    assert!(!model.host_closed());
    tap(&mut model, "Cancel");
    assert_eq!(model.state, "storage.smartcard");
    assert!(!model.host_closed());
    assert_eq!(asked(&mut model, "fingerprint", "Confirm").1, FINGERPRINT);
    tap(&mut model, "Use a different card");
    tap(&mut model, "Confirm");
    assert_eq!(model.state, "pin.enter");
    refused_everywhere(&mut model);
    pin(&mut model, PIN);
    assert!(!model.host_closed());
    assert_eq!(asked(&mut model, "fingerprint", "Confirm").1, FINGERPRINT);
}

#[test]
fn a_wrong_old_pin_in_a_pin_change_locks_nothing() {
    // the legacy changes the PIN without locking anything (`change_pin`,
    // src/keystore/ram.py:351-365): a wrong old PIN brings its alert and then the PIN pad, and
    // the device, whose keystore is not locked, still answers its host there
    let mut model = at(Place::Unlocked, &recorded, clock);
    tap(&mut model, "Settings");
    tap(&mut model, "Device settings");
    tap(&mut model, "Change PIN code");
    assert_eq!(model.state, "pin.change.old");
    assert!(!model.host_closed());
    pin(&mut model, "0000");
    assert_eq!(model.state, "alert.pin_error");
    assert!(!model.host_closed());
    assert_eq!(asked(&mut model, "fingerprint", "Confirm").1, FINGERPRINT);
    tap(&mut model, "OK");
    assert_eq!(model.state, "pin.enter");
    assert!(!model.host_closed());
    assert_eq!(asked(&mut model, "fingerprint", "Confirm").1, FINGERPRINT);
}

#[test]
fn a_start_with_attempts_spent_shows_its_warning_with_the_device_closed() {
    // the warning of the attempts left comes with the boot (`boot` to
    // `alert.pin_attempts_warning` when a PIN is set and attempts were spent): no host of the
    // legacy is enabled at a boot
    let mut vars = std::collections::BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(true));
    vars.insert("pin".to_string(), Var::Str(PIN.into()));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    vars.insert("attempts_left".to_string(), Var::Int(9));
    let spec = Spec::load();
    let mut model = Model::with_crypto(spec, "boot", vars, clock(), recorded(&Spec::load()));
    assert_eq!(model.state, "alert.pin_attempts_warning");
    refused_everywhere(&mut model);
    tap(&mut model, "OK");
    assert_eq!(model.state, "pin.enter");
    refused_everywhere(&mut model);
}

/// The two lists are of a model that starts on the screen. A device that comes to
/// `alert.pin_error` and to `pin.enter` from a PIN change is unlocked and stays open: the test
/// `a_wrong_old_pin_in_a_pin_change_locks_nothing`.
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
fn the_device_is_closed_in_the_five_places_and_open_in_the_three_others() {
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

#[test]
fn the_device_is_not_locked_under_an_open_request() {
    // the popup of a request is modal: "Lock device" cannot be tapped under it, so no lock comes
    // while a request waits. What the user asks for once the request is over closes the device
    // as usual
    let mut model = at(Place::Unlocked, &recorded, clock);
    assert!(model.host_begin(SIGN).is_some());
    assert_eq!(model.state, "tx.confirm");
    assert!(
        model.act(&Action::Click("Lock device".into())).is_err(),
        "tapped under the popup"
    );
    assert_eq!(model.state, "tx.confirm");
    assert!(model.in_host_request());
    assert!(!model.host_closed());
    // the next request is not begun while the one that waits does: the user ends it
    assert!(!model.host_begin("getlabel").is_some());
    assert!(
        model.in_host_request(),
        "the request that waits is not over"
    );
    assert_eq!(model.state, "tx.confirm");
    tap(&mut model, "Cancel");
    assert!(!model.in_host_request());
    assert_eq!(model.state, "menu.main");
    tap(&mut model, "Lock device");
    assert!(model.host_closed());
    assert_eq!(asked(&mut model, "fingerprint", "Confirm").1, REFUSAL);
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
    fn sign(&mut self, _: Sighash, _: [u8; 32]) -> Result<String, String> {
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
        for (cmd, answer, screen) in ask_each(&mut model) {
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

/// A request no wallet reads opens its screen and waits. The next request does not end it:
/// it is refused and asks the wallet nothing. The user backs out of it: its words are gone
/// with it, and no key came of them.
#[test]
fn a_request_still_open_is_not_over_when_the_next_one_arrives() {
    let calls = Pen::default();
    let mut model = at(Place::Unlocked, &pen(&calls), clock);
    // a request no wallet reads opens its screen and waits
    assert!(model.host_begin(OTHER_WORDS).is_some());
    assert!(model.in_host_request());
    assert_eq!(model.state, "mnemonic.imported");
    // the next request is refused: the screen is the first's, and the wallet is asked nothing
    calls.0.lock().unwrap().clear();
    assert!(!model.host_begin("getlabel").is_some());
    assert_eq!(model.busy_answer(), Some(Model::BUSY));
    assert!(model.in_host_request());
    assert_eq!(model.state, "mnemonic.imported");
    assert!(calls.calls().is_empty(), "{:?}", calls.calls());
    // the user backs out of it: its words are gone with it, and no key came of them
    tap(&mut model, "Cancel");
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
