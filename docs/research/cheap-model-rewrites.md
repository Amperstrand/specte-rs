# Cheap-model rewrites behind mechanical gates: what the specter-diy dogfood showed

Research note, 2026-12-05. Everything below was measured on the legacy tree at
`8eab8c3` with the harness in `tools/rewrite-harness/` (`rw`; its README is the
reference). The evidence travels with it: `tools/rewrite-harness/spikes/` and the
ledgers under `tools/rewrite-harness/dogfood/`.

## The idea

A cheap model only proposes. Every proposal has to pass gates that do not involve the
model: the target's own tools, a contract extracted from the source, and calls
recorded from the legacy implementation. Every attempt is a ledger row, so two prompts
or two models can be compared instead of argued about. Two migrations exist:

| migration | unit | gates |
|---|---|---|
| `pytest-robot` | one pytest/unittest file | `robot --dryrun`, contract parity, the real run |
| `python-rust` | one Python module plus the tests that import it | `cargo check`, contract parity, `cargo test`, replay of calls recorded from the legacy module |

The model is `glm-5.3-flash` at reasoning effort `low`, as a pure completion with every
tool switched off.

## Measured

| unit | result |
|---|---|
| `src/rng.py` (116 lines, 16 tests) -> Rust | done in 3 attempts, 150 s of model time, 45k tokens; the first candidate compiled but its test target did not, the compiler's messages repaired it; 67 recorded calls agree with the legacy module; all 16 tests ported |
| `test/integration/tests/test_basic.py` (3 tests) -> Robot | 3 of 3 pass on the firmware simulator, same verdict as the legacy file |
| `test/integration/tests/test_with_rpc.py` (13 tests) -> Robot | stuck after 4 attempts in every loop: 12 of 13 pass, `test_miniscript` does not |

The run gate is real: `tools/rewrite-harness/dogfood/simrig.py` starts the legacy
MicroPython simulator and an isolated bitcoind on regtest from a scratch copy of the
checkout, and both the legacy file and the migrated suite are executed there. Through
that rig the legacy files pass (3 and 13 tests).

## Findings

1. **Offline gates do not predict behaviour.** The Robot suite that passed dryrun and
   contract failed 13 of 13 tests on the simulator: an `Evaluate` without `namespace=`
   inside a user keyword, which a dryrun never evaluates.
2. **A real run gate invites delegation.** The cheapest way to green is to import the
   file being migrated and call its test classes from Robot. One loop did exactly that
   and passed 12 of 13. The contract gate now rejects a suite that refers to the file
   being migrated (`calls_legacy_test`).
3. **A contract rule can be gamed.** "Must expect the error `Exception`" was met by
   evaluating `1/0`. Source-side parity proves presence, never meaning; only the run
   caught it.
4. **Repair peels one failure per round.** The runner reports a test's first failure,
   and the model fixes that line and nothing else. Telling it to fix the whole class
   changed nothing (spike 004: the same names in the same order).
5. **A thin keyword library is what makes a suite idiomatic.** With a 40-line library
   over the device dialogue the small suite went from 18 `Evaluate` lines to 2, and the
   large one reached 12 of 13 in one attempt instead of three.
6. **A stronger model at a fixed reasoning effort did not do better.** `glm-5.4` at
   `low` never got below 13 failing tests. At its default reasoning it spent the whole
   32,000-token output budget thinking in each of four attempts and returned no text.
7. **52 of the 77 legacy modules have no test file that imports them**, so nothing can
   be recorded from tests alone; the harness skips them rather than guessing.

## What this suggests for the port (hypotheses, none executed)

- **Migrate the legacy tests against `SpecterLibrary`, not against `util.controller`.**
  The library already gives one vocabulary to the spec, the legacy simulator and the
  Rust model. A legacy test rewritten with `Host Request Should Return` and
  `Host Request And Confirm` becomes a suite that runs on every executor, which is the
  project's own parity definition applied to the 115 legacy tests instead of 16
  hand-written stories. Start with `test_basic.py`.
- **Harvest recorded calls from the crawl, not only from tests.** Finding 7 is the
  ceiling of `python-rust` as it stands. `tools/crawl_legacy.py` already records every
  host command with its answer; replaying those recordings against a Rust port would
  give the modules on the command path the oracle they lack.
- **Decide the crate layout of the Rust firmware.** `rng.rs` is generated and verified
  and has nowhere to land; the map can only mark it `done` once a target path exists.
- **Link the two maps.** `port/map.json` says where a spec row lives in Rust; the
  migration map (`tools/rewrite-harness/dogfood/migration-map.json`) says where a
  legacy module, test or feature is in the port, and can point at a spec row
  (`spec:commands:sign`). Features such as the timelocked miniscript wallets get an
  entry each as they are picked up.
- **`test_miniscript` is for a person.** Its last failures are semantic (the expected
  error does not match the exception the RPC raises), and neither a stronger model nor
  a different prompt moved it.

## Reproduce

    cd tools/rewrite-harness
    uv venv .venv
    uv pip install --python .venv/bin/python robotframework robotframework-tidy pytest requests
    uv pip install --python .venv/bin/python -e .
    .venv/bin/python -m pytest -q                      # harness self-tests
    .venv/bin/python dogfood/simrig.py materialize     # needs the built unix port and bitcoind
    .venv/bin/rw map --spec dogfood/map.toml --check   # regenerate and check the migration map

The model calls need an `opencode serve` and a provider; the harness starts one itself
when `autostart = true` in the axis configs. All numbers above are in the ledgers, by
label.
