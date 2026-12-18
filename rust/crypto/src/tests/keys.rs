//! Key lifecycle tests: mnemonics, passphrases, generation, unloading, and absent storage.

use super::*;

/// The passphrase of the `passphrase` journey of `rust/board/tools/journey.py`: test
/// material, not a secret.
const PASSPHRASE: &str = "correct horse battery staple";

/// The account key of the test mnemonic at `m/84h/1h/0h` with that passphrase: what the
/// journey derives (`account_of`), beside the fingerprint `6090b661` it checks against
/// the `mnemonic` and `bip32` libraries of Python.
const TPUB84_PHRASE: &str =
    "tpubDDGvosuctbQjWPd2aqe1a3yR1C2LvbeUBni5DyG2mAGmJfkUdYza5RAChEruy6SoxX1V1S2DF24TanufVYPpQo8So9RsDmM1StdhrRJWxdt";

/// A passphrase derives the key again from the words of the key, as the legacy does for
/// one entered in its settings (`set_mnemonic(password=pwd)` and `init_apps`,
/// src/specter.py:419-424): the device answers the fingerprint and the account key of
/// the words and the passphrase, and nothing of the words alone; the words are still
/// those of the key; the wallets are the default one of the new key. The same key
/// again keeps the wallets, an empty passphrase is the key of the words alone, and a
/// device without a key or that the user locked is refused.
#[test]
fn a_passphrase_derives_the_key_again_from_the_words() {
    let mut crypto = loaded(Network::Regtest);
    let plain = said(crypto.answer("xpub", "m/84h/1h/0h", ""));
    assert_eq!(said(crypto.answer("fingerprint", "", "")), ok("73c5da0a"));
    crypto
        .add_wallet("Legacy", &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)"))
        .expect("a wallet of the key");
    assert_eq!(crypto.wallets(), ["Default", "Legacy"]);
    assert_eq!(crypto.with_passphrase(PASSPHRASE), Ok(true));
    assert_eq!(crypto.wallets(), ["Default"]);
    let wallet = crypto.wallets[0].descriptor.to_string();
    assert!(
        wallet.starts_with("wpkh([6090b661/84h/1h/0h]tpub"),
        "{wallet}"
    );
    assert_eq!(said(crypto.answer("fingerprint", "", "")), ok("6090b661"));
    assert_eq!(
        said(crypto.answer("xpub", "m/84h/1h/0h", "")),
        ok(TPUB84_PHRASE)
    );
    assert_eq!(said(crypto.phrase()), ok(WORDS));
    // the wallet of the words alone is not the device's any more
    assert_eq!(
        said(crypto.check_wallet("Legacy", &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)"))),
        ok("false")
    );
    crypto
        .add_wallet(
            "Legacy",
            &format!("wpkh([6090b661/84h/1h/0h]{TPUB84_PHRASE}/0/*)"),
        )
        .expect("a wallet of the new key");
    // the same passphrase gives the key that is loaded: the wallets stay, as they live
    // under the fingerprint of the key
    assert_eq!(crypto.with_passphrase(PASSPHRASE), Ok(false));
    assert_eq!(crypto.wallets(), ["Default", "Legacy"]);
    assert_eq!(said(crypto.answer("fingerprint", "", "")), ok("6090b661"));
    // an empty passphrase is the key of the words alone
    assert_eq!(crypto.with_passphrase(""), Ok(true));
    assert_eq!(crypto.wallets(), ["Default"]);
    assert_eq!(said(crypto.answer("fingerprint", "", "")), ok("73c5da0a"));
    assert_eq!(said(crypto.answer("xpub", "m/84h/1h/0h", "")), plain);
    // no key, or the user locked the device: the refusal of the legacy
    let mut bare = RealCrypto::new(Network::Regtest);
    assert_eq!(
        Crypto::set_passphrase(&mut bare, PASSPHRASE),
        Err(refused("Device is locked"))
    );
    crypto.lock();
    assert_eq!(
        Crypto::set_passphrase(&mut crypto, PASSPHRASE),
        Err(refused("Device is locked"))
    );
    crypto.unlock();
    assert_eq!(said(crypto.answer("fingerprint", "", "")), ok("73c5da0a"));
}

/// Without a key everything that needs one is the refusal of the legacy for a device
/// that is locked.
#[test]
fn without_a_key_nothing_of_the_key_is_answered() {
    let crypto = RealCrypto::new(Network::Regtest);
    assert_eq!(
        said(crypto.answer("fingerprint", "", "")),
        err("error: Device is locked")
    );
    assert_eq!(
        said(crypto.answer("xpub", "m", "")),
        err("error: Device is locked")
    );
    assert_eq!(said(crypto.phrase()), err("error: Device is locked"));
    assert_eq!(said(crypto.answer("listwallets", "", "")), ok("[]"));
}

/// Words make a key or not, as the legacy's `bip39.mnemonic_is_valid` says: the test
/// mnemonic yes, words of the word list with a wrong checksum or count no, and the
/// word `backup` no. The words are judged as written (`mnemonic_to_bytes` splits them on
/// one space, f469-disco/libs/common/embit/src/embit/bip39.py:13): a blank before or
/// after them, another than one space between them, or a word in another spelling is
/// no mnemonic, where the port read a key of them until 2026-12-18 (`DIV.mnemonic-spaces`,
/// closed by D21).
#[test]
fn words_are_a_key_or_not_before_any_prompt() {
    let crypto = RealCrypto::new(Network::Regtest);
    assert!(crypto.mnemonic_is_valid(WORDS));
    let padded = format!("  {WORDS}  ");
    let tab = WORDS.replace(' ', "\t");
    let nbsp = WORDS.replace(' ', "\u{a0}");
    let fullwidth = WORDS.replace('a', "\u{ff41}");
    for words in [
        padded.as_str(),
        tab.as_str(),
        nbsp.as_str(),
        fullwidth.as_str(),
        "abandon abandon",
        "backup",
        "bip39: word",
        "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon",
    ] {
        assert!(!crypto.mnemonic_is_valid(words), "{words}");
    }
}

/// The key holds the words as the device holds them (`self.mnemonic = mnemonic.strip()`,
/// src/keystore/ram.py:62): the blanks of ASCII before and after them are gone when the
/// phrase is shown again.
#[test]
fn the_key_holds_the_words_the_device_strips() {
    let mut crypto = RealCrypto::new(Network::Regtest);
    crypto
        .load_words(&format!("\t{WORDS}\r\n"))
        .expect("the device strips these before it judges the words");
    assert_eq!(said(crypto.phrase()), ok(WORDS));
    assert_eq!(said(crypto.answer("fingerprint", "", "")), ok("73c5da0a"));
}

/// A mnemonic the device cannot make a key of is refused, and changes nothing: not the
/// key, not the wallets, not the words of the key. The legacy keeps the words it refused
/// beside the key of the words it had (`src/keystore/ram.py:61-64`;
/// `docs/research/experiments/2026-12-18-invalid-mnemonics/README.md`): the port does not.
#[test]
fn an_invalid_mnemonic_is_refused() {
    let mut crypto = RealCrypto::new(Network::Regtest);
    assert_eq!(
        said(crypto.load_words("abandon abandon").map(|_| "")),
        err("error: Invalid mnemonic")
    );
    assert!(!crypto.has_key());
    assert!(crypto.wallets().is_empty());
    crypto.load_words(WORDS).expect("loaded");
    let before = crypto.wallets();
    assert_eq!(
        said(crypto.load_words("abandon abandon about about").map(|_| "")),
        err("error: Invalid mnemonic")
    );
    assert!(crypto.has_key());
    assert_eq!(crypto.wallets(), before);
    assert_eq!(said(crypto.phrase()), ok(WORDS));
    let tab = WORDS.replace(' ', "\t");
    let nbsp = WORDS.replace(' ', "\u{a0}");
    for written in [tab.as_str(), nbsp.as_str()] {
        assert_eq!(
            said(crypto.load_words(written).map(|_| "")),
            err("error: Invalid mnemonic"),
            "{written:?}"
        );
    }
    assert_eq!(said(crypto.phrase()), ok(WORDS));
    assert_eq!(crypto.wallets(), before);
}

/// `unload` is the wipe of the key: nothing of it stays, not the wallets, not the words.
#[test]
fn unload_forgets_everything() {
    let mut crypto = loaded(Network::Regtest);
    assert_eq!(said(crypto.phrase()), ok(WORDS));
    crypto.unload();
    assert!(!crypto.has_key());
    assert!(crypto.wallets().is_empty());
    assert!(crypto.phrase().is_err());
}

/// A new key has the count BIP-39 knows, and needs a source that gives; entropy of
/// zeroes is the test mnemonic of the spec.
#[test]
fn a_new_key_needs_a_source_and_a_count_of_bip39() {
    let mut crypto = RealCrypto::new(Network::Regtest);
    assert_eq!(
        said(crypto.generate(12)),
        err("error: Device has no source of entropy")
    );
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(Dry));
    assert_eq!(
        said(crypto.generate(12)),
        err("error: Device has no source of entropy")
    );
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(Fixed(vec![0])));
    assert_eq!(said(crypto.generate(12)), ok(WORDS));
    let words = crypto.generate(24).expect("24 words");
    assert_eq!(words.split_whitespace().count(), 24);
    assert!(
        words.starts_with("abandon abandon") && words.ends_with(" art"),
        "{words}"
    );
    for count in [0, 13, 27] {
        assert_eq!(
            said(crypto.generate(count)),
            err("error: Invalid mnemonic length"),
            "{count}"
        );
    }
}

/// `load_kept` has no storage behind it in this build, and says so.
#[test]
fn nothing_is_kept() {
    let mut crypto = RealCrypto::new(Network::Regtest);
    assert_eq!(
        said(crypto.load_kept("storage").map(|_| "")),
        err("error: No storage on this device: load the key from words")
    );
    assert!(!crypto.has_key());
}
