//! A device that is all console: the session behind standard input and output.
//!
//! It reads the lines the harness sends the way the firmware's loop reads them (`LineReader`
//! for the framing, then `Session::command`) and writes what the firmware writes. Nothing
//! here is on a board. It is the board's line to develop a host-side driver against, and the
//! one place where framing and session are run together on the host.
//!
//! ```
//! cargo host-run -p specte-device --example loopback -- regtest
//! ```
//!
//! The one argument is the network the device says it is on. The device comes up as a fresh
//! one, as the firmware's does. With `--wallet=real` the device has the real wallet behind
//! the model's `Crypto` seam instead of the recorded answers: it comes up without a key,
//! takes one from the words the `mnemonic` command sends, makes one from the entropy of the
//! host, and signs what the host asks once the confirmation is tapped. `quit` and
//! `!reset` end the process where the firmware would start the chip over. What it cannot
//! do is feel a finger: there are no taps here. A slide is made for a tool by the `slide`
//! command (`Session::slide`), through the pointer and the slide of the board.
//!
//! `!fb` dumps a framebuffer too, the one the renderer would put on a panel for the screen
//! shown: the format goes through `decode_frame` and `frame_to_image` of the harness and comes
//! out as the renderer's picture. It is not what a panel shows; nothing here is a panel.
//!
//! `--sd=<image>` puts a card in the slot: the file is a raw FAT volume (`mkfs.vfat -I`, as
//! the legacy mounts its card, raw), read and written in place through the `Storage` seam
//! of the model, and `!status` answers `"sd": true`. Without the flag there is no card,
//! `!status` answers `"sd": false`, and a save shows the error the legacy shows for a
//! missing card. A file that is not a volume is a card that cannot be used: every save
//! fails with the error of the legacy. `!identity` says which of the two stands behind
//! the seam in `"storage"`, and says of the console that it is synchronous
//! (`"console": "sync"`): a line is answered whole, every screen it shows and its
//! acknowledgement, before the next line is read, so nothing it says for a command comes
//! after the acknowledgement of it. `tools/run_stories.py --pacing events` reads the
//! screens of a step from that answer and waits for none.
//!
//! `--sd-fail=<n>` is for the tests alone, with `--sd=<image>`: the card fails from the
//! `n`-th block it is asked to write, and for every one after it, like a card that gives
//! up between the question and the write. The blocks before it are written.
//!
//! A request of the host is a line too, the USB side of the device:
//! `{"cmd":"host","request":"fingerprint"}` is answered with `{"event":"host",..}` and the
//! acknowledgement; `{"cmd":"host","request":"sign cHNi..."}` shows the confirmation and
//! waits for the user, who is not here: without a `confirm` label nothing is ever tapped, so
//! the request waits until the line `{"cmd":"click","text":"Cancel"}` (or `Confirm`) comes.
//!
//! A frame of the camera is a line too, on the scan screen alone:
//! `{"cmd":"scan","frame":"p1of4 cHNi..."}`; the acknowledgement says how far the code is
//! (`"part"`, `"of"`), or why a frame was not taken (`"refused"`), and a code read whole
//! shows the first screen of the request it is. With `--clock=step` the clock of the model
//! stands still until the line `{"cmd":"tick","ms":N}` steps it, and the screen is sent
//! again: the frame of an animated code is read on demand, `tick` then `!fb`.
//! `!identity` says which clock stands behind the model (`"clock"`).
//!
//! `--usb=<address>` is the wire of Specter-DIY on a TCP port, as the legacy simulator has
//! it on 8789 (`examples/loopback/usb.rs`): a host that speaks to a Specter-DIY over a
//! serial port or a socket speaks to this. The bytes are the legacy's (`specte_device::wire`)
//! and a command goes in as a request of the host on the console's path: the request is on
//! the console's log, and one that needs the user waits for a tap on the console.

#[path = "loopback/usb.rs"]
mod usb;

use std::collections::BTreeMap;
use std::io::{Read as _, Write as _};
use std::net::TcpListener;
use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc;
use std::thread;
use std::time::Instant;

use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use embedded_graphics::prelude::Size;
use serde_json::{json, Value as J};
use specte_card::{BlockDevice, Fat, FileBlocks};
use specte_crypto::{Entropy, Network, RealCrypto};
use specte_device::frame::{Frame, Geometry};
use specte_device::lines::LineReader;
use specte_device::timed::{Stats, TimedCrypto};
use specte_device::{Board, Flow, Session};
use specte_model::{Clock, Model, Spec, Storage, Var};
use specte_render::{draw as draw_screen, Canvas};

/// The panel the firmware draws on is 480 by 800.
const WIDTH: usize = 480;
const HEIGHT: usize = 800;

/// The loopback's "panel": the last screen as the renderer drew it, in the bytes a framebuffer
/// of ARGB8888 holds; and what it says of itself when asked, as a board does.
struct Panel {
    pixels: Vec<u8>,
    started: Instant,
    spec: String,
    /// the wallet the device has: what it is fed by, and the figures of its calls
    wallet: Option<(&'static str, &'static Stats)>,
    /// the card in the slot, as `!identity` names it: `image` or `absent`
    card: &'static str,
    /// the clock of the model where `--clock=step` said so, shared with the model
    stepped: Option<Stepped>,
}

impl Panel {
    fn new(
        spec: String,
        wallet: Option<(&'static str, &'static Stats)>,
        card: &'static str,
        stepped: Option<Stepped>,
    ) -> Panel {
        Panel {
            pixels: vec![0; WIDTH * HEIGHT * 4],
            started: Instant::now(),
            spec,
            wallet,
            card,
            stepped,
        }
    }

    /// Draw a screen the way the firmware does, and keep what a panel would then hold.
    fn show(&mut self, session: &Session) {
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
}

impl Board for Panel {
    fn status(&mut self) -> J {
        // a card only where one was attached with `--sd=<image>`, as a board reports its
        // slot; and the wallet's figures, said as the board says them: `null` where there
        // is no wallet
        json!({
            "sd": self.card == "image",
            "crypto": Stats::status_field(self.wallet.map(|(_, stats)| stats)),
        })
    }

    fn identity(&mut self) -> J {
        json!({
            "board": "loopback",
            "version": env!("CARGO_PKG_VERSION"),
            "spec": self.spec,
            "wallet": self.wallet.is_some(),
            "crypto": if self.wallet.is_some() { "specte-wallet" } else { "recorded" },
            "renderer": "embedded-graphics",
            "entropy": self.wallet.map(|(said, _)| said).unwrap_or("not built in"),
            "storage": self.card,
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
            // the clock of the wall runs on: no line steps it
            None => false,
            Some(clock) => {
                clock.0.fetch_add(ms.saturating_mul(1_000_000), Ordering::SeqCst);
                true
            }
        }
    }
}

/// A card that fails from one of its writes on, for the tests (`--sd-fail=<n>`).
struct Failing<B> {
    card: B,
    from: u64,
    writes: u64,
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
            // a card that gives up: nothing is written, and the call says it failed
            return Err(std::io::Error::other(format!("the card failed at its write {}", self.writes)));
        }
        self.card.write(block, from)
    }
}

/// The model's clock on a host: the wall clock.
struct Wallclock;

/// The entropy of the host, for the example alone: `/dev/urandom`, read whole or not at
/// all. (`OsEntropy` of the crate needs an operating system in the crate's own build,
/// and the device crate links the wallet as the firmware does.)
struct HostEntropy;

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
struct Stepped(Arc<AtomicU64>);

impl Clock for Stepped {
    fn now_ns(&mut self) -> u64 {
        self.0.load(Ordering::SeqCst)
    }
}

/// What comes to the device: a line of its console, a command the wire took (with the way
/// back to the connection that asked), or the end of the console.
enum Incoming {
    Console(Vec<u8>),
    Wire {
        request: Vec<u8>,
        reply: mpsc::Sender<String>,
    },
    End,
}

/// The console: the lines of standard input, as the firmware's loop reads them.
fn console(incoming: mpsc::Sender<Incoming>) {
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

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let network = args
        .iter()
        .find(|arg| !arg.starts_with("--"))
        .cloned()
        .unwrap_or_else(|| "regtest".to_string());
    let real = args.iter().any(|arg| arg == "--wallet=real");
    // `--clock=step`: the clock of the model stands still until a `tick` line steps it
    let stepped = args.iter().any(|arg| arg == "--clock=step");
    // `--sd=<image>`: the card of the device is a raw FAT volume in that file
    let image = args.iter().find_map(|arg| arg.strip_prefix("--sd="));
    // `--sd-fail=<n>`: the card of the tests, which fails from its n-th written block on
    let fail_from = args.iter().find_map(|arg| arg.strip_prefix("--sd-fail=")).map(|said| {
        said.parse::<u64>().unwrap_or_else(|_| {
            eprintln!("--sd-fail={said}: the number of the write the card fails from is wanted");
            std::process::exit(2);
        })
    });
    let card = match image {
        None => None,
        Some(path) => match FileBlocks::open(path) {
            Err(why) => {
                eprintln!("--sd={path}: {why}");
                std::process::exit(2);
            }
            // the card of the tests around it in every case: it fails from no write where
            // `--sd-fail` said none
            Ok(blocks) => Some(Fat::new(Failing { card: blocks, from: fail_from.unwrap_or(u64::MAX), writes: 0 })),
        },
    };
    let storage = if card.is_some() { "image" } else { "absent" };
    let usb = args.iter().find_map(|arg| arg.strip_prefix("--usb="));
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str(network.clone()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let spec = Spec::load();
    // the figures of the wallet's calls outlive this frame, as the model holds the wallet
    let stats: Option<&'static Stats> = real.then(|| &*Box::leak(Box::default()));
    let stepped = stepped.then(Stepped::default);
    let mut panel = Panel::new(
        spec.legacy_commit.clone(),
        stats.map(|stats| ("host-urandom", stats)),
        storage,
        stepped.clone(),
    );
    // the card of the seam: the image where one was attached, none otherwise
    let card: Box<dyn Storage> = match card {
        Some(card) => Box::new(card),
        None => Box::new(specte_model::AbsentCard::new()),
    };
    // the wallet: the real one where `--wallet=real` says so, else the recorded answers
    let wallet: Box<dyn specte_model::Crypto> = match stats {
        Some(stats) => {
            let real = Network::from_name(&network)
                .map(|network| RealCrypto::with_entropy(network, Box::new(HostEntropy)))
                .unwrap_or_else(|| {
                    panic!("a network the device knows (main, test, signet, regtest), not {network:?}")
                });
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
    let mut session = Session::new(Model::with_storage(spec, "boot", vars, clock, wallet, card));
    let mut out = Vec::new();
    panel.show(&session);

    let stdout = std::io::stdout();
    let mut stdout = stdout.lock();
    let say = |stdout: &mut std::io::StdoutLock<'_>, text: &str| {
        let _ = writeln!(stdout, "{text}");
        let _ = stdout.flush();
    };
    say(
        &mut stdout,
        "specte-device loopback: a device that is all console; console up",
    );
    let opening = session.opening();
    say(&mut stdout, &opening);

    // the wire, on the port given: without one there is none, as without a cable
    let (incoming, inbox) = mpsc::channel::<Incoming>();
    let of_the_console = incoming.clone();
    thread::spawn(move || console(of_the_console));
    if let Some(address) = usb {
        match TcpListener::bind(address) {
            Ok(listener) => {
                thread::spawn(move || usb::serve(listener, incoming));
            }
            Err(e) => {
                say(
                    &mut stdout,
                    &json!({ "event": "error", "where": "usb", "error": format!("cannot listen on {address}: {e}") })
                        .to_string(),
                );
                std::process::exit(2);
            }
        }
    }

    // as long as the firmware's: a PSBT to sign comes on one line
    let mut waiting: Option<mpsc::Sender<String>> = None;
    while let Ok(next) = inbox.recv() {
        let (line, asked) = match next {
            Incoming::Console(line) => (line, None),
            Incoming::Wire { request, reply } => (usb::console_line(&request), Some(reply)),
            Incoming::End => break,
        };
        let flow = session.command(&line, &mut out, &mut panel);
        for answer in &out {
            say(&mut stdout, answer);
        }
        usb::route(&out, asked, &mut waiting);
        out.clear();
        // the answer goes out first; then the panel shows what the answer was about
        if session.take_screen().is_some() {
            panel.show(&session);
        }
        if flow != Flow::Open {
            say(
                &mut stdout,
                "(the device starts over; this loopback ends here)",
            );
            break;
        }
    }
}
