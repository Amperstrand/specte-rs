# Tier B simulator run on `6187762`: all 169 stories with the real wallet

Date: 2026-12-12
Base: `origin/main` at `6187762` (`618776261b991c23666369ef5c68d2787cb0c26c`)
Issue: #145 (reconcile historical obligations and verification records with the latest genuine-device results, without overstating what passing stories actually prove)
Executor: `specte-sim` built with `--features wallet`, run with `SPECTER_WALLET=real` via Robot (`tests/robot/generated` and `tests/robot/nightly`, all 8 `.robot` files, 169 stories)

## Binary and commands

Built `specte-sim` on `origin/main` at `6187762` (the branch carrying this record changes no crate, no harness, no spec, and no story):

```sh
CARGO_TARGET_DIR=/root/.cargo-target-specte-ledger-b heavy cargo build \
  --manifest-path rust/Cargo.toml -p specte-sim --features wallet
```

- Build exit: `0` (97.9 s; workspace `[profile.dev]` has `opt-level = 1`)
- Binary path: `/root/.cargo-target-specte-ledger-b/debug/specte-sim` (319,637,000 bytes)
- Binary sha256: `d39e19c5ef10b13ad1baac0a6b4fc4dcbb44dea75fc6d6d106ee7f4dd79ac83a`

Ran both Robot suites back to back twice against that binary with `SPECTER_WALLET=real`, writing temporary Robot outputs (`output.xml` and logs, not kept in the git tree) under `/tmp/opencode/specte-ledger-b/`:

```sh
export SPECTER_RUST_SIM=/root/.cargo-target-specte-ledger-b/debug/specte-sim
export SPECTER_WALLET=real
export PYTHONDONTWRITEBYTECODE=1

for run in run1 run2; do
  for suite in generated nightly; do
    outdir="/tmp/opencode/specte-ledger-b/${run}-${suite}"
    rm -rf "$outdir" && mkdir -p "$outdir"
    timeout 1500 tools/netns-exec .venv/bin/robot --pythonpath python \
      --log NONE --report NONE \
      --outputdir "$outdir" \
      --variable SPECTER_TARGET:rust_sim \
      "tests/robot/$suite" > "${outdir}.log" 2>&1
  done
done
```

Extracted `run1.results.json` and `run2.results.json` beside this file using the exact schema of `docs/research/experiments/2026-12-10-obligations-ledger/tier-b/results_from_output.py` (counted from the Robot harness log lines in `python/specter_harness/keywords.py`: `devices_started`, `psbt_signatures_match`, `psbt_comparison_skipped`).

## Two runs on `6187762`

### Suite summary

| Run | Suite | Exit | Tests | Passed | Failed | Skipped | `devices_started` | `psbt_signatures_match` | `psbt_comparison_skipped` | Robot elapsed (s) | Wall elapsed (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Run 1 (`run1.results.json`) | `generated` | 0 | 109 | 109 | 0 | 0 | 109 | 1 | 0 | 4.63 | 5.1 |
| Run 1 (`run1.results.json`) | `nightly` | 0 | 60 | 60 | 0 | 0 | 60 | 0 | 0 | 1.94 | 2.2 |
| **Run 1 total** | **both** | **0** | **169** | **169** | **0** | **0** | **169** | **1** | **0** | **6.57** | **7.4** |
| Run 2 (`run2.results.json`) | `generated` | 0 | 109 | 109 | 0 | 0 | 109 | 1 | 0 | 4.47 | 4.8 |
| Run 2 (`run2.results.json`) | `nightly` | 0 | 60 | 60 | 0 | 0 | 60 | 0 | 0 | 1.89 | 2.2 |
| **Run 2 total** | **both** | **0** | **169** | **169** | **0** | **0** | **169** | **1** | **0** | **6.36** | **7.0** |

### File-by-file breakdown

| Suite | Robot file | Stories | Passed | Failed | Skipped | Run 1 (s) | Run 2 (s) |
|---|---|---:|---:|---:|---:|---:|---:|
| `generated` | `divergences_v1.robot` | 6 | 6 | 0 | 0 | 0.35 | 0.24 |
| `generated` | `legacy_v1.robot` | 29 | 29 | 0 | 0 | 1.92 | 1.88 |
| `generated` | `qr_payloads_v1.robot` | 19 | 19 | 0 | 0 | 0.65 | 0.63 |
| `generated` | `recorded.robot` | 38 | 38 | 0 | 0 | 1.13 | 1.11 |
| `generated` | `wallet_types_v1.robot` | 4 | 4 | 0 | 0 | 0.12 | 0.14 |
| `generated` | `ways_back_v1.robot` | 13 | 13 | 0 | 0 | 0.43 | 0.44 |
| `nightly` | `recorded_edges.robot` | 59 | 59 | 0 | 0 | 1.77 | 1.72 |
| `nightly` | `research.robot` | 1 | 1 | 0 | 0 | 0.15 | 0.15 |
| **TOTAL** | **8 files** | **169** | **169** | **0** | **0** | **6.52** | **6.31** |

(File elapsed times are the per-`<suite>` durations from Robot's `output.xml`; top-level Robot suite durations are 6.57 s and 6.36 s, and outer wall times including `tools/netns-exec` and Robot startup are 7.4 s and 7.0 s.)

- Run 1 (`run1.results.json`): 169 of 169 pass, 0 failed, 0 skipped; exit `0` for both suites; 169 devices started; `psbt_signatures_match = 1` (`host.sign_confirm`), `psbt_comparison_skipped = 0`.
- Run 2 (`run2.results.json`): 169 of 169 pass, 0 failed, 0 skipped; exit `0` for both suites; 169 devices started; `psbt_signatures_match = 1` (`host.sign_confirm`), `psbt_comparison_skipped = 0`.
- Verdicts across Run 1 and Run 2 are identical for all 169 stories.

## What a pass here proves, and what it does not

Tier B rests on: *"the recorded expectations of the stories; the answers are computed."*

**What this run proves:**

1. **Real wallet computation on all 169 stories in the simulator:** Every story in both Robot suites (`generated`: 109 stories across 6 files; `nightly`: 60 stories across 2 files) ran on `specte-sim` built with `--features wallet` and `SPECTER_WALLET=real`, wiring `specte_crypto::RealCrypto` directly behind `specte_model::Model::with_crypto`. Keys, fingerprints, BIP-32/BIP-85 derivations, addresses, SeedQR/QR payloads, message signatures, and PSBT partial signatures were computed rather than served from the recorded table (`VectorCrypto`).
2. **PSBT signature check actually ran:** In `generated`, `psbt_signatures_match` is `1` and `psbt_comparison_skipped` is `0` in both runs, confirming `host.sign_confirm` produced real signatures that matched the legacy vector rather than skipping on `SIGNED-PSBT-PLACEHOLDER`.
3. **38 previously unrun stories now covered at tier B:** All 38 stories missing from `B-2026-12-10-simulator-real-wallet` (`3c821f8`, 131 pass / 38 not run) now pass at tier B: 5 in `legacy_v1` (`bip85.index_too_large`, `storage.flash_key_deleted`, `xpubs.account_too_large`, `xpubs.range_too_large`, `xpubs.wallet_confirm`), all 19 in `qr_payloads_v1`, all 13 in `ways_back_v1`, and 1 in `research` (`edge.xpub-repeat`).

**What this run does NOT prove:**

1. **No board session, embedded renderer, or FAT card image (all tier C):** `specte-sim` drives `specte_model::Model` directly over local TCP harness sockets (`8787`/`8789`) using Slint's headless software renderer and an in-memory `MemoryCard` storage stand-in (`rust/model/src/lib.rs`, `Model::with_crypto`). It does NOT execute `specte-device::Session`, `specte-render` (`embedded-graphics`), or `specte-card` over a FAT filesystem image — those are tier C (`C-2026-12-12-loopback-shadow-e003f7a`).
2. **No physical hardware (all tier D):** This run exercises no STM32F469I-DISCO board, no display controller or SDRAM framebuffer (`INV.framebuffer-inside-sdram`), no finger touch (`CAP.touch`, `INV.review-read-whole`), no SDMMC peripheral or physical SD card (`CAP.sd`), no USB device stack, no hardware RNG (`specte_crypto::OsEntropy` on the host, not STM32 RNG; `INV.entropy-whole-or-none`), no chip CRC unit (`INV.identity-refused-when-the-unit-disagrees`), no power-cycle persistence (`CAP.storage`), no QR camera scanner (`CAP.qr-scanner`), and no physical smartcard (`CAP.smartcard`).
3. **Recorded stories only:** The Robot suites replay only the 169 recorded stories from `spec/stories/*.json`. A pass does not prove unrecorded user journeys, malformed inputs outside those stories, or any behaviour no story asserts.
4. **Skips and `STANDIN.*` obligations:**
   - **Skips:** 0 stories and 0 steps were skipped in either run.
   - **Stand-ins (`STANDIN.*`):** All 83 `STANDIN.*` obligations remain open because they track stories that rely on stand-ins beyond the key fixture in the tier-A gate (`rust/model/tests/fallbacks.json` / `journal.tsv`). Passing all 169 stories at tier B raises `judged_at.B` from 28 to 49 (matching tier C: all 49 stand-in stories whose expectations compare every stand-in they touch, 44 by value and 5 by shape), but 34 of the 83 stand-in stories (including 28 with placeholders unseen by any expectation in the story, such as `wallet_address`, `storage.write`, `saved`, `storage`, `show_message`, `sign_message`) still leave at least one computed value uncompared inside the story itself. Those unseen values are judged only elsewhere (unit/integration tests or board journeys), not by this Robot run.

## Reconciliation: before and after

### Stories per tier

| Tier | Before (`B-2026-12-10-simulator-real-wallet`) | After (`B-2026-12-12-simulator-real-wallet-6187762`) |
|---|---|---|
| A (gate, `2026-12-12T20:16:56+01:00`) | 109 pass, 60 not run, 0 skipped, 0 fail | 109 pass, 60 not run, 0 skipped, 0 fail |
| B (simulator, real wallet) | 131 pass, 38 not run, 0 skipped, 0 fail | **169 pass, 0 not run, 0 skipped, 0 fail** |
| C (`C-2026-12-12-loopback-shadow-e003f7a`) | 169 pass, 0 not run, 0 skipped, 0 fail | 169 pass, 0 not run, 0 skipped, 0 fail |
| D (`D-2026-12-10-board-milestone-2`) | 96 pass, 68 not run, 5 skipped, 0 fail | 96 pass, 68 not run, 5 skipped, 0 fail |

Ledger evidence updates from this tier-B run:

- **Tier B story coverage:** 131 pass, 38 not run -> **169 pass, 0 not run, 0 skipped, 0 fail**.
- **Stand-in stories whose computed answers are judged at tier B (`judged_at.B`):** 28 -> **49** (+21, matching tier C: all 49 stand-in stories whose expectations check every stand-in they touch: 44 by value, 5 by shape).
- **Port-map rows gaining `B` in `own_answer_computed_in`:** 1 row (`states.qr.mnemonic`: `["C"]` -> `["B", "C"]`); all 12 stand-in port-map rows now carry both `B` and `C` in `own_answer_computed_in`.
- **Port-map rows newly passing at tier B (`0` -> `>0` stories):** 9 rows (`states.alert.account_too_large` 0->2, `states.alert.bip85_index` 0->1, `states.alert.key_deleted` 0->1, `states.alert.key_stored` 0->2, `states.alert.mnemonic_saved` 0->1, `states.menu.mnemonic_qr_format` 0->3, `states.prompt.mnemonic_sd_warning` 0->1, `states.qr.mnemonic` 0->3, `menus.mnemonic.qr_format` 0->3); 66 port-map rows in total increase their tier-B passing story count.
- **Story and port-map `best evidence` kind changes:** 0 (because `C-2026-12-12-loopback-shadow-e003f7a` already covered all 169 stories with the real wallet at tier C, leaving all 83 stand-in stories at `genuine`, 86 stories at `navigation`, and port-map rows at 70 `genuine` / 39 `navigation` / 45 `no evidence`).

### Obligations owed

- **Before:** 371 owed (363 open, 8 in course), 0 waived; 140 work units.
- **After:** 371 owed (363 open, 8 in course), 0 waived; 140 work units.
- **Obligations closed by this run (by id):** **none (0)**.
- **Why 0 obligations close:** Tier C (`C-2026-12-12-loopback-shadow-e003f7a`) already covered all 169 stories with the real wallet; all 83 `STANDIN.*` obligations stay open because tier A still uses `VectorCrypto`, tier D has not run all 169 stories on the board, and 34 of the 83 stand-in stories have uncompared or placeholder values; `CAP.*` (5) and `INV.*` (6) require board hardware, host/stack zeroization tests, or owner policy decisions; `PORT.*` (48) require a tier-A gate proof across all three gate executors; and `CMD.*` (8), `UI.*` (19), `TRANS.*` (99), `STATE.*` (33), `LEGACY.*` (40), and `DIV.*` (30) are unchanged by replaying the existing 169 stories on the simulator.

## Registration and verification checks

Registered in `port/ledger.json` as `B-2026-12-12-simulator-real-wallet-6187762` beside `B-2026-12-10-simulator-real-wallet` (which stays in history), with `results` pointing at `docs/research/experiments/2026-12-12-simulator-real-wallet-ledger/run1.results.json` (`"reader": "robot"`).

Verification on this tree:

- `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/obligations.py --write`: exit `0`
- `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/obligations.py --check`: exit `0`
- `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/regen.py --check`: exit `0` (6 checks passed)
- `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest tools/test_obligations.py`: exit `0` (32 tests OK)
