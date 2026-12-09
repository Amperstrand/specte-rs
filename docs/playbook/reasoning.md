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
| In-house firmware for the same board exists: `micronuts` (0BSD, about 50k lines of Rust, 2026-11-24) | first-hand read on 2026-12-05: `README.md` workspace map, `firmware/Cargo.toml`, `micronuts-app/src/hardware.rs` | hardware wallet firmware for the STM32F469I-Discovery with `embassy-stm32`, `embassy-usb`, `embedded-graphics`, `gm65-scanner` and the BSP `embassy-stm32f469i-disco` (git `rev 1c0dd34`); an application core shared by firmware and simulator behind the `MicronutsHardware` trait; examples `native_sim` (SDL2 window with the same `embedded-graphics` code), `shotui` (screenshot to PNG), `journey`; a labgrid QR rig under `tools/hil` |
| The smartcard stack for the Specter shield exists: `ccid-firmware-rs` (GPL-2.0-or-later, about 57k lines, last commit 2026-12-05) | first-hand read: `README.md`, crate manifests | primary target "STM32F469-DISCO / Specter DIY Shield Lite / ISO 7816 contact slot", T=0/T=1 with PIN; crates `ccid-core` (5.6k lines), `ccid-service` (11.5k), `ccid-protocol`, `card-interface`, `boards`; host tools `specter_card_model.py`, `specter_sim_relay.py`, `vpcd_card_server.py` |
| The specte-rs lane does not build on either | `rg` over `/root/rewrite/specte-rs/docs` and `rust/` on 2026-12-05: no mention of `micronuts`, `ccid-firmware` or `microfips` outside this playbook | the lane is re-creating a simulator and hardware seam that exist in-house; this is an owner decision, not the supervisor's |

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

**D13 - Reuse first, licensing later (owner, 2026-12-05 afternoon).** The owner's words: "we can
worry about licensing issues later. If you find prior art or libraries that have already done
most of the heavy lifting we should strongly consider using them. We are able to adopt our
licensing according to whatever is needed or do a rewrite later." This supersedes the clean-room
part of D08 and defers the licence work of Part 04. It changes the plan from "write shared
crates" to "adopt and adapt": Part 05 is suspended because the ISO 7816 and CCID stack exists in
`ccid-firmware-rs` and is the primary firmware for the Specter shield on the F469. A reuse survey
(Part 00) now precedes every new crate. D02, D03 and D06 (structure, legacy as approver, the
acceptance ladder) are untouched.

**D15 - One core, several skins (owner, 2026-12-05, 22:20).** The owner's words: "what we could be

    doing is this in parallel where we make a generic rust hardware wallet where we can do various
    tasks both 'in the way of seedsigner' and 'in the way of specter-diy'. its just skinning on top of
    fairly basic wallet operations". Reading, to be confirmed by the capability map (Part 00b): the
    wallet operations are few and both devices run them on the same Python library (`embit`); in Rust
    they are calls into `bitcoin`, `miniscript` and `bip39`. A skin is a behaviour pack (screens, flows,
    stories, paths offered, QR formats accepted) over one core. Not skin: the hardware a flow needs,
    the state model (stored wallets under a PIN versus stateless by session), the navigation model
    (touch menus versus a button-driven stack of screens), and the security core. Generic-ness is
    measured, not designed: the second pack must run without a change to the core. No separate
    "generic wallet" project: two tracks on one core, the lane's Specter pack and a SeedSigner pack
    crawled from the real device the way the lane crawled the legacy firmware. Moves Part 10 from
    "later" to a parallel track; starts when the capability map has shown what is core.

    Evidence (capability map, 2026-12-05 22:51): Specter DIY and SeedSigner share 19 of the 28
    mapped capabilities, among them all thirteen wallet operations. The nine they do not share are
    hardware and policy: the random source, the smartcard, firmware update, power, the PIN, the
    wipe, the desktop link, the wallet registry, and PSBT finalization (neither device has one).
    Signing a PSBT is one operation with two flows: SeedSigner signs with the master root of one
    chosen seed and holds the whole PSBT in memory; Specter DIY streams the PSBT input by input
    into a file and signs with keys derived from registered wallet descriptors. For a small-RAM
    board the streamed flow is the core; the other is a skin.

    Evidence (SeedSigner survey, 2026-12-06 09:08, `seed-signer/README.md`): SeedSigner at `de8de4f`
    crawled by script, nothing executed: 57 modules, 124 View classes, 58 screen classes, 339
    navigation calls (254 distinct edges), 583 user-visible strings. Nine constructs a second skin
    needs were tested against the lane's vocabulary (`spec/` and `python/specter_harness/spec.py`):
    two fit unchanged (the back control; host transport, which SeedSigner does not have), seven
    need an addition to the vocabulary (theme tokens per display driver, an icon table, screen
    bases for keyboard, camera preview and splash, menus built from model variables, a flow state
    machine, a session seed list and a settings table, a `scan` story step), none needs a change to
    the core. The Specter-specific places in the model code are four and small (where `$pop` on an
    empty stack lands, templated labels matched against a fixed list, the variable `digits` writes,
    the `set` keys of wallet lists). So the skin claim holds at the level of the vocabulary. Not
    shown yet: that the lane's validator accepts the drafted pack (its replay needs the additions
    above), and that the pack drives the core on a board. Those are Part 10b.

**D16 (taken 2026-12-06 by the owner's go on the report that proposed it; the owner may overrule): parity with a defect of the legacy.** The
    Bitcoin Core check of Part 09b showed that the legacy device signs a digest Bitcoin rejects
    under SIGHASH_SINGLE on a non-SegWit input above index 0 (root cause in embit, also in the
    released 0.8.0 that SeedSigner pins; `findings/2026-12-06-embit-sighash-single.md`). The Rust
    crate's signature is accepted. Proposal: the rewrite does not reproduce a defect of the
    legacy; it keeps the behaviour Bitcoin accepts and records the difference in the ledger of
    known deviations. The legacy's recorded calls in that corner are counted, never recorded as
    vectors. That is how the vectors are built. The upstream report is still gated: a draft is
    written only when the owner asks for it, and nothing is posted without approval of the draft.

    Two consequences for the owner: whether to report the defect upstream (a draft is written
    only on request, and nothing is posted without the owner's approval of the shown draft), and
    whether the lane's stories for signing must name the corner.

**D17 (proposed 2026-12-06; awaiting the owner): how the second skin is built.** Proposal: Part 10b
writes the SeedSigner pack (screens, menus, flows, stories) in the lane's vocabulary on its own
branch of specte-rs, `amperstrand/seed-signer-skin`, in a separate worktree, from the drafts of
`seed-signer/`. The seven additions to the vocabulary go to the lane as a note with the exact
places; the lane decides whether they enter `python/specter_harness/spec.py` and
`tools/validate_spec.py`, or sit behind a skin flag. The pack is replayed against the lane's model
until its stories pass the validator. The oracle comes later: SeedSigner driven in dev mode the way
the legacy firmware was crawled (the owner's device, the owner present). Alternatives: (a) fold the
additions into the lane's model at once on one branch, one owner: faster, but two owners on one
branch; (b) wait until the Specter pack is complete on the board: safe, but the generic-ness of the
core would be designed, not measured. Cost: one narrow agent run for the pack, one for the replay;
no bench time. Decisions needed from the owner: the go for 10b, and whether the lane takes the
seven additions.

**D14 - No reinvented wheels (owner, 2026-12-05, evening).** The owner's words: "we should not
reinvent the wheel and better to just mock things up or use existing ecosystem libraries where
appropriate." Measured on the Part 09 crate at 19:10: 2,243 lines, of which 779 were a descriptor
parser with 42 own functions and 4 calls into `miniscript`, and 183 were encoders the `bitcoin`
crate ships; zero own hash or curve code. Own code is limited to the hardware seam, legacy-parity
glue and mocks. D13 said whose code to reuse; D14 says how little of our own to write.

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
- I wrote a plan with a clean-room crate for the smartcard protocol and a licence policy pack
  before opening the in-house repositories to see what they already contain. They contain the
  stack for this very board and shield (`micronuts`, `ccid-firmware-rs`). The owner then
  directed: reuse first, licensing later (D13). Lesson: a reuse survey precedes every part that
  writes a new crate; a repo listed by name is not a repo that has been read.
- My Part 00 task file carried three wrong premises of its own: I wrote 256 KB of RAM (the chip
  has 320 KiB plus 64 KiB tightly coupled), BBQR among the QR formats (the fork handles BC-UR
  only) and a HID desktop link (it is a USB CDC port with a line protocol). The survey agent
  found all three in its first minutes. Chip and protocol facts belong in the verified column
  only after a source has been read.
- I launched the Part 05 agent minutes before that directive arrived. It was retired with no
  prompt sent. The sequence start-then-prompt leaves a window in which a stale task can be
  handed to an agent; the task file's premises are re-read against the latest direction
  immediately before the prompt goes out.
- I did not know that `bitcoind -version` writes a file. It rewrites `settings.json` in the
  datadir it is given, `/root/.bitcoin/` by default. Today's runs (the agent's and mine) rewrote
  that file; it holds only the generator's warning and nothing live uses the directory.
