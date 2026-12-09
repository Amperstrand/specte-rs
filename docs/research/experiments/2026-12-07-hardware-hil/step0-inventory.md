# Hardware spike, step 0: inventory, read only

Lane `specte-hil-spike`, 2026-12-07, worktree `/root/src/worktrees/specte-rs-hil-spike`, branch
`research/hardware-hil-spike`, from `origin/main` `219f7b5`. Brief: `spike-brief.md` (shared checkout,
`docs/research/experiments/2026-12-07-hardware-hil/`).

What was done to the board: one listen-only read of its console (08:35:24 to 08:35:44 UTC; an earlier
open in the same minute, 08:35:09, failed on a client argument and read nothing). No byte was
sent to it, no reset, no flash, no SWD access. To the S20: nothing reached it (adb on the bench host
lists no device). A temporary labgrid place (same name, one per run) was created and deleted in each
of three runs, and the bench flock was taken and released for each. Evidence: `step0-evidence/`.

## 1. The brief's open questions

| Question | Answer | Evidence |
|---|---|---|
| Which firmware is on the board? | An HIL-enabled specter-diy build: with nothing sent, the console delivered `[TestMode] HB` at 08:35:39 UTC, the heartbeat of the `TestMode` loop. The exact build is not identifiable from the heartbeat. | `step0-evidence/console-listen.txt`, `.raw.bin` |
| How can it be flashed? | From `ai-legion-small`, over its onboard ST-LINK, with `st-flash`. No device moves, the `ai-legion` board is not needed. | below |
| The S20's Android version? | Not obtained: the phone exposes no ADB interface. | below |
| Can the Rust port run on the board? | Not step 0. | |

### The board

- It is a 32F469IDISCOVERY. Its onboard ST-LINK/V2-1 is on `ai-legion-small`'s USB: `0483:374b`, serial
  `066FFF505567494867224125`, bus 3 port 1. The VCP is `/dev/ttyACM0`
  (`/dev/serial/by-id/usb-STMicroelectronics_STM32_STLink_066FFF505567494867224125-if02`), 115200, and is
  the console: UART3. The brief's premise that the board "exposes only a serial console" is true of the
  labgrid place, not of the hardware.
- `st-flash`, `st-info`, `st-util`, `openocd`, `dfu-util`, `adb`, `scrcpy` are installed on
  `ai-legion-small` (`/usr/bin`). The health board records the ccid lane flashing this board from
  there with `st-flash` (2026-11-14 to 2026-11-16), and the specter-diy film lane reflashing it
  (2026-11-15).
- The labgrid place exports the console only; the ST-LINK's debug interface is not an exported resource.
  Flashing therefore goes over ssh to `ai-legion-small`, outside the place's mutex. The ccid lane's
  order still applies: `labgrid-client who`, take the place, then flash, then release.
- Canonical flash sequence, to be reused and not rebuilt
  (`/root/src/ccid-firmware-rs/tests/hardware/labgrid/stm32_flash.py` and its README):
  `st-flash erase` first whenever the new image is smaller than the foreign one on the board
  (`st-flash write` does not mass-erase; the 2026-11-16 wedge), then
  `st-flash --connect-under-reset --serial 066FFF505567494867224125 write <image.bin> 0x08000000`, then
  `st-flash --connect-under-reset --serial 066FFF505567494867224125 reset`; one USBDEVFS_RESET of the
  ST-LINK node and one retry on a connect failure; never an ELF.
- The image on the board now has no backup. The health board last records the board as holding the ccid
  reader image `ce0e259a` (2026-11-16); the HIL image was flashed after that and not recorded. Existing
  backups on `ai-legion-small` (root-only, 2 MiB each): `/opt/bench/backups/f469-micronuts-wallet-2026-11-14.bin`,
  `/opt/bench/backups/f469-specter-diy-2026-11-15.bin`, `/tmp/f469-main-ce0e259a.bin`.
- Building a board image: `make disco` in the legacy tree. `arm-none-eabi-gcc` 13.2.1 and `make` are on
  `ai-legion`. The simulator checkout has no board build yet (only `bin/micropython_unix` and
  `bin/mpy-cross`, 2026-11-26), so the first board build is untested.
- Opening the console is safe for the running firmware: the exporter serves the VCP through ser2net
  (`telnet(rfc2217,mode=server)`, `serialdev(nouucplock=true),...,115200n81,local`) and the ST-LINK VCP has
  no reset strap (`FLASH-VIA-LABGRID-DESIGN.md`, section 1.4). The client opened it as labgrid's own
  serial driver does: rfc2217 with `ign_set_control`, no modem-line command. Never send `0x03`: on
  MicroPython it interrupts the running program.
- The heartbeat's period is about 15 s (100 idle iterations of a 100 ms poll plus a 50 ms sleep), not
  the 5 s its comment claims; one arrived 15.0 s after the open.

### The S20

- On `ai-legion-small`'s USB: `04e8:6860`, serial `RF8NB01ZYAH`, bus 3 port 2. Interfaces it exposes:
  `06/01/01` (PTP), `02/02/01` and `0a/00/00` (CDC ACM, `/dev/ttyACM1`), `ff/40/02`. None is an ADB
  interface (adb needs `ff/42/x`), so `adb devices` on the bench host is empty.
- Not a permission or server problem: the device node is `root:plugdev 0664` and the adb server there
  runs as root (adb 34.0.4, up since 2026-11-14).
- The phone must be handled by a person (unlock it, switch on USB debugging, authorise) before anything
  is read from it. The camera picture quality is therefore still untested.

## 2. What a story needs from the board

This is the finding that shapes step 1.

- The harness asks little of a target (`python/specter_harness/device.py:1-9`): `gui.command(dict)` to
  an ack, `gui.wait_screen(...)` to a snapshot, `gui.trace`, and optionally `usb.query` and `capture`.
- The snapshot is not something the firmware emits. `tools/legacy_sim/trace_sim.py` builds it at run
  time: it wraps `gui.common.add_button`, `add_button_pair`, `add_label` and `gui.decorators.on_release`,
  `cb_with_args` to register each screen's widgets, and `TraceGUI(TCPGUI)` dumps one JSON line per screen
  load and popup on TCP 8787, answering nine commands (`click`, `set`, `pin`, `cancel`, `type`, `mnemonic`,
  `digits`, `key`, `screen`). A story asserts on that structure (template, title, note, labels, buttons).
- The `feature/hil` console at `564510f` (identical locally and on `amperstrand`) cannot run a story as it
  is. It offers `TEST_SCREEN` (screen class and title only), `TEST_UI_SET`, `TEST_UI_PIN`, `TEST_FB_DUMP`,
  and the keystore commands (`TEST_PIN`, `TEST_XPUB`, `TEST_SIGN`, ...), with `OK:`/`ERROR:` lines and
  `J:` JSON events on UART3. It has no structural snapshot, no click by text, no `type`, `mnemonic`,
  `digits`, `key`, no re-emit.
- So the board needs the simulator's instrumentation, carried over its console. On the board `main.py`
  instantiates `SpecterGUI` (not `TCPGUI`), and both derive from `AsyncGUI`, so the piece is a
  `SpecterGUI` subclass with `TraceGUI`'s three overrides and the same instrumentation, writing to and
  reading from UART3. Applied at run time by a launcher, as on the simulator, it leaves the firmware
  sources unpatched. A snapshot is a few KB; at 115200 that is well under a second.
- `TEST_FB_DUMP` as written is too slow for routine screenshots: 800 x 480 pixels as ARGB8888 hex in
  1500 chunks is about 3.1 MB of text, about 4.5 minutes at 115200. Step 2 will want a leaner encoding,
  or a framebuffer read over SWD, which needs no firmware support (estimate, not measured).
- Every story starts from a fresh device with the PIN screen (`setup.state = boot`), so on the board
  "fresh" means clean storage per run: a re-flash with a fresh filesystem, or the firmware's own wipe.
  The firmware also needs a keystore to get past setup (an SD card, or a card in a shield; the shield
  was detached on 2026-11-15). The console heartbeat proves the present image got past that point;
  which keystore it used is unknown.
- First candidate for step 1: `crawl.033` "Recorded: About this device" (`spec/stories/recorded.json`):
  four steps, two PIN entries, two clicks, structural expectations, no host protocol, no wallet.

### Two traps found in the prior art

- The lineages differ. The simulator runs `/root/src/specter-diy` (branch `docs/roadmap`, `8eab8c3`).
  `feature/hil` sits on `rebase-upstream-v1.10.5` and shares no commit with it (git reports no
  merge-base). At the base, `src/` differs by 21 files and 3781 inserted lines; the HIL delta itself is
  12 files and 820 lines. A board image from `feature/hil` would not be the firmware the simulator
  replays, so the stories could not be compared like for like. The console has to be carried onto the
  lineage the simulator runs, taking `feature/hil`'s hardware-proven fixes along (the `asyncio.Lock`
  shim, the keystore retry guard, the live framebuffer address, the task anchor).
- `test/integration/hil_runner.py` on `feature/hil` imports `Client` from `labgrid`. labgrid 26.0 on
  `ai-legion` has no such class (gRPC client module), so the runner does not run as written.

## 3. The bench

Recorded on `/root/bench/SEATS.md` in the entry of 2026-12-07.

- The seat `f469-specter-film` cannot be acquired by anyone: `Match ai-legion-small-nfc/s20-camera/USBDevice
  has no matching remote resource`. Both of its matches are stale (`f469-specter-vcp/SerialPort`,
  `s20-camera/USBDevice`); the exporter serves `NetworkSerialPort` and `AndroidADDDevice` since its
  restarts that applied its 2026-11-14 config (last acquire seen on the health board: 2026-11-16). The
  source of truth, `conwrt-bench labgrid/seed.yaml`, already has the robust
  form (`f469-specter-vcp/*`, `s20-camera/*`) and was never re-applied. A temporary place with
  `f469-specter-vcp/NetworkSerialPort` and `s20-camera/AndroidADDDevice` acquired and released cleanly.
- `lsusb` hangs on `ai-legion-small`: nine `lsusb` processes of other lanes are stuck (six from
  2026-11-16, two from 2026-11-18, one from 2026-12-07 08:48 CET). The sysfs `product` read blocks on
  the USB device lock of the ACR1252 (`1-1`) and the Pyboard (`1-6`). Read `idVendor`/`idProduct` from
  sysfs instead.
- `labgrid-exporter-nfc-small` shows `NRestarts=3125`; on 2026-12-06 it looped, each exit with status
  100 right after adding the ACR1252 resource, and has been stable since 21:42 CET. A link to the
  ACR1252's device lock is plausible, not proven.
- `/tmp/amperstrand-bench.lock` belongs to `ubuntu`; with `fs.protected_regular=2` root must open it
  without `O_CREAT`, as `bench.py` does.
- `labgrid-client who` and `changed` print the coordinator's local time (CET), not UTC.

## 4. What step 1 needs

1. The owner's word to flash the bench board, and to save its present image first (a 2 MiB read over
   SWD to `/opt/bench/backups/`, as the other lanes did for each other).
2. The seat place made acquirable again (re-apply the seed's two `*` matches), or a temporary place per
   run.
3. The trace console in the firmware: a launcher-side `SpecterGUI` subclass with the simulator's
   instrumentation over UART3, on the simulator's lineage plus `feature/hil`'s fixes. New code in the
   legacy fork, written in a worktree of its own; nothing committed without the word. Proven on the unix
   simulator first, then flashed.
4. `target=serial` in `python/specter_harness/`: owner-gated, proposed and tested in an infrastructure
   worktree.
5. Then `crawl.033` on the board, compared with the simulator's normalized trace.

Still open, each a device action: which build and keystore the running image has (one read-only console
query would tell: `TEST_BOOT_STATE`), and the banner (needs a reset).

## Sources

- `/root/bench/SEATS.md`; `/root/src/ccid-firmware-rs/tests/hardware/labgrid/` (`README.md`,
  `bench.py`, `stm32_flash.py`); `/root/src/worktrees/FLASH-VIA-LABGRID-DESIGN.md`;
  `/root/src/phone-hil-handoff.md`.
- Legacy fork, git objects only: `feature/hil` at `564510f` (`docs/hil-architecture.md`,
  `src/test_mode.py`, `src/main.py`, `src/platform.py`, `test/integration/hil_runner.py`).
- specte-rs at `219f7b5`: `python/specter_harness/device.py`, `python/specter_harness/legacy_sim.py`,
  `tools/legacy_sim/trace_sim.py`, `spec/stories/recorded.json`.
- Live, read-only: `labgrid-client who`, `places`, `show`; sysfs, `systemctl`, `journalctl` on
  `ai-legion-small` (`step0-evidence/bench-host/`); the exporter config
  `/home/ubuntu/conwrt-bench/deploy/exporter-nfc-small.yaml` and `labgrid/seed.yaml`.
