# Handover: overseeing the two loops of specte-rs

Updated 2026-12-06 22:15 UTC by the second improvement session (OpenCode), for IMP-020 and the
night window; before that 16:15 UTC. First version 2026-12-06 10:36 CET by the first improvement
session (OpenCode, Herdr pane `w16:p2J`). For
Hermes, or any session that starts without memory of earlier sessions. Read time about six
minutes. When you hand over, replace the State and Next sections and add a line to the claim
log; keep the rest.

## 1. What you are looking at

- Two loops, one picture: `docs/research/continuous-improvement.md`, section 1.
- The production loop runs on its own: `specte-supervisor.service` (a systemd user unit,
  started by hand). The last armed entry of the window note says
  `--until 2026-12-06T14:58:13Z` with one lane, because the account is shared with about
  eight other agent streams. A unit is an OpenCode agent in
  `/root/src/worktrees/specte-rs-<unit>`, judged by `tools/gate.sh`; a green unit lands on
  `main` as a fast-forward. That window has ended (section 2).
- The improvement loop has no scheduler and no unit kind yet. It is this handover, the
  backlog `docs/research/experiment-backlog.json`, the scripts under
  `docs/research/experiments/` and a session like yours.

## 2. State at handover

Replaced 2026-12-06 15:55 UTC by the second session. The first three bullets, and the bullets
on the legacy map, the work list and IMP-020, replaced 2026-12-06 22:15 UTC by the same
session. Times are UTC.

- **A night window is open.** Read `docs/windows/2026-12-06-night-unattended.md` first. A
  Hermes session may commit and push by explicit path until 2026-12-07 05:10 UTC, and may arm
  the production supervisor with one lane once it judges its queue clear. That grant names
  the stories and spec rows of IMP-020 as still owner-gated: it is not committed under it.
- `main`: `7de5d96` (21:34, window notes), pushed, three commits of that window after
  `76d2683`: both maps regenerated from a full gate, and the `arc` and `mbox` widget types.
  The window's ledger says the full gate passed on `main` at 21:33 UTC, 55 tests on each
  executor. At 22:03 UTC no supervisor was running and `tools/supervisor.py --dry-run`
  offered one unit, `divergence:text-saved`: the trap path of the work-list bullet below, not
  a path of IMP-020.
- **IMP-020 is done and not committed.** Six hand-written stories and the spec rows they need:
  `/root/src/worktrees/specte-rs-imp-020` (detached at `7de5d96`) and
  `docs/research/experiments/2026-12-06-process-improvement/imp-020.patch`, six files, applies
  on `main`. Result: `docs/research/experiments/2026-12-06-imp-020-six-divergences.md`.
  Verified by hand on `76d2683` and again on `7de5d96`: `validate_spec` 0 of 120 stories
  failed; the 61 gate-tier and the 59 nightly stories pass on the spec model, on the Rust
  simulator and on the legacy simulator; `cargo test` ok. `gate.sh` was not run. After the
  patch the two port map checks of the gate fail, and the legacy map is stale, until the maps
  are regenerated (`tools/gen_port_map.py`, `tools/legacy_map.py --write`).
- **The legacy map goes stale after every change to the spec.** It counted 254 transitions
  against 259 until the night window regenerated it (`3cd7a14`). `tools/gate.sh` still never
  runs `legacy_map.py --check`; only the reconcile step of the supervisor rewrites the map, so
  the patch of IMP-020 makes it stale again. Found by the Hermes run (IMP-001).
- The day in the ledger: 58 rows, 06:54 to 14:00: 18 green, 38 red, 2 parked. Of the 38 red,
  31 are one fault of the morning (the `.venv` worktree setup).
- Spec: 105 states; 101 date from the first commit of the spec, 4 were added on 2026-12-06.
  With the patch of IMP-020: 108 states, 272 transitions, 120 stories.
- **The work list is a trap.** Its two recorded paths, `crawl.010` and `edge.038`, are the same
  path, and the stories are wrong, not the spec: they fail on the firmware (Experiment A).
  Two green units were spent on this path (`6a4a8f8`, `c525e7b`), 51 minutes of agent time,
  and the path came back. Do not take a work-list story as it stands; replay it on the
  firmware first (`docs/research/experiments/2026-12-06-process-improvement/replay_stories.py`).
  The supervisor's queue unit `divergence:text-saved` is this path (`alert.xpub_saved`): it
  does not clear when IMP-020 lands, and a unit sent on it is asked to make a
  wrong story.
- Six paths on which the spec model and the firmware differ, as stories with their steps:
  `docs/research/experiments/2026-12-06-process-improvement/confirmed-divergence-stories.json`
  (ten stories, six paths; the input of IMP-020, which is done).
- Measured by the second session, nothing changed in the firmware, the tools or the rules:
  `docs/research/experiments/2026-12-06-experiment-a-crawler-identity.md` (A),
  `2026-12-06-experiment-c-atlas.md` (C), `2026-12-06-experiment-d-wallet-core.md` (D),
  `2026-12-06-hermes-discovery-test.md` (F), `2026-12-06-references.md`; patches and
  scripts in `2026-12-06-process-improvement/`.
- Not committed, waiting for the owner's word. Tracked files modified: 9 (8 in the playbook,
  1 in `docs/windows/`). Untracked: `AGENTS.md`, this file,
  `docs/research/continuous-improvement.md`, `docs/research/experiment-backlog.json` (24
  entries), `docs/research/experiments/`, `docs/prompts/process-improvement.md`, and in the
  playbook: `capability-map/`, `findings/`, `seed-signer/`, `prior-art.md`, the prompts 00 to
  10a and `note-to-lane-2026-12-05.md`.
- Outside `main`: the wallet crate `specte-wallet`, worktree
  `/root/src/worktrees/specte-rs-wallet-core`, branch `amperstrand/specter-wallet-core`,
  uncommitted (`b2a2aa6`). A patch that puts the crate behind one trait in the model is
  ready and applies to `main`: `2026-12-06-process-improvement/wallet-core.patch`.
- Owner-gated: hardware, every commit, every scheduler change, every change to a tool that
  judges the work (`tools/gate.sh`, `tools/supervisor.py`, `tools/status.py`,
  `tools/coverage.py`, `tools/validate_spec.py`, `tools/compile_spec.py`,
  `tools/gen_robot.py`, `python/specter_harness/`).

## 3. What the first session did

Everything was measured; nothing in the firmware, the tools or the rules was changed.

- Seeded 13 defects into an isolated copy: 6 noticed, 7 alive
  (`experiments/2026-12-06-seeded-defects.md`).
- Sent 8 host requests to both models: 2 answers differ between the models, 3 malformed
  requests are accepted by both (same file).
- Wrote the backlog: 17 entries, `IMP-001` to `IMP-017`, each with evidence and a
  baseline; 6 measured, 1 ready, 1 waiting for a decision, 9 proposed.
- Read how Hermes loads project context (its source, `agent/prompt_builder.py` and
  `agent/subdirectory_hints.py`): `AGENTS.md` is the entry point.
- Created `AGENTS.md`, this handover, the improvement task text and the pointers.
- Ran the discovery test: one fresh OpenCode session found everything
  (`experiments/2026-12-06-discovery-test.md`), and found four errors in these files, since
  corrected.

## 4. Verified, inferred, not done

| statement | state |
|---|---|
| the gates pass with 7 of 13 seeded defects alive | measured at `2e0ddf8`, 10:09 CET |
| the two models disagree on two of eight requests | measured in the models; the legacy answers were read from the legacy source, not replayed |
| the Robot suites would notice the same defects as the validator | inferred from shared expectation code; the suites were not run for this |
| the reconcile step pushes without a gate; the cargo step is a grep; the full gate runs before the rebase | read in `tools/supervisor.py` and `tools/gate.sh` at `2e0ddf8` |
| red ledger rows are mostly one infrastructure fault and its retries (32 of 36) | counted in the ledger at 10:18 CET |
| a fresh OpenCode session finds the backlog and the handover through `AGENTS.md` | measured once, 10:23 to 10:29 CET: yes, in 3 file reads and 2 commands |
| whether the gate is green on the current `main` | not measured by this session; the night window's ledger says its full gate passed on `7de5d96` at 21:33 UTC, 55 tests on each executor, after it regenerated both maps; before that the checkout's own last full run was a FAIL at 07:55 UTC on `gen_port_map --check`; IMP-001 |
| the legacy map goes stale after a change to the spec, and the gate does not check it | it was stale on `76d2683` (254 transitions against 259) until the night window regenerated it (`3cd7a14`); `tools/gate.sh` has no mention of the map, and the patch of IMP-020 makes it stale again; IMP-001 |
| a fresh Hermes session finds the backlog and the handover through `AGENTS.md` | measured once, 15:50 to 15:58 UTC, in a read-only sandbox: yes, in 28 tool calls (17 reads, 5 searches, 6 commands); it named IMP-020 and the trap; `2026-12-06-hermes-discovery-test.md` |
| six paths on which the spec model and the firmware differ | measured at `3009a11`, replayed on the legacy simulator; kept with their steps in `2026-12-06-process-improvement/confirmed-divergence-stories.json`; fixed in the worktree of IMP-020, not committed (section 2) |
| the wallet crate equals the firmware on 18 of 18 answers (fingerprint, eight xpubs, two mnemonics) | measured on the legacy simulator in a scratch copy of `3009a11`; `2026-12-06-experiment-d-wallet-core.md` |
| anything on hardware | not done, not allowed |

## 5. Next, in order

Replaced 2026-12-06 15:55 UTC by the second session; item 1 and items 12 to 14 replaced or
added 2026-12-06 22:15 UTC by the same session. "Needs a word" means the owner's word for that
action. Nothing below is started, except IMP-020: done in a worktree, not committed.

Production (the firmware):

1. **IMP-020, done, waits for a word to commit.** Six stories and the spec rows are in the
   worktree `specte-rs-imp-020` and in `2026-12-06-process-improvement/imp-020.patch`; they
   pass on the spec model, on the Rust simulator and on the legacy simulator (section 2).
   Landing takes: the patch on `main`, the full gate, both maps regenerated, the commit of
   six files and two maps. Needs a word for the commit.
2. **IMP-007** (small, then medium): land
   `2026-12-06-process-improvement/wallet-core.patch` once the wallet crate is committed
   (the literals behind one trait; 15 unit tests and the 114 stories pass; the crate's
   answers equal the firmware on 18 of 18). Then the stories of IMP-016 with expectations
   from the firmware, then set the real core in the simulator. `signmessage` is open.
   Needs a word for `rust/model`.
3. **IMP-016** as written (two hand-written stories); the firmware's answers are recorded in
   `2026-12-06-experiment-d-wallet-core.md`.

Do not dispatch a unit for `crawl.010` or `edge.038` (section 2).

Improvement (the process):

4. **IMP-021** (small): before a unit is dispatched for a work-list story, replay the story
   on the legacy simulator and queue it only when it replays. Two units were spent on wrong
   stories on 2026-12-06. Needs a word (supervisor).
5. **IMP-018** (small): states seen counted from the trace of the story replays instead of a
   key lookup: 71 credited today, 66 reached. Needs a word (`tools/coverage.py`).
6. **IMP-003 with IMP-019** (medium): the crawler keys a screen by how it was reached, and
   types a valid phrase. One crawl of 80 sessions, then a new recording, which renumbers the
   recorded stories (IMP-011). Needs a word (`tools/crawl_legacy.py`, a new recording).
7. **IMP-001** (small to medium): the expected number of tests per suite (`cargo-nextest`
   is installed and reports it), the exit status of cargo instead of a grep,
   `validate_spec` before every reconcile push, the full gate on the rebased commit.
8. **IMP-005** (small): the atlas generator moves from the experiment folder into the tree
   and runs after each green unit. It reads committed artifacts and the ledger only.
9. **IMP-008** (small): stories for the seven alive defects; re-run `seeded_defects.py`;
   target 13 of 13.
10. **IMP-015** (small): a cause per ledger row in `tools/status.py`; a rebase conflict
    retries instead of turning red.
11. **IMP-011** (medium): the recording under `spec/recordings/`; story ids from the action
    sequence.
12. **IMP-022** (small): a `rust_sim` run can start a simulator built from another checkout.
    Every checkout builds into `/root/.cargo-target` and the harness takes the first binary
    it finds there. Seen once on 2026-12-06, 6 of 6 stories judged on another lane's build.
    Needs a word (harness).
13. **IMP-023** (medium): the storage menu's round trips in the spec model (`Back` twice after
    Save key where the firmware needs one press), its file list, and a way for a story to
    choose a file. Needs a recorded path that saves a key first; the story vocabulary needs
    a word (harness).
14. **IMP-024** (small): `validate_spec` does not flag a value template the model cannot
    evaluate. Needs a word (`tools/validate_spec.py`).

Entries 4 to 11, 12 and 14 change files that judge the work or belong to a lane: they are
proposals until the owner says yes.

Before the production supervisor is armed: its one queue unit, `divergence:text-saved`, is
the trap path of section 2 (`crawl.010`, `edge.038`, `alert.xpub_saved`), not IMP-020. IMP-021
exists for it; a unit sent on it is set a wrong story to make pass.

What a session may do without a new word: measure, and write the result under
`docs/research/experiments/`. Three measurements worth doing next, none started: which model
code no story reaches (`cargo-llvm-cov`, not installed, so a word to install); whether
`cargo-nextest` runs the story suites unchanged; whether AALpy learns the main menu of the
legacy simulator within one session's budget (`2026-12-06-references.md`).

## 6. How to claim

Follow `docs/prompts/process-improvement.md` with the entry's id. Add a line here before you
start and one when you stop.

| when (CET) | session | entry | outcome |
|---|---|---|---|
| 2026-12-06 09:30 to 10:45 | opencode `w16:p2J` | IMP-001, 008, 014, 015, 016, 017 measured; the other eleven written from evidence | backlog and entry points written; no rule, tool or firmware file changed |
| 2026-12-06 14:04 to 16:15 UTC | opencode, second improvement session | IMP-002, 003, 005, 007, 014 measured; IMP-018, 019, 020, 021 written; 001, 011, 015, 016, 017 extended | five result files (experiments A, C, D, F and the references), two patches, six scripts and the six divergent paths as a story file, under `docs/research/experiments/`; no rule, tool or firmware file changed. One query meant as read-only (`crawl_legacy.py stories`) rewrote the two generated story files and `mismatches.json` in the checkout with identical content: no difference against `main`, but the age the status line shows for the work list is that of the rewrite. |
| 2026-12-06 21:17 UTC | opencode, second improvement session, resumed | IMP-020 in progress | the owner's word given ("go"); a unit's work by hand: six hand-written stories and the spec rows they need, in a detached worktree at `76d2683`; nothing committed |
| 2026-12-06 21:10 UTC to 05:10 UTC | Hermes (CLI session) | the night window: `docs/windows/2026-12-06-night-unattended.md` | the owner's word given ("plan and execute ... for the next 8 hours committing and pushing frequently"); window note, full gate and both maps pushed (`3cd7a14`); `arc` and `mbox` as units in a worktree; supervisor-arm watcher W1; no judging tool changed (the `RENDERED_WIDGET_TYPES` sync goes as a PR) |
| 2026-12-06 21:17 to 22:15 UTC | opencode, second improvement session, resumed | IMP-020 done, not committed; IMP-022, 023, 024 written; one evidence line on IMP-021 | six stories and the spec rows in the worktree `specte-rs-imp-020` (detached at `7de5d96`) and as a patch; verified on the spec model, the Rust simulator and the legacy simulator, on `76d2683` and on `7de5d96`; three findings as entries; no rule, tool or firmware file changed; nothing committed; `gate.sh` not run |
| 2026-12-06 22:30 UTC | Hermes cron, TEST FIRE of the research wake (not the night window session) | EXP-E, first step only: coverage of one generated story with `tools/coverage.py` | test fire: own worktree `specte-rs-research-20261206`, branch `research/EXP-E-20261206`; in progress. EXP-A stays with the night window. |
| 2026-12-06 22:29 to 22:39 UTC | Hermes cron, TEST FIRE of the research wake (not the night window session) | EXP-E, first step only: stopped | done as a test fire: PR #7 (https://github.com/Amperstrand/specte-rs/pull/7), branch `research/EXP-E-20261206`, commit `42cd2fb`: `tools/research/story_coverage.py` (new), `docs/research/exp/e/2026-12-06-story-transition-baseline.md`, registry `EXP-E` from `proposed` to `running`. No story amplified, no mutant run; the mutation baseline waits on a mutation tool for Rust (Q3). Nobody holds EXP-E now. Worktree removed. |

The times of the first line are CET, of the second UTC.

## 7. What not to do

- Do not start, stop or re-arm `specte-supervisor.service`, and do not touch the worktrees
  `/root/src/worktrees/specte-rs-divergence-*`: a unit may be running there.
- Do not commit, push or schedule. Do not add a cron job or a Hermes job: the draft in
  section 9 is for the owner to decide.
- Do not change a file that judges the work: `tools/gate.sh`, `tools/supervisor.py`,
  `tools/validate_spec.py`, `tools/compile_spec.py`, `tools/gen_robot.py` and
  `python/specter_harness/` (the list of `AGENTS.md`), and `tools/status.py` and
  `tools/coverage.py`, which report on the work and are held to the same rule. The rule of
  the backlog names four of these; `AGENTS.md` is the owner's file and the shorter list.
- Do not run `hermes -z` outside a read-only sandbox: one-shot mode bypasses every approval
  and its default toolset has a shell. The sandbox tested on 2026-12-06:
  `docs/research/experiments/2026-12-06-process-improvement/hermes-sandbox.sh`.
- Do not write to `/root/.hermes/memories/MEMORY.md`: it is at its size cap.
- Do not run anything on hardware.

## 8. Decisions open with the owner

1. Commit the uncommitted files of section 2, or move them.
2. Allow the rule changes of IMP-001 and IMP-018, in an infrastructure worktree; make the
   list of files in `AGENTS.md` the one list.
3. Commit IMP-020: its six stories and its spec rows are done and verified in a worktree
   (section 2); the word for the stories was given. Allow the stories of IMP-008 and IMP-016.
4. Say whether the wallet crate is integrated behind the simulator (IMP-007).
5. Say whether an improvement unit kind and a recurring improvement wake are wanted.
6. IMP-021: may the supervisor replay a work-list story on the firmware before it dispatches
   a unit for it? Its queue holds one unit now, `divergence:text-saved`: that trap path, not
   IMP-020 (section 5).
7. Older ones, unchanged: the go for Part 10b of the playbook (decision D17); the draft for
   an upstream report of the embit finding; commits of the playbook and of the wallet branch;
   three small patches of the legacy test-bed's node helper for Core 28 and later.
8. The shared cargo build directory (found on the night of 2026-12-07). `~/.cargo/config.toml`
   sends every checkout to `/root/.cargo-target`, and two worktrees of this repository were
   seen writing `specte-model` into one and the same artifact slot, so the last checkout to
   build decides what the others link against. At 00:10Z that failed the gate on `main` with
   no Rust change on it (`no field arcs` on `ScreenWidgets`): an rlib built from sources
   without the field was reported fresh. `touch rust/model/src/lib.rs` cured it and the gate
   passed again. Which checkout wrote that rlib was not established. Until you decide, the
   Hermes session runs the gate on `main` with `CARGO_TARGET_DIR=/root/.cargo-target-specte-main`
   (2.2 GB; delete it when it is no longer wanted). The durable fix is yours to choose: a
   target directory per checkout, or no global target directory. Other lanes still share it.

## 9. If you are Hermes

- If you did not receive the content of `AGENTS.md` at start, read
  `/root/rewrite/specte-rs/AGENTS.md` first. It is at the repository root; your loader
  appends it when a tool call touches the repository.
- Nothing is scheduled for you. If the owner wants a recurring improvement wake, this is a
  draft prompt, to be created by the owner, not by an agent:

  > Wake for specte-rs, improvement loop. Work in `/root/rewrite/specte-rs`. Read
  > `AGENTS.md`, then `docs/handoff/hermes.md`, then run `tools/status.py`. Do not start,
  > stop or re-arm the supervisor; do not touch the worktree of a running unit; never take
  > a story from the work list as a task without replaying it on the firmware. Take the
  > first task of the handover's Next section that needs no new permission. If every task
  > there needs the owner's word, do one of the measurements the Next section names as free
  > of a word; if there is none, change nothing and say in three lines which decisions of
  > section 8 are open. Follow `docs/prompts/process-improvement.md`, write the result under
  > `docs/research/experiments/`, update the backlog entry and the handover. End with the
  > six headings.

  A one-shot run of a prompt like this one was tested on 2026-12-06
  (`docs/research/experiments/2026-12-06-hermes-discovery-test.md`): it received
  `AGENTS.md`, found the handover and the backlog in 28 tool calls, named the right task and
  five errors in these files; 8 minutes. Run it in the sandbox named in section 7.

  To wake only when something changed, `hermes cron create` has a monitor mode (read in its
  help on 2026-12-06, Hermes v0.22.2): `--monitor-script` names a cheap script under
  `~/.hermes/scripts/` that runs before the agent at each tick; unchanged output (an
  exact-bytes hash) suppresses the agent run, changed output is injected as a diff. The
  output must carry no timestamp. `--workdir /root/rewrite/specte-rs` makes the job read
  `AGENTS.md` from the checkout. A draft of the script, for the owner, not created:

  ```
  #!/bin/sh
  # ~/.hermes/scripts/specte-rs-wake.sh: what changed in specte-rs. Stable output, no time.
  cd /root/rewrite/specte-rs || { echo "no checkout"; exit 0; }
  echo "main $(git rev-parse --short main)"
  echo "ledger rows $(wc -l < build/supervisor/ledger.jsonl)"
  python3 -c "import json; print('work list', len(json.load(open('build/crawl/legacy_sim/mismatches.json'))), 'paths')"
  echo "uncommitted $(git status --porcelain | wc -l) entries"
  ```

  With it, a night without a new unit, a new row or a new work-list entry costs no run.
  `--monitor-url` does the same for an HTTP source.

## 9b. Standing research mission (added 2026-12-06 by the Hermes session of the night window)

The owner set a standing research mission on 2026-12-06: eight research tracks, six
experiments to prioritise (A to F), a registry as persistent memory. Its text is on
`main` as `docs/research/mission.md`. The registry of papers, tools, experiments,
questions and follow-ups is `docs/research/registry.json`
(`python3 tools/research_registry.py summary`; `check` must exit 0).

- IMP entries in `docs/research/experiment-backlog.json` are improvements of the
  pipeline; EXP entries in the registry are the research mission. When one touches the
  other, cite the other's id in the entry.
- Covered by other lanes and therefore not investigated again: the ai-testing branch,
  the generative-migration experiments E1 and E2, the improvement backlog. All three are
  listed under `prior_research_in_repo` in the registry.
- A Hermes cron job named `specte-rs-research-wake` (id `09ef0643d3cf`) runs one bounded
  step daily at 06:40 CET, in its own worktree, branch and PR only. It never pushes to
  `main`. It was test-fired at 22:35 UTC on 2026-12-06; whether the agent-driven cron
  path works on this host is question Q4 of the registry.
- Evidence of an experiment goes under `docs/research/exp/<letter>/`. The raw trace of
  EXP-A stays outside the repository: it holds the mnemonic and the keys of the
  simulator's test wallet.

## 10. History of this file

- 2026-12-06 22:15 UTC: IMP-020 done in a detached worktree, not committed; State and Next
  replaced for it and for the night window that opened at 21:10 UTC (`main` is `7de5d96`,
  not `76d2683`). One fact corrected for whoever arms the supervisor: its queue unit
  `divergence:text-saved` is the trap path, not IMP-020. Entries IMP-022 to IMP-024 added.
- 2026-12-06 21:16 UTC: correction. The evidence of IMP-020 and the table of Experiment A named
  the firmware and the spec model the wrong way round on five of the six paths, and derived
  from it a decision for the owner (mirror or fix the legacy) that does not exist: on all six
  paths the firmware is right. Corrected before any story or spec row was written.
- 2026-12-06 16:15 UTC: second improvement session. State and Next replaced: the supervisor
  window has ended; the work list is two wrong stories; next is IMP-020, IMP-007, IMP-021,
  IMP-018. A Hermes run at 15:50 to 15:58 UTC found the handover and five errors in these
  files, since corrected: the stale legacy map (new), the gate line, three lists of files no
  agent may change, a draft wake that contradicted Next, and a playbook README that still
  describes the window (the owner's file, left as it is). Section 1 says the window ended;
  section 7 names the Hermes sandbox; section 9 has the monitor-mode draft.
- 2026-12-06 10:36 CET: discovery test recorded; four errors it found corrected (backlog id
  of the gate entry, this file's time, the window end, the playbook's state).
- 2026-12-06 10:22 CET: first version (first improvement session).
