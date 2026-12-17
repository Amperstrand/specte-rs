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
        match self.exchange(
            Request::Read { block },
            None,
            Some(into),
            self.io_timeout_us,
        )? {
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
        match self.exchange(
            Request::Write { block },
            Some(from),
            None,
            self.io_timeout_us,
        )? {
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
                let _ = write!(line, "card: sdmmc 4-bit, {blocks} blocks ({bytes} bytes)");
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
mod tests;
