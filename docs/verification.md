# Verification: what proves what, and where

Read at `main` `2dafb20`, on 2026-12-14. The numbers are those of `tools/status.py`,
`tools/coverage.py` and `tools/obligations.py` at that commit; they are dated, and those
tools are not.

## The rule

The legacy firmware is the oracle. A story counts as true once the legacy simulator passes
it. The port is accepted when it passes the same stories. The unit of parity is the
**snapshot**: the template, the title, the note, the message, the labels and the buttons of a
screen (`docs/parity.md`).

```
 spec/stories/*.json   the stories: what a user does, step by step, and what must be shown
        |  tools/gen_robot.py
        v
 tests/robot/generated   one Robot suite per story file, the same for every executor
        |
        +--> spec          the Python interpreter of the spec      (python/specter_harness/spec.py)
        +--> legacy_sim    the real MicroPython firmware           the oracle
        +--> loopback      the device application on a host        Robot: SPECTER_TARGET=loopback; the gate: loopback_shadow.py
        +--> browser       the web simulator's browser build       Robot: SPECTER_TARGET=browser (no reboot there)
        +--> serial        the board                               by hand, owner-gated
```

At `2dafb20` there are 170 stories: 110 in the gate (`tests/robot/generated/`: 52
hand-written and 58 recorded, including `sd_host.list_after_save`, #386) and 60 edge stories
in the nightly suite (`tests/robot/nightly/`: 59 in `recorded_edges.json` and 1 in
`research.json`), which is not part of the gate (`tools/status.py` splits the same 170 by
`recorded` tag as 53 hand-written, 58 recorded in the gate, 59 recorded edges).

## The gate

`tools/gate.sh` is the judge of a landing. The coordinator runs it (`tools/land.sh gate`);
a lane never runs it on its own work. A landing is the tree the gate ran on: `tools/land.sh
merge` compares, before anything is merged, the tree the squash will give with the tree of
the gated union, and refuses when `main` moved between the two (#525). In mode `all` the
gate takes eighteen steps, in this order:

| # | step | what it holds |
|---|---|---|
| 1 | the compiled spec is up to date | `tools/compile_spec.py --check` |
| 2 | the generated Robot suites are up to date | `tools/gen_robot.py --check` |
| 3 | the port map has no dangling reference | `tools/port_map.py --check` |
| 4 | the legacy map is what the tree gives | `tools/legacy_map.py --check` |
| 5 | the obligations ledger is what the tree gives | `tools/obligations.py --check` |
| 6 | coverage of the spec by the stories (informational) | `tools/coverage.py` |
| 7 | spec integrity, and the stories replayed in the spec model | `tools/validate_spec.py` |
| 8 | Robot, target `spec` | the suites on the Python interpreter of the spec |
| 9 | what the Python spec model answers the host in every place of a session | `tools/host_session_matrix.py --check` |
| 10 | the Rust model replays the stories | `cargo test` in `rust/` |
| 11 | the host tests of the board workspace | `cargo test --locked --target x86_64-unknown-linux-gnu -p specte-card -p specte-device -p specte-render` in `rust/board/`; among them the test `rendered` holds `port/rendered.json` to what the panel draws now (D20) |
| 12 | the firmware checks for its target, the default image with the wallet | `cargo check --locked -p specte-board --target thumbv7em-none-eabihf`, once: `wallet` is a default feature of the firmware since the owner's decision of 2026-12-13 (#50, `7680190870`), and no step checks a build on the recorded answers |
| 13 | the legacy oracle is what the spec names | `tools/oracle_identity.py`, from a pristine checkout of the commit the spec names; its verdict must say `oracle: agree` |
| 14 | Robot, target `legacy_sim` | the real legacy firmware, up to four Robots at once, each in a netns of its own (`tools/robot_shards.py`); one union, written only when every story ran exactly once |
| 15 | the loopback replays what the spec model and the legacy simulator judged | `rust/board/tools/loopback_shadow.py`: every story of the suites on four loopbacks at once, the real wallet, a fresh card in each (`--pacing events`); its build of `loopback` is judged as the build of `specte-sim` was (#166), and the step runs no stale binary |
| 16 | the port map rows are what this gate run proves | `tools/gen_port_map.py --check` |
| 17 | the glue of the browser module for node, where the host can build it | `tools/wasm-emulator/build.sh --nodejs` (since 2026-12-30, #607): the target `wasm32-unknown-unknown` in the pinned toolchain, a clang with an `llvm-ar`, the `wasm-bindgen` CLI the lock names; where the host has not one of them the step says which and passes, and the file of the module's tests runs on the tree; a build that fails with them there fails the gate |
| 18 | the fast tests of the tools, each alone | the list `tools_tests` in `tools/gate.sh` (since 2026-12-14, #342): the `test_*.py` of `rust/board/tools/`, of `tools/differential/`, of `tools/specgen/` and of `tools/`, and the `tools/test_*.sh`; one line per file (`ok`, `FAILED`, or `skipped, because ...`), judged by the exit status of unittest, its `Ran N tests` line and its last line, under a timeout of 120 s; what each file said is kept in `build/gate-tools-tests.log`, which no tool reads. The step runs in every mode; where the mode gives nothing of what a file needs (the loopback, built in mode `all` only; the oracle, not asked in mode `quick`) the file is skipped, and the log says why. The glue of the browser module for node (`wasm`, since 2026-12-30, #607) is built by the step "wasm:" in mode `all` where the host has what the pin does not give (the wasm target, a clang with an `llvm-ar`, the `wasm-bindgen` CLI the lock names), and the step says why where it has not: a file that needs it runs in every mode all the same — on the module where the glue is, on the tree otherwise, its tests of the module skipping with their reason |

The gate, the nightly run and the specgen ladder run no leg of `rust_sim`: the `rust_sim`
target was removed from the harness on 2026-12-13, and its crate, `rust/sim`, is deleted (D16).
Steps 13 and 14 are left out in mode `quick`,
and 15 to 17 with them; step 18 runs in each mode, and skips there, saying why, the files that
need what the mode does not give. The last full 17-step gate
on the tree of `main` (`tools/land.sh gate 402`, merged at 11:54:54Z as `2dafb20`) passed on
2026-12-14 (10:56:36–11:01:14Z): 2,933 cargo tests in 48 targets in `rust/`, 293 passed and
1 ignored (`write_the_file` generator in `rust/board/render/tests/rendered.rs`) in 24 targets
in `rust/board/`, firmware check PASS, 110 of 110 stories on each of the three executors
(`spec`, `legacy_sim`, `loopback`), and 64 of 64 fast tools test files (810 tests: 808 passed,
2 skipped by a test). What a run cost in time is read by `tools/timings.py`.

## The four tiers

One suite, four places where it runs. Each tier answers a question the one before could not.

| tier | where | what it answers | at `2dafb20` |
|---|---|---|---|
| A | the gate: the spec model, the legacy simulator and the loopback (`specte-sim` until 2026-12-13) | are the screens, the texts and the steps those of the legacy? | 110 of 170 stories proven; 60 are not proven at tier A (the nightly suite). 85 stories pass at tier A through a stand-in beyond the key fixture (the recorded answers of the spec): 67 in the gate, 18 in the nightly suite |
| B | the simulator with the real wallet: the loopback (`rust/board/tools/loopback_shadow.py`) since `rust/sim` was deleted (D16); the run recorded at this tier is of the Slint simulator `specte-sim` (`--features wallet`, `SPECTER_WALLET=real`) | does the Rust wallet compute what the story compares? | 169 of 170, on `6187762` (2026-12-12); 1 not run (`sd_host.list_after_save`, #386) |
| C | the loopback: the device application itself on a host, the real wallet, a card image in every device | does the application a user meets run the story, end to end, with no stand-in on the way? | 169 of 170, twice, on `e003f7a` (2026-12-12); 1 not run in that record (`sd_host.list_after_save`, which passes on the loopback in every gate at tier A) |
| D | the board, from an image of `main` with the wallet | does it run where the hardware is? | 96 of 170 on the image of `cd4e6de` (2026-12-10); 69 not run at tier D; 5 skipped for want of a card in the slot |

Tier A is read from `port/map.json`: a story proves a row only when it passed on the three
executors of the gate that wrote it. The runs of tiers B, C and D are recorded in
`port/ledger.json` and on the page `docs/coordination/OBLIGATIONS.md`.

**A pass is not more than its tier says.** A story that passes on recorded answers proves
its screens and its steps, and nothing of the wallet. A story that passes on the loopback
proves what a user meets on a host where the card is a file and the codes enter by a line of
the console. Only a run on the board speaks of the board, and the last one is of 2026-12-10:
nothing that reached `main` since has run there.

## The look of the screens: outside the gate

What the two firmwares draw is compared by `tools/visual.py`
(`docs/visual-parity.md`), a tool for review since 2026-12-26: it captures every screen
of the stories on both executors, measures the differences, names a class for each screen,
clusters the differences by cause and lays them out for a decision. It judges nothing: it
is not in the gate, it accepts no divergence, and its self-check
(`tools/visual.py self-check`) runs by hand, and since the second generation the causes it
names are held against screens whose answer is known (`tools/visual.py calibrate`, 11 cases).
Its unit tests (`tools/visual/test_visual.py`, 58) are not in the gate — the environment
`requirements.txt` makes has none of the three libraries of `tools/visual/requirements.txt` —
and run on the hosted judge since 2027-01-02 (the eighth step of
`.github/workflows/hosted-oracle-free.yml`).
The findings of its first run are in
`docs/research/experiments/2026-12-26-visual-parity-first-run/`, and what the second generation
added and measured in `docs/research/experiments/2026-12-26-visual-parity-gen2/`.

## The journeys

The stories replay recorded steps. The journeys (`rust/board/tools/journey.py`) do what a
user does, and judge the result from outside the device: the host derives the same key with
its own BIP-39 and BIP-32, reads the code on the panel with `zbarimg`, and a private Bitcoin
Core in regtest mines what the device signed.

| journey | what it does |
|---|---|
| `identity` | asks the device what image it runs, and holds it to the image that was written |
| `recover`, `words24`, `passphrase` | recover a key from 12 and from 24 words, with a passphrase; the fingerprint and the xpub are the host's own |
| `generate` | make a key on the device, and find it again from the words |
| `export`, `export-more`, `derivation` | the master public keys on the panel as codes, read back by the host |
| `register`, `session` | register the wallet the host sends; lock and unlock; receive a PSBT by the wire, read it, confirm, and let Core mine the signature |
| `reset`, `again` | after a reset, the device returns to the PIN pad with no key loaded and refuses the host until the PIN is entered; `again` generates a second distinct key |
| `--probe slide` | a review longer than two screens, slid by the console and read from the framebuffer |
| `card` (with `--card`) | what the card holds: one save of each kind written to a FAT image, read back with the DOS tools (`sdcard.py`), and compared byte for byte against the legacy |
| `sd-host` (with `--card`, or `--probe sd-host`) | the card as a host: the file list, the review, the signed file read back with the DOS tools |
| `power-cycle` (with `--card`, or `--probe power-cycle`) | the device is stopped abruptly (`SIGKILL`) and started again on the same card and flash image: asks once for the PIN set before (`--flash`, #384), refuses the host until then, keeps wallets from the host (#345), wallets made on the device (#374) and the device label on the card, and mines a signature with Core. Passes whole (`KNOWN` is empty; `FIXED["power-cycle"] = "#384"`) |
| `--journey qr-sign` | a signature by the camera, in the three code forms of the legacy (over the console, or through `--via scanner` since #379) |
| `--journey usb-sign` | a signature by the wire: a PSBT in, the review on the panel (refused once, then confirmed), the signed transaction back on the wire, and Core mining it |

Twelve of twelve passed on the board on 2026-12-10 (tier D, milestone 1); on the loopback
with `--card`, fifteen of fifteen pass (including `card`, `sd-host`, and `power-cycle`;
`KNOWN` is empty).

## The ledger

What is owed is written down, and read from the tree:

- `port/ledger.json` is the hand-written half: 29 security invariants with the test that is
  their proof, 53 divergences from the legacy (37 open, 16 closed, including
  `DIV.qr-code-drawn-once` closed by #315 and `DIV.mnemonic-spaces` closed under D21), the
  runs of the tiers, the journeys.
- `tools/obligations.py` makes the other half from the tree: `port/obligations.json` and
  `docs/coordination/OBLIGATIONS.md`. Read from the tree on 2026-12-30, at the head of the
  change for #608, on `main` at `dca3eca` (after #596, #601 and #602): 376 owed (366 open,
  10 in course), none waived, in 152 work units. By kind: 97 transitions, 85 stand-ins, 46
  rows of the port map, 45 items of the legacy, 32 states, 37 divergences, 14 renderer rows,
  8 host commands, 7 invariants, 5 capabilities.

A pull request that moves what the ledger reads writes it again
(`tools/obligations.py --write`); the gate refuses a ledger that is not what the tree gives.
Nobody closes a row of their own work by hand: a note says `in course` (with who) or
`waived` (with a reason and who), and the tree says `done` by no longer giving the
obligation.

## Where the stories do not reach

Read from `tools/coverage.py` and `tools/status.py` at `2dafb20`:

- **Transitions**: 162 of 335 fired by a story. 71 need hardware fixtures (a card in the
  slot, a scanner, a finger); of the 188 a simulator can reach, 131 are fired (69.7 %).
- **States**: 87 of 114 seen (76.3 %); 28 can be reached on hardware only.
- **Host commands**: 9 of 18 exercised (`docs/capabilities.md` says which).
- **Port map** (`port/map.json`): 108 of 154 rows done (states 79 of 114, menus 20 of 22,
  commands 9 of 18); 45 have no test; 1 has no UI element; 12 of the done rows are done on a
  stand-in.
- **The legacy map** (`spec/legacy-map.json`): of 52 items of the legacy's user experience
  (47 until 2026-12-16, #442: the five apps named `App` were one item, and a host command was
  no item's), 7 are ported, 33 stubbed, 7 specified, 5 missing; 23 of 23 screen templates are
  rendered completely (`port/rendered.json`, D20).
- **The screens of the legacy** (the block `screens` of the map, since 2026-12-16, #442): of the
  163 calls of the legacy that open a screen, 89 are reached by a story, 31 are specified, 8 are
  cited with no state for the screen, 12 are uncited, 11 are the GUI layer's own implementation
  and 12 are Liquid (out of the build, D14). 29 are loaders, 12 of those in the build without a
  state of the spec. Of the 84 calls that pass literal words, 73 agree with a state or a menu of
  the spec and 11 do not.

These are counts of what the stories reach, not of what is built: a screen can be built and
tested by the tests of a crate, and count as not reached because no story walks through it.

## Run a tier by hand

The commands a lane may run. Every cargo build goes through `heavy`, with a target directory
of its own (`docs/development.md`).

```
# tier A, without the gate: the stories in the spec model, and the coverage
.venv/bin/python tools/validate_spec.py
.venv/bin/python tools/coverage.py
tools/netns-exec .venv/bin/robot --pythonpath python --outputdir build/robot-spec tests/robot/generated

# the tests of the two workspaces (steps 10 and 11 of the gate)
(cd rust && heavy cargo test --locked --offline)
(cd rust/board && heavy cargo test --locked --offline --target x86_64-unknown-linux-gnu \
    -p specte-card -p specte-device -p specte-render)

# tier C: every story on the loopback, as the gate runs it (step 15)
(cd rust/board && heavy cargo build -q --locked -p specte-device --example loopback --target x86_64-unknown-linux-gnu)
.venv/bin/python rust/board/tools/sdcard.py make build/loopback-shadow/card.img --size 8
tools/netns-exec .venv/bin/python rust/board/tools/loopback_shadow.py \
    --loopback build/cargo-target/x86_64-unknown-linux-gnu/debug/examples/loopback \
    --sd build/loopback-shadow/card.img --gate-dir build \
    --stories spec/stories/*.json --shards 4 --pacing events --out build/loopback-shadow
    # --stories is every story file by default; --base-port is the first port tried for a
    # console: on a shared host take one of your own

# the journeys on the loopback, with the real wallet
(cd rust && SPECTE_LOOPBACK=<the loopback built for the host> \
    ../.venv/bin/python board/tools/journey.py --loopback --real --out build/journey)
```

Tier D is the owner's: the board is flashed and run through `rust/board/tools/hw_worker.py`,
and no device is touched without the owner's word for that action. The reports of the two
runs that were made are under `docs/research/experiments/2026-12-10-m1-on-the-image-of-main.md`
and `docs/research/experiments/2026-12-10-m2-story-suites-on-the-board.md`.

## Last recorded full gate and nightly checks on `main` `2dafb20` (2026-12-14)

Recorded from `tools/land.sh gate 402` (the landing of #402, merged at `11:54:54Z` as
`2dafb20`; evidence on #402 comment `7697871964` and #50 comment `7697980466`). Nothing ran
on a board.

| what | result |
|---|---|
| `tools/regen.py --check` (chain: `spec -> rendered -> robot -> gate run -> port map -> legacy map -> obligations`) | PASS (7 checks passed) |
| `cargo test` in `rust/` (step 10 of the gate) | 2,933 passed in 48 targets, 0 failed |
| `cargo host-test` in `rust/board/` (step 11) | 293 passed, 0 failed, 1 ignored (`write_the_file` generator in `rust/board/render/tests/rendered.rs`) in 24 targets |
| firmware check (step 12, `thumbv7em-none-eabihf`, default with wallet) | PASS |
| Robot `spec`, `legacy_sim`, and `loopback` (steps 8, 14, 15) | 110 of 110 passed on each of the three executors |
| fast tests of the tools (step 17) | 64 files, 64 ok, 0 failed; 810 tests, 808 passed, 2 skipped by a test (`test_qr_evidence.py` optional legacy `embit`, `test_javacard_seat.py` bench host lease) |
| nightly runbook checks on the same gated union (`2026-12-14T11:32–11:47Z`) | nightly suites 60 of 60 on each of `spec`, `legacy_sim`, and `loopback`; `NIGHTLY_TOOLS` 3 files, 73 of 73 passed |

Historical baseline runs recorded earlier (not re-run on `2dafb20`):

- **2026-12-10 (tier D, board `cd4e6de`)**: twelve of twelve journeys on the board; 96 of 101
  stories passed, 5 skipped for want of a card in the slot.
- **2026-12-12 (tier B `6187762`, tier C `e003f7a`)**: 169 of 169 stories on the former Slint
  simulator with the real wallet and twice on the loopback with a card image.
- **2026-12-13 (documentation run on `541ae52`)**: `qr-sign` (0 of 52 checks failed),
  `usb-sign` (14 of 14 checks), `recorded` over console (38 of 38 stories, 253 steps), and
  the initial panel frames of `docs/workflows.md`. Two defects surfaced in that run were
  fixed on `main` since: `Select a file` now draws file buttons and `- NO FILES` (#341/#371,
  `docs/research/experiments/2026-12-13-sd-select-file/`), and the tests of the tools now
  run in the gate (#342/#382).
- **2026-12-14 (`power-cycle` and `--via scanner`)**: `journey.py --loopback --real --card`
  passed 15 of 15 journeys including `power-cycle` (36 checks, `KNOWN` empty) on `efad1b9`
  (#384, `docs/research/experiments/2026-12-14-keystore-flash-loopback/`); `qr-sign --via
  scanner` passed all three QR forms (58 checks) at `564de04` (#379).
- **2026-12-16 (the hardware campaign of #426, on the board)**: through the worker of the board, on
  the STM32F469I-DISCO: the twelve journeys 12 of 12 (56 checks) on `e4e4cf3` and three times on
  `0b6e38e` (36 of 36, 168 checks); the suites `recorded` (35 passed, 3 skipped) and `edges` (57
  passed, 2 skipped) once on `e4e4cf3` and twice on `0b6e38e`, and `wallet_types` 4 passed twice,
  none failed (the skipped need an SD card); the seven journeys of the card with `--port` 7 of 7
  (25 checks) on `190f1b2` with `satochip`, five rounds three times (30 of 35 without the reset of
  #444, then 35 of 35 twice). Three defects of the tools found and corrected: #436, #443, #444
  (`docs/research/experiments/2026-12-16-hardware-campaign-426/`).

Since 2026-12-14 (#342/#382, `docs/coordination/DECISIONS.md` D17), the tests of the tools
run in the gate and nightly, each file alone, and every `test_*.py` of `rust/board/tools/`,
`tools/` and `python/` is in one of three places:

- the gate's, step 18: the list `tools_tests` of `tools/gate.sh`, 67 files (53 `test_*.py` of
  `rust/board/tools/`, `tools/differential/`, `tools/specgen/` and `tools/`, and 14
  `tools/test_*.sh`), 880 tests (878 passed, 2 skipped by a test) at `671252f4`, read by the
  gate of #508; the files that joined are the two of the differential tool
  (`tools/differential/`): `test_orchestrator.py`, and `test_orchestrator_run.py`, which asks
  a fixed handful of cases of every kind of the port and of the device (the driver, which the
  step of cargo builds, and the oracle). A file goes in the list when the worst of three runs
  alone is under thirty seconds (`TOOLS_TEST_SECONDS`; the reason is in the script), and never
  by a glob. Two files joined on 2026-12-19, on the word of the owner given for them ("you can
  decide", to the lane that reported them; the lane `reader/place-loopback`):
  `rust/board/tools/test_vsatochip_runner.py` (17 tests, 2.1 s / 2.1 s) and
  `rust/board/tools/test_trusted_reader_library.py` (2 tests, 0.1 s / 0.1 s) — the list is 69
  files, 899 tests (897 passed, 2 skipped by a test). On 2026-12-30, on the owner's word for
  #607, `rust/board/tools/test_wasm_emulator.py` joined with the token `wasm` (21 tests: 3 s on
  the tree alone; 41 s to 95 s where the step "wasm:" built the glue, the whole story suite on
  the module dominating; 150 s was seen on a host that carried other builds, over the limit of
  the step for a file) and `tools/test_gate_wasm_step.sh`, the step alone (15 cases) — the list
  is 71 files.
- the nightly's: the list `NIGHTLY_TOOLS` of `tools/supervisor.py`, 2026-12-14:
  `rust/board/tools/test_usb_wire.py` (195 s to 200 s), `rust/board/tools/test_scanner_sign.py`
  (31 s to 36 s), `tools/research/test_mutate_model.py` (51 s to 65 s).
- in neither, and named here: `tools/test_harness_confirm.py` (5.7 s), red in one of three runs
  under a load of one busy process per CPU (`test_two_taps_when_the_device_shows_two_screens`: no
  popup screen came within 2.0 s) and green in three at rest, until its wait is no bound of the
  clock; the six `tools/rewrite-harness/tests/test_*.py`, which need pytest, not in the
  interpreter of the repository, and belong to a tool deferred by D14; the six
  `tools/rewrite-harness/examples/**/test_*.py`, the worked examples of that tool and the inputs
  of its tests; `rust/board/tools/test_console.py` (0.04 s) and `rust/board/tools/test_satochip_journey.py`
  (0.1 s), in the tree since #443 and #444 and both well under the bound, whose lines for the list of the
  gate wait for the owner's word: the list is a file of D1, and the window that added them does not change
  it (#426) — the word of 2026-12-19 was for the two files above, not for these two;
  `tools/test_lanes.py` (0.8 s, the worst of three runs on 2026-12-30), in the tree since #588
  and well under the bound, whose line for the list of the gate waits for the owner's word for
  the same reason (the list is a file of D1, as for the two above); it is run by hand,
  `.venv/bin/python tools/test_lanes.py`; `tools/visual/test_visual.py` (58 tests; 52.8 s to
  54.1 s alone in three runs on x280 under the load of other sessions, 32.0 s in a fourth on a
  quieter one; read at `bb48f59`, 2027-01-02), in the tree since #565: the environment
  `requirements.txt` makes carries none of `scipy`, `scikit-image` and `pixelmatch`, which
  `tools/visual/requirements.txt` names and the file needs (in that environment the file ends at
  its import, saying so), and on x280 its time is over the bound of the list besides (on the
  hosted runner the file took 5.1 s and the whole step 12 s: the run of #678, 2027-01-02); since
  2027-01-02 it runs on the hosted judge, the eighth step of
  `.github/workflows/hosted-oracle-free.yml`, which installs the three first. `python/`
holds no `test_*.py`.

What a file needs of the host is said after its name in the list: `loopback` is the binary step 15
builds (skipped, with the reason, in the modes that build none), `oracle` the checkout step 13
names (skipped in mode `quick`). Three tests are skipped by their own file on a host without the
fixture, and the line of the gate says so with the reason: `test_qr_evidence.py` has one that
needs a Python with the legacy's `embit` (`SPECTER_QR_EMBIT_PYTHON`), `test_javacard_seat.py`
one that needs the bench host (`SPECTE_VCARD_SEAT=1`), and `test_usb_wire.py`, in the nightly,
one that needs `pyserial` and `hwilib`: the nightly counts that skip as red.

## Reading a claim in a report

A report under `docs/research/experiments/` says the commit it was made at, what ran, and
what did not. It is history: it is not rewritten when the tree moves. To know whether
something is true now, go to what computes it (`tools/status.py`, `tools/obligations.py`,
`tools/timings.py`) or to the test that proves it, never to a report or to a page like this
one.
