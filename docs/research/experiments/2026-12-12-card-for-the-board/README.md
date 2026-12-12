# The card of the board in `specte-card`, for `target_os = "none"` (2026-12-12)

Lane `card-board`: issue #136 (what remains in it: `specte-card` for `target_os = "none"`),
pull request #255. The story suites and the mutants ran at `ff6bc1d` (the code of the lane on
`origin/main` `b0b2348`). `origin/main` then moved to `f4fbea2` (#251, #252, #253, #254) and
was merged into the lane without a conflict: at `fe03f68` everything else was run again, and
so were the suites (the section "On the merged head"); this note and its files were committed
after that. Host: ai-legion; toolchain 1.100.1
(`rust/board/rust-toolchain.toml`); `arm-none-eabi-size`; the DOS tools (`mkfs.vfat`,
`mtools`, `fsck.fat`); the tree of the legacy at `fa39eb7` (`SPECTER_LEGACY_ROOT=/root/src/specter-diy`).
Nothing ran on a board: that is the owner's word alone.

## What was asked

1. `specte-card` builds for `target_os = "none"`: `BlockDevice`, `Stream` and `Fat` on the
   stable toolchain; `FileBlocks` stays for the host alone; the API of the host is unchanged.
2. The filesystem is a library of the ecosystem, pinned by an exact version or commit, and
   recorded as the rules of the repository ask.
3. The regression of the host: the tests of the crate, the tests of the model, the story
   suites, the mutants of the card.
4. New tests of the crate over a block device in memory: write, list, read back, remove, a
   second mount; the image read back by the DOS tools, byte for byte; a device that fails
   while a save is under way; a slot without a card.
5. The proof for the target: an ELF for `thumbv7em-none-eabihf` that links `Fat` over a
   block device in memory, in the layout of the firmware; its size; a firmware that does not
   grow.
6. A note for the second pull request: the slot of the board behind `embassy-stm32` 0.6.0.

## What was done

- `rust/board/card` is `#![no_std]` with `extern crate alloc` on every target. What the host
  alone keeps is behind `cfg(not(target_os = "none"))`: `FileBlocks` and the impls of
  `std::io` on `Stream`. `rust/board/device/examples/loopback.rs:61` is unchanged and builds.
- `fatfs` is one version on both targets: `rafalh/rust-fatfs` 0.4.0 at commit
  `38b3a7950bf0e765e34286d1dfe76c519ee347e2`, named once, in the workspace
  (`rust/board/Cargo.toml`). The release on crates.io (0.3.6) reads and writes through
  `core_io` without `std`, which builds on a nightly toolchain alone; 0.4.0 has its own
  `no_std` traits ("Remove core_io dependency", its `CHANGELOG.md`).
- The filesystem is mounted for a call and unmounted after it, as before. What changed under
  that, because 0.4.0 differs from 0.3.6:
  - `Slot`, an `Arc<Mutex<Option<B>>>` that existed because a filesystem of 0.3.6 was not
    `Send`, is gone: `Fat<B>` holds its device and lends it to the mount (`Tracked`), and is
    `Send` whenever `B` is (`the_card_is_send`).
  - `BlockDevice` has three hooks with defaults: `present` (is a card in the slot),
    `acquire` and `release`. A device that says no card is there answers `Absent` to
    everything, and nothing is read or written (`a_slot_without_a_card_is_absent`).
  - A device error is not `std::io`'s on the board: `StreamError` is ours and becomes
    `std::io::Error` on the host. A root directory without a free entry is still a card
    without room: the error of 0.4.0 (`WriteZero`) is recognised where it is caught, not
    through the kind of an error of `std::io`. And a directory, which 0.4.0 refuses to
    `open_file` with the same error as a bad name, is told apart by asking for it as a
    directory (`open_dir`), where `b0b2348` read the text of a message ("Is a directory").
  - A write of the device that fails where the filesystem does not see it (the last block
    goes to the device as the stream is dropped) is kept and said (`Tracked`): the code of
    `b0b2348` did not look there.
- `rust/board/firmware/examples/card.rs`: the proof for the board, behind the feature
  `card-proof` of the firmware. The firmware does not depend on `specte-card`
  (`cargo tree -p specte-board -e normal` has neither it nor `fatfs`).

## The dependency, as the rules ask it to be recorded

| | |
|---|---|
| Purpose | the FAT filesystem of the card, behind `Storage` |
| Source | `https://github.com/rafalh/rust-fatfs`, `master`, rev `38b3a7950bf0e765e34286d1dfe76c519ee347e2` (2026-10-16, "In `FileSystem::new` seek to position 0"), package 0.4.0 |
| License | MIT (`LICENSE.txt`, "Copyright 2017 Rafał Harabień"; the API of GitHub says `MIT`): that of this repository |
| Features | `alloc`, `lfn`, `unicode`; no `std`, no `chrono`, no log level |
| Transitive | `bitflags 2.x` and `log 0.4`, both without their default features; both were already in `rust/board/Cargo.lock`. The lock loses `bitflags 1.3.2`, which only `fatfs 0.3.6` took |
| In use upstream | crates.io `fatfs`: 2,142,856 downloads, 641,847 in the last 90 days, all of 0.3.6 and earlier. Who depends on it by name was not found: crates.io does not give that list to what was asked of it. **Not verified.** |
| Maintenance | not archived; last push 2026-10-16; 27 issues open; 0.4.0 is not on crates.io two months after that commit |
| Embedded | `no_std` with `alloc`, `rust-version` 1.71; links for `thumbv7em-none-eabihf` on 1.100.1 (below) |
| Cost | flash 46,008 bytes at the most, in a binary that also holds the formatter of volumes; `unicode` is 2,644 of them; nothing static in RAM |
| Security | it parses what is on a card, in safe Rust; the crate maps its errors and panics on none of them (the `expect` of the crate are on states of its own, not on what a card says: `rust/board/card/src/blocks.rs:143-207`) |
| Verified by | the tests of the crate, the DOS tools reading what it wrote and writing what it read (`fsck.fat -n` clean), the story suites, the mutants |

`unicode` is kept, where a note of the lane first meant to leave it out: 0.3.6 matched the
names of files with the case rules of all of Unicode, always, and 2,644 bytes (0.13 % of the
flash) is not a reason to change what a name matches.

## What ran, and what came out

Every build and every test of the crate ran through `heavy`, in
`CARGO_TARGET_DIR=/root/.cargo-target-specte-card-board`; the scripts of the suites and of
the mutants ran each command under a ceiling of 6 GB (`ceiling.sh`), as they refuse to do
without one.

| What | Result | Where |
|---|---|---|
| `rust/board`: `cargo host-test -p specte-card` | **13 passed**, 0 failed: the 9 of `origin/main` (9 passed at `b0b2348`), and 4 new | `card-tests.txt` |
| `rust/board`: `cargo host-test` (the whole workspace of the board) | **203 passed** in 14 targets, 0 failed | `board-host-tests.txt` |
| `rust`: `cargo test -p specte-model --test storage` | **13 passed**, 0 failed | `storage-tests.txt` |
| `rust/board/tools/test_sdcard.py` on the loopback of the head | **11 tests, OK**, none skipped | `test-sdcard.txt` |
| The proof for the board, `--features card-proof --example card` | links; **46,732** bytes of text, 4 of data, 278,556 of `bss` | `size.txt` |
| The firmware, `cargo build --release -p specte-board`, and with `--features wallet` | **Not grown**: 485,392 / 80 / 7,760 (text / data / bss) without the wallet and 1,344,956 / 84 / 8,320 with it, on `b0b2348` and at `ff6bc1d` alike. On `origin/main` `f4fbea2` and at `fe03f68` (the lane with that merged): 485,392 / 80 / 7,760 and 1,326,028 / 84 / 8,320, alike too | `size.txt` |
| The story suites on the loopback, the real wallet and a card | **114 stories: 114 pass, 0 skipped, 0 fail** (recorded 38, edges 59, wallet_types 4, ways_back 13). The 10 stories that save left the file of the legacy on their card (`verify_run.py`: cards wrong 0). The note of 2026-12-10 had 110: `ways_back_v1.json` gained 4 stories on 2026-12-11 (`0ed9aed`) | `suites.txt` |
| `mutate_device.sh` (the copy of this directory) | **6 mutants of 6 killed**, by the tests of the crate and by `test_sdcard.py` alike (MD1, MD2, MD3 also by the journey of the card). The five stories pass under every mutant, as on 2026-12-10. The restored run: 13 passed, `test_sdcard` OK, 0 changes in `fat.rs` | `mutants.txt` |

### On the merged head (`fe03f68`: the lane and `origin/main` `f4fbea2`)

What #251, #252, #253 and #254 changed is the wallet, the crypto, `qr-encode` and the tools;
`rust/board/card` and `rust/board/Cargo.lock` they do not touch. Run again there, in the
files above (their titles say the commit): the tests of the crate (13 passed), of the whole
workspace of the board (203 passed in 14 targets, 0 failed), of the model (13 passed),
`test_sdcard.py` on the loopback built there (11, OK); the proof for the board (46,732 bytes,
as before); the firmware, against `origin/main` `f4fbea2` built in the same directory just
before: the same bytes counted (485,392 / 80 / 7,760; 1,326,028 / 84 / 8,320). The story suites ran again there: 114 stories, 114 pass, 0 skipped, 0 fail, the cards right (`suites.txt`, the end).

The mutants were not run again: they change `fat.rs` alone and are judged by the tests of the
crate (unchanged by the merge), `test_sdcard.py`, the journey of the card and five stories.

### The four tests that are new (`rust/board/card/tests/card.rs`)

The device is `Ram` and `Tray`, blocks in memory whose error is not one of `std::io`; the
crate they drive is the `no_std` crate of the ELF, on the host.

- `a_slot_without_a_card_is_absent`: `present` says false and the five other calls answer
  `Absent`, with 0 calls to read and 0 to write behind them; a slot that cannot take its
  card says `Failed` and its volume is not read; the card back in it, the same slot is a
  card again.
- `a_first_save_the_device_fails_leaves_no_file_of_the_name`: the device fails from each of
  the writes of a first save, one at a time (the writes of a save of 9,000 bytes, replayed
  from the card as it was before each): `Failed` each time, the name holds no part of the
  file, and the next save goes in whole.
- `the_dos_tools_and_the_card_read_each_other_s_files`: a volume made by `mkfs.vfat` (8 MiB,
  FAT16); five files written, of 1 byte, 20 bytes, 512, 513 and 9,000; a second mount
  finds them; the image of the device, read by `rust/board/tools/sdcard.py`: `mdir` lists
  the same names and sizes, `mtype` gives the same bytes, `fsck.fat -n` says 0; a file `mcopy`
  puts on it is read back whole; two removed are gone on a third mount and for the tools.
- `the_card_is_send`.

### What the proof for the board is, and is not

`firmware/examples/card.rs` is `no_std`, `no_main`, with the `memory.x` of the firmware
(`link.x` of `cortex-m-rt` 0.7, the profile of the board: `opt-level = "s"`, LTO): a card
of 256 KiB in memory, a heap of 16 KiB, the volume formatted by `fatfs`, and every call of
the seam through `&mut dyn Storage`, so that nothing is cut from the binary as unused.

| Binary | text | data | bss |
|---|---|---|---|
| The example | 46,732 | 4 | 278,556 |
| The same without `unicode` (measured by hand: the one feature off, restored after) | 44,088 | 4 | 278,556 |
| The skeleton: the same with the card left out (measured by hand: `let said = 0;` for `let said = prove();`, restored after) | 724 | 4 | 16,412 |

So the card costs 46,008 bytes of flash at the most (that includes the formatter of volumes,
which the firmware will not call), nothing in `data`, and nothing static in RAM: the
262,144 bytes of `bss` that the example adds are its card of 256 KiB. The binary was not
run: there is no emulator of this board here (`qemu-system-arm` has no machine with the
layout of its memory) and the board is the owner's. What ran is the same code on the host
(the tests above). On a board it leaves in `SAID` (a `u32` at a symbol of that name) 0 where
every call answered as it should, the number of the first step that did not, and
`u32::MAX` where it panicked.

## What did not run, and why

- **The board.** Flashing and every action on a device are the owner's word alone.
- **The example in an emulator.** None here has this layout (a card of 256 KiB and a heap in
  a RAM of 320 KiB): the ELF is a proof of link and of size, and says so.
- **`tools/gate.sh`.** A lane never runs it; it runs on the pull request.
- **`mutate_device.sh` as it is in `2026-12-10-storage/`.** Two of its lines no longer meet
  the tree, and it was not changed there (the evidence of another lane): its `SPEC` is
  `8eab8c3`, the spec of the legacy at the time of that note, and the loopback of today
  says `fa39eb7`, so with it nothing runs (`identity: the board does not run a port of this
  spec, nothing ran`: seen once, before the copies were made); and the anchor of MD6 is the
  text of an error of `std::io`, which `fat.rs` has not had since. This directory holds a
  copy with those two lines as the tree has them (`diff` says no more), and that is what
  ran. `run_suites.sh` is copied for the first of the two reasons alone.

## To reproduce

```sh
# in the checkout, at the commit of the pull request
cd rust/board
cargo host-test -p specte-card
cargo host-test
cargo build --release -p specte-board --features card-proof --example card
arm-none-eabi-size "$CARGO_TARGET_DIR/thumbv7em-none-eabihf/release/examples/card"
cargo build --release -p specte-board && arm-none-eabi-size "$CARGO_TARGET_DIR/thumbv7em-none-eabihf/release/specte-board"
cargo build --release -p specte-board --features wallet && arm-none-eabi-size "$CARGO_TARGET_DIR/thumbv7em-none-eabihf/release/specte-board"
cargo build -p specte-device --example loopback --target x86_64-unknown-linux-gnu
cd ../.. && cargo test --manifest-path rust/Cargo.toml -p specte-model --test storage
SPECTE_LOOPBACK="$CARGO_TARGET_DIR/x86_64-unknown-linux-gnu/debug/examples/loopback" \
SPECTER_LEGACY_ROOT=/root/src/specter-diy .venv/bin/python -m unittest discover -s rust/board/tools -p test_sdcard.py

# the suites and the mutants: under `heavy` on a host that has it
export BOUNDED=<a bounded.sh that sets MemoryMax> CARGO_TARGET_DIR=<a build directory> SPECTER_LEGACY_ROOT=/root/src/specter-diy
E=docs/research/experiments/2026-12-12-card-for-the-board
heavy $E/run_suites.sh "$PWD" /tmp/suites <label>
for s in recorded edges wallet_types ways_back; do
  .venv/bin/python docs/research/experiments/2026-12-10-storage/verify_run.py --keep /tmp/suites/$s --suite $s --out /tmp/suites-$s.json
done
KEEP=/tmp/mutants heavy $E/mutate_device.sh "$PWD"
```

## Opportunities seen (for the ledger of obligations: nothing was added to it here)

- The scripts of `2026-12-10-storage` name the spec of a day in a line (`SPEC=8eab8c3…`):
  the loopback of today says `fa39eb7`, so they run nothing, and a lane has to copy them to
  change it. `SPEC=${SPEC:-…}` there would end the copies. That is the evidence of another
  lane: reported, not changed.
- `fatfs` 0.4.0 is not a release: when it is, the pin is a version, one line of
  `rust/board/Cargo.toml`.
- `verify_run.py` and the scripts of that note carry no bit of execution (`Permission
  denied` when called by their path): called through the interpreter here.
- The image of the host (`FileBlocks`) and the card of the board differ by the block device
  alone, as meant: the backend of the slot has nothing else to write than a `BlockDevice`.

## The second pull request

`sdmmc-slot.md`, in this directory: what the legacy has on the board, what the chip, the
HAL and the BSP give, the three ways of putting an asynchronous driver behind the
synchronous seam, and what is open.
