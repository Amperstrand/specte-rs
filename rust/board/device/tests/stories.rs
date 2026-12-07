//! Every story of the spec, replayed through the session the way the harness drives a device:
//! one JSON line per step, every answer checked as it is on the wire, and every screen shown
//! on the way drawn.
//!
//! The model replays the same stories through its own actions
//! (`rust/model/tests/stories.rs`); this goes one level up, to the line and the pixels. A step
//! that asks the host something is the USB side of the device, which the console line does not
//! carry: a story with such a step runs up to it.

use std::collections::BTreeMap;

use embedded_graphics::pixelcolor::{Rgb565, RgbColor};
use embedded_graphics::prelude::Size;
use serde_json::{json, Value as J};
use specte_device::{Flow, Session};
use specte_model::{alias, normalize_label, Clock, Model, Spec, Var};
use specte_render::{draw, Canvas};

/// A clock that never stands still, so shuffled keypads are shuffled.
struct Ticking(u64);

impl Clock for Ticking {
    fn now_ns(&mut self) -> u64 {
        self.0 += 1;
        self.0
    }
}

fn vars_from(json: &J) -> BTreeMap<String, Var> {
    let mut out = BTreeMap::new();
    if let J::Object(m) = json {
        for (k, v) in m {
            out.insert(k.clone(), Var::from_json(v));
        }
    }
    out
}

/// The line the harness sends for one step of a story that acts.
fn line_for(step: &J) -> String {
    let text = |key: &str| step[key].as_str().unwrap_or("").to_string();
    let line = match step["action"].as_str().expect("a step that acts") {
        "pin" => json!({"cmd": "pin", "value": text("value")}),
        "click" => json!({"cmd": "click", "text": text("label")}),
        "text" => json!({"cmd": "type", "value": text("value")}),
        "mnemonic" => json!({"cmd": "mnemonic", "value": text("value")}),
        "digits" => json!({"cmd": "digits", "value": text("value")}),
        // as the model's replay takes a key step: the first character of the value
        "key" => {
            json!({"cmd": "key", "value": text("value").chars().next().map(|c| c.to_string()).unwrap_or_default()})
        }
        other => panic!("unknown action {other:?}"),
    };
    line.to_string()
}

/// One expectation of a story step, read off the screen event as the harness reads it.
fn check(story: &str, i: usize, event: &J, expect: &J, spec: &Spec, failures: &mut Vec<String>) {
    let text = |key: &str| expect[key].as_str();
    let s = |key: &str| event[key].as_str().unwrap_or("");
    let labels: Vec<&str> = event["labels"]
        .as_array()
        .map(|a| a.iter().filter_map(|l| l.as_str()).collect::<Vec<&str>>())
        .unwrap_or_default();
    if let Some(want) = text("screen") {
        if s("template") != want {
            failures.push(format!(
                "{story} step {i}: screen: expected {want:?}, the wire says {:?} ({:?})",
                s("template"),
                s("screen")
            ));
        }
    }
    if let Some(want) = text("title") {
        if s("title") != want {
            failures.push(format!(
                "{story} step {i}: title: expected {want:?}, the wire says {:?}",
                s("title")
            ));
        }
    }
    if let Some(want) = text("title_contains") {
        if !s("title").contains(want) {
            failures.push(format!(
                "{story} step {i}: title should contain {want:?}, the wire says {:?}",
                s("title")
            ));
        }
    }
    if let Some(want) = text("title_prefix") {
        if !s("title").trim_start().starts_with(want) {
            failures.push(format!(
                "{story} step {i}: title should start with {want:?}, the wire says {:?}",
                s("title")
            ));
        }
    }
    if let Some(want) = text("note") {
        if s("note") != want && !labels.contains(&want) {
            failures.push(format!(
                "{story} step {i}: note: expected {want:?}, the wire says {:?}",
                s("note")
            ));
        }
    }
    if let Some(want) = text("message") {
        let on_screen = s("title") == want
            || s("note") == want
            || s("message") == want
            || labels.contains(&want);
        if !on_screen {
            failures.push(format!(
                "{story} step {i}: message {want:?} not on the wire; message {:?}",
                s("message")
            ));
        }
    }
    if let Some(buttons) = expect["buttons"].as_array() {
        let have: Vec<String> = event["buttons"]
            .as_array()
            .map(|b| b.as_slice())
            .unwrap_or(&[])
            .iter()
            .map(|b| normalize_label(&alias(b["text"].as_str().unwrap_or(""), spec)))
            .collect();
        for b in buttons {
            let want = normalize_label(&alias(b.as_str().unwrap_or(""), spec));
            if !have.contains(&want) {
                failures.push(format!(
                    "{story} step {i}: button {b:?} missing; the wire says {have:?}"
                ));
            }
        }
    }
    // `response` and its kin are about what the host answered: not on this line.
}

#[test]
fn stories_replay_through_the_session_line_by_line() {
    let spec = Spec::load();
    let (width, height) = (
        spec.theme["display"]["width"].as_u64().unwrap_or(480) as u32,
        spec.theme["display"]["height"].as_u64().unwrap_or(800) as u32,
    );
    let mut pixels = vec![Rgb565::BLACK; (width * height) as usize];
    let mut canvas = Canvas::new(&mut pixels, Size::new(width, height)).expect("the panel's size");

    let mut failures: Vec<String> = Vec::new();
    let (mut whole, mut partial, mut steps, mut screens) = (0, 0, 0, 0);
    for story in &spec.stories {
        let mut vars = vars_from(&story.setup["vars"]);
        vars.insert(
            "network".into(),
            Var::Str(
                story.setup["vars"]["network"]
                    .as_str()
                    .unwrap_or("main")
                    .to_string(),
            ),
        );
        let start = story.setup["state"].as_str().unwrap_or("boot");
        let mut session = Session::new(Model::with_clock(
            Spec::load(),
            start,
            vars,
            Box::new(Ticking(0)),
        ));
        let mut board = ();
        let opening: J = serde_json::from_str(&session.opening()).expect("JSON");
        draw(&mut canvas, session.screen());
        screens += 1;

        let mut last = opening;
        let mut ran_to_the_end = true;
        for (i, step) in story.steps.iter().enumerate() {
            // a step that only looks at the screen sends nothing; one that asks the host
            // something is not this line's to carry
            let line = match step["action"].as_str() {
                None => None,
                Some("host") => {
                    ran_to_the_end = false;
                    break;
                }
                Some(_) => Some(line_for(step)),
            };
            steps += usize::from(line.is_some());
            let Some(line) = line else {
                if let Some(expect) = step.get("expect").filter(|e| e.is_object()) {
                    check(&story.id, i, &last, expect, &spec, &mut failures);
                }
                continue;
            };
            let mut out = Vec::new();
            assert_eq!(
                session.command(line.as_bytes(), &mut out, &mut board),
                Flow::Open,
                "{} step {i}",
                story.id
            );
            let parsed: Vec<J> = out
                .iter()
                .map(|l| serde_json::from_str(l).expect("one JSON value per line"))
                .collect();
            let shown: Vec<&J> = parsed.iter().filter(|e| e["event"] == "screen").collect();
            let acks: Vec<&J> = parsed.iter().filter(|e| e["event"] == "ack").collect();
            assert_eq!(
                acks.len(),
                1,
                "{} step {i}: exactly one acknowledgement, got {parsed:?}",
                story.id
            );
            if acks[0]["ok"] != true {
                failures.push(format!(
                    "{} step {i}: refused: {}",
                    story.id, acks[0]["error"]
                ));
                break;
            }
            if let Some(event) = shown.first() {
                assert_eq!(
                    shown.len(),
                    1,
                    "{} step {i}: one screen per answer",
                    story.id
                );
                assert_eq!(
                    event["seq"], acks[0]["seq"],
                    "{} step {i}: the screen and its acknowledgement share the sequence",
                    story.id
                );
                last = (*event).clone();
                draw(&mut canvas, session.screen());
                screens += 1;
            }
            if let Some(expect) = step.get("expect").filter(|e| e.is_object()) {
                check(&story.id, i, &last, expect, &spec, &mut failures);
            }
        }
        if ran_to_the_end {
            whole += 1;
        } else {
            partial += 1;
        }
    }
    eprintln!("{whole} stories to the end, {partial} up to a request to the host; {steps} lines, {screens} screens drawn");
    assert!(whole > 0);
    assert!(
        failures.is_empty(),
        "{} story step(s) failed:\n  - {}",
        failures.len(),
        failures.join("\n  - ")
    );
}
