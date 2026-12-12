# The genuine loopback in the gate, and the coverage of the Slint simulator accounted

Date: 2026-12-12. Lane `loopback-gate`. Issues #266, #278, #279. Draft #317, branch
`gate/loopback-executor`, from `origin/main` `a8533dd`. The owner's word is Priority 3 of the
direction of 19:42Z (`docs/windows/2026-12-12-coordinator-word.md`, comment `7658548646` on #50):
make the genuine loopback the primary Rust application verification environment, build on the
`loopback-shadow` experiment (#302), transfer useful unique coverage from Slint before retiring
redundant implementation paths, and preserve independent legacy verification.

## 1. What was added

A step of mode `all` in `tools/gate.sh`, after the three `run_robot` legs and before the port map
step: it builds the loopback (`cargo build -p specte-device --example loopback`), makes a card
(`sdcard.py make build/loopback-shadow/card.img --size 8`), and runs
`rust/board/tools/loopback_shadow.py --gate-dir build` on the story files of the six generated
suites (109 stories), in a private network namespace, on `GATE_LOOPBACKS` (4) loopbacks at once.
The gate fails on any exit status other than 0 and on a TOTAL row that does not say: every story
ran, every one passed, none was skipped, as many as the three executors judged. The summary line
of the step is counted as a suite (`loopback`, said complete) by `tools/manifest.py`, and the files
under `build/loopback-shadow/` belong to the gate run.

Decisions taken under D9 and D10 (to be corrected by the owner): the step runs in mode `all` only,
where the three verdicts exist; its heading is `== Loopback: ` and not a Robot heading, so that
`tools/status.py`, `tools/timings.py` and `tools/robot_shards.py`, which read the Robot lines,
are untouched; the stories are the six files that the generated suites replay, so the step and the
three executors always judge the same stories.

The step is tried by `tools/test_gate_loopback_step.sh` (33 cases), by
`tools/test_gate_end_to_end.sh` (31 cases) and by `tools/test_manifest.py` (59 tests).

## 2. The runs of the gate with the step

Both by hand, in the worktree of the lane, under `heavy`, with two cargo jobs and inside a scope
of 5 GB without swap (the host had 5 to 7 GB free and its swap full).

| run | tree | began (UTC) | whole gate | spec | rust_sim | legacy_sim | loopback | result |
|---|---|---|---|---|---|---|---|---|
| 1 | `6f6f229` | 21:53:47 | 11 min 20 s | 109 | 109 | 109 | 109 (209 s) | `== gate result: PASS` |
| 2 | `5847156`, the final tree | 22:29:55 | 5 min 33 s | 109 | 109 | 109 | 109 (208 s) | `== gate result: PASS` |

Run 1: `board-host-test` 237 and `cargo-test` 2877 passed; the two firmware checks of the board
passed; the legacy oracle agreed. The loopback step: `TOTAL 109 109 0 0 109 109 0 0 208.4`, and the
tool ended `total 209.1 s, exit 0`. Per story file: `divergences_v1` 16.1 s, `legacy_v1` 69.5 s,
`qr_payloads_v1` 36.6 s, `recorded` 49.5 s, `wallet_types_v1` 7.8 s, `ways_back_v1` 28.7 s. The step
adds about 209 s to mode `all`. Files: `run1.gate.log`, `run1.gate-loopback.log`, `run1.result.json`,
`run1.manifest.json` (suites: `loopback`, kind `loopback`, complete, 109 of 109; executors `spec`,
`rust_sim`, `legacy_sim`, `loopback`; nothing `not_of_this_run`).

Run 2, on the final tree (the two tests of the panel and this page in it): `board-host-test` 239
and `cargo-test` 2877 passed; the legacy oracle agreed. The loopback step:
`TOTAL 109 109 0 0 109 109 0 0 207.8`, and the tool ended `total 208.5 s, exit 0`. The manifest
counts as in run 1. Files: `run2.gate.log`, `run2.gate-loopback.log`, `run2.result.json`,
`run2.manifest.json`.

## 3. The mutants

Each mutant is the step's own function, taken from `tools/gate.sh` as the test of the step takes
it, run on its own with the tool of the tree and the three `output.xml` of run 1.

**Mutant 1, a defect in the real wallet** (`mutant1.diff`): `rust/wallet/src/xpub.rs:122` derives
the export one account deeper (`path::parse(derivation)` becomes
`path::parse(&format!("{derivation}/0"))`). On the six story files the tool answers
`TOTAL 109 101 0 8 109 109 0 8 205.9` and `exit 1`; the gate log names the eight stories
(`qr.xpub_single_key`, `qr.xpub_native_segwit`, `qr.xpub_multisig_native`, `qr.xpub_taproot`,
`qr.xpub_nested_segwit`, `qr.xpub_multisig_nested`, `qr.xpub_multisig`, `qr.xpub_custom`), each
with `gate pass on legacy_sim, rust_sim, spec, loopback fail`; the step ends
`109 tests, 101 passed, 8 failed` and `GATE FAILED: loopback (exit status 1)`. The three executors
cannot see this defect: `rust_sim` runs the model on the recorded answers unless it is built with
the feature `wallet`. Files: `mutant1.gate.log`, `mutant1.tool.log`, `mutant1.result.json`.

**Mutant 2, a verdict the loopback does not share** (`mutant2.diff`): in a copy of the outputs of
run 1, the verdict of the spec executor for `qr.xpub_single_key` is changed by hand from PASS to
FAIL (one line of `robot-spec/output.xml`). With the true binary, on `qr_payloads_v1.json`: the
tool answers `TOTAL 19 19 0 0 19 18 1 1 37.0` and `exit 2`, with
`; differs: qr.xpub_single_key: gate fail on spec, loopback pass`; the step prints
`19 tests, 19 passed, 0 failed` and then `GATE FAILED: loopback (exit status 2)`: a green summary
line does not cover a non-zero exit status. This run also shows that the true binary was back after
mutant 1. A first attempt changed the status of the first keyword inside the test instead of the
verdict of the test; the tool reads the verdict of the test, and rightly saw no difference. Files:
`mutant2.gate.log`, `mutant2.tool.log`.

**A mutant the stories do not see, and why.** With `rust/board/render/src/draw.rs:182` changed so
that the modules of a code take the colour of its card, the 19 stories of `qr_payloads_v1.json`
still pass on the loopback. A story judges a code by the payload the screen reports, never by
pixels read from a frame, on every executor: the Slint window included. The pixels of the panel
are judged elsewhere: with the same change, three tests of `specte-render` fail
(`a_qr_code_and_a_switch`, `a_screen_of_a_code_draws_its_title_and_its_note`,
`toggle_transcribe_sets_the_modules_apart`), and the `qr-sign` journey decodes the frames of `!fb`
(`rust/board/tools/qr_sign.py`). This is kept here because it corrects a claim this lane was about
to make: the stories of `rust_sim` never verified the pixels of Slint either.

## 4. The coverage of the Slint simulator (`rust_sim`), accounted

Nothing under `rust/sim` is removed by this pull request.

**What `rust_sim` is.** `rust/sim` (crate `specte-sim`): the Rust model under a Slint window
(Slint 1.15.1, software renderer), speaking the protocol of the harness on the ports of the legacy
simulator (`python/specter_harness/rust_sim.py`). The gate runs the 109 stories on it, and a story
proves a row of the port map only when it passed on `spec`, `rust_sim` and `legacy_sim`
(`tools/gen_port_map.py`). In the gate of run 1: 106 rows done (78 states, 9 commands, 19 menus),
47 with no test, 1 with no UI element; 109 of 169 stories proven on every executor.

**What the 109 stories verified through `rust_sim`, and what verifies it now.** The stories drive
the model and read its screens; a renderer only has to produce them. Through the loopback the same
109 stories now drive the device application itself (`specte-device::Session`) with the real wallet,
and mutant 1 shows what that adds.

**The tests of `rust/sim`, one by one, and where each assertion lives on.**

| test of `rust/sim` | where it lives on |
|---|---|
| `src/main.rs:524` `the_slide_command_answers_as_the_device_does` | `rust/board/device/tests/review.rs:822` `the_slide_command_moves_the_page_as_a_finger_does_and_confirms_nothing` |
| `src/main.rs:583` `the_scan_and_tick_commands_answer_as_the_device_does` | `rust/board/device/tests/scan.rs:108` `a_frame_reaches_the_scan_and_its_code_opens_the_review_whose_answer_is_a_code_on_the_panel`; `rust/board/device/src/session.rs:1826` `a_tick_steps_the_clock_of_a_board_whose_clock_a_line_steps` |
| `src/main.rs:644` `a_finger_on_the_window_moves_the_page_as_the_command_does` | `rust/board/device/tests/review.rs:947` `a_slide_on_the_panel_scrolls_the_review_and_confirms_nothing` |
| `src/render.rs:269`: the spinner and the exit dialog | `rust/board/render/tests/screens.rs:260` `the_spinner_and_the_exit_dialog_where_the_simulator_asserts_them` |
| `src/render.rs:269`: `prompt.sd_saved`, its blank lines | `rust/board/render/tests/screens.rs:361` `a_message_keeps_its_blank_lines_as_the_legacy_draws_them` |
| `src/render.rs:269`: `alert.xpub_saved`, the blank line before the file and the title above the message | **moved here**: `rust/board/render/tests/screens.rs` `the_alert_of_a_saved_xpub_keeps_the_blank_line_before_the_file` |
| `src/render.rs:269`: the thumb of a page at the top and at the bottom of its way | **moved here**: `rust/board/render/tests/screens.rs` `the_thumb_of_a_page_says_where_the_window_is` (the thumb of the panel is drawn in `rust/board/render/src/draw.rs` and had no test) |
| `src/render.rs:269`: a drag on the page moves it a row for a row | `rust/board/device/tests/review.rs:947` |
| `src/png.rs:27`, `:39`: the frame as a PNG; a buffer that is not the frame refused | `rust/board/render/src/png.rs:67`, `:114` |

The two tests moved here are in this pull request; `screens.rs` has 13 tests.

**What nothing verifies after a retirement of `rust_sim`, said plainly.** Slint itself: its UI file
(`rust/sim/ui/app.slint`) and its software renderer would be exercised by nothing. That is the
direction recorded (D11: embedded-graphics now, Slint later). The pictures of the Slint window
under `build/render-test/` are replaced by the pictures of the panel that `screens.rs` writes.

**What depends on `rust_sim`, and what replaces it.**

| dependent | replacement |
|---|---|
| `tools/gate.sh`: the step `Robot: target=rust_sim` and the build of `specte-sim` | the Loopback step (this pull request) |
| `tools/gen_port_map.py` (`EXECUTORS`, the rule "passed on spec, rust_sim and legacy_sim"), `tools/status.py` (`done_not_rendered`, the Slint window), `port/map.json` | a decision of the owner (D1): the executors of proof become `spec`, `loopback`, `legacy_sim`; the rows "done on a screen the Slint window does not fully draw" become rows of the panel's renderer |
| `rust/board/tools/loopback_shadow.py` (`EXECUTORS` reads `build/robot-rust/output.xml`), `tools/specgen/verify_tier.py`, `tools/specgen/explore.py` (the ladder on three executors), `tools/obligations.py` | rewritten with the new executors of proof |
| `python/specter_harness/rust_sim.py`, and its entries in `device.py`, `keywords.py` | the serial device of the loopback (`python/specter_harness/serial_board.py` through `tools/run_stories.py --target serial`) |
| `tools/ab_report.py`, `tools/research/amplify_story.py`, `tools/research/mutate_model.py`, `tools/supervisor.py`, and the tests `tools/test_{gate_end_to_end,gate_robot_step,gate_sim_build_step,harness_waits,robot_shards,timings,manifest}.sh/.py` that name `rust_sim` | each rewritten or retired with its executor |
| `README.md` (`:62`, `:119`, `:156`), `docs/coordination/README.md`, `docs/coordination/OBLIGATIONS.md` (generated), `docs/research/ai-testing/README.md` and `evidence/cd/{analyze,run,tracecmp}.py`, `docs/research/continuous-improvement.md`, `docs/prompts/port-one-story.md`, `docs/playbook/` (capability map, prompts 06, 09c, 09d) | rewritten at the retirement |
| `rust/Cargo.toml` (member `sim`), `rust/sim/Cargo.toml` (Slint, `slint-build`, `png`) | removed last |
| the evidence scripts under `docs/research/experiments/` that name `rust_sim` | kept as they are: they are the record of what ran |

**The order of retirement (proposed; nothing of it is done here).**

1. The Loopback step is in the gate and green: this pull request.
2. The two assertions that only the Slint window had are on the panel: this pull request.
3. The owner decides the executors of proof of a port-map row (D1); `tools/gen_port_map.py`,
   `tools/status.py` and `tools/obligations.py` are changed in a unit of their own, the ledger is
   written again, `port/map.json` is generated again.
4. The `rust_sim` leg leaves `tools/gate.sh`, the executor leaves the harness, the tools that name
   it follow, and their tests with them.
5. The documents that describe it are rewritten.
6. `rust/sim` leaves the workspace, and Slint the lock file.

What stays through all of it: the legacy simulator. It is the independent verification, and no
step of this list touches it.

## 5. Not done

- The nightly tier (the `edge` stories) on the three executors and the ladder
  (`tools/specgen/verify_tier.py`) were not run for this unit: they judge the model and the
  stories, which this unit does not change.
- The retirement itself (section 4) waits on the owner's decision of step 3.
- The three tests of `specte-render` and the journey `qr-sign` judge pixels; no story does, on any
  executor. Whether a story should read a code from the frame is a question for the owner, not a
  change of this unit.
