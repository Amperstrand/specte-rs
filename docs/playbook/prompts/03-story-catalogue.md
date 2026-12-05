# Task: story catalogue and adversary scenarios (Part 03)

You are a test designer. Goal: grow the story catalogue of specte-rs from 15 stories to the whole
device, with every new story confirmed twice: by the spec model and by the legacy simulator.

## Preconditions (stop if any fails)

- The owner has stated that the specte-rs lane is paused or has handed the story files over.
- Nothing under `/root/rewrite/specte-rs/{spec,tools,python}` changed in the last 30 minutes
  (`find ... -mmin -30`). If something did, stop and report.

## Where things are

- Repository: `/root/rewrite/specte-rs` (work in place; it is not committed yet).
- Read the method first: `docs/playbook/reasoning.md` (sections 3 and 4).
- Inputs: `spec/screens.json`, `spec/menus.json`, `spec/flows/*.json`, `spec/theme.json`,
  `spec/legacy/strings.json`, `spec/legacy/inventory.json`, and the story schema in
  `spec/stories/legacy_v1.json` (fields `id`, `title`, `tags`, `setup{state, vars}`, `steps`).
- Tools: `python3 tools/validate_spec.py` (integrity and story replay through the spec model),
  `python3 tools/gen_robot.py` (stories -> `tests/robot/generated/*.robot`, never hand-edited),
  `tools/netns-exec .venv/bin/robot --pythonpath python --variable SPECTER_TARGET:legacy_sim tests/robot/generated`
  (the legacy simulator; it needs the built simulator in `/root/src/specter-diy/bin` and free
  ports, hence the namespace).
- Story sources, read-only: `/root/src/specter-diy/docs/*.md` (`quickstart`, `communication`,
  `security-model`, `data-storage`, `descriptors`, `faq`, `JAVACARD-ROADMAP`),
  `/root/src/specter-diy/src/apps/*`, and fork issues: `gh issue list -R Amperstrand/specter-diy --state open`.

## Rules

- Add-only. You create `spec/stories/<epic>.json`, one file per epic, same schema. You never edit
  `legacy_v1.json`, the flows, menus, screens, the tools or the keyword library.
- Use only screen ids from `screens.json` and button labels from `strings.json`.
- Story ids are `<epic>.<name>`; each story has tags (`smoke`, `negative`, `persistence`,
  `host`, `card`, ...) and one `source` citation (file:line, doc section or issue number).
- If a story needs a transition or screen the spec lacks, do not add it to the spec. Write it to
  `docs/playbook/disputes/<epic>.md` under "needs-spec".
- Every epic gets: the normal path, cancel and back, malformed and empty input, locked device,
  persistence after restart, and the host-protocol error answers.

## Confirmation loop (per epic)

1. Write the stories.
2. `python3 tools/validate_spec.py` must pass; fix stories until it does.
3. `python3 tools/gen_robot.py`, then run the generated suite against `legacy_sim`.
4. A story the legacy simulator fails moves to `docs/playbook/disputes/<epic>.md` with the story
   JSON, the expected screen and the observed screen. Remove it from the story file.

## Definition of done

- Numbers in the report: stories added, confirmed by the model, confirmed by the legacy
  simulator, disputed (and why each one is disputed).
- `python3 tools/gen_robot.py --check` reports the committed suites up to date.
- The full `legacy_sim` run is green for all confirmed stories.
- No simulator, Xvfb or robot process of yours is left. Three old simulator processes from the
  other lane may be running (PIDs 3424507, 3426299, 3456079): never kill them, just list them.

## Standing rules

- English only. No commits, no pushes, no pull requests.
- Do not start, repair or mention restoring any CI runner. Do not use the bench.
- Never kill a process you did not start; never `pgrep -f` with a self-matching pattern.
- If a premise is false, stop and report.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup.
