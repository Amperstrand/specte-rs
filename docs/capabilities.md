# Capabilities: what a user can do, and where it is proven

Read at `main` `2dafb20`, on 2026-12-14. Each row says what a user does, and what proves
it; the last column says what is built but not proven, so that a pass is not read for more
than it is. The numbers are those of `tools/status.py` and `tools/obligations.py` at that
commit.

## How to read "proven"

The same device application (`specte-device::Session`, `docs/architecture.md`) runs on three
things, and the evidence of one is not the evidence of another:

| where | what it is | what ran there, and when |
|---|---|---|
| the board | the STM32F469I-DISCO, flashed with the image of `main` | 2026-12-10 only: the twelve journeys (12 of 12 pass) on the image of `cd4e6de` with the wallet, and the story suites on the same bytes at `7d4bf6e` (101 stories: 96 pass, 0 fail, 5 skipped for want of a card in the slot). Reports: `docs/research/experiments/2026-12-10-m1-on-the-image-of-main.md`, `docs/research/experiments/2026-12-10-m2-story-suites-on-the-board.md` |
| the loopback | the same application on a host, all console, the real wallet, a card that is an image in a file (and `--flash` for the keystore at rest) | 110 of 110 gate stories on every landing (169 of 169, twice, on `e003f7a`, 2026-12-12, before `sd_host.list_after_save` #386); the fifteen journeys including `power-cycle`, `sd-host`, `qr-sign` (console and `--via scanner`), and `usb-sign`; Sparrow by the card |
| the window | the same application in a desktop window, pixel for pixel what the loopback draws | its tests, and the frames of the experiments of 2026-12-12; a mouse is the finger |

**Everything that reached `main` after the image of 2026-12-10 has run on a host and on no
board**: the driver of the card slot, the order of the PIN keypad drawn from the chip, the
redraw of an animated code on the board, the camera as a host. Each of them says so in its
report under `docs/research/experiments/`.

## Device and session

| what a user does | what proves it | built, not proven |
|---|---|---|
| Sets a PIN at the first start, confirms it, unlocks with it | the stories `onboarding.pin_mismatch`, `pin.wrong_until_wipe`; on the board the journeys `identity` and `session` (2026-12-10) | the digits of the keypad in the order the chip's entropy draws them: tested on the host, not run on a board |
| Locks the device (`Lock device`) and unlocks it again | the journey `session`, on the board (2026-12-10) | |
| Taps the panel, and a tap counts only on the screen the finger went down on: a finger resting where a button will be, under a screen the host brings up or a page that scrolls, taps nothing when it comes up (#515); and a press counts on a screen only once a reading of the panel found it empty of fingers since the screen came up, so a finger that is down at the first reading after a request's screen came up (the device does not read the finger while it answers on the console and draws, about 200 to 260 ms on the board) taps nothing; and under a request a press counts only once the screen has been up for 400 ms; and **the Confirm button of the screens that sign is pressed by holding it for a second**: a tap on it confirms nothing and the button reads "hold to confirm", a finger that leaves or comes up before the count confirms nothing, and the panel shows ten blocks across the top of the screen while it is held, lighting one by one, where no finger on the button hides them and the camera of the bench can count them (#535, #540) | the twenty-four unit tests of `session/tests/gesture.rs` (`specte-device`); and on the simulator of the legacy with a real pointer, `docs/research/experiments/2026-12-20-gesture-across-screens/`: the legacy confirms the request where the port does not, the bar and the words read from the pixels by the tests of `specte-render`; divergences the owner accepted (#515, #535); what the rules do not cover is the person's looking | on a board: not run. The rules are in `specte-device`; with the hold the firmware changes too: the bar is handed to the panel on its own (`show_bar` in `firmware/src/main.rs`), built for the board and measured in its image (1,720 bytes of the flash), not seen on a panel |
| Wipes, or resets: the device starts over | the stories `wipe.cancel`, `wipe.confirm`; `!wipe` and `!reset` on the console. On the loopback with `--flash=<image>` (slice S6-a, #338) a wipe erases the flash image under the keystore: after the tenth wrong PIN, after the wipe of the user and after `!wipe` nothing of what the keystore held is on the image, and an image that is not a volume comes up as a device without a PIN; since the review of #560 no file is taken off before the erase, a volume laid out as the legacy's `f_mkfs` mounts, and a device that does not answer when it is read is an error that erases nothing, the flash of the keystore behind its `Sectors` included since its `read` answers a `Result` (the first prerequisite of S6-b) (`rust/board/device/tests/loopback_keystore.rs`, at a loss of power in each erase too; the two last by the tests of `specte-card` as well: `rust/board/card/tests/nor.rs`, `card.rs`) | the erase is proven on the loopback alone: the firmware keeps no keystore at rest, so on a board a wipe erases nothing of the sectors yet (`CAP.storage`, slices S6-b and S6-c) |
| Is answered nothing by the host before the PIN | the table of `tools/host_session_matrix.py` (a step of the gate); `rust/board/device/tests/session_authz.rs` | `INV.host-off-until-pin` is in course: two differences from the legacy stay open on #149, each a decision for the owner |
| Keeps a key, wallets and a label over a power cycle | **the wallets the host brought, a wallet made on the device, and the label**: the first since #345 (`60b3502`), the second since #374 (`564de04`); kept on the card, under a folder of the port's own, and back once the words are given again; the journey `power-cycle` (#336) on the loopback proves both. **The PIN** (since #384, `482a6f5`, slice S5): a loopback started with `--flash=<image>` keeps its keystore at rest under its PIN on an image of the internal flash (`FlashKeyStore` over the FAT volume of the board), a start asks for the PIN set before and refuses the host until it is given, and the journey `power-cycle` passes whole there (`KNOWN` is empty; a flash of the run is given to every loopback of `journey.py`). **The key at rest** (since #391, `ba51bb2`, slice S7): on a loopback started with `--flash=<image>`, Settings, the storage, `Save key`, `Internal flash` writes the words of the device sealed under `enc_secret` as `keystore/reckless.<name>`, the file the legacy wrote (`rust/model/tests/keystore-of-the-legacy/`, byte for byte through the screens); the start after opens by the PIN with no key in the wallet, and `Load key` on the list loads it with no word typed (the fingerprint, the account key and a signature are the key's: `rust/board/device/tests/loopback_keystore.rs`); a name kept already is asked about, `Delete key` takes the file off, and the wipe takes the keys with the PIN. The words are in no variable of the model, on no line of the console, and not in clear on the image. `load_kept` refuses as before: the key comes through the seam of the keystore (`Model::keystore_step`, `Model::wallet_before`), never from a storage of the wallet's own. On a board none of this runs: the firmware is S6 | `CAP.storage` stays open for the firmware of the keystore and the board: the key at rest (step (c): the owner's word of 2026-12-13, #50 comment 7679706499; the design is `docs/research/2026-12-13-keystore-at-rest.md`) and the PIN set before (step (b)) are proven on the loopback alone (`rust/board/device/tests/loopback_keystore.rs`: the journey `power-cycle`, and the power cycle with a key at rest; `docs/research/experiments/2026-12-14-keystore-flash-loopback/`); nothing of this ran on a board |

## Keys

| what a user does | what proves it | built, not proven |
|---|---|---|
| Makes a new key on the device (`Generate new key`) | the journey `generate`, on the board (2026-12-10) | |
| Recovers a key from 12 or 24 words (`Enter recovery phrase`) | the journeys `recover` and `words24`, on the board (2026-12-10); the key is judged by the host's own BIP-39 and BIP-32 derivation | |
| Recovers with a passphrase, and finds the same key again | the journey `passphrase`, on the board (2026-12-10), after the fix of #51 | |
| Types on the keyboard of a text screen — the passphrase, a name for a seed, a wallet's name — with the shift, the page of symbols, space and the backspace, and Done judges the text as the legacy does (a name is at least one character that is not a space) | the tests `keyboard` of the model (`rust/model/src/tests/keyboard.rs`) and of the device session (`rust/board/device/src/session/tests/keyboard.rs`): a finger types through `Session::touch` on the four text screens (SPECTER-KEYBOARD-05, #442) | not run on a board. The legacy starts these screens from a suggestion (the wallet's name, the first word of the key), the port from an empty text (#68); the keyboard holds 128 characters at most (`port/ledger.json`, `text-keyboard-bound`) |
| Types a recovery phrase on `Enter recovery phrase` — its letters, the backspace, a word of the row of suggestions (at most four), "Next word" where the word being typed is whole or the only one that begins so; Done only where BIP-39 knows the phrase (12, 15, 18, 21 or 24 words and the checksum); Back asks before a typed phrase is left; the "fix" button where the legacy offers it | the tests `keyboard` of the model (`rust/model/src/tests/keyboard.rs`) and of the device session (`rust/board/device/src/session/tests/keyboard.rs`): a finger types the 12-word vector to Done through `Session::touch`, an inactive key takes its tap and does nothing, Back's question and its two answers, the fix button under the table (SPECTER-KEYBOARD-05, #442) | not run on a board. The phrases are the standard BIP-39 test vectors, nothing real; the phrase stays in the screen's own text and leaves with the screen |
| Types a derivation path of their own (`Enter custom derivation`) | the journey `derivation`, on the board (2026-12-10) | |
| Takes words from the host (`Import recovery phrase`) | the tests of `rust/crypto` on the lines of refusal; `rust/board/tools/commands.py` | no story exercises `import_mnemonic` or `backup` (`tools/coverage.py`) |
| Derives words, a WIF, an xprv or raw bytes by BIP-85, and saves or shows them | the stories `bip85.derive_mnemonic`, `bip85.index_too_large`, `qr.bip85_*`, `ways_back.bip85_*`; `rust/wallet/src/bip85.rs` (#171) | |
| Shows the master public keys: of the single key, of the account, in the forms of Specter, Coldcard and BlueWallet, with a derivation of their own; as a code on the panel, or saved to the card | the journeys `export` and `export-more`, on the board (2026-12-10); the stories `xpubs.*`, `qr.xpub_*`; Sparrow imports the file of the account from the card (`docs/workflows.md`) | on the board no hand has read a code off the panel, and no card was in the slot |

## Wallets

| what a user does | what proves it | built, not proven |
|---|---|---|
| Registers a wallet the host sends (`addwallet`), and confirms it on the panel (showing its policy line, #335) | the journey `register`, on the board (2026-12-10); the stories `host.addwallet`, `xpubs.wallet_confirm`; `rust/board/device/tests/loopback_wallet.rs` (#335) and `journey.py --probe power-cycle` (#374 for wallets made on the device) | the policy line on `wallet.confirm` (#335, #374) ran on the host and not on a board |
| Registers a wallet of another device, after the panel says so | the story `host.addwallet_foreign` | |
| Picks the type of a wallet: single key (native SegWit, nested SegWit, legacy) or multisig, the type the device recommends first | the stories `wallet_type.*` | taproot is refused with `not in this build` (D14) |
| Names a wallet, renames it, deletes it (`setlabel`, `getlabel`) | the stories `host.setlabel`, `wallets.rename`, `ways_back.rename_*`, `ways_back.delete_*` | #132 and #226 are open on the way back after a rename and after a second wallet |
| Shows the addresses of a wallet (`showaddr`, `verify_address`) | the model, the stories of `wallets.*` | no story exercises `showaddr` or `verify_address`; #203 is open on the oracle |

## Signing

| what a user does | what proves it | built, not proven |
|---|---|---|
| Reads the whole of a transaction on the panel: what it spends and from which wallet, where it pays, the fee; a slide of the finger moves a review longer than a screen; `Show detailed information` gives the two pages of the legacy | the journeys `session` and `slide` on the loopback; read from the pixels of the panel by the tests of the host; `INV.review-read-whole`, `INV.confirmation-names-the-reviewed-transaction` | `INV.review-read-whole` is in course: on the board's own panel no hand has slid or tapped (#144) |
| Confirms, and the device signs the inputs of its own wallets only, with the signature the legacy would make | `INV.signs-its-own-inputs`, `INV.signature-is-the-legacy-s`: the thirteen answers of the oracle byte for byte (`docs/research/experiments/2026-12-10-usb-wire-protocol/proof/proof.json`); one reading of every input of the PSBT for the review and the signature (#277, #290), on 143 adversarial PSBTs | |
| Refuses what it must: a PSBT it cannot decode, an input whose UTXOs disagree, a negative fee, a request read in part | the tests of `rust/crypto/tests/psbt_reading.rs` and `rust/model`; `INV.request-read-whole-or-refused` | |
| Signs a message (`signmessage`, the format Electrum checks) | the story `host.signmessage`; the hash against Python `hashlib`, the signature recovered to the key of the panel (`rust/crypto/README.md`) | |
| Sets a limit of the fee | nothing: **the device flow sets no fee limit** (`DIV.no-fee-limit`, #289) | the owner's decision of 2026-12-12 (D13): a limit is a later pass |

### How the request reaches the device, and how the answer leaves it

| road | request in | answer out | what proves it | built, not proven |
|---|---|---|---|---|
| the card | `Open SD card file`: the list of `.psbt`, `.txt` and `.json` files, the file picked | the signed PSBT as a file next to the request (`<name>.signed.<fingerprint>.psbt`), and the option to show it as a code | the journey `sd-host` on the loopback (2026-12-12, 16 checks); the five stories of the card, 169 of 169 with a card in every device (and `sd_host.list_after_save`, #386, in the gate); Sparrow end to end (`docs/workflows.md`); what is written is read back with the DOS tools (`rust/board/tools/test_sdcard.py`); the panel draws each file of the list as a button under its header, and a kind without a file as `- NO FILES` (#341, #371; frames in `docs/research/experiments/2026-12-13-sd-select-file/`) | the firmware has the driver of the slot: built and tested on the host, and nothing of the card has run on a board; there the five stories of the card were skipped (no card in the slot), and the list with its files was seen on the loopback alone |
| the camera | the panel asks for the code; the codes come one at a time, in Text, Legacy BC-UR or Crypto-psbt, bounded by `DecoderLimits` (#312) | a code on the panel, in the form that came in, animated every 500 ms (`Session::refresh`, #315) | the journey `qr-sign` on the loopback, in the three forms, over the console (2026-12-12) and through `--via scanner` (#379, 2026-12-14, 58 checks); the codes made by the classes of the legacy themselves; the answer read back by two decoders that agree; the redraw by the clock (`docs/research/experiments/2026-12-12-animated-redraw/`); `rust/qr-encode/tests/limits.rs` (#312) | the firmware reads codes through the scanner since #57 (that part of the software); **no run on a board**: the rig is #57, milestone 4. A code reaches a device by the scanner, or by the `qr` line of the console |
| the wire | the USB host of the legacy, on a socket (`--usb=<host:port>` on the loopback) | a PSBT in by the wire, the review on the panel, the signed transaction back on the wire | the proof of 2026-12-10: thirteen transactions answered as the oracle answers; the journey `usb-sign` on the loopback (2026-12-13, #333): 14 of 14 checks, among them that nothing comes on the wire before the user taps, that a request the user refuses gets the refusal of the legacy and no PSBT, and that the signed bytes are those of `sign` over the console; `rust/board/tools/test_usb_wire.py`, `test_usb_sign.py` | the wire is a port of the loopback, not a USB cable (the timing of a serial link is simulated); no wallet application drove it: the journey plays the wallet; outputs of one key, P2WPKH, only; **the firmware has no USB device driver** |

## The commands of the host

Eighteen commands are in the spec. Nine are exercised by a story that passed on every
executor of the gate (`port/map.json`): `addwallet`, `fingerprint`, `getlabel`, `getrandom`,
`listwallets`, `setlabel`, `sign`, `signmessage`, `xpub`.

- Tested outside the stories, by the tests of `rust/crypto` and `rust/model` and by
  `rust/board/tools/commands.py`: `backup`, `import_mnemonic`, `slip77`. `showaddr` and
  `verify_address` are behind the `Crypto` seam (`rust/model/src/crypto.rs`) and no story
  exercises them; the differential run asks them of the port and of the device
  (`tools/differential`, `docs/research/experiments/2026-12-18-differential-addresses/`).
- **Not ported, an open divergence from the legacy** (`exports-by-file`, #88): the import of
  a wallet from a file of Coldcard, Specter or Blue Wallet that the host sends. The request
  is tried as a mnemonic and refused.
- **Refused with `not in this build`** (D14): `addasset`, `dumpassets`, `set_mnemonic`, and
  a taproot descriptor (`tr(…)`) the host sends with `addwallet` (#471).
- **One request at a time** (#532, decided: accepted): a request of the host while one waits for the user is
  refused with `error: Device is busy`, on the console, on the wire of the loopback and in
  the model, so a request of the console under a request of the camera that waits is refused
  too, where the legacy shows the console's screen and drops the camera's. `tests/one_request.rs`
  in `rust/model` and in `specte-device`, and on the wire of the loopback
  (`rust/board/tools/test_usb_wire.py`, the camera's request waiting behind the socket of its
  scanner); the tests fail where the model replaces. A divergence the owner accepted on
  2026-12-20 (`DIV.one-request-at-a-time`).
- **The name of a wallet the host adds** is what stands before the last `&` of the payload,
  and `Untitled` without one, as on the device. The port trims the name and gives `Untitled`
  to an empty one, where the device keeps both: two documented divergences (#470).

## Not in this build, or behind no device

- **Taproot, Liquid, `set_mnemonic`**: out of scope for the port of Specter-DIY (D14).
- **The smart card**: `specte-smartcard` holds the data format of the legacy applet, a
  keystore and a virtual card, all built and tested. No host boots with it: a user reaches
  none of it (`CAP.smartcard` in course, `DIV.smartcard-keystore-not-legacy`, #137).
  The Satochip is another card, and one a device reaches: `specte-satochip` puts the key of
  the device on it (`docs/satochip.md`). It is proved on the loopback of the host, with a
  real card and with simulators, and on the board of a bench unit with a real card in the
  slot of its shield: the ten journeys in one run, 37 checks of 37 (report 6;
  `satochip-key-on-a-card`).
- **Persistence on the board**: on the loopback with `--sd` and `--flash`, wallets from the
  host (#345), wallets made on the device (#374), and the label survive on the card, the PIN
  and attempt count survive in the internal flash keystore (#384, S5), and a key saved from
  the screens is sealed on the flash image and loads back via `Load key` without re-typing
  words (#391, S7); and a wipe erases the flash under the keystore, `!wipe` leaving the image
  erased (#338, S6-a). **On the board, none of this runs yet**: internal flash persistence
  and sector erase at wipe (`CAP.storage`, #338 slices S6-b and S6-c) are not wired into the
  firmware yet.
- **The USB device driver of the firmware**: not in the build; the host reaches the board by
  the console of the ST-LINK port, and the wire of the legacy is proved on the loopback only
  (the row `the wire` above). A requirement on the driver when it comes, so that it is found
  written before the first line of it: **the wire has no confirm label to give.** A request
  arrives as a request of the host that waits for the user (`rust/board/device/examples/loopback/usb.rs`,
  `console_line`: `{"cmd":"host","request":..}` and nothing else); any other line of the
  console sent on it is a request no app knows; a `confirm` label inside the bytes confirms
  nothing; and a second request while one waits is answered `error: Device is busy`. Proved on
  the wire of the loopback (`rust/board/tools/test_usb_wire.py`: `TheWireCannotConfirm`,
  `TheConsoleIsNotOnTheWire`, `OneRequestAtATime`). What the wire cannot do, a finger still
  can: a press in the first reading after a request's screen came up is not a tap since #531,
  and under a request a press counts only once the screen has been up for 400 ms, and its
  Confirm is pressed by a hold of a second where the wire confirms with a line (#535).
- **A fee limit**: none (#289).
- **Mainnet**: the records are of regtest (the journeys, the stories, the proof of the
  wire); nothing has run on mainnet.

## Where the open differences from the legacy are

`docs/coordination/OBLIGATIONS.md` is the list, generated by `tools/obligations.py` from the
tree and `port/ledger.json`: at `2dafb20` 367 owed (359 open, 8 in course), among them 29
open divergences from the legacy and 6 invariants in course. A number there is read from the
tool, never from this page.
