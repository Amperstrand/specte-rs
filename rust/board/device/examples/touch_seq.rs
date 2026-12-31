//! The side of the port in a differential run of TOUCH (SPECTER-DIFF-FUZZ, specte-rs#442
//! c8249448863; amperstrand-ops#761): one JSON case per line in, one answer per line out.
//!
//! A case is a sequence of real pointer readings, each given to [`Session::touch`] — the seam
//! the board's loop and the framebuffer window feed ([`pointer`], `examples/window.rs`) — against
//! a device booted fresh for the case, with what the device says of its screen after every
//! event, and the panel read empty right after that, as the board's loop reads it after it
//! answers the console (`observe`). Nothing is injected as an action or as text: a key is reached by its place on the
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
//! `boot.frontend` names the frontend the device boots — the names the host's tier gives its
//! `--profile` (`tools/differential/touch.py`), said once: `specter-diy` (also `specter`), the
//! default, the model on `boot.state` as before; or `seedsigner`, the SeedSigner frontend
//! (`specte_seedsigner::Ui`, booted as `examples/loopback/common.rs` boots it), built with the
//! feature `seedsigner` of the device crate. A build without it answers `driver-gap: frontend
//! "seedsigner": …`, never a panic. The SeedSigner UI boots to its own first screen (Home):
//! `boot.state` means nothing to it and is not read, `boot.vars` gives the network alone and
//! `boot.wallet` the wallet behind its `Crypto` seam, as for the model. The boot entry of the
//! trace says the frontend (`frontend`, beside the event: the event as taken is what a
//! comparison with the legacy reads), its `state` is null for the SeedSigner frontend, and that
//! frontend's answer carries `geometry_end`, the controls of the screen the case ended on — a
//! host reaches a screen of it by a way of real taps, and draws from what it reached. `hello`
//! says which frontends the build has (`frontends`) and the display of each (`display`).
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
use specte_device::{Board, Frontend, Session, SEEDSIGNER_NOT_BUILT};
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
const DERIVATION_KEY: &[u8] = b"specter-diff-fuzz";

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

/// The frontend a case boots (`boot.frontend`): `specter-diy` (also `specter`), the default —
/// the model on the screen the case names, as before; or `seedsigner`, the SeedSigner frontend.
/// Built with the feature `seedsigner` of the device crate, and a gap without it — never a
/// panic, whatever the case says.
fn frontend_of(boot: &J) -> Result<Frontend, String> {
    let named = match &boot["frontend"] {
        J::Null => "specter-diy",
        J::String(text) => text.trim(),
        other => return Err(format!("driver-gap: frontend {other}: `specter-diy` or `seedsigner`")),
    };
    if !Frontend::SeedSigner.built() && named.eq_ignore_ascii_case("seedsigner") {
        return Err(format!("driver-gap: frontend \"seedsigner\": {SEEDSIGNER_NOT_BUILT}"));
    }
    match Frontend::from_name(named) {
        Some(frontend) => Ok(frontend),
        None => Err(format!("driver-gap: frontend {named:?}: `specter-diy` or `seedsigner`")),
    }
}

/// The SeedSigner frontend on the wallet the case names, as the loopback boots it
/// (`examples/loopback/common.rs`, `seedsigner_session`): `Ui::new` on the panel of its theme
/// (240 by 240), on the network the case's, else the spec's default ([`network_name`]). Built
/// with the feature `seedsigner`; without it [`frontend_of`] says the gap before this is asked.
#[cfg(feature = "seedsigner")]
fn seedsigner_session(crypto: Box<dyn Crypto>, clock: Arc<AtomicU64>, network: &str) -> Result<Session, String> {
    Ok(Session::with_seedsigner(specte_seedsigner::Ui::new(
        crypto,
        Box::new(SharedClock(clock)),
        network,
        specte_seedsigner::theme::WIDTH,
        specte_seedsigner::theme::HEIGHT,
    )))
}

#[cfg(not(feature = "seedsigner"))]
fn seedsigner_session(_crypto: Box<dyn Crypto>, _clock: Arc<AtomicU64>, _network: &str) -> Result<Session, String> {
    // not reached: `frontend_of` says the gap first; said all the same, never a panic
    Err(format!("driver-gap: frontend \"seedsigner\": {SEEDSIGNER_NOT_BUILT}"))
}

/// The device of a case, booted on `boot.state` with the wallet `boot.wallet` names — or, with
/// `boot.frontend = "seedsigner"`, the SeedSigner frontend on that wallet, from its Home screen
/// ([`frontend_of`]).
fn boot(spec: Spec, boot: &J, clock: Arc<AtomicU64>, id: &str) -> Result<Device, String> {
    let frontend = frontend_of(boot)?;
    // The Specter-DIY frontend starts on the screen the case names. The SeedSigner frontend
    // boots to its own first screen: `boot.state` means nothing to it and is not read.
    let state = match frontend {
        Frontend::Specter => {
            let Some(state) = boot["state"].as_str() else {
                return Err("boot.state: the screen the device starts on".into());
            };
            state
        }
        Frontend::SeedSigner => "seedsigner",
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
    let session = match frontend {
        Frontend::Specter => {
            let model = Model::with_crypto(spec, state, vars, Box::new(SharedClock(clock)), crypto);
            // a screen the real wallet refused while it opened is not shown half: said as the gap
            let refused: Vec<String> = held(&seen).refusals.clone();
            if let Some(why) = refused.first() {
                return Err(format!("driver-gap: wallet {state}: the real wallet refused as the screen opened: {why}"));
            }
            Session::new(model)
        }
        // the UI's first screen asks the wallet nothing: there is no half-shown screen to refuse
        Frontend::SeedSigner => seedsigner_session(crypto, clock, &network_name(&spec, &vars))?,
    };
    Ok(Device {
        session,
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
///
/// After the query the panel is read once more, empty: the loop of the board reads it right
/// after it answers the console, and `shown` arms the device's stale-press rule (`finger_unread`,
/// `Session::touch`, #515) until a reading finds no finger. Without that reading the executor's
/// own query refused every first press of the tier — a poll, a press and its lift never tapped
/// (measured 2026-12-31: diag2-1, the control, ten digits of the PIN pad and not one entered;
/// plants-1b: the directed delete case never reached the delete key and the masked pad never
/// held two different digits, so two plants survived a tier that had not exercised them). The
/// reading is the board's, not a tap: with no finger down it makes no event and says nothing.
fn observe(device: &mut Device, step: usize, event: J, pointer_event: Option<specte_device::pointer::PointerEvent>, finger_down: bool, last_screen: &mut J) -> J {
    let mut said = Vec::new();
    let queried = !finger_down;
    if queried {
        let _ = device.session.command(br#"{"cmd":"screen"}"#, &mut said, &mut device.board);
        if let Some(found) = said.iter().filter_map(|line| serde_json::from_str::<J>(line).ok()).find(|e| e["event"] == "screen") {
            *last_screen = found;
        }
        // One empty reading after the query: the board's own next loop iteration (no finger is
        // down — `queried` — so it is no lift). Measured without it, 2026-12-31, HP job
        // toracle-7: 3 taps in 261 lifts where the legacy oracle made 134 in 193, and 58 of 74
        // "divergences" were digits the port never typed.
        let _ = device.session.touch(&mut device.pointer, &mut device.slide, None, &mut device.out);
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
    // the SeedSigner frontend boots to its own first screen: a state the case may name means nothing to it
    let state = match device.session.frontend() {
        Frontend::Specter => boot_json["state"].clone(),
        Frontend::SeedSigner => J::Null,
    };
    let mut booted = json!({ "t": "boot", "state": state, "wallet": boot_json["wallet"] });
    // how the real wallet was brought up, said where the trace begins
    if let Some(up) = device.wallet_up.take() {
        booted["wallet_up"] = up;
    }
    trace.push(observe(&mut device, 0, booted, None, false, &mut last_screen));
    // which frontend the device boots, said of the boot entry itself and not inside its
    // `event`: the event as taken is what a comparison with the legacy reads
    // (tools/differential/touch_oracle.py, normalise), and the legacy has no such field
    trace[0]["frontend"] = json!(device.session.frontend().name());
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
                // the device booted again: its pointer is new and holds no finger, whatever the
                // one before held. Kept down, it left the reset's own step unqueried and
                // `screen: null` (toracle-7) — and that was also the one path by which a tap
                // ever landed before the reading above existed (plants-1b: every landed tap had
                // `seq: 1`, no query before it)
                finger_down = false;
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
    let mut answer = json!({ "v": 1, "events": events.len(), "console_injected": injected, "geometry": geometry, "trace": trace });
    if device.session.frontend() == Frontend::SeedSigner {
        // the controls of the screen the case ended on, said apart as `geometry` is: this
        // frontend boots to Home alone, and a host reaches its other screens by real taps
        answer["geometry_end"] = geometry_of(device.session.screen());
    }
    answer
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
            Some("hello") => {
                // which frontends this build has, and the display each draws on: the host's tier
                // asks before it draws a case for a frontend (`touch.py --profile`)
                let mut frontends = vec![Frontend::Specter];
                #[cfg(feature = "seedsigner")]
                frontends.push(Frontend::SeedSigner);
                let display: BTreeMap<&str, (u32, u32)> =
                    frontends.iter().map(|f| (f.name(), specte_device::display_of(*f))).collect();
                json!({
                    "commands": ["touch_seq"],
                    "v": 1,
                    "seam": "Session::touch",
                    "wallet": ["vector", "real"],
                    "frontends": frontends.iter().map(|f| f.name()).collect::<Vec<_>>(),
                    "display": display,
                })
            }
            Some("touch_seq") => std::panic::catch_unwind(|| run_case(&case))
                .unwrap_or_else(|_| json!({ "panic": PANIC.with(|held| held.borrow().clone()) })),
            _ => json!({ "unreachable": "unknown command" }),
        };
        let _ = writeln!(out, "{}", json!({ "id": id, "answer": answer }));
        let _ = out.flush();
    }
}

/// The real wallet behind `boot.wallet = "real"`, held to what the brief of the lane asks of
/// it: the same id boots the same wallet and another id another; the states the recorded
/// answers boot, it boots, or says the gap; a name it does not know is refused; a long
/// sequence never panics; and nothing the wallet derives reaches a trace.
#[cfg(test)]
mod tests {
    use super::*;

    /// The modes of the touch tier (`tools/differential/touch.py`, `MODES`): screens that
    /// need no key.
    const MODES: [&str; 10] = [
        "input.passphrase",
        "wallet.rename",
        "storage.name",
        "wallet.name_input",
        "pin.enter",
        "pin.setup.choose",
        "numeric.account",
        "derivation.input",
        "mnemonic.recover",
        "mnemonic.new",
    ];

    fn case(id: &str, state: &str, wallet: &str, vars: J, events: Vec<J>) -> J {
        json!({"id": id, "cmd": "touch_seq", "v": 1,
               "boot": {"state": state, "vars": vars, "wallet": wallet, "clock_ns": 0},
               "events": events})
    }

    fn run(id: &str, state: &str, wallet: &str, vars: J) -> J {
        run_case(&case(id, state, wallet, vars, Vec::new()))
    }

    fn boots(answer: &J) -> bool {
        answer.get("trace").is_some()
    }

    fn gap(answer: &J) -> Option<String> {
        answer["unreachable"].as_str().map(str::to_string)
    }

    /// The words of a case's wallet, made the way the boot makes them.
    fn words_of(id: &str) -> Vec<String> {
        let mut real = RealCrypto::with_entropy(Network::Regtest, Box::new(CaseEntropy(case_entropy(id))));
        real.generate(12)
            .unwrap_or_default()
            .split_whitespace()
            .map(str::to_string)
            .collect()
    }

    /// Every string of a value but the digests the trace carries for a text.
    fn strings_of(value: &J, out: &mut Vec<String>) {
        match value {
            J::Object(map) => {
                for (key, value) in map {
                    if key != "sha256" {
                        strings_of(value, out);
                    }
                }
            }
            J::Array(items) => items.iter().for_each(|item| strings_of(item, out)),
            J::String(text) => out.push(text.clone()),
            _ => {}
        }
    }

    fn words_in(text: &str) -> impl Iterator<Item = &str> {
        text.split(|c: char| !c.is_alphanumeric()).filter(|word| !word.is_empty())
    }

    /// A run of 32 hexadecimal characters or more: a seed, a key, a digest that is not ours.
    fn has_hex_run(text: &str) -> bool {
        text.split(|c: char| !c.is_ascii_hexdigit()).any(|run| run.len() >= 32)
    }

    /// A run of 26 base-58 characters or more with a digit and a letter: a key, an address,
    /// a signature.
    fn has_base58_run(text: &str) -> bool {
        text.split(|c: char| !(c.is_ascii_alphanumeric() && !matches!(c, '0' | 'O' | 'I' | 'l')))
            .filter(|run| run.len() >= 26)
            .any(|run| run.chars().any(|c| c.is_ascii_digit()) && run.chars().any(|c| c.is_ascii_alphabetic()))
    }

    struct Lcg(u64);

    impl Lcg {
        fn next(&mut self) -> u64 {
            self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            self.0 >> 33
        }
    }

    /// A long sequence over the screen a probe booted: taps on its keys and buttons by name,
    /// raw moves, clocks, polls, requests of the host, and boots again — what the generator
    /// of the host draws, from a seed and nothing else.
    fn long_sequence(probe: &J, seed: u64, length: usize) -> Vec<J> {
        let names = |kind: &str| -> Vec<String> {
            probe["geometry"][kind]
                .as_array()
                .map(|rows| {
                    rows.iter()
                        .filter_map(|row| row[4].as_str())
                        .filter(|name| !name.is_empty())
                        .map(str::to_string)
                        .collect()
                })
                .unwrap_or_default()
        };
        let keys = names("keys");
        let buttons = names("buttons");
        let mut rng = Lcg(seed);
        let mut events = vec![json!({"t": "poll"})];
        let hosts = ["fingerprint", "xpub", "bogus", ""];
        for _ in 0..length {
            let one = match rng.next() % 12 {
                0..=4 if !keys.is_empty() => {
                    let key = keys[(rng.next() as usize) % keys.len()].clone();
                    vec![json!({"t": "down", "key": key, "at": "center"}), json!({"t": "up"})]
                }
                5..=6 if !buttons.is_empty() => {
                    let button = buttons[(rng.next() as usize) % buttons.len()].clone();
                    vec![json!({"t": "down", "button": button, "at": "center"}), json!({"t": "up"})]
                }
                7 => vec![json!({"t": "clock", "ns": 450_000_000})],
                8 => vec![json!({"t": "poll"})],
                9 => {
                    let line = hosts[(rng.next() as usize) % hosts.len()];
                    vec![json!({"t": "host", "line": line})]
                }
                10 => vec![
                    json!({"t": "move", "x": (rng.next() % 480) as i64, "y": (rng.next() % 800) as i64}),
                    json!({"t": "up"}),
                ],
                _ => vec![json!({"t": "reset"})],
            };
            events.extend(one);
        }
        events
    }

    #[test]
    fn the_same_id_boots_the_same_wallet_and_another_id_another() {
        assert_eq!(case_entropy("touch-a"), case_entropy("touch-a"));
        assert_ne!(case_entropy("touch-a"), case_entropy("touch-b"));
        assert_eq!(case_entropy("").len(), 16);
        let first = run("touch-2026-12-31-0001", "pin.enter", "real", json!({}));
        let again = run("touch-2026-12-31-0001", "pin.enter", "real", json!({}));
        let other = run("touch-2026-12-31-0002", "pin.enter", "real", json!({}));
        assert!(boots(&first), "{first}");
        assert!(boots(&again), "{again}");
        assert!(boots(&other), "{other}");
        let up = |answer: &J| answer["trace"][0]["event"]["wallet_up"].clone();
        assert_eq!(up(&first), up(&again));
        assert_ne!(up(&first)["fingerprint"], up(&other)["fingerprint"]);
        // the fingerprint of the master key is eight characters, said as its digest alone
        assert_eq!(up(&first)["fingerprint"]["len"], json!(8));
        assert_eq!(up(&first)["fingerprint"]["redacted"], json!(true));
        assert_eq!(up(&first)["fingerprint"]["sha256"].as_str().map(str::len), Some(64));
        assert_eq!(up(&first)["words"]["redacted"], json!(true));
        // the spec's default network, the one the model takes when the case says none
        assert_eq!(up(&first)["net"], "main");
        assert_eq!(first["trace"][0]["widgets"], again["trace"][0]["widgets"]);
        // a reset boots the same wallet again, from the same id
        let reset = run_case(&case("touch-2026-12-31-0001", "pin.enter", "real", json!({}), vec![json!({"t": "reset"})]));
        assert!(boots(&reset), "{reset}");
        assert_eq!(reset["trace"][1]["event"]["t"], "reset");
        assert_eq!(reset["trace"][0]["widgets"], reset["trace"][1]["widgets"]);
    }

    #[test]
    fn real_boots_the_states_vector_boots_and_says_gap_where_the_wallet_refuses() {
        let spec = Spec::load();
        let mut compared = 0;
        let mut gaps: Vec<(String, String)> = Vec::new();
        for state in spec.states.keys() {
            let vector = match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| run("states", state, "vector", json!({})))) {
                // what the recorded answers do not boot is not compared: the tier never boots it
                Ok(answer) if boots(&answer) => answer,
                _ => continue,
            };
            let real = match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| run("states", state, "real", json!({})))) {
                Ok(answer) => answer,
                Err(_) => panic!("the real wallet panics booting {state}, which the recorded answers boot"),
            };
            if let Some(why) = gap(&real) {
                assert!(why.starts_with("driver-gap: wallet"), "{state}: {why}");
                gaps.push((state.clone(), why));
                continue;
            }
            // the screen is the same screen: its template, its keys and its buttons
            for field in ["template", "keys", "buttons"] {
                assert_eq!(
                    real["trace"][0]["widgets"][field],
                    vector["trace"][0]["widgets"][field],
                    "{state}: {field} differs between the recorded answers and the real wallet"
                );
            }
            compared += 1;
        }
        eprintln!("touch_seq: {compared} states boot with the real wallet as with the recorded answers; gaps: {gaps:?}");
        assert!(compared >= MODES.len(), "{compared} states compared");
        // the modes of the tier need no key: each boots with the real wallet, the wallet said
        for state in MODES {
            let real = run("states", state, "real", json!({}));
            assert!(boots(&real), "{state}: {real}");
            assert_eq!(real["trace"][0]["event"]["wallet_up"]["words"]["redacted"], json!(true), "{state}");
            assert_eq!(real["trace"][0]["event"]["wallet"], "real");
        }
    }

    #[test]
    fn a_wallet_of_another_name_is_still_refused() {
        for name in ["recorded", "Real", "", "specte-wallet"] {
            let answer = run("x", "pin.enter", name, json!({}));
            assert_eq!(gap(&answer), Some(format!("driver-gap: wallet {name:?} is not wired to the loopback here")));
        }
        // a network the real wallet does not know is a gap too — never another network in silence
        let answer = run("x", "pin.enter", "real", json!({"network": "magic"}));
        assert!(gap(&answer).unwrap_or_default().starts_with("driver-gap: wallet network \"magic\""), "{answer}");
        // with no wallet named, the recorded answers: the screen of before
        let named = run_case(&case("x", "pin.enter", "vector", json!({}), Vec::new()));
        let unnamed = run_case(&json!({"id": "x", "cmd": "touch_seq", "v": 1, "boot": {"state": "pin.enter", "vars": {}, "clock_ns": 0}, "events": []}));
        assert_eq!(named["trace"][0]["widgets"], unnamed["trace"][0]["widgets"]);
        assert_eq!(named["geometry"], unnamed["geometry"]);
        assert_eq!(unnamed["trace"][0]["event"]["wallet"], J::Null);
    }

    #[test]
    fn a_long_sequence_with_the_real_wallet_never_panics() {
        for (state, seed) in [("pin.enter", 7), ("input.passphrase", 11), ("mnemonic.recover", 13), ("wallet.rename", 17)] {
            let probe = run("long", state, "real", json!({}));
            assert!(boots(&probe), "{state}: {probe}");
            let events = long_sequence(&probe, seed, 400);
            let answer = run_case(&case("long", state, "real", json!({}), events));
            assert!(answer.get("panic").is_none(), "{state}: {}", answer["panic"]);
            assert!(boots(&answer), "{state}: {answer}");
            let steps = answer["trace"].as_array().map(Vec::len);
            let wanted = answer["events"].as_u64().map(|n| n as usize + 1);
            assert_eq!(steps, wanted, "{state}: one entry per event and one for the boot");
        }
    }

    /// Hex, lowercase.
    fn hex(bytes: &[u8]) -> String {
        bytes.iter().map(|b| format!("{b:02x}")).collect()
    }

    #[test]
    fn the_derivation_is_the_documented_one_on_both_sides() {
        // HMAC-SHA256 through the hash functions the wallet links, held to RFC 4231 (cases 1, 2, 3, 6)
        for (key, data, want) in [
            ([0x0b; 20].as_slice(), &b"Hi There"[..], "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7"),
            (b"Jefe".as_slice(), &b"what do ya want for nothing?"[..], "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"),
            ([0xaa; 20].as_slice(), &[0xdd; 50][..], "773ea91e36800e46854db8ebd09181a72959098b3ef8c122d9635514ced565fe"),
            ([0xaa; 131].as_slice(), &b"Test Using Larger Than Block-Size Key - Hash Key First"[..], "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54"),
        ] {
            assert_eq!(hex(&hmac_sha256(key, data)), want);
        }
        // the entropy of an id is what the host derives (tools/differential/real_wallet.py) and
        // what OpenSSL gives for HMAC-SHA256(`specter-diff-fuzz`, the id). Until 2026-12-31 the key
        // here read `specte-diff-fuzz` — one letter short of its own documentation — so the two
        // writings of the derivation never met (recon-b-parity2, recon-c-hmac: the engine was
        // right, the key was not)
        assert_eq!(hex(&case_entropy("touch-2026-12-31-0001")), "3428d69ff1e27cebbe18c11539194ceb");
        assert_eq!(hex(&case_entropy("0")), "2a323ec912a997949465da91f78884eb");
        // BIP-39's own vector: 128 zero bits are eleven times abandon, then about
        let zero = RealCrypto::with_entropy(Network::Regtest, Box::new(CaseEntropy([0u8; 16]))).generate(12).expect("twelve words of zero entropy");
        assert_eq!(zero, "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about");
    }

    #[test]
    fn with_the_real_wallet_no_word_of_the_key_and_no_key_material_reaches_the_trace() {
        let id = "touch-2026-12-31-0042";
        let words = words_of(id);
        assert_eq!(words.len(), 12, "sixteen bytes make twelve words");
        // the words are a key the real wallet loads; the fingerprint of its master key is eight hex characters
        let log = Arc::new(Mutex::new(Seen::default()));
        let mut real = RealCrypto::with_entropy(Network::Regtest, Box::new(CaseEntropy(case_entropy(id))));
        real.load_mnemonic(&words.join(" ")).expect("the words of the case load");
        let fingerprint = real.answer("fingerprint", "", "regtest").expect("unlocked");
        assert_eq!(fingerprint.len(), 8);
        let seam = Seam { seen: log.clone(), inner: Box::new(real) };
        let said = seam.answer("fingerprint", "", "regtest").expect("answered through the seam");
        assert_eq!(said, fingerprint);
        // a line the device said that is the wallet's answer is its length and its digest
        let line = said_of(&[fingerprint.clone()], "real", &held(&log));
        assert_eq!(line, vec![json!({"redacted": true, "len": 8, "sha256": sha256_hex(&fingerprint)})]);
        // an event of the device stays, with the answer of the host it carries redacted
        let host = format!(r#"{{"event":"host","seq":3,"result":"{fingerprint}"}}"#);
        let kept = redact_line(&host, &held(&log));
        assert_eq!(kept["event"], "host");
        assert_eq!(kept["seq"], json!(3));
        assert_eq!(kept["result"], json!({"redacted": true, "len": 8, "sha256": sha256_hex(&fingerprint)}));
        assert_eq!(redact_line(r#"{"event":"ack","cmd":"click","ok":true,"seq":4}"#, &held(&log))["ok"], json!(true));
        // with the recorded answers a line is said as it is
        assert_ne!(said_of(&[fingerprint.clone()], "vector", &Seen::default())[0]["redacted"], json!(true));
        // SHA-256("abc"), the vector of FIPS 180-2: the digest is the standard one
        assert_eq!(sha256_hex("abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        // and the whole answer of a long run over four states carries none of it. A panic of
        // the model is the port's own finding, not this test's: it is held to be the same with
        // the recorded answers as with the real wallet, and said (the xpub screen, asked by the
        // host, sends the model to a state the spec does not have — with either wallet).
        let mut model_panics = Vec::new();
        let mut carried = 0;
        for (state, seed) in [("pin.enter", 7), ("input.passphrase", 11), ("xpub", 13), ("wallet.address", 19)] {
            let vars = json!({"network": "regtest"});
            // the probe is a boot of the screen with the real wallet: a panic of the model here
            // is the port's finding when the recorded answers panic the same way (said below),
            // and this test's when they do not. Measured, recon-b-parity2 and recon-c-hmac: the
            // model panicked in snapshot() at one of these boots, and the panic escaped this
            // unwrapped call (lib.rs:431: a state the spec does not have)
            let probe = match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| run(id, state, "real", vars.clone()))) {
                Ok(probe) => probe,
                Err(_) => match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| run(id, state, "vector", vars.clone()))) {
                    Ok(_) => panic!("{state}: the model panics booting with the real wallet and not with the recorded answers"),
                    Err(_) => {
                        model_panics.push(format!("{state}: either wallet, at the boot"));
                        continue;
                    }
                },
            };
            assert!(boots(&probe), "{state}: {probe}");
            let events = long_sequence(&probe, seed, 300);
            let real = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| run_case(&case(id, state, "real", vars.clone(), events.clone()))));
            let vector = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| run_case(&case(id, state, "vector", vars, events.clone()))));
            let (answer, vector) = match (real, vector) {
                (Err(_), Err(_)) => {
                    model_panics.push(format!("{state}: either wallet"));
                    continue;
                }
                (Ok(answer), Ok(vector)) => (answer, vector),
                // the recorded answers alone send the model there (their recorded xpub is
                // answered where the real wallet refuses): the labels of the screens are read
                // without the requests of the host, and the finding is said
                (Ok(answer), Err(_)) => {
                    let quiet: Vec<J> = events.iter().filter(|e| !matches!(e["t"].as_str(), Some("host" | "console"))).cloned().collect();
                    let labels_of = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| run_case(&case(id, state, "vector", json!({"network": "regtest"}), quiet)))).unwrap_or(J::Null);
                    model_panics.push(format!("{state}: the recorded answers alone, under a request of the host"));
                    (answer, labels_of)
                }
                (Err(_), Ok(_)) => panic!("{state}: the model panics with the real wallet and not with the recorded answers"),
            };
            assert!(boots(&answer), "{state}: {answer}");
            carried += 1;
            let mut texts = Vec::new();
            strings_of(&answer, &mut texts);
            // the words of the key, whole, are not in it — a word the screen says with the recorded answers is a label
            let mut labels = Vec::new();
            strings_of(&vector, &mut labels);
            let labels: Vec<&str> = labels.iter().flat_map(|text| words_in(text.as_str())).collect();
            for word in words.iter().filter(|word| word.len() >= 3) {
                if labels.contains(&word.as_str()) {
                    continue;
                }
                let found: Vec<&String> = texts.iter().filter(|text| words_in(text.as_str()).any(|w| w == word)).collect();
                assert!(found.is_empty(), "{state}: a word of the key is in the trace ({} texts)", found.len());
            }
            let shaped: Vec<&String> = texts.iter().filter(|text| has_hex_run(text.as_str()) || has_base58_run(text.as_str())).collect();
            assert!(shaped.is_empty(), "{state}: key material shaped in the trace ({} texts)", shaped.len());
            assert!(!texts.iter().any(|text| text.contains(&fingerprint)), "{state}: the fingerprint of the key is in the trace");
            // every text area is redacted and carries its digest; the lengths and masks the invariants read are there
            for step in answer["trace"].as_array().into_iter().flatten() {
                for area in step["widgets"]["areas"].as_array().into_iter().flatten() {
                    assert_eq!(area["redacted"], json!(true), "{state}: an area is not redacted");
                    assert_eq!(area["sha256"].as_str().map(str::len), Some(64), "{state}: an area carries no digest");
                    assert!(area.get("masked").is_some() && area.get("len").is_some() && area.get("print").is_some(), "{state}: an area lost what the invariants read");
                }
            }
        }
        eprintln!("touch_seq: the model panics under the same events with either wallet on {model_panics:?}; the redaction held on {carried} states");
        assert!(carried >= 2, "the redaction was held on {carried} states only");
    }

    /// A case that names no frontend, or names `specter-diy`, is the case of before: the same
    /// trace and the same geometry, and the boot entry says the frontend and nothing more. A
    /// name that is no frontend is the gap, never a panic.
    #[test]
    fn the_specter_arm_is_what_it_was_and_says_its_frontend() {
        let events = json!([{"t": "poll"}, {"t": "down", "key": "5", "at": "center"}, {"t": "up"}]);
        let case = |frontend: Option<&str>| {
            let mut boot = json!({"state": "pin.enter", "vars": {}, "wallet": "vector", "clock_ns": 0});
            if let Some(frontend) = frontend {
                boot["frontend"] = json!(frontend);
            }
            json!({"id": "x", "cmd": "touch_seq", "v": 1, "boot": boot, "events": events})
        };
        let plain = run_case(&case(None));
        let named = run_case(&case(Some("specter-diy")));
        assert!(boots(&plain) && boots(&named), "{plain}");
        assert_eq!(named, plain, "a case that names the frontend it boots is the case that does not");
        assert_eq!(named["trace"][0]["frontend"], "specter-diy");
        assert_eq!(named["trace"][0]["event"]["state"], "pin.enter");
        // the frontend is said beside the event, never in it: the event as taken is compared
        assert!(named["trace"][0]["event"].get("frontend").is_none());
        // and no screen at the end is said apart: the model's screen is the boot's (`geometry`)
        assert!(named.get("geometry_end").is_none());
        assert_eq!(run_case(&case(Some("specter"))), named);
        for name in ["krux", ""] {
            let answer = run_case(&case(Some(name)));
            assert_eq!(gap(&answer), Some(format!("driver-gap: frontend {name:?}: `specter-diy` or `seedsigner`")));
        }
        // the name in any case: a gap in a build without the frontend (measured, recon-c-frontends:
        // the first version of this assertion held in both builds), the UI in a build with it
        #[cfg(not(feature = "seedsigner"))]
        {
            let answer = run_case(&case(Some("SeedSigner")));
            assert_eq!(gap(&answer).unwrap_or_default().starts_with("driver-gap: frontend \"seedsigner\""), true, "{answer}");
        }
        #[cfg(feature = "seedsigner")]
        {
            let answer = run_case(&case(Some("SeedSigner")));
            assert!(gap(&answer).is_none(), "{answer}");
            assert_eq!(answer["trace"][0]["frontend"], "seedsigner");
        }
        let answer = run_case(&json!({"id": "x", "cmd": "touch_seq", "v": 1, "boot": {"frontend": 5, "state": "pin.enter", "vars": {}, "wallet": "vector", "clock_ns": 0}, "events": events}));
        assert_eq!(gap(&answer), Some("driver-gap: frontend 5: `specter-diy` or `seedsigner`".into()));
        // the model still wants its screen: a Specter case with no state is refused as before
        let answer = run_case(&json!({"id": "x", "cmd": "touch_seq", "v": 1, "boot": {"frontend": "specter-diy", "vars": {}, "wallet": "vector", "clock_ns": 0}, "events": events}));
        assert_eq!(gap(&answer), Some("boot.state: the screen the device starts on".into()));
    }

    /// Without the feature `seedsigner` a case that names the SeedSigner frontend is the gap the
    /// build owes, said with the name of the feature.
    #[cfg(not(feature = "seedsigner"))]
    #[test]
    fn without_the_feature_the_seedsigner_frontend_is_a_gap() {
        let answer = run_case(&json!({"id": "x", "cmd": "touch_seq", "v": 1, "boot": {"frontend": "seedsigner", "state": "home", "wallet": "vector", "clock_ns": 0}, "events": []}));
        assert_eq!(gap(&answer), Some(format!("driver-gap: frontend \"seedsigner\": {SEEDSIGNER_NOT_BUILT}")));
    }

    /// The SeedSigner frontend behind the executor (the feature `seedsigner`): the same case
    /// boots the same UI; a tap lands through `Session::touch` on the control it names, by its
    /// place on the screen, and brings the screen the UI says it does; `boot.state` moves
    /// nothing; a reset is Home again; and nothing the wallet derives reaches a trace.
    #[cfg(feature = "seedsigner")]
    mod seedsigner {
        use super::*;

        fn ss(id: &str, boot: J, events: Vec<J>) -> J {
            run_case(&json!({"id": id, "cmd": "touch_seq", "v": 1, "boot": boot, "events": events}))
        }

        fn names(widgets: &J, kind: &str) -> Vec<String> {
            // a step's widgets carry a control as an object with `text`; the boot's geometry as [x, y, w, h, text]
            widgets[kind].as_array().into_iter().flatten().map(|item| match kind {
                "buttons" if item.is_object() => item["text"].as_str().unwrap_or_default().to_string(),
                "buttons" => item[4].as_str().unwrap_or_default().to_string(),
                _ => item.as_str().unwrap_or_default().to_string(),
            }).collect()
        }

        /// The rectangle of the control `name` of a `geometry`, as the answer says it.
        fn rect_of(geometry: &J, kind: &str, name: &str) -> (i64, i64, i64, i64) {
            let row = geometry[kind].as_array().into_iter().flatten().find(|r| r[4] == name).unwrap_or_else(|| panic!("no {name:?} in {geometry}"));
            (row[0].as_i64().unwrap(), row[1].as_i64().unwrap(), row[2].as_i64().unwrap(), row[3].as_i64().unwrap())
        }

        fn said_screens(answer: &J, step: usize) -> Vec<String> {
            answer["trace"][step]["said"].as_array().into_iter().flatten().filter(|l| l["event"] == "screen").map(|l| l["screen"].as_str().unwrap_or_default().to_string()).collect()
        }

        #[test]
        fn the_same_case_boots_the_same_ui_and_the_boot_entry_says_so() {
            let boot = json!({"frontend": "seedsigner", "wallet": "vector", "clock_ns": 0});
            let first = ss("touch-2026-12-31-0001", boot.clone(), Vec::new());
            let again = ss("touch-2026-12-31-0001", boot.clone(), Vec::new());
            assert!(boots(&first), "{first}");
            assert_eq!(first, again);
            assert_eq!(first["trace"][0]["frontend"], "seedsigner");
            // the UI boots to its own first screen: a state the case names means nothing
            assert_eq!(first["trace"][0]["event"]["state"], J::Null);
            let with_state = ss("touch-2026-12-31-0001", json!({"frontend": "seedsigner", "state": "pin.enter", "wallet": "vector", "clock_ns": 0}), Vec::new());
            assert_eq!(with_state["trace"][0]["event"]["state"], J::Null);
            assert_eq!(with_state["trace"][0]["widgets"], first["trace"][0]["widgets"]);
            assert_eq!(with_state["geometry"], first["geometry"]);
            // Home (layout.rs, View::Home): the power button of the top bar and four buttons, on 240 by 240
            let home = &first["geometry"];
            let mut buttons = names(home, "buttons");
            buttons.sort();
            assert_eq!(buttons, ["Scan", "Seeds", "Settings", "Tools", "\u{23fb}"]);
            assert!(home["keys"].as_array().unwrap().is_empty(), "{home}");
            for row in home["buttons"].as_array().unwrap() {
                let (x, w) = (row[0].as_i64().unwrap(), row[2].as_i64().unwrap());
                assert!(x >= 0 && x + w <= 240, "{row}");
            }
            assert_eq!(first["trace"][0]["widgets"]["template"], "ss.home");
            // the console hears the screen the UI is on
            assert_eq!(first["trace"][0]["screen"]["screen"], "MainMenuView");
            assert_eq!(first["trace"][0]["screen"]["title"], "Home");
            // nothing was tapped: the screen at the end is the one at the boot
            assert_eq!(first["geometry_end"], first["geometry"]);
            // the real wallet behind the seam as for the model: brought up as the model's is, and said as digest
            let real = ss("touch-2026-12-31-0001", json!({"frontend": "seedsigner", "wallet": "real", "clock_ns": 0}), Vec::new());
            assert!(boots(&real), "{real}");
            assert_eq!(real["trace"][0]["event"]["wallet"], "real");
            assert_eq!(real["trace"][0]["event"]["wallet_up"]["words"]["redacted"], json!(true));
            assert_eq!(real["trace"][0]["widgets"], first["trace"][0]["widgets"]);
        }

        #[test]
        fn a_tap_lands_through_session_touch_on_the_control_it_names() {
            let boot = json!({"frontend": "seedsigner", "wallet": "vector", "clock_ns": 0});
            // "Seeds" with no seed loaded: the UI goes to its Load a Seed screen at once (ui/mod.rs, View::Home)
            let answer = ss("touch-2026-12-31-0002", boot.clone(), vec![json!({"t": "down", "button": "Seeds", "at": "center"}), json!({"t": "up"})]);
            assert!(boots(&answer), "{answer}");
            let (x, y, w, h) = rect_of(&answer["geometry"], "buttons", "Seeds");
            assert_eq!(answer["trace"][1]["event"]["x"], json!(x + w / 2));
            assert_eq!(answer["trace"][1]["event"]["y"], json!(y + h / 2));
            assert_eq!(answer["trace"][1]["pointer"]["phase"], "down");
            assert_eq!(answer["trace"][2]["pointer"]["phase"], "up");
            assert_eq!(answer["trace"][2]["pointer"]["tap"], true);
            // the tap's own screen event, and the executor's query after it, say the screen it brought
            let screens = said_screens(&answer, 2);
            assert!(!screens.is_empty() && screens.iter().all(|s| s == "LoadSeedView"), "{screens:?}");
            let said = answer["trace"][2]["said"].as_array().cloned().unwrap_or_default();
            assert!(said.iter().any(|l| l["event"] == "ack" && l["cmd"] == "click" && l["ok"] == true), "{said:?}");
            let mut buttons = names(&answer["trace"][2]["widgets"], "buttons");
            buttons.sort();
            assert_eq!(buttons, ["Create a seed", "Enter 12-word seed", "Enter 24-word seed", "Scan a SeedQR", "\u{2190}"]);
            assert_eq!(answer["geometry_end"]["buttons"].as_array().unwrap().len(), 5);
            // a press that lands on nothing is silent: outside every control
            let quiet = ss("touch-2026-12-31-0002", boot.clone(), vec![json!({"t": "down", "x": -5, "y": -5}), json!({"t": "up"})]);
            assert_eq!(quiet["trace"][2]["pointer"]["tap"], true);
            assert_eq!(quiet["trace"][2]["widgets"]["template"], "ss.home");
            let said = quiet["trace"][2]["said"].as_array().cloned().unwrap_or_default();
            assert!(!said.iter().any(|l| l["event"] == "ack" && l["cmd"] == "click"), "{said:?}");
            // the way goes on: "Enter 12-word seed" is the mnemonic keyboard, its backspace named DEL
            let (x, y, _, _) = rect_of(&answer["geometry_end"], "buttons", "Enter 12-word seed");
            let way = vec![json!({"t": "down", "button": "Seeds", "at": "center"}), json!({"t": "up"}), json!({"t": "down", "x": x, "y": y}), json!({"t": "up"})];
            let keyboard = ss("touch-2026-12-31-0002", boot.clone(), way.clone());
            assert!(boots(&keyboard), "{keyboard}");
            assert_eq!(keyboard["trace"][4]["pointer"]["tap"], true);
            let screens = said_screens(&keyboard, 4);
            assert!(!screens.is_empty() && screens.iter().all(|s| s == "SeedMnemonicEntryView"), "{screens:?}");
            let mut keys = names(&keyboard["trace"][4]["widgets"], "keys");
            keys.sort();
            assert!(keys.contains(&"DEL".to_string()) && keys.contains(&"a".to_string()), "{keys:?}");
            // a letter pressed by its name is taken — the entry grows by one character — and the
            // delete key takes it back: the premise of the host's `delete-grows`
            let empty = keyboard["trace"][4]["widgets"]["areas"][0]["len"].as_u64().unwrap();
            let mut typed = way.clone();
            typed.extend([json!({"t": "down", "key": "a", "at": "center"}), json!({"t": "up"}), json!({"t": "down", "key": "DEL", "at": "center"}), json!({"t": "up"})]);
            let typed = ss("touch-2026-12-31-0002", boot, typed);
            assert!(boots(&typed), "{typed}");
            assert_eq!(typed["trace"][6]["pointer"]["tap"], true);
            assert_eq!(typed["trace"][6]["widgets"]["areas"][0]["len"].as_u64().unwrap(), empty + 1, "{}", typed["trace"][6]["widgets"]["areas"]);
            assert_eq!(typed["trace"][8]["pointer"]["tap"], true);
            assert_eq!(typed["trace"][8]["widgets"]["areas"][0]["len"].as_u64().unwrap(), empty, "{}", typed["trace"][8]["widgets"]["areas"]);
            // a reset boots the UI again: Home, as it booted
            let reset = ss("touch-2026-12-31-0003", json!({"frontend": "seedsigner", "wallet": "vector", "clock_ns": 0}), vec![json!({"t": "down", "button": "Tools", "at": "center"}), json!({"t": "up"}), json!({"t": "reset"})]);
            let screens = said_screens(&reset, 2);
            assert!(!screens.is_empty() && screens.iter().all(|s| s == "ToolsMenuView"), "{screens:?}");
            assert_eq!(reset["trace"][3]["event"]["t"], "reset");
            assert_eq!(reset["trace"][3]["widgets"], reset["trace"][0]["widgets"]);
        }
    }
}
