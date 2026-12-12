use alloc::format;
use core::fmt::{self, Write as _};

use serde_json::{json, Value as J};

use crate::lines::LineBuf;

pub const BLOCK_BYTES: usize = 512;
pub const ACQUIRE_TIMEOUT_US: u64 = 3_000_000;
pub const IO_TIMEOUT_US: u64 = 2_000_000;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum DriverError {
    Timeout,
    SoftwareTimeout,
    UnsupportedCardVersion,
    UnsupportedCardType,
    UnsupportedVoltage,
    Crc,
    NoCard,
    BusWidth,
    BadClock,
    SignalingSwitchFailed,
    Underrun,
    StBitErr,
}

impl fmt::Display for DriverError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            DriverError::Timeout => "sdmmc hardware timeout",
            DriverError::SoftwareTimeout => "sdmmc software timeout",
            DriverError::UnsupportedCardVersion => "unsupported card version",
            DriverError::UnsupportedCardType => "unsupported card type",
            DriverError::UnsupportedVoltage => "unsupported voltage",
            DriverError::Crc => "sdmmc crc error",
            DriverError::NoCard => "no card",
            DriverError::BusWidth => "unsupported bus width",
            DriverError::BadClock => "bad sdmmc clock",
            DriverError::SignalingSwitchFailed => "signaling switch failed",
            DriverError::Underrun => "sdmmc underrun",
            DriverError::StBitErr => "sdmmc start bit error",
        })
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SlotError {
    Absent,
    NotAcquired,
    BadBlockLength,
    OutOfRange,
    Timeout,
    Driver(DriverError),
}

impl fmt::Display for SlotError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            SlotError::Absent => f.write_str("no card in slot"),
            SlotError::NotAcquired => f.write_str("card not acquired"),
            SlotError::BadBlockLength => f.write_str("block length is not 512 bytes"),
            SlotError::OutOfRange => f.write_str("block index out of range"),
            SlotError::Timeout => f.write_str("slot request timed out"),
            SlotError::Driver(err) => fmt::Display::fmt(err, f),
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Request {
    Acquire,
    Release,
    Read { block: u32 },
    Write { block: u32 },
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reply {
    Acquired { blocks: u64 },
    Ok,
    ReadOk,
    Err(SlotError),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Job {
    pub id: u32,
    pub request: Request,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Phase {
    Idle,
    Pending { id: u32, request: Request },
    Running { id: u32, abandoned: bool },
    Done { id: u32, reply: Reply },
}

pub struct Mailbox {
    next_id: u32,
    phase: Phase,
    buffer: [u8; BLOCK_BYTES],
}

impl Mailbox {
    pub const fn new() -> Self {
        Self {
            next_id: 0,
            phase: Phase::Idle,
            buffer: [0u8; BLOCK_BYTES],
        }
    }

    pub fn is_idle(&self) -> bool {
        matches!(self.phase, Phase::Idle)
    }

    pub fn submit(&mut self, request: Request, write_data: Option<&[u8]>) -> Option<u32> {
        if !matches!(self.phase, Phase::Idle) {
            return None;
        }
        if let Some(bytes) = write_data {
            if bytes.len() != BLOCK_BYTES {
                return None;
            }
            self.buffer.copy_from_slice(bytes);
        }
        let mut id = self.next_id.wrapping_add(1);
        if id == 0 {
            id = 1;
        }
        self.next_id = id;
        self.phase = Phase::Pending { id, request };
        Some(id)
    }

    pub fn take(&mut self, write_out: &mut [u8; BLOCK_BYTES]) -> Option<Job> {
        let Phase::Pending { id, request } = self.phase else {
            return None;
        };
        if matches!(request, Request::Write { .. }) {
            write_out.copy_from_slice(&self.buffer);
        }
        self.phase = Phase::Running {
            id,
            abandoned: false,
        };
        Some(Job { id, request })
    }

    pub fn complete(
        &mut self,
        id: u32,
        reply: Reply,
        read_data: Option<&[u8; BLOCK_BYTES]>,
    ) -> bool {
        let Phase::Running { id: cur, abandoned } = self.phase else {
            return false;
        };
        if cur != id {
            return false;
        }
        if abandoned {
            self.phase = Phase::Idle;
            return true;
        }
        if matches!(reply, Reply::ReadOk) {
            if let Some(bytes) = read_data {
                self.buffer.copy_from_slice(bytes);
            }
        }
        self.phase = Phase::Done { id, reply };
        true
    }

    pub fn poll_reply(&mut self, id: u32, read_out: Option<&mut [u8]>) -> Option<Reply> {
        let Phase::Done { id: cur, reply } = self.phase else {
            return None;
        };
        if cur != id {
            return None;
        }
        if matches!(reply, Reply::ReadOk) {
            if let Some(into) = read_out {
                into.copy_from_slice(&self.buffer);
            }
        }
        self.phase = Phase::Idle;
        Some(reply)
    }

    pub fn cancel_or_abandon(&mut self, id: u32, read_out: Option<&mut [u8]>) -> Option<Reply> {
        match self.phase {
            Phase::Done { id: cur, .. } if cur == id => self.poll_reply(id, read_out),
            Phase::Pending { id: cur, .. } if cur == id => {
                self.phase = Phase::Idle;
                None
            }
            Phase::Running { id: cur, .. } if cur == id => {
                self.phase = Phase::Running {
                    id: cur,
                    abandoned: true,
                };
                None
            }
            _ => None,
        }
    }
}

impl Default for Mailbox {
    fn default() -> Self {
        Self::new()
    }
}

pub trait Shared {
    fn with<R>(&self, f: impl FnOnce(&mut Mailbox) -> R) -> R;
}

pub trait Host {
    fn present(&self) -> bool;
    fn now_us(&self) -> u64;
    fn wake_worker(&self);
    fn wait(&self);
}

pub struct Worker<S> {
    shared: S,
}

impl<S: Shared> Worker<S> {
    pub const fn new(shared: S) -> Self {
        Self { shared }
    }

    pub fn take(&self, write_out: &mut [u8; BLOCK_BYTES]) -> Option<Job> {
        self.shared.with(|m| m.take(write_out))
    }

    pub fn finish(&self, id: u32, reply: Reply, read_data: Option<&[u8; BLOCK_BYTES]>) -> bool {
        self.shared.with(|m| m.complete(id, reply, read_data))
    }
}

pub struct Client<S, H> {
    shared: S,
    host: H,
    acquire_timeout_us: u64,
    io_timeout_us: u64,
    blocks: Option<u64>,
}

impl<S: Shared, H: Host> Client<S, H> {
    pub fn new(shared: S, host: H) -> Self {
        Self {
            shared,
            host,
            acquire_timeout_us: ACQUIRE_TIMEOUT_US,
            io_timeout_us: IO_TIMEOUT_US,
            blocks: None,
        }
    }

    pub fn with_timeouts(mut self, acquire_timeout_us: u64, io_timeout_us: u64) -> Self {
        self.acquire_timeout_us = acquire_timeout_us;
        self.io_timeout_us = io_timeout_us;
        self
    }

    pub fn present(&self) -> bool {
        self.host.present()
    }

    pub fn blocks(&self) -> Result<u64, SlotError> {
        if !self.host.present() {
            return Err(SlotError::Absent);
        }
        self.blocks.ok_or(SlotError::NotAcquired)
    }

    pub fn acquire(&mut self) -> Result<u64, SlotError> {
        if !self.host.present() {
            self.blocks = None;
            return Err(SlotError::Absent);
        }
        match self.exchange(Request::Acquire, None, None, self.acquire_timeout_us)? {
            Reply::Acquired { blocks } => {
                self.blocks = Some(blocks);
                Ok(blocks)
            }
            Reply::Err(err) => {
                self.blocks = None;
                Err(err)
            }
            _ => {
                self.blocks = None;
                Err(SlotError::NotAcquired)
            }
        }
    }

    pub fn release(&mut self) {
        self.blocks = None;
        let _ = self.exchange(Request::Release, None, None, self.io_timeout_us);
    }

    pub fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), SlotError> {
        if !self.host.present() {
            return Err(SlotError::Absent);
        }
        if into.len() != BLOCK_BYTES {
            return Err(SlotError::BadBlockLength);
        }
        let block = u32::try_from(block).map_err(|_| SlotError::OutOfRange)?;
        match self.exchange(Request::Read { block }, None, Some(into), self.io_timeout_us)? {
            Reply::ReadOk => Ok(()),
            Reply::Err(err) => Err(err),
            _ => Err(SlotError::NotAcquired),
        }
    }

    pub fn write(&mut self, block: u64, from: &[u8]) -> Result<(), SlotError> {
        if !self.host.present() {
            return Err(SlotError::Absent);
        }
        if from.len() != BLOCK_BYTES {
            return Err(SlotError::BadBlockLength);
        }
        let block = u32::try_from(block).map_err(|_| SlotError::OutOfRange)?;
        match self.exchange(Request::Write { block }, Some(from), None, self.io_timeout_us)? {
            Reply::Ok => Ok(()),
            Reply::Err(err) => Err(err),
            _ => Err(SlotError::NotAcquired),
        }
    }

    fn exchange(
        &mut self,
        request: Request,
        write_data: Option<&[u8]>,
        mut read_out: Option<&mut [u8]>,
        timeout_us: u64,
    ) -> Result<Reply, SlotError> {
        let start = self.host.now_us();
        let id = loop {
            if let Some(id) = self.shared.with(|m| m.submit(request, write_data)) {
                break id;
            }
            if self.host.now_us().wrapping_sub(start) >= timeout_us {
                return Err(SlotError::Timeout);
            }
            self.host.wait();
        };
        self.host.wake_worker();
        loop {
            if let Some(reply) = self
                .shared
                .with(|m| m.poll_reply(id, read_out.as_deref_mut()))
            {
                return Ok(reply);
            }
            if self.host.now_us().wrapping_sub(start) >= timeout_us {
                if let Some(reply) = self
                    .shared
                    .with(|m| m.cancel_or_abandon(id, read_out.as_deref_mut()))
                {
                    return Ok(reply);
                }
                return Err(SlotError::Timeout);
            }
            self.host.wait();
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CardSaid {
    Ready { blocks: u64 },
    Absent,
    DidNotAnswer(SlotError),
}

impl CardSaid {
    pub fn probe<S: Shared, H: Host>(client: &mut Client<S, H>) -> Self {
        if !client.present() {
            return CardSaid::Absent;
        }
        match client.acquire() {
            Ok(blocks) => {
                client.release();
                CardSaid::Ready { blocks }
            }
            Err(SlotError::Absent) => CardSaid::Absent,
            Err(err) => {
                client.release();
                CardSaid::DidNotAnswer(err)
            }
        }
    }

    pub fn is_ready(&self) -> bool {
        matches!(self, CardSaid::Ready { .. })
    }

    pub fn status_sd(&self, live_present: bool) -> bool {
        self.is_ready() && live_present
    }

    pub fn identity_json(&self) -> J {
        match *self {
            CardSaid::Ready { blocks } => json!({
                "sd": true,
                "card": {
                    "slot": "sdmmc",
                    "blocks": blocks,
                },
            }),
            CardSaid::Absent => json!({
                "sd": false,
                "card": "absent",
            }),
            CardSaid::DidNotAnswer(err) => json!({
                "sd": false,
                "card": {
                    "error": format!("{err}"),
                },
            }),
        }
    }

    pub fn boot_line(&self) -> LineBuf<128> {
        let mut line = LineBuf::<128>::new();
        match *self {
            CardSaid::Ready { blocks } => {
                let bytes = blocks.saturating_mul(BLOCK_BYTES as u64);
                let _ = write!(
                    line,
                    "card: sdmmc 4-bit, {blocks} blocks ({bytes} bytes)"
                );
            }
            CardSaid::Absent => {
                let _ = write!(line, "card: absent");
            }
            CardSaid::DidNotAnswer(err) => {
                let _ = write!(line, "card: absent ({err})");
            }
        }
        line
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use alloc::boxed::Box;
    use alloc::collections::BTreeMap;
    use alloc::string::{String, ToString};
    use alloc::vec::Vec;
    use core::cell::{Cell, RefCell};
    use std::rc::Rc;
    use std::sync::{Arc, Condvar, Mutex};
    use std::thread;

    use specte_model::{Clock, Model, Spec, Var, VectorCrypto};

    use crate::frame::Frame;
    use crate::session::{Board, Session};

    #[derive(Clone)]
    struct LocalShared(Rc<RefCell<Mailbox>>);

    impl LocalShared {
        fn new() -> Self {
            Self(Rc::new(RefCell::new(Mailbox::new())))
        }
    }

    impl Shared for LocalShared {
        fn with<R>(&self, f: impl FnOnce(&mut Mailbox) -> R) -> R {
            f(&mut self.0.borrow_mut())
        }
    }

    struct ScriptedHost {
        present: Rc<Cell<bool>>,
        now_us: Rc<Cell<u64>>,
        step_us: u64,
        wakes: Rc<Cell<u32>>,
        on_wake: RefCell<Box<dyn FnMut()>>,
        on_wait: RefCell<Box<dyn FnMut()>>,
    }

    impl ScriptedHost {
        fn new(present: bool, step_us: u64) -> Self {
            Self {
                present: Rc::new(Cell::new(present)),
                now_us: Rc::new(Cell::new(0)),
                step_us,
                wakes: Rc::new(Cell::new(0)),
                on_wake: RefCell::new(Box::new(|| {})),
                on_wait: RefCell::new(Box::new(|| {})),
            }
        }

        fn with_on_wake(self, f: impl FnMut() + 'static) -> Self {
            *self.on_wake.borrow_mut() = Box::new(f);
            self
        }

        fn with_on_wait(self, f: impl FnMut() + 'static) -> Self {
            *self.on_wait.borrow_mut() = Box::new(f);
            self
        }
    }

    impl Host for ScriptedHost {
        fn present(&self) -> bool {
            self.present.get()
        }

        fn now_us(&self) -> u64 {
            self.now_us.get()
        }

        fn wake_worker(&self) {
            self.wakes.set(self.wakes.get() + 1);
            (self.on_wake.borrow_mut())();
        }

        fn wait(&self) {
            self.now_us.set(self.now_us.get() + self.step_us);
            (self.on_wait.borrow_mut())();
        }
    }

    #[test]
    fn request_is_answered_across_handshake() {
        let shared = LocalShared::new();
        let worker = Worker::new(shared.clone());
        let seen = Rc::new(RefCell::new(Vec::<(u32, Request)>::new()));
        let seen_w = seen.clone();
        let disk = Rc::new(RefCell::new(BTreeMap::<u32, [u8; BLOCK_BYTES]>::new()));
        let disk_w = disk.clone();

        let host = ScriptedHost::new(true, 100).with_on_wake(move || {
            let mut wbuf = [0u8; BLOCK_BYTES];
            if let Some(job) = worker.take(&mut wbuf) {
                seen_w.borrow_mut().push((job.id, job.request));
                match job.request {
                    Request::Acquire => {
                        assert!(worker.finish(job.id, Reply::Acquired { blocks: 1024 }, None));
                    }
                    Request::Release => {
                        assert!(worker.finish(job.id, Reply::Ok, None));
                    }
                    Request::Write { block } => {
                        disk_w.borrow_mut().insert(block, wbuf);
                        assert!(worker.finish(job.id, Reply::Ok, None));
                    }
                    Request::Read { block } => {
                        let rbuf = disk_w
                            .borrow()
                            .get(&block)
                            .copied()
                            .unwrap_or([0u8; BLOCK_BYTES]);
                        assert!(worker.finish(job.id, Reply::ReadOk, Some(&rbuf)));
                    }
                }
            }
        });

        let mut client = Client::new(shared, host).with_timeouts(10_000, 10_000);
        assert_eq!(client.acquire(), Ok(1024));
        assert_eq!(client.blocks(), Ok(1024));

        let payload = [0xA5u8; BLOCK_BYTES];
        assert_eq!(client.write(7, &payload), Ok(()));

        let mut got = [0u8; BLOCK_BYTES];
        assert_eq!(client.read(7, &mut got), Ok(()));
        assert_eq!(got, payload);

        client.release();
        assert_eq!(client.blocks(), Err(SlotError::NotAcquired));
        assert_eq!(
            *seen.borrow(),
            alloc::vec![
                (1, Request::Acquire),
                (2, Request::Write { block: 7 }),
                (3, Request::Read { block: 7 }),
                (4, Request::Release),
            ]
        );
    }

    #[test]
    fn unanswered_request_times_out_and_cancels_cleanly() {
        let shared = LocalShared::new();
        let worker = Worker::new(shared.clone());
        let host = ScriptedHost::new(true, 250);
        let wakes = host.wakes.clone();

        let mut client = Client::new(shared.clone(), host).with_timeouts(1_000, 1_000);
        assert_eq!(client.acquire(), Err(SlotError::Timeout));
        assert_eq!(wakes.get(), 1);
        assert!(shared.with(|m| m.is_idle()));
        let mut wbuf = [0u8; BLOCK_BYTES];
        assert_eq!(worker.take(&mut wbuf), None);
    }

    #[test]
    fn running_request_that_times_out_discards_late_reply_and_does_not_answer_next_call() {
        let shared = LocalShared::new();
        let worker = Worker::new(shared.clone());
        let worker_wait = Worker::new(shared.clone());
        let in_flight = Rc::new(Cell::new(Option::<u32>::None));
        let in_flight_wake = in_flight.clone();
        let in_flight_wait = in_flight.clone();
        let wait_ticks = Rc::new(Cell::new(0u32));
        let wait_ticks_cb = wait_ticks.clone();

        let host = ScriptedHost::new(true, 500)
            .with_on_wake(move || {
                let mut wbuf = [0u8; BLOCK_BYTES];
                if let Some(job) = worker.take(&mut wbuf) {
                    if job.id == 1 {
                        in_flight_wake.set(Some(job.id));
                    } else {
                        let rbuf = [0x5Au8; BLOCK_BYTES];
                        assert!(worker.finish(job.id, Reply::ReadOk, Some(&rbuf)));
                    }
                }
            })
            .with_on_wait(move || {
                let ticks = wait_ticks_cb.get() + 1;
                wait_ticks_cb.set(ticks);
                if ticks == 3 {
                    if let Some(stale_id) = in_flight_wait.take() {
                        let stale_buf = [0xEEu8; BLOCK_BYTES];
                        assert!(worker_wait.finish(stale_id, Reply::ReadOk, Some(&stale_buf)));
                    }
                }
            });

        let mut client = Client::new(shared.clone(), host).with_timeouts(1_000, 1_000);
        let mut first = [0u8; BLOCK_BYTES];
        assert_eq!(client.read(0, &mut first), Err(SlotError::Timeout));
        assert_eq!(first, [0u8; BLOCK_BYTES]);

        let mut second = [0u8; BLOCK_BYTES];
        assert_eq!(client.read(1, &mut second), Ok(()));
        assert_eq!(second, [0x5Au8; BLOCK_BYTES]);
        assert!(shared.with(|m| m.is_idle()));
    }

    #[test]
    fn driver_error_propagates_and_failed_write_never_reports_ok() {
        let shared = LocalShared::new();
        let worker = Worker::new(shared.clone());
        let host = ScriptedHost::new(true, 100).with_on_wake(move || {
            let mut wbuf = [0u8; BLOCK_BYTES];
            if let Some(job) = worker.take(&mut wbuf) {
                let err = match job.request {
                    Request::Acquire => DriverError::UnsupportedCardVersion,
                    Request::Read { .. } => DriverError::Crc,
                    Request::Write { .. } => DriverError::Timeout,
                    Request::Release => {
                        worker.finish(job.id, Reply::Ok, None);
                        return;
                    }
                };
                worker.finish(job.id, Reply::Err(SlotError::Driver(err)), None);
            }
        });

        let mut client = Client::new(shared, host).with_timeouts(5_000, 5_000);
        assert_eq!(
            client.acquire(),
            Err(SlotError::Driver(DriverError::UnsupportedCardVersion))
        );
        let mut into = [0u8; BLOCK_BYTES];
        assert_eq!(
            client.read(0, &mut into),
            Err(SlotError::Driver(DriverError::Crc))
        );
        let from = [0x11u8; BLOCK_BYTES];
        assert_eq!(
            client.write(0, &from),
            Err(SlotError::Driver(DriverError::Timeout))
        );
    }

    #[test]
    fn no_card_answers_before_any_request() {
        let shared = LocalShared::new();
        let worker = Worker::new(shared.clone());
        let mut wbuf = [0u8; BLOCK_BYTES];
        assert_eq!(worker.take(&mut wbuf), None);
        assert!(!worker.finish(1, Reply::Acquired { blocks: 10 }, None));

        let host = ScriptedHost::new(false, 100);
        let wakes = host.wakes.clone();
        let mut client = Client::new(shared, host);

        assert!(!client.present());
        assert_eq!(client.acquire(), Err(SlotError::Absent));
        let mut buf = [0u8; BLOCK_BYTES];
        assert_eq!(client.read(0, &mut buf), Err(SlotError::Absent));
        assert_eq!(client.write(0, &buf), Err(SlotError::Absent));
        assert_eq!(client.blocks(), Err(SlotError::Absent));
        assert_eq!(CardSaid::probe(&mut client), CardSaid::Absent);
        assert_eq!(wakes.get(), 0);
        assert_eq!(worker.take(&mut wbuf), None);
    }

    #[test]
    fn two_calls_produce_two_distinct_requests() {
        let shared = LocalShared::new();
        let worker = Worker::new(shared.clone());
        let seen_ids = Rc::new(RefCell::new(Vec::<u32>::new()));
        let seen_ids_w = seen_ids.clone();

        let host = ScriptedHost::new(true, 100).with_on_wake(move || {
            let mut wbuf = [0u8; BLOCK_BYTES];
            if let Some(job) = worker.take(&mut wbuf) {
                seen_ids_w.borrow_mut().push(job.id);
                let byte = job.id as u8;
                let rbuf = [byte; BLOCK_BYTES];
                worker.finish(job.id, Reply::ReadOk, Some(&rbuf));
            }
        });

        let mut client = Client::new(shared, host);
        let mut a = [0u8; BLOCK_BYTES];
        let mut b = [0u8; BLOCK_BYTES];
        assert_eq!(client.read(3, &mut a), Ok(()));
        assert_eq!(client.read(3, &mut b), Ok(()));
        assert_eq!(*seen_ids.borrow(), alloc::vec![1, 2]);
        assert_eq!(a, [1u8; BLOCK_BYTES]);
        assert_eq!(b, [2u8; BLOCK_BYTES]);
    }

    #[test]
    fn concurrent_thread_acts_as_interrupt_worker() {
        #[derive(Clone)]
        struct MtShared {
            mailbox: Arc<Mutex<Mailbox>>,
            req_cv: Arc<(Mutex<bool>, Condvar)>,
            done_cv: Arc<(Mutex<bool>, Condvar)>,
        }

        impl Shared for MtShared {
            fn with<R>(&self, f: impl FnOnce(&mut Mailbox) -> R) -> R {
                let mut guard = self.mailbox.lock().unwrap();
                f(&mut guard)
            }
        }

        struct MtHost {
            shared: MtShared,
            started: std::time::Instant,
        }

        impl Host for MtHost {
            fn present(&self) -> bool {
                true
            }

            fn now_us(&self) -> u64 {
                self.started.elapsed().as_micros() as u64
            }

            fn wake_worker(&self) {
                let (lock, cv) = &*self.shared.req_cv;
                *lock.lock().unwrap() = true;
                cv.notify_one();
            }

            fn wait(&self) {
                let (lock, cv) = &*self.shared.done_cv;
                let guard = lock.lock().unwrap();
                let _ = cv
                    .wait_timeout(guard, std::time::Duration::from_millis(5))
                    .unwrap();
            }
        }

        let shared = MtShared {
            mailbox: Arc::new(Mutex::new(Mailbox::new())),
            req_cv: Arc::new((Mutex::new(false), Condvar::new())),
            done_cv: Arc::new((Mutex::new(false), Condvar::new())),
        };
        let worker_shared = shared.clone();
        let stop = Arc::new(Mutex::new(false));
        let stop_w = stop.clone();

        let handle = thread::spawn(move || {
            let worker = Worker::new(worker_shared.clone());
            let mut stored = [0u8; BLOCK_BYTES];
            loop {
                {
                    let (lock, cv) = &*worker_shared.req_cv;
                    let mut flag = lock.lock().unwrap();
                    while !*flag && !*stop_w.lock().unwrap() {
                        flag = cv.wait(flag).unwrap();
                    }
                    *flag = false;
                }
                let mut wbuf = [0u8; BLOCK_BYTES];
                while let Some(job) = worker.take(&mut wbuf) {
                    match job.request {
                        Request::Acquire => {
                            worker.finish(job.id, Reply::Acquired { blocks: 64 }, None);
                        }
                        Request::Write { .. } => {
                            stored = wbuf;
                            worker.finish(job.id, Reply::Ok, None);
                        }
                        Request::Read { .. } => {
                            worker.finish(job.id, Reply::ReadOk, Some(&stored));
                        }
                        Request::Release => {
                            worker.finish(job.id, Reply::Ok, None);
                        }
                    }
                    let (lock, cv) = &*worker_shared.done_cv;
                    *lock.lock().unwrap() = true;
                    cv.notify_one();
                }
                if *stop_w.lock().unwrap() {
                    break;
                }
            }
        });

        let host = MtHost {
            shared: shared.clone(),
            started: std::time::Instant::now(),
        };
        let mut client = Client::new(shared.clone(), host).with_timeouts(2_000_000, 2_000_000);
        assert_eq!(client.acquire(), Ok(64));
        let mut pat = [0u8; BLOCK_BYTES];
        for (i, b) in pat.iter_mut().enumerate() {
            *b = (i % 251) as u8;
        }
        assert_eq!(client.write(2, &pat), Ok(()));
        let mut back = [0u8; BLOCK_BYTES];
        assert_eq!(client.read(2, &mut back), Ok(()));
        assert_eq!(back, pat);
        client.release();

        *stop.lock().unwrap() = true;
        let (lock, cv) = &*shared.req_cv;
        *lock.lock().unwrap() = true;
        cv.notify_one();
        handle.join().unwrap();
    }

    struct DummyClock;
    impl Clock for DummyClock {
        fn now_ns(&mut self) -> u64 {
            0
        }
    }

    struct TestBoard {
        card: CardSaid,
        live_present: bool,
    }

    impl Board for TestBoard {
        fn status(&mut self) -> J {
            json!({
                "sd": self.card.status_sd(self.live_present),
            })
        }

        fn identity(&mut self) -> J {
            let mut event = json!({
                "board": "test",
                "sd": self.card.is_ready(),
            });
            if let (J::Object(event), J::Object(card)) = (&mut event, self.card.identity_json()) {
                event.extend(card);
            }
            event
        }

        fn framebuffer(&mut self) -> Result<Frame<'_>, String> {
            Err("none".to_string())
        }

        fn now_ms(&mut self) -> u64 {
            0
        }
    }

    fn session_status_and_identity(card: CardSaid, live_present: bool) -> (J, J) {
        let spec = Spec::load();
        let crypto = Box::new(VectorCrypto::new(&spec));
        let mut vars = BTreeMap::new();
        vars.insert("network".to_string(), Var::Str("regtest".into()));
        vars.insert("pin_set".to_string(), Var::Bool(false));
        vars.insert("first_boot".to_string(), Var::Bool(true));
        let model = Model::with_crypto(spec, "boot", vars, Box::new(DummyClock), crypto);
        let mut session = Session::new(model);
        let mut board = TestBoard { card, live_present };

        let mut out = Vec::new();
        session.command(b"!status", &mut out, &mut board);
        assert_eq!(out.len(), 1);
        let status: J = serde_json::from_str(&out[0]).expect("valid status JSON");

        out.clear();
        session.command(b"!identity", &mut out, &mut board);
        assert_eq!(out.len(), 1);
        let identity: J = serde_json::from_str(&out[0]).expect("valid identity JSON");

        (status, identity)
    }

    #[test]
    fn status_and_identity_report_sd_true_only_when_card_present_and_answered() {
        let (status, identity) = session_status_and_identity(CardSaid::Ready { blocks: 2048 }, true);
        assert_eq!(status["event"], "status");
        assert_eq!(status["sd"], true);
        assert_eq!(identity["event"], "identity");
        assert_eq!(identity["sd"], true);
        assert_eq!(identity["card"]["slot"], "sdmmc");
        assert_eq!(identity["card"]["blocks"], 2048);

        let (status_removed, identity_removed) =
            session_status_and_identity(CardSaid::Ready { blocks: 2048 }, false);
        assert_eq!(status_removed["sd"], false);
        assert_eq!(identity_removed["sd"], true);

        let (status_absent, identity_absent) = session_status_and_identity(CardSaid::Absent, false);
        assert_eq!(status_absent["sd"], false);
        assert_eq!(identity_absent["sd"], false);
        assert_eq!(identity_absent["card"], "absent");

        let (status_failed, identity_failed) = session_status_and_identity(
            CardSaid::DidNotAnswer(SlotError::Timeout),
            true,
        );
        assert_eq!(status_failed["sd"], false);
        assert_eq!(identity_failed["sd"], false);
        assert_eq!(identity_failed["card"]["error"], "slot request timed out");
    }

    #[test]
    fn probe_distinguishes_ready_absent_and_did_not_answer() {
        let shared = LocalShared::new();
        let worker = Worker::new(shared.clone());
        let host = ScriptedHost::new(true, 100).with_on_wake(move || {
            let mut wbuf = [0u8; BLOCK_BYTES];
            if let Some(job) = worker.take(&mut wbuf) {
                match job.request {
                    Request::Acquire => {
                        worker.finish(job.id, Reply::Acquired { blocks: 4096 }, None);
                    }
                    Request::Release => {
                        worker.finish(job.id, Reply::Ok, None);
                    }
                    _ => unreachable!(),
                }
            }
        });
        let mut client = Client::new(shared, host);
        let said = CardSaid::probe(&mut client);
        assert_eq!(said, CardSaid::Ready { blocks: 4096 });
        assert!(said.is_ready());
        assert_eq!(
            said.boot_line().as_str(),
            "card: sdmmc 4-bit, 4096 blocks (2097152 bytes)"
        );

        let shared2 = LocalShared::new();
        let host2 = ScriptedHost::new(true, 500);
        let mut client2 = Client::new(shared2, host2).with_timeouts(1_000, 1_000);
        let said2 = CardSaid::probe(&mut client2);
        assert_eq!(said2, CardSaid::DidNotAnswer(SlotError::Timeout));
        assert!(!said2.is_ready());
        assert_eq!(said2.boot_line().as_str(), "card: absent (slot request timed out)");
    }

    #[test]
    fn bad_block_length_and_out_of_range_fail_without_sending_request() {
        let shared = LocalShared::new();
        let host = ScriptedHost::new(true, 100);
        let wakes = host.wakes.clone();
        let mut client = Client::new(shared, host);

        let mut short = [0u8; 511];
        assert_eq!(client.read(0, &mut short), Err(SlotError::BadBlockLength));
        assert_eq!(client.write(0, &short), Err(SlotError::BadBlockLength));

        let mut full = [0u8; BLOCK_BYTES];
        let oob = u64::from(u32::MAX) + 1;
        assert_eq!(client.read(oob, &mut full), Err(SlotError::OutOfRange));
        assert_eq!(client.write(oob, &full), Err(SlotError::OutOfRange));
        assert_eq!(wakes.get(), 0);
    }

    #[test]
    fn fat_over_client_respects_present_and_propagates_driver_error() {
        use core::sync::atomic::{AtomicBool, AtomicU32, Ordering};
        use specte_card::{BlockDevice, Fat};
        use specte_model::{Storage, StorageError};

        #[derive(Clone)]
        struct SendShared(Arc<Mutex<Mailbox>>);

        impl Shared for SendShared {
            fn with<R>(&self, f: impl FnOnce(&mut Mailbox) -> R) -> R {
                let mut guard = self.0.lock().unwrap();
                f(&mut guard)
            }
        }

        struct SendHost {
            present: Arc<AtomicBool>,
            wakes: Arc<AtomicU32>,
            on_wake: Box<dyn Fn() + Send>,
        }

        impl Host for SendHost {
            fn present(&self) -> bool {
                self.present.load(Ordering::Relaxed)
            }

            fn now_us(&self) -> u64 {
                0
            }

            fn wake_worker(&self) {
                self.wakes.fetch_add(1, Ordering::Relaxed);
                (self.on_wake)();
            }

            fn wait(&self) {}
        }

        struct Adapter(Client<SendShared, SendHost>);

        impl BlockDevice for Adapter {
            type Error = SlotError;

            fn present(&mut self) -> bool {
                self.0.present()
            }

            fn acquire(&mut self) -> Result<(), Self::Error> {
                self.0.acquire().map(|_| ())
            }

            fn release(&mut self) {
                self.0.release();
            }

            fn block_size(&self) -> u32 {
                BLOCK_BYTES as u32
            }

            fn blocks(&mut self) -> Result<u64, Self::Error> {
                self.0.blocks()
            }

            fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
                self.0.read(block, into)
            }

            fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
                self.0.write(block, from)
            }
        }

        let shared = SendShared(Arc::new(Mutex::new(Mailbox::new())));
        let wakes = Arc::new(AtomicU32::new(0));
        let host = SendHost {
            present: Arc::new(AtomicBool::new(false)),
            wakes: wakes.clone(),
            on_wake: Box::new(|| {}),
        };
        let mut fat = Fat::new(Adapter(Client::new(shared, host)));
        assert!(!fat.present());
        assert_eq!(fat.list(), Err(StorageError::Absent));
        assert_eq!(fat.write("a.txt", b"hi"), Err(StorageError::Absent));
        assert_eq!(wakes.load(Ordering::Relaxed), 0);

        let shared2 = SendShared(Arc::new(Mutex::new(Mailbox::new())));
        let worker2 = Worker::new(shared2.clone());
        let host2 = SendHost {
            present: Arc::new(AtomicBool::new(true)),
            wakes: Arc::new(AtomicU32::new(0)),
            on_wake: Box::new(move || {
                let mut wbuf = [0u8; BLOCK_BYTES];
                if let Some(job) = worker2.take(&mut wbuf) {
                    match job.request {
                        Request::Acquire => {
                            worker2.finish(
                                job.id,
                                Reply::Err(SlotError::Driver(DriverError::Crc)),
                                None,
                            );
                        }
                        Request::Release => {
                            worker2.finish(job.id, Reply::Ok, None);
                        }
                        _ => unreachable!(),
                    }
                }
            }),
        };
        let mut fat2 = Fat::new(Adapter(Client::new(shared2, host2)));
        assert!(fat2.present());
        assert!(matches!(
            fat2.write("a.txt", b"hi"),
            Err(StorageError::Failed(_))
        ));
    }
}
