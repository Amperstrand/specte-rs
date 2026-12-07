# 003: repair from an offline `done` suite (specter-diy)

Spike, 2026-12-05. Started in the same session as 001 and 002b without knowledge of
them and moved here afterwards, so the evidence sits in one place. The ledger was not
used: `run.py` drives `RunGate` and the repair prompt directly, so there is no label for
this spike.

## Question

A suite that the offline gates accepted (`flash-low`: dryrun and contract, done after 4
attempts) is executed against the real firmware simulator. Does it work, and does the
repair loop fix it when the per-test failures of the real run are the feedback?

## Approach

`run.py` takes the done artifact, runs only the behavioural gate (`RunGate` through
`dogfood/simrig.py`, bitcoind included), and feeds the failures back through the
harness's own `build_repair` and backend. Round 1: three repairs. Round 2: two more,
starting from the round 1 result. `glm-5.3-flash`, `variant = "low"`, `tools = 0` on
every call.

## Results

Controls first: the legacy `test_with_rpc.py` through the rig, 13 passed. The done suite
on the same rig: 13 tests, 0 passed, 13 failed, all with one identity:

    Evaluating expression 'ns.update(desc1=Descriptor.from_string(d1), desc2=Descriptor.from_string(d2))' failed: NameError: name 'ns' is not defined nor importable as module

The `Sign With Descriptor` keyword calls `Evaluate` without `namespace=${ns}`, and a
dryrun does not evaluate Python.

| Gate run | Failing tests | Identity |
|---|---|---|
| 0, the done suite | 13 of 13 | `ns` undefined inside the keyword |
| 1 | 13 of 13 | `success` undefined, further down the same keyword |
| 2 | 13 of 13 | the expression is a base64 PSBT: a variable was not substituted |
| 3 | 1 of 13 | `test_miniscript`, `wname` undefined |
| 4 | 1 of 13 | `test_miniscript`, `fgp` undefined |
| 5 | 1 of 13 | `test_miniscript`, `Expected error '*Exception*' but got ... RpcError: Request error: non-BIP68-final` |

The last suite was run again directly through the rig: `13 tests, 12 passed, 1 failed`.
It is a real migration (339 lines, no reference to the legacy test module).

Cost: 5 repair calls, 383 model-seconds, 110,778 input and 44,682 output tokens. Seven
rig runs, 17 to 56 seconds each.

## Findings

- An offline `done` did not predict behaviour: 0 of 13.
- Real failures are actionable: the same model reached 12 of 13 with neither a new
  migration prompt nor a keyword library.
- The loop peels one name per round, because the rig reports the first failure of a test
  and the 13 tests share one keyword. Untested remedies: tell the model to fix every
  call with the same mistake, or list them statically before the run.
- `test_miniscript` is the residual here as well (see 001 and 002b). Its last failure is
  semantic, not a scope problem.

Files: `run.py`, `round-1.log`, `round-2.log`, `attempts/` (every intermediate suite and
every reply).
