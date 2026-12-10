# Milestone 2 on the board: the story suites from the image of `main` (2026-12-10)

Written at 11:40Z by the coordinator session of the window of 2026-12-10
(`docs/windows/2026-12-10-completion-window.md`, unit 2). The evidence is in the directory beside this file; the
table is read from it by the coordinator's script.

## Question

The acceptance of milestone 2 (#54): "Both story suites of the harness pass on the board, from the image of `main`,
with the wallet." Its proof run, in the words of the issue: "both suites on the board, on the image built from
`main`; the counts and the log under `docs/research/experiments/`; a comment here with the paths", and "a run of
both suites and the journeys on one image".

## Method

One command, the worker of the board: `python3 rust/board/tools/hw_worker.py --image <dir>/specte-board.bin
--out <dir>/board --as 'specte-rs#coord-20261210~est=2h~m2-story-suites-on-the-board' --no-journey --then
'/tmp/opencode/specte-coord/m2-run.sh {console}'`, with the system `python3`, from the coordinator's checkout at
`origin/main` `7d4bf6e`, begun at 2026-12-10T07:46:21Z. The image is the one of `main` at `7d4bf6e`, built
at fixed paths (`IMAGE` in `image.json`: `1617932` bytes, crc32 `0xabbac94a`, sha256
`88ac4f67a33152d9db127082e85b5d4ae960980bd40ac77f9596b35383ddd53b`), the same bytes as the image of `cd4e6de` that ran the twelve journeys at 07:15Z.

- The worker read the board's identity against the image: the board already ran it (`!identity`:
  1617932 bytes, crc32 `0xabbac94a`, `wallet: true`, spec `8eab8c3d…`), so
  nothing was written; the board was brought up and the console handed to the command of `--then`.
- `m2-run.sh` ran `tools/run_stories.py --target serial --console <url> --spec 8eab8c3db924fc4e925b7c5191e8e48a9fbcebaf
  --suite <suite> --wipe --out <dir>/<suite>` once per suite, with the `.venv` of the checkout: `recorded` from
  2026-12-10T07:46:44Z to 2026-12-10T08:00:51Z, `edges` from 2026-12-10T08:00:51Z to 2026-12-10T08:22:43Z,
  `wallet_types` from 2026-12-10T08:22:43Z. Each story starts from `!wipe`. The exit status of each was 0.
- The board said `sd: false` (no card in the slot; none goes into it in this window), and the tool says so before the
  first story: "board: no SD card; a story stops as skipped at its first step that needs one".

## Result

**101 stories in three suites: 96 pass, 0 fail, 5 skipped, 0 not judged; 831 s of stories on the board.**
Every story the board could judge passed. The 5 skipped are the stories that come to a step which
needs an SD card, and the board reports none.

| suite | stories | passed | failed | skipped | not judged | seconds |
|---|---|---|---|---|---|---|
| `recorded` | 38 | 35 | 0 | 3 | 0 | 312 |
| `edges` | 59 | 57 | 0 | 2 | 0 | 479 |
| `wallet_types` | 4 | 4 | 0 | 0 | 0 | 39 |

The skipped, each at its step of the card:

| suite | story | where it stopped | seconds | what the tool says |
|---|---|---|---|---|
| `recorded` | `crawl.013` | after step 8 of 9 | 9.8 s | step 8 needs an SD card; the target reports none |
| `recorded` | `crawl.019` | after step 8 of 9 | 9.8 s | step 8 needs an SD card; the target reports none |
| `recorded` | `crawl.020` | after step 6 of 7 | 7.8 s | step 6 needs an SD card; the target reports none |
| `edges` | `edge.007` | after step 6 of 8 | 7.8 s | step 6 needs an SD card; the target reports none |
| `edges` | `edge.036` | after step 6 of 7 | 7.8 s | step 6 needs an SD card; the target reports none |

## What this says, and what it does not

- It says: the image of `main` at `7d4bf6e`, with the wallet, passes every story of both suites on the board that
  does not need a card, and (the run of 07:15Z, `2026-12-10-m1-on-the-image-of-main.md`) the twelve journeys on
  the same bytes. The proof run that #54 asks for is made.
- It does not say the five stories of the card pass: they were not judged. The port has no SD card at all (#136),
  and a card in the slot is a step for a hand (#39). They stay open on #54.
- The stories replay recorded steps against the port; what they prove of the crypto is what the stories check. The
  tiers of that are the work of #145.
- One run of each suite.

## Evidence

`board.json` (the worker's report), `console.log` (the worker's console), `hw_worker.log`, `image.json`,
`suites.txt`, `recorded.log`, `edges.log`, `wallet_types.log` (one line per story, the JSON summary at the end),
`traces.tar.gz` (the trace of every story under `traces/`, and what the tool kept under `serial/` and `artifacts/`,
as it wrote it: volatile text masked by the tool). Nothing in it was edited.

## The board

It is left on this image, up, as the last story left it. The place is free.
