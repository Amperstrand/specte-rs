# Roadmap: Specter-DIY test estate -> Robot Framework story suites

Date: 2026-12-05. Companion to `FEASIBILITY-REPORT.md`. Milestones are numbered `RF-n` so they
do not collide with the fork's Javacard program (`M0-M3`, issue #45), whose milestone gates they
plug into. All lane names, branches and skills below are **proposals**; nothing is created yet.

## 1. Target picture

```
  story catalogue (of record)                 agents (opencode lanes + harness backends)
          |                                              |
          v                                              v
  +-------------------------------------------------------------+
  | rewrite-harness, story mode:  mine -> generate -> gate -> repair -> land
  | gates: dryrun, robotidy, run, story-contract, coverage, mutation
  +-------------------------------------------------------------+
          | keyword vocabulary (one vocabulary, tier = library argument)
          v
  +------------+   +------------+   +------------+   +-----------------+
  | SpecterUnit|   | SpecterSim |   | SpecterHIL |   | SpecterDevtools |  (optional)
  | tier=unit  |   | tier=sim   |   | tier=device|   | tier=ui         |
  +------------+   +------------+   +------------+   +-----------------+
   native stubs     unix simulator   F469 + TestMode    LVGL tree/click/
   + embit          + bitcoind       over UART3,       screenshot
                    (disposable)     labgrid lease
```

Tiers and what they can verify are in the feasibility report, section 5.5.

## 2. Agents (opencode lanes and harness backends)

| Lane / agent | Type | Owns | Milestones |
|---|---|---|---|
| `specter-testbed` | opencode lane, `general` | Integration runner repair, isolated tier runner, headless flags | RF-1, RF-8 |
| harness lane (existing, Hermes) | existing owner of `/root/rewrite` | Harness fixes and the story mode (new prompts, gates, story unit of work) | RF-2, RF-6 |
| `specter-rf-keywords` | opencode lane, `general` | `SpecterUnit`, `SpecterSim`, `SpecterHIL` libraries, resources, fixtures | RF-3, RF-4, RF-7 |
| `rf-author` | harness backend, not a lane | Migration and generation calls. Cheap model first (`glm-5.3-flash` in `rw.toml`), escalation model for repairs (`glm-5.3`) | RF-3, RF-4, RF-6 |
| `rf-reviewer` | subagent, `general` | Independent review of landed units and generated suites: weak assertions, duplicates, tag hygiene | RF-3, RF-4, RF-6 |
| `specter-story-miner` | subagent, `explore` (read-only) | Derives story cards from docs, code, issues, `seedkeeper-test-plan.md` | RF-5 |
| `specter-story-curator` | opencode lane, `general` | Merges, de-duplicates, normalises cards; keeps the catalogue of record | RF-5, RF-6 |
| `specter-hil-seat` | opencode lane in an **owner session only** | Flash, run, restore, card swaps on the F469 seat | RF-7 |
| `specter-rf-release` | opencode lane, `general` | GitHub-hosted PR check, evidence packs per milestone | RF-8 |
| `specter-rs-mirror` | existing specte-rs research lane | Reuse of the black-box suites against the Rust target | RF-9 |
| owner | human | Approves ref, catalogue, bench time, upstream drafts (none planned) | all gates |

Rules that bind every lane: one owner per branch, separate worktrees for concurrent lanes,
descriptive kebab-case names, never close another lane's workspace, English only.

## 3. Skills (to author; convention `/root/.agents/skills/<name>/SKILL.md`, or project-local)

| Skill | Encodes | Author | Used by |
|---|---|---|---|
| `specter-test-tiers` | How to run each tier on this host: clean export, `python3 -B`, headless `micropython_unix`, network-namespace isolation for ports 8787/8789/5941, disposable `bitcoind` with a per-run random RPC password and `-deprecatedrpc=create_bdb` on Core <= 27, never the shared `18443` node, teardown | RF-1 | all lanes |
| `specter-rf-keywords` | Keyword vocabulary and style: behavioural verbs, settle-and-poll instead of sleeps, `Load Fixture` pattern, tags `story-ST-nnn` + `tier-*`, `robot:skip`/`robot:critical`, BDD pass-through resource, libdoc catalogue regeneration | RF-3 | RF-3, RF-4, RF-6, RF-7 |
| `specter-story-cards` | Card schema (id, narrative, acceptance criteria, observables per tier, preconditions, source refs), mining procedure, review checklist | RF-5 | RF-5, RF-6 |
| `specter-hil-seat` | Seat procedure distilled from `HARDWARE-RUNBOOK.md`: lease `f469-specter-film`, flash, restore `ccid-firmware-rs` even on failure, exit codes, manual card swaps, filming, forbidden actions | RF-7 | RF-7 |
| `herdr` (exists) | Lane control | - | owner |
| `customize-opencode` (exists) | Creating the agents and skills above | - | RF-0 |

Harness prompts are the harness's own "skills": today `system.md`, `migrate.md`, `repair.md`.
Story mode adds `story-mine.md` and `story-to-robot.md`.

## 4. Harnesses and infrastructure

| Piece | Status | Role | Milestone |
|---|---|---|---|
| rewrite-harness (`/root/rewrite`): CLI `init inventory run status repair keywords land gates show probe`; backends `opencode`, `copilot`, `openai`, `mock` | exists, live-edited by Hermes | LLM loop, ledger, gates | RF-2, RF-3, RF-4, RF-6 |
| `test/run_native_tests.py`, `test/run_tests.py` | exists, green | Source-side verdicts for parity | RF-0, RF-3 |
| `test/integration/run_tests.py` + `SimController`, `util/rpc.py` | exists, **loader bit-rotted** | Simulator lifecycle, host protocol, regtest | RF-1, RF-4 |
| Isolated tier runner (netns + disposable bitcoind + simulator) | prototype in `netns_run.sh` | Parallel-safe sim tier | RF-1 |
| `feature/hil`: `src/test_mode.py` (TestMode), `hil_runner.py`, `HardwareController`, `UARTChannel`, `HILEventStream`, `STLinkManager` | exists on the branch | Device tier transport | RF-7 |
| labgrid coordinator `LABGRID_COORDINATOR_HOST:20408`, place `f469-specter-film` (FILM seat), exporters `stm32f469-stlink/SerialPort`, `stm32f469-ccid/USBDevice`, `f469-specter-vcp/NetworkSerialPort` | live | Seat exclusivity, flash, screen filming | RF-7 |
| ci-tier-harness (pytest tiers dry/sim/vpcd/cardman/device) + PR #58 workflow | exists on branch | Javacard applet conformance; pattern for the PR check | RF-8 |
| cardbench `m2-pytest-suite` (`suite.py` stories, replay, vpcd), places `ref-cardman`, `stm32-ccid` | exists on branch | Smartcard client conformance (epic ST-9) | RF-7 |
| `maggo83/specter-devtools` control contract (simulator TCP 9876, F469 REPL + OpenOCD) | external, read-only | Widget-level UI assertions, `capture`, `explore` | optional UI depth, RF-9 |
| `Amperstrand/specter-playground` MockUI presets + `docs/MockUI/screens/*` catalogue | fork per the Javacard roadmap | UX spec extraction, scenario demos | RF-9 |
| Robot Framework 7.5.1, robotidy (or Robocop), `rebot` | via `uv`/venv | Execution, lint, merged reports | RF-2 onward |
| `RobotMCP/rf-mcp` | external, optional | Interactive authoring with a real RF runtime | optional |
| GitHub-hosted runners | allowed | PR check for dry/sim tiers only | RF-8 |

## 5. Milestones

### RF-0 - Baseline and decisions
- **Goal:** one agreed starting point.
- **Deliverables:** pinned ref ("all tests" = fork HEAD 115, upstream master 162, or a fork
  branch); location of the RF workspace (recommended: a branch in the fork with its own worktree,
  because the libraries wrap `test/integration/util`); the four harness gaps handed to the harness
  lane; baseline numbers reproduced from a clean export by a second lane.
- **Agents:** owner, one `general` lane. **Skills:** none. **Harnesses:** existing unit runners.
- **Exit:** baseline 80 + 19 + 16 reproduced independently; decisions written down.
- **Estimate:** half a day to a day.

### RF-1 - Test-bed repair
- **Goal:** the integration tier runs reliably and in isolation.
- **Deliverables:** fixed suite loader; in-repo isolated runner (netns, disposable bitcoind,
  random RPC password, headless SDL); skip rule for Core >= 28; optional port override in the
  f469-disco unix port; skill `specter-test-tiers`.
- **Agents:** `specter-testbed`. **Harnesses:** integration runner, `bitcoind`, `micropython_unix`.
- **Exit:** 16/16 from a clean clone with no use of host ports or the shared node; two concurrent
  runs do not interfere; teardown verified.
- **Depends on:** RF-0. **Estimate:** 1-2 days.

### RF-2 - Harness readiness for conversion
- **Goal:** the harness can process specter unit files unattended.
- **Deliverables:** `robotframework` in the harness environment; robotidy gate reads stdout (or
  moves to Robocop); fixture/context carry; template-aware contract or `allow_extra_tests` rule;
  regenerate `keywords/robot_builtin.txt`; mock-backend end-to-end test with the POC library.
- **Agents:** harness lane (Hermes). **Harnesses:** rewrite-harness and its pytest suite.
- **Exit:** harness tests green; `poc/test_compat.robot` passes dryrun, contract, robotidy (with
  actionable text) and run.
- **Depends on:** RF-0. **Estimate:** 1-2 days. Runs in parallel with RF-1 and RF-5.

### RF-3 - Unit conversion
- **Goal:** the behavioural unit estate lives in Robot with proven parity.
- **Deliverables:** `SpecterUnit` library and bootstrap; about 86 behavioural tests ported 1:1;
  2 file-I/O tests; 14 vector loops as Robot templates; 6 source-structure tests stay in Python
  (recorded); skill `specter-rf-keywords`.
- **Agents:** `specter-rf-keywords`, `rf-author` (harness), `rf-reviewer`.
- **Harnesses:** rewrite-harness `inventory run repair land` with gates dryrun + contract + run;
  native and MicroPython runners as source-side verdicts.
- **Exit:** every in-scope unit landed with all gates green; parity report (verdicts equal on both
  sides); no untagged test; originals kept until the report is signed off.
- **Depends on:** RF-2. **Estimate:** 2-4 days.

### RF-4 - Simulator keyword library and integration port
- **Goal:** a real `tier=sim` vocabulary, proven on the existing integration tests.
- **Deliverables:** `SpecterSim` (boot, unlock, host command, fund, QR and SD injection, expect
  screen, reboot, settle-and-poll); the 16 integration tests as Robot with provisional story tags;
  parallel workers through the isolated runner.
- **Agents:** `specter-rf-keywords`, `rf-author`, `rf-reviewer`.
- **Harnesses:** rewrite-harness run gate on the sim tier, isolated runner, disposable bitcoind.
- **Exit:** 16/16 as Robot in under 60 s; two workers in parallel; per-test runtime recorded
  (measured baseline: about 2.3 s per integration test).
- **Depends on:** RF-1. **Estimate:** 3-5 days.

### RF-5 - Story catalogue of record
- **Goal:** an approved, versioned list of user stories.
- **Deliverables:** the 113 candidate stories verified against code and docs; each card with
  narrative, at least 3 testable acceptance criteria, observables per tier, source refs; mapping
  of existing Python and Robot tests to story ids; skill `specter-story-cards`.
- **Agents:** `specter-story-miner` (read-only), `specter-story-curator`, owner approval.
- **Harnesses:** none beyond an opencode session (`gh` for issues; `zread` does not index these repos).
- **Exit:** owner sign-off on every card; no card without a tier where it is observable.
- **Depends on:** RF-0. **Estimate:** 3-5 days plus owner review time. Parallel with RF-1 to RF-4.

### RF-6 - Story mode and generation (simulator tier)
- **Goal:** every simulator-observable story covered by an extensive, gated Robot suite.
- **Deliverables:** harness story mode (card as unit of work, prompts `story-mine.md` and
  `story-to-robot.md`, gates `story-contract`, coverage, mutation, duplicate detection); generated
  suites tagged `story-ST-nnn` + `tier-sim`; per-story coverage report from `output.xml`/`rebot`.
- **Agents:** harness lane, `rf-author`, `rf-reviewer`, `specter-story-curator`.
- **Harnesses:** rewrite-harness story mode, `SpecterSim`, isolated runner.
- **Exit:** each simulator-observable story has at least 4 passing tests; mutation gate passes
  (each test fails when its expectation is corrupted); zero untagged tests; coverage report shows
  no story without tests; total runtime within the agreed budget.
- **Depends on:** RF-4, RF-5. **Estimate:** 1-2 weeks.

### RF-7 - Device tier (by hand, owner session)
- **Goal:** a curated smoke set proven on the real board.
- **Deliverables:** `SpecterHIL` library (lease, flash, `TEST_*` commands, event stream, reset,
  framebuffer screenshots); 40-60 scenarios tagged `tier-device`; skill `specter-hil-seat`;
  firmware built with `heavy make hil`; `ccid-firmware-rs` restore verified; place name reconciled
  (docs say `stm32-f469-diy`, the live place is `f469-specter-film`).
- **Agents:** `specter-hil-seat` (owner session), `specter-rf-keywords`.
- **Harnesses:** `feature/hil` runner pieces, labgrid seat, rewrite-harness run gate invoked
  manually.
- **Exit:** smoke set green in one session; restore confirmed; evidence pack (log + screenshots
  from the FILM seat); known gaps recorded (no PSBT sign, `addwallet` or `bitcoin:` over the UART
  console; manual card swaps).
- **Depends on:** RF-6. **Estimate:** about a week plus one or two owner sessions.
- **Constraint:** no CI runner on ai-legion (owner decision 2026-12-04). The fork roadmap's
  "nightly matrix" on this host cannot be scheduled; it needs a manual trigger and approval.

### RF-8 - PR check and evidence cadence
- **Goal:** every pull request gets the dry and sim tiers; every milestone gets an evidence pack.
- **Deliverables:** GitHub-hosted workflow running the Robot sim suite (pattern of PR #58);
  evidence pack template (merged `rebot` report, per-story coverage, screenshots) matching the
  fork's show-off strategy.
- **Agents:** `specter-rf-release`, `specter-testbed`. **Harnesses:** GitHub Actions (hosted only).
- **Exit:** PR check green on a sample PR within the agreed time; evidence pack produced for RF-6.
- **Depends on:** RF-4, RF-6. **Estimate:** 2-3 days.

### RF-9 - Reuse against specte-rs (open-ended)
- **Goal:** the same black-box story suites serve the Rust rewrite.
- **Deliverables:** story suites run against the Rust simulator or CLI and the board; differential
  runs legacy vs Rust (research topic 4); UX spec from the playground screen catalogue and
  devtools `capture`/`explore` (topics 2-3); wallet vectors as shared tables (topic 5).
- **Agents:** `specter-rs-mirror`. **Harnesses:** `SpecterSim`/`SpecterHIL` with a new library
  argument, `specter-devtools` contract (read-only pin).
- **Exit:** both implementations pass the same story ids, or every difference is documented.
- **Depends on:** RF-6, RF-7.

## 6. Sequence

```
week     1        2        3        4        5        6
RF-0    ==
RF-1      == ==
RF-2      == ==
RF-3          == == ==
RF-4            == == == ==
RF-5        == == == == ==            (owner review in parallel)
RF-6                    == == == == == == ==
RF-7                                  (seat time) == == 
RF-8                                == ==
RF-9                                                open-ended
```

Critical path: RF-0 -> RF-1 -> RF-4 -> RF-6 -> RF-7, roughly 4-6 weeks elapsed with parallel
lanes. Estimates are rough and assume one person per lane.

## 7. Milestone x agent x skill x harness

| Milestone | Agents | Skills | Harnesses | Bench needed |
|---|---|---|---|---|
| RF-0 | owner, general lane | - | unit runners | no |
| RF-1 | `specter-testbed` | `specter-test-tiers` | integration runner, bitcoind, unix simulator | no |
| RF-2 | harness lane | - | rewrite-harness | no |
| RF-3 | `specter-rf-keywords`, `rf-author`, `rf-reviewer` | `specter-rf-keywords` | rewrite-harness, unit runners | no |
| RF-4 | `specter-rf-keywords`, `rf-author`, `rf-reviewer` | `specter-rf-keywords`, `specter-test-tiers` | rewrite-harness, isolated runner | no |
| RF-5 | `specter-story-miner`, `specter-story-curator`, owner | `specter-story-cards` | opencode session, `gh` | no |
| RF-6 | harness lane, `rf-author`, `rf-reviewer` | `specter-story-cards`, `specter-rf-keywords` | rewrite-harness story mode, `SpecterSim` | no |
| RF-7 | `specter-hil-seat`, `specter-rf-keywords` | `specter-hil-seat` | `feature/hil`, labgrid seat, `heavy make hil` | **yes, owner session** |
| RF-8 | `specter-rf-release` | `specter-test-tiers` | GitHub-hosted Actions | no |
| RF-9 | `specter-rs-mirror` | - | story suites, devtools contract | later |

## 8. Gates and risks

- Human gates: RF-0 (ref and location), RF-5 (catalogue sign-off), RF-7 (seat time and session),
  any external draft (none planned; the fork program is dogfood-only since 2026-11-14).
- Top risks, from the feasibility report: catalogue quality decides traceability; blind simulator
  UI control; fixed sleeps; single seat; upstream drift; REPL/GUI conflict on the board (#28).
- Budget note: the harness consumes model calls per unit and per repair. Order of magnitude for
  RF-3 is about 100 calls; RF-6 is about 500-700 (113 stories x 4-8 tests, plus repairs).
