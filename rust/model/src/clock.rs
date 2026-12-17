//! The time the model needs: the `Clock` it asks for, and the clock of the host.

// -------------------------------------------------------------------- clock
/// The time the model needs: the timing of an animated signed-transaction QR code
/// ([`crate::Model::signed_psbt_frame`]), and the fallback seed of a shuffled keypad when the model has
/// no [`crate::RandomBytes`] source or when that source returns `false`. With the `std` feature the model
/// reads the system clock (`SystemClock`); without it there is no clock to read and the caller
/// supplies one in [`crate::Model::with_clock`] (or [`crate::Model::with_crypto`], [`crate::Model::with_storage`],
/// [`crate::Model::with_random_bytes`]).
///
/// The model asks for a `Send` clock: the simulator shares one model between its threads.
pub trait Clock: Send {
    /// Nanoseconds since the Unix epoch, or any other number that changes on every call.
    fn now_ns(&mut self) -> u64;
}

/// The clock of the host: the system clock (`std` only).
#[cfg(feature = "std")]
pub struct SystemClock;

#[cfg(feature = "std")]
impl Clock for SystemClock {
    fn now_ns(&mut self) -> u64 {
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos() as u64)
            .unwrap_or(0)
    }
}
