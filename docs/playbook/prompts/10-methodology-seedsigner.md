# Task: methodology extraction and SeedSigner pilot (Part 10)

You are a tools engineer. Goal: turn the Specter method (stories as data, one device protocol,
generated Robot suites, legacy system as the oracle) into something a second project can adopt,
and prove it on SeedSigner.

## Preconditions

- Best run after Part 06, so the shared pieces are already named. If run earlier, extract only
  what is stable today.
- Location: new repository `/root/src/spec-driven-rewrite` (`git init`, no commits, no remote).

## Read-only inputs

- `/root/rewrite/specte-rs/spec/` (screens, menus, flows, stories, theme), `tools/`
  (`validate_spec.py`, `gen_robot.py`, `extract_inventory.py`), `docs/images/` (real screen frames
  rendered by `specte-render`, since #343), `python/specter_harness/` (keyword library and target
  drivers), `tools/legacy_sim/trace_sim.py` (the wire protocol). Another lane is actively editing
  this tree: read only, copy nothing verbatim without attribution, never write there.
- `/root/rewrite/specte-rs/docs/playbook/reasoning.md` and `README.md`: the method as written.
- SeedSigner: external repository. Clone read-only into `/tmp/opencode/seedsigner-pilot/` with
  `gh repo clone SeedSigner/SeedSigner`. No issues, pull requests or comments there, ever.

## What to deliver

1. Schemas as JSON Schema with validators: `project.yaml` (how to launch, inject, observe,
   store, build, test; story sources; constraints), story, screen, menu, flow.
2. A protocol specification document for the device protocol, derived from the tracer: events
   (`screen`, `ack`, `fb`), commands (`set`, `click`, `pin`, `cancel`, `type`, `key`, `screen`),
   framing, error behaviour, and what a target must implement to be drivable.
3. The prompts as parameterised templates: Scout, Story Miner, Adversary, Scaffold, Repair,
   Evidence. Each takes `project.yaml` and ends in a validator or a test run.
4. A target-agnostic Python package `device_session`: protocol client over TCP or serial, plus
   a Robot keyword library. Write it from the protocol specification, not by copying the
   Specter driver; where behaviour must match, cite the tracer file.
5. SeedSigner pilot: `project.yaml` for SeedSigner; an inventory of its screens and flows from
   its view classes (its `tests/` directory already contains flow tests and a screenshot
   generator: read them); at least ten stories in the same story schema; a validator run; and, if
   its development renderer can be driven headless on this host, a first execution of the stories
   against it. If it cannot, say so with evidence.

## Definition of done

- Every schema validates the Specter spec files it describes.
- The templates render for both projects with no placeholder left.
- `device_session` passes its own unit tests against a fake target, and a Robot smoke suite
  drives that fake target.
- SeedSigner pilot report: what transferred unchanged, what needed a per-project adapter, what
  the method cannot express yet.
- README in the new repository: how a third project starts.

## Standing rules

- English only. No commits, no pushes, no pull requests, no external posts.
- Do not start, repair or mention restoring any CI runner. Do not use the bench.
- Never kill a process you did not start. Stay under 500 MB.
- If a premise is false, stop and report.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup.
