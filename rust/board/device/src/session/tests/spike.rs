//! Spike control line tests: `!fb`, `!status`, `!identity`, `!reset`, `!wipe`, and unknown lines.

use super::*;
use crate::frame::{Frame, Geometry};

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
