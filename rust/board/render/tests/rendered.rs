//! `port/rendered.json`: what the panel draws of every template of the spec, read from the code
//! that draws. The test [`write_the_file`] writes it (through `tools/rendered.py --write`); the
//! tools read it (`tools/status.py`, `tools/gen_port_map.py`, `tools/legacy_map.py`,
//! `tools/supervisor.py`), so no list of widget types is kept by hand anywhere.
//!
//! Where the reading is taken: in the one `match` that gives every widget of a template its
//! place in the view model (`specte_model::widget_trace`: an entry by arm), and here in the
//! pixels: every kind of the view model the builder fills, the panel draws
//! ([`the_panel_draws_every_kind_the_builder_fills`]).
//!
//! Over every state of the spec, with a model holding only the spec's default variables, a
//! widget of a template gets one of three verdicts:
//! - drawn: an arm of the builder handles it (the arm is there, whatever the state holds);
//! - unhandled: a state reaches it and no arm draws it. These are the pending widget types of
//!   a template: the ones a template is not fully drawn for;
//! - unreached: no state of the spec reaches it with its default variables: a template no state
//!   shows (`menu`, `mnemonic`), or the rows after a code without a payload, where the builder
//!   stops. Nothing is said of whether the panel should draw these.
//!
//! A label row of another role than title, note and message, that no state draws, is a row not
//! drawn: the builder draws such a row once the model holds a text of its role. A row among the
//! unreached widgets counts here too, since no state reached it to give it a text.

use std::collections::{BTreeMap, BTreeSet};

use embedded_graphics::geometry::Size;
use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use specte_model::{widget_trace, Model, ScreenWidgets, Spec, Var};
use specte_render::{draw, Canvas};

const FILE: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/../../../port/rendered.json");
const W: u32 = 480;
const H: u32 = 800;
/// the roles of a label whose text is the state's own
const STATE_ROLES: [&str; 3] = ["title", "note", "message"];
/// the kinds of the view model, in the order `specte_render::draw` draws them. A tenth kind is
/// written here at the same time as in `draw`, or [`alone`] cannot hand it to the panel.
const KINDS: [&str; 9] = [
    "labels", "pages", "qrs", "switches", "areas", "keys", "arcs", "mboxes", "buttons",
];

/// What the states of the spec said of one template, by the rank of the widget.
#[derive(Default)]
struct Seen {
    drawn: BTreeSet<usize>,
    unhandled: BTreeSet<usize>,
    /// the labels the model gave their text in some state
    text: BTreeSet<usize>,
}

/// Every state of the spec walked once: its screen, what the builder said of the widgets of its
/// template, and the kinds the menus draw of themselves.
struct Walk {
    screens: Vec<(String, ScreenWidgets)>,
    seen: BTreeMap<String, Seen>,
    menu_kinds: BTreeSet<String>,
}

fn walk() -> Walk {
    let mut walk = Walk {
        screens: Vec::new(),
        seen: BTreeMap::new(),
        menu_kinds: BTreeSet::new(),
    };
    for state in Spec::load().states.keys() {
        let model = Model::new(Spec::load(), state, BTreeMap::new());
        let snap = model.snapshot();
        let (vm, trace) = widget_trace(&model.spec, &model, &snap);
        walk.screens.push((state.clone(), vm));
        let by = walk.seen.entry(snap.template.clone()).or_default();
        for t in trace {
            if t.index == usize::MAX {
                walk.menu_kinds.insert(t.kind);
                continue;
            }
            if t.handled {
                by.drawn.insert(t.index);
            } else {
                by.unhandled.insert(t.index);
            }
            if t.kind == "label" && t.text {
                by.text.insert(t.index);
            }
        }
    }
    walk
}

fn text_of(w: &serde_json::Value, key: &str) -> String {
    w[key].as_str().unwrap_or("").to_string()
}

/// The reading: what the panel draws of every template of the spec.
fn reading() -> serde_json::Value {
    let spec = Spec::load();
    let walk = walk();
    let (mut all_types, mut drawn_types, mut templates) =
        (BTreeSet::new(), BTreeSet::new(), serde_json::Map::new());
    for (tid, t) in &spec.templates {
        let widgets: Vec<serde_json::Value> = t["widgets"].as_array().cloned().unwrap_or_default();
        let none = Seen::default();
        let s = walk.seen.get(tid).unwrap_or(&none);
        let (mut types, mut drawn, mut left) = (BTreeSet::new(), BTreeSet::new(), BTreeSet::new());
        let (mut unhandled, mut unreached, mut rows) = (Vec::new(), Vec::new(), Vec::new());
        for (i, w) in widgets.iter().enumerate() {
            let (kind, role) = (text_of(w, "type"), text_of(w, "role"));
            let named = format!("{i}:{kind}:{role}");
            types.insert(kind.clone());
            if s.drawn.contains(&i) {
                drawn.insert(kind.clone());
            }
            if s.unhandled.contains(&i) {
                left.insert(kind.clone());
                unhandled.push(named.clone());
            }
            if !s.drawn.contains(&i) && !s.unhandled.contains(&i) {
                unreached.push(named);
            }
            let another_role = kind == "label" && !STATE_ROLES.contains(&role.as_str());
            if another_role && w["repeat"].is_null() && !s.text.contains(&i) {
                rows.push(serde_json::json!({"role": role, "text": text_of(w, "text")}));
            }
        }
        // a kind an arm draws somewhere on the template is drawn, though another of its widgets is left
        let pending: Vec<String> = left.difference(&drawn).cloned().collect();
        let rendered = pending.is_empty();
        templates.insert(
            tid.clone(),
            serde_json::json!({
                "widget_types": types, "drawn": drawn, "pending": pending, "rendered": rendered,
                "unhandled": unhandled, "unreached": unreached, "rows_not_drawn": rows,
            }),
        );
        all_types.extend(types.iter().cloned());
        drawn_types.extend(drawn.iter().cloned());
    }
    serde_json::json!({
        "$comment": "Generated by the test `rendered` of specte-render (tools/rendered.py --write); do not edit. \
                     What the panel draws of every template of the spec, read from the code that draws: \
                     per template the widget types it holds, those an arm of the builder draws, those left \
                     pending (rendered is false then), the widgets no state of the spec reaches, and the \
                     label rows no state gives their text.",
        "widget_types": all_types,
        "drawn": drawn_types,
        "menu_kinds": walk.menu_kinds,
        "templates": templates,
    })
}

fn render(reading: &serde_json::Value) -> String {
    let mut text = serde_json::to_string_pretty(reading).expect("the reading is JSON");
    text.push('\n');
    text
}

fn committed() -> String {
    std::fs::read_to_string(FILE).unwrap_or_else(|e| {
        panic!("{FILE} cannot be read ({e}): `tools/rendered.py --write` writes it")
    })
}

/// The first line the two texts disagree on.
fn first_difference(fresh: &str, committed: &str) -> String {
    let line = |text: &str, i: usize| text.lines().nth(i).unwrap_or("<no line>").to_string();
    (0..fresh.lines().count().max(committed.lines().count()))
        .map(|i| (i + 1, line(committed, i), line(fresh, i)))
        .find(|(_, a, b)| a != b)
        .map(|(n, a, b)| format!("line {n}:\n  the file:  {a}\n  the panel: {b}"))
        .unwrap_or_else(|| "the texts differ outside their lines".to_string())
}

#[test]
fn the_file_says_what_the_panel_draws() {
    let fresh = render(&reading());
    let committed = committed();
    let parsed = |text: &str| serde_json::from_str::<serde_json::Value>(text).ok();
    let same = matches!((parsed(&fresh), parsed(&committed)), (Some(a), Some(b)) if a == b);
    assert!(
        same,
        "port/rendered.json is not what the panel draws now ({}).\nRewrite it: `tools/rendered.py --write`",
        first_difference(&fresh, &committed),
    );
}

/// Writes `port/rendered.json`: `cargo test -p specte-render --test rendered -- --ignored write_the_file`.
#[test]
#[ignore]
fn write_the_file() {
    std::fs::write(FILE, render(&reading())).expect("port/rendered.json is written");
    eprintln!("wrote {FILE}");
}

fn pixels(vm: &ScreenWidgets) -> Vec<Rgb888> {
    let mut pixels = vec![Rgb888::BLACK; (W * H) as usize];
    draw(&mut Canvas::new(&mut pixels, Size::new(W, H)).unwrap(), vm);
    pixels
}

/// The screen with one kind of its widgets alone (`None`: none of them), on the same background.
fn alone(vm: &ScreenWidgets, kind: Option<usize>) -> ScreenWidgets {
    let some = |k: usize| kind == Some(k);
    ScreenWidgets {
        template: vm.template.clone(),
        background: vm.background.clone(),
        topbar: vm.topbar.clone(),
        labels: if some(0) { vm.labels.clone() } else { vec![] },
        pages: if some(1) { vm.pages.clone() } else { vec![] },
        qrs: if some(2) { vm.qrs.clone() } else { vec![] },
        switches: if some(3) { vm.switches.clone() } else { vec![] },
        areas: if some(4) { vm.areas.clone() } else { vec![] },
        keys: if some(5) { vm.keys.clone() } else { vec![] },
        arcs: if some(6) { vm.arcs.clone() } else { vec![] },
        mboxes: if some(7) { vm.mboxes.clone() } else { vec![] },
        buttons: if some(8) { vm.buttons.clone() } else { vec![] },
        hold: None,
    }
}

/// Screens a wallet has fed, for the kinds no state fills with the spec's default variables:
/// what a wallet puts in the model before the state is shown (as the tests of `screens.rs` do).
fn fed_screens() -> Vec<(String, ScreenWidgets)> {
    let lines: Vec<String> = (0..29)
        .map(|at| format!("{at}: 0.10000000 tBTC to"))
        .collect();
    let address = BTreeMap::from([(
        "address".to_string(),
        Var::Str("bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk".into()),
    )]);
    let page = BTreeMap::from([
        ("page lines".to_string(), Var::List(lines)),
        ("page2 lines".to_string(), Var::List(Vec::new())),
    ]);
    // the buffer a text area of a template without a buffer of its own reads
    let typed = BTreeMap::from([("account_input".to_string(), Var::Str("m/84h/0h/0h".into()))]);
    vec![
        ("wallet.address", address),
        ("tx.confirm", page),
        ("derivation.input", typed),
    ]
    .into_iter()
    .map(|(state, vars)| {
        let model = Model::new(Spec::load(), state, vars);
        let (vm, _) = widget_trace(&model.spec, &model, &model.snapshot());
        (state.to_string(), vm)
    })
    .collect()
}

/// Every kind of the view model is drawn by the panel on some screen: each kind alone must
/// change a pixel against the bare background of the screen it stands on. An item a kind holds
/// may draw nothing of itself (a text area nothing was typed in), so the check is by kind, and
/// it fails when a kind is on no screen here: then it says nothing of that kind.
#[test]
fn the_panel_draws_every_kind_the_builder_fills() {
    let mut drawn_on: Vec<Option<String>> = vec![None; KINDS.len()];
    for (state, vm) in walk().screens.into_iter().chain(fed_screens()) {
        let bare = alone(&vm, None);
        let nothing = pixels(&bare);
        for kind in 0..KINDS.len() {
            if drawn_on[kind].is_some() {
                continue;
            }
            let one = alone(&vm, Some(kind));
            if one != bare && pixels(&one) != nothing {
                drawn_on[kind] = Some(state.clone());
            }
        }
    }
    for (kind, on) in drawn_on.iter().enumerate() {
        assert!(
            on.is_some(),
            "`{}` stands on no screen of this test: the panel is not checked for it. Give the test a screen that fills it",
            KINDS[kind]
        );
    }
}

/// No two buttons of a screen share a pixel: over every state of the spec with its default
/// variables, and the screens fed above. The panel draws the buttons in the order of their
/// list, so where two boxes overlap the one drawn last lies over the other along their common
/// edge, and a tap there lands on it, whatever the person reads under that edge (specte-rs
/// #584 on the screen of a wallet: `Close` over `Settings`; #608 on the menu of the master
/// public keys: `Export multiple accounts` over `Back`, cut by its page since). The box of a
/// button runs from its corner up to, not including, its far edge.
#[test]
fn no_two_buttons_of_a_screen_share_a_pixel() {
    let mut over = Vec::new();
    for (state, vm) in walk().screens.into_iter().chain(fed_screens()) {
        for (i, a) in vm.buttons.iter().enumerate() {
            for b in &vm.buttons[i + 1..] {
                if a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h {
                    over.push(format!(
                        "{state}: `{}` [{}, {}, {}, {}] over `{}` [{}, {}, {}, {}]",
                        a.text, a.x, a.y, a.w, a.h, b.text, b.x, b.y, b.w, b.h
                    ));
                }
            }
        }
    }
    assert!(
        over.is_empty(),
        "buttons drawn one over the other:\n{}",
        over.join("\n")
    );
}
