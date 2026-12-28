//! The panel of the session: the screen last shown and the one the loop of the device takes to draw it, the frames of an
//! animated code, the bar of a hold on a button, and the event the console hears of a screen.

use alloc::string::{String, ToString};
use alloc::vec::Vec;

use serde_json::json;

use specte_model::{snapshot_widgets, HoldVm, Model, ScreenWidgets, Snapshot};

use super::Session;

impl Session {
    /// The screen last shown.
    pub fn screen(&self) -> &ScreenWidgets {
        &self.screen
    }

    /// The screen to draw, once each time one was shown; `None` while the panel is up to date.
    pub fn take_screen(&mut self) -> Option<&ScreenWidgets> {
        if self.fresh {
            self.fresh = false;
            Some(&self.screen)
        } else {
            None
        }
    }

    /// The bar of a hold on the Confirm button moved on since the panel was last given it:
    /// the button, by its rank among the buttons of [`Session::screen`]. The bar alone is to
    /// be drawn again ([`specte_render::bar`]): nothing else on the screen moved, and a whole
    /// screen takes the device from the panel for about 200 ms on the board, long enough to
    /// miss the finger coming up. A device that draws whole screens only takes it as a screen
    /// to draw again: [`Session::screen`] holds the bar as it stands.
    pub fn take_bar(&mut self) -> Option<usize> {
        self.bar.take()
    }

    /// Rebuilds the screen for the panel when an animated code on it has moved to another
    /// frame by the model's clock, and does nothing otherwise.
    ///
    /// Returns `false` on any screen that is not animated and while the current frame is
    /// already what the panel holds, without rebuilding widgets or drawing. When the frame
    /// has changed, rebuilds the screen and marks the panel fresh (so `take_screen` returns
    /// it) without sending a console event or advancing `seq`.
    pub fn refresh(&mut self) -> bool {
        let Some(now) = animated_part(&self.model) else {
            return false;
        };
        if self.shown_frame == Some(now) {
            return false;
        }
        let snap = self.model.snapshot();
        self.render_screen(&snap);
        true
    }

    /// Whether the screen on the panel is an animated code, which moves with the clock:
    /// true from the moment the panel is given such a screen until it is given another. A
    /// device that waits for its next turn wakes to ask [`Session::refresh`] while it is.
    pub fn animating(&self) -> bool {
        self.shown_frame.is_some()
    }

    /// Milliseconds until the next frame of an animated code on the panel is due, or `None`
    /// while the panel is not showing an animated code. Returns `Some(0)` when the clock has
    /// already moved past the frame last drawn, so a device that waits wakes at once.
    pub fn next_frame_in_ms(&self) -> Option<u64> {
        let shown = self.shown_frame?;
        self.model.signed_psbt_next_frame_after(shown)
    }

    /// True on the last alert of a sign request come over USB: the answer is the PSBT itself,
    /// so the alert is not shown, the screen under it comes back.
    pub(super) fn signing_alert_open(&self) -> bool {
        self.host_open
            && self.model.in_host_request()
            && self.model.host_cmd() == "sign"
            && self.model.state == "alert.tx_signed"
    }

    /// A screen was shown: the console hears of it, and it is drawn from now on. It is another
    /// screen for a finger that is down ([`Session::touch`]): what it went down on is not
    /// what is up, and a press counts on it only once a reading found the panel empty
    /// ([`Session::finger_unread`]) and, under a request, once the screen had time to be seen
    /// ([`Session::read_at`], counted from the first reading after it came up).
    pub(super) fn shown(&mut self, snap: &Snapshot, out: &mut Vec<String>) {
        self.screen_no += 1;
        self.finger_unread = true;
        self.read_at = None;
        self.told(snap, out);
        self.render_screen(snap);
    }

    /// The screen that is up is sent again, as it is: the console hears of it and the panel
    /// draws it, and for a finger it is the same screen.
    pub(super) fn said_again(&mut self, snap: &Snapshot, out: &mut Vec<String>) {
        self.told(snap, out);
        self.render_screen(snap);
    }

    pub(super) fn render_screen(&mut self, snap: &Snapshot) {
        self.shown_frame = animated_part(&self.model);
        self.screen = snapshot_widgets(&self.model.spec, &self.model, snap);
        // the words of a short tap are gone with the screen; a finger that still holds its
        // Confirm button goes on holding it only where the screen under it is the same one
        self.words = None;
        let hold = self.hold;
        self.screen.hold = hold.filter(|h| h.screen == self.screen_no).map(|h| HoldVm {
            button: h.button,
            done: super::hold_done(self.model.now_ns().saturating_sub(h.began)),
            words: None,
        });
        self.fresh = true;
    }

    /// A screen on the way to another: the console hears of it, the panel does not draw it.
    pub(super) fn told(&mut self, snap: &Snapshot, out: &mut Vec<String>) {
        self.seq += 1;
        out.push(self.screen_event(snap));
    }

    pub(super) fn masked(&self) -> bool {
        self.screen.areas.iter().any(|a| a.masked)
    }

    /// What the device says of the buttons of a screen: the buttons of the state, then the
    /// keys of its keypad as the legacy's trace lists them, each marked a key. The legacy's
    /// trace lists the keys of a keyboard among the buttons the same way ("keyboard (btnm)
    /// keys behave like buttons for the user", hil/trace_board.py:465-473): the word `Back`
    /// of the derivation pad is a control a user has, as a button is. A key with no name is
    /// not said. The keys are the snapshot's own ([`Snapshot::keys`]), never those of the
    /// screen the panel holds: a screen on the way to another is told and not drawn
    /// ([`Session::told`]). The order of a shuffled pad is not said: the legacy keeps it
    /// secret by design (hil/trace_board.py:496-498).
    fn said_buttons(snap: &Snapshot) -> Vec<serde_json::Value> {
        let mut out: Vec<serde_json::Value> = snap
            .buttons
            .iter()
            .map(|b| json!({"text": b.text, "value": b.value}))
            .collect();
        out.extend(
            snap.keys
                .iter()
                .filter(|k| !k.is_empty())
                .map(|k| json!({"text": k, "value": null, "key": true})),
        );
        out
    }

    pub(super) fn screen_event(&self, snap: &Snapshot) -> String {
        json!({
            "event": "screen",
            "seq": self.seq,
            "screen": snap.legacy_class,
            "template": snap.template,
            "title": snap.title,
            "note": snap.note,
            "message": snap.message,
            "labels": snap.labels,
            "buttons": Self::said_buttons(snap),
            "popup": snap.popup,
        })
        .to_string()
    }
}

pub(super) fn animated_part(model: &Model) -> Option<(usize, usize)> {
    model
        .signed_psbt_frame_index()
        .filter(|&(_, total)| total > 1)
}
