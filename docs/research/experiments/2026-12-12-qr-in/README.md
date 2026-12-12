# The camera as a host in the model: what ran for the first unit of #294

The lane `qr-in` (2026-12-12), in the worktree `specte-rs-qr-in`. The unit is the first of
#294 (pull request #296): a frame the scanner reads enters the model (`Model::scan_frame`,
`rust/model/src/qrhost.rs`), a whole PSBT opens the review as `sign` does, and the signed
transaction is shown as a code in the form that was scanned. Each section says what ran and
keeps what it printed; a number is in a table here only where a file of this directory holds it.

## The Rust commands of the gate, by hand

On `9a2dbf9` (the branch `model/qr-in`, merged with `origin/main` at `ad63460`), each through
`heavy` with `-j 4` and a target directory of the lane's own
(`CARGO_TARGET_DIR=/root/.cargo-target-specte-qr-in`). These are the commands of
`tools/gate.sh` with `-j 4`, and `--locked` on the first; the gate itself was not run (it is
the coordinator's).

| command | exit status | suites | tests declared | file |
|---|---|---|---|---|
| `cd rust && cargo test -q --locked --no-fail-fast` | 0 | 40 | 2863 | `gate-workspace.log` |
| `cd rust/board && cargo test -q --locked --no-fail-fast --target x86_64-unknown-linux-gnu -p specte-card -p specte-device -p specte-render` | 0 | 15 | 230 | `gate-board.log` |
| `cd rust/board && cargo check -q --locked -p specte-board --target thumbv7em-none-eabihf` | 0 | | | `gate-firmware.log` |
| the same with `--features wallet` | 0 | | | `gate-firmware-wallet.log` |
| `cd rust && cargo build -q --locked -p specte-sim` | 0 | | | `gate-sim.log` |

The exit status is the last line of each file. The suites are the lines that begin with
`running`, and the tests the sum of their numbers (`grep -h '^running' <file> | awk '{s+=$2}
END {print s}'`). No log holds a `FAILED` line (`grep -c FAILED <file>` is 0 for each of the five).

The tests of this unit, in the tree:

- `rust/model/tests/qr_scan.rs` (10): the screen of the scan; a code read whole in the three
  forms opening the review `sign` opens, screen for screen; the parts read as they come, with
  the marks of the legacy; the answer as a code in the form that came in, read back by the
  decoder; the lines of the legacy for what it refuses, where the parse of the legacy itself
  fails included; nothing changes where no scan is open.
- `rust/board/device/tests/scan.rs` (4): the `qr` line of the console, end to end, and that
  no `host` event is sent where over USB the answer is one.
- `rust/board/device/tests/review.rs`
  (`a_transaction_read_from_a_code_is_reviewed_and_signed_as_one_read_over_usb`): the real
  wallet on the test mnemonic; the frames made by the encoders of the port in the three forms;
  the way to the confirmation equal to `sign` over USB screen for screen; the code of the
  answer read back a tick at a time, equal to the transaction that was read, with a signature
  that verifies over it.
- `rust/qr-encode/tests/decoder.rs` (`the_parts_read_are_one_mark_each_where_the_legacy_shows_them`).

The frames of the model tests and of the console test are the ones the legacy made
(`rust/qr-encode/tests/support/legacy_frames.rs`, the atlas of 2026-12-10), and what the wallet
is asked to read there is the transaction the legacy decoded from them. The head of the pull request differs from `9a2dbf9` by the two
files of the ledger that cite these tests by their lines, and by this directory.

## Does the firmware still link, and by how much did it grow

The gate only *checks* the firmware (`cargo check` does not link). This unit is the first that
links the reader of codes into it: `PsbtQrDecoder` was compiled in `specte-qr-encode` before
and dropped by the linker. The wallet firmware is close to the flash it has
(`rust/board/Cargo.toml`, the comment above `[profile.release]`: it did not link at
`opt-level = 3` on `main` of 2026-12-09, 5,856 bytes over), so both trees were built for the
board's target, which links.

`cd rust/board && cargo build --release --locked -j 4 -p specte-board --features wallet`, for
`thumbv7em-none-eabihf` (the default target of the workspace), `lto = true` and `opt-level =
"s"`; `main` from a worktree of its own at `ad63460`, removed again. What `arm-none-eabi-size`
said of the executable:

| tree | text | data | bss | file |
|---|---|---|---|---|
| `9a2dbf9`, the branch | 1,466,396 | 84 | 10,480 | `size-branch.txt` |
| `ad63460`, `main` | 1,429,468 | 84 | 10,400 | `size-main.txt` |

Both link (`size-builds.log`: exit status 0 for each). With the camera host the text is
36,928 bytes larger and the static memory 80 bytes. These are plain builds from two
checkouts, not the images of `build_image.py`: two plain builds of one tree were 32 bytes
apart on this host (`docs/windows/2026-12-12-second-session.md`), so the last two digits of
the difference are not to be read.

## What did not run

- Nothing on a board, and the board has no scanner (`CAP.qr-scanner`): a frame reaches the
  session through the console alone.
- `build_image.py`: the image and its size as the bench judges them are not measured here.
- `tools/gate.sh all`: the coordinator's, on the union.
- The new tests were not run on `main`. By its code, `main` has no `Model::scan_frame` (the
  model test cannot compile there), and its session refuses `qr` as an unknown command.
