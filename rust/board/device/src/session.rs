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

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use serde_json::{json, Value as J};

use crate::frame::{self, Frame};
use crate::pointer::{drag, Phase, Pointer, PointerEvent, Sample, Slide, MOVE_PX};
use specte_model::{snapshot_widgets, Action, Model, ScreenWidgets, Snapshot};

use crate::tap::{hit, Tap};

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

    /// Scrolls the page of the screen shown by `rows`, as a slide on the panel will: what
    /// stands below the screen comes up (`rows` above zero), what stands above it comes
    /// down. The page that is up moves, and never past its last row. `false` where the
    /// screen has no page or the page is at that end already; otherwise the panel is given
    /// the screen again.
    pub fn scroll(&mut self, rows: i64) -> bool {
        if !self.model.scroll(rows) {
            return false;
        }
        let snap = self.model.snapshot();
        self.render_screen(&snap);
        true
    }

    /// One reading of the touch controller, as the loop of the firmware hands it over. The
    /// pointer makes an event of it when the finger did something it tells (a finger that
    /// trembles tells nothing); a slide of the finger scrolls the page that is up, a row of
    /// the page for a row of its way ([`Slide`]); a tap is the command of the widget it lands
    /// on, and its lines go to `out`. A finger that slid does not tap. The event is returned
    /// for the console to say it.
    pub fn touch(
        &mut self,
        pointer: &mut Pointer,
        slide: &mut Slide,
        reading: Option<Sample>,
        out: &mut Vec<String>,
    ) -> Option<PointerEvent> {
        let event = pointer.sample(reading)?;
        // read before the model acts: nothing may be borrowed from the screen while it does
        let page = self
            .screen
            .pages
            .first()
            .map(|p| (p.first, p.shown, p.rows.len(), p.line_h));
        slide.follow(event, page, |rows| self.scroll(rows));
        if event.tap {
            self.tap(i64::from(event.x), i64::from(event.y), out);
        }
        Some(event)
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
        self.told(&self.model.snapshot(), out);
        out.push(
            json!({ "event": "ack", "cmd": "slide", "ok": true, "error": null, "seq": self.seq, "moved": moved })
                .to_string(),
        );
    }

    /// The screen the device shows when its console comes up, as the first event: sequence 1.
    pub fn opening(&mut self) -> String {
        self.seq += 1;
        self.screen_event(&self.model.snapshot())
    }

    /// One line from the harness, without its end. The lines to send back are appended to `out`.
    pub fn command(&mut self, line: &[u8], out: &mut Vec<String>, board: &mut dyn Board) -> Flow {
        let line = trim(line);
        if line.is_empty() {
            return Flow::Open;
        }
        if line[0] == b'!' {
            return self.spike(line, out, board);
        }
        if line == b"quit" {
            out.push(ack("quit", self.seq, true, None));
            return Flow::Quit;
        }
        let parsed = if line[0] == b'{' {
            serde_json::from_slice::<J>(line)
        } else {
            // the legacy protocol: a bare JSON value is a value set on the screen
            let mut wrapped = Vec::with_capacity(line.len() + 2);
            wrapped.push(b'[');
            wrapped.extend_from_slice(line);
            wrapped.push(b']');
            serde_json::from_slice::<Vec<J>>(&wrapped)
                .map(|mut values| json!({"cmd": "set", "value": values.pop().unwrap_or(J::Null)}))
        };
        let cmd = match parsed {
            Ok(cmd) => cmd,
            Err(e) => {
                let head = String::from_utf8_lossy(&line[..line.len().min(80)]).into_owned();
                out.push(
                    json!({
                        "event": "ack",
                        "ok": false,
                        "error": format!("bad command: {e}"),
                        "line": head,
                    })
                    .to_string(),
                );
                return Flow::Open;
            }
        };
        self.run(&cmd, out, board);
        Flow::Open
    }

    /// A finger tapped the panel at (`x`, `y`).
    ///
    /// The widget there does what its command does and the console says so with the same
    /// lines: a button or a switch is a `click`, a digit of a keypad is `digits`, any other key
    /// is `key`. A tap that lands on nothing is silent.
    pub fn tap(&mut self, x: i64, y: i64, out: &mut Vec<String>) {
        // what the tap sends is copied first: nothing may be borrowed from the screen while
        // the model acts
        let (kind, action, button) = match hit(&self.screen, x, y) {
            None => return,
            Some(Tap::Button(b)) => ("click", Action::Click(b.text.clone()), true),
            Some(Tap::Switch(s)) => ("click", Action::Click(s.action.clone()), false),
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
                let typed = self.model.typed();
                let result = self.act(&Action::Pin(typed));
                self.answered("pin", result, out)
            }
        }
    }

    /// The spike's control lines.
    fn spike(&mut self, line: &[u8], out: &mut Vec<String>, board: &mut dyn Board) -> Flow {
        let word = line.split(|b| *b == b' ').next().unwrap_or_default();
        match word {
            b"!status" => {
                let snap = self.model.snapshot();
                let mut event = json!({
                    "event": "status",
                    "seq": self.seq,
                    "screen": snap.legacy_class,
                    "template": snap.template,
                });
                merge(&mut event, board.status());
                out.push(event.to_string());
            }
            b"!identity" => {
                let mut event = json!({"event": "identity"});
                merge(&mut event, board.identity());
                out.push(event.to_string());
            }
            b"!reset" => {
                out.push(ack("!reset", self.seq, true, None));
                return Flow::Reset;
            }
            b"!wipe" => {
                // nothing is stored, so there is nothing to erase: the device forgets this
                // session the one way it can, by starting over, and says `wiping` as the
                // legacy board does, so that a fresh start is the same line for both
                out.push(
                    json!({
                        "event": "ack",
                        "cmd": "!wipe",
                        "ok": true,
                        "error": null,
                        "seq": self.seq,
                        "wiping": true,
                    })
                    .to_string(),
                );
                return Flow::Reset;
            }
            b"!fb" => {
                let began = board.now_ms();
                match board.framebuffer().and_then(|frame| frame::dump(&frame)) {
                    Err(why) => out
                        .push(json!({ "where": "fb", "event": "error", "error": why }).to_string()),
                    Ok((mut lines, tally)) => {
                        lines.push(
                            json!({
                                "event": "ack",
                                "cmd": "fb",
                                "ok": true,
                                "error": null,
                                "seq": self.seq,
                                "parts": tally.parts,
                                "runs": tally.runs,
                                "bytes": tally.bytes,
                                "part_bytes": tally.part_bytes,
                                "ms": board.now_ms().saturating_sub(began),
                            })
                            .to_string(),
                        );
                        out.extend(lines);
                    }
                }
            }
            _ => {
                let named = String::from_utf8_lossy(line);
                out.push(ack(&named, self.seq, false, Some("unknown spike command")));
            }
        }
        Flow::Open
    }

    /// One command object, as the simulator's `run_command` takes it.
    fn run(&mut self, cmd: &J, out: &mut Vec<String>, board: &mut dyn Board) {
        let kind = cmd["cmd"].as_str().unwrap_or_default().to_string();
        let text = |key: &str| cmd[key].as_str().unwrap_or_default().to_string();
        let result = match kind.as_str() {
            "click" => self.act(&Action::Click(text("text"))),
            "set" => self.act(&Action::Click(
                cmd["value"].to_string().trim_matches('"').to_string(),
            )),
            "pin" => self.act(&Action::Pin(text("value"))),
            "type" => self.act(&Action::Text(text("value"))),
            "mnemonic" => self.act(&Action::Mnemonic(text("value"))),
            "digits" => self.act(&Action::Digits(text("value"))),
            "key" => {
                let value = text("value");
                match self.act(&Action::Key(value.clone())) {
                    Ok(snap) => Ok(snap),
                    // "<OK> Done" style keys act as buttons on screens without a keyboard callback
                    Err(_) => self
                        .act(&Action::Click(
                            value
                                .chars()
                                .next()
                                .map(|c| c.to_string())
                                .unwrap_or_default(),
                        ))
                        .or_else(|_| self.act(&Action::Click(value))),
                }
            }
            "screen" => Ok(self.model.snapshot()),
            "cancel" => self.act(&Action::Click("\u{F053} Cancel".into())),
            "host" => return self.host(&text("request"), cmd["confirm"].as_str(), out),
            "qr" | "scan" => return self.scan_named(&kind, &text("frame"), out),
            "tick" => return self.tick(cmd["ms"].as_u64().unwrap_or(0), out, board),
            "card" => return self.card(cmd, out, board),
            "slide" => return self.slide(cmd["rows"].as_i64().unwrap_or(0), out),
            other => return out.push(ack(other, self.seq, false, Some("unknown command"))),
        };
        self.answered(&kind, result, out);
    }

    /// One frame the scanner read, as the camera host of the legacy brings it
    /// (`QRHost.update`, src/hosts/qr.py:815-878): the text of a code; the end of line the
    /// scanner sends with it is let go of. Only the screen of the scan reads one (`qr.scan`);
    /// the model tells a code in parts from one that is whole, shows how far the parts are,
    /// and makes a code read whole the request of the host, as over USB and from the card.
    /// Where the request ends in a signed transaction, the device shows its code on
    /// `alert.tx_signed`: the answer goes to the camera, not to this console, so no `host`
    /// event is sent.
    ///
    /// The acknowledgement says what became of the frame: a part read leaves the screen of
    /// the scan and is said with how far the code is (`"part"`, `"of"`); a code read whole
    /// shows the first screen of the request it is (`"complete": true`); a frame not taken
    /// is `"ok": false` with why (`"refused"`: `no scan`, `not in this build`, `empty`,
    /// `too long`, `too many parts`, `spent`, `conflict`, `unreadable`). A frame that
    /// changes nothing (no scan is open, nothing to read, or no code read where the scan was
    /// opened from) is the acknowledgement alone, and the sequence stays. A frame the host
    /// refuses, or one beyond what a scan takes, ends the scan with the alert of the host,
    /// as the legacy's way ends (`qrhost` in the model): the alert comes first, and the
    /// acknowledgement carries the line of the alert.
    pub fn scan(&mut self, frame: &str, out: &mut Vec<String>) {
        self.scan_named("qr", frame, out);
    }

    /// [`Session::scan`] under the command name the line used (`qr`, or `scan`, the name the
    /// spec gives the step).
    fn scan_named(&mut self, name: &str, frame: &str, out: &mut Vec<String>) {
        let held = self.model.scan_progress().unwrap_or((0, 0));
        let result = self.model.scan_frame(frame);
        self.forget();
        let mut fields = json!({});
        let mut taken = (true, None);
        if let Some(kind) = self.model.scan_refused() {
            fields["refused"] = json!(kind);
            fields["part"] = json!(held.0);
            fields["of"] = json!(held.1);
            taken = (false, result.as_ref().ok().map(|snap| snap.message.clone()));
        } else {
            match self.model.scan_progress() {
                Some((done, total)) => {
                    fields["part"] = json!(done);
                    fields["of"] = json!(total);
                }
                None => fields["complete"] = json!(true),
            }
        }
        match result {
            Ok(snap) => {
                self.came_to(&snap, out);
                out.push(said(name, self.seq, taken.0, taken.1.as_deref(), fields));
            }
            Err(e) => out.push(said(name, self.seq, false, Some(&e), fields)),
        }
    }

    /// The clock of the board steps by `ms`, and the screen is sent again: the frame of an
    /// animated code is a function of the clock (`Model::signed_psbt_frame`), so a test
    /// reads frame *n* on demand, `tick` then `!fb`, as many times as it asks. The
    /// acknowledgement says which part of the code the screen shows (`"part"`, `"of"`).
    /// Refused, with the sequence unchanged, without a number of milliseconds above zero,
    /// and on a board whose clock runs on.
    pub fn tick(&mut self, ms: u64, out: &mut Vec<String>, board: &mut dyn Board) {
        let refused = if ms == 0 {
            Some("a tick wants ms: above zero")
        } else if !board.step_clock(ms) {
            Some("the clock of this board is not one a line steps")
        } else {
            None
        };
        match refused {
            Some(why) => out.push(ack("tick", self.seq, false, Some(why))),
            None => {
                let snap = self.model.snapshot();
                self.shown(&snap, out);
                let mut fields = json!({ "ms": ms });
                if let Some((part, total)) = self.model.signed_psbt_frame_index() {
                    fields["part"] = json!(part);
                    fields["of"] = json!(total);
                }
                out.push(said("tick", self.seq, true, None, fields));
            }
        }
    }

    /// A card the board lets a host speak to ([`Board::card`]): the command `card`. The
    /// answer is the event `card` with what the card said in `hex` (the response of an
    /// APDU, the ATR, or one byte for whether a card is seated), or with `error` saying why
    /// the board could not; then the acknowledgement. A line that asks none of the three is
    /// refused, as one whose APDU is not hex.
    fn card(&mut self, cmd: &J, out: &mut Vec<String>, board: &mut dyn Board) {
        let ask = if let Some(apdu) = cmd["apdu"].as_str() {
            match from_hex(apdu) {
                Ok(apdu) => CardAsk::Transmit(apdu),
                Err(why) => return out.push(ack("card", self.seq, false, Some(&why))),
            }
        } else if cmd["reset"] == J::Bool(true) {
            CardAsk::Reset
        } else if cmd["present"] == J::Bool(true) {
            CardAsk::Present
        } else {
            return out.push(ack(
                "card",
                self.seq,
                false,
                Some("a card command wants apdu, reset or present"),
            ));
        };
        self.seq += 1;
        let mut event = json!({ "event": "card", "seq": self.seq });
        match board.card(ask) {
            Ok(said) => event["hex"] = json!(to_hex(&said)),
            Err(why) => event["error"] = json!(why),
        }
        out.push(event.to_string());
        out.push(ack("card", self.seq, true, None));
    }

    /// A request of the host, as its USB carrier brings it: the command and its arguments.
    ///
    /// With a `confirm` label the request is driven to its end by tapping that label on every
    /// screen of it, as the stories do, and every screen on the way is sent. Without one the
    /// request is begun and waits for the user on the panel: a tap goes on as any tap does,
    /// and the answer is sent (`{"event":"host","seq":N,"result":..}`) before the
    /// acknowledgement of the tap that finished the request, or of this command when the
    /// request needed no screen. A request that waits refuses the next.
    fn host(&mut self, request: &str, confirm: Option<&str>, out: &mut Vec<String>) {
        if self.host_open {
            out.push(ack(
                "host",
                self.seq,
                false,
                Some("a request of the host is waiting for the user"),
            ));
            return;
        }
        self.host_open = true;
        let mut refused = None;
        if let Some(confirm) = confirm {
            let before = self.model.trace.len();
            // driven by the model's own driver: the screens on the way are what it noted since,
            // and the panel draws the last of them
            if let Err(e) = self.model.host(request, Some(confirm)) {
                refused = Some(e);
            }
            // the alert of a signed request is not among them: USB answers with the PSBT itself
            let way: Vec<Snapshot> = self.model.trace[before..]
                .iter()
                .filter(|snap| snap.state != "alert.tx_signed")
                .cloned()
                .collect();
            let last = way.len().saturating_sub(1);
            for (at, snap) in way.iter().enumerate() {
                if at == last {
                    self.shown(snap, out);
                } else {
                    self.told(snap, out);
                }
            }
        } else if let Some(snap) = self.model.host_begin(request) {
            self.shown(&snap, out);
        }
        self.forget();
        self.finish_host(out);
        match refused {
            Some(e) => out.push(ack("host", self.seq, false, Some(&e))),
            None => out.push(ack("host", self.seq, true, None)),
        }
    }

    /// The end of a request of the host, when the model came to it: its answer is sent. The
    /// model closes a request with an answer of its own; one closed without is answered as
    /// the simulator answers it.
    fn finish_host(&mut self, out: &mut Vec<String>) {
        if !self.host_open {
            return;
        }
        let result = self
            .model
            .host_result
            .clone()
            .or_else(|| (!self.model.in_host_request()).then(|| "success".to_string()));
        if let Some(result) = result {
            self.host_open = false;
            out.push(json!({ "event": "host", "seq": self.seq, "result": result }).to_string());
        }
    }

    /// True on the last alert of a sign request come over USB: the answer is the PSBT itself,
    /// so the alert is not shown, the screen under it comes back.
    fn signing_alert_open(&self) -> bool {
        self.host_open
            && self.model.in_host_request()
            && self.model.host_cmd() == "sign"
            && self.model.state == "alert.tx_signed"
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

    /// A screen was shown: the console hears of it, and it is drawn from now on.
    fn shown(&mut self, snap: &Snapshot, out: &mut Vec<String>) {
        self.told(snap, out);
        self.render_screen(snap);
    }

    fn render_screen(&mut self, snap: &Snapshot) {
        self.shown_frame = animated_part(&self.model);
        self.screen = snapshot_widgets(&self.model.spec, &self.model, snap);
        self.fresh = true;
    }

    /// A screen on the way to another: the console hears of it, the panel does not draw it.
    fn told(&mut self, snap: &Snapshot, out: &mut Vec<String>) {
        self.seq += 1;
        out.push(self.screen_event(snap));
    }

    fn masked(&self) -> bool {
        self.screen.areas.iter().any(|a| a.masked)
    }

    fn screen_event(&self, snap: &Snapshot) -> String {
        json!({
            "event": "screen",
            "seq": self.seq,
            "screen": snap.legacy_class,
            "template": snap.template,
            "title": snap.title,
            "note": snap.note,
            "message": snap.message,
            "labels": snap.labels,
            "buttons": snap.buttons.iter().map(|b| json!({"text": b.text, "value": b.value})).collect::<Vec<_>>(),
            "popup": snap.popup,
        })
        .to_string()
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

fn animated_part(model: &Model) -> Option<(usize, usize)> {
    model
        .signed_psbt_frame_index()
        .filter(|&(_, total)| total > 1)
}

fn is_digit(key: &str) -> bool {
    key.len() == 1 && key.as_bytes()[0].is_ascii_digit()
}

/// The bytes of a line of hex, in either case; blanks between them are fine. `Err` for a
/// line that is not hex: a character that is not a digit of hex, or a byte of one digit.
fn from_hex(text: &str) -> Result<Vec<u8>, String> {
    let mut digits: Vec<u32> = Vec::new();
    for c in text.chars().filter(|c| !c.is_whitespace()) {
        digits.push(
            c.to_digit(16)
                .ok_or_else(|| format!("the apdu is not hex: {c}"))?,
        );
    }
    if !digits.len().is_multiple_of(2) {
        return Err("the apdu is not hex: a byte of one digit".into());
    }
    Ok(digits
        .chunks(2)
        .map(|pair| (pair[0] << 4 | pair[1]) as u8)
        .collect())
}

/// The bytes as a line of hex, lower case.
fn to_hex(bytes: &[u8]) -> String {
    bytes.iter().map(|byte| format!("{byte:02x}")).collect()
}

/// The line without what a terminal or a fresh flash adds around it.
fn trim(line: &[u8]) -> &[u8] {
    let noise = |b: u8| matches!(b, 0 | b' ' | b'\t' | b'\r' | b'\n');
    let start = line.iter().position(|b| !noise(*b)).unwrap_or(line.len());
    let end = line
        .iter()
        .rposition(|b| !noise(*b))
        .map_or(start, |i| i + 1);
    &line[start..end]
}

fn ack(cmd: &str, seq: u64, ok: bool, error: Option<&str>) -> String {
    said(cmd, seq, ok, error, J::Null)
}

/// The acknowledgement of a command, with the fields that are the command's own.
fn said(cmd: &str, seq: u64, ok: bool, error: Option<&str>, fields: J) -> String {
    let mut event = json!({"event": "ack", "cmd": cmd, "ok": ok, "error": error, "seq": seq});
    merge(&mut event, fields);
    event.to_string()
}

/// The board's fields join the event; anything the board does not say is left out.
fn merge(event: &mut J, fields: J) {
    if let (J::Object(event), J::Object(fields)) = (event, fields) {
        event.extend(fields);
    }
}

#[cfg(test)]
mod tests;
