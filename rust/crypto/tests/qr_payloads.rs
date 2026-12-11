//! The codes the legacy draws a payload of its own for (#198): for each of its thirteen
//! moments the model, with the real wallet behind it and the public vector recovered, holds
//! what the legacy's code says. The bytes are the legacy simulator's own, taken from the
//! widget of the code in its snapshot on 2026-12-11 (the `QRCode` of `src/gui/components/
//! qrcode.py` reports what it holds in `get_text`), and the words, keys and entropy of BIP-85
//! are also what `embit.bip85` gives for the test mnemonic (`rust/wallet/src/bip85.rs`).
//!
//! Ten moments are on the key of the stories (twelve words), three on the phrase of 24 words
//! of BIP-39's vector: a story can only take the first, since the spec model has the one key
//! (`spec/stories/qr_payloads_v1.json`); the three others are held here alone.

use std::collections::BTreeMap;

use specte_crypto::{OsEntropy, RealCrypto};
use specte_model::{snapshot_widgets, Action, Clock, Crypto, Model, Spec, Var};
use specte_wallet::network::Network;

/// The test mnemonic of the spec: BIP-39's vector with an entropy of zero.
const WORDS: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
/// The phrase of 24 words of BIP-39's vector: 32 bytes of zero entropy.
const WORDS_24: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art";

/// The code of the export of the Default wallet (`export_menu`, src/apps/wallets/wallet.py:78-87).
const EXPORT: &str = "{\"descriptor\": \"wpkh([73c5da0a/84h/1h/0h]tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M/0/*)#evh9fu0w\", \"label\": \"Default\"}";
/// What the screen of the entropy shows under its code (`hexlify`, src/keystore/ram.py:392).
const HEX_16: &str = "00000000000000000000000000000000";
const HEX_32: &str = "0000000000000000000000000000000000000000000000000000000000000000";

/// The checksum of the Output Script Descriptor (BIP-380), the crate's.
fn checksum(descriptor: &str) -> String {
    specte_wallet::descriptor::add_checksum(descriptor).expect("a checksum").split('#').nth(1).expect("#checksum").to_string()
}

/// A clock for tests that never stands still.
struct Ticking(u64);

impl Clock for Ticking {
    fn now_ns(&mut self) -> u64 {
        self.0 += 1;
        self.0
    }
}

/// The model at its main menu, the key recovered from `words`, on regtest as the stories are.
fn recovered(words: &str) -> Model {
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(OsEntropy));
    crypto.load_words(words).expect("the words are a key");
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("mnemonic_loaded".to_string(), Var::Bool(true));
    vars.insert("pin".to_string(), Var::Str("1234".into()));
    vars.insert("wallets".to_string(), Var::List(vec!["Default".into()]));
    Model::with_crypto(Spec::load(), "menu.main", vars, Box::new(Ticking(0)), Box::new(crypto))
}

fn tap(model: &mut Model, label: &str) {
    model.act(&Action::Click(label.into())).unwrap_or_else(|refused| panic!("{label}: {refused}"));
}

/// The way to "Your mnemonic as QR code": the warning, the PIN, the export, the format.
fn mnemonic_qr(model: &mut Model, format: &str) {
    tap(model, "Settings");
    tap(model, "Show recovery phrase");
    tap(model, "Confirm");
    model.act(&Action::Pin("1234".into())).expect("the PIN");
    tap(model, "Show as QR code");
    tap(model, format);
}

/// The way to a derivation of BIP-85 at the default index: the app, the entry, the index.
fn bip85(model: &mut Model, entry: &str) {
    tap(model, "Deterministic derivation (BIP-85)");
    tap(model, entry);
    model.act(&Action::Key("\u{F00C}".into())).expect("the index by its OK key");
}

/// What the screen shown holds: its message, and the payload of its code.
fn code_of(model: &Model) -> (String, Vec<u8>) {
    let snap = model.snapshot();
    let vm = snapshot_widgets(&model.spec, model, &snap);
    assert_eq!(vm.qrs.len(), 1, "{}: one code on the panel", snap.state);
    (snap.message, vm.qrs[0].payload.clone())
}

/// The export of the wallet, the recovery phrase in its three forms, and the five other
/// derivations of BIP-85: ten moments on the key of the stories.
#[test]
fn the_ten_moments_of_the_key_of_the_stories_say_what_the_legacy_s_say() {
    // Wallets > Default > Settings > Export wallet descriptor > Show QR code
    let mut model = recovered(WORDS);
    tap(&mut model, "Wallets");
    tap(&mut model, "Default");
    tap(&mut model, "\u{F013} Settings");
    tap(&mut model, "Export wallet descriptor");
    tap(&mut model, "Show QR code");
    assert_eq!(code_of(&model), ("Scan this QR code with compatible software wallet".into(), EXPORT.as_bytes().to_vec()));

    for (format, message, payload) in [
        ("Plaintext", WORDS, WORDS.as_bytes().to_vec()),
        ("SeedQR (digits)", "000000000000000000000000000000000000000000000003", b"000000000000000000000000000000000000000000000003".to_vec()),
        // the compact form: the entropy itself, 16 bytes that are not text
        ("Compact SeedQR (binary)", HEX_16, vec![0u8; 16]),
    ] {
        let mut model = recovered(WORDS);
        mnemonic_qr(&mut model, format);
        assert_eq!(code_of(&model), (message.into(), payload), "{format}");
    }

    let mut model = recovered(WORDS);
    bip85(&mut model, "12-word mnemonic");
    tap(&mut model, "Show QR code");
    assert_eq!(
        code_of(&model),
        ("prosper short ramp prepare exchange stove life snack client enough purpose fold".into(),
         b"prosper short ramp prepare exchange stove life snack client enough purpose fold".to_vec())
    );
    let mut model = recovered(WORDS);
    bip85(&mut model, "18-word mnemonic");
    tap(&mut model, "Show QR code");
    assert_eq!(
        code_of(&model).1,
        b"winter brother stamp provide uniform useful doctor prevent venue upper peasant auto view club next clerk tone fox".to_vec()
    );
    let mut model = recovered(WORDS);
    bip85(&mut model, "24-word mnemonic");
    tap(&mut model, "Show QR code");
    assert_eq!(
        code_of(&model).1,
        b"stick exact spice sock filter ginger museum horse kit multiply manual wear grief demand derive alert quiz fault december lava picture immune decade jaguar".to_vec()
    );
    let mut model = recovered(WORDS);
    bip85(&mut model, "WIF key (single private key)");
    assert_eq!(code_of(&model).1, b"L5ZHSrU5auKHKJuK4KnyJM85gERCxjRnBTBe7ZTBdFmSCUjPNArr".to_vec());
    let mut model = recovered(WORDS);
    bip85(&mut model, "Master private key (xprv)");
    assert_eq!(
        code_of(&model).1,
        b"xprv9s21ZrQH143K378o2qoTfJeZGMSGHRkfuyoSebTPGQBH1dsMbt4tBWXVgLYbWkv7PK9C2RvYkJA3VfBjkgdS5rFSagbFicZunndqdRfmmmG".to_vec()
    );
    let mut model = recovered(WORDS);
    bip85(&mut model, "Raw entropy (16-64 bytes)");
    model.act(&Action::Key("\u{F00C}".into())).expect("32 bytes by the OK key");
    assert_eq!(
        code_of(&model).1,
        b"e477d4694160a384b28ee2f72b54edcf0822fd6e1ee1780447455cdbed8f8c45".to_vec()
    );
}

/// The three moments on a phrase of 24 words: 187 bytes of plaintext, 96 digits, 32 bytes.
#[test]
fn the_three_moments_of_a_phrase_of_24_words_say_what_the_legacy_s_say() {
    for (format, message, payload) in [
        ("Plaintext", WORDS_24, WORDS_24.as_bytes().to_vec()),
        // "art" is the word 102 of the list
        ("SeedQR (digits)", &format!("{}0102", "0000".repeat(23)), format!("{}0102", "0000".repeat(23)).into_bytes()),
        ("Compact SeedQR (binary)", HEX_32, vec![0u8; 32]),
    ] {
        let mut model = recovered(WORDS_24);
        mnemonic_qr(&mut model, format);
        assert_eq!(code_of(&model), (message.into(), payload), "{format}");
    }
}

/// The screens around the code are the legacy's: the title and the note the issue found
/// missing on the port are drawn, the message is the text under the code, and "Close" stands
/// at the bottom where the legacy puts it, alone where there is no "Toggle transcribe".
#[test]
fn the_screens_of_the_codes_are_the_legacy_s() {
    let mut model = recovered(WORDS);
    bip85(&mut model, "WIF key (single private key)");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let texts: Vec<(i64, i64, &str)> = vm.labels.iter().map(|l| (l.y, l.h, l.text.as_str())).collect();
    assert_eq!(model.snapshot().title, "Derived private key");
    // the note lowers the message by its height and the 5 px under it
    assert_eq!(texts, [(20, 31, "Derived private key"), (56, 18, "index: 0"), (473, 24, "L5ZHSrU5auKHKJuK4KnyJM85gERCxjRnBTBe7ZTBdFmSCUjPNArr")]);
    assert_eq!((vm.qrs[0].y, vm.qrs[0].h), (103, 350));
    assert_eq!(vm.qrs[0].payload, b"L5ZHSrU5auKHKJuK4KnyJM85gERCxjRnBTBe7ZTBdFmSCUjPNArr");
    // the buttons of QRWithSD: the save over the close
    let buttons: Vec<(i64, i64, &str)> = vm.buttons.iter().map(|b| (b.y, b.h, b.text.as_str())).collect();
    assert_eq!(buttons, [(610, 70, "Save to SD card"), (700, 70, "Close")]);

    // a QRAlert without "Toggle transcribe": Close alone, at the bottom
    let mut model = recovered(WORDS);
    tap(&mut model, "Wallets");
    tap(&mut model, "Default");
    tap(&mut model, "\u{F013} Settings");
    tap(&mut model, "Export wallet descriptor");
    tap(&mut model, "Show QR code");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(model.snapshot().title, "Export wallet Default");
    assert_eq!(vm.labels.iter().map(|l| l.text.as_str()).collect::<Vec<_>>(), ["Export wallet Default", "Scan this QR code with compatible software wallet"]);
    assert_eq!(vm.buttons.iter().map(|b| (b.y, b.text.as_str())).collect::<Vec<_>>(), [(700, "Close")]);
    // the code fills the 450 px the legacy gives it (qr_width=450) as the template's box says
    assert_eq!((vm.qrs[0].x, vm.qrs[0].y, vm.qrs[0].w, vm.qrs[0].h), (65, 80, 350, 350));

    // with "Toggle transcribe": the screen stays and the spacing of the code goes to 3 px and back
    let mut model = recovered(WORDS);
    mnemonic_qr(&mut model, "SeedQR (digits)");
    let before = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(model.snapshot().title, "Your mnemonic as QR code");
    assert_eq!(model.snapshot().message, "000000000000000000000000000000000000000000000003");
    tap(&mut model, "Toggle transcribe");
    assert_eq!(model.state, "qr.mnemonic", "the screen stays");
    assert_eq!(model.str_var("qr_spacing"), "3");
    let spaced = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(spaced.qrs[0].payload, before.qrs[0].payload, "the code is the same");
    tap(&mut model, "Toggle transcribe");
    assert_eq!(model.str_var("qr_spacing"), "0");
    assert_eq!(snapshot_widgets(&model.spec, &model, &model.snapshot()).qrs[0].mx, before.qrs[0].mx);
}

/// What the screens of a code hold of the key leaves with them: the forms of the recovery
/// phrase, and the words, keys and entropy BIP-85 derives are gone once another screen is up,
/// and stay while a popup of the host is over the screen.
#[test]
fn the_payload_leaves_with_its_screen() {
    let mut model = recovered(WORDS);
    bip85(&mut model, "Master private key (xprv)");
    assert!(!model.str_var("bip85 value").is_empty());
    assert!(!model.str_var("qr_message").is_empty());
    let under = model.state.clone();
    // a request of the host over the screen: the popup does not take what the screen holds
    let first = model.host_begin("showaddr wpkh m/84h/1h/0h/0/0");
    assert_eq!(first.map(|snap| snap.state), Some("wallet.address".into()));
    assert!(model.in_host_request());
    assert!(!model.str_var("qr_message").is_empty(), "the screen under keeps its code");
    // the popup closes: the screen of the key is back, with what it held
    tap(&mut model, "Close");
    assert_eq!(model.state, under);
    assert_eq!(code_of(&model).1, b"xprv9s21ZrQH143K378o2qoTfJeZGMSGHRkfuyoSebTPGQBH1dsMbt4tBWXVgLYbWkv7PK9C2RvYkJA3VfBjkgdS5rFSagbFicZunndqdRfmmmG".to_vec());
    tap(&mut model, "Close");
    assert_ne!(model.state, under);
    assert_eq!((model.str_var("bip85 value").as_str(), model.str_var("qr_message").as_str(), model.str_var("qr_message_hex").as_str()), ("", "", ""));
    assert!(snapshot_widgets(&model.spec, &model, &model.snapshot()).qrs.is_empty());
    // a request with a screen over the screen of the code, closed: the request ends and the
    // screen under is back
    let mut model = recovered(WORDS);
    mnemonic_qr(&mut model, "Compact SeedQR (binary)");
    // 16 bytes of zero read as text, and are not the text of the screen: held as hex
    assert_eq!(model.str_var("qr_message_hex"), HEX_16);
    assert_eq!(model.str_var("qr_message"), "");
    tap(&mut model, "Close");
    assert_eq!((model.str_var("qr_message_hex").as_str(), model.str_var("mnemonic qr message").as_str()), ("", ""));

    let mut model = recovered(WORDS);
    mnemonic_qr(&mut model, "Compact SeedQR (binary)");
    assert_eq!(model.str_var("qr_message_hex").len(), 32);
    tap(&mut model, "Close");
    assert_eq!((model.str_var("qr_message_hex").as_str(), model.str_var("mnemonic qr message").as_str()), ("", ""));
}

/// The wallet answers what the screens show, each call as the legacy makes it: the forms of
/// the recovery phrase, the derivations of BIP-85 at another index, and the export of a wallet
/// the host added (the descriptor as it was read, with its checksum).
#[test]
fn the_wallet_answers_the_payloads() {
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(OsEntropy));
    crypto.load_words(WORDS).expect("loaded");
    let (text, bytes) = crypto.seed_qr(specte_model::SeedQr::Compact).expect("the compact form").expect("a key");
    assert_eq!((text.as_str(), bytes.as_slice()), (HEX_16, &[0u8; 16][..]));
    assert_eq!(
        crypto.bip85(specte_model::Bip85::Mnemonic(12), 1),
        Ok(Some("sing slogan bar group gauge sphere rescue fossil loyal vital model desert".into()))
    );
    assert_eq!(
        crypto.bip85(specte_model::Bip85::Hex(16), 0).map(|hex| hex.map(|h| h.len())),
        Ok(Some(32))
    );
    assert_eq!(crypto.wallet_export("No such wallet"), Err("error: Wallet not found".into()));
    // a wallet the host added: the descriptor as the host wrote it, with its first branch, and
    // the label as it named it. The checksum is the one the legacy gives the Default wallet
    // above (the `miniscript` crate's); here it is the same function on both sides, so this
    // asserts the shape and the branch, not the checksum
    const NESTED: &str = "sh(wpkh([73c5da0a/49h/1h/0h]tpubDD7tXK8KeQ3YY83yWq755fHY2JW8Ha8Q765tknUM5rSvjPcGWfUppDFMpQ1ScziKfW3ZNtZvAD7M3u7bSs7HofjTD3KP3YxPK7X6hwV8Rk2/{0,1}/*))";
    crypto.add_wallet("Nested", NESTED).expect("added");
    let export = crypto.wallet_export("Nested").expect("the wallet").expect("an export");
    let branch = "sh(wpkh([73c5da0a/49h/1h/0h]tpubDD7tXK8KeQ3YY83yWq755fHY2JW8Ha8Q765tknUM5rSvjPcGWfUppDFMpQ1ScziKfW3ZNtZvAD7M3u7bSs7HofjTD3KP3YxPK7X6hwV8Rk2/0/*))";
    assert_eq!(export, format!("{{\"descriptor\": \"{}#{}\", \"label\": \"Nested\"}}", branch, checksum(branch)));
    // the Default wallet is still exported as the legacy exports it
    assert_eq!(crypto.wallet_export("Default"), Ok(Some(EXPORT.into())));
    // a locked device derives nothing
    crypto.lock();
    assert_eq!(crypto.bip85(specte_model::Bip85::Wif, 0), Err("error: Device is locked".into()));
    assert_eq!(crypto.seed_qr(specte_model::SeedQr::Plaintext).err(), Some("error: Device is locked".into()));
}
