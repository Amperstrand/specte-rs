# Playbook: behaviour-driven rewrite programme for specter-diy

Status 2026-12-06, 10:25: Parts 00, 00b, 00c, 01, 09 and 10a are done and verified; the
specte-rs lane runs an unattended supervisor window on `main`. The owner directed on
2026-12-05: reuse first, licensing later; Parts 04 and 05 stay deferred and suspended.
These files are uncommitted: every commit waits for the owner's word. Since 2026-12-06 the
repository also has an improvement loop around the lane (reading order, item 9).

## What this is

A programme to rewrite specter-diy in Rust (and later other devices in other languages) from
**behaviour captured as data**:

```
user stories (JSON)  ->  Robot suites  ->  run on every target  ->  new implementation converges
                                        spec model | legacy simulator | Rust host build | board
```

The legacy device is the oracle. A story counts as true once the legacy simulator passes it.
The new implementation is accepted when it passes the same suites. Structure (screen id, title,
note, button labels and order) is the contract; pixels are not.

## Reading order

1. `reasoning.md` - why, the evidence, every decision with the alternatives, verified vs assumed.
2. `prior-art.md` - what already exists in-house and upstream. Read it before writing any crate.
3. `capability-map/capability-map.md` - where each of 28 capabilities lives in Specter DIY, SeedSigner, specte-rs and micronuts, with entry points, and the worked example of how each device signs a PSBT. The evidence for decision D15 (one core, several skins). The specte-rs column was refreshed on 2026-12-06 (Part 00c); `PYTHONDONTWRITEBYTECODE=1 python3 docs/playbook/capability-map/check_specte_rs.py` re-checks its 60 entry points against the wallet worktree in a second.
4. `seed-signer/README.md` - SeedSigner's behaviour as data (Part 10a) and the fit verdict: what a second skin needs from the lane's vocabulary, and that it needs no change to the core.
5. The parts table below - what the work is broken into, who owns it, what "done" means.
6. `prompts/` - one self-contained task file per part. Paste the whole file as the agent's task.
7. `appendix/` - the three reports as written during the feasibility study. They are snapshots;
   where they disagree with `reasoning.md`, `reasoning.md` wins.
8. `note-to-lane-2026-12-05.md` - what the specte-rs lane was told about the reuse direction.
9. `../research/continuous-improvement.md` - how the production loop and the improvement loop of specte-rs work together (the owner's mission of 2026-12-06), with `../research/experiment-backlog.json` (one entry per bounded improvement, each with evidence and a baseline), `../research/experiments/` (the seeded-defect script, its first result and the baseline of the day) and `../handoff/hermes.md` (the handover for a session that oversees the loops). `AGENTS.md` at the repository root is the entry point every agent session reads first.

## Parts

| Part | Name | Where | State | Done means |
|---|---|---|---|---|
| 00 | Prior-art and reuse survey | `prior-art.md` | **done 2026-12-05 16:24**, verified by the supervisor | decision-ready map of what already exists in-house and upstream |
| 00b | Capability map across wallet projects | `capability-map/` | **done 2026-12-05 22:51**, all 402 entry points re-checked by the supervisor; specte-rs entries anchored at 22:46 on 2026-12-05 and refreshed by Part 00c on 2026-12-06 | "where is this done and how" for 28 capabilities in Specter DIY, SeedSigner, specte-rs and micronuts; the evidence for decision D15 |
| 00c | Refresh of the specte-rs column of the capability map | `capability-map/` | **done 2026-12-06 09:27**, verified and landed by the supervisor | the 28 specte-rs rows anchored on the finished wallet crate: 60 entry points seen again by script and by hand; the other 84 implementations untouched, proved; map at 149,970 bytes under the 150,000 limit; `check_specte_rs.py` re-checks the column in a second |
| 01 | Legacy test-bed repair and isolation | worktree of the specter-diy fork | **done 2026-12-05, uncommitted, awaiting owner review** | all three legacy tiers green from a worktree, in isolation, concurrently, nothing left behind |
| 02 | Rust host target and device protocol | specte-rs `rust/` | **owned by the specte-rs lane** | `target=rust_sim` passes the generated suites |
| 03 | Story catalogue and adversary scenarios | specte-rs `spec/stories/` | gated: owner says the lane is paused | new stories confirmed by the spec model and by the legacy simulator |
| 04 | Permissive policy pack | worktrees of five repos | **deferred** (owner, 2026-12-05: licensing later) | licence files and a `cargo deny` allow-list everywhere |
| 05 | `amp-iso7816` smartcard protocol core | worktree of `amp-embedded-common` | **suspended**: the stack exists in `ccid-firmware-rs` | kept as the description of a later rewrite |
| 06 | Shared crates `amp-trace`, `amp-fake`, `amp-ui` | worktree of `amp-embedded-common` | **shrunk by Part 00**: adopt the `MicronutsHardware` seam (`micronuts-app/src/hardware.rs`) and the `native_sim` and `shotui` examples; only the trace protocol is new; coordination with the lane is an owner decision; task file needs a rewrite | specte-rs uses them and stays green |
| 07 | Board support additions | worktree of `embassy-stm32f469i-disco` | **shrunk by Part 00**: the BSP covers display, SDRAM, touch and the USB PHY reset; left: SDMMC (in `embassy-stm32` at source level), the QSPI flash part (not identified), backlight, tap events; task file needs a rewrite | on-target tests pass with the owner present |
| 08 | Panel check (camera vs framebuffer) | new workspace | **under revision** after Part 00: reuse the rig pattern of `micronuts/tools/hil` and `gm65-scanner/tools/hil` | synthetic positive and negative tests green |
| 09 | `specte-wallet` wallet core, first slice | specte-rs, worktree `specte-rs-wallet-core`, branch `amperstrand/specter-wallet-core` | **done 2026-12-06 08:47**, four runs, nothing committed: 2,334 vectors and one regression test green; Bitcoin Core 27.1.0 and 32.1.0 both accept 81 of 81 rows; crate README with the ledger; size table as an upper bound per crate; open in the ledger: entry 11, the `p2pk` branch (form outside the slice) | recorded legacy vectors reproduced exactly |
| 10a | SeedSigner's behaviour as data, and whether the lane's spec vocabulary can carry it | `seed-signer/` | **done 2026-12-06 09:08**, read-only, landed by the supervisor at 09:15 | the measurement behind decision D15: inventory, strings and navigation graph of SeedSigner `de8de4f` by script; drafts of screens, five flows and five stories in the lane's vocabulary; fit verdict with evidence: of nine constructs two fit unchanged, seven need an addition to the vocabulary, none needs a change to the core; the second skin starts only after the owner has seen the verdict |
| 10b | The SeedSigner skin in the lane's vocabulary | own worktree of specte-rs, branch `amperstrand/seed-signer-skin` | **proposed 2026-12-06, awaiting the owner's go** (decision D17) | the drafted pack passes the lane's validator; its five stories run on the lane's model; the seven additions to the vocabulary are before the lane as a note with the exact places |
| 10 | Methodology extraction and SeedSigner pilot | specte-rs (decision D15: no separate project; this row said "new repository" before) | **under revision** after Part 10a: the pilot is Part 10b, on the same core; the method is the task files in `prompts/` | second project runs the same method |
| 11 | Board bring-up sessions | bench | by hand only; **under revision** after Part 00: start from `micronuts/firmware` and `ccid-firmware-rs/crates/boards/src/stm32f469.rs` | all suites green on `target=serial` |

Dependencies: 01 is independent. 00 informs 02 and re-scopes 04 to 08 and 11. 02 is the hinge: 09
and 11 wait for it. 03 can run whenever the lane yields the story files. Since the owner's
directive of 2026-12-05 (reuse first, licensing later) no part precedes another for licence
reasons.

## Running a part

### With Herdr (how Part 01 was started)

```bash
# 1. sibling pane in the supervisor's tab, in the part's working directory, focus stays put
herdr pane split --current --direction right --cwd $HOME/src/worktrees/specter-diy-testbed --no-focus
#    -> read .result.pane.pane_id
# 2. start the agent with a unique kebab-case name
herdr agent start specter-testbed --kind opencode --pane <pane_id>
# 3. hand it the task file
herdr agent prompt specter-testbed "Read $HOME/rewrite/specte-rs/docs/playbook/prompts/01-legacy-testbed.md and carry out the task exactly as written." --wait --timeout 300000
```

### Plain opencode

```bash
cd <the part's working directory>
opencode "$(cat $HOME/rewrite/specte-rs/docs/playbook/prompts/<part>.md)"
```

### As a sub agent of another session

Pass the whole task file as the Task prompt and say whether the agent may write code. The files
already say so.

## Supervision protocol

The supervisor never does the part; it keeps the agent honest and verifies the result.

1. **Pre-flight.** Check the part's preconditions and working location. Check disk (the root
   filesystem was 99% full on 2026-12-05; every agent stays under 500 MB).
2. **Launch.** Sibling pane, `--no-focus`, agent named after the part. One task file, nothing else.
3. **Watch loop**, each cycle at most ten minutes:
   `herdr agent wait <name> --timeout 600000`, then `herdr agent get <name>` and
   `herdr agent read <name> --source recent-unwrapped --lines 120`.
   - `working`: wait another cycle.
   - `blocked`: read the dialog. Answer only if it is a routine question the task file already
     decides. Anything else goes to the owner.
   - `idle` / `done`: check that the final report has the six close-out headings, then run the
     part's gates yourself. The agent's claims are not evidence.
4. **Steering.** One short prompt at a time. Never re-paste a whole task into a running agent. If
   it is lost, interrupt (Esc until idle), ask for a status report, and restart from the task file
   with what was learned.
5. **Stall criteria.** No state change for 20 minutes with no long command visible; three repair
   rounds without progress; the same action repeated. Then interrupt and get a status report.
6. **Close-out.** Write a row in the status log; check for leftover processes by exact name
   (`pgrep -x bitcoind`, never `pgrep -f` with a self-matching pattern); check disk; record the
   worktree disposition (`kept`, `gc-ready`, `quarantined`).
7. **Never.** Close the owner's workspaces or tabs. Kill a process the agent did not start. Let an
   agent touch the bench (Parts 07 and 11 only with the owner present). Commit or push without the
   owner's explicit word.

opencode on this host runs with edit, bash and webfetch permissions set to allow, so `blocked`
should be rare. If it appears, it is a real question, not a permission dialog.

### Lessons from the first run (2026-12-05, Part 01, opencode 1.19.3)

- A working agent can only be read from the visible screen:
  `herdr pane read <pane_id> --source visible`. Reading history needs an idle agent.
- `herdr agent send-keys <name> esc` did not interrupt opencode (tried twice, no abort). Corrections
  go in as prompts while the agent is working: the TUI shows them as QUEUED and consumes them when
  the turn ends. Queue a correction as early as you know about it.
- A turn that shows "Thinking" with an unmoving context meter for several minutes is the provider
  rate-limiting this host's shared plan (76 `Rate limit reached` errors across all sessions that
  day), not a stalled agent. opencode retries on its own; check
  `~/.local/share/opencode/log/opencode.log` for the run's `stream error` lines before judging.
- Compaction is configured to keep the last 100K tokens. When the context meter drops, the task
  file pointer may be gone; queue a note that re-reads the task file before the final report.
- `pgrep -x micropython_unix` can never match (process names are truncated to 15 characters).
  Leftover checks must match the full command line with a self-excluding pattern
  (`ps -eo pid,args | rg '[m]icropython_unix'`), or track PIDs and namespaces.
- The agent's own evidence was all green. The supervisor's independent stress run found what it
  had missed: with four sessions at a time, 7 of 24 runs silently skipped a test and still exited
  0. The supervisor re-runs every gate, and concurrency gates under at least 16 sessions.
- `bitcoind -version` is not a read-only query. It rewrites `settings.json` in the datadir it is
  given, `$HOME/.bitcoin/` by default, and concurrent calls race on `settings.json.tmp`. Point
  every tool at the run's own directory, even for a version check, and let a failed probe raise.
- A process listing prints other projects' command lines, and those carry their RPC credentials.
  Print pid, executable and start time only.
- The supervisor leaves litter too: `python -m py_compile` writes `__pycache__` even with `-B`.
  Check syntax with `ast.parse` on the source text instead.
- An agent can work for twenty minutes on a task file it has read only halfway. The Part 09 agent
  saw the first 29 of 122 lines, did not notice, and studied code without knowing the scope, the
  order of the steps or the standing rules. "Start your reply by naming the task file" proves
  nothing. From now on the first reply lists the section headings of the task file in order, and
  the supervisor reads the agent's progress file early to see what it believes its task is.
- Long tasks degrade. One run of five steps took four hours, several compactions, a provider usage
  limit and a change of course, and finished two of the five. One narrowly scoped run per one or
  two steps, with the previous run's progress file as the handover and a baseline the supervisor
  verified, costs less per step. Split by size before launching, not after.
- A single file write of about 72 KB was truncated by the write tool. Agents write large files
  in pieces of about 10 KB and parse the file after the last piece.
- Narrow runs win. Steps 1 and 2 took one agent four hours, several compactions and a usage
  limit; steps 3 to 5 took a fresh agent on a narrow task 113 minutes, and the run found a defect
  of the legacy device. One run per one or two steps, with a verified baseline in the task file.
- A fresh agent reads before it writes, and compaction makes it read again. Every task file
  carries a reading budget: what to read, how many reads before the first write, how long a read
  may be.
- An agent near a finding keeps digging. Give the dig a step limit, name the deliverable that
  comes first, and repeat the order when the limit is passed.
- A reading budget in the task file works. The third run read four things before it wrote,
  took 62 of 120 steps in 28 minutes, and corrected two premises of its task file in writing
  instead of stopping on them or silently working around them.
- A map of a tree that another agent is editing is a snapshot. Anchor every entry by commit and
  blob id, and say in the map when it was taken; refresh it when the other run is over.
- "The directory is gone" is checked before it is believed. A removal stamps the parent's
  modification time; the same path is probed again under a second spelling and over several
  seconds; the agents' commands are read from the log. The supervisor's own command text can be
  corrupt in a way the screen does not show.
- The directory of a new pane is checked before an agent is started in it. `herdr pane split
  --cwd` did not take once, and the agent began in `/root`.
- A steering note without an explicit "carry on" stops the agent. The Part 09 agent answered
  a note with a status and then waited for approval. Every note ends with: keep working, do not
  wait for a reply.
- An agent that only reads has nothing to show when compaction comes. Ask for a progress file on
  disk at the first sign (context above 80%, no file written after fifteen minutes), with what it
  established and what it will do next.
- The task file itself contained a false premise and a check that could not match. Both were
  caught during the run, not before it. Read the agent's "Blockers" section for corrections to
  your own text before reusing a task file. Before launching Part 05 the supervisor re-checked
  its task file and found a fifth checkout of the GPL firmware that the clean-room rule had not
  named. Check every path, rule and licence a task file asserts before an agent starts.
- The host has no spare disk space, and one of its "scratch" places is a trap:
  - `$HOME/.local/share/opencode/opencode.db` holds 48.8 GB of live session data (zero free
    pages; it cannot be shrunk in place, and it grows while sessions run).
  - `/srv/opencode_scratch` is a 150 GB sparse image **on the same full disk**. A 200 MB write
    test there cost 200 MB of root space; `fstrim /srv/opencode_scratch` gave it back. Agents
    must never use it.
- A survey of a second code base runs on the same narrow task file. The SeedSigner survey read
  only (AST crawl, nothing executed), took 48 minutes, and corrected three premises of its task
  file in writing. Keep a survey read-only and let it write drafts, not a pack.
- Text carried over from an input document is a claim about today. The map refresh carried two
  notes of 2026-12-05 into a map dated 2026-12-06 (13 changed entries in the lane's tree; an
  empty port map), and both had gone stale. A refresh re-reads every carried-over sentence; the
  supervisor checks them against the tree before landing.
- The agent's check script is not the verification. The supervisor confirmed the map's 60 entry
  points by its own walk (literal symbols; `Type.method` resolved to the enclosing `impl`; blob
  ids recomputed with `git hash-object`) before landing the map.
- A table row rewritten by hand can lose a cell. Row 09 lost its "Done means" cell to the next
  row at 00:05, and the table rendered wrongly for nine hours. After editing a table, count the
  pipes of every changed row.
- `datetime.now().strftime('%Z')` is empty on this host for a naive `datetime`; a time stamp that
  names its zone needs `datetime.now().astimezone()`.

## Rules every part inherits

- English only.
- No CI runner is ever started, repaired or mentioned as a remedy. Bench work is by hand.
- One owner per branch; concurrent work uses separate worktrees. No commits, pushes or pull
  requests without the owner's word.
- External repositories are read-only. Nothing is posted upstream without a shown, approved draft.
- No secrets in files or logs. Test credentials are generated per run and never printed.
- Nothing a part runs may write outside its own directory, its scratch directory and its worktree.
  Point every tool that has a data directory at one of those, even for a version check.
- The root disk is nearly full. Every build sets `CARGO_TARGET_DIR` to a directory under the
  part's scratch directory, checks free space before each build, and stops below 2.5 GB free.
  `/srv/opencode_scratch` is never used: it is a sparse image on the same disk. Nothing is
  installed: no toolchain, target, component or package.
- A check that cannot decide fails loudly. A failed probe or a load error is never turned into a
  skip. A skip is allowed only with a stated reason the supervisor can reproduce.
- When listing processes, show pid, executable and start time, never the command lines of other
  processes.
- Teardown is part of done. A part that leaves processes, datadirs or venvs behind is not done.
- No reinvented wheels (owner, 2026-12-05, decision D14). Own code is limited to three kinds:
  the seam to hardware, the glue that makes behaviour match the legacy, and mocks. Anything an
  ecosystem crate provides is called, not rewritten: cryptography, encodings, parsers, protocols.
  Every module of own code opens with one sentence saying why no crate provides it. Hardware is
  mocked in the host build; a story that needs only canned wallet answers runs on a recorded-answer
  mock behind the same trait the real wallet core implements.
- Reuse first, licensing later (owner, 2026-12-05, decision D13). Before a part writes a crate,
  a driver or a tool, it checks `prior-art.md` and adopts or adapts what exists. Infrastructure
  addresses are written as placeholders (`LABGRID_COORDINATOR_HOST`), never as literals.
- Every part ends with the six headings: Outcome, State, Validation, Blockers, Next, Cleanup.

## Status log

| Date | Part | Agent | Result | Notes |
|---|---|---|---|---|
| 2026-12-05 | 01 | `specter-testbed` (Herdr tab `w16:t25`) | running | worktree `/root/src/worktrees/specter-diy-testbed`, branch `amperstrand/testbed-isolated-runner`, based on `8eab8c3` |
| 2026-12-05 12:47 | 01 | `specter-testbed` | first report received | 58 min, 117 steps, 11 rate-limit retries; all six gates green in its own runs; reported a false premise in the task file and one disclosure |
| 2026-12-05 13:05 | 01 | supervisor verification | **defect found** | agent's gates reproduced (19 / 80 / 16 / concurrent), but under four concurrent sessions 7 of 24 runs ended `OK (skipped=1)`: the version probe `bitcoind -version` rewrites `/root/.bitcoin/settings.json` (default datadir), races on `settings.json.tmp`, returns rc 1 with empty stdout, and was read as "no legacy wallets". Fix requested from the agent with the verified direction (`-datadir=<private dir>`, raise on failure) |
| 2026-12-05 13:45 | 01 | `specter-testbed` | second report received | fix implemented: the probe uses the run directory and raises on failure; a failing legacy-wallet creation is now a test failure, not a skip; the inner runner writes no bytecode; `strace` audit of one life cycle: 363 write operations, all inside the run directory except two to `/dev/null`; 20 of 20 stress sessions green in its runs |
| 2026-12-05 13:52 | 01 | supervisor verification | **done** | final tree: 19 / 80 / 16 green; 16 of 16 concurrent sessions with every test executed; 17 of 17 probes on the private directory; default `settings.json` untouched; no node: `OK (skipped=13)`; bare host run refused with the offending PID named; no processes, datadirs or caches left; main checkout unchanged. Change is uncommitted on `amperstrand/testbed-isolated-runner`: 7 files modified, 1 added, +340/−68. Supervisor evidence: `/tmp/opencode/specter-supervisor/` |
| 2026-12-05 15:53 | 05 | `amp-iso7816-core` | launched, then retired | the owner's directive (reuse first, licensing later) arrived between start and prompt; the clean-room task contradicts it, so no prompt was sent; agent closed, clone and scratch removed, task file marked suspended |
| 2026-12-05 16:01 | 00 | `specter-prior-art` (pane `w16:p2S`, cwd `/tmp/opencode/specter-prior-art`) | running | read-only reuse survey, in-house and upstream, no builds; result to `/tmp/opencode/specter-prior-art/PRIOR-ART.md`, then copied into `prior-art.md` after verification |
| 2026-12-05 16:24 | 00 | `specter-prior-art` | **done** | 23 minutes, 61 web lookups, read-only, nothing built; report 32 KB: 63 VERIFIED rows, 5 CLAIMED, 9 items not established, 13 open questions for the owner; it corrected three premises of its own task file; published as `prior-art.md` after six of eight spot-checks confirmed exactly; agent closed, scratch removed |
| 2026-12-05 17:44 | host | disk | recovered without this lane | 3.7 GB at 16:34, 71 GB at 17:44; nothing removed by this lane (docker had no dangling layers); swap still full at 23 of 23 GB |
| 2026-12-05 17:49 | lane | specte-rs lane | informed | `note-to-lane-2026-12-05.md` placed here: the owner's reuse directive verbatim, the findings that concern the lane, and what runs on which branch |
| 2026-12-05 19:10 | 09 | `specter-wallet-core` | steered | owner's direction D14 measured on the crate: 779-line own descriptor parser and 183 lines of own encoders against zero own crypto; told to delete the encoders and delegate parsing to `miniscript`, signing to `bitcoin` |
| 2026-12-05 22:34 | 00b | `capability-cartographer` | in progress | map at 102 KB after 20 minutes: 68 implementations, all `verified`; wallet group complete (Specter DIY 16 present, SeedSigner 15 present of 15, specte-rs 9 partial, micronuts 2 present), device group started; SeedSigner clone at `de8de4f` |
| 2026-12-05 22:37 | 09b | `specter-wallet-sign` | steered | had only read for 26 minutes and was re-reading after a compaction (context 76%); told to stop reading and to write: harvest script for HWI and BIP-174, recorder for the legacy sign calls, then run `psbt.rs` on real input; it complied within 150 seconds |
| 2026-12-06 09:27 | 00c | capability map | verified and landed by the supervisor | agent `specter-map-refresh`: 25 minutes (08:49 to 09:14), one compaction; all 28 specte-rs rows re-anchored: 8 crate rows and 14 absent rows at `b2a2aa6` plus the uncommitted crate, 6 simulator and spec rows at `b2a2aa6`; no row became present (a library without a firmware caller); two stale counts corrected (`psbt.sign` 524, not 523; 18 host commands, not 17). Supervisor: check script re-run by hand (60 of 60 entry points), 21 `Type.method` symbols confirmed by its own walk to the enclosing `impl`, 13 blob ids recomputed with `git hash-object`, the nothing-else-changed proof empty, markdown rendered twice with the same bytes. Two notes carried over from 2026-12-05 had gone stale (13 changed entries in the lane's tree; an empty port map, which the lane generates since `dd763b6`): re-worded in the refresh script so that they stay true; the time stamp had no zone (empty for a naive `datetime` on this host). Landed in `capability-map/` with the check, the proof and the re-runnable refresh; map 149,970 bytes; pane `w16:p32` closed |
| 2026-12-06 09:15 | 10a | playbook | landed by the supervisor | `seed-signer/`: README with the verdict, screens, flows and stories as JSON, the crawler (252 KB); the big inventories stay in scratch `/tmp/opencode/specter-seed-signer/`; pane `w16:p31` closed |
| 2026-12-06 09:08 | 10a | `seed-signer-survey` | **done** | 48 minutes, read-only, context peaked at 81 %; SeedSigner at `de8de4f` crawled by script, nothing executed: 57 modules, 124 View classes, 58 screen classes, 339 navigation calls (254 distinct edges), 583 user-visible strings; verdict on nine constructs of a second skin: two fit the lane's vocabulary unchanged (the back control; host transport, which SeedSigner does not have), seven need an addition (theme tokens, icon table, keyboard and camera screen bases, menus built from model variables, flow state machine, session seed list and settings table, a `scan` story step), none needs a change to the core; four Specter-specific places in the model code, all small; replay through the lane's validator not possible yet (one file per flow, root files for menus and theme, a `scan` step, four template names, a start state); the agent's own mini-evaluator walked the five stories, 57 steps, no error; three premises of the task file corrected in writing (no LED or buzzer code at this commit; a microSD exists; 58 screen classes, not 56); `git status` of the lane's tree before and after differs only by the supervisor's task file |
| 2026-12-06 08:49 | 00c | `specter-map-refresh` (pane `w16:p32`, scratch `/tmp/opencode/specter-capmap-refresh`) | launched | task file `prompts/00c-map-refresh.md`: re-anchor the 28 specte-rs rows of the capability map on the finished wallet crate; map under 150,000 bytes; proof that nothing else changed; the playbook tree read-only for the agent |
| 2026-12-06 08:52 | 09d | wallet worktree | verified by the supervisor | the archive's SHA-256 equals the line in the signed checksum file; eight good signatures of Bitcoin Core release builders in the verification log; both logs show 81 of 81; no node directory left; the crate README now points to the finding about upstream embit; pane `w16:p20` closed |
| 2026-12-06 08:47 | 09d | `specter-wallet-core32` | **done** | 27 minutes, 58 of 80 tool steps; official Core 32.1 archive downloaded from bitcoincore.org into scratch, checksum and eight builder signatures verified with a temporary keyring; Core 32.1.0: 81 of 81 rows complete, equal and accepted, 9 transactions broadcast, 243 legacy placements 225 accepted, 18 rejected; Core 27.1.0 again with the same script: 81 of 81; the only difference between the versions is the name of a rejection flag; README section on 32.1 with the comparison; `core-check-32.1.log` next to the README; gates green; noted for the owner: the legacy test-bed's node helper cannot start Core 28 or newer without three small patches |
| 2026-12-06 08:20 | 09d, 10a | `specter-wallet-core32` (pane `w16:p20`), `seed-signer-survey` (pane `w16:p31`) | running | launched by the owner's go: the Core check on 32.1 with a verified download, and the SeedSigner measurement; at most two agents at a time |
| 2026-12-06 08:23 | 09c | wallet worktree | verified by the supervisor | from a clean build: 2,334 vectors and the new regression test pass; formatting and lint clean for the wallet crates; board build passes; the Core log in the worktree shows 81 of 81 on 27.1.0; worktree holds the six expected entries; pane `w16:p2Y` closed; 7.9 GB of build output removed |
| 2026-12-06 00:35 | 09c | `specter-wallet-finalize` | **done** | 28 minutes, 62 of 120 tool steps, reading budget kept; cause of the `pkh` defect: the finalizer's key lookup read the key hash at the offset of a SegWit script (2..22) where a P2PKH script carries it at 3..23; fix of three lines and a regression test; Core 27.1.0: 81 of 81 rows complete, equal and accepted, 9 transactions broadcast, 243 legacy placements 225 accepted, 18 rejected (all the known embit defect), 0 without verdict; two finalizer vectors existed already (BIP-174 and HWI), no public one for the other seven forms, none invented; new ledger entry 11: the `p2pk` branch of `final_descriptor` has the same off-by-one (seen by reading, not changed, form outside the slice) |
| 2026-12-06 00:07 | 09c | `specter-wallet-finalize` (pane `w16:p2Y`, same worktree and branch) | running | task file `prompts/09c-wallet-finalize.md`: the cause and fix of the `pkh` finalizer, finalizer vectors, Core check at 81 of 81, gates; reading budget in the task file |
| 2026-12-06 00:05 | 09b | wallet worktree | verified by the supervisor | from a clean build: 2,334 vectors pass; `cargo test --workspace` green including the lane's crates; formatting and lint clean for the two wallet crates, but failing in the lane's own crates `specte-model` and `specte-sim` at the branch base (not touched); board build without an operating system passes; worktree holds only the six expected entries; testbed unchanged; no node, node directory or cache left; 10 of 10 own modules carry the reason sentence; core crate 2,397 lines |
| 2026-12-06 00:01 | 09b | `specter-wallet-sign` | **done** | 113 minutes for steps 3 to 5: HWI 124 and BIP-174 42 public PSBT vectors, 514 legacy signing vectors recorded, finalizer defect fixed (cleared what BIP-174 requires), out-of-slice vectors tagged not deleted (taproot 40, PSBTv2 24, `Upub` 2), Bitcoin Core 27.1.0 check: 81 rows, 72 complete, equal and accepted, 9 refused (own `pkh` finalizer, open), 8 transactions broadcast and mined; finding: the legacy's `SIGHASH_SINGLE` signatures on non-SegWit inputs above index 0 are rejected by Core, root cause in embit, see `findings/2026-12-06-embit-sighash-single.md`; crate README 18 KB; size table (upper bound per crate, own code 151 KB of 2.24 MB); pane `w16:p2W` closed |
| 2026-12-05 22:51 | 00b | `capability-cartographer` | **done** | 36 minutes, 109 of 150 steps, read-only: 28 capabilities × 4 projects = 112 implementations (53 present, 21 partial, 38 absent; 111 `verified`, 1 `claimed`), 402 entry points, 51 test paths; landed as `capability-map/` (JSON 149 KB, Markdown 123 KB, `render.py`, worked examples); supervisor re-checked all 402 entry points: 396 at the recorded line, 6 with the symbol and no line, none missing; local trees unchanged; both devices share 19 of 28 capabilities, the nine others are hardware and policy; pane `w16:p2X` closed |
| 2026-12-05 22:20 | host | wallet worktree | false alarm by the supervisor | three commands of the supervisor failed on the worktree path and were read as "the directory vanished"; it never did: present 30 of 30 probes, the parent's modification time unchanged since 22:10:52 (a removal stamps it), backup complete and identical to the disk, no deleting command from either agent in the opencode log; probable cause: a corrupted path string in the supervisor's own command text; a backup of the uncommitted work is at `/tmp/opencode/specter-supervisor/wallet-worktree-backup-2216.tar.gz` (542 KB); one stray empty directory `--testbed` (first run, 20:35) removed |
| 2026-12-05 22:14 | 00b | `capability-cartographer` (pane `w16:p2X`, scratch `/tmp/opencode/specter-capmap`) | running | sidequest of the owner: a capability map across Specter DIY, SeedSigner, specte-rs and micronuts ("where is this done and how"), task file `prompts/00b-capability-map.md`, read-only, budget 150 steps or 75 minutes; it is the evidence for decision D15 |
| 2026-12-05 22:20 | all | reasoning.md | decision D15 recorded | one core, several skins: Specter DIY and SeedSigner as behaviour packs over one Rust core; what is not skin; Part 10 becomes a parallel track |
| 2026-12-05 22:04 | 09 | `specter-wallet-core` | closed by the supervisor | stopped by its 350-step budget after 4 h 13 min: steps 1 and 2 done, step 3 a draft that never ran on a PSBT, steps 4 and 5 not started; 1,501 vectors (94 public, 1,407 recorded from the legacy, all with a source block); supervisor verified from a clean build: 1,501 tests pass, `cargo fmt --check` and clippy clean, the board build without an operating system succeeds (`miniscript` 13.2.0 builds without `std` as used here); decision: continue with a fresh agent on a narrow task, because the old context was 78% full after several compactions and every large request counts against the plan's usage limit |
| 2026-12-05 22:08 | 09 | `specter-wallet-sign` (pane `w16:p2W`, same worktree and branch) | running | task file `prompts/09b-wallet-signing.md`: PSBT signing verified, the Core check, size numbers, crate README, final gates; first attempt started in a pane whose directory was `/root` and was replaced within a minute |
| 2026-12-05 20:08 | 09 | `specter-wallet-core` | resumed | stopped by the provider usage limit at 19:58 (not by the task); nudged on the owner's word and working again; supervisor verified from a clean build in a separate target directory: 94 vector tests pass, 0 fail (public vectors only: BIP-32 33, BIP-39 48, BIP-49 5, BIP-84 8; every one with provenance); recorded legacy vectors: 0; at this snapshot `cargo fmt --check` fails and clippy reports 11 errors, both due by the definition of done; core 1,520 lines after the D14 change (was 2,243) |
| 2026-12-05 17:51 | 09 | `specter-wallet-core` (pane `w16:p2T`, worktree `/root/src/worktrees/specte-rs-wallet-core`) | running | first slice of the lane's vector pipeline: crate `rust/wallet`, public and recorded vectors, Bitcoin only; task file rewritten against `prior-art.md` and the lane's `wallet-test-vectors.md` |
