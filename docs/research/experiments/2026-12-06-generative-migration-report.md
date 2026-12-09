# Generative migration program: final report

Window 2026-12-06 19:27 to 23:15 UTC on ai-legion, unattended session. Worktree
`/root/src/worktrees/specte-rs-genmigrate`, branch `research/generative-migration` at `76d2683`
of Specte-rs; legacy oracle `specter-diy` at `8eab8c3` (MicroPython unix simulator). Tools:
Python 3.12.3 (the worktree's `.venv`), z3 4.8.12, cargo and rustc 1.100.1, Robot Framework from
the `.venv`, rewrite harness `rw` from `/root/rewrite/.venv`. `main` moved to `7de5d96` during
the window; the diff shows renderer-only changes in `rust/model/src/lib.rs` and no change in the
flow tables, so every finding below applies to it too.

Nothing was committed. Six experiments, six documents in this directory:

| experiment | document |
|---|---|
| E1 transition identity, dead rows, guard coverage | `2026-12-06-transition-identity.md` |
| E2 stories generated from the model, replayed on three executors | `2026-12-06-model-exploration.md` |
| E6 generated stories against seeded defects | `2026-12-06-generated-stories-vs-seeded-defects.md` |
| E3 reachability headroom | `2026-12-06-reachability-headroom.md` |
| E5 guards compiled to Rust, three-way check | `2026-12-06-guard-codegen.md` |
| E4 one cheap-model port through the rewrite harness | `2026-12-06-rewrite-harness-benchmark.md` |

## The short answer

1. **Coverage is lower than reported, and the report cannot see it.** `coverage.py` credits a
   transition by `(from, do, arg)`, so rows that differ only in their guard are credited
   together. Of 259 rows, 54 can never fire (E1, Z3 over the guards with the spec's types); of
   the 205 that can, the 114 committed stories fire 115 definitions, 101 of the 180 that the
   simulator can reach: 56.1 %, against 66.1 % per key. 55 distinct guards: 29 are never
   evaluated by any story, 21 only ever to one side.
2. **A machine-written story is cheap and covers what no hand-written one does.** The explorer
   reached 189 of the 259 rows in 113 s and wrote 209 stories (2 257 steps). Replay in the
   Python model: 323 stories, 0 failures. Coverage on live rows: 148 of 180 (82 %) for the 37
   stories that can run on the firmware, 164 of 180 (91 %) together; 63 reached rows were fired
   by no committed story. Cost of a full cycle: 2 min 17 s of model time plus 6.5 min on the
   firmware simulator, zero model tokens.
3. **The generated stories notice spec changes the committed stories miss.** Against the 24
   seeded defects of the improvement session (15 still applicable): committed stories kill 8,
   generated stories 12, generated stories plus whole button lists 14. The one left is equivalent
   in the model (a guard on a constant flag).
4. **The tables are good but not exact: 17 of 37 stories that ran on the firmware stopped at a
   difference**, in nine classes. Four classes come from three defects of the tables (a stale navigation
   stack after a rename and after a save; the return target after the PIN change, which the
   firmware leaves for the top or the onboarding menu). Four are limits of the models (literal
   placeholders, file lists, a save alert without its file name, the first popup of a host
   flow). One is firmware behaviour the tables do not state (the first Back on the recovery
   screen closes the keyboard).
5. **The two interpreters disagree where the spec is silent.** 27 variables have an initial value
   only in the Python harness; the compiled spec has 18. Unset is not empty in Rust: 13 of the 26
   generated stories that differ between the models come from that one cause.
6. **The rest of the reachability gap is accounted for.** Of 16 live rows no path reaches, 12
   are reached as soon as the interpreter asks the table where it now answers by itself (the
   digits action, four host prompts, the signing stages); 4 are dead by construction. No
   one-variable setup reaches a row the fresh device does not.
7. **Compiling the tables is cheap to prove right.** 46 guards became 545 lines of Rust in 1.6 s;
   the compiled form equals the interpreter on 190 850 evaluations, and Python equals Rust on
   every valuation the stories produce. The gain is 1.9 x on guard evaluation; the value is the
   check, not the speed.
8. **The assisted path costs about a hundred tokens per verified output line.** One module
   (`rng.py`, 116 lines) became 380 lines of Rust with its 16 tests in three attempts: 117 s of
   model time, 37 304 tokens, no tool call; 67 recorded legacy calls agree. It converts logic no
   table states; the tables convert navigation at zero tokens. The paths complement each other;
   neither number replaces the other.

## The pipeline as measured

| stage | input | output | verification | model tokens | time |
|---|---|---|---|---|---|
| identity and dead-row analysis (E1) | 259 rows, 55 guards | 256 classes, 54 dead rows with reasons, lint | 550 Z3-against-Python comparisons, 17 unit tests | 0 | seconds |
| story generation (E2) | spec, 5 setups | 209 stories, 2 257 steps | replay in the Python model | 0 | 113 s + 17 s |
| mutation check (E6) | 15 mutants, 323 stories | kill table | 3 replays per mutant | 0 | 0.4 s per mutant |
| headroom (E3) | 27 searches | 12 rows gained, 0 lost | search saturation rule | 0 | 7 min |
| guard compilation (E5) | 46 guards, 259 rows | 545 lines, index of 120 pairs | 190 850 three-way evaluations | 0 | 1.6 s + 0.2 s |
| assisted port (E4) | `rng.py`, 116 lines | `rng.rs`, 380 lines, 16 tests | compiler, contract, tests, 67 replayed calls | 37 304 | 117 s model, 2 min wall |

## Findings, consolidated

### Defects of the flow tables (`spec/flows/*.json`)

| id | rows | what | seen as |
|---|---|---|---|
| D1 | `wallets:228`, `wallets:222` | every rename visit leaves one `wallets.list` on the navigation stack; a second Back shows the list again where the firmware shows the main menu | firmware `gen.005` step 14 |
| D2 | `core:60`, `core:65` | the saved-mnemonic alert's Back pops the prompt's target; OK returns to the export screen instead of Settings | firmware `gen.022` step 17 |
| D3 | change-PIN rows | Cancel and a wrong old PIN return to Device settings or the lock screen; the firmware returns to the menu that opened Device settings (`src/specter.py`, `update_devsettings`) | firmware `gen.037` step 7, `gen.038` step 4 |
| D4 | `alert.settings_confirm_error`, `alert.qr_settings_confirm_error` | OK is guarded by `not mnemonic_loaded`: with a key the alert cannot be left | dead end of the model |
| D5 | `backup` command | no wire prefix: the harness sends `backup`, the firmware expects `bip39: <phrase>` (`src/apps/backup.py`) | firmware: no popup |
| D6 | `wallets:23`, `wallets:24` | Done on an untouched rename screen renames the wallet to the empty string (Python) | Rust: nameless button |

D4, the `{{Derived private key|…}}` title and Cancel after Load key / Delete key were found
independently by the improvement session (IMP-020, fixed in its own worktree, uncommitted).

### Where the Python model and the Rust model disagree (generated stories)

| id | cause | side |
|---|---|---|
| R1 | 27 variables initialised only in Python (`DEFAULT_VARS` has 45 entries, the compiled spec 18): unset is not empty in Rust; a leave dialog appears on an untouched recovery screen, a rename produces an empty name, the saved-mnemonic alert keeps `{{first word}}.txt` | both: the spec defines no initial value |
| R2 | a mnemonic sent over USB from the main menu: Rust taps Confirm on the menu and refuses | Rust |
| R3 | the `error` target: Python titles the alert from the row's text, Rust always `Error!` | Rust |
| R4 | addwallet of a foreign wallet, Confirm: Python returns the last screen of the flow; Rust and the firmware the first | Python |

### Where the firmware differs from the model (37 stories, 17 stops)

| id | class | side |
|---|---|---|
| F1 | placeholders shown literally: `{{Derived private key\|…}}`, `{{inputs summary}}`, `{{Mnemonic\|Data}}`, `{{name}}`, later `{{recommended script}}` | model |
| F2 | stale stack after a rename (D1) | tables |
| F3 | one OK too many after the mnemonic is saved (D2) | tables |
| F4 | Cancel after the old-PIN prompt: firmware to the top menu (D3) | tables |
| F5 | wrong old PIN, then OK: firmware to the onboarding menu (D3) | tables |
| F6 | Back on the recovery screen after a word was typed: the first Back closes the keyboard | harness cannot type there; tables silent |
| F7 | the file list shows wallets as files; the firmware shows only Cancel | model |
| F8 | addwallet of a foreign wallet: first popup is the warning (R4) | Python |
| F9 | the text of a save alert stops before the file name | model |

The wallet-level host flows agree with the firmware once onboarding is done by recovering the
test mnemonic: `sign` reaches the transaction screen on the right wallet, `addwallet Legacy`
shows the wallet prompt, and the three commands without a screen (`fingerprint`, `xpub`,
`listwallets`) answer what the tables say.

### Where the harness answers without the table (E3)

`digits` bypasses the table; `setlabel` and `slip77` are answered inline (and `slip77` Cancel
returns `success`); the signing pipeline is entered through prose guards with one PSBT shape.
Twelve rows depend on it.

### Guards nobody can read

- `new wallet name != ''` (`keys:36`) compiles to `["var", "new"]`: always false; the
  wallet-creation screen cannot be confirmed in the model.
- `payload is not a psbt` (`host:14`) compiles to `["var", "payload"]`.
- `true (only_if_exist=False)` is read differently by the two evaluators.
- 13 guards read identifiers that are not variables (`sd_absent` 7, `file_exists` 4,
  `SDKeyStore` 3, `payload`, `new`, `recommended`), 9 name a flag nothing sets.
- A boolean where a number is expected, or two strings in an ordering comparison, is read
  differently by Python and Rust (E5: 8 rows, only on valuations of the wrong kind).

### Coverage accounting

- `coverage.py` counts 58 keys as hardware although one of them opens a simulator screen, and
  counts 6 `toggle`, 3 `select` and 3 `scan` rows as simulator-testable that nothing can drive.
- 15 rows are credited as live whose guard is never true.
- The `buttons` expectation is a subset test: a button that must not be there is never reported
  (`buttons_exact` exists, unused by the stories).
- The `message` expectation is an exact test against every text of the screen, not a substring.

## Negative results (measured, kept)

- Static stack-aware liveness analysis: 1.47 s for one context (678 710 successor calls), useless
  inside a search; the predicate abstraction over guard atoms was cheaper and precise enough.
- One-variable setups: 20 tried, none reaches a row the fresh device does not; turning a
  capability off only removes rows. `pin_set` without `pin` is a broken setup (the search ends
  on the lock screen).
- Compiling guards for speed: 1.9 x in release; the lookup by variable name and string copies
  dominate, not the tree walk.
- Guard lint on its own finds the malformed guards but cannot say whether a story cares: the
  row `keys:36` is dead and no story presses Done there, so no suite reports it.
- The legacy simulator cannot type into the recovery screen and ends on reboot and wipe; 172 of
  the 209 generated stories have no firmware counterpart (130 need an initialised device).

## What this does not show

- Nothing ran on the real device. "The firmware" here is the MicroPython simulator of the
  legacy code.
- The cost of writing the tables is not measured: they were written earlier by AI-assisted
  manual porting. The mechanical path's zero tokens assume them.
- A generated story is a differential test between implementations, not a test of the product.
  To keep one as a regression test its expectations must be re-recorded on the firmware.
- Whether generated stories save work on a real change (fewer hand-written stories, defects
  caught earlier) needs a run on a real spec change; the mutation check is the proxy.
- E4 is one unit, one model, one run.

## Recommendations, in order of evidence over cost

1. **One source of initial state.** Put the 27 missing values into `default_variables` of the
   spec; make `tools/validate_spec.py` refuse a variable the harness initialises and the spec
   does not, and refuse a value of the wrong kind. Removes R1 and R5 (13 stories) and the empty
   rename. A data change plus ten lines of check.
2. **Whole button lists where the executors agree.** `buttons_exact` on the spec and Rust
   executors for the generated tier; the firmware executor once it agrees on what is drawn.
   Mutation kill rate 12 of 15 to 14 of 15. One keyword in `tools/gen_robot.py`.
3. **Fix D1 to D6 in the tables.** Three are already fixed in IMP-020's worktree: merge rather
   than redo. Removes four of the 17 firmware stops.
4. **Ask the table where the harness answers alone.** `digits` through the `"$digits"` row; the
   host prompts through the step-wise mode the Robot spec target already has; the signing
   stages through a scenario variable agreed in the spec. 12 rows, and one wrong answer removed
   (`slip77` Cancel). Changes to `python/specter_harness/spec.py` and `rust/model/src/lib.rs`,
   the owner's word needed.
5. **Count coverage per definition on live rows.** Adopt E1's identity in `tools/coverage.py`:
   report definitions fired over definitions that can fire, list dead rows separately.
6. **Keep a generated tier, grown from what passes everywhere.** Today 19 of the 37 stories that
   can run on the firmware pass there and agree with the Rust model (20 pass on the firmware;
   one of them differs in Rust); start with those, regenerate with the
   explorer on every spec change, and let the ones that fail name the divergence to fix.
7. **Compile the guards in `tools/compile_spec.py` and run the three-way check in the gate.**
   0.2 s for certainty that the compiled form, the interpreter and Python agree.
8. **Render or declare the placeholders.** `{{a|b|c}}`, `{{recommended script}}`,
   `{{inputs summary}}`, `{{name}}`, `{{Mnemonic|Data}}`, `{{first word}}`; give the save alerts
   their file names; give the file lists the files the firmware lists.
9. **Model fixes:** `slip77` Cancel answers `error: User cancelled` (Python); the host flow
   returns the first popup (Python, R4); a mnemonic can be imported from the main menu (Rust,
   R2); error alerts take the row's title (Rust, R3).
10. **A snapshot restore in the legacy simulator**, so the 130 stories that need an initialised
    device can run against the firmware.

Proposed backlog entries in the same order, in the backlog's own schema (prefix `GEN-`, not
applied to `experiment-backlog.json`): `2026-12-06-generative-migration-backlog.json`.

## Reproduction

At close-out the generated tier and the two Rust tests are out of the tree, so the worktree is
as it was found plus untracked tools and documents. To reproduce E2, E6 and E5:

```
cp build/specgen/generated.json spec/stories/generated.json
cp build/specgen/rust-tests/*.rs rust/model/tests/
.venv/bin/python tools/gen_robot.py && .venv/bin/python tools/compile_spec.py
```

Then the commands in each document; since 2026-12-07 one command does it all,
`tools/specgen/verify_tier.py` (`tools/specgen/README.md`). Snapshots:
`build/snapshots/final-generative-migration-r7.tar` (tools, documents, patches, every artifact
named here, the ladder's reports of its eight runs, and the gate, nightly and ladder logs of
the proposal branches, #14 as reviewed in a worktree of its own; sha256 beside it), with earlier ones `e1-e2-identity-exploration.tar`,
`e2-e3-e6-generated-stories.tar`, `final-generative-migration.tar`, `-r2.tar` to `-r6.tar`
(states of the earlier same-day close-outs).

## Use of the host and of models

- Model usage: 38 036 tokens on `zai-coding-plan/glm-5.3-flash` (E4, probe and run), tools off.
  Everything else ran without a model.
- Legacy simulator: five Robot runs of 34 to 37 generated stories each, 6.5 min per run, and one
  by-hand run of the committed suites at close-out (55 tests, 67 s), each in its own network
  namespace (`tools/netns-exec`). A legacy run of another worktree was active at the same
  moment as the last one; the namespaces keep them apart and both passed. On 2026-12-07 the
  ladder added five firmware runs between 10:22 and 11:49 UTC: 207 story runs, 53.5 minutes
  in all (36 or 45 stories a run, 9 to 15.5 minutes).
- The `opencode serve` the rewrite harness started on port 4199 for E4 was stopped after the
  run; its state directory under `/tmp/opencode/e4` is removed after copying to
  `build/specgen/e4/`.

## Close-out state

- Worktree: tracked files as at `76d2683` (`git status`: only untracked `tools/specgen/` and
  `docs/research/experiments/`). Checked by hand at close-out, on that state: `validate_spec`
  0 / 114; `coverage.py` 113 / 259; `cargo test` in `rust` 1 passed; `compile_spec --check`,
  `gen_robot --check`, `port_map --check` clean; Robot target `spec` 55 tests, 55 passed; Robot
  target `legacy_sim` 55 tests, 55 passed, 67 s. Not run: the `rust_sim` target (needs a
  `specte-sim` build) and `gen_port_map --check` (reads the gate's outputs). `tools/gate.sh`
  itself was not run: the script says the supervisor calls it, not agents.
- Untracked in the worktree: `tools/specgen/` (8 files, tools and tests only), six experiment
  documents plus this report, the list of proposed backlog entries (17), three addendum documents
  and five patch files, everything else under the ignored `build/`.

## Addendum, 2026-12-07: recommendation 1 measured as a patch

The first recommendation (one initial state for both interpreters) was taken one step further
at 06:50 UTC, in a scratch copy of `76d2683`; the worktree was not touched. The patch
(`2026-12-06-generative-migration/gen-001.patch`, three lines added, six removed) makes
`tools/compile_spec.py` take the initial values from the harness's table instead of a copy
written by hand. With it the Rust model starts from the same 45 values as the Python model:

| generated stories in the Rust model | before | with the patch |
|---|---|---|
| differing expectations | 72 | 18 |
| stories | 26 | 13 |
| refused actions | 10 | 7 |

The 13 stories that remain are the three other classes of finding 5 (a mnemonic refused from
the main menu, the error alert's title, the first popup of addwallet) and need the fixes of
recommendation 9. The committed stories still pass in the Rust model (1 passed), the unit tests
and the three-way guard check are unchanged, `validate_spec` is 0 / 323. Details and limits:
`2026-12-07-initial-state-patch.md`. The patch applies cleanly to `76d2683`; the file it
touches and the tables are identical on `main` at `ede8a6a`.

## Addendum, 2026-12-07, second part: recommendation 9 measured as two patches

On top of GEN-001, in the same scratch copy, the three remaining classes were fixed with two
small patches (`gen-009-rust.patch`, 21 lines added and 12 removed in the Rust model;
`gen-009-python.patch`, one line in the Python harness). Measured:

| generated stories in the Rust model | before | GEN-001 | + Rust patch | + Python patch, tier regenerated |
|---|---|---|---|---|
| differing expectations | 72 | 18 | 10 | **0** |
| stories | 26 | 13 | 5 | **0** |
| refused actions | 10 | 7 | 0 | 0 |

All 209 generated stories (2 257 steps) now replay identically in the Python and the Rust
model. The committed stories still pass in the Rust model, the unit tests and the three-way
guard check are unchanged, `validate_spec` is 0 / 323. On the firmware simulator the same 20 of
37 stories pass and the same 17 fail; one failure changed its cause: `gen.029` now passes its
popup check (the device shows the warning popup) and stops because the legacy executor taps one
popup per request (new entry GEN-013). Details: `2026-12-07-model-fix-patches.md`. The three
patches wait for the owner's word; two of them touch files that judge the work.

## Addendum, 2026-12-07, third part: landed on main

With the owner's word, the three patches and two more fixes are on `main` as `6bea5bb` and
`4e8f9f2`, on top of `219f7b5`. They were applied and measured again in separate infrastructure
worktrees, as the repository rules ask: the full gate passed on both trees (61 of 61 stories on
the spec model, rust_sim and the legacy simulator; port map unchanged), and the nightly suite
passes 59 of 59 on each executor. The two fixes came out of the landings: with the initial values
shared, the Rust view model drew the word count in the PIN template's label of role `words`; and
the Rust model kept `{{file}}` on screen where the spec model shows an empty value.

One number of the two addenda before this one needs reading with care: "0 differing steps" of the
generated tier in the Rust model was measured by a test that compared a message by containment,
where the harness compares the exact text. With the harness's rule, 40 steps of 30 stories
differed before `4e8f9f2`; after it none of the 2 606 steps does. On rust_sim the 45 stories the
firmware can replay went from 38 to 43; on the firmware simulator 25 of 45 pass. The documents of
2026-12-06 measure `76d2683`; their numbers are those of that commit. Details:
`2026-12-07-landing-on-main.md`.

## Addendum, 2026-12-07, fourth part: what the landing taught

The session's records were read against what was measured afterwards; the result is
`2026-12-07-retrospective-generative-migration.md`. Three things came out of it and are on
`main` (`cd4a96c`, `767213d`):

- One command verifies a generated tier (`tools/specgen/verify_tier.py`): generate, validate,
  compile, the Rust model at every step, gen_robot, then the firmware-replayable stories on
  the spec model, rust_sim and the firmware simulator at the same time. In 10 min 41 s it
  reproduces every number of the hand runs: 0 of 370 stories fail in the Python model, 0 of
  2 606 expectations differ, 43, 43 and 25 of 45 on the three executors. Before it existed
  the tier had never run on the spec model, and it ran on rust_sim for the first time half
  an hour before the push.
- Whole snapshots of the two models are compared at every step
  (`tools/specgen/rust/snapshot_parity.rs`). Its first run found what no expectation names:
  the spec model never clears the popup flag after a host request (a reset on a branch that
  cannot run, `python/specter_harness/spec.py:407-408`). 127 of 2 856 snapshots differ, and
  the firmware traces side with the Rust model. No committed story expects `popup`, which is
  why the gate cannot see it.
- The measures of the improvement loop, taken on `main` the same way as the baseline of
  2026-12-06: the committed stories fire 118 of 272 transitions (102 of the 177
  simulator-testable, 57.6%; the baseline had 99 of 246, 92 of 173, 53.2%); with the
  generated tier added 178 of 272 (152 of 177, 85.9%).

Four changes to files that judge work are prepared as proposals on the branch
`infra/verify-proposals`, one commit each, for the owner's word: the popup flag (127 to 0
differing snapshots; the tier goes from 250 to 202 stories with the same 197 rows reached),
the message rule of the Rust story test (IMP-016), the line break in `tools/gen_robot.py`
(GEN-017) and one named network per story for the validator and the suites (GEN-015). On the
branch's tip the full gate passes (61 of 61 on three executors), the nightly suite passes 59
of 59 on each executor, and the ladder is clean. The backlog file carries GEN-018 to GEN-021.

A seventh experiment came out of the sixth (`2026-12-07-whole-button-lists.md`): the generated
stories with whole button lists hold between the two models (43 of 45 on the spec model and on
rust_sim) and kill 14 of the 15 applicable seeded defects instead of 12. On the firmware
simulator no story passes then, because the firmware lists the keys of its keyboards among
its buttons; without the keys 345 of 387 screen checks are equal, and the 42 left are six
classes of difference between the spec model and the firmware that no committed story sees
(GEN-022). The ladder reports the seeded-defect measure since `--defects` (commit `a8083b4`).

Pull request #13 was merged at 12:07 UTC as `7f74eff`, by the lane the owner asked to review
and merge after it verified the four commits in a worktree of its own. What it changes on
`main`: the two models agree on every whole snapshot (0 of 2,683 differ), the generated tier
has 202 stories (36 replayable on the firmware) and passes 35 of 36 on the spec model and on
rust_sim and 17 of 36 on the firmware simulator; the gate passes 61 of 61 on three executors
and the nightly tier 59 of 59 (the review lane repeated both on `96745e1` with the four
commits; `tools/specgen/test_identity.py` passes on `7f74eff`).

A correction to E7 followed. Of the 42 screen checks on which the firmware's button list
differed from the model's whole list, 32 were two properties of the harness's tracer
(`tools/legacy_sim/trace_sim.py`): it registered the two buttons of a pair twice, and it
listed buttons in the order the firmware creates them. Three commits fix both (pull request
#14, merged at 13:57 UTC as `0b71305` on the owner's word, after a measurement in a worktree of its
own: gate PASS, nightly 59 of 59, the ladder clean with the figures of `main`; on the new
traces 328 of 339 screen checks equal without the keyboard keys). Eleven remain,
between the spec model and the firmware or its card, among them the order of one spec row,
`pin.change.old`. The lesson is 2.10 of the retrospective: a difference between the model and
the device is read in both instruments, the comparison tool and the tracer, before it is
recorded as a difference of the device.

E8 (`2026-12-07-the-eleven-button-checks.md`) took the eleven checks one by one. Five are one
decision of the spec: the four text-input rows list no button where the firmware's keyboard
has Back and Done (commit `0b15e0b`, pull request #17, merged at 14:44 UTC as
`780ec59` on the owner's word: gate PASS, nightly 59 of 59, the ladder clean with the figures of
main, 333 of 339 button checks equal without the keys). Two waited on the Rust view model,
which filled a screen's button boxes in the order of the row (GEN-025): a rule that fills them
as they stand is measured as commit `9419828`, pull request #26. Four sit at differences
the landing document records.

## Addendum, 2026-12-08: the PIN row proposed, and `main`'s two models found disagreeing

The PIN row's order is proposed with a rule of the view model that needs no new data: the
boxes take a row's buttons in the order the boxes stand on the screen (pull request #26, not
merged). Measured twice, because `main` moved by eight commits of other lanes overnight: gate
PASS and nightly 59 of 59 both times; on the firmware 335 of 339 button checks equal without
the keys both times, which leaves the four recorded differences. The ladder was clean on the
first tree; on the second its Rust step is red, and a baseline on `main` `9b4e8ad` alone shows
the same two result files: since the model commits of 00:28 UTC the Rust model and the Python
model disagree after host requests (10 expectations on the sign review's title, 52
whole-snapshot fields: `popup` 37, `response` 15; `rust_sim` fails gen.030 in the generated
tier). The committed suites are green. This is the model lane's to decide (GEN-026).

Reading that measurement found two defects of the ladder, both now fixed (`a214e5d`): a result
file of an earlier run could be counted as the current one, and cargo stopped at the first
failing test, so the parity test did not run. A third is open (GEN-027): the whole-snapshot
parity takes its frames after each step and so never sees a popup that a host request opens
and closes within the step. Until it is fixed, a parity of 0 covers the frames after steps,
not what a device shows during a request.

**14:20 UTC: pull request #26 merged as `c41e4ac`**, on the owner's word, by the runbook's
merge procedure (retrospective 2.13). Measured a third time on the merge with `main` `59ac529`:
gate PASS, nightly 59 of 59, 0 of 2,481 expectations differ, 52 whole-snapshot fields differ
(`main`'s own), rust_sim 35 of 36, 335 of 339 button checks equal without the keys; the gate
on the merge with `main` as it stood: PASS. With the spec's two proposals and the view model's
rule, every whole-list difference between the spec model and the firmware that is not a
recorded difference of the device is gone: 4 of 339, all recorded. The model lane's `59ac529`
restored the sign review's title the same hour (GEN-026, half fixed; the 52 fields after a
host request are put to the owner's decision).

**15:16:45 UTC: the parity's blind spot closed (E9, GEN-027 done).** The whole-snapshot parity
compared only the frames after the steps; a host request is answered within its step, so the
screen it opens was never compared (66 of the 81 host steps of the tier open one). Since
`9b2ff89` a frame shown while the request is open is compared on both sides, with its own line
in the report: 66 frames, 0 fields differ in 0 stories. The frames after the steps keep their figures: 2,683 snapshots, 52 fields differ in 11 stories (by field: popup 37, response 15).
The check bites: one title altered by hand is named. The records of #26 went to `main` as pull
request #32 (`e7e8b5d`).

**`gen.029` has its cause (GEN-013, measured by hand).** The spec model answers a request for
a wallet whose key is not the device's two ways. Its one-shot path, by which the explorer
generates the story, walks through the warning and the confirmation and answers `success`. Its
two-phase path, by which the spec target answers the harness, opens the warning; after one
click the model stands on the confirmation with no answer and no longer counts itself inside
a request, so the driver returns an empty answer where the story expects `success`. After a
second click the wallet is added, but the answer is never set. The same request is what
`gen.029` fails on in every executor; the firmware simulator's own behaviour for it is not in
evidence. The fix is in two files that judge, so it waits for the owner's word.

**16:25 UTC: the generated tier on the board (E10).** On the owner's word, the 36 stories the
firmware simulator replays were driven on the STM32F469I-DISCO that runs the Rust port with the
real wallet (the mission window's image), over the console, each from a wipe and a reboot, with
the seat held through labgrid. **375 of 506 steps were judged by the device and none differed:
22 stories pass, 0 fail.** Seven stories stop at a step that needs an SD card; seven are not
judged for reasons in the board tool (it has no host request over the console; it trips on a text
entry on the port: GEN-029). The run cost the seat thirty-four minutes, seventeen of them lost
before it was watched, and it ended in a fault of this lane: three lines went to the console after
the seat had passed to the mission lane (retrospective 2.15, 2.16).

**16:35 UTC: the lane closed; where its evidence is.** This lane's worktrees
(`specte-rs-genmigrate`, `specte-rs-tier-board`) are removed on the owner's word ("we can merge
and clean up our old lane"). The evidence the documents of this lane cite under
`build/specgen/proposals/` then lives outside every worktree, on `ai-legion`, as
`/root/evidence/specte-rs/generative-migration/proposals/` (the same directories), with the eleven
snapshots beside it under `snapshots/`; the last, `final-generative-migration-r11.tar`, has sha256
`61c1ab162750d670bbac126f4e5aa13a159777d471a3b4de6b2cc250a13925cf`. Everything else under `build/` was reproducible and went with the worktrees.

**20:35 UTC: pull request #40 reviewed and merged; the board tool judges a request of the host
(GEN-029, done); what the tier's `backup` request turned out to be (GEN-030, for the owner's
word).** Pull request #40 (`model/lock-and-xpub`) was gated on its merge commit (`caf31a4`: integrity 0,
stories 0 of 120, Robot 61 of 61 on three executors, 2,506 Rust tests passed) and measured with the
whole ladder; it was merged as `fc23409` when its tree on `main` was the tree that was gated. The
ladder showed 30 steps of the tier on which the two models differed where none had, and every one is
the bare `backup` request: no request the legacy knows (`src/apps/backup.py` claims `bip39:`), put
into the tier by a literal in its generator and answered by the spec model, which names a command by
the first word of the request being its id. #40 is the first model to refuse it, as the firmware does.
E11 (`2026-12-08-board-tool-host-requests.md`).

GEN-029 is done. The fault of the text entry was in the crawler's step table, not in the port: E10's
line about the port was wrong and is corrected there. The request of the host goes over the console
command the device has had since #25; the story tool sends it and judges its answer. The device
crate's loopback is served as a console, so the board target runs without a board. Measured on the
board (seat held 21 min, after the mission lane's series had ended): **36 stories, 398 of 506 steps
judged by the device, 24 pass, 5 fail, 7 skipped for the SD card, none unjudged** (E10: 375 judged, 22
pass, 14 unjudged). gen.003 and gen.006 pass whole; the five stories of a request of the host are
judged and fail on the screen after it: the spec model keeps the prompt open, the port has answered
and closed it, as the legacy's source does (GEN-026). The answers match where a story expects one;
gen.029's wallet request for a key that is not the device's is answered `success`.

With the generator's requests corrected and the tier regenerated: 15 steps differ between the
models, all `bip39:`; the legacy firmware, on its simulator, shows the backup prompt for it, as the
Rust model does and the spec model does not. The spec model's rule is in a file that judges: it stays
as it is until the owner's word (GEN-030). The port answers `set_mnemonic` from a host, a call the
legacy has no app for: for the lane of the port.

Open: pull request #31, which needs `main` under it; GEN-013, GEN-026, GEN-028 and GEN-030 for the
owner's word.

**20:50 UTC: #43 merged (`295e436`); three pull requests gated and waiting for a word.** The board
lane's mission (#31, head `2a89127`, merges clean onto `main`, changes no file that judges) is gated by
its own lane and at work on a last verification; the keypad lane's #42 (the keys of the derivation and
numeric keypads; gate PASS on `4d8a423`, 2,511 Rust tests, 93 tests of the board crate) and #41 (the
theme's keypad for the derivation screen) ask the owner's word: #42 for the flash it takes (the wallet
firmware would have 3,728 bytes left, of 5,680) and for the Python model, which keeps refusing those
keys where no story can see it (GEN-031); #41 for the theme. The order that leaves each lane one merge
of `main`: #31, then #42, then #41.
**21:50 UTC: on the owner's word ("plan and execute when ready"), #31 and #42 merged; the profile
of the board is a proposal (#45); GEN-030's fix sized.** Pull request #31 (the firmware with the real
wallet on the board, and the journeys that judge it from the host) was gated twice. The first gate
stood on `main` at `8a8cc5e`; while the board crate was checked by hand, the mission window's
coordinator wrote its checkpoint to `main` (two documents). The guard refused the merge, the merge
was made again and gated again (PASS both times: integrity 0, stories 0 of 120, Robot 61 of 61 on
three executors, 2,506 Rust tests passed), and by hand: the board crate's 98 tests, its format, its
lint, and the console server of #43 against the loopback of that head (gen.001 9 of 9, gen.003 17 of
17, gen.002 at its request of the host as on every executor). Merged as `9bd08b0`. What it puts on
`main`: the wallet firmware links only at `opt-level = "s"` (the image the mission lane ran on the
board, the six journeys of the brief whole) and not at the board's default of `3` (3,680 bytes over).

#42 (the keys of the derivation and numeric keypads that no row of the flow tables takes, as the
legacy's screens act on them) was merged as `2b3ed1c` on its lane's final head, `e49e8c7`, which
the lane re-based on that `main` when asked (gate PASS: 2,511 Rust tests, the five of its rules; by
hand, the board crate's 99 tests, its format and its lint clean). Its lane's cold ladder gives the
lines of `main`: 2,471 steps, 15 differ between the models, all `bip39:`; 52 fields in 11 stories;
Robot 36, 35 and 18 of 37. What it leaves open is the Python model, which still refuses those keys
where no story can see it: GEN-031, for the owner's word.

The profile of the board is put to the owner as #45, gated and not merged: one line in the
workspace's manifest (`opt-level = "s"`), measured on four builds of one tree (the recorded answers
at `"s"`: 729,376 bytes of image, 1,367,776 left; the wallet at `"s"`: 1,584,772, 512,380 left; the
recorded answers at `3`: 852,368; the wallet at `3`: does not link), with the mission lane's
measurements of what `"s"` costs on the board (the journeys the same time, review and sign 11 %
shorter, the loading of a phrase 44 % longer). #41 (the theme's keypad for the derivation screen:
sixteen keys in four columns for "Enter derivation path", where the board showed no key at all)
was merged as `dad0090` at 22:06 UTC: its lane put `main` under it when asked (one conflict, in
the model's file, where it and #42 add a test) and called the head final; the gate says the compiled
spec is what the theme regenerates to (PASS: 2,512 Rust tests, the board crate's 99 by hand). The
keypad has not been seen on the panel by anyone: the gate replays no screen of the serial target.

GEN-030's fix is sized in its entry: the spec's table of the host's commands already carries each
command's prefix as the legacy's source has it (`backup`: `bip39:`); the model would name the
command by that prefix instead of by the first word of the request, and refuse what matches
nothing, as the firmware does. Two files that judge: a proposal for the owner's word.

Open: #45 (the profile of the board), GEN-013, GEN-026, GEN-028, GEN-030 and GEN-031 for the owner's
word; the derivation screen's keypad on the panel of the board, the first thing to look at when a
seat is taken.

**22:20 UTC: the keypad of the derivation screen seen, through the loopback's framebuffer; the label
`m/` of the legacy's screen missing from both models (GEN-032).** The keypad that #41 put in the
theme had been drawn by no eye: the gate replays no screen of the serial target. It was seen tonight
without the board, with the repository's own tool (`rust/board/tools/fb.py --loopback`): the loopback
device draws with the firmware's renderer on the host, and the tool reads the panel's framebuffer back
as the console's `!fb` gives it and writes the picture. On `main` (`af28caa`) the screen "Enter
derivation path" shows sixteen keys in four rows (1 2 3 and the left arrow; 4 5 6 `h`; 7 8 9 `/`; Back,
0, the clear key, OK), legible, nothing overlapping; the keys of #42 act on the entry, `1`, `h`, `/`,
`3`, `4` giving `1h/34` and the left arrow `1h/3`, and no other pixel of the panel moving. What the
picture shows and no instrument had: the label `m/` is not drawn. The table of screens gives it to that
screen (a label of role `prefix` at the left of the entry), the legacy's `DerivationScreen` shows it,
and both models give the state an empty list of labels, because the flows name none and the models take
their labels from the sections of menus only. So both models agree, the ladder is silent, and the panel
differs from the legacy's. The spec has no way to name a screen's fixed text; giving it one is a
decision on files that judge, in the defect of the custom derivation that is the wallet stack lane's
(#31's third decision): GEN-032, with the pictures. Not seen: the board's own panel (its flash was not
written tonight).

## Addendum, 2026-12-09: a request of the host named as the legacy names it (GEN-030, its first half); the derivation screen on the board's own panel

**11:53 UTC: the derivation screen seen on the board's own panel, through its console.** The seat
taken twice for a few minutes and released; nothing written, nothing reset. Three reads of the
framebuffer: the entry empty, `1h/34` after five keys, `1h/3` after the left arrow. The keypad of #41
is drawn on the panel and the keys of #42 act; the three pictures are the same files as the
loopback's of the night before (sha256 equal, byte for byte). So the label `m/` is not drawn on the
board either, and the entry stands centred: the finding of #72 holds for the panel, and no
instrument but the panel could say so. The board was left at its main menu, the picture as found
and the picture as left one file. The record, with the six pictures:
`2026-12-09-derivation-screen-on-the-board.md`.

**17:31 UTC: #91 merged (`549e920`): the spec model of Python names a request of the host as the
legacy's apps do, and refuses what is no mnemonic.** The first half of GEN-030. Three rules: a
command is said by the first word of the request being the prefix its row gives; what the legacy
detects by its payload goes by the legacy's reading of it; and what no app takes is tried as a
mnemonic by the bip39 of the firmware, else refused with the legacy's error and no screen. Ten known
answers, each citing its line. Measured on four tiers: the fifteen differing steps of the Rust
model, all `bip39:`, are none on the branch, on the `main` of the morning as on that of the
evening; the 45 differing snapshots taken during a host request are none; the 52 fields that
remain are the same fifty-two before and after, which is GEN-013. The full ladder on the branch
found two things and left them as issues: #88, four places where a model departs from the legacy's
host loop, and #89, the spec names a mnemonic prompt where the legacy's backup app shows a prompt
with the table of the mnemonic in it. The gate ran twice, `main` moving under the first; the
second, on `da0e19c`, is the one the merge rests on, its thirteen suites read by hand. And the
entry's second half is found open: a host's `set_mnemonic` is answered `success` by both models
where the legacy refuses it, the command living only in the calls between apps. The record, with
the four runs, the full ladder and both gates beside it:
`2026-12-09-host-commands-by-their-prefix.md`.

## Addendum, 2026-12-09, evening: GEN-030's second half and two more fixes of the request of the host (#99, #106, #107)

Three pull requests of the research lane were merged between 18:40 and 19:31 UTC, each one
bounded change with a known answer that fails without it, each on a gate read line by line and
on a ladder.

#99 (the issue #92, found by the probe experiment of IMP-008): the spec model of Python kept
the frame it had pushed under a request of the host that opens no screen, so Back after
`fingerprint`, `listwallets` or `getlabel` returned to the screen it had left. One line on
that path pops it. Three known answers, each failing on the model as it was; the instrument of
the experiment shows the before and the after on the same tree. Merged as `33ae3ed`.

#106 (the last line of #88, and the second half of GEN-030): a host's `set_mnemonic` was
answered `success` with no screen by both models, where the legacy refuses it, no app of its
own having the prefix and the command living in the calls between apps. The spec model now
learns from the table that a row given to the calls between apps names no request of the host;
the Rust model names the command apart, and reads a request without a name by its first 40
bytes, as the wallets app of the legacy does. Eleven known answers of the spec model, three
of them failing before the change, and two of the Rust model, both failing. Merged as
`2d6ace0`. With it the three
parts of the success criteria of GEN-030 hold, and the entry is `done`.

#107 (the issue #93): the Rust model reported, for a request a story made a second time, the
popup of the first. It now looks for the popup from where the request began. One known answer,
the story `host.setlabel`, failing before the change with the issue's own line. Merged as
`253947a`.

The three ladders, one tier each time, gave the same figures: 2,479 steps, none differing
between the models, the 52 snapshot fields of GEN-013 unchanged. None of the three exercised
the change it was run for, and the evidence on each request says so: the proof of a change is
its known answer and the gate. The gates: 2,525, 2,527 and 2,528 Rust tests passed, growing
by the tests of the requests; 0 of 124 stories failed on the spec model; 65 of 65 on each of
the three executors. The record, with the three ladders and the three gates beside it:
`2026-12-09-three-fixes-of-the-host-request.md`.

Still open from the day: #89 (the screen of the backup prompt), three lines of #88, and
GEN-032, which waits on the shape the spec should give a screen's fixed text.

## Addendum, 2026-12-09, night: the backup prompt and its refusal (#115, #117, #118)

Three pull requests of the research lane were merged between 20:27 and 21:05 UTC. The record,
with the gates and the ladders in its directory, is
`docs/research/experiments/2026-12-09-the-backup-prompt-and-its-refusal.md`.

#115 (the issue #89): the spec said the backup prompt was the screen `mnemonic_prompt`; the
backup app of the legacy makes a `Prompt` and adds the table of the words to it. The state
`prompt.backup` now names the screen `prompt`, which gains an optional widget of the role
`table`, drawn by the Rust view model on that state only. A committed story, `host.backup`,
sends `bip39: <phrase>` twice, Cancel and Confirm, and passes on the spec model, on the Rust
simulator and on the legacy simulator. Merged as `86b15b2`.

#117: the legacy map, a fourth generated file the gate does not check, written again after
#115 merged with a review unread that had named it. Merged as `14f8732`.

#118: the spec model refused the words of no request but an import; it opened the backup
prompt for words that make no key. It refuses them now before any screen, with the line the
firmware answers, `error: Invalid mnemonic!`, which its story asks of the legacy simulator in
every gate. The row of the command had the line wrong; a first commit trusted the row and was
corrected on the branch before the request was opened. Merged as `6cbeeca`.

With them the third of the "three answers" of GEN-030's criterion is the spec model's; the
backlog's entry says since when. Two lines found on the way are on #88: five error lines of
the command table written in the same wrong shape and not measured, and the Rust model judging
the words of a `bip39:` request by their count.
