# Reachability headroom: the rows the tables define and the interpreter never asks

Experiment 3 of the generative-migration program, after `2026-12-06-model-exploration.md` (E2).
Run 2026-12-06 22:25 to 22:40 UTC on ai-legion, worktree branch `research/generative-migration`
at `76d2683`. Uncommitted; new files only: `tools/specgen/headroom.py`, this document,
`build/specgen/headroom.{txt,json}`. `tools/specgen/explore.py` gained one hook for it
(`MODEL`, the interpreter class the search runs on).

## Question

E2 ends with 16 live rows no path reaches. E1 proved no setup can revive a dead row (its guard
is unsatisfiable, or nothing can produce its action). Two other explanations remain for the 16:
the interpreter answers by itself where the tables have rows, or a story setup would be needed
that a fresh device never is. How many of the 16 would a change of the interpreter reach, and
would a change of the setup reach any?

## Method

**Part A, the interpreter.** A subclass of `SpecModel` (in `headroom.py`; the harness itself is
not changed) routes three places through the tables:

1. `digits` first looks for the row `text "$digits"` of the screen and applies it;
2. the `setlabel` and `slip77` requests open their prompt with the harness's own step-wise mode
   (`stop_at_prompt`, the mode the Robot spec target uses) and answer it with the table's rows;
3. the signing stages are chosen by a scenario variable (`sign_case`: `sighash`,
   `already_signed`, `unknown_wallet`, `qr`) instead of the two prose guards and the one
   expression the pipeline lists now; every stage is answered by clicking its button, through
   the table.

The search of E2 then runs from a fresh device, unrestricted, with the interpreter as it is and
with the subclass.

**Part B, the setup.** For every variable that appears as a bare truth test in a guard, and for
the network, the search starts from a setup that differs from the default in that one variable
(20 setups). Limit: 40 000 screens per run (the unrestricted run needed 69 987 and reached the
same rows by 26 s).

Reproduce: Put the generated tier back first (`cp build/specgen/generated.json spec/stories/generated.json`; at close-out it is kept under `build/`, see the report). `.venv/bin/python tools/specgen/headroom.py --part ab --json build/specgen/headroom.json` (about 7 minutes)

## Result

### Part A: 12 of the 16 rows are reached as soon as the interpreter asks the table

| interpreter | rows reached from a fresh device | time |
|---|---|---|
| as it is | 183 | 26 s |
| subclass, `sign_case` default | 188 | 26 s |
| subclass, `sighash`, `already_signed`, `unknown_wallet` or `qr` | 189 | 31 s |

Gained, and lost again when the subclass is removed:

| rows | what the subclass does |
|---|---|
| `host:18`, `host:19` (setlabel Confirm, Cancel) | opens the prompt, answers through the table |
| `host:20`, `host:21` (slip77 Confirm, Cancel) | same. The table answers Cancel with `error: User cancelled`; the interpreter as it is answers `success` |
| `keys:10` (`numeric.account` digits) | applies the `"$digits"` row |
| `wallets:32`, `wallets:34` to `wallets:38` (the signing prompts) | the stages are entered as screens; Proceed anyway, Confirm and Cancel go through the table |
| `wallets:41` (`alert.tx_signed` Close) | `qr` leaves the alert on the screen instead of answering the host at once |

No row is lost and no dead end appears that the interpreter as it is does not have: the 12 rows
are consistent enough to walk once they are consulted.

The 4 left: `wallets:33` is not among them (its guard `some inputs default` is prose, dead by
E1). `wallets:30` and `wallets:31` (`wallet.confirm` without the host-request flag) are always
shadowed by the two flag rows because the interpreter enters that screen only during a host
request; `wallets:6` needs the click on the literal label `title`; `core:20` (`mnemonic.new`
"toggle") is a click row without a button.

### Part B: no single-variable setup reaches a row the fresh device does not reach

| setup (one variable changed) | rows | new | lost |
|---|---|---|---|
| `card_data`, `card_inserted`, `key_saved`, `mnemonic_loaded`, `recover_text`, `recover_valid`, `sd_present`, `wallet.name`, `first_boot` | 183 | 0 | 0 |
| `network` = `liquidv1`, `liquidtestnet`, `elementsregtest` | 183 | 0 | 0 |
| `host.qr.enabled` = false | 180 | 0 | 3 |
| `host.sd.enabled` = false | 179 | 0 | 4 |
| `has_lock` = false | 177 | 0 | 6 |
| `has_show_mnemonic` = false | 171 | 0 | 12 |
| `has_storage_button` = false | 170 | 0 | 13 |
| `rename_text` = `x` | 182 | 0 | 1 |
| `pin_set` = true (no PIN stored) | 1 | 1 | 183 |

- A guard variable the user can change on the screen (the network, a saved key) is already
  covered: the search clicks its way there. Turning a capability off only removes rows.
- `pin_set` without a `pin` is a broken setup: the device is locked and every PIN is wrong, so
  the search ends on the lock screen after one row. A setup that sets `pin_set` must set `pin`.
- The rows E2 gained beyond a fresh device (+6, to 189) come from setups that carry state, not
  from guard variables: a device with a PIN and no key, one attempt left, three attempts left.

So the gap at the end of E2 has a complete account: 54 rows dead under every setup (E1), 16 live
rows no path reaches (4 need a harness change each way described above, 12 one of three changes),
and 0 rows that a better story setup alone would add.

## What it would buy

| change | rows | also |
|---|---|---|
| answer setlabel and slip77 through the table | 4 | removes a wrong answer (slip77 Cancel gives `success`) |
| apply the `"$digits"` row | 1 | one place less where the interpreter knows the spec |
| scenario variable for the signing stages | 7 | the prompts of the pipeline become testable in every executor |

From a fresh device the search would reach 189 of the 205 live rows instead of 183. The gains of
E2's three stateful setups (+6) and of the subclass (+12) do not overlap, so the two together
would reach at most 201; that combination was not run.

## Limits

- The subclass is a demonstration, not a proposal to copy: the right fix is in
  `python/specter_harness/spec.py` (and the Rust model, which has the same three places:
  `Action::Digits` bypasses the table in `lib.rs`, the host flow answers inline).
- The scenario variable replaces prose guards by convention; which PSBT shapes exist is
  knowledge the model does not have, so the convention would have to be agreed with the author
  of the spec.
- Part B tries one variable at a time. Pairs (for instance a loaded key without a first boot)
  are what the stateful setups of E2 cover; the search does not enumerate them.

## Proposed changes (not made)

1. In both interpreters, answer every prompt of a host flow through the table (the step-wise
   mode the Robot spec target already uses), and let `digits` take the `"$digits"` row.
2. Replace the prose guards of the `tx.sign` pipeline by a scenario variable agreed in the
   spec, or declare `wallets:33` dead in the tables.
3. Make the story setup refuse `pin_set` without `pin` (`tools/validate_spec.py`).
4. Count rows like `wallets:6` and `core:20` as dead in `coverage.py`: no keyword can produce
   their action.
