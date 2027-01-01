# Architecture: what is built, and how the parts meet

Where each thing lives at `main` `2dafb20` (2026-12-14), read from the manifests and the
sources of the tree. The method that produced it is `docs/framework.md`; what "the same
device" means is `docs/parity.md`; how it is proven is `docs/verification.md`.

## The shape

```
                   spec/   states, transitions, menus, templates, host commands, stories
                     |    tools/compile_spec.py
                     v
           rust/model   specte-model: the interpreter of the spec, the view model (no_std)
                     |    seams: Crypto | Storage | KeyStore | Smartcard | Clock | RandomBytes
      +---------------+---------------------+-----------------------+
      |               |                     |                       |
 rust/crypto     rust/wallet          rust/qr-encode          rust/smartcard
 RealCrypto      BIP-39/32 keys,      the three code forms    the data format of the
 behind Crypto   descriptors,         of the legacy, and      legacy applet, a keystore,
                 PSBT signing         their decoder           a virtual card
                     |
       rust/board/device   specte-device: Session, one engine for a touch, a console
        |                 line and the tick of the clock
        |                    |                        |
 firmware (specte-board)  examples/window.rs     examples/loopback.rs
 the STM32F469I-DISCO     the desktop window      the device that is all console
        \____________________ | ____________________/
                             v
          rust/board/render   specte-render: embedded-graphics, pixels the caller owns
                             ^
          rust/board/card    specte-card: a FAT volume over a block device
```

Two cargo workspaces, because they build for two targets:

- `rust/` is built for the host: `model`, `wallet`, `wallet-vectors`, `crypto`,
  `qr-encode`, `smartcard`, `satochip` (`sim` was deleted in #381, D16).
- `rust/board/` is built for `thumbv7em-none-eabihf` by default: `card`, `device`,
  `expect` (the reader of the expectations of a story step, `no_std`, for the tests and the
  module alone), `render`, `firmware`, and `wasm`, which is built for `wasm32-unknown-unknown` (the device
  application as a browser module; a crate of its own on the lib of the device crate, with
  the real wallet — the entropy is the browser's, or a pool a host seeds where there is no
  browser). The crates that touch no hardware also build for the host, where their tests run
  (`cargo host-test`). Its toolchain
  is pinned (`rust-toolchain.toml`, 1.100.1); `rust/board/.cargo/config.toml` defines the
  aliases `host-test` and `host-run`.

## The spec is the source

`spec/` holds the behaviour of the legacy device as data: `screens.json` (23 layout
templates), `menus.json` (22 menus), `flows/*.json` (114 states, 335 transitions, 18 host
commands), `theme.json`, and the stories under `stories/` (170: what a user does, step by
step, with what the device must show). `tools/compile_spec.py` makes
`rust/model/spec.json` of it. The firmware does not embed the whole of it: it embeds the
part it reads at boot (`rust/model/src/device_spec.rs`: stripped of stories, `source` notes,
`$comment` fields, and whitespace; measured at 141,651 bytes against 672,978 when added in
#239, `rust/board/README.md`, "Build and test").

Generated files are regenerated, never edited: `rust/model/spec.json`, `tests/robot/`,
`spec/stories/recorded*.json`, `spec/legacy-map.json`, `port/map.json`, `port/rendered.json`,
`port/obligations.json`, `docs/coordination/OBLIGATIONS.md`.

## One model, behind seams

`specte-model` (`rust/model`) is the interpreter of the spec: it holds the state, the
menus, the wallets of the session, and it answers the commands of the host (`host.rs`). It
draws nothing and calls no hardware: everything that differs between a board, a desktop
and a test is a trait it is given.

| seam | file | what stands behind it |
|---|---|---|
| `Crypto` | `rust/model/src/crypto.rs` | `VectorCrypto`: the recorded answers of the spec (the stand-in); `RealCrypto` of `rust/crypto`: the real wallet, with its key on the device or on a Satochip (`RemoteKey`) |
| `Storage` | `rust/model/src/storage.rs` | `AbsentCard`; a card of `specte-card`: a FAT volume over a block device |
| `Smartcard` | `rust/model/src/smartcard.rs` | `CardKeystore` of `rust/smartcard`; no host boots with it today |
| `KeyStore` | `rust/model/src/keystore.rs` | the keystore at rest: the PIN, its count of attempts and the keys of the internal flash. Read before the first screen (`Model::with_keystore`); behind it `FlashKeyStore` over a `Storage` on the loopback started with `--flash=<image>` (#384, slice S5: the FAT volume of the board's sectors 2 to 4, in a file), `AbsentKeyStore` where the loopback has no image, and `MemoryKeyStore` in the tests; a key saved from the screens is written, listed, loaded and deleted through it since #391 (`ba51bb2`, slice S7: `Model::keystore_step`, `Model::wallet_before`); the firmware is S6 |
| `Clock` | `rust/model/src/lib.rs` | the wall clock, or one a line steps (`--clock=step`) |
| `RandomBytes` | `rust/model/src/keypad.rs` | random bytes for the shuffled PIN keypad; in the firmware the generator of the chip, with the boot clock as the fallback |
| `Entropy` | `rust/crypto/src/lib.rs` | what the wallet takes for a new key: `HostEntropy` (`/dev/urandom`) in the examples of the host, the generator of the chip in the firmware |

A stand-in says so: a loopback on the recorded answers has `"crypto": "recorded"` in its
`!identity`.

## The wallet, the codes, the card

- **`specte-wallet`** (`rust/wallet`): one BIP-39 key from words or entropy, BIP-32
  derivation, descriptors through `miniscript`, the six script forms the legacy knows, the
  review of a PSBT, its signature, finalization and extraction. One validated reading of an
  input of a PSBT serves both the review and the signing (`psbt::spent`; #277, #290), held
  to 143 rows of adversarial PSBTs. BIP-85 is of the tree (`bip85.rs`, #171). It builds
  without an operating system.
- **`specte-crypto`** (`rust/crypto`): `RealCrypto` behind the `Crypto` seam. Every command
  the legacy answers with a line, it answers with the line of the legacy; what it refuses,
  it refuses with `error: ` and the message of the legacy's exception. The commands:
  `fingerprint`, `xpub`, `getrandom`, `listwallets`, `signmessage`, `slip77`, `sign`.
- **`specte-qr-encode`** (`rust/qr-encode`): the three code forms of the legacy, encoders
  and decoders alike: `Base64Encoder`, `LegacyBcurEncoder` (Legacy BC-UR),
  `CryptoPsbtEncoder`; a code in parts is read a frame at a time, held against
  `DecoderLimits` before anything is kept or made for it (#312: defaults of 256 parts,
  512 KiB per frame, 1 MiB total input, 256 KiB decoded payload, and 1,024 fountain frames;
  the camera host in `rust/model/src/qrhost.rs` caps one frame at 4,000 bytes, 256 parts,
  1,024 frames, and 1 MiB total). An animated code changes every `DEFAULT_RATE_MS` = 500 ms,
  as the legacy draws it (`Session::refresh`, #315).
- **`specte-card`** (`rust/board/card`): `fatfs` (`rafalh/rust-fatfs`, pinned by commit)
  over a `BlockDevice`. On the host the device is a file image (`FileBlocks`); in the
  firmware it is the slot of the board (`rust/board/firmware/src/slot.rs`: SDMMC in four
  bits, a card asked for at 400 kHz and read at 24 MHz). What the device writes is what the
  legacy writes, judged by the DOS tools (`mtools`, `fsck.fat`), never by the code that
  wrote it.
- **`specte-smartcard`** (`rust/smartcard`): the data format of the legacy applet
  (`data.rs`: `GET_SECRET` and `SET_SECRET`, AES-256-CBC with HMAC-SHA256), the APDU
  transport (`CardTransport`), the secure channel, `MemoryCardClient` and `CardKeystore`.
  It is built and tested, and behind no device: a user reaches none of it
  (`DIV.smartcard-keystore-not-legacy`, #137).
- **`specte-satochip`** (`rust/satochip`): the Satochip applet of a JavaCard, the key on a
  card (`docs/satochip.md`). The secure channel, the commands the wallet needs, `SatochipKey`
  behind `RemoteKey` of `specte-crypto`, T=1 over a line of characters (`iso7816.rs`) for
  the reader the firmware has (`rust/board/firmware/src/scard.rs`: on the board of a bench
  unit its line spoke to the card, and the journeys ran),
  a mock of the applet, and the tool of a host. On the loopback it is reached through a
  socket, with the tool as the relay to a reader or a simulator.

## Three frontends, one session

Since 2026-12-31 the session engine runs more than one frontend. `App`
(`session/app.rs`) is the one behind `Session`: `App::Specter(Model)`, the spec
interpreter, `App::SeedSigner(RefCell<Ui>)`, the SeedSigner frontend
(`rust/board/seedsigner`, behind the feature `seedsigner`), and, since 2027-01-01,
`App::Krux(RefCell<Ui>)`, the Krux frontend (`rust/board/krux`, behind the feature
`krux`). All are asked the same things — the snapshot of the screen, the widgets to
draw, what a key, a tap, a scan or a console line does — and all answer with the same
`Snapshot` and `ScreenWidgets`, so the renderer, the hit-testing, the screen event of the
console and `specte-expect` are each written once. The frontend is chosen by the build (the
feature) and by the simulator (`--frontend`); `Frontend` names it and `display_of` says
which panel it is made for (240×240, 480×800 or 320×480).

Each frontend keeps its own what and borrows the how: its views and
navigation rules are its own (`view.rs`, `nav.rs`), its colours and metrics are
its own (`theme.rs`), and its secrets, derivations and word list are the
model's (`TextEntry`, `wordlist`, the `Crypto` seam) — there is one text entry,
one BIP-39 matcher, one signing and deriving code, under all the faces. Each face
refuses what the other takes: the Specter session refuses the joystick's keys by
name, the SeedSigner session refuses a PIN, text and every request of a host, and so does
the Krux session, which takes no card either.
`docs/seedsigner.md` and `docs/krux.md` say what each frontend mirrors and how it is
compared; a fourth frontend is written the same way, over the same engine (KRUX-MODE-08,
`docs/krux-campaign.md`).

## One session engine

`specte-device` (`rust/board/device`) is what the devices share. `Session`
(`session.rs`) holds the model, the screen last shown and the sequence number, and takes
three kinds of input: a touch (`touch`, `slide`), a console line (`command`), and the
passing of time (`tick`, `refresh`). It answers with events on its output: the screen it
led to, its acknowledgement, the answer of a host. It knows no board and no
toolkit: what the device has is the `Board` trait. One part of it talks to something
outside, the glue of the scanner (`gm65.rs`, since 2026-12-14): it is written over the
`embedded-io-async` traits and `gm65-scanner` and is given its UART by the one who calls
it, so that the firmware gives it USART6 and a test gives it the virtual module of the
crate. It brings the crate and `embedded-io-async` into the dependencies of
`specte-device`; `sim` is a dev-dependency of it alone, and the firmware never gets it.

A tap is made on the screen the finger went down on (#515): a screen that comes up under a
resting finger, a request of the host for one, is not confirmed by the finger's lifting, and
a page that moves under it ends its tap. A press counts on a screen only once a reading found
the panel empty of fingers since the screen came up: the device does not read the finger while
it answers on the console and draws the panel (about 200 to 260 ms on the board), so a finger
that is down at the first reading after a request's screen came up may have gone down before
the panel showed it, and is taken as one that did (`Session::finger_unread`). Under a
request of the host, a press counts only once the screen has been up for 400 ms, counted
from the first reading of the panel after it came up (`Session::SETTLE_NS`): the host
chooses when its request comes, and a tap the person began on the screen before can land one
poll after the draw; a press inside that time is no press on the screen, and outside a
request nothing waits (#535). The Confirm button of the screens that sign (`tx.confirm`,
`prompt.signmessage`) is pressed by holding it: a press on it begins a hold, and the press
is made on the first reading, after a count of a second on the clock of the model
(`Session::HOLD_NS`), that finds the finger still on the button of the screen it went down
on, after what the reading did to the page: a slide of the finger that moves the page ends
the hold on that reading as on any other. A lift before the count confirms nothing and
refuses nothing, and the button reads
"hold to confirm" until the screen is shown again; a finger that leaves the button, a page
that moves under it or a screen that comes up under it ends the hold the same way. The
panel alone shows the hold: ten blocks across the top of the screen, under the bar of the
network, that light one by one in the colour of the button's text (`ScreenWidgets::hold`,
drawn by `specte-render`; not on the button, where the finger holding it would hide them,
#540; bright on the background and 12 px tall, as the camera of the bench can count them,
`rust/board/README.md`, "What the camera of the bench reads"), handed to the panel on its
own while the finger
is down (`Session::take_bar`, `specte_render::bar`), because a whole screen costs about
200 ms on the board and the hold is judged on every reading. The console's `click` stays a
tap, as Cancel is. The legacy takes the lift as a tap on the widget under the finger on the
screen that is up, and confirms on a tap at once; the difference is a divergence the owner
accepted on 2026-12-20 (`DIV.tap-on-the-screen-it-went-down-on`,
`DIV.settle-time-under-a-request`, `DIV.hold-to-confirm` of
`docs/coordination/OBLIGATIONS.md`, #515; measured in
`docs/research/experiments/2026-12-20-gesture-across-screens/`). What the rules do not
cover is the person's: nothing measures how long a screen was read before it was confirmed,
and a hold asks that the press is one on the screen that is up, not that it was read
(`INV.a-request-s-screen-is-seen-before-a-press-counts`). None of it ran on the board.

One request at a time, whichever host brought it: while a request waits for the user, a
request of another host is not begun (`Model::host_begin`), the screen of the first stays,
and the host that asked is answered `error: Device is busy`. The legacy loads the request of
a second host over the waiting one and never answers the first; that is a divergence the
owner accepted on 2026-12-20 (`DIV.one-request-at-a-time`, #532).

Three devices are built on it, and none keeps a rule of its own:

| device | where | its hardware | its host |
|---|---|---|---|
| the firmware | `rust/board/firmware` (`specte-board`) | the panel, the touch controller, the slot of the card, the GM65 scanner, the generator of the chip, the CRC unit | the console of the ST-LINK serial port (USART3) |
| the desktop window | `rust/board/device/examples/window.rs` | a window of minifb, 480 by 800, the mouse for a finger | the keyboard and the mouse; `--dump` writes the frames |
| the loopback | `rust/board/device/examples/loopback.rs` | none: entropy from `/dev/urandom`, the wall clock or one a line steps, a card that is an image in a file (`--sd`), an internal flash image (`--flash`), a scanner socket (`--scanner`), and a USB wire socket (`--usb`) | its standard input and output, a line at a time |
| the browser module | `rust/board/wasm` (`specte-wasm`), a cdylib for `wasm32-unknown-unknown` | none of the board's: a framebuffer the page blits into a canvas, the pointer of the page as a reading (x, y, down), a card of bytes in IndexedDB and an internal flash of bytes in localStorage (NOR semantics: an erase fills `0xFF`, a program only clears bits), frames from a webcam or a paste for the scanner, `crypto.getRandomValues` for the entropy and `Date.now()` for the clock | the calls of the page (`tools/wasm-emulator/web/`): a console line, a touch, a frame, a poll; the node harnesses (`tools/wasm-emulator/harness/`) drive the same module |

The loopback and the window have the real wallet by default (`--wallet=recorded` for the
stand-in). **The firmware too, since 2026-12-13** (the owner's decision, #50 `7680190870`):
the real wallet is its default feature `wallet` (`--no-default-features` for the recorded
answers), and the generator of the chip is wired whatever the features.

One more executor stands beside them: the legacy simulator, the real MicroPython firmware
of specter-diy under instrumentation, which is the oracle. The gate's three executors are
the spec model, the legacy simulator and the loopback. The first Rust executor, the Slint
simulator `rust/sim` (`rust_sim`), left the harness on 2026-12-13 and the tree with its
deletion (D16).

## The firmware and the board

The board is the STM32F469I-DISCO. The firmware (`rust/board/firmware/src/main.rs`, with
embassy) uses it so (`rust/board/README.md`, "The board, as the firmware uses it"):

- **Panel**: NT35510, 480 by 800, ARGB8888, in the SDRAM from `0xC0000000`; the heap is the
  SDRAM behind the panel. `!fb` sends what the display controller scans out, read from its
  registers (`specte_device::frame`).
- **Touch**: FT6X06 on I2C1; a touch is a `{"event":"pointer",..}` on the console.
- **Console**: USART3, PB10 and PB11, 115200 8N1, the ST-LINK virtual COM port.
- **Random**: the generator of the chip for the keys the device makes and for the order of
  the digits of the PIN keypad. A fill is whole or not at all; a generator that gives no
  word in 50 ms, an error, or zeroes for a key is refused, and the device stays up to say
  so.
- **Image**: the CRC unit of the chip reads the image it is part of at boot
  (`image.rs`), checked against a software model first; `!identity` then says the bytes and
  the CRC of the image it runs, and whether the unit agreed (`image_unit`).
- **Scanner**: a GM65 on USART6 (PG14 sends, PG9 receives, 115200 8N1) through
  `gm65-scanner`, the crate of the organization for the module (`gm65.rs`), at the commit
  the workspace names. The glue is cut in two (`device/src/gm65.rs`): `specte_device::gm65`
  is the half that knows no board, the ladder of the bauds over any async UART, the start
  of scanning and each read told as a frame, a code too long or an error of the UART; the
  firmware keeps the UART of the HAL, the waits and the channel. The ladder finds the
  module in a task of its own, so that a board without the rig boots as it did, and reads
  from then on without end. The glue is tested on the host against the virtual module of
  the crate (`device/tests/gm65_glue.rs`). What becomes of a frame is the device's and is
  tested on the host too (`specte_device::scanner`): the session gets it where a scan is
  open, as it gets the frame of the `qr` line. Nothing of it has run on a board: the rig
  is #57.
- **Not in the firmware**: a USB device driver. A code reaches the session by the scanner
  where it reads, and by the `qr` line of the console. The wire of the legacy is on the
  loopback only (`examples/loopback/usb.rs`), and it is the pattern for the driver: it brings
  a request in as a request of the host and nothing else, with no confirm label to give
  (`docs/capabilities.md`, "The USB device driver of the firmware").

The wallet firmware links only with the small tables of the crypto stack and at
`opt-level = "s"`, the profile of the board: 2 MiB of flash is the limit
(`rust/board/README.md`, "Build and test", has the table of the sizes).

## The console line

The rules are in the module docs of `specte_device::session` and in `rust/board/README.md`,
"The console line". In short:

| a line | what it does |
|---|---|
| `{"cmd":"click","text":"<button>"}` | a tap on a button |
| `{"cmd":"pin","value":"1234"}`, `{"cmd":"type","value":".."}`, `{"cmd":"digits",..}`, `{"cmd":"mnemonic","value":".. words .."}`, `{"cmd":"key",..}` | what a user types; `mnemonic` gives the device its key from words |
| `{"cmd":"slide","rows":N}` | a slide of the finger over a review longer than a screen |
| `{"cmd":"host","request":"..","confirm":..}` | a request of the host (`fingerprint`, `xpub`, `sign ..`, `signmessage`, `listwallets`, `addwallet`, ..) |
| `{"cmd":"qr","frame":".."}` (or `"scan"`) | one frame the scanner read; a code in parts is read a frame at a time |
| `{"cmd":"screen"}` | the screen as it is, as a snapshot |
| `{"cmd":"tick","ms":N}` | steps a clock that stands still (`--clock=step`) |
| `{"cmd":"card","apdu":"00 A4 .."}` (or `"reset":true`, or `"present":true`) | the card in the slot to a host: the line of the bench, in an image with `card-relay` (`rust/board/README.md`, "The console line") |
| `!status`, `!identity` | what the device has (a card or not) and what it is (wallet, entropy, storage, clock) |
| `!fb` | the pixels of the panel |
| `!reset`, `!wipe` | the device starts over, as `quit` does, and `!wipe` says `wiping` as the legacy board does. On the loopback with `--flash` (slice S6-a, #338) `!wipe` asks the keystore to erase its medium before the reset (`Model::wipe_keystore`): the internal flash image is left erased, as a chip never written, and the start after asks for a PIN to be chosen; a wipe from the screens erases the sectors under the keystore files too, and leaves an empty volume. On the board the firmware keeps no keystore at rest, so there is nothing to erase yet (slices S6-b and S6-c). What the card keeps (since #345/#374: the wallets and the label) it leaves, as the legacy's wipe leaves the files of its card |

A command answers with the screen it led to (`{"event":"screen",..}`) and then
`{"event":"ack","cmd":..,"ok":true}`; one the model refuses answers with the
acknowledgement alone, `ok` false and the reason in `error`.

## The tools around it

The Python of the tree drives these devices and judges them: `tools/run_stories.py` (the
story suites on a target), `rust/board/tools/loopback_console.py` (serves a loopback to it
as a console), `rust/board/tools/loopback_shadow.py` (every story on several loopbacks at
once), `rust/board/tools/journey.py` (the journeys: what a user does, judged from the
host), `rust/board/tools/build_image.py` (the reproducible image of the firmware).
`docs/development.md` says how to run them.
