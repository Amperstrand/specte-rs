# Report 6: the Satochip on the board (2026-12-16)

The journeys of the Satochip, on the STM32F469I-DISCO with a real card in the slot of its
shield, driven by `tools/satochip_journey.py` over the console of the board: the test vector
written to the card from the recovery screen of the device, a transaction signed through the
card and judged by a private Bitcoin Core, a message signed, the refusals, the session with
a reset in the middle, a wrong PIN, the change of the PIN, the wipe of the device. Ten
journeys of ten in one run of 129 s, 37 checks of 37; the signature again in two runs of
their own after restarts of the board. What made it possible: two features of the image
that are of a bench (`card-relay`, the card in the slot to a host over the console, by which
the card got its PIN; `bench-console`, a keeper on the console that keeps the console daemon
of the bench from sitting ten seconds on every line), a session command `card`, and `--only`
in the journey tool, for a board one reaches in turns. Lane `opencode-satochip`, in the
window of 2026-12-15/16, on `main` at `7493472` and the working tree of the pull request
of these changes. The evidence is in [`rust-board-06-evidence/`](rust-board-06-evidence/):
every line of the console of each run, the reports, the pictures the board gave, the boot
reports, the journal of the campaign that holds the unit, the digests of the images, and the
scripts of the bench as they ran.

Everything below was taken on two images, the figures of `tools/firmware.py`, the ones
`!identity` says ([images.json](rust-board-06-evidence/images.json)):

| image | features | bytes | `image.crc32` | sha256 |
|---|---|---|---|---|
| the keeper image (the journeys) | `wallet`, `satochip`, `bench-console` | 1,555,820 | `0x0f3e466b` | `5236b05e…` |
| the relay image (the card set up) | `wallet`, `satochip`, `card-relay`, `bench-console` | 1,530,684 | `0x42465ce8` | `a5344963…` |

The relay image is the smaller: with `card-relay` the wallet does not take the card (it is
the entropy wallet of the chip, and the card is the host's to speak to), so the client of the
applet is not in that image. Both were built before the commit, and before two comments of the
firmware changed (the module doc of `scard.rs`, the comment of the feature in `Cargo.toml`);
built again from the tree of the commit with those two comments as they were at the flash, in
the same place and in the order of the first build, each is the same byte for byte
([images-built-again.txt](rust-board-06-evidence/images-built-again.txt)).

## Outcome

- **The card in the slot is set up, from a host, through the console of the board.** The
  applet of the card of the unit (v0.16-0.2) was there without a PIN and without a seed, and
  nothing on the board sets a card up. With the relay image on the board, `satochip-tool
  --socket <path> setup` ran on the host against a relay (`tools/w6-relay.py` in the
  evidence) that turns the frames of `unix.rs` into commands `card` on the console:
  `set up: PIN and PUK of the card are set`, in 5 s, at 00:09:54Z
  ([`relay-tool.log`](rust-board-06-evidence/relay-tool.log)). The same relay read the card
  again after the journeys: `protocol 0.16, applet 0.2, PIN tries 5, PUK tries 3, seeded, set
  up`, master fingerprint `73c5da0a`, the one of the test vector, as the host derives it.
- **The ten journeys in one run, on the board** (00:30:55Z to 00:33:04Z,
  [the report](rust-board-06-evidence/runs/12-all-in-one-run/satochip-journey.json),
  [the console](rust-board-06-evidence/runs/12-all-in-one-run/console.log)), 37 checks of 37:
  `boot` (6), `wrong-pin` (3), `unlock` (1), `key` (4), `sign` (3), `signmessage` (2),
  `refusals` (2), `session` (7), `change-pin` (5), `wipe-device` (4). The run asks for the
  card as it is after `provision`; `provision` itself is of a card without a seed, and ran
  once, when the card was that (below).
- **The signature through the card, judged by Bitcoin Core.** Core funded the account of the
  card with 0.5 tBTC, the device showed the transaction on its panel
  ([the picture](rust-board-06-evidence/runs/12-all-in-one-run/04-confirmation.png): what it
  spends and from which wallet, the two outputs, the fee), `Confirm` was tapped, and the
  card signed: `complete`, in the mempool, mined (`confirmations: 1`), txid
  `62edc8fa…bba00cdf` in the run of ten. It was signed the same way at 00:17:53Z and at
  00:24:16Z ([04-sign](rust-board-06-evidence/runs/04-sign/),
  [10-sign-again](rust-board-06-evidence/runs/10-sign-again/)), the second after seven
  restarts of the board in between: each run of the tool starts with one, the journey of the
  session makes one, and the campaign of the bench made one.
- **The key is the card's, and it is the test vector.** The device says of the key what the
  host derives from the words: fingerprint `73c5da0a`, and the account key of BIP-84
  `tpubDC8m…P4zbQ1M`, after the PIN, after the reset of the session, and after the wipe.
- **The seed never leaves the card**: `slip77` is refused after its prompt, the way to the
  recovery phrase is refused (`error: Not available with a smartcard key`).
- **The session**: `Lock device` asks for the PIN of the card again, a locked device answers
  nothing of the key and shows no transaction, a reset keeps nothing (`PinScreen` after
  4.2 s), and the key after the reset is the same.
- **The card's PIN**: a wrong PIN is counted by the card (`4 of 5 attempts left…`,
  [the picture](rust-board-06-evidence/runs/12-all-in-one-run/02-pin-error.png)) and the PIN
  is asked for again; the PIN is changed on the card, the old one refused, the new one opens
  the menu, and it is changed back; the wipe of the device leaves the card alone: its PIN
  opens the menu and the key is the same.

## How the board was reached

- **The unit was not mine to keep.** A campaign of another lane (`f469-campaign.service`
  with `f469-console.service`, on the bench host) holds the unit in a cycle of 384 s and
  crash-loops on a known-good image that is gone (758 restarts when this was written); it
  was not touched, and it is for the owner to decide of
  ([`campaign-journal.txt`](rust-board-06-evidence/campaign-journal.txt)). Its cycle, from
  its line `armed`: at +25 s an injection cuts the supply of the card for 1.8 s with the core
  halted; at +247 s it restarts the console daemon (the FIFO is made anew); at +288 s it
  resets the ST-LINK over USB; at +313 s it resets the board, which boots anew; at +384 s it
  arms again. So the board has two turns a cycle: from about +45 s to +247 s (200 s), and
  from +316 s to the next injection (93 s). Every write and every run of this report was in
  one of them ([`tools/w6-flash.sh`](rust-board-06-evidence/tools/w6-flash.sh) and
  [`tools/w6-run.sh`](rust-board-06-evidence/tools/w6-run.sh) wait for the turn), under the
  flock of the bench and the lease of the place `f469-specter-film`, let go after each.
- **The console of the board is the console daemon's.** The daemon owns the port of the
  ST-LINK; a tool writes its lines to its FIFO and reads what the board said in its log. The
  daemon reads 1,024 bytes with a timeout of 10 s, and looks at the FIFO between two reads:
  with a console that says little, every line of a tool cost 10 to 20 s. The feature
  `bench-console` puts a keeper on the console: a line of 1,024 bytes every half a second,
  that the daemon hands on at once and a tool leaves out. With it `!identity` and its answer
  took about a second on this board (the boot journey: 6.5 s the first time, 5.5 s in the
  run of ten). The keeper's lines make the log of the daemon grow by about 2 KB
  a second while the image runs. The bridge between a tool and the daemon is
  [`tools/w6-console-bridge.py`](rust-board-06-evidence/tools/w6-console-bridge.py): what the
  board said as lines on its standard output, the lines of the tool to the FIFO (opened for
  each line, the way the daemon's own writer does, so a FIFO made anew is found), without the
  keeper's lines and without the acknowledgements the daemon's campaign gets for its
  `TEST_` lines; with `--reset` it sends `!reset` first. The journey tool takes it in
  `SPECTE_LOOPBACK`, the place of the loopback.
- **The card to a host: the command `card` and the feature `card-relay`.** The session
  takes `{"cmd":"card","apdu":"<hex>"}`, `{"cmd":"card","reset":true}` and
  `{"cmd":"card","present":true}`, asks the board (`Board::card`, a `CardAsk`), and says what
  the slot said: `{"event":"card","seq":N,"hex":"…"}`, the data and the status word of the
  answer, the ATR, or `01`/`00`; a line that is not one of the three, or an APDU that is not
  hex, is refused with the sequence unchanged. The firmware wires it to the slot only in an
  image with `card-relay`: there the wallet is the entropy wallet of the chip, `!identity`
  says `"smartcard":"reader"`, and the boot report has no line of the slot. **It is an image
  of a bench**: every command of the applet but `GET_STATUS` goes over the console inside the
  secure channel of the card, and no PIN in the clear. (This report said first that the PIN
  travelled in the clear: it was wrong;
  [the card asked](../2026-12-16-satochip-the-card-asked/README.md) says what does.) In the
  other images
  the command is refused (`this board has no card a host can speak to`). Six tests of the
  device crate are of it (`session/tests/card.rs`).
- **`--only` in the journey tool**, for the turns of such a board: the journeys named, comma
  apart; a run that leaves `boot` out unlocks the device where it asks for the PIN, and
  dismisses the warning a card with tries spent boots on. Two runs of the window failed on
  that, before the tool had it, and are kept: `provision` on a device the run had unlocked
  ([02](rust-board-06-evidence/runs/02-provision-first-attempt/)), and `wrong-pin` on a
  device at its menu ([08](rust-board-06-evidence/runs/08-wrong-pin-first-attempt/)). Neither
  is a fault of the board.

## The runs

The clock is UTC; the bench host is an hour ahead, and its log and its journal say so.

| at | run | image | what passed |
|---|---|---|---|
| 00:05:19–00:05:56 | the write | relay | `** Verified OK **`, `openocd exit 0` after 37 s; the boot report: `state pin.setup.choose`, [`boot-reports.txt`](rust-board-06-evidence/boot-reports.txt) |
| 00:09:52–00:10:05 | `satochip-tool status`, `setup`, `status`, `info` | relay | the card set up, `info`: `PIN: verified, 5 tries left`, authentikey `027a52b0…f041fc9` |
| 00:11:48–00:12:25 | the write | keeper | verified; `smartcard: in the slot, 5 of 5 PIN tries left`, `state pin.enter` |
| 00:13:08 | [`boot`](rust-board-06-evidence/runs/01-boot/) | keeper | 6 checks, 6.5 s |
| 00:13:37 | `provision` (the first attempt) | keeper | stopped by the tool before the journey |
| 00:14:02 | [`provision`, `key`](rust-board-06-evidence/runs/03-provision-and-key/) | keeper | 1 and 4 checks: the words written to the card from the recovery screen (12.1 s), the key of the card as the host derives it |
| 00:17:53 | [`sign`](rust-board-06-evidence/runs/04-sign/) | keeper | 3 checks, 19.0 s |
| 00:18:37 | [`signmessage`, `refusals`](rust-board-06-evidence/runs/05-signmessage-and-refusals/) | keeper | 2 and 2 checks |
| 00:19:25 | [`session`](rust-board-06-evidence/runs/06-session/) | keeper | 7 checks, 16.4 s |
| 00:20:12 | [`wipe-device`](rust-board-06-evidence/runs/07-wipe-device/) | keeper | 4 checks, 9.4 s |
| 00:20:35 | `wrong-pin` (the first attempt) | keeper | stopped by the tool before the journey |
| 00:22:37 | [`wrong-pin`](rust-board-06-evidence/runs/09-wrong-pin/) | keeper | 3 checks, 4.0 s |
| 00:24:16 | [`sign`, again](rust-board-06-evidence/runs/10-sign-again/) | keeper | 3 checks, 18.9 s |
| 00:25:13 | [`change-pin`](rust-board-06-evidence/runs/11-change-pin/) | keeper | 5 checks, 41.2 s |
| 00:30:55 | [the ten in one run](rust-board-06-evidence/runs/12-all-in-one-run/) | keeper | 10 journeys, 37 checks, 129 s |
| 00:37:16–00:37:53 | the write | relay | verified; the card read through the board, seeded |

The writes: three, each a whole image by OpenOCD (`program … verify reset exit`), each verified on
the first write, each under the flock and the lease. Before the first write of the window the whole
flash of the board was read to `/opt/bench/backups/specte-before-20261215-221801.bin` on the bench
host.

## What is not proved, and what is left

- The run of ten is one run. The journeys ran twenty-one times in all in this window (each
  at least twice: once apart, and in the run of ten; the signature three times); a soak on
  the board is not this report.
- `provision` ran once, apart from the others: it needs a card without a seed. The card of
  the unit has the test vector now, and its PIN and its PUK.
- The injection of the campaign cuts the supply of the card every cycle. In this window the
  board was always reset after a cut before it was asked anything of the card (every run of
  the tool starts with `!reset`, and the cycle resets the board at +313 s), and the slot
  takes the card from cold at boot. What a cut leaves in the middle of a session is not
  measured here; the tests of T=1 have the card taken from cold.
- The scanner and the SD card are not of the unit (`scanner: USART6 … waiting for the
  module`, `card: absent`): the journeys of them are not this report's.
- `DBGMCU_CR` (`0xE0042004`) was written back to 0 after each of the three writes, in a
  session of its own; read at 01:40:55 (the clock of the bench host) it was `0x7` again and
  `DEMCR` was `0x01000000`, as report 5 found: the sessions of the campaign set the three
  low-power bits at every cycle, and the firmware only sleeps. That one read was made
  without the flock and the lease of the bench, by mistake; nothing was written.
