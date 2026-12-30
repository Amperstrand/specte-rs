//! Every story of the spec, replayed through the session the way the harness drives a device:
//! one JSON line per step, every answer checked as it is on the wire, and every screen shown
//! on the way drawn.
//!
//! The model replays the same stories through its own actions
//! (`rust/model/tests/stories.rs`); this goes one level up, to the line and the pixels. A step
//! that asks the host something is the USB side of the device, which the line carries as the
//! `host` command does: the request comes in, the screens and the answer come back.

use std::collections::BTreeMap;

use embedded_graphics::pixelcolor::{Rgb565, RgbColor};
use embedded_graphics::prelude::Size;
use serde_json::{json, Value as J};
use specte_device::{Flow, Session};
use specte_expect::check;
use specte_model::{Clock, Model, Spec, Var};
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
        // the USB side of the device, driven by the confirm label the story names
        "host" => {
            let mut line = json!({"cmd": "host", "request": text("request")});
            if let Some(confirm) = step.get("confirm").and_then(|c| c.as_str()) {
                line["confirm"] = json!(confirm);
            }
            line
        }
        other => panic!("unknown action {other:?}"),
    };
    line.to_string()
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
    let (mut stories, mut steps, mut screens) = (0, 0, 0);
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
        for (i, step) in story.steps.iter().enumerate() {
            // a step that only looks at the screen sends nothing
            let line = step["action"].as_str().map(|_| line_for(step));
            steps += usize::from(line.is_some());
            let Some(line) = line else {
                if let Some(expect) = step.get("expect").filter(|e| e.is_object()) {
                    check(&story.id, i, &last, None, expect, &spec, &mut failures);
                }
                continue;
            };
            let is_host = step["action"] == "host";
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
            let hosts: Vec<&J> = parsed.iter().filter(|e| e["event"] == "host").collect();
            assert_eq!(
                acks.len(),
                1,
                "{} step {i}: exactly one acknowledgement, got {parsed:?}",
                story.id
            );
            assert_eq!(
                hosts.len(),
                usize::from(is_host),
                "{} step {i}: one answer of the host per request, got {parsed:?}",
                story.id
            );
            if acks[0]["ok"] != true {
                failures.push(format!(
                    "{} step {i}: refused: {}",
                    story.id, acks[0]["error"]
                ));
                break;
            }
            if let Some(first) = shown.first() {
                if !is_host {
                    assert_eq!(
                        shown.len(),
                        1,
                        "{} step {i}: one screen per answer",
                        story.id
                    );
                }
                assert_eq!(
                    shown.last().unwrap()["seq"],
                    acks[0]["seq"],
                    "{} step {i}: the last screen and its acknowledgement share the sequence",
                    story.id
                );
                if let Some(answer) = hosts.first() {
                    assert_eq!(
                        answer["seq"], acks[0]["seq"],
                        "{} step {i}: the answer and its acknowledgement share the sequence",
                        story.id
                    );
                }
                // a request of the host is looked at on the screen it showed first, as the
                // model's replay looks at it
                last = (*first).clone();
                draw(&mut canvas, session.screen());
                screens += 1;
            }
            if let Some(expect) = step.get("expect").filter(|e| e.is_object()) {
                let answer = hosts.first().and_then(|h| h["result"].as_str());
                check(&story.id, i, &last, answer, expect, &spec, &mut failures);
            }
        }
        stories += 1;
    }
    eprintln!("{stories} stories to the end, {steps} lines, {screens} screens drawn");
    assert_eq!(
        stories,
        spec.stories.len(),
        "every story runs to the end: the host is on the line"
    );
    assert!(
        failures.is_empty(),
        "{} story step(s) failed:\n  - {}",
        failures.len(),
        failures.join("\n  - ")
    );
}
