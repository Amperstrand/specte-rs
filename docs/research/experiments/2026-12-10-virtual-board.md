# The loopback as the virtual board: both story suites, with and without the real wallet, and the card that is not there

Date: 2026-12-10 (Hermes session, on the owner's request of that morning: plan and execute what
can be done without hardware). Issues: #136 (the plan), #54 (milestone 2, where the board run
stands). The runs were made in a plain copy of `origin/main` (`git archive`), with a build
directory of its own; no board was touched.

## Question

Do both story suites pass against the port's own device stack on the host, with the real wallet?
And what happens to the five stories that are skipped for a missing SD card when the loopback
says a card is present?

## Method

`rust/board/tools/loopback_console.py` served the example of the device crate
(`cargo build --offline -p specte-device --example loopback --target x86_64-unknown-linux-gnu`)
on a local socket; `tools/run_stories.py --target serial --console socket://… --spec 8eab8c3
--wipe` ran the suites against it. Four runs, each on `origin/main` at `cd4e6de`:

1. Without the wallet, at `9a5df81` the day before (the note of #54's comment): the reference.
2. With the real wallet: the example started with `--wallet=real`.
3. and 4. With a loopback changed in the copy to answer `"sd": true` and nothing behind it:
   the five card stories by id.

That the wallet was the real one was read from the device, not assumed: `!identity` through
`loopback_console.py --real` answers `"wallet":true, "crypto":"specte-wallet",
"entropy":"host-urandom"`; through a loopback without the flag it answers `"wallet":false,
"crypto":"recorded", "entropy":"not built in"`.

## Result

| run | suite | stories | pass | skipped | fail | steps judged | time |
|---|---|---|---|---|---|---|---|
| 2, real wallet | `recorded` | 38 | 35 | 3 | 0 | 253 | 5 min 16 s |
| 2, real wallet | `edges` | 59 | 57 | 2 | 0 | 380 | 7 min 57 s |
| 3, a card said present | `recorded`: `crawl.013`, `crawl.019`, `crawl.020` | 3 | 3 | 0 | 0 | | 31 s |
| 4, a card said present | `edges`: `edge.007`, `edge.036` | 2 | 2 | 0 | 0 | | 21 s |

- Run 2 gives the figures of run 1 and of the board without the wallet (#25): the real wallet
  changes nothing the suites can see. The five skips are the card: `crawl.013`, `crawl.019`,
  `crawl.020`, `edge.007`, `edge.036`, each before its "Save to SD" or "(plaintext)" step
  (`tools/run_stories.py:143,160`).
- Runs 3 and 4: the five stories pass as soon as the loopback says a card is present. Nothing
  was written anywhere: the port has no storage code (`firmware/src/main.rs:239`,
  `examples/loopback.rs:85`: "no SD card and nothing that could use one"), and "Save to SD card"
  is a transition of the model to an alert.

## What this says

1. **Milestone 2 is reached in the virtual loopback except for the card and the board.** The
   acceptance of #54 is "both story suites pass on the board, from the image of `main`, with the
   wallet": on the host, with the wallet, 92 of 97 stories pass and 5 wait for a card. A board
   run has to confirm the hardware around it (the display, the console, the USB device stack),
   and no longer has to find what the suites would find.
2. **The suites prove the screens, not the storage.** A card that does not exist lets the five
   card stories pass. That is the gap #136 closes: a storage seam in the device crate, a host
   backend over a FAT image file, and the session writing what the legacy writes; then a card
   that is absent makes the port show the firmware's alerts, and a card that is present holds
   the files with the legacy's names.
3. **The loopback is where the board run should be prepared**: both suites take 13 minutes on
   the host against 15 to 35 on the bench, and need no seat.

## Limits

- The five card stories were run with a loopback patched in the copy only; that patch is not
  kept and is not in any pull request.
- The board itself is not judged here: the display path, the SDMMC peripheral, the USB device
  stack and the entropy of the chip are the board's.
- The identity summary of the story tool names `spec` and `board` only; the wallet was read
  with a separate `!identity`, before and after the runs, through the same flag.
- The traces were written under a scratch copy that is not kept; the commands below write them
  again.

## Reproduce

From a checkout whose `.venv` is made from `requirements.txt`, with a build directory of its own:

    CARGO_TARGET_DIR=<own> python3 rust/board/tools/loopback_console.py --real --port 7100
    .venv/bin/python tools/run_stories.py --target serial --console socket://127.0.0.1:7100 --spec 8eab8c3 --wipe --suite recorded --out build/stories-loopback-recorded
    .venv/bin/python tools/run_stories.py --target serial --console socket://127.0.0.1:7100 --spec 8eab8c3 --wipe --suite edges --out build/stories-loopback-edges

`--real` is the change of the pull request this note belongs to. For runs 3 and 4: in a copy,
replace `"sd": false` by `"sd": true` in `rust/board/device/examples/loopback.rs`, build again,
start the console without `--real`, and run the five stories by id with `--suite recorded
crawl.013 crawl.019 crawl.020` and `--suite edges edge.007 edge.036`.

## Next

The storage seam of #136: `present`, `write`, `list`, `read`, `remove` in the device crate; a
host backend over a FAT image (`dd` an empty file, `mkfs.vfat` it); the five writes with the
legacy's names; the absent-card alerts; then the run in a tier of the gate. Sparrow can then read
the same image (#138).
