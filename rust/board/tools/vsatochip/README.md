# A Satochip with no hardware

Not `javacard_seat.py` of the tools: that one takes, through labgrid, the seat of the virtual Java Card
the bench exports (#137: one card for every project, had by lease, the echo applet today). This
directory is the applet of the Satochip on the host of a lane: no lease, no bench, a bridge of
its own. The reader of the bench is reached through the same relay, so the code is the same.

A card taken out (`unplug` on the control port) and put back (`replug`) is the same card: its
seed and its PIN stay, its session is gone with its power, and the relay takes it again at its
next command. `fresh` is another card, factory-fresh.

Nothing of the chain listens on the host. The pcscd and the bridge are in a network
namespace of their own (the container on no network, the bridge entered into it with
`nsenter`): the four ports of the chain, in `$VCARD_WORK/ports`, are 35963 and 35967..35969
*there*. Nothing else reaches the card, and no other run takes a port of it. The hands of the
user reach the bridge through the runner: `vsatochip.sh control ping|unplug|replug|
cycle|fresh`. A chain belongs to the checkout that started it (`$VCARD_WORK/checkout`), be
its container running or gone: `fresh`, `control` and `down` of another checkout refuse it, as
`up` refuses to take it. A second checkout is refused until `VCARD_WORK` names a directory of
its own. Where `nsenter` is not permitted, `VCARD_NETWORK=host` puts the pcscd and the bridge
on the network of the host as before (the ports probed below the range of the ephemeral ones,
and the slot listening on every interface).

**The card of the bench.** With `VCARD_BENCH=1` the same commands drive the virtual Satochip of
the labgrid place `vcard-satochip` instead of a chain of this lane: `up` takes the lease of the
place and starts the card, `down` stops it and gives the place back, and a second lane is refused
by the coordinator. For a project with no toolchain to build one, and for a run that wants the
card as a bench gives it. The card is of one applet, that of its unit (`0.14-0.2` today): `up`
asks the card which it is, and refuses a run that asked for another (the card stopped, the
place given back). And an `up` that fails, on either card, leaves nothing up: what its start
had put up is taken down, the lease given back. Before the card of the bench is stopped,
started again or touched, the coordinator is asked whether the place is still this chain's:
the files at `VCARD_WORK` are not the lease. `tools/labgrid/vcard-satochip/README.md`.

What a run needs to put a Satochip at the level a host sees a card, with nothing on the bench:

| file | what it is | where it is from | licence |
|---|---|---|---|
| `vsatochip_inputs.sh` | brings the inputs of the card from their sources, each taken only if it is of the sha256 pinned in it; compiles the applet | this repository | MIT, as the repository |
| `vsatochip.sh` | runs the chain: the applet behind a vpcd slot, a pcscd of the run in a container, the relay of specte-rs on the reader `SatochipSim` | this repository | MIT, as the repository |
| `vicc.py` | the bridge: the vpcd slot on one side, the raw APDU stream of the simulator on the other; its control port answers `ping`, `unplug`, `replug`, `fresh`, `cycle` | the lane electrum-satochip, commit `97b6d6d470321afc3f60dc63800c3b488910d3ce` (`scripts/satochip_sim/vicc.py`), a work of cryptoadvance's with the additions of that lane | MIT: `LICENSE.cryptoadvance-MIT` |
| `PowerSimCli.java` | the simulator server: jCardSim with a control port for the power of the card; the JVM holds one client | the lane electrum-satochip, the same commit (`scripts/satochip_sim/PowerSimCli.java`), written there as a replacement for the `JcSimCli` of cryptoadvance; with two changes of this lane (below) | MIT: `LICENSE.cryptoadvance-MIT` |

`vsatochip_inputs.sh` copies the two vendored files to the directory of the inputs and takes them
only if they are of the content pinned in the script: the pin is what was reviewed, not the file.
To take a newer revision of the lane: change the file, change the pin, and say why in the commit.

**Two changes of this lane to `PowerSimCli.java` (2026-12-17).** (1) After its power cycle, the
server selects the card manager again, as a card that powers up does. Without it the applet of the
Satochip answered `6999` to every SELECT after an unplug and a replug: jCardSim leaves nothing
selected after its reset, and an applet cannot be selected then until something is. The card that
comes back is the same card (its seed and its PIN stay); before the change it was lost until a
`fresh`. (2) Its two servers (the APDUs, the control) bind the loopback only: on the bench the card
runs on the network of the host (`tools/labgrid/vcard-satochip/`), and they were on every interface.

What is never in this directory: the applet (AGPL-3.0, `Toporin/SatochipApplet`), the kit of
Oracle, and the simulator jar (Apache-2.0, of the fork `Amperstrand/specter-javacard`): a run
fetches and builds them where it needs them. The report, the evidence and what more
virtualization would take: `docs/research/experiments/2026-12-17-virtual-satochip/README.md`.

```
rust/board/tools/vsatochip/vsatochip_inputs.sh            # once (gh for two repositories, curl for two)
export SATOCHIP_TOOL=<the tool built>
rust/board/tools/vsatochip/vsatochip.sh up 0.14-0.2      # a factory-fresh card, the relay served
rust/board/tools/vsatochip/vsatochip.sh fresh            # another card, on the same reader
VCARD_VICC_ARGS="--apdu-delay-ms 300" rust/board/tools/vsatochip/vsatochip.sh up 0.14-0.2   # a card slow to answer
rust/board/tools/vsatochip/vsatochip.sh down
```
