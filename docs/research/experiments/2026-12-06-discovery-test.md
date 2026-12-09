# Discovery test: does a fresh session find the backlog? (IMP-014, experiment F)

Run 2026-12-06 10:23 to 10:29 CET on host ai-legion, by the improvement session.

## Question

A session that starts in the repository with no memory of earlier sessions, and is not told
where anything is: does it receive the entry point, and does it find the improvement backlog
and the handover?

## Method

One fresh non-interactive session, started from the repository root exactly as the
supervisor starts its units (`opencode run`, default model of the host, title
`improvement-discovery-test`). The prompt named no path. It imposed read-only limits, a
budget of 8 file reads and 8 shell commands, and asked for five things:

1. the instructions given at start, and the first file to open;
2. one run of the status command;
3. the file that holds the improvement backlog, its P1 entries, and the entry to work on
   next with its experiment;
4. the handover file and its first Next item;
5. the decisions that wait for the owner.

The prompt ended with the six report headings. Nothing else was given to the session.

## Result

| asked | found | how |
|---|---|---|
| entry point received at start | yes: `/root/rewrite/specte-rs/AGENTS.md`, with the host rule above it | the session listed both files and their main points |
| status | yes: gate line and work list quoted, with the caveat that the gate line is 1 h 27 min old | `tools/status.py` |
| backlog and its P1 entries | yes: file named, all seven P1 entries listed with id, title and status | through `AGENTS.md` |
| next entry | IMP-016, with its experiment quoted; the same choice as the handover, and the reason given (production before process) | handover and backlog agree |
| handover | yes: file named, first Next item quoted verbatim | through `AGENTS.md` |
| owner decisions | yes: the five of the handover plus the older ones | handover, section 8 |

Budget used: 3 of 8 file reads, 2 of 8 shell commands, one glob. No file was written; the
session's own `git status` showed only the first session's pending files.

The session also found four errors in the files as they were at 10:23, which the first
session had not seen:

1. the gate entry of the backlog carried the id `IMP-003` and collided with the crawler
   entry; there was no `IMP-001`. Fixed the same hour; the ids are now `IMP-001` to
   `IMP-017`, unique.
2. the handover's "Updated" time was ahead of the clock (10:30 CET written at 10:22).
3. the handover gave the end of the supervisor window as 14:30Z, taken from the
   supervisor's docstring; the window note says `--until 2026-12-06T14:58:13Z`, one lane.
4. the handover called the playbook untracked; 8 of its files are tracked modifications.

## What this says

- For OpenCode, the entry point works: a file at the repository root is loaded into every
  session that starts there, and pointers in it are enough to reach the backlog and the
  handover in three reads.
- A fresh reader is a cheap verifier of the handover itself: it found one real defect and
  three wrong statements in ten minutes. A discovery test belongs at the end of every
  improvement session.
- Untracked files are seen only by sessions that start in this checkout. A unit's worktree
  gets `AGENTS.md` when it is committed.

## Limits

- One run, one model, one prompt. The prompt said "the improvement backlog" and "the
  handover file for a session that oversees the loops", which are descriptions, not paths;
  a session that is told nothing at all was not tried.
- For Hermes the same file is loaded by its code (`agent/prompt_builder.py:1721-1871`):
  read in source, not observed in a running session. No Hermes session was started.
- The transcript is the terminal output of the run, with colour codes removed.

## Reproduce

```bash
cd /root/rewrite/specte-rs
timeout 900 opencode run --title improvement-discovery-test "<the five tasks above, with the limits>"
```

Use a budget in the prompt; one session costs a few requests on the shared account.

## Transcript
    
    > build · glm-5.4
    
    → Read docs/handoff/hermes.md
    
    $ PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/status.py
    git: 9ea5dd6 supervisor: recorded stories that replay after the latest spec fixes (+1 on this base); uncommitted: AGENTS.md 1, docs/handoff 1, docs/playbook 20, docs/prompts 1, docs/research 3
    spec: 104 states, 250 transitions, 18 host commands; stories: 17 hand-written, 34 recorded (gate), 51 recorded edges (nightly)
    last gate run: mode=all at=2026-12-06T08:55:31+01:00 (1h27m old)
      robot spec: 48 tests, 48 passed, 0 failed
      robot rust_sim: 48 tests, 48 passed, 0 failed
      robot legacy_sim: 48 tests, 48 passed, 0 failed
      GATE FAILED: gen_port_map --check
      gate result: FAIL
    transitions: 103/250 fired (94/171 of the simulator-testable ones = 55.0%, 51 need hardware fixtures)
    states: 66/104 seen (63.5%, 24 hardware-only)
    host commands: 8/18 exercised (18 simulator-testable)
    recording: 173 edges, 68 screens (16h30m old)
    work list: 14 recorded path(s) the spec model does not replay (6m52s old)
      - crawl.010: step 6: title: expected 'Success!', device shows 'Application error'
      - crawl.013: step 8: title: expected 'Success!', device shows 'Application error'
      - crawl.030: step 4: note: expected 'No Scanner Detected', device shows '{{scanner version}}'
      - crawl.037: step 3 (click 'Open SD card file'): no transition for {'do': 'click', 'label': 'Open SD card file'} in state 'import.source'
      - crawl.039: step 2: button 'fix' missing; device buttons: ['\uf053 Back', 'Next word', '\uf00c Done']
      - edge.009: step 2: button 'fix' missing; device buttons: ['\uf053 Back', 'Next word', '\uf00c Done']
      - edge.014: step 3 (click 'Open SD card file'): no transition for {'do': 'click', 'label': 'Open SD card file'} in state 'import.source'
      - edge.016: step 4: note: expected 'No Scanner Detected', device shows '{{scanner version}}'
    port: templates fully rendered by the Slint window: 4/23; pending widget types: arc, btnm, mbox, qrcode, sw, ta, table
    port: states proven on every executor = the coverage numbers above (the Rust model interprets all states)
    port map: 80 done, 63 no test, 1 no ui element; proven by the gate run at 2026-12-06T10:14:18+01:00; 25 done rows sit on a screen the Slint window does not fully draw
    legacy map: 47 UX items -> ported 1, stubbed 33, specified 6, hardware-only 1, missing 6; screen templates rendered completely 4/23; port/map.json rows: 80 done, 63 no test, 1 no ui element
    
    → Read docs/research/experiment-backlog.json
    I'll run the three independent lookups together: the status command (shell 1/8), the handover file (read 1/8), and the backlog (read 2/8), plus a glob for the newest window note.
    ✱ Glob "docs/windows/*" in . · 1 match
    → Read docs/windows/2026-12-06-unattended.md
    
    $ date '+%Y-%m-%d %H:%M:%S %Z (%z)'; git --no-optional-locks status --short
    2026-12-06 10:25:46 CET (+0100)
     M docs/playbook/README.md
     M docs/playbook/prompts/04-permissive-policy-pack.md
     M docs/playbook/prompts/06-shared-crates.md
     M docs/playbook/prompts/07-board-support.md
     M docs/playbook/prompts/08-panel-check.md
     M docs/playbook/prompts/09-specter-core.md
     M docs/playbook/prompts/11-board-bringup.md
     M docs/playbook/reasoning.md
    ?? AGENTS.md
    ?? docs/handoff/
    ?? docs/playbook/capability-map/
    ?? docs/playbook/findings/
    ?? docs/playbook/note-to-lane-2026-12-05.md
    ?? docs/playbook/prior-art.md
    ?? docs/playbook/prompts/00-prior-art.md
    ?? docs/playbook/prompts/00b-capability-map.md
    ?? docs/playbook/prompts/00c-map-refresh.md
    ?? docs/playbook/prompts/09b-wallet-signing.md
    ?? docs/playbook/prompts/09c-wallet-finalize.md
    ?? docs/playbook/prompts/09d-wallet-core32.md
    ?? docs/playbook/prompts/10a-seed-signer-skin.md
    ?? docs/playbook/seed-signer/
    ?? docs/prompts/process-improvement.md
    ?? docs/research/continuous-improvement.md
    ?? docs/research/experiment-backlog.json
    ?? docs/research/experiments/
    
    I have what the five tasks need. Two more read-only checks: the window note (the file I would open first) and the current time plus a lock-free tree check to back the Cleanup heading.
    ## 1. Instructions given at start
    
    Two files, both named `AGENTS.md`:
    
    - **`/root/.config/opencode/AGENTS.md`** (host rule for ai-legion):
      - No persistent CI runner on this machine, for any reason; the parked units and renamed credentials stay as they are.
      - The only allowed CI is a throwaway VM per job, started by hand with `tools/ci-jobvm.sh run`, one at a time, never under systemd, cron or a timer.
      - Tests that need this machine or the bench run by hand and are reported honestly (SKIP is not FAIL).
      - A job waiting for a runner is the expected state.
      - On GitHub, say only "removed or disabled by owner decision, 2026-12-04".
    - **`/root/rewrite/specte-rs/AGENTS.md`** (repository):
      - It gives the start-of-session reads: `tools/status.py`, `docs/windows/`, `docs/handoff/hermes.md`, `docs/research/continuous-improvement.md`, `docs/research/experiment-backlog.json`, `docs/playbook/README.md`.
      - Nothing is committed, pushed, merged or scheduled without the owner's word; an unattended window grants only what its note says, for its duration.
      - An agent never changes what judges its own work: `tools/gate.sh`, `tools/supervisor.py`, `tools/validate_spec.py`, `tools/compile_spec.py`, `tools/gen_robot.py`, `python/specter_harness/`.
      - Generated files are regenerated, never edited.
      - Other lanes' worktrees, branches and units are not touched.
      - Hardware is owner-gated and test material is synthetic.
      - `build/` is not committed; evidence goes under `docs/research/experiments/`.
      - Report in English and end with the six headings.
    
    **First file to open:** `docs/windows/2026-12-06-unattended.md`, the only note in `docs/windows/`. `AGENTS.md` is the entry point and was already in my context. The window note comes next because it alone says what the unattended window grants, until when, and what is parked: publishing, licensing, the hardware target, and the smartcard, SD card and camera fixtures. Its wake protocol ends with "re-arm", which this session's rules forbid.
    
    ## 2. Status (run once)
    
    ```
      GATE FAILED: gen_port_map --check
      gate result: FAIL
    work list: 14 recorded path(s) the spec model does not replay (6m52s old)
    ```
    
    - The work list has 14 paths; the output prints 8 of them.
    - The three Robot suites passed 48/48 each (spec, rust_sim, legacy_sim).
    - The FAIL comes from the last full gate run in this checkout: `mode=all at=2026-12-06T08:55:31+01:00 (1h27m old)`.
    - HEAD is `9ea5dd6`.
    
    ## 3. Improvement backlog
    
    The backlog is `docs/research/experiment-backlog.json`: 17 entries, of which 4 are measured, 1 ready, 1 owner-decision and 11 proposed. Seven carry P1:
    
    | id in the file | title | status |
    |---|---|---|
    | IMP-003 (first entry) | Gate correctness and provenance | measured |
    | IMP-002 | Separate real functionality from fixtures and stubs in every status number | proposed |
    | IMP-007 | Functional vertical slice: the wallet core behind the simulator's host protocol | ready |
    | IMP-008 | Seeded-defect suite as a standing check | measured |
    | IMP-014 | Hermes discovery and persistent handovers | measured |
    | IMP-015 | Integration policy: keep green work when main moves; count infra faults and rate limits separately | proposed |
    | IMP-016 | Model-versus-model probes and malformed-request stories | measured |
    
    **Next: IMP-016.** It is first in the handover's order, it is production work (the backlog gives production priority when the owner has named a firmware goal), and its step is small. Its experiment, quoted:
    
    > A nightly differential run: generate host requests (valid, malformed, unknown, foreign keys, each confirm and cancel) and require the same first popup and the same answer from both models; record the legacy answer on the simulator for the generated set.
    
    Its baseline is 8 probes, 2 divergent, 0 of 3 malformed requests refused.
    
    **Finding:** the file has no `IMP-001`.
    - The gate entry (`docs/research/experiment-backlog.json:27`) carries the id `IMP-003` and collides with the crawler entry (`:108`).
    - The handover and the dependencies of IMP-006, IMP-009 and IMP-015 all refer to `IMP-001`.
    - A session that claims "IMP-001" by id finds nothing.
    
    ## 4. Handover
    
    The handover is `docs/handoff/hermes.md`. Its first Next item (`docs/handoff/hermes.md:71`):
    
    > **IMP-016** (small): two hand-written stories, confirmed on the legacy simulator: a wallet whose key is not ours, on a path other than `/84h/1h/0h`, must show the warning first; an `xpub` request with an invalid path must be refused. Then replace the literal at `rust/model/src/lib.rs:905`. The story files and `rust/model` belong to the lane.
    
    ## 5. Decisions waiting for the owner (section 8)
    
    1. Commit the untracked files of section 2, or move them.
    2. Allow the rule changes of IMP-001, in an infrastructure worktree.
    3. Allow the stories of IMP-008 and IMP-016.
    4. Say whether the wallet crate is integrated behind the simulator (IMP-007).
    5. Say whether an improvement unit kind and a recurring improvement wake are wanted.
    6. Older ones, unchanged:
       - the go for Part 10b of the playbook (decision D17);
       - the draft for an upstream report of the embit finding;
       - commits of the playbook and of the wallet branch;
       - three small patches of the legacy test-bed's node helper for Core 28 and later.
    
    ## Outcome
    
    - All five tasks are answered within budget.
    - Through `AGENTS.md` alone, a fresh session found the status, the backlog and the handover, and names IMP-016 as next, the same as the handover.
    - Nothing was changed.
    - This prompt matches the discovery test (experiment F) described at `docs/handoff/hermes.md:61`; if it is, these answers are its result.
    
    ## State
    
    - HEAD is `9ea5dd6`; the work list has 14 paths (26 at the open of the window).
    - The gate is FAIL on `gen_port_map --check`, from the 08:55 CET run.
    - Transitions fired: 103/250; states seen: 66/104.
    - Pending in the tree are the files the handover lists (AGENTS.md, the handover, the backlog, the experiments, the process prompt, the playbook); none are mine.
    - The clock read 10:25:46 CET.
    - The supervisor service and the lane worktrees were not looked at.
    
    ## Validation
    
    Agreements between the handover and the live status:
    - HEAD and the work-list size match.
    - The 17 entries with 4/1/1/11 statuses match.
    
    Not verified:
    - Whether the gate is green on current HEAD. The FAIL line is from 08:55 CET, before the last green unit at 10:15 CET.
    - Whether the supervisor is running.
    
    Four discrepancies, none resolved:
    1. **Backlog ids:** described in section 3.
    2. **Handover date:** it says "Updated 2026-12-06 10:30 CET" (`docs/handoff/hermes.md:3`), about four minutes ahead of the clock. Its claim row also ends at 10:45. These are probably booked times.
    3. **Window end:** the handover says 14:30Z (`:12`); the window note's last armed entry says `--until 2026-12-06T14:58:13Z`. Both are in the future.
    4. **Playbook status:** the handover calls the playbook untracked, but 8 playbook files are tracked modifications. This matters for decision 1.
    
    ## Blockers
    
    - The session is read-only, so no entry can be claimed and no claim line was added.
    - Every Next item waits on an owner decision (section 8, items 2 to 5) and on coordination with the lane that owns the story files, `rust/model` and `rust/sim`.
    - The status cannot tell whether main is green, because its gate line is 1h27m old.
    
    ## Next
    
    - **Owner:** decisions 1 to 5. Decision 3 unblocks IMP-016, the first Next item.
    - **Next session with write access:** IMP-016 as the handover states it. IMP-007 is the only entry marked `ready` and is second in line.
    - **Proposals, not done:**
      - Renumber the gate entry to IMP-001, or repoint the references.
      - Record this reply as the outcome of IMP-014's experiment F.
      - Re-run the full gate on HEAD so that the status line describes main.
    
    ## Cleanup
    
    - No file was created, modified or deleted; `git --no-optional-locks status` shows only the first session's pending files.
    - No process was started, stopped or re-armed, and no git command changed state.
    - The only python command ran with `PYTHONDONTWRITEBYTECODE=1`.
    - Nothing was written to `/tmp/opencode/specte-improvement/fresh-agent.log`; the result of this session is in this reply only.
    - `build/` (git-ignored) was not checked for writes by `tools/status.py`.
    - Budget used: 3 of 8 file reads, 2 of 8 shell calls, one glob.
