//! The stories of the Krux frontend, replayed on the real session and recorded as the
//! reference executor records the actual upstream (`tools/krux/ref.py`): one step per input
//! of a story, with the calls the frontend's display makes at that input
//! (`specte_krux::layout::draws`), the screen the console hears of, and the state it is in.
//! The comparison with the upstream is made by `tools/krux/compare.py`; this is the Rust
//! half of it, and the check that every input of every story is taken, and that the
//! passphrase typed on the keypad reaches no recording.
//!
//! The stories are `spec/krux/stories/*.json`: the buttons a person presses on the upstream
//! Krux (BUTTON_A, BUTTON_B, BUTTON_C, LONG_A...), a tap, or a frame of the camera. Their
//! steps are written in the notation of `tools/krux/steps.py` (`A`, `B`, `C` a press, `LA`
//! a press held, `A4` a run counted, `{A4 C}11` a run of steps repeated, `T<n>` a touch on
//! a cell, `Q(payload)` a frame), which this runner and the reference executor expand alike
//! ([`expand`]). They are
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

/// The name of a button and the count written after it, of a word that is a whole step
/// (`(L?[ABC]|T)(\d*)`, the `TOKEN` of `tools/krux/steps.py`); anything else is no step.
fn token(word: &str) -> (&str, &str) {
    let b = word.as_bytes();
    let name_len = if b.len() > 1 && b[0] == b'L' && (b'A'..=b'C').contains(&b[1]) {
        2
    } else if !b.is_empty() && ((b'A'..=b'C').contains(&b[0]) || b[0] == b'T') {
        1
    } else {
        panic!("`{word}` is no step of a story")
    };
    let (name, digits) = word.split_at(name_len);
    assert!(digits.bytes().all(|d| d.is_ascii_digit()), "`{word}` is no step of a story");
    (name, digits)
}

/// The steps of a story from the notation of its file, as the device takes them and as the
/// reference records them: the Rust half of `expand` in `tools/krux/steps.py`, followed
/// statement for statement (the vectors of its test are that function's answers).
fn expand(text: &str) -> Vec<serde_json::Value> {
    let mut out = Vec::new();
    let mut rest = text;
    while !rest.is_empty() {
        if let Some(after) = rest.strip_prefix(' ') {
            rest = after;
        } else if let Some(after) = rest.strip_prefix("Q(") {
            let end = after.find(')').unwrap_or_else(|| panic!("`{rest}` is no step of a story"));
            out.push(serde_json::json!({ "qr": &after[..end] }));
            rest = &after[end + 1..];
        } else if let Some(after) = rest.strip_prefix('{') {
            let end = after.find('}').unwrap_or_else(|| panic!("`{rest}` is no step of a story"));
            let digits = after[end + 1..].chars().take_while(char::is_ascii_digit).count();
            let times: usize = after[end + 1..end + 1 + digits]
                .parse()
                .unwrap_or_else(|_| panic!("`{rest}` is no step of a story"));
            assert!((1..=100).contains(&times), "`{}` repeats a run too many times", &rest[..end + 2 + digits]);
            let run = expand(&after[..end]);
            for _ in 0..times {
                out.extend(run.iter().cloned());
            }
            rest = &after[end + 1 + digits..];
        } else {
            let end = rest.find(' ').unwrap_or(rest.len());
            let (name, digits) = token(&rest[..end]);
            let count: usize = if digits.is_empty() { 1 } else { digits.parse().unwrap() };
            if name == "T" {
                out.push(serde_json::json!({ "tap": count }));
            } else {
                assert!((1..=100).contains(&count), "`{}` repeats a button too many times", &rest[..end]);
                let key = if name.starts_with('L') { format!("LONG_{}", &name[1..]) } else { format!("BUTTON_{name}") };
                out.extend((0..count).map(|_| serde_json::json!({ "k": key })));
            }
            rest = &rest[end..];
        }
    }
    out
}

/// One step of a story on the session: a button, a tap, or a frame; the lines the console
/// said, and whether the device took it.
fn step(session: &mut Session, step: &serde_json::Value) -> (Vec<String>, bool) {
    let mut out = Vec::new();
    if let Some(row) = step.get("tap").and_then(|t| t.as_u64()) {
        // A tap on the `row`-th thing the panel lists: the middle of its widget. The
        // reference gives the upstream's touch the index of a cell of the panel (`touch.py`,
        // a row of its regions times a column): on the editor the cells are two words a row,
        // then Esc (24) and Go (25) whatever the length of the mnemonic (`MnemonicEditor.edit`),
        // so a twelve-word editor's fourteen things are addressed as cells 0, 2, .., 22 and
        // 24, 25; on a menu or a prompt the index is the row. A screen that is not built
        // lists nothing: the tap is a step the device did not take, reported with the others.
        let widgets = session.krux_widgets().expect("the Krux frontend");
        let row = if widgets.buttons.len() == 14 { match row { 24 => 12, 25 => 13, other => other / 2 } } else { row } as usize;
        let Some(button) = widgets.buttons.get(row) else { return (Vec::new(), false) };
        let (x, y) = (button.x + button.w / 2, button.y + button.h / 2);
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
        let steps = expand(story["steps"].as_str().expect("the steps of a story, in the notation of tools/krux/steps.py"));
        for (at, step_value) in steps.iter().enumerate() {
            let (lines, was_taken) = step(&mut session, step_value);
            if was_taken {
                taken += 1;
            } else {
                // the story goes on: a step the device did not take is reported at the end,
                // with what it drew, so that the comparison sees every step of every story
                untaken.push(format!("{name} {}: `{step_value}` was not taken: {} {lines:?}", at + 1, session.krux_state().unwrap_or("?")));
            }
            let entry = record(&session, step_value, &lines);
            if std::env::var_os("SPECTE_KRUX_TRACE").is_some() {
                // the story as the device takes it, step by step (for exploring a journey)
                eprintln!("{name} {}: {:?} -> {} {}", at + 1, step_value, entry["snapshot"]["screen"].as_str().unwrap_or("?"), entry["snapshot"]["note"].as_str().unwrap_or("?"));
            }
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

fn notation(text: &str) -> String {
    serde_json::to_string(&expand(text)).expect("the steps as json")
}

#[test]
fn the_notation_of_the_steps_expands_as_the_python_does() {
    // the answers of `expand` in `tools/krux/steps.py` on the same text (2027-01-02, python3)
    let keys = |key: &str, n: usize| vec![format!("{{\"k\":\"{key}\"}}"); n].join(",");
    assert_eq!(notation("A B5"), format!("[{},{}]", keys("BUTTON_A", 1), keys("BUTTON_B", 5)));
    assert_eq!(notation("A2 B2 A"), format!("[{},{},{}]", keys("BUTTON_A", 2), keys("BUTTON_B", 2), keys("BUTTON_A", 1)));
    let word = format!("{},{}", keys("BUTTON_A", 4), keys("BUTTON_C", 1));
    assert_eq!(notation("{A4 C}11"), format!("[{}]", vec![word; 11].join(",")));
    assert_eq!(
        notation("LA LC2 T3 T24 T Q(ab cd) C4"),
        format!(
            "[{},{},{{\"tap\":3}},{{\"tap\":24}},{{\"tap\":1}},{{\"qr\":\"ab cd\"}},{}]",
            keys("LONG_A", 1),
            keys("LONG_C", 2),
            keys("BUTTON_C", 4)
        )
    );
    let half = format!("{},{}", keys("LONG_A", 1), keys("BUTTON_B", 2));
    assert_eq!(notation("{LA B2}3 A100 T0"), format!("[{},{},{{\"tap\":0}}]", vec![half; 3].join(","), keys("BUTTON_A", 100)));
    assert_eq!(notation("Q(army wolf)"), "[{\"qr\":\"army wolf\"}]");
    assert_eq!(notation("T A"), format!("[{{\"tap\":1}},{}]", keys("BUTTON_A", 1)));
    assert_eq!(notation(""), "[]");
}

#[test]
#[should_panic(expected = "is no step of a story")]
fn what_is_no_step_is_refused() {
    for text in ["X", "LA L", "D"] {
        expand(text);
    }
}

#[test]
#[should_panic(expected = "repeats a button too many times")]
fn a_button_repeated_too_much_is_refused() {
    for text in ["A0", "A101"] {
        expand(text);
    }
}

#[test]
#[should_panic(expected = "repeats a run too many times")]
fn a_run_repeated_too_much_is_refused() {
    for text in ["{A4 C}0", "{A4 C}101"] {
        expand(text);
    }
}
