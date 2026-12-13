//! The device as the harness sees it: one model behind a line protocol and behind a panel.
//!
//! The lines are the ones the simulator speaks (`rust/sim/src/main.rs`, `run_command`), on the
//! carrier of the legacy board's trace console (`hil/trace_board.py`):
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
        let page = self.screen.pages.first().map(|p| (p.first, p.shown, p.rows.len(), p.line_h));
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
            out.push(ack("slide", self.seq, false, Some("no page on this screen")));
            return;
        };
        if rows == 0 {
            out.push(ack("slide", self.seq, false, Some("a slide wants rows: above zero, or below")));
            return;
        }
        let (x, y, line_h, first) = (page.x + page.w / 2, page.y + page.h / 2, page.line_h, page.first);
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
        let moved = self.screen.pages.first().map_or(0, |page| page.first as i64) - first as i64;
        if moved == 0 {
            out.push(ack("slide", self.seq, false, Some("the page is at that end")));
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
mod tests {
    use super::*;
    use crate::frame::Geometry;
    use specte_model::{Clock, Spec, Var};
    use std::boxed::Box;
    use std::collections::BTreeMap;
    use std::vec;

    /// A clock for tests that never stands still, so shuffled keypads are shuffled.
    struct Ticking(u64);

    impl Clock for Ticking {
        fn now_ns(&mut self) -> u64 {
            self.0 += 1;
            self.0
        }
    }

    fn session(state: &str) -> Session {
        let mut vars = BTreeMap::new();
        vars.insert("network".to_string(), Var::Str("regtest".into()));
        vars.insert("pin_set".to_string(), Var::Bool(false));
        vars.insert("first_boot".to_string(), Var::Bool(true));
        Session::new(Model::with_clock(
            Spec::load(),
            state,
            vars,
            Box::new(Ticking(0)),
        ))
    }

    /// Send one line; the lines that come back, parsed.
    fn ask(s: &mut Session, line: &str) -> (Flow, Vec<J>) {
        let mut out = Vec::new();
        let flow = s.command(line.as_bytes(), &mut out, &mut ());
        assert!(
            out.iter().all(|l| !l.contains(['\n', '\r'])),
            "every answer is one line: {out:?}"
        );
        (flow, parsed(out))
    }

    fn parsed(out: Vec<String>) -> Vec<J> {
        out.iter()
            .map(|l| serde_json::from_str(l).expect("JSON"))
            .collect()
    }

    /// The middle of a box given as `x, y, w, h`.
    fn centre(x: i64, y: i64, w: i64, h: i64) -> (i64, i64) {
        (x + w / 2, y + h / 2)
    }

    fn tap_button(s: &mut Session, text: &str) -> Vec<J> {
        let b = s
            .screen()
            .buttons
            .iter()
            .find(|b| b.text == text)
            .expect("the button");
        let (x, y) = centre(b.x, b.y, b.w, b.h);
        let mut out = Vec::new();
        s.tap(x, y, &mut out);
        parsed(out)
    }

    fn tap_key(s: &mut Session, key: &str) -> Vec<J> {
        let k = s
            .screen()
            .keys
            .iter()
            .find(|k| k.key == key)
            .expect("the key");
        let (x, y) = centre(k.x, k.y, k.w, k.h);
        let mut out = Vec::new();
        s.tap(x, y, &mut out);
        parsed(out)
    }

    #[test]
    fn the_first_screen_is_the_one_the_model_boots_into() {
        let mut s = session("boot");
        let event: J = serde_json::from_str(&s.opening()).expect("JSON");
        assert_eq!(event["event"], "screen");
        assert_eq!(event["seq"], 1);
        assert_eq!(event["title"], "Choose your PIN code");
        assert_eq!(
            s.model().state,
            "pin.setup.choose",
            "no PIN set: the setup screen"
        );
        assert!(s.take_screen().is_some(), "the panel has a screen to draw");
        assert!(s.take_screen().is_none(), "and it is told once");
    }

    #[test]
    fn a_click_answers_with_the_new_screen_then_an_acknowledgement() {
        let mut s = session("menu.main");
        let (flow, out) = ask(&mut s, r#"{"cmd":"click","text":"Wallets"}"#);
        assert_eq!(flow, Flow::Open);
        assert_eq!(out.len(), 2);
        assert_eq!(out[0]["event"], "screen");
        assert_eq!(out[0]["seq"], 1);
        assert_eq!(
            out[1],
            json!({"event": "ack", "cmd": "click", "ok": true, "error": null, "seq": 1})
        );
        assert_eq!(s.model().state, "wallets.list");
        assert!(s.take_screen().is_some(), "the new screen is drawn");
    }

    #[test]
    fn a_command_the_model_refuses_answers_once_and_the_sequence_stays() {
        let mut s = session("menu.main");
        s.opening();
        assert!(s.take_screen().is_some(), "the first screen");
        let (_, out) = ask(&mut s, r#"{"cmd":"click","text":"No such button"}"#);
        assert_eq!(out.len(), 1);
        assert_eq!(out[0]["event"], "ack");
        assert_eq!(out[0]["cmd"], "click");
        assert_eq!(out[0]["ok"], false);
        assert_eq!(out[0]["seq"], 1, "the sequence did not move");
        assert_eq!(
            out[0]["error"],
            "no transition for \"click\" in state \"menu.main\""
        );
        assert!(s.take_screen().is_none(), "nothing new to draw");
    }

    #[test]
    fn an_unknown_command_is_refused() {
        let mut s = session("menu.main");
        let (_, out) = ask(&mut s, r#"{"cmd":"fly"}"#);
        assert_eq!(
            out,
            [
                json!({"event": "ack", "cmd": "fly", "ok": false, "error": "unknown command", "seq": 0})
            ]
        );
    }

    #[test]
    fn screen_is_sent_again_with_the_next_sequence() {
        let mut s = session("menu.main");
        let (_, out) = ask(&mut s, r#"{"cmd":"screen"}"#);
        assert_eq!(out.len(), 2);
        assert_eq!(
            (
                out[0]["event"].clone(),
                out[0]["seq"].clone(),
                out[1]["seq"].clone()
            ),
            (json!("screen"), json!(1), json!(1))
        );
        let (_, again) = ask(&mut s, r#"{"cmd":"screen"}"#);
        assert_eq!(again[0]["seq"], 2);
        assert_eq!(s.model().state, "menu.main");
    }

    #[test]
    fn a_bare_value_is_set_as_the_legacy_console_takes_it() {
        let mut s = session("menu.main");
        // with the carriage return a terminal adds
        let (_, out) = ask(&mut s, "\"Wallets\"\r");
        assert_eq!(out.len(), 2);
        assert_eq!(out[1]["ok"], true);
        assert_eq!(s.model().state, "wallets.list");
    }

    #[test]
    fn a_line_that_is_not_json_is_answered_not_ignored() {
        let mut s = session("menu.main");
        let (_, out) = ask(&mut s, "hello");
        assert_eq!(out.len(), 1);
        assert_eq!(out[0]["event"], "ack");
        assert_eq!(out[0]["ok"], false);
        assert_eq!(out[0]["line"], "hello");
        assert!(out[0]["error"]
            .as_str()
            .unwrap()
            .starts_with("bad command: "));
    }

    #[test]
    fn an_empty_line_and_line_noise_are_ignored() {
        let mut s = session("menu.main");
        for line in ["", "\0 \t\r\n", "\0\0"] {
            assert_eq!(ask(&mut s, line), (Flow::Open, vec![]), "{line:?}");
        }
    }

    #[test]
    fn quit_ends_the_session() {
        let mut s = session("menu.main");
        let (flow, out) = ask(&mut s, "quit");
        assert_eq!(flow, Flow::Quit);
        assert_eq!(
            out,
            [json!({"event": "ack", "cmd": "quit", "ok": true, "error": null, "seq": 0})]
        );
    }

    struct ABoard {
        heap: u64,
        frame: Option<(Geometry, Vec<u8>)>,
        clock_ms: u64,
    }

    impl Board for ABoard {
        fn status(&mut self) -> J {
            json!({"heap_free": self.heap})
        }

        fn identity(&mut self) -> J {
            json!({"build": "abc123"})
        }

        fn framebuffer(&mut self) -> Result<Frame<'_>, String> {
            match &self.frame {
                None => Err("layer 1 is off".into()),
                Some((geometry, pixels)) => Ok(Frame {
                    geometry: *geometry,
                    pixels,
                }),
            }
        }

        /// A clock that moves five milliseconds per look.
        fn now_ms(&mut self) -> u64 {
            self.clock_ms += 5;
            self.clock_ms
        }
    }

    #[test]
    fn fb_dumps_the_framebuffer_between_a_header_and_an_acknowledgement() {
        use crate::frame::PART_BYTES;
        let mut s = session("menu.main");
        // six pixels in three runs, two lines of three
        let mut pixels = Vec::new();
        for pixel in [
            [1u8, 2, 3, 255],
            [1, 2, 3, 255],
            [9, 8, 7, 255],
            [0, 0, 0, 255],
            [0, 0, 0, 255],
            [0, 0, 0, 255],
        ] {
            pixels.extend_from_slice(&pixel);
        }
        let geometry = Geometry {
            base: 0xc000_0000,
            width: 3,
            lines: 2,
            pitch: 12,
            pixel_format: 0,
            background: 0,
        };
        let mut board = ABoard {
            heap: 0,
            frame: Some((geometry, pixels)),
            clock_ms: 0,
        };
        let mut out = Vec::new();
        let flow = s.command(b"!fb", &mut out, &mut board);
        assert_eq!(flow, Flow::Open);
        let lines = parsed(out);
        assert_eq!(lines.len(), 3, "a header, one part, the acknowledgement");
        assert_eq!(lines[0]["event"], "fb");
        assert!(
            lines[0].get("part").is_none(),
            "the header has no part number"
        );
        assert_eq!(
            (
                lines[0]["w"].as_u64(),
                lines[0]["lines"].as_u64(),
                lines[0]["pitch"].as_u64()
            ),
            (Some(3), Some(2), Some(12))
        );
        assert_eq!(lines[1]["event"], "fb");
        assert_eq!(lines[1]["part"], 1);
        assert_eq!(
            lines[2],
            json!({
                "event": "ack", "cmd": "fb", "ok": true, "error": null, "seq": 0,
                "parts": 1, "runs": 3, "bytes": 15, "part_bytes": PART_BYTES, "ms": 5,
            })
        );
        assert_eq!(s.seq(), 0, "the sequence does not move for a control line");
    }

    #[test]
    fn fb_that_cannot_be_read_is_an_error_not_an_acknowledgement() {
        let mut s = session("menu.main");
        let mut board = ABoard {
            heap: 0,
            frame: None,
            clock_ms: 0,
        };
        let mut out = Vec::new();
        let flow = s.command(b"!fb", &mut out, &mut board);
        assert_eq!(flow, Flow::Open);
        assert_eq!(
            parsed(out),
            [json!({"where": "fb", "event": "error", "error": "layer 1 is off"})]
        );

        let mut s = session("menu.main");
        let (flow, out) = ask(&mut s, "!fb");
        assert_eq!(flow, Flow::Open);
        assert_eq!(
            out,
            [
                json!({"where": "fb", "event": "error", "error": "this board has no framebuffer to read"})
            ]
        );
    }

    #[test]
    fn the_spike_control_lines_say_what_the_board_knows() {
        let mut s = session("menu.main");
        let mut out = Vec::new();
        let mut board = ABoard {
            heap: 1234,
            frame: None,
            clock_ms: 0,
        };
        s.command(b"!status", &mut out, &mut board);
        s.command(b"!identity now", &mut out, &mut board);
        let out = parsed(out);
        assert_eq!(out[0]["event"], "status");
        assert_eq!(out[0]["seq"], 0);
        assert_eq!(
            (out[0]["screen"].as_str(), out[0]["template"].as_str()),
            (Some("Menu"), Some("menu"))
        );
        assert_eq!(out[0]["heap_free"], 1234);
        assert_eq!(out[1], json!({"event": "identity", "build": "abc123"}));
    }

    #[test]
    fn without_a_board_the_status_line_still_comes() {
        let mut s = session("menu.main");
        let (flow, out) = ask(&mut s, "!status");
        assert_eq!(flow, Flow::Open);
        assert_eq!(out.len(), 1);
        assert_eq!(
            (out[0]["event"].clone(), out[0]["seq"].clone()),
            (json!("status"), json!(0))
        );
        assert!(out[0].get("heap_free").is_none());
    }

    #[test]
    fn reset_is_asked_for_and_wipe_starts_the_device_over() {
        let mut s = session("menu.main");
        let (flow, out) = ask(&mut s, "!reset");
        assert_eq!(flow, Flow::Reset);
        assert_eq!(
            out,
            [json!({"event": "ack", "cmd": "!reset", "ok": true, "error": null, "seq": 0})]
        );
        // nothing is stored, so a wipe is a fresh start: the harness waits for `wiping`
        let (flow, out) = ask(&mut s, "!wipe");
        assert_eq!(flow, Flow::Reset);
        assert_eq!(
            out,
            [json!({
                "event": "ack", "cmd": "!wipe", "ok": true, "error": null, "seq": 0, "wiping": true,
            })]
        );
        let (_, out) = ask(&mut s, "!fly");
        assert_eq!(out[0]["error"], "unknown spike command");
        assert_eq!(out[0]["cmd"], "!fly");
    }

    #[test]
    fn a_tap_on_a_button_does_what_the_command_does() {
        let mut by_tap = session("menu.main");
        let tapped = tap_button(&mut by_tap, "Wallets");
        let mut by_command = session("menu.main");
        let (_, commanded) = ask(&mut by_command, r#"{"cmd":"click","text":"Wallets"}"#);
        assert_eq!(tapped, commanded);
        assert_eq!(by_tap.model().state, "wallets.list");
    }

    #[test]
    fn a_tap_that_lands_on_nothing_is_silent() {
        let mut s = session("menu.main");
        for (x, y) in [(-5, -5), (470, 2)] {
            let mut out = Vec::new();
            s.tap(x, y, &mut out);
            assert!(out.is_empty(), "({x}, {y}) is no widget");
        }
        assert_eq!(s.model().state, "menu.main");
    }

    #[test]
    fn a_tap_on_a_key_of_the_keypad_types_the_digit() {
        let mut s = session("pin.setup.choose");
        let seven = s
            .screen()
            .keys
            .iter()
            .find(|k| k.key == "7")
            .expect("a 7")
            .clone();
        let (x, y) = centre(seven.x, seven.y, seven.w, seven.h);
        let mut out = Vec::new();
        s.tap(x, y, &mut out);
        // the keypad does not move while the screen stays: the same place is the 7 again
        s.tap(x, y, &mut out);
        assert_eq!(s.model().typed(), "77");
        let out = parsed(out);
        assert_eq!(out.len(), 4, "a screen and an acknowledgement per tap");
        assert_eq!(
            (
                out[1]["cmd"].clone(),
                out[1]["ok"].clone(),
                out[1]["seq"].clone()
            ),
            (json!("digits"), json!(true), json!(1))
        );
        assert_eq!(out[3]["seq"], 2);
        assert_eq!(s.screen().areas[0].text, "\u{25cf}\u{25cf}");
    }

    #[test]
    fn a_tap_on_next_of_a_pin_screen_submits_the_digits_typed() {
        let mut s = session("pin.setup.choose");
        let mut out = Vec::new();
        for digit in ["1", "2", "3", "4"] {
            let k = s
                .screen()
                .keys
                .iter()
                .find(|k| k.key == digit)
                .expect("the key")
                .clone();
            let (x, y) = centre(k.x, k.y, k.w, k.h);
            s.tap(x, y, &mut out);
        }
        assert_eq!(s.model().typed(), "1234");
        let next = s
            .screen()
            .buttons
            .iter()
            .find(|b| b.text == "Next")
            .expect("Next")
            .clone();
        let (x, y) = centre(next.x, next.y, next.w, next.h);
        let before = out.len();
        s.tap(x, y, &mut out);
        assert_eq!(s.model().state, "pin.setup.confirm");
        let out = parsed(out.split_off(before));
        // one acknowledgement, for the PIN: the refused click is not reported
        assert_eq!(out.len(), 2);
        assert_eq!(out[0]["event"], "screen");
        assert_eq!(
            out[1],
            json!({"event": "ack", "cmd": "pin", "ok": true, "error": null, "seq": 5})
        );
        // the next screen starts empty
        assert_eq!(
            (
                s.model().typed().as_str(),
                s.screen().areas[0].text.as_str()
            ),
            ("", "")
        );
    }

    #[test]
    fn a_tap_on_next_of_an_empty_pin_submits_the_empty_pin_as_the_legacy_screen_does() {
        // neither the legacy PIN screen nor the model looks at the length: an empty entry goes through
        let mut s = session("pin.setup.choose");
        let out = tap_button(&mut s, "Next");
        assert_eq!(
            out.len(),
            2,
            "a screen and one acknowledgement, for the PIN"
        );
        assert_eq!(out[1]["cmd"], "pin");
        assert_eq!(out[1]["ok"], true);
        assert_eq!(s.model().state, "pin.setup.confirm");
    }

    #[test]
    fn a_tap_on_the_clear_key_starts_the_entry_over() {
        let mut s = session("pin.setup.choose");
        tap_key(&mut s, "1");
        tap_key(&mut s, "2");
        assert_eq!(s.model().typed(), "12");
        let out = tap_key(&mut s, "\u{F00D}");
        assert_eq!(out[1]["cmd"], "key");
        assert_eq!(
            (s.model().typed().as_str(), s.model().state.as_str()),
            ("", "pin.setup.choose")
        );
    }

    #[test]
    fn the_clear_key_as_a_command_starts_the_entry_over_too() {
        let mut s = session("pin.setup.choose");
        ask(&mut s, r#"{"cmd":"digits","value":"12"}"#);
        assert_eq!(s.model().typed(), "12");
        let (_, out) = ask(&mut s, "{\"cmd\":\"key\",\"value\":\"\u{F00D}\"}");
        assert_eq!(
            (out[1]["ok"].clone(), out[1]["cmd"].clone()),
            (json!(true), json!("key"))
        );
        assert_eq!(s.model().typed(), "");
    }

    /// A tap on the left arrow of a numeric keypad takes the last digit of the entry: the
    /// console says the screen, then `key`, and the screen stays, as the legacy's
    /// `NumericScreen` does (src/gui/screens/input.py:459-460).
    #[test]
    fn a_tap_on_the_left_arrow_takes_the_last_digit() {
        let mut s = session("numeric.account");
        ask(&mut s, r#"{"cmd":"digits","value":"12"}"#);
        assert_eq!(s.model().str_var("account_input"), "12");
        let out = tap_key(&mut s, "\u{F053}");
        assert_eq!(
            out.len(),
            2,
            "a screen and one acknowledgement, for the key"
        );
        assert_eq!(
            (
                out[0]["event"].clone(),
                out[1]["cmd"].clone(),
                out[1]["ok"].clone()
            ),
            (json!("screen"), json!("key"), json!(true))
        );
        assert_eq!(
            (
                s.screen().areas[0].text.as_str(),
                s.model().str_var("account_input").as_str(),
                s.model().state.as_str()
            ),
            ("1", "1", "numeric.account")
        );
    }

    fn tap_switch(s: &mut Session, rank: usize) -> Vec<J> {
        let switch = s.screen().switches[rank].clone();
        let (x, y) = centre(switch.x, switch.y, switch.w, switch.h);
        let mut out = Vec::new();
        s.tap(x, y, &mut out);
        parsed(out)
    }

    #[test]
    fn a_tap_on_a_switch_sends_the_toggle_row_of_its_state() {
        let mut s = session("mnemonic.new");
        assert_eq!(s.screen().switches[0].action, "toggle");
        assert!(!s.screen().switches[0].on);
        let out = tap_switch(&mut s, 0);
        assert!(s.screen().switches[0].on, "the switch turned");
        assert_eq!(s.model().state, "mnemonic.new", "the screen stays");
        assert_eq!(out.len(), 2);
        assert_eq!(
            (out[1]["cmd"].clone(), out[1]["ok"].clone()),
            (json!("click"), json!(true))
        );
        // the row sets the word count to 24, it does not flip back: a second tap leaves it on
        let out = tap_switch(&mut s, 0);
        assert!(s.screen().switches[0].on);
        assert_eq!(out[1]["ok"], true);
    }

    #[test]
    fn a_switch_the_model_has_no_row_for_is_refused_as_its_command_is() {
        // The QR scanner settings toggle through `toggle` rows, which the model has no action for;
        // the simulator's window answers the same way. Recorded for the model's owner.
        let mut s = session("host.settings.qr");
        let switch = s.screen().switches[0].clone();
        assert_eq!(switch.action, "toggle");
        let mut by_command = session("host.settings.qr");
        let (_, commanded) = ask(&mut by_command, r#"{"cmd":"click","text":"toggle"}"#);
        assert_eq!(commanded.len(), 1);
        assert_eq!(commanded[0]["ok"], false);
        assert_eq!(tap_switch(&mut s, 0), commanded);
        assert_eq!(
            s.screen().switches[0].on,
            switch.on,
            "the switch did not turn"
        );
    }

    #[test]
    fn the_way_the_model_keeps_is_bounded() {
        let mut s = session("pin.setup.choose");
        for _ in 0..WAY_KEPT + 20 {
            ask(&mut s, r#"{"cmd":"digits","value":"1"}"#);
        }
        assert_eq!(s.model().trace.len(), WAY_KEPT);
        assert_eq!(s.model().trace.last().unwrap().state, "pin.setup.choose");
    }

    /// The example sign request of the spec, and the answer recorded for it.
    fn example_sign() -> (String, String) {
        let spec = Spec::load();
        let example = &spec.commands["sign"]["example"];
        (
            example["request"].as_str().unwrap().to_string(),
            example["response"].as_str().unwrap().to_string(),
        )
    }

    /// A request that needs no screen is answered on the line: the answer, then the
    /// acknowledgement, and no screen.
    #[test]
    fn a_request_of_the_host_that_needs_no_screen_is_answered_on_the_line() {
        let mut s = session("menu.main");
        let (flow, out) = ask(&mut s, r#"{"cmd":"host","request":"fingerprint"}"#);
        assert_eq!(flow, Flow::Open);
        assert_eq!(out.len(), 2);
        assert_eq!(
            out[0],
            json!({"event": "host", "seq": 0, "result": "73c5da0a"})
        );
        assert_eq!(
            out[1],
            json!({"event": "ack", "cmd": "host", "ok": true, "error": null, "seq": 0})
        );
        assert!(!s.model().in_host_request());
    }

    /// With a confirm label the request is driven to its end, every screen on the way is
    /// sent, and the answer comes before the acknowledgement.
    #[test]
    fn a_request_with_a_confirm_label_is_driven_to_its_end() {
        let mut s = session("menu.main");
        let (request, signed) = example_sign();
        let line = json!({"cmd": "host", "request": request, "confirm": "Confirm"}).to_string();
        let (flow, out) = ask(&mut s, &line);
        assert_eq!(flow, Flow::Open);
        let shown: Vec<&str> = out
            .iter()
            .filter(|e| e["event"] == "screen")
            .map(|e| e["template"].as_str().unwrap())
            .collect();
        assert_eq!(
            shown,
            ["transaction", "menu"],
            "no alert on the way: {out:?}"
        );
        let answer = &out[out.len() - 2];
        assert_eq!(answer["event"], "host");
        assert_eq!(answer["result"], signed);
        let ack = out.last().unwrap();
        assert_eq!(
            (ack["event"].clone(), ack["ok"].clone(), ack["cmd"].clone()),
            (json!("ack"), json!(true), json!("host"))
        );
        assert_eq!(ack["seq"], out[0]["seq"].as_u64().unwrap() + 1);
        assert_eq!(s.model().state, "menu.main");
        assert!(!s.model().in_host_request());
    }

    /// Without a confirm label the request waits for the user: its screen is sent, a tap on
    /// the panel goes on, and the answer comes before the acknowledgement of the tap that
    /// finished it. While it waits, the next request is refused.
    #[test]
    fn a_request_without_a_confirm_label_waits_for_the_user() {
        let mut s = session("menu.main");
        let (flow, out) = ask(
            &mut s,
            r#"{"cmd":"host","request":"sign cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V"}"#,
        );
        assert_eq!(flow, Flow::Open);
        assert_eq!(out.len(), 2);
        assert_eq!(
            (out[0]["event"].clone(), out[0]["template"].clone()),
            (json!("screen"), json!("transaction"))
        );
        assert_eq!(out[1]["event"], "ack");
        let (flow, refused) = ask(&mut s, r#"{"cmd":"host","request":"fingerprint"}"#);
        assert_eq!((flow, refused.len()), (Flow::Open, 1));
        assert_eq!(refused[0]["ok"], false);
        // a finger taps Cancel
        let out = tap_button(&mut s, "Cancel");
        assert_eq!(out.len(), 3, "{out:?}");
        assert_eq!(out[0]["event"], "screen");
        assert_eq!(out[1]["event"], "host");
        assert_eq!(out[1]["result"], "error: User cancelled");
        assert_eq!(out[1]["seq"], out[2]["seq"]);
        assert_eq!(out[2]["event"], "ack");
        assert_eq!(s.model().state, "menu.main");
        // the request is over: the next one is taken
        let (_, out) = ask(&mut s, r#"{"cmd":"host","request":"fingerprint"}"#);
        assert_eq!(out[0]["result"], "73c5da0a");
    }

    /// A request whose screens answer nothing by themselves (the words a host sends are
    /// shown, and confirmed or turned down on the device) is answered all the same when the
    /// user is done, and the line is free for the next one.
    #[test]
    fn a_request_that_only_the_user_decides_is_answered_when_the_user_is_done() {
        let words = "import_mnemonic abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
        let mut s = session("menu.main");
        let (flow, out) = ask(
            &mut s,
            &json!({ "cmd": "host", "request": words }).to_string(),
        );
        assert_eq!(flow, Flow::Open);
        assert_eq!(out.len(), 2);
        assert_eq!(
            (out[0]["event"].clone(), out[0]["template"].clone()),
            (json!("screen"), json!("mnemonic_prompt"))
        );
        assert_eq!(out[1]["event"], "ack");
        let (_, refused) = ask(&mut s, r#"{"cmd":"host","request":"fingerprint"}"#);
        assert_eq!((refused.len(), refused[0]["ok"].clone()), (1, json!(false)));
        let out = tap_button(&mut s, "Cancel");
        assert_eq!(out.len(), 3, "{out:?}");
        assert_eq!(
            out[1],
            json!({"event": "host", "seq": out[2]["seq"], "result": "error: User cancelled"})
        );
        assert_eq!(s.model().state, "menu.main");
        let (_, out) = ask(&mut s, r#"{"cmd":"host","request":"fingerprint"}"#);
        assert_eq!(out[0]["result"], "73c5da0a", "the line is free again");

        // confirmed: the words are the key from now on, and the host hears a success
        let mut s = session("menu.main");
        ask(
            &mut s,
            &json!({ "cmd": "host", "request": words }).to_string(),
        );
        let out = tap_button(&mut s, "Confirm");
        assert_eq!(out.len(), 3, "{out:?}");
        assert_eq!(out[1]["result"], "success");
        assert_eq!(out[2]["ok"], true);
        assert_eq!(s.model().state, "menu.main");
    }

    /// A label the user turns down on the panel is not the device's label.
    #[test]
    fn a_label_turned_down_on_the_panel_is_not_the_label() {
        let mut s = session("menu.main");
        ask(&mut s, r#"{"cmd":"host","request":"setlabel Bar"}"#);
        let out = tap_button(&mut s, "Cancel");
        assert_eq!(out[1]["result"], "error: User cancelled");
        let (_, out) = ask(&mut s, r#"{"cmd":"host","request":"getlabel"}"#);
        assert_eq!(out[0]["result"], "Specter-DIY");
    }

    /// A sign request confirmed on the panel does not show its alert: USB answers with the
    /// PSBT itself, so the screen under the request comes back, with the answer.
    #[test]
    fn a_sign_request_confirmed_on_the_panel_shows_no_alert() {
        let mut s = session("menu.main");
        let (_, signed) = example_sign();
        ask(
            &mut s,
            r#"{"cmd":"host","request":"sign cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V"}"#,
        );
        let out = tap_button(&mut s, "Confirm");
        assert_eq!(out.len(), 3, "{out:?}");
        assert_eq!(out[0]["template"], "menu");
        assert_eq!(out[1]["result"], signed);
        assert_eq!(out[2]["ok"], true);
        assert!(!s.model().in_host_request());
    }

    /// A confirm label no screen of the request offers is refused: the request stays where
    /// it is, waiting for the user.
    #[test]
    fn a_confirm_label_no_screen_offers_is_refused_and_the_request_waits() {
        let mut s = session("menu.main");
        let line = r#"{"cmd":"host","request":"sign cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V","confirm":"Nope"}"#;
        let (flow, out) = ask(&mut s, line);
        assert_eq!(flow, Flow::Open);
        assert_eq!(out[0]["event"], "screen");
        let ack = out.last().unwrap();
        assert_eq!(
            (ack["event"].clone(), ack["ok"].clone(), ack["cmd"].clone()),
            (json!("ack"), json!(false), json!("host"))
        );
        assert!(s.model().in_host_request(), "still waiting for the user");
        let out = tap_button(&mut s, "Cancel");
        assert_eq!(out[1]["result"], "error: User cancelled");
    }

    #[test]
    fn a_pin_command_from_the_harness_is_taken_as_it_is() {
        // on a masked screen a refused click stays refused when it comes over the line:
        // only a finger's tap is read as "submit"
        let mut s = session("pin.setup.choose");
        let (_, out) = ask(&mut s, r#"{"cmd":"click","text":"Next"}"#);
        assert_eq!(out.len(), 1);
        assert_eq!(
            (out[0]["ok"].clone(), out[0]["cmd"].clone()),
            (json!(false), json!("click"))
        );
        let (_, out) = ask(&mut s, r#"{"cmd":"pin","value":"1234"}"#);
        assert_eq!(out.len(), 2);
        assert_eq!(out[1]["ok"], true);
        assert_eq!(s.model().state, "pin.setup.confirm");
    }

    /// A session on the confirmation of a transaction whose review is longer than the
    /// screen holds, as the test of the simulator's window makes one.
    fn review(lines: usize) -> Session {
        let mut vars = BTreeMap::new();
        vars.insert("network".to_string(), Var::Str("regtest".into()));
        vars.insert("inputs summary".to_string(), Var::Str("0.10000000 tBTC\nfrom \"Default\"".into()));
        vars.insert("page lines".to_string(), Var::List((0..lines).map(|at| format!("{at}: 0.10000000 tBTC to")).collect()));
        vars.insert("page2 lines".to_string(), Var::List(Vec::new()));
        let mut s = Session::new(Model::with_clock(Spec::load(), "tx.confirm", vars, Box::new(Ticking(0))));
        s.opening();
        assert!(s.take_screen().is_some(), "the first screen");
        s
    }

    /// The window of the page that is up: its first row, and the last one it can be at.
    fn window(s: &Session) -> (usize, usize) {
        let page = s.screen().pages.first().expect("a page on the screen");
        (page.first, page.last())
    }

    /// How many rows of the page the screen holds.
    fn shown(s: &Session) -> usize {
        s.screen().pages[0].shown
    }

    #[test]
    fn a_slide_command_scrolls_the_page_by_the_rows_it_asks() {
        let mut s = review(60);
        assert_eq!(window(&s), (0, 60 - shown(&s)));
        let (flow, out) = ask(&mut s, r#"{"cmd":"slide","rows":3}"#);
        assert_eq!(flow, Flow::Open);
        assert_eq!(out.len(), 2, "{out:?}");
        assert_eq!(out[0]["event"], "screen", "the screen again");
        assert_eq!(out[0]["seq"], 2);
        assert_eq!(
            out[1],
            json!({"event": "ack", "cmd": "slide", "ok": true, "error": null, "seq": 2, "moved": 3})
        );
        assert_eq!(window(&s).0, 3);
        assert!(s.take_screen().is_some(), "the panel is given the screen again");
        assert!(s.take_screen().is_none(), "once");
        // a slide back goes up the page
        let (_, out) = ask(&mut s, r#"{"cmd":"slide","rows":-1}"#);
        assert_eq!((out[1]["ok"].clone(), out[1]["moved"].clone()), (json!(true), json!(-1)));
        assert_eq!(window(&s).0, 2);
    }

    #[test]
    fn a_slide_stops_at_the_end_of_the_page_and_one_more_is_refused() {
        let mut s = review(60);
        let last = window(&s).1;
        let (_, out) = ask(&mut s, r#"{"cmd":"slide","rows":1000}"#);
        assert_eq!(out[1]["moved"], last as i64, "as far as the last row, and said so");
        assert_eq!(window(&s).0, last);
        assert!(s.take_screen().is_some(), "the panel draws the end of the page");
        let seq = s.seq();
        let (_, out) = ask(&mut s, r#"{"cmd":"slide","rows":1}"#);
        assert_eq!(out.len(), 1, "{out:?}");
        assert_eq!((out[0]["ok"].clone(), out[0]["error"].clone()), (json!(false), json!("the page is at that end")));
        assert_eq!(s.seq(), seq, "the sequence stayed");
        assert!(s.take_screen().is_none(), "nothing new to draw");
        assert_eq!(window(&s).0, last, "the window stayed");
        // and the same at the top
        let (_, out) = ask(&mut s, r#"{"cmd":"slide","rows":-1000}"#);
        assert_eq!(out[1]["moved"], -(last as i64));
        let (_, out) = ask(&mut s, r#"{"cmd":"slide","rows":-1}"#);
        assert_eq!(out[0]["ok"], false);
        assert_eq!(window(&s).0, 0);
    }

    #[test]
    fn nothing_scrolls_on_a_screen_without_a_page_and_nothing_is_clicked() {
        let mut s = session("menu.main");
        s.opening();
        let (_, out) = ask(&mut s, r#"{"cmd":"slide","rows":3}"#);
        assert_eq!(out.len(), 1, "{out:?}");
        assert_eq!(
            out[0],
            json!({"event": "ack", "cmd": "slide", "ok": false, "error": "no page on this screen", "seq": 1})
        );
        assert_eq!(s.model().state, "menu.main", "the slide pressed nothing");
        assert_eq!(s.seq(), 1);
    }

    #[test]
    fn a_slide_without_rows_is_refused_and_leaves_the_page_where_it_is() {
        let mut s = review(60);
        for line in [r#"{"cmd":"slide","rows":0}"#, r#"{"cmd":"slide"}"#] {
            let (_, out) = ask(&mut s, line);
            assert_eq!(out.len(), 1, "{out:?}");
            assert_eq!(out[0]["ok"], false);
            assert_eq!(out[0]["error"], "a slide wants rows: above zero, or below");
        }
        assert_eq!(window(&s).0, 0, "a finger that goes nowhere taps, and this one did not");
        assert_eq!(s.model().state, "tx.confirm");
    }

    #[test]
    fn a_slide_asks_the_host_for_nothing_and_confirms_nothing() {
        let mut s = review(60);
        let last = window(&s).1;
        for rows in [22, 22, -5] {
            let (_, out) = ask(&mut s, &format!(r#"{{"cmd":"slide","rows":{rows}}}"#));
            assert!(out.iter().all(|line| line["event"] != "host"), "{out:?}");
        }
        assert!(!s.model().in_host_request());
        assert!(s.model().host_result.is_none());
        assert_eq!(s.model().state, "tx.confirm", "still on the review");
        assert_eq!(window(&s).0, 44usize.min(last) - 5);
    }

    /// A board whose clock a line steps (`true`), and one whose clock runs on.
    struct SteppedClock(bool);

    impl Board for SteppedClock {
        fn status(&mut self) -> J {
            J::Null
        }

        fn identity(&mut self) -> J {
            J::Null
        }

        fn step_clock(&mut self, _ms: u64) -> bool {
            self.0
        }
    }

    /// Send one line to a session on a board; the lines that come back, parsed.
    fn ask_on(s: &mut Session, board: &mut dyn Board, line: &str) -> Vec<J> {
        let mut out = Vec::new();
        let _ = s.command(line.as_bytes(), &mut out, board);
        parsed(out)
    }

    /// The example sign request of the spec as a code of Text in parts of `len`
    /// characters, and the answer recorded for it.
    fn parts_of(len: usize) -> (Vec<String>, String) {
        let (request, signed) = example_sign();
        let text = request.strip_prefix("sign ").expect("the request of sign");
        let chunks: Vec<&str> = text
            .as_bytes()
            .chunks(len)
            .map(|chunk| std::str::from_utf8(chunk).expect("base64 is ASCII"))
            .collect();
        let parts = chunks
            .iter()
            .enumerate()
            .map(|(at, chunk)| format!("p{}of{} {chunk}", at + 1, chunks.len()))
            .collect();
        (parts, signed)
    }

    /// A frame is taken on the scan screen alone, under either of its two names. There, a
    /// part read leaves the screen and is said on the acknowledgement; a code read whole
    /// shows the review of the request it is; its confirmation shows the alert with the code
    /// of what was signed, which stays up until the user closes it. No `host` event is
    /// sent: the answer goes to the camera.
    #[test]
    fn a_frame_is_taken_on_the_scan_screen_alone_under_either_name() {
        let mut s = session("menu.main");
        s.opening();
        let (parts, signed) = parts_of(24);
        let line = |name: &str, frame: &str| json!({"cmd": name, "frame": frame}).to_string();
        // no scan is open: the acknowledgement alone, under either name
        for name in ["qr", "scan"] {
            let (_, out) = ask(&mut s, &line(name, &parts[0]));
            assert_eq!(out.len(), 1, "{out:?}");
            assert_eq!(out[0], json!({"event": "ack", "cmd": name, "ok": false, "error": "no scan is open: the scanner reads nothing here", "refused": "no scan", "part": 0, "of": 0, "seq": 1}), "{name}");
        }
        assert_eq!(s.seq(), 1, "nothing was shown");

        let (_, out) = ask(&mut s, r#"{"cmd":"click","text":"Scan QR code"}"#);
        assert_eq!(
            (out[0]["template"].clone(), out[0]["title"].clone(), out[0]["popup"].clone()),
            (json!("progress"), json!("Scanning..."), json!(true))
        );
        let n = parts.len();
        assert!(n > 2, "the example in parts: {n}");
        for (at, part) in parts.iter().enumerate().take(n - 1) {
            let name = if at % 2 == 0 { "scan" } else { "qr" };
            let (_, out) = ask(&mut s, &line(name, part));
            assert_eq!(out.len(), 2, "{out:?}");
            assert_eq!((out[0]["event"].clone(), out[0]["template"].clone()), (json!("screen"), json!("progress")));
            assert_eq!(
                out[1],
                json!({"event": "ack", "cmd": name, "ok": true, "error": null, "seq": out[0]["seq"], "part": at + 1, "of": n}),
                "part {}",
                at + 1
            );
        }
        let (_, out) = ask(&mut s, &line("scan", &parts[n - 1]));
        assert_eq!(out.len(), 2, "{out:?}");
        assert_eq!(out[0]["template"], "transaction", "the code is whole: the review");
        assert_eq!(
            out[1],
            json!({"event": "ack", "cmd": "scan", "ok": true, "error": null, "seq": out[0]["seq"], "complete": true})
        );
        assert!(s.model().in_host_request());

        // the scan is over with the code: nothing is read any more
        let (_, out) = ask(&mut s, &line("qr", &parts[0]));
        assert_eq!((out.len(), out[0]["refused"].clone()), (1, json!("no scan")));

        let (_, out) = ask(&mut s, r#"{"cmd":"click","text":"Confirm"}"#);
        assert_eq!(out.len(), 2, "{out:?}");
        assert_eq!(
            (out[0]["template"].clone(), out[0]["title"].clone()),
            (json!("qr_alert"), json!("Transaction is signed!"))
        );
        assert_eq!(out.iter().filter(|l| l["event"] == "host").count(), 0, "the answer goes to the camera");
        assert_eq!(s.model().host_result.as_deref(), Some(signed.as_str()));
        assert!(s.model().has_signed_psbt(), "the alert shows the code of what was signed");
        assert_eq!(s.screen().qrs.len(), 1, "the code is on the screen");

        let (_, out) = ask(&mut s, r#"{"cmd":"click","text":"Close"}"#);
        assert_eq!(out[0]["template"], "menu");
        assert!(!s.model().has_signed_psbt(), "left, the code is nobody's");
        assert_eq!(s.model().host_result.as_deref(), Some(signed.as_str()), "the answer stays what it was");
    }

    /// A frame not taken says why on its acknowledgement, with how far the code was. A
    /// frame that changes nothing (no scan, nothing to read) is the acknowledgement alone,
    /// and the sequence stays. A frame of another code (`conflict`) or read wrong
    /// (`unreadable`), and a frame beyond what a scan takes, end the scan with the alert of
    /// the host, as the legacy's way ends: the alert comes first, the acknowledgement
    /// carries its line, and its OK is the menu.
    #[test]
    fn a_frame_not_taken_says_why_and_ends_the_scan_as_the_host_does() {
        let (parts, _) = parts_of(24);
        let (other, _) = parts_of(40);
        let n = parts.len();
        let line = |frame: &str| json!({"cmd": "scan", "frame": frame}).to_string();

        // nothing changes: the acknowledgement alone, and the sequence stays
        let mut s = session("menu.main");
        s.opening();
        ask(&mut s, r#"{"cmd":"click","text":"Scan QR code"}"#);
        let out = ask(&mut s, &line(" \r\n")).1;
        assert_eq!(out.len(), 1, "{out:?}");
        assert_eq!(
            out[0],
            json!({"event": "ack", "cmd": "scan", "ok": false, "error": "the scanner read nothing", "refused": "empty", "part": 0, "of": 0, "seq": s.seq()})
        );
        assert_eq!(s.model().state, "qr.scan");

        // the scan ends with the alert of the host
        let not_taken = [
            (other[0].clone(), "conflict"),
            (format!("p1of{n} !!!! not a code"), "unreadable"),
            (String::from("UR:CRYPTO-HDKEY/LPADAOCF"), "unreadable"),
            (String::from("hello world"), "conflict"),
            ("x".repeat(specte_model::MAX_FRAME_BYTES + 1), "too long"),
        ];
        for (frame, why) in not_taken {
            let mut s = session("menu.main");
            s.opening();
            ask(&mut s, r#"{"cmd":"click","text":"Scan QR code"}"#);
            ask(&mut s, &line(&parts[0]));
            let seq = s.seq();
            let (_, out) = ask(&mut s, &line(&frame));
            assert_eq!(out.len(), 2, "{why}: {out:?}");
            assert_eq!((out[0]["event"].clone(), out[0]["seq"].clone()), (json!("screen"), json!(seq + 1)));
            let said = &out[1];
            assert_eq!(
                (
                    said["event"].clone(),
                    said["cmd"].clone(),
                    said["ok"].clone(),
                    said["refused"].clone(),
                    said["part"].clone(),
                    said["of"].clone(),
                    said["seq"].clone(),
                ),
                (json!("ack"), json!("scan"), json!(false), json!(why), json!(1), json!(n), json!(seq + 1)),
                "{why}"
            );
            // the acknowledgement carries the line of the alert
            let error = said["error"].as_str().expect("why");
            assert_eq!(out[0]["message"].as_str(), Some(error), "the line of the alert: {why}");
            if why == "too long" {
                assert!(error.starts_with("Something unexpected happened...\n\ntoo long: "), "{error}");
                assert_eq!(out[0]["title"], json!("Error!"));
            }
            assert_eq!(s.model().state, "error", "{why}");
            assert_eq!(s.model().scan_progress(), None, "the scan is over, and its parts with it");
            let (_, out) = ask(&mut s, r#"{"cmd":"click","text":"OK"}"#);
            assert_eq!((out[0]["template"].clone(), out[1]["ok"].clone()), (json!("menu"), json!(true)), "{why}");
        }
    }

    /// A tick steps the clock of a board whose clock a line steps, and sends the screen
    /// again; on any other board it is refused, as it is without a number of milliseconds.
    #[test]
    fn a_tick_steps_the_clock_of_a_board_whose_clock_a_line_steps() {
        let mut s = session("menu.main");
        s.opening();
        let mut board = SteppedClock(true);
        let out = ask_on(&mut s, &mut board, r#"{"cmd":"tick","ms":500}"#);
        assert_eq!(out.len(), 2, "{out:?}");
        assert_eq!((out[0]["event"].clone(), out[0]["seq"].clone()), (json!("screen"), json!(2)));
        assert_eq!(out[1], json!({"event": "ack", "cmd": "tick", "ok": true, "error": null, "seq": 2, "ms": 500}));
        assert!(s.take_screen().is_some(), "the panel draws the screen again");
        for line in [r#"{"cmd":"tick","ms":0}"#, r#"{"cmd":"tick"}"#] {
            let out = ask_on(&mut s, &mut board, line);
            assert_eq!((out.len(), out[0]["ok"].clone()), (1, json!(false)), "{line}");
            assert!(out[0]["error"].as_str().unwrap().contains("above zero"));
        }
        assert_eq!(s.seq(), 2);
        let mut s = session("menu.main");
        let out = ask_on(&mut s, &mut SteppedClock(false), r#"{"cmd":"tick","ms":500}"#);
        assert_eq!((out.len(), out[0]["ok"].clone()), (1, json!(false)));
        assert!(out[0]["error"].as_str().unwrap().contains("not one a line steps"));
        let out = ask(&mut s, r#"{"cmd":"tick","ms":500}"#).1;
        assert_eq!(out[0]["ok"], false, "the board of nothing has no clock to step");
    }

    #[test]
    fn refresh_is_false_on_non_animated_screens() {
        use std::sync::atomic::{AtomicU64, Ordering};
        use std::sync::Arc;

        #[derive(Clone, Default)]
        struct ManualClock(Arc<AtomicU64>);
        impl Clock for ManualClock {
            fn now_ns(&mut self) -> u64 {
                self.0.load(Ordering::SeqCst)
            }
        }

        let clock = ManualClock::default();
        let mut vars = BTreeMap::new();
        vars.insert("network".to_string(), Var::Str("regtest".into()));
        vars.insert("pin_set".to_string(), Var::Bool(false));
        vars.insert("first_boot".to_string(), Var::Bool(true));
        let mut s = Session::new(Model::with_clock(
            Spec::load(),
            "menu.main",
            vars,
            Box::new(clock.clone()),
        ));
        s.opening();
        assert!(s.take_screen().is_some());
        assert!(!s.refresh(), "menu is not animated");
        clock.0.fetch_add(1_500_000_000, Ordering::SeqCst);
        assert!(!s.refresh(), "menu stays false when clock advances");
        assert!(s.take_screen().is_none());

        let (parts, _) = parts_of(24);
        ask(&mut s, r#"{"cmd":"click","text":"Scan QR code"}"#);
        assert!(s.take_screen().is_some());
        clock.0.fetch_add(500_000_000, Ordering::SeqCst);
        assert!(!s.refresh(), "scan screen is not animated");

        for part in &parts {
            ask(&mut s, &json!({"cmd": "qr", "frame": part}).to_string());
            let _ = s.take_screen();
        }
        assert_eq!(s.model().state, "tx.confirm");
        clock.0.fetch_add(1_500_000_000, Ordering::SeqCst);
        assert!(!s.refresh(), "review screen is not animated");
        assert!(s.take_screen().is_none());

        // Recorded example sign answer fits one Text QR frame (total == 1): not animated.
        ask(&mut s, r#"{"cmd":"click","text":"Confirm"}"#);
        assert_eq!(s.model().state, "alert.tx_signed");
        assert!(s.take_screen().is_some());
        assert_eq!(s.model().signed_psbt_frame().expect("single frame").total, 1);
        clock.0.fetch_add(1_500_000_000, Ordering::SeqCst);
        assert!(!s.refresh(), "single-frame code is not animated");
        assert!(!s.animating(), "a code of one frame does not move");
        assert!(s.take_screen().is_none());
    }

    #[test]
    fn refresh_advances_animated_alert_only_when_frame_changes() {
        use std::sync::atomic::{AtomicU64, Ordering};
        use std::sync::Arc;

        #[derive(Clone, Default)]
        struct ManualClock(Arc<AtomicU64>);
        impl Clock for ManualClock {
            fn now_ns(&mut self) -> u64 {
                self.0.load(Ordering::SeqCst)
            }
        }

        let clock = ManualClock::default();
        let mut vars = BTreeMap::new();
        vars.insert("network".to_string(), Var::Str("regtest".into()));
        vars.insert("pin_set".to_string(), Var::Bool(false));
        vars.insert("first_boot".to_string(), Var::Bool(true));
        let mut model = Model::with_clock(
            Spec::load(),
            "alert.tx_signed",
            vars,
            Box::new(clock.clone()),
        );
        // Large enough to require multiple Text QR frames (>858 base64 chars).
        model.set_signed_psbt(vec![0xAB; 700]);
        let mut s = Session::new(model);
        s.opening();
        let seq0 = s.seq();
        assert!(s.take_screen().is_some());
        let f0 = s.model().signed_psbt_frame().expect("frame 0");
        assert!(f0.total > 1);
        assert!(s.animating(), "the panel shows a code that moves with the clock");
        assert_eq!(f0.part, 1);
        let qrs0 = s.screen().qrs.clone();

        assert!(!s.refresh());
        clock.0.fetch_add(499_000_000, Ordering::SeqCst);
        assert!(!s.refresh(), "499 ms has not crossed the 500 ms frame boundary");
        assert!(s.take_screen().is_none());

        clock.0.fetch_add(1_000_000, Ordering::SeqCst);
        assert!(s.refresh(), "500 ms crosses to part 2");
        assert_eq!(s.seq(), seq0, "autonomous refresh does not advance seq");
        assert!(s.take_screen().is_some());
        assert_eq!(s.model().signed_psbt_frame().expect("frame 1").part, 2);
        assert_ne!(s.screen().qrs, qrs0, "panel QR modules changed");
        assert!(!s.refresh(), "same tick does not redraw again");
        assert!(s.take_screen().is_none());

        ask(&mut s, r#"{"cmd":"click","text":"Close"}"#);
        assert!(!s.animating(), "the menu is not a code that moves");
        assert_eq!(s.next_frame_in_ms(), None);
        clock.0.fetch_add(1_000_000_000, Ordering::SeqCst);
        assert!(!s.refresh(), "and nothing asks for a redraw on it");
    }

    #[test]
    fn next_frame_in_ms_tracks_frame_deadline_and_overdue_boundary() {
        use std::sync::atomic::{AtomicU64, Ordering};
        use std::sync::Arc;

        #[derive(Clone, Default)]
        struct ManualClock(Arc<AtomicU64>);
        impl Clock for ManualClock {
            fn now_ns(&mut self) -> u64 {
                self.0.load(Ordering::SeqCst)
            }
        }

        let clock = ManualClock::default();
        let mut vars = BTreeMap::new();
        vars.insert("network".to_string(), Var::Str("regtest".into()));
        vars.insert("pin_set".to_string(), Var::Bool(false));
        vars.insert("first_boot".to_string(), Var::Bool(true));

        let s = Session::new(Model::with_clock(
            Spec::load(),
            "menu.main",
            vars.clone(),
            Box::new(clock.clone()),
        ));
        assert_eq!(s.next_frame_in_ms(), None);

        let mut single = Model::with_clock(
            Spec::load(),
            "alert.tx_signed",
            vars.clone(),
            Box::new(clock.clone()),
        );
        single.set_signed_psbt(vec![0xAB; 200]);
        let s_single = Session::new(single);
        assert!(!s_single.animating());
        assert_eq!(s_single.next_frame_in_ms(), None);

        let mut model = Model::with_clock(
            Spec::load(),
            "alert.tx_signed",
            vars,
            Box::new(clock.clone()),
        );
        model.set_signed_psbt(vec![0xAB; 700]);
        let mut s = Session::new(model);
        s.opening();
        let _ = s.take_screen();

        assert_eq!(s.next_frame_in_ms(), Some(500));
        clock.0.store(123_400_000, Ordering::SeqCst);
        assert_eq!(s.next_frame_in_ms(), Some(377));
        clock.0.store(499_999_999, Ordering::SeqCst);
        assert_eq!(s.next_frame_in_ms(), Some(1));

        // Cross the 500 ms boundary before refresh: overdue -> 0 ms, not 500 ms.
        clock.0.store(500_000_001, Ordering::SeqCst);
        assert_eq!(s.next_frame_in_ms(), Some(0));
        assert!(s.refresh());
        let _ = s.take_screen();
        assert_eq!(s.next_frame_in_ms(), Some(500));

        clock.0.store(750_000_000, Ordering::SeqCst);
        assert_eq!(s.next_frame_in_ms(), Some(250));
    }
}
