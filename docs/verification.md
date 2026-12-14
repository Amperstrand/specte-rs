# Verification: what proves what, and where

Read at `main` `541ae52`, on 2026-12-13. The numbers are those of `tools/status.py` and
`tools/obligations.py` at that commit; they are dated, and those tools are not.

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
        +--> loopback      the device application on a host        the real wallet, a card in each
        +--> serial        the board                               by hand, owner-gated
```

At `541ae52` there are 169 stories: 53 hand-written, 57 recorded by the crawler from the
legacy firmware, and 59 edge stories that make the nightly suite
(`tests/robot/nightly/`), which is not part of the gate.

## The gate

`tools/gate.sh` is the judge of a landing. The coordinator runs it (`tools/land.sh gate`);
a lane never runs it on its own work. In mode `all` it takes seventeen steps, in this order:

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
| 17 | the fast tests of the tools, each alone | the list `tools_tests` in `tools/gate.sh` (since 2026-12-14, #342): the `test_*.py` of `rust/board/tools/`, of `tools/specgen/` and of `tools/`, and the `tools/test_*.sh`; one line per file (`ok`, `FAILED`, or `skipped, because ...`), judged by the exit status of unittest, its `Ran N tests` line and its last line, under a timeout of 120 s; what each file said is kept in `build/gate-tools-tests.log`, which no tool reads. The step runs in every mode; where the mode gives nothing of what a file needs (the loopback, built in mode `all` only; the oracle, not asked in mode `quick`) the file is skipped, and the log says why |

The gate, the nightly run and the specgen ladder run no leg of `rust_sim`: the `rust_sim`
target was removed from the harness on 2026-12-13, and its crate, `rust/sim`, is deleted (D16).
Steps 13 and 14 are left out in mode `quick`,
and 15 and 16 with them; step 17 runs in each mode, and skips there, saying why, the files that
need what the mode does not give. The last full gate
on the tree of `main` passed on 2026-12-13 at 07:53:44Z, on the tree of `541ae52` (the
landing of #337): 2,882 cargo tests in 42 targets in `rust/`, 247 in 18 targets in
`rust/board/`, and 109 of 109 stories on each of the four executors. What a run cost in time is read by
`tools/timings.py`.

## The four tiers

One suite, four places where it runs. Each tier answers a question the one before could not.

| tier | where | what it answers | at `541ae52` |
|---|---|---|---|
| A | the gate: the spec model, the legacy simulator and the loopback (`specte-sim` until 2026-12-13) | are the screens, the texts and the steps those of the legacy? | 109 of 169 stories proven; 60 are not proven at tier A. 83 stories pass at tier A through a stand-in beyond the key fixture (the recorded answers of the spec): 65 in the gate, 18 in the nightly suite |
| B | the simulator with the real wallet: the loopback (`rust/board/tools/loopback_shadow.py`) since `rust/sim` was deleted (D16); the run recorded at this tier is of the Slint simulator `specte-sim` (`--features wallet`, `SPECTER_WALLET=real`) | does the Rust wallet compute what the story compares? | 169 of 169, on `6187762` (2026-12-12) |
| C | the loopback: the device application itself on a host, the real wallet, a card image in every device | does the application a user meets run the story, end to end, with no stand-in on the way? | 169 of 169, twice, on `e003f7a` (2026-12-12) |
| D | the board, from an image of `main` with the wallet | does it run where the hardware is? | 96 of 169 on the image of `cd4e6de` (2026-12-10); 68 not run at tier D; 5 skipped for want of a card in the slot |

Tier A is read from `port/map.json`: a story proves a row only when it passed on the three
executors of the gate that wrote it. The runs of tiers B, C and D are recorded in
`port/ledger.json` and on the page `docs/coordination/OBLIGATIONS.md`.

**A pass is not more than its tier says.** A story that passes on recorded answers proves
its screens and its steps, and nothing of the wallet. A story that passes on the loopback
proves what a user meets on a host where the card is a file and the codes enter by a line of
the console. Only a run on the board speaks of the board, and the last one is of 2026-12-10:
nothing that reached `main` since has run there.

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
| `reset`, `again` | the device from its start, and nothing kept |
| `--probe slide` | a review longer than two screens, slid by the console and read from the framebuffer |
| `--probe sd-host` | the card as a host: the file list, the review, the signed file read back with the DOS tools |
| `--journey qr-sign` | a signature by the camera, in the three code forms of the legacy |
| `--journey usb-sign` | a signature by the wire: a PSBT in, the review on the panel (refused once, then confirmed), the signed transaction back on the wire, and Core mining it |

Twelve of twelve passed on the board on 2026-12-10 (tier D, milestone 1).

## The ledger

What is owed is written down, and read from the tree:

- `port/ledger.json` is the hand-written half: 28 security invariants with the test that is
  their proof, 38 divergences from the legacy (29 open), the runs of the tiers, the journeys.
- `tools/obligations.py` makes the other half from the tree: `port/obligations.json` and
  `docs/coordination/OBLIGATIONS.md`. At `541ae52`: 370 owed (362 open, 8 in course), none
  waived, in 139 work units. By kind: 99 transitions, 83 stand-ins, 48 rows of the port map,
  40 items of the legacy, 33 states, 29 divergences, 19 renderer rows, 8 host commands,
  6 invariants, 5 capabilities.

A pull request that moves what the ledger reads writes it again
(`tools/obligations.py --write`); the gate refuses a ledger that is not what the tree gives.
Nobody closes a row of their own work by hand: a note says `in course` (with who) or
`waived` (with a reason and who), and the tree says `done` by no longer giving the
obligation.

## Where the stories do not reach

Read from `tools/coverage.py` at `541ae52`:

- **Transitions**: 160 of 335 fired by a story. 71 need hardware fixtures (a card in the
  slot, a scanner, a finger); of the 188 a simulator can reach, 130 are fired (69.1 %).
- **States**: 86 of 114 seen; 28 can be reached on hardware only.
- **Host commands**: 9 of 18 exercised (`docs/capabilities.md` says which).
- **Port map** (`port/map.json`): 106 of 154 rows done (states 78 of 114, menus 19 of 22,
  commands 9 of 18); 47 have no test; 1 has no UI element; 12 of the done rows are done on a
  stand-in.
- **The legacy map** (`spec/legacy-map.json`): of 47 items of the legacy's user experience,
  7 are ported, 29 stubbed, 5 specified, 6 missing.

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

# tier C: every story on the loopback, as the gate runs it (step 16)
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

## A run by hand on 2026-12-13

On the tree of `main` `541ae52`, on the host of the lab, in a worktree of its own, by the
lane of the documentation. Nothing ran on a board.

| what | result |
|---|---|
| `cargo test` in `rust/` (the step 10 of the gate) | 2,882 passed in 42 targets, none failed |
| `cargo test` in `rust/board/` (step 11) | 247 passed in 18 targets, none failed |
| the firmware (step 12) | checked for its target with and without the wallet: both pass |
| the journeys on the loopback, with the real wallet | twelve of twelve pass; fourteen of fourteen with `--card`; `--probe sd-host` passes |
| `--journey qr-sign` | pass, 0 of 52 checks fail |
| `--journey usb-sign` | pass, 14 of 14 checks |
| the suite `recorded` of the harness against a loopback served as a console (`tools/run_stories.py --target serial --console socket://.. --spec <the legacy commit>`) | 38 of 38 stories, 253 steps |
| the tests of the tools (`rust/board/tools/test_*.py`) | 207 of 208 pass, in the 18 files that need neither a board nor a second host; `test_sdcard.py` fails one, #342. Not run: `test_hw_worker.py`, `test_second_host.py`, `test_vcard.py`, `test_build_image.py` |
| `tools/validate_spec.py`, `tools/coverage.py`, `tools/regen.py --check`, `tools/obligations.py --check` | all pass |

The panels of `docs/workflows.md` were taken on that tree. Two things came out of the run
besides the passes: the panel drew no name of a file in `Select a file` (#341; it draws them
since 2026-12-13, `docs/research/experiments/2026-12-13-sd-select-file/`), and the
tests of the tools are not in the gate (#342).

They are since 2026-12-14 (#342, `docs/coordination/DECISIONS.md` D17), each file alone, and
every `test_*.py` of `rust/board/tools/`, `tools/` and `python/` is in one of three places:

- the gate's, step 17: the list `tools_tests` of `tools/gate.sh`, 64 files (the `test_*.py` of
  `rust/board/tools/`, `tools/specgen/` and `tools/`, and the thirteen `tools/test_*.sh`),
  798 unittest tests in 50 files of Python, 109 s of the sum of the medians on 2026-12-14, the
  slowest at 13.3 s. A file goes in the list when the worst of three runs alone is under thirty
  seconds (`TOOLS_TEST_SECONDS`; the reason is in the script), and never by a glob.
- the nightly's: the list `NIGHTLY_TOOLS` of `tools/supervisor.py`, 2026-12-14:
  `rust/board/tools/test_usb_wire.py` (195 s to 200 s), `rust/board/tools/test_scanner_sign.py`
  (31 s to 36 s), `tools/research/test_mutate_model.py` (51 s to 65 s).
- in neither, and named here: `tools/test_harness_confirm.py` (5.7 s), red in one of three runs
  under a load of one busy process per CPU (`test_two_taps_when_the_device_shows_two_screens`: no
  popup screen came within 2.0 s) and green in three at rest, until its wait is no bound of the
  clock; the six `tools/rewrite-harness/tests/test_*.py`, which need pytest, not in the
  interpreter of the repository, and belong to a tool deferred by D14; the six
  `tools/rewrite-harness/examples/**/test_*.py`, the worked examples of that tool and the inputs
  of its tests. `python/` holds no `test_*.py`.

What a file needs of the host is said after its name in the list: `loopback` is the binary step 15
builds (skipped, with the reason, in the modes that build none), `oracle` the checkout step 13
names (skipped in mode `quick`). Three tests are skipped by their own file on a host without the
fixture, and the line of the gate says so with the reason: `test_qr_evidence.py` has one that
needs a Python with the legacy's `embit` (`SPECTER_QR_EMBIT_PYTHON`), `test_vcard.py` one that
needs the bench host (`SPECTE_VCARD_SEAT=1`), and `test_usb_wire.py`, in the nightly, one that
needs `pyserial` and `hwilib`: the nightly counts that skip as red.

## Reading a claim in a report

A report under `docs/research/experiments/` says the commit it was made at, what ran, and
what did not. It is history: it is not rewritten when the tree moves. To know whether
something is true now, go to what computes it (`tools/status.py`, `tools/obligations.py`,
`tools/timings.py`) or to the test that proves it, never to a report or to a page like this
one.
