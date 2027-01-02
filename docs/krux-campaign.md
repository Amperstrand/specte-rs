# The Krux campaign (KRUX-MODE-08), 2027-01-01

The record of one unattended window, kept in the tree so that the next session reads it instead
of repeating its discovery. What is true of the frontend itself is in `docs/krux.md`; what the
owner decided is D24 (`docs/coordination/DECISIONS.md`). This page says what was asked, what
was done, how each thing was verified, what was not, and where everything stands.

## 1. The mission and the session

| | |
|---|---|
| mission | KRUX-MODE-08: a functional Krux frontend in `Amperstrand/specte-rs`, by the method of the SeedSigner campaign (SEEDSIGNER-MODE-06), for eight hours unattended |
| session | `sess_c560e90d-ee2b-402f-82c8-f96dd1e0dedd`, model `zai/glm-5.4`, no subagent |
| window | 2027-01-01, 04:31Z to 12:31Z (UTC+8 in the logs of the sandbox); the record is written at its end |
| repository | `Amperstrand/specte-rs`, `main` at `53fa0f2` at the start and at the end (nothing landed) |
| lane | `lane/krux-frontend-01`, from `53fa0f2`; its commits are listed in section 13 |
| upstream | selfcustody/krux `v26.11.0`, commit `659df8d38f2a1f92ca1f96180a818659a2e90240` (MIT), read-only, never changed; its simulator and its dependencies (embit among them, in its own virtual environment) run from its checkout only |
| hardware mirrored | the upstream's primary device, the M5Stack Amigo: a 320×480 panel with a touch and three buttons |
| what ran | the sandbox of the session: Linux, 2 cores, no root; Xvfb for the simulator; Rust by the pin of the tree; the upstream's simulator under its own `.venv` |

The security constraints of the mission held, and are restated in section 10.

## 2. What is implemented, and what is only there

Separately, as the mission asks:

**Implemented and tested on the simulator** (`docs/krux.md`, "What is mirrored"):

- P0 whole: the disclaimer and its acknowledgment; the Login menu; the menus of Load Mnemonic,
  New Mnemonic, Other Formats, From Storage, Tools and Settings; the Settings menu and the
  Default Wallet settings, the script types following the policy type as the upstream links
  them; the entry of a mnemonic on the upstream's keypad (letters, autocomplete, "Done?",
  "Are you sure?"), the mnemonic editor, the wallet's information, Load Wallet, the Home menu;
  the passphrase typed on its keypad, reviewed and kept; Reboot and Shutdown with their prompts.
- P1: the account key as text (XPUB, ZPUB, the path) and as QR (the key expression); the
  addresses of both branches and an address as QR with its number; the mnemonic as a plain QR
  and as a SeedQR; the QR screens ending in the upstream's menu (Return to QR Viewer, Toggle
  Brightness, the two items disabled without a card or a printer, Back to Menu); the passphrase
  asked for before its editor ("Add or change wallet passphrase?"); the About page.
- Every way that is not built says so on its own screen and waits for a button: New Mnemonic
  by camera, by words, by D6 and by D20; Tinyseed, OneKey KeyTag, both Binary Grids, Word
  Numbers and Stackbit 1248; From Storage; the tools; the namespaces of Settings; Wallet
  Descriptor, Customize, BIP85, Mnemonic XOR; Scan Address, Export Addresses; Sign PSBT and
  Sign Message; the transcription modes of the QR view, Compact SeedQR and the encrypted
  formats. No menu entry claims a support it does not have.

**Not implemented**: the signing of a PSBT or of a message, the multisig and miniscript
policies beyond their settings, the encrypted mnemonic and its storage, the generation of a
mnemonic, the backup formats beyond the plain QR and the SeedQR, the tools, the persistent
settings and the languages.

**Independently qualified**: nothing. The differential comparison is the lane's own evidence;
no review was asked for, no gate ran on this tree.

**Merged**: nothing — no credentials to push with (section 12). **Deployed**: nothing — the
GitHub Pages workflow publishes the module of the default build, and this tree is not on
`main`. **Physically verified**: nothing — no device was flashed, as the mission forbids
without the owner's word.

## 3. The journeys: discovered and tested

The inventory is written by the machine from two sources (`tools/krux/inventory.py`): the
menus of the crate as the `inventory` example prints them (each item citing the upstream line
that builds it), and the recordings of the stories (which menu each story reached, which item
it took). `docs/krux-inventory.json` (2027-01-01, the tree of commit `6bb4562`):
**21 menus, 95 items: 62 built, 30 that say they are not built, 3 disabled; 68 taken by a
story; 42 screens reached.**

The stories (`spec/krux/stories/`) are composed deterministically by `tools/krux/gen_stories.py`
on the upstream's own keypad rules: `p0.json` (12 journeys), `p1.json` (16 journeys),
`p1_camera.json` (2 journeys that pass a frame to the simulator's camera), `p0_tap.json` (1)
and `p1_tap.json` (2) by the touch, and three corpora of walks
(`p2_walks.json`, `p2_walks_b.json`, `p2_walks_c.json`: 30 random walks of 60 presses each,
from the seeds `0x4B525558`, `0x52414E44` and `0x44495633`), **123 stories, 33 journeys and
90 walks, 7233 inputs**. Each states its start: the disclaimer acknowledged or not, the settings of the
upstream, a device with no stored mnemonic and no card. A journey has three kinds of
input: a button of the Amigo, a tap (`{"tap": <cell>}`, a cell of the panel as the upstream's
touch takes an index: a row of a menu, No then Yes on a prompt, two words a row and then Esc
(24) and Go (25) on the editor), and a frame of the camera (`{"qr": <what the code says>}`). In their files the steps are written
in the notation of `tools/krux/steps.py` (`A`, `B`, `C`, a run counted `A4`, `{A4 C}11`, `T<n>`,
`Q(payload)`), which both executors expand: the eight files went from 261,307 bytes to 27,240
(2027-01-02, `git ls-tree -l`), the 123 stories and their 7,233 inputs unchanged.

## 4. The differential comparison

The method is `docs/krux.md`, "The reference and the comparison": the actual upstream run from
its pinned checkout by `tools/krux/ref.py` (its simulator's mocks, a scripted input, a virtual
clock, a record of every call its panel's `lcd` receives), the same stories replayed on
`Session::with_krux` by `rust/board/device/tests/krux_stories.rs` (which records
`specte_krux::layout::draws`), and `tools/krux/compare.py` over the two recordings per input.
Visual metrics are kept apart from the functional comparison: the pixels are never judged, the
strings, their places, the filled rectangles and the QR data are.

| what was compared (2027-01-01, the tree of commit `6bb4562`) | |
|---|---|
| stories | 123 (33 journeys — two by the camera, three by the touch — and 90 random walks in three corpora); 7180 inputs compared, 53 not compared |
| inputs equal | 4793 (66.8%; the journeys 1831 of 1833, the walks 2962 of 5347) |
| divergent, all named | 2387: 2204 of a feature not built (the frontend says so where the upstream went on), 180 of the simulator's camera, 3 of the simulator ending at a reboot, **0 unresolved** |
| journeys equal at every step | 32 of 33 (the 33rd ends on the two not-built items it takes on purpose) |
| random walks equal at every step | 11 of 90 |

**What the comparison found, and the frontend now mirrors** (`docs/krux.md`, "What the
comparison taught"): the script types follow the policy type; the account's path is
`m/84h/0h/0h`, all three steps hardened (a coin type left plain sent the key elsewhere and
nothing on the screen said so); the QR of a key, of an address or of a SeedQR is
`SeedQRView.display_qr` (the title, PAGE's brightness, ENTER's menu) while the About page and
the plain mnemonic are `Page.display_qr_codes`; the public key's text is an information box with
the menu a blank line lower, at 240; the fingerprint is written `⊚` and a thin space; an
address is listed `0.` and a thin space; `Home.passphrase` asks before its editor opens; on the
public key's screen a press redraws the menu's area alone, never the box above it.

**The camera.** The reference executor gives the simulator's camera a frame the way its own
`--sequence` does (`kruxsim/sequence.py`: its `SequenceExecutor.camera_image`, read by the
mock of `sensor.snapshot` and cleared when a code is found): two journeys show the test
mnemonic as a plain QR, of twelve and of twenty-four words, and the editor opens with the
fingerprint as the typed words show it; an invalid phrase, a QR of another format and a frame
with no scan open are refused (the Robot journey says each). The capture of a QR draws one
line over the last two of the panel, a line over the camera's preview.

**The touch.** A tap on the panel is delivered by the device's hit test, as the upstream's
`Menu.run_loop` delivers a cell: three journeys walk the rows of the Login, Load Mnemonic,
Settings and Home menus and the ways back, the editor's Go then the wallet's rows, and its Esc
asked and answered No then Yes. They found four defects that the buttons never reach, each
fixed with its test: a finger on the editor's Esc hit Go (the regions of Esc and Go pass their
own index, 24 and 25, and the selection took it for a row); the prompt's regions were bound
the wrong way round under the Amigo's mirrored x (No is drawn on the left at x=62 and Yes at
x=228: a finger on No answered Yes and the other way); the panel's tap went through the Specter
frontend's click-by-text; and under a finger the editor drew its row lines at wrong places and
not the line down the middle between Esc and Go. On the first press of a button after a touch
both sides only wake the buttons. The keypad's keys are not tapped by a story: the simulator
delivers a tap on a key only as its index.

Every discrepancy is classified by the comparison: implementation bug (fixed, each with its
test), simulator limitation (camera, reboot), hardware limitation (none met), intentional
divergence (none approved), unimplemented (2204 inputs, each on a screen that says so),
unresolved (none stands). No security-related difference was normalized away: the recordings
of a passphrase entry and of its review are masked on both sides and the story runner
asserts that no recording of any step contains the passphrase.

## 5. Random walks, fuzzing

Ninety deterministic random walks (60 presses each, three seeds, the same on both sides) run
in the corpus: eleven are equal at every step and the others end in a cause named above. On the
host, `rust/board/device/tests/krux_walks.rs` walks the real session with the same generator:
fifty walks of six hundred events (buttons, taps anywhere on the panel, a mnemonic of random
words, lines the frontend must refuse) hold that the frontend never panics, that a screen is
always up, that every line of the console is an event, that a PIN and the requests of a host
are refused, and that the test mnemonic is taken and the same with its last word changed is
refused, whatever the walk did before. `proptest`, Hypothesis and `cargo-fuzz` were **not**
run in this window (no property crate is in the tree; adding one is a dependency to record,
section 14).

## 6. Bitcoin functionality, verified independently

- **Vectors**: the test vector 1 of BIP-84 (bitcoin/bips, `bip-0084.mediawiki`): the mnemonic
  `abandon` ×11 `about`, no passphrase, zpub and the first addresses of both branches; embit
  (the upstream's own library) computed the testnet values for `m/84h/1h/0h`: tpub, vpub, the
  first receiving and change addresses.
- **In the Rust crate**: `the_account_key_and_the_addresses_are_those_of_the_bip84_vector`
  holds the account key, its versions, the key expression and the first addresses of both
  branches to the vector.
- **On the loopback**: the Robot journeys `The Account Key Is Shown As Text With the Path of
  the Test Vector`, `On The Testnet The Account Key And The Addresses Are Those embit
  Derives`, `The Receiving Addresses Are Those Of The Test Vector Of BIP-84`, `An Address Is
  Shown As A QR Code With Its Number` (`tests/krux/krux_journeys.robot`).
- **Against the upstream**: the journeys that read the wallet are equal at every step with
  the upstream running embit: the account key as text and as QR (compared by the hash of what
  the code encodes), the first addresses of both branches.
- **Signing**: nothing is signed in this mode ("Sign PSBT" and "Sign Message" say they are
  not built), so there is no signature to verify. The first signing work must bring its own
  independent verification (a public test vector signed and verified out of the tree).

One wallet: `specte-crypto` behind the `Crypto` seam, the word list of `specte_model`, the QR
encoder of `specte_model::qr`; nothing of Krux's Python or of embit is in this tree. The
validation of a mnemonic is the one already decided (D21, #501): an invalid mnemonic is
refused on the keypad (Go does nothing) and on the console; no check was weakened.

## 7. Native and WASM

- **Native (the simulator of the device)**: the loopback and the window take `--frontend=krux`;
  the panel is 320×480, the keys are `PRESS`, `KEY1`, `KEY2` (their long presses are the
  upstream's swipes), the first press of a key wakes the buttons as on the device. The Robot
  suite runs on the loopback (section 9). The window was run on the virtual display with its
  console and `--dump`: the disclaimer, the Login menu with its focus on Settings (the row
  filled, its text dark) and the message of the card at the back of Settings are rendered by
  `specte-render` from the frontend's widgets (`native-krux-*.png`, delivered beside the
  bundle).
- **Firmware**: the crate is `no_std` (`#![no_std]`, `alloc` only) and `cargo check` of `specte-krux` and of `specte-device --features krux` passes for the board's target (`thumbv7em-none-eabihf`, the default of `rust/board`).
- **WASM**: the module is built with the features `seedsigner` and `krux` by
  `tools/wasm-emulator/build.sh`; the page takes `?frontend=krux`, its header's control boots
  either frontend and keeps the choice in the address; the panel is 320×480 with its three
  keys beside it, and the keyboard is its keys (the first press wakes them). Nothing of the
  frontend reaches the browser's storage: no database is opened, no device image is read or
  saved, and the Specter stories are not played on it. `verify_browser.py` has a Krux leg:
  the module built from the lane's code at `7fef007`, every leg passes — the Specter path, the SeedSigner leg, the Krux leg (boot, wake, acknowledge, Settings by the keys and by a tap, the message of the card at the back of Settings, nothing stored, the control of the header back and again), the device-mode legs — with 0 page errors; the screenshots `emu-13-krux-disclaimer.png` and `emu-14-krux-settings.png` are under `build/wasm-emulator/shots/`.
- **Deployment**: nothing published. The Pages workflow publishes the default build once a
  tree is on `main`; a preview artifact would need the CI's upload.

## 8. Divergences and unsupported features

No intentional divergence is approved for the Krux frontend. The differences that stand are
the six lines of `docs/krux.md`, "Known divergences" (the touch of a key on a keypad not
compared, the regions of the frontend answering what is drawn under the Amigo's mirrored x;
the QR module counts; a message of a moment that stays until the next input where the window
has no tick; the grid modes of the QR view not built; mainnet and testnet, the simulator's
`regtest` being the Krux testnet; the camera's preview not drawn, being the hardware's image
and in no record on either side), and the list of what is not built (section 2).

The simulator's limits, recorded as the walks met them (`docs/krux.md`, "The simulator"): its
camera is a mock without a webcam — a frame reaches it only by the simulator's own way (a
`SequenceExecutor.camera_image`, shown while a scan is open and cleared when a code is found),
and a scan opened by a story that passes no frame ends on the upstream's OpenCV error where
the frontend waits for a frame on its virtual one; a scan waits for ever, and a press made
while a scan is open is not delivered by the executor (the capture loop reads the buttons from
the hardware, not through `wait_for_button`); Reboot and Shutdown end the application
(`machine.reset`); the card and the flash are folders the stories share, so the reference is
recorded one story at a time; the power manager claims a battery the Amigo does not have, and
the executor says the device has none.

## 9. Regression results (the tree of the lane's last commit)

- `specte-krux`: 15 unit tests; `krux_stories` (117 stories on the session): 1 passed; `krux_walks`: 2 passed (about ten seconds).
- `specte-device` without a frontend feature: 211 unit tests and its suites pass, with the
  card tests of the simulator once `dosfstools` and `mtools` are on the PATH.
- SeedSigner: `specte-seedsigner` 20 tests; `seedsigner_stories` with the feature
  `seedsigner` and with `seedsigner,krux`: 3 and 3.
- The `rust/board` workspace on the host (`cargo host-test --workspace --no-fail-fast`, with `dosfstools` and `mtools` on the PATH): 452 passed, 0 failed, 1 ignored; `specte-crypto` and `specte-wallet` of the `rust` workspace: 192 passed.
- The Robot journeys over the loopback built with the feature `krux` (`robot --pythonpath tests/krux tests/krux/krux_journeys.robot`): 14 tests, 14 passed.
- The gate (`tools/gate.sh`) did not run: agents never run it; it runs on the tree of a pull
  request.

## 10. Security limitations, restated

- Synthetic material only: the mnemonic of the stories, its twenty-four words, the
  alphabetical twelve that do not verify, the passphrase `hunter2`. No real funds, wallet or
  phrase was ever typed, recorded or committed.
- No passphrase or private key is in a log, a recording, a screenshot or an artifact: the
  recordings are masked where the passphrase is drawn and reviewed, and the runner asserts it.
- The Krux frontend stores nothing; the browser page of the Specter frontend documents and
  tests its own storage, which this frontend does not touch.
- No transaction is signed in this mode; nothing here is an approval for production, for
  hardware, or of the Krux firmware itself.
- **This is a Specte-RS frontend that mirrors Krux, not an official Krux firmware
  distribution**; the upstream is read, never changed, and nothing of it is carried into the
  tree (no font, no Python, no embit).
- The mnemonic validation of D21 and #501 is unchanged; no check was weakened for parity.

## 11. What a fourth frontend reuses

The method of the SeedSigner campaign, applied a second time, is now a recipe; each item is
in the tree and was used as it stands:

1. **A frontend is an `App` of the session** (`rust/board/device/src/session/app.rs`):
   `App::Krux(RefCell<Ui>)` answers the same questions as the Specter and the SeedSigner ones
   — snapshot, widgets, key, tap, scan, console line — behind a feature (`krux` of
   `specte-device`), with `Session::with_krux` and `Frontend::Krux`. A new frontend writes its
   `view.rs`, `nav.rs`, `ui/`, `layout.rs`, `format.rs`, `theme.rs` and `menus.rs` over
   `specte-model`, `specte-render` and the `Crypto` seam, and nothing else; it refuses what the
   other frontends take, so one cannot stand in for another's checks.
2. **The reference is the actual upstream**, run from a pinned checkout over its own
   simulator (`tools/krux/ref.py`: mocks in the upstream's order, a scripted input, a virtual
   clock, a record of every call the panel's `lcd` gets, QR codes by hash, the secrets masked).
3. **The stories are composed** deterministically on the upstream's own navigation rules
   (`tools/krux/gen_stories.py`, `tools/krux/plan.py`) and each states its start.
4. **The story runner** (`krux_stories.rs`) replays them on the session and records
   `layout::draws`; **`compare.py`** aligns the two per input, cuts both at the last clear,
   writes one equivalence and one only, names the cause of every divergence and exits 2 while
   one is unresolved.
5. **The inventory** is written by the machine from the crate's menus and the recordings
   (the `inventory` example, `tools/krux/inventory.py`).
6. **The simulator and the browser** select the frontend (`--frontend`, `?frontend=`), and
   `keepsNothing` in `device.ts` says which frontends have no storage; `verify_browser.py` has
   a leg per frontend.
7. **The Robot suite** is a small library over the loopback (`tests/krux/KruxLoopback.py`)
   and one journey per behaviour, on the public vectors.

## 12. Blockers

- **No credentials for GitHub in the sandbox**: nothing was pushed, no pull request was
  opened, no claim comment written. The lane is delivered as bundles (section 13) for whoever
  has the credentials to push `lane/krux-frontend-01` and open the pull requests.
- The sandbox was recycled during the window: `/tmp` was wiped and the virtual display died
  (the recordings now live under `build/krux/`, which the tree ignores); `pyscard` does not
  build here; `dosfstools`, `mtools`, `mkfs.vfat` are not installed (fetched without root
  under `work/dos-tools` for the card suites).
- The lane's worktree is the session's; nothing of another lane was touched.

## 13. State of the tree, and how to resume

- Branch `lane/krux-frontend-01`, from `main` `53fa0f2`: `20cb7b0` (the seams of the model a frontend of a device with three keys needs), `41af442` (the frontend's screens, menus, keypads and flows, behind the feature `krux`; Refs D24), `73c2c06` (the screens as the upstream draws them on the Amigo), `7249351` (the reference executor, the story runner and the comparison), `3872227` (the screens of a key, the messages of a moment, the back of Settings), `5dbaf99` (the stories composed, thirty walks), `a8758ee` (the QR screens, the long presses, the About page), `6d47193` (a doc of the seam), `8fdb55a` (the key's wallet registered, the QR screens, the passphrase asked first, the account key and the addresses at the upstream's path), `d7c4118` (the comparison's causes, the reference's hashes and its missing card, five journeys, the inventory), `6a7a7c1` (the Robot journeys), `7fef007` (the wasm page), `aaf17ca` (the fix of the Robot suite, of the page and of its leg), `fef35a4` (two more seeds of walks, the random-walk test, the inventory), `8e216d5` and `a6f52d5` (the pages), `b91e733`, `20dc937` (the reference executor gives the camera a frame by the simulator's own way; a twenty-four word phrase that verifies), `5eeebc6` (the capture's title, the fingerprint of a mnemonic read by QR), `4c3865e` (the Robot journey of a plaintext mnemonic QR), `78cc844` (a tap on the panel reaches the frontend; the touch found four bugs), `6bb4562` (the journeys of the touch), then this page — the last commit of the branch. A pull request split, in that order: shared seams (`20cb7b0`), frontend foundation (`41af442`, `73c2c06`, `3872227`), core journeys and the key (`5dbaf99`, `a8758ee`, `8fdb55a`, `6a7a7c1`), differential testing and reference adapter (`7249351`, `d7c4118`), wasm (`7fef007` and its fix), docs and qualification (the pages).
- Nothing is merged; the exact tree to qualify is the head of the branch.
- **Resuming without repeating the discovery**: the pinned checkout and its `.venv` under
  `work/krux`; a display (`Xvfb :99 -screen 0 1280x1024x24`); then
  `<krux>/.venv/bin/python tools/krux/all.py --krux <checkout>` re-records both sides under
  `build/krux/comparison/` and compares them (exit 2 while a divergence is unresolved);
  `tools/krux/inventory.py` rewrites the inventory; `tools/wasm-emulator/build.sh` needs the
  clang of `work/wasm-tools` (`scripts/wasm_toolchain.sh` brings it without root);
  `scripts/final_chain.sh` in the session's workspace runs the suites, the Robot journeys and
  the browser verification in order.

## 14. Next steps

1. Push the branch, open the pull requests of section 13's split, and let the gate run on the
   union with `main`.
2. Property tests and a fuzz target for the keypad's matcher and for `format::lines_of`
   (a property crate is a dependency to record on the pull request).
3. The signing pages: PSBT by QR over the seam's `review` and `sign`, with an independent
   verification of a signature against a public vector; then descriptors and the regtest
   oracle.
4. The multisig and miniscript policies beyond their settings; the mnemonic generation by
   dice; the encrypted mnemonic.
5. A preview artifact of the page per pull request, for the owner to try the frontend.

## 15. Resources

One session, one model, no subagent, no premium token spent on a routine command: every suite,
recording and comparison was run by a script. The heavy work of the window was the builds
(the wasm module, the test targets) and the recordings; the comparison itself takes a minute.
