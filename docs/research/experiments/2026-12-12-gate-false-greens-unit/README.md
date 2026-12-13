# Three false greens of the gate closed: the count against a dry run, the identity of the simulator, the modes (2026-12-12)

Coordinator `w16:p4R`: issue #166, its second unit (the first landed as #286). Branch
`tools/gate-false-greens-unit`, on `main` `a8533dd` (#180). Measured 2026-12-12, by hand, on
the tree of the branch (`ce44cb1`), between 22:59Z and 23:09Z. `tools/gate.sh` itself was not
run, and nothing ran on a board.

## What was asked

The word of #166 (comment `7659912302`): three things of the bank's branch
`tools/gate-false-greens-change` (`49ddd615`), landed on `main` after #180.

1. The count of tests the gate expects from every Robot target is read from a dry run of the
   suites, before the first target runs.
2. The legacy simulator is asked what it runs before a suite runs on it (a tool of its own in
   the bank, `tools/sim_identity.py`), and no suite runs when the answer is not one a gate may
   judge on.
3. A mode that is not `all`, `quick` or `legacy` fails before anything runs.

Every new check was to be broken by hand, seen to fail its case, restored and recorded, and
what each identity tool covers was to be written down.

## What the gate passed on before

- **A mode it does not have.** `tools/gate.sh bogus`, `tools/gate.sh --help` and `tools/gate.sh`
  with an empty word (which read as `all`) belong to no block of the gate: no step ran, and the
  gate ended `== gate result: PASS`. With the check of this unit broken, the end-to-end test
  sees it again (G0 below): three cases end with status 0 and `PASS`.
- **A target that ran some of its tests.** A Robot run was judged by its exit status and by its
  own last summary line: at least one test, all passed, none skipped. A run of one suite of six
  tests that then ended with status 0 passed (G8: "one suite of the four ran, and the run
  ended: the gate passes, it must fail").
- **A simulator that was not identified.** The step "legacy oracle is what the spec names" was
  judged by the exit status of `tools/oracle_identity.py` alone, and the legacy suite ran
  after a step that had failed. The tool also had one answer it should not have given: asked of
  a simulator whose application names no commit, it said `oracle.simulator_names: None (frozen
  application, asked of the simulator)` and `oracle: agree`, exit 0 (O1).

## What the gate does now

All three are in `tools/gate.sh`. Nothing else of the gate moved.

**The modes** (commit `a31ab78`, lines 51 and 97). `mode="${1-all}"`: an empty word is not
`all`. Then, before any tool: `if [[ "$mode" != all && "$mode" != quick && "$mode" !=
legacy ]]` fails with `unknown mode '<the word>': all, quick or legacy`.

**The count, from a dry run** (commits `c8904de` and `8b0d91d`, lines 100 to 131 and the
function `run_robot`, line 71). Every mode runs Robot, so every mode starts with the step "the
Robot suites in a dry run: the count every target is held against":
`timeout 120 .venv/bin/robot --dryrun --pythonpath python --output NONE --log NONE --report
NONE tests/robot/generated`.

- The dry run must end with status 0 and print a last summary line of the shape `N tests, N
  passed, 0 failed`, with at least one test. Any other outcome fails the step and leaves
  `expect_tests` empty.
- `run_robot` starts no target without a count (`no expected test count from dry run`), and
  fails a target whose last summary line holds another count (`expected N tests from dry
  run`).
- The two checks that were there stay: status 0, and a last summary line with at least one
  test, all passed, none skipped.

On this tree the dry run takes 1.2 s and reads `109 tests, 109 passed, 0 failed`. The plan of
the legacy leg (`tools/robot_shards.py plan`) deals the same 109: 28, 27, 27 and 27. `dryrun.txt`.

**The identity of the simulator** (commit `da42035`, lines 241 to 284). The step asks once
(`tools/netns-exec ... tools/oracle_identity.py`, 120 s, its standard error with its output)
and writes the whole answer into `build/gate.log`. The step passes only when all four hold:

1. the tool ended with status 0;
2. its answer names the file and its digest: `oracle.binary: sha256 <64 hexadecimal> (<file>,
   <bytes> bytes, built ...)`;
3. its answer names the commit of a frozen application, asked of the simulator:
   `oracle.simulator_names: <7 to 64 hexadecimal> (frozen application, asked of the simulator)`;
4. it has one verdict line, and the line says `oracle: agree`.

Otherwise the step fails with one of four messages, `oracle identity (...)`, and the leg
"Robot: target=legacy_sim" fails without starting: `robot legacy_sim (the oracle was not
identified)`. The step's own lines, taken from `tools/gate.sh`, were run by hand against the
real tool on the pristine root: `oracle: agree`, the flag set. `oracle-step.txt`.

**The tool** (same commit). A simulator whose application names no commit (`None`, empty, or
not a string) is one that could not be read: `oracle.simulator_names: could not be read (the
simulator named no commit)`, exit 2. The docstring says what the gate asks of the tool since
`ce44cb1`.

## What each identity tool covers

The refusal of the bank's `tools/sim_identity.py` (`49ddd615`) beside `tools/oracle_identity.py`
(#180), before this unit and now. The tests are in `tools/test_oracle_identity.py`; the
`RealHarness` ones go through the real `LegacySim`.

| The simulator, or the tree | The bank's tool | #180, before | #180, now | The test |
|---|---|---|---|---|
| Does not start, or exits at its start | refused, 1 | could not be read, 2 | same | `test_real_harness_simulator_exiting_at_start_is_refused`, `..._missing_binary_is_refused` |
| Does not say where it loaded the application from | refused, 1 | could not be read, 2 | same | `test_real_harness_simulator_without_identity_event_is_refused` |
| Carries no frozen application | refused, 1 | could not be read, 2 | same | `test_real_harness_source_code_loaded_is_refused` |
| Binary older than a file it freezes | refused, 1, before the simulator starts | differs, 1, before the simulator starts | same | `test_real_harness_stale_binary_is_refused_before_start` |
| The environment asks for the source tree (`SPECTER_LEGACY_CODE=source`) | refused, 1 | differs, 1 | same | `test_real_harness_source_env_is_refused` |
| The application names no commit (`None`, empty, not a string) | refused, 1 | **agreed, 0** | could not be read, 2 | `test_a_simulator_that_names_no_commit_is_unreadable_and_cannot_agree`, `test_real_harness_none_commit_is_refused` |
| The application names anything else that is not the commit the spec names | refused, 1 (not hexadecimal), or `drift` | differs, 1 | same | `test_a_simulator_that_names_unknown_commit_differs`, `test_real_harness_drift_from_spec_fails` |
| `src/` of the tree has changes the commit does not name | refused, 1 | differs, 1 | same | `test_real_harness_uncommitted_src_with_backdated_mtime_is_refused` |
| The tree is not under git | refused, 1 | could not be read, 2 | same | `test_real_harness_non_git_tree_is_refused` |
| The commit the application names differs from the one the spec names | `drift`, and the status does not depend on it | differs, 1 | same | `test_real_harness_drift_from_spec_fails` |

Both name the file, its digest and the commit when they agree
(`test_real_harness_agrees_and_names_file_digest_and_commit`), and #180's is a program whose
status is the answer (`test_program_cli_status_is_the_answer`).

So one refusal of the bank's tool was missing in #180: an application that names no commit.
That is why `tools/sim_identity.py` was not carried as a second tool: the refusal is in
`tools/oracle_identity.py`, and the thirteen tests of the bank's file are carried, two with
the status #180 gives them. A drift ends with 1, as the owner decided on 2026-12-12, where the
bank wrote it and ended with 0. A spec that names nothing could not be read (2), where the bank
wrote "drift" and ended with 0 (`test_what_could_not_be_read_is_said_and_no_verdict_is_made_of_it`).

## What differs from the bank

- **`mode="${1-all}"`, where the bank has `${1:-all}`.** In the bank an empty word is `all`;
  here it is refused. The one caller in the repository, `tools/land.sh`, passes `all`, and no
  workflow of `.github` calls the gate.
- **`--output NONE`.** The bank wrote the outputs of the dry run under `build/robot-dryrun`.
  `tools/manifest.py` refuses such a file: `"robot-dryrun/output.xml", "its devices were
  started with the targets none"`. `dryrun-outputdir-manifest.txt`.
- **`timeout 120` on the dry run.** The bank had none. The dry run takes 1.2 s here.
- **No line in the shape of a summary from the dry run in `build/gate.log`** (`8b0d91d`). The
  bank wrote the six lines of the suites. A line of the log that reads like the summary of a
  run is a run's from now on; the count is on its own line, `expected on every target: 109
  tests, 109 passed, 0 failed`.
- **Three checks of the answer, where the bank held it to one line.** The line of the file and
  its digest is the bank's. The line of the commit asked of the simulator is the bank's refusal
  of an application that names no commit, at the gate. The verdict line is as #286 judges
  `validate_spec.py`: the status of the tool and its own last word.
- **No second tool**, as above.

## What ran

On `ce44cb1`, in the worktree of the branch. `tests.txt` has the whole of it.

- `bash tools/test_gate_*.sh`: twelve files, 216 cases, every file exit 0 (141 cases in eleven
  files on `a8533dd`). One file is new and four hold new cases:
  `tools/test_gate_oracle_step.sh` (new, 19 cases), `tools/test_gate_end_to_end.sh` (11 to
  34), `tools/test_gate_robot_step.sh` (24 to 48), `tools/test_gate_legacy_step.sh` (8 to 14),
  `tools/test_gate_tmp_dir.sh` (31 to 34).
- `tools/test_oracle_identity.py`: 33 tests OK (18 on `a8533dd`). `tools/test_manifest.py` 58,
  `tools/test_robot_shards.py` 19, `tools/test_timings.py` 7, `tools/test_land.sh` 70 cases:
  all OK.
- `tools/regen.py --check`: exit 0, `regen: OK (6 checks passed)`.
- By hand: the dry run, the step of the oracle against the real tool on
  `/root/src/worktrees/specter-diy-oracle-fa39eb7`, and the manifest on the output directory
  of a dry run.

No new dependency: the step is twenty lines of bash over Robot's `--dryrun`, and the checks
are on the line of Robot's summary, as the gate's were.

## The mutations

One check broken at a time, each file then written back and read again. `mutations.txt` has
every line. "Of" is the count of cases the script reports at its end.

| # | What was broken | What was seen |
|---|---|---|
| G0 | The check of the mode | end to end, 28 of 34: `bogus`, the empty word and `--help` end with status 0 and `PASS` |
| G1 | The step holds the status of the tool | oracle step 12 of 19, end to end 31 of 34: a tool that answers well and ends with status 1 passes the step, and legacy_sim runs |
| G2 | The step holds the answer to the file and its digest | oracle step 17 of 19, end to end 33 of 34: an answer whose digest is cut passes, and legacy_sim runs |
| G3 | The step holds the answer to the commit asked of the simulator | oracle step 15 of 19, end to end 33 of 34: `None`, `source application` and a commit of six characters pass, and legacy_sim runs |
| G4 | The step holds the answer to its verdict line | oracle step 16 of 19: `DIFFERS` with status 0, no verdict line and two verdict lines pass |
| G5 | The leg runs only when the simulator was identified | oracle step 3 of 19, legacy step 12 of 14, end to end 27 of 34: "legacy_sim ran, it must not run" |
| G6 | The flag is cleared where the step begins | oracle step 18 of 19: a flag inherited from the environment lets legacy_sim run after a failed step |
| G7 | `run_robot` starts no target without a count | robot step 42 of 48, legacy step 12 of 14, end to end 31 of 34: "robot was started" |
| G8 | `run_robot` fails a target with another count | robot step 42 of 48, legacy step 12 of 14, end to end 30 of 34: "the gate passes, it must fail" |
| G9 | The dry run must end with status 0 | robot step 46 of 48, end to end 32 of 34: a Robot that printed a good summary and ended with 1 or 124 gives its count |
| G10 | The dry run must print a summary line | robot step 47 of 48 |
| G11 | The line must have the shape of a summary | robot step: six cases fail, the two good ones among them (the step dies on a variable that was never set), and the script stops |
| G12 | The count must be at least one | robot step 47 of 48, end to end 33 of 34: `0 tests, 0 passed, 0 failed` gives the count 0 |
| G13 | Every test of the dry run must pass | robot step 46 of 48: `71 passed, 1 failed` gives the count 72 |
| G14 | The count is cleared where the step begins | robot step 40 of 48: a count set before (999) stays |
| O1 | The tool refuses an application that names no commit | `test_oracle_identity.py`, 3 failures and 1 error: `None` gives exit 0 and `oracle: agree`, the empty word gives 1, `42` gives a traceback; through the real harness, exit 0 |

## A case that was not steady, and what was done

Under O1 a second case of the real harness failed, which the broken check cannot reach
(`test_real_harness_simulator_exiting_at_start_is_refused`). The case was run 300 times: 3
failed. The cause was in the test. The fake simulator listened and died after, and in the
window between the two the harness could connect; it then reported "no ack for command" where
the case expects "exited with code 3". Both are refusals with status 2. The fake now dies
before it listens: 300 of 300. The port of the fake was also taken by asking the kernel for a
free one, in the range the kernel hands out to connections; it is now drawn outside that
range. The whole file was run 25 times while another process opened and closed 2,119,496
connections on the loopback: 25 of 25.

## How this pull request relates to the others

- **#286** landed the first unit of #166 on `main`. This one is the second, on the same
  tree (`a8533dd`), and uses what #286 began: a step is judged by the status of its tool and
  by the tool's own answer.
- **#316 and #315** are the two commits `main` gained before this branch was pushed (a
  rustfmt pass on `rust/model/host.rs` with a record; the animated code of the devices): no
  file in common with this branch, and none under `tests/` or `spec/`, so the count the dry
  run reads is the same. The branch merged cleanly with `main` as it stood (`79b8624`).
- **#317** (the step of the loopback) changes `tools/gate.sh`, `tools/test_gate_end_to_end.sh`,
  `tools/test_gate_tmp_dir.sh` and `tools/gate_test_tmp.sh` too. A trial merge of the two
  heads was made in memory and resolved in a scratch tree, keeping both sides: four hunks in
  three files, each two additions at the same place, nothing changed on both sides. The count
  in the wording of the two files that speak of the scripts was written twelve there. On that
  union the twelve scripts pass, 272 cases. `union-317.txt`. Whichever of the two lands second
  resolves those hunks that way.

## What nobody ran

- `tools/gate.sh`, in any mode: by the rule of this lane. The step of the oracle was run by
  hand, alone, against the real tool.
- The gate of the union of this pull request with `main`: the coordinator's, on the pull
  request.
- Anything on a board: none is attached, and a device action waits for the owner's word.

## For the closeout

- `tools/test_gate_end_to_end.sh` still keeps a stand-in for `tools/sim_identity.py`
  (`FAKE_IDENTITY_OUT`, `FAKE_IDENTITY_EXIT`). No such tool is in the repository since #180 and
  the gate does not call it. It can go with the next change of that file; #317 changes it too.
- The count of the scripts in the wording of `tools/test_gate_tmp_dir.sh` and
  `tools/gate_test_tmp.sh` is wrong again once #317 lands (twelve): this branch and #317 wrote
  the same "eleven".
- The defaults of the harness still name `/root/src/specter-diy` (the record of #180 says so,
  as not decided there).
