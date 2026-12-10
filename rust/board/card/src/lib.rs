//! specte-card: the card behind the `Storage` seam of `specte-model`.
//!
//! The legacy has one place for everything it saves: an SD card with a FAT volume, mounted
//! raw (`SDCard.mount`, src/platform.py:76-85). This crate is that card for the port: the
//! FAT filesystem over a block device ([`BlockDevice`]), behind [`specte_model::Storage`],
//! so that a model writes the files of the legacy on a host, where the card is a file image
//! ([`FileBlocks`]), and would write them on a board over the slot's driver, with the same
//! code between the two.
//!
//! **A library of the ecosystem, not a filesystem of our own.** The filesystem is `fatfs`
//! **0.3.6** (pinned), licence **MIT** (the `LICENSE.txt` of the crate), the crate the
//! README of the project names for an embedded target: `no_std` with `alloc`, so that the
//! same code goes on the board over a block device. On crates.io it is `fatfs`, kept by
//! the `rust-embedded-community` organisation (the repository field of the crate still
//! names its first author). The features enabled here:
//!
//! - `alloc`: the long file names of the card (`Default.json`, `bip85-…-mnemonic-12-1.txt`):
//!   without it `fatfs` reads and writes 8.3 names alone;
//! - `std`: for the targets that have the standard library, the host. `fatfs` without `std`
//!   reads and writes through the `core_io` crate, which builds on a nightly toolchain alone
//!   (the README of `fatfs`, "no_std usage"); the firmware is built on the stable toolchain
//!   of `rust/board/rust-toolchain.toml`. So the crate is empty where `target_os` is
//!   `none`: the backend of the slot of a board is not built, and waits for that decision
//!   (#172). The dependency is left out there rather than switched off by a feature: a
//!   feature of it would reach the other members of the workspace for the target of the
//!   board, and the firmware would not build;
//! - not `chrono`: no clock and no calendar on a device; the timestamps are those of the
//!   `TimeProvider` of `fatfs` by default.
//!
//! What is ours is glue, and no primitive: [`Stream`] turns a block device into the byte
//! stream `fatfs` reads (one block of it cached), [`FileBlocks`] is a file of the host as
//! that device, and [`Fat`] maps the calls and the errors of the seam onto the filesystem,
//! which it mounts for a call and unmounts after it, as the legacy does for a save.
//! What reads an image in the tests is never this crate: the DOS tools of the host read it
//! (`rust/board/tools/sdcard.py`).
//!
//! A card that fails between the question and the write is a device told to fail: the
//! tests do it with a block device in memory, and nothing is written.

#![no_std]
extern crate alloc;
// The standard library where there is one: the host. Named for the paths of it the crate
// uses (`std::io`), since there is no prelude of it under `no_std`.
#[cfg(not(target_os = "none"))]
extern crate std;

// The host, where the standard library is: the card over its image file.
#[cfg(not(target_os = "none"))]
mod blocks;
#[cfg(not(target_os = "none"))]
mod fat;

#[cfg(not(target_os = "none"))]
pub use blocks::{BlockDevice, FileBlocks, NotAnImage, Stream};
#[cfg(not(target_os = "none"))]
pub use fat::Fat;
