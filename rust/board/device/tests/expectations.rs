//! The reader of the expectations of a story step (`specte-expect`), key by key: the twelve
//! the Rust runner reads, held to the rules of the Python harness
//! (`python/specter_harness/keywords.py::check_expectation`, `_psbt_signatures`).
//!
//! The tests are here, among the tests of the device crate, and not in the crate itself: the
//! judges of the tree run the host tests of the board workspace by name (`-p specte-card -p
//! specte-device -p specte-render`: `tools/gate.sh`, `.github/workflows/hosted-oracle-free.yml`),
//! so what holds a device to a story is judged beside the stories that hold it.

use serde_json::{json, Value as J};
use specte_expect::{check, matches, psbt_signatures, signatures_differ, READ_KEYS};
use specte_model::Spec;

/// The screen the stories record for a step that looks at the home menu, and what it expects
/// of it: every key of the screen.
fn menu_event() -> J {
    json!({
        "event": "screen", "seq": 7, "template": "menu", "screen": "Main menu",
        "title": "Device", "note": "Locked", "message": "The device is locked",
        "labels": ["Balance: 0", "Words: 24"],
        "buttons": [{"text": "\u{f053} Back"}, {"text": "Wallets"}, {"text": "\u{f00c}"}],
    })
}

fn menu_expect() -> J {
    json!({
        "screen": "menu",
        "title": "Device",
        "title_contains": "ev",
        "title_prefix": "Device",
        "note": "Locked",
        "note_prefix": "Lock",
        "message": "Words: 24",
        "buttons": ["Back", "Wallets"],
        "buttons_exact": ["\u{f053} Back", "Wallets", "\u{f00c}"],
    })
}

fn failures_of(event: &J, expect: &J, answer: Option<&str>) -> Vec<String> {
    let spec = Spec::load();
    let mut failures = Vec::new();
    check("story", 3, event, answer, expect, &spec, &mut failures);
    for f in &failures {
        assert!(f.starts_with("story step 3: "), "{f}");
    }
    failures
}

#[test]
fn every_key_the_reader_lists_is_read_and_a_screen_that_says_it_passes() {
    // the keys of a step that passes are exactly the keys the reader lists: nothing else is
    // passed by never being looked at
    let listed = menu_expect()
        .as_object()
        .unwrap()
        .keys()
        .cloned()
        .collect::<Vec<_>>();
    for key in &listed {
        assert!(READ_KEYS.contains(&key.as_str()), "{key}");
    }
    assert_eq!(READ_KEYS.len(), 12);
    assert_eq!(
        failures_of(&menu_event(), &menu_expect(), None),
        Vec::<String>::new()
    );
    // the three keys of the answer pass on the wire's answer
    let expect = json!({"response": "73c5da0a"});
    assert_eq!(
        failures_of(&menu_event(), &expect, Some("73c5da0a")),
        Vec::<String>::new()
    );
    let expect = json!({"response_regex": "^[A-Za-z0-9+/=]{88}$"});
    assert_eq!(
        failures_of(&menu_event(), &expect, Some(&"A".repeat(88))),
        Vec::<String>::new()
    );
    let expect = json!({"response_psbt_sigs_like": vector()});
    assert_eq!(
        failures_of(&menu_event(), &expect, Some(THE_ANSWER)),
        Vec::<String>::new()
    );
}

#[test]
fn each_key_fails_alone_with_what_the_wire_says() {
    let cases: &[(&str, &J, &J, Option<&str>, &str)] = &[
        ("screen", &json!({"screen": "pin"}), &menu_event(), None, "screen: expected \"pin\", the wire says \"menu\" (\"Main menu\")"),
        ("title", &json!({"title": "No"}), &menu_event(), None, "title: expected \"No\", the wire says \"Device\""),
        ("title_contains", &json!({"title_contains": "no"}), &menu_event(), None, "title should contain \"no\", the wire says \"Device\""),
        ("title_prefix", &json!({"title_prefix": "no"}), &menu_event(), None, "title should start with \"no\", the wire says \"Device\""),
        ("note", &json!({"note": "no"}), &menu_event(), None, "note: expected \"no\", the wire says \"Locked\""),
        // a note that is one of the labels passes: the harness reads a note in the labels too
        ("note in labels", &json!({"note": "Balance: 0"}), &menu_event(), None, ""),
        ("note_prefix", &json!({"note_prefix": "no"}), &menu_event(), None, "note should start with \"no\", the wire says \"Locked\""),
        ("message", &json!({"message": "no"}), &menu_event(), None, "message \"no\" not on the wire; message \"The device is locked\""),
        ("buttons", &json!({"buttons": ["Settings"]}), &menu_event(), None, "button String(\"Settings\") missing"),
        ("buttons_exact", &json!({"buttons_exact": ["Wallets"]}), &menu_event(), None, "buttons: expected [\"Wallets\"]; the wire says [\"\\u{f053} Back\", \"Wallets\", \"\\u{f00c}\"]"),
        ("response", &json!({"response": "x"}), &menu_event(), Some("y"), "response: expected \"x\", the wire says Some(\"y\")"),
        ("response, nothing answered", &json!({"response": "x"}), &menu_event(), None, "response: expected \"x\", the wire says None"),
        ("response_regex", &json!({"response_regex": "^[a-f0-9]{4}$"}), &menu_event(), Some("73c5da0a"), "response Some(\"73c5da0a\") does not match \"^[a-f0-9]{4}$\""),
        ("response_psbt_sigs_like", &json!({"response_psbt_sigs_like": vector()}), &menu_event(), Some(OTHER_SIGNATURE), "response_psbt_sigs_like: the partial signatures of the answer differ from those of the story"),
    ];
    for (name, expect, event, answer, want) in cases {
        let failures = failures_of(event, expect, *answer);
        if want.is_empty() {
            assert!(failures.is_empty(), "{name}: {failures:?}");
        } else {
            assert_eq!(failures.len(), 1, "{name}: {failures:?}");
            assert!(
                failures[0].contains(want),
                "{name}: {}\n  does not say\n{want}",
                failures[0]
            );
        }
    }
}

#[test]
fn an_expectation_no_runner_reads_is_said_never_passed() {
    let failures = failures_of(&menu_event(), &json!({"duration": 5}), None);
    assert_eq!(
        failures,
        ["story step 3: nothing reads the expectation \"duration\""]
    );
}

#[test]
fn the_regex_is_the_one_shape_the_stories_use_and_another_is_a_failure_not_a_trap() {
    assert_eq!(matches("abc12", "^[A-Za-z0-9]{5}$"), Some(true));
    assert_eq!(matches("ab+/=", "^[A-Za-z+/=]{5}$"), Some(true));
    assert_eq!(matches("abc1", "^[A-Za-z0-9]{5}$"), Some(false));
    assert_eq!(matches("abc1!", "^[A-Za-z0-9]{5}$"), Some(false));
    assert_eq!(matches("abc12", "^\\d+$"), None);
    // the module panics nowhere: a fault of the story file is a failure of the step
    let failures = failures_of(
        &menu_event(),
        &json!({"response_regex": "^\\d+$"}),
        Some("12"),
    );
    assert_eq!(
        failures,
        ["story step 3: \"^\\\\d+$\" is not `^[class]{n}`"]
    );
}

#[test]
fn a_screen_event_that_is_no_object_fails_every_key_of_the_screen() {
    let failures = failures_of(&J::Null, &json!({"screen": "menu"}), None);
    assert_eq!(failures.len(), 1, "{failures:?}");
}

// ------------------------------------------------------------ the signatures of a PSBT

/// The vector of the one story that checks signing (`host.sign_confirm` of `legacy_v1.json`),
/// as the device test reads it: the spec carries the stories.
fn vector() -> String {
    let spec = Spec::load();
    let story = spec
        .stories
        .iter()
        .find(|s| s.id == "host.sign_confirm")
        .expect("the story");
    story
        .steps
        .iter()
        .filter_map(|s| s["expect"]["response_psbt_sigs_like"].as_str())
        .next()
        .expect("the vector")
        .to_string()
}

/// What the wallet of the device answers that story: the same signature, and the witness UTXO
/// of the input with it (the legacy's vector carries the signature alone). The test mnemonic
/// of the stories, on regtest: no key of value.
const THE_ANSWER: &str = "cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YFAAAAABYAFC80qhzwClOwVaKRoDp9RfCmmItSIgIDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6VHMEQCIA3/NHbkTs3IqOYj0P0W04ZVx869rZqhWiB0dUjjBx0/AiAxlMEyDS5JiJOqJzhrZRUkGIm0H44SJEcZsdSyWtDTRgEAAAA=";
/// The same answer with one byte of the `r` of the signature changed.
const OTHER_SIGNATURE: &str = "cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YFAAAAABYAFC80qhzwClOwVaKRoDp9RfCmmItSIgIDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6VHMEQCIA3/NHblTs3IqOYj0P0W04ZVx869rZqhWiB0dUjjBx0/AiAxlMEyDS5JiJOqJzhrZRUkGIm0H44SJEcZsdSyWtDTRgEAAAA=";
/// The same answer with the sighash byte of the signature `0x81` (`ALL | ANYONECANPAY`) where
/// the input says no type: the byte of the wire is compared, which the reader of rust-bitcoin
/// drops.
const OTHER_SIGHASH: &str = "cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YFAAAAABYAFC80qhzwClOwVaKRoDp9RfCmmItSIgIDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6VHMEQCIA3/NHbkTs3IqOYj0P0W04ZVx869rZqhWiB0dUjjBx0/AiAxlMEyDS5JiJOqJzhrZRUkGIm0H44SJEcZsdSyWtDTRoEAAAA=";

/// The pubkey of the one partial signature of the vector, and the signature as embit reads it
/// for the Python harness: DER, with `SIGHASH_ALL` (`01`) after it.
const PUBKEY: &str = "035d49eccd54d0099e43676277c7a6d4625d611da88a5df49bf9517a7791a777a5";
const DER: &str = "304402200dff3476e44ecdc8a8e623d0fd16d38655c7cebdad9aa15a20747548e3071d3f02203194c1320d2e498893aa27386b6515241889b41f8e12244719b1d4b25ad0d346";

fn the_signatures(sighash: &str) -> std::collections::BTreeMap<String, String> {
    [(PUBKEY.to_string(), format!("{DER}{sighash}"))]
        .into_iter()
        .collect()
}

#[test]
fn the_signatures_are_read_as_the_python_harness_reads_them() {
    assert_eq!(psbt_signatures(&vector()).unwrap(), the_signatures("01"));
    assert_eq!(psbt_signatures(THE_ANSWER).unwrap(), the_signatures("01"));
    // the byte of the wire: the reader of rust-bitcoin drops it, this one keeps it
    assert_eq!(
        psbt_signatures(OTHER_SIGHASH).unwrap(),
        the_signatures("81")
    );
    assert_ne!(
        psbt_signatures(OTHER_SIGNATURE).unwrap()[PUBKEY],
        the_signatures("01")[PUBKEY]
    );
}

#[test]
fn the_signatures_are_compared_and_never_the_bytes() {
    let vector = vector();
    assert_ne!(THE_ANSWER, vector, "the two PSBTs differ in what they say");
    assert_eq!(signatures_differ(&vector, &vector), Ok(()));
    assert_eq!(signatures_differ(THE_ANSWER, &vector), Ok(()));
    let differ = "response_psbt_sigs_like: the partial signatures of the answer differ from those of the story";
    assert!(signatures_differ(OTHER_SIGNATURE, &vector)
        .unwrap_err()
        .starts_with(differ));
    assert!(signatures_differ(OTHER_SIGHASH, &vector)
        .unwrap_err()
        .starts_with(differ));
    assert_eq!(
        signatures_differ("", &vector),
        Err("response_psbt_sigs_like: the device answered nothing".to_string())
    );
    for not_a_psbt in ["SIGNED-PSBT-PLACEHOLDER", "AAAA", "not even base64!"] {
        let why = signatures_differ(not_a_psbt, &vector).unwrap_err();
        assert!(
            why.starts_with("response_psbt_sigs_like: cannot compare the signatures: "),
            "{why}"
        );
        assert!(psbt_signatures(not_a_psbt).is_err(), "{not_a_psbt}");
    }
}

#[test]
fn the_one_story_that_checks_signing_passes_by_its_signatures() {
    let spec = Spec::load();
    let story = spec
        .stories
        .iter()
        .find(|s| s.id == "host.sign_confirm")
        .expect("the story");
    let (i, step) = story
        .steps
        .iter()
        .enumerate()
        .find(|(_, s)| s["expect"]["response_psbt_sigs_like"].is_string())
        .expect("the step that signs");
    let expect = &step["expect"];
    let shown =
        json!({"event": "screen", "template": expect["screen"], "title": "Sign transaction"});
    let mut failures = Vec::new();
    check(
        &story.id,
        i,
        &shown,
        Some(THE_ANSWER),
        expect,
        &spec,
        &mut failures,
    );
    assert_eq!(failures, Vec::<String>::new());
    check(
        &story.id,
        i,
        &shown,
        Some(OTHER_SIGNATURE),
        expect,
        &spec,
        &mut failures,
    );
    assert_eq!(failures.len(), 1, "{failures:?}");
    assert!(
        failures[0]
            .contains("response_psbt_sigs_like: the partial signatures of the answer differ"),
        "{failures:?}"
    );
}
