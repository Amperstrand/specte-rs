//! Every user story of spec/stories is replayed through the model and each
//! expectation is checked, mirroring tools/validate_spec.py and the Robot
//! suites (which run the same stories against the legacy simulator).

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

fn b64_88(r: &str) -> bool {
    r.len() == 88
        && r.chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '+' || c == '/' || c == '=')
}

/// The lines of the journal of the stand-ins the model wrote since the last look.
fn new_lines(model: &Model, seen: &mut usize) -> Vec<Fallback> {
    let lines = model.fallbacks();
    let fresh = lines[*seen..].to_vec();
    *seen = lines.len();
    fresh
}

/// The journal of the stand-ins as `tests/fallbacks.json` keeps it: the stories it names,
/// and how many stand-ins each one passes through.
fn kept_stand_ins() -> serde_json::Map<String, serde_json::Value> {
    let journal: serde_json::Value =
        serde_json::from_str(include_str!("fallbacks.json")).expect("tests/fallbacks.json is JSON");
    journal["stories"]
        .as_object()
        .cloned()
        .expect("tests/fallbacks.json has an object `stories`")
}

/// IMP-002: a story can pass while a stand-in answered, so what answered travels with its
/// verdict. A story passes through at most the stand-ins `tests/fallbacks.json` keeps for
/// it; a story the file does not name passes through none; a story that passes through
/// fewer asks for its number to be lowered there. The count of a story only goes down.
fn check_stand_ins(
    spec: &Spec,
    passed_through: &BTreeMap<String, Vec<Fallback>>,
    kept: &serde_json::Map<String, serde_json::Value>,
    failures: &mut Vec<String>,
) {
    let mut with_stand_ins = 0;
    let mut by_kind: BTreeMap<FallbackKind, usize> = BTreeMap::new();
    for story in &spec.stories {
        let lines = passed_through
            .get(&story.id)
            .map(Vec::as_slice)
            .unwrap_or(&[]);
        let count = lines.len();
        let named = kept.get(&story.id).and_then(|v| v.as_u64()).unwrap_or(0) as usize;
        with_stand_ins += usize::from(count > 0);
        let mut kinds: BTreeMap<FallbackKind, usize> = BTreeMap::new();
        for line in lines {
            *kinds.entry(line.kind).or_insert(0) += 1;
            *by_kind.entry(line.kind).or_insert(0) += 1;
        }
        if count > named {
            failures.push(format!(
                "{} passes through {} stand-ins; tests/fallbacks.json keeps {}",
                story.id, count, named
            ));
        } else if count < named {
            failures.push(format!(
                "{} passes through {} stand-ins now, fewer than the {} in tests/fallbacks.json: lower it there",
                story.id, count, named
            ));
        }
        if count > 0 {
            let kinds: Vec<String> = kinds
                .iter()
                .map(|(k, n)| format!("{} {}", k.name(), n))
                .collect();
            println!("stand-ins\t{}\t{}\t{}", story.id, count, kinds.join(", "));
        }
    }
    for id in kept.keys() {
        if !spec.stories.iter().any(|story| &story.id == id) {
            failures.push(format!(
                "tests/fallbacks.json names the story {}, which is not in spec/stories",
                id
            ));
        }
    }
    println!(
        "stand-ins: {} of {} stories pass through one",
        with_stand_ins,
        spec.stories.len()
    );
    let kinds: Vec<String> = by_kind
        .iter()
        .map(|(k, n)| format!("{} {}", k.name(), n))
        .collect();
    println!("stand-ins over the stories, by kind: {}", kinds.join(", "));
    let mut as_kept = serde_json::Map::new();
    for (id, lines) in passed_through {
        if !lines.is_empty() {
            as_kept.insert(id.clone(), serde_json::json!(lines.len()));
        }
    }
    println!(
        "stand-ins, as tests/fallbacks.json keeps them:\n{}",
        serde_json::to_string_pretty(&serde_json::Value::Object(as_kept)).unwrap()
    );
}

/// Every expectation a story step can carry, and that `check_step` reads.
const READ_KEYS: [&str; 12] = [
    "buttons",
    "buttons_exact",
    "message",
    "note",
    "note_prefix",
    "response",
    "response_psbt_sigs_like",
    "response_regex",
    "screen",
    "title",
    "title_contains",
    "title_prefix",
];

/// one failed expectation of a story step
fn check_step(
    story: &str,
    i: usize,
    last: &Snapshot,
    response: Option<&str>,
    expect: &serde_json::Value,
    spec: &Spec,
    failures: &mut Vec<String>,
) {
    macro_rules! fail {
        ($($arg:tt)*) => { failures.push(format!("{} step {}: {}", story, i, format!($($arg)*))); };
    }
    if let Some(want) = expect
        .get("response_psbt_sigs_like")
        .and_then(|v| v.as_str())
    {
        if response != Some(want) {
            fail!("response differs from the legacy vector: {:?}", response);
        }
        return;
    }
    if let Some(screen) = expect.get("screen").and_then(|v| v.as_str()) {
        if last.template != screen {
            fail!(
                "screen: expected {:?}, model shows {:?} ({:?})",
                screen,
                last.template,
                last.legacy_class
            );
        }
    }
    if let Some(title) = expect.get("title").and_then(|v| v.as_str()) {
        if last.title != title {
            fail!("title: expected {:?}, model shows {:?}", title, last.title);
        }
    }
    if let Some(t) = expect.get("title_contains").and_then(|v| v.as_str()) {
        if !last.title.contains(t) {
            fail!("title should contain {:?}", t);
        }
    }
    if let Some(t) = expect.get("title_prefix").and_then(|v| v.as_str()) {
        if !last.title.trim_start().starts_with(t) {
            fail!(
                "title should start with {:?}, model shows {:?}",
                t,
                last.title
            );
        }
    }
    if let Some(note) = expect.get("note").and_then(|v| v.as_str()) {
        if last.note != note && !last.labels.iter().any(|l| l == note) {
            fail!("note: expected {:?}, model shows {:?}", note, last.note);
        }
    }
    if let Some(prefix) = expect.get("note_prefix").and_then(|v| v.as_str()) {
        let starts = |text: &str| text.trim_start().starts_with(prefix);
        if !starts(&last.note) && !last.labels.iter().any(|l| starts(l)) {
            fail!(
                "note should start with {:?}; model shows {:?}",
                prefix,
                last.note
            );
        }
    }
    // an expectation nothing reads would pass by never being looked at
    for key in expect.as_object().map(|o| o.keys()).into_iter().flatten() {
        if !READ_KEYS.contains(&key.as_str()) {
            fail!("nothing reads the expectation {:?}", key);
        }
    }
    if let Some(msg) = expect.get("message").and_then(|v| v.as_str()) {
        let on_screen = last.title == msg
            || last.note == msg
            || last.message == msg
            || last.labels.iter().any(|l| l == msg);
        if !on_screen {
            fail!(
                "message {:?} not found on screen; model message {:?}",
                msg,
                last.message
            );
        }
    }
    if let Some(buttons) = expect.get("buttons").and_then(|b| b.as_array()) {
        let have: Vec<String> = last
            .buttons
            .iter()
            .map(|b| normalize_label(&b.text))
            .collect();
        for b in buttons {
            let want = normalize_label(&alias(b.as_str().unwrap_or(""), spec));
            if !have.contains(&want) {
                let texts: Vec<String> = last.buttons.iter().map(|x| x.text.clone()).collect();
                fail!("button {:?} missing; model buttons {:?}", b, texts);
            }
        }
    }
    if let Some(buttons) = expect.get("buttons_exact").and_then(|b| b.as_array()) {
        let have: Vec<String> = last
            .buttons
            .iter()
            .map(|b| normalize_label(&b.text))
            .collect();
        let want: Vec<String> = buttons
            .iter()
            .map(|b| normalize_label(&alias(b.as_str().unwrap_or(""), spec)))
            .collect();
        if want != have {
            let texts: Vec<String> = last.buttons.iter().map(|x| x.text.clone()).collect();
            fail!("buttons: expected {:?}, model shows {:?}", buttons, texts);
        }
    }
    if let Some(resp) = expect.get("response").and_then(|v| v.as_str()) {
        if response != Some(resp) {
            fail!("response: expected {:?}, got {:?}", resp, response);
        }
    }
    if let Some(re) = expect.get("response_regex").and_then(|v| v.as_str()) {
        // the stories only use the fixed-length base64 form
        let ok = re == "^[A-Za-z0-9+/=]{88}$" && response.map(b64_88).unwrap_or(false);
        if !ok {
            fail!("response {:?} does not match {}", response, re);
        }
    }
}

#[test]
fn stories_replay_in_the_model() {
    let spec = Spec::load();
    let mut failures: Vec<String> = vec![];
    let mut ran = 0;
    // what each story passed through (see `check_stand_ins`)
    let kept = kept_stand_ins();
    let mut passed_through: BTreeMap<String, Vec<Fallback>> = BTreeMap::new();
    for story in &spec.stories {
        ran += 1;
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
        let mut model = Model::new(
            Spec::load(),
            story.setup["state"].as_str().unwrap_or("boot"),
            vars,
        );
        let mut last = model.snapshot();
        let mut response: Option<String> = None;
        let mut seen = 0;
        for f in new_lines(&model, &mut seen) {
            println!(
                "stand-in\t{}\tsetup\t{}\t{}\t{}",
                story.id,
                f.kind.name(),
                f.asked,
                f.what
            );
        }
        for (i, step) in story.steps.iter().enumerate() {
            let action = step.get("action").and_then(|a| a.as_str());
            let expect = step.get("expect");
            let s = |k: &str| step[k].as_str().unwrap_or("").to_string();
            let act = match action {
                Some("pin") => Some(Action::Pin(s("value"))),
                Some("click") => Some(Action::Click(s("label"))),
                Some("text") => Some(Action::Text(s("value"))),
                Some("mnemonic") => Some(Action::Mnemonic(s("value"))),
                Some("digits") => Some(Action::Digits(s("value"))),
                Some("key") => Some(Action::Key(
                    s("value")
                        .chars()
                        .next()
                        .map(|c| c.to_string())
                        .unwrap_or_default(),
                )),
                Some("host") => Some(Action::Host {
                    request: s("request"),
                    confirm: step
                        .get("confirm")
                        .and_then(|c| c.as_str())
                        .map(str::to_string),
                }),
                None => None,
                other => {
                    failures.push(format!(
                        "{} step {}: unknown action {:?}",
                        story.id, i, other
                    ));
                    None
                }
            };
            if let Some(a) = act {
                match model.act(&a) {
                    Ok(snap) => last = snap,
                    Err(e) => {
                        failures.push(format!("{} step {}: {}", story.id, i, e));
                        break;
                    }
                }
                if action == Some("host") {
                    response = model.host_result.clone();
                }
            }
            for f in new_lines(&model, &mut seen) {
                println!(
                    "stand-in\t{}\t{}\t{}\t{}\t{}",
                    story.id,
                    i,
                    f.kind.name(),
                    f.asked,
                    f.what
                );
            }
            if let Some(expect) = expect {
                check_step(
                    &story.id,
                    i,
                    &last,
                    response.as_deref(),
                    expect,
                    &spec,
                    &mut failures,
                );
            }
        }
        // what answered inside the story: the same stand-in asked for again is one line
        let mut lines = model.fallbacks();
        lines.sort();
        lines.dedup();
        passed_through.insert(story.id.clone(), lines);
    }
    assert!(ran > 0);
    check_stand_ins(&spec, &passed_through, &kept, &mut failures);
    assert!(
        failures.is_empty(),
        "{} story step(s) failed:\n  - {}",
        failures.len(),
        failures.join("\n  - ")
    );
}
