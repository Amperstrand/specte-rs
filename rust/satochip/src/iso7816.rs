//! ISO 7816-3 over a character line: the ATR, PPS and T=1, for the reader on the board.
//!
//! [`CardTransport`] over a [`Characters`] line: on the board the USART of the slot in its
//! smartcard mode (`rust/board/firmware/src/scard.rs`); on the host a peer that speaks T=1 for
//! the mock card (`tests/t1.rs`). What is decided here is the protocol; the registers are the
//! board's.
//!
//! The line is the one of the legacy's driver (`f469-disco/usermods/scard`): the card at the
//! default ratio of its clock (372 cycles to the element of time: `TA1` is not negotiated,
//! the PPS asks for T=1 alone), the ATR in 1.5 stop bits and the blocks of T=1 in 1 stop bit
//! with the guard time the card asks (`TC1`). The faults of the line are met as the standard
//! says: a block that did not arrive
//! whole is asked for again (an R-block that names the error), a block the card did not take
//! is sent again, the time the card asks for is granted (S(WTX)), the size it asks for is
//! used (S(IFS)), and when either fails too often the exchange starts over (S(RESYNCH)).
//! The numbers of the blocks belong to the session: every I-block changes them, and a reset
//! or a resynchronization alone starts them over, never a command. Not spoken here: T=0, a
//! card in its specific mode (one that fixes its clock ratio by `TA2`), and a card that asks for
//! the CRC in the place of the LRC: each is refused as [`TransportError::Unsupported`].

use alloc::vec::Vec;
use core::mem;

use specte_smartcard::{ApduResponse, CardTransport, TransportError};

/// The size of the information field a card takes when its ATR says nothing of it.
const DEFAULT_IFSC: u8 = 32;
/// The size the device asks of the card, and takes itself: the most of the standard.
const IFSD: u8 = 254;
const DEFAULT_BWI: u8 = 4;
const DEFAULT_CWI: u8 = 13;
/// The first character of the ATR is waited this long; the ATR ends after a silence.
const ATR_WAIT_MS: u32 = 1000;
const ATR_SILENCE_MS: u32 = 200;
/// No wait for one block is longer, whatever the card asks.
const MAX_WAIT_MS: u32 = 60_000;
/// A block asked again, or sent again, this often before the exchange starts over.
const RETRIES: u8 = 10;
/// The exchanges that start over before the card is given up on.
const RESYNCS: u8 = 3;
/// The blocks of one exchange: a card that never finishes is cut off here.
const MAX_BLOCKS: usize = 1024;
/// What the receiver can hold of an exchange that was cut, in characters: read and dropped
/// before a card is activated, and no more than this.
const STALE_CHARACTERS: usize = 4;

const I_MORE: u8 = 0x20;
/// What an R-block says in its low bits of the block the sender awaited: it took it, its
/// checksum failed, or anything else went wrong (a silence, a block out of turn). The first
/// alone is an acknowledgment.
const R_ACK: u8 = 0x00;
const R_EDC: u8 = 0x01;
const R_OTHER: u8 = 0x02;
const S_RESPONSE: u8 = 0x20;
/// The commands of an S-block: the exchange starts over, the size of the information field
/// changes, the exchange ends, more time is taken.
const S_RESYNC: u8 = 0x00;
const S_IFS: u8 = 0x01;
const S_ABORT: u8 = 0x02;
const S_WTX: u8 = 0x03;

/// What the device asks of the line, one character at a time.
pub trait Characters {
    /// The card from cold: the clock runs, VCC rises, the reset is asserted, held and
    /// released, and the ATR follows on the line as an ATR is sent (1.5 stop bits, a long
    /// guard time). The line is put back in that framing here, whatever the last session
    /// left it in. [`Self::deactivate`] is to come first: the card is to get its VCC afresh.
    fn activate(&mut self) -> Result<(), TransportError>;
    /// VCC off, and enough time for the supply to be gone (`tDEACT` is 250 µs at most): the
    /// card forgets its session and its PIN. A character that was on the line when the
    /// supply went is over by then, and sits in the receiver.
    fn deactivate(&mut self);
    /// The line as T=1 is spoken, after the ATR: one stop bit, and `guard` bits of guard time
    /// after every character.
    fn block_mode(&mut self, guard: u8) -> Result<(), TransportError>;
    fn send(&mut self, byte: u8) -> Result<(), TransportError>;
    /// The next character of the card, or `None` when `deadline_ms` of [`Self::now_ms`] passes
    /// without one.
    fn receive(&mut self, deadline_ms: u64) -> Result<Option<u8>, TransportError>;
    fn now_ms(&mut self) -> u64;
    /// Whether a card is in the seat. A line that cannot feel it says `true`: a seat that is
    /// empty answers the first command with [`TransportError::CardAbsent`].
    fn present(&mut self) -> Result<bool, TransportError> {
        Ok(true)
    }
}

/// The bytes of T=1 in the ATR of a card.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct T1Bytes {
    /// The size of the information field the card takes.
    pub ifsc: u8,
    pub bwi: u8,
    pub cwi: u8,
}

/// What the ATR says that the line needs.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Atr {
    pub bytes: Vec<u8>,
    pub t1: T1Bytes,
    /// The guard time of the blocks, in bits of the line: one more than `TC1` asks, as the
    /// standard counts it, and one when the card asks for none.
    pub guard: u8,
}

impl Atr {
    pub fn parse(bytes: &[u8]) -> Result<Self, TransportError> {
        let bad = || TransportError::MalformedResponse;
        let unsupported = || TransportError::Unsupported;
        let [ts, t0, rest @ ..] = bytes else {
            return Err(bad());
        };
        if *ts != 0x3B && *ts != 0x3F {
            return Err(bad());
        }
        let mut next = rest;
        let mut more = *t0 >> 4;
        let mut named_t1 = false;
        let mut offered_t1 = false;
        let mut specific = None;
        let mut tc1 = None;
        let (mut ta, mut tb, mut tc) = (None, None, None);
        for index in 1.. {
            if more == 0 {
                break;
            }
            let mut group: [Option<u8>; 4] = [None; 4];
            for (bit, slot) in group.iter_mut().enumerate() {
                if more & (1 << bit) != 0 {
                    let (byte, rest) = next.split_first().ok_or_else(bad)?;
                    *slot = Some(*byte);
                    next = rest;
                }
            }
            match index {
                // the global bytes: TA2 says the card is in its specific mode, TC1 the guard time
                1 => tc1 = group[2],
                2 => specific = group[0],
                _ => {}
            }
            if named_t1 {
                // the first of each that a group of T=1 names is the one
                ta = ta.or(group[0]);
                tb = tb.or(group[1]);
                tc = tc.or(group[2]);
            }
            named_t1 = matches!(group[3], Some(td) if td & 0x0F == 1);
            offered_t1 |= named_t1;
            more = group[3].map_or(0, |td| td >> 4);
        }
        // a card that fixes its clock ratio (TA2) would need the line at that ratio: refused
        if specific.is_some() {
            return Err(unsupported());
        }
        if !offered_t1 {
            return Err(unsupported());
        }
        let ifsc = ta.unwrap_or(DEFAULT_IFSC);
        if ifsc == 0 || ifsc == 0xFF {
            return Err(bad());
        }
        let (bwi, cwi) = match tb {
            Some(tb) => (tb >> 4, tb & 0x0F),
            None => (DEFAULT_BWI, DEFAULT_CWI),
        };
        if tc.is_some_and(|tc| tc & 0x01 != 0) {
            // the checksum is the CRC on this card: not spoken here
            return Err(unsupported());
        }
        let guard = match tc1 {
            None | Some(0xFF) => 1,
            Some(n) => n + 1,
        };
        Ok(Self {
            bytes: bytes.to_vec(),
            t1: T1Bytes { ifsc, bwi, cwi },
            guard,
        })
    }
}

/// A card over a [`Characters`] line: the transport of the applet.
pub struct T1<C: Characters> {
    line: C,
    clock_hz: u32,
    atr: Option<Atr>,
    connected: bool,
    /// The size of the information field the card takes now (the card may change it).
    ifsc: usize,
    /// The number of the next I-block of the device, and of the one it awaits of the card:
    /// the session's. A reset or a resynchronization starts them over; a command does not.
    sent: u8,
    awaited: u8,
    bwt: u32,
    cwt: u32,
}

enum Block<'a> {
    I {
        number: u8,
        more: bool,
        info: &'a [u8],
    },
    /// A receive-ready block: `error` says of the block the sender awaited that it took it
    /// ([`R_ACK`]), that its checksum failed, or that anything else went wrong; `number`
    /// is the one it awaits.
    R {
        error: u8,
        number: u8,
    },
    S {
        response: bool,
        kind: u8,
        info: &'a [u8],
    },
}

impl<'a> Block<'a> {
    fn of(bytes: &'a [u8]) -> Result<Self, Fault> {
        if bytes.len() < 4 || bytes.len() != 3 + bytes[2] as usize + 1 {
            return Err(Fault::Bad);
        }
        let checksum = bytes[..bytes.len() - 1]
            .iter()
            .fold(0u8, |lrc, byte| lrc ^ byte);
        if checksum != bytes[bytes.len() - 1] {
            return Err(Fault::Bad);
        }
        let pcb = bytes[1];
        let info = &bytes[3..bytes.len() - 1];
        Ok(match pcb {
            pcb if pcb & 0x80 == 0 => Block::I {
                number: (pcb >> 6) & 1,
                more: pcb & I_MORE != 0,
                info,
            },
            pcb if pcb & 0xC0 == 0x80 => Block::R {
                error: pcb & 0x0F,
                number: (pcb >> 4) & 1,
            },
            pcb => Block::S {
                response: pcb & S_RESPONSE != 0,
                kind: pcb & 0x1F,
                info,
            },
        })
    }
}

/// Why an exchange did not end: what the device does of it is decided by the caller.
enum Fault {
    /// The line failed, or the card left.
    Line,
    /// The card was silent when a block was due.
    Silence,
    /// A block that is not one, or an answer with no status word.
    Bad,
    /// The exchange is to start over from its first block: the card is asked to.
    Resync,
    /// The card asked to start the exchange over and the device answered: from the first
    /// block again, with nothing else to do.
    Restart,
    /// The card ended the exchange (`S(ABORT)`): its session is over too.
    Aborted,
    Unsupported,
}

impl From<TransportError> for Fault {
    fn from(error: TransportError) -> Self {
        match error {
            TransportError::Unsupported => Fault::Unsupported,
            _other => Fault::Line,
        }
    }
}

impl From<Fault> for TransportError {
    fn from(fault: Fault) -> Self {
        match fault {
            Fault::Bad => TransportError::MalformedResponse,
            Fault::Unsupported => TransportError::Unsupported,
            Fault::Line | Fault::Silence | Fault::Resync | Fault::Restart | Fault::Aborted => {
                TransportError::CommunicationFailed
            }
        }
    }
}

/// What goes out next.
enum Due {
    /// The next piece of the command.
    Next,
    /// The block sent last, again.
    Again,
    /// An R-block: the one awaited asked for again, for the error it names ([`R_EDC`],
    /// [`R_OTHER`]), or the one taken acknowledged ([`R_ACK`]).
    Receive { error: u8 },
    /// An S-block that answers a request of the card.
    Answer(Vec<u8>),
}

/// What a block of the card asks of the device.
enum Heard {
    /// What came was the block awaited, or the acknowledgment of one: to go on with what
    /// [`Due`] says.
    Took(Due),
    /// A request of the card, granted: to go on.
    On(Due),
    /// The last block again: the card did not take it.
    Again,
    /// The one awaited again: what came is not it.
    Bad(u8),
}

impl<C: Characters> T1<C> {
    /// The line, and the clock the card is given in hertz (what its waits are counted in).
    pub fn new(line: C, clock_hz: u32) -> Self {
        Self {
            line,
            clock_hz,
            atr: None,
            connected: false,
            ifsc: DEFAULT_IFSC as usize,
            sent: 0,
            awaited: 0,
            bwt: 2000,
            cwt: 200,
        }
    }

    pub fn line(&mut self) -> &mut C {
        &mut self.line
    }

    pub fn atr(&self) -> Option<&Atr> {
        self.atr.as_ref()
    }

    /// The card without supply, and the session gone with it: the next command takes the
    /// card from cold.
    pub fn deactivate(&mut self) {
        self.connected = false;
        self.sent = 0;
        self.awaited = 0;
        self.line.deactivate();
    }

    /// The card from cold, up to the point where it takes blocks: the ATR, the PPS, and the
    /// size the device asks of it. Always from cold, whatever came before: [`Self::reset`]
    /// promises a card that lost its session, and a card reset with its supply on (a warm
    /// reset) keeps what a cold one makes it forget.
    pub fn connect(&mut self) -> Result<(), TransportError> {
        self.deactivate();
        // what the receiver held from before (a character of an exchange cut inside a
        // block) is not the ATR: dropped here, while the line has nothing on it
        for _ in 0..STALE_CHARACTERS {
            let now = self.line.now_ms();
            if self.line.receive(now)?.is_none() {
                break;
            }
        }
        self.atr = None;
        if !self.line.present()? {
            return Err(TransportError::CardAbsent);
        }
        self.line.activate()?;
        let up = self.bring_up();
        if up.is_err() {
            // the card is not left with its supply and its reset released for nothing
            self.deactivate();
        }
        up
    }

    /// The rest of [`Self::connect`] once the card has its supply.
    fn bring_up(&mut self) -> Result<(), TransportError> {
        let bytes = self.take_atr()?;
        let atr = Atr::parse(&bytes)?;
        self.line.block_mode(atr.guard)?;
        self.ifsc = atr.t1.ifsc as usize;
        // 11 etu, and 960 times 2^BWI of them: in milliseconds at the default ratio
        let etu_ms = |units: u64| {
            (units * 372_000 / self.clock_hz.max(1) as u64)
                .min(u32::MAX as u64)
                .max(1) as u32
        };
        // the wait of an answer with a tenth on top
        self.bwt = etu_ms(11 + (960u64 << atr.t1.bwi).min(1 << 20)).saturating_mul(11) / 10;
        self.cwt = etu_ms(11 + (1u64 << atr.t1.cwi).min(1 << 20));
        self.pps()?;
        self.ask_ifs()?;
        self.atr = Some(atr);
        self.connected = true;
        Ok(())
    }

    /// The device asks to take the most of the standard per block ([`IFSD`]): S(IFS
    /// request), answered by S(IFS response) with the same size.
    fn ask_ifs(&mut self) -> Result<(), TransportError> {
        let said = self.request(&frame(0xC0 | S_IFS, &[IFSD]))?;
        match Block::of(&said)? {
            Block::S {
                response: true,
                kind: S_IFS,
                ..
            } => Ok(()),
            _ => Err(TransportError::MalformedResponse),
        }
    }

    /// A request of the device and the block the card answers: a request the card did not
    /// answer with a block goes out once more, as the standard asks of an S-block. A card
    /// that stays silent is not asked twice: the exchange fails, and the next command takes
    /// the card from cold, which starts the session over more surely than a second request.
    fn request(&mut self, request: &[u8]) -> Result<Vec<u8>, Fault> {
        self.put(request)?;
        match self.take(0) {
            Ok(said) => Ok(said),
            Err(Fault::Bad) => {
                self.put(request)?;
                self.take(0)
            }
            Err(fault) => Err(fault),
        }
    }

    /// The PPS: T=1 and nothing else (so the clock ratio stays the default one), and the card
    /// answers the same three characters, its last one the XOR of the two before it.
    fn pps(&mut self) -> Result<(), TransportError> {
        const REQUEST: [u8; 3] = [0xFF, 0x01, 0xFE];
        self.put(&REQUEST)?;
        let mut answer = Vec::new();
        while answer.len() < REQUEST.len() {
            let deadline = self.line.now_ms() + self.bwt as u64;
            match self.line.receive(deadline)? {
                Some(byte) => answer.push(byte),
                None => return Err(TransportError::CommunicationFailed),
            }
        }
        if answer != REQUEST {
            return Err(TransportError::MalformedResponse);
        }
        Ok(())
    }

    /// The ATR: its first character within a second, and nothing more after a silence.
    fn take_atr(&mut self) -> Result<Vec<u8>, TransportError> {
        let mut atr = Vec::new();
        loop {
            let wait = if atr.is_empty() {
                ATR_WAIT_MS
            } else {
                ATR_SILENCE_MS
            };
            let deadline = self.line.now_ms() + wait as u64;
            match self.line.receive(deadline)? {
                Some(byte) if atr.len() < 33 => atr.push(byte),
                Some(_) => return Err(TransportError::MalformedResponse),
                None => break,
            }
        }
        if atr.len() < 2 {
            return Err(TransportError::CommunicationFailed);
        }
        Ok(atr)
    }

    fn put(&mut self, block: &[u8]) -> Result<(), Fault> {
        for byte in block {
            self.line.send(*byte)?;
        }
        Ok(())
    }

    /// One block of the card: its first character within the wait of the answer (longer by
    /// what the card asked for), the rest each within the wait between characters.
    fn take(&mut self, extension: u32) -> Result<Vec<u8>, Fault> {
        let mut block = Vec::new();
        loop {
            let wait = if block.len() < 3 {
                self.bwt
                    .saturating_mul(1 + extension.min(u8::MAX as u32))
                    .min(MAX_WAIT_MS)
            } else {
                self.cwt
            };
            let deadline = self.line.now_ms() + wait as u64;
            match self.line.receive(deadline)? {
                Some(byte) => block.push(byte),
                None if block.is_empty() => return Err(Fault::Silence),
                None => return Err(Fault::Bad),
            }
            if block.len() == 3 && block[2] > IFSD {
                return Err(Fault::Bad);
            }
            if block.len() >= 3 && block.len() == 3 + block[2] as usize + 1 {
                return Ok(block);
            }
        }
    }

    fn exchange(&mut self, command: &[u8]) -> Result<ApduResponse, TransportError> {
        let mut starts = RESYNCS;
        loop {
            match self.once(command) {
                Err(Fault::Restart) if starts > 0 => starts -= 1,
                Err(Fault::Resync) if starts > 0 => {
                    starts -= 1;
                    self.resync()?;
                }
                other => return other.map_err(TransportError::from),
            }
        }
    }

    /// The exchange starts over: the card is asked to (S(RESYNCH request)), answers that it
    /// did, and the session is as it was after the ATR.
    fn resync(&mut self) -> Result<(), TransportError> {
        let said = self.request(&frame(0xC0 | S_RESYNC, &[]))?;
        match Block::of(&said)? {
            Block::S {
                response: true,
                kind: S_RESYNC,
                ..
            } => {}
            _ => return Err(TransportError::CommunicationFailed),
        }
        self.synchronized()
    }

    /// The session as a resynchronization leaves it: the numbers and the sizes at their
    /// defaults, and the size the device takes asked for again.
    fn synchronized(&mut self) -> Result<(), TransportError> {
        self.ifsc = DEFAULT_IFSC as usize;
        self.sent = 0;
        self.awaited = 0;
        self.ask_ifs()
    }

    /// The command in I-blocks, and the answer in I-blocks, with what the line puts between.
    fn once(&mut self, command: &[u8]) -> Result<ApduResponse, Fault> {
        let mut cursor = 0;
        let mut answer = Vec::new();
        let mut last: Option<Vec<u8>> = None;
        let mut faults = 0;
        let mut blocks = 0;
        let mut extension = 0;
        let mut due = Due::Next;
        loop {
            blocks += 1;
            if blocks > MAX_BLOCKS {
                return Err(Fault::Resync);
            }
            let out = match mem::replace(&mut due, Due::Again) {
                Due::Next => {
                    let end = (cursor + self.ifsc).min(command.len());
                    let more = end < command.len();
                    let block = frame(
                        (self.sent << 6) | if more { I_MORE } else { 0 },
                        &command[cursor..end],
                    );
                    cursor = end;
                    self.sent ^= 1;
                    last = Some(block.clone());
                    block
                }
                Due::Again => last.clone().ok_or(Fault::Bad)?,
                Due::Receive { error } => frame(0x80 | error | (self.awaited << 4), &[]),
                Due::Answer(block) => block,
            };
            self.put(&out)?;
            let said = match self.take(extension) {
                // a block that is not one: the one awaited is asked for again, as one whose
                // checksum failed. A card that says nothing costs more of the patience:
                // twice, and it starts over
                Err(Fault::Bad) => Err((R_EDC, 1)),
                Err(Fault::Silence) => Err((R_OTHER, RETRIES / 2)),
                Err(fault) => return Err(fault),
                Ok(said) => Ok(said),
            };
            let said = match said {
                Ok(said) => said,
                Err((error, cost)) => {
                    extension = 0;
                    faults += cost;
                    if faults > RETRIES {
                        return Err(Fault::Resync);
                    }
                    due = Due::Receive { error };
                    continue;
                }
            };
            extension = 0;
            // a block that is not one is asked for again too: its LRC may have failed
            let block = match Block::of(&said) {
                Ok(block) => block,
                Err(Fault::Bad) => {
                    faults += 1;
                    if faults > RETRIES {
                        return Err(Fault::Resync);
                    }
                    due = Due::Receive { error: R_EDC };
                    continue;
                }
                Err(fault) => return Err(fault),
            };
            let heard = match block {
                Block::I { number, more, info } => {
                    if number != self.awaited {
                        // a block out of turn: the one awaited is asked for again
                        Heard::Bad(R_OTHER)
                    } else {
                        self.awaited ^= 1;
                        answer.extend_from_slice(info);
                        if more {
                            Heard::Took(Due::Receive { error: R_ACK })
                        } else {
                            let split = answer.len().checked_sub(2).ok_or(Fault::Bad)?;
                            return Ok(ApduResponse {
                                sw: u16::from_be_bytes([answer[split], answer[split + 1]]),
                                data: answer[..split].to_vec(),
                            });
                        }
                    }
                }
                // R(ACK) for the number of the next block, with a next block to send: the
                // card took the last one and wants more. Anything else asks for the last
                // one again: an R-block that names an error (the checksum of the last block
                // failed, or anything else), or one that acknowledges what was not sent.
                Block::R { error: R_ACK, number }
                    if number == self.sent && cursor < command.len() =>
                {
                    Heard::Took(Due::Next)
                }
                Block::R { .. } => Heard::Again,
                Block::S {
                    response: false,
                    kind,
                    info,
                } => match (kind, info) {
                    // the time the card asks for is granted as it asked
                    (S_WTX, [b2 @ 1..=255]) => {
                        extension = u32::from(*b2);
                        Heard::On(Due::Answer(frame(0xC0 | S_RESPONSE | S_WTX, info)))
                    }
                    // the card takes less (or more) per block from now on
                    (S_IFS, &[size]) if (1..=IFSD).contains(&size) => {
                        self.ifsc = usize::from(size);
                        Heard::On(Due::Answer(frame(0xC0 | S_RESPONSE | S_IFS, info)))
                    }
                    // the card starts its side over: the device answers that it did the
                    // same, and the command goes from its first block again
                    (S_RESYNC, []) => {
                        self.put(&frame(0xC0 | S_RESPONSE | S_RESYNC, &[]))?;
                        self.synchronized()?;
                        return Err(Fault::Restart);
                    }
                    // the card ends the exchange, and its session with it
                    (S_ABORT, []) => {
                        self.put(&frame(0xC0 | S_RESPONSE | S_ABORT, &[]))?;
                        return Err(Fault::Aborted);
                    }
                    _ => Heard::Bad(R_OTHER),
                },
                // an answer to a request the device did not make in this exchange
                Block::S { response: true, .. } => Heard::Bad(R_OTHER),
            };
            match heard {
                Heard::Took(next) => {
                    faults = 0;
                    due = next;
                }
                Heard::On(next) => due = next,
                Heard::Again => {
                    faults += 1;
                    if faults > RETRIES {
                        return Err(Fault::Resync);
                    }
                    due = Due::Again;
                }
                Heard::Bad(error) => {
                    faults += 1;
                    if faults > RETRIES {
                        return Err(Fault::Resync);
                    }
                    due = Due::Receive { error };
                }
            }
        }
    }
}

/// A block as the line takes it: the address, the control, the length, the information, the LRC.
fn frame(control: u8, info: &[u8]) -> Vec<u8> {
    let mut block = Vec::with_capacity(info.len() + 4);
    block.extend_from_slice(&[0x00, control, info.len() as u8]);
    block.extend_from_slice(info);
    block.push(block.iter().fold(0, |lrc, byte| lrc ^ byte));
    block
}

impl<C: Characters> CardTransport for T1<C> {
    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, TransportError> {
        if !self.connected {
            self.connect()?;
        }
        match self.exchange(apdu) {
            // the line or the card is gone: the next command starts the card from cold
            Err(TransportError::CommunicationFailed) => {
                self.connected = false;
                Err(TransportError::CommunicationFailed)
            }
            other => other,
        }
    }

    /// The card from cold; the ATR is what comes back.
    fn reset(&mut self) -> Result<Vec<u8>, TransportError> {
        self.connect()?;
        Ok(self
            .atr
            .as_ref()
            .map_or_else(Vec::new, |atr| atr.bytes.clone()))
    }

    fn present(&mut self) -> Result<bool, TransportError> {
        self.line.present()
    }
}
