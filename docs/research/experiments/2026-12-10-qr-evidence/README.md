# Every QR code the port shows, decoded and judged (2026-12-10)

Written on 2026-12-11 by the lane `qr` (a one-shot run of the window of 2026-12-10), for phase A of
#138: *QR evidence. Generate screenshots of genuine QR output throughout the existing wallet
journeys. Independently decode every relevant QR using a separate implementation. Compare the
decoded contents against independently derived expectations. Do not rely on one hardcoded example.*
The evidence is the directory beside this file; `atlas.json` holds every line, and its `made_by`
says what made it: the tool (`rust/board/tools/qr_evidence.py`, `qr_expectations.py`), the checkout,
the two devices, the two decoders, and the `embit` of the expectations.

## Question

Of every screen with a `qrcode` row that the port can reach, what does the code on its panel say,
read by something that is not the port; does the legacy say the same on the same screen; and does
it say what the key of the test mnemonic says it must?

## What was known

- The port encodes its codes itself (`mod qr`, `rust/model/src/lib.rs:2107`): ISO/IEC 18004, byte
  mode, level M, mask 0, versions 1 to 10. Its test says where that ends: 213 bytes give a matrix
  of 57, 214 give nothing (`lib.rs:4276-4277`). A payload that does not fit draws no code.
- `journey.py` judged one code (the xpub of "Single key", in the journey `export`), with one
  decoder (`zbarimg`).
- Four templates of `spec/screens.json` have a `qrcode` row: `qr_alert`, `wallet_address`, `xpub`
  and `qr_with_sd`. The flows of the spec reach them in ten states.

## Method

1. **29 moments, written as data** (`moments()` of the tool): a name, the steps that take a fresh
   device loaded with the test mnemonic to the screen, the expectation. The steps are lines of the
   console for the port (`{"cmd":"click",...}`, through `journey.py`'s device and `fb.py`'s
   `!fb`), and the same steps for the legacy through the harness (`click`, `enter_mnemonic`,
   `enter_pin`...), each in a fresh simulator. The five journeys of `journey.py` that read a code
   (`export`, `export-more`, `derivation`, `words24`, `generate`) are on them, and the transaction
   of `recover`. Three lengths of the mnemonic are taken in each of its formats, and three of the
   BIP-85 mnemonic; a third public vector, the second of BIP-39, gives a third key. **No device
   is asked to make a key.** On the plaintext moment the panel of the export screen is read first,
   with `tesseract`, and must show the vector: that is the guard of the tool
   (`only_a_public_vector`).
2. **Two decoders of different lineages** on the whole panel and on the card of the row:
   `zbarimg` 0.23.93 and `zxing-cpp` 3.2.2 (`zxingcpp`, in `requirements.txt`). zxing-cpp also
   names the version, the error correction level and the mask of each symbol.
3. **The geometry, from the pixels**: the white card of the row, the symbol in it, its module in
   pixels (the top edge of a finder is seven modules; the count of modules is the decoder's) and
   the light margin of the card on each side. The screen event of the port's console carries no
   geometry, so the card is looked for in the picture and then said to lie or not in the box
   `spec/screens.json` gives that template.
4. **The expectations, made elsewhere** (`qr_expectations.py`): the legacy's `embit` (`eb6104f`,
   0.8.1) under CPython 3.12, in a venv of its own outside the checkout, called as the legacy's
   code calls it (`HDKey.from_seed(bip39.mnemonic_to_seed(words))`, `derive`, `to_public`,
   `detect_version`, `script.p2wpkh`, `Descriptor.branch`, `add_checksum`, `bip85`). The
   fingerprint of the test key is `73c5da0a`; the first derivation is held to the public vector of
   BIP-84, and the second vector to its published entropy, before an expectation is written. The
   words are the public vectors and nothing else: two are the constants of `journey.py`, the third
   is the second vector of BIP-39. For the checksum of the
   descriptor of the export, Bitcoin Core stands beside `embit` (`getdescriptorinfo`:
   `core_checksum` in `expectations.json`).
5. **The PSBT** is `a_transaction_of_the_device` of `journey.py`, built by Bitcoin Core 27.1 in
   regtest and judged by it: once for the port (asked over the console, confirmed) and once for
   the legacy's card (written to the simulator's card, confirmed, shown as a code in each of the
   three formats its menu offers: Text, Crypto-psbt, Legacy BCUR). Ten frames of its screen are
   taken there, the time of each written; they are 0.65 s from one to the next, 6.3 s in all.

## Result

The verdicts count so (`atlas.json`, `counts`). **The port: 3 codes say what the expectation says,
8 say something else, 14 moments show no code, 4 are not reachable on it. The oracle: 25 codes say
what they are held against**: 24 what the expectation made with `embit` says, on thirteen of the
moments where the port shows none, and one the signed PSBT the legacy itself wrote to the card;
two are shown in a UR that is not put together here, and two moments are not reachable on it
either.

| moment | the port shows | the oracle shows | the expectation | port | oracle |
|---|---|---|---|---|---|
| `xpub.single` (journey `export`) | `tpubDC8msFGeGuwnKG9Upg…4zbQ1M` | `[73c5da0a/84h/1h/0h]vpub5Y6cjg…vZVnsc` | the oracle's bytes | different | equal |
| `xpub.native` (`export-more`) | `tpubDC8msFGeGuwnKG9Upg…4zbQ1M` | `[73c5da0a/84h/1h/0h]vpub5Y6cjg…vZVnsc` | the same | different | equal |
| `xpub.taproot` (`export-more`) | `tpubDDfvzhdVV4unsoKt5a…jfjZzX` | `[73c5da0a/86h/1h/0h]tpubDDfvzhd…jfjZzX` | the same | different | equal |
| `xpub.nested` (`export-more`) | `tpubDD7tXK8KeQ3YY83yWq…wV8Rk2` | `[73c5da0a/49h/1h/0h]upub5EFU65H…YfgY` | the same | different | equal |
| `xpub.multisig` | `tpubDFH9dgzveyD8zTbPUF…WZEheQ` | `[73c5da0a/48h/1h/0h/2h]Vpub5n95dMZ…hGmq` | the same | different | equal |
| `xpub.custom` (`derivation`) | `tpubDEYedo7QDFPdZvXgAY…g6HPfM` | `[73c5da0a/84h/1h/5h/7h]vpub5aWVWDw…s5CA` | the same | different | equal |
| `xpub.words24` (`words24`) | `tpubDCWivZp6qaqCALCt8M…BmB4iB` | `[5436d724/84h/1h/0h]vpub5YUZnze…5H9kyV` | the same | different | equal |
| `xpub.vector2` (`generate`) | `tpubDDA3frU31t8hSUKpX7…nM8FkE` | `[b8688df1/84h/1h/0h]vpub5Z7t…eP5Kwt` | the same | different | equal |
| `address.0`, `.1`, `.2` | `bitcoin:bcrt1q6rz28mcf…z3cppk` and the next two | the same bytes | the same bytes | **equal** | **equal** |
| `wallet.export` | **no code** | `{"descriptor": "wpkh([73c5da0a/84h/1h/0h]tpubDC8m…/0/*)#evh9fu0w", "label": "Default"}` | the same bytes (the checksum: `embit` and Core) | no code | equal |
| `mnemonic.plain` | **no code** | `abandon abandon … about` | the same bytes | no code | equal |
| `mnemonic.seedqr` | **no code** | `0000…0003` (48 digits) | the same bytes | no code | equal |
| `mnemonic.compact` | **no code** | 16 bytes `0000…0000` | the same bytes | no code | equal |
| `mnemonic24.plain` | **no code** | `abandon abandon … art` | the same bytes | no code | equal |
| `mnemonic24.seedqr` | **no code** | `0000…0102` (96 digits) | the same bytes | no code | equal |
| `mnemonic24.compact` | **no code** | 32 bytes `0000…0000` | the same bytes | no code | equal |
| `bip85.mnemonic12`, `.24`, `.18` | **no code** | `prosper short ramp …`, `stick exact spice …`, `winter brother stamp …` | the same bytes | no code | equal |
| `bip85.wif` | **no code** | `L5ZHSrU5auKHK…jPNArr` | the same bytes | no code | equal |
| `bip85.xprv` | **no code** | `xprv9s21ZrQH143…RfmmmG` | the same bytes | no code | equal |
| `bip85.entropy32` | **no code** | `e477d4694160a3…8f8c45` | the same bytes | no code | equal |
| `tx.signed` | **no code**: the main menu follows the confirmation | not reachable from the console (its USB host answers the PSBT itself too) | the signed PSBT the port answered, 592 bytes, which Core finalizes | no code | not reachable |
| `sd.psbt.text` | not reachable: no card on the loopback | `cHNidP8BAHECAAAAAUf8…EAAAA=` (356 bytes, one code) | the signed PSBT the legacy wrote to the card: the same bytes | not reachable | equal |
| `sd.psbt.crypto` | not reachable | `UR:CRYPTO-PSBT/1-2/LPADAOCF…`: **10 different frames in 6.3 s** | the same PSBT, in a fountain-coded UR | not reachable | not decoded |
| `sd.psbt.bcur` | not reachable | `UR:BYTES/TYQS5URNVF607…YLPTTT` (one code) | the same PSBT, in a UR | not reachable | not decoded |
| `blinding.key` | not reachable (Liquid only) | not reachable (Liquid only) | — | not reachable | not reachable |

The whole payloads are in `atlas.json`; the table of the tool is the last block of
`qr_evidence.py table`.

**The same bytes.** Three: the receiving addresses #0 to #2 (`bitcoin:` and the Bech32 address,
52 bytes; on the port version 4 at level M, on the legacy version 3 at level L).

**Differently: a prefix and a form of the key (8).** On every xpub screen the port's code is the
account's master public key alone, `tpub…`, 111 bytes. The legacy's is the origin and the key in
its SLIP-132 form: `[73c5da0a/84h/1h/0h]vpub…` (taproot and m/44 have no SLIP-132 form: there the
origin and `tpub…`). The key under both is the same key: each code of the port equals the form
*neither switch* of its expectation (`matches` in the atlas), on three keys of the public vectors
and one typed on the keypad. On the port both switches are drawn on, and take no tap (its model's test says so:
`lib.rs:4116`); the code is the bare key whatever they say.

**No code (13 moments, on six screens).** The screen is there, with its buttons, and the card of
the row is not drawn: the panel keeps the colour of the background. These payloads are 16 to 188
bytes, far under the 213 the encoder holds: what they lack is the payload itself. The row of
`qr_alert` and `qr_with_sd` says `{{qr_message}}` (`spec/screens.json:350`), and the model gives
`qr_message` no value in any state: the word is in no flow of the spec and in no line of the model
(it is in `spec/legacy/inventory.json`, the inventory of the legacy's strings, which says nothing
of the port). Only the two rows whose text is written with other variables, `xpub` and
`bitcoin:{{address}}`, have a payload. Three more things on the same screens:

- **No title and no note are drawn on the port's panel**, where the screen event of its console
  names them: `Your mnemonic as QR code`, `Derived private key` and its note `index: 0` are in
  the event and in no pixel of the panel. On `xpub` and `wallet_address` the title is drawn. The
  legacy draws the title on every one of them (rows 23 to 50 of its pictures).
- **`Toggle transcribe` is refused** on `qr.mnemonic`: `{"cmd":"click","text":"Toggle transcribe"}`
  answers `no transition for "click" in state "qr.mnemonic"`.
- **Two of the mnemonic's three forms are not text on the legacy**: the compact SeedQR is the
  entropy itself, 16 or 32 bytes that are not UTF-8. The port's row takes a `&str`.

| what the user sees | the port | the legacy |
|---|---|---|
| Export wallet Default | <img src="port-wallet.export.png" width="150" alt="the port: no code, no title"> | <img src="oracle-wallet.export.png" width="150" alt="the legacy: the code of the JSON"> |
| Your mnemonic as QR code (Plaintext) | <img src="port-mnemonic.plain.png" width="150" alt="the port: no code, no title"> | <img src="oracle-mnemonic.plain.png" width="150" alt="the legacy: the code of the words"> |
| Derived private key (BIP-85) | <img src="port-bip85.wif.png" width="150" alt="the port: no code, no title"> | <img src="oracle-bip85.wif.png" width="150" alt="the legacy: the code of the WIF"> |
| a signed PSBT | <img src="port-tx.signed.png" width="150" alt="the port: the main menu"> | <img src="oracle-sd.psbt.text-0.png" width="150" alt="the legacy: the code of the PSBT"> |

**The signed PSBT over the console (1).** The fourteenth moment without a code is not a gap of
the port against the legacy: over USB the legacy answers the signed PSBT itself and shows no alert
either. On the port one tap of `Confirm` brings the main menu back, the answer on its way to the
host (`lib.rs:2097-2101`: "USB answers with the PSBT itself: no QR alert stays up"). The two
sides signed two transactions of two nodes: the port's answer is 592 bytes in base64, the file the
legacy wrote to its card 356 (#182 says why the port's is longer); each was finalized, taken to
the mempool and mined by Core, and they were not compared with each other.

**Which the port cannot show: 213 bytes.** The limit of the encoder is not what keeps the
thirteen codes off the port's panels: each of them is under it. It stands behind them, and no
picture shows it, because no screen of the port reaches it today: the only two that have a payload
carry 111 and 52 bytes. The port's own test shows it (`lib.rs:4276-4277`). The day the thirteen
have their payload it shows on these: a PSBT in any form (356 bytes here in the legacy's file,
592 in the port's answer, for one input; a wallet's transaction is longer); the export of a wallet
with a descriptor of two keys (one key makes 188 bytes); and the legacy's own single code for the
PSBT is version 12, where the port's encoder stops at 10.

**Animated, or in several parts.** The legacy shows the PSBT in three forms from its card host
(`src/hosts/sd.py:148-190`). *Text*: the base64 whole where one code holds it, as here (356
bytes), else in parts `p<i>of<n> ` that follow each other every 500 ms. *Crypto-psbt*: a
fountain-coded `UR:CRYPTO-PSBT/<seq>-<len>/<fragment>`, a different fragment every 500 ms
(`src/gui/components/qrcode.py:26`): ten frames taken 0.65 s apart, from 0.35 s to 6.2 s, read ten
different fragments (`1-2`, `2-2`, `4-2`, `5-2`, `6-2`, `8-2`, `9-2`, `10-2`, `12-2`, `13-2`: the
fountain counts past the length of its sequence), and the whole was never on the screen. *Legacy
BCUR*: one `UR:BYTES/…` here, `UR:BYTES/<i>OF<n>/<hash>/…` where it does not fit. The port has
none of the three: no card on its loopback, and no screen that shows a PSBT.

**The decoder of the organization takes none of these eleven frames.** `gm65-scanner` 0.2.0 at
`4af8c1b` (MIT OR Apache-2.0; `decoder.rs`: `classify_payload`, `parse_ur_fragment`,
`UrDecoder`) was run on the eleven (`urprobe/` beside this file; its output is
`urprobe.out.txt`): all eleven are classed `PlainText` and none is parsed. The crate looks for
`ur:` in lower case and for fragments in four parts `<index>-<total>/<hash>/<data>`; the legacy
writes `UR:`, and for a PSBT a fountain fragment in three parts `<seq>-<len>/<fragment>`. The
crate the organization encodes with, `qrcodegen-no-heap` 1.8.1 (MIT), is the one named for the
other limit, in #200.

**The two decoders.** They agree on every picture with a code: 11 of the port, 36 of the legacy
(26 screens and the ten frames of the animation). The smallest module both read is 5.0 px (the
legacy's 24 words in plaintext: version 8 at level L, 49 modules in 246 px); the narrowest light
margin is 2.9 modules (five codes of the legacy in a 350 px card around a module of 10 px: the
three receiving addresses, the SeedQR of 24 words and the WIF, with 30 px, under the four
modules of the standard). The
port's smallest module is 6.0 px and its narrowest margin 4.17 modules (25 px), on the xpub
screens; its address code has modules of 8.0 px and a margin of 5.38 modules (43 px). Both
decoders read the 16 and the 32 bytes of the compact SeedQR as bytes, not as text.

## What it says, and what it does not

It says, from the pixels of the panels: which codes the port draws, what they say to two decoders
that do not know how they were made, and what the legacy draws on the same screens. It does not
say what a wallet on a computer makes of a code: no wallet read one here, and no scanner read a
module under 5 px (#138 goes there next). The three formats of the PSBT are not put together: the
frames are read and kept, the Text one byte for byte against the card, the two UR not decoded.
The legacy's switches were not toggled: the harness clicks by label and a switch has none, so its
other three forms come from its code (`src/apps/xpubs/screens.py:66-74`) and from `embit`, not
from a picture.

## Limits

- **The legacy's pictures carry black lines of one pixel** through its code (columns 228 and 284 of
  `oracle-mnemonic.plain.png`, the same in five captures 0.4 s apart). The tool bridges them when
  it looks for the card, and both decoders read through them; whether the device draws them or the
  simulator's display does was not looked into.
- **The oracle's snapshot keeps the labels of the address before** on `address.1` and
  `address.2`: its note says `Receiving address #1` beside the labels of #0. The picture and the
  code say #1; the trace GUI does not refresh its labels after that tap.
- The legacy encodes at level L (level Q for the SeedQR of 12 words, M for the SeedQR of 24 words
  and the BIP-85 mnemonic of 12 words), the port always at M with mask 0: another symbol for the
  same bytes, which is free (`docs/parity.md`).
- **Two phrases that the devices made were committed on this private branch** (in two commits of
  its history and in the evidence of two earlier runs) and passed through the lane's session,
  which is a model provider: the moment `xpub.generated` had each device make a key, and read
  its panel. None was funded. They are gone from the tree; the history is for the owner's word
  (Amperstrand/specte-rs#202). From now on the tool refuses one: a panel is read for words only
  to be held against the public vectors (`only_a_public_vector`), and a run that reads anything
  else stops before anything of it is written or printed.
- **A word read wrong** is settled by the fingerprint of the vector wanted, through the reader of
  `journey.py`: the checksum of BIP-39 alone took another phrase now and then, on a run of each
  side, when the panel still showed a key the device had made.
- **The keys in the evidence are test material and of no value**: the recovery phrases of the two
  keys the loopback and the simulator made for this run (in `atlas.json` and on four pictures),
  never funded and never to be; the BIP-85 private keys derived from the public test mnemonic.
- The PSBT differs at every run (Core picks its own coins and addresses), so the pictures of the
  three formats are evidence of the form, not of bytes that another run repeats.
- The `embit` of the expectations is the one readable on this host (`/storage/src/specter-diy`,
  `eb6104f`). The oracle tree pins `f469-disco` at `ada1de2`, which this user cannot read; that
  its `embit` is the same commit was not checked. That the two agree is seen: 24 codes of the
  oracle say what this `embit` says they must.
- The console of the port exposes no geometry of the code, and no labels: the module and the
  margin are measured from the pixels and agree with what the model's tests state for the xpub
  screen (45 modules, `zoom` 6, quiet zone 4, `lib.rs:4122-4126`); the caption of that screen is
  read from its picture.

## Reproduce

    export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
    export CARGO_TARGET_DIR=$HOME/specte-virt/target/qr CARGO_BUILD_JOBS=8
    cd rust/board && cargo build --target x86_64-unknown-linux-gnu -p specte-device --example loopback && cd ../..
    uv venv ~/specte-virt/venv-qr-embit --python 3.12
    uv pip install --python ~/specte-virt/venv-qr-embit/bin/python -r ~/specte-virt/ref/simulator-root/requirements.txt
    cd rust/board/tools && ../../../.venv/bin/python qr_evidence.py all \
        --loopback $CARGO_TARGET_DIR/x86_64-unknown-linux-gnu/debug/examples/loopback \
        --netns ~/specte-virt/bin/netns-exec --legacy-root ~/specte-virt/ref/simulator-root \
        --embit-python ~/specte-virt/venv-qr-embit/bin/python \
        --embit-src /storage/src/specter-diy/f469-disco/libs/common/embit/src

`run.sh` beside this file is that command, run from the root of the checkout. The port's step
takes 15 s and the oracle's 90 s. The oracle must run in a network namespace of its own: on this
host the simulator's ports belong to other projects' (`~/specte-virt/bin/netns-exec`;
`tools/netns-exec` elsewhere). `urprobe/` is run from its directory (`cargo run -q < frames.txt`)
once its `Cargo.toml` names a checkout of `gm65-scanner`. The tests of the tool read this
directory again:

    SPECTER_QR_EMBIT_PYTHON=~/specte-virt/venv-qr-embit/bin/python \
    SPECTER_QR_EMBIT_SRC=/storage/src/specter-diy/f469-disco/libs/common/embit/src \
    .venv/bin/python -m unittest discover -s rust/board/tools -p 'test_*.py'
