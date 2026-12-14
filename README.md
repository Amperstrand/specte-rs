# specte-rs

A Rust port of the [specter-diy](https://github.com/Amperstrand/specter-diy) hardware
wallet whose behaviour is indistinguishable from the legacy MicroPython firmware to a user:
same screens, same texts, same flows, same host protocol. specter-diy is the first project
to prototype a general method (see `docs/framework.md`): extract an existing firmware's UX
into a machine-readable spec, then build the replacement against that spec with the same
tests on both sides. Krux and SeedSigner are deferred until the Specter-DIY port is complete
(`docs/coordination/DECISIONS.md`, D14).

It runs today, with the real wallet behind it: as the firmware of the STM32F469I-DISCO
board, and as the same device application on a computer, in a desktop window and as a
device that is all console. A user sets a PIN, makes or recovers a key, registers wallets a
host sends, and signs a transaction after reading it whole on the panel. On a host the
request arrives from a card that is an image in a file, by a code on the `qr` line of the
console, or by the wire; on the board, by the card.

Pixel identity is not a goal. Same text and same UX with a different rendering toolkit is the
target (`docs/parity.md`). Since 2026-12-12 (`docs/coordination/DECISIONS.md`, D11) the one
renderer is `embedded-graphics` (`specte-render`); Slint is deferred to a later pass.

Private while it is a research project. The behaviour mirrors specter-diy (MIT); the spec and
screen frames are derived from it and would be published under the same license.

Two documents say where the work is going: `docs/playbook/README.md` is the programme (eleven
parts, what each owns, what done means, and a status log); `docs/research/mission.md` is the
standing research mission, with its registry in `docs/research/registry.json`.

## What this is, and what it is not

An experiment in agentic porting, and in auditing a project by reimplementing it: an agent reads a
wallet firmware that exists and rebuilds it on a Rust backend, and the rebuild is the audit. The
question is whether the behaviour of a shipped wallet can be captured as data, mirrored on another
stack and held equal to the original, and whether tooling can keep the mirror in step as the
upstream project moves.

- **A mirror, not a fork.** The upstream repository is read and never changed; nothing of it is
  carried into this tree. What is mirrored is the user's experience of the original: the screens,
  the texts, the flows and the host protocol, as closely as the Rust stack allows. Pixel identity
  is not a goal.
- **One backend, several faces.** The intent is that a feature flag chooses which wallet a build
  mirrors (`specter-diy` first and alone until its port is complete; `krux` and `seedsigner`
  only afterward, D14), so that a build boots into the one it was made for.
- **Nothing of our own where the ecosystem has it.** Crypto and primitives come from the crates the
  Rust wallet ecosystem uses in production;
  `docs/research/experiments/2026-12-09-rust-wallet-ecosystem.md` says who uses what. What is
  written here is the behaviour of the wallets mirrored, their screens, flows, checks and answers;
  a cipher, a signature, a hash or a codec is taken from a crate, and when it is not, an issue on
  this repository says why. Mocks and stand-ins in tests are fine.
- **In step with upstream.** A change upstream is followed through what generates the maps and the
  stories, with a prompt, a skill or an agent where that is the cheaper way, and never by hand on
  a generated file.
- **Proven where it runs, and where it is quick.** The same build runs on a computer, in the
  simulator or a virtual machine, so that iteration is fast; and on real hardware in the loop, with
  the camera and the QR codes, the screen and a card reader (PC/SC), so that what passed on the
  computer is shown on the device too.

**This is not a wallet to use on mainnet.** It is research: no secret of value belongs on any
build of it.

## Quick start

```
uv venv .venv --python /usr/bin/python3 && uv pip install --python .venv/bin/python -r requirements.txt
export CARGO_TARGET_DIR=$PWD/build/cargo-target
cd rust/board && heavy cargo host-run -p specte-device --example window -- regtest --scale 1
```

A window of 480 by 800 opens, the pixels of the panel of the board; the mouse is the finger.
`docs/workflows.md` continues from there: a key, a wallet, a signature by the card with
Sparrow, a signature by the camera. `docs/development.md` has the rest of the commands.

The menu of the device with a key, as the renderer drew it on a loopback on 2026-12-13 (a
frame of the panel, not a photograph of the board):

<img src="docs/images/main-menu.png" alt="The menu of the device with a key" width="240">

## What runs today

| where | what | what proves it |
|---|---|---|
| the board | the firmware (`rust/board/firmware`), for the STM32F469I-DISCO | the twelve journeys, 12 of 12, on the image of `main` at `cd4e6de` (2026-12-10); the story suites on the same bytes: 96 pass, 0 fail, 5 skipped for want of a card |
| a desktop window | the same application, `examples/window.rs` | its tests; pixel for pixel what the loopback draws |
| the loopback | the same application, all console, the real wallet, a card that is an image in a file | every story, 169 of 169; the journeys; Sparrow end to end |
| the simulator | `rust/sim`: the Rust model behind the Slint window | no leg of the gate since 2026-12-13; 169 of 169 stories with the real wallet on `6187762` (2026-12-12) |

One device application (`specte-device::Session`) runs on the board, in the window and on the
loopback; only what it is given differs. `docs/architecture.md` shows the parts.

**What reached `main` after 2026-12-10 has run on a host and on no board.** `docs/capabilities.md`
says for each thing a user can do what proves it and what does not.

## Method

Everything is data in `spec/`. The same generated Robot suites run against every executor:

| executor | what it is | judged by |
|---|---|---|
| `spec` | pure-Python interpreter of the spec (`python/specter_harness/spec.py`) | the generated suites replay in the model |
| `legacy_sim` | the real legacy firmware (MicroPython unix port + LVGL 6) under instrumentation, run from the bytecode frozen into its unix build: the oracle | the same suites, on a private network namespace |
| `rust_sim` | `rust/sim`: Rust navigation core (`rust/model`) + Slint renderer, same snapshot protocol | by hand only; in no gate, no nightly run and no ladder since 2026-12-13 |
| `loopback` | `rust/board/device/examples/loopback.rs`: the device application itself on a host, the real wallet, a card in each | the same stories, on four loopbacks at once (`rust/board/tools/loopback_shadow.py`) |
| `serial` | the STM32F469I-DISCO board over its console (`tools/run_stories.py`, `rust/board/tools/journey.py`) | by hand, when the owner runs the board; not in the gate |

The legacy simulator runs the application from the bytecode that `mpy-cross` froze into its unix
build, the compiler of the device's image, so that nothing depends on which compiler the two targets
got. A binary whose frozen bytecode is not what its source tree builds is refused (rebuild it with
`make unix`); `SPECTER_LEGACY_CODE=source` compiles the tree at run time instead, as every run did
before 2026-12-08 (the two compilers order a menu differently where the application builds an
`OrderedDict` from a dict literal, IMP-034). `SPECTER_LEGACY_BOOT=<boot.py of the device>` gives
the simulator the version, the bootloader lock and the build type that file injects on the device;
without it the simulator reports `unknown`, `unix` and unlocked, as the project's own simulator does.
`SPECTER_LEGACY_SD=absent` takes the card out of the simulator, as the bench board has none: a
story then ends as skipped before its first step that needs a card, as it does on the board
(IMP-035); without it the simulator always has a card, as the project's own simulator does.

`tools/gate.sh` runs the first three executors and the loopback, and refuses a stale spec, suite,
map or ledger (`quick` leaves out the legacy simulator and the loopback). Its leg on the legacy
simulator runs on up to four Robots at once, each in a netns of its own (`tools/robot_shards.py`,
#186): one output stands for them all, and it is written only when every story of the suites ran
exactly once. `docs/verification.md` lists the sixteen steps and the four tiers of evidence
(A: the gate; B: the simulator with the real wallet; C: the loopback; D: the board).
`tools/status.py` prints the current numbers of each executor and each map; the counts in this
file are dated and go stale, that tool does not. `tools/timings.py` says what the last gate run
cost in time, read from the run's own files: every executor, its slowest stories and keywords, and
`cargo test`; `--record FILE` keeps one line per run, and `--against FILE` names what got slower
since the last line.

The unit of parity is the **snapshot** (template, title, note, message, labels, buttons). The
legacy firmware emits it, the spec model produces it, the port renders it. `port/map.json` links
every spec row to the Rust module that implements it and the stories that prove it;
`tools/gen_port_map.py` writes its rows from the stories' replay and the last gate run,
so a row is done only when a story that passed on every executor exercises it.
`spec/legacy-map.json` is the map of the other side: `tools/legacy_map.py` says for every
legacy screen, app and menu whether it is ported, stubbed, specified, hardware-only or missing.

The recording crawler (`tools/crawl_legacy.py`) walks the legacy firmware like a user and turns
what it records into stories (`spec/stories/recorded.json`). A recorded path the spec model
cannot replay is a wrong or missing spec row: those stay in
`build/crawl/legacy_sim/mismatches.json` until the spec is fixed.

`port/ledger.json` and the ledger that `tools/obligations.py` writes from it
(`docs/coordination/OBLIGATIONS.md`) hold what is still owed: the security invariants with the
test that is their proof, the differences from the legacy, and every row nobody has proven yet.

## Layout

     spec/                 single source of truth (never edit generated files)
       theme.json          colors, fonts, metrics, LVGL symbol code points
       screens.json        23 layout templates (widget trees with boxes)
       menus.json          22 menus with guards and source citations
       flows/*.json        114 states, 335 transitions, host commands, signing pipeline
       stories/            user stories = the acceptance suite (hand-written, recorded, divergences; edge stories for the nightly tier)
       legacy-map.json     the UX map of the legacy firmware (generated by tools/legacy_map.py)
       legacy/             AST inventory and strings of the legacy tree
     rust/                 the workspace built for the host
       model/              Rust interpreter of the spec + the toolkit-neutral view model; builds without `std` too
       wallet/             BIP-39 and BIP-32 keys, descriptors, the signing of a PSBT
       crypto/             the real wallet behind the model's `Crypto` seam
       qr-encode/          the three QR forms of the legacy, encoded and decoded
       smartcard/          the data format of the legacy applet, a keystore, a virtual card
       satochip/           the Satochip applet: the key on a card, T=1 over a line, a host tool (docs/satochip.md)
       sim/                specte-sim: navigation + Slint renderer + snapshot protocol
     rust/board/           the workspace built for the board, and for the host where it can
       card/               the card: a FAT volume over a block device (no_std)
       device/             the session engine, and its two examples for a host: window, loopback
       render/             embedded-graphics: the one renderer
       firmware/           specte-board: the firmware of the STM32F469I-DISCO
     python/specter_harness/  Robot library, spec model, device session, image comparison
     tests/robot/generated generated suites (regenerate, never hand-edit)
     tests/robot/nightly   the edge stories, outside the gate
     tests/baselines/      golden screenshots of the legacy simulator
     port/map.json         spec row -> Rust module -> proving stories (generated)
     port/ledger.json      invariants, divergences, runs and journeys (the hand-written half of the ledger)
     port/obligations.json what is owed, generated from the tree and the ledger above
     tools/                validators, generators, compiler, crawler, legacy simulator tap, gate, status
     tools/research/       the registry tools, the firmware tracer, story coverage and amplification
     tools/supervisor.py   drives one work unit at a time through an agent; the gates are the only judge
     docs/                 guides (capabilities, workflows, architecture, verification, development),
                          framework, parity, research notes, spike results, agent briefs
     docs/coordination/    the runbook, the decisions in force, the milestones, the generated status
     docs/images/          real screen frames rendered by specte-render (480x800, from the loopback)
     docs/playbook/        the programme: its parts and their state, a status log, the feasibility and roadmap reports
     docs/research/        the standing research mission, its registry, and the experiments' evidence

## Commands

     uv venv .venv --python /usr/bin/python3 && uv pip install --python .venv/bin/python -r requirements.txt
                                                      # the virtualenv every command below runs in
     export CARGO_TARGET_DIR=$PWD/build/cargo-target # never the shared target directory of the host

     PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/status.py   # the numbers of every executor and map
     .venv/bin/python tools/compile_spec.py          spec -> rust/model/spec.json (--check in CI)
     .venv/bin/python tools/gen_robot.py             stories -> tests/robot/generated (--check in CI)
     .venv/bin/python tools/validate_spec.py         integrity + story replay in the model
     .venv/bin/python tools/coverage.py              what the stories actually exercise
     .venv/bin/python tools/port_map.py              progress of the Rust port
     .venv/bin/python tools/legacy_map.py            the UX map of the legacy firmware
     .venv/bin/python tools/gen_port_map.py         port/map.json rows from the last gate run
     .venv/bin/python tools/timings.py              what the last gate run cost in time (--record, --against, --board)
     python3 tools/research_registry.py summary      the research registry: items, experiments, questions
     .venv/bin/python tools/regen.py --check         the chain spec -> suites -> gate run -> maps -> ledger, in step

     cd rust && heavy cargo test --locked --offline            # the Rust workspace (the gate runs it too)
     cd rust/board && heavy cargo host-test --locked --offline # the crates of the board, on the host
     cd rust/board && heavy cargo host-run -p specte-device --example window -- regtest --scale 1
     cd rust/board && heavy cargo build --release --locked -p specte-board --target thumbv7em-none-eabihf --features wallet

     tools/netns-exec .venv/bin/python tools/crawl_legacy.py crawl --seconds 1500   # record
     .venv/bin/python tools/crawl_legacy.py stories --max 40   # recording -> suite + work list
     .venv/bin/robot --pythonpath python --outputdir build/robot-spec tests/robot/generated
     tools/netns-exec .venv/bin/robot --pythonpath python \
         --variable SPECTER_TARGET:rust_sim tests/robot/generated   # the simulator: no leg of the gate since 2026-12-13
     .venv/bin/robot_shards.py plan tests/robot/generated   # how the gate's legacy leg deals the stories on Robots

`tools/gate.sh` is the judge of a landing: the coordinator runs it on a pull request
(`tools/land.sh`), a lane never runs it on its own work. The simulators run in a private
network namespace (`tools/netns-exec`): GUI port 8787, USB port 8789. The legacy simulator
needs the legacy tree at `/root/src/specter-diy` (unix build).

## Where it stands (2026-12-13)

Numbers from `tools/status.py` and `tools/obligations.py` at `main` `541ae52`; the last full
gate, on the tree of that commit, passed on 2026-12-13 at 07:53:44Z (the landing of #337).

- **The device runs, on a host, end to end.** Every one of the 169 stories passes on the
  loopback with the real wallet (tier C, on `e003f7a`) and on the simulator with the real
  wallet (tier B, on `6187762`), both on 2026-12-12. 109 stories are proven in the gate on
  the three simulators (tier A); 60 are not, and 83 pass at tier A through a stand-in, the
  recorded answers of the spec.
- **The board.** Milestone 1 is met (#53, closed 2026-12-10): the twelve journeys pass on the
  board, from an image of `main` with the wallet. Of the story suites on the board, 96 pass,
  5 were skipped for want of a card in the slot, and 68 stories have not run there. No run on
  a board is recorded after 2026-12-10.
- **The wallet is real.** `rust/wallet` (BIP-39 and BIP-32 keys, descriptors, PSBT signing)
  and `rust/crypto` are on `main`: 1,357 descriptor vectors and 515 signing vectors pass, and
  thirteen transactions were answered byte for byte as the legacy oracle answers them.
- **Parity on the simulators.** Of 335 transitions, 160 are fired by a story (130 of the 188
  a simulator can reach; 71 need hardware fixtures). Of 114 states, 86 are seen (28 on
  hardware only). 9 of the 18 host commands are exercised by a story.
- **Port map** (generated by `tools/gen_port_map.py`): 106 of 154 rows done, that is states
  78 of 114, menus 19 of 22 and host commands 9 of 18; 47 rows have no test and 1 has no UI
  element. The UX map counts 7 of 47 legacy items ported, 29 stubbed, 5 specified and
  6 missing.
- **Rendering.** `specte-render` (embedded-graphics) draws for the firmware, the window and
  the loopback from one framebuffer. The Slint window (`rust/sim`), the first Rust executor,
  still renders all 23 templates.
- **The ledger.** 370 obligations are owed (362 open, 8 in course), none waived: among them
  29 open divergences from the legacy and 6 security invariants in course.
- **Not done.** Nothing is kept over a power cycle. On the board, the card and the camera
  have no run: the firmware reads codes through the scanner of the rig since #57 (its part
  of the software, tested on the host), and it has no driver for USB (milestone 4, #57, is
  the scanner rig). Taproot, Liquid and `set_mnemonic` are not in this build (D14). The device
  flow sets no fee limit (#289).
- **Next, in order.**
  1. Milestone 2 (#54): both story suites on the board, from the image of `main` with the
     wallet. It needs a card in the slot (#39).
  2. The owner's order of 2026-12-12: the QR decoder and the limits of a fountain code
     (#305), and the loopback as the primary place of verification.
  3. Milestone 3 (#56): an unattended window lands green work on `main`. Milestone 4 (#57):
     the rig of the scanner.
  4. Krux and SeedSigner as the next targets, when the port of Specter-DIY is complete.

## Read next

- `docs/capabilities.md`: what a user can do, and where each thing is proven.
- `docs/workflows.md`: the quick start, Sparrow by the card, a signature by the camera.
- `docs/architecture.md`: the parts and how they meet.
- `docs/verification.md`: the gate, the four tiers, the ledger.
- `docs/development.md`: the commands of a session.
- `docs/framework.md`: the method. `docs/parity.md`: what "the same device" means.
- `docs/coordination/README.md`: how a lane claims, lands and ends.
