//! The keyboards of the text screens (`keyboard`): what the screen draws, what a key types,
//! and what Done and Back do with the text — as the legacy's `InputScreen` does
//! (src/gui/screens/input.py:14-207). Before the keyboard, these screens drew no key at all and
//! their text came by the `text` row alone.

use super::*;
use crate::keyboard::{BACK, BACKSPACE, DONE, SHIFT, SPACE, SYMBOLS_PAGE};

/// The keys of the screen as the panel draws them.
fn drawn(model: &Model) -> Vec<KeyVm> {
    snapshot_widgets(&model.spec, model, &model.snapshot()).keys
}

/// The key `key` of the screen as the panel draws it.
fn key_named(model: &Model, key: &str) -> KeyVm {
    drawn(model)
        .into_iter()
        .find(|k| k.key == key)
        .unwrap_or_else(|| panic!("the key {key:?} is drawn"))
}

/// The names of the keys of the screen as the panel draws them, row by row.
fn names(model: &Model) -> Vec<String> {
    drawn(model).into_iter().map(|k| k.key).collect()
}

/// Press a key of the keyboard: the screen stays.
fn press(model: &mut Model, key: &str) {
    let before = model.state.clone();
    let shown = model
        .act(&Action::Key(key.into()))
        .expect("a key of the keyboard");
    assert_eq!(shown.state, before, "the screen stays");
}

const TEXT_SCREENS: [&str; 4] = [
    "input.passphrase",
    "storage.name",
    "wallet.name_input",
    "wallet.rename",
];

/// Every text screen draws the legacy's keyboard: forty-two keys in five rows of 10, 10, 10, 9
/// and 3 over the box of its map, the keys of a row of one width and the rows of one height, the
/// last key of a row taking what the division left, so that the keys tile the box with neither
/// a gap nor an overlap (a finger lands on a key wherever it lands in the box). Back and Done
/// are keys of the keyboard there, not buttons stacked over it.
#[test]
fn a_text_screen_draws_the_legacy_s_keyboard_over_the_box_of_its_map() {
    for state in TEXT_SCREENS {
        let (model, vm) = vm_of(state);
        assert_eq!(vm.keys.len(), 42, "{state}: no key is blank");
        // rows of 10, 10, 10, 9 and 3: the digits; q to p; #@ and a to l; the shift key, z to
        // m and the backspace; then Back, space and Done
        for (at, key) in [
            (0, "1"),
            (9, "0"),
            (10, "q"),
            (19, "p"),
            (20, SYMBOLS_PAGE),
            (29, "l"),
            (30, SHIFT),
            (31, "z"),
            (38, BACKSPACE),
            (39, BACK),
            (40, SPACE),
            (41, DONE),
        ] {
            assert_eq!(vm.keys[at].key, key, "{state}: key {at}");
        }
        let mut rows: Vec<(i64, i64, i64)> = Vec::new(); // (y, height, width summed)
        for k in &vm.keys {
            assert!(
                k.x >= 0 && k.y >= 480 && k.x + k.w <= 480 && k.y + k.h <= 800,
                "{state}: {k:?} is inside the box of the map"
            );
            match rows.last_mut() {
                Some(last) if last.0 == k.y => last.2 += k.w,
                _ => rows.push((k.y, k.h, k.w)),
            }
        }
        let shape: Vec<(i64, i64)> = rows.iter().map(|r| (r.1, r.2)).collect();
        assert_eq!(
            shape,
            [(64, 480), (64, 480), (64, 480), (64, 480), (64, 480)],
            "{state}: five rows of one height, each filling the width"
        );
        let width_of = |at: usize| vm.keys[at].w;
        assert_eq!(
            (
                width_of(0),
                width_of(10),
                width_of(20),
                width_of(29),
                width_of(30),
                width_of(38),
                width_of(39)
            ),
            (48, 48, 48, 48, 53, 56, 160),
            "{state}: the width of a key is the width of the box over the keys of its row, the last one taking what the division left"
        );
        // the keys tile the box: as much area as the box has
        let area: i64 = vm.keys.iter().map(|k| k.w * k.h).sum();
        assert_eq!(area, 480 * 320, "{state}");
        assert!(
            vm.buttons.is_empty(),
            "{state}: Back and Done are keys of the keyboard, not buttons over it"
        );
        // what the device says of the screen lists the keys
        let snap = model.snapshot();
        assert_eq!(snap.keys.len(), 42, "{state}");
        assert_eq!(snap.keys[41], DONE);
        assert_eq!(
            snap.buttons.len(),
            2,
            "{state}: the state still names Back and Done"
        );
        // the letters draw themselves in lower case, the shift key the arrow up
        assert_eq!(vm.keys[10].text, "q");
        assert_eq!(vm.keys[30].text, "\u{2191}");
        assert_eq!(
            vm.keys[38].text, "\u{2190}",
            "the backspace draws the glyph of the theme"
        );
        assert_eq!(vm.keys[39].text, "Back");
        assert_eq!(
            vm.keys[40].text, SPACE,
            "the space key draws what the legacy's map says"
        );
        assert_eq!(vm.keys[41].text, "Done");
        assert_eq!(vm.keys[20].text, SYMBOLS_PAGE);
    }
}

/// A key of the keyboard types into the text of the screen, the variable its `text` row fills;
/// a digit arrives as the device sends it (`digits`) and goes into the same text; space and
/// the backspace do what they say; the shift key changes the case of the letters until it is
/// pressed again; the pages change with `#@` and `aA`; a key that is not on the page shown is
/// no key.
#[test]
fn a_key_of_the_keyboard_types_into_the_text_of_the_screen() {
    let (mut model, _) = vm_of("input.passphrase");
    let held = |m: &Model| m.str_var("passphrase");
    for key in ["h", "u", "n", "t", "e", "r"] {
        press(&mut model, key);
    }
    assert_eq!(held(&model), "hunter");
    model
        .act(&Action::Digits("2".into()))
        .expect("a digit of the keyboard, as the device sends it");
    assert_eq!(held(&model), "hunter2");
    assert_eq!(model.str_var("account_input"), "", "and nowhere else");
    press(&mut model, SPACE);
    assert_eq!(held(&model), "hunter2 ");
    press(&mut model, BACKSPACE);
    assert_eq!(held(&model), "hunter2");
    press(&mut model, SHIFT);
    assert_eq!(
        key_named(&model, "q").text,
        "Q",
        "the letters are upper case now"
    );
    assert_eq!(key_named(&model, SHIFT).text, "\u{2193}");
    press(&mut model, "q");
    press(&mut model, "w");
    assert_eq!(held(&model), "hunter2QW");
    press(&mut model, SHIFT);
    press(&mut model, "e");
    assert_eq!(held(&model), "hunter2QWe");
    press(&mut model, SYMBOLS_PAGE);
    assert_eq!(names(&model)[0], "!", "the page of the symbols is up");
    assert_eq!(key_named(&model, "aA").text, "aA");
    press(&mut model, "!");
    assert_eq!(held(&model), "hunter2QWe!");
    // a key that is not on the page shown is no key: the rows refuse it
    let refused = model
        .act(&Action::Key("q".into()))
        .expect_err("q is not on the page of the symbols");
    assert!(refused.contains("no transition"), "{refused}");
    assert_eq!(held(&model), "hunter2QWe!");
    let refused = model
        .act(&Action::Digits("1".into()))
        .expect_err("no digit is on the page of the symbols");
    assert!(refused.contains("no transition"), "{refused}");
    assert_eq!(held(&model), "hunter2QWe!");
    // the letters again, in the case the keyboard was left in
    press(&mut model, "aA");
    assert_eq!(
        key_named(&model, "r").text,
        "r",
        "the page does not change the case, and the shift was pressed twice"
    );
    press(&mut model, "r");
    assert_eq!(held(&model), "hunter2QWe!r");
}

/// Done judges the text as the legacy does (`check_text`): a name is at least one character
/// that is not a space, and where it falls short the warning of the screen says so and the
/// screen stays; the warning follows the text after every key. Where it passes, the text
/// stands as Done returns it — the spaces around it dropped where the caller asks — and the
/// rows of Done take it.
#[test]
fn done_judges_the_text_and_returns_it_stripped_where_the_caller_asks() {
    let (mut model, _) = vm_of("wallet.rename");
    model
        .vars
        .insert("wallet.name".to_string(), Var::Str("Old".into()));
    press(&mut model, DONE);
    assert_eq!(model.state, "wallet.rename", "nothing typed: Done stays");
    assert_eq!(
        model.str_var("warning"),
        "Enter at least 1 non-space character"
    );
    press(&mut model, SPACE);
    assert_eq!(model.str_var("rename_text"), " ");
    assert_eq!(
        model.str_var("warning"),
        "Enter at least 1 non-space character",
        "the warning follows the text"
    );
    press(&mut model, DONE);
    assert_eq!(model.state, "wallet.rename", "a space is no name");
    assert_eq!(model.str_var("wallet.name"), "Old");
    for key in ["n", "e", "w", SPACE] {
        press(&mut model, key);
    }
    assert_eq!(model.str_var("rename_text"), " new ", "as typed, the spaces included");
    assert_eq!(model.str_var("warning"), "", "a name is there: no warning");
    model
        .act(&Action::Key(DONE.into()))
        .expect("Done takes the name");
    assert_eq!(
        model.state, "menu.main",
        "Done leaves the screen (the stack is empty here)"
    );
    assert_eq!(
        model.str_var("wallet.name"),
        "new",
        "stripped, as the caller asks"
    );
    assert_eq!(model.str_var("rename_text"), "new");
}

/// The Back key lets the text go of with the screen, as the legacy empties its area before it
/// leaves, and the rows of Back take the screen out.
#[test]
fn the_back_key_lets_the_text_go_and_leaves() {
    let (mut model, _) = vm_of("wallet.name_input");
    for key in ["a", "b"] {
        press(&mut model, key);
    }
    press(&mut model, SPACE);
    assert_eq!(model.str_var("new_wallet_name"), "ab ");
    model.act(&Action::Key(BACK.into())).expect("Back is taken");
    assert_eq!(
        model.state, "menu.main",
        "the empty stack ends on the main menu"
    );
    assert_eq!(
        model.str_var("new_wallet_name"),
        "",
        "the text went with the screen"
    );
    assert_eq!(model.str_var("warning"), "");
}

/// A text screen entered again shows its keyboard as it was made — the letter page, the
/// letters in lower case — and no warning, as the legacy makes a new screen each time.
#[test]
fn a_text_screen_entered_again_shows_its_keyboard_as_it_was_made() {
    let (mut model, _) = vm_of("storage.name");
    press(&mut model, SHIFT);
    press(&mut model, SYMBOLS_PAGE);
    assert_eq!(names(&model)[0], "!");
    press(&mut model, DONE);
    assert_ne!(model.str_var("warning"), "");
    // the warning leaves with the screen; a text screen entered again shows its keyboard as
    // it was made
    model.act(&Action::Key(BACK.into())).expect("Back leaves");
    assert_eq!(model.state, "menu.main");
    assert_eq!(model.str_var("warning"), "", "not over the menu");
    model.enter("storage.name", 1, "", None);
    assert_eq!(names(&model)[0], "1", "the letter page again");
    assert_eq!(key_named(&model, "q").text, "q", "lower case again");
    assert_eq!(
        model.str_var("warning"),
        "",
        "no warning on a screen entered"
    );
}

/// A text screen holds so much and no more: past the bound a key types nothing, and the
/// backspace still takes.
#[test]
fn a_text_screen_holds_so_much_and_no_more() {
    let (mut model, _) = vm_of("input.passphrase");
    for _ in 0..crate::keyboard::MAX_TYPED {
        press(&mut model, "a");
    }
    let bound = crate::keyboard::MAX_TYPED;
    assert_eq!(model.str_var("passphrase").chars().count(), bound);
    press(&mut model, "b");
    assert_eq!(model.str_var("passphrase").chars().count(), bound);
    press(&mut model, BACKSPACE);
    press(&mut model, "b");
    let held = model.str_var("passphrase");
    assert_eq!(held.chars().count(), bound);
    assert!(held.ends_with('b'));
}

/// The keyboards of the other screens are as they were: a digit on a numeric screen goes into
/// its entry, and a key on a screen without a keyboard is refused.
#[test]
fn the_other_keypads_are_as_they_were() {
    let (mut model, _) = vm_of("numeric.account");
    model
        .act(&Action::Digits("7".into()))
        .expect("a digit of the numeric pad");
    assert_eq!(model.str_var("account_input"), "7");
    let (mut model, _) = vm_of("menu.main");
    let refused = model
        .act(&Action::Key("q".into()))
        .expect_err("no keyboard on the menu");
    assert!(refused.contains("no transition"), "{refused}");
    assert!(model.snapshot().keys.is_empty());
    assert!(model.vars.get("warning").is_none());
}
