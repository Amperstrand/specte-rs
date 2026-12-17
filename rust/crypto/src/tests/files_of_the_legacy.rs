//! What the wallet answers for the card is what the legacy writes: byte for byte, against
//! files made by the legacy's own functions under CPython
//! (`tests/files-of-the-legacy/`, and its README).

use super::*;

#[test]
fn the_files_are_the_legacy_s() {
    let mut crypto = RealCrypto::new(Network::Regtest);
    crypto.load_words(WORDS).expect("loaded");
    let of = |what: Saved<'_>| crypto.saved(what, "regtest").expect("the file");
    assert_eq!(
        of(Saved::WalletDescriptor { wallet: "Default" }),
        include_str!("../../tests/files-of-the-legacy/Default.json")
    );
    assert_eq!(
        of(Saved::AccountKeys {
            format: "specter-diy",
            account: 0
        }),
        include_str!("../../tests/files-of-the-legacy/specter-diy-73c5da0a-0-all.txt")
    );
    assert_eq!(
        of(Saved::AccountKeys {
            format: "ckcc",
            account: 0
        }),
        include_str!("../../tests/files-of-the-legacy/ckcc-73c5da0a-0-all.json")
    );
    assert_eq!(
        of(Saved::Bip85Mnemonic {
            words: 12,
            index: 1
        }),
        include_str!("../../tests/files-of-the-legacy/bip85-73c5da0a-mnemonic-12-1.txt")
    );
    assert_eq!(
        of(Saved::Bip85Wif { index: 1 }),
        include_str!("../../tests/files-of-the-legacy/bip85-73c5da0a-wif-1.txt")
    );
    assert_eq!(
        of(Saved::Bip85Xprv { index: 1 }),
        include_str!("../../tests/files-of-the-legacy/bip85-73c5da0a-xprv-1.txt")
    );
    assert_eq!(
        of(Saved::Bip85Entropy {
            bytes: 32,
            index: 1
        }),
        include_str!("../../tests/files-of-the-legacy/bip85-73c5da0a-hex-32-1.txt")
    );
    // the words of the device are the file of the mnemonic in plaintext
    assert_eq!(
        crypto.phrase().expect("the words"),
        include_str!("../../tests/files-of-the-legacy/abandon.txt")
    );
    // without a key nothing is made
    let empty = RealCrypto::new(Network::Regtest);
    assert!(empty
        .saved(Saved::WalletDescriptor { wallet: "Default" }, "regtest")
        .is_err());
}

/// The file of one key is the text of the screen of the legacy: the origin, then the key
/// in the version SLIP-132 gives its account type (`vpub` for BIP-84 on testnet), not the
/// plain `tpub` the `xpub` command answers.
#[test]
fn the_one_key_is_what_the_screen_of_the_legacy_shows() {
    let mut crypto = RealCrypto::new(Network::Regtest);
    crypto.load_words(WORDS).expect("loaded");
    let file = crypto
        .saved(
            Saved::SingleKey {
                derivation: "m/84h/1h/0h",
            },
            "regtest",
        )
        .expect("the file");
    assert_eq!(
        file,
        include_str!("../../tests/files-of-the-legacy/73c5da0a-84h-1h-0h.txt")
    );
    assert!(file.starts_with("[73c5da0a/84h/1h/0h]vpub"), "{file}");
    // the plain key is what the host reads, and it is not what the card holds
    let plain = crypto
        .answer("xpub", "m/84h/1h/0h", "regtest")
        .expect("the key");
    assert!(plain.starts_with("tpub") && !file.contains(&plain));
    // a trailing slash is the legacy's too (`derivation.rstrip("/")`)
    assert_eq!(
        crypto
            .saved(
                Saved::SingleKey {
                    derivation: "m/84h/1h/0h/",
                },
                "regtest"
            )
            .expect("the file"),
        file
    );
}
