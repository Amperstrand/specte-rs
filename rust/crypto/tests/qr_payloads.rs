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
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
/// The phrase of 24 words of BIP-39's vector: 32 bytes of zero entropy.
const WORDS_24: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art";

/// The code of the export of the Default wallet (`export_menu`, src/apps/wallets/wallet.py:78-87).
const EXPORT: &str = "{\"descriptor\": \"wpkh([73c5da0a/84h/1h/0h]tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M/0/*)#evh9fu0w\", \"label\": \"Default\"}";
/// What the screen of the entropy shows under its code (`hexlify`, src/keystore/ram.py:392).
const HEX_16: &str = "00000000000000000000000000000000";
const HEX_32: &str = "0000000000000000000000000000000000000000000000000000000000000000";

/// The checksum of the Output Script Descriptor (BIP-380), the crate's.
fn checksum(descriptor: &str) -> String {
    specte_wallet::descriptor::add_checksum(descriptor)
        .expect("a checksum")
        .split('#')
        .nth(1)
        .expect("#checksum")
        .to_string()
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
    Model::with_crypto(
        Spec::load(),
        "menu.main",
        vars,
        Box::new(Ticking(0)),
        Box::new(crypto),
    )
}

fn tap(model: &mut Model, label: &str) {
    model
        .act(&Action::Click(label.into()))
        .unwrap_or_else(|refused| panic!("{label}: {refused}"));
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
    model
        .act(&Action::Key("\u{F00C}".into()))
        .expect("the index by its OK key");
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
    assert_eq!(
        code_of(&model),
        (
            "Scan this QR code with compatible software wallet".into(),
            EXPORT.as_bytes().to_vec()
        )
    );

    for (format, message, payload) in [
        ("Plaintext", WORDS, WORDS.as_bytes().to_vec()),
        (
            "SeedQR (digits)",
            "000000000000000000000000000000000000000000000003",
            b"000000000000000000000000000000000000000000000003".to_vec(),
        ),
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
        (
            "prosper short ramp prepare exchange stove life snack client enough purpose fold"
                .into(),
            b"prosper short ramp prepare exchange stove life snack client enough purpose fold"
                .to_vec()
        )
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
    assert_eq!(
        code_of(&model).1,
        b"L5ZHSrU5auKHKJuK4KnyJM85gERCxjRnBTBe7ZTBdFmSCUjPNArr".to_vec()
    );
    let mut model = recovered(WORDS);
    bip85(&mut model, "Master private key (xprv)");
    assert_eq!(
        code_of(&model).1,
        b"xprv9s21ZrQH143K378o2qoTfJeZGMSGHRkfuyoSebTPGQBH1dsMbt4tBWXVgLYbWkv7PK9C2RvYkJA3VfBjkgdS5rFSagbFicZunndqdRfmmmG".to_vec()
    );
    let mut model = recovered(WORDS);
    bip85(&mut model, "Raw entropy (16-64 bytes)");
    model
        .act(&Action::Key("\u{F00C}".into()))
        .expect("32 bytes by the OK key");
    assert_eq!(model.state, "bip85.entropy");
    assert_eq!(
        code_of(&model).1,
        b"e477d4694160a384b28ee2f72b54edcf0822fd6e1ee1780447455cdbed8f8c45".to_vec()
    );
    // another index and another count are derived the same way: what `embit.bip85` gives for the
    // test mnemonic (the vectors of `rust/wallet/src/bip85.rs`, taken from the firmware's module)
    let mut model = recovered(WORDS);
    bip85(&mut model, "Raw entropy (16-64 bytes)");
    assert_eq!(model.state, "numeric.bip85_bytes");
    model.act(&Action::Digits("16".into())).expect("16 bytes");
    model
        .act(&Action::Key("\u{F00C}".into()))
        .expect("the count by its OK key");
    assert_eq!(model.snapshot().title, "Derived 16-byte entropy");
    assert_eq!(
        code_of(&model).1,
        b"866a12e42e31a09aa8ca4f25a02e999e".to_vec()
    );
    let mut model = recovered(WORDS);
    tap(&mut model, "Deterministic derivation (BIP-85)");
    tap(&mut model, "Raw entropy (16-64 bytes)");
    model.act(&Action::Digits("2".into())).expect("the index 2");
    model
        .act(&Action::Key("\u{F00C}".into()))
        .expect("the index by its OK key");
    model.act(&Action::Digits("64".into())).expect("64 bytes");
    model
        .act(&Action::Key("\u{F00C}".into()))
        .expect("the count by its OK key");
    assert_eq!(model.state, "bip85.entropy");
    assert_eq!(
        code_of(&model).1,
        b"42e2903174aaa69f66ec8dd26610bbf26a91925a6e813195a97c1e0149431c622a8ab0a8d874518b688de7b0b33a0f33c981e31b8b9aadf195db1628ab69f82b".to_vec()
    );
    let mut model = recovered(WORDS);
    tap(&mut model, "Deterministic derivation (BIP-85)");
    tap(&mut model, "WIF key (single private key)");
    model.act(&Action::Digits("1".into())).expect("the index 1");
    model
        .act(&Action::Key("\u{F00C}".into()))
        .expect("the index by its OK key");
    assert_eq!(model.state, "bip85.wif");
    assert_eq!(
        code_of(&model).1,
        b"L56n7eTvwZXAiSwCPbAbVCe6ocJVC8BdkoBJmTStyms8t4odFKKy".to_vec()
    );
}

/// The three moments on a phrase of 24 words: 187 bytes of plaintext, 96 digits, 32 bytes.
#[test]
fn the_three_moments_of_a_phrase_of_24_words_say_what_the_legacy_s_say() {
    for (format, message, payload) in [
        ("Plaintext", WORDS_24, WORDS_24.as_bytes().to_vec()),
        // "art" is the word 102 of the list
        (
            "SeedQR (digits)",
            &format!("{}0102", "0000".repeat(23)),
            format!("{}0102", "0000".repeat(23)).into_bytes(),
        ),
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
    let texts: Vec<(i64, i64, &str)> = vm
        .labels
        .iter()
        .map(|l| (l.y, l.h, l.text.as_str()))
        .collect();
    assert_eq!(model.snapshot().title, "Derived private key");
    // the note lowers the message by its height and the 5 px under it
    assert_eq!(
        texts,
        [
            (20, 31, "Derived private key"),
            (56, 18, "index: 0"),
            (
                473,
                24,
                "L5ZHSrU5auKHKJuK4KnyJM85gERCxjRnBTBe7ZTBdFmSCUjPNArr"
            )
        ]
    );
    assert_eq!((vm.qrs[0].y, vm.qrs[0].h), (103, 350));
    assert_eq!(
        vm.qrs[0].payload,
        b"L5ZHSrU5auKHKJuK4KnyJM85gERCxjRnBTBe7ZTBdFmSCUjPNArr"
    );
    // the buttons of QRWithSD: the save over the close
    let buttons: Vec<(i64, i64, &str)> = vm
        .buttons
        .iter()
        .map(|b| (b.y, b.h, b.text.as_str()))
        .collect();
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
    assert_eq!(
        vm.labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        [
            "Export wallet Default",
            "Scan this QR code with compatible software wallet"
        ]
    );
    assert_eq!(
        vm.buttons
            .iter()
            .map(|b| (b.y, b.text.as_str()))
            .collect::<Vec<_>>(),
        [(700, "Close")]
    );
    // the code fills the 450 px the legacy gives it (qr_width=450) as the template's box says
    assert_eq!(
        (vm.qrs[0].x, vm.qrs[0].y, vm.qrs[0].w, vm.qrs[0].h),
        (65, 80, 350, 350)
    );

    // with "Toggle transcribe": the screen stays and the spacing of the code goes to 3 px and back
    let mut model = recovered(WORDS);
    mnemonic_qr(&mut model, "SeedQR (digits)");
    let before = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(model.snapshot().title, "Your mnemonic as QR code");
    assert_eq!(
        model.snapshot().message,
        "000000000000000000000000000000000000000000000003"
    );
    tap(&mut model, "Toggle transcribe");
    assert_eq!(model.state, "qr.mnemonic", "the screen stays");
    assert_eq!(model.str_var("qr_spacing"), "3");
    let spaced = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(
        spaced.qrs[0].payload, before.qrs[0].payload,
        "the code is the same"
    );
    tap(&mut model, "Toggle transcribe");
    assert_eq!(model.str_var("qr_spacing"), "0");
    assert_eq!(
        snapshot_widgets(&model.spec, &model, &model.snapshot()).qrs[0].mx,
        before.qrs[0].mx
    );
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
    assert!(
        !model.str_var("qr_message").is_empty(),
        "the screen under keeps its code"
    );
    // the popup closes: the screen of the key is back, with what it held
    tap(&mut model, "Close");
    assert_eq!(model.state, under);
    assert_eq!(code_of(&model).1, b"xprv9s21ZrQH143K378o2qoTfJeZGMSGHRkfuyoSebTPGQBH1dsMbt4tBWXVgLYbWkv7PK9C2RvYkJA3VfBjkgdS5rFSagbFicZunndqdRfmmmG".to_vec());
    tap(&mut model, "Close");
    assert_ne!(model.state, under);
    assert_eq!(
        (
            model.str_var("bip85 value").as_str(),
            model.str_var("qr_message").as_str(),
            model.str_var("qr_message_hex").as_str()
        ),
        ("", "", "")
    );
    assert!(snapshot_widgets(&model.spec, &model, &model.snapshot())
        .qrs
        .is_empty());
    // a request with a screen over the screen of the code, closed: the request ends and the
    // screen under is back
    let mut model = recovered(WORDS);
    mnemonic_qr(&mut model, "Compact SeedQR (binary)");
    // 16 bytes of zero read as text, and are not the text of the screen: held as hex
    assert_eq!(model.str_var("qr_message_hex"), HEX_16);
    assert_eq!(model.str_var("qr_message"), "");
    tap(&mut model, "Close");
    assert_eq!(
        (
            model.str_var("qr_message_hex").as_str(),
            model.str_var("mnemonic qr message").as_str()
        ),
        ("", "")
    );

    let mut model = recovered(WORDS);
    mnemonic_qr(&mut model, "Compact SeedQR (binary)");
    assert_eq!(model.str_var("qr_message_hex").len(), 32);
    tap(&mut model, "Close");
    assert_eq!(
        (
            model.str_var("qr_message_hex").as_str(),
            model.str_var("mnemonic qr message").as_str()
        ),
        ("", "")
    );
}

/// The wallet answers what the screens show, each call as the legacy makes it: the forms of
/// the recovery phrase, the derivations of BIP-85 at another index, and the export of a wallet
/// the host added (the descriptor as it was read, with its checksum).
#[test]
fn the_wallet_answers_the_payloads() {
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(OsEntropy));
    crypto.load_words(WORDS).expect("loaded");
    let (text, bytes) = crypto
        .seed_qr(specte_model::SeedQr::Compact)
        .expect("the compact form")
        .expect("a key");
    assert_eq!((text.as_str(), bytes.as_slice()), (HEX_16, &[0u8; 16][..]));
    assert_eq!(
        crypto.bip85(specte_model::Bip85::Mnemonic(12), 1),
        Ok(Some(
            "sing slogan bar group gauge sphere rescue fossil loyal vital model desert".into()
        ))
    );
    assert_eq!(
        crypto
            .bip85(specte_model::Bip85::Hex(16), 0)
            .map(|hex| hex.map(|h| h.len())),
        Ok(Some(32))
    );
    assert_eq!(
        crypto.wallet_export("No such wallet"),
        Err("error: Wallet not found".into())
    );
    // a wallet the host added: the descriptor as the host wrote it, with its first branch, and
    // the label as it named it. The checksum is the one the legacy gives the Default wallet
    // above (the `miniscript` crate's); here it is the same function on both sides, so this
    // asserts the shape and the branch, not the checksum
    const NESTED: &str = "sh(wpkh([73c5da0a/49h/1h/0h]tpubDD7tXK8KeQ3YY83yWq755fHY2JW8Ha8Q765tknUM5rSvjPcGWfUppDFMpQ1ScziKfW3ZNtZvAD7M3u7bSs7HofjTD3KP3YxPK7X6hwV8Rk2/{0,1}/*))";
    crypto.add_wallet("Nested", NESTED).expect("added");
    let export = crypto
        .wallet_export("Nested")
        .expect("the wallet")
        .expect("an export");
    let branch = "sh(wpkh([73c5da0a/49h/1h/0h]tpubDD7tXK8KeQ3YY83yWq755fHY2JW8Ha8Q765tknUM5rSvjPcGWfUppDFMpQ1ScziKfW3ZNtZvAD7M3u7bSs7HofjTD3KP3YxPK7X6hwV8Rk2/0/*))";
    assert_eq!(
        export,
        format!(
            "{{\"descriptor\": \"{}#{}\", \"label\": \"Nested\"}}",
            branch,
            checksum(branch)
        )
    );
    // the Default wallet is still exported as the legacy exports it
    assert_eq!(crypto.wallet_export("Default"), Ok(Some(EXPORT.into())));
    // a locked device derives nothing
    crypto.lock();
    assert_eq!(
        crypto.bip85(specte_model::Bip85::Wif, 0),
        Err("error: Device is locked".into())
    );
    assert_eq!(
        crypto.seed_qr(specte_model::SeedQr::Plaintext).err(),
        Some("error: Device is locked".into())
    );
}

/// What the legacy's simulator showed on the screen of a master public key (#199, recorded
/// on 2026-12-11 with `rust/board/tools/qr_payloads.py record`: the widget of its code, its
/// print and two decoders of its picture say the same bytes): the origin before the key in
/// its SLIP-132 form, for the test mnemonic of the spec, on seven derivations.
const XPUB_SINGLE: &str = "[73c5da0a/84h/1h/0h]vpub5Y6cjg78GGuNLsaPhmYsiw4gYX3HoQiRBiSwDaBXKUafCt9bNwWQiitDk5VZ5BVxYnQdwoTyXSs2JHRPAgjAvtbBrf8ZhDYe2jWAqvZVnsc";
const XPUB_TAPROOT: &str = "[73c5da0a/86h/1h/0h]tpubDDfvzhdVV4unsoKt5aE6dcsNsfeWbTgmLZPi8LQDYU2xixrYemMfWJ3BaVneH3u7DBQePdTwhpybaKRU95pi6PMUtLPBJLVQRpzEnjfjZzX";
const XPUB_MULTISIG_NESTED: &str = "[73c5da0a/48h/1h/0h/1h]Upub5TJpKgtw4cBcaAom7tyqG1yU3gSsjTVPkwWuR97vgrChHsT4S6M9d3BJ3jRmUgCUJZ58GUZhkWt6eGUVM7sdizaeuZqvC61TGRSP43VHvGm";
const XPUB_NESTED: &str = "[73c5da0a/49h/1h/0h]upub5EFU65HtV5TeiSHmZZm7FUffBGy8UKeqp7vw43jYbvZPpoVsgU93oac7Wk3u6moKegAEWtGNF8DehrnHtv21XXEMYRUocHqguyjknFHYfgY";
const XPUB_MULTISIG: &str = "[73c5da0a/48h/1h/0h/2h]Vpub5n95dMZrDHj6SeBgJ1oz4Fae2N2eJNuWK3VTKDb2dzGpMFLUHLmtyDfen7AaQxwQ5mZnMyXdVrkEaoMLVTH8FmVBRVWPGFYWhmtDUGehGmq";
const XPUB_CUSTOM: &str = "[73c5da0a/84h/1h/5h/7h]vpub5aWVWDwtCcMDbXxb3daLLcLuu1Wr6YcPmSLFPJ5oifFNYJdYZqYK6F8tCPNHRWByxULMw7ypnPU9yjYf5YXH8UP8C1avqMZKjv577Uks5CA";
const XPUB_24: &str = "[5436d724/84h/1h/0h]vpub5YUZnzeapwnnBwdo1TR1D54futPxtSDcDKkziDzokcjshAFuyLVP7vbHJAUP391ohpes4ur9a3yEH2ybEQVszb2kDybXenKUdn2Fr5H9kyV";
const XPUB_24_PLAIN: &str = "tpubDCWivZp6qaqCALCt8MyLqAb3awnWm4hfbBPjdZqirYFXYeZ5YsfbWVaPacULZTGtK1RPBSZ92UWNjnhL4fB9UVrF2FjgW8cgmBjxPBmB4iB";

/// From the main menu to the screen of a master public key, by the entries of its menus.
fn xpub_screen(model: &mut Model, way: &[&str]) {
    tap(model, "Master public keys");
    for entry in way {
        tap(model, entry);
    }
    assert_eq!(model.state, "xpub.show", "{}", way.join(" > "));
}

/// The code of a master public key is the origin and the key in its SLIP-132 form, as the
/// legacy's is on every derivation (`XPubScreen`, src/apps/xpubs/screens.py:19-24;
/// `show_xpub`, src/apps/xpubs/xpubs.py:280-296): five of the menus, one typed on the
/// keypad, and the key of a phrase of 24 words.
#[test]
fn the_code_of_a_master_public_key_is_the_origin_and_the_slip132_form() {
    let cases: [(&[&str], &str); 6] = [
        (&["Single key"], XPUB_SINGLE),
        // the same derivation as Single key, among the other keys
        (
            &["Show more keys", "Single Native Segwit\nm/84h/1h/0h"],
            XPUB_SINGLE,
        ),
        // taproot has no SLIP-132 form: the canonical key under the origin
        (
            &["Show more keys", "Single Taproot\nm/86h/1h/0h"],
            XPUB_TAPROOT,
        ),
        (
            &["Show more keys", "Single Nested Segwit\nm/49h/1h/0h"],
            XPUB_NESTED,
        ),
        // the other multisig of the menu, m/48h/1h/0h/1h: in the form of a nested account
        (
            &["Show more keys", "Multisig Nested Segwit\nm/48h/1h/0h/1h"],
            XPUB_MULTISIG_NESTED,
        ),
        (&["Multisig"], XPUB_MULTISIG),
    ];
    for (way, said) in cases {
        let mut model = recovered(WORDS);
        xpub_screen(&mut model, way);
        assert_eq!(model.snapshot().title, "Your master public key");
        assert_eq!(
            code_of(&model),
            (said.to_string(), said.as_bytes().to_vec()),
            "{}",
            way.join(" > ")
        );
    }
    // a derivation typed on the keypad of "Enter custom derivation", a key at a time
    let mut model = recovered(WORDS);
    tap(&mut model, "Master public keys");
    tap(&mut model, "Enter custom derivation");
    assert_eq!(model.state, "derivation.input");
    // a wrong digit goes in first and leaves again through the left arrow, as in journey.py
    for key in ["9", "\u{F053}", "8", "4", "h", "1", "h", "5", "h", "7", "h"] {
        model
            .act(&Action::Key(key.into()))
            .unwrap_or_else(|refused| panic!("{key}: {refused}"));
    }
    assert_eq!(model.str_var("account_input"), "84h/1h/5h/7h/");
    let shown = model
        .act(&Action::Key("\u{F00C}".into()))
        .expect("the entry by its OK key");
    assert_eq!(shown.state, "xpub.show");
    assert_eq!(
        code_of(&model),
        (XPUB_CUSTOM.to_string(), XPUB_CUSTOM.as_bytes().to_vec())
    );
    // a phrase of 24 words: BIP-39's vector with an entropy of zero
    let mut model = recovered(WORDS_24);
    xpub_screen(&mut model, &["Single key"]);
    assert_eq!(
        code_of(&model),
        (XPUB_24.to_string(), XPUB_24.as_bytes().to_vec())
    );
}

/// The four positions of the two switches of the screen, as the legacy's simulator showed
/// them to a finger on each (#199): the caption and the code change together, and the screen
/// stays.
#[test]
fn the_switches_of_a_master_public_key_give_four_positions() {
    let mut model = recovered(WORDS);
    xpub_screen(&mut model, &["Single key"]);
    let plain = XPUB_SINGLE
        .strip_prefix("[73c5da0a/84h/1h/0h]")
        .expect("the key in its SLIP-132 form");
    let canonical = "tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M";
    for (caption, said) in [
        ("Use SLIP-132", format!("[73c5da0a/84h/1h/0h]{canonical}")),
        ("Show derivation path", canonical.to_string()),
        ("Use SLIP-132", plain.to_string()),
        ("Show derivation path", XPUB_SINGLE.to_string()),
    ] {
        let shown = model
            .act(&Action::Click(caption.into()))
            .unwrap_or_else(|refused| panic!("{caption}: {refused}"));
        assert_eq!(shown.state, "xpub.show", "the screen stays");
        assert_eq!(code_of(&model), (said.clone(), said.into_bytes()));
    }
    // a phrase of 24 words at the same four positions
    let mut model = recovered(WORDS_24);
    xpub_screen(&mut model, &["Single key"]);
    let plain = XPUB_24
        .strip_prefix("[5436d724/84h/1h/0h]")
        .expect("the key in its SLIP-132 form");
    for (caption, said) in [
        (
            "Use SLIP-132",
            format!("[5436d724/84h/1h/0h]{XPUB_24_PLAIN}"),
        ),
        ("Show derivation path", XPUB_24_PLAIN.to_string()),
        ("Use SLIP-132", plain.to_string()),
        ("Show derivation path", XPUB_24.to_string()),
    ] {
        let shown = model
            .act(&Action::Click(caption.into()))
            .expect("the switch");
        assert_eq!(shown.state, "xpub.show");
        assert_eq!(
            code_of(&model),
            (said.clone(), said.into_bytes()),
            "{caption}"
        );
    }
}

/// Where the path has no SLIP-132 form the legacy draws no switch for it
/// (src/apps/xpubs/screens.py:38-44): the click is refused, and the key stays canonical.
#[test]
fn a_path_without_a_slip132_form_has_no_switch() {
    let mut model = recovered(WORDS);
    xpub_screen(
        &mut model,
        &["Show more keys", "Single Taproot\nm/86h/1h/0h"],
    );
    assert_eq!(
        model.act(&Action::Click("Use SLIP-132".into())),
        Err("no transition for \"click\" in state \"xpub.show\"".into())
    );
    let shown = model
        .act(&Action::Click("Show derivation path".into()))
        .expect("the switch of the path");
    assert_eq!(
        code_of(&model).0,
        XPUB_TAPROOT
            .strip_prefix("[73c5da0a/86h/1h/0h]")
            .expect("the origin")
    );
    assert_eq!(shown.state, "xpub.show");
}
