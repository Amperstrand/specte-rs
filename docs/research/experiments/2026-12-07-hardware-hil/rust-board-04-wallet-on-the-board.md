# Report 4: the wallet on the board (2026-12-08)

The port with the real wallet on the STM32F469I-DISCO: it boots, it recovers a key and Core
accepts its signature, it makes keys from the entropy of the chip, a wallet is registered
with it from the host and it signs for it, every one of its answers is judged from the host,
and the harness drives it as it drives the board without the wallet. Every request the legacy
host can make is sent to it too, and each answer is judged. It also shows four defects of the
port, two of them serious, found by the journeys the brief asks for and by the table of those
requests, and reproduced on the board. Mission window of 2026-12-08, lane
`mission/wallet-on-board` (pull request #31, not merged). The evidence is in
[`rust-board-04-evidence/`](rust-board-04-evidence/):
every line of the console of each run, the pictures the board gave, the report of each run
(the ones that failed at something included), the boot report and the story suites, the table
of the host's requests, and the manifest of the images.

Everything below was taken on the image the branch builds, sha256
`0a0ebce30c47787474dc121c2341321eb3b44bc27b71800e2e16fafa3b4f032a` (2,090,244 bytes, the
firmware as it is at commit `db17eaf`), unless another image is named.

## Outcome

- **The firmware with the real wallet boots on the board and says what it is.** `!identity`
  says `wallet: true`, `crypto: specte-wallet`, `entropy: stm32-rng`, `renderer:
  embedded-graphics`, the board (`STM32F469I-DISCO`), and the spec it compiled in. The boot
  report: `sysclk 180 MHz`; SDRAM 16 MiB, quick test PASS, heap 15,241,216 bytes; display
  NT35510 480x800; touch FT6X06; the spec parsed in 244 ms, 1,487,512 bytes of heap in use;
  the first screen 31 ms to draw and 159 ms to present.
- **The image says of itself what the host says of the file.** The chip's CRC unit reads the
  board's own flash at boot; `!identity` says `image: {"bytes": 2090244, "crc32":
  "0x2707073d"}` in 42 ms, and `tools/firmware.py` computes the same two figures from the
  `.bin` (the model of the unit is `specte_device::identity`: a CRC-32 most significant bit
  first, a last group short of four bytes made up with zero bytes). `image_unit: PASS`: the
  unit agreed with the model on the example `123456789`. So a host knows, without writing
  anything, whether the board in front of it runs a given file: a board window on an image
  that is already there begins with a reset over the console, and no flash.
- **The journeys of the brief, in one run** (`tools/journey.py`, the board, 13:56Z,
  [the report](rust-board-04-evidence/journeys-board.json),
  [the console](rust-board-04-evidence/console-journeys-board.log)). Of the six it names, four
  hold, one holds for the public test vector and not for a key of the device's own, and one
  does not hold:

  | journey of the brief | on the board | said |
  |---|---|---|
  | recover a key | PASS, 38.0 s | fingerprint `73c5da0a` and the account's master public key, equal to a derivation written in the tool and to the vector of BIP-84 |
  | export xpubs | PASS for the test vector (19.4 s); **FAIL for a key made on the device** | the code on the panel is the key's for the test vector, because that key *is* the vector; for a key of the device's own it is the vector's still (defect 2 below) |
  | register a wallet | PASS, 32.2 s | Core registers a wallet from the code the panel showed; its first address `bcrt1q8gk5z3dy7zv9ywe7synlrk58elz4hrnegvpv6m` is the one derived here; the device is asked (`Add wallet "Registered"?`, [the panel](rust-board-04-evidence/register.png)) and takes it; it signs for it; Core mines |
  | review a transaction | PASS | the panel shows the inputs, the outputs and the fee ([the panel](rust-board-04-evidence/confirmation.png)); two taps of Confirm |
  | sign and export | PASS | the signed PSBT goes over the console; Core finalizes it, accepts it and mines it, for the recovered key, for the registered wallet and for the key made on the device |
  | session and persistence | **does not hold** | `Lock device` asks for the PIN and locks nothing (defect 1 below); the device keeps nothing over a reset: every boot is a fresh device |

- **A key is recovered, and Bitcoin Core accepts its signature.** The public test vector of
  BIP-84 (`abandon … about`) is entered over the console, as a user would: PIN twice, "Enter
  recovery phrase", the words, Done. A private node of Bitcoin Core (regtest, a directory of
  its own, started for the run and stopped after it) imports that public key, funds its first
  address (`bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk`, 0.5 tBTC), and builds a PSBT from
  it. The board shows the transaction (inputs `0.50000000 tBTC`, from "Default"; two outputs,
  the second one the change the host names, since a watch-only wallet cannot derive its own;
  fee 141 satoshi) and signs it after two taps of Confirm. Core finalizes the signed PSBT
  (`complete: true`), takes the transaction to its mempool, accepts it (`testmempoolaccept`),
  and mines it: `8369ca3016c8313dcf9be685fcdd0f56720abfc26688f986a685829a4c7ace62`, 1
  confirmation. The same journey in the run before: `7e868348…`, 37.3 s.
- **A key is made from the entropy of the chip, and the words on the panel are its words.**
  "Generate new key" on a fresh board: the 12 words are read from what the panel shows (`!fb`,
  decoded, one line at a time where the row numbers say the lines are, through `tesseract`;
  [the panel](rust-board-04-evidence/recovery-phrase-generated.png)): `glove crystal myth fee
  mixed vicious truth million sing torch wreck recipe`, read with one word wrong by a letter
  (`icious`), which the wordlist settles. The words carry the checksum of BIP-39 and derive
  to the fingerprint the board answers, `6a221214`, and to the master public key it answers.
  Core funds that key's address too (`bcrt1qlttukerzxzd3t429cxnyv6fwv7s38jrs8ly8vc`), and the
  board signs: Core mines it, `d23ba68a17c337056191c4f327f10738584d055976da0bafe46b18ba4479f18e`.
  67.4 s with the reading of the export. A second key, after a reset, is another key
  (`c192e322`): the entropy is not a constant. In the run before: `8631f31c`, words `float
  jeans alarm rent air knife dress lunch blood elbow balcony woman`, read without a wrong
  letter, Core `099ee60c…`, 49.8 s.
- **After a reset the board is fresh.** `!reset` boots again to "Choose your PIN code" (the
  first screen 8.5 s after the command as the console link delivers it), and the board
  answers a request for a key with `error: Device is locked`.
- **The harness drives it as it drives the board without the wallet.** `tools/run_stories.py
  --target serial --spec 8eab8c3d --wipe`, every story from a wipe and a reboot, on the
  image the branch builds: the recorded suite 38 stories, 35 pass, 3 skipped, 0 fail, 0 not
  judged, 256 steps, 3.8 to 12.3 s a story (median 8.3 s), 298.9 s in all
  ([log](rust-board-04-evidence/stories-recorded.log)); the edges suite 59 stories, 57 pass,
  2 skipped, 0 fail, 0 not judged, 383 steps, 4.8 to 11.3 s (median 7.3 s), 451.7 s in all
  ([log](rust-board-04-evidence/stories-edges.log)). The same two suites an hour earlier, on
  the image before the last change to the firmware (`6d6f44d8…`, one lint fix apart), with
  the same figures: [recorded](rust-board-04-evidence/boot-and-stories-6d6f44d8-recorded.log),
  [edges](rust-board-04-evidence/stories-6d6f44d8-edges.log). A story stops as skipped at its
  step that needs an SD card; the board has none. (Report 3, the port without the wallet: 35,
  3, 0 with 253 steps, and 57, 2, 0 with 380.)
- **The figures of the wallet on the board**, from `!status` (microseconds, last call; one
  call each in a journey), next to the release build of the loopback on the host (x86-64):

  | call | board (STM32F469, 180 MHz, small tables) | loopback (host) |
  |---|---|---|
  | `load_mnemonic` (BIP-39 seed to key) | 597 ms | 28.2 ms |
  | `review` (PSBT read, sighashes) | 6.30 s | 16.0 ms |
  | `sign` | 6.38 s | 12.4 ms |
  | `answer` (fingerprint, xpub) | 58 ms | 0.10 ms |
  | `generate` (the entropy to words) | 0.12 ms | 0.02 ms |

  A user confirms a transaction and waits about 6.3 s for the review and 6.4 s for the
  signature, with the small tables of the port (what fits the flash, below); the legacy
  firmware's time on this chip was not measured here. Screens: draw and present 224 to 226 ms,
  present alone 156 to 157 ms. `rx_errors` and `tx_errors` 0 over every run; 12.21 MB of
  heap free before and after the journeys (12,216,144 at boot, 12,207,580 after the last).

- **Every request of the host's table is sent, and each answer is judged from the host**
  (`tools/commands.py`, the board, 15:26Z,
  [the table](rust-board-04-evidence/commands-board.md),
  [the report](rust-board-04-evidence/commands-board.json),
  [the console](rust-board-04-evidence/console-commands-board.log); the same table on the
  loopback, [report](rust-board-04-evidence/commands-loopback.json)). The legacy host has a
  table of 18 requests (`commands` of the spec). Each is sent as the legacy sends it, to the
  device holding the test vector, and the panel it opens is answered as a user would. Ten
  commands are answered and the answer is right; five are not in this build; two are a scan
  of the legacy firmware and not a request; one is wrong (defect 4 below). The ten, and what
  judges them:

  | request | the panel it opens | the device answers | judged by |
  |---|---|---|---|
  | `fingerprint` | none | `73c5da0a` | the vector of BIP-84 |
  | `xpub m/44h/1h/0h`, `xpub m/84h/1h/0h` | none | the two account keys | a derivation written in the tool |
  | `getrandom 8` | none | 8 bytes, and other 8 the second time | their length, and that they differ |
  | `listwallets`, `getlabel` | none | `["Default"]`, `Specter-DIY` | what the legacy answers |
  | `addwallet Probed&wpkh(…)` | Add wallet "Probed"? | `success` | `listwallets` says `Probed` afterwards |
  | `sign <PSBT>` | the transaction | the signed PSBT | Core finalizes it, takes it to its mempool and mines it (`f6cbb2a7…`) |
  | `signmessage m/84h/1h/0h/0/0 ascii:…` | Sign message with private key at m/84h/1h/0h/0/0? | a compact signature, base64 | it recovers to the key at that path, derived here ([the panel](rust-board-04-evidence/signmessage.png)) |
  | `slip77` | Send master blinding private key to the host? | a WIF | the key SLIP-77 derives from the words, derived here |
  | `setlabel Mission` | Set device label to: Mission | `Mission` | `getlabel` says `Mission` afterwards |
  | `backup` (`bip39:` and a phrase) | Imported mnemonic: | Confirm is refused | **wrong** (defect 4) |
  | the bare word `backup` | Load this mnemonic to memory? | `success` on Confirm | **wrong** (defect 4) |

  The five others (`set_mnemonic`, `showaddr`, `verify_address`, `addasset`, `dumpassets`) say
  `error: not in this build`. The verifiers are the tool's own, not the port's code: the
  recovery of a compact signature of Bitcoin is an arithmetic of the tool, as the chain of
  HMAC-SHA-512 of SLIP-77 is. On the board a request that opens no panel is answered in
  2.0 s and one that opens a panel in 10 to 12 s; `sign` takes 24.8 s. The panels that show
  nothing of the key are the same pictures from the board and from the loopback, byte for
  byte; so are the two panels of defect 4.

### Four defects of the port, found by the new tools

None of them is in the files of this lane; the wallet stack lane was told at 13:20Z and at
14:22Z with the traces, the pictures and the places in its code, and is told of the fourth
with what is below; nothing is fixed in this branch. The first three have a regression
journey in `tools/journey.py` and the fourth four rows of `tools/commands.py`, ready for
the fix.

1. **`Lock device` does not lock** (the session). After it the panel asks for the PIN, and
   the device goes on answering the host: `fingerprint` and `xpub` are answered over the
   console, a `sign` request draws the whole confirmation screen over the PIN screen
   ([the panel](rust-board-04-evidence/locked-transaction.png)), and one tap of Confirm
   returns a signed PSBT; the panel is back at the PIN. The legacy locks: `lock()` disables
   every host until `unlock()` (`src/specter.py:629`, the menu item at lines 360 and 367).
   In the port the transition of the spec from `menu.main` to `pin.enter` clears nothing, and
   `error: Device is locked` arises only from a key that is not loaded
   (`rust/crypto/src/lib.rs:207`, also `message.rs:96` and `355`), which only a reset brings
   about. The probe `session`:
   KNOWN FAIL, 3 of 6 checks (`a_locked_device_refuses_fingerprint`,
   `a_locked_device_refuses_xpub`, `a_locked_device_shows_no_transaction`); the other three
   pass (the PIN is asked for, the same key after the PIN, nothing kept over a reset). On the
   board 44.8 s ([report](rust-board-04-evidence/probe-session-board.json),
   [console](rust-board-04-evidence/console-probe-session.log)), on the loopback 0.30 s
   ([report](rust-board-04-evidence/probe-session-loopback.json)).
2. **The export on the panel is the test vector's key, whatever the key and the derivation.**
   "Master public keys" → "Single key" shows the master public key of the public test mnemonic
   (`tpubDC5FSnBiZDMm…`, its account `m/44h/1h/0h`), and so does every entry of "Show more
   keys": the device had made the key `6a221214` and answered that key's master public key
   over the console, and its panel showed the vector's
   ([the panel of that export](rust-board-04-evidence/export-of-a-made-key.png); [the one
   for `m/84h/1h/0h`, which reads `[73c5da0a/84h/1h/0h]tpubDC5FS…`: the origin follows the
   derivation, the key does not](rust-board-04-evidence/export-84h-board.png)). The legacy
   derives the key's master public key for the path chosen (`xpubs.py`, `show_xpub`). In the
   port the screen is drawn from the variables of the model, and "the device of the model
   derives nothing, so the test vectors of the spec stand in under their names"
   (`rust/model/src/lib.rs`, at the drawing of the codes); with the real wallet nothing
   replaces the stand-in. The model's own test says so (`xpub_screen_qr_switches_and_captions`:
   "the origin follows the derivation; the code stays the key's xpub"). On mainnet, wallet
   software that registers the device by this code watches a key the world knows. The probe
   `export-more`: KNOWN FAIL, 3 of 6 checks (the code is not the key of `m/84h/1h/0h`, of
   `m/86h/1h/0h`, of `m/49h/1h/0h`); the other three pass: the device's answer over the
   console is the key of each path, as derived here. On the board 64.5 s
   ([report](rust-board-04-evidence/probe-export-more-board.json),
   [console](rust-board-04-evidence/console-probe-export-more.log)), on the loopback 0.44 s
   ([report](rust-board-04-evidence/probe-export-more-loopback.json)).
3. **"Enter custom derivation" is a stub.** The screen "Enter derivation path" has no
   buttons, and the console refuses both a `type` and a `key` of a printable letter there
   ("no transition"). The number buffer fills with `digits`, and the key that is entered
   becomes `"m/" + <the digits>` (`apply_set`, `rust/model/src/lib.rs:1173`); the code shown
   stays the default account's. In the legacy `DerivationScreen` returns the path typed.
4. **The `backup` request of the legacy is not taken, and a request the legacy refuses shows
   the test mnemonic.** The legacy's app takes `bip39: <phrase>` and nothing else
   (`src/apps/backup.py`): it shows "Load this mnemonic to memory?" with the words of the
   request, and Confirm makes them the key; a line that begins with the bare word `backup`
   matches no app, and the legacy answers it with an error and no panel (`src/specter.py:707`).
   In the port the request with `bip39:` is taken for an import, and its panel lists `bip39:`
   as word 1 and the last word of the phrase as number 13
   ([the panel](rust-board-04-evidence/backup-of-the-legacy-form.png)); Confirm is refused
   (`error: Invalid mnemonic`), the panel stays, and the host waits until the user
   cancels. The bare word `backup` opens "Load this mnemonic to memory?" and lists the public
   test mnemonic, `abandon … about`, whatever the key holds and whatever follows the word: on
   a device that had made the key `07740223` the panel was the same picture, byte for byte,
   as on the device holding the test vector, on the board and on the loopback
   ([the panel](rust-board-04-evidence/backup-of-a-made-key.png)); Confirm answers `success`
   and the key stays. The rest of the request is not read either: on the loopback, `backup`
   followed by another phrase opened the same panel, and Confirm answered `success`, the key
   staying ([the console](rust-board-04-evidence/console-explore-backup-loopback.log),
   [the panel](rust-board-04-evidence/backup-with-other-words.png)); that was an exploration
   by hand, not the table. Two places in `rust/model/src/lib.rs`: the row of the command table is
   found by the entry's name and not by the legacy's prefix (`cmd_of`, line 1250: `bip39:`
   falls to `import_mnemonic`, the bare word to the row `backup`), and the panel of the bare
   word is drawn from the test vector, "where nothing is there to show" (`phrase_for`, line
   1068; the row opens its panel at line 1381). The python simulator does the same
   (`python/specter_harness/spec.py`, `_host`), and the port follows it. The hazard is the
   panel: a user who asks the host for a backup is shown, as words to keep, twelve that the
   whole world knows; a host that sends its own words after the bare word is told `success`,
   and the device keeps the key it had. Four rows of the table fail while it stands.

Seen, not chased: a request for `xpub m/84h` (one hardened step) is answered with the key
that the host derives for `m/0h`; the paths of three steps are answered right.

For the UI lane, seen on the panels: the lines of the transaction's outputs start flush at
the left edge of the screen (`confirmation.png`); the dots of the PIN are drawn on
a screen drawn over another (the confirmation over the PIN screen, the `Add wallet`
question: `locked-transaction.png`, `register.png`).

### Defects found on the way, all fixed in the branch or in the tool

1. *A line of the console was 512 bytes.* The first PSBT Core built for the device (588
   bytes) was dropped whole by the line reader, with no answer. A sign request is a line of
   the host's, and a PSBT is longer than 512 bytes: the reader takes 4,096 now.
2. *The self-test of the CRC unit was held against the wrong model.* The first image
   reported `image_unit: FAIL` on the board while its CRC of the whole image was the host's:
   the unit was fed the example made up to four bytes and compared with the model of the
   example as it is ([that run](rust-board-04-evidence/journey-run-3-the-wrong-reference.json)).
   The reference is `crc32_of_flash` now; the unit was right all along.
3. *The reading of the words lost a line, then clipped the tall letters.* `tesseract` on the
   whole picture of the board gave 11 words
   ([that run](rust-board-04-evidence/journey-run-4-the-words-misread.json),
   [the picture](rust-board-04-evidence/recovery-phrase-run-4.png), which shows all 12
   right: `nephew … human`); the lines were read one by one after that, from the rows of the
   digits beside them. On the first run of the new journeys that cut the letters that stand
   taller than the digits (`giggle` read `sioole`, `glad` read `olad`) and the run stopped
   on it: the lines are read with the room to the middle of the gap between them now, the
   whole picture is read beside them as a second reading, and a word still off is settled
   by the checksum; a reading that cannot be established is a journey that fails on record,
   and the run goes on. The picture of that run reads right now.
4. *Clippy refused the constant-size chunks* in the CRC reader and in the entropy filler
   (`-D warnings`): both take `as_chunks::<4>()` now. Nothing changes in what they do, and
   the image changed, so everything above was taken again on the new one.
5. *The reading of a made key's words took another phrase for it, once.* On the loopback a
   line `add` read `rele`, and the search for a phrase that carries the checksum settled on
   one that begins with `phrase`, a word of the note over the list (the second reading, of the
   whole picture, is off by three words where the note has words of the list in it): a phrase
   with a checksum, and not the key's, which the check against the fingerprint said. The
   reading is held to the key now: the device is asked its fingerprint first, and a phrase is
   taken only if it derives to it; the second reading is offered to every line. The picture
   of that run reads right now, and the journeys were taken again on the board with it (the
   last row of the table of checks).

### The board

- **The board was not where the seats board said.** It was to run the port without the wallet
  (`3a15de53…`, report 3); it ran the legacy firmware: its `!identity` is the legacy's, git
  `df349173…`. It was read whole before anything was written:
  `ai-legion-small:/opt/bench/backups/specte-before-20261208-121227.bin` (sha256
  `0b6037dc…`, 2 MiB). The backup the window names, `specter-hil-3380443c.bin`, is another
  build of the legacy firmware and was not touched.
- **Four writes, one boot report that did not come.** The flash was written four times in
  the window: `4aec8f3a…` (the board booted at once), `6d6f44d8…` (at once), and `0a0ebce3…`
  twice. After the third write no boot report came within 180 s, although `st-flash` had
  verified the write; the worker wrote the same image once more and read the board as it
  booted. Why the third boot report did not come is not established. The bound of the grant
  is two: had that one not come either, the worker would have written back what the board ran
  before and left it alone. No write since: the four runs behind it began with a reset over
  the console.
- **The flash is nearly full.** 6,908 bytes are left of 2 MiB (the image is 2,090,244 bytes
  long, as the firmware says it in `!identity`; `size`'s text and data are 40 bytes fewer,
  which an earlier figure of this window counted from). The port without the wallet leaves
  1,238,496. The wallet stack lane's `showaddr` and `verify_address` will not fit.
  `opt-level = "s"` gives about 529,000 bytes of room (1,568,276 bytes for the wallet build);
  which profile the board runs is the owner's decision, and it was not changed.

## State

- **Board.** Runs the port with the real wallet: image sha256 `0a0ebce3…`, 2,090,244 bytes,
  `image.crc32 0x2707073d`, the firmware as it is at commit `db17eaf` of
  `mission/wallet-on-board` (the manifest is [`images.json`](rust-board-04-evidence/images.json)).
  It is at the PIN screen, after a reset. To restart it: `!reset` over the console, or OpenOCD
  `reset run`. To put the legacy firmware back: `st-flash` with the backup below, then, if
  it does not come up by itself, OpenOCD `reset run`.
- **Seat.** `f469-specter-film`: taken and released by `tools/hw_worker.py` on each run, as
  `specte-rs#mission-20261208~est=1h~…`; nobody holds it now. The seats board has the entries.
- **Branch and PR.** `mission/wallet-on-board`, pull request #31 against `main`, not merged;
  it carries #25's branch, which the window merged into the lane for a firmware with the
  console fixes.
- **Running.** Nothing of this lane: the node of Core of each run is stopped and its
  directory removed (the tool does it, and on an abnormal end the node goes with the
  process); nothing is left on `ai-legion-small` but the backups.
- **Tools** (`rust/board/tools/`): `journey.py`, `commands.py`, `hw_worker.py`,
  `firmware.py`, and `console.py` with `SPECTE_LOOPBACK`. `commands.py` sends every request
  of the host's table, answers the panels and judges the answers (the same consoles as
  `journey.py`; `commands.json`, `commands.md`, the console log and the pictures in `--out`;
  exit 0 when the table is written whole). Its checks that fail are `backup`'s while defect 4
  stands. One command takes the board window:
  `python3 rust/board/tools/hw_worker.py --image <image> --out <evidence> --as
  'specte-rs#<session>~est=1h~<purpose>'`; `--then "<command with {console}>"` runs the
  journeys or the story suites behind it with the seat still held, and `--no-flash` leaves
  the board alone unless it already runs the image. `journey.py --probe session` and
  `--probe export-more` run the two probes after a recovered key: each prints `KNOWN FAIL`
  with the checks that fail while the defect stands, and `PASS` when it is gone; they are
  not part of a run that is to pass.

## Validation

| Check | Result |
|---|---|
| Host tests, `cargo host-test` in `rust/board` | 78 unit tests of the device crate (3 of `timed`, 3 of `identity` among them), its stories test, 11 and 8 renderer tests: all pass |
| Clippy `-D warnings` | clean: the device crate (host, all targets) and the firmware for `thumbv7em-none-eabihf`, with and without the wallet |
| `cargo fmt --check` | clean |
| Firmware builds, release | recorded answers 858,552 / 80 / 7,680 (text, data, bss), 858,656 bytes; the real wallet 2,090,128 / 84 / 8,024, 2,090,244 bytes |
| `!identity` on the board, image held against the file by the tool | `bytes` and `crc32` equal, `image_unit: PASS`, 42 ms |
| Journey `identity`, board | PASS: board, wallet, crypto, entropy and renderer said; the unit agrees with the model; the image is the file's; the wallet is the real one; the entropy is the chip's |
| Journey `recover`, board | PASS, 38.0 s: fingerprint and xpub equal to the derivation of the tool and to the vector; Core finalizes, accepts, mines (`8369ca30…`) |
| Journey `export`, board, the test vector recovered | PASS, 19.4 s: the code on the panel (`!fb`, `zbarimg`) is the key of `m/44h/1h/0h` as derived here, and the device says the same over the console. Weak by itself: the key is the vector, and the panel shows the vector's key whoever's is loaded (below) |
| Journey `register`, board | PASS, 32.2 s: Core's first address of the wallet registered from the code is the one derived here (BIP-32 from the public key, Bech32 of BIP-173); the device asks and takes the wallet (`listwallets` says `Default`, `Registered`); it signs; Core mines (`d9db8695…`) |
| Journey `reset`, board | PASS, 12.7 s: the PIN screen again, a key is not answered for |
| Journey `generate`, board | FAIL, 67.4 s, on one check: 12 words read from the panel, checksum of BIP-39, fingerprint `6a221214` and the master public key equal to the device's; Core mines (`d23ba68a…`); **the code on the panel is not the key's** (`the_code_on_the_panel_is_derived_from_the_words`) |
| Journey `again`, board | PASS, 20.2 s: another fingerprint, `c192e322` |
| Probe `session`, board and loopback | KNOWN FAIL, 3 of 6 checks: the key is answered and a transaction is shown while the device is locked |
| Probe `export-more`, board and loopback | KNOWN FAIL, 3 of 6 checks: the codes of `m/84h`, `m/86h`, `m/49h` are the test vector's; the device's answers over the console are the keys' |
| The same journeys and probes, loopback with the real wallet, release | the same verdicts; `recover` 1.1 s, `export` 0.14 s, `register` 1.1 s, `generate` 2.6 s (FAIL on the code); the probes 0.30 s and 0.44 s |
| The journeys as the tool stood at 13:08Z, board, final run | all pass, 37.3 / 12.5 / 49.8 / 20.4 s ([report](rust-board-04-evidence/journey.json), [console](rust-board-04-evidence/console.log)); no export of a made key was judged then |
| Harness, recorded suite, board, the image the branch builds ([log](rust-board-04-evidence/stories-recorded.log)) | 38 stories, 35 pass, 3 skipped, 0 fail, 0 not judged, 256 steps, 3.8 to 12.3 s a story (median 8.3 s), 298.9 s |
| Harness, edges suite, board, the image the branch builds ([log](rust-board-04-evidence/stories-edges.log)) | 59 stories, 57 pass, 2 skipped, 0 fail, 0 not judged, 383 steps, 4.8 to 11.3 s a story (median 7.3 s), 451.7 s |
| The arithmetic of the tool against published vectors | BIP-84 (fingerprint, master public key, first address `bcrt1q6rz28…`), the spec's key of `m/44h/1h/0h`, BIP-173's own example: all equal, at every start of the tool |
| `!status` after the journeys, board | `rx_errors` 0, `tx_errors` 0; heap free 12,207,580 bytes (12,216,144 at boot) |
| Seat given back | `labgrid-client who` lists nobody on `f469-specter-film` after each run; the worker releases in `finally` |

| The host command table, board, the tools as they stand ([table](rust-board-04-evidence/commands-board.md), [report](rust-board-04-evidence/commands-board.json), [console](rust-board-04-evidence/console-commands-board.log)) | 18 entries: 10 commands answered and right; 5 `error: not in this build`; 2 a scan; 6 checks fail, all on `backup` (defect 4) |
| `signmessage`, board and loopback | the signature recovers to the key of `m/84h/1h/0h/0/0`; the same bytes from the board and from the loopback |
| `slip77`, board and loopback | the WIF is the key SLIP-77 derives from the words of the test vector, and from the words of a key made on the device |
| The bare word `backup`, to a key made on the device | the panel lists the test vector's words (`the_words_on_the_panel_are_the_key_s` FAILS); the device answers `success`; the key stays (`07740223`) |
| The `backup` request of the legacy (`bip39:` and a phrase), to a key made on the device | the panel lists `bip39:` as word 1; Confirm is refused (`Invalid mnemonic`); the key stays (`the_words_of_the_request_are_loaded` FAILS) |
| The same table, loopback with the real wallet | the same verdicts; a request takes 0.02 to 0.3 s |
| The journeys with the tools as they stand, board, final run ([report](rust-board-04-evidence/final-journeys/journey.json), [console](rust-board-04-evidence/final-journeys/console.log)) | the same verdicts: six PASS, `generate` FAIL on the code alone; `recover` / `export` / `register` / `generate` / `again` 36.3 / 19.5 / 32.9 / 69.9 / 20.2 s; keys `2f9aaf09`, `7f4271ac` |

Not validated, said plainly: a tap on the panel by a hand (the journeys drive the buttons
over the console, as the harness does); a photograph of the panel (the place's camera exposes
no ADB, as the owner said: the pictures are read from the framebuffer); the statistical
quality of the generator (shown: twelve keys made on the board differ, the words carry their
checksum, nothing more); a phrase of 24 words, a passphrase, mainnet, and the SD card; what
the device keeps over a power cycle (nothing: every boot is a fresh device, the PIN
included); the behavior over hours (the board was driven from 12:15Z to 15:31Z, about three
hours and a quarter, with a reset before every story). The signature of the made key and of the
registered wallet is judged by Core on regtest only.

## Blockers

- **Four defects for the wallet stack lane** (above), in `rust/model/` and `rust/crypto/`,
  which are that lane's: the lock that does not lock, the export that shows the test vector's
  key, the custom derivation that is a stub, the `backup` request that is not the legacy's.
  Until they are fixed, two of the brief's six journeys do not hold on a key of the device's
  own, and one of the host's requests is wrong; the probes, the `generate` check and four
  rows of the table say the moment they do.
- **The profile of the board is the owner's decision.** At `opt-level = 3` the wallet build
  has 6,908 bytes left: the next growth of the wallet (`showaddr`, `verify_address`) will not
  link for the board, or will link over the flash. `opt-level = "s"` makes room (about
  529,000 bytes) and costs speed that has not been measured on this board: the six seconds
  above are at `opt-level = 3`.
- **The device keeps nothing.** The session and persistence of the brief has no second half
  in the port: no key, PIN, wallet or setting survives a reset, and where a store would live
  (the flash behind the image, the SD card) is not decided.

## Next

1. The wallet stack lane fixes the four defects; then `journey.py --probe session` and
   `--probe export-more` say PASS, the `generate` journey passes whole, the six checks of
   `commands.py` that fail on `backup` pass, and the probes join the journeys: one command on
   the board (`hw_worker.py`, above).
2. The owner says which profile the board runs, and where the device keeps what it keeps.
3. A person at the bench: one tap on the panel during a journey, and a photograph of the
   confirmation next to `confirmation.png`.
4. The word of the owner on #25 and #31 (and #26, which the window gated and left): nothing
   of this is merged.

## Cleanup

- Worktree `/root/src/worktrees/specte-rs-mission-hw`: **kept**; pull request #31 is open on
  it.
- Target directory `/root/.cargo-target-specte-mission-board`: **kept** while #31 is open
  (a rebuild of the firmware takes 18 s warm; a cold one about 10 minutes).
- Seat `f469-specter-film`: **released**; the entry on the seats board says what the board
  runs.
- `ai-legion-small`: four backups under `/opt/bench/backups/` (`specte-before-20261208-*.bin`,
  2 MiB each: two of the legacy firmware, one of each earlier wallet image), **kept** for the
  owner to dispose of; the images the worker copied to `/tmp` there are removed by it.
- Scratch under `/tmp/opencode/mission`: **kept** until the window closes (the evidence is
  copied into the branch); no node of Core runs there now.
