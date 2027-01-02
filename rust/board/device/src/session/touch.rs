//! A finger on the panel of the session: the page that is up follows a slide of the finger, a reading of the touch controller
//! becomes a tap on the widget it lands on, and a button pressed does what its command does. A tap is made on the screen the
//! finger went down on: a screen that comes up under a resting finger is not confirmed by the finger's lifting (`#515`).
//! The Confirm button of the screens that sign is pressed by holding it (`#535`).

use alloc::string::{String, ToString};
use alloc::vec::Vec;

use serde_json::json;

use crate::pointer::{drag, Phase, Pointer, PointerEvent, Sample, Slide, MOVE_PX};
use specte_model::{Action, HoldVm};

use crate::tap::{button_at, hit, Tap};

use super::line::{ack, is_digit};
use super::Session;
use super::{hold_done, Hold, HOLD_NS, HOLD_WORDS};

/// The screens whose Confirm button a finger holds to press (#535), and the button: the
/// screens that sign, a transaction and a message. On every other screen Confirm is a tap.
const HELD_ON: [(&str, &str); 2] = [("tx.confirm", "Confirm"), ("prompt.signmessage", "Confirm")];

impl Session {
    /// Scrolls the page of the screen shown by `rows`, as a slide on the panel will: what
    /// stands below the screen comes up (`rows` above zero), what stands above it comes
    /// down. The page that is up moves, and never past its last row. `false` where the
    /// screen has no page or the page is at that end already; otherwise the panel is given
    /// the screen again, and it is another screen for a finger that is down: what is under
    /// the finger is not what it went down on.
    pub fn scroll(&mut self, rows: i64) -> bool {
        if !self.app.scroll(rows) {
            return false;
        }
        let snap = self.app.snapshot();
        self.screen_no += 1;
        self.render_screen(&snap);
        true
    }

    /// One reading of the touch controller, as the loop of the firmware hands it over. The
    /// pointer makes an event of it when the finger did something it tells (a finger that
    /// trembles tells nothing); a slide of the finger scrolls the page that is up, a row of
    /// the page for a row of its way ([`Slide`]); a tap is the command of the widget it lands
    /// on, and its lines go to `out`. A finger that slid does not tap.
    ///
    /// A tap is made on the screen the finger went down on, as it is on the signer
    /// (`trusted-display::Pointer`): the screen is remembered at `Down`, and an `Up` taps
    /// only while the same screen is up. A screen that comes up under a resting finger (a
    /// request of the host under a finger on the menu, `#515`) is confirmed by nothing the
    /// finger does from then on: its lifting is no tap, and a press is one when it begins on
    /// the screen that is up. A frame of an animated code is the same screen.
    ///
    /// A press counts on a screen only once a reading found the panel empty of fingers since
    /// the screen came up: the device does not read the finger while it answers on the console
    /// and draws the panel, so a finger that is down at the first reading after a screen came
    /// up may have gone down before the panel showed it, and the device cannot tell the two
    /// apart. That press is no press on this screen: its lift is no tap. A page that moves
    /// needs nothing of this: it moves under a finger that is down, whose lift is the reading
    /// that finds the panel empty, or under the finger of the `slide` command, which leaves.
    /// The reading clears this before the pointer makes an event of it, as a reading that
    /// finds no finger makes no event when the pointer is up.
    ///
    /// Under a request of the host, a press counts only once the screen has been up for
    /// [`SETTLE_NS`], counted from the first reading of the panel after it came up: on the
    /// board that reading comes right after the draw, the first moment the person can see the
    /// screen. A tap the person began on the screen before can land one poll after it; a
    /// press inside the settle is no press on the screen, and its lift is no tap (#535). A
    /// press is judged when it goes down: one that goes down inside the settle taps nothing
    /// when it is lifted long after. Outside a request nothing waits. What this does not
    /// cover: nothing measures how long the person looked; that is owed in #535.
    ///
    /// The Confirm button of the screens that sign ([`HELD_ON`]) is pressed by holding it
    /// (#535). A press that counts on the screen begins a hold when it lands on the button;
    /// from then on every reading must find the finger on the button of the screen it went
    /// down on, and the press is made on the first reading, after [`HOLD_NS`], that does, once
    /// the reading had its effect on the page: a lift before it confirms nothing, and so does
    /// a finger that leaves the button or a page that moves under it, on that reading too.
    /// Then the button reads "hold to confirm" until the screen is shown again. A press that
    /// is no press on the screen begins no hold, and says nothing. The lift of a hold is no
    /// tap, whatever the hold came to.
    ///
    /// The panel alone shows the hold: blocks at the top of the screen follow the clock
    /// ([`Session::take_bar`]), and the words are the button's. The console hears what a tap
    /// on the button would have said, when the press is made: its `click` stays a tap, as the
    /// legacy's is. The event is returned for the console to say it, with `tap` as the device
    /// took it; a hold that comes to its count says its lines with no event, as a finger that
    /// rests tells the pointer nothing.
    pub fn touch(
        &mut self,
        pointer: &mut Pointer,
        slide: &mut Slide,
        reading: Option<Sample>,
        out: &mut Vec<String>,
    ) -> Option<PointerEvent> {
        if self.read_at.is_none() {
            // the first reading of the panel since a screen came up: on the board, right
            // after it was drawn
            self.read_at = Some(self.app.now_ns());
        }
        if self.finger_unread && reading.is_none() {
            self.finger_unread = false;
        }
        if self.hold.is_some() {
            self.follow_hold(reading);
        }
        let Some(mut event) = pointer.sample(reading) else {
            // a finger that rests tells the pointer nothing; whether its hold counts is
            // judged on the reading all the same
            self.complete_hold(reading, out);
            return None;
        };
        match event.phase {
            // a press that begins before the device found the panel empty, or before the
            // screen of a request had time to be seen, belongs to no screen
            Phase::Down => {
                let ready = !self.finger_unread && self.settled();
                self.down_on = ready.then_some(self.screen_no);
                if ready && self.begin_hold(i64::from(event.x), i64::from(event.y)) {
                    self.down_on = None;
                }
            }
            Phase::Up => {
                // a lift whose press the device did not read, or one on another screen than
                // the press, is no tap
                if self.down_on.take() != Some(self.screen_no) {
                    event.tap = false;
                }
                // a finger that held Confirm came up before the count: nothing is confirmed,
                // and the button says why
                if let Some(h) = self.hold.take() {
                    event.tap = false;
                    if h.screen == self.screen_no {
                        self.says_hold(h.button);
                    }
                }
            }
            Phase::Move => {}
        }
        // read before the model acts: nothing may be borrowed from the screen while it does
        let page = self
            .screen
            .pages
            .first()
            .map(|p| (p.first, p.shown, p.rows.len(), p.line_h));
        slide.follow(event, page, |rows| self.scroll(rows));
        // the press of a hold comes after what the reading did to the page: a slide of the
        // finger that moved the page on this reading ended the hold, as it does on any
        // reading before the count
        self.complete_hold(reading, out);
        if event.tap {
            self.tap(i64::from(event.x), i64::from(event.y), out);
        }
        Some(event)
    }

    /// The button at (`x`, `y`) where it is the one a finger holds to press on the screen that
    /// is up: the Confirm button of a screen that signs ([`HELD_ON`]), by its rank.
    fn held_button(&self, x: i64, y: i64) -> Option<usize> {
        let text = HELD_ON
            .iter()
            .find(|(state, _)| *state == self.app.state())?
            .1;
        let at = button_at(&self.screen, x, y)?;
        (self.screen.buttons.get(at)?.text == text).then_some(at)
    }

    /// A press that counts on the screen begins at (`x`, `y`): on the Confirm button of a
    /// screen that signs, the hold begins there. Answers whether it did.
    fn begin_hold(&mut self, x: i64, y: i64) -> bool {
        let Some(button) = self.held_button(x, y) else {
            return false;
        };
        self.hold = Some(Hold {
            screen: self.screen_no,
            button,
            began: self.app.now_ns(),
        });
        // the bar is empty; the words of a short tap before stay while the finger holds
        self.screen.hold = Some(HoldVm {
            button,
            done: 0,
            words: self.words.map(|_| HOLD_WORDS),
        });
        true
    }

    /// A reading while a finger holds the Confirm button, taken before the pointer and the
    /// page see to it. The finger must still be on the button of the screen it went down on:
    /// a page that moved under it ends the hold, and so does leaving the button, which says
    /// why on the button. The blocks of the hold follow the clock. Whether the hold counts is
    /// [`Session::complete_hold`], after the reading had its effect on the page.
    fn follow_hold(&mut self, reading: Option<Sample>) {
        let Some(h) = self.hold else {
            return;
        };
        if h.screen != self.screen_no {
            self.hold = None;
            return;
        }
        let Some(at) = reading else {
            return;
        };
        if self.held_button(i64::from(at.x), i64::from(at.y)) != Some(h.button) {
            self.hold = None;
            self.says_hold(h.button);
            return;
        }
        // the blocks of the hold follow the clock, a step at a time
        let elapsed = self.app.now_ns().saturating_sub(h.began);
        let done = hold_done(elapsed);
        if self.screen.hold.map(|shown| shown.done) != Some(done) {
            self.screen.hold = Some(HoldVm {
                button: h.button,
                done,
                words: self.words.map(|_| HOLD_WORDS),
            });
            self.bar = Some(h.button);
        }
    }

    /// Whether the hold counts on this reading, taken after the pointer and the page had it:
    /// the press is made, as the tap of the button is ([`Session::tap`]), once [`HOLD_NS`]
    /// passed on the clock of the model and the reading found the finger on the button
    /// ([`Session::follow_hold`]). A page that moved under the finger on this reading, by a
    /// slide of it, ended the hold first, as it does on any reading before the count: the
    /// outcome of a slide does not depend on the poll that reads it. A finger that leaves is
    /// the pointer's to tell: its `Up` ends the hold in [`Session::touch`].
    fn complete_hold(&mut self, reading: Option<Sample>, out: &mut Vec<String>) {
        let Some(h) = self.hold else {
            return;
        };
        if h.screen != self.screen_no {
            self.hold = None;
            return;
        }
        let Some(at) = reading else {
            return;
        };
        let elapsed = self.app.now_ns().saturating_sub(h.began);
        if elapsed >= HOLD_NS {
            self.hold = None;
            // the screen the press brings has no bar: none is left to hand for the button
            self.bar = None;
            self.tap(i64::from(at.x), i64::from(at.y), out);
        }
    }

    /// A hold on the Confirm button ended before the count: nothing is confirmed, and the
    /// button reads "hold to confirm" until the screen is shown again. The panel alone says
    /// it: the console hears what the legacy hears, which is nothing.
    fn says_hold(&mut self, button: usize) {
        self.words = Some(button);
        self.screen.hold = Some(HoldVm {
            button,
            done: 0,
            words: Some(HOLD_WORDS),
        });
        self.fresh = true;
    }

    /// Whether a press that goes down now counts on the screen that is up, as far as time
    /// goes: outside a request always; under one, once the screen has been up for
    /// [`SETTLE_NS`] since the panel was first read after it came up ([`Session::read_at`]).
    fn settled(&self) -> bool {
        !self.app.in_host_request()
            || self
                .read_at
                .is_some_and(|at| self.app.now_ns().saturating_sub(at) >= super::SETTLE_NS)
    }

    /// A slide on the page that is up, as a finger makes it on the panel, for the tools whose
    /// finger is not on the panel: the finger comes down in the middle of the page, goes
    /// `rows` rows of it up (`rows` above zero: what stands below the screen comes up) or
    /// down, and leaves. Every reading goes through [`Session::touch`], the way the loop of
    /// the firmware takes them, so the page moves as it does for a finger: by whole rows,
    /// never past its last row. Answered as a command that shows a screen is: the screen
    /// again, then the acknowledgement, which says how far the window moved (`moved`, in rows
    /// down the page). A slide that moves nothing is refused, and the sequence stays: the
    /// screen has no page, no rows were asked, or the page is at that end.
    pub fn slide(&mut self, rows: i64, out: &mut Vec<String>) {
        let Some(page) = self.screen.pages.first() else {
            out.push(ack(
                "slide",
                self.seq,
                false,
                Some("no page on this screen"),
            ));
            return;
        };
        if rows == 0 {
            out.push(ack(
                "slide",
                self.seq,
                false,
                Some("a slide wants rows: above zero, or below"),
            ));
            return;
        }
        let (x, y, line_h, first) = (
            page.x + page.w / 2,
            page.y + page.h / 2,
            page.line_h,
            page.first,
        );
        // further than the page is long goes as far as its last row
        let room = page.rows.len() as i64 + 1;
        let (mut pointer, mut slide) = (Pointer::new(MOVE_PX), Slide::new());
        let [down, gone, up] = drag(x as i32, y as i32, rows.clamp(-room, room), line_h);
        let mut went = false;
        for reading in [down, gone] {
            went |= self
                .touch(&mut pointer, &mut slide, reading, out)
                .is_some_and(|event| event.phase == Phase::Move);
        }
        // the finger leaves only where it moved: a finger that did not is a tap
        if went {
            self.touch(&mut pointer, &mut slide, up, out);
        }
        let moved = self
            .screen
            .pages
            .first()
            .map_or(0, |page| page.first as i64)
            - first as i64;
        if moved == 0 {
            out.push(ack(
                "slide",
                self.seq,
                false,
                Some("the page is at that end"),
            ));
            return;
        }
        self.told(&self.app.snapshot(), out);
        out.push(
            json!({ "event": "ack", "cmd": "slide", "ok": true, "error": null, "seq": self.seq, "moved": moved })
                .to_string(),
        );
    }

    /// A finger tapped the panel at (`x`, `y`).
    ///
    /// The widget there does what its command does and the console says so with the same
    /// lines: a button or a switch is a `click`, a digit of a keypad is `digits`, any other key
    /// is `key`. A tap that lands on nothing is silent.
    ///
    /// A finger reaches the panel through [`Session::touch`], and this is the tap under it. A
    /// hold on the Confirm button of a screen that signs comes here when the hold counts
    /// ([`Session::complete_hold`]); a finger's short tap on that button does not: it confirms
    /// nothing, and the button says why. The console's `click` is a tap as the legacy's is,
    /// and does not come through here.
    pub fn tap(&mut self, x: i64, y: i64, out: &mut Vec<String>) {
        // The frontends that say what a tap on each thing they drew does, by its place
        // (`App::tap_button`, `App::tap_key`): the SeedSigner one and the Krux one, where
        // the halves of a prompt are regions of the panel and the keys of a keypad are
        // letters. Found by a text, as the widgets of the Specter frontend let a tap be, a
        // tap on a letter of the Krux keypad was no button of the device.
        if matches!(self.app.frontend(), super::Frontend::SeedSigner | super::Frontend::Krux) {
            self.tap_frontend(x, y, out);
            return;
        }
        // what the tap sends is copied first: nothing may be borrowed from the screen while
        // the model acts
        let (kind, action, button) = match hit(&self.screen, x, y) {
            None => return,
            Some(Tap::Button(b)) => ("click", Action::Click(b.text.clone()), true),
            Some(Tap::Switch(s)) => ("click", Action::Click(s.action.clone()), false),
            // a key the screen shows inactive takes the tap and does nothing with it
            // (lv.btnm CTRL.INACTIVE, `RecoverMnemonicScreen.callback`: "if inactive button is
            // clicked - return", src/gui/screens/mnemonic.py:322-324); nothing under it is reached
            Some(Tap::Key(k)) if !k.enabled => return,
            Some(Tap::Key(k)) if is_digit(&k.key) => {
                ("digits", Action::Digits(k.key.clone()), false)
            }
            Some(Tap::Key(k)) => ("key", Action::Key(k.key.clone()), false),
        };
        if button {
            self.press(action, out);
        } else {
            let result = self.act(&action);
            self.answered(kind, result, out);
        }
    }

    /// A tap on the screen of the SeedSigner frontend, or of the Krux one: the frontend said
    /// what each button and each key it drew is for ([`App::tap_button`], [`App::tap_key`]),
    /// and the tap is made on what it landed on, by its place on the screen. A tap that
    /// lands on nothing is silent.
    fn tap_frontend(&mut self, x: i64, y: i64, out: &mut Vec<String>) {
        let landed = match hit(&self.screen, x, y) {
            None => return,
            Some(Tap::Button(b)) => self
                .screen
                .buttons
                .iter()
                .position(|o| core::ptr::eq(o, b))
                .and_then(|at| self.app.tap_button(at)),
            Some(Tap::Key(k)) => self
                .screen
                .keys
                .iter()
                .position(|o| core::ptr::eq(o, k))
                .and_then(|at| self.app.tap_key(at)),
            Some(Tap::Switch(_)) => None,
        };
        if let Some(snap) = landed {
            self.answered("click", Ok(snap), out);
        }
    }

    /// A button was pressed.
    ///
    /// On a masked screen the one button the model refuses is the one that submits the entry:
    /// the rows of a PIN screen take a `pin`, never a `click`. The tap then submits what was
    /// typed, as the legacy PIN screen does when the finger presses it, and the refusal is not
    /// reported.
    fn press(&mut self, click: Action, out: &mut Vec<String>) {
        match self.act(&click) {
            Ok(snap) => self.answered("click", Ok(snap), out),
            Err(refused) if !self.masked() => self.answered("click", Err(refused), out),
            Err(_) => {
                let typed = self.app.typed();
                let result = self.act(&Action::Pin(typed));
                self.answered("pin", result, out)
            }
        }
    }
}
