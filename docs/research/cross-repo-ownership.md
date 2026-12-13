# Where a capability should live: the repositories of the organization, read side by side

Research notes for specte-rs, collected 2026-12-13 (lane `w16:p5X`). Eight repositories
were read where they stood, none was changed for this note. It is a **proposal with
defaults**: which repository should own which capability, what the first step would be,
and what happens where the owner says nothing. The decision is the owner's.

How to read it:

- Every line number is the one at the commit named in the table below. A claim marked
  *(audit)* was read by a read-only audit and its line was not written down; a claim
  marked *(inference)* is a conclusion, not something a file says.
- "Moves" means: the same code, taken out of where it is and put behind a crate boundary,
  with the tests of today. Nothing here asks for a rewrite.
- One rule from the mission runs through all of it, and is why several rows end in "nothing
  moves now": a crate is cut out when a second consumer asks for it, not before
  (`AGENTS.md`, "Ecosystem-first engineering"; `docs/playbook/README.md`, D13).

## 0. What was read

| Repository | Commit | License (as the tree says) | Used for |
|---|---|---|---|
| specte-rs | `45635fd` (`main`, 2026-12-13) | MIT (`rust/Cargo.toml:8`) | the port |
| gm65-scanner | `bf24ff1` (`main`) | MIT OR Apache-2.0 (its manifest) | the driver of the scanner module |
| embassy-stm32f469i-disco (async BSP) | `0b1b5cc` | MIT OR Apache-2.0 (`Cargo.toml:6`) | the board |
| stm32f469i-disc (sync BSP) | `3978d91` | 0BSD (`Cargo.toml:23`) | the board, blocking |
| nt35510 | `e3a6bfe` | 0BSD (`Cargo.toml:6`) | the panel controller |
| micronuts | `1d42e1f` | 0BSD (`Cargo.toml:18`) | a second wallet on the same board |
| microfips | `5a61bb2` | MIT (`Cargo.toml:6`) | a FIPS build on the same board |
| specter-diy | `fa39eb7` | the legacy firmware | the oracle |
| ccid-firmware-rs, bolty-rs, ifd-modemifd, nucula, pysatochip, seedkeeperport-study | as cloned 2026-12-13 | see section 3 | smartcard, read for evidence |

## 1. The table

| Capability | Where it is today | Proposed owner | First step | Default, where the owner says nothing |
|---|---|---|---|---|
| Pins, clocks, the panel, the touch controller, SDRAM | each firmware for itself; the BSP gives `Board::try_new`, which nobody calls | the BSP, with hardware-free cores tested on the host | SDRAM partitioner, then the RNG core | nothing moves; the USART6 wiring of #350 stays in the firmware |
| The scanner module (GM65, M3Y) | `gm65-scanner`, used by micronuts and, since #350, by specte-rs | `gm65-scanner` | landed: Amperstrand/gm65-scanner#120 | keep as it is |
| QR payload codecs (Text, Legacy BC-UR, Crypto-psbt) | `rust/qr-encode` of specte-rs, with the legacy's frames as its oracle | `specte-qr-encode`, as a crate of its own when a second consumer asks | say in the scanner crate that it does not decode (Amperstrand/gm65-scanner#118) | one consumer: stays a workspace crate |
| What a scanned frame becomes on the device | `rust/board/device/src/scanner.rs` + `rust/model/src/qrhost.rs` | specte-rs | none | stays |
| Smartcard APDUs, channels, the virtual card | `rust/smartcard` of specte-rs; four protocol implementations across the organization | a small permissive crate for the APDU shape and the vpicc framing; each applet protocol apart | a table of the three response shapes, in `rust/smartcard` | nothing is cut out; one consumer |
| The wallet core | `rust/wallet` of specte-rs, portable already | `specte-wallet`, re-cut from `main` | feature-gate the modules of the legacy's shape | stays until #54 and #56 are done |
| Drawing on the 480x800 panel | three copies: `specte-render`, `micronuts-app`, the example of the scanner crate | a `no_std` drawing crate (canvas, text, a painter of codes) | none before a second consumer | nothing moves |
| The card (SD, FAT) | `rust/board/card` of specte-rs, the only one | `specte-card`, on the traits of `embedded-storage` | adopt the traits, keep the tests of the power loss | nothing moves before a run on a board (#39) |
| Hardware-in-the-loop runs | each repository's own scripts, four ways to flash and three to say "no board" | a test stays with its firmware; the seat, the word and the record could be one | adopt `77 BLOCKED` and the manifest | nothing moves |

## 2. Capability by capability

### 2.1 The board

**What the BSP gives.** `Board::try_new(p: Peripherals, hint)` takes every peripheral the
HAL hands out and gives back a board whose free pins are USART6 and nothing more
(`embassy-stm32f469i-disco/src/board.rs:85`, `:48`, `:50`). No consumer calls it, and each
firmware takes the peripherals itself *(audit)*; the board is more than the BSP knows
*(inference)*.
What the BSP lacks *(audit)*: SDIO/SDMMC (its issue #18), an API for the generator of the
chip, a way to say how the SDRAM is split, a second buffer to swap, a readback of the panel,
helpers for the two UARTs, and host tests (`test = false` in its manifest).

**What specte-rs does for itself** (`rust/board/firmware/src`): the console on USART3
(`main.rs:367`), the split of the SDRAM into the panel and the heap (`main.rs:395`), the
touch controller on I2C1 (`main.rs:431`), the readback of the panel (`main.rs:299`), the
generator of the chip through the metapac (`entropy.rs:21`), the digest of the image by the
CRC unit (`image.rs:48`, `:72`), the slot of the card (`slot.rs`), and a writer for panics.

**Defects the reading found, across the consumers** *(audit unless a line is given)*:

- The green LED (PG6, on when low: `main.rs:388`) is started lit in two other firmwares
  (`microfips/crates/microfips/src/main.rs:158`, the example
  `baud_probe.rs:254` of the scanner crate): whether that is a defect or a choice is for
  a look at the board, and one line of the BSP would end the question.
- The log of micronuts on USART3 uses PD9/PD8, which the SDRAM of this board also uses.
- The document of the BSP on pins leaves out PB10/PB11 (the console of the ST-LINK) and
  PG2 (the detect of the card).
- `nt35510` is pinned at three revisions across the consumers, and a `[patch.crates-io]`
  in the example of the scanner crate does not reach a git dependency *(inference from the
  manifest)*.
- The generator of the chip has four implementations that differ: raw registers here, the
  `Rng` of embassy in microfips, a hash on the words in micronuts, and the test on target
  of the BSP. The wait for a word here is in raw ticks, so it changes with the rate of the
  tick *(audit; `rust/board/device/src/entropy.rs`)*.

**Proposal.** The BSP owns what every firmware on this board needs to *start*: pins,
clocks, SDRAM, the panel, the touch controller, the card's socket, and the two UARTs. What a
firmware *decides* stays with it: what to do when the SDRAM fails its probe, what the image
says of itself, how long to wait for a word of the generator, and every security policy.

In the BSP, as cores without hardware, tested on the host as `specte-device` is:

1. the partitioner of the SDRAM (the panel first, then the heap, in one place with the
   figures of the panel's timings);
2. the health of the generator: a fill is whole or not at all, zero words refused, the wait
   in ticks of embassy whatever the rate *(review the errata of the chip for the RNG
   before anything moves, as the mission asks)*;
3. the handshake of the card (`rust/board/device/src/slot.rs` today, 11 tests): it is a
   mailbox between a task and the model, and the next firmware with a card wants it;
4. a readback of the panel that prints nothing unless asked.

**Default.** Nothing moves now. The pin `1c0dd34` that every consumer names is the tree of
`0b1b5cc` byte for byte where it matters *(audit: `git diff 1c0dd34..0b1b5cc -- src
Cargo.toml` is empty)*, so a bump is free and brings nothing.

### 2.2 The scanner and the codes

**Today.** `gm65-scanner` owns the protocol of the module, the ladder of the bauds and the
path a code takes to the host; micronuts uses it on the same board (`Cargo.toml:43`,
`firmware/src/hardware_impl.rs:153`), and specte-rs with #350, open as this is written
(`rust/board/firmware/src/gm65.rs`). Its decoder classifies a payload, and knows Cashu (`decoder.rs:23`); for UR it
looks for `ur:` in lower case only (`decoder.rs:16`), wants four segments (`:136`), and
keeps its fragments in a vector as long as the fragment says (`:221`), so none of the
frames the legacy shows for a PSBT is one for it (Amperstrand/gm65-scanner#118).

The codecs of the legacy's three forms are in `rust/qr-encode` of specte-rs, and their
oracle is the legacy itself: `rust/qr-encode/tests/support/legacy_frames.rs` holds what
`src/qrencoder.py` and `src/hosts/qr.py` of `specter-diy` showed, frame by frame.

A correction for the survey of prior art: `docs/playbook/prior-art.md:66` says "Adopt"
for the driver of the scanner and is right; `:68` says "Adopt" for the decoder of UR v1 of
the same crate, and that decoder takes none of the legacy's frames. The codec to adopt is
`specte-qr-encode` (`rust/qr-encode/src/legacy_bcur.rs`), which has them as its tests.

**Proposal.**

- The *input* of the scanner (the UART, the ladder, the read, what happens to a code too
  long) is the scanner crate's, and nothing else's: Amperstrand/gm65-scanner#119 and #120
  are of that line, and the firmware of specte-rs drops its own arm for it when #120 is
  pinned.
- The *payload* is not. The scanner crate should recognize a UR fragment whatever the case
  of its scheme and say of it the type, the sequence and the length, and decode none of it
  (the comment on Amperstrand/gm65-scanner#118 says the direction).
- `specte-qr-encode` becomes a crate of its own when a second consumer wants the codes of
  the legacy: the assembler of micronuts (`scanflow.rs`, *(audit)*) would be that consumer.
  Before that it stays what it is, a workspace crate with 2,331-byte codes at its top end
  and its limits held against every frame (#312).
- The bounds of a scan (`rust/model/src/qrhost.rs:51`, `:57`), the screens a scan goes
  through, and what a PSBT means to a host are the port's, and are never in a shared crate;
  neither is Cashu: `PayloadType::CashuV4` (`decoder.rs:23`) is the domain of one consumer
  in the crate of all.

**Default.** As #350 does: the driver from the crate, the codecs from the port.

### 2.3 The smartcard

**Today.** `rust/smartcard` of specte-rs depends on the model in one line
(`rust/smartcard/src/keystore.rs:28`): `CardKeystore` is the model's `Smartcard` over a
card. The rest (the APDU, the channel, the client, the data of a card, the virtual card)
knows no model *(audit)*.

The organization has four implementations of the Specter channel (a Java applet, a Python
client, the Python model, this one) and the same APDU encoded three ways in Rust; a secure
channel is four different protocols (Specter, Sato, NTAG424, GlobalPlatform), which share
primitives and nothing else *(audit)*. The simulators disagree with each other: a secure
message that fails is `6A80` with a lock in the applet, `6985` in the virtual card here,
`6984` in the Python model, and none was recorded on a real card *(audit)*. The control
bytes of the virtual reader agree in value and differ in name in one driver *(audit)*.

**Proposal.** One small permissive crate for what has no policy in it: an APDU with its
encoding, a response with its **three shapes kept apart as three types** (a status word of
two bytes; two bytes side by side; a tail that is the data), and the framing of the virtual
reader. The protocols of the applets stay apart from each other and from it, as the mission
asks: Specter, Satochip, SatoCash, Seedkeeper and NTAG424 are not one protocol and must not
be made to look like one. The channel of Specter stays in `rust/smartcard` until a second
consumer that may take MIT code exists.

**Default.** Nothing is cut out (one consumer). The table of the three shapes goes into
`rust/smartcard/README.md`, so that the next reader does not merge them by accident.

### 2.4 The wallet core

**Today.** `rust/wallet` is `no_std` with `alloc`, depends on no model crate, and carries
2,333 vectors of four sources with the ledger of its 13 deviations that stay
(`rust/wallet/README.md:235`). What is Specter's policy is not in it: it is behind `Crypto`
(`rust/model/src/crypto.rs:396`).

**Proposal.** Take it out unchanged and cut it again from `main`: the branch that was set
aside for it (`amperstrand/specter-wallet-core` at `0d941d8`) is 5,175 lines behind and has
neither the signing nor BIP-85 *(audit)*. Before a second consumer: a feature for the
modules that have the shape of the legacy rather than of the standard, and a trial of a
crate for SLIP-0132 in place of the one here *(audit)*; the gap of the dependency is the
README's own (`rust/wallet/README.md:254`).

**Default.** Stays. The port's milestones (#54, #56) do not wait for it, as the mission
asks.

### 2.5 Drawing on the panel

**Today.** Three crates draw the same 480x800 panel with embedded-graphics 0.8 and
`qrcodegen-no-heap` (`rust/model/Cargo.toml:20`, micronuts `Cargo.toml:47`): `specte-render`
here, the display of micronuts, and a utility of the scanner crate's example *(audit)*.
Each has its own framebuffer, its own way to cut a line of UTF-8 short, and its own painter
of a code.

**Proposal.** A `no_std` crate for the four pieces that decide nothing: the color, the
canvas, the text with its cut, and the painter of codes. What is on a screen stays with the
model (`draw.rs` is the view model).

**Default.** Nothing moves: the three copies are three consumers of a crate that does not
exist, and the first consumer has to ask.

### 2.6 The card

**Today.** `rust/board/card` is the only stack of a card among the firmwares *(audit)*: a
block device (`rust/board/card/src/blocks.rs:15`), a cache of one block, and a FAT volume
(`rust/board/card/src/fat.rs:112`) that saves through a temporary file and a rename, over `fatfs` 0.4.0. Its
tests are of the host (FAT12, 16 and 32, cuts at a power loss, a round trip with the DOS
tools); none of it ran on a board (#39).

**Proposal.** The seam of a block device is a trait the ecosystem already has:
`embedded-storage`, and the one embassy-stm32 0.6 already implements for its storage
device *(audit)*. Taking that trait at the boundary is the first step, and it costs the
tests nothing.

**Default.** Nothing moves before a run on a board: a stack of a card that never held a
card is not something to share yet.

### 2.7 Testing against hardware

**A census, not an audit** (2026-12-13: the head of each script, and nothing run):

| Repository | What runs on a board | How it finds the board | What it says when the board is not there |
|---|---|---|---|
| the async BSP | `run_hil.sh`: 26 tests through probe-rs, 4 suites of examples over RTT, 2 suites over USB CDC (`run_hil.sh:5-7`) | a USB serial port, which `--find` looks for | exit code 2, "prerequisites missing" (`run_hil.sh:20`) |
| gm65-scanner | `make test-sync` and `test-async` (`Makefile:59`, `:66`): flash, then a test of the protocol over the CDC port; `make test-device` (`:75`): build, flash, test, a report; `make test-qr-loopback` (`:80`): a display shows a code in front of the module, and the image of the wallet is put back after | the helpers of its example, which have a step to recover the USB of the host (`make recover`, `Makefile:113`) | a step that fails; no code of its own was seen |
| micronuts | `scripts/test_hw_qr_scanin.sh`: the one step by hand is to aim the scanner at a code; `test_hw_swap_gate.sh`, `test_hw_nvs_keyset.sh` beside it | the CDC device | exit code 77, `BLOCKED` |
| microfips | a daemon of the bench (`scripts/run_lab_daemon.sh`) and a registry of devices (`device-registry.json`), with `labgrid/` | its registry | not read |
| specte-rs | the journeys of the board (`rust/board/tools/journey.py`), the queue of firmwares (`hw_worker.py:386`, `--as`: "the signed name of the hold"), and a manifest of a run (`tools/manifest.py`) | a seat of the bench, asked by name (#39) | "not run", never a pass (`docs/coordination/OBLIGATIONS.md:78`) |

**What the census says** *(inference)*: four repositories put the same image on the same
board four ways (probe-rs, st-flash, the helpers of the example, labgrid), and say "no
board" three ways (2, 77, "not run"). The policy of the host says the one who holds a seat
is the coordinator of labgrid on `ai-legion`; two repositories keep a registry of devices
of their own.

**Proposal.** Not a framework of tests: a test stays with the firmware it tests. Three
things could be one:

1. the seat, asked of the coordinator of labgrid by name, never of a registry of a
   repository;
2. the answer when the board is not there: one code and one word (the `77 BLOCKED` of
   micronuts is the best of the three, because a tool can tell it from a failure);
3. the record of a run: the manifest of specte-rs says what ran, on which board, which
   image and by which digest; a run on a board is evidence in a ledger only with those.

**Default.** Nothing moves; the census is this table.

### 2.8 One crate at two versions

Read in the lock files (2026-12-13), no line to cite but the files
(`micronuts/Cargo.lock`, `rust/Cargo.lock` and `rust/board/Cargo.lock` of specte-rs):

| Crate | micronuts | specte-rs |
|---|---|---|
| `base64` | 0.21.7, 0.22.1, 0.23.1 | 0.21.7, 0.22.1 |
| `bitcoin_hashes` | 0.14.101, 1.2.0 | 0.14.101, 1.2.0 |
| `minicbor` | 0.25.1, 2.3.0 | 2.3.1 |
| `heapless` | 0.8.0, 0.9.3 | one, in the lock of the board only |
| `ur` | 0.5.2 | `=0.5.2` (`rust/qr-encode/Cargo.toml:15`) |

Each pair costs the image its bytes twice, and two codecs of Base64 in one firmware are
two places for one bug. The pairs are chosen by no one here: they are what the crates
around them want *(inference: `bitcoin` 0.32 for the 0.14 of the hashes, `ur` 0.5.2 for
the 1.2; `cargo tree -i <crate>` in each workspace says which dependency asks for
which)*. So the first step is not an edit of a manifest: it is the gap of a dependency
that the README of the wallet already records, `rust-bitcoin` 0.32.102 refusing the Upub
(`rust/wallet/README.md:254`), and with it the versions its neighbours want. That a newer
`rust-bitcoin` closes it is this note's guess, not the README's.

**Default.** Nothing by hand here: a `[patch]` or a pin forced onto a crate that wants
another version is the kind of local-path patch the mission forbids in what merges.

## 3. Licensing, in one table

| Repository | License | May its code go into an MIT crate? |
|---|---|---|
| specte-rs, microfips | MIT | yes, with the notice |
| gm65-scanner, the async BSP | MIT OR Apache-2.0 | yes |
| micronuts, the sync BSP, nt35510 | 0BSD | yes |
| ccid-firmware-rs | GPL-2.0-or-later (its `LICENSE`) | **no**: read for evidence, never copied |
| bolty-rs | GPL-3.0 (its `LICENSE`) | **no** |
| ifd-modemifd | LGPL-2.1 or later *(audit)* | **no** |
| pysatochip | LGPL-3.0 *(audit)* | **no** |
| nucula, ccid-vjavacard, seedkeeperport-study | no license file *(audit)* | not until the owner of each names one |

A crate for the smartcard must not live in a repository under the GPL: the permissive
crate of section 2.3 has to be born in a permissive repository.

## 4. What the session did with this

- Amperstrand/specte-rs#350: the firmware reads codes through the scanner crate, and what a
  frame becomes is the device's, tested on the host (section 2.2, as the default says).
- Amperstrand/gm65-scanner#119 and #120: a code longer than the reader's buffer wedged the
  reader until the scanner was made anew; the fix is on its `main` road, with the three
  tests that were red.
- Amperstrand/gm65-scanner#118: a comment on what the consumer decided about the decoder.

## 5. The limits of this reading

Read-only; nothing ran on a board; the lines marked *(audit)* come from audits that wrote
down a path and not always a line. The three simulators of the smartcard were compared
through what the audits read of them, not run against each other. The runs on hardware are
a census of the heads of scripts, not an audit: none of them was run, and what microfips
says when its board is absent was not read (section 2.7). The private-key audit of
`seedkeeperport-study` was not opened: it is not this note's to read.

## Steal these five

1. From micronuts, the newtype that gives a UART the switch of a baud
   (`firmware/src/hardware_impl.rs:153`), already in `rust/board/firmware/src/gm65.rs`:
   when the BSP has a helper for a UART, both go. **It changes:** the firmware of the board.
2. From the BSP, one place that knows the pins (`src/board.rs:48`), and the document of pins
   beside it: the table of `rust/board/README.md` should be its copy, not its twin.
   **It changes:** the docs of the board.
3. From the scanner crate, a driver tested with mock UARTs and no hardware
   (`crates/gm65-scanner/src/driver/test_helpers.rs`): the readback of the panel has no such
   test. **It changes:** the tests of `specte-device`.
4. From the wallet crate, a ledger of the deviations that stay (`rust/wallet/README.md:235`),
   for every crate that is shared: the three shapes of a response are its first entries.
   **It changes:** `rust/smartcard`.
5. From the ecosystem, the trait it already has for a block device (`embedded-storage`) at
   the seam of the card. **It changes:** `specte-card`.

## Open questions

- Is a classifier that decodes nothing what the scanner crate wants to be
  (Amperstrand/gm65-scanner#118)?
- Which firmware is right about the green LED, and do the others mean to start lit?
- Who is the second consumer of the wallet core, and does it want `rust-bitcoin` 0.33?
- Is a crate for the APDU wanted before a second consumer exists, with the GPL repositories
  beside it?
- Which code and which word says "no board" everywhere, and who adopts it first?
