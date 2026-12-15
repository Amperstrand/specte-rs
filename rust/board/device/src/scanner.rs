//! The scanner of the camera host, a GM65 on a UART of the board: what it said of itself,
//! and what the device does with a frame it read.
//!
//! The driver of the module is the crate of the organization (`gm65-scanner`), wired
//! through [`crate::gm65`] (the baud ladder, scan policy and read-to-news glue, tested on
//! the host against a virtual module) and `firmware/src/gm65.rs` (the board's USART6,
//! timers and channel). Here is the half that turns what the scanner said and read into
//! console lines, `!status` / `!identity` fields, and [`Session::scan`] calls (`tests/scanner.rs`);
//! every source of frames hands them the same way: the module, a line of the console
//! (`{"cmd":"qr",..}`, which reaches the same [`Session::scan`]), or a tool that replays
//! frames the legacy made.
//!
//! - What the scanner said of itself ([`ScannerSaid`]): the line of the console once the
//!   ladder of the crate is over, the field `scanner` of `!status` ([`ScannerTold`]), and
//!   whether the scanner reads codes, which `!identity` says as it says `sd` for the card.
//!   The ladder takes seconds (about seven where nothing is where the scanner would be), so
//!   the firmware runs it apart from its boot: the device is up before the scanner has said
//!   anything, and a board without the rig boots as it did.
//! - What becomes of a frame ([`Scanner::read`]): the text of a code without its end of
//!   line is handed to the session as the `qr` line of the console brings one, after a
//!   line of the console that says the frame and its length (`{"event":"scanner",..}`, as
//!   a touch has its `pointer` line). Where no scan is open a frame changes nothing and
//!   says nothing: the module reads whatever is in view of it, the model refuses such a
//!   frame alone (`no scan`), and a line for every code in view would stand between the
//!   lines a tool asks for. `!status` counts them.

use alloc::string::{String, ToString};
use alloc::vec::Vec;
use core::fmt::Write as _;

use serde_json::{json, Value as J};

use crate::lines::LineBuf;
use crate::Session;

/// What the scanner said of itself.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ScannerSaid {
    /// The ladder of the crate is running: the scanner has said nothing yet.
    Starting,
    /// The module answered and reads codes: its model, as the crate names it.
    Reading { model: &'static str },
    /// Nothing answered where the scanner would be: the rig is not there.
    Absent,
    /// The module answered and did not start reading, or its UART failed: what went wrong.
    DidNotAnswer(&'static str),
}

/// What the scanner said of itself and what it read since the boot: a copy, for the board
/// to keep and to speak in its lines ([`crate::Board`]) while [`Scanner`] goes on counting.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ScannerTold {
    pub said: ScannerSaid,
    /// The frames the scanner read since the boot.
    pub read: u32,
    /// Of them, the ones handed to the session: a scan was open.
    pub handed: u32,
    /// Of them, the ones read where no scan was open.
    pub no_scan: u32,
    /// Of them, the ones that are not the text of a code.
    pub unreadable: u32,
    /// The codes longer than the reader holds, which it let go of.
    pub too_long: u32,
    /// The errors of the UART of the scanner: the driver reads on.
    pub uart_errors: u32,
}

impl ScannerTold {
    /// Whether the scanner reads codes: what `!identity` says of it, as it says `sd` of
    /// the card. A tool that has a journey read codes by the reader asks here.
    #[must_use]
    pub fn is_reading(&self) -> bool {
        matches!(self.said, ScannerSaid::Reading { .. })
    }

    /// The field `scanner` of a `!status` line.
    #[must_use]
    pub fn status_json(&self) -> J {
        let (model, error) = match self.said {
            ScannerSaid::Reading { model } => (json!(model), J::Null),
            ScannerSaid::DidNotAnswer(why) => (J::Null, json!(why)),
            ScannerSaid::Starting | ScannerSaid::Absent => (J::Null, J::Null),
        };
        json!({
            "reading": self.is_reading(),
            "model": model,
            "error": error,
            "frames": {
                "read": self.read,
                "handed": self.handed,
                "no_scan": self.no_scan,
                "unreadable": self.unreadable,
                "too_long": self.too_long,
                "uart_errors": self.uart_errors,
            },
        })
    }

    /// What the console says of the scanner, in the words of the lines of the boot.
    #[must_use]
    pub fn said_line(&self) -> LineBuf<128> {
        let mut line = LineBuf::<128>::new();
        match self.said {
            ScannerSaid::Starting => {
                let _ = write!(line, "scanner: waiting for the module to answer");
            }
            ScannerSaid::Reading { model } => {
                let _ = write!(line, "scanner: {model}, reading");
            }
            ScannerSaid::Absent => {
                let _ = write!(
                    line,
                    "scanner: absent (nothing answered where the scanner would be)"
                );
            }
            ScannerSaid::DidNotAnswer(why) => {
                let _ = write!(line, "scanner: not reading ({why})");
            }
        }
        line
    }
}

/// The scanner as the device sees it: what it said, and what became of every frame it read.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Scanner {
    /// what was said and read, as the lines of the board speak it
    told: ScannerTold,
}

impl Default for Scanner {
    fn default() -> Self {
        Self::new()
    }
}

impl Scanner {
    /// A scanner that has said nothing yet.
    pub fn new() -> Self {
        Scanner {
            told: ScannerTold {
                said: ScannerSaid::Starting,
                read: 0,
                handed: 0,
                no_scan: 0,
                unreadable: 0,
                too_long: 0,
                uart_errors: 0,
            },
        }
    }

    /// What was said and read so far, to keep for the lines of the board.
    #[must_use]
    pub fn told(&self) -> ScannerTold {
        self.told
    }

    /// The ladder of the crate is over: what the scanner is.
    pub fn said(&mut self, said: ScannerSaid) {
        self.told.said = said;
    }

    /// One frame the scanner read, without the end of line the module sends with it.
    /// Where a scan is open the frame is handed to the session ([`Session::scan`]) after
    /// the line of the console that says it; `true` then. Where no scan is open the frame
    /// changes nothing and nothing is said; `false`.
    pub fn read(&mut self, session: &mut Session, frame: &[u8], out: &mut Vec<String>) -> bool {
        self.told.read = self.told.read.wrapping_add(1);
        // what is left of the end of line is let go of (`EOL`, src/hosts/qr.py:161-164)
        let text = core::str::from_utf8(frame)
            .ok()
            .map(str::trim)
            .filter(|text| !text.is_empty());
        let Some(text) = text else {
            self.told.unreadable = self.told.unreadable.wrapping_add(1);
            return false;
        };
        if session.model().scan_progress().is_none() {
            self.told.no_scan = self.told.no_scan.wrapping_add(1);
            return false;
        }
        self.told.handed = self.told.handed.wrapping_add(1);
        out.push(
            json!({
                "event": "scanner",
                "frame": self.told.read,
                "bytes": text.len(),
            })
            .to_string(),
        );
        session.scan(text, out);
        true
    }

    /// A code longer than the reader holds was let go of: the scan stays as it was.
    pub fn too_long(&mut self, out: &mut Vec<String>) {
        self.told.too_long = self.told.too_long.wrapping_add(1);
        out.push(json!({ "event": "scanner", "lost": "too long" }).to_string());
    }

    /// An error of the UART of the scanner: the driver reads on.
    pub fn uart_error(&mut self) {
        self.told.uart_errors = self.told.uart_errors.wrapping_add(1);
    }
}
