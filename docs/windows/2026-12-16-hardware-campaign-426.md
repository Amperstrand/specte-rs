# The owner's direction for the hardware campaign of 2026-12-16 (#426)

What the owner gave the lane `hw-campaign-426` (the session `opencode-satochip`, continued;
worktree `/root/src/worktrees/specte-rs-hw426`, branch `hw/campaign-426`) on 2026-12-16,
verbatim, for an unattended hardware campaign of eight hours (#426). The durable record on
the issue is its comment `7774438427`.

## 1. The owner's words, verbatim

> whats wrong with the crash-loop? fix it for me please. also Fetch the latest main branch of
> Amperstrand/specte-rs.
>
> Read and claim GitHub issue #426: https://github.com/Amperstrand/specte-rs/issues/426
>
> Execute the complete eight-hour unattended hardware engineering campaign described in the
> issue.
>
> Follow AGENTS.md, the existing coordination procedures and hardware authorization
> requirements.
>
> Prioritize Specter-DIY functional parity, physical user journeys, usability and reusable
> hardware regression testing.
>
> Fix functional defects as you discover them, verify the corrections and commit your work
> incrementally.
>
> Do not turn this into cryptographic research. We are building a good Bitcoin hardware wallet.
>
> Work autonomously and report progress and final results on the issue.

## 2. The window

It opens when this note is on `main` and the lane takes the seat for the first time, and it
closes eight hours after that. Each stop of the lane is a comment on #426; the checkpoints
are at the end of this note; the close-out has the six headings. The issue says what it is
not: a cryptographic campaign, a penetration test, a new simulator, a new policy.

## 3. Grant and its limits

- **Merges**: as D1 and the runbook. A change to a file of D1 is not made in this window.
- **Hardware, permitted on the designated Specter-DIY development board**, by the owner's
  words of section 1: the campaign of #426, which is the journeys and the story suites on the
  real STM32F469, the images of `main` built and written through the worker, and the
  peripherals that seat has.
- **The established policy is that of the windows of 2026-12-08, word for word**: hardware on
  the labgrid place `f469-specter-film` alone (STM32F469I-DISCO, ST-LINK
  `066FFF505567494867224125`); a write at `0x08000000` only when the board does not already run
  the image; a whole read of the flash to `/opt/bench/backups/` of the bench host before every
  write; the debugger's `DBGMCU_CR` put back after a write; `st-flash` or OpenOCD as the
  writer. Every hardware action goes through `rust/board/tools/hw_worker.py` (or the tools it
  names), never by a serial line, a reset or a power cycle of its own.
- **Never**, as in every window: option bytes, readout protection, fuses, permanent security
  settings, a device of another project, the shared labgrid configuration, a storage medium of
  unknown content (no card goes into the slot). Of the card that is in the slot: no
  provisioning, no change of PIN, no wipe, no activation of its second factor (#426).
- **Bound recovery.** Two flashing or boot failures in a row on one image: the board is left
  alone, the diagnostics are kept, and the host work goes on. A failed acquire of the place
  means no serial access, no flashing, no reset.
- **Test material is synthetic**: the test mnemonic of the stories, regtest transactions.
- **What the word of today changes, and only this**: the two units of the ccid lane are no
  longer untouchable, to this extent. `f469-campaign.service` (a one-night campaign of fault
  injection of 2026-11-15, crash-looping for five days on its known-good image that was gone:
  852 restarts, a reset of the board every 384 seconds) was stopped and disabled on
  2026-12-16 at 11:26:51 CET, at the owner's "whats wrong with the crash-loop? fix it for me
  please", and the campaign's own switch `/tmp/opencode/overnight-stop` was put in place.
  `f469-console.service` holds the port the worker's console needs, so it is stopped with the
  bench's own switch (`labgrid-usb-gate.sh console-stop`) for each run of the worker and
  started again after each one. Their files are untouched. What was found is on #426.
- **The phone's screen and camera are not this window's** (the boltcard bench holds them,
  2026-12-13): the seat was released on 2026-12-14T05:01Z, and the lane acquires it through
  labgrid only. The display is read from the framebuffer over the console.
- **Still the owner's word, unchanged**: the files of D1, publishing, the device UI stack, a
  seed-storage or security policy, Taproot, Liquid, `set_mnemonic`, SeedSigner and Krux, and
  the physical SD card (D10: no card is available).

## 4. State at open

- `origin/main` at the open: `8e59479` (#430). Open pull requests: #431 (a draft) and #432,
  neither of this lane. The lane owns #426 only.
- `tools/status.py` on `38e1d77`: the spec has 114 states, 335 transitions and 18 host
  commands; 53 stories are hand-written and 58 recorded; 162 of 335 transitions fired (131 of
  the 188 the simulator can test), 87 of 114 states seen.
- **The board**: the image of `main` with `satochip` of `641cb1d` (1,554,604 bytes, crc32
  `0xffff9826`), written by the lane of the night of 2026-12-15; a card with the public test
  vector in the slot; its boot report of 08:24:39 CET read "smartcard: in the slot, 5 of 5 PIN
  tries left", state `pin.enter`. The last whole runs on a board are those of 2026-12-10 and
  the ten journeys of the night: nothing between #184 and now has run on one.
- **Two things the lane found before touching the board, in the tools of `main`:**
  `run_stories.py --target serial` refuses `--image` for a port of the legacy firmware (it
  takes `--spec`, and `--wipe`, which erases the device before each story); and
  `hw_worker.py` without `--no-journey` stops on the board with `AttributeError: 'Namespace'
  object has no attribute 'card'` (its journeys get a namespace of the worker's own, without
  what `journey.py` reads since #172 and #267). Both are worked on in this window.

## 5. Checkpoints

- 2026-12-16T14:50Z, open. This note, and the claim on #426.
