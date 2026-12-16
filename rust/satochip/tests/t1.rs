//! T=1 end to end against a peer that speaks it as a card does (ISO/IEC 7816-3, 11.6):
//! the ATR, the PPS, the size the device asks of the card, the chaining of a command and of
//! its answer, the numbers of the blocks over a session, the S-blocks both ways, and the
//! faults of the line. The peer is the card's side of the line: it takes the characters of
//! the device one by one, makes its blocks, keeps what a card keeps (the number it awaits,
//! the number of its next block, the size the device takes, the one it takes itself), and
//! writes down what the device does that the standard does not allow. It learns nothing from
//! the device: what it expects is the standard's.

use std::collections::VecDeque;
use std::sync::{Arc, Mutex};

use bitcoin::secp256k1::{Message, Secp256k1};
use specte_crypto::{PinCheck, RemoteKey};
use specte_model::RandomBytes;
use specte_satochip::iso7816::{Atr, Characters, T1Bytes, T1};
use specte_satochip::key::SatochipKey;
use specte_satochip::mock::MockCard;
use specte_satochip::{Error, Satochip};
use specte_smartcard::{CardTransport, TransportError};
use specte_wallet::key::HdKey;
use specte_wallet::mnemonic;

const H: u32 = 0x8000_0000;
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
/// The account of the test key on the test network, as `m/84h/1h/0h`.
const ACCOUNT_TPUB: &str =
    "tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M";

/// The ATR of the J3R180 of the bench: T=1 with blocks of 254 bytes, LRC, and the guard
/// time it asks for none of.
const J3R180: [u8; 15] = [
    0x3B, 0xD5, 0x18, 0xFF, 0x81, 0x91, 0xFE, 0x1F, 0xC3, 0x80, 0x73, 0xC8, 0x21, 0x10, 0x0A,
];
/// The ATR of a SeedKeeper: T=1 with blocks of 254 bytes, and its waits.
const SEEDKEEPER: [u8; 20] = [
    0x3B, 0xFA, 0x18, 0x00, 0x00, 0x81, 0x31, 0xFE, 0x45, 0x4A, 0x54, 0x61, 0x78, 0x43, 0x6F, 0x72,
    0x65, 0x56, 0x31, 0xB2,
];
/// The clock the board gives the card (`CARD_CLOCK_HZ` of the firmware's `scard.rs`).
const CLOCK_HZ: u32 = 4_500_000;

/// The codes of the low bits of an R-block, as the standard numbers them.
const R_ACK: u8 = 0x00;
const R_EDC: u8 = 0x01;
const R_OTHER: u8 = 0x02;
/// The size both sides start with, and end with after a resynchronization.
const START_SIZE: usize = 32;
/// The time the card asks for where it asks (`B2`).
const ASKED_TIME: u8 = 3;

/// The J3R180 taking 32 bytes a block (the `TA` of its T=1): a command of the device goes
/// out in several blocks.
fn small_blocks() -> Vec<u8> {
    let mut atr = J3R180;
    atr[6] = 0x20;
    atr.to_vec()
}

/// What the card does wrong, and how many times.
#[derive(Clone, Default, PartialEq, Eq, Debug)]
struct Faults {
    /// A block of the card goes out with a wrong LRC; the right one when asked.
    wrong_lrc: u8,
    /// The card asks for more time before it answers.
    wtx: u8,
    /// The card asks to start the exchange over.
    resync: u8,
    /// The card takes no notice of a block of the device.
    deaf: u8,
    /// The card acknowledges the block before again, where it took one with more to come:
    /// the device is to send the last again.
    repeats: u8,
    /// The card reports a right block of the device as failed, by its checksum.
    bad_checksum: u8,
    /// The same by the error that names anything else (`2`): which is no acknowledgment.
    other_error: u8,
    /// The card sends a block of its answer again, as after an acknowledgment that got lost.
    repeated: u8,
    /// The card ends the exchange.
    abort: u8,
    /// How many commands the card answers right before the rest is used.
    let_through: u8,
}

struct Peer {
    card: MockCard,
    atr: Vec<u8>,
    /// The size of the information field the card sends at most.
    chunk: usize,
    /// The size of the information field the card takes (`IFSC`): its ATR's, what it asks
    /// for, 32 after a resynchronization.
    takes: usize,
    /// The size the device takes (`IFSD`): 32, and what it asks for.
    gives: usize,
    to_read: VecDeque<u8>,
    heard: Vec<u8>,
    expected_len: usize,
    /// The number of the I-block of the device the card awaits (`N(R)`), and of its own
    /// next one (`N(S)`): the session's.
    awaited: u8,
    number: u8,
    command: Vec<u8>,
    /// The command the card answers once the time it asked for is granted.
    ready: Option<Vec<u8>>,
    /// What is left of an answer in more than one block.
    pending: VecDeque<Vec<u8>>,
    /// The last block the card sent, whole: sent again to an R-block that names it.
    last: Vec<u8>,
    /// The last block of the device the card took, whole: one that comes again is a
    /// retransmission, another numbered as it is is out of turn.
    taken: Vec<u8>,
    /// The block the card reported as failed, right as it was: the same is to come again.
    reported: Option<Vec<u8>>,
    /// The card raised the size it takes again after a resynchronization, and holds the
    /// block of the device until the device answered.
    raising: bool,
    raise_to: usize,
    held: Option<Vec<u8>>,
    /// The control byte of the answer the card awaits to a request of its own.
    awaiting: Option<u8>,
    faults: Faults,
    now: u64,
    seated: bool,
    /// Characters left in the receiver when the supply went (an exchange cut inside a
    /// block): there for whoever reads first, the ATR after them.
    stale: VecDeque<u8>,
    /// Whether the card has its supply, how many times it got it, and how many times the
    /// device asked for it with the supply on.
    powered: bool,
    power_cycles: u8,
    warm_resets: u8,
    guard: Option<u8>,
    /// The commands the card took whole, in order.
    commands: Vec<Vec<u8>>,
    /// The I-blocks of the device in order: control byte and length of its information.
    blocks: Vec<(u8, usize)>,
    /// The R-blocks of the device, and those of the card.
    said_r: Vec<u8>,
    card_r: Vec<u8>,
    /// The exchanges the device started over and ended, and those of the card that the
    /// device answered.
    resyncs: u8,
    aborts: u8,
    card_resyncs_answered: u8,
    card_aborts_answered: u8,
    /// What the device did that the standard does not allow.
    violations: Vec<String>,
}

fn frame(control: u8, info: &[u8]) -> Vec<u8> {
    let mut block = vec![0x00, control, info.len() as u8];
    block.extend_from_slice(info);
    block.push(block.iter().fold(0, |lrc, byte| lrc ^ byte));
    block
}

fn r_block(error: u8, number: u8) -> Vec<u8> {
    frame(0x80 | error | (number << 4), &[])
}

impl Peer {
    fn new(card: MockCard, atr: &[u8], chunk: usize) -> Self {
        let takes = usize::from(Atr::parse(atr).expect("T=1").t1.ifsc);
        Self {
            takes,
            raise_to: takes,
            card,
            atr: atr.to_vec(),
            chunk,
            gives: START_SIZE,
            to_read: VecDeque::new(),
            heard: Vec::new(),
            expected_len: 0,
            awaited: 0,
            number: 0,
            command: Vec::new(),
            ready: None,
            pending: VecDeque::new(),
            last: Vec::new(),
            taken: Vec::new(),
            reported: None,
            raising: false,
            held: None,
            awaiting: None,
            faults: Faults::default(),
            now: 0,
            seated: true,
            stale: VecDeque::new(),
            powered: false,
            power_cycles: 0,
            warm_resets: 0,
            guard: None,
            commands: Vec::new(),
            blocks: Vec::new(),
            said_r: Vec::new(),
            card_r: Vec::new(),
            resyncs: 0,
            aborts: 0,
            card_resyncs_answered: 0,
            card_aborts_answered: 0,
            violations: Vec::new(),
        }
    }

    fn note(&mut self, what: impl Into<String>) {
        self.violations.push(what.into());
    }

    fn say(&mut self, block: Vec<u8>) {
        // the block of an answer again when asked, as it went out right
        if block[1] & 0x80 == 0 {
            self.last = block.clone();
        }
        let mut block = block;
        if self.faults.wrong_lrc > 0 && block[1] & 0x80 == 0 {
            self.faults.wrong_lrc -= 1;
            *block.last_mut().expect("a block") ^= 0x5A;
        }
        // a request of the card awaits its answer before anything else
        if block[1] & 0xE0 == 0xC0 && block[1] & 0x20 == 0 {
            self.awaiting = Some(block[1] | 0x20);
        }
        if block[1] & 0xC0 == 0x80 {
            self.card_r.push(block[1]);
        }
        self.to_read.extend(block);
    }

    /// The card's answer to a command it took whole: in blocks of the smaller of its size
    /// and the size the device takes, the first one out now and the rest as the device
    /// acknowledges. The numbers go on from where they are: they are the session's.
    fn answer(&mut self, command: &[u8]) {
        self.commands.push(command.to_vec());
        let Ok(response) = self.card.transmit(command) else {
            return;
        };
        let mut bytes = response.data;
        bytes.extend_from_slice(&response.sw.to_be_bytes());
        let pieces: Vec<&[u8]> = bytes.chunks(self.chunk.min(self.gives).max(1)).collect();
        let mut blocks = VecDeque::new();
        for (index, piece) in pieces.iter().enumerate() {
            let more = index + 1 < pieces.len();
            blocks.push_back(frame(
                (self.number << 6) | if more { 0x20 } else { 0 },
                piece,
            ));
            self.number ^= 1;
        }
        let first = blocks.pop_front().expect("a response has a status word");
        self.pending = blocks;
        self.say(first);
    }

    /// What was under way is gone: a resynchronization or the end of the exchange clears it.
    fn forget_exchange(&mut self) {
        self.command.clear();
        self.pending.clear();
        self.ready = None;
        self.last.clear();
        self.reported = None;
        self.awaiting = None;
    }

    fn take_block(&mut self, block: Vec<u8>) {
        let Some((&checksum, whole)) = block.split_last() else {
            return;
        };
        if whole.len() < 3 || whole.iter().fold(0, |lrc, byte| lrc ^ byte) != checksum {
            // the checksum failed: the block awaited is asked for again by its number
            self.say(r_block(R_EDC, self.awaited));
            return;
        }
        let control = whole[1];
        let info = whole[3..].to_vec();
        if let Some(expected) = self.awaiting.take() {
            if control != expected {
                self.note(format!(
                    "the answer to a request of the card: {expected:#04X} was awaited, \
                     {control:#04X} came"
                ));
            }
        }
        if control & 0x80 == 0 {
            self.take_i(control, &info, whole);
        } else if control & 0xC0 == 0x80 {
            self.take_r(control);
        } else {
            self.take_s(control, &info);
        }
    }

    /// An I-block of the device: the block awaited, the one before again (where its
    /// acknowledgment went lost), or one out of turn.
    fn take_i(&mut self, control: u8, info: &[u8], whole: &[u8]) {
        let number = (control >> 6) & 1;
        let more = control & 0x20 != 0;
        let used = self.faults.let_through == 0;
        if info.len() > self.takes {
            self.note(format!(
                "a block of {} bytes, where the card takes {}",
                info.len(),
                self.takes
            ));
        }
        if used {
            if self.faults.deaf > 0 {
                self.faults.deaf -= 1;
                return;
            }
            if self.faults.resync > 0 {
                self.faults.resync -= 1;
                // the card lost the exchange: it asks to start over, with everything as
                // after the ATR, and raises the size it takes again once it did
                self.forget_exchange();
                self.awaited = 0;
                self.number = 0;
                self.takes = START_SIZE;
                self.gives = START_SIZE;
                self.raising = true;
                self.say(frame(0xC0, &[]));
                return;
            }
            if self.command.is_empty() && self.raising {
                // the first block after the resynchronization: the card asks for its size
                // before it takes the block
                self.raising = false;
                self.held = Some(whole.to_vec());
                self.say(frame(0xC1, &[self.raise_to as u8]));
                return;
            }
        }
        let reported = self.reported.take();
        if number != self.awaited {
            // the block the card took already, again: said so, and the next one is awaited
            // still. Another one, numbered as it is, is out of turn.
            if reported.is_some() || whole != self.taken.as_slice() {
                self.note(format!(
                    "a block out of turn: number {number}, where the card awaits {}",
                    self.awaited
                ));
            }
            self.say(r_block(R_ACK, self.awaited));
            return;
        }
        if let Some(reported) = reported {
            if reported != whole {
                self.note("another block than the one the card reported as failed");
            }
        }
        let error = match (used, more) {
            (true, true) if self.faults.bad_checksum > 0 => {
                self.faults.bad_checksum -= 1;
                Some(R_EDC)
            }
            (true, true) if self.faults.other_error > 0 => {
                self.faults.other_error -= 1;
                Some(R_OTHER)
            }
            _ => None,
        };
        if let Some(error) = error {
            // the block is right and the card reports it failed: the same is to come again
            self.reported = Some(whole.to_vec());
            self.say(r_block(error, self.awaited));
            return;
        }
        self.awaited ^= 1;
        self.taken = whole.to_vec();
        self.blocks.push((control, info.len()));
        self.command.extend_from_slice(info);
        if more {
            if used && self.faults.repeats > 0 {
                // the card acknowledges the block before again: the last is to come again
                self.faults.repeats -= 1;
                self.say(r_block(R_ACK, self.awaited ^ 1));
                return;
            }
            self.say(r_block(R_ACK, self.awaited));
            return;
        }
        let command = std::mem::take(&mut self.command);
        if self.faults.let_through > 0 {
            self.faults.let_through -= 1;
        } else if self.faults.wtx > 0 {
            // the card needs the time it asks for before it answers
            self.faults.wtx -= 1;
            self.ready = Some(command);
            self.say(frame(0xC3, &[ASKED_TIME]));
            return;
        } else if self.faults.abort > 0 {
            // the card ends the exchange
            self.faults.abort -= 1;
            self.forget_exchange();
            self.say(frame(0xC2, &[]));
            return;
        }
        self.answer(&command);
    }

    /// An R-block of the device: the block it names is sent where the card has it to send
    /// (the next of an answer, again or not); an error asks for the last block again; where
    /// the card has none (it sent nothing, or the block of the device never came), the
    /// device's block is asked for in turn.
    fn take_r(&mut self, control: u8) {
        let error = control & 0x0F;
        let number = (control >> 4) & 1;
        self.said_r.push(control);
        let next = self
            .pending
            .front()
            .is_some_and(|next| number == (next[1] >> 6) & 1);
        if next {
            if self.faults.repeated > 0 {
                // the block before again, as after an acknowledgment that got lost
                self.faults.repeated -= 1;
                if !self.last.is_empty() {
                    let last = self.last.clone();
                    self.say(last);
                    return;
                }
            }
            let next = self.pending.pop_front().expect("the front");
            self.say(next);
            return;
        }
        if error != R_ACK && number == (self.number ^ 1) && !self.last.is_empty() {
            let last = self.last.clone();
            self.say(last);
            return;
        }
        if error == R_ACK {
            self.note(format!(
                "an R(ACK) for the block {number}, with none numbered {number} to send"
            ));
            return;
        }
        self.say(r_block(R_OTHER, self.awaited));
    }

    /// An S-block of the device, answered as the standard says.
    fn take_s(&mut self, control: u8, info: &[u8]) {
        match (control, info) {
            // the exchange starts over: the numbers and the sizes are as after the ATR
            (0xC0, []) => {
                self.forget_exchange();
                self.awaited = 0;
                self.number = 0;
                self.takes = START_SIZE;
                self.gives = START_SIZE;
                self.raising = true;
                self.resyncs += 1;
                self.say(frame(0xE0, &[]));
            }
            (0xC1, &[size]) if (1..=254).contains(&size) => {
                self.gives = usize::from(size);
                self.say(frame(0xE1, &[size]));
            }
            (0xC2, []) => {
                self.forget_exchange();
                self.aborts += 1;
                self.say(frame(0xE2, &[]));
            }
            // the answer to a request of the card
            (0xE0, []) => self.card_resyncs_answered += 1,
            (0xE2, []) => self.card_aborts_answered += 1,
            (0xE1, &[size]) if self.held.is_some() => {
                // the card raised the size it takes: the block it held is taken now
                self.takes = usize::from(size);
                let held = self.held.take().expect("held");
                self.take_block(held);
            }
            (0xE3, &[time]) if time == ASKED_TIME && self.ready.is_some() => {
                // the time the card asked for, granted: the answer follows
                if let Some(command) = self.ready.take() {
                    self.answer(&command);
                }
            }
            (control, info) => self.note(format!(
                "an S-block the standard does not have, or an answer to no request: \
                 {control:#04X} with {info:?}"
            )),
        }
    }
}

/// The line, shared: the device holds it, the test looks at it.
#[derive(Clone)]
struct Line(Arc<Mutex<Peer>>);

impl Line {
    fn new(card: MockCard, atr: &[u8], chunk: usize) -> Self {
        Self(Arc::new(Mutex::new(Peer::new(card, atr, chunk))))
    }

    fn with<T>(&self, look: impl FnOnce(&mut Peer) -> T) -> T {
        look(&mut self.0.lock().expect("the peer"))
    }
}

impl Characters for Line {
    fn activate(&mut self) -> Result<(), TransportError> {
        let mut peer = self.0.lock().expect("the peer");
        if !peer.seated {
            return Err(TransportError::CardAbsent);
        }
        if peer.powered {
            // a reset with the supply on: a warm reset, where the device promises a card
            // from cold
            peer.warm_resets += 1;
        }
        peer.powered = true;
        peer.power_cycles += 1;
        // the card as it starts: what its ATR says, and nothing of a session
        peer.forget_exchange();
        peer.held = None;
        peer.raising = false;
        peer.awaited = 0;
        peer.number = 0;
        peer.takes = usize::from(Atr::parse(&peer.atr).expect("T=1").t1.ifsc);
        peer.gives = START_SIZE;
        // what sat in the receiver is still there: the ATR follows it
        let atr = peer.atr.clone();
        peer.to_read.extend(atr);
        peer.heard.clear();
        peer.expected_len = 0;
        Ok(())
    }

    fn deactivate(&mut self) {
        let mut peer = self.0.lock().expect("the peer");
        peer.powered = false;
        let _ = peer.card.reset();
        // the line stops where it is: of what was under way, what reached the receiver
        // stays there, and the rest is gone
        let stale = std::mem::take(&mut peer.stale);
        peer.to_read.clear();
        peer.to_read.extend(stale);
    }

    fn block_mode(&mut self, guard: u8) -> Result<(), TransportError> {
        self.with(|peer| peer.guard = Some(guard));
        Ok(())
    }

    fn send(&mut self, byte: u8) -> Result<(), TransportError> {
        let mut peer = self.0.lock().expect("the peer");
        peer.heard.push(byte);
        if peer.heard[0] == 0xFF {
            // the PPS: three characters, no block around them
            if peer.heard.len() == 3 {
                let request = std::mem::take(&mut peer.heard);
                if request == [0xFF, 0x01, 0xFE] {
                    peer.to_read.extend(request);
                }
            }
            return Ok(());
        }
        if peer.expected_len == 0 && peer.heard.len() == 3 {
            peer.expected_len = 3 + peer.heard[2] as usize + 1;
        }
        if peer.expected_len != 0 && peer.heard.len() == peer.expected_len {
            let block = std::mem::take(&mut peer.heard);
            peer.expected_len = 0;
            peer.take_block(block);
        }
        Ok(())
    }

    fn receive(&mut self, deadline_ms: u64) -> Result<Option<u8>, TransportError> {
        let mut peer = self.0.lock().expect("the peer");
        match peer.to_read.pop_front() {
            Some(byte) => Ok(Some(byte)),
            // nothing to say: the clock goes to the deadline
            None => {
                peer.now = deadline_ms.max(peer.now);
                Ok(None)
            }
        }
    }

    fn now_ms(&mut self) -> u64 {
        self.with(|peer| peer.now)
    }

    fn present(&mut self) -> Result<bool, TransportError> {
        Ok(self.with(|peer| peer.seated))
    }
}

struct Fixed(u8);

impl RandomBytes for Fixed {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        for b in bytes.iter_mut() {
            self.0 = self.0.wrapping_mul(31).wrapping_add(7);
            *b = self.0;
        }
        true
    }
}

fn seed() -> [u8; 64] {
    mnemonic::to_seed(WORDS, "").expect("seed")
}

/// The key of the card, asked for all a wallet asks: the status, the PIN, the fingerprint,
/// an account key, and a signature.
fn use_the_key(key: &mut SatochipKey<T1<Line>, Fixed>) {
    assert_eq!(key.pin_tries(), Ok(Some((5, 5))));
    assert!(matches!(
        key.verify_pin(b"1234"),
        Ok(PinCheck::Verified { seeded: true })
    ));
    key.fingerprint().expect("the fingerprint");
    key.extended_public(&[84 + H, 1 + H, H])
        .expect("the account");
    key.sign_hash(&[84 + H, 1 + H, H, 0, 0], &[0xCD; 32])
        .expect("a signature");
}

#[test]
fn the_atr_of_the_cards_of_the_bench_is_read_as_the_standard_does() {
    let j3 = Atr::parse(&J3R180).expect("T=1");
    assert_eq!(
        j3.t1,
        T1Bytes {
            ifsc: 254,
            bwi: 4,
            cwi: 13
        }
    );
    assert_eq!(j3.guard, 1);
    // the same card taking 32 bytes a block (its TA of T=1)
    let mut small = J3R180;
    small[6] = 0x20;
    assert_eq!(Atr::parse(&small).expect("T=1").t1.ifsc, 32);
    let keeper = Atr::parse(&SEEDKEEPER).expect("T=1");
    assert_eq!(
        keeper.t1,
        T1Bytes {
            ifsc: 254,
            bwi: 4,
            cwi: 5
        }
    );
    assert_eq!(keeper.guard, 1);
}

#[test]
fn a_guard_time_the_card_asks_for_is_one_more_than_it() {
    // the J3R180 asking for five more etu between its characters
    let mut asking = J3R180;
    asking[3] = 5;
    let atr = Atr::parse(&asking).expect("T=1");
    assert_eq!(atr.guard, 6);
}

#[test]
fn what_is_not_spoken_is_refused_as_such() {
    // T=0 alone
    assert_eq!(Atr::parse(&[0x3B, 0x00]), Err(TransportError::Unsupported));
    // the checksum is the CRC: TC of the T=1 group is 1
    let mut crc = SEEDKEEPER.to_vec();
    crc[6] = 0x71; // TD2: TA3, TB3, TC3 follow
    crc.insert(9, 0x01);
    assert_eq!(Atr::parse(&crc), Err(TransportError::Unsupported));
    // the specific mode: TA2 says the card fixes its clock ratio
    assert_eq!(
        Atr::parse(&[0x3B, 0x80, 0xF1, 0x11, 0x00, 0x00, 0x00]),
        Err(TransportError::Unsupported)
    );
    // a card that says nothing well
    assert_eq!(
        Atr::parse(&[0x00, 0x00]),
        Err(TransportError::MalformedResponse)
    );
    assert_eq!(
        Atr::parse(&[0x3B, 0xF0]),
        Err(TransportError::MalformedResponse)
    );
}

#[test]
fn the_line_takes_the_card_from_cold_and_the_applet_answers_over_it() {
    let atr = small_blocks();
    let line = Line::new(MockCard::v014(&seed(), b"1234"), &atr, 40);
    let mut transport = T1::new(line.clone(), CLOCK_HZ);
    assert_eq!(CardTransport::reset(&mut transport), Ok(atr));
    // the line as T=1: one stop bit and the guard time the card asks for (none: one bit)
    assert_eq!(line.with(|peer| peer.guard), Some(1));
    let mut key = SatochipKey::new(transport, Fixed(1));
    assert_eq!(key.pin_tries(), Ok(Some((5, 5))));
    assert!(matches!(
        key.verify_pin(b"1234"),
        Ok(PinCheck::Verified { seeded: true })
    ));
    assert_eq!(key.fingerprint(), Ok([0x73, 0xC5, 0xDA, 0x0A]));
    let account = key
        .extended_public(&[84 + H, 1 + H, H])
        .expect("the account");
    assert_eq!(
        account.to_base58(Some([0x04, 0x35, 0x87, 0xCF])),
        Ok(ACCOUNT_TPUB.to_string())
    );
    let digest = [0xABu8; 32];
    let mut signature = key
        .sign_hash(&[84 + H, 1 + H, H, 0, 0], &digest)
        .expect("a signature");
    signature.normalize_s();
    let secp = Secp256k1::verification_only();
    let public = HdKey::from_seed(&seed())
        .expect("the seed")
        .derive(&[84 + H, 1 + H, H, 0, 0])
        .expect("the path")
        .public_key()
        .expect("a public key")
        .inner;
    secp.verify_ecdsa(&Message::from_digest(digest), &signature, &public)
        .expect("the signature is the key's");
    // the chaining: a command of the device in more than one block (32 bytes each), and an
    // answer of the card in more than one block (40 bytes each)
    let (longest, taken) = line.with(|peer| {
        (
            peer.commands.iter().map(Vec::len).max(),
            peer.commands.len(),
        )
    });
    assert!(longest > Some(32), "commands: {longest:?}");
    assert!(taken >= 3, "commands taken: {taken}");
}

/// A session without a fault, as the standard has it: the numbers of the blocks run on from
/// command to command, the card asks for nothing again, and the device does nothing the
/// standard does not allow.
fn a_session_without_a_fault(atr: &[u8], chunk: usize) -> (Line, Vec<(u8, usize)>) {
    let line = Line::new(MockCard::v014(&seed(), b"1234"), atr, chunk);
    let mut key = SatochipKey::new(T1::new(line.clone(), CLOCK_HZ), Fixed(1));
    assert_eq!(key.pin_tries(), Ok(Some((5, 5))));
    use_the_key(&mut key);
    let blocks = line.with(|peer| peer.blocks.clone());
    (line, blocks)
}

#[test]
fn the_numbers_of_the_blocks_are_the_sessions_and_no_command_starts_them_over() {
    for atr in [small_blocks(), J3R180.to_vec()] {
        let (line, blocks) = a_session_without_a_fault(&atr, 40);
        // every I-block changed its number, the last of a command and the first of the next
        // alike: a reset at a command would send the number the card took already
        for pair in blocks.windows(2) {
            assert_ne!(
                pair[0].0 >> 6 & 1,
                pair[1].0 >> 6 & 1,
                "the numbers: {blocks:02X?}"
            );
        }
        let (device_r, card_r, resyncs, card_resyncs, violations, warm, cycles) =
            line.with(|peer| {
                (
                    peer.said_r.clone(),
                    peer.card_r.clone(),
                    peer.resyncs,
                    peer.card_resyncs_answered,
                    peer.violations.clone(),
                    peer.warm_resets,
                    peer.power_cycles,
                )
            });
        assert_eq!(violations, Vec::<String>::new());
        assert_eq!(resyncs, 0);
        assert_eq!(card_resyncs, 0);
        // both said nothing but acknowledgments (R(ACK) for the block 0 and the block 1):
        // the card for a command of the device in blocks, where it takes 32 bytes, the
        // device for an answer of the card in blocks (of 40 bytes here)
        assert!(
            device_r
                .iter()
                .all(|control| matches!(control, 0x80 | 0x90)),
            "{device_r:02X?}"
        );
        assert!(!device_r.is_empty());
        assert!(
            card_r.iter().all(|control| matches!(control, 0x80 | 0x90)),
            "{card_r:02X?}"
        );
        assert_eq!(card_r.is_empty(), atr[6] == 0xFE);
        // the card had its supply once
        assert_eq!((warm, cycles), (0, 1));
    }
}

#[test]
fn the_faults_of_the_line_are_met_and_every_command_arrives_once() {
    let line = Line::new(MockCard::v014(&seed(), b"1234"), &small_blocks(), 40);
    line.with(|peer| {
        peer.faults = Faults {
            wrong_lrc: 1,
            wtx: 1,
            resync: 1,
            deaf: 1,
            repeats: 1,
            bad_checksum: 1,
            other_error: 1,
            repeated: 1,
            abort: 0,
            let_through: 0,
        }
    });
    let mut key = SatochipKey::new(T1::new(line.clone(), CLOCK_HZ), Fixed(1));
    use_the_key(&mut key);
    let (commands, faults, resyncs, violations) = line.with(|peer| {
        (
            peer.commands.clone(),
            peer.faults.clone(),
            peer.resyncs,
            peer.violations.clone(),
        )
    });
    // every fault was met on the way, and by the device alone: it did not have to start the
    // session over
    assert_eq!(faults, Faults::default());
    assert_eq!(resyncs, 0);
    assert_eq!(violations, Vec::<String>::new());
    assert!(commands.len() >= 3);
    for command in &commands {
        // nothing arrived in pieces, and nothing arrived twice: a block the card did not
        // take is sent again whole, and an exchange that starts over is taken once. The
        // status of the applet is asked for by the client at each step, and is left out.
        if command[1] == 0x3C {
            continue;
        }
        assert_eq!(
            commands.iter().filter(|other| *other == command).count(),
            1,
            "{command:02X?}"
        );
    }
}

#[test]
fn an_error_r_block_is_no_acknowledgment_and_the_block_reported_comes_again() {
    // the handshake is a command of three blocks here (32 bytes each): the card reports the
    // first two right blocks as failed, by its checksum and by the error that names anything
    // else. The device sends each again, and the next only once each was taken.
    let line = Line::new(MockCard::v014(&seed(), b"1234"), &small_blocks(), 40);
    line.with(|peer| {
        peer.faults = Faults {
            bad_checksum: 2,
            other_error: 2,
            let_through: 2,
            ..Faults::default()
        }
    });
    let mut key = SatochipKey::new(T1::new(line.clone(), CLOCK_HZ), Fixed(1));
    use_the_key(&mut key);
    let (faults, violations, card_r) = line.with(|peer| {
        (
            peer.faults.clone(),
            peer.violations.clone(),
            peer.card_r.clone(),
        )
    });
    assert_eq!(faults, Faults::default());
    assert_eq!(violations, Vec::<String>::new());
    // what the card said: R(EDC error) 0x81 and R(other error) 0x82, by the number awaited
    assert!(card_r.contains(&0x81), "{card_r:02X?}");
    assert!(card_r.contains(&0x82), "{card_r:02X?}");
}

#[test]
fn a_card_that_asks_to_start_over_is_answered_the_sizes_start_over_and_the_command_goes_again() {
    // the card asks at the handshake, a command of more than 32 bytes: after the
    // resynchronization the device sends 32 bytes a block until the card raises its size
    // again, and asks for its own size again
    let line = Line::new(MockCard::v014(&seed(), b"1234"), &J3R180, 254);
    line.with(|peer| {
        peer.faults = Faults {
            resync: 1,
            let_through: 2,
            ..Faults::default()
        }
    });
    let mut key = SatochipKey::new(T1::new(line.clone(), CLOCK_HZ), Fixed(1));
    use_the_key(&mut key);
    let (faults, answered, device_resyncs, violations, blocks, gives) = line.with(|peer| {
        (
            peer.faults.clone(),
            peer.card_resyncs_answered,
            peer.resyncs,
            peer.violations.clone(),
            peer.blocks.clone(),
            peer.gives,
        )
    });
    assert_eq!(faults, Faults::default());
    // the device answered the card's S(RESYNCH request) with S(RESYNCH response) 0xE0, and
    // needed no resynchronization of its own
    assert_eq!(answered, 1);
    assert_eq!(device_resyncs, 0);
    assert_eq!(violations, Vec::<String>::new());
    // the handshake (70 bytes) went in blocks of 32 once the exchange started over, until
    // the card raised its size again: the rest in one block
    assert!(blocks.iter().any(|(_, length)| *length == 32), "{blocks:?}");
    assert!(blocks.iter().any(|(_, length)| *length == 38), "{blocks:?}");
    assert_eq!(gives, 254);
}

#[test]
fn a_card_that_ends_the_exchange_is_answered_and_taken_from_cold_next() {
    let line = Line::new(MockCard::v014(&seed(), b"1234"), &J3R180, 254);
    line.with(|peer| peer.faults.abort = 1);
    let mut card = Satochip::new(T1::new(line.clone(), CLOCK_HZ), Fixed(1));
    // S(ABORT request) of the card: the command fails, and the session with it
    assert_eq!(
        card.detect(),
        Err(Error::Transport(TransportError::CommunicationFailed))
    );
    let (answered, cycles, violations) = line.with(|peer| {
        (
            peer.card_aborts_answered,
            peer.power_cycles,
            peer.violations.clone(),
        )
    });
    assert_eq!(answered, 1, "the device did not answer S(ABORT response)");
    assert_eq!(cycles, 1);
    assert_eq!(violations, Vec::<String>::new());
    // the next command takes the card from cold, and goes
    assert!(card.detect().is_ok());
    assert_eq!(line.with(|peer| peer.power_cycles), 2);
}

#[test]
fn the_device_asks_to_start_over_when_nothing_else_helps() {
    // a card that does not take a block it is sent again and again: the device asks to
    // start the exchange over (S(RESYNCH request) 0xC0), the card answers 0xE0, and the
    // command goes again from its first block
    let line = Line::new(MockCard::v014(&seed(), b"1234"), &J3R180, 254);
    // two silences cost more of the patience of the device than it has for one exchange
    line.with(|peer| peer.faults.deaf = 2);
    let mut key = SatochipKey::new(T1::new(line.clone(), CLOCK_HZ), Fixed(1));
    use_the_key(&mut key);
    let (resyncs, violations) = line.with(|peer| (peer.resyncs, peer.violations.clone()));
    assert_eq!(resyncs, 1);
    assert_eq!(violations, Vec::<String>::new());
}

#[test]
fn a_seat_that_is_empty_is_said_and_a_card_that_never_answers_is_given_up() {
    let line = Line::new(MockCard::v014(&seed(), b"1234"), &J3R180, 254);
    line.with(|peer| peer.seated = false);
    let mut transport = T1::new(line.clone(), CLOCK_HZ);
    assert_eq!(
        CardTransport::reset(&mut transport),
        Err(TransportError::CardAbsent)
    );
    // the seat has a card now, which takes no notice of anything
    line.with(|peer| {
        peer.seated = true;
        peer.faults.deaf = u8::MAX;
    });
    assert_eq!(
        transport.transmit(&[
            0x00, 0xA4, 0x04, 0x00, 0x09, 0x53, 0x61, 0x74, 0x6F, 0x43, 0x68, 0x69, 0x70
        ]),
        Err(TransportError::CommunicationFailed)
    );
    // and it did not take the rest of the day: the waits are of the card's clock, and bounded
    let waited = line.with(|peer| peer.now);
    assert!(waited < 10 * 60_000, "waited {waited} ms");
}

/// The resets of the transport take the card from cold every time, a character left in the
/// receiver by an exchange that was cut is dropped before the ATR, and the factory reset of
/// a card of v0.14, which counts power cycles, gets five.
#[test]
fn the_card_is_always_taken_from_cold() {
    let line = Line::new(MockCard::v014(&seed(), b"1234"), &J3R180, 254);
    let mut card = Satochip::new(T1::new(line.clone(), CLOCK_HZ), Fixed(1));
    card.detect().expect("the card");
    let atr = J3R180.to_vec();
    assert_eq!(card.transport().reset(), Ok(atr.clone()));
    // the start of an ATR and a character after it, in the receiver when the supply went
    line.with(|peer| peer.stale = [0x3B, 0x00, 0xFF].into_iter().collect());
    assert_eq!(card.transport().reset(), Ok(atr.clone()));
    assert_eq!(card.transport().reset(), Ok(atr));
    assert_eq!(
        line.with(|peer| (peer.warm_resets, peer.power_cycles)),
        (0, 4)
    );
    card.detect().expect("the card");
    card.verify_pin(b"1234").expect("the PIN");
    card.factory_reset().expect("the reset");
    let (warm, cycles, violations, setup_done) = line.with(|peer| {
        (
            peer.warm_resets,
            peer.power_cycles,
            peer.violations.clone(),
            peer.card.setup_done,
        )
    });
    assert_eq!((warm, cycles), (0, 9));
    assert_eq!(violations, Vec::<String>::new());
    assert!(!setup_done);
}
