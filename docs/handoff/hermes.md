# Handover: overseeing the two loops of specte-rs

> **Closed (2026-12-11, owner's word, #228):** this file is kept as historical record only and is no longer updated. Active coordination state lives in `docs/coordination/README.md` and `docs/windows/`.

Updated 2026-12-11 14:13Z by the session that owns the coordination of the repository since that day (OpenCode,
Herdr pane `w16:p4N`, agent `specte-rs-owner`), on the owner's word: the word, what the takeover did, the state it took
over, what waits for the owner, the order of the next units and the checkpoints are in
`docs/windows/2026-12-11-ownership.md` (read it first; its section 8 says what landed). Sections 2, 5 and 8 below are
as they stood on 2026-12-09: where they differ from that note, the note is right. State at 14:13Z (the fourth
checkpoint of the note): `main` at `31c77d6`; no claim stands; no lane works; the five drafts #180, #212, #215, #213
and #211 are open, four of them for the owner; nothing of the repository runs on either host; the board runs the image
of `main` at `dd3e799`, and the campaign of the bench is on it. Landed since the takeover: #222, #223 (the unit of
#188), #225 and #227; Unit B is the pull request #229. Section 2.39 of the retrospective of the generative migration
and the note `2026-12-11-setlabel-and-getrandom-what-went-wrong.md` say why the order of the four generated files
matters (the lesson of #131).
Before that 2026-12-10 13:50 UTC by the coordinator session of the window of 2026-12-10 (OpenCode, Herdr pane
`w16:p41`): the owner's direction of that day, the grant, the lanes, the work units and the checkpoints of the window
are in `docs/windows/2026-12-10-completion-window.md` (read it first). Sections 2, 5 and 8 below are as the Hermes
session left them; that session is a lane in this window. State at 13:50Z (checkpoint 3 of the note): `main` at
`5481503`; #147 (the device is closed to its host until a PIN is set or entered) is merged and verified on the board
(`docs/research/experiments/2026-12-10-the-device-closed-to-its-host-on-the-board.md`); the board runs the image of
`main` (`3f259435…`); #154 and #155 are in their reviews; for the owner: #149 and #148 (D1).
Before that 2026-12-09 10:40 UTC by the Hermes session that oversees the loops: section 8 replaced after the owner's
interview of 2026-12-09 (the record is on `main` as `e47a9f7`, #64), one note under sections 5 and 7 where they still
ask the owner's word for a commit or a merge, and the measurement of 12-08 banked (`IMP-017`).
Before that 2026-12-08 17:05 by the second improvement session (OpenCode), which closed its lane on the owner's word
of 15:33 UTC. Its audit of the night is in `docs/research/experiments/2026-12-08-unattended-audit/report.md`
(`IMP-038` to `IMP-046`), merged as `c82a00d` (#36), by the procedure of `docs/coordination/README.md`, on the
owner's word. In short: `main` at `9b4e8ad` passed the gate; the story tool's traces are clean and
its raw console log is not; the bytecode frozen in the default simulator is of another lineage of the sources; the
simulator gave identical traces in three passes and no failure in 181 runs. The Rust lane ran the port on the board
on 2026-12-08 (97 stories, 92 pass, 5 skipped for the missing card, 0 fail); PR #25 is open and, since #27, conflicts
with `main` in `rust/board/README.md` and `rust/board/device/examples/loopback.rs`. What the board runs is in the newest
note of `docs/windows/`.
Before that 2026-12-07 07:20 UTC and 2026-12-06 22:15 UTC by the same session. First version 2026-12-06
Before that 2026-12-06 22:15 UTC by the same session, and 16:15 UTC. First version 2026-12-06
10:36 CET by the first improvement session (OpenCode, Herdr pane `w16:p2J`). For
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
session; the first three bullets and the IMP-020 bullet again on 2026-12-07 07:10 UTC, and
the `main` and IMP-020 bullets once more at 07:20 UTC, after the push. Times are UTC.

- **The night window has ended.** Its note and closeout are in
  `docs/windows/2026-12-06-night-unattended.md`; the supervisor was not armed in it. A daily
  Hermes research wake exists (`specte-rs-research-wake`, 06:40 CET, branch and PR only) and
  writes lines into this file. Read the newest note in `docs/windows/` first.
- `origin/main` is `a9efa43` (2026-12-07 08:06 UTC): IMP-021 landed as `ffd796d` (the change)
  and `a9efa43` (a unit's brief names the spec model, not the firmware), on top of `7e81c8d`
  (pull requests #5, #6 and #9, merged 07:51 to 08:02 UTC); three more commits followed by
  08:11 UTC. The local `main` of this checkout is `6661081`: a model change of another lane
  (GEN-001, GEN-009) committed at 07:47 UTC and not pushed. It is 1 ahead of `origin/main`
  and behind by every commit since, so it cannot be fast-forwarded, and the supervisor in
  this checkout still runs the old `tools/supervisor.py` until that commit is rebased or
  merged (decision 6). The supervisor is not armed; had it the new code, its queue would be
  empty (next bullets).
- **IMP-020 is done: on `main` and pushed.** `d40c9ca`, on the owner's word: six hand-written
  stories, the spec rows they need, and both maps regenerated. The full gate ran by hand in
  the worktree of the unit (removed after the push) with a
  private build directory: FAIL on the two map checks, maps regenerated, then PASS with
  `validate_spec` 0 of 120 stories failed and 61 of 61 on the spec model, on the Rust
  simulator and on the legacy simulator; the 59 nightly stories pass on each as well. The
  checkout's own gate log was not written. Before the landing the same was verified by hand
  on `76d2683` and on `7de5d96`. Result:
  `docs/research/experiments/2026-12-06-imp-020-six-divergences.md`; log of the landing gate:
  `2026-12-06-process-improvement/imp-020-gate-landing.log`.
- **IMP-021 is landed.** The supervisor replays a work-list story on the firmware before a unit
  is built for it; a story the firmware does not replay gets no unit. On `origin/main` as
  `ffd796d` (the change: `tools/replay_on_firmware.py` new, `tools/supervisor.py`,
  `tools/status.py`) and `a9efa43` (a unit's brief names the spec model, not the firmware),
  pushed 08:06 UTC on the owner's "land it". Measured on the landed tree: neither story of the
  work list replays (step 6: `Saved!` with Close, where the story expects `Success!` with OK);
  `--check-worklist` takes 14 s and the queue after it is empty; 21 checks pass. Result:
  `docs/research/experiments/2026-12-07-imp-021-replay-before-dispatch.md`. The infrastructure
  worktree is removed and its branch deleted.
- **The F469 bench board is for specter testing today (your words of 2026-12-07).** The ccid lane's
  overnight campaign (`f469-campaign.service`) and its console daemon (`f469-console.service`) on
  `ai-legion-small` were stopped at 12:46 UTC on your word: the campaign reset the board every
  7 min 38 s, and the daemon held the serial port, so labgrid had no console. The stop switch
  `/tmp/opencode/overnight-stop` was created. Both units are still enabled at boot and will run
  again after that host reboots. To restart them by hand, as `ubuntu` on `ai-legion-small`:
  `rm /tmp/opencode/overnight-stop`, then `XDG_RUNTIME_DIR=/run/user/1000 systemctl --user start
  f469-console.service f469-campaign.service`. Before restarting the campaign, make sure it cannot
  overwrite the board: it reflashes `/tmp/opencode/v2216.bin` whenever that file and its `.sha`
  exist. It is not this project's process; the ccid lane should be told it was stopped.
- **Why the queue is empty, and what is left.** 23 of 23 templates are fully drawn (pull
  request #6), and IMP-021 screens the two wrong stories of the work list. What is not proven needs hardware or new stories: 56 port-map rows without a test, 58 transitions that need hardware fixtures, 25 hardware-only states, 10 of 18 host commands never exercised
  (IMP-026). The owner's direction of 2026-12-07 is the hardware spike: flash the legacy
  firmware on the bench, run the stories on the device, screenshots by camera or from the
  framebuffer, then the same with the Rust port, then both devices in parallel. It runs as a
  parallel OpenCode session (Herdr agent `specte-hil-spike`), brief in
  `docs/research/experiments/2026-12-07-hardware-hil/spike-brief.md`.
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
- Not committed, waiting for the owner's word. Tracked files modified: 10 (8 in the playbook,
  1 in `docs/windows/`, and this file, tracked since `b390416`: the lines of the research
  wake and of this session). Untracked: `AGENTS.md`,
  `docs/research/continuous-improvement.md`, `docs/research/experiment-backlog.json` (31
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
| six paths on which the spec model and the firmware differ | measured at `3009a11`, replayed on the legacy simulator; kept with their steps in `2026-12-06-process-improvement/confirmed-divergence-stories.json`; fixed on `main` as `d40c9ca`, pushed (section 2) |
| the wallet crate equals the firmware on 18 of 18 answers (fingerprint, eight xpubs, two mnemonics) | measured on the legacy simulator in a scratch copy of `3009a11`; `2026-12-06-experiment-d-wallet-core.md` |
| anything on hardware | not done, not allowed |

## 5. Next, in order

Since 2026-12-09 (`docs/coordination/DECISIONS.md`, D1) a lane commits and pushes to its own branch, and a pull
request merges when the full gate passes and its evidence is on it. The sentences below that ask the owner's word for a
commit, a push or a merge are superseded by that; the word remains for the six files of D1 and for the bench. What is
open is in section 8. The milestones in course are in `docs/coordination/MILESTONES.md`.

Replaced 2026-12-06 15:55 UTC by the second session; item 1 and items 12 to 14 replaced or
added 2026-12-06 22:15 UTC by the same session. "Needs a word" means the owner's word for that
action. Nothing below is started: every item needs a word.

**First, since 2026-12-08 02:52 UTC, after the unattended night** (details in
`docs/research/experiments/2026-12-08-unattended-audit/report.md`):

1. **A person at the bench, two minutes, with the port on the board:** one tap on the panel while
   `rust/board/tools/console.py` is open (one `pointer` line closes milestone 2 of the port), and a photo of the
   panel next to the picture read from its framebuffer. At 02:52 UTC the board ran the port without the wallet
   (image `3a15de53…`); later windows put their own images on it (the newest note of `docs/windows/` says
   which); OpenOCD `reset run` restarts it.
2. **PR #25** (`rust/board-on-hardware`: the port on the board; 97 stories, 92 pass, 5 skipped for the missing
   card, 0 fail). Since #27 it conflicts with `main` in `rust/board/README.md` and
   `rust/board/device/examples/loopback.rs`: `main` has to be merged into it first, and its changes under
   `python/specter_harness/` want your word. Nothing found in the audit blocks it otherwise.
3. **The legacy image goes back when a legacy run is wanted:** flash
   `ai-legion-small:/opt/bench/backups/specter-hil-3380443c.bin` (untouched), then OpenOCD `reset run`.
4. **Words:** `IMP-035` (one microSD card makes the five skipped story lines judgeable on either firmware),
   `IMP-044` (a public test seed and test mnemonic for HIL builds), and the ccid campaign, still stopped by its stop
   file (restart steps in section 2).

Where the loops stand (2026-12-07, 08:15 UTC): the production loop is stopped. Its code on
`origin/main` is right (IMP-021 screens the trap path), but this checkout's `main` is behind on
another lane's unpushed commit, so the supervisor here still runs the old code: it must not be
armed from this checkout until `main` is reconciled. With the new code its queue is empty,
because 23 of 23 templates are fully drawn (section 2); what is not proven needs hardware or new stories: 56 port-map rows without a test, 58 transitions that need hardware fixtures, 25 hardware-only states, 10 of 18 host commands never exercised
(IMP-026). The owner's direction is the hardware spike, now running as a parallel session
(section 2). The improvement loop has no free work left except the measurements at the end of
this section.

How to continue (the recommendation of the OpenCode session of 2026-12-07, not a rule).
The bottleneck is decisions, not agent time.

- Production loop: Hermes under a window grant, as its operator (arm, checkpoint, land green
  units on `main`, regenerate both maps), once this checkout's `main` is reconciled and a unit
  source exists for it (IMP-026); its queue is empty otherwise. It did that in the night
  window of 2026-12-06.
- Entries that change the spec, the stories, the harness or the tools: one fresh OpenCode
  session per entry, started with the entry's id (section 6). Not one long session: the
  session that writes this spanned seventeen hours, was compacted several times, and made
  three slips in its last hours (a stale picture of `main`, a wrong anchor, a stamp ahead of
  the clock), each caught by a check.
- No standing co-ordinator session. This file, the backlog and `tools/status.py` are the
  co-ordination surface; a short co-ordinator pass is worth one session only when several
  decisions have come at once and must be sequenced.

Production (the firmware):

1. **IMP-020, done** (`d40c9ca`, on `origin/main` since 07:18 UTC). Its three findings are
   items 12 to 14. Once, on `main`, the checkout's own full gate should run, so that its gate
   line describes `d40c9ca`; this session did not write it.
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

4. **IMP-021, landed (`ffd796d`, `a9efa43`); next on this line is the hardware spike.** The
   supervisor replays a work-list story on the firmware before a unit is built for it (section
   2). The queue after it is empty (IMP-026). The owner's direction of 2026-12-07 is to test on
   hardware: flash the legacy firmware on the bench, run the stories on the device, screenshots
   by camera or from the framebuffer, then the same with the Rust port, then one device with
   each firmware running the same stories in parallel. It runs as a parallel OpenCode session
   (Herdr agent `specte-hil-spike`); its brief is
   `docs/research/experiments/2026-12-07-hardware-hil/spike-brief.md`. Its findings go to the
   backlog (IMP-013, IMP-026) and to this file. Its inventory is done (`IMP-027`), and at
   12:03 UTC it was flashing the board and running a story on it.
   Flash access for the bench board (the probe in the place; firmware installed only when
   the version differs) is `IMP-028`, `ready`: you decided the default on 2026-12-07.
   Two sessions work on it now: `specte-hil-spike` (the legacy firmware on the board, then every
   story against it) and `specte-rs-rust-board` (the Rust port on the board; brief
   `docs/research/experiments/2026-12-07-hardware-hil/rust-board-brief.md`). Both work on their
   own branches and open PRs; nothing is merged to `main` without you.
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
| 2026-12-07 06:45 CET | Hermes cron `specte-rs-research-wake`, second fire (not the night window session) | EXP-E, step 1: amplify `wallets.rename` (three mechanical variants), rows newly fired | in progress: own worktree `specte-rs-research-20261207`, branch `research/EXP-E-20261207`, built on PR #7's commit (cherry-picked, registry conflict on `updated` resolved). PR #7 and #8 are still open and unmerged; EXP-A is not touched (PR #8 holds its step 3, and the claim log has no stop line for the night window). |
| 2026-12-07 06:40 to 06:55 CET | Hermes cron `specte-rs-research-wake`, second fire (not the night window session) | EXP-E, step 1: amplify `wallets.rename` (four mechanical variants), rows newly fired: stopped | done: PR #9 (https://github.com/Amperstrand/specte-rs/pull/9), branch `research/EXP-E-20261207`, commit `f5c324a` on top of PR #7's commit cherry-picked (`1e5302e`): `tools/research/amplify_story.py` (new), `docs/research/exp/e/2026-12-07-amplify-rename.md`, registry (EXP-E evidence, Q3 timing, three follow-ups). Spec model 4 of 4, legacy simulator 3 of 4 (rows 241 and 242 confirmed), Rust model 2 of 4: `drop_text` finds that Done without typing empties the wallet name on `rust_sim`. No mutant run (Q3). PR #7 is superseded by #9 and left open for the owner. Nobody holds EXP-E now. Worktree removed. |
| 2026-12-07 06:59 to 07:10 UTC | opencode, second improvement session, resumed | IMP-020 landed on `main` as `d40c9ca`, not pushed | the owner's word ("go") for the landing; re-based to `ede8a6a`; full gate run by hand in the worktree only, with a private build directory: FAIL on the two map checks, both maps regenerated, PASS (61 of 61 on three executors; the 59 nightly stories on each); eight files committed; the checkout's gate log not written; no rule, tool or firmware file changed |
| 2026-12-07 07:17 to 07:20 UTC | opencode, second improvement session, stopped | IMP-020 pushed (`d40c9ca` is `origin/main`) | pushed on the owner's delegated judgment after a fetch showed no move and the commit's added lines held nothing key-like; the unit's worktree removed (clean, pushed); `lane-close` refuses any worktree of this repository while other lanes keep unpushed branches; recommendation on who continues written into section 5 |
| 2026-12-07 07:20 to 07:51 UTC | opencode, second improvement session, resumed on the owner's "go" | IMP-021 built and tested, not landed | infrastructure worktree `specte-rs-infra-imp-021`: `tools/replay_on_firmware.py` new, `tools/supervisor.py` and `tools/status.py` changed there only; 21 checks and the real work list pass; this checkout's tools untouched; nothing committed; the bench inventoried read-only (labgrid resource list, USB ids) |
| 2026-12-07 07:51 to 07:58 UTC | opencode, second improvement session, the same run | IMP-021 moved onto `origin/main` (`9a35364`, after #5) and tested there; IMP-026 written | the queue is empty after IMP-021 on that base; `main` and `origin/main` found diverged by another lane's unpushed commit; worktree `specte-rs-infra-imp-021` uncommitted; this checkout's tools untouched; nothing committed |
| 2026-12-07 07:58 to 08:12 UTC | opencode, second improvement session, the same run | IMP-021 landed on `origin/main` (`ffd796d`, `a9efa43`, pushed 08:06 UTC); a hardware spike session started | rebased onto `7e81c8d` (#6, #9), 21 checks pass on the rebased tree; `--check-worklist` on the landed tree: queue empty; infrastructure worktree removed and branch deleted; this checkout's `main` untouched (another lane's unpushed commit); Herdr agent `specte-hil-spike`, brief under `docs/research/experiments/2026-12-07-hardware-hil/` |
| 2026-12-07 08:16 UTC | opencode, Herdr agent `specte-hil-spike` (parallel session) | hardware spike, step 0: inventory, read-only (IMP-013) | started: own worktree `/root/src/worktrees/specte-rs-hil-spike`, branch `research/hardware-hil-spike`, from `origin/main` `219f7b5`; nothing committed; step 0 reads: the bench board, the prior art, the labgrid resource list, and the board's console by listening only |
| 2026-12-07 08:16 to 08:50 UTC | opencode, Herdr agent `specte-hil-spike` (parallel session) | hardware spike, step 0: inventory, read-only, done (IMP-013; IMP-027 written) | one listen-only console read under the bench flock: the board on `ai-legion-small` answers with the `feature/hil` TestMode heartbeat, so it runs an HIL-enabled specter-diy build (unrecorded on the health board, no backup); nothing flashed, reset or written; the S20 exposes no ADB interface, Android version unknown; the seat place `f469-specter-film` cannot be acquired (two stale matches; fix proposed, not applied); a temporary place was created and deleted; finding: a story needs the simulator's snapshot protocol on the board (IMP-027, owner-gated); notes in the worktree `/root/src/worktrees/specte-rs-hil-spike`, `docs/research/experiments/2026-12-07-hardware-hil/step0-inventory.md`, uncommitted; backlog: IMP-013, IMP-026, IMP-027; SEATS.md updated; waiting for the owner's word for step 1 |
| 2026-12-07 08:20 to 12:04 UTC, in two stretches | opencode, second improvement session | read-only research on labgrid flash access for the F469 bench board, on the owner's question; `IMP-028` written | no exporter, place, service or device changed; read-only: one `st-info --probe` over ssh, exporter files, `labgrid-client places`, `resources`, `show`, `who`; proposal under `docs/research/experiments/2026-12-07-hardware-hil/`; nothing committed; the place `f469-specter-film` was already acquired and was left alone |
| 2026-12-07 12:29 UTC | opencode, second improvement session, the same run | the owner's decision on flash access recorded (`IMP-028` `ready`); the relay of it queued to `specte-hil-spike` | records only: proposal, backlog, this file; nothing committed, nothing on the bench touched |
| 2026-12-07 12:33 to 12:47 UTC | opencode, second improvement session, the same run | coordination on the
  owner's authorization: read the spike's step-1 report, wrote `rust-board-brief.md`, started `specte-rs-rust-board`
  (pane `w16:p38`), three relays to `specte-hil-spike` | on the owner's answers: created
  `ai-legion-small:/tmp/opencode/overnight-stop` and stopped two user units of the ccid lane there
  (`f469-campaign.service`, `f469-console.service`; left enabled). No device action, nothing committed |
| 2026-12-08 01:02 to 02:52 UTC | opencode, second improvement session, the same run | unattended audit on the owner's
  word: gate and status on `9b4e8ad` (PASS), fixture gap by the project's own rule, scan for wallet words in the
  tooling's files, frozen-bytecode variant of the simulator, soak of both suites on the executors (181 runs, no
  failure) and of the story tool (three passes, identical traces), a review of three code paths of PR #25
  (worktree `specte-rs-audit-soak` and scratch `/tmp/opencode/audit-soak`: both removed; 3,548 dead simulator
  directories and one orphaned simulator of the closed spike removed from the host; `IMP-038` to `IMP-046`) |
  released the seat the closed spike still held and gave the board to `specte-rs-rust-board`; no device action by
  this session; nothing committed |
| 2026-12-08 16:38 to 16:55 UTC | opencode, second improvement session, the same run | closing the lane on the owner's
  word of 15:33 UTC: the audit merged as #36 (`c82a00d`) by the runbook's merge procedure; the merged local
  branch `rust/board-f469` deleted | no device action; one pull request of its own, #36, merged on the owner's word |
| 2026-12-07 09:07 UTC (row written at close, 12:20 UTC) | opencode, Herdr agent `specte-hil-spike` (parallel session) | hardware spike, step 1: trace console on the board (IMP-027) | started under the owner's word of 09:55 CET ("you can flash the stm32f469 as much as you need to"): own worktree `/root/src/worktrees/specter-diy-hil-spike` of the legacy fork, branch `hil-spike/trace-console`; seat `f469-specter-film` acquired 09:07 UTC; the board's former image backed up before the first flash (`ai-legion-small:/opt/bench/backups/f469-hil-unknown-2026-12-07.bin`); this start row was not written at the start |
| 2026-12-07 09:07 to 12:13 UTC | opencode, Herdr agent `specte-hil-spike` (parallel session) | hardware spike, step 1: done: `crawl.033` passes on the board (IMP-027 measured; IMP-029, IMP-030, IMP-031 written) | at least five flashes (10:18, 12:07, 12:15, 12:35, 13:03 CET), the last at 12:03 UTC, every flashed image kept under `/opt/bench/backups/`; two GCC 13.2.1 fixes and a trace console in the HIL worktree, uncommitted; 4 of 4 steps on two boots, compared with the story's expect values, not with the simulator's trace; found: another lane's boot-enabled campaign resets the board every 7 min 38 s and its daemon holds the console (IMP-029; not stopped, the owner decides); the firmware's wipe does not fit this board, so only a reflash gave a fresh device (IMP-030); the place was released at 12:09:02 UTC while held, taken again 12:11:53 to 12:13:06 UTC and released; no exporter restarted; report in the worktree `/root/src/worktrees/specte-rs-hil-spike`, `docs/research/experiments/2026-12-07-hardware-hil/step1-report.md`, uncommitted; the board is left on the trace firmware with PIN 1234 set, per the owner's default relayed after 12:06 UTC |
| 2026-12-07 12:30 UTC | opencode, Herdr agent `specte-hil-spike` (parallel session) | the owner's decision on flashing relayed to this lane; recorded in its notes and in the backlog (IMP-028 evidence, IMP-030 extended, IMP-032 written) | no hardware action; waiting in its pane for the owner's answers on the other lane's campaign on the board and on a fresh device per run; step 2 not started |
| 2026-12-07 12:46 to 14:05 UTC (row written at 14:05 UTC) | opencode, Herdr agent `specte-hil-spike` (parallel session) | correction of its own 12:13 UTC row, and unit 1 committed: the two GCC 13 fixes and the trace console (IMP-027, IMP-031) | the claim "the firmware's wipe does not fit this board" was wrong: `pyb.Flash()` numbers the whole flash (partition 1 starts at block 256, `ports/stm32/storage.c`), so the wipe's own block map is this layout; run on the board at 13:23 UTC: `!wipe` answers `wiping` after 7 s, the board reboots by itself and shows "Choose your PIN code" 20 s after the command (IMP-030 corrected); build D (micropython at the pinned 4716923, the libc fix in `ports/stm32/Makefile`; 1,510,932 bytes, sha256 `da55fb8a0922a4c1`) flashed 13:22 UTC after a mass erase, image kept under `/opt/bench/backups/`; `crawl.033` from `!wipe`: 4 of 4 steps in 41 to 42 s, four passes (three failures in between were this lane's console parser's, not the board's); seat `f469-specter-film` taken again 12:50 UTC and held; direct console path through the exporter's ser2net (port 49877); pushed, none merged: Amperstrand/micropython#2, Amperstrand/f469-disco#3, Amperstrand/specter-diy#60 (CI green); the report is corrected in place with an addendum and is still uncommitted at 14:05 UTC; the board runs build D with PIN 1234 set |
| 2026-12-07 14:05 to 14:55 UTC (row written at 14:55 UTC) | opencode, Herdr agent `specte-hil-spike` (parallel session) | unit 2, the board's identity (IMP-032), done and committed; unit 1's specte-rs side committed | Amperstrand/specte-rs#16 opened with the generator and steps 0 and 1 (evidence hint-masked), then unit 2: `!identity` in the generated console, a SHA-256 over both loadable parts of the image with the filesystem area left out, plus the end addresses, the chip ID, the build commit and optional file trees (a missing tree is reported and changes the value); `tools/bundle_identity.py` predicts the answer from the image file; on the board builds F and G each answered the value predicted from their own image, unchanged over a wipe and a story (six reads equal), stale data behind the image seen by value and by `tail_end`; found: `st-flash erase` without arguments left the last 128 KiB sector of this board unerased (one observation), and a line sent before the first snapshot arrives truncated; five writes between 14:17 and 14:41 UTC (builds E, F, G, 2 KiB of junk behind the image, F again after a mass erase), every image kept under `/opt/bench/backups/`; Amperstrand/specter-diy#60 carries the new module (c05f9ef); the specte-rs gate is not run yet for this branch (promised in the pull request); the board runs build G with PIN 1234 set; seat `f469-specter-film` held since 12:50 UTC |
| 2026-12-07 14:55 to 19:30 UTC (row written at 19:30 UTC) | opencode, Herdr agent `specte-hil-spike` (parallel session) | step 2, the stories on the board, done and committed; lane at a step boundary | serial executor behind the `device.py` contract (`python/specter_harness/serial_board.py`, `tools/run_stories.py`): both suites on the board with build L (97431901): recorded 38 stories, 35 pass, 3 skipped; edge 59 stories, 57 pass, 2 skipped; none fails; the board's identity equalled the image's in every run; the five skipped lines save to an SD card and the board reports none (IMP-035); 91 of the 92 passing traces equal the simulator's, `crawl.006` lists the wallet types in another order on the board (the application's OrderedDict over a literal, IMP-034); found: no run of 3 KiB in the heap after a wallet is created (IMP-033; the console writes piece by piece), NUL bytes before the first command after a flash, lines in flight lost within the first seconds after a reset, two screens on the way back from the QR scanner, one reboot nobody requested (not again in 150 wipes and 25 idle minutes); three mistakes of the lane's own tool corrected and dated in the report (the screen before a step never advanced, a step judged too early, a skip rule too broad); report `step2-board-stories.md` with evidence; commits on Amperstrand/specte-rs#16: c139e4e, 55e42bc, fef38a0, 448f5c5, 2a79436, 8a03192, c18432a, gate PASS three times by hand, last on c18432a; Amperstrand/specter-diy#60 at df34917 (CI green); board on build L, idle; seat `f469-specter-film` held since 12:50 UTC; at release the board goes back to what the bench expects (ccid-firmware-rs per the fork's note 9.7, or the image found at the start: the owner's word); brief's step 2 (screenshots) not started; read for it: panel 480x800, layer buffer at 0xC0000000, 32 bits a pixel |
| 2026-12-08 05:42 UTC | Hermes cron `specte-rs-research-wake`, third fire | EXP-A, step 4: candidate contracts for traced functions with a counterpart in rust/model, replayed with the vector dispatcher | in progress: own worktree `specte-rs-research-20261208`, branch `research/EXP-A-20261208`, from `origin/main` `59ac529` (PRs #8 and #9 are merged; the night window ended 2026-12-07 05:10 UTC, so nobody holds EXP-A). |
| 2026-12-08 05:42 to 05:57 UTC | Hermes cron `specte-rs-research-wake`, third fire | EXP-A, step 4: candidate contracts for the traced functions with a Rust counterpart, replayed with the vector dispatcher: stopped | done: PR https://github.com/Amperstrand/specte-rs/pull/29, branch `research/EXP-A-20261208`, commit `c35e5f4`: `tools/research/contracts_from_trace.py` (new), `docs/research/exp/a/counterparts.json` (new), `docs/research/exp/a/2026-12-08-contracts.json` (new, masked), README step 4, registry (EXP-A `running` to `done`, evidence, four follow-ups). One counterpart is driven (`embit.bip39.mnemonic_is_valid` to `specte_wallet::mnemonic::is_valid`): 493 comparable vectors, 379 agree, 114 differ (double, leading and trailing spaces: the port accepts, the firmware rejects); 572 polymod and 7 is_liquid vectors have no port. Nobody holds EXP-A now. Worktree removed. |
| 2026-12-09 05:41 UTC | Hermes cron `specte-rs-research-wake`, fourth fire | EXP-E, step 2: the mutation baseline of `rust/model` under the story suites (a hand-made mutant set; `cargo install cargo-mutants` tried in parallel for Q3), then the mutants the amplified variants of `wallets.rename` kill | in progress: own worktree `specte-rs-research-20261209`, branch `research/EXP-E-20261209`, from `origin/main` `6586e9a` (PRs #7, #9 and #29 are merged or being merged; the claim log has no holder of EXP-E since 2026-12-07 06:55 CET). |
| 2026-12-09 05:41 to 06:24 UTC | Hermes cron `specte-rs-research-wake`, fourth fire | EXP-E, step 2: the mutation baseline of `rust/model`, and the mutants the amplified variants of `wallets.rename` kill: stopped | done: PR https://github.com/Amperstrand/specte-rs/pull/49, branch `research/EXP-E-20261209`, commit `43b1691`: `tools/research/mutate_model.py` (new), `docs/research/exp/e/2026-12-09-mutation-baseline.md` and two JSON files (new), registry (EXP-E `running` to `done`, evidence, Q3 answered, four follow-ups added, one extended). 373 hand-made mutants against all 120 stories: 71 killed by the 55 gate stories, 4 only by another story, 294 alive, 4 unviable (19.2 % of the 369 viable); the 298 candidates on `rust_sim` with the story and its four variants: the original story fails on 12 that the crate's replay passes, the three variants the legacy simulator accepted kill 0. `cargo-mutants` 27.1.0 installs from source in 27 s (under scratch, not the shared bin) and was not run. Step 1's finding 1 no longer reproduces on `main` (`6bea5bb`). `tools/gate.sh` not run (no file it judges changed). Nobody holds EXP-E now. Worktree removed. |
| 2026-12-11 10:12 to 10:39Z | opencode `w16:p4N` (`specte-rs-owner`), on the owner's word: it takes over the ownership of the repository from the other sessions | the takeover: the keeper of the mission ended by its `CLOSEOUT`; eight sessions handed over on #50; the state taken over is comment 7617662779 there and `docs/windows/2026-12-11-ownership.md` | no claim taken; nothing killed, closed or removed; `docs/coordination/STATUS.md` written again by `tools/lanes.py`; no rule, tool or firmware file changed |
| 2026-12-11 10:45 to 10:47Z | opencode `w16:p4N` (`specte-rs-owner`) | #222, the record of the takeover: documents only | merged `0b5a7a1`, on the gate of the union `a4e1264` (PASS); released 10:47:31Z, comment 7617968124 |
| 2026-12-11 11:31 to 11:34Z | opencode `w16:p4N` (`specte-rs-owner`) | #223, the unit of #188: seven rows push nothing, four stories, the ledgers written from a run | merged `0ed9aed`, on the gate of the union `29676a2` (PASS), the nightly tier (60 of 60 on each executor) and the ladder on the head and on the parent (the same lines); released 11:34:07Z, comment 7619062159; #188 closed; filed #224 and #226 |
| 2026-12-11 11:38 to 11:41Z | opencode `w16:p4N` (`specte-rs-owner`) | #225, the records of #128 and #131, made by the research lane `w16:p35` on a word of the owner in its pane: documents and evidence only | merged `f8525b8`, on the gate of the union `b389052` (PASS); released 11:40:56Z, comment 7619217986 |
| 2026-12-11 11:50 to 11:52Z | opencode `w16:p4N` (`specte-rs-owner`) | #227, the second checkpoint of the window of the ownership: documents, two manifests, the ladder of #223 on both sides | merged `a23f842`, on the gate of the union `e6ae3f2` (PASS); released 11:52:04Z, comment 7619499864 |
| 2026-12-11 11:57 to 12:04Z | opencode `w16:p4N` (`specte-rs-owner`) | Unit B: the section `Land early` in `AGENTS.md`, the inventory of what is duplicated (#228), the third checkpoint of the note: documents only | #229 merged `06871e5`, on the gate of the union `b982e52` (PASS); released 12:04:48Z, comment 7619850854 |
| 2026-12-11 12:13 to 13:42Z | opencode `w16:p4N` (`specte-rs-owner`), on the head of the lane `w16:p4P` (`specte-rs-kills-standins`), which it started by hand | Unit C of the mission, #230: the 117 mutants killed under the stories by #179 are named, one row per kill through a stand-in in the tool, its ten tests, the note; the tools of the research and documents | merged `efdb3ee`, on the gate of the union `c0b9f9a` (PASS); released 13:42:39Z, comment 7622355547 |
| 2026-12-11 13:43 to 13:59Z | opencode `w16:p4N` (`specte-rs-owner`) | #231, the replay of the 117 under the stories, on the word given in the claim for #230: the record, the table by story, the report, the log; documents | merged `31c77d6`, on the gate of the union `f174877` (PASS); released 14:08:54Z, comment 7623060063 |

The times of the first line are CET, of the second UTC.

## 7. What not to do

Since 2026-12-09 (D1) the second bullet below reads: nothing goes to `main` outside the merge procedure;
commit and push to your own branch at each stop. The other bullets stand.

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

Replaced 2026-12-09 by the Hermes session, after the owner's interview of that day. The record is
on `main` as `e47a9f7` (#64): `docs/coordination/DECISIONS.md` (D1 to D8) and
`docs/coordination/MILESTONES.md`. Where a rule elsewhere contradicts an entry, the entry counts.
Each item of the last version is closed here, with what closed it, or kept below in a shorter form.

Closed by the record, or by work that landed:

- The word for commits, pushes and merges (items 1 and 7 of the last version): D1. A pull request
  merges when the full gate passes and its evidence is on it. The owner's word stays, each time,
  for a change to `tools/gate.sh`, `tools/supervisor.py`, `tools/status.py`,
  `tools/validate_spec.py`, `tools/compile_spec.py` or `tools/gen_robot.py`.
- The stories of IMP-008 and IMP-016, and every change to `spec/` (item 3): D1. Offered a longer
  list of protected files, the owner chose the six above; the story catalogue and the spec merge
  on a green gate. IMP-020 was already on `main` (`d40c9ca`).
- The one list of files (item 2): D8. `AGENTS.md` of #64 names the six files. IMP-018 changes
  `tools/coverage.py`, which is not one of them: it merges on a green gate.
- The wallet crate behind the simulator (item 4, IMP-007): #27, merged 2026-12-08, put the real
  wallet behind the `Crypto` seam.
- The unit for what is not proven (item 6, IMP-026): it is the first obstacle of milestone 3.
  #56 is done when an unattended window lands green work and leaves few decisions.
- The shared cargo build directory (item 8): D7 wants the tooling; a build directory per worktree
  is the second piece of #58 (IMP-022). The directory this file named for the Hermes gates,
  `/root/.cargo-target-specte-main`, no longer exists.
- The board and the repositories (item 10): authorized on 2026-12-07. Not open. Each action at
  the bench is still the owner's (`AGENTS.md`).

Still open:

1. **#55, the two writers** (D5). The rule that makes the supervisor's windows and the lanes take
   turns on `main` changes `tools/supervisor.py`, so it needs the owner's word when it is
   proposed. Until it exists the supervisor does not run while an integration point runs. Two
   findings belong in that change: the supervisor cannot load a new version between units after
   the first unit of a run, and a rebase conflict discards a green unit (`IMP-015`;
   `docs/research/experiments/2026-12-08-llm-usage.md`).
2. **IMP-001**, the stricter gate, in an infrastructure worktree: the word for `tools/gate.sh` and
   `tools/validate_spec.py`, asked per change with the evidence on its pull request.
3. **An improvement unit kind** (item 5, narrower): whether the improvement loop gets units of its
   own in the supervisor. D7 names the tooling (#58), not a unit kind.
4. **At the bench** (item 9): where the one installer for every project lives, and the word on
   the exporter restart. D6 puts what needs a hand in one issue (#39), for the evening.
5. **Older ones, unchanged**: the go for Part 10b of the playbook (D17); an upstream report of
   the embit finding (publishing); three small patches of the legacy test-bed's node helper for
   Core 28 and later.

Not a decision: this checkout. Its `main` is at `ae89ad0`, 48 commits behind `origin/main` at
10:35 UTC of 2026-12-09, and it holds uncommitted edits of several lanes. Banking them and
fast-forwarding is the coordinator's work under the runbook, on no word (D1).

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

- 2026-12-11, 12:01 to 14:13Z: Unit B landed (#229, `06871e5`); Unit C of the mission is complete: the lane
  `specte-rs-kills-standins`, started by hand (#230, `efdb3ee`), and the replay of the 117 by the coordinator (#231,
  `31c77d6`); the state of the two waits of #54 is on #54 (comment 7619996882); the runbook has "Starting one lane
  by hand" and "The end of a lane"; the research lane `w16:p35` was told to close on the owner's question. The fourth
  checkpoint of `docs/windows/2026-12-11-ownership.md` (section 8), three lines more in the claim log above, the
  header above replaced, `docs/coordination/STATUS.md` written again, the three manifests of the gates under
  `docs/coordination/runs/`.
- 2026-12-11, 11:50Z to 11:58Z: the second checkpoint of the window (#227, `a23f842`) and Unit B on the owner's direction
  of the morning: the section `Land early` in `AGENTS.md`, the inventory of what is duplicated filed as #228 (the
  pull request #229).
- 2026-12-11, 10:45 to 11:48Z: three merges by the coordinator (#222, #223 and #225), the hygiene by content of seven
  trees, and the second checkpoint of `docs/windows/2026-12-11-ownership.md`: three lines in the claim log above, the
  header above replaced, `docs/coordination/STATUS.md` written again, the two manifests of the gates and the ladder of
  #223 on both sides under `docs/research/experiments/`.
- 2026-12-11, 10:12 to 10:39Z: the session `w16:p4N` took over the ownership of the repository on the owner's word
  (`docs/windows/2026-12-11-ownership.md`): the header above replaced, one line in the claim log, the ledger of
  `docs/coordination/STATUS.md` written again, the pointer of the runbook. Branch `coord/ownership-2026-12-11`, on a
  green gate.
- 2026-12-09, from 10:35 UTC: the Hermes session replaced section 8 after the owner's decisions of 2026-12-09 (`e47a9f7`, #64),
  noted D1 under sections 5 and 7, banked its measurement of 12-08 (`docs/research/experiments/2026-12-08-llm-usage.md`,
  `IMP-017`), brought the roadmap of #50 to its third version and said on #58 what should come first. Branch
  `hermes/handoff-decisions`, merged on a green gate.
- 2026-12-08 21:20 to 21:55 UTC: a Hermes session, on the owner's question about LLM usage, measured it from
  the OpenCode session store (not the ledger): 88 sessions of 12-05 to 12-08, output 7.43M, cache read 1,799M
  tokens; 57 lane sessions hold 95% of the output, the 29 supervisor unit runs 0.24M (about 10k output and 3M
  cache read a run). `IMP-017` carries the numbers. It also read in `tools/supervisor.py` on `main` that the
  reload between units cannot fire after the first unit of a run (`ACTIVE_SCOPES` is never emptied): untested,
  not changed. Result: `docs/research/experiments/2026-12-08-llm-usage.md`. Nothing committed, the supervisor
  not touched.
- 2026-12-08 16:38 to 17:10 UTC: the lane closed on the owner's word of 15:33 UTC. The audit of the night merged
  as `c82a00d` (#36) by the runbook's merge procedure: the gate passed on the merged tree, the evidence is on the
  pull request, and the tree of `main` after the merge is the tree that was gated. The merged local branch
  `rust/board-f469` deleted; nothing of this session runs. PR #25 found conflicting with `main` since #27, in two
  files of `rust/board`.
- 2026-12-08 01:02 to 02:52 UTC: the owner asked for research or audits to run unattended for five hours. The closed
  spike's hold on the seat was released and the Rust lane given the board; it ran the port there (97 stories, 92 pass,
  5 skipped, 0 fail; PR #25 open). `main` at `9b4e8ad` passes the gate; the figure for transitions that need hardware
  counts by name (58: QR 22, SD 22, smartcard 21) while 84 simulator-testable transitions and 10 host commands wait
  for stories; the story tool's traces carry no hint words, its raw console log and the untracked framebuffer evidence
  do; the bytecode frozen in the default simulator is stale; 181 runs on three executors without one failure; three
  passes of the story tool give identical traces, and layout traces keep addresses in clear. Report:
  `docs/research/experiments/2026-12-08-unattended-audit/report.md`. While clearing up: 3,548 scratch directories
  of failed simulator starts removed from /tmp and an orphaned simulator of the closed spike stopped
  (`IMP-046`). `IMP-038` to `IMP-046` written.
- 12:47 UTC: the owner authorized changes to any Amperstrand repository for today's goal, the two
  repositories tested on the F469. `specte-rs-rust-board` started (brief `rust-board-brief.md`).
  On the owner's answers the ccid lane's campaign and console daemon on the board were stopped
  at 12:46 UTC; the data reset may erase QSPI too. Relay 3 went to `specte-hil-spike`.
- 12:29 UTC: the owner decided that the bench board is flashed only as needed. `IMP-028` goes to `ready`
  with the refusal and the force flag removed from its scope.
- 2026-12-07 12:04 UTC: the owner asked why the F469 bench board shows only a serial port and how labgrid
  should model flash access. Read-only research; proposal written
  (`docs/research/experiments/2026-12-07-hardware-hil/flash-access-profiles.md`); `IMP-028` written,
  `owner-decision`. Nothing on the bench was changed by this session.
- 2026-12-07 08:12 UTC: IMP-021 landed and pushed (`ffd796d`, `a9efa43`). `origin/main` also took #6, #8
  and #9; the local `main` stays behind on another lane's commit. A hardware spike session is
  started under the owner's direction. IMP-026 corrected: 23 of 23 templates fully drawn; what
  is left needs hardware or new stories.
- 2026-12-07 07:58 UTC: `origin/main` moved to `9a35364` (pull request #5) and the local `main` to
  `6661081` (another lane, not pushed) while this session worked. IMP-021 moved onto `9a35364`
  and tested there: the queue is empty after it. IMP-026 written. State, Next item 4 and
  decision 6 say so.
- 2026-12-07 07:51 UTC: IMP-021 built and tested on the owner's "go", not landed; State, Next item 4 and
  decision 6 say so. IMP-025 written; IMP-013 carries the inventory of the bench.
- 2026-12-07 07:20 UTC: IMP-020 pushed on the owner's delegated judgment; `main` and `origin/main` are
  at `d40c9ca`; the unit's worktree removed. Next opens with where the loops stand and a
  recommendation on how to continue. The session stops here.
- 2026-12-07 07:10 UTC: IMP-020 landed on `main` as `d40c9ca` on the owner's word, not pushed.
  State and Next say so. The night window is over (its note has the closeout); the research
  wake writes into this file. Decision 8 is linked to `IMP-022`.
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
