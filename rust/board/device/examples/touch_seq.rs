//! The side of the port in a differential run of TOUCH (SPECTER-DIFF-FUZZ, specte-rs#442
//! c8249448863; amperstrand-ops#761): one JSON case per line in, one answer per line out.
//!
//! A case is a sequence of real pointer readings, each given to [`Session::touch`] — the seam
//! the board's loop and the framebuffer window feed ([`pointer`], `examples/window.rs`) — against
//! a device booted fresh for the case, with what the device says of its screen after every
//! event, and the panel read empty right after that, as the board's loop reads it after it
//! answers the console (`observe`). Nothing is injected as an action or as text: a key is reached by its place on the
//! screen, through the same `touch` a finger gets. A `console` event (a line the host or the
//! console sends) is marked as such in the trace, so a comparison never counts a case that used
//! one as touchscreen parity.
//!
//!     (cd rust/board && CARGO_TARGET_DIR=../../build/cargo-target cargo build -p specte-device --example touch_seq)
//!     tools/differential/orchestrator.py run --kinds touch_seq --touch-driver <that binary> …
//!
//! The case:
//!
//!     {"id": …, "cmd": "touch_seq", "v": 1,
//!      "boot": {"state": "input.passphrase", "vars": {"network": "regtest", "pin_set": false},
//!               "wallet": "vector", "clock_ns": 0},
//!      "events": [
//!        {"t": "poll"}                                          the panel read, no finger
//!        {"t": "down", "x": 120, "y": 200}                     a reading with a finger
//!        {"t": "down", "key": "5", "at": "center"}             the same, by a key's place
//!        {"t": "down", "button": "Back", "at": "tl"}           … by a button's place
//!        {"t": "move", "x": 130, "y": 205}                     a reading, the finger moved
//!        {"t": "up"}                                            the finger lifted
//!        {"t": "clock", "ns": 450000000}                        the clock moves (settle, hold)
//!        {"t": "host", "line": "…"}                            a request of the host arrives
//!        {"t": "console", "line": "…"}                         a line of the console — marked
//!        {"t": "reset"}                                         the device boots again
//!      ]}
//!
//! `at` is where in the control: `center` (the default), a corner (`tl`, `tr`, `bl`, `br`), a
//! corner one pixel inside (`in-tl`, …) or one outside (`out-*`) — the bounds, hit as a finger
//! would. A key or a button the screen does not hold is `unresolved` in the trace and no reading
//! is made: it is an observation, not an error. `index` takes the n-th of one name.
//!
//! The answer: `{"v": 1, "trace": […]}`, one entry per event and one for the boot: the event as
//! taken, the pointer event `touch` returned, the screen event the console hears (`{"cmd":
//! "screen"}`), what the screen holds — buttons with their `enabled`, the names of its keys
//! sorted (the order of a shuffled pad is secret by design and is never said), each text area's
//! masking, length and a fingerprint of its text (never the text) — and the lines the device said.
//! A case the driver cannot take is `{"unreachable": "…"}`; a boot it cannot build says why.
//! `boot.wallet` is `vector`: the real wallet on the loopback is not wired here yet and is
//! `driver-gap: wallet` until it is.
//!
//! The clock is the case's (`clock_ns` at boot, moved by `clock` events): settle and hold are
//! the device's own constants, read through its own clock.

use std::cell::RefCell;
use std::collections::BTreeMap;
use std::io::{self, BufRead, Write};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;

use serde_json::{json, Value as J};
use specte_device::pointer::{Pointer, Sample, Slide, Phase, MOVE_PX};
use specte_device::{Board, Session};
use specte_model::{Clock, Model, Spec, Var, VectorCrypto};

struct SharedClock(Arc<AtomicU64>);

impl Clock for SharedClock {
    fn now_ns(&mut self) -> u64 {
        self.0.load(Ordering::SeqCst)
    }
}

struct LoopbackBoard;

impl Board for LoopbackBoard {
    fn status(&mut self) -> J {
        json!({ "sd": false })
    }

    fn identity(&mut self) -> J {
        json!({ "board": "loopback", "wallet": false, "crypto": "vector" })
    }
}

struct Device {
    session: Session,
    pointer: Pointer,
    slide: Slide,
    board: LoopbackBoard,
    out: Vec<String>,
}

fn var_of(value: &J) -> Var {
    match value {
        J::Bool(b) => Var::Bool(*b),
        J::Number(n) => Var::Int(n.as_i64().unwrap_or(0)),
        other => Var::Str(other.as_str().unwrap_or_default().to_string()),
    }
}

fn boot(spec: Spec, boot: &J, clock: Arc<AtomicU64>) -> Result<Device, String> {
    let Some(state) = boot["state"].as_str() else {
        return Err("boot.state: the screen the device starts on".into());
    };
    match boot["wallet"].as_str().unwrap_or("vector") {
        "vector" => {}
        other => return Err(format!("driver-gap: wallet {other:?} is not wired to the loopback here")),
    }
    let mut vars = BTreeMap::new();
    if let Some(given) = boot["vars"].as_object() {
        for (name, value) in given {
            vars.insert(name.clone(), var_of(value));
        }
    }
    let crypto = VectorCrypto::new(&spec);
    let model = Model::with_crypto(spec, state, vars, Box::new(SharedClock(clock)), Box::new(crypto));
    Ok(Device {
        session: Session::new(model),
        pointer: Pointer::new(MOVE_PX),
        slide: Slide::new(),
        board: LoopbackBoard,
        out: Vec::new(),
    })
}

/// A point in a control, by `at`: the center, a corner, a corner one pixel in or out of it.
fn point_in(rect: (i64, i64, i64, i64), at: &str) -> (i32, i32) {
    let (x, y, w, h) = rect;
    let (x, y, w, h) = (x as i32, y as i32, w as i32, h as i32);
    let (dx, dy) = match at {
        "tl" => (0, 0),
        "tr" => (w, 0),
        "bl" => (0, h),
        "br" => (w, h),
        "in-tl" => (1, 1),
        "in-tr" => (w - 1, 1),
        "in-bl" => (1, h - 1),
        "in-br" => (w - 1, h - 1),
        "out-tl" => (-1, -1),
        "out-tr" => (w + 1, -1),
        "out-bl" => (-1, h + 1),
        "out-br" => (w + 1, h + 1),
        _ => (w / 2, h / 2),
    };
    (x + dx, y + dy)
}

/// The reading an event names: a raw point, or the place of a key or a button on the screen the
/// device holds. `Err` says a name the screen does not hold.
fn reading_of(device: &Device, event: &J) -> Result<Option<(i32, i32)>, String> {
    if let (Some(x), Some(y)) = (event["x"].as_i64(), event["y"].as_i64()) {
        return Ok(Some((x as i32, y as i32)));
    }
    let at = event["at"].as_str().unwrap_or("center");
    let screen = device.session.screen();
    let index = event["index"].as_u64().unwrap_or(0) as usize;
    if let Some(name) = event["key"].as_str() {
        let found = screen.keys.iter().filter(|k| k.key == name).nth(index);
        return found
            .map(|k| Some(point_in((k.x, k.y, k.w, k.h), at)))
            .ok_or_else(|| format!("key {name:?}"));
    }
    if let Some(name) = event["button"].as_str() {
        let found = screen.buttons.iter().filter(|b| b.text == name).nth(index);
        return found
            .map(|b| Some(point_in((b.x, b.y, b.w, b.h), at)))
            .ok_or_else(|| format!("button {name:?}"));
    }
    Ok(None)
}

/// FNV-1a of a text: a fingerprint that says whether two areas hold the same text without
/// holding the text. Not a digest, and not meant to be one.
fn fingerprint(text: &str) -> String {
    let mut hash: u64 = 0xcbf29ce484222325;
    for byte in text.bytes() {
        hash ^= u64::from(byte);
        hash = hash.wrapping_mul(0x100000001b3);
    }
    format!("{hash:016x}")
}

/// What the screen holds, as a comparison reads it: the order of a shuffled pad is never said.
fn widgets_of(screen: &specte_model::ScreenWidgets) -> J {
    let mut keys: Vec<&str> = screen.keys.iter().map(|k| k.key.as_str()).collect();
    keys.sort_unstable();
    keys.dedup();
    json!({
        "template": screen.template,
        "buttons": screen.buttons.iter().map(|b| json!({"text": b.text, "enabled": b.enabled})).collect::<Vec<_>>(),
        "keys": keys,
        "areas": screen.areas.iter().map(|a| json!({
            "masked": a.masked,
            "len": a.text.chars().count(),
            "print": fingerprint(&a.text),
        })).collect::<Vec<_>>(),
    })
}

/// The rectangles of the controls the device hit-tests, in the device's own pixels:
/// `[x, y, w, h, name]` by kind. Said apart from the trace (`geometry` of the answer): the
/// generator draws raw points from it, and a comparison never reads it.
fn geometry_of(screen: &specte_model::ScreenWidgets) -> J {
    json!({
        "keys": screen.keys.iter().map(|k| json!([k.x, k.y, k.w, k.h, k.key])).collect::<Vec<_>>(),
        "buttons": screen.buttons.iter().map(|b| json!([b.x, b.y, b.w, b.h, b.text])).collect::<Vec<_>>(),
        "areas": screen.areas.iter().map(|a| json!([a.x, a.y, a.w, a.h, a.masked])).collect::<Vec<_>>(),
    })
}

fn pointer_event_of(event: Option<specte_device::pointer::PointerEvent>) -> J {
    match event {
        None => J::Null,
        Some(e) => json!({
            "phase": match e.phase { Phase::Down => "down", Phase::Move => "move", Phase::Up => "up" },
            "x": e.x, "y": e.y, "tap": e.tap,
        }),
    }
}

/// The lines the device said, as the JSON they are (a line that is not JSON is said as it is).
fn said_of(out: &[String]) -> Vec<J> {
    out.iter().map(|line| serde_json::from_str(line).unwrap_or_else(|_| J::String(line.clone()))).collect()
}

/// What the device says after one event. The screen event is asked of the console (`{"cmd":
/// "screen"}`) only while no finger is down: that query re-tells the screen, and a screen told
/// again is a new screen to the device (`shown` moves `screen_no`), so a lift after it is no
/// tap — a press polled between its down and its up never lands (measured 2026-12-31: a tier
/// that polled after every event never tapped once). While the finger is down the step carries
/// the screen event of the last query, and `screen_queried` says which it is. What the screen
/// holds is read directly (`Session::screen`), after every event, with nothing re-told.
///
/// After the query the panel is read once more, empty: the loop of the board reads it right
/// after it answers the console, and `shown` arms the device's stale-press rule (`finger_unread`,
/// `Session::touch`, #515) until a reading finds no finger. Without that reading the executor's
/// own query refused every first press of the tier — a poll, a press and its lift never tapped
/// (measured 2026-12-31: diag2-1, the control, ten digits of the PIN pad and not one entered;
/// plants-1b: the directed delete case never reached the delete key and the masked pad never
/// held two different digits, so two plants survived a tier that had not exercised them). The
/// reading is the board's, not a tap: with no finger down it makes no event and says nothing.
fn observe(device: &mut Device, step: usize, event: J, pointer_event: Option<specte_device::pointer::PointerEvent>, finger_down: bool, last_screen: &mut J) -> J {
    let mut said = Vec::new();
    let queried = !finger_down;
    if queried {
        let _ = device.session.command(br#"{"cmd":"screen"}"#, &mut said, &mut device.board);
        if let Some(found) = said.iter().filter_map(|line| serde_json::from_str::<J>(line).ok()).find(|e| e["event"] == "screen") {
            *last_screen = found;
        }
        // One empty reading after the query: the board's own next loop iteration (no finger is
        // down — `queried` — so it is no lift). Measured without it, 2026-12-31, HP job
        // toracle-7: 3 taps in 261 lifts where the legacy oracle made 134 in 193, and 58 of 74
        // "divergences" were digits the port never typed.
        let _ = device.session.touch(&mut device.pointer, &mut device.slide, None, &mut device.out);
    }
    let entry = json!({
        "step": step,
        "event": event,
        "pointer": pointer_event_of(pointer_event),
        "screen_queried": queried,
        "screen": last_screen.clone(),
        "widgets": widgets_of(device.session.screen()),
        "said": said_of(&device.out),
    });
    device.out.clear();
    entry
}

fn run_case(case: &J) -> J {
    let boot_json = &case["boot"];
    let clock = Arc::new(AtomicU64::new(boot_json["clock_ns"].as_u64().unwrap_or(0)));
    let mut device = match boot(Spec::load(), boot_json, clock.clone()) {
        Ok(device) => device,
        Err(why) => return json!({ "unreachable": why }),
    };
    let mut trace = Vec::new();
    let geometry = geometry_of(device.session.screen());
    let mut last_screen = J::Null;
    trace.push(observe(&mut device, 0, json!({ "t": "boot", "state": boot_json["state"], "wallet": boot_json["wallet"] }), None, false, &mut last_screen));
    let Some(events) = case["events"].as_array() else {
        return json!({ "unreachable": "events: a list" });
    };
    let mut finger_down = false;
    for (index, event) in events.iter().enumerate() {
        let step = index + 1;
        let mut taken = event.clone();
        let kind = event["t"].as_str().unwrap_or("");
        let pointer_event = match kind {
            "reset" => {
                device = match boot(Spec::load(), boot_json, clock.clone()) {
                    Ok(device) => device,
                    Err(why) => return json!({ "unreachable": why, "at_step": step }),
                };
                last_screen = J::Null;
                // the device booted again: its pointer is new and holds no finger, whatever the
                // one before held. Kept down, it left the reset's own step unqueried and
                // `screen: null` (toracle-7) — and that was also the one path by which a tap
                // ever landed before the reading above existed (plants-1b: every landed tap had
                // `seq: 1`, no query before it)
                finger_down = false;
                None
            }
            "clock" => {
                clock.fetch_add(event["ns"].as_u64().unwrap_or(0), Ordering::SeqCst);
                None
            }
            "host" | "console" => {
                let line = event["line"].as_str().unwrap_or("");
                let _ = device.session.command(line.as_bytes(), &mut device.out, &mut device.board);
                None
            }
            "down" | "move" => match reading_of(&device, event) {
                Err(what) => {
                    taken["unresolved"] = J::String(what);
                    None
                }
                Ok(None) => return json!({ "unreachable": format!("event {kind:?} names no point") }),
                Ok(Some((x, y))) => {
                    taken["x"] = json!(x);
                    taken["y"] = json!(y);
                    device.session.touch(&mut device.pointer, &mut device.slide, Some(Sample { x, y }), &mut device.out)
                }
            },
            "up" | "poll" => device.session.touch(&mut device.pointer, &mut device.slide, None, &mut device.out),
            other => return json!({ "unreachable": format!("unknown event {other:?}"), "at_step": step }),
        };
        if let Some(event) = pointer_event {
            finger_down = event.phase == Phase::Down || (event.phase == Phase::Move && finger_down);
        }
        trace.push(observe(&mut device, step, taken, pointer_event, finger_down, &mut last_screen));
    }
    let injected = events.iter().any(|e| e["t"] == "console");
    json!({ "v": 1, "events": events.len(), "console_injected": injected, "geometry": geometry, "trace": trace })
}

thread_local! {
    /// what the last panic said: an answer says it, a run never keeps a panic to itself
    static PANIC: RefCell<String> = const { RefCell::new(String::new()) };
}

fn main() {
    std::panic::set_hook(Box::new(|info| {
        let payload = info.payload();
        let text = payload.downcast_ref::<&str>().map(|s| s.to_string())
            .or_else(|| payload.downcast_ref::<String>().cloned())
            .unwrap_or_else(|| "a panic with no message".to_string());
        PANIC.with(|held| *held.borrow_mut() = format!("{} ({})", text,
            info.location().map(|l| format!("{}:{}", l.file(), l.line())).unwrap_or_default()));
    }));
    let stdin = io::stdin();
    let mut out = io::BufWriter::new(io::stdout().lock());
    for line in stdin.lock().lines() {
        let line = line.unwrap_or_default();
        if line.trim().is_empty() {
            continue;
        }
        let case: J = match serde_json::from_str(&line) {
            Ok(case) => case,
            Err(why) => {
                let _ = writeln!(out, "{}", json!({ "id": J::Null, "answer": { "unreachable": format!("not JSON: {why}") } }));
                continue;
            }
        };
        let id = case["id"].clone();
        let answer = match case["cmd"].as_str() {
            Some("hello") => json!({ "commands": ["touch_seq"], "v": 1, "seam": "Session::touch" }),
            Some("touch_seq") => std::panic::catch_unwind(|| run_case(&case))
                .unwrap_or_else(|_| json!({ "panic": PANIC.with(|held| held.borrow().clone()) })),
            _ => json!({ "unreachable": "unknown command" }),
        };
        let _ = writeln!(out, "{}", json!({ "id": id, "answer": answer }));
        let _ = out.flush();
    }
}
