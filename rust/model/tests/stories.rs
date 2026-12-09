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
    }
    assert!(ran > 0);
    assert!(
        failures.is_empty(),
        "{} story step(s) failed:\n  - {}",
        failures.len(),
        failures.join("\n  - ")
    );
}
