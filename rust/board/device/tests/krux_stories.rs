//! The stories of the Krux frontend, replayed on the real session and recorded as the
//! reference executor records the actual upstream (`tools/krux/ref.py`): one step per input
//! of a story, with the calls the frontend's display makes at that input
//! (`specte_krux::layout::draws`), the screen the console hears of, and the state it is in.
//! The comparison with the upstream is made by `tools/krux/compare.py`; this is the Rust
//! half of it, and the check that every input of every story is taken, and that the
//! passphrase typed on the keypad reaches no recording.
//!
//! The stories are `spec/krux/stories/*.json`: the buttons a person presses on the upstream
//! Krux (BUTTON_A, BUTTON_B, BUTTON_C, LONG_A...), a tap, or a frame of the camera. They are
//! not the stories of the Specter frontend (`spec/stories/`, which the compiler of the spec
//! reads) nor those of the SeedSigner frontend.
//!
//! With `SPECTE_KRUX_OUT=<dir>` the recording of each story is written there as
//! `<name>.json`, for the comparison.

#![cfg(feature = "krux")]

use std::string::String;
use std::vec::Vec;

use specte_crypto::{Network, RealCrypto};
use specte_device::Session;
use core::sync::atomic::{AtomicU64, Ordering};
use specte_model::Clock;
use specte_model::input::Key;
use specte_krux::theme;

struct Stepping;
impl Clock for Stepping {
    fn now_ns(&mut self) -> u64 {
        static STEP: AtomicU64 = AtomicU64::new(0);
        STEP.fetch_add(3_000_000_000, Ordering::Relaxed) + 3_000_000_000
    }
}

/// The device's key for a button of the upstream, as its sequences name them.
fn key_of(name: &str) -> Option<Key> {
    Key::from_name(match name {
        "BUTTON_A" => "PRESS",
        "BUTTON_B" => "KEY1",
        "BUTTON_C" => "KEY2",
        "LONG_A" => "PRESS_LONG",
        "LONG_B" => "KEY1_LONG",
        "LONG_C" => "KEY2_LONG",
        other => other,
    })
}

fn session(acknowledged: bool) -> Session {
    let ui = specte_krux::Ui::new(Box::new(RealCrypto::new(Network::Main)), Box::new(Stepping), "main", theme::WIDTH, theme::HEIGHT);
    Session::with_krux(if acknowledged { ui.acknowledged() } else { ui })
}

fn stories() -> Vec<serde_json::Value> {
    let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../spec/krux/stories");
    let mut all = Vec::new();
    let mut files: Vec<_> = std::fs::read_dir(&dir)
        .unwrap_or_else(|e| panic!("{}: {e}", dir.display()))
        .filter_map(|e| e.ok())
        .map(|e| e.path())
        .filter(|p| p.extension().is_some_and(|x| x == "json"))
        .collect();
    files.sort();
    for path in files {
        let text = std::fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
        let v: serde_json::Value = serde_json::from_str(&text).expect("the stories");
        all.extend(v["stories"].as_array().expect("stories").iter().cloned());
    }
    all
}

/// One step of a story on the session: a button, a tap, or a frame; the lines the console
/// said, and whether the device took it.
fn step(session: &mut Session, step: &serde_json::Value) -> (Vec<String>, bool) {
    let mut out = Vec::new();
    if let Some(tap) = step.get("tap").and_then(|t| t.as_array()) {
        let x = tap[0].as_i64().unwrap_or(0);
        let y = tap[1].as_i64().unwrap_or(0);
        session.tap(x, y, &mut out);
        let taken = out.iter().any(|l| l.contains("\"event\":\"screen\""));
        (out, taken)
    } else if let Some(frame) = step.get("qr").and_then(|q| q.as_str()) {
        let line = serde_json::json!({"cmd": "qr", "frame": frame}).to_string();
        let flow = session.command(line.as_bytes(), &mut out, &mut ());
        let _ = flow;
        let taken = out.iter().any(|l| l.contains("\"part\"") || l.contains("\"complete\"") || l.contains("\"ok\":true"));
        (out, taken)
    } else {
        let key = step["k"].as_str().expect("a button");
        let Some(key) = key_of(key) else { panic!("`{key}` is no button of the device") };
        let line = serde_json::json!({"cmd": "button", "value": key.name()}).to_string();
        let flow = session.command(line.as_bytes(), &mut out, &mut ());
        let _ = flow;
        let taken = out.iter().any(|l| l.contains("\"ok\":true"));
        (out, taken)
    }
}

/// The screen the console heard of last in `lines`, as the seedsigner stories read it;
/// nothing where the device took no step (the comparison reads the draws).
fn screen_of(lines: &[String]) -> serde_json::Value {
    match lines.iter().rev().find(|l| l.contains("\"event\":\"screen\"")) {
        Some(event) => serde_json::from_str(event).expect("json"),
        None => serde_json::json!({}),
    }
}

fn record(session: &Session, input: &serde_json::Value, lines: &[String]) -> serde_json::Value {
    // as the reference records (`tools/krux/ref.py`, `Record`): the calls the display made
    // for the screen the last input left up — here the whole of what the screen draws, as
    // the panel is redrawn from its state at every input, never a running list
    let v = screen_of(lines);
    serde_json::json!({
        "input": input,
        "draws": session.krux_draws().unwrap_or_default(),
        "snapshot": {
            "screen": v["screen"],
            "state": session.krux_state(),
            "title": v["title"],
            "message": v["message"],
            "buttons": v["buttons"],
            "keys": v["keys"],
            "note": v["note"],
        },
    })
}

#[test]
fn the_stories_of_the_krux_frontend() {
    let out_dir = std::env::var("SPECTE_KRUX_OUT").ok();
    if let Some(dir) = &out_dir {
        std::fs::create_dir_all(dir).expect("the directory of the recordings");
    }
    let mut taken = 0;
    let mut untaken: Vec<String> = Vec::new();
    for story in stories() {
        let name = story["name"].as_str().expect("a story has a name");
        let acknowledged = story["acknowledged"].as_bool().unwrap_or(true);
        let mut session = session(acknowledged);
        let _ = session.opening();
        let mut record_of = Vec::new();
        for (at, step_value) in story["steps"].as_array().expect("steps").iter().enumerate() {
            let (lines, was_taken) = step(&mut session, step_value);
            if was_taken {
                taken += 1;
            } else {
                // the story goes on: a step the device did not take is reported at the end,
                // with what it drew, so that the comparison sees every step of every story
                untaken.push(format!("{name} {}: `{step_value}` was not taken: {lines:?}", at + 1));
            }
            let entry = record(&session, step_value, &lines);
            // the passphrase typed on the keypad is in no recording: the keypad counts
            // its letters, and the review of a passphrase is a screen the user reads
            let text = entry.to_string();
            assert!(!text.contains("hunter2"), "{name}: a passphrase reached the recording");
            record_of.push(entry);
        }
        if let Some(dir) = &out_dir {
            let path = std::path::Path::new(dir).join(format!("{name}.json"));
            std::fs::write(&path, serde_json::to_string_pretty(&serde_json::json!({"story": name, "steps": record_of})).unwrap()).unwrap();
        }
    }
    assert!(taken > 0, "no step was taken: no story?");
    assert!(untaken.is_empty(), "{} steps were not taken:\n{}", untaken.len(), untaken.join("\n"));
}
