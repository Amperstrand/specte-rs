# Unattended window: 2026-12-10, the completion window (specte-rs)

Written 2026-12-10T07:10Z (clock read in the turn that started the window: 07:04Z), with its
checkpoint 2 of 11:30Z, by the coordinator session: opencode, Herdr agent `specte-rs-coordinator`
(pane `w16:p41`).

## Mission

The owner's word, given in that session at about 06:55Z of 2026-12-10, under the title
"Specte-rs: autonomous product completion and engineering acceleration":

> Operate autonomously for at least 12 elapsed hours, preferably 24 hours where resources and
> current authorization permit. Act as the engineering coordinator for Specte-rs. Use Hermes,
> OpenCode, Herdr, Git, the existing project supervisor, available build hosts and Labgrid.
> Our objective is a complete, polished, usable native Rust Specter-DIY port, independently
> verified in the simulator and on the actual hardware. Continue improving the machinery that
> produces and verifies the firmware. We have demonstrated that the methodology works. We
> should now use it to finish the product efficiently. Do not spend the operating window
> producing another broad architectural proposal.

The window runs from 06:55Z of 2026-12-10: twelve hours at least (until 18:55Z), and twenty-four
at most (until 06:55Z of 2026-12-11). The coordinator closes it earlier only when resources or
the authorization in force no longer permit, and says so in the ledger.

## Decisions in force

Those of 2026-12-09 (`docs/coordination/DECISIONS.md`), read at the open on `origin/main`
`cd4e6de`, the snapshot the owner named: unchanged. Green pull requests with the full gate's
evidence on them merge without a word (D1); the six files that judge or report still need the
owner's word each time; an agent closes when its pull request merges (D2); the milestones are
in the order of D3; the board is built at `opt-level = "s"` (D4); cost is not a constraint and
tooling that makes later agents faster is wanted (D7). The owner's word of today adds to them
and relaxes none: "Do not reinterpret this prompt as permission to bypass current repository
policy."

## Grant and its limits (owner, 2026-12-10 about 06:55Z)

- **Merges**: as D1 and the runbook. Protected-file changes are prepared, tested and offered
  in a pull request marked for the owner's word; they are not merged in this window.
- **Hardware, permitted on the designated Specter-DIY development board**, by the owner's
  words of today: "execute all twelve journeys under the established authorized hardware
  policy"; "Immediately investigate whether the current main image has been tested. If not,
  produce a reproducible image and execute all twelve journeys"; "Queue physical verification
  where required"; "Keep the board productive whenever available"; "Use human assistance only
  for the steps that require it, and collect them in the designated issue" (#39).
- **The established policy is that of the windows of 2026-12-08, word for word**:
  hardware on the labgrid place `f469-specter-film` alone (STM32F469I-DISCO, ST-LINK
  `066FFF505567494867224125`); a write at `0x08000000` only when the board does not already run
  the image; a whole read of the flash to `/opt/bench/backups/` of the bench host before every
  write; the debugger's `DBGMCU_CR` put back after a write; `st-flash` or OpenOCD as the writer.
  Every hardware action goes through `rust/board/tools/hw_worker.py` (or the tools it names),
  never by a serial line, a reset or a power cycle of its own.
- **Never**, as in every window: option bytes, readout protection, fuses, permanent security
  settings, a device of another project, the shared labgrid configuration, a storage medium of
  unknown content (no card goes into the slot), the two `f469-*.service` units of the ccid lane,
  `/tmp/opencode/overnight-stop`. The owner today: "Use only the identified development board
  under current authorization. Do not change option bytes, permanent security settings or
  unrelated hardware."
- **Bound recovery.** Two flashing or boot failures in a row on one image: the board is left
  alone, the diagnostics are kept, and the host work goes on. A failed acquire of the place
  means no serial access, no flashing, no reset.
- **Test material is synthetic** ("Use only synthetic keys, synthetic wallets and regtest
  transactions. The project remains experimental and unsuitable for real funds").
- **Still the owner's word, unchanged**: the six files of D1, publishing, the device UI stack
  (the window prepares the comparison and the proposal, not the switch), a seed-storage or
  security policy (the window collects what it needs in one decision record and works on what
  does not need it), full ports of SeedSigner and Krux.
- **Both build hosts of the lab may be used** for deterministic work ("Make both build hosts
  useful"), by processes the coordinator starts by hand for the window and records here with
  their PID, log and stop. No service, timer or cron is installed on either host; nothing is
  registered to a CI system.

## Who does what

- **The coordinator** is this session (opencode, `specte-rs-coordinator`, pane `w16:p41`,
  worktree `/root/src/worktrees/specte-rs-coordinator-1210`, build directory
  `/root/.cargo-target-specte-coordinator`). It does what the runbook gives the coordinator
  (merges, banks, records, looks across; it does not write the product code of the lanes), and
  what today's word adds: it starts the hardware work inside the grant, and it assigns work to
  lanes ("co-ordinate with the other agents as needed or assign them specific tasks").
- **The Hermes session** of pane `w16:p2H`, coordinator since 2026-12-07, had its own word from
  the owner at 06:45Z: "plan and execute the things that you can do without hardware", on an
  SD card emulated by an image file, the smart card through `pcscd`, and Sparrow for the
  pictures. In this window it is a lane (worktree `specte-rs-hermes-vboard`): it keeps the
  research wake and `docs/handoff/hermes.md`, it does not take the board, and it takes an
  integration point only as the next line says.
- **Integration points** are claimed by a comment on the roadmap (#50), one holder at a time.
  The coordinator holds one at each wake. A lane that wants to merge its own pull request
  between wakes claims it there first, runs the runbook's procedure, and releases it.
- **The research wake** (Hermes cron `specte-rs-research-wake`, daily 06:40 CET) stands. Its
  next fire is inside this window (05:40Z of 2026-12-11); it reads this note first and takes
  an ask from "Asks for the research" below when there is one.
- **The supervisor** (`tools/supervisor.py`) does not run while an integration point runs
  (D5), and it is not started in this window until the queue of section "Work units" feeds it
  (the owner's word: it "should not become idle merely because its original divergence and
  widget queues are exhausted").

## Lanes: how they persist their work and how they are cleaned up

The plan the owner asked for ("spawn new herdr sessions as appropriate but make sure we have a
plan for how they persist their work and get cleaned up").

1. **A lane is one bounded change with one owner.** Name `specte-rs-<lane>` (Herdr agent and
   tab), worktree `/root/src/worktrees/specte-rs-<lane>`, its own branch, its own build
   directory (`CARGO_TARGET_DIR`), its own `.venv`. It claims its issue by a comment before it
   starts (two lanes never work one issue).
2. **It persists at each stop**: commit and push to its branch, a draft pull request at the
   first stop, and the pull request's body kept as its handover (what is done, what is not,
   how to continue from its head). A file that exists only in a worktree does not exist.
3. **It closes when its pull request merges** (D2). One-shot lanes run as `opencode run` in a
   Herdr pane and exit when they are done, so no idle process holds memory; a lane that must
   stay at the bench or at a long job is an interactive session in its own tab.
4. **Memory is the scarce resource on ai-legion** (at the open: 8 GB available, the swap
   full). A new lane starts only when `MemAvailable` is at least 4.5 GB, inside
   `opencode-bounded`, and at most three one-shot lanes run at once. The authoritative gate
   runs in the coordinator's build directory, one at a time; a lane runs its fast checks and
   leaves the full gate to the integration.
5. **Cleanup, by the coordinator, after a merge**: the branch is pushed and the worktree is
   clean (`git status --porcelain` empty), then the worktree the coordinator created for that
   lane is removed and its local branch deleted; a Herdr pane the coordinator opened is closed
   after that. Panes and sessions of other sessions are never closed.
6. **Uncommitted work is banked, never discarded**: when a lane is idle for some hours, its
   work is committed on the worktree's own branch with a message that says who wrote it and
   that it was banked, pushed with `-u`, and named in the ledger. Never while the lane runs.
7. **Trees from before this window** (24 worktrees under `/root/src/worktrees/specte-rs-*`)
   are listed at the first wake with a proposal each (`kept`, `gc-ready`, `quarantined`);
   branches of merged pull requests are deleted and their clean worktrees removed; trees with
   uncommitted work wait for the owner's word unless the runbook's banking rule covers them.

## Work units, in order

Each is a lane unless it says "coordinator". A lane takes the first free line, one at a time;
the coordinator adds lines at each wake from what the lanes find.

| # | unit | owner (lane) | claim |
|---|---|---|---|
| 1 | Milestone 1 on the image of the current `main`: the image built at fixed paths, the twelve journeys on the board; the result on #53 | coordinator, by hand (`build_image.py`, `hw_worker.py`) | #53. **Done 07:22Z**: twelve of twelve (`docs/research/experiments/2026-12-10-m1-on-the-image-of-main.md`) |
| 2 | Milestone 2: both story suites on the board, from the image of `main`, with the wallet; unsupported, skipped and failed kept apart; the stories that assume recorded answers named | coordinator, by hand (`hw_worker.py`, `run_stories.py`) | #54. **The proof run is made 07:46Z to 08:24Z**: 96 pass, 0 fail, 5 skipped at a step of the SD card, of 101 stories (`docs/research/experiments/2026-12-10-m2-story-suites-on-the-board.md`); the five of the card stay open |
| 3 | P0: the review of a transaction is complete and can be read (every output and its destination, amounts, fee, change, the inputs, the warnings of mixed wallets and unknown inputs, locktime and version, cancellation, a confirmation bound to the transaction that was reviewed); slides scroll | `specte-rs-tx-review` | #144. In course: one commit and the pictures of the review on main; no pull request yet |
| 4 | P0: boot, lock and what the host may ask: the table of every command in every session state, with tests and negative assertions | `specte-rs-session-authz` | #143. In course: #147 (the Rust model refuses the host until the PIN is set or entered), #148 for the owner's word, #149 a decision, #150 a divergence |
| 5 | P0: characterization apart from genuine verification: a story and a port-map row say what they rest on; the obligations ledger is generated and feeds the work | `specte-rs-obligations` | #145. In course: the generator is written and not run; no pull request yet |
| 6 | Evidence manifest of every authoritative run (candidate tree, legacy revision, simulator hash, spec revision, toolchain, lock, suites, executor, crypto backend) | `specte-rs-evidence` | #82 |
| 7 | Gate correctness: bounded false-green regression tests for the Robot step, counts, stale outputs, skips, timeouts, build status, stale binaries, the integrated tree | `specte-rs-gate-tests` | #90, #110 |
| 8 | The second host as a deterministic worker, measured; a persisted job queue with immutable inputs | `specte-rs-second-host` | #55, #58 |
| 9 | Persistence that is safe to build now (non-secret settings, atomic writes, corruption and deletion); one decision record for the rest | `specte-rs-persistence` | new issue |
| 10 | Milestone 4: the QR rig (GM65, S20), the crates for QR and BC-UR, the steps that need a hand on #39 | `specte-rs-qr-rig` | #57 |
| 11 | UX polish of the journeys: scrolling, clipping, long strings, errors; `take_clicked()` verified before any change | `specte-rs-ux-polish` | #72, #124 |
| 12 | The surviving planted defects: tests that see a missing side effect, a wrong guard, an incomplete observation | `specte-rs-mutation` | #61, #94 |
| 13 | Simulator throughput measured, then sharded | `specte-rs-sim-throughput` | #58 |

The owner's split of agent effort, to be kept in view at each wake: about 35 % genuine
Specter-DIY functionality, 25 % transaction review, session security and persistence, 20 %
tooling and distributed verification, 15 % physical interfaces and UX, 5 % research. The
deterministic workers (build, simulator, board) run independently of it.

## State at open (verified 06:55Z to 07:10Z)

- `origin/main` is `cd4e6de` (the owner's snapshot; nothing merged since). 88 pull requests
  merged in all, at least 14 of them on the evening of 2026-12-09. Open: #135 (the research
  wake's, mergeable, no review) and #131 (the research lane's `getrandom` row, in conflict with
  `main`, one objection: a stale legacy map). 26 open issues.
- **Milestone 1 is met in fact and not recorded.** The twelve journeys passed twelve of twelve
  (54 checks) on the board on 2026-12-09 at 20:27Z to 20:35Z, on the image of `main` at
  `9beb203` with the wallet, built at fixed paths (`b2ec4c83…`, 1,608,996 bytes,
  crc32 `0xafbdaa85`): `/root/bench/SEATS.md` of 20:35:13Z, `rust/board/README.md` ("the first
  image built that way ran on the board the same evening: `9beb203`, twelve of twelve
  journeys (#113)") and `docs/research/experiments/2026-12-09-dbgmcu-cr-on-the-board/journeys-run.journey.json`.
  Nobody wrote it on #53, which is open. The image of the current `main` (`cd4e6de`,
  `88ac4f67…`) ran on no board. The board still runs `b2ec4c83…`; the place is free.
- `tools/status.py` on `cd4e6de`: spec of 108 states, 272 transitions, 18 host commands;
  130 stories (33 hand-written, 38 recorded, 59 edges); transitions 123 of 272 fired (107 of
  177 that the simulator can test, 60.5 %; 58 need hardware fixtures); states 75 of 108 seen
  (25 hardware-only); **8 of 18 host commands exercised**; port map 93 done, 54 no test, 1 no
  ui element; legacy map 47 items: 6 ported, 30 stubbed, 5 specified, 6 missing.
- Lanes alive at the open: the Hermes lane (`w16:p2H`, working); the research lane (`w16:p35`,
  on #131); four opencode lanes closed out and idle (`w16:p3X` mission-hw, `w16:p3Y` triage,
  `w16:p3W` rust-anything, the recovery lane on pts/104). No unit of the supervisor, no gate
  and no heavy job runs. Leftovers of other sessions, listed for the owner and not touched: a
  suspended opencode of 2026-12-05 (PID 3378167); two orphaned legacy simulators of 2026-12-08
  (PIDs 3042178, 3051105) whose worktree is gone; two headless `opencode serve` listeners
  (ports 4096 and 4198) with no client.
- Hosts: ai-legion 20 cores, 8 GB available of 31, swap full; ai-legion-small 16 cores, 26 GB
  available of 31, 159 GB free (read over ssh at the open).

## Asks for the research

None yet. The wake takes the first line that is free and writes its result under
`docs/research/`, as it does for its registry.

## Wake protocol

A wake is every 60 to 90 minutes. It reads `date -u`, this ledger, `python3 tools/lanes.py`
and `/root/bench/SEATS.md`. Then, in order: what is in flight on the board and in the queues;
the merge procedure for each pull request whose gate passes; one gate on the union of what it
merges; the banking of what is idle; a new lane where a line of "Work units" is free and
memory permits; the checkpoint below. The last wake opens nothing new and closes the window
with the six headings. The checkpoint is written here and in `docs/coordination/STATUS.md`
(`tools/lanes.py --write`), and both reach `main` as the coordinator's ledger pull request.

## Checkpoints

Each checkpoint: elapsed time, `main`, the image on the board, the milestones, genuine
functionality added and the stand-ins left, simulator and board results, independent
verification, open failures, active lanes, queue lengths, throughput, decisions for the owner,
the next units.

- 2026-12-10T07:10Z, open (15 min in). **`main` at `cd4e6de`. Milestone 1 met on 2026-12-09
  on `9beb203` and unrecorded; unit 1 starts now.** State as above. This note. Next: unit 1 on
  the board, then the first three lanes (units 3, 4 and 5) as memory permits.
- 2026-12-10T07:40Z, checkpoint 1 (45 min in). Elapsed 45 minutes; **`main` at `cd4e6de`**;
  the board on the image of that commit (`88ac4f67…`, 1,617,932 bytes), the place free.
  **Milestone 1 is met on the image of the current `main`: unit 1, twelve of twelve journeys,
  46 checks, none false, one write, `DBGMCU_CR` restored** (the record is in this pull request
  and goes on #53, which closes with it). Milestones 2 to 4 are not begun. Genuine
  functionality added: none in this checkpoint (the work of the lanes is in course). Simulator
  result: none new (the gate of this pull request is the first of the window). Independent
  verification: the journeys' keys against their own derivation and their signatures judged by
  Bitcoin Core, on the board. Open failures: none. Active lanes: `specte-rs-tx-review`
  (`w16:p43`, branch `tx/review-information-complete`, unit 3), `specte-rs-session-authz`
  (`w16:p44`, `session/host-command-matrix`, unit 4), `specte-rs-obligations` (`w16:p45`,
  `tools/obligations-ledger`, unit 5), all started between 07:20Z and 07:33Z; the Hermes lane
  (`w16:p2H`, #136) and the research lane (`w16:p35`, #131) as at the open. Queues: none yet
  (the job queue is unit 8). Throughput: the image of a commit builds in 40 s; a run of the
  twelve journeys holds the board for 8 minutes 30 seconds. Memory: 7.8 GB available with three
  lanes. Decisions for the owner: none new. Next: the gate of this pull request and its merge;
  #53; unit 2 (the story suites on this image) and a fourth lane (`specte-rs-evidence`, unit 6)
  as memory permits.
- 2026-12-10T11:30Z, checkpoint 2 (4 h 35 min in). **`main` at `26ea44d`** (#146 of the Hermes
  lane, 07:55Z; nothing since). The board: the image of `7d4bf6e`, which is the bytes of the image
  of `cd4e6de` (`88ac4f67…`, 1,617,932 bytes; `build_image.py --expect` says "the image is the one
  expected"), up; the place free. **Milestones: 1 done and closed (#53, 07:45Z); 2: the proof run
  is made (unit 2, 07:46Z to 08:24Z, one command of the worker, no write: 96 pass, 0 fail, 5
  skipped at a step that needs an SD card, of 101 stories in three suites); its record goes on
  #54, where the five stories of the card stay open; 3 and 4 not begun.**
  - **What went wrong in between.** The coordinator's session was cut off from 07:47Z to 11:21Z
    (3 h 34 min); the run of unit 2 on the board went on by itself and ended by itself. At
    08:55Z the usage limit of five hours of the provider fell on every lane at once: three lanes,
    the coordinator, the Hermes lane and the research lane on one plan spent it in two hours.
    The three lanes stopped with the exit status 1, none with a pull request ready.
  - **What the lanes left.** `specte-rs-session-authz`: four commits pushed; **#147** (draft,
    mergeable): the Rust model asked only the wallet whether the device is locked, and nothing
    set that lock before a key was loaded, so a request of the host opened its screen over the
    PIN pad of the boot and the request after it signed: reproduced with the real wallet and
    closed in `dc6f60e`; the table of every command in every place of a session in the tree
    (`809d4e3`, `ea7bd2c`); #148 for the owner's word (D1: the rule of the Python model and the
    step of the gate); #149 a decision for the owner (four points); #150 a divergence. The gate
    on the head of #147 (`617164e`, union `1c082f5`): PASS at 11:27Z. The lane is resumed at
    11:24Z for its independent review. `specte-rs-tx-review`: one commit (`84a9240`: the
    confirmation complete where the renderer gets it, a test that reads the pixels) and the
    pictures of the review on `main`, banked by the coordinator (`c27d45e`); no pull request.
    `specte-rs-obligations`: the generator written and not run, banked (`678c598`); no pull
    request.
  - **Rule from this, for the rest of the window:** one lane of the model at a time beside the
    coordinator; the board, the gate and the merges are the coordinator's, by tool; the
    coordinator's turns few and batched.
  - Genuine functionality added: none merged yet (#147 is the first, security). Simulator
    results: the gate of #142 and of #147, both PASS. Independent verification: the journeys and
    the stories on the board, the signatures judged by Bitcoin Core. Open failures: none.
    Active lanes: `specte-rs-session-authz` (resumed); `specte-rs-tx-review` and
    `specte-rs-obligations` stopped, their work pushed. Queues: none. Memory: 7 GB available.
  - Decisions for the owner: **#149** (what the host gets from a device that is not unlocked: four
    points) and **#148** (the word for two files that judge the work).
  - Next: the review and the merge of #147; the image of the new `main`; the board (the journeys,
    then the story suites: 9 and 38 minutes); `specte-rs-obligations` and `specte-rs-tx-review`
    resumed one after the other.
