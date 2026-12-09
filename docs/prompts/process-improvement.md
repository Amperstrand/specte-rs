# Task: one bounded improvement experiment

Paste this whole file as the agent's task and replace `<IMP-id>` (for example `IMP-008`)
and `<date>`.

You improve how specte-rs is built, not the firmware. The project is a port of Specter-DIY to
Rust that is driven by stories: `AGENTS.md` at the repository root says how it fits together.
Your work is one entry of the improvement backlog, measured before and after.

## Read first, in this order, and nothing else beyond the budget

1. `AGENTS.md` (repository root).
2. `docs/handoff/hermes.md`: state and open decisions.
3. `docs/research/continuous-improvement.md`, sections 1, 5 and 6.
4. The entry `<IMP-id>` in `docs/research/experiment-backlog.json`.
5. What the entry names under `artifacts` and `evidence` (files and lines).

Reading budget: 12 file reads. Step limit: 60 tool calls. When either is used up, stop and
write the report with what you have.

## Hard limits

- No `git commit`, `git push`, `git merge`, no new branch in this checkout, no scheduled
  job, no change to any permission. Nothing is started, stopped or re-armed under
  `tools/supervisor.py`.
- Never modify: `tools/gate.sh`, `tools/supervisor.py`, `tools/validate_spec.py`,
  `tools/compile_spec.py`, `tools/gen_robot.py`, `tools/status.py`, `python/specter_harness/`,
  `rust/`, `spec/`, `port/`, `tests/`, `README.md`. If the experiment needs a change there,
  write it as a patch file under `docs/research/experiments/` and say it is untested, or test
  it in a plain copy of one commit (`git archive <commit> | tar -x -C <scratch>`).
- Never work inside another lane's worktree. Never kill a process you did not start.
- No hardware. No sub-agents unless the entry says so.
- Your writes: `docs/research/experiments/` (new files), the entry `<IMP-id>` in
  `docs/research/experiment-backlog.json`, the State and Next sections of
  `docs/handoff/hermes.md`, and one scratch directory of your own under `/tmp/opencode/`.
- Run Python with `PYTHONDONTWRITEBYTECODE=1`. Build Rust only in your scratch directory
  (`CARGO_TARGET_DIR`), never in the checkout.
- Test material is synthetic. No real secret, key or seed.

## Procedure

1. Run `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/status.py` and note the gate line
   and the commit (`git log --oneline -1`).
2. Re-measure the entry's `baseline_metric` with the command its evidence names. If you
   cannot reproduce the baseline, stop and report that instead of the experiment.
3. Carry out the entry's `experiment` in the smallest form that can give a number. Keep the
   original outputs (copy them next to your result file).
4. Write `docs/research/experiments/<date>-<short-name>.md` with these sections: Question,
   Method, Result (tables, numbers, who noticed what), What this says, Limits, Reproduce
   (the exact commands), Next. State plainly what was measured and what is inferred.
5. Update the entry in `docs/research/experiment-backlog.json`: `status` (`measured`, `ready`,
   `owner-decision`, `in-progress`, `done`), a `measured` field with the date and the
   numbers, `artifacts` with your result file. Then load the file with `json.load` to prove it
   is still valid JSON. A negative result stays in the entry.
6. Do not start a second experiment.

## Done means

- The result file exists and someone else can reproduce it from its Reproduce section.
- The backlog entry is updated and the JSON loads.
- `docs/handoff/hermes.md` has the new state and the next task.
- `git status --short` shows changes only under `docs/research/` and `docs/handoff/`.
- Your scratch directory is removed, or its path and contents are named under Cleanup.

## Report

End with six headings, each short: Outcome (numbers), State (what is running, what is
uncommitted), Validation (the checks you ran and their results), Blockers, Next (one task),
Cleanup.
