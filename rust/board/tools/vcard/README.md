# A Satochip with no hardware

Not `vcard.py` of the tools: that one takes, through labgrid, the seat of the virtual Java Card
the bench exports (#137: one card for every project, had by lease, the echo applet today). This
directory is the applet of the Satochip on the host of a lane: no lease, no bench, a bridge of
its own. The reader of the bench is reached through the same relay, so the code is the same.

A card taken out (`unplug` on the control port) and put back (`replug`) is the same card: its
seed and its PIN stay, its session is gone with its power, and the relay takes it again at its
next command. `fresh` is another card, factory-fresh.

The four ports of the chain are in `$VCARD_WORK/ports`, taken once below the range of the
ephemeral ports: a port of that range is one an outgoing connection of the host can take
between the probe and the bind, and a pcscd that did not get the port of its slot has no
reader (the runner says so, and starts once more with other ports). While the chain is up the
slot listens on every interface of the host (the pcscd is on the network of the host): the card
holds test material only.

What a run needs to put a Satochip at the level a host sees a card, with nothing on the bench:

| file | what it is | where it is from | licence |
|---|---|---|---|
| `vcard_inputs.sh` | brings the inputs of the card from their sources, each taken only if it is of the sha256 pinned in it; compiles the applet | this repository | MIT, as the repository |
| `vcard_satochip.sh` | runs the chain: the applet behind a vpcd slot, a pcscd of the run in a container, the relay of specte-rs on the reader `SatochipSim` | this repository | MIT, as the repository |
| `vicc.py` | the bridge: the vpcd slot on one side, the raw APDU stream of the simulator on the other; its control port answers `ping`, `unplug`, `replug`, `fresh`, `cycle` | the lane electrum-satochip, commit `97b6d6d470321afc3f60dc63800c3b488910d3ce` (`scripts/satochip_sim/vicc.py`), a work of cryptoadvance's with the additions of that lane | MIT: `LICENSE.cryptoadvance-MIT` |
| `PowerSimCli.java` | the simulator server: jCardSim with a control port for the power of the card; the JVM holds one client | the lane electrum-satochip, the same commit (`scripts/satochip_sim/PowerSimCli.java`), written there as a replacement for the `JcSimCli` of cryptoadvance; with one change of this lane (below) | MIT: `LICENSE.cryptoadvance-MIT` |

`vcard_inputs.sh` copies the two vendored files to the directory of the inputs and takes them only
if they are of the content pinned in the script: the pin is what was reviewed, not the file. To
take a newer revision of the lane: change the file, change the pin, and say why in the commit.

**One change of this lane to `PowerSimCli.java` (2026-12-17).** After its power cycle, the server
selects the card manager again, as a card that powers up does. Without it the applet of the Satochip
answered `6999` to every SELECT after an unplug and a replug: jCardSim leaves nothing selected after
its reset, and an applet cannot be selected then until something is. The card that comes back is
the same card (its seed and its PIN stay); before the change it was lost until a `fresh`.

What is never in this directory: the applet (AGPL-3.0, `Toporin/SatochipApplet`), the kit of
Oracle, and the simulator jar (Apache-2.0, of the fork `Amperstrand/specter-javacard`): a run
fetches and builds them where it needs them. The report, the evidence and what more
virtualization would take: `docs/research/experiments/2026-12-17-virtual-satochip/README.md`.

```
rust/board/tools/vcard/vcard_inputs.sh                   # once (gh for two repositories, curl for two)
export SATOCHIP_TOOL=<the tool built>
rust/board/tools/vcard/vcard_satochip.sh up 0.14-0.2     # a factory-fresh card, the relay served
rust/board/tools/vcard/vcard_satochip.sh fresh           # another card, on the same reader
VCARD_VICC_ARGS="--apdu-delay-ms 300" rust/board/tools/vcard/vcard_satochip.sh up 0.14-0.2   # a card slow to answer
rust/board/tools/vcard/vcard_satochip.sh down
```
