# The dev profile of the workspace `rust/` optimizes at level 1

Entry IMP-051 of `docs/research/experiment-backlog.json`, lane `infra/simulation-first` (#266).
The change is two lines of `rust/Cargo.toml`:

    [profile.dev]
    opt-level = 1

**The command of the gate in `rust/` takes 10 to 18 s warm where it took 46 to 86 s, and the same
tests pass.** No file that judges the work changes. Every number of this file is in
`measurements.json`, which a script of the lane read from its logs.

## Question

The command took 45.8 s warm at `590ce8e` and grew with the tests
(86.1 s at `ee4522d`). IMP-051 thought the cause was the C code of
`secp256k1-sys`, compiled unoptimized under the tests of `specte-crypto`.

1. Where is the time: in `secp256k1-sys`, in the other dependencies, or in the crates of the workspace?
2. Which setting of the profile takes the most from the run for the least added to a cold build and
   to an edit, within what IMP-051 asks: 15 s faster warm, a cold build at most 60 s longer, no test
   changed?
3. What else does the setting change: debug assertions, overflow checks, debug info, the build of an
   edit, the image of the firmware?

## Method

All on 2026-12-12, on one host of 20 CPUs where other lanes built at the same time (load average 6
to 25), `CARGO_BUILD_JOBS=4`, through `heavy`, with the sccache of the host. Each variant in a build
directory of its own, empty before it and removed after.

- **Wall**: from the call of `heavy` to its return. The host has one slot for builds, so a job waits.
  `run` is the command alone: the journal of `heavy` for reads 1 and 2, stamps inside the job for
  reads 3 to 4.
- **CPU**: user and system of the command and its children.
- **The tests**: the `test result:` lines of each log: how many, what passed, and the seconds the
  binaries say they ran.

Three passes:

1. **The sweep, at `main` `590ce8e`** (31 suites, 2,746 tests): eight variants of the manifest
   (table 2). The whole profile at 3 was first set through the environment
   (`CARGO_PROFILE_DEV_OPT_LEVEL=3`) and then through the manifest; the two agree.
2. **Reads on later trees of `main`** (table 1): the manifest as it is (V0) against
   `[profile.dev] opt-level = 1` (V5). Each read: cold once in a directory of its own, the first
   `cargo build -q -p specte-sim` after it, then warm rounds. Read 1 at `d89c16f`: three rounds
   that alternate. Read 2 at `a562b2a`: the messages of the build parsed for the opt-level of every
   unit, the doc-tests, and the 34 binaries of the tests one by one (the better of two runs).
   Read 3 at `869749f`: two rounds. Read 4 at `ee4522d`: two rounds.
3. **What else the setting touches**: an edit, the flags rustc was given, a crate of a check for the
   overflow checks, the digest of the image of the firmware.

## Result

**Warm, the run takes 10 to 18 s where it took 46 to 86 s: 36 to 69 s less, in every round.**

Table 1. `cargo test -q --no-fail-fast` in `rust/`. V0 is the manifest as it is, V5 the change.
Seconds; several numbers in a cell are the rounds. A warm number at `590ce8e` is a wall.

| tree of `main` | suites, tests | warm, s of a run: V0 → V5 | warm, s of CPU: V0 → V5 | cold, s of CPU: V0 → V5 |
|---|---|---|---|---|
| `590ce8e` | 31, 2,746 | 51.6, 47.1, 45.8 → 12.1, 10.3, 9.6 | 99.2, 93.8, 92.0 → 22.8, 21.1, 20.6 | 173.1, 177.3 → 216.9, 225.0 |
| `d89c16f` | 37, 2,818 | 54.0, 52.5, 53.9 → 12.9, 11.6, 12.5 | 101.8, 103.8, 100.6 → 24.8, 22.9, 22.7 | 182.4 → 231.3 |
| `a562b2a` | 38, 2,831 | 60.3 → 11.9 | 128.3 → 26.3 | 208.1 → 246.4 |
| `869749f` | 38, 2,837 | 66.0, 62.6 → 15.0, 12.9 | 135.4, 134.2 → 31.2, 28.5 | 225.1 → 251.9 |
| `ee4522d` | 40, 2,863 | 86.1, 82.4 → 17.5, 18.1 | 151.9, 153.3 → 32.2, 33.1 | 237.9 → 278.2 |

In every run of every read all the tests pass and none is ignored, and the counts of the result lines
are the same under V0 and under V5. At `a562b2a` the 38 lines were compared but for their seconds; at `869749f` and at `ee4522d`
over every run of the read.

Table 2. The sweep at `590ce8e`. V2, V3 and V4 were timed by the wall alone.

| variant | cold, s of CPU | warm, s of wall | warm, s of CPU |
|---|---|---|---|
| V0, the manifest as it is | 173.1, 177.3 | 51.6, 47.1, 45.8 | 99.2, 93.8, 92.0 |
| V2, `secp256k1-sys` at 3 | — | 44.1, 46.0 | — |
| V3, seven crates of the signatures and of the hashes at 3 | — | 41.5, 39.4 | — |
| V1, every dependency at 3 (`[profile.dev.package."*"]`) | 452.1 | 25.1, 25.1 | 44.2, 44.3 |
| V4, the whole profile at 3, by the environment | — | 12.0, 9.5 | — |
| **V5, the whole profile at 1** | **216.9, 225.0** | **12.1, 10.3, 9.6** | **22.8, 21.1, 20.6** |
| V7, the whole profile at 3 | 417.7, 392.1 | 9.8, 8.9, 8.3 | 19.6, 18.6, 17.9 |
| V8, the profile at 1 and every dependency at 3 | 605.4 | 9.8, 10.4 | 20.3, 20.8 |

- **The cause is the crates of the workspace.** `secp256k1-sys` alone at 3 takes 5.2 and
  1.6 s off the two runs of its pass; the seven crypto crates 7.8 and
  8.2 s. Every dependency at 3 brings the run to 25.1, 25.1 s, but the cold
  build costs 2.5 times that of V0, and the crates of the workspace stay at 0:
  `package."*"` matches no member of the workspace.
- **Level 1 takes almost all of what level 3 takes.** The rounds at 3 are 1.3 to 2.3 s shorter
  than at 1, for a cold build that costs 245 and 215 s of CPU more than V0 (at 1: 44 and 48).
- **The dependencies at 3 on top bring 0.0 to 2.2 s of CPU off a warm round** once the profile is at 1 (V8), and cost 380 s
  of CPU on a cold build.

Table 3. The binaries of the tests one by one at `a562b2a`, the better of two runs: seconds of wall and
of CPU. The 34 take 58.3 s of wall and 125.8 s of CPU as the manifest is,
11.3 s and 25.8 s with the change; all exit 0 under both.

| binary | V0 | V5 |
|---|---|---|
| `crypto/tests/session_authz.rs` | 22.25 / 32.62 | 4.47 / 6.67 |
| `crypto/tests/psbt_reading.rs` | 9.26 / 25.64 | 1.49 / 3.97 |
| `crypto/tests/stories.rs` | 9.07 / 9.07 | 1.70 / 1.71 |
| `model/src/lib.rs` | 4.69 / 9.28 | 1.06 / 2.72 |
| `model/tests/stories.rs` | 3.30 / 3.31 | 0.64 / 0.65 |
| `crypto/tests/bcur_sign.rs` | 1.20 / 2.45 | 0.21 / 0.46 |
| `wallet/src/lib.rs` | 1.11 / 6.16 | 0.19 / 1.04 |
| `crypto/tests/recorded.rs` | 1.04 / 8.42 | 0.18 / 1.39 |

### What else the setting touches

- **An edit costs the same.** After a second edit in a row of `rust/model/src/lib.rs`
  (`cargo test -v -p specte-crypto --test session_authz --no-run`, three units built again):
  1.1 s of CPU as the manifest is, 1.1 s with the change. After an edit of
  `rust/crypto/src/lib.rs` (two units): 0.8 s and 0.8 s. The build stays incremental.
- **Debug assertions, overflow checks and debug info stay.** With the change the crates of the
  workspace are given `-C opt-level=1 -C debuginfo=2 -C debug-assertions=on` and `-C incremental`;
  the flag of the overflow checks is not given, so they follow the debug assertions, as in a debug
  build. A crate of a check with the same profile (rustc 1.100.1) panics on an overflow of a `u8`
  and on a `debug_assert!`: both tests pass.
- **What is optimized.** The messages of the build at `a562b2a` put the 34 executables of the tests,
  the libraries, the binaries and the tests of the workspace at 1, with 188 libraries of the dependencies.
  286 units stay at 0: the build scripts, the proc-macros and the libraries
  they use, which Cargo builds with its `build-override`. Under V0 every one of the 434 units is at 0.
- **`[profile.release]` and `rust/board` are not touched.** The diff is the two lines and their comment.
- **The image of the firmware has the same digest.** `rust/board` is a workspace of its own. Built from
  one checkout of `a562b2a` with `rust/board/tools/build_image.py`: without the change
  1,425,628 bytes, SHA-256 `fd551fd599c8f7cb…`; with it 1,425,628 bytes, SHA-256
  `fd551fd599c8f7cb…`. Both are the digest the coordinator wrote on #281 for `main`. (Built from
  `d89c16f` as it is, the image was the digest of #50 for `0fa9e91`: `814cf80de3c8a623…`.)

### The first build of the simulator after the tests

The gate builds the tests, then the simulator (`cargo build -q -p specte-sim`). After a cold build
of the tests that command builds units again, and they cost more at 1:

| tree | V0: s of a run / of CPU | V5 | V5 less V0 |
|---|---|---|---|
| `d89c16f` | 5.8 / 10.1 | 11.0 / 34.4 | +5.2 / +24.3 |
| `a562b2a` | 5.8 / 9.4 | 11.3 / 35.2 | +5.5 / +25.8 |
| `869749f` | 5.6 / 9.9 | 10.4 / 35.4 | +4.8 / +25.5 |
| `ee4522d` | 5.5 / 10.2 | 12.8 / 35.7 | +7.3 / +25.5 |

It happens with the manifest as it is too (5.5 to 5.8 s of a run): under `-p specte-sim` Cargo resolves
the features of `serde`, `zeroize` and `specte-qr-encode` otherwise than in the build of the whole
workspace (`cargo tree`), so those units and what depends on them are built again. It is paid once by
a build directory, not by a directory that stays.

## The criteria of IMP-051

- **The run 15 s faster warm: met.** 36 to 69 s less in every round of every read.
- **A cold build at most 60 s longer: met for `cargo test`.** 27 to 49 s of CPU more
  (12 to 27 %) in 6 reads. Of a run, with the waits for the slot left out:
  +3.1, -0.2, -9.4, -51.4 s in the reads that stamp inside the slot; +37.5 and +20.1 s of wall in
  the two reads at `590ce8e`, whose walls carry what the other lanes built at the same time. The
  wall of a cold build is not steady (at `ee4522d` it took 51 s less with the change, for 40 s of CPU more); the CPU is the measure here.
- **No test changed: met.** The counts of the result lines are the same under both; no file of a test
  is in the diff.
- **What the criterion did not contemplate.** With the first build of the simulator counted
  (the section above), a new build directory pays 52 to 73 (73 at `d89c16f`, 64 at `a562b2a`, 52 at `869749f`, 66 at `ee4522d`) s of CPU more, once: over the 60 s of the
  criterion in 3 of the 4 reads that measured both. The gate runs in a directory that stays,
  where it is not paid. It is written on the entry and on the pull request; the criterion is left as
  it was written.

## What this says

- **Nothing to do for a lane.** After the change every `cargo test`, `cargo build` and `cargo run` of
  `rust/` is optimized at 1, in every checkout. The first build in a build directory that exists is a
  cold one, once: the units are others.
- **To step through unoptimized code**: `CARGO_PROFILE_DEV_OPT_LEVEL=0 cargo test …` puts level 0 back
  for one command, without editing the manifest.
- **To step through a story on the loopback**: `tools/run_stories.py --pacing events` (#269) halves the
  time of the stories with the same verdicts and traces.
- **`rust/board` is another workspace.** The host tests of the board that the gate runs since #284 are
  not touched by this change; whether the same setting helps there is not measured.

## Limits

- One host, loaded by other lanes. The CPU of a cold build and the time of the tests are steady from
  one read to the next; a wall is not, which is why the waits for the slot are given apart.
- The logs of the lane are in its scratch and are not committed; `measurements.json` keeps their
  numbers. The binaries one by one were timed at `a562b2a` alone.
- The first read (`d89c16f`) timed its binaries under the manifest of V5 for both variants; those
  lines were dropped, and read 2 took them again with the opt-level of every unit read from the
  messages of the build.
- Not run by the lane: the gate itself, and its leg on `rust_sim`. The simulator of that leg is built
  in the dev profile, so it is built at 1 after the change; its unit tests pass in `cargo test` under
  both variants.
- The last read is at `ee4522d`; what `main` gains after it was not run under the change by
  the lane.
- No bench, no board: the firmware was compared by the digest of its image alone.

## Reproduce

    cd rust
    # with the change, and without it, each in a build directory of its own (a cold build, then a warm one)
    CARGO_BUILD_JOBS=4 CARGO_TARGET_DIR=/tmp/opencode/target-with heavy cargo test -q --no-fail-fast > /tmp/opencode/with.log 2>&1
    CARGO_BUILD_JOBS=4 CARGO_TARGET_DIR=/tmp/opencode/target-without CARGO_PROFILE_DEV_OPT_LEVEL=0 heavy cargo test -q --no-fail-fast > /tmp/opencode/without.log 2>&1
    # the seconds the binaries of the tests say they ran, and the counts of the result lines
    grep -oE "finished in [0-9.]+" /tmp/opencode/with.log | cut -d' ' -f3 | paste -sd+ | bc
    grep -c "^test result:" /tmp/opencode/with.log /tmp/opencode/without.log
    # the image of the firmware against a digest
    env -u CARGO_TARGET_DIR python3 rust/board/tools/build_image.py --out /tmp/opencode/image --target-dir /tmp/opencode/target-image --expect <sha256>

## Next

- The same question for `rust/board`: the host tests of the board that the gate runs since #284.
- `IMP-050`, the read of the console (`python/specter_harness/serial_board.py`): the owner's word.
