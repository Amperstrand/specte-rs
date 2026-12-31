//! The invariants of the touch tier through the public API of the model alone (SPECTER-DIFF-
//! FUZZ, specte-rs#442): what the cargo-fuzz targets assert (`fuzz/src/lib.rs`), as property
//! tests the `cargo test` of the workspace runs. The harness is the targets': a digit is fed
//! as `digits`, a key of a pad as `key`, a lift is a tap only of a press open on the same
//! screen since the last lift or reset (`2e20165`), and a twin model is fed the same events
//! with every digit mirrored (`9 - d`).
//!
//! - `pin-unmasked`: on a `PinScreen` an area that shows anything is masked, draws no digit,
//!   and shows one mask character per character typed;
//! - the pairing of the masked pad: the twin stands on the same screen and draws the same
//!   areas, holding an entry of the same length made of other digits;
//! - `digit-length-jump`, `delete-grows`: on a digit screen a digit moves the areas by what
//!   was fed at most, and a delete never grows one;
//! - `reset-kept-state`: a boot again draws what the first boot drew, no press open;
//! - `key-taken`: a key drawn on the screen answers `Ok` (on a PIN screen a digit key is not
//!   one the model takes as a key), a key of no pad is refused;
//! - no panic, and the entry and the trace bounded by the events.

use std::collections::BTreeMap;

use proptest::prelude::*;
use specte_model::{snapshot_widgets, Action, Clock, Model, Snapshot, Spec};

const LEFT: &str = "\u{F053}";
const CLOSE: &str = "\u{F00D}";
const MODES: [&str; 3] = ["pin.enter", "numeric.account", "derivation.input"];
const KEYS: [&str; 8] = [LEFT, CLOSE, "h", "/", "Back", "1", "2", "7"];
const DELETE_KEYS: [&str; 5] = [LEFT, CLOSE, "Back", "Delete", "<"];
const DIGIT_SCREENS: [&str; 3] = ["PinScreen", "NumericScreen", "DerivationScreen"];

struct FixedClock(u64);

impl Clock for FixedClock {
    fn now_ns(&mut self) -> u64 {
        self.0
    }
}

/// What happens to a screen: a tap (a digit fed, a key sent), a press held, a lift, a feed of
/// digits, a key of no pad, a boot again.
#[derive(Clone, Debug, PartialEq)]
enum Event {
    Tap(String),
    Press(String),
    Lift,
    Feed(String),
    Foreign,
    Reset,
}

fn digit() -> impl Strategy<Value = String> {
    (0u8..10).prop_map(|d| char::from(b'0' + d).to_string())
}

fn key() -> impl Strategy<Value = String> {
    prop_oneof![
        6 => digit(),
        1 => Just(KEYS[0].to_string()),
        1 => Just(KEYS[1].to_string()),
        1 => Just(KEYS[2].to_string()),
        1 => Just(KEYS[3].to_string()),
        1 => Just(KEYS[4].to_string()),
        1 => Just("x".to_string()),
    ]
}

fn event() -> impl Strategy<Value = Event> {
    prop_oneof![
        6 => key().prop_map(Event::Tap),
        2 => key().prop_map(Event::Press),
        3 => Just(Event::Lift),
        2 => digit().prop_map(Event::Feed),
        1 => Just(Event::Foreign),
        1 => Just(Event::Reset),
    ]
}

fn on(screen: &str) -> Model {
    Model::with_clock(Spec::load(), screen, BTreeMap::new(), Box::new(FixedClock(1)))
}

fn is_digit(k: &str) -> bool {
    k.len() == 1 && k.as_bytes()[0].is_ascii_digit()
}

fn mirror(k: &str) -> String {
    k.chars()
        .map(|c| if c.is_ascii_digit() { char::from(b'9' - (c as u8 - b'0')) } else { c })
        .collect()
}

fn areas_of(model: &Model) -> Vec<(String, bool)> {
    snapshot_widgets(&model.spec, model, &model.snapshot())
        .areas
        .iter()
        .map(|a| (a.text.clone(), a.masked))
        .collect()
}

fn lens_of(model: &Model) -> Vec<usize> {
    let mut lens: Vec<usize> = snapshot_widgets(&model.spec, model, &model.snapshot())
        .areas
        .iter()
        .map(|a| a.text.chars().count())
        .collect();
    lens.sort_unstable();
    lens
}

/// The lift of the finger: a tap only of a press open on the screen the model stands on.
fn lift(
    model: &mut Model,
    twin: &mut Model,
    pressed: &mut Option<(String, String)>,
) -> Option<(String, Result<Snapshot, String>)> {
    let (key, at) = pressed.take()?;
    if at != model.snapshot().state {
        return None;
    }
    let result = model.act(&Action::Key(key.clone()));
    let _ = twin.act(&Action::Key(key.clone()));
    Some((key, result))
}

proptest! {
    #![proptest_config(ProptestConfig { cases: 128, ..ProptestConfig::default() })]

    #[test]
    fn the_invariants_of_the_tier_hold_through_the_public_api(
        screen in prop::sample::select(&MODES[..]),
        events in prop::collection::vec(event(), 0..16),
    ) {
        let first = on(screen);
        let boot = snapshot_widgets(&first.spec, &first, &first.snapshot());
        let mut model = on(screen);
        let mut twin = on(screen);
        let mut pressed: Option<(String, String)> = None;
        for (n, event) in events.iter().enumerate() {
            let before = model.snapshot();
            let before_widgets = snapshot_widgets(&model.spec, &model, &before);
            let mut fed = 0usize;
            let mut key_result: Option<(String, bool)> = None;
            match event {
                Event::Tap(k) => {
                    if is_digit(k) {
                        fed = 1;
                        model.act(&Action::Digits(k.clone())).expect("the digits command is taken");
                        let _ = twin.act(&Action::Digits(mirror(k)));
                    } else {
                        pressed = Some((k.clone(), before.state.clone()));
                        if let Some((key, result)) = lift(&mut model, &mut twin, &mut pressed) {
                            key_result = Some((key, result.is_ok()));
                        }
                    }
                }
                Event::Press(k) => pressed = Some((k.clone(), before.state.clone())),
                Event::Lift => {
                    if let Some((key, result)) = lift(&mut model, &mut twin, &mut pressed) {
                        key_result = Some((key, result.is_ok()));
                    }
                }
                Event::Feed(d) => {
                    fed = d.chars().count();
                    model.act(&Action::Digits(d.clone())).expect("the digits command is taken");
                    let _ = twin.act(&Action::Digits(mirror(d)));
                }
                Event::Foreign => {
                    pressed = Some(("x".to_string(), before.state.clone()));
                    let (key, result) = lift(&mut model, &mut twin, &mut pressed).expect("the press was just made");
                    key_result = Some((key, result.is_ok()));
                }
                Event::Reset => {
                    model = on(screen);
                    twin = on(screen);
                    pressed = None;
                }
            }
            let snap = model.snapshot();
            let widgets = snapshot_widgets(&model.spec, &model, &snap);
            let typed = model.typed();
            if snap.legacy_class == "PinScreen" {
                for (text, masked) in areas_of(&model) {
                    prop_assert!(text.is_empty() || masked, "pin-unmasked: {:?}", text);
                    prop_assert!(!text.chars().any(|c| c.is_ascii_digit()), "pin-unmasked: a digit is drawn");
                    prop_assert_eq!(text.chars().count(), typed.chars().count(), "one mask character per character typed");
                }
            }
            let twin_snap = twin.snapshot();
            prop_assert_eq!(twin_snap.state.as_str(), snap.state.as_str(), "the twin stands on the same screen");
            if snap.legacy_class == "PinScreen" {
                let drawn: Vec<(String, bool)> = widgets.areas.iter().map(|a| (a.text.clone(), a.masked)).collect();
                prop_assert_eq!(areas_of(&twin), drawn, "the masked pad pairs: the area depends on how many were typed, not on which");
                prop_assert_eq!(twin.typed().chars().count(), typed.chars().count());
                if !typed.is_empty() {
                    let twin_typed = twin.typed();
                prop_assert_ne!(twin_typed.as_str(), typed.as_str(), "the twin typed other digits");
                }
            }
            if fed > 0 && DIGIT_SCREENS.contains(&before.legacy_class.as_str()) {
                let after_lens = lens_of(&model);
                let before_lens = { let mut l: Vec<usize> = before_widgets.areas.iter().map(|a| a.text.chars().count()).collect(); l.sort_unstable(); l };
                prop_assert!(before_lens.len() == after_lens.len() && before_lens.iter().zip(&after_lens).all(|(b, a)| a.abs_diff(*b) <= fed), "digit-length-jump: {:?} to {:?} on {}", before_lens, after_lens, before.legacy_class);
            }
            if let Some((k, ok)) = &key_result {
                if DELETE_KEYS.contains(&k.as_str()) {
                    let after_lens = lens_of(&model);
                    let before_lens = { let mut l: Vec<usize> = before_widgets.areas.iter().map(|a| a.text.chars().count()).collect(); l.sort_unstable(); l };
                    prop_assert!(!(before_lens.len() == after_lens.len() && before_lens.iter().zip(&after_lens).any(|(b, a)| b < a)), "delete-grows: {:?}", k);
                }
                let on_pad = before_widgets.keys.iter().any(|x| x.key == *k);
                let expect_ok = if is_digit(k) { before.legacy_class == "NumericScreen" || before.legacy_class == "DerivationScreen" } else { on_pad };
                prop_assert_eq!(*ok, expect_ok, "key-taken: {:?} on {}", k, before.legacy_class);
            }
            if *event == Event::Reset {
                prop_assert!(widgets == boot, "reset-kept-state");
                prop_assert_eq!(snap.state.as_str(), screen);
                prop_assert!(pressed.is_none());
            }
            prop_assert!(typed.chars().count() <= 2 * (n + 1), "the entry is bounded by the events");
            prop_assert!(model.trace.len() <= 4 * (n + 1) + 4, "the trace is bounded by the events");
        }
    }
}
