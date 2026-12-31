# SPECTER-DIFF-FUZZ — Robot regression candidates: HP rounds of `tools/differential/robot_regress.py`

Lane specte-rs#442, session amperstrand-ops#761, branch `qual/specter-diff-fuzz-robot-20261231`.
The job (`robot.sh`): a venv, `test_robot_regress.py -v`, one end-to-end pass per profile
(`from-finding` on the committed fixtures, then `validate`), the receipt. 0 egress decisions.

## Measured result

| round | job | tree | tests | end to end |
|---|---|---|---|---|
| 1 | robot-2, 2026-12-31 16:25Z, image `494e2374…` | `8e36127` | 1 of 10 (nine errors) | fail-closed path worked: refusals by name, 0 candidates, `tests/robot/` untouched |
| 2 | robot-3, 2026-12-31 19:08Z–19:09Z (`robot-3.console.log`, `robot-3.receipt.txt`) | `1b825dd` | **9 of 10** | **0 candidates, 24 refusals** in all over the two passes (the receipt's count; the console cuts its lines at 300 characters); `from-finding` rc 0 ×2; `validate` rc 1 ×2 (`integrity errors: 0, stories failed: 0/0` — nothing was generated, and 0/0 is not a pass, as `gate.sh` judges `validate_spec.py`); `tests/robot` changed by the job: 0 files |

Round 1's three causes, fixed in the commits that had them (`git commit --fixup` + autosquash):
a `NameError` (`WORD` for `WORDS` in `leaks`), a test that passed `"--all"` into the `profile`
parameter, and a relative `--out-dir` compared with the tree before it was resolved.

Round 2's one failure: `test_a_pin_never_reaches_the_output` — the leak row never carried the PIN
(the test set the title to `… 1234` but no `pin` in the row), and the tool collected secrets from
the top level of a row only, so a PIN under `row.case.boot.vars` was never held against the
output. Both fixed after round 2 — the test puts `pin: "1234"` in the row (`bd02b6e`), the tool
walks a row at every depth for a key named for a secret (`d76cdb6`), and the refusal is written
once (`refused: the candidate would carry a PIN…`). **Not re-run on the HP: the two rounds of
this follow-up were spent.** The fixed tree is staged at `/scratch/761/stage/robot/src`
(`bd02b6e`); one launch decides it:

    setsid nohup bash /scratch/761/queue.sh /scratch/761/stage/robot/src --tiers 6144,5120,4096 --wait-max 1800 robot-4=robot.sh > /scratch/761/logs/queue-robot-4.log 2>&1 < /dev/null &

The nine passing tests of round 2 cover: a shrunk confirmed finding → one candidate,
schema-valid (the real `integrity`), byte-identical twice; two rows of one finding → one
candidate; a non-minimized row refused, nothing but `INDEX.md` written, and a candidate under
`--minimized` whose header says the attestation is the caller's; unconfirmed rows refused
(oracle-gap, a known divergence, parity, port-panic; a corpus entry still `new`; a replay row);
an unknown profile → exit 2 before anything is written, and `seedsigner` refusing a Specter-DIY
mode by name; nothing written outside `--out-dir` and `tests/robot/` refused; `validate` 0 on a
generated dir, 1 after a tamper, 1 on an empty dir; the real spec model refusing the one mapped
invariant; nine inexpressible rows refused by name.

## The schema limit (why 0 candidates is the honest result on this tree)

A story states a tap on a named key or button at its center and the screen after it; the story
schema (`python/specter_harness/expectations.py:38-78`) has no wait, no coordinates, no
expectation for a mask, a length or a fingerprint, no pointer, reset or ack step. So
`pin-unmasked`, `delete-grows`, `digit-length-jump`, `tap-without-press`, `digit-routed-as-key`,
`reset-kept-state` and `masked-area-leaks-content` are refused by name, every tap finding's
settle clock is refused, and the one mapped invariant, `disabled-clicked`, is refused by the
unmodified spec model (its flow rows never read `enabled`). Unlocks, for the owners of the
schema: a mask/length expectation, a `wait` action, and a model that keeps the screen on a
disabled button.

## INDEX says what the reply said

Every generated `INDEX.md` now carries the legend: what maps, what is refused by name and why,
what is refused as not confirmed and as not minimized, and what counts as confirmed and
minimized — the same tables the rows are held to (`legend_lines()`), beside one line per
candidate and per refusal.

### robot-4 — the tenth test (2026-12-31 19:11Z, image `494e2374…`, 0 egress decisions)

`test_robot_regress`: **Ran 10 tests — OK.** The two causes of the last failure are fixed in the tests commit: the leak row never carried the PIN, and the tool collected a row's secrets from its top level only — it now walks every depth and writes the refusal once. End to end, both profiles: 0 candidates, every fixture refused by name (`validate` rc 1 on `integrity errors: 0, stories failed: 0/0` — nothing generated, and 0/0 is not a pass, as `gate.sh`), `tests/robot/` changed by the job: 0 files. The schema limit stands as the README says: on this tree no real finding is expressible.
