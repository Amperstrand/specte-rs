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
//! one, as the firmware's does, with the real wallet behind the model's `Crypto` seam: it comes
//! up without a key, takes one from the words the `mnemonic` command sends, makes one from the
//! entropy of the host, and signs what the host asks once the confirmation is tapped.
//! `--wallet=real` is still accepted and selects that default; `--wallet=recorded` puts the
//! recorded answers (`specte_model::VectorCrypto`) behind the seam instead, and `!identity`
//! says `"crypto": "recorded"` then. The arguments are read by `DeviceArgs::parse`
//! (`loopback/common.rs`), which the `window` example reads the same way.

#[path = "loopback/common.rs"]
mod common;
#[path = "loopback/usb.rs"]
mod usb;

use std::sync::mpsc::{self, RecvTimeoutError};
use std::thread;
use std::time::Duration;

use common::{bind_usb, build_device, say, spawn_console, DeviceArgs, Incoming};
use specte_device::Flow;

const POLL: Duration = Duration::from_millis(20);

fn main() {
    let raw_args: Vec<String> = std::env::args().skip(1).collect();
    let image = raw_args
        .iter()
        .find_map(|arg| arg.strip_prefix("--sd="))
        .map(str::to_string);
    let mut args = DeviceArgs::parse(&raw_args);
    args.image = image;
    let (mut panel, mut session) = build_device("loopback", &args);
    let mut out = Vec::new();
    panel.show(&session);
    session.take_screen();

    let stdout = std::io::stdout();
    let mut stdout = stdout.lock();
    say(
        &mut stdout,
        "specte-device loopback: a device that is all console; console up",
    );
    let opening = session.opening();
    say(&mut stdout, &opening);

    let (incoming, inbox) = mpsc::channel::<Incoming>();
    spawn_console(incoming.clone());
    if let Some(address) = args.usb.as_deref() {
        let listener = bind_usb(address, &mut stdout);
        thread::spawn(move || usb::serve(listener, incoming));
    }

    let mut waiting: Option<mpsc::Sender<String>> = None;
    loop {
        // the wait for a line ends early only while an animated code is on the panel, so that
        // its next frame is drawn on time; a device with nothing to animate sleeps as before
        let next = if session.animating() {
            inbox.recv_timeout(POLL)
        } else {
            inbox.recv().map_err(|_| RecvTimeoutError::Disconnected)
        };
        let next = match next {
            Ok(next) => Some(next),
            Err(RecvTimeoutError::Timeout) => None,
            Err(RecvTimeoutError::Disconnected) => break,
        };
        if session.refresh() && session.take_screen().is_some() {
            panel.show(&session);
        }
        let Some(next) = next else {
            continue;
        };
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
