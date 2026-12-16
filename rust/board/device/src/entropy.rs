//! The generator of the chip, apart from its registers (`INV.entropy-whole-or-none`): what
//! is entropy and what is refused is decided here, on what the registers give, so that a
//! test gives what it wants and the firmware gives its registers
//! (`rust/board/firmware/src/entropy.rs`). Nothing here knows hardware.
//!
//! A key the device makes comes from the entropy of the chip, whole or not at all. A fill
//! gives every byte it is asked for, or says that it gave none: then the buffer is left as
//! zeros, the generator is started over, and the wallet refuses to make a key (the
//! `specte_crypto::Entropy` seam, `RealCrypto::generate`).
//!
//! Everything here waits a bounded time. A generator without a clock, one that reports an
//! error, or one that gives a word of zeroes, is refused and the device stays up to say so.

use core::cell::RefCell;

/// What the registers of the generator say at one reading.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Status {
    /// A word is ready to be read.
    pub ready: bool,
    /// The generator reports a seed error.
    pub seed_error: bool,
    /// The generator reports a clock error.
    pub clock_error: bool,
}

/// Why the generator gave no word.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Refusal {
    /// The generator reports an error, before the word or after it.
    Reported,
    /// The word it gave is all zeroes: thirty-two zero bits are not entropy, whatever put
    /// them there.
    ZeroWord,
    /// No word in the time it waits for one.
    NoWord,
}

impl Refusal {
    /// What the device says of it (the `entropy` field of `!identity`, said at boot).
    pub fn say(self) -> &'static str {
        match self {
            Refusal::Reported => "the generator reports an error",
            Refusal::ZeroWord => "the generator gives a word of zeroes",
            Refusal::NoWord => "the generator gives no word",
        }
    }
}

impl Status {
    /// The generator reports an error.
    fn reports(self) -> bool {
        self.seed_error || self.clock_error
    }
}

/// The registers of the generator, as the decision needs them: the firmware gives its own,
/// a test what it wants.
pub trait Registers {
    /// The status of the generator, as it is now.
    fn status(&mut self) -> Status;
    /// The word that is ready.
    fn data(&mut self) -> u32;
    /// How late it is, in ticks of a clock that goes on.
    fn ticks(&mut self) -> u64;
    /// Start the generator over: its errors cleared, giving words again from the first.
    fn restart(&mut self);
}

/// How long to wait for one word of random data, in ticks: the generator gives about one word
/// every microsecond, so this is fifty thousand of them.
pub const WORD_WAIT: u64 = 50_000;

/// One word the generator says is ready, or why none came: an error read before the word or
/// after it refuses the word, and a generator that gives no word in [`WORD_WAIT`] ticks is
/// refused. The word itself is not looked at here: [`word`] is.
pub fn ready<R: Registers + ?Sized>(registers: &mut R) -> Result<u32, Refusal> {
    let began = registers.ticks();
    loop {
        let status = registers.status();
        if status.reports() {
            return Err(Refusal::Reported);
        }
        if status.ready {
            let word = registers.data();
            // the status once more, after the data: an error that came between the two
            // readings is not in the first, and leaves the word one not to use
            let after = registers.status();
            if after.reports() {
                return Err(Refusal::Reported);
            }
            return Ok(word);
        }
        if registers.ticks().wrapping_sub(began) >= WORD_WAIT {
            return Err(Refusal::NoWord);
        }
    }
}

/// One word of random data, or why none came: what [`ready`] says, or a word of zeroes.
pub fn word<R: Registers + ?Sized>(registers: &mut R) -> Result<u32, Refusal> {
    match ready(registers)? {
        0 => Err(Refusal::ZeroWord),
        word => Ok(word),
    }
}

/// Bring the generator up and say what it is. The first word after the generator is enabled
/// is not given out, whatever it is: only what is given out has to be entropy.
fn start<R: Registers + ?Sized>(registers: &mut R) -> Result<(), Refusal> {
    registers.restart();
    ready(registers).map(|_| ())
}

/// Fill one group of bytes from one word. On a refusal the generator is started over, for
/// the next time it is asked.
fn filled<R: Registers + ?Sized>(
    group: &mut [u8],
    registers: &mut R,
    state: &mut Result<(), Refusal>,
) -> bool {
    let word = match word(registers) {
        Ok(word) => word.to_ne_bytes(),
        Err(_) => {
            *state = start(registers);
            return false;
        }
    };
    group.copy_from_slice(&word[..group.len()]);
    true
}

/// The generator of the chip behind its registers, brought up when it is made and asked a
/// word at a time. It is `Send` where its registers are, and it is not shared: asked while
/// it is asked, it refuses.
pub struct Generator<R: Registers> {
    registers: RefCell<R>,
    /// What the generator is: `Ok` when it gave a word, `Err` with why it did not.
    state: RefCell<Result<(), Refusal>>,
}

impl<R: Registers> Generator<R> {
    /// Bring the generator up: its errors cleared, the first word discarded as the manual
    /// says. [`Self::state`] says whether it gave a word.
    pub fn new(registers: R) -> Generator<R> {
        let mut registers = registers;
        let state = start(&mut registers);
        Generator {
            registers: RefCell::new(registers),
            state: RefCell::new(state),
        }
    }

    /// What the generator is: `Ok` when it gave a word, `Err` with why it did not.
    pub fn state(&self) -> Result<(), Refusal> {
        *self.state.borrow()
    }

    /// Entropy, whole or not at all: every byte of `bytes` from a word the generator said
    /// was ready, or `false` and `bytes` as zeros. A word that does not come starts the
    /// generator over, for the next time it is asked; a generator that did not come up
    /// refuses for good.
    pub fn fill(&self, bytes: &mut [u8]) -> bool {
        let whole = self.whole(bytes);
        if !whole {
            // not at all: what this call wrote stays in no buffer
            bytes.fill(0);
        }
        whole
    }

    /// Whether every byte of `bytes` was filled.
    fn whole(&self, bytes: &mut [u8]) -> bool {
        let Ok(mut registers) = self.registers.try_borrow_mut() else {
            // asked while it is asked: one task fills, and this is not it
            return false;
        };
        let Ok(mut state) = self.state.try_borrow_mut() else {
            return false;
        };
        if state.is_err() {
            return false;
        }
        // a group of four bytes takes a word, a group short of four the first bytes of one
        let whole = {
            let (groups, rest) = bytes.as_chunks_mut::<4>();
            groups
                .iter_mut()
                .all(|group| filled(group, &mut *registers, &mut *state))
                && (rest.is_empty() || filled(rest, &mut *registers, &mut *state))
        };
        whole
    }

    /// The registers, for the tests of this crate alone.
    #[cfg(test)]
    pub(crate) fn registers(&self) -> core::cell::RefMut<'_, R> {
        self.registers.borrow_mut()
    }
}

#[cfg(test)]
mod tests {
    use super::{ready, word, Generator, Registers, Status, WORD_WAIT};

    /// How far the clock of one script runs, and how many times its status is read. A
    /// generator that waits for ever fails here, in words, where on the board the firmware
    /// would hang: it asks its clock for ever, or, if it never asks it, its status. Both
    /// are far past what any test asks of a script, and short of for ever.
    const CLOCK_LIMIT: u64 = 256 * WORD_WAIT;
    const READINGS: usize = 64 * WORD_WAIT as usize;
    use crate::entropy::Refusal;
    use std::cell::{Cell, RefCell};
    use std::rc::{Rc, Weak};
    use std::thread_local;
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
    /// A generator that reports a clock error.
    const UNCLOCKED: Status = Status {
        ready: false,
        seed_error: false,
        clock_error: true,
    };

    /// Registers that do what a script says: `status` answers from `script` in order and
    /// the last answer for ever, `data` from `words` in order and the last word for ever.
    /// The clock goes `step` ticks forward at every reading of it.
    struct Scripted {
        script: Vec<Status>,
        words: Vec<u32>,
        step: u64,
        said: usize,
        given: Vec<u32>,
        ticks: u64,
        restarts: usize,
    }

    impl Scripted {
        fn new(script: &[Status], words: &[u32]) -> Scripted {
            Scripted {
                script: script.to_vec(),
                words: words.to_vec(),
                step: 1,
                said: 0,
                given: Vec::new(),
                ticks: 0,
                restarts: 0,
            }
        }
    }

    impl Registers for Scripted {
        fn status(&mut self) -> Status {
            let at = self.said.min(self.script.len() - 1);
            self.said += 1;
            assert!(
                self.said <= READINGS,
                "the generator asks its registers for ever: {} readings",
                self.said
            );
            self.script[at]
        }

        fn data(&mut self) -> u32 {
            let at = self.given.len().min(self.words.len() - 1);
            let word = self.words[at];
            self.given.push(word);
            word
        }

        fn ticks(&mut self) -> u64 {
            self.ticks += self.step;
            assert!(
                self.ticks < CLOCK_LIMIT,
                "the generator waits for ever: the clock was asked {} ticks",
                self.ticks
            );
            self.ticks
        }

        fn restart(&mut self) {
            self.restarts += 1;
        }
    }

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

    /// The bytes of words as the generator fills them: four bytes a word, as the chip and
    /// the host both write them.
    fn bytes_of(words: &[u32]) -> Vec<u8> {
        words.iter().flat_map(|word| word.to_ne_bytes()).collect()
    }

    /// Registers that give a word at every reading.
    fn giving() -> Scripted {
        Scripted::new(&[READY], &WORDS)
    }

    #[test]
    fn a_word_that_is_ready_and_not_zeroes_is_entropy() {
        let mut registers = Scripted::new(&[READY], &[0x1234_5678]);
        assert_eq!(word(&mut registers), Ok(0x1234_5678));
    }

    /// A generator without a clock never says a word: the wait ends, and says so. Its word
    /// is not read for it.
    #[test]
    fn a_generator_without_a_clock_is_refused_in_bounded_time() {
        let mut registers = Scripted::new(&[IDLE], &[0x1234_5678]);
        assert_eq!(word(&mut registers), Err(Refusal::NoWord));
        assert!(
            WORD_WAIT <= registers.ticks && registers.ticks <= WORD_WAIT + 1,
            "the wait is {} ticks",
            registers.ticks
        );
        assert!(
            registers.given.is_empty(),
            "no word is read from a generator that says none is ready"
        );
    }

    #[test]
    fn an_error_is_refused_before_its_word() {
        // a word ready and an error at once: the error wins, and the word is not read
        let now = Status {
            ready: true,
            ..FAILED
        };
        let mut registers = Scripted::new(&[now], &[0x1234_5678]);
        assert_eq!(word(&mut registers), Err(Refusal::Reported));
        assert!(registers.given.is_empty());
        let mut registers = Scripted::new(&[UNCLOCKED], &[0x1234_5678]);
        assert_eq!(
            word(&mut registers),
            Err(Refusal::Reported),
            "a clock error too"
        );
    }

    #[test]
    fn an_error_that_comes_after_the_word_refuses_it() {
        let mut registers = Scripted::new(&[READY, FAILED], &[0x1234_5678]);
        assert_eq!(word(&mut registers), Err(Refusal::Reported));
    }

    #[test]
    fn a_word_of_zeroes_is_not_entropy() {
        let mut registers = Scripted::new(&[READY], &[0]);
        assert_eq!(
            ready(&mut registers),
            Ok(0),
            "a word of zeroes is a word the generator says is ready"
        );
        let mut registers = Scripted::new(&[READY], &[0]);
        assert_eq!(
            word(&mut registers),
            Err(Refusal::ZeroWord),
            "and not entropy"
        );
    }

    /// The word of the start is discarded whatever it is: a word of zeroes there is not
    /// refused, and is not given out either.
    #[test]
    fn the_first_word_after_the_start_is_not_given_out() {
        let generator = Generator::new(Scripted::new(&[READY], &[0, 0x1111_1111, 0x2222_2222]));
        assert_eq!(generator.state(), Ok(()));
        let mut bytes = [0xaa; 8];
        assert!(generator.fill(&mut bytes));
        assert_eq!(bytes, [0x11, 0x11, 0x11, 0x11, 0x22, 0x22, 0x22, 0x22]);
    }

    #[test]
    fn a_group_short_of_four_takes_the_first_bytes_of_a_word() {
        let generator = Generator::new(giving());
        let mut bytes = [0xaa; 6];
        assert!(generator.fill(&mut bytes));
        assert_eq!(bytes, [0x22, 0x22, 0x22, 0x22, 0x33, 0x33]);
        assert_eq!(generator.registers().given, WORDS[..3]);
    }

    /// A fill of nothing is whole.
    #[test]
    fn nothing_asked_is_nothing_refused() {
        let generator = Generator::new(giving());
        assert!(generator.fill(&mut []));
        assert_eq!(generator.registers().given, WORDS[..1]);
    }

    /// A generator that did not come up refuses for good, and writes nothing.
    #[test]
    fn a_generator_that_did_not_come_up_refuses_for_good() {
        let generator = Generator::new(Scripted::new(&[IDLE], &WORDS));
        assert_eq!(generator.state(), Err(Refusal::NoWord));
        let mut bytes = [0xaa; 4];
        assert!(!generator.fill(&mut bytes));
        assert_eq!(bytes, [0; 4], "nothing stays of a refused fill");
        assert!(!generator.fill(&mut bytes));
        assert!(generator.registers().given.is_empty());
    }

    /// A generator that stops in the middle of a fill gives nothing: the word it gave
    /// first stays in no buffer, and it is started over.
    #[test]
    fn a_generator_that_stops_in_the_middle_of_a_fill_gives_nothing() {
        // the start reads the status twice around the first word, the first group as often
        // around the second; then the generator says nothing for ever
        let generator = Generator::new(Scripted::new(&[READY, READY, READY, READY, IDLE], &WORDS));
        assert_eq!(generator.state(), Ok(()));
        let mut bytes = [0xaa; 8];
        assert!(!generator.fill(&mut bytes));
        assert_eq!(
            bytes, [0; 8],
            "the word that came before the stop is not left in the buffer"
        );
        let registers = generator.registers();
        assert_eq!(registers.given, WORDS[..2], "one word came before the stop");
        assert_eq!(
            registers.restarts, 2,
            "started over at its making, and once more for the next time it is asked"
        );
        // the start-over got no word either: the generator stays refused
        drop(registers);
        assert_eq!(generator.state(), Err(Refusal::NoWord));
        assert!(!generator.fill(&mut bytes));
    }

    /// After a fill that stopped the generator is started over, and the next fill takes
    /// words of its own alone: not the word the stopped fill had taken, and not the word
    /// the start-over discarded.
    #[test]
    fn after_a_fill_that_stopped_the_next_takes_fresh_words_alone() {
        let generator = Generator::new(Scripted::new(
            &[READY, READY, READY, READY, FAILED, READY],
            &WORDS,
        ));
        let mut bytes = [0xaa; 8];
        assert!(
            !generator.fill(&mut bytes),
            "the second group finds the error"
        );
        assert_eq!(bytes, [0; 8]);
        assert_eq!(generator.state(), Ok(()), "the start-over had a word");
        assert_eq!(
            generator.registers().given,
            WORDS[..3],
            "one came in the fill, then the error; the start-over discarded one"
        );

        let mut bytes = [0xaa; 8];
        assert!(generator.fill(&mut bytes));
        assert_eq!(bytes.to_vec(), bytes_of(&WORDS[3..5]));
    }

    /// Asked from inside its own ask, the generator refuses: one task fills.
    #[test]
    fn asked_while_it_is_asked_it_refuses() {
        thread_local! {
            static ANSWER: Cell<Option<(bool, [u8; 4])>> = const { Cell::new(None) };
        }
        /// Registers that ask the generator again while it asks them.
        struct Again(RefCell<Option<Weak<Generator<Again>>>>);
        impl Registers for Again {
            fn status(&mut self) -> Status {
                READY
            }
            fn data(&mut self) -> u32 {
                let mut bytes = [0xaa; 4];
                if let Some(again) = self.0.borrow().as_ref().and_then(|it| it.upgrade()) {
                    ANSWER.with(|answer| answer.set(Some((again.fill(&mut bytes), bytes))));
                }
                0x1234_5678
            }
            fn ticks(&mut self) -> u64 {
                0
            }
            fn restart(&mut self) {}
        }
        let generator = Rc::new(Generator::new(Again(RefCell::new(None))));
        *generator.registers().0.borrow_mut() = Some(Rc::downgrade(&generator));
        assert!(generator.fill(&mut [0; 8]));
        // the fill from inside found the registers taken: it is refused, and leaves zeros
        let answered = ANSWER.with(|answer| answer.take());
        assert_eq!(answered, Some((false, [0; 4])));
    }
}
