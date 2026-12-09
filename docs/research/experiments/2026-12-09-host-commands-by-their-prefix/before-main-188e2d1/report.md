# Generated tier on 188e2d1 (12:04:39 to 12:15:28 UTC)

Tier: 202 stories, 2491 steps, buttons as subset; 37 replayable on the firmware, 38 model-only, 127 spec-only.

| check | result |
|---|---|
| Python model, every story replays | 0 integrity errors, 0 of 326 stories failed |
| Rust model, the stories' expectations | {'stories': 202, 'steps': 2491, 'refused': 0, 'differing': 15} |
| Rust model, whole snapshots against the Python model | {'stories': 202, 'snapshots': 2693, 'refused': 0, 'differing': 52, 'stories_differing': 11}; by field: popup 37, response 15; during host requests: {'frames': 56, 'differing': 45, 'stories_differing': 11} |
| What the stories fire (`tools/coverage.py`) | committed stories: 119 of 272 transitions (103 of 177 simulator-testable), 74 of 108 states; with the tier: 176 of 272 transitions (150 of 177 simulator-testable), 86 of 109 states |

simulator: specte-sim binary not found: run `cargo build` in rust/ (or set SPECTER_RUST_SIM), built ?

Verdict: the models disagree.
