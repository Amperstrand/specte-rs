//! The clicks on a menu: an entry of a templated menu, a button the screen does not draw, and the case of a section title.

use super::*;

/// A tap lands on a button that is drawn: a click that names no button of a templated menu
/// is refused with the line of the rows and changes nothing, where a generic placeholder
/// took any label, as the entry the screen that follows reads (#52), and a wallet of the
/// list opened under the name that was clicked; the row of the network switch takes the
/// label the screen shows, not any label that begins like it; and the rows that compare
/// with a variable or with the names of the networks are refused the same way.
#[test]
fn a_click_that_names_no_button_of_the_screen_is_refused() {
    let line = "no transition for \"click\" in state ";
    let (mut model, _) = vm_of("wallets.list");
    model.set(
        "wallets",
        Var::List(vec!["Default".into(), "Savings".into()]),
    );
    let name = model.str_var("wallet.name");
    let err = model
        .act(&Action::Click("No such wallet".into()))
        .expect_err("names no wallet");
    assert_eq!(err, format!("{line}\"wallets.list\""));
    assert_eq!(
        (model.state.as_str(), model.str_var("wallet.name")),
        ("wallets.list", name)
    );
    let (mut model, _) = vm_of("bip85.menu");
    let item = model.str_var("bip85.item");
    let err = model
        .act(&Action::Click("No such entropy".into()))
        .expect_err("names no entry of the menu");
    assert_eq!(err, format!("{line}\"bip85.menu\""));
    assert_eq!(
        (model.state.as_str(), model.str_var("bip85.item")),
        ("bip85.menu", item)
    );
    let err = model
        .act(&Action::Click("12-word".into()))
        .expect_err("begins like an entry of the menu");
    assert_eq!(err, format!("{line}\"bip85.menu\""));
    let (mut model, _) = vm_of("wallets.list");
    model.set(
        "wallets",
        Var::List(vec!["Default".into(), "Savings (watch-only)".into()]),
    );
    let err = model
        .act(&Action::Click("Savings".into()))
        .expect_err("names the wallet without what the list adds");
    assert_eq!(err, format!("{line}\"wallets.list\""));
    let (mut model, _) = vm_of("menu.mnemonic_qr_format");
    let err = model
        .act(&Action::Click("No such format".into()))
        .expect_err("names no format");
    assert_eq!(err, format!("{line}\"menu.mnemonic_qr_format\""));
    assert_eq!(model.state, "menu.mnemonic_qr_format");
    let (mut model, _) = vm_of("settings");
    model.set("network", Var::Str("main".into()));
    for label in [
        "Switch network (Nowhere)",
        "Switch network",
        "Switch network to Nowhere",
    ] {
        let err = model
            .act(&Action::Click(label.into()))
            .expect_err("begins like the label of the screen");
        assert_eq!(err, format!("{line}\"settings\""), "{label}");
    }
    assert_eq!((model.state.as_str(), model.stack.len()), ("settings", 0));
    let (mut model, _) = vm_of("settings.network");
    let err = model
        .act(&Action::Click("No such network".into()))
        .expect_err("names no network");
    assert_eq!(err, format!("{line}\"settings.network\""));
    let (mut model, _) = vm_of("menu.init");
    let err = model
        .act(&Action::Click("No such key button".into()))
        .expect_err("names no button of the key menu");
    assert_eq!(err, format!("{line}\"menu.init\""));
}

/// The click that names an entry of a templated menu is that entry: the wallet it names
/// (`spec/flows/wallets.json`, the `{{wallet name}}` row of `wallets.list`), also in the
/// section of the wallets that are watched only, the item and its count of words
/// (`{{item}}` of `bip85.menu`), the formats (`{{format}}` of `menu.mnemonic_qr_format`
/// and of `menu.sd_qr_format`), the type of a wallet (`{{type}}` of `xpubs.create_wallet`),
/// the derivation (`{{key}}` of `xpubs.menu_more`), the medium (`{{media}}` of
/// `storage.media`), the network switch by the label the screen shows (`{{network_short}}`
/// of `settings`), a network by its name (`{{network item}}`), and the back button of the
/// menu; a label that the screen draws in the colours of LVGL is named as the screen
/// shows it.
#[test]
fn a_click_on_an_entry_of_a_templated_menu_is_that_entry() {
    let (mut model, _) = vm_of("wallets.list");
    model.set(
        "wallets",
        Var::List(vec!["Default".into(), "Savings".into()]),
    );
    let shown = model
        .act(&Action::Click("Savings".into()))
        .expect("the second wallet");
    assert_eq!(
        (shown.state.as_str(), model.str_var("wallet.name").as_str()),
        ("wallet.address", "Savings")
    );
    let (mut model, _) = vm_of("bip85.menu");
    let shown = model
        .act(&Action::Click("24-word mnemonic".into()))
        .expect("the third entry");
    assert_eq!(shown.state, "numeric.bip85_index");
    assert_eq!(
        (
            model.str_var("bip85.item").as_str(),
            model.str_var("n").as_str()
        ),
        ("2", "24")
    );
    let (mut model, _) = vm_of("menu.mnemonic_qr_format");
    let shown = model
        .act(&Action::Click("Plaintext".into()))
        .expect("the third format");
    assert_eq!(shown.state, "qr.mnemonic");
    let (mut model, _) = vm_of("menu.main");
    model
        .act(&Action::Click("Settings".into()))
        .expect("the settings of the menu");
    model
        .act(&Action::Click("Switch network (Mainnet)".into()))
        .expect("the label of the network by default");
    assert_eq!(model.state, "settings.network");
    let shown = model
        .act(&Action::Click("Testnet".into()))
        .expect("a name of a network");
    assert_eq!(
        (shown.state.as_str(), model.str_var("network").as_str()),
        ("settings", "test")
    );
    let shown = model
        .act(&Action::Click("Switch network (Testnet)".into()))
        .expect("the label follows the network");
    assert_eq!(shown.state, "settings.network");
    let (mut model, _) = vm_of("wallets.list");
    model.set(
        "wallets",
        Var::List(vec!["Default".into(), "Savings (watch-only)".into()]),
    );
    let shown = model
        .act(&Action::Click("Savings (watch-only)".into()))
        .expect("the wallet that is watched only");
    assert_eq!(
        (shown.state.as_str(), model.str_var("wallet.name").as_str()),
        ("wallet.address", "Savings (watch-only)")
    );
    let (mut model, _) = vm_of("bip85.menu");
    let shown = model
        .act(&Action::Click("\u{F053} Back".into()))
        .expect("the back button of the menu");
    assert_eq!(shown.state, "menu.main");
    let (mut model, _) = vm_of("menu.sd_qr_format");
    let shown = model
        .act(&Action::Click("Legacy BCUR".into()))
        .expect("the third format of the SD card");
    assert_eq!(shown.state, "alert.tx_signed");
    let (mut model, _) = vm_of("storage.media");
    let shown = model
        .act(&Action::Click("Internal flash".into()))
        .expect("the internal flash");
    assert_eq!(
        (shown.state.as_str(), model.str_var("media").as_str()),
        ("storage.name", "flash")
    );
    let (mut model, _) = vm_of("xpubs.create_wallet");
    let shown = model
        .act(&Action::Click("Native Segwit".into()))
        .expect("the type of the wallet");
    assert_eq!(
        (shown.state.as_str(), model.str_var("wallet.type").as_str()),
        ("wallet.name_input", "Native Segwit")
    );
    let (mut model, _) = vm_of("xpubs.menu_more");
    let shown = model
        .act(&Action::Click("Single Native Segwit\nm/84h/0h/0h".into()))
        .expect("the first key of the menu, as the screen writes it on two lines");
    assert_eq!(
        (shown.state.as_str(), model.str_var("derivation").as_str()),
        ("xpub.show", "m/84h/{{coin}}h/{{account}}h")
    );
    let mut spec = Spec::load();
    spec.menus.get_mut("bip85.menu").unwrap().items[1].label =
        Some("#708092 12-word mnemonic #".into());
    let mut model = Model::new(spec, "bip85.menu", BTreeMap::new());
    let shown = model
        .act(&Action::Click("12-word mnemonic".into()))
        .expect("the entry as the screen shows it");
    assert_eq!(
        (shown.state.as_str(), model.str_var("n").as_str()),
        ("numeric.bip85_index", "12")
    );
}

/// A section title is uppercased as the legacy's MicroPython does, for ASCII only
/// (`text.upper()` of `src/gui/screens/menu.py`; on its simulator `é` stays as it is):
/// the labels of the state and of the view model say the same.
#[test]
fn a_section_title_is_uppercased_for_ascii_only() {
    let mut spec = Spec::load();
    let menu = spec
        .menus
        .get_mut("bip85.menu")
        .expect("the menu of BIP-85");
    let titled = menu
        .items
        .iter_mut()
        .find(|it| it.section.is_some())
        .expect("a section");
    assert_eq!(titled.section.as_deref(), Some("Mnemonics"));
    titled.section = Some("clés WIF".to_string());
    let model = Model::new(spec, "bip85.menu", BTreeMap::new());
    let state = model.spec.states["bip85.menu"].clone();
    assert_eq!(model.labels_of(&state)[0], "CLéS WIF");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert!(
        vm.labels.iter().any(|label| label.text == "CLéS WIF"),
        "{:?}",
        vm.labels
    );
}

#[test]
fn repeated_wallet_menu_items_draw_buttons_from_the_snapshot() {
    let (mut model, _) = vm_of("wallets.list");
    model.set(
        "wallets",
        Var::List(vec![
            "Default".into(),
            "Savings".into(),
            "Watched (watch-only)".into(),
        ]),
    );
    let snap = model.snapshot();
    let vm = snapshot_widgets(&model.spec, &model, &snap);
    let drawn_buttons: Vec<&str> = vm.buttons.iter().map(|b| b.text.as_str()).collect();
    assert_eq!(
        drawn_buttons,
        ["Default", "Savings", "Watched (watch-only)", "Back"]
    );
    assert_eq!(
        drawn_buttons,
        snap.buttons
            .iter()
            .map(|b| plain(&b.text))
            .collect::<Vec<_>>()
    );
    assert!(vm.labels.iter().any(|l| l.text == "YOUR WALLETS"));
    assert_eq!(vm.buttons.last().unwrap().y, 700);
}
