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
| 3 | P0: the review of a transaction is complete and can be read (every output and its destination, amounts, fee, change, the inputs, the warnings of mixed wallets and unknown inputs, locktime and version, cancellation, a confirmation bound to the transaction that was reviewed); slides scroll | `specte-rs-tx-review` | #144. **Done 15:14Z**: #154 merged (the review complete where the renderer gets it and read from pixels; a slide of the finger scrolls the page; the confirmation bound to the transaction that was reviewed); on the board 15:18Z to 16:08Z on the image with it (the journeys 12 of 12; the row `sign` of the table signed and mined; the suites 96 pass, 0 fail, 5 skipped). The slide on the panel is for a hand (#39, queued 16:18Z); the follow-ups are on #144 |
| 4 | P0: boot, lock and what the host may ask: the table of every command in every session state, with tests and negative assertions | `specte-rs-session-authz` | #143. **Done 12:17Z**: #147 merged (the Rust model refuses the host until the PIN is set or entered, and again after `Lock device`, a card switch and a wipe); on the board 13:12Z to 13:38Z (#156, #160). For the owner: #148 (D1), #149. Open: #150 |
| 5 | P0: characterization apart from genuine verification: a story and a port-map row say what they rest on; the obligations ledger is generated and feeds the work | `specte-rs-obligations` | #145. **Done 16:01Z**: #155 merged (the generator, its 30 tests, the journal and the ledger at four tiers: 347 obligations owed, 5 in course, in 134 work units; `tools/obligations.py --check` exits 0 on `main`); for the owner: #170 (D1: the step of the gate); #157 and #158 proposed by the lane |
| 6 | Evidence manifest of every authoritative run (candidate tree, legacy revision, simulator hash, spec revision, toolchain, lock, suites, executor, crypto backend) | `specte-rs-evidence` | #82. **Done 17:50Z**: #174 merged (`tools/manifest.py`: one manifest per run, each field with the file it was read from; 53 tests; three manifests of today under `docs/coordination/runs/`). A second session's review found 23 defects in two passes, three of them ways to a false green, each closed with a test that failed before it. The rule of the gate stays with the owner: #180 (D1). Three small things found at the first use are on #82 |
| 7 | Gate correctness: bounded false-green regression tests for the Robot step, counts, stale outputs, skips, timeouts, build status, stale binaries, the integrated tree | `specte-rs-gate-tests` | #90, #110. Not finished: the lane `specte-rs-gate-tests` (`w16:p46`), **paused at 14:50Z** (the rate limit of the plan) and not resumed; #167 a draft. Its six files that were not committed are banked at 17:26Z by the coordinator on `tools/gate-false-greens-change` (`49ddd61`, pushed); #167 still names the branch `tools/gate-false-greens` (`18572a3`). Its change to `tools/gate.sh` is an offer for the owner (D1): it is not merged in this window |
| 8 | The second host as a deterministic worker, measured; a persisted job queue with immutable inputs | `specte-rs-second-host` | #55, #58. **First slice landed 13:32Z** (the lane `mission-hw`, #159): one command builds the image of a commit on the second host, 44 s there once prepared (`second_host.py`, 16 tests). The queue is not begun |
| 9 | Persistence that is safe to build now (non-secret settings, atomic writes, corruption and deletion); one decision record for the rest | `specte-rs-persistence` | new issue |
| 10 | Milestone 4: the QR rig (GM65, S20), the crates for QR and BC-UR, the steps that need a hand on #39 | `specte-rs-qr-rig` | #57 |
| 11 | UX polish of the journeys: scrolling, clipping, long strings, errors; `take_clicked()` verified before any change | `specte-rs-ux-polish` | #72, #124 |
| 12 | The surviving planted defects: tests that see a missing side effect, a wrong guard, an incomplete observation | `specte-rs-mutation` | #61, #94. In course: the lane (`w16:p4A`), started 15:51Z; #179 a draft with its handover written and its independent review in course since 17:41Z. What it says: of 452 mutants of `rust/model`, 225 were seen by the crate's tests and 102 alive under everything; seven tests more see 23 of them (248 seen, 79 alive); the tool's seven defects each with a test. **Done 19:06Z**: #179 merged; the lane closed by D2 |
| 13 | Simulator throughput measured, then sharded | `specte-rs-sim-throughput` | #58. **First slice 15:42Z**: #168 (the Hermes lane): the three story suites on four loopbacks in 222 s, where the board takes 38 minutes (`rust/board/tools/loopback_shard.py`). The steps of the gate itself are not sharded |
| 14 | The board asks what #147 closes: the `reset` journey sends the words of the host to a device without a PIN, and taps nothing | coordinator, by hand | **Done 13:45Z**: #156 and #160 (on the image before #147 the request opened a panel over the PIN pad) |
| 15 | The four security invariants that have no test of their own (work units 3 to 6 of the obligations ledger: what `unload` forgets, what a new key needs, that nothing is kept, that a framebuffer that cannot be read is an error and not an acknowledgement) | `specte-rs-invariants` | #145, #59. The lane (`w16:p4C`) started 17:51Z and ended 22:26Z; #184 is `ready` with two defects of the product fixed in it. Gate PASS on the union `7790342`, by hand rc 0, the twelve journeys in the loopback; **not merged at checkpoint 6: its image has no whole run on the board** |
| 16 | The runner of the stories on a board judges a step without an action, and a request of the host with a `confirm` | `specte-rs-stories-runner` | #54. **Done 02:48Z**: #187 merged. With its runner, on the board 19:20Z to 19:55Z: `legacy_v1` 24 pass, `divergences_v1` 4 pass and 2 skipped (a card), `research` 1 pass |
| 17 | The 31 stories that no run on the board had run yet, on the image of `main` | coordinator, by hand (`hw_worker.py`, `run_stories.py --stories`) | #54. **Done 17:43Z, with a finding**: `research` 1 pass (`edge.xpub-repeat`, 124 of 124 steps); `divergences_v1` 4 pass, 2 skipped at a step that needs a card; `legacy_v1` 1 pass, 7 that fail at their host step and 16 not judged, both for two defects of the runner (unit 16). On this image, of 132 stories: 102 pass on the board, 7 wait for a card, 23 are not judged there |
| 18 | The traces of the three suites on the board against those of the loopback of the second host | coordinator, by hand | #54, #56. **Done 18:20Z**: 101 stories equal, step for step (1,431 steps: 665 actions, 766 screens), with the limit that the loopback's binary is named and its source is not (`docs/research/experiments/2026-12-10-board-and-loopback-same-traces.md`) |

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
- 2026-12-10T13:50Z, checkpoint 3 (6 h 55 min in). **`main` at `5481503`.** The board: the
  image of `main` (`3f259435…`, 1,619,596 bytes, crc32 `0xc283e623`; the bytes of `59740cf`,
  built again from `5a200cc`: the same; nothing of the firmware changed since), up; the place
  free. **Milestones: 1 done (#53). 2: the proof run is made and made again on the image with
  #147 (96 pass, 0 fail, 5 skipped at the SD card, of 101); the five stories of the card stay
  on #54. 3: #154 in its review. 4: the authorization of the host is closed and verified on
  the board.**
  - **Merges by the coordinator's wakes since checkpoint 2 (eight), each with the gate on the
    union of `main` and the head, the evidence on the pull request, and the tree of `main`
    compared with the tree that was gated:** #151 (11:31Z, this note and the record of
    milestone 2), **#147 (12:17Z)**, #131 (12:29Z, the lane of the research wake: `getrandom`
    with a count out of range is refused before any screen), #135 (12:31Z, research: the
    skeleton before the model), #152 (12:43Z, the Hermes lane: a card recorder, the reader's
    place, the transcript of a real card), **#159 (13:32Z, the lane `mission-hw`: the first
    slice of unit 8, the image of a commit built on the second host by one command)**, #156
    (13:42Z) and #160 (13:45Z). Since the open: nine.
  - **Genuine functionality added: #147, security.** Before it the model asked only the wallet
    whether the device is locked, and nothing set that lock before a key was loaded: a request
    of the host opened its screen over the PIN pad, its Confirm loaded the words of the host,
    and the request after them signed (reproduced with the real wallet). Now the model refuses
    every request while the device is closed, with `error: Device is locked`, and opens no
    screen: from the start until a PIN is set or entered, from `Lock device`, from a card
    switch, from a wipe. The independent review of the lane found one more place (the PIN pad of
    a card switch): closed in the same pull request. **#131**: a count out of range is refused
    before any screen. Stand-ins left: no change (the port keeps nothing, and has no QR, no
    USB, no card).
  - **The board, on #147.** The image with it: the journeys 12 of 12 (54 checks, none false);
    the three suites 96 pass, 0 fail, 5 skipped; the table of the host 23 requests, 32 checks.
    **A finding: that table reads the same before and after #147, because it asks an unlocked
    device only.** No journey and no table ever asked a board for the state #147 closes. The
    coordinator added the question to the `reset` journey (#156): the words of the host are
    sent to the fresh device, with no PIN and no key, and nobody taps. On the image of `main`:
    refused, no screen, 12 of 12, 56 checks (twice, 13:12Z and 13:29Z). **On the image before
    #147: the request opened a `Prompt` over the PIN pad** (run of 13:21Z: 11 of 12). The
    record: `docs/research/experiments/2026-12-10-the-device-closed-to-its-host-on-the-board.md`.
  - **The image before #147 ran the journeys four times in all** (07:15Z, and 11:59Z, 12:07Z,
    12:14Z): 48 journeys, none failed.
  - Simulator results: the gate of each of the eight merges, PASS (two to five minutes each).
  - Independent verification: on the board, the journeys (their keys against their own
    derivation, their signatures judged by Bitcoin Core) and the stories; on the host, the
    tests of #147 with the real wallet, and the journeys of #156 on the loopback.
  - Open failures: none. **Open for the owner:** #149 (four points), #148 (D1: the rule of the
    Python model and the step of the gate; rebuilt on `main` as one commit of four files), one
    behaviour left as the legacy has it and flagged on #147 (after a wrong old PIN in a change
    of the PIN the device stays unlocked), #150 (a divergence of the import answer). On
    ai-legion-small, #159 leaves `~/specte-second-host` (2.8 GB) and the container
    `specte-image-box:1`; the commands to remove them are in that pull request.
  - **The gate has ways to a false PASS (for unit 7; verified by reading `tools/gate.sh`, not
    yet by tests):** a Robot run of zero tests passes (`0 tests, 0 passed, 0 failed`), and so
    does a run of skips; the step that builds `specte-sim` reads only lines that begin with
    `error`, not the exit status of the build; the exit status of Robot is not read;
    `validate_spec` is judged by a line looked for in the whole log of the gate; the identity of
    the legacy simulator is not written down. The brief of `specte-rs-gate-tests` is written.
  - **The supervisor is idle, and why:** its queue is empty (`--dry-run` at 12:32Z: the lists
    of divergence and of widgets are drained; two stories, `crawl.010` and `edge.038`, wait for
    a verdict on the firmware). To feed it from the obligations ledger is a change to
    `tools/supervisor.py`, which is D1. Until the owner's word, the units of the window run as
    one-shot sessions with briefs, gated and merged by the coordinator.
  - **The usage limit of the provider.** It fell at 08:55Z and was gone by 11:21Z: the window
    of five hours seems to run from 11:15Z to 16:15Z. Since 11:15Z on the plan: the coordinator,
    two lanes, the Hermes lane, and a job of another repository of this host (not mine, not
    touched). Rule kept: one or two lanes beside the coordinator.
  - Active lanes: `specte-rs-tx-review` (#154, in its review), `specte-rs-obligations` (#155, in
    its review), the Hermes lane (host only; its pull requests are left ready for the wakes),
    the research wake (#153, a draft in course). `specte-rs-session-authz` is closed: its
    worktree removed, its branch of #147 deleted at the merge. Queues: none. Memory: 7 GB
    available with two lanes. Throughput: the journeys hold the board 8 minutes 30 seconds, the
    three suites 38 minutes, the table of the host 4 minutes; the gate two to five minutes.
  - Two things learned by the merges, both now in the coordinator's scripts: a pull request
    whose base is the branch of another is closed when that branch is deleted at the merge (it
    happened to #148; repaired at 12:25Z, and the merge refuses while another pull request has
    the branch as its base); and the gates run in a worktree of their own, so that a run on the
    board, which reads the tools of a worktree for 50 minutes, is never under a change of tree.
  - Next: the gate and the merge of #154 and #155 when their reviews are dealt with; the image
    of the new `main` and the board (the journeys, 9 minutes; after a change to what the host
    may ask, the table and the suites too); `specte-rs-gate-tests` when a place beside the
    coordinator frees; the queue of unit 8 from the ledger of unit 5; checkpoint 4 at about
    15:30Z.
- 2026-12-10T16:17Z, checkpoint 4 (9 h 22 min in). **`main` at `eb0d4eb`.** The board: on the
  image of `eb0d4eb` (`3227c742…`, 1,675,644 bytes, crc32 `0xce70afa3`; the bytes of every
  commit since #153: #169, #168, #165 and #155 change nothing of the firmware) since 16:11Z,
  **held for the run in course** (the journeys, the table, the suites; the end near 17:00Z;
  written once, after the whole flash was read to `specte-before-20261210-161125.bin`). Before
  it, the image of `6ae223f` (`06009610…`), with #154, ran from 15:18Z to 16:08Z. **Milestones:
  1 done (#53). 2: made a third time on the image with #154 (96 pass, 0 fail, 5 skipped at the
  SD card, of 101); the five of the card stay on #54, and #172 (the storage seam, the Hermes
  session `w16:p48`) is in course as a draft. 3 ("it runs by itself"): this window is its
  proof run, eighteen merges by the coordinator's wakes, each with the gate on the union and
  the evidence on the pull request; the decisions it leaves are counted below. 4 (the QR rig):
  not begun here; the QR evidence is with the Hermes session `w16:p48`.**
  - **Merges since checkpoint 3 (nine):** #163 (13:51Z, that note), #162 (13:54Z, the timings
    of a gate run), #164 (14:03Z, the coordinator's watchdog, with no model), **#154 (15:14Z,
    P0)**, **#153 (15:33Z, the research lane's landing)**, #169 (15:39Z), #168 (15:42Z) and
    #165 (15:45Z), three of the Hermes lane `w16:p2H`, and **#155 (16:01Z, the obligations
    ledger)**. Since the open: eighteen; `main` has 22 commits more than at the open.
  - **Genuine functionality added: #154.** The review of a transaction is complete where the
    renderer gets it and is read from pixels by a test; a slide of the finger scrolls the page,
    a row for a row, to the last row and never past it, and a finger that slid taps nothing; the
    confirmation is bound to the transaction that was reviewed (nothing is signed without a
    confirmation that names the digest of the bytes to sign, nor for another transaction, nor
    where no row of the page is on the screen). An independent review before the merge found
    seven assertions that could not fail (`611862e` closes them); its other findings are
    follow-ups on #144. Stand-ins left: no change (the port keeps nothing, and has no QR, no
    USB, no card; #172, in course, is the seam the card needs).
  - **The board, on #154** (the image of `6ae223f`, `06009610…`, 15:18Z to 16:08Z, one write):
    the journeys 12 of 12; the table of the host 23 requests, 32 checks, the row `sign`
    answered after one tap on `Confirm` and mined by Bitcoin Core; the suites 96 pass, 0 fail,
    5 skipped. **A limit, said plainly: nothing that the console can drive moves a finger on
    the page.** The slide on the panel is on #39 for a hand (queued 16:18Z; nothing to flash:
    the board is on an image that has #154). On the image before it (`3f259435…`) the journeys
    passed every time they ran: with #147 and with the check of #156, and the soak of four
    runs from 13:55Z to 14:24Z, 12 of 12 each.
  - **Two records are stale where the tree moved, and say so:** the ledger of #155 has its
    tiers B, C and D on trees before this `main` (tier B: a tree before #154 changed the
    crates); the journal of the baseline of the mutants is that of 2026-12-09. Both are units
    in course or named as next steps on their pull requests.
  - **An error of the coordinator, corrected.** From 15:21Z to 15:28Z the gate worktree had
    the branch of the research lane checked out; a branch is one reference for every worktree,
    so the lane's own merge commit (`53c9c03`) was left out of the history of #153 for the
    coordinator's (`24ca274`: the same two parents, the same tree). Said on #153. From now on
    the gate worktree stays detached, and no branch of a lane is checked out there. A second
    one, with no effect: `hw_worker.py --then` takes one string; a call of 16:09:38Z with
    `{console}` apart stopped at its own argument parsing and took nothing (`SEATS.md`).
  - **The rate limit of the plan.** A second limit, by request and not by five hours ("Rate
    limit reached for requests"), fell on two lanes at 14:35Z and 14:45Z with six to eight
    sessions on one plan; each stop cost five minutes. The runner of the lanes waits it out
    now (`lanes/runner.sh`), and the gate-tests lane was paused at 14:50Z for it.
  - Simulator results: the gate of each of the nine merges, PASS; two minutes and a quarter
    each, one gate at a time on the host (the gates of another session ran from 15:51Z, and
    the gate of #155 waited for them).
  - Independent verification: on the board, the journeys (their keys against their own
    derivation, their signatures judged by Bitcoin Core) and the stories; on the host,
    `cargo host-test` of the device and of the renderer on the union of #154 (device
    87 + 10 + 3 + 1, render 11 + 8), the thirty tests of the tool of #155, the Python tool tests that the gate does
    not run (ten files, before each merge that could touch them), and the nightly suite of
    #153 on three executors (the lane's).
  - Open failures: none. **Open for the owner:** #149 (four points), #148 (D1), #170 (D1: the
    step of the gate for the ledger), #167 (D1, when its lane resumes: the false greens of the
    gate), #173 (D1: a recovery session's change to the waits of the harness, not this
    window's), #82 (the reference firmware and the rule of the gate), the words of
    `INV.review-read-whole` (the ledger says "before Confirm can be pressed"; #154 keeps
    `Confirm` at every position, as in the legacy), #157 and #158 (proposed by the lane of
    #155), and what is on #144 as not done (the animation of the slide; a `touch` line for the
    simulators; the warning on a derivation index far from the last one used).
  - Active lanes: `specte-rs-evidence` (`w16:p49`, unit 6, #174 a draft) and
    `specte-rs-mutation` (`w16:p4A`, unit 12), both started at 15:50Z from `ce72164`;
    `specte-rs-gate-tests` paused. Closed since checkpoint 3: `specte-rs-tx-review` (15:07Z;
    worktree, build directory of 7.8 GB and branch removed) and `specte-rs-obligations`
    (15:52Z; worktree, build directory of 2.8 GB and branch removed; the local branch of #170
    stays). Other sessions on this repository: the Hermes lane `w16:p2H` (its three pull
    requests merged at the wakes), the Hermes session `w16:p48` (#172, the storage seam of
    #136; the QR evidence of #138), a recovery session (#173), and the lane `mission-hw`
    (`w16:p3X`), which relays the owner's words. Queues: none. Memory: 5.9 to 6.8 GB
    available with two lanes. Disk: 89 GB free. Throughput: the image builds in 38 s; the
    journeys hold the board 7 minutes, the table 4, the suites 37.
  - The owner's words of the afternoon, relayed by `mission-hw`: 14:13Z, #154 and #155 are to
    land; 14:58Z, #153 and #154 are to land as soon as practical because other lanes wait on
    them. Both orders are met.
  - Next: the result of the board on the image of `eb0d4eb` (near 17:00Z) and its record;
    #174 and the pull request of `specte-rs-mutation` at the wakes; #172 when the Hermes
    session leaves it ready (a change to the firmware: the gate, then the board); the
    gate-tests lane resumed when a place beside the coordinator frees; the close-out of the
    window: the last image on the board verified, the ledger (checkpoint 5), the dispositions
    on #56.
 - 2026-12-10T18:40Z, checkpoint 5 (11 h 45 min in: the close of the twelve hours the owner
   named). **`main` at `0dd30f2`, and this note after it.** The board: on the image of `eb0d4eb`
   (`3227c742…`, 1,675,644 bytes, crc32 `0xce70afa3`) since 16:11Z, **up and free**; three
   complete runs on that image and the one before it in the afternoon (below). **The firmware of
   `main` has not changed since #153: the image built at `ce72164` and the image built at
   `eb0d4eb` have the same sha256 (`3227c742…`), and from `eb0d4eb` to `0dd30f2` nothing changed
   outside `docs/` and `tools/`. So the board is on the firmware of `main`.**
   - **Milestones.** 1 done (#53). 2: made again on the image of `eb0d4eb` (96 pass, 0 fail,
     5 skipped of 101), **and the 31 stories that no run on the board had run yet ran at 17:20 to
     17:43 UTC**: the story of #153 passes (124 of 124 steps); five more pass; two more wait for
     a card; 23 are not judged there for two defects of the runner, not of the device (the
     traces show every screen the stories expect). So, on this image, of the 132 stories: **102
     pass on the board, 7 wait for a card, 23 wait for the runner** (#54). 3 ("it runs by
     itself"): this window is its proof run, twenty-one merges by the coordinator's wakes, each
     with the gate on the union and the evidence on the pull request. **And the board and the
     loopback of the second host give the same traces for the 101 stories of the three suites,
     step for step.** 4 (the QR rig): not begun here; the QR and the USB wire are with the
     Hermes session `w16:p48` (#178 a draft).
   - **Merges since checkpoint 4 (three):** #175 (16:22Z, that note), #183 (17:25Z, the record
     of the two runs on the board, with the files of both) and #174 (17:50Z, `tools/manifest.py`
     and its tests). Since the open: twenty-one; `main` has 25 commits more than at the open.
   - **The board in the afternoon.** On the image with #154 alone (`6ae223f`, 15:18Z to 16:08Z,
     one write) and on the image of `eb0d4eb` (16:11Z to 17:01Z, one write): the journeys 12 of
     12 each time; the table of the host 23 requests, 32 checks; the suites 96 pass, 0 fail,
     5 skipped. The table reads the same on the two images and as before #154: 20 rows word for
     word, three answers differing in random or derived values only. A third time on the same
     image at 17:13Z (no write: the board already ran it): the journeys 12 of 12, then the 31
     stories. The record is `docs/research/experiments/2026-12-10-two-images-of-main-on-the-board.md`
     (#183).
   - **The board and the loopback.** The verify job of the Hermes session ran the three suites on
     the loopback of the second host at 15:50Z; the coordinator compared its 101 traces with the
     board's of 16:24Z to 17:01Z: equal, step for step (1,431 steps: 665 actions, 766 screens),
     with four controls on the comparator. **The limit:** that job's step that should have built
     the loopback stopped at its own command line (`loopback-build rc=1`), and the suites ran on
     a binary that was already there: its sha256 is known, its source is not. The script is
     corrected since (the later runs on that host say `rc=0`). The note says it:
     `docs/research/experiments/2026-12-10-board-and-loopback-same-traces.md`, with the script
     and its result.
   - **`tools/manifest.py` (#174).** The manifests of the two runs of the afternoon on the image
     of `eb0d4eb` are made with it and committed here. Three small things found at the first
     use are on #82: the command lines of `docs/coordination/README.md` named a word `build`
     that the tool has not (corrected here); the reading of the lines of a log does not know the
     line of a story that could not be judged, so the readings of `legacy_v1` disagree and its
     counts are `null` (the safe side); and a suite whose stories were not all judged is still
     `complete: true`, which says that the log ended.
   - **Lanes.** `specte-rs-evidence` closed at 17:50Z (D2: its pull request merged; worktree
     and branch removed; it built nothing). `specte-rs-gate-tests`: not resumed; its six files
     that were not committed are banked by the coordinator at 17:26Z and pushed
     (`tools/gate-false-greens-change`, `49ddd61`); #167 names the earlier branch. Three lanes
     in course at 18:35Z, the most the memory of the host allows (3.6 GB available with them):
     `specte-rs-mutation` (#179: its handover is written, its independent review runs since
     17:41Z), `specte-rs-stories-runner` (17:46Z) and `specte-rs-invariants` (17:51Z; #184 a
     draft from 18:25Z). The invariants lane is the one that waited for a place from 17:05Z.
   - **The rate limit of the plan** fell once more: on the invariants lane at 18:15Z (one
     refusal, three minutes).
   - **GitHub answered 500 to the creation of a pull request from 17:07Z to 17:18Z** (eleven
     minutes; fourteen attempts, two branches, short and long bodies; issue comments went
     through).
     The record of the board was opened at 17:18Z (#183). No pull request was lost.
   - **A slip of the coordinator, caught before `main`.** The first draft of the note of #183
     carried numbers written from memory (the end of the journeys of the first run; what the row
     `sign` sends; the commit of the image before). Each was read back from the files of the
     runs and corrected before the commit. The rule stands: a number goes into a record from
     the file that holds it.
   - Simulator results: the gate of each of the three merges, PASS. Independent verification:
     on the board, the journeys, the table, the suites and the 31 stories; the traces of the
     board against those of the loopback; on the host, by hand on each union: the 53 tests of
     `tools/test_manifest.py` in two time zones, `tools/manifest.py --check` on the three
     manifests, against checkouts of the commits they name where they name one (every fact
     that can be compared agrees), `tools/test_timings.py` (6), `tools/test_obligations.py` (30),
     `rust/board/tools/test_build_image.py` (12), `tools/obligations.py --check`.
   - Open failures: none. **Open for the owner:** #149 (four points); the offers that need the
     owner's word (D1): #148, #170, **#180** (new: the gate asks which legacy oracle it runs),
     #173 (a recovery session's); #167 (paused); #82 (the reference firmware and the rule of
     the gate, and the three small things of the manifest); #157 and #158; the words of
     `INV.review-read-whole`; what is on #144 as not done; **#54** (seven stories wait for a
     card on this board; the 23 that wait for the runner); and, from #179 when it lands: of 117
     kills under the stories, 92 are stories that go through a stand-in of
     `tests/fallbacks.json`, which is worth the look of the owner of the stories.
   - Other sessions on this repository: the Hermes session `w16:p48` (#172 the storage seam and
     #178 the USB wire, both drafts in course; its verify job on `main` commits), a recovery
     session (#173), the lane `mission-hw` (`w16:p3X`). Queues of this coordinator: none.
     Memory: 3.6 GB available with three lanes. Disk: 80 GB free.
   - **Next.** The pull requests of the lanes at the wakes (#179, the runner's, #184), each
     with the gate and what is run by hand; `legacy_v1` on the board again once the runner is
     fixed (24 verdicts expected); #172 and #178 when the Hermes session leaves them ready (a
     change to the firmware: the gate, then the board, then the image of `main` compared by its
     sha256). The twelve hours are met at 18:55Z; the coordinator stays to the owner's word or
      to the end of the twenty-four hours (06:55Z), lets the lanes in course end and integrates
      them, and starts no lane after 04:30Z.
- 2026-12-11T04:00Z, checkpoint 6 (21 hours 5 minutes in). Elapsed 21 hours 5 minutes; **`main`
  at `dd3e799`**; the board on the image of that commit (`14a9c386…`, 1,703,260 bytes), up, the
  place free, **and no whole run of a hold on that image**. The last image with one is
  `3227c742…`, of `eb0d4eb`. Milestones: 1 met, and met again on every image up to
  `3227c742…`; 2 met on it (96 pass, 0 fail, 5 skipped of 101); 3 ("it runs by itself"):
  twenty-six merges by the coordinator's wakes, each with the gate on the union and the evidence
  on the pull request; 4 (the QR rig): not begun by the coordinator. Genuine functionality added
  since checkpoint 5: the wire protocol of Specter-DIY at the port of the Rust device (#178).
  Stand-ins left: those of `tests/fallbacks.json`, counted again on `main` by #195.
    - **Merges since checkpoint 5 (four):** #179 (19:06Z: the measurement of the mutants that
      survive every test, and seven tests that see 23 of them), #195 (23:00Z: the journal of the
      stand-ins taken again on `main` after #190), #187 (02:48Z: the runner of the stories judges
      a look and a request with `confirm`) and #178 (03:08Z: the USB wire). Since the open:
      twenty-six. `main` has 33 commits more than at the open: three are the triage lane's
      (#173 at 21:40Z, #190 at 22:15Z, #191 at 23:08Z; **#191 changes `tools/gate.sh`, a file
      under D1**: whether the owner's word was given, the coordinator does not know), and four
      are other sessions'.
    - **The board from 19:20Z to 19:55Z** on `3227c742…` (no write): the journeys 12 of 12,
      then the 31 stories outside the suites with the runner of #187: `legacy_v1` 24 pass,
      `divergences_v1` 4 pass and 2 skipped at a step that needs a card, `research` 1 pass.
      **So, on that image, of 132 stories: 125 pass on the board and 7 wait for a card.** The
      nine stories of `ways_back` (#190, after that run) have not run on the board.
    - **The board and the loopback, read a second time with both sides pinned** (`eb0d4eb` on
      the board, `ae2c2ac` in a loopback built for it): 101 traces equal again, the same counts
      on each line (1,431 steps: 665 actions, 766 screens); the four controls of the comparator
      say apart what differs. The note is
      `docs/research/experiments/2026-12-10-board-and-loopback-same-traces.md`.
    - **The two holds of the night verified nothing, and the cause is not the port.** 03:11Z to
      03:25Z on the image of `main` with #184 (`7790342`, `c24f6d80…`) and 03:26Z to 03:39Z on
      the image of `main` alone (`14a9c386…`): the journeys 1 of 2 and 9 of 12; no table, no
      suite. `f469-campaign.service` and `f469-console.service` were on the board: user units
      of the bench on `ai-legion-small`, not this session's, back with the reboot of that host
      at 21:52Z. The campaign asks the board for `TEST_STATUS` and `TEST_GC` every minute, the
      commands of the test mode of the legacy firmware; its console daemon holds the virtual COM
      port of the ST-LINK, the one port the exporter serves, so two readers split what the board
      sends; its ladder of recovery restarts the daemon (03:12:43, 03:19:01, 03:25:20,
      03:31:39, 03:37:57, 03:44:16, 03:50:35Z), resets the ST-LINK over USB and the MCU over
      SWD. The reset "at the first dump of the framebuffer" of the first hold and the three
      losses of the second fall in its rounds. The coordinator stopped nothing (the stop switch
      of the campaign is the owner's) and left the board on the image of `main`. The entries of
      `/root/bench/SEATS.md` of 03:12Z, 03:26Z and 03:39Z say it.
    - **#184 (the four security invariants) is gated and not merged.** Gate on the union
      `7790342`: PASS (03:08Z to 03:11Z). By hand on the same tree: all rc 0. The loopback built
      from it: the twelve journeys pass. It stays open because its image has no whole run on the
      board. **So two defects of the product are on `main` until it lands:** the key stays
      loaded after `unload`, and a wipe keeps the session, the model and the wallet.
    - **The rate limit of the plan** held the coordinator twice: 19:53Z to 22:48Z (2 hours 55
      minutes) and 23:01Z to 02:41Z (3 hours 40 minutes). Nothing ran in between.
    - Simulator results: the gate of each of the four merges, PASS. Independent verification:
      the verify job of the second host (the Hermes session's) on the head of #202 at 03:14Z to
      03:30Z and on the head of the storage lane at 03:36Z to 03:51Z: rc 0 both, 101 stories:
      96 pass, 5 skipped, 0 fail. The coordinator put two jobs in that queue at 03:55Z, for the
      head of `main` and for the head of #184; their result is in the close-out.
    - Open failures: none known on `main`. **Not verified:** the image of `main` at `dd3e799`
      on the board (its `.text` has other bytes and its `.rodata` is 27,616 bytes longer: the
      spec); the nine stories of `ways_back` on the board.
    - Open for the owner: **the campaign of the bench and the seat** (the two units above do
      not read the seat: a hold of this window and the campaign cannot share the board); #184,
      which needs 95 minutes of a board free of the campaign; #191 and `tools/gate.sh` (D1); the
      offers that need the owner's word: #148, #170, #180, #173, #167; #149; #82; #157 and
      #158; what is on #144 as not done; #54 (seven stories wait for a card); the findings of
      the Hermes session: #198 to #201.
    - Other sessions on this repository: the Hermes session `w16:p48` (#172 in course, #202 a
      draft; two lanes on the second host, `sig` from 02:27Z and `qr2` from 03:03Z), the triage
      lane (three merges), a recovery session, `mission-hw` (`w16:p3X`), and the lane of the
      gate tests, paused. Queues of this coordinator: none on the board; two jobs in the queue
      of the second host. Memory: 6.3 GB available. Disk: 88 GB free.
    - **Next.** Read the two jobs; the record of the two holds is in `SEATS.md` and on #184; no
      lane is started; the close-out at the end of the window, with the dispositions.
- 2026-12-11T04:40Z, checkpoint 7 (21 hours 45 minutes in), the last before the close-out.
  Elapsed 21 hours 45 minutes; **`main` at `532af14`** (checkpoint 6, #204, merged at 04:04Z:
  twenty-seven merges by the coordinator's wakes since the open); the board unchanged: the
  image of `dd3e799` (`14a9c386…`), up, the place free, no whole run on it; the campaign of
  the bench still running.
    - **The two heads are verified on the second host, independently of the gate** (the verify
      job of the Hermes session's rig; two jobs put in its queue by the coordinator at 03:55Z,
      all five steps each; the files under `~/specte-virt/evidence/` on `ai-legion-small`):

      | job | commit | ran | steps | stories of the three suites |
      |---|---|---|---|---|
      | `pr-184-head` | `62452ea`, the head of #184 | 03:55:14Z to 04:10:24Z | all rc 0 | 101: 96 pass, 5 skipped, 0 fail, 0 unjudged |
      | `main-dd3e799` | `dd3e799`, `main` before #204 (which changes documents only) | 04:10:24Z to 04:25:35Z | all rc 0 | 101: 96 pass, 5 skipped, 0 fail, 0 unjudged |

      So `main` at `dd3e799` has, off the board: the gates of its merges, the by-hand checks,
      and the three suites on the loopback of the second host. What it has not is the run of
      its image on the board.
    - #191 and `tools/gate.sh` (D1): the body of #191 records that the owner's word was given
      at about 19:10Z on 2026-12-10, to the Hermes session `w16:p2H`. The coordinator did not
      see that word; the gates of #187, #178 and #204 passed with the gate as #191 left it.
    - New since checkpoint 6: #205 (the loopback of the second host hung on two jobs of
      `f623f70`; the cause is not found); the collision on the board is recorded on #50 and on
      Amperstrand/conwrt-bench#171.
    - **One decision more for the owner: #184.** Merge it on the evidence of the loopback (its
      gate, the by-hand checks, its twelve journeys, the three suites on the second host), or
      wait for the 95 minutes of a board free of the campaign. The coordinator held it, by its
      rule that a change to the firmware lands after its image has run on the board.
    - Lanes: none in course under the coordinator; the tree of the invariants lane is kept
      until #184 lands. Queues of this coordinator: empty. The close-out, with the
      dispositions of the trees, is on #50 and on #56.
