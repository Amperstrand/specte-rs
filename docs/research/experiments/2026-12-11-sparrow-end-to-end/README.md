# An end to end with Sparrow Desktop: the Rust device writes a card, Sparrow reads it, the device signs what Sparrow made, and Bitcoin Core judges

Run by the Hermes session `w16:p48` on 2026-12-11, from 04:14Z to 04:45Z, by hand under a virtual
display. **Sparrow was run against what the Rust device writes, for the first time**: before this,
nothing had been run, and every earlier note said so.

## What ran

| | what |
|---|---|
| the device | the loopback of the device crate with the real wallet (`specte-wallet`), on the branch `board/storage-seam` at `34bc01e` (the pull request #172: the card behind the `Storage` seam). No board, no panel: its pictures are the renderer's framebuffer, and its taps are lines of the console |
| the card | a raw FAT volume in a file (`--sd=<image>`), read back with `mtools` and `fsck.fat` by `rust/board/tools/sdcard.py`: never with the code that wrote it |
| Sparrow | the Desktop build 2.5.7 (the signature of its archives verified on 2026-12-10 against the publisher's key), under Xvfb, in regtest, told by its `config` file to take a private node as its server |
| Bitcoin Core | v27.1.0, in regtest, with `txindex`, alone on its own data directory |
| the key | the public test vector of the stories (`abandon` eleven times and `about`; fingerprint `73c5da0a`). Nothing else was ever on a device |

## The way, step by step, and what proves each

1. **The device recovers the key and writes its card.** `journey.py --loopback --real --card`
   (the thirteenth journey, the card): six checks, all true. The device wrote nine files to the
   image under the names of the legacy, and every file is byte for byte what the legacy writes for
   the same words (`legacy_files`, which runs the code of the legacy). The files are in `card/`
   with the listing and the hash of the image.
2. **Sparrow imports the wallet from the card.** File, Import Wallet, "Specter Desktop", the file
   `Default.json` of the card. Sparrow asks for a name and offers the label the device wrote:
   "Default". The wallet opens on Regtest (`sparrow/02` to `sparrow/15`).
3. **The addresses are the device's.** The Addresses tab of Sparrow shows
   `bcrt1qd7spv5q28348xl4myc8zmh983w5jx32cs707jh` and `bcrt1qxdyjf6h5d6qxap4n2dap97q4j5ps6ua8jkxz0z`
   for #1 and #2 (`sparrow/16-addresses.png`): what Core derives from the descriptor of that file
   alone (`core/judge.txt`). #0 is `bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk`, the address the
   legacy and the port show as "Receiving address #0" of that wallet (#203).
4. **The wallet is funded.** Core gives the first address one coin of regtest. Sparrow shows a
   balance of 1 tBTC, one transaction, the height 333 (`sparrow/17-tx.png`).
5. **Sparrow makes a transaction.** Send, 0.5 to an address of the node, Create Transaction,
   "Analyze Transaction for Signing". "Sign" opens "Connect Hardware Wallet": the road of a device
   on USB, which the port does not have. It is cancelled. "Save Transaction" writes the PSBT
   (`sparrow/19` to `sparrow/22`). **The file is a PSBT in its binary form** (`psbt` and `0xff`),
   499 bytes: `psbt/sparrow-round1.psbt`.
6. **The PSBT goes to the device.** `reproduce/e2e-sign.py`: a fresh device with the real wallet,
   the test vector recovered, the wallets `["Default"]`, the fingerprint `73c5da0a`. The request is
   asked as the carrier of USB brings it on the real device, one line:
   `{"cmd":"host","request":"sign <base64>"}`, the base64 of the bytes of the file, which is what
   the host of the SD card does in the legacy before it asks for a signature.
7. **The device shows the review** (`device/sign1-review.png`): the title `Inputs:`, then
   `1.00000000 tBTC`, then `from "Default"`; `0.50000000 tBTC to` and the address of the payment in
   groups of six, whole; `Fee: 141 satoshi (0.00%)`; a switch "Show detailed information"; the
   buttons Cancel and Confirm.
8. **Confirm, and the device answers with the signed PSBT**: 812 characters of base64
   (`psbt/device-round1-signed.psbt`).
9. **Core judges the first round alone.** It finalizes the PSBT with the public key alone, takes the
   transaction to its mempool and mines it: `adf394d6eb65…`, in the block 334, 223 bytes, the same
   bytes as Core builds from the device's PSBT. The witness holds a signature of 72 bytes and a
   public key of 33 (`core/judge.txt`).
10. **The second round in the order of the guides.** Sparrow makes a transaction of 0.2 from the
    change of the first; the device signs it after a review that says `Inputs:` and
    `0.49999859 tBTC` and `from "Default"` (`device/sign2-review.png`); in Sparrow, "Load
    Transaction" takes the signed PSBT: the tab is `signed.psbt`, the input is ticked, "Keystore 1"
    is named, and **"Broadcast Transaction" is offered** (`sparrow/31-loaded.png`). Sparrow
    broadcasts `a0d861d368cf…`; Core mines it in the block 335. **The transaction as Sparrow
    broadcast it is the same bytes as Core's finalization of the PSBT the device signed** (222
    bytes). The signature item is 71 bytes this time.
11. **Sparrow's history** (`sparrow/36-history.png`): the coin received, then the two payments with
    their labels, each with its fee of 141 sats; the balance is 29,999,718 sats.
12. **The negative case.** The same PSBT, and Cancel on the panel: the device answers the host
    `error: User cancelled`, and no signed PSBT exists (`device/sign3-cancel-sign.json`).

## What this does not show

- **No physical device.** The pictures of the device are those of the renderer, not of a panel, and
  the taps are lines of the console. The board is the coordinator's to run.
- **The PSBT did not travel on the card.** The port has no "Open SD card file" yet (the card as a
  host is not built): the PSBT went over the console line, which is the carrier of USB, and the
  signed PSBT was written to a file by the script, not by the device to the card. The wallet's
  public information did travel on the card, as a file the device wrote.
- **Two roads of Sparrow were not taken.** Its road of a device on USB ("Connect Hardware Wallet"),
  which the port cannot answer on a board today; and its roads of the camera ("Show QR", "Scan QR"),
  which the port cannot answer either: its encoder holds 213 bytes and no path shows a signed PSBT
  as a code (#200, #201).
- **The signature is the legacy's bytes in about one case of two.** The port does not grind for a
  low R where the legacy does (#181): the first round's signature item is 72 bytes, the second's 71.
  Both are valid, as the chain says. The lane `sig` is on it.
- **One import road was taken.** The whole wallet from `Default.json` ("Specter Desktop"). The
  single-key file (`73c5da0a-84h-1h-0h.txt`, "Specter DIY") is the same text as the fixture of
  Sparrow's own test; it was not imported here.
- **Sparrow was driven by hand** (`reproduce/x.sh`: a click, a key, a screenshot, under Xvfb): the
  way is written so that it can be walked again, and it is not one command.
- **Regtest alone.** Nothing of this is a claim for mainnet.

## What it says

A user can recover a key on the Rust device, put its wallet on a card, give that card to Sparrow,
and spend with Sparrow: Sparrow reads what the device writes, shows the addresses the device
derives, takes the device's signature for its transaction, broadcasts it, and the chain of Bitcoin
Core accepts it. **On the file road, on the virtual device, in regtest.**

## Do it again

Everything is on ai-legion-small, under `~/specte-virt/e2e/`. In order:

1. `reproduce/e2e-sparrow-start.sh`: the node of Core, the display, Sparrow with its config.
2. `cd` into the worktree of `board/storage-seam` and
   `journey.py --loopback --real --card --out <dir>`: the card is written (or `sdcard.py put` a
   `Default.json` into an image).
3. In Sparrow: Import Wallet, Specter Desktop, the `Default.json` of the card.
4. `reproduce/e2e-fund.sh`: a coin for the first address.
5. In Sparrow: Send, Create Transaction, Analyze, Save Transaction.
6. `reproduce/e2e-sign.py <the psbt Sparrow saved> <out>`: the device signs (add `--cancel` for
   the negative case).
7. In Sparrow: Load Transaction, the `signed.psbt` of the device; Broadcast Transaction.
8. Read the chain as `core/judge.txt` was read (the commands are at the end of
   `reproduce/e2e-assemble.sh`).

`manifest.sha256` holds the hash of every file of this directory.
