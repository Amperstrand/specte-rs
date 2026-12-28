//! The controls of a screen of settings (`HostSettings`, src/gui/screens/settings.py:6-22):
//! each a label, a hint under it, and a switch. The label and the hint are the ones the
//! state lists for the control, and the device says them, as the simulator of the legacy
//! lists them. The row of the hint had no `repeat` in the spec: no state met it, and it was
//! never drawn.

use super::*;

const USB_HINT: &str = "This setting will completely enable or disable this communication channel and remove corresponding button from the main menu";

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
    // under the label, in the box the spec gives the row, in the style of a hint
    // (`add_label(control.get("hint", ""), y + 30, style="hint")`, settings.py:18-23)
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
            hint.center
        ),
        (20, 440, 36, 16, "#8B9AA5", true)
    );
    // and the device says both, the label first
    assert_eq!(
        model.snapshot().labels,
        ["Enable USB communication", USB_HINT]
    );
}

#[test]
fn every_control_is_drawn_on_the_pitch_of_the_one_before() {
    let (model, _) = vm_of("host.settings.qr");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    let hints = vm
        .labels
        .iter()
        .filter(|l| l.size == 16 && l.y > 100)
        .map(|l| (l.y, l.text.as_str()))
        .collect::<Vec<_>>();
    assert_eq!(
        hints,
        [
            (
                130,
                "Enable or disable QR scanner and remove corresponding button from the main menu"
            ),
            (270, "To beep or not to beep?"),
            (410, "Laser eyes!"),
            (550, "Can create blicks on the screen")
        ]
    );
    assert_eq!(
        model.snapshot().labels,
        [
            "Enable QR scanner",
            "Enable or disable QR scanner and remove corresponding button from the main menu",
            "Sound",
            "To beep or not to beep?",
            "Aim light",
            "Laser eyes!",
            "Flashlight",
            "Can create blicks on the screen",
        ]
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
    assert_eq!(model.labels_of(&st), ["Sound", "Aim light", "Laser eyes!"]);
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
}
