# Landed on main: two model commits on top of 219f7b5

Third addendum to the final report, after `2026-12-07-initial-state-patch.md` and
`2026-12-07-model-fix-patches.md`. The owner's word came in the session of 2026-12-07: apply the
patches, merge into main if appropriate, then, with a second word, commit the documents and push. Runs
07:25 to 08:17 UTC and 09:22 to 10:05 UTC on ai-legion.

## What landed

| commit | `6bea5bb` model: one initial state for both models, and the Rust model aligned on three paths (GEN-001, GEN-009) |
|---|---|
| | `4e8f9f2` model: an empty value fills its placeholder, as in the spec model |
| base | `219f7b5`, the tip of `origin/main` at 09:22 UTC |
| files | `tools/compile_spec.py`, `python/specter_harness/spec.py`, `rust/model/src/lib.rs`, `rust/model/spec.json` (regenerated) |

### Why it was measured twice

`main` moved twice under this work. First to `d40c9ca` (the six spec fixes of IMP-020): the
patches were applied again on that base in an infrastructure worktree, measured (07:25 to 08:17
UTC), and fast-forwarded into the local `main` as `6661081`, not pushed. Then `origin/main`
moved on its own, to `219f7b5`: nine commits (research documents and tools, `tools/status.py`,
`tools/supervisor.py`, and the two generated maps) on a line that does not contain `6661081`.
The local `main` and `origin/main` had diverged. Only `main` and the research branch contained
`6661081`, so it was re-based onto `219f7b5` in a fresh infrastructure worktree
(`infra/landing-gen-001`), with the same four files, and everything was measured a third time
(09:25 to 09:55 UTC). None of the nine commits touches the spec, the harness, the Rust tree or the
gate's own scripts.

### Two fixes that came out of the landings

**The PIN screen's `words` label (in `6bea5bb`).** With the 45 initial values, a test that exists
on `main` and not on `76d2683` failed: `view_model_tests::pin_screen_masked_area_and_shuffled_keypad`.
The `pin` template has an optional label whose role is `words`; the view model drew "the state
variable of that name" there, and `words` is the word count, so the PIN screen drew a "12". A
label of a role now shows a text variable only
(`2026-12-06-generative-migration/gen-014-view-model-words.patch`). No other role of any template
shares a name with a default variable.

**An empty value kept its placeholder (in `4e8f9f2`).** The generated tier had never been run on
rust_sim. Run there (09:33 UTC), 38 of its 45 firmware-replayable stories passed; six failed on
one thing: the Rust window showed "Extended public key is saved to the file:\n\n{{file}}" where
the spec model shows the text without a file name. `lookup()` in `rust/model/src/lib.rs` treated
an empty string as a missing variable, so `{{file}}` stayed on screen; the spec model fills a
placeholder with the value, an empty one too, and leaves it visible only for a missing, null or
list variable. Seven of the 45 initial values are empty strings (`account_input`, `file`,
`new wallet name`, `passphrase`, `recover_text`, `rename_text`, `wallet.name`).

**A correction to this session's own numbers.** The Rust differential test of the generated tier
(`build/specgen/rust-tests/generated_divergences.rs`) compared a message by containment, where the
harness compares the exact text. So "0 differing steps" in the two addenda before this one and in
the first version of the first commit's message was measured with a weaker rule than the gate
uses. The test now uses the harness's rule. Measured with it on `219f7b5` plus the first commit:
40 steps of 30 stories differ, all of the empty-value kind (20 "{{Mnemonic|Data}} is saved as",
10 "Public keys are saved to the file:", 5 "File was successfully saved under:", 5 "Extended
public key is saved to the file:"); with the second commit: 0 of 2 606 steps.

## Checks on the trees that landed

| check | first commit alone (`219f7b5` + `6bea5bb`) | with the second commit (`4e8f9f2`) |
|---|---|---|
| `tools/gate.sh` (all), in the infrastructure worktree | **PASS** | **PASS** |
| spec integrity | 0 failed of 120 | 0 failed of 120 |
| Robot spec, rust_sim, legacy_sim | 61 of 61 each | 61 of 61 each |
| Rust model tests | 13 + stories 1 passed | 13 + stories 1 passed |
| port map | unchanged (91 of 148 rows done) | unchanged (91 of 148 rows done) |
| nightly suite (59 stories) | 59 of 59 on each executor | 59 of 59 on each executor |

### The generated tier on the second commit's tree

The tier was regenerated on the merged tree with the explorer's network fix (below): 250 stories,
2 606 steps (45 replayable on the firmware, 50 model-only, 155 spec-only), in 377 s.

| executor | result |
|---|---|
| `validate_spec` with the tier | 0 failed of 370 |
| Rust model against the spec model, exact messages | 0 refused actions, 0 differing steps (40 in 30 stories before the second commit) |
| Robot rust_sim, 45 stories | **43 of 45** (38 of 45 before the second commit) |
| firmware simulator, 45 stories | **25 of 45** |

What the two rust_sim failures are: `gen.012` stops on a Robot argument error, a button label with
a line break ("Single Native Segwit\nm/84h/1h/") that `tools/gen_robot.py` writes as a line break
in the list literal; `gen.035` stops on "Device is busy", the rust_sim session's one tap per host
request (the limit of GEN-013, on this executor too).

### What the 20 firmware failures are

| what | stories |
|---|---|
| a file name or other text the model keeps as a placeholder or leaves empty, where the firmware shows it: the saved-file alerts, `{{name}}`, `{{inputs summary}}` | 9 (`gen.006`, `012`, `014`, `018`, `022`, `025`, `027`, `036`, `037`) |
| the list of files ("Select a file"): the model lists `Default`, the device offers only Cancel | 2 (`gen.004`, `007`) |
| the text of the `Error!` alert after a host setting is confirmed | 2 (`gen.008`, `045`) |
| Show recovery phrase from the settings menu: the model shows the phrase, the device stays in the menu | 1 (`gen.010`) |
| Back on the recovery screen with the phrase typed: the model opens the leave dialog, the firmware stays on the screen | 2 (`gen.041`, `042`) |
| Change PIN, Cancel on the old-PIN screen or OK after a wrong old PIN: the model shows the settings menu or the PIN screen again, the firmware the main menu (finding D3) | 2 (`gen.043`, `044`) |
| a rename left with Back, then a second Back in the wallet list: the model stays in the list, the firmware returns to the main menu (finding D1) | 1 (`gen.011`) |
| the legacy executor taps one popup per host request (GEN-013) | 1 (`gen.035`) |

None of them comes from these commits. The first landing run (08:15 UTC, on `6661081`) had 23 of
45; seven of its failures were the generator's (below).

### A fix to the generator, not to the repository

The setups the explorer takes from the committed stories of IMP-020 carry no network, so the
model ran on mainnet while the Robot suites start the device on regtest: seven stories expected
"Switch network (Mainnet)". `tools/specgen/explore.py` now pins `regtest` on every such setup.
With the tier regenerated, two of the seven pass (`gen.005`, `gen.009`) and five get further and
stop on differences of the table above. The repository-side question (validate_spec and the Robot
suites run such a story on different networks) is GEN-015.

What the firmware run shows for the landed changes: `gen.002` (the imported-mnemonic popup from
the main menu) passes; `gen.023` (Application error), `gen.028` and `gen.047` (Host error) pass
with the titles that come from the rows; `gen.034` (addwallet of a foreign wallet, Cancel) passes,
and `gen.035` (Confirm) passes the popup check and stops on the one-popup limit of the executor.

## State after the landing

- `main` and `origin/main` at the documents commit that follows `4e8f9f2`; the local `main`
  checkout was moved from the unpushed `6661081` to that line; its own uncommitted documents were
  not touched.
- The research worktree `/root/src/worktrees/specte-rs-genmigrate` is on the same commit; the
  patches are applied there too.
- The infrastructure worktrees and their branches are removed (nothing in them is outside `main`).
- The tools of this session (`tools/specgen/`, eight scripts) are not committed; the documents
  name them as the way to reproduce, and they are in the research worktree.
- Artifacts: `build/specgen/landing-6661081/` (first landing run), `build/specgen/main6661081/`
  (its tier), `build/specgen/landing-2/` (second landing run: tiers, Rust outputs, Robot outputs,
  gate and nightly logs).

## Limits

- The nine commits of `219f7b5` were taken as they are; only their interaction with these two
  commits was measured (the gate and the nightly suite).
- The 20 firmware failures are differences between the spec model and the firmware that exist on
  `main` whatever these commits; they belong to GEN-003, GEN-008, GEN-013 and GEN-015.
- `cargo` keeps one target directory for every worktree of this host (`/root/.cargo-target`), so
  the `specte-sim` binary that a rust_sim run starts is the one built last by any lane. The
  binary was checked for the new initial values before each run; a lane that builds elsewhere
  during a run would not be noticed.
