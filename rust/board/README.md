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
hash functions (`low-memory` of `specte-wallet`): the only build that fits.

```
cargo build --release -p specte-board --features wallet
```

| firmware, release | text | data | bss |
|---|---|---|---|
| the recorded answers (default) | 858,208 | 80 | 3,856 |
| the real wallet, small tables (`wallet`) | 2,094,180 | 84 | 3,856 |

The flash of the board is 2 MiB (2,097,152 bytes): the second build leaves 2,888 of them
(text and data).
With the full tables of secp256k1 the wallet does not link: that build needs 3,174,112
bytes of flash, 1,076,960 more than the board has (the figure the linker reports). Neither
build with the wallet links in debug. The profile of the board is not changed for it
(`opt-level = 3`; with `opt-level = "s"`, set for one build with
`CARGO_PROFILE_RELEASE_OPT_LEVEL=s`, the build with the wallet is 1,580,456 bytes of text
and leaves 516,612 of the flash, the one without it 735,116). Whether `low-memory` or
`opt-level = "s"` becomes the default of the board is the owner's decision.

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

## The console line

At boot the console writes what the board found out about itself (SDRAM, heap, touch
controller, how long the spec took to parse and the first screen to draw), ending in a
line that says `console up`. Then the line protocol of the harness starts, and the first
thing it carries is the first screen. The rules are in the module docs of
`specte_device::session`; in short:

- A command is a JSON object on one line, the same commands the simulator takes
  (`click`, `pin`, `type`, `mnemonic`, `digits`, `key`, `screen`, `cancel`).
- Any other line is taken as a bare JSON value that the legacy protocol sets on the
  screen, as the legacy trace console takes it. So are the lines that start with `!`: the
  legacy spike's control lines, of which the board answers `!status`, `!identity`,
  `!reset` and `!wipe`. `quit` starts the board over.
- A command answers with the screen it led to (`{"event":"screen",..,"seq":N}`) and then
  `{"event":"ack","cmd":..,"ok":true,"seq":N}`. A command the model refuses answers with
  the acknowledgement alone, `ok` false and the reason in `error`, and the sequence does
  not move. A line that is not JSON is refused the same way, never dropped.
- A tap on the panel does what the command of the widget it lands on does, and is
  answered with the same lines. Each pointer event is reported too, as before: one
  `{"event":"pointer",..}` line per event.

The device comes up as a fresh device: no PIN set, on network `regtest` (a constant in
the firmware). It stores nothing, so a reset starts it over blank; `!wipe` says so.

`tools/console.py` sends lines to the port and prints what comes back, each line once the
answer to the one before it has arrived; it needs pyserial and nothing else:

```
python3 tools/console.py --port /dev/ttyACM0 --wait-boot 120 '{"cmd":"screen"}' '!status'
python3 tools/console.py --loopback '{"cmd":"screen"}'        # the same, no board
```

Open the port before the board is reset: the boot report and the first screen come once, at
boot, and a COM port discards what arrived before it was opened.
`--port` also takes a pyserial URL, for a console the bench exporter serves over the
network (`rfc2217://host:port`).

Memory, as measured on the host with a counting allocator: the parsed spec with the model
built on it takes about 2.1 MiB of the heap, the canvas the renderer draws into 1.1 MiB,
of 14.5 MiB. The image is about 828 KiB of the 2 MiB flash, most of it the compiled spec
and the fonts.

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

## Status

Built and inspected, not yet run on a board. The record is in
`docs/research/experiments/2026-12-07-hardware-hil/`, files `rust-board-*.md`.
