# The virtual Java Card as a labgrid resource

A software smartcard on the bench host, had by lease like a board: one card for every
project, and the lease is what makes it one lane's at a time. Deployed on 2026-12-10 on the
owner's word ("install vpcd and jcardsim as needed; they should go through labgrid so that
they are reusable as resources across our projects").

## What it is

| part | what | where on the host |
|---|---|---|
| the card | jCardSim 2.2.2, a Java Card runtime on the JVM, running the applets of the Amperstrand `VpcdBridge` (today: its echo applet) | unit `vcard-javacard.service`; jars and `PROVENANCE` in `/opt/bench/vcard` |
| the reader | the lane pcscd instance `pcscd-lane@vjavacard`: its vpcd driver listens on the card port (35973) and the card connects to it | config `/etc/reader.conf.d.lanes/vjavacard/vjavacard` (from the PCSD-LANE-INSTANCES design of ccid-firmware-rs); socket-activated |
| the place | `vcard-javacard`, matching `*/vcard-javacard/*` | exporter `ai-legion-vcard`, `/etc/labgrid/exporter-vcard.yaml`, unit `labgrid-exporter-vcard.service`; kept alive by `labgrid-vcard-place-ensure.timer` |

The bridge is built from ccid-firmware-rs (`tests/hardware/host/vjavacard`); the commit it was
built from is in `/opt/bench/vcard/PROVENANCE`. The system pcscd is never touched and never
used for this card.

## The lease

    labgrid-client -p vcard-javacard acquire      # held under LG_USERNAME; a busy place fails
    labgrid-client -p vcard-javacard release
    labgrid-client who                            # who holds what

Or through the tool: `python3 rust/board/tools/vcard.py --identity mylane` takes the seat,
asks the card, prints one line of JSON and lets go (exit 0 is the card this tool expects,
3 is a seat not to be had).

## Use it from PC/SC

The lane instance has its own socket; the PC/SC library reads the name before it is loaded:

    export PCSCLITE_CSOCK_NAME=/run/pcscd-lane-vjavacard.comm
    opensc-tool --reader 0 --atr        # or pyscard, as vcard.py does

- Readers: `vJavaCard sim 00 00` (the card) and `vJavaCard sim 00 01` (empty: the driver has two slots).
- ATR: `3B858131FE458073C8211084`, the shape of the J3R180 the bench has.
- What it answers today: SELECT of the echo applet (`A00000015145434F01`) is an FCI that
  carries the mark `VJAVACARD`; any other instruction with data comes back with `9000`; any
  other AID is `6A82`. That includes the AID of the legacy's smartcard keystore
  (`B00B5111CB01`): **the card does not run that applet yet**, so the legacy keystore cannot
  load a key from it. That applet is the next unit (#137).
- After the lane instance starts, the card connects to it within about half a second; the
  first connection can still be refused once. `vcard.py` waits up to 30 s.
- The bridge ends what it sends with the status word, and the driver reports the same status
  word on its own: the data of an answer carries `9000` at its end.

## A clean card

The card keeps what an applet stored while the bridge runs. For a clean one:
`systemctl restart vcard-javacard.service` (it is the lease holder's to do).

## Deploy again

    tools/labgrid/vcard/deploy.sh [<ccid-firmware-rs checkout>]

Idempotent: builds the bridge, installs the jars with `PROVENANCE` and `SHA256SUMS`, writes
the units and the exporter config, enables the four units, creates the place, and adds the
entry to `/etc/labgrid/MANAGED_BY`. It needs the lane pcscd config of ccid-firmware-rs to be
there already, jCardSim in the Maven cache, `zip`, and Maven in offline mode.

## Rules

- Lease first, always: the card is one card, and its port takes one reader-side connection.
- Never the system pcscd for this card, and never a TCP probe of the card port while a bridge
  owns it (the vpcd slot is single-client).
- A new applet is a new bridge build (the `--applet` mode of `VpcdBridge` takes a class and an
  AID), or a second card with its own place: not a change of this one behind a lease holder's
  back.

## State on 2026-12-10

- Under the lease, through the tool: ATR `3B858131FE458073C8211084`; SELECT of the echo
  applet `6F168409A00000015145434F019009564A415641434152449000`, `9000`; echo of `ping`
  `70696E679000`, `9000`. The seat was free again after the release.
- `SPECTE_VCARD_SEAT=1 .venv/bin/python rust/board/tools/test_vcard.py`: 8 tests, 8 passed,
  with the real lease. Without the variable the last one is skipped and the rest need neither
  pyscard nor the coordinator.
- ccid-firmware-rs's own suite `tests/hardware/host/test_vjavacard.py`, run through the lane
  instance with the system interpreter: 8 passed, 2 skipped, 4 failed; the four failures are
  `TestEstabProbe`, which stops on a module the system interpreter has not got, before it
  reaches the card. Not run again by this session.
