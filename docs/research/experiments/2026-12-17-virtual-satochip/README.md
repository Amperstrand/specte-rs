# A Satochip with no hardware: the card, its reader and the pcscd, virtual

Lane `reader/trusted-reader`, worktree at `origin/main` `181fd54c1bc0` (2026-12-17; merged with
`main` at `92d871da` the same day, and what is below was repeated on that tree). Follows
`2026-12-16-trusted-reader/`. One directory was added, `rust/board/tools/vcard/` (two scripts
and the two MIT files of the bridge), with two keywords for the Robot library; nothing of the
firmware, of the device crate or of the wallet was changed.

## The short of it

- **The smartcard stack is virtual from the applet up to PC/SC.** Before: the applet in jCardSim
  behind a TCP port (`satochip-tool --sim`), which is not how the card of the bench is reached.
  Now: the same applet behind a vpcd slot that a **pcscd of the run** (a container) serves as a
  reader `SatochipSim`. The code that talks to the card of the bench (`PcscCard`, the relay
  `satochip-tool serve --reader`) runs unchanged against it: the relay connects to any reader
  asking for T=1 (`rust/satochip/src/pcsc.rs:56`), and pcscd negotiated T=1 on the virtual slot.
- **The virtual card is built from sources by a script**, each input pinned by sha256
  (`vcard_inputs.sh`): the simulator jar, the bridge, and the applet classes compiled from the
  Toporin tags with `javac`. Nothing is copied from another host any more.
- **A card that comes and goes**: factory-fresh on request, unplugged, replugged, power-cycled,
  while the pcscd and the reader stay. With it, the card pulled while a transaction is on
  screen: the device signs nothing and stays up, but tells the host the wrong reason and the
  user nothing (below).
- **Shown on it**: 10 journeys, 37 of 37 checks, on applet 0.14-0.2 and 0.16-0.1 built here;
  the Robot suite 4 of 4; and **Sparrow by the card with the key of a virtual Satochip** (six
  steps, Sparrow 2.5.7): Sparrow, the device, the reader, the card and the network, all software.
- **What stays hardware-only**: the board (its firmware, its slot, its panel), the electrical
  behaviour of a reader, and everything a real secure element is trusted for.

## The chain

```
satochip-tool / the relay (PcscCard; T=1 over pcscd)
    |  PCSCLITE_CSOCK_NAME=/tmp/specte-vcard/run/pcscd.comm
pcscd (container specte-vcard-pcscd:1, `-i`: the one reader of vpcd.conf, no USB scan)
    |  libifdvpcd-amperstrand.so  ->  TCP 127.0.0.1:<VPCD>   (the vpcd wire)
vicc.py  (the bridge: vpcd slot on one side, a raw APDU stream on the other)
    |  TCP 127.0.0.1:<SIMP>   + control port <CTRL> (ping, unplug, replug, fresh, cycle)
PowerSimCli in a JVM  (jCardSim of the fork + the classes of the applet, `file://`)
```

| layer | before this lane | now |
|---|---|---|
| the applet | jCardSim behind a TCP port (`--sim`); classes copied from another host | the same, behind a reader; classes built from the tag |
| presence and power | a new JVM for a factory-fresh card | a new JVM, or `fresh` on the control port; `unplug`, `replug`, `cycle` |
| the reader | none | a vpcd slot of a pcscd of the run |
| pcscd | the system one (hardware readers) | a private one in a container; the system one never touched |
| the device and its renderer | loopback; `window` under Xvfb | unchanged |
| Sparrow Desktop | "by the card" with the key of the device | by the card with the key of the card |
| Bitcoin Core | a private regtest per run | unchanged |

The scripts are in `rust/board/tools/vcard/`; its `README.md` says what each file is and under
which licence:

```
rust/board/tools/vcard/vcard_inputs.sh                     # once: the inputs, from their sources (below)
export SATOCHIP_TOOL=<the tool built>
rust/board/tools/vcard/vcard_satochip.sh up 0.14-0.2       # factory-fresh, PIN/PUK set, the relay served
rust/board/tools/vcard/vcard_satochip.sh fresh            # another card, factory-fresh, same reader (3.7 s)
rust/board/tools/vcard/vcard_satochip.sh fresh 0.16-0.1    # another applet: the chain comes up again
rust/board/tools/vcard/vcard_satochip.sh readers | status | env
rust/board/tools/vcard/vcard_satochip.sh down
```

`up` takes 1.4 s once the image `specte-vcard-pcscd:1` exists (built once from `ubuntu:24.04`
and its pcscd: 50 s, network needed that one time; a build on the daemon's default network did not get through to the mirrors here,
so the build is done on the network of the host). `fresh` asks the bridge (`fresh` of its control
port: the applet is installed again, the slot is ejected and attached again) and starts the
relay again, the one before having held the card that is gone; it does not restart the bridge,
whose port would be taken for a while after a stop (the first version did, and failed on the
second `fresh`). What is stopped is stopped by the
pid the script wrote, never by name: the simulator of another session (`electrum-satochip-sim`)
was not touched, and `scripts/satochip_sim.sh` of that lane was not used (its `start_sim`
kills every `PowerSimCli` of the host it points at).

## Results

| what | card | how reached | result | evidence |
|---|---|---|---|---|
| `satochip_journey.py`, all ten journeys | applet 0.14-0.2, classes of the nightly farm of ai-legion-small (the first run of the chain) | pcscd | 10 journeys, 37 of 37 checks, rc 0 | `evidence/journeys/pcsc-farm-classes-0.14-0.2/` |
| idem, applet 0.14-0.2 **built by `vcard_inputs.sh`** from `4a7c1199` | idem | pcscd | 10 journeys, 37 of 37, rc 0 | `evidence/journeys/fromsrc-0.14-0.2/` |
| idem, applet 0.16-0.1 **built by `vcard_inputs.sh`** from `048d789a` | idem | pcscd | 10 journeys, 37 of 37, rc 0 | `evidence/journeys/fromsrc-0.16-0.1/` |
| idem, applet 0.16-0.2 **built by `vcard_inputs.sh`** from `3e99a03a` (the applet of the CardMan card) | idem | pcscd | 10 journeys, 37 of 37, rc 0 | `evidence/journeys/fromsrc-0.16-0.2/` |
| idem, 0.14-0.2 and 0.16-0.1, on the tree merged with `main` (`92d871da`, binaries rebuilt) | built here | pcscd | 10 journeys, 37 of 37 each, rc 0 | `evidence/journeys/merged-*/` |
| idem, the final script | applet 0.14-0.2 built here | pcscd | 10 journeys, 37 of 37, rc 0 | `evidence/journeys/pcsc-final/` |
| Robot suite | applet 0.14-0.2 built here | pcscd (`--variable CARD_VIA:pcsc`) | 4 of 4 | `evidence/robot/vcard-pcsc/` |
| Robot suite | applet 0.14-0.2 built here | TCP (`--sim`), loopback and window | 4 of 4, 4 of 4 | `evidence/robot/sim-tcp/`, `evidence/robot/window/` |
| Sparrow by the card, six steps (`sparrow_card.py --smartcard`) | applet 0.14-0.2 built here | pcscd | rc 0, `ok: true`; Core mined `2a0404cd54cea1740f83b2d3314ab9c13756d0300d76c2773e44ef7ca29b38c4`, Sparrow's broadcast byte for byte Core's `finalizepsbt` of the file the device wrote | `evidence/sparrow/` |
| the slot | | pyscard `SCardStatus` | T=1, ATR `3B 85 81 31 FE 45 80 73 C8 21 10 84` | `evidence/vpcd/pcsc.txt` |
| power control | | the control port | `ping`, `unplug`, `replug`, `fresh`, `cycle`: all `OK` | `evidence/vpcd/power-control.txt` |
| the card unplugged while a transaction is on screen, then `Confirm` | applet 0.14-0.2 built here | pcscd, loopback | nothing signed; the device up and at its menu in 2.25 s; `Device is locked` once the card is back | `evidence/card-leaves/` |

In the Sparrow run the device typed its PIN once and the recovery words once: the path of a card
without a seed (`--smartcard`, step 1), where the test vector is written through the device into
the card. A device with a keystore of its own asks for the PIN twice there.

The physical card was not touched in this second part: its code path is the one the pcscd chain
runs, and it was shown the day before (`2026-12-16-trusted-reader/`).

## Inputs, from their sources (`vcard_inputs.sh`)

| input | source, pinned | licence |
|---|---|---|
| `simulator.jar` | `Amperstrand/specter-javacard` `0d2fea4`, sha256 `f482d64f…` | Apache-2.0 (MIT repository) |
| `vicc.py`, `PowerSimCli.java` | in the tree, `rust/board/tools/vcard/`: of the lane electrum-satochip, commit `97b6d6d4…`, sha256 `22bb23ea…`, `8aeee1e7…` | MIT (`LICENSE.cryptoadvance-MIT` beside them) |
| `api_classic-3.0.4.jar` | `martinpaljak/oracle_javacard_sdks` `7cad0e68`, sha256 `9f49da27…` | Oracle's Java Card kit, to compile against only |
| `Farm-sato-v0.14-0.2/` | `Toporin/SatochipApplet` `4a7c1199`, compiled here: `javac --release 8` | **AGPL-3.0** |
| `Farm-sato-v0.16-0.1/` | `Toporin/SatochipApplet` `048d789a`, compiled here | **AGPL-3.0** |

- The classes are what jCardSim loads (classes, not a CAP), so `javac` against the API jar is the
  whole build; class files of Java 8, the level the farm's classes have. `PROVENANCE` in the
  directory of the inputs gives the hash of every input and of each tree of classes
  (`evidence/inputs/`).
- **The bridge is vendored** (a decision of the lane, to change at will): `vicc.py` and
  `PowerSimCli.java` are of the branch `satochip-lane-stable-4.8.4` of the lane
  electrum-satochip, which is not on its remote. They are in `rust/board/tools/vcard/` with the
  MIT text of cryptoadvance, and the script takes them only if they are of the pinned content:
  the pin is what was reviewed. No checkout of another lane is needed.
- Apart from the two MIT files of the bridge, none of this is committed with specte-rs; a run fetches and builds it into
  `build/trusted-reader/sim` (gitignored). The Robot keyword `Start Simulator Card` reads that
  directory (`TRUSTED_READER_SIM`).

## What the virtual card is not

- **The ATR is the bridge's**, `3B858131…`, not the J3R180's. The protocol negotiated is T=1
  (pcscd's, as on any reader the relay connects to); the T=1 of blocks of specte-rs itself
  (`iso7816.rs`, for a line of characters) is not on this path. The electrical and timing
  behaviour of the Gemalto is not exercised.
- **Classes, not a CAP**: the build of the applet converts to a CAP and verifies it for Java Card
  3.0.4 (its Gradle build, ant-javacard); this build stops at the classes. The card of the bench
  runs the CAP.
- **The crypto is the JVM's**, with none of what a secure element is trusted for: side channels,
  the binding of the secure channel to hardware, the applet's resistance on silicon.
- pcscd lists two slots of the one reader (`SatochipSim 00 00` and `00 01`); the relay takes the
  first. The pcscd of the container does no hotplug (`-i`), by design.

**A card that leaves in the middle: what the device does** (`evidence/card-leaves/`, one run,
`card_leaves.py`: the transaction on screen, `unplug` on the control port, `Confirm`, `replug`,
the request again).

- It signs nothing, and it stays up: `Confirm` with the card gone brings the menu back and
  answers the host in 2.25 s.
- The answer names the wrong reason: `error: We didn't add any signatures! Maybe you forgot to
  import the wallet? Scan the wallet descriptor to import it.` The wallet is imported; the card
  was not there.
- The panel says nothing: from the review it goes straight to `What do you want to do?`. A user
  who tapped `Confirm` is not told that nothing was signed.
- Once the card is back the next request is refused with `error: Device is locked` (in 0.03 s):
  the device locked itself when its session with the card broke. That is the right instinct; the
  menu had stayed on the panel in the meantime.
- The relay process stays up when the card leaves. A client asking it after the card under it
  was replaced (`fresh`) gets `error: failed to communicate with card`; whether its link recovers
  when the card comes back was not shown, the device being locked by then.

For the port to the board these are three things to decide on, found with no hardware: the text
of the refusal, a word on the panel when a signature fails, and the lock shown when the card's
session is gone. They are not changed here: the texts are the spec's, and the device app is the
one every surface is judged on.

## Reproduce

```
rust/board/tools/vcard/vcard_inputs.sh          # once, from the sources (gh for two repositories, curl for two)
export SATOCHIP_TOOL=<the tool built> SPECTE_LOOPBACK=<the loopback built> SPECTE_WINDOW=<the window built>
rust/board/tools/vcard/vcard_satochip.sh up 0.14-0.2
python3 rust/board/tools/satochip_journey.py --socket /tmp/specte-vcard/satochip.sock --out <dir> \
    --provision --wrong-pin --change-pin 5678 --wipe-device
.venv/bin/robot --pythonpath rust/board/tools tests/robot/trusted_reader --variable CARD_VIA:pcsc
rust/board/tools/vcard/vcard_satochip.sh down
```

Sparrow (a binary of 2.5.7 is needed: the tarball of the release, its sha256 against the
signed manifest, `evidence/sparrow/`):

```
python3 rust/board/tools/sparrow_card.py --sparrow <Sparrow>/bin/Sparrow --out <dir> \
    --smartcard /tmp/specte-vcard/satochip.sock       # the card factory-fresh: it takes the vector
```

`sparrow_card.py` got one argument, `--smartcard` (the socket of a relay; the key of the wallet
is the card's), and step 1 takes the two shapes of a card: without a seed, the words are written
through the device; with one, the device is at its main menu after the PIN.

## More virtualization: what it would take

| what | takes | worth it |
|---|---|---|
| **A journey of a card that leaves**, once the device's answers to it are decided (the three findings above) | a keyword over the control port (the probe that found them is in the evidence) | yes: it is a board item that can be judged with no board |
| **Any applet version, in a matrix** | one line in `vcard_inputs.sh` per version (the runner finds `Farm-sato-v<version>`) | done for three: 0.14-0.2, 0.16-0.1, 0.16-0.2, 37 of 37 each; the next tag is one line |
| **A slow or a faulty card** (`--apdu-delay-ms` of the bridge; a fault or two of its own: a status word, a short answer) | a few lines in `vicc.py` (MIT) | for the error paths of the device and of the host: yes, once a journey asks for it |
| **One image with the JVM, the bridge and the pcscd** (the applet classes fetched at run time, as now: they are AGPL) | a Dockerfile (~400 MB with a JDK); `up` becomes one `docker run` | on a CI VM or a laptop with no JDK: yes; on this host, where the chain is two scripts, not yet |
| **The suite in the throwaway job VM** (`CARD_VIA=sim` needs a JDK, the binaries, `bitcoind`; `pcsc` adds docker in the VM) | a leg in the gate (`tools/gate.sh` is the coordinator's), the egress allowlist for GitHub and the kit | yes: the Satochip stack would regress with no bench and no card |
| **A place `vcard-satochip` of the bench**, managed like `vcard-javacard` (which runs jCardSim 2.2.2, unable to run this applet) | a change to the bench (`MANAGED_BY`, a unit, a lane pcscd instance) | for the lanes that want to lease a virtual Satochip: their call; the private chain here needs no bench change |
| A virtual reader at the USB level (a CCID gadget behind usbip) | a kernel or gadget stack | no: the vpcd slot already puts pcscd in the path |
| The board itself in QEMU | an emulation of the unit that does not exist, and the owner ruled QEMU out | no |

What no virtualization gives: the firmware of the board on its slot, the panel and its touch,
the CAP on silicon, and a card one could trust.
