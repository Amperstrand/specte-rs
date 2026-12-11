//! The card over a block device in memory: what the seam promises, and what a loss of power
//! can leave. The volumes here are made by `fatfs` itself (`format_volume`): a stand-in in
//! a test. What a volume made by the DOS tools holds after the device wrote to it is read
//! by the DOS tools, not by this crate (`rust/board/tools/test_sdcard.py`).

use fatfs::{FatType, FileSystem, FormatVolumeOptions, FsOptions};
use std::io::Seek;
use specte_card::{BlockDevice, Fat, Stream};
use specte_model::{Storage, StorageError};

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
        Ram { data: vec![0; sectors * BLOCK], ..Ram::default() }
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
    let of = FileSystem::new(Stream::new(ram.clone()), FsOptions::new()).expect("mounted").fat_type();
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
    card.list().expect("listed").into_iter().map(|entry| (entry.name, entry.directory, entry.size)).collect()
}

fn names(card: &mut Fat<Ram>) -> Vec<String> {
    listed(card).into_iter().map(|(name, _, _)| name).collect()
}

/// Write, ask, read, list and remove: the calls of the seam on a volume of each type, with
/// the names the legacy gives its files.
#[test]
fn the_seam_on_fat12_fat16_and_fat32() {
    let files: [(&str, &[u8]); 3] = [
        ("Default.json", b"{\"descriptor\": \"x\", \"label\": \"Default\"}"),
        ("bip85-73c5da0a-mnemonic-12-1.txt", b"the words, and nothing else"),
        ("specter-diy-73c5da0a-0-all.txt", b"[73c5da0a/84h/1h/0h]tpub\n[73c5da0a/86h/1h/0h]tpub\n"),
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
            files.iter().map(|(name, bytes)| (name.to_string(), false, bytes.len() as u32)).collect::<Vec<_>>()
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

/// A write cut short leaves the old file or none of the new one. At every block written
/// for a save, the device is put back as it was after it, the card is mounted again, and
/// the file of the name is the old one whole, or the new one whole, or not there; and
/// where it is not there, the whole of the new file is under the temporary name.
#[test]
fn a_write_cut_short_leaves_the_old_file_or_none_of_the_new_one() {
    for old in [Some("old content, to be replaced"), None] {
        let name = "Default.json";
        let new: Vec<u8> = (0..12_000).map(|at| b"new"[at % 3] + (at % 7) as u8).collect();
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
                    assert!(whole.as_ref().is_ok_and(|found| *found == new), "cut at {cut}: the temporary file has {} bytes", whole.as_ref().map(Vec::len).unwrap_or(0));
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
        assert!(left_without_the_file.len() <= if old.is_some() { 4 } else { 2 }, "{left_without_the_file:?}");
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
    println!("{} files went in; the one that does not is {name:?}, with {error:?}", written.len());
    assert_eq!(error, StorageError::NoRoom, "a directory without a free entry is a card without room");
    assert!(written.len() > 16, "{} files went in", written.len());
    assert_eq!(names(&mut card), written);
    // a file the card holds is not removed for a save that does not go in
    let before = card.read(&written[0]).expect("the file the card holds");
    assert_eq!(card.write(&written[0], b"new"), Err(StorageError::NoRoom), "no room for the temporary file beside it");
    assert_eq!(card.read(&written[0]), Ok(before), "the file the card holds is as it was");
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

/// The device fails while a save is under way, at each of its first writes: the error is
/// said, and the file of the name is as it was.
#[test]
fn a_device_that_fails_writes_nothing() {
    let mut card = medium();
    card.write("Default.json", b"old").expect("the old file");
    let mut device = card.into_device();
    device.record();
    let mut writing = Fat::new(device);
    writing.write("Default.json", &vec![b'n'; 9000]).expect("written");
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
        assert!(matches!(shown, Err(StorageError::Failed(_))), "fail from {fail_from}: {shown:?}");
        let mut after = card.into_device();
        after.fail_from = None;
        let mut again = Fat::new(after);
        // the old file whole: until the save reached the removal of the old file, which
        // is after the whole of the new one is on the device
        let found = again.read("Default.json");
        assert!(matches!(found, Ok(ref bytes) if bytes == b"old"), "fail from {fail_from}: {} bytes", found.as_ref().map(Vec::len).unwrap_or(0));
    }
}

/// A temporary file (`Default.tmp` for `Default.json`) that a loss of power left is removed
/// before the next write of the name.
#[test]
fn a_stale_temporary_file_goes_before_the_next_write() {
    let mut card = small();
    assert_eq!(Fat::<Ram>::temporary("Default.json"), "Default.tmp");
    assert_eq!(Fat::<Ram>::temporary("bip85-73c5da0a-mnemonic-12-1.txt"), "bip85-73c5da0a-mnemonic-12-1.tmp");
    assert_eq!(Fat::<Ram>::temporary("abandon.txt"), "abandon.tmp");
    assert_eq!(Fat::<Ram>::temporary("noextension"), "noextension.tmp");
    assert_eq!(Fat::<Ram>::temporary("notes.tmp"), "notes.tmp.tmp", "a name that ends in tmp is not its own temporary file");
    card.write("Default.tmp", b"half of a file").expect("the leftover");
    card.write("Default.json", b"the new file").expect("written");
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
    assert_eq!(&block[..8], &[7u8; 8], "the end of the block before, written in part, then read whole");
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
        seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        (seed >> 33) as usize
    };
    for _ in 0..600 {
        let at = next() % (plain.len() - 1500);
        let length = next() % 1500;
        let bytes: Vec<u8> = (0..length).map(|_| next() as u8).collect();
        stream.seek(std::io::SeekFrom::Start(at as u64)).expect("seek");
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
    assert_eq!(stream.stream_position().expect("position"), (8 * BLOCK) as u64);
    let written = stream.into_inner();
    assert_eq!(written.data, plain);
}
