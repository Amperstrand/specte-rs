# The device side of the port, for the STM32F469I-DISCO board

A workspace of its own, nested under `rust/`: these crates are built for
`thumbv7em-none-eabihf`, the workspace above is built for the host. The parts that
touch no hardware build for the host as well and are tested there.

| crate | runs on | holds |
|---|---|---|
| `specte-device` | board, tested on the host | what the device does with a touch and with a line from the harness, and the session behind both (the model, the screen last shown, the sequence number): no board, no transport, no toolkit |
| `specte-render` | board, tested on the host | draws one screen of the view model into pixels the caller owns, with embedded-graphics |
| `specte-board` | board | the firmware: the spec, the model, the session and the renderer, wired to the panel, the touch controller and the console |

## Build and test

```
cargo host-test                         # the hardware-free crates, on the host
cargo build --release -p specte-board   # the firmware; the board target is the default
arm-none-eabi-size target/thumbv7em-none-eabihf/release/specte-board
```

On a shared build host set `CARGO_TARGET_DIR` to a directory of your own.

`cargo host-test` also replays every story of the spec through the session, one line per
step as the harness sends it, checks every expectation on the lines that come back (a step
that asks the host something included: its request goes in as the `host` command, its screens
and its answer come back), and draws every screen on the way.

`cargo host-run -p specte-device --example loopback` is a device that is all console, on the
host: it reads the lines the harness sends the way the firmware's loop reads them and writes
what the firmware writes. It is what a host-side driver can be written against before there
is a board. With `--wallet=real` the loopback has the real wallet behind the model's
`Crypto` seam (`rust/crypto`) instead of the recorded answers: it comes up without a key
and takes one from the words the `mnemonic` command sends.

The firmware carries the recorded answers by default. The real wallet is the feature
`wallet` of `specte-board`, and it comes with the small tables of secp256k1 and of the
hash functions (`low-memory` of `specte-wallet`). The board's profile is
`opt-level = "s"` (`rust/board/Cargo.toml`): the wallet firmware does not link at
`opt-level = 3` (3,680 bytes over the flash) since `main` took the addresses of the wallets
and the lock (#30, #40) and the identity of the image, the figures of the wallet's calls
and the entropy of the chip (#31). Both images are built the same way:

```
cargo build --release -p specte-board   # the recorded answers
cargo build --release -p specte-board --features wallet
```

| firmware, release | text | data | bss | left in the flash |
|---|---|---|---|---|
| the recorded answers (default), `opt-level = "s"` | 729,292 | 80 | 7,768 | 1,367,776 |
| the real wallet, small tables (`wallet`), `opt-level = "s"` | 1,584,680 | 84 | 8,232 | 512,380 |
| the recorded answers, `opt-level = 3` | 852,240 | 80 | 7,760 | 1,244,784 |
| the real wallet, small tables, `opt-level = 3` | does not link | | | 3,680 over |

The rows are of four builds of one tree with one toolchain (2026-12-08 21:14 UTC, cargo
1.100.1). The mission lane's wallet image of the same code, built with the variable, was
1,584,852 bytes: 80 more; the cause of the difference was not looked for.

The flash of the board is 2 MiB (2,097,152 bytes). The figures of the flash are the
image's, as the firmware says them in `!identity` (`image.bytes`): 8 to 48 bytes more than
the text and data that `size` counts. The wallet build at `opt-level = 3` linked until
`main` took the addresses of the wallets and the lock (#30, #40): the image report 4
proves on the board was built at `db17eaf`, before both, and was 2,090,244 bytes with
6,908 left. At `main` of 2026-12-08 20:33Z it links with 5,680 left, and what this branch
adds to it (the identity of the image, the figures of the wallet's calls, the entropy of
the chip: 7,992 bytes at `db17eaf`) is more than that. With `opt-level = "s"` the build is
1,584,852 bytes, and `"s"` is the board's profile. On the board it costs nothing that
shows: the journeys take the same time (35 to 37 s to recover a key, against 36 to 38),
the wallet's calls to review a transaction and to sign are 11 % shorter (5.59 s and
5.67 s, against 6.30 s and 6.38 s), and the loading of a mnemonic is 44 % longer (860 ms,
against 598 ms); three runs on an image with `"s"` and four on one without, both built at
`db17eaf`.
The line of the console is 4,096 bytes long in the memory of the board (`bss`), not in
the flash: it costs the flash 16 bytes.
With the full tables of secp256k1 the wallet does not link: at `main` of 2026-12-08
18:18Z that build needed 3,174,112 bytes of flash, 1,076,960 more than the board has (the
figure the linker reports). Neither build with the wallet links in debug.

The screen tests of `specte-render` also write PNG pictures of what they drew, for a person
to look at: every screen of the spec among them. They go to the directory named by
`SPECTE_RENDER_OUT`, or to a `specte-render` directory under the system's temporary
directory. The picture encoder is behind the crate's `png` feature, which the firmware does
not turn on.

## The board, as the firmware uses it

- Console: USART3, PB10 sends and PB11 receives, 115200 8N1. That is the ST-LINK
  virtual COM port. (PD8 and PD9 are SDRAM data lines on this board.) What it carries is
  below.
- Panel: NT35510, 480 by 800, ARGB8888, in SDRAM from `0xC0000000`. The heap is the
  SDRAM behind the panel.
- Touch: FT6X06 on I2C1.
- Time: `time-driver-any` lands on TIM12 on this chip. `embassy-stm32` generates the
  interrupt handler of the time driver only with its `rt` feature, which is on by
  default: keep the default features, or the board hangs shortly after start.
- Random numbers: the generator of the chip (RNG), for the keys the device makes itself
  (`firmware/src/entropy.rs`). It is brought up at boot and asked through the wallet's
  `Entropy`; a generator that gives no word in 50 ms, or reports an error, is refused and
  the device stays up to say so.
- Image: the CRC unit of the chip reads the image it is part of at boot
  (`firmware/src/image.rs`), from the first byte of the flash to the end of the initial
  values of `.data`.

## The console line

At boot the console writes what the board found out about itself (SDRAM, heap, touch
controller, how long the spec took to parse and the first screen to draw), ending in a
line that says `console up`. Then the line protocol of the harness starts, and the first
thing it carries is the first screen. The rules are in the module docs of
`specte_device::session`; in short:

- A command is a JSON object on one line, the same commands the simulator takes
  (`click`, `pin`, `type`, `mnemonic`, `digits`, `key`, `screen`, `cancel`). A line can be
  4,096 bytes: a request of the host to sign a PSBT is one line, and a PSBT is longer than
  512 bytes. A line longer than that is dropped whole and counted in `rx_errors`.
- Any other line is taken as a bare JSON value that the legacy protocol sets on the
  screen, as the legacy trace console takes it. So are the lines that start with `!`: the
  legacy spike's control lines, of which the board answers `!status`, `!identity`,
  `!reset`, `!wipe` and `!fb`. `quit` starts the board over.
- A command answers with the screen it led to (`{"event":"screen",..,"seq":N}`) and then
  `{"event":"ack","cmd":..,"ok":true,"seq":N}`. A command the model refuses answers with
  the acknowledgement alone, `ok` false and the reason in `error`, and the sequence does
  not move. A line that is not JSON is refused the same way, never dropped.
- `!fb` sends what the display controller scans out, in the format of the legacy firmware's
  trace console: a header with the geometry as the controller's registers have it, the pixels
  run-length coded in base64 parts, then the acknowledgement (`specte_device::frame`). The
  harness decodes the dump of either firmware with `decode_frame` and `frame_to_image` of
  `python/specter_harness/serial_board.py`.
- `!identity` says what runs: `board`, `chip`, `version`, `spec` (the commit of the legacy
  firmware the spec was compiled from), `wallet` (whether the real wallet is built in),
  `crypto` (`specte-wallet` or `recorded`), `renderer`, `entropy` (`stm32-rng`, or why
  nothing feeds the wallet), `profile`, and `image`: `bytes` and `crc32` of the image as the
  unit read it, `image_ms` how long that took, and `image_unit`, whether the unit agreed
  with the software model (`specte_device::identity`) on the example of the reference
  manual. `tools/firmware_queue.py` computes the same CRC from an image file: a board whose
  `image.crc32` equals it runs that file.
- `!status` says `heap_bytes`, `heap_free`, `uptime_ms`, `draws`, `last_draw_ms` (drawing
  and presenting together), `last_present_ms` (the presenting alone), `worst_draw_ms`,
  `rx_errors`, `tx_errors`, `sd`, and `crypto`: for every method of the wallet that was
  called, `calls`, `last_us`, `worst_us` and `total_us` in microseconds
  (`specte_device::timed`); `null` where the answers are recorded.
- A tap on the panel does what the command of the widget it lands on does, and is
  answered with the same lines. Each pointer event is reported too, as before: one
  `{"event":"pointer",..}` line per event.

The device comes up as a fresh device: no PIN set, on network `regtest` (a constant in
the firmware). It stores nothing, so a reset starts it over blank. With the feature `wallet`
a key made on the device ("Generate new key") comes from the generator of the chip; without
it the screen shows the recorded words. `!wipe` is the legacy
board's factory reset, which the harness asks for to start from a fresh device: with
nothing to erase it is answered with `wiping` true, as the legacy board answers it, and the
board starts over, which leaves it as fresh as a wipe would.

`tools/console.py` sends lines to the port and prints what comes back, each line once the
answer to the one before it has arrived; it needs pyserial and nothing else:

```
python3 tools/console.py --port /dev/ttyACM0 --wait-boot 120 '{"cmd":"screen"}' '!status'
python3 tools/console.py --loopback '{"cmd":"screen"}'        # the same, no board
```

`tools/journey.py` drives the journeys of the brief on a device, a board or the loopback
with `--wallet=real`, and judges each of them from the host: a key against a derivation of
this file (BIP-39, BIP-32, BIP-173, held against published vectors), a signature against a
private node of Bitcoin Core, the code on the panel (read from `!fb` with `zbarimg`) against
the key's master public key, and a key made on the device against the words the panel shows
(read from `!fb` with `tesseract`). A journey that fails goes on record and the run goes on.
Two probes, `--probe session` and `--probe export-more`, are journeys the port fails on a
defect; each says `KNOWN FAIL` until it is fixed. It writes every line, the pictures and
`journey.json` to `--out`:

```
python3 rust/board/tools/journey.py --loopback --real --out /tmp/journey
python3 rust/board/tools/journey.py --port 'rfc2217://host:port' --booted --image specte-board.bin --out evidence
python3 rust/board/tools/journey.py --port 'rfc2217://host:port' --booted --image specte-board.bin --probe session --out evidence
```

`tools/commands.py` sends the device every request of the legacy host's table (`commands` of
the spec), each as the legacy sends it, answers the panel it opens and judges the answer
where the host can know it: keys against the derivation of `journey.py`, a signature against
Bitcoin Core, a `signmessage` signature by the key it recovers to, `slip77` by the rule of
SLIP-77, the words a panel lists against the key's or the request's. It takes the same
consoles as `journey.py`, resets the device at the end, and writes `commands.json`,
`commands.md` (the table), the console log and the pictures to `--out`:

```
python3 rust/board/tools/commands.py --loopback --real --out /tmp/commands
python3 rust/board/tools/commands.py --port 'rfc2217://host:port' --image specte-board.bin --out evidence
```

`tools/firmware.py` computes from an image file what the firmware says of it in
`!identity` (`image_identity`), and writes the manifest of a build (`manifest`).
`tools/hw_worker.py` is the board window in one command: it takes the place on the bench
under a signed name, opens the console, reads the flash whole and writes the image if the
board does not run it (twice at the most: two writes that do not bring the board up leave
it alone), resets the board by the debugger after a write, drives the journeys, runs the
`--then` command if there is one, and gives the place back on every exit path, after it has
seen the board come up on a reset of its own. The reset by the debugger is there because
`st-flash` (1.8.0) leaves two things behind: the vector catches of `DEMCR` set, so that the
board halts at its next reset, and the firmware that ran resumed at the address where it was
halted, an address of the new image now: that board is silent. The bench host's `st-util`
and `gdb-multiarch` clear the catches and reset the core; nothing else is touched.

```
python3 rust/board/tools/hw_worker.py --image specte-board.bin --out evidence \
    --as 'specte-rs#mission~est=1h~wallet-on-board'
```

Open the port before the board is reset: the boot report and the first screen come once, at
boot, and a COM port discards what arrived before it was opened.
`--port` also takes a pyserial URL, for a console the bench exporter serves over the
network (`rfc2217://host:port`).

`tools/fb.py` asks for the framebuffer and writes it as a PNG, decoded by the harness's own
`decode_frame` and `frame_to_image`; with `--against` it compares two pictures by the
harness's `compare_images`, at channel thresholds 32 and 0, and `--side-by-side` puts them
next to each other. It needs a checkout whose `python/specter_harness/serial_board.py` has
the decoder (`--harness`, by default this repository's) and its dependencies (Pillow):

```
python3 tools/fb.py --loopback --out host.png
python3 tools/fb.py --port 'rfc2217://host:port' --out board.png --against host.png --side-by-side both.png
```

Memory, as measured on the host with a counting allocator: the parsed spec with the model
built on it takes about 2.1 MiB of the heap, the canvas the renderer draws into 1.1 MiB,
of 14.5 MiB. On the board 1,488,068 bytes of the heap are in use after the model is built
(the boot report says so). The image is about 830 KiB of the 2 MiB flash, most of it the
compiled spec and the fonts.

## Traps

- The linker is not told to use `link.x` unless someone says so. Without it the link
  "succeeds" with a warning about a missing `_start`, and the image has no vector
  table and no code. `.cargo/config.toml` passes it.
- `embassy-futures` has no `select!` macro. `embassy_futures::select::select` takes the two
  futures and answers with an `Either`; the firmware's loop is written that way.
- `Model::new` needs `std`. On the board, and in the tests of `specte-device`, the model is
  built with `Model::with_clock`, which takes the clock to use.
- In a crate without `std` nothing from `alloc` is in the prelude: `format!`, `vec`, `Box`,
  `String` and `ToString` are each an import away (`use alloc::string::ToString;` and so on).
- The console's driver (`BufferedUartTx` of embassy-stm32 0.6) takes a buffer only as long
  as its ring buffer and refuses a longer one with `BufferTooLong`; and a write that does
  not fit the room left waits without registering a waker, so it moves on only when
  something else wakes the task. The firmware writes every line in pieces that fit and
  waits for each (`Console::text`); a part line of a framebuffer dump is longer than the
  ring buffer. This showed on the board only: the loopback writes to a pipe.
- `st-flash` 1.8 writes a raw image, not the sections of an ELF: `arm-none-eabi-objcopy -O
  binary`, then `st-flash write image.bin 0x08000000`. And once OpenOCD has been used,
  `st-flash` can leave the core parked at the reset vector: `reset run` from OpenOCD starts
  it.

## Status

Run on the board (STM32F469I-DISCO, the place `f469-specter-film`), with and without the
wallet. The record is in `docs/research/experiments/2026-12-07-hardware-hil/`, files
`rust-board-*.md`.

- Without the wallet: report 3, `rust-board-03-on-the-board.md`: 97 stories, 92 pass, 5
  skipped on an SD card, 0 fail.
- With the real wallet: report 4, `rust-board-04-wallet-on-the-board.md`. The board recovers
  the test vector of BIP-84, signs a transaction that a private Bitcoin Core node builds from
  its master public key, and Core mines what it signed; a wallet of the standard account is
  registered with Core and with the device from the host, and the device signs for it; it
  makes keys from the entropy of the chip, and the words on the panel are the words of the
  key. On the image this branch built before `main` was merged in (`db17eaf`), the recorded
  suite is 38 stories, 35 pass, 3 skipped, 0 fail, and the edges suite 59 stories, 57 pass,
  2 skipped, 0 fail; that image was driven for an hour in a row, fifteen runs, without a
  fault of its own. `!identity` says of the image what `tools/firmware.py` says of the
  file. Every request of the host's table is sent and judged (`tools/commands.py`); on the
  loopback with the real wallet, at the head, every check passes: `showaddr` and
  `verify_address` answer as the legacy does, three entries are not in this build
  (`set_mnemonic`, `addasset`, `dumpassets`), the `backup` request of the legacy is taken
  and the bare word `backup` is refused.
  On the board, with the image of the merged head (`opt-level = "s"`, 1,584,852 bytes,
  written once): the six journeys of the brief pass whole, `generate` included, the two
  probes pass, and every check of the table passes.
- Defects of the port, seen on the board and on the loopback, for the wallet stack lane:
  `Lock device` did not lock (the key was answered and a transaction was signed after one
  tap); the export on the panel showed the test vector's key, whatever the key and the
  derivation; "Enter custom derivation" is a stub; the `backup` request of the legacy
  (`bip39:` and a phrase) was not taken, and the bare word `backup`, which the legacy
  refuses, showed the test mnemonic whatever the key held. #40 on `main` took the first, the
  second and the fourth: `tools/journey.py --probe session`, `--probe export-more`, the
  `generate` journey and the `backup` rows of `tools/commands.py` say PASS where they said
  FAIL; the two probes stay as the regression journeys of what was fixed.

Not done on the board: a tap on the panel by a hand, a photograph of it, the SD card, a
phrase of 24 words, a passphrase, mainnet. The device keeps nothing over a power cycle: every
boot is a fresh device. With `main` merged in, the wallet firmware of this branch links only
with `opt-level = "s"`, which is the board's profile (Build and test).
