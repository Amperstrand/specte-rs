//! What the device does with a touch and with a line from the harness.
//!
//! Nothing here knows the board, the transport or the toolkit, so the host runs the
//! same code in tests that the board runs.

#![no_std]
#![forbid(unsafe_code)]
// the session holds the model, and the model is made of strings and maps
extern crate alloc;

/// The unit tests run on the host and may use `std`.
#[cfg(test)]
extern crate std;

mod board;
pub mod entropy;
pub mod frame;
pub mod gm65;
pub mod identity;
pub mod lines;
pub mod pointer;
pub mod scanner;
pub mod session;
pub mod slot;
pub mod tap;
pub mod timed;
pub mod wallet;
pub mod wire;

pub use frame::{Frame, Geometry};
pub use scanner::{Scanner, ScannerSaid, ScannerTold};
pub use session::{display_of, Board, Flow, Frontend, Session, KRUX_NOT_BUILT, SEEDSIGNER_NOT_BUILT};
pub use wallet::WalletMode;
