# Reasoning record

Why this programme looks the way it does: the evidence, the chain of decisions, the alternatives
that were rejected, and what is verified as opposed to assumed. Written 2026-12-05. The raw
reports behind it are in `appendix/`.

## 1. Where this started

The first request was a read-only feasibility study: can the specter-diy tests be turned into
Robot Framework tests with agents, so that every user story maps to an extensive suite? Four
rounds of direction followed, and each one changed the plan:

1. "Right?" - a set of claims to confirm: behaviour-driven simulation, tests as the behaviour,
   stub the crypto first, a framework for a complete rewrite, a couple of weeks, a thousand tokens.
2. List all blockers and how to solve them; what to stub and what the stubs map to; fully agentic;
   good prompts reusable on other projects (maybe SeedSigner); optimise for minimal human time.
   The stated insight: stories in JSON or markdown can be generated into Rust, TypeScript or
   anything, with test harnesses keeping screens, behaviour and results identical.
3. Pixels do not matter; structure does; use the ecosystem's toolkit and best practices; everything
   permissively licensed; Embassy or not, sync or async; and the work should benefit the other
   Amperstrand projects on the same board.
4. Document the reasoning in the project, break the work into parts with prompts, and run one part
   as a supervised opencode agent under Herdr.

House rules that bind the programme: no CI runner on ai-legion (bench work is by hand); English
only; one owner per branch with separate worktrees; external repositories read-only; teardown is
part of done; secrets never stored.

## 2. What was established

| Fact | How it was established |
|---|---|
| Legacy estate: 115 tests at `8eab8c3` (19 MicroPython, 80 CPython "native", 16 integration); all 115 pass on this host in about 45 s | run from a scratch copy; integration tier inside a network namespace with a disposable `bitcoind` |
| Upstream master has grown to 146 unit + 16 integration tests; four test files are absent from the fork base | counted upstream test trees |
| The CPython tier verifies no cryptography: `ecdsa_verify` is stubbed to return `True` | read `test/native_support.py` |
| About 6 native tests only parse firmware source and cannot transfer to another implementation | static classification (`appendix`, section 5) |
| The integration runner is broken on Python 3.12 and the suite is not in CI | first-hand run; `unittest.main('tests')` |
| The simulator uses fixed ports; port 8787 on this host belongs to an unrelated service; the unix port moves to the next free port silently | port audit; read `libs/unix/pyb.py`; the lane's `netns-exec` comment |
| One harness call costs about 7k tokens (18 KB keyword catalogue plus a unit file of 1.5-45 KB) | measured from harness components |
| RF 7.5.1 does not strip `Given/When/Then` for library keywords; a pass-through resource fixes it; `--dryrun` catches unknown keywords and missing libraries; reserved tags work | executed with RF 7.5.1 |
| A proof-of-concept port passes the rewrite harness gates and fails them when weakened | `test_compatibility.py` through `DryRunGate`, `ContractGate`, `RobotidyGate`, `RunGate`, plus negative controls |
| The specte-rs lane already has a JSON spec: theme, screens, menus, four statecharts with 246 transitions, 18 host commands, 15 stories, 914 strings; plus validators, a Robot generator, a wireframe renderer, a runtime tracer for the legacy simulator, and one keyword vocabulary for all targets; since 11:21 also a Rust crate that runs the stories | read the tree on 2026-12-05 between 10:30 and 11:24 |
| The board is enabled in Rust in-house: BSPs for both HAL styles, the GM65 QR driver (the shield's exact part), the smartcard firmware, a full application precedent with one core shared by firmware and simulator | read the repos' manifests and READMEs |
| Two of three in-house F469 application firmwares use Embassy; the smartcard firmware is the sync hold-out and is GPL | read each firmware's `Cargo.toml` and licence metadata |
| Slint is `GPL-3.0-only OR LicenseRef-Slint-Royalty-free-2.0 OR LicenseRef-Slint-Software-3.0` | crates.io licence field |
| All crates named in the stub map exist on crates.io; three in-house ones are git-only | crates.io API |
| The root filesystem was 99% full (12 GB free) | `df` |

## 3. The insight, stated precisely

Most rewrites fail on behaviour, not on code: nobody wrote down what the old system does, so the
new one is judged by taste. The programme makes behaviour a first-class artefact:

- A **story** is data: a start state and a list of steps, each either an expectation (screen id,
  title, note, button labels) or an action (enter PIN, click a button, send a host command).
- A **spec** is data: screens, menus, statecharts, host commands, strings. The spec is executable:
  stories are replayed through it before anything is generated.
- The **suites** are generated from the stories, never edited by hand, and run unchanged on every
  target through one wire protocol.
- The **legacy system** is the oracle that approves stories, so agents can write stories without a
  human reading each one. A human sees only what legacy fails.
- The **new implementation** is written from the spec and accepted when it passes the same suites.

What this does not give you: correctness. A passing suite proves "same as legacy where tested". It
says nothing about untested behaviour, and it reproduces legacy bugs unless they are flagged. That
is why the parity ledger (mirror / fix / out of scope) and adversary stories exist.

## 4. The chain of decisions

Each entry: what was considered, what was chosen, why, and what would change the choice.

**D01 - One protocol, two builds.** The same application core is compiled into a host binary
(speaks the protocol over TCP, uses fakes) and the board firmware (real drivers, protocol over the
UART console). Alternatives: a CLI per test (slow, a process per step); test-only hooks in
production code (what the legacy firmware suffers from). Chosen because the lane's keyword library
already switches targets with one variable. Would change if the protocol proved too chatty for a
115200 baud console; then snapshots would be filtered on the device side.

**D02 - Structure is the contract, not pixels.** Owner decision. The legacy renderer belongs to an
old LVGL generation; pixel identity would force LVGL into the Rust build. The gate is exact at the
structural level (screen, title, note, button order), tolerant at geometry. Would change only if
the owner asked for pixel identity again.

**D03 - Legacy approves stories; humans decide disputes.** The biggest human cost in a
story-driven programme is reading stories. If the legacy simulator passes an agent-written story,
the story is a true statement about legacy and needs no reader. Would change if the simulator
proved unable to observe something essential (see section 7).

**D04 - Deterministic where possible, the model only for meaning.** Inventory, strings, Robot
generation, wireframes and Rust model code are scripts. Stories, naming, scaffolding and repair are
model work, and each ends in a validator. Would change if a script proved unable to express a
needed transformation; then the model writes the script, not the output.

**D05 - Fake the hardware, replay the crypto, never fake inside a test.** Stubs: one fake per
hardware capability behind a trait. Crypto: a replay implementation that returns recorded legacy
answers and errors loudly on anything unrecorded, replaced by the real crates before any story
that checks a derived value. Rejected: tautological stubs in tests (the CPython tier's
`ecdsa_verify -> True` verifies nothing).

**D06 - embedded-graphics for the UI.** Permissive, already on this board in-house, and being a
drawing library rather than a widget toolkit suits data-driven screens. Slint was the better
toolkit on paper (declarative markup generable from the spec, layout built in, in-house
experience) and is rejected only for its licence. Qt needs an OS and is not permissive. LVGL in
Rust is permissive but carries a C dependency for no remaining benefit. Would change if Slint's
licence became acceptable.

**D07 - Embassy, async at the edges, synchronous at the core.** Chosen because two of three
in-house F469 firmwares and the async BSP are on it, an Embassy executor runs on the Linux host,
and the device has five concurrent streams. The state machine and rendering stay synchronous so
they are host-testable without an executor and deterministic under a virtual clock. Rejected: a
bare superloop (concurrency by polling), an RTOS (no in-house precedent). Would change if the
ccid firmware's sync stack had to be reused unmodified; then its protocol core would be extracted
sans-IO and given an async driver.

**D08 - Permissive everywhere, enforced mechanically.** Owner decision. A `cargo deny`
allow-list turns the policy into a build failure. The GPL smartcard layer cannot be linked, so a
permissive ISO 7816 core is required, written clean-room (not translated from GPL code).

**D09 - Shared pieces go to existing homes.** Board support additions go into the BSP; protocol,
fake and UI-registry crates go into `amp-embedded-common`; the QR driver is already shared. This
is how the Specter work pays back into micronuts, microfips, the ccid firmware and gm65-scanner.

**D10 - The camera checks the panel, not the behaviour.** A photo is compared with the firmware's
own framebuffer dump, which makes it a check of the physical chain. It is evidence, never a gate.

**D11 - One home.** specte-rs is the home. The RF roadmap written in this session before the lane's
work was discovered is retired in the parts it overlaps (unit conversion, story mode); its
test-bed and board items survive as Parts 01, 07 and 11.

**D12 - The bench is by hand.** Owner rule for the host. Agents prepare code and runbooks; the
owner triggers sessions and performs physical actions.

## 5. Verified versus assumed

Verified first-hand (see section 2 for how): the test counts and pass results; the port hazards;
the RF facts; the harness call size; the contents and timestamps of the specte-rs tree; the
in-house Rust inventory, HAL usage and licence metadata; crate existence and licences; the fork's
submodule pointer and the absence of anyone working on the integration runner.

Assumed or estimated, not verified:

- Token and time figures (40-100 million tokens; 1-2 weeks stories, 3-6 weeks convergence, 2-4
  weeks bring-up).
- That the `bitcoin` and `miniscript` crates fit a Cortex-M4 with the PSBT sizes the device sees.
- That the legacy simulator can confirm agent-written stories at a useful rate.
- That the tracer protocol is sufficient for every story (keyboard autocomplete, loaders and
  popups are the suspects).
- That the S20 on the film seat can be driven to still capture (the labgrid place lists it; the
  capture path was not checked).
- That the QR reader on the shield is driven exactly like the GM65 modules the in-house driver
  targets (the part matches by name; electrical interface not checked).
- Qt's licensing (general knowledge, not re-verified).

## 6. Open questions carried forward

- Which upstream commit is the parity target, and does the fork's `feature/hil` behaviour count?
- Which behaviours are deliberately out of scope (Liquid/PSET, blinding keys, BIP-322,
  smartcard timings)? Each needs a ledger row.
- Is the legacy signature deterministic on the board (hardware RNG)? If not, board vectors can
  only verify signatures, not compare bytes.
- Which time-dependent behaviours are pinned (PIN lockout, delays) and how?
- How many generated cases: every transition, every button, or bounded paths?
- Framebuffer geometry and tearing on the real board (only relevant once Part 07 starts).
- The QR emulation port differs between two sources in the tree (5941 in the unix port comment,
  22849 in the lane's `netns-exec` comment); unresolved.
- Three leaked simulator processes from the specte-rs lane (PIDs 3424507, 3426299, 3456079).

## 7. How the plan could be wrong, and the early signal

| If this is true | the plan breaks here | early signal |
|---|---|---|
| The tracer cannot observe a state some stories need | D03 (legacy as approver) | stories stuck in the dispute queue for observation reasons |
| Agent-written stories are often wrong | story pipeline cost | acceptance rate by legacy below about half |
| Wallet crates do not fit the target | D05 (real crates on device) | host tests pass, target link or stack overflows in Part 09 |
| Two lanes keep overlapping | D11 | duplicate files in specte-rs |
| Agents drift in long loops | everything | gates failing for reasons unrelated to the task; non-English output |
| The disk fills | all parts | below 5 GB free |
| Several agents share one provider plan | throughput of every part | `Rate limit reached` stream errors; 76 on 2026-12-05 across all sessions, 56 of them in one hour |
| A long task loses its instructions at compaction | correctness of the final report | context meter drops; the report omits items of the definition of done |

## 8. What I got wrong, or changed my mind about

- I reported that no story catalogue existed. The lane had one within the hour; I had read only
  its research brief. Corrected by reading the whole tree.
- My RF roadmap duplicated work the lane was already doing. Reduced to the non-overlapping parts.
- The pixel-identity constraint came from the lane's research brief, not from the owner. Dropped.
- I assumed `/root/rewrite` was not a repository. It is not, but `specte-rs` inside it is, with no
  commits yet. Documentation is therefore placed, not committed.
- I underestimated how fast the lane moves: between two reads it gained a Rust model crate. Every
  part that touches specte-rs is gated on the lane for that reason.
- I wrote that the `amp-embedded-common` checkout showed no crates directory. It is not cloned on
  this host at all; on GitHub it has three crates (`amp-diagnostics`, `amp-dwt-watchdog`,
  `amp-recovery`). Parts 05 and 06 start from a fresh clone.
- I stated the mechanism of the broken integration runner wrongly: `unittest.main('tests')` does
  not raise when invoked bare, it runs one test; it raises only when given a test name. The suite
  fails first because a live node is required at import. The Part 01 agent found this and reported
  it instead of working around it. The rule "a false premise is reported, not patched around" did
  its job against my own text.
- My Part 01 task file told the agent to check for leftover simulators with `pgrep -x`. That can
  never match `micropython_unix`. Caught while the agent was running; corrected in the file and
  sent to the agent as a queued note.
- I read the agent's first report as complete: every gate green, logs to match. My own stress run
  then found that 7 of 24 concurrent sessions had silently skipped a test and still exited 0. The
  agent had not run enough sessions to see it, and neither result was a lie. Lesson for the
  protocol: the supervisor re-runs every gate, and concurrency gates under at least 16 sessions.
  An agent's green run is a claim, not evidence.
- I did not know that `bitcoind -version` writes a file. It rewrites `settings.json` in the
  datadir it is given, `/root/.bitcoin/` by default. Today's runs (the agent's and mine) rewrote
  that file; it holds only the generator's warning and nothing live uses the directory.
