//! The model asks the seam of the keystore (`docs/research/2026-12-13-keystore-at-rest.md`,
//! section 4, the row S4): tests O and P of its section 3.2, the part of C, E and M that is
//! the model's, and the rules of the seam that no story reaches. Each test names the line of
//! the legacy it holds to (fa39eb7, the read-only oracle). Since slice S6-a of #338, the two
//! the erase adds at the level of the model: `!wipe` asks the keystore to erase its medium,
//! and the constructor of a board with a keystore and a source of random bytes.
//!
//! The keystores are `MemoryKeyStore`, the full logic of the flash over files in RAM on the
//! fixed bytes of the tests of #376, behind `Logged`, a stand-in of these tests alone that
//! writes down what the model asked (and never a byte of a PIN), and `Scripted`, a stand-in
//! of these tests alone that answers what a test says.
//!
//! The stories and every other test of the model run with `AbsentKeyStore`, the device of
//! today, where the variables stand for what the keystore would keep: none of them changes
//! (`stories.rs`, `session_authz.rs`, `no_byte_left.rs`).

use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};

use specte_model::{
    AbsentCard, AbsentKeyStore, Action, Attempt, Clock, Fallback, KeyStore, KeystoreError,
    MemoryKeyStore, Model, Opened, RandomBytes, Spec, StorageError, Var, VectorCrypto,
};

/// The test mnemonic of the repository.
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

struct FixedClock(u64);

impl Clock for FixedClock {
    fn now_ns(&mut self) -> u64 {
        self.0 += 1;
        self.0
    }
}

/// The fixed sequence of the tests of the keystore (`tests/keystore.rs`): byte `n` is `n`.
struct FixedSeq {
    offset: usize,
}

impl RandomBytes for FixedSeq {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        for b in bytes.iter_mut() {
            *b = (self.offset & 0xff) as u8;
            self.offset += 1;
        }
        true
    }
}

/// A stand-in of these tests alone: the keystore it wraps, asked as it is asked, and what it
/// was asked, in order. It writes the answer of each call and never its argument. Whether it
/// keeps nothing is what the one it wraps says (`keeps_nothing`): the model asks of it what it
/// would ask of that one.
struct Logged {
    inner: Box<dyn KeyStore>,
    said: Arc<Mutex<Vec<String>>>,
}

fn logged(inner: Box<dyn KeyStore>) -> (Box<dyn KeyStore>, Arc<Mutex<Vec<String>>>) {
    let said = Arc::new(Mutex::new(Vec::new()));
    (
        Box::new(Logged {
            inner,
            said: said.clone(),
        }),
        said,
    )
}

impl KeyStore for Logged {
    fn open(&mut self) -> Result<Opened, KeystoreError> {
        let answer = self.inner.open();
        self.said
            .lock()
            .unwrap()
            .push(format!("open -> {answer:?}"));
        answer
    }
    fn verify(&mut self, pin: &str) -> Result<Attempt, KeystoreError> {
        let answer = self.inner.verify(pin);
        self.said
            .lock()
            .unwrap()
            .push(format!("verify -> {answer:?}"));
        answer
    }
    fn set_pin(&mut self, new: &str) -> Result<(), KeystoreError> {
        let answer = self.inner.set_pin(new);
        self.said
            .lock()
            .unwrap()
            .push(format!("set_pin -> {answer:?}"));
        answer
    }
    fn change_pin(&mut self, old: &str, new: &str) -> Result<(), KeystoreError> {
        let answer = self.inner.change_pin(old, new);
        self.said
            .lock()
            .unwrap()
            .push(format!("change_pin -> {answer:?}"));
        answer
    }
    fn load_words(&mut self, name: &str) -> Result<zeroize::Zeroizing<String>, KeystoreError> {
        self.inner.load_words(name)
    }
    fn save_words(&mut self, name: &str, words: &str) -> Result<(), KeystoreError> {
        self.inner.save_words(name, words)
    }
    fn files(&mut self) -> Result<Vec<String>, KeystoreError> {
        self.inner.files()
    }
    fn remove(&mut self, name: &str) -> Result<(), KeystoreError> {
        self.inner.remove(name)
    }
    fn wipe(&mut self) -> Result<(), KeystoreError> {
        let answer = self.inner.wipe();
        self.said
            .lock()
            .unwrap()
            .push(format!("wipe -> {answer:?}"));
        answer
    }
    fn erase_media(&mut self) -> Result<(), KeystoreError> {
        let answer = self.inner.erase_media();
        self.said
            .lock()
            .unwrap()
            .push(format!("erase_media -> {answer:?}"));
        answer
    }
    fn keeps_nothing(&self) -> bool {
        self.inner.keeps_nothing()
    }
    fn lock(&mut self) {
        self.said.lock().unwrap().push("lock".into());
        self.inner.lock();
    }
    fn fallbacks(&self) -> Vec<Fallback> {
        self.inner.fallbacks()
    }
}

/// A stand-in of these tests alone: what it answers to each call, and what it was asked. Its
/// PIN is always refused until a test says otherwise: it keeps nothing.
#[derive(Clone)]
struct Scripted {
    open: Arc<Mutex<Result<Opened, KeystoreError>>>,
    verify: Arc<Mutex<Result<Attempt, KeystoreError>>>,
    set_pin: Arc<Mutex<Result<(), KeystoreError>>>,
    wipe: Arc<Mutex<Result<(), KeystoreError>>>,
    asked: Arc<Mutex<Vec<String>>>,
}

impl Scripted {
    fn refusing() -> (Box<dyn KeyStore>, Self) {
        let keystore = Self {
            open: Mutex::new(Err(unreadable())).into(),
            verify: Mutex::new(Err(unreadable())).into(),
            set_pin: Mutex::new(Err(unreadable())).into(),
            wipe: Mutex::new(Err(unreadable())).into(),
            asked: Mutex::new(Vec::new()).into(),
        };
        (Box::new(keystore.clone()), keystore)
    }

    fn said(&self) -> Vec<String> {
        self.asked.lock().unwrap().clone()
    }
}

/// The error of a card in use: the call was refused and nothing changed.
fn unreadable() -> KeystoreError {
    KeystoreError::Storage(StorageError::Busy)
}

impl KeyStore for Scripted {
    fn open(&mut self) -> Result<Opened, KeystoreError> {
        self.asked.lock().unwrap().push("open".into());
        self.open.lock().unwrap().clone()
    }
    fn verify(&mut self, _pin: &str) -> Result<Attempt, KeystoreError> {
        self.asked.lock().unwrap().push("verify".into());
        self.verify.lock().unwrap().clone()
    }
    fn set_pin(&mut self, _new: &str) -> Result<(), KeystoreError> {
        self.asked.lock().unwrap().push("set_pin".into());
        self.set_pin.lock().unwrap().clone()
    }
    fn change_pin(&mut self, _old: &str, _new: &str) -> Result<(), KeystoreError> {
        self.asked.lock().unwrap().push("change_pin".into());
        Err(unreadable())
    }
    fn load_words(&mut self, _name: &str) -> Result<zeroize::Zeroizing<String>, KeystoreError> {
        Err(KeystoreError::Absent)
    }
    fn save_words(&mut self, _name: &str, _words: &str) -> Result<(), KeystoreError> {
        Err(KeystoreError::Absent)
    }
    fn files(&mut self) -> Result<Vec<String>, KeystoreError> {
        Ok(Vec::new())
    }
    fn remove(&mut self, _name: &str) -> Result<(), KeystoreError> {
        Err(KeystoreError::Absent)
    }
    fn wipe(&mut self) -> Result<(), KeystoreError> {
        self.asked.lock().unwrap().push("wipe".into());
        self.wipe.lock().unwrap().clone()
    }
}

/// The variables the device starts with, as the firmware and the loopback give them.
fn booted_vars() -> BTreeMap<String, Var> {
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    vars
}

/// The model on `start`, with the keystore of the caller, the recorded answers for a wallet
/// and no card.
fn model_at(start: &str, vars: BTreeMap<String, Var>, keystore: Box<dyn KeyStore>) -> Model {
    let spec = Spec::load();
    let wallet = Box::new(VectorCrypto::new(&spec));
    Model::with_keystore(
        spec,
        start,
        vars,
        Box::new(FixedClock(0)),
        wallet,
        Box::new(AbsentCard::new()),
        keystore,
    )
}

fn tap(model: &mut Model, label: &str) {
    model
        .act(&Action::Click(label.into()))
        .unwrap_or_else(|refused| panic!("{label}: {refused}"));
}

fn pin(model: &mut Model, value: &str) -> specte_model::Snapshot {
    model
        .act(&Action::Pin(value.into()))
        .unwrap_or_else(|refused| panic!("the PIN was refused: {refused}"))
}

/// A fresh keystore in RAM.
fn fresh() -> Box<dyn KeyStore> {
    Box::new(MemoryKeyStore::new(FixedSeq { offset: 0 }))
}

/// A keystore with `pin` set and `spent` attempts spent of its ten: what the device keeps
/// over a power cycle after that many wrong entries.
fn locked_with(pin_value: &str, spent: u8) -> Box<dyn KeyStore> {
    let mut keystore = MemoryKeyStore::new(FixedSeq { offset: 0 });
    assert_eq!(keystore.open(), Ok(Opened::Fresh));
    keystore.set_pin(pin_value).expect("the PIN is set");
    for _ in 0..spent {
        assert!(
            matches!(keystore.verify("0000"), Ok(Attempt::Wrong { .. })),
            "a wrong PIN spends one attempt"
        );
    }
    keystore.lock();
    Box::new(keystore)
}

/// Whether a text holds a PIN in clear.
fn holds(text: &str, value: &str) -> bool {
    text.contains(value)
}

/// **O, `the_model_never_holds_the_pin`.** After `Action::Pin` no variable of the model and
/// nothing in `snapshot()` holds the PIN in clear: the PIN goes in by reference and is the
/// keystore's (`set_pin`, src/keystore/ram.py:289-294 `setup_pin` then `_set_pin`; the trait,
/// section 2.4 of the design). The keystore is asked once, where the two entries match
/// (src/keystore/ram.py:334-345).
#[test]
fn the_model_never_holds_the_pin() {
    let (keystore, said) = logged(fresh());
    let mut model = model_at("boot", booted_vars(), keystore);
    assert_eq!(
        model.state, "pin.setup.choose",
        "a fresh keystore asks for a PIN (src/keystore/ram.py:289-291)"
    );
    pin(&mut model, "1234");
    assert_eq!(model.state, "pin.setup.confirm");
    pin(&mut model, "1234");
    assert_eq!(model.state, "menu.init");
    assert!(
        !model.host_closed(),
        "the init menu enables the hosts (src/specter.py:243-247)"
    );
    assert_eq!(
        *said.lock().unwrap(),
        ["open -> Ok(Fresh)", "set_pin -> Ok(())"],
        "the PIN went to the keystore alone"
    );
    for name in model.vars.keys().collect::<Vec<_>>() {
        assert!(
            !holds(&model.str_var(name), "1234"),
            "the variable {name} holds the PIN"
        );
    }
    assert!(
        !holds(&format!("{:?}", model.snapshot()), "1234"),
        "the snapshot holds the PIN"
    );
    for shown in &model.trace {
        assert!(
            !holds(&format!("{shown:?}"), "1234"),
            "the trace holds the PIN"
        );
    }
    assert_eq!(
        model.vars.get("pin"),
        Some(&Var::Null),
        "`pin` is no longer written"
    );
    assert_eq!(
        model.vars.get("pin_tmp"),
        Some(&Var::Null),
        "the entry that confirmed the PIN is let go of"
    );
    for line in said.lock().unwrap().iter() {
        assert!(
            !holds(line, "1234"),
            "the journal of the stand-in holds the PIN"
        );
    }
}

/// **P, `spent_attempts_are_warned_of_once`.** A start on a keystore with 3 attempts left
/// shows "Warning!", "You only have 3 of 10 attempts / to enter correct PIN code!", then
/// "Enter your PIN code". After the right PIN the count is 10, and a start on that count
/// shows no warning (`_unlock` puts the count back, src/keystore/flash.py:135; the rows 0 to
/// 2 of the boot, spec/flows/core.json, `src/keystore/ram.py:278-297`).
#[test]
fn spent_attempts_are_warned_of_once() {
    let (keystore, _) = logged(locked_with("1234", 7));
    let mut model = model_at("boot", booted_vars(), keystore);
    assert_eq!(model.state, "alert.pin_attempts_warning");
    let shown = model.snapshot();
    assert_eq!(shown.title, "Warning!");
    assert_eq!(
        shown.message,
        "You only have 3 of 10 attempts\nto enter correct PIN code!"
    );
    assert_eq!(
        (
            model.vars.get("attempts_left"),
            model.vars.get("attempts_max")
        ),
        (Some(&Var::Int(3)), Some(&Var::Int(10)))
    );
    tap(&mut model, "OK");
    assert_eq!(model.state, "pin.enter");
    assert!(model.host_closed());
    pin(&mut model, "1234");
    assert!(!model.host_closed(), "the right PIN opens the device");
    assert_eq!(
        model.vars.get("attempts_left"),
        Some(&Var::Int(10)),
        "the right PIN puts the count back"
    );
    assert_eq!(
        model.vars.get("first_boot"),
        Some(&Var::Bool(false)),
        "the warning is of the first start alone"
    );
    // the count back at ten, a start shows the PIN screen and no warning
    let (keystore, _) = logged(locked_with("1234", 0));
    let model = model_at("boot", booted_vars(), keystore);
    assert_eq!(model.state, "pin.enter");
}

/// **C, the part that is the model's: `a_wrong_pin_spends_one_attempt_and_releases_nothing`.**
/// A wrong PIN gives the alert "PIN error", "Invalid PIN! / 9 of 10 attempts left...": the
/// count is the keystore's, spent before the PIN is looked at (src/keystore/flash.py:117-131).
/// The keystore is asked once per entry. Until the right PIN nothing is released: no request
/// of the host is answered or opens a screen, as on a locked device (src/specter.py:629-635).
#[test]
fn a_wrong_pin_spends_one_attempt_and_releases_nothing() {
    let (keystore, said) = logged(locked_with("1234", 0));
    let mut model = model_at("boot", booted_vars(), keystore);
    assert_eq!(
        model.state, "pin.enter",
        "a start on a keystore with a PIN asks for it (src/keystore/ram.py:297)"
    );
    said.lock().unwrap().clear();
    let shown = pin(&mut model, "0000");
    assert_eq!(
        (
            shown.state.as_str(),
            shown.title.as_str(),
            shown.message.as_str()
        ),
        (
            "alert.pin_error",
            "PIN error",
            "Invalid PIN!\n9 of 10 attempts left..."
        )
    );
    assert_eq!(
        *said.lock().unwrap(),
        ["verify -> Ok(Wrong { left: 9, max: 10 })"],
        "the entry asked the keystore once"
    );
    assert_eq!(model.vars.get("attempts_left"), Some(&Var::Int(9)));
    for shown in &model.trace {
        let text = format!("{shown:?}");
        for word in WORDS.split(' ').take(3) {
            assert!(!text.contains(word), "a word of a key in an event");
        }
    }
    tap(&mut model, "OK");
    assert_eq!(model.state, "pin.enter");
    assert!(model.host_closed(), "a wrong PIN leaves the device closed");
    for request in [
        "fingerprint".to_string(),
        "xpub m/84h/1h/0h".to_string(),
        "listwallets".to_string(),
        "getlabel".to_string(),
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
        assert_eq!(model.state, "pin.enter", "{request}");
    }
    assert_eq!(
        said.lock().unwrap().len(),
        1,
        "a request asks the keystore nothing"
    );
    // the count is what the keystore keeps: one more wrong entry
    pin(&mut model, "0000");
    assert_eq!(
        model.snapshot().message,
        "Invalid PIN!\n8 of 10 attempts left..."
    );
    assert_eq!(model.vars.get("attempts_left"), Some(&Var::Int(8)));
    tap(&mut model, "OK");
    // the right PIN ends the lock and puts the count back
    pin(&mut model, "1234");
    assert_eq!(model.state, "menu.init");
    assert!(!model.host_closed());
    assert_eq!(model.vars.get("attempts_left"), Some(&Var::Int(10)));
    assert_eq!(
        *said.lock().unwrap(),
        [
            "verify -> Ok(Wrong { left: 9, max: 10 })",
            "verify -> Ok(Wrong { left: 8, max: 10 })",
            "verify -> Ok(Verified)"
        ]
    );
    assert!(!model.host_closed(), "the host is answered from here");
    model.host_begin("fingerprint");
    assert_ne!(
        model.host_result.as_deref(),
        Some("error: Device is locked")
    );
}

/// **E, the part that is the model's: `the_tenth_wrong_pin_erases_the_keystore`.** The tenth
/// wrong PIN shows the critical alert. OK gives "Choose your PIN code": the keystore is wiped
/// before the row that starts the device over (src/specter.py:133-136 `handle_exception`),
/// and read again as at a boot, so a PIN can be set (src/keystore/flash.py:120-122).
#[test]
fn the_tenth_wrong_pin_erases_the_keystore_and_the_device_starts_as_new() {
    let (keystore, said) = logged(locked_with("1234", 0));
    let mut model = model_at("boot", booted_vars(), keystore);
    for left in (1..10).rev() {
        pin(&mut model, "0000");
        assert_eq!(model.state, "alert.pin_error");
        assert_eq!(
            model.vars.get("attempts_left"),
            Some(&Var::Int(left as i64)),
            "{left} left"
        );
        tap(&mut model, "OK");
        assert_eq!(model.state, "pin.enter");
    }
    let last = pin(&mut model, "0000");
    assert_eq!(last.state, "alert.critical_wipe");
    assert!(model.host_closed());
    assert_eq!(
        model.vars.get("pin_set"),
        Some(&Var::Bool(true)),
        "the alert alone wipes nothing"
    );
    said.lock().unwrap().clear();
    tap(&mut model, "OK");
    assert_eq!(model.state, "pin.setup.choose");
    assert_eq!(model.vars.get("pin_set"), Some(&Var::Bool(false)));
    assert_eq!(model.vars.get("attempts_left"), Some(&Var::Int(10)));
    assert!(
        model.host_closed(),
        "closed to its host as at its first start (src/hosts/core.py:44)"
    );
    assert!(model.host_begin("fingerprint").is_none());
    // the keystore was wiped, then read again: a PIN can be set
    pin(&mut model, "4321");
    pin(&mut model, "4321");
    assert_eq!(model.state, "menu.init");
    assert_eq!(
        *said.lock().unwrap(),
        ["wipe -> Ok(())", "open -> Ok(Fresh)", "set_pin -> Ok(())"]
    );
}

/// **S6-a of #338, `!wipe` reaches the keystore.** `Model::wipe_keystore` asks the keystore at
/// rest to erase its medium, and nothing else: `erase_media`, the factory reset of the console
/// (`platform.wipe`, src/platform.py:360-387: the files deleted, the internal flash written
/// over, and the board restarted; the session starts the device over after it). A keystore
/// that keeps nothing is asked nothing: there is nothing to erase, and the model answers `Ok`.
#[test]
fn the_wipe_of_the_console_asks_the_keystore_to_erase_and_nothing_else() {
    let (keystore, said) = logged(locked_with("1234", 0));
    let mut model = model_at("boot", booted_vars(), keystore);
    said.lock().unwrap().clear();
    assert_eq!(model.wipe_keystore(), Ok(()));
    assert_eq!(*said.lock().unwrap(), ["erase_media -> Ok(())"]);

    let (keystore, said) = logged(Box::new(AbsentKeyStore::new()));
    let mut model = model_at("boot", booted_vars(), keystore);
    said.lock().unwrap().clear();
    assert_eq!(model.wipe_keystore(), Ok(()));
    assert!(
        said.lock().unwrap().is_empty(),
        "a keystore that keeps nothing is asked nothing: {:?}",
        said.lock().unwrap()
    );
}

/// **S6-a of #338, the constructor of a board that has both.**
/// `Model::with_keystore_and_random_bytes` gives the model a keystore at rest and a source of
/// random bytes, each as the constructor of it alone does: the pad is shuffled from the
/// source, in the order `Model::with_random_bytes` gives with the same bytes; and the
/// keystore is read before the first screen is entered, as with `Model::with_keystore`: a
/// start on a keystore with a PIN comes up on `pin.enter`.
#[test]
fn a_model_with_a_keystore_and_a_source_of_random_bytes_shows_what_both_give() {
    let vars = booted_vars();
    let keys = |model: &Model| {
        model
            .snapshot()
            .buttons
            .into_iter()
            .map(|button| button.text)
            .collect::<Vec<String>>()
    };

    let with_the_source_alone = {
        let spec = Spec::load();
        let crypto = Box::new(VectorCrypto::new(&spec));
        Model::with_random_bytes(
            spec,
            "pin.setup.choose",
            vars.clone(),
            Box::new(FixedClock(0)),
            crypto,
            Box::new(AbsentCard::new()),
            Box::new(FixedSeq { offset: 0 }),
        )
    };
    let with_both = {
        let spec = Spec::load();
        let crypto = Box::new(VectorCrypto::new(&spec));
        Model::with_keystore_and_random_bytes(
            spec,
            "pin.setup.choose",
            vars.clone(),
            Box::new(FixedClock(0)),
            crypto,
            Box::new(AbsentCard::new()),
            Box::new(AbsentKeyStore::new()),
            Box::new(FixedSeq { offset: 0 }),
        )
    };
    assert_eq!(with_both.state, "pin.setup.choose");
    assert_eq!(
        keys(&with_both),
        keys(&with_the_source_alone),
        "the pad comes from the source given"
    );

    let with_a_keystore = {
        let spec = Spec::load();
        let crypto = Box::new(VectorCrypto::new(&spec));
        Model::with_keystore_and_random_bytes(
            spec,
            "boot",
            vars,
            Box::new(FixedClock(0)),
            crypto,
            Box::new(AbsentCard::new()),
            locked_with("1234", 0),
            Box::new(FixedSeq { offset: 0 }),
        )
    };
    assert_eq!(with_a_keystore.state, "pin.enter");
    assert_eq!(
        with_a_keystore.vars.get("pin_set"),
        Some(&Var::Bool(true)),
        "the keystore was read before the first screen"
    );
    assert!(
        with_a_keystore.host_closed(),
        "closed to its host until the PIN"
    );
}

/// **M, the part that is the model's: `the_wallet_is_asked_nothing_before_the_pin`.** A
/// start on a keystore with a PIN: no request of the host is answered and no screen of a
/// request opens, a frame of the camera is not taken, and nothing is asked of the wallet or
/// of the card, before the right PIN (the hosts are enabled from the menus of a device
/// unlocked, src/specter.py:334-338).
#[test]
fn the_host_the_camera_and_the_wallet_are_asked_nothing_before_the_pin() {
    let (keystore, said) = logged(locked_with("1234", 0));
    let mut model = model_at("boot", booted_vars(), keystore);
    let asked = model.fallbacks().len();
    for request in ["fingerprint", "sign cHNiP2dUMAQ="] {
        assert!(model.host_begin(request).is_none(), "{request}");
        assert_eq!(
            model.host_result.as_deref(),
            Some("error: Device is locked"),
            "{request}"
        );
        assert!(!model.in_host_request());
    }
    let _ = model.scan_frame("UR:BYTES/1-1/LF");
    assert_eq!(model.state, "pin.enter", "no screen of a request opened");
    assert_eq!(
        model.fallbacks().len(),
        asked,
        "nothing was asked for the key"
    );
    pin(&mut model, "0000");
    tap(&mut model, "OK");
    assert_eq!(
        model.fallbacks().len(),
        asked,
        "a wrong PIN asks nothing for the key"
    );
    assert_eq!(
        said.lock().unwrap().len(),
        2,
        "the keystore alone was asked"
    );
    pin(&mut model, "1234");
    assert!(!model.host_closed(), "the host is answered from here");
    model.host_begin("fingerprint");
    assert_ne!(
        model.host_result.as_deref(),
        Some("error: Device is locked")
    );
    assert!(
        model.fallbacks().len() > asked,
        "the recorded wallet was asked for the key"
    );
}

/// A keystore that cannot be read at the start is a device that waits for its PIN, closed to
/// its host: never a start without the PIN (section 3.1, T3). The entry that follows is
/// refused, and changes nothing.
#[test]
fn a_keystore_that_cannot_be_read_is_a_device_closed_on_its_pin() {
    let (keystore, scripted) = Scripted::refusing();
    let mut model = model_at("boot", booted_vars(), keystore);
    assert_eq!(model.state, "pin.enter");
    assert_eq!(model.vars.get("pin_set"), Some(&Var::Bool(true)));
    assert!(model.host_closed());
    assert!(model.host_begin("fingerprint").is_none());
    assert!(
        model.act(&Action::Pin("1234".into())).is_err(),
        "the entry is refused"
    );
    assert_eq!(model.state, "pin.enter");
    assert_eq!(
        model.vars.get("attempts_left"),
        Some(&Var::Int(10)),
        "no attempt is counted by the model"
    );
    assert_eq!(scripted.said(), ["open", "verify"]);
    assert!(model.host_closed());
}

/// A keystore that refuses the PIN set leaves the device closed on its PIN screens, with
/// nothing set: a success screen never stands for a PIN that was not kept (section 2.4).
/// What the keystore accepts later goes through.
#[test]
fn a_refused_pin_set_leaves_the_device_closed_with_nothing_set() {
    let (keystore, scripted) = Scripted::refusing();
    *scripted.open.lock().unwrap() = Ok(Opened::Fresh);
    let mut model = model_at("boot", booted_vars(), keystore);
    assert_eq!(model.state, "pin.setup.choose");
    pin(&mut model, "1234");
    assert_eq!(model.state, "pin.setup.confirm");
    assert!(
        model.act(&Action::Pin("1234".into())).is_err(),
        "the keystore refused: the entry is refused"
    );
    assert_eq!(model.state, "pin.setup.confirm");
    assert_eq!(model.vars.get("pin_set"), Some(&Var::Bool(false)));
    assert!(model.host_closed());
    assert!(model.host_begin("fingerprint").is_none());
    assert_eq!(
        model.vars.get("pin"),
        Some(&Var::Null),
        "the PIN is not the variable's"
    );
    assert_eq!(scripted.said(), ["open", "set_pin"]);
    // the keystore answers from here
    *scripted.set_pin.lock().unwrap() = Ok(());
    *scripted.verify.lock().unwrap() = Ok(Attempt::Verified);
    pin(&mut model, "1234");
    assert_eq!(model.state, "menu.init");
    assert!(!model.host_closed());
    assert_eq!(scripted.said(), ["open", "set_pin", "set_pin"]);
}

/// A keystore that refuses the wipe changes nothing: no screen says the device is clean
/// while its keystore keeps what it kept (section 3.1, T9). What it accepts later goes
/// through, and the device reads it again as at a boot.
#[test]
fn a_refused_wipe_changes_nothing() {
    let (keystore, scripted) = Scripted::refusing();
    *scripted.open.lock().unwrap() = Ok(Opened::Locked {
        left: 10,
        max: 10,
        files: Vec::new(),
    });
    let mut model = model_at("prompt.wipe", booted_vars(), keystore);
    assert!(
        model.act(&Action::Click("Confirm".into())).is_err(),
        "the keystore refused: the Confirm is refused"
    );
    assert_eq!(model.state, "prompt.wipe");
    assert_eq!(model.vars.get("pin_set"), Some(&Var::Bool(true)));
    assert_eq!(model.vars.get("first_boot"), Some(&Var::Bool(true)));
    assert_eq!(scripted.said(), ["open", "wipe"]);
    // the keystore answers from here
    *scripted.wipe.lock().unwrap() = Ok(());
    *scripted.open.lock().unwrap() = Ok(Opened::Fresh);
    tap(&mut model, "Confirm");
    assert_eq!(model.state, "pin.setup.choose");
    assert_eq!(model.vars.get("pin_set"), Some(&Var::Bool(false)));
    assert!(model.host_closed());
    assert_eq!(scripted.said(), ["open", "wipe", "wipe", "open"]);
}

/// The change of a PIN asks the old one, spending an attempt when it is wrong
/// (`change_pin`, src/keystore/ram.py:351-365; `_unlock`, flash.py:109-131), then sets the
/// new one in the keystore when the two entries match (ram.py:334-345). From then the new
/// PIN opens the device and the old one does not.
#[test]
fn a_change_of_the_pin_asks_the_old_one_and_sets_the_new_one() {
    let (keystore, said) = logged(locked_with("1234", 0));
    let mut model = model_at("settings.device", booted_vars(), keystore);
    model.stack.push("menu.init".into());
    said.lock().unwrap().clear();
    tap(&mut model, "Change PIN code");
    assert_eq!(model.state, "pin.change.old");
    // a wrong old PIN spends an attempt
    pin(&mut model, "0000");
    assert_eq!(model.state, "alert.pin_error");
    assert_eq!(
        model.snapshot().message,
        "Invalid PIN!\n9 of 10 attempts left..."
    );
    assert_eq!(
        *said.lock().unwrap(),
        ["verify -> Ok(Wrong { left: 9, max: 10 })"]
    );
    tap(&mut model, "OK");
    assert_eq!(
        model.state, "pin.enter",
        "as the legacy asks for the PIN again while it is locked (ram.py:296-300)"
    );
    pin(&mut model, "1234");
    assert_eq!(model.state, "settings.device");
    said.lock().unwrap().clear();
    tap(&mut model, "Change PIN code");
    assert_eq!(model.state, "pin.change.old");
    pin(&mut model, "1234");
    assert_eq!(model.state, "pin.setup.choose");
    pin(&mut model, "4321");
    assert_eq!(model.state, "pin.setup.confirm");
    assert_eq!(
        *said.lock().unwrap(),
        ["verify -> Ok(Verified)"],
        "the new PIN is not the keystore's yet"
    );
    pin(&mut model, "4321");
    assert_eq!(model.state, "alert.pin_changed");
    assert_eq!(
        *said.lock().unwrap(),
        ["verify -> Ok(Verified)", "change_pin -> Ok(())"]
    );
    for name in model.vars.keys().collect::<Vec<_>>() {
        let value = model.str_var(name);
        assert!(
            !holds(&value, "1234") && !holds(&value, "4321"),
            "the variable {name} holds a PIN"
        );
    }
    tap(&mut model, "OK");
    assert_eq!(
        model.state, "menu.init",
        "to the caller menu (src/specter.py:608-610)"
    );
    // the new PIN opens the device; the old one does not
    tap(&mut model, "Generate new key");
    tap(&mut model, "Done");
    assert_eq!(model.state, "menu.main");
    tap(&mut model, "Lock device");
    assert_eq!(model.state, "pin.enter");
    pin(&mut model, "1234");
    assert_eq!(model.state, "alert.pin_error", "the old PIN is not the PIN");
    tap(&mut model, "OK");
    pin(&mut model, "4321");
    assert_eq!(model.state, "menu.main");
}

/// The rows that start the device over read the keystore again as at a boot: the Confirm of
/// the wipe wipes first and finds a fresh keystore (src/specter.py:599-606), and the reboot
/// finds the keystore and its count as they were kept (src/specter.py:592-597).
#[test]
fn the_wipe_and_the_reboot_read_the_keystore_again() {
    let (keystore, said) = logged(locked_with("1234", 2));
    let mut model = model_at("prompt.wipe", booted_vars(), keystore);
    said.lock().unwrap().clear();
    tap(&mut model, "Confirm");
    assert_eq!(model.state, "pin.setup.choose");
    assert_eq!(
        *said.lock().unwrap(),
        ["wipe -> Ok(())", "open -> Ok(Fresh)"]
    );
    assert_eq!(model.vars.get("pin_set"), Some(&Var::Bool(false)));
    assert!(model.host_closed());
    let (keystore, said) = logged(locked_with("1234", 2));
    let mut model = model_at("prompt.reboot", booted_vars(), keystore);
    said.lock().unwrap().clear();
    tap(&mut model, "Confirm");
    assert_eq!(model.state, "pin.enter");
    assert_eq!(
        *said.lock().unwrap(),
        ["open -> Ok(Locked { left: 8, max: 10, files: [] })"]
    );
    assert_eq!(model.vars.get("attempts_left"), Some(&Var::Int(8)));
    assert!(model.host_closed());
}
