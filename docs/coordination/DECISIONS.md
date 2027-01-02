# Decisions of the owner in force

Each entry is one of the owner's decisions, with the day it was given and where. An entry
ends when a later one here says so. A rule found elsewhere that contradicts an entry does
not count: the entry does, and the session that found the rule says so in its report.

Entries D1 to D8 below were given on 2026-12-09, in an interview with the owner in the session
of the lane of #25. Entries D9 to D14 were given on 2026-12-12, during the consolidation window
(`docs/windows/2026-12-11-ownership.md`, checkpoints nine and ten). D21 was given on 2026-12-18,
in the session of the lane `parity/differential-fuzz` (#501). D22 was given on 2026-12-27, on
#50, in the session of the lane of #442.

## D1. What merges without a word

A pull request merges when the full gate passes and its evidence is on it. No word is asked
for that. The owner's word is still needed, each time, for a change to a file that judges
or reports the work: `tools/gate.sh`, `tools/supervisor.py`, `tools/status.py`,
`tools/validate_spec.py`, `tools/compile_spec.py`, `tools/gen_robot.py`.

The owner's reason: the project moves fast, and work is to be merged at regular points, so
that branches do not drift. Offered a longer list of protected files (the spec and the
stories, the code that handles keys), the owner chose only these.

Amended on 2026-12-12 by D9 (sessions take sensible decisions rather than blocking on pending
D1/policy questions, recording the reason on the PR) and D10 (automated approvals and merges
authorized even when not everything is tested on hardware; the gate still runs on the union
with `main` and any red or untested boundary is written on the PR).

## D2. One milestone per agent

An agent closes when its pull request merges. At an integration point everything green is
merged, and new agents start from the new `main` with a fresh context and one milestone.

## D3. The milestones, in order

1. The twelve journeys pass on the board, from an image of `main` with the wallet (#53).
2. Both story suites pass on the board, from the image of `main`, with the wallet (#54).
3. It runs by itself: unattended windows land green work and leave few decisions (#56).
4. The QR rig: a GM65 scanner facing the panel and the S20 phone for pictures (#57).

## D4. The profile of the board

The board's firmware is built at `opt-level = "s"` (#45, which closes #38). The owner
decided on the table of six builds measured on the board, in the comments of #45.

In a second interview the same day, in the session of the board lane (the window of #48),
the owner confirmed `"s"` and named the next lever: `opt-level = "z"`, for the day an image
comes within 150 KB of the 2 MiB of the flash, and only after a run of the journeys on the
board with it (`docs/research/experiment-backlog.json`, IMP-047).

## D5. The supervisor

The supervisor's unattended windows run beside the lanes, with a rule that makes the two
writers to `main` take turns (#55). Until that rule exists, the supervisor does not run
while an integration point runs.

## D6. Testing by a human

In the evening; 19:00 UTC is the usual slot. What needs a hand at the bench is listed in
one issue (#39), by the agents, and nothing waits for a hand that is not on that list.

Amended on 2026-12-12 by D10: the panel is assumed to work, physical SD-card testing is skipped
for now (no SD card is available), and merges do not wait for bench testing.

## D7. Cost and tooling

Cost is not a constraint. Tooling that lets later agents operate faster and with fewer
tokens is wanted (#58).

## D8. One place for every agent

`AGENTS.md` points to the milestones, the direction and the decisions, so that agents
coordinate and do not work on the same thing twice.

## D9. Make sensible decisions rather than stalling (2026-12-12)

Given 2026-12-12T14:34Z via pane `w16:p51` (#50 `7653382828`): sessions make sensible
decisions (starting from recommended defaults) and record the decision and reason on the item,
rather than getting stuck waiting for an owner reply. Tooling improvements are explicitly
encouraged. Host/bench safety rules still stand.

## D10. Merge to consolidate; skip SD bench testing for now (2026-12-12)

Given 2026-12-12T15:09Z (#50 `7654066281`): the panel is assumed to work, physical SD-card
testing is skipped for now (no SD card), and automated approvals and merges are authorized even
when changes have not been fully tested on hardware so that progress consolidates into `main`.
The merge discipline still holds: one writer of `main`, claim/release on #50, gate on the union
with `main`, and any red or untested scope written on the PR.

## D11. Embedded-graphics now; Slint later; no visual polish now (2026-12-12)

Given ~13:55Z (#50 `7652789698`) and 14:28Z (#279 `7653345374`): focus on `specte-render`
(embedded-graphics) now and revisit Slint later; pause visual polish, spacing, typography and
pixel-comparison work until a later pass.

## D12. Consolidation phase: simulate the hardware, not the application (2026-12-12)

Given 2026-12-12T15:36Z (`w16:p54`, #50 `7654528780`, quoted in
`docs/windows/2026-12-11-ownership.md`): one authoritative wallet behaviour implementation, one
primary virtual device running the actual firmware application code (`specte-device::Session`),
one embedded renderer, one shared acceptance suite. Priorities in order: (1) virtual device
consolidation (#279, #278, #288), (2) performance (#266), (3) security (#277), (4) feature
completion (USB, SD, QR #201, keystores, smartcard, recovery), (5) simplification (#280, #228),
(6) future wallet portability after Specter-DIY is complete.

## D13. Fee limit tracked as an issue; never blocks a merge (2026-12-12)

Given 2026-12-12T15:58Z via pane `w16:p51` (#50 `7655116489`): file an issue for the fee limit
(#289), document it (`DIV.no-fee-limit`), and merge; revisit details later.

## D14. Finish Specter-DIY first; scope of this build (2026-12-12)

Given 2026-12-12T15:58Z via pane `w16:p51` (#50 `7655116489`): SeedSigner (and Krux) are not a
priority — finish the Specter-DIY port first (playbook Part 10b and D17 wait; no SeedSigner
spike in this phase). Under this direction and D9, the scope of the Specter-DIY port is
explicitly recorded in `AGENTS.md`: taproot, Liquid (`addasset`, `dumpassets`), and
`set_mnemonic` stay out of this build (`DIV.not-in-this-build`), and playbook parts concerning
other repositories (Parts 04 to 08 and 11) and `tools/rewrite-harness/` are not worked until
the Specter-DIY port is complete.

## D15. Judging files during the block of 2026-12-13; one engine for the simulator (2026-12-13)

Given 2026-12-13T20:21Z, the owner interviewed by the second session (Hermes `w16:p4S`, #50
`7679706499`), for the twelve-hour unattended block of 2026-12-13
(`docs/windows/2026-12-13-unattended-12h.md`), to about `2026-12-14T05:00Z`.

On files that judge or report (D1):

> Yes, until 05:00Z: land them on a recorded decision with both runbook checks run by the session,
> as #339 was today.

On the simulator's engine (#278, #279, #317):

> Way (a): the loopback becomes the only engine and rust/sim is deleted; the two Rust workspaces
> stay as they are.

This authorizes landing retirement C3 (`python/specter_harness/{__init__,device,keywords,serial_board}.py`,
deletion of `python/specter_harness/rust_sim.py`, `tools/supervisor.py`, `tools/ab_report.py`)
and C4 (`rust/sim/` removal) during the block with both runbook checks run by the landing session.
D1 and D9 hold unchanged after `2026-12-14T05:00Z`; a different word reverts any change made under this
entry as one commit.

## D16. One engine: the loopback; rust/sim is deleted (2026-12-13)

Given 2026-12-13T20:21Z, the owner interviewed by the second session (Hermes `w16:p4S`, #50
`7679706499`, section 4), for the twelve-hour unattended block of 2026-12-13
(`docs/windows/2026-12-13-unattended-12h.md`), to about `2026-12-14T05:00Z`. The word is the
one D15 records; this entry is the record of what was done under it (retirement C4):

> Way (a): the loopback becomes the only engine and rust/sim is deleted; the two Rust workspaces stay as they are.

The crate `rust/sim` (`specte-sim`, the Slint window of the first Rust executor) leaves the
workspace of `rust/`: the loopback of `rust/board` (`specte-device::Session`, the real wallet) is
the one engine, and what named the simulator says what is true. The two Rust workspaces stay as
they are. D11 does not change: Slint as a renderer of a later pass stays deferred, not dropped.
D1 and D9 hold after `2026-12-14T05:00Z`; a different word of the owner reverts this as one commit.

## D17. The tests of the tools: the fast ones in every gate, the slow ones in the nightly (2026-12-14)

Given 2026-12-13T20:21Z, the owner interviewed by the second session (Hermes `w16:p4S`, #50
`7679706499`), for the twelve-hour unattended block of 2026-12-13
(`docs/windows/2026-12-13-unattended-12h.md`), to about `2026-12-14T05:00Z`, on #342, the tests
of the tools:

> The fast ones in every gate; the slow suites (the 200-second USB-wire one and the like) in the
> nightly.

and on landing it in the block:

> Yes, until 05:00Z: land them on a recorded decision with both runbook checks run by the session,
> as #339 was today.

This authorizes landing, written by the lane `tools-tests-gate` (an opencode session, coordinator
`w16:p4R`), the step "tools tests" of `tools/gate.sh` (an explicit list of the fast files, each
run alone and judged as unittest says) and the nightly list `NIGHTLY_TOOLS` of
`tools/supervisor.py` (the slow files, `_nightly_tools`) during the block with both runbook checks
run by the landing session. D1 and D9 hold unchanged after `2026-12-14T05:00Z`; a different word
reverts any change made under this entry as one commit.
## D18. The real wallet in every image; one firmware check in the gate (2026-12-13)

Given 2026-12-13T20:38Z, the owner interviewed by the second session (Hermes `w16:p4S`, #50
`7680190870`, item 1, "the firmware's default image"), during the twelve-hour unattended block
of 2026-12-13 (`docs/windows/2026-12-13-unattended-12h.md`):

> The real wallet in every image: the wallet a default feature, the chip's entropy wired whatever the features, one image in the gate (about 839 KB more code; about 613 KB of 2 MiB left).

What it makes, and it stands until a later entry here ends it: `wallet` is a default feature of
`specte-board` (`rust/board/firmware/Cargo.toml`), and `--no-default-features` keeps the recorded
answers where #288 keeps them; the entropy of the chip is wired whatever the features, for the
wallet and for the shuffled PIN keypad; and the step of the firmware in `tools/gate.sh` checks
one image, the default one.

The change to `tools/gate.sh` is a change to a file D1 names, landed on the standing word of
D15 (given 2026-12-13T20:21Z, #50 `7679706499`, item 2), which holds for that block, to about
`2026-12-14T05:00Z`: "land them on a recorded decision with both runbook checks run by the
session". Both runbook checks (the nightly tier and the ladder, on the gated union) are run by
the session that lands it. After the block D1 and D9 hold unchanged, and a different word reverts
what was landed under it as one commit.


## D19. The card host: the list of the card as the legacy shows it; the compiler keeps what a repeat says (2026-12-14)

Given 2026-12-13T20:21Z, the owner interviewed by the second session (Hermes `w16:p4S`, #50
`7679706499`), for the twelve-hour unattended block of 2026-12-13
(`docs/windows/2026-12-13-unattended-12h.md`), to about `2026-12-14T05:00Z`, on #270 (items 1, 2,
3 and 5), and on landing it in the block:

> Yes, until 05:00Z: land them on a recorded decision with both runbook checks run by the session,
> as #339 was today.

This authorizes landing, written by the lane `sd-host-spec-270` (an opencode session, coordinator
`w16:p4R`), the change to the D1 files `tools/compile_spec.py` and `python/specter_harness/spec.py`
that #270 asks for: a repeated entry of a menu keeps its section, its label, its value and the line
of an empty section, under a kind of its own, so that the list of the card host (`sd.select_file`)
is one entry per kind of file and shows the line of the legacy alone where a kind has no file
(`select_file`, src/hosts/sd.py:88-95), in the spec, the spec model and the Rust model, with the
recorded story `sd_host.list_after_save` (`spec/stories/sd_host_v1.json`) reaching the list. D1 and
D9 hold unchanged after `2026-12-14T05:00Z`; a different word reverts any change made under this
entry as one commit.

## D20. What the panel draws is read from the renderer: one generated file, no list kept by hand (2026-12-14)

Given about `2026-12-14T06:57Z` by the owner, in the session `w16:p5H` (an opencode session,
coordinator `w16:p4R`), recorded on #50 `7690409396`, answering the two questions of #279
(`7690283592`):

> i will go with your recomendation. make progress. co-ordinate with the co-ordinator as appropriate via herdr

This decides, for #279: (1) the count of the templates the panel draws completely is read from
the renderer through one generated file, written by a test of the side that draws (the arms of
the builder of the widgets in specte-model and the pixels of specte-render: `port/rendered.json`),
per template the widget types drawn and the rows not drawn; `tools/status.py`,
`tools/gen_port_map.py`, `tools/legacy_map.py` and `tools/supervisor.py` read it and keep no list
of widget types of their own; (2) "rendered completely" keeps its meaning for the verdict of a row
(every widget type of the template is drawn), and the rows not drawn are printed beside the figure.
The word covers the change to the D1 files `tools/status.py` and `tools/supervisor.py` that this
asks for, and nothing else of D1. D1 and D9 hold unchanged otherwise; a different word reverts any
change made under this entry as one commit.

## D21. Align with Specter-DIY; a difference from the device is a known divergence (2026-12-18)

Given on 2026-12-18 by the owner, in the session of the lane `parity/differential-fuzz` (an
opencode session, worktree `specte-rs-fuzz-diff`), recorded on #501, after the survey
`docs/research/experiments/2026-12-18-invalid-mnemonics/README.md` and answering its question
(whether an invalid mnemonic should be allowed with a warning; both messages of the owner are
on #501):

> lets document this and align with the other wallet best practices. we probably want to align with specter-diy and if we ever dont we should make it a known divergence. keep working at this and the remaining todos. commit and push as appropriate and merge as appropriate. work unattended for the next 8 or so hours

This decides, for #501 and #88: (1) an invalid mnemonic (a word outside the list, a count BIP-39
does not know, a checksum that does not verify) is refused as the legacy device refuses it, and no
path of the port accepts one with a warning; (2) the port aligns with the legacy device, and where
it does not the difference is recorded as a known divergence, with or before the change that
makes it (`docs/parity.md`, "Known divergences"), as the divergences recorded under D14 and D16
are; (3) the difference of that kind the port had, `mnemonic-spaces` (#88, line 4), is taken
out: the port reads a mnemonic as the device reads it.

The words "commit and push as appropriate and merge as appropriate" cover the pull requests of
this lane for this work; each lands as D1 says, on a full gate with its evidence on it. Nothing of
D1 changes: no file that judges is touched under this entry. D1 and D9 hold unchanged; a different
word reverts any change made under this entry as one commit.

Done by #502 (this entry, the survey and the record of the full run of the differential tool) and
by #503 ((3): the port reads a mnemonic as the device reads it, and `DIV.mnemonic-spaces` is
closed).

## D22. The parity agent lands its own reviewed pull requests; divergences go to the ledger (2026-12-27)

Given on 2026-12-27 by the owner on #50 (comment 8122445576), resolving the question "D-27" of
Amperstrand/amperstrand-ops #291 (who lands the remediation pull requests of the ten P0 visual
causes of #442), in the session of the lane of #442, the parity agent of these words
(Amperstrand/amperstrand-ops #318, an opencode session):

> Owner decision, 2026-12-27: D-27 resolved. The Specte-RS parity agent is authorized to land
> its own reviewed PRs autonomously under existing D1/#50 integration claims, independent
> review, full exact-union gate and tree-match procedure; no per-PR owner approval needed.
> Land #569–574 sequentially, rebase conflicts (#570/#574), re-gate against current main each
> time, then rerun the full pinned-oracle visual comparison on integrated main and report
> before/after root causes and residuals. D-10: #565 may also land after independent review
> findings are resolved and existing gate procedure passes; no authorization to alter protected
> gate tooling or make visual checks mandatory. Default is alignment with Specter-DIY, not
> pixel-perfect or unconditional parity. Intentional improvements are welcome where justified
> (security, usability, correctness, maintainability); record each deliberate divergence in the
> existing versioned ledger with stable ID, upstream behavior, chosen behavior, rationale,
> evidence/regression tests and affected obligations. Do not silently waive discrepancies or
> relax tolerances to hide defects; distinguish actual fixes from accepted divergences and
> classifier changes. Preserve strict security semantics; escalate material security tradeoffs
> and existing protected decisions. Continue VM/software-first, final consolidated S20/STM32
> qualification under existing hardware authorization. Update canonical repository
> decision/rules documentation through normal reviewed PR so future sessions inherit this
> standing direction; no new parallel policy system. This is owner authorization to proceed,
> not a waiver of review or gates.

The words are the owner's. The "D-10" of these words is the item D-10 of
Amperstrand/amperstrand-ops #291, about #565 (the follow-up comment 8113862432), not D10 of
this file; the "D1" of these words is D1 of this file.

For #442, this decides: #569 to #574 land one at a time, the conflicts of #570 and of #574
rebased, each gated again against the `main` of its moment; then the full pinned-oracle visual
comparison runs on the `main` that has them, and the lane reports what stood before, what stands
after, and why. That comparison is the order of these words; D11, which pauses pixel-comparison
work until a later pass, holds for all the rest.

In general: (1) the Specte-RS parity agent lands its own pull requests under the claims of D1
and #50, and no word of the owner is asked per pull request, when each has an independent
review, the full gate passes on the exact union with `main`, the tree of the merge matches the
gated tree, and the evidence is on it; nothing here gives a pull request that touches a D1 file
a way around the owner's word. (2) the default is alignment with the legacy device, neither
pixel-perfect nor unconditional: an intentional improvement is welcome where it is justified
(security, usability, correctness, maintainability), and each deliberate divergence is recorded
in the existing versioned ledger (`docs/parity.md`, "Known divergences", says where a difference
is recorded; `port/ledger.json`, under "divergences", is the ledger of the port) with a stable
ID, the behaviour upstream, the behaviour chosen, the reason, the evidence or the tests that
hold it, and the obligations it touches. (3) no discrepancy is waived silently and no tolerance
is relaxed to hide a defect: a fix, an accepted divergence and a change of a classifier are told
apart. (4) the semantics of security stay strict; a security tradeoff that matters, and an
existing decision that is protected, go up to the owner. (5) the work stays software-first, in
the VM; the qualification of the S20 and of the STM32 comes last, as one, under the
authorization the hardware already has. (6) nothing here alters the protected tooling of the
gate, and the visual checks do not become mandatory. (7) #565 may also land as (1) says, once
the findings of its independent review are resolved and the gate passes; the words say it of
#565. (8) this entry is the record the owner asked for: a session to come inherits the direction
from this file, and no policy is written beside it; the words are an authorization to proceed,
not a waiver of review or of the gates.

D1, D9, D10 and D21 hold unchanged, and D11 for all but that comparison: this entry says who
may act under them, and how the result is reported. A different word reverts any change made
under this entry as one commit.

Done by #585 (this entry). Under it the agent landed #569 to #574, and #575 to #577 by (1), on
2026-12-28; the comparison before and after is on #442 (comment 8153564928).

## D23. The SeedSigner mode is the owner's exception to D14, landed behind its feature (2026-12-31)

Given by the owner on 2026-12-31 in the session that landed it (Amperstrand/amperstrand-ops
#766, an opencode session on x280), in the words he gave that session (both messages are quoted
on #766, its comment `8262790351` of 2026-12-31): to review, test and merge
the SeedSigner spike another agent had made in a sandbox ("its a spike another agent made to
add a first iteration of seedsigner support. study it, review it and run the prompt. then
commit and merge the work"), then to let it be tried in the browser ("get it to the point
where i can try it out in wasm through github pages"); and, asked where the full gate could
run, "you can either run it on ai-legion or see what it would take to start running this kind
of thing on the ephemeral hp fleets".

(1) D14 keeps its direction — the Specter-DIY port first — and this entry is the one exception
it names: the SeedSigner frontend (the crate `specte-seedsigner` behind the feature `seedsigner`
of `specte-device`, `docs/seedsigner.md`) is in the tree, landed as #642 to #649 on 2026-12-31
with the full gate on every pull request and an independent read, and the browser module
selects it (the pull request of this entry). (2) A build without the feature has none of it;
the firmware is built without the feature unless the owner decides otherwise. (3) Each frontend
keeps its own security policy, and neither stands in for the other's checks: the Specter
session refuses the device's keys by name, the SeedSigner session refuses a PIN, text and every
request of a host, and a request a frontend takes not is refused, never answered. (4) The
SeedSigner mode persists nothing, signs no transaction, and is a mirror, not a fork: nothing of
the upstream is carried into the tree, and a difference from it is a known divergence named in
`docs/seedsigner.md`. (5) The work that follows it — the inventory of `docs/seedsigner.md`: the
PSBT flow, the address verification, the Tools, the persistent settings — is not authorized by
this entry and waits for the owner's word, as D14 says. (6) The full gates of these landings ran
as root on ai-legion on the owner's word in that session; where the gates to come run is the
owner's to choose (Amperstrand/amperstrand-ops #649, the HP).

D1, D9, D10, D12 and D21 hold unchanged. A different word reverts any change made under this
entry with one revert of the pull requests that made it (#642 to #649 and this one); the firmware
carries none of it while nothing enables the feature, which its manifest does not
(`rust/board/firmware/Cargo.toml`).

Done by #650 (this entry).

## D24. The Krux frontend is the owner's second exception to D14, behind its feature (2027-01-01)

Given by the owner on 2027-01-01 in the session of the mission KRUX-MODE-08 (a z.ai chat
session on the sandbox host, `sess_c560e90d`, on the model zai/glm-5.4), in the one message
of that mission: a functional Krux frontend in this repository, made with the method and
the tooling of the SeedSigner campaign, toward "one Rust hardware wallet backend, multiple
interchangeable frontends, multiple hardware targets, common automated qualification
infrastructure"; "Do not claim support merely because a menu entry exists"; "Simulate the
hardware, not the application"; "Use public test vectors, synthetic mnemonics and
disposable regtest wallets exclusively"; "Begin immediately. Continue autonomously for the
full eight-hour window." The mission asked that the campaign be recorded here as a bounded
exception to D14 that weakens neither the priority of Specter-DIY nor the security and
merge requirements. The record of the lane (`docs/krux-campaign.md`) says what was asked and
what was done; the message itself is not in the tree.

(1) D14 keeps its direction — the Specter-DIY port first — and the exception of D23 stays
the first; this entry is the second: the Krux frontend (the crate `specte-krux` behind the
feature `krux` of `specte-device`, `docs/krux.md`) is in the tree of the lane
`lane/krux-frontend-01`, to land by its pull requests under D1 as any other work; the lane
could not push at its commit (no credential on its host) and hands its commits on as a
bundle. (2) A build without the feature has none of it; the firmware is built without the
feature unless the owner decides otherwise. (3) Each frontend keeps its own security policy,
and none stands in for another's checks: the Specter session refuses the device's keys by
name, the Krux session refuses a PIN, text and every request of a host, and a request a
frontend takes not is refused, never answered. (4) The Krux mode persists nothing, signs no
transaction, and is a mirror, not a fork: nothing of the upstream is carried into the tree
(selfcustody/krux is read, never changed), and a difference from it is a known divergence
named in `docs/krux.md`; a feature not built says so on its screen, and nowhere does a menu
entry alone stand for support. The frontend is identified as a Specte-RS frontend, not as an
official Krux firmware distribution. (5) The work that follows it — the signing of a PSBT
and of a message, the multisig and miniscript policies, the encrypted mnemonic and its
storage, the generation of a mnemonic, the tools, the persistent settings — is not
authorized by this entry and waits for the owner's word, as D14 says. (6) The comparison
with the actual upstream is evidence of a mirror and nothing more: not a qualification of
hardware, of the Krux firmware, or of production security, and nothing of this lane presents
simulator qualification as any of them.

D1, D9, D10, D12, D21 and D23 hold unchanged. A different word reverts any change made under
this entry with one revert of the pull requests that made it; the firmware carries none of
it while nothing enables the feature, which its manifest does not
(`rust/board/firmware/Cargo.toml`).

Done by the pull request of the lane that carries this entry (its first pull request, of the
frontend's foundation).

## D25. One behavioural catalogue and one exploration engine for the three wallets (2027-01-01)

Given by the owner on 2027-01-01 as the brief of the mission WALLET-BEHAVIOR-08 (an opencode
session on x280, Amperstrand/amperstrand-ops #829), which asked for eight hours of autonomous
work on this repository, in these words:

> Establish a reusable, predominantly zero-token behavioral discovery, differential testing and
> generative porting framework covering Specter-DIY, SeedSigner and Krux.
>
> The objective is both to achieve full functional support for the three frontend modes over
> time and to produce independently verified comparative research on their workflows and
> security behavior.

The brief asked to extend what exists (the parity methodology of #442, the DRY inventory of
#228, `tools/extract_inventory.py`, `tools/crawl_legacy.py`, `tools/specgen`,
`tools/rewrite-harness`, `tools/krux`, the SeedSigner executors and inventory scripts, the
Robot suites and the story runners), then to establish a versioned machine-readable catalogue
(capabilities and user stories, source symbols and fingerprints, preconditions, configurations
and state transitions, wallet-specific action sequences, observable results, security decisions
and authorization, evidence and coverage, intentional and unexplained divergences), to inventory
the three pinned upstreams mechanically and independently of the Rust implementation, and to
build a common coverage-guided exploration engine with a wallet adapter each. **The brief as this
session received it ends in the middle of a sentence** ("Hypothesis-based and seeded explorat"):
whatever it said after that is not known here and is not recorded here.

(1) The framework is this repository's work like any other: the catalogue (`spec/catalogue/`),
its profiles and its engine (`tools/wallets/`, `docs/wallets.md`) land under D1, each pull
request on its own evidence. (2) D14 keeps its direction and D23 and D24 keep their two
exceptions. This entry opens no feature of a frontend: "full functional support for the three
frontend modes over time" is the objective the framework serves, and the work D23 (5) and D24
(5) hold for the owner's word (the PSBT flow, the address verification, the Tools, the persistent
settings, the signing) waits for it as they say, until the owner gives it. (3) The three upstreams
are read and never changed: a tree is fetched once per host at the pin of its card and read by
AST; no source file of an upstream is copied into this tree, and nothing of it is imported or
run. What the catalogue carries is what the AST reads: the names of its symbols, their
fingerprints, the literals a user reads, the first line of a docstring. (4) A count of the catalogue is not a proof:
a security record is a candidate a rule found; a verdict of the evidence is exercised, named or
unreached, and becomes "verified" only by a comparison of two recordings. (5) Nothing of this
entry is a qualification of hardware, of a firmware, or of production security.

D1, D9, D10, D12, D21, D22, D23 and D24 hold unchanged. A different word reverts any change made
under this entry with one revert of the pull requests that made it.

Done by the pull request of the lane WALLET-BEHAVIOR-08 that carries this entry.
