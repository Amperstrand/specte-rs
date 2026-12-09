# The simulator without a card, the wallet-type menu in the models, and the numbers for two defaults

What this is: three things that follow the compiler-parity report (`step2-compiler-parity.md`). First, the legacy simulator can run without a card, as the bench board does; without one its traces are the board's for all 97 stories of the two suites, and the one screenshot pair that differed for the card is identical (IMP-035). Second, the spec model and the Rust model list the wallet-type menu as the firmware does, the type recommended for the key first, with 4 new stories that list the whole menu for a Taproot, a Nested Segwit, a Legacy and a Multisig key; the 4 pass on the simulator, on board S and in both models. Third, the numbers for two decisions that are the owner's: whether the simulator reports what `boot.py` gives the device, and whether it runs without a card, by default. Each knob was run alone and both together on the 46 captures of six stories: 17 identical without a knob, 18 without a card, 21 with `boot.py`, 22 with both.

A finding of the bench came in between (section 7): `st-flash erase` prints `Mass erase completed successfully` and erases the first megabyte of the board's two. A smaller image written over the Rust port's with that step leaves the upper part of the old one in place. The Rust image was written back and read back before the seat was released.

Where this stands: the board with build S agreed with the fixed simulator on 92 of the 97 stories; the other 5 end earlier on the board because it has no card, and the simulator, which had one, ran them to the end. In the models the menu had a placeholder button for the recommended type and listed all four types for every key; no story walked a key other than the single Native Segwit one, so nothing failed. The knobs of the simulator are opt-in: the gate and the nightly suites run as before.

## What ran

| | |
|---|---|
| Simulator | `micropython_unix` `5c9701c2` of the worktree `hil-spike/trace-console` at `df34917` with the wallet-type patch, built 2026-12-08 06:32, the fixed simulator of the parity report; without a card (`SPECTER_LEGACY_SD=absent`), and for the screenshots with `SPECTER_LEGACY_BOOT=<boot.py of the device>` as well |
| Traces | the recorded suite (38 stories) and the edge suite (59 stories) through `tools/run_stories.py`, the simulator without a card, every story from a fresh device; the board's own results and traces are those of board S in the parity report (`board-fixed-*.summary.json`, `build/stories-serial-s/traces`) |
| Screenshots | the six stories and 46 captures of the framebuffer report, the simulator in three more configurations (no card; `boot.py`; both), each compared with the captures of board S by `pairs_compare.py` (the two single knobs in `pairs-matrix.log`, both together in `run-sim-fidelity.log`); the fourth configuration (no knob) is the comparison of the parity report |
| Models | the spec interpreter (`tools/validate_spec.py`, Robot `spec`), the Rust model (`cargo test`, Robot `rust_sim` with the simulator built in this lane's cargo target directory) and the legacy simulator (Robot `legacy_sim`) on all generated suites, 65 tests each |
| Board | build S `86e36c1b` (firmware digest `72dd2c0974be2709b18af1f0fef8971c1fed89c9b8eb3c92597e29fe87989e0d`) on the STM32F469 Discovery of the bench, seat `f469-specter-film`, the 4 stories through `tools/run_stories.py --target serial`, the identity checked against the image; the seat was acquired for this run and released after the board got back the image it carried before (section 7) |
| Gate | the steps of `tools/gate.sh` that a change to the spec, the model or the stories touches, run by hand (`gate_steps.sh`, one `gate-<step>.txt` per step); the gate itself is the coordinator's |
| Date | 2026-12-08, CET: simulator without a card for the traces, 17:58 to 18:11; screenshots with both knobs, 18:20, with one knob at a time, 18:33 to 18:38; models and gate steps, 18:58 to 19:02; board, 18:46 to 18:53 |

## 1. The simulator without a card (IMP-035)

1. `SPECTER_LEGACY_SD` is read by the launcher when it starts (`_mirror_card` in `tools/legacy_sim/trace_sim.py`). `present`, the default, changes nothing. `absent` puts a card object that is never present in place of the simulator's (`platform.sdcard._sd = _NoCard()`: `present()` is false and `power()` does nothing, what `pyb.SDCard()` is on a board with no card inserted) before the application starts. The application sees what that board sees, as `is_present()` asks that object: its SD card entries get no action, and the code that needs a card raises as it does on the board (`SD card is not inserted`, `SD card is not present`).
2. A value other than `present` or `absent` stops the simulator, and the reason reaches the caller (`smoke-card.txt`: `SPECTER_LEGACY_SD must be present or absent, not 'none'`). A raised `SystemExit` would not: the unix port leaves no message for it, which the first form of the knob learned the hard way.
3. The launcher's identity answer carries `sd`; `LegacySim.identity()` keeps it under `sd`; `tools/run_stories.py` prints `; no SD card` in the simulator's line, then `simulator: no SD card; a story stops as skipped at its first step that needs one`, and ends a story as skipped before its first step that needs a card. That is the rule the board run already had; the reason now reads `needs an SD card; the target reports none` for both targets.
4. `README.md` says what the knob does.
5. The change is outside the parts `gen_trace_board.py` copies into the board's console: the generated module differs from the module of build S in two header lines only, the commit and the digest of `trace_sim.py` (`gen-check.txt`).

## 2. Without a card, the simulator's traces are the board's

| Suite | Simulator, no card | Board S | Skipped at (step) | Traces |
|---|---|---|---|---|
| recorded (38) | 35 pass, 3 skip | 35 pass, 3 skip | `crawl.013` step 8, `crawl.019` step 8, `crawl.020` step 6 | 38 equal |
| edges (59) | 57 pass, 2 skip | 57 pass, 2 skip | `edge.007` step 6, `edge.036` step 6 | 59 equal |
| both (97) | 92 pass, 5 skip | 92 pass, 5 skip | | 97 equal |

The five stories that save to the card end at the same step on both targets, and their traces are equal up to there (`trace_compare.py` over the two trace directories: 97 equal, 0 differ, 0 shorter on one side; `compare-nocard-vs-board-s.json`). With a card the simulator ran these five to the end and the board did not: 92 equal, 5 shorter on the board. The simulator's line of a story now says `trace = serial` for all 92 that pass.

## 3. Screenshots: the two knobs, one at a time and together

| Configuration of the simulator | Identical captures of the 46 | Captures the knobs add |
|---|---|---|
| neither knob (the comparison of the parity report) | 17 | — |
| `SPECTER_LEGACY_SD=absent` | 18 | `crawl.001.09.step.Menu` (1) |
| `SPECTER_LEGACY_BOOT=<boot.py of the device>` | 21 | `crawl.033.04.step.Menu`, `edge.018.04.step.Menu`, `edge.018.05.step.Menu`, `edge.018.06.step.Menu` (4) |
| both | 22 | the 5 above |

The two knobs do not overlap: the pair that the card makes identical is the Export wallet menu of `crawl.001` (8.010 % before), the four that `boot.py` makes identical are the settings menus of `crawl.033` and `edge.018` (0.340 % before each), where only the version line under the title differed. With both, 24 of the 46 captures still differ, all by nature: PIN screens (12), recovery phrase screens (4), wallet screens (4), the QR code (1), master public key screens (2), the About screen (1). Three side-by-sides are in `screens/`: the export menu and the Communication settings menu, now identical, and the About screen, which stays different (2.211 %, section 4).

## 4. The About screen: three lines whose values are the hardware's

The alert's text is in the layout traces: board S's in the parity report, the simulator's with both knobs in `traces/crawl.033.simulator-fidelity.layout.json` (`about-fidelity-run.txt`). Split into its sections, board S and the simulator differ in 3 of them; without `boot.py` they differ in 5, the version and the build type added.

| Section | Board S | Simulator |
|---|---|---|
| Firmware mode | Open | Simulator |
| Read protection | Disabled | Not applicable |
| Write protection | Enabled | Not applicable |

`src/platform.py` answers these three from the hardware: `get_firmware_boot_mode()` reads the vector table's address and returns `simulator` on the simulator, `get_flash_read_protection_status()` and `get_flash_write_protection_status()` read the option control registers and return `not applicable` on the simulator. They are facts of the board, not of its build; `boot.py` does not carry them. The parity report called them "three lines that only the device has": the simulator has the lines, with its own values.

A second thing the board says is not a fact: "Write protection: Enabled". The option control registers of the board, read with openocd (`option-bytes.txt`), are OPTCR `0x0FFFAAED` and OPTCR1 `0x0FFF0000`: no sector is write-protected, every protection bit is 1. `get_flash_write_protection_status()` (`src/platform.py:221`) answers `disabled` only when sixteen bits of each register are all one; the sixteen it takes from OPTCR include the four reserved bits above the twelve protection bits, which read as zero, and the sixteen it takes from OPTCR1 are its reserved lower half. It reports `enabled` on a board without any protection.

## 5. The wallet-type menu in the models, with 4 stories

**Before.** The model's menu `xpubs.create_wallet` had one button for the recommended type, `{{recommended script}}`, and the four types below it, for every key. With the model at `1446797` (the commit before this change) and the new stories, `validate_spec.py` fails 4 stories of 124 (`model-at-head.validate_spec.txt`), and the Rust simulator of the shared cargo target, which does not have the change, fails 4 of the 4, each with `['{{recommended script}}', 'Native Segwit', 'Nested Segwit', 'Legacy', 'Taproot', 'Back']` for the whole menu (`wallet-types.rust_sim-before.txt`). Nothing failed before because no story walked a key other than the recorded Native Segwit one.

**The change.** The rule of the application (`create_wallet`, `src/apps/xpubs/xpubs.py:311`): the type the key's derivation recommends comes first, under a "Recommended" title, the other three follow under "Other", in the order of the source; a derivation with no recommendation gets the four without titles.

1. `spec/flows/keys.json`: the four transitions into `xpub.show` set `xpubs.recommended: "$recommended type"` next to the derivation.
2. `python/specter_harness/spec.py` and `rust/model/src/lib.rs`: `recommended_type(derivation)` returns `ypub` for a path that starts with `49h` and `zpub` for one that starts with `84h` (the rule of `detect_version` in embit for hardened purposes), else `taproot` when the path holds `/86h/` and `legacy` when it holds `/44h/` (the rule of `create_wallet`), else nothing; `typed_path(keys)` builds the derivation from the keys typed on the custom derivation screen as the screen's keyboard does (a digit is added; `h` after a digit adds `h/`; `/` after a digit or an `h` is added; the path starts with `m/`). Both interpreters answer the token `$recommended type` and build `"m/$text"` with it.
3. `spec/menus.json`, `xpubs.create_wallet`: two sections, shown when a recommendation exists, with the four items gated on `xpubs.recommended` (`== 'ypub'`, `== 'zpub'`, `== 'taproot'`, `== 'legacy'` under Recommended; the `!=` forms under Other, in the order of the source).
4. `tools/compile_spec.py` is not changed; `rust/model/spec.json` is its output again (108 states, 272 transitions, 124 stories).

**The stories** (`spec/stories/wallet_types_v1.json`, hand-written; every step before the menu is a recorded story's, the menu itself is listed whole with `buttons_exact`). `traces/` holds the last screen of each on each target:

| Story | The key | The menu, whole (`buttons_exact`) | `legacy_sim` | `spec` | `rust_sim` | Board S |
|---|---|---|---|---|---|---|
| `wallet_type.taproot_recommended` | "Show more keys", then `m/86h/1h/0h` | Taproot, Native Segwit, Nested Segwit, Legacy, Back | PASS | PASS | PASS | PASS |
| `wallet_type.nested_segwit_recommended` | "Show more keys", then `m/49h/1h/0h` | Nested Segwit, Native Segwit, Legacy, Taproot, Back | PASS | PASS | PASS | PASS |
| `wallet_type.legacy_custom_derivation` | `44h1h0h` typed on the keyboard of the custom derivation screen | Legacy, Native Segwit, Nested Segwit, Taproot, Back | PASS | PASS | PASS | PASS |
| `wallet_type.multisig_no_recommendation` | "Multisig": the path the application gives it (`src/apps/xpubs/xpubs.py:38`), `m/48h/1h/0h/2h` on regtest | Native Segwit, Nested Segwit, Legacy, Taproot, Back | PASS | PASS | PASS | PASS on the second run |

**After.** `validate_spec.py`: integrity errors 0, stories failed 0 of 124. Robot on the generated suites: `spec` 65 tests, 65 passed, 0 failed, `rust_sim` 65 tests, 65 passed, 0 failed, `legacy_sim` 65 tests, 65 passed, 0 failed. Board S: 3 of the 4 in the first run, the fourth in its second, each passing story with `trace = legacy_sim`. The Rust simulator of the shared cargo target, which does not have the change, still fails the 4 stories: the tests tell the two models apart.

## 6. The gate's steps by hand

| Step | Exit status | What it said |
|---|---|---|
| `compile_spec.py --check` | 0 | rust/model/spec.json up to date |
| `gen_robot.py --check` | 0 | no output |
| `port_map.py --check` | 0 | port map: 91/148 rows done |
| `coverage.py` | 0 | host commands: 8/18 exercised (18 simulator-testable) |
| `validate_spec.py` | 0 | integrity errors: 0, stories failed: 0/124 |
| Robot, `spec` | 0 | 65 tests, 65 passed, 0 failed |
| `cargo test` | 0 | ok. 13 passed; 0 failed; ok. 1 passed; 0 failed; ok. 1 passed; 0 failed; ok. 0 passed; 0 failed |
| `cargo build -p specte-sim` | 0 | built, exit status 0; 6 warnings in its output, none on a line of this change |
| Robot, `rust_sim` | 0 | 65 tests, 65 passed, 0 failed |
| Robot, `legacy_sim` | 0 | 65 tests, 65 passed, 0 failed |
| `gen_port_map.py --check` | 0 | rows by status: {'done': 91, 'no test': 56, 'no ui element': 1} |

`gen_port_map.py --check` came first and exited 1 (`gen_port_map-before.txt`): `port/map.json is not what the evidence gives`. It passed after `tools/gen_port_map.py` had written `port/map.json` again from the three Robot outputs of this run: the new stories prove rows of the map, and the map is generated output, never hand-written. The map written this way counts 124 stories, 65 of them proven on every executor, and carries `gate_run: unknown`: only the gate itself puts a time there. `port/map.json` is part of this change for that reason; the coordinator's next gate run writes it again from its own outputs.

Read the `cargo test` row right: at `31e926c` the Rust model's story test did not read `buttons_exact` (IMP-016, as the body of #13 says), so its pass did not judge the menu step of the 4 stories. The merge of `main` on 2026-12-09 brought the rule that a step fails when nothing reads one of its expectations, and `cargo test` failed on the 4 stories; the test reads the key as the harness does since `2b61bef` (`merge-main-2026-12-09.md`).

## 7. The bench: what `st-flash erase` leaves, and the board as it was found

The seat was refused while another lane held it, and free when this lane asked again at 18:34 (`bench.txt`; the refusal itself is not in the file). The whole flash was read before anything was written (`/opt/bench/backups/f469-specte-rs-rust-port-2026-12-08-1835.bin`, 2 MiB, sha256 `8187d28b…`): 2,090,244 bytes of content up to 0x081fe504, in every one of the 24 sectors of the board (`flash-readback.txt`, `flash_sectors.py`). The image is the Rust port's: the board answered with its identity once the image was written back (version 0.1.0, renderer `embedded-graphics`; `restore.txt`), and `specte-before-20261208-162003.bin`, `specte-before-20261208-164315.bin`, `specte-before-20261208-171832.bin`, `specte-before-20261208-175851.bin` of the 12 `specte-before-<time>.bin` backups taken on the board that day between 12:11 and 18:04 hold the same bytes (`bench-backups.txt`, `bench-backups-sha256.txt`).

1. `flash.sh` ran as before (`st-flash erase`, then `st-flash write` of build S). The board booted build S, but its identity gave firmware `98873fe0c9ea0883353b692e2accbbed6ccbaa3efbdec0ae350315e65a9af03e` with `tail_end` `0x081fe504`, not the `72dd2c0974be2709b18af1f0fef8971c1fed89c9b8eb3c92597e29fe87989e0d` and `0x0817274d` of the morning. A readback told why (`flash-readback.txt`): 4,390 bytes inside the image's range differ from the image, all in the flash file system (0x08008000 to 0x08020000), which the firmware digest leaves out (`unit2-identity.md`): 0x08008000 to 0x0800de70; and 506 blocks above the image are not erased, 505 of them equal to the backup's.
2. The option bytes show no write protection (section 4). Measured once the Rust image was restored and verified (`erase-experiment.txt`): `st-flash erase` (stlink 1.8.0, the exact command of `flash.sh`) prints `Mass erase completed successfully` and erases sectors 0 to 11, the first megabyte of the 24; sectors 12 to 23 keep every block they had. The sources say the same (`erase-source.txt`): `stlink_erase_flash_mass()` starts the mass erase in bank 1, and in bank 2 only for an STM32F1 XL or an H7 with two banks; the two megabytes of the F469 are two banks, each of 4 × 16, 1 × 64 and 7 × 128 KiB.
3. So the board got a real mass erase (openocd, `stm32f4x mass_erase 0`) and build S written and verified by openocd: identity `72dd2c0974be2709b18af1f0fef8971c1fed89c9b8eb3c92597e29fe87989e0d`, `tail_end` `0x0817274d`, the morning's. After the stories, the backup was written back and read back before the reset: sha256 `8187d28b…`, that of the backup. The erase measurement followed on the restored board, and the image was written back again the same way, verified and read back: `8187d28b…`. The board then answered with the Rust image's identity (`restore.txt`), and the seat was released.
4. The readback of 2026-12-08 06:35 (`f469-specte-rs-rust-port-2026-12-08.bin`, sha256 `dd1a812a…`), taken before build S was flashed the first time, shows the gap once more (`leftover.txt`): a Rust image with content in 0x08000000..0x080d0400, and behind it the bytes of build R (`specter-hil-3380443c.bin`, flashed 2026-12-07 22:44), equal to that image from 0x080e0000 up, 599,892 bytes. Sector 11 starts at 0x080e0000, the first sector the Rust image does not span: that flash, some time between 2026-12-07 22:44 and 2026-12-08 06:35, erased the sectors its image spans and nothing behind them. That is what `st-flash write` does: `stlink_write_flash()` erases the section it is about to write, page by page, and nothing more (`erase-source.txt`). Which lane flashed it is not in the backup. The 20 images of this lane's earlier steps are between 1,510,796 and 1,517,396 bytes (`bench-backups.txt`), so above an image there was never more than the end of the image before it.
5. `flash.sh` now erases with openocd and verifies what it writes. A lane that flashes a smaller image over the Rust port's, or over anything that uses the second megabyte, finds the old bytes still there.

## What this does not prove

- The 24 captures that differ by nature (section 3): secrets the device draws, the QR code, the three lines of the hardware.
- The 4 stories cover four keys: `m/86h/1h/0h`, `m/49h/1h/0h`, `m/44h/1h/0h` typed on the custom derivation screen, `m/48h/1h/0h/2h`, the path the application gives a Multisig key (`src/apps/xpubs/xpubs.py:38`). A derivation that starts with `84h` is the recorded `crawl.006`; a path such as `m/86h/0h` on mainnet, or `m/49h/0h`, is covered by the rule's text, not by a story. The multisig story passed on the board in its second run only: in the first, `st-info --probe` of this lane hit the same ST-LINK during the story, the device came back at its PIN screen, and the story lost its third step (`board-wallet-types.log`, `board-wallet-types-multisig.log`).
- The knobs change what the simulator reports and has, not what the board is: the board still has no card, and the version it shows is the one its `boot.py` injects.
- The Rust model's menu was compared as a list of buttons in Robot traces, not as pixels.
- Which lane flashed the Rust image of the morning's readback over build R (section 7) is not in the backup: it tells what was on the board, not who put it there.

## Decisions for the owner

1. **`SPECTER_LEGACY_BOOT` by default.** With it, 21 of the 46 captures are identical instead of 17; without it the simulator's settings menus say version `unknown`, the board's `1.10.5`. It changes no verdict of any story: the traces' normalizer leaves the version line out, and the six stories passed with the knob. What it costs: the oracle would take three facts (version, bootloader lock, build type) from a file of the tree instead of reporting its own; the knob reads that file from wherever `SPECTER_LEGACY_BOOT` points, so a default would be `<legacy root>/boot/main/boot.py`.
2. **`SPECTER_LEGACY_SD=absent` by default.** With it the simulator's traces are the board's for 97 of 97 stories instead of 92, and 18 of the 46 captures are identical instead of 17. What it costs: three stories of the gate's recorded suite (`crawl.013`, `crawl.019`, `crawl.020`) save to the card. `tools/run_stories.py` ends them as skipped, as on the board; the Robot keyword has no such rule, so the gate would count them as failed until it gets one. Until then the default stays `present`, and the number for the board comparison is had with the knob.
3. **The three lines of the About screen** (section 4) are the hardware's; the simulator would have to claim hardware facts to show the board's values. No knob is proposed: a comparison of the two targets masks them, or accepts the one capture.
4. **The erase before a flash on the bench board** (section 7) is the owner's call for the lanes that share it: `st-flash erase` erases one megabyte of two, and `st-flash write` only the sectors its image spans. The `st-flash … write` of `ccid-firmware-rs/tests/hardware/labgrid/stm32_flash.py` has no erase step.

## For the port

- The wallet-type menu follows the rule of `create_wallet`: the recommended type first, the other three in the order of the source (Native Segwit, Nested Segwit, Legacy, Taproot), no titles for a key without a recommendation. The Rust model has the rule (`recommended_type`), so `rust_sim` shows the four menus of the stories; the Slint window has not been compared with them.
- "Write protection" as the firmware reports it is `Enabled` on a board without protection (section 4). The port has to decide whether it reports the firmware's sentence or the fact.

## Rollout

- For the owner's word at merge: `spec/menus.json`, `spec/flows/keys.json`, `spec/stories/wallet_types_v1.json` (a new catalogue), `rust/model/src/lib.rs` and `rust/model/spec.json`, `rust/model/tests/stories.rs` (since `2b61bef`: the story test reads `buttons_exact`), `tests/robot/generated/wallet_types_v1.robot`, `port/map.json` (written again from this run's Robot outputs, with `gate_run: unknown`). The harness knobs (`SPECTER_LEGACY_SD`), the skip sentence of `tools/run_stories.py` and `README.md` are this lane's.
- Nothing changes for the gate: both knobs are opt-in, and the gate's commands are the same.
- `rust/model/src/lib.rs` is edited by the model lanes too (`specte-rs-model-lock`, `specte-rs-wallet-core`, `specte-rs-wallet-stack`); the coordinator merges.
- The default root's simulator is still the one without the patch (`step2-compiler-parity.md`, Rollout): the gate's `legacy_sim` step passes with `SPECTER_LEGACY_ROOT` set to this lane's worktree and refuses the default root's binary, as before. Measured once more on the merged tree (`merge-main-2026-12-09.md`): the suite of the 4 stories ends with its 4 tests failed in their setup.

## Corrections to earlier records (2026-12-08)

- `step2-compiler-parity.md`, section 4: "with `boot.py` mirrored it still differs in three lines that only the device has". The simulator has the three lines; they differ in value (section 4).
- `step2-compiler-parity.md`, "What this does not prove": "the card is always present". It is by default; `SPECTER_LEGACY_SD=absent` takes it out (section 1).
- `step2-compiler-parity-evidence/wallet_type_cases.py`: "No story walks the custom derivation screen through to the menu". `wallet_type.legacy_custom_derivation` does.
- The header of this lane's `flash.sh` called its sequence proven. Its erase step erases one megabyte of the two (section 7).
- This lane's session notes first counted the board's sectors as 20 and named 12 to 19 as the ones `st-flash erase` leaves. The board has 24; it leaves 12 to 23. The addresses given were right.

## Next

1. The owner's word on the two defaults and on the erase before a flash (above), and on the 4 stories, the model change and the story test at merge.
2. A skip rule for the Robot keyword when a story's first step that needs a card is reached and the target reports none, if the card is to be absent by default.
3. The Rust port's image runs to 0x081fe504, the second megabyte included. Three ways of flashing treat it differently: `st-flash write` only the sectors its image spans (section 7), `st-flash erase` the first megabyte, and a whole-flash erase (`openocd`, `stm32f4x mass_erase 0`) the board's content too. Every flash over that image needs a whole-flash read first and a write back after, or a word from the lane behind `specte-rs`.
4. Upstream PR for the `OrderedDict` patch: draft shown, awaits approval (unchanged).

## How to run

From the worktree of the lane (`SPECTER_LEGACY_ROOT` pointing at the tree that holds the board's simulator):

```
# the two suites without a card, against the board's traces
SPECTER_LEGACY_SD=absent SPECTER_LEGACY_ROOT=<worktree> bash suites.sh stories-sim-frozen-fixed-nocard build/stories-serial-s/traces
# the card knob: with a card, without one, a value it refuses
bash smoke_card.sh
# the screenshots, one knob at a time and both, against the captures of board S
bash pairs_matrix.sh            # a copy from the scratch of the lane; pairs_run.py and pairs_compare.py are in the framebuffer evidence
# the gate's steps by hand, one file per step
bash gate_steps.sh
# the layout trace of the About screen with both knobs (traces/crawl.033.simulator-fidelity.layout.json is its crawl.033.legacy_sim.layout.json)
SPECTER_LEGACY_SD=absent SPECTER_LEGACY_BOOT=<legacy root>/boot/main/boot.py SPECTER_LEGACY_ROOT=<worktree> tools/netns-exec \
  .venv/bin/python tools/run_stories.py --target legacy_sim --suite recorded crawl.033 --out build/stories-sim-fidelity
# the four stories on the board (seat acquired), the identity checked against the image; --wipe since the merge of main, which refuses a board run without it
SPECTER_BOARD_CONSOLE=rfc2217://<bench>:<port>?ign_set_control .venv/bin/python tools/run_stories.py \
  --target serial --suite wallet_types --image build-s.bin --wipe --against build/wallet-types/traces --out build/wallet-types-serial-s
# this report, then the note of the merge of main from merge-main-2026-12-09-evidence/
.venv/bin/python step3_report.py . step3-template.md ../step3-fidelity.md ../merge-main-2026-12-09-evidence ../merge-main-2026-12-09.md
```
