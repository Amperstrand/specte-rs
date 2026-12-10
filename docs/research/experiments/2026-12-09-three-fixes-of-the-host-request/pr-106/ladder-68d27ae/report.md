# Generated tier on 68d27ae (18:47:47 to 18:55:38 UTC)

Tier: 202 stories, 2479 steps, buttons as subset; 37 replayable on the firmware, 38 model-only, 127 spec-only.

| check | result |
|---|---|
| Python model, every story replays | 0 integrity errors, 0 of 326 stories failed |
| Rust model, the stories' expectations | {'stories': 202, 'steps': 2479, 'refused': 0, 'differing': 0} |
| Rust model, whole snapshots against the Python model | {'stories': 202, 'snapshots': 2681, 'refused': 0, 'differing': 52, 'stories_differing': 11}; by field: popup 37, response 15; during host requests: {'frames': 66, 'differing': 0, 'stories_differing': 0} |
| What the stories fire (`tools/coverage.py`) | committed stories: 119 of 272 transitions (103 of 177 simulator-testable), 74 of 108 states; with the tier: 178 of 272 transitions (152 of 177 simulator-testable), 87 of 109 states |

simulator: /root/src/worktrees/specte-rs-review-merge/build/cargo-target/debug/specte-sim, built 2026-12-09 18:31:46 UTC; newer than the binary: rust/model/src/lib.rs

Verdict: the models disagree.
