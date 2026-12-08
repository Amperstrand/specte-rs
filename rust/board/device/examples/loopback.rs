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
//! A request of the host is a line too, the USB side of the device:
//! `{"cmd":"host","request":"fingerprint"}` is answered with `{"event":"host",..}` and the
//! acknowledgement; `{"cmd":"host","request":"sign cHNi..."}` shows the confirmation and
//! waits for the user, who is not here: without a `confirm` label nothing is ever tapped, so
//! the request waits until the line `{"cmd":"click","text":"Cancel"}` (or `Confirm`) comes.

use std::collections::BTreeMap;
use std::io::{Read as _, Write as _};

use specte_crypto::{Entropy, Network, RealCrypto};
use specte_device::lines::LineReader;
use specte_device::{Flow, Session};
use specte_model::{Clock, Model, Spec, Var};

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

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let network = args
        .iter()
        .find(|arg| !arg.starts_with("--"))
        .cloned()
        .unwrap_or_else(|| "regtest".to_string());
    let real = args.iter().any(|arg| arg == "--wallet=real");
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str(network.clone()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let clock = || Box::new(Wallclock) as Box<dyn Clock>;
    let mut session = Session::new(if real {
        let wallet = Network::from_name(&network)
            .map(|network| RealCrypto::with_entropy(network, Box::new(HostEntropy)))
            .unwrap_or_else(|| {
                panic!("a network the device knows (main, test, signet, regtest), not {network:?}")
            });
        Model::with_crypto(Spec::load(), "boot", vars, clock(), Box::new(wallet))
    } else {
        Model::with_clock(Spec::load(), "boot", vars, clock())
    });
    let mut out = Vec::new();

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

    let mut reader = LineReader::<512>::new();
    for byte in std::io::stdin().lock().bytes() {
        let Ok(byte) = byte else { break };
        let Some(line) = reader.push(byte) else {
            continue;
        };
        let flow = session.command(line, &mut out, &mut ());
        for answer in &out {
            say(&mut stdout, answer);
        }
        out.clear();
        if flow != Flow::Open {
            say(
                &mut stdout,
                "(the device starts over; this loopback ends here)",
            );
            break;
        }
    }
}
