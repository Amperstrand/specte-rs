//! The scanner of the camera host behind a TCP port, for the loopback and the window: where
//! the board has the GM65 on its UART (`firmware/src/gm65.rs`), a host writes codes to a
//! socket (`--scanner=<host>:<port>`).
//!
//! Nothing here is the module: there is no UART, no baud ladder and no driver in this file;
//! those are the firmware's and the `gm65-scanner` crate's. What the host shares with the
//! board is what comes after the port: [`heard`], the arm the firmware's loop has for what
//! the scanner brought (`gm65::News::Frame` and `News::TooLong`), which hands the frame to the
//! session through the same `specte_device::Scanner`.
//!
//! A host writes one code per line: any bytes, and `\n` ends the code. One connection is
//! served at a time, as the module is one stream of codes: what the next connection brings is
//! read once the one before it closed, and a code left without its end when its connection
//! closed is dropped with it.
//!
//! A code may hold at most [`LIMIT`] bytes on this port. A longer one is let go of whole, up
//! to its end of line, and said to be ([`News::TooLong`]), as the reader of the firmware lets
//! a code go that is longer than it holds.

use std::io::Read as _;
use std::net::{TcpListener, TcpStream};
use std::sync::mpsc::Sender;

use serde_json::json;
use specte_device::{Scanner, ScannerSaid, Session};

use crate::{say, Incoming};

/// The most one code may hold on this port, its end of line not counted: 8 KiB.
///
/// A scan takes a frame of 4,000 bytes at most (`specte_model::MAX_FRAME_BYTES`); a frame
/// beyond that ends the scan with its alert. The port holds twice that, so that on this road
/// the bound is the device's own: a frame past it reaches the device, where on the board the
/// reader of the firmware lets a code go beyond 2,048 bytes before the device sees it
/// (`rust/board/README.md`). The limit is the port's, as the limit of the wire is: a server
/// any process of the host can talk to holds no more than it says, whatever a host sends.
pub const LIMIT: usize = 8 * 1024;

/// What the port read, as the task of the scanner tells the loop of the firmware
/// (`gm65::News`, without what a UART alone can bring).
#[derive(Debug, PartialEq, Eq)]
pub enum News {
    /// A code, without its end of line.
    Frame(Vec<u8>),
    /// A code longer than [`LIMIT`]: let go of, and nothing of it kept.
    TooLong,
}

/// Splits what a connection brings into codes.
#[derive(Default)]
pub struct Codes {
    held: Vec<u8>,
    overlong: bool,
}

impl Codes {
    /// The codes that ended among these bytes, in order; the rest is kept until its end of
    /// line comes. A code over [`LIMIT`] keeps nothing from the byte that went past it.
    pub fn push(&mut self, bytes: &[u8]) -> Vec<News> {
        let mut news = Vec::new();
        let mut rest = bytes;
        while let Some(at) = rest.iter().position(|&byte| byte == b'\n') {
            self.hold(&rest[..at]);
            news.push(self.ended());
            rest = &rest[at + 1..];
        }
        self.hold(rest);
        news
    }

    fn hold(&mut self, bytes: &[u8]) {
        if self.overlong {
            return;
        }
        if self.held.len() + bytes.len() > LIMIT {
            self.held = Vec::new();
            self.overlong = true;
            return;
        }
        self.held.extend_from_slice(bytes);
    }

    fn ended(&mut self) -> News {
        if core::mem::take(&mut self.overlong) {
            return News::TooLong;
        }
        News::Frame(core::mem::take(&mut self.held))
    }
}

/// Listens on `address` for the codes of a host, or says why it cannot and ends the device.
pub fn bind(address: &str, stdout: &mut std::io::StdoutLock<'_>) -> TcpListener {
    match TcpListener::bind(address) {
        Ok(listener) => listener,
        Err(e) => {
            say(
                stdout,
                &json!({
                    "event": "error",
                    "where": "scanner",
                    "error": format!("cannot listen on {address}: {e}"),
                })
                .to_string(),
            );
            std::process::exit(2);
        }
    }
}

/// Serves the connections of the port one at a time, until the device is gone: a code the
/// main loop can no longer take ends the port, and the listener with it.
pub fn serve(listener: TcpListener, incoming: Sender<Incoming>) {
    for stream in listener.incoming() {
        match stream {
            Ok(stream) => {
                if !serve_one(stream, &incoming) {
                    return;
                }
            }
            // a connection that failed to open is not the device's to answer: the next one
            Err(_) => continue,
        }
    }
}

/// One connection, as long as it stays open: each code that ends goes to the main loop.
/// `false` once the device is gone, `true` when the connection ended and the port goes on.
fn serve_one(mut stream: TcpStream, incoming: &Sender<Incoming>) -> bool {
    let mut codes = Codes::default();
    let mut read = [0u8; 4096];
    loop {
        let Ok(count) = stream.read(&mut read) else {
            return true;
        };
        if count == 0 {
            return true; // the host closed the connection
        }
        for news in codes.push(&read[..count]) {
            if incoming.send(Incoming::Scan(news)).is_err() {
                return false; // the device is gone
            }
        }
    }
}

/// What the device does with what the port read: the arm the firmware's loop has for a frame
/// of the module, and for a code its reader let go of. The lines to say are appended to `out`;
/// the screen the session came to is its own to show again (`Session::take_screen`).
pub fn heard(scanner: &mut Scanner, session: &mut Session, news: News, out: &mut Vec<String>) {
    match news {
        News::Frame(frame) => {
            scanner.read(session, &frame, out);
        }
        News::TooLong => scanner.too_long(out),
    }
}

/// What the source of the codes says of itself, as the firmware is told by its task
/// (`News::Said`): the port reads codes, and where it reads them. The `model` the device
/// keeps is a description of the source, not of a module: there is none on this road.
pub fn said(address: &str) -> ScannerSaid {
    ScannerSaid::Reading {
        model: Box::leak(format!("a source of frames on {address}").into_boxed_str()),
    }
}
