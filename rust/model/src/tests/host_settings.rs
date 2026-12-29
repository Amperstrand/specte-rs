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
        (20, 440, 54, 16, "#8B9AA5", true, true)
    );
    // the switch 10 px under the hint (`switch.align(hint, lv.ALIGN.OUT_BOTTOM_MID, 0, 10)`,
    // settings.py:24-25)
    assert_eq!(switches(&vm), [(190, 194, 100, 30)]);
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
                36,
                "Enable or disable QR scanner and remove corresponding button from the main menu"
            ),
            (289, 18, "To beep or not to beep?"),
            (430, 18, "Laser eyes!"),
            (571, 18, "Can create blicks on the screen")
        ]
    );
    // the labels of the controls at 100, then 40 + 36 + 83, then twice 40 + 18 + 83 further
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
            (259, "Sound"),
            (400, "Aim light"),
            (541, "Flashlight")
        ]
    );
    // and the switches 10 px under the hints; the last ends at 629, above the buttons (700)
    assert_eq!(
        switches(&vm),
        [
            (190, 176, 100, 30),
            (190, 317, 100, 30),
            (190, 458, 100, 30),
            (190, 599, 100, 30)
        ]
    );
    assert!(599 + 30 <= 700);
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
            197,
            440,
            24,
            control.size,
            control.color.clone(),
            true,
            false
        )]
    );
    let (model, _) = vm_of("host.settings.qr");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    // 3 px under the top of each switch (176, 317, 458, 599)
    assert_eq!(
        over(&vm).iter().map(|l| l.1).collect::<Vec<_>>(),
        [179, 320, 461, 602]
    );
    // a control without a hint: its switch at 140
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
        [(20, 143, 440, 24, 22, "#FFFFFF".to_string(), true, false)]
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
    // an empty label stands for it on the legacy, of no height: the switch is 40 px under
    // the label of the control, where the hint would stand, and 10 px more
    assert_eq!(switches(&vm), [(190, 140, 100, 30)]);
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
    // the label over the switch, centred on it: 3 px under its top
    assert_eq!(row("switch_label"), [20, 161, 440, 24]);
}
