# The device side of the port, for the STM32F469I-DISCO board

A workspace of its own, nested under `rust/`: these crates are built for
`thumbv7em-none-eabihf`, the workspace above is built for the host. The parts that
touch no hardware build for the host as well and are tested there.

| crate | runs on | holds |
|---|---|---|
| `specte-device` | board, tested on the host | what the device does with a touch and with a line from the harness: no board, no transport, no toolkit |
| `specte-render` | board, tested on the host | draws one screen of the view model into pixels the caller owns, with embedded-graphics |
| `specte-board` | board | the firmware: embassy, the Amperstrand BSP for the board, embedded-graphics |

## Build and test

```
cargo host-test                         # the hardware-free crates, on the host
cargo build --release -p specte-board   # the firmware; the board target is the default
arm-none-eabi-size target/thumbv7em-none-eabihf/release/specte-board
```

On a shared build host set `CARGO_TARGET_DIR` to a directory of your own.

The screen tests of `specte-render` also write PNG pictures of what they drew, for a person
to look at: every screen of the spec among them. They go to the directory named by
`SPECTE_RENDER_OUT`, or to a `specte-render` directory under the system's temporary
directory. The picture encoder is behind the crate's `png` feature, which the firmware does
not turn on.

## The board, as the firmware uses it

- Console: USART3, PB10 sends and PB11 receives, 115200 8N1. That is the ST-LINK
  virtual COM port. (PD8 and PD9 are SDRAM data lines on this board.) At boot the
  console writes what the board found out about itself, then one
  `{"event":"pointer",..}` line per pointer event.
- Panel: NT35510, 480 by 800, ARGB8888, in SDRAM from `0xC0000000`. The heap is the
  SDRAM behind the panel.
- Touch: FT6X06 on I2C1.
- Time: `time-driver-any` lands on TIM12 on this chip. `embassy-stm32` generates the
  interrupt handler of the time driver only with its `rt` feature, which is on by
  default: keep the default features, or the board hangs shortly after start.

## Traps

- The linker is not told to use `link.x` unless someone says so. Without it the link
  "succeeds" with a warning about a missing `_start`, and the image has no vector
  table and no code. `.cargo/config.toml` passes it.

## Status

Built and inspected, not yet run on a board. The record is in
`docs/research/experiments/2026-12-07-hardware-hil/`, files `rust-board-*.md`.
