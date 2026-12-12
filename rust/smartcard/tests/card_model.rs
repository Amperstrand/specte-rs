//! The card behind the model: through the rows of the screens of the spec, the key goes from
//! a real wallet onto a card of the legacy's protocol, byte for byte as the legacy writes
//! it, and comes back into the wallet as words; and the card the legacy wrote is read the
//! same way.

// the commands of the stories bring more than this one needs
#[allow(dead_code)]
mod support {
    include!("../../model/tests/support/commands.rs");
}
use std::sync::{Arc, Mutex};

use secp256k1::SecretKey;
use specte_crypto::{Network, OsEntropy, RealCrypto};
use specte_model::*;
use support::*;

use specte_smartcard::data::Random;
use specte_smartcard::{CardKeystore, VirtualMemoryCard};

const LEGACY: &str = include_str!("fixtures/card-data-legacy.json");

const SAVE: &str = "Save key to the card";
const LOAD: &str = "Load key from the card";
const DELETE: &str = "Delete key from the card";

const WORDS24: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art";

/// The secret of the device the card is written for: `00` to `1f`.
const SECRET: [u8; 32] = [
    0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x0e, 0x0f,
    0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d, 0x1e, 0x1f,
];

/// The source of the IV of the file: always the same bytes, so that what is written is
/// what the legacy wrote.
struct FixedRandom(Vec<u8>);

impl Random for FixedRandom {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        for (i, byte) in bytes.iter_mut().enumerate() {
            *byte = self.0[i % self.0.len()];
        }
        true
    }
}

/// The keystore behind a handle the test keeps, to look at the card while the model has it.
#[derive(Clone)]
struct Handle(Arc<Mutex<CardKeystore<VirtualMemoryCard, FixedRandom>>>);

impl Smartcard for Handle {
    fn present(&mut self) -> bool {
        self.0.lock().expect("the keystore").present()
    }

    fn fingerprint(&mut self) -> Result<String, SmartcardError> {
        self.0.lock().expect("the keystore").fingerprint()
    }

    fn secret(&mut self) -> Result<Vec<u8>, SmartcardError> {
        self.0.lock().expect("the keystore").secret()
    }

    fn save_secret(&mut self, data: &[u8]) -> Result<(), SmartcardError> {
        self.0.lock().expect("the keystore").save_secret(data)
    }

    fn save_key(
        &mut self,
        words: &mut dyn FnMut() -> Result<String, String>,
        encrypted: bool,
    ) -> Result<(), SmartcardError> {
        self.0
            .lock()
            .expect("the keystore")
            .save_key(words, encrypted)
    }

    fn read_key(&mut self) -> Result<Option<String>, SmartcardError> {
        self.0.lock().expect("the keystore").read_key()
    }
}

impl Handle {
    fn held(&self) -> Vec<u8> {
        self.0
            .lock()
            .expect("the keystore")
            .secret()
            .expect("the card")
    }
}

fn unhex(s: &str) -> Vec<u8> {
    (0..s.len() / 2)
        .map(|i| u8::from_str_radix(&s[2 * i..2 * i + 2], 16).unwrap())
        .collect()
}

/// What the legacy wrote on its card for `name` of the records of the file.
fn legacy_data(name: &str) -> Vec<u8> {
    let legacy: serde_json::Value = serde_json::from_str(LEGACY).unwrap();
    let data = legacy["records"]
        .as_array()
        .unwrap()
        .iter()
        .find(|r| r["name"] == name)
        .map(|r| unhex(r["data"].as_str().unwrap()))
        .unwrap();
    data
}

fn handle() -> Handle {
    let legacy: serde_json::Value = serde_json::from_str(LEGACY).unwrap();
    let card = VirtualMemoryCard::new(SecretKey::from_slice(&[0x42; 32]).unwrap(), [0x99; 32], 3);
    Handle(Arc::new(Mutex::new(CardKeystore::new(
        card,
        SECRET.to_vec(),
        FixedRandom(unhex(legacy["iv"].as_str().unwrap())),
    ))))
}

fn wallet(_: &Spec) -> Box<dyn Crypto> {
    Box::new(RealCrypto::with_entropy(
        Network::Regtest,
        Box::new(OsEntropy),
    ))
}

fn clock() -> Box<dyn Clock> {
    Box::new(SystemClock)
}

/// The fingerprint of the key of `words`, as the wallet of a host answers it.
fn fingerprint_of(words: &str) -> String {
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(OsEntropy));
    crypto.load_mnemonic(words).expect("the words");
    crypto.key().expect("the key").fingerprint_text()
}

/// The device unlocked on its main menu, the key of the stories in its wallet, and the card
/// in its reader.
fn unlocked(card: Handle) -> Model {
    let mut model = at(Place::Unlocked, &wallet, clock);
    model.set_smartcard(Box::new(card));
    model
}

fn to_the_card_menu(model: &mut Model) {
    model.vars.insert(
        "keystore.storage_button".to_string(),
        Var::Str("Smartcard storage".into()),
    );
    tap(model, "Settings");
    tap(model, "Smartcard storage");
    assert_eq!(model.state, "storage.smartcard");
}

#[test]
fn the_key_goes_from_the_wallet_to_the_card_as_the_legacy_wrote_it_and_back() {
    let card = handle();
    // a card the legacy wrote: twenty-four words, in the plain form
    {
        let mut store = card.0.lock().expect("the keystore");
        store.connect().expect("the card");
        store
            .client()
            .set_data(&legacy_data(
                "the entropy of twenty-four words, in the plain form",
            ))
            .expect("the card");
    }

    let mut model = unlocked(card.clone());
    assert_eq!(
        asked(&mut model, "fingerprint", "Confirm").1,
        FINGERPRINT,
        "the key of the wallet is the one of the stories"
    );

    // load: the words come off the card and into the wallet
    to_the_card_menu(&mut model);
    tap(&mut model, LOAD);
    assert_eq!(model.state, "alert.card_key_loaded");
    tap(&mut model, "OK");
    assert_eq!(model.state, "menu.main");
    let of_24 = fingerprint_of(WORDS24);
    assert_ne!(of_24, FINGERPRINT);
    assert_eq!(
        asked(&mut model, "fingerprint", "Confirm").1,
        of_24,
        "the key of the card is the key of the wallet now"
    );

    // save, in the plain form: the card holds what the legacy wrote for the same words
    to_the_card_menu(&mut model);
    tap(&mut model, SAVE);
    assert_eq!(
        model.state, "prompt.card_overwrite",
        "the card holds a key: the legacy asks before it writes"
    );
    tap(&mut model, "Continue");
    assert_eq!(model.state, "prompt.card_encrypt");
    tap(&mut model, "Keep as plain text");
    assert_eq!(model.state, "alert.card_saved");
    assert_eq!(model.vars.get("key_saved"), Some(&Var::Bool(true)));
    assert_eq!(model.vars.get("encrypted"), Some(&Var::Bool(false)));
    assert_eq!(
        card.held(),
        legacy_data("the entropy of twenty-four words, in the plain form")
    );
    tap(&mut model, "OK");
    assert_eq!(model.state, "storage.smartcard");

    // save again, encrypted for this device
    tap(&mut model, SAVE);
    tap(&mut model, "Continue");
    tap(&mut model, "Encrypt");
    assert_eq!(model.state, "alert.card_saved");
    assert_eq!(model.vars.get("encrypted"), Some(&Var::Bool(true)));
    assert_eq!(
        card.held(),
        legacy_data("the entropy of twenty-four words, encrypted")
    );
    tap(&mut model, "OK");

    // load: the same words come back
    tap(&mut model, LOAD);
    assert_eq!(model.state, "alert.card_key_loaded");
    tap(&mut model, "OK");
    assert_eq!(asked(&mut model, "fingerprint", "Confirm").1, of_24);

    // delete: the card is empty, and says it has no key
    to_the_card_menu(&mut model);
    tap(&mut model, DELETE);
    assert_eq!(model.state, "prompt.card_delete");
    tap(&mut model, "Confirm");
    assert_eq!(model.state, "alert.card_key_deleted");
    assert!(card.held().is_empty());
    tap(&mut model, "OK");
    tap(&mut model, LOAD);
    assert_eq!(
        shown(&model),
        screen("dyn.error", "Keystore error", "Key is not saved")
    );
}

fn shown(model: &Model) -> (String, String, String) {
    let snap = model.snapshot();
    (model.state.clone(), snap.title, snap.message)
}

fn screen(state: &str, title: &str, message: &str) -> (String, String, String) {
    (state.into(), title.into(), message.into())
}
