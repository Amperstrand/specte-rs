# Krux mode

The third face of the device. The Rust application (the session engine, the wallet and its
`Crypto` seam, the renderer, the loopback, the window and the tests) is the one the Specter
frontend runs on; the Krux frontend (`rust/board/krux`, the crate `specte-krux`) is a set of
views, navigation rules and screen layouts written over it. A build chooses its frontend with
the feature `krux` of `specte-device` and the `--frontend` option of the simulators; a build
without the feature has no Krux code. **This is a Specte-RS frontend that mirrors Krux, not an
official Krux firmware distribution.**

Numbers in this page were read on 2027-01-01 from the tree of commit `fef35a4`, from the
recordings of `build/krux/comparison/summary.json` (made by `tools/krux/all.py`) and from
`docs/krux-inventory.json` (made by `tools/krux/inventory.py`).

## What is mirrored, and what is not

The upstream is selfcustody/krux at `v26.11.0`, commit
`659df8d38f2a1f92ca1f96180a818659a2e90240` (MIT). It is read, never changed, and nothing of
it is carried into this tree: not its fonts, not its Python, not embit. The device it is
mirrored on is the primary one upstream, the M5Stack Amigo (a 320×480 panel with a touch and
three buttons: ENTER, PAGE, PAGE_PREV), which the upstream's own simulator runs
(`maixpy_amigo`). What is mirrored is what the user sees and does: every screen by the name
of the upstream's page, its title, its rows in their order, where the focus goes for every
key, which letters the keypad takes and which words match while a mnemonic word is typed,
what each QR code encodes. The pixels are drawn by `specte-render` with its own fonts and
are not judged; the comparison is made on the calls each display makes (`docs/krux.md`,
"The reference and the comparison").

What runs today, verified against the actual upstream:

- **P0, the whole of it**: the disclaimer and its acknowledgment; the Login menu; the menus
  of Load Mnemonic, New Mnemonic, Other Formats, From Storage, Tools and Settings; the
  Settings menu with "Default Wallet" (Network, Policy Type, Script Type — the script types
  follow the policy, as the upstream links them), the namespaces that say they are not
  built, Factory Settings, and Back with its message about the card; the entry of a mnemonic
  on the upstream's keypad (the letters it offers, the autocomplete, "Done?", "Are you
  sure?" at Esc), the mnemonic editor (twelve words in one column, twenty-four in two, Go,
  Esc), the wallet's information and its menu, Load Wallet and the Home menu; the passphrase
  typed on its keypad (its keysets changed by the More key), reviewed and kept.
- **P1**: the account key as text (XPUB, ZPUB, the path and the key in lines, the box) and
  as QR; the addresses of both branches (the page of six, its next page) and an address as
  QR with its number; the mnemonic as a plain QR and as a SeedQR; a mnemonic read from a
  plaintext QR by the camera into the editor, twelve or twenty-four words ("Load Mnemonic",
  "QR Code"; every other QR — SeedQR, Compact SeedQR, a KEF, a UR — says it is not built);
  the QR screens ending in
  the upstream's menu (Return to QR Viewer, Toggle Brightness, Save QR Image to SD Card
  disabled, Print as QR disabled, Back to Menu); a passphrase changed for a loaded wallet
  ("Add or change wallet passphrase?"); the About page; Reboot and Shutdown with their
  prompts.

What says it is not built, on its own screen, and waits for a button: New Mnemonic by
camera, by words, by D6 and by D20; Tinyseed, OneKey KeyTag, both Binary Grids, Word
Numbers and Stackbit 1248; From Storage (no encrypted mnemonic can be made); the tools
(Datum Tool, Device Tests, Descriptor Addresses, Flash Tools, Remove Mnemonic); the
namespaces Encryption, Hardware, Language, Persist, Security and Appearance; Wallet
Descriptor, Customize, BIP85 and Mnemonic XOR; Scan Address and Export Addresses (the
Amigo of this build has no card); **Sign PSBT and Sign Message**; the transcription modes
of the QR view (the grids a SeedQR is read from); Compact SeedQR and every encrypted QR.
`docs/krux-inventory.json` lists every menu, every item, whether it is built, says it is
not, or is disabled, and the stories that reach and take each: 68 of the 95 items are taken
by a story, and 42 screens are reached (`tools/krux/inventory.py`, 2027-01-01, `6bb4562`).

## Selection

```
cd rust/board && cargo build -p specte-device --features krux --example loopback --target x86_64-unknown-linux-gnu
./target/x86_64-unknown-linux-gnu/debug/examples/loopback main --frontend=krux   # boots into the disclaimer
cd rust/board && cargo host-run -p specte-device --features krux --example window -- main --scale 1 --frontend=krux
```

The browser module selects it too (since 2027-01-01): the page takes `?frontend=krux`, and
its header has a control that boots the device into either frontend and keeps the choice in
the address. In the Krux mode the page shows the 320×480 panel; the first press of a key
only wakes the buttons, as on the device, which has a touch; the keyboard is PRESS, KEY1
and KEY2; a tap on the panel works as the device hit-tests it. The mode has no keystore and
no card and persists nothing: no seed, no passphrase, nothing typed and no setting of its
own reaches the browser's storage, and its boot opens no database of the browser and reads
no saved device image. The stories of the Specter frontend are not played on it. The module
is built with the feature (`tools/wasm-emulator/build.sh`, whose default carries `seedsigner`
and `krux`); a module built without it refuses the choice with the device's own words
(`KRUX_NOT_BUILT`).

`Frontend` (`specte_device::Frontend`) names the three; `Session::with_krux(ui)` is the
session of the Krux frontend. The console says which one is up: `!identity` carries
`"frontend"`, and the screen event's `screen` is the upstream's page (`Disclaimer.show`,
`Menu.run_loop`, `PubkeyView._pub_key_text`, `Addresses.list_address_type`, ...). The panel
is 320×480 in this mode, 240×240 in the SeedSigner one and 480×800 in the other;
`display_of(frontend)` says so.

The keys of the device are `PRESS`, `KEY1` and `KEY2` (and their long presses, which the
upstream takes as swipes): `{"cmd":"button","value":"KEY1"}`. The Krux frontend takes no
PIN, no text and no request of a host: each is refused, never answered, so that one
frontend cannot stand in for the other's checks. The console's `mnemonic` shortcut reads the
words whole, as the Specter stories' shortcut does, and refuses an invalid mnemonic (D21).
The network of the simulator (`main`, `test`, `regtest`) is the default wallet's network
setting at boot (the testnets of the device are the Krux testnet); the Network setting then
turns between `main` and `test` as the upstream does, and the key is derived at the coin
type of that setting.

## The reference and the comparison

The reference is the actual upstream application, run from its pinned checkout by
`tools/krux/ref.py`: the real pages over the upstream's own simulator mocks, with a scripted
input, a virtual clock, the hardware mocked as the upstream's simulator mocks it, and a
record of every call the panel's `lcd` mock receives (the strings with their place, the
fills, the outlines, the lines, the QR codes by the hash of what they encode, the clears).
The Rust half is `rust/board/device/tests/krux_stories.rs`, which replays the same stories
on `Session::with_krux` through the console and records the same calls
(`specte_krux::layout::draws`). `tools/krux/compare.py` aligns the two recordings step by
step — the multiset of the calls each display made since its last clear — and
`tools/krux/all.py` drives both and writes `build/krux/comparison/` (`summary.json`,
`report.md`). One equivalence is written there and one only: an outline of the upstream and
a fill of the frontend over the same rectangle are one selection.

The stories are `spec/krux/stories/*.json`, composed deterministically by
`tools/krux/gen_stories.py` on the upstream's own keypad rules (`tools/krux/plan.py`):
`p0.json` and `p1.json` are the journeys by priority, `p1_camera.json` the two journeys
that pass a frame to the camera (`{"qr": <what the code says>}`, shown while a scan is
open), `p0_tap.json` and `p1_tap.json` the three journeys of the touch
(`{"tap": <cell>}`, a cell of the panel as the upstream's touch takes an index: a row of a
menu, No then Yes on a prompt, two words a row and then Esc and Go on the editor);
`p2_walks.json`, `p2_walks_b.json` and `p2_walks_c.json` are thirty random walks
of sixty presses each, from the seeds `0x4B525558`, `0x52414E44` and `0x44495633`, the
same on both sides. The steps are written in the notation of `tools/krux/steps.py` — `A`, `B`,
`C` a press, `LA` a press held, a number after either repeats it (`A4`), `{A4 C}11` a run of
steps repeated, `T<n>` a touch on a cell, `Q(payload)` a frame — which both executors expand
into the objects above (the Rust story runner carries the other half of `expand`, with the
answers of the Python as the vectors of its test): the eight files are 27,240 bytes together,
where the same 123 stories as arrays of objects were 261,307 (`git ls-tree -l`, 2027-01-02,
the files of #685 against those of `4cdc4dc`). Every story states its start: the disclaimer acknowledged or not, the
settings of the upstream, a device with no stored mnemonic and no card.

| what was compared (2027-01-01, the tree of commit `6bb4562`) | |
|---|---|
| stories | 123 (33 journeys — 12 of P0 and one of its touch, 18 of P1, two by the camera and two by the touch — and 90 random walks in three corpora) |
| steps compared (one per input) | 7180 |
| steps equal | 4793 (66.8%; 1831 of the journeys' 1833, 2962 of the walks' 5347) |
| steps divergent, by their cause (`tools/krux/compare.py` names each) | 2387: 2204 of a feature not built, 180 of a scan opened by a walk with no camera in the simulator, 3 of the simulator ending at a reboot, **0 unresolved** |
| steps not compared | 53 (a walk goes on after the upstream's simulator ended the application at a reboot) |
| journeys equal at every step | 32 of 33 |
| random walks equal at every step | 11 of 90 |

Thirty-two of the thirty-three journeys are equal at every step — 1831 of the journeys' 1833
steps — including the three of the touch (the rows of the menus and the ways back, the
editor's Go and Esc asked and answered; 19, 81 and 80 steps) and the ones that read the wallet: the account key in both its versions, the
key expression of the QR, and the first addresses of both branches are the same on both
sides, embit on the upstream's and `specte-wallet` on this side; the twenty-four words that
verify are typed (`p1_words_24`) and read from a QR (`p1_qr_plain_24`) on both sides, and
the same words with "about" twelfth do not verify and the editor says so
(`p1_words_24_invalid`). The one that is not (`p1_backup_qr`) is equal for 78 of its 80 steps
and ends where it takes, on purpose, the two items of the Backup menu that say they are not
built. A divergent step in a walk is one
of the causes above: the frontend drew its screen saying a feature is not built where the
upstream went on with it (2204 steps, in the walks mostly: the camera, the dice, the formats),
the upstream's simulator failed its camera where the frontend waits for a frame on its
virtual one (180 steps), or the simulator ended the application where the frontend reboots
(three steps: `p2_walk_01`, `p2_walk_16` and `p2_walks_b_17`). Eleven walks of ninety are equal at every step; the others step
into what is not built, and say so on the screen at the same input as the upstream leaves
the built path. The comparison stops with exit code 2 while any divergence is unresolved.

### What the comparison taught (and the frontend now mirrors)

- The script types follow the policy: `policy_type` is a `LinkedCategorySetting` that sets
  the categories and the default of `script_type`; Multisig lists `Legacy - 45`, `Nested
  Segwit - 48` and `Native Segwit - 48`. The walk `p2_walk_05` stood unresolved until it did.
- The account's path is `m/84h/0h/0h`, its three steps hardened; a coin-type step left
  plain sends the key elsewhere and nothing on the screen says so. The account key, its
  zpub, the key expression and the first addresses are the test vector of BIP-84
  (`rust/board/krux` tests, "the account key and the addresses are those of the BIP-84
  vector"), checked against the vector and against embit.
- The QR of a key, of an address or of a SeedQR is `SeedQRView.display_qr`: the title a
  padding under the QR offset of the display, PAGE turning the brightness, ENTER opening the
  menu of the QR, which ends the screen on "< Back to Menu". Only the About page's code and
  the mnemonic as plaintext are `Page.display_qr_codes`, with their hint of the brightness.
- The public key's text is an information box: the path and the key in lines of the
  columns of the panel, the menu under the box a blank line lower, at 240 with nine lines.
- The fingerprint is written with `⊚` (U+229A) and a thin space.
- An address is listed as `0.` and a thin space before it, shortened in the middle where it
  does not fit; its QR has that prefix for title, the words of the title one in two drawn in
  the highlight colour.
- `Home.passphrase` asks "Add or change wallet passphrase?" before its editor opens.
- The capture of a QR draws one line, "Press PAGE to toggle mode", a line over the last two
  of the panel (`BOTTOM_LINE - FONT_HEIGHT * 2` on the Amigo), over the camera's preview; a
  plaintext mnemonic QR of twelve or twenty-four words goes to the editor, with the
  fingerprint as the typed words show it. Any other QR opens the upstream's format
  guessers (grids of blocks), which are not built here and say so.
- A twenty-four word phrase does not verify by its words alone: `abandon` ×23 and `art`
  verifies (the entropy of all zeros in 32 bytes); the same with "about" twelfth does not,
  on the upstream as here (checked with embit).
- The touch takes the index of a cell of the panel (`touch.py`: the row of its regions
  times the column), not a thing the screen lists: on the editor the cells are two words a
  row and then Esc (24) and Go (25), whatever the length of the mnemonic, and a tap on a
  word opens the keypad on that word; on the keypad the index is the key's, taken only when
  the key is among the possible ones; No is 0 and Yes 1 on a prompt. The journeys of the
  touch found four defects that the buttons never reach: a finger on the editor's Esc hit
  Go, the prompt's regions were bound the wrong way round, the panel's tap went through the
  Specter frontend's click-by-text, and under a finger the editor drew its row lines
  elsewhere and not the line down the middle. Each is fixed with a test (`rust/board/krux`,
  `a_finger_on…`), and the first press of a button after a touch only wakes the buttons, on
  both sides.

### Known divergences

None is approved: no intentional divergence is recorded for the Krux frontend. The
differences that stand are all named by the comparison's causes — features not built, which
say so on the screen — and by these lines:

1. **The touch of a key on a keypad is not compared.** The upstream's Amigo display flips
   the x of what it draws (the panel is mounted the other way); the reference record flips
   with it, and the frontend's regions answer what is drawn. For a prompt the regions were
   checked against the upstream's (`Page.prompt`); the editor's Esc and Go lie in the
   upstream's two cells (`_map_words`), and a row of an editor of twelve words is the half
   where its word is drawn, where the upstream gives a word the whole width of the row: a
   tap on the other half reaches no word. The keypad's regions answer the key drawn where
   its cell is, and no story taps a key there (the simulator delivers a tap on a key only
   as its index).
2. **The QR modules differ in their count**: the encoder is the tree's (`specte_model::qr`),
   not the `qrcode` of the firmware. What a code encodes is compared by its hash and is
   equal; the modules are not compared.
3. **A flash of a moment** ("SD card not detected.") stays on the simulator's panel until
   the next input where the window has no tick of its own; the upstream clears it after
   2.5 s. In the stories the clock steps past it.
4. **The grid modes of the QR view** (Line, Region, Zoomed Region, Transcribe) are not
   built: the SeedQR says so on its first PAGE instead of drawing "Swipe to change mode" and
   the grids.
5. **Networks**: the upstream knows mainnet and testnet; the simulator's `regtest` is the
   Krux testnet.
6. **The camera's preview is not drawn.** While a scan is open, the device shows the
   camera's picture on the panel under the title; the frontend's virtual camera has no
   picture and it draws the title alone. The preview is the hardware's image, drawn by the
   simulator's own mock of the display, and is in no record on either side: the comparison
   is of what the application draws.
7. **On the screen of the capture a finger does nothing.** The upstream's capture loop ends
   on a touch (`qr_capture.py`, `qr_capture_loop`); the frontend's capture screen draws no
   region and ends on a button alone.
8. **The header of a double mnemonic carries no `*`.** The upstream adds it to the header of
   the editor when both halves and the whole verify (`mnemonic_editor.py`,
   `is_double_mnemonic`); the frontend draws the header without it. No story reaches it: the
   test phrases are not double mnemonics.

## The simulator

The upstream's simulator (`simulator/` of the pinned checkout, run under Xvfb as
`tools/wasm-emulator` runs the window) is what the reference executor drives; nothing of it
is re-implemented here. Its limits, as the walks met them:

- **The camera** is the simulator's own: its mock of `sensor` has no webcam, and a scan
  opened by a story that passes no frame ends on the upstream's "Error:" screen with
  OpenCV's assertion (`cvtColor` over an empty image) — as 182 inputs of the walks did,
  where the frontend waits for a frame on its virtual camera (`{"cmd":"qr","frame":...}`).
  A story that passes a frame gives the camera a picture by the simulator's own mechanism,
  the one its `--sequence` runs use (`SequenceExecutor.camera_image`, read by the mock of
  the sensor and decoded by its pyzbar): the QR of the payload, drawn by the real `qrcode`
  package. Only those stories get a camera; the others keep the simulator's behaviour
  without one.
- **A scan waits for ever** where no frame comes and no button is heard: the capture loop
  reads its buttons from the hardware, not through the input the executor scripts, and a
  press inside an open scan is not delivered — the executor has not made the Amigo's heard.
  No story presses one; a story that opened a scan and neither passed a frame nor left it
  would end at the executor's sixty seconds, and its recording would say so.
- **Reboot and shutdown end the application**: `machine.reset` raises the simulator's QUIT,
  so a story that reboots ends there on the upstream's side (`p2_walk_16`); the frontend's
  reboots start over.
- **The card and the flash are folders the stories share**; two reference runs at once
   contaminate each other, so `tools/krux/all.py` records one story at a time.
- **The power manager claims a battery** the Amigo does not have; the executor says the
  device has none, as the Amigo has none (with one, the Login menu lists "Shutdown" and the
  status bar is drawn with no wallet loaded).

## Security

- Synthetic material only: the mnemonic of the stories (`abandon ... about`, the entropy of
  all zeros), the twenty-four words that verify (`abandon` ×23 and `art`), the same with
  "about" twelfth, which does not, the alphabetical twelve that do not verify,
  and the passphrase `hunter2`; nothing real is typed, recorded or committed. The
  recordings of the passphrase's entry and of its review are masked on both sides, and the
  story runner asserts that no recording of any step contains the passphrase.
- One implementation of BIP-39, BIP-32, derivation and descriptors: `specte-crypto` behind
  the `Crypto` seam; the word list is `specte_model::wordlist`, the QR encoder
  `specte_model::qr`. The frontend's own code is screens, navigation and layout.
- The key's wallet goes on the device's list when the key is read, by the seam the Specter
  device adds a wallet by (`device_wallet_descriptor`, then `add_wallet`, which checks that
  the key owns it and that the keys are of the device's network): the addresses are read
  against it, nothing else of the Specter frontend is reachable.
- An invalid mnemonic is refused, on the keypad (Go does nothing, the word is typed again)
  and on the console (D21, #501): the same validation, the same decision.
- The letters typed are never in a snapshot, a console event or a frame: the note of the
  entry counts them. The passphrase, and the words of a mnemonic as the wallet holds them,
  are in `Zeroizing` buffers and go when the view does. The words as they are typed, the
  rows of the editor and the payload of a QR are plain copies that are freed un-wiped (a
  follow-up of the review of the lane; the recordings stay on the test mnemonic).
- One frontend cannot stand in for another: the Specter session refuses the device's keys by
  name, the Krux session refuses a PIN, text and every request of a host, and nothing of one
  is reachable from the other.
- **No transaction is signed in this mode**: "Sign PSBT" and "Sign Message" say they are not
  built. Nothing here is a qualification of hardware, of the Krux firmware, or of any
  production security.

## Not in this build

The signing of a PSBT and of a message (the seam has `review` and `sign`, and the Specter
frontend's flow uses them; the Krux pages that read a PSBT by QR are not mirrored), the
multisig and miniscript policies beyond their settings, the encrypted mnemonic and its
storage, the generation of a mnemonic (camera, dice, words), the backup formats beyond
plaintext QR and SeedQR, the tools, the persistent settings and the languages. GitHub Pages
publishes the module of the default build (the Pages workflow); this page says what it
carries.
