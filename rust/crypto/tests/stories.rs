//! The stories of the spec, replayed with the real wallet next to the recorded answers.
//! Two models take the same steps of every story: one with [`VectorCrypto`], which is
//! what `rust/model/tests/stories.rs` checks against the expectations, and one with
//! [`RealCrypto`] on the test mnemonic (entropy of zeroes makes the key of the spec, so
//! the screens that show a new phrase show the recorded one). After each step the screen
//! is the same: the state, the buttons, and every text, except on the transaction
//! screen, where the real wallet says what it read where the recorded answers have a
//! placeholder. What the host is answered is the same, except that the signed PSBT is
//! the wallet's own serialization of the transaction, with the recorded signatures.

use specte_crypto::{Entropy, RealCrypto};
use specte_model::*;
use specte_wallet::{network::Network, psbt};
use std::collections::BTreeMap;

/// An entropy source of zeroes: the key it makes is the test mnemonic of the spec.
struct Zeroes;

impl Entropy for Zeroes {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        bytes.fill(0);
        true
    }
}

/// The variables a story sets up with.
fn vars_from(json: &serde_json::Value) -> BTreeMap<String, Var> {
    let mut out = BTreeMap::new();
    if let serde_json::Value::Object(m) = json {
        for (k, v) in m {
            out.insert(k.clone(), Var::from_json(v));
        }
    }
    out
}

/// The action of a story step, as `rust/model/tests/stories.rs` reads it.
fn action(step: &serde_json::Value) -> Option<Action> {
    let s = |k: &str| step[k].as_str().unwrap_or("").to_string();
    match step.get("action").and_then(|a| a.as_str())? {
        "pin" => Some(Action::Pin(s("value"))),
        "click" => Some(Action::Click(s("label"))),
        "text" => Some(Action::Text(s("value"))),
        "mnemonic" => Some(Action::Mnemonic(s("value"))),
        "digits" => Some(Action::Digits(s("value"))),
        "key" => Some(Action::Key(
            s("value")
                .chars()
                .next()
                .map(|c| c.to_string())
                .unwrap_or_default(),
        )),
        "host" => Some(Action::Host {
            request: s("request"),
            confirm: step
                .get("confirm")
                .and_then(|c| c.as_str())
                .map(str::to_string),
        }),
        _ => None,
    }
}

/// Whether an answer is the placeholder the spec records where the legacy has a real
/// one: more than one character, all the same, up to the padding of base64.
fn is_placeholder(answer: &str) -> bool {
    let body = answer.trim_end_matches('=');
    let mut chars = body.chars();
    chars
        .next()
        .is_some_and(|first| body.len() > 1 && chars.all(|c| c == first))
}

/// Whether two answers have the same shape: the same length, of the alphabet of base64.
fn same_shape(recorded: &str, real: &str) -> bool {
    recorded.len() == real.len()
        && real
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '+' | '/' | '='))
}

/// Where the two wallets may say different things: the transaction screen shows what was
/// read, and the recorded answers have a placeholder where the real wallet has the
/// amounts, the addresses and the inputs.
fn placeholder(template: &str) -> bool {
    template == "transaction"
}

/// The signatures of a PSBT, per input.
fn signatures(psbt: &bitcoin::psbt::Psbt) -> Vec<Vec<bitcoin::ecdsa::Signature>> {
    psbt.inputs
        .iter()
        .map(|input| input.partial_sigs.values().cloned().collect())
        .collect()
}

/// Whether two answers of the host differ only as two serializations of the same signed
/// PSBT: the same transaction, and the same signature on every input.
fn same_signed(recorded: &str, real: &str) -> bool {
    match (psbt::decode_base64(recorded), psbt::decode_base64(real)) {
        (Ok(recorded), Ok(real)) => {
            recorded.unsigned_tx == real.unsigned_tx && signatures(&recorded) == signatures(&real)
        }
        _ => false,
    }
}

/// Whether the screen of the real wallet is the screen of the recorded answers with the
/// message it was asked to sign where the recorded answers have the placeholder of the
/// spec. Only the prompt of a message signature has it; the transaction confirmation,
/// which has the placeholder of the spec in its title, is not compared (`placeholder`).
fn message_shown(recorded: &str, real: &str) -> bool {
    match recorded.split_once("{{message}}") {
        Some((before, after)) => real
            .strip_prefix(before)
            .and_then(|shown| shown.strip_suffix(after))
            .is_some_and(|shown| !shown.is_empty() && !shown.contains("{{")),
        None => false,
    }
}

/// What differs between two screens.
fn screen_differs(recorded: &Snapshot, real: &Snapshot) -> Option<String> {
    if recorded.state != real.state {
        return Some(format!(
            "state {:?} against {:?}",
            recorded.state, real.state
        ));
    }
    if recorded.template != real.template {
        return Some(format!(
            "screen {:?} against {:?}",
            recorded.template, real.template
        ));
    }
    if recorded.popup != real.popup {
        return Some(String::from("one is a popup, the other is not"));
    }
    let buttons = |snap: &Snapshot| {
        snap.buttons
            .iter()
            .map(|b| b.text.clone())
            .collect::<Vec<_>>()
    };
    if buttons(recorded) != buttons(real) {
        return Some(format!(
            "buttons {:?} against {:?}",
            buttons(recorded),
            buttons(real)
        ));
    }
    if placeholder(&recorded.template) {
        return None;
    }
    if recorded.title != real.title {
        return Some(format!(
            "title {:?} against {:?}",
            recorded.title, real.title
        ));
    }
    if recorded.note != real.note {
        return Some(format!("note {:?} against {:?}", recorded.note, real.note));
    }
    if recorded.message != real.message
        // the recorded answers show the placeholder of the spec where the real wallet
        // shows the message it is asked to sign
        && !(recorded.state == "prompt.signmessage" && message_shown(&recorded.message, &real.message))
    {
        return Some(format!(
            "message {:?} against {:?}",
            recorded.message, real.message
        ));
    }
    if recorded.labels != real.labels {
        return Some(format!(
            "labels {:?} against {:?}",
            recorded.labels, real.labels
        ));
    }
    None
}

/// The screens whose message is what BIP-85 derives from the key. The flows hold what the
/// legacy derives from the test mnemonic at index 0 alone (#198); at another index the
/// recorded answers show nothing where the real wallet shows what it derives.
const DERIVED: [&str; 5] = [
    "bip85.mnemonic",
    "bip85.qr",
    "bip85.wif",
    "bip85.xprv",
    "bip85.entropy",
];

/// Whether two screens differ only in that: the recorded answers hold no address of a wallet,
/// and the real wallet shows the line of the address it derives (`format_addr`, the `message`
/// row of `wallet_address`), said after the policy. `address` is what the real model holds.
fn address_line_only(recorded: &Snapshot, real: &Snapshot, address: &str) -> bool {
    recorded.state == "wallet.address"
        && recorded.state == real.state
        && real.labels.len() == recorded.labels.len() + 1
        && real.labels[..recorded.labels.len()] == recorded.labels[..]
        && real
            .labels
            .last()
            .is_some_and(|line| *line == format_addr(address, 6, 4))
}

/// Whether two screens differ only in that: the recorded answers have no message on a screen
/// of BIP-85, and the real wallet has the derivation.
fn derived_only(recorded: &Snapshot, real: &Snapshot) -> bool {
    recorded.state == real.state
        && DERIVED.contains(&real.state.as_str())
        && recorded.message.is_empty()
        && !real.message.is_empty()
        && recorded.title == real.title
        && recorded.note == real.note
        && recorded.buttons == real.buttons
}

/// Whether two screens differ only on the screen of a master public key, where the recorded
/// answers hold the forms of the test mnemonic for Single key alone (#199): elsewhere they
/// show the one xpub the spec records under the origin of the path, where the real wallet has
/// the key of the path in its SLIP-132 form.
fn xpub_forms_only(recorded: &Snapshot, real: &Snapshot, recorded_xpub: &str) -> bool {
    recorded.state == real.state
        && real.state == "xpub.show"
        && recorded.title == real.title
        && recorded.note == real.note
        && recorded.buttons == real.buttons
        && recorded.message != real.message
        && recorded.message.ends_with(recorded_xpub)
}

/// Every story of the spec plays the same with the real wallet as with the recorded
/// answers: the same screens, and the host answered the same, except where the spec
/// records a placeholder and the real wallet signs for real, except the screens of
/// BIP-85 at an index other than 0, where only the real wallet has the derivation, and
/// except the screens of a master public key of a path the spec holds no forms for.
#[test]
fn the_stories_play_the_same_with_the_real_wallet() {
    let spec = Spec::load();
    let recorded_xpub = spec
        .test_vector("xpub_m44h1h0h")
        .expect("the xpub the spec records");
    let mut failures: Vec<String> = vec![];
    let mut stories = 0;
    let mut steps = 0;
    let mut answers = 0;
    let mut signed = 0;
    let mut messages = 0;
    let mut transactions = 0;
    let mut derived = 0;
    let mut forms = 0;
    let mut addresses = 0;
    for story in &spec.stories {
        stories += 1;
        let network = story.setup["vars"]["network"]
            .as_str()
            .unwrap_or("main")
            .to_string();
        let mut vars = vars_from(&story.setup["vars"]);
        vars.insert("network".into(), Var::Str(network.clone()));
        let start = story.setup["state"].as_str().unwrap_or("boot");
        let mut recorded = Model::new(Spec::load(), start, vars.clone());
        let wallet = RealCrypto::with_entropy(
            Network::from_name(&network).expect("a network of the spec"),
            Box::new(Zeroes),
        );
        let mut real = Model::with_crypto(
            Spec::load(),
            start,
            vars,
            Box::new(SystemClock),
            Box::new(wallet),
        );
        for (i, step) in story.steps.iter().enumerate() {
            // a step that only expects something of the screen the last one reached
            let Some(action) = action(step) else {
                let address = real.str_var("address");
                let (recorded, real) = (recorded.snapshot(), real.snapshot());
                if derived_only(&recorded, &real) {
                    derived += 1;
                } else if xpub_forms_only(&recorded, &real, recorded_xpub) {
                    forms += 1;
                } else if address_line_only(&recorded, &real, &address) {
                    addresses += 1;
                } else if let Some(difference) = screen_differs(&recorded, &real) {
                    failures.push(format!("{} step {}: {difference}", story.id, i));
                }
                continue;
            };
            steps += 1;
            let is_host = matches!(action, Action::Host { .. });
            let mut fail = |what: String| {
                failures.push(format!("{} step {} ({action:?}): {what}", story.id, i))
            };
            match (recorded.act(&action), real.act(&action)) {
                (Ok(recorded_screen), Ok(real_screen)) => {
                    if derived_only(&recorded_screen, &real_screen) {
                        derived += 1;
                    } else if xpub_forms_only(&recorded_screen, &real_screen, recorded_xpub) {
                        forms += 1;
                    } else if address_line_only(
                        &recorded_screen,
                        &real_screen,
                        &real.str_var("address"),
                    ) {
                        addresses += 1;
                    } else if let Some(difference) = screen_differs(&recorded_screen, &real_screen)
                    {
                        fail(difference);
                    }
                    if placeholder(&real_screen.template) {
                        transactions += 1;
                        // the real wallet says what it read: the title is the summary under "Inputs:"
                        if !real_screen.title.starts_with("Inputs:\n")
                            || !real_screen.title.contains("from \"")
                        {
                            fail(format!(
                                "the title is not what was read: {:?}",
                                real_screen.title
                            ));
                        }
                    }
                }
                (Err(recorded), Err(real)) if recorded == real => {}
                (recorded, real) => fail(format!(
                    "the recorded model {:?}, the real one {:?}",
                    recorded.map(|snap| snap.state),
                    real.map(|snap| snap.state)
                )),
            }
            if is_host {
                answers += 1;
                match (recorded.host_result.clone(), real.host_result.clone()) {
                    (Some(recorded), Some(real)) if recorded == real => {}
                    (Some(recorded), Some(real)) if same_signed(&recorded, &real) => signed += 1,
                    // the spec records a placeholder for a message signature: the real
                    // wallet signs, with the key the screen names
                    (Some(recorded), Some(real))
                        if is_placeholder(&recorded) && same_shape(&recorded, &real) =>
                    {
                        messages += 1
                    }
                    (recorded, real) => fail(format!(
                        "the host is answered {:?} against {:?}",
                        recorded, real
                    )),
                }
            }
        }
    }
    assert!(
        stories > 0
            && answers > 0
            && signed > 0
            && messages > 0
            && transactions > 0
            && derived > 0
            && forms > 0
            && addresses > 0,
        "{stories} stories, {steps} steps, {answers} answers, {signed} signed, {messages} messages signed, {transactions} transaction screens, {derived} screens of BIP-85 only the real wallet derives, {forms} screens of a master public key where only the real wallet has the forms, {addresses} address screens where only the real wallet has the address"
    );
    assert!(
        failures.is_empty(),
        "{} difference(s) over {stories} stories and {steps} steps:\n  - {}",
        failures.len(),
        failures.join("\n  - ")
    );
}
