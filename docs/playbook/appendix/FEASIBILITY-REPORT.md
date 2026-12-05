# Specter-DIY tests -> Robot Framework: feasibility study

Date: 2026-12-05. Mode: read-only research round (no writes to `/root/src/specter-diy` or
`/root/rewrite`; all experiments ran from a scratch export under `/tmp/opencode/specter-feas`).

## 1. Verdict

| Question | Answer |
|---|---|
| Can all specter tests be run? | **Yes.** 115/115 pass on this host in ~45 s total (80 native, 19 MicroPython, 16 integration), given three preconditions (section 3). |
| Can they be turned into Robot Framework tests? | **Yes for the existing estate**, mechanically for ~107 of 115; proven end to end on one real test through the harness's own gates (section 4). About 8 should *not* be ported 1:1 (section 4.3). |
| Can every user story be mapped to an extensive Robot suite? | **Feasible, but it is a generation project, not a conversion.** No user-story catalogue exists; it must be created and approved first. Needs 2-3 keyword libraries, a story-oriented prompt set and new gates (section 5). |

## 2. Scope and references

- Fork HEAD `8eab8c3` (`docs/roadmap`, on `rebase-upstream-v1.10.5`): **115** test functions.
- Upstream `cryptoadvance/specter-diy` master (pushed 2026-12-03): **146** unit tests + 16
  integration = 162. It has 4 test files the fork base lacks (`test_securechannel` 10,
  `tests_native/test_keystore` 8, `test_wallet_manager_sighash` 7, `..._e2e` 18).
- Fork experiment branches carry 136-163 tests each (satochip 163, cardbench/m2-pytest-suite 162).
- "All tests" therefore needs a pinned ref; the numbers below are for fork HEAD.

## 3. Part A - running the existing estate (first-hand evidence)

| Tier | Runner | Result | Time | Notes |
|---|---|---|---|---|
| Native | `test/run_native_tests.py` (CPython 3.12.3, `native_support.setup_native_stubs()`) | 80/80 | 3.5 s | Crypto is **stubbed to tautologies** (`ecdsa_verify -> True`, AES identity, `ecdsa_sign_recoverable -> bytes(65)`). Logic/parsing tier only. |
| MicroPython | `bin/micropython_unix run_tests.py` | 19/19 | ~3 s | Real frozen crypto. Runs headless with `SDL_VIDEODRIVER=dummy`. |
| Integration | simulator (TCP 8787 GUI, 8789 USB) + bitcoind regtest | 16/16 | 37.6 s | Not in CI upstream or in the fork. |

Preconditions and findings:

1. **The integration runner is bit-rotted.** `test/integration/run_tests.py` calls
   `unittest.main('tests')`, which on Python 3.12 yields `_FailedTest: module 'tests' has no
   attribute 'tests'`. The suite never loads. A correct loader (`loadTestsFromNames`) works.
2. **`test_miniscript` needs Bitcoin Core <= 27 with `-deprecatedrpc=create_bdb`** (it creates a
   legacy BDB wallet; removed in v28+; fork issue #17). Without the flag: 15/16.
3. **Ports are hard-wired in the firmware** (8787/8789/5941 from the f469-disco unix port). On
   ai-legion `127.0.0.1:8787` is held by an unrelated service (`node /root/src/numo-pos/bridge`,
   pid 1446933, up 9+ days), so the simulator cannot serve its GUI port on the host loopback.
   Running the whole tier inside a private network namespace (`unshare -n`, loopback up) fixes it
   and makes parallel workers possible. Demonstrated here.
4. **Do not point tests at the shared regtest node.** `prepare_rpc()` creates a default wallet and
   mines 101 blocks. The host's `18443` is another project's container (`regtest-bitcoind`). Use a
   disposable `bitcoind` per run (done here, with a per-run random RPC password).

## 4. Part B - converting existing tests to Robot

### 4.1 Proof of concept through the real harness gates

`test/tests/test_compatibility.py::test_import` was hand-ported (standing in for the model) to
`poc/test_compat.robot` with a thin keyword library `poc/SpecterCompatibilityKeywords.py`
(bootstraps `sys.path` + native stubs, exposes 3 keywords) and run through the harness's gates
imported read-only from `/root/rewrite`:

| Gate | Result |
|---|---|
| `robot_dryrun` | clean |
| `contract` | preserved (2 assertions, test name `Import`) |
| `run` | **passes against the real `apps/compatibility.py`** |
| `robotidy` | non-zero but "0 issue(s)" (see 4.4) |

Negative controls confirm the gates are not vacuous: dropping one assertion -> `contract`
fails (`weakened_asserts`); corrupting an expected descriptor -> only `run` fails; inventing a
keyword -> `dryrun` fails with "Did you mean". Parity alone is therefore insufficient; the run
gate is mandatory.

### 4.2 What the existing estate looks like

Static classification (`classify.py`, heuristic): 6 native tests parse the firmware source as
text/AST; 20 touch the host protocol (16 of them integration); 0 drive the GUI directly; 14 hold
`for` loops over vectors; 8 use `assertRaises`. Harness inventory: 113 simple, 2 complex
(`test_keystore.py::FlashKeyStoreTest::test_change_secret` / `test_change_pin_file`, file I/O).

### 4.3 Recommended disposition

| Group | Count | Disposition |
|---|---|---|
| Behavioural unit tests (wallet parsing, change classification/security, sighash, rng plumbing, sign, keystore) | ~86 | Port 1:1 with a `SpecterUnit` keyword library (bootstrap + behavioural keywords). |
| Integration tests (host protocol over the simulator) | 16 | Port to a `SpecterSim` library; these become the seed of the story-level suites. |
| Vector loops (`test_sign`, `test_revault`, `test_change_*`, `test_with_rpc`) | 14 | Port as Robot templates / data-driven tables (idiomatic), which needs `allow_extra_tests` or a template-aware contract. |
| Source-structure tests (`test_transaction_confirmation`, `test_manifest_inventory`, parts of `test_change_security`) | 6 | Keep in Python. A Robot wrapper adds nothing and they cannot transfer to a Rust implementation. |
| File-I/O keystore tests | 2 | Port with `--include-complex` and a temp-dir keyword. |
| Helper-only / no-assertion units | rest | Skip. |

### 4.4 Harness gaps observed (all in `/root/rewrite`, owner: Hermes lane)

1. `keywords/robot_builtin.txt` on disk still contains the stale
   `# keyword catalogue unavailable: ... ArgInfo is not JSON serializable` text; the code in
   `pipeline.py:344` is already fixed, the generated file needs regenerating.
2. `RobotidyGate` parses `proc.stderr` only; robotidy reports "Would reformat ..." on **stdout**,
   so a failure gives the repair model no actionable text. Also standalone robotidy 4.18 is
   deprecated (integrated into Robocop 6.0).
3. `contracts.parse_robot` imports `robot.api` in the harness process: the harness must run in an
   environment where `robotframework` is installed (`rewrite/.venv` is py3.14 without it).
4. Gates carry only the `.robot` text: fixture files next to the source test are not available at
   `${CURDIR}`. Works around via a `Load Fixture` keyword (as in the POC) or `context_files`.
5. Specter modules import only after `setup_native_stubs()` + `sys.path`; a bootstrap library or
   listener is required before any `Library    app.module` import.
6. The contract is 1:1 oriented; templates/data-driven ports and class-level `setUp` fixtures
   need explicit rules.

## 5. Part C - user stories -> Robot suites

### 5.1 There is no catalogue of record

Nothing in the repo, the fork branches or the issues is a user-story catalogue. `suite.py`
"stories" on the cardbench branch are applet protocol stories. Sources usable to derive one:
`docs/` (quickstart, communication, security-model, data-storage, faq, roadmap), `src/apps/*`,
`src/gui/screens/*`, `src/keystore/*`, host prefixes in `src/hosts/*`, `tests/seedkeeper-test-plan.md`
(TC-01..), and fork issues.

### 5.2 Candidate catalogue (first draft, needs owner review)

"?" marks a story whose existence as a feature must be verified.

| Epic | Stories | Count |
|---|---|---|
| ST-1 Onboarding and authentication | 101 first boot, 102 generate mnemonic, 103 recover 12/24 words + checksum, 104 set/confirm PIN, 105 unlock, 106 wrong PIN decrements attempts, 107 attempts exhausted wipes/resets keystore, 108 counter resets on success, 109 change PIN, 110 passphrase login, 111 device-auth words, 112 lock on idle? | 12 |
| ST-2 Wallets and host protocol | 201 fingerprint, 202 xpub + derivation, 203 SLIP-132 display, 204 addwallet single-sig, 205 addwallet multisig, 206 addwallet miniscript/timelock, 207 invalid descriptor rejected and not persisted, 208 listwallets, 209 address verification (owned / unowned), 210 labels and metadata, 211 multipath `{0,1}/*`, 212 non-standard key origins, 213 persistence across reboot | 13 |
| ST-3 Signing and transaction verification | 301 sign b64 PSBT, 302 sign raw PSBT, 303 multisig signs own key only, 304 miniscript + ANYONECANPAY, 305 cancel -> `User cancelled`, 306 invalid PSBT, 307 unknown wallet -> `Can't find wallet owning address`, 308 sighash types, 309 tx display (recipients, amounts, fee), 310 verified change not shown as payment, 311 forged/unrelated change not treated as change, 312 no confirm while warnings present, 313 Liquid PSET, 314 inputs of several wallets, 315 fee warnings, 316 sign without derivation path | 16 |
| ST-4 Apps | 401/402 signmessage sign + cancel, 403/404 getrandom + limits, 405/406 setlabel/getlabel + persistence, 407-409 BIP85 derive, save to SD, invalid index, 410 backup export (`bip39:`), 411 blinding keys (`slip77`), 412 import Specter-Desktop JSON, 413 import Coldcard txt, 414 import descriptor / `bitcoin:` URI, 415 xpub QR, 416 share wallet QR, 417 unknown command, 418 app launch from menu | 18 |
| ST-5 Transports | 501 static UR, 502 animated UR, 503 BBQR / bcur chunks, 504 address QR, 505 signed PSBT + xpub QR, 506 malformed QR data, 507 USB framing ACK/error, 508 USB enable/disable, 509 SD import, 510 SD export, 511 SD absent, 512 QR/USB/SD command equivalence | 12 |
| ST-6 Storage and persistence | 601 RAM-only mode, 602 flash mode, 603 SD mode, 604 wallet files, 605 global settings, 606 host settings, 607 labels + asset labels, 608 what is not persisted, 609 change secret / PIN file, 610 corrupted file fallback | 10 |
| ST-7 Security | 701 firmware verification, 702 write-protection prompt, 703 wipe/reset, 704 anti-phishing words stable, 705 no secret on USB/SD/QR, 706 mnemonic export gated, 707 RNG self-test, 708 errors leak nothing, 709 hard reset behaviour, 710 release vs dev mode | 10 |
| ST-8 Device management and UI | 801 main menu, 802 network switch + persistence, 803 interfaces screen, 804 firmware version, 805 firmware upgrade, 806 manage device, 807 unlock screen flow, 808 prompt/alert/progress, 809 mnemonic screens, 810 keyboard/numeric input, 811 battery/power-off, 812 wallet details / addresses | 12 |
| ST-9 Smartcards (fork) | 901 MemoryCard unlock, 902 SeedKeeper store/load, 903 Satochip sign, 904 card absent, 905 card switch re-auth (#53), 906 EEPROM full (#22), 907 secure channel MAC (#52), 908 T=1 reconfig (#1), 909 GP provisioning, 910 applet uninstall (#29) | 10 |

Total: **113 candidate stories**. With 4-8 scenarios each (happy path, cancel/back, malformed
input, boundary, persistence/reboot, auth-required, cross-transport, secret-leak negative) that is
roughly **450-900 test cases**, of which a curated 10-15% would also run on the device tier.

### 5.3 Architecture that follows from the evidence

Keyword libraries (Python, `robot.api.deco`, hybrid API), one keyword vocabulary, tier selected by
library argument:

- `SpecterUnit` - native-stub bootstrap + behavioural keywords over wallets/keystore logic
  (tier `unit`; POC library in `poc/`).
- `SpecterSim` - wraps the existing `SimController`, `util/rpc.py`, QR and SD injection: netns
  lifecycle, boot, unlock, host command, fund wallet, drop file, expect screen, reboot
  (tier `sim`).
- `SpecterHIL` - wraps `feature/hil` `HardwareController`, `UARTChannel`, `HILEventStream`,
  `STLinkManager`: labgrid lease, flash, restore `ccid-firmware-rs`, `TEST_*` commands
  (tier `device`).
- Optional `SpecterDevtools` - thin wrapper over the JSON control contract of
  `maggo83/specter-devtools` (tree / find / click / labels / screenshot / capture / explore), the
  only existing route to widget-level UI assertions.

Prompt set (the current `migrate.md` is 1:1 and does not fit):

1. Story Miner: docs + code + issues -> story card (id, narrative, acceptance criteria, tier,
   preconditions, observables).
2. Story-to-Robot: story card + libdoc keyword catalogue + golden examples + tier constraints ->
   suite tagged `[Tags]  story-ST-305  tier-sim`.
3. Repair: unchanged in spirit from the harness repair loop.

Gates for generated suites: dryrun; robotidy (stdout-aware); **run on simulator**; mutation check
(corrupt each expectation once, the test must fail); coverage gate (every test has exactly one
`story-*` tag; every story has >= N tests; zero stories without tests); duplicate detection.
Traceability comes free from tags: `robot --include story-ST-305`, `rebot` per story, coverage
dashboard from `output.xml`.

### 5.4 External building blocks found

- `maggo83/specter-devtools`: same JSON request on `simulator` (TCP 9876, `--control`) and `f469`
  (raw REPL + OpenOCD framebuffer); `capture` = screenshot.png + tree.json + labels.txt; `explore`
  crawls every menu and emits the screen catalogue. Application actions need MockUI.
- `k9ert/specter-playground`: MockUI with presets, `make simulate-automation`, and
  `docs/MockUI/screens/<screen>/{tree.json,labels.txt,DESCRIPTION.md,screenshot.png}` for 11
  screens - a ready-made UX-spec extraction of the kind `specte-rs/docs/research/BRIEF.md` asks for.
- `cryptoadvance/specter-diy-web-simulator`: runs the real `src/` in a browser (Emscripten); its
  tests are node/pytest, not Robot. A Browser-library target is possible later.
- Robot Framework 7.5.1 (verified in an isolated venv): `robot:skip`, `robot:critical`,
  `--include <tag>`, `libdoc --format JSON` (keys `inits`, `keywords`) all behave as needed.
  `Given/When/Then` are **not** stripped automatically; a pass-through resource keyword works
  (recipe in `rfcheck/`).
- `RobotMCP/rf-mcp` (PyPI `rf-mcp`): lets an agent execute steps in a real RF runtime and discover
  keywords via libdoc before generating code - a candidate replacement for the harness's
  dryrun-only feedback on generated stories.
- Serial: `robotframework-seriallibrary`, `robotframework-pyserial` exist; for the device tier the
  fork's own `UARTChannel`/event stream is the better base.
- labgrid coordinator is up on this host (`*:20408`); RF has no native labgrid integration, the
  lease belongs inside the `SpecterHIL` library.

### 5.5 What each tier can and cannot verify

| Capability | unit | sim | device (TestMode over UART3) |
|---|---|---|---|
| wallet/descriptor logic | yes (stubbed crypto) | yes (real crypto) | indirect |
| signatures correct | no | yes (via USB host + `embit` check) | **no**: `TEST_SIGN` takes a sighash, no PSBT sign; `addwallet` / `bitcoin:` unsupported |
| host protocol end to end | no | yes | partial (`USB_COMMAND_MAP`) |
| UI content | no | screen class names + blind `set_value` only | framebuffer dumps (PR #43/#57), `TEST_UI_SET` |
| persistence / reboot | partial (2 file tests) | yes (`fs/` reset) | yes via `TEST_RESET` |
| smartcards | no | vpcd tier (separate harness) | yes, manual card swaps |
| real RNG / flash / power | no | no | yes |

White-box unit tests do not transfer to the Rust rewrite. Only black-box suites (host protocol in,
responses out, screen observables, storage files) can serve all three specte-rs targets.

## 6. Risks

1. Traceability is only as good as the story catalogue; it must be reviewed and versioned first.
2. Simulator UI control is blind (no widget tree) - UI stories need the devtools contract or
   framebuffer dumps to be more than screen-name checks.
3. Fixed `time.sleep` in the controllers -> flaky suites unless keywords poll for settle.
4. The device tier has one seat, serialised by the labgrid lease, with a mandatory firmware
   restore; only a curated subset is affordable.
5. Upstream drift (115 -> 162 tests since the fork base) - pin the ref before mass conversion.
6. Fork REPL/GUI conflict (issue #28) blocks the devtools REPL path on legacy firmware.

## 7. Phased plan (rough estimates)

| Phase | Content | Estimate |
|---|---|---|
| 0 | Pin ref (rebase onto upstream master), fix the integration runner, netns + disposable bitcoind runner, `SpecterUnit` bootstrap | 1-2 days |
| 1 | Unit conversion with the harness (gates dryrun + contract + run), template decision for vector loops | 2-4 days |
| 2 | `SpecterSim` library, port the 16 integration tests | 3-5 days |
| 3 | Story catalogue review, story prompts + gates, generate sim-tier suites, coverage dashboard | 1-2 weeks |
| 4 | `SpecterHIL` library + curated device smoke set (40-60 scenarios) | 1 week |
| 5 | Devtools-contract UI tests; reuse of the black-box suites against specte-rs | later |

Sim-tier cost model from measurements: ~2.3 s per integration test, one netns per worker.

## 8. Decisions needed from the owner

1. Which ref is "all tests" (fork HEAD 115 vs upstream master 162 vs a fork branch).
2. Who approves the story catalogue, and where it lives (it is the traceability baseline).
3. Device-tier budget per run (seat time is the scarce resource) and who may run it (by hand only,
   per host policy).
4. Whether white-box unit tests stay in Python (recommended) instead of being forced into Robot.
5. Whether to stop or relocate the service holding `127.0.0.1:8787` (not mine; it also blocks the
   other lane's `trace_sim.py` simulator sessions on this host).

## 9. Evidence index

All under `/tmp/opencode/specter-feas/`:

- `inventory.py` - harness classification of the 115 tests (113 simple / 2 complex, 297 asserts).
- `classify.py` - static portability classification.
- `poc/` - `SpecterCompatibilityKeywords.py`, `test_compat.robot`, fixtures, `run_all_eval.py`.
- `gate_poc.py`, `neg_poc.py` - gate proof of concept and negative controls.
- `netns_run.sh` - isolated integration run (disposable bitcoind + simulator + suite).
- `integration_run.log` (15/16, BDB error) and `integration_run2.log` (16/16).
- `control-contract.md` - specter-devtools control contract.
- `hil/`, `tiers/` - extracted `feature/hil` and `ci-tier-harness` material.
- `playground.tree`, `websim.tree` - file listings of the two upstream tool repositories.
- `rfcheck/` - Robot 7.5.1 behaviour checks (BDD resource recipe, reserved tags, libdoc JSON).

Reproduction (from the repo, read-only): `git archive HEAD | tar -x -C <copy>`, copy
`f469-disco/{libs/common,libs/unix,manifests,tests,usermods/udisplay_f469/display_unixport}`,
symlink `bin/micropython_unix`; then `python3 -B test/run_native_tests.py`,
`SDL_VIDEODRIVER=dummy bin/micropython_unix test/run_tests.py` (cwd `test/`), and
`unshare -n netns_run.sh <datadir> <random-rpc-password>`.
