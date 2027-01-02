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
//! - `!wipe` is the legacy board's factory reset. Before the device starts over, the keystore
//!   at rest is asked to take everything off its medium and to erase it
//!   ([`Model::wipe_keystore`], #338): behind the internal flash of the loopback
//!   (`--flash=<image>`) the image is left as a chip never written, and the start after it is
//!   that of a new chip. A device that keeps no keystore, as the firmware of the board does
//!   today, has nothing to erase.
//!   Either way it answers `wiping` as the legacy board does and starts over. Before the reset
//!   the session is let go of ([`Session::start_over`]), so that the key of the session wipes
//!   itself: the memory keeps its bytes over a reset of the chip. Where the erase failed, the
//!   acknowledgement says `ok` false and why, nothing else is asked of the medium, and the
//!   device starts over all the same. The start after finds the keystore as it was, behind
//!   its PIN, where nothing was erased; where the erase had begun, it finds no volume, makes
//!   one anew, and starts as new, without a PIN. A medium that has no erase keeps the bytes
//!   of the files it took off, and the acknowledgement does not say so.
//!
//! The panel draws a screen when the device's loop takes it ([`Session::take_screen`]): once
//! each time one was shown, and again each time the clock has moved an animated code on
//! `alert.tx_signed` to its next frame, every 500 ms as the legacy draws it
//! (src/gui/components/qrcode.py:145-153). The device asks [`Session::refresh`] on its turns;
//! no line says a frame, and `!fb` gives the panel as it is.
//!
//! A tap on the panel is the command of the widget it lands on, and is answered with the same
//! lines, so a console log reads the same whether the harness or a finger acted. A tap is made
//! on one screen: the finger taps the screen it went down on, and a screen that comes up under
//! a resting finger (a request of the host under a finger on the menu, `#515`) is not confirmed
//! by the finger's lifting ([`Session::touch`]). A press counts on a screen only once a reading
//! found the panel empty of fingers since the screen came up: a finger that is down at the first
//! reading after a screen came up may have gone down before the panel showed it, which the
//! device cannot tell. A slide on the page that is up is made for a
//! tool by `{"cmd":"slide","rows":N}` ([`Session::slide`]): a finger that is not on the panel,
//! through the same pointer and slide.
//!
//! The Confirm button of the screens that sign (`tx.confirm`, `prompt.signmessage`) is pressed
//! by holding it: a tap on it confirms nothing (#535, [`Session::touch`]). The panel alone says
//! what a finger does there: ten blocks light up across the top of the screen while the
//! button is held (on the button itself the finger would hide them, #540), and after a short tap the
//! button reads "hold to confirm". The console hears what a tap on the button would have
//! said when the hold counts, nothing of the bar or the words; its `click` stays a tap, as the
//! legacy's is.

mod line;
mod panel;
mod protocol;
mod step;
mod touch;

mod app;

use alloc::string::String;
use alloc::vec::Vec;

use specte_model::input::Key;
use specte_model::{Model, ScreenWidgets};

use app::App;
use panel::animated_part;

pub use app::{display_of, Frontend, KRUX_NOT_BUILT, SEEDSIGNER_NOT_BUILT};
pub use crate::board::{Board, CardAsk};

/// How many screens of the way the model keeps (see `Session::forget`).
const WAY_KEPT: usize = 64;

/// How long the screen of a request must be up before a press on it counts
/// ([`Session::touch`], #535): about the time a person needs to stop a movement already
/// begun, with a margin. The host chooses when its request comes, so it can change the screen
/// in the moment before a tap the person began on the screen before lands; a press inside
/// this time is no press on the screen, wherever it lands. Outside a request a press counts
/// at once: there the person chose when the screen changed.
const SETTLE_NS: u64 = 400_000_000;

/// How long the finger must stay on the Confirm button of a screen that signs for the press
/// to count ([`Session::touch`], #535): about a second, long enough that the press cannot be
/// the end of a movement the person began on the screen before (a host that changes the
/// screen in the moment before a tap lands), and short enough to hold without thinking of it.
const HOLD_NS: u64 = 1_000_000_000;

/// How many times at most the bar of a hold is given to the panel while the finger is down:
/// a step of [`HOLD_NS`] over this, so a device that polls the panel every 20 ms draws the
/// bar once a poll at most.
const HOLD_STEPS: u64 = 50;

/// How far the bar of a hold is further after a step, of [`specte_model::HELD`].
const HOLD_STEP: u32 = specte_model::HELD / HOLD_STEPS as u32;

/// What the Confirm button reads after a short tap: the panel says why nothing happened.
const HOLD_WORDS: &str = "hold to confirm";

/// How far a hold is, of [`specte_model::HELD`], once `elapsed` nanoseconds of [`HOLD_NS`]
/// passed: whole steps ([`HOLD_STEPS`]), so that the bar is not given again for a change too
/// small to see.
fn hold_done(elapsed: u64) -> u32 {
    (elapsed / (HOLD_NS / HOLD_STEPS)).min(HOLD_STEPS - 1) as u32 * HOLD_STEP
}

/// A finger holding the Confirm button of a screen that signs ([`Session::touch`]).
#[derive(Clone, Copy)]
struct Hold {
    /// the screen the finger went down on ([`Session::screen_no`])
    screen: u64,
    /// the button, by its rank among the buttons of the screen
    button: usize,
    /// the clock when the device read the finger down
    began: u64,
}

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
    /// the frontend behind the session: the Specter model, or the SeedSigner frontend
    app: App,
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
    /// The screen that is up, counted: one more for every screen the panel is shown, and for
    /// every page that moves ([`Session::scroll`]). A frame of an animated code is the same
    /// screen. A finger taps only on the screen it went down on ([`Session::touch`]).
    screen_no: u64,
    /// The number of the screen the finger went down on, while it is down.
    down_on: Option<u64>,
    /// A screen came up and no reading of the panel since found no finger. A finger that is
    /// down meanwhile may have gone down before the panel showed it: the device cannot tell, as
    /// it does not read the finger while it draws. Its lift is no tap ([`Session::touch`]).
    finger_unread: bool,
    /// The clock at the first reading of the panel after a screen came up, and `None` until
    /// then: on the board the moment right after the panel drew the screen, the first the
    /// person can see it. A press under a request counts only once [`SETTLE_NS`] passed since
    /// ([`Session::touch`]).
    read_at: Option<u64>,
    /// A finger is holding the Confirm button of a screen that signs ([`Session::touch`]):
    /// the screen it went down on, the button, and the clock when the device read the finger
    /// down. `None` once the hold is over, whether or not it confirmed.
    hold: Option<Hold>,
    /// The Confirm button has read "hold to confirm" since a short tap: the button, by its
    /// rank. Until the screen is shown again ([`Session::render_screen`]).
    words: Option<usize>,
    /// The bar of a hold moved on since the panel was last given it: the button, by its rank
    /// ([`Session::take_bar`]).
    bar: Option<usize>,
}

impl Session {
    /// A session of the Specter-DIY frontend on its model.
    pub fn new(model: Model) -> Session {
        Session::on(App::Specter(model))
    }

    /// A session of the SeedSigner frontend ([`specte_seedsigner::Ui`]): the device boots
    /// into its Home screen. Built with the feature `seedsigner` of this crate.
    #[cfg(feature = "seedsigner")]
    pub fn with_seedsigner(ui: specte_seedsigner::Ui) -> Session {
        Session::on(App::SeedSigner(core::cell::RefCell::new(ui)))
    }

    /// A session of the Krux frontend ([`specte_krux::Ui`]): the device boots into its
    /// disclaimer, as the upstream does with no acknowledgment stored. Built with the feature
    /// `krux` of this crate.
    #[cfg(feature = "krux")]
    pub fn with_krux(ui: specte_krux::Ui) -> Session {
        Session::on(App::Krux(core::cell::RefCell::new(ui)))
    }

    /// The calls the Krux frontend's display makes on the screen that is up
    /// (`specte_krux::layout::draws`), for the comparison with the upstream;
    /// `None` where another frontend is up.
    #[cfg(feature = "krux")]
    pub fn krux_draws(&self) -> Option<Vec<specte_krux::layout::Draw>> {
        match &self.app {
            App::Krux(ui) => Some(ui.borrow().draws()),
            _ => None,
        }
    }

    /// The widgets of the screen the Krux frontend draws (`Ui::widgets`), for the stories
    /// that tap a row; `None` where another frontend is up.
    #[cfg(feature = "krux")]
    pub fn krux_widgets(&self) -> Option<specte_model::ScreenWidgets> {
        match &self.app {
            App::Krux(ui) => Some(ui.borrow().widgets()),
            _ => None,
        }
    }

    /// The name of the screen the Krux frontend is on (`View::state`), for the recordings
    /// the inventory reads; `None` where another frontend is up.
    #[cfg(feature = "krux")]
    pub fn krux_state(&self) -> Option<&'static str> {
        match &self.app {
            App::Krux(ui) => Some(ui.borrow().view().state()),
            _ => None,
        }
    }

    fn on(app: App) -> Session {
        let shown_frame = animated_part(&app);
        let screen = app.widgets(&app.snapshot());
        Session {
            app,
            screen,
            seq: 0,
            fresh: true,
            shown_frame,
            host_open: false,
            screen_no: 0,
            down_on: None,
            finger_unread: false,
            read_at: None,
            hold: None,
            words: None,
            bar: None,
        }
    }

    /// The model of the Specter-DIY frontend. The SeedSigner frontend has none: a host
    /// that serves both asks [`Session::frontend`] first.
    pub fn model(&self) -> &Model {
        self.app.model()
    }

    /// The model of the Specter-DIY frontend, to change (a clock a test steps).
    pub fn model_mut(&mut self) -> &mut Model {
        self.app.model_mut()
    }

    /// Which frontend the session runs.
    pub fn frontend(&self) -> Frontend {
        self.app.frontend()
    }

    /// Whether a scan is open on the frontend: the camera hands its frames to the device
    /// only then ([`crate::Scanner::read`]), whichever frontend is up.
    pub fn scan_open(&self) -> bool {
        self.app.scan_progress().is_some()
    }

    /// A press of a button of the device (the joystick and the buttons beside it), as the
    /// firmware reads them and as the console's `{"cmd":"button","value":"UP"}` gives them.
    /// The screen it led to is shown and said; `false`, and nothing said, where the frontend
    /// takes no buttons (the Specter frontend) or could not take the press.
    pub fn button(&mut self, key: Key, out: &mut Vec<String>) -> bool {
        if self.app.press(key) {
            let snap = self.app.snapshot();
            self.came_to(&snap, out);
            true
        } else {
            false
        }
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
        self.screen_event(&self.app.snapshot())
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
