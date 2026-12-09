# The baseline of milestone 1: the twelve journeys on the image of `main`, with the wallet (2026-12-09)

**What this is.** The first run of the twelve journeys on an image with the wallet built from `main`, after the integration points of 2026-12-09. It is the baseline of milestone 1 (#53): eleven journeys pass and one fails, on the defect the port is known to have (#51; its fix is #66).

**The image.** Built from `main` at `1e76e9e` (2026-12-09, 11:04 UTC): `cargo build --release -p specte-board --target thumbv7em-none-eabihf --features wallet`, with the board's profile `opt-level = "s"` (#45), then `arm-none-eabi-objcopy -O binary`. 1,599,820 bytes; sha256 `fd2146ca82c4272c362d24f3b9897cc117587cf1652d3166f7d91d45322266eb`. The firmware says of itself `image: {"bytes": 1599820, "crc32": "0x8d1c2dbd"}`, and `image_unit: PASS`.

**How it ran.** One command, from a checkout of `main`:

```
python3 rust/board/tools/hw_worker.py --image specte-board.bin --out evidence \
    --writer openocd --as 'specte-rs#baseline~est=30m~twelve-journeys-on-main-with-the-wallet'
```

Run by the lane of #25, at the owner's word of 2026-12-09. 11:04:55 to 11:13:05 UTC; the tool's exit status is 0.

- The place `f469-specter-film` was free. It was taken under that name and released at the end.
- The board ran another image. The flash was read whole before anything was written: `ai-legion-small:/opt/bench/backups/specte-before-20261209-110455.bin` (`3d6bea899fb7`).
- OpenOCD wrote, verified and reset the board. It booted after the first write. The model was parsed in 281 ms; the first screen took 33 ms to draw and 139 ms to present. The board came up on a reset of its own.

**The journeys.** They began at 11:06:25 UTC.

| journey | result | seconds |
|---|---|---|
| `identity` | PASS | 0 |
| `recover` | PASS | 35.8 |
| `export` | PASS | 21.0 |
| `export-more` | PASS | 65.0 |
| `derivation` | PASS | 43.4 |
| `passphrase` | KNOWN FAIL | 15.2 |
| `register` | PASS | 33.5 |
| `session` | PASS | 29.9 |
| `reset` | PASS | 12.9 |
| `generate` | PASS | 68.6 |
| `again` | PASS | 20.8 |
| `words24` | PASS | 42.2 |

`passphrase` fails both of its checks, `the_key_is_the_one_of_the_words_and_the_passphrase` and `nothing_of_the_words_alone_is_answered`: the defect of #51.

**What it says.**

- The image with the wallet builds from `main` again and runs on the board, since #45.
- The verdict is that of the sixteen runs of the board window of 2026-12-08, on the image of `main` of that day built by hand at `"s"`: eleven pass, and `passphrase` fails as known.
- Milestone 1 is done when a run like this one passes twelve of twelve. That needs #66 on `main`, and one more run.
- The board is left on this image.

**The evidence, and what is not in it.** In `2026-12-09-baseline-milestone-1/`: `journey.json` as `journey.py` wrote it, `board.json`, `console.log` (every line of the console), `hw_worker.log` (what the tool said), and eleven pictures of the panel.

The journey `generate` makes a key from the entropy of the chip, and the tool keeps the twelve words it read from the panel. In this copy those words are masked and the picture of the phrase screen is not kept: a key made from real entropy is not test material (`AGENTS.md`). Every verdict, check, fingerprint and timing is as the tool wrote it. The evidence of 2026-12-08 on `main` keeps such words and such pictures; what is done about that is #69.
