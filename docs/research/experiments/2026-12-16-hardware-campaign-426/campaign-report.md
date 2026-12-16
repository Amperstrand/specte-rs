# The hardware campaign of #426 on the board (2026-12-16)

The campaign of #426, on the STM32F469I-DISCO at the bench, every action through the worker of the board
(`rust/board/tools/hw_worker.py`): the journeys of the wallet and the two story suites on the image of `main`
(the baseline), the journeys of the card on the image with `satochip`, then the journeys of the worker itself
and the three suites twice on the image of `main` after the two defects the campaign found in the tools were
corrected. Lane `hw-campaign-426`, in the window `docs/windows/2026-12-16-hardware-campaign-426.md`, from
2026-12-16T15:13:11Z. The tools are those of the `main` named with each run. The evidence is in
[`evidence/`](evidence/): what each run of the worker wrote of the board (`runs.json`), the images
(`images.json`), the journeys and the stories as the tools judged them, the probes of the console, and five
pictures the board gave.

Three writes of the flash, each after a whole read of it to the bench host, each with `DBGMCU_CR` read back
at its reset value; the card: the public test vectors, nothing on it provisioned or changed.

## Outcome

- **The baseline stands.** On the image of `e4e4cf3` (`wallet`): the twelve journeys 12 of 12 (56 checks), the
  suite `recorded` 35 passed and 3 skipped, the suite `edges` 57 passed and 2 skipped, none failed; the five
  skipped are the stories that need an SD card, and the unit has none.
- **The card is at parity on the board for what the policy of the window allows**: with `--port`, the seven
  journeys of the card that leave the card as it is, 7 of 7 (25 checks), and five rounds of them three times
  (the first, without the reset of #444: 30 of 35; the other two: 35 of 35 journeys, 125 of 125 checks each).
- **Three defects of the tools were found, corrected on the board and merged**: the worker's own journeys had
  stopped on every board since #172 and #267 (#436, merged before the baseline); every line read from the
  console of a board cost the second of the port (#443); and the journeys of the card could run on the
  loopback alone, with no reset of the board between two runs (#444).
- **Sustained, on the image of the `main` of the afternoon (`0b6e38e`): the worker's own journeys three
  times (36 of 36, 168 checks) and the three story suites twice (192 stories passed, 10 skipped for want of
  an SD card, none failed) in 74 minutes.**
- **What did not run, and why**: USB (the firmware has no USB device stack: `rust/board/README.md`), QR
  through a scanner (no GM65 on the unit), the SD card (none), the power cycle (the worker has no step
  that cuts the supply of the unit), the second factor and the handshake of the card (read from the source
  only), the card's supply cut in an exchange, a PIN changed or a card provisioned (the policy of the window
  forbids it).

## The images

| which | `main` | features | bytes | `image.crc32` | sha256 |
|---|---|---|---|---|---|
| the baseline | `e4e4cf35` | `wallet` | 1,521,788 | `0xa5151027` | `6de7e78d…` |
| the card | `190f1b2e` | `wallet`, `satochip` | 1,552,508 | `0x04ca3ff1` | `712039d4…` |
| the afternoon | `0b6e38e5` | `wallet` | 1,521,796 | `0xddc78b44` | `3c921631…` |

Each built by `rust/board/tools/build_image.py` from the checkout of `main`, and written by the worker with
OpenOCD after a whole read of the flash to `/opt/bench/backups/` of the bench host (`runs.json` has the
digest of each). The third is the `main` after #443 and #444, and the firmware is that of #445 and #446.

## The baseline (2026-12-16T15:13Z to 16:55Z, `e4e4cf35`)

The worker wrote the image (the board ran one of another day), brought the board up and handed the console to
the journeys and the two suites. [`evidence/baseline/`](evidence/baseline/).

| what | verdicts | checks or steps | time |
|---|---|---|---|
| the journeys of the wallet (`journey.py --port`) | 12 of 12 | 56 checks | 7 min 15 s |
| `recorded` (38 stories) | 35 passed, 0 failed, 3 skipped | 253 of 256 steps | 13 min 0 s |
| `edges` (59 stories) | 57 passed, 0 failed, 2 skipped | 380 of 383 steps | 19 min 55 s |

The journeys: `identity` (8 checks), `recover` (6), `export` (2: the code on the panel is the origin and its
slip132 form), `export-more` (6), `derivation` (3), `passphrase` (3), `register` (6: a wallet registered, a
transaction signed and judged by Core: finalized, in the mempool, mined), `session` (6: a locked device refuses
the fingerprint, the xpub and a transaction; nothing is kept over a reset), `reset` (4), `generate` (7),
`again` (1), `words24` (4). The skipped stories are `crawl.013`, `crawl.019`, `crawl.020`, `edge.007` and
`edge.036`: each stops at its first step that needs an SD card ("the target reports none").

## The card on the board (`190f1b2e`, with `wallet,satochip`)

`satochip_journey.py --port <console of the worker>`; the tool resets the board over the console before each
run (#444). [`evidence/satochip/`](evidence/satochip/). The card in the slot of its shield holds the public
test vectors (report 6 of `2026-12-07-hardware-hil`); the boot report of the device says the smartcard is in the
slot with 5 of 5 PIN tries left, in every run of the day.

| run | what | verdicts | time |
|---|---|---|---|
| one run | `boot`, `unlock`, `key`, `sign`, `signmessage`, `refusals`, `session` | 7 of 7, 25 checks of 25 | 119.9 s of journeys |
| soak 1 | five rounds, no reset between them (the tool of before #444) | 30 of 35: `boot` fails in rounds 2 to 5 | — |
| soak 2 | five rounds, the tool resetting the board | 35 of 35, 125 of 125 | 13 min 9 s |
| soak 3 | five rounds, with the console of #443 | 35 of 35, 125 of 125 | 5 min 41 s |

- `key`: the fingerprint is `73c5da0a` and the xpub is that of the vectors (`tpubDC8ms…DsP4zbQ1M`), the wallet
  `Default` is there. `sign`: a transaction through Core, finalized, in the mempool, mined. `signmessage`: the
  signature recovers to the key derived here. `refusals`: slip77 and the recovery phrase are refused.
  `session`: a locked device refuses the fingerprint, the xpub and a transaction; the same key after the PIN;
  nothing is kept over a reset, and the same key after it. The signing journey passed sixteen times in a row on
  this day (one run and three soaks of five rounds).
- **Soak 1 is the finding of #444, not a fault of the firmware**: `session` ends with the device unlocked, and
  `boot` wants a device as it boots; a board left as the round before left it fails four checks of `boot`
  (`asks_for_the_pin_of_the_card`, `refuses_fingerprint_before_the_pin`, `refuses_xpub_before_the_pin`,
  `refuses_listwallets_before_the_pin`) while the six other journeys pass.
- The pictures are in [`evidence/pictures/`](evidence/pictures/): the PIN of the card asked, the main menu, a
  confirmation, the message signed, the phrase refused.

## The defects of the tools

**A line of the console cost a second (#443).** `SerialPort.readline` (`rust/board/tools/console.py`) read
512 bytes before it looked at what it held, and pyserial's `read` waits for as many bytes as it is asked for,
until its time is up (the second of the port). The boot report of the board is twelve lines in 3.1 s on the
wire; the tools read it in 12.0 s, a line a second, and every answer of a journey shorter than 512 bytes cost
the same. Found because the boot probe of the tools (the same `SerialPort`) had the lines a second apart
while a plain socket to the same port of the bench had them as the board wrote them
([`evidence/console/`](evidence/console/)); reproduced without a board, a pair of pseudo-terminals behind the
ser2net binary of the bench and a script that writes the lines of a boot report when the board wrote them:
12.0 s before the correction, 3.2 s after. The correction: a line that is held is returned without a read; a
read asks for one byte and then takes what came with it. On the board, the boot report as the tools read it went
from 12.0 s to 3.2 s, and a round of the seven journeys of the card from 119.8 s to 44.4 s.

The harness of the stories had made the same observation for itself (`python/specter_harness/serial_board.py`:
the port is opened with a timeout of ten milliseconds and a reader thread joins the pieces; IMP-050), which is
why the two story suites did not gain from #443: their time is the pacing of a step on a board (0.8 s for the
screen to settle, `--pacing quiet`) and the start-over of every story (`!wipe`).

**The journeys of the card ran on the loopback alone, with no reset between two runs (#444).** `--port` opens
the console the worker hands on; the tool resets the board over the console before the journeys, and `--booted`
is for a board that was reset already.

**The worker's own journeys had stopped on every board (#436, merged before the baseline).** Without
`--no-journey` it stopped with `AttributeError: 'Namespace' object has no attribute 'card'` since #172 and
#267, and every run went by `--no-journey` and a wrapper. What the three runs above are: its first runs on a
board.

Neither pull request of the two above changes `tools/gate.sh`: it is one of D1 and the window does not change
it. The two new test files (`test_console.py`, 5 tests, 0.04 s; `test_satochip_journey.py`, 8 tests, 0.1 s)
are in the tree and not in the list of the gate; their lines wait for the owner's word (#426).

## The device, from the wire

From the acknowledgement of the reset to the first screen: 3.05 to 3.16 s, the same before and after #443, read
by a plain socket to the port of the bench ([`evidence/console/boot-probe-raw.txt`](evidence/console/boot-probe-raw.txt)),
and the same figures once the tools read the report whole
([`boot-probe-tool-before.txt`](evidence/console/boot-probe-tool-before.txt),
[`boot-probe-tool-after.txt`](evidence/console/boot-probe-tool-after.txt): the lines and their times are those
of the wire; before #443 the tools held each a second). On the image with `wallet,satochip`: the SDRAM test and
the display at 1.3 s, the touch controller at 2.3 s, `card: absent` at 2.4 s, the smartcard in the slot at 2.8 s,
the spec parsed in 513 ms, the board up at 3.16 s. The image with `wallet` alone has no line of the smartcard
and parses the spec in 134 ms. The first screen took 70 ms and 56 ms to draw on the two images, and 171 ms to
present on both.

## The worker's own journeys, and the sustained loop (`0b6e38e5`)

The image of `main` after the two corrections (its firmware is that of #445 and #446). The worker wrote it — the
third write of the day, a whole read of the flash to the bench host first, `DBGMCU_CR` read 0x7 before and 0x0
after — and for the first time on a board ran its own journeys: `hw_worker.py` without `--no-journey`.
[`evidence/sustained/runs.json`](evidence/sustained/runs.json).

| the worker with its journeys | verdicts | checks | the twelve took |
|---|---|---|---|
| after the write (18:08Z) | 12 of 12 | 56 of 56 | 2 min 43 s |
| again, no write: a reset over the console (19:23Z) | 12 of 12 | 56 of 56 | 2 min 42 s |
| a third time (19:26Z) | 12 of 12 | 56 of 56 | 2 min 42 s |

The same twelve took 6 min 54 s on `e4e4cf3` with the console of before #443: `recover` 36 s to 20 s,
`derivation` 44 s to 13 s, `session` 33 s to 4 s, `generate` 72 s to 37 s, `words24` 46 s to 15 s. On a board
that already runs the image the worker resets it over the console, and the device is at its first boot again
(`state pin.setup.choose` in the boot report; what the port keeps over a start-over is the matter of #338), so
the path repeats with no hand between two runs.

The loop then, on the console of the first of those runs: the three suites, twice, every story from `!wipe`.

| cycle | `recorded` (38 stories) | `edges` (59 stories) | `wallet_types` (4 stories) | time |
|---|---|---|---|---|
| 1 (18:13Z to 18:48Z) | 35 passed, 3 skipped, 0 failed; 253 of 256 steps | 57 passed, 2 skipped, 0 failed; 380 of 383 | 4 passed; 32 of 32 | 34 min 34 s |
| 2 (18:48Z to 19:23Z) | 35 passed, 3 skipped, 0 failed; 253 of 256 | 57 passed, 2 skipped, 0 failed; 380 of 383 | 4 passed; 32 of 32 | 34 min 46 s |

The skipped are the same five stories as in the baseline, for the same reason. The place was held from 18:08:34Z
to 19:22:44Z (74 min 10 s). With the baseline, the two suites of stories ran three times on this day on a board
and gave the same verdicts each time.

**A mistake of the wrapper of the lane, as it is on the file.** Inside each cycle the wrapper ran
`journey.py --port` once more by itself, for a second set of journeys. The tool takes a board the worker brought
up; it found the device where the stories before had left it, and refused as it must (`pin` refused in
`menu.main`, then in `xpubs.create_wallet`): two runs of 18 s, lost, and on the file as the errors they are
(`journeys_by_the_wrapper`). The journeys of this image are those of the worker, above. And a third cycle the
wrapper began was stopped by the lane, its journeys on their own; its suite did not start.

## Run it again

What ran on the wallet is three commands, and the first two are the journeys of the wallet on a board:

```
rust/board/tools/build_image.py --out <dir>                      # the image of main, with wallet
rust/board/tools/hw_worker.py --image <dir>/specte-board.bin --out <dir>/board \
    --as 'specte-rs#<issue>~est=90m~<label>' --then '<script> {console}'
```

The worker takes the place, reads the whole flash to the bench host, writes the image if the board does not
run it (a reset over the console if it does), brings the board up, runs the twelve journeys, and hands the
console to the command of `--then`; when that ends it releases the place and writes `board.json`. The script
the campaign gave it ran the three suites, one after the other, from a checkout of `main`:

```
tools/run_stories.py --target serial --spec fa39eb7f9787c59a2a7f47e7970b2f281be606cd --wipe \
    --suite recorded --console "$1" --out <dir>/stories-recorded
```

once for each of `recorded`, `edges` and `wallet_types`. A port is named to the tool by `--spec` alone, the
legacy commit its spec compiled in (the boot report says it, and the prefix is enough): `--image` is the bundle
of the legacy firmware, and refused with a port's image. For the card: the image built with
`--features wallet,satochip`, the worker with `--no-journey --then 'rust/board/tools/satochip_journey.py
--port {console} --out <dir>'`, and `N` rounds are `N` commands of that kind, or a loop around one console
the worker holds (`--then` may be a loop; one round took 44 s). Each story and each journey leaves its
trace, its pictures and its verdict under the directory of `--out`; the verdicts of this day are the files of
`evidence/`.

## Parity on the board: the wallet alone, and with the card

| what | `wallet` | with `satochip` | where |
|---|---|---|---|
| asks for the PIN before anything of a key | yes | yes (the PIN of the card) | `reset`, `session`; `boot`, `session` |
| fingerprint and xpub of the key | yes (the words of the vectors) | yes (the key of the card) | `export`, `derivation`; `key` |
| a transaction signed and judged by Core | yes | yes | `register`; `sign` |
| a message signed | not run on the board | yes | —; `signmessage` |
| a locked device refuses fingerprint, xpub, transaction | yes | yes | `session`; `boot`, `session` |
| nothing kept over a reset, the same key after | yes | yes | `session`; `session` |
| recover from words, with a passphrase, on other derivations | yes | — | `recover`, `passphrase`, `derivation`, `words24` |
| a key generated on the device, a wallet registered | yes | — | `generate`, `again`, `register` |
| the code of the key on the panel | yes | — | `export`, `export-more` |
| a wrong derivation and the phrase refused | — | yes | —; `refusals` |
| the PIN tries left, the second factor, the card provisioned or wiped | — | not run | the policy of the window |

## What this campaign adds to the issues it was to feed

- **#39 (the bench list)**: a GM65 scanner on the unit (the firmware says on every boot `scanner: waiting
  for the module to answer`; no story through the scanner ran); an SD card (five stories skipped, not passed);
  a way for the bench to cut the supply of the unit (the journey `power-cycle` of the loopback has no path on
  the board).
- **#60 (the worker)**: the path of the worker with its journeys ran on a board three times (#436 closed the
  crash); twice of the three with no write. Read on the way, and nothing to correct: after a write the
  lines the worker prints can be those of the image that ran before it (the board is reset to be asked
  what it runs, between the opening of the console and the write); the worker goes by `!identity` against
  the image expected, not by them (`boot_on`).
- **#144 (the review of a transaction)**: on the real panel, a transaction was shown and confirmed in every
  run of `register` and `sign` (twenty times in the day); what the review shows was judged by the journeys'
  checks, not read by a human: a reading is for the bench list.
- **#200, #201 (the QR encoder)**: codes of one key (the origin, its slip132 form, three other derivations)
  are drawn on the panel and read back from it by the journeys (`export`, `export-more`); a PSBT or a
  descriptor of two keys was not tried on the board.
- **#338 (storage over a power cycle)**: not run on the board (no way to cut the supply); over a reset, nothing
  is kept (`session` on both images).
- **#280**: nothing of this campaign is of it.
