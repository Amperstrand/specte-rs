# The stories on the board, one line per story

What this is: every story of the two suites on the STM32F469 board of the bench, run by the project's harness through its `device.py` contract, with the trace of each story compared with the simulator's.

Where this stands in the brief's suggested order: it closes step 1 (the legacy firmware with its test console on the board) for every story instead of one, and adds what the owner asked for in between: an executor the harness can address as a target (`target=serial`), the identity of what is installed, and a factory-fresh reset per story. The brief's step 2, screenshots by camera and from the framebuffer, is not started.

Follow-up of 2026-12-08: finding 3 (the order of the wallet types, IMP-034) is resolved, and the comparison this report makes is on one compiler since `step2-compiler-parity.md`. The application builds its `OrderedDict` from a list of pairs (a change to the specter-diy tree, committed on a branch of the fork, not merged), the harness runs the simulator on the bytecode of the board's compiler by default (IMP-037), and on the board's next image every story that ran to its end on both had the trace of the simulator's. The five stories that end early on the board still do (finding 2, the SD card, IMP-035). The counts are in that report; this one keeps the state it describes.

## What ran

| | |
|---|---|
| Board | STM32F469 Discovery of the bench, seat `f469-specter-film`, console over the ST-LINK virtual port (115200 baud) |
| Firmware | the legacy application with the trace console (`hil/trace_board.py`), frozen into the image |
| Builds | **L `97431901`** (both suites, the tables below); I `10b1c884` (a first run of the recorded suite, Finding 2); J and K served one measurement each |
| Tool | `tools/run_stories.py` at `8a03192` (Amperstrand/specte-rs#16), target `serial`: `python/specter_harness/serial_board.py` |
| Reference | the simulator (`bin/micropython_unix`), the same suites with `--target legacy_sim` in a network namespace, same tool |
| Date | 2026-12-07, 17:17 to 19:58 CET for the tables; the first run of the recorded suite started at 16:53 |

Method: every story starts from `!wipe`, the firmware's own factory reset (about 20 s to the first screen); the tool sends nothing until the board's first snapshot after that reboot. Every step of the story is performed and checked against what the story expects, the two PIN entries of the boot included. A step waits long (up to 45 s) only while the screen shown does not satisfy its expectation. The seconds of a line are those of the story itself, from the PIN screen; the wipe before it takes about 20 s more. The tool prints one line per story and saves the story's trace; with `--against` it compares each trace with the simulator's trace of the same story. Before the first story the board's identity is compared with the image given (`--image`); on a mismatch nothing runs. In every run the board reported the image's own identity.

## Results

### Recorded suite, build L: 38 stories, 35 pass, 3 skipped, 0 fail, 0 not judged; 22 to 134 s per story, 39 s in the middle

| story | verdict | steps | seconds | against the simulator |
|---|---|---|---|---|
| crawl.001 | PASS | 9/9 | 44.8 | equal |
| crawl.002 | PASS | 11/11 | 50.3 | equal |
| crawl.003 | PASS | 9/9 | 44.8 | equal |
| crawl.004 | PASS | 8/8 | 41.8 | equal |
| crawl.005 | PASS | 6/6 | 29.8 | equal |
| crawl.006 | PASS | 8/8 | 42.8 | differs in 1 differences |
| crawl.007 | PASS | 8/8 | 39.8 | equal |
| crawl.008 | PASS | 9/9 | 42.8 | equal |
| crawl.009 | PASS | 8/8 | 133.5 | equal |
| crawl.011 | PASS | 8/8 | 41.3 | equal |
| crawl.012 | PASS | 4/4 | 24.8 | equal |
| crawl.013 | SKIP | 7/9 | 41.3 | stopped at step 8: needs an SD card |
| crawl.014 | PASS | 8/8 | 43.3 | equal |
| crawl.015 | PASS | 8/8 | 41.8 | equal |
| crawl.016 | PASS | 9/9 | 43.8 | equal |
| crawl.017 | PASS | 9/9 | 44.8 | equal |
| crawl.018 | PASS | 9/9 | 45.8 | equal |
| crawl.019 | SKIP | 7/9 | 42.3 | stopped at step 8: needs an SD card |
| crawl.020 | SKIP | 5/7 | 36.8 | stopped at step 6: needs an SD card |
| crawl.021 | PASS | 7/7 | 39.3 | equal |
| crawl.022 | PASS | 7/7 | 38.8 | equal |
| crawl.023 | PASS | 7/7 | 39.8 | equal |
| crawl.024 | PASS | 7/7 | 39.8 | equal |
| crawl.025 | PASS | 7/7 | 39.3 | equal |
| crawl.026 | PASS | 6/6 | 34.3 | equal |
| crawl.027 | PASS | 6/6 | 34.3 | equal |
| crawl.028 | PASS | 6/6 | 35.3 | equal |
| crawl.029 | PASS | 6/6 | 34.3 | equal |
| crawl.030 | PASS | 5/5 | 28.3 | equal |
| crawl.031 | PASS | 5/5 | 26.8 | equal |
| crawl.032 | PASS | 5/5 | 32.8 | equal |
| crawl.033 | PASS | 4/4 | 25.8 | equal |
| crawl.034 | PASS | 4/4 | 25.8 | equal |
| crawl.035 | PASS | 4/4 | 24.3 | equal |
| crawl.036 | PASS | 4/4 | 24.8 | equal |
| crawl.037 | PASS | 4/4 | 25.3 | equal |
| crawl.038 | PASS | 3/3 | 22.3 | equal |
| crawl.039 | PASS | 3/3 | 22.3 | equal |

Simulator, same suite, same tool: 38 of 38 pass, 2.7 to 98 s per story, 6 s in the middle.

### Edge suite (nightly tier), build L: 59 stories, 57 pass, 2 skipped, 0 fail, 0 not judged; 25 to 92 s per story, 35 s in the middle

| story | verdict | steps | seconds | against the simulator |
|---|---|---|---|---|
| edge.001 | PASS | 4/4 | 24.8 | equal |
| edge.002 | PASS | 7/7 | 32.8 | equal |
| edge.003 | PASS | 8/8 | 92.0 | equal |
| edge.004 | PASS | 9/9 | 46.8 | equal |
| edge.005 | PASS | 7/7 | 39.3 | equal |
| edge.006 | PASS | 6/6 | 35.3 | equal |
| edge.007 | SKIP | 5/8 | 35.8 | stopped at step 6: needs an SD card |
| edge.008 | PASS | 6/6 | 36.3 | equal |
| edge.009 | PASS | 4/4 | 28.5 | equal |
| edge.010 | PASS | 5/5 | 29.5 | equal |
| edge.011 | PASS | 5/5 | 28.8 | equal |
| edge.012 | PASS | 5/5 | 32.5 | equal |
| edge.013 | PASS | 4/4 | 24.8 | equal |
| edge.014 | PASS | 5/5 | 28.3 | equal |
| edge.015 | PASS | 4/4 | 25.3 | equal |
| edge.016 | PASS | 6/6 | 30.8 | equal |
| edge.017 | PASS | 6/6 | 30.3 | equal |
| edge.018 | PASS | 5/5 | 27.3 | equal |
| edge.019 | PASS | 5/5 | 27.3 | equal |
| edge.020 | PASS | 5/5 | 27.3 | equal |
| edge.021 | PASS | 9/9 | 45.3 | equal |
| edge.022 | PASS | 6/6 | 34.8 | equal |
| edge.023 | PASS | 5/5 | 32.3 | equal |
| edge.024 | PASS | 5/5 | 31.8 | equal |
| edge.025 | PASS | 8/8 | 42.3 | equal |
| edge.026 | PASS | 8/8 | 41.8 | equal |
| edge.027 | PASS | 8/8 | 41.8 | equal |
| edge.028 | PASS | 8/8 | 42.8 | equal |
| edge.029 | PASS | 7/7 | 38.8 | equal |
| edge.030 | PASS | 6/6 | 38.5 | equal |
| edge.031 | PASS | 6/6 | 30.3 | equal |
| edge.032 | PASS | 6/6 | 30.8 | equal |
| edge.033 | PASS | 6/6 | 29.8 | equal |
| edge.034 | PASS | 7/7 | 38.8 | equal |
| edge.035 | PASS | 7/7 | 39.8 | equal |
| edge.036 | SKIP | 5/7 | 33.8 | stopped at step 6: needs an SD card |
| edge.037 | PASS | 10/10 | 47.8 | equal |
| edge.039 | PASS | 9/9 | 45.8 | equal |
| edge.040 | PASS | 6/6 | 34.8 | equal |
| edge.041 | PASS | 6/6 | 33.8 | equal |
| edge.042 | PASS | 6/6 | 34.3 | equal |
| edge.043 | PASS | 6/6 | 34.8 | equal |
| edge.044 | PASS | 6/6 | 34.3 | equal |
| edge.045 | PASS | 6/6 | 35.8 | equal |
| edge.046 | PASS | 6/6 | 34.8 | equal |
| edge.047 | PASS | 6/6 | 34.3 | equal |
| edge.048 | PASS | 7/7 | 36.8 | equal |
| edge.049 | PASS | 6/6 | 34.8 | equal |
| edge.050 | PASS | 7/7 | 38.8 | equal |
| edge.051 | PASS | 7/7 | 37.8 | equal |
| edge.052 | PASS | 7/7 | 38.8 | equal |
| edge.053 | PASS | 7/7 | 38.3 | equal |
| edge.054 | PASS | 7/7 | 37.3 | equal |
| edge.055 | PASS | 7/7 | 36.8 | equal |
| edge.056 | PASS | 8/8 | 41.8 | equal |
| edge.057 | PASS | 8/8 | 42.3 | equal |
| edge.058 | PASS | 7/7 | 37.8 | equal |
| edge.059 | PASS | 8/8 | 42.3 | equal |
| edge.060 | PASS | 7/7 | 36.3 | equal |

Simulator, same suite, same tool: 59 of 59 pass, 3.5 to 97 s per story, 6 s in the middle.

### What the verdicts mean

- **PASS**: every step did what the story expects.
- **SKIP**: the story stopped at its first step that needs something the board reports as absent. The board reports no SD card (`!status` → `sd: false`); the steps before passed. A skip is not a pass and not a fail: the story was not judged to its end on this bench.
- **FAIL**: a step did not do what the story expects. Neither suite has one.

## The traces, board against simulator

- recorded suite: 34 equal to the simulator's trace, 1 with differences, 3 not compared (skipped).
- edge suite: 57 equal to the simulator's trace, 0 with differences, 2 not compared (skipped).

Every difference among the passing stories:

- `crawl.006` (PASS): `step 14: buttons: baseline ['Native Segwit', 'Nested Segwit', 'Legacy', 'Taproot', '\uf053 Back'] != device ['Native Segwit', 'Legacy', 'Taproot', 'Nested Segwit', '\uf053 Back']`

The traces hold the widget tree of every screen with class, text and buttons; the geometry (position and size of every widget) was compared for one story only (`crawl.006`, Finding 3).

## Findings on the way

1. **After a wallet is created the heap of the board has no run of 3 KiB left** (IMP-033). The first attempt at the first recorded story stopped at 2 of 9 steps: after "Done" on the recovery-phrase screen the console could not serialise the menu's snapshot (`memory allocation failed, allocating 2792 bytes`, `gc_mem_free` 32080, three times with 2792, 3016 and 2916 bytes) and had swallowed the error. The console now writes its records piece by piece, and a failed write is reported. The exposure of the application itself is not measured.

2. **The board of the bench has no SD card** (IMP-035). The application asks for one itself: the wallet menu's "Save to SD card" gets its action only if a card is present (`src/apps/wallets/wallet.py:75`), which is why `crawl.013` refused the click ("button has no action"); the BIP-85 screen always tries the save and ended on "Error!" (`crawl.019`, `crawl.020`). On build I, before the skip rule, these three counted as failures (38 stories: 35 pass, 2 fail, 1 not judged). `!status` now reports `sd`, and the tool skips a story at its first step that needs the card: 5 lines of the two suites.

3. **The order of the wallet types differs between the board and the simulator** (IMP-034). On "Select wallet type to create" the same five positions carry other labels: board Native Segwit, Legacy, Taproot, Nested Segwit; simulator Native Segwit, Nested Segwit, Legacy, Taproot (y = 105, then 235, 320, 405 on both). The application builds an `OrderedDict` from a dict literal and iterates it (`src/apps/xpubs/xpubs.py:314–348`); in the simulator's interpreter that keeps the literal's order, in the board's it iterates in hash order. Both interpreters report 1.12.0 and are not the same code: the simulator is not the board where dict order matters.

4. **The line to the board is not reliable during the first seconds after a reset.** Measured with marked lines (probe logs of 17:40 and 17:42 CET): the line sent at the reset itself is lost without an answer; of four lines sent between the console banner (0.9 s after reset) and the first snapshot (5.8 s), one (3.5 s after reset) arrives without everything after its first byte, its neighbours whole; at ten lines per second, three lines within half a second lose their tails. The cause is not found; nothing in the application re-initialises that port again after the console does. The rule for any executor stands and is sharper now: send nothing between a reset and the first snapshot.

5. **After a flash, NUL bytes sit in front of the first command.** Three times the first `!status` 14 s after a flash and a reset was answered `bad command: list index out of range`. The board's own report of the line (build K): `b'\x00\x00\x00!status'`. The console now strips NUL bytes with the whitespace; with build L the same flow answers with a normal status.

6. **The way back from the QR scanner passes two screens on the board.** `edge.010` (import by QR code, then Cancel) returns through the import menu to the main menu; the simulator makes the second transition within the tool's quiet window, the board needs longer. The tool judged at the first screen (FAIL 4/5); with the corrected loop the story passes (5/5, 29.5 s, two screens after the click, trace equal to the simulator's).

7. **One reboot of the board that nobody requested** (build G, between 16:18 and 16:41 CET, after a failed story). Not seen again in more than 150 wipes and reboots on the builds since. Open under IMP-033.

8. **Three lines were skipped that need no card** (`crawl.037`, `edge.014`, `edge.024`). The skip rule of the first version matched the label "Open SD card file"; those stories end on "Host error", with or without a card. The rule now matches the steps that write only; the three lines were run again and pass (4/4, 5/5, 5/5, traces equal to the simulator's). The lines in the tables come from that second run where the first skipped them.

9. **Free heap on the board goes down with every status reply** until something collects: 26288, 24352, 22416 bytes after three `!status` two seconds apart (build K, PIN screen); 544 bytes per reply on build G, 1936 on build K. Whether any of it is a leak is not measured (IMP-033).

## What is not proven

- The card stories: `crawl.013`, `crawl.019`, `crawl.020`, `edge.007`, `edge.036` are not judged to their end on this bench. The card is also state that `!wipe` does not reset: files a story leaves on it stay for the next one.
- What the display shows. The traces compare the widget tree and its text, not pixels (the brief's step 2).
- The memory of the board over a long run: every story starts from a wipe; no session was kept longer than one story (134 s).
- The geometry of the screens: compared for one story only.
- USB host stories: the recorded suites have none; the board has no host on its USB port in this rig.
- The heap of the board under the application's own allocations (Finding 1 is about the console's).

## Corrections to earlier records (2026-12-07)

- `step1-report.md`, Finding 4, "a command sent in the first seconds is lost": Finding 4 here refines it. It is not the whole window between banner and first snapshot that loses commands; lines in flight are lost at instants within it, the first byte surviving. The rule (send nothing before the first snapshot) is unchanged.
- The reply `bad command: list index out of range`, noted at 16:18 and 17:38 CET as unexplained, is explained by Finding 5.
- The first run of the recorded suite (build I) counted the card stories as failures. They are skipped (Finding 2); the tool's exit code no longer counts a skip as a failure.
- Two mistakes in the tool's step loop, found with the edge suite: the screen shown before a step was never advanced (the verdicts were not affected, the long wait had become the rule), and a step was judged as soon as one new screen had appeared even when it did not satisfy the expectation (Finding 6). Both are corrected in `2a79436`.

## For the port

- Where the legacy application relies on the order of a dict, the board and the simulator disagree (Finding 3). The port needs a defined order for the wallet types; the board is the product, the application fix is the owner's decision.
- The device runs with about 32 KiB free after a wallet is created and no run of 3 KiB (Finding 1). The Rust model has no such limit; the hardware run is where this class shows.
- A serial executor for the board must wait for the first snapshot after any reset (Finding 4) and must not trust the first bytes after a flash (Finding 5); a step may need more than one screen to arrive (Finding 6).

## Next

- The brief's step 2: screenshots from the framebuffer through the console and from the S20 camera, compared with what the simulator draws.
- An SD card in the board (owner, physical), then the 5 card lines again (IMP-035).
- IMP-033: the largest free block on the board, and the application's own exposure.
- IMP-034: the board's own iteration order of an `OrderedDict` built from a literal, printed rather than inferred; the other places where the application relies on dict order.

## How to run

```
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy tools/netns-exec .venv/bin/python tools/run_stories.py \
    --target legacy_sim --suite recorded --out build/stories-sim
SPECTER_BOARD_CONSOLE='rfc2217://<bench-host>:<port>?ign_set_control' .venv/bin/python tools/run_stories.py \
    --target serial --suite recorded --image <specter-diy.bin> --against build/stories-sim/traces
```
