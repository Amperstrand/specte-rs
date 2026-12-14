//! Shared host-side device plumbing for the `loopback` and `window` examples.
//!
//! The wallet behind the model's `Crypto` seam is the real one unless `--wallet=recorded`
//! asks for the recorded answers (`specte_device::WalletMode`). With `--smartcard=unix:<path>`
//! the key of the real wallet is a Satochip's, reached through the socket of a relay
//! (`satochip-tool serve --socket`): [`build_device`] connects it before anything else is made.

use std::collections::BTreeMap;
use std::io::{Read as _, Write as _};
use std::net::TcpListener;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc;
use std::sync::Arc;
use std::thread;
use std::time::Instant;

use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use embedded_graphics::prelude::Size;
use serde_json::{json, Value as J};
use specte_card::{BlockDevice, Fat, FileBlocks};
use specte_crypto::{Entropy, Network, RealCrypto, RemoteKey};
use specte_device::frame::{Frame, Geometry};
use specte_device::lines::LineReader;
use specte_device::timed::{Stats, TimedCrypto};
use specte_device::{Board, Session, WalletMode};
use specte_model::{Clock, Model, Spec, Storage, Var};
use specte_render::{draw as draw_screen, png, Canvas};

pub const WIDTH: usize = 480;
pub const HEIGHT: usize = 800;

pub struct Panel {
    board: &'static str,
    pixels: Vec<u8>,
    started: Instant,
    spec: String,
    wallet: Option<(&'static str, &'static Stats)>,
    card: &'static str,
    /// what is in the slot for a smartcard: the applet's name, or `absent`
    smartcard: &'static str,
    stepped: Option<Stepped>,
}

impl Panel {
    pub fn new(
        board: &'static str,
        spec: String,
        wallet: Option<(&'static str, &'static Stats)>,
        card: &'static str,
        smartcard: &'static str,
        stepped: Option<Stepped>,
    ) -> Panel {
        Panel {
            board,
            pixels: vec![0; WIDTH * HEIGHT * 4],
            started: Instant::now(),
            spec,
            wallet,
            card,
            smartcard,
            stepped,
        }
    }

    pub fn show(&mut self, session: &Session) {
        let mut drawn = vec![Rgb888::BLACK; WIDTH * HEIGHT];
        let size = Size::new(WIDTH as u32, HEIGHT as u32);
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
        let mut drawn = Vec::with_capacity(WIDTH * HEIGHT);
        let (pixels, _) = self.pixels.as_chunks::<4>();
        for &[b, g, r, _] in pixels {
            drawn.push(Rgb888::new(r, g, b));
        }
        let size = Size::new(WIDTH as u32, HEIGHT as u32);
        let canvas = Canvas::new(&mut drawn, size).ok_or_else(|| "canvas size mismatch".to_string())?;
        png::encode(&canvas).map_err(|e| e.to_string())
    }
}

impl Board for Panel {
    fn status(&mut self) -> J {
        json!({
            "sd": self.card == "image",
            "crypto": Stats::status_field(self.wallet.map(|(_, stats)| stats)),
        })
    }

    fn identity(&mut self) -> J {
        json!({
            "board": self.board,
            "version": env!("CARGO_PKG_VERSION"),
            "spec": self.spec,
            "wallet": self.wallet.is_some(),
            "crypto": if self.wallet.is_some() { "specte-wallet" } else { "recorded" },
            "renderer": "embedded-graphics",
            "entropy": self.wallet.map(|(said, _)| said).unwrap_or("not built in"),
            "storage": self.card,
            "smartcard": self.smartcard,
            "console": "sync",
            "clock": if self.stepped.is_some() { "step" } else { "wall" },
        })
    }

    fn framebuffer(&mut self) -> Result<Frame<'_>, String> {
        Ok(Frame {
            geometry: Geometry {
                base: 0,
                width: WIDTH as u32,
                lines: HEIGHT as u32,
                pitch: (WIDTH * 4) as u32,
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
                clock.0.fetch_add(ms.saturating_mul(1_000_000), Ordering::SeqCst);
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
                    eprintln!("--sd-fail={said}: the number of the write the card fails from is wanted");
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
        Self {
            network,
            wallet,
            stepped,
            image,
            fail_from,
            usb,
            smartcard,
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
            eprintln!("--smartcard={said}: the card's key is the real wallet's (not --wallet=recorded)");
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
    let slot = if smartcard.is_some() { "satochip" } else { "absent" };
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
    let panel = Panel::new(
        board,
        spec.legacy_commit.clone(),
        stats.map(|stats| ("host-urandom", stats)),
        storage,
        slot,
        stepped.clone(),
    );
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
    let session = Session::new(Model::with_storage(
        spec,
        "boot",
        vars,
        clock,
        wallet,
        card,
    ));
    (panel, session)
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
