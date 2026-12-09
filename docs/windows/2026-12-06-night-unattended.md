# Unattended window: night of 2026-12-06 to 2026-12-07 (specte-rs)

Written 2026-12-06T21:18Z (clock read in the turn that wrote this file).

## Mission

Keep the UX map moving while every gate stays green on main: bank the truth on main
(full gate, both maps), finish the two widget types the Slint port still lacks
(`arc`, `mbox`), and make the status and the maps report what the renderer really
draws. The production supervisor is armed only once its queue no longer contains the
path the OpenCode IMP-020 lane is working on.

## Grant (owner, 2026-12-06 about 21:10Z)

The owner's words: "plan and execute and keep working on this project for the next
8 hours committing and pushing frequently. make sure not to fight the opencode lane".

Until 2026-12-07T05:10Z the Hermes session of this window may:

- commit and push, by explicit path only, never `git add -A` in the shared checkout;
- open PRs, and land its own green units on main the way the supervisor does: full gate
  PASS in a worktree, rebase, fast-forward;
- start `specte-supervisor` with one lane once its queue is clear of the IMP-020 path.

Still owner-gated, unchanged by this grant: files that judge or report the work
(`tools/gate.sh`, `tools/supervisor.py`, `tools/status.py`, `tools/coverage.py`,
`tools/validate_spec.py`, `tools/compile_spec.py`, `tools/gen_robot.py`,
`python/specter_harness/`), the stories and spec rows of IMP-020 (the OpenCode lane's),
hardware, a new crawl recording, the wallet crate.

## State at open (verified at 21:16Z)

- `origin/main` at `76d2683` (`agent: widget:xpub`), 46 commits since `794b728`. The
  supervisor window of the day ended at 14:00Z: 17 green units, 2 red, 1 parked.
- The last full gate before this window was a FAIL on `gen_port_map --check`, eight
  hours old; a full gate runs in this checkout as the first act of the window.
- Queue of `tools/supervisor.py --dry-run`: `divergence:text-saved` (attempt 1) only.
  Widget units wait behind it, because the queue offers widgets only when no divergence
  unit is pending.
- OpenCode lanes active: an IMP-020 stories session in this checkout (uncommitted:
  `AGENTS.md`, `docs/handoff/hermes.md`, `docs/playbook/`, `docs/research/`, one file
  under `docs/windows/`); a compiler-assisted migration research lane in the worktree
  `specte-rs-genmigrate`; the ai-testing research lane ended at 20:43 CET (branch
  `research/ai-testing`, 8 ahead of main, not pushed).
- Maps: port map 86 done, 58 no test, 1 no ui element (gate of 12:05 CET); the legacy
  map is stale (254 transitions against 259 in the spec).
- The renderer now handles `label`, `btn`, `page`, `sw`, `table`, `ta`, `btnm`,
  `qrcode`; `arc` and `mbox` are missing. `tools/status.py` still lists
  `{label, btn, page}`, so the status line and both maps under-report what is drawn
  (4 of 23 templates) and `ported` stays at 1. Syncing that constant is a change to a
  file that reports on the work: it goes as a PR for the owner.

## Lanes of this window

| lane | who | paths |
|---|---|---|
| widget units `arc` and `mbox` | Hermes, under the rules of `docs/prompts/supervisor-brief.md` | `rust/`, `spec/`, in a worktree |
| production supervisor | armed when its queue is clear of IMP-020 | one lane, units in their own worktrees |
| IMP-020 stories and spec rows | OpenCode session | `spec/stories/`, `spec/flows/`, `docs/research/experiments/` |
| compiler-assisted migration research | OpenCode session | worktree `specte-rs-genmigrate` |
| status and maps truth | Hermes, as a PR | `tools/status.py` |

## Wake protocol

Nothing polls. A wake (tick or watcher) reads, in this order:

1. `date -u`, then the terminal lines of every runner: `build/gate.log` in this
   checkout, `build/supervisor/ledger.jsonl`, `journalctl --user -u specte-supervisor`.
2. `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/status.py`.
3. `git log origin/main`, `git worktree list`, `git branch --list 'agent/*'`.
4. Standing research mission (the owner set it at about 22:12Z; text in
   `docs/research/mission.md`): read `python3 tools/research_registry.py summary`; then
   either continue the experiment in flight (EXP-A) or take one bounded step of the next
   open item by priority. Record the evidence under `docs/research/exp/<letter>/`, update
   `docs/research/registry.json` (`check` must exit 0), commit by explicit path, push.

Then it acts: bank anything finished on disk; after a landing run the full gate in this
checkout, regenerate both maps when the map check is the only red, commit by explicit
path, push; append one dated line to the wake ledger below; re-arm the consumed watcher.

## Watchers and ticks

- W1, the supervisor-arm trigger: exits (and wakes) when `tools/supervisor.py --dry-run`
  offers no divergence unit, or when the OpenCode IMP-020 session has been idle for 30
  minutes. On wake: dry-run again; arm
  `systemd-run --user --unit=specte-supervisor --property=Restart=on-failure --property=RuntimeMaxSec=9h --setenv=HOME=/root --working-directory=/root/rewrite/specte-rs /usr/bin/python3 tools/supervisor.py --until 2026-12-07T05:10:00Z --lanes 1`
  only if the queue is then clear of IMP-020.
- Ticks at 22:40Z, 00:10Z, 01:40Z, 03:10Z and 04:10Z: checkpoint (gate, maps, ledger
  line). No new unit starts after 03:50Z (the last 80 minutes close, they do not open).

## Owner-gated (parked)

Hardware, publishing, a new crawl recording (it renumbers the recorded stories), the
wallet crate, IMP-020, every change to a file that judges or reports the work.

## Wake ledger

- 2026-12-06T21:18Z open. Full gate started in this checkout. Nothing armed yet.
- 2026-12-06T21:16Z to 21:30Z: full gate PASS in this checkout, both maps regenerated and
  pushed (`3cd7a14`). Unit `arc` and `mbox` built in the worktree `specte-rs-hermes-widgets`
  under the unit rules: `cargo test` 15 passed, a render test checks the pixels of both frames,
  full gate PASS there, landed on `main` as `402d6e7`.
- 2026-12-06T21:33Z: gate on `main` after the landing: PASS, 55 tests on the spec model,
  `rust_sim` and `legacy_sim`. Two PRs wait for the owner: #5 (the supervisor's own copy of the
  drawn widget types) and #6 (`tools/status.py` constant, maps regenerated: 23 of 23 templates,
  `ported` 6, 0 done rows on an undrawn screen). The supervisor is not armed: its only queue
  unit is `divergence:text-saved`, the path of the OpenCode IMP-020 lane; W1 is watching.
  Watchers running: W1 `proc_8cf82102b851`; ticks `proc_ae69f81fb5a0` (22:40Z),
  `proc_db6a72d67668` (00:10Z), `proc_b7671b06c356` (01:40Z), `proc_431f7df5a550` (03:10Z),
  `proc_1aebe24d2226` (04:10Z).
- 2026-12-06T22:28Z: the owner set a standing research mission (eight tracks, experiments A to F).
  Registry and mission text pushed (`681297e`), its checker corrected in `e6932b3` (the
  first message claimed a rule that was not in the file). EXP-A started with
  `tools/research/trace_firmware.py`: the traced run of the 55 stories is in flight
  (background `proc_cb269ff07431`, scratch `/root/.hermes/cache/scratch/rw-exp-a/`).
- 2026-12-06T22:42Z: EXP-A step 1 done and pushed (`7616099` on top of the tracer commits): the 55 stories
  run under the tracer with a 16 MB heap, 55 of 55 pass (run 4); 274 functions observed;
  `docs/research/exp/a/`. Hermes cron job `specte-rs-research-wake` (`09ef0643d3cf`, daily
  06:40 CET, branch and PR only) created at the owner's "integrate into the wake mechanism"
  and test-fired at 22:35Z with a small EXP-E step; its result is question Q4 of the
  registry until `cronjob list` shows a status.
- 2026-12-06T22:43Z: the test fire of the research wake ended with status ok: it opened PR #7 (EXP-E step 0) from
  its own branch and removed its worktree. I have not reviewed the numbers of PR #7. Its branch was
  cut before the EXP-A commits, so `registry.json` may conflict when it is merged.
- 2026-12-07T08:10Z: AFTER THE WINDOW, at the owner's request (reviewed between 07:45Z and 08:10Z): PRs #5, #6, #9 and #8 merged (squash, heads deleted), #7 closed as superseded by #9. Each merged tree was gated first in a separate worktree with an isolated build directory: PASS, 61 of 61 on the three executors, and the tree on main was compared with the tested tree after each merge: equal for #5, #6 and #9. For #8 it was not: two commits of another lane (ffd796d and a9efa43, supervisor files only) reached main one minute before my merge; they share no file with #8, and the gate on main a36fde2 (everything together) passes, 61 of 61. #6 was rebuilt before merging: its first version predated d40c9ca and no longer merged; the change to the constant is the same, and both maps were regenerated again by their generators (UX map ported and stubbed 1 and 35 to 6 and 30; done rows on a screen not fully drawn 31 to 0). The registry conflict between #8 and #9 was resolved by content. The checkout /root/rewrite/specte-rs was not touched: another lane is committing in it (6661081, unpushed) and it is 6 commits behind origin/main.
- 2026-12-07T04:13Z: LAST LINE of the window (04:10Z tick). Final gate in this checkout with the isolated build directory: PASS, 55 of 55 on the spec model, rust_sim and legacy_sim; port map 86 of 145 rows done with no dangling reference; spec integrity 0 errors, 0 of 114 stories failed (seventh gate run of the window). Nothing landed from anyone else: PRs #5, #6, #7 and #8 are open. Supervisor: service inactive, no process; it was not armed in this window. OpenCode lanes idle (migration research 304 min, the others longer). /root/.cargo-target-specte-main is removed after the gate (2.2 GB freed). No tick and no watcher is armed after this line. The closeout section of this file is rewritten from live state. The other lanes' uncommitted work was left as found: the playbook edits in this checkout, six files in the imp-020 worktree, two in the genmigrate worktree.
- 2026-12-07T03:13Z: checkpoint of the 03:10Z tick, and a correction of my 00:50Z line. Nothing landed on main from anyone else (main at c82b724, my own lines only); supervisor ledger unchanged at 58 rows; OpenCode lanes idle (migration research 246 min, the others longer); PRs #5, #6, #7 and #8 are all open and unmerged. Gates: last runs PASS (shared and isolated build directory); no Rust change since. Mission step: re-verified under pressure the claim that three module groups are unreachable behind a hardware check. Two third of it held, one did not. Holds for the memory card: specter.py:156 selects the keystore by is_available(), MemoryCard.is_available returns False without a card (keystore/memorycard.py:51), and the trace holds 55 calls of uscard.CardConnection.isCardInserted, all returning false. Wrong for hosts.sd: the simulator mounts and opens an SD (platform.SDCard.mount, open, file_exists are traced), so its functions are simply not called by the stories, reason not established. README, registry and the body of PR #8 are corrected (commit 2aec2bb, PR body read back after the patch). A closeout section is in this file, written from live state at 03:13Z; the 04:10Z tick writes the last version and removes /root/.cargo-target-specte-main. One tick left.
- 2026-12-07T01:44Z: correction to my 01:44Z line: it said the negative result was pushed to the PR #8 branch. At that moment it was not: the script had stopped at a check (the run with the modified tracer had overwritten the committed step 3 summary), and nothing had been written. The summary file of run 10 is restored, the README and the registry carry the result, and commit 25075cf is on the PR #8 branch (worktree clean, level with origin).
- 2026-12-07T01:44Z: checkpoint of the 01:40Z tick. Nothing landed on main since my last line (main at b36e1c2, PR #8 open and not merged); supervisor ledger unchanged at 58 rows; OpenCode lanes idle (migration research 154 min, the others longer); the imp-020 worktree still holds its six uncommitted files, the playbook edits in the checkout are another lane's and were left alone. Gates: the last two runs pass (shared and isolated build directory). Mission step: tested whether the tracer's module scan is what starves its sweep thread. Rejected: with the scan skipped unless a module appeared, still 1 of 55 processes reached 200 passes and 11 heartbeat lines (55 of 55 stories, 58,237 records). The change is reverted; the negative result is in the experiment README and the registry, pushed to the PR #8 branch. Two ticks left (03:10Z, 04:10Z).
- 2026-12-07T00:50Z: EXP-A step 3 is in PR #8 (branch research/exp-a-step3, commit a8ba662, pushed): calls are attributed to the module that defines the function. Run 10 under the tracer: 55 of 55; of 93 modules with a definition 57 are observed and 31 are not (16 firmware, 15 embit). Established: `hosts.sd`, `keystore.memorycard` and `keystore.javacard.*` sit behind a hardware check the simulator fails, so no story trace can carry a contract for them. Open: `qrencoder` and five screens without a call; the tracer's sweep thread finishes a pass in 1 of 55 processes, cause unknown. A regression of an intermediate state (`crawl.009`, recursion error, runs 8 and 9) is fixed before the commit. Gate on main with the isolated build directory: PASS, 55 of 55 on all three targets (fifth gate run). The debug run I called in flight in my 00:19Z line had not started: two patch scripts failed on an assertion and I read files left by an earlier run as its result; nothing from it was committed. Hazard and the decision for the owner are written into the handoff file (decision 8).
- 2026-12-07T00:27Z: GATE FAILURE ON MAIN AT 00:10Z, RESOLVED 00:24Z. `tools/gate.sh all` in the checkout failed although no Rust file had changed since the pass at 23:44 CET: `no field arcs` and `no field mboxes` on `ScreenWidgets`. Cause found: cargo reported `specte-model` Fresh while the rlib it linked (`/root/.cargo-target/debug/build/specte-model/f1a565458369bfc9/out/`, written 23:55:53 CET) was built from sources without those fields; main's `lib.rs` has had them since 22:30:42 CET. `touch rust/model/src/lib.rs` forced the rebuild and the gate passed again (fourth gate run of the night). It is a hazard of the shared build dir, not of main: every checkout builds into `/root/.cargo-target` (global `~/.cargo/config.toml`), and two worktrees of this repo were seen writing `specte-model` into one and the same artifact slot (`ad75c828f052217d`: the infra-rendered and the rewrite-harness worktrees), so the last checkout to build decides what the others link against. Which checkout wrote the stale rlib was not established. For my own gate runs on main from now on: `CARGO_TARGET_DIR=/root/.cargo-target-specte-main` (isolated, cold build running). Not changed: the global cargo config and `tools/gate.sh`, both the owner's. Remove `/root/.cargo-target-specte-main` when the window ends.
- 2026-12-07T00:19Z: checkpoint of the 00:10Z tick. OpenCode lanes idle (IMP-020 session 117 min, migration research 64 min), nothing landed from them. Mission step: EXP-A step 3, attribution by defining module from a source index (run 7 and run 8 of the tracer): of 93 modules with a def, 57 observed, 5 unattributable (a function name defined in several modules), 31 never observed (16 firmware, 15 embit). Not yet an answer: button callbacks are still untraced (0 wrapped), and `keystore.memorycard` (19 defs) is not attributed; a debug run for the first is in flight. Run 8 lost one recorded story (`crawl.009`) under the tracer, as run 3 lost `crawl.011`: two single, different failures in eight runs, neither repeated.
- 2026-12-06T23:16Z: W1 fired at 22:44Z: the OpenCode IMP-020 session idle for 31 minutes, queue still `divergence:text-saved`. Decision: the supervisor is not armed for the rest of this window and W1 is not re-armed. Reasons: that one unit is the path whose fix the IMP-020 lane prepared in a detached worktree and left uncommitted for the owner, so a unit would work over work waiting for review; and every other unit the supervisor would offer is a no-op until PR #5 is merged (its queue still lists 15 templates whose widget types the window already draws).
- 2026-12-06T23:16Z: EXP-A step 2 done and pushed (`034d167`). The blind spot of step 1 was a MicroPython type name: a function that closes over outer variables is a `closure`, and the launcher's five replacements are closures, so the tracer skipped them. With closures wrapped, bytes recorded as hex and wrapping before the boot: 55 of 55 pass, 339 functions, 18 with serialisable calls. Still open: calls are attributed to the first namespace seen, not to the defining module, so the list of never observed modules is not a coverage statement. My hypothesis of the 22:44Z line (from-import binding) was wrong. Two tool defects found and fixed in this step (a missing brace that passed py_compile; a broken restore); one diagnostic run of mine failed all 55 tests because of the brace, outside the gate.
- 2026-12-06T23:06Z: checkpoint of the 22:40Z tick. Gate on `main` `03526cc` PASS (55 of 55 on the three executors). The supervisor stays unarmed on purpose: its only queue unit is `divergence:text-saved`, whose fix is prepared by the OpenCode IMP-020 lane and waits for the owner; the widget queue is exhausted (PR #5 not merged). W1 and four ticks alive. Mission step: EXP-A step 2 (aliases patched, bytes as hex) ran 55 of 55, 274 to 306 functions, but the module coverage did not move (24 to 23 of 58): the from-import binding is not the blind spot. Cause under diagnosis.

## Findings of the window

- The view model skips a label whose role is not title, note, message or progress: 17 label
  rows in 11 templates (`derivation_input`, `host_settings`, `mnemonic_new`, `pin`, `prompt`,
  `transaction`, `wallet_address`, `wallet_confirm`, `xpub` and others; the list is in PR #6).
  The compiled spec keeps only the box of a label, not its text, so these rows need their text
  carried the way the message box now takes it from theme layout. Until then `label` counts as
  drawn and the maps over-state these templates.

<!-- closeout:start -->
## Closeout (written from live state at 2026-12-07T08:12Z; refreshed after the window, when the owner asked for the PRs to be reviewed)

**Window.** Opened 21:16Z on 2026-12-06, ended 06:40Z on 2026-12-07 (07:40 CET); no tick and
no watcher was armed after the 04:10Z wake. This version was written after the window, at
the owner's request. The supervisor was not armed in the window (reason in the 23:16Z line
of the ledger); at this writing its service is `inactive` and 0
`tools/supervisor.py` process(es) run.

**On `main` since the open.** 34 commits since `76d2683`: 11 carry the
checkpoint subject of this file (its three other notes commits are in the list); the other
23:

- `3cd7a14` window: night of 2026-12-06 opened; port map and legacy map regenerated from the full gate (PASS)
- `402d6e7` widget: arc and mbox drawn by the Slint window (progress spinner, exit dialog)
- `7de5d96` window notes: arc and mbox landed, two PRs for the owner, supervisor-arm watcher armed
- `681297e` research: the standing mission and its registry (50 entries, nine experiments)
- `e6932b3` research registry: a reproduced entry needs a result file
- `8d4cab3` EXP-A started: a tracer for the legacy firmware calls under the stories
- `37edfb2` window notes: standing research mission in the wake protocol; EXP-A in flight
- `ccd66c1` EXP-A tracer: smaller thread stack, earlier flush, a larger heap through a symlink legacy root
- `7616099` EXP-A step 1: the firmware traced under the 55 stories (55 of 55 pass with a 16 MB heap)
- `d86c6b4` window notes: EXP-A step 1 done; research wake created and test-fired
- `03526cc` research registry: the Hermes wake works (one test fire, status ok, PR #7)
- `034d167` EXP-A step 2: closures are the blind spot; bytes as values; wrapping before the boot
- `b390416` handoff: decision 8, the shared cargo build directory
- `c82b724` window notes: closeout from live state
- `7377c1c` window notes: closeout from live state
- `d40c9ca` spec: six divergences between the spec model and the firmware fixed, pinned by six stories (IMP-020)
- `9a35364` supervisor: widget queue in step with what the window draws (#5)
- `3d0f58b` status: RENDERED_WIDGET_TYPES in step with the window (maps regenerated) (#6)
- `7e81c8d` research: EXP-E step 1, amplify wallets.rename mechanically (3 rows, one Rust divergence) (#9)
- `ffd796d` supervisor: a work-list story is replayed on the firmware before a unit is built for it (IMP-021)
- `a9efa43` supervisor: a unit's brief names the spec model, not the firmware, as the one that shows the unexpected screen
- `a36fde2` EXP-A step 3: attribute traced calls to the defining module (#8)
- `9281fa6` window notes: closeout from live state

**The PRs of the window** (four opened in it, #9 by the research wake at 06:40 CET; state read from GitHub at this writing):

- #5 MERGED (infra/supervisor-rendered): supervisor: widget queue in step with what the window draws
- #6 MERGED (infra/rendered-widget-types): status: RENDERED_WIDGET_TYPES in step with the window (maps regenerate
- #7 CLOSED (research/EXP-E-20261206): research: EXP-E step 0, the transitions one generated story fires (tes
- #8 MERGED (research/exp-a-step3): EXP-A step 3: attribute traced calls to the defining module
- #9 MERGED (research/EXP-E-20261207): research: EXP-E step 1, amplify wallets.rename mechanically (3 rows, o

All five were reviewed after the window at the owner's request: #5, #6, #9 and #8 merged
(#6 rebuilt on `main` first), #7 closed as superseded by #9. The evidence is in one comment
on each PR. #8 is the research of the night (experiment A, steps 1 to 3).

**Gates.** In this checkout: last gate run: mode=all at=2026-12-07T09:07:29+01:00 (3m10s old); gate result: PASS. With an isolated build directory: gate result: PASS (rw-review-gate-main.log, written 2026-12-07T08:08Z); that run is the gate on `main` after the merges. One failure in the
window, at 00:10Z, caused by the shared cargo build directory and not by a change on `main`
(00:27Z line of the ledger, decision 8 of `docs/handoff/hermes.md`).

**Supervisor.** Ledger at 58 rows, last unit `widget:xpub` green. Not armed: its only queue unit
is `divergence:text-saved`, the path of the IMP-020 lane (23:16Z line).

**OpenCode lanes at this writing.** Compiler-assisted firmware migration research pl, idle 0 min; New session - 2026-12-06T09:43:51.385Z, idle 0 min; U16 RAM layers task in ccid-firmware-rs, idle 71 min.

**Worktrees.**

- `specte-rs` 6661081, 27 modified, 17 untracked
- `specte-rs-genmigrate` 6661081, 2 modified, 2 untracked
- `specte-rs-hermes-widgets` 9281fa6
- `specte-rs-infra-imp-021` a9efa43
- `specte-rs-infra-initial-state` 6661081
- `specte-rs-infra-rendered` b8c04f5
- `specte-rs-research` 088a427
- `specte-rs-rewrite-harness` a67946a, 194 modified
- `specte-rs-test-quality` ee82575, 8 modified
- `specte-rs-wallet-core` b2a2aa6, 6 modified, 4 untracked

**Research mission, where it stands.** Experiment A has measured three things and produced
no Rust test contract yet: (1) the 55 stories run under the tracer (55 of 55, 58,315 call
records, 337 functions); (2) 18 functions have calls with plain arguments and results that a
contract could carry; (3) of 93 modules with a definition, 57 are exercised by the stories
and 31 are not. Established with direct evidence: the memory card modules cannot be reached
in the simulator (`uscard.CardConnection.isCardInserted` returned false in all 55 calls).
Not established: why `qrencoder`, `hosts.sd` and five screens have no call, and why the
tracer's sweep thread finishes a pass in 1 of 55 processes. Experiments B to I are proposed
only. The daily research wake (`specte-rs-research-wake`) continues this on a branch and a
PR; PR #7 is its test fire. The ledger records its schedule as daily at 06:40 CET, which
falls inside this window; that schedule was not re-verified at this writing, and that wake
builds in the shared cargo build directory (decision 8 of the handoff file).

**Corrections made during the window** (the ledger keeps the wrong lines, these say what
held):
- 22:44Z, hypothesis that from-import binding was the tracer's blind spot: wrong (23:16Z).
- 00:19Z, a debug run "in flight": it had not started (00:50Z line).
- 00:50Z, "`hosts.sd` behind a hardware check": wrong for `hosts.sd`, right for the memory
  card (03:10Z line; PR #8 corrected before merge).
- 01:44Z, a result "pushed" before it was (01:44Z correction line).

**Left for a next session, in order.**
1. Done after the window: #5, #6, #8 and #9 merged, #7 closed.
2. Decide the cargo build directory (handoff, decision 8).
3. Experiment A, step 4: emit the first Rust test contract for one of the 18 functions with
   serialisable calls and replay it against `rust/model`; mark the memory card modules in
   the port map discussion as "only a unit test with a fake can prove it".
4. The tracer's sweep thread (cause unknown) and the three groups without a call.
5. The IMP-020 lane's uncommitted work (six files in its detached worktree, the playbook
   edits in this checkout): commit or move (handoff, decisions 1 and 3).

**Cleanup.** `/root/.cargo-target-specte-main`: absent, removed after the last gate run of this window. The review build directory
`/root/.cargo-target-specte-review` (absent) is removed after the gate on `main`. Scratch
`/root/.hermes/cache/scratch/rw-exp-a` (110M, pruned after 24 h idle).
Background processes still alive at this writing:

```
none
```
<!-- closeout:end -->
