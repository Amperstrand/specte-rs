//! The stories of the SeedSigner frontend, replayed on the real session and recorded as the
//! reference executor records them (`ref/ssref` in the evidence tree): one step per press of
//! a button, with the screen the console hears of and, where a run asks for them, the frame
//! the renderer draws. The comparison with the upstream is made elsewhere (the report of
//! `docs/seedsigner.md`); this is the Rust half of it, and the check that every key of every
//! story is taken.
//!
//! The stories are `spec/seedsigner/stories/*.json`: the keys a person presses on the
//! upstream SeedSigner, generated on the upstream's own keyboard layout. They are not the
//! stories of the Specter frontend (`spec/stories/`), which the compiler of the spec reads.
//!
//! With `SPECTE_STORY_OUT=<dir>` the recording of each story is written there, as
//! `<name>.json` and `<name>-<step>.png`.

#![cfg(feature = "seedsigner")]

use std::collections::BTreeMap;
use std::string::String;
use std::vec::Vec;

use specte_crypto::{Network, RealCrypto};
use specte_device::{Flow, Session};
use specte_model::Clock;
use specte_seedsigner::theme;

struct Still;
impl Clock for Still {
    fn now_ns(&mut self) -> u64 {
        0
    }
}

fn session() -> Session {
    Session::with_seedsigner(specte_seedsigner::Ui::new(
        Box::new(RealCrypto::new(Network::Regtest)),
        Box::new(Still),
        "mainnet",
        theme::WIDTH,
        theme::HEIGHT,
    ))
}

fn say(session: &mut Session, line: &str) -> Vec<String> {
    let mut out = Vec::new();
    let flow = session.command(line.as_bytes(), &mut out, &mut ());
    assert_eq!(flow, Flow::Open, "{line}");
    out
}

/// What the console heard of the last screen in `lines`, as the reference executor's step
/// says it: the screen by its upstream class, the title, the buttons, and the rest.
fn step_of(lines: &[String]) -> serde_json::Value {
    let event = lines
        .iter()
        .rev()
        .find(|l| l.contains("\"event\":\"screen\""))
        .expect("a screen event");
    let v: serde_json::Value = serde_json::from_str(event).expect("json");
    let keys: Vec<String> = v["buttons"]
        .as_array()
        .map(|a| {
            a.iter()
                .filter(|b| b["key"].as_bool() == Some(true))
                .filter_map(|b| b["text"].as_str().map(String::from))
                .collect()
        })
        .unwrap_or_default();
    // the soft keys of the passphrase keyboard (ABC, 123, Save) are keys of its keyboard,
    // as the upstream's are; the screen lists no buttons
    let buttons: Vec<String> = v["buttons"]
        .as_array()
        .map(|a| {
            a.iter()
                .filter(|b| b["key"].as_bool() != Some(true))
                .filter(|b| !matches!(b["text"].as_str(), Some("ABC" | "123" | "Save")))
                .filter_map(|b| b["text"].as_str().map(String::from))
                .collect()
        })
        .unwrap_or_default();
    serde_json::json!({
        "screen": v["screen"],
        "title": v["title"],
        "buttons": buttons,
        "keys": keys,
        "note": v["note"],
        "labels": v["labels"],
        "message": v["message"],
    })
}

fn stories() -> Vec<serde_json::Value> {
    let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../spec/seedsigner/stories");
    let mut all = Vec::new();
    for name in ["p0.json", "p1.json", "p2.json", "fuzz.json"] {
        let text = std::fs::read_to_string(dir.join(name)).unwrap_or_else(|e| panic!("{}: {e}", dir.join(name).display()));
        let v: serde_json::Value = serde_json::from_str(&text).expect("the stories");
        all.extend(v["stories"].as_array().expect("stories").iter().cloned());
    }
    all
}

fn shot(s: &Session, dir: &std::path::Path, name: &str, at: usize) -> Option<String> {
    use embedded_graphics::geometry::Size;
    use embedded_graphics::pixelcolor::Rgb888;
    use embedded_graphics::prelude::RgbColor;
    use specte_render::{draw, Canvas};
    let mut pixels = vec![Rgb888::BLACK; (theme::WIDTH * theme::HEIGHT) as usize];
    let size = Size::new(theme::WIDTH as u32, theme::HEIGHT as u32);
    let mut canvas = Canvas::new(&mut pixels, size)?;
    draw(&mut canvas, s.screen());
    let png = specte_render::png::encode(&canvas).ok()?;
    let file = format!("{name}-{at:02}.png");
    std::fs::write(dir.join(&file), png).ok()?;
    Some(file)
}

/// What the screen that is up says, as one step of the recording. The top bar is read from
/// what is drawn (the arrow and the power button are the layout's, not buttons of the
/// screen), as the reference executor reads the upstream's `TopNav`.
fn record(s: &mut Session, key: Option<&str>, at: usize, pictures: Option<&std::path::Path>, name: &str) -> serde_json::Value {
    let drawn: Vec<String> = s.screen().buttons.iter().map(|b| b.text.clone()).collect();
    let lines = say(s, "{\"cmd\":\"screen\"}");
    let mut step = step_of(&lines);
    step["key"] = serde_json::json!(key);
    step["keys_played"] = serde_json::json!(at);
    step["top_nav"] = serde_json::json!({
        "back": drawn.first().map(String::as_str) == Some("←"),
        "power": drawn.iter().take(2).any(|t| t == "⏻"),
    });
    if let Some(dir) = pictures {
        step["frame"] = serde_json::json!(shot(s, dir, name, at));
    }
    step
}

/// Replays one story and gives its steps. Every key must be taken by the frontend: a press
/// the frontend refuses fails the story.
fn replay(story: &serde_json::Value, pictures: Option<&std::path::Path>) -> serde_json::Value {
    let name = story["name"].as_str().expect("name");
    let mut s = session();
    let mut steps = Vec::new();
    // A seed the story starts with is in storage, finalized, as the reference executor puts
    // it: the words load, "Done" finalizes them, and the back arrow of the seed's menu is
    // the way to the Home screen (nothing is behind that menu: clear_history).
    for words in story["seeds"].as_array().map(|a| a.iter().filter_map(|w| w.as_str()).collect::<Vec<_>>()).unwrap_or_default() {
        let lines = say(&mut s, &format!("{{\"cmd\":\"mnemonic\",\"value\":\"{words}\"}}"));
        assert!(lines.iter().any(|l| l.contains("\"cmd\":\"mnemonic\"") && l.contains("\"ok\":true")), "{name}: the seeds of the story load: {lines:?}");
        for key in ["PRESS", "LEFT", "PRESS"] {
            let lines = say(&mut s, &format!("{{\"cmd\":\"button\",\"value\":\"{key}\"}}"));
            assert!(lines.iter().any(|l| l.contains("\"ok\":true")), "{name}: the seed is put away to the Home screen: {lines:?}");
        }
        let home = say(&mut s, "{\"cmd\":\"screen\"}");
        assert!(home.iter().any(|l| l.contains("\"screen\":\"MainMenuView\"")), "{name}: the story starts at Home: {home:?}");
    }
    steps.push(record(&mut s, None, 0, pictures, name));
    for (at, key) in story["keys"].as_array().expect("keys").iter().enumerate() {
        let key = key.as_str().expect("a key");
        let lines = say(&mut s, &format!("{{\"cmd\":\"button\",\"value\":\"{key}\"}}"));
        assert!(
            lines.iter().any(|l| l.contains("\"cmd\":\"button\"") && l.contains("\"ok\":true")),
            "{name}: key {} ({key}) is taken: {lines:?}", at + 1
        );
        steps.push(record(&mut s, Some(key), at + 1, pictures, name));
    }
    serde_json::json!({"name": name, "keys_played": story["keys"].as_array().map(|a| a.len()).unwrap_or(0), "steps": steps})
}

#[test]
fn every_story_of_the_frontend_is_played_to_its_last_key() {
    let out = std::env::var_os("SPECTE_STORY_OUT").map(std::path::PathBuf::from);
    if let Some(dir) = out.as_deref() {
        std::fs::create_dir_all(dir).expect("the folder of the recording");
    }
    let mut played = 0;
    for story in stories() {
        let recording = replay(&story, out.as_deref());
        played += recording["keys_played"].as_u64().unwrap_or(0);
        if let Some(dir) = out.as_deref() {
            let name = story["name"].as_str().unwrap();
            std::fs::write(dir.join(format!("{name}.json")), serde_json::to_string_pretty(&recording).unwrap()).expect("the recording written");
        }
    }
    assert!(played > 2000, "{played} keys played");
}

#[test]
fn no_step_of_any_story_says_what_was_typed_in_secret() {
    for story in stories() {
        let recording = replay(&story, None);
        for step in recording["steps"].as_array().unwrap() {
            let text = step.to_string();
            for secret in ["hunter", "abandon abandon"] {
                assert!(!text.contains(secret), "{}: {text}", story["name"]);
            }
        }
    }
}

#[test]
fn the_specter_frontend_refuses_the_keys_of_the_frontend_it_is_not() {
    let mut s = Session::new(specte_model::Model::with_crypto(
        specte_model::Spec::load(),
        "boot",
        BTreeMap::new(),
        Box::new(Still),
        Box::new(RealCrypto::new(Network::Regtest)),
    ));
    for story in stories() {
        for key in story["keys"].as_array().unwrap().iter().take(3) {
            let key = key.as_str().unwrap();
            let lines = say(&mut s, &format!("{{\"cmd\":\"button\",\"value\":\"{key}\"}}"));
            assert!(lines.iter().any(|l| l.contains("\"ok\":false")), "the Specter frontend takes no buttons: {lines:?}");
        }
    }
}
