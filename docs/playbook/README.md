# Playbook: behaviour-driven rewrite programme for specter-diy

Status 2026-12-05: programme defined; Part 01 (legacy test-bed) is the first supervised run.
These files are uncommitted on purpose: this repository has no commits yet and the first commit
belongs to the lane that is building specte-rs.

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
2. The parts table below - what the work is broken into, who owns it, what "done" means.
3. `prompts/` - one self-contained task file per part. Paste the whole file as the agent's task.
4. `appendix/` - the three reports as written during the feasibility study. They are snapshots;
   where they disagree with `reasoning.md`, `reasoning.md` wins.

## Parts

| Part | Name | Where | State | Done means |
|---|---|---|---|---|
| 01 | Legacy test-bed repair and isolation | worktree of the specter-diy fork | **done 2026-12-05, uncommitted, awaiting owner review** | all three legacy tiers green from a worktree, in isolation, concurrently, nothing left behind |
| 02 | Rust host target and device protocol | specte-rs `rust/` | **owned by the specte-rs lane** | `target=rust_sim` passes the generated suites |
| 03 | Story catalogue and adversary scenarios | specte-rs `spec/stories/` | gated: owner says the lane is paused | new stories confirmed by the spec model and by the legacy simulator |
| 04 | Permissive policy pack | worktrees of five repos | ready once the owner picks licences | licence files and a `cargo deny` allow-list everywhere |
| 05 | `amp-iso7816` smartcard protocol core | worktree of `amp-embedded-common` | ready | host tests and a no_std build; written clean-room |
| 06 | Shared crates `amp-trace`, `amp-fake`, `amp-ui` | worktree of `amp-embedded-common` | gated on Part 02 | specte-rs uses them and stays green |
| 07 | Board support additions | worktree of `embassy-stm32f469i-disco` | gated on a bench session | on-target tests pass with the owner present |
| 08 | Panel check (camera vs framebuffer) | new workspace | ready | synthetic positive and negative tests green |
| 09 | `specter-core` wallet logic and vectors | specte-rs `rust/` | gated on Part 02 | recorded legacy vectors reproduced exactly |
| 10 | Methodology extraction and SeedSigner pilot | new repository | ready, best after Part 06 | second project runs the same method |
| 11 | Board bring-up sessions | bench | by hand only | all suites green on `target=serial` |

Dependencies: 01 is independent. 02 is the hinge: 06, 09 and 11 wait for it. 04 should precede 05,
06 and 07 so new code is born permissive. 03 can run whenever the lane yields the story files.

## Running a part

### With Herdr (how Part 01 was started)

```bash
# 1. sibling pane in the supervisor's tab, in the part's working directory, focus stays put
herdr pane split --current --direction right --cwd /root/src/worktrees/specter-diy-testbed --no-focus
#    -> read .result.pane.pane_id
# 2. start the agent with a unique kebab-case name
herdr agent start specter-testbed --kind opencode --pane <pane_id>
# 3. hand it the task file
herdr agent prompt specter-testbed "Read /root/rewrite/specte-rs/docs/playbook/prompts/01-legacy-testbed.md and carry out the task exactly as written." --wait --timeout 300000
```

### Plain opencode

```bash
cd <the part's working directory>
opencode "$(cat /root/rewrite/specte-rs/docs/playbook/prompts/<part>.md)"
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
  given, `/root/.bitcoin/` by default, and concurrent calls race on `settings.json.tmp`. Point
  every tool at the run's own directory, even for a version check, and let a failed probe raise.
- A process listing prints other projects' command lines, and those carry their RPC credentials.
  Print pid, executable and start time only.
- The supervisor leaves litter too: `python -m py_compile` writes `__pycache__` even with `-B`.
  Check syntax with `ast.parse` on the source text instead.
- The task file itself contained a false premise and a check that could not match. Both were
  caught during the run, not before it. Read the agent's "Blockers" section for corrections to
  your own text before reusing a task file. Before launching Part 05 the supervisor re-checked
  its task file and found a fifth checkout of the GPL firmware that the clean-room rule had not
  named. Check every path, rule and licence a task file asserts before an agent starts.
- The host has no spare disk space, and one of its "scratch" places is a trap:
  - `/root/.local/share/opencode/opencode.db` holds 48.8 GB of live session data (zero free
    pages; it cannot be shrunk in place, and it grows while sessions run).
  - `/srv/opencode_scratch` is a 150 GB sparse image **on the same full disk**. A 200 MB write
    test there cost 200 MB of root space; `fstrim /srv/opencode_scratch` gave it back. Agents
    must never use it.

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
- Every part ends with the six headings: Outcome, State, Validation, Blockers, Next, Cleanup.

## Status log

| Date | Part | Agent | Result | Notes |
|---|---|---|---|---|
| 2026-12-05 | 01 | `specter-testbed` (Herdr tab `w16:t25`) | running | worktree `/root/src/worktrees/specter-diy-testbed`, branch `amperstrand/testbed-isolated-runner`, based on `8eab8c3` |
| 2026-12-05 12:47 | 01 | `specter-testbed` | first report received | 58 min, 117 steps, 11 rate-limit retries; all six gates green in its own runs; reported a false premise in the task file and one disclosure |
| 2026-12-05 13:05 | 01 | supervisor verification | **defect found** | agent's gates reproduced (19 / 80 / 16 / concurrent), but under four concurrent sessions 7 of 24 runs ended `OK (skipped=1)`: the version probe `bitcoind -version` rewrites `/root/.bitcoin/settings.json` (default datadir), races on `settings.json.tmp`, returns rc 1 with empty stdout, and was read as "no legacy wallets". Fix requested from the agent with the verified direction (`-datadir=<private dir>`, raise on failure) |
| 2026-12-05 13:45 | 01 | `specter-testbed` | second report received | fix implemented: the probe uses the run directory and raises on failure; a failing legacy-wallet creation is now a test failure, not a skip; the inner runner writes no bytecode; `strace` audit of one life cycle: 363 write operations, all inside the run directory except two to `/dev/null`; 20 of 20 stress sessions green in its runs |
| 2026-12-05 13:52 | 01 | supervisor verification | **done** | final tree: 19 / 80 / 16 green; 16 of 16 concurrent sessions with every test executed; 17 of 17 probes on the private directory; default `settings.json` untouched; no node: `OK (skipped=13)`; bare host run refused with the offending PID named; no processes, datadirs or caches left; main checkout unchanged. Change is uncommitted on `amperstrand/testbed-isolated-runner`: 7 files modified, 1 added, +340/−68. Supervisor evidence: `/tmp/opencode/specter-supervisor/` |
