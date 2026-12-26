# Workflows: what a user does with the device

Read at `main` `2dafb20`, on 2026-12-14. Everything here runs on a computer, on the device
application of this tree, in regtest, with the public test vector of the stories. The
pictures are the panel as the renderer drew it on a loopback on 2026-12-13, taken with
`rust/board/tools/fb.py` and by `journey.py --journey qr-sign`, and never edited: they are
not photographs of a board. What is proven where is in `docs/capabilities.md`.

## Quick start: the device in a window

```
uv venv .venv --python /usr/bin/python3 && uv pip install --python .venv/bin/python -r requirements.txt
export CARGO_TARGET_DIR=$PWD/build/cargo-target
cd rust/board && heavy cargo host-run -p specte-device --example window -- regtest --scale 1
```

A window of 480 by 800 opens, the size and the pixels of the panel of the board. The mouse
is the finger. The device asks for a PIN; choose one, confirm it, and you are at its menu.
It has the real wallet. When the window closes the device forgets everything.

## Quick start: the device on the command line

The loopback is the same device with its console on standard input and output:

```
cd rust/board && heavy cargo build -p specte-device --example loopback --target x86_64-unknown-linux-gnu
export SPECTE_LOOPBACK=$PWD/build/cargo-target/x86_64-unknown-linux-gnu/debug/examples/loopback
printf '!identity\n' | $SPECTE_LOOPBACK regtest
```

Then send it the lines of `docs/development.md`, "A session, line by line". To see what it
shows, ask for the picture of its panel:

```
.venv/bin/python rust/board/tools/fb.py --loopback --out panel.png
```

## The first start: a PIN, then a key

<img src="images/pin.png" alt="Choose your PIN code" width="240">

The device asks for a PIN twice. With the PIN set it opens its menu without a key:

| entry | what it does |
|---|---|
| `Generate new key` | makes a key on the device, and shows its words |
| `Enter recovery phrase` | types the words of a key the user already has |
| `Import recovery phrase` | takes the words by QR code or from a file of the card |
| `Load key` | opens the list of saved keys to load one back (on the loopback with `--flash=<image>`, loads keys sealed on internal flash without typing words, #391) |
| `Device settings` | the settings of the device |

With a key:

<img src="images/main-menu.png" alt="The menu with a key" width="240">

| entry | what it does |
|---|---|
| `Wallets` | the wallets of the device: their addresses, their type, a rename, a deletion |
| `Master public keys` | the master public key of the single key or of the account, as a code on the panel or saved to the card, in the forms of Specter, Coldcard and Blue Wallet |
| `Deterministic derivation (BIP-85)` | words, a WIF, an xprv or raw bytes derived from the key |
| `Scan QR code` | a request of the host by the camera: a PSBT to sign, a wallet to register |
| `Open SD card file` | a request of the host by the card |
| `Lock device` | locks, until the PIN is entered again |
| `Settings` | the settings of the device |

The wallet `Default` is made with the key, as the legacy makes it on its first start.

**A real secret is never typed into any build of this tree.** The device is research; the
words of every example are the public test vector, whose key is known to everybody.

## Sparrow by the card

What ran end to end on 2026-12-12 (`docs/research/experiments/2026-12-12-sparrow-card/`,
#271): Sparrow Desktop 2.5.7, Bitcoin Core v27.1.0 in regtest, a card that is an image in a
file, and the loopback with `--sd=<card.img>`. The same six steps are the ones a user takes
with a board and a card in its slot.

1. **The device makes its key and writes the export of its account on the card.** Main menu,
   `Master public keys`, `Single key`, `Save to SD card`. The alert says `Saved!` and the
   name of the file: `Extended public key is saved to the file: 73c5da0a-84h-1h-0h.txt`.
2. **Sparrow imports that wallet from the card.** File, Import Wallet, "Specter DIY",
   `Import File...`, the file on the card; `Native Segwit (P2WPKH) HD`; Import; Create
   Wallet; No Password.
3. **Bitcoin Core funds it, and Sparrow builds a transaction and saves the PSBT on the
   card.** Send, the amount and the address, Create Transaction, Finalize Transaction, File,
   Save PSBT, `As Base64...`, onto the card.
4. **On the device: `Open SD card file`.** The list of the files of the card:

   <img src="images/sd-list.png" alt="The list of the card" width="240">

   Every file is a button under the header of its kind, and a kind with no file on the card
   says so (`.JSON FILES - NO FILES`). The frame was read from the loopback on 2026-12-13
   with the card of this step (`docs/research/experiments/2026-12-13-sd-select-file/`).
   Until #341 the panel drew the headers and `Cancel`, and no file.

   The file picked, the review, `Confirm`:

   <img src="images/transaction-review.png" alt="The review of the transaction" width="240">

   The inputs (what is spent, and from which wallet), the outputs, the fee, and
   `Show detailed information` for the two pages of the legacy. A review longer than a
   screen is read by a slide. `Confirm` is pressed by holding it (#535); while a finger
   holds it, ten blocks light up one by one across the top of the screen, under the bar
   of the network, where the finger cannot hide them (#540). The frame is as the renderer
   drew it on the host, all ten lit (not a frame of the board):

   <img src="images/hold-to-confirm.png" alt="The review while Confirm is held, all ten blocks lit at the top" width="240">

   Then the prompt:

   <img src="images/signed-saved.png" alt="Saved, and the offer of a code" width="240">

   The signed PSBT is a file next to the one it came from: `sparrow.signed.73c5da0a.psbt`.
5. **Sparrow loads the signed file from the card and broadcasts it.** Load Transaction, the
   file on the card; Broadcast Transaction.
6. **Bitcoin Core judges.** The transaction is in the mempool, then mined: the transaction
   Sparrow broadcast was byte for byte what Core's `finalizepsbt` made of the file the
   device wrote.

Two things to know about Sparrow 2.5.7:

- The device writes a second file, with every account of the key
  (`specter-diy-<fingerprint>-0-all.txt`). Sparrow refuses that one under "Specter DIY"
  (`Import error: Invalid xpub`); the file of the account, one key per line, is the one it
  takes.
- Sparrow's default `Save Transaction` writes a binary PSBT. `Open SD card file` refuses it
  with `Host error: Invalid PSBT magic!`, as the legacy does. `Save PSBT`, `As Base64...`
  is the file to put on the card.

To run it where a build of Sparrow is at hand:

```
.venv/bin/python rust/board/tools/sparrow_card.py --sparrow <Sparrow> --out build/sparrow
```

It starts Core, an Xvfb display, Sparrow with a home of its own, and the loopback; walks the
six steps; judges the sixth with Core; writes a picture per step and `result.json`; and
stops everything it started. It was not run on 2026-12-13: no build of Sparrow was found
on the host of that day. What it does not show is a physical device: the pictures are the
renderer's, and the taps are console events.

## Signing by the camera

The request comes as a code, in one of the three forms the legacy knows; the answer leaves
as a code, in the form that came in. What ran on 2026-12-12
(`docs/research/experiments/2026-12-12-qr-sign/`, #294), for each of the three forms
(Text, Legacy BC-UR, Crypto-psbt):

1. **The wallet shows the codes.** A PSBT of 335 bytes is more than one code holds: the
   wallet shows its parts one at a time.
2. **The device reads.** The user opens `Scan QR code`; the panel asks for the code and
   says how many parts are read.

   <img src="images/qr-scan.png" alt="Point scanner to the QR code" width="240">

3. **The review.** The last part opens the review of the transaction, with `Cancel` and
   `Confirm`.
4. **Confirm.** The answer is a code:

   <img src="images/transaction-signed.png" alt="Transaction is signed" width="240">

5. **The wallet reads the answer back**, puts the parts together, and broadcasts.

To run the journey on the loopback, where the codes enter by the `qr` line of the console:

```
cd rust && SPECTE_LOOPBACK=<as above> ../.venv/bin/python board/tools/journey.py \
    --loopback --real --journey qr-sign --out build/qr-sign
```

To run it where the codes come in as the scanner brings them on the board, through the source
of codes the loopback reads from a port:

```
cd rust && SPECTE_LOOPBACK=<as above> ../.venv/bin/python board/tools/journey.py \
    --loopback --real --journey qr-sign --via scanner --out build/qr-sign-scanner
```

The tool starts the loopback with `--scanner=127.0.0.1:<a free port>` and writes each code
to that port, one per line; the device says of each code it reads and counts them (`!status`).
What runs there is what the firmware does with a frame of the scanner, the same code as on
the board. It is not the module, its UART or its driver (those are the crate's,
Amperstrand/gm65-scanner) and no board is on it. Read on 2026-12-14 at `564de04`: the three
forms passed in 16.7 s with 58 checks.

Two decoders (`zbarimg` and `zxing-cpp`) read each code from the pixels of the panel and
have to agree, and a private Bitcoin Core has to mine what was signed. **On the board this
does not run yet**: the firmware reads codes through the scanner of the rig since #57 (that
part of the software, tested on the host), and the rig is not on the bench (milestone 4).

## By the wire

The loopback answers the USB host of the legacy on a socket (`--usb=<host:port>`), with the
line of the legacy byte for byte: thirteen transactions were answered as the oracle answers
them on 2026-12-10 (`docs/research/experiments/2026-12-10-usb-wire-protocol/proof/proof.json`).

A signature end to end by the wire is a journey since #333
(`docs/research/experiments/2026-12-13-usb-sign/`, 2026-12-13, 14 of 14 checks). A wallet on
the wire asks the device to sign a transaction; the user reads the review on the panel,
refuses it once and then confirms it; the wallet reads the signed transaction back from the
wire; Core accepts it and mines it. Nothing comes on the wire before the user taps, a
request the user refuses gets the refusal of the legacy and no PSBT, and what comes back
is the same bytes as `sign` over the console gives.

```
cd rust && SPECTE_LOOPBACK=<as above> ../.venv/bin/python board/tools/journey.py \
    --loopback --real --journey usb-sign --out build/usb-sign
```

What that does not show: no wallet application drove the wire (the journey plays the wallet
in the form the client of the legacy writes), the wire is a port of the loopback and not a
cable, the transaction pays outputs of one key, and **the firmware has no USB device
driver**.

## What does not work yet

- Over a power cycle on the loopback (with `--sd=<card.img>` and `--flash=<flash.img>`):
  wallets from the host (#345), wallets made on the device (#374), and the device label are
  kept on the card; the PIN and attempt count are kept on the internal flash image (#384, S5),
  and the journey `power-cycle` passes whole; and a key saved from the screens (`Settings`,
  storage, `Save key`, `Internal flash`) is sealed on the flash image and loads back via
  `Load key` without typing words (#391, S7); and a wipe erases the flash image under the
  keystore, `!wipe` leaving it erased (#338, S6-a). **On the board, none of this runs yet**:
  internal flash persistence and sector erase at wipe (`CAP.storage`, #338 slices S6-b and
  S6-c) are not wired into the firmware yet.
- On the board: the card and the camera have no run recorded, and no hand has tapped the
  panel since 2026-12-10. See `docs/capabilities.md` for every row.
- Not in this build: taproot, Liquid, `set_mnemonic` (D14).
- The smart card: built, behind no device.
