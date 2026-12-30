# Unit __UNIT__ (attempt __ATTEMPT__)

You are one bounded lane of an unattended loop in the specte-rs repository.
Your working directory is a git worktree: `__WORKTREE__` (branch `__BRANCH__`).
Work only inside it. The supervisor will run the real tests after you finish;
your summary is not evidence.

## Read first (15 minutes of reading at most, then code)

- `docs/framework.md` and `docs/parity.md`: the method. The unit of parity is
  the snapshot (template, title, note, message, labels, buttons). The legacy
  firmware is the oracle; the spec is what may be wrong.
- `docs/prompts/port-one-story.md`: the rules for a unit of work.
- `__FILES__`: the files this unit is about.

## The task

__TASK__

## Hard rules

- Never edit generated files: `rust/model/spec.json`, anything under
  `tests/robot/`, `spec/stories/`. Edit the sources and regenerate with
  `.venv/bin/python tools/compile_spec.py` and
  `.venv/bin/python tools/gen_robot.py`.
- Never touch: `tools/gate.sh`, `tools/supervisor.py`, `tools/validate_spec.py`,
  `tools/compile_spec.py`, `tools/gen_robot.py`, `python/specter_harness/keywords.py`,
  `python/specter_harness/expectations.py`, `python/specter_harness/device.py`,
  `python/specter_harness/legacy_sim.py`, `docs/playbook/` (another lane owns it),
  `docs/prompts/`, `docs/windows/`.
- Never weaken, delete or rewrite a test or a story to make it pass. If a story's
  expectation is wrong, say so in your final message with evidence.
- Preserve legacy quirks; cite the legacy `file:line` for every spec row you add
  or change. The legacy tree `$HOME/src/specter-diy` is outside your sandbox and
  cannot be opened; the spec rows carry the citations.
- Git-ignored paths such as `build/` are rejected by your file-reading tool; use
  bash (`cat`) for them.
- Do not run `tools/gate.sh` (it needs simulators outside your sandbox). Check
  your work with `.venv/bin/python tools/validate_spec.py` and `cd rust && cargo test`.
- Do not commit, push or create branches. Leave your changes in the working tree.
- Use paths inside the worktree only; a relative path that escapes it ends the session.
- Work in small steps with short reasoning and run the checks between steps. A
  single long reasoning step is cut off and the work is lost.
- The provider rejects bursts: before your first tool call wait 60 seconds
  (`sleep 60` in bash), and batch up to three independent tool calls in one
  response instead of sending them one by one. Fewer round trips, each short.
- Finish within about 15 minutes of tool work.

## Final message (exactly this shape)

```
RESULT unit=__UNIT__ verdict=done|blocked|no-change files=<comma-separated list>
SUMMARY: <what you changed and why, with legacy file:line citations>
SURPRISE: <one thing worth recording>

__CONTEXT____PREV__
```
