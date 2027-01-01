//! specte-wasm: the device application of the board, as a browser module.
//!
//! The very `Session` the window and the loopback run on the host, and the firmware runs on
//! the STM32F469I-DISCO, behind a wasm-bindgen class. The board's seams are the web's:
//!
//! - the panel is a framebuffer of the frontend's size — 480 by 800 for the Specter-DIY
//!   frontend, 240 by 240 for the SeedSigner one (`Emulator::size`) — that the JS side
//!   blits into a canvas;
//! - the touch controller is a call with one reading (x, y, down), the way the window feeds
//!   the mouse in;
//! - the card is a block device over bytes the browser keeps (IndexedDB), formatted with the
//!   `fatfs` of the workspace where the browser inserts an empty one;
//! - the keystore at rest is the flash of the board over bytes the browser keeps
//!   (localStorage), opened with `open_flash` as the board opens it;
//! - the clock is `Date.now()`, and the entropy of a new key is `crypto.getRandomValues`.
//!
//! Everything else is the device's own code, unchanged: the model, the wallet, the renderer,
//! the line protocol, the scanner glue.

#![forbid(unsafe_code)]

use std::sync::{atomic::AtomicBool, Arc, Mutex, OnceLock};

use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use embedded_graphics::prelude::Size;
use serde_json::{json, Value as J};
use specte_card::nor::{offset_for_range, sector_by_number};
use specte_card::{open_flash, BlockDevice, Fat, NorError, Sectors, Stream};
use specte_crypto::{Entropy, Network, RealCrypto};
use specte_device::pointer::{Pointer, Sample, Slide, MOVE_PX};
use specte_device::timed::{Stats, TimedCrypto};
use specte_device::{
    display_of, Board, Flow, Frontend, Scanner, ScannerSaid, ScannerTold, Session, KRUX_NOT_BUILT, SEEDSIGNER_NOT_BUILT,
};
use specte_model::{
    normalize_label, AbsentCard, AbsentKeyStore, Clock, FlashKeyStore, KeyStore, Model,
    RandomBytes, Spec, Storage, Var, VectorCrypto,
};
use specte_render::{draw as draw_screen, Canvas};
use wasm_bindgen::prelude::*;

/// The Specter-DIY frontend's panel; the SeedSigner frontend's is 240 by 240. A device says
/// its own in `Emulator::size`.
pub const WIDTH: usize = 480;
pub const HEIGHT: usize = 800;

/// The commit the spec was compiled from, parsed once for the process: every identity of every
/// device says the same one, and a page that boots device after device (a suite of stories)
/// must not parse the spec's JSON again for each of them only to read it.
fn spec_commit() -> &'static str {
    static COMMIT: OnceLock<String> = OnceLock::new();
    COMMIT.get_or_init(|| Spec::load().legacy_commit.clone())
}

// ----------------------------------------------------------------- web seams

/// The clock of the model: the wall clock of the browser, as `Wallclock` is the host's.
pub struct JsClock;

impl Clock for JsClock {
    fn now_ns(&mut self) -> u64 {
        (js_sys::Date::now() * 1_000_000.0) as u64
    }
}

/// The entropy of a new key, and the random bytes of the keystore at rest:
/// `crypto.getRandomValues`, as `/dev/urandom` is the host's. Where there is no browser
/// (a test harness on a host), a pool the caller seeds stands in, so that a run is the
/// same run every time.
#[derive(Default, Clone)]
pub struct JsRandom {
    pool: Arc<Mutex<Vec<u8>>>,
}

fn fill_random(bytes: &mut [u8], pool: &Arc<Mutex<Vec<u8>>>) -> bool {
    if let Some(window) = web_sys::window() {
        if let Ok(crypto) = window.crypto() {
            if crypto.get_random_values_with_u8_array(bytes).is_ok() {
                return true;
            }
        }
    }
    let mut pool = pool.lock().unwrap_or_else(|held| held.into_inner());
    if pool.len() < bytes.len() {
        return false;
    }
    let rest = pool.split_off(bytes.len());
    bytes.copy_from_slice(&pool);
    *pool = rest;
    true
}

impl Entropy for JsRandom {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        fill_random(bytes, &self.pool)
    }
}

impl RandomBytes for JsRandom {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        fill_random(bytes, &self.pool)
    }
}

// ----------------------------------------------------------------- the card

/// The bytes of a card (or of the flash) the browser keeps, shared between the session and
/// the emulator, so that a device that starts over keeps what was on the card.
#[derive(Clone)]
struct SharedBytes {
    bytes: Arc<Mutex<Vec<u8>>>,
    dirty: Arc<AtomicBool>,
}

impl SharedBytes {
    fn new(bytes: Vec<u8>) -> SharedBytes {
        SharedBytes {
            bytes: Arc::new(Mutex::new(bytes)),
            dirty: Arc::new(AtomicBool::new(false)),
        }
    }

    fn snapshot(&self) -> Vec<u8> {
        self.locked().clone()
    }

    fn locked(&self) -> std::sync::MutexGuard<'_, Vec<u8>> {
        self.bytes.lock().unwrap_or_else(|held| held.into_inner())
    }

    fn touch_dirty(&self) {
        self.dirty.store(true, std::sync::atomic::Ordering::SeqCst);
    }

    fn take_dirty(&self) -> bool {
        self.dirty.swap(false, std::sync::atomic::Ordering::SeqCst)
    }
}

/// An error of the card in memory: what the stream of `fatfs` is told.
#[derive(Debug)]
struct MemError(String);

impl std::fmt::Display for MemError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.0)
    }
}

/// The card of the browser: a block device over bytes, as `FileBlocks` is a file of the host.
struct MemBlocks {
    card: SharedBytes,
}

impl MemBlocks {
    fn new(card: SharedBytes) -> MemBlocks {
        MemBlocks { card }
    }
}

impl BlockDevice for MemBlocks {
    type Error = MemError;

    fn present(&mut self) -> bool {
        true
    }

    fn block_size(&self) -> u32 {
        512
    }

    fn blocks(&mut self) -> Result<u64, Self::Error> {
        let len = self.card.locked().len();
        Ok((len / 512) as u64)
    }

    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
        let card = self.card.locked();
        let at = (block as usize) * 512;
        let end = at + into.len();
        if end > card.len() {
            return Err(MemError(format!("block {block} is beyond the card")));
        }
        into.copy_from_slice(&card[at..end]);
        Ok(())
    }

    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
        let mut card = self.card.locked();
        let at = (block as usize) * 512;
        let end = at + from.len();
        if end > card.len() {
            return Err(MemError(format!("block {block} is beyond the card")));
        }
        card[at..end].copy_from_slice(from);
        drop(card);
        self.card.touch_dirty();
        Ok(())
    }
}

/// The internal flash of the board over bytes: NOR semantics on sectors 2, 3 and 4. It is the
/// hardware's own behaviour, where `ImageSectors`, the image of the host, fails closed: a
/// program that would set a bit reads as the chip reads it, the bit stays `0`, and no
/// `BitSet` is answered — the host suite catches a keystore that tries it, the emulator shows
/// what the board would do.
struct RamSectors {
    flash: SharedBytes,
}

impl RamSectors {
    fn new(flash: SharedBytes) -> RamSectors {
        RamSectors { flash }
    }

    fn offset(address: u32, len: usize) -> Result<usize, NorError> {
        offset_for_range(address, len).ok_or(NorError::OutOfRange { address, len })
    }
}

impl Sectors for RamSectors {
    fn erase(&mut self, sector: u8) -> Result<(), NorError> {
        let info = sector_by_number(sector)
            .ok_or_else(|| NorError::Io(format!("sector {sector} is not one of the flash")))?;
        let mut flash = self.flash.locked();
        let at = (info.base - specte_card::FLASH_FS_BASE) as usize;
        flash[at..at + info.size].fill(0xFF);
        drop(flash);
        self.flash.touch_dirty();
        Ok(())
    }

    fn program(&mut self, address: u32, bytes: &[u8]) -> Result<(), NorError> {
        let at = Self::offset(address, bytes.len())?;
        let mut flash = self.flash.locked();
        for (byte, &new) in flash[at..at + bytes.len()].iter_mut().zip(bytes) {
            // a program of NOR can only clear bits, as the board's flash can
            *byte &= new;
        }
        drop(flash);
        self.flash.touch_dirty();
        Ok(())
    }

    fn read(&mut self, address: u32, into: &mut [u8]) -> Result<(), NorError> {
        let at = Self::offset(address, into.len())?;
        let flash = self.flash.locked();
        into.copy_from_slice(&flash[at..at + into.len()]);
        Ok(())
    }
}

// ------------------------------------------------------------------- the panel

/// The panel of the board: the framebuffer the renderer fills, and what `!status` and
/// `!identity` say of the board, as the `Panel` of the window is.
struct Panel {
    /// The framebuffer of the board, as `!fb` reads it: ARGB8888 words, which on the web's
    /// little-endian memory are the bytes B, G, R, A.
    pixels: Vec<u8>,
    /// What `render` hands the page: the same pixels as the canvas takes them, R, G, B, A.
    /// Kept between calls so a blit allocates nothing.
    rgba: Vec<u8>,
    /// The drawing surface of `show`, kept between screens for the same reason.
    drawn: Vec<Rgb888>,
    /// The panel's size, the frontend's (`display_of`): 480 by 800 for the Specter frontend,
    /// 240 by 240 for the SeedSigner frontend.
    width: usize,
    height: usize,
    /// Which frontend the device boots into; said by `!identity`.
    frontend: Frontend,
    boot_ms: f64,
    spec_commit: &'static str,
    wallet_stats: Option<&'static Stats>,
    storage: &'static str,
    keystore: &'static str,
    scanner: Option<ScannerTold>,
}

impl Panel {
    fn new(
        spec_commit: &'static str,
        wallet_stats: Option<&'static Stats>,
        storage: &'static str,
        keystore: &'static str,
        frontend: Frontend,
    ) -> Panel {
        let (width, height) = display_of(frontend);
        let (width, height) = (width as usize, height as usize);
        Panel {
            pixels: vec![0; width * height * 4],
            rgba: vec![0; width * height * 4],
            drawn: vec![Rgb888::BLACK; width * height],
            width,
            height,
            frontend,
            boot_ms: js_sys::Date::now(),
            spec_commit,
            wallet_stats,
            storage,
            keystore,
            scanner: None,
        }
    }

    /// What the panel draws for the screen the session holds, as `Panel::show` of the window
    /// draws it.
    fn show(&mut self, session: &Session) {
        let size = Size::new(self.width as u32, self.height as u32);
        if let Some(mut canvas) = Canvas::new(&mut self.drawn, size) {
            draw_screen(&mut canvas, session.screen());
        }
        let (pixels, _) = self.pixels.as_chunks_mut::<4>();
        for (pixel, bytes) in self.drawn.iter().zip(pixels) {
            *bytes = [pixel.b(), pixel.g(), pixel.r(), 255];
        }
    }

    /// `self.pixels` as the canvas takes them: R and B trade places, once, in a buffer that
    /// stays. The framebuffer itself keeps the ARGB8888 of the board for `!fb`.
    fn rgba_bytes(&mut self) -> Vec<u8> {
        let (to, _) = self.rgba.as_chunks_mut::<4>();
        let (from, _) = self.pixels.as_chunks::<4>();
        for (to, from) in to.iter_mut().zip(from) {
            to[0] = from[2];
            to[1] = from[1];
            to[2] = from[0];
            to[3] = from[3];
        }
        self.rgba.clone()
    }

    fn keeps_of_scanner(&mut self, told: ScannerTold) {
        self.scanner = Some(told);
    }
}

impl Board for Panel {
    fn status(&mut self) -> J {
        let mut event = json!({
            "sd": self.storage == "image",
            "crypto": Stats::status_field(self.wallet_stats),
        });
        if let Some(scanner) = self.scanner {
            event["scanner"] = scanner.status_json();
        }
        event
    }

    fn identity(&mut self) -> J {
        let mut event = json!({
            "board": "browser",
            "version": env!("CARGO_PKG_VERSION"),
            "spec": self.spec_commit,
            "wallet": self.wallet_stats.is_some(),
            "crypto": if self.wallet_stats.is_some() { "specte-wallet" } else { "recorded" },
            "renderer": "embedded-graphics",
            "entropy": if self.wallet_stats.is_some() { "browser-csprng" } else { "not built in" },
            "storage": self.storage,
            "smartcard": "absent",
            "keystore": self.keystore,
            "console": "sync",
            "clock": "wall",
            "frontend": self.frontend.name(),
            "width": self.width,
            "height": self.height,
        });
        if let Some(scanner) = self.scanner {
            event["scanner"] = json!(scanner.is_reading());
        }
        event
    }

    fn framebuffer(&mut self) -> Result<specte_device::Frame<'_>, String> {
        Ok(specte_device::Frame {
            geometry: specte_device::Geometry {
                base: 0,
                width: self.width as u32,
                lines: self.height as u32,
                pitch: (self.width * 4) as u32,
                pixel_format: 0,
                background: 0,
            },
            pixels: &self.pixels,
        })
    }

    fn now_ms(&mut self) -> u64 {
        (js_sys::Date::now() - self.boot_ms).max(0.0) as u64
    }

    fn step_clock(&mut self, _ms: u64) -> bool {
        // the clock of the browser runs on, as the wall clock of the host does
        false
    }
}

// ------------------------------------------------------------------ the emulator

/// Whether `bytes` can be a card the browser holds: whole 512-byte blocks, 32 of them to 4 MiB,
/// as `insert_card` makes one.
fn is_card_sized(bytes: &[u8]) -> bool {
    !bytes.is_empty() && bytes.len() % 512 == 0 && bytes.len() <= 4 * 1024 * 1024
}

/// The network as the Krux frontend names it (`Settings().wallet.network`): `main` or
/// `test`, the testnets of the device its testnet, as the loopback's `--network` gives it.
#[cfg(feature = "krux")]
fn krux_network_name(network: Network) -> &'static str {
    match network {
        Network::Main => "main",
        Network::Test | Network::Signet | Network::Regtest => "test",
    }
}

/// The network as the SeedSigner frontend names it: its settings keep the name, the value screen
/// offers `mainnet`, `testnet` and `regtest`, and the export of the xpub reads it. Signet is
/// the frontend's testnet, as its three values have no name of their own for it.
#[cfg(feature = "seedsigner")]
fn seedsigner_network_name(network: Network) -> &'static str {
    match network {
        Network::Main => "mainnet",
        Network::Test | Network::Signet => "testnet",
        Network::Regtest => "regtest",
    }
}

/// The size of the flash image of the board (the sectors 2 to 4) in bytes: what `new` takes
/// and `flash_dump` gives, so the page does not write the number itself.
#[wasm_bindgen]
pub fn flash_size() -> usize {
    specte_card::FLASH_FS_SIZE
}

/// The most a card the browser holds can be, in bytes: what `new` and `insert_card` take.
#[wasm_bindgen]
pub fn card_max_bytes() -> usize {
    4 * 1024 * 1024
}

fn phase_name(phase: specte_device::pointer::Phase) -> &'static str {
    use specte_device::pointer::Phase::*;
    match phase {
        Down => "down",
        Move => "move",
        Up => "up",
    }
}

/// What a screen event and the answer of a host request fail of one expectation of a story
/// step: the twelve keys the Rust runner reads, read in Rust (`specte-expect`, the reader of
/// the story test of the device crate), so the runner on the JS side holds no rule of a story
/// and reads no PSBT. `story` and `step` name the step in the lines of the failures;
/// `event_json` is the screen event as the device said it on the wire; `expect_json` the
/// `expect` object of the step; `response` the answer of the host for a step that asked one,
/// else `None`. What comes back are the failures, none for a pass. (wasm-bindgen takes the
/// answer as an owned string: the line of a PSBT it is.)
#[wasm_bindgen]
pub fn check_expectation(
    story: &str,
    step: usize,
    event_json: &str,
    expect_json: &str,
    response: Option<String>,
) -> Vec<String> {
    // the spec is read once for the module: its symbol aliases and the captions of buttons
    static SPEC: OnceLock<Spec> = OnceLock::new();
    let spec = SPEC.get_or_init(Spec::load);
    let (Ok(event), Ok(expect)) = (
        serde_json::from_str::<J>(event_json),
        serde_json::from_str::<J>(expect_json),
    ) else {
        return vec![format!(
            "{story} step {step}: the runner sent the screen event and the expectation as no JSON"
        )];
    };
    if !event.is_object() || !expect.is_object() {
        return vec![format!(
            "{story} step {step}: the runner sent no screen event and no expectation to read"
        )];
    }
    let mut failures = Vec::new();
    specte_expect::check(
        story,
        step,
        &event,
        response.as_deref(),
        &expect,
        spec,
        &mut failures,
    );
    failures
}

/// What one call of the JS side is answered with: the lines the device said, whether the
/// panel is to be drawn again, and whether the device started over (a `quit`, a `!reset`,
/// a `!wipe`): the emulator then boots it afresh, as the board would.
#[wasm_bindgen]
pub struct OpResult {
    lines: String,
    redraw: bool,
    over: bool,
}

#[wasm_bindgen]
impl OpResult {
    /// The lines the device said, one end of line apart.
    pub fn lines(&self) -> String {
        self.lines.clone()
    }

    /// Whether the panel is to be drawn again.
    pub fn redraw(&self) -> bool {
        self.redraw
    }

    /// Whether the device started over.
    pub fn over(&self) -> bool {
        self.over
    }
}

/// The device of the board, as a browser module. One instance is one board: the card and the
/// flash the browser keeps live in it, and a device that starts over boots with what they
/// hold, as the board would.
#[wasm_bindgen]
pub struct Emulator {
    session: Option<Session>,
    pointer: Pointer,
    slide: Slide,
    scanner: Scanner,
    panel: Panel,
    network: String,
    stats: Option<&'static Stats>,
    card: Option<SharedBytes>,
    flash: Option<SharedBytes>,
    random: JsRandom,
    vars_json: String,
    /// the frontend the device boots into, as the page chose it at the start
    frontend: Frontend,
}

#[wasm_bindgen]
impl Emulator {
    /// Boots a device. `network` is one of main, test, signet, regtest; `wallet` is `real`
    /// (the wallet of the board) or `recorded` (the stand-in of the tests); `flash` is the
    /// bytes of the keystore at rest the browser keeps (`None`: erased, as a new chip is);
    /// `card` is the bytes of the card (`None`: the slot is empty); `vars_json` is a JSON
    /// object of the model's variables to set over the defaults (`{"usb_pre_enabled":true}`,
    /// as the setup of a story brings), or an empty string.
    #[wasm_bindgen(constructor)]
    pub fn new(
        network: &str,
        wallet: &str,
        flash: Option<Vec<u8>>,
        card: Option<Vec<u8>>,
        vars_json: &str,
    ) -> Result<Emulator, JsValue> {
        Self::with_frontend("specter", network, wallet, flash, card, vars_json)
    }

    /// Boots a device into the frontend `frontend` names (`specter`, or `seedsigner`), as the
    /// simulators' `--frontend=` does; everything else is as [`Emulator::new`]. The SeedSigner
    /// frontend has no keystore and no card, and persists nothing: a flash or a card given for
    /// it is refused, so nothing a visitor kept is dropped. A build made without the feature
    /// `seedsigner` refuses the choice with the device's own words (`SEEDSIGNER_NOT_BUILT`).
    #[wasm_bindgen(js_name = with_frontend)]
    pub fn with_frontend(
        frontend: &str,
        network: &str,
        wallet: &str,
        flash: Option<Vec<u8>>,
        card: Option<Vec<u8>>,
        vars_json: &str,
    ) -> Result<Emulator, JsValue> {
        // `Frontend::from_name` gives `None` for a frontend the build was not made with, so the
        // name is asked for that case too: the SeedSigner frontend refused is the device's words
        let name = frontend.trim().to_ascii_lowercase();
        let frontend = match Frontend::from_name(&name) {
            Some(frontend) if frontend.built() => frontend,
            Some(Frontend::Krux) => return Err(JsValue::from_str(KRUX_NOT_BUILT)),
            Some(_) => return Err(JsValue::from_str(SEEDSIGNER_NOT_BUILT)),
            None if name == "krux" => return Err(JsValue::from_str(KRUX_NOT_BUILT)),
            None if name == "seedsigner" => return Err(JsValue::from_str(SEEDSIGNER_NOT_BUILT)),
            None => {
                return Err(JsValue::from_str(&format!(
                    "a frontend of specter, seedsigner or krux, not {frontend:?}"
                )));
            }
        };
        // the SeedSigner and Krux frontends have no keystore and no card, and persist nothing
        if matches!(frontend, Frontend::SeedSigner | Frontend::Krux) && (flash.is_some() || card.is_some() || !vars_json.is_empty())
        {
            return Err(JsValue::from_str(
                "the SeedSigner and Krux frontends have no keystore and no card, and persist nothing",
            ));
        }
        if Network::from_name(network).is_none() {
            return Err(JsValue::from_str(
                "a network the device knows (main, test, signet, regtest)",
            ));
        }
        let wallet_real = match wallet {
            "real" => true,
            "recorded" => false,
            other => {
                return Err(JsValue::from_str(&format!(
                    "a wallet of real or recorded, not {other:?}"
                )));
            }
        };
        if !vars_json.is_empty()
            && serde_json::from_str::<J>(vars_json)
                .map(|j| j.is_object())
                .unwrap_or(false)
                == false
        {
            return Err(JsValue::from_str(
                "the variables are a JSON object, as {\"usb_pre_enabled\":true}",
            ));
        }
        // A flash that is not the size of the board's sectors is refused, never erased: the page
        // keeps a visitor's keystore there, and a file of the wrong size, or a stored image gone
        // corrupt, must not silently take its place. `None` is the chip that was never written.
        let flash = match flash {
            None => None,
            Some(bytes) if bytes.len() == specte_card::FLASH_FS_SIZE => {
                Some(SharedBytes::new(bytes))
            }
            Some(bytes) => {
                return Err(JsValue::from_str(&format!(
                    "the flash image is {} bytes, not the {} of the board's sectors: nothing was erased",
                    bytes.len(),
                    specte_card::FLASH_FS_SIZE
                )));
            }
        };
        // a card the browser can hold: 512-byte blocks, as `insert_card` makes one
        let card = match card {
            None => None,
            Some(bytes) if is_card_sized(&bytes) => Some(SharedBytes::new(bytes)),
            Some(bytes) => {
                return Err(JsValue::from_str(&format!(
                    "a card image is 512-byte blocks, 32 of them to 4 MiB, not {} bytes",
                    bytes.len()
                )));
            }
        };
        let storage: &'static str = if card.is_some() { "image" } else { "absent" };
        let keystore: &'static str = if flash.is_some() { "flash" } else { "absent" };
        // the stats of the wallet live as long as the emulator: TimedCrypto takes them by
        // `&'static` (the model holds the wallet, the board reads the figures), so they are
        // leaked once per emulator and never freed — a bounded few hundred bytes a device,
        // the price of the device's own signature, kept small and said here.
        let stats: Option<&'static Stats> = wallet_real.then(|| &*Box::leak(Box::default()));
        let spec_commit: &'static str = spec_commit();
        let mut emulator = Emulator {
            session: None,
            pointer: Pointer::new(MOVE_PX),
            slide: Slide::new(),
            scanner: Scanner::new(),
            panel: Panel::new(spec_commit, stats, storage, keystore, frontend),
            network: network.to_string(),
            stats,
            card,
            flash,
            random: JsRandom::default(),
            vars_json: vars_json.to_string(),
            frontend,
        };
        emulator.scanner.said(ScannerSaid::Reading {
            model: "frames from the browser: the webcam, a pasted line, a file".into(),
        });
        emulator.panel.keeps_of_scanner(emulator.scanner.told());
        emulator.boot();
        Ok(emulator)
    }

    /// The screen the device shows when its console comes up: one line, the first event.
    pub fn opening(&mut self) -> String {
        self.session.as_mut().expect("a booted device").opening()
    }

    /// One line from the console, as the harness speaks it: a command object, a bare value
    /// of the legacy protocol, or one of the spike's lines (`!status`, `!identity`, `!reset`,
    /// `!wipe`, `!fb`). The answer is the `OpResult`.
    pub fn command(&mut self, line: &str) -> OpResult {
        let mut out = Vec::new();
        let flow = self.session.as_mut().expect("a booted device").command(
            line.as_bytes(),
            &mut out,
            &mut self.panel,
        );
        self.op(out, flow)
    }

    /// One reading of the touch controller: where the finger is, and whether it is down.
    /// The pointer makes an event of it when the finger did something it tells; a tap is the
    /// command of the widget it lands on.
    pub fn touch(&mut self, x: i32, y: i32, down: bool) -> OpResult {
        let reading = if down { Some(Sample { x, y }) } else { None };
        let mut out = Vec::new();
        let session = self.session.as_mut().expect("a booted device");
        if let Some(ev) = session.touch(&mut self.pointer, &mut self.slide, reading, &mut out) {
            out.push(
                json!({
                    "event": "pointer",
                    "phase": phase_name(ev.phase),
                    "x": ev.x,
                    "y": ev.y,
                    "tap": ev.tap,
                })
                .to_string(),
            );
        }
        self.op(out, Flow::Open)
    }

    /// A tap on a button of the screen that is up, by its text, as the stories click: the
    /// finger comes down in the middle of the button and leaves. `ok` is `false` in the
    /// acknowledgement where no button of that text is on the screen, and where the press
    /// did not count as a tap: a press counts only once the device has read the panel with no
    /// finger on it (#535), so one reading with no finger comes first, as the loop of the
    /// firmware reads the panel between a draw and a finger; and under a request of the host
    /// a press counts only once the screen has been up for its settle, which the clock of
    /// the browser measures in real time. It cannot hold Confirm (the screens that sign want
    /// a hold, and a hold is a finger that stays); both are said with `ok: false`.
    pub fn tap_text(&mut self, label: &str) -> OpResult {
        let at = {
            // a label matches the way the model matches a click: the symbols and the
            // whitespace of a caption do not part two captions of one name
            // (`normalize_label` of the model)
            let wanted = normalize_label(label);
            let session = self.session.as_ref().expect("a booted device");
            let buttons = &session.screen().buttons;
            let matches = |b: &specte_model::BtnVm| normalize_label(&b.text) == wanted;
            buttons
                .iter()
                .find(|b| matches(b) && b.enabled)
                .or_else(|| buttons.iter().find(|b| matches(b)))
                .map(|b| {
                    (
                        Sample {
                            x: (b.x + b.w / 2) as i32,
                            y: (b.y + b.h / 2) as i32,
                        },
                        (b.x, b.y, b.w, b.h),
                    )
                })
        };
        let Some((sample, rect)) = at else {
            return self.op(
                vec![json!({
                    "event": "ack",
                    "cmd": "tap",
                    "ok": false,
                    "error": format!("no button with text {label:?}"),
                    "seq": self.session.as_ref().expect("a booted device").seq(),
                })
                .to_string()],
                Flow::Open,
            );
        };
        let mut out = Vec::new();
        out.push(
            json!({
                "event": "tap_at",
                "rect": { "x": rect.0, "y": rect.1, "w": rect.2, "h": rect.3 },
                "label": label,
            })
            .to_string(),
        );
        let session = self.session.as_mut().expect("a booted device");
        let _ = session.touch(&mut self.pointer, &mut self.slide, None, &mut out);
        let _ = session.touch(&mut self.pointer, &mut self.slide, Some(sample), &mut out);
        let lifted = session.touch(&mut self.pointer, &mut self.slide, None, &mut out);
        if !lifted.is_some_and(|ev| ev.tap) {
            out.push(
                json!({
                    "event": "ack",
                    "cmd": "tap",
                    "ok": false,
                    "error": "the press did not count as a tap on this screen",
                    "seq": self.session.as_ref().expect("a booted device").seq(),
                })
                .to_string(),
            );
        }
        self.op(out, Flow::Open)
    }

    /// A frame the scanner read: the text of a code, as the camera host of the legacy brings
    /// it. The acknowledgement says what became of the frame.
    pub fn scan(&mut self, frame: &str) -> OpResult {
        let mut out: Vec<String> = Vec::new();
        let session = self.session.as_mut().expect("a booted device");
        session.scan(frame, &mut out);
        self.op(out, Flow::Open)
    }

    /// The turn of the loop of the firmware between events: the animated code of a signed
    /// transaction draws its next frame when the clock has moved it. The JS side calls this
    /// a few times a second.
    pub fn poll(&mut self) -> OpResult {
        let mut redraw = false;
        let session = self.session.as_mut().expect("a booted device");
        if session.refresh() && session.take_screen().is_some() {
            redraw = true;
        }
        OpResult {
            lines: String::new(),
            redraw,
            over: false,
        }
    }

    /// Draws the screen the device holds into the framebuffer of the panel, and hands the
    /// bytes to the JS side: RGBA, one byte a channel, the panel's pixels (`size`: 480 by
    /// 800, or 240 by 240), ready for an `ImageData` without another pass on the JS side (the
    /// framebuffer the `!fb` line reads stays the ARGB8888 of the board).
    pub fn render(&mut self) -> Vec<u8> {
        let session = self.session.as_ref().expect("a booted device");
        self.panel.show(session);
        self.panel.rgba_bytes()
    }

    /// The size of the panel, the frontend's: `[width, height]` (480 by 800 for the Specter
    /// frontend, 240 by 240 for the SeedSigner one). `render`, `touch` and `screen_widgets`
    /// are in these pixels.
    pub fn size(&self) -> Vec<u32> {
        vec![self.panel.width as u32, self.panel.height as u32]
    }

    /// The bytes of the keystore at rest, as the chip's flash holds them.
    pub fn flash_dump(&self) -> Vec<u8> {
        match &self.flash {
            Some(flash) => flash.snapshot(),
            None => Vec::new(),
        }
    }

    /// Whether the flash was erased or programmed since the browser last saved it.
    pub fn flash_dirty(&self) -> bool {
        self.flash
            .as_ref()
            .map(|flash| flash.take_dirty())
            .unwrap_or(false)
    }

    /// The bytes of the card, as the card holds them.
    pub fn card_dump(&self) -> Vec<u8> {
        match &self.card {
            Some(card) => card.snapshot(),
            None => Vec::new(),
        }
    }

    /// Whether the card was written since the browser last saved it.
    pub fn card_dirty(&self) -> bool {
        self.card
            .as_ref()
            .map(|card| card.take_dirty())
            .unwrap_or(false)
    }

    /// The widgets of the screen that is up, with their geometry: what the renderer draws,
    /// said in JSON, for the page to know where the keys of a keypad stand.
    pub fn screen_widgets(&self) -> String {
        use serde_json::json;
        let screen = self.session.as_ref().expect("a booted device").screen();
        let buttons: Vec<J> = screen
            .buttons
            .iter()
            .map(|b| {
                json!({
                    "text": b.text, "x": b.x, "y": b.y, "w": b.w, "h": b.h, "enabled": b.enabled,
                })
            })
            .collect();
        let keys: Vec<J> = screen
            .keys
            .iter()
            .map(|k| {
                json!({
                    "key": k.key, "text": k.text, "x": k.x, "y": k.y, "w": k.w, "h": k.h,
                })
            })
            .collect();
        let qrs: Vec<J> = screen
            .qrs
            .iter()
            .map(|q| {
                json!({
                    "text": q.text, "x": q.x, "y": q.y, "w": q.w, "h": q.h,
                })
            })
            .collect();
        json!({ "template": screen.template, "buttons": buttons, "keys": keys, "qrs": qrs })
            .to_string()
    }

    /// The codes on the screen that is up: the text and the bytes of every `qrcode` row, so
    /// the JS side can show what a code says and the stories can compare.
    pub fn qr_payloads(&self) -> String {
        let session = self.session.as_ref().expect("a booted device");
        let codes: Vec<J> = session
            .screen()
            .qrs
            .iter()
            .map(|qr| {
                json!({
                    "text": qr.text,
                    "hex": qr.payload.iter().map(|b| format!("{b:02x}")).collect::<String>(),
                })
            })
            .collect();
        json!({ "codes": codes }).to_string()
    }

    /// Puts a card in the slot: `size_blocks` blocks of 512 bytes, formatted as a FAT
    /// volume, and the device booted with it. What a card that is pulled and put back is.
    /// Refused on the SeedSigner frontend: it has no card.
    pub fn insert_card(&mut self, size_blocks: u32) -> Result<(), JsValue> {
        if matches!(self.frontend, Frontend::SeedSigner | Frontend::Krux) {
            return Err(JsValue::from_str("the SeedSigner and Krux frontends have no card"));
        }
        let len = (size_blocks as usize) * 512;
        if size_blocks < 32 || size_blocks as usize > card_max_bytes() / 512 {
            return Err(JsValue::from_str(
                "a card of 32 blocks to 4 MiB is what the browser makes",
            ));
        }
        let shared = SharedBytes::new(vec![0; len]);
        {
            let mut blocks = MemBlocks::new(shared.clone());
            let mut stream = Stream::new(&mut blocks);
            fatfs::format_volume(&mut stream, fatfs::FormatVolumeOptions::new())
                .map_err(|e| JsValue::from_str(&format!("the card could not be formatted: {e}")))?;
        }
        self.card = Some(shared);
        self.panel.storage = "image";
        self.boot();
        Ok(())
    }

    /// Takes the card out of the slot, and the device booted without one. Nothing on the
    /// SeedSigner frontend: it has no card, and is not booted again.
    pub fn remove_card(&mut self) {
        if matches!(self.frontend, Frontend::SeedSigner | Frontend::Krux) {
            return;
        }
        self.card = None;
        self.panel.storage = "absent";
        self.boot();
    }

    /// Seeds the pool the entropy falls back to where there is no browser: a test harness
    /// on a host. The browser itself calls this never; its bytes come from
    /// `crypto.getRandomValues`.
    pub fn seed_entropy(&self, bytes: &[u8]) {
        let mut pool = self
            .random
            .pool
            .lock()
            .unwrap_or_else(|held| held.into_inner());
        pool.extend_from_slice(bytes);
    }

    /// Boots the device again with what the browser keeps: the reboot of the board. A test
    /// harness on a host seeds the entropy pool first and calls this, so that the keystore
    /// at rest can draw its secret; the browser itself calls this never.
    pub fn reboot(&mut self) {
        self.boot();
    }

    /// What the device says of itself, for the panel of the page: the `!identity` event.
    pub fn identity(&mut self) -> String {
        let mut out = Vec::new();
        let flow = self.session.as_mut().expect("a booted device").command(
            b"!identity",
            &mut out,
            &mut self.panel,
        );
        let _ = flow;
        out.join("\n")
    }
}

impl Emulator {
    /// Boots the device with what the browser keeps: the seams of `build_device` of the
    /// window, on the browser's card, flash, clock and entropy.
    fn boot(&mut self) {
        if let Some(old) = self.session.take() {
            // the key of the session is let go of before the chip starts over
            old.start_over();
        }
        let network =
            Network::from_name(&self.network).expect("the network was checked at the start");
        let spec = Spec::load();

        let mut vars = std::collections::BTreeMap::new();
        vars.insert("network".to_string(), Var::Str(self.network.clone()));
        vars.insert("pin_set".to_string(), Var::Bool(false));
        vars.insert("first_boot".to_string(), Var::Bool(true));
        if !self.vars_json.is_empty() {
            let extra: J = serde_json::from_str(&self.vars_json)
                .map_err(|e| format!("the variables are not a JSON object: {e}"))
                .expect("the variables were checked at the start");
            if let J::Object(map) = extra {
                for (name, value) in map {
                    vars.insert(name, Var::from_json(&value));
                }
            }
        }

        let stats = self.stats;
        let wallet: Box<dyn specte_model::Crypto> = match stats {
            Some(stats) => {
                let real = RealCrypto::with_entropy(network, Box::new(self.random.clone()));
                Box::new(TimedCrypto::new(
                    Box::new(real),
                    Box::new(|| (js_sys::Date::now() * 1000.0) as u64),
                    stats,
                ))
            }
            None => Box::new(VectorCrypto::new(&spec)),
        };
        let clock: Box<dyn Clock> = Box::new(JsClock);
        self.panel.boot_ms = js_sys::Date::now();
        self.session = Some(match self.frontend {
            Frontend::SeedSigner => {
                // no keystore, no card, no spec: the frontend holds its seeds in memory alone
                #[cfg(feature = "seedsigner")]
                {
                    Session::with_seedsigner(specte_seedsigner::Ui::new(
                        wallet,
                        clock,
                        seedsigner_network_name(network),
                        self.panel.width as i64,
                        self.panel.height as i64,
                    ))
                }
                #[cfg(not(feature = "seedsigner"))]
                {
                    unreachable!("refused at the start: the build was not made with the SeedSigner frontend")
                }
            }
            Frontend::Krux => {
                // no keystore, no card, no spec: the frontend holds its words in memory alone
                #[cfg(feature = "krux")]
                {
                    Session::with_krux(specte_krux::Ui::new(
                        wallet,
                        clock,
                        krux_network_name(network),
                        self.panel.width as i64,
                        self.panel.height as i64,
                    ))
                }
                #[cfg(not(feature = "krux"))]
                {
                    unreachable!("refused at the start: the build was not made with the Krux frontend")
                }
            }
            Frontend::Specter => {
                let keystore: Box<dyn KeyStore> = match &self.flash {
                    Some(flash) => {
                        let fat = open_flash(RamSectors::new(flash.clone()))
                            .expect("the flash of the keystore is whole");
                        Box::new(FlashKeyStore::new(fat, self.random.clone()))
                    }
                    None => Box::new(AbsentKeyStore::new()),
                };
                let card: Box<dyn Storage> = match &self.card {
                    Some(card) => Box::new(Fat::new(MemBlocks::new(card.clone()))),
                    None => Box::new(AbsentCard::new()),
                };
                self.panel.wallet_stats = stats;
                Session::new(Model::with_keystore(
                    spec, "boot", vars, clock, wallet, card, keystore,
                ))
            }
        });
        // a boot that comes of a card put in or taken out starts over fresh
        self.pointer = Pointer::new(MOVE_PX);
        self.slide = Slide::new();
    }

    /// What one call of the JS side is answered with: the lines said, the panel asked for
    /// again where a screen was shown, and a fresh boot where the device started over.
    fn op(&mut self, mut lines: Vec<String>, flow: Flow) -> OpResult {
        let mut redraw = false;
        let mut over = false;
        if self
            .session
            .as_mut()
            .expect("a booted device")
            .take_screen()
            .is_some()
        {
            redraw = true;
        }
        if flow != Flow::Open {
            over = true;
            lines.push("(the device starts over)".to_string());
            self.boot();
            let opening = self.session.as_mut().expect("a booted device").opening();
            lines.push(opening);
            redraw = true;
        }
        OpResult {
            lines: lines.join("\n"),
            redraw,
            over,
        }
    }
}
