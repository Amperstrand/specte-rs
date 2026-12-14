//! The Satochip applet of a JavaCard, behind the `CardTransport` of `specte-smartcard`.
//!
//! The seed never leaves the card: the device asks it for extended public keys (BIP-32) and
//! for signatures over the 32-byte digests of a transaction, inside the secure channel of
//! the applet. The client speaks protocol v0.14 and v0.16 with one handshake and gates the
//! commands that differ by the version the card reports (`GET_STATUS`).
//!
//! - `protocol`: the instructions, the status words and the AIDs.
//! - `channel`: the secure channel (INS 0x81 and 0x82).
//! - `client`: the commands of the applet a wallet needs, and the session: what is asked
//!   again of a card that lost the channel or the PIN, at most once, and when a session is
//!   lost for good.
//! - `unix`: a card reached through a socket of the host (the tool relays a reader).
//! - `pcsc`, `sim`: the cards of the host tool, a reader of pcscd and a simulator.
//! - `iso7816`: the T=1 protocol over a byte-level line, for the reader on the board.

#![cfg_attr(not(feature = "std"), no_std)]

extern crate alloc;

pub mod channel;
pub mod client;
pub mod error;
pub mod iso7816;
#[cfg(feature = "crypto")]
pub mod key;
#[cfg(any(test, feature = "mock"))]
pub mod mock;
#[cfg(feature = "tool")]
pub mod pcsc;
pub mod protocol;
#[cfg(feature = "tool")]
pub mod sim;
#[cfg(test)]
mod tests;
#[cfg(feature = "std")]
pub mod unix;

pub use channel::Channel;
pub use client::{ExtendedKey, Satochip, Status};
pub use error::Error;
#[cfg(feature = "crypto")]
pub use key::SatochipKey;
