//! The words against phishing of the PIN screen: the word the legacy draws from the secret of
//! its keystore, for the empty entry and for every digit typed (`RAMKeyStore.get_auth_word`,
//! src/keystore/ram.py:165-175; `PinScreen`, src/gui/screens/input.py:223-225, 296-301).

use super::*;

/// A public test secret, `00 01 02 ... 1f`. The words the tests expect are what the legacy
/// computes for it: its `tagged_hash` and `get_auth_word`, run over the word list of its embit.
fn secret() -> [u8; 32] {
    core::array::from_fn(|i| i as u8)
}

/// Any bytes will do where the keystore draws: the tests give it its secret before it opens.
struct AnyBytes;

impl RandomBytes for AnyBytes {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        bytes.fill(0x5a);
        true
    }
}

/// A keystore over a card in memory that keeps [`secret`] and has no PIN.
fn keystore_with_secret() -> FlashKeyStore<MemoryCard, AnyBytes> {
    let mut card = MemoryCard::new();
    card.write("keystore/secret", &secret())
        .expect("the card takes the secret");
    FlashKeyStore::new(card, AnyBytes)
}

/// The model on a PIN screen, behind the keystore that keeps [`secret`].
fn model_with_secret() -> Model {
    let spec = Spec::load();
    Model::with_keystore(
        spec,
        "pin.setup.choose",
        BTreeMap::new(),
        Box::new(FixedClock(0)),
        Box::new(VectorCrypto::new(&Spec::load())),
        Box::new(AbsentCard::new()),
        Box::new(keystore_with_secret()),
    )
}

/// The labels of the words row of the PIN screen (the box the spec gives the row), left to
/// right as the screen says them.
fn words_of(model: &Model) -> Vec<String> {
    snapshot_widgets(&model.spec, model, &model.snapshot())
        .labels
        .iter()
        .filter(|l| (l.x, l.y, l.w, l.h) == (20, 171, 440, 24))
        .map(|l| l.text.clone())
        .collect()
}

#[test]
fn the_word_is_the_one_the_legacy_computes() {
    let s = secret();
    let said = |secret: &[u8; 32], parts: &[&str]| -> Vec<&str> {
        parts.iter().map(|p| auth_word(secret, p)).collect()
    };
    assert_eq!(
        said(&s, &["", "1", "12", "1234", "123456"]),
        ["finger", "duck", "pilot", "pill", "unusual"]
    );
    assert_eq!(
        said(&[0x00; 32], &["", "1", "12"]),
        ["permit", "monkey", "leopard"]
    );
    assert_eq!(
        said(&[0xff; 32], &["", "1", "12"]),
        ["stove", "ocean", "property"]
    );
    // every answer is a word of the BIP-39 list, the one the wallet core reads mnemonics with
    let list = bip39::Language::English.word_list();
    for part in ["", "7", "99", "12345678", "000000"] {
        assert!(list.contains(&auth_word(&s, part)), "{part:?}");
    }
    // another secret, other words: the point of the words
    assert_ne!(auth_word(&s, "12"), auth_word(&[0x00; 32], "12"));
}

#[test]
fn a_pin_screen_draws_the_word_of_the_empty_entry_and_one_more_per_digit() {
    let mut model = model_with_secret();
    assert_eq!(model.state, "pin.setup.choose");
    assert_eq!(model.str_var("pin_input"), "");
    // at rest: the word of the empty entry, as the legacy draws it when the screen opens
    assert_eq!(words_of(&model), ["finger"]);
    model
        .act(&Action::Digits("12".into()))
        .expect("digits on the PIN screen");
    assert_eq!(model.str_var("pin_input"), "12");
    assert_eq!(words_of(&model), ["finger duck pilot"]);
    // the row where the spec puts it, in the body style of the theme, centered as the legacy
    // centers it (`add_label`, src/gui/common.py:122-136)
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let row = vm
        .labels
        .iter()
        .find(|l| l.text == "finger duck pilot")
        .expect("the words are drawn");
    assert_eq!(
        (row.x, row.y, row.w, row.h, row.size, row.center),
        (20, 171, 440, 24, 22, true)
    );
    assert_eq!(row.color, "#FFFFFF");
}

#[test]
fn another_secret_shows_other_words_on_the_screen() {
    let spec = Spec::load();
    let mut card = MemoryCard::new();
    card.write("keystore/secret", &[0x00; 32])
        .expect("the card takes the secret");
    let model = Model::with_keystore(
        spec,
        "pin.setup.choose",
        BTreeMap::new(),
        Box::new(FixedClock(0)),
        Box::new(VectorCrypto::new(&Spec::load())),
        Box::new(AbsentCard::new()),
        Box::new(FlashKeyStore::new(card, AnyBytes)),
    );
    assert_eq!(words_of(&model), ["permit"]);
}

#[test]
fn a_keystore_without_a_secret_says_no_word() {
    // the device that keeps no keystore
    let (model, vm) = vm_of("pin.setup.choose");
    assert_eq!(model.auth_words(""), None);
    assert!(vm.labels.iter().all(|l| l.y != 171), "no words row");
    assert_eq!(AbsentKeyStore::new().auth_word("12"), None);
    // not opened yet, then wiped: nothing to draw from
    let mut keystore = FlashKeyStore::new(MemoryCard::new(), AnyBytes);
    assert_eq!(keystore.auth_word(""), None);
    keystore.open().expect("a fresh keystore");
    assert!(keystore.auth_word("").is_some());
    // a locked keystore says its words: the secret stands in clear while the device is locked,
    // and the legacy shows the words on the screen that asks for the PIN
    keystore.lock();
    assert!(keystore.auth_word("").is_some());
    keystore.wipe().expect("the wipe");
    assert_eq!(keystore.auth_word(""), None);
}

#[test]
fn the_words_are_not_said_twice_by_a_clear() {
    // the clear key empties the entry, and the legacy shows the word of the empty entry alone
    // again (`PinScreen.reset`, src/gui/screens/input.py:284-287)
    let mut model = model_with_secret();
    model
        .act(&Action::Digits("1234".into()))
        .expect("digits on the PIN screen");
    // the entry `1234`: the word of the empty entry, then one for each of `1`, `12`, `123`, `1234`
    assert_eq!(words_of(&model), ["finger duck pilot vivid pill"]);
    model.set("pin_input", Var::Str(String::new()));
    assert_eq!(words_of(&model), ["finger"]);
}

#[test]
fn the_words_wrap_so_the_word_of_the_whole_pin_is_not_cut() {
    // a PIN of six digits gives seven words, 42 characters: more than the 40 a line of the
    // label holds (11 pixels a character over 440), where the legacy label wraps onto a second
    // line (LONG.BREAK, src/gui/common.py:132-133)
    let mut model = model_with_secret();
    model
        .act(&Action::Digits("123456".into()))
        .expect("digits on the PIN screen");
    let words = words_of(&model);
    assert_eq!(words, ["finger duck pilot vivid pill grace unusual"]);
    let row = snapshot_widgets(&model.spec, &model, &model.snapshot())
        .labels
        .into_iter()
        .find(|l| l.text == words[0])
        .expect("the words are drawn");
    assert!(
        row.wrap,
        "the row of the words wraps as the legacy label wraps"
    );
}
