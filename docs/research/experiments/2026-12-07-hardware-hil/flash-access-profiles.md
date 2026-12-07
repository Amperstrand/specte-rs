# Flash access for the F469-DISCO bench board: facts and a proposal

Written 2026-12-07 by the OpenCode session that landed `IMP-021`, on the owner's question of
the same day: why the board shows only a serial port, whether changes are needed, and how
labgrid should model two access profiles and a "leave the firmware installed" default.

Research was read-only. No exporter, place, service or device was changed.

## Why the board shows only a serial port

- The board is an **STM32F469-DISCO kit**. Its on-board ST-LINK has the serial
  `066FFF505567494867224125`, and `st-info --probe` on `ai-legion-small` reports it: firmware
  V2J40S27, chip `STM32F46x_F47x` (chip id `0x434`), 2 MB of flash.
- The exporter `ai-legion-small-nfc` declares exactly one thing of it, in
  `conwrt-bench/deploy/exporter-nfc-small.yaml` (run on `ai-legion-small` from the rig venv):

  ```yaml
  f469-specter-vcp:
    RawSerialPort:
      port: /dev/serial/by-id/usb-STMicroelectronics_STM32_STLink_066FFF505567494867224125-if02
      speed: 115200
  ```

  That path is interface 2 of the ST-LINK, its virtual COM port, which a Discovery kit wires to
  the target's console. The same ST-LINK's debug interface (interface 0, which programs the chip
  over SWD) is not declared. So "only a serial port" is a declaration made when the seat was
  reconstructed on 2026-11-14, not a limit of the hardware.
- The flash tools are already installed on `ai-legion-small`: `openocd`, `st-flash`, `st-info`,
  `dfu-util`. The installed labgrid there (25.0.1) knows the ST-LINK's product id as a
  `USBDebugger`, so labgrid's own `OpenOCDDriver` can bind to it.
- The same file declares the S20 (`s20-camera`, serial `RF8NB01ZYAH`) as an `AndroidADDDevice`.
  A place `f469-specter-film` exists on the coordinator (created 2026-11-04) and matches the
  console and the camera, but not the probe: a holder owns the board's screen and console, not
  its flash path. At 12:00 UTC it was recorded as acquired by `root@ai-legion` since 10:07 UTC.
- Flashing works today without any change: at 12:03 UTC the hardware spike was programming the
  board over SWD with OpenOCD from `ai-legion-small` and running a story on it.

## Do we need changes?

Nothing physical. Four changes, none of them made here, each outside this repository or on
shared bench infrastructure:

1. **The probe added to the place.** `f469-specter-film` should match the console, the camera
   and the probe together, so a project that holds it owns the whole board, flash included.
   That is the lock that makes sharing safe. Today a lane flashes through the ST-LINK while its
   lock covers only the console and the camera.
2. **The probe declared in the exporter group.** Adding the ST-LINK's debug interface as a
   `USBDebugger` (matched by serial, which is in the path above) makes it visible, lockable and
   usable through labgrid's driver graph. Flashing already works without it, by pinning the
   serial on the bench host, as the sibling project does.
3. **An exporter restart**, which the file itself asks for ("takes effect on the next exporter
   restart") and also warns against: the live exporter serves two resources that are not in
   the file (`m5stick-usb` and `nucula-c3` consoles), and a restart drops them. Their owning
   lanes must either add them to the file or accept the drop first. This needs the owner.
4. **A version-aware installer**, the "please flash this image" profile, described below.

## How labgrid models this

From labgrid's own documentation (read through ZRead) and a labgrid discussion:

- **Resources** say what exists (a serial port, a USB device, a network service). **Drivers**
  say how to talk to it. **Strategies** move a board between states. A driver is activated only
  when used, and a driver activates what it depends on.
- **Exclusivity is the place.** A client acquires a place, which takes all the resources it
  matches, and only one holder has it at a time. Reservations select places by name or by tag.
  So two "profiles" are not two places: two places for one physical board would not exclude
  each other. Profiles belong on the client side, as drivers and strategies over one place.
- **Raw flash through labgrid** is `USBDebugger` plus `OpenOCDDriver`, configured with
  `load_commands` such as `flash write_image erase {filename}` and `reset run`, and called as
  `load(filename)` from a fixture.
- **`GraphStrategy`** is the native shape for "do only what is missing": states are methods
  with declared dependencies, a transition runs only the states not already established in the
  session, and after an error the path is invalidated so the next transition starts from the
  root state.

The house design for this bench, `ccid-firmware-rs/docs/FLASH-VIA-LABGRID-DESIGN.md`, already
decides the spine (section 3.5): a script under the place lock, with labgrid drivers as thin
adapters; and for STM32 (section 3.3): `st-flash` pinned by the ST-LINK serial, a flash bundle
carrying the image, the expected device identity and the git revision, and a family check that
refuses to overwrite another project's firmware unless forced with a stated reason. That
refusal is not needed for this board; see the decision below.

## Two access profiles, one default

- **Raw access to flash.** Erase, program, read back, halt and reset, with no condition. For
  bring-up and recovery. It takes the place lock and may overwrite whatever is on the board.
  Before the first flash of an image that has no backup, it takes a read-back copy, as the bench
  already does: 2 MiB images of this board are kept under `/opt/bench/backups/` on
  `ai-legion-small`.
- **Please flash this image.** A test names the bundle it needs; it never names a flash. The
  installer asks the board what it runs and compares that with the bundle's identity:
  - same identity: nothing is flashed and nothing is reset, so the board keeps its state;
  - different, or the board cannot answer: flash, verify by the board's own answer after reset,
    and record the change.
- **The default is to leave the firmware installed.** Reflashing is requested explicitly by a
  suite that needs a pristine board (a release check, or after a test that may have damaged the
  flash filesystem).

Three refinements to the owner's wording, from the research:

1. **Identity should be the content hash, not the commit.** The house bundle already defines
   `bundle_id` as a SHA-256 over a canonical manifest, so two builds of the same inputs hash
   identically and any change re-hashes. A commit hash does not distinguish a dirty tree, a
   different toolchain or a changed submodule. The commit stays in the manifest as the label
   people read.
2. **The board must be able to say what it runs.** That needs a command in the firmware's test
   console (the `feature/hil` console of the legacy firmware, and the same in the Rust port)
   that prints its bundle identity. Without an answer the installer flashes, which is safe but
   slow. Reading the flash back over SWD and hashing it is the exact fallback when there is no
   console; it is slower still.
3. **Firmware and data are two axes.** Leaving the firmware installed must not mean leaving
   the device's keys and settings: every story in the simulator starts from a fresh state, and
   on hardware that needs its own step, separate from "ensure firmware". Opening the console may
   itself reset the board (the bench documents this for other boards as the DTR hazard); whether
   it does here is not measured.

## Decision of the owner (2026-12-07)

Flash only as needed is the default. Usually one project works on the board at a time, and there
is no security concern about one project reaching another project's firmware (for now). So the
installer does not refuse to replace what another project left, and it has no force flag: it
compares, flashes on a mismatch, and moves on.

Two things stay, neither of them a gate:

- The board's identity must cover everything that is installed, the firmware and any filesystem
  part alike; otherwise "same identity, skip" can run the wrong thing.
- A copy of what was replaced, when no backup of it exists, so a board can be restored.

## Not yet known

- Which commit the board's earlier firmware was. Before the spike it ran an HIL-enabled
  specter-diy build of unknown commit (its console answered with the `feature/hil` TestMode
  heartbeat in a listen-only read), with no backup; whether a read-back copy was taken before
  the spike's first flash is not recorded yet.
- Whether the board's console has a command that reports a version.
- Whether acquiring or opening the console resets the board.
- What the second ACM port on `ai-legion-small` is (probably the board's own USB console).
- The S20 exposed no ADB interface at the time of the spike's inventory.
- Whether the ST-LINK's mass-storage programming is usable; it has not been tried.
- What the legacy firmware's own update path is, if any.

The hardware spike (`specte-hil-spike`) is finding these out; its inventory is in its own
worktree, `specte-rs-hil-spike`, under this folder as `step0-inventory.md`.
