# Sparrow wallet end to end without hardware: what exists, and the plan

Date: 2026-12-10 (Hermes session, on the owner's request of that morning: Sparrow joins the
workflow later today, with the hardware in front of a screen that runs it; a first milestone
could be screenshots of the QR codes). Issue: #138. Nothing was installed for the repository
and nothing was run at a bench; HWI was installed into a scratch environment to read its list
of devices.

## Question

Which road from a wallet on a computer to the device can be walked with no hardware, and what
is the first step on each?

## Method

Read: the harness of this repository (`python/specter_harness/legacy_sim.py`: the USB protocol
of the firmware on a TCP port, its QR camera on another), `tools/run_stories.py`,
`rust/board/tools/journey.py` and `console.py`, the board README; Sparrow's guides for airgapped
hardware wallets and its `Hwi.java` (web, 2026-12-10); the list of devices of HWI 3.2.0 (PyPI, in
a scratch environment); `command -v` for the tools of this hub.

## Result

- **Sparrow lists Specter DIY among the wallets it takes over QR codes and over SD cards** (its
  guides). For wallets on a cable its code goes through the Java library Lark
  (`src/main/java/com/sparrowwallet/sparrow/io/Hwi.java`). Whether that path speaks to a
  Specter-DIY over a serial port was not checked.
- **HWI from PyPI has no Specter device.** Its devices are bitbox02, coldcard, digitalbitbox,
  jade, keepkey, ledger and trezor. The Specter client (`specter_hwi.py`) is kept in Specter
  Desktop, where a user names the serial port; the legacy's own integration tests
  (`/root/src/specter-diy/test/integration/`) drive Specter Desktop against its simulator.
- **The legacy simulator speaks the firmware's USB protocol on a TCP port** (8789), so a pair of
  a pseudo-terminal and that port (`socat`) is a virtual serial port for it.
- **The port has no host-facing protocol on the host.** Its loopback takes the harness's console
  line (`{"cmd":"host",...}`); the board firmware has the USB device stack. A wallet on the
  computer needs the port's wire protocol behind a socket, as the legacy simulator has it.
- **The SD card is the road Sparrow and the device can share with no cable and no camera.**
  Sparrow imports a keystore from files on an SD card and writes the PSBT back to it. A FAT
  image is the device's card (#136) and a directory on the host: the same bytes on both sides.
  In the legacy simulator the card is a directory already (`SPECTER_LEGACY_SD`).
- **The QR path is half there.** `journey.py` reads the panel with `!fb` and decodes the code
  with `zbarimg`, and judges one xpub QR code against the key. On this hub: `zbarimg`, `Xvfb`,
  `xvfb-run`, `ffmpeg`, `socat`, Java 25. Not here: Sparrow, HWI outside the scratch
  environment, a loaded `v4l2loopback`.
- **The fork's ESP32 screen run was not found** in the log of the fork under "sparrow" or
  "esp32"; the fork's tiers reach a wallet host through the console daemon under a lease.

## What this says

Three roads, in the order that needs the least first:

1. **The QR path.** A picture of every QR screen of a journey on the loopback, decoded with
   `zbarimg`, compared with what the step expects. It is the owner's first milestone, it needs
   nothing installed, and `journey.py` has the decoding. Later, Sparrow's webcam on a
   `v4l2loopback` device that shows the device's frames.
2. **The card path.** Once #136 gives the port a FAT image: Sparrow headless in `Xvfb`, reading
   and writing the same image. With the legacy simulator it can be tried first, since its card
   is a directory.
3. **The serial path.** Specter Desktop over a pseudo-terminal bridged to the legacy simulator's
   USB port; for the port, its wire protocol behind a socket first.

With hardware, the same journeys go through the bench console and a screen in front of the
bench camera, under the lease of the hil-vm-lease skill.

## Limits

- Nothing was run against Sparrow: it is not installed, and its Lark path was only read.
- How Sparrow takes files from an SD card in a headless run (a file dialog) was not tried.

## Reproduce

Read-only: the paths above; `command -v zbarimg Xvfb xvfb-run ffmpeg socat java`;
`lsmod | grep v4l2loopback`. HWI's devices: `uv venv hwi && uv pip install --python hwi/bin/python hwi`
in a scratch directory, then `ls hwi/lib/python3.12/site-packages/hwilib/devices`.

## Next

The QR path: every QR screen of the journeys on the loopback, decoded, with the pictures kept
as evidence under `docs/research/experiments/`.
