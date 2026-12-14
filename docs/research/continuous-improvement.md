# Continuous improvement of specte-rs

Written 2026-12-06 by the first improvement session, on the owner's mission to make the
migration system improve itself. "Verified" below means read in the tree or run that day;
everything else says what it is. The numbers of that day are in
`experiments/2026-12-06-baseline.md`; the work items are in `experiment-backlog.json`.

## 1. The two loops

```
production loop (exists: tools/supervisor.py, docs/windows/)
  pick a unit (divergence:<id> from the work list, widget:<id>)
      -> worktree on agent/<unit>, opencode run with docs/prompts/supervisor-brief.md
      -> tools/gate.sh in the worktree (spec, loopback, legacy_sim, port map)
      -> green: rebase, validate, fast-forward push to main
      -> after a divergence unit: regenerate the recorded stories (reconcile)

improvement loop (this document)
  observe: ledger, tools/status.py, the experiment scripts
      -> one backlog entry: hypothesis, evidence with file and line, baseline metric
      -> one bounded experiment in an isolated copy (git archive, never a lane's tree)
      -> result file under docs/research/experiments/ (question, method, result, limits)
      -> backlog entry updated; a negative result stays recorded
      -> a rule that must change is a proposal, tested in an infrastructure worktree
      -> the owner decides; the change lands through the normal gate
      -> re-measure against the baseline
```

The production loop builds the firmware. The improvement loop changes how the production
loop is judged, fed and measured. It does not run units of its own until the owner allows a
unit kind for it (section 8); until then a session like this one runs its experiments.

## 2. Where things live

| what | where | who writes it |
|---|---|---|
| generated status (gate, coverage, work list, port map) | `tools/status.py` output | the lane |
| supervisor ledger and close-out | `build/supervisor/ledger.jsonl`, `closeout.md` (not committed) | the supervisor |
| runbook and wake protocol of the open window | `docs/windows/` | the lane |
| rules of an implementation unit | `docs/prompts/supervisor-brief.md`, `port-one-story.md` | the owner and the lane |
| research notes, each ending with "Steal these five" | `docs/research/*.md` | research sessions |
| improvement backlog (machine-readable) | `docs/research/experiment-backlog.json` | improvement sessions |
| improvement model and protocol | this file | improvement sessions |
| experiment scripts and dated results | `docs/research/experiments/` | improvement sessions |
| task text of an improvement unit | `docs/prompts/process-improvement.md` | the owner and the lane |
| handover for the next overseeing session | `docs/handoff/hermes.md` | improvement sessions |
| entry points for every agent session | `AGENTS.md` (repository root) | the owner |
| owner's playbook: parts, decisions D01-D17 | `docs/playbook/` | the playbook lane |

## 3. What was verified about the gates

The mission named nine things to check. Each was checked against the tree of `2e0ddf8`.

| question | what the code does | state |
|---|---|---|
| exit status or summary text | `tools/gate.sh` judges each Robot suite by the last summary line of its log; the validator and cargo steps are greps over `build/gate.log` | verified, IMP-001 |
| expected test count | none: a suite with fewer tests passes | verified, IMP-001 |
| cargo step | passes on `test result: ok. 1 passed` anywhere in the log; `cargo test -p specte-model` prints three result lines, so a failing test binary beside a passing one would not fail the gate | verified by running it |
| provenance and freshness of gate artifacts | `port/map.json` proves a row by "the last gate run"; while the port map was stale the file recorded the time of that run as unknown (09:36 CET), after the next green unit it names the run; the gate log of a green unit is deleted with its worktree, and the main checkout keeps showing its own last full gate (08:55 CET, FAIL) while units pass elsewhere | verified, IMP-001 |
| full gate on the commit that lands | the full gate runs in the worktree; after the rebase onto `main` only `validate_spec` and `cargo test` run | verified, IMP-001 |
| new stories entering without the full differential run | the reconcile step regenerates the recorded stories and pushes them with no gate and no `validate_spec`; the nightly edge stories run on the spec model and on the loopback in the supervisor's gate only | verified, IMP-001 |
| fixture-backed responses | `xpub`, `fingerprint`, `listwallets`, `getlabel` answer from tables or constants; a message signature is 87 times the letter A; a signed PSBT is a placeholder or the copied legacy vector | verified, IMP-002 |
| structural snapshots without the renderer | the snapshot the suites check is built from the model (`rust/sim/src/main.rs:62-69`; the crate is deleted since, D16); `SPECTER_RENDER=0` runs the suites without a window | verified, IMP-002 |
| assertion semantics across executors | the three Robot targets share `check_expectation`; the Rust story test differs: `message` is a substring there and an exact match in Python, `buttons_exact` does not exist in Rust, `response_psbt_sigs_like` compares exactly in Rust and skips on the placeholder in Robot | verified, IMP-016 |
| discovery evidence preserved | `build/crawl/legacy_sim/` is the only copy and is not committed | verified, IMP-011 |
| story identifiers stable | recorded ids are positions in a list; a longer crawl renumbers them | verified, IMP-011 |

## 4. Findings of 2026-12-06

Each finding is one backlog entry; the entry holds the evidence.

1. **Half of the seeded defects survive all 99 stories** (IMP-008). Cancel wiping the device,
   a Confirm button without function, removed guards and a removed wipe threshold are alive.
   The recorded stories assert text along forward paths; the security behaviour rests on one
   hand-written story each.
2. **The two models disagree where no story looks** (IMP-016). The Rust model warns about a
   foreign wallet key for one derivation path only; the Python model warns for every other
   path. Three malformed host requests are accepted by both.
3. **Nothing answers with a computed value yet** (IMP-002, IMP-007). The transaction screen
   shows an unfilled placeholder where legacy shows inputs and fee. The wallet crate that
   could change this exists outside `main`.
4. **The gate can pass with a failing part** (IMP-001): three ways listed in section 3.
5. **Red is mostly not the work** (IMP-015). Of 36 red ledger rows 32 are one infrastructure
   fault and its retries; one unit passed the gate and was lost to a rebase conflict.
6. **Cost is not recorded** (IMP-017). The ledger has durations and outcomes, no tokens, no
   cause, no model.
7. **How Hermes gets context** (IMP-014): verified from its source. It loads one project
   context: `.hermes.md`, else the `AGENTS.md` chain from the git root to the working
   directory, else `CLAUDE.md`; and when a tool call touches a directory, the `AGENTS.md` of
   that directory is appended to the tool result. No scheduled Hermes job exists for
   specte-rs, and its memory file is at its size cap, so the entry point is `AGENTS.md` and
   a handover file, not memory and not a new job.

## 5. Running an improvement session

The task text is `docs/prompts/process-improvement.md`. In short:

1. Read `AGENTS.md`, `docs/handoff/hermes.md`, the status and the one backlog entry.
2. Re-measure the entry's baseline with the command the entry names.
3. Run the experiment in a plain copy of one commit (`git archive`), or, when the experiment
   changes a tool, in a separate infrastructure worktree. Never in a lane's tree.
4. Write `docs/research/experiments/<date>-<name>.md`: question, method, result, what it
   says, limits, how to reproduce.
5. Update the backlog entry: status, measured numbers, artifacts. The file must stay valid
   JSON.
6. A change to `tools/gate.sh`, `tools/supervisor.py`, `tools/status.py` or the harness is
   written as a tested proposal and left for the owner's word.
7. Rewrite the State and Next sections of `docs/handoff/hermes.md`. End with the six
   headings.
8. Run a discovery test once (`experiments/2026-12-06-discovery-test.md`): one fresh
   session, a prompt that names no path. It must find the backlog and the handover; what it
   finds wrong in your files is part of your result. The first run found four errors in ten
   minutes.

## 6. A Hermes wake and the improvement loop

The wake protocol of the open window stays as it is (ledger and close-out, status, git
state, then act). Two steps are added after it:

- Read `docs/handoff/hermes.md`. Its Next section names one production task and one
  improvement task, each with its backlog entry.
- When the owner has allowed it, start the improvement task with
  `docs/prompts/process-improvement.md`. Until then: run nothing that changes a rule, and
  leave the backlog and the handover as they are unless a measurement changed.

Nothing here is a scheduled job. If the owner wants a recurring improvement wake, the
draft prompt is in `docs/handoff/hermes.md`; creating the job is the owner's action.

## 7. Measuring whether the machinery improves

Compare `experiments/<date>-baseline.md` files written the same way. The numbers and where
each comes from:

| measure | source | state |
|---|---|---|
| simulator-testable transitions fired by the stories | `tools/coverage.py --json` | available |
| states seen, host commands exercised | same | available |
| rendered templates, rows by port-map status | `tools/status.py` | available |
| legacy UX items by status | `spec/legacy-map.json` | available |
| seeded defects alive | `experiments/seeded_defects.py` | available from 2026-12-06 |
| host commands answered with a computed value | count in the models | manual today |
| model-versus-model divergences on generated requests | none yet | IMP-016 |
| units landed per hour, agent seconds per landed unit | ledger `duration_s`, `ts` | available |
| red rows by cause | ledger `note` | manual today, IMP-015 |
| first-run green rate | ledger `attempt` | available |
| tokens per unit | none | IMP-017 |

A rate made of test counts, commits or lines of code alone is not a measure: the stories
that matter are the ones that kill defects.

## 8. Proposed unit kinds (proposal, not built)

Today a unit is `divergence:<id>` or `widget:<id>`. Proposed additions, each with its own
entry rule and its own integration rule, none of them scheduled yet:

| kind | unit of work | judged by |
|---|---|---|
| `functional:<command>` | one host command or screen variable answered by computed Rust, with stories that send inputs the tables do not hold | the three executors plus the crate's vectors |
| `test-quality:<defect-class>` | stories that kill the alive defects of one class | the seeded-defect script |
| `discovery:<source>` | a longer or semantic crawl, promoted through the existing story pipeline | the validator and the legacy simulator |
| `visualization:<view>` | one generated view, built from artifacts only | a reviewer and a re-render check |
| `process-improvement:<IMP-id>` | one backlog entry and its result file | the entry's success criteria |

An agent never changes the files that judge it; that rule does not change with the kinds.

## 9. What exists already, and what this adds

| mission topic | existing work | what is new here |
|---|---|---|
| legacy firmware as the oracle; traces to stories | `docs/framework.md`, `tools/crawl_legacy.py`, `spec/stories/recorded*.json` | the gaps in the recorded stories (IMP-003, IMP-004, IMP-011) |
| failing input persistence, mutated passing sequences, record and compare with a seed | `docs/research/differential-mbt-tooling.md` | the measurement that none of it catches the alive defects yet |
| goldens from the legacy build only; a ledger with reasons | `docs/research/legacy-mirror-method.md`, `docs/research/screenshot-golden-ui.md`, `docs/parity.md` | unchanged; the owner's D16 covers a legacy defect |
| transitions only with evidence; film strip per divergence | `docs/research/statechart-spec-codegen.md`, `docs/visual-ab.md`, `tools/ab_report.py` | the atlas as one view of all artifacts (IMP-005) |
| cheap models behind mechanical gates | `docs/research/cheap-model-rewrites.md`, `tools/rewrite-harness/` | the missing step from generated to integrated (IMP-006), cost per module (IMP-012, IMP-017) |
| wallet vectors and an independent oracle | `docs/research/wallet-test-vectors.md`, playbook Part 09 | the slice behind the simulator's protocol (IMP-007) |
| reuse of prior libraries; one core, several skins | playbook decisions D13 to D15 | nothing new; hardware stays owner-gated (IMP-013) |
| an agent's rules | `docs/prompts/supervisor-brief.md`, `docs/windows/` | `AGENTS.md`, the handover, the improvement task text |

## 10. Decisions for the owner

1. Commit `AGENTS.md`, `docs/handoff/`, `docs/research/continuous-improvement.md`,
   `experiment-backlog.json` and `experiments/`, or move them. Untracked, they are seen only
   by sessions that start in this checkout.
2. Allow the first rule changes of IMP-001 (expected test counts, cargo exit status, gate
   after rebase, validate before the reconcile push) in an infrastructure worktree.
3. Allow stories for the alive defects and the malformed requests (IMP-008, IMP-016); the
   story files belong to the lane.
4. Say whether the wallet crate may be integrated behind the simulator (IMP-007).
5. Say whether an improvement unit kind and a recurring wake are wanted (section 8, section
   6). Nothing is scheduled until then.
