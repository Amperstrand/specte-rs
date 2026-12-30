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

**Research build, not a wallet: for testing only, never for real funds.** The page is deployed
by `.github/workflows/pages.yml` to https://amperstrand.github.io/specte-rs/ when the module's
harnesses pass on the runner (the smoke test and every story); a modal on every load and a
banner say what it is.

Paths are the tree's: the harnesses resolve the root and the glue from their own place, and
the environment names another (`SPECTE_ROOT`, `SPECTE_WASM_GLUE`). Nothing here is the
gate's judge; `rust/board/tools/test_wasm_emulator.py` is the test of this directory.

The page's story runner is a port of the project's own rules, line by line: click labels
expand through `symbol_aliases` before a named click (`{"cmd":"click","text":…}`), never a
coordinate tap; a driven host request (`confirm`) is judged by the first screen it opened
on; on an expect failure the screen is read once more with `{"cmd":"screen"}`;
`checkExpectation` is `expectations.py::check_expectation` (normalize_label, the symbol
aliases, note-in-labels, buttons subset or exact, response, response_regex).
