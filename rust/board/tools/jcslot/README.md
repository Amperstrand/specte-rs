# A slot of the JavaCard farm, as specte-rs takes it

A consumer of a virtual JavaCard slot: the Satochip client of specte-rs (`specte-satochip`,
driven by `satochip-tool`) through the socket of a lane. The slot is not made here: a provider
elsewhere (`Amperstrand/amperstrand-ops`, `reports/javacard-farm/`) brings up a disposable
simulator lane with real applet CAP bytes on the Oracle JCDK Simulator and a pcscd of its own.
This directory is what the consumer may rely on, and what it does with it.

Not `vsatochip/` next to it: that one is a chain of a lane (jCardSim, classes of the applet, a
pcscd in a container, the bridge with its control port), brought up by the scripts themselves
and used through a relay. Here the card is had through its socket only, and the hands of the
user are the provider's.

## The contract

A slot provider gives a consumer, in the environment:

| variable | what it is |
|---|---|
| `JCSLOT_PCSC_SOCKET` | the path of the lane's pcscd socket. The consumer sets `PCSCLITE_CSOCK_NAME` to it for every process that uses pcsc-lite (pcsc-lite reads the variable itself; the Rust side needs nothing), so that it never reaches the system pcscd and never a physical reader |
| `JCSLOT_CONTROL_SOCKET` | optional: a Unix socket, one text command per connection, a command and a newline. `ping`, `unplug`, `replug`, `cycle` (a warm reset: the same card, its state kept), `fresh` (a card factory-fresh). The reply is one line: `OK ...` (a word or a JSON object, for the provider to say; `vsatochip`'s bridge answers `OK pong`), or `ERR <text>` |
| `JCSLOT_MANIFEST` | optional: the path of the slot's manifest, schema `amperstrand.javacard.slot/v1`: `{id, kind: blank\|single\|multi\|historical, backend: "oracle-jcdk-26.1", card: {persistent: false}, gp: {scp, kvn, keys}, applets: [{family: "satochip", version: "0.16-0.2", cap: {url, sha256}, package_aid, instances: [{aid, class}]}], consumers: [...], status}` |

The Satochip as the farm names it: package AID `5361746F43686970`, the applet's instance
`5361746F4368697000`, class `org.satochip.applet.Satochip` since 0.16 (`CardEdge` before).

The consumer takes two names more, of its own: `SATOCHIP_TOOL`, the `satochip-tool` built from
this tree (as `vsatochip.sh` names it; else `satochip-tool` of the PATH), and `JCSLOT_READER`,
a part of the name of the reader the card is in (else: the one reader of the lane that has a
card).

**A slot lent in a job VM.** Where nothing is named in the environment and `/run/javacard/` is
there, a service of the VM has brought a slot up and lends it: `/run/javacard/<slot>/status.json`
saying `ready` (waited for, up to `JCSLOT_WAIT` seconds, 120 by default), the socket of its
pcscd from it, and its manifest `/usr/share/javacard-slots/<slot>.json`, checked against the
`manifest_sha256` the service wrote. The slot is `JCSLOT_SLOT` (default
`vjc-satochip-0.16-0.2`); its reader is the one the status names. A slot that never says ready,
or says `ready: false`, is refused with its reason. `JOB-VM.md` next to this file says what a
job with it proves and how it is run.

What is refused before anything is asked of the card (exit 2): a path that is not a socket,
the socket of the system pcscd, a manifest of another schema or without a `satochip` applet
(this consumer is the Satochip client and nothing else), and a `satochip-tool` that has no
`status --json`. With no `JCSLOT_PCSC_SOCKET` and no slot lent the exit is 99: nothing is
configured, and a test skips.

## L1 and L2: what a run proves

A result names one level, and never claims more than ran (`reports/javacard-farm/README.md`
of the ops repository has the table of the four).

- **L1, application**: the client's protocol against a real applet instance. What carries the
  APDUs does not matter; what is proved is the applet's logic and the client's protocol with
  it. `journey` is an L1 run: SELECT, GET STATUS, SETUP with the PIN and the PUK of test
  material, the import of the public test vector, nothing of the key before the PIN, the
  account key, and one signature. Its checks are those of the `boot`, `key` and `signmessage`
  journeys of `satochip_journey.py`, judged the same way: nothing takes the tool's word for
  itself, the host derives the key from the words and judges the signature under it.
  On the Oracle lane the applet is the CAP that ships; on a lane of jCardSim it is classes,
  and the result says which (the backend of the manifest).
- **L2, transport**: the consumer's own transport code, `PcscCard` (`rust/satochip/src/pcsc.rs`),
  through the lane. `transport` is an L2 run: the readers enumerated, the ATR read from pcscd,
  and, through the relay (`satochip-tool serve`, which holds the card), the card taken out
  (`unplug`: the command is refused where pcscd says the card left, and the card taken again
  is not there), put back (`replug`: the card is taken again and the command answered),
  a reset of the slot (`reset`: the ATR again), a warm cycle (`cycle`), and the card back is
  the same (its state read again). L2 needs `JCSLOT_CONTROL_SOCKET`.

An evidence file of the records of a journey and of a transport is L2: the higher level that
ran. A run on the simulator proves what the simulator does: none of the crypto is a secure
element's, and the electrical behaviour of a reader is not on this path.

## How to run

```
cd rust && cargo build -p specte-satochip --features tool        # once, a target directory of your own (docs/development.md)
export SATOCHIP_TOOL=$PWD/target/debug/satochip-tool
export JCSLOT_PCSC_SOCKET=/run/pcscd-lane-jcdk/<lane>/pcscd.comm   # what the provider printed
export JCSLOT_CONTROL_SOCKET=... JCSLOT_MANIFEST=<slot>.json        # if the provider gives them
python3 rust/board/tools/jcslot/jcslot.py check
python3 rust/board/tools/jcslot/jcslot.py status
python3 rust/board/tools/jcslot/jcslot.py journey --record build/jcslot/journey.jsonl
python3 rust/board/tools/jcslot/jcslot.py control fresh             # if the card is to be factory-fresh again
python3 rust/board/tools/jcslot/jcslot.py transport --record build/jcslot/transport.jsonl
python3 rust/board/tools/jcslot/jcslot.py evidence build/jcslot/result.json \
    --record build/jcslot/journey.jsonl --record build/jcslot/transport.jsonl
```

| command | what it does |
|---|---|
| `check` | the environment as above, said before a card is asked; then the readers the lane lists (the one thing asked of its pcscd) and, where there is a control socket, its answer to `ping`. Exit 0, 2 (refused) or 99 |
| `status` | SELECT and GET STATUS through the tool, one JSON document: the reader, the ATR if pcscd gives one, the protocol and the applet as the card sent them (`[0, 16]`, `[0, 2]`) and as a word (`0.16-0.2`), the tries, `seeded`, `setup_done`, and the slot: its id, kind, backend, manifest and the sha256 of it. No card: `ok: false` and what the tool said, exit 1 |
| `journey` | L1, on a card factory-fresh. The PIN is `journey.PIN` (`--pin` to say another of test material), the PUK the one `vsatochip.sh` sets, the words the public test vector of the stories: nothing is invented. A card set up already fails at SETUP and sends nothing (`control fresh`, or a new lane) |
| `transport` | L2, the card taken out and put back. The relay of the run listens on a socket of a temporary directory of its own (`--relay-socket` for one of yours, a short path: a Unix socket is named in 108 bytes) and is stopped at the end, whatever came |
| `evidence <out.json>` | `amperstrand.javacard.result/v1` from the records of the runs, in the order they ran: `{schema, slot: {id, manifest_sha256}, consumer: {repo, commit}, backend, level, steps: [{name, sw, ok, note}], result, transcript_sha256}`. `transcript_sha256` is the sha256 of the record files as they were written, one after the other; keep them beside the result. A result needs the manifest: it names its slot and its backend |
| `control <command>` | one command to the control socket, the reply printed; exit 0 on `OK`, 1 on `ERR` or no answer |

The exit code is 0 when what was asked passed, 1 when it failed (the steps that failed are
said), 2 when refused, 99 with no slot configured and none lent.

**A record** (`--record`) is one JSON object per line, written anew by the run that names it
(two runs are two records): a head (the checkout, its commit and whether it has changes not
committed, the tool and its sha256, the slot), then a step per line
with its level, its name, `ok`, `sw`, what the tool said (`stdout`, `stderr`) and its command.
`sw` is `9000` when the command of the tool succeeded (it stops at the first status word that
is not), the word in the error of the tool (`SW 9C06`, or the refusal the client named), and
`null` where no APDU was answered. No PIN, no PUK and no words are written: the arguments of
`setup` and `sign` say `<given>`. The evidence takes the steps alone, never what the tool said.

**The whole journey of the device** on the card of a lane, by hand: the relay of the tool on
the lane's reader, and the journey as it runs elsewhere, with `PCSCLITE_CSOCK_NAME` exported
for it (it needs the loopback built, `bitcoind`, and the repository's `.venv`):

```
export PCSCLITE_CSOCK_NAME=$JCSLOT_PCSC_SOCKET
$SATOCHIP_TOOL --reader "JCDK Simulator" serve --socket /tmp/satochip.sock &
python3 rust/board/tools/satochip_journey.py --socket /tmp/satochip.sock --provision --wrong-pin --wipe-device --out build/jcslot/device
```

## Tests

`rust/board/tools/test_jcslot.py` runs without a slot and reaches no pcscd: the socket of the
lane is a Unix socket of the test that answers nothing, the control socket a thread that
answers the contract, and `satochip-tool` a stand-in whose card is a file of state and whose
signatures are made with the private key of the public test vector. A directory of the test
stands in for `/run/javacard` and `/usr/share/javacard-slots` (`JCSLOT_LENT_ROOT`,
`JCSLOT_LENT_MANIFESTS`: the real ones are not read). With `JCSLOT_PCSC_SOCKET` set in the
environment, or on a host that lends a slot of itself (`/run/javacard/`: a job VM), the class
`TheRealSlot` runs against that slot instead: `check` and `status` ask the card nothing but
its status, the journey sets a factory-fresh card up, and `transport` takes the card out and
puts it back where a control socket is.
