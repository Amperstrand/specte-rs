# A software smartcard for the simulators: what exists, and the plan in four tiers

Date: 2026-12-10 (Hermes session, on the owner's request of that morning: wire the CardMan
reader through pcscd, so that everything but the card is simulated, and the card goes to a
real one, a software one, or a mock). Issue: #137. Nothing was run at a bench, no card was
touched, nothing was installed: this note is read from sources, and says so for each line.

## Question

How does each executor reach the smartcard today, what does the fork of specter-diy already
have, and what is the smallest step that needs no hardware?

## Method

Read: the legacy keystore and the applets (`/root/src/specter-diy/src/keystore/`), the fork's
tiered harness (`test/integration/tiers/`, its `README.md` at `47609e8` and the commit that
added the vpcd backend, `f344bc0`), the log of the fork for the card commits, the README of
`/root/src/ccid-firmware-rs`, the tree of `/root/src/ccid-vjavacard`, `rust/model/spec.json`
of this repository, and `command -v` for the tools of this hub.

## Result

**The legacy.** `src/keystore/memorycard.py` is the smartcard keystore ("Load key from
smartcard"); the applets are under `src/keystore/javacard/` and import `uscard`, which speaks
PC/SC on a desktop. The board firmware carries TinyUSB's host stack
(`f469-disco/micropython/lib/tinyusb/src/host/`): the CardMan 3121 is a USB CCID reader.

**The fork's tiered harness** (`test/integration/tiers/README.md`):

| `--backend=` | transport | what it verifies |
|---|---|---|
| `dry` | canned reply shapes in `conftest.py`, no APDU logic | the test and parse code, the verifier control |
| `sim` | `micropython_unix` | the application logic on the unix port |
| `cardman` | host pcscd, CardMan 3121, a J3R180 card | the real applet against the real client protocol |
| `device` | the console daemon's FIFO, TestMode on the F469 | the whole firmware with the real card |

To these, `f344bc0` added the vpcd backend: jCardSim running the applet classes, behind a
pcscd vpcd reader. `f400e76` put dry and sim/vpcd on pull requests. The README lists
"transcript record/replay" as planned, not built.

**ccid-firmware-rs is a reader, not a card.** Its README names two products: an STM32 USB CCID
firmware for contact cards (STM32F469-DISCO with the Specter DIY Shield Lite slot; T=0 and
T=1 with PIN) and an ESP32 serial CCID firmware for NFC cards (GemPC Twin framing, pcscd
through libccidtwin). It is what gives a board without a USB host path a card frontend, or
what bridges to a real card. `/root/src/ccid-vjavacard` is `vjavacard`, a Maven build that
depends on `jcardsim` and holds one class, `VpcdBridge.java`: a software card behind vpcd.

**The port has the screens and no card.** `rust/model/spec.json` carries `storage.smartcard`,
"Smartcard info", "Your key is stored on the smartcard now.", "Please insert the smartcard..."
and "Smartcard is not inserted", with the lines of `memorycard.py` as their sources.
`git grep -i "smartcard\|apdu\|ccid" -- rust` finds nothing else in `rust/`.

**This hub.** `pcscd` is installed and active, with `pcsc_scan` and `opensc-tool`. `vpcd`,
`vicard` and jCardSim are not here. `pcsc_scan` was not run: it resets a card, and that is a
touch of the hardware.

## What this says

One seam and four tiers, with the fork's names:

| tier | what answers the port | who can use it |
|---|---|---|
| dry | `Card::Absent`, and a `Recorded` card with canned replies | the port on the host; the gate |
| transcripts | recorded exchanges, tagged with the firmware and the card, replayed | both executors; the story suites |
| vpcd | one software card: vpcd with the applet classes behind it | the legacy simulator through uscard, pcscd and the vpcd driver; the port's loopback through a backend that speaks the card protocol of vpcd directly |
| cardman, device | a real card in the CardMan reader under a lease; the board's own frontend | the bench |

The port's half is the same shape as the wallet behind `Crypto` (#27): a trait with the
recorded answer as its default, then a real backend. The first backends need no card and no
install. The vpcd tier needs an install on this hub or in the job-VM image, which is the
owner's word. The board's frontend is a decision for the owner with the hardware lane: TinyUSB's
CCID host class, as the legacy firmware has, or the CCID core of ccid-firmware-rs behind the slot.

## Limits

- Nothing here was executed. What the applet exchanges (the operations and their APDUs) was not
  listed: that is the first task, read from `memorycard.py` and the applet.
- Whether the fork's vpcd backend runs today was not tried: its tools are not on this hub.

## Reproduce

Read-only: the paths and the commits named above. On this hub: `command -v vpcd vicard pcscd
pcsc_scan opensc-tool`, `systemctl is-active pcscd`.

## Next

1. The list of operations and APDUs of the legacy's smartcard keystore, and the `Card` seam in
   the port with `Absent` and `Recorded` (no card, no install).
2. Transcripts from a vpcd or a cardman run of the legacy simulator, once one of the two is
   available; the story tool gets a card flag as it has `SPECTER_LEGACY_SD`.
3. vpcd on this hub or in the job-VM image: the owner's word.

## Later on 2026-12-10: the card exists, as a labgrid resource

The owner gave the word for the install and asked that it go through labgrid. Read and run
after that:

- **The hub had more than the first reading saw.** `vsmartcard-vpcd` was installed (the
  PC/SC reader driver, `/usr/lib/pcsc/drivers/serial/libifdvpcd.so`; `command -v vpcd` finds
  no daemon, because the package has none). jCardSim 2.2.2 was in the Maven cache. The lane
  pcscd instance `pcscd-lane@vjavacard` and its reader stanza existed since 2026-10-30, and
  ccid-firmware-rs had the bridge: `tests/hardware/host/vjavacard`, jCardSim behind a vpcd
  listener, with a runbook of its own (`VIRTUAL_CARD_CI.md`).
- **The bridge is the card side that connects out.** It takes a TCP connection to the
  reader-side listener of the lane instance's driver (server mode, the only stable mode on
  this hub, as `VPCD_WIFI_RUNBOOK.md` says) and connects again every half second. So the
  resource is a pair: the card process, and a pcscd instance whose driver listens for it.
- **Deployed:** `vcard-javacard.service` (the card), `pcscd-lane@vjavacard.socket` (enabled),
  exporter `ai-legion-vcard` and the place `vcard-javacard`, kept by a timer. Source of
  truth, deploy script and runbook: `tools/labgrid/vcard/README.md`. The tool that takes the
  seat is `rust/board/tools/vcard.py`.
- **Under the lease:** ATR `3B858131FE458073C8211084`; the echo applet answers with its mark;
  the AID of the legacy's MemoryCard applet (`B00B5111CB01`) is `6A82`. The card runs no
  applet the legacy keystore can use yet: no CAP or Java source of that applet is in the fork
  (no branch has one).

## Next, after that

The applet is the unit that matters now: a MemoryCard-compatible applet on jCardSim (the
client side of the legacy tells the protocol: `secureapplet.py`, `securechannel.py`,
`memorycard.py`), or the open-source applets of SatoChip for the fork's m2 line. Then the
transcripts, then the `Card` seam in the port with a backend that reaches this card.
