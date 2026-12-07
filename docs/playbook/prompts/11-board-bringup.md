# Task: board bring-up sessions (Part 11)

> **UNDER REVISION, do not run as written (after Part 00, 2026-12-05).** `prior-art.md` found that
> the bring-up should start from `micronuts/firmware` and
> `ccid-firmware-rs/crates/boards/src/stm32f469.rs`, both proven on this board. The file is rewritten against that survey before it is used again.


You are a firmware engineer preparing and documenting by-hand sessions. The owner performs every
physical action and triggers every session; you prepare code, runbooks and evidence.

## Preconditions (stop if any fails)

- Part 07 is validated on hardware, Part 06 exists, Part 09 passes its vectors on the host.
- The owner is present for the session and has said so.

## Where things are

- Board target selection in the keyword library: `target=serial` (docstring of
  `/root/rewrite/specte-rs/python/specter_harness/keywords.py`).
- The firmware's test console speaks the same protocol as the simulator (Part 06) over the
  ST-Link virtual COM port; the framebuffer dump is an event of that protocol.
- Bench place: `f469-specter-film` (coordinator `LABGRID_COORDINATOR_HOST:20408`, console through
  `f469-specter-vcp`, camera `s20-camera`). The seat is exclusive with the Javacard development
  loop and the ccid roles.
- Restore procedure for the firmware that ran before: the fork's runner
  (`git -C /root/src/specter-diy show feature/hil:test/integration/hil_runner.py`).

## What to deliver

1. A runbook per bring-up step in `/tmp/opencode/specter-bringup/`, each with: goal, pre-checks,
   what the owner does by hand (cable, card, SD card, QR targets), what you run, expected
   observable result, restore step, evidence files.
2. One capability per session, in this order: console link, display and framebuffer dump, touch,
   USB host link, QR reader, SD card, flash persistence, smartcard. For each: the suites that
   become un-skipped (tests tagged `needs-hw` for that capability) and the evidence to capture
   (framebuffer dumps, and a panel photo compared with the dump by the Part 08 tool).
3. After each session: a report with real output, every skip with its reason, the restore
   verification, and the updated runbook.

## Rules for the session

- No physical action is performed by you. You never flash, reset or power-cycle without the
  owner's explicit go in this session.
- Anything that cannot be observed through the protocol is listed for the owner as a manual
  check with a yes/no answer.
- Every skip is reported as SKIP with its reason, never as PASS and never silently.

## Standing rules

- English only. No commits, no pushes, no pull requests.
- Do not start, repair or mention restoring any CI runner.
- Never kill a process you did not start.
- If a premise is false, stop and report.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup.
