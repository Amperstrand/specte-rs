# The trusted reader on a Satochip: what exists, what it takes, what was shown

Lane `reader/trusted-reader`, worktree at `origin/main` `181fd54c1bc0` (2026-12-16). Nothing of
the firmware, of the device crate, of the wallet or of the judge library was changed. Two files
were added; everything else was run as it is.

## The short of it

- **Nothing new had to be built.** The desktop simulator with a transaction review, an approval
  on the device and a signature made by a Satochip is the example `window` of `specte-device`
  (already: `--wallet=real`, `--smartcard=unix:<relay>`, a console on its standard streams, a
  PNG of every frame with `--dump=`), the relay `satochip-tool serve`, and the journeys that
  drive the console. Run as they are, on the simulator and on the card of the bench.
- **Robot Framework**: `tests/robot/trusted_reader/satochip_trusted_reader.robot` (one story,
  four tests) over `rust/board/tools/trusted_reader.py`, a library of 21 keywords that wrap
  what exists (`console.LoopbackPort`, `journey.Device`, `journey.Core`, `satochip_journey`).
  `python/specter_harness/` is not touched: its targets are the spec model, the legacy
  simulator and a board, and none takes a card.
- **Results** (all with the final code, see the table below): simulator 4/4, desktop window
  4/4, the physical card 4/4; and the existing `satochip_journey.py` 10 journeys, 37 of 37
  checks on each simulator, 7 journeys, 25 of 25 on the card, as on 2026-12-14 (#394).
- **The card changed nothing and nothing changed it**: `PIN tries 5, PUK tries 3, seeded, set
  up` before and after each run (the suite asserts it).

## A premise that did not hold

The task pointed at a Satochip provisioning project under a `Downloads` directory. No such
project exists under any of them (`/root`, `/home`, `/srv`, `/opt`, `/mnt`, `/media` were
searched; `/home/ubuntu/Downloads` holds an empty `thunderbird.tmp` only). What was followed
instead is the doctrine the repositories write down:

- `AGENTS.md` of `ccid-firmware-rs` (2026-10-12, the ISD lock incident): no `INITIALIZE UPDATE`
  (`80 50`), `EXTERNAL AUTHENTICATE` (`84 82`) or SC-gated GET DATA (`00E0`), none in a loop;
  only the zero-risk set on a real card (SELECT by AID, GET DATA CPLC, applet reads); a labgrid
  lease and the bench flock, let go after the run.
- `docs/satochip.md`: on a real card `reset-seed` and `factory-reset` never; a wrong PIN is
  never asked (it costs a try); the PIN of the test card is test material (`journey.PIN`).

None of the forbidden commands is on the path that ran. By the code (`rust/satochip/src/client.rs`:
detect, the handshake of the applet, VERIFY, BIP32, SIGN) the card saw the applet's own commands
only (SELECT by AID, GET STATUS, the applet's secure channel `INS 0x81`/`0x82`, VERIFY, BIP32,
SIGN, SIGN MESSAGE); no APDU trace was recorded by this lane, so that is a reading of the code,
not of a log.

## What was sent to the card in the Gemalto PC Twin

Reader `Gemalto PC Twin Reader (BCF852F0) 00 00`, place `reader-gempc-twin`, leased for each
run (`labgrid-client -x 127.0.0.1:20408`, user `opencode-trusted-reader`) under the bench flock.
Two runs, both started by a read of the status and stopped if it had not said `seeded, set up`
with three tries or more:

| run | journeys | checks | transaction Core mined |
|---|---|---|---|
| `satochip_journey.py --socket … --pin 1234` (no opt-in flag) | boot, unlock, key, sign, signmessage, refusals, session | 25 of 25 | `654a317bcb09d9698697043c404fcd35d82377dfeea2d0a3ae40552a741a4ecc` |
| the Robot suite with `CARD_SOCKET` (nothing provisioned) | 4 tests | 4 of 4 | `012056852d44bb68f4c3a0dbe68f8a504e6e2865051d2e0afabc5607fc07d851` |

Not run on it: `--wrong-pin`, `--change-pin`, `--wipe-device`, `--provision`, `setup`,
`import-seed`, `unblock`, `reset-seed`, `factory-reset`. Those ran on the simulator only, where
the card is a JVM of the run and is thrown away.

## Results

| what | surface | card | result | evidence |
|---|---|---|---|---|
| `satochip_journey.py` all ten journeys | loopback | simulator, applet 0.16-0.1 | 10 journeys, 37 of 37 checks, rc 0 | `evidence/sim-v16/` |
| idem | loopback | simulator, applet 0.14-0.2 | 10 journeys, 37 of 37 checks, rc 0 | `evidence/sim-v14/` |
| idem, the seven without opt-ins | desktop window (Xvfb `:97`) | simulator, applet 0.14-0.2 | 7 journeys, rc 0; 22 frames | `evidence/window/` |
| idem, the seven without opt-ins | loopback | **the card** | 7 journeys, 25 of 25 checks, rc 0 | `evidence/real-card/` |
| Robot suite | loopback | simulator, applet 0.16-0.1 | 4 of 4 | `evidence/robot/sim-loopback-final/` |
| Robot suite | desktop window (Xvfb `:97`) | simulator, applet 0.14-0.2 | 4 of 4 | `evidence/robot/sim-window/` |
| Robot suite | loopback | **the card** | 4 of 4 | `evidence/real-card-robot/` |

Each Robot run says what the review showed: `Inputs: 0.50000000 tBTC from "Default"` and, read
from the pixels of the panel, `pays 0.10000000 and 0.39999859 tBTC`, then `Confirm` tapped twice
(the device asks on two screens), then Core: finalized, taken to the mempool, broadcast, mined.

A run on the simulator before the last two fixes of the library (lint and a socket path too
long for `SUN_LEN` when the directory of the evidence is long) had passed too; the evidence kept
is of the final code only.

## What the suite checks, and what it does not

Checks, on every surface: the device says `smartcard: satochip`, `wallet: true`, `crypto:
specte-wallet`, `renderer: embedded-graphics` (`!identity`); before the PIN the device answers
`error: Device is locked` to `fingerprint` and `xpub m/84h/1h/0h`; after the PIN the key is the
public test vector (fingerprint `73c5da0a`, the xpub derived in Python from the words); a coin of
0.5 tBTC at the first address of the vector (`bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk`); the
review is a popup of template `transaction` with `Cancel` and `Confirm`, and **no answer reaches
the host before `Confirm` is tapped**; what it pays is read from the panel; the signature is the
card's (the key never leaves it: `RealCrypto::with_card`, a `RemoteKey`) and Core takes it.

Does not check: that the pixels of the review are the only place the outputs are shown (the
screen event carries the inputs only, which is why the rows are read by OCR); nothing of the
USB wire (`--usb=`) or of the scanner (`--scanner=`), which the main journeys cover; nothing of
a real display (the window ran under Xvfb, driven through its console; the mouse seam
`Session::touch` is not exercised by this suite).

**A simulator result is not a statement about a card.** jCardSim runs the applet's classes with
the crypto of a desktop JVM; it shows the protocol, the device and the journeys agree with
applet 0.14-0.2 and 0.16-0.1. What the card in the reader guaranteed here is narrower and was
measured on it: its status, the PIN counted as it verifies, a BIP32 derivation and two
signatures it made, the seed and the tries unchanged. Side channels, the secure channel's
binding on real hardware, and the applet's own resistance are not this lane's to vouch for.

## Reproduce

Binaries first (own target dir; the disk was at 100%, so no incremental and nothing else built):

```
CARGO_TARGET_DIR=/root/.cargo-target-specte-reader CARGO_INCREMENTAL=0 heavy cargo build \
  --locked --offline -p specte-satochip --features tool --target x86_64-unknown-linux-gnu   # in rust/
heavy cargo build --locked --offline -p specte-device --example loopback --example window \
  --target x86_64-unknown-linux-gnu                                                        # in rust/board/
```

`scripts/build.sh` is the one that ran (`evidence/binaries/`: the three binaries, their sha256,
rustc 1.100.1; sccache had no entry for these flags, 0 hits of 198). The journeys:

```
T=/root/.cargo-target-specte-reader/x86_64-unknown-linux-gnu/debug
scripts/run-sim.sh 0.14-0.2 sim-v14 --provision --wrong-pin --change-pin 5678 --wipe-device
SPECTE_LOOPBACK=scripts/window.sh scripts/run-sim.sh 0.14-0.2 window --provision      # under Xvfb
exec 9</tmp/amperstrand-bench.lock; flock 9; scripts/real-card.sh                       # the card (see below)
```

The Robot suite:

```
SPECTE_LOOPBACK=$T/examples/loopback SPECTE_WINDOW=$T/examples/window SATOCHIP_TOOL=$T/satochip-tool \
  .venv/bin/robot --pythonpath rust/board/tools tests/robot/trusted_reader \
  [--variable SURFACE:window]                                  # the desktop window, needs a DISPLAY
  [--variable CARD_SOCKET:/path/of/a/served/relay.sock]        # a card in a reader; provisions nothing
```

On the card the lease is the caller's: `scripts/real-card-robot.sh` acquires the place, serves
the relay, runs the suite with `CARD_SOCKET`, releases. The flock: the bench lock file belongs
to `ubuntu` in sticky `/tmp`, and with `fs.protected_regular=2` root cannot open it for writing,
so `flock <file>` is refused; `exec 9</tmp/amperstrand-bench.lock; flock 9` (read-only) works.

The simulator is not in the repository (one input is AGPL, below). `scripts/sim-up.sh` wants
`build/trusted-reader/sim/`: `simulator.jar`, `out/` (`PowerSimCli.class`, built by `javac -cp
simulator.jar -d out src/PowerSimCli.java`), and `Farm-sato-v0.14-0.2/`, `Farm-sato-v0.16-0.1/`
(the directories of applet classes). They were copied from `ai-legion-small`
(`~/src/specter-javacard`, read-only). The simulator on that host that belongs to the session
`electrum-satochip-sim` (tmux) was not touched; `electrum-satochip`'s `scripts/satochip_sim.sh`
was not used either, because its `start_sim` kills every `PowerSimCli` of the host it points at.

## Dependencies, and their licences

Nothing was added to a `Cargo.toml` or to `requirements.txt`. What the trusted reader runs on:

| what | licence | role |
|---|---|---|
| `specte-device` (`Session`, examples `loopback`/`window`), `specte-satochip` (`SatochipKey`, `UnixCard`, `SimCard`, `PcscCard`, `satochip-tool`), `specte-wallet`, `specte-crypto` (`RealCrypto` with a `RemoteKey`), `specte-render`, `specte-model`, `specte-card` | MIT (this repository) | the device, the wallet, the card |
| `minifb` (dependency of the example `window`), `embedded-graphics` | see `rust/board/Cargo.lock` at `181fd54` | the window, the one renderer (D11) |
| `journey.py`, `console.py`, `fb.py`, `satochip_journey.py` | MIT (this repository) | the console port, the events, the framebuffer, the private node, the journeys |
| `robotframework` 7.5.1, `pyscard`, `Pillow` (in `.venv`, from `requirements.txt`) | Apache-2.0 / LGPL-2.0-or-later / MIT-CMU (their metadata) | the runner, PC/SC, the PNGs; test tooling, not shipped |
| `tesseract` (system), Bitcoin Core v27.1.0 (`bitcoind`, `bitcoin-cli`) | Apache-2.0 / MIT | the rows of the review read from pixels; the judge, on regtest in a directory of the run |
| `PowerSimCli.java` (`scripts/satochip_sim/` of `electrum-satochip`, sha256 `8aeee1e7…`) | MIT (a work of cryptoadvance's `JcSimCli`) | the simulator's server with a power control; test only |
| `simulator.jar` (jCardSim as built by `Amperstrand/specter-javacard` `0d2fea4`, 542,499 bytes, sha256 `f482d64f…`) | Apache-2.0 (`META-INF/LICENSE.txt`; NOTICE: Apache Commons CLI) | the simulator; test only, not committed |
| Satochip applet classes, `Toporin/SatochipApplet` v0.14-0.2 (`4a7c1199`), v0.16-0.1 (`048d789a`) | **AGPL-3.0** | the applet under test; test only, **must not enter this MIT repository**; fetched by a script of the run |

Looked at and left alone:

| what | licence | why not |
|---|---|---|
| `card-interface`, `ccid-core`, `ccid-protocol`, `ccid-pcsc-host`, `ccid-service`, `ccid-transport-serial` (`ccid-firmware-rs`) | GPL-2.0-or-later | a dependency of specte-rs would make the MIT tree GPL; and by the doctrine of that repository a reader that faces pcscd is a byte-transparent TPDU relay ("never inspect, reassemble, re-frame"), so Bitcoin-specific logic has no place in it. `ccid-protocol` is dependency-free (ATR, types) and is the one candidate if the owner ever decides otherwise. The generic CCID path was not modified, so the existing reader profiles are as they were; it was not exercised in this lane. |
| `Amperstrand/regtest-in-a-pod` (`0ae0ce79`) | none declared | Podman-only and no podman on this host; `journey.Core` (a private `bitcoind -regtest` per run, a directory of its own, the shared nodes untouched) was the isolated regtest instead. |
| Sparrow Desktop 2.5.7 | Apache-2.0 | no binary on this host and no room to fetch one on 2026-12-16 (disk at 100%); fetched and run on 2026-12-17, see below. |

## Sparrow

What the repository already has: "Sparrow by the card" (`docs/workflows.md`, #271, ran end to
end on 2026-12-12): one FAT card image shared by Sparrow Desktop and the device. Sparrow
imports the wallet by File, Import Wallet, "Specter DIY", Import File (`73c5da0a-84h-1h-0h.txt`),
builds a transaction and saves its PSBT as Base64 on the card; on the device Open SD card file,
`sparrow.psbt`, review, Confirm, and `sparrow.signed.73c5da0a.psbt` is written back; Sparrow
loads it, finalizes and broadcasts; Core judges the result byte for byte
(`rust/board/tools/sparrow_card.py`, 966 lines, six steps).

What the trusted reader adds to that: nothing to write. The card image is a flag of the same
device (`--sd=<card.img>`, `DeviceArgs`, shared by the loopback and the window), and the key is
the Satochip's with `--smartcard=unix:<relay>`; the test vector is the same, so the file Sparrow
imports is the same. **Not shown here**: `sparrow_card.py` starts its device with
`more=["--wallet=real", f"--sd={card_img}"]` (line 849) and has no `--smartcard`; that is the
one change it takes (an optional argument appended to `more`), and it was not made because it
could not be run: no Sparrow on this host. Until it is run, "Sparrow with the card's key" is a
reading of the code, not a result.

**2026-12-17: it was run.** `sparrow_card.py` has the argument now (`--smartcard <relay socket>`;
step 1 takes a card with a seed and one without), and "Sparrow by the card" passed its six steps
with the key of a Satochip that was itself virtual, behind a pcscd: Core mined
`2a0404cd54cea1740f83b2d3314ab9c13756d0300d76c2773e44ef7ca29b38c4`, and Sparrow's broadcast was
byte for byte Core's `finalizepsbt` of the file the device wrote. Evidence and the way to
reproduce it: `../2026-12-17-virtual-satochip/`.

## Porting to the board

- The trusted reader is not a program of its own: it is `specte-device::Session` (D12: one device
  application) started by a host example. On a board the same `Session` runs in `specte-board`
  with the board's `Board` impl, the card in its slot, and no relay: the feature `satochip`
  gives the slot to the wallet (`docs/satochip.md`, "The card in the slot"); `cargo build
  --release -p specte-board --features satochip` (not built here: the disk had no room for a
  target of its own).
- The suite runs on a board as it is: `SPECTE_LOOPBACK` names a program that is the console of
  the board over its standard streams (`satochip_journey.py`'s contract, "On a board"), and
  `CARD_SOCKET` is not needed when the card is in the slot; `Start Trusted Reader` takes
  `surface=loopback` for it.
- What the board has to show that this lane did not: the review and the taps on the panel
  itself (`Session::touch`), the timing of a signature on the slot (the card took 1.3 s for the
  whole sign journey over PC/SC, relay included), and a cut of the supply in the middle of an
  exchange (`docs/satochip.md` lists the last as still to show; since 2026-12-17 the card side
  of it can be rehearsed with no hardware, and what the device does today is on record:
  `../2026-12-17-virtual-satochip/`).

## Host notes

- `/` was at 100% for the whole lane (2.5 to 3.3 GB free, other lanes writing): the target dir
  of this lane is 641 MB (the three binaries and their `.d` files; the build-script outputs were
  removed), the evidence 1.2 MB. The workspace tests (`cargo test`) were **not** re-run: their
  test binaries would not fit; #394's validation is what stands for them.
- Every process this lane started is stopped: the JVMs, the relays, the nodes, the devices, the
  Xvfb `:97`; the place `reader-gempc-twin` is released (`labgrid-client who` lists none).
- Later on 2026-12-17 the disk had room again (44 GB free; what had filled it was not this lane):
  the target dir was rebuilt for the second part and is 1.4 GB. Its three binaries are what the
  second part ran.
