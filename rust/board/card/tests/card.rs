//! The card over a block device in memory: what the seam promises, and what a loss of power
//! can leave. The volumes here are made by `fatfs` itself (`format_volume`): a stand-in in
//! a test. What a volume holds after the device wrote to it is read by the DOS tools of the
//! host, never by the code under test: here through `rust/board/tools/sdcard.py`, on a
//! volume the tools made, and end to end on the loopback in
//! `rust/board/tools/test_sdcard.py`.

use fatfs::{FatType, FileSystem, FormatVolumeOptions, FsOptions};
use specte_card::{BlockDevice, Fat, Stream};
use specte_model::{
    Erased, FlashKeyStore, KeyStore, KeystoreError, RandomBytes, Storage, StorageError,
};
use std::io::Seek;

const BLOCK: usize = 512;

/// A call on the device that failed: the number of the call.
#[derive(Debug, PartialEq, Eq)]
struct Failed(u64);

/// A block device in memory: the image of a card, which can be told to fail, and which
/// keeps every block it was asked to write since it was last asked to: the device can be
/// put back as it was after any one of them, which is what a loss of power leaves.
#[derive(Clone, Default)]
struct Ram {
    data: Vec<u8>,
    /// The call of `write` (from 1) that fails, and every one after it.
    fail_from: Option<u64>,
    writes: u64,
    /// The device as it was when the log was started.
    base: Vec<u8>,
    /// Every block written since, in order: where, and what.
    log: Vec<(u64, Vec<u8>)>,
}

impl Ram {
    fn empty(sectors: usize) -> Ram {
        Ram {
            data: vec![0; sectors * BLOCK],
            ..Ram::default()
        }
    }

    /// Starts the log of the writes.
    fn record(&mut self) {
        self.base = self.data.clone();
        self.log.clear();
        self.writes = 0;
    }

    /// The device as it was after its first `writes` writes of the log.
    fn after(&self, writes: usize) -> Ram {
        let mut then = self.clone();
        then.data = self.base.clone();
        for (block, data) in &self.log[..writes.min(self.log.len())] {
            let at = *block as usize * BLOCK;
            then.data[at..at + BLOCK].copy_from_slice(data);
        }
        then.fail_from = None;
        then
    }
}

impl BlockDevice for Ram {
    type Error = Failed;

    fn block_size(&self) -> u32 {
        BLOCK as u32
    }

    fn blocks(&mut self) -> Result<u64, Self::Error> {
        Ok((self.data.len() / BLOCK) as u64)
    }

    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
        let at = block as usize * BLOCK;
        into.copy_from_slice(&self.data[at..at + BLOCK]);
        Ok(())
    }

    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
        self.writes += 1;
        if self.fail_from.is_some_and(|from| self.writes >= from) {
            return Err(Failed(self.writes));
        }
        let at = block as usize * BLOCK;
        self.data[at..at + BLOCK].copy_from_slice(from);
        self.log.push((block, from.to_vec()));
        Ok(())
    }
}

/// A volume made by `fatfs` on an empty device, and its type.
fn volume(sectors: usize, options: FormatVolumeOptions) -> (Ram, FatType) {
    let ram = Ram::empty(sectors);
    let mut stream = Stream::new(ram);
    fatfs::format_volume(&mut stream, options).expect("formatted");
    let ram = stream.into_inner();
    let of = FileSystem::new(Stream::new(ram.clone()), FsOptions::new())
        .expect("mounted")
        .fat_type();
    (ram, of)
}

/// A card on an empty FAT12 volume of 1 MiB, where a cluster is one block.
fn small() -> Fat<Ram> {
    let (ram, of) = volume(2048, FormatVolumeOptions::new());
    assert_eq!(of, FatType::Fat12);
    Fat::new(ram)
}

/// A card on an empty FAT16 volume of 8 MiB.
fn medium() -> Fat<Ram> {
    let (ram, of) = volume(16384, FormatVolumeOptions::new());
    assert_eq!(of, FatType::Fat16);
    Fat::new(ram)
}

fn listed(card: &mut Fat<Ram>) -> Vec<(String, bool, u32)> {
    card.list()
        .expect("listed")
        .into_iter()
        .map(|entry| (entry.name, entry.directory, entry.size))
        .collect()
}

fn names(card: &mut Fat<Ram>) -> Vec<String> {
    listed(card).into_iter().map(|(name, _, _)| name).collect()
}

/// Write, ask, read, list and remove: the calls of the seam on a volume of each type, with
/// the names the legacy gives its files.
#[test]
fn the_seam_on_fat12_fat16_and_fat32() {
    let files: [(&str, &[u8]); 3] = [
        (
            "Default.json",
            b"{\"descriptor\": \"x\", \"label\": \"Default\"}",
        ),
        (
            "bip85-73c5da0a-mnemonic-12-1.txt",
            b"the words, and nothing else",
        ),
        (
            "specter-diy-73c5da0a-0-all.txt",
            b"[73c5da0a/84h/1h/0h]tpub\n[73c5da0a/86h/1h/0h]tpub\n",
        ),
    ];
    let (fat32, of) = volume(70000, FormatVolumeOptions::new().fat_type(FatType::Fat32));
    assert_eq!(of, FatType::Fat32);
    let volumes = [small(), medium(), Fat::new(fat32)];
    for mut card in volumes {
        assert!(card.present());
        assert_eq!(card.list(), Ok(vec![]));
        for (name, bytes) in files {
            assert_eq!(card.exists(name), Ok(false), "{name}");
            assert_eq!(card.read(name), Err(StorageError::NotFound), "{name}");
            card.write(name, bytes).expect("written");
            assert_eq!(card.exists(name), Ok(true), "{name}");
            // FAT matches a name without regard to the case of ASCII letters
            assert_eq!(card.exists(&name.to_ascii_uppercase()), Ok(true), "{name}");
            // whole, and no byte more
            assert_eq!(card.read(name), Ok(bytes.to_vec()), "{name}");
        }
        assert_eq!(
            listed(&mut card),
            files
                .iter()
                .map(|(name, bytes)| (name.to_string(), false, bytes.len() as u32))
                .collect::<Vec<_>>()
        );
        assert_eq!(card.remove("no-such.txt"), Err(StorageError::NotFound));
        card.remove("Default.json").expect("removed");
        assert_eq!(card.exists("Default.json"), Ok(false));
        // the file is written again where it was: the old one goes, the new one is whole
        card.write("Default.json", b"{}").expect("written again");
        assert_eq!(card.read("default.json"), Ok(b"{}".to_vec()));
        assert_eq!(names(&mut card).len(), 3, "{:?}", names(&mut card));
    }
}

/// A file in a folder of the card, by a path of the seam, on a volume of each type: the
/// folders that are not there are made for it; it is read, found, replaced and removed
/// where it is; a folder is listed, and goes once it is empty; a name that is not a path
/// of a file writes nothing. The root shows the one folder of the port beside the files of
/// the legacy, and the DOS tools of the host read what the port wrote in it (#338).
#[test]
fn a_path_of_the_seam_is_a_file_in_a_folder_of_the_card() {
    let (fat32, of) = volume(70000, FormatVolumeOptions::new().fat_type(FatType::Fat32));
    assert_eq!(of, FatType::Fat32);
    let in_folder = |card: &mut Fat<Ram>, path: &str| -> Vec<(String, bool, u32)> {
        card.list_dir(path)
            .expect("listed")
            .into_iter()
            .map(|entry| (entry.name, entry.directory, entry.size))
            .collect()
    };
    for mut card in [small(), medium(), Fat::new(fat32)] {
        // a bare name is a file of the root, as before the seam took a path
        card.write("Default.json", b"{}").expect("written");
        let files: [(&str, &[u8]); 3] = [
            ("specte-rs/label", b"Power cycle"),
            (
                "specte-rs/73c5da0a/regtest/0/descriptor",
                b"wpkh([73c5da0a/44h/1h/0h]tpub/{0,1}/*)",
            ),
            (
                "specte-rs/73c5da0a/regtest/0/meta",
                b"{\"name\": \"Registered\"}",
            ),
        ];
        for (name, bytes) in files {
            assert_eq!(card.exists(name), Ok(false), "{name}");
            assert_eq!(card.read(name), Err(StorageError::NotFound), "{name}");
            card.write(name, bytes).expect("written");
            assert_eq!(card.exists(name), Ok(true), "{name}");
            // FAT matches a name without regard to the case of ASCII letters, in a path too
            assert_eq!(card.exists(&name.to_ascii_uppercase()), Ok(true), "{name}");
            assert_eq!(card.read(name), Ok(bytes.to_vec()), "{name}");
        }
        // the root shows the folder, and not the files in it
        assert_eq!(
            listed(&mut card),
            [
                ("Default.json".to_string(), false, 2),
                ("specte-rs".to_string(), true, 0)
            ]
        );
        assert_eq!(
            in_folder(&mut card, "specte-rs"),
            [
                ("label".to_string(), false, files[0].1.len() as u32),
                ("73c5da0a".to_string(), true, 0)
            ]
        );
        assert_eq!(
            in_folder(&mut card, "specte-rs/73c5da0a"),
            [("regtest".to_string(), true, 0)]
        );
        assert_eq!(
            in_folder(&mut card, "specte-rs/73c5da0a/regtest"),
            [("0".to_string(), true, 0)]
        );
        assert_eq!(
            in_folder(&mut card, "specte-rs/73c5da0a/regtest/0"),
            [
                ("descriptor".to_string(), false, files[1].1.len() as u32),
                ("meta".to_string(), false, files[2].1.len() as u32)
            ]
        );
        // no folder of that path: one that is a file, and one that is not there
        assert!(
            matches!(
                card.list_dir("specte-rs/label"),
                Err(StorageError::Failed(_))
            ),
            "a file is no folder"
        );
        assert_eq!(
            card.list_dir("specte-rs/nowhere"),
            Err(StorageError::NotFound)
        );
        // the file is written again where it was, in its folder: the old one goes whole
        card.write("specte-rs/label", b"Other name")
            .expect("written again");
        assert_eq!(card.read("specte-rs/label"), Ok(b"Other name".to_vec()));
        assert_eq!(
            in_folder(&mut card, "specte-rs"),
            [
                ("label".to_string(), false, 10),
                ("73c5da0a".to_string(), true, 0)
            ]
        );
        // a name that is not a path of a file of the card writes nothing
        for not_a_path in ["", "/file.txt", "specte-rs/", "specte-rs//label"] {
            assert_eq!(
                card.write(not_a_path, b"x"),
                Err(StorageError::Failed(String::from(
                    "not a path of a file of the card"
                ))),
                "{not_a_path:?}"
            );
        }
        // a file where a folder of the path should be: refused, and the file is as it was
        assert!(matches!(
            card.write("specte-rs/label/tmp", b"x"),
            Err(StorageError::Failed(_))
        ));
        assert_eq!(card.read("specte-rs/label"), Ok(b"Other name".to_vec()));
        // a folder goes once it is empty, and not before
        assert!(matches!(
            card.remove("specte-rs/73c5da0a/regtest/0"),
            Err(StorageError::Failed(_))
        ));
        card.remove("specte-rs/73c5da0a/regtest/0/descriptor")
            .expect("removed");
        card.remove("specte-rs/73c5da0a/regtest/0/meta")
            .expect("removed");
        assert_eq!(
            card.exists("specte-rs/73c5da0a/regtest/0/descriptor"),
            Ok(false)
        );
        assert_eq!(
            card.read("specte-rs/73c5da0a/regtest/0/descriptor"),
            Err(StorageError::NotFound)
        );
        card.remove("specte-rs/73c5da0a/regtest/0")
            .expect("the folder, empty, goes");
        assert_eq!(card.list_dir("specte-rs/73c5da0a/regtest"), Ok(vec![]));
        assert_eq!(
            card.list_dir("specte-rs/73c5da0a/regtest/0"),
            Err(StorageError::NotFound)
        );
        // the file of the port as the DOS tools read it, on the image of the device
        let device = card.into_device();
        let dir = scratch("folder");
        let image = dir.join("card.img");
        dumped(&device, &image);
        let read = dos(&["cat", &text(&image), "specte-rs/label"]);
        assert!(read.status.success(), "{}", said(&read));
        assert_eq!(
            read.stdout,
            b"Other name".as_slice(),
            "in a folder too, the bytes the DOS tools read are the bytes written"
        );
        let checked = dos(&["fsck", &text(&image)]);
        assert!(checked.status.success(), "{}", said(&checked));
        let _ = std::fs::remove_dir_all(&dir);
    }
}

/// A write cut short leaves the old file or none of the new one. At every block written
/// for a save, the device is put back as it was after it, the card is mounted again, and
/// the file of the name is the old one whole, or the new one whole, or not there; and
/// where it is not there, the whole of the new file is under the temporary name.
#[test]
fn a_write_cut_short_leaves_the_old_file_or_none_of_the_new_one() {
    for old in [Some("old content, to be replaced"), None] {
        let name = "Default.json";
        let new: Vec<u8> = (0..12_000)
            .map(|at| b"new"[at % 3] + (at % 7) as u8)
            .collect();
        let mut device = {
            let mut card = small();
            if let Some(old) = old {
                card.write(name, old.as_bytes()).expect("the old file");
            }
            card.into_device()
        };
        device.record();
        let mut writing = Fat::new(device);
        writing.write(name, &new).expect("written");
        let device = writing.into_device();
        let cuts = device.log.len();
        assert!(cuts > 8, "{cuts} blocks were written for the save");
        let mut left_without_the_file = Vec::new();
        for cut in 0..cuts {
            let mut then = Fat::new(device.after(cut));
            match then.read(name) {
                Ok(found) if old.is_some_and(|old| found == old.as_bytes()) => {}
                Ok(found) if found == new => {}
                // not there: where there was an old file, that is the window between its
                // removal and the rename, and the whole of the new file is under the
                // temporary name; a first write is simply not under its name yet
                Err(StorageError::NotFound) if old.is_some() => {
                    left_without_the_file.push(cut);
                    let whole = then.read("Default.tmp");
                    assert!(
                        whole.as_ref().is_ok_and(|found| *found == new),
                        "cut at {cut}: the temporary file has {} bytes",
                        whole.as_ref().map(Vec::len).unwrap_or(0)
                    );
                }
                Err(StorageError::NotFound) => {}
                other => panic!("old file {old:?}, cut at {cut}: {other:?}"),
            }
        }
        // the whole of the save is on the card, and the file of the name is the new one
        assert_eq!(Fat::new(device.clone()).read(name), Ok(new.clone()));
        // the window is the removal of the old file and the two writes of the directory
        // that the rename of fatfs makes (see the doc comment of the crate). A first
        // write has no old file to remove: it is inside the rename alone
        println!("old file {old:?}: {cuts} blocks written, {} leave no file of the name: {left_without_the_file:?}", left_without_the_file.len());
        assert!(
            left_without_the_file.len() <= if old.is_some() { 4 } else { 2 },
            "{left_without_the_file:?}"
        );
    }
}

/// No room is said before anything is written, and nothing is.
#[test]
fn no_room_is_no_room_and_nothing_is_written() {
    let mut card = small();
    let too_big = vec![b'x'; 3 * 1024 * 1024];
    assert_eq!(card.write("big.txt", &too_big), Err(StorageError::NoRoom));
    assert_eq!(names(&mut card), Vec::<String>::new());
    // what almost fills the card goes in whole, and the next file does not
    let almost = vec![b'y'; 700 * 1024];
    card.write("almost.txt", &almost).expect("written");
    let before = names(&mut card);
    assert_eq!(card.write("more.txt", &too_big), Err(StorageError::NoRoom));
    assert_eq!(names(&mut card), before);
    assert_eq!(card.read("almost.txt"), Ok(almost));
}

/// A root directory that is full is a card without room: said before the data is written.
/// The volumes the legacy mounts are FAT12 and FAT16 (the card is mounted raw), whose root
/// directory has a fixed count of entries, and a file takes two to four of them: the
/// directory is full long before the clusters are. A file the card holds is not removed for
/// a save that does not go in: it stays as it is (the legacy truncates it where it is: the
/// doc comment of the crate says so).
#[test]
fn a_root_directory_that_is_full_is_a_card_without_room() {
    let mut card = small();
    let mut written = Vec::new();
    let mut refused = None;
    for at in 0..2000 {
        let name = format!("f{at:04}.tmp");
        match card.write(&name, b"x") {
            Ok(()) => written.push(name),
            Err(error) => {
                refused = Some((name, error));
                break;
            }
        }
    }
    let (name, error) = refused.expect("the directory fills before 2000 files");
    println!(
        "{} files went in; the one that does not is {name:?}, with {error:?}",
        written.len()
    );
    assert_eq!(
        error,
        StorageError::NoRoom,
        "a directory without a free entry is a card without room"
    );
    assert!(written.len() > 16, "{} files went in", written.len());
    assert_eq!(names(&mut card), written);
    // a file the card holds is not removed for a save that does not go in
    let before = card.read(&written[0]).expect("the file the card holds");
    assert_eq!(
        card.write(&written[0], b"new"),
        Err(StorageError::NoRoom),
        "no room for the temporary file beside it"
    );
    assert_eq!(
        card.read(&written[0]),
        Ok(before),
        "the file the card holds is as it was"
    );
    assert_eq!(names(&mut card), written, "and no other came");
    // a place is made on the card, and a file goes in
    card.remove(&written[1]).expect("a file removed");
    card.write("another.txt", b"new").expect("written");
    assert_eq!(card.read("another.txt"), Ok(b"new".to_vec()));
}

/// A device that is not a FAT volume: the card is there, and every call says it cannot be
/// used. Nothing is written to it.
#[test]
fn a_device_that_is_not_a_volume_is_corrupt() {
    let mut device = Ram::empty(2048);
    device.record();
    let mut card = Fat::new(device.clone());
    assert!(card.present());
    assert_eq!(card.list(), Err(StorageError::Corrupt));
    assert_eq!(card.exists("Default.json"), Err(StorageError::Corrupt));
    assert_eq!(card.read("Default.json"), Err(StorageError::Corrupt));
    assert_eq!(card.write("Default.json", b"x"), Err(StorageError::Corrupt));
    assert_eq!(card.remove("Default.json"), Err(StorageError::Corrupt));
    let device = card.into_device();
    assert!(device.log.is_empty(), "nothing was written");
}

/// A block device that does not answer from its `from`-th read: a card pulled, a slot that
/// failed. Its writes work, and it counts them.
struct Deaf {
    card: Ram,
    from: u64,
    reads: u64,
}

impl BlockDevice for Deaf {
    type Error = Failed;

    fn block_size(&self) -> u32 {
        BLOCK as u32
    }

    fn blocks(&mut self) -> Result<u64, Self::Error> {
        Ok((self.card.data.len() / BLOCK) as u64)
    }

    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
        self.reads += 1;
        if self.reads >= self.from {
            return Err(Failed(self.reads));
        }
        self.card.read(block, into)
    }

    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
        self.card.write(block, from)
    }
}

/// A device that does not answer when it is read is not said to be corrupt: the card is
/// there, and the call says the device failed, for nothing was read of it and nothing is
/// known of what it holds. It matters to a keystore on a medium with an erase, which wipes
/// a storage that answers `Corrupt` (`FlashKeyStore::open`) and leaves one that answers
/// `Failed` as it is: a read that failed at the mount erases nothing, as the legacy formats
/// nothing it could not read (`FR_DISK_ERR` at the mount, `ports/stm32/main.c:280-286`).
/// Nothing is written to the device, and once it answers again the card is as it was (the
/// review of #560, N3; S6-a2 of #338).
#[test]
fn a_device_that_does_not_answer_is_not_a_corrupt_card() {
    // a card with a file on it, whole
    let mut made = small();
    made.write("Default.json", b"whole").expect("written");
    let mut whole = made.into_device();
    whole.record();

    // the device fails from its first read (the boot sector, where the mount begins) and from
    // its second (the root directory, where a listing goes on): the call says the device
    // failed, and no file is written, renamed or removed
    for from in [1, 2] {
        let mut card = Fat::new(Deaf {
            card: whole.clone(),
            from,
            reads: 0,
        });
        assert!(card.present(), "the card is there");
        for shown in [
            card.list().map(|_| ()),
            card.exists("Default.json").map(|_| ()),
            card.read("Default.json").map(|_| ()),
            card.write("Default.json", b"cut"),
            card.remove("Default.json"),
        ] {
            assert!(
                matches!(shown, Err(StorageError::Failed(_))),
                "failing from read {from}: {shown:?}"
            );
        }
        let device = card.into_device();
        assert!(
            device.card.log.is_empty(),
            "failing from read {from}: nothing was written"
        );
        assert_eq!(device.card.data, whole.base, "the card is as it was");
    }

    // failing from the third read, the boot sector of the next mount: the listing answered
    // before, the reading of the file says the device failed, and nothing is written
    let mut card = Fat::new(Deaf {
        card: whole.clone(),
        from: 3,
        reads: 0,
    });
    let listed: Vec<String> = card
        .list()
        .expect("the listing answers")
        .into_iter()
        .map(|entry| entry.name)
        .collect();
    assert_eq!(listed, [String::from("Default.json")]);
    assert_eq!(
        card.read("Default.json"),
        Err(StorageError::Failed(String::from("IO error: Failed(3)"))),
        "the error says the call that failed"
    );
    let device = card.into_device();
    assert!(device.card.log.is_empty(), "nothing was written");

    // a keystore on it is not opened, and wipes nothing: the answer is the error of the
    // storage, where `Corrupt` is what makes it wipe
    let mut keystore = FlashKeyStore::new(
        Fat::new(Deaf {
            card: whole.clone(),
            from: 1,
            reads: 0,
        }),
        Fixed(0),
    );
    assert!(
        matches!(
            keystore.open(),
            Err(KeystoreError::Storage(StorageError::Failed(_)))
        ),
        "a keystore on a card that does not answer"
    );
    let device = keystore.into_storage().into_device();
    assert!(device.card.log.is_empty(), "nothing was written");
    assert_eq!(device.card.data, whole.base, "the card is as it was");

    // and once the device answers again, the card is as it was
    let mut again = Fat::new(whole.clone());
    assert_eq!(names(&mut again), [String::from("Default.json")]);
    assert_eq!(again.read("Default.json"), Ok(b"whole".to_vec()));
}

/// A byte for the random bytes a keystore asks for: the open asks for none.
struct Fixed(u8);

impl RandomBytes for Fixed {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        bytes.fill(self.0);
        true
    }
}

/// The device fails while a save is under way, at each of its first writes: the error is
/// said, and the file of the name is as it was.
#[test]
fn a_device_that_fails_writes_nothing() {
    let mut card = medium();
    card.write("Default.json", b"old").expect("the old file");
    let mut device = card.into_device();
    device.record();
    let mut writing = Fat::new(device);
    writing
        .write("Default.json", &vec![b'n'; 9000])
        .expect("written");
    let device = writing.into_device();
    let writes = device.log.len();
    assert!(writes > 8, "{writes}");
    // the card as it was before that save, with the device failing from each of its writes
    let before = device.after(0);
    for fail_from in 1..=writes {
        let mut told = before.clone();
        told.fail_from = Some(fail_from as u64);
        let mut card = Fat::new(told);
        let shown = card.write("Default.json", &vec![b'n'; 9000]);
        assert!(
            matches!(shown, Err(StorageError::Failed(_))),
            "fail from {fail_from}: {shown:?}"
        );
        let mut after = card.into_device();
        after.fail_from = None;
        let mut again = Fat::new(after);
        // the old file whole: until the save reached the removal of the old file, which
        // is after the whole of the new one is on the device
        let found = again.read("Default.json");
        assert!(
            matches!(found, Ok(ref bytes) if bytes == b"old"),
            "fail from {fail_from}: {} bytes",
            found.as_ref().map(Vec::len).unwrap_or(0)
        );
    }
}

/// A temporary file (`Default.tmp` for `Default.json`) that a loss of power left is removed
/// before the next write of the name.
#[test]
fn a_stale_temporary_file_goes_before_the_next_write() {
    let mut card = small();
    assert_eq!(Fat::<Ram>::temporary("Default.json"), "Default.tmp");
    assert_eq!(
        Fat::<Ram>::temporary("bip85-73c5da0a-mnemonic-12-1.txt"),
        "bip85-73c5da0a-mnemonic-12-1.tmp"
    );
    assert_eq!(Fat::<Ram>::temporary("abandon.txt"), "abandon.tmp");
    assert_eq!(Fat::<Ram>::temporary("noextension"), "noextension.tmp");
    assert_eq!(
        Fat::<Ram>::temporary("notes.tmp"),
        "notes.tmp.tmp",
        "a name that ends in tmp is not its own temporary file"
    );
    card.write("Default.tmp", b"half of a file")
        .expect("the leftover");
    card.write("Default.json", b"the new file")
        .expect("written");
    assert_eq!(names(&mut card), vec!["Default.json".to_string()]);
    assert_eq!(card.read("Default.json"), Ok(b"the new file".to_vec()));
}

/// A whole block read after a write to part of it gives what was written: the block in the
/// cache goes to the device before the device is read.
#[test]
fn a_whole_block_read_after_a_partial_write_gives_what_was_written() {
    let mut stream = Stream::new(Ram::empty(4));
    stream.seek(std::io::SeekFrom::Start(500)).expect("seek");
    std::io::Write::write_all(&mut stream, &[7u8; 20]).expect("written");
    stream.seek(std::io::SeekFrom::Start(512)).expect("seek");
    let mut block = vec![0u8; BLOCK];
    std::io::Read::read_exact(&mut stream, &mut block).expect("read");
    assert_eq!(
        &block[..8],
        &[7u8; 8],
        "the end of the block before, written in part, then read whole"
    );
    // and the block before it, read whole
    stream.seek(std::io::SeekFrom::Start(0)).expect("seek");
    std::io::Read::read_exact(&mut stream, &mut block).expect("read");
    assert_eq!(&block[500..512], &[7u8; 12]);
}

/// `Stream` against a plain vector: reads and writes of any position and any length give
/// what the vector gives, and what was written is on the device.
#[test]
fn the_stream_reads_and_writes_anywhere() {
    let mut stream = Stream::new(Ram::empty(8));
    let plain_size = 8 * BLOCK;
    let mut plain = vec![0u8; plain_size];
    let mut seed = 7u64;
    let mut next = || {
        seed = seed
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (seed >> 33) as usize
    };
    for _ in 0..600 {
        let at = next() % (plain.len() - 1500);
        let length = next() % 1500;
        let bytes: Vec<u8> = (0..length).map(|_| next() as u8).collect();
        stream
            .seek(std::io::SeekFrom::Start(at as u64))
            .expect("seek");
        if next() % 2 == 0 {
            std::io::Write::write_all(&mut stream, &bytes).expect("written");
            plain[at..at + length].copy_from_slice(&bytes);
        } else {
            let mut found = vec![0u8; length];
            std::io::Read::read_exact(&mut stream, &mut found).expect("read");
            assert_eq!(found, plain[at..at + length], "read at {at}");
        }
    }
    // the end of the stream is the end of the device
    stream.seek(std::io::SeekFrom::End(0)).expect("seek");
    assert_eq!(
        stream.stream_position().expect("position"),
        (8 * BLOCK) as u64
    );
    let written = stream.into_inner();
    assert_eq!(written.data, plain);
}

/// The card can go where the model goes: `Storage` is `Send`, on the board as on the host.
#[test]
fn the_card_is_send() {
    fn is_send<T: Send>(_: T) {}
    is_send(Fat::new(Ram::empty(1)));
    is_send(Fat::new(Ram::empty(70000)));
}

/// The device fails while the first save of a name is under way, at each of its writes:
/// the error is said, the name holds no part of the file, and the next save goes in whole.
#[test]
fn a_first_save_the_device_fails_leaves_no_file_of_the_name() {
    let name = "Default.json";
    let new: Vec<u8> = (0..9000).map(|at| (at % 251) as u8).collect();
    let mut device = medium().into_device();
    device.record();
    let mut writing = Fat::new(device);
    writing.write(name, &new).expect("written");
    let device = writing.into_device();
    let writes = device.log.len();
    assert!(writes > 8, "{writes}");
    // the card as it was before that save, with the device failing from each of its writes
    let before = device.after(0);
    for fail_from in 1..=writes {
        let mut told = before.clone();
        told.fail_from = Some(fail_from as u64);
        let mut card = Fat::new(told);
        let shown = card.write(name, &new);
        assert!(
            matches!(shown, Err(StorageError::Failed(_))),
            "fail from {fail_from}: {shown:?}"
        );
        let mut after = card.into_device();
        after.fail_from = None;
        let mut again = Fat::new(after);
        // whole, or not under the name at all: never a part of it
        match again.read(name) {
            Err(StorageError::NotFound) => {}
            Ok(found) => assert_eq!(
                found, new,
                "fail from {fail_from}: the file under the name is whole"
            ),
            other => panic!("fail from {fail_from}: {other:?}"),
        }
        assert_eq!(
            again.write(name, &new),
            Ok(()),
            "fail from {fail_from}: the next save goes in"
        );
        assert_eq!(
            again.read(name),
            Ok(new.clone()),
            "fail from {fail_from}: the next save is whole"
        );
    }
}

/// A slot of a board, as the card knows it: a device behind a door that can be empty. The
/// calls that reach the device are counted, and the slot can refuse to take its card.
struct Tray {
    device: Ram,
    card: bool,
    refuse: bool,
    taken: usize,
    let_go: usize,
    reads: usize,
    writes: usize,
}

impl Tray {
    fn new(device: Ram) -> Tray {
        Tray {
            device,
            card: true,
            refuse: false,
            taken: 0,
            let_go: 0,
            reads: 0,
            writes: 0,
        }
    }
}

impl BlockDevice for Tray {
    type Error = Failed;

    fn present(&mut self) -> bool {
        self.card
    }

    fn acquire(&mut self) -> Result<(), Self::Error> {
        self.taken += 1;
        if self.refuse {
            Err(Failed(0))
        } else {
            Ok(())
        }
    }

    fn release(&mut self) {
        self.let_go += 1;
    }

    fn block_size(&self) -> u32 {
        BLOCK as u32
    }

    fn blocks(&mut self) -> Result<u64, Self::Error> {
        self.device.blocks()
    }

    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
        self.reads += 1;
        self.device.read(block, into)
    }

    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
        self.writes += 1;
        self.device.write(block, from)
    }
}

/// A slot without a card in it is a card that is not there: `present` says so, and
/// everything else is `Absent`, with nothing asked of the device behind it. A slot that
/// cannot take its card says it failed, and the volume is not read. The card back in the
/// slot, and taken, the same slot is a card again.
#[test]
fn a_slot_without_a_card_is_absent() {
    // the smallest card of the proof for the board (`firmware/examples/card.rs`): 256 KiB
    let (ram, of) = volume(512, FormatVolumeOptions::new());
    assert_eq!(of, FatType::Fat12);
    let mut tray = Tray::new(ram);
    tray.card = false;
    let mut card = Fat::new(tray);
    assert!(!card.present());
    assert_eq!(card.list(), Err(StorageError::Absent));
    assert_eq!(card.exists("Default.json"), Err(StorageError::Absent));
    assert_eq!(card.read("Default.json"), Err(StorageError::Absent));
    assert_eq!(card.write("Default.json", b"x"), Err(StorageError::Absent));
    assert_eq!(card.remove("Default.json"), Err(StorageError::Absent));
    assert_eq!(
        card.erase_media(Erased::Volume),
        Err(StorageError::Absent),
        "the erase of a card that is not there"
    );
    let mut tray = card.into_device();
    assert_eq!(
        (tray.taken, tray.let_go, tray.reads, tray.writes),
        (0, 0, 0, 0),
        "nothing was asked of the slot"
    );

    tray.card = true;
    tray.refuse = true;
    let mut card = Fat::new(tray);
    assert!(card.present(), "the card is in the slot");
    assert!(matches!(card.list(), Err(StorageError::Failed(_))));
    assert!(matches!(
        card.write("Default.json", b"x"),
        Err(StorageError::Failed(_))
    ));
    let mut tray = card.into_device();
    assert_eq!(
        (tray.taken, tray.let_go, tray.reads, tray.writes),
        (2, 0, 0, 0),
        "asked to take the card twice, and let go of none: it holds none"
    );

    tray.refuse = false;
    let mut card = Fat::new(tray);
    assert!(card.present());
    card.write("Default.json", b"x").expect("written");
    assert_eq!(card.read("Default.json"), Ok(b"x".to_vec()));
    let tray = card.into_device();
    // four calls asked the slot to take the card: the two before, which it refused and
    // held none of, and the two now, which it let go after the call
    assert_eq!(
        (tray.taken, tray.let_go),
        (4, 2),
        "taken before each call, let go after each that took the card"
    );
}

/// Where the images of a test go: a directory of its own under the temporary directory of
/// the host.
fn scratch(name: &str) -> std::path::PathBuf {
    let dir = std::env::temp_dir().join(format!("specte-card-{}-{name}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("a directory for the images");
    dir
}

/// One call of `rust/board/tools/sdcard.py`: the DOS tools of the host behind it, and never
/// the code under test. It needs python3, `mkfs.vfat`, the mtools and `fsck.fat`.
fn dos(args: &[&str]) -> std::process::Output {
    let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..");
    let own = root.join(".venv/bin/python");
    let python = if own.is_file() {
        own
    } else {
        std::path::PathBuf::from("python3")
    };
    std::process::Command::new(python)
        .arg(root.join("rust/board/tools/sdcard.py"))
        .args(args)
        .output()
        .expect("python3, for rust/board/tools/sdcard.py")
}

/// What a call of the tools said: for the message of a failure.
fn said(output: &std::process::Output) -> String {
    format!(
        "{}{}",
        String::from_utf8_lossy(&output.stdout),
        String::from_utf8_lossy(&output.stderr)
    )
}

fn text(path: &std::path::Path) -> String {
    path.to_string_lossy().into_owned()
}

/// The device, as a file of the host.
fn dumped(device: &Ram, path: &std::path::Path) {
    std::fs::write(path, &device.data).expect("the image written");
}

/// A file of the host, as the device.
fn loaded(path: &std::path::Path) -> Ram {
    Ram {
        data: std::fs::read(path).expect("the image read"),
        ..Ram::default()
    }
}

/// What the DOS tools list on an image, in the order of the names.
fn listed_by_the_tools(image: &std::path::Path) -> Vec<(String, bool, u32)> {
    let read = dos(&["list", &text(image)]);
    assert!(read.status.success(), "{}", said(&read));
    let mut listed: Vec<(String, bool, u32)> = String::from_utf8_lossy(&read.stdout)
        .lines()
        .map(|line| {
            let entry: serde_json::Value = serde_json::from_str(line).expect("one entry per line");
            (
                entry["name"].as_str().expect("a name").to_string(),
                entry["directory"].as_bool().expect("file or directory"),
                u32::try_from(entry["size"].as_u64().expect("a size")).expect("a size of a file"),
            )
        })
        .collect();
    listed.sort_by(|a, b| a.0.cmp(&b.0));
    listed
}

/// The same code the board runs (`no_std` on the host too) on a volume the DOS tools made.
/// What it writes, the DOS tools read back byte for byte; what they put on the card, it
/// reads back; and what was written is on the device: a second mount finds it, and a
/// removal is gone on a third.
#[test]
fn the_dos_tools_and_the_card_read_each_other_s_files() {
    let dir = scratch("dos");
    let image = dir.join("card.img");
    let made = dos(&["make", &text(&image), "--size", "8"]);
    assert!(made.status.success(), "{}", said(&made));
    let files: [(&str, Vec<u8>); 5] = [
        ("Default.json", b"{\"descriptor\": \"x\"}".to_vec()),
        ("one.txt", b"w".to_vec()),
        ("block.bin", vec![0xA5; BLOCK]),
        ("over.bin", (0..BLOCK + 1).map(|at| at as u8).collect()),
        (
            "bip85-73c5da0a-mnemonic-12-1.txt",
            (0..9000).map(|at| (at % 7 * 36) as u8).collect(),
        ),
    ];
    let mut card = Fat::new(loaded(&image));
    for (name, bytes) in &files {
        card.write(name, bytes).expect("written");
    }
    let mut wanted: Vec<(String, bool, u32)> = files
        .iter()
        .map(|(name, bytes)| (name.to_string(), false, bytes.len() as u32))
        .collect();
    wanted.sort_by(|a, b| a.0.cmp(&b.0));
    // the second mount: what was written is on the device, not in the card object
    let mut again = Fat::new(card.into_device());
    let mut found = listed(&mut again);
    found.sort_by(|a, b| a.0.cmp(&b.0));
    assert_eq!(found, wanted);
    for (name, bytes) in &files {
        assert_eq!(again.read(name), Ok(bytes.clone()), "{name}");
    }
    // the image of the device, as the DOS tools read it
    let device = again.into_device();
    let dump = dir.join("dump.img");
    dumped(&device, &dump);
    assert_eq!(
        listed_by_the_tools(&dump),
        wanted,
        "what the DOS tools list is what the card says it wrote"
    );
    for (name, bytes) in &files {
        let read = dos(&["cat", &text(&dump), name]);
        assert!(read.status.success(), "{name}: {}", said(&read));
        assert_eq!(
            read.stdout,
            bytes.as_slice(),
            "{name}: the bytes the DOS tools read are the bytes written"
        );
    }
    let checked = dos(&["fsck", &text(&dump)]);
    assert!(checked.status.success(), "{}", said(&checked));
    // a file the DOS tools put on the card, read by the card
    let of_the_host: Vec<u8> = (0..7000).map(|at| (at % 253) as u8).collect();
    let file = dir.join("from-host.bin");
    std::fs::write(&file, &of_the_host).expect("the file of the host");
    let put = dos(&["put", &text(&dump), "from-host.bin", &text(&file)]);
    assert!(put.status.success(), "{}", said(&put));
    let mut card = Fat::new(loaded(&dump));
    assert_eq!(card.read("from-host.bin"), Ok(of_the_host.clone()));
    // removed: gone on the next mount, and for the DOS tools
    card.remove("Default.json").expect("removed");
    card.remove("one.txt").expect("removed");
    let last = dir.join("last.img");
    dumped(&card.into_device(), &last);
    let mut after = Fat::new(loaded(&last));
    let mut left = names(&mut after);
    left.sort();
    let mut left_wanted: Vec<String> = [
        "bip85-73c5da0a-mnemonic-12-1.txt",
        "block.bin",
        "from-host.bin",
        "over.bin",
    ]
    .iter()
    .map(|name| name.to_string())
    .collect();
    left_wanted.sort();
    assert_eq!(left, left_wanted);
    let left_tools = listed_by_the_tools(&last);
    assert_eq!(
        left_tools
            .iter()
            .map(|(name, _, _)| name.clone())
            .collect::<Vec<_>>(),
        left_wanted,
        "what the DOS tools list after the removals"
    );
    assert_eq!(
        left_tools
            .iter()
            .find(|(name, _, _)| name == "from-host.bin")
            .map(|(_, _, size)| *size),
        Some(of_the_host.len() as u32)
    );
    let _ = std::fs::remove_dir_all(&dir);
}

/// A card has no erase (S6-a of #338): the device answers `None` to `erase_media`, and the
/// seam refuses it with `Failed`, in words that say what it is
/// (`StorageError::is_cannot_erase`). The card is not touched: a file removed is only
/// unlisted, and its bytes are still in the medium, as they are on a card of the host.
#[test]
fn a_card_without_an_erase_refuses_to_be_erased_and_keeps_what_it_holds() {
    let mut card = small();
    card.write("specte-rs/label", b"Power cycle")
        .expect("written");
    card.remove("specte-rs/label").expect("removed");
    let mut ram = card.into_device();
    assert_eq!(
        ram.erase_media(Erased::Volume),
        None,
        "the device of a card has no erase"
    );
    let before = ram.data.clone();
    let kept = b"Power cycle";
    assert!(
        before.windows(kept.len()).any(|at| at == kept),
        "the bytes of the file removed are still in the medium"
    );
    let mut card = Fat::new(ram);
    for erased in [Erased::Blank, Erased::Volume] {
        let refused = card.erase_media(erased);
        assert!(
            matches!(&refused, Err(StorageError::Failed(_)))
                && refused.unwrap_err().is_cannot_erase(),
            "{erased:?}: refused, and said to be what it is"
        );
    }
    assert_eq!(card.into_device().data, before, "the card is not touched");
}
