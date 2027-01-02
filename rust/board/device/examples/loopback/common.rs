//! Shared host-side device plumbing for the `loopback` and `window` examples.
//!
//! The wallet behind the model's `Crypto` seam is the real one unless `--wallet=recorded`
//! asks for the recorded answers (`specte_device::WalletMode`). With `--smartcard=unix:<path>`
//! the key of the real wallet is a Satochip's, reached through the socket of a relay
//! (`satochip-tool serve --socket`): [`build_device`] connects it before anything else is made.
//! With `--flash=<image>` the device keeps a keystore at rest on a file that stands for the
//! internal flash of the board (`open_keystore`), and without it it keeps no PIN from one start
//! to the next.

use std::collections::BTreeMap;
use std::io::{Read as _, Write as _};
use std::net::TcpListener;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Instant;

use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use embedded_graphics::prelude::Size;
use serde_json::{json, Value as J};
use specte_card::{open_flash, BlockDevice, Fat, FileBlocks, ImageSectors, NorError, Sectors};
use specte_crypto::{Entropy, Network, RealCrypto, RemoteKey};
use specte_device::frame::{Frame, Geometry};
use specte_device::lines::LineReader;
use specte_device::timed::{Stats, TimedCrypto};
use specte_device::{display_of, Board, Frontend, ScannerTold, Session, WalletMode};
use specte_model::{
    AbsentKeyStore, Clock, FlashKeyStore, KeyStore, Model, RandomBytes, Spec, Storage, Var,
};
use specte_render::{draw as draw_screen, png, Canvas};

/// The panel's size is the frontend's (`specte_device::display_of`): 480 by 800 for the
/// Specter frontend, 240 by 240 for the SeedSigner frontend.

pub struct Panel {
    board: &'static str,
    /// the panel's size: the Specter frontend's 480 by 800, or the SeedSigner frontend's
    width: usize,
    height: usize,
    pixels: Vec<u8>,
    started: Instant,
    spec: String,
    wallet: Option<(&'static str, &'static Stats)>,
    card: &'static str,
    /// what is in the slot for a smartcard: the applet's name, or `absent`
    smartcard: &'static str,
    stepped: Option<Stepped>,
    /// what the scanner said and read, where the device has a source of codes (`--scanner=`)
    scanner: Option<ScannerTold>,
    /// the sectors of the image of the flash (`--flash=`), where the device has one: counted
    /// for a test, and named in the identity
    flash: Option<FlashImage>,
    /// which frontend the device boots into (`--frontend=`)
    frontend: Frontend,
}

impl Panel {
    pub fn new(
        board: &'static str,
        spec: String,
        wallet: Option<(&'static str, &'static Stats)>,
        card: &'static str,
        smartcard: &'static str,
        stepped: Option<Stepped>,
        width: usize,
        height: usize,
        frontend: Frontend,
    ) -> Panel {
        Panel {
            board,
            width,
            height,
            pixels: vec![0; width * height * 4],
            started: Instant::now(),
            spec,
            wallet,
            card,
            smartcard,
            stepped,
            scanner: None,
            flash: None,
            frontend,
        }
    }

    /// What the board keeps of its internal flash: the image the keystore is at rest on.
    /// Called once the device has one, and never without one: the lines of a device without
    /// it are as they were.
    pub fn keeps_of_flash(&mut self, image: FlashImage) {
        self.flash = Some(image);
    }

    /// The erases and programs attempted on the image of the flash since the device was
    /// built, the ones a cut of the power refused included; `None` without an image.
    #[allow(dead_code)]
    pub fn flash_ops(&self) -> Option<u64> {
        self.flash.as_ref().map(FlashImage::ops)
    }

    /// What the board keeps of the scanner, as the firmware's `Facts` does after each news of
    /// it: a copy, so that `!status` and `!identity` say what it said and read while the
    /// scanner goes on counting. Called once the device has a source of codes, and never
    /// without one: the lines of a device without it are as they were.
    pub fn keeps_of_scanner(&mut self, told: ScannerTold) {
        self.scanner = Some(told);
    }

    pub fn show(&mut self, session: &Session) {
        let mut drawn = vec![Rgb888::BLACK; self.width * self.height];
        let size = Size::new(self.width as u32, self.height as u32);
        if let Some(mut canvas) = Canvas::new(&mut drawn, size) {
            draw_screen(&mut canvas, session.screen());
        }
        let (pixels, _) = self.pixels.as_chunks_mut::<4>();
        for (pixel, bytes) in drawn.iter().zip(pixels) {
            *bytes = [pixel.b(), pixel.g(), pixel.r(), 255];
        }
    }

    #[allow(dead_code)]
    pub fn pixels(&self) -> &[u8] {
        &self.pixels
    }

    #[allow(dead_code)]
    pub fn encode_png(&self) -> Result<Vec<u8>, String> {
        let mut drawn = Vec::with_capacity(self.width * self.height);
        let (pixels, _) = self.pixels.as_chunks::<4>();
        for &[b, g, r, _] in pixels {
            drawn.push(Rgb888::new(r, g, b));
        }
        let size = Size::new(self.width as u32, self.height as u32);
        let canvas =
            Canvas::new(&mut drawn, size).ok_or_else(|| "canvas size mismatch".to_string())?;
        png::encode(&canvas).map_err(|e| e.to_string())
    }
}

impl Board for Panel {
    fn status(&mut self) -> J {
        let mut event = json!({
            "sd": self.card == "image",
            "crypto": Stats::status_field(self.wallet.map(|(_, stats)| stats)),
        });
        // the field the firmware's `Facts` has for the scanner, where there is one
        if let Some(scanner) = self.scanner {
            event["scanner"] = scanner.status_json();
        }
        event
    }

    fn identity(&mut self) -> J {
        let mut event = json!({
            "board": self.board,
            "frontend": self.frontend.name(),
            "version": env!("CARGO_PKG_VERSION"),
            "spec": self.spec,
            "wallet": self.wallet.is_some(),
            "crypto": if self.wallet.is_some() { "specte-wallet" } else { "recorded" },
            "renderer": "embedded-graphics",
            "entropy": self.wallet.map(|(said, _)| said).unwrap_or("not built in"),
            "storage": self.card,
            "smartcard": self.smartcard,
            "keystore": if self.flash.is_some() { "flash" } else { "absent" },
            "console": "sync",
            "clock": if self.stepped.is_some() { "step" } else { "wall" },
        });
        // whether codes are read by the scanner, as the firmware says it
        if let Some(scanner) = self.scanner {
            event["scanner"] = json!(scanner.is_reading());
        }
        event
    }

    fn framebuffer(&mut self) -> Result<Frame<'_>, String> {
        Ok(Frame {
            geometry: Geometry {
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
        self.started.elapsed().as_millis() as u64
    }

    fn step_clock(&mut self, ms: u64) -> bool {
        match &self.stepped {
            None => false,
            Some(clock) => {
                clock
                    .0
                    .fetch_add(ms.saturating_mul(1_000_000), Ordering::SeqCst);
                true
            }
        }
    }
}

pub struct Failing<B> {
    pub card: B,
    pub from: u64,
    pub writes: u64,
}

impl<B: BlockDevice<Error = std::io::Error>> BlockDevice for Failing<B> {
    type Error = std::io::Error;

    fn block_size(&self) -> u32 {
        self.card.block_size()
    }

    fn blocks(&mut self) -> Result<u64, Self::Error> {
        self.card.blocks()
    }

    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
        self.card.read(block, into)
    }

    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
        self.writes += 1;
        if self.writes >= self.from {
            return Err(std::io::Error::other(format!(
                "the card failed at its write {}",
                self.writes
            )));
        }
        self.card.write(block, from)
    }
}

pub struct Wallclock;

pub struct HostEntropy;

impl Entropy for HostEntropy {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        std::fs::File::open("/dev/urandom")
            .and_then(|mut file| file.read_exact(bytes))
            .is_ok()
    }
}

/// The random bytes of the keystore at rest (the device secret, `enc_secret`, the IVs) come
/// from the host as well, where the loopback has a flash.
impl RandomBytes for HostEntropy {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        Entropy::fill(self, bytes)
    }
}

/// The sectors of the image of the flash (`--flash=<image>`): the image behind a lock, so that
/// the panel reads the count of its operations while the model writes.
#[derive(Clone)]
pub struct FlashImage(Arc<Mutex<ImageSectors>>);

impl Sectors for FlashImage {
    fn erase(&mut self, sector: u8) -> Result<(), NorError> {
        self.locked().erase(sector)
    }

    fn program(&mut self, address: u32, bytes: &[u8]) -> Result<(), NorError> {
        self.locked().program(address, bytes)
    }

    fn read(&mut self, address: u32, into: &mut [u8]) -> Result<(), NorError> {
        self.locked().read(address, into)
    }
}

impl FlashImage {
    fn locked(&self) -> std::sync::MutexGuard<'_, ImageSectors> {
        // a thread that held the image and panicked is gone: the image is whole, as a device is
        // not made wrong by a thread that stopped
        self.0.lock().unwrap_or_else(|held| held.into_inner())
    }

    /// The erases and programs attempted on the image, the ones a cut of the power refused
    /// included.
    pub fn ops(&self) -> u64 {
        self.locked().ops()
    }
}

impl Clock for Wallclock {
    fn now_ns(&mut self) -> u64 {
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos() as u64)
            .unwrap_or(0)
    }
}

/// The model's clock where the console steps it (`--clock=step`): it says the time the
/// `tick` lines made, and never moves on its own, so that the frame of an animated code
/// is what a test asks for, as long as it asks for nothing else.
#[derive(Clone, Default)]
pub struct Stepped(Arc<AtomicU64>);

impl Clock for Stepped {
    fn now_ns(&mut self) -> u64 {
        self.0.load(Ordering::SeqCst)
    }
}

pub enum Incoming {
    Console(Vec<u8>),
    Wire {
        request: Vec<u8>,
        reply: mpsc::Sender<String>,
    },
    /// what the source of codes read (`--scanner=`, `loopback/scanner.rs`)
    Scan(crate::scanner::News),
    End,
}

pub fn console(incoming: mpsc::Sender<Incoming>) {
    let mut reader = LineReader::<4096>::new();
    for byte in std::io::stdin().lock().bytes() {
        let Ok(byte) = byte else { break };
        if let Some(line) = reader.push(byte) {
            if incoming.send(Incoming::Console(line.to_vec())).is_err() {
                return;
            }
        }
    }
    let _ = incoming.send(Incoming::End);
}

pub struct DeviceArgs {
    pub network: String,
    /// the frontend the device boots into (`--frontend=specter|seedsigner|krux`; the Specter
    /// frontend unless said)
    pub frontend: Frontend,
    /// the wallet behind the seam: the real one unless `--wallet=recorded` was given
    pub wallet: WalletMode,
    pub stepped: bool,
    pub image: Option<String>,
    pub fail_from: Option<u64>,
    pub usb: Option<String>,
    /// the smartcard in the slot: the socket of a relay (`satochip-tool serve`), when
    /// `--smartcard=unix:<path>` was given. The key is the card's then: it never enters
    /// the device.
    pub smartcard: Option<String>,
    /// where the codes of the camera host are written, with `--scanner=<host>:<port>`
    pub scanner: Option<String>,
    /// the image that stands for the internal flash of the board (`--flash=<image>`): the
    /// keystore is at rest on it
    pub flash: Option<String>,
    /// the erase or program of the flash the power is lost at (`--flash-fail=N`)
    pub flash_fail_from: Option<u64>,
}

impl DeviceArgs {
    pub fn parse(args: &[String]) -> Self {
        let network = args
            .iter()
            .find(|arg| !arg.starts_with("--"))
            .cloned()
            .unwrap_or_else(|| "regtest".to_string());
        let wallet = WalletMode::from_args(args).unwrap_or_else(|why| {
            eprintln!("{why}");
            std::process::exit(2);
        });
        let frontend = match args.iter().find(|arg| arg.starts_with("--frontend=")) {
            None => Frontend::Specter,
            Some(arg) => {
                let name = &arg["--frontend=".len()..];
                // `Frontend::from_name` gives `None` for a frontend the build was not made with:
                // the frontend named is then refused with the device's own words
                match Frontend::from_name(name) {
                    Some(frontend) if frontend.built() => frontend,
                    Some(Frontend::SeedSigner) => {
                        eprintln!("--frontend={name}: {}", specte_device::SEEDSIGNER_NOT_BUILT);
                        std::process::exit(2);
                    }
                    Some(Frontend::Krux) => {
                        eprintln!("--frontend={name}: {}", specte_device::KRUX_NOT_BUILT);
                        std::process::exit(2);
                    }
                    Some(_) => {
                        eprintln!("--frontend={name}: not built");
                        std::process::exit(2);
                    }
                    None if name.trim().eq_ignore_ascii_case("seedsigner") => {
                        eprintln!("--frontend={name}: {}", specte_device::SEEDSIGNER_NOT_BUILT);
                        std::process::exit(2);
                    }
                    None if name.trim().eq_ignore_ascii_case("krux") => {
                        eprintln!("--frontend={name}: {}", specte_device::KRUX_NOT_BUILT);
                        std::process::exit(2);
                    }
                    None => {
                        eprintln!("--frontend={name}: expected `specter`, `seedsigner` or `krux` (the default is specter)");
                        std::process::exit(2);
                    }
                }
            }
        };
        let stepped = args.iter().any(|arg| arg == "--clock=step");
        let image = args
            .iter()
            .find_map(|arg| arg.strip_prefix("--sd="))
            .map(str::to_string);
        let fail_from = args
            .iter()
            .find_map(|arg| arg.strip_prefix("--sd-fail="))
            .map(|said| {
                said.parse::<u64>().unwrap_or_else(|_| {
                    eprintln!(
                        "--sd-fail={said}: the number of the write the card fails from is wanted"
                    );
                    std::process::exit(2);
                })
            });
        let usb = args
            .iter()
            .find_map(|arg| arg.strip_prefix("--usb="))
            .map(str::to_string);
        let smartcard = args.iter().find_map(|arg| arg.strip_prefix("--smartcard=")).map(|said| {
            if !said.starts_with("unix:") {
                eprintln!("--smartcard={said}: a smartcard is reached as unix:<path>, the socket of a relay");
                std::process::exit(2);
            }
            said.to_string()
        });
        let scanner = args
            .iter()
            .find_map(|arg| arg.strip_prefix("--scanner="))
            .map(str::to_string);
        let flash = args
            .iter()
            .find_map(|arg| arg.strip_prefix("--flash="))
            .map(str::to_string);
        let flash_fail_from = args
            .iter()
            .find_map(|arg| arg.strip_prefix("--flash-fail="))
            .map(|said| {
                said.parse::<u64>().unwrap_or_else(|_| {
                    eprintln!("--flash-fail={said}: the number of the erase or program the power is lost at is wanted");
                    std::process::exit(2);
                })
            });
        Self {
            network,
            frontend,
            wallet,
            stepped,
            image,
            fail_from,
            usb,
            smartcard,
            scanner,
            flash,
            flash_fail_from,
        }
    }
}

/// Random bytes for the handshake of the smartcard's secure channel: the random device of
/// the kernel, as [`HostEntropy`] is the entropy of a new key.
pub struct HostRandom;

impl specte_model::RandomBytes for HostRandom {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        std::fs::File::open("/dev/urandom")
            .and_then(|mut file| file.read_exact(bytes))
            .is_ok()
    }
}

/// The keystore at rest of the loopback. With `--flash=<image>` it is the keystore of the
/// board (`FlashKeyStore`) over the volume the board mounts on sectors 2 to 4 of its internal
/// flash, on a file of 96 KiB that stands for them: made erased where there is none, and
/// never written over where it is not that. With `--flash-fail=N` the power is lost at the
/// Nth erase or program of the run. Without `--flash` it is `None`: the device keeps no PIN
/// from one start to the next. Said with the image, for the panel.
pub fn open_keystore(args: &DeviceArgs) -> Result<Option<(Box<dyn KeyStore>, FlashImage)>, String> {
    let Some(path) = args.flash.as_deref() else {
        return match args.flash_fail_from {
            None => Ok(None),
            Some(_) => Err(
                "--flash-fail=N: the image of the flash is wanted with it, --flash=<image>"
                    .to_string(),
            ),
        };
    };
    if args.flash_fail_from == Some(0) {
        return Err(format!(
            "--flash={path}: --flash-fail=0 is no cut: the first erase or program is the first"
        ));
    }
    let sectors = ImageSectors::open_or_create_erased(path)
        .map_err(|why| format!("--flash={path}: {why}"))?
        .with_fail_from(args.flash_fail_from);
    let image = FlashImage(Arc::new(Mutex::new(sectors)));
    let storage = open_flash(image.clone()).map_err(|why| format!("--flash={path}: {why}"))?;
    Ok(Some((
        Box::new(FlashKeyStore::new(storage, HostEntropy)) as Box<dyn KeyStore>,
        image,
    )))
}

pub fn build_device(board: &'static str, args: &DeviceArgs) -> (Panel, Session) {
    let card = match args.image.as_deref() {
        None => None,
        Some(path) => match FileBlocks::open(path) {
            Err(why) => {
                eprintln!("--sd={path}: {why}");
                std::process::exit(2);
            }
            Ok(blocks) => Some(Fat::new(Failing {
                card: blocks,
                from: args.fail_from.unwrap_or(u64::MAX),
                writes: 0,
            })),
        },
    };
    let storage = if card.is_some() { "image" } else { "absent" };
    // the smartcard of the slot, connected before anything else is made: a card that
    // cannot be reached is said and nothing starts
    let network = Network::from_name(&args.network).unwrap_or_else(|| {
        panic!(
            "a network the device knows (main, test, signet, regtest), not {:?}",
            args.network
        )
    });
    let smartcard: Option<Box<dyn RemoteKey>> = args.smartcard.as_deref().map(|said| {
        let path = &said["unix:".len()..];
        if !args.wallet.is_real() {
            eprintln!(
                "--smartcard={said}: the card's key is the real wallet's (not --wallet=recorded)"
            );
            std::process::exit(2);
        }
        match specte_satochip::unix::UnixCard::connect(path) {
            Ok(card) => {
                Box::new(specte_satochip::SatochipKey::new(card, HostRandom)) as Box<dyn RemoteKey>
            }
            Err(why) => {
                eprintln!("--smartcard={said}: {why}");
                std::process::exit(2);
            }
        }
    });
    let slot = if smartcard.is_some() {
        "satochip"
    } else {
        "absent"
    };
    let keystore = open_keystore(args).unwrap_or_else(|why| {
        eprintln!("{why}");
        std::process::exit(2);
    });
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str(args.network.clone()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let spec = Spec::load();
    // the real wallet by default (and with `--wallet=real`); the recorded answers with
    // `--wallet=recorded`
    let real = args.wallet.is_real();
    let stats: Option<&'static Stats> = real.then(|| &*Box::leak(Box::default()));
    let stepped = args.stepped.then(Stepped::default);
    let (width, height) = display_of(args.frontend);
    let mut panel = Panel::new(
        board,
        spec.legacy_commit.clone(),
        stats.map(|stats| ("host-urandom", stats)),
        storage,
        slot,
        stepped.clone(),
        width as usize,
        height as usize,
        args.frontend,
    );
    // the keystore is the keystore's where the device has an image of the flash, and the one
    // that keeps nothing where it has none: the device of before this flag
    let keystore: Box<dyn KeyStore> = match keystore {
        Some((keystore, image)) => {
            panel.keeps_of_flash(image);
            keystore
        }
        None => Box::new(AbsentKeyStore::new()),
    };
    let card: Box<dyn Storage> = match card {
        Some(card) => Box::new(card),
        None => Box::new(specte_model::AbsentCard::new()),
    };
    let wallet: Box<dyn specte_model::Crypto> = match stats {
        Some(stats) => {
            let real = match smartcard {
                Some(card) => RealCrypto::with_card(network, Some(Box::new(HostEntropy)), card),
                None => RealCrypto::with_entropy(network, Box::new(HostEntropy)),
            };
            let began = Instant::now();
            Box::new(TimedCrypto::new(
                Box::new(real),
                Box::new(move || began.elapsed().as_micros() as u64),
                stats,
            ))
        }
        None => Box::new(specte_model::VectorCrypto::new(&spec)),
    };
    let clock: Box<dyn Clock> = match stepped {
        Some(clock) => Box::new(clock),
        None => Box::new(Wallclock),
    };
    let session = match args.frontend {
        Frontend::Specter => Session::new(Model::with_keystore(
            spec, "boot", vars, clock, wallet, card, keystore,
        )),
        Frontend::SeedSigner => seedsigner_session(args, wallet, clock, spec, vars, card, keystore),
        Frontend::Krux => krux_session(args, wallet, clock, spec, vars, card, keystore),
    };
    (panel, session)
}

/// The Krux frontend on the wallet the loopback was built with: it keeps its key in its
/// memory alone (no keystore, no card) and persists nothing; its panel is the 320 by 480
/// of the Amigo it is made for.
#[cfg(feature = "krux")]
fn krux_session(
    args: &DeviceArgs,
    wallet: Box<dyn specte_model::Crypto>,
    clock: Box<dyn Clock>,
    _spec: Spec,
    _vars: BTreeMap<String, Var>,
    _card: Box<dyn Storage>,
    _keystore: Box<dyn KeyStore>,
) -> Session {
    Session::with_krux(specte_krux::Ui::new(
        wallet,
        clock,
        &args.network,
        specte_krux::theme::WIDTH,
        specte_krux::theme::HEIGHT,
    ))
}

#[cfg(not(feature = "krux"))]
fn krux_session(
    _args: &DeviceArgs,
    _wallet: Box<dyn specte_model::Crypto>,
    _clock: Box<dyn Clock>,
    _spec: Spec,
    _vars: BTreeMap<String, Var>,
    _card: Box<dyn Storage>,
    _keystore: Box<dyn KeyStore>,
) -> Session {
    eprintln!("{}", specte_device::KRUX_NOT_BUILT);
    std::process::exit(2)
}

/// The SeedSigner frontend on the wallet the loopback was built with: its seeds live in its
/// memory alone (no keystore, no card), and its panel is the 240 by 240 of its screens.
#[cfg(feature = "seedsigner")]
fn seedsigner_session(
    args: &DeviceArgs,
    wallet: Box<dyn specte_model::Crypto>,
    clock: Box<dyn Clock>,
    _spec: Spec,
    _vars: BTreeMap<String, Var>,
    _card: Box<dyn Storage>,
    _keystore: Box<dyn KeyStore>,
) -> Session {
    Session::with_seedsigner(specte_seedsigner::Ui::new(
        wallet,
        clock,
        &args.network,
        specte_seedsigner::theme::WIDTH,
        specte_seedsigner::theme::HEIGHT,
    ))
}

#[cfg(not(feature = "seedsigner"))]
fn seedsigner_session(
    _args: &DeviceArgs,
    _wallet: Box<dyn specte_model::Crypto>,
    _clock: Box<dyn Clock>,
    _spec: Spec,
    _vars: BTreeMap<String, Var>,
    _card: Box<dyn Storage>,
    _keystore: Box<dyn KeyStore>,
) -> Session {
    eprintln!("{}", specte_device::SEEDSIGNER_NOT_BUILT);
    std::process::exit(2)
}

pub fn say(stdout: &mut std::io::StdoutLock<'_>, text: &str) {
    let _ = writeln!(stdout, "{text}");
    let _ = stdout.flush();
}

pub fn bind_usb(address: &str, stdout: &mut std::io::StdoutLock<'_>) -> TcpListener {
    match TcpListener::bind(address) {
        Ok(listener) => listener,
        Err(e) => {
            say(
                stdout,
                &json!({ "event": "error", "where": "usb", "error": format!("cannot listen on {address}: {e}") })
                    .to_string(),
            );
            std::process::exit(2);
        }
    }
}

pub fn spawn_console(incoming: mpsc::Sender<Incoming>) {
    thread::spawn(move || console(incoming));
}
