//! Random walks of a deterministic generator over the real session of the Krux frontend:
//! buttons, taps anywhere on the panel and lines of the console (a mnemonic of random words,
//! valid or not, and lines the frontend must refuse), thousands of events on each of many
//! walks. What they hold: the frontend never panics, a screen is always up, every line of
//! the console is an answer (JSON with `ok`, or an event), an invalid mnemonic is refused and
//! a valid one is taken (D21, #501), and the passphrase of the tests never reaches a line.
//!
//! The walks are the same generator as the stories' (`tools/krux/gen_stories.py`, an LCG):
//! this is the fuzz of the state machine on the host, in a second; the differential walks of
//! `spec/krux/stories/p2_walks*.json` are the comparison with the upstream.

#![cfg(feature = "krux")]

use core::sync::atomic::{AtomicU64, Ordering};

use specte_crypto::{Network, RealCrypto};
use specte_device::Session;
use specte_model::Clock;
use specte_krux::theme;

struct Stepping;
impl Clock for Stepping {
    fn now_ns(&mut self) -> u64 {
        static STEP: AtomicU64 = AtomicU64::new(0);
        STEP.fetch_add(3_000_000_000, Ordering::Relaxed) + 3_000_000_000
    }
}

/// The LCG of the stories: the next word of the generator.
fn next(state: &mut u64) -> u64 {
    *state = state.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
    *state
}

const KEYS: [&str; 6] = ["PRESS", "KEY1", "KEY2", "PRESS_LONG", "KEY1_LONG", "KEY2_LONG"];
/// Words of the list of BIP-39, for the mnemonic of the console: twelve of these rarely
/// verify, and the test mnemonic (`abandon` ×11, `about`) verifies.
const WORDS: [&str; 20] = [
    "abandon", "about", "zoo", "ability", "able", "absurd", "art", "actor", "adapt", "address",
    "afford", "agent", "air", "airport", "alarm", "album", "alcohol", "alert", "alien", "all",
];
/// Lines the frontend refuses, never answers: a PIN, and requests of a host.
const REFUSED: [&str; 4] = [
    r#"{"cmd":"pin","value":"1234"}"#,
    r#"{"cmd":"xpub","path":"m/84h/0h/0h"}"#,
    r#"{"cmd":"sign","psbt":"cHNidP8"}"#,
    r#"{"cmd":"set_mnemonic","value":"abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"}"#,
];
/// A mnemonic that never verifies: the test mnemonic's last word changed.
const INVALID: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon zoo";

fn session(acknowledged: bool, network: Network) -> Session {
    let ui = specte_krux::Ui::new(Box::new(RealCrypto::new(network)), Box::new(Stepping), if network == Network::Main { "main" } else { "test" }, theme::WIDTH, theme::HEIGHT);
    Session::with_krux(if acknowledged { ui.acknowledged() } else { ui })
}

/// Every line the console said is an event of JSON (`event`, and `ok` where it acknowledges
/// a command), and none carries the passphrase of the tests.
fn events(lines: &[String], at: &str) {
    for line in lines {
        let value: serde_json::Value = serde_json::from_str(line).unwrap_or_else(|e| panic!("{at}: `{line}` is not JSON: {e}"));
        assert!(value.get("event").is_some(), "{at}: `{line}` is no event of the console");
        assert!(!line.contains("hunter2"), "{at}: a passphrase reached the console");
    }
}

/// The acknowledgment of a command: Some(true) where it was taken, Some(false) where it was
/// refused, None where none came.
fn acknowledged(lines: &[String]) -> Option<bool> {
    lines.iter().rev().find(|l| l.contains(r#""event":"ack""#)).map(|l| l.contains(r#""ok":true"#))
}

#[test]
fn fifty_walks_of_six_hundred_events_never_panic_and_keep_a_screen_up() {
    let mut state = 0x52414E44_u64;
    let mut taken = 0;
    let mut refused = 0;
    for walk in 0..50 {
        let network = if walk % 2 == 0 { Network::Main } else { Network::Test };
        let mut session = session(walk % 3 == 0, network);
        let _ = session.opening();
        for _ in 0..600 {
            let mut lines: Vec<String> = Vec::new();
            let roll = next(&mut state) % 40;
            if roll < 32 {
                let key = KEYS[(next(&mut state) % 6) as usize];
                session.command(format!(r#"{{"cmd":"button","value":"{key}"}}"#).as_bytes(), &mut lines, &mut ());
                assert_eq!(acknowledged(&lines), Some(true), "walk {walk}: {key} was not taken: {lines:?}");
                taken += 1;
            } else if roll < 37 {
                let x = (next(&mut state) % theme::WIDTH as u64) as i64;
                let y = (next(&mut state) % theme::HEIGHT as u64) as i64;
                session.tap(x, y, &mut lines);
            } else if roll < 39 {
                let words: Vec<String> = (0..12).map(|_| WORDS[(next(&mut state) % 20) as usize].to_string()).collect();
                let words = words.join(" ");
                session.command(format!(r#"{{"cmd":"mnemonic","value":"{words}"}}"#).as_bytes(), &mut lines, &mut ());
                match acknowledged(&lines) {
                    // an invalid mnemonic (D21), or a valid one under a policy the walk set
                    // that is not built (multisig, miniscript)
                    Some(false) => refused += 1,
                    Some(true) => assert_eq!(session.krux_state(), Some("menu.home"), "walk {walk}: a taken mnemonic did not bring the Home menu: {lines:?}"),
                    None => panic!("walk {walk}: the mnemonic was not acknowledged: {lines:?}"),
                }
            } else {
                let line = REFUSED[(next(&mut state) as usize) % REFUSED.len()];
                session.command(line.as_bytes(), &mut lines, &mut ());
                assert_eq!(acknowledged(&lines), Some(false), "walk {walk}: `{line}` was not refused: {lines:?}");
            }
            events(&lines, &format!("walk {walk}"));
            assert!(session.krux_state().is_some(), "walk {walk}: no screen is up");
        }
    }
    assert!(taken > 0 && refused > 0, "no key was taken or no invalid mnemonic was refused: {taken} keys, {refused} refused");
}

#[test]
fn a_valid_mnemonic_is_taken_and_an_invalid_one_is_refused_whatever_the_walk_did_before() {
    let mut state = 0x44495633_u64;
    let valid = format!("{} about", vec!["abandon"; 11].join(" "));
    let mut taken = 0;
    let mut refused = 0;
    for walk in 0..20 {
        let mut session = session(true, Network::Main);
        let _ = session.opening();
        for _ in 0..100 {
            let mut lines: Vec<String> = Vec::new();
            if next(&mut state) % 4 == 0 {
                let x = (next(&mut state) % theme::WIDTH as u64) as i64;
                let y = (next(&mut state) % theme::HEIGHT as u64) as i64;
                session.tap(x, y, &mut lines);
            } else {
                let key = KEYS[(next(&mut state) % 6) as usize];
                session.command(format!(r#"{{"cmd":"button","value":"{key}"}}"#).as_bytes(), &mut lines, &mut ());
            }
            events(&lines, &format!("walk {walk}"));
        }
        let mut lines: Vec<String> = Vec::new();
        session.command(format!(r#"{{"cmd":"mnemonic","value":"{INVALID}"}}"#).as_bytes(), &mut lines, &mut ());
        assert_eq!(acknowledged(&lines), Some(false), "walk {walk}: an invalid mnemonic was not refused: {lines:?}");
        let mut lines: Vec<String> = Vec::new();
        session.command(format!(r#"{{"cmd":"mnemonic","value":"{valid}"}}"#).as_bytes(), &mut lines, &mut ());
        events(&lines, &format!("walk {walk}"));
        // the mnemonic is taken and the Home menu is up, unless the walk set a policy that
        // is not built (multisig, miniscript), and then the console says so
        if acknowledged(&lines) == Some(true) {
            assert_eq!(session.krux_state(), Some("menu.home"));
            taken += 1;
        } else {
            assert!(lines.iter().any(|l| l.contains("not built in this frontend")), "walk {walk}: the test mnemonic was refused for another reason: {lines:?}");
            refused += 1;
        }
    }
    assert!(taken > 0, "the test mnemonic was taken in no walk (refused in {refused}): the policy was changed in all");
}
