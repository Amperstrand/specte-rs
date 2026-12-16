//! A key the device makes comes from the entropy of the chip, whole or not at all
//! (`INV.entropy-whole-or-none`), from the registers to the words: the generator of the
//! device crate on registers a script drives, behind the seam of the wallet
//! (`specte_crypto::Entropy`).
//!
//! The decision alone, on what the registers give, is `rust/board/device/src/entropy.rs`
//! and its tests. Here the wallet refuses a key from a generator that gives nothing, that
//! reports an error, that gives a word of zeroes, or that stops in the middle of a fill; and
//! the key made after a fill that stopped comes from words of its own alone. The registers
//! themselves are the firmware's, and only the board has them.

use specte_crypto::{Entropy, Network, RealCrypto};
use specte_device::entropy::{Generator, Registers, Status, WORD_WAIT};
use specte_model::Crypto;
use std::vec::Vec;

/// A generator that says a word is ready and reports nothing.
const READY: Status = Status {
    ready: true,
    seed_error: false,
    clock_error: false,
};
/// A generator that says nothing: no word, no error. One without a clock reads so.
const IDLE: Status = Status {
    ready: false,
    seed_error: false,
    clock_error: false,
};
/// A generator that reports a seed error.
const FAILED: Status = Status {
    ready: false,
    seed_error: true,
    clock_error: false,
};

/// Eight words no generator gives twice.
const WORDS: [u32; 8] = [
    0x1111_1111,
    0x2222_2222,
    0x3333_3333,
    0x4444_4444,
    0x5555_5555,
    0x6666_6666,
    0x7777_7777,
    0x8888_8888,
];

/// What the wallet says when its source gave nothing.
const NO_ENTROPY: &str = "error: Device has no source of entropy";

/// Registers that do what a script says: `status` answers from `script` in order and the
/// last answer for ever, `data` from `words` in order and the last word for ever. The clock
/// goes a wait's worth of ticks forward at every reading, so that a generator that says
/// nothing is given up at the second.
struct Scripted {
    script: Vec<Status>,
    words: Vec<u32>,
    said: usize,
    given: usize,
    ticks: u64,
}

impl Registers for Scripted {
    fn status(&mut self) -> Status {
        let at = self.said.min(self.script.len() - 1);
        self.said += 1;
        assert!(
            self.said <= 8 * WORD_WAIT as usize,
            "the generator asks its registers for ever: {} readings",
            self.said
        );
        self.script[at]
    }

    fn data(&mut self) -> u32 {
        let at = self.given.min(self.words.len() - 1);
        self.given += 1;
        self.words[at]
    }

    fn ticks(&mut self) -> u64 {
        self.ticks += WORD_WAIT;
        assert!(
            self.ticks < 256 * WORD_WAIT,
            "the generator waits for ever: the clock was asked {} ticks",
            self.ticks
        );
        self.ticks
    }

    fn restart(&mut self) {}
}

/// The generator behind the seam of the wallet.
struct Source(Generator<Scripted>);

impl Entropy for Source {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        self.0.fill(bytes)
    }
}

/// A wallet on `regtest` whose entropy comes from the script.
fn wallet_of(script: &[Status], words: &[u32]) -> RealCrypto {
    let registers = Scripted {
        script: script.to_vec(),
        words: words.to_vec(),
        said: 0,
        given: 0,
        ticks: 0,
    };
    RealCrypto::with_entropy(
        Network::Regtest,
        Box::new(Source(Generator::new(registers))),
    )
}

/// A source that gives the same bytes to every fill.
struct Fixed(Vec<u8>);

impl Entropy for Fixed {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        if bytes.len() > self.0.len() {
            return false;
        }
        bytes.copy_from_slice(&self.0[..bytes.len()]);
        true
    }
}

/// The words a key of twelve is made from when the source gives exactly these bytes.
fn words_of(bytes: &[u8]) -> String {
    let mut wallet = RealCrypto::with_entropy(Network::Regtest, Box::new(Fixed(bytes.to_vec())));
    wallet.generate(12).expect("a key of 12 words")
}

/// The bytes of words as the generator fills them: four bytes a word.
fn bytes_of(words: &[u32]) -> Vec<u8> {
    words.iter().flat_map(|word| word.to_ne_bytes()).collect()
}

/// A generator that never gives a word refuses the key, and keeps refusing it.
#[test]
fn a_key_is_not_made_from_a_generator_that_gives_no_word() {
    let mut wallet = wallet_of(&[IDLE], &WORDS);
    assert_eq!(wallet.generate(12), Err(NO_ENTROPY.to_string()));
    assert!(!wallet.has_key(), "no key was made");
    assert_eq!(
        wallet.generate(24),
        Err(NO_ENTROPY.to_string()),
        "and the next one is refused as the first"
    );
}

/// A generator that reports an error refuses the key: from the start, beside a word, right
/// after one, and in the middle of a fill.
#[test]
fn a_key_is_not_made_from_a_generator_that_reports_an_error() {
    let mut wallet = wallet_of(&[FAILED], &WORDS);
    assert_eq!(wallet.generate(12), Err(NO_ENTROPY.to_string()));
    assert!(!wallet.has_key());

    // the start reads the status twice around the word it discards, the first group twice
    // around its own; the third reading of the fill reports the error
    let script = [READY, READY, READY, READY, FAILED, READY];
    let mut wallet = wallet_of(&script, &WORDS);
    assert_eq!(
        wallet.generate(12),
        Err(NO_ENTROPY.to_string()),
        "not at all: a key of 12 words takes four words, and the third was not given"
    );
    assert!(!wallet.has_key());

    // a word ready and an error at one reading: the error wins, and the word is not taken
    let now = Status {
        ready: true,
        ..FAILED
    };
    let mut wallet = wallet_of(&[now], &WORDS);
    assert_eq!(
        wallet.generate(12),
        Err(NO_ENTROPY.to_string()),
        "a word the generator reports an error beside makes no key"
    );
    assert!(!wallet.has_key());

    // the error comes right after the word: the word is one not to use
    let script = [READY, READY, READY, FAILED, READY];
    let mut wallet = wallet_of(&script, &WORDS);
    assert_eq!(
        wallet.generate(12),
        Err(NO_ENTROPY.to_string()),
        "a word read just before an error makes no key"
    );
    assert!(!wallet.has_key());
}

/// A word of zeroes is not entropy: at the first group of a fill, or in the middle of one.
#[test]
fn a_key_is_not_made_from_a_word_of_zeroes() {
    // the start discards the first word, whatever it is; the second is the first of the fill
    let mut wallet = wallet_of(&[READY], &[0x1111_1111, 0, 0x2222_2222]);
    assert_eq!(wallet.generate(12), Err(NO_ENTROPY.to_string()));
    assert!(!wallet.has_key());

    let mut wallet = wallet_of(&[READY], &[0x1111_1111, 0x2222_2222, 0, 0x3333_3333]);
    assert_eq!(
        wallet.generate(12),
        Err(NO_ENTROPY.to_string()),
        "not at all: the word that came before the zeroes makes no key"
    );
    assert!(!wallet.has_key());
}

/// After a fill that stopped the generator is started over, and the next key comes from
/// words of its own alone: not from the word the stopped fill had taken, and not from the
/// word the start-over discarded.
#[test]
fn after_a_fill_that_stopped_the_next_key_comes_from_fresh_words_alone() {
    // the start takes the first word; the key asks four: the second comes, the third finds
    // the error; the start-over discards one; the next key takes the four after
    let script = [READY, READY, READY, READY, FAILED, READY];
    let mut wallet = wallet_of(&script, &WORDS);
    assert_eq!(wallet.generate(12), Err(NO_ENTROPY.to_string()));
    assert!(!wallet.has_key());
    let made = wallet.generate(12).expect("the generator came back");
    assert_eq!(made.split_whitespace().count(), 12);

    assert_eq!(
        made,
        words_of(&bytes_of(&WORDS[3..7])),
        "the key is the one made of the four fresh words alone"
    );
    assert_ne!(
        made,
        words_of(&bytes_of(&WORDS[1..5])),
        "and not the one made of the word the stopped fill had taken first"
    );
}
