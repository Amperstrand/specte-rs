# The browser module and what drives it

`specte-wasm` (`rust/board/wasm`) is the device application of the board as a browser
module: the same `specte-device::Session` the window and the loopback run, built for
`wasm32-unknown-unknown` behind wasm-bindgen. Its README (`rust/board/wasm/README.md`) says
what it is and what it is not; this directory is what builds, drives and packs it.

| file | what it does |
|---|---|
| `build.sh` | `cargo build -p specte-wasm --target wasm32-unknown-unknown --release --locked`, then `wasm-bindgen` twice: `--target nodejs` (the harnesses) and `--target no-modules` (the page), into `build/wasm-emulator/` |
| `harness/smoke.js` | boot, PIN setup, mnemonic recovery, the host protocol, the flash, the card, a render, a poll: `ALL OK` or a list |
| `harness/stories.js` | replays every story of `spec/stories/*.json` on the module with the expectation rules of the harness (`python/specter_harness/expectations.py`, ported): `N passed, M failed` |
| `harness/trace.js` | one story step by step, every screen and acknowledgement printed |
| `web/app.js`, `web/template.html` | the page: the panel as a canvas, persistence (flash in localStorage, card in IndexedDB), a console tab, a stories tab, a scan tab (jsQR, a paste, a file), a storage tab |
| `pack_emulator.py` | the page, the glue, the wasm as base64, jsQR 1.4.0 (pinned by its sha256) and every story, in one HTML file that opens from `file://` |
| `verify_browser.py`, `verify_stories_browser.py` | the packed page in a headless chromium (playwright): the interactive path, and N stories of the suite in the page's own player |
| `verify_live.py` | the page as a visitor meets it, deployed or packed: the warning and the page inert behind it, a PIN by taps, the console protocol, persistence, the Storage tab, an induced crash and Reset, the webcam through chromium's fake camera, the player, a phone, Firefox — `ok` or `FAIL` a line (`docs/research/experiments/2026-12-30-browser-module-live.md`) |

**Research build, not a wallet: for testing only, never for real funds.** The page is deployed
by `.github/workflows/pages.yml` to https://amperstrand.github.io/specte-rs/ when the module's
harnesses pass on the runner (the smoke test and every story); a modal on every load and a
banner say what it is.

Paths are the tree's: the harnesses resolve the root and the glue from their own place, and
the environment names another (`SPECTE_ROOT`, `SPECTE_WASM_GLUE`). Nothing here is the
gate's judge; `rust/board/tools/test_wasm_emulator.py` is the test of this directory.

The two story runners (the page's and the node harness's) follow the project's own rules:
click labels expand through `symbol_aliases` before a named click (`{"cmd":"click","text":…}`),
never a coordinate tap; a driven host request (`confirm`) is judged by the first screen it
opened on; on an expect failure the screen is read once more with `{"cmd":"screen"}`;
`checkExpectation` ports `expectations.py::check_expectation` (normalize_label, the symbol
aliases, note-in-labels, `note_prefix`, buttons subset or exact, response, response_regex).
They read eleven of the twelve keys the Rust runner does (`rust/board/device/tests/stories.rs`);
the twelfth, `response_psbt_sigs_like` (the partial signatures of a signed PSBT), is counted
as **not read** and said in the result — never passed in silence — until the typed runner
compares it with `@scure/btc-signer` (the owner's direction of 2026-12-30: TypeScript and the
scure libraries for anything that touches signing or cryptography in JS; one typed
expectations module for both runners instead of two copies).
