//! The entropy of the chip, for a key the device makes itself.
//!
//! The STM32F469 generates random numbers in hardware (RM0386, "RNG"): an analog source of
//! noise feeds a generator that needs no seed on this chip, and gives about one 32-bit word
//! every microsecond. It is the board's source of entropy for the wallet, behind
//! `specte_crypto::Entropy`: a wallet that gets none from it refuses to make a key, rather
//! than make one that is not random.
//!
//! Everything here waits a bounded time. A generator without a clock, one that reports an
//! error, or one that gives a word of zeroes, is refused and the device stays up to say so.

use core::cell::RefCell;

use embassy_stm32::peripherals;
use embassy_time::{Duration, Instant};
use stm32_metapac::RNG;

/// How long to wait for one word of random data: the generator gives about one every
/// microsecond, so this is fifty thousand of them.
const WORD_WAIT: Duration = Duration::from_millis(50);

/// The generator of the chip, brought up when it is made. `Err` says why it cannot be used.
pub struct ChipEntropy(RefCell<Result<(), &'static str>>);

impl ChipEntropy {
    /// Bring the generator up: its clock on, its errors cleared, the first word discarded
    /// as the manual says.
    pub fn new() -> ChipEntropy {
        ChipEntropy(RefCell::new(Self::start()))
    }

    /// What the generator is: `Ok` when it gave a word, `Err` with why it did not.
    pub fn state(&self) -> Result<(), &'static str> {
        *self.0.borrow()
    }

    fn start() -> Result<(), &'static str> {
        embassy_stm32::rcc::enable_and_reset::<peripherals::RNG>();
        RNG.cr().modify(|w| w.set_rngen(false));
        RNG.sr().modify(|w| {
            w.set_seis(false);
            w.set_ceis(false);
        });
        RNG.cr().modify(|w| w.set_rngen(true));
        // the first word after the generator is enabled is not given out, whatever it is:
        // only what is given out has to be entropy
        Self::ready().map(|_| ())
    }

    /// One word the generator says is ready, or why none came: an error the generator
    /// reports, or no word in time.
    fn ready() -> Result<u32, &'static str> {
        let deadline = Instant::now() + WORD_WAIT;
        loop {
            let status = RNG.sr().read();
            if status.seis() || status.ceis() {
                return Err("the generator reports an error");
            }
            if status.drdy() {
                let word = RNG.dr().read();
                // the status once more, after the data: an error that came between the two
                // readings is not in the first, and leaves the word one not to use
                let after = RNG.sr().read();
                if after.seis() || after.ceis() {
                    return Err("the generator reports an error");
                }
                return Ok(word);
            }
            if Instant::now() >= deadline {
                return Err("the generator gives no word");
            }
        }
    }

    /// One word of random data, or why none came: what [`Self::ready`] says, or a word of
    /// zeroes. Thirty-two zero bits are not entropy, whatever put them there; the HAL
    /// refuses them too (embassy-stm32 0.6.0, `src/rng.rs`).
    fn word() -> Result<u32, &'static str> {
        match Self::ready()? {
            0 => Err("the generator gives a word of zeroes"),
            word => Ok(word),
        }
    }
}

impl specte_crypto::Entropy for ChipEntropy {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        let Ok(mut up) = self.0.try_borrow_mut() else {
            // asked while it is asked: one task fills, and this is not it
            return false;
        };
        if up.is_err() {
            return false;
        }
        // a group of four bytes takes a word, a group short of four the first bytes of one
        let mut fill = |group: &mut [u8]| -> bool {
            let word = match Self::word() {
                Ok(word) => word.to_ne_bytes(),
                Err(_) => {
                    // the generator is started over, for the next time it is asked
                    *up = Self::start();
                    return false;
                }
            };
            let take = group.len();
            group.copy_from_slice(&word[..take]);
            true
        };
        let (groups, rest) = bytes.as_chunks_mut::<4>();
        for group in groups {
            if !fill(group) {
                return false;
            }
        }
        rest.is_empty() || fill(rest)
    }
}
