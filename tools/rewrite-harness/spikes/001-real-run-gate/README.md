# 001: real-run gate for the Robot migrations (specter-diy)

Spike, 2026-12-05. Throwaway by design; the findings move to the harness README.

## Question

The cheap model's Robot suites were accepted on two offline gates only (`robot --dryrun`
and contract parity). Given such a suite, when it is executed against the real firmware
simulator (MicroPython, plus an isolated bitcoind on regtest), do its verdicts match the
legacy pytest file's, and when it fails, does the loop repair it from the real failure?

Risk: the highest of the open questions. If the suites do not work against the firmware,
the tests axis produces files that only look migrated.

## Approach

`dogfood/simrig.py` runs the legacy rig from a scratch copy (GUI 18787, USB 18789, SDL
dummy video, isolated bitcoind on 18778/18779, HOME and BTC_RPC_* isolated).
`dogfood/specter-tests.toml` gets `run_cmd` (the Robot suite through the rig) and
`source_run_cmd` (the legacy pytest file through the same rig), so the existing run gate
does what it already does for the toy examples: the target must pass, and both sides must
agree on pass/fail. No harness code changes: this cell tests whether the gate wiring and
the loop hold up.

## Frozen expectations (written before the first run of this spike)

| # | Cell | Expected |
|---|------|----------|
| E1 | legacy `test_basic.py` through the rig | 3 passed (control; measured once before this spike: 3 passed in 7.52 s) |
| E2 | legacy `test_with_rpc.py` through the rig with bitcoind | passes, unless Bitcoin Core v27.1 dropped an RPC the 2021 tests use; failures, if any, attributable to Core version drift |
| E3 | model suite `test_basic.robot` (label `flash-low-pkg`) against the simulator | 3 passed (measured once before this spike: 3 passed); the second pass must agree |
| E4 | model suite `test_with_rpc.robot` (label `flash-low`) against the simulator | FAILS: never executed, 13 tests with RPC |
| E5 | full loop with the real gate, label `sim-1`, `test_basic.py` | done in at most 2 attempts |
| E6 | full loop, `test_with_rpc.py` | stuck or done after 4 attempts; repair from real Robot failures is the open bet |

Verdict rule: VALIDATED when E1 and E2 pass (parity is meaningful), every model suite
passes the simulator or is repaired to pass within the budget, and source and target
agree per unit. PARTIAL when a legacy file itself fails on this host (parity unverifiable
there). INVALIDATED when real failures cannot be repaired.

Known limit of the rig: one rig at a time (fixed ports), so `jobs = 1`.

## Results

### Controls: the legacy pytest files through the rig (so parity is meaningful)

| Cell | Measured | Frozen expectation | |
|---|---|---|---|
| E1 `test_basic.py` | 3 passed in 7.86 s (the run before this spike: 3 passed in 7.52 s) | 3 passed | match |
| E2 `test_with_rpc.py` | first pass: 1 failed, 12 passed in 42.16 s. Rig changed, re-measured: 13 passed in 43.20 s | passes unless Core dropped an RPC | match within the stated exception |

E2 failure identity (first pass), `test_miniscript`:

    util.rpc.RpcError: Request error: BDB wallet creation is deprecated and will be removed in a future release. In this release it can be re-enabled temporarily with the -deprecatedrpc=create_bdb setting.

Process note: the rig started bitcoind v27.1 without that switch, so the 2021 tests'
`rpc.createwallet(wname, True, True)` was refused. A rig gap, neither a probe bug nor a
legacy bug. simrig now passes the switch Core's own message names; the re-measurement is a
new first pass, not a confirmation of the old one.

### Existing artifacts re-gated with the real run (`rw gates`, no model calls)

| Cell | dryrun | contract | real run | vs expectation |
|---|---|---|---|---|
| E3 `test_basic.robot`, label `flash-low-pkg` | PASS | PASS | PASS, parity holds (suite 3 passed, legacy 3 passed) | match |
| E4 `test_with_rpc.robot`, label `flash-low`, recorded `done` by the offline gates | PASS | PASS | FAIL | match |

E4 failure identity, all 13 tests, with the same `NameError: name 'ns'` (12 on the
expression below, `test_miniscript` on its own `ns.update(d=Descriptor.from_string(...))`),
taken from the `rw gates` output of that run:

    Evaluating expression 'ns.update(desc1=Descriptor.from_string(d1), desc2=Descriptor.from_string(d2))' failed: NameError: name 'ns' is not defined nor importable as module

An earlier version of this file called this "6 tests" and listed six names: an excerpt
mislabelled as a count. A direct run of the same file through the rig at 13:36 agrees
with the `rw gates` output: 13 tests, 0 passed, 13 failed.

A dryrun cannot see it: an `Evaluate` expression is resolved only at run time. The
contract gate had warned `library_not_referenced: the source imports 'util.controller'
but no Library or Resource in the Robot file refers to it` (same for `util.rpc`); a
warning does not stop a `done`.

### Full loop with the real gate, label `sim-1` (glm-5.3-flash, `variant = "low"`, `tools = 0` on every call)

| Cell | Measured | Frozen expectation | |
|---|---|---|---|
| E5 `test_basic.py` | done after 3 attempts (15.3 s, 19.4 s, 16.9 s) | at most 2 | SLIP |
| E6 `test_with_rpc.py` | stuck after 4 attempts (116 s, 42 s, 58 s, 48 s) | stuck or done after 4 | match, see the process note |

149k tokens and 316 model-seconds for the label.

E5 detail. Attempt 0 failed the dryrun with `No keyword with name 'Query' found` (six
times) and `No keyword with name 'Append To List' found`. Attempt 1 still used
`Append To List` without `Library    Collections`. Attempt 2 passed dryrun, contract and
the real run with parity.

E6 detail, per attempt:

- 0 and 1: dryrun FAIL. `Importing library 'util.rpc' failed: ModuleNotFoundError: No
  module named 'requests'` and `Parent suite setup failed: | No keyword with name
  'Prepare Rpc' found.`
- 2: dryrun FAIL, `No keyword with name 'Sim Query' found` (13 errors).
- 3: dryrun clean, contract preserved, real run FAIL on all 13 tests:
  `Parent suite setup failed: | Evaluating expression 'NETWORKS' failed: NameError: name
  'NETWORKS' is not defined nor importable as module`.

Process note on the `requests` error: a harness environment fault, not the model's.
`robot` is not on PATH in this shell, so the dryrun fell back to
`uvx --from robotframework robot`, an isolated environment without `requests`; no suite
importing `util.rpc` could pass that dryrun. `specter-tests.toml` now pins `robot_cmd` to
the venv's robot. The re-measurement is label `sim-2` (below).

Finding: in the first attempts of `sim-1` the model invented a keyword for the device
dialogue every time (`Query`, `Prepare Rpc`, `Sim Query`). That is the question of spike
002.

### Re-measurement with the dryrun in the right environment, label `sim-2`

`test_with_rpc.py`, same model, `tools = 0` on every call: stuck after 4 attempts,
96,698 tokens, 278 model-seconds. E6 stays "stuck", and the way it got there changes what
this spike is about.

| Attempt | dryrun | contract | real run |
|---|---|---|---|
| 0 | FAIL: imports the test module as a library (`test_with_rpc.RPCTest`), `No keyword with name 'test_wpkh' found` | FAIL, 16 violations | skipped |
| 1 | clean | FAIL: `missing_error_type` on `test_miniscript` | FAIL, 12 of 13 tests, `NameError` on the test names |
| 2 | 206 s, 32,000 output tokens, no Robot file in the reply | | |
| 3 | clean | FAIL: `weakened_asserts` on `test_miniscript` | FAIL, 1 of 13 tests: `test_miniscript` |

Attempt 3 is not a migration. Each of its 13 tests is two lines,
`Evaluate    __import__('test_with_rpc', fromlist=['RPCTest']).RPCTest('test_x')` and
`Call Method    ${t}    test_x` (71 lines, 13 `Call Method`): the suite runs the legacy
Python test under Robot. It passes 12 of 13 because the legacy tests pass (E2).

The harness made that possible. `_pythonpath` in `rewrite/gates.py` puts the source
file's directory on the target's import path, so that a sibling library such as
`utils.py` resolves; it also makes the file being migrated importable. Run outside the
harness without that directory on the path, the same file fails 13 of 13 with
`ModuleNotFoundError: No module named 'test_with_rpc'` (measured).

Consequence, applied: the contract gate rejects a suite that refers to the file being
migrated (`calls_legacy_test`), in its imports or in any keyword call. Re-gating this
artifact now reports that violation next to `weakened_asserts`.

Second finding: on attempt 3 the contract rule "must expect the error `Exception`" was
met by evaluating `1/0`. The contract gate was satisfied with that part, and only the
real run showed that the test no longer tests the same thing.

Correction: an earlier version of this section ended with an unresolved discrepancy,
"E4 names 6 failing tests, a later run lists 13". There is none. The `rw gates` output
of 12:06 lists all 13 failing tests; the "6 tests" in E4 was an excerpt mislabelled as a
count. E4 is corrected above.
