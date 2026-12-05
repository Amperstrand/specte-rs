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

- Structure parity is proven; pixel parity has a positive spike
  (`docs/spikes/pixel-parity.md`: legacy glyph algorithm reproduced, 0 differing pixels).
- Next: full-screen pixel baselines, recording crawler for transition coverage,
  `rust_sim` target, STM32F469 hardware target, then the same method applied to Krux.
