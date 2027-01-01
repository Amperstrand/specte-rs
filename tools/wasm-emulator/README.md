# The browser module and what drives it

`specte-wasm` (`rust/board/wasm`) is the device application of the board as a browser
module: the same `specte-device::Session` the window and the loopback run, built for
`wasm32-unknown-unknown` behind wasm-bindgen. Its README (`rust/board/wasm/README.md`) says
what it is and what it is not; this directory is what builds, drives and packs it. The JS of
it all is TypeScript, checked by `tsc --noEmit` under `strict` against the types wasm-bindgen
writes for the module (`specte_wasm.d.ts`), with every dependency pinned in `package-lock.json`.

| file | what it does |
|---|---|
| `build.sh` | `cargo build -p specte-wasm --target wasm32-unknown-unknown --release --locked`, then `wasm-bindgen` twice (`--target nodejs` for the harnesses, `--target no-modules` for the page), each with its `specte_wasm.d.ts`; then `npm ci`, `npm run check` (`tsc --noEmit`) and esbuild, which bundles the page and jsQR from npm into `build/wasm-emulator/web/app.bundle.js` |
| `src/module.ts` | the module's surface as wasm-bindgen typed it (`Module`), the wire events, `isModule` that refuses a file that is not the module |
| `src/device.ts` | the typed `Device`: command, touch, tap, scan, poll, the card and the flash; every answer (`OpResult`) is read and freed, a trap is said where it is thrown and thrown on; `free()` |
| `src/runner.ts` | replays one story on a device: the step as the line the device takes (as `line_for` of the Rust story test), the first screen a driven request opened on, the screen read once more on a failure — and judges nothing itself |
| `src/node.ts` | under node: the glue where the build put it (or `SPECTE_WASM_GLUE`), the root (or `SPECTE_ROOT`), the story files, a device for one story |
| `harness/smoke.ts` | boot, PIN setup, mnemonic recovery, the host protocol, the flash, the card, a render, a poll, the module reading one expectation: `ALL OK` or a list |
| `harness/stories.ts` | replays every story of `spec/stories/*.json` on the module: `N passed, M failed` |
| `harness/expectations.ts` | the proof, on the module, that the twelfth key is compared: the story that signs passes by its signatures and fails on another signature, on a placeholder, on a key nothing reads |
| `harness/trace.ts` | one story step by step, every screen and acknowledgement printed |
| `harness/seedsigner.ts` | the SeedSigner frontend on the module (`with_frontend('seedsigner')`): every story of `spec/seedsigner/stories/p0.json` and the export of the xpub of `p2.json`, pressed through the console (`{"cmd":"button","value":"UP"}`) and judged on the screen the module reports against `spec/seedsigner/recorded/` — the recordings of the device application on the host (`rust/board/tools/seedsigner_recorded.py` gathers them; docs/development.md): `N passed, M failed`; a module built without the feature `seedsigner` fails it at once |
| `web/app.ts`, `web/template.html` | the page: the panel as a canvas on a backing store as fine as the display (the module hands its pixels as RGBA, ready for an `ImageData`, no per-pixel pass in JS), persistence (flash in localStorage, card in IndexedDB; every key namespaced to the page's address, #615; the keys of the page before moved once), a console tab, a stories tab, a scan tab (the browser's own `BarcodeDetector` where it has one, jsQR from the bundle where it has not, a paste, a file), a storage tab. The stories tab lists the suite in collapsible groups with a filter, plays one story on a fresh device while a slim HUD under the panel carries its progress (the side panel steps aside for the panel, and `details` brings the step log back), and `play all` walks every story the filter leaves with a running count. **The device mode** (the header's ⤢ Device): the device alone on the screen — the Specter-DIY panel in its glass on the strip of its board with the RESET button and the power light; the SeedSigner panel in its case with the joystick and the three keys under it, as the Waveshare HAT lays them — sized to the stage by `fitDevice` from the frames of `FRAMES`, kept in the settings (the page comes up in it), left by the strip, by Esc and by the browser's own way out of fullscreen; the Fullscreen API, the orientation lock and the Screen Wake Lock are asked of the platform and nowhere assumed (an iPhone's Safari has no fullscreen for a page: there the mode fills the viewport, and the page installed as an app is the full screen). On a phone the page keeps to the safe areas, the SeedSigner joystick stands under its panel, the drawer is a sheet with a handle a finger drags down (62dvh tall: an eighth taller than before, inside the dynamic viewport), a finger presses a button on the touch-down, a press of a button vibrates where the device has an actuator, and the warning of the research build scrolls to its button where the screen is short. One handle on `window`, `specte` (`device` read live, `store`), for the console of a visitor and the live driver — the bundle is one IIFE, nothing else of the page is global |
| `pack_emulator.py` | the page's bundle, the glue, the wasm as base64 and every story, in one HTML file that opens from `file://`; beside it `manifest.webmanifest` (standalone, upright, saying what it is: a research build never for real funds) and the icons it names — 192 and 512 pixels, and a 512 that bleeds to its edges for a launcher that masks its icons — and an iPhone's `apple-touch-icon.png`, each a PNG the packer draws from the geometry of the favicon in pure Python; `--check` says whether what is beside a page is the packer's; and the page says where it is from — `built from <repository>@<commit> on <time> (run <n>)`, the commit and the run as links, read from the environment of the workflow that packed it (`GITHUB_SHA`, `GITHUB_REPOSITORY`, `GITHUB_SERVER_URL`, `GITHUB_RUN_ID`), `an unknown commit` on a workstation — in the fine print of the warning and in the Help tab |
| `?frontend=krux` | the Krux frontend of the device on the page (since 2027-01-01, `docs/krux.md`): the header's control and the address boot it, the panel is 320×480 with its three keys `PRESS`, `KEY1` and `KEY2` beside it, the first press of a key wakes the keys as on the device, and nothing is kept in the browser (the Specter stories are not played on it) |
| `test_pack_emulator.py` | the source marker: the line the packer makes of the environment of the run, and the page it packs saying it in both places, from stand-ins for the build (`python3 tools/wasm-emulator/test_pack_emulator.py -v`: the tree and the interpreter) |
| `verify_browser.py`, `verify_stories_browser.py` | the packed page in a headless chromium (playwright), served over http from its directory as Pages serves it: the interactive path, and N stories of the suite in the page's own player; `verify_browser.py` ends with the SeedSigner leg: `?frontend=seedsigner` boots the Home screen, the keyboard and the page's buttons move the joystick, a tap on "Settings" opens the Settings menu, nothing is stored, and the header's control brings the Specter frontend back — and with the device mode legs: on a phone (390 by 844, touch) the Specter-DIY device in its frame and the SeedSigner in its case, tapped by touch, the tools as a sheet, kept across a reload, left by the strip; on a wide page the panel where it stood; the manifest read back through the DevTools protocol (its parse errors and the browser's installability errors, printed). A story that starts closes the side panel for the panel's sake, so the driver opens it again between stories, the way a visitor does |
| `package.json`, `package-lock.json`, `tsconfig.json` | the pinned dependencies (jsqr, for the page; typescript, esbuild and `@types/node`, for the build), and the strict check |
| `verify_live.py` | the page as a visitor meets it, deployed or packed: the warning and the page inert behind it, a PIN by taps, the console protocol, persistence, the Storage tab, an induced crash and Reset, the webcam through chromium's fake camera, the player, the device mode on a phone and the manifest with its icons served beside the page, Firefox and WebKit where they are installed — or one engine's leg alone, `--engine=firefox` or `--engine=webkit`, with no chromium (#627); the keys namespaced to the page's address, the keys of the page before moved once, another tab's change said (#615) — `ok` or `FAIL` a line; it reads the page's handle, `window.specte` (`docs/research/experiments/2026-12-30-browser-module-live.md`) |
| `webkit_on_hp.sh` | the WebKit leg of `verify_live.py` where a workstation cannot run it — playwright's WebKit needs system libraries a root action installs — in a disposable job VM on the HP (the session host's factory, `kali-live-headless` `tools/ci-jobvm.sh shell`): the script builds, once, a layer on the factory's core image with pip and the packages Playwright's `install-deps webkit` names for Debian 13, in a store of its own; boots one VM of it with an allowlist of the run's own (the page and Playwright's download hosts); in it, as the VM user, installs playwright and WebKit and runs `verify_live.py URL --engine=webkit`; brings the `ok`/`FAIL` lines and the timings back, and exits with the leg's status. The host and its facts are given by the operator (`--hp`, `--dir`, `--klh`, `--enter`); nothing else on the host is touched (#627; the measurements: `docs/research/experiments/2026-12-30-browser-module-live.md`, section 8) |

**The storage is the page's own, and two tabs say what they do.** A project page shares its origin
with every other project page of the account, and localStorage and IndexedDB know no page: so every
key of this page carries the directory of its address (`specte:<the page's directory>flash`, the
settings beside it, the database `specte-emu:<the page's directory>`), and a sibling page reads and
writes none of it (#615). The keys the page used before (`specte.flash`, `specte.settings`, the
database `specte-emu`) are read once at boot, moved, and removed — a visitor's device follows. The
origin is still shared, and anything that runs on it can still read the image: the warning says so.
Two tabs of this page write the same image; when another tab changes it, a tab keeps the device it
shows, says so in the console and in a notice, and lets the visitor decide — reload (the other tab's
image) or keep this tab (whose next save replaces that image). Nothing is replaced under a visitor
without a word.

**Research build, not a wallet: for testing only, never for real funds.** The page is deployed
by `.github/workflows/pages.yml` to https://amperstrand.github.io/specte-rs/ when the module's
harnesses pass on the runner (the smoke test, the proof of the reader, and every story with
nothing left unread); a modal on every load and a banner say what it is. The page can be
installed as an app (a browser's install prompt, an iPhone's Share → Add to Home Screen): it
opens with no bar of the browser around it and nothing else changes — the manifest says what it
is, the deploy checks it, the modal is on every load of the app as of the page, and nothing is
installed beyond the page itself: no copy of the firmware, nothing offline.

**The expectations are read in Rust, once.** The twelve keys a story step can carry
(`buttons`, `buttons_exact`, `message`, `note`, `note_prefix`, `response`,
`response_psbt_sigs_like`, `response_regex`, `screen`, `title`, `title_contains`,
`title_prefix`) are read by `rust/board/expect` (`specte-expect`), the reader the story test of
the device crate uses; the module exports it as `check_expectation(story, step, event, expect,
response)`, and the runner hands it the screen and the answer. Nothing in TypeScript holds a
rule of a story, and nothing in JS parses a PSBT: the twelfth key compares the partial
signatures of two PSBTs through `bitcoin`, the crate the wallet signs with, as the Python
harness compares them through embit (`keywords.py::_psbt_signatures`) — never byte for byte,
since the story's vector carries the signature alone where the device answers the witness UTXO
with it. An expectation nothing reads is a failure of the step, in the module as in the Rust
runner. (The model's own replay, `rust/model/tests/stories.rs`, reads its `Snapshot` with its
own copy of the keys: the third reader, out of this module's way.)

Paths are the tree's: the harnesses resolve the root and the glue from their own place, and
the environment names another (`SPECTE_ROOT`, `SPECTE_WASM_GLUE`). Node runs the harnesses as
the TypeScript they are (22.18 or later; nothing is built for node), and only the page is
bundled. Nothing here is the gate's judge; `rust/board/tools/test_wasm_emulator.py` is the test
of this directory.

The story runner follows the project's own rules, as the Python harness drives a device: a
step that only looks at the screen sends nothing; a click is spoken by the label of the story
(the model resolves the caption); a driven host request (`confirm`) is judged by the first
screen it opened on; on a failed expectation the screen is read once more with
`{"cmd":"screen"}`.
