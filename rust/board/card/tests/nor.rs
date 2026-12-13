//! Slice S2 tests for the virtual NOR flash peripheral (`specte_card::nor`):
//! `Sectors`, `ImageSectors`, `NorCache<E>`, `format_fat12`, and `open_flash`.
//!
//! Each test names the legacy line(s) it holds to (`fa39eb7`, read-only oracle).

use std::fs;
use std::path::{Path, PathBuf};

use specte_card::nor::{block_address, offset_for_range, sector_by_number, sector_for_block};
use specte_card::{
    open_flash, BlockDevice, Fat, ImageSectors, NorCache, NorError, Sectors, FLASH_FS_BASE,
    FLASH_FS_BLOCKS, FLASH_FS_END, FLASH_FS_SIZE, SECTORS,
};
use specte_model::{Storage, StorageError};

const BLOCK: usize = 512;

fn scratch(name: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("specte-nor-{}-{name}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).expect("scratch dir");
    dir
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

    fn read(&mut self, address: u32, into: &mut [u8]) {
        self.log.push(Op::Read(address, into.len()));
        self.inner.read(address, into);
    }
}

/// Holds to `f469-disco/micropython/ports/stm32/flashbdev.c:80-85` and
/// `boards/stm32f469xi_dboot.ld`: sectors 2 (16K @ 0x08008000), 3 (16K @ 0x0800C000),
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
    sectors.read(0x0800_8000, &mut readback);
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
    sectors.read(0x0800_C000, &mut readback);
    assert_eq!(
        readback,
        [0x55, 0x66],
        "failed program must not partially write"
    );

    // Erase sector 2: sector 2 returns to all 0xFF, sectors 3 and 4 are untouched.
    sectors.erase(2).expect("erase sector 2");
    let mut s2 = vec![0u8; 16 * 1024];
    sectors.read(0x0800_8000, &mut s2);
    assert!(s2.iter().all(|&b| b == 0xFF));
    sectors.read(0x0800_C000, &mut readback);
    assert_eq!(readback, [0x55, 0x66]);
    sectors.read(0x0801_0000, &mut readback);
    assert_eq!(readback, [0x11, 0x22]);

    // After erase, sector 2 can be programmed with any bytes again.
    sectors
        .program(0x0800_8000, &[0xDE, 0xAD])
        .expect("reprogram after erase");
    sectors.read(0x0800_8000, &mut readback);
    assert_eq!(readback, [0xDE, 0xAD]);

    // Erase sectors 3 and 4 independently.
    sectors.erase(3).expect("erase sector 3");
    let mut s3 = vec![0u8; 16 * 1024];
    sectors.read(0x0800_C000, &mut s3);
    assert!(s3.iter().all(|&b| b == 0xFF));
    sectors.read(0x0800_8000, &mut readback);
    assert_eq!(readback, [0xDE, 0xAD]);
    sectors.read(0x0801_0000, &mut readback);
    assert_eq!(readback, [0x11, 0x22]);

    sectors.erase(4).expect("erase sector 4");
    let mut s4 = vec![0u8; 64 * 1024];
    sectors.read(0x0801_0000, &mut s4);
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
    disk.read(0x0800_8000, &mut buf);
    assert_eq!(buf, [0x11; BLOCK]);
    disk.read(0x0800_8200, &mut buf);
    assert_eq!(buf, [0x22; BLOCK]);
    disk.read(0x0800_BE00, &mut buf);
    assert_eq!(buf, [0x33; BLOCK]);
    disk.read(0x0800_C000, &mut buf);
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
/// `ports/stm32/main.c:235-242`, and Test R / T3:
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
