//! The side of the port in a differential run of TOUCH (SPECTER-DIFF-FUZZ, specte-rs#442
//! c8249448863; amperstrand-ops#761): one JSON case per line in, one answer per line out.
//!
//! A case is a sequence of real pointer readings, each given to [`Session::touch`] — the seam
//! the board's loop and the framebuffer window feed ([`pointer`], `examples/window.rs`) — against
//! a device booted fresh for the case, with what the device says of its screen after every
//! event. Nothing is injected as an action or as text: a key is reached by its place on the
//! screen, through the same `touch` a finger gets. A `console` event (a line the host or the
//! console sends) is marked as such in the trace, so a comparison never counts a case that used
//! one as touchscreen parity.
//!
//!     (cd rust/board && CARGO_TARGET_DIR=../../build/cargo-target cargo build -p specte-device --example touch_seq)
//!     tools/differential/orchestrator.py run --kinds touch_seq --touch-driver <that binary> …
//!
//! The case:
//!
//!     {"id": …, "cmd": "touch_seq", "v": 1,
//!      "boot": {"state": "input.passphrase", "vars": {"network": "regtest", "pin_set": false},
//!               "wallet": "vector", "clock_ns": 0},
//!      "events": [
//!        {"t": "poll"}                                          the panel read, no finger
//!        {"t": "down", "x": 120, "y": 200}                     a reading with a finger
//!        {"t": "down", "key": "5", "at": "center"}             the same, by a key's place
//!        {"t": "down", "button": "Back", "at": "tl"}           … by a button's place
//!        {"t": "move", "x": 130, "y": 205}                     a reading, the finger moved
//!        {"t": "up"}                                            the finger lifted
//!        {"t": "clock", "ns": 450000000}                        the clock moves (settle, hold)
//!        {"t": "host", "line": "…"}                            a request of the host arrives
//!        {"t": "console", "line": "…"}                         a line of the console — marked
//!        {"t": "reset"}                                         the device boots again
//!      ]}
//!
//! `at` is where in the control: `center` (the default), a corner (`tl`, `tr`, `bl`, `br`), a
//! corner one pixel inside (`in-tl`, …) or one outside (`out-*`) — the bounds, hit as a finger
//! would. A key or a button the screen does not hold is `unresolved` in the trace and no reading
//! is made: it is an observation, not an error. `index` takes the n-th of one name.
//!
//! The answer: `{"v": 1, "trace": […]}`, one entry per event and one for the boot: the event as
//! taken, the pointer event `touch` returned, the screen event the console hears (`{"cmd":
//! "screen"}`), what the screen holds — buttons with their `enabled`, the names of its keys
//! sorted (the order of a shuffled pad is secret by design and is never said), each text area's
//! masking, length and a fingerprint of its text (never the text) — and the lines the device said.
//! A case the driver cannot take is `{"unreachable": "…"}`; a boot it cannot build says why.
//!
//! `boot.wallet` is `vector` (the default: the recorded answers, [`VectorCrypto`], as before)
//! or `real`: the wallet the `loopback` example runs with `--wallet=real` ([`RealCrypto`])
//! behind the model's `Crypto` seam, with a key made in memory for the case alone — the
//! derivation is [`case_entropy`], and the boot entry of the trace says how the wallet was
//! brought up (`wallet_up`). Nothing is read from a keystore, a file or the host, and nothing
//! is kept past the case. A screen the real wallet refuses while it opens is
//! `driver-gap: wallet <state>: …`, never a half-booted screen. With the real wallet nothing
//! the wallet derives reaches the trace: a text area, and a line the device said that is not
//! an event of its own, is carried as `{"redacted": true, "len": n, "sha256": "…"}` (and an
//! area keeps its `masked` and its `print`, which the invariants of the host read) — the
//! length and the SHA-256 of the text, never the text ([`redacted`]). Any other name of a
//! wallet is `driver-gap: wallet …`, as before.
//!
//! The clock is the case's (`clock_ns` at boot, moved by `clock` events): settle and hold are
//! the device's own constants, read through its own clock.

use std::cell::RefCell;
use std::collections::BTreeMap;
use std::io::{self, BufRead, Write};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex, MutexGuard};

use bitcoin::hashes::hmac::HmacEngine;
use bitcoin::hashes::{sha256, Hash, HashEngine, Hmac};
use serde_json::{json, Value as J};
use specte_crypto::{Entropy, Network, RealCrypto};
use specte_device::pointer::{Pointer, Sample, Slide, Phase, MOVE_PX};
use specte_device::{Board, Session};
use specte_model::{
    Bip85, Clock, Crypto, Model, Review, Saved, SeedQr, ShownAddress, ShownMessage, ShownXpub,
    Sighash, Spec, Var, VectorCrypto,
};

struct SharedClock(Arc<AtomicU64>);

impl Clock for SharedClock {
    fn now_ns(&mut self) -> u64 {
        self.0.load(Ordering::SeqCst)
    }
}

struct LoopbackBoard {
    wallet: &'static str,
    crypto: &'static str,
}

impl Board for LoopbackBoard {
    fn status(&mut self) -> J {
        json!({ "sd": false })
    }

    fn identity(&mut self) -> J {
        json!({ "board": "loopback", "wallet": self.wallet == "real", "crypto": self.crypto })
    }
}

/// The key of the derivation of a case's wallet: a label, not a secret. The case id is the
/// only thing that differs between the keys of two cases, and a case id is public, so the
/// wallet made here is worth nothing off the case — which is the point.
const DERIVATION_KEY: &[u8] = b"specte-diff-fuzz";

/// HMAC-SHA256 of `data` under `key`, the way the wallet's own BIP-85 and SLIP-77 do it
/// (`rust/wallet/src/bip85.rs`, `rust/crypto/src/message.rs`): the hash functions the wallet
/// already links, through `bitcoin::hashes`.
fn hmac_sha256(key: &[u8], data: &[u8]) -> [u8; 32] {
    let mut engine = HmacEngine::<sha256::Hash>::new(key);
    engine.input(data);
    Hmac::<sha256::Hash>::from_engine(engine).to_byte_array()
}

/// The BIP-39 entropy a case id derives: the first 16 bytes of HMAC-SHA256(`specte-diff-fuzz`,
/// the id as UTF-8) — twelve words. Documented once, here, and once more on the host
/// (`tools/differential/real_wallet.py`): the same id boots the same wallet on every host and
/// on every rerun, and nothing is read or written anywhere.
fn case_entropy(id: &str) -> [u8; 16] {
    let full = hmac_sha256(DERIVATION_KEY, id.as_bytes());
    let mut entropy = [0u8; 16];
    entropy.copy_from_slice(&full[..16]);
    entropy
}

/// The entropy of a case as the source the real wallet makes a key from: `generate` asks for
/// `words * 4 / 3` bytes and gets the case's, repeated where it asks for more than 16.
struct CaseEntropy([u8; 16]);

impl Entropy for CaseEntropy {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        for (index, byte) in bytes.iter_mut().enumerate() {
            *byte = self.0[index % self.0.len()];
        }
        true
    }
}

/// What the real wallet was asked and answered while a case ran: the seam, seen from the
/// driver. Nothing of it reaches a trace as it is — [`redact_line`] keeps the texts of the
/// wallet out of what the device said, and a refusal while the first screen opened is the
/// gap it is ([`boot`]).
#[derive(Default)]
struct Seen {
    /// every text the wallet gave: an answer of the host, a key, the words, a policy.
    answers: Vec<String>,
    /// every line the wallet refused with, in order, the first sixteen.
    refusals: Vec<String>,
}

/// What a thread that held the log and panicked leaves: the log, whole.
fn held(log: &Arc<Mutex<Seen>>) -> MutexGuard<'_, Seen> {
    log.lock().unwrap_or_else(|held| held.into_inner())
}

/// The real wallet behind the seam, writing [`Seen`] as it is asked. The helpers are
/// functions of the log, not of `self`: the wallet is asked mutably while the log is written.
struct Seam {
    seen: Arc<Mutex<Seen>>,
    inner: Box<dyn Crypto>,
}

impl Seam {
    fn keep(log: &Arc<Mutex<Seen>>, texts: &[String]) {
        held(log).answers.extend(texts.iter().cloned());
    }

    fn refused(log: &Arc<Mutex<Seen>>, why: &str) {
        let mut seen = held(log);
        if seen.refusals.len() < 16 {
            seen.refusals.push(why.chars().take(160).collect());
        }
    }

    fn text(log: &Arc<Mutex<Seen>>, result: Result<String, String>) -> Result<String, String> {
        match result {
            Ok(text) => {
                Self::keep(log, std::slice::from_ref(&text));
                Ok(text)
            }
            Err(why) => {
                Self::refused(log, &why);
                Err(why)
            }
        }
    }

    fn shown<X>(log: &Arc<Mutex<Seen>>, result: Result<Option<X>, String>, texts: impl FnOnce(&X) -> Vec<String>) -> Result<Option<X>, String> {
        match result {
            Ok(Some(shown)) => {
                Self::keep(log, &texts(&shown));
                Ok(Some(shown))
            }
            Ok(None) => Ok(None),
            Err(why) => {
                Self::refused(log, &why);
                Err(why)
            }
        }
    }
}

impl Crypto for Seam {
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        Self::text(&self.seen, self.inner.answer(command, args, network))
    }

    fn sign_message(&self, request: &str, network: &str) -> Result<String, String> {
        Self::text(&self.seen, self.inner.sign_message(request, network))
    }

    fn show_message(&self, request: &str, network: &str) -> Result<ShownMessage, String> {
        match self.inner.show_message(request, network) {
            Ok(shown) => {
                Self::keep(&self.seen, &[shown.path.clone(), shown.message.clone()]);
                Ok(shown)
            }
            Err(why) => {
                Self::refused(&self.seen, &why);
                Err(why)
            }
        }
    }

    fn wallet_address(&self, wallet: &str, index: u32, branch: u32, network: &str) -> Result<Option<ShownAddress>, String> {
        Self::shown(&self.seen, self.inner.wallet_address(wallet, index, branch, network), |shown| {
            vec![shown.wallet.clone(), shown.address.clone(), shown.policy.clone()]
        })
    }

    fn show_address(&self, command: &str, args: &str, network: &str) -> Result<Option<ShownAddress>, String> {
        Self::shown(&self.seen, self.inner.show_address(command, args, network), |shown| {
            vec![shown.wallet.clone(), shown.address.clone(), shown.policy.clone()]
        })
    }

    fn slip77(&self) -> Result<String, String> {
        Self::text(&self.seen, self.inner.slip77())
    }

    fn check_wallet(&self, name: &str, descriptor: &str) -> Result<bool, String> {
        let result = self.inner.check_wallet(name, descriptor);
        if let Err(why) = &result {
            Self::refused(&self.seen, why);
        }
        result
    }

    fn wallet_policy(&self, descriptor: &str) -> Result<Option<String>, String> {
        Self::shown(&self.seen, self.inner.wallet_policy(descriptor), |policy| vec![policy.clone()])
    }

    fn device_wallet_descriptor(&self, wallet_type: &str, derivation: &str, network: &str) -> Result<Option<String>, String> {
        Self::shown(&self.seen, self.inner.device_wallet_descriptor(wallet_type, derivation, network), |descriptor| vec![descriptor.clone()])
    }

    fn add_wallet(&mut self, name: &str, descriptor: &str) -> Result<(), String> {
        let result = self.inner.add_wallet(name, descriptor);
        if let Err(why) = &result {
            Self::refused(&self.seen, why);
        }
        result
    }

    fn rename_wallet(&mut self, from: &str, to: &str) {
        self.inner.rename_wallet(from, to)
    }

    fn remove_wallet(&mut self, name: &str) {
        self.inner.remove_wallet(name)
    }

    fn generate(&mut self, words: usize) -> Result<String, String> {
        Self::text(&self.seen, self.inner.generate(words))
    }

    fn phrase(&self) -> Result<String, String> {
        Self::text(&self.seen, self.inner.phrase())
    }

    fn load_mnemonic(&mut self, words: &str) -> Result<(), String> {
        let result = self.inner.load_mnemonic(words);
        if let Err(why) = &result {
            Self::refused(&self.seen, why);
        }
        result
    }

    fn set_passphrase(&mut self, passphrase: &str) -> Result<bool, String> {
        let result = self.inner.set_passphrase(passphrase);
        if let Err(why) = &result {
            Self::refused(&self.seen, why);
        }
        result
    }

    fn mnemonic_is_valid(&self, words: &str) -> bool {
        self.inner.mnemonic_is_valid(words)
    }

    fn load_kept(&mut self, from: &str) -> Result<(), String> {
        let result = self.inner.load_kept(from);
        if let Err(why) = &result {
            Self::refused(&self.seen, why);
        }
        result
    }

    fn unload(&mut self) {
        self.inner.unload()
    }

    fn lock(&mut self) {
        self.inner.lock()
    }

    fn unlock(&mut self) {
        self.inner.unlock()
    }

    fn is_locked(&self) -> bool {
        self.inner.is_locked()
    }

    fn review(&mut self, psbt: &str, network: &str) -> Result<Review, String> {
        let result = self.inner.review(psbt, network);
        if let Err(why) = &result {
            Self::refused(&self.seen, why);
        }
        result
    }

    fn sign(&mut self, sighash: Sighash, confirmed: [u8; 32]) -> Result<String, String> {
        Self::text(&self.seen, self.inner.sign(sighash, confirmed))
    }

    fn saved(&self, what: Saved<'_>, network: &str) -> Result<String, String> {
        Self::text(&self.seen, self.inner.saved(what, network))
    }

    fn seed_qr(&self, form: SeedQr) -> Result<Option<(String, Vec<u8>)>, String> {
        match self.inner.seed_qr(form) {
            Ok(Some((text, bytes))) => {
                Self::keep(&self.seen, &[text.clone()]);
                Ok(Some((text, bytes)))
            }
            Ok(None) => Ok(None),
            Err(why) => {
                Self::refused(&self.seen, &why);
                Err(why)
            }
        }
    }

    fn bip85(&self, what: Bip85, index: u32) -> Result<Option<String>, String> {
        Self::shown(&self.seen, self.inner.bip85(what, index), |text| vec![text.clone()])
    }

    fn wallet_export(&self, wallet: &str) -> Result<Option<String>, String> {
        Self::shown(&self.seen, self.inner.wallet_export(wallet), |export| vec![export.clone()])
    }

    fn xpub_export(&self, derivation: &str, network: &str) -> Result<Option<ShownXpub>, String> {
        Self::shown(&self.seen, self.inner.xpub_export(derivation, network), |shown| {
            vec![shown.canonical.clone(), shown.slip132.clone(), shown.origin.clone()]
        })
    }

    fn cancel(&mut self) {
        self.inner.cancel()
    }
}

struct Device {
    session: Session,
    pointer: Pointer,
    slide: Slide,
    board: LoopbackBoard,
    out: Vec<String>,
    /// `vector` or `real`: with the real wallet every text the screen holds is redacted.
    wallet: &'static str,
    /// how the real wallet was brought up, for the boot entry of the trace; nothing with the
    /// recorded answers.
    wallet_up: Option<J>,
    /// what the real wallet answered and refused; nothing with the recorded answers.
    seen: Arc<Mutex<Seen>>,
}

fn var_of(value: &J) -> Var {
    match value {
        J::Bool(b) => Var::Bool(*b),
        J::Number(n) => Var::Int(n.as_i64().unwrap_or(0)),
        other => Var::Str(other.as_str().unwrap_or_default().to_string()),
    }
}

/// The network the real wallet is on: the case's, else the spec's default the model takes
/// when the case says nothing (`default_variables.network`), else `regtest` as the loopback.
fn network_name(spec: &Spec, vars: &BTreeMap<String, Var>) -> String {
    if let Some(Var::Str(name)) = vars.get("network") {
        return name.clone();
    }
    spec.default_variables
        .get("network")
        .and_then(|value| value.as_str())
        .unwrap_or("regtest")
        .to_string()
}

/// The device of a case, booted on `boot.state` with the wallet `boot.wallet` names.
fn boot(spec: Spec, boot: &J, clock: Arc<AtomicU64>, id: &str) -> Result<Device, String> {
    let Some(state) = boot["state"].as_str() else {
        return Err("boot.state: the screen the device starts on".into());
    };
    let wallet = match boot["wallet"].as_str().unwrap_or("vector") {
        "vector" => "vector",
        "real" => "real",
        other => return Err(format!("driver-gap: wallet {other:?} is not wired to the loopback here")),
    };
    let mut vars = BTreeMap::new();
    if let Some(given) = boot["vars"].as_object() {
        for (name, value) in given {
            vars.insert(name.clone(), var_of(value));
        }
    }
    let seen = Arc::new(Mutex::new(Seen::default()));
    let (crypto, wallet_up): (Box<dyn Crypto>, Option<J>) = match wallet {
        "vector" => (Box::new(VectorCrypto::new(&spec)) as Box<dyn Crypto>, None),
        _ => {
            // the loopback's `--wallet=real`: the real wallet on the network the device is on,
            // with a key from the case alone — made where the device makes one (`generate`,
            // from the case's entropy in place of the chip's), then loaded as the `mnemonic`
            // command of the host loads one. Unlocked from here on, with the default wallet.
            let network_name = network_name(&spec, &vars);
            let Some(network) = Network::from_name(&network_name) else {
                return Err(format!(
                    "driver-gap: wallet network {network_name:?}: the real wallet knows main, test, signet and regtest"
                ));
            };
            let mut real = RealCrypto::with_entropy(network, Box::new(CaseEntropy(case_entropy(id))));
            let words = real
                .generate(12)
                .map_err(|why| format!("driver-gap: wallet {state}: the key of the case is not made: {why}"))?;
            real.load_mnemonic(&words)
                .map_err(|why| format!("driver-gap: wallet {state}: the words of the case are not loaded: {why}"))?;
            let fingerprint = real.answer("fingerprint", "", &network_name).unwrap_or_default();
            let seam = Seam { seen: seen.clone(), inner: Box::new(real) };
            (
                Box::new(seam) as Box<dyn Crypto>,
                Some(json!({
                    "how": "hmac-sha256(specter-diff-fuzz, id)[:16] bip39-12 mnemonic",
                    "words": redacted(&words),
                    "net": network_name,
                    "fingerprint": redacted(&fingerprint),
                })),
            )
        }
    };
    let model = Model::with_crypto(spec, state, vars, Box::new(SharedClock(clock)), crypto);
    // a screen the real wallet refused while it opened is not shown half: said as the gap
    let refused: Vec<String> = held(&seen).refusals.clone();
    if let Some(why) = refused.first() {
        return Err(format!("driver-gap: wallet {state}: the real wallet refused as the screen opened: {why}"));
    }
    Ok(Device {
        session: Session::new(model),
        pointer: Pointer::new(MOVE_PX),
        slide: Slide::new(),
        board: LoopbackBoard { wallet, crypto: if wallet == "real" { "specte-wallet" } else { "vector" } },
        out: Vec::new(),
        wallet,
        wallet_up,
        seen,
    })
}

/// A point in a control, by `at`: the center, a corner, a corner one pixel in or out of it.
fn point_in(rect: (i64, i64, i64, i64), at: &str) -> (i32, i32) {
    let (x, y, w, h) = rect;
    let (x, y, w, h) = (x as i32, y as i32, w as i32, h as i32);
    let (dx, dy) = match at {
        "tl" => (0, 0),
        "tr" => (w, 0),
        "bl" => (0, h),
        "br" => (w, h),
        "in-tl" => (1, 1),
        "in-tr" => (w - 1, 1),
        "in-bl" => (1, h - 1),
        "in-br" => (w - 1, h - 1),
        "out-tl" => (-1, -1),
        "out-tr" => (w + 1, -1),
        "out-bl" => (-1, h + 1),
        "out-br" => (w + 1, h + 1),
        _ => (w / 2, h / 2),
    };
    (x + dx, y + dy)
}

/// The reading an event names: a raw point, or the place of a key or a button on the screen the
/// device holds. `Err` says a name the screen does not hold.
fn reading_of(device: &Device, event: &J) -> Result<Option<(i32, i32)>, String> {
    if let (Some(x), Some(y)) = (event["x"].as_i64(), event["y"].as_i64()) {
        return Ok(Some((x as i32, y as i32)));
    }
    let at = event["at"].as_str().unwrap_or("center");
    let screen = device.session.screen();
    let index = event["index"].as_u64().unwrap_or(0) as usize;
    if let Some(name) = event["key"].as_str() {
        let found = screen.keys.iter().filter(|k| k.key == name).nth(index);
        return found
            .map(|k| Some(point_in((k.x, k.y, k.w, k.h), at)))
            .ok_or_else(|| format!("key {name:?}"));
    }
    if let Some(name) = event["button"].as_str() {
        let found = screen.buttons.iter().filter(|b| b.text == name).nth(index);
        return found
            .map(|b| Some(point_in((b.x, b.y, b.w, b.h), at)))
            .ok_or_else(|| format!("button {name:?}"));
    }
    Ok(None)
}

/// FNV-1a of a text: a fingerprint that says whether two areas hold the same text without
/// holding the text. Not a digest, and not meant to be one.
fn fingerprint(text: &str) -> String {
    let mut hash: u64 = 0xcbf29ce484222325;
    for byte in text.bytes() {
        hash ^= u64::from(byte);
        hash = hash.wrapping_mul(0x100000001b3);
    }
    format!("{hash:016x}")
}

/// SHA-256 of a text as UTF-8, lowercase hex.
fn sha256_hex(text: &str) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let digest = sha256::Hash::hash(text.as_bytes()).to_byte_array();
    let mut hex = String::with_capacity(64);
    for byte in digest {
        hex.push(HEX[(byte >> 4) as usize] as char);
        hex.push(HEX[(byte & 0xf) as usize] as char);
    }
    hex
}

/// A text the screen would show or the device would say, carried as the trace carries the
/// wallet's and the user's: never the text — its length and its SHA-256.
fn redacted(text: &str) -> J {
    json!({"redacted": true, "len": text.chars().count(), "sha256": sha256_hex(text)})
}

/// Whether a text the wallet gave is one a line of the device could carry without saying it:
/// a key, an address, a descriptor, the words. Eight characters at least, and long, or
/// several words, or hexadecimal (the fingerprint of the master key is eight).
fn key_like(text: &str) -> bool {
    text.len() >= 8
        && (text.len() >= 26 || text.split_whitespace().count() >= 3 || text.chars().all(|c| c.is_ascii_hexdigit()))
}

/// A line the device said, with the real wallet behind the seam: an event of the device's own
/// is kept (the answer of the host it may carry in `result` is redacted), unless a text the
/// wallet gave is in it; anything else — an answer of the host — is its length and its SHA-256.
/// The shape of an event is never judged: the screen event the invariants of the host read is
/// never mangled by a guess.
fn redact_line(line: &str, seen: &Seen) -> J {
    if let Ok(J::Object(mut event)) = serde_json::from_str::<J>(line) {
        if event.get("event").is_some() {
            // the answer of the host an event carries is a field of its own: redacted there
            if let Some(text) = event.get("result").and_then(J::as_str).map(str::to_string) {
                event.insert("result".to_string(), redacted(&text));
            }
            // a text of the wallet anywhere else in it: the whole line is the wallet's
            let rest = serde_json::to_string(&event).unwrap_or_default();
            let carries = seen.answers.iter().any(|text| key_like(text) && rest.contains(text.as_str()));
            return if carries { redacted(line) } else { J::Object(event) };
        }
    }
    redacted(line)
}

/// What the screen holds, as a comparison reads it: the order of a shuffled pad is never said.
/// With the real wallet every text area is the wallet's to derive from here on: redacted,
/// keeping the `masked` and the `print` the invariants of the host read.
fn widgets_of(screen: &specte_model::ScreenWidgets, wallet: &str) -> J {
    let mut keys: Vec<&str> = screen.keys.iter().map(|k| k.key.as_str()).collect();
    keys.sort_unstable();
    keys.dedup();
    let areas = screen.areas.iter().map(|a| {
        let mut area = json!({
            "masked": a.masked,
            "len": a.text.chars().count(),
            "print": fingerprint(&a.text),
        });
        if wallet == "real" {
            area["redacted"] = J::Bool(true);
            area["sha256"] = J::String(sha256_hex(&a.text));
        }
        area
    }).collect::<Vec<_>>();
    json!({
        "template": screen.template,
        "buttons": screen.buttons.iter().map(|b| json!({"text": b.text, "enabled": b.enabled})).collect::<Vec<_>>(),
        "keys": keys,
        "areas": areas,
    })
}

/// The rectangles of the controls the device hit-tests, in the device's own pixels:
/// `[x, y, w, h, name]` by kind. Said apart from the trace (`geometry` of the answer): the
/// generator draws raw points from it, and a comparison never reads it.
fn geometry_of(screen: &specte_model::ScreenWidgets) -> J {
    json!({
        "keys": screen.keys.iter().map(|k| json!([k.x, k.y, k.w, k.h, k.key])).collect::<Vec<_>>(),
        "buttons": screen.buttons.iter().map(|b| json!([b.x, b.y, b.w, b.h, b.text])).collect::<Vec<_>>(),
        "areas": screen.areas.iter().map(|a| json!([a.x, a.y, a.w, a.h, a.masked])).collect::<Vec<_>>(),
    })
}

fn pointer_event_of(event: Option<specte_device::pointer::PointerEvent>) -> J {
    match event {
        None => J::Null,
        Some(e) => json!({
            "phase": match e.phase { Phase::Down => "down", Phase::Move => "move", Phase::Up => "up" },
            "x": e.x, "y": e.y, "tap": e.tap,
        }),
    }
}

/// The lines the device said, as the JSON they are (a line that is not JSON is said as it is);
/// redacted with the real wallet.
fn said_of(out: &[String], wallet: &str, seen: &Seen) -> Vec<J> {
    out.iter()
        .map(|line| {
            if wallet == "real" {
                redact_line(line, seen)
            } else {
                serde_json::from_str(line).unwrap_or_else(|_| J::String(line.clone()))
            }
        })
        .collect()
}

/// What the device says after one event. The screen event is asked of the console (`{"cmd":
/// "screen"}`) only while no finger is down: that query re-tells the screen, and a screen told
/// again is a new screen to the device (`shown` moves `screen_no`), so a lift after it is no
/// tap — a press polled between its down and its up never lands (measured 2026-12-31: a tier
/// that polled after every event never tapped once). While the finger is down the step carries
/// the screen event of the last query, and `screen_queried` says which it is. What the screen
/// holds is read directly (`Session::screen`), after every event, with nothing re-told.
fn observe(device: &mut Device, step: usize, event: J, pointer_event: Option<specte_device::pointer::PointerEvent>, finger_down: bool, last_screen: &mut J) -> J {
    let mut said = Vec::new();
    let queried = !finger_down;
    if queried {
        let _ = device.session.command(br#"{"cmd":"screen"}"#, &mut said, &mut device.board);
        if let Some(found) = said.iter().filter_map(|line| serde_json::from_str::<J>(line).ok()).find(|e| e["event"] == "screen") {
            *last_screen = found;
        }
    }
    let entry = json!({
        "step": step,
        "event": event,
        "pointer": pointer_event_of(pointer_event),
        "screen_queried": queried,
        "screen": last_screen.clone(),
        "widgets": widgets_of(device.session.screen(), device.wallet),
        "said": said_of(&device.out, device.wallet, &held(&device.seen)),
    });
    device.out.clear();
    entry
}

/// The id of a case as text: a string as it is, anything else as JSON says it (`0` is `0`).
fn id_of(case: &J) -> String {
    match &case["id"] {
        J::String(id) => id.clone(),
        other => other.to_string(),
    }
}

fn run_case(case: &J) -> J {
    let boot_json = &case["boot"];
    let id = id_of(case);
    let clock = Arc::new(AtomicU64::new(boot_json["clock_ns"].as_u64().unwrap_or(0)));
    let mut device = match boot(Spec::load(), boot_json, clock.clone(), &id) {
        Ok(device) => device,
        Err(why) => return json!({ "unreachable": why }),
    };
    let mut trace = Vec::new();
    let geometry = geometry_of(device.session.screen());
    let mut last_screen = J::Null;
    let mut booted = json!({ "t": "boot", "state": boot_json["state"], "wallet": boot_json["wallet"] });
    // how the real wallet was brought up, said where the trace begins
    if let Some(up) = device.wallet_up.take() {
        booted["wallet_up"] = up;
    }
    trace.push(observe(&mut device, 0, booted, None, false, &mut last_screen));
    let Some(events) = case["events"].as_array() else {
        return json!({ "unreachable": "events: a list" });
    };
    let mut finger_down = false;
    for (index, event) in events.iter().enumerate() {
        let step = index + 1;
        let mut taken = event.clone();
        let kind = event["t"].as_str().unwrap_or("");
        let pointer_event = match kind {
            "reset" => {
                device = match boot(Spec::load(), boot_json, clock.clone(), &id) {
                    Ok(device) => device,
                    Err(why) => return json!({ "unreachable": why, "at_step": step }),
                };
                last_screen = J::Null;
                None
            }
            "clock" => {
                clock.fetch_add(event["ns"].as_u64().unwrap_or(0), Ordering::SeqCst);
                None
            }
            "host" | "console" => {
                let line = event["line"].as_str().unwrap_or("");
                let _ = device.session.command(line.as_bytes(), &mut device.out, &mut device.board);
                None
            }
            "down" | "move" => match reading_of(&device, event) {
                Err(what) => {
                    taken["unresolved"] = J::String(what);
                    None
                }
                Ok(None) => return json!({ "unreachable": format!("event {kind:?} names no point") }),
                Ok(Some((x, y))) => {
                    taken["x"] = json!(x);
                    taken["y"] = json!(y);
                    device.session.touch(&mut device.pointer, &mut device.slide, Some(Sample { x, y }), &mut device.out)
                }
            },
            "up" | "poll" => device.session.touch(&mut device.pointer, &mut device.slide, None, &mut device.out),
            other => return json!({ "unreachable": format!("unknown event {other:?}"), "at_step": step }),
        };
        if let Some(event) = pointer_event {
            finger_down = event.phase == Phase::Down || (event.phase == Phase::Move && finger_down);
        }
        trace.push(observe(&mut device, step, taken, pointer_event, finger_down, &mut last_screen));
    }
    let injected = events.iter().any(|e| e["t"] == "console");
    json!({ "v": 1, "events": events.len(), "console_injected": injected, "geometry": geometry, "trace": trace })
}

thread_local! {
    /// what the last panic said: an answer says it, a run never keeps a panic to itself
    static PANIC: RefCell<String> = const { RefCell::new(String::new()) };
}

fn main() {
    std::panic::set_hook(Box::new(|info| {
        let payload = info.payload();
        let text = payload.downcast_ref::<&str>().map(|s| s.to_string())
            .or_else(|| payload.downcast_ref::<String>().cloned())
            .unwrap_or_else(|| "a panic with no message".to_string());
        PANIC.with(|held| *held.borrow_mut() = format!("{} ({})", text,
            info.location().map(|l| format!("{}:{}", l.file(), l.line())).unwrap_or_default()));
    }));
    let stdin = io::stdin();
    let mut out = io::BufWriter::new(io::stdout().lock());
    for line in stdin.lock().lines() {
        let line = line.unwrap_or_default();
        if line.trim().is_empty() {
            continue;
        }
        let case: J = match serde_json::from_str(&line) {
            Ok(case) => case,
            Err(why) => {
                let _ = writeln!(out, "{}", json!({ "id": J::Null, "answer": { "unreachable": format!("not JSON: {why}") } }));
                continue;
            }
        };
        let id = case["id"].clone();
        let answer = match case["cmd"].as_str() {
            Some("hello") => json!({ "commands": ["touch_seq"], "v": 1, "seam": "Session::touch", "wallet": ["vector", "real"] }),
            Some("touch_seq") => std::panic::catch_unwind(|| run_case(&case))
                .unwrap_or_else(|_| json!({ "panic": PANIC.with(|held| held.borrow().clone()) })),
            _ => json!({ "unreachable": "unknown command" }),
        };
        let _ = writeln!(out, "{}", json!({ "id": id, "answer": answer }));
        let _ = out.flush();
    }
}

