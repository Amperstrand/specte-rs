# Labgrid on the host of the cards: what every place is to know

The places of the virtual cards and the rules they share. One place, one directory with its
runbook: `vcard/` (the virtual Java Card), `vcard-satochip/` (the virtual Satochip).

## Two mechanisms

- **What a lane can multiply needs no coordination; it needs isolation.** A chain a lane starts
  for itself is to share nothing with the host: no port (`rust/board/tools/vcard/vcard_satochip.sh`
  puts the pcscd, the bridge and the JVM of a lane's chain in a network namespace of their own),
  no name (a chain belongs to the checkout that started it), no unit.
- **What cannot be multiplied is shared by lease.** A real reader, a card that is one card for
  every project: a place of the coordinator, taken with `labgrid-client -p <place> acquire`.

A chain on the network of the host is neither. Its ports collide with the others', and its slot
listens on every interface of the host: on 2026-12-17 three pcscd instances held the ports
between `35963` and `35984`, two of them outside any lease.

## Rules of a place

- Lease first, always. Never the system pcscd for a virtual card.
- Never a TCP probe of the port of a place while a card owns it: the vpcd slot takes one
  connection, and the probe would be the card.
- The YAML of an exporter is a template to labgrid: no line that starts with `#` in it, or the
  exporter does not start.
- A script is installed under the name its unit calls it, or the unit fails with `203/EXEC`.
- The vpcd driver listens on every interface (`0.0.0.0`), and takes the port of the reader and
  the one after it (slot 1 of the same reader: `VPCDSLOTS=2`). A place has a block of ports of
  its own (below): never the next free port after another place. A build of the driver with the
  option `IFDVPCD_LISTEN` (Amperstrand/ccid-firmware-rs#656; the shared library on the bench is
  the build of 2026-10-31, without it) keeps the listeners of a reader on `127.0.0.1` with
  `Environment=IFDVPCD_LISTEN=loopback` in the override of its instance: for a place whose card
  lives on the host, never for a slot reached over the network. `vcard-satochip` has a copy of
  its own of such a build, `libifdvpcd-amperstrand-vsatochip.so` (#505, 2026-12-19), as the
  Java Card and the boltcard lane have copies of theirs; `vcard-javacard` still listens on
  every interface (`tools/labgrid/vcard/`).
- The coordinator forgets its places when it starts again: every place has a
  `labgrid-<place>-place-ensure` timer.
- `verify.sh` of the place runs after every deploy and after a start of the host. A deploy that
  meets a port of its block in other hands stops before it touches anything.

## Ports of the vpcd slots

As listened on `ai-legion` on 2026-12-17. To see today's: `ss -ltnp | grep pcscd`.

| Instance | What | Ports | Whose |
| --- | --- | --- | --- |
| the system `pcscd` | the reader `NR7101_9eSIM` (`/etc/reader.conf.d/vpcd-nr7101`) | 35963, 35964 | the nr7101 lane |
| `pcscd-lane@vjavacard` | the slot of the place `vcard-javacard` | 35973, 35974 | `tools/labgrid/vcard/` |
| the container `electrum-satochip-pcscd-sim` | the chain of the lane electrum-satochip, on the network of the host | 35982, 35983 | that lane |
| `pcscd-lane@vsatochip` | the slot of the place `vcard-satochip`; the control port of its card; the JVM of its card (the loopback) | 36183, 36184 (on `127.0.0.1` since 2026-12-19); 36185; 36186, 36187 | `tools/labgrid/vcard-satochip/` |

Configured and not listening on that day: `pcscd-lane@nucula`
(`/etc/reader.conf.d.lanes/nucula/vpcd-nucula-35967`, port 35967). The other lane configs under
`/etc/reader.conf.d.lanes/` name their ports in their files.
