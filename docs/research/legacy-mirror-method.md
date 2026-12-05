# Legacy-mirror method: keeping behaviour while rewriting specter-diy in Rust

Research notes for specte-rs, collected 2026-12-05. Scope of this file: test
methodology for a rewrite whose acceptance bar is behavioural parity. Every link
below was fetched and read; claims that are estimates or inferences are marked
as such.

Acceptance bar (from the brief): a user must not be able to tell the old and the
new firmware apart: pixel-close UI, identical screen flows, identical
host-protocol responses. That is three different kinds of observable, and they
need three different oracles:

| Layer | Observable | Where it is visible today |
|---|---|---|
| Logic | keys, signatures, addresses | unit tests + host protocol replies |
| Host protocol | request bytes in, response bytes out | TCP 8789 (simulator), USB device port (board) |
| UI flow | sequence of screens, value that dismisses each screen | TCP 8787 (simulator only) |
| Pixels | framebuffer content | SDL surface (simulator), LTDC framebuffer (board) |

---

## 1. What exists

### 1.1 Characterization / golden-master / approval testing

- Wikipedia defines a characterization test (also known as Golden Master Testing)
  as "a means to describe (characterize) the actual behavior of an existing
  piece of software, and therefore protect existing behavior of legacy code
  against unintended changes via automated testing". It also records the key
  limitation: they "do not verify the correct behavior of the code ... Instead
  they verify the behavior that was observed when they were written"
  ([Characterization test](https://en.wikipedia.org/wiki/Characterization_test)).
- ApprovalTests: "Approval tests simplify this by taking a snapshot of the
  results, and confirming that they have not changed" and exist for complex
  objects, not only primitives
  ([approvaltests.com](https://approvaltests.com/),
  [C++ port](https://github.com/approvals/ApprovalTests.cpp),
  [Python port README](https://github.com/approvals/ApprovalTests.Python/blob/master/README.md)).
- `insta` (Rust): inline `.snap` files, `cargo insta review`, and a CI rule that
  matters for us: with `INSTA_UPDATE=auto` (the default) new snapshots are **not**
  written when a CI environment is detected, and insta "will not write new
  snapshot files" in CI, which is enabled by the `CI` environment variable
  ([quickstart](https://insta.rs/docs/quickstart/)). Binary snapshots are
  "experimental" and stored as separate files
  ([snapshot types](https://insta.rs/docs/snapshot-types/)). Settings such as
  `behavior.force_pass` / `behavior.force_update` live in `insta.yaml`
  ([settings](https://insta.rs/docs/settings/)).
- `syrupy` (pytest): snapshots in a `__snapshots__` directory that should be
  committed together with the test code; `pytest --snapshot-update` rewrites
  them and deletes unused ones
  ([README](https://github.com/syrupy-project/syrupy/blob/main/README.md)).
- UI contract tests in the web world: Playwright's `toHaveScreenshot()` writes
  the reference on first execution and compares on later runs, with
  `maxDiffPixels` and `threshold` options
  ([test-snapshots](https://playwright.dev/docs/test-snapshots)); the Storybook
  test-runner "turn[s] stories into executable tests"
  ([repo](https://github.com/storybookjs/test-runner)).

### 1.2 Differential (N-version) testing

- Definition: "providing the same input to a series of similar applications (or
  to different implementations of the same application), and observing
  differences in their execution ... using different implementations of the same
  functionality as cross-referencing oracles"
  ([Differential testing](https://en.wikipedia.org/wiki/Differential_testing)).
- uutils runs the GNU coreutils test suite against its Rust implementation. The
  coverage page states "uutils is actively tested against the GNU coreutils
  test suite. The results below are automatically updated every day"
  ([test coverage](https://uutils.org/coreutils/docs/test_coverage.html)). The
  tracking repo says the results are "Refreshed twice a day by github actions",
  "Compares only the Linux execution", and keeps an explicit allow-list of
  tests that "can never pass for structural reasons", one reason per entry,
  while "tests we could actually fix stay counted on purpose"
  ([coreutils-tracking README](https://github.com/uutils/coreutils-tracking/blob/main/README.md)).
- PyPy runs the CPython regression test suite: "To run CPython regression tests,
  you should start with a translated PyPy and run the tests as you would with
  CPython", e.g. `./pypy3-c -m test.test_datetime`. When one of those tests
  fails, the documented practice is to "extract a minimal failing test of at
  most a few lines, and put it into one of our own tests". App-level tests can
  also be run "directly on the host python ... to compare and contrast test
  results between CPython and PyPy"
  ([PyPy contributing](https://doc.pypy.org/contributing.html)).
- MicroPython ships one test suite that runs on two targets: the unix port by
  default, or a real board over a serial port with `run-tests.py -t
  /dev/ttyACM0`, which "will automatically detect the target platform and run
  the appropriate set of tests for that platform". Its third category of tests
  is record/replay by construction: a test without an `.exp` file "is first run
  under CPython and the output captured, and then run under MicroPython and the
  output compared to the CPython output"
  ([tests/README.md](https://github.com/micropython/micropython/blob/master/tests/README.md)).
- web-platform-tests is "a cross-browser test suite" shared by independent
  implementations ([web-platform-tests.org](https://web-platform-tests.org/)).

### 1.3 Rewrites that kept the old suite running

- **fish-shell** rewrote C++ in Rust. The merged PR frames it as a port: "we
  would translate C++ to Rust, incrementally, module by module ... We'll use an
  FFI so the Rust and C++ bits can talk to each other until C++ is gone, and
  tests and CI keep passing at every commit"
  ([PR #9512](https://github.com/fish-shell/fish-shell/pull/9512)). The port
  finished, but the release tracker shows the gap between "ported" and
  "shippable": `fish "finished" the Rust port months ago; however fish was not
  then in a release-ready state`
  ([issue #10633](https://github.com/fish-shell/fish-shell/issues/10633),
  [progress report](https://github.com/fish-shell/fish-shell/discussions/10123)).
  The 4.0.0 release notes say "there should be no direct impact on users" and
  in the same notes list "`random` will produce different values from previous
  versions of fish when used with the same seed" under "Notable
  backwards-incompatible changes"
  ([release 4.0.0](https://github.com/fish-shell/fish-shell/releases/tag/4.0.0)).
  Test layout after the port: inline `mod tests {}` in Rust files,
  `tests/checks` run by littlecheck, `tests/pexpects` for interactive
  scenarios, with the advice that "the bulk of the tests should be added as a
  littlecheck test"
  ([CONTRIBUTING.rst](https://github.com/fish-shell/fish-shell/blob/master/CONTRIBUTING.rst)).

### 1.4 Parallel run / strangler

- Fowler on replacement projects: "Replacements seem easy to specify, but often
  it's hard to figure out the details of existing behavior. What's worse, much
  of that behavior is stuff that isn't really wanted, so building it is a
  waste." The recommended alternative is a gradual process that "moves bits of
  behavior from the legacy system into the new code base"
  ([StranglerFigApplication](https://martinfowler.com/bliki/StranglerFigApplication.html)).
- Parallel change: "breaking the change into three distinct phases: expand,
  migrate, and contract"
  ([ParallelChange](https://martinfowler.com/bliki/ParallelChange.html)).

### 1.5 What specter-diy already has

Upstream `cryptoadvance/specter-diy` (master, 604 stars):

- **Same app code under two interpreters.** `test/run_tests.py` runs the
  package `tests` under MicroPython;
  `test/run_native_tests.py` runs the package `tests_native` under CPython
  after `native_support.setup_native_stubs()` swaps the hardware modules for
  stubs ([run_tests.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/run_tests.py),
  [run_native_tests.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/run_native_tests.py)).
  CI runs both (`python3 run_native_tests.py` and `make test`) and pins
  `ubuntu-24.04` because "MicroPython's Unix frozen-import smoke test segfaults
  on Ubuntu 26.04"
  ([test.yml](https://github.com/cryptoadvance/specter-diy/blob/master/.github/workflows/test.yml)).
  The integration tests are not part of CI.
- **Integration tests drive the simulator through its real control channels.**
  `SimController` opens TCP 8787 (GUI) and 8789 (USB host); `query(data,
  commands)` sends a host command, then pushes each entry of `commands` to the
  GUI socket to answer the confirmation dialog
  ([controller.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/integration/util/controller.py)).
  `test_basic.py` checks `fingerprint` -> `73c5da0a`, an xpub string, the
  partial signatures of a signed PSBT, and that cancelling yields
  `error: User cancelled`
  ([test_basic.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/integration/tests/test_basic.py)).
  `test_with_rpc.py` uses Bitcoin Core regtest as an external judge: for each
  script type it imports the descriptor, funds a PSBT with
  `walletcreatefundedpsbt`, signs on the simulator, and requires
  `finalizepsbt` to report `complete` and `testmempoolaccept` to report
  `allowed` ([test_with_rpc.py](https://github.com/cryptoadvance/specter-diy/blob/master/test/integration/tests/test_with_rpc.py)).
- **The simulator already emits a screen trace.** `TCPGUI.tcp_loop` passes each
  line received on port 8787 to `self.scr.set_value(val)` (a JSON value), and
  `load_screen()` / `open_popup()` write `type(scr).__name__` back to the same
  socket ([tcp_gui.py](https://github.com/cryptoadvance/specter-diy/blob/master/src/gui/tcp_gui.py)).
  So every user story is observable as: values sent in, screen class names out.
- **Screen vocabulary is small.** `src/gui/screens/` defines 8 direct
  subclasses of `Screen`, and the full subclass closure under `src/` is 23
  concrete screen classes (`Menu`, `InputScreen`, `PinScreen`, `NumericScreen`,
  `DerivationScreen`, `Prompt`, `TransactionScreen`, `WalletScreen`, `QRAlert`,
  `Progress`, ...), counted from the `class` definitions in
  [screens/](https://github.com/cryptoadvance/specter-diy/tree/master/src/gui/screens)
  and [apps/](https://github.com/cryptoadvance/specter-diy/tree/master/src/apps).
- **UI is a coroutine per flow.** `BaseApp` declares `button` (main-menu
  label), `prefixes` (host-command prefixes) and `async def menu(self,
  show_screen)`; only `bip85`, `xpubs` and `wallets` have a menu button, the
  other six apps are reached through host commands or other flows
  ([app.py](https://github.com/cryptoadvance/specter-diy/blob/master/src/app.py)).
  A menu is data: `Menu(buttons=[(value, text), ...], title=..., note=...)`,
  and the button's `value` is what the `await` resolves to
  ([menu.py](https://github.com/cryptoadvance/specter-diy/blob/master/src/gui/screens/menu.py),
  example flow in [bip85.py](https://github.com/cryptoadvance/specter-diy/blob/master/src/apps/bip85.py)).

Fork `Amperstrand/specter-diy`, branch `feature/hil`:

- `src/test_mode.py` is a UART console with the commands `TEST_STATUS`,
  `TEST_PIN:`, `TEST_XPUB:`, `TEST_SIGN:`, `TEST_SIGN_AT:`, `TEST_SET_NETWORK:`,
  `TEST_RESET`, `TEST_BOOT_STATE`, `TEST_REBOOT`, `TEST_WAIT_READY`,
  `TEST_WALLET_SMOKE`, `TEST_SCREEN`, `TEST_UI_SET:`, `TEST_UI_PIN:`,
  `TEST_GET_ADDRESS:`, `TEST_FULL_CHECK`, `TEST_FB_DUMP`, `TEST_WIPE_SECRETS`
  ([test_mode.py](https://github.com/Amperstrand/specter-diy/blob/feature/hil/src/test_mode.py)).
- `BaseController` defines `start / load / shutdown / query` so that
  `SimController` and `HardwareController` can be swapped in the same test
  ([base_controller.py](https://github.com/Amperstrand/specter-diy/blob/feature/hil/test/integration/util/base_controller.py),
  [hardware_controller.py](https://github.com/Amperstrand/specter-diy/blob/feature/hil/test/integration/util/hardware_controller.py)).
- **Known defect in the framebuffer path (verified in the fetched files).**
  `_cmd_fb_dump` emits `OK:FB:w:h:chunks` and then `fb` events whose payload
  key is `argb` (ARGB8888 hex, 256 pixels per chunk, address read from the LTDC
  register `L1CFBAR` at `0x400168AC`). The host-side `FramebufferAssembler.feed`
  reads `evt["rgb565"]` and its docstring describes 512-pixel big-endian RGB565
  chunks, and `docs/hil-architecture.md` describes a `0xD0000000` /
  `machine.mem16` scheme. As fetched, host and firmware disagree on key name,
  pixel format and chunk size
  ([hil_events.py](https://github.com/Amperstrand/specter-diy/blob/feature/hil/test/integration/util/hil_events.py),
  [hil-architecture.md](https://github.com/Amperstrand/specter-diy/blob/feature/hil/docs/hil-architecture.md)).
- Simulator screenshots: an open PR against `diybitcoinhardware/f469-disco`
  adds `SDL.screenshot(filename)`, which calls `SDL_RenderReadPixels`, writes
  RGB565 to a file and returns `(width, height, filename)`
  ([PR #39](https://github.com/diybitcoinhardware/f469-disco/pull/39)). It is
  not merged.

---

## 2. What they do well (the mechanisms worth copying)

1. **The reference implementation is the oracle, and it is executed, not
   re-read.** uutils, PyPy and MicroPython do not transcribe the old behaviour
   into new assertions; they run the old suite against the new program. For
   specte-rs the "old suite that can run against the new program" is the
   integration layer, because it talks over sockets, not Python imports.
2. **Exclusions are explicit and justified.** uutils keeps a file of tests that
   can never pass, with one reason per entry, and still counts fixable failures.
   A parity percentage is meaningless without that list.
3. **Failures are minimised into the own suite.** PyPy's guidance for a failing
   CPython test is to extract a few lines and keep them. Fish keeps the bulk of
   its tests in the cheapest format (littlecheck) and reserves the slow
   interactive harness (pexpect) for what needs a terminal.
4. **One driver, several targets.** MicroPython's `run-tests.py` targets the
   unix port or a board on a serial port. The fork's `BaseController` is the
   same idea for specter-diy and is the right seam for "legacy sim / Rust sim /
   legacy board / Rust board".
5. **The legacy simulator already logs a structured trace**: screen class names
   on 8787. A screen flow can be compared as a sequence of symbols long before
   pixels are compared.

---

## 3. What to avoid

- **Trusting "no user-visible impact".** fish 4.0.0 says it and then documents
  that seeded `random` output changed. For us the equivalent hazards are
  anything seed- or RNG-dependent: PIN entropy, BIP-85 derivations, mnemonic
  generation. These need deterministic vectors, not spot checks.
- **Generating goldens from the new implementation.** A characterization test
  "verif[ies] the behavior that was observed when they were written"; if the
  observation is taken from the Rust build, the test is vacuous. Every golden
  must be recorded from the legacy build and labelled with its source commit.
- **Environment drift in the oracle.** The legacy CI already had to pin
  `ubuntu-24.04` because of a MicroPython segfault on a newer runner. Pin the
  legacy runner image and the MicroPython build the same way a golden image is
  pinned.
- **Hidden exclusions.** uutils counts only Linux and documents it. Any
  behaviour we decide not to mirror (SD card, QR camera, smartcard timings)
  must be listed with a reason, or the parity claim is unfalsifiable.
- **Unit tests cannot be replayed as-is.** `test/tests/*.py` import Python
  modules (`apps.wallets.wallet`, `embit`, ...). What is reusable for Rust is
  what they contain: their embedded literals and a recording of the calls they
  make (Pass 1); the assertions have to be re-expressed against the Rust API
  or the protocol.
- **Assuming the HIL framebuffer path works.** It does not, as fetched (see
  1.5). Fixing that is a prerequisite for the board leg of every pixel pass.

---

## 4. Pass structure (executable now)

Order matters: each pass produces the inputs for the next. "Cost" is an
engineering estimate for one person, not a measurement.

### Pass 0: freeze the oracle

- Inputs: upstream `master` commit, the `f469-disco` submodule commit, the
  MicroPython unix build.
- Output: a pinned legacy reference: commit SHAs, a docker image with the
  built `micropython_unix`, and one smoke test that boots the simulator and gets
  `ACK` on 8789.
- Tool: git submodules, docker, `make`.
- Cost: about a day, mostly building MicroPython for the unix port.
- Gate: `fingerprint` returns `73c5da0a` for the test mnemonic, as in
  `test_basic.py`.

### Pass 1: vectors for pure logic

- Inputs: the upstream unit tests in
  [test/tests](https://github.com/cryptoadvance/specter-diy/tree/master/test/tests)
  and
  [test/tests_native](https://github.com/cryptoadvance/specter-diy/tree/master/test/tests_native).
  They are mostly programmatic (keys are derived at run time); literal data is
  scarce: 15 base64 PSBT/PSET blobs, 4 mnemonics, 3 extended keys.
- Output: `vectors/*.json`: mnemonic, derivation path, sighash or PSBT, expected
  signature / xpub / address, each tagged with the source file. Plus a Rust
  test that replays them.
- Tool: two harvesters. An extractor for the literals; a recording shim that
  runs the existing tests under CPython (`run_native_tests.py` already does
  this with `setup_native_stubs()`) and logs every call of a wallet function
  with its arguments and result. Details, formats and external vector sources:
  [wallet-test-vectors.md](wallet-test-vectors.md).
- Cost: four to five days (estimate), three of them for the external BIP
  vectors.
- Gate: 100 % of extracted vectors pass in Rust and still pass upstream.

### Pass 2: host-protocol record / replay

- Inputs: the set of host commands used by upstream tests and by the apps'
  `prefixes` (`fingerprint`, `xpub`, `addwallet`, `showaddr`, `listwallets`,
  `sign`, plus the `signmessage`, `getrandom`, `getlabel` / `setlabel` and
  `slip77` commands), each with the GUI answers it needs (`[True]`, `[False]`,
  PIN).
- Output: one JSONL transcript per command: request bytes, GUI values sent,
  response bytes, screen names seen on 8787. Recorded from the legacy
  simulator only.
- Tool: Robot Framework (7.5.1 on PyPI) with a thin Python library around the
  existing `TCPSocket` class; a `Record` keyword and a `Replay And Compare`
  keyword doing a byte-exact compare.
- Cost: two to three days including the keyword library.
- Gate: every transcript replays byte-identically against the legacy
  simulator, then against the Rust simulator when it exists.

### Pass 3: UI flow traces

- Inputs: user stories as Robot suites: one story = ordered GUI values
  (menu picks, PIN, confirmation) plus the host commands they trigger.
- Output: for each story, the screen-name trace from 8787 and the host
  responses. The pairs (screen, value sent) -> next screen are the first
  draft of the transition table used by the spec extractor (see
  [statechart-spec-codegen.md](statechart-spec-codegen.md)).
- Tool: same Robot library as Pass 2; one keyword `Send GUI Value` and one
  `Screen Trace Should Match`.
- Cost: one day for the keyword, then about half a day per app flow to write
  stories (9 app modules and packages under `src/apps/`).
- Gate: every story passes on the legacy simulator, and the recorded traces
  are reviewed once by hand against the device (a trace can be wrong in a way
  that is stable).

### Pass 4: pixel goldens

- Inputs: every screen state reached in Pass 3, captured from the legacy
  simulator (SDL) and from the legacy board (`TEST_FB_DUMP` after the
  firmware/host mismatch is fixed, or an OpenOCD `dump_image` of the address
  in LTDC `L1CFBAR`).
- Output: PNG goldens named `_<story>__<screen>__<n>.png` plus a manifest with
  source commit, capture path and mask regions.
- Tool: comparator and thresholds are covered in
  [screenshot-golden-ui.md](screenshot-golden-ui.md).
- Cost: two days for the simulator path; the board path depends on the
  framebuffer fix (estimate one to two days, unverified until measured).
- Gate: Rust build matches within the agreed threshold on simulator; board
  goldens compared board-to-board, never simulator-to-board.

### Pass 5: randomized differential traces

- Inputs: generated event sequences (touch, GUI values, host commands) with a
  recorded seed.
- Output: paired traces from legacy and Rust; any divergence is shrunk to a
  minimal sequence.
- Tool and costs: see [differential-mbt-tooling.md](differential-mbt-tooling.md).
- Gate: N seeds, zero divergences; N grows over time.

### Pass 6: board HIL

- Inputs: the same Robot suites as Passes 2 and 3, with `HardwareController`
  instead of `SimController`.
- Output: results per board and firmware build; framebuffer goldens.
- Tool: the fork's UART console, pyserial, OpenOCD for reset and memory reads.
- Cost: hardware-bound; run by hand from a session, not scheduled.

### Parity ledger (runs across all passes)

A single file `parity-ledger.json`: one row per behaviour (command, flow,
screen) with columns `legacy_pass`, `rust_pass`, `excluded_reason`. Exclude
nothing without a reason, in the uutils style.

---

## Steal these five

1. **uutils' reasoned exclusion list** -> **CI gate**. `parity-ledger.json`
   with a mandatory `excluded_reason`; the gate fails on any row that has no
   legacy result, no Rust result, and no reason.
2. **uutils / PyPy "run the old suite against the new program"** ->
   **Robot driver**. Keep `SimController.query(data, commands)` as the driver
   interface, implement it for legacy sim, Rust sim and both boards, and never
   fork the suites per target.
3. **MicroPython `run-tests.py -t <port>`** -> **Robot driver**. Same suite,
   target selected by a single argument (`--target legacy-sim|rust-sim|
   legacy-board|rust-board`), exactly like the fork's `BaseController`.
4. **The legacy simulator's own screen trace (`type(scr).__name__` on 8787)**
   -> **spec extractor**. Harvest (screen, value, next screen) triples from
   recorded traces instead of reading 76 Python files by eye; the 23 screen
   class names are the state alphabet of the extracted statechart.
5. **Characterization discipline (Wikipedia / ApprovalTests)** -> **CI gate**.
   Goldens are recorded only from the legacy build, stamped with its commit,
   and any change to a golden file is a reviewable event in the PR, the way
   `insta` treats `.snap` changes.

## Open questions

- Which upstream commit is the parity target, and does the fork's
  `feature/hil` branch (not upstream master) count as behaviour to mirror?
- Which behaviours are deliberately out of scope (SD export, QR scanner,
  smartcard timings, blinding keys)? Each needs a row and a reason in the
  ledger before any parity percentage is quoted.
- `TCPGUI` emits only the screen class name. Two different `Menu` instances
  with different titles are indistinguishable in the trace. Is the class name
  enough for Pass 3, or should the legacy simulator get a non-invasive hook
  that also logs title and button labels?
- The unit tests under `tests_native` run under CPython with stubs. Some
  behaviours may differ between MicroPython and CPython; which of the two is the
  oracle when they disagree?
- How is parity of timing-sensitive behaviour (delays, loader animations,
  smartcard response ordering) defined, if at all?
- Should the legacy suite's dependence on `ubuntu-24.04` be reproduced exactly
  in the frozen oracle image, or is a docker image with the same MicroPython
  build sufficient?
