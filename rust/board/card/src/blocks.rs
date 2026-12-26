//! A block device, and the stream the filesystem reads it through.
//!
//! [`BlockDevice`] is what a card is to this crate: whole blocks, read and written in
//! place. One stands behind it on the host: a file image (`FileBlocks`). The slot of a
//! board is the other; its SDMMC adapter lives in a follow-up PR behind this trait. A third
//! has an erase, the NOR flash of the board ([`crate::nor::NorCache`]): only a device with
//! one answers [`BlockDevice::erase_media`], and so only behind it does a wipe leave nothing
//! of a file in the medium.
//! Nothing here knows FAT: the filesystem is `fatfs`, and it reads the device through
//! [`Stream`], which turns its reads, writes and seeks into calls on the blocks.

use alloc::format;
use alloc::string::String;
use alloc::vec::Vec;
use core::fmt::{self, Debug, Display};

use specte_model::Erased;
use zeroize::Zeroizing;

/// A card as a device: whole blocks, read and written in place.
pub trait BlockDevice {
    /// What a call on the device failed with.
    type Error: Debug;
    /// Whether a medium is in the device. A device that is always attached (an image file,
    /// a buffer in memory) leaves this as `true`; a card slot reads its detect line here,
    /// and when it answers `false`, [`crate::Fat`] answers `false` to `present` and
    /// [`specte_model::StorageError::Absent`] to every other call without reading or
    /// writing the device.
    fn present(&mut self) -> bool {
        true
    }
    /// Prepares the device before a volume mount (e.g. powering and acquiring an SD card
    /// over SDMMC). A device that needs no setup leaves this as `Ok(())`.
    fn acquire(&mut self) -> Result<(), Self::Error> {
        Ok(())
    }
    /// Releases the device after a volume unmount (e.g. clearing card state or powering
    /// down the slot). A device that needs no teardown leaves this as a no-op.
    fn release(&mut self) {}
    /// Flushes any buffered writes (such as a NOR sector cache) to the underlying medium.
    /// A device that writes straight through on `write` leaves this as `Ok(())`.
    fn flush(&mut self) -> Result<(), Self::Error> {
        Ok(())
    }
    /// How many bytes a block holds.
    fn block_size(&self) -> u32;
    /// How many blocks the device holds.
    fn blocks(&mut self) -> Result<u64, Self::Error>;
    /// Reads the block `block` into `into`, which is one block long. A device that cannot
    /// answer says so with `Err`: nothing was read, so nothing is known of what it holds,
    /// and [`crate::Fat`] answers [`specte_model::StorageError::Failed`] for the call. It is
    /// never taken for a card that holds no volume, which is `Corrupt`, and which a keystore
    /// on a medium with an erase wipes.
    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error>;
    /// Writes the block `block` from `from`, which is one block long.
    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error>;
    /// Erases the whole medium, whatever its blocks hold, and for
    /// [`Erased::Volume`] puts an empty volume on it in the same call. Only a device with an
    /// erase answers `Some`: every block of every file is the erased byte once it answers
    /// `Ok`, so that nothing of a file taken off the volume stays in the medium. A device
    /// without one answers `None` and changes nothing: [`crate::Fat`] answers
    /// [`specte_model::StorageError::cannot_erase`] for it. A block the device held in a
    /// cache is let go first, since the medium is erased under it.
    fn erase_media(&mut self, erased: Erased) -> Option<Result<(), Self::Error>> {
        let _ = erased;
        None
    }
}

impl<B: BlockDevice + ?Sized> BlockDevice for &mut B {
    type Error = B::Error;

    fn present(&mut self) -> bool {
        (**self).present()
    }

    fn acquire(&mut self) -> Result<(), Self::Error> {
        (**self).acquire()
    }

    fn release(&mut self) {
        (**self).release()
    }

    fn flush(&mut self) -> Result<(), Self::Error> {
        (**self).flush()
    }

    fn block_size(&self) -> u32 {
        (**self).block_size()
    }

    fn blocks(&mut self) -> Result<u64, Self::Error> {
        (**self).blocks()
    }

    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
        (**self).read(block, into)
    }

    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
        (**self).write(block, from)
    }

    fn erase_media(&mut self, erased: Erased) -> Option<Result<(), Self::Error>> {
        (**self).erase_media(erased)
    }
}

/// Errors returned by [`Stream`] to `fatfs`.
#[derive(Debug)]
pub enum StreamError {
    /// The underlying block device returned an error.
    Device(String),
    /// A seek moved before the first byte of the device.
    NegativeSeek,
    /// Reached end of stream before filling the buffer.
    UnexpectedEof,
    /// A write made no progress.
    WriteZero,
}

impl Display for StreamError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            StreamError::Device(text) => f.write_str(text),
            StreamError::NegativeSeek => f.write_str("a seek before the first byte"),
            StreamError::UnexpectedEof => f.write_str("unexpected end of device"),
            StreamError::WriteZero => f.write_str("write zero"),
        }
    }
}

impl fatfs::IoError for StreamError {
    fn is_interrupted(&self) -> bool {
        false
    }

    fn new_unexpected_eof_error() -> Self {
        StreamError::UnexpectedEof
    }

    fn new_write_zero_error() -> Self {
        StreamError::WriteZero
    }
}

/// The block cache of a stream: one block, and whether the device has it yet. The block is
/// wiped before it is let go: a file of the keystore passes through it in clear (#523).
struct Held {
    block: u64,
    data: Zeroizing<Vec<u8>>,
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
}

impl<B: BlockDevice> Stream<B> {
    /// The stream over a device, at its first byte. The device is the stream's.
    pub fn new(device: B) -> Self {
        let block_size = u64::from(device.block_size());
        Stream {
            device: Some(device),
            block_size,
            at: 0,
            held: None,
        }
    }

    /// The device, once the block in the cache is on it.
    pub fn into_inner(mut self) -> B {
        let _ = self.store();
        self.device.take().expect("the device is behind the stream")
    }

    /// The device: it is there for as long as the stream lives.
    fn device(&mut self) -> &mut B {
        self.device
            .as_mut()
            .expect("the device is behind the stream")
    }

    /// Puts the block of the cache on the device if it was changed.
    fn store(&mut self) -> Result<(), StreamError> {
        if let Some(held) = self.held.take() {
            if held.dirty {
                self.device()
                    .write(held.block, &held.data)
                    .map_err(failed)?;
            }
        }
        Ok(())
    }

    /// Brings the block `block` into the cache.
    fn hold(&mut self, block: u64) -> Result<(), StreamError> {
        if self.held.as_ref().is_none_or(|held| held.block != block) {
            self.store()?;
            let mut data = Zeroizing::new(alloc::vec![0; self.block_size as usize]);
            self.device().read(block, &mut data).map_err(failed)?;
            self.held = Some(Held {
                block,
                data,
                dirty: false,
            });
        }
        Ok(())
    }

    /// The block and the offset in it of the byte the stream is at.
    fn here(&self) -> (u64, usize) {
        (
            self.at / self.block_size,
            (self.at % self.block_size) as usize,
        )
    }

    fn read_bytes(&mut self, into: &mut [u8]) -> Result<usize, StreamError> {
        let mut done = 0;
        while done < into.len() {
            let (block, offset) = self.here();
            let wanted = (into.len() - done).min(self.block_size as usize - offset);
            if offset == 0 && wanted as u64 == self.block_size {
                self.store()?;
                self.device()
                    .read(block, &mut into[done..done + wanted])
                    .map_err(failed)?;
            } else {
                self.hold(block)?;
                let held = self.held.as_ref().expect("the block was held");
                into[done..done + wanted].copy_from_slice(&held.data[offset..offset + wanted]);
            }
            done += wanted;
            self.at += wanted as u64;
        }
        Ok(done)
    }

    fn write_bytes(&mut self, from: &[u8]) -> Result<usize, StreamError> {
        let mut done = 0;
        while done < from.len() {
            let (block, offset) = self.here();
            let wanted = (from.len() - done).min(self.block_size as usize - offset);
            if offset == 0 && wanted as u64 == self.block_size {
                self.store()?;
                self.held = None;
                self.device()
                    .write(block, &from[done..done + wanted])
                    .map_err(failed)?;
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

    fn seek_to(&mut self, to: fatfs::SeekFrom) -> Result<u64, StreamError> {
        let at = match to {
            fatfs::SeekFrom::Start(at) => {
                i64::try_from(at).map_err(|_| StreamError::NegativeSeek)?
            }
            fatfs::SeekFrom::Current(step) => i64::try_from(self.at)
                .ok()
                .and_then(|cur| cur.checked_add(step))
                .ok_or(StreamError::NegativeSeek)?,
            fatfs::SeekFrom::End(step) => {
                let total = self.device().blocks().map_err(failed)? * self.block_size;
                i64::try_from(total)
                    .ok()
                    .and_then(|end| end.checked_add(step))
                    .ok_or(StreamError::NegativeSeek)?
            }
        };
        self.at = u64::try_from(at).map_err(|_| StreamError::NegativeSeek)?;
        Ok(self.at)
    }
}

impl<B: BlockDevice> Drop for Stream<B> {
    fn drop(&mut self) {
        let _ = self.store();
    }
}

impl<B: BlockDevice> fatfs::IoBase for Stream<B> {
    type Error = StreamError;
}

impl<B: BlockDevice> fatfs::Read for Stream<B> {
    fn read(&mut self, into: &mut [u8]) -> Result<usize, Self::Error> {
        self.read_bytes(into)
    }
}

impl<B: BlockDevice> fatfs::Write for Stream<B> {
    fn write(&mut self, from: &[u8]) -> Result<usize, Self::Error> {
        self.write_bytes(from)
    }

    fn flush(&mut self) -> Result<(), Self::Error> {
        self.store()
    }
}

impl<B: BlockDevice> fatfs::Seek for Stream<B> {
    fn seek(&mut self, to: fatfs::SeekFrom) -> Result<u64, Self::Error> {
        self.seek_to(to)
    }
}

#[cfg(not(target_os = "none"))]
fn into_std_io(error: StreamError) -> std::io::Error {
    match error {
        StreamError::Device(text) => std::io::Error::other(text),
        StreamError::NegativeSeek => std::io::Error::new(
            std::io::ErrorKind::InvalidInput,
            "a seek before the first byte",
        ),
        StreamError::UnexpectedEof => std::io::Error::new(
            std::io::ErrorKind::UnexpectedEof,
            "unexpected end of device",
        ),
        StreamError::WriteZero => std::io::Error::new(std::io::ErrorKind::WriteZero, "write zero"),
    }
}

#[cfg(not(target_os = "none"))]
impl<B: BlockDevice> std::io::Read for Stream<B> {
    fn read(&mut self, into: &mut [u8]) -> std::io::Result<usize> {
        self.read_bytes(into).map_err(into_std_io)
    }
}

#[cfg(not(target_os = "none"))]
impl<B: BlockDevice> std::io::Write for Stream<B> {
    fn write(&mut self, from: &[u8]) -> std::io::Result<usize> {
        self.write_bytes(from).map_err(into_std_io)
    }

    fn flush(&mut self) -> std::io::Result<()> {
        self.store().map_err(into_std_io)
    }
}

#[cfg(not(target_os = "none"))]
impl<B: BlockDevice> std::io::Seek for Stream<B> {
    fn seek(&mut self, to: std::io::SeekFrom) -> std::io::Result<u64> {
        let pos = match to {
            std::io::SeekFrom::Start(at) => fatfs::SeekFrom::Start(at),
            std::io::SeekFrom::Current(step) => fatfs::SeekFrom::Current(step),
            std::io::SeekFrom::End(step) => fatfs::SeekFrom::End(step),
        };
        self.seek_to(pos).map_err(into_std_io)
    }
}

/// What the device failed with, as the error of the stream.
fn failed<E: Debug>(error: E) -> StreamError {
    StreamError::Device(format!("{error:?}"))
}

/// The card as a file on the host: the image.
#[cfg(not(target_os = "none"))]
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
                    write!(
                        f,
                        "the image cannot be opened for reading and writing: {error}"
                    )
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
            Ok(FileBlocks {
                file,
                blocks: bytes / BLOCK,
            })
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

#[cfg(not(target_os = "none"))]
pub use host::{FileBlocks, NotAnImage};
