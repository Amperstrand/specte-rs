# Milestone 1 on the image of the current `main` (2026-12-10)

Written at 07:40Z by the coordinator session of the window of 2026-12-10
(`docs/windows/2026-12-10-completion-window.md`, unit 1). The evidence is in the directory beside this file; the
table and the figures below are read from it by `/tmp/opencode/specte-coord/mk_m1_report.py` of the coordinator.

## Question

Does the image of `main` at `cd4e6de` (the owner's reviewed snapshot of 2026-12-10), with the wallet, built at
fixed paths, pass the twelve journeys on the board? The owner, that day: "Immediately investigate whether the
current main image has been tested. If not, produce a reproducible image and execute all twelve journeys under the
established authorized hardware policy. Do not accept KNOWN FAIL as completion."

## What was known

- The baseline of 2026-12-09, 11:06 UTC (`2026-12-09-baseline-milestone-1.md`): eleven of twelve on the image of
  `main` at `1e76e9e`. `passphrase` failed on the defect of #51; #66 fixed it.
- The image of `main` at `9beb203`, built at fixed paths, passed twelve of twelve on 2026-12-09 from 20:27 to
  20:35 UTC (`2026-12-09-dbgmcu-cr-on-the-board/journeys-run.journey.json`, the seats board of 20:35:13 UTC, and
  `rust/board/README.md`). Nothing was written on #53, which stayed open. The board ran that image until this run.
- The image of `cd4e6de` (`88ac4f67…`) had run on no board.

## Method

1. `python3 rust/board/tools/build_image.py --out <dir>` in a checkout at `origin/main` `cd4e6de` (the
   coordinator's, detached): 40.2 s, through `heavy`, in a mount namespace of bubblewrap. Its last line:
   `IMAGE {"bytes": 1617932, "crc32": "0xabbac94a", "sha256": "88ac4f67a331…", "commit":
   "cd4e6de13c06bc6e1f00816c84b9fe104c5104c7", "differs": 0}` (`tool.log`, `image.json`, `build.log`).
2. `python3 rust/board/tools/hw_worker.py --image <dir>/specte-board.bin --out <dir>/board --as
   'specte-rs#coord-20261210~est=15m~m1-the-image-of-main' --writer openocd`, with the system `python3`, from the
   same checkout, begun at 2026-12-10T07:13:37Z; exit code 0 (`hw_worker.log`, `board.json`).

## Result

**Twelve of twelve pass: 12 journeys, 46 checks, 0 false. The journeys took
397 s on the board, from 2026-12-10T07:15:29Z.** All twelve are PASS.

| journey | result | seconds | checks | journey | result | seconds | checks |
|---|---|---|---|---|---|---|---|
| `identity` | PASS | 0.0 | 8 | `register` | PASS | 33.3 | 6 |
| `recover` | PASS | 35.9 | 6 | `session` | PASS | 30.0 | 6 |
| `export` | PASS | 20.7 | 2 | `reset` | PASS | 12.9 | 2 |
| `export-more` | PASS | 64.8 | 6 | `generate` | PASS | 68.7 | 7 |
| `derivation` | PASS | 43.4 | 3 | `again` | PASS | 20.8 | 1 |
| `passphrase` | PASS | 24.0 | 3 | `words24` | PASS | 42.4 | 4 |

- **The image on the board is the image that was built.** The firmware's own `!identity`: `1617932` bytes,
  crc32 `0xabbac94a`, `image_unit: PASS`, `wallet: true`, `crypto:
  specte-wallet`, spec `8eab8c3d…`, renderer `embedded-graphics`, profile `release`.
- **One write.** The board ran the image of `9beb203` (crc32 `0xafbdaa85`); the flash was read whole first, to
  `ai-legion-small:/opt/bench/backups/specte-before-20261210-071351.bin`; OpenOCD reached the board under reset,
  wrote, verified and reset; the board came up on its own reset (`boots: 1`).
- **The debugger's registers.** `DEMCR` after the write: `['0x1000000', '0x802e36e']`. `DBGMCU_CR`:
  `0x7` before the put-back, `0x0` written, `0x0` after:
  restored.
- The seat: taken at 2026-12-10T07:13:37Z, given back by the worker at about 07:22 UTC (about 8 minutes 30 seconds).

## What this closes

The acceptance of milestone 1 (#53): an image with the wallet, built from `main` at `opt-level = "s"`, passes the
twelve journeys on the board, twelve PASS, none KNOWN FAIL. It is met on the owner's snapshot of 2026-12-10. The
run of 2026-12-09 on `9beb203` had met it first, and was never recorded.

## Limits

- One run: one write, one pass of the journeys. It says the image passes, not how it behaves over hours (the
  sixteen runs of 2026-12-09 say that of the image of `66d823a`).
- What a journey checks is in `journey.py`: the keys against its own derivation, a signature judged by Bitcoin Core
  (`bitcoind`, regtest, synthetic material). The story suites were not run on this image (that is milestone 2,
  unit 2 of the window).
- The evidence is the output of the tools as they wrote it; nothing in it was edited. The console log and
  `journey.json` carry the test mnemonic of the stories and the keys of the journeys, which are synthetic.

## Reproduce

In a checkout of the commit: the two commands of the method. `build_image.py --expect
88ac4f67a33152d9db127082e85b5d4ae960980bd40ac77f9596b35383ddd53b` says whether an image is this one.

## The board

It is left on this image, up, as the last journey left it (`DBGMCU_CR` `0x0`). The place is free.
