//! Divergences between the Rust model and the Python model on the stories that
//! tools/specgen/explore.py generates: the stories and their expectations come from
//! the Python model, so every failing step is a difference between the two interpreters.
//! Unlike stories.rs this test does not stop a story at its first difference: it reports
//! every step, and stops only when the model refuses an action.

use specte_model::*;
use std::collections::BTreeMap;

fn vars_from(json: &serde_json::Value) -> BTreeMap<String, Var> {
    let mut out = BTreeMap::new();
    if let serde_json::Value::Object(m) = json {
        for (k, v) in m {
            out.insert(k.clone(), Var::from_json(v));
        }
    }
    out
}

/// one failed expectation of a story step (same rules as stories.rs)
fn check_step(last: &Snapshot, response: Option<&str>, expect: &serde_json::Value, spec: &Spec, failures: &mut Vec<String>) {
    macro_rules! fail {
        ($($arg:tt)*) => { failures.push(format!($($arg)*)); };
    }
    if let Some(want) = expect.get("response_psbt_sigs_like").and_then(|v| v.as_str()) {
        if response != Some(want) {
            fail!("response differs from the legacy vector: {:?}", response);
        }
        return;
    }
    if let Some(screen) = expect.get("screen").and_then(|v| v.as_str()) {
        if last.template != screen {
            fail!("screen: Python {:?}, Rust {:?} ({:?})", screen, last.template, last.legacy_class);
        }
    }
    if let Some(title) = expect.get("title").and_then(|v| v.as_str()) {
        if last.title != title {
            fail!("title: Python {:?}, Rust {:?}", title, last.title);
        }
    }
    if let Some(t) = expect.get("title_contains").and_then(|v| v.as_str()) {
        if !last.title.contains(t) { fail!("title should contain {:?}, Rust shows {:?}", t, last.title); }
    }
    if let Some(t) = expect.get("title_prefix").and_then(|v| v.as_str()) {
        if !last.title.trim_start().starts_with(t) { fail!("title should start with {:?}, Rust shows {:?}", t, last.title); }
    }
    if let Some(note) = expect.get("note").and_then(|v| v.as_str()) {
        if last.note != note && !last.labels.iter().any(|l| l == note) {
            fail!("note: Python {:?}, Rust {:?}", note, last.note);
        }
    }
    if let Some(msg) = expect.get("message").and_then(|v| v.as_str()) {
        let mut texts: Vec<&str> = [&last.title, &last.note, &last.message].into_iter().map(|t| t.as_str()).filter(|t| !t.is_empty()).collect();
        texts.extend(last.labels.iter().map(|l| l.as_str()));
        if !texts.contains(&msg) {
            fail!("message {:?} not found; Rust texts {:?}", msg, texts);
        }
    }
    if let Some(buttons) = expect.get("buttons").and_then(|b| b.as_array()) {
        let have: Vec<String> = last.buttons.iter().map(|b| normalize_label(&b.text)).collect();
        let texts: Vec<String> = last.buttons.iter().map(|x| x.text.clone()).collect();
        for b in buttons {
            let want = normalize_label(&alias(b.as_str().unwrap_or(""), spec));
            if !have.contains(&want) {
                fail!("button {:?} missing; Rust buttons {:?}", b, texts);
            }
        }
    }
    if let Some(buttons) = expect.get("buttons_exact").and_then(|b| b.as_array()) {
        let have: Vec<String> = last.buttons.iter().map(|b| normalize_label(&b.text)).collect();
        let want: Vec<String> = buttons.iter().map(|b| normalize_label(&alias(b.as_str().unwrap_or(""), spec))).collect();
        if have != want {
            fail!("buttons: expected {:?}, Rust buttons {:?}", want, have);
        }
    }
    if let Some(resp) = expect.get("response").and_then(|v| v.as_str()) {
        if response != Some(resp) {
            fail!("response: Python {:?}, Rust {:?}", resp, response);
        }
    }
}

fn step_text(step: &serde_json::Value) -> String {
    let a = step.get("action").and_then(|v| v.as_str()).unwrap_or("-");
    let v = ["label", "value", "request"].iter()
        .filter_map(|k| step.get(k).and_then(|x| x.as_str()))
        .next()
        .unwrap_or("")
        .replace('\n', " ");
    let v: String = v.chars().take(48).collect();
    let c = step.get("confirm").and_then(|x| x.as_str()).map(|c| format!(" {c}")).unwrap_or_default();
    format!("{a} {v}{c}")
}

#[test]
fn generated_stories_every_step() {
    let spec = Spec::load();
    let mut failures: Vec<String> = vec![];
    let mut stories = 0;
    let mut steps = 0;
    let mut refused = 0;
    for story in &spec.stories {
        if !story.tags.iter().any(|t| t == "generated") {
            continue;
        }
        stories += 1;
        let mut vars = vars_from(&story.setup["vars"]);
        vars.insert("network".into(), Var::Str(story.setup["vars"]["network"].as_str().unwrap_or("main").to_string()));
        let mut model = Model::new(Spec::load(), story.setup["state"].as_str().unwrap_or("boot"), vars);
        let mut last = model.snapshot();
        let mut response: Option<String> = None;
        for (i, step) in story.steps.iter().enumerate() {
            steps += 1;
            let action = step.get("action").and_then(|a| a.as_str());
            let expect = step.get("expect");
            let s = |k: &str| step[k].as_str().unwrap_or("").to_string();
            let act = match action {
                Some("pin") => Some(Action::Pin(s("value"))),
                Some("click") => Some(Action::Click(s("label"))),
                Some("text") => Some(Action::Text(s("value"))),
                Some("mnemonic") => Some(Action::Mnemonic(s("value"))),
                Some("digits") => Some(Action::Digits(s("value"))),
                Some("key") => Some(Action::Key(s("value").chars().next().map(|c| c.to_string()).unwrap_or_default())),
                Some("host") => Some(Action::Host {
                    request: s("request"),
                    confirm: step.get("confirm").and_then(|c| c.as_str()).map(str::to_string),
                }),
                None => None,
                other => {
                    failures.push(format!("{} step {} [{}] unknown action {:?}", story.id, i, step_text(step), other));
                    None
                }
            };
            if let Some(a) = act {
                match model.act(&a) {
                    Ok(snap) => {
                        last = snap;
                        if action == Some("host") {
                            response = model.host_result.clone();
                        }
                    }
                    Err(e) => {
                        refused += 1;
                        failures.push(format!("{} step {} [{}] REFUSED in {}: {}", story.id, i, step_text(step), model.state, e));
                        break;
                    }
                }
            }
            if let Some(expect) = expect {
                let before = failures.len();
                check_step(&last, response.as_deref(), expect, &spec, &mut failures);
                for f in failures.iter_mut().skip(before) {
                    *f = format!("{} step {} [{}] {}", story.id, i, step_text(step), f);
                }
            }
        }
    }
    let report = format!(
        "generated stories replayed in the Rust model: {} stories, {} steps, {} refused actions, {} differing steps' expectations\n  - {}",
        stories, steps, refused, failures.len(), failures.join("\n  - "));
    let path = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../build/specgen/rust-divergences.txt");
    if let Some(dir) = path.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    let _ = std::fs::write(&path, &report);
    assert!(stories > 0, "no generated stories in rust/model/spec.json");
    assert!(failures.is_empty(), "{}", report);
}
