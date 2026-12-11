//! The filesystem of the card: `fatfs` over a block device, behind the `Storage` seam of
//! the model.

use alloc::format;
use alloc::string::String;
use alloc::string::ToString;
use alloc::vec::Vec;

use fatfs::{FileSystem, FsOptions};
use specte_model::{Entry, Storage, StorageError};
use std::io::{self, ErrorKind, Read, Write};
use std::sync::{Arc, Mutex};

use crate::blocks::{BlockDevice, Stream};

/// Where the device is while no filesystem is mounted over it.
pub struct Slot<B> {
    held: Arc<Mutex<Option<B>>>,
}

impl<B> Default for Slot<B> {
    fn default() -> Self {
        Slot { held: Arc::default() }
    }
}

impl<B> Clone for Slot<B> {
    fn clone(&self) -> Self {
        Slot { held: self.held.clone() }
    }
}

impl<B> Slot<B> {
    pub(crate) fn put(&self, device: B) {
        *self.held.lock().expect("the slot of the device") = Some(device);
    }

    fn take(&self) -> Option<B> {
        self.held.lock().expect("the slot of the device").take()
    }
}

/// A card with a FAT volume on it, the filesystem the legacy mounts (`pyb.SDCard()` at
/// `/sd`, raw: no partition table, `SDCard.mount`, src/platform.py:76-85). It is the
/// [`Storage`] of a model. The volume is mounted for each call and unmounted after it, as
/// the legacy mounts the card for a save and unmounts it (`with platform.sdcard as sd:`).
/// A device that holds no FAT volume is a card that is there and cannot be used, and every
/// call but `present` answers [`StorageError::Corrupt`].
///
/// **What a loss of power can leave** (the promise of [`Storage::write`] is kept, and this
/// is what is beside it). A file is written under a temporary name, with its whole content,
/// and put under its name only once that is on the device. The temporary name is the name
/// with `tmp` for its extension (`Default.tmp` for `Default.json`, [`Fat::temporary`]): it
/// needs no more entries of the directory than the name itself. The `fatfs` of 0.3.6 refuses to
/// rename onto a name that is taken (`AlreadyExists`), so the old file is removed first and
/// the new one renamed after; and its rename marks the old entries deleted before it writes
/// the new ones. So a loss of power can leave:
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
/// **A directory without room.** The root directory of FAT12 and FAT16 has a fixed count of
/// entries, and a file takes two to four of them (`fatfs` writes its long name and a short
/// one): it is full long before the clusters are. A save that does not go in is a card
/// without room, said before the data is written; a file the card holds is not removed for
/// it, and stays as it is (the legacy truncates it where it is, and goes on). Where the
/// directory has fewer free entries than the name needs, `fatfs` may have written part of
/// the long name when it stops: an entry that belongs to no file, which `fsck` reports and
/// takes back, and no file is touched.
///
/// A temporary file that a loss of power left is removed before the next write of that
/// name; nothing else touches it.
pub struct Fat<B: BlockDevice> {
    slot: Slot<B>,
}

/// An error of the filesystem, as the error of the card. `io_error` says whether the device
/// failed under the filesystem (`FileSystem::io_error`).
fn failed(error: io::Error, io_error: bool) -> StorageError {
    match error.kind() {
        ErrorKind::NotFound => StorageError::NotFound,
        _ if io_error => StorageError::Failed(error.to_string()),
        // the message `fatfs` 0.3.6 gives when no cluster is left (src/table.rs)
        _ if error.to_string().contains("No space left on device") => StorageError::NoRoom,
        _ => StorageError::Failed(error.to_string()),
    }
}

impl<B: BlockDevice> Fat<B> {
    /// The card on a device. Nothing is read from it here: a file that is not a volume is
    /// a card that cannot be used, and the first call on it says so.
    pub fn new(device: B) -> Fat<B> {
        let card = Fat { slot: Slot::default() };
        card.slot.put(device);
        card
    }

    /// The card's device: what is on it is what the device was asked to write.
    pub fn into_device(self) -> B {
        self.slot.take().expect("the device is in its slot when nothing is mounted")
    }

    /// Mounts the volume for one call. A device that is not a FAT volume is `Corrupt`, and
    /// nothing was changed on it. The filesystem does not outlive the call: `fatfs` holds a
    /// `&'static dyn OemCpConverter`, which is not `Send`, and the card of a model is.
    fn mounted<T>(&mut self, call: impl FnOnce(&FileSystem<Stream<B>>) -> io::Result<T>) -> Result<T, StorageError> {
        let Some(device) = self.slot.take() else {
            return Err(StorageError::Failed(String::from("the device is behind a filesystem that is gone")));
        };
        let mounted = FileSystem::new(Stream::to_slot(device, self.slot.clone()), FsOptions::new());
        let fs = match mounted {
            Ok(fs) => fs,
            // the stream was dropped, and gave the device back
            Err(_) => return Err(StorageError::Corrupt),
        };
        let out = call(&fs);
        // whether the device failed under the filesystem: read from the volume, so said
        // too where that read fails
        let io_error = fs.read_status_flags().map(|flags| flags.io_error()).unwrap_or(true);
        // the unmount writes the counts of the volume and clears its dirty flag, as the
        // legacy syncs before it unmounts; then the stream is dropped, and the device
        // is back in its slot
        let synced = fs.unmount();
        match out {
            Ok(value) => synced.map_err(|error| failed(error, true)).map(|()| value),
            Err(error) => Err(failed(error, io_error)),
        }
    }

    /// The entries of the root of the card, as `os.ilistdir` gives them to the legacy
    /// (`SDHost.select_file`, src/hosts/sd.py:71-78): a name, file or directory, and the
    /// size of a file. The name of the volume is not an entry.
    fn entries(fs: &FileSystem<Stream<B>>) -> io::Result<Vec<Entry>> {
        let mut entries = Vec::new();
        for found in fs.root_dir().iter() {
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
                size: if entry.is_file() { u32::try_from(entry.len()).unwrap_or(u32::MAX) } else { 0 },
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
        if with_tmp == name { format!("{name}.tmp") } else { with_tmp }
    }

    /// The save of a file: written under its temporary name, whole, then put under its
    /// name (see what a loss of power can leave).
    fn save(fs: &FileSystem<Stream<B>>, name: &str, data: &[u8]) -> io::Result<()> {
        let temp = Self::temporary(name);
        let root = fs.root_dir();
        // no room is said before anything is written: the new file needs a cluster for
        // every cluster of its size, and the old one is on the card meanwhile
        let stats = fs.stats()?;
        let needed = u32::try_from(data.len().div_ceil(stats.cluster_size() as usize)).unwrap_or(u32::MAX);
        if stats.free_clusters() < needed {
            return Err(io::Error::new(io::ErrorKind::Other, "No space left on device"));
        }
        // what a loss of power left of an earlier save of this name
        let _ = root.remove(&temp);
        // The root directory of FAT12 and FAT16 has a fixed count of entries, and a file
        // takes two to four of them: with too few free, `fatfs` takes the directory for
        // ended and writes past it, where nothing takes the write (`WriteZero`). The file
        // does not go in: that is a card without room. Nothing was removed before this
        // point: a file the card holds stays as it is (the doc comment of the crate says
        // what the legacy does there).
        let mut file = root.create_file(&temp).map_err(directory_full)?;
        file.truncate()?;
        let written = file.write_all(data).and_then(|()| file.flush());
        drop(file);
        written?;
        // the old file goes, then the new one takes its name
        if is_file(&root, name)? {
            root.remove(name)?;
        }
        root.rename(&temp, &root, name)
    }
}

/// The error of a directory without a free entry, as the error `fatfs` gives when no
/// cluster is left (src/table.rs): the card has no room either way, and `failed` reads it so.
/// A volume whose flag says that a read or a write failed under the filesystem is still read
/// as that (`io_error` comes first there).
fn directory_full(error: io::Error) -> io::Error {
    if error.kind() == ErrorKind::WriteZero {
        io::Error::new(io::ErrorKind::Other, "No space left on device")
    } else {
        error
    }
}

/// Whether a file of that name is on the card. The lookups of `fatfs` are its own and not
/// for a caller, so the file is opened: as the legacy's `file_exists` does
/// (`platform.file_exists`, src/platform.py:274-280), which fails for a directory too.
fn is_file<B: BlockDevice>(root: &fatfs::Dir<'_, Stream<B>>, name: &str) -> io::Result<bool> {
    match root.open_file(name) {
        Ok(_) => Ok(true),
        Err(error) if error.kind() == ErrorKind::NotFound || error.to_string().contains("Is a directory") => Ok(false),
        Err(error) => Err(error),
    }
}

impl<B: BlockDevice + Send> Storage for Fat<B> {
    fn present(&mut self) -> bool {
        // the device is attached to the device; whether it can be used is for the rest
        true
    }

    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        self.mounted(Self::entries)
    }

    fn exists(&mut self, name: &str) -> Result<bool, StorageError> {
        // as FAT matches names, without regard to the case of ASCII letters
        self.mounted(|fs| is_file(&fs.root_dir(), name))
    }

    fn read(&mut self, name: &str) -> Result<Vec<u8>, StorageError> {
        self.mounted(|fs| {
            let mut bytes = Vec::new();
            fs.root_dir().open_file(name)?.read_to_end(&mut bytes)?;
            Ok(bytes)
        })
    }

    fn write(&mut self, name: &str, data: &[u8]) -> Result<(), StorageError> {
        self.mounted(|fs| Self::save(fs, name, data))
    }

    fn remove(&mut self, name: &str) -> Result<(), StorageError> {
        self.mounted(|fs| fs.root_dir().remove(name))
    }
}
