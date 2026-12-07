# tools/specgen: generated stories for the spec model

Experiment tools of the research session of 2026-12-06/07. They read the spec and
replay stories through the unmodified interpreter; nothing here changes the spec,
the models or the gate. What they generate stays out of the repository: `build/`
and `spec/stories/generated.json`.

The findings they produced are in `docs/research/experiments/` (the report
`2026-12-06-generative-migration-report.md` names the experiment documents).

## Scripts

Run from the root of the repository, with the virtual environment of the
repository (`.venv/bin/python`; it has `z3` and Robot). `rust_sim` and
`legacy_sim` need `tools/netns-exec` and what `tests/robot` needs; `rust_sim`
starts the `specte-sim` binary that `cargo build -p specte-sim` built.

| script | the question it answers | typical call |
|---|---|---|
| `identity.py` | Which row of `spec/flows/*.json` can a story select, which one is live, which one the committed stories fired; where Z3 and the interpreter disagree about a guard | `identity.py`, `--list`, `--json FILE`, `--stories gate\|all`, `--selfcheck` |
| `test_identity.py` | Do the known-answer tests of the identity analysis pass (17 tests; the counts are facts of the tables at one commit, `FACTS` in the file, and the first test says when the tables change) | `test_identity.py` |
| `explore.py` | What is the shortest story to every transition a story can reach | `explore.py --cache build/specgen/explore-cache.json --stories spec/stories/generated.json --json build/specgen/explore.json` |
| `headroom.py` | Which rows no story reaches, and what would reach them: rows the harness answers by itself (part a), setups other than a fresh device (part b) | `headroom.py --part ab --json build/specgen/headroom.json` |
| `codegen.py` | Do compiled guards evaluate like the interpreter: a corpus of guard evaluations, the generated Rust, and a three-way test | `codegen.py`, then `cd rust/model && cargo test --test guards_codegen` |
| `mutate.py` | Which seeded defects the committed stories and the generated stories notice | `mutate.py --defects <seeded_defects.py> [--json build/specgen/mutation.json]` |
| `robot_failures.py` | For every failed test of a Robot `output.xml`: the failing keyword, its arguments, the message | `robot_failures.py build/robot-legacy/output.xml spec/stories/generated.json` |
| `rust/generated_divergences.rs` | Does the Rust model replay the generated stories as the Python model does, at every step | copy it to `rust/model/tests/` after the tier is compiled in, then `cargo test --test generated_divergences` |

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

1. generate: `explore.py --stories spec/stories/generated.json` (minutes)
2. `tools/validate_spec.py`: integrity and the replay of every story in the
   Python model
3. `tools/compile_spec.py`: the tier goes into `rust/model/spec.json`
4. the Rust model against every step: `cargo test --test generated_divergences`
   in `rust/model` (reports `build/specgen/rust-divergences.txt`)
5. `tools/gen_robot.py`: `tests/robot/generated/generated.robot`
6. Robot, `--variable SPECTER_TARGET:rust_sim`, `--include generated
   --exclude spec-only --exclude model-only`
7. Robot, `--variable SPECTER_TARGET:legacy_sim`, the same selection (minutes:
   about 15 seconds per story)
8. put the tree back: `git checkout -- rust/model/spec.json`, remove
   `tests/robot/generated/generated.robot` and the staged test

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

One more, for `rust_sim`: the binary a run starts is the one cargo built last
into the target directory it uses, whoever built it. Build right before the run
or set `SPECTER_RUST_SIM`.
