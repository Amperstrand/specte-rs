//! Spike control line tests: `!fb`, `!status`, `!identity`, `!reset`, `!wipe`, and unknown lines.

use super::*;
use crate::frame::{Frame, Geometry};
use specte_model::{
    Entry, Erased, FlashKeyStore, KeyStore, MemoryCard, Opened, RandomBytes, Storage, StorageError,
    VectorCrypto,
};
use std::sync::{Arc, Mutex};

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

/// The bytes of the tests of the keystore (`rust/model/tests/keystore.rs`): byte `n` is `n`.
struct FixedSeq(usize);

impl RandomBytes for FixedSeq {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        for b in bytes.iter_mut() {
            *b = (self.0 & 0xff) as u8;
            self.0 += 1;
        }
        true
    }
}

/// A medium whose first erase failed, as the erase of a flash can: the card in memory behind
/// a tape of the erases it is asked for, an error to the first of them, and `Ok` to every
/// one after it.
struct FailedOnce {
    card: MemoryCard,
    erases: Arc<Mutex<Vec<Erased>>>,
}

impl Storage for FailedOnce {
    fn present(&mut self) -> bool {
        self.card.present()
    }

    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        self.card.list()
    }

    fn list_dir(&mut self, path: &str) -> Result<Vec<Entry>, StorageError> {
        self.card.list_dir(path)
    }

    fn exists(&mut self, name: &str) -> Result<bool, StorageError> {
        self.card.exists(name)
    }

    fn read(&mut self, name: &str) -> Result<Vec<u8>, StorageError> {
        self.card.read(name)
    }

    fn write(&mut self, name: &str, data: &[u8]) -> Result<(), StorageError> {
        self.card.write(name, data)
    }

    fn remove(&mut self, name: &str) -> Result<(), StorageError> {
        self.card.remove(name)
    }

    fn erase_media(&mut self, erased: Erased) -> Result<(), StorageError> {
        let mut erases = self.erases.lock().unwrap();
        erases.push(erased);
        if erases.len() > 1 {
            self.card = MemoryCard::new();
            Ok(())
        } else {
            Err(StorageError::Failed(String::from("the erase failed")))
        }
    }
}

/// A device that keeps its keystore at rest on `storage`, under a PIN, and waits for the PIN.
fn waiting_for_the_pin(storage: impl Storage + 'static) -> Session {
    let spec = Spec::load();
    let crypto = Box::new(VectorCrypto::new(&spec));
    let mut keystore = FlashKeyStore::new(storage, FixedSeq(0));
    assert_eq!(keystore.open(), Ok(Opened::Fresh));
    keystore.set_pin("1234").expect("the PIN is set");
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    Session::new(Model::with_keystore(
        spec,
        "boot",
        vars,
        Box::new(Ticking(0)),
        crypto,
        Box::new(MemoryCard::new()),
        Box::new(keystore),
    ))
}

/// S6-b of #338, item 3: what `!wipe` answers when the erase fails. The keystore answers the
/// error of the storage and nothing else is done: no wipe stands for the erase, so no second
/// erase is asked and no volume is made where blank was asked. The acknowledgement says `ok`
/// false and why, keeps `wiping` true as the legacy board answers it, and the device starts
/// over all the same. The medium here answers `Ok` to an erase asked a second time: before,
/// that answer stood for the reset, and the acknowledgement said `ok` true.
#[test]
fn a_wipe_whose_erase_failed_says_ok_false_and_starts_the_device_over_all_the_same() {
    let erases = Arc::new(Mutex::new(Vec::new()));
    let mut s = waiting_for_the_pin(FailedOnce {
        card: MemoryCard::new(),
        erases: erases.clone(),
    });
    assert_eq!(
        s.model().state,
        "pin.enter",
        "a device that waits for its PIN"
    );

    let (flow, out) = ask(&mut s, "!wipe");
    assert_eq!(
        out,
        [json!({
            "event": "ack",
            "cmd": "!wipe",
            "ok": false,
            "error": "keystore storage error: the card failed: the erase failed",
            "seq": 0,
            "wiping": true,
        })],
        "the acknowledgement says ok false and why, and nothing else"
    );
    assert_eq!(flow, Flow::Reset, "the device starts over all the same");
    assert_eq!(
        *erases.lock().unwrap(),
        [Erased::Blank],
        "asked for a blank once: no second erase, so no volume where blank was asked"
    );
}

/// S6-b of #338, item 3: a medium that has no erase (a card in memory, the image of a host)
/// refuses the erase, and the wipe stands for it, as before: the files are taken off, their
/// bytes stay in the medium, and the acknowledgement says `ok` true and nothing of that.
#[test]
fn a_wipe_on_a_medium_without_an_erase_says_ok_true_and_starts_the_device_over() {
    let mut s = waiting_for_the_pin(MemoryCard::new());
    assert_eq!(
        s.model().state,
        "pin.enter",
        "a device that waits for its PIN"
    );

    let (flow, out) = ask(&mut s, "!wipe");
    assert_eq!(
        out,
        [json!({
            "event": "ack",
            "cmd": "!wipe",
            "ok": true,
            "error": null,
            "seq": 0,
            "wiping": true,
        })]
    );
    assert_eq!(flow, Flow::Reset, "the device starts over");
}
