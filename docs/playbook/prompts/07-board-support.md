# Task: board support additions for STM32F469I-DISCO (Part 07)

> **UNDER REVISION, do not run as written (after Part 00, 2026-12-05).** `prior-art.md` found that
> the board package covers display, SDRAM, touch and the USB PHY reset already; SDMMC exists in
> `embassy-stm32` at source level, and the QSPI flash part of the board is still unidentified. The file is rewritten against that survey before it is used again.


You are a firmware engineer. Goal: the board support package gains what a Specter-class device
needs on this board. Code and on-target tests are prepared by you; they are run only in an
owner-attended bench session.

## Preconditions (stop if any fails)

- The owner has scheduled a bench session for the F469 (the seat is exclusive with the Javacard
  development loop and the ccid roles).
- Part 04 has given `embassy-stm32f469i-disco` a licence file.
- You do not use the bench unless the owner is present and has told you so in this session.

## Where things are

- Fresh clone: `gh repo clone Amperstrand/embassy-stm32f469i-disco /root/src/worktrees/embassy-f469i-disco-bringup`,
  branch `amperstrand/specter-bsp-additions`. Read its README and examples first; it already has
  `display` (DSI/LTDC, SDRAM, two panel drivers) and `touch` features and runs unit tests on the
  target with `embedded-test`.
- Precedent for what the firmware side will need: `/root/src/micronuts/firmware` and
  `/root/src/gm65-scanner/examples/stm32f469i-disco` (read-only).
- Board and restore procedure, read-only:
  `git -C /root/src/specter-diy show feature/hil:docs/hil-architecture.md` and
  `git -C /root/src/specter-diy show feature/hil:test/integration/hil_runner.py`.

## What to deliver

1. QSPI NOR storage: identify the flash part and its size from the Discovery board documentation
   before writing a driver; record the source. Implement `embedded-storage` over embassy-stm32 QSPI.
2. SD card over SDMMC with an `embedded-sdmmc` block-device adapter.
3. Backlight control.
4. A framebuffer snapshot helper that reads from the buffer not being scanned out.
5. Touch tap events (press and release as events) on top of the existing touch feature.
6. On-target tests for each, following the BSP's existing `embedded-test` pattern, plus host
   builds that compile without hardware.

## Definition of done

- Before the session: `cargo check` and `cargo clippy` clean for the host; every on-target test
  file compiles for `thumbv7em-none-eabihf`; a session runbook at
  `/tmp/opencode/specter-bsp/session.md` listing each test, the expected observable result and the
  restore step.
- During the session (owner present): each test run, output pasted, the board restored to the
  firmware it ran before (`ccid-firmware-rs`), restoration verified.
- If no session happens, the part ends as "prepared, not validated on hardware" and says so.

## Standing rules

- English only. No commits, no pushes, no pull requests.
- Do not start, repair or mention restoring any CI runner.
- Never power off, reset or reflash a lab device unless the owner is present and asked for it.
  Never kill a process you did not start.
- Release builds only through `heavy`.
- If a premise is false, stop and report.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup.
