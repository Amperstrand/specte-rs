# Brief: port one recorded story

You are given one story id (`rec.*` or a hand-written one) in a repo that
follows docs/framework.md and docs/parity.md. Work only inside this brief.

## Inputs

- The story: `spec/stories/*.json` (setup, steps, expectations per step).
- The port map: `port/map.json` (spec row -> Rust module -> stories that prove it).
- The legacy evidence: `build/crawl/legacy_sim/crawl.json` (the recorded screens) and,
  when the story fails there, `build/robot-legacy/traces/legacy_sim/<id>.json`.
- Skill `firmware-ux-mirror` for the simulator quirks and the LVGL facts.

## Rules

1. Texts come from `spec/` only. A renderer holds no strings and no theme
   values. If a text is wrong, fix the spec row and cite the legacy `file:line`.
2. Never edit generated files (`rust/model/spec.json`,
   `tests/robot/generated/`, `spec/stories/recorded_v1.json`,
   `port/mapping.json`). Change the source and regenerate.
3. Legacy quirks are preserved, not fixed.
4. Do not run the gates yourself; the supervisor does. You may run
   `tools/validate_spec.py --only <id>` and `cargo test` in `rust/` to check
   your own work before handing back.
5. Report evidence: the diff, the validator line, the trace path. No claims
   without output.

## Procedure

1. Replay the story in the spec model. If it fails there, the spec is wrong
   or incomplete: fix the state, menu or transition it names.
2. If the story needs a widget the port does not render yet
   (widget types not yet rendered, see `port/map.json` and `rust/sim/ui/app.slint`), implement it in the view model
   (`rust/model/src/lib.rs`, `snapshot_widgets`) and in the generic Slint
   window (`rust/sim/ui/app.slint`). Keep it data-driven.
3. If the story passes in the model but not on `rust_sim`, the port diverges
   from the model: fix the port.
4. Hand back: story id, what changed (files), validator output, and the one
   gate that should be re-run.
