# A cheap model's port against the mechanical pipeline: one measured run

Experiment 4 of the generative-migration program, after `2026-12-06-guard-codegen.md` (E5).
Run 2026-12-06 22:47 to 22:52 UTC on ai-legion. The rewrite harness (`rw`, `/root/rewrite`,
`.venv`) ran on the read-only legacy checkout `/root/src/specter-diy` at `8eab8c3`; all its state
was under `/tmp/opencode/e4` and is copied to `build/specgen/e4/`.

## Question

The program has measured what the mechanical path costs (stories generated from the model,
guards compiled from the tables, all at zero model tokens). What does the assisted path cost for
one module of the legacy firmware, through the harness that already exists, with the cheapest
model, and what does it verify?

## Method

- Harness: `rw` from `/root/rewrite/.venv`, migration `python-rust` (one Python module plus the
  tests that import it become one Rust file with its tests). Config copied from
  `dogfood/specter-diy.toml`; `include` reduced to one module.
- Backend: `opencode serve` on a private port, `zai-coding-plan/glm-5.3-flash`, reasoning
  `low`, every tool switched off by name (`rw probe` before the run: 9.2 s, 732 tokens, tools
  off, bait refused).
- Unit: `src/rng.py` (116 lines, the TRNG health check of the firmware). It is the unit the
  harness's own README documents, so the run is also a reproducibility check of that
  measurement.
- Gates, in order: `rust_compile` (`cargo check`), `contract` (every function, class, constant
  and test name present), `rust_test` (`cargo test`), `differential` (calls recorded from the
  legacy module, replayed against the port; the model never sees a recorded result). Two repair
  rounds at most after the first attempt; each repair prompt carries the gates' own messages.

Reproduce:

```
mkdir -p /tmp/opencode/e4 && cd /tmp/opencode/e4
/root/rewrite/.venv/bin/rw init --migration python-rust      # then copy rw.toml from build/specgen/e4/
/root/rewrite/.venv/bin/rw inventory && rw vectors --refresh && rw probe
/root/rewrite/.venv/bin/rw run --label e4 --include-complex && rw status --label e4
```

## Result

### The run

| attempt | model time | tokens in / out | tools | gates |
|---|---|---|---|---|
| 0 | 64.7 s | 6 253 / 7 758 | 0 | compile: 2 errors (`<` at `src/lib.rs:113` read as generics); contract: constant `entropy_pool` missing |
| 1 | 21.4 s | 8 099 / 3 627 | 0 | compile clean, contract preserved; tests: the test target does not compile (`RNGError` has no `Debug`, `==` on a `Result`) |
| 2 | 30.9 s | 8 218 / 3 349 | 0 | all four pass; **67 recorded calls agree with the legacy module** |

- Verdict `done` on the third attempt: **117 s of model time, 37 304 tokens, 2 min 01 s wall
  time**, no tool call on any attempt.
- Output: `rng.rs`, 380 lines from 116 (implementation and 16 ported tests together), kept in
  `build/specgen/e4/rng.rs` with the ledger, the three attempts and the config.
- The harness's README documents the same unit as 3 attempts, 150 s, 45k tokens: this run agrees
  within a fifth on both numbers.
- Model usage of the whole experiment, provider `zai-coding-plan`: 38 036 tokens (probe and run).

### Next to the mechanical path

| path | input | output | what verifies it | model tokens | time |
|---|---|---|---|---|---|
| assisted port, this run | `rng.py`, 116 lines | `rng.rs`, 380 lines | compiler, contract, 16 tests, 67 replayed legacy calls | 37 304 | 117 s model, 2 min wall |
| guards compiled from the tables (E5) | 259 rows, 46 guards | 545 lines of Rust | 190 850 evaluations, three ways | 0 | 1.6 s to generate, 0.2 s to check |
| stories generated from the model (E2) | 105 states, 259 rows | 209 stories, 2 257 steps | replay in the Python model, the Rust model, the firmware | 0 | 113 s to generate, 6 s to replay, 6.5 min on the firmware |

The two paths convert different things, and the numbers are not a race:

- The mechanical path covers what the spec tables state: the navigation, 259 rows. Its cost is
  zero tokens and minutes of CPU, and its verification is exhaustive inside the model (every
  reachable row, every guard on every valuation the stories produce). Its accuracy against the
  firmware is the accuracy of the tables: 17 of 37 generated stories that ran on the firmware
  stopped at a difference (E2), nine classes, three of them defects of the tables.
- The assisted path covers logic no table states (a health check over an entropy pool) and is
  bounded by its oracle: 16 tests and 67 recorded calls agree, and what the oracle does not
  cover stays for a reader (the harness's README names the design choices a reviewer must
  check in this very port). Per output line it spent about 98 tokens including the repairs.
- The inputs of the mechanical path are not free: the tables were written earlier, by
  AI-assisted manual porting. That cost is front-loaded and was not measured here; the
  mutation check (E6) says what the tables and their stories are worth once they exist.

### What the inventory says about the rest of the firmware

The harness's README counts 77 source files in the legacy repo: seven have a test file that
imports them, the other 70 have none, and the harness skips those ("no recorded oracle") rather
than guess. The inventory of this run listed six of the seven (the seventh, the compatibility
app, did not match my `include` pattern): one is simple, `src/errors.py`, six lines without a
function to call, so the oracle recorder gets no output from it; five are complex for stated
reasons (`embit` without a crate, `pyb`, `ucryptolib`, module state, I/O). Through the harness
as it stands, computation modules with a recorded oracle are a handful per repository; the
navigation layer is where the generative path applies.

## Limits

- One unit, one run, one model at one reasoning effort. The variance between this run and the
  documented one (117 s against 150 s) is the only reproducibility evidence.
- The `differential` gate proves agreement with the legacy module on the recorded calls only.
- The port is not reviewed, landed or compared with the Rust firmware's own entropy code.
- The assisted path here is a completion with tools off; an agent session with tools on is a
  different measurement (the harness's README documents one: 353 s, 35 tool calls).

## Proposed changes (not made)

1. Keep the split the numbers suggest: navigation from the tables (mechanical, generated
   stories, compiled guards), computation modules through the harness with a recorded oracle.
2. Add a recorded oracle for the modules the firmware needs and the tests do not reach before
   porting them; a port without an oracle is a guess with a compiler attached.
3. Let the harness's inventory read the spec tables as a second source of units: a flow table
   is a unit the mechanical path ports, and the map could show both kinds per file.
