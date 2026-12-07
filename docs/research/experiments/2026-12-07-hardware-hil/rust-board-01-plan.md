# The Rust port on the board, report 1: the plan

Session `specte-rs-rust-board`, 2026-12-07. First report, as the brief asks: short, written once
the survey and both prior-art trees are read. Nothing in this report ran on hardware.

## Outcome

Read: the survey (`docs/playbook/prior-art.md`), the BSP `embassy-stm32f469i-disco` at `1c0dd34`,
the micronuts firmware, the ccid board table, `rust/sim`, the harness contract.

This is the long pole of the day and it will not finish today.

Milestone 1, it boots and shows a screen:

- **M1a, the board crate.** `rust/board/`, a nested Cargo workspace, so that the host builds in
  `rust/` never see `cortex-m-rt`. Crate `firmware`, built for `thumbv7em-none-eabihf`: embassy
  and the BSP, clocks at 180 MHz, SDRAM, the NT35510 panel in ARGB8888, touch with the 3 px edge
  filter, the heap in SDRAM, a text console on the ST-LINK port. It draws a diagnostic screen,
  prints the self-test, and a touch draws a crosshair and prints a line.
- **M1b, the model on the target.** Needs the model without std (PR #15). Crate `render` draws
  the `ScreenWidgets` the model produces, with embedded-graphics. The board then draws the
  first-boot screen, "Choose your PIN code".
- **M1c, touch becomes a pointer event.** A touch is hit-tested against the widgets and turned into
  the same `click` the simulator takes.

Milestone 2, the harness can drive it:

- Crate `console`: the protocol the harness already uses for `rust_sim` (JSON lines: `click`,
  `pin`, `key`, `type`, `digits`, `mnemonic`, `screen`, `quit`; events `screen` and `ack`), over
  the serial line.
- Host side: a serial transport for that protocol. It agrees with the `serial` executor the
  hil-spike lane builds, or shares it.

Decisions taken, each reversible, say so if one is wrong:

1. **embedded-graphics first; Slint stays the second backend** (`docs/parity.md`). The survey says
   so, the BSP's framebuffer is an embedded-graphics target, and micronuts draws with it on this
   board.
2. **A nested workspace under `rust/board/`**, not a member of `rust/`.
3. **The line speaks the `rust_sim` protocol, not the legacy trace console's.** Milestone 2 says
   "the protocol the harness already uses for `rust_sim`".

One fact that would have cost a board window: **the ST-LINK virtual COM port is USART3 on
PB10 (TX) and PB11 (RX)**, not on PD8/PD9. PD8 and PD9 are SDRAM data lines D13 and D14 on this
board (BSP `docs/PIN-CONSUMPTION.md`). The legacy trace console's `pyb.UART(3)` is hardware
USART3, which the legacy board file maps to PB10/PB11, and the hil-spike lane read it on the
virtual COM port. USART6 on PG14/PG9 is the Arduino header, where the QR scanner goes.

## State

- Worktree `/root/src/worktrees/specte-rs-rust-board`, branch `rust/board-f469`, at `b3cbab6`.
  This report is its only change.
- Nothing is running. Nothing on the board was touched.

## Validation

None yet. Nothing is built.

## Blockers

- None for writing and cross-building M1a, M1b and M2.
- A board window is needed for anything on hardware. Not asked for yet; the ask comes when the
  first image builds.
- PR #15 (the model without std) is unmerged. For M1b I cherry-pick its `b9195c9` onto my branch
  unless it merges first. The coordinating session decides.

## Next

Scaffold `rust/board/`, cross-build `firmware` for the target, check the ELF with
`arm-none-eabi-size`.

## Cleanup

- Worktree `/root/src/worktrees/specte-rs-rust-board`: kept, in use.
- `/root/.cargo-target-specte-board`: private target dir, created by the first build.

## Backlog entries I would add

1. A `serial` executor for the `rust_sim` protocol over a tty, in `python/specter_harness`, built
   in an infrastructure worktree.
2. Move the command loop out of `rust/sim/src/main.rs` into the shared console crate, so the
   simulator and the board run one implementation of the protocol.
3. Proportional text on the device, if the built-in font fails the look-and-feel review.
4. A tear-free present: two framebuffers in SDRAM.
