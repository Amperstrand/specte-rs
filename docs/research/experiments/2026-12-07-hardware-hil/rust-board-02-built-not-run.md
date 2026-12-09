# The Rust port on the board, report 2: built end to end, checked on the host, not yet run

Lane `rust/board-f469`, 2026-12-07 evening. Everything in it is on the remote; pull request #19
carries it, with `main` merged in. This follows
[rust-board-01-plan.md](rust-board-01-plan.md). Nothing in this report ran on a board.

## Outcome

The device side of the port is one firmware image now, and every part of it that touches no
hardware is tested on the host.

- **The renderer** (`rust/board/render`, `specte-render`, 1,784 lines with its tests). It draws
  one screen of the view model with embedded-graphics into pixels the caller owns, RGB565 or
  RGB888. Mono bitmap fonts, shapes standing in for the symbol keys (● ✓ ✕ and the arrows),
  word wrap, eliding. A `png` feature, off in the firmware, writes pictures for a person: I
  looked at the first screen, the PIN screen with three digits, the spinner, the exit dialog
  and a contact sheet of all 108 states, and they are right. Two losses, both known: the
  mono font is a stand-in, and a label that does not fit is cut (the first screen's note ends
  in `...` where the legacy wraps to a second line).
- **The model says two more things** (`rust/model`, three small commits in the crate's own
  style): a text area that masks its entry is marked as such (`TaVm.masked`), and
  `Model::typed()` is what was typed on the current screen before masking.
- **The session** (`rust/board/device`, `specte-device`, 1,832 lines with its tests). It holds
  the one model a device has, the screen last shown and the sequence number, and answers a
  line from the harness with the lines the simulator answers, on the carrier of the legacy
  trace console. A tap on the panel is the command of the widget it lands on and is answered
  with the same lines. 52 unit tests.
- **Every story, line by line.** An integration test turns each of the 120 stories into the
  JSON lines the harness sends and checks every expectation off the lines that come back. 112
  run to the end; 8 stop where a step asks the host something, which is the USB side. That is
  843 lines and 963 screens, every one of them drawn, nothing refused.
- **The firmware** (`rust/board/firmware`, `specte-board`, 425 lines) wires the three to the
  panel, the touch controller and the console. The diagnostic screen of step 1 is gone: the
  board boots into the port's own first screen and speaks the harness protocol.
- **The same loop on the host, and a hand at the end of the cable.**
  `cargo host-run -p specte-device --example loopback` is a device that is all console: the
  firmware's line framing into the session, the answers out, behind standard input and
  output. `rust/board/tools/console.py` sends lines to a COM port, prints what comes back,
  and says by exit code whether every line was answered. The first was the one wiring no
  test on the host ran; the second is what I will drive the board with.

Numbers, all measured on the host:

| what | value |
|---|---|
| image, text and read-only data | 810,192 bytes (791 KiB) of the 2 MiB flash; 448 KB of it is the spec, the rest mostly fonts |
| SRAM | 3,800 bytes static; about 316 KiB left for the stack |
| parsed spec with the model built on it | 2.1 MiB of heap; 2.2 MiB at the peak of the parse |
| one screen's widgets | under 0.2 MiB |
| the canvas the renderer draws into | 1.15 MiB (480 × 800 × 3) |
| heap behind the panel | 14.5 MiB, so about 11 MiB free with all of the above in it |

Three things I found on the way and did not change, because they are not mine to change:

1. **Six `toggle` rows can never be sent.** The QR, SD and USB settings screens toggle their
   switches through rows of `do: "toggle"`, and the model has no action of that kind:
   `find_transition` matches a row's `do` against the action's kind, and `Action` has no
   toggle. So those switches cannot be turned in the simulator either (its window queues a
   `click` with the text `toggle`, which is refused). One test in the session pins the
   behaviour as it is. The fix is small and belongs in the model: an `Action::Toggle`.
2. **An empty PIN is submitted.** Neither the legacy PIN screen nor the model looks at the
   length. A tap on Next with nothing typed goes to the confirm screen. Pinned by a test too.
3. **The model never forgets a screen.** `emit()` pushes every snapshot to `trace`. A
   simulator on a host can afford that; a device that stays on for days cannot. The session
   keeps the last 64.

And one about the host side of the cable, found by running the script against a
pseudo-terminal: **opening a COM port discards what arrived before it was opened** (pyserial
flushes its input in `open`, `serialposix.py:344`; the `rfc2217` kind purges in `open` too). The
board's boot report and its first screen come once, at boot. So the window opens the port first and resets the board after;
the script waits for the boot report (`--wait-boot`) before it sends anything. Had I opened
the port after flashing, I would have missed the three timings the window is for. Two more traps of a host check with a
pseudo-terminal, each found the slow way and now in the script's comments: until the port is
opened the terminal echoes, so the device's own first lines come back to it as input; and a
pipe has no timeout, so a read that waits is a read that never returns, and a buffered reader
hides lines from `select`.

## State

- Branch `rust/board-f469` at `23185c0` on the remote. Commits since report 1: the model
  cleanup and `masked`, the renderer, `typed()`, the session and the tap test, the stories
  replay, the firmware, the merge of `main` (`9604f1f`), this report, the loopback device and
  the console script. Pull request #19 is open, its title and body describe the whole branch.
  Not mine to merge.
- Nothing is running: no build, no process, no VM, no container.
- The board was not touched. Nothing was flashed.
- Build directory of the lane `/root/.cargo-target-specte-board`, 4.5 GB. A copy of the
  image at `/tmp/opencode/specte-board-rust-board-f469.elf`
  (sha256 `af7a648187a4efd5c61803628d733296497edd39a57c88db8e8445d46d906f33`), built from
  `b86967d`.
- Disk: `/` has 17 GB free of 937 GB (99% used). The floor is 2.5 GB. Worth a look by
  whoever owns the host before long.

## Validation

All on the host, from `rust/board/` unless said otherwise.

| check | command | result |
|---|---|---|
| tests of the hardware-free crates | `cargo host-test` | device 52 + 1, render 11 + 8 passed, 0 failed |
| every story through the session | `cargo host-test -p specte-device --test stories` | 112 of 120 to the end, 8 stop at a host request |
| the firmware | `cargo build --release -p specte-board` | exit 0, 0 warnings |
| the firmware's loop on the host | `cargo host-run -p specte-device --example loopback`, driven by `tools/console.py --loopback` | screen, digits, pin, `!status`, `!identity`: 5 of 5 answered in 2 s; a refused command and a line that is not JSON give exit code 1; `quit` answered |
| the script over a real tty | `tools/console.py --port <pty> --wait-boot`, the loopback behind the far end, port opened before the device started | 4 of 4 answered, the boot report read first; `quit` answered |
| the script over a pyserial URL | `--port socket://127.0.0.1:<port>`, a throwaway TCP bridge on the host with the loopback behind it | 3 of 3 answered, the boot report read first |
| clippy, `-D warnings` | board target, the three crates; host, device (with the example) and render with `--all-targets` | clean |
| rustfmt | `cargo fmt --check` | clean |
| the gate of `rust/` | `cargo test -q`, `cargo build -q -p specte-sim`, from `rust/` | both exit 0, on the branch and again on the tree merged with `main` (the wallet PR's 2,334 vector tests included) |
| the image | `arm-none-eabi-size`, `objdump`, `nm` | vector table at `0x08000000`, stack top `0x20050000`, reset vector set, vector 39 in `USART3`, vector 43 in `TIM8_BRK_TIM12` |

Checked by reading, which is weaker than running, and says so:

- **The console port.** The MicroPython board file for this board names `UART3` as PB10 and
  PB11, the ST-LINK virtual COM port. My first report had the two UARTs crossed; the
  firmware was right all along.
- **The boot sequence** is the one `/root/src/micronuts/firmware` uses, which is proven on
  this board: `init(config_180())`, `sdram_init!`, the quick test, the panel first in SDRAM
  and the heap behind it, the same `DisplayCtrl::new` call with the same pins.
- **Touch coordinates.** The board package documents them as X 0..479 and Y 0..799, the
  panel's own portrait frame, so the tap test takes them as they come.

Not validated at all, because it needs the board: that the image boots; how long the spec
takes to parse; how long a screen takes to draw and to present; that the touch matrix agrees
with the documentation; that the console carries a whole screen event (the longest is 659 bytes,
  the extended xpub menu, over the console's 512-byte send buffer; the firmware waits for
  the buffer to drain, and does not read while it waits); that
the panel shows the first screen. Nor the exporter's console itself (`rfc2217`): opening it
is opening the board's console, which belongs to whoever holds the seat.

## Blockers

- **The board is a seat, and another lane sits in it.** The board is the labgrid place
  `f469-specter-film`: whoever holds it is the only one who flashes, resets or opens its
  console. `specte-hil-spike` has held it since 12:50 UTC today (its step 2, the stories over
  the console). This lane queues behind it. Issue #21 (label `board-window`) is the handoff,
  and there is an entry for the holder on the seats board (`/root/bench/SEATS.md`). No
  reservation is placed: an allocated reservation that nobody acquires keeps the board from
  everyone, so the agent that picks up #21 places it when it starts.
- **A correction to the first version of this report.** It named two systemd units on
  `ai-legion-small` (`f469-console.service`, `f469-campaign.service`) as the blockers. That
  was wrong. Their owner stopped them at 12:46 UTC, the console is the bench exporter's
  (ser2net), and the seat was the lock all along. The brief told me to ask in my pane once
  the rest was done, which I did; but I never ran `labgrid-client who` and never wrote on the
  seats board, so the waiting was invisible to the one lane that could have planned around
  it.
- **No serial target on the host side.** The harness has no `target=serial` executor yet (the
  hil-spike lane's). Until it exists the board is driven by hand over its console.
- **Playbook parts 07, 08 and 11** are being rewritten by the playbook's owner after their
  survey, in the shared checkout, not committed. I did not touch them. What this lane learned
  for that rewrite is in the last section.

## Next

Whoever picks up #21. The window is about 30 minutes; the seats board and the seats canon
(conwrt-bench `docs/labgrid-coordination.md`) say how the seat is taken and given back.

1. `labgrid-client who`. Then hold the place: `labgrid-client reserve --wait
   name=f469-specter-film`, and an entry on the seats board with the estimate.
2. Save what is on the board before changing it: read the whole 2 MiB of flash (`st-flash
   read`) into a dated file under `/opt/bench/backups/` on `ai-legion-small`. It runs the
   hil-spike lane's firmware, with that lane's data on it.
3. Start the script, which opens the console and waits for the board to boot (up to two
   minutes): `python3 tools/console.py --port <console> --wait-boot 120 '{"cmd":"screen"}'
   '{"cmd":"digits","value":"1234"}' '{"cmd":"pin","value":"1234"}' '!status' '!identity'`.
   The console is the exporter's (a pyserial `rfc2217://` URL; the seats board has the port).
   The port has to be open before the board is reset (see the finding above).
4. Flash, which resets the board: `st-flash --connect-under-reset --serial
   066FFF505567494867224125 write specte-board.elf` (the image above, copied to that host).
   The script reads the boot report: six plain lines, in this order: booting; `sdram: ...
   quick test PASS; heap 15241216 bytes at 0xc0177000, probe PASS`; the display; `touch:
   FT6X06 vendor 0x11, model ...`; `model: spec ... parsed, N ms, about 2150000 bytes of
   heap in use; state pin.setup.choose`; `specte-board: up; the first screen took D ms to
   draw, P ms to present; console up`. Then the first screen event, sequence 1, title
   "Choose your PIN code". Then it sends the five lines and prints the answers.
5. A second run of the script with `quit`, which starts the board over: the boot report again.
6. By finger: four keys, then Next, with a run of the script without lines (`--wait-boot 5`)
   left listening so the pointer lines are written. The coordinates should be under 480 and
   800, and the answers the same lines the commands gave.
7. A photo of the panel at steps 4 and 6, next to `first-screen.png` and
   `pin-three-digits.png` from the renderer.
8. Leave the board as it was found: flash the file from step 2 back, write the seats entry,
   release the place. The two stopped units on `ai-legion-small` stay stopped: that is their
   owner's decision.

What I expect to learn and cannot say now: the three timings in the boot report, and whether
the touch coordinates need a mapping. What could go wrong on the first try: a hang before the
first console line (the 180 MHz clock needs the external oscillator), or a panel that stays
dark while the console answers.

## Cleanup

- Worktree `/root/src/worktrees/specte-rs-rust-board`: **kept**, the lane continues on it and
  the pull request is open.
- `/root/.cargo-target-specte-board`, 4.5 GB: **kept** while the lane continues; `gc-ready`
  once the pull request is merged.
- `/tmp/opencode/` scratch of this lane (`gate-run.sh`, `gate-run-2.out`, `merge-gate.log`,
  `vm-inventory/`, `vm-dump/`, the `msg-*.txt` and `model-*.patch` files, `pr19-body.md`,
  the image copy, `pty-check.py` and `pty-spy.*`): **quarantined, EXPIRY 2026-12-21**.
- `/tmp/specte-render/*.png`, the review pictures: **quarantined, EXPIRY 2026-12-21**.
- The scratch worktree of the trial merge (`/tmp/opencode/merge-trial`) is removed.

## For the revision of playbook parts 07, 08 and 11

Information for whoever rewrites them. Nothing here is a request.

- **Part 07, board support.** This port uses from the board package: the 180 MHz clock, SDRAM,
  the panel (`DisplayCtrl`, a `DrawTarget` for `Rgb888`), the touch controller with its edge
  filter. It wants next: the hardware random number generator, for the shuffle of the keypad
  (`/root/src/micronuts/firmware` wires it in two lines: `embassy_stm32::rng::Rng::new(p.RNG,
  Irqs)`); today the shuffle is seeded from the clock, which is predictable to someone who
  knows when the screen appeared. And the USB device side, which the board package resets the
  PHY for already. No backlight code was needed: the proven firmware has none either.
- **Part 08, panel check.** The board package's display is write-only: the Rust firmware
  cannot hand out a dump of what it drew. What it can hand out is the screen it was told to
  draw, and on the host the renderer draws the same screen to a PNG from the same model state.
  A camera check for this port would compare a photo with that PNG, which is weaker than a
  comparison with the panel's own memory: it shows the firmware drew what it meant to, not
  what is in the panel. If the stronger check is wanted, the firmware has the frame in SDRAM
  and could send it over the console; a megabyte and a half at 115200 baud is over two
  minutes.
- **Part 11, bring-up.** A serial target should speak what the session speaks: JSON commands
  on one line, the bare value of the legacy protocol, the `!` control lines, `quit`; a screen
  event before every acknowledgement, the sequence in both; plain-text boot lines until the
  one ending in `console up`; pointer events interleaved, to be ignored by a driver. `quit`
  and `!reset` reset the chip, so a driver must wait for the boot report again. The timings
  are unknown until the window above happens.

## Backlog entries I would add

- Model: an action that sends a `toggle` row (six rows in three states are unreachable today,
  in the simulator as on the board).
- Model: decide whether an empty PIN is submitted; today legacy and model agree that it is.
- Board: seed the shuffle of the keypad from the hardware RNG.
- Board: the USB device side, so the 8 stories that ask the host something run.
- Board: storage, so the device is not fresh at every boot.
- Board: an animated spinner (one still frame today); drawing outside the console loop; a
  double framebuffer (the panel may tear while a frame is written; the proven firmware keeps
  two).
- Board: a way to get a frame off the board, if part 08 is to compare with the panel's memory.
- Gate: `tools/gate.sh` does not build or test `rust/board/`; `cargo host-test` there is by
  hand.
- Render: the first screen's note is elided where the legacy wraps to a second line.
