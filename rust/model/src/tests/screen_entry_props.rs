//! Property tests of the entry of a screen (SPECTER-DIFF-FUZZ, specte-rs#442): random
//! sequences of what a finger and a device do to the PIN, the account number and the
//! derivation, against the invariants the touch tier names (`tools/differential/touch.py`,
//! `violations`, read there and asserted here at the model's own API).
//!
//! The pointer is the harness's: a press is remembered with the screen it was read on, and a
//! lift is a tap only of a press open on the same screen since the last lift or reset — the
//! rule of `2e20165`. A tap on a digit is fed as the `digits` command, the way the device
//! feeds it (a digit is never a `key` on a digit screen); every other key of the pad as a key.
//!
//! What is asserted after every event:
//!
//! - `pin-unmasked`: a PIN screen draws no digit, only its mask, one character per character
//!   typed;
//! - the pairing of the masked pad: a twin fed the same sequence with every digit mirrored
//!   (`9 - d`) draws the same area and holds an entry of the same length;
//! - `digit-length-jump`: a digit moves the entry by one character at most;
//! - `delete-grows`: a key that takes a character back never grows the entry;
//! - `reset-kept-state`: a boot again draws what the first boot drew, with nothing pressed;
//! - `key-taken`: a key of the screen's pad is never refused; a key of no pad is left to the
//!   rows, which refuse it;
//! - `tap-without-press`: no key reaches the model without a press of it open on the screen;
//! - and no panic, with the entry, the trace and the stack bounded by the events.

use super::*;
use proptest::prelude::*;

const LEFT: &str = "\u{F053}";
const CLOSE: &str = "\u{F00D}";
/// The screens with a digit pad: the PIN, the account number, the derivation.
const SCREENS: [&str; 3] = ["pin.enter", "numeric.account", "derivation.input"];
/// The keys that take a character back or start the entry over (`DELETE_KEYS` of the tier).
const DELETE_KEYS: [&str; 5] = ["\u{F053}", "\u{F00D}", "Back", "Delete", "<"];
/// The most events of a sequence.
const STEPS: usize = 24;

/// What happens to a screen.
#[derive(Clone, Debug, PartialEq)]
enum Event {
    /// a finger goes down on a key and comes up on it: one tap
    Tap(String),
    /// a finger goes down on a key and stays
    Press(String),
    /// the finger comes up: a tap only of a press open on this screen
    Lift,
    /// the device feeds a digit (`digits`)
    Feed(String),
    /// the device boots again on the same screen
    Reset,
}

/// What one event did.
#[derive(Debug)]
enum Did {
    /// no model call (a press, or a lift with no press open on this screen)
    Nothing,
    /// a model call: its answer, the key if a key was tapped, the digits fed
    Called {
        result: Result<Snapshot, String>,
        key: Option<String>,
        digits: usize,
    },
    /// a boot again
    Reset,
}

/// The finger of the harness: the press open since the last lift or reset, with the screen it
/// was read on; how many presses were made and how many lifts became taps.
#[derive(Default)]
struct Finger {
    pressed: Option<(String, String)>,
    presses: usize,
    taps: usize,
}

/// One digit, `0` to `9`.
fn digit() -> impl Strategy<Value = String> {
    (0u8..10).prop_map(|d| char::from(b'0' + d).to_string())
}

/// A key: a digit most of the time, else one of the keys of the pads or a key of no pad.
fn any_key() -> impl Strategy<Value = String> {
    prop_oneof![
        6 => digit(),
        1 => Just(LEFT.to_string()),
        1 => Just(CLOSE.to_string()),
        1 => Just("h".to_string()),
        1 => Just("/".to_string()),
        1 => Just("Back".to_string()),
        1 => Just("x".to_string()),
    ]
}

fn event() -> impl Strategy<Value = Event> {
    prop_oneof![
        6 => any_key().prop_map(Event::Tap),
        2 => any_key().prop_map(Event::Press),
        3 => Just(Event::Lift),
        2 => digit().prop_map(Event::Feed),
        1 => Just(Event::Reset),
    ]
}

/// Whether a key is one digit.
fn is_digit(k: &str) -> bool {
    k.len() == 1 && k.as_bytes()[0].is_ascii_digit()
}

/// `k` with every digit mirrored (`9 - d`): another entry of the same length.
fn mirror(k: &str) -> String {
    k.chars()
        .map(|c| if c.is_ascii_digit() { char::from(b'9' - (c as u8 - b'0')) } else { c })
        .collect()
}

/// The model on `screen`, the recorded answers of the spec behind it, a clock that stands
/// still (two models made this way draw the same pad).
fn on(screen: &str) -> Model {
    Model::with_clock(Spec::load(), screen, BTreeMap::new(), Box::new(FixedClock(1)))
}

/// The text areas a screen draws: their text and whether they are masked.
fn areas_of(model: &Model) -> Vec<(String, bool)> {
    snapshot_widgets(&model.spec, model, &model.snapshot())
        .areas
        .into_iter()
        .map(|a| (a.text, a.masked))
        .collect()
}

/// One event on `model`, and the same on the twin with the digits mirrored.
fn step(model: &mut Model, twin: &mut Model, finger: &mut Finger, event: &Event, screen: &str) -> Did {
    match event {
        Event::Tap(k) => {
            finger.presses += 1;
            finger.pressed = Some((k.clone(), model.state.clone()));
            step(model, twin, finger, &Event::Lift, screen)
        }
        Event::Press(k) => {
            finger.presses += 1;
            finger.pressed = Some((k.clone(), model.state.clone()));
            Did::Nothing
        }
        Event::Lift => match finger.pressed.take() {
            // the rule of the tier: a lift is a tap only of a press open on this screen
            Some((k, at)) if at == model.state => {
                finger.taps += 1;
                if is_digit(&k) {
                    let result = model.act(&Action::Digits(k.clone()));
                    let _ = twin.act(&Action::Digits(mirror(&k)));
                    Did::Called {
                        result,
                        key: None,
                        digits: 1,
                    }
                } else {
                    let result = model.act(&Action::Key(k.clone()));
                    let _ = twin.act(&Action::Key(k.clone()));
                    Did::Called {
                        result,
                        key: Some(k),
                        digits: 0,
                    }
                }
            }
            _ => Did::Nothing,
        },
        Event::Feed(d) => {
            let result = model.act(&Action::Digits(d.clone()));
            let _ = twin.act(&Action::Digits(mirror(d)));
            Did::Called {
                result,
                key: None,
                digits: d.chars().count(),
            }
        }
        Event::Reset => {
            *model = on(screen);
            *twin = on(screen);
            finger.pressed = None;
            Did::Reset
        }
    }
}

proptest! {
    #![proptest_config(ProptestConfig { cases: 256, ..ProptestConfig::default() })]

    #[test]
    fn a_finger_and_a_device_never_break_the_invariants_of_the_tier(
        screen in prop::sample::select(&SCREENS[..]),
        events in prop::collection::vec(event(), 0..STEPS),
    ) {
        let first = on(screen);
        let boot = snapshot_widgets(&first.spec, &first, &first.snapshot());
        let pad = first.theme_keys(screen);
        assert!(pad.len() >= 12, "{screen} has a keypad");
        let mut model = on(screen);
        let mut twin = on(screen);
        let mut finger = Finger::default();
        for (n, event) in events.iter().enumerate() {
            let before_typed = model.typed().chars().count();
            let before_state = model.state.clone();
            let did = step(&mut model, &mut twin, &mut finger, event, screen);
            let after_typed = model.typed().chars().count();
            let same_screen = model.state == before_state && before_state == screen;
            match &did {
                Did::Reset => {
                    prop_assert_eq!(model.state.as_str(), screen, "reset: the screen it booted on");
                    prop_assert!(model.stack.is_empty(), "reset kept the stack");
                    prop_assert!(finger.pressed.is_none(), "reset kept the press");
                    prop_assert_eq!(model.typed(), "", "reset kept the entry");
                    let drawn = snapshot_widgets(&model.spec, &model, &model.snapshot());
                    prop_assert!(drawn == boot, "reset-kept-state: the screen is not what it booted as");
                }
                Did::Called { result, key, digits } if same_screen => {
                    if *digits > 0 {
                        prop_assert!(
                            after_typed <= before_typed + digits,
                            "digit-length-jump: {} to {} for {} digit(s) on {}",
                            before_typed, after_typed, digits, screen
                        );
                    }
                    if let Some(k) = key {
                        if DELETE_KEYS.contains(&k.as_str()) {
                            prop_assert!(after_typed <= before_typed, "delete-grows: {:?} on {}", k, screen);
                        }
                        let on_pad = pad.iter().any(|p| p == k);
                        prop_assert_eq!(
                            result.is_ok(),
                            on_pad,
                            "key-taken: {:?} on {} ({}): {:?}",
                            k,
                            screen,
                            if on_pad { "a key of the pad" } else { "a key of no pad" },
                            result
                        );
                    }
                }
                _ => {}
            }
            // a PIN screen never shows its entry, only its mask: one character per character typed
            if model.template_of(&model.state) == Some("pin") {
                for (text, masked) in areas_of(&model) {
                    prop_assert!(text.chars().count() == 0 || masked, "pin-unmasked: {:?}", text);
                    prop_assert!(!text.chars().any(|c| c.is_ascii_digit()), "pin-unmasked: a digit is drawn");
                    prop_assert_eq!(text.chars().count(), after_typed, "the mask is one character per character typed");
                }
                prop_assert_eq!(twin.state.as_str(), model.state.as_str(), "the twin stands on the same screen");
                prop_assert_eq!(twin.typed().chars().count(), after_typed, "the twin typed as many");
                if after_typed > 0 {
                    prop_assert_ne!(twin.typed(), model.typed(), "the twin typed other digits");
                }
                prop_assert_eq!(areas_of(&twin), areas_of(&model), "the masked pad pairs: the area depends on how many were typed, not on which");
            }
            // a tap is a lift of a press since the last lift or reset, and no key arrives otherwise
            prop_assert!(finger.taps <= finger.presses, "tap-without-press");
            if *event == Event::Lift {
                prop_assert!(finger.pressed.is_none(), "a lift ends the press, a tap or not");
            }
            // no panic, and a state bounded by the events
            prop_assert!(after_typed <= 2 * (n + 1), "the entry grows by two characters per event at most");
            prop_assert!(model.trace.len() <= 4 * (n + 1) + 4, "the trace is bounded by the events");
            prop_assert!(model.stack.len() <= n + 1, "the stack is bounded by the events");
        }
    }
}
