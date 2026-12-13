use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;
use std::collections::BTreeMap;
use std::hint::black_box;
use std::sync::atomic::Ordering;
use std::sync::Arc;
use std::time::Instant;

use specte_device::Session;
use specte_model::{Action, Clock, Model, Spec, Var};

mod legacy {
    #![allow(dead_code)]
    include!("../../../qr-encode/tests/support/legacy_frames.rs");
}

struct CountingAlloc;

thread_local! {
    static COUNTING: Cell<bool> = const { Cell::new(false) };
    static ALLOCS: Cell<usize> = const { Cell::new(0) };
}

fn note_alloc() {
    let _ = COUNTING.try_with(|active| {
        if active.get() {
            let _ = ALLOCS.try_with(|n| n.set(n.get() + 1));
        }
    });
}

unsafe impl GlobalAlloc for CountingAlloc {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        note_alloc();
        unsafe { System.alloc(layout) }
    }

    unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
        note_alloc();
        unsafe { System.alloc_zeroed(layout) }
    }

    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, new_size: usize) -> *mut u8 {
        note_alloc();
        unsafe { System.realloc(ptr, layout, new_size) }
    }

    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        unsafe { System.dealloc(ptr, layout) }
    }
}

#[global_allocator]
static ALLOCATOR: CountingAlloc = CountingAlloc;

#[derive(Clone, Default)]
struct ManualClock(Arc<std::sync::atomic::AtomicU64>);

impl Clock for ManualClock {
    fn now_ns(&mut self) -> u64 {
        self.0.load(Ordering::SeqCst)
    }
}

fn unhex(text: &str) -> Vec<u8> {
    text.as_bytes()
        .chunks(2)
        .map(|pair| u8::from_str_radix(std::str::from_utf8(pair).expect("utf8"), 16).expect("hex"))
        .collect()
}

fn session_for(format_entry: &str, payload: Vec<u8>) -> (Session, ManualClock) {
    let clock = ManualClock::default();
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    vars.insert("payload".to_string(), Var::Str(legacy::TEXT.to_string()));
    let mut model = Model::with_clock(
        Spec::load(),
        "prompt.sd_saved",
        vars,
        Box::new(clock.clone()),
    );
    model.set_signed_psbt(payload);
    assert_eq!(
        model
            .act(&Action::Click("Confirm".into()))
            .expect("menu")
            .state,
        "menu.sd_qr_format"
    );
    assert_eq!(
        model
            .act(&Action::Click(format_entry.into()))
            .expect("alert")
            .state,
        "alert.tx_signed"
    );
    let mut session = Session::new(model);
    session.opening();
    assert!(session.take_screen().is_some());
    (session, clock)
}

fn animated_session(format_entry: &str) -> (Session, ManualClock) {
    let (session, clock) = session_for(format_entry, unhex(legacy::LONG_PSBT_HEX));
    assert!(session.animating());
    (session, clock)
}

fn count_allocs<R>(f: impl FnOnce() -> R) -> (R, usize) {
    ALLOCS.with(|n| n.set(0));
    COUNTING.with(|active| active.set(true));
    let result = f();
    COUNTING.with(|active| active.set(false));
    let allocs = ALLOCS.with(Cell::get);
    (result, allocs)
}

#[test]
fn refresh_between_frames_makes_zero_allocations_and_allocates_on_redraw() {
    let mut failures = Vec::new();
    for format_entry in ["Text", "Legacy BCUR", "Crypto-psbt"] {
        let (mut session, clock) = animated_session(format_entry);
        assert!(!session.refresh());

        let (elapsed, unchanged_allocs) = count_allocs(|| {
            let start = Instant::now();
            for _ in 0..100 {
                assert!(!black_box(session.refresh()));
            }
            start.elapsed()
        });

        let total_ns = elapsed.as_nanos();
        eprintln!(
            "refresh_unchanged format={format_entry} calls=100 allocs={unchanged_allocs} total_ns={total_ns} ns_per_call={:.1}",
            total_ns as f64 / 100.0
        );

        assert!(session.take_screen().is_none());

        clock.0.fetch_add(500_000_000, Ordering::SeqCst);
        let (changed, redraw_allocs) = count_allocs(|| session.refresh());
        eprintln!("refresh_changed format={format_entry} changed={changed} allocs={redraw_allocs}");
        assert!(changed, "{format_entry}: crossing 500 ms must redraw");
        assert!(
            redraw_allocs > 0,
            "{format_entry}: redrawing a new frame must build widgets and allocate"
        );
        assert!(session.take_screen().is_some());

        let (still_same, after_redraw_allocs) = count_allocs(|| {
            let mut any = false;
            for _ in 0..100 {
                any |= black_box(session.refresh());
            }
            any
        });
        assert!(!still_same);

        if unchanged_allocs != 0 || after_redraw_allocs != 0 {
            failures.push(format!(
                "{format_entry}: unchanged_allocs={unchanged_allocs}, after_redraw_allocs={after_redraw_allocs}"
            ));
        }
    }
    assert!(
        failures.is_empty(),
        "refresh allocated when the frame had not moved: {}",
        failures.join("; ")
    );
}

#[test]
fn refresh_on_single_frame_code_makes_zero_allocations() {
    for (format_entry, hex) in [
        ("Text", legacy::TEXT_PSBT_HEX),
        ("Legacy BCUR", legacy::BCUR_PSBT_HEX),
    ] {
        let (mut session, clock) = session_for(format_entry, unhex(hex));
        assert!(!session.animating());
        let (any_change, allocs) = count_allocs(|| {
            let mut changed = false;
            for _ in 0..100 {
                changed |= black_box(session.refresh());
            }
            changed
        });
        assert!(
            !any_change,
            "{format_entry}: single-frame code must not redraw"
        );
        assert_eq!(
            allocs, 0,
            "{format_entry}: single-frame refresh allocated {allocs} times"
        );
        clock.0.fetch_add(1_500_000_000, Ordering::SeqCst);
        let (changed_later, allocs_later) = count_allocs(|| session.refresh());
        assert!(!changed_later);
        assert_eq!(allocs_later, 0);
    }
}
