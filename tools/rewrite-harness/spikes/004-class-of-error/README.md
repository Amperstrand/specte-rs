# 004: repair the class, not the reported line (specter-diy)

Spike, 2026-12-05. Baseline: spike 003, round 1.

## Question

In 003 the repair loop peeled one undefined name per round: the rig reports only the
first failure of a test, the 13 tests share one keyword, and the cheap model fixed the
reported line and nothing else (three rounds for `ns`, `success`, an unsubstituted
variable). If the repair prompt says that a reported failure is one instance of a class
and orders the model to fix every line with the same mistake, does the loop reach the
residual in fewer rounds?

## Approach

`run.py` is the 003 runner with one substitution and no harness change: `prompts/repair.md`
is the package template with one sentence added after "Fix every listed problem.". System
and migrate templates are unchanged. Same start (the offline `done` suite of
`test_with_rpc.py`), same gate (the real run through `dogfood/simrig.py`, bitcoind
included), same model (`glm-5.3-flash`, `variant = "low"`). No ledger, as in 003.

## Frozen expectations (written before the first run of this spike)

Baseline, 003 round 1: failing tests per gate run 13, 13, 13, 1 (three repairs), and
still 1 after two more rounds in round 2.

| # | Expectation |
|---|---|
| E1 | at most 1 failing test by gate run 2 (two repairs) |
| E2 | the undefined names inside `test_miniscript` (`wname`, `fgp` in 003) are gone by then, since they are the same class |
| E3 | the residual, if reached, is `test_miniscript` with the semantic failure of 003 (`Expected error '*Exception*'`) |

Verdict rule: SUPPORTED when E1 holds. STRONGLY when E1 and E2 hold. NOT SUPPORTED
otherwise. One run of a stochastic model: indicative, not proof.

## Results

`glm-5.3-flash`, `variant = "low"`, `tools = 0` on every call, the spike's repair
template in use (asserted by `run.py`).

| Gate run | Failing tests | Identity |
|---|---|---|
| 0, the done suite | 13 of 13 | `ns` undefined inside the keyword |
| 1 | 13 of 13 | `success` undefined, further down the same keyword |
| 2 | 13 of 13 | `psbtd` undefined |
| 3 | 1 of 13 | `test_miniscript`, `tx` undefined |

Baseline, 003 round 1, same start and same model: 13, 13, 13, 1. This run: 13, 13, 13, 1.

| # | Expectation | |
|---|---|---|
| E1 | at most 1 failing test by gate run 2 | not met |
| E2 | the undefined names inside `test_miniscript` gone by then | not met |
| E3 | the residual is the semantic failure of 003 | not met: `test_miniscript` still fails on an undefined name |

Verdict: NOT SUPPORTED. One run of a stochastic model, but the trajectory is the
baseline's, name for name.

Cost: 3 repair calls, 325 model-seconds (147, 60, 118), 66,338 input and 31,030 output
tokens. Four rig runs, 65 to 89 seconds each.

Reading: the sentence was read and did not change what the model does. The first repair
took twice as long as in 003 (147 s against 73 s) and emitted more (12,247 output tokens
against 10,452), and its result still carried the next undefined name: the model repairs
the reported expression, not the class. An instruction is not a list. What is left to
test is the static route, enumerating the undefined names before the run, or avoiding
the class altogether: a fresh migration with the `SpecterSim` keyword library (002b,
`lib-2`) reached 1 failing test in one attempt.

Files: `run.py`, `run.log`, `attempts/`, `prompts/` (the package templates with the one
sentence in `repair.md`).
