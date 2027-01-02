//! A key at rest on the flash of the board (#338, step c: the row S7 of
//! `docs/research/2026-12-13-keystore-at-rest.md`, section 4). The model asks the keystore
//! for the save, the load and the delete of a key as the legacy's `FlashKeyStore` does them
//! (`save_mnemonic`, src/keystore/flash.py:216-243; `load_mnemonic`, :254-268;
//! `delete_mnemonic`, :294-306; fa39eb7, the read-only oracle): tests Q, Q7, Q10, G, J and
//! K of section 3.2, through the screens.
//!
//! The flash is a `MemoryCard` behind a handle the test keeps: the keystore of a start
//! opens the files the start before left, and the test reads and touches them between the
//! two, never through the code under test. The wallet is a stand-in of these tests alone:
//! the recorded answers of the spec for the host, and the words the model handed it when
//! the model asks for the phrase of the key. It notes what the model asked of it about a
//! key, and never a word of them.

use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};

use specte_model::{
    AbsentCard, Action, Attempt, Clock, Crypto, Entry, Fallback, FlashKeyStore, KeyStore,
    KeystoreError, MemoryCard, Model, Opened, RandomBytes, Review, ShownAddress, ShownMessage,
    ShownXpub, Sighash, Spec, Storage, StorageError, Var, VectorCrypto,
};

/// The test mnemonic of the repository.
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const PIN: &str = "1234";
const DONE: &str = "\u{F00C} Done";
const BACK: &str = "\u{F053} Back";
const STORAGE: &str = "Flash & SD card storage";
/// A name for a key that is no word of the mnemonic it keeps.
const KEY: &str = "Vault";

const LEGACY_SECRET: &[u8] = include_bytes!("keystore-of-the-legacy/keystore/secret");
const LEGACY_PIN: &[u8] = include_bytes!("keystore-of-the-legacy/keystore/pin");
const LEGACY_ENC_SECRET: &[u8] = include_bytes!("keystore-of-the-legacy/keystore/enc_secret");
const LEGACY_KEY_FILE: &[u8] = include_bytes!("keystore-of-the-legacy/keystore/reckless.abandon");

struct FixedClock;

impl Clock for FixedClock {
    fn now_ns(&mut self) -> u64 {
        1
    }
}

/// The fixed sequence of the golden files of the legacy (`tests/keystore.rs`): byte `n` is
/// `n` from `offset`.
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

/// The flash of the board as files in RAM, behind a handle more than one keystore opens:
/// the keystore of a start finds what the start before left.
#[derive(Clone, Default)]
struct Flash(Arc<Mutex<MemoryCard>>);

impl Storage for Flash {
    fn present(&mut self) -> bool {
        Storage::present(&mut *self.0.lock().unwrap())
    }
    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        Storage::list(&mut *self.0.lock().unwrap())
    }
    fn list_dir(&mut self, path: &str) -> Result<Vec<Entry>, StorageError> {
        Storage::list_dir(&mut *self.0.lock().unwrap(), path)
    }
    fn exists(&mut self, name: &str) -> Result<bool, StorageError> {
        Storage::exists(&mut *self.0.lock().unwrap(), name)
    }
    fn read(&mut self, name: &str) -> Result<Vec<u8>, StorageError> {
        Storage::read(&mut *self.0.lock().unwrap(), name)
    }
    fn write(&mut self, name: &str, data: &[u8]) -> Result<(), StorageError> {
        Storage::write(&mut *self.0.lock().unwrap(), name, data)
    }
    fn remove(&mut self, name: &str) -> Result<(), StorageError> {
        Storage::remove(&mut *self.0.lock().unwrap(), name)
    }
}

impl Flash {
    /// The names under the folder of the keystore, in the order of the card.
    fn names(&self) -> Vec<String> {
        self.0
            .lock()
            .unwrap()
            .list_dir("keystore")
            .expect("the folder of the keystore")
            .into_iter()
            .map(|entry| entry.name)
            .collect()
    }

    fn bytes(&self, name: &str) -> Vec<u8> {
        self.0
            .lock()
            .unwrap()
            .read(name)
            .unwrap_or_else(|refused| panic!("{name}: {refused}"))
    }

    fn write(&self, name: &str, data: &[u8]) {
        self.0.lock().unwrap().write(name, data).expect("written");
    }
}

/// What the model asked of the wallet about a key: one line per call, and never a word of
/// the key.
type Said = Arc<Mutex<Vec<&'static str>>>;

/// A stand-in of these tests alone: the recorded answers of the spec for the host, and a
/// key that is the words the model handed it last; the model is answered the words when it
/// asks for the phrase of its key, and nothing where it has none.
struct Wallet {
    recorded: VectorCrypto,
    key: Option<String>,
    said: Said,
}

impl Wallet {
    fn asked(&self, what: &'static str) {
        self.said.lock().unwrap().push(what);
    }
}

impl Crypto for Wallet {
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        self.recorded.answer(command, args, network)
    }
    fn sign_message(&self, request: &str, network: &str) -> Result<String, String> {
        self.recorded.sign_message(request, network)
    }
    fn show_message(&self, request: &str, network: &str) -> Result<ShownMessage, String> {
        self.recorded.show_message(request, network)
    }
    fn wallet_address(
        &self,
        wallet: &str,
        index: u32,
        branch: u32,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.recorded.wallet_address(wallet, index, branch, network)
    }
    fn show_address(
        &self,
        command: &str,
        args: &str,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.recorded.show_address(command, args, network)
    }
    fn slip77(&self) -> Result<String, String> {
        self.recorded.slip77()
    }
    fn check_wallet(&self, name: &str, descriptor: &str) -> Result<bool, String> {
        self.recorded.check_wallet(name, descriptor)
    }
    fn add_wallet(&mut self, name: &str, descriptor: &str) -> Result<(), String> {
        self.recorded.add_wallet(name, descriptor)
    }
    fn rename_wallet(&mut self, from: &str, to: &str) {
        self.recorded.rename_wallet(from, to)
    }
    fn remove_wallet(&mut self, name: &str) {
        self.recorded.remove_wallet(name)
    }
    fn generate(&mut self, words: usize) -> Result<String, String> {
        self.recorded.generate(words)
    }
    fn phrase(&self) -> Result<String, String> {
        self.asked("phrase");
        match &self.key {
            Some(words) => Ok(words.clone()),
            None => Err(String::from("error: Device is locked")),
        }
    }
    fn load_mnemonic(&mut self, words: &str) -> Result<(), String> {
        self.asked(if words == WORDS {
            "the test mnemonic"
        } else {
            "other words"
        });
        self.recorded.load_mnemonic(words)?;
        self.key = Some(words.to_string());
        Ok(())
    }
    fn set_passphrase(&mut self, passphrase: &str) -> Result<bool, String> {
        self.recorded.set_passphrase(passphrase)
    }
    fn mnemonic_is_valid(&self, words: &str) -> bool {
        self.recorded.mnemonic_is_valid(words)
    }
    fn load_kept(&mut self, _from: &str) -> Result<(), String> {
        self.asked("load_kept");
        Err(String::from(
            "error: No storage on this device: load the key from words",
        ))
    }
    fn unload(&mut self) {
        self.asked("unload");
        self.key = None;
        self.recorded.unload()
    }
    fn lock(&mut self) {
        self.recorded.lock()
    }
    fn unlock(&mut self) {
        self.recorded.unlock()
    }
    fn is_locked(&self) -> bool {
        self.recorded.is_locked()
    }
    fn review(&mut self, psbt: &str, network: &str) -> Result<Review, String> {
        self.recorded.review(psbt, network)
    }
    fn sign(&mut self, sighash: Sighash, confirmed: [u8; 32]) -> Result<String, String> {
        self.recorded.sign(sighash, confirmed)
    }
    fn xpub_export(&self, derivation: &str, network: &str) -> Result<Option<ShownXpub>, String> {
        self.recorded.xpub_export(derivation, network)
    }
    fn fallbacks(&self) -> Vec<Fallback> {
        self.recorded.fallbacks()
    }
    fn fallback_count(&self) -> usize {
        self.recorded.fallback_count()
    }
    fn cancel(&mut self) {
        self.recorded.cancel()
    }
}

/// A stand-in of these tests alone: the keystore it wraps, refusing the save, the delete or
/// the list as the test says, as a flash that fails does.
struct Faulty {
    inner: Box<dyn KeyStore>,
    save: bool,
    remove: bool,
    files: bool,
}

fn fails() -> KeystoreError {
    KeystoreError::Storage(StorageError::Busy)
}

impl KeyStore for Faulty {
    fn open(&mut self) -> Result<Opened, KeystoreError> {
        self.inner.open()
    }
    fn verify(&mut self, pin: &str) -> Result<Attempt, KeystoreError> {
        self.inner.verify(pin)
    }
    fn set_pin(&mut self, new: &str) -> Result<(), KeystoreError> {
        self.inner.set_pin(new)
    }
    fn change_pin(&mut self, old: &str, new: &str) -> Result<(), KeystoreError> {
        self.inner.change_pin(old, new)
    }
    fn load_words(&mut self, name: &str) -> Result<zeroize::Zeroizing<String>, KeystoreError> {
        self.inner.load_words(name)
    }
    fn save_words(&mut self, name: &str, words: &str) -> Result<(), KeystoreError> {
        if self.save {
            return Err(fails());
        }
        self.inner.save_words(name, words)
    }
    fn files(&mut self) -> Result<Vec<String>, KeystoreError> {
        if self.files {
            return Err(fails());
        }
        self.inner.files()
    }
    fn remove(&mut self, name: &str) -> Result<(), KeystoreError> {
        if self.remove {
            return Err(fails());
        }
        self.inner.remove(name)
    }
    fn wipe(&mut self) -> Result<(), KeystoreError> {
        self.inner.wipe()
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

/// A device starting on `state` with the keystore of the caller, the recorded answers for a
/// wallet and no card. `key`: the wallet holds the test mnemonic.
fn model_with(state: &str, keystore: Box<dyn KeyStore>, key: bool) -> (Model, Said) {
    let spec = Spec::load();
    let said: Said = Arc::default();
    let wallet = Wallet {
        recorded: VectorCrypto::new(&spec),
        key: key.then(|| WORDS.to_string()),
        said: said.clone(),
    };
    let model = Model::with_keystore(
        spec,
        state,
        booted_vars(),
        Box::new(FixedClock),
        Box::new(wallet),
        Box::new(AbsentCard::new()),
        keystore,
    );
    (model, said)
}

/// A start on the flash: a keystore over the files the start before left, on the fixed
/// bytes from `offset`.
fn starting_from(state: &str, flash: &Flash, offset: usize) -> (Model, Said) {
    let keystore = FlashKeyStore::new(flash.clone(), FixedSeq { offset });
    model_with(state, Box::new(keystore), false)
}

fn starting(state: &str, flash: &Flash) -> (Model, Said) {
    starting_from(state, flash, 0xA0)
}

/// A keystore on the flash the test opened with the PIN, as the device holds it once the
/// PIN was given, with the calls the test says failing.
fn opened_with(flash: &Flash, save: bool, remove: bool, files: bool) -> Box<dyn KeyStore> {
    let mut inner = FlashKeyStore::new(flash.clone(), FixedSeq { offset: 0xA0 });
    inner.open().expect("opened");
    assert!(
        matches!(inner.verify(PIN), Ok(Attempt::Verified)),
        "the PIN opens it"
    );
    Box::new(Faulty {
        inner: Box::new(inner),
        save,
        remove,
        files,
    })
}

fn tap(model: &mut Model, label: &str) -> specte_model::Snapshot {
    model
        .act(&Action::Click(label.into()))
        .unwrap_or_else(|refused| panic!("{label}: {refused}"))
}

fn pin(model: &mut Model, value: &str) {
    model
        .act(&Action::Pin(value.into()))
        .unwrap_or_else(|refused| panic!("the PIN was refused: {refused}"));
}

/// The test mnemonic is recovered: the main menu.
fn recover(model: &mut Model) {
    tap(model, "Enter recovery phrase");
    model
        .act(&Action::Mnemonic(WORDS.into()))
        .expect("the words are typed");
    tap(model, DONE);
    assert_eq!(model.state, "menu.main");
}

/// The first start on an erased flash: the PIN is set, the test mnemonic is recovered.
fn first_start(model: &mut Model) {
    assert_eq!(model.state, "pin.setup.choose");
    pin(model, PIN);
    pin(model, PIN);
    assert_eq!(model.state, "menu.init");
    recover(model);
}

/// The menu of the storage of the flash, from the main menu.
fn to_the_storage(model: &mut Model) {
    tap(model, "Settings");
    tap(model, STORAGE);
    assert_eq!(model.state, "storage.flash");
}

/// `Save key`, `Internal flash`, and the name typed: the screen of the name.
fn to_the_name(model: &mut Model, name: &str) {
    tap(model, "Save key");
    tap(model, "Internal flash");
    assert_eq!(model.state, "storage.name");
    model.act(&Action::Text(name.into())).expect("typed");
}

/// The key is saved under `name`: the alert of the save, then the menu of the storage.
fn saved_as(model: &mut Model, name: &str) {
    to_the_name(model, name);
    assert_eq!(tap(model, DONE).state, "alert.key_stored");
    tap(model, "OK");
    assert_eq!(model.state, "storage.flash");
}

/// A start on the flash: the PIN is asked for where one is set, the test mnemonic is
/// recovered, and the device is on the menu of the storage.
fn unlocked_on_the_storage(flash: &Flash) -> (Model, Said) {
    let (mut model, said) = starting("boot", flash);
    match model.state.as_str() {
        "pin.setup.choose" => {
            pin(&mut model, PIN);
            pin(&mut model, PIN);
        }
        "pin.enter" => pin(&mut model, PIN),
        other => panic!("a start on {other}"),
    }
    assert_eq!(model.state, "menu.init");
    recover(&mut model);
    to_the_storage(&mut model);
    (model, said)
}

/// The list of the files of the keystore, as the model keeps it.
fn key_files(model: &Model) -> Vec<String> {
    match model.vars.get("key files") {
        Some(Var::List(files)) => files.clone(),
        held => panic!("the files of the keystore are not a list: {held:?}"),
    }
}

fn labels(model: &Model) -> Vec<String> {
    model.snapshot().labels
}

fn buttons(model: &Model) -> Vec<String> {
    model
        .snapshot()
        .buttons
        .into_iter()
        .map(|button| button.text)
        .collect()
}

/// No word of the key is in a variable of the model, on the screen, on a screen shown, or
/// in a line of the journal of the stand-ins (`INV.no-byte-left`). `about` is a word of
/// the prose of the screens, and the phrase whole is looked for with it. The recorded
/// answers of the spec name the first word of the test mnemonic (`first word`: the name
/// the legacy suggests for a seed, src/keystore/flash.py:223): a text that is one of them
/// is not the key's. So is the alert of a stored key, which says that name (`Name: %s`,
/// flash.py:342): the word there is the name of the key, not the key.
fn no_word_of_the_key(model: &Model) {
    let named = (model.str_var("seed name") == "abandon").then(|| String::from("Name: abandon"));
    let recorded: Vec<String> = Spec::load()
        .default_variables
        .values()
        .filter_map(|value| value.as_str().map(str::to_string))
        .collect();
    let mut texts: Vec<(String, String)> = Vec::new();
    for (name, value) in &model.vars {
        if let Var::Str(text) = value {
            texts.push((format!("the variable {name}"), text.clone()));
        } else if let Var::List(items) = value {
            for item in items {
                texts.push((format!("the variable {name}"), item.clone()));
            }
        }
    }
    for mut shown in std::iter::once(model.snapshot()).chain(model.trace.iter().cloned()) {
        // the row of suggestions of the recovery screen names the first four words of the list
        // for nothing typed (`lookup("", 4)`, src/gui/screens/mnemonic.py:248) — "abandon" among
        // them — and no word of the key: on that screen alone those keys are left out of what
        // is read here, as `without_the_suggestions` leaves them out of the device's line, so
        // that the same words on a later screen with a word list are not exempted in silence
        if shown.state == specte_model::keyboard::RECOVERING {
            let suggested = specte_model::keyboard::suggestions("");
            shown.keys.retain(|key| !suggested.contains(&key.as_str()));
        }
        texts.push((String::from("a screen"), format!("{shown:?}")));
    }
    for line in model.fallbacks() {
        texts.push((String::from("the journal"), format!("{line:?}")));
    }
    for (where_, text) in &texts {
        assert!(
            !text.contains(WORDS),
            "the words of the key are in {where_}: {text:?}"
        );
        if recorded.iter().any(|known| known == text) {
            continue;
        }
        let shown = named
            .as_ref()
            .filter(|name| text.contains(name.as_str()))
            .map_or(text.clone(), |name| text.replace(name.as_str(), "Name:"));
        assert!(
            !shown.contains("abandon"),
            "a word of the key is in {where_}: {text:?}"
        );
    }
}

/// **Q, through the screens.** The first start on an erased flash: the PIN is set, the test
/// mnemonic is recovered, and the key is saved under `abandon` (`save_mnemonic`,
/// src/keystore/flash.py:216-243). On the fixed bytes of the golden files the folder of the
/// keystore is the one the legacy wrote, file for file: the key file is sealed under
/// `enc_secret`, and no word of the key is in it in clear, nor anywhere in the model.
#[test]
fn a_key_saved_through_the_screens_is_the_file_the_legacy_wrote() {
    let flash = Flash::default();
    let (mut model, said) = starting_from("boot", &flash, 0);
    first_start(&mut model);
    to_the_storage(&mut model);
    said.lock().unwrap().clear();
    to_the_name(&mut model, "abandon");
    assert_eq!(tap(&mut model, DONE).state, "alert.key_stored");
    assert_eq!(
        *said.lock().unwrap(),
        ["phrase"],
        "the keystore had the words of the wallet, and nothing else was asked"
    );
    for (name, golden) in [
        ("secret", LEGACY_SECRET),
        ("pin", LEGACY_PIN),
        ("enc_secret", LEGACY_ENC_SECRET),
        ("reckless.abandon", LEGACY_KEY_FILE),
    ] {
        assert_eq!(flash.bytes(&format!("keystore/{name}")), golden, "{name}");
    }
    assert_eq!(key_files(&model), ["abandon"]);
    assert_eq!(model.vars.get("key_saved"), Some(&Var::Bool(true)));
    assert_eq!(model.snapshot().title, "Success!");
    no_word_of_the_key(&model);
    tap(&mut model, "OK");
    assert_eq!(model.state, "storage.flash");
}

/// **Q7: the PIN loads no key; the file chosen loads it.** After the start that saved
/// `Vault`, a start asks for the PIN, and the wallet has no key once it is given: the key
/// comes when the user chooses the file (`load_mnemonic`, src/specter.py:280-285), never at
/// `_unlock`. No word is typed, and the words go from the keystore to the wallet before the
/// alert that says the key is loaded. From the menu of the storage of the settings
/// (flash.py:344-346), over a key that is loaded, the same way: once per load, and
/// `load_kept` has no part in either.
#[test]
fn the_pin_loads_no_key_and_the_file_chosen_loads_it_with_no_word_typed() {
    let flash = Flash::default();
    let (mut model, _) = starting_from("boot", &flash, 0);
    first_start(&mut model);
    to_the_storage(&mut model);
    saved_as(&mut model, KEY);

    let (mut model, said) = starting("boot", &flash);
    assert_eq!(model.state, "pin.enter");
    assert_eq!(
        key_files(&model),
        [KEY],
        "the files are the keystore's at a start"
    );
    assert_eq!(model.vars.get("key_saved"), Some(&Var::Bool(true)));
    pin(&mut model, PIN);
    assert_eq!(model.state, "menu.init");
    assert!(
        said.lock().unwrap().is_empty(),
        "the PIN loaded no key: {:?}",
        said.lock().unwrap()
    );

    // from the init menu
    tap(&mut model, "Load key");
    assert_eq!(model.state, "storage.select_file");
    assert_eq!(buttons(&model), [KEY, "Cancel"]);
    assert!(
        said.lock().unwrap().is_empty(),
        "the list alone loads nothing"
    );
    tap(&mut model, KEY);
    assert_eq!(model.state, "alert.key_loaded");
    assert_eq!(
        *said.lock().unwrap(),
        ["the test mnemonic"],
        "the words of the file reached the wallet as the alert shows, and nothing else"
    );
    no_word_of_the_key(&model);
    tap(&mut model, "OK");
    assert_eq!(model.state, "menu.main");
    assert_eq!(
        *said.lock().unwrap(),
        ["the test mnemonic"],
        "once in all: `load_kept` has no part in it"
    );
    assert_eq!(model.vars.get("mnemonic_loaded"), Some(&Var::Bool(true)));
    assert_eq!(
        key_files(&model),
        [KEY],
        "a load leaves the files as they were"
    );
    no_word_of_the_key(&model);

    // from the menu of the storage of the settings, over the key that is loaded
    to_the_storage(&mut model);
    tap(&mut model, "Load key");
    assert_eq!(model.state, "storage.select_file");
    assert_eq!(buttons(&model), [KEY, "Cancel"]);
    assert_eq!(
        *said.lock().unwrap(),
        ["the test mnemonic"],
        "the list alone loads nothing"
    );
    tap(&mut model, KEY);
    assert_eq!(model.state, "alert.key_loaded_storage");
    assert_eq!(
        *said.lock().unwrap(),
        ["the test mnemonic", "the test mnemonic"],
        "the words of the file reached the wallet as the alert shows, once for this load"
    );
    tap(&mut model, "OK");
    assert_eq!(model.state, "settings");
    assert_eq!(
        *said.lock().unwrap(),
        ["the test mnemonic", "the test mnemonic"],
        "the OK of the alert loads nothing again"
    );
    assert_eq!(model.vars.get("mnemonic_loaded"), Some(&Var::Bool(true)));
    assert_eq!(key_files(&model), [KEY]);
    no_word_of_the_key(&model);
}

/// **The overwrite.** A name the keystore keeps already is asked about before anything is
/// written (`Prompt`, src/keystore/flash.py:229-238): whether the file is there is the
/// keystore's to say, not a variable of the model. Cancel leaves the file as it was;
/// Confirm writes over it, sealed anew, and the name is one file on the list. A name the
/// keystore does not keep is saved without a question, whatever a variable says.
#[test]
fn a_name_the_keystore_keeps_already_is_asked_about_and_nothing_is_written_over_in_silence() {
    let flash = Flash::default();
    let (mut model, _) = unlocked_on_the_storage(&flash);
    saved_as(&mut model, KEY);
    let path = format!("keystore/reckless.{KEY}");
    let first = flash.bytes(&path);
    assert!(
        !first.windows(8).any(|w| w == b"abandon"),
        "the file holds no word in clear"
    );

    // the variable says the file is not there: the keystore says it is, and the user is asked
    model.vars.insert("file_exists".into(), Var::Bool(false));
    to_the_name(&mut model, KEY);
    assert_eq!(tap(&mut model, DONE).state, "prompt.file_exists");
    tap(&mut model, "Cancel");
    assert_eq!(model.state, "storage.flash");
    assert_eq!(flash.bytes(&path), first, "Cancel wrote nothing");
    assert_eq!(key_files(&model), [KEY]);

    // Confirm: the file is written over, sealed anew, and there is one file under the name
    to_the_name(&mut model, KEY);
    tap(&mut model, DONE);
    assert_eq!(tap(&mut model, "Confirm").state, "alert.key_stored");
    let second = flash.bytes(&path);
    tap(&mut model, "OK");
    assert_eq!(model.state, "storage.flash");
    assert_eq!(second.len(), first.len());
    assert_ne!(second, first, "the file is written over, sealed anew");
    assert!(
        !second.windows(8).any(|w| w == b"abandon"),
        "the new file holds no word in clear"
    );
    assert_eq!(key_files(&model), [KEY], "one file under the name, not two");

    // the variable says a file is there, and the keystore keeps none under that name
    model.vars.insert("file_exists".into(), Var::Bool(true));
    to_the_name(&mut model, "Spare");
    assert_eq!(
        tap(&mut model, DONE).state,
        "alert.key_stored",
        "no question where the keystore keeps no such file"
    );
    tap(&mut model, "OK");
    assert_eq!(key_files(&model), ["Spare", KEY]);
    assert_eq!(
        flash.names(),
        [
            "enc_secret",
            "pin",
            "reckless.Spare",
            "reckless.Vault",
            "secret"
        ]
    );

    // nothing typed: the legacy takes no empty name (`min_length=1`, flash.py:315)
    to_the_name(&mut model, "");
    let shown = model.trace.len();
    let refused = model
        .act(&Action::Click(DONE.into()))
        .expect_err("an empty name is no name for a file");
    assert_eq!(model.state, "storage.name");
    assert_eq!(model.trace.len(), shown, "no alert was shown: {refused}");
    assert_eq!(
        flash.names(),
        [
            "enc_secret",
            "pin",
            "reckless.Spare",
            "reckless.Vault",
            "secret"
        ],
        "no file for no name"
    );
    tap(&mut model, BACK);
    assert_eq!(key_files(&model), ["Spare", KEY]);
}

/// **The delete takes the file off the flash.** The file chosen on the list is removed
/// before the alert says so (`delete_mnemonic`, src/keystore/flash.py:294-306), and a start
/// after finds it neither on the list nor under its name.
#[test]
fn the_key_deleted_is_off_the_flash_and_off_the_list_at_the_next_start() {
    let flash = Flash::default();
    let (mut model, _) = unlocked_on_the_storage(&flash);
    saved_as(&mut model, KEY);
    saved_as(&mut model, "Spare");

    tap(&mut model, "Delete key");
    assert_eq!(model.state, "storage.select_file");
    assert_eq!(
        buttons(&model),
        ["Spare", KEY, "Cancel"],
        "the names in the order of the sort of the legacy"
    );
    tap(&mut model, KEY);
    assert_eq!(model.state, "alert.key_deleted");
    assert_eq!(model.snapshot().message, "Your key is deleted.");
    assert_eq!(
        flash.names(),
        ["enc_secret", "pin", "reckless.Spare", "secret"],
        "the file chosen is gone, the other stays"
    );
    assert_eq!(key_files(&model), ["Spare"]);
    assert_eq!(model.vars.get("key_saved"), Some(&Var::Bool(true)));
    tap(&mut model, "OK");
    assert_eq!(model.state, "storage.flash");

    // the last one: nothing is saved from here
    tap(&mut model, "Delete key");
    tap(&mut model, "Spare");
    tap(&mut model, "OK");
    assert_eq!(flash.names(), ["enc_secret", "pin", "secret"]);
    assert_eq!(key_files(&model), Vec::<String>::new());
    assert_eq!(model.vars.get("key_saved"), Some(&Var::Bool(false)));

    let (mut model, _) = starting("boot", &flash);
    pin(&mut model, PIN);
    assert_eq!(
        key_files(&model),
        Vec::<String>::new(),
        "nothing to load at a start"
    );
    assert_eq!(model.vars.get("key_saved"), Some(&Var::Bool(false)));
    tap(&mut model, "Load key");
    assert_eq!(labels(&model), ["INTERNAL STORAGE", "NO FILES FOUND"]);
    assert_eq!(buttons(&model), ["Cancel"]);
}

/// **G, through the screens.** A bit flipped in the file of a key: the PIN is verified
/// all the same (the file is sealed under `enc_secret`, and nothing of the PIN is in it),
/// and choosing the file is refused before any alert, from the init menu and from the menu
/// of the storage: the screen stays on the list, no alert is shown, nothing is loaded, and
/// no word reaches the wallet (`load_mnemonic`, src/keystore/flash.py:254-268, fails
/// where the seal does not verify, src/helpers.py:76-90). The file beside it loads.
#[test]
fn a_key_file_that_was_touched_loads_nothing_and_shows_no_alert() {
    let flash = Flash::default();
    let (mut model, _) = unlocked_on_the_storage(&flash);
    saved_as(&mut model, KEY);
    saved_as(&mut model, "Spare");
    let path = format!("keystore/reckless.{KEY}");
    let mut touched = flash.bytes(&path);
    touched[20] ^= 0x01;
    flash.write(&path, &touched);

    let (mut model, said) = starting("boot", &flash);
    pin(&mut model, PIN);
    assert_eq!(
        model.state, "menu.init",
        "the PIN is verified: the key file is not the PIN's"
    );

    // from the init menu: refused, and the list stays
    tap(&mut model, "Load key");
    assert_eq!(model.state, "storage.select_file");
    let shown = model.trace.len();
    let refused = model
        .act(&Action::Click(KEY.into()))
        .expect_err("a file that was touched loads nothing");
    assert_eq!(
        model.state, "storage.select_file",
        "the screen stays on the list"
    );
    assert_eq!(model.trace.len(), shown, "no alert was shown: {refused}");
    assert!(
        said.lock().unwrap().is_empty(),
        "no word reached the wallet"
    );
    assert_eq!(model.vars.get("mnemonic_loaded"), Some(&Var::Bool(false)));

    // the file beside it loads
    tap(&mut model, "Spare");
    assert_eq!(model.state, "alert.key_loaded");
    assert_eq!(*said.lock().unwrap(), ["the test mnemonic"]);
    tap(&mut model, "OK");
    assert_eq!(model.state, "menu.main");

    // from the menu of the storage: refused the same way
    to_the_storage(&mut model);
    tap(&mut model, "Load key");
    assert_eq!(buttons(&model), ["Spare", KEY, "Cancel"]);
    let shown = model.trace.len();
    let refused = model
        .act(&Action::Click(KEY.into()))
        .expect_err("a file that was touched loads nothing over a key that is loaded");
    assert_eq!(
        model.state, "storage.select_file",
        "the screen stays on the list"
    );
    assert_eq!(model.trace.len(), shown, "no alert was shown: {refused}");
    assert_eq!(
        *said.lock().unwrap(),
        ["the test mnemonic"],
        "the wallet was handed nothing more"
    );
    assert_eq!(
        model.vars.get("mnemonic_loaded"),
        Some(&Var::Bool(true)),
        "the key that is loaded stays"
    );
    // the storage menu ends after any load attempt, a refused one too (flash.py:344-349)
    tap(&mut model, "Cancel");
    assert_eq!(model.state, "settings");
    assert_eq!(
        flash.bytes(&path),
        touched,
        "the file that was refused is as it was touched"
    );
}

/// **J, Q10: no PIN, no key on the flash.** A keystore without a PIN has no `enc_secret`
/// to seal with (`is_ready`, src/keystore/flash.py:100-107), and refuses the save: the
/// model refuses the Done, no alert of a save is shown, and no file is written.
#[test]
fn a_save_to_the_flash_without_a_pin_is_refused_and_writes_no_file() {
    let flash = Flash::default();
    let (mut model, _) = model_with(
        "menu.main",
        Box::new(FlashKeyStore::new(flash.clone(), FixedSeq { offset: 0 })),
        true,
    );
    assert_eq!(flash.names(), ["pin", "secret"], "a keystore without a PIN");
    assert_eq!(model.vars.get("pin_set"), Some(&Var::Bool(false)));
    model.vars.insert("mnemonic_loaded".into(), Var::Bool(true));
    to_the_storage(&mut model);
    to_the_name(&mut model, KEY);
    let shown = model.trace.len();
    let refused = model
        .act(&Action::Click(DONE.into()))
        .expect_err("no PIN: the keystore refuses the save");
    assert_eq!(model.state, "storage.name", "{refused}");
    assert_eq!(model.trace.len(), shown, "no alert was shown");
    assert_eq!(flash.names(), ["pin", "secret"], "no file was written");
    assert_eq!(key_files(&model), Vec::<String>::new());
    assert_eq!(model.vars.get("key_saved"), Some(&Var::Bool(false)));
    assert!(said_refuses(&refused, "pin"), "{refused}");
}

fn said_refuses(line: &str, word: &str) -> bool {
    line.to_ascii_lowercase().contains(word)
}

/// **K, with a key on the flash.** The wipe of the user takes the file of the key off with
/// the PIN and the device secrets (the wipe deletes everything under the folder,
/// src/platform.py:360-371), and the device that starts over has nothing to load.
#[test]
fn the_wipe_takes_the_key_off_the_flash() {
    let flash = Flash::default();
    let (mut model, said) = unlocked_on_the_storage(&flash);
    saved_as(&mut model, KEY);
    said.lock().unwrap().clear();
    tap(&mut model, BACK);
    tap(&mut model, "Device settings");
    tap(&mut model, "Wipe the device");
    tap(&mut model, "Confirm");
    assert_eq!(model.state, "pin.setup.choose");
    assert_eq!(
        flash.names(),
        ["pin", "secret"],
        "the file of the key went with the PIN and the secrets"
    );
    assert_eq!(*said.lock().unwrap(), ["unload"]);
    assert_eq!(key_files(&model), Vec::<String>::new());
    assert_eq!(model.vars.get("key_saved"), Some(&Var::Bool(false)));
    pin(&mut model, PIN);
    pin(&mut model, PIN);
    tap(&mut model, "Load key");
    assert_eq!(labels(&model), ["INTERNAL STORAGE", "NO FILES FOUND"]);
}

/// **A keystore that refuses refuses the row** (section 2.4 of the design): no alert of a
/// save or of a delete stands for what the keystore did not do, the screen does not
/// change, and the flash is as it was. A keystore that cannot say whether a file is there
/// is asked about as if it were: nothing is written over without the user's word.
#[test]
fn a_keystore_that_refuses_the_save_or_the_delete_refuses_the_row() {
    let flash = Flash::default();
    let (mut model, _) = unlocked_on_the_storage(&flash);
    saved_as(&mut model, KEY);
    let path = format!("keystore/reckless.{KEY}");
    let kept = flash.bytes(&path);
    let on_it = |save: bool, remove: bool, files: bool| {
        let (mut model, _) = model_with(
            "storage.flash",
            opened_with(&flash, save, remove, files),
            true,
        );
        model.vars.insert("mnemonic_loaded".into(), Var::Bool(true));
        model
    };

    // the save is refused: no file, no alert, the screen of the name stays
    let mut model = on_it(true, false, false);
    to_the_name(&mut model, "Spare");
    let refused = model
        .act(&Action::Click(DONE.into()))
        .expect_err("the keystore refused the save");
    assert_eq!(model.state, "storage.name", "{refused}");
    assert_eq!(
        flash.names(),
        ["enc_secret", "pin", "reckless.Vault", "secret"],
        "no file was written"
    );
    assert_eq!(key_files(&model), [KEY]);
    assert!(
        !model
            .trace
            .iter()
            .any(|shown| shown.state == "alert.key_stored"),
        "no alert of a save"
    );

    // the delete is refused: the file stays, no alert
    let mut model = on_it(false, true, false);
    tap(&mut model, "Delete key");
    let refused = model
        .act(&Action::Click(KEY.into()))
        .expect_err("the keystore refused the delete");
    assert_eq!(model.state, "storage.select_file", "{refused}");
    assert_eq!(flash.bytes(&path), kept);
    assert_eq!(key_files(&model), [KEY]);
    assert!(
        !model
            .trace
            .iter()
            .any(|shown| shown.state == "alert.key_deleted"),
        "no alert of a delete"
    );

    // the keystore cannot say whether the file is there: the user is asked, and Cancel
    // writes nothing
    let mut model = on_it(false, false, true);
    to_the_name(&mut model, KEY);
    assert_eq!(tap(&mut model, DONE).state, "prompt.file_exists");
    tap(&mut model, "Cancel");
    assert_eq!(flash.bytes(&path), kept);
    assert_eq!(key_files(&model), [KEY]);
}

/// With no keystore at rest the variables stand for what it would keep, as before S7: the
/// Done of the name is not refused, the list follows the name typed, and nothing of the
/// flash is asked.
#[test]
fn with_no_keystore_at_rest_the_screen_of_the_name_stands_as_it_did() {
    let mut vars = booted_vars();
    vars.insert("mnemonic_loaded".to_string(), Var::Bool(true));
    let mut model = Model::new(Spec::load(), "menu.main", vars);
    to_the_storage(&mut model);
    tap(&mut model, "Save key");
    tap(&mut model, "Internal flash");
    assert_eq!(
        model.act(&Action::Text(KEY.into())).expect("typed").state,
        "storage.name"
    );
    assert_eq!(tap(&mut model, DONE).state, "alert.key_stored");
    assert_eq!(
        model.vars.get("key files"),
        Some(&Var::List(vec![KEY.to_string()]))
    );
    assert_eq!(
        model
            .fallbacks()
            .iter()
            .filter(|line| line.asked == "keystore")
            .count(),
        0
    );
}
