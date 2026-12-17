//! The port of the session to the board: what the board knows and the session asks it (`Board`), and
//! what a host asks of a card the board lets it speak to (`CardAsk`).

use alloc::string::String;
use alloc::vec::Vec;

use serde_json::Value as J;

use crate::frame::Frame;

/// What the board knows and the session does not. Asked for the spike's control lines.
pub trait Board {
    /// The board's own fields of a `!status` line: memory still free, time since boot, what is
    /// plugged in.
    fn status(&mut self) -> J;
    /// The board's own fields of an `!identity` line: the build that runs and the chip it runs on.
    fn identity(&mut self) -> J;
    /// The framebuffer as the display controller scans it out, for `!fb`; `Err` says why the
    /// panel cannot be read.
    fn framebuffer(&mut self) -> Result<Frame<'_>, String> {
        Err("this board has no framebuffer to read".into())
    }
    /// The time since boot, in milliseconds; 0 on a board without a clock.
    fn now_ms(&mut self) -> u64 {
        0
    }
    /// Steps the clock the model asks for ([`Board::now_ms`] is not it: that one runs on)
    /// by `ms`, for a test that captures an animated code frame by frame. `false` where
    /// the clock of the board runs on and no line steps it.
    fn step_clock(&mut self, _ms: u64) -> bool {
        false
    }
    /// A card the board lets a host speak to, as a reader speaks to it: `Err` says why the
    /// board cannot, and a board without such a card does.
    fn card(&mut self, _ask: CardAsk) -> Result<Vec<u8>, String> {
        Err("this board has no card a host can speak to".into())
    }
}

/// What a host asks of a card the board lets it speak to ([`Board::card`]).
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum CardAsk {
    /// One command APDU; the answer is the response of the card, its data and its status
    /// word.
    Transmit(Vec<u8>),
    /// The card from cold; the answer is its ATR.
    Reset,
    /// Whether a card is seated; the answer is one byte, `1` or `0`.
    Present,
}

impl Board for () {
    fn status(&mut self) -> J {
        J::Null
    }

    fn identity(&mut self) -> J {
        J::Null
    }
}
