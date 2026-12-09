# EXP-E, step 2: the mutation baseline of `rust/model`, and what the amplified variants kill

Research wake of 2026-12-09, 05:41 to 06:20 UTC. Base: `origin/main` at `6586e9a`, branch
`research/EXP-E-20261209`, own worktree. Nothing under `rust/`, `spec/`, `tests/robot/generated/`,
`tools/gate.sh`, `tools/coverage.py`, `tools/gen_robot.py`, `tools/validate_spec.py` or
`python/specter_harness/` was changed.

- Tool: `tools/research/mutate_model.py`, new. The method's fallback for a missing mutation tool (Q3):
  a hand-made mutant set, applied to a scratch copy of `rust/`, judged by the crate's own story
  replay (`cargo test -p specte-model --test stories`: the 120 stories of `spec/stories`, every
  expectation checked). Subcommands: `enumerate`, `run`, `report` (the baseline), `variants`,
  `vreport` (the amplified variants of step 1 on `rust_sim`).

## What was measured, and what was not

Measured: 373 mutants of `rust/model/src/lib.rs` (352) and `crypto.rs` (21), each built and replayed
against all 120 stories; which stories fail on which mutant; the 298 mutants the 55 gate stories
leave alive, each built as `specte-sim` and run with `wallets.rename` and its four amplified variants
on `rust_sim`; whether `cargo-mutants` installs on this host (Q3).

Not measured: `cargo-mutants` itself was not run (it lists 1,114 mutants for the package; the
hand-made set has no function-level mutant and no numeric constant). The 75 killed mutants were not
run on `rust_sim`. Equivalent mutants were not separated from the 294 alive ones. No story was added
to the gate suites.

## Commands

```
git -C /root/rewrite/specte-rs worktree add -b research/EXP-E-20261209 \
    /root/src/worktrees/specte-rs-research-20261209 origin/main
ln -s /root/rewrite/specte-rs/.venv /root/src/worktrees/specte-rs-research-20261209/.venv
S=/root/.hermes/cache/scratch/exp-e            # outside the repository; it holds the copies and the results

CARGO_INSTALL_ROOT=$S/cargo-install CARGO_TARGET_DIR=$S/cargo-install-target cargo install cargo-mutants --locked
(cd rust && PATH=$S/cargo-install/bin:$PATH cargo mutants --in-place --list --package specte-model)

PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/research/mutate_model.py enumerate --files lib.rs crypto.rs --out $S/mutants.json
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/research/mutate_model.py run --scratch $S --mutants $S/mutants.json \
    --jobs 5 --test-timeout 60                 # a smoke run of 8 mutants with --jobs 2 --limit 8 preceded it and counts
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/research/mutate_model.py report --scratch $S --mutants $S/mutants.json \
    --json docs/research/exp/e/2026-12-09-mutation-baseline.json

PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/research/amplify_story.py --story wallets.rename --robot $S/amplified.robot
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/research/mutate_model.py variants --scratch $S --mutants $S/mutants.json \
    --robot $S/amplified.robot --jobs 4 --build-jobs 3
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/research/mutate_model.py vreport --scratch $S \
    --json docs/research/exp/e/2026-12-09-amplified-variants.json
```

The mutant set: `==` for `!=`, `!=` for `==`, `<` for `>=`, `>` for `<=`, `<=` for `<`, `>=` for `>`,
`&&` for `||`, `||` for `&&`, `true` for `false`, `false` for `true`, and a removed `!`. Strings,
characters, comments, attributes and `#[cfg(test)]` modules are skipped; a `<` or `>` counts as a
comparison only with whitespace on both sides, `&&` and `||` only behind an operand. Every worker
first replays the unmutated model and stops unless it passes.

The gate suite's 55 stories are `spec/stories/legacy_v1.json` (17) and `recorded.json` (38). The
other 65 are `recorded_edges.json` (59) and `divergences_v1.json` (6).

## Numbers

### The baseline: all 120 stories against 373 mutants

| class | count |
|---|---|
| killed by one of the 55 gate stories | 71 |
| killed only by another story (59 edge, 6 divergence) | 4 |
| alive under all 120 stories | 294 |
| timeout | 0 |
| unviable (the mutant does not build) | 4 |

- Mutation score: 71 of the 369 viable mutants, 19.2 %, under the gate's 55 stories; 75 of 369,
  20.3 %, under all 120.
- Per operator, total and killed by the gate stories: `==` 128 and 31; `!=` 31 and 9; `true` 38 and
  10; `false` 50 and 4; `&&` 48 and 4; `||` 26 and 3; `!` 23 and 7; `>` 10 and 2; `<` 8 and 1;
  `>=` 9 and 0; `<=` 2 and 0.
- Per file: `lib.rs` 352 = 69 killed by the gate stories, 4 only by another, 277 alive, 2 unviable;
  `crypto.rs` 21 = 2, 0, 17, 2. The four unviable ones swap a constant in a `match`
  arm and make a later arm unreachable (`lib.rs:1629`, `lib.rs:1630`, `crypto.rs:372`,
  `crypto.rs:373`), which the crate denies.
- Stories: every one of the 55 gate stories fails on at least one mutant. `wallets.rename` is the
  only story that fails for 3 mutants and `host.sign_confirm` for 2; the whole list is
  `stories_the_only_killer` in the JSON.
- Where the alive mutants are (by function name; 50 functions carry a mutant):

| function | alive | killed by the gate stories |
|---|---|---|
| `snapshot_widgets` (the widget projection) | 81 | 0 |
| `encode` (the QR matrix) | 35 | 0 |
| `wallet_before` | 23 | 0 |
| `act` | 20 | 4 |
| `key_taken` | 15 | 2 |
| `phrase_for` | 12 | 0 |
| `cmp` | 10 | 4 |
| `cmd_of` | 9 | 2 |
| `set` (QR drawing) | 8 | 0 |
| `host`, `host_begin`, `show_screen` | 6 each | 4, 5, 0 |

  Nine functions have no alive mutant (`check_wallet`, `is_locked`, `menu_items`, `menu_value`,
  `normalize_label`, `open_host`, `snapshot`, `truthy`, `value_of`). Twenty-six keep alive mutants
  that no gate story kills. By band of 200 lines of `lib.rs`: 134 of the 294 alive mutants sit in
  lines 1800 to 2399, the QR encoder and the widget projection.
- Time: 351 s wall for the 373 with 5 workers (05:55:02 to 06:00:53 UTC). Per mutant: 0.5 s to
  build (median) and 1.45 s to replay the 120 stories (median); the unmutated model takes 1.4 to
  1.5 s for the 120 stories.

### The amplified variants of `wallets.rename` on `rust_sim`: 298 candidates

| | |
|---|---|
| candidates (294 alive, 4 killed only by another story, 0 timeout) | 298, all 298 built |
| unmutated model | the story passes; `drop_text`, `text_boundary`, `back_for_done` pass; `other_entry` fails |
| the original story does not pass on | 12 |
| newly killed by `drop_text`, by `text_boundary`, by `back_for_done` | 0, 0, 0 |
| `other_entry` (not accepted by the legacy simulator) | no kill beyond its failure on the unmutated model |

- Mutants killed before and after the amplification: 71 of 369, then 71 of 369 (19.2 %).
- The 12 on which the original story fails on `rust_sim`: `lib.rs:659:26`, `lib.rs:662:26` (the
  simulator does not start) and ten of the QR drawing, `lib.rs:1796:17`, `1834:19`, `1834:29`,
  `1834:49`, `1834:65`, `1876:26`, `1945:22`, `1950:35`, `2098:22`, `2098:27` (the simulator never
  acknowledges the first click and the test stops after about 50 s). All twelve pass every story in
  the crate's replay.
- Time: 625 s wall with 4 workers (06:01:35 to 06:12:00 UTC); 5 Robot tests take 2.7 s on the
  unmutated model; the medians per mutant are in the `seconds` field of the variants file.

### Q3: the tool

`cargo install cargo-mutants --locked` ends with exit 0 in 27 s on this host (installed under
scratch, not into the shared bin): version 27.1.0. `cargo mutants --in-place --list --package
specte-model` lists 1,114 mutants for the package. It was not run.

## Findings

1. **The stories kill one mutant in five.** 71 of the 369 viable mutants of the model die under the
   gate's 55 stories, 75 under all 120. Every story kills something, and `wallets.rename` is the only
   killer of three: none of the 55 is redundant under this set.
2. **The alive mutants are where no story looks: the QR matrix and the widget projection.** 134 of
   the 294 are in `lib.rs` lines 1800 to 2399; `snapshot_widgets` keeps 81 and `encode` 35 alive,
   none killed. The stories assert texts, buttons and host answers; pixels are not a gate (owner's
   decision of 2026-12-05), so a wrong QR matrix is invisible to them. This is a limit of the story
   oracle, not a list of bugs.
3. **The amplified variants of `wallets.rename` kill no mutant.** The three variants the legacy
   simulator accepted (step 1) add 0 kills on the 298 candidates; the amplification paid in
   transitions (3 rows newly fired on the spec model, 2 confirmed by the firmware) and found one
   divergence, not in mutants: the alive mutants do not lie on the path these variants vary.
4. **The crate's replay is a weaker oracle than the gate's `rust_sim` run.** Ten mutants of the QR
   drawing pass every story in `cargo test -p specte-model --test stories` and stop the simulator:
   `rust/model/tests/stories.rs` replays `Model::act` and `snapshot` and never calls the widget
   projection that `specte-sim` renders. Counted through `rust_sim`, the gate stories kill at least
   71 + 12 = 83 of 369 (22.5 %); the 71 were not rerun on `rust_sim`, so that figure is a floor.
5. **One test function for all stories hides two kills.** `lib.rs:659:26` and `lib.rs:662:26` make
   the model panic in the first stories of the compiled spec (the three `divergence.bip85_*`
   stories), so the gate stories never ran for them in the crate: the run files them as "killed only
   by another story". On `rust_sim` the simulator does not start, so the gate stories fail there.
6. **Step 1's finding 1 no longer reproduces on `main`.** On `6586e9a` the unmutated model passes
   `wallets.rename.drop_text` on `rust_sim`: the compiled spec carries the default `rename_text: ""`
   (`rust/model/spec.json:171`); `git log -S` names `6bea5bb` (model: one initial state for both
   models, GEN-001 and GEN-009) as the commit that changed it.
7. **`cargo-mutants` is installable.** 27 s from source, 1,114 mutants listed for the package, three
   times the hand-made set. The blocker of the step of 2026-12-07 was the missing word to install
   it, not the host.

## Caveats

- The set is hand-made: comparisons, the two logical operators, boolean literals and `!`. No
  function body, no number, no match arm: `cargo-mutants` would list 1,114 mutants for the package.
- The baseline is judged through the crate's replay, not through the gate's `rust_sim` run (finding
  4 and 5 say what that costs).
- One story was amplified, the only generated test with a text step. The negative result of finding 3
  is for this story and its four variants.
- Equivalent mutants are among the 294 (for example a drawing flag no snapshot reads) and were not
  separated.
- Wall times were taken on a shared host (load average 3.6 to 18 during the runs).

## What stays open

- A baseline judged through `specte-sim` for all 369 viable mutants, and a run of `cargo-mutants`
  itself (the owner's word to install it into the shared bin, or a run from scratch).
- The alive mutants of the QR encoder and the widget projection: a trace or pixel assertion for those
  paths, stories on them, or the decision that they are outside the story oracle.
- The next amplification on a path where the alive mutants are (a QR display, a host command with a
  PSBT), with the same two tools.
- The three decisions of step 1 that are still the owner's: whether the accepted variants become
  stories; the status of the row that enters rename by the title (row 236 on this `main`); and
  closing finding 1, which no longer reproduces.
- Not read in this step: none of the six items of EXP-E. No item status was raised.
- The scratch directory `$S` keeps the mutant list, the two result files and the Robot outputs; it
  holds the test data of the stories and stays outside the repository.
