# The false greens of the gate: what `tools/gate.sh` passes on today (2026-12-11)

Work unit 7 of the completion window: #166. The gate is the only judge (`docs/coordination/DECISIONS.md`,
D1), so a run that says PASS when the work did not pass is the most expensive defect the project can
have. The owner's list of what the gate must never pass on is on #166, with five findings of the
coordinator (by reading `tools/gate.sh` on 2026-12-10).

This page is part 1 of 2: what the gate does **today**, right or wrong, each with the command that
shows it. Part 2 is the change to the gate, which needs the owner's word. The note was promised by
#167 on 2026-12-10 and never committed; it is written here from the measurements of 2026-12-11.

**Measured on:** `main` `2fc4e42` (2026-12-11, 08:55Z) with the five tests of #167, and the one of
#191. Nothing here was measured on the legacy simulator itself: every test below runs a step of the
gate on a fake, and reads the lines of the step from `tools/gate.sh` itself.

## The commands

```
bash tools/test_gate_robot_step.sh          # the steps of Robot on spec and rust_sim: 10 cases
bash tools/test_gate_sim_build_step.sh      # the build of specte-sim: 2 cases
bash tools/test_gate_validate_spec_step.sh  # validate_spec: 4 cases
bash tools/test_gate_check_steps.sh         # the four steps that end in --check: 12 cases
bash tools/test_gate_end_to_end.sh          # the whole script, in the modes all, quick and legacy: 5 cases
bash tools/test_gate_legacy_step.sh         # the leg on the legacy simulator, with the real robot_shards.py
.venv/bin/python tools/manifest.py build    # what a run leaves behind (after a gate in this checkout)
```

The same five with `KNOWN=1` add a line `known` for each case the gate **passes on today where it
must fail**: 10 of them (8 in the Robot steps, 1 in the build of specte-sim, 1 in validate_spec).
A `known` line is not a failure of the test: the step is the gate's until its change lands. The day
the gate fails that case, the test says that it must become a check.

## The owner's list

| the gate must never pass on | what it does today | the command and its line |
|---|---|---|
| stale simulator binaries | **Not asked.** Nothing a gate run leaves behind names the simulator's binary, the commit its frozen application names, or the commit of the legacy tree. The same for `specte-sim`: the build step prints nothing of what it built. | `tools/manifest.py build`: `binary`, `simulator_names`, `legacy_tree` are `null` ("no file of the run says …") |
| a step whose build exit status was not checked | **Passes.** The build of `specte-sim` is judged by its lines that begin with `error`: one that dies without such a line (killed, out of memory, no space left) lets the run go on to the binary that was there. The build that prints an error fails the gate. `cargo test` is judged by its exit status and by its own log (fixed, #90: `tools/test_gate_cargo_step.sh`). | `KNOWN=1 bash tools/test_gate_sim_build_step.sh`: `known a build that dies without a line that begins with error` |
| expected test counts | **Passes on spec and rust_sim**: a run of no test, and a run of one suite of four, pass. **Held on legacy_sim**: `tools/robot_shards.py` refuses a story that ran nowhere, one that ran twice, and one that is not in the suites, and prints no union line. | `KNOWN=1 bash tools/test_gate_robot_step.sh`: `known spec, Robot ran nothing`, `known … one suite of the four ran` (and the same two on rust_sim); `bash tools/test_gate_legacy_step.sh`: `a Robot left a story of its deal out`, `a Robot ran what it was not dealt` |
| unexpected skips | **Fails on the three legs; on legacy_sim by a shape only.** On spec and rust_sim a skipped test makes the last summary end in `N skipped`, which is not `0 failed`. On legacy_sim the tool prints `81 tests, 80 passed, 1 skipped, 0 failed` and ends with status 0; `run_robot` reads no line in that shape and says `no summary: robot crashed or timed out after 1700s`, which is false, and fails the step. | `bash tools/test_gate_robot_step.sh`: `a test was skipped, and the run ended` (spec, rust_sim); on legacy_sim a fake Robot writing `SKIP` for one story (not a case of any test today) |
| stale output files | **Held.** The steps of spec and rust_sim remove their output directory before Robot starts; the tool does the same for the directory it is given on legacy_sim. | `bash tools/test_gate_robot_step.sh`: `the output directory of an earlier run is gone when robot starts`; `tools/robot_shards.py`, `run` (`shutil.rmtree`) |
| timeouts | **Passes on spec and rust_sim**: a run the timeout ends after two suites has a summary line, the second suite's, and passes. **Held on legacy_sim**: a Robot killed before it wrote its output is refused. | `KNOWN=1 bash tools/test_gate_robot_step.sh`: `known … the timeout of the step ended Robot after two suites`; `bash tools/test_gate_legacy_step.sh`: `a Robot was killed before it wrote its output` |
| the identity of the simulator | **Half held.** Which executor answered is held on legacy_sim alone: the devices of every output must be of the executor the step names. Which binary and which firmware ran is asked nowhere (the first row). | `bash tools/test_gate_legacy_step.sh`: `the leg lost its variable: every Robot answers from the spec model`; for the binary, `tools/manifest.py build` as in the first row |
| a tree that is not the integrated one | **Not asked.** No file of a gate run names the commit or the tree of the checkout it ran in, nor whether it differed from its commit; the gate judges whatever tree it is started in. | `tools/manifest.py build`: `tree.commit`, `tree.tree`, `tree.differs` are `null` |

## The five findings, today

1. **`run_robot` passes on `0 tests, 0 passed, 0 failed`.** Still true on spec and rust_sim (`known
   spec, Robot ran nothing`). On legacy_sim the tool prints no union line for a run of no test. A run
   with a skip does not pass today (the row above).
2. **The build of `specte-sim` reads only the lines that begin with `error`.** Still true (`known a
   build that dies without a line that begins with error`).
3. **The exit status of Robot itself is not read.** Still true on the three legs: on spec and
   rust_sim `known … Robot ended with status 1 after a summary where every test passed`. On
   legacy_sim the tool reads the output and not the status of Robot: a Robot that wrote every
   test `PASS` and ended with status 1 makes the gate pass (`81 tests, 81 passed, 0 failed`),
   measured with a fake Robot, a case of no test today.
4. **`validate_spec` is judged by a line looked for in the whole log of the gate.** Still true, and
   its exit status is not read: `known validate_spec ends with status 1 after a summary where every
   story passed`. A good step is not failed by the line of a bad run an earlier step left in the log.
5. **The identity of the legacy simulator is not written into what a run leaves behind.** Still
   true: no step of the gate asks, and `tools/manifest.py build` says so for each of its four parts.
   Which commit the spec names is read from the tree (`spec_names`), and compared with nothing.

## What holds today, and what is left

The five tests hold what the gate gets right: 33 cases on `main` `2fc4e42`, each a line of the gate
read from the file and run on a fake; together they take under half a second and need bash and the
coreutils only. The sixth, `tools/test_gate_legacy_step.sh` (8 cases, about 3 s, the `.venv` of the
checkout), runs the real `tools/robot_shards.py` on a copy of the tree with a fake Robot.
`tools/test_gate_end_to_end.sh` stands in for that tool with the contract the tool's own page names;
what the real tool refuses is the sixth test's.

What is left is part 2: the change to the gate, with the ten `known` cases made checks, and a step
that writes what a run leaves behind. It changes `tools/gate.sh` (D1) and needs the owner's word.
