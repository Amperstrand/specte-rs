# Unattended audit of 2026-12-08: is the tree green, what does "fully tested" still need, and does the test tooling keep wallet words out of its files

What this is: four checks made at night on 2026-12-08, by the coordinating session, while the
Rust port had the board (01:07 to 06:00 UTC). None of them touched a board. All four are finished. Sections 6 and 7 were added at the end of the night, after the Rust lane had run
the port on the board, and section 8 while clearing up.

Worktree for everything below: `/root/src/worktrees/specte-rs-audit-soak`, detached at
`origin/main` `9b4e8ad`, private `CARGO_TARGET_DIR=/root/.cargo-target-specte-audit`.

**After this report (2026-12-08, 16:45 UTC):** PR #25 no longer merges into `main`: it conflicts in
`rust/board/README.md` and `rust/board/device/examples/loopback.rs`, both changed by #27; the gate's evidence is
on the pull request since 12:53 UTC. Sections 6 and 7 describe its head `82e9d5d` as it was at 02:50 UTC.

## 1. `main` is green after the twelve merges of 2026-12-07

`tools/gate.sh` (all modes) at 01:09:53 UTC on `9b4e8ad`: every step ran, result PASS.

| step | result |
|---|---|
| compiled spec up to date, generated Robot suites up to date | pass |
| port map has no dangling references | pass |
| spec integrity + story replay in the spec model | pass |
| Robot `spec` | 61 tests, 61 passed |
| Rust model replays the stories | pass |
| Robot `rust_sim` | 61 tests, 61 passed |
| Robot `legacy_sim` | 61 tests, 61 passed |
| port map rows are what this gate run proves | pass |

Status after it: 108 states, 272 transitions, 18 host commands; stories 23 hand-written, 38
recorded, 59 recorded edges; transitions 118/272 fired; states 74/108 seen; host commands 8/18;
port map 91 done, 56 no test; legacy map ported 6, stubbed 30, specified 5, missing 6.

## 2. What "fully tested on the F469" still needs

The status line "58 transitions need hardware fixtures" comes from one rule in
`tools/coverage.py`, `hardware_transition`: a transition counts as hardware when its source state,
target, pushed flow or pipeline has one of these in its name: `sd`, `qrcode`, `qr`, `scan`,
`camera`, `smartcard`, `javacard`, `card`, `printer`, `memorycard`. It is a rule about names.
Counted with that rule the spec has 65 such transitions; 58 of them were never fired.

| family | transitions | what they do | what it really takes |
|---|---|---|---|
| QR | 22 | 15 clicks, 4 toggles, 3 scans | the 3 scans need the camera module, which the bare Discovery kit does not have; the 19 others are settings and menu screens: the application's source gates none of them on a camera (no such condition in `src/*.py` or `src/menus/*.py`), and the recorded crawl, made on the simulator without a camera, contains them |
| SD card | 22 | 19 clicks, 2 file selections, 1 toggle | on the board one microSD card in its slot (`IMP-035`, waiting for the owner); in the simulator nothing: `platform.SDCard` answers present and mounts nothing when no card object is given (`src/platform.py:55-84`), and `src/main.py:40` gives the application `SDHost(rampath + "/sd")`, a host directory |
| smartcard, javacard | 21 | 21 clicks, 6 of them through a pushed flow | a card and a reader: the one family that truly needs a peripheral on this board |
| 25 states never seen | | `alert.card_*`, `alert.qr_settings_confirm`, `storage.smartcard`, `qr.scan`, `sd.*` … | the same three families |

More of the gap is stories than hardware:

- **84 transitions** that the simulator can run today were never exercised: prompts 22, alerts 13,
  storage 9, mnemonic 8, wallet 6, xpubs 5, bip85 5, input 3, boot 3, pin 2, modal 2, derivation 2.
- **10 of the 18 host commands** were never exercised: `fingerprint`, `listwallets`, `addwallet`,
  `showaddr`, `verify_address`, `signmessage`, `getrandom`, `getlabel`, `import_mnemonic`,
  `addasset`, `dumpassets` (eleven names; the status counts ten exercised as false, so one of
  these is exercised). The status marks all 18 simulator-testable. On a board they need a USB
  host that speaks the device's protocol: a cable and a host script, not a gadget.

So the cheapest order for the owner: stories for the 84 and the 10 (simulator and board at once),
one SD card (22 transitions and the five skipped story lines), then the true peripherals.

## 3. Does the test tooling keep the words of a wallet out of its files

The legacy firmware shows, on its PIN screen, a word of the device's own mnemonic as a hint for
the PIN. On the bench the wallets are random test wallets, wiped before every story; still, the
files the tooling writes were checked for such words, with the BIP-39 English wordlist.

| where | hint words | verdict |
|---|---|---|
| traces and layout traces of `tools/run_stories.py` (97 story files of the board run, and the simulator's) | 0 | the masking works: `hush_hint` replaces every one-word text on a hint screen |
| curated evidence `step1-evidence`, `step2-evidence` | 0 | clean |
| `artifacts/board.log`, the raw console log a board session writes | yes (3 in the last run's file) | raw by design: `SerialBoard.stop()` writes every line the board sent, unmasked; the directory is ignored by git, so it leaks only if copied into evidence |
| `step2-framebuffer-evidence` (untracked, never pushed) | yes: the hint word is the shot's label, and it is in the PNG file names and in the pixels of the PIN screens | cannot be published as it is |
| `/tmp/opencode/hil-spike` (raw captures of the closed spike session) | 18 | scratch; to delete when the lane is closed for good |
| the Rust lane's worktree, the shared checkout's `docs/research` | 0 | clean |

Nothing of this is on the remote.

Two things I got wrong on the way and corrected, for the record: a first scanner reported 204
"leaks" in the layout traces; they were the widget *type* name, which is itself a word of the
list, on the one widget whose text says "these words". A second scanner then reported zero
everywhere because it did not look inside lists. The numbers above are from a third pass that
counts only a lone word of the list sitting in the same list as the hint phrase.

What would make this a property of the tooling instead of a habit:

1. The raw console log is masked like the traces (the harness, `serial_board.py`): a dozen
   lines, and it touches a file the Rust lane may be editing, so it was not done tonight.
2. The test builds create the wallet from a fixed, public test mnemonic, so that no secret-like
   material ever exists on the board, and traces become comparable word for word. That is a
   change to the firmware's wallet creation and the owner's decision.
3. A rule for evidence: no shot of a PIN screen leaves the bench unblurred.

Related: pull request Amperstrand/specter-diy#60 (open) carries the test console in its own
manifest (`manifests/hil.py` includes the stock manifest and freezes `hil/`), so a release build
never contains it. The same pull request also moves the `f469-disco` submodule, which is where the
two GCC 13 build fixes live; those are production fixes and deserve a build of the stock manifest
as their own check.

## 4. The frozen bytecode of the default simulator is stale (an input for IMP-037)

The spike's framebuffer report asks (IMP-037) whether the harness should run the legacy
simulator on frozen bytecode (`MICROPYPATH=:`) by default, as the board does. With the simulator
the gate uses, `/root/src/specter-diy/bin/micropython_unix`, that cannot work: every one of the
61 generated tests fails at start with

```
File "keystore/javacard_keystore.py", line 21, in <module>
NameError: name 'RAMKeyStore' isn't defined
```

The bytecode frozen into that binary was built from other sources than the tree it sits in. The
simulator passes only because the harness compiles the application from source at run time. Before
frozen bytecode can be the default, the simulator binary has to be rebuilt in step with the
sources, and a check has to say so when it is not. That it is another lineage, not merely another revision, the
same traceback shows: `keystore/javacard_keystore.py` is not in `/root/src/specter-diy` at all (that
checkout is on `docs/roadmap`), while the binary has it frozen.

## 5. The soak

Script `evidence/soak.sh` (kept with this report; its scratch directory is gone): both suites (`generated`, 61 tests; `nightly`, 59 tests)
on `spec`, `rust_sim`, `legacy_sim` and `legacy_sim` with `MICROPYPATH=:`, in rounds, each run in
its own network namespace as the gate does, started under `nice -n 15`. A first stretch of four
rounds (generated suite only, 01:09 to 01:18 UTC) passed 61 of 61 on `spec`, `rust_sim` and
`legacy_sim` every time, and failed 61 on the frozen variant every time (section 4).

**Robot suites, 01:09 to 02:45 UTC, stopped by hand after that many clean rounds.** The first
stretch's four rounds ran the generated suite only, and four runs per round failed in under a
second on a suite directory this script had named wrong (`recorded`; it is `nightly`); those are
left out of the table.

| suite | `spec` | `rust_sim` | `legacy_sim` | `legacy_sim`, `MICROPYPATH=:` |
|---|---|---|---|---|
| generated, 61 tests | 33 of 33 full passes, 1–2 s | 33 of 33, 5–7 s | 32 of 32, 78–82 s | 0 of 32 (section 4) |
| nightly, 59 tests | 28 of 28 full passes, 1–2 s | 28 of 28, 4–5 s | 27 of 27, 77–79 s | 0 of 27 (section 4) |

181 runs on the three real executors, and in every one every test passed; no verdict ever changed.
The host carried a load average of 8 to 10 from the Rust lane's builds at the same time. (One run
of `legacy_sim` per suite was cut by the stop; that is why 32 and 27.)

**The story tool on the simulator: three passes of each suite, 02:05 to 02:44 UTC.**
`tools/run_stories.py`, each pass in its own network namespace; 347 s per pass of the recorded
suite, 422 s per pass of the edge suite. (A first launch at 01:45 measured nothing: the script
wrote its log into a directory the tool creates only later.)

| suite | verdicts, in each of the three passes | trace identical in the three passes | layout trace differs between passes | of which any geometry difference |
|---|---|---|---|---|
| recorded, 38 stories | 38 pass, 0 fail | 38 of 38 | 10 stories | 0 |
| edges, 59 stories | 59 pass, 0 fail | 59 of 59 | 13 stories | 0 |

So the verdicts, and the traces the board was compared with on 2026-12-07, are a property of the
story and the simulator and not of the run. The layout traces differ only in widgets whose content
is new with every fresh wallet: the receive address label and the QR code on the wallet screen.
Their positions never differ, so a layout comparison between board and simulator can trust
geometry. But those widget texts are in clear in the layout files. Counted in the saved traces of
one pass: recorded 8 addresses in chunks, 8 unbroken, 4 other QR payloads; edges 6, 6, 9. The
masks catch an unbroken run of twenty or more base58 characters and runs of hex; a bech32 address
in six-character pieces with letters outside hex, and an address that contains a zero, pass
through. That is `IMP-041`.

## 6. The Rust port on the board (the Rust lane's result, checked from outside)

The lane `specte-rs-rust-board` had the board from 01:08 to 02:39 UTC. This session touched no
board: it read the lane's report `rust-board-03-on-the-board.md`, looked at its pictures, and
recounted its two board logs from the branch it pushed.

- **It boots.** Four images, each boot ending in the same six lines: 180 MHz clock, 16 MiB of
  SDRAM tested, display controller NT35510 480x800, touch controller found, the spec parsed in
  244 to 247 ms, the first screen drawn in 30 ms and presented in 159 ms, under 3 s to `console up`.
- **The panel shows it.** The framebuffer read back over the console (`!fb`, 19 parts, 3.5 s at
  115200 baud), decoded, is the "Choose your PIN code" screen. On the screens with nothing
  shuffled, the board's framebuffer and the renderer's picture on the host are the same 384,000
  pixels: 0 differing on the screen after the PIN is set and on the key selection menu. On the
  first screen 386 of 384,000 differ (0.10 %), every one inside the keypad: the port shuffles the
  keypad from the clock at every boot.
- **The harness drives it.** `tools/run_stories.py --target serial`, every story from `!wipe` and
  a reboot: recorded suite 35 pass, 3 skipped, 0 fail; edge suite 57 pass, 2 skipped, 0 fail. Over
  both suites 97 stories, 92 pass, 5 skipped (each at its step that needs an SD card), 0 fail.
  Recounted by this session from the two logs in the pull request: 35, 0, 3 and 57, 0, 2. The same
  suites against the port's loopback on the host give the same numbers, and all 97 traces are
  identical to the loopback's.
- **Three faults only a board could show, fixed in its branch:** the UART driver dropped every
  line longer than its ring buffer (the first dump was a header, then 18 empty lines), the harness
  missed the first screen of a board that boots in 3 s, and a part of a line was taken for a line.
- **Left behind:** the board runs the port (image `3a15de53…`, 852,752 bytes); the legacy image is
  untouched at `ai-legion-small:/opt/bench/backups/specter-hil-3380443c.bin`; the seat is released;
  nothing runs. Branch `rust/board-on-hardware`, 11 commits over `main`; PR #25 open, not merged;
  issue #21 closed.

Not validated, in the lane's own words: a tap on the panel (the touch controller answered its ID,
no pointer event was produced), a photo of the panel, the refusal paths of the framebuffer read.

For the goal of the day: both firmwares have now run every story that does not need an SD card on
the real board, and each matched its reference trace for every one of them.

## 7. Review of PR #25, the parts I read

Read: the change to the shared console transport (`python/specter_harness/serial_board.py`), the
story tool's board gate (`tools/run_stories.py`), and the firmware's console writer
(`rust/board/firmware/src/main.rs`). Not read: the framebuffer coder (`frame.rs`, 447 lines), the
session and loopback changes, `tools/fb.py`.

No finding that should block the merge.

- `SerialBoard.wipe` takes its marker before `!wipe` goes out. That is the right fix, and it is
  safer for the legacy board too. One residual case, seen on neither board in 97 reboots each: a
  screen the board emits between the marker and the wipe taking effect would now be taken for the
  first screen. The wiping event's own sequence number would exclude it, if it ever shows.
- The reader loop catches `AttributeError` as well as `OSError` once a socket is closed. It works,
  but it would also swallow a real mistake in the line handler; catching it around the read alone
  would be narrower.
- With `--spec`, a run on the port is accepted when the board names a legacy commit with that
  prefix. That is "which spec it compiled", not "what is in flash": any two builds of the same
  spec pass as the same board. The lane flagged this itself; it is `IMP-042`.

## 8. A simulator that fails at start keeps its directory

Found while clearing up: 3,550 directories named `specter-sim-*` in `/tmp`, each the working
directory and virtual filesystem (`fs/`) of a legacy simulator that no longer ran. Removed by this
session: the 3,548 that had no live owner and were older than a quarter of an hour.

What it is not: a normal run is clean. One Robot run of the generated suite on `legacy_sim` leaves
0 directories (measured: 1 before, 1 after), and a session closed with `close()` removes its own.
The suites stop their devices (`Stop Device` appears 64 times for 61 starts).

What it is: the error path. `LegacySim.__init__` makes the directory (`legacy_sim.py:335`), starts
the simulator, and raises when it exits (`legacy_sim.py:380`, "legacy simulator exited with code
1") without removing it. Measured: one session started with `MICROPYPATH=:` leaves exactly one
directory. So every failed start costs one directory, with the files of the test wallet the
simulator was to hold. About 3,545 of the 3,548 were the frozen-bytecode runs of section 4 (32
runs of 61 tests and 27 of 59); the oldest few were from failed starts of other lanes on
2026-12-07. That is `IMP-046`.

Also stopped: one orphaned simulator, started 2026-12-07 16:13 CET by the spike's session from the
spike's worktree and running for eleven hours with no client; its scratch directory went with it.

## What is not proven

- Sections 1 to 5 ran on the host. Section 6 is the Rust lane's result, read from its report, its
  pictures and the logs in its pull request; this session sent nothing to a board tonight.
- The review of section 7 covers three of the pull request's code paths; the rest was not read.
- The classification in section 2 is by the project's rule and by the action names in the spec. That the
  19 QR settings transitions and the SD lines run on a board without their peripherals was read from the
  firmware's source, not tried: the board has had no card and no camera, and nobody has run those lines
  on the Discovery build with the QR menu reached.
- Not settled: whether the simulator can emulate a smartcard for the third family (`keystore/javacard_keystore.py`
  exists in the source; what it talks to in the Unix build was not read).

## How to re-run

The scripts and the logs of the night are kept in `evidence/` beside this report.

```
W=<a worktree of specte-rs at 9b4e8ad>; cd $W
CARGO_TARGET_DIR=/root/.cargo-target-<private> $W/tools/gate.sh      # section 1
$W/.venv/bin/python $W/tools/coverage.py --list                        # section 2
python3 evidence/scan_final.py <bip39 english wordlist> <a folder>...  # section 3: lone words next to the hint phrase
bash evidence/soak.sh "2026-12-08 04:40:00 UTC"; bash evidence/stories_soak.sh   # section 5 (scratch: /tmp/opencode/audit-soak)
```
