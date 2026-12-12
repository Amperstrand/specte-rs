# Sparrow by the card, through the menu of the device: an end to end from the repository (#271)

Run by the lane `sparrow-card` on 2026-12-12, from this worktree, by one command:

```
.venv/bin/python rust/board/tools/sparrow_card.py --sparrow <Sparrow> --out <dir>
```

**Everything the device did went through its menu**, as taps on buttons, and **everything that
travelled between the device and Sparrow went on one FAT card image**: the three files below, and
nothing else. The console of the loopback carried the taps and the screen events, as the carrier
of USB does on a real device; no host request was sent over it.

## What ran

| | what |
|---|---|
| the device | the loopback of the device crate (`--wallet=real --sd=<card.img>`), at `origin/main` `e3ea2dd5` (the card as a host, #267); its pictures are the renderer's framebuffer |
| the card | a raw FAT volume of 4 MiB in a file, read back with `mtools` and `fsck.fat -n` by `rust/board/tools/sdcard.py`, never with the code that wrote it |
| Sparrow | the Desktop build 2.5.7, under Xvfb on a display of its own, in regtest, told by its `config` to take the private node as its server; driven by `xdotool` and read by `tesseract` (the same build as the experiment of 2026-12-11, copied from the second host of the lab) |
| Bitcoin Core | v27.1.0 in regtest, `txindex`, alone in a data directory of the run, on a port of its own |
| the key | the public test vector of the stories (`abandon` eleven times and `about`; fingerprint `73c5da0a`) |

The evidence of this directory is the run of the tool itself: every file below was written by it,
in three runs in a row that all passed the six steps.

## The six steps, and what proves each

1. **The device makes its key and writes the export of its account on the card.** Main menu,
   `Master public keys`, `Single key`, `Save to SD card`. The alert (`device/01-step1-export-saved.png`):
   `Saved!` `Extended public key is saved to the file: 73c5da0a-84h-1h-0h.txt`. The file, read
   with the DOS tools (`card/73c5da0a-84h-1h-0h.txt`, 131 bytes):
   `[73c5da0a/84h/1h/0h]vpub5Y6cjg78GGuNLsaPhmYsiw4gYX3HoQiRBiSwDaBXKUafCt9bNwWQiitDk5VZ5BVxYnQdwoTyXSs2JHRPAgjAvtbBrf8ZhDYe2jWAqvZVnsc`.

   *The issue names `specter-diy-<fingerprint>-0-all.txt`.* That file the device writes too, and
   the tool tried it first: **Sparrow 2.5.7 refuses it** under "Specter DIY" (it wraps the whole
   text of the file as one descriptor: `Import error: Invalid xpub: Invalid character at position
   111`). The account file, one key per line, is what that road of Sparrow takes; it is the same
   text Sparrow's own test fixture holds (the note of 2026-12-11, "One import road was taken").
   The wallet that results covers the same account `84h/1h/0h`: its first address is the one
   both the legacy and the port show as receiving address #0.
2. **Sparrow imports that wallet from the card.** File, Import Wallet, "Specter DIY", `Import
   File...`, the file on the card; `Native Segwit (P2WPKH) HD`; Import; Create Wallet; No
   Password (`sparrow/step2-01-import-ready.png`). The Addresses tab (`sparrow/step2-02-addresses.png`)
   shows first `bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk`, the receiving address #0 of the
   legacy and of the port; the tool checks that the reading of the screen holds it.
3. **Bitcoin Core funds it, and Sparrow builds a transaction and saves the PSBT on the card.**
   Core sends 1.0 to that address (`fund_txid=c863c472d1d30d359aab21ea4d310cd2926ed212d05167634f90b12795a65d66`)
   and mines a block; Sparrow shows the balance (`sparrow/step3-01-funded.png`). Send, 0.5 to
   `bcrt1qddnxeqfpxmvdecfg53a54l28ntlze3n4a2k2pc`, Create Transaction, Finalize Transaction, File,
   Save PSBT, `As Base64...`, the card (`sparrow/step3-02-save-psbt-base64.png`).
   Sparrow's default `Save Transaction` writes binary PSBT (`psbt\xff`), which `Open SD card file`
   refuses (`Host error: Invalid PSBT magic!`, matching legacy `B64PSBT_PREFIX = b"cHNi"` in
   `src/apps/wallets/manager.py`); `Save PSBT -> As Base64...` writes base64 (`cHNidP8...`).
   The file on the card, read with the DOS tools (`card/sparrow.psbt`): 668 bytes of base64.
   `fsck.fat -n` clean.
4. **On the device: `Open SD card file`, the file picked, the review read, `Confirm`.** The list
   (`device/02-step4-01-sd-list.png`): `sparrow.psbt`, `73c5da0a-84h-1h-0h.txt`, `Cancel`. The
   review (`device/03-step4-02-tx-review.png`): `Inputs:` `1.00000000 tBTC` `from "Default"`, and
   `0.50000000 tBTC to` `bcrt1qddnxeqfpxmvdecfg53a54l28ntlze3n4a2k2pc` in groups of six,
   `Fee: 141 satoshi (0.00%)`. `Confirm`.
   The prompt (`device/04-step4-03-signed-saved.png`): `Success!` `Processed request is saved to
   sparrow.signed.73c5da0a.psbt Show as QR code?`. The tool takes `Cancel` there (the code of the
   QR is not this unit). The card after signing (`fsck.fat -n` exit 0):
   `73c5da0a-84h-1h-0h.txt` (131 bytes), `sparrow.psbt` (668 bytes),
   `sparrow.signed.73c5da0a.psbt` (808 bytes).
5. **Sparrow loads the signed file from the card and broadcasts it.** Load Transaction, the file
   on the card: the tab `sparrow.signed.73c5da0a.psbt`, the signature bar `Specter DIY`
   (`sparrow/step5-01-signed-loaded.png`). Broadcast Transaction (`sparrow/step5-02-broadcast.png`).
6. **Bitcoin Core judges** (`core/judge.txt`): the transaction is in the mempool, then mined:
   - `spend_txid=d0068cb0bb917dc65a330f6e05e104b9c89d9c6d7096bb165b199b6cb29c8958`
   - `blockhash=13b9bb302915ce0dc77c0672a5da3efa8ee6fa0866aa8cf20053673a35f4a3b8` (`confirmations=1`)
   - `input_0=c863c472d1d30d359aab21ea4d310cd2926ed212d05167634f90b12795a65d66:1`
   - `witness_lengths=[71, 33]` (71-byte DER signature + 33-byte compressed public key)
   - `output_0=0.5 bcrt1qddnxeqfpxmvdecfg53a54l28ntlze3n4a2k2pc`
   - `output_1=0.49999859 bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw` (wallet change)
   - `finalizepsbt_complete=True`, `exact_byte_match=True`, `raw_bytes=222` (the transaction
     Sparrow broadcast is byte-for-byte identical to `finalizepsbt` of the file the device wrote).

Sparrow's history after the block (`sparrow/step6-01-sparrow-history.png`): the coin received,
the payment `sparrow-card-e2e` of `-0.50000141 BTC`, the balance 0.49999859 BTC.

## What the tool is, and where it runs

`rust/board/tools/sparrow_card.py` (`test_sparrow_card.py` for the parts that need no Sparrow):
it starts a node of Core on a free port of the loopback (or `--rpc-port`), an Xvfb on a display
of its own (`--display`, else the first free of `:90` up), Sparrow with a home of its own, and
the loopback of the port with the real wallet and the card; it walks the six steps, judges the
sixth with Core, writes a picture per step and `result.json`, and stops everything it started at
the end, on a failure and on a signal. What it cannot drive stops the run at that step, with the
step and the reason in `result.json`.

It needs `bitcoind`, `bitcoin-cli`, `Xvfb`, `xdotool`, `import` (ImageMagick), `tesseract`, the
DOS tools of `sdcard.py` and a build of Sparrow Desktop (2.5.7 here; `--sparrow` or
`SPARROW_BIN`). `SPECTE_LOOPBACK` names a loopback built beforehand. Everything talks on
`127.0.0.1`. On this host the build of Sparrow was copied into the scratch of the lane from the
second host; nothing was run on the second host, and nothing is left there.

## What this does not show

- **No physical device.** The pictures are those of the renderer, the taps are console events;
  the board is the owner's to run.
- **The "all accounts" file is not imported.** `specter-diy-73c5da0a-0-all.txt` is written by
  the device and refused by Sparrow 2.5.7 on the road of "Specter DIY" (step 1 above). Whether
  another road of Sparrow takes it was not tried here.
- **The roads of USB and of the camera were not taken.** `Confirm` asks `Show as QR code?` and
  the tool answers `Cancel`.
- **One build of Sparrow, read by OCR.** The tool finds its way by the words that `tesseract`
  reads on the 1400x900 display; a change in the layout of Sparrow can stop it at a step, and
  then it says which.
- **Regtest alone.** Nothing of this is a claim for mainnet.
