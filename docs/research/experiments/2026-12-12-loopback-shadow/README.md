# Loopback shadow: every story file on the loopback, beside the gate's verdicts

Date: 2026-12-12
Base: `origin/main` at `65afecd`
Tool: `rust/board/tools/loopback_shadow.py` (extending `rust/board/tools/loopback_shard.py`)
Gate verdicts source: committed `port/map.json` (`gate_run: 2026-12-12T06:50:21+01:00`, 109 proven stories across `spec`, `rust_sim`, `legacy_sim`; no `build/robot-*/output.xml` was present in this checkout and `tools/gate.sh all` was not run).
Configuration: 4 shards (`--shards 4`), real wallet (default since #292), fresh 8 MiB raw FAT card per device (`sdcard.py make`), synchronous console pacing (`--pacing events`).

## Two runs on `65afecd`

| File | Stories | Loopback pass | Loopback skip | Loopback fail | In gate | Gate pass | Gate fail | Differ | Run 1 (s) | Run 2 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `recorded.json` | 38 | 38 | 0 | 0 | 38 | 38 | 0 | 0 | 49.5 | 49.5 |
| `recorded_edges.json` | 59 | 59 | 0 | 0 | 0 | 0 | 0 | 0 | 70.6 | 70.6 |
| `wallet_types_v1.json` | 4 | 4 | 0 | 0 | 4 | 4 | 0 | 0 | 7.8 | 8.1 |
| `ways_back_v1.json` | 13 | 13 | 0 | 0 | 13 | 13 | 0 | 0 | 28.7 | 28.9 |
| `legacy_v1.json` | 29 | 29 | 0 | 0 | 29 | 29 | 0 | 0 | 69.5 | 69.7 |
| `divergences_v1.json` | 6 | 6 | 0 | 0 | 6 | 6 | 0 | 0 | 16.1 | 16.2 |
| `qr_payloads_v1.json` | 19 | 19 | 0 | 0 | 19 | 19 | 0 | 0 | 36.5 | 36.7 |
| `research.json` | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 65.3 | 65.4 |
| **TOTAL** | **169** | **169** | **0** | **0** | **109** | **109** | **0** | **0** | **344.9** | **346.4** |

- Run 1: `run1.result.json`, 344.9 s, exit `0`.
- Run 2: `run2.result.json`, 346.4 s, exit `0`.

## Disagreements

**None (0 disagreements).** All 109 stories proven by the gate (`recorded.json`, `wallet_types_v1.json`, `ways_back_v1.json`, `legacy_v1.json`, `divergences_v1.json`, `qr_payloads_v1.json`) passed on the loopback with 0 skips and 0 failures. The remaining 60 stories (`recorded_edges.json` — nightly — and `research.json`) are not in the gate's Robot suite and also passed 60/60 on the loopback.

## Independent verification (mutants)

1. **Mutant 1 (loopback failure):** copied `spec/stories/wallet_types_v1.json` to scratch and changed step 0's expected title of `wallet_type.taproot_recommended` to `MUTANT_WRONG_TITLE`.
   - Exit code: `1`
   - Output: `; failed: wallet_type.taproot_recommended: step 0 {'action': 'pin', 'value': '1234'}: title: expected 'MUTANT_WRONG_TITLE', device shows 'Confirm your PIN code'`
2. **Mutant 2 (gate disagreement):** generated synthetic `robot-{spec,rust,legacy}/output.xml` with `wallet_type.taproot_recommended` set to `FAIL` on `rust_sim` while the loopback passed it.
   - Exit code: `2`
   - Output: `; differs: wallet_type.taproot_recommended: gate fail on rust_sim, loopback pass`

## What it would take to make the loopback an executor of the gate

1. **Wall time it adds:**
   - For the 109 gate stories (the 6 files in `tests/robot/generated`): **~208 s** (~3.5 min) with `--shards 4 --pacing events`, plus the one-time host build of `specte-device --example loopback` (~5–15 s incremental).
   - For all 169 stories (including `recorded_edges.json` and `research.json`): **~345 s** (~5.8 min) with `--shards 4 --pacing events`.
   - `research.json` (1 story) alone takes ~65 s because it cannot be sharded across more than 1 loopback; keeping `recorded_edges.json` and `research.json` in nightly keeps the gate addition to ~208 s.
2. **Verdicts that would change on the day of the evidence:**
   - **0.** Every one of the 109 gate stories passed on the loopback and agreed with the gate (`spec`, `rust_sim`, `legacy_sim`), with 0 skips and 0 failures across both runs.
3. **What must be true first:**
   - **Real wallet by default:** already landed in #292 (`d0165cc`).
   - **A fresh FAT card image per device:** `sdcard.py make <seed.img> --size 8` passed via `--sd`, so no SD-dependent story is skipped (`0 skipped` across all 169 stories). If the card is omitted, SD stories are honestly reported as `skip` (which disagrees with the gate's `pass` and exits `2`).
   - **Synchronous console pacing (`--pacing events`):** required to keep the 109 gate stories at ~208 s instead of ~400+ s.
   - **Gate integration (separate infrastructure PR):** `tools/gate.sh` would build `specte-device --example loopback --target x86_64-unknown-linux-gnu`, create a temporary `seed.img` with `sdcard.py make`, and run `loopback_shadow.py --gate-dir build` (or run the 6 gate story files) after the Robot legs, failing the gate on exit `1` or `2`. No judge file was modified in this unit.
