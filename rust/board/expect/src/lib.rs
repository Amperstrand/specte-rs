//! What a step of a story is held to on the wire: the `expect` of a step, read as the harness
//! reads it — the screen event the device showed, and for a step that asks the host something,
//! the answer that came with it.
//!
//! One reader of the twelve keys for every runner that drives the device application through
//! its line: the story test of the device crate (`device/tests/stories.rs`), and the browser
//! module `specte-wasm`, which exports it as `check_expectation` for the page and the node
//! harnesses of `tools/wasm-emulator/` — those hold no rule of a story in TypeScript. The
//! Python harness has its own reader (`python/specter_harness/keywords.py::check_expectation`),
//! a judge under D1 whose rules this one follows.
//!
//! The twelfth key, `response_psbt_sigs_like`, compares the partial signatures of two PSBTs
//! and nothing else they say ([`signatures_differ`]): the vector of the story carries the
//! signature alone where the device answers the witness UTXO with it, so the two are never
//! held byte for byte. The signatures are read with `bitcoin`, the crate the wallet decodes
//! and signs with, as the Python harness reads them with embit (`_psbt_signatures`).

#![no_std]
#![forbid(unsafe_code)]
// the lines of the failures, the map of the signatures
extern crate alloc;

use alloc::collections::BTreeMap;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use base64::Engine;
use bitcoin::psbt::Psbt;
use serde_json::Value as J;
use specte_model::{alias, normalize_label, Spec};

/// Every expectation a story step can carry, and that [`check`] reads.
pub const READ_KEYS: [&str; 12] = [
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

/// Whether `text` matches the one shape of regular expression the stories use, `^[class]{n}`:
/// every character in the class, exactly `n` of them. `None` for any other shape, which is a
/// fault of the story file.
pub fn matches(text: &str, pattern: &str) -> Option<bool> {
    let (class, rest) = pattern
        .strip_prefix('^')?
        .strip_prefix('[')?
        .split_once(']')?;
    let count: usize = rest.strip_prefix('{')?.strip_suffix("}$")?.parse().ok()?;
    let class: Vec<char> = class.chars().collect();
    let in_class = |c: char| {
        // ranges (`A-Z`) and single characters: a `-` that is not between two characters
        // is the character itself
        let mut i = 0;
        while i < class.len() {
            if i + 2 < class.len() && class[i + 1] == '-' {
                if class[i] <= c && c <= class[i + 2] {
                    return true;
                }
                i += 3;
            } else {
                if class[i] == c {
                    return true;
                }
                i += 1;
            }
        }
        false
    };
    Some(text.chars().count() == count && text.chars().all(in_class))
}

/// One expectation of a story step, read off the wire as the harness reads it: the screen
/// `event`, and for a step that asks the host something the `answer` that came with it. Every
/// expectation the step fails is one line in `failures`, as `"{story} step {i}: ..."`; what
/// the step carries that no runner reads is said there too, never passed in silence.
pub fn check(
    story: &str,
    i: usize,
    event: &J,
    answer: Option<&str>,
    expect: &J,
    spec: &Spec,
    failures: &mut Vec<String>,
) {
    let text = |key: &str| expect[key].as_str();
    if let Some(want) = text("response") {
        if answer != Some(want) {
            failures.push(format!(
                "{story} step {i}: response: expected {want:?}, the wire says {answer:?}"
            ));
        }
    }
    if let Some(want) = text("response_psbt_sigs_like") {
        // by the partial signatures alone, whatever else the two PSBTs say
        if let Err(why) = signatures_differ(answer.unwrap_or(""), want) {
            failures.push(format!("{story} step {i}: {why}"));
        }
    }
    if let Some(pattern) = text("response_regex") {
        match matches(answer.unwrap_or(""), pattern) {
            Some(true) => {}
            Some(false) => failures.push(format!(
                "{story} step {i}: response {answer:?} does not match {pattern:?}"
            )),
            // said as a failure of the step, never thrown: in the module a panic is a trap
            None => failures.push(format!(
                "{story} step {i}: {pattern:?} is not `^[class]{{n}}`"
            )),
        }
    }
    let s = |key: &str| event[key].as_str().unwrap_or("");
    let labels: Vec<&str> = event["labels"]
        .as_array()
        .map(|a| a.iter().filter_map(|l| l.as_str()).collect::<Vec<&str>>())
        .unwrap_or_default();
    if let Some(want) = text("screen") {
        if s("template") != want {
            failures.push(format!(
                "{story} step {i}: screen: expected {want:?}, the wire says {:?} ({:?})",
                s("template"),
                s("screen")
            ));
        }
    }
    if let Some(want) = text("title") {
        if s("title") != want {
            failures.push(format!(
                "{story} step {i}: title: expected {want:?}, the wire says {:?}",
                s("title")
            ));
        }
    }
    if let Some(want) = text("title_contains") {
        if !s("title").contains(want) {
            failures.push(format!(
                "{story} step {i}: title should contain {want:?}, the wire says {:?}",
                s("title")
            ));
        }
    }
    if let Some(want) = text("title_prefix") {
        if !s("title").trim_start().starts_with(want) {
            failures.push(format!(
                "{story} step {i}: title should start with {want:?}, the wire says {:?}",
                s("title")
            ));
        }
    }
    if let Some(want) = text("note") {
        if s("note") != want && !labels.contains(&want) {
            failures.push(format!(
                "{story} step {i}: note: expected {want:?}, the wire says {:?}",
                s("note")
            ));
        }
    }
    if let Some(want) = text("note_prefix") {
        let starts = |text: &str| text.trim_start().starts_with(want);
        if !starts(s("note")) && !labels.iter().any(|l| starts(l)) {
            failures.push(format!(
                "{story} step {i}: note should start with {want:?}, the wire says {:?}",
                s("note")
            ));
        }
    }
    // an expectation nothing reads would pass by never being looked at
    for key in expect.as_object().map(|o| o.keys()).into_iter().flatten() {
        if !READ_KEYS.contains(&key.as_str()) {
            failures.push(format!(
                "{story} step {i}: nothing reads the expectation {key:?}"
            ));
        }
    }
    if let Some(want) = text("message") {
        let on_screen = s("title") == want
            || s("note") == want
            || s("message") == want
            || labels.contains(&want);
        if !on_screen {
            failures.push(format!(
                "{story} step {i}: message {want:?} not on the wire; message {:?}",
                s("message")
            ));
        }
    }
    if let Some(buttons) = expect["buttons"].as_array() {
        let have: Vec<String> = event["buttons"]
            .as_array()
            .map(|b| b.as_slice())
            .unwrap_or(&[])
            .iter()
            .map(|b| normalize_label(&alias(b["text"].as_str().unwrap_or(""), spec)))
            .collect();
        for b in buttons {
            let want = normalize_label(&alias(b.as_str().unwrap_or(""), spec));
            if !have.contains(&want) {
                failures.push(format!(
                    "{story} step {i}: button {b:?} missing; the wire says {have:?}"
                ));
            }
        }
    }
    if let Some(buttons) = expect["buttons_exact"].as_array() {
        let have: Vec<String> = event["buttons"]
            .as_array()
            .map(|b| b.as_slice())
            .unwrap_or(&[])
            .iter()
            .map(|b| normalize_label(&alias(b["text"].as_str().unwrap_or(""), spec)))
            .collect();
        let want: Vec<String> = buttons
            .iter()
            .map(|b| normalize_label(&alias(b.as_str().unwrap_or(""), spec)))
            .collect();
        if want != have {
            let texts: Vec<&str> = event["buttons"]
                .as_array()
                .map(|b| b.as_slice())
                .unwrap_or(&[])
                .iter()
                .filter_map(|b| b["text"].as_str())
                .collect();
            let want: Vec<&str> = buttons.iter().filter_map(|b| b.as_str()).collect();
            failures.push(format!(
                "{story} step {i}: buttons: expected {want:?}; the wire says {texts:?}"
            ));
        }
    }
}

// ------------------------------------------------------- the signatures of a PSBT

/// The magic a PSBT of BIP-174 opens with, `psbt\xff`: five bytes (the format has no
/// version byte after them).
const PSBT_HEADER: usize = 5;
/// The type of the key of a partial signature in the map of an input (`PSBT_IN_PARTIAL_SIG`).
const PARTIAL_SIG: u8 = 0x02;
/// A compressed public key, the data of that key.
const PUBKEY_LEN: usize = 33;

/// The partial signatures of a PSBT in base64, as the Python harness reads them
/// (`specter_harness.keywords._psbt_signatures`): `{pubkey: signature}` over every input, the
/// pubkey compressed and the signature DER with its sighash byte after it, both in hex. The
/// PSBT is parsed with `bitcoin`, which refuses what it cannot read; the signatures are then
/// taken from the wire itself, because the reader of rust-bitcoin 0.32 keeps the DER of a
/// signature and the `sighash_type` of its input, not the byte that ends the signature
/// (rust-secp256k1 0.29).
pub fn psbt_signatures(psbt_b64: &str) -> Result<BTreeMap<String, String>, String> {
    let bytes = base64::engine::general_purpose::STANDARD
        .decode(psbt_b64)
        .map_err(|e| format!("not base64: {e}"))?;
    let mut rest: &[u8] = &bytes;
    let psbt = Psbt::deserialize_from_reader(&mut rest).map_err(|e| format!("not a PSBT: {e}"))?;
    if !rest.is_empty() {
        return Err("not a PSBT: bytes follow it".to_string());
    }
    let Some(wire) = bytes.get(PSBT_HEADER..) else {
        return Err("not a PSBT: shorter than its header".to_string());
    };
    wire_partial_sigs(wire, psbt.inputs.len())
}

/// One number of a PSBT on the wire (BIP-174: a varint of Bitcoin Core) read off the front of
/// `bytes`, which are left after it.
fn varint(mut bytes: &[u8]) -> Option<(usize, &[u8])> {
    let first = *bytes.first()?;
    let rest = bytes.get(1..)?;
    bytes = rest;
    let (width, value) = match first {
        0..=0xfc => (0, usize::from(first)),
        0xfd => (2, 0),
        0xfe => (4, 0),
        _ => (8, 0),
    };
    let mut value = value;
    for i in 0..width {
        value |= usize::from(*bytes.first()?) << (8 * i);
        bytes = bytes.get(1..)?;
    }
    Some((value, bytes))
}

/// The partial signatures of the first `inputs` maps of a PSBT on the wire (its header off),
/// as `{pubkey: signature}` in hex. The bytes were parsed before: what is read here is well
/// formed, and a length that runs past the end is an error all the same.
fn wire_partial_sigs(wire: &[u8], inputs: usize) -> Result<BTreeMap<String, String>, String> {
    let mut out = BTreeMap::new();
    let mut rest = wire;
    // the global map comes first, its pairs passed over; then one map per input
    for map in 0..=inputs {
        loop {
            let Some((key_len, after)) = varint(rest) else {
                return Err("not a PSBT: a map does not end".to_string());
            };
            // the separator of the map: a key of no byte, and no value after it
            if key_len == 0 {
                rest = after;
                break;
            }
            let Some(key) = after.get(..key_len) else {
                return Err("not a PSBT: a key runs past the end".to_string());
            };
            let Some(after) = after.get(key_len..) else {
                return Err("not a PSBT: a key runs past the end".to_string());
            };
            let Some((value_len, after)) = varint(after) else {
                return Err("not a PSBT: a value does not come".to_string());
            };
            let Some(value) = after.get(..value_len) else {
                return Err("not a PSBT: a value runs past the end".to_string());
            };
            let Some(after) = after.get(value_len..) else {
                return Err("not a PSBT: a value runs past the end".to_string());
            };
            rest = after;
            // a partial signature: the key is the type and the compressed pubkey, the value
            // the signature with its sighash byte
            if map > 0 && key[0] == PARTIAL_SIG && key_len == PUBKEY_LEN + 1 {
                out.insert(hex(&key[1..]), hex(value));
            }
        }
    }
    Ok(out)
}

/// The bytes as lowercase hex, as Python's `bytes.hex()` writes them: the compressed public
/// key and the signature of the reference come in that form. (`bitcoin_hashes` gives its
/// writer of hex only under a feature the firmware graph does not turn on.)
fn hex(bytes: &[u8]) -> String {
    use core::fmt::Write;
    let mut out = String::with_capacity(bytes.len() * 2);
    for b in bytes {
        // hex digits into a String: the writer cannot refuse them
        let _ = write!(out, "{b:02x}");
    }
    out
}

/// Why the `answer` of a `sign` fails `response_psbt_sigs_like`, the vector `like` of the
/// story; `Ok` when it does not. The answer that is the vector passes as it is; otherwise the
/// partial signatures of the two are read and compared ([`psbt_signatures`]), whatever else
/// the two PSBTs say — as `tools/run_stories.py::signatures_differ` judges it. What cannot be
/// read does not pass: a placeholder is not a signed PSBT.
pub fn signatures_differ(answer: &str, like: &str) -> Result<(), String> {
    if answer == like {
        return Ok(());
    }
    if answer.is_empty() {
        return Err("response_psbt_sigs_like: the device answered nothing".to_string());
    }
    match (psbt_signatures(answer), psbt_signatures(like)) {
        (Ok(mine), Ok(theirs)) if mine == theirs => Ok(()),
        (Ok(mine), Ok(theirs)) => Err(format!(
            "response_psbt_sigs_like: the partial signatures of the answer differ from those of the story: {mine:?} against {theirs:?}"
        )),
        (Err(why), _) | (_, Err(why)) => Err(format!(
            "response_psbt_sigs_like: cannot compare the signatures: {why}"
        )),
    }
}
