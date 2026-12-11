//! The entropy of the chip, for a key the device makes itself: the registers of its
//! generator, behind the decision of `specte_device::entropy`.
//!
//! The STM32F469 generates random numbers in hardware (RM0386, "RNG"): an analog source of
//! noise feeds a generator that needs no seed on this chip, and gives about one 32-bit word
//! every microsecond. It is the board's source of entropy for the wallet, behind
//! `specte_crypto::Entropy`: a wallet that gets none from it refuses to make a key, rather
//! than make one that is not random.
//!
//! What here waits a bounded time, refuses an error and refuses a word of zeroes is decided
//! apart from the registers, where a test of the host can drive them
//! (`rust/board/device/src/entropy.rs`). The registers themselves are the board's alone.

use embassy_stm32::peripherals;
use embassy_time::Instant;
use specte_device::entropy::{Generator, Refusal, Registers, Status};
use stm32_metapac::RNG;

/// The registers of the generator of the chip.
struct Chip;

impl Registers for Chip {
    fn status(&mut self) -> Status {
        let status = RNG.sr().read();
        Status {
            ready: status.drdy(),
            seed_error: status.seis(),
            clock_error: status.ceis(),
        }
    }

    fn data(&mut self) -> u32 {
        RNG.dr().read()
    }

    /// The ticks of the clock of the firmware, which goes on as long as the chip does.
    fn ticks(&mut self) -> u64 {
        Instant::now().as_ticks()
    }

    /// Bring the generator up again: its clock on, its errors cleared, enabled.
    fn restart(&mut self) {
        embassy_stm32::rcc::enable_and_reset::<peripherals::RNG>();
        RNG.cr().modify(|w| w.set_rngen(false));
        RNG.sr().modify(|w| {
            w.set_seis(false);
            w.set_ceis(false);
        });
        RNG.cr().modify(|w| w.set_rngen(true));
    }
}

/// The generator of the chip, brought up when it is made.
pub struct ChipEntropy(Generator<Chip>);

impl ChipEntropy {
    /// Bring the generator up.
    pub fn new() -> ChipEntropy {
        ChipEntropy(Generator::new(Chip))
    }

    /// What the generator is: `Ok` when it gave a word, `Err` with why it did not.
    pub fn state(&self) -> Result<(), Refusal> {
        self.0.state()
    }
}

impl specte_crypto::Entropy for ChipEntropy {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        self.0.fill(bytes)
    }
}
