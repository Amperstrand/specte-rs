# AGENTS.md: specte-rs

A port of Specter-DIY to Rust, driven by behaviour captured as data: stories in
`spec/stories/*.json` describe the legacy firmware, a spec model (`spec/`), the legacy
simulator and the Rust model (`rust/`) replay them, and generated Robot suites
(`tests/robot/`) run the same stories on every executor. `README.md` explains the executors,
`docs/framework.md` the method, `docs/research/` the research behind it. What runs today is
in `docs/capabilities.md` (what a user can do, and where), `docs/workflows.md` (the quick
start, Sparrow by the card, signing by QR), `docs/architecture.md`, `docs/verification.md`
and `docs/development.md`.

## The board

This project runs on the STM32F469I-DISCO, and **the board's facts live once, in the
BSP** — `Amperstrand/embassy-stm32f469i-disco`, at the tag `v0.3.0` (`2ff1f2a`): its
pins, the panels and their timing, the known issues, the clock pitfalls, the Renode
platform, the HIL contract, the camera bench, the evidence ledger. The map of where
each fact is: [the BSP's page of the board's facts](https://github.com/Amperstrand/embassy-stm32f469i-disco/blob/main/docs/board-facts.md). What this project uses: `rust/board`: `DisplayCtrl::try_new` with `BoardHint::ForceNt35510`.
A fact learned about the board is filed on the BSP first and linked from here. Where
this file still states board lore, it is this project's own experience of it — the
canonical text is the BSP's.

## Start of every session

1. `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/status.py`: the generated status: gate
   result, coverage, work list, port map. Numbers come from here, never from a note.
2. `docs/windows/`: notes of the current supervisor window: what the owner decided, what is
   owner-gated, and the wake protocol in the newest file there.
3. `docs/coordination/README.md`: the coordination runbook (merge procedure, `tools/land.sh`,
   starting and ending a lane, handoff index). `docs/handoff/hermes.md` is closed and kept as
   historical record only.
4. `docs/research/continuous-improvement.md`: how the production loop and the improvement
   loop work together. `docs/research/experiment-backlog.json`: the improvement backlog, one
   entry per bounded change, each with evidence and a baseline.
5. `docs/playbook/README.md`: the owner's playbook: parts, decisions D01-D17, task files.
6. `docs/coordination/DECISIONS.md` and `docs/coordination/MILESTONES.md`: the owner's
   decisions in force, the milestone in course, and how a lane claims an issue. Claim before
   you start: a comment on the issue. Two lanes never work on one issue.
7. `## The direction of the project` below, and `README.md`, "What this is, and what it is not":
   the direction and scope of the project.

## The direction of the project

Recorded from the owner's directions of 2026-12-12 (`docs/coordination/DECISIONS.md`, D9-D14;
verbatim words with provenance in `docs/windows/2026-12-11-ownership.md`, checkpoints nine and
ten):

- **Finish the Specter-DIY port first.** SeedSigner and Krux are deferred until the Specter-DIY
  port (Milestones 1 and 2) is complete (D14; playbook Part 10b and D17 wait). Do not start
  SeedSigner or Krux spikes or skins in this phase.
- **Simulate the hardware, not the application** (D12). Converge on one authoritative
  implementation of wallet behaviour, one primary virtual device running the actual firmware
  application code over the board loopback (`specte-device::Session`), one embedded renderer,
  and one shared acceptance suite, with multiple hardware targets later.
- **Embedded-graphics now; Slint later; no visual polish now** (D11). Build on `specte-render`
  (embedded-graphics) and the framebuffer desktop window (#279); Slint is deferred, not dropped.
  Visual polish, spacing, typography and pixel-comparison work are paused until a later pass.
- **Consolidation priorities, in order** (D12): (1) virtual device consolidation (`specte-device::Session`,
  framebuffer window, real wallet ops on the normal loopback path), (2) performance (#266),
  (3) security (#277 one validated PSBT representation, authorization binding, ecosystem crates),
  (4) end-to-end feature completion (USB, SD, QR #201, keystores, smartcard, recovery),
  (5) simplification (retire redundant implementations only after unique coverage is accounted for;
  split oversized modules #280; tighten coordination/tooling #228), (6) future wallet portability
  after Specter-DIY is finished.
- **Do not stall on details or missing hardware** (D9, D10, D13). Make sensible decisions and
  record them rather than blocking; a pull request may merge even if not everything is tested on
  hardware, with the gate result and any untested boundary written on it; deferred details (such
  as the fee limit, #289) are filed as issues, documented and revisited later — they do not stop
  a merge.
- **Not in this build (deprecated / out of scope for the Specter-DIY port)** (D14): taproot,
  Liquid (`addasset`, `dumpassets`), and `set_mnemonic` remain refused with `not in this build`
  (`DIV.not-in-this-build`, closed as scope).
- **Stopped / deferred until the Specter-DIY port is complete** (D14): playbook parts concerning
  other repositories (Parts 04 to 08 and 11), `tools/rewrite-harness/`, and physical SD-card
  campaigns at the bench (no SD card is present; panel assumed working, D10).

## An implementation unit

`tools/supervisor.py` starts units as `opencode run` with `docs/prompts/supervisor-brief.md`.
The brief lists the files an implementation agent never touches and the files that are
generated. A session that is not such a unit keeps to the same list unless the owner says
otherwise in that session. An improvement session uses `docs/prompts/process-improvement.md`.

## Land early

The owner's direction of 2026-12-11: merge early and clean up later; one direction, not parallel
developments (`docs/windows/2026-12-11-ownership.md`, section 1).

- One unit is one pull request, landed the day it is made; what cannot land is split into what
  can, or its pull request says what it waits for.
- Before a unit: `git fetch`, read the last twenty commits of `main` and the open pull requests,
  and say on your own pull request how it relates to them.
- A draft older than a day is landed, split or closed, with the reason on it.
- Merges are sequential, behind the claim of the integration point (#50):
  `docs/coordination/README.md`, "The merge procedure".
- A pull request of documents only takes the same road: the gate, the evidence, the claim, the
  merge, the release.
- A lane ends when its unit is merged and the coordinator says nothing more is wanted
  (`docs/coordination/README.md`, "The end of a lane").

## Where a session builds, tests and gates: the HP, not x280

The owner's direction of 2027-01-01: work moves to the ephemeral HPs, project by project, this
project first, so that x280's disk stops filling. **This project builds, tests and gates on the HP
job host; never on x280** — which has no oracle, no cross-compiler and no z3, and whose disk is
URGENT (93 % used on 2027-01-02). A session on x280 edits, reads and posts; every compile goes to
the HP:

- **The gate of a pull request** is `gate-pr.sh <pr> --head <headRefOid>`, from a checkout of
  amperstrand-ops (`docs/coordination/README.md`, "The second road: the gate on the HP job host").
- **The one local check** is `tools/preflight.sh`, before any gate (`docs/development.md`, "Where a
  session builds, tests and gates: the HP, not x280").
- Nothing else is built on x280: no `cargo build`, `cargo test`, `tools/gate.sh` or Robot there, in
  a worktree or in a scratch directory.

## Rules that hold for every session

- A lane commits and pushes to its own branch at each stop. A pull request merges when the
  full gate passes and its evidence is on it (`docs/coordination/DECISIONS.md`, D1); no
  word is asked for that. Under D9 and D10 (2026-12-12), sessions take sensible decisions and
  keep merging forward rather than waiting, and a pull request may merge before everything is
  tested (for instance without a bench run), with the gate result and any untested scope written
  on the pull request. The owner's word is still needed for hardware actions at the bench; for
  D1 judge files, follow the standing rule in `docs/coordination/DECISIONS.md` (D1, D9) and
  record the reason on the pull request. An unattended window grants what its note in
  `docs/windows/` says, for its duration only. Under D22 (2026-12-27) the parity agent lands
  its own pull requests under D1 and the claim on #50, with no word per pull request (the files
  D1 names keep the owner's word), each with an independent review, the full gate on the exact
  union with `main` and the merge of the gated tree; the default stays alignment with
  Specter-DIY, a deliberate divergence goes to the ledger, `port/ledger.json` (`docs/parity.md`,
  "Known divergences"), and under D22 the protected tooling of the gate is not altered and the
  visual checks do not become mandatory.
- No agent changes what judges its own work (`tools/gate.sh`, `tools/supervisor.py`,
  `tools/validate_spec.py`, `tools/compile_spec.py`, `tools/gen_robot.py`,
  `python/specter_harness/`). Such a change is proposed and tested in a separate
  infrastructure worktree.
- Generated files are regenerated, never edited by hand: `rust/model/spec.json`,
  `tests/robot/`, `spec/stories/recorded*.json`, `spec/legacy-map.json`, `port/map.json`,
  `port/rendered.json`.
- A page that says what runs is changed with the code it describes. A pull request that
  changes what a user can do, what a command takes or what is proven changes, in the same
  pull request, the page that says so: `README.md` ("Where it stands"),
  `docs/capabilities.md`, `docs/workflows.md`, `docs/architecture.md`,
  `docs/verification.md`, `docs/development.md`, and the README of the crate it touches. A
  number in those pages is dated, names the commit it was read at, and comes from the tool
  that computes it (`tools/status.py`, `tools/obligations.py`, `tools/timings.py`), never
  from another page. A report under `docs/research/experiments/` is not rewritten: it says
  what was true at its commit. A page that says of something stale that it runs is a defect
  to fix in the pull request that made it stale, or an issue on this repository.
- Another lane's worktree, branch or running unit is not touched. Nothing a session runs
  kills a process it did not start.
- Heavy jobs run one at a time, through `heavy` on the host. Nothing inside a heavy job
  calls `heavy` again, and no command begins `heavy heavy`: `tools/specgen/verify_tier.py`
  already runs its cargo build through `heavy`, so it runs plainly. Since 2026-12-09 a
  `heavy` inside a heavy job does not queue: it runs in that job's turn, and the journal
  says `nested`.
- Hardware is owner-gated: no flashing and no device action without the owner's word for
  that action. Nothing waits for the bench or an SD card (D6, D10; bench requests live on #39).
- Test material is synthetic (the test mnemonic of the stories). No real secret, key or seed
  is typed, pasted, committed or sent to a model provider. The lab's keys are public, and are
  OK to be public (owner's word, 2026-12-16): `.gitleaks.toml` whitelists them, and the dummy
  values of their PINs and passphrases, for gitleaks.
- `build/` is not committed. A finding keeps its evidence under `docs/research/experiments/`.
- What this is: a mirror of existing wallets on a Rust backend (README, "What this
  is, and what it is not"), an experiment in agentic porting and in auditing by
  reimplementing. It is not a wallet for mainnet, and it is not a fork of the wallets
  it mirrors: their repositories are read, never changed.
- Ecosystem-first engineering is a required engineering practice (see `## Ecosystem-first engineering`
  below). Custom cryptography, primitives and protocol codecs still require an issue on this
  repository explaining why, named in the module. Test-only mocks and stand-ins (the recorded
  answers, a fake device) are permitted when explicitly identified and need no issue.
- Report in English. A session ends with six headings: Outcome, State, Validation, Blockers,
  Next, Cleanup.

## Ecosystem-first engineering

Before implementing or substantially rewriting a generic capability, every agent must investigate:

1. Existing implementations within this repository.
2. Applicable standards.
3. Established ecosystem libraries (see `docs/research/experiments/2026-12-09-rust-wallet-ecosystem.md`
   and upstream references: Foundation Passport Core / `foundation-rs` / KeyOS, BitBox02 firmware,
   Validating Lightning Signer, Portal, `rust-bitcoin`, Embassy, `embedded-graphics`).
4. Actual upstream consumers (verify manifests, feature flags, pinned versions and production call
   sites; do not assume a declared dependency is used in production firmware).
5. Relevant security and architectural patterns.
6. Licensing (Specte-rs is MIT-licensed; verify direct and transitive dependency licenses before
   adopting; do not introduce incompatible distribution obligations without an explicit owner
   decision).
7. Maintenance status.
8. Embedded compatibility (`no_std`, `alloc`, stable toolchain pin, STM32F469 target).
9. Resource requirements (flash, static RAM, stack, heap, latency).
10. Independent verification strategy.

This requirement applies to: Bitcoin functionality, cryptography, protocol codecs, QR
communication, filesystems, hardware drivers, entropy, secret management, UI components, layout,
state machines, test tooling, build infrastructure, and scheduling and orchestration.

- Prefer established implementations whenever they meet the actual requirements. Keep legacy
  compatibility behaviour in thin adapters rather than carrying custom generic implementations.
- Custom generic implementations require a documented justification proportionate to their
  complexity and risk. For custom cryptography, primitives and protocol codecs, open an issue on
  this repository stating why and name that issue in the module.
- Test-only mocks and stand-ins are permitted when explicitly identified.
- Do not remove application-level security policy or signing authorization merely because a
  community library provides low-level signing or wallet primitives.
- For every new dependency added, record in the PR or research note: purpose, version, source,
  license, actual upstream usage, maintenance, security considerations, transitive dependencies,
  required features, embedded compatibility, flash and memory impact, and verification evidence.
- Every work-unit closeout should identify additional opportunities to remove duplication, adopt
  established libraries, simplify architecture, reuse existing components, or replace repeated
  manual work with deterministic generation. Record actionable opportunities in the existing
  obligations ledger or research registry; do not create another backlog.

## The reasoning effort of a session

The default is the maximum: design, security and anything that touches a file which judges
the work need it. A simple session goes to the `simple` subagent instead (`opencode.json` in
this repository: the default model with a low reasoning effort; `--agent simple` on a
one-shot run, or the subagent `simple` from a session). Simple means short and mechanical:
the review of one diff, rows of a ledger, a formatting pass, a rename. On 2026-12-10
reasoning ran at 1.1 to 2.1 times the output of the sessions of this host, all of them on
one plan.
