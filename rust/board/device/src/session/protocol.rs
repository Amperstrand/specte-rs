//! The protocol of the session with the harness and the board: a line at a time is a command of the model
//! (a bare value of the legacy protocol included) or a line for the spike's console; a scan, a tick of time, a command
//! to a card and a request of the host go through here.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use serde_json::{json, Value as J};

use crate::board::{Board, CardAsk};
use crate::frame;
use specte_model::input::Key;
use specte_model::{Action, Snapshot};

use super::line::{ack, from_hex, merge, said, to_hex, trim};

use super::{Flow, Session};

impl Session {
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

    /// The spike's control lines.
    fn spike(&mut self, line: &[u8], out: &mut Vec<String>, board: &mut dyn Board) -> Flow {
        let word = line.split(|b| *b == b' ').next().unwrap_or_default();
        match word {
            b"!status" => {
                let snap = self.app.snapshot();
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
                // the factory reset of the legacy board: before the session is let go of, the
                // keystore at rest is asked to take everything off its medium and to erase it
                // (`Model::wipe_keystore`); a device that keeps no keystore has nothing to
                // erase. Either way it answers `wiping` as the legacy board does, so that a
                // fresh start is the same line for both, and it starts over. Where the erase
                // failed, the acknowledgement says `ok` false and why, and the device starts
                // over all the same; a medium that has no erase keeps the bytes of the files
                // it took off, and the acknowledgement does not say so
                let wiped = self.app.wipe_keystore();
                out.push(
                    json!({
                        "event": "ack",
                        "cmd": "!wipe",
                        "ok": wiped.is_ok(),
                        "error": wiped.err().map(|refused| refused.to_string()),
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
            "screen" => Ok(self.app.snapshot()),
            "button" => match Key::from_name(&text("value")) {
                Some(key) => self
                    .app
                    .press(key)
                    .then(|| self.app.snapshot())
                    .ok_or_else(|| "this frontend takes no buttons".to_string()),
                None => Err("`value` is no button of the device".to_string()),
            },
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
        let held = self.app.scan_progress().unwrap_or((0, 0));
        let result = self.app.scan_frame(frame);
        self.forget();
        let mut fields = json!({});
        let mut taken = (true, None);
        if let Some(kind) = self.app.scan_refused() {
            fields["refused"] = json!(kind);
            fields["part"] = json!(held.0);
            fields["of"] = json!(held.1);
            taken = (false, result.as_ref().ok().map(|snap| snap.message.clone()));
        } else {
            match self.app.scan_progress() {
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
                let snap = self.app.snapshot();
                self.said_again(&snap, out);
                let mut fields = json!({ "ms": ms });
                if let Some((part, total)) = self.app.signed_psbt_frame_index() {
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
    /// request needed no screen. A request that waits refuses the next; and a request that
    /// came by another way (the camera's, which waits without `host_open`) makes the model
    /// refuse this one the same moment, with `error: Device is busy` on the line of the
    /// host ([`Model::host_begin`]).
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
            let before = self.app.trace_len();
            // driven by the model's own driver: the screens on the way are what it noted since,
            // and the panel draws the last of them
            if let Err(e) = self.app.host(request, Some(confirm)) {
                refused = Some(e);
            }
            // the alert of a signed request is not among them: USB answers with the PSBT itself
            let way: Vec<Snapshot> = self.app.trace_since(before)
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
        } else if !self.app.takes_host() {
            // the frontend takes no request of a host: it is refused, never answered, and
            // no request is open to finish
            refused = Some("the SeedSigner frontend takes no request of a host".to_string());
            self.host_open = false;
        } else if let Some(snap) = self.app.host_begin(request) {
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
    pub(super) fn finish_host(&mut self, out: &mut Vec<String>) {
        if !self.host_open {
            return;
        }
        let result = self
            .app
            .take_busy_answer()
            .or_else(|| self.app.host_result())
            .or_else(|| (!self.app.in_host_request()).then(|| "success".to_string()));
        if let Some(result) = result {
            self.host_open = false;
            out.push(json!({ "event": "host", "seq": self.seq, "result": result }).to_string());
        }
    }
}
