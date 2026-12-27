//! Slice S2 tests for the virtual NOR flash peripheral (`specte_card::nor`):
//! `Sectors`, `ImageSectors`, `NorCache<E>`, `format_fat12`, and `open_flash`.
//!
//! Each test names the legacy line(s) it holds to (`fa39eb7`, read-only oracle). The tests
//! of S6-a2 of #338 come last: the wipe that erases first, and the volume the legacy makes;
//! then those of S6-b: a read of the flash that does not answer.

use fatfs::{FatType, FileSystem, FsOptions};
use std::fs;
use std::path::{Path, PathBuf};

use specte_card::nor::{block_address, offset_for_range, sector_by_number, sector_for_block};
use specte_card::{
    open_flash, BlockDevice, Fat, ImageSectors, NorCache, NorError, Sectors, Stream, FLASH_FS_BASE,
    FLASH_FS_BLOCKS, FLASH_FS_END, FLASH_FS_SIZE, SECTORS,
};
use specte_model::{
    Attempt, Erased, FlashKeyStore, KeyStore, KeystoreError, Opened, RandomBytes, Storage,
    StorageError,
};

const BLOCK: usize = 512;

fn scratch(name: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("specte-nor-{}-{name}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).expect("scratch dir");
    dir
}

/// Where the files of a volume begin, as its boot sector says: after the reserved sectors,
/// the copies of its table and the entries of its root.
fn files_begin_at(raw: &[u8]) -> usize {
    let word = |at: usize| u16::from_le_bytes([raw[at], raw[at + 1]]) as usize;
    let sector = word(11);
    let reserved = word(14);
    let fats = usize::from(raw[16]);
    let table_sectors = word(22);
    let root_entries = word(17);
    (reserved + fats * table_sectors) * sector + root_entries * 32
}

fn dos(args: &[&str]) -> std::process::Output {
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..");
    let own = root.join(".venv/bin/python");
    let python = if own.is_file() {
        own
    } else {
        PathBuf::from("python3")
    };
    std::process::Command::new(python)
        .arg(root.join("rust/board/tools/sdcard.py"))
        .args(args)
        .output()
        .expect("python3 for rust/board/tools/sdcard.py")
}

fn said(output: &std::process::Output) -> String {
    format!(
        "{}{}",
        String::from_utf8_lossy(&output.stdout),
        String::from_utf8_lossy(&output.stderr)
    )
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum Op {
    Erase(u8),
    Program(u32, usize),
    Read(u32, usize),
}

struct RecordingSectors<E> {
    inner: E,
    log: Vec<Op>,
}

impl<E> RecordingSectors<E> {
    fn new(inner: E) -> Self {
        Self {
            inner,
            log: Vec::new(),
        }
    }
}

impl<E: Sectors> Sectors for RecordingSectors<E> {
    fn erase(&mut self, sector: u8) -> Result<(), NorError> {
        self.log.push(Op::Erase(sector));
        self.inner.erase(sector)
    }

    fn program(&mut self, address: u32, bytes: &[u8]) -> Result<(), NorError> {
        self.log.push(Op::Program(address, bytes.len()));
        self.inner.program(address, bytes)
    }

    fn read(&mut self, address: u32, into: &mut [u8]) -> Result<(), NorError> {
        self.log.push(Op::Read(address, into.len()));
        self.inner.read(address, into)
    }
}

/// Holds to `f469-disco/micropython/ports/stm32/flashbdev.c:80-85` and
/// `boards/stm32f469xi_dboot.ld:11`: sectors 2 (16K @ 0x08008000), 3 (16K @ 0x0800C000),
/// and 4 (64K @ 0x08010000) form 192 blocks of 512 bytes (96 KiB) and no other address.
#[test]
fn blocks_map_exclusively_to_sectors_2_3_and_4() {
    assert_eq!(FLASH_FS_BASE, 0x0800_8000);
    assert_eq!(FLASH_FS_SIZE, 96 * 1024);
    assert_eq!(FLASH_FS_END, 0x0802_0000);
    assert_eq!(FLASH_FS_BLOCKS, 192);
    assert_eq!(SECTORS.len(), 3);

    for bad in [0u8, 1, 5, 6, 11, 22, 23, 255] {
        assert_eq!(sector_by_number(bad), None, "sector {bad} must be rejected");
    }
    assert_eq!(
        sector_by_number(2).map(|s| (s.base, s.size)),
        Some((0x0800_8000, 16 * 1024))
    );
    assert_eq!(
        sector_by_number(3).map(|s| (s.base, s.size)),
        Some((0x0800_C000, 16 * 1024))
    );
    assert_eq!(
        sector_by_number(4).map(|s| (s.base, s.size)),
        Some((0x0801_0000, 64 * 1024))
    );

    for block in 0..FLASH_FS_BLOCKS {
        let addr = block_address(block).expect("valid block");
        assert_eq!(addr, FLASH_FS_BASE + (block as u32) * (BLOCK as u32));
        let (info, off) = sector_for_block(block).expect("valid sector");
        assert_eq!(info.base + off as u32, addr);
        let expected_sector = if block < 32 {
            2
        } else if block < 64 {
            3
        } else {
            4
        };
        assert_eq!(info.number, expected_sector, "block {block}");
        assert!(off + BLOCK <= info.size);
    }
    assert_eq!(block_address(192), None);
    assert_eq!(sector_for_block(192), None);
    assert_eq!(sector_for_block(u64::MAX), None);
    assert_eq!(offset_for_range(0x0800_7FFF, 1), None);
    assert_eq!(offset_for_range(0x0802_0000, 1), None);
    assert_eq!(offset_for_range(0x0801_FFFE, 4), None);

    let dir = scratch("map");
    let img = dir.join("flash.bin");
    let sectors = ImageSectors::create_erased(&img).expect("create erased 96 KiB image");
    assert_eq!(fs::metadata(&img).unwrap().len(), FLASH_FS_SIZE as u64);

    let mut rec = RecordingSectors::new(sectors);
    for bad in [0u8, 1, 5, 11, 22, 23, 255] {
        assert_eq!(rec.erase(bad), Err(NorError::InvalidSector(bad)));
    }
    assert!(matches!(
        rec.program(0x0800_7FFF, &[0x00]),
        Err(NorError::OutOfRange { .. })
    ));
    assert!(matches!(
        rec.program(0x0802_0000, &[0x00]),
        Err(NorError::OutOfRange { .. })
    ));
    assert!(matches!(
        rec.program(0x0801_FFFE, &[0x00; 4]),
        Err(NorError::OutOfRange { .. })
    ));
    rec.log.clear();

    let mut cache = NorCache::new(rec);
    assert_eq!(cache.block_size(), BLOCK as u32);
    assert_eq!(cache.blocks(), Ok(FLASH_FS_BLOCKS));

    // Write every single block 0..192 with a unique marker, then release and read back.
    for block in 0..FLASH_FS_BLOCKS {
        let mut buf = [0u8; BLOCK];
        buf[0] = (block & 0xff) as u8;
        buf[1] = ((block >> 8) & 0xff) as u8;
        buf[BLOCK - 1] = !(block as u8);
        cache.write(block, &buf).expect("write block");
    }
    assert!(matches!(
        cache.write(192, &[0u8; BLOCK]),
        Err(NorError::OutOfRange { .. })
    ));
    let mut probe = [0u8; BLOCK];
    assert!(matches!(
        cache.read(192, &mut probe),
        Err(NorError::OutOfRange { .. })
    ));
    cache.release();

    // Verify every single recorded flash op targeted only sectors 2, 3, or 4.
    for op in &cache.sectors().log {
        match *op {
            Op::Erase(s) => assert!(matches!(s, 2 | 3 | 4), "unexpected sector {s}"),
            Op::Program(addr, len) | Op::Read(addr, len) => {
                assert!(
                    addr >= FLASH_FS_BASE && (addr as usize) + len <= FLASH_FS_END as usize,
                    "out-of-range flash access 0x{addr:08x}+{len}"
                );
            }
        }
    }

    // Reopen fresh from disk and verify every block.
    let reopened = ImageSectors::open(&img).expect("reopen");
    let mut check = NorCache::new(reopened);
    for block in 0..FLASH_FS_BLOCKS {
        let mut buf = [0u8; BLOCK];
        check.read(block, &mut buf).expect("read block");
        assert_eq!(buf[0], (block & 0xff) as u8, "block {block}");
        assert_eq!(buf[1], ((block >> 8) & 0xff) as u8, "block {block}");
        assert_eq!(buf[BLOCK - 1], !(block as u8), "block {block}");
    }
    let _ = fs::remove_dir_all(&dir);
}

/// Holds to NOR flash semantics (section 2.5): erase sets every byte in the sector to `0xFF`
/// without affecting other sectors; program can only clear bits (`1 -> 0`) and refuses any
/// write that would set a bit (`0 -> 1`).
#[test]
fn erase_sets_sector_to_ff_and_program_only_clears_bits() {
    let dir = scratch("nor_bits");
    let img = dir.join("flash.bin");
    let mut sectors = ImageSectors::create_erased(&img).expect("create erased");

    // Initially all 0xFF.
    let raw = fs::read(&img).expect("read image");
    assert_eq!(raw.len(), FLASH_FS_SIZE);
    assert!(raw.iter().all(|&b| b == 0xFF));

    // Clearing bits step by step succeeds: 0xFF -> 0xAA -> 0x88 -> 0x00.
    sectors
        .program(0x0800_8000, &[0xAA, 0xF0])
        .expect("0xFF -> 0xAA, 0xF0");
    sectors
        .program(0x0800_8000, &[0x88, 0x50])
        .expect("0xAA -> 0x88, 0xF0 -> 0x50");
    sectors
        .program(0x0800_8000, &[0x00, 0x50])
        .expect("0x88 -> 0x00, idempotent 0x50");

    let mut readback = [0u8; 2];
    sectors.read(0x0800_8000, &mut readback).expect("read");
    assert_eq!(readback, [0x00, 0x50]);

    // Attempting to set any bit (0 -> 1) is refused and writes nothing.
    let err = sectors.program(0x0800_8000, &[0x00, 0x51]).unwrap_err();
    assert_eq!(
        err,
        NorError::BitSet {
            address: 0x0800_8001,
            existing: 0x50,
            wanted: 0x51,
        }
    );
    // Put known markers in sectors 3 and 4 too.
    sectors
        .program(0x0800_C000, &[0x55, 0x66])
        .expect("sector 3");
    sectors
        .program(0x0801_0000, &[0x11, 0x22])
        .expect("sector 4");

    // Attempting to set a bit in byte 1 while clearing byte 0 leaves both unchanged.
    let err = sectors.program(0x0800_C000, &[0x44, 0x67]).unwrap_err();
    assert_eq!(
        err,
        NorError::BitSet {
            address: 0x0800_C001,
            existing: 0x66,
            wanted: 0x67,
        }
    );
    sectors.read(0x0800_C000, &mut readback).expect("read");
    assert_eq!(
        readback,
        [0x55, 0x66],
        "failed program must not partially write"
    );

    // Erase sector 2: sector 2 returns to all 0xFF, sectors 3 and 4 are untouched.
    sectors.erase(2).expect("erase sector 2");
    let mut s2 = vec![0u8; 16 * 1024];
    sectors.read(0x0800_8000, &mut s2).expect("read");
    assert!(s2.iter().all(|&b| b == 0xFF));
    sectors.read(0x0800_C000, &mut readback).expect("read");
    assert_eq!(readback, [0x55, 0x66]);
    sectors.read(0x0801_0000, &mut readback).expect("read");
    assert_eq!(readback, [0x11, 0x22]);

    // After erase, sector 2 can be programmed with any bytes again.
    sectors
        .program(0x0800_8000, &[0xDE, 0xAD])
        .expect("reprogram after erase");
    sectors.read(0x0800_8000, &mut readback).expect("read");
    assert_eq!(readback, [0xDE, 0xAD]);

    // Erase sectors 3 and 4 independently.
    sectors.erase(3).expect("erase sector 3");
    let mut s3 = vec![0u8; 16 * 1024];
    sectors.read(0x0800_C000, &mut s3).expect("read");
    assert!(s3.iter().all(|&b| b == 0xFF));
    sectors.read(0x0800_8000, &mut readback).expect("read");
    assert_eq!(readback, [0xDE, 0xAD]);
    sectors.read(0x0801_0000, &mut readback).expect("read");
    assert_eq!(readback, [0x11, 0x22]);

    sectors.erase(4).expect("erase sector 4");
    let mut s4 = vec![0u8; 64 * 1024];
    sectors.read(0x0801_0000, &mut s4).expect("read");
    assert!(s4.iter().all(|&b| b == 0xFF));

    let _ = fs::remove_dir_all(&dir);
}

/// Holds to `f469-disco/micropython/ports/stm32/flashbdev.c:188-206,233-274`:
/// reads hit straight from flash when uncached, writes stay in RAM cache for one sector,
/// sector switches flush the previous dirty sector, and `release` flushes the dirty sector.
#[test]
fn nor_cache_batches_writes_within_sector_and_flushes_on_switch_or_release() {
    let dir = scratch("cache");
    let img = dir.join("flash.bin");
    let sectors = ImageSectors::create_erased(&img).expect("create erased");
    let mut cache = NorCache::new(RecordingSectors::new(sectors));

    // Direct read on uncached sector reads only 512 bytes, no erase/program.
    let mut buf = [0u8; BLOCK];
    cache.read(0, &mut buf).expect("read block 0");
    assert!(buf.iter().all(|&b| b == 0xFF));
    assert_eq!(cache.sectors().log, vec![Op::Read(0x0800_8000, BLOCK)]);
    cache.sectors_mut().log.clear();

    // Multiple writes within sector 2 (blocks 0, 1, 31) trigger ONE sector read into RAM
    // and ZERO erases or programs while still in sector 2.
    cache.write(0, &[0x11; BLOCK]).expect("write block 0");
    cache.write(1, &[0x22; BLOCK]).expect("write block 1");
    cache.write(31, &[0x33; BLOCK]).expect("write block 31");
    assert!(cache.is_dirty());
    assert_eq!(cache.sectors().log, vec![Op::Read(0x0800_8000, 16 * 1024)]);

    // Reading cached block 1 returns the dirty RAM value without touching flash.
    cache.read(1, &mut buf).expect("read cached block 1");
    assert_eq!(buf, [0x22; BLOCK]);
    assert_eq!(cache.sectors().log.len(), 1);

    // Reading uncached sector 4 reads straight from flash without flushing sector 2.
    cache.read(64, &mut buf).expect("read uncached sector 4");
    assert_eq!(buf, [0xFF; BLOCK]);
    assert_eq!(
        cache.sectors().log,
        vec![
            Op::Read(0x0800_8000, 16 * 1024),
            Op::Read(0x0801_0000, BLOCK),
        ]
    );
    cache.sectors_mut().log.clear();

    // Switching write to sector 3 flushes sector 2 (erase + program), then reads sector 3.
    cache.write(32, &[0x44; BLOCK]).expect("write block 32");
    assert_eq!(
        cache.sectors().log,
        vec![
            Op::Erase(2),
            Op::Program(0x0800_8000, 16 * 1024),
            Op::Read(0x0800_C000, 16 * 1024),
        ]
    );
    cache.sectors_mut().log.clear();

    // `release()` flushes dirty sector 3 and drops the cache.
    cache.release();
    assert!(!cache.is_dirty());
    assert_eq!(
        cache.sectors().log,
        vec![Op::Erase(3), Op::Program(0x0800_C000, 16 * 1024)]
    );

    // Verify persisted bytes on disk directly.
    let mut disk = ImageSectors::open(&img).expect("open");
    disk.read(0x0800_8000, &mut buf).expect("read");
    assert_eq!(buf, [0x11; BLOCK]);
    disk.read(0x0800_8200, &mut buf).expect("read");
    assert_eq!(buf, [0x22; BLOCK]);
    disk.read(0x0800_BE00, &mut buf).expect("read");
    assert_eq!(buf, [0x33; BLOCK]);
    disk.read(0x0800_C000, &mut buf).expect("read");
    assert_eq!(buf, [0x44; BLOCK]);

    let _ = fs::remove_dir_all(&dir);
}

/// Holds to section 2.5 (`--flash-fail=N`): power loss at the Nth erase or program fails
/// that op and every subsequent write op, leaving nothing further written.
#[test]
fn power_loss_at_nth_op_stops_all_further_writes() {
    let dir = scratch("power_loss");
    let img = dir.join("flash.bin");
    let mut sectors = ImageSectors::create_erased(&img)
        .expect("create erased")
        .with_fail_from(Some(2));

    // Op 1 succeeds.
    sectors
        .program(0x0800_8000, &[0xAA; 16])
        .expect("op 1 succeeds");
    assert_eq!(sectors.ops(), 1);
    let snapshot_after_1 = fs::read(&img).expect("snapshot");

    // Op 2 fails with PowerLoss(2).
    assert_eq!(
        sectors.program(0x0800_8010, &[0xBB; 16]),
        Err(NorError::PowerLoss(2))
    );
    // Op 3 (erase) also fails — nothing more is ever written after power loss.
    assert_eq!(sectors.erase(2), Err(NorError::PowerLoss(3)));
    assert_eq!(fs::read(&img).expect("after"), snapshot_after_1);

    let _ = fs::remove_dir_all(&dir);
}

/// Holds to `rust/board/card/src/fat.rs:70-89` and section 4 S2:
/// FAT12 over `NorCache<ImageSectors>` passes `fsck.fat`, DOS tools read back the exact bytes,
/// and stopping at every erase/program op OR every block write leaves the file whole as before,
/// whole as new, `NotFound` with whole `.tmp`, or `Corrupt` (never a partial file under its name).
#[test]
fn fat_over_nor_cache_survives_power_cut_at_every_op_and_passes_fsck() {
    let dir = scratch("fat_nor");
    let base_img = dir.join("base.bin");
    let sectors = ImageSectors::create_erased(&base_img).expect("create erased");
    let mut fat = open_flash(sectors).expect("format fresh FAT12");
    assert_eq!(fat.list(), Ok(vec![]));

    let old = b"old-pin-state-before-update".to_vec();
    let new = b"new-pin-state-after-atomic-update-0123456789".to_vec();
    fat.write("keystore/pin", &old).expect("write initial file");
    assert_eq!(fat.read("keystore/pin"), Ok(old.clone()));
    drop(fat);

    // Check with DOS tools (`fsck.fat` and `mtools cat`).
    let checked = dos(&["fsck", base_img.to_str().unwrap()]);
    assert!(checked.status.success(), "{}", said(&checked));
    let read = dos(&["cat", base_img.to_str().unwrap(), "keystore/pin"]);
    assert!(read.status.success(), "{}", said(&read));
    assert_eq!(read.stdout, old);

    // Count how many erase/program ops an overwrite takes.
    let probe_img = dir.join("probe.bin");
    fs::copy(&base_img, &probe_img).expect("copy base");
    let mut probe_sectors = ImageSectors::open(&probe_img).expect("open probe");
    probe_sectors.reset_ops();
    let mut probe_fat = Fat::new(NorCache::new(probe_sectors));
    probe_fat.write("keystore/pin", &new).expect("overwrite");
    let total_ops = probe_fat.into_device().into_inner().ops();
    assert!(
        total_ops >= 2,
        "expected at least erase + program, got {total_ops}"
    );

    // Stop power at every single erase/program op 1..=total_ops.
    for fail_at in 1..=total_ops {
        let cut_img = dir.join(format!("cut-{fail_at}.bin"));
        fs::copy(&base_img, &cut_img).expect("copy");
        let sectors = ImageSectors::open(&cut_img)
            .expect("open")
            .with_fail_from(Some(fail_at));
        let mut fat = Fat::new(NorCache::new(sectors));
        let err = fat.write("keystore/pin", &new);
        assert!(
            matches!(err, Err(StorageError::Failed(_))),
            "fail_at={fail_at} must report failure, got {err:?}"
        );
        drop(fat);

        // Reopen cleanly without fault injection and inspect the result.
        let mut reopened = Fat::new(NorCache::new(ImageSectors::open(&cut_img).expect("reopen")));
        match reopened.read("keystore/pin") {
            Ok(bytes) if bytes == old => {}
            Ok(bytes) if bytes == new => {}
            Err(StorageError::Corrupt) => {}
            Err(StorageError::NotFound) => {
                assert_eq!(
                    reopened.read("keystore/pin.tmp"),
                    Ok(new.clone()),
                    "fail_at={fail_at}: missing target must have whole .tmp"
                );
            }
            other => panic!("fail_at={fail_at}: unexpected state {other:?}"),
        }
    }

    // Verify clean completion matches `new` and passes `fsck.fat`.
    let checked = dos(&["fsck", probe_img.to_str().unwrap()]);
    assert!(checked.status.success(), "{}", said(&checked));
    let read = dos(&["cat", probe_img.to_str().unwrap(), "keystore/pin"]);
    assert!(read.status.success(), "{}", said(&read));
    assert_eq!(read.stdout, new);

    let _ = fs::remove_dir_all(&dir);
}

/// Holds to `f469-disco/micropython/ports/stm32/factoryreset.c:104-119`,
/// `init_flash_fs_part` (`ports/stm32/main.c:270-278`), and Test R / T3:
/// an all-`0xFF` image formats a fresh FAT12 volume with no `keystore/` folder;
/// a non-`0xFF` corrupted image is never silently formatted over and reports `Corrupt`.
#[test]
fn erased_96kib_image_formats_fresh_fat12_and_corrupt_non_ff_is_not_formatted() {
    let dir = scratch("erased_vs_corrupt");

    // 1. Fresh erased 96 KiB (all 0xFF) -> formats FAT12 cleanly.
    let fresh_img = dir.join("fresh.bin");
    let sectors = ImageSectors::create_erased(&fresh_img).expect("create erased");
    let mut fat = open_flash(sectors).expect("open_flash formats erased image");
    assert_eq!(fat.list(), Ok(vec![]));
    assert_eq!(fat.exists("keystore/pin"), Ok(false));
    drop(fat);
    let checked = dos(&["fsck", fresh_img.to_str().unwrap()]);
    assert!(checked.status.success(), "{}", said(&checked));

    // 2. Non-0xFF damaged flash (e.g. partial overwrite / tampered boot sector) -> NOT formatted.
    let bad_img = dir.join("bad.bin");
    let mut bad_bytes = vec![0xFFu8; FLASH_FS_SIZE];
    bad_bytes[0] = 0x00;
    bad_bytes[510] = 0x12;
    fs::write(&bad_img, &bad_bytes).expect("write bad image");

    let sectors = ImageSectors::open(&bad_img).expect("open bad image");
    let mut fat = open_flash(sectors).expect("open_flash leaves non-FF untouched");
    assert_eq!(fat.list(), Err(StorageError::Corrupt));
    assert_eq!(fat.read("keystore/pin"), Err(StorageError::Corrupt));
    drop(fat);
    assert_eq!(
        fs::read(&bad_img).expect("read back"),
        bad_bytes,
        "corrupt non-FF flash must not be modified by open_flash"
    );

    let _ = fs::remove_dir_all(&dir);
}

/// Recording BlockDevice wrapper around `NorCache<ImageSectors>` that replays prefixes of
/// block writes (the pattern of `rust/board/card/src/fat.rs:88-89` and `tests/card.rs:246`).
struct BlockLog {
    inner: NorCache<ImageSectors>,
    log: Vec<(u64, Vec<u8>)>,
}

impl BlockDevice for BlockLog {
    type Error = NorError;

    fn block_size(&self) -> u32 {
        self.inner.block_size()
    }

    fn blocks(&mut self) -> Result<u64, Self::Error> {
        self.inner.blocks()
    }

    fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
        self.inner.read(block, into)
    }

    fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
        self.log.push((block, from.to_vec()));
        self.inner.write(block, from)
    }

    fn flush(&mut self) -> Result<(), Self::Error> {
        self.inner.flush()
    }

    fn release(&mut self) {
        self.inner.release();
    }
}

/// Holds to section 4 S2 ("Each write stops at every block: the file is whole as before or
/// whole as new (the pattern of `fat.rs:88-89`)"): stopping after every single 512-byte block
/// written during `Fat::write` over `NorCache` never leaves a partial file under the name.
#[test]
fn fat_write_over_nor_cache_cut_at_every_block_leaves_old_or_new_or_tmp() {
    let dir = scratch("block_cuts");
    for old in [Some(b"old-content-before".as_slice()), None] {
        let base_img = dir.join(if old.is_some() {
            "base_old.bin"
        } else {
            "base_none.bin"
        });
        let sectors = ImageSectors::create_erased(&base_img).expect("create erased");
        let mut fat = open_flash(sectors).expect("format");
        if let Some(old_bytes) = old {
            fat.write("keystore/pin", old_bytes).expect("seed old");
        }
        drop(fat);

        let new: Vec<u8> = (0..2048).map(|i| ((i * 31 + 7) & 0xff) as u8).collect();
        let rec_img = dir.join(if old.is_some() {
            "rec_old.bin"
        } else {
            "rec_none.bin"
        });
        fs::copy(&base_img, &rec_img).expect("copy");
        let logger = BlockLog {
            inner: NorCache::new(ImageSectors::open(&rec_img).expect("open")),
            log: Vec::new(),
        };
        let mut writing = Fat::new(logger);
        writing.write("keystore/pin", &new).expect("write");
        let log = writing.into_device().log;
        assert!(
            log.len() >= 4,
            "expected multiple block writes, got {}",
            log.len()
        );

        for cut in 0..=log.len() {
            let cut_img = dir.join(format!("bcut-{}-{cut}.bin", old.is_some()));
            fs::copy(&base_img, &cut_img).expect("copy");
            let mut replay = NorCache::new(ImageSectors::open(&cut_img).expect("open"));
            for (blk, bytes) in &log[..cut] {
                replay.write(*blk, bytes).expect("replay block");
            }
            replay.flush().expect("flush replayed blocks");
            replay.release();

            let mut reopened =
                Fat::new(NorCache::new(ImageSectors::open(&cut_img).expect("reopen")));
            match reopened.read("keystore/pin") {
                Ok(found) if old.is_some_and(|o| found == o) => {}
                Ok(found) if found == new => {}
                Err(StorageError::NotFound) if old.is_some() => {
                    assert_eq!(
                        reopened.read("keystore/pin.tmp"),
                        Ok(new.clone()),
                        "old=Some cut={cut}: missing file must have whole .tmp"
                    );
                }
                Err(StorageError::NotFound) => {}
                other => panic!(
                    "old={:?} cut={cut}: unexpected {other:?}",
                    old.map(|o| o.len())
                ),
            }
        }
    }
    let _ = fs::remove_dir_all(&dir);
}

struct FixedSeq(usize);

impl RandomBytes for FixedSeq {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        for b in bytes.iter_mut() {
            *b = (self.0 & 0xff) as u8;
            self.0 += 1;
        }
        true
    }
}

const TEST_MNEMONIC: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

/// S2+S3 integration: `FlashKeyStore` over `Fat<NorCache<ImageSectors>>` on a 96 KiB NOR image
/// formats an all-`0xFF` chip as FAT12, writes the four legacy golden files byte for byte,
/// passes `fsck.fat`, persists PIN attempts across reopen (also behind `Box<dyn KeyStore>`),
/// and after `wipe()` is an empty volume with no byte of them left (S6-a), and blank again
/// after `erase_media()`, the factory reset of the console.
#[test]
fn flash_keystore_over_nor_flash_writes_golden_files_and_survives_reopen() {
    const GOLDEN_SECRET: &[u8] =
        include_bytes!("../../../model/tests/keystore-of-the-legacy/keystore/secret");
    const GOLDEN_PIN: &[u8] =
        include_bytes!("../../../model/tests/keystore-of-the-legacy/keystore/pin");
    const GOLDEN_ENC_SECRET: &[u8] =
        include_bytes!("../../../model/tests/keystore-of-the-legacy/keystore/enc_secret");
    const GOLDEN_KEY: &[u8] =
        include_bytes!("../../../model/tests/keystore-of-the-legacy/keystore/reckless.abandon");

    let dir = scratch("ks_golden");
    let img = dir.join("flash.bin");

    // 1. Fresh erased 96 KiB flash -> FAT12 formatted -> Fresh -> set PIN -> save words.
    let fat = open_flash(ImageSectors::create_erased(&img).expect("create erased")).expect("open");
    let mut ks = FlashKeyStore::new(fat, FixedSeq(0));
    assert_eq!(ks.open(), Ok(Opened::Fresh));
    assert_eq!(ks.set_pin("1234"), Ok(()));
    assert_eq!(ks.save_words("abandon", TEST_MNEMONIC), Ok(()));

    let mut fat = ks.into_storage();
    assert_eq!(fat.read("keystore/secret").unwrap(), GOLDEN_SECRET);
    assert_eq!(fat.read("keystore/pin").unwrap(), GOLDEN_PIN);
    assert_eq!(fat.read("keystore/enc_secret").unwrap(), GOLDEN_ENC_SECRET);
    assert_eq!(fat.read("keystore/reckless.abandon").unwrap(), GOLDEN_KEY);
    drop(fat);

    // The same image reopened behind the trait object, as the model will hold it (S4).
    let mut boxed: Box<dyn KeyStore> = Box::new(FlashKeyStore::new(
        open_flash(ImageSectors::open(&img).expect("reopen")).expect("open"),
        FixedSeq(0x90),
    ));
    let opened = boxed.open();
    assert!(
        matches!(
            &opened,
            Ok(Opened::Locked { left: 10, max: 10, files })
                if files == &vec![String::from("abandon")]
        ),
        "the image reopened behind the trait object as {opened:?}"
    );
    drop(boxed);

    // 2. Host DOS fsck.fat validates the 96 KiB FAT12 volume written over NOR.
    let checked = dos(&["fsck", img.to_str().unwrap()]);
    assert!(checked.status.success(), "{}", said(&checked));

    // 3. Reopen: Locked(10/10), wrong PIN persists 9/10, reopen sees 9/10, right PIN unlocks.
    let mut ks2 = FlashKeyStore::new(
        open_flash(ImageSectors::open(&img).expect("reopen")).expect("open"),
        FixedSeq(0xA0),
    );
    assert_eq!(
        ks2.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: vec![String::from("abandon")],
        })
    );
    assert_eq!(ks2.verify("0000"), Ok(Attempt::Wrong { left: 9, max: 10 }));
    drop(ks2);

    let mut ks3 = FlashKeyStore::new(
        open_flash(ImageSectors::open(&img).expect("reopen2")).expect("open2"),
        FixedSeq(0xB0),
    );
    assert_eq!(
        ks3.open(),
        Ok(Opened::Locked {
            left: 9,
            max: 10,
            files: vec![String::from("abandon")],
        })
    );
    assert_eq!(ks3.verify("1234"), Ok(Attempt::Verified));
    assert_eq!(ks3.load_words("abandon").unwrap().as_str(), TEST_MNEMONIC);

    // 4. `wipe()` takes every file off the volume, erases the three sectors and makes an
    //    empty volume in their place (S6-a): no byte of the PIN or of the words is left in the
    //    image, the volume is whole for the DOS tools, and the next start is a device without
    //    a PIN.
    assert_eq!(ks3.wipe(), Ok(()));
    let raw = fs::read(&img).expect("read the image after the wipe");
    assert!(!raw.windows(7).any(|w| w == b"abandon"));
    assert!(!raw.windows(4).any(|w| w == b"1234"));
    assert!(
        raw[files_begin_at(&raw)..].iter().all(|&b| b == 0xFF),
        "every cluster of the volume after the wipe is the erased byte"
    );
    let checked = dos(&["fsck", img.to_str().unwrap()]);
    assert!(checked.status.success(), "{}", said(&checked));

    let mut ks4 = FlashKeyStore::new(
        open_flash(ImageSectors::open(&img).expect("reopen3")).expect("open3"),
        FixedSeq(0xC0),
    );
    assert_eq!(ks4.open(), Ok(Opened::Fresh));

    // 5. The factory reset of the console (`erase_media`) blanks the three sectors and writes
    //    nothing after them: the chip as never written.
    assert_eq!(ks4.erase_media(), Ok(()));
    drop(ks4);
    let raw = fs::read(&img).expect("read erased image");
    assert!(raw.iter().all(|&b| b == 0xFF));

    let _ = fs::remove_dir_all(&dir);
}

/// S2+S3 integration (test L over NOR flash): power cuts at every NOR erase/program op during
/// a wrong PIN, a PIN change, and saving a second key never yield `Opened::Fresh` while keys
/// remain and never yield partial words.
#[test]
fn flash_keystore_over_nor_flash_survives_power_cut_during_writes() {
    let dir = scratch("ks_power_cuts");
    let base_img = dir.join("base.bin");

    // Seed a valid keystore with PIN "1234" and key "abandon".
    let mut seed = FlashKeyStore::new(
        open_flash(ImageSectors::create_erased(&base_img).expect("create")).expect("open"),
        FixedSeq(0),
    );
    assert_eq!(seed.open(), Ok(Opened::Fresh));
    assert_eq!(seed.set_pin("1234"), Ok(()));
    assert_eq!(seed.save_words("abandon", TEST_MNEMONIC), Ok(()));
    drop(seed);

    // 1. Power cut during a wrong PIN attempt.
    let probe_img = dir.join("probe_wrong.bin");
    fs::copy(&base_img, &probe_img).unwrap();
    let mut probe = FlashKeyStore::new(
        open_flash(ImageSectors::open(&probe_img).unwrap()).unwrap(),
        FixedSeq(0x10),
    );
    assert!(matches!(probe.open(), Ok(Opened::Locked { .. })));
    assert_eq!(
        probe.verify("0000"),
        Ok(Attempt::Wrong { left: 9, max: 10 })
    );
    let total_wrong = probe.into_storage().into_device().sectors().ops();
    assert!(total_wrong >= 2);

    for cut in 1..=total_wrong {
        let cut_img = dir.join(format!("wrong_{cut}.bin"));
        fs::copy(&base_img, &cut_img).unwrap();
        let sectors = ImageSectors::open(&cut_img)
            .unwrap()
            .with_fail_from(Some(cut));
        let mut ks = FlashKeyStore::new(open_flash(sectors).unwrap(), FixedSeq(0x10));
        assert!(matches!(ks.open(), Ok(Opened::Locked { .. })));
        let _ = ks.verify("0000");
        drop(ks);

        let raw_before = fs::read(&cut_img).unwrap();
        let all_erased = raw_before.iter().all(|&b| b == 0xFF);
        let mut reopened = FlashKeyStore::new(
            open_flash(ImageSectors::open(&cut_img).unwrap()).unwrap(),
            FixedSeq(0x20),
        );
        match reopened.open().expect("reopen after wrong-PIN cut") {
            Opened::Corrupt => {}
            Opened::Fresh => {
                // Only permitted when NOR sector erase wiped the entire 96 KiB flash to 0xFF
                // (so zero bytes of secret, pin, enc_secret, or any key file survive).
                assert!(
                    all_erased,
                    "wrong cut={cut}: Opened::Fresh with non-0xFF bytes remaining on flash"
                );
                assert_eq!(reopened.files(), Ok(vec![]));
                assert_eq!(
                    reopened.load_words("abandon"),
                    Err(KeystoreError::PinNotSet)
                );
            }
            Opened::Locked { left, max, .. } => {
                assert_eq!(max, 10, "wrong cut={cut}: unexpected max={max}");
                assert!(
                    left == 9 || left == 10,
                    "wrong cut={cut}: unexpected left={left}"
                );
                assert_eq!(reopened.verify("1234"), Ok(Attempt::Verified));
                assert_eq!(
                    reopened.load_words("abandon").unwrap().as_str(),
                    TEST_MNEMONIC
                );
            }
        }
    }

    // 2. Power cut during change_pin("1234", "5678").
    let probe_chg = dir.join("probe_chg.bin");
    fs::copy(&base_img, &probe_chg).unwrap();
    let mut probe = FlashKeyStore::new(
        open_flash(ImageSectors::open(&probe_chg).unwrap()).unwrap(),
        FixedSeq(0x30),
    );
    assert!(matches!(probe.open(), Ok(Opened::Locked { .. })));
    assert_eq!(probe.change_pin("1234", "5678"), Ok(()));
    let total_chg = probe.into_storage().into_device().sectors().ops();
    assert!(total_chg >= 4);

    for cut in 1..=total_chg {
        let cut_img = dir.join(format!("chg_{cut}.bin"));
        fs::copy(&base_img, &cut_img).unwrap();
        let sectors = ImageSectors::open(&cut_img)
            .unwrap()
            .with_fail_from(Some(cut));
        let mut ks = FlashKeyStore::new(open_flash(sectors).unwrap(), FixedSeq(0x30));
        assert!(matches!(ks.open(), Ok(Opened::Locked { .. })));
        let _ = ks.change_pin("1234", "5678");
        drop(ks);

        let raw_before = fs::read(&cut_img).unwrap();
        let all_erased = raw_before.iter().all(|&b| b == 0xFF);
        let mut reopened = FlashKeyStore::new(
            open_flash(ImageSectors::open(&cut_img).unwrap()).unwrap(),
            FixedSeq(0x40),
        );
        match reopened.open().expect("reopen after change_pin cut") {
            Opened::Corrupt => {}
            Opened::Fresh => {
                assert!(
                    all_erased,
                    "chg cut={cut}: Opened::Fresh with non-0xFF bytes remaining on flash"
                );
                assert_eq!(reopened.files(), Ok(vec![]));
            }
            Opened::Locked { .. } => match reopened.verify("1234").expect("try old pin") {
                Attempt::Verified => {
                    assert_eq!(
                        reopened.load_words("abandon").unwrap().as_str(),
                        TEST_MNEMONIC
                    );
                }
                Attempt::Corrupt => {}
                Attempt::Wrong { .. } => match reopened.verify("5678").expect("try new pin") {
                    Attempt::Verified => {
                        assert_eq!(
                            reopened.load_words("abandon").unwrap().as_str(),
                            TEST_MNEMONIC
                        );
                    }
                    Attempt::Corrupt => {
                        // Q5: new pin written before re-wrapped enc_secret -> cleanly wiped.
                    }
                    other => panic!("chg cut={cut}: neither old nor new PIN worked: {other:?}"),
                },
                Attempt::Exhausted => panic!("chg cut={cut}: unexpected exhaustion"),
            },
        }
    }

    // 3. Power cut during save_words("second", TEST_MNEMONIC) with non-0xFF data in sector 3:
    //    even a power cut right after erasing sector 2 MUST yield Opened::Corrupt, never Fresh.
    let multi_img = dir.join("multi.bin");
    fs::copy(&base_img, &multi_img).unwrap();
    let mut pad_fat = open_flash(ImageSectors::open(&multi_img).unwrap()).unwrap();
    pad_fat
        .write("padding.bin", &vec![0x5Au8; 16 * 1024])
        .unwrap();
    drop(pad_fat);

    let probe_save = dir.join("probe_save.bin");
    fs::copy(&multi_img, &probe_save).unwrap();
    let mut probe_v = FlashKeyStore::new(
        open_flash(ImageSectors::open(&probe_save).unwrap()).unwrap(),
        FixedSeq(0x50),
    );
    assert!(matches!(probe_v.open(), Ok(Opened::Locked { .. })));
    assert_eq!(probe_v.verify("1234"), Ok(Attempt::Verified));
    let verify_ops = probe_v.into_storage().into_device().sectors().ops();

    let probe_save2 = dir.join("probe_save2.bin");
    fs::copy(&multi_img, &probe_save2).unwrap();
    let mut probe_s = FlashKeyStore::new(
        open_flash(ImageSectors::open(&probe_save2).unwrap()).unwrap(),
        FixedSeq(0x50),
    );
    assert!(matches!(probe_s.open(), Ok(Opened::Locked { .. })));
    assert_eq!(probe_s.verify("1234"), Ok(Attempt::Verified));
    assert_eq!(probe_s.save_words("second", TEST_MNEMONIC), Ok(()));
    let total_save = probe_s.into_storage().into_device().sectors().ops();
    assert!(total_save > verify_ops);

    let mut saw_corrupt = false;
    for cut in (verify_ops + 1)..=total_save {
        let cut_img = dir.join(format!("save_{cut}.bin"));
        fs::copy(&multi_img, &cut_img).unwrap();
        let sectors = ImageSectors::open(&cut_img)
            .unwrap()
            .with_fail_from(Some(cut));
        let mut ks = FlashKeyStore::new(open_flash(sectors).unwrap(), FixedSeq(0x50));
        assert!(matches!(ks.open(), Ok(Opened::Locked { .. })));
        assert_eq!(ks.verify("1234"), Ok(Attempt::Verified));
        let _ = ks.save_words("second", TEST_MNEMONIC);
        drop(ks);

        let mut reopened = FlashKeyStore::new(
            open_flash(ImageSectors::open(&cut_img).unwrap()).unwrap(),
            FixedSeq(0x60),
        );
        match reopened.open().expect("reopen after save_words cut") {
            Opened::Corrupt => saw_corrupt = true,
            Opened::Locked { .. } => {
                assert_eq!(reopened.verify("1234"), Ok(Attempt::Verified));
                assert_eq!(
                    reopened.load_words("abandon").unwrap().as_str(),
                    TEST_MNEMONIC,
                    "save cut={cut}: existing key must stay intact"
                );
                match reopened.load_words("second") {
                    Ok(words) => assert_eq!(words.as_str(), TEST_MNEMONIC),
                    Err(KeystoreError::NotFound) | Err(KeystoreError::Seal(_)) => {}
                    other => panic!("save cut={cut}: unexpected load_words(second): {other:?}"),
                }
            }
            Opened::Fresh => panic!(
                "save cut={cut}: Opened::Fresh forbidden when non-0xFF data remains in sector 3"
            ),
        }
    }
    assert!(
        saw_corrupt,
        "expected at least one power cut to land after sector erase and produce Opened::Corrupt"
    );

    let _ = fs::remove_dir_all(&dir);
}

/// S6-a of #338, the erase of the device: behind `Fat`, `Storage::erase_media` reaches the
/// NOR flash (`BlockDevice::erase_media`), asked of the device itself with no volume mounted.
/// `Erased::Blank` erases the three sectors and writes nothing after: the image is as a chip
/// never written. `Erased::Volume` erases them and makes an empty FAT12 volume in their place
/// in the same call: whole for the DOS tools, with the erased byte in every cluster. Both take
/// every byte of what was on the image off, and the start after each is a device without a
/// PIN, which takes a new one in the same run.
#[test]
fn erase_media_blanks_the_sectors_or_makes_an_empty_volume_in_their_place() {
    let dir = scratch("erase_media");
    let img = dir.join("flash.bin");
    let mut ks = FlashKeyStore::new(
        open_flash(ImageSectors::create_erased(&img).expect("create erased")).expect("open"),
        FixedSeq(0),
    );
    assert_eq!(ks.open(), Ok(Opened::Fresh));
    assert_eq!(ks.set_pin("1234"), Ok(()));
    assert_eq!(ks.save_words("abandon", TEST_MNEMONIC), Ok(()));
    let mut fat = ks.into_storage();
    let secret = fat.read("keystore/secret").expect("the secret");
    let pin = fat.read("keystore/pin").expect("the file of the PIN");
    let words = fat
        .read("keystore/reckless.abandon")
        .expect("the file of the key");
    drop(fat);
    let before = fs::read(&img).expect("the image");

    for erased in [Erased::Blank, Erased::Volume] {
        fs::write(&img, &before).expect("the image as it was");
        let mut card = Fat::new(NorCache::new(ImageSectors::open(&img).expect("open")));
        assert_eq!(card.erase_media(erased), Ok(()), "{erased:?}");
        let ops = card.into_device().sectors().ops();
        let raw = fs::read(&img).expect("the image after the erase");
        for (name, gone) in [
            ("the secret", &secret),
            ("the PIN file", &pin),
            ("the key file", &words),
        ] {
            assert!(
                !raw.windows(16).any(|at| at == &gone[..16]),
                "{erased:?}: the image holds {name} of before"
            );
        }
        match erased {
            Erased::Blank => {
                assert_eq!(
                    ops, 3,
                    "the three sectors erased, and nothing written after"
                );
                assert!(raw.iter().all(|&b| b == 0xFF), "a chip never written");
            }
            Erased::Volume => {
                assert_eq!(
                    ops, 5,
                    "the three sectors erased, the volume made after them"
                );
                let checked = dos(&["fsck", img.to_str().unwrap()]);
                assert!(checked.status.success(), "{}", said(&checked));
                assert!(
                    raw[files_begin_at(&raw)..].iter().all(|&b| b == 0xFF),
                    "every cluster of the volume is the erased byte"
                );
            }
        }

        // the start after each: a device without a PIN, and a new one set in the same run
        let mut next = FlashKeyStore::new(
            open_flash(ImageSectors::open(&img).expect("open again")).expect("the volume"),
            FixedSeq(0x40),
        );
        assert_eq!(next.open(), Ok(Opened::Fresh), "{erased:?}");
        assert_eq!(next.files(), Ok(vec![]), "{erased:?}: no key of before");
        assert_eq!(
            next.set_pin("4321"),
            Ok(()),
            "{erased:?}: a PIN is set in the same run"
        );
    }

    let _ = fs::remove_dir_all(&dir);
}

/// S6-a of #338, the power lost in the erase of the device: at each of the three erases, and
/// at the two operations of the volume made after them, the image is as it was (nothing had
/// begun), or a flash without a volume (a sector erased, the next not: the padding of before
/// still in the other sectors), or a chip never written. Never a volume with less on it than
/// before. What is not a volume, the next start erases and makes anew (`Opened::Corrupt`),
/// and the bytes of before are gone; blank, it is a device without a PIN.
#[test]
fn a_power_cut_in_the_erase_leaves_the_flash_as_it_was_without_a_volume_or_blank() {
    let dir = scratch("erase_cuts");
    let base = dir.join("base.bin");
    let mut ks = FlashKeyStore::new(
        open_flash(ImageSectors::create_erased(&base).expect("create erased")).expect("open"),
        FixedSeq(0),
    );
    assert_eq!(ks.open(), Ok(Opened::Fresh));
    assert_eq!(ks.set_pin("1234"), Ok(()));
    // a padding of 48 KiB: bytes of before in each of the three sectors
    let mut fat = ks.into_storage();
    fat.write("padding.bin", &vec![0x5Au8; 48 * 1024])
        .expect("the padding");
    drop(fat);
    let before = fs::read(&base).expect("the image");
    let padding = |raw: &[u8]| raw.windows(64).any(|at| at.iter().all(|&b| b == 0x5A));
    assert!(padding(&before), "the padding is on the image");

    for erased in [Erased::Blank, Erased::Volume] {
        let ops = if erased == Erased::Blank { 3 } else { 5 };
        for cut in 1..=ops {
            let img = dir.join(format!("cut-{}-{cut}.bin", erased == Erased::Volume));
            fs::copy(&base, &img).expect("copy");
            let sectors = ImageSectors::open(&img)
                .expect("open")
                .with_fail_from(Some(cut));
            let mut card = Fat::new(NorCache::new(sectors));
            assert!(
                matches!(card.erase_media(erased), Err(StorageError::Failed(_))),
                "{erased:?}, stop {cut}"
            );
            drop(card);

            let raw = fs::read(&img).expect("the image the cut left");
            if cut == 1 {
                assert_eq!(raw, before, "{erased:?}, stop {cut}: nothing had begun");
                continue;
            }
            if raw.iter().all(|&b| b == 0xFF) {
                // a chip never written: the start after makes a volume and a keystore
                let mut next = FlashKeyStore::new(
                    open_flash(ImageSectors::open(&img).expect("open")).expect("open"),
                    FixedSeq(0x40),
                );
                assert_eq!(
                    next.open(),
                    Ok(Opened::Fresh),
                    "{erased:?}, stop {cut}: blank"
                );
                continue;
            }
            // a sector erased and the next not: no volume, and the start after erases what is
            // left and makes it anew
            let mut card = Fat::new(NorCache::new(ImageSectors::open(&img).expect("open")));
            assert_eq!(
                card.list(),
                Err(StorageError::Corrupt),
                "{erased:?}, stop {cut}"
            );
            drop(card);
            let mut next = FlashKeyStore::new(
                Fat::new(NorCache::new(ImageSectors::open(&img).expect("open"))),
                FixedSeq(0x40),
            );
            assert_eq!(next.open(), Ok(Opened::Corrupt), "{erased:?}, stop {cut}");
            drop(next);
            let after = fs::read(&img).expect("the image after the start");
            assert!(
                !padding(&after),
                "{erased:?}, stop {cut}: the padding of before is still on the image after the start"
            );
            let checked = dos(&["fsck", img.to_str().unwrap()]);
            assert!(checked.status.success(), "{}", said(&checked));
        }
    }

    let _ = fs::remove_dir_all(&dir);
}

// ------------------------------------------------------------------------------------------------
// S6-a2 of #338: the review of #560, N2 and N4, on the volume of the board.
// ------------------------------------------------------------------------------------------------

/// The files of the folder of the keystore on an image, as the card reads them.
fn keystore_files(image: &Path) -> Vec<Vec<u8>> {
    let mut card = Fat::new(NorCache::new(
        ImageSectors::open(image).expect("the image opens"),
    ));
    let mut read = Vec::new();
    for entry in card
        .list_dir("keystore")
        .expect("the folder of the keystore")
    {
        if !entry.directory {
            let path = format!("keystore/{}", entry.name);
            read.push(card.read(&path).expect("the file"));
        }
    }
    read
}

/// The runs that say a file of the keystore is somewhere in an image: the first sixteen
/// bytes of every block of it (a file of more than one cluster begins in one sector and
/// goes on in another).
fn runs_of(files: &[Vec<u8>]) -> Vec<Vec<u8>> {
    files
        .iter()
        .flat_map(|file| {
            file.chunks(BLOCK)
                .map(|piece| piece[..piece.len().min(16)].to_vec())
        })
        .collect()
}

/// Whether the image holds one of the runs anywhere.
fn holds(image: &[u8], runs: &[Vec<u8>]) -> bool {
    runs.iter()
        .any(|run| image.windows(run.len()).any(|at| at == run))
}

/// Bytes without order for a keystore a start makes: none of them is a run of a keystore
/// made with [`FixedSeq`], whose bytes follow each other.
struct Noise(u64);

impl RandomBytes for Noise {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        for byte in bytes.iter_mut() {
            self.0 ^= self.0 << 13;
            self.0 ^= self.0 >> 7;
            self.0 ^= self.0 << 17;
            *byte = self.0 as u8;
        }
        true
    }
}

/// What `fsck.fat` says of an image, without the line that counts the files: that one
/// changes with what was written.
fn what_fsck_says(image: &Path) -> Vec<String> {
    let checked = dos(&["fsck", image.to_str().unwrap()]);
    said(&checked)
        .lines()
        .filter(|line| !line.contains("files,"))
        .map(String::from)
        .collect()
}

/// S6-a2 of #338 (the review of #560, N2): the wipe asks the erase first, and takes no
/// file off one by one. Read on the image a loss of power left, before anything starts on
/// it, a stop at each of the five erases and programs of the wipe leaves one of three
/// things. The keystore whole as it was, for nothing had begun: the next start asks for its
/// PIN and opens by it. A flash that is not a volume, with the bytes the erases had not
/// reached: nothing finds them, and the next start erases them and makes a volume and a
/// keystore without a PIN. A flash that is blank. **Never a volume that holds the bytes of
/// the keystore and does not ask for its PIN**, which is what the order of before left for
/// one stop, between the folder taken off and the first sector erased. The keystore has 64
/// keys here, so that its files lie in the three sectors and the erase of the first does
/// not take the bytes in the others.
#[test]
fn the_wipe_asks_the_erase_first_and_a_cut_in_it_leaves_the_keystore_whole_or_no_volume() {
    const KEYS: usize = 64;
    const PIN: &str = "1234";
    let dir = scratch("wipe_cuts");
    let base = dir.join("base.bin");

    // a keystore under a PIN, with a key file in each of the three sectors
    let mut ks = FlashKeyStore::new(
        open_flash(ImageSectors::create_erased(&base).expect("create erased")).expect("format"),
        FixedSeq(0),
    );
    assert_eq!(ks.open(), Ok(Opened::Fresh));
    assert_eq!(ks.set_pin(PIN), Ok(()));
    for at in 0..KEYS {
        assert_eq!(
            ks.save_words(&format!("k{at:02}"), TEST_MNEMONIC),
            Ok(()),
            "key {at}"
        );
    }
    drop(ks);
    let before = fs::read(&base).expect("the image");
    let runs = runs_of(&keystore_files(&base));
    assert_eq!(
        runs.len(),
        KEYS + 3,
        "a run for each key file, for the secret, for the file of the PIN and for `enc_secret`"
    );
    for sector in SECTORS {
        let from = sector.first_block as usize * BLOCK;
        assert!(
            holds(&before[from..from + sector.size], &runs),
            "the keystore has its bytes in sector {}",
            sector.number
        );
    }

    // 1. The wipe whole, on a flash that says each operation it is asked: five, and the
    //    first is the erase of the first sector; no file is taken off before them. Asked of
    //    a keystore behind its PIN, which is asked for nothing.
    let whole = dir.join("whole.bin");
    fs::copy(&base, &whole).expect("copy");
    let mut ks = FlashKeyStore::new(
        Fat::new(NorCache::new(RecordingSectors::new(
            ImageSectors::open(&whole).expect("open"),
        ))),
        FixedSeq(0x40),
    );
    assert!(
        matches!(ks.open(), Ok(Opened::Locked { left: 10, .. })),
        "a keystore behind its PIN"
    );
    assert_eq!(ks.wipe(), Ok(()));
    assert_eq!(
        ks.files(),
        Err(KeystoreError::NotOpened),
        "closed by the wipe"
    );
    let asked: Vec<Op> = ks
        .into_storage()
        .into_device()
        .into_inner()
        .log
        .iter()
        .filter(|op| !matches!(op, Op::Read(..)))
        .cloned()
        .collect();
    assert_eq!(
        asked,
        [
            Op::Erase(2),
            Op::Erase(3),
            Op::Erase(4),
            Op::Erase(2),
            Op::Program(FLASH_FS_BASE, 16 * 1024),
        ],
        "the three sectors erased, then the volume made in the first: nothing before the first erase"
    );
    let raw = fs::read(&whole).expect("the image after the wipe");
    assert!(
        !holds(&raw, &runs),
        "nothing of the keystore stays in the flash"
    );
    let checked = dos(&["fsck", whole.to_str().unwrap()]);
    assert!(checked.status.success(), "{}", said(&checked));

    // 2. The power lost at each of the five.
    let mut whole_stops = Vec::new();
    let mut unlisted_stops = Vec::new();
    let mut blank_stops = Vec::new();
    for stop in 1..=5u64 {
        let img = dir.join(format!("cut-{stop}.bin"));
        fs::copy(&base, &img).expect("copy");
        let sectors = ImageSectors::open(&img)
            .expect("open")
            .with_fail_from(Some(stop));
        let mut ks = FlashKeyStore::new(Fat::new(NorCache::new(sectors)), FixedSeq(0x80));
        if stop % 2 == 1 {
            // the wipe of a keystore behind its PIN, which is asked for nothing
            assert!(matches!(ks.open(), Ok(Opened::Locked { left: 10, .. })));
        }
        assert!(
            matches!(
                ks.wipe(),
                Err(KeystoreError::Storage(StorageError::Failed(_)))
            ),
            "stop {stop}: the power is lost in the wipe"
        );
        assert_eq!(
            ks.files(),
            Err(KeystoreError::NotOpened),
            "stop {stop}: closed"
        );
        drop(ks);

        let raw = fs::read(&img).expect("the image the cut left");
        let on = holds(&raw, &runs);
        if raw == before {
            // nothing had begun: the keystore is whole, and opens by its PIN
            assert!(on, "stop {stop}: the keystore is whole on the image");
            let mut next = FlashKeyStore::new(
                open_flash(ImageSectors::open(&img).expect("open")).expect("the volume"),
                Noise(0xA0),
            );
            assert!(
                matches!(next.open(), Ok(Opened::Locked { left: 10, files, .. }) if files.len() == KEYS),
                "stop {stop}: the next start asks for the PIN of before"
            );
            assert_eq!(next.verify(PIN), Ok(Attempt::Verified), "stop {stop}");
            assert_eq!(
                next.load_words("k63")
                    .expect("stop {stop}: the key")
                    .as_str(),
                TEST_MNEMONIC
            );
            whole_stops.push(stop);
            continue;
        }

        // the erase under way: the volume gone with its boot sector, or the flash blank.
        // The bytes that are still there are found by nothing
        let mut card = Fat::new(NorCache::new(ImageSectors::open(&img).expect("open")));
        assert_eq!(
            card.list(),
            Err(StorageError::Corrupt),
            "stop {stop}: no volume on the flash"
        );
        drop(card);
        if raw.iter().all(|&byte| byte == 0xFF) {
            assert!(
                !on,
                "stop {stop}: a blank flash holds no byte of the keystore"
            );
            blank_stops.push(stop);
        } else {
            assert!(
                on,
                "stop {stop}: the erases had not reached the bytes that are on the flash"
            );
            unlisted_stops.push(stop);
        }

        // the start after erases what is there and makes a volume and a keystore without a
        // PIN
        let mut next = FlashKeyStore::new(
            Fat::new(NorCache::new(ImageSectors::open(&img).expect("open"))),
            Noise(0xA0),
        );
        assert_eq!(
            next.open(),
            Ok(Opened::Corrupt),
            "stop {stop}: the start after erases and makes anew"
        );
        assert_eq!(
            next.files(),
            Ok(vec![]),
            "stop {stop}: a device without a key"
        );
        drop(next);
        let after = fs::read(&img).expect("the image after the start");
        assert!(
            !holds(&after, &runs),
            "stop {stop}: no byte of the keystore of before is on the flash after the start"
        );
        let checked = dos(&["fsck", img.to_str().unwrap()]);
        assert!(checked.status.success(), "{}", said(&checked));
    }
    assert_eq!(
        whole_stops,
        [1],
        "only the stop before anything began leaves the keystore whole"
    );
    assert_eq!(
        unlisted_stops,
        [2, 3],
        "the bytes of the sectors the erase had not reached are on a flash that is no volume"
    );
    assert_eq!(
        blank_stops,
        [4, 5],
        "the three sectors erased, and the first erase of the volume"
    );

    let _ = fs::remove_dir_all(&dir);
}

/// The files the factory reset of the legacy writes on the new volume, as it writes them:
/// the arrays `fresh_boot_py` (`ports/stm32/factoryreset.c:37-49`), `fresh_main_py`
/// (`:51-52`) and `fresh_readme_txt` (`:60-71`), one line of the C to one line here. The
/// board has USB (`boards/STM32F469DISC/mpconfigboard.h:16`), so the two lines of `boot.py`
/// under `MICROPY_HW_ENABLE_USB` are in, as is `README.txt`; the fourth file, of the driver,
/// `pybcdc.inf`, is made at the build (`genhdr/pybcdc_inf.h`) and is not in the tree: it is
/// not here.
///
/// `boot.py` and `README.txt` are `concat!`, one literal to a line of the C, and not byte
/// strings with a `\` at the end of each line: there a `\` takes with it whatever spaces
/// begin the next line, and the first form of `README.txt` so lost the nine spaces that
/// begin five of its lines (519 bytes for 528; the review of #562). `main.py` is one line:
/// a byte string. The test holds the three against the source of the legacy where a
/// checkout of it is named ([`what_the_legacy_writes_of_the_factory`]). Byte for byte on
/// 2026-12-26 at `fa39eb7f`, the commit the spec names, with `f469-disco` at `6388913b`
/// and its `micropython` at `6bdf1b69`; and the same file in the oracle of the gate
/// (`ada1de27`, `728f6335`).
const LEGACY_BOOT_PY: &[u8] = concat!(
    "# boot.py -- run on boot-up\r\n",
    "# can run arbitrary Python, but best to keep it minimal\r\n",
    "\r\n",
    "import machine\r\n",
    "import pyb\r\n",
    "pyb.country('US') # ISO 3166-1 Alpha-2 code, eg US, GB, DE, AU\r\n",
    "#pyb.main('main.py') # main script to run after this one\r\n",
    "#pyb.usb_mode('VCP+MSC') # act as a serial and a storage device\r\n",
    "#pyb.usb_mode('VCP+HID') # act as a serial device and a mouse\r\n",
)
.as_bytes();
const LEGACY_MAIN_PY: &[u8] = b"# main.py -- put your code here!\r\n";
const LEGACY_README_TXT: &[u8] = concat!(
    "This is a MicroPython board\r\n",
    "\r\n",
    "You can get started right away by writing your Python code in 'main.py'.\r\n",
    "\r\n",
    "For a serial prompt:\r\n",
    " - Windows: you need to go to 'Device manager', right click on the unknown device,\r\n",
    "   then update the driver software, using the 'pybcdc.inf' file found on this drive.\r\n",
    "   Then use a terminal program like Hyperterminal or putty.\r\n",
    " - Mac OS X: use the command: screen /dev/tty.usbmodem*\r\n",
    " - Linux: use the command: screen /dev/ttyACM0\r\n",
    "\r\n",
    "Please visit http://micropython.org/help/ for further help.\r\n",
)
.as_bytes();

/// The bytes an array of strings of C holds, `static const char NAME[] = "…" "…";`: its
/// literals as the compiler reads them, the lines of the preprocessor among them passed
/// over. `\r`, `\n`, `\t`, `\\`, `\"` and `\'` are the escapes it reads; the test stops on
/// any other.
fn c_strings(source: &str, array: &str) -> Vec<u8> {
    let head = format!("static const char {array}[] =");
    let mut rest = source
        .split_once(&head)
        .unwrap_or_else(|| panic!("the legacy declares no array {array}"))
        .1;
    let mut bytes = Vec::new();
    loop {
        rest = rest.trim_start_matches([' ', '\t', '\r', '\n']);
        let mut chars = rest.chars();
        match chars.next() {
            Some(';') => return bytes,
            Some('"') => {
                rest = chars.as_str();
                loop {
                    let mut chars = rest.chars();
                    match chars.next() {
                        Some('"') => {
                            rest = chars.as_str();
                            break;
                        }
                        Some('\\') => {
                            let escaped = chars
                                .next()
                                .unwrap_or_else(|| panic!("{array} ends in an escape"));
                            rest = chars.as_str();
                            bytes.push(match escaped {
                                'n' => b'\n',
                                'r' => b'\r',
                                't' => b'\t',
                                '\\' => b'\\',
                                '"' => b'"',
                                '\'' => b'\'',
                                other => panic!("{array}: an escape not read here, \\{other}"),
                            });
                        }
                        Some(character) => {
                            rest = chars.as_str();
                            let mut buffer = [0u8; 4];
                            bytes.extend_from_slice(character.encode_utf8(&mut buffer).as_bytes());
                        }
                        None => panic!("{array} is not closed"),
                    }
                }
            }
            // a line of the preprocessor, or the include of the file of the driver
            Some(_) => rest = rest.split_once('\n').map_or("", |(_, after)| after),
            None => panic!("{array} is not ended"),
        }
    }
}

/// What the legacy writes in the files of the factory, read from its source when
/// `SPECTER_LEGACY_ROOT` names a checkout of it (its
/// `f469-disco/micropython/ports/stm32/factoryreset.c`): each under the name it is written
/// to, with its bytes ([`c_strings`]). No path of this host is written in the test; `None`
/// where no checkout is named, or the file is not there.
fn what_the_legacy_writes_of_the_factory() -> Option<Vec<(&'static str, Vec<u8>)>> {
    let root = std::env::var_os("SPECTER_LEGACY_ROOT")?;
    let source = fs::read_to_string(
        Path::new(&root).join("f469-disco/micropython/ports/stm32/factoryreset.c"),
    )
    .ok()?;
    Some(
        [
            ("boot.py", "fresh_boot_py"),
            ("main.py", "fresh_main_py"),
            ("README.txt", "fresh_readme_txt"),
        ]
        .into_iter()
        .map(|(file, array)| (file, c_strings(&source, array)))
        .collect(),
    )
}

const LEGACY_SECRET: &[u8] =
    include_bytes!("../../../model/tests/keystore-of-the-legacy/keystore/secret");
const LEGACY_PIN_FILE: &[u8] =
    include_bytes!("../../../model/tests/keystore-of-the-legacy/keystore/pin");
const LEGACY_ENC_SECRET: &[u8] =
    include_bytes!("../../../model/tests/keystore-of-the-legacy/keystore/enc_secret");
const LEGACY_KEY_FILE: &[u8] =
    include_bytes!("../../../model/tests/keystore-of-the-legacy/keystore/reckless.abandon");

/// The volume `f_mkfs` of the legacy makes on sectors 2 to 4 of a chip never written, at
/// the first start of a device (`factory_reset_create_filesystem`,
/// `ports/stm32/factoryreset.c:104-122`). The board has `MICROPY_HW_BDEV2_IOCTL`
/// (`boards/STM32F469DISC/mpconfigboard.h:47`), so the start goes through
/// `init_flash_fs_part` (`ports/stm32/main.c:253-287`), which reformats what does not mount
/// (`:270-278`). Byte for byte as `lib/oofatfs/ff.c` writes it: one FAT and 512 root
/// entries (`:5391-5392`), sectors of 512 bytes (`ffconf.h:248-252`: `FF_MAX_SS` is 512
/// where `MICROPY_FATFS_MAX_SS` is not given), a sector to a cluster (`:5654-5655`, for the
/// volume is 192 sectors), one reserved sector and one for the table (`:5664-5667`), 32 for
/// the root directory, and so 34 before the first cluster and 158 clusters (`:5681`); no
/// alignment of the data area, the erase block being one sector
/// (`extmod/vfs_fat_diskio.c:149-151`). The partition is the one the legacy pretends on its
/// flash: 256 blocks in, of 192 (`ports/stm32/storage.c:140-165`). The boot sector is
/// `:5714-5748`, the table's first entries `F8 FF FF 00` (`:5763-5772`), the root directory
/// zeros (`:5783-5785`), with the name of the volume in its first entry, which `f_setlabel`
/// adds (`:5186-5201`) with the label the board keeps, `pybflash`
/// (`ports/stm32/mpconfigboard_common.h:126-127`). The 158 clusters after them are as the
/// chip was, erased: `f_mkfs` writes nothing there.
///
/// A stand-in made of the code of the legacy, not a dump of a device: the dump of the three
/// sectors is for the bench (slice S6-c).
fn the_volume_the_legacy_makes() -> Vec<u8> {
    fn word(raw: &mut [u8], at: usize, of: u16) {
        raw[at..at + 2].copy_from_slice(&of.to_le_bytes());
    }
    fn dword(raw: &mut [u8], at: usize, of: u32) {
        raw[at..at + 4].copy_from_slice(&of.to_le_bytes());
    }
    // a chip never written
    let mut raw = vec![0xFFu8; FLASH_FS_SIZE];
    // the boot sector, the table and the root directory: written over
    raw[..34 * BLOCK].fill(0);
    raw[..11].copy_from_slice(b"\xEB\xFE\x90MSDOS5.0");
    word(&mut raw, 11, 512); // BPB_BytsPerSec
    raw[13] = 1; // BPB_SecPerClus
    word(&mut raw, 14, 1); // BPB_RsvdSecCnt
    raw[16] = 1; // BPB_NumFATs
    word(&mut raw, 17, 512); // BPB_RootEntCnt
    word(&mut raw, 19, 192); // BPB_TotSec16
    raw[21] = 0xF8; // BPB_Media
    word(&mut raw, 22, 1); // BPB_FATSz16
    word(&mut raw, 24, 63); // BPB_SecPerTrk
    word(&mut raw, 26, 255); // BPB_NumHeads
    dword(&mut raw, 28, 256); // BPB_HiddSec
    raw[36] = 0x80; // BS_DrvNum
    raw[38] = 0x29; // BS_BootSig
    dword(&mut raw, 39, 0x5D9A_6000); // BS_VolID: the clock of the board, 2026-12-26 12:00:00
    raw[43..54].copy_from_slice(b"NO NAME    "); // BS_VolLab
    raw[54..62].copy_from_slice(b"FAT     "); // BS_FilSysType
    raw[510..512].copy_from_slice(&[0x55, 0xAA]); // BS_55AA
    raw[512..516].copy_from_slice(&[0xF8, 0xFF, 0xFF, 0x00]); // the table: entries 0 and 1
    raw[1024..1035].copy_from_slice(b"PYBFLASH   "); // the entry of the name of the volume
    raw[1035] = 0x08; // DIR_Attr: AM_VOL
    raw
}

/// A word of two bytes of an image, little as the volumes hold them.
fn word(raw: &[u8], at: usize) -> usize {
    u16::from_le_bytes([raw[at], raw[at + 1]]) as usize
}

/// What the DOS tools list on the root of an image, in the order of the names: the name,
/// whether it is a folder, and the size of a file.
fn listed_by_the_tools(image: &Path) -> Vec<(String, bool, u32)> {
    let read = dos(&["list", image.to_str().unwrap()]);
    assert!(read.status.success(), "{}", said(&read));
    let mut listed: Vec<(String, bool, u32)> = String::from_utf8_lossy(&read.stdout)
        .lines()
        .map(|line| {
            let entry: serde_json::Value = serde_json::from_str(line).expect("one entry per line");
            (
                entry["name"].as_str().expect("a name").to_string(),
                entry["directory"].as_bool().expect("file or directory"),
                u32::try_from(entry["size"].as_u64().expect("a size of a file"))
                    .expect("a size of a file"),
            )
        })
        .collect();
    listed.sort_by(|a, b| a.0.cmp(&b.0));
    listed
}

/// S6-a2 of #338 (the review of #560, N4): the volume the port makes on the three sectors
/// is not laid out as the one the legacy makes there (one FAT and 512 root entries against
/// two and 128), and no test read the legacy's. Here it is, as `f_mkfs` writes it
/// (`the_volume_the_legacy_makes`), with the files of the factory and the keystore of the
/// legacy on it: the DOS tools read it, the port mounts it, the keystore opens by the PIN
/// of the fixture, and nothing of it is erased. For the port's `Corrupt` is what a keystore
/// on this medium wipes (`FlashKeyStore::open`), and it must not be said of the volume of
/// the legacy.
///
/// The files of the factory are held against what the legacy writes before anything is put
/// on the volume: against its source where `SPECTER_LEGACY_ROOT` names a checkout of it
/// ([`what_the_legacy_writes_of_the_factory`]; the test says in its output where none is),
/// and always against the sizes the C gives them.
#[test]
fn the_volume_the_legacy_makes_mounts_and_opens_the_keystore_of_the_legacy() {
    let dir = scratch("legacy_volume");
    let img = dir.join("legacy.bin");
    let made = the_volume_the_legacy_makes();
    fs::write(&img, &made).expect("the image");

    // the files of the factory are the bytes of the legacy: `sizeof(fresh_…) - 1` each
    assert_eq!(
        [
            ("boot.py", LEGACY_BOOT_PY.len()),
            ("main.py", LEGACY_MAIN_PY.len()),
            ("README.txt", LEGACY_README_TXT.len()),
        ],
        [("boot.py", 366), ("main.py", 34), ("README.txt", 528)],
        "the sizes the arrays of ports/stm32/factoryreset.c have"
    );
    match what_the_legacy_writes_of_the_factory() {
        Some(written) => assert_eq!(
            written,
            [
                ("boot.py", LEGACY_BOOT_PY.to_vec()),
                ("main.py", LEGACY_MAIN_PY.to_vec()),
                ("README.txt", LEGACY_README_TXT.to_vec()),
            ],
            "the files of the factory are not the bytes the legacy writes"
        ),
        None => eprintln!(
            "the files of the factory were held against nothing: SPECTER_LEGACY_ROOT names no checkout with factoryreset.c"
        ),
    }

    // what it says of itself, and what the DOS tools make of it. `fsck.fat` has one thing to
    // say of the volume the legacy makes, and it is the legacy's own: `f_setlabel` keeps the
    // name of the volume in the root directory alone, where `f_mkfs` leaves `NO NAME` in the
    // boot sector (`lib/oofatfs/ff.c:5745`, `:5191-5200`), and the tool offers to copy it
    // there. Nothing else, here or after the port has written on it
    assert_eq!(
        files_begin_at(&made),
        34 * BLOCK,
        "34 sectors before the first cluster"
    );
    let fsck_first = what_fsck_says(&img);
    assert!(
        fsck_first.iter().any(|line| {
            line.contains(
            "no label in boot sector, but there is volume label 'PYBFLASH' stored in root directory"
        )
        }),
        "{fsck_first:?}"
    );
    let mounted = FileSystem::new(
        Stream::new(NorCache::new(ImageSectors::open(&img).expect("open"))),
        FsOptions::new(),
    )
    .expect("fatfs mounts the volume of the legacy");
    assert_eq!(mounted.fat_type(), FatType::Fat12);
    // the name of the volume is in the root directory, where `f_setlabel` puts it: the boot
    // sector keeps what `f_mkfs` wrote there
    assert_eq!(mounted.volume_label(), "NO NAME");
    assert_eq!(
        mounted
            .read_volume_label_from_root_dir()
            .expect("the root directory"),
        Some(String::from("PYBFLASH"))
    );
    let stats = mounted.stats().expect("the stats of the volume");
    assert_eq!(stats.cluster_size(), 512);
    assert_eq!(stats.total_clusters(), 158);

    // the files of the factory reset, then the folder of the keystore and the four files of
    // the fixture, written through the card: where they lie on a device, the factory files
    // first
    let mut card = Fat::new(NorCache::new(ImageSectors::open(&img).expect("open")));
    card.write("boot.py", LEGACY_BOOT_PY).expect("written");
    card.write("main.py", LEGACY_MAIN_PY).expect("written");
    card.write("README.txt", LEGACY_README_TXT)
        .expect("written");
    for (name, bytes) in [
        ("keystore/secret", LEGACY_SECRET),
        ("keystore/pin", LEGACY_PIN_FILE),
        ("keystore/enc_secret", LEGACY_ENC_SECRET),
        ("keystore/reckless.abandon", LEGACY_KEY_FILE),
    ] {
        card.write(name, bytes).expect("written");
    }
    drop(card);

    // the DOS tools read it all: a file of two clusters (the table has one copy), the root,
    // and the keystore
    let read = dos(&["cat", img.to_str().unwrap(), "README.txt"]);
    assert!(read.status.success(), "{}", said(&read));
    assert_eq!(read.stdout, LEGACY_README_TXT);
    assert_eq!(
        listed_by_the_tools(&img)
            .into_iter()
            .map(|(name, _, _)| name)
            .collect::<Vec<_>>(),
        ["README.txt", "boot.py", "keystore", "main.py"]
    );
    for (name, bytes) in [
        ("keystore/secret", LEGACY_SECRET),
        ("keystore/pin", LEGACY_PIN_FILE),
        ("keystore/enc_secret", LEGACY_ENC_SECRET),
        ("keystore/reckless.abandon", LEGACY_KEY_FILE),
    ] {
        let read = dos(&["cat", img.to_str().unwrap(), name]);
        assert!(read.status.success(), "{}", said(&read));
        assert_eq!(read.stdout, bytes, "{name}");
    }
    assert_eq!(
        what_fsck_says(&img),
        fsck_first,
        "after the files were written through the card"
    );

    // the keystore of the legacy opens on it, by the PIN of the fixture, and the key loads
    let mut keystore = FlashKeyStore::new(
        Fat::new(NorCache::new(ImageSectors::open(&img).expect("open"))),
        FixedSeq(0x50),
    );
    assert_eq!(
        keystore.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: vec![String::from("abandon")],
        })
    );
    assert_eq!(keystore.verify("1234"), Ok(Attempt::Verified));
    assert_eq!(
        keystore.load_words("abandon").expect("the key").as_str(),
        TEST_MNEMONIC
    );
    assert_eq!(keystore.save_words("second", TEST_MNEMONIC), Ok(()));
    let ops = keystore.into_storage().into_device().into_inner().ops();
    assert!(
        ops > 0,
        "the PIN and the second key were written: {ops} erases and programs"
    );

    // and the volume is still the legacy's: nothing of it was erased and made anew. The
    // boot sector as it was written, one FAT and 512 root entries; the name of the volume
    // in the first entry of the root; the file of the factory where the card put it
    let after = fs::read(&img).expect("the image after");
    assert_eq!(
        &after[..BLOCK],
        &made[..BLOCK],
        "the boot sector of the legacy"
    );
    assert_eq!(after[16], 1, "one FAT");
    assert_eq!(word(&after, 17), 512, "512 root entries");
    assert_eq!(files_begin_at(&after), 34 * BLOCK);
    assert_eq!(
        &after[2 * BLOCK..2 * BLOCK + 32],
        &made[2 * BLOCK..2 * BLOCK + 32],
        "the entry of the name of the volume"
    );
    assert!(
        after.windows(16).any(|at| at == &LEGACY_BOOT_PY[..16]),
        "the file of the factory is still on the image"
    );
    assert_eq!(
        what_fsck_says(&img),
        fsck_first,
        "after the keystore wrote on it"
    );

    // the volume the port makes on the same sectors, for the difference: 11 sectors before
    // the first cluster, and 181 clusters
    let ours = dir.join("ours.bin");
    drop(open_flash(ImageSectors::create_erased(&ours).expect("create erased")).expect("format"));
    let ours_raw = fs::read(&ours).expect("the image");
    assert_eq!(files_begin_at(&ours_raw), 11 * BLOCK);
    assert_eq!(ours_raw[16], 2, "two FATs");
    assert_eq!(word(&ours_raw, 17), 128, "128 root entries");
    let ours_mounted = FileSystem::new(
        Stream::new(NorCache::new(ImageSectors::open(&ours).expect("open"))),
        FsOptions::new(),
    )
    .expect("fatfs mounts the volume of the port");
    assert_eq!(
        ours_mounted.stats().expect("the stats").total_clusters(),
        181
    );

    let _ = fs::remove_dir_all(&dir);
}

// ------------------------------------------------------------------------------------------------
// S6-b of #338, the first of its two prerequisites on the host seams: `Sectors::read`
// answers a `Result`.
// ------------------------------------------------------------------------------------------------

/// The flash of a device that runs the legacy: the volume its first start makes
/// ([`the_volume_the_legacy_makes`]), the files of the factory on it, and the folder of the
/// keystore with the four files of the fixture.
fn the_flash_of_a_device_that_runs_the_legacy(image: &Path) {
    fs::write(image, the_volume_the_legacy_makes()).expect("the image");
    let mut card = Fat::new(NorCache::new(ImageSectors::open(image).expect("open")));
    for (name, bytes) in [
        ("boot.py", LEGACY_BOOT_PY),
        ("main.py", LEGACY_MAIN_PY),
        ("README.txt", LEGACY_README_TXT),
        ("keystore/secret", LEGACY_SECRET),
        ("keystore/pin", LEGACY_PIN_FILE),
        ("keystore/enc_secret", LEGACY_ENC_SECRET),
        ("keystore/reckless.abandon", LEGACY_KEY_FILE),
    ] {
        card.write(name, bytes).expect("written");
    }
}

/// A NOR flash that does not answer from its `from`-th read, as the flash of the board says
/// it through its driver (`EmbassySectors`, slice S6-b): every read before it answers, and
/// every read from it is an error that writes nothing into the buffer. Its erases and
/// programs answer, and it counts what it was asked.
struct Deaf<E> {
    inner: E,
    from: u64,
    reads: u64,
    erases: u64,
    programs: u64,
}

impl<E> Deaf<E> {
    fn new(inner: E, from: u64) -> Self {
        Self {
            inner,
            from,
            reads: 0,
            erases: 0,
            programs: 0,
        }
    }
}

impl<E: Sectors> Sectors for Deaf<E> {
    fn erase(&mut self, sector: u8) -> Result<(), NorError> {
        self.erases += 1;
        self.inner.erase(sector)
    }

    fn program(&mut self, address: u32, bytes: &[u8]) -> Result<(), NorError> {
        self.programs += 1;
        self.inner.program(address, bytes)
    }

    fn read(&mut self, address: u32, into: &mut [u8]) -> Result<(), NorError> {
        self.reads += 1;
        if self.reads >= self.from {
            return Err(NorError::Io(String::from("the flash did not answer")));
        }
        self.inner.read(address, into)
    }
}

/// A read of the image of the host answers too (S6-b of #338): an address outside the three
/// sectors is `OutOfRange`, as a program there is; a file that cannot be read is `Io`, and
/// says the address and what the file said. Before, each stopped the program.
#[test]
fn a_read_of_the_image_that_cannot_be_answered_is_an_error() {
    let dir = scratch("image_read");
    let img = dir.join("flash.bin");
    let mut sectors = ImageSectors::create_erased(&img).expect("create erased");
    let mut buf = [0xA5u8; BLOCK];
    assert_eq!(sectors.read(0x0800_8000, &mut buf), Ok(()));
    assert_eq!(buf, [0xFF; BLOCK], "the chip as it was written: never");
    for (address, len) in [
        (0x0800_7FFFu32, 1usize),
        (0x0802_0000, 512),
        (0x0801_FFFE, 4),
    ] {
        let mut into = [0u8; 512];
        assert_eq!(
            sectors.read(address, &mut into[..len]),
            Err(NorError::OutOfRange { address, len }),
            "0x{address:08X}+{len} is outside the sectors"
        );
        assert_eq!(into, [0u8; 512], "nothing was read");
    }

    // the file emptied under the image: nothing there to read
    fs::write(&img, []).expect("the image emptied");
    let shown = sectors.read(0x0800_8000, &mut buf);
    assert!(
        matches!(&shown, Err(NorError::Io(text)) if text.starts_with("flash read 0x08008000: ")),
        "{shown:?}"
    );

    let _ = fs::remove_dir_all(&dir);
}

/// S6-b of #338, the first of its two prerequisites on the host seams. On the tree before
/// `Sectors::read` answered nothing, so a flash that did not answer could only leave the
/// buffer as it was. Read on that tree, over the image this test builds, with a stand-in
/// that left its buffer alone: the start answered `Ok(Corrupt)`, with four erases and one
/// program, and the secret and the file of the PIN of the legacy were no longer on the
/// flash; and one block written through the cache answered `Ok`, erased sector 4 and
/// programmed it, with the files of the keystore that lay there.
///
/// Here the flash answers `Err` from its `from`-th read, at each read of the start: the
/// start is an error of the storage, or, where every read it needed answered, opens the
/// keystore of the legacy by its PIN. Never `Corrupt`, never a keystore made anew, and not
/// a byte of the flash is changed. [`open_flash`] on a chip never written asks the flash for
/// all 192 blocks before it makes a volume, and reads twice more while making it: a flash
/// that does not answer at any of them is an error, and nothing is made. And a write into a
/// sector the cache does not hold yet asks the flash for the sector first: not answered, the
/// write is an error, and nothing is erased or programmed.
#[test]
fn a_flash_that_does_not_answer_at_the_start_is_an_error_and_erases_no_keystore() {
    const PIN: &str = "1234";
    let dir = scratch("deaf");
    let base = dir.join("legacy.bin");
    the_flash_of_a_device_that_runs_the_legacy(&base);
    let before = fs::read(&base).expect("the image");
    let runs = runs_of(&[
        LEGACY_SECRET.to_vec(),
        LEGACY_PIN_FILE.to_vec(),
        LEGACY_ENC_SECRET.to_vec(),
        LEGACY_KEY_FILE.to_vec(),
    ]);
    assert!(
        holds(&before, &runs),
        "the keystore of the legacy is on the flash"
    );

    // 1. The card behind a flash that does not answer its first read: every call says the
    //    device failed, and none says the card is corrupt; nothing is erased or programmed
    let img = dir.join("card.bin");
    fs::copy(&base, &img).expect("copy");
    let mut deaf = Deaf::new(ImageSectors::open(&img).expect("open"), 1);
    let mut card = Fat::new(NorCache::new(&mut deaf));
    for shown in [
        card.list().map(|_| ()),
        card.list_dir("keystore").map(|_| ()),
        card.read("keystore/secret").map(|_| ()),
        card.exists("keystore/pin").map(|_| ()),
        card.write("keystore/pin", b"x"),
        card.remove("boot.py"),
    ] {
        assert!(
            matches!(shown, Err(StorageError::Failed(_))),
            "{shown:?}: the device failed, and is not said to be corrupt"
        );
    }
    drop(card);
    assert_eq!(
        (deaf.reads, deaf.erases, deaf.programs),
        (6, 0, 0),
        "one read asked per call, and nothing written"
    );
    assert_eq!(fs::read(&img).expect("the image after"), before);

    // 2. The start on a flash that answers: the keystore of the legacy opens by its PIN, and
    //    the reads it asked for say how many a start is
    let img = dir.join("whole.bin");
    fs::copy(&base, &img).expect("copy");
    let mut deaf = Deaf::new(ImageSectors::open(&img).expect("open"), u64::MAX);
    let mut ks = FlashKeyStore::new(Fat::new(NorCache::new(&mut deaf)), FixedSeq(0x50));
    assert_eq!(
        ks.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: vec![String::from("abandon")],
        }),
        "the keystore of the legacy opens where the flash answers"
    );
    drop(ks);
    let reads = deaf.reads;
    assert!(
        reads >= 4,
        "{reads}: a start reads more than the boot sector"
    );
    assert_eq!(
        (deaf.erases, deaf.programs),
        (0, 0),
        "a start writes nothing"
    );

    // 3. The start with the flash answering one read fewer each time: an error at each
    for from in 1..=reads {
        let img = dir.join(format!("deaf-{from}.bin"));
        fs::copy(&base, &img).expect("copy");
        let mut deaf = Deaf::new(ImageSectors::open(&img).expect("open"), from);
        let mut ks = FlashKeyStore::new(Fat::new(NorCache::new(&mut deaf)), FixedSeq(0x50));
        let opened = ks.open();
        drop(ks);
        assert!(
            matches!(
                opened,
                Err(KeystoreError::Storage(StorageError::Failed(_)))
            ),
            "from read {from}: {opened:?}: an error of the storage, nothing wiped, nothing made anew"
        );
        assert_eq!((deaf.erases, deaf.programs), (0, 0), "from read {from}");
        assert_eq!(
            fs::read(&img).expect("the image after the start"),
            before,
            "from read {from}: the flash is as it was"
        );
    }

    // 4. The flash answers again, on the image it did not answer at the last read of the
    //    start: the keystore of the legacy is whole on it, and opens by its PIN
    let img = dir.join(format!("deaf-{reads}.bin"));
    let mut ks = FlashKeyStore::new(
        Fat::new(NorCache::new(ImageSectors::open(&img).expect("open"))),
        FixedSeq(0x50),
    );
    assert_eq!(
        ks.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: vec![String::from("abandon")],
        })
    );
    assert_eq!(ks.verify(PIN), Ok(Attempt::Verified));
    assert_eq!(
        ks.load_words("abandon").expect("the key").as_str(),
        TEST_MNEMONIC
    );

    // 5. `open_flash` on a chip never written: 192 blocks are read before a volume is made,
    //    and the first write into the cache reads the sector it loads. A flash that does not
    //    answer at any of them is an error: nothing is erased, programmed or made
    let img = dir.join("blank-whole.bin");
    let mut deaf = Deaf::new(
        ImageSectors::create_erased(&img).expect("create erased"),
        u64::MAX,
    );
    let reads = {
        let storage = open_flash(&mut deaf).expect("the volume is made where the flash answers");
        drop(storage);
        deaf.reads
    };
    assert_eq!(
        reads,
        FLASH_FS_BLOCKS + 2,
        "the 192 blocks, then what making the volume reads: a block, and the sector the first write loads"
    );
    assert_eq!(
        (deaf.erases, deaf.programs),
        (1, 1),
        "the volume made in the first sector"
    );
    for from in 1..=reads {
        let img = dir.join(format!("blank-{from}.bin"));
        let mut deaf = Deaf::new(
            ImageSectors::create_erased(&img).expect("create erased"),
            from,
        );
        let shown = open_flash(&mut deaf).map(|_| ());
        assert!(
            matches!(shown, Err(NorError::Io(_))),
            "from read {from}: {shown:?}"
        );
        assert_eq!(
            (deaf.erases, deaf.programs),
            (0, 0),
            "from read {from}: nothing was made on the flash"
        );
        assert!(
            fs::read(&img)
                .expect("the image after")
                .iter()
                .all(|&byte| byte == 0xFF),
            "from read {from}: the chip as it was, never written"
        );
    }

    // 6. A write into a sector the cache does not hold yet, the flash not answering the read
    //    that loads it: an error, no cache, and nothing erased or programmed
    let img = dir.join("write.bin");
    fs::copy(&base, &img).expect("copy");
    let mut deaf = Deaf::new(ImageSectors::open(&img).expect("open"), 1);
    let mut cache = NorCache::new(&mut deaf);
    assert_eq!(
        cache.write(100, &[0x11u8; BLOCK]),
        Err(NorError::Io(String::from("the flash did not answer")))
    );
    // the cache holds nothing, clean or dirty: a read of the block asks the flash again
    let mut block = [0xA5u8; BLOCK];
    assert_eq!(
        cache.read(100, &mut block),
        Err(NorError::Io(String::from("the flash did not answer"))),
        "nothing is held in the cache: the flash is asked again"
    );
    cache.release();
    drop(cache);
    assert_eq!(
        (deaf.reads, deaf.erases, deaf.programs),
        (2, 0, 0),
        "two reads asked, and nothing written"
    );
    assert_eq!(
        fs::read(&img).expect("the image after"),
        before,
        "the flash is as it was"
    );

    let _ = fs::remove_dir_all(&dir);
}
