//! Clock and animated QR tests: `tick`, `refresh`, `animating`, and `next_frame_in_ms`.

use super::*;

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

/// A tick steps the clock of a board whose clock a line steps, and sends the screen
/// again; on any other board it is refused, as it is without a number of milliseconds.
#[test]
fn a_tick_steps_the_clock_of_a_board_whose_clock_a_line_steps() {
    let mut s = session("menu.main");
    s.opening();
    let mut board = SteppedClock(true);
    let out = ask_on(&mut s, &mut board, r#"{"cmd":"tick","ms":500}"#);
    assert_eq!(out.len(), 2, "{out:?}");
    assert_eq!(
        (out[0]["event"].clone(), out[0]["seq"].clone()),
        (json!("screen"), json!(2))
    );
    assert_eq!(
        out[1],
        json!({"event": "ack", "cmd": "tick", "ok": true, "error": null, "seq": 2, "ms": 500})
    );
    assert!(
        s.take_screen().is_some(),
        "the panel draws the screen again"
    );
    for line in [r#"{"cmd":"tick","ms":0}"#, r#"{"cmd":"tick"}"#] {
        let out = ask_on(&mut s, &mut board, line);
        assert_eq!(
            (out.len(), out[0]["ok"].clone()),
            (1, json!(false)),
            "{line}"
        );
        assert!(out[0]["error"].as_str().unwrap().contains("above zero"));
    }
    assert_eq!(s.seq(), 2);
    let mut s = session("menu.main");
    let out = ask_on(
        &mut s,
        &mut SteppedClock(false),
        r#"{"cmd":"tick","ms":500}"#,
    );
    assert_eq!((out.len(), out[0]["ok"].clone()), (1, json!(false)));
    assert!(out[0]["error"]
        .as_str()
        .unwrap()
        .contains("not one a line steps"));
    let out = ask(&mut s, r#"{"cmd":"tick","ms":500}"#).1;
    assert_eq!(
        out[0]["ok"], false,
        "the board of nothing has no clock to step"
    );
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
    assert_eq!(
        s.model().signed_psbt_frame().expect("single frame").total,
        1
    );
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
    assert!(
        s.animating(),
        "the panel shows a code that moves with the clock"
    );
    assert_eq!(f0.part, 1);
    let qrs0 = s.screen().qrs.clone();

    assert!(!s.refresh());
    clock.0.fetch_add(499_000_000, Ordering::SeqCst);
    assert!(
        !s.refresh(),
        "499 ms has not crossed the 500 ms frame boundary"
    );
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
