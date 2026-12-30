//! What the view model draws for a screen: the labels, the buttons, the switches, the text areas, the keys and the boxes of the templates.

use super::*;

fn cells(vm: &ScreenWidgets, y: i64) -> Vec<(i64, i64, &str)> {
    let mut out: Vec<_> = vm
        .labels
        .iter()
        .filter(|l| l.y == y && l.w != 440)
        .map(|l| (l.x, l.opacity, l.text.as_str()))
        .collect();
    out.sort();
    out
}

#[test]
fn progress_screen_arc_and_read_out() {
    // the spinner of the progress screen: one ring in its box (progress.py:19, centred 150 px above the middle)
    let (mut model, vm) = vm_of("progress.card_wait");
    assert_eq!(vm.template, "progress");
    assert_eq!(vm.arcs.len(), 1);
    assert_eq!(
        (vm.arcs[0].x, vm.arcs[0].y, vm.arcs[0].w, vm.arcs[0].h),
        (140, 150, 200, 200)
    );
    // the read-out under the message: nothing until the host sets it
    assert!(!vm.labels.iter().any(|l| l.y == 524));
    model.vars.insert("progress".into(), Var::Str("42%".into()));
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert!(
        vm.labels.iter().any(|l| l.y == 524 && l.text == "42%"),
        "{:?}",
        vm.labels
    );
}

#[test]
fn the_backup_prompt_is_a_prompt_with_the_table_under_its_message() {
    // the backup app of the legacy shows a Prompt with a MnemonicTable 30 under its
    // message (src/apps/backup.py:26-29), not a MnemonicPrompt: the class is Prompt, the
    // message is on the screen, and the table lists the words of the request
    let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
    let phrase = model
        .spec
        .test_vector("phrase")
        .expect("the spec keeps its test phrase")
        .to_string();
    let snap = model
        .host_begin(&format!("bip39: {phrase}"))
        .expect("the words make a key: the prompt opens");
    assert_eq!(
        (snap.template.as_str(), snap.legacy_class.as_str()),
        ("prompt", "Prompt")
    );
    assert_eq!(
        (snap.title.as_str(), snap.message.as_str()),
        ("Load this mnemonic to memory?", "Mnemonic:")
    );
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let table: Vec<_> = vm
        .labels
        .iter()
        .filter(|l| l.w == 40 || l.w == 180)
        .collect();
    assert_eq!(
        table.len(),
        24,
        "twelve rows of an index and a word; labels: {:?}",
        vm.labels
    );
    assert_eq!(cells(&vm, 118), vec![(20, 40, "1"), (60, 100, "abandon")]);
    assert_eq!(
        cells(&vm, 118 + 11 * 26),
        vec![(20, 40, "12"), (60, 100, "about")]
    );
    // a prompt that is not the backup app's carries no table
    let (_, vm) = vm_of("prompt.setlabel");
    assert!(
        !vm.labels.iter().any(|l| l.w == 40 || l.w == 180),
        "labels: {:?}",
        vm.labels
    );
}

#[test]
fn exit_dialog_mbox_and_its_buttons() {
    // the exit dialog: the text of the theme in a panel of the box's width, and its two
    // buttons in a row under the text, side by side (mnemonic.py:378-387)
    let (_, vm) = vm_of("modal.mnemonic_exit");
    assert_eq!(vm.template, "exit_dialog");
    assert_eq!(vm.mboxes.len(), 1);
    let mb = &vm.mboxes[0];
    assert_eq!((mb.x, mb.w, mb.overlay), (40, 400, 50));
    assert!(
        mb.text.starts_with("Are you sure you want to exit?"),
        "{}",
        mb.text
    );
    assert!(mb.text.contains('\n'));
    assert_eq!(vm.buttons.len(), 2);
    let (a, b) = (&vm.buttons[0], &vm.buttons[1]);
    assert_eq!(
        (a.text.as_str(), b.text.as_str()),
        ("No, stay here", "Yes, leave")
    );
    assert_eq!((a.y, b.y), (mb.y + mb.h - 90, mb.y + mb.h - 90));
    assert_eq!((a.x, a.w, b.x, b.w), (40, 200, 240, 200));
}

#[test]
fn mnemonic_new_table_switch_and_buttons() {
    let (_, vm) = vm_of("mnemonic.new");
    // title and note of the state, then the hint under the keyboard (mnemonic.py:101), each as
    // wide as the screen's padding allows; then the word table: 12 rows of (index | word) in
    // the first pair of columns
    assert_eq!(vm.template, "mnemonic_new");
    assert_eq!(
        vm.labels
            .iter()
            .filter(|l| l.w == 440)
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        [
            "Your recovery phrase:",
            "Write it down and never show it to anybody.",
            "Hint: click on any word above to edit it."
        ]
    );
    let table = &vm
        .labels
        .iter()
        .filter(|l| l.w == 40 || l.w == 180)
        .collect::<Vec<_>>();
    assert_eq!(table.len(), 24);
    assert_eq!(cells(&vm, 101), vec![(20, 40, "1"), (60, 100, "abandon")]);
    assert_eq!(
        cells(&vm, 101 + 11 * 26),
        vec![(20, 40, "12"), (60, 100, "about")]
    );
    // one switch from its spec box, off, and a tap repeats the toggle row of the state
    assert_eq!(vm.switches.len(), 1);
    assert_eq!(
        (
            vm.switches[0].x,
            vm.switches[0].y,
            vm.switches[0].w,
            vm.switches[0].h
        ),
        (300, 448, 60, 30)
    );
    assert_eq!(
        (vm.switches[0].on, vm.switches[0].action.as_str()),
        (false, "toggle")
    );
    // the buttons of the state fill the two button boxes; the hidden bit keyboard draws nothing
    assert_eq!(
        vm.buttons
            .iter()
            .map(|b| (b.x, b.text.as_str()))
            .collect::<Vec<_>>(),
        vec![(20, "Back"), (250, "Done")]
    );
}

#[test]
fn mnemonic_new_switch_follows_the_toggled_variable() {
    let (mut model, _) = vm_of("mnemonic.new");
    model
        .act(&Action::Click("toggle".into()))
        .expect("toggle row of mnemonic.new");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert!(vm.switches[0].on);
    // the model holds the 12-word test vector: the toggle does not invent the 12 missing words
    assert_eq!(
        vm.labels
            .iter()
            .filter(|l| l.w == 180 && l.x == 240)
            .count(),
        0
    );
}

#[test]
fn numeric_input_text_area_and_keypad() {
    let (mut model, vm) = vm_of("numeric.account");
    assert_eq!(vm.template, "numeric_input");
    // title and note of the state, no buttons: the template has no button box
    assert_eq!(
        vm.labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        ["Enter account number", "Current account number: 0"]
    );
    assert!(vm.buttons.is_empty() && vm.switches.is_empty());
    // the text area starts empty, in the font whose line height fills its 31 px box (roboto_28)
    assert_eq!(vm.areas.len(), 1);
    assert_eq!(
        (
            vm.areas[0].x,
            vm.areas[0].y,
            vm.areas[0].w,
            vm.areas[0].h,
            vm.areas[0].size,
            vm.areas[0].text.as_str()
        ),
        (60, 170, 400, 31, 28, "")
    );
    // the account number is shown as typed, not masked
    assert!(!vm.areas[0].masked);
    // the keypad: 3 columns over the 480x400 map = 12 keys of 160x100, row by row:
    // digits, then backspace, 0, OK (the LVGL symbols as the harness names them)
    assert_eq!(vm.keys.len(), 12);
    let boxes: Vec<(i64, i64, i64, i64)> = vm.keys.iter().map(|k| (k.x, k.y, k.w, k.h)).collect();
    assert_eq!(
        &boxes[..3],
        &[
            (0, 400, 160, 100),
            (160, 400, 160, 100),
            (320, 400, 160, 100)
        ]
    );
    assert_eq!(
        &boxes[9..],
        &[
            (0, 700, 160, 100),
            (160, 700, 160, 100),
            (320, 700, 160, 100)
        ]
    );
    assert_eq!(
        vm.keys.iter().map(|k| k.key.as_str()).collect::<Vec<_>>(),
        ["1", "2", "3", "4", "5", "6", "7", "8", "9", "\u{F053}", "0", "\u{F00C}"]
    );
    // digits draw as themselves, the symbol keys as the standard glyph of the same meaning
    assert_eq!(
        vm.keys.iter().map(|k| k.text.as_str()).collect::<Vec<_>>(),
        ["1", "2", "3", "4", "5", "6", "7", "8", "9", "\u{2190}", "0", "\u{2713}"]
    );
    // the digits typed so far show in the text area
    model
        .act(&Action::Digits("12".into()))
        .expect("digits row of numeric.account");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(vm.areas[0].text, "12");
}

/// The keypad of the derivation screen, the 16 keys of the legacy (`PATH_CHARSET`,
/// src/gui/screens/input.py:316-337), draws in 4 columns over the 480x400 box of its
/// button map, the LVGL symbols as the standard glyphs of the same meaning.
#[test]
fn the_derivation_keypad_draws_in_four_columns() {
    let (model, vm) = vm_of("derivation.input");
    assert_eq!(vm.template, "derivation_input");
    assert_eq!(vm.keys.len(), 16);
    let boxes: Vec<(i64, i64, i64, i64)> = vm.keys.iter().map(|k| (k.x, k.y, k.w, k.h)).collect();
    assert_eq!(
        &boxes[..4],
        &[
            (0, 400, 120, 100),
            (120, 400, 120, 100),
            (240, 400, 120, 100),
            (360, 400, 120, 100)
        ]
    );
    assert_eq!(
        &boxes[12..],
        &[
            (0, 700, 120, 100),
            (120, 700, 120, 100),
            (240, 700, 120, 100),
            (360, 700, 120, 100)
        ]
    );
    assert_eq!(
        vm.keys.iter().map(|k| k.text.as_str()).collect::<Vec<_>>(),
        [
            "1", "2", "3", "\u{2190}", "4", "5", "6", "h", "7", "8", "9", "/", "Back", "0",
            "\u{2715}", "\u{2713}"
        ]
    );
    assert_eq!(model.state, "derivation.input");
}

/// The buttons of the screen of a wallet: the two arrows beside its code are buttons whose
/// whole text is an LVGL symbol (`add_button(lv.SYMBOL.LEFT, ...)`, src/apps/wallets/screens.py:51-52),
/// drawn as the standard glyphs in the boxes of the legacy; then `Settings` over `Close`, each
/// once, in the boxes of its row (specte-rs #584: the arrows' boxes were left empty and dropped,
/// and `Settings` and `Close` were stacked a second time from the bottom, `Close` over `Settings`).
/// A tap on an arrow sends the glyph it drew, and takes the row of its symbol: the next address,
/// then the one before.
#[test]
fn the_screen_of_a_wallet_draws_its_arrows_then_settings_then_close_once_each() {
    let (mut model, _) = vm_of("wallet.address");
    model.vars.insert(
        "address".into(),
        Var::Str("bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk".into()),
    );
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(vm.template, "wallet_address");
    let drawn: Vec<(i64, i64, i64, i64, &str)> = vm
        .buttons
        .iter()
        .map(|b| (b.x, b.y, b.w, b.h, b.text.as_str()))
        .collect();
    assert_eq!(
        drawn,
        [
            (0, 253, 70, 70, "\u{2190}"),
            (410, 253, 70, 70, "\u{2192}"),
            (20, 610, 440, 70, "Settings"),
            (20, 700, 440, 70, "Close"),
        ]
    );
    assert_eq!(model.vars.get("index"), Some(&Var::Int(0)));
    // what a tap on the arrow to the right sends: its glyph
    model
        .act(&Action::Click("\u{2192}".into()))
        .expect("the next address");
    assert_eq!(model.state, "wallet.address");
    assert_eq!(model.vars.get("index"), Some(&Var::Int(1)));
    model
        .act(&Action::Click("\u{2190}".into()))
        .expect("the address before");
    assert_eq!(model.vars.get("index"), Some(&Var::Int(0)));
    // the symbol itself is what the rows name: a story clicks by it
    model
        .act(&Action::Click("\u{f054}".into()))
        .expect("the next address");
    assert_eq!(model.vars.get("index"), Some(&Var::Int(1)));
}

/// The arrow to the left is inactive on the first address of a wallet and active on the
/// others, as the legacy sets its button (`self.prv.set_state(lv.btn.STATE.INA)`,
/// src/apps/wallets/screens.py:53-54 and :99-104): the box of the template says so under the
/// condition its row has (`enabled_when`, spec/screens.json; `when index > 0`,
/// spec/flows/wallets.json). Before #594 every box was filled active, and a tap on this one
/// at the first address was refused as any click without a row.
#[test]
fn the_arrow_to_the_left_is_inactive_on_the_first_address_of_a_wallet() {
    let (mut model, _) = vm_of("wallet.address");
    model.vars.insert(
        "address".into(),
        Var::Str("bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk".into()),
    );
    let left = |vm: &ScreenWidgets| {
        vm.buttons
            .iter()
            .find(|b| b.text == "\u{2190}")
            .map(|b| b.enabled)
            .expect("the arrow to the left")
    };
    assert!(!left(&snapshot_widgets(
        &model.spec,
        &model,
        &model.snapshot()
    )));
    model
        .act(&Action::Click("\u{2192}".into()))
        .expect("the next address");
    assert!(left(&snapshot_widgets(
        &model.spec,
        &model,
        &model.snapshot()
    )));
    model
        .act(&Action::Click("\u{2190}".into()))
        .expect("the address before");
    assert!(!left(&snapshot_widgets(
        &model.spec,
        &model,
        &model.snapshot()
    )));
}

/// The legacy states the rule of the arrow twice, the state of its button
/// (src/apps/wallets/screens.py:99-104) and the guard of its handler (:94-95); the spec
/// does too, and the two stay one condition: the test pins the words of it, as the legacy
/// states the rule twice in two places.
#[test]
fn the_condition_of_the_box_of_the_arrow_is_that_of_its_row() {
    let spec = Spec::load();
    let prev = spec.templates["wallet_address"]["widgets"]
        .as_array()
        .unwrap()
        .iter()
        .find(|w| w["role"].as_str() == Some("prev"))
        .expect("the box of the arrow to the left");
    let rows: Vec<&Transition> = spec
        .transitions
        .iter()
        .filter(|t| t.from == "wallet.address" && t.arg.as_deref() == Some("\u{f053}"))
        .collect();
    assert_eq!(rows.len(), 1, "one row names the symbol the box draws");
    assert_eq!(Some(prev["enabled_when"].clone()), rows[0].when.clone());
}

/// Every box that carries a condition has a row of its screen with that same condition, and
/// the boxes are counted: the legacy states a rule twice, the state of its button and the
/// guard of its handler (src/apps/wallets/screens.py:94-95, :99-104), and the spec does too.
/// One box today. The reader of #605 put the condition on three other boxes (the arrow to
/// the right, Close and Settings) and no test of the model saw it, the model not reading
/// `enabled` when it acts (specte-rs #635). The check is loose (a row of the screen, not the
/// row the box takes: the compiled template has no text for the boxes of the arrows): the
/// count is what stands in the way of a second box until the row of a box can be named.
#[test]
fn every_box_with_a_condition_names_a_row_with_that_condition() {
    let spec = Spec::load();
    let mut boxes = 0;
    for (state, st) in &spec.states {
        let Some(tpl) = &st.screen else { continue };
        let Some(widgets) = spec.templates.get(tpl).and_then(|t| t.get("widgets")) else {
            continue;
        };
        for w in widgets.as_array().into_iter().flatten() {
            let Some(when) = w.get("enabled_when").filter(|c| !c.is_null()) else {
                continue;
            };
            boxes += 1;
            let named = spec
                .transitions
                .iter()
                .any(|t| &t.from == state && t.when.as_ref() == Some(when));
            assert!(
                named,
                "{state}: the box {:?} carries a condition no row of its screen has",
                w["role"]
            );
        }
    }
    assert_eq!(
        boxes, 1,
        "the boxes that carry a condition (specte-rs #635)"
    );
}

/// A menu item the legacy draws inactive is drawn active in the port: eight items carry
/// `enabled_when` (spec/menus.json) and the model reads it nowhere. Pinned as the evidence
/// of the ledger (`DIV.menu-item-enabled-when-not-read`, specte-rs #635), not as wanted.
#[test]
fn a_menu_item_the_legacy_draws_inactive_is_active_in_the_port() {
    // "Save to SD card" is inactive on the legacy without a card (`(2, "Save to SD card",
    // platform.sdcard.is_present)`, src/apps/wallets/wallet.py:75; drawn inactive with no
    // callback, src/gui/screens/menu.py:28-35)
    let (model, _) = vm_of("wallet.export");
    assert_eq!(model.vars.get("sd_present"), Some(&Var::Bool(false)));
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let item = vm
        .buttons
        .iter()
        .find(|b| b.text == "Save to SD card")
        .expect("the item");
    assert!(item.enabled, "the port draws the item active today");
}

/// A button of the state that draws nothing took its box all the same: the buttons after it
/// are not stacked a second time from the bottom. The first button of `wallet.address` made
/// nothing leaves three drawn and no box stacked (specte-rs #584: the count was read from the
/// boxes left with a text, and `Close` came a second time at the bottom).
#[test]
fn the_buttons_after_one_that_draws_nothing_are_not_stacked_a_second_time() {
    let (mut model, _) = vm_of("wallet.address");
    model.vars.insert(
        "address".into(),
        Var::Str("bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk".into()),
    );
    model
        .spec
        .states
        .get_mut("wallet.address")
        .expect("the state of the screen of a wallet")
        .buttons[0] = " ".into();
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let drawn: Vec<(i64, i64, i64, i64, &str)> = vm
        .buttons
        .iter()
        .map(|b| (b.x, b.y, b.w, b.h, b.text.as_str()))
        .collect();
    assert_eq!(
        drawn,
        [
            (410, 253, 70, 70, "\u{2192}"),
            (20, 610, 440, 70, "Settings"),
            (20, 700, 440, 70, "Close"),
        ]
    );
}

/// The boxes of the buttons of the view model.
fn boxes(vm: &ScreenWidgets) -> Vec<(i64, i64, i64, i64, &str)> {
    vm.buttons
        .iter()
        .map(|b| (b.x, b.y, b.w, b.h, b.text.as_str()))
        .collect()
}

/// Whether two boxes share a pixel. The box of a widget runs from its corner up to, not
/// including, its far edge.
fn overlap(a: (i64, i64, i64, i64, &str), b: (i64, i64, i64, i64, &str)) -> bool {
    let (ax, ay, aw, ah, _) = a;
    let (bx, by, bw, bh, _) = b;
    ax < bx + bw && bx < ax + aw && ay < by + bh && by < ay + ah
}

/// An item of a menu that is a button, as the compiled spec holds one.
fn item(label: &str, value: i64) -> MenuItem {
    MenuItem {
        repeat: None,
        empty_section: None,
        section: None,
        label: Some(label.to_string()),
        value: Some(serde_json::json!(value)),
        color: None,
        when: None,
        enabled_when: None,
    }
}

/// The rows of a menu stand in its page, and the page cuts them, as the legacy's does: with a
/// Back button pinned the page ends a padding above the button (`set_height(h - 100)`,
/// src/gui/screens/menu.py:54; the button at 700, src/gui/common.py:140), and a row that runs
/// past that line is drawn to there, not under the button. The menu of the master public keys
/// has eight rows and a pinned Back: the last, `Export multiple accounts`, stands at 660 and is
/// drawn 20 px tall; `Back` is whole at 700 (specte-rs #608: the row was drawn 70 px tall, 30 px
/// of them under `Back`, and a tap in that strip landed on the button drawn last). No two
/// buttons of the screen share a pixel, and a click by the name of the row takes it as before:
/// a story clicks by name, and the row is the model's, wherever the row is drawn.
#[test]
fn the_last_row_of_a_long_menu_is_cut_at_the_bottom_of_its_page_not_drawn_under_back() {
    let (mut model, _) = vm_of("xpubs.menu");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(vm.template, "menu");
    let drawn = boxes(&vm);
    assert_eq!(
        drawn,
        [
            (20, 105, 440, 70, "Single key"),
            (20, 190, 440, 70, "Multisig"),
            (20, 320, 440, 70, "Show more keys"),
            (20, 405, 440, 70, "Change account number"),
            (20, 490, 440, 70, "Enter custom derivation"),
            (20, 575, 440, 70, "Export all keys for this account"),
            (20, 660, 440, 20, "Export multiple accounts"),
            (20, 700, 440, 70, "Back"),
        ]
    );
    for (i, a) in drawn.iter().enumerate() {
        for b in &drawn[i + 1..] {
            assert!(!overlap(*a, *b), "{a:?} over {b:?}");
        }
    }
    model
        .act(&Action::Click("Export multiple accounts".into()))
        .expect("the row of the export, by its name");
    assert_eq!(model.state, "numeric.account_start");
}

/// A row that begins below the page of its menu draws nothing: the legacy's page hides it
/// until the page is scrolled there. Without a pinned Back the page runs to a padding above the
/// bottom of the screen (`h = 800 - y - 20`, src/gui/screens/menu.py:19): 780, so the same
/// rows are drawn whole, and a row that runs past that line is cut there.
#[test]
fn a_row_below_the_page_draws_nothing_and_a_menu_without_back_has_a_taller_page() {
    let (mut model, _) = vm_of("xpubs.menu");
    let menu = model
        .spec
        .menus
        .get_mut("xpubs.menu")
        .expect("the menu of the master public keys");
    menu.items.push(item("Below the page", 5));
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let drawn = boxes(&vm);
    assert_eq!(drawn.len(), 8, "{drawn:?}");
    assert!(drawn.iter().all(|b| b.4 != "Below the page"), "{drawn:?}");
    assert_eq!(drawn[6], (20, 660, 440, 20, "Export multiple accounts"));

    model
        .spec
        .menus
        .get_mut("xpubs.menu")
        .expect("the menu")
        .back = None;
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let drawn = boxes(&vm);
    assert_eq!(drawn.len(), 8, "{drawn:?}");
    assert!(drawn.iter().all(|b| b.4 != "Back"), "{drawn:?}");
    assert_eq!(drawn[6], (20, 660, 440, 70, "Export multiple accounts"));
    assert_eq!(drawn[7], (20, 745, 440, 35, "Below the page"));
    for (i, a) in drawn.iter().enumerate() {
        for b in &drawn[i + 1..] {
            assert!(!overlap(*a, *b), "{a:?} over {b:?}");
        }
    }
}

#[test]
fn pin_screen_masked_area_and_shuffled_keypad() {
    let (mut model, vm) = vm_of("pin.setup.choose");
    assert_eq!(vm.template, "pin");
    // title and note of the state; a PIN screen has no network bar
    assert_eq!(
        vm.labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        [
            "Choose your PIN code",
            "Remember these words,they will stay the same on this device."
        ]
    );
    assert_eq!(
        (vm.topbar.as_str(), vm.background.as_str()),
        ("#192432", "#192432")
    );
    // the PIN text area starts empty in roboto_28 (31 px box); every digit typed is one bullet
    assert_eq!(vm.areas.len(), 1);
    assert!(vm.areas[0].masked);
    assert_eq!(
        (
            vm.areas[0].x,
            vm.areas[0].y,
            vm.areas[0].w,
            vm.areas[0].h,
            vm.areas[0].size,
            vm.areas[0].spacing,
            vm.areas[0].text.as_str()
        ),
        (20, 109, 440, 31, 28, 15, "")
    );
    assert_eq!(model.typed(), "");
    model
        .act(&Action::Digits("1234".into()))
        .expect("digits on the PIN screen");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(
        (model.state.as_str(), vm.areas[0].text.as_str()),
        ("pin.setup.choose", "\u{25cf}\u{25cf}\u{25cf}\u{25cf}")
    );
    // the screen shows dots; the model still has the digits
    assert_eq!(model.typed(), "1234");
    // the clear key starts the entry over and the screen stays
    model
        .act(&Action::Key("\u{F00D}".into()))
        .expect("clear key of the PIN keypad");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(
        (model.state.as_str(), vm.areas[0].text.as_str()),
        ("pin.setup.choose", "")
    );
    assert_eq!(model.typed(), "");
    // the keypad: 3 columns over the 480x480 map = 12 cells of 160x120 holding the ten digits,
    // the clear key and a blank; the digits sit in a new order on every showing, so the set is asserted
    assert_eq!(vm.keys.len(), 12);
    let boxes: Vec<(i64, i64, i64, i64)> = vm.keys.iter().map(|k| (k.x, k.y, k.w, k.h)).collect();
    assert_eq!(
        &boxes[..3],
        &[
            (0, 220, 160, 120),
            (160, 220, 160, 120),
            (320, 220, 160, 120)
        ]
    );
    assert_eq!(
        &boxes[9..],
        &[
            (0, 580, 160, 120),
            (160, 580, 160, 120),
            (320, 580, 160, 120)
        ]
    );
    let mut keys: Vec<&str> = vm.keys.iter().map(|k| k.key.as_str()).collect();
    keys.sort();
    assert_eq!(
        keys,
        ["", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "\u{F00D}"]
    );
    // the clear key and the blank cell keep their cells (row 4, first and last); the digit between
    // them is one of the ten
    assert_eq!(
        (
            vm.keys[9].key.as_str(),
            vm.keys[11].key.as_str(),
            vm.keys[11].text.as_str()
        ),
        ("\u{F00D}", "", "")
    );
    assert!(vm.keys[10].key.chars().all(|c| c.is_ascii_digit()));
    assert_eq!(vm.keys[9].text, "\u{2715}");
    // Next fills the button box of the template
    assert_eq!(
        vm.buttons
            .iter()
            .map(|b| (b.x, b.y, b.w, b.text.as_str()))
            .collect::<Vec<_>>(),
        [(20, 700, 440, "Next")]
    );
}

#[test]
fn pin_screen_with_cancel_shows_the_button_pair() {
    let (mut model, _) = vm_of("settings.device");
    model
        .act(&Action::Click("Change PIN code".into()))
        .expect("Change PIN code row");
    assert_eq!(model.state, "pin.change.old");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    // Cancel takes its box on the left, Next shrinks to the right half of the pair, whatever
    // the order the firmware creates them in: the row lists them as they stand
    assert_eq!(
        model
            .snapshot()
            .buttons
            .iter()
            .map(|b| plain(&b.text))
            .collect::<Vec<_>>(),
        ["Cancel", "Next"]
    );
    assert_eq!(
        vm.buttons
            .iter()
            .map(|b| (b.x, b.y, b.w, b.h, b.text.as_str()))
            .collect::<Vec<_>>(),
        [(250, 700, 210, 70, "Next"), (20, 700, 210, 70, "Cancel")]
    );
}

/// The k-th box on the screen is counted among the boxes as they stand, whatever order
/// the template met them in: top to bottom, then left to right, and the creation order
/// on one spot.
#[test]
fn the_kth_box_is_counted_as_the_boxes_stand() {
    // met: bottom right, top left, top right, bottom left
    let places: [Place; 4] = [(700, 250, 0), (20, 20, 1), (20, 250, 2), (700, 20, 3)];
    assert_eq!(
        (0..4).map(|k| kth_place(&places, k)).collect::<Vec<_>>(),
        [Some(1), Some(2), Some(3), Some(0)]
    );
    // two boxes on one spot: the one created first stands first
    assert_eq!(
        (0..2)
            .map(|k| kth_place(&[(20, 20, 7), (20, 20, 2)], k))
            .collect::<Vec<_>>(),
        [Some(2), Some(7)]
    );
    // nothing beyond the last box
    assert_eq!(kth_place(&places, 4), None);
    assert_eq!(kth_place(&[], 0), None);
}

#[test]
fn switch_without_toggle_row_is_off_and_untappable() {
    let (_, vm) = vm_of("wallet.confirm");
    assert_eq!(vm.switches.len(), 1);
    assert_eq!(
        (vm.switches[0].on, vm.switches[0].action.as_str()),
        (false, "")
    );
}

/// The mnemonic table of the backup prompt lists the words of the request, in their
/// order: the words the request set, each one a label of its own.
#[test]
fn backup_prompt_lists_the_words_of_the_request() {
    let spec = Spec::load();
    let words = spec
        .test_vector("phrase")
        .expect("the spec keeps its phrase")
        .to_string();
    let vars = BTreeMap::from([
        ("network".to_string(), Var::Str("regtest".into())),
        ("mnemonic".to_string(), Var::Str(words.clone())),
    ]);
    let model = Model::new(spec, "prompt.backup", vars);
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let wanted: Vec<&str> = words.split_whitespace().collect();
    let listed: Vec<&str> = vm
        .labels
        .iter()
        .map(|label| label.text.as_str())
        .filter(|text| wanted.contains(text))
        .collect();
    assert_eq!(listed, wanted);
}

#[test]
fn message_and_note_labels_keep_their_blank_lines() {
    let spec = Spec::load();
    let vars = BTreeMap::from([
        ("network".into(), Var::Str("regtest".into())),
        (
            "file".into(),
            Var::Str("sparrow.signed.73c5da0a.psbt".into()),
        ),
    ]);
    let model = Model::new(spec, "prompt.sd_saved", vars);
    let snap = model.snapshot();
    let expected_prompt =
        "\n\nProcessed request is saved to\n\nsparrow.signed.73c5da0a.psbt\n\nShow as QR code?";
    assert_eq!(snap.message, expected_prompt);
    let vm = snapshot_widgets(&model.spec, &model, &snap);
    assert_eq!(
        vm.labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        ["Success!", expected_prompt]
    );

    let vars = BTreeMap::from([
        ("network".into(), Var::Str("regtest".into())),
        ("first word".into(), Var::Str("abandon".into())),
    ]);
    let model = Model::new(Spec::load(), "alert.mnemonic_saved", vars);
    let snap = model.snapshot();
    let expected_alert =
        "You mnemonic is saved in plaintext to\n\nabandon.txt\n\nPlease keep it safe.";
    assert_eq!(snap.message, expected_alert);
    let vm = snapshot_widgets(&model.spec, &model, &snap);
    assert_eq!(
        vm.labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        ["Mnemonic is saved!", expected_alert]
    );

    let (_, vm) = vm_of("prompt.card_delete");
    assert_eq!(
        vm.labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        ["Are you sure?", "\n\nDelete the key from the card?"]
    );

    let (_, vm) = vm_of("alert.sd_no_files");
    assert_eq!(
        vm.labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        [
            "Host error",
            "\n\nNo matching files found on the SD card\nAllowed: .psbt, .txt, .json"
        ]
    );

    let (_, vm) = vm_of("input.passphrase");
    assert_eq!(
        vm.labels.iter().map(|l| l.text.as_str()).collect::<Vec<_>>(),
        [
            "Enter your passphrase:",
            "This passphrase creates a completely different set of keys\nand it is never stored on the device. Don't forget it!",
        ]
    );
}

#[test]
fn label_row_with_explicit_text_templates_variables_in_both_snapshot_and_widgets() {
    let mut spec = Spec::load();
    for (tpl, text) in [
        ("wallet_info", "Custom: {{policy}}"),
        ("wallet_address", "{{policy}}"),
    ] {
        let widgets = spec.templates.get_mut(tpl).unwrap()["widgets"]
            .as_array_mut()
            .unwrap();
        let row = widgets
            .iter_mut()
            .find(|w| w["role"].as_str() == Some("policy"))
            .unwrap();
        row["text"] = J::String(text.into());
    }
    let vars = BTreeMap::from([
        ("network".to_string(), Var::Str("regtest".into())),
        ("wallet.name".to_string(), Var::Str("Default".into())),
        (
            "policy".to_string(),
            Var::Str("Native Segwit, single key".into()),
        ),
    ]);
    let info_model = Model::new(spec, "wallet.info", vars);
    let info = info_model.snapshot();
    assert_eq!(info.labels, ["Custom: Native Segwit, single key"]);
    let info_vm = snapshot_widgets(&info_model.spec, &info_model, &info);
    assert_eq!(
        info_vm
            .labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        ["Default", "Custom: Native Segwit, single key"]
    );

    let empty_model = Model::new(
        Spec::load(),
        "wallet.info",
        BTreeMap::from([
            ("network".to_string(), Var::Str("regtest".into())),
            ("wallet.name".to_string(), Var::Str("Default".into())),
        ]),
    );
    let empty = empty_model.snapshot();
    assert!(empty.labels.is_empty());
    let empty_vm = snapshot_widgets(&empty_model.spec, &empty_model, &empty);
    assert_eq!(
        empty_vm
            .labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        ["Default"]
    );
}

#[test]
fn label_row_reads_text_from_compiled_spec_for_any_template_and_keeps_role_var_for_bare_placeholder(
) {
    let mut spec = Spec::load();
    let row_text = |s: &Spec, tpl: &str, role: &str| {
        s.templates[tpl]["widgets"]
            .as_array()
            .unwrap()
            .iter()
            .find(|w| w["type"].as_str() == Some("label") && w["role"].as_str() == Some(role))
            .and_then(|w| w["text"].as_str())
            .map(str::to_string)
    };
    assert_eq!(
        row_text(&spec, "wallet_confirm", "policy").as_deref(),
        Some("Policy: {{policy}}")
    );
    assert_eq!(
        row_text(&spec, "wallet_info", "policy").as_deref(),
        Some("Policy: {{policy}}")
    );
    assert_eq!(
        row_text(&spec, "wallet_address", "policy").as_deref(),
        Some("{{policy}}")
    );
    assert_eq!(
        row_text(&spec, "wallet_address", "warning").as_deref(),
        Some("{{gap limit / reuse warning}}")
    );
    for tpl in spec.templates.values() {
        for w in tpl["widgets"].as_array().unwrap() {
            if w["type"].as_str() != Some("label") {
                assert!(
                    w.get("text").is_none(),
                    "non-label widget should not carry text: {w}"
                );
            }
        }
    }

    let prog_widgets = spec.templates.get_mut("progress").unwrap()["widgets"]
        .as_array_mut()
        .unwrap();
    let prog_row = prog_widgets
        .iter_mut()
        .find(|w| w["role"].as_str() == Some("progress"))
        .unwrap();
    prog_row["text"] = J::String("Scanning: {{progress}}".into());
    let prog_model = Model::new(
        spec,
        "progress.card_wait",
        BTreeMap::from([("progress".to_string(), Var::Str("42%".into()))]),
    );
    let prog = prog_model.snapshot();
    assert_eq!(prog.labels, ["Scanning: 42%"]);
    let prog_vm = snapshot_widgets(&prog_model.spec, &prog_model, &prog);
    assert!(
        prog_vm.labels.iter().any(|l| l.text == "Scanning: 42%"),
        "{:?}",
        prog_vm.labels
    );

    let warn_model = Model::new(
        Spec::load(),
        "wallet.address",
        BTreeMap::from([
            ("network".to_string(), Var::Str("regtest".into())),
            ("wallet.name".to_string(), Var::Str("Default".into())),
            ("address".to_string(), Var::Str("bcrt1qexample".into())),
            (
                "policy".to_string(),
                Var::Str("Native Segwit, single key".into()),
            ),
            (
                "warning".to_string(),
                Var::Str("Address beyond gap limit".into()),
            ),
        ]),
    );
    let warn = warn_model.snapshot();
    // the policy, the address in groups of six letters, and the warning
    assert_eq!(
        warn.labels,
        [
            "Native Segwit, single key",
            format_addr("bcrt1qexample", 6, 4).as_str(),
            "Address beyond gap limit"
        ]
    );
    let warn_vm = snapshot_widgets(&warn_model.spec, &warn_model, &warn);
    assert!(
        warn_vm
            .labels
            .iter()
            .any(|l| l.text == "Address beyond gap limit"),
        "{:?}",
        warn_vm.labels
    );
}
