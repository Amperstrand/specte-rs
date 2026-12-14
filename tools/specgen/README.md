# tools/specgen: generated stories for the spec model

Experiment tools of the research session of 2026-12-06/07. They read the spec and
replay stories through the unmodified interpreter; nothing here changes the spec,
the models or the gate. What they generate stays out of the repository: `build/`
and `spec/stories/generated.json`.

The findings they produced are in `docs/research/experiments/` (the report
`2026-12-06-generative-migration-report.md` names the experiment documents).

## Scripts

Run from the root of the repository, with the virtual environment of the
repository (`.venv/bin/python`; it has `z3` and Robot). `legacy_sim` and the
loopback need `tools/netns-exec` and what `tests/robot` needs; the loopback
starts the `loopback` example built for the host in `rust/board`.

| script | the question it answers | typical call |
|---|---|---|
| `identity.py` | Which row of `spec/flows/*.json` can a story select, which one is live, which one the committed stories fired; where Z3 and the interpreter disagree about a guard | `identity.py`, `--list`, `--json FILE`, `--stories gate\|all`, `--selfcheck` |
| `test_identity.py` | Do the known-answer tests of the identity analysis pass (17 tests; the counts are facts of the tables at one commit, `FACTS` in the file, and the first test says when the tables change) | `test_identity.py` |
| `test_templated_click.py` | Does a click on a row whose argument is a template take a button the screen shows, and is a label the screen does not show refused, as the Rust model has it (24 tests: the twins of two of its tests) | `test_templated_click.py` |
| `test_numeric_bounds.py` | Does the spec model refuse an account number and an index of BIP-85 from 2^31 on where the legacy raises, on every numeric screen, and read the count of bytes alone (#197; 12 tests; `rust/model/tests/numeric_bounds.rs` walks the same table through the Rust model) | `test_numeric_bounds.py` |
| `explore.py` | What is the shortest story to every transition a story can reach | `explore.py --cache build/specgen/explore-cache.json --stories spec/stories/generated.json --json build/specgen/explore.json` (`--exact-buttons`: whole button lists) |
| `headroom.py` | Which rows no story reaches, and what would reach them: rows the harness answers by itself (part a), setups other than a fresh device (part b) | `headroom.py --part ab --json build/specgen/headroom.json` |
| `codegen.py` | Do compiled guards evaluate like the interpreter: a corpus of guard evaluations, the generated Rust, and a three-way test | `codegen.py`, then `cd rust/model && cargo test --test guards_codegen` |
| `mutate.py` | Which seeded defects the committed stories and the generated stories notice | `mutate.py --defects <seeded_defects.py> [--json build/specgen/mutation.json]` |
| `robot_failures.py` | For every failed test of a Robot `output.xml`: the failing keyword, its arguments, the message | `robot_failures.py build/robot-legacy/output.xml spec/stories/generated.json` |
| `button_diff.py` | Where the firmware's buttons differ from the whole list the model shows, and in what class | `button_diff.py --tier build/specgen/exact-buttons.json --traces build/specgen/verify-first/robot-legacy_sim/traces/legacy_sim` |
| `rust/generated_divergences.rs` | Does the Rust model meet the expectations of the generated stories, at every step | `verify_tier.py` stages it in `rust/model/tests/` and runs it |
| `rust/snapshot_parity.rs` | Does the Rust model show what the Python model shows, in every field: after every step, and while a host request that opened a screen is open | the same |
| `verify_tier.py` | The whole ladder in one command, with a report | `verify_tier.py --out build/specgen/verify-<commit>` (`--exact-buttons` for the tier with whole button lists; `--stories <tier file>` runs a tier built already, and the ladder reads from the stories whether their buttons are whole lists; `--build-loopback` builds the loopback example first) |

The explorer writes stories in the vocabulary of `tools/gen_robot.py`, so they
replay on every executor through the generated suites. Their tags say what they
need: no second tag, a story that starts like a committed story and uses only
actions the legacy harness replays; `model-only`, an action only the model
accepts; `spec-only`, a setup no committed story uses (an initialised device).

`mutate.py` puts every mutant in its own tree under `$SPECGEN_SCRATCH` (by
default `<system temp dir>/specte-specgen/mutants`).

## Verifying a tier

A generated tier (`spec/stories/generated.json`) is verified by a ladder, each
step on the work tree of the moment:

1. `tools/coverage.py --json`: what the committed stories fire (taken before
   the tier is there)
2. generate: `explore.py --stories spec/stories/generated.json --snapshots
   build/specgen/python-snapshots.jsonl` (6 minutes; 37 seconds with `--cache`)
3. `tools/validate_spec.py`: integrity and the replay of every story in the
   Python model
4. `tools/compile_spec.py`: the tier goes into `rust/model/spec.json`
5. the Rust model against every step, twice: `rust/generated_divergences.rs`
   compares what the stories expect (a message is the exact text, a whole
   button list in order); `rust/snapshot_parity.rs` compares whole snapshots
   with what the Python model showed after the same step (state, screen, popup
   flag, title, note, message, labels, every button's text and value, the
   host's answer); and for a host request that opened a screen, the frame
   shown while the request is open, which the frame after the step never
   shows (the report's own line for those frames)
6. `tools/gen_robot.py`: `tests/robot/generated/generated.robot`; then
   `tools/coverage.py --json` again, with the tier
7. with `--defects FILE`: `mutate.py`, which seeded defects the committed
   stories and the tier notice
8. Robot on the firmware-replayable stories, on the spec model and on the
   firmware simulator
9. the loopback: the same firmware-replayable stories on the device application
   itself (`specte-device::Session`, the real wallet, a card in every device),
   as the gate's step "Loopback:" runs the committed stories: a fresh card
   (`rust/board/tools/sdcard.py make`), then `rust/board/tools/loopback_shadow.py`
   in a private network namespace, its shards and its verdict of a story being
   those of the tools of the board (`loopback_shard.run_suite`,
   `loopback_verdict`). The stories are the tier itself, with no verdict of a
   gate beside them (`--no-gate`). Reported and not judged, like the firmware
10. the tree is put back

One command runs the ladder, in the background, and writes `report.md` and
`report.json`:

```
.venv/bin/python tools/specgen/verify_tier.py --out build/specgen/verify-$(git rev-parse --short HEAD) &
```

`--stories FILE` verifies a tier that exists, `--build-loopback` builds the
loopback example first, `--skip robot-legacy_sim` (or `loopback`, `robot-spec`,
`generate`) leaves a step out, `--defects FILE` adds the
seeded-defect measure to the report (how many mutants the committed stories and
the tier kill). The exit status is 0 when
every story replays in the Python model and the Rust model agrees at every
step, 2 when they disagree, 1 when a step did not run. What the firmware shows
is reported and not judged: about 11 minutes wall clock (measured: 10 min 41 s
on `352ce53`), the firmware step being the longest.

The loopback leg starts the loopback example cargo built last for the host:
the one `SPECTER_LOOPBACK` names, else the one in the target directory the
environment or cargo's configuration names for `rust/board`. The report says
which binary that is, and whether a source of the device, of the model or of the
board is newer than it; `--build-loopback` builds it first with the command of
the gate, and `--skip loopback` leaves the leg out. Its row is
`| Loopback, firmware-replayable stories | N of M passed |`, or `not run` and
why when no binary is there; a story that fails, is skipped or is not judged is
in a table under `## Loopback: K not passed`, with its step and the reason the
tool gives. The row and the table change neither the exit status nor the
verdict.

A story's `buttons` expectation is a subset test, so it never reports a button that must
not be there. With `--exact-buttons` the stories compare the whole list, in order. Between the
two models that costs nothing (0 of 2,606 steps differ in the Rust model; 43 of 45 on the
spec model and on rust_sim, which the ladder ran until 2026-12-13, the day its crate `rust/sim`
was deleted, D16) and kills 14 of the 15
applicable seeded defects instead of 12.
On the firmware simulator no story passes then: the firmware lists the keys of its keyboards
among the buttons, and 42 of 387 screen checks differ beyond the keys: 32 by two properties
of the harness's tracer (fixed in pull request #14) and 2 by the first version of
`button_diff.py`, which compared with a different rule on the two sides. What is left, and
the causes, are in `docs/research/experiments/2026-12-07-whole-button-lists.md`;
`button_diff.py` lists the classes from the traces of a run with the subset form, with one
rule for both sides.

Three rules, learned the hard way:

- A message is compared as the exact text, as the harness compares it
  (`python/specter_harness/expectations.py`). A test that compares by
  containment under-reports: 40 steps of 30 stories differed before
  `4e8f9f2`, and a containment check saw none of them.
- `validate_spec` alone is not a verification. It starts no device, so it does
  not apply what a Robot suite applies at `Start Device` (the network, by
  default `regtest`), and it never runs the Rust model or the firmware.
- No suite under a command timeout. A killed Robot process prints
  "Test execution stopped due to a fatal error" for every test not run, which
  looks like a list of failures. Run it in the background and read the summary
  line and the exit status.

One more, for the loopback: the binary a run starts is the one cargo built last
into the target directory it uses, whoever built it. Build right before the run
(`--build-loopback`) or set `SPECTER_LOOPBACK`.
