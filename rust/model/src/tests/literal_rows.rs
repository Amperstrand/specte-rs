//! The label rows the spec writes as they are shown: the ones the legacy says on every screen
//! of their template (`Model::label_text`), drawn by the view model and said by the device as
//! the simulator of the legacy lists them (`Model::labels_of`).

use super::*;

/// The label rows of the view model of `state`: where and how each is drawn.
fn rows_of(state: &str) -> Vec<(i64, i64, i64, i64, String, i64, bool)> {
    vm_of(state)
        .1
        .labels
        .iter()
        .map(|l| (l.x, l.y, l.w, l.h, l.text.clone(), l.size, l.center))
        .collect()
}

#[test]
fn a_new_mnemonic_screen_draws_use_24_words_and_its_hint() {
    let rows = rows_of("mnemonic.new");
    // "Use 24 words" beside the switch: a label of the legacy made without `add_label`
    // (src/gui/screens/mnemonic.py:75-79), from the left at its x, in the default font
    assert!(
        rows.contains(&(120, 453, 160, 24, "Use 24 words".to_string(), 22, false)),
        "{rows:?}"
    );
    // the hint under the keyboard (`:101-102`), in the style `hint`
    assert!(
        rows.contains(&(
            20,
            640,
            440,
            36,
            "Hint: click on any word above to edit it.".to_string(),
            16,
            true
        )),
        "{rows:?}"
    );
}

#[test]
fn the_device_says_the_labels_the_simulator_of_the_legacy_lists() {
    // its simulator lists the labels made with `add_label` (hil/trace_board.py): the hint is
    // one, "Use 24 words" is not
    let (model, _) = vm_of("mnemonic.new");
    assert_eq!(
        model.snapshot().labels,
        ["Hint: click on any word above to edit it."]
    );
}

#[test]
fn a_derivation_path_screen_draws_m_over_its_entry() {
    // `add_label("m/", style="title")` in a box 40 wide (src/gui/screens/input.py:348-351),
    // and the entry begins where it ends
    let (model, vm) = vm_of("derivation.input");
    let prefix = vm
        .labels
        .iter()
        .find(|l| l.text == "m/")
        .expect("the prefix is drawn");
    assert_eq!(
        (
            prefix.x,
            prefix.y,
            prefix.w,
            prefix.h,
            prefix.size,
            prefix.center
        ),
        (20, 170, 40, 31, 28, true)
    );
    assert_eq!(vm.areas[0].x, 60);
    assert_eq!(model.snapshot().labels, ["m/"]);
}

#[test]
fn a_row_the_screen_marks_optional_waits_for_what_shows_it() {
    // written as literals too, but made by the legacy only where there is something to
    // switch (src/apps/xpubs/screens.py:30-45; src/apps/wallets/screens.py:132-141), or by
    // a caller that has an icon to show (the prompt): nothing is drawn or said of them here
    for (state, not_shown) in [
        ("xpub.show", "Use SLIP-132"),
        ("xpub.show", "Show derivation path"),
        (
            "wallet.confirm",
            "Canonical xpub                     SLIP-132",
        ),
    ] {
        let (model, vm) = vm_of(state);
        assert_eq!(model.state, state);
        assert!(
            vm.labels.iter().all(|l| l.text != not_shown),
            "{state}: {not_shown:?} is drawn"
        );
        assert!(
            !model.snapshot().labels.iter().any(|t| t == not_shown),
            "{state}: {not_shown:?} is said"
        );
    }
}
