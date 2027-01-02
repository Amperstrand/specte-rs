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
//!
//! `--smartcard=unix:<path>` puts a Satochip in the slot of the smartcard: `path` is the
//! socket of a relay that holds the card (`satochip-tool serve --reader <name> --socket
//! <path>`, or `--sim <host:port>` for the simulator of the applet). The key is the card's
//! then, and the real wallet asks it for public keys and signatures over the same `RemoteKey`
//! the firmware's slot will (`specte_satochip::SatochipKey`): the device comes up asking for
//! the PIN of the card, and never holds the seed. `!identity` says `"smartcard": "satochip"`.
//!
//! The device keeps a keystore at rest with `--flash=<image>`: a file of 96 KiB that stands
//! for sectors 2 to 4 of the internal flash of the board, made erased where there is none.
//! A PIN set in one run is the one asked for in the next, and `!identity` says
//! `"keystore": "flash"`. `--flash-fail=N` loses the power at the Nth erase or program of the
//! run. Without the image the device keeps no PIN from one start to the next.
//!
//! The camera host has a source of codes here too, with `--scanner=<host>:<port>`
//! (`loopback/scanner.rs`): a host writes one code per line to that port, and each one goes to
//! the session through the arm the firmware's loop has for a frame of the module
//! (`Scanner::read`), with the lines of the console the board says for it. What runs on the
//! host is what the firmware does with a frame; the module, its UART and its driver are the
//! firmware's (`gm65-scanner`, `firmware/src/gm65.rs`) and are not here. Without the argument
//! the device says nothing of a scanner, and does nothing with one.

#[path = "loopback/common.rs"]
mod common;
#[path = "loopback/scanner.rs"]
mod scanner;
#[path = "loopback/usb.rs"]
mod usb;

use std::sync::mpsc::{self, RecvTimeoutError};
use std::thread;
use std::time::Duration;

use common::{bind_usb, build_device, say, spawn_console, DeviceArgs, Incoming};
use specte_device::{Flow, Scanner, Session};

const MIN_WAIT: Duration = Duration::from_millis(5);
const WIDGETS: &str = "!widgets";

/// The screen as the renderer holds it, one line of JSON: every widget with its box, in the
/// order the renderer draws them. A command of this example alone ([`WIDGETS`]), not one of
/// the console of the firmware: the visual tooling reads it to tell an element of the port
/// from a pixel (tools/visual/tree.py).
fn widgets_line(session: &Session) -> String {
    let s = session.screen();
    let box_ = |x: i64, y: i64, w: i64, h: i64| serde_json::json!([x, y, w, h]);
    let mut widgets = Vec::new();
    for v in &s.labels {
        widgets.push(serde_json::json!({"kind": "label", "box": box_(v.x, v.y, v.w, v.h), "text": v.text, "size": v.size}));
    }
    for v in &s.buttons {
        widgets.push(
            serde_json::json!({"kind": "button", "box": box_(v.x, v.y, v.w, v.h), "text": v.text,
                                        "enabled": v.enabled}),
        );
    }
    for v in &s.switches {
        widgets.push(serde_json::json!({"kind": "switch", "box": box_(v.x, v.y, v.w, v.h), "action": v.action, "on": v.on}));
    }
    for v in &s.areas {
        widgets.push(
            serde_json::json!({"kind": "area", "box": box_(v.x, v.y, v.w, v.h), "text": v.text,
                                        "size": v.size, "masked": v.masked}),
        );
    }
    for v in &s.keys {
        widgets.push(serde_json::json!({"kind": "key", "box": box_(v.x, v.y, v.w, v.h), "text": v.text, "key": v.key}));
    }
    for v in &s.qrs {
        widgets.push(
            serde_json::json!({"kind": "qr", "box": box_(v.x, v.y, v.w, v.h), "text": v.text}),
        );
    }
    for v in &s.arcs {
        widgets.push(serde_json::json!({"kind": "arc", "box": box_(v.x, v.y, v.w, v.h)}));
    }
    for v in &s.mboxes {
        widgets.push(
            serde_json::json!({"kind": "mbox", "box": box_(v.x, v.y, v.w, v.h), "text": v.text}),
        );
    }
    for p in &s.pages {
        let text: Vec<&str> = p
            .rows
            .iter()
            .skip(p.first)
            .take(p.shown)
            .map(|r| r.text.as_str())
            .collect();
        widgets.push(serde_json::json!({"kind": "page", "box": box_(p.x, p.y, p.w, p.h), "text": text.join("\n"),
                                        "first": p.first, "of": p.rows.len(), "size": p.size}));
    }
    serde_json::json!({"event": "widgets", "template": s.template, "background": s.background,
                       "topbar": s.topbar, "widgets": widgets})
    .to_string()
}

fn main() {
    let raw_args: Vec<String> = std::env::args().skip(1).collect();
    let count_turns = raw_args.iter().any(|arg| arg == "--count-turns");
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
    let mut scanner = Scanner::new();
    if let Some(address) = args.scanner.as_deref() {
        let listener = scanner::bind(address, &mut stdout);
        let source = incoming.clone();
        thread::spawn(move || scanner::serve(listener, source));
        // what the firmware is told by its task of the scanner (`News::Said`): a line of the
        // console, and what the board keeps of it
        scanner.said(scanner::said(address));
        panel.keeps_of_scanner(scanner.told());
        say(&mut stdout, scanner.told().said_line().as_str());
    }
    if let Some(address) = args.usb.as_deref() {
        let listener = bind_usb(address, &mut stdout);
        thread::spawn(move || usb::serve(listener, incoming));
    }

    let mut waiting: Option<mpsc::Sender<String>> = None;
    let mut turns: u64 = 0;
    let mut timeouts: u64 = 0;
    loop {
        // Wait until the next animated frame is due (with a small floor so clock jitter
        // never spins); on non-animated screens or a stepped clock, block until a line arrives.
        let wait_ms = if args.stepped {
            None
        } else {
            session.next_frame_in_ms()
        };
        let next = match wait_ms {
            Some(ms) => inbox.recv_timeout(Duration::from_millis(ms).max(MIN_WAIT)),
            None => inbox.recv().map_err(|_| RecvTimeoutError::Disconnected),
        };
        turns += 1;
        let next = match next {
            Ok(next) => Some(next),
            Err(RecvTimeoutError::Timeout) => {
                timeouts += 1;
                None
            }
            Err(RecvTimeoutError::Disconnected) => break,
        };
        if session.refresh() && session.take_screen().is_some() {
            panel.show(&session);
        }
        let Some(next) = next else {
            continue;
        };
        let mut asked = None;
        let flow = match next {
            Incoming::Console(line) if line.trim_ascii_end() == WIDGETS.as_bytes() => {
                out.push(widgets_line(&session));
                Flow::Open
            }
            Incoming::Console(line) => session.command(&line, &mut out, &mut panel),
            Incoming::Wire { request, reply } => {
                asked = Some(reply);
                session.command(&usb::console_line(&request), &mut out, &mut panel)
            }
            // what the source read: the arm the firmware's loop has for a frame (`gm65::News`)
            Incoming::Scan(news) => {
                scanner::heard(&mut scanner, &mut session, news, &mut out);
                panel.keeps_of_scanner(scanner.told());
                Flow::Open
            }
            Incoming::End => break,
        };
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
    if count_turns {
        eprintln!("{{\"event\":\"loop_stats\",\"turns\":{turns},\"timeouts\":{timeouts}}}");
    }
}
