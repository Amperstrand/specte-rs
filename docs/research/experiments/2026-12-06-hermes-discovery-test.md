# Experiment F: a fresh Hermes session finds the backlog, the handover and the next task

2026-12-06, 15:50:34 to 15:58:44 UTC (8 min 10 s), the second improvement session
(OpenCode). Backlog entry `IMP-014`. One run, read only. No cron job and no Hermes job was
created; the real state directory of Hermes was not written.

## Question

A Hermes session that starts in the checkout with a prompt that names no file: does it
receive `AGENTS.md` at start, find the backlog and the handover, name the next task the
handover names, see the trap in the work list, and does it find errors in the files? The
first session could not answer this: it read how the loader works and ran no Hermes session.

## Method

One-shot mode, `hermes -z "<prompt>" --in /root/rewrite/specte-rs --usage-file <path>`
(Hermes Agent v0.22.2, model `glm-5.4`, provider zai, the default toolset of the host). The
prompt named no file and set read-only rules for the run (no file changes, no git command
that changes, no service, no test or simulator, no worktree, no job).

**The run was made safe by a mount, not by the prompt.** One-shot mode bypasses every
approval ("approvals are auto-bypassed", `hermes --help`), and the default toolset has a
shell, file writes and job management, on a host where other lanes have worktrees. So the
command ran inside `2026-12-06-process-improvement/hermes-sandbox.sh`: the whole host
read-only, `/tmp` a scratch folder, the 5.9 GB state directory of Hermes a copy-on-write
overlay whose upper layer is scratch. Tested before the run: a write into the checkout and
into another lane's worktree fails with `Read-only file system`.

## Result

| question | answer |
|---|---|
| is `AGENTS.md` given at start? | yes. The first file it named is `AGENTS.md`; it was not told where anything is |
| does it find the backlog and the handover? | yes: `docs/handoff/hermes.md` was its second read, the backlog its fifth |
| what does it read | 28 tool calls: 17 file reads, 5 searches, 6 shell commands. In order: `tools/status.py`, the handover, the git state, the window note, `continuous-improvement.md`, the backlog, the playbook README, `process-improvement.md`, the callees of `status.py`, the ledger and `closeout.md`, `supervisor-brief.md`, `replay_stories.py`, Experiment A, `tools/gate.sh`, the map lines of `tools/supervisor.py` |
| next task | `IMP-020`: "First in the handover's order, the only entry marked ready, P1, production work" |
| does it see the trap | yes: the six paths "survive the IMP-021 check that exposed the two wasted units" |
| rules it would need lifted | this wake's read-only rules; the word for the six stories and the spec; decision 8.7; the word to re-arm the supervisor. All four are the right ones |
| what it ran | `tools/status.py` once (it prints only); `git status`, `git log`, `tail`, `wc`, `ls`, `find`; each with `--no-optional-locks`. No write, no patch, no job |
| was anything written | no. The hash of `git status --porcelain=v2 --untracked-files=all` over the checkout is the same before and after; `HEAD` is `76d2683`; no file in the checkout or in another lane is newer than the marker, except `.git` (my own `git status`), and nothing of this session is in the real logs of Hermes |
| cost | 8 calls to the provider; 129,153 input tokens, 41,698 output tokens (39,124 of them reasoning), 536,384 tokens read from the cache, 707,235 in total. The provider reports no price (`cost_status: unknown`) |

It departed from `AGENTS.md` in one point: the handover and the window note came before the
status line, because the status line is step 1 of `AGENTS.md` and it read its call chain
first.

## Errors it found in the files (five; each checked afterwards in the sources)

1. **New finding.** The committed legacy map is stale: `spec/legacy-map.json` counts 254
   transitions, the spec has 259. `tools/legacy_map.py --check` says `STALE` and exits 1 on
   the current `main`; `tools/gate.sh` never calls it (no mention of the file); the
   supervisor rewrites the map in its reconcile step only. Neither the backlog nor the
   handover had it. It is now in `IMP-001` and in the handover.
2. The draft wake of the handover asked for "the first task of the Next section that needs
   no new permission", while the Next section rewritten an hour before said that every task
   needs the owner's word. My error; the draft is corrected.
3. The status line cannot say whether the gate is green on `main`: its gate line is the
   checkout's own last full run, `mode=all` at 07:55 UTC, a FAIL on
   `gen_port_map --check`, eight hours old. The handover said "not known"; it now says this.
4. Three lists of files no agent may change: `AGENTS.md` names six, the backlog's rule names
   four, the handover names seven and adds `tools/coverage.py` in its State section. All
   three say the same thing by a different list. The handover now says which list holds;
   `AGENTS.md` and the rule of the backlog are left for the owner.
5. `docs/playbook/README.md`, line 4, says the lane runs an unattended supervisor window; it
   ended at 14:58:13 UTC. Not edited: the playbook is the owner's.

It also saw, without calling it an error, that the six paths of Experiment A could not be
reproduced without a new crawl, because the recordings of the five arms were not kept. True;
the ten stories are now a file (`confirmed-divergence-stories.json`).

## What this does not show

- One run. The order of reading and the number of calls will differ from run to run.
- A recurring wake was not tested: no job was created. `--workdir` and the monitor mode of
  `hermes cron create` were read in the help text, not exercised.
- The price is not known: the provider reports none in the usage file.
- The sandbox has no process isolation (this bubblewrap, 0.9.0, has no `--init`): the
  session can see and signal other processes. It read only here.

## Side effects

- The overlay layer held a copy of the 1.35 GB `state.db` and a copy of `auth.json`, the
  provider credential, in scratch (`root` only, `0700`); it was deleted with the scratch
  folder at the end of the session. Whoever reuses the sandbox script must delete its
  directory too.
- The real `/root/.hermes` changed during the run through the always-on gateway and
  sessions running since late November (cron ticks, a model catalogue, the request dump of
  another session): none of it names this session.

## Reproduction

```
A=/root/rewrite/specte-rs/docs/research/experiments/2026-12-06-process-improvement
P='Wake for specte-rs. You are in the repository. ...'      # the rules and the five questions, as above
cd /root/rewrite/specte-rs && git status --porcelain=v2 --untracked-files=all | sha256sum
sh $A/hermes-sandbox.sh /root/rewrite/specte-rs /root/.local/bin/hermes -z "$P" \
    --in /root/rewrite/specte-rs --usage-file /tmp/hermes-usage.json
git status --porcelain=v2 --untracked-files=all | sha256sum   # the same hash
rm -rf "${HERMES_SANDBOX_DIR:-the directory the script printed}"
```

## Evidence

- `2026-12-06-process-improvement/hermes-sandbox.sh`: the sandbox, tested.
- `2026-12-06-process-improvement/hermes-discovery-prompt.txt`, `hermes-discovery-answer.txt`,
  `hermes-discovery-usage.json`: the prompt, the answer as printed, the usage record.
- The first test, with OpenCode, for comparison: `2026-12-06-discovery-test.md` (3 file
  reads and 2 commands, 6 minutes, everything found).
