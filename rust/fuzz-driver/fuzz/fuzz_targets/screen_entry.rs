//! `screen_entry`: the entry of a digit screen (the PIN, the account number, the derivation)
//! under any sequence of taps, presses, lifts, feeds and resets, against the invariants of the
//! touch tier (`specte_fuzz`: the format of a case and what is asserted). The pad's order is
//! the clock's here; `pin_pad` rolls it from the bytes of the input.
#![no_main]

use libfuzzer_sys::fuzz_target;
use specte_fuzz::{decode, parse_text, run};

fuzz_target!(|data: &[u8]| {
    let case = match std::str::from_utf8(data).ok().and_then(parse_text) {
        Some(case) => case,
        None => decode(data),
    };
    if let Err((step, broke)) = run(&case) {
        panic!("the port broke {broke:?} at step {step} of {case:?}");
    }
});
