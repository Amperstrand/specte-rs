//! specte-rs wallet core.
//!
//! No crate offers the wallet of the legacy device as one crate that runs without an
//! operating system, so this root only ties the modules together; each module says at
//! its top what it adds over a crate.
//!
//! Everything here runs without an operating system: the crate is `no_std` unless its
//! `std` feature is on, and the same code serves the host tests and the firmware build.
//! Nothing in this crate talks to a screen, a file or a wire. The first slice covers
//! BIP-39, BIP-32, the six single-key and multisig descriptor forms of the legacy device,
//! addresses on main, test, signet and regtest, and PSBT parse, sign, finalize and extract.

#![cfg_attr(not(feature = "std"), no_std)]

extern crate alloc;

pub mod bip85;
pub mod descriptor;
pub mod error;
pub mod key;
pub mod mnemonic;
pub mod network;
pub mod path;
pub mod psbt;
pub mod signing;
pub mod slip132;
pub mod xpub;

pub use error::Error;
pub use key::HdKey;
pub use network::Network;
