# Hardware spike, step 1: a story on the board

Written 2026-12-07, 13:25 CET, by the OpenCode session `specte-hil-spike`. Step 0 is in
`step0-inventory.md` next to this file; the brief is `spike-brief.md` (a verbatim copy of it as
handed to this lane is under `step1-evidence/input/`; the original sits uncommitted in the shared
checkout, as does `flash-access-profiles.md`, which is cited below). Times are CET. Evidence
is under `step1-evidence/` (paths below are relative to it). At 13:25 nothing was committed; the
addendum at the end says what changed since (corrections to blockers 3 and 4 included).

## Outcome

`crawl.033` ("About this device") passes on the STM32F469-DISCO bench board, all four steps, on
two separate boots, through a trace console that speaks the simulator's snapshot protocol.

- The board runs a specter-diy build of lineage 219f7b5 with `hil/trace_board.py` frozen in: a
  `SpecterGUI` subclass generated from `tools/legacy_sim/trace_sim.py` (generator:
  `tools/legacy_sim/gen_trace_board.py`), carried over UART3 at 115200 on the on-board ST-LINK's
  virtual COM port. `hil/boot.py` imports it after the stock boot file. The board answers the
  nine protocol commands (`set`, `click`, `pin`, `cancel`, `type`, `key`, `screen`, `quit`, bare
  scalar) and four spike commands (`!status`, `!reset`, `!wipe`, `!gc`).
- Story result, first boot (reset 12:44:04, steps 12:47:17 to 12:49:47): snapshots `seq` 3, 4,
  5, 6, run in three driver invocations; `runs/recheck.txt`.
- Story result, second boot, fresh device (reflash 13:03:01, reset 13:07:02): `seq` 1 (boot,
  "Choose your PIN code"), then 2, 3, 4, 5 for the four steps; `runs/fresh-boot.txt`,
  `other-lane/console-log-since-13-07.txt`. Step 2's snapshot was assembled from the console log
  after the driver gave up at 30 s (the transport, not the device: see blocker 5).
- What was compared: the story's `expect` values with the harness's own semantics
  (`python/specter_harness/expectations.py`, read only): screen by template (`PinScreen` → `pin`,
  `Menu` → `menu`, `Alert` → `alert`), title equal, `buttons` as a normalized subset. The story's
  `note_prefix` is not implemented in the harness; I checked it against `note` and it holds
  ("Firmware version 1.10.5").
- Not done: the success criterion of IMP-027 that asks for a normalized trace equal to the
  legacy simulator's trace of the same story. I compared against the story's expectations, not
  against a simulator trace. No serial executor exists (`python/specter_harness/` is gated).

Three defects were fixed on the way, in the legacy worktree `/root/src/worktrees/specter-diy-hil-spike`
(branch `hil-spike/trace-console`, uncommitted):

1. `ports/stm32/qspi.c`: a non-volatile `*(uint16_t *)&QUADSPI->DR` store was hoisted above the
   control-register write by GCC 13.2.1 at `-O2`, so the firmware hung in its first flash-chip
   command (status register write). Fixed by making the store `volatile`.
2. `boards/STM32F469DISC/mpconfigboard.mk`: with GCC 13.2.1, `lib/libc/string0.c` compiled to
   recursive `memset` and `strlen` (loop-distribution patterns), and the firmware hung in its
   first `memset`. Fixed with `override CFLAGS_EXTRA += -fno-tree-loop-distribute-patterns`
   (build C); build D moves it to the rule that compiles only that file, in
   `ports/stm32/Makefile`, see the addendum.
3. `tools/legacy_sim/gen_trace_board.py` (in this worktree, untracked): the generator copied the
   simulator's launcher tail, so the generated module started the whole application at import
   and the traced `run()` never ran. The extraction is now bounded and asserted, and the boot
   hook reports a failed import on UART3.

## State

- Board: build C of the trace firmware, flashed for the last time at 13:03:01 CET
  (1,511,044 bytes, sha256 `1913365db30b6fad7d3f50926a3321b21085c4b852d1563ac32d749677aea67c`).
  It stays installed, per the owner's default relayed to me after 13:06 (leave the firmware in
  place; flash only when a test needs another bundle). The device's data is not fresh: the story set
  PIN 1234, which persists in the internal flash filesystem, so the board now boots to "Enter
  your PIN code" instead of "Choose your PIN code".
- Images kept on `ai-legion-small`: the board's former image `/opt/bench/backups/f469-hil-unknown-2026-12-07.bin`
  (2 MiB, sha256 `36d98da7b632cb625f61b0b8141400ef134472a29ea51717295d1f5a48b41819`, taken before
  the first flash), and my four: `specter-hil-219f7b5-a.bin`, `-a-fix1.bin`, `-a-fix2.bin`,
  `-a-fix3.bin` (fix3 is build C).
- Seat: `f469-specter-film` is released. It was released at 13:09:02 while I held it (coordinator:
  exporter re-published the VCP resource with a new port 40333, then with `port: None`); I took
  it again 13:11:53 to 13:13:06 for the last two steps and released it. No exporter was
  restarted (all exporter processes on small date from the 10:58 boot). The place's serial
  resource currently shows `port: None` and no ser2net serves the VCP.
- Not mine, running, untouched: on `ai-legion-small`, user units `f469-campaign.service` and
  `f469-console.service` of the ccid lane (`/home/ubuntu/conwrt-bench/tools/f469-overnight-campaign.py`,
  `f469-console-daemon.py`), enabled at boot since 2026-11-15. Details in blocker 1.
- No process of mine is running on either host.

## Validation

- Console proof: `runs/fix3-boot.txt` (`[trace] console up` at 12:38:07, then the `PinScreen`
  snapshot), `other-lane/console-log-since-13-07.txt` (complete: banner and five snapshots).
- Story checks: `runs/recheck.txt` and `runs/fresh-boot.txt`, each line one step with
  `pass: true`, the ack, and what the board showed. The device answered every command with
  `ok: true`.
- Build C boots through `gc_init`, `mp_init`, `boot.py`, `main.py`, `display_init` and then runs
  (breakpoint trace of build B, same two firmware fixes: `swd-fix2-trace.txt`). Build C: 95 s
  under gdb without a fault, then several hours of the foreign loop's resets without a fault
  that I saw; no fault census was run on build C.
- Timings on the board: reset to console banner 5 s; a snapshot is 2 to 3.5 KB; command to ack
  about 1 s. Through the foreign console daemon a step took 19 to 27 s (blocker 5).
- Driver: `tools/board.py` (throwaway, on small under `/tmp/hil-spike/`), checked with
  `tools/recheck.py` and `tools/fresh_boot.py`.

## Blockers

1. Another lane's campaign shares this board. Every 7 min 38 s, since the 10:58 boot,
   `f469-campaign.service` runs one round and dies. By 13:15 its own run logs count 19 rounds:
   19 CPU halts with a GPIO poke on the smartcard power line (`+25 s`), 18 restarts of its
   console daemon (`+323 s`), 18 USB resets of the ST-LINK (`+364 s`), 18 OpenOCD `reset run`
   of the MCU (`+389 s`), and 18 attempts to "reflash known-good" (`+448 s`), none carried out
   because `/tmp/opencode/v2216.bin` no longer exists; systemd restarts it 10 s later
   (`other-lane/campaign-today.txt`). It reset my firmware at 11:19:56,
   11:27:33, 11:35:12, 11:42:50, 11:50:29, 11:58:09, 12:05:46, 12:13:26, 12:21:05, 12:28:45,
   12:36:24, 12:44:04, 12:51:43, 12:59:23, 13:07:02. If that image file returns, the loop would
   overwrite whatever firmware is on the board every cycle. I did not stop it; it has a stop
   switch of its own (the file `/tmp/opencode/overnight-stop`) and the decision is the owner's.
2. The same lane's console daemon holds the VCP ("no other process may open the port"). Two
   readers split the byte stream and both get garbled snapshots (12:38). I used its documented
   interface instead: commands into `/tmp/opencode/f469-console.in`, output from
   `/tmp/opencode/f469-console.log`. The labgrid path for the place is not exclusive against it.
3. Resets. OpenOCD leaves the reset vector catch set (`DEMCR.VC_CORERESET`), so the next reset
   that is not OpenOCD's own parks the core at the reset vector: seen after `st-flash reset` at
   12:16, 12:36 (console silent for 89 s until the foreign OpenOCD resumed the core). A reliable
   reset is OpenOCD `reset run`, or clearing `DEMCR` first. A serial executor must not rely on
   `st-flash reset`. Tested at 14:23 (added): after an OpenOCD `reset run`, `DEMCR` reads
   `0x01000000` (no vector catch) and the firmware's own reset works: `!wipe` ends in
   `pyb.hard_reset()` and the board came back by itself.
4. Fresh state. **Corrected at 14:35 CET; the 13:25 text of this blocker was wrong.** It said
   the firmware's own wipe does not work on this board layout because `platform.wipe()` writes
   `pyb.Flash()` blocks 256 to 449 while the filesystem is blocks 0 to 191. I had read the block
   numbers of `flashbdev.c` (the filesystem partition) as the numbers `pyb.Flash()` takes.
   `pyb.Flash()` is the whole-flash device of `ports/stm32/storage.c`, whose partition 1 starts
   at block 256 (`FLASH_PART1_START_BLOCK (0x100)`), so the wipe's own map (256 to 447 internal
   flash, 448 up QSPI) is this layout. Run on the board at 14:23 with build D: `!wipe` answered
   `{"event": "status", "wiping": true}` after 7 s, the board rebooted by itself, and it showed
   "Choose your PIN code" again (20 s from the command to the boot screen in the run of 14:30).
   The wipe overwrites the 192 blocks of the internal filesystem with random data and the first
   two blocks of the QSPI partition; boot then reformats both filesystems (the QSPI reformat
   follows from the code path, `init_flash_fs_part`, and was not read back: the QSPI registers
   are not readable while the clock is off). So a fresh device per run exists already: `!wipe`,
   about 20 s, no reflash. The owner allowed the reset to erase QSPI data as well (relayed
   13:46 CET). What remains of this blocker: nothing for step 2.
5. Transport latency through the foreign daemon: it forwards a command only between 10 s serial
   reads and logs a message's tail up to 10 s later, so one step takes 19 to 27 s and a four-step
   story 80 to 100 s. With blocker 1's cadence a run has about 5 clean minutes.
6. Trace console gaps found: the `PinScreen` snapshot carries a hint word of the board's
   internal mnemonic in `labels` (two such words are in my raw captures under
   `/tmp/opencode/hil-spike/`, scrubbed from the evidence folder); `!status` reports sequence,
   screen and free heap but no bundle identity, which the "please flash this image" profile
   needs; heap drift over a longer run was not measured.
7. The two GCC 13 fixes exist only as uncommitted changes in the HIL worktree; any build of the
   legacy firmware with this toolchain hangs without them.
8. The seat: released at 13:09:02 while held, cause not established (no exporter restart, kernel
   log empty for 13:05 to 13:10); the VCP's ser2net has not come back (`port: None`).

Answers to the open questions in `flash-access-profiles.md`:

- Read-back before the first flash: yes, 10:0x CET, the image named under State.
- A console command that reports a version: none found in the board's former firmware; the
  trace firmware has none either (blocker 6). The former firmware's version was not read.
- Does opening the console reset the board: not on the pyserial path. The foreign daemon
  restarted at 12:42:59 and the board kept its session (`seq` 1 before, 2 after). The labgrid
  path was not measured.
- The second ACM port on `ai-legion-small` is the Samsung S20 (step 0), not the board.
- ST-LINK mass-storage programming: not tried (the device `DIS_F469NI` is present).
- The legacy firmware's own update path: not investigated.

## Decision of the owner (relayed 13:30 CET)

Recorded from `flash-access-profiles.md`, section "Decision of the owner":

- Flash only as needed is the default. A test flashes only when the board does not already run
  the bundle it needs. The installer does not refuse to replace what another project left and
  has no force flag.
- A read-back copy is kept before the first flash of an image that has none.
- The board's identity must cover everything that is installed, the firmware and any filesystem
  part alike. The firmware has no such command (blocker 6); it is the first thing the default
  needs (IMP-032).
- For blocker 4: a fresh device per run has to come from the firmware's own wipe or reset.

## Next

Both answers the 13:25 text waited for are in (see the addendum). The bundle-identity command
(IMP-032) is done since 15:50 CET: `unit2-identity.md`. Next, in order: step 2: the serial
executor behind the `device.py` contract, the board's trace compared with the simulator's, and
every story on the board with one line per story.

## Addendum (2026-12-07, 15:00 CET)

Written after two more relays from the owner (13:30 and 13:46 CET), both in my pane.

### What the owner decided

- Blocker 1 is resolved. On the owner's word the ccid lane's campaign and console daemon were
  stopped on `ai-legion-small` at 12:46 UTC: the stop file `/tmp/opencode/overnight-stop`
  exists; `f469-campaign.service` and `f469-console.service` are stopped and still enabled. I
  do not restart them and do not remove the stop file; the restart steps are in `hermes.md`.
- A data reset may erase QSPI data as well as the internal flash filesystem.
- I may change any file in `specter-diy` and `specte-rs` and in other Amperstrand repositories,
  commit each finished unit on my lane branch, push only to the `amperstrand` remote, and open a
  pull request per unit without merging. `python/specter_harness/` is no longer gated for this
  lane.

### Corrections to the 13:25 text

- Blocker 4 was wrong; the corrected blocker above replaces it. The firmware's own wipe fits
  this layout and works: `!wipe` makes the device fresh in about 20 s.
- Blocker 3: the firmware's own reset was tested and works.
- Lineage: the nested `micropython` submodule of the HIL worktree was at `6bdf1b6`, while
  `f469-disco` at `6388913` pins `4716923`. Builds A to C were built from `6bdf1b6`. The two
  commits differ by one line in `ports/unix/main.c` (unix port only), so the board results
  stand. Build D is from `4716923`.

### What was done since 13:25

- Seat taken again at 13:50:29. The place's serial resource has a port again (`49877`, ser2net
  PID 136913 on small), and the direct console path works (`tools/direct.py`, rfc2217): OpenOCD
  `reset run` at 13:51:03, console up at 13:51:04, boot snapshot 4.5 s later.
- Build D (`build-d.log`, `runs/build-d-boot.txt`): fix 2 moved from the board file to the rule
  that compiles only `lib/libc/string0.c` (`ports/stm32/Makefile`). Clean build, 1,510,932
  bytes, sha256 `da55fb8a0922a4c1abc448a06fa03a4a491c5657fee2b06e797e854fff672d19`. In the ELF:
  no call inside `strlen`, `memset` or `memcpy`; in `qspi_write_cmd_data` the data store follows
  the control register store. Flashed 14:22:21 to 14:22:35 after a mass erase; the image is kept
  as `/opt/bench/backups/specter-hil-da55fb8a.bin`.
- The wipe on the board (`runs/build-d-wipe.txt`): PIN set, then `!wipe`: `{"wiping": true}`
  after 7 s, console up again 12.5 s later, then "Choose your PIN code". `DEMCR` read as
  `0x01000000` afterwards (`gdb-qspi.txt`). The QSPI registers could not be read (their clock
  is off outside transfers), so the QSPI reformat is from the code path, not read back.
- `crawl.033` on build D over the direct path, every run from `!wipe`: four passes
  (`runs/build-d-story-pass-1..3.txt` and the run of 14:30, 41 to 42 s each; boot screen 20 s
  after the wipe; steps 1.5, 14, 1.0 and 1.5 s) and three failures that were mine
  (`runs/build-d-story-failed-1..3.txt`). My direct-path parser dropped its partial-line buffer
  between two reads, so the 2.2 KB Menu snapshot, which is 0.2 s on the wire, did not parse
  whenever it straddled two reads. The board was right every time: the raw bytes hold a complete
  snapshot. I took the first of those runs (14:37) for a slow step; it was not one.
- Unit 1 committed and pushed, three pull requests, none merged: Amperstrand/micropython#2
  (2 commits, based on `ci-unix-stack-budget`), Amperstrand/f469-disco#3 (2 commits, based on
  `ci-unix-stack-budget`), Amperstrand/specter-diy#60 (2 commits on `master`; the lane branch
  was moved from `docs/roadmap` to `master`, which differs only by a roadmap document).
  `.gitmodules` in specter-diy and in the f469-disco fork now name the Amperstrand forks as the
  sources of the two pinned submodules, because the pinned commits exist only there. It is
  flagged in the pull request as the reviewer's decision.
- Evidence: the `PinScreen` hint label is masked by pattern in the whole evidence folder; two
  hint words turned up that my fixed word list did not cover.
- specte-rs side: the generator (`tools/legacy_sim/gen_trace_board.py`), this report and the
  evidence are committed on `research/hardware-hil-spike`.
- Found while checking the evidence: the firmware's About screen prints the specter-diy commit
  it was built from (`Firmware version 1.10.5`, `Commit: 8eab8c3d...`), so a build-time identity
  of the application part exists; it does not cover the submodules or dirty state.

### Board at 15:00

Build D installed since 14:22:35. Device data: after the last run PIN 1234 is set ("Enter your
PIN code"); `!wipe` makes it fresh in about 20 s. Seat held by me since 13:50:29. No process of
mine is running on either host.

## Cleanup

- `/root/src/worktrees/specter-diy-hil-spike` (legacy fork, branch `hil-spike/trace-console`):
  kept. Two firmware fixes, the manifest, the generated `hil/` files and build C's binary are
  uncommitted work that steps 2 to 4 build on.
- `/root/src/worktrees/specte-rs-hil-spike` (branch `research/hardware-hil-spike`): kept. Holds
  the generator, this report and the evidence, uncommitted.
- `ai-legion-small:/tmp/hil-spike/` and `ai-legion:/tmp/opencode/hil-spike/`: kept while the
  spike continues (driver, gdb scripts, logs, the flash image); they go when the lane closes.
- `ai-legion-small:/opt/bench/backups/`: kept (five images, 1.5 to 2 MiB each). `-a`,
  `-a-fix1` and `-a-fix2` are superseded by `-a-fix3` and can go.
- Seat: released. Board: build C stays installed, PIN 1234 set.
