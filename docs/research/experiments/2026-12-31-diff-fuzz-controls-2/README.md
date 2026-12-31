# 2026-12-31 — the touch tier under the fixed invariant: silent on unmodified code; the plants rerun refused, still owed (SPECTER-DIFF-FUZZ)

A dated snapshot: it says what was true at its commit. The lane is SPECTER-DIFF-FUZZ
(amperstrand-ops#761; the charter, #442 c8249448863); this record is from its plants leg
(branch `qual/specter-diff-fuzz-plants-20261231`). One job ran, in one disposable VM on
hp-tg01 (`ci-jobvm.sh shell`, kali-live-headless at 59aea74), from the stage of the lane at
`bf67df2` — the commit after `2e20165`, the fix of the invariant that fired on clean code. The
guest held no credential, built `--offline --locked` from vendored crates, installed nothing,
and by the proxy's decision log used no egress. The receipt is `smoke-4.receipt.json` (sha256
`fe1b0724…`), the console `smoke-4.console.log` (sha256 `6299c671…`, the corpus block left
out), the job ended 15:04:13Z. The receipt's `job` field reads `smoke-1`: `jobs/smoke.sh` writes
that name into every receipt of its shape; the job that ran is smoke-4.

## The touch tier with the fixed invariant (smoke-4, 15:01:46Z)

| step | result |
|---|---|
| oracle identity against the binary | `fa39eb7f…` / `1b6b06e0…`, **MATCH** |
| `cargo build -p specte-fuzz-driver` (offline) | 40 s, sha256 `93acdc10…` |
| `test_corpus.py` / `test_orchestrator.py` / `test_orchestrator_run.py` | 25 / 40 / 5 tests, all OK |
| `orchestrator.py run --seed 2026-12-17 --cases-per-kind 50` | 1,350 cases in 14 s, rc=0: **1,180 parity, 125 known, 45 unreachable-input, 0 unexplained** |
| `corpus.py add` | store 71 entries, sha256 `44bfddb6…` |
| `cargo build --example touch_seq` (host target, offline) | 35 s, sha256 `da26ab99…` — the same bytes as the control of plants-1 (14:07Z): `2e20165` changed the tool, not the executor |
| `touch.py generate` + `check`, 9 modes | **170 cases, `by_invariant: {}` — nothing fired** |
| `touch.py shrink` | not exercised: nothing to shrink |
| `touch.py machine --mode pin.enter` (Hypothesis 6.130.5) | 40 examples, 10 steps, **388 invariant checks**, nothing broken |

**The control is silent.** smoke-3 (14:06Z, the invariant before the fix) fired
`tap-without-press` twice on the same unmodified code; those were false positives of the
screen-`seq` comparison, and under `2e20165` they are gone: the executor binary is unchanged
(`da26ab99…` in both runs), only the tool is. Every touch case is still `oracle-gap` — the
legacy touch oracle is not wired: NOT_RUN, never parity. 0 egress decisions.

## The plants under the fixed invariant: NOT RUN

Chain A was `smoke-4=smoke.sh plants-1=plants.sh` through `chain.sh`. smoke-4 ended
15:04:14Z and the launcher **refused** plants-1 at once: `JOB-FAIL: 6655 MiB available, the VM
wants 7168` — another lane's VM (8 GiB) had taken the memory between the two jobs — and
`chain.sh` moved on, as it does. So the numbers that stand for the plants are still those of
plants-1 of 14:07Z (`../2026-12-31-diff-fuzz-controls/`), taken under the **old** invariant:
2 killed, 1 unbuildable by design, **2 survived**, and a control that fired 3 times there.
What smoke-4 shows of the control is the 170-case, 9-mode tier; the 116-case, 3-mode tier of
`plants.sh` has not been run silent under the fixed invariant yet.

## The two survivors, read from the code (not measured in a VM)

Neither explanation below is a measurement. `tools/differential/diag_plants.sh` (on the stage
`jobs/diag2.sh`) is written to prove or refute both; it is syntax-checked and has not run.

- **`delete-adds` — the plant is on the route; the directed case never reaches it.** A tap on
  the delete key of `numeric.account` or `derivation.input` does go where the plant sits:
  `Session::tap` sends a non-digit key as `Action::Key("\u{F053}")`, `Model::act` hands it to
  `key_taken`, whose left-arrow arm is the planted line (`rust/board/device/src/session/touch.rs`,
  `rust/model/src/act.rs`, `rust/model/src/screen_entry.rs`). But the tier's "a digit then the
  delete key" case is `poll, clock, down digit, up, down delete, up`, and it cannot land the
  second tap: every action the model answers `Ok` ends in `Session::shown`
  (`session/panel.rs`), which sets `finger_unread = true`; `Session::touch` clears it only on a
  reading with no finger, and the next event is a press, so `ready = !finger_unread && settled()`
  is false, `down_on` is `None`, and the lift is no tap — the device's own rule (#535). The same
  holds for most back-to-back taps of the random sequences. A fix is staged in `touch.py`
  `generate()`: an empty reading of the panel between the two taps. Unmeasured.
- **`pin-drawn-unmasked` — why it survived is open.** The plant was in the binary that ran the
  tier: in the receipt of 14:07Z the masked area of one `pin.enter` row shows the fingerprint
  `af63ad4c…`, where the control shows the mask glyph's `566c991b…`; by a hand computation with
  the FNV-1a constants, `af63ad4c86019caf` is the fingerprint of `"0"` — the area drew the typed
  digit. The property `masked-area-leaks-content` needs two cases of one mode whose masked areas
  have one length and different fingerprints, and it did not fire, so no second fingerprint was
  found for any (`pin.enter`, length). Reading `generate()`, the directed cases tap nine
  different digit keys and should give nine; why they did not is not known. The diagnostic dumps
  the map the property reads under the control and under each plant.

## What this does not prove

- Nothing new about the plants: no plant was applied in a VM in this leg.
- Nothing of the legacy's touch behaviour (`oracle-gap`), as before.
- No gate, no merge, nothing activated: shadow mode, as the charter says.
