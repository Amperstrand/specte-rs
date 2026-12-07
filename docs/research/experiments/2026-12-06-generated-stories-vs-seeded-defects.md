# Generated stories against seeded defects: do they notice what the committed stories miss?

Experiment 6 of the generative-migration program, after `2026-12-06-model-exploration.md`
(E2). Run 2026-12-06 22:00 to 22:25 UTC on ai-legion, worktree branch
`research/generative-migration` at `76d2683`. Uncommitted; new files only:
`tools/specgen/mutate.py`, this document, `build/specgen/mutation.{txt,json}`.

## Question

IMP-008 (`2026-12-06-seeded-defects.md`) injected defects into the spec and found that the
committed stories notice only some of them: 7 of 13 survived every story (at `2e0ddf8`, 99
stories). Do the stories the explorer writes (E2) notice those, and which expectation makes
the difference?

## Method

- **Defects**: the 24 definitions of the improvement session's tool
  (`docs/research/experiments/seeded_defects.py`), reused unmodified. Each one edits a copy of
  the tree. Nine of them (SD-07, 15 to 20, 23, 24) edit the Python harness or the Rust model by
  searching for source lines; at `76d2683` the harness no longer contains those lines for eight
  of them (`anchor not found`, SD-15, 16, 17, 18, 19, 20, 23, 24). They are left out. SD-07
  also edits `rust/model/src/lib.rs`; that edit is applied and not evaluated here.
- **Mutant trees**: for every mutant a fresh copy of `spec/` and `python/specter_harness/` under
  `/tmp/opencode/mutants/`, edited by the defect function, loaded by a fresh interpreter. The
  worktree itself is never edited.
- **Checks per mutant**, all in the Python model:
  1. the integrity check of `tools/validate_spec.py` (states reachable from boot, and so on);
  2. the 114 committed stories with the harness's check;
  3. the 209 generated stories with the same check;
  4. the 209 generated stories again, with the harness's check plus the whole button list.
     The harness treats a `buttons` expectation as a subset test: a button that must not be there
     is never reported. The stories carry the subset form because the exact form would fail on
     the firmware wherever it draws more on the screen (a keyboard, for instance). The fourth
     check compares the list the unmutated model shows with the list the mutant shows.
- A mutant is killed by a tier when at least one story of the tier fails. The unmutated tree is
  run first: no tier reports anything.
- Cost: 0.4 s per mutant for all 323 stories three times over.

Reproduce: Put the generated tier back first (`cp build/specgen/generated.json spec/stories/generated.json`; at close-out it is kept under `build/`, see the report). `.venv/bin/python tools/specgen/mutate.py --defects build/specgen/e6-input/seeded_defects.py --json build/specgen/mutation.json` (a copy of the improvement session's tool is kept there)

## Result

15 mutants apply. The committed stories kill 8. The generated stories kill 12; with whole
button lists 14. The one left is equivalent in the model.

| id | defect | committed | generated | generated, exact buttons | killers that replay on the firmware |
|---|---|---|---|---|---|
| SD-01 | wipe prompt: Confirm does nothing | alive | 4 | 4 | 0 (the simulator ends on a wipe) |
| SD-02 | wipe prompt: Cancel wipes | 1 (`edge.020`) | 5 | 5 | 1 |
| SD-03 | a confirmed wipe keeps the secrets | alive | 4 | 4 | 0 |
| SD-04 | 'Blinding key' offered on every network | alive | alive | **187** | 33 |
| SD-05 | extra button 'Wipe device' on the home menu | alive | alive | **187** | 33 |
| SD-06 | a mismatching PIN confirmation is accepted | 1 | 3 | 3 | 0 |
| SD-07 | USB `fingerprint` answers `00000000` | 1 | 5 | 5 | 1 |
| SD-08 | Cancel on the transaction prompt signs | 1 | 5 | 5 | 1 |
| SD-09 | Cancel on the sign-message prompt signs | 1 | 5 | 5 | 1 |
| SD-11 | home menu title changed | 70 | 187 | 187 | 33 |
| SD-12 | 'Show recovery phrase' offered without a key | alive | alive | alive | equivalent |
| SD-13 | no wipe after too many wrong PINs | alive | 2 | 2 | 0 (needs a device with one attempt left) |
| SD-14 | 'Wipe the device' does nothing | 2, and the integrity check | 5 | 5 | 1 |
| SD-21 | wipe prompt text shortened | alive | 5 | 5 | 1 |
| SD-22 | wrong number on the PIN alert | 1 | 8 | 8 | 2 |

The seven that survived every committed story (IMP-008 and IMP-021): SD-01 and SD-03 are killed
by stories that continue after the wipe (the next screen is the wrong one, or the right one with
the wrong title); SD-13 by the two stories that start with one attempt left; SD-21 by the
stories that check the prompt's text; SD-04 and SD-05 only by the exact button list; SD-12 by
nothing, because its guard is `has_show_mnemonic`, a capability flag that is always true in the
model, so the mutant changes no screen of the model. (The model's Settings menu offers 'Show
recovery phrase' to a device without a key. The firmware never shows that menu to such a
device; the spec reaches it only from the `device` setup of the explorer, not from first boot.)

Where SD-02 was reported alive by IMP-008 (99 stories at `2e0ddf8`), one committed story
(`edge.020`) kills it at `76d2683` (114 stories).

### What makes the difference

| expectation | kills | in the generated stories since |
|---|---|---|
| screen after an action nobody continued to | SD-01, SD-03 | the explorer's first paths run through the wipe |
| title after an action | SD-03 | same |
| alert and prompt text (`message`) | SD-21, SD-22 | E2: expectations now carry the text of prompts and alerts |
| host answer of a command without a screen (`response`) | SD-07 | E2: the three table-only commands are in the stories |
| the whole button list | SD-04, SD-05 | not in the stories: the harness's `buttons` is a subset test |

## Limits

- Model level only. A kill means: the Python model, fed with the mutated tables, no longer
  shows what the unmutated model showed. It proves the stories would notice a wrong change to
  the spec, not that the firmware would.
- Of the 209 generated stories, 37 replay on the firmware simulator; the kills by the other
  172 are available to the spec and Rust executors only.
- 8 of the 24 defects could not be applied (stale source anchors in the borrowed tool).
- Exact button lists were evaluated by the mutation tool, not by the stories. To have them in a
  suite the stories need `buttons_exact` and the other executors must agree on what is drawn;
  on the firmware simulator they do not yet (E2, class F6: the recovery screen's keyboard).
- Equivalent mutant SD-12 shows a limit of the model, not of the stories: a guard on a constant
  flag cannot be tested.

## Proposed changes (not made)

1. Generate the gate's edge stories with the explorer, not by hand: 12 of 15 defect classes
   against 8 (14 of 15 with whole button lists), for two minutes of model time.
2. Add `message` and table-only `response` expectations to the hand-written stories' style, or
   let the recorder take them from the model (E2 does).
3. For menus with guards, write `buttons_exact` in the stories and teach the Robot keyword to
   compare exact lists on the spec and Rust executors (where the list is complete) and a subset
   on the firmware.
4. Replace `has_show_mnemonic` on 'Show recovery phrase' with a condition on a loaded key, or
   document that the flag is a constant in all models.
