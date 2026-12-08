# The Rust port on the board, report 3: it boots, the panel shows its screen, the harness drives it

Lane `rust/board-on-hardware`, 2026-12-08, in the board window the owner gave this lane: 01:08
to 02:39 UTC, place `f469-specter-film`. Everything is on the remote branch
`rust/board-on-hardware`, which starts from `main` at `9b4e8ad`; pull request #25 carries it,
open, not merged. This follows [rust-board-02-built-not-run.md](rust-board-02-built-not-run.md),
whose last word was that nothing had run on a board. The pictures and the logs are in
[rust-board-03-evidence/](rust-board-03-evidence/).

## Outcome

Milestone 1 of the brief is met on the real board, and milestone 2 as far as the bench allows
without a hand on the panel.

- **It boots.** Four images of the port went on the board in this window, and each boot ended
  in the six lines the firmware is meant to write, [boot-report.txt](rust-board-03-evidence/boot-report.txt):
  SDRAM of 16 MiB at `0xc0000000`, quick test PASS; heap of 15,241,216 bytes at `0xc0177000`,
  probe PASS; display NT35510, 480 by 800, ARGB8888, 1,536,000 bytes of framebuffer; touch
  controller FT6X06, vendor `0x11`, model `0x64`; the spec `8eab8c3d` parsed in 247 ms with
  1,488,068 bytes of heap in use; the first screen drawn in 30 ms and presented in 159 ms.
  Under 3 s from the reset to `console up`.
- **The panel shows the port's first screen.** `!fb` on the board answers what the legacy
  firmware's trace console answers: a header with the geometry read from the display
  controller's registers (base `0xc0000000`, pitch 1920, 800 lines, pixel format 0), 19 parts
  with 2,169 runs, coded in 176 ms, 3.5 s from the question to the last byte at 115200 baud.
  Decoded, it is "Choose your PIN code" with its keypad:
  [first-screen-side-by-side.png](rust-board-03-evidence/first-screen-side-by-side.png), the
  renderer on the host at the left, the panel at the right.
- **Like for like, not one pixel differs.** The first screen's keypad is shuffled on every
  boot, from the clock, so the first screen cannot be compared to the pixel; the screen after
  the PIN is set has nothing shuffled. Both sides taken there by the same four commands, the
  board's framebuffer and the renderer's picture are the same 384,000 pixels: 0 differing at
  channel thresholds 32 and 0, [menu-side-by-side.png](rust-board-03-evidence/menu-side-by-side.png).
  So is the key selection menu, three clicks further in:
  [select-key-side-by-side.png](rust-board-03-evidence/select-key-side-by-side.png), 0 differing,
  and the framebuffer's digest is the one the loopback gives on the host for the same state.
- **The harness drives it as it drives the legacy board.** `tools/run_stories.py --target
  serial --wipe` ran the recorded suite on the board, every story from `!wipe` and a reboot:
  35 pass, 3 stop as skipped at their step that needs an SD card (six to eight steps pass
  before it), 0 fail. 253 steps. The edges suite on the board: 57 pass, 2 skipped (SD card), 0 fail,
  380 steps, and its 59 traces identical to the loopback's (819 steps, 439 screens). Over both
  suites: 97 stories, 92 pass, 5 skipped, 0 fail, 633 steps, 97 reboots by `!wipe`. The same
  recorded suite against the loopback device on the host gives the same 35, 3, 0, and the 38
  normalized traces of the board are identical to the loopback's (544 steps, 291 screens).
- **What the device crate gained.** `!fb` with its coder in `specte_device::frame`, which
  knows no hardware: the board hands it the pixels and the geometry through
  `Board::framebuffer()`. `!wipe` was refused ("nothing to wipe"); it is answered now as the
  legacy board answers it, `wiping` true, and the device starts over, which for a device that
  stores nothing is what a wipe does. A loopback that has a panel (the screen as the renderer
  drew it), says what it is, and reports no SD card, so the harness's serial target can be
  tried on a host before a board is touched. `tools/fb.py` asks for the framebuffer, decodes
  it and compares two pictures.
- **Three defects that only a board could show, all fixed in this branch.**
  1. *The console dropped every line longer than 512 bytes.* The driver of the UART
     (`BufferedUartTx`, embassy-stm32 0.6) refuses a buffer longer than its ring buffer and
     does not wake a writer that waits for room. The firmware wrote whole lines and dropped
     the result: the first dump on the board was a header, then 18 empty lines, then silence.
     The firmware now writes a line in pieces of 256 bytes and waits for each; what the driver
     refuses is counted (`tx_errors` in `!status`, 0 since). The loopback writes to a pipe,
     where the fault cannot appear.
  2. *The harness lost the first screen of a board that boots fast.* `SerialBoard.wipe` took
     its marker (the last sequence number) after the answer to `!wipe`, from a trace that the
     reader thread keeps extending; a board up in 3 s had shown its first screen by then, and
     the marker included it, so the wait for a screen after the marker timed out. The legacy
     board boots in 20 s, which hid it. The marker is taken before `!wipe` is sent.
  3. *A part of a line taken for a line.* `SerialPort.readline` in `tools/console.py` returned
     what pyserial's `readline` hands back when its time is up. It waits for the line end now.

## State

- **Board.** Runs the port: image `3a15de53e16d7ef05f7edb70e80a7eb21492bf828f597345a796dc97954a05c0`,
  852,752 bytes, at `0x08000000`, built from the firmware as it is at commit `f92c26a`. It is
  left installed, as the owner asked. The legacy image is where it was,
  `ai-legion-small:/opt/bench/backups/specter-hil-3380443c.bin`, and has not been touched.
  To restart the port: OpenOCD `reset run` (once OpenOCD has been used on the programmer,
  `st-flash reset` leaves the core parked at the reset vector; this showed three times).
- **Seat.** `f469-specter-film`, held by `specte-rs#21~est=5h~rust-port-on-board` from 01:08
  UTC, released 02:39 UTC; nobody holds it now.
- **Branch and PR.** `rust/board-on-hardware`, 11 commits over `main`; PR #25 open against
  `main`, not merged.
- **Running.** Nothing of this lane is running: the bridge and the story runners of the host
  checks are stopped, and nothing was left on `ai-legion-small` (the image file
  `/tmp/specte-board-fb.bin` there is removed).
- **Issue #21** (`board-window`) is closed, with a comment that names the PR and this report.

## Validation

| Check | Result |
|---|---|
| Host tests, `cargo host-test` in `rust/board` | 72 unit tests of the device crate, its stories test (every story, line by line), 11 and 8 renderer tests: all pass |
| Clippy `-D warnings`: device crate, all targets, host; firmware for `thumbv7em-none-eabihf` | clean; `cargo fmt --check` clean |
| Loopback `!fb`, decoded, against the renderer's picture of the screen after the PIN is set | 0 differing of 384,000 at 32 and 0 |
| `tools/fb.py`'s own decoder against the harness's `decode_frame` and `frame_to_image` (from the checkout that has them) | same framebuffer, same picture |
| Boot on the board, four images | four times the six lines, same numbers (spec 244 to 247 ms, first screen 30 to 33 ms, 158 to 159 ms) |
| Board `!fb`, first screen, against the renderer's first screen | 386 differing (0.10 %), max channel delta 213, all in x 76 to 404, y 272 to 645: the keypad. Loopback against the renderer: 462 (0.12 %), the same rectangle |
| Board `!fb`, screen after the PIN is set, against the renderer's | 0 differing at 32 and 0 |
| Board `!fb`, key selection menu, three clicks from the menu, against the renderer's picture | 0 differing at 32 and 0; 52 parts, 6,026 runs, 191 ms, 5.0 s end to end; the framebuffer's digest equals the loopback's for the same state (`625d2c0b…`) |
| First image, before the console fix: `!fb` | the header, then 18 empty lines, then nothing for 45 s (the record of defect 1) |
| Harness, recorded suite, board ([log](rust-board-03-evidence/stories-board-recorded.log)) | 35 pass, 3 skipped (SD card), 0 fail, 0 not judged; 253 steps; 3.8 to 11.8 s a story, median 7.8 s; 13.6 min |
| Harness, recorded suite, loopback on the host (same runner, `socket://` bridge; [log](rust-board-03-evidence/stories-loopback-recorded.log)) | 35 pass, 3 skipped, 0 fail; median 7.8 s a story |
| Traces of the two runs, `diff_traces` | 38 of 38 identical (544 steps, 291 screens) |
| Harness, edges suite, board ([log](rust-board-03-evidence/stories-board-edges.log)) | 57 pass, 2 skipped (SD card: edge.007, edge.036), 0 fail, 0 not judged; 380 steps; 4.8 to 10.8 s a story, median 6.8 s; 20 min. Loopback: 57, 2, 0; traces 59 of 59 identical (819 steps, 439 screens) |
| `!status` after the last capture on the board | 8 screens drawn, worst 240 ms (drawing and presenting), `rx_errors` 0, `tx_errors` 0, 12,213,164 bytes of heap free, 270 s up |

The seconds a story takes are the same on the board and on the loopback because they are the
harness's own waits; the board is not the slow part in them.

Not validated, said plainly: a tap on the panel (nobody was at the bench; the touch
controller answered its ID at boot, and no pointer event was produced on the board); a photo
of the panel (the place's camera, an S20, exposes no ADB interface, as the owner said: the
pictures here are read from the framebuffer, not photographed); the refusal paths of
`framebuffer()` (controller off, other pixel format, address outside the SDRAM), which were
checked on the host only; `rx_errors` and `tx_errors`, which stayed 0.

## Blockers

None for what the brief asked. Two things want a person at the bench: one tap on the panel,
and a photo of it next to the picture read from its framebuffer.

## Next

1. A person at the bench taps the panel once with the port's `tools/console.py` open: one
   `{"event":"pointer",..}` line and the screen it leads to is the whole missing piece of
   milestone 2.
2. Merge #25; from then on the board is a target of `tools/run_stories.py` like the legacy
   one, and a run of the two suites is a routine step of a board window.
3. The three recorded stories that stop at an SD card step, and the question whether the port
   ever gets storage, are the model owner's to decide.

## Cleanup

- Worktree `/root/src/worktrees/specte-rs-rust-board`: **kept**; PR #25 is open on it.
- Target directory `/root/.cargo-target-specte-board` (5.4 GB): **quarantined**, EXPIRY
  2026-12-15; a rebuild of the port takes 4 minutes if it is reaped first.
- Scratch under `/tmp/opencode`: the bridge, the story runners, the logs, the PNGs, the
  image files and this lane's older scratch files: **removed** (except `overnight-stop`,
  which is not this lane's). `/tmp/specte-render`: **removed**.
- Seat `f469-specter-film`: **released**; the entry in `/root/bench/SEATS.md` says what the
  board runs now.

## Backlog entries I would add

1. **A digest of what is in flash, said by the firmware.** `run_stories.py --spec` trusts what
   the board says of itself. The legacy gate compares a digest of the image; the port could
   compute a digest of its own image at boot and `!identity` could say it.
2. **The harness's framebuffer decoder is not on `main`.** `decode_frame` and
   `frame_to_image` exist only as uncommitted changes in the worktree of the closed
   `hil-spike` lane (`/root/src/worktrees/specte-rs-hil-spike`); whoever owns that lane should
   land or drop them before the worktree is reaped. `tools/fb.py` no longer depends on them.
3. **Comparing PIN screens to the pixel needs the keypad masked.** The shuffle from the clock
   makes every boot's keypad different, on the port as on the legacy firmware.
4. **`last_draw_ms` in `!status` counts drawing and presenting together** (190 = 31 + 159 for
   the first screen); the name says less than the number holds.
