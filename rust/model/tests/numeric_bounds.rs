//! The bound of the legacy at 2^31 on its numeric screens (#197), and where it raises: one
//! account on Done of the screen of the number (src/apps/xpubs/xpubs.py:94-95), a range on
//! "Select a format", by either format and by Back (:170-173), an index of BIP-85 before a
//! derivation is shown (src/apps/bip85.py:100, :107-108, :146, :150, :166-167). A number is
//! read as what was typed, never cut to what fits: 2^31 is refused, and so is everything
//! above it.
//!
//! The stories `xpubs.account_too_large`, `xpubs.range_too_large` and
//! `bip85.index_too_large` (spec/stories/legacy_v1.json) hold the paths recorded on the
//! legacy simulator. The tests here walk the bound itself on every screen, one below it and
//! three above, with a card of their own behind the model to see that nothing is written.
//! `tools/specgen/test_numeric_bounds.py` walks the same table through the spec model.

use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};

use serde_json::Value as J;
use specte_model::*;

const OK: &str = "\u{F00C}";
const BACK: &str = "\u{F053} Back";
/// The first number the legacy refuses: `0x80000000` (xpubs.py:94, :172), the
/// `HARDENED_INDEX` to embit (bip85.py:21).
const TOO_LARGE: i64 = 2147483648;
/// The last number below the bound.
const LAST_TAKEN: &str = "2147483647";
/// Three entries above the bound: the bound itself, one that would lose its 33rd bit to a
/// cut to 32 bits, and one too large for the model to hold.
const REFUSED: [&str; 3] = ["2147483648", "4294967297", "99999999999999999999"];

/// What the card of the test holds and was asked for.
#[derive(Default)]
struct Held {
    card: MemoryCard,
    /// The name of every file the model asked the card to write.
    writes: Vec<String>,
}

/// The memory card of the crate behind a handle the test keeps.
#[derive(Clone, Default)]
struct Told(Arc<Mutex<Held>>);

impl Told {
    fn writes(&self) -> Vec<String> {
        self.0.lock().expect("the card").writes.clone()
    }
    fn names(&self) -> Vec<String> {
        self.0
            .lock()
            .expect("the card")
            .card
            .list()
            .expect("listed")
            .into_iter()
            .map(|entry| entry.name)
            .collect()
    }
}

impl Storage for Told {
    fn present(&mut self) -> bool {
        self.0.lock().expect("the card").card.present()
    }
    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        self.0.lock().expect("the card").card.list()
    }
    fn list_dir(&mut self, path: &str) -> Result<Vec<Entry>, StorageError> {
        self.0.lock().expect("the card").card.list_dir(path)
    }
    fn exists(&mut self, name: &str) -> Result<bool, StorageError> {
        self.0.lock().expect("the card").card.exists(name)
    }
    fn read(&mut self, name: &str) -> Result<Vec<u8>, StorageError> {
        self.0.lock().expect("the card").card.read(name)
    }
    fn write(&mut self, name: &str, data: &[u8]) -> Result<(), StorageError> {
        let mut held = self.0.lock().expect("the card");
        held.writes.push(name.to_string());
        held.card.write(name, data)
    }
    fn remove(&mut self, name: &str) -> Result<(), StorageError> {
        self.0.lock().expect("the card").card.remove(name)
    }
    fn fallbacks(&self) -> Vec<Fallback> {
        self.0.lock().expect("the card").card.fallbacks()
    }
}

struct Fixed;
impl Clock for Fixed {
    fn now_ns(&mut self) -> u64 {
        1
    }
}

/// A fresh device with the recorded answers and the card of the test.
fn device() -> (Model, Told) {
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    let crypto: Box<dyn Crypto> = Box::new(VectorCrypto::new(&Spec::load()));
    let card = Told::default();
    let model = Model::with_storage(
        Spec::load(),
        "boot",
        vars,
        Box::new(Fixed),
        crypto,
        Box::new(card.clone()),
    );
    (model, card)
}

fn click(model: &mut Model, label: &str) -> Snapshot {
    model
        .act(&Action::Click(label.to_string()))
        .unwrap_or_else(|refused| panic!("{label} was refused: {refused}"))
}

/// The digits of an entry typed on the numeric screen. Nothing, for an empty entry.
fn type_entry(model: &mut Model, entry: &str) {
    for digit in entry.chars() {
        model
            .act(&Action::Digits(digit.to_string()))
            .expect("a digit");
    }
}

/// The key of Done on a numeric screen. The model shows one screen for it.
fn done(model: &mut Model) {
    model
        .act(&Action::Key(OK.to_string()))
        .expect("the key of the entry");
}

/// An entry typed on a numeric screen, then its key of Done.
fn enter(model: &mut Model, entry: &str) {
    type_entry(model, entry);
    done(model);
}

/// The device with its key, on the main menu.
fn to_main_menu(model: &mut Model) {
    model.act(&Action::Pin("1234".into())).expect("the PIN");
    model
        .act(&Action::Pin("1234".into()))
        .expect("the PIN again");
    click(model, "Generate new key");
    click(model, "\u{F00C} Done");
    assert_eq!(model.state, "menu.main");
}

/// A fresh device with its key, on the numeric screen that `way` leads to from the main menu.
fn on_numeric_screen(way: &[&str], screen: &str) -> (Model, Told) {
    let (mut model, held) = device();
    to_main_menu(&mut model);
    for label in way {
        click(&mut model, label);
    }
    assert_eq!(model.state, screen);
    (model, held)
}

/// What an alert shows: its title, its message and the text of its buttons.
fn alert(shown: &Snapshot) -> (&str, &str, Vec<&str>) {
    (
        shown.title.as_str(),
        shown.message.as_str(),
        shown.buttons.iter().map(|b| b.text.as_str()).collect(),
    )
}

/// The alert of an account too large, as the legacy shows it.
fn too_large(shown: &Snapshot) -> (&str, &str, Vec<&str>) {
    assert_eq!(
        alert(shown),
        ("Application error", "Account number too large", vec!["OK"])
    );
    alert(shown)
}

/// Done was pressed with `at` screens in the trace: the alert `state` is the one screen
/// that follows, so nothing was shown in between.
fn shown_right_after_done(model: &Model, at: usize, state: &str) {
    assert_eq!(
        model.trace.len(),
        at + 1,
        "the alert is the screen that follows Done, and nothing was shown in between"
    );
    assert_eq!(model.trace[at].state, state);
    assert_eq!(model.state, state);
}

#[test]
fn an_account_from_2_to_the_31_on_is_refused_right_after_done() {
    // the last account below the bound is taken
    let (mut model, _) = on_numeric_screen(
        &["Master public keys", "Change account number"],
        "numeric.account",
    );
    enter(&mut model, LAST_TAKEN);
    assert_eq!(model.state, "xpubs.menu");
    assert_eq!(model.snapshot().note, "Current account number: 2147483647");

    for entry in REFUSED {
        let (mut model, held) = on_numeric_screen(
            &["Master public keys", "Change account number"],
            "numeric.account",
        );
        type_entry(&mut model, entry);
        let at = model.trace.len();
        done(&mut model);
        shown_right_after_done(&model, at, "alert.account_too_large");
        too_large(&model.snapshot());
        assert!(held.writes().is_empty(), "{entry}: nothing is written");
        // OK returns to the main menu, and the account is the one of a device that never
        // changed it: the menu of the keys opens without the alert
        click(&mut model, "OK");
        assert_eq!(model.state, "menu.main");
        click(&mut model, "Master public keys");
        assert_eq!(
            model.state, "xpubs.menu",
            "{entry}: no alert on the menu of the keys"
        );
        assert_eq!(model.snapshot().note, "Current account number: 0");
    }
}

#[test]
fn a_range_is_refused_on_select_a_format_by_either_format_and_by_back() {
    // the two screens of the range raise nothing: the refusal comes on "Select a format",
    // whichever account is too large and in whatever order they were typed
    let too = TOO_LARGE.to_string();
    for (from, to, choice) in [
        ("", too.as_str(), "Cold Card (json)"),
        ("", too.as_str(), "Specter-DIY (plaintext)"),
        ("", too.as_str(), BACK),
        (too.as_str(), "", BACK),
        (too.as_str(), LAST_TAKEN, "Cold Card (json)"),
        (LAST_TAKEN, "4294967297", "Specter-DIY (plaintext)"),
        ("4294967297", "1", "Cold Card (json)"),
        ("99999999999999999999", "1", "Specter-DIY (plaintext)"),
        ("1", "99999999999999999999", BACK),
    ] {
        let (mut model, held) = on_numeric_screen(
            &["Master public keys", "Export multiple accounts"],
            "numeric.account_start",
        );
        enter(&mut model, from);
        assert_eq!(
            model.state, "numeric.account_end",
            "{from}: the START account raises nothing"
        );
        enter(&mut model, to);
        assert_eq!(
            model.state, "xpubs.save_format",
            "{from} to {to}: the END account raises nothing"
        );
        let shown = click(&mut model, choice);
        assert_eq!(
            model.state, "alert.account_too_large",
            "{from} to {to}, {choice}"
        );
        too_large(&shown);
        assert!(
            held.writes().is_empty(),
            "{from} to {to}, {choice}: nothing is written"
        );
        click(&mut model, "OK");
        assert_eq!(model.state, "menu.main");
    }

    // the last range below the bound is not refused as too large: it is walked from its
    // first account
    let (mut model, held) = on_numeric_screen(
        &["Master public keys", "Export multiple accounts"],
        "numeric.account_start",
    );
    enter(&mut model, "0");
    enter(&mut model, LAST_TAKEN);
    click(&mut model, "Cold Card (json)");
    assert_ne!(model.state, "alert.account_too_large");
    assert_eq!(
        held.names().first().map(String::as_str),
        Some("ckcc-73c5da0a-0-all.json")
    );

    // the accounts of a range are not those of the export of one account: after a range
    // that was refused, the keys of the account of the device are saved
    let (mut model, held) = on_numeric_screen(
        &["Master public keys", "Export multiple accounts"],
        "numeric.account_start",
    );
    enter(&mut model, too.as_str());
    enter(&mut model, "");
    click(&mut model, BACK);
    assert_eq!(model.state, "alert.account_too_large");
    click(&mut model, "OK");
    assert_eq!(model.state, "menu.main");
    click(&mut model, "Master public keys");
    click(&mut model, "Export all keys for this account");
    assert_eq!(model.state, "xpubs.save_format");
    click(&mut model, "Cold Card (json)");
    assert_ne!(
        model.state, "alert.account_too_large",
        "the export of one account reads neither account of the range"
    );
    assert_eq!(held.names(), vec!["ckcc-73c5da0a-0-all.json".to_string()]);
}

#[test]
fn an_index_of_bip85_from_2_to_the_31_on_is_refused_for_every_entry() {
    // (the entry of the menu, where an index below the bound lands)
    for (entry, derived) in [
        ("12-word mnemonic", "bip85.mnemonic"),
        ("18-word mnemonic", "bip85.mnemonic"),
        ("24-word mnemonic", "bip85.mnemonic"),
        ("WIF key (single private key)", "bip85.wif"),
        ("Master private key (xprv)", "bip85.xprv"),
        ("Raw entropy (16-64 bytes)", "bip85.entropy"),
    ] {
        let way = ["Deterministic derivation (BIP-85)", entry];
        let asks_bytes = derived == "bip85.entropy";

        // the last index below the bound is derived
        let (mut model, _) = on_numeric_screen(&way, "numeric.bip85_index");
        enter(&mut model, LAST_TAKEN);
        if asks_bytes {
            assert_eq!(model.state, "numeric.bip85_bytes");
            enter(&mut model, "");
        }
        assert_eq!(
            model.state, derived,
            "{entry}: the last index below the bound is derived"
        );

        for index in REFUSED {
            let (mut model, held) = on_numeric_screen(&way, "numeric.bip85_index");
            type_entry(&mut model, index);
            let at = model.trace.len();
            done(&mut model);
            if asks_bytes {
                // the legacy asks the count of bytes before it derives (bip85.py:152-162)
                assert_eq!(model.trace.len(), at + 1);
                assert_eq!(model.state, "numeric.bip85_bytes", "{entry}, {index}");
                let at = model.trace.len();
                done(&mut model);
                shown_right_after_done(&model, at, "alert.bip85_index");
            } else {
                shown_right_after_done(&model, at, "alert.bip85_index");
            }
            let shown = model.snapshot();
            let (title, _, buttons) = alert(&shown);
            assert_eq!((title, buttons), ("Error!", vec!["OK"]), "{entry}, {index}");
            assert!(
                held.writes().is_empty(),
                "{entry}, {index}: nothing is written"
            );
            click(&mut model, "OK");
            assert_eq!(model.state, "menu.main");
        }
    }

    // the count of bytes is checked first, as the app checks it first (bip85.py:163-165):
    // with an index too large and a count outside 16 to 64, the alert is the one of the count
    let (mut model, _) = on_numeric_screen(
        &[
            "Deterministic derivation (BIP-85)",
            "Raw entropy (16-64 bytes)",
        ],
        "numeric.bip85_index",
    );
    enter(&mut model, "2147483648");
    assert_eq!(
        model.state, "numeric.bip85_bytes",
        "the index is not refused before the count was asked"
    );
    enter(&mut model, "15");
    assert_eq!(model.state, "alert.bip85_bytes");
    assert_eq!(
        alert(&model.snapshot()),
        (
            "Application error",
            "Only 16-64 bytes can be generated with BIP-85",
            vec!["OK"]
        )
    );
    click(&mut model, "OK");
    assert_eq!(model.state, "menu.main");
}

#[test]
fn the_entry_of_the_index_is_emptied_on_the_way_to_the_count_of_bytes() {
    // A count typed on the second screen is the count, never the index typed on the first
    // one before it: the screen of the count starts empty, as the NumericScreen of the
    // legacy does (bip85.py:153-157). With the digits kept, 1 then 32 would be 132 bytes
    for (index, count, lands) in [
        ("", "32", "bip85.entropy"),
        ("1", "16", "bip85.entropy"),
        ("1", "32", "bip85.entropy"),
        ("1", "64", "bip85.entropy"),
        ("1", "65", "alert.bip85_bytes"),
        ("1", "15", "alert.bip85_bytes"),
    ] {
        let (mut model, _) = on_numeric_screen(
            &[
                "Deterministic derivation (BIP-85)",
                "Raw entropy (16-64 bytes)",
            ],
            "numeric.bip85_index",
        );
        enter(&mut model, index);
        assert_eq!(model.state, "numeric.bip85_bytes");
        enter(&mut model, count);
        assert_eq!(model.state, lands, "{index} then {count}");
        if lands == "bip85.entropy" {
            let shown = model.snapshot();
            assert_eq!(
                (shown.title.as_str(), shown.note.as_str()),
                (
                    format!("Derived {count}-byte entropy").as_str(),
                    format!("index: {}", if index.is_empty() { "0" } else { index }).as_str()
                )
            );
        }
    }
}

#[test]
fn the_bound_is_read_from_what_was_typed_never_from_a_cut_of_it() {
    // what the model reads: digits only, and an entry too large to hold is the largest it
    // holds (still above the bound), not zero
    assert_eq!(typed_number(""), None);
    assert_eq!(typed_number("2147483647"), Some(2147483647));
    assert_eq!(typed_number("2147483648"), Some(TOO_LARGE));
    assert_eq!(typed_number("4294967297"), Some(4294967297));
    assert_eq!(typed_number("99999999999999999999"), Some(i64::MAX));

    // every row to the two alerts has a guard, and it says no one below the bound and yes
    // at the bound and above it, for the number its screen takes
    let spec = Spec::load();
    let rows: Vec<&Transition> = spec
        .transitions
        .iter()
        .filter(|t| {
            matches!(
                t.to.as_deref(),
                Some("alert.account_too_large" | "alert.bip85_index")
            )
        })
        .collect();
    let says = |when: &J, vars: &[(&str, Var)]| {
        let vars: BTreeMap<String, Var> = vars
            .iter()
            .map(|(name, value)| (name.to_string(), value.clone()))
            .collect();
        eval(when, &vars, &BTreeMap::new())
    };
    for t in &rows {
        let when = t
            .when
            .as_ref()
            .expect("a row to an alert of the bound has a guard");
        let number = match t.from.as_str() {
            "xpubs.menu" => "account",
            "xpubs.save_format" => "from_account",
            "bip85.mnemonic" | "bip85.wif" | "bip85.xprv" | "bip85.entropy" => "index",
            other => panic!("no row of the bound starts at {other}"),
        };
        for (value, refuses) in [
            (2147483647, false),
            (TOO_LARGE, true),
            (4294967297, true),
            (i64::MAX, true),
        ] {
            let vars = [
                ("xpubs.export", Var::Str("range".into())),
                (number, Var::Int(value)),
            ];
            assert_eq!(
                says(when, &vars),
                refuses,
                "{} -> {} with {number} = {value}",
                t.from,
                t.to.as_deref().unwrap_or_default()
            );
        }
    }
    // one row on the menu of the keys, three on "Select a format", four on the derivations
    let count = |from: &str| rows.iter().filter(|t| t.from == from).count();
    let on_format = count("xpubs.save_format");
    assert_eq!(
        (
            count("xpubs.menu"),
            on_format,
            rows.len() - on_format - count("xpubs.menu")
        ),
        (1, 3, 4)
    );

    // a range reads its two accounts, and it is a range only: the export of one account
    // leaves the accounts a range typed where they are
    for t in rows.iter().filter(|t| t.from == "xpubs.save_format") {
        let when = t.when.as_ref().expect("the guard");
        let range = ("xpubs.export", Var::Str("range".into()));
        let one = ("xpubs.export", Var::Str("account".into()));
        let (zero, too) = (Var::Int(0), Var::Int(TOO_LARGE));
        assert!(
            says(
                when,
                &[
                    range.clone(),
                    ("from_account", zero.clone()),
                    ("to_account", too.clone())
                ]
            ),
            "{}",
            t.arg.as_deref().unwrap_or_default()
        );
        assert!(says(
            when,
            &[
                range.clone(),
                ("from_account", too.clone()),
                ("to_account", zero.clone())
            ]
        ));
        assert!(!says(
            when,
            &[
                range.clone(),
                ("from_account", zero.clone()),
                ("to_account", zero.clone())
            ]
        ));
        assert!(!says(
            when,
            &[
                one.clone(),
                ("from_account", too.clone()),
                ("to_account", too.clone())
            ]
        ));
        assert!(!says(
            when,
            &[("from_account", too.clone()), ("to_account", too)]
        ));
    }
}
