//! The entropy of the chip, for a key the device makes itself and for the shuffled PIN keypad:
//! the registers of its generator, behind the decision of `specte_device::entropy`.
//!
//! The STM32F469 generates random numbers in hardware (RM0386, "RNG"): an analog source of
//! noise feeds a generator that needs no seed on this chip, and gives about one 32-bit word
//! every microsecond. One generator is brought up at boot and shared through
//! [`SharedChipEntropy`] between the wallet (`specte_crypto::Entropy`, where a refusal stops key
//! generation) and the model's PIN keypad (`specte_model::RandomBytes`, where a refusal falls
//! back to the boot clock).
//!
//! The generator is wired whatever the features (the owner's decision of 2026-12-13, #50
//! `7680190870`): without the feature `wallet` the firmware has no wallet, and the generator
//! feeds the keypad alone.
//!
//! What here waits a bounded time, refuses an error and refuses a word of zeroes is decided
//! apart from the registers, where a test of the host can drive them
//! (`rust/board/device/src/entropy.rs`). The registers themselves are the board's alone.

use embassy_stm32::peripherals;
use embassy_sync::blocking_mutex::raw::CriticalSectionRawMutex;
use embassy_sync::mutex::Mutex;
use embassy_time::Instant;
use specte_device::entropy::{Generator, Refusal, Registers, Status};
use static_cell::StaticCell;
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

    /// Fill `bytes` from the generator, or leave them zeroed and return `false`.
    pub fn fill(&self, bytes: &mut [u8]) -> bool {
        self.0.fill(bytes)
    }
}

#[cfg(feature = "wallet")]
impl specte_crypto::Entropy for ChipEntropy {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        ChipEntropy::fill(self, bytes)
    }
}

/// Static storage for one shared [`ChipEntropy`].
pub type SharedCell = StaticCell<Mutex<CriticalSectionRawMutex, ChipEntropy>>;

/// One generator of the chip shared between the wallet (where the build has it) and the
/// model's shuffled keypad.
///
/// The mutex holds its critical section only while toggling the lock flag, never while waiting on
/// the RNG registers. Asked while already held, it leaves `bytes` zeroed and returns `false`,
/// preserving the whole-or-none invariant (`specte_device::entropy`).
#[derive(Clone, Copy)]
pub struct SharedChipEntropy(&'static Mutex<CriticalSectionRawMutex, ChipEntropy>);

impl SharedChipEntropy {
    /// Place `entropy` into static storage and return a copyable handle to it.
    pub fn share(cell: &'static SharedCell, entropy: ChipEntropy) -> Self {
        Self(cell.init(Mutex::new(entropy)))
    }

    /// Fill `bytes` from the shared generator, or leave them zeroed and return `false`.
    pub fn fill(&self, bytes: &mut [u8]) -> bool {
        let Ok(guard) = self.0.try_lock() else {
            bytes.fill(0);
            return false;
        };
        guard.fill(bytes)
    }
}

#[cfg(feature = "wallet")]
impl specte_crypto::Entropy for SharedChipEntropy {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        SharedChipEntropy::fill(self, bytes)
    }
}

impl specte_model::RandomBytes for SharedChipEntropy {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        SharedChipEntropy::fill(self, bytes)
    }
}
