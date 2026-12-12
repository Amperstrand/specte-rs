//! The part of the spec the firmware reads at boot.
//!
//! `rust/model/spec.json` is the whole spec: what the model runs, and beside it what only the
//! tests read. The tests replay the stories and read the whole of it. A build without an
//! operating system embeds what this file keeps of it: everything but the stories, without
//! the note that says of a state, a transition or a menu where it comes from in the legacy
//! (`source`: a reference for the reader, which the model does not read), without the comments
//! of the reader (`$comment`, wherever they stand), and without the indentation. The test
//! mnemonic stays: a firmware built without the wallet answers with the recorded answers, and
//! they are read from it.
//!
//! `build.rs` writes this part for the firmware; the tests here keep the two texts saying the
//! same thing to the model.

use serde_json::Value as J;

/// The whole spec (`rust/model/spec.json`) as the part the firmware embeds.
pub fn device_spec_json(full: &str) -> Result<String, serde_json::Error> {
    let mut spec: J = serde_json::from_str(full)?;
    spec.as_object_mut()
        .expect("the spec is an object")
        .remove("stories");
    for name in ["states", "menus", "transitions"] {
        match spec[name] {
            J::Object(ref mut parts) => parts.values_mut().for_each(notes_off),
            J::Array(ref mut parts) => parts.iter_mut().for_each(notes_off),
            _ => panic!("`{name}` of the spec is neither a table nor a list"),
        }
    }
    comments_off(&mut spec);
    serde_json::to_string(&spec)
}

/// The note on where a state, a transition or a menu comes from, left out.
fn notes_off(part: &mut J) {
    if let J::Object(fields) = part {
        fields.remove("source");
    }
}

/// The comments of the reader (`$comment`), at any depth: the test mnemonic keeps its beside
/// the values it records, and a firmware does not carry them.
fn comments_off(part: &mut J) {
    if let J::Object(fields) = part {
        fields.remove("$comment");
        for value in fields.values_mut() {
            comments_off(value);
        }
    } else if let J::Array(items) = part {
        items.iter_mut().for_each(comments_off);
    }
}

#[cfg(test)]
mod tests {
    use super::{comments_off, device_spec_json};
    use crate::{Spec, SPEC_JSON};
    use serde_json::Value as J;

    /// The part of the firmware and the whole spec as data, the one beside the other.
    fn both() -> (String, J, J) {
        let text = device_spec_json(SPEC_JSON).expect("the whole spec is an object");
        let part: J = serde_json::from_str(&text).expect("the part parses");
        let whole: J = serde_json::from_str(SPEC_JSON).expect("the whole spec parses");
        (text, part, whole)
    }

    /// Every part the model reads at boot parses to the same value from the part the firmware
    /// embeds as from the whole spec. What is left out is the stories, and nothing the model
    /// reads: the test mnemonic stays, for the firmware built without the wallet.
    #[test]
    fn the_firmware_embeds_the_whole_spec_minus_the_stories() {
        let text = device_spec_json(SPEC_JSON).expect("the whole spec is an object");
        let whole: Spec = serde_json::from_str(SPEC_JSON).expect("the whole spec parses");
        let part: Spec = serde_json::from_str(&text).expect("the part parses");
        assert!(
            !whole.stories.is_empty(),
            "the whole spec keeps its stories"
        );
        assert!(part.stories.is_empty());
        assert_eq!(part.legacy_commit, whole.legacy_commit);
        assert_eq!(
            part.template_to_legacy_class,
            whole.template_to_legacy_class
        );
        assert_eq!(part.network_names, whole.network_names);
        assert_eq!(part.network_short_names, whole.network_short_names);
        assert_eq!(part.default_variables, whole.default_variables);
        assert_eq!(part.states, whole.states);
        assert_eq!(part.menus, whole.menus);
        assert_eq!(part.transitions, whole.transitions);
        assert_eq!(part.pipelines, whole.pipelines);
        assert_eq!(part.commands, whole.commands);
        assert_eq!(part.symbol_aliases, whole.symbol_aliases);
        assert_eq!(part.theme, whole.theme);
        assert_eq!(part.templates, whole.templates);
        let mut recorded = whole.test_mnemonic.clone();
        for value in recorded.values_mut() {
            comments_off(value);
        }
        assert_eq!(part.test_mnemonic, recorded);
    }

    /// No comment of the reader is in the text the firmware embeds: the spec keeps two today,
    /// 1,558 bytes beside the values they explain.
    #[test]
    fn the_comments_of_the_reader_are_not_in_the_part() {
        assert!(SPEC_JSON.contains("$comment"));
        let (text, _, _) = both();
        assert!(!text.contains("$comment"));
    }

    /// The comments of the whole spec put back where they stood, into the part.
    fn comments_back(part: &mut J, whole: &J) {
        match (part, whole) {
            (J::Object(fields), J::Object(others)) => {
                if let Some(comment) = others.get("$comment") {
                    fields.insert(String::from("$comment"), comment.clone());
                }
                for (name, value) in fields.iter_mut() {
                    if let Some(other) = others.get(name) {
                        comments_back(value, other);
                    }
                }
            }
            (J::Array(items), J::Array(others)) => {
                for (item, other) in items.iter_mut().zip(others) {
                    comments_back(item, other);
                }
            }
            _ => {}
        }
    }

    /// Nothing else is gone and nothing is changed: the stories, the notes and the comments of
    /// the whole spec put back into the part give the whole spec again, as data.
    #[test]
    fn the_stories_and_the_notes_back_in_are_the_whole_spec_again() {
        let (_text, mut part, whole) = both();
        part["stories"] = whole["stories"].clone();
        comments_back(&mut part, &whole);
        for name in ["states", "menus", "transitions"] {
            let (parts, wholes): (Vec<&mut J>, Vec<&J>) = match (&mut part[name], &whole[name]) {
                (J::Object(a), J::Object(b)) => (a.values_mut().collect(), b.values().collect()),
                (J::Array(a), J::Array(b)) => (a.iter_mut().collect(), b.iter().collect()),
                other => panic!("`{name}` is {other:?} in one of the two"),
            };
            assert_eq!(parts.len(), wholes.len(), "`{name}`: the same count");
            for (part, whole) in parts.into_iter().zip(wholes) {
                if let Some(note) = whole.get("source") {
                    part["source"] = note.clone();
                }
            }
        }
        assert_eq!(part, whole);
    }

    /// A clock that does not move: the seed of a shuffled keypad must be the same on both
    /// models, or the order of their keys differs for a reason that is not the spec.
    struct Fixed(u64);

    impl crate::Clock for Fixed {
        fn now_ns(&mut self) -> u64 {
            self.0
        }
    }

    /// Every story plays the same on the part. Two models, one on the whole spec and one on
    /// the part, start each story where it starts with what it sets up, take the same steps,
    /// and must answer the same after each: the screen, what the renderer draws of it, what
    /// the host got, and a step neither can take.
    #[test]
    fn every_story_plays_the_same_on_the_part() {
        use crate::{snapshot_widgets, Action, Model, Var};
        use alloc::collections::BTreeMap;
        use alloc::format;
        use alloc::string::ToString;

        let text = device_spec_json(SPEC_JSON).expect("the whole spec is an object");
        let whole: Spec = serde_json::from_str(SPEC_JSON).expect("the whole spec parses");
        let stories = whole.stories.clone();
        assert!(!stories.is_empty(), "the whole spec keeps its stories");
        let mut steps = 0;
        for story in &stories {
            let mut vars: BTreeMap<String, Var> = story.setup["vars"]
                .as_object()
                .map(|m| {
                    m.iter()
                        .map(|(k, v)| (k.clone(), Var::from_json(v)))
                        .collect()
                })
                .unwrap_or_default();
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
            let mut on_part = Model::with_clock(
                serde_json::from_str(&text).expect("the part parses"),
                start,
                vars.clone(),
                Box::new(Fixed(7)),
            );
            let mut on_whole = Model::with_clock(
                serde_json::from_str(SPEC_JSON).expect("the whole spec parses"),
                start,
                vars,
                Box::new(Fixed(7)),
            );
            assert_eq!(
                on_whole.snapshot(),
                on_part.snapshot(),
                "{}: the screen it starts on",
                story.id
            );
            for (i, step) in story.steps.iter().enumerate() {
                let value = |k: &str| step[k].as_str().unwrap_or("").to_string();
                // a step without an action only expects something of the screen that is up
                let action = match step.get("action").and_then(|a| a.as_str()) {
                    Some("pin") => Some(Action::Pin(value("value"))),
                    Some("click") => Some(Action::Click(value("label"))),
                    Some("text") => Some(Action::Text(value("value"))),
                    Some("mnemonic") => Some(Action::Mnemonic(value("value"))),
                    Some("digits") => Some(Action::Digits(value("value"))),
                    Some("key") => Some(Action::Key(
                        value("value")
                            .chars()
                            .next()
                            .map(|c| c.to_string())
                            .unwrap_or_default(),
                    )),
                    Some("host") => Some(Action::Host {
                        request: value("request"),
                        confirm: step
                            .get("confirm")
                            .and_then(|c| c.as_str())
                            .map(ToString::to_string),
                    }),
                    None => None,
                    other => panic!("{} step {}: unknown action {:?}", story.id, i, other),
                };
                let Some(action) = action else { continue };
                steps += 1;
                let from_whole = on_whole.act(&action);
                let from_part = on_part.act(&action);
                let drawn = |model: &Model, snap: &crate::Snapshot| {
                    snapshot_widgets(&model.spec, model, snap)
                };
                match (&from_whole, &from_part) {
                    (Ok(a), Ok(b)) => {
                        assert_eq!(a, b, "{} step {}: the screen", story.id, i);
                        assert_eq!(
                            drawn(&on_whole, a),
                            drawn(&on_part, b),
                            "{} step {}: what the renderer draws",
                            story.id,
                            i
                        );
                    }
                    (Err(a), Err(b)) => assert_eq!(a, b, "{} step {}: the refusal", story.id, i),
                    unexpected => panic!(
                        "{} step {}: one model took the step and the other did not: {:?}",
                        story.id, i, unexpected
                    ),
                }
                assert_eq!(
                    on_whole.host_result, on_part.host_result,
                    "{} step {}: what the host got",
                    story.id, i
                );
                if from_whole.is_err() {
                    break;
                }
            }
            assert_eq!(
                format!("{:?}", on_whole.fallbacks()),
                format!("{:?}", on_part.fallbacks()),
                "{}: the stand-ins it passed through",
                story.id
            );
        }
        assert!(steps > 1_000, "{steps} steps replayed on both");
    }

    /// The part is a fraction of the whole: the notes are out, and so is the indentation.
    #[test]
    fn the_part_is_a_fraction_of_the_whole() {
        let (text, part, _whole) = both();
        assert_eq!(text.lines().count(), 1, "one line: no indentation");
        for name in ["states", "menus", "transitions"] {
            let parts = part[name]
                .as_object()
                .map(|o| o.values().collect::<Vec<_>>())
                .unwrap_or_else(|| {
                    part[name]
                        .as_array()
                        .expect("a table or a list")
                        .iter()
                        .collect()
                });
            assert!(
                parts.iter().all(|p| p.get("source").is_none()),
                "`{name}`: no note left"
            );
        }
        assert!(
            text.len() * 4 < SPEC_JSON.len(),
            "{} bytes for {}",
            text.len(),
            SPEC_JSON.len()
        );
    }
}
