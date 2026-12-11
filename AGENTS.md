# AGENTS.md: specte-rs

A port of Specter-DIY to Rust, driven by behaviour captured as data: stories in
`spec/stories/*.json` describe the legacy firmware, a spec model (`spec/`), the legacy
simulator and the Rust model (`rust/`) replay them, and generated Robot suites
(`tests/robot/`) run the same stories on every executor. `README.md` explains the executors,
`docs/framework.md` the method, `docs/research/` the research behind it.

## Start of every session

1. `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/status.py`: the generated status: gate
   result, coverage, work list, port map. Numbers come from here, never from a note.
2. `docs/windows/`: notes of the current supervisor window: what the owner decided, what is
   owner-gated, and the wake protocol in the newest file there.
3. `docs/coordination/README.md`: the coordination runbook (merge procedure, `tools/land.sh`,
   starting and ending a lane, handoff index). `docs/handoff/hermes.md` is closed and kept as
   historical record only.
4. `docs/research/continuous-improvement.md`: how the production loop and the improvement
   loop work together. `docs/research/experiment-backlog.json`: the improvement backlog, one
   entry per bounded change, each with evidence and a baseline.
5. `docs/playbook/README.md`: the owner's playbook: parts, decisions D01-D17, task files.
6. `docs/coordination/DECISIONS.md` and `docs/coordination/MILESTONES.md`: the owner's
   decisions in force, the milestone in course, and how a lane claims an issue. Claim before
   you start: a comment on the issue. Two lanes never work on one issue.
7. `README.md`, "What this is, and what it is not": the direction of the project.

## An implementation unit

`tools/supervisor.py` starts units as `opencode run` with `docs/prompts/supervisor-brief.md`.
The brief lists the files an implementation agent never touches and the files that are
generated. A session that is not such a unit keeps to the same list unless the owner says
otherwise in that session. An improvement session uses `docs/prompts/process-improvement.md`.

## Land early

The owner's direction of 2026-12-11: merge early and clean up later; one direction, not parallel
developments (`docs/windows/2026-12-11-ownership.md`, section 1).

- One unit is one pull request, landed the day it is made; what cannot land is split into what
  can, or its pull request says what it waits for.
- Before a unit: `git fetch`, read the last twenty commits of `main` and the open pull requests,
  and say on your own pull request how it relates to them.
- A draft older than a day is landed, split or closed, with the reason on it.
- Merges are sequential, behind the claim of the integration point (#50):
  `docs/coordination/README.md`, "The merge procedure".
- A pull request of documents only takes the same road: the gate, the evidence, the claim, the
  merge, the release.
- A lane ends when its unit is merged and the coordinator says nothing more is wanted
  (`docs/coordination/README.md`, "The end of a lane").

## Rules that hold for every session

- A lane commits and pushes to its own branch at each stop. A pull request merges when the
  full gate passes and its evidence is on it (`docs/coordination/DECISIONS.md`, D1); no
  word is asked for that. The owner's word is still needed for what the rules below keep to
  the owner: a change to what judges the work, and anything at the bench. An unattended
  window grants what its note in `docs/windows/` says, for its duration only.
- No agent changes what judges its own work (`tools/gate.sh`, `tools/supervisor.py`,
  `tools/validate_spec.py`, `tools/compile_spec.py`, `tools/gen_robot.py`,
  `python/specter_harness/`). Such a change is proposed and tested in a separate
  infrastructure worktree.
- Generated files are regenerated, never edited by hand: `rust/model/spec.json`,
  `tests/robot/`, `spec/stories/recorded*.json`, `spec/legacy-map.json`, `port/map.json`.
- Another lane's worktree, branch or running unit is not touched. Nothing a session runs
  kills a process it did not start.
- Heavy jobs run one at a time, through `heavy` on the host. Nothing inside a heavy job
  calls `heavy` again, and no command begins `heavy heavy`: `tools/specgen/verify_tier.py`
  already runs its cargo build through `heavy`, so it runs plainly. Since 2026-12-09 a
  `heavy` inside a heavy job does not queue: it runs in that job's turn, and the journal
  says `nested`.
- Hardware is owner-gated: no flashing and no device action without the owner's word for
  that action.
- Test material is synthetic (the test mnemonic of the stories). No real secret, key or seed
  is typed, pasted, committed or sent to a model provider.
- `build/` is not committed. A finding keeps its evidence under `docs/research/experiments/`.
- What this is: a mirror of existing wallets on a Rust backend (README, "What this
  is, and what it is not"), an experiment in agentic porting and in auditing by
  reimplementing. It is not a wallet for mainnet, and it is not a fork of the wallets
  it mirrors: their repositories are read, never changed.
- Prefer a crate in use to code of our own for crypto and primitives: keys, signatures,
  hashes, seeds, scripts, descriptors, the encodings of the wire and of the QR codes. The
  crates the Rust wallet ecosystem builds on are listed in
  `docs/research/experiments/2026-12-09-rust-wallet-ecosystem.md`. This is advice, not a
  gate. To write one of these ourselves, open an issue on this repository that says why,
  and name it in the module. Mocks and stand-ins in tests (the recorded answers, a fake
  device) are fine and need no issue.
- Report in English. A session ends with six headings: Outcome, State, Validation, Blockers,
  Next, Cleanup.

## The reasoning effort of a session

The default is the maximum: design, security and anything that touches a file which judges
the work need it. A simple session goes to the `simple` subagent instead (`opencode.json` in
this repository: the default model with a low reasoning effort; `--agent simple` on a
one-shot run, or the subagent `simple` from a session). Simple means short and mechanical:
the review of one diff, rows of a ledger, a formatting pass, a rename. On 2026-12-10
reasoning ran at 1.1 to 2.1 times the output of the sessions of this host, all of them on
one plan.
