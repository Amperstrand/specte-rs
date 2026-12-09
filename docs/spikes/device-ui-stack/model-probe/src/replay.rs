//! Replaying the committed stories through the model: each step's action built the way
//! `rust/model/tests/stories.rs` builds it, each step's screen, title and buttons checked
//! against what the story expects. The full expectation check is that test, which builds the
//! crate with `std`; this one exists to exercise the crate built without it.
//!
//! Core and alloc only, so the same code links into the firmware image of the target build.

use alloc::boxed::Box;
use alloc::collections::BTreeMap;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use serde_json::Value as J;
use specte_model::{Action, Clock, Model, Spec, Var};

/// A clock that advances by a fixed step on every call: changes every time, as a hardware
/// counter would. It is a stand-in, not a source of unpredictability.
pub struct Tick(pub u64);

impl Clock for Tick {
    fn now_ns(&mut self) -> u64 {
        self.0 = self.0.wrapping_mul(0x5851F42D4C957F2D).wrapping_add(0x14057B7EF767814F);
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

/// What one step's screen must show: the screen, the title and the buttons the story names.
fn check(story: &str, i: usize, last: &specte_model::Snapshot, expect: &J, spec: &Spec) -> Result<(), String> {
    if let Some(screen) = expect.get("screen").and_then(|v| v.as_str()) {
        if last.template != screen {
            return Err(format!("{} step {}: screen: expected {:?}, model shows {:?}", story, i, screen, last.template));
        }
    }
    if let Some(title) = expect.get("title").and_then(|v| v.as_str()) {
        if last.title != title {
            return Err(format!("{} step {}: title: expected {:?}, model shows {:?}", story, i, title, last.title));
        }
    }
    if let Some(buttons) = expect.get("buttons").and_then(|b| b.as_array()) {
        for b in buttons {
            let want = specte_model::normalize_label(&specte_model::alias(b.as_str().unwrap_or(""), spec));
            if !last.buttons.iter().any(|x| specte_model::normalize_label(&x.text) == want) {
                return Err(format!("{} step {}: button {:?} missing; model buttons {:?}", story, i, b, last.buttons));
            }
        }
    }
    Ok(())
}

/// What a replay found.
#[derive(Default)]
pub struct Tally {
    pub stories: usize,
    pub steps: usize,
    /// a step the model refused, or a screen that differed from what its story expects
    pub failures: Vec<String>,
}

/// Replay the first `limit` committed stories (all of them when `None`).
///
/// Every model gets its own parsed spec, as in `tests/stories.rs`: the model owns it. On the
/// target build, with its allocator that never frees, that is why the caller names a limit.
pub fn replay(limit: Option<usize>) -> Tally {
    let mut tally = Tally::default();
    let spec = Spec::load();
    for story in spec.stories.iter().take(limit.unwrap_or(usize::MAX)) {
        tally.stories += 1;
        let mut vars = vars_from(&story.setup["vars"]);
        vars.insert("network".into(), Var::Str(story.setup["vars"]["network"].as_str().unwrap_or("main").to_string()));
        let mut model = Model::with_clock(Spec::load(), story.setup["state"].as_str().unwrap_or("boot"), vars, Box::new(Tick(1)));
        let mut last = model.snapshot();
        for (i, step) in story.steps.iter().enumerate() {
            tally.steps += 1;
            let action = step.get("action").and_then(|a| a.as_str());
            let s = |k: &str| step[k].as_str().unwrap_or("").to_string();
            let act = match action {
                Some("pin") => Some(Action::Pin(s("value"))),
                Some("click") => Some(Action::Click(s("label"))),
                Some("text") => Some(Action::Text(s("value"))),
                Some("mnemonic") => Some(Action::Mnemonic(s("value"))),
                Some("digits") => Some(Action::Digits(s("value"))),
                Some("key") => Some(Action::Key(s("value").chars().next().map(|c| c.to_string()).unwrap_or_default())),
                Some("host") => Some(Action::Host { request: s("request"), confirm: step.get("confirm").and_then(|c| c.as_str()).map(str::to_string) }),
                // a step without an action only looks at the screen
                None => None,
                other => {
                    tally.failures.push(format!("{} step {}: unknown action {:?}", story.id, i, other));
                    None
                }
            };
            if let Some(a) = act {
                match model.act(&a) {
                    Ok(snap) => last = snap,
                    Err(e) => {
                        tally.failures.push(format!("{} step {}: {}", story.id, i, e));
                        break;
                    }
                }
            }
            if let Some(expect) = step.get("expect") {
                if let Err(e) = check(&story.id, i, &last, expect, &spec) {
                    tally.failures.push(e);
                }
            }
        }
    }
    tally
}
