# specte-rs

Research project: a Rust re-implementation of the [specter-diy](https://github.com/Amperstrand/specter-diy)
hardware wallet whose behaviour is indistinguishable from the legacy MicroPython firmware
to a user: same screens, same texts, same flows, same host protocol. specter-diy is the first project
to prototype a general method (see `docs/framework.md`): extract an existing firmware's UX into a
machine-readable spec, then build the replacement against that spec with the same tests on both
sides. Krux and SeedSigner are the intended next targets.

Pixel identity is not a goal. Same text and same UX with a different rendering toolkit is the
target (`docs/parity.md`). The UI is rendered by Slint first; embedded-graphics can render the
same view model later.

Private while it is a research project. The behaviour mirrors specter-diy (MIT); the spec and
wireframes are derived from it and would be published under the same license.

## Method

Everything is data in `spec/`. The same generated Robot suites run against every executor:

| executor | what it is | status |
|---|---|---|
| `spec` | pure-Python interpreter of the spec (`python/specter_harness/spec.py`) | 23/23 stories |
| `legacy_sim` | the real legacy firmware (MicroPython unix port + LVGL 6) under instrumentation: the oracle | 23/23 stories |
| `rust_sim` | `rust/sim`: Rust navigation core (`rust/model`) + Slint renderer, same snapshot protocol | 23/23 stories (structural); keypads, QR and mnemonic grids not rendered yet |
| `serial` | STM32F469 hardware over the `feature/hil` test console | planned |

The unit of parity is the **snapshot** (template, title, note, message, labels, buttons). The
legacy firmware emits it, the spec model produces it, the port renders it. `port/map.json` links
every spec row to the Rust module that implements it and the stories that prove it;
`tools/gen_port_map.py` writes its rows from the stories' replay and the last gate run,
so a row is done only when a story that passed on every executor exercises it.

The recording crawler (`tools/crawl_legacy.py`) walks the legacy firmware like a user and turns
what it records into stories (`spec/stories/recorded.json`). A recorded path the spec model
cannot replay is a wrong or missing spec row: those stay in
`build/crawl/legacy_sim/mismatches.json` until the spec is fixed.

## Layout

    spec/                 single source of truth (never edit generated files)
      theme.json          colors, fonts, metrics, LVGL symbol code points
      screens.json        23 layout templates (widget trees with boxes)
      menus.json          22 menus with guards and source citations
      flows/*.json        103 states, 246 transitions, host commands, signing pipeline
      stories/            user stories = the acceptance suite (hand-written + recorded)
      legacy/             AST inventory and strings of the legacy tree
    rust/model/           Rust interpreter of the spec + the toolkit-neutral view model
    rust/sim/             specte-sim binary: navigation + Slint renderer + snapshot protocol
    python/specter_harness/  Robot library, spec model, device session, image comparison
    tests/robot/generated generated suites (regenerate, never hand-edit)
    tests/baselines/      golden screenshots of the legacy simulator
    port/map.json         spec row -> Rust module -> proving stories
    wireframes/           SVG mockups of every state + gallery (index.html)
    tools/                validators, generators, compiler, crawler, legacy simulator tap
    tools/rewrite-harness/  contract-gated rewrites with a cheap model (own README);
                           dogfood/migration-map.json maps legacy modules, test files and
                           features to the port
    docs/                 framework, parity, research notes, spike results, agent briefs

## Commands

    uv venv .venv --python /usr/bin/python3 && uv pip install --python .venv/bin/python -r requirements.txt
                                                     # the virtualenv every command below runs in

    .venv/bin/python tools/compile_spec.py          spec -> rust/model/spec.json (--check in CI)
    .venv/bin/python tools/gen_robot.py             stories -> tests/robot/generated (--check in CI)
    .venv/bin/python tools/validate_spec.py         integrity + story replay in the model
    .venv/bin/python tools/coverage.py              what the stories actually exercise
    .venv/bin/python tools/port_map.py              progress of the Rust port
    .venv/bin/python tools/gen_port_map.py         port/map.json rows from the last gate run
    tools/netns-exec .venv/bin/python tools/crawl_legacy.py crawl --seconds 1500   # record
    .venv/bin/python tools/crawl_legacy.py stories --max 40   # recording -> suite + work list
    tools/gate.sh                                   all gates (quick = without the legacy simulator)
    tools/netns-exec .venv/bin/robot --pythonpath python \
        --variable SPECTER_TARGET:rust_sim tests/robot/generated

The simulators run in a private network namespace (`tools/netns-exec`): GUI port 8787,
USB port 8789. The legacy simulator needs the legacy tree at `/root/src/specter-diy` (unix build).

## Status

- Structure parity is proven for 23 stories (16 hand-written, 7 recorded) across the spec model,
  the legacy firmware, the Rust model and the Rust binary with the Slint renderer.
- The Slint window (`rust/sim/ui/app.slint`) is generic and data-driven: it holds no strings and
  no theme values; menus, alerts and prompts come entirely from the spec. Pixel notes from the
  earlier spike are in `docs/spikes/pixel-parity.md` (reference, not a gate).
- The recording crawler found and fixed two spec gaps in its first run (the PIN screen's
  "Next" button, key aliases); five recorded paths still diverge and are the current work list.
- `tools/rewrite-harness/` works from the other side: a cheap model migrates the
  legacy files and tests behind mechanical gates (so far `rng.py` to Rust, with 67
  calls recorded from the legacy module agreeing; `test_basic.py` to a Robot suite
  that passes on the firmware simulator, `test_with_rpc.py` to 12 of its 13 tests).
  Its migration map, `tools/rewrite-harness/dogfood/migration-map.json`, says per
  legacy module, test file and feature where it is in the port;
  `docs/research/cheap-model-rewrites.md` has the findings and what to try next.
- Next: longer crawl for coverage, triage the mismatches, render the pending widget types
  (keypad, QR, mnemonic grid, progress, transaction), hardware target, then Krux.
