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
mod page;
mod qrhost;
mod saves;
mod sdhost;
mod smartcard;
mod storage;

pub use crypto::{Bip85, Crypto, Fallback, FallbackKind, Review, Saved, SeedQr, ShownAddress, ShownMessage, ShownXpub, Sighash, VectorCrypto, ANOTHER_TRANSACTION, UNCONFIRMED, WARNED, python_bytes, python_quoted, read_verify_address};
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

// -------------------------------------------------------------------- random bytes
/// Random bytes for the order of a shuffled keypad (the PIN pad, `src/gui/screens/input.py:
/// 227-236`).
///
/// A model has one or none (`Model::with_random_bytes`). Where one is given, every showing of a
/// shuffled keypad asks it for bytes and ignores the clock; where none is given, or where
/// [`RandomBytes::fill`] returns `false` (or rejects too many out-of-range tail bytes), the order
/// falls back to the clock ([`Clock`]) so the pad still changes without adding a refusal or a new
/// screen.
///
/// The model asks for a `Send` source: the simulator shares one model between its threads.
pub trait RandomBytes: Send {
    /// Fills `bytes` with random bytes and returns `true`, or returns `false` when no bytes could
    /// be read.
    fn fill(&mut self, bytes: &mut [u8]) -> bool;
}

// -------------------------------------------------------------------- model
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
    /// the transaction that was signed, as the code of `alert.tx_signed` shows it
    /// ([`Model::set_signed_psbt`])
    signed_psbt: Option<Zeroizing<Vec<u8>>>,
    /// the form of that code: the entry taken on `menu.sd_qr_format`, Text until then
    sd_qr_format: QrFormat,
    /// the encoder of the code, made as `alert.tx_signed` is entered
    psbt_qr: Option<PsbtQr>,
    /// the clock of the model at that moment: the frames of the code are counted from it
    qr_opened_ns: u64,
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
    /// smartcard and its optional keypad random source.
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
            signed_psbt: None,
            sd_qr_format: QrFormat::Text,
            psbt_qr: None,
            qr_opened_ns: 0,
        };
        m.enter(start, 1, "", None);
        m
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
        if self.state != "alert.tx_signed" {
            return None;
        }
        let qr = self.psbt_qr.as_ref()?;
        let elapsed_ms = self.now_ns().saturating_sub(self.qr_opened_ns) / 1_000_000;
        let tick = usize::try_from(elapsed_ms / DEFAULT_RATE_MS).unwrap_or(usize::MAX);
        Some(Self::frame_at(qr, tick))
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
            .and_then(|psbt| PsbtQr::new(self.sd_qr_format, psbt, QR_FRAME_SIZE).ok());
        self.qr_opened_ns = self.now_ns();
    }

    /// The transaction held for the code is nobody's any more, and the form is the one
    /// the next code starts from.
    fn release_signed_psbt(&mut self) {
        self.signed_psbt = None;
        self.psbt_qr = None;
        self.sd_qr_format = QrFormat::Text;
    }

    /// The frame of a code at a tick. Whole where one code holds all, as the legacy shows
    /// what its encoder gives back (`get_full`) and no part follows: in Text and Legacy
    /// BCUR that is the text of it under `MAX_SIZE`, in Crypto-psbt never (`get_full` is
    /// empty there, though a single fragment is the same code at every tick). Otherwise
    /// the part of the tick: the parts of a text or of a BC-UR code follow each other and
    /// start over (`idx %= frame_num`), the fountain of Crypto-psbt counts on past the
    /// length of its sequence and is never whole (`is_infinite`).
    fn frame_at(qr: &PsbtQr, tick: usize) -> QrFrame {
        if let Some(text) = qr.full(Some(QR_MAX_SINGLE_LEN)) {
            return QrFrame {
                text,
                note: String::new(),
                part: 1,
                total: 1,
            };
        }
        let total = qr.seq_len();
        if total <= 1 {
            return QrFrame {
                text: qr.part_at(0),
                note: String::new(),
                part: 1,
                total: 1,
            };
        }
        let fountain = qr.format() == QrFormat::CryptoPsbt;
        let part = if fountain { tick.saturating_add(1) } else { tick % total + 1 };
        let note = if fountain {
            String::new()
        } else {
            format!("Part {part} of {total}.")
        };
        QrFrame {
            text: qr.part_at(tick),
            note,
            part,
            total,
        }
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

    pub fn menu_items(&self, menu: &Menu) -> Vec<MenuItem> {
        let flags = BTreeMap::new();
        menu.items.iter().filter(|it| it.when.as_ref().map(|w| eval(w, &self.vars, &flags)).unwrap_or(true)).cloned().collect()
    }

    /// The buttons of a state: menu entries (with the back button) or the explicit list.
    pub fn buttons_of(&self, st: &State) -> Vec<Button> {
        if let Some(mid) = &st.menu {
            let menu = &self.spec.menus[mid];
            let mut out = vec![];
            for (nth, it) in self.menu_items(menu).into_iter().enumerate() {
                if let Some(rep) = &it.repeat {
                    if rep == "key files" {
                        // the files the keystore saved on the flash, as `load_files` lists them
                        for name in self.key_files() {
                            out.push(Button {
                                text: name.clone(),
                                value: Some(J::from(Self::key_file(&name))),
                            });
                        }
                        continue;
                    }
                    if let Some((extension, _)) = self.files_section(menu, nth) {
                        // the files of the card the legacy lets the user choose from, as
                        // its list shows them, one section per extension (`select_file`,
                        // src/hosts/sd.py:85-99; `sdhost`)
                        out.extend(self.card_buttons(extension));
                        continue;
                    }
                    let watchonly = rep == "watchonly";
                    for w in match self.vars.get("wallets") {
                        Some(Var::List(l)) => l.clone(),
                        _ => vec![],
                    } {
                        // the model stores plain names: every wallet is "ours" unless flagged
                        if watchonly == w.ends_with(" (watch-only)") {
                            out.push(Button { text: w.clone(), value: Some(J::from(format!("wallet:{}", w.trim_end_matches(" (watch-only)")))) });
                        }
                    }
                    continue;
                }
                if it.section.is_some() {
                    continue;
                }
                out.push(Button { text: template(it.label.as_deref().unwrap_or(""), &self.vars, &self.spec), value: it.value.clone() });
            }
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

    /// The texts a screen shows beside its title, its note and its message: the sections
    /// of a menu, and what the other label rows of its template show. Such a row shows the
    /// variable it is named by, as [`widgets_of`] draws it: the line of the policy of a
    /// wallet, the warning of an address beyond the gap limit, the read-out of a progress.
    /// On the legacy each of them is a label of its own (`add_label`), and its simulator
    /// lists them among the labels of the screen. A row whose variable is empty, or is not
    /// a text, shows nothing and says nothing here.
    fn labels_of(&self, st: &State) -> Vec<String> {
        let mut out = vec![];
        if let Some(mid) = &st.menu {
            let menu = &self.spec.menus[mid];
            for (nth, it) in self.menu_items(menu).into_iter().enumerate() {
                if let Some(s) = it.section {
                    // a section of the files of the card that has none is the line that says so,
                    // and no title (`select_file`, src/hosts/sd.py:91-92; `sdhost`)
                    if !self.card_section_without_files_after(menu, nth) {
                        out.push(template(&s, &self.vars, &self.spec).to_ascii_uppercase());
                    }
                } else if it.repeat.as_deref() == Some("key files") && self.key_files().is_empty() {
                    // no file saved: the line of the legacy that says so (`load_files`,
                    // src/keystore/flash.py:281)
                    if let Some(line) = &it.empty_section {
                        out.push(template(line, &self.vars, &self.spec).to_ascii_uppercase());
                    }
                } else if let Some(line) = self.card_section_empty_line(menu, nth, it.empty_section.as_deref()) {
                    // no file of one kind on the card: the line of the legacy that says so
                    // (`select_file`, src/hosts/sd.py:91-92; `sdhost`)
                    out.push(line.to_ascii_uppercase());
                }
            }
            return out;
        }
        let rows = st.screen.as_deref().and_then(|t| self.spec.templates.get(t)).and_then(|t| t["widgets"].as_array());
        for row in rows.into_iter().flatten() {
            if row["type"].as_str() != Some("label") || matches!(row["role"].as_str(), Some("title" | "note" | "message")) {
                continue;
            }
            match row["role"].as_str().and_then(|role| self.vars.get(role)) {
                Some(Var::Str(text)) if !text.is_empty() => out.push(text.clone()),
                _ => {}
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
            let text = error.unwrap_or("Unknown error");
            let title = text.split_once(": ").map(|(t, _)| t).unwrap_or(text);
            // the message is what follows the name of the class, when one is named
            let text = text.split_once(": ").map(|(_, message)| message).unwrap_or(text).to_string();
            // the alert of the legacy shows the message after the name of its class
            // (`gui.alert(e.NAME, "%s" % e)`, src/specter.py:141), and its button is OK
            // (src/gui/async_gui.py:144)
            let st = State { screen: Some("alert".into()), title: Some(title.into()), note: None, message: Some(text.into()),
                             modal: false, menu: None, buttons: vec!["OK".into()], with_cancel: false };
            self.spec.states.insert("dyn.error".into(), st);
            target = "dyn.error".into();
        }
        self.state = target;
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
    fn find_transition(&mut self, action: &Action, pin_overlay: Option<&str>) -> Option<(Transition, BTreeMap<String, Val>, Option<J>)> {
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
                    Some("correct") => if *p != self.str_var("pin") { continue; },
                    Some("wrong") => if *p == self.str_var("pin") || self.str_var("pin").is_empty() { continue; },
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

    /// The flags of the card a guard reads, answered by the card: `sd_absent` is true when
    /// no card is there; `file_exists` asks for the name the legacy would write from the
    /// row (`Model::file_at`), the name the write takes if the row fires. A card that
    /// cannot say has no file: the write that follows answers the error.
    fn card_flags(&mut self, when: &J, row: &Transition, flags: &mut BTreeMap<String, Val>) {
        if saves::reads(when, "sd_absent") {
            let absent = Val::Bool(!self.storage.present());
            flags.insert("sd_absent".into(), absent);
        }
        if saves::reads(when, "file_exists") {
            // the card answers for a row that saves; another row that reads the name (the
            // keystore of the flash asks whether its file is there) keeps the variable, as
            // the Python model reads it
            if let Some(save) = Save::of(row, &self.str_var("xpubs.export")) {
                let there = self
                    .file_at(save, 0, &row.from)
                    .ok()
                    .flatten()
                    .and_then(|name| self.storage.exists(&name).ok())
                    .unwrap_or(false);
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
        // The alert of an error: its OK returns the device to the menu it has with its key,
        // as the alert of the legacy returns the coroutine to the loop of the main menu
        // (`handle_exception` answers `next_fn`: `mainmenu`, src/specter.py:143-154), the
        // menu of a device without a key otherwise. A request of the host, if one was open,
        // is over.
        if self.state == "dyn.error" {
            if let Action::Click(label) = action {
                if label.trim() == "OK" {
                    self.leave_request();
                    self.stack.clear();
                    let loaded = matches!(self.vars.get("mnemonic_loaded"), Some(Var::Bool(true)));
                    return Ok(self.enter(if loaded { "menu.main" } else { "menu.init" }, 1, "", None));
                }
            }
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
                let line = if failed == StorageError::Absent { sdhost::not_inserted() } else { sdhost::unexpected(&failed) };
                return Ok(self.card_alert(&line));
            }
        }
        let from_card = self.sd_file.is_some();
        let from_camera = self.qr_code.is_some();
        let overlay = if let Action::Pin(p) = action { Some(p.as_str()) } else { None };
        let prev_state = self.state.clone();
        let was_request = self.in_host_request;
        // what the smartcard says to a guard is said to this action alone
        self.card_refused = None;
        let (t, mut flags, value) = self.find_transition(action, overlay)
            .ok_or_else(|| format!("no transition for {:?} in state {:?}", action.kind(), self.state))?;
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
        flags.insert("$value".into(), value.map(|v| Val::from_json(&v)).unwrap_or(Val::Null));
        if let Action::Pin(p) = action {
            flags.insert("$pin".into(), Val::Str(p.clone()));
        }
        if let Action::Text(v) | Action::Mnemonic(v) = action {
            flags.insert("$text".into(), Val::Str(v.clone()));
        }
        if let Action::Click(l) = action {
            flags.insert("$label".into(), Val::Str(l.clone()));
        }
        self.wallet_before(&t)?;
        // the smartcard: what the row asks of the card is asked before anything of the row is
        // set, and a card that does not answer refuses the whole row (`smartcard`)
        let refused = self.card_refused.take();
        let asked = self.smartcard_step(&t, refused);
        if asked == Asked::Answered {
            self.apply_set(&t.set, &flags);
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
                self.set("pin", Var::Str(p.clone()));
                let max = if let Var::Int(m) = self.vars.get("attempts_max").cloned().unwrap_or(Var::Int(10)) { m } else { 10 };
                self.set("attempts_left", Var::Int(max));
            }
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
                let bytes = if form == SeedQr::Compact { unhex(&text).unwrap_or_default() } else { text.clone().into_bytes() };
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
    fn keep_key_files(&mut self, row: &Transition, chosen: Option<&J>) {
        let mut files = self.key_files();
        match row.to.as_deref() {
            Some("alert.key_stored") => {
                // a key saved to the SD card is a file of the card, not of the flash
                // (src/keystore/sdcard.py:61-91)
                let name = self.str_var("seed name");
                if self.str_var("media") != "sd" && !name.is_empty() && !files.contains(&name) {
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
    fn wallet_before(&mut self, t: &Transition) -> Result<(), String> {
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
            }
        }
        // the user locks the device: the wallet keeps the key and refuses everything for
        // it until the PIN is entered again
        if t.from == "menu.main" && t.arg.as_deref() == Some("Lock device") {
            self.crypto.lock();
            self.host_closed = true;
        }
        // the way to the export asks for the PIN with the key locked, as the keystore of
        // the legacy locks itself before it asks (`show_mnemonic`, src/keystore/ram.py):
        // nothing is answered for the key until the PIN is right, and the right PIN ends
        // the lock as below
        if t.from == "prompt.mnemonic_warning" && t.to.as_deref() == Some("pin.enter") {
            self.crypto.lock();
            self.host_closed = true;
        }
        // the way to another smartcard asks for the PIN of the card that is in place with the
        // keystore locked: `lock`, `unlock`, `lock` again (src/keystore/memorycard.py:415-417),
        // so nothing is answered for the key until the PIN is right
        if t.from == "prompt.card_switch" && t.to.as_deref() == Some("pin.enter") {
            self.crypto.lock();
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
                self.forget_secrets();
                continue;
            }
            // where the key comes from is the screen the row is on
            match t.from.as_str() {
                "storage.select_file" | "alert.key_loaded_storage" => self.crypto.load_kept("storage")?,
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
        }
        // both Confirm rows of the screen: the host's request, and a wallet made on the
        // device from its own key, which carries no descriptor
        if t.from == "wallet.confirm" && t.arg.as_deref() == Some("Confirm") {
            if let Some(name) = t.set.iter().find(|op| op["op"] == "wallet_append").map(|op| self.str_var(op["key"].as_str().unwrap_or_default())) {
                let (_, descriptor) = if self.in_host_request { self.host_wallet() } else { (String::new(), String::new()) };
                self.crypto.add_wallet(&name, &descriptor)?;
            }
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

    /// The phrase a mnemonic table shows on a state: what the user typed on a state that
    /// takes a mnemonic; on the export of the key what the wallet holds for the device,
    /// asked of it each time; on the screen of a new key what the wallet made for it while
    /// the screen is up; on an import, and on the backup request of the legacy, the words
    /// the host sent, as they were sent; on any other table a phrase a row took from the
    /// harness. Where nothing is there to show, the test vector, the key of the model
    /// device, for the wallet of the recorded answers; where the wallet holds the words of
    /// a key, no words at all, never another key's; and none either where it refuses the
    /// export of its words.
    pub fn phrase_for(&self, state: &str) -> String {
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


/// Whether the first 40 bytes of a request say `index=`, as the legacy reads them
/// (`parse_stream` of its wallets app, `stream.read(40)`).
fn names_an_index(request: &str) -> bool {
    let head = request.as_bytes();
    let head = &head[..head.len().min(40)];
    head.windows(6).any(|window| window == b"index=")
}

/// The popup a host request showed first (later screens of the same request are not reported),
/// looked for from `from`, where the request began in the trace: a request a story makes again
/// is its own request, and reports its own popup (#93).
fn first_popup(latest: &Snapshot, first_state: &str, model: &Model, from: usize) -> Snapshot {
    for s in &model.trace[from.min(model.trace.len())..] {
        if s.state == first_state && s.popup {
            return s.clone();
        }
    }
    latest.clone()
}

    // ------------------------------------------------------------ host (USB)
    /// Which row of the command table handles this request, as the host of the legacy names
    /// it (`process_host_request`, src/specter.py): a command is said by its first word,
    /// cut at the space, as each app compares it for equality; the backup is said by `bip39:`
    /// (`src/apps/backup.py`), and the word `backup` alone is the request of no app.
    /// `set_mnemonic` is a call between apps (`cross_app_communicate`, src/specter.py:224-237):
    /// no app of the host has the prefix. A request that names no command is read by its
    /// first 40 bytes, and by nothing else, as the wallets app reads it (`parse_stream`):
    /// `UR:BYTES/` or the base64 prefix of a PSBT signs; a marker of a descriptor with no `?`
    /// there adds a wallet; the scheme of an address, or `index=`, verifies an address. What
    /// is left is tried as a mnemonic.
    fn cmd_of(&self, request: &str) -> String {
        let prefix = request.split(' ').next().unwrap_or("").to_string();
        if prefix == "bip39:" {
            return "backup".into();
        }
        if prefix != "backup" && prefix != "set_mnemonic" && self.spec.commands.contains_key(&prefix) {
            return prefix;
        }
        let bytes = request.as_bytes();
        let head = &bytes[..bytes.len().min(40)];
        let says = |marker: &[u8]| head.windows(marker.len()).any(|window| window == marker);
        if request.starts_with("cHNi") || request.starts_with("UR:BYTES/") {
            "sign".into()
        } else if (says(b"&") || says(b"tr(") || says(b"wsh(") || says(b"sh(")) && !says(b"?") {
            "addwallet".into()
        } else if request.starts_with("bitcoin:") || request.starts_with("BITCOIN:") || Self::names_an_index(request) {
            "verify_address".into()
        } else {
            "import_mnemonic".into()
        }
    }

    /// The screens the command table names for this command, without their notes.
    fn command_screens(&self, cmd_id: &str) -> Vec<String> {
        self.spec.commands.get(cmd_id).and_then(|c| c["gui"].as_array()).map(|a| {
            a.iter().filter_map(|g| g.as_str().map(|x| x.split(" (").next().unwrap_or("").to_string())).collect()
        }).unwrap_or_default()
    }

    /// First screen the command table names for this command, if any.
    fn host_first_screen(&self, cmd_id: &str) -> Option<String> {
        self.command_screens(cmd_id).iter()
            .find(|g| self.spec.states.contains_key(g.as_str()) && !g.starts_with("prompt.wallet_nokey")).cloned()
    }

    /// The line of the legacy's host for a request no app knows and that makes no key
    /// (`maybe_import_mnemonic` refused it): the request as MicroPython prints its first
    /// hundred bytes.
    fn no_app_knows(request: &str) -> String {
        format!("error: Can't find matching app for this request:\n\n {}", python_bytes(request))
    }

    /// Answer of a command that needs no interaction (fingerprint, listwallets, ...):
    /// what the model holds, or what the wallet answers.
    fn table_answer(&mut self, cmd_id: &str) -> String {
        match cmd_id {
            "listwallets" => {
                let names: Vec<String> = match self.vars.get("wallets") { Some(Var::List(l)) => l.clone(), _ => vec![] };
                // the names as the legacy writes them: `json.dumps` of Python
                format!("[{}]", names.iter().map(|n| json_string(n)).collect::<Vec<_>>().join(", "))
            }
            "getlabel" => { let l = self.str_var("label"); if l.is_empty() { "Specter-DIY".into() } else { l } }
            other => {
                let network = self.str_var("network");
                let args = self.host_args.clone();
                self.crypto.answer(other, &args, &network).unwrap_or_else(|refused| refused)
            }
        }
    }

    /// Show a host-opened screen above the current one.
    fn open_host(&mut self, state: &str) -> Snapshot {
        self.stack.push(self.state.clone());
        self.in_host_request = true;
        self.as_popup = true;
        self.state = state.to_string();
        self.emit()
    }

    /// Begin a host request. `Some(snapshot)` is the first popup the user must
    /// answer on the device; `None` means the answer comes from the tables.
    pub fn host_begin(&mut self, request: &str) -> Option<Snapshot> {
        // what a request of the card's or the camera's left open is not this request's
        self.card_forget();
        self.qr_forget();
        let cmd_id = self.cmd_of(request);
        if self.in_host_request {
            // a request still open is over before this one begins, and the screen under it is back
            self.in_host_request = false;
            self.as_popup = false;
            self.state = self.stack.pop().unwrap_or_else(|| "menu.main".into());
            self.request_over();
        }
        self.host_result = None;
        self.answer_signed = None;
        self.wallet_under = None;
        self.host_cmd = Some(cmd_id.clone());
        // a request told by its payload (a bare PSBT, a descriptor, the words of a mnemonic)
        // is all args; one with its command word is what follows the word, or what follows
        // the prefix the legacy knows it by (`bip39:` of the backup)
        let said = if cmd_id == "backup" { "bip39:" } else { cmd_id.as_str() };
        let word = format!("{said} ");
        self.host_args = Zeroizing::new(match request.strip_prefix(&word) {
            Some(args) => args.to_string(),
            None if request == said => String::new(),
            None => request.to_string(),
        });
        self.host_flags.clear();
        self.in_host_request = false;
        self.as_popup = false;
        // a device closed to its host is asked nothing of it, not even what the model
        // would show or answer by itself (the words of an import or of a backup, a
        // label, the list of the wallets): the legacy disables its hosts until the PIN is
        // set or entered and for as long as a lock lasts (`Host.enabled`,
        // src/hosts/core.py:44, `enable` from the menus, src/specter.py:243-247, :334-338, `disable`
        // from `Specter.lock`, :629-635), and its apps refuse with their line
        // (src/apps/xpubs/xpubs.py:258-259). Asked before the first screen, where every
        // request of the host begins: the lock of the model covers every wallet, the one
        // of the recorded answers included, and `is_locked` what a wallet knows of it
        if self.host_closed || self.crypto.is_locked() {
            self.host_result = Some(String::from("error: Device is locked"));
            return None;
        }
        let first = self.host_first_screen(&cmd_id);
        let first = match first.as_deref() {
            Some("prompt.signmessage") => {
                // the user signs what the screen shows: the wallet reads the request
                // before the screen opens
                match self.crypto.show_message(&self.host_args, &self.str_var("network")) {
                    Err(refused) => {
                        self.host_result = Some(refused);
                        None
                    }
                    Ok(shown) => {
                        self.set("path", Var::Str(shown.path));
                        self.set("message", Var::Str(shown.message));
                        Some(self.open_host("prompt.signmessage"))
                    }
                }
            }
            Some("prompt.setlabel") => {
                // the label is read after the prefix and stripped, and one that is nothing
                // raises before the Prompt is made (src/apps/label.py:33-35); a request of the
                // word alone is left at its end by `get_prefix` (src/app.py), so there is no
                // label to read. The USB host answers "error: " and the message of the error
                // alone (src/hosts/usb.py:169-170), as for the words of a backup
                if request.splitn(2, ' ').nth(1).unwrap_or("").trim().is_empty() {
                    self.host_result = Some(String::from("error: Device label cannot be empty"));
                    None
                } else {
                    let new_label = request.splitn(2, ' ').nth(1).unwrap_or("").to_string();
                    let old_label = self.str_var("label");
                    self.set("label_new", Var::Str(new_label.clone()));
                    self.set("current label", Var::Str(old_label));
                    self.set("label", Var::Str(new_label));
                    Some(self.open_host("prompt.setlabel"))
                }
            }
            Some("wallet.confirm") => {
                let (name, descriptor) = self.host_wallet();
                self.set("new_wallet_name", Var::Str(name.clone()));
                // whether one of the keys is the device's is the wallet's to say; the wallet
                // of the device is written over only where a popup opens
                let screen = match self.crypto.check_wallet(&name, &descriptor) {
                    Err(refused) => {
                        self.host_result = Some(refused);
                        None
                    }
                    Ok(true) => Some("wallet.confirm"),
                    Ok(false) => Some("prompt.wallet_nokey"),
                };
                screen.map(|screen| {
                    self.keep_wallet_screen();
                    self.set("wallet.name", Var::Str(name));
                    self.open_host(screen)
                })
            }
            Some("mnemonic.imported") => {
                // the legacy reads the first line of the request as the words of a mnemonic
                // (`maybe_import_mnemonic`, src/specter.py: cut at a carriage return, then
                // at a line feed). Its other forms of one (digits, raw bytes) are not in
                // this build, and what makes no key gets no screen: the answer is that of
                // a request no app knows
                let first = self
                    .host_args
                    .split('\r')
                    .next()
                    .unwrap_or("")
                    .split('\n')
                    .next()
                    .unwrap_or("")
                    .trim()
                    .to_string();
                if self.crypto.mnemonic_is_valid(&first) {
                    self.set("import words", Var::Str(first));
                    Some(self.open_host("mnemonic.imported"))
                } else {
                    self.host_result = Some(Self::no_app_knows(request));
                    None
                }
            }
            Some("prompt.slip77") => {
                // the legacy refuses before any screen when the device has no key
                match self.crypto.slip77() {
                    Err(refused) => {
                        self.host_result = Some(refused);
                        None
                    }
                    Ok(_) => Some(self.open_host("prompt.slip77")),
                }
            }
            Some("wallet.address") => {
                let network = self.str_var("network");
                // the legacy finds the wallet that owns the address before any screen
                // opens, and answers without one when it finds none
                match self.crypto.show_address(&cmd_id, &self.host_args, &network) {
                    Err(refused) => {
                        self.host_result = Some(refused);
                        None
                    }
                    Ok(shown) => {
                        if let Some(shown) = &shown {
                            self.keep_wallet_screen();
                            self.show_address(shown);
                        }
                        // the legacy answers the address it was asked for, or success for
                        // one it verified, however the screen closes: Close is how it ends.
                        // Where no address is known the command table's rule answers
                        let answer = match shown.as_ref() {
                            _ if cmd_id == "verify_address" => String::from("success"),
                            Some(shown) => shown.address.clone(),
                            None => String::from("success"),
                        };
                        self.answer_signed = Some(answer);
                        Some(self.open_host("wallet.address"))
                    }
                }
            }
            Some("prompt.backup") => {
                // the legacy's backup app shows the words of the request and loads them when
                // the user confirms; words that make no key are refused before any screen
                // (src/apps/backup.py:23-25), and the USB host answers "error: " and the message
                // of the error alone: `self.respond(b"error: %s" % e)` (src/hosts/usb.py:169-170),
                // and the error of an app prints no name of its own (src/errors.py)
                let words = self.host_args.trim().to_string();
                if !self.crypto.mnemonic_is_valid(&words) {
                    self.host_result = Some(String::from("error: Invalid mnemonic!"));
                    None
                } else {
                    // the table lists `mnemonic`, and the row of Confirm takes it from `payload`
                    self.set("payload", Var::Str(words.clone()));
                    self.set("mnemonic", Var::Str(words));
                    Some(self.open_host("prompt.backup"))
                }
            }
            _ if cmd_id == "sign" => {
                let network = self.str_var("network");
                let psbt = self.host_args.clone();
                match self.crypto.review(&psbt, &network) {
                    Err(refused) => {
                        // a request the wallet refuses to sign gets no screen
                        self.host_result = Some(refused);
                        None
                    }
                    Ok(review) => {
                        self.set("signed_inputs", Var::Int(review.signed as i64));
                        self.set("num_inputs", Var::Int(review.inputs as i64));
                        self.set("inputs summary", Var::Str(review.summary.clone()));
                        self.set("page lines", Var::List(review.page.clone()));
                        self.set("page2 lines", Var::List(review.page2.clone()));
                        // the legacy forces the switch of the details on when an input
                        // carries a sighash type (transaction.py:18-29)
                        self.set("details", Var::Bool(review.custom_sighash));
                        self.set("custom sighash list", Var::Str(review.sighash_list.clone()));
                        self.host_flags = Review::flags(&review);
                        self.reviewed = Some(Reviewed { digest: review.digest, page: review.page.clone(), page2: review.page2.clone() });
                        self.review_open = true;
                        self.stack.push(self.state.clone());
                        self.in_host_request = true;
                        self.as_popup = true;
                        self.start_pipeline("tx.sign");
                        Some(self.trace.last().unwrap().clone())
                    }
                }
            }
            _ if cmd_id == "getrandom" && self.refuses_random_count() => None,
            _ => {
                self.host_result = Some(self.table_answer(&cmd_id));
                // what was asked is not kept past its answer
                self.host_args.zeroize();
                None
            }
        };
        self.words_leave_with_their_screens();
        first
    }

    /// Whether the app of the legacy refuses the count of a `getrandom` request before anything
    /// is shown, and if so, with the line written to the answer: the count after the prefix,
    /// one that is no number leaving the default of 32 bytes; a negative count, or one over
    /// 1000, raises, and the line of a negative count carries the count
    /// (src/apps/getrandom.py:31-40). The USB host answers "error: " and the message of the
    /// error alone (src/hosts/usb.py:169-170). A count that does not fit in an `i64` is the
    /// default here, where the runtime of the simulator parses it and the app refuses it
    /// (#88); the build of the device may differ from the simulator's.
    fn refuses_random_count(&mut self) -> bool {
        let count: i64 = self.host_args.trim().parse().unwrap_or(32);
        if (0..=1000).contains(&count) {
            return false;
        }
        self.host_result = Some(if count < 0 {
            format!("error: Seriously? {count} bytes? No...")
        } else {
            String::from("error: Sorry, 1k bytes max.")
        });
        // what was asked is not kept past its answer
        self.host_args.zeroize();
        true
    }

    /// A host request driven to its end by always tapping `confirm`, as the stories do.
    pub fn host(&mut self, request: &str, confirm: Option<&str>) -> Result<Snapshot, String> {
        let confirm = confirm.unwrap_or("Confirm").to_string();
        let from = self.trace.len();
        let Some(first) = self.host_begin(request) else { return Ok(self.snapshot()) };
        let first_state = self.state.clone();
        let mut snap = first;
        let screens = self.command_screens(self.host_cmd.as_deref().unwrap_or(""));
        for _ in 0..16 {
            if !self.in_host_request || self.host_result.is_some() || self.state == "alert.tx_signed" || !screens.iter().any(|g| *g == self.state) {
                break;
            }
            self.act(&Action::Click(confirm.clone()))?;
            snap = self.trace.last().unwrap().clone();
        }
        if first_state == "prompt.setlabel" && self.host_result.as_deref() == Some("error: User cancelled") {
            let old = self.str_var("current label");
            self.set("label", Var::Str(old));
        }
        if self.host_cmd.as_deref() == Some("sign") && self.state == "alert.tx_signed" {
            // USB answers with the PSBT itself: no QR alert stays up
            self.signed();
            self.enter("$pop", 1, "", None);
        }
        Ok(Self::first_popup(&snap, &first_state, self, from))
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

// ------------------------------------------------------------------ qr code
/// QR encoder of the `qrcode` widget rows: the `qrcodegen-no-heap` crate (ISO/IEC 18004),
/// in byte mode at error correction level M and with mask 0: the code of a payload is the one
/// the encoder written here drew until 2026-12-11, which held versions 1 to 10. Versions 1 to
/// 40 now: 2,331 bytes at that level where 213 were held before; a longer payload gives an
/// empty matrix and no code is drawn.
pub mod qr {
    use alloc::vec;
    use alloc::vec::Vec;
    use qrcodegen_no_heap::{Mask, QrCode, QrCodeEcc, Version};

    /// The code as rows of modules (true = dark); empty for no payload or one that does not fit.
    /// The payload is bytes: text where it is text, and what is not (the compact SeedQR is the
    /// entropy itself, src/keystore/ram.py:391).
    pub fn encode(payload: &[u8]) -> Vec<Vec<bool>> {
        if payload.is_empty() {
            return vec![];
        }
        // the crate writes through two slices of its own size, and the data at the head of the first
        let room = Version::MAX.buffer_len();
        let mut data_and_scratch = vec![0u8; room.max(payload.len())];
        let mut codewords = vec![0u8; room];
        data_and_scratch[..payload.len()].copy_from_slice(payload);
        let code = QrCode::encode_binary(
            &mut data_and_scratch,
            payload.len(),
            &mut codewords,
            QrCodeEcc::Medium,
            Version::MIN,
            Version::MAX,
            Some(Mask::new(0)),
            false,
        );
        match code {
            Ok(code) => {
                let n = code.size();
                (0..n)
                    .map(|y| (0..n).map(|x| code.get_module(x, y)).collect())
                    .collect()
            }
            Err(_) => vec![],
        }
    }
}

// ------------------------------------------------------------- view model
/// What a renderer draws: plain positioned widgets derived from the spec.
/// Toolkit-agnostic on purpose: Slint and embedded-graphics both render this.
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

fn jstr(v: &J, key: &str) -> String {
    v[key].as_str().unwrap_or("").to_string()
}

fn jint(v: &J, key: &str, default: i64) -> i64 {
    v[key].as_i64().unwrap_or(default)
}

/// The bytes of a text of lowercase hex, two digits per byte; `None` for anything else.
fn unhex(text: &str) -> Option<Vec<u8>> {
    if text.len() % 2 != 0 || !text.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
        return None;
    }
    let digit = |byte: u8| (byte as char).to_digit(16);
    text.as_bytes().chunks(2).map(|pair| Some(digit(pair[0])? as u8 * 16 + digit(pair[1])? as u8)).collect()
}

/// `keys` in a new order: a Fisher-Yates shuffle driven by a counter-based generator
/// (splitmix64), used when a model has no [`RandomBytes`] source or when that source refuses.
pub fn shuffle_keys(keys: &[String], seed: u64) -> Vec<String> {
    let mut out: Vec<String> = keys.to_vec();
    let mut x = seed;
    for i in (1..out.len()).rev() {
        x = x.wrapping_add(0x9E3779B97F4A7C15);
        let mut z = x;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58476D1CE4E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D049BB133111EB);
        z ^= z >> 31;
        out.swap(i, (z % (i as u64 + 1)) as usize);
    }
    out
}

/// Maximum rejected bytes tolerated per cell before treating the source as stuck and falling back
/// to the clock. For `n <= 10` the rejection probability per draw is at most 6/256, so 64
/// consecutive rejections has probability below 10^-104 for uniform bytes.
const MAX_REJECTIONS_PER_CELL: usize = 64;

/// `keys` in a new order drawn from `source`, following the legacy PIN keypad
/// (`src/gui/screens/input.py:227-236`): starts from `keys` in sorted order (`"0"`..=`"9"` for
/// the ten digits), removes one key per draw until one remains, and puts the last remaining key at
/// the end (behind the clear key on the PIN pad).
///
/// Uses unbiased rejection sampling instead of the legacy's raw `byte % len(buttons)`: for a
/// remaining count `n`, bytes at or above `256 - (256 % n)` are discarded and redrawn. Raw modulo
/// over 256 values gives a 26:25 (~4%) bias on ten digits (`256 = 25 * 10 + 6`). Rejection removes
/// that bias so every permutation is equally likely; for bytes below the cutoff the order matches
/// the legacy byte for byte, and nothing recorded or signed depends on the layout.
///
/// Returns `None` if `keys.len() > 256`, if `source.fill` returns `false`, or if more than
/// [`MAX_REJECTIONS_PER_CELL`] bytes are rejected for a single cell; the caller then falls back to
/// [`shuffle_keys`] with the clock.
pub fn shuffle_keys_from_bytes(
    keys: &[String],
    source: &mut dyn RandomBytes,
) -> Option<Vec<String>> {
    if keys.len() <= 1 {
        return Some(keys.to_vec());
    }
    if keys.len() > 256 {
        return None;
    }
    let mut pool = keys.to_vec();
    pool.sort();
    let mut out = Vec::with_capacity(pool.len());
    while pool.len() > 1 {
        let n = pool.len();
        let limit = 256 - (256 % n);
        let mut byte = [0u8; 1];
        let mut chosen = None;
        for _ in 0..MAX_REJECTIONS_PER_CELL {
            if !source.fill(&mut byte) {
                return None;
            }
            let v = usize::from(byte[0]);
            if v < limit {
                chosen = Some(v % n);
                break;
            }
        }
        let idx = chosen?;
        out.push(pool.remove(idx));
    }
    if let Some(last) = pool.pop() {
        out.push(last);
    }
    Some(out)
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

/// The states whose page lists the lines a request read: the confirmation of a
/// transaction, where the TransactionScreen of the legacy fills its pages with what the
/// wallet read (transaction.py:32-37, 56-99). A prompt has a page as well, and it holds the
/// message of the prompt and nothing else (prompt.py:16-18): the lines of the request that
/// is open stand in a variable the whole request long, and were drawn over the message of
/// the prompt that asks about an input of an unknown wallet.
const LINES_ON: [&str; 1] = ["tx.confirm"];

pub fn snapshot_widgets(spec: &Spec, model: &Model, snap: &Snapshot) -> ScreenWidgets {
    let shown = model.words_shown(&snap.state);
    widgets_of(spec, model, snap, &shown)
}

/// The page that is up on the screen, as [`snapshot_widgets`] draws it: for what asks of the
/// page alone (a scroll, a confirmation). The wallet is asked for nothing here.
pub fn page_of(spec: &Spec, model: &Model, snap: &Snapshot) -> Option<PageVm> {
    widgets_of(spec, model, snap, &[]).pages.into_iter().next()
}

fn widgets_of(spec: &Spec, model: &Model, snap: &Snapshot, words_shown: &[String]) -> ScreenWidgets {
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
        if !snap.title.is_empty() { push_label(&mut out, pad, 20, width, 31, snap.title.as_str(), "title", false); }
        if let Some(n) = st.note.as_ref().filter(|n| !n.is_empty()).or(menu.note.as_ref()) {
            push_label(&mut out, pad, 56, width, 18, &template(n, &model.vars, spec), "hint", false);
        }
        let button_color = s(colors, "button");
        let text_button = s(colors, "text_button");
        for it in model.menu_items(menu) {
            if it.section.is_some() {
                let text = template(it.section.as_deref().unwrap_or(""), &model.vars, spec).to_ascii_uppercase();
                push_label(&mut out, pad, y + 10, width, 18, &text, "hint", false);
                y += jint(layout, "section_title_pitch", 45);
                continue;
            }
            if it.repeat.as_deref() == Some("key files") {
                // the saved key files, one button each; where there is none, the line of the legacy
                let files = model.key_files();
                if files.is_empty() {
                    if let Some(line) = &it.empty_section {
                        let text = template(line, &model.vars, spec).to_ascii_uppercase();
                        push_label(&mut out, pad, y + 10, width, 18, &text, "hint", false);
                        y += jint(layout, "section_title_pitch", 45);
                    }
                } else {
                    for name in &files {
                        out.buttons.push(BtnVm {
                            x: pad,
                            y,
                            w: width,
                            h: bh,
                            text: name.clone(),
                            color: button_color.clone(),
                            text_color: text_button.clone(),
                            enabled: true,
                        });
                        y += pitch;
                    }
                }
                continue;
            }
            let Some(label) = &it.label else { y += jint(layout, "menu_spacer", 40); continue };
            let text = plain(&template(label, &model.vars, spec));
            out.buttons.push(BtnVm { x: pad, y, w: width, h: bh, text, color: button_color.clone(), text_color: text_button.clone(), enabled: true });
            y += pitch;
        }
        if menu.back.is_some() {
            let text = plain(&menu.back.as_ref().and_then(|b| b.get("label")).and_then(|l| l.as_str()).unwrap_or("\u{F053} Back").to_string());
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
    for w in widgets.iter().filter(|w| w["repeat"].as_str() == Some("controls")) {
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
        if caption_rows.contains(&wi) { continue; }
        let [x, raw_y, ww, h] = box_of(w);
        let follows_note = under_note * i64::from(matches!(s(w, "role").as_str(), "qr" | "message"));
        let y = if s(w, "type") == "btn" { raw_y } else { lowered(raw_y) + follows_note };
        // a page under a title that grew is shorter by the growth
        let h = if s(w, "type") == "page" { h - (y - raw_y) } else { h };
        match (s(w, "type").as_str(), s(w, "role").as_str()) {
            ("label", "title") => if !snap.title.is_empty() {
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
            },
            ("label", "note") => if !note.is_empty() { push_label(&mut out, x, y, ww, h.max(18), note, &s(w, "style"), false) },
            ("label", "message") => {
                // the message of the state, else the text the qr row of the template gives its label
                let text = if !snap.message.is_empty() { snap.message.clone() } else { template(qr_row["message"].as_str().unwrap_or(""), &device, spec) };
                if !text.is_empty() && !text.contains("{{") { push_label(&mut out, x, y, ww, h, &text, &s(w, "style"), true) }
            }
            ("sw", _) => {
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
                    match unhex(&hex) {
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
                // spinner (lv.arc): the ring in the box and a 30 degree segment of it, the first
                // frame of the legacy animation (progress.py:19-21: angles 0 to 30)
                let d = ww.max(h).max(1);
                out.arcs.push(ArcVm { x: x + (ww - d) / 2, y: y + (h - d) / 2, w: d, h: d, width: jint(layout, "arc_width", 20),
                                      color: knob.clone(), track: button_color.clone() });
            }
            ("mbox", _) => {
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
            ("label", role) => {
                // a label of another role shows the state variable of its name (the progress read-out);
                // a number is not a text: the word count is not what the PIN screen calls its words
                let text = match model.vars.get(role) { Some(Var::Str(t)) => t.clone(), _ => String::new() };
                if !text.is_empty() { push_label(&mut out, x, y, ww, h, &text, &s(w, "style"), false); }
            }
            ("page", role) => {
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
            _ => {}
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
mod view_model_tests {
    use super::*;

    /// A wallet that answers every review with the warning it was made with, signs, and
    /// answers every other call with nothing.
    struct Warned(bool);

    impl Crypto for Warned {
        fn answer(&self, _command: &str, _args: &str, _network: &str) -> Result<String, String> {
            Ok(String::new())
        }
        fn sign_message(&self, _request: &str, _network: &str) -> Result<String, String> {
            Ok(String::new())
        }
        fn show_message(&self, _request: &str, _network: &str) -> Result<ShownMessage, String> {
            Ok(ShownMessage { path: String::new(), message: String::new() })
        }
        fn wallet_address(&self, _wallet: &str, _index: u32, _branch: u32, _network: &str) -> Result<Option<ShownAddress>, String> {
            Ok(None)
        }
        fn show_address(&self, _command: &str, _args: &str, _network: &str) -> Result<Option<ShownAddress>, String> {
            Ok(None)
        }
        fn slip77(&self) -> Result<String, String> {
            Ok(String::new())
        }
        fn check_wallet(&self, _name: &str, _descriptor: &str) -> Result<bool, String> {
            Ok(false)
        }
        fn add_wallet(&mut self, _name: &str, _descriptor: &str) -> Result<(), String> {
            Ok(())
        }
        fn rename_wallet(&mut self, _from: &str, _to: &str) {}
        fn remove_wallet(&mut self, _name: &str) {}
        fn generate(&mut self, _words: usize) -> Result<String, String> {
            Ok(String::new())
        }
        fn phrase(&self) -> Result<String, String> {
            Ok(String::new())
        }
        fn load_mnemonic(&mut self, _words: &str) -> Result<(), String> {
            Ok(())
        }
        fn set_passphrase(&mut self, _passphrase: &str) -> Result<bool, String> {
            Ok(false)
        }
        fn mnemonic_is_valid(&self, _words: &str) -> bool {
            true
        }
        fn load_kept(&mut self, _from: &str) -> Result<(), String> {
            Ok(())
        }
        fn unload(&mut self) {}
        fn lock(&mut self) {}
        fn unlock(&mut self) {}
        fn is_locked(&self) -> bool {
            false
        }
        fn review(&mut self, _psbt: &str, _network: &str) -> Result<Review, String> {
            Ok(Review {
                inputs: 1,
                unknown_wallet: self.0,
                ..Review::default()
            })
        }
        fn sign(&mut self, _sighash: Sighash, _confirmed: [u8; 32]) -> Result<String, String> {
            Ok("signed".into())
        }
        fn cancel(&mut self) {}
    }

    /// The model on a state with a wallet of the test behind it.
    fn model_with(state: &str, crypto: Box<dyn Crypto>) -> Model {
        Model::with_crypto(Spec::load(), state, BTreeMap::new(), Box::new(FixedClock(1)), crypto)
    }

    /// A wallet that reads one transaction at a time and signs only for the digest of what
    /// it read, as the wallet of the port does (`RealCrypto::sign`): the digest is a
    /// stand-in for SHA-256 of the bytes, another one for another request. What it is asked
    /// to sign, it tells in `asked`.
    struct Bound {
        read: Option<[u8; 32]>,
        asked: std::sync::Arc<std::sync::Mutex<Vec<[u8; 32]>>>,
    }

    /// The digest a [`Bound`] wallet gives a request.
    fn digest(request: &str) -> [u8; 32] {
        let mut digest = [0u8; 32];
        for (at, byte) in request.bytes().enumerate() {
            digest[at % 32] ^= byte.wrapping_add(at as u8);
        }
        digest
    }

    impl Bound {
        fn new() -> (Self, std::sync::Arc<std::sync::Mutex<Vec<[u8; 32]>>>) {
            let asked = std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
            (Self { read: None, asked: std::sync::Arc::clone(&asked) }, asked)
        }
    }

    impl Crypto for Bound {
        fn answer(&self, _command: &str, _args: &str, _network: &str) -> Result<String, String> {
            Ok(String::new())
        }
        fn sign_message(&self, _request: &str, _network: &str) -> Result<String, String> {
            Ok(String::new())
        }
        fn show_message(&self, _request: &str, _network: &str) -> Result<ShownMessage, String> {
            Ok(ShownMessage { path: String::new(), message: String::new() })
        }
        fn wallet_address(&self, _wallet: &str, _index: u32, _branch: u32, _network: &str) -> Result<Option<ShownAddress>, String> {
            Ok(None)
        }
        fn show_address(&self, _command: &str, _args: &str, _network: &str) -> Result<Option<ShownAddress>, String> {
            Ok(None)
        }
        fn slip77(&self) -> Result<String, String> {
            Ok(String::new())
        }
        fn check_wallet(&self, _name: &str, _descriptor: &str) -> Result<bool, String> {
            Ok(false)
        }
        fn add_wallet(&mut self, _name: &str, _descriptor: &str) -> Result<(), String> {
            Ok(())
        }
        fn rename_wallet(&mut self, _from: &str, _to: &str) {}
        fn remove_wallet(&mut self, _name: &str) {}
        fn generate(&mut self, _words: usize) -> Result<String, String> {
            Ok(String::new())
        }
        fn phrase(&self) -> Result<String, String> {
            Ok(String::new())
        }
        fn load_mnemonic(&mut self, _words: &str) -> Result<(), String> {
            Ok(())
        }
        fn set_passphrase(&mut self, _passphrase: &str) -> Result<bool, String> {
            Ok(false)
        }
        fn mnemonic_is_valid(&self, _words: &str) -> bool {
            true
        }
        fn load_kept(&mut self, _from: &str) -> Result<(), String> {
            Ok(())
        }
        fn unload(&mut self) {}
        fn lock(&mut self) {}
        fn unlock(&mut self) {}
        fn is_locked(&self) -> bool {
            false
        }
        fn review(&mut self, psbt: &str, _network: &str) -> Result<Review, String> {
            // the lines the legacy shows, more than one screen holds: a payment, and the input
            self.read = Some(digest(psbt));
            let lines = |what: &str| (0..30).map(|at| format!("{at}: {what}")).collect();
            Ok(Review {
                inputs: 1,
                summary: String::from("0.10000000 tBTC\nfrom \"Default\""),
                page: lines("0.09000000 tBTC to bcrt1q"),
                page2: lines("0.10000000 tBTC from Default"),
                digest: digest(psbt),
                ..Review::default()
            })
        }
        fn sign(&mut self, _sighash: Sighash, confirmed: [u8; 32]) -> Result<String, String> {
            self.asked.lock().unwrap().push(confirmed);
            if self.read == Some(confirmed) {
                Ok("signed".into())
            } else {
                Err(format!("error: {ANOTHER_TRANSACTION}"))
            }
        }
        fn cancel(&mut self) {
            self.read = None;
        }
    }

    /// The model on the confirmation of a transaction a [`Bound`] wallet read from
    /// `request`, and what that wallet was asked to sign.
    fn over(request: &str) -> (Model, std::sync::Arc<std::sync::Mutex<Vec<[u8; 32]>>>) {
        let (wallet, asked) = Bound::new();
        let mut model = model_with("menu.main", Box::new(wallet));
        assert_eq!(model.host_begin(request).expect("a screen").state, "tx.confirm", "{request}");
        (model, asked)
    }

    /// The signature is asked for with the digest of the transaction the review showed, and
    /// the confirmation is spent by it.
    #[test]
    fn a_confirmation_names_the_transaction_that_was_reviewed() {
        let (mut model, asked) = over("sign psbt-a");
        assert_eq!(model.confirmation(), None, "nothing is confirmed before the user confirms");
        model
            .act(&Action::Click("Confirm".into()))
            .expect("signed");
        assert_eq!(model.state, "alert.tx_signed");
        assert_eq!(model.host_result.as_deref(), Some("signed"));
        assert_eq!(*asked.lock().unwrap(), [digest("psbt-a")], "the wallet is asked with the digest the review gave");
        assert_eq!(model.confirmation(), None, "spent by the signature");
    }

    /// The confirmation says where the user stood: the page that was up, and its row at the
    /// top of the screen.
    #[test]
    fn a_confirmation_says_where_the_user_stood() {
        let (mut model, _asked) = over("sign psbt-a");
        let confirm = Action::Click("Confirm".into());
        assert_eq!(model.confirmation_given("tx.confirm", &confirm), Some(Confirmation { digest: digest("psbt-a"), details: false, first: 0 }));
        model.scroll(2);
        assert_eq!(model.confirmation_given("tx.confirm", &confirm).map(|c| c.first), Some(2));
        model.act(&Action::Click("toggle".into())).expect("the details");
        model.scroll(1);
        assert_eq!(model.confirmation_given("tx.confirm", &confirm), Some(Confirmation { digest: digest("psbt-a"), details: true, first: 1 }));
        // not the confirmation of a transaction, or not Confirm: nothing
        assert_eq!(model.confirmation_given("prompt.unknown_wallet", &confirm), None);
        assert_eq!(model.confirmation_given("tx.confirm", &Action::Click("Cancel".into())), None);
        assert_eq!(model.confirmation_given("tx.confirm", &Action::Key("x".into())), None);
    }

    /// The signing path answers no signature where no confirmation names the transaction:
    /// the request was cancelled, or the lock of the device or the end of the request took
    /// the confirmation with it.
    #[test]
    fn nothing_is_signed_where_no_confirmation_names_the_transaction() {
        let (mut model, asked) = over("sign psbt-a");
        model
            .act(&Action::Click("Cancel".into()))
            .expect("cancelled");
        assert_eq!(model.host_result.as_deref(), Some("error: User cancelled"));
        assert_eq!(model.confirmation(), None);
        assert!(asked.lock().unwrap().is_empty(), "the wallet is asked for nothing");

        // the end of the signing path with no confirmation: nothing is signed, and the
        // host has the line that says so
        let (mut model, asked) = over("sign psbt-a");
        model.state = "alert.tx_signed".into();
        assert!(!model.signed());
        assert_eq!(model.host_result.as_deref(), Some(format!("error: {UNCONFIRMED}").as_str()));
        assert!(asked.lock().unwrap().is_empty(), "the wallet is asked for nothing");
        // a new request of the host: what the one before confirmed is not a confirmation for it
        assert_eq!(model.confirmation(), None);
    }

    /// The signing path answers no signature where the confirmation names another
    /// transaction than the one the wallet holds: the wallet says so, and the screen that
    /// says the transaction is signed does not come up.
    #[test]
    fn nothing_is_signed_where_the_confirmation_names_another_transaction() {
        let (mut model, asked) = over("sign psbt-a");
        // the wallet read another transaction since the review (a stand-in for the two
        // getting out of step: the model names what it showed, the wallet signs what it read)
        model.crypto.review("psbt-b", "regtest").expect("read");
        model
            .act(&Action::Click("Confirm".into()))
            .expect("refused");
        assert_eq!(*asked.lock().unwrap(), [digest("psbt-a")]);
        assert_eq!(model.host_result.as_deref(), Some(format!("error: {ANOTHER_TRANSACTION}").as_str()));
        assert_ne!(model.state, "alert.tx_signed");
        assert_eq!(model.confirmation(), None);
    }

    /// What the user confirmed has to be the review: where the pages on the screen are not
    /// those the wallet gave, the confirmation names nothing, and nothing is signed.
    #[test]
    fn nothing_is_signed_where_the_screen_is_not_the_review() {
        let (mut model, asked) = over("sign psbt-a");
        model.set("page lines", Var::List(vec![String::from("0.00000001 tBTC to")]));
        model
            .act(&Action::Click("Confirm".into()))
            .expect("refused");
        assert_eq!(model.host_result.as_deref(), Some(format!("error: {UNCONFIRMED}").as_str()));
        assert!(asked.lock().unwrap().is_empty(), "the wallet is asked for nothing");
    }

    /// A confirmation lives for the action that gave it: any other action, a lock of the
    /// device included, finds none and leaves none.
    #[test]
    fn a_confirmation_does_not_outlive_the_action_that_gave_it() {
        let (mut model, _asked) = over("sign psbt-a");
        model.confirmed = Some(Confirmation { digest: digest("psbt-a"), details: false, first: 0 });
        model.act(&Action::Click("toggle".into())).expect("the details");
        assert_eq!(model.confirmation(), None, "another action starts without one");

        let (wallet, _asked) = Bound::new();
        let mut model = model_with("menu.main", Box::new(wallet));
        model.confirmed = Some(Confirmation { digest: digest("psbt-a"), details: false, first: 0 });
        model.act(&Action::Click("Lock device".into())).expect("locked");
        assert!(model.host_closed());
        assert_eq!(model.confirmation(), None, "the lock leaves no confirmation");

        // a new request of the host while one waits: the confirmation of the first is over with it
        let (mut model, _asked) = over("sign psbt-a");
        model.confirmed = Some(Confirmation { digest: digest("psbt-a"), details: false, first: 0 });
        model.host_begin("sign psbt-b").expect("a screen");
        assert_eq!(model.confirmation(), None);
        assert_eq!(model.reviewed.as_ref().map(|r| r.digest), Some(digest("psbt-b")));

        // an action that has no transition of its own ends it too: the signing path that
        // would follow finds no confirmation
        let (mut model, asked) = over("sign psbt-a");
        model.confirmed = Some(Confirmation { digest: digest("psbt-a"), details: false, first: 0 });
        let _ = model.act(&Action::Click("No such button".into()));
        assert_eq!(model.confirmation(), None, "an action that changes nothing ends the confirmation that was there");
        model.state = "alert.tx_signed".into();
        assert!(!model.signed());
        assert!(asked.lock().unwrap().is_empty(), "the wallet is asked for nothing");
    }

    /// A screen that shows no row of the page is not a review: a title that takes the place
    /// of the page leaves nothing that was read, and Confirm there confirms nothing.
    #[test]
    fn nothing_is_signed_where_the_screen_shows_no_row_of_the_review() {
        let (mut model, asked) = over("sign psbt-a");
        let confirm = Action::Click("Confirm".into());
        assert!(model.confirmation_given("tx.confirm", &confirm).is_some());
        let title = (0..40).map(|at| format!("0.0000000{at} tBTC\nfrom \"Wallet {at}\"")).collect::<Vec<_>>().join("\n");
        model.set("inputs summary", Var::Str(title));
        assert_eq!(model.confirmation_given("tx.confirm", &confirm), None, "no row of the page is on the screen");
        model.act(&confirm).expect("refused");
        assert_eq!(model.host_result.as_deref(), Some(format!("error: {UNCONFIRMED}").as_str()));
        assert!(asked.lock().unwrap().is_empty(), "the wallet is asked for nothing");
    }

    fn vm_of(state: &str) -> (Model, ScreenWidgets) {
        let spec = Spec::load();
        let model = Model::new(spec, state, BTreeMap::new());
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        (model, vm)
    }

    /// What the text areas of the screen show, and whether each is masked.
    fn areas_of(model: &Model) -> Vec<(String, bool)> {
        snapshot_widgets(&model.spec, model, &model.snapshot()).areas.iter().map(|a| (a.text.clone(), a.masked)).collect()
    }

    fn cells(vm: &ScreenWidgets, y: i64) -> Vec<(i64, i64, &str)> {
        let mut out: Vec<_> = vm.labels.iter().filter(|l| l.y == y && l.w != 440).map(|l| (l.x, l.opacity, l.text.as_str())).collect();
        out.sort();
        out
    }

    #[test]
    fn progress_screen_arc_and_read_out() {
        // the spinner of the progress screen: one ring in its box (progress.py:19, centred 150 px above the middle)
        let (mut model, vm) = vm_of("progress.card_wait");
        assert_eq!(vm.template, "progress");
        assert_eq!(vm.arcs.len(), 1);
        assert_eq!((vm.arcs[0].x, vm.arcs[0].y, vm.arcs[0].w, vm.arcs[0].h), (140, 150, 200, 200));
        // the read-out under the message: nothing until the host sets it
        assert!(!vm.labels.iter().any(|l| l.y == 524));
        model.vars.insert("progress".into(), Var::Str("42%".into()));
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        assert!(vm.labels.iter().any(|l| l.y == 524 && l.text == "42%"), "{:?}", vm.labels);
    }

    #[test]
    fn the_backup_prompt_is_a_prompt_with_the_table_under_its_message() {
        // the backup app of the legacy shows a Prompt with a MnemonicTable 30 under its
        // message (src/apps/backup.py:26-29), not a MnemonicPrompt: the class is Prompt, the
        // message is on the screen, and the table lists the words of the request
        let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
        let phrase = model.spec.test_vector("phrase").expect("the spec keeps its test phrase").to_string();
        let snap = model.host_begin(&format!("bip39: {phrase}")).expect("the words make a key: the prompt opens");
        assert_eq!((snap.template.as_str(), snap.legacy_class.as_str()), ("prompt", "Prompt"));
        assert_eq!((snap.title.as_str(), snap.message.as_str()), ("Load this mnemonic to memory?", "Mnemonic:"));
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        let table: Vec<_> = vm.labels.iter().filter(|l| l.w == 40 || l.w == 180).collect();
        assert_eq!(table.len(), 24, "twelve rows of an index and a word; labels: {:?}", vm.labels);
        assert_eq!(cells(&vm, 118), vec![(20, 40, "1"), (60, 100, "abandon")]);
        assert_eq!(cells(&vm, 118 + 11 * 26), vec![(20, 40, "12"), (60, 100, "about")]);
        // a prompt that is not the backup app's carries no table
        let (_, vm) = vm_of("prompt.setlabel");
        assert!(!vm.labels.iter().any(|l| l.w == 40 || l.w == 180), "labels: {:?}", vm.labels);
    }

    #[test]
    fn exit_dialog_mbox_and_its_buttons() {
        // the exit dialog: the text of the theme in a panel of the box's width, and its two
        // buttons in a row under the text, side by side (mnemonic.py:378-387)
        let (_, vm) = vm_of("modal.mnemonic_exit");
        assert_eq!(vm.template, "exit_dialog");
        assert_eq!(vm.mboxes.len(), 1);
        let mb = &vm.mboxes[0];
        assert_eq!((mb.x, mb.w, mb.overlay), (40, 400, 50));
        assert!(mb.text.starts_with("Are you sure you want to exit?"), "{}", mb.text);
        assert!(mb.text.contains('\n'));
        assert_eq!(vm.buttons.len(), 2);
        let (a, b) = (&vm.buttons[0], &vm.buttons[1]);
        assert_eq!((a.text.as_str(), b.text.as_str()), ("No, stay here", "Yes, leave"));
        assert_eq!((a.y, b.y), (mb.y + mb.h - 90, mb.y + mb.h - 90));
        assert_eq!((a.x, a.w, b.x, b.w), (40, 200, 240, 200));
    }

    #[test]
    fn mnemonic_new_table_switch_and_buttons() {
        let (_, vm) = vm_of("mnemonic.new");
        // title and note of the state, then the word table: 12 rows of (index | word) in the first pair of columns
        assert_eq!(vm.template, "mnemonic_new");
        assert_eq!(vm.labels.iter().filter(|l| l.w == 440).map(|l| l.text.as_str()).collect::<Vec<_>>(), ["Your recovery phrase:", "Write it down and never show it to anybody."]);
        let table = &vm.labels.iter().filter(|l| l.w == 40 || l.w == 180).collect::<Vec<_>>();
        assert_eq!(table.len(), 24);
        assert_eq!(cells(&vm, 101), vec![(20, 40, "1"), (60, 100, "abandon")]);
        assert_eq!(cells(&vm, 101 + 11 * 26), vec![(20, 40, "12"), (60, 100, "about")]);
        // one switch from its spec box, off, and a tap repeats the toggle row of the state
        assert_eq!(vm.switches.len(), 1);
        assert_eq!((vm.switches[0].x, vm.switches[0].y, vm.switches[0].w, vm.switches[0].h), (300, 448, 60, 30));
        assert_eq!((vm.switches[0].on, vm.switches[0].action.as_str()), (false, "toggle"));
        // the buttons of the state fill the two button boxes; the hidden bit keyboard draws nothing
        assert_eq!(vm.buttons.iter().map(|b| (b.x, b.text.as_str())).collect::<Vec<_>>(), vec![(20, "Back"), (250, "Done")]);
    }

    /// How a request of the host is named: as the host of the legacy names it (#88). The
    /// wallets app reads a request that names no command by its first 40 bytes, and by
    /// nothing else (`parse_stream`); `set_mnemonic` is a call between apps, and no app of
    /// the host has the prefix (`cross_app_communicate`, src/specter.py:224-237).
    #[test]
    fn a_request_is_named_as_the_host_of_the_legacy_names_it() {
        let model = model_with("menu.main", Box::new(Warned(false)));
        let good = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
        let far = "x".repeat(45);
        let cases: Vec<(String, &str)> = vec![
            // said by its first word, as each app compares it: a longer word is no command
            ("fingerprint".into(), "fingerprint"),
            ("addwalletXYZ".into(), "import_mnemonic"),
            ("bip39: x".into(), "backup"),
            ("backup".into(), "import_mnemonic"),
            // a call between apps: the request of no app
            ("set_mnemonic".into(), "import_mnemonic"),
            (format!("set_mnemonic {good}"), "import_mnemonic"),
            // `UR:BYTES/`, or the base64 prefix of a PSBT: a request to sign
            ("UR:BYTES/1/of_x".into(), "sign"),
            ("UR:crypto-abc".into(), "import_mnemonic"),
            ("cHNidP8BAAAAAAAA".into(), "sign"),
            // a marker of a descriptor in the first 40 bytes, with no `?` there: a wallet to add
            ("My wallet&wpkh(x)".into(), "addwallet"),
            ("tr(x)#abc".into(), "addwallet"),
            ("bc1q?x&y".into(), "import_mnemonic"),
            (format!("{far}&wpkh(x)"), "import_mnemonic"),
            (format!("{far}?index=3"), "import_mnemonic"),
            // the scheme of an address, or `index=` in the first 40 bytes: an address to verify
            ("bitcoin:bc1qxy".into(), "verify_address"),
            ("BITCOIN:BC1Q".into(), "verify_address"),
            ("name index=3".into(), "verify_address"),
        ];
        for (request, named) in cases {
            assert_eq!(model.cmd_of(&request), named, "{request:?}");
        }
    }

    /// `set_mnemonic` from a host: refused as the legacy refuses what no app knows, with no
    /// screen and no frame (#88).
    #[test]
    fn a_host_set_mnemonic_is_refused_as_what_no_app_knows() {
        // the wallet the stories run with: thirteen words make no key (`Warned` says yes to
        // every text, which is what it is for)
        let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
        let request = "set_mnemonic abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
        assert!(model.host_begin(request).is_none());
        assert_eq!(model.host_result, Some(Model::no_app_knows(request)));
        assert_eq!(model.state, "menu.main");
        assert!(model.stack.is_empty());
    }

    #[test]
    fn words_that_make_no_key_are_refused_as_the_legacy_refuses_them() {
        // src/apps/backup.py:23-25: the app judges the words before it makes a screen;
        // src/hosts/usb.py:169-170 answers "error: " and the message of the error alone. The
        // wallet the stories run with judges by the count of the words, so twelve with no
        // checksum pass it: that is not asked of it here
        for request in ["bip39: zebra", "bip39:"] {
            let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
            assert!(model.host_begin(request).is_none(), "{request}: no screen opens");
            assert_eq!(model.host_result.as_deref(), Some("error: Invalid mnemonic!"), "{request}");
            assert_eq!(model.state, "menu.main", "{request}");
            assert!(model.stack.is_empty(), "{request}");
        }
    }

    /// A label that is nothing, or only space, is refused before any screen, as the legacy
    /// refuses it: the label is read after the prefix and stripped, and one that is nothing
    /// raises before the Prompt is made (src/apps/label.py:33-35); the USB host answers
    /// "error: " and the message of the error alone (src/hosts/usb.py:169-170). A request of
    /// the word alone is left at its end by `get_prefix` (src/app.py): there is no label to read.
    #[test]
    fn a_label_that_is_nothing_is_refused_before_any_screen() {
        for request in ["setlabel", "setlabel ", "setlabel    "] {
            let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
            let label_before = model.str_var("label");
            assert!(model.host_begin(request).is_none(), "{request:?}: no screen opens");
            assert_eq!(model.host_result.as_deref(), Some("error: Device label cannot be empty"), "{request:?}");
            assert_eq!(model.state, "menu.main", "{request:?}");
            assert!(model.stack.is_empty(), "{request:?}");
            assert_eq!(model.str_var("label"), label_before, "{request:?}: the label is not touched");
        }
    }

    /// A count of bytes that the legacy refuses is refused before any screen, and the line of a
    /// negative count carries the count (src/apps/getrandom.py:31-40: negative, or over 1000;
    /// a count that is no number leaves the default of 32 bytes). The USB host answers "error: "
    /// and the message of the error alone (src/hosts/usb.py:169-170).
    #[test]
    fn a_count_of_bytes_the_app_refuses_is_refused_before_any_screen() {
        let refused = [
            ("getrandom -1", "error: Seriously? -1 bytes? No..."),
            ("getrandom -5", "error: Seriously? -5 bytes? No..."),
            ("getrandom 1001", "error: Sorry, 1k bytes max."),
        ];
        for (request, line) in refused {
            let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
            assert!(model.host_begin(request).is_none(), "{request:?}: no screen opens");
            assert_eq!(model.host_result.as_deref(), Some(line), "{request:?}");
            assert_eq!(model.state, "menu.main", "{request:?}");
            assert!(model.stack.is_empty(), "{request:?}");
        }
        // what the app does not refuse is not refused by the model
        for request in ["getrandom", "getrandom 32", "getrandom 1000", "getrandom 0", "getrandom abc"] {
            let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
            assert!(model.host_begin(request).is_none(), "{request:?}");
            let answered = model.host_result.unwrap_or_default();
            assert!(!answered.starts_with("error:"), "{request:?}: {answered}");
        }
    }

    #[test]
    fn a_message_request_the_app_refuses_is_refused_before_any_screen() {
        let refused = [
            ("signmessage 00000000/84h/1h/0h/0/0 ascii:hello specter", "error: Not my fingerprint"),
            ("signmessage 00000000/84h/1h/0h/0/0 hello specter", "error: Not my fingerprint"),
            ("signmessage m/84h/1h/0h/0/0 hello specter", "error: Invalid message encoding!"),
            ("signmessage 73c5da0a/84h/1h/0h/0/0 hello specter", "error: Invalid message encoding!"),
        ];
        for (request, line) in refused {
            let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
            assert!(model.host_begin(request).is_none(), "{request:?}: no screen opens");
            assert_eq!(model.host_result.as_deref(), Some(line), "{request:?}");
            assert_eq!(model.state, "menu.main", "{request:?}");
            assert!(model.stack.is_empty(), "{request:?}");
        }
        let accepted = [
            "signmessage m/84h/1h/0h/0/0 ascii:hello specter",
            "signmessage m/84h/1h/0h/0/0 base64:aGVsbG8=",
            "signmessage 73c5da0a/84h/1h/0h/0/0 ascii:hello specter",
        ];
        for request in accepted {
            let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
            let snap = model.host_begin(request).expect("prompt opens");
            assert_eq!(snap.state, "prompt.signmessage", "{request:?}");
        }
    }

    /// The snapshot a host request reports is the first popup of that request, not that of an
    /// earlier request of the same kind in the story (#93). The story `host.setlabel` asks
    /// `setlabel Foo` and confirms, then `setlabel Bar` and cancels; the title of the prompt
    /// carries the requested label and its message the current one (`src/apps/label.py:36-39`).
    #[test]
    fn a_request_made_again_reports_its_own_popup() {
        let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
        let first = model.host("setlabel Foo", Some("Confirm")).expect("answered");
        assert!(first.title.contains("Foo"), "{:?}", first.title);
        assert_eq!(model.host_result.as_deref(), Some("Foo"));
        let second = model.host("setlabel Bar", Some("Cancel")).expect("answered");
        assert!(second.title.contains("Bar"), "the popup reported is that of the second request: {:?}", second.title);
        assert!(second.message.contains("Foo"), "its message names the label as it is: {:?}", second.message);
        assert_eq!(model.host_result.as_deref(), Some("error: User cancelled"));
    }

    /// The flags of a review go with the request they were read for, turned down or
    /// signed: nothing is left that the rows of a later screen could ask about, or that
    /// could be signed.
    #[test]
    fn the_flags_of_a_review_do_not_outlive_its_request() {
        let mut model = model_with("menu.main", Box::new(Warned(true)));
        assert_eq!(
            model.host_begin("sign psbt").expect("a screen").state,
            "prompt.unknown_wallet"
        );
        assert!(!model.host_flags.is_empty());
        model
            .act(&Action::Click("Cancel".into()))
            .expect("cancelled");
        assert!(model.host_flags.is_empty(), "nothing left to warn about");
        assert!(!model.review_open, "nothing left to sign");
        assert!(!model.vars.contains_key("num_inputs"));

        let mut model = model_with("menu.main", Box::new(Warned(true)));
        assert_eq!(
            model.host_begin("sign psbt").expect("a screen").state,
            "prompt.unknown_wallet"
        );
        assert!(!model.host_flags.is_empty());
        model
            .act(&Action::Click("Confirm".into()))
            .expect("through the warning");
        assert_eq!(model.state, "tx.confirm");
        assert!(!model.host_flags.is_empty(), "the screens of the request still ask");
        model
            .act(&Action::Click("Confirm".into()))
            .expect("signed");
        assert_eq!(model.state, "alert.tx_signed");
        assert_eq!(model.host_result.as_deref(), Some("signed"));
        assert!(!model.review_open);
        // the user closes the alert: the request is over, and answers with what was signed
        model.act(&Action::Click("Close".into())).expect("closed");
        assert!(model.host_flags.is_empty());
        assert!(!model.vars.contains_key("num_inputs"));
        assert_eq!(model.host_result.as_deref(), Some("signed"), "not a cancel");
    }

    #[test]
    fn mnemonic_new_switch_follows_the_toggled_variable() {
        let (mut model, _) = vm_of("mnemonic.new");
        model.act(&Action::Click("toggle".into())).expect("toggle row of mnemonic.new");
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        assert!(vm.switches[0].on);
        // the model holds the 12-word test vector: the toggle does not invent the 12 missing words
        assert_eq!(vm.labels.iter().filter(|l| l.w == 180 && l.x == 240).count(), 0);
    }

    #[test]
    fn numeric_input_text_area_and_keypad() {
        let (mut model, vm) = vm_of("numeric.account");
        assert_eq!(vm.template, "numeric_input");
        // title and note of the state, no buttons: the template has no button box
        assert_eq!(vm.labels.iter().map(|l| l.text.as_str()).collect::<Vec<_>>(), ["Enter account number", "Current account number: 0"]);
        assert!(vm.buttons.is_empty() && vm.switches.is_empty());
        // the text area starts empty, in the font whose line height fills its 31 px box (roboto_28)
        assert_eq!(vm.areas.len(), 1);
        assert_eq!((vm.areas[0].x, vm.areas[0].y, vm.areas[0].w, vm.areas[0].h, vm.areas[0].size, vm.areas[0].text.as_str()), (60, 170, 400, 31, 28, ""));
        // the account number is shown as typed, not masked
        assert!(!vm.areas[0].masked);
        // the keypad: 3 columns over the 480x400 map = 12 keys of 160x100, row by row:
        // digits, then backspace, 0, OK (the LVGL symbols as the harness names them)
        assert_eq!(vm.keys.len(), 12);
        let boxes: Vec<(i64, i64, i64, i64)> = vm.keys.iter().map(|k| (k.x, k.y, k.w, k.h)).collect();
        assert_eq!(&boxes[..3], &[(0, 400, 160, 100), (160, 400, 160, 100), (320, 400, 160, 100)]);
        assert_eq!(&boxes[9..], &[(0, 700, 160, 100), (160, 700, 160, 100), (320, 700, 160, 100)]);
        assert_eq!(vm.keys.iter().map(|k| k.key.as_str()).collect::<Vec<_>>(), ["1", "2", "3", "4", "5", "6", "7", "8", "9", "\u{F053}", "0", "\u{F00C}"]);
        // digits draw as themselves, the symbol keys as the standard glyph of the same meaning
        assert_eq!(vm.keys.iter().map(|k| k.text.as_str()).collect::<Vec<_>>(), ["1", "2", "3", "4", "5", "6", "7", "8", "9", "\u{2190}", "0", "\u{2713}"]);
        // the digits typed so far show in the text area
        model.act(&Action::Digits("12".into())).expect("digits row of numeric.account");
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        assert_eq!(vm.areas[0].text, "12");
    }

    /// The keys of the derivation keypad that no row of the tables takes act as the screen
    /// of the legacy does (`DerivationScreen.cb`, src/gui/screens/input.py:363-391): a digit
    /// goes into the entry, `h` adds
    /// `h/` after a digit and `/` after a digit or an `h`, and neither changes anything
    /// after anything else (the screen stays, nothing is refused); the left arrow takes the
    /// last character and the close key empties the entry. OK makes the entry the
    /// derivation, after `m/`, and the entry is emptied.
    #[test]
    fn the_keys_of_the_derivation_keypad_follow_the_legacy_screen() {
        let (mut model, _) = vm_of("derivation.input");
        let entry = |model: &Model| model.str_var("account_input");
        for (key, held) in [
            ("8", "8"),
            ("h", "8h/"),
            ("1", "8h/1"),
            ("/", "8h/1/"),
            ("/", "8h/1/"),
            ("h", "8h/1/"),
            ("\u{F053}", "8h/1"),
            ("h", "8h/1h/"),
            ("\u{F053}", "8h/1h"),
            ("h", "8h/1h"),
            ("/", "8h/1h/"),
            ("\u{F00D}", ""),
            ("h", ""),
            ("/", ""),
            ("\u{F053}", ""),
            ("4", "4"),
            ("9", "49"),
            ("h", "49h/"),
            ("0", "49h/0"),
            ("h", "49h/0h/"),
        ] {
            model.act(&Action::Key(key.into())).expect("a key of the keypad");
            assert_eq!(entry(&model), held, "{key:?}");
            assert_eq!(model.state, "derivation.input");
        }
        let shown = model.act(&Action::Key("\u{F00C}".into())).expect("OK");
        assert_eq!(shown.state, "xpub.show");
        assert_eq!(model.str_var("derivation"), "m/49h/0h/");
        assert_eq!(entry(&model), "");
    }

    /// Only the two screens whose entry is not masked take the keys: a key of the derivation
    /// pad on a numeric screen is refused with the line of the rows; a key of no pad on the
    /// derivation screen, a digit, the left arrow, a key of the derivation pad and Back on
    /// the PIN pad and on a menu too; and nothing changes there.
    #[test]
    fn the_keys_of_the_keypads_are_taken_by_their_screens_only() {
        let line = "no transition for \"key\" in state ";
        let (mut model, _) = vm_of("numeric.account");
        for key in ["h", "/", "\u{F00D}", "Back"] {
            let err = model.act(&Action::Key(key.into())).expect_err("not a key of the numeric pad");
            assert_eq!(err, format!("{line}\"numeric.account\""), "{key:?}");
        }
        assert_eq!(model.str_var("account_input"), "");
        let (mut model, _) = vm_of("pin.setup.choose");
        model.act(&Action::Digits("12".into())).expect("digits on the PIN pad");
        for key in ["5", "\u{F053}", "h", "/", "Back"] {
            assert!(model.act(&Action::Key(key.into())).is_err(), "{key:?} on the PIN pad");
        }
        assert_eq!((model.typed().as_str(), model.state.as_str()), ("12", "pin.setup.choose"));
        let (mut model, _) = vm_of("derivation.input");
        for key in ["x", "H"] {
            let err = model.act(&Action::Key(key.into())).expect_err("a key of no pad");
            assert_eq!(err, format!("{line}\"derivation.input\""), "{key:?}");
        }
        assert_eq!((model.state.as_str(), model.str_var("account_input").as_str()), ("derivation.input", ""));
        let (mut model, _) = vm_of("menu.main");
        for key in ["5", "\u{F053}", "\u{F00D}", "h", "/", "Back"] {
            assert!(model.act(&Action::Key(key.into())).is_err(), "{key:?} on the menu");
        }
        assert_eq!(model.state, "menu.main");
    }

    /// The left arrow of a numeric keypad takes the last digit of the entry, as the screen
    /// of the legacy does (`NumericScreen.cb`, src/gui/screens/input.py:459-460), and nothing
    /// on an empty entry; a digit sent
    /// as a key goes in like the `digits` command; OK reads the entry as its row does and
    /// the entry is emptied.
    #[test]
    fn the_left_arrow_of_a_numeric_keypad_takes_the_last_digit() {
        let (mut model, _) = vm_of("numeric.account");
        model.stack.push("xpubs.menu".into());
        model.act(&Action::Key("\u{F053}".into())).expect("the left arrow on an empty entry");
        model.act(&Action::Key("1".into())).expect("a digit as a key");
        model.act(&Action::Digits("2".into())).expect("digits");
        assert_eq!(model.str_var("account_input"), "12");
        model.act(&Action::Key("\u{F053}".into())).expect("the left arrow");
        assert_eq!((model.str_var("account_input").as_str(), model.state.as_str()), ("1", "numeric.account"));
        model.act(&Action::Key("\u{F00C}".into())).expect("OK");
        assert_eq!(model.stack.len(), 0);
        assert_eq!((model.str_var("account").as_str(), model.str_var("account_input").as_str()), ("1", ""));
    }

    /// The Back key of the derivation keypad is the Back of the screen's row: the main menu
    /// is shown, the stack is cleared and the entry is emptied.
    #[test]
    fn the_back_key_of_the_derivation_keypad_is_the_back_of_its_row() {
        let (mut model, _) = vm_of("derivation.input");
        model.stack.push("xpubs.menu".into());
        model.act(&Action::Key("7".into())).expect("a digit");
        assert_eq!(model.str_var("account_input"), "7");
        let left = model.act(&Action::Key("Back".into())).expect("Back");
        assert_eq!((left.state.as_str(), model.stack.len(), model.str_var("account_input").as_str()), ("menu.main", 0, ""));
    }

    /// A row that stays on the screen keeps the entry it was given (`type` on a numeric
    /// screen fills the entry and stays: `spec/flows/keys.json:454`), a numeric screen that
    /// gives way to another one starts it empty, as the new screen of the legacy does (the OK
    /// rows of the START screen and of the BIP-85 index screen: `:474`, `:749`), and the OK
    /// rows of the BIP-85 bytes screen read the entry before it is emptied (`:782`, `:793`).
    #[test]
    fn the_entry_is_kept_by_the_row_that_stays_and_emptied_for_the_next_screen() {
        let (mut model, _) = vm_of("numeric.account");
        model.act(&Action::Text("12".into())).expect("type on a numeric screen");
        assert_eq!((model.state.as_str(), model.str_var("account_input").as_str()), ("numeric.account", "12"));
        let (mut model, _) = vm_of("numeric.account_start");
        model.act(&Action::Digits("5".into())).expect("digits");
        model.act(&Action::Key("\u{F00C}".into())).expect("OK");
        assert_eq!(
            (model.state.as_str(), model.str_var("from_account").as_str(), model.str_var("account_input").as_str()),
            ("numeric.account_end", "5", "")
        );
        let (mut model, _) = vm_of("numeric.bip85_index");
        model.set("bip85.item", Var::Int(5));
        model.act(&Action::Digits("3".into())).expect("digits");
        model.act(&Action::Key("\u{F00C}".into())).expect("OK");
        assert_eq!(
            (model.state.as_str(), model.str_var("index").as_str(), model.str_var("account_input").as_str()),
            ("numeric.bip85_bytes", "3", "")
        );
        let (mut model, _) = vm_of("numeric.bip85_bytes");
        model.act(&Action::Digits("16".into())).expect("digits");
        model.act(&Action::Key("\u{F00C}".into())).expect("OK");
        assert_eq!(
            (model.state.as_str(), model.str_var("bytes").as_str(), model.str_var("account_input").as_str()),
            ("bip85.entropy", "16", "")
        );
        let (mut model, _) = vm_of("numeric.bip85_bytes");
        model.act(&Action::Key("\u{F00C}".into())).expect("OK on an empty entry");
        assert_eq!(
            (model.state.as_str(), model.str_var("bytes").as_str(), model.str_var("account_input").as_str()),
            ("bip85.entropy", "32", "")
        );
    }

    /// A tap lands on a button that is drawn: a click that names no button of a templated menu
    /// is refused with the line of the rows and changes nothing, where a generic placeholder
    /// took any label, as the entry the screen that follows reads (#52), and a wallet of the
    /// list opened under the name that was clicked; the row of the network switch takes the
    /// label the screen shows, not any label that begins like it; and the rows that compare
    /// with a variable or with the names of the networks are refused the same way.
    #[test]
    fn a_click_that_names_no_button_of_the_screen_is_refused() {
        let line = "no transition for \"click\" in state ";
        let (mut model, _) = vm_of("wallets.list");
        model.set("wallets", Var::List(vec!["Default".into(), "Savings".into()]));
        let name = model.str_var("wallet.name");
        let err = model.act(&Action::Click("No such wallet".into())).expect_err("names no wallet");
        assert_eq!(err, format!("{line}\"wallets.list\""));
        assert_eq!((model.state.as_str(), model.str_var("wallet.name")), ("wallets.list", name));
        let (mut model, _) = vm_of("bip85.menu");
        let item = model.str_var("bip85.item");
        let err = model.act(&Action::Click("No such entropy".into())).expect_err("names no entry of the menu");
        assert_eq!(err, format!("{line}\"bip85.menu\""));
        assert_eq!((model.state.as_str(), model.str_var("bip85.item")), ("bip85.menu", item));
        let err = model.act(&Action::Click("12-word".into())).expect_err("begins like an entry of the menu");
        assert_eq!(err, format!("{line}\"bip85.menu\""));
        let (mut model, _) = vm_of("wallets.list");
        model.set("wallets", Var::List(vec!["Default".into(), "Savings (watch-only)".into()]));
        let err = model.act(&Action::Click("Savings".into())).expect_err("names the wallet without what the list adds");
        assert_eq!(err, format!("{line}\"wallets.list\""));
        let (mut model, _) = vm_of("menu.mnemonic_qr_format");
        let err = model.act(&Action::Click("No such format".into())).expect_err("names no format");
        assert_eq!(err, format!("{line}\"menu.mnemonic_qr_format\""));
        assert_eq!(model.state, "menu.mnemonic_qr_format");
        let (mut model, _) = vm_of("settings");
        model.set("network", Var::Str("main".into()));
        for label in ["Switch network (Nowhere)", "Switch network", "Switch network to Nowhere"] {
            let err = model.act(&Action::Click(label.into())).expect_err("begins like the label of the screen");
            assert_eq!(err, format!("{line}\"settings\""), "{label}");
        }
        assert_eq!((model.state.as_str(), model.stack.len()), ("settings", 0));
        let (mut model, _) = vm_of("settings.network");
        let err = model.act(&Action::Click("No such network".into())).expect_err("names no network");
        assert_eq!(err, format!("{line}\"settings.network\""));
        let (mut model, _) = vm_of("menu.init");
        let err = model.act(&Action::Click("No such key button".into())).expect_err("names no button of the key menu");
        assert_eq!(err, format!("{line}\"menu.init\""));
    }

    /// The click that names an entry of a templated menu is that entry: the wallet it names
    /// (`spec/flows/wallets.json`, the `{{wallet name}}` row of `wallets.list`), also in the
    /// section of the wallets that are watched only, the item and its count of words
    /// (`{{item}}` of `bip85.menu`), the formats (`{{format}}` of `menu.mnemonic_qr_format`
    /// and of `menu.sd_qr_format`), the type of a wallet (`{{type}}` of `xpubs.create_wallet`),
    /// the derivation (`{{key}}` of `xpubs.menu_more`), the medium (`{{media}}` of
    /// `storage.media`), the network switch by the label the screen shows (`{{network_short}}`
    /// of `settings`), a network by its name (`{{network item}}`), and the back button of the
    /// menu; a label that the screen draws in the colours of LVGL is named as the screen
    /// shows it.
    #[test]
    fn a_click_on_an_entry_of_a_templated_menu_is_that_entry() {
        let (mut model, _) = vm_of("wallets.list");
        model.set("wallets", Var::List(vec!["Default".into(), "Savings".into()]));
        let shown = model.act(&Action::Click("Savings".into())).expect("the second wallet");
        assert_eq!((shown.state.as_str(), model.str_var("wallet.name").as_str()), ("wallet.address", "Savings"));
        let (mut model, _) = vm_of("bip85.menu");
        let shown = model.act(&Action::Click("24-word mnemonic".into())).expect("the third entry");
        assert_eq!(shown.state, "numeric.bip85_index");
        assert_eq!((model.str_var("bip85.item").as_str(), model.str_var("n").as_str()), ("2", "24"));
        let (mut model, _) = vm_of("menu.mnemonic_qr_format");
        let shown = model.act(&Action::Click("Plaintext".into())).expect("the third format");
        assert_eq!(shown.state, "qr.mnemonic");
        let (mut model, _) = vm_of("menu.main");
        model.act(&Action::Click("Settings".into())).expect("the settings of the menu");
        model.act(&Action::Click("Switch network (Mainnet)".into())).expect("the label of the network by default");
        assert_eq!(model.state, "settings.network");
        let shown = model.act(&Action::Click("Testnet".into())).expect("a name of a network");
        assert_eq!((shown.state.as_str(), model.str_var("network").as_str()), ("settings", "test"));
        let shown = model.act(&Action::Click("Switch network (Testnet)".into())).expect("the label follows the network");
        assert_eq!(shown.state, "settings.network");
        let (mut model, _) = vm_of("wallets.list");
        model.set("wallets", Var::List(vec!["Default".into(), "Savings (watch-only)".into()]));
        let shown = model.act(&Action::Click("Savings (watch-only)".into())).expect("the wallet that is watched only");
        assert_eq!((shown.state.as_str(), model.str_var("wallet.name").as_str()), ("wallet.address", "Savings (watch-only)"));
        let (mut model, _) = vm_of("bip85.menu");
        let shown = model.act(&Action::Click("\u{F053} Back".into())).expect("the back button of the menu");
        assert_eq!(shown.state, "menu.main");
        let (mut model, _) = vm_of("menu.sd_qr_format");
        let shown = model.act(&Action::Click("Legacy BCUR".into())).expect("the third format of the SD card");
        assert_eq!(shown.state, "alert.tx_signed");
        let (mut model, _) = vm_of("storage.media");
        let shown = model.act(&Action::Click("Internal flash".into())).expect("the internal flash");
        assert_eq!((shown.state.as_str(), model.str_var("media").as_str()), ("storage.name", "flash"));
        let (mut model, _) = vm_of("xpubs.create_wallet");
        let shown = model.act(&Action::Click("Native Segwit".into())).expect("the type of the wallet");
        assert_eq!((shown.state.as_str(), model.str_var("wallet.type").as_str()), ("wallet.name_input", "Native Segwit"));
        let (mut model, _) = vm_of("xpubs.menu_more");
        let shown = model.act(&Action::Click("Single Native Segwit\nm/84h/0h/0h".into())).expect("the first key of the menu, as the screen writes it on two lines");
        assert_eq!((shown.state.as_str(), model.str_var("derivation").as_str()), ("xpub.show", "m/84h/{{coin}}h/{{account}}h"));
        let mut spec = Spec::load();
        spec.menus.get_mut("bip85.menu").unwrap().items[1].label = Some("#708092 12-word mnemonic #".into());
        let mut model = Model::new(spec, "bip85.menu", BTreeMap::new());
        let shown = model.act(&Action::Click("12-word mnemonic".into())).expect("the entry as the screen shows it");
        assert_eq!((shown.state.as_str(), model.str_var("n").as_str()), ("numeric.bip85_index", "12"));
    }

    /// What is typed on an input screen is in its text area (#68): the text area reads the
    /// variable the `text` row of the state fills, where the theme names no buffer for the
    /// template. The probe of the issue, on `main` at `12c35ed`: `[("", false)]` after the text.
    #[test]
    fn what_is_typed_on_an_input_screen_is_shown_in_its_text_area() {
        let (mut model, _) = vm_of("input.passphrase");
        assert_eq!(areas_of(&model), [(String::new(), false)]);
        model.act(&Action::Text("correct horse".into())).expect("typed on the passphrase screen");
        assert_eq!(areas_of(&model), [("correct horse".into(), false)]);
        assert_eq!(model.state, "input.passphrase");
        let (mut model, _) = vm_of("wallet.name_input");
        model.act(&Action::Text("Savings".into())).expect("typed on the name screen");
        assert_eq!(areas_of(&model), [("Savings".into(), false)]);
        // the account number is in the variable of the `text` row of the state, the one the keypad
        // fills, as before
        let (mut model, _) = vm_of("numeric.account");
        model.act(&Action::Digits("12".into())).expect("digits on the numeric screen");
        assert_eq!(areas_of(&model), [("12".into(), false)]);
        // and the PIN is masked, as before
        let (model, vm) = vm_of("pin.setup.choose");
        assert!(vm.areas[0].masked);
        assert_eq!(areas_of(&model), [("".to_string(), true)]);
    }

    /// An input screen of the legacy is a new one every time it is entered from another
    /// screen, and starts from its suggestion (`InputScreen.__init__`,
    /// src/gui/screens/input.py:109-135): the new name of a wallet from the wallet's own name,
    /// the name of a new wallet from one the app suggests, the name of a seed from the first
    /// word of the mnemonic. Only the passphrase screen has none. The model has no suggestion
    /// to show for any of them. The rows that enter these screens start the entry empty (#84,
    /// points 2 and 3), so what was typed on an earlier visit is neither shown nor used; and the
    /// rows that leave the passphrase screen empty it, as the screen of the legacy does at Done
    /// and at Back (`InputScreen.cb`, :178-188).
    ///
    /// Every entry row is taken with a stale entry behind it, as an earlier visit leaves it: a
    /// fresh model holds every variable empty, and an assertion on a fresh model cannot fail
    /// for want of the row. Five of the six entry rows are taken here; the sixth is the `title`
    /// row, which this model does not take. Five of the ten rows that leave the four screens
    /// are taken: both of the passphrase screen, Back and the Done that renames nothing on the
    /// name of a wallet, and Back on the name of a seed.
    #[test]
    fn an_input_screen_starts_empty_when_it_is_entered_again() {
        // the passphrase: typed, then Done, then typed again and left with Back. What was typed
        // does not outlive the screen, and entered again the screen is empty
        let (mut model, _) = vm_of("settings");
        model.set("passphrase", Var::Str("Earlier".into()));
        for leaving in ["\u{F00C} Done", "\u{F053} Back"] {
            model.act(&Action::Click("Enter passphrase".into())).expect("the passphrase screen");
            assert_eq!(areas_of(&model), [(String::new(), false)]);
            model.act(&Action::Text("correct horse".into())).expect("typed");
            assert_eq!(areas_of(&model), [("correct horse".into(), false)]);
            assert_eq!(model.act(&Action::Click(leaving.into())).expect("Done or Back").state, "settings");
            assert_eq!(model.str_var("passphrase"), "");
        }
        // the name of a wallet: typed, and left with Back; entered again, the screen is empty, and
        // Done tapped with nothing typed leaves the wallet its name
        let (mut model, _) = vm_of("wallets.list");
        model.set("wallets", Var::List(vec!["Default".into()]));
        let to_rename = |model: &mut Model| {
            model.act(&Action::Click("Default".into())).expect("the wallet");
            assert_eq!(model.state, "wallet.address");
            model.act(&Action::Click("Settings".into())).expect("the menu of the wallet");
            model.act(&Action::Click("Change the name".into())).expect("the name of the wallet");
            assert_eq!(model.state, "wallet.rename");
        };
        to_rename(&mut model);
        assert_eq!(model.str_var("wallet.name"), "Default");
        model.act(&Action::Text("First".into())).expect("typed");
        assert_eq!(areas_of(&model), [("First".into(), false)]);
        assert_eq!(model.act(&Action::Click("\u{F053} Back".into())).expect("Back").state, "wallets.list");
        to_rename(&mut model);
        assert_eq!(areas_of(&model), [(String::new(), false)]);
        assert_eq!(model.act(&Action::Click("\u{F00C} Done".into())).expect("Done").state, "wallets.list");
        assert_eq!(model.str_var("wallet.name"), "Default");
        // the name of a new wallet: entered by the row that takes the type of the wallet, it starts
        // empty, and keeps what is typed. The Done of that screen is taken once a name is typed and
        // refused while the entry is empty, as the legacy refuses it (`min_length=1`,
        // src/apps/xpubs/xpubs.py:376): its guard reads the name of the variable whole, and that
        // name has no space in it (#124)
        let (mut model, _) = vm_of("xpubs.create_wallet");
        model.set("new_wallet_name", Var::Str("Earlier".into()));
        model.act(&Action::Click("Native Segwit".into())).expect("the type of the wallet");
        assert_eq!((model.state.as_str(), model.str_var("new_wallet_name").as_str()), ("wallet.name_input", ""));
        let refused = model
            .act(&Action::Click("\u{F00C} Done".into()))
            .expect_err("Done with nothing typed");
        assert!(refused.contains("wallet.name_input"), "{refused}");
        assert_eq!(model.state, "wallet.name_input");
        model.act(&Action::Text("Savings".into())).expect("typed");
        assert_eq!((areas_of(&model)[0].0.as_str(), model.str_var("new_wallet_name").as_str()), ("Savings", "Savings"));
        let shown = model
            .act(&Action::Click("\u{F00C} Done".into()))
            .expect("Done with a name typed");
        assert_eq!(
            (shown.state.as_str(), shown.title.as_str()),
            ("wallet.confirm", "Add wallet \"Savings\"?")
        );
        // the name of a seed: entered by the row that takes the medium, it starts empty; typed, and
        // left with Back, it is empty when it is entered again
        let (mut model, _) = vm_of("storage.media");
        model.set("seed name", Var::Str("Earlier".into()));
        model.act(&Action::Click("Internal flash".into())).expect("the medium");
        assert_eq!((model.state.as_str(), model.str_var("seed name").as_str()), ("storage.name", ""));
        model.act(&Action::Text("first".into())).expect("typed");
        assert_eq!(areas_of(&model), [("first".into(), false)]);
        assert_ne!(model.act(&Action::Click("\u{F053} Back".into())).expect("Back").state, "storage.name");
        // entered again, with what the visit before typed still in the variable: the screen is empty
        let (mut model, _) = vm_of("storage.media");
        model.set("seed name", Var::Str("first".into()));
        model.act(&Action::Click("Internal flash".into())).expect("the medium, again");
        assert_eq!((model.state.as_str(), areas_of(&model)[0].0.as_str()), ("storage.name", ""));
        // and entered by the row of the storage on flash
        let (mut model, _) = vm_of("storage.flash");
        model.set("mnemonic_loaded", Var::Bool(true));
        model.set("keystore.storage_button", Var::Str("Flash storage".into()));
        model.set("seed name", Var::Str("Earlier".into()));
        model.act(&Action::Click("Save key".into())).expect("the row of the storage on flash");
        assert_eq!((model.state.as_str(), model.str_var("seed name").as_str()), ("storage.name", ""));
    }

    /// The keypad of the derivation screen, the 16 keys of the legacy (`PATH_CHARSET`,
    /// src/gui/screens/input.py:316-337), draws in 4 columns over the 480x400 box of its
    /// button map, the LVGL symbols as the standard glyphs of the same meaning.
    #[test]
    fn the_derivation_keypad_draws_in_four_columns() {
        let (model, vm) = vm_of("derivation.input");
        assert_eq!(vm.template, "derivation_input");
        assert_eq!(vm.keys.len(), 16);
        let boxes: Vec<(i64, i64, i64, i64)> = vm.keys.iter().map(|k| (k.x, k.y, k.w, k.h)).collect();
        assert_eq!(&boxes[..4], &[(0, 400, 120, 100), (120, 400, 120, 100), (240, 400, 120, 100), (360, 400, 120, 100)]);
        assert_eq!(&boxes[12..], &[(0, 700, 120, 100), (120, 700, 120, 100), (240, 700, 120, 100), (360, 700, 120, 100)]);
        assert_eq!(
            vm.keys.iter().map(|k| k.text.as_str()).collect::<Vec<_>>(),
            ["1", "2", "3", "\u{2190}", "4", "5", "6", "h", "7", "8", "9", "/", "Back", "0", "\u{2715}", "\u{2713}"]
        );
        assert_eq!(model.state, "derivation.input");
    }

    #[test]
    fn pin_screen_masked_area_and_shuffled_keypad() {
        let (mut model, vm) = vm_of("pin.setup.choose");
        assert_eq!(vm.template, "pin");
        // title and note of the state; a PIN screen has no network bar
        assert_eq!(vm.labels.iter().map(|l| l.text.as_str()).collect::<Vec<_>>(), ["Choose your PIN code", "Remember these words,they will stay the same on this device."]);
        assert_eq!((vm.topbar.as_str(), vm.background.as_str()), ("#192432", "#192432"));
        // the PIN text area starts empty in roboto_28 (31 px box); every digit typed is one bullet
        assert_eq!(vm.areas.len(), 1);
        assert!(vm.areas[0].masked);
        assert_eq!((vm.areas[0].x, vm.areas[0].y, vm.areas[0].w, vm.areas[0].h, vm.areas[0].size, vm.areas[0].spacing, vm.areas[0].text.as_str()), (20, 109, 440, 31, 28, 15, ""));
        assert_eq!(model.typed(), "");
        model.act(&Action::Digits("1234".into())).expect("digits on the PIN screen");
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        assert_eq!((model.state.as_str(), vm.areas[0].text.as_str()), ("pin.setup.choose", "\u{25cf}\u{25cf}\u{25cf}\u{25cf}"));
        // the screen shows dots; the model still has the digits
        assert_eq!(model.typed(), "1234");
        // the clear key starts the entry over and the screen stays
        model.act(&Action::Key("\u{F00D}".into())).expect("clear key of the PIN keypad");
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        assert_eq!((model.state.as_str(), vm.areas[0].text.as_str()), ("pin.setup.choose", ""));
        assert_eq!(model.typed(), "");
        // the keypad: 3 columns over the 480x480 map = 12 cells of 160x120 holding the ten digits,
        // the clear key and a blank; the digits sit in a new order on every showing, so the set is asserted
        assert_eq!(vm.keys.len(), 12);
        let boxes: Vec<(i64, i64, i64, i64)> = vm.keys.iter().map(|k| (k.x, k.y, k.w, k.h)).collect();
        assert_eq!(&boxes[..3], &[(0, 220, 160, 120), (160, 220, 160, 120), (320, 220, 160, 120)]);
        assert_eq!(&boxes[9..], &[(0, 580, 160, 120), (160, 580, 160, 120), (320, 580, 160, 120)]);
        let mut keys: Vec<&str> = vm.keys.iter().map(|k| k.key.as_str()).collect();
        keys.sort();
        assert_eq!(keys, ["", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "\u{F00D}"]);
        // the clear key and the blank cell keep their cells (row 4, first and last); the digit between
        // them is one of the ten
        assert_eq!((vm.keys[9].key.as_str(), vm.keys[11].key.as_str(), vm.keys[11].text.as_str()), ("\u{F00D}", "", ""));
        assert!(vm.keys[10].key.chars().all(|c| c.is_ascii_digit()));
        assert_eq!(vm.keys[9].text, "\u{2715}");
        // Next fills the button box of the template
        assert_eq!(vm.buttons.iter().map(|b| (b.x, b.y, b.w, b.text.as_str())).collect::<Vec<_>>(), [(20, 700, 440, "Next")]);
    }

    #[test]
    fn pin_screen_with_cancel_shows_the_button_pair() {
        let (mut model, _) = vm_of("settings.device");
        model.act(&Action::Click("Change PIN code".into())).expect("Change PIN code row");
        assert_eq!(model.state, "pin.change.old");
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        // Cancel takes its box on the left, Next shrinks to the right half of the pair, whatever
        // the order the firmware creates them in: the row lists them as they stand
        assert_eq!(model.snapshot().buttons.iter().map(|b| plain(&b.text)).collect::<Vec<_>>(), ["Cancel", "Next"]);
        assert_eq!(vm.buttons.iter().map(|b| (b.x, b.y, b.w, b.h, b.text.as_str())).collect::<Vec<_>>(),
                   [(250, 700, 210, 70, "Next"), (20, 700, 210, 70, "Cancel")]);
    }

    /// The k-th box on the screen is counted among the boxes as they stand, whatever order
    /// the template met them in: top to bottom, then left to right, and the creation order
    /// on one spot.
    #[test]
    fn the_kth_box_is_counted_as_the_boxes_stand() {
        // met: bottom right, top left, top right, bottom left
        let places: [Place; 4] = [(700, 250, 0), (20, 20, 1), (20, 250, 2), (700, 20, 3)];
        assert_eq!((0..4).map(|k| kth_place(&places, k)).collect::<Vec<_>>(), [Some(1), Some(2), Some(3), Some(0)]);
        // two boxes on one spot: the one created first stands first
        assert_eq!((0..2).map(|k| kth_place(&[(20, 20, 7), (20, 20, 2)], k)).collect::<Vec<_>>(), [Some(2), Some(7)]);
        // nothing beyond the last box
        assert_eq!(kth_place(&places, 4), None);
        assert_eq!(kth_place(&[], 0), None);
    }

    /// A section title is uppercased as the legacy's MicroPython does, for ASCII only
    /// (`text.upper()` of `src/gui/screens/menu.py`; on its simulator `é` stays as it is):
    /// the labels of the state and of the view model say the same.
    #[test]
    fn a_section_title_is_uppercased_for_ascii_only() {
        let mut spec = Spec::load();
        let menu = spec.menus.get_mut("bip85.menu").expect("the menu of BIP-85");
        let titled = menu.items.iter_mut().find(|it| it.section.is_some()).expect("a section");
        assert_eq!(titled.section.as_deref(), Some("Mnemonics"));
        titled.section = Some("clés WIF".to_string());
        let model = Model::new(spec, "bip85.menu", BTreeMap::new());
        let state = model.spec.states["bip85.menu"].clone();
        assert_eq!(model.labels_of(&state)[0], "CLéS WIF");
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        assert!(vm.labels.iter().any(|label| label.text == "CLéS WIF"), "{:?}", vm.labels);
    }

    #[test]
    fn a_submitted_pin_does_not_stay_in_the_entry() {
        let (mut model, _) = vm_of("pin.setup.choose");
        model.act(&Action::Digits("1234".into())).expect("digits on the PIN screen");
        model.act(&Action::Pin("1234".into())).expect("pin row of pin.setup.choose");
        assert_eq!(model.state, "pin.setup.confirm");
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        assert_eq!(vm.areas[0].text, "");
        assert_eq!(model.str_var("pin_input"), "");
    }

    #[test]
    fn shuffle_keys_keeps_the_keys_and_follows_the_seed() {
        let keys: Vec<String> = ('0'..='9').map(|d| d.to_string()).collect();
        let a = shuffle_keys(&keys, 1);
        let b = shuffle_keys(&keys, 2);
        let mut sorted = a.clone();
        sorted.sort();
        assert_eq!(sorted, keys);
        assert_eq!(shuffle_keys(&keys, 1), a);
        assert_ne!(a, b);
        assert_ne!(a, keys);
    }

    /// A clock that always says the same time.
    struct FixedClock(u64);

    impl Clock for FixedClock {
        fn now_ns(&mut self) -> u64 {
            self.0
        }
    }

    #[test]
    fn the_keypad_order_comes_from_the_clock_of_the_model() {
        // two models with the same clock show the keypad in the same order; another clock
        // value gives another order; and every key is still on the screen
        let order = |clock: u64| {
            let mut model = Model::with_clock(Spec::load(), "pin.setup.choose", BTreeMap::new(), Box::new(FixedClock(clock)));
            model.act(&Action::Key("\u{F00D}".into())).expect("clear key of the PIN keypad");
            model.pad.clone()
        };
        let (a, b, c) = (order(7), order(7), order(8));
        assert_eq!(a, b);
        assert_ne!(a, c);
        let mut sorted = a.clone();
        sorted.sort();
        assert_eq!(sorted, ["", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "\u{F00D}"]);
    }

    #[test]
    fn the_model_can_be_shared_between_threads() {
        // the simulator keeps one model behind a mutex shared by its threads, so the injected
        // clock has to be `Send` too (`Clock: Send`)
        fn requires_send<T: Send>(_: &T) {}
        let model = Model::new(Spec::load(), "boot", BTreeMap::new());
        requires_send(&model);
        let model = Model::with_clock(Spec::load(), "boot", BTreeMap::new(), Box::new(FixedClock(1)));
        requires_send(&model);
    }

    /// A deterministic byte source for tests: yields bytes from `bytes` in order, records how many
    /// bytes were requested, and returns `false` once exhausted.
    struct FixedRandom {
        bytes: Vec<u8>,
        pos: usize,
        asked: std::sync::Arc<std::sync::atomic::AtomicUsize>,
    }

    impl FixedRandom {
        fn new(bytes: &[u8]) -> (Self, std::sync::Arc<std::sync::atomic::AtomicUsize>) {
            let asked = std::sync::Arc::new(std::sync::atomic::AtomicUsize::new(0));
            (
                Self {
                    bytes: bytes.to_vec(),
                    pos: 0,
                    asked: std::sync::Arc::clone(&asked),
                },
                asked,
            )
        }
    }

    impl RandomBytes for FixedRandom {
        fn fill(&mut self, out: &mut [u8]) -> bool {
            self.asked
                .fetch_add(out.len(), std::sync::atomic::Ordering::Relaxed);
            if self.pos + out.len() > self.bytes.len() {
                return false;
            }
            out.copy_from_slice(&self.bytes[self.pos..self.pos + out.len()]);
            self.pos += out.len();
            true
        }
    }

    /// A random source that always returns `false`.
    struct FailingRandom;

    impl RandomBytes for FailingRandom {
        fn fill(&mut self, _out: &mut [u8]) -> bool {
            false
        }
    }

    /// A random source that always returns `0xff` (rejected on `n = 10`, where `limit = 250`).
    struct StuckRandom;

    impl RandomBytes for StuckRandom {
        fn fill(&mut self, out: &mut [u8]) -> bool {
            out.fill(0xff);
            true
        }
    }

    fn model_with_random(
        start: &str,
        vars: BTreeMap<String, Var>,
        clock: u64,
        random: Box<dyn RandomBytes>,
    ) -> Model {
        let spec = Spec::load();
        let crypto = Box::new(VectorCrypto::new(&spec));
        Model::with_random_bytes(
            spec,
            start,
            vars,
            Box::new(FixedClock(clock)),
            crypto,
            Box::new(MemoryCard::new()),
            random,
        )
    }

    #[test]
    fn shuffle_keys_from_bytes_matches_hand_computed_order_and_rejects_tail_bytes() {
        let digits: Vec<String> = ["3", "7", "1", "9", "0", "5", "2", "8", "6", "4"]
            .iter()
            .map(|s| (*s).to_string())
            .collect();
        // Hand-computed from ["0".."9"] (and checked against the legacy simulator on input.py:229-236):
        //   13 % 10 = 3 -> "3"
        //   27 %  9 = 0 -> "0"
        //   41 %  8 = 1 -> "2"
        //   55 %  7 = 6 -> "9"
        //   69 %  6 = 3 -> "6"
        //   83 %  5 = 3 -> "7"
        //   97 %  4 = 1 -> "4"
        //  111 %  3 = 0 -> "1"
        //  125 %  2 = 1 -> "8"
        //  remaining    -> "5"
        let (mut in_range, asked) = FixedRandom::new(&[13, 27, 41, 55, 69, 83, 97, 111, 125]);
        let rolled = shuffle_keys_from_bytes(&digits, &mut in_range).expect("in-range bytes");
        assert_eq!(rolled, ["3", "0", "2", "9", "6", "7", "4", "1", "8", "5"]);
        assert_eq!(asked.load(std::sync::atomic::Ordering::Relaxed), 9);

        // Tail bytes at or above `256 - (256 % n)` are rejected:
        //   250 rejected for n = 10 (limit 250) -> takes 13
        //   252 rejected for n =  9 (limit 252) -> takes 27
        //   255 rejected for n =  7 (limit 252) -> takes 55
        let (mut with_tail, asked_tail) =
            FixedRandom::new(&[250, 13, 252, 27, 41, 255, 55, 69, 83, 97, 111, 125]);
        let rolled_tail =
            shuffle_keys_from_bytes(&digits, &mut with_tail).expect("tail bytes rejected");
        assert_eq!(
            rolled_tail,
            ["3", "0", "2", "9", "6", "7", "4", "1", "8", "5"]
        );
        assert_eq!(asked_tail.load(std::sync::atomic::Ordering::Relaxed), 12);

        // A stuck source terminates cleanly instead of looping forever.
        let mut stuck = StuckRandom;
        assert_eq!(shuffle_keys_from_bytes(&digits, &mut stuck), None);
    }

    #[test]
    fn the_keypad_order_comes_from_the_random_source_and_not_the_clock() {
        fn requires_send<T: Send>(_: &T) {}
        let seq = [13, 27, 41, 55, 69, 83, 97, 111, 125];
        let expected = [
            "3", "0", "2", "9", "6", "7", "4", "1", "8", "\u{F00D}", "5", "",
        ];

        let (src_a, _) = FixedRandom::new(&seq);
        let model_a = model_with_random("pin.setup.choose", BTreeMap::new(), 7, Box::new(src_a));
        requires_send(&model_a);

        let (src_b, _) = FixedRandom::new(&seq);
        let model_b = model_with_random(
            "pin.setup.choose",
            BTreeMap::new(),
            999_999,
            Box::new(src_b),
        );

        assert_eq!(model_a.pad, expected);
        assert_eq!(model_b.pad, expected);
        // Clear key and blank stay in cells 9 and 11; the tenth digit sits behind clear at cell 10.
        assert_eq!(model_a.pad[9], "\u{F00D}");
        assert_eq!(model_a.pad[10], "5");
        assert_eq!(model_a.pad[11], "");
        // Every digit 0..=9 appears once, including the tenth digit behind the clear key.
        let mut digits: Vec<&str> = model_a
            .pad
            .iter()
            .map(String::as_str)
            .filter(|k| !k.is_empty() && k.chars().all(|c| c.is_ascii_digit()))
            .collect();
        digits.sort();
        assert_eq!(digits, ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]);
        // The view model renders the exact same key order.
        let vm = snapshot_widgets(&model_a.spec, &model_a, &model_a.snapshot());
        let vm_keys: Vec<&str> = vm.keys.iter().map(|k| k.key.as_str()).collect();
        assert_eq!(vm_keys, expected);
    }

    #[test]
    fn a_failing_random_source_falls_back_to_the_clock_order() {
        let mut no_source = Model::with_clock(
            Spec::load(),
            "pin.setup.choose",
            BTreeMap::new(),
            Box::new(FixedClock(7)),
        );
        let mut failing = model_with_random(
            "pin.setup.choose",
            BTreeMap::new(),
            7,
            Box::new(FailingRandom),
        );
        let (partial_src, _) = FixedRandom::new(&[13, 27, 41, 55]);
        let partial = model_with_random(
            "pin.setup.choose",
            BTreeMap::new(),
            7,
            Box::new(partial_src),
        );
        let stuck = model_with_random(
            "pin.setup.choose",
            BTreeMap::new(),
            7,
            Box::new(StuckRandom),
        );

        assert_eq!(failing.pad, no_source.pad);
        assert_eq!(partial.pad, no_source.pad);
        assert_eq!(stuck.pad, no_source.pad);

        // On a second showing of the PIN keypad, a failing source still matches the clock order.
        no_source
            .act(&Action::Pin("1234".into()))
            .expect("pin row on no_source");
        failing
            .act(&Action::Pin("1234".into()))
            .expect("pin row on failing");
        assert_eq!(failing.state, "pin.setup.confirm");
        assert_eq!(failing.pad, no_source.pad);
    }

    #[test]
    fn the_random_source_is_asked_again_at_every_showing_of_the_pad() {
        let bytes = [
            13, 27, 41, 55, 69, 83, 97, 111, 125, // first showing (boot -> pin.setup.choose)
            0, 0, 0, 0, 0, 0, 0, 0, 0, // second showing (pin.setup.confirm)
        ];
        let (src, asked) = FixedRandom::new(&bytes);
        let mut vars = BTreeMap::new();
        vars.insert("pin_set".to_string(), Var::Bool(false));
        vars.insert("first_boot".to_string(), Var::Bool(true));
        let mut model = model_with_random("boot", vars, 42, Box::new(src));

        assert_eq!(model.state, "pin.setup.choose");
        let first_expected = [
            "3", "0", "2", "9", "6", "7", "4", "1", "8", "\u{F00D}", "5", "",
        ];
        assert_eq!(model.pad, first_expected);
        assert_eq!(asked.load(std::sync::atomic::Ordering::Relaxed), 9);

        // Clearing the entry stays on the same showing and does not re-ask the source.
        model
            .act(&Action::Key("\u{F00D}".into()))
            .expect("clear key");
        assert_eq!(model.pad, first_expected);
        assert_eq!(asked.load(std::sync::atomic::Ordering::Relaxed), 9);

        // Moving to the confirmation screen shows the pad again and draws fresh bytes.
        model
            .act(&Action::Pin("1234".into()))
            .expect("advance to pin.setup.confirm");
        assert_eq!(model.state, "pin.setup.confirm");
        let second_expected = [
            "0", "1", "2", "3", "4", "5", "6", "7", "8", "\u{F00D}", "9", "",
        ];
        assert_eq!(model.pad, second_expected);
        assert_ne!(first_expected, second_expected);
        assert_eq!(asked.load(std::sync::atomic::Ordering::Relaxed), 18);
    }

    #[test]
    fn switch_without_toggle_row_is_off_and_untappable() {
        let (_, vm) = vm_of("wallet.confirm");
        assert_eq!(vm.switches.len(), 1);
        assert_eq!((vm.switches[0].on, vm.switches[0].action.as_str()), (false, ""));
    }

    /// The line of the policy the spec records for the wallet the test mnemonic makes
    /// (`test_mnemonic["wallet policy"]`): once a key came, the recorded answers say it of the
    /// default wallet and give no address, so the screen of an address carries it as its
    /// label, as the legacy's does (`add_label(wallet.policy)`, src/apps/wallets/screens.py:
    /// 27). A wallet the device does not have is refused, as the wallet of a key refuses it:
    /// nothing is said of it, so that a model asking at the wrong place cannot pass for one
    /// asking at the screen (#179).
    #[test]
    fn the_recorded_answers_say_the_policy_the_spec_records() {
        let spec = Spec::load();
        let said = spec.test_mnemonic["wallet policy"]["value"]
            .as_str()
            .expect("the policy is recorded")
            .to_string();
        assert_eq!(said, "Native Segwit, single key");
        let mut crypto = VectorCrypto::new(&spec);
        assert_eq!(crypto.wallet_address("Default", 0, 0, "regtest"), Err(String::from("error: Wallet not found")));
        crypto.load_mnemonic("").expect("every way a key comes is taken");
        let shown = crypto
            .wallet_address("Default", 0, 0, "regtest")
            .expect("nothing is refused")
            .expect("the policy is said");
        assert_eq!((shown.policy.as_str(), shown.address.as_str()), (said.as_str(), ""));
        assert_eq!(crypto.wallet_address("Savings", 0, 0, "regtest"), Err(String::from("error: Wallet not found")));
        crypto.rename_wallet("Default", "Savings");
        let said_by = |crypto: &VectorCrypto, wallet: &str| crypto.wallet_address(wallet, 0, 0, "regtest").map(|shown| shown.map(|shown| shown.policy));
        assert_eq!(said_by(&crypto, "Savings"), Ok(Some(said.clone())));
        crypto.unload();
        assert_eq!(said_by(&crypto, "Savings"), Err(String::from("error: Wallet not found")));
        let vars = BTreeMap::from([
            ("network".to_string(), Var::Str("regtest".into())),
            ("wallets".to_string(), Var::List(vec!["Default".to_string()])),
        ]);
        let mut model = Model::new(Spec::load(), "wallets.list", vars);
        model.crypto.load_mnemonic("").expect("a key came");
        let shown = model.act(&Action::Click("Default".into())).expect("the wallet");
        assert_eq!(shown.state, "wallet.address");
        assert_eq!(shown.labels, [said]);
    }

    /// The stories of a wallet's address that were written by hand expect the line of the
    /// policy on every screen of an address they reach (#179): the expectation is what makes a
    /// model that stops asking the wallet fail there, where before only the count of stand-ins
    /// saw it. The stories the crawler recorded are not among them yet: a line in a file the
    /// crawler writes again is the owner's to allow.
    #[test]
    fn the_stories_of_an_address_expect_the_line_of_the_policy() {
        let spec = Spec::load();
        let policy = spec.test_mnemonic["wallet policy"]["value"].as_str().expect("the policy is recorded");
        let mut expected = 0;
        for story in spec.stories.iter().filter(|s| {
            matches!(s.id.as_str(), "wallets.browse_default" | "wallets.rename" | "divergence.wallet_address_after_info")
        }) {
            for step in &story.steps {
                let screen = step.get("expect").and_then(|e| e.get("screen")).and_then(|s| s.as_str());
                if screen == Some("wallet_address") {
                    assert_eq!(step["expect"]["message"].as_str(), Some(policy), "{} on its screen of an address", story.id);
                    expected += 1;
                }
            }
        }
        assert_eq!(expected, 10);
    }

    /// The forms of the key of the test mnemonic on the screen of Single key, as the legacy
    /// simulator showed them (#199): the canonical key, its SLIP-132 form, and the origin.
    fn xpub_forms() -> (String, String, String) {
        let spec = Spec::load();
        let shown = &spec.test_mnemonic["xpub screens"]["regtest/m/84h/1h/0h"];
        let text = |key: &str| shown[key].as_str().expect("the recorded forms").to_string();
        (text("canonical"), text("slip132"), text("origin"))
    }

    /// The screen of a master public key of Single key, as the legacy opens it
    /// (src/apps/xpubs/screens.py:8-54): the title, under the code the caption that is also
    /// the code (the origin before the key in its SLIP-132 form), the two captions of the
    /// switches, both switches on, and the three buttons.
    #[test]
    fn xpub_screen_qr_switches_and_captions() {
        let (_canonical, slip132, origin) = xpub_forms();
        let vars = BTreeMap::from([("network".to_string(), Var::Str("regtest".into()))]);
        let mut model = Model::new(Spec::load(), "xpubs.menu", vars);
        let shown = model.act(&Action::Click("Single key".into())).expect("Single key");
        assert_eq!(shown.state, "xpub.show");
        assert_eq!(shown.message, format!("{origin}{slip132}"));
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        assert_eq!(vm.template, "xpub");
        // title, the caption under the code, then the two captions of the switches (left
        // aligned in their boxes, the body font)
        let texts: Vec<(i64, i64, i64, i64, bool, &str)> = vm.labels.iter().map(|l| (l.x, l.y, l.w, l.h, l.center, l.text.as_str())).collect();
        let caption = format!("{origin}{slip132}");
        assert_eq!(texts.len(), 4);
        assert_eq!(texts[0], (20, 20, 440, 31, true, "Your master public key"));
        assert_eq!(texts[1], (20, 420, 440, 48, true, caption.as_str()));
        // the caption has no space to break at: it wraps anywhere, like lv.label breaks a word longer than its line
        assert_eq!((vm.labels[1].wrap, vm.labels[1].char_wrap), (true, true));
        // the captions run from their box up to their switch (370), so the 22 px text is not elided
        assert_eq!(&texts[2..], &[(40, 500, 330, 24, false, "Show derivation path"), (40, 560, 330, 24, false, "Use SLIP-132")]);
        // two switches in their spec boxes, both on as the legacy opens the screen, and a tap on
        // each sends its caption
        let switches: Vec<(i64, i64, i64, i64, bool, &str)> = vm.switches.iter().map(|s| (s.x, s.y, s.w, s.h, s.on, s.action.as_str())).collect();
        assert_eq!(switches, [(370, 497, 60, 30, true, "Show derivation path"), (370, 557, 60, 30, true, "Use SLIP-132")]);
        // one code of the caption in the 320 px box the legacy passes (qr_width=320): 131 bytes
        // need version 8 (49 modules), with the quiet zone 57 modules of 5 px = 285 px, centred
        assert_eq!(vm.qrs.len(), 1);
        let qr = &vm.qrs[0];
        assert_eq!((qr.x, qr.y, qr.w, qr.h), (80, 80, 320, 320));
        assert_eq!(qr.text, caption);
        assert_eq!(qr.payload, caption.as_bytes());
        assert_eq!((qr.n, qr.modules.len(), qr.zoom, qr.quiet, qr.mx, qr.my, qr.ms), (49, 2401, 5, 4, 97, 97, 285));
        // the three buttons of the state fill the three button boxes of the template
        let buttons: Vec<(i64, i64, i64, i64, &str)> = vm.buttons.iter().map(|b| (b.x, b.y, b.w, b.h, b.text.as_str())).collect();
        assert_eq!(buttons, [(20, 610, 210, 70, "Save to SD"), (250, 610, 210, 70, "Create wallet"), (20, 700, 440, 70, "Close")]);
        // the origin and the form follow the derivation the user chose: Show more keys > Single
        // Nested Segwit is m/49h/1h/0h, where the legacy showed the key in the form of a nested
        // account (the recorded answers hold what the spec records for that derivation too)
        let (nested, _) = xpub_at("Show more keys", "Single Nested Segwit\nm/49h/1h/0h");
        assert_eq!(nested.snapshot().message, "[73c5da0a/49h/1h/0h]upub5EFU65HtV5TeiSHmZZm7FUffBGy8UKeqp7vw43jYbvZPpoVsgU93oac7Wk3u6moKegAEWtGNF8DehrnHtv21XXEMYRUocHqguyjknFHYfgY");
    }

    /// The rows of the flows that open the screen of a master public key with the forms of a key
    /// hold the same three forms as the test mnemonic of the spec (`test_mnemonic["xpub screens"]`),
    /// which the recorded answers read: the same legacy text in two places, held equal here.
    #[test]
    fn the_forms_of_the_key_of_the_stories_are_the_same_in_the_flows_and_in_the_test_mnemonic() {
        let spec = Spec::load();
        let screens = spec.test_mnemonic["xpub screens"].as_object().expect("the xpub screens of the test mnemonic");
        let mut held = BTreeMap::new();
        for t in spec.transitions.iter().filter(|t| t.to.as_deref() == Some("xpub.show")) {
            let text = |key: &str| t.set.iter().find(|op| op["op"] == "set" && op["key"] == key).and_then(|op| op["value"].as_str()).unwrap_or_default().to_string();
            let origin = text("xpub.origin");
            if origin.is_empty() {
                continue;
            }
            held.insert(origin, (text("xpub.canonical"), text("xpub.slip132")));
        }
        assert_eq!(held.len(), screens.len() - 1, "every derivation of the test mnemonic has its row: {held:?}");
        for (where_, forms) in screens.iter().filter(|(where_, _)| !where_.starts_with('$')) {
            let text = |key: &str| forms[key].as_str().expect("a text").to_string();
            assert_eq!(held.get(&text("origin")), Some(&(text("canonical"), text("slip132"))), "{where_}");
        }
    }

    /// The model on the screen of a master public key, reached through the menu.
    fn xpub_at(entry: &str, key: &str) -> (Model, ScreenWidgets) {
        let vars = BTreeMap::from([("network".to_string(), Var::Str("regtest".into()))]);
        let mut model = Model::new(Spec::load(), "xpubs.menu", vars);
        if entry == "Show more keys" {
            model.act(&Action::Click(entry.into())).expect("Show more keys");
        }
        model.act(&Action::Click(key.into())).expect("the key");
        assert_eq!(model.state, "xpub.show");
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        (model, vm)
    }

    /// The four positions of the two switches of the screen of a master public key, as the
    /// legacy's simulator showed them (#199, a finger on each switch; `toggle_event`,
    /// src/apps/xpubs/screens.py:66-73): the caption and the code say the same thing at each,
    /// the screen stays, and each switch stands where its caption's last tap put it.
    #[test]
    fn xpub_screen_four_positions_of_the_switches() {
        let (canonical, slip132, origin) = xpub_forms();
        let (mut model, vm) = xpub_at("", "Single key");
        // (what the caption says, what the code holds, where the switches stand)
        let shown = |model: &Model| {
            let snap = model.snapshot();
            let vm = snapshot_widgets(&model.spec, model, &snap);
            assert_eq!(model.state, "xpub.show", "the screen stays");
            assert_eq!(snap.message, vm.qrs[0].text, "the caption and the code say the same thing");
            let switches: Vec<(bool, String)> = vm.switches.iter().map(|s| (s.on, s.action.clone())).collect();
            (snap.message, vm.qrs[0].payload.clone(), switches)
        };
        let both = || vec![(true, "Show derivation path".to_string()), (true, "Use SLIP-132".to_string())];
        let path_only = || vec![(true, "Show derivation path".to_string()), (false, "Use SLIP-132".to_string())];
        let slip_only = || vec![(false, "Show derivation path".to_string()), (true, "Use SLIP-132".to_string())];
        // both on, as the legacy opens the screen
        let (text, payload, switches) = shown(&model);
        assert_eq!((text.as_str(), payload, switches), (format!("{origin}{slip132}").as_str(), format!("{origin}{slip132}").into_bytes(), both()));
        // "Use SLIP-132" off: the canonical key under the origin
        model.act(&Action::Click("Use SLIP-132".into())).expect("the switch of SLIP-132");
        let (text, payload, switches) = shown(&model);
        assert_eq!((text.as_str(), payload, switches), (format!("{origin}{canonical}").as_str(), format!("{origin}{canonical}").into_bytes(), path_only()));
        // "Show derivation path" off too: the canonical key alone
        model.act(&Action::Click("Show derivation path".into())).expect("the switch of the path");
        let (text, payload, switches) = shown(&model);
        let none = || vec![(false, "Show derivation path".to_string()), (false, "Use SLIP-132".to_string())];
        assert_eq!((text.as_str(), payload, switches), (canonical.as_str(), canonical.clone().into_bytes(), none()));
        // "Use SLIP-132" on again: the key in its SLIP-132 form alone
        model.act(&Action::Click("Use SLIP-132".into())).expect("the switch of SLIP-132");
        let (text, payload, switches) = shown(&model);
        assert_eq!((text.as_str(), payload, switches), (slip132.as_str(), slip132.clone().into_bytes(), slip_only()));
        // "Show derivation path" on again: the screen is as it opened
        model.act(&Action::Click("Show derivation path".into())).expect("the switch of the path");
        assert_eq!(shown(&model).0, format!("{origin}{slip132}"));
        assert_eq!(vm.qrs[0].modules, snapshot_widgets(&model.spec, &model, &model.snapshot()).qrs[0].modules, "the code of the first position, module for module");
        // nothing of the switches is kept for the next visit: the screen opens with both on
        model.act(&Action::Click("Use SLIP-132".into())).expect("the switch of SLIP-132");
        model.act(&Action::Click("Close".into())).expect("Close");
        model.act(&Action::Click("Single key".into())).expect("Single key, again");
        assert_eq!(model.snapshot().message, format!("{origin}{slip132}"));
    }

    /// Where the path has no SLIP-132 form the screen has no switch for it, as the legacy's
    /// (`if slip132 is not None`, src/apps/xpubs/screens.py:38-44): on Single Taproot only the
    /// switch of the path is drawn, and a click on "Use SLIP-132" is refused.
    #[test]
    fn xpub_screen_without_a_slip132_form_has_no_switch_for_it() {
        let (mut model, vm) = xpub_at("Show more keys", "Single Taproot\nm/86h/1h/0h");
        let switches: Vec<(bool, &str)> = vm.switches.iter().map(|s| (s.on, s.action.as_str())).collect();
        assert_eq!(switches, [(true, "Show derivation path")]);
        let texts: Vec<&str> = vm.labels.iter().map(|l| l.text.as_str()).collect();
        assert_eq!(texts, ["Your master public key", "[73c5da0a/86h/1h/0h]tpubDDfvzhdVV4unsoKt5aE6dcsNsfeWbTgmLZPi8LQDYU2xixrYemMfWJ3BaVneH3u7DBQePdTwhpybaKRU95pi6PMUtLPBJLVQRpzEnjfjZzX", "Show derivation path"]);
        let line = "no transition for \"click\" in state \"xpub.show\"";
        assert_eq!(model.act(&Action::Click("Use SLIP-132".into())), Err(line.into()));
        // the switch of the path turns all the same: the key alone
        let shown = model.act(&Action::Click("Show derivation path".into())).expect("the switch of the path");
        assert_eq!(shown.message, "tpubDDfvzhdVV4unsoKt5aE6dcsNsfeWbTgmLZPi8LQDYU2xixrYemMfWJ3BaVneH3u7DBQePdTwhpybaKRU95pi6PMUtLPBJLVQRpzEnjfjZzX");
    }

    /// The code and the caption of the screen of a master public key follow the forms the
    /// wallet answers, not the recorded ones: another key's forms are shown as they are
    /// given, and a wallet that refuses the derivation leaves no key.
    #[test]
    fn xpub_screen_code_follows_the_key_of_the_model() {
        struct Forms(Option<ShownXpub>);
        impl Crypto for Forms {
            fn answer(&self, _command: &str, _args: &str, _network: &str) -> Result<String, String> {
                Ok(String::new())
            }
            fn sign_message(&self, _request: &str, _network: &str) -> Result<String, String> {
                Ok(String::new())
            }
            fn show_message(&self, _request: &str, _network: &str) -> Result<ShownMessage, String> {
                Err("refused".into())
            }
            fn wallet_address(&self, _wallet: &str, _index: u32, _branch: u32, _network: &str) -> Result<Option<ShownAddress>, String> {
                Ok(None)
            }
            fn show_address(&self, _command: &str, _args: &str, _network: &str) -> Result<Option<ShownAddress>, String> {
                Ok(None)
            }
            fn slip77(&self) -> Result<String, String> {
                Err("refused".into())
            }
            fn check_wallet(&self, _name: &str, _descriptor: &str) -> Result<bool, String> {
                Ok(false)
            }
            fn add_wallet(&mut self, _name: &str, _descriptor: &str) -> Result<(), String> {
                Ok(())
            }
            fn rename_wallet(&mut self, _from: &str, _to: &str) {}
            fn remove_wallet(&mut self, _name: &str) {}
            fn generate(&mut self, _words: usize) -> Result<String, String> {
                Ok(String::new())
            }
            fn phrase(&self) -> Result<String, String> {
                Ok(String::new())
            }
            fn load_mnemonic(&mut self, _words: &str) -> Result<(), String> {
                Ok(())
            }
            fn set_passphrase(&mut self, _passphrase: &str) -> Result<bool, String> {
                Ok(false)
            }
            fn mnemonic_is_valid(&self, _words: &str) -> bool {
                true
            }
            fn load_kept(&mut self, _from: &str) -> Result<(), String> {
                Ok(())
            }
            fn unload(&mut self) {}
            fn lock(&mut self) {}
            fn unlock(&mut self) {}
            fn is_locked(&self) -> bool {
                false
            }
            fn review(&mut self, _psbt: &str, _network: &str) -> Result<Review, String> {
                Ok(Review::default())
            }
            fn sign(&mut self, _sighash: Sighash, _confirmed: [u8; 32]) -> Result<String, String> {
                Ok(String::new())
            }
            fn cancel(&mut self) {}
            fn xpub_export(&self, _derivation: &str, _network: &str) -> Result<Option<ShownXpub>, String> {
                self.0.clone().map(Some).ok_or_else(|| "error: Unknown error".into())
            }
        }
        let other = "tpubDCAEGbq3DZjU3xe5kuwhddqa4jQDUMw1bnWEL6RqH2LJVREpCZE9BZNHvzcoBEAKqApr85YWPSuvq9NCrCaTtr7rNWRzmJ2ri4CTqWnTH8Z";
        let vars = BTreeMap::from([("network".to_string(), Var::Str("regtest".into()))]);
        // a wallet that answered the forms of another key: the code is the key in its SLIP-132
        // form under the origin the wallet gave
        let forms = ShownXpub { canonical: other.into(), slip132: String::new(), origin: "[deadbeef/84h/1h/0h]".into() };
        let mut model = Model::with_crypto(Spec::load(), "xpubs.menu", vars.clone(), Box::new(SystemClock), Box::new(Forms(Some(forms))));
        model.act(&Action::Click("Single key".into())).expect("the key");
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        assert_eq!(vm.qrs.len(), 1);
        assert_eq!(vm.qrs[0].text, format!("[deadbeef/84h/1h/0h]{other}"));
        assert_eq!(vm.labels[1].text, format!("[deadbeef/84h/1h/0h]{other}"));
        // a wallet that refuses the derivation: no code, and the caption without a key
        let mut model = Model::with_crypto(Spec::load(), "xpubs.menu", vars, Box::new(SystemClock), Box::new(Forms(None)));
        model.act(&Action::Click("Single key".into())).expect("the key");
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        assert!(vm.qrs.is_empty());
        // the title, and the caption of the switch of the path alone: no form, no switch of SLIP-132
        let texts: Vec<&str> = vm.labels.iter().map(|l| l.text.as_str()).collect();
        assert_eq!(texts, ["Your master public key", "Show derivation path"]);
    }

    /// The mnemonic table of the backup prompt lists the words of the request, in their
    /// order: the words the request set, each one a label of its own.
    #[test]
    fn backup_prompt_lists_the_words_of_the_request() {
        let spec = Spec::load();
        let words = spec.test_vector("phrase").expect("the spec keeps its phrase").to_string();
        let vars = BTreeMap::from([
            ("network".to_string(), Var::Str("regtest".into())),
            ("mnemonic".to_string(), Var::Str(words.clone())),
        ]);
        let model = Model::new(spec, "prompt.backup", vars);
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        let wanted: Vec<&str> = words.split_whitespace().collect();
        let listed: Vec<&str> = vm
            .labels
            .iter()
            .map(|label| label.text.as_str())
            .filter(|text| wanted.contains(text))
            .collect();
        assert_eq!(listed, wanted);
    }

    #[test]
    fn wallet_address_qr_code() {
        let (mut model, _) = vm_of("wallet.address");
        // the placeholder of an address nothing holds is no payload: no code is drawn of it
        assert!(snapshot_widgets(&model.spec, &model, &model.snapshot()).qrs.is_empty());
        model.vars.insert("address".into(), Var::Str("bcrt1qw508d6qejxtdg4y5r3zarvary0c5xw7kygt080".into()));
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        assert_eq!(vm.template, "wallet_address");
        // one code in the box of the qr row (src/apps/wallets/screens.py:22 qr_width=350):
        // the payload of the row, in the white card of the legacy QRCode component with dark modules
        assert_eq!(vm.qrs.len(), 1);
        let qr = &vm.qrs[0];
        assert_eq!((qr.x, qr.y, qr.w, qr.h), (65, 113, 350, 350));
        assert_eq!(qr.text, "bitcoin:bcrt1qw508d6qejxtdg4y5r3zarvary0c5xw7kygt080");
        assert_eq!(qr.payload, qr.text.as_bytes());
        assert_eq!((qr.card.as_str(), qr.module.as_str(), qr.radius), ("#FFFFFF", "#000000", 10));
        // 51 bytes fit version 4 (33 modules); with the quiet zone of 4 that is 41 modules of
        // 8 px = 328 px, centred in the 350 px box
        assert_eq!((qr.n, qr.modules.len()), (33, 1089));
        assert_eq!((qr.zoom, qr.quiet, qr.mx, qr.my, qr.ms), (8, 4, 76, 124, 328));
        // the code changes with the payload: another address is another code in the same box
        let mut model = model;
        model.vars.insert("address".into(), Var::Str("bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk".into()));
        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        assert_eq!(vm.qrs[0].text, "bitcoin:bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk");
        assert_ne!(vm.qrs[0].modules, qr.modules);
        assert_eq!((vm.qrs[0].x, vm.qrs[0].y, vm.qrs[0].w, vm.qrs[0].h), (65, 113, 350, 350));
    }

    #[test]
    fn qr_encoder_draws_the_standard_patterns() {
        // the finder patterns with their separators, and the timing pattern, on every code
        // (the 132-byte mnemonic needs version 8, the version information included)
        for (text, n) in [("a", 21), ("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about", 41)] {
            let code = qr::encode(text.as_bytes());
            assert_eq!(code.len(), n);
            let at = |x: usize, y: usize| code[y][x];
            for (fx, fy) in [(0usize, 0usize), (n - 7, 0), (0, n - 7)] {
                for dy in 0..7 {
                    for dx in 0..7 {
                        // the light ring is the set of modules at distance 2 from the centre
                        let m = (dx as i64 - 3).abs().max((dy as i64 - 3).abs());
                        assert_eq!(at(fx + dx, fy + dy), m != 2, "{text} finder {fx},{fy} +{dx},{dy}");
                    }
                }
            }
            for i in 8..n - 8 {
                assert_eq!(at(6, i), i % 2 == 0);
                assert_eq!(at(i, 6), i % 2 == 0);
            }
        }
        // format information of level M with mask 0 = 101010000010010 (ISO/IEC 18004 Annex C),
        // most significant bit next to the top-left finder
        let code = qr::encode(b"a");
        let mut bits = 0usize;
        for k in (0..15).rev() {
            let b = match k {
                0..=5 => code[k][8],
                6 => code[7][8],
                7 => code[8][8],
                8 => code[8][7],
                _ => code[8][14 - k],
            };
            bits = bits << 1 | b as usize;
        }
        assert_eq!(bits, 0b101010000010010);
        // the dark module and the quiet zone are not part of the code: 25 modules for version 2
        assert!(code[21 - 8][8]);
        // version 1-M of "a" as a whole: the code the zbarimg decoder reads "a" from
        let shown: Vec<String> = qr::encode(b"a").iter().map(|r| r.iter().map(|&b| if b { '#' } else { '.' }).collect()).collect();
        assert_eq!(shown.join("\n"), concat!(
            "#######.....#.#######\n",
            "#.....#.###.#.#.....#\n",
            "#.###.#...##..#.###.#\n",
            "#.###.#..#..#.#.###.#\n",
            "#.###.#.#.#.#.#.###.#\n",
            "#.....#..##.#.#.....#\n",
            "#######.#.#.#.#######\n",
            "...........##........\n",
            "#.#.#.#..#.#....#..#.\n",
            ".##..#.####...#...##.\n",
            "...#.##.#...#...#...#\n",
            "#.......##....#...#..\n",
            "#....##.#...#.#.#.#.#\n",
            "........#..#.#.#.#.##\n",
            "#######....#.###.####\n",
            "#.....#..#.###.###...\n",
            "#.###.#.#..#.###.##.#\n",
            "#.###.#.......#...##.\n",
            "#.###.#.#...#...#...#\n",
            "#.....#..##...#...##.\n",
            "#######.##..#.#.#.###\n",
        ).trim_end());
        // what version 10 holds at level M, 213 bytes in 57 modules; 214 bytes make version 11
        assert_eq!(qr::encode("a".repeat(213).as_bytes()).len(), 57);
        assert_eq!(qr::encode("a".repeat(214).as_bytes()).len(), 61);
    }

    /// What the user confirmed has to be the review, shown: where a page of the review is on
    /// the screen as anything but a list, the confirmation names nothing, and nothing is
    /// signed (`Model::confirmation_given` says so of a page that is not there, as of a page
    /// that is another one).
    #[test]
    fn nothing_is_signed_where_a_page_of_the_review_is_not_a_list() {
        let confirm = Action::Click("Confirm".into());
        for (page, what) in [("page lines", Var::Str(String::new())), ("page lines", Var::Bool(false)), ("page2 lines", Var::Bool(false)), ("page2 lines", Var::Int(7))] {
            let (mut model, asked) = over("sign psbt-a");
            model.set(page, what.clone());
            assert_eq!(model.confirmation_given("tx.confirm", &confirm), None, "{page} = {what:?}: no page of the review is on the screen");
            model.act(&confirm).expect("refused");
            assert_eq!(model.host_result.as_deref(), Some(format!("error: {UNCONFIRMED}").as_str()), "{page} = {what:?}");
            assert!(asked.lock().unwrap().is_empty(), "{page} = {what:?}: the wallet is asked for nothing");
        }
    }

    /// Over USB the signature comes back with the PSBT itself: the alert that says the
    /// transaction is signed does not stay up, and the screen the request opened over is back.
    #[test]
    fn a_signature_asked_over_usb_leaves_no_alert_on_the_screen() {
        let (wallet, asked) = Bound::new();
        let mut model = model_with("menu.main", Box::new(wallet));
        model.host("sign psbt-a", Some("Confirm")).expect("signed");
        assert_eq!(*asked.lock().unwrap(), [digest("psbt-a")], "the wallet is asked with the digest the review gave");
        assert_eq!(model.host_result.as_deref(), Some("signed"));
        assert_eq!(model.state, "menu.main", "no alert of the signature stays up");
        assert!(!model.in_host_request);
    }

    /// A signature the user backs out of over USB leaves the device as it was, and the screen
    /// under the request is shown once: nothing is popped a second time.
    #[test]
    fn a_signature_backed_out_of_over_usb_shows_the_screen_under_it_once() {
        let (wallet, asked) = Bound::new();
        let mut model = model_with("menu.main", Box::new(wallet));
        model.host("sign psbt-a", Some("Cancel")).expect("cancelled");
        assert_eq!(model.host_result.as_deref(), Some("error: User cancelled"));
        assert!(asked.lock().unwrap().is_empty(), "the wallet is asked for nothing");
        assert_eq!(model.state, "menu.main");
        assert_eq!(model.trace.iter().map(|s| s.state.clone()).collect::<Vec<_>>(), ["menu.main", "tx.confirm", "menu.main"]);
    }

    /// The label of the device is not touched by a request the user backs out of, a
    /// transaction's included; the label the user backs out of is not the label, and the one
    /// confirmed is.
    #[test]
    fn a_request_backed_out_of_leaves_the_label_of_the_device_alone() {
        let (wallet, _) = Bound::new();
        let mut model = model_with("menu.main", Box::new(wallet));
        model.set("label", Var::Str("Specter of the test".into()));
        model.host("sign psbt-a", Some("Cancel")).expect("cancelled");
        assert_eq!(model.str_var("label"), "Specter of the test", "a signature backed out of touches no label");
        model.host("setlabel New", Some("Cancel")).expect("cancelled");
        assert_eq!((model.str_var("label").as_str(), model.host_result.as_deref()), ("Specter of the test", Some("error: User cancelled")));
        model.host("setlabel Newer", Some("Confirm")).expect("confirmed");
        assert_eq!((model.str_var("label").as_str(), model.host_result.as_deref()), ("Newer", Some("Newer")));
    }

    /// Two values of one kind compare as the operators of that kind say, and another operator
    /// says no; null against null is equal and nothing else; two values of two kinds are
    /// never equal.
    #[test]
    fn a_comparison_of_two_values_of_a_kind_compares_and_no_other_operator_holds() {
        use Val::*;
        for (a, b, op, holds) in [
            (Int(3), Int(3), "==", true),
            (Int(3), Int(4), "==", false),
            (Int(3), Int(4), "!=", true),
            (Int(3), Int(3), "!=", false),
            (Int(3), Int(3), ">=", true),
            (Int(3), Int(4), ">=", false),
            (Int(4), Int(3), ">", true),
            (Int(3), Int(4), "<", true),
            (Int(3), Int(3), "<=", true),
            (Int(4), Int(3), "<=", false),
            (Int(3), Int(4), "<>", false),
            (Int(3), Int(3), "like", false),
            (Str("a".into()), Str("a".into()), "==", true),
            (Str("a".into()), Str("b".into()), "!=", true),
            (Str("a".into()), Str("b".into()), "<", false),
            (Bool(true), Bool(true), "==", true),
            (Bool(true), Bool(false), "!=", true),
            (Bool(true), Bool(true), "!=", false),
            (Bool(false), Bool(false), "==", true),
            (Bool(true), Bool(false), ">", false),
            (Null, Null, "==", true),
            (Null, Null, "!=", false),
            (Null, Int(1), "==", false),
            (Null, Int(1), "!=", true),
            (Null, Str("".into()), "==", false),
            (Int(1), Null, "!=", true),
            (Int(1), Str("1".into()), "==", false),
            (Int(1), Str("1".into()), "!=", true),
            (Int(1), Str("1".into()), "<", false),
        ] {
            assert_eq!(a.cmp(&b, op), holds, "{a:?} {op} {b:?}");
        }
    }

    /// A guard that is neither a list nor `false` holds: what says nothing keeps no row.
    #[test]
    fn a_guard_that_is_no_expression_holds() {
        for said in [J::Null, J::from("page lines"), J::from(3), J::Array(Vec::new())] {
            assert!(eval(&said, &BTreeMap::new(), &BTreeMap::new()), "{said}");
        }
        assert!(!eval(&J::from(false), &BTreeMap::new(), &BTreeMap::new()));
    }

    /// Whole codes, as the zbarimg decoder reads each payload back from it: version 2 (25
    /// modules: the alignment pattern and the remainder modules), version 7 (45: the version
    /// information), version 10 (57: a character count of 16 bits). The encoder writes a code
    /// one way (byte mode, level M, mask 0), so the code of a payload is one.
    #[test]
    fn qr_encoder_draws_whole_codes_of_versions_2_7_and_10() {
        for (payload, code) in [
            ("bitcoin:bcrt1qtest0000000", concat!(
            "#######.....#..#..#######\n",
            "#.....#.###.#####.#.....#\n",
            "#.###.#...##..###.#.###.#\n",
            "#.###.#..##.#..##.#.###.#\n",
            "#.###.#.#.#....#..#.###.#\n",
            "#.....#.....##.##.#.....#\n",
            "#######.#.#.#.#.#.#######\n",
            "...........###.##........\n",
            "#.#.#.#...#..##.#...#..#.\n",
            ".#..##....#####.###.....#\n",
            "#.###.#....##.#.#.#...###\n",
            "#..#...#.#..##.##.##.....\n",
            ".##.###...#####..##......\n",
            ".#.###.#.######.#.#..#.##\n",
            "#..##.#.#..##.#...#..#.##\n",
            ".####..####.##.#.####..##\n",
            "#...###...#####.#####...#\n",
            "........##.#.##.#...#.###\n",
            "#######...#.#.###.#.##.##\n",
            "#.....#..#.#.#..#...#....\n",
            "#.###.#.##...##.#####....\n",
            "#.###.#......##.....###..\n",
            "#.###.#.#.#.#.#.##..###.#\n",
            "#.....#..###.#..#..##..#.\n",
            "#######.#....##.#.##...##\n"
        ).trim_end()),
            ("xpub6HtL5VpeGJWqVRwUj7SywJR8uHf88D7LwyqJqebfo9u2xuC5RFGXN6QrSBXUYEJpMgQhJAehnhQzQVqcbLKdggggggggggggggggggggggg", concat!(
            "#######..##.....##.#####.######..#..#.#######\n",
            "#.....#.#.#####.#.....#....#...##..#..#.....#\n",
            "#.###.#..#.##.#.##..######..##.....#..#.###.#\n",
            "#.###.#.....#...#...#..####...#....##.#.###.#\n",
            "#.###.#.##.#.###...#######.##.##.####.#.###.#\n",
            "#.....#....##.#..#.##...##....#..#....#.....#\n",
            "#######.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#######\n",
            "............##..#..##...#....####............\n",
            "#.#.#.#.....#...#.#.#########.#######...#..#.\n",
            ".#.....#####.#..#..##.##....#..........####.#\n",
            ".##.#.#..#.###.####.#.##...##..#####..###.###\n",
            "#.......#....####...#..###.#...####...####.#.\n",
            "#..#..##..#.#....##...##.#..##.##...#.####...\n",
            "#..###.#.##.####.#..##.#.#..#..##.......#####\n",
            "..#.###..#.#..#.#.#..#####.##..###.###.##.###\n",
            ".#.##....#.#.#.####..#.##......#.#.#.###....#\n",
            ".##...###.....#.####.##.#..###.#####...######\n",
            ".##.##.##...#.#.#......#...##...#..#.........\n",
            "..##.##.#..##.########.###...#.##...##.###.##\n",
            "..###..#.#....###.#....###..#####...#..#...##\n",
            "..#.#####.#.#..####.##############..#####...#\n",
            "#.#.#...#..#.....##.#...##.#....#...#...##..#\n",
            "##.##.#.#......###.##.#.###..#.##..##.#.#.#.#\n",
            "###.#...##..###..####...###.#.###..##...#..##\n",
            "..########.....#.#.######..##..##..#######.##\n",
            "...#.........#.###...#...#.##.......#.#..##.#\n",
            "...#####.####.#.##..#..#.#..#...##..####..###\n",
            ".#.....#...##.###....#.....##..###..###.....#\n",
            "###...##.#.##..##....###.#####.####....#..##.\n",
            "#.#..#..##..#..#.###.#.#....#..##..###.#...##\n",
            ".#..####..###..........######...#..#.##..####\n",
            "###.#...####..#...##..##.#..##.#.##.#.##....#\n",
            "..##.##.###...#...#.#############.#..##..####\n",
            "#...##...###..###...####...........#..#....#.\n",
            "....#.##.#...####...##......#####.######.#.##\n",
            ".####.......#....#.####...#.#..##..##.#.....#\n",
            "#..##.#.#.#.#.#..#..#####..#######..#####...#\n",
            "........#..#..#.....#...#.####..#..##...#..##\n",
            "#######....##.####.##.#.#.#.##.##...#.#.#####\n",
            "#.....#....##...#####...#....###.#..#...#..#.\n",
            "#.###.#.#####..####.######.##.###.#.#####....\n",
            "#.###.#.....#..##..##.#.#..##..##..###.#...##\n",
            "#.###.#.#..#.#.#.#.#..#.#######....##.###.###\n",
            "#.....#....###.##....###.#.##..##...#....#.#.\n",
            "#######.#...#...#.###..##..###.######.#..#.##\n"
        ).trim_end()),
            ("bitcoin:bcrt1qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq", concat!(
            "#######........##.####.######################.##..#######\n",
            "#.....#.#.#........#.#....##..##..##..##..##...#..#.....#\n",
            "#.###.#..########.##.##.#.##..#.#.##..##..##..##..#.###.#\n",
            "#.###.#...###..##.#.....#.......#..............#..#.###.#\n",
            "#.###.#.####...###.###.##.#####..#############.#..#.###.#\n",
            "#.....#...###.#..##.#.#...#...#.#.##..##..##..#...#.....#\n",
            "#######.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#######\n",
            "...........#......##.###..#...#.##..##..##..##.#.........\n",
            "#.#.#.#..#.##...#..###.#.####################..#....#..#.\n",
            ".##.##.##....##..##..#...#...........................#..#\n",
            ".#.#..#..#...##.#..#..#####.##..##..##..##..#..###..#####\n",
            ".##.##.....#.####.##...#...#.#..##..##..##..##.#.#..#....\n",
            "...#######.####....##.####.#.###################.#####..#\n",
            "###.#..##....###.##....#.#.##........................#.##\n",
            ".######........#...#.#######.#..##..##..##..##.###..#####\n",
            ".#.#.#....##.####.##.#.#.#..##..##..##..##..##.#..#.#....\n",
            "...#..###..####....##..#.#######################.#.###...\n",
            "##...#.###.....######....#...........................#..#\n",
            ".#.#..#..#......##..##.####.##..##..##..##..##.##...#####\n",
            ".#..##.....#.#####....##....##..##..##..##..##.#.#.##....\n",
            "...#..###..#.##..#.....#.#.####################..#####..#\n",
            "##.....###..#..###.......#...#......................##..#\n",
            "...##.####.##...##.###.####.###.##..##..##..##...#..#..##\n",
            "##..##.##..######.#.#.##....##.#.#..##..##..##.###..#....\n",
            ".#.#..####..###..#.....#.#.####.################.####...#\n",
            ".........###...##........#...........................#..#\n",
            "##.#######.#.##.###.##.##.#####.##..##..##..##.##########\n",
            "....#...#..###.##.##..##..#...#.##..##..##..##.##...#....\n",
            ".#..#.#.##..##...##....#..#.#.################..#.#.##..#\n",
            "....#...#####.#..##.......#...#................##...##..#\n",
            "....######..#.##.##.#.#########.##..##..##..##.##########\n",
            "#..#.#..#..#####..##...#.###..#.##..##..##..##..#.##.....\n",
            "####..##.#..###.###.....#.##..#################...##.#..#\n",
            "...###...#####.#.##..##.###....................#.....#.#.\n",
            "...#######..#....##.###..#.####.##..##..##..##...#######.\n",
            "#..#.#.#..###..##.##..#.#.##..#.##..##..##..##..#.##...#.\n",
            "####..##....##.#.####.##.#.##.#################...##.#..#\n",
            "..#.##...####..#.##.##.....#...................#.....#..#\n",
            "..###.#####.#....###..###..####.##..##..##..##...########\n",
            "#..#...#.####..#.......#.#.#..#.##..##..##..##..#.##.....\n",
            "####..##.#####.#.###..##..##..#################....#.#..#\n",
            "..#.##.....##..#...#.##..##....................#.....##.#\n",
            ".##########.........#.####.####.##..##..##..##...########\n",
            "##.##..#....#..#.#.....#.###..#.##..##..##..##...###.....\n",
            ".####.#.####.#.#.#.#..##..##.#.############.###.#.#..#..#\n",
            "..#.....#####..#.##..##..##..##............#....#....#..#\n",
            "#.#..##..###.#...##...####.###..##..##..##.###.#.##.#####\n",
            "#####...#..#.###.#.#...#.###.#..##..##..##..##..#.#......\n",
            "......#####.##.##..#..##..###################...######..#\n",
            "........####.##...#..##..##...#.................#...##..#\n",
            "#######..####.#.###...#####.#.#.##..##..##..##..#.#.#####\n",
            "#.....#....##.#..#.#.###.##...#.##..##..##..##.##...#....\n",
            "#.###.#.###.#.##...#..#########################.######..#\n",
            "#.###.#..###.#....#..###..#.##..................##..##.#.\n",
            "#.###.#.##.##...###..#.##.#####.##..##..##..##.########.#\n",
            "#.....#..#.##...##.#.###........##..##..##..##.........#.\n",
            "#######.#...#.##.....###.##.##.################.##..##.##\n"
        ).trim_end()),
        ] {
            let shown: Vec<String> = qr::encode(payload.as_bytes()).iter().map(|r| r.iter().map(|&b| if b { '#' } else { '.' }).collect()).collect();
            assert_eq!(shown.join("\n"), code, "{payload}");
        }
    }

    /// The signed PSBT the legacy wrote to its card, 356 bytes in base64
    /// (`docs/research/experiments/2026-12-10-qr-evidence/`, `sd.psbt.text`): beyond the 213 bytes
    /// the encoder written here held. Version 14 at level M, 73 modules; the whole code, which the
    /// `zbarimg` decoder reads the PSBT back from at 5, 4 and 3 px a module. After it the end of
    /// the standard at level M: 2,331 bytes make version 40, and one byte more makes no code.
    #[test]
    fn qr_encoder_draws_the_whole_code_of_a_psbt() {
        const PSBT: &str = "cHNidP8BAHECAAAAAUf8zxFNzRJgnNCtCVVyaF49OoCMgz+uB0DFGmnfmiQFAQAAAAD9////AoCWmAAAAAAAFgAU0EW0XGONJMyLOVTEaCn9hdw2rhdzWWICAAAAABYAFNS1DzEARh9aEMfFnlv49C7bxBMeAAAAAAABAR+A8PoCAAAAABYAFNDEo+8J6Ze26Z45flGP4+QaEYyhIgIC56slN7XUnpcDCargbp5J82zhyf671E7I4NHMoLT5wxlHMEQCIC6Mlw7cTAbtI9Uopq6hoR4F7MVlJ54hgX0bi3WzRh1rAiAPPAPN9UxWULpTqN4W2xv3jQVNaxJ1fb/DRVl/TOmI8AEAAAA=";
        let shown: Vec<String> = qr::encode(PSBT.as_bytes())
            .iter()
            .map(|r| r.iter().map(|&b| if b { '#' } else { '.' }).collect())
            .collect();
        assert_eq!(
            shown.join("\n"),
            concat!(
                "#######..##.#.#####.####.#...####.#...#..####.....###.###.#.#.#.#.#######\n",
                "#.....#.##.##.#..#.#..###.#.###...##..#####..##.###...##..#.#.#...#.....#\n",
                "#.###.#..##.###.###.#.#..#.##...#..#..##..#....#......#...###.....#.###.#\n",
                "#.###.#..#.#.#..#..#..###.##.....#...###..#..####..##.##.#.#.###..#.###.#\n",
                "#.###.#.##.#.##.#.##..###########.#..##.###.#####.#.#.#......#.##.#.###.#\n",
                "#.....#....##...#..#..###...###...##..#..##.#...#####.#.#.##.##...#.....#\n",
                "#######.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#.#######\n",
                ".........#....#..#####..#...##...##.##.##...#...######..#.#####..........\n",
                "#.#.#.#.....###.#.##.#.###################..#####.....#.#.#...#.....#..#.\n",
                "#...##....#####...#.......#.##.##..##....#.########.###.##..##.#.#.###.#.\n",
                "##.#..#...#.###..#...#.##...##...##.#....#.##.#.##..#...#....##..##.#..##\n",
                "....#....#..#...###.##..###.##.#####.#.###....###..##..###.##.#...#..#...\n",
                "...#.##.#.#.##.##.#..###...##.###.###.#.#####.##..#.......#.###..#.#.#..#\n",
                "#...#..#.##.#.####..##.#.##.#...#...#......#.###.###.###.#.#.#.#.##.....#\n",
                "###...###...#..##..#.##.#.#.########..#..####.###...##.....####.####..#.#\n",
                "##.###.....#..##.#.####.###.##.##.##.#.####..#..#.#.##..##.###..####...#.\n",
                ".##.####..#...#..##..#..##...##############.#.#.....##..#...##.#..#####.#\n",
                "#..#....#.#...#...#####....#.#...#.#....##..#.#####..######.#####.###..#.\n",
                "###...####.##.#..#..##.#...####...###.####.##.##.#..#...#...#...###...###\n",
                "#...#...#..###.##.....#.#.##.#.#.#..#.##.####.#.#.###..##.####..##.......\n",
                "..##..####.#.#..####..####.#.###.#..#..##..#..##..#.###.##..###...###...#\n",
                "...###.####..#####...##.....#..##..........#.#####...#.#.#.#.#.##..#.###.\n",
                "#.##..####..#.#....#####.#....##.##.#.#######.#.#####..##.......###.#####\n",
                "..##....#.####.....#..####..#.#.##..#.#..#.....####.##..###..###.#.......\n",
                "..#######.##.##.#.###.################.############...#...#.###.#####.#..\n",
                "#...#...#..##..#..#.#..##...#..#.....#......#...##.####.##...#..#...##.#.\n",
                "..###.#.#.#..########.###.#.#.##...##...#.#.#.#.#..#....##..###.#.#.#####\n",
                ".#.##...#.###.#...##..###...#...##..####.#.##...#.####.##..##...#...#....\n",
                "..#.#####..#..#.......#.######.##...#.###########.#..##...#...#.#####.#.#\n",
                "#...##..#...###..#.##.#........#.......#...###...#.#.###.###.###.#...#..#\n",
                ".##..##.##.##...#..#..#.#.##.##.#......##.#.#........#..#...##...##.##..#\n",
                "#####..##.#...##..##.##.#.#..#..###.#####.#.##...####...##..#......#...#.\n",
                "###.#.#..####..#....#.#####..####.#.#####..#.....##.#.#.....#.....###.###\n",
                "#..#.#....##.##........#...#...#...##...#..#.#..######.#.##.###..#...#.##\n",
                "#...###............##..#.####.#...#...###.......#.......##.###.#.##.#####\n",
                "#...#..##...###..##....#.##.....#...#..#..#.....##..#...###.#......#.....\n",
                "##########.##.#..#####.#..###...#...#..###....#####...#.##..####..###.#.#\n",
                ".#.###...##......#..##.#.......#.......#.#.#.#.###..####.#####...#......#\n",
                ".#.####.#.....#.....##..##.#...########..........#...##.#....######.#.#.#\n",
                "######.#.......##.....##.##....###.###..##.#.#.#.#.####.#.#####....#.#.##\n",
                ".###.##.#.#####.#.#...#.##.....##..##.#.###...#.##...##.#.#.#.#.#.###..#.\n",
                ".####..##.#....##.##.####.####......##.##..#.#####.###.#.#.####.....#....\n",
                "##.#########.##..#.#..#####.##.#.#.###.###.......#...###...##.....##.####\n",
                ".##.#.....##.##.#.###...........#...##..#..#.#.#.#...#...#..#.#....#.#..#\n",
                "###.#####.##.#..###...#######..####.#...##..######..#.#.......########.#.\n",
                "#...#...#.#........####.#...#..#....#..##...#...##..########.#..#...#...#\n",
                "....#.#.#######..#####.##.#.#..##..###.#....#.#.#####...#..#....#.#.#.#.#\n",
                "#.#.#...#.#.#.#..##.##.##...#......##.#.##.##...#####..###.....##...#...#\n",
                "..#.######.#...##.##....#####.####..#...#.#######.#..#.......##.#####.###\n",
                "##..##.##..#.#####..#####..#....#...##.#......##.###.#...#.#.##.##.......\n",
                "#.#.###..###.#.###...#.#.#.#.#..####.#.####.#.#......#..#...##..##..##.##\n",
                "#.......#......#.##.##.##.....#.#.#.##.####..###...##..###.####.#..###..#\n",
                "#..##.#...###.#.#.#...#..#.....##..######.#.##....#..#...#....#.####.#.##\n",
                "#..#.#....#.......##.#.######.###.#.#..##....##..###.###.###.####....#.#.\n",
                "...#.##.##..##....#.#..##...#.###.#.#.#...#.#.......#....##.....###..#.##\n",
                "..#..#....###.#.#.##.##....##.#....#..##.#....##...###.####...#.####.....\n",
                "...####.##.#####..###.#.##.#..#.#..##..##..#####..#.#...###...##..##..#.#\n",
                "#.#..#.#.###...###.####.#...#..............#..#####.####.########.##..##.\n",
                "..###.#.##.##.###..#....#.#...#.###.#.#.#.#.#.##.#.##...###.#........#.##\n",
                "##......#######.#.#.#.#...###..#..#...##.#...###....##.##.###..##.......#\n",
                "##...###...#..####.##..#..##...###.###.####...#.#.#.#.#.##...##.###.#..##\n",
                ".#...#.#...#..#...###...#..###.......#.#.........##.###.###########..#.#.\n",
                "##.#.##....#.#.#..#.#...##...#.##.#.....#.#....##...#...#...#...##.#.####\n",
                "...##...#...#.#..######...#..##.####.....#...###.#.##..###.##............\n",
                "#...#.#.##.###..#.##.########.###.###.####.######........##.#.#.#####.#.#\n",
                "........##.#....#########...#...#..#....#...#...####.#...##..#.##...##..#\n",
                "#######..#..#.###..#..#.#.#.#..#...###..#..##.#.##..#....##.#...#.#.###.#\n",
                "#.....#...#.#.##.##.##.##...##.###.#.#.##.#.#...#..##....####...#...#..##\n",
                "#.###.#.#.#...##.##.##..#########..###.##.#.#####.#.....##..##..#####.###\n",
                "#.###.#..##.##.#....##..##.##..##....#.##...#..####.###..##.###......#.#.\n",
                "#.###.#.##.####.#.##.###...#..#...####..##.....#...#...#.#......#..####.#\n",
                "#.....#..##..#.........##.#..#..#######.####.##....###....#..#.#.#..#..#.\n",
                "#######.##..##.#.#.#..#..#..###.#..##...##..##..#.#..##.#.#....####...###\n",
            )
            .trim_end()
        );
        assert_eq!(qr::encode(&vec![b'a'; 2_331]).len(), 177);
        assert!(qr::encode(&vec![b'a'; 2_332]).is_empty());
    }

    /// A wipe leaves none of the secrets the model holds for a time: each variable is what
    /// it was at the first start.
    #[test]
    fn wipe_clears_transient_secret_vars() {
        let mut model = Model::new(Spec::load(), "prompt.wipe", BTreeMap::new());
        for var in Model::SECRET_VARS {
            model.set(var, Var::Str(format!("secret-{var}")));
        }
        model.act(&Action::Click("Confirm".into())).expect("wipe");
        for var in Model::SECRET_VARS {
            assert_eq!(model.str_var(var), "", "{var} was not cleared on wipe");
        }
        assert_eq!(model.vars.get("pin"), Some(&Var::Null));
        assert_eq!(model.vars.get("pin_tmp"), Some(&Var::Null));
        assert_eq!(model.vars.get("passphrase"), Some(&Var::Str(String::new())));
        assert_eq!(
            model.vars.get("recover_text"),
            Some(&Var::Str(String::new()))
        );
    }

    #[test]
    fn message_and_note_labels_keep_their_blank_lines() {
        let spec = Spec::load();
        let vars = BTreeMap::from([
            ("network".into(), Var::Str("regtest".into())),
            ("file".into(), Var::Str("sparrow.signed.73c5da0a.psbt".into())),
        ]);
        let model = Model::new(spec, "prompt.sd_saved", vars);
        let snap = model.snapshot();
        let expected_prompt = "\n\nProcessed request is saved to\n\nsparrow.signed.73c5da0a.psbt\n\nShow as QR code?";
        assert_eq!(snap.message, expected_prompt);
        let vm = snapshot_widgets(&model.spec, &model, &snap);
        assert_eq!(
            vm.labels.iter().map(|l| l.text.as_str()).collect::<Vec<_>>(),
            ["Success!", expected_prompt]
        );

        let vars = BTreeMap::from([
            ("network".into(), Var::Str("regtest".into())),
            ("first word".into(), Var::Str("abandon".into())),
        ]);
        let model = Model::new(Spec::load(), "alert.mnemonic_saved", vars);
        let snap = model.snapshot();
        let expected_alert = "You mnemonic is saved in plaintext to\n\nabandon.txt\n\nPlease keep it safe.";
        assert_eq!(snap.message, expected_alert);
        let vm = snapshot_widgets(&model.spec, &model, &snap);
        assert_eq!(
            vm.labels.iter().map(|l| l.text.as_str()).collect::<Vec<_>>(),
            ["Mnemonic is saved!", expected_alert]
        );

        let (_, vm) = vm_of("prompt.card_delete");
        assert_eq!(
            vm.labels.iter().map(|l| l.text.as_str()).collect::<Vec<_>>(),
            ["Are you sure?", "\n\nDelete the key from the card?"]
        );

        let (_, vm) = vm_of("alert.sd_no_files");
        assert_eq!(
            vm.labels.iter().map(|l| l.text.as_str()).collect::<Vec<_>>(),
            ["Host error", "\n\nNo matching files found on the SD card\nAllowed: .psbt, .txt, .json"]
        );

        let (_, vm) = vm_of("input.passphrase");
        assert_eq!(
            vm.labels.iter().map(|l| l.text.as_str()).collect::<Vec<_>>(),
            [
                "Enter your passphrase:",
                "This passphrase creates a completely different set of keys\nand it is never stored on the device. Don't forget it!",
            ]
        );
    }
}
