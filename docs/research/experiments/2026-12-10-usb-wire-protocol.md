# The wire of Specter-DIY at a port of the Rust device: the codec against the oracle, and the port against both (2026-12-10)

Written at 17:45Z by the lane `vusb` (#138, the serial road; pull request #178), on ai-legion-small. The
evidence is in the directory beside this file: `oracle/transcript.txt` (what the legacy simulator wrote),
`port/transcript.txt` and `port/port.json` (what the port wrote for the same writes), `proof/` (both
devices asked the same questions, with the real wallet on the port), `readme-check.txt`, `sources.json`
(the commits, the oracle's binary, the tools, the hours) and the two scripts as they ran. Nothing in
it was edited.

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
  line, with no policy in it. It was written from the source and judged three ways: 24 unit tests
  (one per rule), the vectors, and the port.
- **The vectors** (`rust/board/device/tests/wire_vectors.json`): 31 cases. Each is a list of writes of at
  most 64 bytes, a pause after each, so that the oracle reads each one alone, as `usb.read(64)` gives
  it. What the oracle wrote back is kept read by read, with when it came; beside each exchange is the
  command the legacy's own rule gives for the writes (a near-verbatim transcription of `read_to_file`
  in the recorder, independent of the codec's reading). No answer in the vectors depends on a key:
  the cases are errors, `success`, the label, the empty answer, the framing of a long answer, and
  what the user's tap decides.
- **The port** is the loopback of the device crate with `--usb=<address>`: a TCP listener in its own
  thread, one connection at a time, whose bytes go through the codec; a command goes in as a request
  of the host on the console's path, with no confirm label. It is given the same writes.
- **The proof** asks both devices the same questions with the real wallet on the port
  (`--wallet=real`) and the test mnemonic on each. A private node of Bitcoin Core (v27.1, regtest)
  builds the transactions, reads the signatures from what each device signed, and takes the signed
  transaction to its mempool and a block, as the journeys do.

## Result

**1. The codec makes what the oracle made, in the 31 cases.** A command is ready after the write after
which the oracle acknowledged, the command is the one the legacy's rule gives, and the bytes written
are the oracle's (`rust/board/device/tests/wire.rs`). A codec with the order of its three ends
changed fails the first case. The cases hold the quirks of the legacy's source, each seen on the
oracle before it was written down:

| the writes | the commands the legacy takes | the line of `usb.py` |
|---|---|---|
| `getlabel\r` then `\n` | `getlabel`, then an empty one: two acknowledgements, two answers | :124, :141 |
| `hello\r\ngetlabel\r\n` in one read | `hello` alone; the rest is thrown away | :143-145 |
| `junk\r\n\r\ngetlabel\r\n` | `getlabel`: the doubled end starts over | :128-134 |
| `hello\r\r\r` | an empty command: the last `\r\r` starts over and the third `\r` ends | :129-141 |
| `getlabel\n\ngetlabel\r\n` | one command, `getlabel\n\ngetlabel`: `\r\n` is looked for first | :124-142 |
| `\r\n\r\n` alone | none: an empty command is under way | :135-139 |

**2. The port answers the same writes with the oracle's bytes in 21 of the 31 cases, and with a
known difference in the other 10** (`port/port.json`): 9 are the echo of a request no app knows
(finding 1 below), 1 is `getrandom` with the recorded wallet (below). No difference is new. The
same bytes are the acknowledgement and the place where it comes (the 30 cases that have one), the
empty answer, the start-over in each of its forms, the end read in two parts, `listwallets`
(`["Default"]`), the label before and after the user set it, the refusal of a label that is
nothing, a `setlabel` the user refuses, and the words of a mnemonic the user refuses
(`error: User cancelled`). The acknowledgement came 1 to 49 ms after the write that completed the
command on the oracle (median 9 ms) and in 3 ms or less on the port. A long answer was compared
with the real wallet (below): an `xpub` of 111 characters came from the port in a write of 64
bytes, one of 32 and the rest, as the codec writes a stream in pieces of 32.

**3. With the real wallet, the port answers the oracle on what a wallet asks** (`proof/proof.json`,
27 checks, all true):

| question | oracle | port |
|---|---|---|
| `fingerprint` | `73c5da0a` | the same, and the vector of the journeys |
| `xpub` at `m/84h/1h/0h`, `m/44h/1h/0h`, `m/49h/1h/0h`, `m/86h/1h/0h` | four `tpub…` of 111 characters | the same four strings |
| `sign <psbt>`, confirmed | a PSBT; Core finalizes it, its mempool takes it, a block holds it | a PSBT; Core finalizes it to the same transaction (`e3784922…` in the run recorded), its mempool takes it |
| `sign <psbt>`, refused | `error: User cancelled` | the same line |
| `getrandom 16` | 32 hex characters | 32 hex characters, another value (a shape, never a value that is compared) |
| an empty line | `ACK`, then an empty line | the same bytes |
| a doubled end and a command | the oracle's bytes | the same bytes |
| an unknown command | `error: Can't find matching app for this request:\n\n b''` | the same line with `b'hello'` (finding 1) |

**The wire confirms nothing by itself.** For a `sign` the acknowledgement came at once (5 ms after
the last write on the oracle, 1 ms on the port) and nothing else for 0.8 s, with the transaction on
the screen; the answer came after the tap (25 ms on the oracle; 390 ms on the port, which signs on
the host): the PSBT on `Confirm`, `error: User cancelled` on `Cancel`. A line that carries a confirm
label, the console's own line for a request of the host, is a request no app knows, and nothing is
signed. So too for `!fb`, `!identity`, `!wipe`, `quit`, a JSON line and `set_mnemonic`: the key stays
(`rust/board/tools/test_usb_wire.py`).

**4. A closed device answers `ACK\r\nerror: Device is locked\r\n`**, fresh or locked from its menu,
which is what the model answers since #147; the bytes are pinned and were not chosen here. The
oracle, before its first unlock, has no port open at all, and locked it reads nothing: its USB host
is disabled until the device is unlocked. Whether the port should be silent too is the owner's
decision (#149).

**5. Three findings of the port, each with its issue and its transcript.**

- **#176, the echo of a request no app knows.** The legacy writes the bytes that follow the first
  240 of the request (`stream.read(100)` after `maybe_import_mnemonic` read 240, `src/specter.py:645`,
  :707): `b''` for a short request. The port, and the spec model beside it (`python/specter_harness/
  spec.py:805`), write the first hundred bytes. The class of the answer is the same (a refusal).
- **#181, a high R in the signatures of the port.** Twelve transactions signed on both: seven give
  the same bytes; in the other five the port's R is of 256 bits and the oracle's never is (twelve of
  twelve low; four of twelve different in the run first reported). Both are valid. The legacy signs
  through embit's libsecp256k1, which takes the next nonce when R is high; the port calls
  rust-secp256k1's plain `sign_ecdsa` (`rust/wallet/src/psbt.rs:388`), and that crate keeps the
  renouncing in `sign_ecdsa_low_r`.
- **#182, the signed PSBT of the port keeps what the legacy's leaves out.** Core reads
  `non_witness_utxo` and `bip32_derivs` in the port's answer and not in the oracle's, which signs
  through a compressed view of the PSBT. The legacy's client copies the signatures into its own
  PSBT, so it works with either.

**6. One difference of the recorded answer, said and not fixed:** the recorded wallet (the stand-in
  the stories run with) answers `success` to `getrandom` with a valid count; its stories hold the two
  refusals alone (`-1` and `1001`). The real wallet answers the bytes, as the oracle does.

**7. The legacy's own client speaks to the port through a serial port.** `socat` bridges a
pseudo-terminal to the port; `SpecterUSBDevice` of `hwidevice.py` asks `getlabel`, `fingerprint`, an
unknown command and an empty one, and gets the oracle's answers (`readme-check.txt`, and
`test_the_legacy_serial_client_speaks_to_the_port_through_a_pty`).

**8. The firmware still builds and links for the board with the codec in the crate**: the release
build with the wallet is 1,677,828 bytes of text, 84 of data and 8,384 of `bss` (419,240 left in the
2 MiB of the flash), built plainly in the worktree; with the codec out of the crate the figures are
the same and no symbol of it is in the image, since the firmware does not call it yet. The figure is
this build's: the image depends on where it is built (the README of the board's tools, Traps).

## What this says, and what it does not

- It says: the framing of the legacy's USB host is reproduced from its source and held against the
  oracle's bytes; a process of the Rust device speaks it on a TCP port, with the console's commands
  apart; over that port nothing is confirmed without a tap; and on what a wallet asks, the real
  wallet of the port answers the legacy on the fingerprint, the account keys, a refusal, and a
  signature that is valid where it is not the same bytes.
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
`socat -d -d pty,raw,echo=0,link=/tmp/specter-usb tcp:127.0.0.1:8789` makes that address a serial
port at `/tmp/specter-usb`; the legacy's own client (`hwidevice.py` of the legacy tree, which needs
`pyserial` and `hwi` of PyPI) speaks to either, and the section "The wire of Specter-DIY on a port"
of `rust/board/README.md` says it with the commands. The device has to be unlocked, and a person has
to tap the panel (the console, here) for what needs the user. What is not there yet: the USB device
stack of the board's firmware, so the board's USB connector carries nothing of this wire (a unit
that needs the bench), and any wallet software tried against the port.

## Limits

- The proof signs transactions of one kind: one input, native Segwit, the account `m/84h/1h/0h`, built
  by Core. Not compared: multisig, Taproot, legacy inputs, `signmessage`, `showaddr`, `addwallet`, the
  words a host sends and the user confirms (which would change the key of the oracle).
- An answer that is an exception the legacy does not call its own (`error: Unknown error …`,
  `usb.py:173-178`) is not among the cases: its text is the simulator's, and a board prints another.
- Bytes that are not UTF-8 are read by the port as U+FFFD, one for a sequence; the oracle was not
  asked for any.
- One connection is served at a time: a host that holds its connection open holds every other.
- `getrandom` is a shape on each device, by rule: the values are never compared or kept as a
  reference (the vectors hold one recorded value of the oracle, and mark it as random).
- `tools/status.py` did not run on this host on 2026-12-10: the legacy's `f469-disco` submodule,
  where the harness takes embit, is not checked out under any of the reference roots. No number here
  comes from it; they come from the tests and from the files of this directory.

## How to reproduce

With the oracle tree at `$SPECTER_LEGACY_ROOT` (its `bin/micropython_unix` built), the `.venv` of the
repository made by `requirements.txt`, `hwi` in it for the client of the last test, `socat`, `cargo`
and `bitcoind`:

```
export PYTHONDONTWRITEBYTECODE=1 SPECTER_LEGACY_ROOT=$HOME/specte-virt/ref/simulator-root
# the oracle, in a namespace: the vectors (31 cases) and oracle/transcript.txt
~/specte-virt/bin/netns-exec env HOME=$HOME PATH=$PATH TMPDIR=/tmp/opencode/vusb/t $PWD/.venv/bin/python \
    rust/board/tools/usb_wire.py record --out docs/research/experiments/2026-12-10-usb-wire-protocol/oracle
# the port: the vectors against it, write by write
.venv/bin/python rust/board/tools/usb_wire.py replay --out docs/research/experiments/2026-12-10-usb-wire-protocol/port
# both, the real wallet on the port, Core judging: proof/proof.json
~/specte-virt/bin/netns-exec env HOME=$HOME PATH=$PATH TMPDIR=/tmp/opencode/vusb/t $PWD/.venv/bin/python \
    rust/board/tools/usb_wire.py prove --out docs/research/experiments/2026-12-10-usb-wire-protocol/proof
# the tests: the codec and the vectors in the crate; the port on a host
cd rust/board && cargo host-test -p specte-device
cd ../.. && .venv/bin/python -m unittest discover -s rust/board/tools -p 'test_usb_wire.py'
```

`make-the-evidence.sh` in the directory is the three commands as they ran; `usb_wire.py` beside it
is the tool as it ran (the tool of the tree is `rust/board/tools/usb_wire.py`). `record` checks every
case against what it means before it writes, and keeps the known differences a `replay --pin` wrote
before. A difference that is new makes `replay` and `prove` end with 1; `prove` ends with 0 while
every check holds, those that hold a known difference true as long as the difference is as said.
