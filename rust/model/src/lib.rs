//! specte-model: the specter-diy user experience as an executable state machine.
//!
//! The whole behaviour is data (`spec.json`, produced by `tools/compile_spec.py`
//! from `spec/*.json`). This crate interprets it: feed the same user actions a
//! real device receives (click a button, enter a PIN, type, answer a host
//! request) and it yields the screen the user must see next.
//!
//! It has two jobs:
//! 1. be the reference the Rust firmware is written against - the navigation
//!    code of the firmware is this interpreter, specialised;
//! 2. replay the user stories (`spec/stories`) as tests, so every story is
//!    checked against the model in `cargo test` exactly as it is checked
//!    against the legacy simulator by the Robot suites.
//!
//! The crate also builds without `std` (`--no-default-features`), for the microcontroller:
//! `alloc` only. The one thing it cannot do there is read a clock, so a `no_std` caller hands
//! the model one: see [`Clock`] and the constructors [`Model::with_clock`] and
//! [`Model::with_crypto`]. With the default feature `std` the
//! model reads the system clock and [`Model::new`] exists.
//! A build without an operating system embeds only the part of the spec the device reads at
//! boot, which `build.rs` writes out of the same `spec.json`: the stories are for the tests
//! ([`SPEC_JSON`], `src/device_spec.rs`).
//!
//! The model holds no key: what the host asks of the wallet goes through [`Crypto`], and
//! the export of the key asks the wallet for its words each time it is drawn. The words
//! of a new key are the model's only while the screen that shows them is up. By default
//! the recorded answers of the spec stand in ([`VectorCrypto`]), which is what the
//! stories are replayed against; a device hands the model its wallet with
//! [`Model::with_crypto`].

#![cfg_attr(not(feature = "std"), no_std)]
extern crate alloc;

use alloc::boxed::Box;
use alloc::collections::{BTreeMap, BTreeSet};
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;
use core::cell::RefCell;
use serde::Deserialize;
use serde_json::Value as J;
use smartcard::Asked;
use zeroize::{Zeroize, Zeroizing};

/// The spec as this build embeds it. A build with an operating system (the simulator, the
/// tests) embeds `spec.json` whole. A build without one (the firmware) embeds the part the
/// device reads at boot, which `build.rs` writes out of the same file: no story and no note
/// on where a state, a transition or a menu comes from (`src/device_spec.rs`).
#[cfg(not(target_os = "none"))]
pub const SPEC_JSON: &str = include_str!("../spec.json");
#[cfg(target_os = "none")]
pub const SPEC_JSON: &str = include_str!(concat!(env!("OUT_DIR"), "/spec.device.json"));

#[cfg(test)]
mod device_spec;
mod crypto;
mod hex_codec;
mod host;
mod hostlines;
mod kept;
mod keypad;
pub mod keystore;
mod page;
pub mod qr;
mod qrhost;
mod saves;
mod sdhost;
pub mod seal;
mod smartcard;
mod storage;

pub use crypto::{Bip85, Crypto, Fallback, FallbackKind, PinOutcome, Review, Saved, SeedQr, ShownAddress, ShownMessage, ShownXpub, Sighash, VectorCrypto, ANOTHER_TRANSACTION, UNCONFIRMED, WARNED, python_bytes, python_quoted, read_verify_address};
pub use keypad::{shuffle_keys, shuffle_keys_from_bytes, RandomBytes};
pub use keystore::{AbsentKeyStore, Attempt, FlashKeyStore, KeyStore, KeystoreError, MemoryKeyStore, Opened};
pub use page::{PageRow, PageVm, char_px, page_rows, window as page_window};
pub use qrhost::{MAX_BYTES, MAX_FRAME_BYTES, MAX_FRAMES, MAX_PARTS, ScanRefused};
pub use saves::{Format, Gone, Save, FILES_OF_ONE_SAVE};
pub use storage::{AbsentCard, Entry, MemoryCard, Storage, StorageError};
pub use smartcard::{AbsentSmartcard, Smartcard, SmartcardError};
#[cfg(feature = "std")]
pub use smartcard::{J3R180, J3R180_HEXID, RecordedApplet, RecordedSmartcard};
use specte_qr_encode::{DEFAULT_RATE_MS, PsbtQr, PsbtQrDecoder, QrFormat};

/// `FRAME_SIZE` of the QR code of the legacy (src/gui/components/qrcode.py:27): the
/// length of a part its encoders are made with, for each of the three forms.
const QR_FRAME_SIZE: usize = 300;
/// `MAX_SIZE` of the QR code of the legacy (src/gui/components/qrcode.py:22,30): the
/// longest text one code of it holds.
const QR_MAX_SINGLE_LEN: usize = 858;

/// One frame of the code of a signed transaction on `alert.tx_signed`: what the code
/// says and what the screen says of it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct QrFrame {
    /// The text the code is drawn from.
    pub text: String,
    /// What the screen says under its title: `Part i of n.` where parts follow each
    /// other, nothing where one code holds all. The fountain of Crypto-psbt counts on
    /// and is never whole, so it says nothing either (`is_infinite`,
    /// src/gui/components/qrcode.py:246-275). The legacy adds " Click to expand and
    /// control." to both, the control its QR code has and the port has not.
    pub note: String,
    /// The part on the screen, from 1. Of the fountain: the number of its sequence, as
    /// the fragment says it (`UR:CRYPTO-PSBT/<seq>-<seq_len>/`).
    pub part: usize,
    /// How many parts there are: `n`, or the length of the sequence of the fountain.
    pub total: usize,
}

/// An armed signed-transaction QR encoder together with whether its whole single-frame
/// representation fits under [`QR_MAX_SINGLE_LEN`]. Computing `whole` once when armed lets
/// [`SignedPsbtQr::index_at`] answer `(part, total)` without allocating or formatting a
/// frame, while [`SignedPsbtQr::frame_at`] builds directly on `index_at` so the index and
/// the frame share one rule.
struct SignedPsbtQr {
    qr: PsbtQr,
    whole: bool,
}

impl SignedPsbtQr {
    fn new(qr: PsbtQr) -> Self {
        let whole = qr
            .full(Some(QR_MAX_SINGLE_LEN))
            .map(Zeroizing::new)
            .is_some();
        Self { qr, whole }
    }

    fn index_at(&self, tick: usize) -> (usize, usize) {
        if self.whole {
            return (1, 1);
        }
        let total = self.qr.seq_len();
        if total <= 1 {
            return (1, 1);
        }
        let part = if self.qr.format() == QrFormat::CryptoPsbt {
            tick.saturating_add(1)
        } else {
            tick % total + 1
        };
        (part, total)
    }

    fn frame_at(&self, tick: usize) -> QrFrame {
        let (part, total) = self.index_at(tick);
        if total == 1 {
            let text = if self.whole {
                self.qr
                    .full(Some(QR_MAX_SINGLE_LEN))
                    .unwrap_or_else(|| self.qr.part_at(0))
            } else {
                self.qr.part_at(0)
            };
            return QrFrame {
                text,
                note: String::new(),
                part,
                total,
            };
        }
        let note = if self.qr.format() == QrFormat::CryptoPsbt {
            String::new()
        } else {
            format!("Part {part} of {total}.")
        };
        QrFrame {
            text: self.qr.part_at(tick),
            note,
            part,
            total,
        }
    }
}

#[derive(Deserialize, Clone, Debug, PartialEq)]
pub struct State {
    pub screen: Option<String>,
    #[serde(default)]
    pub title: Option<String>,
    #[serde(default)]
    pub note: Option<String>,
    #[serde(default)]
    pub message: Option<String>,
    #[serde(default)]
    pub modal: bool,
    #[serde(default)]
    pub menu: Option<String>,
    #[serde(default)]
    pub buttons: Vec<String>,
    #[serde(default)]
    pub with_cancel: bool,
}

#[derive(Deserialize, Clone, Debug, PartialEq)]
pub struct MenuItem {
    #[serde(default)]
    pub repeat: Option<String>,
    /// The line the legacy shows where the repeated entry has nothing to repeat over
    /// (`load_files`, src/keystore/flash.py:281).
    #[serde(default)]
    pub empty_section: Option<String>,
    #[serde(default)]
    pub section: Option<String>,
    #[serde(default)]
    pub label: Option<String>,
    #[serde(default)]
    pub value: Option<J>,
    #[serde(default)]
    pub color: Option<String>,
    #[serde(default)]
    pub when: Option<J>,
    #[serde(default)]
    pub enabled_when: Option<J>,
}

#[derive(Deserialize, Clone, Debug, PartialEq)]
pub struct Menu {
    #[serde(default)]
    pub title: Option<String>,
    #[serde(default)]
    pub note: Option<String>,
    #[serde(default)]
    pub items: Vec<MenuItem>,
    #[serde(default)]
    pub back: Option<J>,
}

enum MenuRow {
    Section(String),
    Button(Button),
    Spacer,
}

#[derive(Deserialize, Clone, Debug, PartialEq)]
pub struct Transition {
    pub from: String,
    #[serde(rename = "do", default)]
    pub do_: Option<String>,
    #[serde(default)]
    pub arg: Option<String>,
    #[serde(default)]
    pub to: Option<String>,
    #[serde(default = "default_depth")]
    pub depth: J,
    #[serde(default)]
    pub push: Option<String>,
    #[serde(default)]
    pub when: Option<J>,
    #[serde(default)]
    pub set: Vec<J>,
    #[serde(default)]
    pub host_result: Option<String>,
    #[serde(default)]
    pub pipeline: Option<String>,
    #[serde(default)]
    pub error: Option<String>,
}

fn default_depth() -> J {
    J::from(1)
}

#[derive(Deserialize, Clone, Debug)]
pub struct Story {
    pub id: String,
    pub title: String,
    #[serde(default)]
    pub tags: Vec<String>,
    #[serde(default)]
    pub setup: J,
    #[serde(default)]
    pub steps: Vec<J>,
}

#[derive(Deserialize)]
pub struct Spec {
    pub legacy_commit: String,
    pub template_to_legacy_class: BTreeMap<String, String>,
    pub network_names: BTreeMap<String, String>,
    #[serde(default)]
    pub network_short_names: BTreeMap<String, String>,
    pub default_variables: BTreeMap<String, J>,
    pub states: BTreeMap<String, State>,
    pub menus: BTreeMap<String, Menu>,
    pub transitions: Vec<Transition>,
    pub pipelines: BTreeMap<String, J>,
    pub commands: BTreeMap<String, J>,
    pub symbol_aliases: BTreeMap<String, String>,
    #[serde(default)]
    pub theme: J,
    #[serde(default)]
    pub templates: BTreeMap<String, J>,
    /// The user stories, which the tests replay. A firmware embeds none of them.
    #[serde(default)]
    pub stories: Vec<Story>,
    /// What the spec records of its test mnemonic (`test_mnemonic` of the stories: the phrase,
    /// the fingerprint, the one xpub it holds, and what its screens of a master public key
    /// show, by network and derivation).
    pub test_mnemonic: BTreeMap<String, J>,
}

impl Spec {
    pub fn load() -> Spec {
        serde_json::from_str(SPEC_JSON).expect("rust/model/spec.json must parse (run tools/compile_spec.py)")
    }

    /// A text the spec records of its test mnemonic under `key`.
    pub fn test_vector(&self, key: &str) -> Option<&str> {
        self.test_mnemonic.get(key).and_then(|v| v.as_str())
    }
}

// ---------------------------------------------------------------- variables
#[derive(Clone, Debug, PartialEq)]
pub enum Var {
    Null,
    Bool(bool),
    Int(i64),
    Str(String),
    List(Vec<String>),
}

/// The text of a variable is wiped where it is before the variable is let go of: a
/// variable may hold a secret for a time (the PIN, a passphrase, the words of a key), and
/// the block of it would keep it otherwise until the allocator hands it out again.
impl Drop for Var {
    fn drop(&mut self) {
        match self {
            Var::Str(s) => s.zeroize(),
            Var::List(items) => {
                for item in items.iter_mut() {
                    item.zeroize();
                }
            }
            Var::Null | Var::Bool(_) | Var::Int(_) => {}
        }
    }
}

impl Var {
    pub fn from_json(v: &J) -> Var {
        match v {
            J::Null => Var::Null,
            J::Bool(b) => Var::Bool(*b),
            J::Number(n) => Var::Int(n.as_i64().unwrap_or(0)),
            J::String(s) => Var::Str(s.clone()),
            J::Array(a) => Var::List(a.iter().filter_map(|x| x.as_str().map(str::to_string)).collect()),
            J::Object(_) => Var::Null,
        }
    }
    fn as_str(&self) -> String {
        match self {
            Var::Str(s) => s.clone(),
            Var::Int(i) => i.to_string(),
            Var::Bool(b) => b.to_string(),
            _ => String::new(),
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum Val {
    Null,
    Bool(bool),
    Int(i64),
    Str(String),
}

/// The text a row was given for an action (`$pin`, `$text`) is wiped with the flag, as the
/// text of a [`Var`] is.
impl Drop for Val {
    fn drop(&mut self) {
        if let Val::Str(s) = self {
            s.zeroize();
        }
    }
}

impl Val {
    fn from_var(v: &Var) -> Val {
        match v {
            Var::Null => Val::Null,
            Var::Bool(b) => Val::Bool(*b),
            Var::Int(i) => Val::Int(*i),
            Var::Str(s) => Val::Str(s.clone()),
            Var::List(_) => Val::Null,
        }
    }
    fn from_json(v: &J) -> Val {
        match v {
            J::Null => Val::Null,
            J::Bool(b) => Val::Bool(*b),
            J::Number(n) => Val::Int(n.as_i64().unwrap_or(0)),
            J::String(s) => Val::Str(s.clone()),
            _ => Val::Null,
        }
    }
    fn cmp(&self, other: &Val, op: &str) -> bool {
        use Val::*;
        match (self, other) {
            (Int(a), Int(b)) => match op {
                "==" => a == b,
                "!=" => a != b,
                ">" => a > b,
                "<" => a < b,
                ">=" => a >= b,
                "<=" => a <= b,
                _ => false,
            },
            (Str(a), Str(b)) => match op {
                "==" => a == b,
                "!=" => a != b,
                _ => false,
            },
            (Bool(a), Bool(b)) => match op {
                "==" => a == b,
                "!=" => a != b,
                _ => false,
            },
            (Null, Null) => op == "==",
            _ => op == "!=",
        }
    }
}

// --------------------------------------------------------------- guard eval
pub fn eval(expr: &J, vars: &BTreeMap<String, Var>, flags: &BTreeMap<String, Val>) -> bool {
    let arr = match expr.as_array() {
        Some(a) if !a.is_empty() => a,
        _ => return expr.as_bool().unwrap_or(true),
    };
    let head = arr[0].as_str().unwrap_or("");
    match head {
        "and" => arr[1..].iter().all(|e| eval(e, vars, flags)),
        "or" => arr[1..].iter().any(|e| eval(e, vars, flags)),
        "not" => !eval(&arr[1], vars, flags),
        "flag" | "lit" | "var" => value_of(expr, vars, flags).truthy(),
        _ => {
            // comparison
            let a = value_of(&arr[1], vars, flags);
            let b = value_of(&arr[2], vars, flags);
            a.cmp(&b, head)
        }
    }
}

impl Val {
    fn truthy(&self) -> bool {
        !matches!(self, Val::Null | Val::Bool(false) | Val::Int(0)) && self.as_str() != ""
    }
    fn as_str(&self) -> String {
        match self {
            Val::Str(s) => s.clone(),
            Val::Int(i) => i.to_string(),
            Val::Bool(b) => b.to_string(),
            Val::Null => String::new(),
        }
    }
}

fn value_of(node: &J, vars: &BTreeMap<String, Var>, flags: &BTreeMap<String, Val>) -> Val {
    let arr = match node.as_array() {
        Some(a) if !a.is_empty() => a,
        _ => return Val::from_json(node),
    };
    match arr[0].as_str().unwrap_or("") {
        "var" => {
            let name = arr[1].as_str().unwrap_or("");
            if let Some(v) = flags.get(name) {
                v.clone()
            } else if name == "pin" {
                // the PIN being typed shadows the stored one (see Python spec.py)
                flags.get("$pin").cloned().unwrap_or_else(|| vars.get(name).map(Val::from_var).unwrap_or(Val::Null))
            } else {
                vars.get(name).map(Val::from_var).unwrap_or(Val::Null)
            }
        }
        "lit" => Val::from_json(&arr[1]),
        "flag" => flags.get(arr[1].as_str().unwrap_or("")).cloned().unwrap_or(Val::Bool(false)),
        _ => Val::Null,
    }
}

// ------------------------------------------------------------------ helpers
pub fn alias(label: &str, spec: &Spec) -> String {
    spec.symbol_aliases.get(label).cloned().unwrap_or_else(|| label.to_string())
}

pub fn is_symbol(c: char) -> bool {
    ('\u{F000}'..='\u{F0FF}').contains(&c)
}

/// The wallet type the legacy application recommends for a derivation (create_wallet of
/// src/apps/xpubs/xpubs.py): Nested Segwit (ypub) for a path that starts with 49h, Native Segwit
/// (zpub) for one that starts with 84h, else Taproot when the path holds /86h/, Legacy when it
/// holds /44h/; None for any other path (multisig). The same rule as recommended_type in the
/// Python spec model.
pub fn recommended_type(derivation: &str) -> Option<&'static str> {
    let path = derivation.trim_end_matches('/');
    let elements: Vec<&str> = if let Some(rest) = path.strip_prefix("m/") { rest.split('/').collect() } else { path.split('/').collect() };
    let first = elements.first().copied().unwrap_or("");
    let purpose = if first.ends_with(['h', 'H', '\'']) { &first[..first.len() - 1] } else { "" };
    if purpose == "49" {
        return Some("ypub");
    }
    if purpose == "84" {
        return Some("zpub");
    }
    if path.contains("/86h/") {
        return Some("taproot");
    }
    if path.contains("/44h/") {
        return Some("legacy");
    }
    None
}

/// The number typed on a numeric screen, as the legacy reads it (`int(text)`: a number as
/// large as was typed). Digits alone are a number; one too large for the model to hold is
/// the largest it holds: the legacy refuses an account number and an index of BIP-85 from
/// 2^31 on, and so the model does (`saves`), where a number read as zero was written as the
/// file of the account or the index 0, with a success shown. Anything else is `None`.
pub fn typed_number(text: &str) -> Option<i64> {
    if text.is_empty() || !text.bytes().all(|byte| byte.is_ascii_digit()) {
        return None;
    }
    Some(text.parse::<i64>().unwrap_or(i64::MAX))
}

/// The derivation the custom derivation screen of the legacy application builds from the keys
/// typed on its keyboard (DerivationScreen.cb): a key is added, except that "h" after a digit
/// adds "h/", and "/" is added only after a digit or an "h". The same rule as typed_path in the
/// Python spec model.
pub fn typed_path(keys: &str) -> String {
    let mut text = String::new();
    for c in keys.chars() {
        let last = text.chars().last().unwrap_or('/');
        if c == 'h' {
            if last.is_ascii_digit() {
                text.push_str("h/");
            }
        } else if c == '/' {
            if last.is_ascii_digit() || last == 'h' {
                text.push('/');
            }
        } else {
            text.push(c);
        }
    }
    format!("m/{}", text)
}

/// Comparable form of a button label: symbols and whitespace removed; a label made only of symbols stays.
pub fn normalize_label(label: &str) -> String {
    let stripped: String = label.chars().filter(|c| !is_symbol(*c) && !c.is_whitespace()).collect();
    if stripped.is_empty() { label.to_string() } else { stripped }
}

pub fn template(text: &str, vars: &BTreeMap<String, Var>, spec: &Spec) -> String {
    let mut out = String::new();
    let mut rest = text;
    while let Some(start) = rest.find("{{") {
        out.push_str(&rest[..start]);
        let after = &rest[start + 2..];
        match after.find("}}") {
            Some(end) => {
                let key = after[..end].trim();
                out.push_str(&lookup(key, vars, spec));
                rest = &after[end + 2..];
            }
            None => {
                out.push_str(&rest[start..]);
                rest = "";
            }
        }
    }
    out.push_str(rest);
    out
}

fn lookup(key: &str, vars: &BTreeMap<String, Var>, spec: &Spec) -> String {
    // network names come from the compiled spec (spec/menus.json), never from a table here
    let net = || vars.get("network").map(|v| v.as_str()).unwrap_or_default();
    match key {
        "network_name" => spec.network_names.get(&net()).cloned().unwrap_or_else(|| net()),
        "network_short" => spec.network_short_names.get(&net()).cloned().unwrap_or_else(|| net()),
        "coin" => match net().as_str() {
            "test" | "regtest" | "signet" | "liquidtestnet" | "elementsregtest" => "1".to_string(),
            _ => "0".to_string(),
        },
        _ => match vars.get(key) {
            Some(Var::Str(s)) => s.clone(),
            Some(v) if !v.as_str().is_empty() => v.as_str(),
            _ => format!("{{{{{}}}}}", key),
        },
    }
}

// ------------------------------------------------------------------ snapshot
#[derive(Clone, Debug, PartialEq)]
pub struct Button {
    pub text: String,
    pub value: Option<J>,
}

/// The transaction a review showed, and what it showed of it.
#[derive(Clone, Debug, PartialEq, Eq)]
struct Reviewed {
    /// The digest of the bytes the wallet read and will sign.
    digest: [u8; 32],
    /// The lines of the two pages, as the review gave them.
    page: Vec<String>,
    page2: Vec<String>,
}

/// The confirmation the user gave at the confirmation of a transaction.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Confirmation {
    /// The transaction it names: the digest of the bytes the wallet read.
    pub digest: [u8; 32],
    /// The page that was up (`true`: the details) and its row at the top of the screen.
    pub details: bool,
    pub first: usize,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Snapshot {
    pub template: String,
    pub legacy_class: String,
    pub title: String,
    pub note: String,
    pub message: String,
    pub labels: Vec<String>,
    pub buttons: Vec<Button>,
    pub popup: bool,
    pub state: String,
}

#[derive(Clone, Debug)]
pub enum Action {
    Click(String),
    Pin(String),
    Text(String),
    Digits(String),
    Mnemonic(String),
    Key(String),
    Host { request: String, confirm: Option<String> },
    /// A frame the camera read, while the device is on its scan screen (`qrhost`).
    Scan(String),
}

impl Action {
    pub fn kind(&self) -> &'static str {
        match self {
            Action::Click(_) => "click",
            Action::Pin(_) => "pin",
            Action::Text(_) => "text",
            Action::Digits(_) => "digits",
            Action::Mnemonic(_) => "mnemonic",
            Action::Key(_) => "key",
            Action::Host { .. } => "host",
            Action::Scan(_) => "scan",
        }
    }
}

// -------------------------------------------------------------------- clock
/// The time the model needs: the timing of an animated signed-transaction QR code
/// ([`Model::signed_psbt_frame`]), and the fallback seed of a shuffled keypad when the model has
/// no [`RandomBytes`] source or when that source returns `false`. With the `std` feature the model
/// reads the system clock (`SystemClock`); without it there is no clock to read and the caller
/// supplies one in [`Model::with_clock`] (or [`Model::with_crypto`], [`Model::with_storage`],
/// [`Model::with_random_bytes`]).
///
/// The model asks for a `Send` clock: the simulator shares one model between its threads.
pub trait Clock: Send {
    /// Nanoseconds since the Unix epoch, or any other number that changes on every call.
    fn now_ns(&mut self) -> u64;
}

/// The clock of the host: the system clock (`std` only).
#[cfg(feature = "std")]
pub struct SystemClock;

#[cfg(feature = "std")]
impl Clock for SystemClock {
    fn now_ns(&mut self) -> u64 {
        std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_nanos() as u64).unwrap_or(0)
    }
}

// -------------------------------------------------------------------- model
/// Who says whether a PIN entry is the right one: the variables, where the keystore keeps
/// nothing or the screen asks for a PIN no row judges; the keystore, where the screen has a
/// row `correct` and a row `wrong`; or nobody, where the keystore was asked and did not
/// answer: no row is taken then (`Model::find_transition`).
#[derive(Clone, Copy, PartialEq)]
enum PinVerdict {
    Variables,
    Right,
    Wrong,
    Refused,
}

pub struct Model {
    pub spec: Spec,
    pub vars: BTreeMap<String, Var>,
    pub stack: Vec<String>,
    pub state: String,
    pub trace: Vec<Snapshot>,
    pub host_result: Option<String>,
    pipeline_stages: Vec<String>,
    pipeline_after: Option<String>,
    in_host_request: bool,
    as_popup: bool,
    host_cmd: Option<String>,
    /// keys of the screen's button map in the order they are shown (a shuffled keypad changes
    /// them every time the screen is shown), empty when the spec order is used
    pad: Vec<String>,
    pad_seq: u64,
    /// fallback seed of a shuffled keypad when no [`RandomBytes`] source fills (see [`Clock`]),
    /// and what says which part of a code the screen shows: behind a cell, as the screen is drawn
    /// from the model as it stands ([`Model::signed_psbt_frame`])
    clock: RefCell<Box<dyn Clock>>,
    /// optional source of random bytes for a shuffled keypad (see [`RandomBytes`]); `None` keeps
    /// the clock's order
    random: Option<Box<dyn RandomBytes>>,
    /// the wallet that answers what needs a key (see [`Crypto`])
    crypto: Box<dyn Crypto>,
    /// the card the files are saved to (see [`Storage`])
    storage: Box<dyn Storage>,
    /// the smartcard the key of the keystore can live on (see [`Smartcard`])
    smartcard: Box<dyn Smartcard>,
    /// the keystore at rest: the PIN, its count of attempts and the keys of the internal
    /// flash (see [`KeyStore`]). [`AbsentKeyStore`] where none is given: the device of
    /// today, which the model asks nothing and whose variables stand for what a keystore
    /// would keep (`Model::keystore_opens`)
    keystore: Box<dyn KeyStore>,
    /// the old PIN of a change in course, from the screen that asked for it until the row
    /// that sets the new one, where the keystore asks for it again ([`KeyStore::change_pin`]).
    /// What the local of the legacy holds meanwhile (`change_pin`, src/keystore/ram.py:353-365),
    /// and let go of as soon as the flow leaves its screens
    old_pin: Option<Zeroizing<String>>,
    /// the file a prompt of the card asks of the user while the prompt is up: the save
    /// and the place of the file among its files (see `saves`)
    card_ask: Option<(Save, usize)>,
    /// the files of the card the card host lists, from the click on its button to the
    /// choice of a file (see `sdhost`)
    card_files: Vec<String>,
    /// the file of the card a request was opened from, while it runs and until the
    /// answer the card got is let go of
    sd_file: Option<String>,
    /// the answer of the request of the card while the user is asked about a file that
    /// is there already: the name it would be written under, and what
    sd_answer: Option<(String, Zeroizing<String>)>,
    /// the reader of the code the camera is scanning, a frame at a time (see `qrhost`)
    qr_decoder: PsbtQrDecoder,
    /// the form of the code a request of the host was read from, from the scan that read
    /// it until its answer is let go of: the answer goes back as a code in that form
    qr_code: Option<QrFormat>,
    /// why the last frame of a scan was not taken, from that call to the next, for the
    /// acknowledgement of the line that brought it (`qrhost`)
    qr_last_refused: Option<ScanRefused>,
    /// the frames and the bytes the scan took, from its screen to its end (`qrhost`)
    qr_frames: usize,
    qr_fed: usize,
    /// what the smartcard said to the guard of a row that reads the data on it, from the
    /// guard until `act` reads it back (see `smartcard_step`)
    card_refused: Option<SmartcardError>,
    /// the words the smartcard gave to the row that reaches the alert of the loaded key,
    /// kept until the row that loads them into the wallet (see `smartcard_step`)
    card_key: Option<Zeroizing<String>>,
    /// the request of the host without its command word, while one is under way
    host_args: Zeroizing<String>,
    /// what the wallet read in the request under way, as the guard flags name it
    host_flags: BTreeMap<String, Val>,
    /// a sign request of the host was read and is not signed yet
    review_open: bool,
    /// the transaction the review showed, by the digest of the bytes the wallet read, and
    /// what it showed of it: what a confirmation names, and is given on
    reviewed: Option<Reviewed>,
    /// the confirmation the user gave at the confirmation of a transaction. It lives for
    /// the action that gave it: every other action starts without one (a lock, the end of
    /// the request, a wipe), and the signature spends it
    confirmed: Option<Confirmation>,
    /// what a sign request of the host was signed to, until its request is closed; a
    /// request that shows an address sets it to what the host gets, however its screen
    /// closes
    answer_signed: Option<String>,
    /// what the variables a wallet's screens share were before the popup of a request
    /// wrote the wallet of the request into them ([`Model::WALLET_VARS`]); put back when
    /// the request is over
    wallet_under: Option<[Option<Var>; Model::WALLET_VARS.len()]>,
    /// the input screens on which text was typed since each was entered from another screen:
    /// what such a screen holds when its button is tapped is what was typed on it. A screen of
    /// the legacy starts with its suggestion (`InputScreen.__init__`,
    /// src/gui/screens/input.py:109-135), which the passphrase screen has none of (`get_input`,
    /// src/gui/async_gui.py:85-97)
    typed_on: BTreeSet<String>,
    /// True while the device is closed to its host: from its start until the PIN is set
    /// or entered, from "Lock device" until the PIN is entered again, and for as long as
    /// the way to the export of the key asks for it. The legacy enables its hosts from its
    /// menus once the keystore is unlocked (`initmenu`, `mainmenu`, src/specter.py:243-247, :334-338)
    /// and disables them when the device is locked (`lock`, :629-635); until then nothing
    /// of the host reaches an app.
    host_closed: bool,
    /// what the model holds of what the card keeps for the key of the device: the wallets
    /// the host brought and the name of the device (`kept`)
    kept: kept::Kept,
    /// the transaction that was signed, as the code of `alert.tx_signed` shows it
    /// ([`Model::set_signed_psbt`])
    signed_psbt: Option<Zeroizing<Vec<u8>>>,
    /// the form of that code: the entry taken on `menu.sd_qr_format`, Text until then
    sd_qr_format: QrFormat,
    /// the encoder of the code, made as `alert.tx_signed` is entered
    psbt_qr: Option<SignedPsbtQr>,
    /// the clock of the model at that moment: the frames of the code are counted from it
    qr_opened_ns: u64,
    device_wallet_descriptor: Option<String>,
}

impl Model {
    /// The variables the screens of a wallet share: the wallet, the place in it the
    /// address screen is at, the address, and what the device says of the wallet.
    const WALLET_VARS: [&str; 5] = ["wallet.name", "index", "branch", "address", "policy"];

    /// The model with the clock of the host. `std` only: the simulator and the tests use it.
    #[cfg(feature = "std")]
    pub fn new(spec: Spec, start: &str, variables: BTreeMap<String, Var>) -> Model {
        Model::with_clock(spec, start, variables, Box::new(SystemClock))
    }

    /// The model with the clock of the caller (see [`Clock`]) and the recorded answers of
    /// the spec for a wallet ([`VectorCrypto`]). Without the `std` feature this is the
    /// only constructor besides [`Model::with_crypto`].
    pub fn with_clock(spec: Spec, start: &str, variables: BTreeMap<String, Var>, clock: Box<dyn Clock>) -> Model {
        let crypto = Box::new(VectorCrypto::new(&spec));
        Model::with_parts(
            spec,
            start,
            variables,
            clock,
            crypto,
            Box::new(MemoryCard::new()),
            Box::new(AbsentSmartcard::new()),
            None,
        )
    }

    /// The model with the clock of the caller and the wallet of the caller (see [`Crypto`]).
    /// The card is the stand-in of the characterization builds ([`MemoryCard`]): there,
    /// and empty.
    pub fn with_crypto(spec: Spec, start: &str, variables: BTreeMap<String, Var>, clock: Box<dyn Clock>, crypto: Box<dyn Crypto>) -> Model {
        Model::with_parts(
            spec,
            start,
            variables,
            clock,
            crypto,
            Box::new(MemoryCard::new()),
            Box::new(AbsentSmartcard::new()),
            None,
        )
    }

    /// The model with the card of the caller too (see [`Storage`]): the card of a host
    /// image, the slot of a board, or none ([`AbsentCard`]).
    pub fn with_storage(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
        storage: Box<dyn Storage>,
    ) -> Model {
        Model::with_parts(
            spec,
            start,
            variables,
            clock,
            crypto,
            storage,
            Box::new(AbsentSmartcard::new()),
            None,
        )
    }

    /// The model with a source of random bytes for its shuffled keypads too (see
    /// [`RandomBytes`]). The source is installed before the first screen is entered, so a boot
    /// onto a PIN screen draws its first layout from it rather than from the clock.
    pub fn with_random_bytes(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
        storage: Box<dyn Storage>,
        random: Box<dyn RandomBytes>,
    ) -> Model {
        Model::with_parts(
            spec,
            start,
            variables,
            clock,
            crypto,
            storage,
            Box::new(AbsentSmartcard::new()),
            Some(random),
        )
    }

    /// The model with the smartcard of the caller too (see [`Smartcard`]): the card of a
    /// transcript that was recorded ([`RecordedSmartcard`]), or none ([`AbsentSmartcard`]).
    #[cfg(feature = "std")]
    pub fn with_smartcard(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
        storage: Box<dyn Storage>,
        smartcard: Box<dyn Smartcard>,
    ) -> Model {
        Model::with_parts(
            spec, start, variables, clock, crypto, storage, smartcard, None,
        )
    }

    /// The model with every part of it given: the spec, the screen it starts on, the
    /// variables that differ from the spec's, its clock, its wallet, its card, its
    /// smartcard and its optional keypad random source. The keystore at rest is the one
    /// that keeps nothing ([`AbsentKeyStore`]).
    #[allow(clippy::too_many_arguments)]
    fn with_parts(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
        storage: Box<dyn Storage>,
        smartcard: Box<dyn Smartcard>,
        random: Option<Box<dyn RandomBytes>>,
    ) -> Model {
        Model::with_every_part(spec, start, variables, clock, crypto, storage, smartcard, random, None)
    }

    /// The model with the keystore at rest of the caller too (see [`KeyStore`]): the one over
    /// an image of the flash, a keystore in memory ([`MemoryKeyStore`]), or none
    /// ([`AbsentKeyStore`]). The keystore is read before the first screen is entered, so a
    /// boot asks for the PIN a locked keystore keeps, warns of spent attempts, or lets a PIN
    /// be chosen ([`Model::keystore_opens`]). The card is the caller's; there is no smartcard.
    pub fn with_keystore(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
        storage: Box<dyn Storage>,
        keystore: Box<dyn KeyStore>,
    ) -> Model {
        Model::with_every_part(
            spec,
            start,
            variables,
            clock,
            crypto,
            storage,
            Box::new(AbsentSmartcard::new()),
            None,
            Some(keystore),
        )
    }

    #[allow(clippy::too_many_arguments)]
    fn with_every_part(
        spec: Spec,
        start: &str,
        variables: BTreeMap<String, Var>,
        clock: Box<dyn Clock>,
        crypto: Box<dyn Crypto>,
        storage: Box<dyn Storage>,
        smartcard: Box<dyn Smartcard>,
        random: Option<Box<dyn RandomBytes>>,
        keystore: Option<Box<dyn KeyStore>>,
    ) -> Model {
        let mut vars = BTreeMap::new();
        for (k, v) in &spec.default_variables {
            vars.insert(k.clone(), Var::from_json(v));
        }
        vars.extend(variables);
        let mut m = Model {
            spec,
            vars,
            stack: vec![],
            state: String::new(),
            trace: vec![],
            host_result: None,
            pipeline_stages: vec![],
            pipeline_after: None,
            in_host_request: false,
            as_popup: false,
            host_cmd: None,
            pad: vec![],
            pad_seq: 0,
            clock: RefCell::new(clock),
            random,
            crypto,
            storage,
            smartcard,
            keystore: keystore.unwrap_or_else(|| Box::new(AbsentKeyStore::new())),
            old_pin: None,
            card_ask: None,
            card_files: vec![],
            sd_file: None,
            sd_answer: None,
            qr_decoder: PsbtQrDecoder::new(),
            qr_code: None,
            qr_last_refused: None,
            qr_frames: 0,
            qr_fed: 0,
            card_refused: None,
            card_key: None,
            host_args: Zeroizing::new(String::new()),
            host_flags: BTreeMap::new(),
            review_open: false,
            reviewed: None,
            confirmed: None,
            answer_signed: None,
            wallet_under: None,
            typed_on: BTreeSet::new(),
            host_closed: Model::waits_for_pin(start),
            kept: kept::Kept::default(),
            signed_psbt: None,
            sd_qr_format: QrFormat::Text,
            psbt_qr: None,
            qr_opened_ns: 0,
            device_wallet_descriptor: None,
        };
        // the keystore at rest is read before the first row is taken: the rows of the boot
        // choose the screen from what it keeps
        m.keystore_opens();
        m.enter(start, 1, "", None);
        m
    }

    /// Reads the keystore at rest as at a boot, before a row is taken: what it keeps is what
    /// the variables say from here, and the rows of the boot choose the screen from them (the
    /// PIN is asked, the spent attempts are warned of, or a PIN is chosen). A keystore that
    /// keeps nothing is asked nothing: its variables stand as they were given. A keystore
    /// that cannot be read is a device that waits for its PIN, closed to its host: never a
    /// start without the PIN (docs/research/2026-12-13-keystore-at-rest.md, section 3.1, T3).
    fn keystore_opens(&mut self) {
        if self.keystore.keeps_nothing() {
            return;
        }
        let (pin_set, left, max, files) = match self.keystore.open() {
            Ok(Opened::Locked { left, max, files }) => (true, i64::from(left), i64::from(max), files),
            // a corrupt keystore wiped itself and the device starts as new: the alert of the
            // legacy for it is not shown (a finding on #338, the row S4)
            Ok(Opened::Fresh) | Ok(Opened::Corrupt) => (false, 0, 0, Vec::new()),
            Err(_) => {
                self.set("pin_set", Var::Bool(true));
                return;
            }
        };
        let max = if pin_set { max } else { self.int_var("attempts_max").max(1) };
        let left = if pin_set { left } else { max };
        self.set("pin_set", Var::Bool(pin_set));
        self.set("attempts_max", Var::Int(max));
        self.set("attempts_left", Var::Int(left));
        // a key saved to the flash is a file of the keystore (`is_key_saved`,
        // src/keystore/flash.py:246-250)
        self.set("key_saved", Var::Bool(!files.is_empty()));
        self.set("key files", Var::List(files));
    }

    /// Who says whether a PIN entry is the right one: the variables, where the keystore keeps
    /// nothing or the screen asks for a PIN no row judges; the keystore, where the screen has
    /// a row `correct` and a row `wrong`; or nobody, where the keystore was asked and did not
    /// answer: no row is taken then (`Model::find_transition`).

    /// Asks the keystore for a PIN entry, once for the action: it spends an attempt before it
    /// looks at the PIN, as the legacy does (`_unlock`, src/keystore/flash.py:115-125). The
    /// count is what the keystore says: for a wrong PIN the rows read the count before the
    /// entry and take one off themselves, so one more than it has left is written; for the
    /// last attempt, or a keystore that found itself corrupt and wiped itself, none is left,
    /// and the row of the critical alert is the one the rows take. The PIN goes in by
    /// reference and is not kept.
    fn keystore_verdict(&mut self, pin: &str) -> PinVerdict {
        match self.keystore.verify(pin) {
            Ok(Attempt::Verified) => PinVerdict::Right,
            Ok(Attempt::Wrong { left, max }) => {
                self.set("attempts_max", Var::Int(i64::from(max)));
                self.set("attempts_left", Var::Int(i64::from(left) + 1));
                PinVerdict::Wrong
            }
            Ok(Attempt::Exhausted) | Ok(Attempt::Corrupt) => {
                self.set("attempts_left", Var::Int(0));
                PinVerdict::Wrong
            }
            // nothing is counted by the model, and nothing of the PIN is kept
            Err(_) => PinVerdict::Refused,
        }
    }

    /// What a row asks of the keystore at rest, asked before anything of the row is set: the
    /// rows that start the device over take the folder of the keystore off first (a wipe after
    /// the last attempt, src/specter.py:133-136; the wipe of the user, :599-606); the screen
    /// that confirms a PIN sets it in the keystore, or changes it where the old one was asked
    /// (`setup_pin`, src/keystore/ram.py:289-294; `change_pin`, :351-365); the screen that
    /// asked for the old PIN keeps it until then. A key is saved to the flash here, under the
    /// name typed and with the words of the wallet, before the alert that says so: on the
    /// Done of the name, or on the Confirm that answers the question about a file that is
    /// there already, and nowhere where the user chose the SD card (`save_mnemonic`,
    /// src/keystore/flash.py:216-243). A file chosen on the list is removed here before the
    /// alert that says so, `chosen` being the file the list gave, and only a file of the
    /// keystore (`delete_mnemonic`, :294-306). The legacy takes no empty name
    /// (`min_length=1`, :315), and a keystore without a PIN has no `enc_secret` to seal
    /// with (`is_ready`, :100-107): both refuse. A keystore that keeps nothing is asked
    /// nothing: the variables stand for what it would keep. A keystore that refuses refuses
    /// the row: nothing is set and the screen does not change, so no success screen stands for
    /// what was not kept (section 2.4 of the design).
    fn keystore_step(&mut self, t: &Transition, action: &Action, from: &str, chosen: Option<&J>) -> Result<(), String> {
        if self.keystore.keeps_nothing() {
            return Ok(());
        }
        if t.to.as_deref() == Some("boot") && matches!(from, "alert.critical_wipe" | "prompt.wipe") {
            return self.keystore.wipe().map_err(|refused| format!("the keystore refused the wipe: {refused}"));
        }
        if t.to.as_deref() == Some("alert.key_stored") && self.str_var("media") != "sd" {
            let name = self.str_var("seed name");
            let words = Zeroizing::new(self.crypto.phrase()?);
            return self
                .keystore
                .save_words(&name, &words)
                .map_err(|refused| format!("the keystore refused the save: {refused}"));
        }
        if t.to.as_deref() == Some("alert.key_deleted") {
            let Some(name) = chosen.and_then(J::as_str).and_then(Self::name_of_key_file) else {
                return Err(String::from("the file chosen is not one of the keystore"));
            };
            return self
                .keystore
                .remove(name)
                .map_err(|refused| format!("the keystore refused the delete: {refused}"));
        }
        if from == "settings.device" && t.to.as_deref() == Some("pin.change.old") {
            self.old_pin = None;
        }
        let Action::Pin(pin) = action else { return Ok(()) };
        if from == "pin.change.old" && t.arg.as_deref() == Some("correct") {
            self.old_pin = Some(Zeroizing::new(pin.clone()));
        }
        if from == "pin.setup.confirm" && t.to.as_deref() != Some("alert.pin_mismatch") {
            let refused = |e: KeystoreError| format!("the keystore refused the PIN: {e}");
            if self.str_var("pin_flow") == "change" {
                let Some(old) = self.old_pin.take() else {
                    return Err("the old PIN of this change was not asked for".into());
                };
                self.keystore.change_pin(&old, pin).map_err(refused)?;
            } else {
                self.keystore.set_pin(pin).map_err(refused)?;
            }
        }
        Ok(())
    }

    /// Whether a screen is one where the device waits for the PIN that opens it to its
    /// host: its start, and the screens the PIN flow of the boot and of the lock is made
    /// of, the ones a wrong PIN leads to included. Not the screen that changes the PIN of
    /// a device already open (`change_pin`, src/keystore/ram.py:351-365, which locks
    /// nothing).
    fn waits_for_pin(state: &str) -> bool {
        matches!(
            state,
            "boot"
                | "pin.setup.choose"
                | "pin.setup.confirm"
                | "alert.pin_mismatch"
                | "pin.enter"
                | "alert.pin_error"
                | "alert.pin_attempts_warning"
                | "alert.critical_wipe"
        )
    }

    /// Whether the device is closed to its host: no request of it is answered and no
    /// screen of it opens until the PIN is set or entered.
    pub fn host_closed(&self) -> bool {
        self.host_closed
    }

    /// The clock the model asks for animated QR timing and as the fallback seed of a shuffled
    /// keypad (see [`Clock`]).
    pub fn set_clock(&mut self, clock: Box<dyn Clock>) {
        *self.clock.borrow_mut() = clock;
    }

    /// The time of the clock of the model.
    fn now_ns(&self) -> u64 {
        self.clock.borrow_mut().now_ns()
    }

    /// Hands the model the transaction that was signed, for the code `alert.tx_signed`
    /// shows of it: what the hosts of the legacy hand `send_data` after they saved it
    /// (the card, src/hosts/sd.py:114-142; the camera, src/hosts/qr.py:1071). The bytes
    /// are the transaction itself, as a file of the card holds it or as `_show_qr`
    /// decodes a base64 of it. The screen shows them in the form chosen on
    /// `menu.sd_qr_format`, in Text until one is.
    ///
    /// The model keeps them from the prompt that offers the code to the alert that shows
    /// it, and lets go of them wiped where that alert is left or the request ends. Over
    /// USB the answer is the PSBT itself and no alert stays up, so nothing is handed to
    /// the model there and no code is made. Nothing handed, the alert is as it was.
    pub fn set_signed_psbt(&mut self, psbt: impl Into<Vec<u8>>) {
        let psbt = psbt.into();
        if psbt.is_empty() {
            self.release_signed_psbt();
            return;
        }
        self.signed_psbt = Some(Zeroizing::new(psbt));
        self.psbt_qr = None;
        if self.state == "alert.tx_signed" {
            self.arm_signed_psbt_qr();
        }
    }

    /// True while the model holds a transaction for the code of `alert.tx_signed`.
    pub fn has_signed_psbt(&self) -> bool {
        self.signed_psbt.is_some()
    }

    /// The frame of the code of the signed transaction that `alert.tx_signed` shows now:
    /// the code, and which part it is. `None` on any other screen, and on the alert where
    /// no transaction was handed to it ([`Model::set_signed_psbt`]).
    ///
    /// A function of the clock of the model alone: a part follows the one before it every
    /// [`DEFAULT_RATE_MS`], counted from the moment the alert was entered, as the QR code
    /// of the legacy animates (`RATE`, `animate`, src/gui/components/qrcode.py:26,145-153).
    /// The same time gives the same frame, and nothing moves on a timer of the model's
    /// own: the screen asks whenever it is drawn.
    pub fn signed_psbt_frame(&self) -> Option<QrFrame> {
        let (qr, tick, _) = self.signed_psbt_clock()?;
        Some(qr.frame_at(tick))
    }

    /// Which part and total of the signed transaction's code `alert.tx_signed` shows now,
    /// without building the code or its note. `None` wherever [`Model::signed_psbt_frame`]
    /// is `None`, and the same `(part, total)` whenever it is `Some`.
    pub fn signed_psbt_frame_index(&self) -> Option<(usize, usize)> {
        let (qr, tick, _) = self.signed_psbt_clock()?;
        Some(qr.index_at(tick))
    }

    /// Milliseconds until the next frame of an animated code on `alert.tx_signed` by the
    /// model's clock now; `None` off the alert, with no signed transaction, or where one
    /// frame holds the whole code (`total <= 1`).
    pub fn signed_psbt_next_frame_ms(&self) -> Option<u64> {
        let (qr, tick, until_next_ms) = self.signed_psbt_clock()?;
        (qr.index_at(tick).1 > 1).then_some(until_next_ms)
    }

    /// Milliseconds until the frame after `shown` is due on `alert.tx_signed`, read from a
    /// single sample of the clock so a boundary crossed between two checks cannot be
    /// missed: `Some(0)` when the clock is already past `shown`, `None` when not animating.
    pub fn signed_psbt_next_frame_after(&self, shown: (usize, usize)) -> Option<u64> {
        let (qr, tick, until_next_ms) = self.signed_psbt_clock()?;
        let now = qr.index_at(tick);
        if now.1 <= 1 {
            return None;
        }
        Some(if now != shown { 0 } else { until_next_ms })
    }

    fn signed_psbt_clock(&self) -> Option<(&SignedPsbtQr, usize, u64)> {
        if self.state != "alert.tx_signed" {
            return None;
        }
        let qr = self.psbt_qr.as_ref()?;
        let elapsed_ms = self.now_ns().saturating_sub(self.qr_opened_ns) / 1_000_000;
        let tick = usize::try_from(elapsed_ms / DEFAULT_RATE_MS).unwrap_or(usize::MAX);
        let until_next_ms = DEFAULT_RATE_MS - (elapsed_ms % DEFAULT_RATE_MS);
        Some((qr, tick, until_next_ms))
    }

    /// The code of the signed transaction as the screen the model came to asks for it:
    /// made as `alert.tx_signed` is entered, its clock starting there; let go of where the
    /// model is on none of the three screens of the way to it, the prompt that offers the
    /// code, the menu of its forms and the alert itself.
    fn show_signed_psbt(&mut self) {
        if self.state == "alert.tx_signed" {
            if self.signed_psbt.is_some() && self.psbt_qr.is_none() {
                self.arm_signed_psbt_qr();
            }
        } else if !matches!(self.state.as_str(), "prompt.sd_saved" | "menu.sd_qr_format") {
            self.release_signed_psbt();
        }
    }

    /// Makes the encoder of the code for the form chosen, with the length of a part the
    /// legacy makes its encoders with (`FRAME_SIZE`; `specte-qr-encode` balances it for
    /// each form as the legacy does), and starts its clock.
    fn arm_signed_psbt_qr(&mut self) {
        self.psbt_qr = self
            .signed_psbt
            .as_deref()
            .and_then(|psbt| PsbtQr::new(self.sd_qr_format, psbt, QR_FRAME_SIZE).ok())
            .map(SignedPsbtQr::new);
        self.qr_opened_ns = self.now_ns();
    }

    /// The transaction held for the code is nobody's any more, and the form is the one
    /// the next code starts from.
    fn release_signed_psbt(&mut self) {
        self.signed_psbt = None;
        self.psbt_qr = None;
        self.sd_qr_format = QrFormat::Text;
    }

    /// Whether the payload is a PSBT, as the card host of the legacy tells one from the
    /// first bytes of the stream (`_show_qr`, src/hosts/sd.py:155-163): a base64 of one
    /// (`cHNi`, `cHNl`), which it decodes before it looks for the magic, or the magic
    /// itself.
    fn payload_is_psbt(&self) -> bool {
        let payload = self.str_var("payload");
        ["cHNi", "cHNl", "psbt", "pset"]
            .iter()
            .any(|head| payload.starts_with(head))
    }

    /// The wallet behind the device (see [`Crypto`]). A wallet swapped in under a model
    /// that already holds a key keeps nothing of what the model did before.
    pub fn set_crypto(&mut self, crypto: Box<dyn Crypto>) {
        self.crypto = crypto;
    }

    /// The card of the device is another one from now on ([`Storage`]): a device with no
    /// slot for it, or one whose slot has no backend yet, gives it [`AbsentCard`], so that
    /// a save shows the error the legacy shows for a missing card. A question a prompt of
    /// the card asked is dropped with the card it was asked of.
    pub fn set_card(&mut self, card: Box<dyn Storage>) {
        self.storage = card;
        self.card_ask = None;
        self.card_files.clear();
    }

    /// The smartcard of the device is another one from now on (see [`Smartcard`]): a card
    /// swapped in under a model keeps nothing of what the model asked of the one before,
    /// and a refusal the card made that no action read yet goes with it.
    pub fn set_smartcard(&mut self, smartcard: Box<dyn Smartcard>) {
        self.smartcard = smartcard;
        self.card_refused = None;
        self.card_key = None;
    }

    /// The answers so far that nothing computed, one line per stand-in (see [`Fallback`]);
    /// empty behind a wallet. The journal of IMP-002: a story says what it passed through.
    #[cfg(feature = "std")]
    pub fn fallbacks(&self) -> Vec<Fallback> {
        // the lines of the wallet, then those of a card that is a stand-in: a write no
        // filesystem took is a line too, never a silent success
        let mut lines = self.crypto.fallbacks();
        lines.extend(self.storage.fallbacks());
        lines.extend(self.smartcard.fallbacks());
        lines
    }

    /// How many answers so far nothing computed.
    #[cfg(feature = "std")]
    pub fn fallback_count(&self) -> usize {
        self.crypto.fallback_count() + self.storage.fallbacks().len() + self.smartcard.fallbacks().len()
    }

    /// True while a host request is waiting for the user to answer a popup.
    pub fn in_host_request(&self) -> bool {
        self.in_host_request
    }

    pub fn host_cmd(&self) -> &str {
        self.host_cmd.as_deref().unwrap_or("")
    }

    /// Close the popup of a finished host request (what "OK" on the last alert does).
    pub fn close_host_popup(&mut self) -> Snapshot {
        self.enter("$pop", 1, "", None)
    }

    pub fn str_var(&self, key: &str) -> String {
        self.vars.get(key).map(|v| v.as_str()).unwrap_or_default()
    }

    /// Scrolls the page of the screen shown by `rows`: what stands below the screen comes
    /// up (`rows` above zero), what stands above it comes down. The page that is up moves,
    /// the one the details switch shows, and never past its last row. `false` where the
    /// screen has no page, or the page is at that end already.
    pub fn scroll(&mut self, rows: i64) -> bool {
        // a finger moves over every screen, and the widgets are built for a page only where
        // the screen has the lines of a review
        if !LINES_ON.contains(&self.state.as_str()) {
            return false;
        }
        let Some(page) = page_of(&self.spec, self, &self.snapshot()) else {
            return false;
        };
        let var = if self.vars.get("details") == Some(&Var::Bool(true)) { "page2 scroll" } else { "page scroll" };
        let now = match self.vars.get(var) { Some(Var::Int(rows)) => *rows, _ => 0 };
        let to = page_window(page.rows.len(), page.shown, now + rows) as i64;
        if to == now {
            return false;
        }
        self.set(var, Var::Int(to));
        true
    }

    /// What was typed on the current screen into the text area a keypad fills, before any
    /// masking: the entry as the model holds it. A device shows only the dots of a PIN; the
    /// digits are still here. Not what is typed on an `input` screen, whose `text` row fills
    /// the variable of that screen (`text_row_buffer`).
    pub fn typed(&self) -> String {
        self.str_var(&self.input_buffer(&self.state))
    }

    fn set(&mut self, key: &str, v: Var) {
        self.vars.insert(key.to_string(), v);
    }

    /// The files the keystore saved on the flash, by the names the legacy lists them under and
    /// in the order of its sort (`load_files`, src/keystore/flash.py:277-292): the list the
    /// model keeps (`key files`), empty where none was saved.
    fn key_files(&self) -> Vec<String> {
        let mut files = match self.vars.get("key files") {
            Some(Var::List(files)) => files.clone(),
            _ => vec![],
        };
        files.sort();
        files
    }

    /// The file of the directory of the keystore that the button of a saved key `name` stands
    /// for, as the spec writes the value of the entry (`file:{{path}}`, spec/menus.json): on
    /// the flash the file is `reckless.<name>` (`fileprefix`, src/keystore/flash.py:208-213).
    fn key_file(name: &str) -> String {
        format!("file:reckless.{name}")
    }

    /// The name a saved key goes under where `file` is the value of its button on the list
    /// ([`Model::key_file`]), and nothing where the file is not one of the keystore.
    fn name_of_key_file(file: &str) -> Option<&str> {
        file.strip_prefix("file:reckless.")
    }

    pub fn menu_items(&self, menu: &Menu) -> Vec<MenuItem> {
        let flags = BTreeMap::new();
        menu.items.iter().filter(|it| it.when.as_ref().map(|w| eval(w, &self.vars, &flags)).unwrap_or(true)).cloned().collect()
    }

    /// What a repeated entry of a menu stands for: whether it has anything to list, and the
    /// rows of it. Where it has nothing, the rows are the line the spec gives for an empty
    /// section (`empty_section`), uppercased as a section is, and nothing where it gives none.
    fn repeated_rows(&self, spec: &Spec, it: &MenuItem) -> (bool, Vec<MenuRow>) {
        let line = |text: &str| MenuRow::Section(template(text, &self.vars, spec).to_ascii_uppercase());
        let empty = |it: &MenuItem| it.empty_section.as_deref().map(line).into_iter().collect();
        if it.repeat.as_deref() == Some("key files") {
            let files = self.key_files();
            if files.is_empty() {
                return (false, empty(it));
            }
            let rows = files.into_iter().map(|name| {
                let value = Self::key_file(&name);
                MenuRow::Button(Button { text: name, value: Some(J::from(value)) })
            }).collect();
            return (true, rows);
        }
        if it.repeat.as_deref() == Some(sdhost::CARD_FILES) {
            // the kind of file is the section the entry repeats under (`.psbt files` is `.psbt`)
            let buttons = Self::extension_of(it.section.as_deref()).map(|extension| self.card_buttons(extension));
            return match buttons {
                Some(buttons) if !buttons.is_empty() => (true, buttons.into_iter().map(MenuRow::Button).collect()),
                _ => (false, empty(it)),
            };
        }
        if matches!(it.repeat.as_deref(), Some("wallets") | Some("watchonly")) {
            let watchonly = it.repeat.as_deref() == Some("watchonly");
            let rows: Vec<MenuRow> = match self.vars.get("wallets") {
                Some(Var::List(l)) => l.clone(),
                _ => vec![],
            }
            .into_iter()
            .filter(|w| watchonly == w.ends_with(" (watch-only)"))
            .map(|w| {
                let value = format!("wallet:{}", w.trim_end_matches(" (watch-only)"));
                MenuRow::Button(Button { text: w, value: Some(J::from(value)) })
            })
            .collect();
            return (!rows.is_empty(), rows);
        }
        (false, empty(it))
    }

    fn menu_rows(&self, spec: &Spec, menu: &Menu) -> Vec<MenuRow> {
        let mut out = vec![];
        for it in self.menu_items(menu) {
            if it.repeat.is_some() {
                // an entry that repeats under a section of its own is a group of the menu of
                // the legacy: the title stands over what it has, and where it has nothing the
                // line of the entry stands alone, with no title above it (`select_file`,
                // src/hosts/sd.py:88-95)
                let (any, rows) = self.repeated_rows(spec, &it);
                if let Some(title) = it.section.as_deref().filter(|_| any) {
                    out.push(MenuRow::Section(template(title, &self.vars, spec).to_ascii_uppercase()));
                }
                out.extend(rows);
                continue;
            }
            if let Some(s) = &it.section {
                out.push(MenuRow::Section(template(s, &self.vars, spec).to_ascii_uppercase()));
                continue;
            }
            if let Some(label) = &it.label {
                out.push(MenuRow::Button(Button {
                    text: template(label, &self.vars, spec),
                    value: it.value.clone(),
                }));
            } else {
                out.push(MenuRow::Spacer);
            }
        }
        out
    }

    /// The buttons of a state: menu entries (with the back button) or the explicit list.
    pub fn buttons_of(&self, st: &State) -> Vec<Button> {
        if let Some(mid) = &st.menu {
            let menu = &self.spec.menus[mid];
            let mut out: Vec<Button> = self.menu_rows(&self.spec, menu).into_iter().filter_map(|row| match row {
                MenuRow::Button(button) => Some(button),
                MenuRow::Section(_) | MenuRow::Spacer => None,
            }).collect();
            if let Some(back) = &menu.back {
                let label = back.get("label").and_then(|l| l.as_str()).unwrap_or("\u{F053} Back").to_string();
                out.push(Button { text: label, value: back.get("value").cloned() });
            }
            return out;
        }
        st.buttons.iter().map(|b| {
            let a = alias(b, &self.spec);
            Button { text: template(&a, &self.vars, &self.spec), value: None }
        }).collect()
    }

    /// What a label row of another role shows, as [`labels_of`](Self::labels_of) lists it and
    /// as [`widgets_of`] draws it: the variable it is named by, where the row has no text of
    /// its own or only a single bare placeholder (`{{...}}`, as on `wallet_address` warning or
    /// `progress`). Where the row in the compiled spec carries literal text around its
    /// variables (for example `"Policy: {{policy}}"` on `wallet_confirm` and `wallet_info`,
    /// `src/apps/wallets/screens.py:129-130`), the row shows that text with its variables
    /// filled in. A row whose variable is empty, or is not a text, shows nothing.
    fn label_text(&self, spec: &Spec, row: &J) -> Option<String> {
        let role = row["role"].as_str()?;
        let Var::Str(value) = self.vars.get(role)? else { return None };
        if value.is_empty() {
            return None;
        }
        let text = row["text"].as_str().filter(|t| !t.is_empty());
        let bare = text
            .and_then(|t| t.strip_prefix("{{").and_then(|s| s.strip_suffix("}}")))
            .is_some_and(|inner| !inner.contains("{{") && !inner.contains("}}"));
        Some(match text {
            Some(text) if !bare => template(text, &self.vars, spec),
            _ => value.clone(),
        })
    }

    /// The texts a screen shows beside its title, its note and its message: the sections
    /// of a menu, and what the other label rows of its template show ([`Self::label_text`]).
    /// On the legacy each of them is a label of its own (`add_label`), and its simulator
    /// lists them among the labels of the screen.
    fn labels_of(&self, st: &State) -> Vec<String> {
        let mut out = vec![];
        if let Some(mid) = &st.menu {
            let menu = &self.spec.menus[mid];
            return self.menu_rows(&self.spec, menu).into_iter().filter_map(|row| match row {
                MenuRow::Section(text) => Some(text),
                MenuRow::Button(_) | MenuRow::Spacer => None,
            }).collect();
        }
        if let Some(screen) = st.screen.as_deref() {
            let rows = self.spec.templates.get(screen).and_then(|t| t["widgets"].as_array());
            for row in rows.into_iter().flatten() {
                if row["type"].as_str() != Some("label") || matches!(row["role"].as_str(), Some("title" | "note" | "message")) {
                    continue;
                }
                if let Some(text) = self.label_text(&self.spec, row) {
                    out.push(text);
                }
            }
        }
        out
    }

    pub fn snapshot(&self) -> Snapshot {
        let st = &self.spec.states[&self.state];
        let template_id = st.screen.clone().unwrap_or_default();
        let (title, note) = if let Some(mid) = &st.menu {
            let m = &self.spec.menus[mid];
            let t = st.title.clone().or(m.title.clone()).unwrap_or_else(|| "What do you want to do?".into());
            (t, st.note.clone().or(m.note.clone()))
        } else {
            (st.title.clone().unwrap_or_default(), st.note.clone())
        };
        Snapshot {
            legacy_class: self.spec.template_to_legacy_class.get(&template_id).cloned().unwrap_or_else(|| template_id.clone()),
            template: template_id,
            title: template(&title, &self.vars, &self.spec),
            note: note.map(|n| template(&n, &self.vars, &self.spec)).unwrap_or_default(),
            message: template(st.message.as_deref().unwrap_or(""), &self.vars, &self.spec),
            labels: self.labels_of(st).iter().map(|l| l.clone()).collect(),
            buttons: self.buttons_of(st),
            popup: st.modal || self.as_popup,
            state: self.state.clone(),
        }
    }

    fn emit(&mut self) -> Snapshot {
        self.show_signed_psbt();
        let snap = self.snapshot();
        self.trace.push(snap.clone());
        snap
    }

    fn enter(&mut self, target: &str, depth: usize, pipeline: &str, error: Option<&str>) -> Snapshot {
        let mut target = target.to_string();
        if target == "$pop" {
            let depth = depth.min(self.stack.len()).max(1);
            target = if self.stack.is_empty() { "menu.main".into() } else { self.stack[self.stack.len() - depth].clone() };
            for _ in 0..depth {
                self.stack.pop();
            }
            self.as_popup = false;
            if core::mem::take(&mut self.in_host_request) {
                self.request_over();
            }
        } else if target == "$pipeline" {
            self.start_pipeline(pipeline);
            return self.trace.last().unwrap().clone();
        } else if target == "$self" {
            target = self.state.clone();
        } else if target == "error" {
            // the alert of an error (`Specter.handle_exception`, src/specter.py:125-156): the name of
            // the error is its title and its text its message, and the row that enters carries both
            // in its `error`. The state is the spec's (`error`), with its button and its rows out.
            // A line titled `Unknown error` is what the legacy answers its host for an error it did
            // not expect (src/hosts/usb.py:174-177); on its panel that error is the alert `Error!`,
            // with "Something unexpected happened..." and, for its traceback, the reason
            let text = error.unwrap_or("Unknown error");
            let (title, message) = text.split_once(": ").unwrap_or((text, ""));
            let (title, message) = if title == "Unknown error" {
                (String::from("Error!"), format!("Something unexpected happened...\n\n{message}"))
            } else {
                (title.to_string(), message.to_string())
            };
            self.set("error_title", Var::Str(title));
            self.set("error_message", Var::Str(message));
        }
        self.state = target;
        if self.state == "boot" {
            if let Some((left, max)) = self.crypto.card_pin_tries() {
                self.set("pin_set", Var::Bool(true));
                self.set("first_boot", Var::Bool(true));
                self.set("attempts_left", Var::Int(i64::from(left)));
                self.set("attempts_max", Var::Int(i64::from(max)));
            }
        }
        // automatic transitions (boot)
        for _ in 0..10 {
            let auto = self.spec.transitions.iter().find(|t| {
                t.from == self.state && t.do_ == Some("auto".into()) && t.when.as_ref().map(|w| eval(w, &self.vars, &BTreeMap::new())).unwrap_or(true)
            }).cloned();
            match auto {
                Some(t) => {
                    if let Some(p) = &t.push {
                        self.stack.push(p.clone());
                    }
                    self.state = t.to.clone().unwrap_or_default();
                }
                None => break,
            }
        }
        self.show_screen();
        self.emit()
    }

    /// The spec row that completes the text area of this state's template, when it has one
    /// (JSON's null otherwise).
    fn text_area(&self, state: &str) -> &J {
        &self.spec.theme["layout"]["text_areas"][self.template_of(state).unwrap_or("")]
    }

    /// The model variable of the text area that the keypad and the `digits` command fill of
    /// this state (the spec names it; numeric screens use "account_input"). Not the variable
    /// of an `input` screen, which its `text` row fills (`text_row_buffer`).
    fn input_buffer(&self, state: &str) -> String {
        self.text_area(state)["buffer"].as_str().unwrap_or("account_input").to_string()
    }

    /// The variable the `text` row of a state fills: what the text area of an input screen
    /// holds, where the theme names no buffer for its template. `None` for a state without
    /// such a row. The compiled spec writes `{"var": "$text"}` as an operation of its own
    /// (`tools/compile_spec.py`): `{"op": "set_from", "from": "text", "key": "var"}`.
    fn text_row_buffer(&self, state: &str) -> Option<String> {
        self.spec.transitions.iter()
            .find(|t| t.from == state && t.do_.as_deref() == Some("text"))
            .and_then(|t| {
                t.set.iter().find(|s| s["op"] == "set_from" && s["from"] == "text").and_then(|s| s["key"].as_str().map(str::to_string))
            })
    }

    /// The template of a state's screen, or nothing for a state without one.
    fn template_of(&self, state: &str) -> Option<&str> {
        self.spec.states.get(state).and_then(|st| st.screen.as_deref())
    }

    /// Takes a key of this screen's keypad ahead of the rows of the flow tables, as the
    /// screens of the legacy act on theirs (`DerivationScreen.cb`, src/gui/screens/input.py:
    /// 363-391, its keys `PATH_CHARSET` :316-337; `NumericScreen.cb`, :448-465, its keys
    /// `NUMERIC_CHARSET` :395-412): a digit goes into the entry; on a derivation screen `h`
    /// adds `h/` after a digit and `/` after a digit or an `h`, and the close key
    /// (LVGL SYMBOL.CLOSE) empties the entry; the left arrow (SYMBOL.LEFT) takes the last
    /// character on both. A key of the screen that changes nothing (`h` or `/` where the
    /// legacy adds nothing, the left arrow on an empty entry) is taken all the same: the
    /// screen stays and nothing is refused. Whether the key was this screen's to take;
    /// otherwise the rows decide.
    fn key_taken(&mut self, key: &str) -> bool {
        let template = self.template_of(&self.state);
        let derivation = template == Some("derivation_input");
        if !derivation && template != Some("numeric_input") {
            return false;
        }
        let buf = self.input_buffer(&self.state);
        let mut held = self.str_var(&buf);
        let last = held.chars().next_back();
        if key.len() == 1 && key.as_bytes()[0].is_ascii_digit() {
            held.push_str(key);
        } else if key == "\u{F053}" {
            held.pop();
        } else if derivation && key == "h" {
            if last.is_some_and(|c| c.is_ascii_digit()) {
                held.push_str("h/");
            }
        } else if derivation && key == "/" {
            if last.is_some_and(|c| c.is_ascii_digit() || c == 'h') {
                held.push('/');
            }
        } else if derivation && key == "\u{F00D}" {
            held.clear();
        } else {
            return false;
        }
        self.set(&buf, Var::Str(held));
        true
    }

    /// What a screen shows the moment it is entered: a masked entry (the PIN) starts empty, and a
    /// shuffled keypad gets a new order. Where the model has a [`RandomBytes`] source and it
    /// fills, the digits are drawn from its bytes with unbiased rejection sampling (the clear key
    /// and the blank keep their cells, and the tenth digit goes behind the clear key, as in
    /// `src/gui/screens/input.py:227-236`); where there is no source or it refuses, the order
    /// falls back to [`shuffle_keys`] seeded from [`Clock`] and `pad_seq`.
    fn show_screen(&mut self) {
        let ta = self.text_area(&self.state);
        if ta["mask"].is_string() {
            let buf = ta["buffer"].as_str().unwrap_or("account_input").to_string();
            self.set(&buf, Var::Str(String::new()));
        }
        self.pad = vec![];
        let kb = &self.spec.theme["layout"]["keypads"][self.template_of(&self.state).unwrap_or("")];
        let mut keys: Vec<String> = kb["keys"].as_array().map(|a| a.iter().filter_map(|k| k.as_str().map(str::to_string)).collect()).unwrap_or_default();
        if kb["shuffle"].as_bool() == Some(true) && !keys.is_empty() {
            self.pad_seq += 1;
            // the digits change cells, the clear key and the blank keep theirs
            let digits: Vec<usize> = (0..keys.len()).filter(|&i| !keys[i].is_empty() && keys[i].chars().all(|c| c.is_ascii_digit())).collect();
            let spec_digits: Vec<String> = digits.iter().map(|&i| keys[i].clone()).collect();
            let from_random = self
                .random
                .as_deref_mut()
                .and_then(|source| shuffle_keys_from_bytes(&spec_digits, source));
            let rolled = match from_random {
                Some(rolled) => rolled,
                None => {
                    let clock = self.now_ns();
                    shuffle_keys(
                        &spec_digits,
                        clock ^ self.pad_seq.wrapping_mul(0x9E3779B97F4A7C15),
                    )
                }
            };
            for (i, &cell) in digits.iter().enumerate() {
                keys[cell] = rolled[i].clone();
            }
            self.pad = keys;
        }
    }

    fn start_pipeline(&mut self, name: &str) {
        let flags = self.host_flags.clone();
        let stages: Vec<String> = self.spec.pipelines[name]["stages"].as_array().map(|a| {
            a.iter().filter(|s| s.get("when").map(|w| eval(w, &self.vars, &flags)).unwrap_or(true))
                .filter_map(|s| s["state"].as_str().map(str::to_string)).collect()
        }).unwrap_or_default();
        let mut stages = stages;
        self.state = if stages.is_empty() { "tx.confirm".into() } else { stages.remove(0) };
        self.pipeline_stages = stages;
        self.emit();
    }

    fn next_stage(&mut self) -> Snapshot {
        if !self.pipeline_stages.is_empty() {
            self.state = self.pipeline_stages.remove(0);
            self.emit()
        } else {
            self.state = self.pipeline_after.take().unwrap_or_else(|| "alert.tx_signed".into());
            self.emit()
        }
    }

    /// The row an action takes, with the flags its guards read. The flags of the card are
    /// the card's to answer (`sd_absent`, `file_exists`), and they are answered when a
    /// guard reads them, not before: the card is asked nothing on a screen whose rows do
    /// not name it. `file_exists` asks for the name the legacy would write from this row
    /// (`Model::file_at`), the name the write takes if the row fires.
    fn find_transition(&mut self, action: &Action, pin_overlay: Option<&str>, pin_verdict: Option<bool>) -> Option<(Transition, BTreeMap<String, Val>, Option<J>)> {
        let mut flags: BTreeMap<String, Val> = self.host_flags.clone();
        if self.in_host_request {
            flags.insert("host request".into(), Val::Bool(true));
        }
        if let Some(p) = pin_overlay {
            flags.insert("$pin".into(), Val::Str(p.to_string()));
        }
        let label = match action {
            Action::Click(l) => Some(normalize_label(&alias(l, &self.spec))),
            _ => None,
        };
        // a file of a list is chosen by a click on its name: the row `select` of the screen takes
        // it, as the Menu of the legacy returns the file (`select_file`, src/keystore/flash.py:275)
        let file_chosen = label
            .as_deref()
            .and_then(|want| self.menu_value(want))
            .filter(|v| v.as_str().is_some_and(|file| file.starts_with("file:")));
        let mut value: Option<J> = None;
        // A PIN entry is the keystore's to judge where the screen has a row `correct` and a
        // row `wrong`: the keystore spends an attempt before it looks at the PIN, as the
        // legacy does, so it is asked once for the action and its answer chooses the row.
        // The screens that choose or confirm a new PIN judge nothing (`pin_tmp`)
        let verdict = match pin_verdict {
            Some(true) => PinVerdict::Right,
            Some(false) => PinVerdict::Wrong,
            None => match action {
                Action::Pin(p) if self.screen_judges_a_pin() => match self.keystore.keeps_nothing() {
                    true => PinVerdict::Variables,
                    false => self.keystore_verdict(p),
                },
                _ => PinVerdict::Variables,
            },
        };
        for at in 0..self.spec.transitions.len() {
            let row = &self.spec.transitions[at];
            let select = row.do_.as_deref() == Some("select");
            let same_kind = row.do_ == Some(action.kind().into());
            if row.from != self.state || !(same_kind || (select && file_chosen.is_some())) {
                continue;
            }
            // The card host of the legacy shows its alert only where the card holds no
            // file it lets the user choose, and its menu where it holds one
            // (`select_file`, src/hosts/sd.py:80-99): which of the two rows of the main
            // menu is taken is the card's to say (`sdhost`)
            if row.from == "menu.main" && row.to.as_deref() == Some(sdhost::NO_FILES) && !self.card_files.is_empty() {
                continue;
            }
            match action {
                Action::Click(_) => {
                    let want = label.as_deref().unwrap_or("");
                    let arg = row.arg.clone().unwrap_or_default();
                    if select {
                        value = file_chosen.clone();
                    } else if arg == "title" {
                        continue;
                    } else if arg.contains("{{") {
                        if !self.match_templated(&arg, want, &mut flags, &mut value) {
                            continue;
                        }
                    } else if normalize_label(&alias(&arg, &self.spec)) != want {
                        continue;
                    } else {
                        value = self.menu_value(want);
                    }
                }
                Action::Pin(p) => match row.arg.as_deref() {
                    Some("correct") => match verdict {
                        // the variables stand for the keystore: the PIN is the one they keep
                        PinVerdict::Variables => {
                            if *p != self.str_var("pin") {
                                continue;
                            }
                        }
                        PinVerdict::Right => {}
                        PinVerdict::Wrong | PinVerdict::Refused => continue,
                    },
                    Some("wrong") => match verdict {
                        PinVerdict::Variables => {
                            if *p == self.str_var("pin") || self.str_var("pin").is_empty() {
                                continue;
                            }
                        }
                        PinVerdict::Wrong => {}
                        PinVerdict::Right | PinVerdict::Refused => continue,
                    },
                    _ => {}
                },
                Action::Text(v) | Action::Mnemonic(v) => { flags.insert("$text".into(), Val::Str(v.clone())); }
                Action::Key(k) => if row.arg.as_deref() != Some(k.as_str()) { continue; },
                _ => {}
            }
            let guard_vars = self.vars.clone();
            if row.when.as_ref().is_some_and(|when| saves::reads(when, "file_exists")) {
                // the card is asked for the file of this row, and the model is the
                // card's alone meanwhile: the row is taken by value
                let row = row.clone();
                if let Some(when) = &row.when {
                    self.card_flags(when, &row, &mut flags);
                }
                if !row.when.as_ref().map(|w| eval(w, &guard_vars, &flags)).unwrap_or(true) {
                    continue;
                }
                return Some((row, flags, value));
            }
            if let Some(when) = &row.when {
                if saves::reads(when, "sd_absent") {
                    flags.insert("sd_absent".into(), Val::Bool(!self.storage.present()));
                }
                // whether the card holds a file the card host lets the user choose is
                // what its list holds, made as its button was clicked (`sdhost`)
                if saves::reads(when, sdhost::HAS_FILE) {
                    flags.insert(sdhost::HAS_FILE.into(), Val::Bool(!self.card_files.is_empty()));
                }
                // the data on the smartcard is the card's to say, as a file of the SD card is
                // the SD card's: a card that does not answer refuses the row, and what it said
                // is kept for `act` (`smartcard_step`)
                if saves::reads(when, "card_data") {
                    let data = smartcard::data_of_the_card(self.smartcard.as_mut(), &mut self.card_refused);
                    flags.insert("card_data".into(), Val::Bool(data));
                }
                // whether the payload is a PSBT is read from the payload itself, as the card
                // host of the legacy reads it from the stream it saved (`_show_qr`,
                // src/hosts/sd.py:155-163): the prompt that offers the code of a PSBT leads
                // to the menu of its forms, of anything else to the code in Text
                if saves::reads(when, "payload is a psbt") {
                    flags.insert(
                        "payload is a psbt".into(),
                        Val::Bool(self.payload_is_psbt()),
                    );
                }
            }
            if !row.when.as_ref().map(|w| eval(w, &guard_vars, &flags)).unwrap_or(true) {
                continue;
            }
            return Some((row.clone(), flags, value));
        }
        None
    }

    /// Whether the screen shown has a row that judges a PIN entry (`correct`, `wrong`): the
    /// entry, the old PIN of a change, and the PIN of a device the user locked or that asks
    /// for it on a way to its key.
    fn screen_judges_a_pin(&self) -> bool {
        self.spec.transitions.iter().any(|t| {
            t.from == self.state && t.do_.as_deref() == Some("pin") && matches!(t.arg.as_deref(), Some("correct" | "wrong"))
        })
    }

    /// The flags of the card a guard reads, answered by the card: `sd_absent` is true when
    /// no card is there; `file_exists` asks for the name the legacy would write from the
    /// row (`Model::file_at`), the name the write takes if the row fires. A card that cannot
    /// say has no file: the write that follows answers the error. For a key of the flash
    /// the name typed is kept under, the keystore says whether the file is there
    /// (`platform.file_exists(fullpath)`, src/keystore/flash.py:229). A keystore that
    /// cannot say is asked about as if it did: nothing is written over without the user's
    /// word, and the save that follows answers the error.
    fn card_flags(&mut self, when: &J, row: &Transition, flags: &mut BTreeMap<String, Val>) {
        if saves::reads(when, "sd_absent") {
            let absent = Val::Bool(!self.storage.present());
            flags.insert("sd_absent".into(), absent);
        }
        if saves::reads(when, "file_exists") {
            // the card answers for a row that saves; another row that reads the name keeps
            // the variable, as the Python model reads it, where the keystore of the flash
            // keeps nothing
            if let Some(save) = Save::of(row, &self.str_var("xpubs.export")) {
                let there = self
                    .file_at(save, 0, &row.from)
                    .ok()
                    .flatten()
                    .and_then(|name| self.storage.exists(&name).ok())
                    .unwrap_or(false);
                flags.insert("file_exists".into(), Val::Bool(there));
            } else if row.from == "storage.name" && self.str_var("media") != "sd" && !self.keystore.keeps_nothing() {
                let name = self.str_var("seed name");
                let there = self.keystore.files().map_or(true, |files| files.contains(&name));
                flags.insert("file_exists".into(), Val::Bool(there));
            }
        }
    }

    /// The value a click on `label` carries: the value of the button of the screen it names.
    fn menu_value(&self, label: &str) -> Option<J> {
        self.button_named(label).and_then(|b| b.value)
    }

    /// The button of the screen shown that a click on `label` names, both as `normalize_label`
    /// has them and as the screen shows them, without the colour markup of LVGL that a tap
    /// does not send either (`rust/board/device/src/session.rs:187`): `None` when the screen
    /// shows no button of that name.
    fn button_named(&self, label: &str) -> Option<Button> {
        self.buttons_of(&self.spec.states[&self.state]).into_iter().find(|b| normalize_label(&plain(&b.text)) == label)
    }

    /// Whether a click on a row whose label is a template is a click on a button the screen
    /// shows: a tap lands on a button that is drawn, so a label the screen does not show is
    /// refused, where a generic placeholder took any label as its first entry (#52).
    fn match_templated(&self, arg: &str, want: &str, flags: &mut BTreeMap<String, Val>, value: &mut Option<J>) -> bool {
        if arg == "{{keystore.load_button}}" {
            return want == normalize_label(&self.str_var("keystore.load_button"));
        }
        if arg == "{{keystore.storage_button}}" {
            return want == normalize_label(&self.str_var("keystore.storage_button"));
        }
        if arg.starts_with("Switch network") {
            return want == normalize_label(&template(arg, &self.vars, &self.spec));
        }
        if arg == "{{network item}}" {
            let names: Vec<(String, String)> = self.spec.network_names.clone().into_iter().collect();
            if let Some((net, _)) = names.iter().find(|(_, name)| want == normalize_label(name)) {
                flags.insert("$value".into(), Val::Str(net.clone()));
                *value = Some(J::from(net.clone()));
                return true;
            }
            return false;
        }
        // generic placeholder ({{item}}, {{wallet name}}...): the clicked menu entry is the value
        let Some(button) = self.button_named(want) else { return false };
        *value = button.value;
        true
    }

    pub fn act(&mut self, action: &Action) -> Result<Snapshot, String> {
        self.host_result = None;
        // no confirmation outlives the action that gave it: the one this action gives, if it
        // gives one, is taken by the signature in the same action
        self.confirmed = None;
        if let Action::Host { request, confirm } = action {
            return self.host(request, confirm.as_deref());
        }
        // a frame the camera read: the scan makes the code of it, and a code that is whole
        // is a request of the host (`qrhost`)
        if let Action::Scan(frame) = action {
            return self.scan_frame(frame);
        }
        if let Action::Digits(d) = action {
            let buf = self.input_buffer(&self.state);
            let cur = self.str_var(&buf);
            self.set(&buf, Var::Str(cur + d));
            return Ok(self.emit());
        }
        // the clear key of a masked keypad (LVGL SYMBOL.CLOSE, PinScreen.reset): the entry starts
        // over and the screen stays; the flow tables have no row for it
        if let Action::Key(k) = action {
            if k == "\u{F00D}" && self.pad.iter().any(|p| p == k) && self.text_area(&self.state)["mask"].is_string() {
                let buf = self.input_buffer(&self.state);
                self.set(&buf, Var::Str(String::new()));
                return Ok(self.emit());
            }
        }
        // the keys no row takes change the entry and the screen stays, as the legacy's
        // screens act on them (`Model::key_taken`); the Back key of the derivation pad
        // (`PATH_CHARSET`, src/gui/screens/input.py:332) is the click of the screen's Back row
        if let Action::Key(k) = action {
            if k == "Back" && self.template_of(&self.state) == Some("derivation_input") {
                return self.act(&Action::Click("Back".into()));
            }
            if self.key_taken(k) {
                return Ok(self.emit());
            }
        }
        // The prompt of the card host for a file that is there already: its Cancel leaves
        // the file and shows nothing more, its Confirm writes over it (`send_data`,
        // src/hosts/sd.py:123-140; `sdhost`)
        if self.state == sdhost::OVERWRITE {
            if let Action::Click(label) = action {
                let label = label.trim();
                if label == "Cancel" || label == "Confirm" {
                    return match self.card_overwrite_answered(label == "Confirm") {
                        Ok(snap) => Ok(snap),
                        Err(line) => Ok(self.card_alert(&line)),
                    };
                }
            }
        }
        // A file of the list is chosen: the card host runs what it holds as a request of
        // the host (`get_data`, src/hosts/sd.py:53-60; `sdhost`)
        if self.state == sdhost::SELECT {
            if let Action::Click(label) = action {
                if let Some(path) = self.card_file_chosen(label, &normalize_label(&alias(label, &self.spec))) {
                    return match self.card_open(&path) {
                        Ok(snap) => Ok(snap),
                        Err(line) => Ok(self.card_alert(&line)),
                    };
                }
            }
        }
        // The button of the card host: the card is mounted and listed before anything is
        // shown (`reset_and_mount`, `select_file`; `sdhost`)
        let host_opens = sdhost::MENUS.contains(&self.state.as_str())
            && matches!(action, Action::Click(label) if normalize_label(&alias(label, &self.spec)) == normalize_label(sdhost::OPEN));
        if host_opens {
            if let Err(failed) = self.card_host_opens() {
                let line = if failed == StorageError::Absent { sdhost::not_inserted() } else { hostlines::unexpected(&failed) };
                return Ok(self.card_alert(&line));
            }
        }
        let from_card = self.sd_file.is_some();
        let from_camera = self.qr_code.is_some();
        let overlay = if let Action::Pin(p) = action { Some(p.as_str()) } else { None };
        let prev_state = self.state.clone();
        let was_request = self.in_host_request;
        let was_closed = self.host_closed;
        // The key of the device is on a smartcard that lost its session (card pulled,
        // transport error, wrong card): the keystore is locked from that moment, and the
        // next action, on whatever screen, takes the device back to its PIN screen. An
        // error shown while the card keystore of a device with a PIN is locked (a blocked
        // card, a card that is not there) ends there too, and not in a menu that needs
        // the key of the device
        let pin_set = self.vars.get("pin_set") == Some(&Var::Bool(true));
        if self.state == "error" && self.crypto.on_card() && pin_set && self.crypto.is_locked()
        {
            if let Action::Click(label) = action {
                if normalize_label(&alias(label, &self.spec)) == "OK" {
                    self.leave_request();
                    self.host_closed = true;
                    self.stack.clear();
                    return Ok(self.enter("pin.enter", 1, "", None));
                }
            }
        } else if self.crypto.card_session_lost() && !self.host_closed {
            self.leave_request();
            self.crypto.lock();
            self.host_closed = true;
            self.stack.clear();
            return Ok(self.enter("pin.enter", 1, "", None));
        }
        // what the smartcard says to a guard is said to this action alone
        self.card_refused = None;
        let mut pin_verdict = None;
        let mut card_loaded = false;
        if matches!(self.state.as_str(), "pin.enter" | "pin.change.old") {
            if let Action::Pin(p) = action {
                if let Some(check) = self.crypto.verify_pin(p) {
                    match check {
                        PinOutcome::Verified { loaded } => {
                            pin_verdict = Some(true);
                            card_loaded = loaded;
                        }
                        PinOutcome::Wrong { tries_left } => {
                            pin_verdict = Some(false);
                            self.set("attempts_left", Var::Int(i64::from(tries_left) + 1));
                        }
                        PinOutcome::Error(line) => {
                            let msg = line.strip_prefix("error: ").unwrap_or(&line);
                            let text = hostlines::smartcard_error(msg);
                            if self.crypto.is_locked() {
                                self.host_closed = true;
                            }
                            return Ok(self.enter("error", 1, "", Some(&text)));
                        }
                    }
                }
            }
        }
        let (t, mut flags, value) = self.find_transition(action, overlay, pin_verdict)
            .ok_or_else(|| format!("no transition for {:?} in state {:?}", action.kind(), self.state))?;
        let mut card_pin_changed = false;
        if prev_state == "pin.setup.confirm" && t.to.as_deref() != Some("alert.pin_mismatch") {
            if let Action::Pin(p) = action {
                if self.str_var("pin_flow") == "change" {
                    if let Some(res) = self.crypto.change_pin(p) {
                        res?;
                        card_pin_changed = true;
                    }
                } else if let Some(res) = self.crypto.card_setup(p) {
                    res?;
                    card_pin_changed = true;
                }
            }
        }
        // the keystore at rest is asked before anything of the row is set, and a keystore
        // that refuses refuses the whole row (`keystore_step`): the file chosen on the list
        // is the one it may remove
        if !card_pin_changed {
            self.keystore_step(&t, action, &prev_state, value.as_ref())?;
        }
        // what the card host saved is let go of where the prompt that told of it, or the
        // code of it, is left (`sdhost`)
        if from_card && !self.in_host_request && t.to.as_deref() == Some("$pop") && matches!(self.state.as_str(), sdhost::SAVED | sdhost::CODE) {
            self.card_answer_left();
        }
        // the scan of the camera host starts with nothing read, and what it read is let go
        // of where its screen is left: the scan of the legacy ends with its screen (`scan`,
        // src/hosts/qr.py:767-796; `qrhost`)
        if (prev_state == qrhost::SCAN && t.to.as_deref() != Some("$self")) || t.to.as_deref() == Some(qrhost::SCAN) {
            self.qr_reset_scan();
        }
        self.confirmed = self.confirmation_given(&prev_state, action);
        // the files the keystore of the flash keeps follow the row: the row of a save adds
        // one, the row of a delete removes the one chosen (`keep_key_files`)
        self.keep_key_files(&t, value.as_ref());
        // the entry taken on the menu of the forms is the form of the code of the signed
        // transaction (`qrfmt` of `_show_qr`, src/hosts/sd.py:165-169,179-184): the value
        // of the entry, as the menu of the legacy gives it
        if prev_state == "menu.sd_qr_format" && t.to.as_deref() == Some("alert.tx_signed") {
            if let Some(format) = value.as_ref().and_then(format_of) {
                self.sd_qr_format = format;
                self.psbt_qr = None;
            }
        }
        flags.insert("$value".into(), value.as_ref().map(Val::from_json).unwrap_or(Val::Null));
        if let Action::Pin(p) = action {
            flags.insert("$pin".into(), Val::Str(p.clone()));
        }
        if let Action::Text(v) | Action::Mnemonic(v) = action {
            flags.insert("$text".into(), Val::Str(v.clone()));
        }
        if let Action::Click(l) = action {
            flags.insert("$label".into(), Val::Str(l.clone()));
        }
        self.wallet_before(&t, value.as_ref())?;
        if prev_state == "pin.enter"
            && pin_verdict == Some(true)
            && self.vars.get("mnemonic_loaded") != Some(&Var::Bool(true))
        {
            if card_loaded {
                if self.stack.last().map(String::as_str) == Some("menu.init") {
                    if let Some(top) = self.stack.last_mut() {
                        *top = String::from("menu.main");
                    }
                }
                self.set("mnemonic_loaded", Var::Bool(true));
                self.set("wallets", Var::List(vec![String::from("Default")]));
                self.kept_key_came();
            } else if self.stack.is_empty() {
                self.stack.push(String::from("menu.init"));
            }
        }
        // the smartcard: what the row asks of the card is asked before anything of the row is
        // set, and a card that does not answer refuses the whole row (`smartcard`)
        let refused = self.card_refused.take();
        let asked = self.smartcard_step(&t, refused);
        if asked == Asked::Answered {
            self.apply_set(&t.set, &flags);
        }
        // the device opens to its host with this row: the name the card keeps for it is its
        // name from here, and the key that came with the row makes the wallets the card keeps
        // for it the device's; the name the host asked for is final: the card keeps it (`kept`)
        if was_closed && !self.host_closed {
            self.kept_label_loads();
        }
        if self.kept_key_is_new() && asked == Asked::Answered {
            self.kept_wallets_load();
        }
        if asked == Asked::Answered && Model::kept_label_final(&t.set) {
            self.kept_label_stored();
        }
        // the screen of a wallet's address shows what the wallet derives for the index it is at
        if t.to.as_deref() == Some("wallet.address") || (prev_state == "wallet.address" && t.to.as_deref() == Some("$self")) {
            self.show_wallet_address();
        }
        // the screen of a master public key shows the key of the device at the derivation
        // the user chose
        if t.to.as_deref() == Some("xpub.show") {
            self.show_xpub();
        }
        if t.to.as_deref() == Some("wallet.confirm") && !self.in_host_request {
            self.show_device_wallet_confirm();
        }
        // a switch of the screen of a master public key was tapped: the caption and the code follow it
        if prev_state == "xpub.show" && t.to.as_deref() == Some("$self") {
            self.show_xpub_text();
        }
        // the screens whose code is a payload of its own, as the legacy passes `qr_message`
        // to `QRAlert` and `QRWithSD`, hold what the wallet gives for them
        self.show_code(t.to.as_deref().unwrap_or(""));
        self.host_result = self.map_host_result(t.host_result.as_deref());
        let mut target = t.to.clone().unwrap_or_default();
        let mut error = t.error.clone();
        let mut push = t.push.clone();
        // the card: a row that saves writes here, under the name and with the content of
        // the legacy, or stops on its prompt; a save that fails shows the error of the
        // legacy and no success (`saves`)
        match asked {
            // the smartcard refused: the alert of the legacy, and nothing of the row was set
            Asked::Refused(line) => {
                target = String::from("error");
                error = Some(line);
            }
            // the legacy waits on its screen for a card that is not there: no way back is
            // pushed onto a screen that has no row out of it
            Asked::Waiting => {
                target = String::from("progress.card_wait");
                push = None;
            }
            Asked::Answered => match self.card_step(&t) {
                Err(line) => {
                    target = String::from("error");
                    error = Some(line);
                }
                // the next file of a range is there already after an answer to the same save:
                // the question again, instead of where the row says
                Ok(Some(Gone::Prompt { state })) => target = state,
                Ok(None) => {}
            },
        }
        // a smartcard whose PIN has no try left is blocked, not wiped: its seed is safe
        // and its PUK unblocks it, so the alert of the wipe of the keystore of the device
        // is not what is shown
        if target == "alert.critical_wipe" && pin_verdict == Some(false) && self.vars.get("attempts_left") == Some(&Var::Int(1)) {
            target = String::from("error");
            error = Some(hostlines::smartcard_error(
                "The PIN of the smartcard is blocked.\n\nNo more PIN attempts! Unblock it with \
                 its PUK code.",
            ));
        }
        let depth = self.depth_of(&t);
        if let Some(push) = &push {
            self.stack.push(if push == "$from" { prev_state.clone() } else { push.clone() });
        }
        if target == "boot" {
            // the device starts over (a wipe, a reboot): closed to its host as at its
            // first start, where every host of the legacy is disabled (src/hosts/core.py:44).
            // No request can be open here: the three rows to `boot` start from alerts and
            // prompts of the device that no command of the host opens
            self.host_closed = true;
            // the keystore at rest is read again as at a boot: the device starts over
            // (`keystore_opens`)
            self.keystore_opens();
        }
        // The confirmation of the review of a transaction the camera brought signs where it
        // signs over USB, and the camera host shows the answer as a code, in the form the
        // request came in: the alert of the code is the last screen of the way (`send_data`,
        // src/hosts/qr.py:1091-1099; `qrhost`)
        if from_camera && ((prev_state == "tx.confirm" && target == sdhost::CODE) || (target == "$next" && self.pipeline_stages.is_empty())) {
            if let Err(line) = self.qr_sign_shown() {
                return Ok(self.qr_alert(&line));
            }
        }
        // The confirmation of the review of a transaction the card brought signs where it
        // signs over USB, and the card host saves the answer at once: the alert that
        // offers the code is the last screen of the way over USB alone (`send_data`
        // follows the answer of the app, src/specter.py:387; `sdhost`)
        if from_card && ((prev_state == "tx.confirm" && target == sdhost::CODE) || (target == "$next" && self.pipeline_stages.is_empty())) {
            return match self.card_sign_end() {
                Ok(snap) => Ok(snap),
                Err(line) => Ok(self.card_alert(&line)),
            };
        }
        if target == "$next" {
            let snap = self.next_stage();
            let signed = self.signed();
            self.words_leave_with_their_screens();
            if !signed {
                return Ok(self.request_refused());
            }
            return Ok(snap);
        }
        if prev_state == "pin.setup.confirm" && self.state != "alert.pin_mismatch" && matches!(action, Action::Pin(_)) {
            // the new PIN was confirmed: it is the PIN from now on (set below after enter)
        }
        // what the request was signed to, read before the screen changes: closing the request
        // forgets it, and it is the answer whatever closed it
        let signed = self.answer_signed.clone();
        let mut snap = self.enter(&target, depth, t.pipeline.as_deref().unwrap_or("tx.sign"), error.as_deref());
        if !self.signed() {
            return Ok(self.request_refused());
        }
        if was_request && (target == "$pop" || !self.in_request_screens()) {
            // the request is over, and its tables do not always say how it ended: a popup that
            // closed, or a Cancel, is a user who backed out, a way that went through is a success
            let back = self.leave_request();
            // the screen the way ended on is a screen: a popup only where it is a modal one
            let modal = self.spec.states.get(&self.state).is_some_and(|st| st.modal);
            snap.popup = modal || self.as_popup;
            // a wallet's screen got its own back after the way was drawn: what is returned
            // and kept of the screen says again what the device is on
            if back {
                snap = self.snapshot();
            }
            if let Some(last) = self.trace.last_mut() {
                *last = snap.clone();
            }
            if self.host_result.is_none() {
                // a request that was signed answers with what was signed, whatever closed it.
                // The USB host of the legacy answers a mnemonic it was sent with "error: User
                // cancelled" either way (src/hosts/usb.py, measured on its simulator), and the
                // key is loaded on a confirm all the same (src/specter.py); the command table of
                // the spec says success, and that is answered here
                self.host_result = Some(signed.unwrap_or_else(|| {
                    let tapped = plain(&t.arg.clone().unwrap_or_default()).to_ascii_lowercase();
                    let backed_out = target == "$pop" || tapped.starts_with("cancel") || tapped.starts_with("back");
                    if backed_out { "error: User cancelled" } else { "success" }.to_string()
                }));
            }
        }
        // The request came from a file of the card, and it is over: what the app answered
        // goes where the main menu of the legacy sends it (src/specter.py:385-387): an
        // answer to the card, an error to the alert of the host (`sdhost`)
        if from_card && was_request && !self.in_host_request {
            match self.card_answer_end() {
                Ok(Some(shown)) => {
                    if let Some(last) = self.trace.last_mut() {
                        *last = shown.clone();
                    }
                    snap = shown;
                }
                Ok(None) => {}
                Err(line) => return Ok(self.card_alert(&line)),
            }
        }
        // The request came from the camera, and it is over: an answer that is an error is
        // the alert of the host, as it is for the card (src/specter.py:385-387; `qrhost`)
        if from_camera && was_request && !self.in_host_request {
            if let Err(line) = self.qr_answer_end() {
                return Ok(self.qr_alert(&line));
            }
        }
        // the entry of the screen that is left starts over where the legacy's does: a masked
        // entry (the PIN) at every showing, and a derivation screen empties its entry on OK
        // and on Back (`DerivationScreen.cb`, src/gui/screens/input.py:381-383 and :374-376)
        // and a numeric one on OK (`NumericScreen.cb`, :461-463); the new screen of the
        // legacy starts empty for the same reason (their `__init__`, :354 and :440), and
        // this is what makes the next one start empty here. The row has read the entry by
        // now, and a row that stays on the screen keeps it. The input screen of the legacy,
        // which starts from a suggestion, is not in this rule; and the `digits` command on a
        // screen without an entry still writes the one variable (the console only)
        if self.text_area(&prev_state)["mask"].is_string()
            || (target != "$self" && matches!(self.template_of(&prev_state), Some("numeric_input" | "derivation_input")))
        {
            let buf = self.input_buffer(&prev_state);
            self.set(&buf, Var::Str(String::new()));
        }
        // what was typed on an input screen is what it holds while it is shown and under
        // screens shown over it, one screen of its own for each: the legacy loads the same
        // screen again when a popup closes (`close_popup`, src/gui/async_gui.py:62-65). It
        // starts over where the screen is entered again from another screen, where the legacy
        // makes a new one. What the `text` row of the spec fills outlives the screen
        if self.state != prev_state && target != "$pop" {
            self.typed_on.remove(&self.state);
        }
        if matches!(action, Action::Text(_)) {
            self.typed_on.insert(self.state.clone());
        }
        if prev_state == "pin.setup.confirm" && self.state != "alert.pin_mismatch" {
            if let Action::Pin(p) = action {
                if card_pin_changed || !self.keystore.keeps_nothing() {
                    // the PIN is the card's or keystore's: the entry that confirmed it
                    // is let go of with the screen it was typed on
                    self.set("pin_tmp", Var::Null);
                } else {
                    // the variables stand for the keystore: the PIN is the one they keep
                    self.set("pin", Var::Str(p.clone()));
                }
                let max = if let Var::Int(m) = self.vars.get("attempts_max").cloned().unwrap_or(Var::Int(10)) { m } else { 10 };
                self.set("attempts_left", Var::Int(max));
            }
        }
        // the old PIN of a change is kept for the screens of the change alone
        if self.old_pin.is_some() && !matches!(self.state.as_str(), "pin.setup.choose" | "pin.setup.confirm" | "alert.pin_mismatch") {
            self.old_pin = None;
        }
        self.words_leave_with_their_screens();
        Ok(snap)
    }

    /// The screen of a wallet's address, reached from the wallet list of the device: the
    /// address and the policy the wallet gives for the wallet, index and branch the
    /// screen is at. Where the wallet knows none (the recorded answers), the address is
    /// none: nothing is set and the screen keeps the placeholders of its tables, while
    /// the policy is said. Where the wallet refuses the place, the screen shows no
    /// address: the one it showed before is of another place.
    pub fn show_wallet_address(&mut self) {
        let wallet = self.str_var("wallet.name");
        let index = self.int_var("index").max(0) as u32;
        let branch = match self.str_var("branch").as_str() {
            "Change" => 1,
            branch => branch.trim_start_matches("Branch ").trim().parse().unwrap_or(0),
        };
        let network = self.str_var("network");
        match self.crypto.wallet_address(&wallet, index, branch, &network) {
            Ok(Some(shown)) => {
                // an empty address is no address: the screen keeps what it showed
                if !shown.address.is_empty() {
                    self.set("address", Var::Str(shown.address.clone()));
                }
                self.set("policy", Var::Str(shown.policy.clone()));
            }
            Ok(None) => {}
            Err(_) => {
                self.set("address", Var::Str(String::new()));
                self.set("policy", Var::Str(String::new()));
            }
        }
    }

    /// The screen of a master public key: the key of the device at the derivation the
    /// user chose, as the wallet gives it in the three forms the screen is made of
    /// (`show_xpub`, src/apps/xpubs/xpubs.py:280-296): the key in its canonical form, the
    /// same key in the SLIP-132 form its account type calls for (nothing where the path has
    /// none), and the origin that goes before it. Both switches are on, as the legacy opens
    /// the screen (src/apps/xpubs/screens.py:30-44). A wallet that refuses the derivation
    /// leaves no key: the one the screen showed before is of another path.
    pub fn show_xpub(&mut self) {
        // the path as the legacy asks for the key: without the slash a path typed on the keypad
        // ends with (`derivation.rstrip("/")`, src/apps/xpubs/xpubs.py:282)
        let derivation = template(&self.str_var("derivation"), &self.vars, &self.spec);
        let derivation = derivation.trim_end_matches('/');
        let network = self.str_var("network");
        let shown = self.crypto.xpub_export(derivation, &network).ok().flatten();
        let (canonical, slip132, origin) = match shown {
            Some(shown) => (shown.canonical, shown.slip132, shown.origin),
            None => (String::new(), String::new(), String::new()),
        };
        self.set("xpub.canonical", Var::Str(canonical));
        self.set("xpub.slip132", Var::Str(slip132));
        self.set("xpub.origin", Var::Str(origin));
        self.set("xpub.path_on", Var::Bool(true));
        self.set("xpub.slip_on", Var::Bool(true));
        self.show_xpub_text();
    }

    /// What the caption of the screen of a master public key says and its code holds: the
    /// legacy gives the same text to both (`XPubScreen`, src/apps/xpubs/screens.py:19-24,
    /// and `toggle_event`, :66-73). The origin goes before the key while the switch of the
    /// path is on; the key is in its SLIP-132 form while that switch is on and the path has
    /// one, and in its canonical form otherwise.
    pub fn show_xpub_text(&mut self) {
        let (canonical, slip132, origin) = (self.str_var("xpub.canonical"), self.str_var("xpub.slip132"), self.str_var("xpub.origin"));
        let on = |name: &str| self.vars.get(name) == Some(&Var::Bool(true));
        let path_part = if on("xpub.path_on") { origin } else { String::new() };
        let key_part = if on("xpub.slip_on") && !slip132.is_empty() { slip132 } else { canonical };
        self.set("xpub.path_part", Var::Str(path_part));
        self.set("xpub.key_part", Var::Str(key_part));
    }

    fn show_device_wallet_confirm(&mut self) {
        let derivation = template(&self.str_var("derivation"), &self.vars, &self.spec);
        let derivation = derivation.trim_end_matches('/');
        let wallet_type = self.str_var("wallet.type");
        let network = self.str_var("network");
        match self.crypto.device_wallet_descriptor(&wallet_type, derivation, &network) {
            Ok(Some(descriptor)) => {
                match self.crypto.wallet_policy(&descriptor) {
                    Ok(Some(policy)) => self.set("policy", Var::Str(policy)),
                    Ok(None) => {}
                    Err(_) => self.set("policy", Var::Str(String::new())),
                }
                self.device_wallet_descriptor = Some(descriptor);
            }
            Ok(None) => {
                self.device_wallet_descriptor = None;
            }
            Err(_) => {
                self.device_wallet_descriptor = None;
                self.set("policy", Var::Str(String::new()));
            }
        }
    }

    /// The screens with a `qrcode` row whose payload the legacy passes apart from the
    /// message (`qr_message` of `QRAlert`, `QRWithSD`): the recovery phrase as a code, the
    /// derivations of BIP-85 and the export of a wallet. Each asks the wallet when it is
    /// entered; where the wallet knows none, the flows hold what the legacy shows for the
    /// test mnemonic, and the screen shows that. A screen entered again from under a popup
    /// (`$pop`) asks nothing: it keeps what it held.
    pub fn show_code(&mut self, target: &str) {
        match target {
            "qr.mnemonic" => self.show_mnemonic_qr(),
            "bip85.mnemonic" | "bip85.qr" | "bip85.wif" | "bip85.xprv" | "bip85.entropy" => self.show_bip85(target),
            "wallet.export.qr" => self.show_wallet_export(),
            _ => {}
        }
    }

    /// The screens that hold a payload of a code, and keep it while they are shown, a
    /// popup of the host over them included.
    const CODE_SCREENS: [&'static str; 7] =
        ["qr.mnemonic", "bip85.mnemonic", "bip85.qr", "bip85.wif", "bip85.xprv", "bip85.entropy", "wallet.export.qr"];

    /// Keeps the payload of the code of the screen shown: as the text the screen shows
    /// where the code holds that text, and as lowercase hex where it holds other bytes (the
    /// compact SeedQR is the entropy, `src/keystore/ram.py:391`), which is how the layout of
    /// the row reads it (`layout.qrs`: `text`, then `hex`). Bytes that happen to read as text
    /// are still not the text of the screen: they are held as what they are.
    fn hold_code(&mut self, shown: &str, bytes: Vec<u8>) {
        if bytes == shown.as_bytes() {
            self.set("qr_message", Var::Str(shown.to_string()));
            self.set("qr_message_hex", Var::Str(String::new()));
        } else {
            let hex: String = bytes.iter().map(|byte| format!("{byte:02x}")).collect();
            self.set("qr_message", Var::Str(String::new()));
            self.set("qr_message_hex", Var::Str(hex));
        }
    }

    /// "Your mnemonic as QR code" (`show_mnemonic`, src/keystore/ram.py:386-396): the form
    /// is the one the user chose (`mnemonic qr form`, set by the row of the menu); the
    /// message and the bytes of the code are what the wallet gives for the phrase. Where
    /// the wallet knows none, the flow holds the message the legacy shows for the test
    /// mnemonic, and the code of the compact form is the bytes of the hex under it.
    fn show_mnemonic_qr(&mut self) {
        let form = match self.str_var("mnemonic qr form").as_str() {
            "digits" => SeedQr::Digits,
            "compact" => SeedQr::Compact,
            _ => SeedQr::Plaintext,
        };
        match self.crypto.seed_qr(form) {
            Ok(Some((text, bytes))) => {
                self.set("mnemonic qr message", Var::Str(text.clone()));
                self.hold_code(&text, bytes);
            }
            Ok(None) => {
                let text = self.str_var("mnemonic qr message");
                let bytes = if form == SeedQr::Compact { hex_codec::unhex_lower_only(&text).unwrap_or_default() } else { text.clone().into_bytes() };
                self.hold_code(&text, bytes);
            }
            Err(_) => {
                self.set("mnemonic qr message", Var::Str(String::new()));
                self.hold_code("", Vec::new());
            }
        }
    }

    /// The screens of BIP-85 (src/apps/bip85.py:106-116, :144-174): what the app derives
    /// for the entry the user chose and the index typed, as the wallet gives it; where the
    /// wallet knows none, the flow holds what the legacy derives from the test mnemonic.
    /// The code is the message (`QRAlert(title, message=mnemonic, note)`,
    /// `QRWithSD(title, message=res, note)` pass no `qr_message`). The screen of the QR
    /// code is entered from the screen of the words and asks nothing again.
    fn show_bip85(&mut self, target: &str) {
        if target != "bip85.qr" {
            let index = self.int_var("index").max(0) as u32;
            let what = match target {
                "bip85.mnemonic" => Bip85::Mnemonic(self.int_var("n").max(0) as usize),
                "bip85.wif" => Bip85::Wif,
                "bip85.xprv" => Bip85::Xprv,
                _ => Bip85::Hex(self.int_var("bytes").max(0) as usize),
            };
            match self.crypto.bip85(what, index) {
                Ok(Some(value)) => self.set("bip85 value", Var::Str(value)),
                Ok(None) => {}
                Err(_) => self.set("bip85 value", Var::Str(String::new())),
            }
        }
        let value = self.str_var("bip85 value");
        self.hold_code(&value, value.clone().into_bytes());
    }

    /// "Export wallet" (`export_menu`, src/apps/wallets/wallet.py:78-87): the object the
    /// legacy encodes, `json.dumps` of the descriptor of the first branch with its
    /// checksum and the label, as the wallet gives it; where the wallet knows none, the
    /// flow holds what the legacy encodes for the Default wallet on regtest.
    fn show_wallet_export(&mut self) {
        let wallet = self.str_var("wallet.name");
        let export = match self.crypto.wallet_export(&wallet) {
            Ok(Some(json)) => json,
            Ok(None) => self.str_var("wallet export"),
            Err(_) => String::new(),
        };
        self.hold_code(&export, export.clone().into_bytes());
    }

    /// What a request that shows an address puts on the screen: the wallet, its place
    /// in it, the address and the policy the wallet gives.
    fn show_address(&mut self, shown: &ShownAddress) {
        let branch = match shown.branch {
            0 => String::from("Receiving"),
            1 => String::from("Change"),
            branch => format!("Branch {branch}"),
        };
        self.set("wallet.name", Var::Str(shown.wallet.clone()));
        self.set("index", Var::Int(i64::from(shown.index)));
        self.set("branch", Var::Str(branch));
        self.set("address", Var::Str(shown.address.clone()));
        self.set("policy", Var::Str(shown.policy.clone()));
    }

    /// The files the keystore of the flash keeps, as the legacy keeps them: the row that ends
    /// on the alert of a save adds the file of the name typed on the screen of the name
    /// (`save_mnemonic`, src/keystore/flash.py:227-239), the row of a delete removes the file
    /// chosen on the list (`delete_mnemonic`, :295-306). The list of the selection reads them
    /// (`buttons_of`).
    ///
    /// Where the keystore at rest keeps the files, its list is the model's once the row is
    /// done with the flash (`keystore_step`): a save on the flash, and a delete, after which
    /// nothing is saved where nothing is left. Where it keeps nothing the list follows the
    /// row alone.
    fn keep_key_files(&mut self, row: &Transition, chosen: Option<&J>) {
        let saved_to_the_flash = row.to.as_deref() == Some("alert.key_stored") && self.str_var("media") != "sd";
        let deleted = row.to.as_deref() == Some("alert.key_deleted");
        if !self.keystore.keeps_nothing() {
            if saved_to_the_flash || deleted {
                if let Ok(files) = self.keystore.files() {
                    self.set("key files", Var::List(files.clone()));
                    if deleted {
                        self.set("key_saved", Var::Bool(!files.is_empty()));
                    }
                }
            }
            return;
        }
        let mut files = self.key_files();
        match row.to.as_deref() {
            Some("alert.key_stored") => {
                // a key saved to the SD card is a file of the card, not of the flash
                // (src/keystore/sdcard.py:61-91)
                let name = self.str_var("seed name");
                if saved_to_the_flash && !name.is_empty() && !files.contains(&name) {
                    files.push(name);
                }
            }
            Some("alert.key_deleted") => match chosen.and_then(J::as_str) {
                Some(file) => files.retain(|name| Self::key_file(name) != file),
                None => return,
            },
            _ => return,
        }
        files.sort();
        self.set("key files", Var::List(files));
    }

    /// What the wallet must do before a row is applied, or the row is refused: the model
    /// never says a key is loaded, or a wallet added, that the wallet does not have.
    /// `chosen` is the value the list gave for the file clicked. A key at rest on the flash
    /// is the keystore's to open: on the row of the list that chooses the file, from the
    /// init menu or from the menu of the storage, the words go from the keystore to the
    /// wallet before the alert that says the key is loaded (`load_mnemonic`,
    /// src/keystore/flash.py:254-268), and the OK of the alert loads nothing again. The PIN
    /// loads no key: the legacy takes the file out of the keystore where the user chooses
    /// it, alone (src/specter.py:280-285). A file the keystore cannot open refuses the row,
    /// and the wallet keeps the key it had. Where the keystore keeps nothing the wallet is
    /// asked for the file of the SD card, as the Python model reads it.
    fn wallet_before(&mut self, t: &Transition, chosen: Option<&J>) -> Result<(), String> {
        if t.from == "storage.select_file" && matches!(t.to.as_deref(), Some("alert.key_loaded" | "alert.key_loaded_storage")) && !self.keystore.keeps_nothing() {
            let name = chosen
                .and_then(J::as_str)
                .and_then(Self::name_of_key_file)
                .ok_or(String::from("the file chosen is not one of the keystore"))?;
            let words = self
                .keystore
                .load_words(name)
                .map_err(|refused| format!("the keystore refused the load: {refused}"))?;
            self.crypto.load_mnemonic(&words)?;
            self.kept_key_came();
            return Ok(());
        }
        // the screen of a new key shows what the wallet makes for it: when the screen
        // opens, and again when the user asks for another count of words. Its Done makes
        // the words shown the key. A return to the screen (a popup over it closed) makes
        // no new key: the words the user may have written down stay.
        if t.to.as_deref() == Some("mnemonic.new") {
            self.make_phrase(self.int_var("words").max(0) as usize)?;
        }
        // the export of the key asks the wallet for its words each time it is drawn. The
        // way to it begins here (a PIN is entered on the way), so a wallet that cannot
        // give them refuses the way where it can still be turned down
        if t.from == "prompt.mnemonic_warning" && t.push.as_deref() == Some("mnemonic.export") {
            self.crypto.phrase()?;
        }
        if t.from == "mnemonic.new" {
            for op in &t.set {
                if op["key"].as_str() == Some("words") {
                    self.make_phrase(op["value"].as_i64().unwrap_or(12).max(0) as usize)?;
                }
            }
        }
        // the backup of the legacy makes the words of the request the key of the device
        // when the user confirms them. The wallets are the default one again, as after an
        // import of the legacy (`set_mnemonic` calls `init_apps`); its backup app calls the
        // keystore alone and leaves the wallets of the key before in place
        // (src/apps/backup.py): a wallet of another key is not kept here
        if t.from == "prompt.backup" && t.arg.as_deref() == Some("Confirm") {
            self.crypto.load_mnemonic(&self.str_var("payload"))?;
            self.set("mnemonic_loaded", Var::Bool(true));
            self.set("wallets", Var::List(vec![String::from("Default")]));
            self.kept_key_came();
        }
        // the passphrase of the settings derives the key again from the words that are
        // loaded, as the legacy does (`set_mnemonic(password=pwd)` and `init_apps`,
        // src/specter.py:419-424): what the screen holds is what was typed on it since it
        // was entered, so nothing typed is the key of the words alone again. The wallets are
        // those of the fingerprint that comes of it, the default one where the key is
        // another one (src/apps/wallets/manager.py:83-99, `create_default_wallet` :753-766)
        if t.from == "input.passphrase" && t.arg.as_deref() == Some("\u{F00C} Done") {
            let typed = if self.typed_on.contains(t.from.as_str()) { self.str_var("passphrase") } else { String::new() };
            let another = self.crypto.set_passphrase(&typed)?;
            if another {
                self.set("wallets", Var::List(vec![String::from("Default")]));
                self.kept_key_came();
            }
        }
        // the user locks the device: the wallet keeps the key and refuses everything for
        // it until the PIN is entered again
        if t.from == "menu.main" && t.arg.as_deref() == Some("Lock device") {
            self.crypto.lock();
            self.keystore.lock();
            self.host_closed = true;
        }
        // the way to the export asks for the PIN with the key locked, as the keystore of
        // the legacy locks itself before it asks (`show_mnemonic`, src/keystore/ram.py):
        // nothing is answered for the key until the PIN is right, and the right PIN ends
        // the lock as below
        if t.from == "prompt.mnemonic_warning" && t.to.as_deref() == Some("pin.enter") {
            self.crypto.lock();
            self.keystore.lock();
            self.host_closed = true;
        }
        // the way to another smartcard asks for the PIN of the card that is in place with the
        // keystore locked: `lock`, `unlock`, `lock` again (src/keystore/memorycard.py:415-417),
        // so nothing is answered for the key until the PIN is right
        if t.from == "prompt.card_switch" && t.to.as_deref() == Some("pin.enter") {
            self.crypto.lock();
            self.keystore.lock();
            self.host_closed = true;
        }
        // the PIN was right: the key of a device the user locked is back (on a device that
        // was not locked the call changes nothing), and the device is open to its host
        // again, as the main menu of the legacy enables it after `lock` and `unlock`
        // (src/specter.py:367-370, :334-338)
        if t.from == "pin.enter" && t.do_.as_deref() == Some("pin") && t.arg.as_deref() == Some("correct") {
            self.crypto.unlock();
            self.host_closed = false;
        }
        // the PIN is set: the keystore is unlocked from here (`setup_pin`, `_set_pin`,
        // src/keystore/ram.py:289-294) and the init menu that follows enables the hosts.
        // The other row of the screen leads to the alert of a PIN that does not match
        if t.from == "pin.setup.confirm" && t.to.as_deref() != Some("alert.pin_mismatch") {
            self.host_closed = false;
        }
        for op in &t.set {
            if op["op"].as_str() != Some("set") || op["key"].as_str() != Some("mnemonic_loaded") {
                continue;
            }
            if op["value"].as_bool() != Some(true) {
                // a wipe: the phrase the model showed goes with the key
                self.crypto.unload();
                self.kept_key_left();
                self.forget_secrets();
                continue;
            }
            // where the key comes from is the screen the row is on
            match t.from.as_str() {
                "storage.select_file" | "alert.key_loaded_storage" => {
                    if self.keystore.keeps_nothing() {
                        self.crypto.load_kept("storage")?;
                    }
                }
                // the words the card gave when its alert was reached, where it gave any;
                // a card that reads nothing leaves what the wallet kept for the device
                "alert.card_key_loaded" => match self.card_key.take() {
                    Some(words) => self.crypto.load_mnemonic(&words)?,
                    None => self.crypto.load_kept("card")?,
                },
                // the words the new-key screen showed, the ones typed on the recover
                // screen, or the ones the host sent to the import screen: which of them,
                // the screen the row is on says. The words of an import are forgotten
                // with the request, which its Confirm always ends
                _ => {
                    let words = match t.from.as_str() {
                        "mnemonic.new" => self.words_shown("mnemonic.new").join(" "),
                        "mnemonic.imported" => self.str_var("import words"),
                        _ => self.str_var("recover_text"),
                    };
                    self.crypto.load_mnemonic(&words)?;
                }
            }
            self.kept_key_came();
        }
        if t.from == "wallet.confirm" && t.arg.as_deref() == Some("Confirm") {
            if let Some(name) = t.set.iter().find(|op| op["op"] == "wallet_append").map(|op| self.str_var(op["key"].as_str().unwrap_or_default())) {
                let (_, descriptor) = if self.in_host_request {
                    self.host_wallet()
                } else {
                    (String::new(), self.device_wallet_descriptor.take().unwrap_or_default())
                };
                self.crypto.add_wallet(&name, &descriptor)?;
                // and the card keeps it, for the next start of the device (`kept`)
                self.kept_wallet_stored(&name, &descriptor);
            }
        } else if t.from == "wallet.confirm" {
            self.device_wallet_descriptor = None;
        }
        Ok(())
    }

    /// The words of a new key are the model's only while the screen that shows them is
    /// up, under a popup of the host included: a popup is over the screen that was up when
    /// it opened, and what that screen kept, it keeps.
    fn words_leave_with_their_screens(&mut self) {
        if !self.in_host_request && self.state != "mnemonic.new" {
            self.set("new key words", Var::Str(String::new()));
        }
        // what the screens of a code hold of the key leaves with them: the forms of the
        // recovery phrase, and the words, keys and entropy BIP-85 derives
        if !self.in_host_request && !Self::CODE_SCREENS.contains(&self.state.as_str()) {
            for var in ["qr_message", "qr_message_hex", "mnemonic qr message", "bip85 value"] {
                if self.vars.get(var).is_some_and(|held| held.as_str() != "") {
                    self.set(var, Var::Str(String::new()));
                }
            }
        }
    }

    /// How many screens a row's `$pop` takes off the stack.
    fn depth_of(&self, t: &Transition) -> usize {
        match &t.depth {
            J::Number(n) => n.as_i64().unwrap_or(1) as usize,
            J::String(s) if s.starts_with('$') => self.vars.get(&s[1..]).and_then(|v| if let Var::Int(i) = v { Some(*i as usize) } else { None }).unwrap_or(1),
            _ => 1,
        }
    }

    /// True while the model is on one of the screens the command table names for the request
    /// under way.
    fn in_request_screens(&self) -> bool {
        self.command_screens(self.host_cmd.as_deref().unwrap_or("")).contains(&self.state)
    }

    /// Closes what a request left open when a row walked out of it without `$pop`. The
    /// screen the request opened over stays on the stack: a row that walks out does not
    /// take it, only `$pop` does, so the way back from the walk-out closes on it. True
    /// when a wallet's screen got its own back.
    fn leave_request(&mut self) -> bool {
        if self.in_host_request {
            self.in_host_request = false;
            self.as_popup = false;
            self.request_over()
        } else {
            false
        }
    }

    /// The confirmation an action gives where it gives one: Confirm at the confirmation of a
    /// transaction (`tx.confirm`), on the pages of the transaction the review showed
    /// ([`Model::reviewed`]). Nothing for any other action, and nothing where the pages on
    /// the screen are not those of the review: what the user confirmed then is not the
    /// transaction the wallet will sign.
    fn confirmation_given(&self, state: &str, action: &Action) -> Option<Confirmation> {
        if state != "tx.confirm" || !matches!(action, Action::Click(label) if label == "Confirm") {
            return None;
        }
        let reviewed = self.reviewed.as_ref()?;
        let shown = match (self.vars.get("page lines"), self.vars.get("page2 lines")) {
            (Some(Var::List(page)), Some(Var::List(page2))) => page == &reviewed.page && page2 == &reviewed.page2,
            _ => false,
        };
        if !shown {
            return None;
        }
        // and a row of the page is on the screen: a title that pushes every row of the page
        // off it leaves nothing that was read
        if !page_of(&self.spec, self, &self.snapshot()).is_some_and(|page| page.shown > 0) {
            return None;
        }
        let details = self.vars.get("details") == Some(&Var::Bool(true));
        let first = self.int_var(if details { "page2 scroll" } else { "page scroll" });
        Some(Confirmation { digest: reviewed.digest, details, first: first.max(0) as usize })
    }


    /// The confirmation the user just gave at the confirmation of a transaction: the
    /// transaction it names, and where the user stood on the pages. It is there between the
    /// Confirm of `tx.confirm` and the answer of the wallet to the signature, and nowhere
    /// else.
    pub fn confirmation(&self) -> Option<Confirmation> {
        self.confirmed
    }

    /// The request of the host is over, however it ended: what was read or sent for it is
    /// forgotten here and in the wallet, and what its popup wrote over the screen under
    /// it is put back. True when a wallet's screen got its own back.
    fn request_over(&mut self) -> bool {
        self.review_open = false;
        self.reviewed = None;
        self.confirmed = None;
        self.host_flags.clear();
        self.host_args.zeroize();
        for var in ["inputs summary", "num_inputs", "page lines", "page2 lines", "custom sighash list", "signed_inputs", "sighash", "page scroll", "page2 scroll", "details"] {
            self.vars.remove(var);
        }
        self.forget_words();
        // the words of a backup are the wallet's once it took them, and nobody's otherwise
        if self.host_cmd.as_deref() == Some("backup") {
            for var in ["payload", "mnemonic"] {
                self.vars.remove(var);
            }
        }
        self.answer_signed = None;
        self.release_signed_psbt();
        self.qr_code = None;
        let under = self.wallet_under.take();
        let back = under.is_some();
        if let Some(under) = under {
            for (name, value) in Self::WALLET_VARS.iter().zip(under) {
                match value {
                    Some(value) => {
                        self.vars.insert((*name).to_string(), value);
                    }
                    None => {
                        self.vars.remove(*name);
                    }
                }
            }
        }
        self.crypto.cancel();
        back
    }

    /// Keeps what the wallet's screens show for the screen under the popup a request is
    /// about to open: the popup writes the wallet of the request into the variables
    /// ([`Model::WALLET_VARS`]), and the screen the device was on has its own back when
    /// the request is over, whatever closes it.
    fn keep_wallet_screen(&mut self) {
        self.wallet_under = Some(core::array::from_fn(|at| self.vars.get(Self::WALLET_VARS[at]).cloned()));
    }

    /// The variables that hold a secret for a time: the PIN, a passphrase, the words of a
    /// key as they are typed, shown or sent, and what a request of the host carried of it.
    const SECRET_VARS: [&'static str; 13] = [
        "pin",
        "pin_tmp",
        "pin_input",
        "passphrase",
        "recover_text",
        "new key words",
        "import words",
        "mnemonic",
        "mnemonic qr message",
        "bip85 value",
        "qr_message",
        "qr_message_hex",
        "payload",
    ];

    /// The secrets the model holds for a time are not kept past a wipe: each variable is
    /// what it was at the first start (the default of the spec, or not there), let go of
    /// wiped as [`Var`] is, and what is left of the request of the host is wiped too.
    fn forget_secrets(&mut self) {
        for var in Self::SECRET_VARS {
            match self.spec.default_variables.get(var) {
                Some(default) => self.set(var, Var::from_json(default)),
                None => {
                    self.vars.remove(var);
                }
            }
        }
        self.host_args.zeroize();
        self.release_signed_psbt();
        self.card_key = None;
        self.old_pin = None;
        self.card_forget();
        self.qr_forget();
    }

    /// The words the host sent for an import are not the model's to keep: they are the
    /// wallet's once it took them, and nobody's when the import was not confirmed.
    fn forget_words(&mut self) {
        self.set("import words", Var::Str(String::new()));
    }

    /// Asks the wallet for a new key of `words` words and keeps what is to be shown for
    /// it: the words the wallet made, or the recorded phrase where it names none.
    fn make_phrase(&mut self, words: usize) -> Result<(), String> {
        let made = self.crypto.generate(words)?;
        let shown = if made.is_empty() { self.recorded_phrase() } else { made };
        self.set("new key words", Var::Str(shown));
        Ok(())
    }

    /// The phrase the spec records for its test mnemonic: what the model shows where the
    /// wallet names no words.
    fn recorded_phrase(&self) -> String {
        self.spec.test_vector("phrase").unwrap_or_default().to_string()
    }

    /// The phrase a mnemonic table shows on a state: nothing for any state whose screen has no
    /// word table (the wallet is not asked); what the user typed on a state that takes a
    /// mnemonic; on the export of the key what the wallet holds for the device, asked of it
    /// each time; on the screen of a new key what the wallet made for it while the screen is
    /// up; on an import, and on the backup request of the legacy, the words the host sent, as
    /// they were sent; on any other table a phrase a row took from the harness. Where nothing
    /// is there to show, the test vector, the key of the model device, for the wallet of the
    /// recorded answers; where the wallet holds the words of a key, no words at all, never
    /// another key's; and none either where it refuses the export of its words.
    pub fn phrase_for(&self, state: &str) -> String {
        if !shows_word_table(&self.spec, state) {
            return String::new();
        }
        let recorded = self.recorded_phrase();
        if self.spec.transitions.iter().any(|t| t.from == state && t.do_ == Some("mnemonic".into())) {
            return self.str_var("recover_text");
        }
        if state == "mnemonic.export" {
            return match self.crypto.phrase() {
                Ok(held) if !held.is_empty() => held,
                Ok(_) => recorded,
                Err(_) => String::new(),
            };
        }
        // the words of the backup request of the legacy, as the host sent them: nothing
        // where it sent none
        if state == "prompt.backup" {
            return self.str_var("mnemonic");
        }
        // the table of BIP-85 lists the words the app derives from the key (`bip85 value`,
        // set where its screen is entered); where nothing was derived, no words of another
        // key stand in for them
        if state == "bip85.mnemonic" {
            return self.str_var("bip85 value");
        }
        let (held, as_sent) = match state {
            "mnemonic.new" => (self.str_var("new key words"), false),
            "mnemonic.imported" => (self.str_var("import words"), true),
            _ => (self.str_var("mnemonic"), false),
        };
        if !(held.is_empty() || (!as_sent && held.split_whitespace().count() < 12)) {
            return held;
        }
        // nothing to show: the test vector stands in for the device of the recorded
        // answers; where the wallet holds the words of a key, no words of another key are
        // shown (a table of words derived from the key, BIP-85, that this build derives none of)
        match self.crypto.phrase() {
            Ok(held) if !held.is_empty() => String::new(),
            _ => recorded,
        }
    }

    /// The words the mnemonic table of a state lists, in its order: the phrase the table
    /// shows. The screen of a new key lists the count of words the user asked for; every
    /// other table the whole phrase.
    pub fn words_shown(&self, state: &str) -> Vec<String> {
        let mut words: Vec<String> = self.phrase_for(state).split_whitespace().map(|w| w.to_string()).collect();
        if state == "mnemonic.new" {
            let count = self.int_var("words");
            if count > 0 {
                words.truncate(count as usize);
            }
        }
        words
    }

    /// The last screen of a request that was signed: USB answers with the PSBT itself,
    /// so the answer is made the moment that screen is reached. The signature is for the
    /// transaction the user confirmed at its review, and for no other: the wallet is asked
    /// with the digest the confirmation names, and nothing is signed where no confirmation
    /// was given ([`UNCONFIRMED`]) or where the wallet holds another transaction
    /// ([`ANOTHER_TRANSACTION`]). `false` when nothing was signed: the host has the line of
    /// the refusal, and the screen that says the transaction is signed must not stay up.
    fn signed(&mut self) -> bool {
        if !(self.review_open && self.state == "alert.tx_signed" && self.host_result.is_none()) {
            return true;
        }
        self.sign_reviewed()
    }

    /// The signature for the transaction the user confirmed at its review, and for no
    /// other ([`Model::signed`]): taken wherever the request ends on it, before the alert
    /// of the way over USB for the request of a file of the card (`sdhost`). `false` when
    /// nothing was signed, and the host has the line of the refusal.
    pub(crate) fn sign_reviewed(&mut self) -> bool {
        self.review_open = false;
        let Some(confirmed) = self.confirmed.take() else {
            self.host_result = Some(format!("error: {UNCONFIRMED}"));
            return false;
        };
        // what the user chose on the prompt about sighash flags is the spec's variable
        // `sighash`: `ALL` is "Only sign ALL", anything else the types provided
        let sighash = if self.str_var("sighash") == "ALL" { Sighash::DefaultOnly } else { Sighash::Provided };
        match self.crypto.sign(sighash, confirmed.digest) {
            Ok(answer) => {
                self.host_result = Some(answer.clone());
                self.answer_signed = Some(answer);
                true
            }
            Err(refused) => {
                self.host_result = Some(refused);
                false
            }
        }
    }

    /// The request ends here with a refusal of the wallet: back to the screen the request
    /// came from, the way a request the user backed out of ends.
    fn request_refused(&mut self) -> Snapshot {
        self.leave_request();
        self.close_host_popup()
    }

    /// The name and the descriptor of the wallet the host wants to add.
    fn host_wallet(&self) -> (String, String) {
        // a payload with no name in it is all descriptor, and the wallet is "Imported"
        let (name, descriptor) = self.host_args.split_once('&').unwrap_or(("Imported", self.host_args.as_str()));
        let name = if name.is_empty() { "Imported" } else { name };
        (name.to_string(), descriptor.to_string())
    }

    fn map_host_result(&self, result: Option<&str>) -> Option<String> {
        // the placeholders of the flow tables: what the wallet answers to the request
        let refused = |r: Result<String, String>| r.unwrap_or_else(|refused| refused);
        match result {
            Some("<base64 signature>") => Some(refused(self.crypto.sign_message(&self.host_args, &self.str_var("network")))),
            Some("<wif>") => Some(refused(self.crypto.slip77())),
            Some("<label>") => Some(self.str_var("label")),
            other => other.map(str::to_string),
        }
    }

    fn apply_set(&mut self, ops: &[J], flags: &BTreeMap<String, Val>) {
        for op in ops {
            let kind = op["op"].as_str().unwrap_or("");
            let key = op["key"].as_str().unwrap_or("");
            let fval = |name: &str| flags.get(name).cloned().unwrap_or(Val::Null);
            match kind {
                "clear_stack" => self.stack.clear(),
                "set" => self.set(key, Var::from_json(&op["value"])),
                "set_from" => {
                    let from = op["from"].as_str().unwrap_or("");
                    let mut v = match from {
                        "pin" | "text" | "label" => fval(&format!("${}", from)),
                        "value" => fval("$value"),
                        "recommended type" => match recommended_type(&self.str_var("derivation")) {
                            Some(t) => Val::Str(t.to_string()),
                            None => Val::Null,
                        },
                        "index+1" => Val::Int(self.int_var("index") + 1),
                        "index-1" => Val::Int((self.int_var("index") - 1).max(0)),
                        "changed" => Val::Bool(true),
                        "-1" => Val::Int(self.int_var("attempts_left") - 1),
                        "attempts_max" => Val::Int(self.int_var("attempts_max")),
                        "account_input or 0" => Val::Int(typed_number(&self.str_var("account_input")).unwrap_or(0)),
                        "account_input or account" => Val::Int(typed_number(&self.str_var("account_input"))
                            .unwrap_or_else(|| self.int_var("account"))),
                        "m/$text" => Val::Str(typed_path(&self.str_var("account_input"))),
                        "12 + 6*item for mnemonics" => Val::Int(12 + 6 * self.int_var("bip85.item")),
                        "derived" => Val::Str("derived mnemonic".into()),
                        "payload" => Val::Str(String::new()),
                        "mnemonic" => fval("$text"),
                        "rename_text" => Val::Str(self.str_var("rename_text")),
                        "request_label" => Val::Str(self.str_var("label_new")),
                        "current_label" => Val::Str(self.str_var("current label")),
                        _ => Val::Null,
                    };
                    let var = match &mut v {
                        Val::Str(s) => Var::Str(core::mem::take(s)),
                        Val::Int(i) => Var::Int(*i),
                        Val::Bool(b) => Var::Bool(*b),
                        Val::Null => Var::Null,
                    };
                    if key == "wallet.name" && from == "rename_text" {
                        let old = self.str_var("wallet.name");
                        let new = self.str_var("rename_text");
                        if let Some(Var::List(l)) = self.vars.get_mut("wallets") {
                            for w in l.iter_mut() {
                                if *w == old { *w = new.clone(); }
                            }
                        }
                        if old != new {
                            self.crypto.rename_wallet(&old, &new);
                            self.kept_wallet_renamed(&old, &new);
                        }
                    }
                    self.set(key, var);
                }
                "dec" => self.set(key, Var::Int(self.int_var(key) - 1)),
                "inc" => self.set(key, Var::Int(self.int_var(key) + 1)),
                "index+1" => self.set(key, Var::Int(self.int_var("index") + 1)),
                "index-1" => self.set(key, Var::Int((self.int_var("index") - 1).max(0))),
                "account_from_input" => {
                    let parsed = self.str_var("account_input").parse::<i64>().ok();
                    let v = parsed.unwrap_or(match op["fallback"].as_str() {
                        Some("account") => self.int_var("account"),
                        _ => 0,
                    });
                    self.set(key, Var::Int(v));
                }
                "derive_path" => self.set(key, Var::Str(typed_path(&self.str_var("account_input")))),
                "wallet_remove_current" => {
                    let name = self.str_var(key);
                    if let Some(Var::List(l)) = self.vars.get_mut("wallets") {
                        l.retain(|w| *w != name);
                    }
                    self.crypto.remove_wallet(&name);
                    self.kept_wallet_removed(&name);
                }
                "wallet_append" => {
                    let name = self.str_var(key);
                    if let Some(Var::List(l)) = self.vars.get_mut("wallets") {
                        l.push(name);
                    }
                }
                _ => {}
            }
        }
    }

    fn int_var(&self, key: &str) -> i64 {
        match self.vars.get(key) {
            Some(Var::Int(i)) => *i,
            Some(Var::Str(s)) => s.parse().unwrap_or(0),
            _ => 0,
        }
    }
}

/// The form of the code of a signed PSBT that an entry of `menu.sd_qr_format` names, by
/// the value the menu gives the entry: 1 Text, 2 Crypto-psbt, 3 Legacy BCUR, as the menu
/// of the legacy answers `qrfmt` (src/hosts/sd.py:165-169,179-184).
fn format_of(value: &J) -> Option<QrFormat> {
    match value.as_i64()? {
        1 => Some(QrFormat::Text),
        2 => Some(QrFormat::CryptoPsbt),
        3 => Some(QrFormat::LegacyBcur),
        _ => None,
    }
}

// ------------------------------------------------------------- view model
/// What a renderer draws: plain positioned widgets derived from the spec.
/// Toolkit-agnostic on purpose: `specte-render` (embedded-graphics) draws this, and a renderer
/// of another toolkit is to draw the same.
/// `opacity` is the text opacity in percent (100 = plain).
#[derive(Clone, Debug, PartialEq)]
pub struct Lbl {
    pub x: i64, pub y: i64, pub w: i64, pub h: i64,
    pub text: String, pub size: i64, pub color: String, pub center: bool, pub wrap: bool, pub opacity: i64,
    /// a wrapping text without a space to break at (an xpub, an address) breaks anywhere, the way
    /// lv.label breaks a word longer than its line
    pub char_wrap: bool,
}

#[derive(Clone, Debug, PartialEq)]
pub struct BtnVm {
    pub x: i64, pub y: i64, pub w: i64, pub h: i64,
    pub text: String, pub color: String, pub text_color: String, pub enabled: bool,
}

/// An ON/OFF switch: the track fills the box, the knob is a square of the box height.
/// `action` is the click label a tap sends (the toggle row of the state); empty = no row, no tap.
#[derive(Clone, Debug, PartialEq)]
pub struct SwVm {
    pub x: i64, pub y: i64, pub w: i64, pub h: i64,
    pub on: bool, pub track: String, pub track_on: String, pub knob: String, pub action: String,
}

/// A single-line text area: the text typed so far, centred in its box. `spacing` is the letter
/// space in px; a masked area (a PIN) holds one mask character per character typed.
#[derive(Clone, Debug, PartialEq)]
pub struct TaVm {
    pub x: i64, pub y: i64, pub w: i64, pub h: i64,
    pub text: String, pub size: i64, pub color: String, pub spacing: i64,
    /// the entry is masked (a PIN): the text is mask characters, never what was typed
    pub masked: bool,
}

/// One key of a button map (keypad). `key` is what a tap sends, as the harness names it
/// (a digit, or the LVGL symbol of OK / backspace); `text` is what is drawn on the key.
/// A blank cell has both empty and takes no tap.
#[derive(Clone, Debug, PartialEq)]
pub struct KeyVm {
    pub x: i64, pub y: i64, pub w: i64, pub h: i64,
    pub key: String, pub text: String, pub size: i64, pub color: String, pub text_color: String,
}

#[derive(Clone, Debug, PartialEq)]
pub struct QrVm {
    pub x: i64, pub y: i64, pub w: i64, pub h: i64,
    /// the payload of the row with what the model holds filled in
    pub payload: Vec<u8>,
    /// the payload where it is text; what is not text is its lowercase hex, as the legacy
    /// shows the compact SeedQR under its code (`hexlify(qr_msg)`, src/keystore/ram.py:392)
    pub text: String,
    /// modules per side; `modules` is the code row-major, true = dark
    pub n: usize,
    pub modules: Vec<bool>,
    /// the card (box) and the dark modules, and the radius of the card
    pub card: String, pub module: String, pub radius: i64,
    /// the square the code fills (quiet zone included), whole modules like lvgl: `zoom` px per module
    pub zoom: i64, pub quiet: i64, pub mx: i64, pub my: i64, pub ms: i64,
    /// The space left around every dark module, in pixels, when the screen's "Toggle
    /// transcribe" sets it (`qr.spacing`, src/gui/components/qrcode.py:67-72: the border of
    /// the code grows to 3 px and back, and the modules stand apart as a grid); 0 otherwise.
    pub spacing: i64,
}

/// A spinner arc (lv.arc, progress.py:17-21): a ring in its box with a 30 degree
/// segment, the first frame of the legacy animation (angles 0 to 30). `width` is the
/// thickness of the ring; `track` is the ring, `color` the segment.
#[derive(Clone, Debug, PartialEq)]
pub struct ArcVm {
    pub x: i64, pub y: i64, pub w: i64, pub h: i64,
    pub width: i64, pub color: String, pub track: String,
}

/// A message box (lv.mbox, mnemonic.py:378-387): a panel of the box's width holding its
/// text; `overlay` is the opacity in percent of the dark screen behind it. The buttons
/// the box adds come after it in `buttons`, in a row under the text.
#[derive(Clone, Debug, PartialEq)]
pub struct MboxVm {
    pub x: i64, pub y: i64, pub w: i64, pub h: i64,
    pub text: String, pub size: i64, pub color: String, pub panel: String,
    pub radius: i64, pub overlay: i64,
}

#[derive(Clone, Debug, PartialEq)]
pub struct ScreenWidgets {
    pub template: String,
    pub labels: Vec<Lbl>,
    pub buttons: Vec<BtnVm>,
    pub switches: Vec<SwVm>,
    pub areas: Vec<TaVm>,
    pub keys: Vec<KeyVm>,
    pub qrs: Vec<QrVm>,
    pub arcs: Vec<ArcVm>,
    pub mboxes: Vec<MboxVm>,
    /// the pages of the screen (lines more than a box holds): every row of each, and the
    /// rows on the screen
    pub pages: Vec<PageVm>,
    pub background: String,
    pub topbar: String,
}

/// What [`widget_trace`] says of one widget of a template: the reading `port/rendered.json`
/// is made of (the test `rendered` of `specte-render` writes it, the tools read it).
#[derive(Clone, Debug, PartialEq)]
pub struct WidgetTrace {
    /// the widget's rank in its template; [`usize::MAX`] for a row a menu draws of itself
    pub index: usize,
    pub kind: String,
    pub role: String,
    /// an arm of the builder draws it
    pub handled: bool,
    /// for a label: the builder gives it its text now
    pub text: bool,
}

/// The type and the role a widget of a template names, for the trace (nothing is allocated).
fn kind_of(w: &J) -> &str {
    w["type"].as_str().unwrap_or("")
}

fn role_of(w: &J) -> &str {
    w["role"].as_str().unwrap_or("")
}

/// One entry of the trace, when a trace is asked for.
fn trace_entry(
    trace: &mut Option<&mut Vec<WidgetTrace>>,
    index: usize,
    kind: &str,
    role: &str,
    handled: bool,
    text: bool,
) {
    if let Some(trace) = trace.as_deref_mut() {
        trace.push(WidgetTrace { index, kind: kind.to_string(), role: role.to_string(), handled, text });
    }
}

fn jstr(v: &J, key: &str) -> String {
    v[key].as_str().unwrap_or("").to_string()
}

fn jint(v: &J, key: &str, default: i64) -> i64 {
    v[key].as_i64().unwrap_or(default)
}

/// Display text: private-use glyphs (LVGL symbols) have no font outside LVGL.
pub fn plain(text: &str) -> String {
    spaced(&without_markup(text), " ")
}

/// [`plain`] with the line breaks kept: a label of the legacy shows them (lv.label breaks
/// its line at a newline), so a title or a line of a page that says several things says
/// them one under the other.
pub fn plain_lines(text: &str) -> String {
    without_markup(text)
        .split('\n')
        .map(|line| spaced(line, " "))
        .collect::<Vec<_>>()
        .join("\n")
}

/// The text with its runs of whitespace as one `separator`.
fn spaced(text: &str, separator: &str) -> String {
    text.split_whitespace().collect::<Vec<_>>().join(separator)
}

/// The text without what is not text.
fn without_markup(text: &str) -> String {
    // LVGL recolor markup ("#708092 \u{F040}#") is a colour directive around a glyph,
    // not text: drop the colour token, the closing mark and the private-use glyphs
    let stripped: String = text.chars().filter(|c| !is_symbol(*c)).collect();
    let mut out = String::new();
    let mut rest = stripped.as_str();
    // whether a colour directive is open: its closing mark is dropped with its opening one
    let mut open = false;
    while let Some(pos) = rest.find('#') {
        let (head, tail) = rest.split_at(pos);
        out.push_str(head);
        let hex = tail[1..].chars().take(6).collect::<String>();
        if !open && hex.len() == 6 && hex.chars().all(|c| c.is_ascii_hexdigit()) {
            rest = &tail[7..];
            open = true;
        } else if open {
            rest = &tail[1..];
            open = false;
        } else {
            // a '#' that opens no colour is a character (the number of an address:
            // `Default change #5`)
            out.push('#');
            rest = &tail[1..];
        }
    }
    out.push_str(rest);
    out
}

/// A text as `json.dumps` of Python writes it between quotes: a quote or a backslash
/// is escaped, and so is every character outside the printable ASCII, as `\u` (so that
/// the answer of a host command is the line the legacy answers).
pub fn json_string(text: &str) -> String {
    let mut out = String::from("\"");
    for c in text.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\u{08}' => out.push_str("\\b"),
            '\t' => out.push_str("\\t"),
            '\n' => out.push_str("\\n"),
            '\u{0c}' => out.push_str("\\f"),
            '\r' => out.push_str("\\r"),
            c if (c as u32) < 0x20 || (c as u32) > 0x7e => {
                let code = c as u32;
                if code > 0xffff {
                    // outside the plane a character is a pair of surrogates
                    let code = code - 0x10000;
                    out.push_str(&format!("\\u{:04x}\\u{:04x}", 0xd800 + (code >> 10), 0xdc00 + (code & 0x3ff)));
                } else {
                    out.push_str(&format!("\\u{code:04x}"));
                }
            }
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

/// Where a box of a button stands on the screen: its row, its column, then the box as the
/// template met it, so that two boxes on one row are told apart by their column and two on
/// one spot by their creation.
type Place = (i64, i64, usize);

/// The box that stands k-th on the screen among `places`, met in another order: top to
/// bottom, then left to right. `None` where fewer than `k` + 1 boxes are there.
fn kth_place(places: &[Place], k: usize) -> Option<usize> {
    // the place of a box is counted among the boxes, not sorted: a screen has a handful of
    // them, and the sort of the standard library cost 8,640 bytes of the firmware
    places.iter().position(|place| places.iter().filter(|other| other < &place).count() == k).map(|at| places[at].2)
}

/// The states that show a table their screen marks optional: the table of screens says of
/// such a widget that it is not on every state of the screen, and the compiled spec keeps
/// that it is optional, not where it is. The backup app of the legacy puts a table of the
/// mnemonic 30 under the message of its prompt (`MnemonicTable(scr)`,
/// src/apps/backup.py:27-28), on the state `prompt.backup` and nowhere else.
const OPTIONAL_TABLE_ON: [&str; 1] = ["prompt.backup"];

fn shows_word_table(spec: &Spec, state: &str) -> bool {
    let Some(tpl) = spec.states.get(state).and_then(|st| st.screen.as_deref()) else {
        return false;
    };
    let Some(widgets) = spec.templates.get(tpl).and_then(|t| t["widgets"].as_array()) else {
        return false;
    };
    widgets.iter().any(|w| {
        w["type"].as_str() == Some("table")
            && (w["optional"].as_bool() != Some(true) || OPTIONAL_TABLE_ON.contains(&state))
    })
}

/// The states whose page lists the lines a request read: the confirmation of a
/// transaction, where the TransactionScreen of the legacy fills its pages with what the
/// wallet read (transaction.py:32-37, 56-99). A prompt has a page as well, and it holds the
/// message of the prompt and nothing else (prompt.py:16-18): the lines of the request that
/// is open stand in a variable the whole request long, and were drawn over the message of
/// the prompt that asks about an input of an unknown wallet.
const LINES_ON: [&str; 1] = ["tx.confirm"];

pub fn snapshot_widgets(spec: &Spec, model: &Model, snap: &Snapshot) -> ScreenWidgets {
    let shown = model.words_shown(&snap.state);
    widgets_of(spec, model, snap, &shown, &mut None)
}

/// The page that is up on the screen, as [`snapshot_widgets`] draws it: for what asks of the
/// page alone (a scroll, a confirmation). The wallet is asked for nothing here.
pub fn page_of(spec: &Spec, model: &Model, snap: &Snapshot) -> Option<PageVm> {
    widgets_of(spec, model, snap, &[], &mut None).pages.into_iter().next()
}

/// The view model of the screen, as [`snapshot_widgets`] builds it, and what the builder
/// decided for every widget of the template it met ([`WidgetTrace`]). A widget of the template
/// that no entry names is one no state reaches (a menu draws its own rows).
pub fn widget_trace(spec: &Spec, model: &Model, snap: &Snapshot) -> (ScreenWidgets, Vec<WidgetTrace>) {
    let mut entries = Vec::new();
    let mut trace = Some(&mut entries);
    let shown = model.words_shown(&snap.state);
    let vm = widgets_of(spec, model, snap, &shown, &mut trace);
    (vm, entries)
}

fn widgets_of(
    spec: &Spec,
    model: &Model,
    snap: &Snapshot,
    words_shown: &[String],
    trace: &mut Option<&mut Vec<WidgetTrace>>,
) -> ScreenWidgets {
    let theme = &spec.theme;
    let colors = &theme["colors"];
    let layout = &theme["layout"];
    let s = |v: &J, k: &str| jstr(v, k);
    let background = s(colors, "background");
    let net = model.str_var("network");
    let topbar = theme["network_names"].get(&net).or(theme["network_colors"].get(&net)).and_then(|c| c.as_str()).unwrap_or("#000000").to_string();
    let mut out = ScreenWidgets { template: snap.template.clone(), labels: vec![], buttons: vec![], switches: vec![], areas: vec![], keys: vec![], qrs: vec![], arcs: vec![], mboxes: vec![], pages: vec![], background, topbar };
    let px_of = |font: &str| jint(&theme["fonts"][font], "px", 22);
    let style_of = |name: &str| -> (i64, String, bool) {
        let st = &theme["styles"][name];
        (px_of(st["font"].as_str().unwrap_or("roboto_22")), s(st, "color"), st["align"].as_str() == Some("center"))
    };
    // the theme font whose line height fills a box of this height (a 31 px text area is roboto_28);
    // no font fits: the generic text size
    let font_filling = |h: i64| theme["fonts"].as_object().and_then(|fs| fs.iter().find(|(_, f)| jint(f, "line_height", 0) == h))
        .map(|(name, _)| px_of(name)).unwrap_or_else(|| style_of("body").0);
    let st = match spec.states.get(&snap.state) { Some(st) => st, None => return out };
    let push_label = |out: &mut ScreenWidgets, x: i64, y: i64, w: i64, h: i64, text: &str, style: &str, wrap: bool| {
        let (size, color, center) = style_of(style);
        let text = plain_lines(text);
        let char_wrap = wrap && !text.chars().any(char::is_whitespace);
        out.labels.push(Lbl { x, y, w, h, text, size, color, center, wrap, char_wrap, opacity: 100 });
    };
    if let Some(mid) = &st.menu {
        let menu = &spec.menus[mid];
        let pad = jint(layout, "padding", 20);
        let bh = jint(layout, "button_height", 70);
        let pitch = jint(layout, "button_row_pitch", 85);
        let width = jint(&theme["display"], "width", 480) - 2 * pad;
        let mut y = jint(layout, "menu_first_y", 60);
        if !snap.title.is_empty() {
            trace_entry(trace, usize::MAX, "label", "title", true, true);
            push_label(&mut out, pad, 20, width, 31, snap.title.as_str(), "title", false);
        }
        if let Some(n) = st.note.as_ref().filter(|n| !n.is_empty()).or(menu.note.as_ref()) {
            trace_entry(trace, usize::MAX, "label", "note", true, true);
            push_label(&mut out, pad, 56, width, 18, &template(n, &model.vars, spec), "hint", false);
        }
        let button_color = s(colors, "button");
        let text_button = s(colors, "text_button");
        for row in model.menu_rows(spec, menu) {
            match row {
                MenuRow::Section(text) => {
                    trace_entry(trace, usize::MAX, "label", "section", true, true);
                    push_label(&mut out, pad, y + 10, width, 18, &text, "hint", false);
                    y += jint(layout, "section_title_pitch", 45);
                }
                MenuRow::Button(button) => {
                    trace_entry(trace, usize::MAX, "btn", "item", true, true);
                    out.buttons.push(BtnVm {
                        x: pad,
                        y,
                        w: width,
                        h: bh,
                        text: plain(&button.text),
                        color: button_color.clone(),
                        text_color: text_button.clone(),
                        enabled: true,
                    });
                    y += pitch;
                }
                MenuRow::Spacer => {
                    y += jint(layout, "menu_spacer", 40);
                }
            }
        }
        if menu.back.is_some() {
            let text = plain(&menu.back.as_ref().and_then(|b| b.get("label")).and_then(|l| l.as_str()).unwrap_or("\u{F053} Back").to_string());
            trace_entry(trace, usize::MAX, "btn", "back", true, true);
            out.buttons.push(BtnVm { x: pad, y: 700, w: width, h: bh, text, color: button_color, text_color: text_button, enabled: true });
        }
        return out;
    }
    let Some(tpl) = &st.screen else { return out };
    let widgets = spec.templates.get(tpl).map(|t| t["widgets"].as_array().cloned().unwrap_or_default()).unwrap_or_default();
    let pad = jint(layout, "padding", 20);
    let width = jint(&theme["display"], "width", 480) - 2 * pad;
    let box_of = |w: &J| -> [i64; 4] {
        let b = w["box"].as_array().map(|a| a.iter().map(|v| v.as_i64().unwrap_or(0)).collect::<Vec<_>>()).unwrap_or_default();
        [b.first().copied().unwrap_or(pad), b.get(1).copied().unwrap_or(0), b.get(2).copied().unwrap_or(width), b.get(3).copied().unwrap_or(0)]
    };
    let button_color = s(colors, "button");
    let text_button = s(colors, "text_button");
    // toggle rows of the state (a `toggle` action, or a click on "toggle"): a switch is ON while
    // the variables its row sets already hold that value, and a tap repeats the row's action
    let toggles: Vec<&Transition> = spec.transitions.iter()
        .filter(|t| t.from == snap.state && matches!(t.do_.as_deref(), Some("toggle") | Some("click"))
            && (t.do_.as_deref() == Some("toggle") || t.arg.as_deref() == Some("toggle")))
        .collect();
    let switch_is_on = |t: Option<&Transition>| -> bool {
        t.filter(|t| !t.set.is_empty()).map(|t| t.set.iter().all(|op| {
            op["op"].as_str() == Some("set")
                && model.vars.get(op["key"].as_str().unwrap_or("")).map(|v| *v == Var::from_json(&op["value"])).unwrap_or(false)
        })).unwrap_or(false)
    };
    let toggle_action = |t: Option<&Transition>| -> String {
        t.map(|t| if t.do_.as_deref() == Some("click") { t.arg.clone().unwrap_or_default() } else { "toggle".into() }).unwrap_or_default()
    };
    // The rows that turn a switch a caption names: clicks on that caption (`layout.switches`
    // says which caption stands beside which switch of the template), one row to turn it and
    // one to turn it back, each behind its guard. A row whose guard holds now is open. A row
    // that would set its variable to false is open only while the switch is on, and one that
    // would set it to true only while it is off: so the open rows say where the switch stands,
    // and a tap sends the caption. A switch the screen marks optional is drawn only while a
    // row is open for it: the legacy draws the switch of SLIP-132 alone where the path has a
    // form (src/apps/xpubs/screens.py:38-44)
    let clicks_on = |caption: &str| -> Vec<&Transition> {
        spec.transitions.iter()
            .filter(|t| t.from == snap.state && t.do_.as_deref() == Some("click") && t.arg.as_deref() == Some(caption))
            .collect()
    };
    let open = |t: &Transition| t.when.as_ref().map(|w| eval(w, &model.vars, &BTreeMap::new())).unwrap_or(true);
    let turns_off = |t: &Transition| t.set.iter().any(|op| op["op"] == "set" && op["value"] == J::from(false));
    let controls: Vec<(&Transition, String)> = spec.transitions.iter()
        .filter(|t| t.from == snap.state && t.do_ == Some("toggle".into()))
        .map(|t| (t, template(t.arg.as_deref().unwrap_or(""), &model.vars, spec)))
        .collect();
    let switch_on = s(colors, "success");
    let knob = s(colors, "text");
    for (wi, w) in widgets.iter().enumerate().filter(|(_, w)| w["repeat"].as_str() == Some("controls")) {
        trace_entry(trace, wi, kind_of(w), role_of(w), true, !controls.is_empty());
        let [x, y, ww, h] = box_of(w);
        let pitch = w["pitch"].as_i64().unwrap_or(0);
        for (i, (row, text)) in controls.iter().enumerate() {
            let y = y + i as i64 * pitch;
            match s(w, "type").as_str() {
                "label" => push_label(&mut out, x, y, ww, h, text, w["style"].as_str().unwrap_or("body"), false),
                "sw" => out.switches.push(SwVm { x, y, w: ww, h: h.max(30), on: switch_is_on(Some(row)), action: toggle_action(Some(row)),
                                                  track: button_color.clone(), track_on: switch_on.clone(), knob: knob.clone() }),
                _ => {}
            }
        }
    }
    // table: the mnemonic word table (index | word pairs over 12 rows), its words from `Model::words_shown`
    let table_cols: Vec<i64> = layout["table_col_widths"].as_array().map(|a| a.iter().map(|v| v.as_i64().unwrap_or(0)).collect())
        .unwrap_or_else(|| vec![40, 180, 40, 180]);
    let table_rows = jint(layout, "table_rows", 12).max(1);
    let index_opacity = jint(colors, "table_index_opacity", 100);
    let words: Vec<&str> = words_shown.iter().map(String::as_str).collect();
    let push_cell = |out: &mut ScreenWidgets, x: i64, y: i64, w: i64, h: i64, text: &str, opacity: i64| {
        let (size, color, center) = style_of("body");
        out.labels.push(Lbl { x, y, w, h, text: plain(text), size, color, center, wrap: false, char_wrap: false, opacity });
    };
    // a template without the network colour bar (PinScreen.network = None) draws it in the background colour
    if layout["no_topbar"].as_array().map(|a| a.iter().any(|t| t.as_str() == Some(tpl.as_str()))).unwrap_or(false) {
        out.topbar = out.background.clone();
    }
    // the device of the model: it derives nothing, so the test vectors of the spec stand in under
    // their names for what the key would give (the fingerprint, the one xpub it holds); `origin` is
    // the descriptor origin of the derivation the user chose: fingerprint/path without its leading m/
    let mut device = model.vars.clone();
    for (k, v) in &spec.test_mnemonic {
        if let Some(text) = v.as_str() {
            device.entry(k.clone()).or_insert_with(|| Var::Str(text.to_string()));
        }
    }
    let derivation = template(&model.str_var("derivation"), &model.vars, spec);
    if !derivation.is_empty() {
        let fingerprint = device.get("fingerprint").map(|v| v.as_str()).unwrap_or_default();
        device.insert("origin".into(), Var::Str(format!("{}/{}", fingerprint, derivation.trim_start_matches("m/"))));
    }
    let qr_row = &layout["qrs"][tpl.as_str()];
    // the switch rows at their rank, and the label row right before one that names its caption
    // (layout.switches carries the fields of the row the compiled spec drops)
    let plain_row = |w: &J| w["type"].as_str() == Some("label") && !matches!(s(w, "role").as_str(), "title" | "note" | "message");
    let switch_meta = |w: &J| layout["switches"].get(tpl.as_str()).and_then(|t| t.get(s(w, "role").as_str())).cloned();
    let switch_ranks: Vec<usize> = widgets.iter().enumerate()
        .filter(|(_, w)| w["repeat"].as_str() != Some("controls") && w["type"] == "sw").map(|(i, _)| i).collect();
    let caption_rows: Vec<usize> = switch_ranks.iter().copied()
        .filter(|&i| i > 0 && plain_row(&widgets[i - 1]) && s(&switch_meta(&widgets[i]).unwrap_or(J::Null), "label") != "")
        .map(|i| i - 1).collect();
    // the buttons a message box adds: (x, y, width, button height, buttons placed so far)
    let mut mbox_row: Option<[i64; 5]> = None;
    // for every box of a button, whether the screen marks it optional (see how the buttons
    // of the state take the boxes, after the loop)
    let mut optional_box: Vec<bool> = Vec::new();
    // The rows a text takes at a font size of the theme, in a width: its lines one under
    // the other (a label of the legacy breaks its line at a newline), a long one broken as
    // a page breaks its lines.
    let rows_of = |text: &str, size: i64, width: i64| {
        page_rows(
            &text.split('\n').map(String::from).collect::<Vec<_>>(),
            (width / char_px(size)).max(1) as usize,
        ).len() as i64
    };
    // A title says more lines than its box holds, and grows, as the label of the legacy
    // does (lv.label keeps its width in LONG.BREAK and grows with its text,
    // common.py:131-134). The legacy lays a screen out from its title: what the template
    // puts between the box of the title and the top of a page follows that top, and the
    // page is shorter by the growth, so that it still ends where the template puts it
    // (TransactionScreen: `self.page.set_pos(0, lbl.get_y()+20)`, `set_size(480,
    // 800-130-lbl.get_y())`, transaction.py:32-33; Prompt: `self.page.align(self.title,
    // OUT_BOTTOM_MID)`, prompt.py:17). What stands elsewhere (the buttons, a warning
    // over them) stays. Nothing of this where the template has no page: there the title
    // keeps its box. (The bottom of the title's box, its rows, its growth, the page's top.)
    let page_top = widgets.iter()
        .filter(|w| s(w, "type") == "page")
        .map(|w| box_of(w)[1])
        .min();
    let title_rows = widgets.iter()
        .find(|w| s(w, "type") == "label" && s(w, "role") == "title" && !snap.title.is_empty())
        .filter(|_| page_top.is_some())
        .map(|w| {
            let style = &s(w, "style");
            let (size, _, _) = style_of(style);
            let font = &theme["fonts"][theme["styles"][style]["font"].as_str().unwrap_or("roboto_22")];
            let [_, ty, tw, th] = box_of(w);
            let box_h = th.max(31);
            let rows = rows_of(&plain_lines(&snap.title), size, tw);
            (ty + box_h, rows, (rows * jint(font, "line_height", size) - box_h).max(0), page_top)
        });
    let lowered = |y: i64| match title_rows {
        Some((bottom, _, grown, Some(top))) if grown > 0 && y >= bottom && y <= top => y + grown,
        _ => y,
    };
    // The screens of a code with a note: the code and its message follow the note by its
    // height and the 5 px under it. QRAlert aligns the code to the top of its page
    // (qralert.py:22) and the message under the code (:23), and the page of the legacy
    // starts under the note: the code stands at 71 without a note and at 94 with one
    // (measured on the simulator, #198)
    // The frame of the code of a signed transaction on `alert.tx_signed`
    // (`Model::signed_psbt_frame`): the code of the row is its text, and the note of the
    // screen is its note, for the clock of the model as it stands. No frame (nothing was
    // handed to the alert, or the snapshot is of another screen): the note is the state's.
    let frame = model
        .signed_psbt_frame()
        .filter(|_| snap.state == "alert.tx_signed");
    let note = frame
        .as_ref()
        .map(|f| f.note.as_str())
        .filter(|note| !note.is_empty())
        .unwrap_or(snap.note.as_str());
    let under_note = if matches!(tpl.as_str(), "qr_alert" | "qr_with_sd") && !note.is_empty() {
        jint(&theme["fonts"][theme["styles"]["hint"]["font"].as_str().unwrap_or("roboto_mono_16")], "line_height", 18) + 5
    } else {
        0
    };
    for (wi, w) in widgets.iter().enumerate().filter(|(_, w)| w["repeat"].as_str() != Some("controls")) {
        // the label before a switch is the caption the arm of the switch draws
        if caption_rows.contains(&wi) {
            trace_entry(trace, wi, kind_of(w), role_of(w), true, true);
            continue;
        }
        let [x, raw_y, ww, h] = box_of(w);
        let follows_note = under_note * i64::from(matches!(s(w, "role").as_str(), "qr" | "message"));
        let y = if s(w, "type") == "btn" { raw_y } else { lowered(raw_y) + follows_note };
        // a page under a title that grew is shorter by the growth
        let h = if s(w, "type") == "page" { h - (y - raw_y) } else { h };
        match (s(w, "type").as_str(), s(w, "role").as_str()) {
            ("label", "title") => {
                trace_entry(trace, wi, "label", "title", true, !snap.title.is_empty());
                if !snap.title.is_empty() {
                // the title says its lines one under the other, as the label of the legacy
                // does; over a page a long line is broken as a page is, and the box of the
                // title holds what it says
                let style = &s(w, "style");
                let (size, color, center) = style_of(style);
                let text = plain_lines(&snap.title);
                let (rows, wrap) = title_rows.map_or((1, false), |(_, rows, _, _)| (rows, rows > 1));
                let font = &theme["fonts"][theme["styles"][style]["font"].as_str().unwrap_or("roboto_22")];
                // a line without a space to break at is broken anywhere
                let char_wrap = wrap && !text.chars().any(char::is_whitespace);
                let height = (rows * jint(font, "line_height", size)).max(h.max(31));
                    out.labels.push(Lbl { x, y, w: ww, h: height, text, size, color, center, wrap, char_wrap, opacity: 100 });
                }
            }
            ("label", "note") => {
                trace_entry(trace, wi, "label", "note", true, !note.is_empty());
                if !note.is_empty() {
                    push_label(&mut out, x, y, ww, h.max(18), note, &s(w, "style"), false);
                }
            }
            ("label", "message") => {
                // the message of the state, else the text the qr row of the template gives its label
                let text = if !snap.message.is_empty() { snap.message.clone() } else { template(qr_row["message"].as_str().unwrap_or(""), &device, spec) };
                trace_entry(trace, wi, "label", "message", true, !text.is_empty() && !text.contains("{{"));
                if !text.is_empty() && !text.contains("{{") { push_label(&mut out, x, y, ww, h, &text, &s(w, "style"), true) }
            }
            ("sw", _) => {
                trace_entry(trace, wi, "sw", role_of(w), true, false);
                // a switch: its state and its tap come from the toggle row of the state at its rank
                // (the first switch takes the first row); with no row it is as its spec row says
                // (`on`, layout.switches) and takes no tap, unless rows turn it by its caption
                // (see `clicks_on`). The label row before it is its caption, running from its
                // box up to the switch
                let rank = switch_ranks.iter().position(|&i| i == wi);
                let row = rank.and_then(|i| toggles.get(i)).copied();
                let meta = switch_meta(w).unwrap_or(J::Null);
                let caption = s(&meta, "label");
                let rows = clicks_on(&caption);
                let by_caption = !caption.is_empty() && !rows.is_empty();
                let mut on = row.is_some() && switch_is_on(row) || meta["on"].as_bool().unwrap_or(false);
                let mut action = toggle_action(row);
                if by_caption {
                    let open_now: Vec<&Transition> = rows.iter().copied().filter(|t| open(t)).collect();
                    if open_now.is_empty() {
                        // no row is open: the switch is not on the screen when the template has it optional
                        if w["optional"].as_bool() == Some(true) {
                            continue;
                        }
                    } else {
                        on = open_now.iter().any(|t| turns_off(t));
                    }
                    action = caption.clone();
                }
                if wi > 0 && caption_rows.contains(&(wi - 1)) {
                    let [cx, cy, cw, ch] = box_of(&widgets[wi - 1]);
                    let (size, color, _) = style_of("body");
                    let text = plain(&caption);
                    out.labels.push(Lbl { x: cx, y: lowered(cy), w: cw.max(x - cx), h: ch, text, size, color, center: false, wrap: false, char_wrap: false, opacity: 100 });
                }
                out.switches.push(SwVm { x, y, w: ww, h: h.max(30), on, action, track: button_color.clone(), track_on: switch_on.clone(), knob: knob.clone() });
            }
            ("table", _) if table_cols.len() >= 2 => {
                trace_entry(trace, wi, "table", role_of(w), true, false);
                if w["optional"].as_bool() == Some(true) && !OPTIONAL_TABLE_ON.contains(&snap.state.as_str()) {
                    continue;
                }
                let (iw, wd) = (table_cols[0], table_cols[1]);
                let row_h = if h > 0 { h / table_rows } else { 26 };
                for (i, word) in words.iter().enumerate() {
                    let pair = i / table_rows as usize;
                    if pair * 2 + 1 >= table_cols.len() { break; }
                    let cx = x + pair as i64 * (iw + wd);
                    let cy = y + (i % table_rows as usize) as i64 * row_h;
                    push_cell(&mut out, cx, cy, iw, row_h, &(i + 1).to_string(), index_opacity);
                    push_cell(&mut out, cx + iw, cy, wd, row_h, word, 100);
                }
            }
            ("btn", _) => {
                trace_entry(trace, wi, "btn", role_of(w), true, false);
                // the box of this button, met in the template's order, which is the firmware's
                // order of creation; the buttons of the state take the boxes after the loop, in
                // the order the boxes stand on the screen
                // a state with `with_cancel` shows the optional button beside this one as a pair
                // (theme button_pair_x / button_pair_width) and this one takes the right half:
                // "when with_cancel, Next shrinks to the right half" (PinScreen)
                let mut bx = [x, y, ww, h.max(70)];
                // the buttons a message box adds take a row under its text, side by side (lv.mbox.add_btns)
                if let Some(row) = &mut mbox_row {
                    bx = [row[0] + row[4] * (row[2] / 2), row[1], row[2] / 2, row[3]];
                    row[4] += 1;
                } else if st.with_cancel && widgets[wi + 1..].iter().any(|n| n["type"] == "btn" && n["optional"].as_bool() == Some(true)) {
                    let xs: Vec<i64> = layout["button_pair_x"].as_array().map(|a| a.iter().filter_map(|v| v.as_i64()).collect()).unwrap_or_default();
                    bx = [xs.get(1).copied().unwrap_or(x), y, jint(layout, "button_pair_width", ww), h.max(70)];
                }
                // a box with a text of its own is filled already
                let own = w["text"].as_str().map(plain).filter(|t| !t.is_empty()).unwrap_or_default();
                out.buttons.push(BtnVm { x: bx[0], y: bx[1], w: bx[2], h: bx[3], text: own, color: button_color.clone(), text_color: text_button.clone(), enabled: true });
                optional_box.push(w["optional"].as_bool() == Some(true));
            }
            ("ta", _) => {
                trace_entry(trace, wi, "ta", role_of(w), true, false);
                // single line text area: the text typed so far, in the buffer the spec names for this
                // template (the account number, the PIN); a masked area draws one mask character per
                // character typed, with the letter space the spec gives it
                let ta = &layout["text_areas"][tpl.as_str()];
                let (_, color, _) = style_of("body");
                // the buffer the theme names for this template; where it names none, the variable the
                // `text` row of the state fills, which is what is typed on an input screen (#68); and
                // the one variable of the numeric screens where the state has no such row
                let buffer = ta["buffer"].as_str().map(str::to_string)
                    .or_else(|| model.text_row_buffer(&snap.state))
                    .unwrap_or_else(|| "account_input".to_string());
                let typed = model.str_var(&buffer);
                let text = match ta["mask"].as_str() {
                    Some(mask) => typed.chars().map(|_| mask).collect::<String>(),
                    None => typed,
                };
                let masked = ta["mask"].is_string();
                out.areas.push(TaVm { x, y, w: ww, h, text, size: font_filling(h), color, spacing: jint(ta, "letter_spacing", 0), masked });
            }
            ("btnm", _) => {
                trace_entry(trace, wi, "btnm", role_of(w), true, false);
                // button map: the keys and the column count of this template's keypad (theme layout),
                // the map box split evenly like lv.btnm does: `cols` keys of one width per row
                if let Some(kb) = layout["keypads"].get(tpl.as_str()) {
                    // a shuffled keypad is drawn in the order the model rolled for this showing
                    let spec_keys: Vec<String> = kb["keys"].as_array().map(|a| a.iter().filter_map(|k| k.as_str().map(str::to_string)).collect()).unwrap_or_default();
                    let rolled: Vec<String> = if kb["shuffle"].as_bool() == Some(true) && model.pad.len() == spec_keys.len() { model.pad.clone() } else { spec_keys };
                    let keys: Vec<&str> = rolled.iter().map(String::as_str).collect();
                    let cols = jint(kb, "cols", 1).max(1);
                    let rows = ((keys.len() as i64) + cols - 1) / cols;
                    let (kw, kh) = (ww / cols, h / rows);
                    let (size, _, _) = style_of("body");
                    let color = s(colors, "button_map_background");
                    let glyphs = &layout["symbol_glyphs"];
                    for (i, key) in keys.iter().enumerate() {
                        // a symbol key (no font outside LVGL) draws the standard glyph of the same meaning
                        let text = glyphs.get(key).and_then(|g| g.as_str()).map(str::to_string).unwrap_or_else(|| plain(key));
                        out.keys.push(KeyVm { x: x + (i as i64 % cols) * kw, y: y + (i as i64 / cols) * kh, w: kw, h: kh,
                                              key: (*key).to_string(), text, size, color: color.clone(), text_color: text_button.clone() });
                    }
                }
            }
            ("qrcode", _) => {
                trace_entry(trace, wi, "qrcode", role_of(w), true, false);
                // qr code: the payload of the row (layout.qrs of the template; model variables filled in,
                // nothing stripped: the legacy passes "bitcoin:"+address verbatim) as modules, in the card
                // of the box; the code fills the shorter side with whole modules, centred, the quiet zone
                // in the card colour. A row whose payload is bytes the template names in `hex`
                // (layout.qrs) takes them from there, as lowercase hex; a variable nothing holds
                // leaves no code (the placeholder is not encoded). On `alert.tx_signed` with a
                // transaction handed to it the payload is the frame of its code, text
                let text = frame.as_ref().map(|f| f.text.clone()).unwrap_or_else(|| {
                    template(qr_row["text"].as_str().unwrap_or(""), &device, spec)
                });
                let hex = if frame.is_some() {
                    String::new()
                } else {
                    template(qr_row["hex"].as_str().unwrap_or(""), &device, spec)
                };
                let payload: Vec<u8> = if !hex.is_empty() && !hex.contains("{{") {
                    match hex_codec::unhex_lower_only(&hex) {
                        Some(bytes) => bytes,
                        None => return out,
                    }
                } else if text.contains("{{") {
                    return out;
                } else {
                    text.clone().into_bytes()
                };
                let modules = qr::encode(&payload);
                if !modules.is_empty() {
                    let n = modules.len();
                    let quiet = jint(layout, "qr_quiet_zone", 4);
                    let total = n as i64 + 2 * quiet;
                    let zoom = (ww.min(h) / total).max(1);
                    let ms = zoom * total;
                    out.qrs.push(QrVm {
                        x, y, w: ww, h,
                        text: if payload == text.as_bytes() { text } else { hex },
                        payload, n, modules: modules.into_iter().flatten().collect(),
                        card: s(colors, "qr_card"), module: s(colors, "qr_module"), radius: jint(layout, "qr_radius", 10),
                        zoom, quiet, mx: x + (ww - ms) / 2, my: y + (h - ms) / 2, ms,
                        spacing: model.int_var("qr_spacing").max(0),
                    });
                }
            }
            ("arc", _) => {
                trace_entry(trace, wi, "arc", role_of(w), true, false);
                // spinner (lv.arc): the ring in the box and a 30 degree segment of it, the first
                // frame of the legacy animation (progress.py:19-21: angles 0 to 30)
                let d = ww.max(h).max(1);
                out.arcs.push(ArcVm { x: x + (ww - d) / 2, y: y + (h - d) / 2, w: d, h: d, width: jint(layout, "arc_width", 20),
                                      color: knob.clone(), track: button_color.clone() });
            }
            ("mbox", _) => {
                trace_entry(trace, wi, "mbox", role_of(w), true, false);
                // message box: the text the theme carries for this template (layout.mboxes: the compiled
                // spec keeps only the box), in a panel of the box's width; a box without a height is
                // centred on the screen like the legacy (mnemonic.py:387). The overlay darkens the
                // screen by half (mnemonic.py:359); the buttons after it take a row under the text
                let meta = &layout["mboxes"][tpl.as_str()];
                let text = if !snap.message.is_empty() { snap.message.clone() } else { s(meta, "text") };
                let (size, color, _) = style_of("body");
                let line_h = jint(&theme["fonts"][theme["styles"]["body"]["font"].as_str().unwrap_or("roboto_22")], "line_height", 24);
                let inner = (ww - 2 * pad).max(1);
                let text = text.trim_matches('\n').to_string();
                // a line of the text at this font: about 11 px of width per 20 of size, like the
                // roboto label it stands for; an empty line is a blank line
                let lines: i64 = text.split('\n').map(|l| if l.is_empty() { 1 } else { ((l.chars().count() as i64 * size * 11 / 20) + inner - 1) / inner }).sum::<i64>();
                let button_h = jint(layout, "button_height", 70);
                let panel_h = lines * line_h + 2 * pad + button_h + pad;
                let top = if h > 0 { y } else { jint(&theme["display"], "height", 800) / 2 - panel_h / 2 };
                mbox_row = Some([x, top + lines * line_h + 2 * pad, ww, button_h, 0]);
                out.mboxes.push(MboxVm { x, y: top, w: ww, h: panel_h, text, size, color, panel: button_color.clone(),
                                         radius: jint(layout, "mbox_radius", 10), overlay: 50 });
            }
            ("label", _) => {
                let text = model.label_text(spec, w);
                trace_entry(trace, wi, "label", role_of(w), true, text.is_some());
                if let Some(text) = text {
                    push_label(&mut out, x, y, ww, h, &text, &s(w, "style"), false);
                }
            }
            ("page", role) => {
                trace_entry(trace, wi, "page", role, true, false);
                // a page shows the lines the wallet read for the request, the variable of its
                // role (`page lines`, `page2 lines`): every line of it as rows from the top
                // of the box, as many rows as the box holds on the screen, and the rows beyond
                // them reached by scrolling (`page scroll`, `page2 scroll`: the first row on
                // the screen). The details switch (`details`) says which of the two is up
                if !LINES_ON.contains(&snap.state.as_str()) { continue; }
                let details = model.vars.get("details") == Some(&Var::Bool(true));
                if details != (role == "page2") { continue; }
                let name = if s(w, "style").is_empty() { "body" } else { &s(w, "style") };
                let (size, color, _) = style_of(name);
                let font = &theme["fonts"][theme["styles"][name]["font"].as_str().unwrap_or("roboto_22")];
                let line_h = jint(font, "line_height", 24);
                let scroll = match model.vars.get(&format!("{role} scroll")) { Some(Var::Int(rows)) => *rows, _ => 0 };
                if let Some(Var::List(lines)) = model.vars.get(&format!("{role} lines")) {
                    // the page begins under the switch of the details, whose box is taller
                    // than the row it stands in, so that no row runs under it
                    let (raw, y) = (y, out.switches.iter().fold(y, |top, s| top.max(s.y + s.h)));
                    let h = h - (y - raw);
                    // the lines stand in from the edges of the page as the labels of the
                    // legacy do (add_label: x = PADDING, width 480 - 2 * PADDING)
                    let (left, width) = (x + pad, ww - 2 * pad);
                    let rows = page_rows(lines, (width / char_px(size)).max(1) as usize);
                    let shown = (h / line_h).max(0) as usize;
                    out.pages.push(PageVm { x: left, y, w: width, h, first: page_window(rows.len(), shown, scroll), shown, rows, size, line_h, color, warned: s(colors, "warning"), thumb: s(colors, "text_secondary") });
                }
            }
            _ => trace_entry(trace, wi, kind_of(w), role_of(w), false, false),
        }
    }
    // a row lists its buttons as they stand on the screen, top to bottom then left to right;
    // the boxes were met in the template's order, which is the firmware's order of creation
    // (pin.change.old lists Cancel first where the firmware creates next_button first). The
    // buttons of the state take the boxes in the order the boxes stand; a box left without a
    // text is not drawn. A box the screen marks optional is for a button the state lists
    // besides the others, so it is left out while the state has a button for every box that
    // is not optional: "Close" on a QRAlert without "Toggle transcribe" stands at the bottom,
    // where the legacy puts it (qralert.py:24-26 adds the transcribe button over it).
    let fewer = snap.buttons.len() < out.buttons.len();
    let places: Vec<Place> = out.buttons.iter().enumerate().zip(&optional_box)
        .filter(|(_, optional)| !(fewer && **optional))
        .map(|((i, b), _)| (b.y, b.x, i)).collect();
    for (k, button) in snap.buttons.iter().enumerate() {
        if let Some(slot) = kth_place(&places, k) {
            let text = plain(&button.text);
            if !text.is_empty() && out.buttons[slot].text.is_empty() {
                out.buttons[slot].text = text;
            }
        }
    }
    out.buttons.retain(|b| !b.text.is_empty());
    // state buttons without a template box: stacked from the bottom
    let placed = out.buttons.len();
    for (i, b) in snap.buttons.iter().skip(placed).enumerate() {
        let text = plain(&b.text);
        if !text.is_empty() {
            out.buttons.push(BtnVm { x: pad, y: 700 - (i as i64) * 85, w: width, h: 70, text, color: button_color.clone(), text_color: text_button.clone(), enabled: true });
        }
    }
    out
}

#[cfg(test)]
mod tests;
