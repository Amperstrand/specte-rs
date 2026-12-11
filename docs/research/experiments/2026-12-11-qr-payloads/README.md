# The code the legacy draws, moment by moment: the evidence of #198, #199 and #200

The lane `qr2` (2026-12-11), on `ai-legion-small`. The port drew no code on thirteen moments
(#198), a bare key on the screens of master public keys (#199), and its encoder held 213 bytes
(#200). Each section keeps what was measured, with the files it was read from; a number is in a
table here only where a file of this directory holds it.

The tool is `rust/board/tools/qr_payloads.py`. It walks the stories of
`spec/stories/qr_payloads_v1.json` (and a walk kept for it alone,
`rust/board/tools/fixtures/qr_xpub_words24.json`) on the legacy simulator (through the harness,
with a picture of the panel at each moment) and on the port (the loopback of the device
crate with the real wallet), and reads the code from the panel with two decoders in software,
`zbarimg` 0.23.93 and `zxing-cpp` 3.2.2. On the legacy it takes what the code says three ways: the
widget of the code in the snapshot of the tap, the line `QR on screen:` the simulator prints, and
the picture. A moment that comes after a finger on a switch is taken on the legacy with `xdotool`
on the window of the simulator (a switch has no label, so a harness cannot click it), and on the
port by the click its session makes of a finger on a switch (`rust/board/device/src/session.rs`).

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

## #199. The code of a master public key: the origin and the SLIP-132 form

`XPubScreen` gives one text to its caption and to its code (`src/apps/xpubs/screens.py:19-24`):
the key in its SLIP-132 form where the path has one, and the origin before it.
`show_xpub` (`src/apps/xpubs/xpubs.py:280-296`) takes the form from the path
(`bip32.detect_version`, embit's `src/embit/bip32.py:257-282`: `zpub` under 84, `ypub` under 49,
`Zpub` and `Ypub` under 48 with 2 and with 1; no form where that is the canonical key) and writes
the origin `[fingerprint/path]`. The screen opens with both switches on (`screens.py:30-44`), and
a finger on one changes the caption and the code together (`toggle_event`, `screens.py:66-73`).

Sixteen moments in ten walks: the seven entries of the menus and the path typed on the keypad,
the same screen on another account, and the four positions of the two switches for the key of the
stories and for the phrase of 24 words (`rust/board/tools/fixtures/qr_xpub_words24.json`, BIP-39's
vector with an entropy of zero).

| moment | what the legacy's code says | bytes | the port on the branch | the port on `main` `a37fa11` |
|---|---|---|---|---|
| `xpub.single` (Single key, m/84h/1h/0h) | `[73c5da0a/84h/1h/0h]vpub5Y6…Vnsc` | 131 | equal | different |
| `xpub.single.noslip` ("Use SLIP-132" off) | `[73c5da0a/84h/1h/0h]tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg…bQ1M` | 131 | equal | different, the switch refused |
| `xpub.single.plain` (both off) | `tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg…bQ1M` | 111 | equal | equal (see below), the switch refused |
| `xpub.single.nopath` ("Show derivation path" off) | `vpub5Y6cjg78GGuNLsaPhmYsiw4gYX3Ho…Vnsc` | 111 | equal | different, the switch refused |
| `xpub.native` (Show more keys > Single Native Segwit) | `[73c5da0a/84h/1h/0h]vpub5Y6…Vnsc` | 131 | equal | different |
| `xpub.multisig_native` (Multisig Native Segwit, m/48h/1h/0h/2h) | `[73c5da0a/48h/1h/0h/2h]Vpub5n95dMZrDHj6SeBgJ1o…hGmq` | 134 | equal | different |
| `xpub.taproot` (Single Taproot, m/86h/1h/0h) | `[73c5da0a/86h/1h/0h]tpubDDfvzhdVV4unsoKt5aE6…jZzX` | 131 | equal | different |
| `xpub.nested` (Single Nested Segwit, m/49h/1h/0h) | `[73c5da0a/49h/1h/0h]upub5EFU65HtV5TeiSHmZZ…YfgY` | 131 | equal | different |
| `xpub.multisig_nested` (Multisig Nested Segwit, m/48h/1h/0h/1h) | `[73c5da0a/48h/1h/0h/1h]Upub5TJpKgtw4cBcaAom7t…VHvGm` | 134 | equal | different |
| `xpub.multisig` (Multisig, the first menu) | `[73c5da0a/48h/1h/0h/2h]Vpub5n95dMZrDHj6SeBgJ1o…hGmq` | 134 | equal | different |
| `xpub.custom` (m/84h/1h/5h/7h typed) | `[73c5da0a/84h/1h/5h/7h]vpub5aWVWDwtCcMDbXxb3da…s5CA` | 134 | equal | different |
| `xpub.account1` (account 1, Single Native Segwit) | `[73c5da0a/84h/1h/1h]vpub5Y6cjg78GGuNQePrLecqw…n358` | 131 | equal | different |
| `xpub.single24` (24 words, Single key) | `[5436d724/84h/1h/0h]vpub5YUZnzeapwnnBwdo1TR…9kyV` | 131 | equal | different |
| `xpub.single24.noslip` | `[5436d724/84h/1h/0h]tpubDCWivZp6qaqCALCt8MyLqAb…B4iB` | 131 | equal | different, the switch refused |
| `xpub.single24.plain` | `tpubDCWivZp6qaqCALCt8MyLqAb3awnWm4hf…B4iB` | 111 | equal | equal (see below), the switch refused |
| `xpub.single24.nopath` | `vpub5YUZnzeapwnnBwdo1TR1D54futPxtSD…9kyV` | 111 | equal | different, the switch refused |

- **The legacy** (`199/legacy.json`, `199/legacy.log`): on each of the sixteen the widget of the
  code, its print, `zbarimg` and `zxing-cpp` say the same bytes. Six moments come after a finger
  on a switch: the print of the simulator gives the new code at each change, and its switches
  stand where the finger put them (`switches` in the file). On taproot the legacy draws one
  switch, as its code says (`if slip132 is not None`, `screens.py:38-44`). What the simulator
  answered over its host port for each path (`xpub <path>`) is in
  `199/legacy-xpub-answers.json`: each text of a screen is that key, with the version bytes of
  its form, under its origin. The pictures are `199/pictures/legacy/qr.xpub_*-*.png`.
- **The port on the branch** (`199/port.json`, `199/verdicts.json`, `199/port.log`): sixteen
  `equal`, each read by both decoders from the picture of the panel; on the sixteen the title,
  the note, the buttons and the caption are those of the legacy. The run walked the twenty
  stories in one go: the thirteen moments of #198 were walked again after the change of #199 and
  are as in the section above (ten `equal`, three `none on either`); 26 `equal` and 3 `none on
  either` in all, the texts of the legacy on the 29.
- **The port on `main`** (`199/port-main.json`, `199/verdicts-main.json`, `199/port-main.log`):
  fourteen `different`: the bare key of 111 bytes, where the legacy's code carries the origin
  and the form. The two others are `equal` because, with both switches off, the legacy's own code
  is the bare key; the port of `main` does not take the tap that leads there: the ten taps of
  the switches are refused (`no transition for "click" in state "xpub.show"`), and its caption
  is empty on the sixteen. In the same run: ten `no code`, the moments of #198.
- The loopback of the branch was built from the working tree of the lane with the change of
  #199 (`cargo build --target x86_64-unknown-linux-gnu -p specte-device --example loopback`,
  debug, in `rust/board`); the loopback of `main` from `a37fa11`, the `origin/main` of the run,
  the same command (nothing under `rust/` differs between `a37fa11` and `532af14`).
- The caption of a tapped moment is read on the legacy from its code, not from its snapshot: after
  a finger on a switch the snapshot keeps the caption the screen opened with (its labels are not
  read again; the widget of the code is), and the legacy gives one text to both
  (`toggle_event`). The pictures of the legacy show the caption following the switch
  (`199/pictures/legacy/qr.xpub_single_key-xpub.single.plain.png`).

What else judges it:

- **The stories** (`199/stories-legacy.log`, `tools/run_stories.py` on the legacy simulator):
  `spec/stories/qr_payloads_v1.json`, nineteen stories and 209 steps, all pass. Nine of them end
  on the screen of a master public key, of the gate tier: eight expect the caption the legacy
  opens with (Single key, the five entries of "Show more keys", Multisig, and the path typed on
  the keypad), and one, on another account, expects the screen alone (`199/spec-model.txt` says
  why). The same nineteen are the generated suite `tests/robot/generated/qr_payloads_v1.robot`.
- **The spec holds the legacy's texts in two places, held equal by a test.** The recorded
  answers of the Rust model read `test_mnemonic["xpub screens"]` in `spec/stories/legacy_v1.json`
  (six derivations: the canonical key, its SLIP-132 form, the origin); the spec model reads the
  rows of `spec/flows/keys.json` that open the screen, one per entry with the same three forms
  (`the_forms_of_the_key_of_the_stories_are_the_same_in_the_flows_and_in_the_test_mnemonic`,
  `rust/model/src/lib.rs`). Where a wallet holds the key of the device, the Rust model asks it
  for the three forms (`Crypto::xpub_export`) and the texts of the row stand for nothing.
- **What the spec model holds** (`199/spec-model.txt`, `199/spec_model_probe.py`): the screen
  opens with the legacy's text on the seven entries of the menus and on the typed path; the four positions
  of the switches are held for the key of Single key alone, and "Use SLIP-132" is refused on
  taproot. On another account, or another typed path, the tables hold no forms and the spec
  model shows none. A row of a flow cannot copy a variable (a template is expanded one level),
  so for the keys but Single key the part a switch takes off comes back empty there; the Rust
  model writes both parts from the forms the wallet answered (`show_xpub_text`).
- **`journey.py`** reads the code of a master public key against the form the legacy opens with
  (`xpub_shown`: the origin, then the key with the version bytes `slip132_version` picks as embit's
  `detect_version` does; its self-check holds the simulator's own text for the key of the vector
  and for the phrase of 24 words). On the loopback with the real wallet, each journey alone after
  the recovered vector (`--probe`, no node of Core): `export`, `export-more` (three keys) and
  `derivation` pass on the branch, eleven checks of eleven (`199/journey/branch-*.json`); on
  `main` the three fail on the five that judge the form, and pass the six others: the key the
  device says over its console (five) and the title of the screen (one)
  (`199/journey/main-*.json`).
- **The tests of the model and of the wallet**, against the bytes the legacy drew:
  `rust/crypto/tests/qr_payloads.rs` (`the_code_of_a_master_public_key_is_the_origin_and_the_slip132_form`:
  six derivations of the menus, one typed on the keypad, the phrase of 24 words;
  `the_switches_of_a_master_public_key_give_four_positions`, for two phrases;
  `a_path_without_a_slip132_form_has_no_switch`), and the view model
  (`rust/model/src/lib.rs`: the four positions, the switches and their captions, no switch where
  the path has no form, and the forms follow what the wallet answers).

What stays open:

- A story of the suites cannot flip a switch: its actions are a click by label, the PIN, a key
  of a keypad, the words, digits and text (`tools/run_stories.py`), and on the legacy a switch
  has no label to click. So the stories judge the form the screen opens with, and the four
  positions are the tool's and the tests'. The ledger says it: the two rows of `xpub.show` are
  transitions no story fires (`docs/coordination/OBLIGATIONS.md`, 11 added against the ledger of
  the commit of #198, 0 closed: the nine stories pass on the stand-in `xpub_export`, and the two
  rows).
- The card of a code on the legacy says "Click to expand." and a finger on the code makes it
  full screen (`src/gui/components/qrcode.py:206-240`); the port's card has neither
  (`199/pictures/legacy/` beside `199/pictures/port/`). Not of #198, #199 or #200: an issue of
  its own.
