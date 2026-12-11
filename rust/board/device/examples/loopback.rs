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
//! do is feel a finger: there are no taps here.
//!
//! `!fb` dumps a framebuffer too, the one the renderer would put on a panel for the screen
//! shown: the format goes through `decode_frame` and `frame_to_image` of the harness and comes
//! out as the renderer's picture. It is not what a panel shows; nothing here is a panel.
//!
//! A request of the host is a line too, the USB side of the device:
//! `{"cmd":"host","request":"fingerprint"}` is answered with `{"event":"host",..}` and the
//! acknowledgement; `{"cmd":"host","request":"sign cHNi..."}` shows the confirmation and
//! waits for the user, who is not here: without a `confirm` label nothing is ever tapped, so
//! the request waits until the line `{"cmd":"click","text":"Cancel"}` (or `Confirm`) comes.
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
use std::sync::mpsc;
use std::thread;
use std::time::Instant;

use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use embedded_graphics::prelude::Size;
use serde_json::{json, Value as J};
use specte_crypto::{Entropy, Network, RealCrypto};
use specte_device::frame::{Frame, Geometry};
use specte_device::lines::LineReader;
use specte_device::timed::{Stats, TimedCrypto};
use specte_device::{Board, Flow, Session};
use specte_model::{Clock, Model, Spec, Var};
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
}

impl Panel {
    fn new(spec: String, wallet: Option<(&'static str, &'static Stats)>) -> Panel {
        Panel {
            pixels: vec![0; WIDTH * HEIGHT * 4],
            started: Instant::now(),
            spec,
            wallet,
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
        // no SD card, as a board without one reports it; and the wallet's figures, said as
        // the board says them: `null` where there is no wallet
        json!({
            "sd": false,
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
    let usb = args.iter().find_map(|arg| arg.strip_prefix("--usb="));
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str(network.clone()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let spec = Spec::load();
    // the figures of the wallet's calls outlive this frame, as the model holds the wallet
    let stats: Option<&'static Stats> = real.then(|| &*Box::leak(Box::default()));
    let mut panel = Panel::new(
        spec.legacy_commit.clone(),
        stats.map(|stats| ("host-urandom", stats)),
    );
    let mut session = Session::new(if let Some(stats) = stats {
        let wallet = Network::from_name(&network)
            .map(|network| RealCrypto::with_entropy(network, Box::new(HostEntropy)))
            .unwrap_or_else(|| {
                panic!("a network the device knows (main, test, signet, regtest), not {network:?}")
            });
        let began = Instant::now();
        let wallet = Box::new(TimedCrypto::new(
            Box::new(wallet),
            Box::new(move || began.elapsed().as_micros() as u64),
            stats,
        ));
        Model::with_crypto(spec, "boot", vars, Box::new(Wallclock), wallet)
    } else {
        Model::with_clock(spec, "boot", vars, Box::new(Wallclock))
    });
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
