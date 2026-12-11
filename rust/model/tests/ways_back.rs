//! The ways back that showed a screen twice (#177, #132). Eight rows of the flows pushed a
//! name that was on the stack already: the row that had entered the screen they start from
//! pushed it. The `$pop` of the way back took the second name and left the first, so the
//! screen under showed twice where the legacy shows it once (src/apps/bip85.py:118-142,
//! src/keystore/ram.py:401-411, src/apps/wallets/manager.py:112-146). The rows push nothing
//! now, and the way back takes the one entry.
//!
//! spec/stories/ways_back_v1.json walks the same ways as the legacy simulator showed them.
//! What is held here is what a story cannot see: the stack as it was before the detour. The
//! name screen entered by the `title` of the address screen is left out: the model takes no
//! click on a title.

use specte_model::*;
use std::collections::BTreeMap;

const BACK: &str = "\u{F053} Back";
const DONE: &str = "\u{F00C} Done";
const OK_KEY: &str = "\u{F00C}";
const SETTINGS: &str = "\u{F013} Settings";
const EDIT: &str = "\u{F040} Change the name";
const TRASH: &str = "\u{F014} Delete wallet";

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
    assert_eq!((model.state.as_str(), stack(&model)), ("wallet.address", vec!["wallets.list"]));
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
        assert_eq!((model.state.as_str(), stack(&model)), ("bip85.menu", vec!["menu.main"]), "{item}");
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
        ("prompt.mnemonic_sd_warning", vec!["menu.main", "settings", "mnemonic.export"])
    );
    click(&mut model, "Confirm");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("alert.mnemonic_saved", vec!["menu.main", "settings", "mnemonic.export"]),
        "the alert puts no entry of its own on the stack"
    );
    click(&mut model, BACK);
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("mnemonic.export", vec!["menu.main", "settings"]),
        "the recovery phrase is back, once"
    );
    click(&mut model, "OK");
    assert_eq!((model.state.as_str(), stack(&model)), ("settings", vec!["menu.main"]));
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
    assert_eq!((model.state.as_str(), stack(&model)), ("settings", vec!["menu.main"]));
}

/// The name screen of a wallet, by Back and by Done: the wallets list is back with the entry
/// of the wallet gone, and one Back leaves it; a second visit finds the list as the first did.
#[test]
fn the_way_back_from_the_name_screen_of_a_wallet_shows_the_list_once() {
    for leaving in [BACK, DONE] {
        let mut model = at_the_wallet();
        click(&mut model, SETTINGS);
        click(&mut model, EDIT);
        assert_eq!(stack(&model), vec!["wallets.list"], "the detour put no entry of its own on the stack");
        model.act(&Action::Text("Renamed".into())).expect("typed");
        click(&mut model, leaving);
        let named = if leaving == DONE { "Renamed" } else { "Default" };
        assert_eq!(
            (model.state.as_str(), model.str_var("wallet.name").as_str(), stack(&model)),
            ("wallets.list", named, vec![]),
            "the list is back with the wallet's entry gone: {leaving:?}"
        );
        click(&mut model, BACK);
        assert_eq!(model.state, "menu.main", "one Back leaves the list: {leaving:?}");
    }
    // twice in a row
    let mut model = at_the_wallet();
    for _ in 0..2 {
        click(&mut model, SETTINGS);
        click(&mut model, EDIT);
        click(&mut model, BACK);
        assert_eq!((model.state.as_str(), stack(&model)), ("wallets.list", vec![]));
        click(&mut model, "Default");
        assert_eq!((model.state.as_str(), stack(&model)), ("wallet.address", vec!["wallets.list"]));
    }
    click(&mut model, "Close");
    assert_eq!((model.state.as_str(), stack(&model)), ("wallets.list", vec![]));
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
        assert_eq!(stack(&model), vec!["wallets.list"], "the detour put no entry of its own on the stack");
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
        assert_eq!(model.state, "menu.main", "one Back leaves the list: {answer}");
    }
}
