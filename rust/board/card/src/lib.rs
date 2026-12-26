//! specte-card: the card behind the `Storage` seam of `specte-model`.
//!
//! The legacy has one place for everything it saves: an SD card with a FAT volume, mounted
//! raw (`SDCard.mount`, src/platform.py:76-85). This crate is that card for the port: the
//! FAT filesystem over a block device ([`BlockDevice`]), behind [`specte_model::Storage`],
//! so that a model writes the files of the legacy on a host, where the card is a file image
//! ([`FileBlocks`]), and on a board, over the driver of its slot, with the same code between
//! the two.
//!
//! **A library of the ecosystem, not a filesystem of our own.** The filesystem is `fatfs`
//! (`rafalh/rust-fatfs` 0.4.0, pinned to commit `38b3a7950bf0e765e34286d1dfe76c519ee347e2`),
//! licence **MIT** (`LICENSE.txt`, Copyright 2017 Rafał Harabień), built `no_std` with
//! `alloc`, `lfn` and `unicode` on both the host and `target_os = "none"`, on the stable
//! toolchain of `rust/board/rust-toolchain.toml`. The published 0.3.6 release required
//! `core_io` (nightly only) for `no_std`; 0.4.0 uses its own `no_std` I/O traits
//! (`fatfs::Read`, `Write`, `Seek`, `IoBase`, `IoError`). Features enabled:
//!
//! - `alloc` and `lfn`: the long file names of the card (`Default.json`,
//!   `bip85-…-mnemonic-12-1.txt`);
//! - `unicode`: a name matches without regard to the case of any of its letters, as 0.3.6
//!   matched them (2,648 bytes of flash on the board, the note of 2026-12-12 says);
//! - not `std`: the same `no_std` filesystem code runs on host and board;
//! - not `chrono`: no clock and no calendar on a device; timestamps use `fatfs`'s default
//!   `NullTimeProvider`;
//! - no `log_level_*`: compiles out internal `fatfs` log messages.
//!
//! What is ours is glue, and no primitive: [`Stream`] turns a block device into the byte
//! stream `fatfs` reads (one block of it cached), `FileBlocks` (host-only) is a file of the
//! host as that device, and [`Fat`] maps the calls and the errors of the seam onto the
//! filesystem, which it mounts for a call and unmounts after it, as the legacy does for a
//! save. [`nor`] is the internal flash of the board as that device too: [`NorCache`] keeps
//! one sector of a [`Sectors`] peripheral in RAM, and [`open_flash`] opens the FAT12 volume
//! of the keystore on sectors 2 to 4 behind [`Fat`]; `ImageSectors` (host-only) is a file of
//! the host as that peripheral. It is the one device here with an erase
//! ([`BlockDevice::erase_media`]): behind it a wipe of the keystore leaves nothing of its
//! files in the medium. What reads an image in the tests is never this crate: the
//! DOS tools of the host read it (`rust/board/tools/sdcard.py`).
//!
//! A card that fails between the question and the write is a device told to fail: the
//! tests do it with a block device in memory, and nothing is written.

#![no_std]
extern crate alloc;
#[cfg(not(target_os = "none"))]
extern crate std;

mod blocks;
mod fat;
pub mod nor;

pub use blocks::{BlockDevice, Stream, StreamError};
#[cfg(not(target_os = "none"))]
pub use blocks::{FileBlocks, NotAnImage};
pub use fat::Fat;
#[cfg(not(target_os = "none"))]
pub use nor::ImageSectors;
pub use nor::{
    format_fat12, open_flash, NorCache, NorError, SectorInfo, Sectors, FLASH_FS_BASE,
    FLASH_FS_BLOCKS, FLASH_FS_END, FLASH_FS_SIZE, SECTORS,
};
