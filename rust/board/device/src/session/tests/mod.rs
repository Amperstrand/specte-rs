//! Unit tests of [`Session`], grouped by subject, and the stand-ins they share.

use super::*;
use alloc::format;
use alloc::string::ToString;
use alloc::vec::Vec;
use serde_json::{json, Value as J};
use specte_model::{Clock, Spec, Var};
use std::boxed::Box;
use std::collections::BTreeMap;
use std::vec;

#[cfg(test)]
mod animation;
#[cfg(test)]
mod card;
#[cfg(test)]
mod gesture;
#[cfg(test)]
mod host_requests;
#[cfg(test)]
mod keyboard;
#[cfg(test)]
mod one_request;

#[cfg(test)]
mod protocol;
#[cfg(test)]
mod scan;
#[cfg(test)]
mod slide;
#[cfg(test)]
mod spike;
#[cfg(test)]
mod tap;

/// A clock for tests that never stands still, so shuffled keypads are shuffled.
struct Ticking(u64);

impl Clock for Ticking {
    fn now_ns(&mut self) -> u64 {
        self.0 += 1;
        self.0
    }
}

fn session(state: &str) -> Session {
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    Session::new(Model::with_clock(
        Spec::load(),
        state,
        vars,
        Box::new(Ticking(0)),
    ))
}

/// Send one line; the lines that come back, parsed.
fn ask(s: &mut Session, line: &str) -> (Flow, Vec<J>) {
    let mut out = Vec::new();
    let flow = s.command(line.as_bytes(), &mut out, &mut ());
    assert!(
        out.iter().all(|l| !l.contains(['\n', '\r'])),
        "every answer is one line: {out:?}"
    );
    (flow, parsed(out))
}

fn parsed(out: Vec<String>) -> Vec<J> {
    out.iter()
        .map(|l| serde_json::from_str(l).expect("JSON"))
        .collect()
}

/// The middle of a box given as `x, y, w, h`.
fn centre(x: i64, y: i64, w: i64, h: i64) -> (i64, i64) {
    (x + w / 2, y + h / 2)
}

fn tap_button(s: &mut Session, text: &str) -> Vec<J> {
    let b = s
        .screen()
        .buttons
        .iter()
        .find(|b| b.text == text)
        .expect("the button");
    let (x, y) = centre(b.x, b.y, b.w, b.h);
    let mut out = Vec::new();
    s.tap(x, y, &mut out);
    parsed(out)
}

/// The example sign request of the spec, and the answer recorded for it.
fn example_sign() -> (String, String) {
    let spec = Spec::load();
    let example = &spec.commands["sign"]["example"];
    (
        example["request"].as_str().unwrap().to_string(),
        example["response"].as_str().unwrap().to_string(),
    )
}

/// The example sign request of the spec as a code of Text in parts of `len`
/// characters, and the answer recorded for it.
fn parts_of(len: usize) -> (Vec<String>, String) {
    let (request, signed) = example_sign();
    let text = request.strip_prefix("sign ").expect("the request of sign");
    let chunks: Vec<&str> = text
        .as_bytes()
        .chunks(len)
        .map(|chunk| std::str::from_utf8(chunk).expect("base64 is ASCII"))
        .collect();
    let parts = chunks
        .iter()
        .enumerate()
        .map(|(at, chunk)| format!("p{}of{} {chunk}", at + 1, chunks.len()))
        .collect();
    (parts, signed)
}
