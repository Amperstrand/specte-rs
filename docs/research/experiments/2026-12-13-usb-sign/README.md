# USB signing end to end, a journey (`usb-sign`, #333)

**What a user does:** a wallet on the USB wire of the device asks it to sign a transaction;
the user reads the review on the panel, refuses it once and then confirms it; the wallet reads
the signed transaction back from the wire; Bitcoin Core accepts it and mines it.

**Who ran what:** the lane `usb-sign` (OpenCode) wrote the journey, its module, its tests and
a first run of the evidence, and was stopped by the provider's request rate limit before its
first commit. The coordinator (Hermes `w16:p4S`) committed the work as it stood, then ran
everything in this directory on that head and replaced the evidence with its own run.

## The command (the head `cb6d8d6`, 2026-12-13T07:23Z, on the loopback with the real wallet)

```
journey.py --loopback --real --journey usb-sign --rpc-port <a port of the run> --out <dir>
story_report.py <dir>
```

## The verdict of the run

| the journey | result | seconds |
|---|---|---|
| `identity` | PASS | 0 |
| `recover` | PASS | 2.281 |
| `usb-sign` | **PASS, 14 of 14 checks** | 8.429 |

The story report: **26 steps (26 PASS, 0 FAIL, 0 SKIP), 26 of 26 checks, 3 device frames,
3 wire frames** (`report/index.html`, `report/story.mp4`).

## The fourteen checks, as the journey names them

1. the wire says the fingerprint of the key
2. the console opens the review with Cancel and Confirm
3. **nothing comes on the wire before the user taps**
4. the wire opens for a refused request the review the console opens
5. a request the user refuses answers the refusal of the legacy
6. **no PSBT comes back for a request the user refuses**
7. the wire opens the review the console opens
8. the review shows the amounts of the outputs
9. the review shows the addresses of the outputs
10. the signed transaction is the one that was sent
11. **the same bytes as over the console**
12. Core finalizes it
13. Core takes it to its mempool
14. Core mines it

## The bytes

| what | bytes | sha256 |
|---|---|---|
| the PSBT Core made (unsigned) | 335 | `32015c0e850383b4da173434c001b32c9491097925575015b7bee0b774bc97ee` |
| signed, read from the wire | 266 | `e1ad3b31fae40bce5e5aabcbb73c5b38d679305cba1321cfe91d6cf0bde542e8` |
| signed over the console (`sign`) | 266 | `e1ad3b31fae40bce5e5aabcbb73c5b38d679305cba1321cfe91d6cf0bde542e8` |

The two answers are one sha256.

**Judged by Core:** complete, in its mempool, 1 confirmation. txid
`0123f1b86fd81adc067f31c69c2f7e74d7b3b42a9d212810581e32921b1a80a6`, block
`248fd384db25d0d2948a76caf6d25c5e785834fab54a42347ea3683539e0bf6b`.
The wallet was funded with 1.00000000 tBTC; the transaction pays 0.39999859 and 0.10000000,
fee 141 satoshi.

## The files

`loopback-usb-sign/`: `journey.json` (the record), `console.log`, `usb-sign/wire.log`
(every write and every answer of the wire, 30 lines), `usb-sign/usb-sign.json` (the values
above), `unsigned.psbt`, `signed-from-the-wire.psbt`, `signed-from-console.psbt`,
`refused.txt` (what the wire answered to the request the user refused); the frames
`01-confirmation.png`, `02-usb-sign-refused.png`, `03-usb-sign-review.png` (the panel) and
`02-wire-refusal.png`, `03-wire-request.png`, `03-wire-answer.png` (drawn from the wire's log:
never the panel); `report/` (the story).

## What this does not show

- **The board.** The wire here is a port of the loopback (`--usb=<host>:<port>`), not a USB
  cable: the codec is the one the vectors of the legacy hold byte for byte
  (`rust/board/device/tests/wire_vectors.json`), but the timing of a serial link is simulated
  (writes of 64 bytes, a pause of 5 ms).
- **A wallet application.** The wallet is played by the journey in the form the client of the
  legacy writes (`hwidevice.py`); no Sparrow, no Specter Desktop drove the wire.
- **One kind of output only.** The transaction pays P2WPKH outputs (`bcrt1q…`) with the key of
  the test mnemonic, as `qr-sign` does: no multisig, no Taproot, no script of several keys.
- **A finding of look, left here for the pass on the look:** the title of the drawn wire
  frame is longer than the picture is wide (480 px), so its last word is cut
  (`03-wire-request.png`: "the device ackno…").
