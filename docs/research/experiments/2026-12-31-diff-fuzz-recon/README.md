# The reconciliation of `touch_seq.rs`, measured (SPECTER-DIFF-FUZZ leg 3, 2026-12-31)

Charter specte-rs#442 c8249448863; session amperstrand-ops#761 (leg 3, successor of
ses_d336fd52bffemB6cEYoANOZOhP). Shadow mode: nothing merged, no gate touched.

## What was wrong

The executor's own `{"cmd":"screen"}` query after every fingerless step set the device's
`finger_unread` (`shown`, session/panel.rs), so no directed tap of the touch tier ever landed.
It was found three times on 2026-12-31 and fixed twice in the same file with the same two lines:

- #654 `e5b5be6` (plants): one empty reading of the panel after the query in `observe`, and
  `finger_down = false` on `reset`;
- #653 `83e434a` (touch oracle): the same two lines, other comments.

## What was done

Branch `qual/specter-diff-fuzz-recon-20261231` = the lane head `9487662` (merged with main) plus
five merges, one per package:

| merge | package | PR | head merged |
|---|---|---|---|
| `b99f9dd` | plants | #654 | `2bf7f2c` |
| `97150f0` | legacy touch oracle — **one** fix of `touch_seq.rs` | #653 | `fde32da` |
| `13786b4` | pins (the lockfile change is this commit's) | #652 | `7876fe0` |
| `29aa872` | the real wallet | #655 | `3118358` |
| `16ad65e` | Robot candidates | #656 | `3fe3649` |

- `rust/board/device/examples/touch_seq.rs`: the two conflict hunks (comments only) resolved to
  one implementation; with comments stripped the file is byte-identical to #654's and to #653's.
  Each measurement is cited once (toracle-7; diag2-1 and plants-1b). The wallet's rewrite of the
  file (+796/−28) merged around the fix without conflict; both lines are in the result once.
- `tools/differential/touch.py`: merged by git without conflict — the plants' invariants and
  directed cases (`violations`, `generate`, `sequence_of`) and the oracle's `check`, `shrink`,
  `tally`, `main` touch different functions, and both diffs against `bf67df2` are in the result
  whole. The legacy stand-in already takes the `host` event of the plants' new directed case
  (`touch_oracle.py:680`).
- **Why a new branch and not the lane branch:** #652–#656 are stacked with the lane branch as
  their base. A push that makes each draft's head an ancestor of that base makes GitHub mark the
  five drafts merged by itself — that is the fold-in, which waits for the owner's review. The lane
  branch (`9487662`) and the five drafts are untouched; the fold is the owner's call (#761).

## Measured — `recon-a`, on `2f51d22` (= the lane head + plants + oracle)

HP job host, image `golden-specte-diff-fuzz` (v1, `494e2374…`), oracle identity `fa39eb7f…` /
`1b6b06e0…` MATCH in every job, 6 vCPU / 6144 MB, **0 egress decisions** in each of the three
(`*.egress.log`). Queued 19:37:22Z, ended 19:45:31Z.

| job | what | result |
|---|---|---|
| `recon-a-smoke` | `smoke.sh` | driver `fbe61833…` built; `test_corpus` 25 OK, `test_orchestrator` 40 OK, `test_orchestrator_run` 5 OK; differential run rc 0; corpus +71; `touch_seq` `02f998d2…` built; touch check 172 cases, `by_invariant: {}` (all `oracle-gap`: the port alone broke nothing); machine (pin, 40 examples) broke nothing; 110 s |
| `recon-a-plants` | `tools/differential/jobs/plants.sh` | **control silent** (`control_invariants: {}`, 118 cases, 109 rows with a tap); `digit-routed-as-key` killed (×77), `stale-release-is-a-tap` killed by `tap-across-screen-change` (×2), `delete-adds` killed by `delete-grows` (×5), `pin-drawn-unmasked` killed by `masked-area-leaks-content` (×29); `reset-keeps-entry` unbuildable by design; `sources_restored: true` |
| `recon-a-oracle` | `tools/differential/jobs/touch_oracle.sh` | `test_touch_oracle` **43 OK**; PIN pad shuffle verified (11 keys); `check --legacy-touch` **106 cases: parity 61, value-mismatch 19, oracle-gap 26**; 245 s |

Plants-4 (leg 2, on `ee97a1b`) and this run agree number for number.

The oracle counts against leg 2's closing note (toracle-8, 104 cases: parity 5, value-mismatch
74, oracle-gap 25): that walk stopped at the first tap, and 55 of its 69 divergences were the
console's re-tell of a screen the step already held, which `31c00e9` took out of the comparison
on both sides. This is the first run with that in the tree. Of the 19 `value-mismatch` rows:

- **14** are one finding: `mnemonic.recover`, `trace.0.widgets.buttons.Done` — the port's
  `Done`/`Next word` enabled on an empty phrase where the legacy keeps both inactive
  (`src/gui/screens/mnemonic.py:226-231`); minimized to the empty sequence in toracle-7. For the
  owner's ledger, not this lane's to fix.
- **5 rows / 13 divergences** beyond the first tap — 10 × `trace.<n>.widgets.areas.<i>.len`
  (port 0, legacy 1), 2 × `trace.<n>.said.0`, 1 × `trace.4.widgets.areas.0.print` (`numeric.account`
  4, `derivation.input` 1) — **not classified here**: the receipt lists the places, not the rows'
  world notes. `findings_oracle.sh` on the reconciled tree (`recon-b-findings`) groups them by
  (mode, path) and shrinks each class; its record is the next section of this file.

The brief's "test_touch_oracle 38 OK" was leg 2's count at an earlier commit of #653; the branch
head `fde32da` has 43 tests, and all 43 ran here.

## Files

`recon-a-{smoke,plants,oracle}.console.log` (the consoles, whole), `*.receipt.json` (the JSON
between each job's RECEIPT markers, `receipt.py`), `*.egress.log`, `queue-recon-a.log`.

## Measured — `recon-b`, on the full reconciliation tree `16ad65e` (all five packages merged)

Same image, oracle MATCH, 6 vCPU / 6144 MB, **0 egress decisions** in each of the five jobs
(`*.egress.log`). Queued 19:49:58Z, ended 20:08:49Z.

| job | what | result |
|---|---|---|
| `recon-b-smoke` | `smoke.sh` | driver `fbe61833…` (unchanged); 25 + 40 + 5 tests OK; differential run rc 0; `touch_seq` `a74dfe09…` (the wallet's file, the fix in it); touch check 172 cases, `by_invariant: {}`; machine broke nothing |
| `recon-b-plants` | `plants.sh` | **control silent**; the same four kills (×77, ×2, ×5, ×29); `reset-keeps-entry` unbuildable; `sources_restored: true` |
| `recon-b-oracle` | `touch_oracle.sh` | `test_touch_oracle` 43 OK; **106 cases: parity 60, value-mismatch 19, oracle-gap 27** — one case that was parity in `recon-a` is a gap here: the stand-in's "released" is not deterministic from run to run (not chased) |
| `recon-b-findings` | `findings_oracle.sh` | the 106 compared again (61 / 19 / 26), **13 classes shrunk** (12 trials each), the shrunk outputs and the rows brought back as one tarball (`recon-b-findings.tgz`, sha256 `3d5a7500…`) |

### The 19 `value-mismatch` rows, classified (`findings/recon-b-rows.jsonl.gz`, `findings/*.jsonl`)

| rows | class | minimized | what it is |
|---|---|---|---|
| **14** | `mnemonic.recover`, `trace.0.widgets.buttons.Done` | **the empty sequence** (`findings/mnemonic_recover_trace_0_widgets_buttons_Done.jsonl`) | the port's `Done`/`Next word` enabled on an empty phrase; the legacy keeps both inactive (`src/gui/screens/mnemonic.py:226-231`). A port-defect candidate, for the owner's ledger — unchanged from toracle-7 |
| **3** | `numeric.account` `trace.<n>.widgets.areas.0.len` (port 0 or one less, legacy 1 or one more): rows `…-0005`, `…-0017`, `…-0033` | `[poll, clock, move(<a raw point on key A>), down B@center, up]` — 5 events (`findings/numeric_account_trace_5_widgets_areas_0_len.jsonl`); also `…_trace_6_…` and `…_trace_8_…` | **a press moved to another key before the lift.** On both sides a raw `move` is a finger placed there; the next `down` moves it to another key, and at the lift LVGL types the key under the finger (legacy `len` +1) while the port cancels the tap (`MOVE_PX`, `pointer.rs`) and types nothing. The deviation toracle-8 named with two rows; a ledger entry is the owner's call (accept the deviation, or the port changes) |
| **2** | `numeric.account` and `derivation.input` `trace.4.said.0`: port `["Prompt", true]`, legacy absent — the plants' directed stale-press cases (`touch-2026-12-31-directed-…`) | `[poll, clock 450 ms, down 0@center, host {"cmd":"host","request":"setlabel lane"}, up]` (`findings/numeric_account_trace_4_said_0.jsonl`) | the port's console tells the prompt the host request opened under the pressed finger; **the legacy stand-in's host tells nothing** — every such row carries the world note "a host request on the legacy stand-in". A stand-in gap, not a finding of the port: the comparison counts it today because a popup's event is compared (31c00e9); making that step a gap by rule is a change to the oracle's comparison, proposed, not made |

Of the 13 classes, 7 did not shrink to a kept divergence (their first case lost it under shrinking:
`derivation_input_…_trace_7_…len`, `…_trace_16_…len`, `…_trace_4_…print`, `numeric_account_…_trace_11_…len`,
`…_trace_7_…len`, `pin_enter_trace_10_…len`, `pin_setup_choose_trace_14_…len`) — corner placements and
raw points where the two sides press different controls (the layout notes). Their rows are in the
count above; none is a class of its own.

**No port-defect candidate beyond the two on record.** Files: `recon-b-*.console.log` (whole),
`recon-b-*.receipt.json`, `queue-recon-b.log`, `recon-b-findings.tgz` (as it came back), `findings/`.
