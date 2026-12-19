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
  screen: the device signs nothing and stays up. It told the host the wrong reason and the user
  nothing, and neither the relay nor the simulator's card could come back; **that is changed**
  (the device, the relay, one line of the simulator server), and a Robot story pins it (below).
- **Shown on it**: 10 journeys, 37 of 37 checks, on applet 0.14-0.2, 0.16-0.1 and 0.16-0.2 built
  here; the Robot suite, 5 stories of 5 on the pcscd chain; and **Sparrow by the card with the key of a virtual Satochip** (six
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
| idem, after the change of the device, the relay and the simulator server | applet 0.14-0.2 built here | pcscd; and on TCP for 0.14-0.2 and 0.16-0.2 (not kept) | 10 journeys, 37 of 37 each, rc 0 | `evidence/journeys/after-change-pcsc/` |
| a slow card: every command answered 300 ms late, then 1 s late (`VCARD_VICC_ARGS="--apdu-delay-ms N"`) | applet 0.14-0.2 built here | the pcscd of the run | 10 journeys, **37 of 37** each; the run 30 s and 83 s (6.6 s with no delay) | `evidence/journeys/slow-card-300ms/`, `…/slow-card-1000ms/` |
| Robot suite, before the change of the card that leaves | applet 0.14-0.2 built here | pcscd (`--variable CARD_VIA:pcsc`) | 4 of 4 | `evidence/robot/vcard-pcsc-before-change/` |
| Robot suite, with the story of the card that leaves | applet 0.14-0.2 built here | pcscd | **5 of 5** | `evidence/robot/vcard-pcsc/` |
| Robot suite, applet 0.16-0.2 | applet 0.16-0.2 built here | pcscd | **5 of 5** | `evidence/robot/vcard-pcsc-0162/` |
| the legs of the gate that the Rust change can reach, run by hand as the gate words them (the gate itself is the coordinator's) | the mock card; the stories, no card | x86-64; the board target | `cargo test` of the workspace: 54 binaries, **2988 passed, 0 failed**; the host tests of the board workspace (card, device, render): 25 binaries, **311 passed, 0 failed**; `cargo check` of the default image: rc 0; every generated story replayed on the device application built here (`loopback_shadow.py --no-gate`, four loopbacks): **170 of 170**, none skipped | `evidence/gate-legs/` |
| the card of the bench: the ten journeys | applet 0.14-0.2, built at the deploy | the labgrid place `vcard-satochip` (the lane pcscd instance `pcscd-lane@vsatochip`, the card started under the lease) | **37 of 37** | `evidence/bench/journeys/` |
| the Robot suite on the card of the bench | the same | the same | **5 of 5**; a second lane refused by the coordinator (`Place vcard-satochip is already acquired by …`); with `down` the card stopped and the place free | `evidence/bench/` |
| Robot suite | applet 0.14-0.2 built here | TCP (`--sim`), loopback and window | 4 of 4 and 4 of 4, the fifth skipped | `evidence/robot/sim-tcp/`, `evidence/robot/window/` |
| Sparrow by the card, six steps (`sparrow_card.py --smartcard`) | applet 0.14-0.2 built here | pcscd | rc 0, `ok: true`; Core mined `2a0404cd54cea1740f83b2d3314ab9c13756d0300d76c2773e44ef7ca29b38c4`, Sparrow's broadcast byte for byte Core's `finalizepsbt` of the file the device wrote | `evidence/sparrow/` |
| the slot | | pyscard `SCardStatus` | T=1, ATR `3B 85 81 31 FE 45 80 73 C8 21 10 84` | `evidence/vpcd/pcsc.txt` |
| power control | | the control port | `ping`, `unplug`, `replug`, `fresh`, `cycle`: all `OK` | `evidence/vpcd/power-control.txt` |
| the card unplugged while a transaction is on screen, then `Confirm` | applet 0.14-0.2 built here | pcscd, loopback | nothing signed; the device up and at its menu in 2.25 s; `Device is locked` once the card is back | `evidence/card-leaves/` |

In the Sparrow run the device typed its PIN once and the recovery words once: the path of a card
without a seed (`--smartcard`, step 1), where the test vector is written through the device into
the card. A device with a keystore of its own asks for the PIN twice there.

The physical card was not touched in this second part: its code path is the one the pcscd chain
runs, and it was shown the day before (`2026-12-16-trusted-reader/`).

**Run again on the tree merged with `main`** (2026-12-18, twelve commits further: the model,
a wallet added over USB, the tools of the ledger): every leg of the rows above, with the
binaries built from that tree. Same verdicts: workspace **2988 passed, 0 failed**, board **311
passed, 0 failed**, the firmware check rc 0, the shadow replay **170 of 170**, the suite from
`tests/trusted_reader/` **5 of 5**, the journeys **37 of 37**, and the card of the bench verified
by `verify.sh --card` (21 checks, none skipped).

**A third time, on `main` five commits further** (2026-12-19: a mnemonic read as the device
reads it, the tool of the differential, the ledger): the merge is clean, and the verdicts are
the same with the binaries built from it. Workspace **2995 passed, 0 failed** (55 binaries: a
test file of `main` came along), board **311 passed, 0 failed**, the firmware check rc 0, the
board image rc 0, the shadow replay **170 of 170**, the journeys **37 of 37** and the suite
**5 of 5** on the card of the bench, and `verify.sh --card` after a deploy from `2dd75662` (no
file of the place changed with the merge: 21 checks, none skipped). The three outputs under
`evidence/gate-legs/` are of this run.

**Six findings of Codex on the runner and the library of the lane, answered the same day, in
four rounds.** As it was, `fresh` and `control` went on at a `VCARD_WORK` where the chain was
another checkout's: they stopped its relay, and `fresh` reset its card (P1). And on the bench,
`up <version>` took the version asked for as the one served, the card being of one applet
whatever was asked (P2). On that first answer, the second round: the chain of another checkout
was guarded only while its container ran (`down`, and `up` likewise, went at its bridge and its
relay once the container was gone), and an `up` that failed after its first step left that half
chain up (a container running; on the bench, the lease held). On that one, the third: `up` under
`VCARD_BENCH=1` looked for the chain of another checkout only in a lease file, so at a simulator
chain of another's it took the lease, wrote its own name over `checkout`, and stopped that
relay. On that one, the fourth: the files at `VCARD_WORK` were taken for the lease. With the
coordinator started again and the place in the hands of another lane, the `down` of the first
stopped the card of the second. Now, before the card of the bench is stopped, started again or
touched, the coordinator is asked whether the place is still in the hands of this chain; a
lease it no longer knows is refused, and `down` drops the files of it and leaves the card alone.
With the fourth round, one of the library: the relay of a run unlinked the log of the simulator
while its JVM was writing to it, so what it said after that was lost; the log is cleared before
the JVM starts now, and stands.

Of the runner: `up`, `down`, `fresh` and `control` all go by the checkout recorded at
`$VCARD_WORK`, whatever runs of that chain and on either card; the card of the bench is asked
which applet it is, and another one than asked for is refused; and an `up` that fails or is
refused leaves nothing up. `rust/board/tools/test_vcard_satochip_runner.py` locks it in (17
tests: the host's commands are stubs on the PATH, the card of the bench two sockets of the
test, the coordinator one file; 2 s), and `rust/board/tools/test_trusted_reader_library.py` the
log of the library (2 tests). The file of the runner fails on each runner before the answers:
19 cases on that of `76b063f9`, 9 on `6e06a8a2`, 5 on `6426861b`, 4 on `21d62228`, and the file
of the library fails on both its cases against the library of `21d62228`
(`evidence/gate-legs/vcard-runner-test.out`, `vcard-library-test.out`). On the card of the
bench itself: the refusals of `fresh`, `control` and `down`, the two ways, and a lease the
coordinator was told to forget — refused with the card neither restarted nor stopped, the
reaper stopping it half a minute later (`evidence/bench/runner-refusals.out`).

## Inputs, from their sources (`vcard_inputs.sh`)

| input | source, pinned | licence |
|---|---|---|
| `simulator.jar` | `Amperstrand/specter-javacard` `0d2fea4`, sha256 `f482d64f…` | Apache-2.0 (MIT repository) |
| `vicc.py`, `PowerSimCli.java` | in the tree, `rust/board/tools/vcard/`: of the lane electrum-satochip, commit `97b6d6d4…` (`PowerSimCli.java` with one change of this lane), sha256 `22bb23ea…` and `91aa73bb…` (`8aeee1e7…` before the change) | MIT (`LICENSE.cryptoadvance-MIT` beside them) |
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
- **The commands cross a raw stream.** Between the bridge and the JVM a command is not framed:
  the server infers its end from the bytes of the APDU and from whether more have arrived. A
  command that TCP cut right after its header would reach the applet short. Not seen in the runs
  here (a command of at most 261 bytes arrives in one piece on the loopback); the fix belongs
  where the bridge files are kept (#495).
- **A reset of the slot does not reset the card.** The bridge keeps silent on the power messages
  of vpcd, by its design: a host that reconnects with a reset gets the card as it was, and a
  power cycle is `control cycle`. The five cycles a factory reset of the applet needs do nothing
  here: that is for a real card, and the journeys wipe the device, never the card (#495).

**A card that leaves in the middle: what the device did, and what it does now**
(`evidence/card-leaves/`: the first run as `card-leaves-before.json`, the run after the change
with its four pictures, and `card_leaves.py`, which made both: the transaction on screen,
`unplug` on the control port, `Confirm`, `OK`, `replug`, the PIN, the request again).

What it did, the first time (`card-leaves-before.json`):

- It signed nothing, and it stayed up: `Confirm` with the card gone brought the menu back and
  answered the host in 2.25 s.
- The answer named the wrong reason: `error: We didn't add any signatures! Maybe you forgot to
  import the wallet? Scan the wallet descriptor to import it.` The wallet was imported; the card
  was not there.
- The panel said nothing: from the review it went straight to `What do you want to do?`.
- Once the card was back the next request was refused with `error: Device is locked` (in
  0.03 s), the menu still on the panel.

It was wrong in three places, and none of them is the panel's text of the spec:

1. **The device** threw away what the card said: `rust/crypto/src/sign.rs` turned the error of
   the card into a wallet error, and the request ended with the line of a wallet without a key;
   and the end of a request that was refused only went back to the menu
   (`rust/model/src/host_answer.rs`).
2. **The relay** never took the card again. After a removal pcscd refuses the handle it gave,
   and `PcscCard::transmit` (`rust/satochip/src/pcsc.rs`) mapped the error and did nothing more:
   the relay was good for nothing until it was started again, on the reader of a desktop as on
   the virtual one. And the client of the relay (`UnixCard`, `unix.rs`) read every failure as
   `failed to communicate with card`, even where the relay had said `card is not present`.
3. **The simulator's card** did not come back from its power cycle: after `reset()` of jCardSim
   nothing is selected, and the applet answered `6999` to every SELECT until something else was.
   A card that powers up has its card manager selected: one command in `PowerSimCli.java`.

What it does now (`card-leaves.json`; decisions of this lane, the spec not changed: the alert is
the `error` state the camera and the card hosts already use):

- The host is told what the card said: `error: card is not present`.
- The panel says `Smartcard error: Nothing was signed (card is not present). Put the card back
  and enter its PIN.` The OK of the alert goes to the PIN screen.
- The device is locked from that moment, as it was by instinct; the panel no longer shows a menu.
- The card back, its PIN given, the same request is signed by the same card and mined by Core:
  0.35 s from the request to the answer.
- The relay takes the card again where pcscd says it left and the command goes once more; where
  the card is not back, the error says so.

Pinned by: `rust/satochip/tests/device_flow.rs`
(`card_taken_while_the_transaction_is_on_screen_signs_nothing_and_says_so`, the model over the
real crypto and the mock card taken out of its slot), the unit test of the line
(`rust/model/src/hostlines.rs`) and of what the relay said (`rust/satochip/src/unix.rs`), and the
Robot story "The card leaves while a transaction is on screen" (the pcscd chain only: the hands
of the user are the bridge's; skipped elsewhere, and a skip is not a fail). On the changed tree:
`cargo test` of the four crates touched, 763 tests, 0 failed (model 344, crypto 115, satochip 48,
device 256 on the host); the ten journeys 37 of 37 over pcscd (0.14-0.2) and on TCP (0.14-0.2,
0.16-0.2).

The physical card was not touched for this: the reader of the bench goes through the same relay.

**Three things called vcard.** `rust/board/tools/vcard.py` on `main` (#137) takes the seat of the
virtual Java Card of the bench, the place `vcard-javacard`: an echo applet in jCardSim 2.2.2,
behind the Java bridge of the bench, had by lease. `rust/board/tools/vcard/` is the chain of this
lane and the bridge that runs the Satochip applet. `tools/labgrid/vcard-satochip/` is that card
as a place of the bench too, `vcard-satochip`, the twin of the Java Card's: the card runs only
under its lease, and the journeys and the suite of the lane run on it unchanged. Two mechanisms:
what a lane can multiply is isolated (a chain of its own), what cannot be is shared by lease. The
names are the owner's to tell apart, if they should.

## Found on the way, and changed

Three of the automated review of the pull request (#474; the others it named were answered by
earlier commits of this branch):

- **A refused start stopped the neighbour's chain.** When `up` refuses because another
  checkout's chain is up at `VCARD_WORK`, the teardown of the suite ran `down` on it all the
  same. A refusal now records no chain to stop, and `down` itself refuses a chain of another
  checkout (tried: refused by both, the neighbour's container and relay still up after the
  suite's teardown).
- **The way back of `fresh` was dead.** With a bridge that died, `answer="$(control fresh)"` ended
  the script under `errexit` before the "start once more" it announces. A bridge that does not
  answer is a chain that comes up again, as said (tried with the bridge killed).
- **The suite sat in the generated tree.** `tests/robot/` is regenerated and never edited by
  hand (`AGENTS.md`); the hand-written suite lives in `tests/trusted_reader/` since. The evidence
  keeps the path of the runs it records.

- **A port lost between the probe and the bind.** The ports of the chain were taken in the
  range of the ephemeral ports, where an outgoing connection of any process of the host can
  land too: once the pcscd of the run did not get the port of its slot ("Address already in
  use"), had no reader, and the suite on applet 0.16-0.2 failed five times over. The ports
  are taken below that range now, and a pcscd that does not get its port is named and started
  once more with other ports (tried by hand with a listener squatting on the port: 3 s).
  The chain has a network namespace of its own since (the last bullet), where its ports are
  nobody else's.
- **A chain that failed to come up stayed up.** The library of the lane recorded the chain
  only once it was up, so the teardown of the suite left the container and the bridge of a
  failed start. Known as started before it is; tried by hand with a tool that cannot answer:
  nothing left.
- **The node of a story before.** `Start Isolated Regtest` forgot the node it had started:
  with two stories asking for one, the first stayed up after `Stop Everything`. Stopped first
  now; the count of the nodes of the host is the same before and after the suite.
- **Nothing of the chain on the host.** The pcscd and the bridge ran on the network of the
  host, the slot listening on every interface. They are in a network namespace of their own
  now (the container on no network, the bridge entered into it): the count of the processes
  of the chain listening on the host is zero, the hands of the user go through
  `vcard_satochip.sh control`, and a chain belongs to the checkout that started it (another
  is refused). The journeys and the suite of the lane ran again on it: 37 of 37, 5 of 5.
- **The exporter of the place did not start.** labgrid renders the YAML of an exporter as a
  template: a line that starts with `#` is a statement to it. The Java Card's file carries no
  comment; so does neither the one of the Satochip now.
- **The place-ensure service failed with `203/EXEC`.** The deploy script installed its script
  under another name than its unit calls. The place existed all the same (the deploy creates it
  too); the timer would never have healed it after a start of the coordinator.
- **The port of the place was taken.** `35983`, the next after the Java Card's, is held by a
  third lane pcscd instance (the driver takes the port after each: slot 1 of a reader,
  `VPCDSLOTS=2`). The place has a block of its own.
- **The system `pcscd` of this host** listens on `0.0.0.0:35963` and `:35964` for a vpcd
  reader of another lane (`/etc/reader.conf.d/vpcd-nr7101`): not this lane's, left as it is,
  and named here for the owner.

## The card of the bench: a labgrid place

`vcard-satochip` follows the Java Card's pattern one for one — a lane pcscd instance whose vpcd
slot listens on a port, a card that connects to it, an exporter offering that port as the place's
resource, a lease — with two differences of this lane. The card runs **only under its lease**:
`up` of the runner takes the lease and starts the card unit, `down` stops it and gives the place
back, so no JVM sits on the host while nobody holds the place (the host runs with its swap
exhausted). And its ports are a block of its own (`36183`–`36187`): three lane pcscd instances
hold the ports around `35963`–`35984` already. The card's own ports are on the loopback only
(`PowerSimCli` binds the loopback since the second change of this lane to it); the slot of the
lane pcscd instance listened on every interface, as the Java Card's does: the lease is what
keeps the card one card, and not a client on the network from the slot. The driver has an option
for that, `IFDVPCD_LISTEN=loopback` (Amperstrand/ccid-firmware-rs#656), tried on the instance on
2026-12-19 with a private copy of the build: `127.0.0.1` on both ports, and the 21 checks with
the card ok. The place opted in the same day (#505): a copy of its own of a build with the
option, the override of its instance, and five checks in `verify.sh`; the listeners are on
`127.0.0.1`, and the 26 checks with the card are ok. The shared library of the host stays the
build of 2026-10-31, and the other vpcd readers of the host listen on every interface as before:
not this lane's (`evidence/bench/listeners-loopback.out`).
Runbook: `tools/labgrid/vcard-satochip/README.md`. And two pieces keep it
true without a human: `verify.sh` of the place says after a deploy whether all is as it should
be (it found, on its first run with `--card`, a lease the runner could not give back under
another name), and `labgrid-vcard-satochip-reap.timer` stops the card when no lane holds the
place (a holder that died: tried both ways).

## Reproduce

```
rust/board/tools/vcard/vcard_inputs.sh          # once, from the sources (gh for two repositories, curl for two)
export SATOCHIP_TOOL=<the tool built> SPECTE_LOOPBACK=<the loopback built> SPECTE_WINDOW=<the window built>
rust/board/tools/vcard/vcard_satochip.sh up 0.14-0.2
python3 rust/board/tools/satochip_journey.py --socket /tmp/specte-vcard/satochip.sock --out <dir> \
    --provision --wrong-pin --change-pin 5678 --wipe-device
.venv/bin/robot --pythonpath rust/board/tools tests/trusted_reader --variable CARD_VIA:pcsc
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
| **A journey of a card that leaves** (done: the Robot story, after the change of the device, the relay and the simulator server) | a keyword over the control port (the probe that found them is in the evidence) | yes: it is a board item that can be judged with no board |
| **Any applet version, in a matrix** | one line in `vcard_inputs.sh` per version (the runner finds `Farm-sato-v<version>`) | done for three: 0.14-0.2, 0.16-0.1, 0.16-0.2, 37 of 37 each; the next tag is one line |
| **A slow or a faulty card** (`--apdu-delay-ms` of the bridge; a fault or two of its own: a status word, a short answer) | done for a slow card: `VCARD_VICC_ARGS` of the runner passes the delay (above); a fault needs a few lines in `vicc.py` (MIT) | a slow card: done, no timeout met at 1 s a command; a faulty card: for the error paths of the device and of the host, once a journey asks for it |
| **One image with the JVM, the bridge and the pcscd** (the applet classes fetched at run time, as now: they are AGPL) | a Dockerfile (~400 MB with a JDK); `up` becomes one `docker run` | on a CI VM or a laptop with no JDK: yes; on this host, where the chain is two scripts, not yet |
| **The suite in the throwaway job VM** (`CARD_VIA=sim` needs a JDK, the binaries, `bitcoind`; `pcsc` adds docker in the VM) | a leg in the gate (`tools/gate.sh` is the coordinator's), the egress allowlist for GitHub and the kit | yes: the Satochip stack would regress with no bench and no card |
| **A place `vcard-satochip` of the bench**, managed like `vcard-javacard` (which runs jCardSim 2.2.2; this applet was not tried on it) | **done** — `tools/labgrid/vcard-satochip/`: its own exporter, a lane pcscd instance `pcscd-lane@vsatochip`, the card on demand under the lease (no JVM while nobody holds the place); the journeys and the suite of the lane run on it unchanged (`VCARD_BENCH=1`) | for the projects with no toolchain to build one, and for a run that wants the card as a bench gives it: theirs; the chain of a lane needs no bench | `tools/labgrid/vcard-satochip/README.md`, `evidence/bench/` |
| A virtual reader at the USB level (a CCID gadget behind usbip) | a kernel or gadget stack | no: the vpcd slot already puts pcscd in the path |
| The board itself in QEMU | an emulation of the unit that does not exist, and the owner ruled QEMU out | no |

What no virtualization gives: the firmware of the board on its slot, the panel and its touch,
the CAP on silicon, and a card one could trust.
