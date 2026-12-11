//! A block device, and the stream the filesystem reads it through.
//!
//! [`BlockDevice`] is what a card is to this crate: whole blocks, read and written in
//! place. One stands behind it today: a file on the host, which is the image of a card
//! ([`FileBlocks`]). The slot of a board would be the other; it has no backend yet (#172).
//! Nothing here knows FAT: the filesystem is `fatfs`, and it reads the device through
//! [`Stream`], which turns its reads, writes and seeks into calls on the blocks.

use alloc::vec::Vec;
use core::fmt::Debug;

/// The errors and the traits of the standard library, as `fatfs` reads and writes through
/// them where it has `std`.
mod io {
    pub use std::io::{Error, ErrorKind, Read, Seek, SeekFrom, Write};
    pub type Result<T> = std::io::Result<T>;
}

/// A card as a device: whole blocks, read and written in place.
pub trait BlockDevice {
    /// What a call on the device failed with.
    type Error: Debug;
    /// How many bytes a block holds.
    fn block_size(&self) -> u32;
    /// How many blocks the device holds.
    fn blocks(&mut self) -> Result<u64, Self::Error>;
    /// Reads the block `block` into `into`, which is one block long.
    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error>;
    /// Writes the block `block` from `from`, which is one block long.
    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error>;
}

/// The block cache of a stream: one block, and whether the device has it yet.
struct Held {
    block: u64,
    data: Vec<u8>,
    dirty: bool,
}

/// A block device as the byte stream a filesystem reads and writes: positions and lengths
/// of any size, over blocks. One block is held in a cache, so that a read or a write which
/// is not a whole block is a read, a change and a write of that block; a whole block goes
/// to the device and comes from it as it is. What was written is on the device once the
/// block is left, the stream is flushed or it is dropped.
pub struct Stream<B: BlockDevice> {
    device: Option<B>,
    block_size: u64,
    at: u64,
    held: Option<Held>,
    /// Where the device goes when the stream is dropped: a filesystem owns the stream for
    /// as long as it is mounted, and gives the device back when it is not.
    back: Option<crate::fat::Slot<B>>,
}

impl<B: BlockDevice> Stream<B> {
    /// The stream over a device, at its first byte. The device is the stream's.
    pub fn new(device: B) -> Self {
        let block_size = u64::from(device.block_size());
        Stream { device: Some(device), block_size, at: 0, held: None, back: None }
    }

    /// The stream over a device which returns to `back` when the stream is dropped.
    pub(crate) fn to_slot(device: B, back: crate::fat::Slot<B>) -> Self {
        let block_size = u64::from(device.block_size());
        Stream { device: Some(device), block_size, at: 0, held: None, back: Some(back) }
    }

    /// The device, once the block in the cache is on it.
    pub fn into_inner(mut self) -> B {
        let _ = self.store();
        self.back = None;
        self.device.take().expect("the device is behind the stream")
    }

    /// The device: it is there for as long as the stream lives.
    fn device(&mut self) -> &mut B {
        self.device.as_mut().expect("the device is behind the stream")
    }

    /// Puts the block of the cache on the device if it was changed.
    fn store(&mut self) -> io::Result<()> {
        if let Some(held) = self.held.take() {
            if held.dirty {
                self.device().write(held.block, &held.data).map_err(failed)?;
            }
        }
        Ok(())
    }

    /// Brings the block `block` into the cache.
    fn hold(&mut self, block: u64) -> io::Result<()> {
        if self.held.as_ref().is_none_or(|held| held.block != block) {
            self.store()?;
            let mut data = alloc::vec![0; self.block_size as usize];
            self.device().read(block, &mut data).map_err(failed)?;
            self.held = Some(Held { block, data, dirty: false });
        }
        Ok(())
    }

    /// The block and the offset in it of the byte the stream is at.
    fn here(&self) -> (u64, usize) {
        (self.at / self.block_size, (self.at % self.block_size) as usize)
    }
}

impl<B: BlockDevice> Drop for Stream<B> {
    fn drop(&mut self) {
        let _ = self.store();
        if let (Some(back), Some(device)) = (self.back.take(), self.device.take()) {
            back.put(device);
        }
    }
}

impl<B: BlockDevice> io::Read for Stream<B> {
    fn read(&mut self, into: &mut [u8]) -> io::Result<usize> {
        let mut done = 0;
        while done < into.len() {
            let (block, offset) = self.here();
            let wanted = (into.len() - done).min(self.block_size as usize - offset);
            if offset == 0 && wanted as u64 == self.block_size {
                // a whole block: from the device. What the cache holds of it, if it was
                // changed, is put on the device first: a whole block read after a write
                // of part of it gives what was written
                self.store()?;
                self.device().read(block, &mut into[done..done + wanted]).map_err(failed)?;
            } else {
                self.hold(block)?;
                let held = self.held.as_ref().expect("the block was held");
                let data = held.data[offset..offset + wanted].to_vec();
                into[done..done + wanted].copy_from_slice(&data);
            }
            done += wanted;
            self.at += wanted as u64;
        }
        Ok(done)
    }
}

impl<B: BlockDevice> io::Write for Stream<B> {
    fn write(&mut self, from: &[u8]) -> io::Result<usize> {
        let mut done = 0;
        while done < from.len() {
            let (block, offset) = self.here();
            let wanted = (from.len() - done).min(self.block_size as usize - offset);
            if offset == 0 && wanted as u64 == self.block_size {
                // a whole block: to the device, and nothing of that block is kept
                self.store()?;
                self.held = None;
                self.device().write(block, &from[done..done + wanted]).map_err(failed)?;
            } else {
                self.hold(block)?;
                let held = self.held.as_mut().expect("the block was held");
                held.data[offset..offset + wanted].copy_from_slice(&from[done..done + wanted]);
                held.dirty = true;
            }
            done += wanted;
            self.at += wanted as u64;
        }
        Ok(done)
    }

    fn flush(&mut self) -> io::Result<()> {
        self.store()
    }
}

impl<B: BlockDevice> io::Seek for Stream<B> {
    fn seek(&mut self, to: io::SeekFrom) -> io::Result<u64> {
        let at = match to {
            io::SeekFrom::Start(at) => at as i64,
            io::SeekFrom::Current(step) => self.at as i64 + step,
            io::SeekFrom::End(step) => (self.device().blocks().map_err(failed)? * self.block_size) as i64 + step,
        };
        self.at = u64::try_from(at)
            .map_err(|_| io::Error::new(io::ErrorKind::InvalidInput, "a seek before the first byte"))?;
        Ok(self.at)
    }
}

// `fatfs` reads and writes through the traits of the standard library, and a type that
// reads, writes and seeks is its `ReadWriteSeek` by its own blanket impl.

/// What the device failed with, as the error of the stream.
fn failed<E: Debug>(error: E) -> io::Error {
    io::Error::new(io::ErrorKind::Other, alloc::format!("{error:?}"))
}

/// The card as a file on the host: the image.
pub mod host {
    use super::BlockDevice;
    use std::fs::{File, OpenOptions};
    use std::io::{Read, Seek, SeekFrom, Write};

    /// The block of every image the DOS tools make (`mkfs.vfat`): the sector of the card.
    pub const BLOCK: u64 = 512;

    /// The image of a card, as a block device: the file is read and written in place, and
    /// nothing is mounted, and no privilege is needed.
    #[derive(Debug)]
    pub struct FileBlocks {
        file: File,
        blocks: u64,
    }

    /// Why a file cannot be the card of a device.
    #[derive(Debug)]
    pub enum NotAnImage {
        /// The file cannot be opened for reading and writing.
        CannotOpen(std::io::Error),
        /// Nothing in it: not a volume.
        Empty,
    }

    impl core::fmt::Display for NotAnImage {
        fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
            match self {
                NotAnImage::CannotOpen(error) => {
                    write!(f, "the image cannot be opened for reading and writing: {error}")
                }
                NotAnImage::Empty => write!(f, "the image is empty: not a volume"),
            }
        }
    }

    impl FileBlocks {
        /// The file at `path` as the card of a device. The volume in it is not read here:
        /// a file that is not one is a card that is there and cannot be used, and the first
        /// call on it says so.
        pub fn open(path: &str) -> Result<FileBlocks, NotAnImage> {
            let file = OpenOptions::new()
                .read(true)
                .write(true)
                .open(path)
                .map_err(NotAnImage::CannotOpen)?;
            let bytes = file.metadata().map_err(NotAnImage::CannotOpen)?.len();
            if bytes < BLOCK {
                return Err(NotAnImage::Empty);
            }
            Ok(FileBlocks { file, blocks: bytes / BLOCK })
        }
    }

    impl BlockDevice for FileBlocks {
        type Error = std::io::Error;

        fn block_size(&self) -> u32 {
            BLOCK as u32
        }

        fn blocks(&mut self) -> Result<u64, Self::Error> {
            Ok(self.blocks)
        }

        fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
            self.file.seek(SeekFrom::Start(block * BLOCK))?;
            self.file.read_exact(into)
        }

        fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
            self.file.seek(SeekFrom::Start(block * BLOCK))?;
            self.file.write_all(from)
        }
    }
}

pub use host::{FileBlocks, NotAnImage};
