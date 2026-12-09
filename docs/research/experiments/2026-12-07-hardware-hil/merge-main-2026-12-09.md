# The merge of `main` into the lane (2026-12-09)

What this is: `main` moved by 46 commits while the lane worked on step 3, and the lane's steps
0 to 2 are on `main` only as the squash of #16. This note records the merge that brings the branch
to `main` (`2a2de2d`), what the merge showed (`2b61bef`), and what the gate's steps say on the
merged tree. The evidence is in `merge-main-2026-12-09-evidence/`; every number below is read
from it by `step3_report.py`.

## The merge

`git merge origin/main` (6586e9a) stopped on 6 files that met as add/add: `main` has
this lane's steps 0 to 2 only as the squash e64c407, so git had no base for them. With e64c407 as
the base, which is c18432a's tree for these files (`merge.txt`), a three-way merge leaves
2 to do by hand.

| File | What the merged file keeps |
|---|---|
| `tools/run_stories.py` | both sides: `main`'s rule that a board run is refused unless `--target serial` comes with a console, an identity and `--wipe`, the simulator as the default target, the host requests and `--stories`; the lane's `--legacy-code`, the `wallet_types` suite, and the skip of a story when the target reports no card |
| `python/specter_harness/serial_board.py` | `main`'s `BoardUSB`, `_wait` and the marker taken before `!wipe`; the lane's console of the framebuffer dump; only the module docstring took both paragraphs |
| `step1-evidence/tools/clean_run.sh` | `main`'s version (the lane did not change it) |
| `python/specter_harness/device.py`, `tools/legacy_sim/gen_trace_board.py`, `step2-board-stories.md` | the lane's version (`main` did not change them) |

`rust/model/src/lib.rs`, `rust/model/spec.json`, `spec/flows/keys.json` and `README.md` merged
without conflict.

## What the merge showed

1. **The Rust model's story test did not read `buttons_exact`.** `cargo test` failed on the
   merged tree: `stories_replay_in_the_model` fails a step whose expectation nothing reads (a
   rule `main` gained on 2026-12-08, 9b4e8ad), and the 4 stories of the wallet-type menu carry
   `buttons_exact` (`cargo_test-before-the-fix.txt`). The body of #13 says the Rust test still
   lacked it (IMP-016). `2b61bef` makes the test read the key as the harness does: every button
   of the screen, in order. A mutation that lets `recommended_type` answer Legacy for a path with
   `/86h/` fails exactly `wallet_type.taproot_recommended` step 7 (`cargo_test-mutation.txt`).
2. **The gate's `legacy_sim` step refuses the simulator of the default root.** Run as
   `tools/gate.sh` runs it, on one suite, the 4 tests fail in their setup
   (`robot_default_root.txt`): 14 files of `/root/src/specter-diy` are newer
   than its binary, which was built on 2026-11-26 15:41 (`default_root_newer_sources.txt`).
   The rule is the lane's (IMP-034); the stale binary is not. The same step passes with
   `SPECTER_LEGACY_ROOT` set to the lane's tree.

## The gate's steps by hand, on `bfd4b76`

`steps.sh` is `step3-fidelity-evidence/gate_steps.sh` with its output directory moved; it ran
on that tree, which has `main` at `f6c2a95` merged in (`progress.log`).

| Step | Exit status | What it said |
|---|---|---|
| `compile_spec.py --check` | 0 | rust/model/spec.json up to date |
| `gen_robot.py --check` | 0 | no output |
| `port_map.py --check` | 0 | port map: 91/148 rows done |
| `coverage.py` | 0 | host commands: 8/18 exercised (18 simulator-testable) |
| `validate_spec.py` | 0 | integrity errors: 0, stories failed: 0/124 |
| Robot, `spec` | 0 | 65 tests, 65 passed, 0 failed |
| `cargo test` | 0 | 13 suites, 2512 tests, 0 failed |
| `cargo build -p specte-sim` | 0 | built, exit status 0; 4 warnings in its output, none on a line of this change |
| Robot, `rust_sim` | 0 | 65 tests, 65 passed, 0 failed |
| Robot, `legacy_sim` | 0 | 65 tests, 65 passed, 0 failed |
| `gen_port_map.py --check` | 0 | rows by status: {'done': 91, 'no test': 56, 'no ui element': 1} |

`tools/run_stories.py` on the merged tree, simulator only: the 4 stories pass
(`stories_wallet_types.txt`); the recorded suite without a card ends 35 passed and
3 skipped, the three that save to the card (`stories_recorded_nocard.txt`); a
board run without the three names is refused with the exit status 2 (`stories_board_refused.txt`).

## What the board lane's report asked of this lane

`rust-board-05-main-on-the-board.md` (pull request #48) finds that `tools/run_stories.py` stops
on a `TypeError` with `--image` against the Rust port, whose identity names no firmware digest
(`loopback-image-before-the-fix.txt`). The comparison is this lane's: it came with the stories
on the board. Since `72ad9cb` the tool says what it met and ends with the exit status 2
(`loopback-image-port.txt`), and an image that cannot be read is refused before the console is
opened (`loopback-image-nofile.txt`).

The Rust port behind its loopback (`rust/board/tools/loopback_console.py`, the example built
from this tree) stood in for a board: the merged tool's board path, with `--spec`, runs the
recorded suite on it, 35 passed and 3 skipped, none failed
(`loopback-spec-recorded.txt`). A loopback is not a board: its flash, its console line and its
panel are the host's.

## What is not done

- The merged board tools did not run on a board: the seat was not asked for; the loopback of the
  section above is what there is. A board run of the legacy firmware through the merged
  `tools/run_stories.py` (now with `--wipe`) is due before the merge is called proven.
- The ladder on a generated tier (`tools/specgen/verify_tier.py`) was not run by this lane.
- The default root keeps a simulator older than its tree and a tree without the wallet-type fix:
  with the lane's rule on `main`, the gate's `legacy_sim` step stays red there until the owner
  has the root rebuilt from a tree that has the fix (`step3-fidelity.md`, Rollout).
