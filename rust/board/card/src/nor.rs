//! Virtual NOR flash peripheral for internal flash sectors 2, 3, and 4 (96 KiB).
//!
//! Maps the legacy STM32F469 internal flash filesystem region (`FLASH_FS`,
//! `f469-disco/micropython/ports/stm32/flashbdev.c:80-85`,
//! `boards/stm32f469xi_dboot.ld:11`):
//!
//! | Sector | Base address | Size   | Logical 512 B blocks |
//! |--------|--------------|--------|----------------------|
//! | 2      | `0x08008000` | 16 KiB | `0..32`              |
//! | 3      | `0x0800C000` | 16 KiB | `32..64`             |
//! | 4      | `0x08010000` | 64 KiB | `64..192`            |
//!
//! Total: 96 KiB (`192` blocks of 512 bytes), carrying a raw FAT12 volume with no MBR on
//! flash (`storage.c:140-165` synthesizes a virtual MBR in RAM only).
//!
//! [`NorCache`] implements [`BlockDevice`] over any [`Sectors`] backend:
//! - uncached reads go directly to [`Sectors::read`];
//! - writes load the target sector into a single RAM sector buffer (16 KiB or 64 KiB) and
//!   modify it there;
//! - switching to a different sector, calling [`BlockDevice::flush`], or calling
//!   [`BlockDevice::release`] erases the dirty sector and programs the updated buffer back;
//! - [`BlockDevice::release`] also frees the RAM buffer once flushed. A buffer is wiped
//!   before it is let go: the files of the keystore are in it in clear.
//! - [`BlockDevice::erase_media`] drops the buffer without writing it and erases the three
//!   sectors ([`NorCache::erase_all`]); for [`Erased::Volume`] a fresh FAT12 volume is made
//!   on them in the same call ([`format_fat12`]), so that what runs after the erase finds a
//!   volume that holds nothing. It is what a wipe of the keystore asks for where the medium
//!   is this one (#338, slice S6-a), and what the factory reset asks for with
//!   [`Erased::Blank`].
//!
//! Physical NOR power-cut window: erasing a sector resets every byte of that 16 KiB or
//! 64 KiB sector to `0xFF` before anything is programmed back. A loss of power after an
//! erase and before its program leaves the sector blank. Sector 2 holds the boot sector,
//! the FAT and the root directory of the volume: with anything left in sectors 3 and 4 no
//! file can be found and [`Fat`] answers [`specte_model::StorageError::Corrupt`] to
//! everything, which a keystore on this medium erases and makes anew at the start
//! (`FlashKeyStore::open`, [`open_flash`]); with nothing left there the flash reads as a
//! chip never written, and the next start formats it. Either way the device comes up
//! without a PIN and without keys, as a legacy device starts in the same window:
//! `init_flash_fs_part` makes a volume anew where the mount finds none
//! (`ports/stm32/main.c:270-278`), and where the device does not answer it goes on without
//! `/flash` (`:280-286`). The port keeps that difference: [`Fat`] answers `Failed` where the
//! device did not answer, and [`open_flash`] erases nothing. For a data sector, a file
//! under its name is whole as before or whole as new (`Fat::write`); a temporary file left
//! there is never read.
//!
//! A wipe of the keystore erases first and takes no file off one by one (`FlashKeyStore`:
//! the three sectors, then an empty volume in their place), so no stop of it leaves the
//! bytes of the keystore on the flash beside a volume: either the keystore is whole as it
//! was, or the flash is blank or not a volume, which the next start erases.

use alloc::format;
use alloc::string::String;
use alloc::vec;
use alloc::vec::Vec;
use core::fmt::{self, Display};

use specte_model::Erased;
use zeroize::Zeroizing;

use crate::blocks::{BlockDevice, Stream};
use crate::Fat;

/// Block size exposed to `fatfs` (512 bytes, matching `FLASH_BLOCK_SIZE`).
pub const BLOCK_SIZE: usize = 512;

/// Start address of STM32F469 internal flash sector 2 (`FLASH_MEM_SEG1_START_ADDR`).
pub const FLASH_FS_BASE: u32 = 0x0800_8000;

/// Total size of sectors 2, 3, and 4: 16 KiB + 16 KiB + 64 KiB = 96 KiB.
pub const FLASH_FS_SIZE: usize = 96 * 1024;

/// Exclusive end address of sector 4 (`0x0802_0000`, where legacy `FLASH_TEXT` starts).
pub const FLASH_FS_END: u32 = FLASH_FS_BASE + FLASH_FS_SIZE as u32;

/// Number of 512-byte blocks in sectors 2, 3, and 4 (`FLASH_MEM_SEG1_NUM_BLOCKS`).
pub const FLASH_FS_BLOCKS: u64 = (FLASH_FS_SIZE / BLOCK_SIZE) as u64;

/// Geometry of one STM32F469 internal flash sector belonging to `/flash`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct SectorInfo {
    pub number: u8,
    pub base: u32,
    pub size: usize,
    pub first_block: u64,
    pub blocks: u64,
}

/// The three STM32F469 internal flash sectors assigned to the keystore filesystem.
pub const SECTORS: [SectorInfo; 3] = [
    SectorInfo {
        number: 2,
        base: 0x0800_8000,
        size: 16 * 1024,
        first_block: 0,
        blocks: 32,
    },
    SectorInfo {
        number: 3,
        base: 0x0800_C000,
        size: 16 * 1024,
        first_block: 32,
        blocks: 32,
    },
    SectorInfo {
        number: 4,
        base: 0x0801_0000,
        size: 64 * 1024,
        first_block: 64,
        blocks: 128,
    },
];

/// Returns the sector descriptor for sectors 2, 3, or 4, and `None` for any other sector.
pub fn sector_by_number(sector: u8) -> Option<SectorInfo> {
    SECTORS.iter().copied().find(|info| info.number == sector)
}

/// Maps a logical 512-byte block (`0..192`) to `(sector, byte_offset_within_sector)`.
pub fn sector_for_block(block: u64) -> Option<(SectorInfo, usize)> {
    for info in SECTORS {
        if block >= info.first_block && block < info.first_block + info.blocks {
            let offset = (block - info.first_block) as usize * BLOCK_SIZE;
            return Some((info, offset));
        }
    }
    None
}

/// Maps a logical 512-byte block (`0..192`) to its STM32 flash byte address.
pub fn block_address(block: u64) -> Option<u32> {
    if block >= FLASH_FS_BLOCKS {
        return None;
    }
    Some(FLASH_FS_BASE + (block as u32) * (BLOCK_SIZE as u32))
}

/// Validates that `[address, address + len)` lies strictly within sectors 2..=4 and returns
/// its byte offset from [`FLASH_FS_BASE`].
pub fn offset_for_range(address: u32, len: usize) -> Option<usize> {
    let start = address.checked_sub(FLASH_FS_BASE)? as usize;
    let end = start.checked_add(len)?;
    if end > FLASH_FS_SIZE {
        return None;
    }
    Some(start)
}

/// Errors returned by NOR flash operations.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum NorError {
    /// Sector number is not one of the three keystore sectors (`2`, `3`, or `4`).
    InvalidSector(u8),
    /// Flash address/length or block index lies outside `0x0800_8000..0x0802_0000`.
    OutOfRange { address: u32, len: usize },
    /// NOR programming attempted to set a bit from `0` to `1`.
    BitSet {
        address: u32,
        existing: u8,
        wanted: u8,
    },
    /// Simulated loss of power at the Nth erase or program operation.
    PowerLoss(u64),
    /// Underlying flash hardware or host file I/O error.
    Io(String),
}

pub type Error = NorError;

impl Display for NorError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            NorError::InvalidSector(s) => write!(f, "invalid flash sector {s}"),
            NorError::OutOfRange { address, len } => {
                write!(f, "flash range 0x{address:08x}+{len} out of sectors 2..=4")
            }
            NorError::BitSet {
                address,
                existing,
                wanted,
            } => write!(
                f,
                "NOR program at 0x{address:08x} attempted to set bits (0x{existing:02x} -> 0x{wanted:02x})"
            ),
            NorError::PowerLoss(op) => write!(f, "simulated power loss at flash op {op}"),
            NorError::Io(msg) => f.write_str(msg),
        }
    }
}

/// What NOR flash can do: erase one sector (2, 3, or 4), program bytes, read.
///
/// **Every call answers, and a read that did not answer says so:** `Err` means that nothing
/// was read, and nothing is said of what `into` holds. [`NorCache`] passes it on
/// ([`BlockDevice::read`]), and [`Fat`] answers [`specte_model::StorageError::Failed`] for
/// the call and erases nothing, as for every other device that did not answer (the review
/// of #560, N3).
///
/// It is the first of the two prerequisites of S6-b (#338), before any `EmbassySectors`
/// stands behind a keystore. Before it `read` answered nothing, so a device of the board
/// could only leave the buffer as it was: the mount read a boot sector of zeros where the
/// volume was, `fatfs` said `CorruptedFileSystem`, and the first start of a device that
/// runs the legacy erased the keystore of the legacy (`FlashKeyStore::open`); and a write
/// into a sector the cache did not hold put that sector on the flash erased, with one block
/// in it (`NorCache::write`). `a_flash_that_does_not_answer_at_the_start_is_an_error_and_erases_no_keystore`,
/// in the tests of the crate, holds what a flash that answers `Err` leaves: the start an
/// error, and the flash as it was. The image of the host is the one `Sectors` today, and
/// its reads answer as the device of the board will ([`ImageSectors::read`]).
pub trait Sectors {
    fn erase(&mut self, sector: u8) -> Result<(), NorError>;
    fn program(&mut self, address: u32, bytes: &[u8]) -> Result<(), NorError>;
    /// Reads `into.len()` bytes at `address` into `into`, or answers why it could not.
    fn read(&mut self, address: u32, into: &mut [u8]) -> Result<(), NorError>;
}

impl<E: Sectors + ?Sized> Sectors for &mut E {
    fn erase(&mut self, sector: u8) -> Result<(), NorError> {
        (**self).erase(sector)
    }

    fn program(&mut self, address: u32, bytes: &[u8]) -> Result<(), NorError> {
        (**self).program(address, bytes)
    }

    fn read(&mut self, address: u32, into: &mut [u8]) -> Result<(), NorError> {
        (**self).read(address, into)
    }
}

struct CachedSector {
    info: SectorInfo,
    /// The sector as the flash has it, with the blocks written to it since. Wiped before it
    /// is let go: a file of the keystore is in it in clear (#523).
    data: Zeroizing<Vec<u8>>,
    dirty: bool,
}

/// One-sector RAM write cache turning a NOR [`Sectors`] device into a 512-byte [`BlockDevice`].
pub struct NorCache<E: Sectors> {
    sectors: E,
    cache: Option<CachedSector>,
}

impl<E: Sectors> NorCache<E> {
    pub fn new(sectors: E) -> Self {
        Self {
            sectors,
            cache: None,
        }
    }

    /// Releases any cached sector (flushing if dirty) and returns the underlying [`Sectors`].
    pub fn into_inner(mut self) -> E {
        self.release();
        self.sectors
    }

    pub fn sectors(&self) -> &E {
        &self.sectors
    }

    pub fn sectors_mut(&mut self) -> &mut E {
        &mut self.sectors
    }

    pub fn is_dirty(&self) -> bool {
        self.cache.as_ref().is_some_and(|c| c.dirty)
    }

    /// Erases and programs the cached sector if dirty. On failure, discards the RAM cache so
    /// subsequent reads reflect the actual flash contents.
    pub fn flush(&mut self) -> Result<(), NorError> {
        let dirty = self.cache.as_ref().is_some_and(|c| c.dirty);
        if !dirty {
            return Ok(());
        }
        let cached = self.cache.take().expect("dirty cache present");
        self.sectors.erase(cached.info.number)?;
        self.sectors.program(cached.info.base, &cached.data)?;
        self.cache = Some(CachedSector {
            info: cached.info,
            data: cached.data,
            dirty: false,
        });
        Ok(())
    }

    /// Returns `true` iff every byte in sectors 2, 3, and 4 is `0xFF` (erased).
    pub fn is_erased(&mut self) -> Result<bool, NorError> {
        let mut buf = [0u8; BLOCK_SIZE];
        for block in 0..FLASH_FS_BLOCKS {
            self.read(block, &mut buf)?;
            if buf.iter().any(|&b| b != 0xFF) {
                return Ok(false);
            }
        }
        Ok(true)
    }

    /// Drops any pending cache and erases all three keystore sectors (2, 3, and 4) to `0xFF`.
    pub fn erase_all(&mut self) -> Result<(), NorError> {
        self.cache = None;
        for info in SECTORS {
            self.sectors.erase(info.number)?;
        }
        Ok(())
    }
}

impl<E: Sectors> BlockDevice for NorCache<E> {
    type Error = NorError;

    fn block_size(&self) -> u32 {
        BLOCK_SIZE as u32
    }

    fn blocks(&mut self) -> Result<u64, Self::Error> {
        Ok(FLASH_FS_BLOCKS)
    }

    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
        if into.len() != BLOCK_SIZE {
            return Err(NorError::OutOfRange {
                address: block_address(block).unwrap_or(FLASH_FS_END),
                len: into.len(),
            });
        }
        let (info, offset) = sector_for_block(block).ok_or(NorError::OutOfRange {
            address: FLASH_FS_END,
            len: into.len(),
        })?;
        if let Some(cached) = self.cache.as_ref() {
            if cached.info.number == info.number {
                into.copy_from_slice(&cached.data[offset..offset + BLOCK_SIZE]);
                return Ok(());
            }
        }
        // a read the flash refused is the error of the call: nothing was read, and the
        // caller is not given the buffer as what the flash holds
        self.sectors.read(info.base + offset as u32, into)
    }

    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
        if from.len() != BLOCK_SIZE {
            return Err(NorError::OutOfRange {
                address: block_address(block).unwrap_or(FLASH_FS_END),
                len: from.len(),
            });
        }
        let (info, offset) = sector_for_block(block).ok_or(NorError::OutOfRange {
            address: FLASH_FS_END,
            len: from.len(),
        })?;
        let need_load = match self.cache.as_ref() {
            Some(cached) if cached.info.number == info.number => false,
            Some(_) => {
                self.flush()?;
                self.cache = None;
                true
            }
            None => true,
        };
        if need_load {
            // the sector as the flash holds it, or no cache: a sector that was not read
            // is not put back on the flash with one block in it and the rest blank
            let mut data = Zeroizing::new(vec![0xFFu8; info.size]);
            self.sectors.read(info.base, &mut data)?;
            self.cache = Some(CachedSector {
                info,
                data,
                dirty: false,
            });
        }
        let cached = self.cache.as_mut().expect("sector loaded in cache");
        cached.data[offset..offset + BLOCK_SIZE].copy_from_slice(from);
        cached.dirty = true;
        Ok(())
    }

    fn flush(&mut self) -> Result<(), Self::Error> {
        NorCache::flush(self)
    }

    fn release(&mut self) {
        let _ = self.flush();
        self.cache = None;
    }

    fn erase_media(&mut self, erased: Erased) -> Option<Result<(), Self::Error>> {
        // the buffer goes without being written: the sector under it is erased
        Some(self.erase_all().and_then(|()| match erased {
            Erased::Blank => Ok(()),
            Erased::Volume => format_fat12(self),
        }))
    }
}

/// Formats sectors 2, 3, and 4 (192 blocks of 512 bytes = 96 KiB) with a fresh FAT12 volume
/// (512-byte clusters, two FATs, 128 root entries), flushes all dirty sectors, and releases
/// the sector cache.
///
/// `f_mkfs` of the legacy on the same 192 sectors makes one FAT and 512 root entries
/// (`lib/oofatfs/ff.c:5391-5392`): 34 sectors before the first cluster, where this volume
/// has 11, and 158 clusters where this volume has 181. `fatfs`, the DOS tools and the
/// legacy read either layout alike (the volume of the legacy is mounted and read in the
/// tests of the crate), so the port keeps the one that leaves the most room. The keystore
/// takes one root entry (its folder); a root directory that fills is refused as a card
/// without room, before any data is written.
pub fn format_fat12<E: Sectors>(cache: &mut NorCache<E>) -> Result<(), NorError> {
    let mut stream = Stream::new(&mut *cache);
    let opts = fatfs::FormatVolumeOptions::new()
        .fat_type(fatfs::FatType::Fat12)
        .bytes_per_sector(BLOCK_SIZE as u16)
        .bytes_per_cluster(BLOCK_SIZE as u32)
        .max_root_dir_entries(128);
    fatfs::format_volume(&mut stream, opts).map_err(|e| NorError::Io(format!("{e}")))?;
    drop(stream);
    let flushed = cache.flush();
    cache.release();
    flushed
}

/// Opens the 96 KiB NOR flash behind [`Fat<NorCache<E>>`].
///
/// When all 96 KiB are `0xFF` (a brand new chip, or one erased by a factory reset), formats a
/// fresh FAT12 volume first. When any byte is not `0xFF`, leaves the flash untouched:
/// [`Fat`] mounts the volume it finds, or answers [`specte_model::StorageError::Corrupt`] to
/// everything where what the device answered is no volume, and `Failed` where the device
/// did not answer (the review of #560, N3). The legacy differs on the first: what holds no
/// filesystem, it formats without a word (`init_flash_fs_part`,
/// `ports/stm32/main.c:271-278`); on the second it goes on without `/flash` (`:280-286`).
/// The port keeps what is there: said `Corrupt`, the keystore on a device with an erase
/// erases the sectors and makes the volume anew itself (`FlashKeyStore::open` in
/// `specte-model`, through [`BlockDevice::erase_media`]: #338, slice S6-a), and starts as
/// the legacy's does, without a PIN; said `Failed`, it is an error and erases nothing.
pub fn open_flash<E: Sectors>(sectors: E) -> Result<Fat<NorCache<E>>, NorError> {
    let mut cache = NorCache::new(sectors);
    if cache.is_erased()? {
        format_fat12(&mut cache)?;
    }
    Ok(Fat::new(cache))
}

#[cfg(not(target_os = "none"))]
pub mod host {
    use super::{
        offset_for_range, sector_by_number, NorError, Sectors, FLASH_FS_BASE, FLASH_FS_SIZE,
    };
    use std::fs::{File, OpenOptions};
    use std::io::{Read, Seek, SeekFrom, Write};
    use std::path::Path;
    use std::vec;

    /// Virtual NOR flash over a 96 KiB host file (`--flash=<image>`).
    ///
    /// Enforces STM32F469 NOR semantics:
    /// - only sectors 2, 3, and 4 (`0x0800_8000..0x0802_0000`) exist;
    /// - `erase` fills the sector with `0xFF`;
    /// - `program` can only clear bits (`1 -> 0`) and fails closed on any `0 -> 1` attempt;
    /// - `fail_from` simulates a loss of power at the Nth (1-based) erase or program call,
    ///   after which nothing further is written.
    #[derive(Debug)]
    pub struct ImageSectors {
        file: File,
        ops: u64,
        fail_from: Option<u64>,
    }

    impl ImageSectors {
        /// Opens an existing 96 KiB NOR flash image file for reading and writing.
        pub fn open(path: impl AsRef<Path>) -> Result<Self, NorError> {
            let file = OpenOptions::new()
                .read(true)
                .write(true)
                .open(path.as_ref())
                .map_err(|e| NorError::Io(std::format!("cannot open flash image: {e}")))?;
            let len = file
                .metadata()
                .map_err(|e| NorError::Io(std::format!("cannot stat flash image: {e}")))?
                .len();
            if len != FLASH_FS_SIZE as u64 {
                return Err(NorError::Io(std::format!(
                    "flash image must be {FLASH_FS_SIZE} bytes, found {len}"
                )));
            }
            Ok(Self {
                file,
                ops: 0,
                fail_from: None,
            })
        }

        /// Creates (or truncates) a 96 KiB NOR flash image filled with `0xFF`.
        pub fn create_erased(path: impl AsRef<Path>) -> Result<Self, NorError> {
            let mut file = OpenOptions::new()
                .read(true)
                .write(true)
                .create(true)
                .truncate(true)
                .open(path.as_ref())
                .map_err(|e| NorError::Io(std::format!("cannot create flash image: {e}")))?;
            let erased = vec![0xFFu8; FLASH_FS_SIZE];
            file.write_all(&erased)
                .and_then(|()| file.flush())
                .map_err(|e| NorError::Io(std::format!("cannot initialize flash image: {e}")))?;
            Ok(Self {
                file,
                ops: 0,
                fail_from: None,
            })
        }

        /// Opens an existing 96 KiB flash image or creates a fresh all-`0xFF` one if absent.
        pub fn open_or_create_erased(path: impl AsRef<Path>) -> Result<Self, NorError> {
            if path.as_ref().exists() {
                Self::open(path)
            } else {
                Self::create_erased(path)
            }
        }

        /// Configures simulated power loss starting at the Nth (1-based) erase or program op.
        pub fn with_fail_from(mut self, fail_from: Option<u64>) -> Self {
            self.fail_from = fail_from;
            self
        }

        /// Updates the simulated power-loss threshold.
        pub fn set_fail_from(&mut self, fail_from: Option<u64>) {
            self.fail_from = fail_from;
        }

        /// Total number of `erase` and `program` calls attempted so far.
        pub fn ops(&self) -> u64 {
            self.ops
        }

        /// Resets the operation counter to 0.
        pub fn reset_ops(&mut self) {
            self.ops = 0;
        }

        /// Flushes image data to the host OS.
        pub fn sync(&mut self) -> Result<(), NorError> {
            self.file
                .sync_data()
                .map_err(|e| NorError::Io(std::format!("flash image sync failed: {e}")))
        }

        fn check_power(&mut self) -> Result<(), NorError> {
            self.ops += 1;
            if let Some(limit) = self.fail_from {
                if self.ops >= limit {
                    return Err(NorError::PowerLoss(self.ops));
                }
            }
            Ok(())
        }
    }

    impl Sectors for ImageSectors {
        fn erase(&mut self, sector: u8) -> Result<(), NorError> {
            let info = sector_by_number(sector).ok_or(NorError::InvalidSector(sector))?;
            self.check_power()?;
            let offset = (info.base - FLASH_FS_BASE) as u64;
            let erased = vec![0xFFu8; info.size];
            self.file
                .seek(SeekFrom::Start(offset))
                .and_then(|_| self.file.write_all(&erased))
                .and_then(|()| self.file.flush())
                .map_err(|e| NorError::Io(std::format!("flash erase sector {sector}: {e}")))
        }

        fn program(&mut self, address: u32, bytes: &[u8]) -> Result<(), NorError> {
            let offset = offset_for_range(address, bytes.len()).ok_or(NorError::OutOfRange {
                address,
                len: bytes.len(),
            })?;
            self.check_power()?;
            let mut existing = vec![0u8; bytes.len()];
            self.file
                .seek(SeekFrom::Start(offset as u64))
                .and_then(|_| self.file.read_exact(&mut existing))
                .map_err(|e| NorError::Io(std::format!("flash read before program: {e}")))?;
            for (i, (&cur, &wanted)) in existing.iter().zip(bytes.iter()).enumerate() {
                if (cur & wanted) != wanted {
                    return Err(NorError::BitSet {
                        address: address + i as u32,
                        existing: cur,
                        wanted,
                    });
                }
            }
            self.file
                .seek(SeekFrom::Start(offset as u64))
                .and_then(|_| self.file.write_all(bytes))
                .and_then(|()| self.file.flush())
                .map_err(|e| NorError::Io(std::format!("flash program 0x{address:08x}: {e}")))
        }

        fn read(&mut self, address: u32, into: &mut [u8]) -> Result<(), NorError> {
            let offset = offset_for_range(address, into.len()).ok_or(NorError::OutOfRange {
                address,
                len: into.len(),
            })?;
            self.file
                .seek(SeekFrom::Start(offset as u64))
                .and_then(|_| self.file.read_exact(into))
                .map_err(|e| NorError::Io(std::format!("flash read 0x{address:08x}: {e}")))
        }
    }
}

#[cfg(not(target_os = "none"))]
pub use host::ImageSectors;
