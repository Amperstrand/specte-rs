# SeedSigner mode

A second face of the device. The Rust application (the session engine, the wallet and its
`Crypto` seam, the renderer, the loopback, the window and the tests) is the one the Specter
frontend runs on; the SeedSigner frontend (`rust/board/seedsigner`, the crate
`specte-seedsigner`) is a set of views, navigation rules and screen layouts written over it.
A build chooses its frontend with the feature `seedsigner` of `specte-device` and the
`--frontend` option of the simulators; a build without the feature has no SeedSigner code.

Numbers in this page were read on 2026-12-31 at the lane's last commit from the recordings of
`evidence/comparison/summary.json` and `evidence/inventory/workflows.json`, made by the
tools named below.

## What is mirrored, and what is not

The upstream is SeedSigner/seedsigner at `cffdf248151ed1b7fc1984c5ee3aa198db756e3c` (MIT).
It is read, never changed, and nothing of it is carried into this tree: not its fonts
(Inconsolata, OFL), not its icons (Font Awesome, OFL), not its `ur2` codec (BSD-2+Patent)
or its images. What is mirrored is what the user sees and does: each screen by the name of
the upstream's View class, its title, its buttons in their order, where the focus goes for
every key, which letters the keyboard takes and which words match while a mnemonic word is
typed. The pixels are drawn by `specte-render` with its own fonts and are not judged.

What runs today, verified against the actual upstream (the inventory,
`scripts/inventory_workflows.py`): of the upstream's 117 Views, 19 are reached by the
stories and say the same on both sides at every step, 2 diverge (below), 4 are in the
frontend but no story reaches them on both sides (the error screen, the Work In Progress
screen, the power-off and the scan screen), 92 are missing, and 24 routes say that they
are not built.

- **P0**: Home and its grid, Reset / Power, Restart and Power off, Settings (its three
  levels with the upstream's entries), Version, Tools, the list of seeds, Load a Seed,
  the back arrow and the back stack, the Work In Progress screen.
- **P1**: the entry of a 12- or 24-word mnemonic (letters locked in, the live letter, the
  candidates, KEY1/KEY2/KEY3, delete, the back arrow going back a word), the invalid
  mnemonic with Review & edit (the words in place, the cursor on the last letter) and
  Discard, Finalize Seed, the BIP-39 passphrase (its keyboard and pages, the exit dialog,
  the review), the seed's menu, Discard Seed, the warning before the seed words and the
  words page by page.
- **P2**, as far as the build goes: Export xpub through the sig type, the script type, the
  format of the QR and the privacy warning to the xpub details (single sig, native or
  nested Segwit, read through `xpub_export` of the `Crypto` seam). The QR image itself is
  not drawn; the xpub is read as text.
- **Not built, and saying so** (the Work In Progress screen, as the upstream's own does):
  every other Tool, the settings whose value this build does not read, Multisig and
  Taproot xpub export, the backup as SeedQR, the address explorer.
- **Missing** (no screen at all): everything of transactions — the scan of a PSBT, its
  review, its signing — address verification, multisig wallet descriptors, message
  signing, BIP-85, dice and image entropy, Electrum seeds, the persistent settings.

The scan screen takes frames from the console (`{"cmd":"qr","frame":...}`) and decodes
a UR through the `Crypto` seam as the Specter frontend's does; nothing is done with what it
decodes on the SeedSigner side yet, and the screen says "Scan a QR code" only.

## Selection

```
cd rust/board && cargo build -p specte-device --features seedsigner --example loopback --target x86_64-unknown-linux-gnu
./target/x86_64-unknown-linux-gnu/debug/examples/loopback ...   # boots into the SeedSigner Home screen
cd rust/board && cargo host-run -p specte-device --features seedsigner --example window -- regtest --scale 1 --frontend=seedsigner
```

The browser module selects it too (since 2026-12-31): the page at
https://amperstrand.github.io/specte-rs/ takes `?frontend=seedsigner`, and its header has a
control that boots the device into either frontend and keeps the choice in the address. In the
SeedSigner mode the page shows the joystick and the three buttons beside the 240×240 panel (on
a phone, under it), and in the page's device mode the panel stands in the case of a SeedSigner
with the joystick at the left and the three keys in a column at the right, under the screen, as
the Waveshare HAT lays them beside it; and
the keyboard is the joystick (the arrows; Enter or Space is the press; 1, 2 and 3 are KEY1, KEY2
and KEY3); a tap on the panel works as the device hit-tests it. The mode has no keystore and no
card and persists nothing: no seed, no passphrase, nothing typed and no setting of its own
reaches the browser's storage, and its boot opens no database of the browser and reads no saved
device image (the Storage tab says so; its card and flash buttons are off, and the network and
the wallet are the page's own settings, read and kept as the Specter page keeps them). The
stories of the Specter frontend are not played on it: the list says why, and its buttons are
off. The module is built with the feature (`tools/wasm-emulator/build.sh`); a module
built without it refuses the choice with the device's own words (`SEEDSIGNER_NOT_BUILT`).
`harness/seedsigner.ts` replays `p0` and the export of the xpub of `p2`
on the module against `spec/seedsigner/recorded/` (docs/development.md, "Build the browser
module"), and the Pages workflow judges it before it publishes.

`Frontend` (`specte_device::Frontend`) names the two; `Session::with_seedsigner(ui)` is
the session of the SeedSigner frontend and `Session::new(model)` the Specter one. The
console says which one is up: `!identity` carries `"frontend"`, and the screen event's
`screen` is the upstream's View class (`MainMenuView`, `SeedMnemonicEntryView`, ...). The
panel is 240×240 in this mode and 480×800 in the other; `display_of(frontend)` says so.

The keys of the device are `UP`, `DOWN`, `LEFT`, `RIGHT`, `PRESS` (the joystick) and
`KEY1`, `KEY2`, `KEY3` (the three buttons beside it): `{"cmd":"button","value":"UP"}`.
The Specter frontend takes none of them and refuses them by name; the SeedSigner frontend
takes no PIN, no text and no host request (it has no host protocol): each is refused, never
answered. A request of a host is refused before anything is answered, so that one frontend
cannot stand in for the other's checks.

## The reference and the comparison

The reference is the actual upstream application, run from its pinned checkout by
`ref/ssref/executor.py` (in the evidence tree; since 2027-01-02 the same tools are in the tree, verbatim, under
`tools/seedsigner/` — `ssref/executor.py`, `ssref/compare.py`, `ssref/make_stories.py` and the two inventory
scripts of this page, with their README — WALLET-BEHAVIOR-08, amperstrand-ops #829): the real `Controller`, Views and Screens
with a scripted joystick, a virtual clock, the hardware modules mocked as the upstream's own
test suite mocks them, and a renderer that captures each frame and reads the live Screen
object at that moment (the View the controller runs, the title, the buttons, the top bar,
the selected button, the live letters and the words that match; never the letters typed in
secret, only their count). The Rust half is `device/tests/seedsigner_stories.rs`, which
replays the same stories on `Session::with_seedsigner` through the console and records the
same semantics and the frame drawn. `ref/ssref/compare.py` aligns the two recordings key
by key and writes `evidence/comparison/index.html`, a browsable report with the frames
side by side and every divergence named.

The stories are `spec/seedsigner/stories/*.json`: the keys a person presses, planned on
the upstream's own `Keyboard` by `ref/ssref/make_stories.py`. They are not the stories of
the Specter frontend (`spec/stories/`, which the compiler of the spec reads). `p0.json`,
`p1.json` and `p2.json` are the journeys by priority; `fuzz.json` is thirty random walks
from the seed `20261231`, the same on both sides.

| what was compared (2026-12-31, `ed0357c`) | |
|---|---|
| stories | 59 (29 journeys, 30 random walks) |
| steps compared (one per key) | 2,881 |
| steps equal | 2,863 (99.4%) |
| steps divergent | 18 |
| steps not compared | 798 (a story is compared up to its first step that needs a camera) |
| journeys equal at every step | 26 of 29 |
| random walks equal at every step | 25 of 30 |
| reference run | 36 s for the 29 journeys; the walks take their time limit (15 s each) where they reach a screen that waits for hardware |

The camera is the boundary the comparison names: the reference executor has none (the
upstream shows its "Hardware Error" screen) and the simulator has a virtual one (frames
come on the console), so from the first scan on, the two sides are not compared.

### Known divergences

Every divergent step is one of these:

1. **The camera.** `p0_camera_error` is not compared at all: its first key needs the
   camera, and the upstream shows its Hardware Error screen where the simulator waits
   for a frame. Not a divergence of the frontend; the boundary above.
2. **"QR code density"** (`p0_settings_advanced`): the upstream has the setting; this build
   does not read its value and says so. The Work In Progress screen has no counterpart in
   the upstream, so its steps differ (view and title).
3. **"Calc 12th/24th word"** (`p0_tools`): a working tool upstream; not built here.
4. **Two buttons named "New seed"** (`ToolsMenuView`): the upstream tells its two seed
   creators apart by an icon alone (camera, dice). The icons are not copied, so this build
   names them "New seed (camera)" and "New seed (dice)". The reference's own reading of the
   screen cannot tell them apart either.
5. **The backup test** (`p1_seed_words`): after the last page of the words the upstream
   offers to test the backup; this build goes to the Backup menu.

No other step of the 2,881 differs in view, title, buttons, top bar, focus, letters,
alphabet or candidates.

### What the comparison taught (and the frontend now mirrors)

- A View the back arrow returns to starts over: the upstream makes a new instance each time
  it shows one. `View::fresh` is what a new instance is.
- "Reset / Power" is a grid of two buttons on one row: down does nothing, left from the
  edge reaches the arrow. Version is a plain screen: only the bar takes input.
- The entry of a mnemonic opens with `a` live and no candidate; a letter is locked in with
  PRESS; over a letter the keyboard does not take, the live letter stays; over DEL it is
  blanked; Up from the arrow comes back onto the keyboard at its bottom row.
- Review & edit walks the words with their letters in place and the cursor on the last
  letter; the arrow goes back a word.
- Finalize Seed, Review Passphrase and Discard Seed have no back arrow; the warning before
  the seed words has one.
- A value screen opens on the value that is set; another value is set and the screen stays
  on it; the value that is set, chosen again, goes back; the arrow returns to the menu on
  the entry that was opened. The arrow of the Settings menu goes to Home; the arrow of
  Advanced puts a new Settings menu on top.
- "Create a seed" is the way to the Tools.
- "Skip passphrase" is the Finalize screen anew.

## Security

- Synthetic material only: the mnemonic of the stories (`abandon ... about`) and the
  passphrase `hunter2`; nothing real is typed, recorded or committed.
- One implementation of BIP-39, BIP-32 and derivation: `specte-crypto` behind the `Crypto`
  seam. The frontend's word list is `specte_model::wordlist`, a prefix matcher over the
  `bip39` crate's list, with no second copy of the words.
- The letters typed are never in a snapshot, a console event or a frame: the note of the
  entry counts them. The words of a mnemonic and the passphrase are held in `Zeroizing`
  buffers and go when the view does; a story's recording is checked for them.
- One frontend cannot stand in for the other: the Specter session refuses the device's keys
  by name, the SeedSigner session refuses a PIN, text and every request of a host (it has
  no host protocol), and nothing of one is reachable from the other.
- The camera frames come through the same `scan_frame` path as the Specter frontend's.

## Not in this build

The browser module selects the frontend since 2026-12-31 ("Selection"); the Specter mode
stays the page's default and is unchanged. No transaction is signed in this mode. The camera
closes the scan screen and does nothing with the frame yet. The persistent settings, the
languages and the hardware settings are listed and say they are not built.
