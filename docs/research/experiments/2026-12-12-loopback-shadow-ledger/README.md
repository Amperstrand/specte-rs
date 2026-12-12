# Tier C loopback shadow run on `e003f7a`: all 169 stories with the real wallet and a FAT card image

Date: 2026-12-12
Base: `origin/main` at `e003f7a` (`e003f7a591d5054683e90ceafc8bb4a6665e4339`)
Issue: #145 (reconcile obligations ledger and verification records with latest genuine-device results)
Tool: `rust/board/tools/loopback_shadow.py` (`--shards 4 --pacing events`, reusing `rust/board/tools/loopback_shard.py`)
Gate verdicts source: committed `port/map.json` (`gate_run: 2026-12-12T20:16:56+01:00`, 109 proven stories across `spec`, `rust_sim`, `legacy_sim`; `tools/gate.sh` was not run in this lane).

## Device identity

Queried directly from the built `specte-device` `loopback` binary with `--sd=<card.img>` (real wallet is the default since #292):

- `!identity`: `{"board":"loopback","console":"sync","crypto":"specte-wallet","entropy":"host-urandom","event":"identity","renderer":"embedded-graphics","spec":"fa39eb7f9787c59a2a7f47e7970b2f281be606cd","storage":"image","version":"0.1.0","wallet":true}`
- `!status`: `{"crypto":{"phrase":{"calls":1,"last_us":8,"total_us":8,"worst_us":8}},"event":"status","screen":"PinScreen","sd":true,"seq":1,"template":"pin"}`

## Commands

Built the host loopback binary and created an empty 8 MiB raw FAT card image (every loopback device gets a fresh copy per connection via `--sd`):

```sh
CARGO_TARGET_DIR=<target-dir> heavy cargo build --manifest-path rust/board/Cargo.toml \
  -p specte-device --example loopback --target x86_64-unknown-linux-gnu

PYTHONDONTWRITEBYTECODE=1 .venv/bin/python rust/board/tools/sdcard.py make <scratch>/card.img --size 8

PYTHONDONTWRITEBYTECODE=1 .venv/bin/python rust/board/tools/loopback_shadow.py \
  --loopback <target-dir>/x86_64-unknown-linux-gnu/debug/examples/loopback \
  --sd <scratch>/card.img \
  --port-map port/map.json \
  --shards 4 \
  --pacing events \
  --out <scratch>/run1

PYTHONDONTWRITEBYTECODE=1 .venv/bin/python rust/board/tools/loopback_shadow.py \
  --loopback <target-dir>/x86_64-unknown-linux-gnu/debug/examples/loopback \
  --sd <scratch>/card.img \
  --port-map port/map.json \
  --shards 4 \
  --pacing events \
  --out <scratch>/run2
```

## Two runs on `e003f7a`

| File | Stories | Loopback pass | Loopback skip | Loopback fail | In gate | Gate pass | Gate fail | Differ | Run 1 (s) | Run 2 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `recorded.json` | 38 | 38 | 0 | 0 | 38 | 38 | 0 | 0 | 49.7 | 49.9 |
| `recorded_edges.json` | 59 | 59 | 0 | 0 | 0 | 0 | 0 | 0 | 71.3 | 70.6 |
| `wallet_types_v1.json` | 4 | 4 | 0 | 0 | 4 | 4 | 0 | 0 | 8.3 | 7.9 |
| `ways_back_v1.json` | 13 | 13 | 0 | 0 | 13 | 13 | 0 | 0 | 28.8 | 28.8 |
| `legacy_v1.json` | 29 | 29 | 0 | 0 | 29 | 29 | 0 | 0 | 69.5 | 69.5 |
| `divergences_v1.json` | 6 | 6 | 0 | 0 | 6 | 6 | 0 | 0 | 16.1 | 16.1 |
| `qr_payloads_v1.json` | 19 | 19 | 0 | 0 | 19 | 19 | 0 | 0 | 36.5 | 36.5 |
| `research.json` | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 65.4 | 65.4 |
| **TOTAL** | **169** | **169** | **0** | **0** | **109** | **109** | **0** | **0** | **345.7** | **344.6** |

- Run 1 (`run1.result.json`): 169 of 169 pass, 0 skipped, 0 failed, 0 disagreements; wall time 347.2 s (sum of file runs 345.7 s); exit `0`.
- Run 2 (`run2.result.json`): 169 of 169 pass, 0 skipped, 0 failed, 0 disagreements; wall time 345.8 s (sum of file runs 344.6 s); exit `0`.
- Verdicts across Run 1 and Run 2 are identical for all 169 stories.
- All 5 SD-card stories previously skipped at tier C (`crawl.013`, `crawl.019`, `crawl.020`, `edge.007`, `edge.036`) ran and passed against a fresh 8 MiB FAT card image per device, with 0 steps skipped.

## What a pass here proves, and what it does not

Tier C rests on: *"the recorded expectations; the answers are computed; the session and the renderer of the board are in the way."*

**What this run proves:**

1. **Real wallet computation on all 169 stories:** Every story in `spec/stories/` (all 8 files: 109 gate stories and 60 non-gate stories) ran on `specte-device`'s loopback with the real Rust wallet (`"wallet": true`, `"crypto": "specte-wallet"`), with zero failures, zero skips, and zero disagreements against the 109 gate-proven verdicts in `port/map.json`.
2. **Board session and renderer in the path:** Every step passed through `specte-device::Session` and `specte-render` (`"renderer": "embedded-graphics"`) on the host.
3. **Host FAT card image path exercised:** With `--sd`, every device received a fresh 8 MiB raw FAT volume (`"storage": "image"`, `"sd": true`), so all 13 stories with an SD-card step (`SD_STEP` in `tools/run_stories.py`) — the 5 previously skipped at tier C (`crawl.013`, `crawl.019`, `crawl.020`, `edge.007`, `edge.036`) plus 8 more across `ways_back_v1`, `legacy_v1`, and `divergences_v1` — ran without skipping any step.

**What this run does NOT prove:**

1. **No physical SD card or board storage peripheral:** Storage here is a raw FAT image file on the host (`"storage": "image"`), not a physical SD card over the STM32 SDMMC peripheral (`CAP.sd` stays open on the board). Nor do the stories inspect the bytes written to the card image; file contents are checked by separate tests (`rust/board/card/tests/card.rs`, `rust/board/tools/test_sdcard.py`).
2. **No physical panel, camera, touch, chip, or hardware entropy (all tier D):** Screens are judged only from the synchronous console JSON event stream (`--pacing events`); `tools/run_stories.py` never calls `!fb` and captures zero framebuffer images (`0` PNG/BMP/PPM files written across either run). Although `Panel::show` renders each screen into an in-memory buffer with `embedded-graphics`, no pixel output is compared here, nor is any camera looking at the STM32F469I-DISCO panel. There is no display controller/SDRAM (`INV.framebuffer-inside-sdram`), no finger touch (`CAP.touch`), no STM32 chip or CRC unit (`INV.identity-refused-when-the-unit-disagrees`), no STM32 hardware RNG (`"entropy": "host-urandom"`, not `"stm32-rng"`; `INV.entropy-whole-or-none`), no power-cycle persistence (`CAP.storage`), no QR camera scanner (`CAP.qr-scanner`), and no physical smartcard (`CAP.smartcard`).
3. **Recorded expectations only:** The oracle is the set of expectations recorded from the legacy firmware (`spec/stories/*.json`). A pass says the port answers every recorded story as the legacy did, using computed wallet answers; it proves nothing about any flow, input, malformed transaction, or error path that no story recorded.
4. **Steps skipped and stand-ins (`rust/model/tests/fallbacks.json` and `STANDIN.*`):**
   - **Steps skipped:** 0 steps and 0 stories were skipped in either run.
   - **Stand-ins:** 83 stories pass through stand-ins beyond the key fixture in the tier-A gate (`rust/model/tests/fallbacks.json`, tracked as the 83 `STANDIN.*` obligations: 65 in the tier-A gate, 17 in `recorded_edges.json`, and 1 in `research.json`). In this tier-C run the real wallet computed the answers instead of `VectorCrypto`, so all 49 stand-in stories whose expectations compare every stand-in they touch (44 by value, 5 by shape) had their computed answers checked against the legacy expectations (`judged_at.C` rises from 12 to 49).
   - **Blind placeholders and unjudged stand-ins:** The remaining 34 of the 83 stand-in stories (including 28 with a placeholder no story expectation can see: `wallet_address` in 14 stories, `storage.write` in 12, `saved` in 9, `storage` in 8, `show_message` in 1, `sign_message` in 1) still have at least one computed value not compared inside the story itself. Passing them at tier C proves their navigation and screens with the real wallet active, not the unseen values; those values are judged only by separate unit/integration tests or board journeys (`elsewhere` in `port/ledger.json`).

## Reconciliation: before and after

### Stories per tier

| Tier | Before (`C-2026-12-10-loopback-real-wallet`) | After (`C-2026-12-12-loopback-shadow-e003f7a`) |
|---|---|---|
| A (gate, `2026-12-12T20:16:56+01:00`) | 109 pass, 60 not run, 0 skipped, 0 fail | 109 pass, 60 not run, 0 skipped, 0 fail |
| B (`B-2026-12-10-simulator-real-wallet`) | 131 pass, 38 not run, 0 skipped, 0 fail | 131 pass, 38 not run, 0 skipped, 0 fail |
| C (loopback, real wallet) | 92 pass, 72 not run, 5 skipped, 0 fail | **169 pass, 0 not run, 0 skipped, 0 fail** |
| D (`D-2026-12-10-board-milestone-2`) | 96 pass, 68 not run, 5 skipped, 0 fail | 96 pass, 68 not run, 5 skipped, 0 fail |

Story-level and port-map-level evidence updates from this tier-C run:

- **34 stories upgrade `best evidence` to `genuine`** (previously 23 `recorded`, 10 `placeholder`, 1 `no evidence`): `xpubs.wallet_confirm`, `bip85.index_too_large`, all 19 stories of `qr_payloads_v1`, 12 stand-in stories of `ways_back_v1`, and `edge.xpub-repeat` (`research`). All 169 stories now have `best evidence` of either `genuine` (83) or `navigation` (86).
- **Stand-in stories whose computed answers are judged at tier C (`judged_at.C`):** 12 -> **49** (all 49 stand-in stories whose expectations check every stand-in they touch: 44 by value, 5 by shape).
- **6 port-map rows upgrade `best evidence` from `recorded`/`placeholder` to `genuine`:** `states.alert.bip85_index`, `states.alert.mnemonic_saved`, `states.menu.mnemonic_qr_format`, `states.prompt.mnemonic_sd_warning`, `states.qr.mnemonic`, `menus.mnemonic.qr_format`.
- **9 port-map rows gain `C` in `own_answer_computed_in`:** `states.bip85.entropy`, `states.bip85.wif`, `states.bip85.xprv`, `states.qr.mnemonic` (previously computed at no tier), `commands.addwallet`, `commands.fingerprint`, `commands.sign`, `commands.signmessage`, `commands.xpub`.

### Obligations owed

- **Before:** 371 owed (363 open, 8 in course), 0 waived; 140 work units.
- **After:** 371 owed (363 open, 8 in course), 0 waived; 140 work units.
- **Obligations closed by this run (by id):** **none (0)**.

### Obligations this run does NOT close (and why)

A reader seeing 169 of 169 stories pass with the real wallet and a card image might assume some obligations close; they do not, for concrete reasons:

- **`STANDIN.*` (all 83 remain open):** `tools/obligations.py` owes a `STANDIN.*` obligation for every story that passes through a stand-in beyond the key fixture in the tier-A gate (`rust/model/tests/fallbacks.json` / `journal.tsv`). Passing at tier C upgrades `best evidence` to `genuine` and raises `judged_at.C` from 12 to 49, but tier A still uses the recorded table (`VectorCrypto`), tier D has not run all 169 stories on the board, and 34 of the 83 stories have placeholders or uncompared values that no expectation inside the story checks.
- **`CAP.sd` and `CAP.smartcard` (remain in course) and `CAP.qr-scanner`, `CAP.storage`, `CAP.touch` (remain open; all 5 owed):** Capability obligations are read from the STM32 board firmware (`rust/board/firmware/src/main.rs` `!status`/`!identity`). Running the host loopback with a FAT card image (`--sd`) does not give the STM32F469I-DISCO board an SDMMC driver or physical card, nor any other board peripheral.
- **`PORT.*` (all 48 remain open, including the 3 rows reached by non-gate stories):** Port-map rows are marked `done` only when proven by a tier-A gate run across `spec`, `rust_sim`, and `legacy_sim` (`port/map.json`). Passing `recorded_edges.json` and `research.json` at tier C does not promote nightly/research stories into the gate.
- **`INV.*` (all 6 partial invariants remain in course):** Every remaining partial invariant requires either board hardware (`INV.entropy-whole-or-none`, `INV.framebuffer-inside-sdram`, `INV.identity-refused-when-the-unit-disagrees`), a physical hand slide on the board panel (`INV.review-read-whole`), stack/model zeroization tests (`INV.no-byte-left`), or the owner's policy decision (`INV.host-off-until-pin`).
- **`CMD.*` (8), `UI.*` (19), `TRANS.*` (99), `STATE.*` (33), `LEGACY.*` (40), `DIV.*` (30):** Replaying the existing 169 stories exercises no new host command, screen row, transition, state, legacy item, or divergence resolution.

## Main movement after the run

The two runs above ran on `origin/main` at `e003f7a` (`e003f7a591d5054683e90ceafc8bb4a6665e4339`). After both runs completed, `origin/main` advanced to `744ac37` (#307 updating `tools/second_reader.py` and #308 setting `[profile.dev] opt-level = 1` in `rust/Cargo.toml` plus docs); neither commit changed any crate source, harness, spec, story, or `rust/board`.

## Blocker to registering this run in `port/ledger.json`

Adding `C-2026-12-12-loopback-shadow-e003f7a` (`169 pass, 0 skipped`) alongside the historical `C-2026-12-10-loopback-real-wallet` (`92 pass, 5 skipped`: `crawl.013`, `crawl.019`, `crawl.020`, `edge.007`, `edge.036`) was tested locally with `tools/obligations.py --write` (exit `0`) and `tools/regen.py --check` (exit `0`), and surfaced two bugs in the ledger tooling when a newer run of a tier passes stories that an earlier historical run of the same tier skipped:

1. **`tools/test_obligations.py:863-864` (`TheRepository.test_no_run_vouches_for_a_story_its_record_does_not_judge`) fails (exit `1`):**
   It iterates over every run in `self.ledger["runs"]` (including superseded historical runs) and asserts `self.assertEqual(self.ledger["stories"][k]["tiers"][run["tier"]], "skipped", run["id"])` for every `k` in `run["skipped"]`. Because `C-2026-12-12-loopback-shadow-e003f7a` supersedes the 5 skips of `C-2026-12-10-loopback-real-wallet` with `"pass"`, the test fails with `AssertionError: 'pass' != 'skipped' : C-2026-12-10-loopback-real-wallet`. (Lines `861-862` and `866-868` similarly assume earlier runs of a tier are never superseded by later ones.)
2. **`tools/obligations.py:881` emits a false `skipped_for["C"]` in `port/obligations.json`:**
   `skipped_for={run["tier"]: run["why"][sid] for run in vouched if run["outcome"][sid] == "skipped"}` records `"C": "the loopback has no SD card ..."` from the older 2026-12-10 run even though `tiers["C"]` is `"pass"` from the newer 2026-12-12 run, for all five stories (`crawl.013`, `crawl.019`, `crawl.020`, `edge.007`, `edge.036`).

Because `tools/obligations.py` and `tools/test_obligations.py` are judge/tool files outside this lane's scope, and removing `C-2026-12-10-loopback-real-wallet` from `port/ledger.json` would erase historical verification evidence, registration in `port/ledger.json` is held until a separate infrastructure PR fixes `tools/obligations.py:881` (and `tools/test_obligations.py:861-868`).

