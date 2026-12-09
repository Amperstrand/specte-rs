# Generated tier on 040df57 (20:17:24 to 20:25:54 UTC)

Tier: 202 stories, 2479 steps, buttons as subset; 37 replayable on the firmware, 38 model-only, 127 spec-only.

| check | result |
|---|---|
| Python model, every story replays | 0 integrity errors, 0 of 330 stories failed |
| Rust model, the stories' expectations | {'stories': 202, 'steps': 2479, 'refused': 0, 'differing': 0} |
| Rust model, whole snapshots against the Python model | {'stories': 202, 'snapshots': 2681, 'refused': 0, 'differing': 52, 'stories_differing': 11}; by field: popup 37, response 15; during host requests: {'frames': 66, 'differing': 0, 'stories_differing': 0} |
| What the stories fire (`tools/coverage.py`) | committed stories: 121 of 272 transitions (105 of 177 simulator-testable), 75 of 108 states; with the tier: 178 of 272 transitions (152 of 177 simulator-testable), 87 of 109 states |

simulator: specte-sim binary not found: run `cargo build` in rust/ (or set SPECTER_RUST_SIM), built ?

Verdict: the models disagree.
