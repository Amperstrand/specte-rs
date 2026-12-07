//! What the device does with a touch and with a line from the harness.
//!
//! Nothing here knows the board, the transport or the toolkit, so the host runs the
//! same code in tests that the board runs.

#![no_std]
#![forbid(unsafe_code)]

/// The unit tests run on the host and may use `std`.
#[cfg(test)]
extern crate std;

pub mod lines;
pub mod pointer;
