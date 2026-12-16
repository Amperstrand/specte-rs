//! The ways back that showed a screen twice (#177, #132, #188). Eight rows of the flows pushed a
//! name that was on the stack already: the row that had entered the screen they start from
//! pushed it. The `$pop` of the way back took the second name and left the first, so the
//! screen under showed twice where the legacy shows it once (src/apps/bip85.py:118-142,
//! src/keystore/ram.py:401-411, src/apps/wallets/manager.py:112-146). Seven more rows did the
//! same, on the QR alert of BIP-85, on the storage on flash and on the creation of a wallet from
//! the screen of a master public key (src/apps/bip85.py:112-142, src/keystore/flash.py:275-362,
//! src/apps/xpubs/xpubs.py:349-379). The rows push nothing now, and the way back takes the one
//! entry.
//!
//! spec/stories/ways_back_v1.json walks the same ways as the legacy simulator showed them.
//! What is held here is what a story cannot see: the stack as it was before the detour. Left
//! out: the name screen entered by the `title` of the address screen, since the model takes no
//! click on a title. The way back after a delete on flash is in tests/key_files.rs.

use specte_model::*;
use std::collections::BTreeMap;

const BACK: &str = "\u{F053} Back";
const DONE: &str = "\u{F00C} Done";
const OK_KEY: &str = "\u{F00C}";
const SETTINGS: &str = "\u{F013} Settings";
const EDIT: &str = "\u{F040} Change the name";
const TRASH: &str = "\u{F014} Delete wallet";
const FLASH_STORAGE: &str = "Flash & SD card storage";
const CREATE_WALLET: &str = "\u{F067} Create wallet";

fn click(model: &mut Model, label: &str) {
    model
        .act(&Action::Click(label.into()))
        .unwrap_or_else(|e| panic!("{label:?}: {e}"));
}

fn stack(model: &Model) -> Vec<&str> {
    model.stack.iter().map(String::as_str).collect()
}

fn vars_with(entries: &[(&str, Var)]) -> BTreeMap<String, Var> {
    let mut vars = BTreeMap::new();
    vars.insert("network".into(), Var::Str("regtest".into()));
    for (k, v) in entries {
        vars.insert((*k).to_string(), v.clone());
    }
    vars
}

/// A model at the initial menu of a fresh device, with a key made on it.
fn device_with_a_key() -> Model {
    let mut model = Model::new(Spec::load(), "boot", vars_with(&[]));
    model.act(&Action::Pin("1234".into())).expect("the PIN");
    model.act(&Action::Pin("1234".into())).expect("the PIN");
    click(&mut model, "Generate new key");
    click(&mut model, DONE);
    assert_eq!((model.state.as_str(), stack(&model)), ("menu.main", vec![]));
    model
}

/// A model on the address screen of the wallet Default, with the list as the one entry under it.
fn at_the_wallet() -> Model {
    let mut model = Model::new(
        Spec::load(),
        "wallets.list",
        vars_with(&[("wallets", Var::List(vec!["Default".into()]))]),
    );
    click(&mut model, "Default");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("wallet.address", vec!["wallets.list"])
    );
    model
}

/// A model on the screen of the mnemonic derived by BIP-85, the index left at its default.
fn at_the_bip85_mnemonic() -> Model {
    let mut model = device_with_a_key();
    click(&mut model, "Deterministic derivation (BIP-85)");
    click(&mut model, "12-word mnemonic");
    model.act(&Action::Key(OK_KEY.into())).expect("OK");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("bip85.mnemonic", vec!["menu.main", "bip85.menu"])
    );
    model
}

/// A model on the menu of the storage on flash, over the settings.
fn at_the_storage_of_the_flash() -> Model {
    let mut model = device_with_a_key();
    click(&mut model, "Settings");
    click(&mut model, FLASH_STORAGE);
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("storage.flash", vec!["menu.main", "settings"])
    );
    model
}

/// The key is saved under the name `My key`: the model is on the alert that says so.
fn saved_to_the_flash(model: &mut Model) {
    click(model, "Save key");
    click(model, "Internal flash");
    model.act(&Action::Text("My key".into())).expect("typed");
    click(model, DONE);
    assert_eq!(
        (model.state.as_str(), stack(model)),
        (
            "alert.key_stored",
            vec!["menu.main", "settings", "storage.flash"]
        ),
        "the alert puts no entry of its own on the stack"
    );
}

/// From the alert of the storage to the main menu: the storage menu once, the settings, the
/// main menu.
fn leaves_the_storage(model: &mut Model) {
    click(model, "OK");
    assert_eq!(
        (model.state.as_str(), stack(model)),
        ("storage.flash", vec!["menu.main", "settings"]),
        "the storage menu is back, once"
    );
    click(model, BACK);
    assert_eq!(
        (model.state.as_str(), stack(model)),
        ("settings", vec!["menu.main"]),
        "one Back reaches the settings"
    );
    click(model, BACK);
    assert_eq!(
        (model.state.as_str(), stack(model)),
        ("menu.main", vec![]),
        "one Back more reaches the main menu"
    );
}

/// A model on the screen of the single master public key of the key the stories make.
fn at_the_xpub() -> Model {
    let mut model = device_with_a_key();
    click(&mut model, "Master public keys");
    click(&mut model, "Single key");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("xpub.show", vec!["menu.main", "xpubs.menu"])
    );
    model
}

/// The four screens of BIP-85: Save to SD card, then Close on the alert. The menu of derivation
/// is back with the one entry of the main menu, and Back reaches the main menu.
#[test]
fn the_way_back_from_an_alert_of_a_save_of_bip85_shows_the_menu_once() {
    for (item, derived) in [
        ("12-word mnemonic", "bip85.mnemonic"),
        ("WIF key (single private key)", "bip85.wif"),
        ("Master private key (xprv)", "bip85.xprv"),
        ("Raw entropy (16-64 bytes)", "bip85.entropy"),
    ] {
        let mut model = device_with_a_key();
        click(&mut model, "Deterministic derivation (BIP-85)");
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("bip85.menu", vec!["menu.main"]),
            "{item}"
        );
        click(&mut model, item);
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("numeric.bip85_index", vec!["menu.main", "bip85.menu"]),
            "{item}"
        );
        // an index typed, then OK; the raw entropy asks the number of bytes on a second screen,
        // whose entry starts empty
        model.act(&Action::Digits("1".into())).expect("typed");
        model.act(&Action::Key(OK_KEY.into())).expect("OK");
        if derived == "bip85.entropy" {
            assert_eq!(model.state, "numeric.bip85_bytes", "{item}");
            model.act(&Action::Digits("32".into())).expect("typed");
            model.act(&Action::Key(OK_KEY.into())).expect("OK");
        }
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            (derived, vec!["menu.main", "bip85.menu"]),
            "{item}"
        );
        click(&mut model, "Save to SD card");
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("alert.bip85_saved", vec!["menu.main", "bip85.menu"]),
            "the alert puts no entry of its own on the stack: {item}"
        );
        click(&mut model, "Close");
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("bip85.menu", vec!["menu.main"]),
            "the menu of derivation is back, once: {item}"
        );
        click(&mut model, BACK);
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("menu.main", vec![]),
            "one Back reaches the main menu: {item}"
        );
    }
}

/// The recovery phrase: saved in plaintext, the alert says it is. Back on the alert shows the
/// phrase once more, with the entry of the settings under it, and OK takes that one.
#[test]
fn the_way_back_from_an_alert_of_a_save_in_plaintext_shows_the_recovery_phrase_once() {
    let mut model = device_with_a_key();
    click(&mut model, "Settings");
    assert_eq!(stack(&model), vec!["menu.main"]);
    click(&mut model, "Show recovery phrase");
    click(&mut model, "Confirm");
    assert_eq!(model.state, "pin.enter");
    model.act(&Action::Pin("1234".into())).expect("the PIN");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("mnemonic.export", vec!["menu.main", "settings"])
    );
    click(&mut model, "Save to SD card (plaintext)");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        (
            "prompt.mnemonic_sd_warning",
            vec!["menu.main", "settings", "mnemonic.export"]
        )
    );
    click(&mut model, "Confirm");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        (
            "alert.mnemonic_saved",
            vec!["menu.main", "settings", "mnemonic.export"]
        ),
        "the alert puts no entry of its own on the stack"
    );
    click(&mut model, BACK);
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("mnemonic.export", vec!["menu.main", "settings"]),
        "the recovery phrase is back, once"
    );
    click(&mut model, "OK");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("settings", vec!["menu.main"])
    );
    click(&mut model, BACK);
    assert_eq!((model.state.as_str(), stack(&model)), ("menu.main", vec![]));
}

/// Cancel on the warning of the plaintext save: the prompt is over the export screen and is
/// closed onto it, with nothing left to take at OK.
#[test]
fn cancel_on_the_warning_of_the_plaintext_save_leaves_the_export_under_it() {
    let mut model = device_with_a_key();
    click(&mut model, "Settings");
    click(&mut model, "Show recovery phrase");
    click(&mut model, "Confirm");
    model.act(&Action::Pin("1234".into())).expect("the PIN");
    click(&mut model, "Save to SD card (plaintext)");
    click(&mut model, "Cancel");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("mnemonic.export", vec!["menu.main", "settings"])
    );
    click(&mut model, "OK");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("settings", vec!["menu.main"])
    );
}

/// The name screen of a wallet, by Back and by Done: the wallets list is back with the entry
/// of the wallet gone, and one Back leaves it; a second visit finds the list as the first did.
#[test]
fn the_way_back_from_the_name_screen_of_a_wallet_shows_the_list_once() {
    for leaving in [BACK, DONE] {
        let mut model = at_the_wallet();
        click(&mut model, SETTINGS);
        click(&mut model, EDIT);
        assert_eq!(
            stack(&model),
            vec!["wallets.list"],
            "the detour put no entry of its own on the stack"
        );
        model.act(&Action::Text("Renamed".into())).expect("typed");
        click(&mut model, leaving);
        let named = if leaving == DONE {
            "Renamed"
        } else {
            "Default"
        };
        assert_eq!(
            (
                model.state.as_str(),
                model.str_var("wallet.name").as_str(),
                stack(&model)
            ),
            ("wallets.list", named, vec![]),
            "the list is back with the wallet's entry gone: {leaving:?}"
        );
        click(&mut model, BACK);
        assert_eq!(
            model.state, "menu.main",
            "one Back leaves the list: {leaving:?}"
        );
    }
    // twice in a row
    let mut model = at_the_wallet();
    for _ in 0..2 {
        click(&mut model, SETTINGS);
        click(&mut model, EDIT);
        click(&mut model, BACK);
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("wallets.list", vec![])
        );
        click(&mut model, "Default");
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("wallet.address", vec!["wallets.list"])
        );
    }
    click(&mut model, "Close");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("wallets.list", vec![])
    );
    click(&mut model, BACK);
    assert_eq!(model.state, "menu.main");
}

/// The prompt of the delete, by Cancel and by Confirm: the wallets list is back with the entry
/// of the wallet gone, and one Back leaves it.
#[test]
fn the_way_back_from_the_prompt_of_the_delete_shows_the_list_once() {
    for (answer, wallets) in [("Cancel", vec!["Default"]), ("Confirm", vec![])] {
        let mut model = at_the_wallet();
        click(&mut model, SETTINGS);
        click(&mut model, TRASH);
        assert_eq!(
            stack(&model),
            vec!["wallets.list"],
            "the detour put no entry of its own on the stack"
        );
        click(&mut model, answer);
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("wallets.list", vec![]),
            "the list is back with the wallet's entry gone: {answer}"
        );
        let kept: Vec<String> = model
            .snapshot()
            .buttons
            .iter()
            .map(|b| normalize_label(&b.text))
            .filter(|t| t != "Back")
            .collect();
        assert_eq!(kept, wallets, "what the list names after {answer}");
        click(&mut model, BACK);
        assert_eq!(
            model.state, "menu.main",
            "one Back leaves the list: {answer}"
        );
    }
}

/// The QR alert of BIP-85: Close shows the menu of derivation once, with the one entry of the
/// main menu, and Back reaches the main menu (#188). The legacy goes the same way
/// (src/apps/bip85.py:112-142).
#[test]
fn the_way_back_from_the_qr_alert_of_bip85_shows_the_menu_once() {
    let mut model = at_the_bip85_mnemonic();
    click(&mut model, "Show QR code");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("bip85.qr", vec!["menu.main", "bip85.menu"]),
        "the QR alert puts no entry of its own on the stack"
    );
    click(&mut model, "Close");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("bip85.menu", vec!["menu.main"]),
        "the menu of derivation is back, once"
    );
    click(&mut model, BACK);
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("menu.main", vec![]),
        "one Back reaches the main menu"
    );

    // twice in a row: the second visit finds the menu of derivation as the first one did
    let mut model = device_with_a_key();
    click(&mut model, "Deterministic derivation (BIP-85)");
    for _ in 0..2 {
        click(&mut model, "12-word mnemonic");
        model.act(&Action::Key(OK_KEY.into())).expect("OK");
        click(&mut model, "Show QR code");
        click(&mut model, "Close");
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("bip85.menu", vec!["menu.main"])
        );
    }
    click(&mut model, BACK);
    assert_eq!((model.state.as_str(), stack(&model)), ("menu.main", vec![]));
}

/// The storage on flash: OK on the alert of a save shows the storage menu once, with the entry
/// of the settings under it; Back reaches the settings, and one Back more the main menu
/// (#188). The legacy goes the same way (src/keystore/flash.py:275-362). The second save finds
/// the storage menu as the first one did.
#[test]
fn the_way_back_from_an_alert_of_the_storage_shows_the_storage_menu_once() {
    let mut model = at_the_storage_of_the_flash();
    saved_to_the_flash(&mut model);
    leaves_the_storage(&mut model);
    let mut model = at_the_storage_of_the_flash();
    for _ in 0..2 {
        saved_to_the_flash(&mut model);
        click(&mut model, "OK");
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("storage.flash", vec!["menu.main", "settings"]),
            "the storage menu is back, once"
        );
        click(&mut model, BACK);
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("settings", vec!["menu.main"])
        );
        click(&mut model, FLASH_STORAGE);
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("storage.flash", vec!["menu.main", "settings"])
        );
    }
    click(&mut model, BACK);
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("settings", vec!["menu.main"])
    );
    click(&mut model, BACK);
    assert_eq!((model.state.as_str(), stack(&model)), ("menu.main", vec![]));
}

/// A wallet made from the screen of a master public key: Back on the menu of the types, and
/// Back on the name screen, show the menu of the keys once, without the screen of the key and
/// without the menu of the types, as the legacy does (src/apps/xpubs/xpubs.py:349-379); one Back
/// more reaches the main menu (#188).
#[test]
fn the_way_back_from_the_creation_of_a_wallet_shows_the_menu_of_the_keys_once() {
    for name_screen in [false, true] {
        let mut model = at_the_xpub();
        click(&mut model, CREATE_WALLET);
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("xpubs.create_wallet", vec!["menu.main", "xpubs.menu"]),
            "the menu of the types puts no entry of its own on the stack"
        );
        if name_screen {
            click(&mut model, "Legacy");
            assert_eq!(
                (model.state.as_str(), stack(&model)),
                ("wallet.name_input", vec!["menu.main", "xpubs.menu"]),
                "the name screen puts no entry of its own on the stack"
            );
        }
        click(&mut model, BACK);
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("xpubs.menu", vec!["menu.main"]),
            "the menu of the keys is back, once: from the name screen = {name_screen}"
        );
        click(&mut model, BACK);
        assert_eq!(
            (model.state.as_str(), stack(&model)),
            ("menu.main", vec![]),
            "one Back reaches the main menu: from the name screen = {name_screen}"
        );
    }
}

/// A wallet made from the screen of a master public key, the chain walked to its end
/// (src/apps/xpubs/xpubs.py:378-387, src/apps/wallets/manager.py:671-681): Done on the name
/// screen is taken once a name is typed and shows the confirmation of the wallet. The row
/// pushes nothing, so Confirm is back on the menu of the keys once, the wallet made, and one
/// Back more reaches the main menu. The story `xpubs.wallet_confirm` stops on the confirmation:
/// the wallet of the port makes no wallet on the device yet. Until #124 the row of Done was one
/// no model took: its guard named the variable of the name with its spaces.
#[test]
fn the_wallet_made_from_the_screen_of_a_key_is_back_on_the_menu_of_the_keys_once() {
    let mut model = at_the_xpub();
    let mut made = match model.vars.get("wallets") {
        Some(Var::List(wallets)) => wallets.clone(),
        other => panic!("the wallets before: {other:?}"),
    };
    click(&mut model, CREATE_WALLET);
    click(&mut model, "Legacy");
    // Done with nothing typed: the legacy refuses the key (`min_length=1`), the screen stays
    let refused = model
        .act(&Action::Click(DONE.into()))
        .expect_err("Done with nothing typed");
    assert!(refused.contains("wallet.name_input"), "{refused}");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("wallet.name_input", vec!["menu.main", "xpubs.menu"])
    );
    model.act(&Action::Text("My wallet".into())).expect("typed");
    click(&mut model, DONE);
    assert_eq!(
        (
            model.state.as_str(),
            model.snapshot().title.as_str(),
            stack(&model)
        ),
        (
            "wallet.confirm",
            "Add wallet \"My wallet\"?",
            vec!["menu.main", "xpubs.menu"]
        ),
        "the confirmation puts no entry of its own on the stack"
    );
    click(&mut model, "Confirm");
    made.push("My wallet".into());
    assert_eq!(
        model.vars.get("wallets"),
        Some(&Var::List(made)),
        "the wallet is made, after the ones there"
    );
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("xpubs.menu", vec!["menu.main"]),
        "the menu of the keys is back, once"
    );
    click(&mut model, BACK);
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("menu.main", vec![]),
        "one Back reaches the main menu"
    );
}

/// The seven rows as the compiled tables hold them, the row of the delete included: a `select`
/// that a click on the file of the list takes (tests/key_files.rs) (#188).
#[test]
fn the_seven_rows_push_nothing() {
    let spec = Spec::load();
    for (from, to, kind) in [
        ("bip85.mnemonic", "bip85.qr", "click"),
        ("storage.name", "alert.key_stored", "click"),
        ("prompt.file_exists", "alert.key_stored", "click"),
        ("storage.select_file", "alert.key_deleted", "select"),
        ("xpub.show", "xpubs.create_wallet", "click"),
        ("xpubs.create_wallet", "wallet.name_input", "click"),
        ("wallet.name_input", "wallet.confirm", "click"),
    ] {
        let rows: Vec<&Transition> = spec
            .transitions
            .iter()
            .filter(|t| {
                t.from == from && t.to.as_deref() == Some(to) && t.do_.as_deref() == Some(kind)
            })
            .collect();
        assert_eq!(rows.len(), 1, "{from} -> {to}");
        assert!(
            rows[0].push.is_none(),
            "{from} -> {to} pushes {:?}",
            rows[0].push
        );
    }
}
