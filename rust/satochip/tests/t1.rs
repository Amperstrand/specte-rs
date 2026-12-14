//! T=1 end to end against a peer that speaks it for the mock card: the ATR, the PPS, the
//! size the device asks of the card, the chaining of a command and of its answer, and the
//! faults of the line met as the standard says. The peer is the card's side of the line: it
//! takes the characters of the device one by one, makes its blocks, and answers.

use std::collections::VecDeque;
use std::sync::{Arc, Mutex};

use bitcoin::secp256k1::{Message, Secp256k1};
use specte_crypto::{PinCheck, RemoteKey};
use specte_model::RandomBytes;
use specte_satochip::iso7816::{Atr, Characters, T1Bytes, T1};
use specte_satochip::key::SatochipKey;
use specte_satochip::mock::MockCard;
use specte_smartcard::{CardTransport, TransportError};
use specte_wallet::key::HdKey;
use specte_wallet::mnemonic;

const H: u32 = 0x8000_0000;
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
/// The account of the test key on the test network, as `m/84h/1h/0h`.
const ACCOUNT_TPUB: &str =
    "tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M";

/// The ATR of the J3R180 of the bench: T=1 at its defaults (32 bytes a block, LRC), and the
/// guard time it asks for none of.
const J3R180: [u8; 15] = [
    0x3B, 0xD5, 0x18, 0xFF, 0x81, 0x91, 0xFE, 0x1F, 0xC3, 0x80, 0x73, 0xC8, 0x21, 0x10, 0x0A,
];
/// The ATR of a SeedKeeper: T=1 with blocks of 254 bytes, and its waits.
const SEEDKEEPER: [u8; 20] = [
    0x3B, 0xFA, 0x18, 0x00, 0x00, 0x81, 0x31, 0xFE, 0x45, 0x4A, 0x54, 0x61, 0x78, 0x43, 0x6F, 0x72,
    0x65, 0x56, 0x31, 0xB2,
];
/// The clock the board gives the card.
const CLOCK_HZ: u32 = 4_200_000;

/// The J3R180 taking 32 bytes a block: a command of the device goes out in several blocks.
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
    /// The card says it did not take a block it took.
    repeats: u8,
}

struct Peer {
    card: MockCard,
    atr: Vec<u8>,
    /// The size of the information field the card sends.
    chunk: usize,
    to_read: VecDeque<u8>,
    heard: Vec<u8>,
    expected_len: usize,
    /// The number of the I-block of the device the card awaits.
    awaited: u8,
    /// The number of the next I-block of the card.
    number: u8,
    command: Vec<u8>,
    /// The command the card answers once the time it asked for is granted.
    ready: Option<Vec<u8>>,
    /// What is left of an answer in more than one block.
    pending: VecDeque<Vec<u8>>,
    /// The last block the card sent, whole.
    last: Vec<u8>,
    faults: Faults,
    now: u64,
    seated: bool,
    guard: Option<u8>,
    /// The commands the card took whole, in order.
    commands: Vec<Vec<u8>>,
}

fn frame(control: u8, info: &[u8]) -> Vec<u8> {
    let mut block = vec![0x00, control, info.len() as u8];
    block.extend_from_slice(info);
    block.push(block.iter().fold(0, |lrc, byte| lrc ^ byte));
    block
}

fn r_block(ack: bool, number: u8) -> Vec<u8> {
    frame(0x80 | if ack { 0 } else { 1 } | (number << 4), &[])
}

impl Peer {
    fn new(card: MockCard, atr: &[u8], chunk: usize) -> Self {
        Self {
            card,
            atr: atr.to_vec(),
            chunk,
            to_read: VecDeque::new(),
            heard: Vec::new(),
            expected_len: 0,
            awaited: 0,
            number: 0,
            command: Vec::new(),
            ready: None,
            pending: VecDeque::new(),
            last: Vec::new(),
            faults: Faults::default(),
            now: 0,
            seated: true,
            guard: None,
            commands: Vec::new(),
        }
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
        self.to_read.extend(block);
    }

    /// The card's answer to a command it took whole: in blocks of its size, the first one
    /// out now and the rest as the device acknowledges.
    fn answer(&mut self, command: &[u8]) {
        self.commands.push(command.to_vec());
        let Ok(response) = self.card.transmit(command) else {
            return;
        };
        let mut bytes = response.data;
        bytes.extend_from_slice(&response.sw.to_be_bytes());
        let pieces: Vec<&[u8]> = bytes.chunks(self.chunk.max(1)).collect();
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
        // the numbers start over at the next command, as they do for the device
        self.awaited = 0;
        self.number = 0;
    }

    fn take_block(&mut self, block: Vec<u8>) {
        let Some((&checksum, whole)) = block.split_last() else {
            return;
        };
        if whole.len() < 3 || whole.iter().fold(0, |lrc, byte| lrc ^ byte) != checksum {
            self.say(r_block(false, self.awaited));
            return;
        }
        let control = whole[1];
        let info = &whole[3..];
        if control & 0x80 == 0 {
            // an I-block of the device
            if self.faults.deaf > 0 {
                self.faults.deaf -= 1;
                return;
            }
            if self.faults.resync > 0 {
                self.faults.resync -= 1;
                self.command.clear();
                self.awaited = 0;
                self.say(frame(0xC2, &[]));
                return;
            }
            if (control >> 6) & 1 != self.awaited {
                self.say(r_block(false, self.awaited));
                return;
            }
            self.awaited ^= 1;
            self.command.extend_from_slice(info);
            if control & 0x20 != 0 {
                if self.faults.repeats > 0 {
                    self.faults.repeats -= 1;
                    self.say(r_block(true, self.awaited ^ 1));
                    return;
                }
                self.say(r_block(true, self.awaited));
                return;
            }
            let command = std::mem::take(&mut self.command);
            if self.faults.wtx > 0 {
                self.faults.wtx -= 1;
                self.ready = Some(command);
                self.say(frame(0xC3, &[3]));
                return;
            }
            self.answer(&command);
        } else if control & 0xC0 == 0x80 {
            // an R-block: the next piece of the answer when it is acknowledged, the last one again
            let number = (control >> 4) & 1;
            let nack = control & 0x01 != 0;
            let next = self
                .pending
                .front()
                .is_some_and(|next| number == (next[1] >> 6) & 1);
            if !nack && next {
                let next = self.pending.pop_front().expect("the front");
                self.say(next);
                return;
            }
            if !self.last.is_empty() && (nack || self.pending.is_empty()) {
                self.say(self.last.clone());
            }
        } else {
            match (control, info) {
                (0xC2, _) => {
                    self.say(frame(0xE2, &[]));
                    self.awaited = 0;
                    self.command.clear();
                }
                (0xC1, [size]) => self.say(frame(0xE1, &[*size])),
                (0xE3, [_]) => {
                    if let Some(command) = self.ready.take() {
                        self.answer(&command);
                    }
                }
                _ => {}
            }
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
        let atr = peer.atr.clone();
        peer.to_read.clear();
        peer.to_read.extend(atr);
        peer.heard.clear();
        peer.expected_len = 0;
        peer.awaited = 0;
        peer.number = 0;
        peer.command.clear();
        peer.ready = None;
        peer.pending.clear();
        Ok(())
    }

    fn deactivate(&mut self) {
        let mut peer = self.0.lock().expect("the peer");
        let _ = peer.card.reset();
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
        }
    });
    let transport = T1::new(line.clone(), CLOCK_HZ);
    let mut key = SatochipKey::new(transport, Fixed(1));
    key.verify_pin(b"1234").expect("the PIN");
    key.fingerprint().expect("the fingerprint");
    key.extended_public(&[84 + H, 1 + H, H])
        .expect("the account");
    key.sign_hash(&[84 + H, 1 + H, H, 0, 0], &[0xCD; 32])
        .expect("a signature");
    let (commands, faults) = line.with(|peer| (peer.commands.clone(), peer.faults.clone()));
    // every fault was met on the way
    assert_eq!(faults, Faults::default());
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
fn a_seat_that_is_empty_is_said_and_a_card_that_never_answers_is_given_up() {
    let line = Line::new(MockCard::v014(&seed(), b"1234"), &J3R180, 254);
    line.with(|peer| peer.seated = false);
    let mut transport = T1::new(line.clone(), CLOCK_HZ);
    assert_eq!(
        CardTransport::reset(&mut transport),
        Err(TransportError::CardAbsent)
    );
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
