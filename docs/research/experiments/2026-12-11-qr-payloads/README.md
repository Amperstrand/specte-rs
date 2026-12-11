# The code the legacy draws, moment by moment: the evidence of #198, #199 and #200

The lane `qr2` (2026-12-11), on `ai-legion-small`. The port drew no code on thirteen moments
(#198), a bare key on the screens of master public keys (#199), and its encoder held 213 bytes
(#200). Each section keeps what was measured, with the files it was read from; a number is in a
table here only where a file of this directory holds it.

The tool is `rust/board/tools/qr_payloads.py`. It walks the stories of
`spec/stories/qr_payloads_v1.json` on the legacy simulator (through the harness, with a picture
of the panel at each moment) and on the port (the loopback of the device crate with the real
wallet), and reads the code from the panel with two decoders in software, `zbarimg` 0.23.93 and
`zxing-cpp` 3.2.2. On the legacy it takes what the code says three ways: the widget of the code
in the snapshot of the tap, the line `QR on screen:` the simulator prints, and the picture.

## #198. The payload of each code

Ten moments are on the key of the stories (the public vector of BIP-39 with an entropy of zero,
recovered on each device); the three of a phrase of 24 words are held by a test of the wallet
alone (`rust/crypto/tests/qr_payloads.rs`), since a story runs on the spec model, which has the
one key.

| moment | what the legacy's code says (its own print, its widget, and both decoders of its picture) | the port on the branch | the port on `main` `532af14` |
|---|---|---|---|
| `wallet.export` | `{"descriptor": "wpkh([73c5da0a/84h/1h/0h]tpubDC8msFGeGuwnKG9U…`, 188 bytes | equal | no code |
| `mnemonic.plain` | `abandon abandon … abandon about`, 93 bytes | equal | no code |
| `mnemonic.plain.transcribe` | the same code, its modules set apart | none on either | (no such step) |
| `mnemonic.seedqr` | `000000000000000000000000000000000000000000000003`, 48 bytes | equal | no code |
| `mnemonic.seedqr.transcribe` | the same code, its modules set apart | none on either | (no such step) |
| `mnemonic.compact` | bytes `00000000000000000000000000000000`, 16 bytes | equal | no code |
| `mnemonic.compact.transcribe` | the same code, its modules set apart | none on either | (no such step) |
| `bip85.mnemonic12` | `prosper short ramp prepare exchange stove life snack client enough purpose fold`, 79 bytes | equal | no code |
| `bip85.mnemonic18` | `winter brother stamp provide uniform useful doctor prevent venue upper peasant auto view club next clerk tone fox`, 113 bytes | equal | no code |
| `bip85.mnemonic24` | `stick exact spice sock filter ginger museum horse kit multiply manual … decade jaguar`, 154 bytes | equal | no code |
| `bip85.wif` | `L5ZHSrU5auKHKJuK4KnyJM85gERCxjRnBTBe7ZTBdFmSCUjPNArr`, 52 bytes | equal | no code |
| `bip85.xprv` | `xprv9s21ZrQH143K378o2qoTfJeZGMSGHRkfuyoSebTPGQBH1dsMbt4tBWXVg…qdRfmmmG`, 111 bytes | equal | no code |
| `bip85.entropy32` | `e477d4694160a384b28ee2f72b54edcf0822fd6e1ee1780447455cdbed8f8c45`, 64 bytes | equal | no code |

- **The legacy** (`198/legacy.json`, `198/legacy.log`): the ten stories pass on it, 13 moments.
  On the ten with a code, the widget, the print, `zbarimg` and `zxing-cpp` say the same bytes.
  On the three taken after "Toggle transcribe" no decoder reads the picture: the grid the legacy
  draws then (a border of 3 px around every module) is not a code a decoder reads.
- **The port on the branch** (`198/port.json`, `198/verdicts.json`, `198/port.log`): ten
  `equal` (each read by both decoders from the picture of the panel), three `none on either`;
  and on the thirteen the title, the note, the message and the buttons are those the legacy
  showed (`198/verdicts.json`, `same`).
- **The port on `main`** (`198/port-main.json`, `198/verdicts-main.json`,
  `198/port-main.log`): ten `no code`; on one moment of thirteen are the texts those of the
  legacy (the export of the wallet, whose title and message were drawn); on the nine others the
  message is missing.
- The pictures are under `198/pictures/`: `legacy/` (13), `port/` (13), `port-main/` (10).
- The loopback of the branch was built from the working tree of the lane at `023fd1e` with the
  change of #198 (`cargo build --target x86_64-unknown-linux-gnu -p specte-device --example
  loopback`, debug); the loopback of `main` from `532af14`, the `origin/main` of the run, the
  same command.

What the tool cannot see, a story does: the message under each code
(`spec/stories/qr_payloads_v1.json`, recorded with `tools/run_stories.py` on the legacy
simulator: ten stories, 117 steps, all passed on 2026-12-11). What a story cannot see (the JSON
of the export, the bytes of the compact SeedQR) this tool and the tests of the model hold.
