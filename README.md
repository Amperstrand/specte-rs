# specte-rs

Research project: a Rust re-implementation of the [specter-diy](https://github.com/Amperstrand/specter-diy)
hardware wallet whose behaviour is indistinguishable from the legacy MicroPython firmware
to a user: same screens, same texts, same flows, same host protocol. specter-diy is the first project
to prototype a general method (see `docs/framework.md`): extract an existing firmware's UX into a
machine-readable spec, then build the replacement against that spec with the same tests on both
sides. Krux and SeedSigner are deferred until the Specter-DIY port is complete
(`docs/coordination/DECISIONS.md`, D14).

Pixel identity is not a goal. Same text and same UX with a different rendering toolkit is the
target (`docs/parity.md`). Since 2026-12-12 (`docs/coordination/DECISIONS.md`, D11) the primary
UI renderer is `embedded-graphics` (`specte-render`); Slint is deferred to a later pass.

Private while it is a research project. The behaviour mirrors specter-diy (MIT); the spec and
wireframes are derived from it and would be published under the same license.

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

## Method

Everything is data in `spec/`. The same generated Robot suites run against every executor:

| executor | what it is | judged by |
|---|---|---|
| `spec` | pure-Python interpreter of the spec (`python/specter_harness/spec.py`) | the generated suites replay in the model |
| `legacy_sim` | the real legacy firmware (MicroPython unix port + LVGL 6) under instrumentation, run from the bytecode frozen into its unix build: the oracle | the same suites, on a private network namespace |
| `rust_sim` | `rust/sim`: Rust navigation core (`rust/model`) + Slint renderer, same snapshot protocol | the same suites |
| `serial` | the STM32F469I-DISCO board over a test console (playbook parts 06, 07 and 11) | planned |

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

`tools/gate.sh` runs the first three and refuses a stale spec, suite or map (`quick` leaves out
the legacy simulator). Its leg on the legacy simulator runs on up to four Robots at once, each
in a netns of its own (`tools/robot_shards.py`, #186): one output stands for them all, and it
is written only when every story of the suites ran exactly once. `tools/status.py` prints the
current numbers of each executor and each
map; the counts in this file are dated and go stale, that tool does not. `tools/timings.py` says
what the last gate run cost in time, read from the run's own files: every executor, its slowest
stories and keywords, and `cargo test`; `--record FILE` keeps one line per run, and
`--against FILE` names what got slower since the last line. On 2026-12-07 the three
simulators pass the 61 generated stories: 17 hand-written (`legacy_v1`), 38 recorded, 6
divergence stories. The 59 edge stories of `spec/stories/recorded_edges.json` make
`tests/robot/nightly/recorded_edges.robot`, which is not part of the gate. On 2026-12-08 four
hand-written stories join the gate (`spec/stories/wallet_types_v1.json`): the wallet-type menu
with a Taproot, a Nested Segwit, a Legacy and a Multisig key. The type the application recommends
for the key comes first, and with a Multisig key none does; the model computes it from the
derivation (`xpubs.recommended`, set where the key is shown), and the stories list the whole menu,
in its order.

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

## Layout

    spec/                 single source of truth (never edit generated files)
      theme.json          colors, fonts, metrics, LVGL symbol code points
      screens.json        23 layout templates (widget trees with boxes)
      menus.json          22 menus with guards and source citations
      flows/*.json        108 states, 272 transitions, host commands, signing pipeline
      stories/            user stories = the acceptance suite (hand-written, recorded, divergences; edge stories for the nightly tier)
      legacy-map.json     the UX map of the legacy firmware (generated by tools/legacy_map.py)
      legacy/             AST inventory and strings of the legacy tree
    rust/model/           Rust interpreter of the spec + the toolkit-neutral view model; builds without `std` too
    rust/sim/             specte-sim binary: navigation + Slint renderer + snapshot protocol
    python/specter_harness/  Robot library, spec model, device session, image comparison
    tests/robot/generated generated suites (regenerate, never hand-edit)
    tests/robot/nightly   the edge stories, outside the gate
    tests/baselines/      golden screenshots of the legacy simulator
    port/map.json         spec row -> Rust module -> proving stories (generated)
    wireframes/           SVG mockups of every state + gallery (index.html)
    tools/                validators, generators, compiler, crawler, legacy simulator tap, gate, status
    tools/research/       the registry tools, the firmware tracer, story coverage and amplification
    tools/supervisor.py   drives one work unit at a time through an agent; the gates are the only judge
    tools/rewrite-harness/  contract-gated rewrites with a cheap model (own README);
                           dogfood/migration-map.json maps legacy modules, test files and
                           features to the port
    docs/                 framework, parity, research notes, spike results, agent briefs
    docs/playbook/        the programme: its parts and their state, a status log, the feasibility and roadmap reports
    docs/research/        the standing research mission, its registry, and the experiments' evidence

## Commands

    uv venv .venv --python /usr/bin/python3 && uv pip install --python .venv/bin/python -r requirements.txt
                                                     # the virtualenv every command below runs in

    .venv/bin/python tools/compile_spec.py          spec -> rust/model/spec.json (--check in CI)
    .venv/bin/python tools/gen_robot.py             stories -> tests/robot/generated (--check in CI)
    .venv/bin/python tools/validate_spec.py         integrity + story replay in the model
    .venv/bin/python tools/coverage.py              what the stories actually exercise
    .venv/bin/python tools/port_map.py              progress of the Rust port
    .venv/bin/python tools/legacy_map.py            the UX map of the legacy firmware
    .venv/bin/python tools/gen_port_map.py         port/map.json rows from the last gate run
    .venv/bin/python tools/status.py                one status line per executor and map, from the last gate run
    .venv/bin/python tools/timings.py              what the last gate run cost in time (--record, --against, --board)
    python3 tools/research_registry.py summary      the research registry: items, experiments, questions
    tools/netns-exec .venv/bin/python tools/crawl_legacy.py crawl --seconds 1500   # record
    .venv/bin/python tools/crawl_legacy.py stories --max 40   # recording -> suite + work list
    tools/gate.sh                                   all gates (quick = without the legacy simulator)
    .venv/bin/python tools/robot_shards.py plan tests/robot/generated   # how the gate's legacy leg deals the stories on Robots
    tools/netns-exec .venv/bin/robot --pythonpath python \
        --variable SPECTER_TARGET:rust_sim tests/robot/generated

The simulators run in a private network namespace (`tools/netns-exec`): GUI port 8787,
USB port 8789. The legacy simulator needs the legacy tree at `/root/src/specter-diy` (unix build).

## Where it stands (2026-12-07)

- **Parity on the simulators.** The 61 generated stories pass on the spec model, the legacy
  firmware, the Rust model and the Rust binary with the Slint renderer. The numbers come from
  `tools/status.py`.
- **Port map** (generated by `tools/gen_port_map.py`): 91 of 148 rows done, that is states 66 of
  108, menus 17 of 22 and host commands 8 of 18; 56 rows have no test and 1 has no UI element.
  25 states can only be reached on hardware. The UX map counts 6 of 47 legacy items ported,
  30 stubbed, 5 specified and 6 missing.
- **Rendering.** The Slint window (`rust/sim/ui/app.slint`) is generic and data-driven: it holds
  no strings and no theme values; menus, alerts and prompts come entirely from the spec. It draws
  all ten widget types. 19 label rows in 12 templates are not on the screen yet, because the view
  model skips a label whose role is not title, note, message or progress; those rows are the next
  rendering unit. Pixel notes from the earlier spike are in `docs/spikes/pixel-parity.md`
  (reference, not a gate).
- **Bitcoin logic.** A wallet crate with its recorded vectors and a Bitcoin Core check exists on
  the branch `amperstrand/specter-wallet-core` (banked on 2026-12-07). It is not on `main` and
  not wired behind the simulator; that is playbook part 09.
- **Device tier.** One step done: the model crate (`rust/model`) builds without `std` for the
  microcontroller, with the clock supplied by the caller. There is no firmware binary and no
  board support yet. The board is the STM32F469I-DISCO; the way there is playbook parts 06
  (protocol crates), 07 (board support) and 11 (bring-up sessions, with the owner present).
  Host-only spikes of 2026-12-07 measured the pinned Slint and the model as `no_std` firmware
  for that target (`docs/spikes/device-ui-stack.md`). Whether the board runs Slint or a second
  renderer is an open decision.
- **Research.** `docs/research/mission.md` sets eight tracks and experiments A to I;
  `docs/research/registry.json` is their memory, and `tools/research_registry.py check` is the
  gate on its shape. Two experiments are running and keep their evidence under
  `docs/research/exp/`: A traces the legacy firmware's calls under the stories, towards Rust test
  contracts; E amplifies one story mechanically. A daily Hermes wake takes one bounded step and
  opens a pull request.
- **Rewrite harness.** `tools/rewrite-harness/` works from the other side: a cheap model migrates
  the legacy files and tests behind mechanical gates. Its migration map,
  `tools/rewrite-harness/dogfood/migration-map.json`, says per legacy module, test file and
  feature where it is in the port; `docs/research/cheap-model-rewrites.md` has the findings and
  what to try next.
- **Next, in order.**
  1. Decide the device UI stack, then a device crate and the test console protocol (the model
     crate already builds without `std`).
  2. Merge the wallet crate, then wire it behind the simulator.
  3. The research experiments, by the priority in the registry.
  4. Krux and SeedSigner as the next targets.
