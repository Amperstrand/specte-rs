//! The keys of the keypads and the entries of the input screens.

use super::*;

/// What the text areas of the screen show, and whether each is masked.
fn areas_of(model: &Model) -> Vec<(String, bool)> {
    snapshot_widgets(&model.spec, model, &model.snapshot())
        .areas
        .iter()
        .map(|a| (a.text.clone(), a.masked))
        .collect()
}

/// The keys of the derivation keypad that no row of the tables takes act as the screen
/// of the legacy does (`DerivationScreen.cb`, src/gui/screens/input.py:363-391): a digit
/// goes into the entry, `h` adds
/// `h/` after a digit and `/` after a digit or an `h`, and neither changes anything
/// after anything else (the screen stays, nothing is refused); the left arrow takes the
/// last character and the close key empties the entry. OK makes the entry the
/// derivation, after `m/`, and the entry is emptied.
#[test]
fn the_keys_of_the_derivation_keypad_follow_the_legacy_screen() {
    let (mut model, _) = vm_of("derivation.input");
    let entry = |model: &Model| model.str_var("account_input");
    for (key, held) in [
        ("8", "8"),
        ("h", "8h/"),
        ("1", "8h/1"),
        ("/", "8h/1/"),
        ("/", "8h/1/"),
        ("h", "8h/1/"),
        ("\u{F053}", "8h/1"),
        ("h", "8h/1h/"),
        ("\u{F053}", "8h/1h"),
        ("h", "8h/1h"),
        ("/", "8h/1h/"),
        ("\u{F00D}", ""),
        ("h", ""),
        ("/", ""),
        ("\u{F053}", ""),
        ("4", "4"),
        ("9", "49"),
        ("h", "49h/"),
        ("0", "49h/0"),
        ("h", "49h/0h/"),
    ] {
        model
            .act(&Action::Key(key.into()))
            .expect("a key of the keypad");
        assert_eq!(entry(&model), held, "{key:?}");
        assert_eq!(model.state, "derivation.input");
    }
    let shown = model.act(&Action::Key("\u{F00C}".into())).expect("OK");
    assert_eq!(shown.state, "xpub.show");
    assert_eq!(model.str_var("derivation"), "m/49h/0h/");
    assert_eq!(entry(&model), "");
}

/// Only the two screens whose entry is not masked take the keys: a key of the derivation
/// pad on a numeric screen is refused with the line of the rows; a key of no pad on the
/// derivation screen, a digit, the left arrow, a key of the derivation pad and Back on
/// the PIN pad and on a menu too; and nothing changes there.
#[test]
fn the_keys_of_the_keypads_are_taken_by_their_screens_only() {
    let line = "no transition for \"key\" in state ";
    let (mut model, _) = vm_of("numeric.account");
    for key in ["h", "/", "\u{F00D}", "Back"] {
        let err = model
            .act(&Action::Key(key.into()))
            .expect_err("not a key of the numeric pad");
        assert_eq!(err, format!("{line}\"numeric.account\""), "{key:?}");
    }
    assert_eq!(model.str_var("account_input"), "");
    let (mut model, _) = vm_of("pin.setup.choose");
    model
        .act(&Action::Digits("12".into()))
        .expect("digits on the PIN pad");
    for key in ["5", "\u{F053}", "h", "/", "Back"] {
        assert!(
            model.act(&Action::Key(key.into())).is_err(),
            "{key:?} on the PIN pad"
        );
    }
    assert_eq!(
        (model.typed().as_str(), model.state.as_str()),
        ("12", "pin.setup.choose")
    );
    let (mut model, _) = vm_of("derivation.input");
    for key in ["x", "H"] {
        let err = model
            .act(&Action::Key(key.into()))
            .expect_err("a key of no pad");
        assert_eq!(err, format!("{line}\"derivation.input\""), "{key:?}");
    }
    assert_eq!(
        (
            model.state.as_str(),
            model.str_var("account_input").as_str()
        ),
        ("derivation.input", "")
    );
    let (mut model, _) = vm_of("menu.main");
    for key in ["5", "\u{F053}", "\u{F00D}", "h", "/", "Back"] {
        assert!(
            model.act(&Action::Key(key.into())).is_err(),
            "{key:?} on the menu"
        );
    }
    assert_eq!(model.state, "menu.main");
}

/// The left arrow of a numeric keypad takes the last digit of the entry, as the screen
/// of the legacy does (`NumericScreen.cb`, src/gui/screens/input.py:459-460), and nothing
/// on an empty entry; a digit sent
/// as a key goes in like the `digits` command; OK reads the entry as its row does and
/// the entry is emptied.
#[test]
fn the_left_arrow_of_a_numeric_keypad_takes_the_last_digit() {
    let (mut model, _) = vm_of("numeric.account");
    model.stack.push("xpubs.menu".into());
    model
        .act(&Action::Key("\u{F053}".into()))
        .expect("the left arrow on an empty entry");
    model
        .act(&Action::Key("1".into()))
        .expect("a digit as a key");
    model.act(&Action::Digits("2".into())).expect("digits");
    assert_eq!(model.str_var("account_input"), "12");
    model
        .act(&Action::Key("\u{F053}".into()))
        .expect("the left arrow");
    assert_eq!(
        (
            model.str_var("account_input").as_str(),
            model.state.as_str()
        ),
        ("1", "numeric.account")
    );
    model.act(&Action::Key("\u{F00C}".into())).expect("OK");
    assert_eq!(model.stack.len(), 0);
    assert_eq!(
        (
            model.str_var("account").as_str(),
            model.str_var("account_input").as_str()
        ),
        ("1", "")
    );
}

/// The Back key of the derivation keypad is the Back of the screen's row: the main menu
/// is shown, the stack is cleared and the entry is emptied.
#[test]
fn the_back_key_of_the_derivation_keypad_is_the_back_of_its_row() {
    let (mut model, _) = vm_of("derivation.input");
    model.stack.push("xpubs.menu".into());
    model.act(&Action::Key("7".into())).expect("a digit");
    assert_eq!(model.str_var("account_input"), "7");
    let left = model.act(&Action::Key("Back".into())).expect("Back");
    assert_eq!(
        (
            left.state.as_str(),
            model.stack.len(),
            model.str_var("account_input").as_str()
        ),
        ("menu.main", 0, "")
    );
}

/// A row that stays on the screen keeps the entry it was given (`type` on a numeric
/// screen fills the entry and stays: `spec/flows/keys.json:454`), a numeric screen that
/// gives way to another one starts it empty, as the new screen of the legacy does (the OK
/// rows of the START screen and of the BIP-85 index screen: `:474`, `:749`), and the OK
/// rows of the BIP-85 bytes screen read the entry before it is emptied (`:782`, `:793`).
#[test]
fn the_entry_is_kept_by_the_row_that_stays_and_emptied_for_the_next_screen() {
    let (mut model, _) = vm_of("numeric.account");
    model
        .act(&Action::Text("12".into()))
        .expect("type on a numeric screen");
    assert_eq!(
        (
            model.state.as_str(),
            model.str_var("account_input").as_str()
        ),
        ("numeric.account", "12")
    );
    let (mut model, _) = vm_of("numeric.account_start");
    model.act(&Action::Digits("5".into())).expect("digits");
    model.act(&Action::Key("\u{F00C}".into())).expect("OK");
    assert_eq!(
        (
            model.state.as_str(),
            model.str_var("from_account").as_str(),
            model.str_var("account_input").as_str()
        ),
        ("numeric.account_end", "5", "")
    );
    let (mut model, _) = vm_of("numeric.bip85_index");
    model.set("bip85.item", Var::Int(5));
    model.act(&Action::Digits("3".into())).expect("digits");
    model.act(&Action::Key("\u{F00C}".into())).expect("OK");
    assert_eq!(
        (
            model.state.as_str(),
            model.str_var("index").as_str(),
            model.str_var("account_input").as_str()
        ),
        ("numeric.bip85_bytes", "3", "")
    );
    let (mut model, _) = vm_of("numeric.bip85_bytes");
    model.act(&Action::Digits("16".into())).expect("digits");
    model.act(&Action::Key("\u{F00C}".into())).expect("OK");
    assert_eq!(
        (
            model.state.as_str(),
            model.str_var("bytes").as_str(),
            model.str_var("account_input").as_str()
        ),
        ("bip85.entropy", "16", "")
    );
    let (mut model, _) = vm_of("numeric.bip85_bytes");
    model
        .act(&Action::Key("\u{F00C}".into()))
        .expect("OK on an empty entry");
    assert_eq!(
        (
            model.state.as_str(),
            model.str_var("bytes").as_str(),
            model.str_var("account_input").as_str()
        ),
        ("bip85.entropy", "32", "")
    );
}

/// What is typed on an input screen is in its text area (#68): the text area reads the
/// variable the `text` row of the state fills, where the theme names no buffer for the
/// template. The probe of the issue, on `main` at `12c35ed`: `[("", false)]` after the text.
#[test]
fn what_is_typed_on_an_input_screen_is_shown_in_its_text_area() {
    let (mut model, _) = vm_of("input.passphrase");
    assert_eq!(areas_of(&model), [(String::new(), false)]);
    model
        .act(&Action::Text("correct horse".into()))
        .expect("typed on the passphrase screen");
    assert_eq!(areas_of(&model), [("correct horse".into(), false)]);
    assert_eq!(model.state, "input.passphrase");
    let (mut model, _) = vm_of("wallet.name_input");
    model
        .act(&Action::Text("Savings".into()))
        .expect("typed on the name screen");
    assert_eq!(areas_of(&model), [("Savings".into(), false)]);
    // the account number is in the variable of the `text` row of the state, the one the keypad
    // fills, as before
    let (mut model, _) = vm_of("numeric.account");
    model
        .act(&Action::Digits("12".into()))
        .expect("digits on the numeric screen");
    assert_eq!(areas_of(&model), [("12".into(), false)]);
    // and the PIN is masked, as before
    let (model, vm) = vm_of("pin.setup.choose");
    assert!(vm.areas[0].masked);
    assert_eq!(areas_of(&model), [("".to_string(), true)]);
}

/// An input screen of the legacy is a new one every time it is entered from another
/// screen, and starts from its suggestion (`InputScreen.__init__`,
/// src/gui/screens/input.py:109-135): the new name of a wallet from the wallet's own name,
/// the name of a new wallet from one the app suggests, the name of a seed from the first
/// word of the mnemonic. Only the passphrase screen has none. The model has no suggestion
/// to show for any of them. The rows that enter these screens start the entry empty (#84,
/// points 2 and 3), so what was typed on an earlier visit is neither shown nor used; and the
/// rows that leave the passphrase screen empty it, as the screen of the legacy does at Done
/// and at Back (`InputScreen.cb`, :178-188).
///
/// Every entry row is taken with a stale entry behind it, as an earlier visit leaves it: a
/// fresh model holds every variable empty, and an assertion on a fresh model cannot fail
/// for want of the row. Five of the six entry rows are taken here; the sixth is the `title`
/// row, which this model does not take. Five of the ten rows that leave the four screens
/// are taken: both of the passphrase screen, Back and the Done that renames nothing on the
/// name of a wallet, and Back on the name of a seed.
#[test]
fn an_input_screen_starts_empty_when_it_is_entered_again() {
    // the passphrase: typed, then Done, then typed again and left with Back. What was typed
    // does not outlive the screen, and entered again the screen is empty
    let (mut model, _) = vm_of("settings");
    model.set("passphrase", Var::Str("Earlier".into()));
    for leaving in ["\u{F00C} Done", "\u{F053} Back"] {
        model
            .act(&Action::Click("Enter passphrase".into()))
            .expect("the passphrase screen");
        assert_eq!(areas_of(&model), [(String::new(), false)]);
        model
            .act(&Action::Text("correct horse".into()))
            .expect("typed");
        assert_eq!(areas_of(&model), [("correct horse".into(), false)]);
        assert_eq!(
            model
                .act(&Action::Click(leaving.into()))
                .expect("Done or Back")
                .state,
            "settings"
        );
        assert_eq!(model.str_var("passphrase"), "");
    }
    // the name of a wallet: typed, and left with Back; entered again, the screen is empty, and
    // Done tapped with nothing typed leaves the wallet its name
    let (mut model, _) = vm_of("wallets.list");
    model.set("wallets", Var::List(vec!["Default".into()]));
    let to_rename = |model: &mut Model| {
        model
            .act(&Action::Click("Default".into()))
            .expect("the wallet");
        assert_eq!(model.state, "wallet.address");
        model
            .act(&Action::Click("Settings".into()))
            .expect("the menu of the wallet");
        model
            .act(&Action::Click("Change the name".into()))
            .expect("the name of the wallet");
        assert_eq!(model.state, "wallet.rename");
    };
    to_rename(&mut model);
    assert_eq!(model.str_var("wallet.name"), "Default");
    model.act(&Action::Text("First".into())).expect("typed");
    assert_eq!(areas_of(&model), [("First".into(), false)]);
    assert_eq!(
        model
            .act(&Action::Click("\u{F053} Back".into()))
            .expect("Back")
            .state,
        "wallets.list"
    );
    to_rename(&mut model);
    assert_eq!(areas_of(&model), [(String::new(), false)]);
    assert_eq!(
        model
            .act(&Action::Click("\u{F00C} Done".into()))
            .expect("Done")
            .state,
        "wallets.list"
    );
    assert_eq!(model.str_var("wallet.name"), "Default");
    // the name of a new wallet: entered by the row that takes the type of the wallet, it starts
    // empty, and keeps what is typed. The Done of that screen is taken once a name is typed and
    // refused while the entry is empty, as the legacy refuses it (`min_length=1`,
    // src/apps/xpubs/xpubs.py:376): its guard reads the name of the variable whole, and that
    // name has no space in it (#124)
    let (mut model, _) = vm_of("xpubs.create_wallet");
    model.set("new_wallet_name", Var::Str("Earlier".into()));
    model
        .act(&Action::Click("Native Segwit".into()))
        .expect("the type of the wallet");
    assert_eq!(
        (
            model.state.as_str(),
            model.str_var("new_wallet_name").as_str()
        ),
        ("wallet.name_input", "")
    );
    let refused = model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect_err("Done with nothing typed");
    assert!(refused.contains("wallet.name_input"), "{refused}");
    assert_eq!(model.state, "wallet.name_input");
    model.act(&Action::Text("Savings".into())).expect("typed");
    assert_eq!(
        (
            areas_of(&model)[0].0.as_str(),
            model.str_var("new_wallet_name").as_str()
        ),
        ("Savings", "Savings")
    );
    let shown = model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("Done with a name typed");
    assert_eq!(
        (shown.state.as_str(), shown.title.as_str()),
        ("wallet.confirm", "Add wallet \"Savings\"?")
    );
    // the name of a seed: entered by the row that takes the medium, it starts empty; typed, and
    // left with Back, it is empty when it is entered again
    let (mut model, _) = vm_of("storage.media");
    model.set("seed name", Var::Str("Earlier".into()));
    model
        .act(&Action::Click("Internal flash".into()))
        .expect("the medium");
    assert_eq!(
        (model.state.as_str(), model.str_var("seed name").as_str()),
        ("storage.name", "")
    );
    model.act(&Action::Text("first".into())).expect("typed");
    assert_eq!(areas_of(&model), [("first".into(), false)]);
    assert_ne!(
        model
            .act(&Action::Click("\u{F053} Back".into()))
            .expect("Back")
            .state,
        "storage.name"
    );
    // entered again, with what the visit before typed still in the variable: the screen is empty
    let (mut model, _) = vm_of("storage.media");
    model.set("seed name", Var::Str("first".into()));
    model
        .act(&Action::Click("Internal flash".into()))
        .expect("the medium, again");
    assert_eq!(
        (model.state.as_str(), areas_of(&model)[0].0.as_str()),
        ("storage.name", "")
    );
    // and entered by the row of the storage on flash
    let (mut model, _) = vm_of("storage.flash");
    model.set("mnemonic_loaded", Var::Bool(true));
    model.set("keystore.storage_button", Var::Str("Flash storage".into()));
    model.set("seed name", Var::Str("Earlier".into()));
    model
        .act(&Action::Click("Save key".into()))
        .expect("the row of the storage on flash");
    assert_eq!(
        (model.state.as_str(), model.str_var("seed name").as_str()),
        ("storage.name", "")
    );
}

#[test]
fn a_submitted_pin_does_not_stay_in_the_entry() {
    let (mut model, _) = vm_of("pin.setup.choose");
    model
        .act(&Action::Digits("1234".into()))
        .expect("digits on the PIN screen");
    model
        .act(&Action::Pin("1234".into()))
        .expect("pin row of pin.setup.choose");
    assert_eq!(model.state, "pin.setup.confirm");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(vm.areas[0].text, "");
    assert_eq!(model.str_var("pin_input"), "");
}

/// The keys of a screen's keypad as the panel draws them, from the snapshot.
fn keys_drawn(model: &Model, snap: &Snapshot) -> Vec<String> {
    snapshot_widgets(&model.spec, model, snap)
        .keys
        .iter()
        .map(|k| k.key.clone())
        .collect()
}

/// The keys of a keypad are what a snapshot says beside its buttons, as the legacy's trace
/// lists them: those of the derivation pad in the order they stand on it; those of the PIN pad
/// as the digits ascending and the clear key after them, for the order on the screen is
/// secret by design (hil/trace_board.py:496-498); nothing on a screen without a keypad. The
/// screen draws the pad the model rolled.
#[test]
fn a_snapshot_says_the_keys_of_its_keypad() {
    let sorted = |keys: &[String]| {
        let mut keys: Vec<String> = keys.to_vec();
        keys.retain(|k| !k.is_empty());
        keys.sort();
        keys
    };

    let (model, _) = vm_of("derivation.input");
    let snap = model.snapshot();
    assert_eq!(
        snap.keys,
        [
            "1", "2", "3", "\u{F053}", "4", "5", "6", "h", "7", "8", "9", "/", "Back", "0",
            "\u{F00D}", "\u{F00C}"
        ]
    );
    assert!(snap.buttons.is_empty(), "the keys are not buttons");
    assert_eq!(
        keys_drawn(&model, &snap),
        snap.keys,
        "a pad that does not shuffle"
    );

    let (model, _) = vm_of("pin.setup.choose");
    let snap = model.snapshot();
    assert_eq!(
        snap.keys,
        ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "\u{F00D}"],
        "the PIN pad as the legacy's trace lists it, not in the order it was rolled"
    );
    let pad = model.pad.clone();
    assert_eq!(
        pad.len(),
        12,
        "the pad keeps its twelve cells, the blank one too"
    );
    assert_eq!(pad[9], "\u{F00D}", "the clear key keeps its cell");
    assert_eq!(pad[11], "", "the blank keeps its cell");
    assert_eq!(sorted(&pad), snap.keys, "the same keys as are said");
    assert_eq!(
        keys_drawn(&model, &snap),
        pad,
        "the PIN pad is drawn in the order it was rolled"
    );

    let (model, _) = vm_of("menu.main");
    assert!(model.snapshot().keys.is_empty());
}

/// The order the model rolled for a shuffled pad is drawn and not said: whatever the clock,
/// the PIN pad is said as the digits ascending and the clear key, and the screen shows the
/// order of the roll.
#[test]
fn the_order_the_pin_pad_was_rolled_in_is_drawn_and_not_said() {
    let legacy = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "\u{F00D}"];
    let mut rolls = Vec::new();
    for clock in [7u64, 8, 9] {
        let model = Model::with_clock(
            Spec::load(),
            "pin.setup.choose",
            BTreeMap::new(),
            Box::new(FixedClock(clock)),
        );
        let snap = model.snapshot();
        assert_eq!(snap.keys, legacy, "the clock {clock}");
        assert_eq!(
            keys_drawn(&model, &snap),
            model.pad,
            "the screen shows the roll of the clock {clock}"
        );
        let shown: Vec<String> = model
            .pad
            .iter()
            .filter(|k| !k.is_empty())
            .cloned()
            .collect();
        assert_ne!(
            shown, snap.keys,
            "the roll of the clock {clock} is not the order said"
        );
        rolls.push(model.pad.clone());
    }
    assert_ne!(rolls[0], rolls[1], "another clock, another order");
}

#[test]
fn the_alert_of_a_stored_key_and_the_prompt_of_an_existing_file_say_the_name_of_the_seed() {
    // the name the user typed is kept in `seed name` (the `text` transition of `storage.name`),
    // and the two screens that show it name that variable: they named `{{name}}`, which
    // nothing set, and the screen showed the placeholder as written
    // (src/keystore/flash.py:77,342: `%s` of the name the user typed)
    let (mut model, _) = vm_of("storage.name");
    model.set("seed name", Var::Str("My key".into()));
    let shown = model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("the key is stored");
    assert_eq!(shown.state, "alert.key_stored");
    assert_eq!(shown.message, "Your key is stored now.\n\nName: My key");
    let (mut model, _) = vm_of("prompt.file_exists");
    model.set("seed name", Var::Str("My key".into()));
    assert_eq!(model.snapshot().title, "\n\nFile already exists: My key\n");
}
