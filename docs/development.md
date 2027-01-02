# Development: how to build, run and work on the tree

Read at `main` `2dafb20`, on 2026-12-14. The rules of a session are in `AGENTS.md`; how a
lane starts, lands and ends is in `docs/coordination/README.md`. This page is the part in
between: the commands.

## Before the first command

```
uv venv .venv --python /usr/bin/python3 && uv pip install --python .venv/bin/python -r requirements.txt
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/status.py
```

The toolchains of `rust` and `rust/board` are pinned in their `rust-toolchain.toml` and rustup
installs them where those directories are. Both workspaces name the same version as the least
they build with (`rust-version = "1.100.1"` at each root, inherited by every member): cargo
refuses an older compiler before it reads the code. The tools and the tests of the board need, on the host:

| tool | used for |
|---|---|
| `mkfs.vfat`, `mtools`, `fsck.fat` | the card: an image in a file, made and read back by `rust/board/tools/sdcard.py` |
| `zbarimg` (and `zxing-cpp` for a second decoder) | reading the code on the panel |
| `tesseract` | reading the words a key is made of |
| `bitcoind`, `bitcoin-cli` | the private node of regtest that judges a signature |
| `Xvfb`, `xdotool`, `import` | the window without a display, and Sparrow |
| `arm-none-eabi-size` | the size of the firmware |
| `bwrap` (or docker) | the image of the firmware, built the same way on every host |

The legacy tree is read, never changed: `SPECTER_LEGACY_ROOT` names a checkout of
specter-diy at the commit the spec names (`$HOME/src/specter-diy` on the lab host).

## Where a session builds, tests and gates: the HP, not x280

**This project builds, tests and gates on the HP job host, never on x280** (the owner's direction
of 2027-01-01, restated in `AGENTS.md`; the gate has run there since specte-rs #672,
2027-01-01T23:37Z). x280, the workstation the sessions run on, has none of what the gate needs —
the oracle's tree, the cross-compiler, z3 — and its disk is URGENT (93 % used, 19 G free, read
with `df -h /home` on 2027-01-02): a compile there fills the one disk every lane shares. So a
session on x280 edits, reads and posts, and sends every build to the HP:

- **The gate of a pull request**: `gate-pr.sh <pr> --head <headRefOid>`, from a checkout of
  amperstrand-ops (`docs/coordination/README.md`, "The second road: the gate on the HP job host").
  About 11 minutes, a disposable VM on the HP, no credential there; what stays on x280 is the
  three files `tools/land.sh merge` reads.
- **The one local check**: `tools/preflight.sh` (#674), before any gate — with no build and no
  network (the paragraph under "Evidence, the ledger, and a pull request" says what it runs). It
  takes about a minute on a host of the gate (95 s for the same files in the gate's table); on x280
  15 to 20 minutes, in its tools tests (read at `b03f32a` and `bd88435`, 2027-01-02: 1228 s and
  922 s); and its `cargo check` step (check 6) is skipped on x280 while the disk is URGENT — the
  line says so. No run of it on a host of the gate is recorded yet (2027-01-02).

The two sections below are what a host of the gate does: there, never on x280.

## A target directory of your own

On the lab host `~/.cargo/config.toml` points every cargo build at one shared directory,
`$HOME/.cargo-target`. **A lane never builds there.** In every shell that runs cargo, or a
tool that runs it for you (`journey.py`, `loopback_console.py`, the `test_*.py` of the
board), set:

```
export CARGO_TARGET_DIR=$PWD/build/cargo-target
```

`build/` is not committed. Heavy jobs go one at a time, through `heavy`: `heavy cargo ..`
queues behind the lock of the host and uses the shared `sccache` for the crates of the
registry. A `heavy` inside a heavy job does not queue again.

## Build and test

The tests of the tools are files of `unittest` that run alone, `.venv/bin/python <file>`; the
gate runs the fast ones as its last step, with `SPECTE_LOOPBACK` naming the loopback it built,
and the nightly the slow ones (`docs/verification.md`, step 18).

```
cd rust       && heavy cargo test --locked --offline
cd rust/board && heavy cargo host-test --locked --offline
```

`cargo host-test` is `cargo test --target x86_64-unknown-linux-gnu` in `rust/board`, whose
default target is the board's. In the full gate on `main` `2dafb20` (2026-12-14, #402) the
first ran 2,933 tests in 48 targets (0 failed) and the second ran 293 passed, 0 failed, and
1 ignored (`write_the_file` generator in `rust/board/render/tests/rendered.rs`) in 24
targets.

The firmware:

```
cd rust/board && heavy cargo check --locked -p specte-board --target thumbv7em-none-eabihf
cd rust/board && heavy cargo build --release --locked -p specte-board --target thumbv7em-none-eabihf
arm-none-eabi-size build/cargo-target/thumbv7em-none-eabihf/release/specte-board
```

The real wallet is a default feature of `specte-board` since 2026-12-13 (the owner's
decision, #50 `7680190870`), so these commands build the image of the board with it, and
the gate checks that image alone. `--no-default-features` builds the firmware on the recorded
answers, with the entropy of the chip wired to the shuffled keypad all the same. If
`RUSTUP_TOOLCHAIN` is set in your environment, take it
away in `rust/board` as the gate does (`env -u RUSTUP_TOOLCHAIN cargo ..`), or another
toolchain stands in for the pin.

The lints: `rust/Cargo.toml` carries `[workspace.lints]`, at the level of a warning only
(`clippy::all`, `rust_2018_idioms`; nothing is refused for them), and a member inherits the
table with `[lints] workspace = true`. A crate is taken one per pull request, with what the
lints find in its production code cleaned in the same pull request; a member that is not taken
yet carries an empty `[lints]` table, without which cargo warns that it does not inherit the
table. `rust/board/Cargo.toml` carries the same table, taken the same way, for the crates of
the board (that workspace builds the crates of `rust/` by path, as dependencies, and cargo caps
the lints of a dependency). To read them:

```
cd rust       && heavy cargo clippy --workspace --locked --all-targets
cd rust/board && heavy cargo clippy --locked --all-targets --target x86_64-unknown-linux-gnu -p specte-card -p specte-device -p specte-render
cd rust/board && heavy cargo clippy --locked -p specte-board --target thumbv7em-none-eabihf
```

## Run the SeedSigner frontend

The frontend is behind the feature `seedsigner`; the simulators choose it with
`--frontend=seedsigner` (the default is `specter`). The panel is 240×240 in that
mode.

```
cd rust/board && cargo host-test -p specte-seedsigner
cd rust/board && cargo host-test -p specte-device --features seedsigner --test seedsigner_session --test seedsigner_stories
cd rust/board && cargo build -p specte-device --features seedsigner --example loopback --target x86_64-unknown-linux-gnu
cd rust/board && cargo host-run -p specte-device --features seedsigner --example window -- regtest --scale 1 --frontend=seedsigner
```

The stories of the frontend (`spec/seedsigner/stories`) are replayed on the session by
`seedsigner_stories`; with `SPECTE_STORY_OUT=<dir>` the recording of each step is written
there for the comparison with the upstream (`docs/seedsigner.md`).

## Run the Krux frontend

The frontend is behind the feature `krux`; the simulators choose it with
`--frontend=krux` (the default is `specter`). The panel is 320×480 in that mode, and the
first press of a key wakes the buttons, as on the device.

```
cd rust/board && cargo host-test -p specte-krux
cd rust/board && cargo host-test -p specte-device --features krux --test krux_stories
cd rust/board && cargo build -p specte-device --features krux --example loopback --target x86_64-unknown-linux-gnu
cd rust/board && cargo host-run -p specte-device --features krux --example window -- main --scale 1 --frontend=krux
```

The stories (`spec/krux/stories`) are replayed on the session by `krux_stories`; with
`SPECTE_KRUX_OUT=<dir>` the recording of each step is written there. The comparison with
the upstream needs its pinned checkout and its simulator (`docs/krux.md`, "The reference and
the comparison"): `<krux>/.venv/bin/python tools/krux/all.py --krux <checkout>` records both
sides under `build/krux/comparison/` and compares them; `tools/krux/inventory.py` writes
`docs/krux-inventory.json` from the inventory example of the crate and those recordings.
`tests/krux` is the suite of Robot Framework over the loopback
(`robot --pythonpath tests/krux tests/krux/krux_journeys.robot`).

## Run the desktop window

```
cd rust/board && heavy cargo host-run -p specte-device --example window -- regtest --scale 1
```

A window of 480 by 800 (`--scale` 1, 2 or 4); the mouse is the finger. `--dump <dir>`
writes the frames as PNG files, which is how the evidence pictures are made. `regtest` is
the network.

The window has the console as well (`framebuffer window with console`): a line on its
standard input is taken like a line on the console of the board, so the tools of the tree
(`console.py`, `fb.py`) can drive a window too; and when the standard input ends, the
window closes.

## Run the loopback

The loopback is the device with no hardware: its console is its standard input and output,
a line at a time.

```
cd rust/board && heavy cargo build -p specte-device --example loopback --target x86_64-unknown-linux-gnu
export SPECTE_LOOPBACK=$PWD/build/cargo-target/x86_64-unknown-linux-gnu/debug/examples/loopback
printf '!identity\n' | $SPECTE_LOOPBACK regtest
```

```
specte-device loopback: a device that is all console; console up
{"buttons":[{"text":"Next ..","value":null},{"key":true,"text":"0","value":null}, ..],"event":"screen", .. "note":"Rem
ember these words,they will stay the same on this device.","popup":false,"screen":"PinScreen","seq":1,"template":"pin","title":"Choo
se your PIN code", ..}
{"board":"loopback","clock":"wall","console":"sync","crypto":"specte-wallet","entropy":"host-urandom",
 "event":"identity","keystore":"absent","renderer":"embedded-graphics",
 "spec":"fa39eb7f9787c59a2a7f47e7970b2f281be606cd","storage":"absent","version":"0.1.0","wallet":true}
```

The keys of the keypad are among the `buttons` of a screen, each marked `key`, as the legacy's
trace lists them: the digits ascending and the clear key after them, never the order they stand
in on a shuffled pad, which is secret by design.

`!identity` says what the device is. `"crypto":"specte-wallet"` and `"wallet":true` are the
real wallet; `"crypto":"recorded"` is the stand-in, chosen with `--wallet=recorded`.
`"keystore":"flash"` says the device keeps its PIN-protected keystore on an image of the
flash given with `--flash` (#384, 2026-12-14): from one start to the next the PIN set
before is asked for; `"keystore":"absent"` without one, and no PIN is kept. The other flags:

| flag | what it gives |
|---|---|
| `--sd=<image>` | a card: a raw FAT image in a file (`sdcard.py make`); what the device saves is written into the image |
| `--sd-fail=<n>` | a card that fails from its n-th write on, for the screens of an error |
| `--flash=<image>` | the internal flash of the board (sectors 2 to 4, 96 KiB): a file made erased where there is none, refused where it is not that size; on it the device keeps its keystore at rest under its PIN, so the first start asks for a PIN to be chosen and the next for the one set before (#384), and a key saved from its screens comes back by `Load key` with no word typed (#391, `ba51bb2`). A wipe erases the image under the keystore and leaves an empty volume, and `!wipe` leaves it erased: the start after either asks for a PIN to be chosen (#338, S6-a). An image that is not a volume is erased and made anew at the start, which comes up as a device without a PIN |
| `--flash-fail=<n>` | a power lost at the n-th erase or program of the flash, after which nothing more is written: what a cut in a write leaves |
| `--clock=step` | a clock that stands still until `{"cmd":"tick","ms":N}`: the frame of an animated code on demand |
| `--usb=<host:port>` | the wire of Specter-DIY on this address, as the legacy simulator has it on `127.0.0.1:8789` |
| `--scanner=<host:port>` | a TCP code source that feeds QR frames (one code per line) into the firmware's scanner path (`specte_device::Scanner`, #379) |
| `--count-turns` | counts the turns of the loop of the run |

The word after the flags is the network: `regtest` (the default), `test` or `main`.

### A session, line by line

What the device answers, as it answered on 2026-12-13. The words are the public test vector
of the stories (`abandon` eleven times and `about`; fingerprint `73c5da0a`). **A real secret
is never typed into any build of this tree.**

```
{"cmd":"pin","value":"1234"}      -> "Choose your PIN code", then "Confirm your PIN code"
{"cmd":"pin","value":"1234"}      -> the menu without a key: Generate new key, Enter recovery
                                    phrase, Import recovery phrase, Load key, Device settings
{"cmd":"click","text":"Enter recovery phrase"}
                                  -> "Enter your recovery phrase": fix, Back, Next word, Done
{"cmd":"mnemonic","value":"abandon ... about"}
                                  -> the words are taken; the screen waits for Done
{"cmd":"click","text":"Done"}     -> the menu with a key: Wallets, Master public keys,
                                    Deterministic derivation (BIP-85), Scan QR code,
                                    Open SD card file, Lock device, Settings
{"cmd":"host","request":"fingerprint"}
                                  -> {"event":"host","result":"73c5da0a"}
{"cmd":"host","request":"listwallets"}
                                  -> {"event":"host","result":"[\"Default\"]"}
```

Every command is followed by its acknowledgement,
`{"event":"ack","cmd":..,"ok":true,"seq":N}`. A command the device refuses answers with the
acknowledgement alone, `ok` false and the reason in `error`: above, the first `mnemonic`
sent while the device still asked for the PIN was answered `no transition for "mnemonic" in
state "pin.setup.confirm"`. A line that names a button the screen does not show is refused
the same way, where a tap on the panel would have hit another button.

The other lines are in `docs/architecture.md`, "The console line". `{"cmd":"screen"}`
returns the screen as it is; `!status` says the screen and whether a card is present
(`"sd"`); `!fb` sends the pixels of the panel.

## Build the browser module

`specte-wasm` (`rust/board/wasm`) is the device application as a browser module: the same
`Session` the window and the loopback run, built for `wasm32-unknown-unknown` behind
wasm-bindgen, with the board's seams on the web APIs (`rust/board/wasm/README.md`). One
script builds the module and its two glues, one for node and one for the page, and — for the
page — checks and bundles its TypeScript:

```
tools/wasm-emulator/build.sh                      # -> build/wasm-emulator/{nodejs,web}, with app.bundle.js
node tools/wasm-emulator/harness/smoke.ts         # boot, PIN, mnemonic, host protocol, flash, card, render: ALL OK
node tools/wasm-emulator/harness/stories.ts       # every story of spec/stories on the module: N passed, 0 failed
node tools/wasm-emulator/harness/expectations.ts  # the twelfth key compared on the module: ALL OK
node tools/wasm-emulator/harness/seedsigner.ts    # the SeedSigner frontend on the module: N passed, 0 failed
node tools/wasm-emulator/harness/trace.ts legacy_v1.json#onboarding.recover   # one story, step by step
python3 tools/wasm-emulator/pack_emulator.py      # -> build/wasm-emulator/specte-emulator.html
```

The host needs what the tree's pin does not give: the target in the pinned toolchain
(`rustup target add wasm32-unknown-unknown --toolchain 1.100.1`; the pin is not changed for
it, D-79), a clang that emits wasm objects for the C of `secp256k1-sys` with an `llvm-ar`
(`CC_wasm32_unknown_unknown`, `AR_wasm32_unknown_unknown`), the `wasm-bindgen` CLI at the
version the lock resolved for the crate (`cargo install wasm-bindgen-cli --version <that>
--locked`), and Node 22.18 or later with npm: the harnesses are TypeScript that Node runs
itself (nothing is built for node), and the page is `tsc --noEmit` under `strict` and esbuild
(`npm ci` puts the pinned dependencies of `tools/wasm-emulator/package-lock.json` back). The
script says each command it finds missing, and stops. It builds `--locked`, and honours
`CARGO_TARGET_DIR` (a shared build host: "A target directory of your own").

The JS holds no rule of a story: the twelve keys of an expectation are read by
`rust/board/expect` (`specte-expect`), the reader of the story test of the device crate, which
the module exports as `check_expectation`; the twelfth, `response_psbt_sigs_like`, compares
partial signatures through `bitcoin` — no PSBT is parsed in JS (`tools/wasm-emulator/README.md`).

The browser build is made with the feature `seedsigner` of `specte-wasm` (it forwards to
`specte-device/seedsigner`; `SPECTE_WASM_FEATURES=` empties it), so the page can boot the
SeedSigner frontend (`?frontend=seedsigner`, the control of the header; `docs/seedsigner.md`,
"Selection"). `harness/seedsigner.ts` replays every story of `spec/seedsigner/stories/p0.json`
and the export of the xpub of `p2.json` on the module, each step judged on the screen the
module reports against `spec/seedsigner/recorded/` — the recordings of the device application
on the host, which the device's own stories test writes and one tool gathers (generated, never
edited by hand):

```
cd rust/board && SPECTE_STORY_OUT=../../build/seedsigner-stories cargo host-test \
    -p specte-device --features seedsigner --test seedsigner_stories
python3 tools/seedsigner_recorded.py ../build/seedsigner-stories
```

`rust/board/tools/test_wasm_emulator.py` is the test of it: the tree, the scripts and the
packer on stand-ins without a build; the smoke test, the proof of the reader, the whole
suite and the SeedSigner harness against the module when a build put the glue under
`build/wasm-emulator/nodejs/`, and
the strict type check when `npm ci` ran (skipped with the reason otherwise). One test of it
runs only where a module built WITHOUT the feature is named,
`SPECTE_WASM_GLUE_NOFEATURE=<the nodejs/specte_wasm.js of SPECTE_WASM_FEATURES=
SPECTE_WASM_OUT=DIR tools/wasm-emulator/build.sh --nodejs>`: that such a module refuses
`with_frontend('seedsigner')` with the device's own words (`SEEDSIGNER_NOT_BUILT`) and boots the
Specter frontend; elsewhere it is skipped, as a skip (neither the Pages workflow nor the gate
builds the module twice). The packed page is a deliverable, rebuilt from the tree and not committed;
`verify_browser.py` and `verify_stories_browser.py` drive it headlessly (a Python with
playwright); `verify_browser.py` ends with the SeedSigner leg — the page boots its Home screen
by `?frontend=seedsigner`, the keyboard and the page's buttons move the joystick, a tap on
"Settings" opens the Settings menu, nothing is stored, and the header's control brings the
Specter frontend back; then the legs of the device mode (below), on a phone and on a wide page. `.github/workflows/pages.yml` builds the module on a hosted runner, runs
the smoke test, the whole suite and the SeedSigner harness on it, and publishes the packed page
to GitHub Pages
(https://amperstrand.github.io/specte-rs/, from `main`) — a research page for testing only,
with the warning of the research build on every load. The page keeps one handle on `window`,
`specte` — `device` (read live) and `store` — for the console of a visitor and the page's
deployment test (`verify_live.py`, #624); its bundle is one IIFE, and nothing else of the page
is global.

`verify_live.py` tests the page as a visitor meets it, deployed or packed (its argument is
the URL, or a packed `.html`): the warning on every load and the page inert behind it, a PIN
by coordinate taps, the console protocol, persistence across a reload, the Storage tab's
confirmations and refusals, an induced crash of the module and Reset, the webcam through
chromium's fake camera (a Y4M as the second argument; the full chromium, `channel="chromium"`,
which the headless shell is not), a story and two in a row in the page's own player, a phone's
touch, and Firefox where it is installed; the keys of the page namespaced to its address and the
keys of the page before moved once; another tab of the page changing the stored image, said and
nothing replaced (#615) — `ok` or `FAIL` a line, the timings in parentheses; it reads the page's
handle, `window.specte`.
What it found on 2026-12-30 and what became of it: `docs/research/experiments/2026-12-30-browser-module-live.md`.

The device mode (2026-12-31) is the page's full screen: **⤢ Device** in the header puts the
device alone on the screen — the Specter-DIY panel (the 4-inch 480×800 touch panel of an
STM32F469I-DISCO) in its glass, on the strip of its board with the RESET button and the power
light; the SeedSigner panel in its case with the joystick and the three keys under the screen,
as the Waveshare HAT lays them — and no header and no side panel: a strip keeps the warning of
the research build and the way back (`back`, or Esc), **tools** brings the drawer as a sheet,
and the page remembers the mode. Where the browser has the Fullscreen API its bars go when the
mode is entered by the button (a load enters the mode and asks no fullscreen: that needs a
gesture), the orientation is locked upright where the browser grants it (Android's browsers, in
a fullscreen document), the Screen Wake Lock holds the screen while the mode is up, and a press
of a button of the device vibrates where the device has an actuator; an iPhone's Safari has
no fullscreen for a page, so there the mode fills the viewport, and the page installed as an
app is the full screen. Beside the packed page `pack_emulator.py` writes `manifest.webmanifest`
and its icons, which the page links: a visitor installs it as an app and it opens with no bar
of the browser around it — the manifest says what it is (a research build, never for real
funds), `pages.yml` checks it before the deploy, and nothing is installed beyond the page.
On a phone the page also keeps to the safe areas, the SeedSigner joystick stands under its
panel instead of squeezing it, the drawer is a sheet with a handle a finger drags down, a
finger presses a button on the touch-down, and the warning of the research build scrolls to
its button where the screen is short. `verify_browser.py` and `verify_live.py` end with legs
for the mode (on a phone, by touch, kept across a reload; the manifest read back through the
browser). The patterns and the platform APIs it builds on, what was taken and what was not,
and the measurements: `docs/research/experiments/2026-12-31-browser-device-mode.md`.

## The tools over a console

All of them take `--port <console>` for a board and `--loopback` for the device of the host.

| tool | what it does |
|---|---|
| `rust/board/tools/console.py` | sends the lines you give it, prints what comes back |
| `rust/board/tools/fb.py --out <png>` | the picture of the panel from one `!fb` dump; `--against` puts it next to a reference |
| `rust/board/tools/commands.py --loopback --real` | asks every request the host can make, and writes what the device answers |
| `rust/board/tools/loopback_console.py` | serves a loopback as a console on `socket://127.0.0.1:7100`, so that the story tool runs against it without a board |
| `rust/board/tools/loopback_shadow.py` | every story on several loopbacks at once, each with a card of its own (what the gate runs) |
| `rust/board/tools/journey.py` | the journeys: what a user does, judged from the host (`docs/verification.md`) |
| `rust/board/tools/sdcard.py` | `make`, `list`, `cat`, `put`, `get`, `fsck` on the image of a card, with the DOS tools of the host and never with the code under test |
| `rust/board/tools/build_image.py` | the image of the firmware, built the same way on every host; `--check` says whether this host can |
| `rust/board/tools/story_report.py <run dir>` | a report of a run of `journey.py` or `sparrow_card.py`, picture by picture |

The story suites on a loopback, as the board target of the harness:

```
rust/board/tools/loopback_console.py --port 7100 &          # builds the loopback if SPECTE_LOOPBACK names none
.venv/bin/python tools/run_stories.py --target serial --console socket://127.0.0.1:7100 \
    --spec fa39eb7f9787c59a2a7f47e7970b2f281be606cd --wipe --pacing events
```

`--spec` names the legacy commit the device compiled in (the `spec` of its `!identity`). The
tool compares the identity of the device with it before it sends anything, and refuses
otherwise: with the exit code 2 and `--image or --spec is missing`, nothing was sent to any
board. `--image` is the other thing it compares with: the legacy bundle a legacy board has
to run.

## The live oracles

The upstream wallets take the same lines: an **oracle** (`tools/wallets/oracles/`) is the real
upstream at its pin — Krux `v26.11.0` (`659df8d`), SeedSigner `cffdf248` — run headlessly as a
process that speaks the console above (`console.py` is the half that is not the wallet). By hand,
one JSON command a line on its standard input; a `screen` comes first, then a `screen` and an
`ack` with its `seq` for every command:

```
<krux venv>/bin/python tools/wallets/oracles/krux_oracle.py regtest --frontend=krux --krux <checkout>
<seedsigner venv>/bin/python tools/wallets/oracles/seedsigner_oracle.py regtest --frontend=seedsigner --seedsigner <checkout>
{"cmd":"button","value":"PRESS"}
```

The journey explorer `explore.py` walks an oracle by its shortest journeys, records every state
twice (`--verify`) and writes `graph.json`, `journeys.jsonl`, `summary.json` and `report.md`
under `--out` (never committed); with `--hypotheses` every open scan is also offered prepared
QR frames (`frames.py`, `hypotheses.py`); `crosscheck.py` reads the graphs of a walk against the
behavioural catalogue of leg 1 (amperstrand-ops #829, the branch `wb08/01-catalogue`:
`spec/catalogue/<wallet>.json`, read by `tools/wallets/evidence.py` there). `hp_job.sh` runs
several setups as one batch from a bundle with no network and no build — the shape in which the
four batches of 2027-01-02 ran on the HP job host.
Every command, what each oracle refuses, and the environment each needs (the upstream's
checkout, a Python with its simulator's dependencies, `SDL_VIDEODRIVER=dummy` where there is no X)
are in `tools/wallets/oracles/README.md`.

```
python3 tools/wallets/oracles/explore.py --out build/wallets/krux/login --jobs 2 --depth 1 --budget 40 --verify \
    --setup 'login=[{"cmd":"button","value":"PRESS"},{"cmd":"button","value":"PRESS"}]' \
    --cmd <krux venv>/bin/python tools/wallets/oracles/krux_oracle.py regtest --frontend=krux --krux <checkout>
WB08_BUNDLE=<dir> WB08_OUT=<dir> tools/wallets/oracles/hp_job.sh krux seedsigner
```

What the four batches of 2027-01-02 ran on the HP job host, their recipe (the private store, the
seed disc, the artifacts) and their evidence are in
`docs/research/experiments/2026-01-02-live-oracles/` (its README, §7); what the two wallets
showed is `docs/wallets-run.md`.

## The card image

```
.venv/bin/python rust/board/tools/sdcard.py make build/card.img --size 8
.venv/bin/python rust/board/tools/sdcard.py put build/card.img psbt.txt request.txt
.venv/bin/python rust/board/tools/sdcard.py list build/card.img
.venv/bin/python rust/board/tools/sdcard.py fsck build/card.img
```

Then `$SPECTE_LOOPBACK regtest --sd=$PWD/build/card.img`. A file is a request of the host
when its name ends in `.psbt`, `.txt` or `.json`; `Open SD card file` on the device lists
them.

## The journeys

```
cd rust && SPECTE_LOOPBACK=<as above> ../.venv/bin/python board/tools/journey.py --loopback --real --out build/journey
```

The run starts a `bitcoind` of its own on a free port and stops it, and gives every loopback
an internal flash image of the run (`--flash`, #384). `--card` adds the three journeys of the
card (`card`, `sd-host`, and `power-cycle`, all passing; `KNOWN` is empty); `--probe <name>`
runs one; `--journey qr-sign` the signature by the camera (with `--via scanner` since #379)
and `--journey usb-sign` the signature by the wire (`docs/workflows.md`). On a board the same
tool takes `--port`, `--booted` and `--image`, and the board is the owner's to run.

## Evidence, the ledger, and a pull request

- Evidence goes under `docs/research/experiments/<date>-<name>/`, with the commit it was made
  at and what did not run. A picture of a frame is never edited: a new picture is taken.
- Before a pull request: `tools/regen.py --check` holds the chain (spec, what the panel draws,
  suites, gate run, port map, legacy map, ledger) in step; the check of `port/rendered.json` runs
  one test of `specte-render` with cargo (on a shared build host, through `heavy`). A pull request that moves what the ledger reads
  writes the ledger again with `tools/obligations.py --write`, in the same pull request.
- The ledger cites a thing by what it is - a symbol, a thing of the spec, a text of a document -
  never by the line it stands at today: `docs/source-refs.md` says the forms, and
  `tools/port.py context <obligation>` gives an agent one obligation with where each citation
  is today and the exact command of every test it names.
- The pull request says what was tested and what was not. The gate is the coordinator's
  (`tools/land.sh`); the merge is behind the claim of the integration point (#50) and behind
  the comparison of the tree it will give with the tree that was gated (#525).

Before any gate, `tools/preflight.sh` costs about a minute and saves the eight of a gate
(2027-01-01, #669: two gates were spent on a ledger left not regenerated and a tools test left on
stale literals). With no build and no network it runs `tools/regen.py --check`, `cargo metadata
--locked --offline` in `rust/` and `rust/board`, the Python and the shell the branch adds or
changes, the files of the gate's `tools_tests` that need the tree and the interpreter only, and
gitleaks over the commits the branch adds; it judges nothing the gate does not. One line says
`ok`, `FAILED`, or `skipped, because` with what the host lacks, and the last line is one to paste
on the pull request. On a host that cannot run the gate it still catches what a minute catches:
`SPECTER_LEGACY_ROOT` gives it the tree of Specter-DIY (without it, the checks of the chain that
replay a host request are skipped), and the two `cargo check` of `rust/board` run only where the
disk is not URGENT and `PREFLIGHT_SCRATCH` names a directory of the session for the target
directory. Measured on x280 (2027-01-01 and 2027-01-02, at rest): 20 minutes, 1228 s at `b03f32a` and 922 s at
`bd88435` (the chain alone 105 s to 217 s; the same files take 95 s at rest in the table of the
gate on a host of the gate), and a file that a bound of its own ends there is skipped with the
reason.
Six files of the list were red on x280 by the host alone, not by the tree: four read at
`b03f32a` (`tools/test_gate_end_to_end.sh`, `tools/test_gate_legacy_map_step.sh`,
`tools/test_gate_obligations_step.sh`, `tools/test_gate_tools_step.sh`) and two more at `bd88435`
(`tools/test_robot_shards.py`, `tools/test_serial_board.py`; 2027-01-01): `PREFLIGHT_SKIP_TESTS`
takes them out by name, and each is then a line that says so.

## Traps

- A build that takes minutes and fills a directory you did not choose: `CARGO_TARGET_DIR` is
  not set in that shell.
- `cargo run --example loopback` without `--target x86_64-unknown-linux-gnu` builds the
  example for the board and has nothing to run: use `cargo host-run`, or name the target.
- A test of the board that fails on a tool it cannot find: see the table above.
- Two runs of `loopback_shadow.py` on one host take each other's consoles: give the second
  its own `--base-port`.
- A number quoted from a page: it is stale. Ask the tool.
