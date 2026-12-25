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

Or through the tool: `python3 rust/board/tools/javacard_seat.py --identity mylane` takes the seat,
asks the card, prints one line of JSON and lets go (exit 0 is the card this tool expects,
3 is a seat not to be had).

## Use it from PC/SC

The lane instance has its own socket; the PC/SC library reads the name before it is loaded:

    export PCSCLITE_CSOCK_NAME=/run/pcscd-lane-vjavacard.comm
    opensc-tool --reader 0 --atr        # or pyscard, as javacard_seat.py does

- Readers: `vJavaCard sim 00 00` (the card) and `vJavaCard sim 00 01` (empty: the driver has two slots).
- ATR: `3B858131FE458073C8211084`, the shape of the J3R180 the bench has.
- What it answers today: SELECT of the echo applet (`A00000015145434F01`) is an FCI that
  carries the mark `VJAVACARD`; any other instruction with data comes back with `9000`; any
  other AID is `6A82`. That includes the AID of the legacy's smartcard keystore
  (`B00B5111CB01`): **the card does not run that applet yet**, so the legacy keystore cannot
  load a key from it. That applet is the next unit (#137).
- After the lane instance starts, the card connects to it within about half a second; the
  first connection can still be refused once. `javacard_seat.py` waits up to 30 s.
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

After any bridge swap — `deploy.sh`, a jar replaced by hand, a service restart, a hand-run
bridge in place of the service — wait for one SELECT to answer `9000` with the echo FCI before
the first smoke test. In the instant the bridge process changes the reader reports no card
(`NoCardException` from pyscard); the probe round 5 s later answered `9000` at all six process
transitions of three swap attempts on 2026-12-25 (amperstrand-ops#237). A SELECT that answers
`6A82` more than 5 s after a swap is not that instant: it was seen once, on 2026-12-24, and not
reproduced. Capture it with `-Dvjc.debug=true` under the lease instead of retrying.

`SCARD_E_NOT_TRANSACTED` ("Transaction failed") on a command, then `SCARD_W_REMOVED_CARD` on
disconnect, is another matter: the bridge closed the connection. The bridge of 2026-12-25 does
so, without a log line, for an APDU whose `Lc` does not match its data (a hand-typed SELECT with
the AID's length off by one, for instance). It reconnects by itself and the next well-formed
command passes. Check the client's bytes before suspecting the seat.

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
- `SPECTE_VCARD_SEAT=1 .venv/bin/python rust/board/tools/test_javacard_seat.py`: 8 tests, 8 passed,
  with the real lease. Without the variable the last one is skipped and the rest need neither
  pyscard nor the coordinator.
- ccid-firmware-rs's own suite `tests/hardware/host/test_vjavacard.py`, run through the lane
  instance with the system interpreter: 8 passed, 2 skipped, 4 failed; the four failures are
  `TestEstabProbe`, which stops on a module the system interpreter has not got, before it
  reaches the card. Not run again by this session.

## A real card on the bench (2026-12-10)

The owner plugged in a Gemalto PC Twin with a real card and gave the word to install what
was missing. What happened, in the order that keeps a card safe:

- **See it.** `lsusb`: `08e6:3437`, USB serial `BCF852F0`. The lane pcscd instance took its
  USB interface when it was plugged in (the template's filter names Cherry, ACS and OMNIKEY
  only), and the system instance could not claim it. The drop-in
  `pcscd-lane-vjavacard.override.conf` adds Gemalto to that filter for this instance; after
  its restart the reader was handed to the system pcscd by sending its "add" again
  (`udevadm trigger --action=add <sysfs path of the reader>`), with no restart of the system
  instance. USB readers belong to the system pcscd; the lease of `reader-gempc-twin` is the
  exclusivity.
- **Identify it with the zero-risk set only** (the card-handling doctrine of ccid-firmware-rs:
  SELECT, GET DATA CPLC, applet reads; never INITIALIZE UPDATE in a loop): ATR
  `3BD518FF8191FE1FC38073C821100A`; CPLC registry key `50920920/6782`, NXP P71D321 (JCOP4).
  That is card #2 of the dossier in the `AGENTS.md` of Amperstrand/specter-javacard: the
  GlobalPlatform default key at key version 1, as its `gp_helper.py` has it.
- **What was on it:** the GP support package and a PIV applet. The applet of the legacy's
  keystore (MemoryCard, `B00B5111CB01`) was not: its SELECT answered `6A82`.
- **Installed:** `MemoryCardApplet.cap`, built from the sources of the fork of
  specter-javacard at `563e0e8` (the upstream sources are MIT): JDK 17, the ant-javacard of
  ntag424-applet (the fork's own jar stops at source level 6, which no JDK here takes any
  more), `jckit` `jc305u4_kit`, `targetsdk` `jc304_kit`. `java -jar gp.jar --key <the key of
  the dossier> --key-ver 1 -r <the reader> --install <the cap> --bs 200`: "CAP loaded", and
  the registry shows `B00B5111CB` with the applet `B00B5111CB01` selectable.
- **Verified:** SELECT is `9000`, and `B0B20000` answers the card's static public key, 65
  bytes. The transcript is `rust/board/tools/fixtures/card-j3r180-50920920.json`.
- **One trap:** the first install passed a path relative to another directory; `gp` answered
  `rc=0` in half a second and loaded nothing. An install is proven by a SELECT afterwards,
  never by the exit code.

Five GlobalPlatform invocations on that card that day: four authenticated sessions, none
refused, and the one that loaded nothing, which ended at once on the path it was given,
before anything reached the card that can be read from its output. The record is on
ccid-firmware-rs #127, where attempts per card are ledgered.
