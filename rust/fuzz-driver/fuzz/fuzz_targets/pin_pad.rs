//! `pin_pad`: the PIN screens (`pin.enter`, `pin.setup.choose`) with the order of the pad
//! rolled from the bytes of the input — the `RandomBytes` seam of the model — under any
//! sequence of taps, presses, lifts, feeds and resets, against the invariants of the touch tier
//! (`specte_fuzz`): the entry never shows, two entries of one length draw the same whatever
//! their digits, the clear key and the blank keep their cells and the keys are the theme's.
#![no_main]

use libfuzzer_sys::fuzz_target;
use specte_fuzz::{decode, parse_text, run, PIN_SCREENS};

fuzz_target!(|data: &[u8]| {
    let mut case = match std::str::from_utf8(data).ok().and_then(parse_text) {
        Some(case) => case,
        None => decode(data),
    };
    if case.pad.is_empty() {
        // a binary case: the input is the pad's bytes too, and the boot is one of the PIN screens
        case.mode = PIN_SCREENS[data.first().map_or(0, |b| usize::from(*b)) % PIN_SCREENS.len()];
        case.pad = data.to_vec();
    }
    if let Err((step, broke)) = run(&case) {
        panic!("the port broke {broke:?} at step {step} of {case:?}");
    }
});
