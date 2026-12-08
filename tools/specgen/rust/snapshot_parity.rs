//! Whole snapshots of the two models, side by side, at every step of the generated stories.
//!
//! tools/specgen/explore.py writes what the Python model shows before the first step and after
//! every step of every generated story (build/specgen/python-snapshots.jsonl). This test
//! replays the same steps in the Rust model and compares every field of every snapshot: the
//! state, the screen, the popup flag, the title, the note, the message, the labels, the text
//! and the value of every button, and the answer of a host request. The expectations of a
//! story look at some fields of some steps; this looks at everything, at every step.
//!
//! A host request that opens a screen is answered within its step, so the frame after the step
//! never shows that screen. For each of them the Python frames carry a second snapshot, the one
//! shown while the request is open ("during"), and this test compares it with what its own model
//! returned for that step. Those frames have their own line in the report, so that the figures
//! of the frames after the steps stay what they were.
//!
//!   .venv/bin/python tools/specgen/verify_tier.py        stages this file and runs it
//!
//! The report goes to build/specgen/snapshot-parity.txt.

use specte_model::*;
use serde_json::{Value as J, json};
use std::collections::{BTreeMap, BTreeSet};

const FIELDS: [&str; 10] = [
    "state", "template", "screen", "popup", "title", "note", "message", "labels", "buttons", "response",
];

fn vars_from(json: &J) -> BTreeMap<String, Var> {
    let mut out = BTreeMap::new();
    if let J::Object(m) = json {
        for (k, v) in m {
            out.insert(k.clone(), Var::from_json(v));
        }
    }
    out
}

fn text(v: &J) -> J {
    if v.is_null() { J::String(String::new()) } else { v.clone() }
}

fn python_side(p: &J) -> J {
    json!({
        "state": p["state"],
        "template": text(&p["template"]),
        "screen": p["screen"],
        "popup": p["popup"],
        "title": text(&p["title"]),
        "note": text(&p["note"]),
        "message": text(&p["message"]),
        "labels": p["labels"],
        "buttons": p["buttons"],
        "response": p["response"],
    })
}

fn rust_side(s: &Snapshot, response: Option<&str>) -> J {
    json!({
        "state": s.state,
        "template": s.template,
        "screen": s.legacy_class,
        "popup": s.popup,
        "title": s.title,
        "note": s.note,
        "message": s.message,
        "labels": s.labels,
        "buttons": s.buttons.iter().map(|b| json!([b.text, b.value])).collect::<Vec<_>>(),
        "response": response,
    })
}

fn cut(s: &str) -> String {
    s.chars().take(110).collect()
}

fn compare_frames(python: &J, rust: &J, label: &str, diffs: &mut Vec<String>, by_field: &mut BTreeMap<String, usize>) {
    for f in FIELDS {
        if python[f] != rust[f] {
            *by_field.entry(f.to_string()).or_default() += 1;
            if diffs.len() < 300 {
                diffs.push(format!(
                    "{label} [{}]: Python {} / Rust {}",
                    f, cut(&python[f].to_string()), cut(&rust[f].to_string())));
            }
        }
    }
}

/// the frame after a step: what the Rust model shows now, with the answer of a host request
fn compare(model: &Model, python: &J, id: &str, at: usize, diffs: &mut Vec<String>, by_field: &mut BTreeMap<String, usize>) {
    compare_frames(&python_side(python), &rust_side(&model.snapshot(), model.host_result.as_deref()),
                   &format!("{id} snapshot {at}"), diffs, by_field);
}

/// One story step on the Rust model. For a host request the frame the model shows while the
/// request is open is returned; for the other steps nothing is.
fn step(model: &mut Model, spec: &Spec, step: &J) -> Result<Option<Snapshot>, String> {
    let s = |k: &str| step[k].as_str().unwrap_or("").to_string();
    match step.get("action").and_then(|a| a.as_str()) {
        Some("pin") => model.act(&Action::Pin(s("value"))).map(|_| None),
        Some("click") => model.act(&Action::Click(s("label"))).map(|_| None),
        Some("text") => model.act(&Action::Text(s("value"))).map(|_| None),
        Some("mnemonic") => model.act(&Action::Mnemonic(s("value"))).map(|_| None),
        Some("digits") => model.act(&Action::Digits(s("value"))).map(|_| None),
        Some("key") => {
            let key = alias(&s("value"), spec);
            let glyph = key.chars().next().map(|c| c.to_string()).unwrap_or_default();
            let mut last = String::new();
            for a in [Action::Key(glyph.clone()), Action::Key(key.clone()), Action::Click(key), Action::Click(glyph)] {
                match model.act(&a) {
                    Ok(_) => return Ok(None),
                    Err(e) => last = e,
                }
            }
            Err(last)
        }
        Some("host") => model.act(&Action::Host {
            request: s("request"),
            confirm: step.get("confirm").and_then(|c| c.as_str()).map(str::to_string),
        }).map(Some),
        Some(other) => Err(format!("unknown action {other:?}")),
        None => Ok(None),
    }
}

#[test]
fn generated_stories_every_snapshot() {
    let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../build/specgen");
    let path = root.join("python-snapshots.jsonl");
    let text = std::fs::read_to_string(&path)
        .unwrap_or_else(|e| panic!("{}: {e} (tools/specgen/explore.py --snapshots writes it)", path.display()));
    let spec = Spec::load();
    let stories: BTreeMap<String, Vec<J>> = spec.stories.iter().map(|s| (s.id.clone(), s.steps.clone())).collect();

    let mut diffs: Vec<String> = vec![];
    let mut by_field: BTreeMap<String, usize> = BTreeMap::new();
    let mut by_story: BTreeMap<String, usize> = BTreeMap::new();
    let mut by_field_during: BTreeMap<String, usize> = BTreeMap::new();
    let mut stories_during: BTreeSet<String> = BTreeSet::new();
    let (mut stories_seen, mut snapshots, mut refused) = (0, 0, 0);
    let mut during_frames = 0usize;

    for line in text.lines().filter(|l| !l.trim().is_empty()) {
        let t: J = serde_json::from_str(line).expect("a story per line");
        let id = t["id"].as_str().unwrap_or("?").to_string();
        stories_seen += 1;
        let steps = stories.get(&id).unwrap_or_else(|| panic!("story {id} of the snapshot file is not in rust/model/spec.json (compile the tier first)"));
        let mut model = Model::new(Spec::load(), t["state"].as_str().unwrap_or("boot"), vars_from(&t["variables"]));
        let snaps = t["snaps"].as_array().expect("snaps");
        // the frames shown while a host request is open, by step
        let during: BTreeMap<usize, &J> = t["during"].as_array()
            .map(|a| a.iter().filter_map(|d| d["step"].as_u64().map(|k| (k as usize, d))).collect())
            .unwrap_or_default();
        let before = diffs.len();
        let during_before = by_field_during.values().sum::<usize>();
        compare(&model, &snaps[0], &id, 0, &mut diffs, &mut by_field);
        snapshots += 1;
        for (i, st) in steps.iter().enumerate() {
            let shown = match step(&mut model, &spec, st) {
                Ok(shown) => shown,
                Err(e) => {
                    refused += 1;
                    diffs.push(format!("{id} step {} REFUSED in {}: {}", i + 1, model.state, e));
                    break;
                }
            };
            if let (Some(py), Some(snap)) = (during.get(&(i + 1)), shown.as_ref()) {
                during_frames += 1;
                compare_frames(&python_side(py), &rust_side(snap, None),
                               &format!("{id} step {} during the request", i + 1), &mut diffs, &mut by_field_during);
            }
            if let Some(py) = snaps.get(i + 1) {
                compare(&model, py, &id, i + 1, &mut diffs, &mut by_field);
                snapshots += 1;
            }
        }
        if diffs.len() > before {
            by_story.insert(id.clone(), by_field.values().sum::<usize>());
        }
        if by_field_during.values().sum::<usize>() > during_before {
            stories_during.insert(id.clone());
        }
    }

    let report = format!(
        "generated stories, whole snapshots: {} stories, {} snapshots, {} refused actions, {} differing fields in {} stories\n  by field: {}\n  during host requests: {} frames, {} differing fields in {} stories; by field: {}\n  - {}",
        stories_seen, snapshots, refused, by_field.values().sum::<usize>(), by_story.len(),
        by_field.iter().map(|(f, n)| format!("{f} {n}")).collect::<Vec<_>>().join(", "),
        during_frames, by_field_during.values().sum::<usize>(), stories_during.len(),
        by_field_during.iter().map(|(f, n)| format!("{f} {n}")).collect::<Vec<_>>().join(", "),
        diffs.join("\n  - "));
    let _ = std::fs::create_dir_all(&root);
    let _ = std::fs::write(root.join("snapshot-parity.txt"), &report);
    assert!(stories_seen > 0, "no stories in {}", path.display());
    assert!(diffs.is_empty(), "{}", report);
}
