//! The controls of a screen of settings (`HostSettings`, src/gui/screens/settings.py:6-22):
//! each a label, a hint under it, and a switch. The label and the hint are the ones the
//! state lists for the control, and the device says them, as the simulator of the legacy
//! lists them. The row of the hint had no `repeat` in the spec: no state met it, and it was
//! never drawn.

use super::*;

const USB_HINT: &str = "This setting will completely enable or disable this communication channel and remove corresponding button from the main menu";

/// The label the legacy puts over the switch of each control, as its code writes it
/// (`add_label(" OFF                              ON  ", scr=self.page)`,
/// src/gui/screens/settings.py:26): its run of spaces is its layout.
const OFF_ON: &str = " OFF                              ON  ";

#[test]
fn a_control_is_drawn_with_its_label_and_its_hint() {
    let (model, _) = vm_of("host.settings.usb");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let label = vm
        .labels
        .iter()
        .find(|l| l.y == 100)
        .expect("the label of the control");
    assert_eq!(label.text, "Enable USB communication");
    // under the label, 30 px below it, in the style of a hint
    // (`add_label(control.get("hint", ""), y + 30, style="hint")`, settings.py:18-23),
    // wrapped in the width of the row and as high as the lines it takes: the hint of the
    // USB communication is 124 characters, 48 to a line with the font of the renderer
    // (`char_px`), three lines
    let hint = vm
        .labels
        .iter()
        .find(|l| l.y == 130)
        .expect("the hint of the control is drawn");
    assert_eq!(hint.text, USB_HINT);
    assert_eq!(
        (
            hint.x,
            hint.w,
            hint.h,
            hint.size,
            hint.color.as_str(),
            hint.center,
            hint.wrap
        ),
        (20, 440, 58, 16, "#8B9AA5", true, true)
    );
    // the switch 10 px under the hint (`switch.align(hint, lv.ALIGN.OUT_BOTTOM_MID, 0, 10)`,
    // settings.py:24-25)
    // (three lines: 18 and twice 20, the 2 px between two lines included)
    assert_eq!(switches(&vm), [(190, 198, 100, 30)]);
    // and the device says both, the label first, then the label over the switch
    assert_eq!(
        model.snapshot().labels,
        ["Enable USB communication", USB_HINT, OFF_ON]
    );
}

/// Where the switches stand: (x, y, width, height) of each.
fn switches(vm: &ScreenWidgets) -> Vec<(i64, i64, i64, i64)> {
    vm.switches.iter().map(|s| (s.x, s.y, s.w, s.h)).collect()
}

#[test]
fn every_control_follows_the_one_before_by_the_height_of_its_hint() {
    // the legacy keeps no pitch: the switch stands 10 px under the hint, as high as the
    // hint is, and the next control 80 px under the top of the label "OFF ... ON" it
    // centres on the switch (settings.py:17-31). The hint of the QR scanner takes two
    // lines (79 characters), the three others one.
    let (model, _) = vm_of("host.settings.qr");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let hints = vm
        .labels
        .iter()
        .filter(|l| l.size == 16 && l.y > 100)
        .map(|l| (l.y, l.h, l.text.as_str()))
        .collect::<Vec<_>>();
    assert_eq!(
        hints,
        [
            (
                130,
                38,
                "Enable or disable QR scanner and remove corresponding button from the main menu"
            ),
            (291, 18, "To beep or not to beep?"),
            (432, 18, "Laser eyes!"),
            (573, 18, "Can create blicks on the screen")
        ]
    );
    // the labels of the controls at 100, then 40 + 38 + 83, then twice 40 + 18 + 83 further
    // (the label over each switch is of the same font: left out here)
    let labels = vm
        .labels
        .iter()
        .filter(|l| l.size == 22 && l.y > 60 && l.y < 690 && l.text != OFF_ON)
        .map(|l| (l.y, l.text.as_str()))
        .collect::<Vec<_>>();
    assert_eq!(
        labels,
        [
            (100, "Enable QR scanner"),
            (261, "Sound"),
            (402, "Aim light"),
            (543, "Flashlight")
        ]
    );
    // and the switches 10 px under the hints; the last ends at 631, above the buttons (700)
    assert_eq!(
        switches(&vm),
        [
            (190, 178, 100, 30),
            (190, 319, 100, 30),
            (190, 460, 100, 30),
            (190, 601, 100, 30)
        ]
    );
    let last = switches(&vm)[3];
    assert!(last.1 + last.3 <= 700);
    assert_eq!(
        model.snapshot().labels,
        [
            "Enable QR scanner",
            "Enable or disable QR scanner and remove corresponding button from the main menu",
            OFF_ON,
            "Sound",
            "To beep or not to beep?",
            OFF_ON,
            "Aim light",
            "Laser eyes!",
            OFF_ON,
            "Flashlight",
            "Can create blicks on the screen",
            OFF_ON,
        ]
    );
}

#[test]
fn the_label_over_each_switch_is_drawn_as_the_legacy_writes_it() {
    // one label over the switch of each control, centred on it
    // (`lbl.align(switch, lv.ALIGN.CENTER, 0, 0)`, settings.py:27): 24 px in a switch of
    // 30, so 3 px under its top, as wide as the row, its text centred; and its text as the
    // code of the legacy writes it, the run of spaces included: they put OFF at one end of
    // the row and ON at the other. The registry of the legacy's simulator lists the label
    // so, its text as it was given (`hil/trace_board.py`, `add_label`).
    let over = |vm: &ScreenWidgets| {
        vm.labels
            .iter()
            .filter(|l| l.text == OFF_ON)
            .map(|l| {
                (
                    l.x,
                    l.y,
                    l.w,
                    l.h,
                    l.size,
                    l.color.clone(),
                    l.center,
                    l.wrap,
                    l.opacity,
                )
            })
            .collect::<Vec<_>>()
    };
    let (model, _) = vm_of("host.settings.usb");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let control = vm
        .labels
        .iter()
        .find(|l| l.text == "Enable USB communication")
        .expect("the label of the control");
    assert_eq!(
        over(&vm),
        [(
            20,
            201,
            440,
            24,
            control.size,
            control.color.clone(),
            true,
            false,
            100
        )]
    );
    let (model, _) = vm_of("host.settings.qr");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    // 3 px under the top of each switch (178, 319, 460, 601)
    assert_eq!(
        over(&vm).iter().map(|l| l.1).collect::<Vec<_>>(),
        [181, 322, 463, 604]
    );
    // a control without a hint: its switch at 158 (an empty hint is one line, 18 px)
    let (mut model, _) = vm_of("host.settings.usb");
    model
        .spec
        .states
        .get_mut("host.settings.usb")
        .expect("the state")
        .controls = vec![serde_json::json!({"label": "Sound"})];
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(
        over(&vm),
        [(
            20,
            161,
            440,
            24,
            22,
            "#FFFFFF".to_string(),
            true,
            false,
            100
        )]
    );
}

#[test]
fn a_control_without_a_hint_says_its_label_alone() {
    // the hint is optional on the legacy (`control.get("hint", "")`): nothing is said for it
    let (model, _) = vm_of("host.settings.usb");
    let mut st = model.spec.states["host.settings.usb"].clone();
    st.controls = vec![
        serde_json::json!({"label": "Sound"}),
        serde_json::json!({"label": "Aim light", "hint": "Laser eyes!"}),
    ];
    // and over the switch of each control the label of the legacy, as it writes it
    assert_eq!(
        model.labels_of(&st),
        ["Sound", OFF_ON, "Aim light", "Laser eyes!", OFF_ON]
    );
    st.controls.clear();
    assert!(model.labels_of(&st).is_empty());
}

#[test]
fn a_control_with_a_label_and_no_hint_draws_no_hint_row() {
    // the hint is optional on the legacy (`control.get("hint", "")`, settings.py:18-23):
    // its row stays empty, and the label is not repeated in it
    let (mut model, _) = vm_of("host.settings.usb");
    model
        .spec
        .states
        .get_mut("host.settings.usb")
        .expect("the state")
        .controls = vec![serde_json::json!({"label": "Sound"})];
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let rows = vm
        .labels
        .iter()
        .filter(|l| l.y == 100 || l.y == 130)
        .map(|l| (l.y, l.text.as_str()))
        .collect::<Vec<_>>();
    assert_eq!(rows, [(100, "Sound")]);
    // an empty label stands for it on the legacy, one line of the font high (LVGL keeps a
    // label with no text as high as a line: 18 on the oracle), and nothing is drawn in it:
    // the switch stands where a hint of one line puts it, 58 px under the label
    assert_eq!(switches(&vm), [(190, 158, 100, 30)]);
}

#[test]
fn the_rows_of_the_controls_agree_with_the_rule_that_places_them() {
    // the rule reads the label of the first control from the template; the hint is 30 px
    // under a label and the switch 10 px under a hint of one line: the boxes of the
    // template say the same, or the template and the rule have drifted apart
    let spec = Spec::load();
    let row = |role: &str| -> [i64; 4] {
        let w = spec.templates["host_settings"]["widgets"]
            .as_array()
            .unwrap()
            .iter()
            .find(|w| w["role"].as_str() == Some(role))
            .expect("the row of the template");
        let b: Vec<i64> = w["box"]
            .as_array()
            .unwrap()
            .iter()
            .map(|v| v.as_i64().unwrap())
            .collect();
        [b[0], b[1], b[2], b[3]]
    };
    assert_eq!(row("control_label"), [20, 100, 440, 24]);
    assert_eq!(row("control_hint"), [20, 130, 440, 18]);
    assert_eq!(row("switch"), [190, 158, 100, 30]);
    // the label over the switch: the rule reads its width and its height, and centres it
    // on the switch (its x is the switch's centre less half the width); the x and the y
    // of the template are the catalogue's, unread: the x is pinned here all the same
    let over = row("switch_label");
    assert_eq!((over[0], over[2], over[3]), (20, 440, 24));
    // and the rule reads the template, not the same numbers written twice: with the label
    // of the first control moved to 90, the hint narrowed to 180 and the switch moved and
    // made the legacy's height, the column follows, and the label over the switch is
    // centred on the switch as it is now: (33 - 24) / 2 = 4 px under its top, its centre
    // on the switch's (150 + 100 / 2 - 440 / 2 = -20)
    let (mut model, _) = vm_of("host.settings.usb");
    let widgets = model.spec.templates.get_mut("host_settings").unwrap()["widgets"]
        .as_array_mut()
        .unwrap();
    for w in widgets.iter_mut() {
        match w["role"].as_str() {
            Some("control_label") => w["box"] = serde_json::json!([20, 90, 440, 24]),
            Some("control_hint") => w["box"] = serde_json::json!([20, 120, 180, 18]),
            Some("switch") => w["box"] = serde_json::json!([150, 158, 100, 33]),
            _ => {}
        }
    }
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let label = vm
        .labels
        .iter()
        .find(|l| l.text == "Enable USB communication")
        .expect("the label");
    assert_eq!((label.x, label.y, label.w, label.h), (20, 90, 440, 24));
    let hint = vm
        .labels
        .iter()
        .find(|l| l.text == USB_HINT)
        .expect("the hint");
    // 20 characters to a line at 180 px: more lines than the three of 440, each 18 px and
    // 2 px more between two
    assert_eq!((hint.x, hint.y, hint.w), (20, 120, 180));
    assert!(
        hint.h > 58 && (hint.h + 2) % 20 == 0,
        "the hint: {}",
        hint.h
    );
    assert_eq!(
        switches(&vm),
        [(150, 120 + hint.h + 10, 100, 33)],
        "the switch 10 px under the hint, wherever it ends"
    );
    let over = vm
        .labels
        .iter()
        .find(|l| l.text == OFF_ON)
        .expect("the label over the switch");
    assert_eq!(
        (over.x, over.y, over.w, over.h),
        (-20, 120 + hint.h + 10 + 4, 440, 24),
        "centred on the switch as the template now has it, not on the numbers of the rule"
    );
}

#[test]
fn a_hint_with_a_newline_is_two_lines() {
    // the hint of the legacy's experimental settings carries a newline (src/specter.py:539);
    // its label is two lines, 38 px, and the switch 10 px under it (169 under a hint at
    // 121, on the oracle, by the reader of #602, 2026-12-30). The two parts of this hint
    // fit one line of 48 when the newline is folded: the newline is what makes the second
    let (mut model, _) = vm_of("host.settings.usb");
    model
        .spec
        .states
        .get_mut("host.settings.usb")
        .expect("the state")
        .controls = vec![serde_json::json!({
        "label": "Experimental",
        "hint": "Two lines here\nby a newline"
    })];
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let hint = vm.labels.iter().find(|l| l.size == 16).expect("the hint");
    assert_eq!((hint.y, hint.h), (130, 38));
    assert_eq!(switches(&vm), [(190, 178, 100, 30)]);
}

#[test]
fn a_note_does_not_move_the_controls_in_the_port() {
    // The legacy lowers the column by the height of a note (`y += self.note.get_height()`,
    // settings.py:10-13): with "No Scanner Detected" the labels of the QR settings stand
    // at 109 on its screen and at 91 without it. The port draws the note and keeps its
    // column where the template puts it: said by the ledger
    // (`DIV.a-note-does-not-move-the-controls`)
    let (model, _) = vm_of("host.settings.qr");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert!(vm
        .labels
        .iter()
        .any(|l| l.text == "No Scanner Detected" && l.y == 56));
    let labels = vm
        .labels
        .iter()
        .filter(|l| l.size == 22 && l.y > 60 && l.y < 690 && l.text != OFF_ON)
        .map(|l| l.y)
        .collect::<Vec<_>>();
    assert_eq!(labels, [100, 261, 402, 543]);
}
