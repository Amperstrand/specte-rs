# specte-rs

Research project: a Rust re-implementation of the [specter-diy](https://github.com/Amperstrand/specter-diy)
hardware wallet whose behaviour is indistinguishable from the legacy MicroPython firmware
(same screens, same texts, same flows, same host protocol). specter-diy is the first project
to prototype a general method: extract an existing firmware's UX into a machine-readable
spec, then build the replacement against that spec with the same tests on both sides.

Private while it is a research project. The behaviour mirrors specter-diy (MIT); the spec and
wireframes are derived from it and would be published under the same license.

## Method

Everything is data in `spec/`. Three executors run the same generated Robot suites:

| executor | what it is | status |
|---|---|---|
| `spec` | pure-Python interpreter of the spec (`python/specter_harness/spec.py`) | 16/16 stories |
| `legacy_sim` | the real legacy firmware (MicroPython unix port + LVGL 6) under instrumentation, compared to the spec | 16/16 stories |
| `rust` | `rust/model`: the same interpreter in Rust, the navigation core the firmware will use | 16/16 stories (`cargo test`) |
| `rust_sim` | `rust/sim`: that core as a process speaking the snapshot protocol (no renderer yet) | 16/16 stories |

The Rust firmware target (`rust_sim`, then STM32F469 hardware) plugs into the same
keywords (`python/specter_harness/keywords.py`) through the snapshot protocol of
`python/specter_harness/device.py`.

## Layout

    spec/                 single source of truth (never edit generated files)
      theme.json          colors, fonts, metrics, LVGL symbol code points
      screens.json        23 layout templates
      menus.json          22 menus with guards and source citations
      flows/*.json        103 states, 246 transitions, host commands, signing pipeline
      stories/            user stories = the acceptance suite
      legacy/             AST inventory and strings of the legacy tree
    rust/model/           Rust interpreter + `spec.json` (compiled, do not edit)
    python/specter_harness/  Robot library, spec model, device session, image comparison
    tests/robot/generated generated suites (regenerate, never hand-edit)
    tests/baselines/      golden screenshots of the legacy simulator
    wireframes/           SVG mockups of every state + gallery (index.html)
    tools/                validators, generators, compiler, legacy simulator tap
    docs/                 research notes and spike results

## Commands

    .venv/bin/python tools/compile_spec.py          spec -> rust/model/spec.json (--check in CI)
    .venv/bin/python tools/gen_robot.py             stories -> tests/robot/generated (--check in CI)
    .venv/bin/python tools/validate_spec.py         integrity + story replay in the model
    .venv/bin/python tools/render_wireframes.py     states -> wireframes/*.svg, flow.mmd
    tools/gate.sh                                   all gates (quick = without the simulator)
    tools/netns-exec .venv/bin/robot --pythonpath python \
        --variable SPECTER_TARGET:legacy_sim tests/robot/generated

The legacy simulator needs the legacy tree at `/root/src/specter-diy` (unix build) and runs in a
private network namespace (GUI port 8787, USB port 8789).

## Status and next steps

- Behaviour parity is the contract (see `docs/parity.md`): same screens, texts,
  buttons, flows and host answers on every target. Look and feel comes from
  `spec/theme.json`; the renderer is a swappable backend (Slint first, then
  embedded-graphics). Pixels are not a gate.
- Structure parity is proven for the hand-written stories. Coverage of the
  simulator-testable spec: `tools/coverage.py` (currently 32% of transitions).
- `tools/crawl_legacy.py` records the firmware itself (every reachable path,
  every host command) and turns the recordings into `spec/stories/recorded.json`;
  `tools/port_map.py` reports how much of the spec the Rust port implements.
- Next: coverage above 80% from recordings, `rust_sim` target with the Slint
  backend, supervisor and agent briefs for the unattended phase, STM32F469
  hardware, then the same pipeline for Krux (`docs/framework.md`).
