# Brief: hardware spike for specte-rs

Written 2026-12-07 by the OpenCode session that landed `IMP-021`, for a parallel OpenCode
session started through Herdr as `specte-hil-spike`. It gives the owner's direction, what that
direction covers, where everything is, and what is not yet known. Nothing here widens the
project's rules; where a step needs more than the owner said, ask the owner in your pane.

## The owner's direction, verbatim

> with hardware we could basically flash specter-diy, run the tests on the device, take
> screenshots (with camera or virtually) and then get on hardware testing (we have already been
> doing this as part of our other stm32f469 projects like micronuts and the qr project and the
> ccid firmware project). then once that is done, we can do the same with rust. eventually i
> could hook up two devices so that we have one running the old specter-diy and one running the
> rust port and we could quite literally film or watch in real time how the user workflow maps
> to eachother by running the tests in parallel

## What that covers, and what it does not

- Covered, on the specte-rs bench targets only (the STM32F469 Specter board and the S20 used as
  its camera): flashing the legacy Specter-DIY firmware onto the board, running the project's
  stories and suites on the device, and taking screenshots of its screen, by camera or from the
  framebuffer.
- Not covered, so ask first: any other device on the bench (routers, switches, the M5Stick, the
  nucula and c3 seats, the NFC reader, the other phones); moving a device or a cable between
  hosts; using the F469 that sits on `ai-legion` with the ST-Link; any host power action.
- The project's rules hold unchanged: read `/root/AGENTS.md` and
  `/root/rewrite/specte-rs/AGENTS.md` first. In short: English only; nothing is committed,
  pushed, merged or scheduled without the owner's word for that action; no agent changes what
  judges its own work (`tools/gate.sh`, `tools/supervisor.py`, `tools/validate_spec.py`,
  `tools/compile_spec.py`, `tools/gen_robot.py`, `python/specter_harness/`): such a change is
  proposed and tested in a separate infrastructure worktree; generated files are regenerated,
  never edited; another lane's worktree, branch or running process is not touched; test
  material is synthetic (the test mnemonic of the stories; no real key or seed is ever typed
  onto the device); no sub-agents.

## Start here

1. `/root/bench/SEATS.md`: the bench health board, to be checked and updated before any
   hardware is touched. Its rule: a labgrid place is exclusivity, and two seats share the NFC
   field. Also `/root/bench-reservations/` and `/root/bench-evidence/`.
2. The host rule in `/root/AGENTS.md`: all physical and lab actions happen on
   `ai-legion-small`, never on `ai-legion`. The labgrid coordinator runs on `ai-legion`, and
   `labgrid-client` is the interface.
3. The project's own start: `/root/rewrite/specte-rs/AGENTS.md` (status, windows, handover,
   backlog, playbook).
4. The prior art the owner named, to learn from instead of rebuilding:
   - `/root/src/phone-hil-handoff.md`: a labgrid-driven phone-to-device hardware-in-the-loop
     build for the nucula and micronuts wallets (design document in `Amperstrand/nucula`,
     `docs/HIL-PHONE-DESIGN.md`).
   - `/root/src/prta-hil`, `/root/src/micronuts`, `/root/src/qr-cpu`, `/root/src/ccid-firmware-rs`
     (the last also as a Herdr workspace named `ccid-firmware-rs`).
   - Find in these how they flash an STM32F469, how they inject input, and how they read the
     screen: framebuffer dump over a test console, or camera.
5. The backlog entries this spike feeds: `IMP-013` (executor toward hardware; it carries the
   inventory of the bench) and `IMP-026` (why the supervisor's queue is empty) in
   `/root/rewrite/specte-rs/docs/research/experiment-backlog.json`.

## Where the pieces are

- **specte-rs.** The shared checkout is `/root/rewrite/specte-rs`. Do not work in it: its local
  `main` is 5 commits behind `origin/main` on another lane's unpushed commit. Create your own
  worktree from `origin/main` (`a9efa43` or newer) on a new branch, and symlink the checkout's
  `.venv` into it as the other worktrees do. Branch and worktree names are descriptive
  kebab-case.
- **The legacy firmware.** `/root/src/specter-diy` (MicroPython; remotes `amperstrand` and
  `origin`). It has a `feature/hil` branch, locally and on the `amperstrand` remote: the
  hardware-in-the-loop test console. The project's simulator runs this firmware under
  `/root/src/specter-diy/bin/micropython_unix` through `tools/legacy_sim/trace_sim.py`.
- **The Rust side.** `rust/Cargo.toml` has no board target yet (members: `model`, `sim`); the
  UI is Slint. The playbook has prompts for the board: `docs/playbook/prompts/07-board-support.md`,
  `08-panel-check.md`, `11-board-bringup.md`.
- **The harness.** Executors today: the spec model, the Rust simulator, the legacy simulator.
  `target=serial` is announced in `python/specter_harness/keywords.py` and not built; the
  README's executor table says: STM32F469 hardware over the `feature/hil` test console,
  planned. The harness is owner-gated: an executor is proposed and tested in an infrastructure
  worktree.
- **The bench, as the coordinator lists it.** On `ai-legion-small`:
  `ai-legion-small-nfc/f469-specter-vcp/NetworkSerialPort` (a serial console),
  `ai-legion-small-nfc/s20-camera/AndroidADDDevice` (the phone, over adb),
  `ai-legion-small-nfc/acr1252/NetworkSmartcardReader`. On `ai-legion` itself:
  `ai-legion-nfc/stm32f469-stlink/SerialPort`, `ai-legion-nfc/stm32f469-ccid/USBDevice`,
  `ai-legion-nfc/phone-s20/USBDevice`, `ai-legion-nfc/m5stick-usb/SerialPort`.
  `labgrid-client r` lists the resources; it is a read-only query.

## What is not yet known

- Which firmware is on the board on `ai-legion-small` today. Its serial console will say.
- How that board can be flashed. It exposes only a serial console: that needs the firmware's
  own update path, the serial bootloader, or DFU mode with physical access to the board. The
  F469 with an ST-Link, which can be flashed and debugged, is on `ai-legion`. If flashing the
  bench board turns out to need moving a device or using the other board, that is the owner's
  decision: ask.
- The S20: its Android version, and how good a camera picture of the board's screen is (focus,
  glare, whether text can be read). The `scrcpy` installed on `ai-legion` is 1.25, too old for
  a camera feed; single shots over adb (open the camera app, press the shutter, pull the file)
  need nothing newer.
- Whether the Rust port can be brought up on this board at all, and with which display driver.

## A suggested order

0. Inventory, read only: the board's console banner, the prior art, the bench board.
1. The legacy firmware with its `feature/hil` console on the board; one existing story run
   on the device end to end.
2. Screenshots both ways: from the framebuffer through the test console ("virtual"), and from
   the S20 camera; compared with what the simulator draws for the same step.
3. The same with the Rust port: a board target, a first screen, one story.
4. Two devices in parallel, one with each firmware, the same stories, side by side, recorded.

Steps 3 and 4 are large; stop at the end of each step, report, and let the owner say whether to
go on.

## How to report and to coordinate

- Evidence and notes go under `docs/research/experiments/2026-12-07-hardware-hil/` in your own
  worktree; a spike commits nothing without the owner's word.
- Add one line to the claim log of `/root/rewrite/specte-rs/docs/handoff/hermes.md` when you
  start and one when you stop: an exact-string insert at a unique anchor, with a UTC stamp;
  that file is also written by a daily Hermes wake and by other sessions. New findings go into
  the backlog as entries (the file is canonical JSON, indent 1).
- Leave nothing behind that you did not document: no runner, server or watcher in systemd,
  cron or tmux; release every labgrid place you took; put the bench back as `SEATS.md`
  describes, and record its state there.
- End with the six headings the project requires: Outcome, State, Validation, Blockers, Next,
  Cleanup. The owner reads your pane.
