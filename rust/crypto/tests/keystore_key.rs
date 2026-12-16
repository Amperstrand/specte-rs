//! A key at rest on the flash, with the real wallet (#338, step c: the row S7 of
//! `docs/research/2026-12-13-keystore-at-rest.md`, section 4). The words the wallet gives
//! are sealed into the file the legacy wrote (`save_mnemonic`, src/keystore/flash.py:216-243;
//! fa39eb7, the read-only oracle), and the file the keystore opens at the start after is
//! the key of the wallet again, by its fingerprint and its account key: the PIN alone
//! brings no key (Q7), and nothing goes through `load_kept`, which has no storage behind it
//! (`nothing_is_kept`).
//!
//! The flash is a `MemoryCard` behind a handle the test keeps, and the wallet is the real
//! one behind a handle too, that the test asks what the model did not.

use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};

use specte_crypto::RealCrypto;
use specte_model::{
    AbsentCard, Action, Crypto, Entry, FlashKeyStore, MemoryCard, Model, RandomBytes, Review,
    ShownAddress, ShownMessage, ShownXpub, Sighash, Spec, Storage, StorageError, SystemClock, Var,
};
use specte_wallet::network::Network;

/// The test mnemonic of the repository.
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const PIN: &str = "1234";
const DONE: &str = "\u{F00C} Done";
const STORAGE: &str = "Flash & SD card storage";

const LEGACY_KEY_FILE: &[u8] =
    include_bytes!("../../model/tests/keystore-of-the-legacy/keystore/reckless.abandon");
const FINGERPRINT: &str = "73c5da0a";

/// The fixed sequence of the golden files of the legacy (`rust/model/tests/keystore.rs`):
/// byte `n` is `n` from `offset`.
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

/// The flash of the board as files in RAM, behind a handle more than one keystore opens.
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

/// The real wallet on regtest behind a handle the test keeps: what the model saw, and what
/// the test asks of it afterwards.
#[derive(Clone)]
struct Wallet(Arc<Mutex<RealCrypto>>);

macro_rules! through {
    ($self:ident.$method:ident($($arg:expr),*)) => {{
        Crypto::$method(&mut *$self.0.lock().unwrap(), $($arg),*)
    }};
}

impl Crypto for Wallet {
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        through!(self.answer(command, args, network))
    }
    fn sign_message(&self, request: &str, network: &str) -> Result<String, String> {
        through!(self.sign_message(request, network))
    }
    fn show_message(&self, request: &str, network: &str) -> Result<ShownMessage, String> {
        through!(self.show_message(request, network))
    }
    fn wallet_address(
        &self,
        wallet: &str,
        index: u32,
        branch: u32,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        through!(self.wallet_address(wallet, index, branch, network))
    }
    fn show_address(
        &self,
        command: &str,
        args: &str,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        through!(self.show_address(command, args, network))
    }
    fn slip77(&self) -> Result<String, String> {
        through!(self.slip77())
    }
    fn check_wallet(&self, name: &str, descriptor: &str) -> Result<bool, String> {
        through!(self.check_wallet(name, descriptor))
    }
    fn add_wallet(&mut self, name: &str, descriptor: &str) -> Result<(), String> {
        through!(self.add_wallet(name, descriptor))
    }
    fn rename_wallet(&mut self, from: &str, to: &str) {
        through!(self.rename_wallet(from, to))
    }
    fn remove_wallet(&mut self, name: &str) {
        through!(self.remove_wallet(name))
    }
    fn generate(&mut self, words: usize) -> Result<String, String> {
        through!(self.generate(words))
    }
    fn phrase(&self) -> Result<String, String> {
        through!(self.phrase())
    }
    fn load_mnemonic(&mut self, words: &str) -> Result<(), String> {
        through!(self.load_mnemonic(words))
    }
    fn set_passphrase(&mut self, passphrase: &str) -> Result<bool, String> {
        through!(self.set_passphrase(passphrase))
    }
    fn mnemonic_is_valid(&self, words: &str) -> bool {
        through!(self.mnemonic_is_valid(words))
    }
    fn load_kept(&mut self, _from: &str) -> Result<(), String> {
        through!(self.load_kept(_from))
    }
    fn unload(&mut self) {
        through!(self.unload())
    }
    fn lock(&mut self) {
        through!(self.lock())
    }
    fn unlock(&mut self) {
        through!(self.unlock())
    }
    fn is_locked(&self) -> bool {
        through!(self.is_locked())
    }
    fn review(&mut self, psbt: &str, network: &str) -> Result<Review, String> {
        through!(self.review(psbt, network))
    }
    fn sign(&mut self, sighash: Sighash, confirmed: [u8; 32]) -> Result<String, String> {
        through!(self.sign(sighash, confirmed))
    }
    fn xpub_export(&self, derivation: &str, network: &str) -> Result<Option<ShownXpub>, String> {
        through!(self.xpub_export(derivation, network))
    }
    fn cancel(&mut self) {
        through!(self.cancel())
    }
}

impl Wallet {
    fn new() -> Self {
        Self(Arc::new(Mutex::new(RealCrypto::new(Network::Regtest))))
    }

    fn has_key(&self) -> bool {
        self.0.lock().unwrap().has_key()
    }

    fn fingerprint(&self) -> String {
        self.0
            .lock()
            .unwrap()
            .key()
            .expect("a key is loaded")
            .fingerprint_text()
    }

    fn phrase(&self) -> String {
        self.0
            .lock()
            .unwrap()
            .phrase()
            .expect("the phrase of the key")
    }
}

/// A start on the flash with the wallet of the caller: a keystore over the files the start
/// before left, on the fixed bytes from `offset`.
fn starting(wallet: Wallet, flash: &Flash, offset: usize) -> Model {
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    Model::with_keystore(
        Spec::load(),
        "boot",
        vars,
        Box::new(SystemClock),
        Box::new(wallet),
        Box::new(AbsentCard::new()),
        Box::new(FlashKeyStore::new(flash.clone(), FixedSeq { offset })),
    )
}

fn tap(model: &mut Model, label: &str) {
    model
        .act(&Action::Click(label.into()))
        .unwrap_or_else(|refused| panic!("{label}: {refused}"));
}

fn pin(model: &mut Model, value: &str) {
    model
        .act(&Action::Pin(value.into()))
        .unwrap_or_else(|refused| panic!("the PIN was refused: {refused}"));
}

/// What the device answers its host, with no screen in the way.
fn asked(model: &mut Model, request: &str) -> Option<String> {
    model.host_begin(request);
    model.host_result.clone()
}

#[test]
fn the_key_saved_to_the_flash_is_the_file_of_the_legacy_and_the_key_of_the_wallet_again() {
    let flash = Flash::default();

    // the first start: the PIN is set, the test mnemonic is recovered, and the key is saved
    let wallet = Wallet::new();
    let mut model = starting(wallet.clone(), &flash, 0);
    assert_eq!(model.state, "pin.setup.choose");
    pin(&mut model, PIN);
    pin(&mut model, PIN);
    assert_eq!(model.state, "menu.init");
    tap(&mut model, "Enter recovery phrase");
    model
        .act(&Action::Mnemonic(WORDS.into()))
        .expect("the words are typed");
    tap(&mut model, DONE);
    assert_eq!(model.state, "menu.main");
    assert_eq!(wallet.fingerprint(), FINGERPRINT);
    tap(&mut model, "Settings");
    tap(&mut model, STORAGE);
    tap(&mut model, "Save key");
    tap(&mut model, "Internal flash");
    model.act(&Action::Text("abandon".into())).expect("typed");
    tap(&mut model, DONE);
    assert_eq!(model.state, "alert.key_stored");
    let file = flash
        .0
        .lock()
        .unwrap()
        .read("keystore/reckless.abandon")
        .expect("the file of the key");
    assert_eq!(
        file, LEGACY_KEY_FILE,
        "sealed as the legacy sealed it, with the bytes of its sequence"
    );
    assert!(
        !file.windows(7).any(|at| at == b"abandon"),
        "no word in clear"
    );

    // the start after: the PIN opens the keystore, and the wallet has no key until the
    // file is chosen
    let wallet = Wallet::new();
    let mut model = starting(wallet.clone(), &flash, 0xA0);
    assert_eq!(model.state, "pin.enter");
    assert!(!wallet.has_key());
    pin(&mut model, PIN);
    assert_eq!(model.state, "menu.init");
    assert!(!wallet.has_key(), "the PIN loaded no key (Q7)");
    let refused = asked(&mut model, "fingerprint").unwrap_or_default();
    assert!(refused.starts_with("error"), "no key: {refused}");

    tap(&mut model, "Load key");
    assert_eq!(model.state, "storage.select_file");
    assert!(!wallet.has_key(), "the list alone loads nothing");
    tap(&mut model, "abandon");
    assert_eq!(model.state, "alert.key_loaded");
    assert_eq!(
        wallet.fingerprint(),
        FINGERPRINT,
        "the key is the wallet's as the alert shows"
    );
    tap(&mut model, "OK");
    assert_eq!(model.state, "menu.main");
    assert_eq!(
        asked(&mut model, "fingerprint").as_deref(),
        Some(FINGERPRINT)
    );

    // the key is the one that was saved: what a wallet loaded from the words answers, the
    // device answers, and its words are those of the key
    let mut reference = RealCrypto::new(Network::Regtest);
    reference.load_words(WORDS).expect("the test mnemonic");
    for (command, args) in [
        ("xpub", "m/84h/1h/0h"),
        ("xpub", "m/44h/1h/0h"),
        ("listwallets", ""),
    ] {
        let expected = reference
            .answer(command, args, "regtest")
            .expect("the reference answers");
        assert_eq!(
            asked(&mut model, &format!("{command} {args}")).as_deref(),
            Some(expected.as_str()),
            "{command} {args}"
        );
    }
    assert_eq!(wallet.phrase(), WORDS);
}
