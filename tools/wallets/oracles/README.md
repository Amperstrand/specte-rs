# The oracles: the upstream wallets on the console protocol

An **oracle** is the real upstream application, at its pin, run headlessly and
deterministically as a process that speaks the console of `specte-device`'s loopback
(`rust/board/device/src/session/protocol.rs`): what drives the Rust device drives the
upstream the same way — one JSON command a line on stdin, `screen` events and an `ack` on
stdout. The contract is `ORACLE-PROTOCOL.md` of the lane (WALLET-BEHAVIOR-08, leg 2,
Amperstrand/amperstrand-ops #840); its source of truth on the other side is the Rust console and the
engine's process tap (`tools/wallets/taps.py`, `ProcessTap`).

Three files, one wallet:

| file | what it is |
|---|---|
| `console.py` | the wallet-independent half: argv, the stdin reader, the table of the commands, the `ack` and its `seq`, the discipline of stdout, the endings. Any adapter with the interface its docstring names (a fake one in `tools/test_oracle_console.py`) |
| `krux_scaffold.py` | the scaffold of the Krux frontend: the real `src/boot.py` of selfcustody/krux under the mocks of its own simulator, a virtual clock, storage empty and new, the display's calls recorded. **The story mode of `tools/krux/ref.py` is here too** (`story_main`, moved as it was), so that the reference executor and the oracle run the same mocking code |
| `krux_oracle.py` | the Krux adapter: the live input, the camera, the `screen` object read from the live objects, the commands that take many inputs, the recording at exit |
| `seedsigner_scaffold.py` | the scaffold of the SeedSigner frontend: the real `src/main.py` of SeedSigner/SeedSigner under the mocks of its own test suite, a cooperative virtual clock on which the upstream's threads run, the `ImageDraw` calls recorded |
| `seedsigner_oracle.py` | the SeedSigner adapter: the live input (the joystick's wait and the camera), the `screen` object, the commands that take many inputs, the endings, the recording at exit |

There is no `tools/wallets/__init__.py` and none is needed: the oracles import their
siblings by inserting this directory into `sys.path`.

## Running the Krux oracle

```
<checkout>/.venv/bin/python tools/wallets/oracles/krux_oracle.py regtest --frontend=krux --krux <checkout>
```

with the paths of the lane as the example (x280, 2027-01-02):

```
/tmp/opencode/ses_d2cbfab44ffe27ilqGEC901Az1/wb08-run/krux-venv/bin/python \
    tools/wallets/oracles/krux_oracle.py regtest --frontend=krux \
    --krux /tmp/opencode/ses_d2cbfab44ffe27ilqGEC901Az1/wb08-run/upstreams/krux
```

- argv is what `loopback_command(wallet, binary, network)` builds: `<network>
  --frontend=<wallet>`, then the options. `<network>` is `main`, `testnet` or `regtest`
  (anything else: exit 2, one line on stderr): Krux knows `main` and `test`
  (`krux/krux_settings.py:144`); `testnet` and `regtest` both set `test`.
- `--krux <checkout>` (required): selfcustody/krux at `v26.11.0` (`659df8d`), its
  submodules initialised. The storage of a run — the simulator's `sd/` and `flash/` — is a
  directory of the run's own, empty and new at every start, removed at its end (the
  working directory `Scaffold.private_storage` makes: `<base>/simulator/`, with `assets`
  and `../firmware` as links to the checkout's); the checkout is written nowhere.
  `SPECTE_KRUX_STORAGE=<dir>` names `<base>` instead, kept after the run. Until 2027-01-02
  the storage was the checkout's own `simulator/sd` and `simulator/flash`: with several
  oracles at once each boot emptied the others' (the first batch on the HP: 18 boots of
  3,089 came up on the disclaimer page, on the default settings, or not at all).
- `--settings <JSON | @file>`: the `settings` object of the upstream's `settings.json`;
  default `{"i18n": {"locale": "en-US"}}` (the upstream's defaults, in English). The
  upstream reads its settings once, where its module is imported — which the simulator's
  mocks do before the file is written — so `Scaffold.new_storage` makes it read the file
  just written (`load_settings`: the store and the locale are loaded again). Until
  2027-01-02 a run held whatever settings an earlier run had left in the shared folder,
  or the upstream's defaults (the `main` network) on an empty one.
- `--acknowledged true|false` (default `true`): whether the disclaimer of this version is
  acknowledged already. With `false` the first screen is the disclaimer.
- `--out <dir> --name <journey>`: at exit, the recording of the journey in the format the
  reference executor writes (below).
- The display: `DISPLAY` names a virtual display (the simulator measures its fonts through
  pygame) — under Xvfb, as in `tools/test_krux_oracle.py` (which starts `xvfb-run -a` when
  neither `DISPLAY` nor `SDL_VIDEODRIVER` is set); or, where no X exists at all,
  `SDL_VIDEODRIVER=dummy` in the environment (the same screens: 19 journeys' protocol streams
  byte-identical with and without X, 2027-01-02). The oracle does not start a display itself.
  For the engine: `SPECTE_LOOPBACK=<a wrapper that runs the line above>` and the
  environment of the process carries `DISPLAY`, or `SDL_VIDEODRIVER=dummy`.
- `libzbar`: every oracle imports pyzbar at start (`kruxsim.mocks.sensor`). Where the system
  has no libzbar, the bundle's `deb-libs/` is put on `LD_LIBRARY_PATH` by `hp_job.sh` (it holds
  the unversioned `libzbar.so` that `ctypes.util.find_library` needs); the scaffold imports
  pyzbar before the simulator's mocks replace `open` (their `uopen` takes a str path, and
  `find_library` opens files by a bytes name where ldconfig has no zbar).
- `ORACLE_DEBUG=<seconds>`: every N seconds the stacks of every thread, on stderr (a
  stuck oracle says where it is).
- The interpreter must carry what the simulator's mocks import (pygame, numpy, opencv,
  Pillow, pyzbar, pyqrcode, embit, …): the checkout's own `.venv`, or the lane's.
- **embit at the pin** (decided 2027-01-02 on what the upstream runs): Krux runs
  `vendor/embit` — `pyproject.toml` installs it editable from there (`[tool.uv.sources]`),
  `uv.lock` resolves 0.8.1 from it for the tests and the simulator (`uv sync --frozen`,
  `.github/workflows/tests.yml`), and the firmware ships that tree (`Dockerfile`:
  `pip install vendor/embit`, `cp -r vendor/embit/src/embit … builtin_py`). An interpreter
  whose site-packages hold PyPI's `embit==0.8.0` is not Krux's environment: under it the
  live "Sign to QR code" dies on `AttributeError: 'InputScope' object has no attribute
  'required_time_locktime'` (a field only the vendored `psbt.py` has). Put the pin's tree
  first on the oracle's path — `PYTHONPATH=<checkout>/vendor/embit/src` in the
  environment of the oracle's PROCESS, never in the oracle module (`tools/krux/ref.py`'s
  story mode keeps the environment it documents). `hp_job.sh` does it through
  `explore.py --env` (`oracle_env`); `frames.py` takes `vendor/embit` by itself. Proof
  (x280, 2027-01-02): the 28 landed story recordings byte-identical under 0.8.0 and the
  vendored 0.8.1, `tools/test_krux_oracle.py` 9 OK under both; the two differ only where
  0.8.0 cannot follow — F1-wpkh › "Sign to QR code" is `Page.display_qr_codes` (2 parts)
  under the pin and that error page under 0.8.0.

Under `tools/wallets/taps.py`'s `ProcessTap`: `Popen([binary, network, "--frontend=krux"],
stdin=PIPE, stdout=PIPE, stderr=DEVNULL)`; the first line is the first `screen`; a command
is answered by exactly one `screen` then one `ack` (a refusal: the `ack` alone).

## What each command does for Krux

| command | on the Krux device |
|---|---|
| `button` / `key` `{value}` | a physical button, by either naming: the upstream's `BUTTON_A\|B\|C` (ENTER, PAGE, PAGE_PREV) and `LONG_A\|B\|C`, the device's `PRESS`, `KEY1`, `KEY2`, `PRESS_LONG`, `KEY1_LONG`, `KEY2_LONG`. The answer is what the upstream's own `_detect_press_type` returns (`input.py:259`): **the first press of a button after a touch only wakes the buttons** (`ACTIVATING_BUTTONS`, nothing moves: the login menu needs PRESS, PRESS), a long press is ENTER→SWIPE_LEFT, PAGE→FAST_FORWARD, PAGE_PREV→FAST_BACKWARD. Anything else: `ok:false`, `` `X` is no button of the device `` |
| `click` `{text}` | a touch on the row with that label: the rows of the menu in its window (`buttons`), a key of the keypad that is up (`<`, `Esc`, `Go`, a letter), `Yes`/`No` of a prompt, a word or `Esc`/`Go` of the review of a mnemonic. The label is matched exactly, then without the leading `<` and without case (`Back` finds `< Back`). Absent: `ok:false`, `no row <text>` |
| `tap` `{x,y}` | a touch at the upstream's region coordinates: x in [0, 320), y in [0, 480) on the Amigo, the frame of the draw calls (`labels` has no coordinates, the regions do). Outside the panel or the rows: `ok:false`. Inside an open scan: leaves it |
| `type` / `text` `{value}` | the keys of the keypad that is up (`Page.capture_from_keypad`), one a letter, as a finger would: the "More" key turns the keyset when a letter is on another; then `Go`. The upstream's own auto-Go may end the capture before (a word of BIP39 that a prefix names alone). No keypad up: `ok:false` |
| `digits` `{value}` | the same, on a keypad of digits (the word numbers in decimal, hexadecimal or octal): a non-digit is refused |
| `mnemonic` `{value}` | 12 or 24 BIP39 words (checked against `embit`'s wordlist first), entered whole by the upstream's own way from wherever it waits. **At a menu**: touches "Load Mnemonic", then "QR Code", and hands the camera ONE frame holding the words separated by spaces — the form `load_key_from_qr_code` splits (`mnemonic_loader.py:338-345`). **In an open scan**: hands that frame over. **At the entry by words** (`_load_key_from_keypad`): types every word on the keypad and answers Proceed?, the confirmation of each word and Done? with a touch on Yes (No at Done? while words remain). The command ends where the upstream holds the words: the review of them (`MnemonicEditor.edit`) or, with `hide_mnemonic`, the menu of the key |
| `pin` `{value}` | refused: `ok:false`, `the Krux device takes no PIN`. The upstream has a gate at boot, the TC code (`boot.py:63`, `pages/tc_code_verification.py`), that exists only once a code is stored in the flash and `security.boot_flash_hash` is on: never on a device with empty storage |
| `screen` | the current state again |
| `qr` / `scan` `{frame}` | ONE frame to the camera while a scan is open: `frame` is the **text of the code** (as the Rust console takes it: `scan_named(kind, text("frame"))`). The oracle encodes it as the upstream's own mock encodes for the panel (`simulator/kruxsim/mocks/qrcode.py`: pyqrcode, error L) into a 320×240 image, which the simulator's `sensor` mock decodes with pyzbar as it decodes the images of its sequences. An animated code is a frame a part, each its own `scan`. No scan open: `ok:false`, `no scan is open` |
| anything else | `ok:false`, `unknown command`; a line that is not JSON (or a command with a missing or ill-typed field): `ok:false`, `bad command: …`; a blank line: nothing |

**Every wait is a state, blocking or not.** A menu of Krux waits non-blocking for
`screensaver_time` minutes (5 by default) and an animated QR code for 300 ms a frame;
the upstream's `_wait_for_press` checks the events at every step of such a window
(`input.py:229-246`), so the oracle stops at every wait, shows the screen and takes the
command there (`oracle.poll` says `block`, `non-block` with `wait_ms`, or `camera`).
The virtual clock moves only between an input and the next wait: no wall-clock value
reaches a screen, and a screensaver never starts by itself.

**The camera is a wait.** `QRCodeCapture.qr_capture_loop` polls the raw events and
`Camera.snapshot()` in a loop of its own (`pages/qr_capture.py:127-215`); the oracle
wraps `krux.camera.Camera.snapshot` and stops there (`note: "scan open"`). In an open
scan every button leaves (the Amigo has no light and the simulator's camera has no mode
control: ENTER, PAGE, PAGE_PREV and a touch all break the loop), so a long press is the
press of the same button there.

## The `screen` object, for Krux

Read from the live objects at the moment the upstream waits — the frames of the app
thread say where it is; nothing of the upstream's logic is re-implemented.

| field | where it comes from |
|---|---|
| `screen`, `legacy_class` | the qualified name of the frame of the upstream that waits: `Menu.run_loop`, `Page.prompt`, `Page.capture_from_keypad`, `MnemonicEditor.edit`, `QRCodeCapture.qr_capture_loop`, `Page.display_qr_codes`, `Disclaimer.show`, `Page.shutdown`… (the convention of the Rust `View::name()`); when the wait is not in a page, the boot's function: `boot.login`, `boot.disclaimer` |
| `state` | the page's frame and the waiting one: `Login.load_key/Menu.run_loop` (the Load Mnemonic menu), `Page.run/Menu.run_loop` (the login menu), `MnemonicLoader._load_key_from_keypad/Page.prompt`, `Page.shutdown/Page.prompt`; a function the upstream nests keeps its class and name (`SettingsPage.namespace.handler`). The Rust `state` strings (`menu.login`…) are symbols of the frontend, not derivable from live objects: they are not imitated |
| `template` | `krux.<state>`, lower case, separators to dots |
| `title` | a menu: what stands above its area since the panel was last erased (the status bar, the box of a key: the fingerprint, the network, the policy); a keypad: its title (`Passphrase`, `Word 3`); a prompt: what was drawn before its text; the review of a mnemonic: `BIP39 Mnemonic` and the fingerprint; a QR code: its title. Empty when nothing is |
| `note` | `focus=N window=a..b` for a menu (1-based window), `answer=Yes\|No` for a prompt, `focus=N keyset=K typed=N` for a keypad (a COUNT), `focus=N checksum=True\|False` for the review, `scan open` in a scan, `page=N` on the disclaimer, else `any button` |
| `message` | the text of a prompt, the lines of a page that waits on its own, `Part i / n` of an animated code; empty for a menu (its rows are `buttons`) |
| `labels` | every text the display drew since the input before, in draw order — the record of `tools/krux/ref.py`, so `compare.py` reads a live recording as it reads a story's |
| `buttons` | the rows a touch chooses: `[{"text": LABEL}]`, a row the upstream draws disabled (`ina: true`), then the keys of a keypad flagged `key: true` (the shape the Rust console gives its `buttons`, so that `Obs.controls()` skips them) |
| `keys` | the labels of the keypad that is up, in the order `Keypad.draw_keys` draws them (`a`…`z`, the label of "More", `<`, `Esc`, `Go`) |
| `popup` | `true` while a prompt is raised over a keypad or the review (`Page.esc_prompt`) |
| `error` | the upstream's own error page: `Menu._clicked_item` catches an exception and draws `Error:` and it (`pages/__init__.py:844`) — the text after `Error:` |
| `oracle` | `symbol` (`<module>.<page frame>`), `widget` (the class of the input widget), `focus`, `items`, `draws` (the display calls since the last input), `draws_sha256` (sha256 of the canonical JSON of the draw record), and `poll`, `wait_ms`, `window` |

Masking: the letters typed on a keypad are in no observation. The story mode masked the
buffer of the passphrase keypad by its length; the oracle masks, exactly, the buffer of
EVERY keypad header (`Record.secrets`: the strings `Page._print_keypad_header` may draw
for the buffer), and the passphrase again on its review, as before. The upstream's own
review shows `Passphrase (7): *******`.

## The recording at exit

With `--out <dir> --name <journey>` the oracle writes `<dir>/<journey>.json` in the
format `tools/krux/ref.py` writes and `tools/krux/compare.py` and
`rust/board/device/tests/krux_stories.rs` read:

```
{"story": <journey>, "device": "maixpy_amigo", "upstream": "v26.11.0 659df8d…",
 "steps": [{"input": {"k": "BUTTON_A"}, "draws": […]}, {"input": {"tap": [160, 51]}, "draws": […], "cmd": {…}}, …],
 "frontend": "krux", "ended": "finished"|"closed", "commands": 8}
```

one step an input the upstream took (a scripted command is several steps; the first
carries the console command in `cmd`), `draws` being what the display drew after it. A
state is verified when two recordings agree.

## What was decided, and why

1. **Every wait is a state** (blocking or not, the camera included). The task's first
   reading — a non-blocking poll must not take a command — cannot show even the login
   menu: `Menu.run_loop` waits non-blocking by default (`pages/__init__.py:802`,
   `screensaver_time` 5 min) and the screensaver loops on non-blocking waits for ever.
   The upstream itself takes a press inside such a window (`input.py:229-246`); the oracle
   does the same, and the clock stays still while it waits.
2. **`mnemonic` by both ways**, through the upstream's own primitives only: the camera
   (the engine's `home` setup is PRESS, PRESS, `mnemonic`, which lands on the Load Mnemonic
   menu) and the keypad (touches on the keys, the upstream's autocomplete and prompts).
   No setter of any attribute of the upstream is used anywhere.
3. **`scan{frame}` takes the text of a code**, as the Rust console does, and the image is
   made with the upstream's own encoder: a real code the real mock decodes.
4. **`pin` refused**: no PIN screen is reachable from empty storage (the TC-code gate
   needs a stored code).
5. **`ref.py` refactored, not duplicated**: its story mode moved verbatim into the
   scaffold. Proof: the 28 stories of `spec/krux/stories/p0.json` and `p1.json` (and
   `p2_walk_00`) recorded by the original `ref.py` (sha256 537338b8…, the file at `main`
   b03f32a) and by the refactored one give the same sha256 for every file
   (`REPORT-krux-oracle.md`, §5: measured 2027-01-02, upstream 659df8d). One story of the
   landed set, `p2_walk_01`, opens a camera capture, where the STORY mode cannot advance
   (its 170 s timeout hit with the original `ref.py` too): the live mode parks there.
6. **The names**: `screen`/`legacy_class` follow the Rust `View::name()`; `state` is the
   pair of frames, not a symbol invented for the occasion.
7. **`tap` coordinates** are the upstream's regions, not the panel's mirrored frame: the
   Amigo mirrors x when it draws (`Display.draw_string`, `flipped_x`), the regions of the
   touch are not mirrored.

## Limits (what is not driven)

- One input a command; a long press is a code (`LONG_*`), never a held button; no swipe
  (the upstream's `SWIPE_*` come from a touch's travel; `LONG_A|B|C` are the buttons').
- In an open scan every button leaves it and a long press is its press: the capture loop
  reads the raw events.
- The card slot has no card (`SDHandler.__enter__` fails, as without a card): "Load from
  SD card", saving and loading from the card, the encrypted storage on it.
- The hardware-wallet slot, the printer, the light, the battery and the encoder are not
  on the Amigo this build is for (`kboard`); the TC-code gate and the flash tools are not
  reachable from empty storage.
- A frame is one whole code; the entropy capture by camera takes real frames only.
- Time does not pass while the oracle waits: the screensaver (5 min without an input),
  the auto-shutdown and the notices that time out are never reached by themselves.
- The device is the Amigo (`maixpy_amigo`): the one board the landed reference executor
  runs; other boards of the upstream are not built here.
- One oracle a process, one process at a time: the simulator's `sd/` and `flash/` are
  folders the runs share.

## The SeedSigner oracle

The same three files, one more wallet: `seedsigner_scaffold.py` (what runs the upstream: the
mocks, the virtual clock, the record) and `seedsigner_oracle.py` (the adapter), on `console.py`.
No display, no X, no Qt, no camera, no GPIO at any point: the renderer draws on a null panel
whose frames are recorded.

```
<venv>/bin/python tools/wallets/oracles/seedsigner_oracle.py regtest --frontend=seedsigner --seedsigner <checkout>
```

with the paths of the lane as the example (x280, 2027-01-02):

```
/tmp/opencode/ses_d2cbfab44ffe27ilqGEC901Az1/wb08-run/ss-venv/bin/python \
    tools/wallets/oracles/seedsigner_oracle.py regtest --frontend=seedsigner \
    --seedsigner /tmp/opencode/ses_d2cbfab44ffe27ilqGEC901Az1/wb08-run/upstreams/seedsigner
```

- `--seedsigner <checkout>`: SeedSigner/SeedSigner at its pin (`cffdf248`), default
  `$SPECTE_SEEDSIGNER_ROOT`, else `$WB08_RUN/upstreams/seedsigner`. The checkout is only read:
  the oracle works in a run directory of its own (`--run-dir`, else a fresh one under `$TMPDIR`),
  where the settings file of the run lives; nothing is written into the checkout.
- `<network>`: `main`, `testnet` and `regtest` set the upstream's `network` setting (`M`, `T`,
  `R`) unless `--settings` names it; the derivation paths the upstream shows follow it.
- `--settings <JSON | @file>`: the upstream's settings by its own attr names
  (`{"locale": "en", "network": "M", "persistent_settings": "D"}`), read by the upstream itself
  from the run's settings file; default the upstream's own (English). Storage is new at every
  start: a setting changed in a journey is gone in the next process.
- `--seed-shown`: the journey starts with the lab's test mnemonic loaded by the upstream's own
  entry and the key's menu shown; the first screen is that menu and every input it took is in the
  recording (the first carries `{"cmd":"mnemonic",…}` and the last the click on Done).
- `--out <dir> --name <journey>`: the recording at exit (below).
- `--crash-on <View>`: the tests' hook — the application dies when the View named enters its run.
- The interpreter must carry what the upstream imports: Pillow (with libraqm), embit, qrcode,
  pyzbar (libzbar), urtypes, gettext translations from the checkout's `src/seedsigner/resources`.
  No numpy, no picamera: the camera's hardware-facing methods are the mock.
- `ORACLE_DEBUG=<seconds>`: the stacks of every thread on stderr, every N seconds.

### What each command does for SeedSigner

| command | on the SeedSigner device |
|---|---|
| `button` / `key` `{value}` | the joystick `UP`, `DOWN`, `LEFT`, `RIGHT`, `PRESS` and the three keys beside it `KEY1`, `KEY2`, `KEY3` (either case). In every menu the three keys are a click of the selected button (`KEYS__ANYCLICK`, `hardware/buttons.py:205`); the screens that give them a meaning keep it: the entry of a word (KEY1/KEY3 scroll the candidates, KEY2 picks the highlighted one, `seed_screens.py:310-329`), the passphrase (KEY1 abc/ABC, KEY2 the next of 123/!@#/*[], KEY3 save). Anything else: `ok:false`, `` `X` is no button of the device `` |
| `click` `{text}` | the row a user would choose, found again on every screen the upstream shows: in a list DOWN/UP to it then PRESS; in the Home grid by rows and columns; `<top>` (or `top`, `Back`, `arrow`, the glyphs `←`/`⏻`) is the arrow or the power button of the top bar (LEFT out of a list, UP from the first row); `Save` is KEY3 on a keyboard; the side buttons of the passphrase by their labels (`ABC`/`abc`, `123`/`!@#`/`*[]`); a candidate word of the entry is scrolled to and picked with KEY2. Absent: `ok:false`, `no row <text>` |
| `tap` `{x,y}` | refused: `ok:false`, `the SeedSigner device has no touch panel: it is driven by the joystick and its three keys` |
| `type` / `text` `{value}` | the keyboard that is up (`KeyboardScreen`, the passphrase): a letter a letter, by the joystick on the upstream's own `Keyboard` — the cursor is read after every move (`get_selected_key()`; a wide key, the space, DEL, is reached when the upstream says the cursor is on it), the pages of the passphrase are turned with KEY1/KEY2 when the letter is on another. Nothing is saved: `Save` is a click. On the entry of a word: refused (`mnemonic` does it). No keyboard up: `ok:false`, `` `type` needs a keyboard: none is up `` |
| `digits` `{value}` | the same, and refuses a letter |
| `mnemonic` `{value}` | 12 or 24 BIP39 words (checked against the upstream's own wordlist first), entered whole by the upstream's own way from wherever it waits: at a menu it goes Seeds → Load a seed → "Enter N-word seed" and types every word on the entry — a letter is locked with PRESS when the cursor is on it, the upstream's own auto-jump is read (never assumed), KEY2 picks the word (≈10 joystick inputs a word); in an open scan it hands the camera ONE frame holding the words separated by spaces (the upstream reads a mnemonic as text: `QRType.SEED__MNEMONIC`). It ends where the upstream holds the key: `SeedFinalizeView` (the fingerprint, Done / BIP-39 Passphrase). An invalid phrase: the upstream's own "Invalid Mnemonic!" screen, the command refused there (`checksum failure`) |
| `pin` `{value}` | refused: `ok:false`, `the SeedSigner device takes no PIN` |
| `screen` | the current state again |
| `qr` / `scan` `{frame}` | ONE frame to the camera while a scan is open: `frame` is the text of the code (as the Rust console takes it), encoded as a QR code (`qrcode`, error L, a quiet zone of four modules — the upstream's own encoding for its panel) into the 480×480 image the mock camera returns; `hex:` before it: the bytes of a binary code (a SeedQR). A key in an open scan comes back as the next frame of the same scene (the upstream reads the keys when a frame comes, `scan_screens.py:234-263`): LEFT or RIGHT leaves it, any other key does nothing. No scan open: `ok:false`, `no scan is open` |
| anything else | `ok:false`, `unknown command`; a line that is not JSON, a command with a missing or ill-typed field: `ok:false`, `bad command: …`; a blank line: nothing |

**The clock is virtual, and the threads of the upstream run on it.** The upstream starts threads
beside its screens — the toast that offers to remove the card (3 s after Home, 5 s long), the
breathing border of a warning, the display of a QR code, the scrolling of a long label, the live
preview of a scan. None of them runs by itself: the clock moves only when the application thread
sleeps, and each thread then takes the turns that are due, one iteration at a time, in deadline
order. Nothing of the wall clock reaches a draw, and the laptop's load changes nothing. Two rules
make their behaviour visible all the same: a key that arrives is shown at once to the threads that
read the keys by themselves (the toast is cancelled by a press, as on the device), and **an input
lets the threads beside the screen take one turn** (the QR view's brightness changes after UP/DOWN,
the border of a warning breathes a step). Time does not pass while the oracle waits for a command:
the brightness tip of a QR view stays up (it would leave after 1.2 s), the toast never comes by
itself, the screensaver never starts.

### The `screen` object, for SeedSigner

Read from the live objects at the moment the upstream waits — the View whose `run` is on the
stack and the screen it shows; nothing of the upstream's logic is re-implemented.

| field | where it comes from |
|---|---|
| `screen`, `legacy_class` | the upstream's **View** class: `MainMenuView`, `LoadSeedView`, `SeedMnemonicEntryView`, `PowerOffView`… — the name the Rust device gives (`legacy_class`, `rust/board/seedsigner/src/view.rs:631`) and the name in the landed recordings; `docs/seedsigner.md`: "the screen event's `screen` is the upstream's View class". (`VIEW_IN_SCREEN` in the adapter turns this to the Screen class in one line.) |
| `state` | `<View>.<Screen>`: `MainMenuView.MainMenuScreen`, `SeedExportXpubQRDisplayView.QRDisplayScreen` |
| `template` | `seedsigner.<view>` in snake case: `seedsigner.main_menu`, `seedsigner.seed_mnemonic_entry` |
| `title` | the top bar as drawn (`TopNav.text`): `Home`, `Load a Seed`, the fingerprint on the key's menu; on a scan the caption without its back hint (`Scan a QR code`); empty where the screen has no bar (a QR view) |
| `note` | `focus=N` (the selected row, `selected_button`) or `focus=top` (the arrow of the bar is the selection) — the device's own strings; on a warning or an error the headline comes first, as the device writes it: `Privacy Leak!; focus=0`; the entry of a word: `11 of 12 words; 4 letters; 1 matches; highlight=0` (+ `;focus=top`), the passphrase: `10 characters; page=abc`, a keyboard: `cursor=a typed=3`; empty on a scan (the device's), on a QR view a hint |
| `message` | the text of the page: the `TextArea`s and `IconTextLine`s of the screen (the fingerprint of the finalize screen alone; `Fingerprint: …`, `Derivation: …` on the details), the headline of a warning first in `note`; a scan: its caption as drawn. **The transaction overview** (`PSBTOverviewScreen`) has no such component — its callout and its flow chart are drawn to temp images — so there `message` is the page's own lines as it drew them (the spend callout, then each row: `1 input`, the destination, `fee`, ` (!)` on the fee row when the fee is high), less its title and its button: two transactions are two states (F1-wpkh `99,000 / tSats / … / fee` and F4-highfee `70,000 / tSats / … / fee (!)`, 2027-01-02; until then both were one state, the amounts being outside the state key). The fee's amount and percent are not on that page: they come with "Review details" (`PSBTMathScreen`, in components) |
| `labels` | every text drawn since the input before, or since the page began to draw when that is later (a screen pre-renders its title into an image before its own clear), in draw order; the glyphs of icon fonts are not texts, and a caption drawn twice in a row (its shadow) is one |
| `buttons` | the rows a click chooses: `[{"text": LABEL}]` from the screen's own buttons; the side keys of the passphrase by their labels (`ABC`, `123`, `Save`); `<top>` on the entry of a word; then the keys of the keyboard flagged `key: true` (the shape the Rust console gives its buttons, so that `Obs.controls()` skips them) |
| `keys` | the keys of the keyboard that are up, in the grid's order, the codes the upstream gives them (`a`…`z`, `SPACE`, `CURSOR_LEFT`, `DEL`): on the entry of a word the ACTIVE ones (the letters that can follow) |
| `popup` | `true` while a toast is over the screen (its thread holds the renderer's lock) |
| `error` | the upstream's own error screen (`ErrorScreen`): `System Error` with the exception, `Hardware Error` when the camera cannot be reached — its headline and text |
| `oracle` | `symbol` (`<View>.<Screen>.<kind>`), `widget` (the Screen class), `focus`, `items` (the rows, the candidates, the keys), `draws`, `draws_sha256`, and `kind`, `view`, `screen_class`, `window` (the rows of a scrolled list that are on the panel), `t` (the virtual clock, seconds), `poll` (`block`, or `camera` in a scan) |

Masking: the letters typed on a keyboard are in no observation. The scaffold masks the buffer where
it is drawn (`TextEntryDisplay.render`: the whole, all but the last letter, the last letter → `*`
a letter), the passphrase again on its review (the screen draws it cut into lines, at its
construction), and every text read from a live object goes through the same mask (`title`,
`message`, `buttons`, `oracle.items`). `note` carries counts: `7 characters`, `4 letters`.

### The endings, for SeedSigner

- **Power off** shows the upstream's "Just Unplug It" screen, which waits for the user to
  unplug: that wait is the end of the run — the screen is the last, the pending command is
  answered `ok:true`, the oracle exits 0.
- **Restart** would replace the process (`os.execv` in `RestartView.DoResetThread`): the thread is
  not started, the "Restarting" screen is drawn and the run ends the same way.
- The application dies (anything the Controller's own handler cannot catch): `{"event":"error",
  "where":"app","error":"<last traceback line>"}`, the pending command `ok:false` with `the
  application ended: …`, exit 1. An exception inside a View is not a death: the upstream shows its
  own `System Error` screen, and the oracle reports it in `error`.
- A defect of the oracle itself is never shown as the upstream's: it is a refusal (`the oracle
  failed: …`, with the trace on stderr) and the upstream still waits where it did.

**The Rust device differs here** (`rust/board/seedsigner/src/ui/mod.rs:231`: `View::Restart |
View::PowerOff => Nav::Stay`): it stays on both screens where the oracle ends the run. The lane
decides which is right (amperstrand-ops #840).

### The recording at exit, for SeedSigner

```
{"story": <journey>, "device": "seedsigner-pi", "upstream": "cffdf248…",
 "steps": [{"input": {"k": "RIGHT"}, "draws": […]}, {"input": {"k": "PRESS"}, "draws": […], "cmd": {…}},
           {"input": {"qr": "<the text of the code>"}, "draws": […], "cmd": {…}}, …],
 "frontend": "seedsigner", "ended": "finished"|"closed", "commands": 7}
```

one step an input the upstream took (a scripted command is several steps: `mnemonic` is ≈130 for
12 words; the first carries the console command in `cmd`), `draws` being every `ImageDraw` call,
paste and frame since it (texts masked, images by a sha256 of their pixels).

### What the landed stories give (measured 2027-01-02 on x280, upstream `cffdf248`)

`spec/seedsigner/stories/p0.json` replayed as `button` commands against the Rust device's
`spec/seedsigner/recorded/p0.json` (View class, title, focus, rows at every step): **79 of 84
steps equal** (74 of 84 with the device's own row labels); equal at every step in `p0_home`,
`p0_home_grid`, `p0_power_options`, `p0_seeds_menu`, `p0_load_seed`, `p0_settings_menu`,
`p0_back_stack`, `p0_camera_error`. Every other step is the device's own limit, which the oracle
makes visible: its `NotYetImplementedView` where the upstream has the screen (`QR code density` →
Low/Medium/High; `Calc 12th/24th word` → "Mnemonic Length"), its labels `New seed
(camera)`/`(dice)` where the upstream draws `New seed` twice with icons. The other three
stories of `p2.json` have no device recording to compare with; they replay clean on the oracle
(every ack `ok`, exit 0) and end where their names say. `p2_xpub_export` (176 keys, the 12 words typed on the
upstream's keyboard): **176 of 177 steps equal**, every note of the entry included
(`11 of 12 words; 4 letters; 1 matches; highlight=0`); the one step is the Caution screen, where
the device's recording writes `focus=0` and its own `View::Warning` format (and the oracle)
`Privacy Leak!; focus=0`.

### Limits (what is not driven), for SeedSigner

- No touch panel (`tap` refused); no long press (the upstream's repeat logic is not reached: one
  command, one press); no PIN.
- The card slot is empty (`MicroSD` reports no card): nothing is saved to a card, "Persistent
  settings" stays disabled, the toast that offers to remove the card still comes.
- Time does not pass while the oracle waits: the brightness tip of a QR view stays up, an animated
  QR code shows its first part, the screensaver never starts, the splash holds no longer than its
  sleeps.
- The tools that make a seed of entropy are not driven: the dice (`New seed (dice)`) takes its
  rolls on a keyboard (`digits` can type them), the camera entropy gets a fixed noise frame
  (`capture_frame`), the coin flips and the word selection take their input — none of it is
  verified, and no journey here claims a seed was created.
- The Version screen's timestamp is the checkout's source-file mtimes (the upstream's own fallback
  when its `git` shell calls fail outside a repository; the version name is the pin's short hash).
- One oracle a process; the interpreter needs the upstream's dependencies (no numpy needed).

## Hypothesis edges: frames for an open scan (2027-01-02)

An exploration by journeys tries the inputs a state offers, so an open scan only ever got a
way out: in the first batch 13 of 14 signing candidates were unreached. `--hypotheses` adds, at
every state where a scan is open (`oracle.poll == "camera"`), prepared **frames** — the text of
a QR code — each a named hypothesis about what the upstream does with it:

- `frames.py` builds the corpus at exploration time, never commits it: in the oracle's own
  interpreter, from the checkout the oracle runs (`--krux`/`--seedsigner`), with embit as the
  upstream pins it (Krux editable from `vendor/embit`; SeedSigner `embit==0.8.0`), the way the
  upstreams' own tests make a PSBT for a key. 14 frames for Krux, 15 for SeedSigner (+ the
  CompactSeedQR as `hex:`): F1-wpkh (a valid p2wpkh PSBT for the loaded key, fee 1 %), F1-pkh
  (the same seed at m/44h), F2-other (another key's PSBT paying the loaded key), F3-garbage,
  F5-truncated, F4-highfee (30 % of the spend), F4-unverified (two witness-only inputs),
  F4-no-utxo, F6-policy (`wsh(sortedmulti(…))`, the loaded key and another), F7-seedqr (the test
  phrase, and another phrase), F8-signmessage, F9-words (both phrases as text). Public test
  vectors only; no clock, no random, no signature: `sha256(frames)` over the canonical JSON is
  the corpus's identity (Krux `800974ca…2963`, SeedSigner `62147051…3d73`), printed in the
  summary with every id. `checks` records what the upstream's own code makes of each frame
  before any batch (Krux `PSBTSigner`, `parse_wallet`; SeedSigner `DecodeQR`, `PSBTParser`).
- `hypotheses.py` picks them per scan, in a fixed order, at most `--frames-per-state` (6): the
  kind of a scan is SeedSigner's view name (`ScanPSBTView`, `ScanSeedQRView`, …) or, for Krux
  whose scans look alike, the last row of the journey that names a purpose (PSBT, Message,
  Wallet Descriptor, Scan Address, QR Code). A passphrase scan is offered nothing. At a menu
  where a seed is entered (Krux's loader, SeedSigner's "Load a seed") it offers the two phrases
  as `mnemonic`. A candidate's `_why` is recorded on the edge (`"why": "F1-wpkh"`) and stripped
  before the command is sent; the report gets a table per frame.
- `explore.py --hypotheses [--frames FILE] [--frames-per-state N]`: the corpus is built once
  (into `--out/frames.json`, or the file named; an existing file is loaded, not rebuilt).
  `hp_job.sh` passes it for `krux:sign`, `krux:home`, `seedsigner:home`, `seedsigner:key` and
  `seedsigner:sign` when `WB08_HYPOTHESES=1` (`WB08_FRAMES_PER_STATE`), and for no other setup.
  `seedsigner:sign` and `krux:sign` are the free way to a sign flow: the root is the open
  transaction scan with the test key loaded (`mnemonic`, Done, Scan transaction; PRESS, PRESS,
  `mnemonic`, Go, Load Wallet, Sign, PSBT, Load from camera), so a PSBT for the key, "Review
  details" and the signed PSBT's QR are a few steps away whatever the keypad screens cost
  elsewhere; a setup takes its own `WB08_DEPTH_<WALLET>_<SETUP>`, `WB08_BUDGET_<WALLET>_<SETUP>`
  and `WB08_MAX_STATES_<WALLET>_<SETUP>` (the depth, the budget and the state cap can be one
  setup's). **Krux needs `krux:sign`:** its scans are one page (`QRCodeCapture.qr_capture_loop`,
  the same `screen`, `note` and `message` whether "Sign › PSBT" or the loader's "QR Code" opened
  it — only `oracle.symbol`/`state` name the caller, and those are not in the state key), so the
  explorer holds ONE scan state whatever the journey, offers it the frames of the kind its
  SHORTEST journey names, and from `krux:home` that is the loader's (seed frames): the third
  batch on the HP (2027-01-02, depth 6) recorded the six seed frames at that state and no PSBT
  review at all, although "Sign › PSBT › Load from camera" is five steps from the root.
- What the live upstreams showed on x280 (2027-01-02, the first evidence): **Krux** F1 → the
  review (`Inputs (1): ₿100 000 / Spend (1): ₿099 000 / Fee: ₿1 000 (1.1%)`), F2 → the same
  review with no word that no input is the wallet's (it fails only at signing: `cannot sign`),
  F3 and F5 → `Error: ValueError('invalid PSBT')`, F4-highfee → `Warning: High fees! 42.9% of the
  amount.` + `Proceed?`, F4-no-utxo → `Error: ValueError('Invalid PSBT: missing non_witness_utxo
  on a legacy input')`. **SeedSigner** F1 → `Review Transaction` › `Full Spend!`, F2 → `Select
  Signer` with the seed as `73c5da0a (?)`, and choosing it → `Seed Can't Sign` (refused before
  any review), F3 and F5 → `Unknown QR Type — QRCode is invalid or is a data format not yet
  supported.`, F4-no-utxo → `Transaction Problem — missing required data for one of its inputs`.
- Two facts of the oracles this brought out: (1) **the Krux oracle ran embit 0.8.0, not the
  pin's 0.8.1** (`vendor/embit`), so its live "Sign to QR code" ended on `Error: AttributeError(
  'InputScope' object has no attribute 'required_time_locktime')` where the pinned build signs —
  settled the same day: the oracle's process is given `PYTHONPATH=<work>/upstreams/krux/vendor/embit/src`
  (`hp_job.sh` through `explore.py --env`; "Running the Krux oracle" above has the evidence
  that nothing else changes); (2) the SeedSigner oracle's
  camera frame drew the code at the library's default 10 px a module, so a PSBT's code was
  wider than its 480×480 frame and lost its edges: fixed in `qr_image` (the largest whole module
  that fits), and `test_*_camera_reads_every_frame` now gates it.

## Tests

- `tools/test_oracle_hypotheses.py`: the hypothesis edges on a fake oracle with a scan, 10 tests
  in 16 s with the interpreter of the repository alone (measured 2027-01-02T05:45Z on x280,
  under load); it belongs in `tools_tests` of `tools/gate.sh` beside `tools/test_oracle_explore.py`
  (proposed on the pull request): `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/test_oracle_hypotheses.py`.
  Five more run when the environment names the upstreams (15 s more): the real corpus built
  twice gives the same sha256, the upstream's own code accepts F1 and rejects F3 (Krux
  `PSBTSigner`, SeedSigner `DecodeQR`/`PSBTParser`), the two corpora differ by `F7-compact`
  only, and each oracle's camera gives every frame back whole:

  ```
  SPECTE_KRUX_ROOT=<checkout> SPECTE_KRUX_PYTHON=<venv>/bin/python \
  SPECTE_SEEDSIGNER_ROOT=<checkout> SPECTE_SEEDSIGNER_PYTHON=<venv>/bin/python \
      PYTHONDONTWRITEBYTECODE=1 python tools/test_oracle_hypotheses.py -v
  ```

- `tools/test_oracle_console.py`: the console on a fake adapter, 18 tests in 0.07 s with
  the interpreter of the repository alone (measured 2027-01-02 on x280). It belongs in
  `tools_tests` of `tools/gate.sh` (the list is alphabetical; it would sit between
  `tools/test_obligations.py` and `tools/test_oracle_identity.py`):
  `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/test_oracle_console.py -v`.
- `tools/test_krux_oracle.py`: the real oracle on the real checkout, when the environment
  names it (9 tests, one oracle a process under `timeout 170`: 15.9 s at 04:08Z and 43 s
  at 03:56Z under more load, both on 2027-01-02 on x280); skipped otherwise, so
  it is NOT proposed for the gate's list — a lane runs it by hand:

  ```
  SPECTE_KRUX_ROOT=<checkout> SPECTE_KRUX_PYTHON=<venv>/bin/python \
      PYTHONDONTWRITEBYTECODE=1 xvfb-run -a .venv/bin/python tools/test_krux_oracle.py -v
  ```
  (or `env -u DISPLAY SDL_VIDEODRIVER=dummy` instead of `xvfb-run -a` where there is no X)

  It checks the six buttons against the story's recording, two runs for identical
  `screen` lines, that the story mode of `ref.py` still writes the file whose sha256
  was measured before the refactor, and that the storage of a run is its own: two oracles
  of one checkout at once, one with the disclaimer to acknowledge and one without, each
  shows its own first screen and keeps its own files (`SPECTE_KRUX_STORAGE`); the
  checkout's `simulator/sd` and `simulator/flash` are not touched; a private storage
  goes when its oracle exits; four oracles at once give the same protocol lines; and the
  settings written are the ones the device runs (`regtest` → the key menu says Testnet).
- `tools/test_seedsigner_oracle.py`: the SeedSigner oracle on the real checkout, when the
  environment names it (12 tests in 106 s under load, one oracle a process under `timeout 170`;
  measured 2027-01-02T06:31Z on x280); skipped otherwise, so it is NOT proposed for the gate's
  list either — a lane runs it by hand:

  ```
  SPECTE_SEEDSIGNER_ROOT=<checkout> SPECTE_SEEDSIGNER_PYTHON=<venv>/bin/python \
      PYTHONDONTWRITEBYTECODE=1 python tools/test_seedsigner_oracle.py -v
  ```

  No display is needed. It checks the first screen and a byte-identical second run, the ten
  landed stories of `p0.json` against the device's recording, a key loaded by `mnemonic` and its
  menu reached, that no letter of a typed passphrase is in any line of the protocol (the keyboard
  and its review), the endings (power off → exit 0; restart → exit 0; a forced death → `error`,
  `ok:false`, exit 1), thirteen refusals, a key loaded from the camera, and — with the frame
  corpus built by the oracle's own interpreter (`frames.py`) — that two transactions are two
  states on the overview: F1-wpkh's last line `fee`, F4-highfee's `fee (!)`, two state keys. Four
  unit tests run with the interpreter of the repository alone.
