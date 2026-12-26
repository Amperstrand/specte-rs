//! The filesystem of the card: `fatfs` over a block device, behind the `Storage` seam of
//! the model.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use fatfs::{FileSystem, FsOptions, IoError as _, Read as _, Write as _};
use specte_model::{Entry, Erased, Storage, StorageError};

use crate::blocks::{BlockDevice, Stream, StreamError};

type FatError = fatfs::Error<StreamError>;
type FatResult<T> = Result<T, FatError>;

/// Wraps a borrowed block device for one mount so that a write failure on final flush
/// inside `Stream::drop` (after `FileSystem::unmount`) is never silently lost.
struct Tracked<'a, B> {
    device: &'a mut B,
    write_error: &'a mut Option<String>,
}

impl<B: BlockDevice> BlockDevice for Tracked<'_, B> {
    type Error = B::Error;

    fn present(&mut self) -> bool {
        self.device.present()
    }

    fn acquire(&mut self) -> Result<(), Self::Error> {
        self.device.acquire()
    }

    fn release(&mut self) {
        self.device.release();
    }

    fn flush(&mut self) -> Result<(), Self::Error> {
        if let Err(error) = self.device.flush() {
            if self.write_error.is_none() {
                *self.write_error = Some(format!("{error:?}"));
            }
            return Err(error);
        }
        Ok(())
    }

    fn block_size(&self) -> u32 {
        self.device.block_size()
    }

    fn blocks(&mut self) -> Result<u64, Self::Error> {
        self.device.blocks()
    }

    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
        self.device.read(block, into)
    }

    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
        if let Err(error) = self.device.write(block, from) {
            if self.write_error.is_none() {
                *self.write_error = Some(format!("{error:?}"));
            }
            return Err(error);
        }
        Ok(())
    }

    fn erase_media(&mut self, erased: Erased) -> Option<Result<(), Self::Error>> {
        // no block of a stream: the answer goes to the call that asked, as it is
        self.device.erase_media(erased)
    }
}

/// A card with a FAT volume on it, the filesystem the legacy mounts (`pyb.SDCard()` at
/// `/sd`, raw: no partition table, `SDCard.mount`, src/platform.py:76-85). It is the
/// [`Storage`] of a model. The volume is mounted for each call and unmounted after it, as
/// the legacy mounts the card for a save and unmounts it (`with platform.sdcard as sd:`).
/// A device that holds no FAT volume is a card that is there and cannot be used, and every
/// call but `present` answers [`StorageError::Corrupt`]. A device that does not answer when
/// it is read is not taken for one: nothing was read of it, so nothing is said of what it
/// holds, and the call answers [`StorageError::Failed`] ([`unmounted`]). The difference is
/// not one of names: a keystore on a medium with an erase wipes a storage that answers
/// `Corrupt` (`FlashKeyStore::open`), and leaves one that answers `Failed` as it is. A
/// device that says that no card is in it ([`BlockDevice::present`]) is a card that is not
/// there: `Absent` to everything else, and nothing is asked of it.
///
/// **What a loss of power can leave** (the promise of [`Storage::write`] is kept, and this
/// is what is beside it). A file is written under a temporary name, with its whole content,
/// and put under its name only once that is on the device. The temporary name is the name
/// with `tmp` for its extension (`Default.tmp` for `Default.json`, [`Fat::temporary`]): it
/// needs no more entries of the directory than the name itself. `fatfs` refuses to rename
/// onto a name that is taken (`AlreadyExists`), so the old file is removed first and the
/// new one renamed after; and its rename marks the old entries deleted before it writes the
/// new ones. So a loss of power can leave:
///
/// - the file as it was, and beside it the temporary file (whole, or an empty or short file: the
///   write of the temporary file was under way, and its directory entry still says what it
///   said when the write began);
/// - no file of the name, and the temporary file with the whole of the new file (between the
///   removal and the rename);
/// - no file of the name, and the clusters of the new file referenced by no entry (inside
///   the rename, between its two writes of the directory: a `fsck` reports them as lost).
///
/// Never a file of the name that is part old and part new, and never a part of the new one
/// under the name: `a_write_cut_short_leaves_the_old_file_or_none_of_the_new_one`, in the
/// tests of the crate, puts the device back as it was after each block of a save.
///
/// **A file in a folder of the card.** A name of the seam that is a path (`folder/file`)
/// is read, looked for and removed where it is: `fatfs` walks the path from the root. A
/// write makes the folders of the path that are not on the card, one by one from the root,
/// and then writes as it writes a file of the root, in that folder: the promise above is
/// the same there, and its temporary file (`label.tmp` in `specte-rs/`) and its windows
/// are the same. A write that fails after the folders were made leaves them on the card,
/// empty; a reader of the port finds nothing in them. The port keeps under one folder of
/// its own at the root (`specte-rs/`), and writes, reads and removes nothing in a folder
/// of the legacy's.
///
/// **A directory without room.** The root directory of FAT12 and FAT16 has a fixed count of
/// entries, and a file takes two to four of them (`fatfs` writes its long name and a short
/// one): it is full long before the clusters are. A save that does not go in is a card
/// without room, said before the data is written; a file the card holds is not removed for
/// it, and stays as it is (the legacy truncates it where it is, and goes on). Where the
/// directory has fewer free entries than the name needs, `fatfs` may have written part of
/// the long name when it stops: an entry that belongs to no file, which `fsck` reports and
/// takes back, and no file is touched.
///
/// **An erase of the card.** [`Storage::erase_media`] is asked of the device itself, with no
/// volume mounted. Where the device has an erase (the NOR flash of the board,
/// `crate::nor::NorCache`) nothing of any file stays in the medium, and the card is what
/// [`Erased`] says. Where it has none (a file image of a card on a host) the call is refused
/// with [`StorageError::cannot_erase`] and the card is not changed. A file removed is only
/// unlisted: its bytes stay in the medium until the card is erased, which is what the wipe of
/// a keystore asks for where it can (#338, slice S6-a).
///
/// A temporary file that a loss of power left is removed before the next write of that
/// name; nothing else touches it.
pub struct Fat<B: BlockDevice> {
    device: B,
}

/// An error of the filesystem, as the error of the card. `io_error` says whether the
/// volume says that a read or a write failed under the filesystem: its own flag, read
/// back (`FileSystem::read_status_flags`); and a write that failed unseen, where the
/// stream puts its last block on the device as it is dropped, is said through it too.
fn failed(error: FatError, io_error: bool) -> StorageError {
    match error {
        fatfs::Error::NotFound => StorageError::NotFound,
        fatfs::Error::Io(ref err) => StorageError::Failed(err.to_string()),
        _ if io_error => StorageError::Failed(error.to_string()),
        fatfs::Error::NotEnoughSpace => StorageError::NoRoom,
        _ => StorageError::Failed(error.to_string()),
    }
}

/// The error of a mount, as the error of the card. The mount reads the device and looks at
/// no name, so its two answers mean two things, and a keystore on a medium with an erase
/// does two things with them (`FlashKeyStore::open` wipes a storage that answers
/// [`StorageError::Corrupt`], #338; the review of #560, N3):
///
/// - [`fatfs::Error::CorruptedFileSystem`]: the device answered, and what it holds is not a
///   volume that holds together (its boot sector; on FAT32, its FSInfo sector too). That is
///   a corrupt card. The legacy reads the same bytes as `FR_NO_FILESYSTEM` (`check_fs`,
///   `lib/oofatfs/ff.c:3083-3100`) and makes the volume anew (`init_flash_fs_part`,
///   `ports/stm32/main.c:271-278`). `Corrupt`.
/// - anything else: nothing is known of what the device holds. `Io` is a read or a seek
///   that failed under the filesystem; the legacy reads that as `FR_DISK_ERR`, says
///   `MPY: can't mount flash` and goes on without `/flash` (`ports/stm32/main.c:280-286`),
///   formatting nothing it could not read. No other answer is one the mount can give
///   through [`Stream`], which fills what it is asked for or fails (`UnexpectedEof`); the
///   mount writes nothing (`WriteZero`, `NotEnoughSpace`) and asks for no name
///   (`InvalidInput`, `NotFound`, `AlreadyExists`, `DirectoryIsNotEmpty`,
///   `InvalidFileNameLength`, `UnsupportedFileNameCharacter`). They go the same way, and so
///   does a variant a later `fatfs` adds (the enum is `#[non_exhaustive]`). `Failed`.
fn unmounted(error: FatError) -> StorageError {
    match error {
        fatfs::Error::CorruptedFileSystem => StorageError::Corrupt,
        other => StorageError::Failed(other.to_string()),
    }
}

impl<B: BlockDevice> Fat<B> {
    /// The card on a device. Nothing is read from it here: a file that is not a volume is
    /// a card that cannot be used, and the first call on it says so.
    pub fn new(device: B) -> Fat<B> {
        Fat { device }
    }

    /// The card's device: what is on it is what the device was asked to write.
    pub fn into_device(self) -> B {
        self.device
    }

    /// Mounts the volume for one call. A device with no medium present answers `Absent`.
    /// A device that is not a FAT volume is `Corrupt`; a device that does not answer its
    /// first read is `Failed` ([`unmounted`]). Nothing was changed on it in either case.
    /// The filesystem does not outlive the call: the device is borrowed for the mount
    /// ([`Tracked`]) and taken back when the call ends, so `Fat<B>` is `Send` whenever
    /// `B` is.
    fn mounted<T>(
        &mut self,
        call: impl FnOnce(&FileSystem<Stream<Tracked<'_, B>>>) -> FatResult<T>,
    ) -> Result<T, StorageError> {
        if !self.device.present() {
            return Err(StorageError::Absent);
        }
        if let Err(error) = self.device.acquire() {
            return Err(if !self.device.present() {
                StorageError::Absent
            } else {
                StorageError::Failed(format!("{error:?}"))
            });
        }
        let result = self.mounted_acquired(call);
        self.device.release();
        result
    }

    fn mounted_acquired<T>(
        &mut self,
        call: impl FnOnce(&FileSystem<Stream<Tracked<'_, B>>>) -> FatResult<T>,
    ) -> Result<T, StorageError> {
        let mut write_error = None;
        let stream = Stream::new(Tracked {
            device: &mut self.device,
            write_error: &mut write_error,
        });
        let fs = match FileSystem::new(stream, FsOptions::new()) {
            Ok(fs) => fs,
            Err(error) => return Err(unmounted(error)),
        };
        let out = call(&fs);
        let io_error = fs
            .read_status_flags()
            .map(|flags| flags.io_error())
            .unwrap_or(true);
        let synced = fs.unmount();
        let flushed = self.device.flush();
        match out {
            Ok(value) => {
                synced.map_err(|error| failed(error, true))?;
                if let Some(error) = write_error {
                    return Err(StorageError::Failed(error));
                }
                if let Err(error) = flushed {
                    return Err(StorageError::Failed(format!("{error:?}")));
                }
                Ok(value)
            }
            Err(error) => Err(failed(
                error,
                io_error || write_error.is_some() || flushed.is_err(),
            )),
        }
    }

    /// The entries of a folder of the card, as `os.ilistdir` gives them to the legacy
    /// (`SDHost.select_file`, src/hosts/sd.py:71-78): a name, file or directory, and the
    /// size of a file. The name of the volume is not an entry.
    fn entries<'a, D: BlockDevice, TP: fatfs::TimeProvider, OCC: fatfs::OemCpConverter>(
        dir: &fatfs::Dir<'a, Stream<D>, TP, OCC>,
    ) -> FatResult<Vec<Entry>> {
        let mut entries = Vec::new();
        for found in dir.iter() {
            let entry = found?;
            let name = entry.file_name();
            if entry.is_dir() && matches!(name.as_str(), "." | "..") {
                continue;
            }
            // an entry with the attribute `VOLUME_ID` alone is the name of the volume
            if !entry.is_file() && !entry.is_dir() {
                continue;
            }
            entries.push(Entry {
                name,
                directory: entry.is_dir(),
                size: if entry.is_file() {
                    u32::try_from(entry.len()).unwrap_or(u32::MAX)
                } else {
                    0
                },
            });
        }
        Ok(entries)
    }

    /// The name a file is written under before it is put under its own: `tmp` for its
    /// extension (`Default.tmp` for `Default.json`). The entries of the directory it needs
    /// are those of the name or fewer: a directory with room for the name has room for the
    /// save.
    pub fn temporary(name: &str) -> String {
        let with_tmp = match name.rfind('.') {
            Some(at) if at > 0 => format!("{}.tmp", &name[..at]),
            _ => format!("{name}.tmp"),
        };
        // a name that ends in `.tmp` would be its own temporary file
        if with_tmp == name {
            format!("{name}.tmp")
        } else {
            with_tmp
        }
    }

    /// The save of a file: written under its temporary name, whole, then put under its
    /// name (see what a loss of power can leave). `folder` is the root (`""`) or the
    /// folders of the path of the file, whose ones that are not on the card are made.
    fn save<D: BlockDevice>(
        fs: &FileSystem<Stream<D>>,
        folder: &str,
        name: &str,
        data: &[u8],
    ) -> FatResult<()> {
        let temp = Self::temporary(name);
        // no room is said before anything is written: the new file needs a cluster for
        // every cluster of its size, and the old one is on the card meanwhile
        let stats = fs.stats()?;
        let needed =
            u32::try_from(data.len().div_ceil(stats.cluster_size() as usize)).unwrap_or(u32::MAX);
        if stats.free_clusters() < needed {
            return Err(fatfs::Error::NotEnoughSpace);
        }
        let dir = Self::folder(fs, folder)?;
        // what a loss of power left of an earlier save of this name
        let _ = dir.remove(&temp);
        // The root directory of FAT12 and FAT16 has a fixed count of entries, and a file
        // takes two to four of them: with too few free, `fatfs` takes the directory for
        // ended and writes past it, where nothing takes the write (`WriteZero`). The file
        // does not go in: that is a card without room. Nothing was removed before this
        // point: a file the card holds stays as it is (the doc comment of the crate says
        // what the legacy does there).
        let mut file = dir.create_file(&temp).map_err(directory_full)?;
        file.truncate()?;
        let written = file.write_all(data).and_then(|()| file.flush());
        drop(file);
        written?;
        // the old file goes, then the new one takes its name
        if is_file(&dir, name)? {
            dir.remove(name)?;
        }
        dir.rename(&temp, &dir, name)
    }

    /// The folder of a path, walked from the root: one that is not on the card is made
    /// (`create_dir` opens one that is there and makes one that is not), and a file of
    /// that name answers `InvalidInput`. `fatfs` makes none between two others by itself.
    fn folder<'a, D: BlockDevice, TP: fatfs::TimeProvider, OCC: fatfs::OemCpConverter>(
        fs: &'a FileSystem<Stream<D>, TP, OCC>,
        folder: &str,
    ) -> FatResult<fatfs::Dir<'a, Stream<D>, TP, OCC>> {
        let mut dir = fs.root_dir();
        if !folder.is_empty() {
            for part in folder.split('/') {
                dir = dir.create_dir(part)?;
            }
        }
        Ok(dir)
    }

    /// A name of the seam as the folder of a path and the file in it: the root (`""`) and
    /// the name where the name is bare. `Failed` where the name is not a path of a file
    /// of the card: nothing in it, or nothing before, after or between its `/`.
    fn split(name: &str) -> Result<(&str, &str), StorageError> {
        let (folder, file) = name.rsplit_once('/').unwrap_or(("", name));
        let no_part =
            |folder: &str| !folder.is_empty() && folder.split('/').any(|part| part.is_empty());
        if name.starts_with('/') || file.is_empty() || no_part(folder) {
            return Err(StorageError::Failed(String::from(
                "not a path of a file of the card",
            )));
        }
        Ok((folder, file))
    }
}

/// The error of a directory without a free entry, mapped to `NotEnoughSpace` so `failed`
/// reports `StorageError::NoRoom`. A device write error still wins (`Error::Io` /
/// `io_error` comes first in `failed`).
fn directory_full(error: FatError) -> FatError {
    if matches!(error, fatfs::Error::WriteZero) {
        fatfs::Error::NotEnoughSpace
    } else {
        error
    }
}

/// Whether a file of that name is on the card. The lookups of `fatfs` are its own and not
/// for a caller, so the file is opened: as the legacy's `file_exists` does
/// (`platform.file_exists`, src/platform.py:274-280), which fails for a directory too.
fn is_file<D: BlockDevice, TP: fatfs::TimeProvider, OCC: fatfs::OemCpConverter>(
    root: &fatfs::Dir<'_, Stream<D>, TP, OCC>,
    name: &str,
) -> FatResult<bool> {
    match root.open_file(name) {
        Ok(_) => Ok(true),
        Err(fatfs::Error::NotFound) => Ok(false),
        // a directory of that name: the only other answer a name of the card gets here
        Err(error @ fatfs::Error::InvalidInput) => match root.open_dir(name) {
            Ok(_) => Ok(false),
            Err(_) => Err(error),
        },
        Err(error) => Err(error),
    }
}

impl<B: BlockDevice + Send> Storage for Fat<B> {
    fn present(&mut self) -> bool {
        self.device.present()
    }

    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        self.mounted(|fs| Self::entries(&fs.root_dir()))
    }

    fn list_dir(&mut self, path: &str) -> Result<Vec<Entry>, StorageError> {
        // a file of that path is not a folder: `fatfs` answers `InvalidInput`, and it stays
        self.mounted(|fs| Self::entries(&fs.root_dir().open_dir(path)?))
    }

    fn exists(&mut self, name: &str) -> Result<bool, StorageError> {
        // as FAT matches names, without regard to the case of ASCII letters
        self.mounted(|fs| is_file(&fs.root_dir(), name))
    }

    fn read(&mut self, name: &str) -> Result<Vec<u8>, StorageError> {
        self.mounted(|fs| {
            let mut file = fs.root_dir().open_file(name)?;
            let mut bytes = Vec::new();
            let mut chunk = [0u8; 512];
            loop {
                match file.read(&mut chunk) {
                    Ok(0) => break,
                    Ok(n) => bytes.extend_from_slice(&chunk[..n]),
                    Err(error) if error.is_interrupted() => {}
                    Err(error) => return Err(error),
                }
            }
            Ok(bytes)
        })
    }

    fn write(&mut self, name: &str, data: &[u8]) -> Result<(), StorageError> {
        // as for every call: a card that is not there says so before anything of the name
        if !self.device.present() {
            return Err(StorageError::Absent);
        }
        let (folder, file) = Self::split(name)?;
        self.mounted(|fs| Self::save(fs, folder, file, data))
    }

    fn remove(&mut self, name: &str) -> Result<(), StorageError> {
        self.mounted(|fs| fs.root_dir().remove(name))
    }

    /// Asked of the device as it is, with no volume mounted: an erase is what the device
    /// has or has not, and a card that is not a volume can be erased all the same.
    fn erase_media(&mut self, erased: Erased) -> Result<(), StorageError> {
        // as for every call: a card that is not there says so before anything is asked
        if !self.device.present() {
            return Err(StorageError::Absent);
        }
        match self.device.erase_media(erased) {
            Some(Ok(())) => Ok(()),
            Some(Err(error)) => Err(StorageError::Failed(format!("{error:?}"))),
            None => Err(StorageError::cannot_erase()),
        }
    }
}
