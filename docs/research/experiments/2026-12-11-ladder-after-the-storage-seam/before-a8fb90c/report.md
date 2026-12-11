# Generated tier on a8fb90c (09:19:13 to 09:27:47 UTC)

Tier: 202 stories, 2464 steps, buttons as subset; 37 replayable on the firmware, 38 model-only, 127 spec-only.

| check | result |
|---|---|
| Python model, every story replays | 0 integrity errors, 0 of 343 stories failed |
| Rust model, the stories' expectations | {'stories': 202, 'steps': 2464, 'refused': 0, 'differing': 0} |
| Rust model, whole snapshots against the Python model | {'stories': 202, 'snapshots': 2666, 'refused': 0, 'differing': 52, 'stories_differing': 11}; by field: popup 37, response 15; during host requests: {'frames': 66, 'differing': 0, 'stories_differing': 0} |
| What the stories fire (`tools/coverage.py`) | committed stories: 131 of 274 transitions (113 of 178 simulator-testable), 77 of 108 states; with the tier: 178 of 274 transitions (152 of 178 simulator-testable), 87 of 109 states |

simulator: /root/src/worktrees/before-main-target/debug/specte-sim, built 2026-12-11 09:19:58 UTC

Verdict: the models disagree.
