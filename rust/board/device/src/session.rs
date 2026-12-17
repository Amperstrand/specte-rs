//! The device as the harness sees it: one model behind a line protocol and behind a panel.
//!
//! The lines are the ones the harness speaks to a device, on the carrier of the legacy board's
//! trace console (`hil/trace_board.py`):
//!
//! - In: one command per line. A line that starts with `{` is a command object; any other line
//!   is a bare JSON value, which the legacy protocol sets on the screen (`set`). NUL bytes and
//!   blanks around a line are dropped, as the legacy console does after a flash. `quit` ends
//!   the session: the device starts over. A line that starts with `!` is one of the spike's
//!   control lines: `!status`, `!identity`, `!reset`, `!wipe` and `!fb`.
//!   A request of the host, as its USB carrier brings it, is
//!   `{"cmd":"host","request":"<command and arguments>","confirm":"<label>"}` (see
//!   `Session::host`, which the line reaches through `command`).
//!   A frame the scanner read, as the camera host of the legacy brings it, is
//!   `{"cmd":"qr","frame":"<the text of the code>"}`, or the same line under the name the
//!   spec gives the step, `{"cmd":"scan",..}` (see [`Session::scan`]): what the device does
//!   with a code it is shown, with the answer shown as a code again. Its acknowledgement
//!   says what became of the frame (`"part"`, `"of"`, `"complete"`, `"refused"`).
//!   `{"cmd":"tick","ms":N}` steps the clock of a board whose clock a line steps and sends
//!   the screen again (see [`Session::tick`]).
//!   `{"cmd":"card","apdu":"<hex>"}` gives one command APDU to a card the board lets a host
//!   speak to, `{"cmd":"card","reset":true}` takes the card from cold and
//!   `{"cmd":"card","present":true}` asks whether one is seated; the answer is the event
//!   `card`, before the acknowledgement (see [`Session::card`]).
//! - Out: `{"event":"screen",..,"seq":N}` for every screen shown, then
//!   `{"event":"ack","cmd":..,"ok":..,"error":..,"seq":N}`. A command the model refuses answers
//!   with the acknowledgement alone, and the sequence stays where it was; so does a frame that
//!   changes nothing. The answer of a request of the host is
//!   `{"event":"host","seq":N,"result":..}`, before the acknowledgement.
//! - `!fb` is the legacy console's framebuffer dump: what the panel shows, run-length coded
//!   in base64 parts between a header and an acknowledgement (`crate::frame`), decoded by the
//!   harness with the same code for both firmwares.
//! - `!wipe` is the legacy board's factory reset. This device stores nothing, so there is
//!   nothing to erase: it answers `wiping` as the legacy board does and starts over, which
//!   leaves it as fresh as a wipe would. Before the reset the session is let go of
//!   ([`Session::start_over`]), so that the key of the session wipes itself: the memory
//!   keeps its bytes over a reset of the chip.
//!
//! The panel draws a screen when the device's loop takes it ([`Session::take_screen`]): once
//! each time one was shown, and again each time the clock has moved an animated code on
//! `alert.tx_signed` to its next frame, every 500 ms as the legacy draws it
//! (src/gui/components/qrcode.py:145-153). The device asks [`Session::refresh`] on its turns;
//! no line says a frame, and `!fb` gives the panel as it is.
//!
//! A tap on the panel is the command of the widget it lands on, and is answered with the same
//! lines, so a console log reads the same whether the harness or a finger acted. A slide on
//! the page that is up is made for a tool by `{"cmd":"slide","rows":N}` ([`Session::slide`]):
//! a finger that is not on the panel, through the same pointer and slide.

mod line;
mod panel;
mod protocol;
mod touch;

use alloc::string::String;
use alloc::vec::Vec;

use specte_model::{snapshot_widgets, Action, Model, ScreenWidgets, Snapshot};

use line::ack;
use panel::animated_part;

pub use crate::board::{Board, CardAsk};

/// How many screens of the way the model keeps (see `Session::forget`).
const WAY_KEPT: usize = 64;

/// What a line from the harness means for the session.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Flow {
    /// The session goes on.
    Open,
    /// The harness ended it (`quit`): the lines go out, then the device starts over.
    Quit,
    /// The spike's `!reset`: the lines go out, then the device starts over.
    Reset,
}

pub struct Session {
    model: Model,
    /// The screen last shown: what the panel draws and what a tap hits.
    screen: ScreenWidgets,
    seq: u64,
    /// A screen was shown that the panel has not been told of yet.
    fresh: bool,
    /// The frame of an animated code last rendered into `screen`: `(part, total)` only on
    /// `alert.tx_signed` when the code has more than one part (`total > 1`).
    shown_frame: Option<(usize, usize)>,
    /// A request of the host begun without a confirm label, waiting for the user.
    host_open: bool,
}

impl Session {
    pub fn new(model: Model) -> Session {
        let shown_frame = animated_part(&model);
        let screen = snapshot_widgets(&model.spec, &model, &model.snapshot());
        Session {
            model,
            screen,
            seq: 0,
            fresh: true,
            shown_frame,
            host_open: false,
        }
    }

    pub fn model(&self) -> &Model {
        &self.model
    }

    pub fn seq(&self) -> u64 {
        self.seq
    }

    /// The device starts over, as it does on `quit`, `!reset` and `!wipe` ([`Flow::Quit`],
    /// [`Flow::Reset`]): the session is let go of before the chip resets. The memory of a
    /// board keeps its bytes over a reset of the chip, and a session left alive leaves the
    /// key it had in it, where a dump of the memory reads it. Letting the session go is
    /// what wipes the key: the wallet drops it where it is (`tests/no_byte_left.rs`).
    pub fn start_over(self) {
        drop(self)
    }

    /// The screen the device shows when its console comes up, as the first event: sequence 1.
    pub fn opening(&mut self) -> String {
        self.seq += 1;
        self.screen_event(&self.model.snapshot())
    }

    fn act(&mut self, action: &Action) -> Result<Snapshot, String> {
        let result = self.model.act(action);
        self.forget();
        result
    }

    /// The model notes every screen it emits and forgets none, which a simulator on a host
    /// can afford; a device that stays on for days cannot.
    fn forget(&mut self) {
        if self.model.trace.len() > WAY_KEPT {
            let forget = self.model.trace.len() - WAY_KEPT;
            self.model.trace.drain(..forget);
        }
    }

    /// A command the model took: the screen it shows, the answer of the request of the host
    /// if this finished it, then the acknowledgement.
    fn answered(&mut self, kind: &str, result: Result<Snapshot, String>, out: &mut Vec<String>) {
        match result {
            Ok(snap) => {
                self.came_to(&snap, out);
                out.push(ack(kind, self.seq, true, None));
            }
            Err(e) => out.push(ack(kind, self.seq, false, Some(&e))),
        }
    }

    /// The model came to a screen: the screen is shown, and the answer of the request of
    /// the host is sent if this finished it. The acknowledgement is the caller's to say.
    fn came_to(&mut self, snap: &Snapshot, out: &mut Vec<String>) {
        let under = if self.signing_alert_open() {
            Some(self.model.close_host_popup())
        } else {
            None
        };
        self.forget();
        self.shown(under.as_ref().unwrap_or(snap), out);
        self.finish_host(out);
    }
}

/// The device starts over, as the firmware does on `quit`, `!reset` and `!wipe` ([`Flow::Quit`],
/// [`Flow::Reset`]): the session is let go of ([`Session::start_over`]), and then `reset` is
/// called. The order is the property: the memory of a board keeps its bytes over a reset of
/// the chip, and a session alive when the chip resets leaves the key it had in it, where a
/// dump of the memory reads it. The firmware resets through this, so that the order is one
/// the tests of the host read (`tests/no_byte_left.rs`).
pub fn reset<R>(session: Session, reset: impl FnOnce() -> R) -> R {
    session.start_over();
    reset()
}

#[cfg(test)]
mod tests;
