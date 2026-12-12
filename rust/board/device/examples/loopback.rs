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

#[path = "loopback/common.rs"]
mod common;
#[path = "loopback/usb.rs"]
mod usb;

use std::sync::mpsc;
use std::thread;

use common::{bind_usb, build_device, say, spawn_console, DeviceArgs, Incoming};
use specte_device::Flow;

fn main() {
    let raw_args: Vec<String> = std::env::args().skip(1).collect();
    let real = raw_args.iter().any(|arg| arg == "--wallet=real");
    let image = raw_args
        .iter()
        .find_map(|arg| arg.strip_prefix("--sd="))
        .map(str::to_string);
    let mut args = DeviceArgs::parse(&raw_args);
    args.real = real;
    args.image = image;
    let (mut panel, mut session) = build_device("loopback", &args);
    let mut out = Vec::new();
    panel.show(&session);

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
