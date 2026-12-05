# 002b: a thin keyword library for the cheap model (specter-diy)

Spike, 2026-12-05. Comparison cell: 002a is the same unit under the same model and the
same gates without the library (label `sim-1` of spike 001).

## Question

The suites of 001 are "Python in Robot": nearly every step is
`Evaluate    __import__('util.controller', fromlist=['sim']).sim.query(...)`. Given a
40-line keyword library over the simulator (`SpecterSim`: `Query`, `Query Hex`,
`Send To Display`, `Receive From Device`), listed in the keyword catalogue, with the
contract line and prompt rule 5 pointing at it, when the same cheap model migrates the
same file, is the suite idiomatic, and does it still pass every gate including the real
run against the firmware simulator?

## Approach

`run.py` runs the real harness loop and gates (dryrun, contract, real run with verdict
parity against the legacy file) with two spike substitutions and no harness change:
`prompts/migrate.md` (package template, rule 5 replaced) and `keywords.txt` (BuiltIn +
Collections + SpecterSim, generated with the harness's own libdoc catalogue).

## Frozen expectations (written before the first run of this spike)

Unit: `test_basic.py` (3 tests, 7 assertions).

| Metric | 002a, no library (to measure on the `sim-1` artifact) | 002b, library (prediction) |
|---|---|---|
| lines with `__import__` | 1 or more | 0 |
| lines with `Evaluate` | 5 or more | at most 3 |
| calls of SpecterSim keywords | 0 | 4 or more |
| assertions (`Should ...`) | 7 | 7 |
| attempts to green | whatever 001 gives | at most 2 |
| real run + parity | pass (E3) | pass |

The embit comparison of partial signatures has no keyword and is expected to stay an
`Evaluate`.

## Results

`test_basic.py`, glm-5.3-flash `variant = "low"`, `tools = 0` on both calls, the same gates
as spike 001 with the real run included.

| Metric | 002a, no library (`sim-1`) | 002b, SpecterSim (`lib-1`) | Prediction for 002b |
|---|---|---|---|
| lines with `__import__` | 0 | 0 (attempt 0), 2 (final) | 0: SLIP on the final artifact |
| lines with `Evaluate` | 18 | 2 | at most 3 |
| SpecterSim keyword calls | 0 | 8 | 4 or more |
| `sim.query` through `Evaluate` | 8 | 0 | |
| assertions (`Should ...`) | 7 | 7 | 7 |
| LOC | 44 | 43 | |
| attempts to green | 3 | 2 | at most 2 |
| model seconds | 51.6 | 31.1 | |
| output tokens | 5,054 | 3,690 | |
| dryrun / contract / real run with parity | pass / pass / pass | pass / pass / pass | pass |

002a slip: its prediction was `__import__` 1 or more. That run wrote
`Evaluate    util.controller.sim.query(...)    modules=util.controller` instead, so the 18
`Evaluate` lines carry the device dialogue.

The two `__import__` lines of the final 002b suite are the embit comparison of partial
signatures, which has no keyword. The rule's "use the `modules` argument, never
`__import__`" was ignored.

002b attempt 0 is the first repair in these spikes driven by a real run failure: dryrun
clean, contract preserved, real run FAIL (`test_sign_psbt`: an `Evaluate` over an inlined
PSBT), and the repair passed the real run.

Confound: rule 5 of the spike template also tells the model to import each library it
uses (`Library    Collections`), which is what cost 002a two attempts. "Attempts to green"
mixes the two prompt changes; the style metrics do not.

The contract gate warns `library_not_referenced: the source imports 'util.controller' but
no Library or Resource in the Robot file refers to it`. A real build needs a map from a
source module to the library that wraps it, so that the parity rule looks for
`SpecterSim` instead.

### `test_with_rpc.py` (label `lib-2`)

Same model, same gates, same two spike substitutions: stuck after 4 attempts, 127,390
tokens, 463 model-seconds.

| Attempt | dryrun | contract | real run |
|---|---|---|---|
| 0 (275 s, 18,776 output tokens) | FAIL: imports the checkout's test file by its absolute path, `No keyword with name 'Sign With Descriptor' found` | FAIL: `missing_error_type` on `test_miniscript` | skipped |
| 1 | clean | preserved | FAIL, 1 of 13 tests: `test_miniscript`, `'bytes' object has no attribute 'data'` |
| 2 | clean | preserved | FAIL, 1 of 13 tests: `test_miniscript`, `namespace` argument got a value that cannot be converted to a mapping |
| 3 | clean | preserved | FAIL, 1 of 13 tests: `test_miniscript`, `'bytes' object has no attribute 'data'` again |

The attempt 1 suite was run once more directly through the rig, with the library on the
import path: `13 tests, 12 passed, 1 failed`. It is a real migration: 375 lines and no
reference to the legacy test module.

Finding: with the library the large file reaches 12 of 13 in one attempt. The loop
without it (spike 001, `sim-2`) needed three attempts and got there by calling the legacy
test. The three repairs did not move the last test, and the third repeated the failure of
the first. `test_miniscript` is also where spike 003 stops, so it is a unit for `rw
repair` with a stronger model or for a person, not a prompt problem.

Pitfalls when re-running a spike artifact by hand:

- `run.py` adds `spikes/002b-keyword-library/lib` to the import path. Without it the
  suite fails 13 of 13 with `No keyword with name 'Query' found`, which looks like a
  model failure and is not.
- Give `simrig.py` absolute paths. The command runs in the scratch home, so a relative
  path ends in `File or directory to execute does not exist`.
