# The wire of Specter-DIY at a port of the Rust device: the codec against the oracle, and the port against both (2026-12-10)

Written at 17:45Z by the lane `vusb` (#138, the serial road; pull request #178), on ai-legion-small; revised at
22:45Z after the first review of the pull request, and at 23:50Z after its second pass and the review of the
coordinator: a case and a test were added for an order of the ends that nothing pinned, a probe of the
console tool mended, and the receiver of the port given a limit. The numbers below are those of the
evidence as it was last made, on the final tree, under the memory ceiling (23:45Z to 23:50Z), with the
tool of the tree, whose copy beside the evidence is the same file. The evidence is in the directory beside
this file: `oracle/transcript.txt` (what the legacy simulator wrote), `port/transcript.txt` and
`port/port.json` (what the port wrote for the same writes), `proof/` (both devices asked the same
questions, with the real wallet on the port), `readme-check.txt`, `the-limit.txt` and `psbt-sizes.txt`
(the limit of a command on the port, and the sizes it is named by), `firmware.txt` (the two builds of the
firmware), `sources.json` (the commits, the oracle's binary, the tools, the hours) and the two scripts as
they ran. Nothing in it was edited.

## Question

The owner asked (2026-12-10): "For USB and serial communication, expose the actual device wire
protocol in the virtual environment. The legacy simulator already makes its USB protocol available
over TCP. Investigate an equivalent arrangement for the Rust application. Use virtual serial ports
where useful. Keep the developer console separate from the public wallet communication protocol.
Production communication must not bypass user authorization." And: "Do not claim Sparrow
interoperability before actually running Sparrow."

So: is the framing of the legacy's USB host reproduced from its source, does a port of the Rust
device speak it, and does it answer as the legacy does, byte for byte, where a byte can be compared?

## Method

- **The oracle** is the legacy simulator of the tree the stories were made on (`fa39eb7`, its unix
  binary with the application frozen: sha256 `38c55f9d…`, `sources.json`), run in a network namespace
  of its own (its three ports are fixed, and 8787 belongs to another project on this host). It is
  brought to its main menu with the test mnemonic of the stories, as the harness loads one.
- **The codec** is `rust/board/device/src/wire.rs`: the device side of `src/hosts/usb.py`, cited line by
  line, with no policy in it. It was written from the source and judged three ways: 30 unit tests (one per rule, six of the limit), the vectors, and the port.
- **The vectors** (`rust/board/device/tests/wire_vectors.json`): 32 cases. Each is a list of writes of at
  most 64 bytes, a pause after each, so that the oracle reads each one alone, as `usb.read(64)` gives
  it. What the oracle wrote back is kept read by read, with when it came; beside each exchange is the
  command the legacy's own rule gives for the writes (a near-verbatim transcription of `read_to_file`
  in the recorder, independent of the codec's reading). No answer in the vectors depends on a key:
  the cases are errors, `success`, the label, the empty answer, the framing of a long answer, and
  what the user's tap decides.
- **The port** is the loopback of the device crate with `--usb=<address>`: a TCP listener in its own
  thread, one connection at a time, whose bytes go through the codec; a command goes in as a request
  of the host on the console's path, with no confirm label, and a command may hold at most 1,048,576
  bytes on it (4c). It is given the same writes.
- **The proof** asks both devices the same questions with the real wallet on the port
  (`--wallet=real`) and the test mnemonic on each. A private node of Bitcoin Core (v27.1, regtest)
  builds the transactions, reads the signatures from what each device signed, and takes the signed
  transaction to its mempool and a block, as the journeys do.

## Result

**1. The codec makes what the oracle made, in the 32 cases.** A command is ready after the write after
which the oracle acknowledged, the command is the one the legacy's rule gives, and the bytes written
are the oracle's (`rust/board/device/tests/wire.rs`). Mutants of the codec, built to see that the
tests can fail: one with a line feed first among the ends fails the first case; one with the
carriage return and the line feed apart passed all the tests and all the vectors until the review
saw that nothing pinned that order, and fails the unit test and the recorded case added for it
(the last row of the table). The cases hold the quirks of the legacy's source, each seen on the
oracle before it was written down:

| the writes | the commands the legacy takes | the line of `usb.py` |
|---|---|---|
| `getlabel\r` then `\n` | `getlabel`, then an empty one: two acknowledgements, two answers | :124, :141 |
| `hello\r\ngetlabel\r\n` in one read | `hello` alone; the rest is thrown away | :143-145 |
| `junk\r\n\r\ngetlabel\r\n` | `getlabel`: the doubled end starts over | :128-134 |
| `hello\r\r\r` | an empty command: the last `\r\r` starts over and the third `\r` ends | :129-141 |
| `getlabel\n\ngetlabel\r\n` | one command, `getlabel\n\ngetlabel`: `\r\n` is looked for first | :124-142 |
| `\r\n\r\n` alone | none: an empty command is under way | :135-139 |
| `hello\n\ngetlabel\r` | one command, `hello\n\ngetlabel`: the carriage return is looked for before a line feed, so the doubled line feed does not start over | :124 |

**2. The port answers the same writes with the oracle's bytes in 21 of the 32 cases, and with a
held difference in the other 11** (`port/port.json`): 10 are the echo of a request no app knows,
held with #176 (finding 1 below), 1 is `getrandom` with the recorded wallet, held as a difference
of the stand-in (below). No difference is new. The same bytes are the acknowledgement and the place
where it comes (the 31 cases that have one), the empty answer, the start-over in each of its forms,
the end read in two parts, `listwallets` (`["Default"]`), the label before and after the user set
it, the refusal of a label that is nothing, a `setlabel` the user refuses, and the words of a
mnemonic the user refuses (`error: User cancelled`). The acknowledgement came in 18 ms at most after the write that completed the command on the oracle
(median 10 ms) and in 5 ms or less on the port. That a long answer goes in pieces of 32 bytes is
the codec's, held by its unit tests; what a socket shows is the kernel's segmentation, read by
read, which says nothing of the pieces.

**3. With the real wallet, the port answers the oracle on what a wallet asks** (`proof/proof.json`,
27 checks, all true):

| question | oracle | port |
|---|---|---|
| `fingerprint` | `73c5da0a` | the same, and the vector of the journeys |
| `xpub` at `m/84h/1h/0h`, `m/44h/1h/0h`, `m/49h/1h/0h`, `m/86h/1h/0h` | four `tpub…`, each read as an account key by the journey's reader | the same four strings |
| `sign <psbt>`, confirmed | a PSBT; Core finalizes it, its mempool takes it, a block holds it | a PSBT; Core finalizes it to the same transaction (`ad20ba76` in this run), its signature of a high R this time (#181); its mempool takes it |
| `sign <psbt>`, refused | `error: User cancelled` | the same line |
| `getrandom 16` | 32 hex characters | 32 hex characters, another value (a shape, never a value that is compared) |
| an empty line | `ACK`, then an empty line | the same bytes |
| a doubled end and a command | the oracle's bytes | the same bytes |
| an unknown command | `error: Can't find matching app for this request:\n\n b''` | the same line with `b'hello'` (finding 1) |

**The wire confirms nothing by itself.** For a `sign` the acknowledgement came at once (15 ms after the last write on the oracle, 1 ms on the port) and nothing else for 0.8 s, with the transaction on
the screen; the answer came after the tap (39 ms on the oracle; 389 ms on the port, which signs on the host): the PSBT on `Confirm`, `error: User cancelled` on `Cancel`. A line that carries a confirm
label, the console's own line for a request of the host, is a request no app knows, and nothing is
signed. So too for `!fb`, `!identity`, `!wipe`, `quit`, a JSON line and `set_mnemonic`: the key stays
(`rust/board/tools/test_usb_wire.py`).

**4. A closed device answers `ACK\r\nerror: Device is locked\r\n`**, fresh or locked from its menu,
which is what the model answers since #147; those bytes are pinned and were not chosen here. Two
things on a closed device are the port's, and are said here rather than left to be read as the
legacy's: (a) the empty command is answered `ACK\r\n\r\n` without the model being asked, as the
framing answers it on any device (`usb.py:70-73`); (b) the legacy, before its first unlock, has no
port open at all, and locked it reads nothing: its USB host is disabled until the device is
unlocked. Whether the port should be silent too is the owner's decision (#149).

**4b. A second way in is the port's.** The legacy has one cable: while a command is processed it
reads nothing, so a second command waits in the buffer until the first is done. It has a line
for a device that cannot take a command, `Device is busy` (`HostError`, `usb.py:67-68`), which
it raises only if it has no manager at all, and its loop never lets that happen (`update`
returns before reading while the manager is `None`, `:152-153`): the legacy never answers it.
The port has the console too. When a request of the console waits for the user and one comes on the
wire, the port answers the wire at once with `error: Device is busy`: the legacy's text, in a case
the legacy never has, where it would have let the command wait. That is a choice of the port (a
developer's console left on a screen should not hang a wallet), not a behaviour of the legacy; it
is held by a test, and it is for the owner to overturn.

**4c. A command on the port is bounded.** The receiver of the codec has no limit of its own
(`Receiver::new`: the legacy writes the command to a file on its card, `usb.py:117`, and has none),
and the port uses one (`Receiver::with_limit`, `examples/loopback/usb.rs`): a command may hold at
most 1,048,576 bytes, its end not counted. Past the limit the receiver says so at once, before any
end, keeps nothing, and drops what comes until the end of that command; that end starts over, with
what follows. The port acknowledges the command and answers `error: command too long`. The limit is
a choice of the port, named by its reason: the largest request of a host in the stories is 377
bytes; a PSBT grows by about 455 bytes of base64 for each of its inputs when each coin comes from a
transaction of a few outputs (100 inputs: 45,860; 300: 136,192; Bitcoin Core v27.1 on regtest,
`psbt-sizes.txt`), so the limit leaves room for seven times the PSBT of 300 inputs. Measured
(`the-limit.txt`): a client that sends 64 MiB with no end is answered in a second, and the bytes
resident of the device grow by 2060 KiB and stay there (12636 to 14696 KiB); with the limit taken
out of the port, the same test fails on what it measures: 66572 KiB more (12572 to 79144 KiB).
The port never closes a connection on its own.

**5. Three findings of the port, each with its issue and its transcript.**

- **#176, the echo of a request no app knows.** The legacy writes the bytes that follow the first
  240 of the request (`stream.read(100)`, `src/specter.py:707`, after `maybe_import_mnemonic` read
  240, `:650-653`): `b''` for a short request. The port (`rust/model/src/lib.rs:1806-1811`,
  `no_app_knows`), and the spec model beside it (`python/specter_harness/spec.py:805`), write the
  first hundred bytes. The class of the answer is the same (a refusal).
- **#181, a high R in the signatures of the port.** Twelve transactions signed on both. In this run six give the same bytes; in the other six the
  port's R is of 256 bits and the oracle's never is. In five runs (the one first reported in the
  issue, those kept in the history of this directory at 17:11Z, 19:03Z and 22:28Z, and this one)
  33 of 60 give the same bytes, and the port's R is high in every one of the other 27: just over
  half, as a signer that does not renounce a high R gives, where the oracle gave none in 60. Both
  are valid. The legacy signs through embit's libsecp256k1, which takes the next nonce when R is
  high; the port calls rust-secp256k1's plain `sign_ecdsa` (`rust/wallet/src/psbt.rs:388`), and
  that crate keeps the renouncing in `sign_ecdsa_low_r`.
- **#182, the signed PSBT of the port keeps what the legacy's leaves out.** Core reads
  `non_witness_utxo` and `bip32_derivs` in the port's answer and not in the oracle's, which signs
  through a compressed view of the PSBT. The legacy's client copies the signatures into its own
  PSBT, so it works with either.

**6. One difference of the recorded answer, said and not fixed:** the recorded wallet (the stand-in
  the stories run with) answers `success` to `getrandom` with a valid count; its stories hold the two
  refusals alone (`-1` and `1001`). The real wallet answers the bytes, as the oracle does. In the
  vectors it is held apart from the issues of the port: `replay --pin` takes an issue's number alone
  (`#NNN`), and a difference of the stand-in is held by `replay --stand-in "<why>" --only <case>`,
  which marks it for what it is; the tests hold every pin to one of the two.

**7. The legacy's own client speaks to the port through a serial port.** `socat` bridges a
pseudo-terminal to the port. `readme-check.txt` is the section of `rust/board/README.md` run as
written: `SpecterClient` of `hwidevice.py` reads `73c5da0a` through it.
`test_the_legacy_serial_client_speaks_to_the_port_through_a_pty` holds four queries of
`SpecterUSBDevice`: `getlabel`, `fingerprint`, an unknown command and an empty one, answered as the
oracle answers them.

**8. The firmware still builds and links for the board with the codec in the crate**: at this head (`main` at `10afdce` merged) the release build with the wallet is 1,705,444 bytes of text, 84 of
data and 8,384 of `bss` (391,624 left in the 2 MiB of the flash), built plainly in the worktree under
the board's profile (`opt-level = "s"`, `rust/board/Cargo.toml`). With the codec out of the crate the
figures are the same, and no symbol of `specte_device::wire` is in the image, since the firmware does
not call it yet (`firmware.txt`, beside this note: both builds). The figure is this build's, and it moved with `main`, not with this lane:
1,677,828 with `main` at `a4b6f86` merged, 1,705,444 with `main` at `37fb6b1` merged: the image depends on where it is built (the README of the board's tools, Traps).

## What this says, and what it does not

- It says: the framing of the legacy's USB host is reproduced from its source and held against the
  oracle's bytes; a process of the Rust device speaks it on a TCP port, with the console's commands
  apart; over that port nothing is confirmed without a tap; and on what a wallet asks, the real
  wallet of the port answers the legacy on the fingerprint, the account keys, a refusal, and a
  signature that is valid where it is not the same bytes. The console tool keeps the wire across a
  start-over of the device while a host holds its connection (a test; before the review the wire
  was lost then). A command on the port is bounded, and the memory of the device does not follow
  what a host sends (4c).
- It does not say that the port is the legacy on the wire: three findings above say where it is not.
- It does not say that Sparrow, Specter Desktop, HWI or any wallet on a computer talks to the port:
  **Sparrow was not run** (the owner's rule), and no wallet software was run against the port. The
  client of the tests is the legacy's own.
- It does not say anything of a board: the oracle is the simulator of the unix port, the port is the
  loopback on a host. The `pyb.USB_VCP` of a board may read in other chunks than a socket does; the
  codec takes the reads the transport gives it, as the legacy does, and what one read holds decides
  there too.
- The journeys and the story suites judge a signature by Core alone, so they cannot see finding 2.

## What a wallet on a computer needs to reach the port over this wire

A serial port or a socket that speaks the legacy's framing: `python3 rust/board/tools/loopback_console.py
--real --usb 127.0.0.1:8789` puts the wire of one device on `127.0.0.1:8789` (any free address), and
`socat -d -d pty,raw,echo=0,link=$D/specter-usb tcp:127.0.0.1:8789`, with `D` a temporary directory,
makes that address a serial port; the legacy's own client (`hwidevice.py` of the legacy tree, which
needs `pyserial` and `hwi` of PyPI) speaks to either, and the section "The wire of Specter-DIY on a
port" of `rust/board/README.md` says it with the commands. A command may hold at most 1,048,576 bytes on the port; a longer one
is answered `error: command too long`. The device has to be unlocked (a fresh
one answers `error: Device is locked`), and a person has to tap the panel (the console, here) for
what needs the user. What is not there yet: the USB device stack of the board's firmware, so the
board's USB connector carries nothing of this wire (a unit that needs the bench), and any wallet
software tried against the port.

## Limits

- The proof signs transactions of one kind: one input, native Segwit, the account `m/84h/1h/0h`, built
  by Core. Not compared: multisig, Taproot, legacy inputs, `signmessage`, `showaddr`, `addwallet`, the
  words a host sends and the user confirms (which would change the key of the oracle).
- An answer that is an exception the legacy does not call its own (`error: Unknown error …`,
  `usb.py:173-178`) is not among the cases: its text is the simulator's, and a board prints another.
- Bytes that are not UTF-8 are read by the port as U+FFFD, one for a sequence; the oracle was not
  asked for any.
- One connection is served at a time: a host that holds its connection open holds every other.
- A command on the port is bounded at 1,048,576 bytes (4c). The receiver of the codec itself has no
  limit of its own, as the legacy's file has none: `Receiver::new` is for where the legacy's
  behaviour is replayed, and for nothing a host can reach. The unit that puts the wire on a board
  chooses its own limit there (the console's `LineReader` drops a line over 4,096 bytes, and the
  heap of the board is 14.5 MiB, 1.5 MiB of it in use after the model is built); that unit needs
  the bench.
- `getrandom` is a shape on each device, by rule: the values are never compared or kept as a
  reference (the vectors hold one recorded value of the oracle, and mark it as random).
- `tools/status.py` did not run on this host on 2026-12-10: the legacy's `f469-disco` submodule,
  where the harness takes embit, is not checked out under any of the reference roots. No number here
  comes from it; they come from the tests and from the files of this directory.

## How to reproduce

With the oracle tree at `$SPECTER_LEGACY_ROOT` (its `bin/micropython_unix` built), the `.venv` of the
repository made by `requirements.txt`, `hwi` in it for the client of the last test, `socat`, `cargo`
and `bitcoind`; on ai-legion-small since the reboot of 21:52Z every build and test under
`~/specte-virt/lanes/bounded.sh`, with `CARGO_BUILD_JOBS=4`:

```
export PYTHONDONTWRITEBYTECODE=1 SPECTER_LEGACY_ROOT=$HOME/specte-virt/ref/simulator-root TMPDIR=$HOME/specte-virt/lanes/vusb-scratch/tmp
EV=docs/research/experiments/2026-12-10-usb-wire-protocol
# the oracle, in a namespace: the vectors (32 cases) and $EV/oracle/transcript.txt
~/specte-virt/bin/netns-exec env HOME=$HOME PATH=$PATH TMPDIR=$TMPDIR $PWD/.venv/bin/python \
    rust/board/tools/usb_wire.py record --out $EV/oracle
# the port: the vectors against it, write by write
.venv/bin/python rust/board/tools/usb_wire.py replay --out $EV/port
# both, the real wallet on the port, Core judging: $EV/proof/proof.json
~/specte-virt/bin/netns-exec env HOME=$HOME PATH=$PATH TMPDIR=$TMPDIR $PWD/.venv/bin/python \
    rust/board/tools/usb_wire.py prove --out $EV/proof
# the tests: every target of the board's workspace; the tools, the port among them
cd rust/board && cargo host-test
cd ../.. && .venv/bin/python -m unittest discover -s rust/board/tools -p 'test_*.py'
```

`make-the-evidence.sh` in the directory is the three commands as they ran; `usb_wire.py` beside it
is the tool as it ran (the tool of the tree is `rust/board/tools/usb_wire.py`). `record` checks every
case against what it means before it writes, and keeps the differences held before whose oracle's
answer did not change. A difference is held by `replay --pin #NNN --only <case>` when it is an
issue of the port: an issue's number alone is taken there, any other text is refused. By
`replay --stand-in "<why>" --only <case>` it is held as the recorded stand-in's, marked so and
never counted as an issue; the word is the operator's, and nothing in the tool checks that the
difference is the stand-in's (in the proof the real wallet answers `getrandom 16` with 32 hex
characters, as the oracle does). A
difference that is new makes `replay` and `prove` end with 1; `prove` ends with 0 while every check holds, those that hold a known difference true as long as
the difference is as said. The test of the limit of the port is `TheLimitOfThePort` in
`test_usb_wire.py`; its mutant is the port built with `Receiver::new()` in place of
`Receiver::with_limit(LIMIT)` in `examples/loopback/usb.rs` (`the-limit.txt`).
