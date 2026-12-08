# The eleven button checks between the spec model and the firmware

Experiment E8 of the generative-migration session, 2026-12-07, 14:04 to 14:50 UTC.
Written on `main` `8faf317` (after pull request #14); the spec decision proposed here is the
commit `0b15e0b` on the branch `infra/spec-buttons-faithful` (pull request #17, merged at 14:44 UTC as
`780ec59` on the owner's word).

## Question

After the tracer was fixed (#14) and the comparison tool was corrected, 11 of 339 screen
checks of the 36 firmware-replayable stories differ between the spec model's whole button
list and the firmware's. Is each one a defect of the spec, a difference of the firmware, or a
recorded difference, and what does deciding change?

## Method

1. Each class read where it is decided: the spec's tables (`spec/flows/*.json`,
   `spec/screens.json`, `spec/menus.json`), the spec model (`python/specter_harness/spec.py`),
   the Rust view model (`rust/model/src/lib.rs`), the firmware's source
   (`/root/src/specter-diy` at `8eab8c3`) and the landing document.
2. Every decision that changes the spec written as a commit on a branch of its own. The gate
   decides first.
3. What passes the gate is measured as before: the nightly tier on the three executors, the
   ladder with `--defects` (`tools/specgen/verify_tier.py`), and `tools/specgen/button_diff.py`
   on the traces of the ladder's firmware run with the tier in the whole-list form.

## Result

**Where the spec model's buttons come from.** `_buttons_of` (`python/specter_harness/spec.py`)
returns the `buttons` of the state's row, or the items of its menu. Nothing comes from the
screen's template. So the model's whole button list is a property of the row alone.

**Class by class.**

| class | checks | where it is decided | decision |
|---|---|---|---|
| the device shows Back and Done on a text-input screen, the model lists no button | 5 | the spec | four rows list no button; the recovery rows list the keys of their keyboard that carry a word. The rows should list theirs: `0b15e0b`, merged as `780ec59` |
| `pin.change.old`: the model lists `Next, Cancel`, the firmware draws Cancel on the left | 2 | the spec, and the Rust view model | the row should list Cancel first. Proposed with a rule of the view model, `9419828`, pull request #26 (below) |
| "Select a file": the model lists a key file, the device offers Cancel only | 1 | the firmware, or its store | a difference of state after a save, recorded in the landing document; not a difference of buttons |
| different buttons on both sides | 3 | the firmware | recorded differences: Back on the recovery screen (gen.031, gen.032), the rename flow (gen.009) |

**The text-input rows.** The firmware's text keyboard has Back and Done as keys of its last
row (`CHARSET`, `src/gui/screens/input.py`); the spec's own template for the screen says so
(`spec/screens.json`, `input`, the keyboard's `keys`: " Back", "[    space    ]", " Done").
The recovery rows list " Back", "Next word" and " Done" as their buttons; the four rows of
the text-input screen (`input.passphrase`, `wallet.name_input`, `storage.name`, `wallet.rename`)
list none, although every story that types a name clicks Done. Commit `0b15e0b` lists
" Back" and " Done" on the four rows and regenerates the compiled spec.

Measured on `0b15e0b`:

| check | result |
|---|---|
| `tools/gate.sh` | PASS: 61 of 61 on the spec model, on `rust_sim` and on the firmware simulator; `cargo test` 13 + 1 + 1 |
| nightly tier | 59 of 59 on the three executors |
| ladder, `verify_tier.py --defects` | `Verdict: clean`, exit 0: 0 of 322 stories fail in the Python model; 0 of 2,481 expectations and 0 of 2,683 whole snapshots differ; 202 stories, 2,481 steps, 36 firmware-replayable; mutants: 8 and 12 of 15 die; 35 of 36 on the spec model, 35 of 36 on `rust_sim`, 17 of 36 on the firmware simulator: the figures of `main` |
| the firmware's button lists, `button_diff.py` | 339 screen checks: without the keyboard keys 333 equal (328 on `main`); the class of the text-input screens is gone; the 6 left are 3 at recorded differences, the order of `pin.change.old` (2) and the file list of "Select a file" (1). With the harness's whole list 203, unchanged: the firmware lists the keys of its keyboard |

**The PIN row, and why it stays.** The firmware creates `next_button` first and
`cancel_button` second, and `align_button_pair(cancel_button, next_button)` puts the first on
the left: the screen shows Cancel, then Next. The row lists them in the order of creation.

The attempt (two commits, `a96de92` then `8d6b5b7`, dropped from the branch; patches under
`build/specgen/proposals/specbuttons/`) was refused by the gate three times, in about six
minutes:

1. With the row reordered, `view_model_tests::pin_screen_with_cancel_shows_the_button_pair`
   fails: the view model had drawn Cancel at x 20 and Next at x 250; now it drew Cancel at x
   250 and Next at x 20.
2. The test's assertion is right and needs no change. It asserts the template's boxes in
   their order: Next's box, then Cancel's. The view model's rule is the one that matters:
   `snapshot_widgets`, arm `("btn", _)` of `rust/model/src/lib.rs`: "buttons of the state fill
   the template's button boxes in order". The first button of the row goes into
   `next_button`'s box, which takes the right half when the state has `with_cancel`; the
   second goes into `cancel_button`'s box on the left. Cancel stood on the left only because
   the row listed it second.
3. Pairing a button with its box by its text is not possible with what the compiled spec
   carries: `tools/compile_spec.py` keeps a box's `role`, `type`, `box` and `optional`, and no
   `text` for it. An uncommitted attempt at pairing by text is kept as a patch; it compiles
   and changes nothing, because there is no text to pair with.

So the order of a row is an interface of the Rust view model today. Listing Cancel first
needs a rule there first. Two candidates, for the owner: keep each box's `text` in the
compiled spec and pair by it, falling back to the order; or a rule by role
(`next_button`, `cancel_button`).

**Follow-up, 12-07 14:47 UTC to 12-08 03:26 UTC: the boxes are filled as they stand.** A third
rule needs no new data. A row lists its buttons as they stand on the screen, top to bottom
then left to right, and the boxes take the row's buttons in that order (a stable sort; boxes
at one position keep the template's order; a box left without a button is not drawn, as
before). The template's order stays the firmware's order of creation; only the pairing
changes. One commit: the rule in `snapshot_widgets`, the row `pin.change.old` listing Cancel
first, the compiled spec regenerated, and the test, which keeps its assertion and adds the
order of the row. It was `3a4c578` on `main` `780ec59`, and is `9419828` rebased without
conflict onto `9b4e8ad`. Pull request #26: the owner's word at 12-08 04:54 UTC ("review and
merge"); measured a third time on the merge with `main` `59ac529` (`8713806`, 04:57 to 05:18
UTC: gate PASS, nightly 59 of 59 three times, 0 of 2,481 expectations differ, 52 whole-snapshot
fields differ, `main`'s own, rust_sim 35 of 36, 335 of 339 button checks equal without the keys)
and on the merge with `main` as it stood at 14:16 UTC (`95aeff0`: gate PASS); merged at 14:19
UTC as `c41e4ac`, by the research lane, by the procedure of `docs/coordination/README.md`.

| measured on | gate | nightly tier | ladder | the firmware's button lists |
|---|---|---|---|---|
| `3a4c578` (`780ec59` and the commit), 12-07 14:49 to 15:12 UTC | PASS, 61 of 61 three times | 59 of 59 three times | `Verdict: clean`: 0 of 322 stories fail, 0 of 2,481 expectations and 0 of 2,683 whole snapshots differ, mutants 8 and 12 of 15, 35, 35 and 17 of 36 | 339 checks: 335 equal without the keys; the order class is gone; 4 left, all recorded |
| `9419828` (`9b4e8ad` and the commit), 12-08 02:46 to 03:00 UTC | PASS, 61 of 61 three times | 59 of 59 three times | the Rust step red: the expectations test exits 101 on 10 steps of 5 stories; with both Rust tests run, 52 whole-snapshot fields differ; `rust_sim` fails gen.029 and gen.030. **`main` `9b4e8ad` alone gives the same files** | 339 checks: 335 equal without the keys; the same 4 left |

**What the second measurement found on `main`, not in this commit (GEN-026).** Since the model
commits of 12-08 00:28 UTC (`9b4e8ad`: the wallet behind the device is a trait, with the
recorded answers as its default) the Rust model and the Python model disagree after host
requests. The stories expect the sign review popup's title `Inputs:\n{{inputs summary}}` (the
Python model keeps the placeholder as written, as both models did the day before); the Rust
model shows `Inputs:\n`: 10 steps of gen.030, 067, 112, 147 and 202. After a request the
Python model shows the popup still up and no answer; the Rust model shows it gone and an
answer (`success`, `error: User cancelled`): 52 fields in 11 stories, `popup` 37 and
`response` 15. The committed suites are green (the gate, the nightly tier); the generated tier
sees it. The commit of pull request #26 adds none of it.

## Limits

- The spec's tables are the owner's: `0b15e0b` was a proposal with its measurement until the
  owner's word of 14:43 UTC put it on `main` as `780ec59`.
- One measurement of one commit; the ladder regenerates its tier from a cache of its own, so
  the stories compared are those of that run.
- 36 stories reach the firmware; the four other classes are not changed by this experiment.
- The PIN row's order was attempted under a deadline and dropped, then proposed with a rule
  of the view model (pull request #26, merged as `c41e4ac`); the dropped patches are a record,
  not a proposal.
- The second measurement was taken eleven and a half hours after the first, on a `main` eight
  commits further. It shows that the commit adds no difference to what `main` does; it does not
  show that `main` is clean (GEN-026).
- Two defects of the ladder turned up while the second measurement was read (GEN-027): a result
  file of an earlier run could be counted as the current one, and cargo stopped at the first
  failing test, so the parity test did not run. Both are fixed in `a214e5d`. A third was closed the
  same day (E9, `9b2ff89`): the whole-snapshot parity took its frames after each step, so a
  popup that a host request opens and closes within the step was compared by the expectations
  only; a frame shown during the request is compared since then.

## Steal these five

1. A row's `buttons` is the spec model's whole button list: `_buttons_of` reads the row and
   the menu, never the template. A key that carries a word is a button where the row says so.
2. The Rust view model filled the template's boxes in the order of the row, and the compiled
   spec carries no text for a box: the order of a row was load-bearing. The rule that frees it
   fills the boxes as they stand (`9419828`, pull request #26).
3. The gate decides first, and its failure's own lines are read before anything is changed:
   today the test was "fixed" once in the wrong direction before its left and right were read.
4. A difference of state is not a difference of buttons: "Select a file" was in the landing
   document before it was counted here.
5. Under a deadline, keep the commit that is clean and record what blocks the other, exactly:
   the file, the arm, the test's name.
