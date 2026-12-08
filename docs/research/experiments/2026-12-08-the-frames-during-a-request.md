# The frames during a request (E9)

Date: 2026-12-08, 14:32 to 15:16:45 UTC. Lane: research (generative migration). Commit: `9b2ff89`
on `main` `e7e8b5d`. Backlog: GEN-027.

## Question

The whole-snapshot parity of the two models (`tools/specgen/rust/snapshot_parity.rs`) compared
the frame after every step. A host request that opens a screen is answered within its step, so
the frame after the step never shows that screen: on the tier of 12-08, 66 of the 81 host steps
open a screen ("Imported mnemonic:", "Add wallet "Legacy"?", "Sign message with private key at
…"), and none of those screens was compared by the parity. The stories' expectations looked at
some of them. What do the two models show while a request is open, and do they agree?

## Method

- `tools/specgen/explore.py` (`snapshot_traces`) keeps a second frame for each host step that
  opens a screen: the frame the Python model returns for that step, with no answer yet. It is
  the same frame the one-shot path of the model has always returned; nothing in the model
  changes.
- `tools/specgen/rust/snapshot_parity.rs` compares that frame with the frame the Rust model
  returns for the same step, in the same ten fields as the frames after the steps. These frames
  have their own line in the report and count in the ladder's verdict, so that the figures of
  the frames after the steps stay what they were in every run before.
- Measured on the tier of 12-08 05:18 UTC (202 stories, 2,481 steps), the Robot steps skipped,
  a build directory of its own; then the whole ladder once, end to end.
- That the check bites: one Python frame altered by hand (one title), the parity test run again.

## Result

| run | frames after the steps | frames during the requests |
|---|---|---|
| the ladder, Robot steps skipped (14:39 to 14:41 UTC) | 2,683 snapshots, 52 fields differ in 11 stories (`popup` 37, `response` 15), as on `main` | **66 frames, 0 fields differ** |
| the same, one title altered by hand | 52 | 66 frames, **1 field differs in 1 story**: `gen.002 step 6 during the request [title]: Python "Imported mnemonic: (altered by hand)" / Rust "Imported mnemonic:"` |
| the whole ladder, subset tier (15:06 to 15:16:45 UTC) | 2,683 snapshots, 52 fields differ in 11 stories (by field: popup 37, response 15) | **66 frames, 0 fields differ in 0 stories** |

The Robot rows of that run: spec 35 of 36 passed, rust_sim 35 of 36 passed, legacy_sim 17 of 36 passed; the ladder's verdict: the models disagree. (the 52 fields after the steps, GEN-026).

While a host request is open, the Rust model shows what the Python model shows, in all 66
frames and all ten fields. The 52 fields after the steps are not frames nobody saw: they are
the frames after the steps, where the Python model keeps a popup up with no answer and the
Rust model has answered (GEN-026, the owner's decision).

A first run of the whole ladder (14:42 to 15:03 UTC) is not a measurement of this change: it
had `--exact-buttons` and the simulator steps on, so the stories expected whole button lists and
the firmware stopped every one of the 36 stories at the keys of its PIN screen (0 of 36). The
README of the tools says so; the ladder says so at the start of a run since the same commit.

## Limits

- The Rust side compares the frame its `act` returns for the request. If the Rust model were
  changed to answer a request at once and return the frame after it, the difference would show
  here as `popup` and `screen`, and that is the intent.
- The 15 host steps that open no screen have no frame to compare; nothing is claimed for them.
- The ladder's verdict on `main` stays "the models disagree" until GEN-026 is decided; this
  closes a blind spot and finds no new difference.
