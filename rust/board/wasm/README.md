# specte-wasm: the device application of the board, as a browser module

The very `Session` the desktop window and the loopback run on the host, and the firmware
runs on the STM32F469I-DISCO, built for `wasm32-unknown-unknown` behind wasm-bindgen. It is
not an instruction-level emulator: the device application itself (`specte-device::Session`,
the model, the wallet, the renderer) is compiled unchanged, and the board's seams are the
web's:

| the board | the browser | where |
|---|---|---|
| the LTDC panel, 480 by 800 | a framebuffer the page blits into a `<canvas>`, painted by `specte-render` | `Panel::show`, `Emulator::render` |
| the FT6206 touch controller | a reading (x, y, down) from a pointer event, through the firmware's own pointer and slide logic, as the window feeds the mouse | `Emulator::touch` |
| the SD card, a FAT volume | bytes the page keeps in IndexedDB; an empty card is formatted with the `fatfs` the card crate builds against | `MemBlocks`, `Emulator::insert_card` |
| the internal flash, sectors 2 to 4 (the keystore at rest) | 96 KiB of bytes the page keeps in localStorage, with NOR semantics: an erase fills `0xFF`, a program only clears bits | `RamSectors`, `open_flash` |
| the GM65 scanner | a frame from the page: the webcam (jsQR), a pasted line, an image file | `Emulator::scan` |
| the generator of the chip | `crypto.getRandomValues`; where there is no browser, a pool the host seeds | `JsRandom` |
| the clock | `Date.now()` | `JsClock` |

The wallet behind the model's `Crypto` seam is the real one (`specte-crypto` with
`specte-wallet`: BIP-39, BIP-32, BIP-85, descriptors, PSBT signing); the C of
`secp256k1-sys` is compiled for wasm by clang. `wallet = "recorded"` (`VectorCrypto`) is
there too, as on the loopback with `--wallet=recorded`.

The crate is a cdylib of its own in the board workspace on the **lib** of the device crate
(never an example: the examples pull their dev-dependencies into the build): console input,
a pointer interface, and the real wallet — the shape the owner chose for it on 2026-12-29
(D-79). No device crate is touched by it; everything device-side flows through the same
`Session`.

**⚠ Research build — absolutely not production ready, never for real funds.** This is an
emulator of a research firmware, for testing only; it is not safe to use other than for
testing. Treat every key it shows as a test key, on every network, main included. The flash
image (PIN-protected keystore) and the card live in the browser's localStorage and IndexedDB,
under keys namespaced to the page's address (#615: a sibling project page of the shared origin
reads and writes none of them) but readable by anything on that origin; the entropy of a
generated key is
`crypto.getRandomValues`: fine for a demo, not a claim of hardware-grade entropy. The packed
page (https://amperstrand.github.io/specte-rs/, deployed by `.github/workflows/pages.yml`)
shows this warning as a modal on every load and keeps a banner up (in the page's device mode the
banner is the strip over the device, with the same words); the source of the modal is
in `tools/wasm-emulator/web/template.html`.

## What it exports

`Emulator` (one instance is one board: the card and the flash the page keeps live in it, and
a device that starts over boots again with what they hold, as the board does):

| export | what |
|---|---|
| `new(network, wallet, flash, card, vars_json)` | boots a device: `network` one of main, test, signet, regtest; `wallet` `real` or `recorded`; `flash` the bytes of the keystore at rest — `None` is a chip that was never written, an image of another size is refused and nothing is erased; `card` the bytes of the card (`None`: the slot is empty; 512-byte blocks to 4 MiB); `vars_json` the model's variables over the defaults, as the setup of a story brings them |
| `with_frontend(frontend, …)` | the same, into the frontend `frontend` names: `specter` (as `new`), `seedsigner` — the SeedSigner frontend of the device (`specte-device/seedsigner`, behind the module's feature `seedsigner`) — or `krux` — the Krux frontend of the device (`specte-device/krux`, behind the module's feature `krux`, `docs/krux.md`); `tools/wasm-emulator/build.sh` builds the module with both by default. Each has no keystore and no card and persists nothing: a `flash`, a `card` or `vars_json` given for it is refused. A frontend of another name is refused, and a module built without a feature refuses its frontend with the device's own words (`SEEDSIGNER_NOT_BUILT`, `KRUX_NOT_BUILT`) |
| `size()` | the panel of this device, `[width, height]`: 480 by 800 for the Specter frontend, 240 by 240 for the SeedSigner one, 320 by 480 for the Krux one — `render`, `touch` and `screen_widgets` are in these pixels, and `!identity` says `"frontend"` and the two sizes |
| `flash_size()`, `card_max_bytes()` | the sizes `new` takes, so the page writes no number of its own |
| `opening()` | the first screen the console comes up on |
| `command(line)` | one line of the console, as the harness speaks it: a command object, a bare value of the legacy protocol, or `!status`, `!identity`, `!reset`, `!wipe`, `!fb` |
| `touch(x, y, down)` | one reading of the touch controller |
| `tap_text(label)` | a tap in the middle of the button of that text (the symbols and the whitespace of a caption do not part two captions of one name) |
| `scan(frame)` | a frame the scanner read |
| `poll()`, `render()` | the turn of the loop between events; the panel as RGBA, the size `size()` says, ready for an `ImageData` with no pass over the pixels in JS (the framebuffer the `!fb` line reads stays the ARGB8888 of the board) |
| `screen_widgets()`, `qr_payloads()` | the geometry of the screen that is up (buttons, keys, codes), and what the codes say |
| `flash_dump()`, `flash_dirty()`, `card_dump()`, `card_dirty()` | what the page persists, and whether it changed since it last saved |
| `insert_card(size_blocks)`, `remove_card()` | a card in the slot, formatted FAT, or out of it: the device boots again; on the SeedSigner and Krux frontends `insert_card` is refused and `remove_card` does nothing (they have no card) |
| `seed_entropy(bytes)`, `reboot()` | for a harness on a host: seed the pool, boot again (the browser never calls them) |
| `check_expectation(story, step, event, expect, response)` | what a screen event and the answer of a host request fail of one expectation of a story step: the twelve keys, read in Rust by `specte-expect` (the reader of the story test of the device crate), so no runner in JS holds a rule of a story or parses a PSBT; the failures, none for a pass |

Every call that drives the device answers an `OpResult`: the lines the device said, whether
the panel is to be drawn again, and whether the device started over (a `quit`, a `!reset`,
a `!wipe`), in which case the emulator booted it afresh. The commit the spec was compiled
from is parsed once for the process, not once a device; the figures of the wallet's timings
are kept for the life of the emulator (`TimedCrypto` takes them by `&'static`), a bounded
few hundred bytes a device.

## Build and test

`tools/wasm-emulator/` builds, drives and packs the module (`docs/development.md`, "Build
the browser module"):

```
tools/wasm-emulator/build.sh                      # the module, its two glues (with specte_wasm.d.ts) and the page's bundle
node tools/wasm-emulator/harness/smoke.ts         # ALL OK
node tools/wasm-emulator/harness/stories.ts       # every story of spec/stories on the module, judged by check_expectation
node tools/wasm-emulator/harness/expectations.ts  # the twelfth key compared on the module: ALL OK
python3 tools/wasm-emulator/pack_emulator.py      # one HTML file that opens from file://
```

The JS of the page and the harnesses is TypeScript, typed against the `specte_wasm.d.ts`
wasm-bindgen writes (`tsc --noEmit` under `strict`), bundled for the page by esbuild with jsQR
from npm; the harnesses are run by Node as they are (22.18 or later).

What the host needs beyond the pin: the target in the pinned toolchain (`rustup target add
wasm32-unknown-unknown --toolchain 1.100.1`; the pin is not changed for it), a clang with an
`llvm-ar` for the C of `secp256k1-sys`, and the `wasm-bindgen` CLI at the version the lock
resolved (`0.2.130` at the commit this was written), and Node 22.18 or later with npm for
the page's bundle. The build is `--locked`; the script honours `CARGO_TARGET_DIR`. `rust/board/tools/test_wasm_emulator.py` is the test of it.

## The one subtlety of a host

`crypto.getRandomValues` does not exist under node. The keystore's `open()` draws its device
secret on a fresh flash, so an unseeded harness sees `open()` fail and the device present the
locked screen. The crate exposes `seed_entropy` and `reboot` for that case: the harness seeds
a deterministic pool and boots again, so a run is the same run every time. The browser is
unaffected: it always has real randomness.

## What is not wired, and what to know

- **The Krux frontend** (the feature `krux`, `with_frontend('krux', …)`) is the device's
  third frontend as the loopback and the window run it (`docs/krux.md`): the panel of the
  Amigo (320×480), its touch and its three keys `PRESS`, `KEY1`, `KEY2`; the first press of a
  key wakes the keys, as on the device; it signs nothing and keeps nothing.
- **The SeedSigner frontend** (the feature `seedsigner`, `with_frontend('seedsigner', …)`)
  is the device's second frontend as the loopback and the window run it (`docs/seedsigner.md`):
  its keys come as `{"cmd":"button","value":"UP"}`, its camera frame closes the scan screen
  and nothing is done with it yet, no transaction is signed, and it keeps nothing — the
  browser's flash and card are the Specter device's and are not given to it.
- **Not in the browser module:** the Satochip smartcard slot, the USB wire transport (the
  console `{"cmd":"host"}` carrier is wired, so the USB stories pass), and the
  `--scanner=<host:port>` TCP source (the webcam, a paste or a file replace it).
- **Overlapping rectangles.** Two screens of the tree draw a button over another: the
  address of a wallet (`Settings` and `Close`, #584, whose fix is in course) and the menu of
  the master public keys (`Export multiple accounts` over `Back`, by 30 px). A tap by
  coordinates in the overlap can land on the other button, as a finger can on the panel; the
  stories click by name and are unaffected. (`screen_widgets()` gives the rectangles; the
  handover reported a third one on the settings screen that the tree no longer has.)
- **Panics trap.** The board profile builds with `panic = "abort"`: a trap in the module
  throws out of the call that made it; the page says "the device stopped answering — press
  Reset", and Reset boots a fresh module. No panic path was hit in the suite nor in
  interactive probing, but it is the honest failure mode.
- **The packed page is large** (the wasm as base64, the page's bundle with jsQR, and the
  stories): a deliverable that `pack_emulator.py` rebuilds from the tree, not a file of the
  tree.
