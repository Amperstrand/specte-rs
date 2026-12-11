# Two images of `main` on the board, 2026-12-10, afternoon (#144, #153)

The coordinator of the window of 2026-12-10 (`docs/windows/2026-12-10-completion-window.md`) put two
images of `main` on `f469-specter-film` in the afternoon and ran the same three things on each: the
twelve journeys of `rust/board/tools/journey.py`, the table of the host's requests
(`rust/board/tools/commands.py`), and the three story suites (`tools/run_stories.py --target serial
--wipe`, one run per suite, each story from `!wipe`). One command of `rust/board/tools/hw_worker.py`
for each: the seat taken under a signed name, the whole flash read to a dated file before the write,
one write by OpenOCD, the board left up on its own reset, `DBGMCU_CR` put back to `0x0`, the seat
given back. The seat is `/root/bench/SEATS.md`, entries of 15:18, 16:11, 16:12 and 17:04 UTC.

| | the image with #154 | the image of the `main` of 16:01 UTC |
|---|---|---|
| commit of `main` | `6ae223f` | `eb0d4eb` |
| image, sha256 | `06009610ad930085e92238243810dd6c83d1d3a906f7a991ee65414631ce1348` | `3227c742511eebb5fe4871aa19fa5f78ed7bd2d9cfe80867e1844d21533b5d13` |
| bytes, crc32 | 1,631,612, `0xe0b03a60` | 1,675,644, `0xce70afa3` |
| built (`rust/board/tools/build_image.py`, at fixed paths) | 15:15:25 UTC, 38.3 s | 15:46:06 UTC, 38.0 s, on `ce72164`; built again on `eb0d4eb` at 16:02:08 UTC: the same bytes (`differs: []`) |
| the run, UTC | 15:18:20 to 16:08:32 | 16:11:12 to 17:01:33 |
| the image on the board before | `3f259435…` (`5a200cc`; 1,619,596 bytes), read whole to `specte-before-20261210-151820.bin` | `06009610…` (`6ae223f`), read whole to `specte-before-20261210-161125.bin` |
| the journeys | 12 of 12, 15:19:58 to about 15:26:40 | 12 of 12, 16:13:03 to about 16:19:47 |
| the table of the host | 23 requests, 32 checks, `ok: true`, 15:26:51 to 15:31:02 | the same, 16:19:57 to 16:24:06 |
| `recorded` | 38 stories: 35 pass, 3 skipped, 15:31:02 to 15:45:07 | the same, 16:24:06 to 16:38:12 |
| `edges` | 59: 57 pass, 2 skipped, 15:45:07 to 16:06:46 | the same, 16:38:12 to 16:59:46 |
| `wallet_types` | 4: 4 pass, 16:06:46 to 16:08:32 | the same, 16:59:46 to 17:01:33 |
| the three suites | 96 pass, 0 fail, 5 skipped, of 101 | the same |

## What the two images are

- `6ae223f` is `main` with #154: the review of a transaction complete where the renderer gets it,
  the slide of a finger, and the confirmation bound to the transaction that was reviewed.
- `eb0d4eb` is that and #153, #169, #168, #165 and #155. Of the five, #153 alone touches what the
  firmware embeds: `rust/model/spec.json` gains 2,081 lines (the stories of the research). So the
  bytes differ by 44,032. At the first screen the model parses the spec in 316 ms where it took
  289 ms, and holds 1,778,804 bytes of heap where it held 1,623,880, of 15,241,216. The image of
  `ce72164` and the image of `eb0d4eb` are the same bytes: #155 changes nothing of the firmware.

## What the runs show, and what they do not

- **The journeys carry their own checks.** Each key is checked against its own derivation: from
  the words in `generate`, for each path in `export-more`; and in `recover` against the known
  vectors. In `recover` and `generate` what the device signed went to Bitcoin Core, which finalized
  it, took it into its mempool and mined it (`core_finalized`, `core_mempool`, `core_mined`). In
  `reset` (#156) the words of the host are refused without a PIN and no screen opens over the PIN
  pad. In `identity` the figure the board gives of its image (its bytes and its crc32) is that of
  the file (`image_is_the_file`), and the CRC unit of the chip agrees with its model
  (`unit_agrees_with_the_model`).
- **The table of the host** reads the same on the two images, and as on the run before #154
  (the table of 12:30 UTC, on the image of `3cf5861`): 20 rows word for word in each comparison;
  three answers differ in their random or derived values only (`getrandom`, `sign`, `slip77` after
  a key made on the device). The
  row `sign`: one tap on `Confirm`, the panel showing `Inputs: 0.50000000 tBTC from "Default"`,
  22.5 s, and Bitcoin Core finalized the PSBT with the signatures of the device, took the
  transaction and mined it.
- **The five skipped** are stories with a step that needs an SD card; the board said `sd: false`
  throughout and no card was put in the slot. They stay on #54.
- **Not shown:** the slide of the review on the board's own panel. Nothing that the console can
  drive moves a finger on the page; that is on #39 for a hand at the device.

## The files

`m6-6ae223f/` and `m7-eb0d4eb/`: `image.json` (the commit, the tree, the toolchain, the lock, the
digests), `board/journey.json` with `console.log` and the twelve pictures, `table/commands.json` and
`commands.md` with `began.end`, `suites/*.json` (the result line of each suite), `suites.txt`, and
`hw_worker.log` (what the worker did and said). The traces, the serial logs and the binaries stay in
the coordinator's scratch.
