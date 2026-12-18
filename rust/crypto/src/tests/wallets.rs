//! Wallet management tests: default wallet, policy, adding, checking, renaming, removing, and JSON quoting.

use super::*;
use bitcoin::secp256k1::SecretKey;
use specte_wallet::key::Wif;

/// With the key comes the wallet the legacy makes with it: `wpkh`, `84h`, the coin
/// of the network, the fingerprint of the key.
#[test]
fn the_default_wallet_is_the_legacy_one() {
    let mut crypto = RealCrypto::new(Network::Regtest);
    assert!(crypto.wallets().is_empty());
    crypto.load_words(WORDS).expect("loaded");
    assert!(crypto.has_key());
    assert_eq!(crypto.wallets(), ["Default"]);
    assert_eq!(said(crypto.answer("fingerprint", "", "")), ok("73c5da0a"));
    let wallet = crypto.wallets[0].descriptor.to_string();
    assert!(
        wallet.starts_with("wpkh([73c5da0a/84h/1h/0h]tpub"),
        "{wallet}"
    );
    // the set of branches as the legacy prints it
    assert!(wallet.ends_with("/<0;1>/*)"), "{wallet}");
    let crypto = loaded(Network::Main);
    let wallet = crypto.wallets[0].descriptor.to_string();
    assert!(
        wallet.starts_with("wpkh([73c5da0a/84h/0h/0h]xpub"),
        "{wallet}"
    );
}

/// The line of policy the screen of confirmation shows is the one of the wallet the
/// host asked about (`confirm_new_wallet`, src/apps/wallets/manager.py:671-681:
/// `ConfirmWalletScreen(w.name, w.full_policy, …)`), read from its descriptor before
/// the wallet is the device's: the line `Descriptor::policy` gives, the one the screen
/// of an address of that wallet says once it is added. A descriptor the device refuses
/// for the check is refused for its line too, with the same line.
#[test]
fn the_policy_of_a_wallet_asked_about_is_its_own() {
    let mut crypto = loaded(Network::Regtest);
    let native = format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)");
    let root = crypto.answer("xpub", "m", "regtest").expect("root");
    let old = format!("pkh({root}/0/*)");
    assert_eq!(
        crypto.wallet_policy(&native),
        Ok(Some(String::from("Native Segwit, single key")))
    );
    assert_eq!(
        crypto.wallet_policy(&old),
        Ok(Some(String::from("Legacy, single key")))
    );
    // refused as the check refuses it
    assert_eq!(
        crypto.wallet_policy("wpkh(").unwrap_err(),
        "error: Can't parse descriptor"
    );
    crypto.add_wallet("Legacy", &old).expect("added");
    assert_eq!(
        crypto.wallet_policy(&old).unwrap_err(),
        "error: Wallet with this descriptor already exists"
    );
    // the wallet, once added, says the same line on the screen of its address
    let shown = crypto
        .wallet_address("Legacy", 0, 0, "regtest")
        .expect("the wallet")
        .expect("the place");
    assert_eq!(shown.policy, "Legacy, single key");
}

#[test]
fn a_wallet_made_on_the_device_builds_its_descriptor_policy_and_adds() {
    let mut crypto = loaded(Network::Regtest);
    let desc = crypto
        .device_wallet_descriptor("Nested Segwit", "m/49h/1h/0h", "regtest")
        .expect("descriptor")
        .expect("some");
    assert!(desc.starts_with("sh(wpkh([73c5da0a/49h/1h/0h]"), "{desc}");
    assert!(desc.ends_with("/{0,1}/*))"), "{desc}");
    assert_eq!(
        crypto.wallet_policy(&desc),
        Ok(Some(String::from("Nested Segwit, single key")))
    );
    crypto.add_wallet("OnDevice", &desc).expect("added");
    assert_eq!(crypto.wallets(), ["Default", "OnDevice"]);
    let shown = crypto
        .wallet_address("OnDevice", 0, 0, "regtest")
        .expect("address")
        .expect("some");
    assert_eq!(shown.policy, "Nested Segwit, single key");
}

/// The wallets the host adds: the descriptor has to parse, to be new, to be of the
/// network, and one of its keys to be the device's.
#[test]
fn a_wallet_the_host_adds_is_checked() {
    let mut crypto = loaded(Network::Regtest);
    let legacy = format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)");
    assert_eq!(
        said(
            crypto
                .check_wallet("Legacy", &legacy)
                .map(|mine| mine.to_string())
        ),
        ok("true")
    );
    crypto.add_wallet("Legacy", &legacy).expect("added");
    assert_eq!(crypto.wallets(), ["Default", "Legacy"]);
    assert_eq!(
        said(crypto.answer("listwallets", "", "")),
        ok("[\"Default\", \"Legacy\"]")
    );
    let default = crypto.wallets[0].descriptor.to_string();
    for (name, again) in [
        ("Again", legacy.as_str()),
        ("Default again", default.as_str()),
    ] {
        assert_eq!(
            said(
                crypto
                    .check_wallet(name, again)
                    .map(|mine| mine.to_string())
            ),
            err("error: Wallet with this descriptor already exists"),
            "{name}"
        );
        assert_eq!(
            crypto.add_wallet(name, again).unwrap_err(),
            "error: Wallet with this descriptor already exists",
            "{name}"
        );
    }
    // the fingerprint of the device, but at a path the key was not derived for
    let foreign = format!("wpkh([73c5da0a/84h/1h/0h]{TPUB44}/0/*)");
    assert_eq!(
        said(
            crypto
                .check_wallet("Foreign", &foreign)
                .map(|mine| mine.to_string())
        ),
        ok("false")
    );
    // another fingerprint
    let other = format!("wpkh([00000000/44h/1h/0h]{TPUB44}/0/*)");
    assert_eq!(
        said(
            crypto
                .check_wallet("Other", &other)
                .map(|mine| mine.to_string())
        ),
        ok("false")
    );
    // the root key itself, without an origin
    let root = crypto.answer("xpub", "m", "regtest").expect("root");
    assert_eq!(
        said(
            crypto
                .check_wallet("Root", &format!("pkh({root}/0/*)"))
                .map(|mine| mine.to_string())
        ),
        ok("true")
    );
    // not a descriptor
    assert_eq!(
        said(
            crypto
                .check_wallet("Bad", "wpkh(")
                .map(|mine| mine.to_string())
        ),
        err("error: Can't parse descriptor")
    );
    // a key of another network
    let wif = Wif {
        secret: SecretKey::from_slice(&[7; 32]).expect("secret"),
        compressed: true,
        prefix: 0x80,
    }
    .to_string();
    assert_eq!(
        said(
            crypto
                .check_wallet("Main", &format!("wpkh({wif})"))
                .map(|mine| mine.to_string())
        ),
        err("error: Some keys don't belong to the Regtest network!")
    );
    // the name of the network in the sentence is the one embit gives it
    assert_eq!(
        said(
            loaded(Network::Main)
                .check_wallet("Legacy", &legacy)
                .map(|mine| mine.to_string())
        ),
        err("error: Some keys don't belong to the Mainnet network!")
    );
    // a wallet made on the device is not of this build
    assert_eq!(
        crypto.add_wallet("Made", "").unwrap_err(),
        "error: A wallet made on the device is not in this build: add it from the host"
    );
    // rename and remove follow the names; a name is stripped, and an empty one is no name
    crypto.rename_wallet("Legacy", "Savings");
    assert_eq!(crypto.wallets(), ["Default", "Savings"]);
    crypto.rename_wallet("Nope", "Whatever");
    crypto.rename_wallet("Savings", "  ");
    assert_eq!(crypto.wallets(), ["Default", "Savings"]);
    crypto.rename_wallet("Savings", "  My Wallet ");
    assert_eq!(crypto.wallets(), ["Default", "My Wallet"]);
    crypto.add_wallet(" Padded ", "wpkh([73c5da0a/49h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/*)").expect("added");
    assert_eq!(crypto.wallets(), ["Default", "My Wallet", "Padded"]);
    // a wallet the host sends with a name that is empty is Untitled, as one without a name:
    // the port's own, where the device lists a wallet of an empty name (#470)
    for branch in ["1", "2"] {
        let unnamed = format!(
            "wpkh([73c5da0a/49h/1h/0h]{TPUB}/{branch}/*)",
            TPUB = "tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba"
        );
        crypto.add_wallet("", &unnamed).expect("added");
    }
    assert_eq!(
        crypto.wallets(),
        ["Default", "My Wallet", "Padded", "Untitled", "Untitled"]
    );
    crypto.remove_wallet("My Wallet");
    crypto.remove_wallet("Nope");
    assert_eq!(
        crypto.wallets(),
        ["Default", "Padded", "Untitled", "Untitled"]
    );
}

/// Taproot is not in this build (D14, `DIV.not-in-this-build`): the device adds the
/// wallet of a `tr()` descriptor the host sends (`Wallet.parse`, src/apps/wallets/
/// wallet.py:297-336; the differential run of 2026-12-17, #471), and the port refuses it
/// with the words of the scope wherever a descriptor is read for the host: the check, the
/// adding and the line of the policy. A descriptor that does not parse keeps the refusal
/// of the legacy.
#[test]
fn a_taproot_wallet_of_the_host_is_not_in_this_build() {
    let mut crypto = loaded(Network::Regtest);
    let root = crypto.answer("xpub", "m", "regtest").expect("root");
    let taproot = format!("tr([73c5da0a/86h/1h/0h]{root}/0/*)");
    assert_eq!(
        said(
            crypto
                .check_wallet("Taproot", &taproot)
                .map(|mine| mine.to_string())
        ),
        err("error: not in this build")
    );
    assert_eq!(
        crypto.add_wallet("Taproot", &taproot).unwrap_err(),
        "error: not in this build"
    );
    assert_eq!(
        crypto.wallet_policy(&taproot).unwrap_err(),
        "error: not in this build"
    );
    assert_eq!(
        crypto.wallet_policy("tr(").unwrap_err(),
        "error: not in this build"
    );
    assert!(crypto.wallets().iter().all(|name| name != "Taproot"));
    assert_eq!(
        crypto.add_wallet("Bad", "wpkh(").unwrap_err(),
        "error: Can't parse descriptor"
    );
}

/// The names go over the line as JSON quotes them: a quote or a backslash in a name
/// the host gave is escaped.
#[test]
fn wallet_names_are_quoted_as_json_quotes_them() {
    let mut crypto = loaded(Network::Regtest);
    crypto.add_wallet("My \"Wallet\"\\", "wpkh([73c5da0a/49h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/*)").expect("added");
    assert_eq!(
        said(crypto.answer("listwallets", "", "")),
        ok(r#"["Default", "My \"Wallet\"\\"]"#)
    );
}
