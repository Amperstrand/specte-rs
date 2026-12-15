//! The firmware's GM65 glue (`specte_device::gm65`) tested on the host against the real
//! `Gm65ScannerAsync` driver, the real multi-baud ladder, and `gm65-scanner`'s virtual
//! module (`gm65_scanner::sim::VirtualGm65`) on its virtual clock.
//!
//! Nothing here mocks the driver or talks to hardware: every scenario drives `bring_up`
//! and `next_news` through `VirtualGm65::host_uart()` and checks both `News` and what
//! `specte_device::Scanner` writes to the console, `!status`, and `!identity`.

#![allow(dead_code)]

mod legacy {
    include!("../../../qr-encode/tests/support/legacy_frames.rs");
}
mod support {
    include!("../../../model/tests/support/commands.rs");
}

use std::time::{Duration as WallDuration, Instant};

use embedded_io_async::{ErrorKind, ErrorType, Read, Write};
use gm65_scanner::driver::BaudSwitch;
use gm65_scanner::protocol::CMD_SAVE;
use gm65_scanner::sim::{self, HostUart, ReplyMode, VirtualClock, VirtualGm65};
use gm65_scanner::{Gm65ScannerAsync, ReadMode, ScanPolicy};
use serde_json::{json, Value as J};
use specte_device::gm65::{bring_up, next_news, News};
use specte_device::{Flow, Scanner, ScannerSaid, Session};
use specte_model::{Clock, Model, Spec, Var, VectorCrypto};
use support::{PIN, WORDS};

/// Virtual milliseconds since `before`.
fn elapsed_ms(before: u64) -> u64 {
    VirtualClock::now().as_millis() - before
}

/// What the console says for a `ScannerSaid` value, via `Scanner::told().said_line()`.
fn console_line(said: ScannerSaid) -> String {
    let mut tracker = Scanner::new();
    tracker.said(said);
    tracker.told().said_line().as_str().to_string()
}

/// Bring up a virtual module through the real glue, returning what it said and the live
/// scanner.
fn bring_up_module(module: &VirtualGm65) -> (ScannerSaid, Option<Gm65ScannerAsync<HostUart>>) {
    sim::run(bring_up(module.host_uart()))
}

/// Wraps `HostUart` to flip `module` into `ReplyMode::Garbage` once `predicate` holds
/// after a write, so the real driver can be observed receiving garbage mid-sequence.
struct GarbageWhen<F> {
    uart: HostUart,
    module: VirtualGm65,
    predicate: F,
    tripped: bool,
}

impl<F: FnMut(&VirtualGm65) -> bool> GarbageWhen<F> {
    fn new(module: &VirtualGm65, predicate: F) -> Self {
        Self {
            uart: module.host_uart(),
            module: module.clone(),
            predicate,
            tripped: false,
        }
    }
}

impl<F> ErrorType for GarbageWhen<F> {
    type Error = ErrorKind;
}

impl<F: FnMut(&VirtualGm65) -> bool> Read for GarbageWhen<F> {
    async fn read(&mut self, buf: &mut [u8]) -> Result<usize, Self::Error> {
        self.uart.read(buf).await
    }
}

impl<F: FnMut(&VirtualGm65) -> bool> Write for GarbageWhen<F> {
    async fn write(&mut self, buf: &[u8]) -> Result<usize, Self::Error> {
        let written = self.uart.write(buf).await?;
        if !self.tripped && (self.predicate)(&self.module) {
            self.module.set_reply_mode(ReplyMode::Garbage);
            self.tripped = true;
        }
        Ok(written)
    }

    async fn flush(&mut self) -> Result<(), Self::Error> {
        self.uart.flush().await
    }
}

impl<F> BaudSwitch for GarbageWhen<F> {
    fn set_baud(&mut self, baud: u32) -> bool {
        self.uart.set_baud(baud)
    }
}

/// Wraps `HostUart` to refuse switching back to 115200, exercising the `UartError` branch
/// of `bring_up`.
struct RefuseBaud115200(HostUart);

impl ErrorType for RefuseBaud115200 {
    type Error = ErrorKind;
}

impl Read for RefuseBaud115200 {
    async fn read(&mut self, buf: &mut [u8]) -> Result<usize, Self::Error> {
        self.0.read(buf).await
    }
}

impl Write for RefuseBaud115200 {
    async fn write(&mut self, buf: &[u8]) -> Result<usize, Self::Error> {
        self.0.write(buf).await
    }

    async fn flush(&mut self) -> Result<(), Self::Error> {
        self.0.flush().await
    }
}

impl BaudSwitch for RefuseBaud115200 {
    fn set_baud(&mut self, baud: u32) -> bool {
        if baud == 115200 {
            return false;
        }
        self.0.set_baud(baud)
    }
}

/// Minimal host clock for the session end-to-end test.
struct Ticking(u64);

impl Clock for Ticking {
    fn now_ns(&mut self) -> u64 {
        self.0 += 1;
        self.0
    }
}

fn ask(session: &mut Session, line: &J) -> Flow {
    let mut out = Vec::new();
    session.command(line.to_string().as_bytes(), &mut out, &mut ())
}

/// A session unlocked on `qr.scan`, ready for frames from the virtual GM65.
fn scanning_session() -> Session {
    let spec = Spec::load();
    let mut vars = std::collections::BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("pin".to_string(), Var::Str(PIN.into()));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let mut session = Session::new(Model::with_crypto(
        spec,
        "boot",
        vars,
        Box::new(Ticking(0)),
        Box::new(VectorCrypto::new(&Spec::load())),
    ));
    ask(&mut session, &json!({"cmd": "pin", "value": PIN}));
    ask(&mut session, &json!({"cmd": "pin", "value": PIN}));
    ask(
        &mut session,
        &json!({"cmd": "click", "text": "Enter recovery phrase"}),
    );
    ask(&mut session, &json!({"cmd": "mnemonic", "value": WORDS}));
    ask(&mut session, &json!({"cmd": "click", "text": "<DONE>"}));
    ask(
        &mut session,
        &json!({"cmd": "click", "text": "Scan QR code"}),
    );
    assert_eq!(session.model().state, "qr.scan");
    session
}

#[test]
fn module_at_115200_is_found_starts_silent_continuous_and_says_reading() {
    let module = VirtualGm65::at_baud(115200);
    let (said, scanner) = bring_up_module(&module);
    assert_eq!(said, ScannerSaid::Reading { model: "GM65" });
    assert!(scanner.is_some());
    assert_eq!(console_line(said), "scanner: GM65, reading");

    let mut tracker = Scanner::new();
    tracker.said(said);
    let told = tracker.told();
    assert!(told.is_reading());
    assert_eq!(told.status_json()["reading"], json!(true));
    assert_eq!(told.status_json()["model"], json!("GM65"));
    assert_eq!(told.status_json()["error"], J::Null);

    assert!(module.host_bauds().is_empty());
    assert_eq!(module.baud(), 115200);
    assert!(module.engine_on());
    assert_eq!(module.settings(), ScanPolicy::SilentContinuous.settings());
    assert_eq!(module.settings().read_mode, ReadMode::Continuous);
}

#[test]
fn module_at_factory_9600_is_found_by_ladder_and_says_reading() {
    let module = VirtualGm65::at_baud(9600);
    let (said, scanner) = bring_up_module(&module);
    assert_eq!(said, ScannerSaid::Reading { model: "GM65" });
    assert_eq!(console_line(said), "scanner: GM65, reading");
    assert_eq!(module.host_bauds(), [9600, 115200]);
    assert_eq!(module.baud(), 115200);
    assert!(module.engine_on());

    let mut scanner = scanner.expect("scanner ready after ladder");
    assert!(module.scan(b"from-9600"));
    assert_eq!(
        sim::run(next_news(&mut scanner)),
        News::Frame(b"from-9600".to_vec())
    );
}

#[test]
fn module_at_m3y_57600_is_found_by_ladder_and_says_reading() {
    // Pins what the firmware and crate say today: the ladder tries 57600 (the M3Y retain
    // rate), and `gm65-scanner` reports every responding module as `ScannerModel::Gm65`.
    let module = VirtualGm65::at_baud(57600);
    let (said, scanner) = bring_up_module(&module);
    assert_eq!(said, ScannerSaid::Reading { model: "GM65" });
    assert_eq!(console_line(said), "scanner: GM65, reading");
    assert_eq!(module.host_bauds(), [9600, 57600, 115200]);
    assert_eq!(module.baud(), 115200);
    assert!(module.engine_on());

    let mut scanner = scanner.expect("scanner ready after ladder");
    assert!(module.scan(b"from-57600"));
    assert_eq!(
        sim::run(next_news(&mut scanner)),
        News::Frame(b"from-57600".to_vec())
    );
}

#[test]
fn absent_module_is_said_absent_in_6300ms_virtual_time() {
    let module = VirtualGm65::absent();
    let before = VirtualClock::now().as_millis();
    let started = Instant::now();
    let (said, scanner) = bring_up_module(&module);
    let virtual_ms = elapsed_ms(before);

    assert_eq!(said, ScannerSaid::Absent);
    assert!(scanner.is_none());
    assert_eq!(
        console_line(said),
        "scanner: absent (nothing answered where the scanner would be)"
    );
    let mut tracker = Scanner::new();
    tracker.said(said);
    assert!(!tracker.told().is_reading());
    assert_eq!(tracker.told().status_json()["error"], J::Null);

    // Three bauds (115200, 9600, 57600); each init does two 50 ms drains plus a 2,000 ms
    // command timeout = 3 * 2,100 ms = 6,300 ms (6,800 ms with the firmware's 500 ms
    // settle, versus the board README's unmeasured "about seven seconds").
    assert_eq!(virtual_ms, 6_300);
    assert!(started.elapsed() < WallDuration::from_secs(5));
    assert_eq!(module.host_bauds(), [9600, 57600, 115200]);
    assert_eq!(module.host_baud(), 115200);
}

#[test]
fn module_answering_garbage_after_probe_is_said_not_reading_in_bounded_virtual_time() {
    let module = VirtualGm65::at_baud(115200);
    // Honest on the initial probe so the driver detects the module, then garbage on the
    // configuration reads that follow.
    let uart = GarbageWhen::new(&module, |m| m.host_frames().len() == 1);
    let before = VirtualClock::now().as_millis();
    let started = Instant::now();
    let (said, scanner) = sim::run(bring_up(uart));
    let virtual_ms = elapsed_ms(before);

    assert_eq!(
        said,
        ScannerSaid::DidNotAnswer("the module did not take its settings")
    );
    assert!(scanner.is_none());
    assert_eq!(
        console_line(said),
        "scanner: not reading (the module did not take its settings)"
    );
    let mut tracker = Scanner::new();
    tracker.said(said);
    assert!(!tracker.told().is_reading());
    assert_eq!(
        tracker.told().status_json()["error"],
        json!("the module did not take its settings")
    );

    // Initial probe (two 50 ms drains) + three ReadSerialOutput retries (one 50 ms drain
    // each; garbage replies immediately) = 250 ms virtual time.
    assert_eq!(virtual_ms, 250);
    assert!(started.elapsed() < WallDuration::from_secs(5));
}

#[test]
fn module_answering_garbage_during_start_scanning_is_said_not_reading_in_bounded_virtual_time() {
    let module = VirtualGm65::at_baud(115200);
    // Let init finish through CMD_SAVE, then reply with garbage when `bring_up` calls
    // `start_scanning(ScanPolicy::SilentContinuous)`.
    let uart = GarbageWhen::new(&module, |m| {
        m.host_frames().iter().any(|f| f.command == CMD_SAVE)
    });
    let before = VirtualClock::now().as_millis();
    let started = Instant::now();
    let (said, scanner) = sim::run(bring_up(uart));
    let virtual_ms = elapsed_ms(before);

    assert_eq!(
        said,
        ScannerSaid::DidNotAnswer("the module did not take its settings")
    );
    assert!(scanner.is_none());
    assert_eq!(
        console_line(said),
        "scanner: not reading (the module did not take its settings)"
    );
    assert!(virtual_ms < 2_000, "unexpected virtual_ms: {virtual_ms}");
    assert!(started.elapsed() < WallDuration::from_secs(5));
}

#[test]
fn module_answering_garbage_from_first_byte_is_reported_absent_in_bounded_virtual_time() {
    // Pins what the real crate does: `Gm65ScannerAsync::send_command` turns an invalid
    // response into `None`, so the probe step reports `ScannerError::NotDetected` rather
    // than `ScannerError::InvalidResponse`, and `bring_up` reports `ScannerSaid::Absent`.
    let module = VirtualGm65::at_baud(115200);
    module.set_reply_mode(ReplyMode::Garbage);
    let before = VirtualClock::now().as_millis();
    let started = Instant::now();
    let (said, scanner) = bring_up_module(&module);
    let virtual_ms = elapsed_ms(before);

    assert_eq!(said, ScannerSaid::Absent);
    assert!(scanner.is_none());
    assert_eq!(
        console_line(said),
        "scanner: absent (nothing answered where the scanner would be)"
    );
    // 100 ms at 115200 (garbage answers at once) + 2,100 ms at 9600 + 2,100 ms at 57600.
    assert_eq!(virtual_ms, 4_300);
    assert!(started.elapsed() < WallDuration::from_secs(5));
    assert_eq!(module.host_bauds(), [9600, 57600, 115200]);
}

#[test]
fn baud_switch_failure_when_returning_to_115200_is_said_not_reading() {
    let module = VirtualGm65::at_baud(9600);
    let (said, scanner) = sim::run(bring_up(RefuseBaud115200(module.host_uart())));
    assert_eq!(said, ScannerSaid::DidNotAnswer("an error of the UART"));
    assert!(scanner.is_none());
    assert_eq!(
        console_line(said),
        "scanner: not reading (an error of the UART)"
    );
}

#[test]
fn codes_read_whole_come_out_as_frames_without_eol_and_back_to_back() {
    let module = VirtualGm65::at_baud(115200);
    let (said, scanner) = bring_up_module(&module);
    assert_eq!(said, ScannerSaid::Reading { model: "GM65" });
    let mut scanner = scanner.expect("scanner ready");

    assert!(module.scan(b"urn:bitcoin:single-code"));
    assert_eq!(
        sim::run(next_news(&mut scanner)),
        News::Frame(b"urn:bitcoin:single-code".to_vec())
    );

    // Two codes back to back on the wire, each terminated with CRLF by the module.
    assert!(module.scan(b"first-back-to-back"));
    assert!(module.scan(b"second-back-to-back"));
    assert_eq!(
        sim::run(next_news(&mut scanner)),
        News::Frame(b"first-back-to-back".to_vec())
    );
    assert_eq!(
        sim::run(next_news(&mut scanner)),
        News::Frame(b"second-back-to-back".to_vec())
    );
}

#[test]
fn oversized_code_of_2300_bytes_emits_too_long_once_and_next_code_reads_on_same_scanner() {
    let module = VirtualGm65::at_baud(115200);
    let (said, scanner) = bring_up_module(&module);
    assert_eq!(said, ScannerSaid::Reading { model: "GM65" });
    let mut scanner = scanner.expect("scanner ready");

    let oversized = vec![b'X'; 2_300];
    assert!(oversized.len() > gm65_scanner::buffer::MAX_SCAN_SIZE);
    assert!(module.scan(&oversized));
    assert!(module.scan(legacy::TEXT.as_bytes()));

    let first = sim::run(next_news(&mut scanner));
    assert_eq!(first, News::TooLong);
    assert_eq!(scanner.overflows(), 1);

    // Same reader (never recreated): the rest of the oversized code is drained and the
    // second code arrives whole.
    let second = sim::run(next_news(&mut scanner));
    assert_eq!(second, News::Frame(legacy::TEXT.as_bytes().to_vec()));
    assert_eq!(scanner.overflows(), 1);

    // Wiring both news items into `Scanner` + `Session` as `main.rs` does: the scan stays
    // open across `News::TooLong`, and the following frame completes the scan.
    let mut tracker = Scanner::new();
    tracker.said(said);
    let mut session = scanning_session();
    let mut out = Vec::new();
    match first {
        News::TooLong => tracker.too_long(&mut out),
        other => panic!("expected TooLong, got {other:?}"),
    }
    assert_eq!(out, [r#"{"event":"scanner","lost":"too long"}"#]);
    assert_eq!(session.model().state, "qr.scan");
    out.clear();

    match second {
        News::Frame(frame) => {
            assert!(tracker.read(&mut session, &frame, &mut out));
        }
        other => panic!("expected Frame, got {other:?}"),
    }
    assert_eq!(session.model().state, "tx.confirm");
    assert_eq!(tracker.told().too_long, 1);
    assert_eq!(tracker.told().handed, 1);
}

#[test]
fn uart_error_emits_uart_error_and_next_code_is_read_after_it() {
    let module = VirtualGm65::at_baud(115200);
    let (said, scanner) = bring_up_module(&module);
    assert_eq!(said, ScannerSaid::Reading { model: "GM65" });
    let mut scanner = scanner.expect("scanner ready");

    module.inject_read_error(ErrorKind::Other);
    assert_eq!(sim::run(next_news(&mut scanner)), News::UartError);
    assert_eq!(scanner.overflows(), 0);

    assert!(module.scan(b"recovered-after-uart-error"));
    assert_eq!(
        sim::run(next_news(&mut scanner)),
        News::Frame(b"recovered-after-uart-error".to_vec())
    );
    assert_eq!(scanner.overflows(), 0);
}

#[test]
fn module_sees_bauds_in_the_order_of_the_ladder() {
    let at_115200 = VirtualGm65::at_baud(115200);
    let (said, _) = bring_up_module(&at_115200);
    assert_eq!(said, ScannerSaid::Reading { model: "GM65" });
    assert!(at_115200.host_bauds().is_empty());

    let at_9600 = VirtualGm65::at_baud(9600);
    let (said, _) = bring_up_module(&at_9600);
    assert_eq!(said, ScannerSaid::Reading { model: "GM65" });
    assert_eq!(at_9600.host_bauds(), [9600, 115200]);

    let at_57600 = VirtualGm65::at_baud(57600);
    let (said, _) = bring_up_module(&at_57600);
    assert_eq!(said, ScannerSaid::Reading { model: "GM65" });
    assert_eq!(at_57600.host_bauds(), [9600, 57600, 115200]);

    let absent = VirtualGm65::absent();
    let (said, _) = bring_up_module(&absent);
    assert_eq!(said, ScannerSaid::Absent);
    assert_eq!(absent.host_bauds(), [9600, 57600, 115200]);
    assert_eq!(absent.host_baud(), 115200);
}
