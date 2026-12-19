# The virtual Satochip as a labgrid resource

The twin of `tools/labgrid/vcard/` (the virtual Java Card, 2026-12-10) for the Satochip applet: a
software Satochip — the applet in jCardSim behind the bridge of the lane `reader/trusted-reader`
(`vicc.py` and `PowerSimCli.java`, MIT) — as a place of the coordinator of the bench,
`vcard-satochip`, had through a lease. The chain itself, and the why of it:
`rust/board/tools/vcard/README.md` and
`docs/research/experiments/2026-12-17-virtual-satochip/README.md`.

## What it is

Two kinds of things, two mechanisms.

- **What a lane can multiply needs no coordination; it needs isolation.** The chain of a lane
  (`vcard_satochip.sh up`, no `VCARD_BENCH`) is that lane's own: a network namespace of its own,
  nothing listening on the host, up in 2 s, with the applet version the lane wants.
- **What cannot be multiplied is shared by lease.** The real reader (`reader-gempc-twin`), the
  virtual Java Card (`vcard-javacard`), and this card — for the projects that have no toolchain to
  build one, and for a run that wants the card as a bench gives it.

| What | Where | Notes |
| --- | --- | --- |
| the inputs: `simulator.jar`, `vicc.py`, `PowerSimCli.java` (built into `out/`), `Farm-sato-v<version>/` (the applet's classes: AGPL-3.0, built at deploy, never in git) | `/opt/bench/vcard-satochip/` | `PROVENANCE` beside them; `vcard_inputs.sh` of specte-rs, every input pinned by sha256 |
| the card: `vcard-satochip.service` → `card.sh`, the bridge in the foreground and the JVM of the applet behind it | on demand | started by the holder of the lease, stopped by it; not enabled at boot: no JVM while nobody holds the place |
| the reader: lane pcscd instance `pcscd-lane@vsatochip` (`/etc/reader.conf.d.lanes/vsatochip/`), reader `SatochipSim 00 00`, socket `/run/pcscd-lane-vsatochip.comm` | always up | its vpcd slot on `36183` (the driver listens on `36184` too: slot 1 of the reader); the card connects to it |
| the ports of the card: control `36185` (the hands of the user), the JVM `36186`–`36187` | loopback only | the two servers of `PowerSimCli` bind the loopback since the lane's second change to it |
| the place: exporter `ai-legion-vcard-satochip` → `vcard-satochip/NetworkService` `127.0.0.1:36183` | `labgrid-exporter-vcard-satochip.service`, `/etc/labgrid/exporter-vcard-satochip.yaml` | its own exporter: the exporter of the Java Card is not touched |
| the place kept across starts of the coordinator | `labgrid-vcard-satochip-place-ensure.{service,timer}` | every 5 minutes, as for the Java Card |
| the card stopped when no lane holds the lease (a holder that died) | `labgrid-vcard-satochip-reap.{service,timer}` | every minute: the lease asked for twice, three seconds apart; nothing stopped when the coordinator does not answer |

## The lease

`labgrid-client -p vcard-satochip acquire | release`, the identity in `LG_USERNAME`, as for every
place. One holder at a time: a second lane gets `Place vcard-satochip is already acquired by …`.
`up` of the runner starts the card, `down` stops it and gives the place back. A holder that dies
loses the card within a minute (`labgrid-vcard-satochip-reap.timer` stops a card whose place is
not leased); its lease stays until someone lets it go in its name:
`LG_USERNAME=<that identity> labgrid-client -p vcard-satochip release`. The next holder starts a
new JVM in any case: the applet factory-fresh.

## Take the card from a lane

```sh
export SATOCHIP_TOOL=<the tool built> VCARD_BENCH=1 LG_USERNAME=<the lane>
rust/board/tools/vcard/vcard_satochip.sh up 0.14-0.2     # the lease, the card, the relay
rust/board/tools/vcard/vcard_satochip.sh fresh           # factory-fresh again, set up again
rust/board/tools/vcard/vcard_satochip.sh control unplug  # the hands of the user
rust/board/tools/vcard/vcard_satochip.sh down            # the card stopped, the place given back
```

The same commands as for the chain of a lane, the same relay, another card: the relay is on
`$VCARD_WORK/satochip.sock` (default `/tmp/specte-vcard`) for the device (`--smartcard
unix:<socket>`) and `satochip-tool --socket`, and the suite of the lane runs on it unchanged
(`VCARD_BENCH=1 robot … --variable CARD_VIA:pcsc`). The applet is of one version, that of the
card of the bench (`VCARD_VERSION`, default `0.14-0.2`, in `/etc/default/vcard-satochip`): `up`
asks the card which it is, and refuses a run that asked for another (the card stopped, the
place given back). `fresh` and `control` are for the run of the checkout that did the `up`: at
a `VCARD_WORK` where the chain is another checkout's they refuse, as `up` and `down` do. An
`up` that fails leaves nothing up: the card stopped, the place given back. And the files at
`VCARD_WORK` are not the lease: before the card of the bench is stopped, started again or
touched, the runner asks the coordinator whether the place is still in the hands of this chain
(its `acquired:` against `lease.identity`). A lease the coordinator no longer knows (it started
again, another lane since) is refused: `down` drops the files of it and leaves the card alone.

Direct PC/SC, without the relay: `PCSCLITE_CSOCK_NAME=/run/pcscd-lane-vsatochip.comm`, the reader
`SatochipSim 00 00`. Never the system pcscd for this card.

## Deploy again

```sh
tools/labgrid/vcard-satochip/deploy.sh [a checkout of specte-rs]
```

Twice is once. It builds the inputs from their sources, reinstalls the card script, the units and
the reader config of the lane pcscd instance, restarts that instance unless the place is leased,
and recreates the place if the coordinator forgot it. A card that is running keeps its old inputs
until its next start.

## Verify it

```sh
tools/labgrid/vcard-satochip/verify.sh
SATOCHIP_TOOL=<the tool built> tools/labgrid/vcard-satochip/verify.sh --card
```

After every deploy and after a start of the host. The first form touches nothing; the second
takes the lease of the place for a moment, so not while another lane holds it. Exit 0 when all is
well, 1 when something is not, 3 when a check could not be made (it says which).

## Teardown

```sh
systemctl disable --now vcard-satochip.service labgrid-exporter-vcard-satochip.service \
  labgrid-vcard-satochip-place-ensure.timer labgrid-vcard-satochip-reap.timer \
  pcscd-lane@vsatochip.service pcscd-lane@vsatochip.socket
labgrid-client -p vcard-satochip del                     # when no lane holds the lease
rm -f /etc/systemd/system/vcard-satochip.service \
  /etc/systemd/system/labgrid-exporter-vcard-satochip.service \
  /etc/systemd/system/labgrid-vcard-satochip-place-ensure.service \
  /etc/systemd/system/labgrid-vcard-satochip-place-ensure.timer \
  /etc/labgrid/exporter-vcard-satochip.yaml \
  /usr/local/sbin/labgrid-vcard-satochip-place-ensure.sh \
  /usr/local/sbin/labgrid-vcard-satochip-reap.sh \
  /etc/systemd/system/labgrid-vcard-satochip-reap.service /etc/systemd/system/labgrid-vcard-satochip-reap.timer
rm -rf /etc/systemd/system/pcscd-lane@vsatochip.service.d /etc/reader.conf.d.lanes/vsatochip \
  /opt/bench/vcard-satochip
systemctl daemon-reload
```

## Rules

- Lease first, always. Never the system pcscd for this card.
- No `#` comment line in the YAML of the exporter: labgrid renders the file as a template, and a
  line that starts with `#` is a statement to it (the exporter fails to start).
- The name of a script is the name its unit calls: the place-ensure service failed with `203/EXEC`
  once, the script being installed under another name.
- The slot of the lane pcscd instance listens on every interface (the driver binds `0.0.0.0` on
  `36183` and on `36184`, as the one of the Java Card does on `35973`): the lease is what keeps
  the card one card, and it does not keep a client on the network from the slot. The card holds
  test material only. The way out is the option of the driver, `IFDVPCD_LISTEN=loopback`
  (Amperstrand/ccid-firmware-rs#656), tried on this instance on 2026-12-19 with a private copy
  of the build: `127.0.0.1` on both ports, and the 21 checks with the card ok. It is #505: a
  build with the option installed on the bench, then one line in
  `pcscd-lane-vsatochip.override.conf` and a check in `verify.sh`.

## State on 2026-12-17

Deployed on `ai-legion`, where the coordinator, the exporter of the Java Card and the lane pcscd
instances are. Tried from the lane `reader/trusted-reader`: the place taken
(`ai-legion/opencode-trusted-reader`), a second lane refused by the coordinator, the ten journeys
**37 of 37** and the Robot suite of the lane **5 of 5** on the card of the bench, and with `down`
the card stopped and the place free. While nobody holds the lease, nothing of the card runs: the
listeners of its ports are those of the lane pcscd instance alone. The evidence:
`docs/research/experiments/2026-12-17-virtual-satochip/evidence/bench/`.

The day after (2026-12-18): `verify.sh` says the place is as its deploy left it (21 checks with
`--card`, none skipped); the reaper was tried both ways (the card kept while the place was
leased, stopped once not); a deploy that meets a port of its block in other hands stops before
touching anything (tried with a listener of this lane on `36185`); and the runner gives the
lease back under the name it took it, whoever calls `down`.
