//! The wire of Specter-DIY behind a TCP port, for the loopback: what the legacy simulator
//! does with its port 8789.
//!
//! One connection is served at a time, as the legacy's client connects (`hwidevice.py`: one
//! connection per query, closed after the answer). What a connection brings goes through the
//! codec (`specte_device::wire`). A command it took goes in as a request of the host on the
//! one path the console line uses: `{"cmd":"host","request":..}` given to the session by the
//! main loop, and nothing else in it. The wire has no confirm label, so a request that needs
//! the user waits there until a tap comes on the console; the answer is written to the
//! connection that asked when the session gives it ([`route`]).
//!
//! What is not on the wire is everything of the console: `!fb`, `!identity`, `!wipe`, the
//! `mnemonic` command and a line of JSON are, to the wire, commands like any other, which no
//! app of the legacy knows.
//!
//! A command may hold at most [`LIMIT`] bytes on this port: a longer one is answered
//! [`TOO_LONG`]. That limit is the port's (the legacy has none of its own), as the port is a
//! server any process of the host can talk to. The port never closes a connection on its own:
//! a request that waits for the user holds its connection for as long as the user takes, by
//! design, and the connection after it waits in the queue of the listener.

use std::io::{Read as _, Write as _};
use std::net::{TcpListener, TcpStream};
use std::sync::mpsc::Sender;

use serde_json::{json, Value as J};
use specte_device::wire::{take, Command, Port, Receiver, Sender as OnTheWire, Taken, READ};

use crate::Incoming;

/// Serves the connections of the port one at a time, until the device is gone.
pub fn serve(listener: TcpListener, incoming: Sender<Incoming>) {
    for stream in listener.incoming() {
        match stream {
            Ok(stream) => serve_one(stream, &incoming),
            // a connection that failed to open is not the device's to answer: the next one
            Err(_) => continue,
        }
    }
}

/// One connection, as long as it stays open: a command ready is acknowledged at once, and
/// the answer follows when the session gives it.
fn serve_one(mut stream: TcpStream, incoming: &Sender<Incoming>) {
    // the acknowledgement goes out as it is written, not with what follows it
    let _ = stream.set_nodelay(true);
    let mut receiver = Receiver::with_limit(LIMIT);
    let mut read = [0u8; READ];
    loop {
        let Ok(count) = stream.read(&mut read) else {
            return;
        };
        if count == 0 {
            return; // the host closed the connection
        }
        let command = match receiver.push(&read[..count]) {
            Taken::Nothing => continue,
            Taken::TooLong => {
                // acknowledged as any command is, then answered in the form of the legacy's
                // errors (usb.py:162, :169-170); what is left of that command is dropped
                let mut socket = Socket(&mut stream);
                let mut on_the_wire = OnTheWire::new(&mut socket);
                on_the_wire.ack();
                on_the_wire.respond(TOO_LONG.as_bytes());
                continue;
            }
            Taken::Command(command) => command,
        };
        if take(&command) == Command::Empty {
            // the empty command is answered with an empty line, before the session is asked
            // (usb.py:70-73)
            let mut socket = Socket(&mut stream);
            let mut on_the_wire = OnTheWire::new(&mut socket);
            on_the_wire.ack();
            on_the_wire.respond(b"");
            continue;
        }
        {
            // first send the host that we are processing data (usb.py:161-162)
            let mut socket = Socket(&mut stream);
            OnTheWire::new(&mut socket).ack();
        }
        // the request waits for the user as long as it takes; nothing is read from this
        // connection until it is answered
        let (reply, answer) = std::sync::mpsc::channel();
        let sent = incoming
            .send(Incoming::Wire {
                request: command,
                reply,
            })
            .is_ok();
        if !sent {
            return; // the device is gone
        }
        let Ok(result) = answer.recv() else { return };
        let mut socket = Socket(&mut stream);
        OnTheWire::new(&mut socket).answer(&result);
    }
}

/// The connection as the legacy's `self.usb`: one call of `write` for each of its calls.
struct Socket<'a>(&'a mut TcpStream);

impl Port for Socket<'_> {
    fn write(&mut self, bytes: &[u8]) {
        let _ = self.0.write_all(bytes);
    }
}

/// The most one command may hold on this port, its end not counted: 1 MiB.
///
/// A choice of the port, not of the legacy, which writes the command to a file on its card
/// (`usb.py:117`) and has no limit of its own. The largest request of a host in the stories
/// is 377 bytes; a PSBT grows by about 455 bytes of base64 for each of its inputs when each
/// coin comes from a transaction of a few outputs (100 inputs: 45,860; 300: 136,192; measured
/// with Bitcoin Core v27.1 on regtest, `docs/research/experiments/2026-12-10-usb-wire-
/// protocol/psbt-sizes.txt`), so this leaves room for seven times the PSBT of 300 inputs,
/// and holds the memory a host without an end can make the device hold to a megabyte.
pub const LIMIT: usize = 1024 * 1024;

/// What the port answers a command over [`LIMIT`], in the form of the legacy's errors.
pub const TOO_LONG: &str = "error: command too long";

/// The line the legacy's host has for a device that cannot take a command
/// (`HostError("Device is busy")`, usb.py:67-68).
///
/// The legacy raises it only if it has no manager at all (usb.py:67-68), and its loop never
/// lets that happen (`update` returns before reading while the manager is `None`, :152-153, and
/// every host has its manager from boot): the legacy never answers it. While a command is
/// processed the legacy reads nothing, so a second command waits in its buffer until the first
/// is done. The port has the console as a second way in, which the legacy has not: when a
/// request of the console waits for the user and one comes on the wire, this line is the wire's
/// answer at once, where the legacy would have let it wait. That is a choice of the port, said in the note of
/// `docs/research/experiments/2026-12-10-usb-wire-protocol.md`, not a behaviour of the legacy.
/// The model refuses a request under one that waits the same way, whichever host brought the
/// first (`Model::BUSY`; a request of the camera waits and one comes on the wire): the line is
/// then the answer of the host itself, on the event of the host, not this refusal of the
/// acknowledgement (`DIV.one-request-at-a-time`, #532).
pub const BUSY: &str = "error: Device is busy";

/// Carries what the session said to the connection that asked.
///
/// `asked` is the connection of a request the session was just given; `waiting` the one of a
/// request still waiting for the user. The answer of the host (`{"event":"host",..}`) goes to
/// the connection that asked, when the session gives it: in the same answer when the request
/// needed no user, or with a later tap. A request the session did not take (its
/// acknowledgement of `host` is not ok: another request waits) is answered [`BUSY`].
pub fn route(out: &[String], asked: Option<Sender<String>>, waiting: &mut Option<Sender<String>>) {
    let mut reply = asked;
    let mut refused = false;
    for line in out {
        let Ok(event) = serde_json::from_str::<J>(line) else {
            continue;
        };
        match (event["event"].as_str(), event["result"].as_str()) {
            (Some("host"), Some(result)) => {
                if let Some(reply) = reply.take().or_else(|| waiting.take()) {
                    let _ = reply.send(result.to_string());
                }
            }
            (Some("ack"), _) if event["cmd"] == "host" && event["ok"] == false => refused = true,
            _ => {}
        }
    }
    if let Some(reply) = reply {
        if refused {
            let _ = reply.send(BUSY.to_string());
        } else {
            *waiting = Some(reply);
        }
    }
}

/// The console line a command of the wire goes in as: the request of the host, and no
/// confirm label (the wire has none to give). A read of the port is bytes and the request is
/// text: bytes that are not UTF-8 are read as U+FFFD, each in place of its sequence.
pub fn console_line(request: &[u8]) -> Vec<u8> {
    json!({ "cmd": "host", "request": String::from_utf8_lossy(request) })
        .to_string()
        .into_bytes()
}
