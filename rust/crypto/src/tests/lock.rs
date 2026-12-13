//! Lock tests: a locked device answers nothing and fails closed on wallet mutations and signing.

use super::*;

/// `lock` is the lock of the legacy's keystore: the key stays, and nothing is answered
/// for it, not even the wallets, until `unlock`, the wipe or another key; then
/// everything is as before. The model asks the same through the seam.
#[test]
fn a_locked_device_answers_nothing_until_it_is_unlocked() {
    let mut crypto = loaded(Network::Regtest);
    let fingerprint = said(crypto.answer("fingerprint", "", ""));
    let xpub = said(crypto.answer("xpub", "m/84h/1h/0h", ""));
    let wallets = said(crypto.answer("listwallets", "", ""));
    crypto.lock();
    assert!(crypto.is_locked());
    assert!(Crypto::is_locked(&crypto), "the same through the seam");
    assert!(crypto.has_key());
    assert_eq!(crypto.wallets(), ["Default"]);
    for (command, args) in [
        ("fingerprint", ""),
        ("xpub", "m/84h/1h/0h"),
        ("listwallets", ""),
        ("getrandom", "32"),
        ("nonsense", ""),
    ] {
        assert_eq!(
            said(crypto.answer(command, args, "")),
            err("error: Device is locked"),
            "{command}"
        );
    }
    assert_eq!(said(crypto.phrase()), err("error: Device is locked"));
    assert_eq!(said(crypto.slip77()), err("error: Device is locked"));
    assert_eq!(
        said(crypto.sign_message("signmessage 73c5da0a m/0 hello", "")),
        err("error: Device is locked")
    );
    assert_eq!(
        said(
            crypto
                .show_message("signmessage 73c5da0a m/0 hello", "")
                .map(|_| "")
        ),
        err("error: Device is locked")
    );
    let address = |shown: Result<Option<ShownAddress>, String>| {
        said(shown.map(|shown| shown.map_or(String::new(), |s| s.address)))
    };
    assert_eq!(
        address(crypto.wallet_address("Default", 0, 0, "")),
        err("error: Device is locked")
    );
    assert_eq!(
        address(crypto.show_address("showaddr", "wpkh m/84h/1h/0h/0/0", "")),
        err("error: Device is locked")
    );
    assert_eq!(
        said(crypto.check_wallet("Legacy", "wpkh([73c5da0a/84h/1h/0h]tpubDC5/0/*)")),
        err("error: Device is locked")
    );
    assert_eq!(
        said(
            crypto
                .add_wallet("Legacy", "wpkh([73c5da0a/84h/1h/0h]tpubDC5/0/*)")
                .map(|_| "")
        ),
        err("error: Device is locked")
    );
    assert_eq!(
        said(crypto.review("", "").map(|review| review.inputs)),
        err("error: Device is locked")
    );
    assert_eq!(
        said(crypto.sign(Sighash::Provided, [0; 32])),
        err("error: Device is locked")
    );
    assert_eq!(
        said(crypto.saved(Saved::WalletDescriptor { wallet: "Default" }, "regtest")),
        err("error: Device is locked")
    );
    crypto.rename_wallet("Default", "Renamed");
    assert_eq!(crypto.wallets(), ["Default"]);
    crypto.remove_wallet("Default");
    assert_eq!(crypto.wallets(), ["Default"]);
    crypto.unlock();
    assert!(!crypto.is_locked());
    assert_eq!(said(crypto.answer("fingerprint", "", "")), fingerprint);
    assert_eq!(said(crypto.answer("xpub", "m/84h/1h/0h", "")), xpub);
    assert_eq!(said(crypto.answer("listwallets", "", "")), wallets);
    // the wipe and a key that is loaded end the lock as well
    crypto.lock();
    crypto.unload();
    assert!(!crypto.is_locked());
    assert!(!Crypto::is_locked(&crypto));
    crypto.lock();
    crypto.load_words(WORDS).expect("loaded");
    assert!(!crypto.is_locked());
}

/// While the device is locked no wallet is renamed or removed and nothing is read or
/// signed, a review read before included: the lock answers, and the review is kept.
#[test]
fn locked_rename_remove_and_sign_fail_closed() {
    const EXAMPLE_PSBT: &str = "cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YFAAAAABYAFC80qhzwClOwVaKRoDp9RfCmmItSIgYDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6UYc8XaClQAAIABAACAAAAAgAEAAAAAAAAAACICAzra7/AYOHv1KHXP0Kgv8paA8ELhUBDLW3FrKXZzZpg2GHPF2gpUAACAAQAAgAAAAIABAAAAAgAAAAAA";
    let mut crypto = loaded(Network::Regtest);
    crypto
        .add_wallet("Legacy", &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)"))
        .expect("added");
    let review = crypto.review(EXAMPLE_PSBT, "regtest").expect("reviewed");
    let digest = review.digest;

    // the lock between a review and its confirmation, by the flag alone: `lock` itself
    // lets the review go first
    crypto.locked = true;
    crypto.rename_wallet("Default", "Hijacked");
    crypto.remove_wallet("Legacy");
    assert_eq!(crypto.wallets(), ["Default", "Legacy"]);
    assert_eq!(
        crypto.review(EXAMPLE_PSBT, "regtest").err(),
        Some(refused("Device is locked"))
    );
    assert_eq!(crypto.held(), Some(digest));
    for confirmed in [[0xff; 32], digest] {
        assert_eq!(
            crypto.sign(Sighash::Provided, confirmed),
            Err(refused("Device is locked"))
        );
        assert_eq!(crypto.held(), Some(digest));
    }
}
