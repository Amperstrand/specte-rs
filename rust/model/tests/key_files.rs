//! The list of the files of the keystore on the flash, and the click that chooses one of them.
//! `select_file` of the legacy lists the files it saved, by name, or the line that says there
//! is none, and returns the file chosen; `delete_mnemonic` removes that file
//! (src/keystore/flash.py:270-306). The model listed the wallets there, and no action of its
//! took the `select` row (#224). The story is storage.flash_key_deleted of
//! spec/stories/legacy_v1.json.

use specte_model::*;
use std::collections::BTreeMap;

const BACK: &str = "\u{F053} Back";
const DONE: &str = "\u{F00C} Done";
const FLASH_STORAGE: &str = "Flash & SD card storage";

fn click(model: &mut Model, label: &str) {
    model
        .act(&Action::Click(label.into()))
        .unwrap_or_else(|e| panic!("{label:?}: {e}"));
}

fn lines(parts: &[&str]) -> Vec<String> {
    parts.iter().map(|p| p.to_string()).collect()
}

fn stack(model: &Model) -> Vec<&str> {
    model.stack.iter().map(String::as_str).collect()
}

/// A model at the initial menu of a fresh device, with a key made on it.
fn device_with_a_key() -> Model {
    let mut vars = BTreeMap::new();
    vars.insert("network".into(), Var::Str("regtest".into()));
    let mut model = Model::new(Spec::load(), "boot", vars);
    model.act(&Action::Pin("1234".into())).expect("the PIN");
    model.act(&Action::Pin("1234".into())).expect("the PIN");
    click(&mut model, "Generate new key");
    click(&mut model, DONE);
    assert_eq!((model.state.as_str(), stack(&model)), ("menu.main", vec![]));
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

/// The key is saved under `name` and the alert is left: the model is back on the storage menu.
fn saved_as(model: &mut Model, name: &str) {
    click(model, "Save key");
    click(model, "Internal flash");
    model.act(&Action::Text(name.into())).expect("typed");
    click(model, DONE);
    assert_eq!(model.state, "alert.key_stored");
    click(model, "OK");
    assert_eq!(
        (model.state.as_str(), stack(model)),
        ("storage.flash", vec!["menu.main", "settings"])
    );
}

/// What the screen of the file selection shows: its buttons, then the lines of its sections.
fn what_the_list_shows(model: &Model) -> (Vec<String>, Vec<String>) {
    let snap = model.snapshot();
    (
        snap.buttons.iter().map(|b| b.text.clone()).collect(),
        snap.labels.clone(),
    )
}

/// The file selection opened with `Delete key`, and what it shows.
fn the_list(model: &mut Model) -> (Vec<String>, Vec<String>) {
    click(model, "Delete key");
    assert_eq!(model.state, "storage.select_file");
    what_the_list_shows(model)
}

#[test]
fn no_file_saved() {
    let mut model = at_the_storage_of_the_flash();
    assert_eq!(
        the_list(&mut model),
        (
            lines(&["Cancel"]),
            lines(&["INTERNAL STORAGE", "NO FILES FOUND"])
        )
    );
}

#[test]
fn the_file_saved_is_on_the_list_under_its_name() {
    let mut model = at_the_storage_of_the_flash();
    saved_as(&mut model, "My key");
    assert_eq!(
        the_list(&mut model),
        (lines(&["My key", "Cancel"]), lines(&["INTERNAL STORAGE"]))
    );
    let snap = model.snapshot();
    assert_eq!(
        snap.buttons[0].value.as_ref().and_then(|v| v.as_str()),
        Some("file:reckless.My key"),
        "the value of the entry is the file of the keystore"
    );
}

#[test]
fn the_files_are_in_the_order_of_the_legacy() {
    // `files.sort()` of `load_files`, src/keystore/flash.py:284
    let mut model = at_the_storage_of_the_flash();
    saved_as(&mut model, "Zed");
    saved_as(&mut model, "Ali");
    assert_eq!(the_list(&mut model).0, lines(&["Ali", "Zed", "Cancel"]));
}

#[test]
fn the_same_name_again_is_one_file() {
    // the file is overwritten, as the legacy overwrites it (src/keystore/flash.py:229-238)
    let mut model = at_the_storage_of_the_flash();
    saved_as(&mut model, "My key");
    saved_as(&mut model, "My key");
    assert_eq!(the_list(&mut model).0, lines(&["My key", "Cancel"]));
}

#[test]
fn done_with_nothing_typed_saves_no_file() {
    // the input of the legacy takes no empty entry (`min_length=1`, src/keystore/flash.py:315);
    // the alert of the save is the model's own here, it has no rule for the length of an entry
    let mut model = at_the_storage_of_the_flash();
    click(&mut model, "Save key");
    click(&mut model, "Internal flash");
    click(&mut model, DONE);
    click(&mut model, "OK");
    assert_eq!(the_list(&mut model).0, lines(&["Cancel"]));
}

#[test]
fn the_delete_removes_the_file_chosen() {
    let mut model = at_the_storage_of_the_flash();
    saved_as(&mut model, "My key");
    saved_as(&mut model, "Second");
    assert_eq!(
        the_list(&mut model).0,
        lines(&["My key", "Second", "Cancel"])
    );
    click(&mut model, "Second");
    click(&mut model, "OK");
    assert_eq!(
        the_list(&mut model).0,
        lines(&["My key", "Cancel"]),
        "the file chosen is gone, the other stays"
    );
}

#[test]
fn a_click_that_names_no_file_takes_no_row() {
    let mut model = at_the_storage_of_the_flash();
    saved_as(&mut model, "My key");
    the_list(&mut model);
    let err = model
        .act(&Action::Click("No such file".into()))
        .expect_err("a click on no button of the screen is refused");
    assert!(
        err.starts_with("no transition for \"click\" in state \"storage.select_file\""),
        "{err}"
    );
}

/// The way of the story storage.flash_key_deleted: the file saved before is the one on the list,
/// a click on it takes the `select` row, and OK shows the storage menu once.
#[test]
fn the_way_back_from_the_delete_shows_the_storage_menu_once() {
    let mut model = at_the_storage_of_the_flash();
    saved_as(&mut model, "My key");
    assert_eq!(the_list(&mut model).0, lines(&["My key", "Cancel"]));
    click(&mut model, "My key");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        (
            "alert.key_deleted",
            vec!["menu.main", "settings", "storage.flash"]
        ),
        "the alert puts no entry of its own on the stack"
    );
    click(&mut model, "OK");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("storage.flash", vec!["menu.main", "settings"]),
        "the storage menu is back, once"
    );
    click(&mut model, BACK);
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("settings", vec!["menu.main"]),
        "one Back reaches the settings"
    );
    click(&mut model, BACK);
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("menu.main", vec![]),
        "one Back more reaches the main menu"
    );
}

/// The simulator and the board draw the screen from its widgets: the files are buttons there,
/// and the line of the legacy stands where there is none.
#[test]
fn the_screen_draws_the_files_and_the_line_of_the_legacy() {
    let mut model = at_the_storage_of_the_flash();
    the_list(&mut model);
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(
        vm.labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        ["Select a file", "INTERNAL STORAGE", "NO FILES FOUND"]
    );
    assert_eq!(
        vm.buttons
            .iter()
            .map(|b| b.text.as_str())
            .collect::<Vec<_>>(),
        ["Cancel"]
    );

    click(&mut model, "Cancel");
    saved_as(&mut model, "My key");
    the_list(&mut model);
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(
        vm.labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        ["Select a file", "INTERNAL STORAGE"]
    );
    let drawn: Vec<(&str, i64)> = vm.buttons.iter().map(|b| (b.text.as_str(), b.y)).collect();
    // the file stands under the line of its section, Cancel at the foot of the screen
    assert_eq!(drawn, [("My key", 105), ("Cancel", 700)]);
}

/// `wipe` deletes everything under /flash (src/platform.py:360-371): the files of the keystore
/// go with it.
#[test]
fn a_wipe_takes_the_files_with_it() {
    let mut model = at_the_storage_of_the_flash();
    saved_as(&mut model, "My key");
    click(&mut model, BACK);
    click(&mut model, "Device settings");
    click(&mut model, "Wipe the device");
    click(&mut model, "Confirm");
    model.act(&Action::Pin("1234".into())).expect("the PIN");
    model.act(&Action::Pin("1234".into())).expect("the PIN");
    assert_eq!((model.state.as_str(), stack(&model)), ("menu.init", vec![]));
    click(&mut model, "Load key");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("storage.select_file", vec!["menu.init"])
    );
    assert_eq!(
        what_the_list_shows(&model),
        (
            lines(&["Cancel"]),
            lines(&["INTERNAL STORAGE", "NO FILES FOUND"])
        )
    );
}
