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

- **The cost of `opt-level = "s"` on the board, measured.** The source of the final image,
  built with `CARGO_PROFILE_RELEASE_OPT_LEVEL=s`: 1,581,124 bytes, sha256 `c8bd463d…`,
  516,028 bytes left of the flash; three runs on it against four on the final image
  ([the table](rust-board-04-evidence/profile-s/profile-s.md)). The journeys take the
  same time (`recover` 35.1 to 37.1 s against 36.3 to 37.6 s, `again` 20.9 to 22.0 s
  against 20.2 to 21.4 s), with the same verdicts. The wallet's calls, from `!status`:

  | call | `opt-level = 3` | `opt-level = "s"` | |
  |---|---|---|---|
  | `load_mnemonic` | 597 to 598 ms | 860 to 861 ms | 44 % longer |
  | `review` | 6.30 s | 5.59 s | 11 % shorter |
  | `sign` | 6.38 to 6.39 s | 5.67 s | 11 % shorter |
  | `answer` | 58.3 ms | 53.4 ms | 8 % shorter |

  A user who confirms a transaction waits 5.6 s for the review and as many for the signature
  instead of 6.3 s and 6.4 s, and 0.26 s longer for a key to be loaded. The first screen
  presents in 140 ms instead of 159; heap, errors and verdicts are the same. Why the smaller
  code is faster is not measured here. The profile of the board was not changed (the
  Blockers).
- **The board driven for an hour without a fault of its own.** 15 runs in a row on the final
  image, each one a reset over the console, the six journeys of the brief, and a reset at
  the end that has to bring the board up again (19:10Z to 20:14Z, 50 minutes in the
  journeys): the verdicts are the same 15 times, heap free at boot 12,216,144 every time and
  12,207,572 at the lowest, no error on the console, 30 keys made and all different, and
  the wallet's calls where they were at the first run (`load_mnemonic` 597 to 599 ms,
  `review` 6.30 s, `sign` 6.38 to 6.39 s). The board came up on its own reset at the end of
  every run. One console did not open (run 13, the first attempt: the serial path did not
  answer its negotiation, and nothing had been sent to the board); the run was taken again.
  [The table](rust-board-04-evidence/soak/soak.md) has every run;
  [the log](rust-board-04-evidence/soak/soak.log) has every line the worker said.
- **`main` was merged into the branch, and the tools judge the port as it stands there.**
  `bdf3894` merges `main` at `fc23409` (the addresses of the wallets (#30), the lock, the
  screen of a master public key and the backup request (#40), #25's later amendments); the
  timed wallet forwards the six methods `Crypto` gained, and `2a89127` teaches the tools
  what came in: "Single key" shows the key of `m/84h/1h/0h`, the device refuses to take its
  "Default" wallet twice, `showaddr` and `verify_address` are in the build, the bare word
  `backup` is refused. On the loopback with the real wallet at that tree the six journeys
  pass (`generate` included), the probes `session` and `export-more` pass, and every check
  of the host's table passes
  ([journeys](rust-board-04-evidence/merged-loopback/journey.json),
  [probes](rust-board-04-evidence/merged-loopback/session.json),
  [the other](rust-board-04-evidence/merged-loopback/export-more.json),
  [table](rust-board-04-evidence/merged-loopback/commands.md)).
  The wallet build at `opt-level = 3` does not link at that head (3,680 bytes over; `main`
  alone leaves 5,680); at `opt-level = "s"` it is 1,584,852 bytes.
  On the board, with the image of that build (`12be3b67…`, 1,584,852 bytes,
  `opt-level = "s"`), written once and brought up by the debugger's reset: the six
  journeys of the brief pass whole, `generate` included (key `4630a144`: the code on the
  panel is the key's), the probes `session` and `export-more` pass
  ([the probes](rust-board-04-evidence/merged-board/session.json),
  [the other](rust-board-04-evidence/merged-board/export-more.json)), and every check of
  the host's table passes
  ([the run](rust-board-04-evidence/merged-board/journey.json),
  [the table](rust-board-04-evidence/merged-board/commands.md)).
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

**After the merge.** Defects 1, 2 and 4 were taken by the wallet stack lane in #40 (merged
19:33Z as `fc23409`). With `main` in the branch the journeys, the probes and the table say
so on the loopback with the real wallet
([the table](rust-board-04-evidence/merged-loopback/commands.md)) and on the board
([the run](rust-board-04-evidence/merged-board/journey.json),
[the table](rust-board-04-evidence/merged-board/commands.md)); defect 3 stands.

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
- **Nineteen writes; what a write leaves behind was found, and the worker handles it.** The
  flash was written nineteen times in the window: `4aec8f3a…`, `6d6f44d8…`, `0a0ebce3…` nine
  times, the image with `opt-level = "s"` (`c8bd463d…`) seven times, and the image of the
  merged head (`577de0e7…`, 20:35Z) once; each one after the flash was read whole, and the
  last one found the vector catches set again (a lane before it had used `st-flash`). After
  every write by the worker that followed such a reading the board did not come up (eight
  times, 13:00Z to 18:04Z); the same image written once more brought it up (five times).
  The cause was looked for from 16:19Z to 18:11Z:
  [by hand, with the console watched](rust-board-04-evidence/bring-up/e1.log), [a reset
  after a reset by `st-flash`](rust-board-04-evidence/bring-up/e2.log), [the debug
  registers](rust-board-04-evidence/bring-up/e3.log), and the worker's
  [runs](rust-board-04-evidence/bring-up/board-run-23.log). Two things are left behind by
  `st-flash` 1.8.0 after `read` and `--connect-under-reset write`. The vector catches of
  `DEMCR` are set (`0x01000501`, each time it was read). And the firmware that ran is
  resumed where the write halted it, an address of the new image now: the core was read at
  `0x080d6ecc`, in `Spec::load` of the image that was there and in the fault handler of the
  new one, where it stays, silent. The second write booted because the same image lay under
  the resumed firmware. The worker now resets the board through the gdb server of the
  ST-LINK's tools after every write (`st-util` and `gdb-multiarch`, on the bench host: the
  catches cleared, a system reset): one write, and the board up with its report
  ([run 23](rust-board-04-evidence/bring-up/board-run-23.log),
  [run 24](rust-board-04-evidence/bring-up/board-run-24.log)). A reset with
  `st-flash reset` was tried first and is the wrong remedy: it leaves the catch set, and
  the board then halts at its own next reset (`!reset` is acknowledged and nothing comes),
  as it did from 16:41Z to 17:13Z; the catch was cleared at 17:13Z, and the board has come
  up on its own reset at the end of every run since (the worker checks it and says so). A
  boot report of the image that was on the board before the write no longer counts: the
  board is asked its image. The bound of the grant is two writes: two that do not bring the
  board up leave it alone, with what it ran before written back.
- **The flash is full at `opt-level = 3` once `main` is in the branch.** 6,908 bytes were
  left of 2 MiB by the image this report proves on the board (2,090,244 bytes long, as the
  firmware says it in `!identity`; `size`'s text and data are 40 bytes fewer, which an
  earlier figure of this window counted from), built at `db17eaf`. With `main` at `fc23409`
  merged (`bdf3894`) the wallet build is 3,680 bytes over, where `main` alone leaves 5,680:
  the identity of the image, the figures of the wallet's calls and the entropy of the chip
  take 7,992 bytes. The port without the wallet leaves 1,244,784. `opt-level = "s"` makes
  room (1,584,852 bytes for the wallet build at the merged head, 512,300 left) and costs
  nothing that shows on the board (the Outcome); which profile the board runs is the
  owner's decision, and it was not changed.

## State

- **Board.** Runs the port with the real wallet, the branch with `main` at `fc23409` merged
  in (`bdf3894`): image sha256 `12be3b67…`, 1,584,852 bytes, `image.crc32 0x577de0e7`,
  `opt-level = "s"` (the file is `/tmp/opencode/mission/specte-board-wallet-m1.bin` on
  `ai-legion`). It is at the PIN screen, after a reset, and comes up on its own reset (the
  worker checks it at the end of every run since 17:18Z). The image the first part of this
  report proves, at `opt-level = 3` (`0a0ebce3…`, built at `db17eaf`; the manifest of that
  time is [`images.json`](rust-board-04-evidence/images.json)), is on `ai-legion` as
  `specte-board-wallet-v6.bin` and on the bench as the backup
  `specte-before-20261208-203548.bin`. To restart the board: `!reset` over the console, or
  OpenOCD `reset run`. To put another firmware on: `st-flash` with the backup, then a reset
  by the worker's `reset_by_debugger` or OpenOCD `reset run`, not `st-flash reset`: that
  one leaves the board halting at its own next reset.
- **Seat.** `f469-specter-film`: taken and released by `tools/hw_worker.py` on each run, as
  `specte-rs#mission-20261208~est=1h~…` (`~est=15m~…` in the soak); nobody holds it now.
  The seats board has the entries.
- **Branch and PR.** `mission/wallet-on-board`, pull request #31 against `main`, not merged;
  #25's branch is in it, and `main` at `fc23409` was merged in at `bdf3894` (the PR had
  become conflicting: #25, #30 and #40 landed on `main` during the window). The head is
  `2a89127` for the code, and the documents after it; the gate's result at the head is on
  the pull request's evidence comment.
- **Running.** Nothing of this lane: the node of Core of each run is stopped and its
  directory removed (the tool does it, and on an abnormal end the node goes with the
  process); nothing is left on `ai-legion-small` but the backups.
- **Tools** (`rust/board/tools/`): `journey.py`, `commands.py`, `hw_worker.py`,
  `firmware.py`, and `console.py` with `SPECTE_LOOPBACK`. `commands.py` sends every request
  of the host's table, answers the panels and judges the answers (the same consoles as
  `journey.py`; `commands.json`, `commands.md`, the console log and the pictures in `--out`;
  exit 0 when the table is written whole). Every check passes where the port is as `main` has
  it (since `2a89127`). On the board a tool run starts on a device as it comes from a reset:
  the worker resets it before `--then`, and between two tools of one window the command that
  chains them sends `!reset` itself (the journeys end with a PIN set). One command takes the
  board window:
  `python3 rust/board/tools/hw_worker.py --image <image> --out <evidence> --as
  'specte-rs#<session>~est=1h~<purpose>'`; `--then "<command with {console}>"` runs the
  journeys or the story suites behind it with the seat still held, and `--no-flash` leaves
  the board alone unless it already runs the image. After a write it resets the board by
  the debugger (`reset_by_debugger`), and before the seat is given back it resets the board
  over the console and reads it come up. `journey.py --probe session` and
  `--probe export-more` run the two probes after a recovered key: each prints `PASS` where
  its defect is gone (both are, since #40) and `KNOWN FAIL` while it stands; they are not
  part of a run that is to pass.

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
| The image with `opt-level = "s"` on the board, three runs ([table](rust-board-04-evidence/profile-s/profile-s.md), [a report](rust-board-04-evidence/profile-s/journey-s-1759Z.json), [its console](rust-board-04-evidence/profile-s/console-s-1759Z.log)) | the same verdicts; `recover` 35.1 / 35.9 / 37.1 s; `load_mnemonic` 860 to 861 ms, `review` 5.59 s, `sign` 5.67 s, `answer` 53.4 ms; `rx_errors`, `tx_errors` 0 |
| A write, and the board after it, twice each way ([run 23](rust-board-04-evidence/bring-up/board-run-23.log), [run 24](rust-board-04-evidence/bring-up/board-run-24.log)) | one write each; `DEMCR 0x1000501` read, the core at `0x80d6ecc` and at `0x814fb24`; the catches cleared, the core reset; the boot report, and `!identity` with the image's CRC |
| The board on its own reset | `!reset` acknowledged and the boot report within a second, at the end of every run since 17:18Z (19 runs: the four before the soak and the 15 of it) |
| The branch with `main` merged (`2a89127`), loopback with the real wallet ([journeys](rust-board-04-evidence/merged-loopback/journey.json), [console](rust-board-04-evidence/merged-loopback/journey.log), [probes](rust-board-04-evidence/merged-loopback/session.json), [the other](rust-board-04-evidence/merged-loopback/export-more.json), [table](rust-board-04-evidence/merged-loopback/commands.md), [its report](rust-board-04-evidence/merged-loopback/commands.json)) | the six journeys PASS, `generate` included; the probes `session` and `export-more` PASS; every check of the host's table passes (`showaddr` the vector's address, `verify_address` `success`, the bare word `backup` refused before and after a made key); `addasset`, `dumpassets` not in this build |
| The image of the merged head (`opt-level = "s"`, sha256 `12be3b67…`, 1,584,852 bytes) on the board, written once ([run](rust-board-04-evidence/merged-board/journey.json), [console](rust-board-04-evidence/merged-board/journey.log), [the table](rust-board-04-evidence/merged-board/commands.md), [its report](rust-board-04-evidence/merged-board/commands.json), [the worker](rust-board-04-evidence/merged-board/worker.log)) | booted after the 1. write, and on its own reset; the journeys PASS: recover 37.1 s, export 21.1 s, register 33.8 s, reset 12.9 s, generate 73.2 s (key `4630a144`), again 20.9 s; Core mines what it signs; the probes `session` and `export-more` PASS ([session](rust-board-04-evidence/merged-board/session.json), [export-more](rust-board-04-evidence/merged-board/export-more.json)); every check of the host's table passes: `showaddr` the vector's address (31.4 s), `verify_address` `success`, `backup` taken and the bare word refused, before and after a made key, `sign` 23.4 s, `setlabel`, `slip77`, `signmessage` |
| The soak: the final image driven 15 times in a row (19:10Z to 20:14Z, [the table](rust-board-04-evidence/soak/soak.md)) | the same verdicts 15 times (`generate` fails on the code alone); `recover` 36.3 to 40.8 s, `register` 33.1 to 42.3 s, `again` 20.2 to 21.7 s (the slowest is run 13); heap free at boot 12,216,144 every time, 12,207,572 at the lowest; `rx_errors`, `tx_errors` 0; 30 keys made, 30 different |
| The merged head's builds (`bdf3894`) and host checks | wallet at `opt-level = 3`: does not link, 3,680 bytes over; wallet at `opt-level = "s"`: text 1,584,760, data 84, bss 8,232, image 1,584,852 bytes; recorded answers at `opt-level = 3`: text 852,240, image 852,368 bytes; `cargo host-test` of the board crates 78 + 1 + 11 + 8 pass; clippy `-D warnings` clean (host, all targets; the firmware with the wallet for `thumbv7em-none-eabihf`); `cargo fmt --check` clean for the three board packages |

Not validated, said plainly: a tap on the panel by a hand (the journeys drive the buttons
over the console, as the harness does); a photograph of the panel (the place's camera exposes
no ADB, as the owner said: the pictures are read from the framebuffer); the statistical
quality of the generator (shown: forty-two keys made on the board differ, the twelve before
the soak and the thirty of it, and the words carry their checksum; nothing more); a phrase
of 24 words, a passphrase, mainnet, and the SD card; what the device keeps over a power
cycle (nothing: every boot is a fresh device, the PIN included); the behavior over longer
than a day of work on the bench (the board was driven from 12:15Z to 15:31Z, with a reset
before every story, and for an hour in a row on the final image). The signature of the made
key and of the registered wallet is judged by Core on regtest only.

## Blockers

- **One defect stands for the wallet stack lane** (above), in `rust/model/`, which is that
  lane's: the custom derivation that is a stub. The other three were taken in #40, and the
  journeys, the probes and the table say so, on the loopback with the real wallet and on the board.
- **The profile of the board is the owner's decision, and it now decides whether the wallet
  firmware links.** At `opt-level = 3` the wallet build of this branch does not link once
  `main` is in it (3,680 bytes over; `main` alone leaves 5,680). `opt-level = "s"` makes
  room (512,300 bytes at the merged head) and costs nothing that shows on the board:
  measured, the review and the signature are 11 % shorter and the loading of a key 0.26 s
  longer (the Outcome). The decision is the owner's; the profile was not changed. The
  image this report proves at `opt-level = 3` is the one built at `db17eaf`.
- **The device keeps nothing.** The session and persistence of the brief has no second half
  in the port: no key, PIN, wallet or setting survives a reset, and where a store would live
  (the flash behind the image, the SD card) is not decided.

## Next

1. The owner says which profile the board runs, now that the wallet firmware of this branch
   links only with `opt-level = "s"` (or the wallet stack lane makes 3,680 bytes, and the
   growth to come, fit at `opt-level = 3`). The wallet stack lane takes defect 3, the custom
   derivation; the probes and the checks of the table say the moment it does.
2. The owner says which profile the board runs, and where the device keeps what it keeps.
3. A person at the bench: one tap on the panel during a journey, and a photograph of the
   confirmation next to `confirmation.png`.
4. The word of the owner on #31, which has `main` merged in and nothing of it merged
   (#25 and #40 were merged by the owner during the window; #26, which the window gated,
   is left).
5. Every lane that writes this board's flash with `st-flash`: bring the board up after the
   write with the worker's `reset_by_debugger` or OpenOCD `reset run`, and not with
   `st-flash reset`, which leaves the board halting at its own next reset (the seats board
   says so).

## Cleanup

- Worktree `/root/src/worktrees/specte-rs-mission-hw`: **kept**; pull request #31 is open on
  it.
- Target directory `/root/.cargo-target-specte-mission-board`: **kept** while #31 is open
  (a rebuild of the firmware takes 18 s warm; a cold one about 10 minutes).
- Seat `f469-specter-film`: **released**; the entry on the seats board says what the board
  runs.
- `ai-legion-small`: thirteen backups under `/opt/bench/backups/`
  (`specte-before-20261208-*.bin`, 2 MiB each: two of the legacy firmware, one of the image
  that was on the board before each later write), **kept** for the owner to dispose of; the
  images the worker copied to `/tmp` there are removed by it.
- Target directory `/root/.cargo-target-specte-mission-board-s` (the builds with
  `opt-level = "s"`): **removed** at the close of the window.
- Scratch worktree `/tmp/opencode/merge-scratch` (the rehearsal of the merge, never pushed):
  **removed** at the close of the window.
- Scratch under `/tmp/opencode/mission`: **kept** until the window closes (the evidence is
  copied into the branch); no node of Core runs there now.
