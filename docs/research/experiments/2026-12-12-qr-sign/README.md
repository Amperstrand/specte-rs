# The journey of a signature by the camera, end to end (2026-12-12)

Two runs of `journey.py --journey qr-sign` (#294, the second part) on the loopback device with the
real wallet and a private node of Bitcoin Core on regtest. The host tooling is the branch
`tools/qr-sign`; the Rust it ran is that of `origin/main` at `fde45e9` (the loopback example
built in release, `--locked`). The legacy is read, never written: specter-diy at
`fa39eb7f9787c59a2a7f47e7970b2f281be606cd`, f469-disco at `6388913bad681e29ea213ff1f610a4253b3fe37e`.
The words are the test mnemonic of the stories; the addresses are of regtest.

## What the journey does, in each of the three forms of the legacy

Bitcoin Core makes a PSBT of 335 bytes (one input, two outputs: a payment and change). For
each form:

1. **The wallet shows it.** The codes are made by the classes of the legacy itself
   (`Base64QREncoder`, `LegacyBCUREncoder`, `CryptoPSBTEncoder`, `src/qrencoder.py`) under
   CPython, held to the vectors of `rust/qr-encode/tests/support/legacy_frames.rs` by the unit
   tests. They are drawn with `qrencode` for the story (`NN-wallet-<form>-code-MM.png`), and
   the two decoders read each drawing back to the text the device was given.
2. **The device reads.** The codes go in one at a time, 500 ms apart, through the `qr` line of
   the console (`Model::scan_frame`, #296); the scan screen tells how many parts are read.
3. **The review.** The last code opens `TransactionScreen` with `Cancel` and `Confirm`, as
   screens rather than a popup. The outputs are read from the pixels: the amounts exactly,
   the addresses as well as tesseract reads the small type (the similarity of each address to
   the block read against its similarity to the other block).
4. **Confirm.** The answer is a code on `alert.tx_signed`, `Transaction is signed!`, and no
   `host` event goes to the console.
5. **The wallet reads the answer back** from the framebuffer: `zbarimg` and `zxing-cpp` must
   both read the code and agree; the parts are assembled with no line of the port (the
   standard library for Text, `bcur.py` of the legacy for Legacy BC-UR, `microur` of the
   legacy for Crypto-psbt).
6. **Core judges**: the PSBT finalized, the transaction taken to the mempool, broadcast, mined.

## `loopback-qr-sign/`: the three forms, PASS

| form | codes shown (335 bytes) | answer on the panel (266 bytes) | dumps, both decoders | Core |
|---|---|---|---|---|
| Text | 2: `p1of2`, `p2of2` | 1 code, version 14, level M | 1 (+54 ms), agree | finalized, mempool, block 105, `bf029e32e1ed96af61246e2077d73eb4c9fbc6757c117d15d508281623c5a5fa` |
| Legacy BC-UR | 3: `UR:BYTES/1OF3/` … | 1 code, version 16, level M | 1 (+48 ms), agree | finalized, mempool, block 107, `edb9e27646e7f032f5bd213a08f801760c40073f5c2d5b0503899fedcb1c87de` |
| Crypto-psbt | 3: `UR:CRYPTO-PSBT/1-3/` … | 2 fragments, `1-2` then `2-2`, version 13, level M | 2 (+46 ms, +642 ms), agree | finalized, mempool, block 109, `962f4d472d912dc2861e0b517d092cdbb5ad61d015c92dbc95b2b6fd50ee9d0f` |

- The review read from the pixels, per form (amounts exact in all three): Text addresses at
  0.841 and 0.864 against 0.091 for the other block; Legacy BC-UR 0.886 and 0.818 against 0.159
  and 0.136; Crypto-psbt 0.773 and 0.818 against 0.114.
- The same bytes as over the console (Text): the PSBT read from the screen and the PSBT signed
  by `sign` over the console are 266 bytes of one sha256,
  `bde8e55081a5b03068cddd80db665499196a893d7d41892aa28a2b7ed1384aaf`
  (`qr-sign/text-signed-from-screen.psbt`, `qr-sign/text-signed-from-console.psbt`).
- 52 checks in `qr-sign` (18 Text, 17 Legacy BC-UR, 17 Crypto-psbt), all true; `qr-sign` in
  14.3 s. The whole run: identity 6/6, recover 6/6.
- The story report: PASS, 46 steps (46 PASS), 64/64 checks, 24 device frames; `story.mp4` is
  a slideshow of 24 frames, 12.07 s, 480x856. Every frame is placed by `journey.json`; none by
  a rule, none missing. `--rebot` gave rc 0; its `report/robot/` is not kept here, as in
  `2026-12-12-story-report/`.
- 7 steps fall between the chapters: `console.log` has no `! journey <name>` boundary, as the
  reports of `2026-12-12-story-report/` say.

Commands, from the root of the worktree, `LOOPBACK` the example built in release:

```
TMPDIR=<scratch> SPECTE_LOOPBACK=<LOOPBACK> .venv/bin/python rust/board/tools/journey.py \
    --loopback --real --journey qr-sign --rpc-port 7951 --out loopback-qr-sign
.venv/bin/python rust/board/tools/story_report.py loopback-qr-sign \
    --title "A signature by the camera, end to end, in the three forms of the legacy (loopback, regtest)" --rebot
```

The node of Core listens on `127.0.0.1` and `[::1]` of its port alone (`-listen=0`; seen with
`ss -ltnp` during a run), lives in a directory under `TMPDIR`, and is gone with the run.

## `stale-panel/`: the panel nobody redraws, FAIL on purpose

**No device of the port draws the next part of an animated code on its own.** The legacy draws
a frame of a code in parts every `RATE = 500 ms` (`src/gui/components/qrcode.py:145-153`). The
port gives the panel a screen once each time one is shown:

- `rust/board/device/src/session.rs:134-142`: `take_screen` answers a screen "once each time one
  was shown; `None` while the panel is up to date". `fresh` is set by `shown` (`:563-565`) and
  by `scroll` (`:153`) alone.
- `rust/board/device/examples/loopback.rs:73`, `window.rs:190`, and the firmware
  `rust/board/firmware/src/main.rs:645`: the panel is drawn only `if session.take_screen().is_some()`.
- The frame itself is a function of the clock (`Model::signed_psbt_frame`,
  `rust/model/src/lib.rs:968-976`); what is missing is a hand to draw it again.

So the journey, by default (`--redraw ask`), asks the screen (`{"cmd":"screen"}`) before each
dump after the first: a refresh no device does on its own, said in the record (`redraw`) and in
every row of `the_wallet_reads` (the screen event of that dump). With `--redraw never` the
panel is dumped as it is:

```
TMPDIR=<scratch> SPECTE_LOOPBACK=<LOOPBACK> .venv/bin/python rust/board/tools/journey.py \
    --loopback --real --journey qr-sign --qr-format crypto --redraw never --rpc-port 7952 --out stale-panel
.venv/bin/python rust/board/tools/story_report.py stale-panel \
    --title "The panel nobody redraws: a code in parts is never whole (loopback, regtest)" --rebot
```

- The scan and the review pass as in the first run. After `Confirm`, three dumps, at +49 ms,
  +644 ms and +1241 ms, read the same fragment `1-2` (version 13, level M) three times:
  `06-qr-crypto-signed-01.png`, `07-qr-crypto-signed-02.png`, `08-qr-crypto-signed-03.png`.
  The two decoders read each dump and agree (3 checks true); the journey stops there:
  `the panel shows the same code (1-2) at 3 dumps in a row`.
- The story report: FAIL, 20 steps (20 PASS), 15/15 checks, 11 device frames; the three dumps
  are on the step `tap Confirm`. `--rebot` gave rc 1, as it should.
- A code that needs no second frame (the answer of Text and of Legacy BC-UR here) shows
  nothing of the gap: that is why the capture is of Crypto-psbt.
- The model and the devices are not changed by this branch: the gap is on the pull request with
  these frames and lines, in the ledger as `DIV.qr-code-drawn-once`, and on #201.

## What was not run

- The board: no device action without the owner's word (D6, D10). The panel of the board, its
  camera and its smallest module a scanner reads are not touched here; that is the rig of #57.
- The window example, and a real scanner: the codes enter through the `qr` line of the console.
- An answer in several codes for Text and for Legacy BC-UR: the signed PSBT of 266 bytes fits
  one code in both (version 14 and version 16). The limit of 213 bytes of #200 is no longer in
  the tree (`rust/model/src/lib.rs:5856-5857` now asserts that 214 bytes encode).

## The files

- `journey.json`: the record. `forms.<form>` has, in order, `the_scan_opens`, `the_wallet_shows`
  (the wallet's codes), `the_device_reads` (what the device showed for each), `the_review`,
  `the_review_read_from_the_pixels`, `the_wallet_reads` (each dump: the screen event, the time
  after the confirmation, what each decoder said, the part, the version and the level), and
  `judged`.
- `console.log`: every line of the console, `>` sent and `<` answered.
- `NN-*.png`: the device's frames as the story places them; `NN-wallet-*` the wallet's codes
  beside them.
- `qr-sign/`: what the wallet sent and read: `<form>-unsigned.psbt`,
  `<form>-wallet-frames.txt`, `<form>-signed-from-screen.psbt`, `<form>-screen-frames.txt`,
  `text-signed-from-console.psbt`, and `qr-sign.json`.
- `report/`: `index.html`, `output.xml`, `story.mp4`, `timeline.json`.
