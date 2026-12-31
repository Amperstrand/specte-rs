//! The harness of the two cargo-fuzz targets (SPECTER-DIFF-FUZZ, specte-rs#442): bytes to
//! events, the events to calls of the public API of `specte-model`, and the invariants of the
//! touch tier (`tools/differential/touch.py`, `violations`, read there) asserted after every
//! event. The crate is its own workspace: nothing here is built by a stable cargo of `rust/`.
//!
//! A case boots a model on one of [`MODES`] (or, for the pad, [`PIN_SCREENS`]), then runs its
//! events in order:
//!
//! - a tap on a digit: the digit is fed as the `digits` command — the way the device feeds a
//!   tap on a digit (a digit is never a `key` on a digit screen: the tier's
//!   `digit-routed-as-key`);
//! - a tap on a key, a press, a lift: a key of a pad as a `key`. The pointer is the harness's:
//!   a press is remembered with the screen it was read on, and a lift is a tap only of a press
//!   open on the same screen since the last lift or reset (the rule of `2e20165`); a lift
//!   without one reaches the model with nothing;
//! - `feed`: the `digits` command with more than one digit;
//! - `foreign`: a key of no pad (`x`);
//! - `reset`: the device boots again on the same screen; the press open is dropped.
//!
//! The bytes of a case: byte 0 is the boot (the byte is the clock, its value over the count of
//! the modes is the screen); every byte after is an event, its low three bits the kind and its
//! high five an argument: 0 tap a digit (`argument % 10`), 1 tap a key ([`KEYS`] at
//! `argument % 8`), 2 press a key, 3 lift, 4 reset, 5 feed `argument % 4 + 1` digits, 6 a
//! key of no pad, 7 nothing. In `pin_pad` the whole input is also the pad's random bytes.
//! A case may also be text — the seed corpus is — when its first line starts with `mode `:
//! one command a line: `mode <screen>`, `pad <hex byte>...`, `tap <digit>`,
//! `key <LEFT|CLOSE|h|/|Back|1|2|7>`, `press <key>`, `lift`, `feed <digits>`, `foreign`,
//! `reset`; a line that starts with `#` is a comment. A command whose argument is not one — a
//! tap that is not a digit, a feed with another character in it, a key of no list, a screen
//! that is not a mode — makes the text no case (the fuzzer mutates the seed corpus: pins-3
//! turned a comment's tail into a tap of 25 characters).
//!
//! What is asserted after every event, each by the name the tier gives its invariant:
//!
//! - `pin-unmasked`: on a screen the legacy calls `PinScreen`, an area that shows anything is
//!   masked and draws no digit;
//! - `masked-area-leaks-content`: a twin model fed the same events with every digit mirrored
//!   (`9 - d`) stands on the same screen, draws the same areas on a `PinScreen`, and holds an
//!   entry of the same length made of other digits;
//! - `digit-length-jump`: a digit fed on a digit screen moves the areas by one character at
//!   most, and the count of the areas does not change;
//! - `delete-grows`: a key that takes a character back never grows an area;
//! - `reset-kept-state`: after a reset the screen is what the first boot drew, and no press is
//!   open;
//! - `key-taken`: a key drawn on the screen answers `Ok` — on a `PinScreen` a digit key is not
//!   one the model takes as a key, it is fed — and a key of no pad is refused (`Err`);
//! - `tap-without-press`: no key reaches the model without a press of it open on the screen;
//! - `unbounded`: the entry grows by two characters per event at most, the trace by four;
//! - `pad-cells`: the keys drawn on a `PinScreen` are the theme's keys in another order, the
//!   clear key and the blank in their own cells.
//!
//! No panic: a panic in the model is the crash libFuzzer reports.

use std::collections::BTreeMap;

use specte_model::{snapshot_widgets, Action, Clock, Model, ScreenWidgets, Snapshot, Spec};

/// The left arrow of a keypad (LVGL SYMBOL.LEFT).
pub const LEFT: &str = "\u{F053}";
/// The close key of a keypad (LVGL SYMBOL.CLOSE).
pub const CLOSE: &str = "\u{F00D}";
/// The keys an event can tap, press or lift; a text case spells them as here, `LEFT` and
/// `CLOSE` for the two glyphs.
pub const KEYS: [&str; 8] = [LEFT, CLOSE, "h", "/", "Back", "1", "2", "7"];
/// The screens with a digit pad, as the trace of the legacy names their classes.
pub const DIGIT_SCREENS: [&str; 3] = ["PinScreen", "NumericScreen", "DerivationScreen"];
/// The keys that take a character back or start the entry over (`DELETE_KEYS` of the tier).
pub const DELETE_KEYS: [&str; 5] = [LEFT, CLOSE, "Back", "Delete", "<"];
/// The boots of a case of `screen_entry`: the modes of the touch tier that have a digit pad.
pub const MODES: [&str; 3] = ["pin.enter", "numeric.account", "derivation.input"];
/// The boots of a case of `pin_pad`: the two PIN screens.
pub const PIN_SCREENS: [&str; 2] = ["pin.enter", "pin.setup.choose"];

/// A clock that stands still: two boots of one case draw the same pad.
pub struct FixedClock(pub u64);

impl Clock for FixedClock {
    fn now_ns(&mut self) -> u64 {
        self.0
    }
}

/// A source of random bytes for a shuffled pad: the bytes it was made with, in order, and a
/// refusal past their end (the model then falls back to the clock).
pub struct Bytes {
    bytes: Vec<u8>,
    at: usize,
}

impl Bytes {
    fn new(bytes: &[u8]) -> Self {
        Self {
            bytes: bytes.to_vec(),
            at: 0,
        }
    }
}

impl specte_model::RandomBytes for Bytes {
    fn fill(&mut self, out: &mut [u8]) -> bool {
        if self.at + out.len() > self.bytes.len() {
            return false;
        }
        out.copy_from_slice(&self.bytes[self.at..self.at + out.len()]);
        self.at += out.len();
        true
    }
}

/// What happens to a screen.
#[derive(Clone, Debug, PartialEq)]
pub enum Event {
    /// a finger taps a digit: fed as `digits`
    TapDigit(String),
    /// a finger taps a key of a pad: `key`
    TapKey(String),
    /// a finger goes down on a key and stays
    Press(String),
    /// the finger comes up: a tap only of a press open on this screen
    Lift,
    /// the device boots again on the same screen
    Reset,
    /// the device feeds more than one digit
    Feed(String),
    /// a key of no pad is tapped
    Foreign,
    /// nothing
    Nothing,
}

/// A case: the screen it boots on, its clock, the bytes of its pad (none: the clock's order),
/// and its events.
#[derive(Clone, Debug, PartialEq)]
pub struct Case {
    pub mode: &'static str,
    pub clock: u64,
    pub pad: Vec<u8>,
    pub events: Vec<Event>,
}

/// The case of a text (what the seed corpus holds); `None` where the text is not a case.
pub fn parse_text(text: &str) -> Option<Case> {
    let mut mode = MODES[0];
    let mut pad = Vec::new();
    let mut events = Vec::new();
    for line in text.lines().map(str::trim) {
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let (word, rest) = line.split_once(' ').unwrap_or((line, ""));
        let rest = rest.trim();
        let key = || -> Option<String> {
            Some(match rest {
                "LEFT" => LEFT,
                "CLOSE" => CLOSE,
                other if KEYS.contains(&other) => other,
                _ => return None,
            }
            .to_string())
        };
        match word {
            "mode" => {
                mode = *MODES
                    .iter()
                    .chain(PIN_SCREENS.iter())
                    .find(|m| **m == rest)?
            }
            "pad" => {
                for byte in rest.split_whitespace() {
                    pad.push(u8::from_str_radix(byte, 16).ok()?);
                }
            }
            "tap" => {
                if !is_digit(rest) {
                    return None;
                }
                events.push(Event::TapDigit(rest.to_string()));
            }
            "key" => events.push(Event::TapKey(key()?)),
            "press" => events.push(Event::Press(key()?)),
            "lift" => events.push(Event::Lift),
            "feed" => {
                if rest.is_empty() || rest.len() > 16 || !rest.chars().all(|c| c.is_ascii_digit()) {
                    return None;
                }
                events.push(Event::Feed(rest.to_string()));
            }
            "foreign" => events.push(Event::Foreign),
            "reset" => events.push(Event::Reset),
            _ => return None,
        }
    }
    Some(Case {
        mode,
        clock: 1,
        pad,
        events,
    })
}

/// The case of bytes, as the module doc describes them; the bytes of the pad are not set.
pub fn decode(data: &[u8]) -> Case {
    let Some((&boot, rest)) = data.split_first() else {
        return Case {
            mode: MODES[0],
            clock: 0,
            pad: Vec::new(),
            events: Vec::new(),
        };
    };
    let events = rest
        .iter()
        .map(|&b| {
            let (kind, arg) = (b & 0x07, usize::from(b >> 3));
            match kind {
                0 => Event::TapDigit((arg % 10).to_string()),
                1 => Event::TapKey(KEYS[arg % KEYS.len()].to_string()),
                2 => Event::Press(KEYS[arg % KEYS.len()].to_string()),
                3 => Event::Lift,
                4 => Event::Reset,
                5 => {
                    let width = arg % 4 + 1;
                    Event::Feed(format!("{:0width$}", (arg * 7 + 13) % 10usize.pow(width as u32)))
                }
                6 => Event::Foreign,
                _ => Event::Nothing,
            }
        })
        .collect();
    Case {
        mode: MODES[usize::from(boot) % MODES.len()],
        clock: u64::from(boot),
        pad: Vec::new(),
        events,
    }
}

/// An invariant the tier names, broken at a step, with what was seen.
#[derive(Debug, PartialEq)]
pub enum Broke {
    PinUnmasked(String),
    MaskedPad(String),
    DigitLengthJump(String),
    DeleteGrows(String),
    ResetKeptState(String),
    KeyTaken(String),
    TapWithoutPress(String),
    Unbounded(String),
    PadCells(String),
}

/// The model of a boot: the pad rolled from the pad's bytes where there are any (and from the
/// clock past their end), else from the clock.
fn boot(case: &Case) -> Model {
    let spec = Spec::load();
    if case.pad.is_empty() {
        Model::with_clock(spec, case.mode, BTreeMap::new(), Box::new(FixedClock(case.clock)))
    } else {
        let crypto = Box::new(specte_model::VectorCrypto::new(&spec));
        Model::with_random_bytes(
            spec,
            case.mode,
            BTreeMap::new(),
            Box::new(FixedClock(case.clock)),
            crypto,
            Box::new(specte_model::MemoryCard::new()),
            Box::new(Bytes::new(&case.pad)),
        )
    }
}

fn is_digit(k: &str) -> bool {
    !k.is_empty() && k.chars().all(|c| c.is_ascii_digit())
}

/// `k` with every digit mirrored (`9 - d`): another entry of the same length.
fn mirror(k: &str) -> String {
    k.chars()
        .map(|c| if c.is_ascii_digit() { char::from(b'9' - (c as u8 - b'0')) } else { c })
        .collect()
}

fn areas_of(widgets: &ScreenWidgets) -> Vec<(String, bool)> {
    widgets.areas.iter().map(|a| (a.text.clone(), a.masked)).collect()
}

/// The lengths of the areas of a screen, sorted (what the tier compares).
fn lens_of(widgets: &ScreenWidgets) -> Vec<usize> {
    let mut lens: Vec<usize> = widgets.areas.iter().map(|a| a.text.chars().count()).collect();
    lens.sort_unstable();
    lens
}

/// The keys the theme gives the keypad of a template, the blank cell among them.
fn theme_keys(model: &Model, template: &str) -> Vec<String> {
    model.spec.theme["layout"]["keypads"][template]["keys"]
        .as_array()
        .map(|a| a.iter().filter_map(|k| k.as_str().map(str::to_string)).collect())
        .unwrap_or_default()
}

/// Feeds a digit to both models; how many characters it was.
fn feed(model: &mut Model, twin: &mut Model, d: &str) -> (Result<Snapshot, String>, usize) {
    let result = model.act(&Action::Digits(d.to_string()));
    let _ = twin.act(&Action::Digits(mirror(d)));
    (result, d.chars().count())
}

/// The lift of the finger: a tap only of a press open on the screen the model stands on.
fn lift(
    model: &mut Model,
    twin: &mut Model,
    pressed: &mut Option<(String, String)>,
    taps: &mut usize,
) -> Option<(String, Result<Snapshot, String>)> {
    let (key, at) = pressed.take()?;
    if at != model.snapshot().state {
        return None;
    }
    *taps += 1;
    let result = model.act(&Action::Key(key.clone()));
    let _ = twin.act(&Action::Key(key.clone()));
    Some((key, result))
}

/// Runs the case and names the first invariant it breaks, with the step; `Ok` breaks none.
pub fn run(case: &Case) -> Result<(), (usize, Broke)> {
    let first = boot(case);
    let boot_widgets = snapshot_widgets(&first.spec, &first, &first.snapshot());
    let mut model = boot(case);
    let mut twin = boot(case);
    let mut pressed: Option<(String, String)> = None;
    let (mut presses, mut taps) = (0usize, 0usize);
    // what the events may have put into the entry: a key adds two characters at most, a feed
    // what it fed
    let mut budget = 0usize;
    for (n, event) in case.events.iter().enumerate() {
        let before = model.snapshot();
        let before_widgets = snapshot_widgets(&model.spec, &model, &before);
        let mut fed = 0usize;
        let mut key_result: Option<(String, bool)> = None;
        match event {
            Event::TapDigit(d) | Event::Feed(d) => {
                let (result, count) = feed(&mut model, &mut twin, d);
                fed = count;
                if result.is_err() {
                    return Err((n, Broke::KeyTaken("the digits command was refused".into())));
                }
            }
            Event::TapKey(k) => {
                presses += 1;
                pressed = Some((k.clone(), before.state.clone()));
                if let Some((key, result)) = lift(&mut model, &mut twin, &mut pressed, &mut taps) {
                    key_result = Some((key, result.is_ok()));
                }
            }
            Event::Press(k) => {
                presses += 1;
                pressed = Some((k.clone(), before.state.clone()));
            }
            Event::Lift => {
                if let Some((key, result)) = lift(&mut model, &mut twin, &mut pressed, &mut taps) {
                    key_result = Some((key, result.is_ok()));
                }
            }
            Event::Foreign => {
                presses += 1;
                pressed = Some(("x".to_string(), before.state.clone()));
                let (key, result) = lift(&mut model, &mut twin, &mut pressed, &mut taps)
                    .expect("the press was just made");
                key_result = Some((key, result.is_ok()));
            }
            Event::Reset => {
                model = boot(case);
                twin = boot(case);
                pressed = None;
            }
            Event::Nothing => {}
        }
        budget += fed.max(2);
        let snap = model.snapshot();
        let widgets = snapshot_widgets(&model.spec, &model, &snap);
        let typed = model.typed();
        // a PIN screen never shows its entry
        if snap.legacy_class == "PinScreen" {
            if widgets.areas.iter().any(|a| !a.text.is_empty() && !a.masked) {
                return Err((n, Broke::PinUnmasked("an area shows its entry unmasked".into())));
            }
            if widgets.areas.iter().any(|a| a.text.chars().any(|c| c.is_ascii_digit())) {
                return Err((n, Broke::PinUnmasked("a digit is drawn".into())));
            }
            if widgets.areas.iter().any(|a| a.text.chars().count() != typed.chars().count()) {
                return Err((n, Broke::PinUnmasked("not one mask character per character typed".into())));
            }
        }
        // the masked pad pairs: the area depends on how many were typed, not on which
        let twin_snap = twin.snapshot();
        if twin_snap.state != snap.state || twin_snap.legacy_class != snap.legacy_class {
            return Err((n, Broke::MaskedPad("the twin stands on another screen".into())));
        }
        if snap.legacy_class == "PinScreen" {
            let twin_widgets = snapshot_widgets(&twin.spec, &twin, &twin_snap);
            if areas_of(&twin_widgets) != areas_of(&widgets) {
                return Err((n, Broke::MaskedPad("two entries of one length are drawn differently".into())));
            }
            let twin_typed = twin.typed();
            if twin_typed.chars().count() != typed.chars().count()
                || (!typed.is_empty() && twin_typed == typed)
            {
                return Err((n, Broke::MaskedPad("the twin does not hold other digits".into())));
            }
        }
        // a digit moves the areas by one character at most
        if fed > 0 && DIGIT_SCREENS.contains(&before.legacy_class.as_str()) {
            let (before_lens, after_lens) = (lens_of(&before_widgets), lens_of(&widgets));
            if before_lens.len() != after_lens.len()
                || before_lens.iter().zip(&after_lens).any(|(b, a)| a.abs_diff(*b) > fed)
            {
                return Err((n, Broke::DigitLengthJump(format!("{before_lens:?} to {after_lens:?}"))));
            }
        }
        if let Some((k, ok)) = &key_result {
            // a delete takes a character back or does nothing: it never adds one
            if DELETE_KEYS.contains(&k.as_str()) {
                let (before_lens, after_lens) = (lens_of(&before_widgets), lens_of(&widgets));
                if before_lens.len() == after_lens.len()
                    && before_lens.iter().zip(&after_lens).any(|(b, a)| b < a)
                {
                    return Err((n, Broke::DeleteGrows(format!("{k:?}: {before_lens:?} to {after_lens:?}"))));
                }
            }
            // a key of the screen is taken, a key of no pad is refused; a digit is a key only
            // where the model takes digit keys (the PIN is fed)
            let on_pad = before_widgets.keys.iter().any(|x| x.key == *k);
            let expect_ok = if is_digit(k) {
                before.legacy_class == "NumericScreen" || before.legacy_class == "DerivationScreen"
            } else {
                on_pad
            };
            if *ok != expect_ok {
                return Err((n, Broke::KeyTaken(format!("{k:?} on {} answered {}", before.legacy_class, if *ok { "Ok" } else { "Err" }))));
            }
        }
        // a reset leaves the screen as it booted, and no press open
        if *event == Event::Reset {
            if widgets != boot_widgets || snap.state != case.mode {
                return Err((n, Broke::ResetKeptState(snap.state.clone())));
            }
        }
        if taps > presses {
            return Err((n, Broke::TapWithoutPress("more taps than presses".into())));
        }
        // the keys of a PIN pad are the theme's keys in another order, the clear key and the
        // blank in their cells
        let theme = theme_keys(&model, &widgets.template);
        if snap.legacy_class == "PinScreen" && theme.len() == widgets.keys.len() && !theme.is_empty() {
            for (i, (vm, key)) in widgets.keys.iter().zip(&theme).enumerate() {
                if is_digit(key) != is_digit(&vm.key) || (!is_digit(key) && vm.key != *key) {
                    return Err((n, Broke::PadCells(format!("cell {i}: the theme draws {key:?}, the screen {:?}", vm.key))));
                }
            }
            let (mut drawn, mut keys) = (widgets.keys.iter().map(|k| k.key.clone()).collect::<Vec<_>>(), theme.clone());
            drawn.sort();
            keys.sort();
            if drawn != keys {
                return Err((n, Broke::PadCells("the keys are not the theme's".into())));
            }
        }
        // bounded state
        if typed.chars().count() > budget || model.trace.len() > 4 * (n + 1) + 4 {
            return Err((n, Broke::Unbounded(format!("entry {} characters, trace {}", typed.chars().count(), model.trace.len()))));
        }
    }
    Ok(())
}
