# A Satochip with no hardware

What a run needs to put a Satochip at the level a host sees a card, with nothing on the bench:

| file | what it is | where it is from | licence |
|---|---|---|---|
| `vcard_inputs.sh` | brings the inputs of the card from their sources, each taken only if it is of the sha256 pinned in it; compiles the applet | this repository | MIT, as the repository |
| `vcard_satochip.sh` | runs the chain: the applet behind a vpcd slot, a pcscd of the run in a container, the relay of specte-rs on the reader `SatochipSim` | this repository | MIT, as the repository |
| `vicc.py` | the bridge: the vpcd slot on one side, the raw APDU stream of the simulator on the other; its control port answers `ping`, `unplug`, `replug`, `fresh`, `cycle` | the lane electrum-satochip, commit `97b6d6d470321afc3f60dc63800c3b488910d3ce` (`scripts/satochip_sim/vicc.py`), a work of cryptoadvance's with the additions of that lane | MIT: `LICENSE.cryptoadvance-MIT` |
| `PowerSimCli.java` | the simulator server: jCardSim with a control port for the power of the card; the JVM holds one client | the lane electrum-satochip, the same commit (`scripts/satochip_sim/PowerSimCli.java`), written there as a replacement for the `JcSimCli` of cryptoadvance | MIT: `LICENSE.cryptoadvance-MIT` |

`vcard_inputs.sh` copies the two vendored files to the directory of the inputs and takes them only
if they are of the content pinned in the script: the pin is what was reviewed, not the file. To
take a newer revision of the lane: change the file, change the pin, and say why in the commit.

What is never in this directory: the applet (AGPL-3.0, `Toporin/SatochipApplet`), the kit of
Oracle, and the simulator jar (Apache-2.0, of the fork `Amperstrand/specter-javacard`): a run
fetches and builds them where it needs them. The report, the evidence and what more
virtualization would take: `docs/research/experiments/2026-12-17-virtual-satochip/README.md`.

```
rust/board/tools/vcard/vcard_inputs.sh                   # once (gh for two repositories, curl for two)
export SATOCHIP_TOOL=<the tool built>
rust/board/tools/vcard/vcard_satochip.sh up 0.14-0.2     # a factory-fresh card, the relay served
rust/board/tools/vcard/vcard_satochip.sh fresh           # another card, on the same reader
rust/board/tools/vcard/vcard_satochip.sh down
```
