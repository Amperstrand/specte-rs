//! The alert of an error (#194): its name for its title, its text for its message, the button
//! OK, and the way out. `Specter.handle_exception` (src/specter.py:125-154) shows one for an
//! error the legacy expects and another for any other error, and answers `setup`; the main loop
//! then runs the current menu again (src/specter.py:204-219): the init menu while no key is
//! loaded, the main menu, or the settings menu once one of its items is done, and the screens
//! that were up are gone.
//!
//! The state is the spec's (`error`, spec/flows/core.json): a row enters it with the name of the
//! error and its text in its `error`, and its rows out say where OK goes. The ways here are the
//! legacy simulator's own output, recorded on 2026-12-11 by
//! docs/research/experiments/2026-12-11-ledger-and-error-alert/record_errors.py: the same file
//! is replayed in the spec model by tools/specgen/test_errors.py. They are not a suite of
//! spec/stories: the Robot suites run every story on every executor, and only the legacy
//! simulator can be without a card (SPECTER_LEGACY_SD=absent), so the ways that need none are
//! replayed here with the variable of their setup.

use serde_json::{json, Value as J};
use specte_model::*;
use std::collections::BTreeMap;

const WAYS: &str = include_str!(
    "../../../docs/research/experiments/2026-12-11-ledger-and-error-alert/errors/recorded_ways.json"
);
const OK: &str = "OK";
const TRACEBACK: &str = "Something unexpected happened...\n\nTraceback (most recent call last):\n";

fn ways() -> Vec<J> {
    let doc: J = serde_json::from_str(WAYS).expect("recorded_ways.json is JSON");
    doc["ways"]
        .as_array()
        .expect("recorded_ways.json has `ways`")
        .clone()
}

fn vars_of(setup: &J) -> BTreeMap<String, Var> {
    let mut vars = BTreeMap::new();
    if let J::Object(m) = &setup["vars"] {
        for (k, v) in m {
            vars.insert(k.clone(), Var::from_json(v));
        }
    }
    vars
}

fn vars_with(entries: &[(&str, Var)]) -> BTreeMap<String, Var> {
    let mut vars = BTreeMap::new();
    vars.insert("network".into(), Var::Str("regtest".into()));
    for (k, v) in entries {
        vars.insert((*k).to_string(), v.clone());
    }
    vars
}

/// The buttons of a screen as a story compares them: the label as `normalize_label` has it
/// (a bare arrow stays, it is the button's whole name).
fn texts(snap: &Snapshot) -> Vec<String> {
    snap.buttons
        .iter()
        .map(|b| normalize_label(&b.text))
        .collect()
}

fn stack(model: &Model) -> Vec<&str> {
    model.stack.iter().map(String::as_str).collect()
}

fn act(model: &mut Model, step: &J) -> Result<Snapshot, String> {
    let s = |k: &str| step[k].as_str().unwrap_or("").to_string();
    match step["action"].as_str() {
        Some("pin") => model.act(&Action::Pin(s("value"))),
        Some("click") => model.act(&Action::Click(s("label"))),
        other => Err(format!("unknown action {other:?}")),
    }
}

const READ: [&str; 7] = [
    "screen",
    "title",
    "title_prefix",
    "note",
    "note_prefix",
    "message",
    "buttons",
];

/// One step against what the legacy sent after it. What a way's step can expect is what
/// `rust/model/tests/stories.rs` reads in a story's.
fn check(
    way: &str,
    i: usize,
    last: &Snapshot,
    expect: &J,
    spec: &Spec,
    failures: &mut Vec<String>,
) {
    macro_rules! fail {
        ($($arg:tt)*) => { failures.push(format!("{way} step {i}: {}", format!($($arg)*))); };
    }
    if let Some(screen) = expect["screen"].as_str() {
        if last.template != screen {
            fail!(
                "screen: expected {screen:?}, model shows {:?}",
                last.template
            );
        }
    }
    if let Some(title) = expect["title"].as_str() {
        if last.title != title {
            fail!("title: expected {title:?}, model shows {:?}", last.title);
        }
    }
    if let Some(prefix) = expect["title_prefix"].as_str() {
        if !last.title.trim_start().starts_with(prefix) {
            fail!(
                "title should start with {prefix:?}; model shows {:?}",
                last.title
            );
        }
    }
    if let Some(note) = expect["note"].as_str() {
        if last.note != note && !last.labels.iter().any(|l| l == note) {
            fail!("note: expected {note:?}, model shows {:?}", last.note);
        }
    }
    if let Some(prefix) = expect["note_prefix"].as_str() {
        let starts = |text: &str| text.trim_start().starts_with(prefix);
        if !starts(&last.note) && !last.labels.iter().any(|l| starts(l)) {
            fail!(
                "note should start with {prefix:?}; model shows {:?}",
                last.note
            );
        }
    }
    if let Some(msg) = expect["message"].as_str() {
        if last.message != msg {
            fail!("message: expected {msg:?}, model shows {:?}", last.message);
        }
    }
    if let Some(buttons) = expect["buttons"].as_array() {
        let have = texts(last);
        for b in buttons {
            let want = normalize_label(&alias(b.as_str().unwrap_or(""), spec));
            if !have.contains(&want) {
                fail!("button {b:?} missing; model buttons {have:?}");
            }
        }
    }
    // an expectation nothing reads would pass by never being looked at
    for (key, _) in expect.as_object().into_iter().flatten() {
        if !READ.contains(&key.as_str()) {
            fail!("nothing reads the expectation {key:?}");
        }
    }
}

/// The state the way is in on its alert: the spec has one state for the file of the card that
/// does not match (`alert.sd_no_files`, recorded before) and `error` for the rest.
fn alert_state(way: &str) -> &'static str {
    if way.starts_with("errors.sd_file_with_no_matching_file") {
        "alert.sd_no_files"
    } else {
        "error"
    }
}

/// Where the way ends once OK is tapped: the state, and the stack under it.
fn end_of(way: &str) -> (&'static str, Vec<&'static str>) {
    match way {
        "errors.mnemonic_saved_without_a_card_in_the_settings" => ("settings", vec!["menu.main"]),
        "errors.sd_file_without_a_key_without_a_card"
        | "errors.sd_file_with_no_matching_file_without_a_key" => ("menu.init", vec![]),
        // the tap the legacy refuses is no step: the way stops on the menu that has the button
        "errors.wallet_saved_without_a_card" => {
            ("wallet.export", vec!["menu.main", "wallets.list"])
        }
        _ => ("menu.main", vec![]),
    }
}

/// The step of the alert in a way, if it has one.
fn alert_step(way: &J) -> Option<usize> {
    way["steps"]
        .as_array()?
        .iter()
        .position(|st| st["expect"]["screen"] == "alert")
}

fn model_for(start: &str, vars: BTreeMap<String, Var>) -> Model {
    if matches!(vars.get("sd_absent"), Some(Var::Bool(true))) {
        let spec = Spec::load();
        let crypto: Box<dyn Crypto> = Box::new(VectorCrypto::new(&spec));
        Model::with_storage(
            spec,
            start,
            vars,
            Box::new(SystemClock),
            crypto,
            Box::new(AbsentCard::new()),
        )
    } else {
        Model::new(Spec::load(), start, vars)
    }
}

/// A model on the alert of an error, come from `from` by a tap on `button`, with `reads` set.
fn enter_error(from: &str, reads: &[(&str, Var)], button: &str) -> Model {
    let mut model = model_for(from, vars_with(reads));
    model
        .act(&Action::Click(button.into()))
        .unwrap_or_else(|e| panic!("{from}: {e}"));
    assert_eq!(
        model.state, "error",
        "the row into `error` is taken from {from}"
    );
    model
}

/// The rows of the compiled spec that take `button` on `from` into `error`.
fn rows_into_error<'a>(spec: &'a Spec, from: &str, button: &str) -> Vec<&'a Transition> {
    spec.transitions
        .iter()
        .filter(|t| {
            t.from == from
                && t.to.as_deref() == Some("error")
                && normalize_label(&alias(t.arg.as_deref().unwrap_or(""), spec))
                    == normalize_label(button)
        })
        .collect()
}

#[test]
fn every_recorded_way_replays_in_the_model() {
    let spec = Spec::load();
    let mut failures: Vec<String> = vec![];
    let mut with_an_alert = 0;
    for way in ways() {
        let id = way["id"].as_str().unwrap_or("");
        let mut model = model_for(
            way["setup"]["state"].as_str().unwrap_or("boot"),
            vars_of(&way["setup"]),
        );
        let alert = alert_step(&way);
        for (i, step) in way["steps"].as_array().into_iter().flatten().enumerate() {
            let last = match act(&mut model, step) {
                Ok(snap) => snap,
                Err(e) => {
                    failures.push(format!("{id} step {i}: {e}"));
                    break;
                }
            };
            if let Some(expect) = step.get("expect") {
                check(id, i, &last, expect, &spec, &mut failures);
            }
            if Some(i) == alert {
                with_an_alert += 1;
                if model.state != alert_state(id) {
                    failures.push(format!(
                        "{id}: the alert is in {:?}, the spec says {:?}",
                        model.state,
                        alert_state(id)
                    ));
                }
                if texts(&last) != vec![OK.to_string()] {
                    failures.push(format!(
                        "{id}: the alert shows {:?} for buttons, the legacy shows [OK]",
                        texts(&last)
                    ));
                }
                // the screens the tap came through are under the alert still: it is the way out that forgets them
                if stack(&model).is_empty() && !id.contains("sd_file") {
                    failures.push(format!(
                        "{id}: nothing under the alert, where the tap came through two menus"
                    ));
                }
            }
        }
        let (state, under) = end_of(id);
        if (model.state.as_str(), stack(&model)) != (state, under.clone()) {
            failures.push(format!("{id}: the way ends on {:?} with {:?} under it; the legacy leaves {state} with {under:?} under it",
                                  model.state, stack(&model)));
        }
    }
    assert_eq!(with_an_alert, 8, "eight of the ways come to an alert");
    assert!(
        failures.is_empty(),
        "{} step(s) failed:\n  - {}",
        failures.len(),
        failures.join("\n  - ")
    );
}

/// The text a row carries is what the legacy showed: the name of the error, `: `, its text.
#[test]
fn the_rows_carry_what_the_legacy_showed() {
    let spec = Spec::load();
    let mut failures: Vec<String> = vec![];
    let mut checked = 0;
    for way in ways() {
        let id = way["id"].as_str().unwrap_or("");
        let Some(alert) = alert_step(&way) else {
            continue;
        };
        if alert_state(id) != "error" {
            continue;
        }
        let mut model = model_for("boot", vars_of(&way["setup"]));
        let steps = way["steps"].as_array().expect("steps");
        for step in &steps[..alert] {
            act(&mut model, step).unwrap_or_else(|e| panic!("{id}: {e}"));
        }
        let from = model.state.clone();
        let button = steps[alert]["label"].as_str().unwrap_or("");
        let e = &steps[alert]["expect"];
        let shown = format!(
            "{}: {}",
            e["title"].as_str().unwrap_or(""),
            e["message"].as_str().unwrap_or("")
        );
        let rows = rows_into_error(&spec, &from, button);
        if rows.len() != 1 {
            failures.push(format!(
                "{id}: {} rows of `{from}` take `{button}` to `error`; one is expected",
                rows.len()
            ));
            continue;
        }
        if rows[0].error.as_deref() != Some(shown.as_str()) {
            failures.push(format!(
                "{id}: the row carries {:?}; the legacy showed {:?}",
                rows[0].error, shown
            ));
        }
        checked += 1;
    }
    assert_eq!(checked, 6, "six of the ways come to `error`");
    assert!(
        failures.is_empty(),
        "{}:\n  - {}",
        failures.len(),
        failures.join("\n  - ")
    );
}

/// Every row into `error` that a tap can take: the alert has the name of the error for its
/// title, its text for its message, and the one button OK.
#[test]
fn every_row_into_error_shows_the_name_the_text_and_ok() {
    // (the screen the row starts from, what it reads, the button, the text of the error:
    //  None where it is the traceback of the legacy, kept in the row and in the recording)
    let rows: &[(&str, &[(&str, Var)], &str, &str, Option<&str>)] = &[
        (
            "xpub.show",
            &[
                ("sd_absent", Var::Bool(true)),
                ("mnemonic_loaded", Var::Bool(true)),
            ],
            "\u{F0C7} Save to SD",
            "Error!",
            None,
        ),
        (
            "xpubs.save_format",
            &[
                ("sd_absent", Var::Bool(true)),
                ("mnemonic_loaded", Var::Bool(true)),
                ("xpubs.export", Var::Str("account".into())),
            ],
            "Specter-DIY (plaintext)",
            "Application error",
            Some("Please insert SD card"),
        ),
        (
            "mnemonic.export",
            &[
                ("sd_absent", Var::Bool(true)),
                ("mnemonic_loaded", Var::Bool(true)),
            ],
            "Save to SD card (plaintext)",
            "Keystore error",
            Some("SD card is not present"),
        ),
        (
            "menu.main",
            &[
                ("sd_absent", Var::Bool(true)),
                ("mnemonic_loaded", Var::Bool(true)),
            ],
            "Open SD card file",
            "Host error",
            Some("SD card is not inserted"),
        ),
        (
            "import.source",
            &[("sd_absent", Var::Bool(true))],
            "Open SD card file",
            "Host error",
            Some("SD card is not inserted"),
        ),
        (
            "storage.flash",
            &[("mnemonic_loaded", Var::Bool(false))],
            "Save key",
            "Keystore error",
            Some("Recovery phrase is not loaded"),
        ),
        // the legacy keeps this button inactive without a card and a tap does nothing (recorded
        // 2026-12-11, see the way `errors.wallet_saved_without_a_card`): the model takes the tap.
        // That is a finding of its own, not what is held here
        (
            "wallet.export",
            &[
                ("sd_absent", Var::Bool(true)),
                ("mnemonic_loaded", Var::Bool(true)),
            ],
            "Save to SD card",
            "Wallet error",
            Some("SD card is not present"),
        ),
    ];
    let spec = Spec::load();
    for (from, reads, button, name, text) in rows {
        let found = rows_into_error(&spec, from, button);
        let [row] = found.as_slice() else {
            panic!(
                "{from}: {} rows take `{button}` to `error`; one is expected",
                found.len()
            );
        };
        let model = enter_error(from, reads, button);
        let snap = model.snapshot();
        assert_eq!(snap.template, "alert", "{from}");
        assert_eq!(
            snap.title, *name,
            "{from}: the name of the error is the title"
        );
        assert_eq!(
            texts(&snap),
            vec![OK.to_string()],
            "{from}: OK for its one button, and no Back"
        );
        let (row_name, row_text) = row
            .error
            .as_deref()
            .unwrap_or("")
            .split_once(": ")
            .unwrap_or(("", ""));
        assert_eq!(
            (row_name, snap.message.as_str()),
            (*name, row_text),
            "{from}: the model shows the name and the text the row carries"
        );
        match *text {
            Some(text) => assert_eq!(row_text, text, "{from}: the text of the error"),
            None => assert!(
                row_text.starts_with(TRACEBACK),
                "{from}: the traceback of the legacy"
            ),
        }
        assert!(
            !model.spec.states.contains_key("dyn.error"),
            "{from}: the alert is the state `error` of the spec"
        );
    }
    // no row into `error` comes without a name and a text
    let into: Vec<&Transition> = spec
        .transitions
        .iter()
        .filter(|t| t.to.as_deref() == Some("error"))
        .collect();
    assert!(into.len() > rows.len(), "{} rows into `error`", into.len());
    for t in &into {
        assert!(
            t.error.as_deref().unwrap_or("").contains(": "),
            "`{}` carries {:?}: the name of the error, `: `, its text",
            t.from,
            t.error
        );
    }
}

/// Where OK goes, from what the main loop looks at: a key or none, and which menu is the
/// current one. Whatever was under is gone.
#[test]
fn ok_goes_where_the_main_loop_goes() {
    // no key: the init menu
    let mut model = enter_error(
        "storage.flash",
        &[("mnemonic_loaded", Var::Bool(false))],
        "Save key",
    );
    model.stack = vec!["settings".into(), "storage.flash".into()];
    let snap = model
        .act(&Action::Click(OK.into()))
        .expect("OK on the alert");
    assert_eq!(
        (model.state.as_str(), stack(&model).is_empty()),
        ("menu.init", true)
    );
    assert_eq!(
        (snap.template.as_str(), snap.title.as_str()),
        ("menu", "What do you want to do?")
    );

    // a key, and the main menu the current one: the main menu, with nothing under it
    let mut model = enter_error(
        "mnemonic.export",
        &[
            ("sd_absent", Var::Bool(true)),
            ("mnemonic_loaded", Var::Bool(true)),
        ],
        "Save to SD card (plaintext)",
    );
    model.stack = vec!["menu.main".into(), "settings".into()];
    let snap = model
        .act(&Action::Click(OK.into()))
        .expect("OK on the alert");
    assert_eq!(
        (model.state.as_str(), stack(&model).is_empty()),
        ("menu.main", true)
    );
    assert_eq!(
        (snap.template.as_str(), snap.title.as_str()),
        ("menu", "What do you want to do?")
    );

    // a key, and the settings menu the current one (one of its items is done): the settings menu, over the main menu
    let mut model = enter_error(
        "mnemonic.export",
        &[
            ("sd_absent", Var::Bool(true)),
            ("mnemonic_loaded", Var::Bool(true)),
            ("settings.is_current", Var::Bool(true)),
        ],
        "Save to SD card (plaintext)",
    );
    model.stack = vec!["menu.main".into(), "settings".into()];
    let snap = model
        .act(&Action::Click(OK.into()))
        .expect("OK on the alert");
    assert_eq!(
        (model.state.as_str(), stack(&model)),
        ("settings", vec!["menu.main"])
    );
    assert_eq!(snap.template, "menu");
}

/// The rule, read from the compiled spec: a row added later is judged with the others.
#[test]
fn the_state_and_its_rows_in_the_spec() {
    let spec = Spec::load();
    let st = &spec.states["error"];
    assert_eq!(st.screen.as_deref(), Some("alert"));
    assert_eq!(
        (st.title.as_deref(), st.message.as_deref()),
        (Some("{{error_title}}"), Some("{{error_message}}"))
    );
    assert_eq!(st.buttons, vec![OK]);
    assert!(!spec.states.contains_key("dyn.error"));
    let out: Vec<&Transition> = spec
        .transitions
        .iter()
        .filter(|t| t.from == "error")
        .collect();
    assert_eq!(
        out.iter().map(|t| t.when.clone()).collect::<Vec<_>>(),
        vec![
            Some(json!(["not", ["var", "mnemonic_loaded"]])),
            Some(json!([
                "and",
                ["var", "mnemonic_loaded"],
                ["not", ["var", "settings.is_current"]]
            ])),
            Some(json!([
                "and",
                ["var", "mnemonic_loaded"],
                ["var", "settings.is_current"]
            ])),
        ]
    );
    assert_eq!(
        out.iter().map(|t| t.arg.as_deref()).collect::<Vec<_>>(),
        vec![Some(OK); 3]
    );
    assert_eq!(
        out.iter()
            .map(|t| (t.to.as_deref(), t.push.as_deref()))
            .collect::<Vec<_>>(),
        vec![
            (Some("menu.init"), None),
            (Some("menu.main"), None),
            (Some("settings"), Some("menu.main"))
        ]
    );
    for t in &out {
        assert!(
            t.set.iter().any(|op| op["op"] == "clear_stack"),
            "{}: the screens that were up are gone",
            t.to.as_deref().unwrap_or("")
        );
    }
}
