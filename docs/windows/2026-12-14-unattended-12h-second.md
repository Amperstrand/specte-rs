# The owner's direction for a second unattended block, after the block of 2026-12-13

What the owner gave on 2026-12-13T20:21Z, in the interview by the second session (Hermes
`w16:p4S`), for the time after the twelve-hour unattended block that runs to about
`2026-12-14T05:00Z` (`docs/windows/2026-12-13-unattended-12h.md`). Durable record on #50:
comment `7679706499`. Written by the coordinator (`w16:p4R`).

## 1. The owner's words, verbatim

Under "6. Where the weight goes", last item (#50 `7679706499`):

> - After this block:
> > Another unattended block on the same six priorities.

The six priorities are the six the owner gave for the first block (#50 `7676590330`, quoted
whole in `docs/windows/2026-12-13-unattended-12h.md`, section 2), with the lines that follow
them there: embedded-graphics the primary renderer, no further infrastructure in place of the
product, the coordination split as it stands.

## 2. What this note reads from the line, and what the line does not give

- **When it runs.** It begins when the first block ends, about `2026-12-14T05:00Z`. The owner's
  line names no end. The coordinator reads the block as long as the first one, twelve hours, to
  about `2026-12-14T17:00Z`; that length is the coordinator's reading, not the owner's word, and
  the owner's later word ends it whenever it comes.
- **What it gives.** Work unattended on the same six priorities: the sessions decide what D9
  lets them decide, pass the full gate, and keep driving, with one writer of `main`, a claim
  before each merge, and lanes through Herdr (`docs/coordination/README.md`).
- **What it does not give**, because the owner's words of 2026-12-13 tie them to the first block
  or to the owner's presence:
  - A change to a file D1 names. The word was "Yes, until 05:00Z: land them on a recorded
    decision with both runbook checks run by the session, as #339 was today." (#50
    `7679706499`, section 2). After `05:00Z` such a change waits for the owner's word again,
    as before the first block.
  - The bench. "Both stay virtual until I say I am at the bench." (same comment, section 6).
  - The hour of integration debt: "Tonight inside this block: one hour by the coordinator
    before its next unit." (same comment, section 6) was of the first block.

## 3. State of `main` at the start of the block

`main` at `3cd142ccc8d66544763481326221436950cfa9ba` (#386, 2026-12-14T04:46:13Z), the last landing of the
first block.

- **Priority 1 (limits in the QR encoder, #305):** done (#312); #200 (an ecosystem crate for animated
  UR codes) comes when the QR path comes up.
- **Priority 2 (retirement of the Slint simulator):** done (#361, #362, #366, #373, #381); #278 closed.
- **Priority 3 (extraction from oversized modules, #280):** open slices: `rust/board/device/src/slot.rs`
  (about 670 lines of tests), `rust/wallet/src/psbt.rs`, `rust/crypto/src/sign.rs`, `timed.rs`, `wire.rs`.
- **Priority 4 (the wallet's policy on confirmation screens):** on `main` (#335); the second ask of
  #133 waits for the owner's word.
- **Priority 5 (persistence, peripherals, smartcard, invariants):** #338 S0 to S5 on `main` (#376,
  #380, #384, the second session's); S7 (a key at rest) can be built and proven on the loopback; S6
  (the firmware writes its own flash) waits for the bench and for the owner's answer to question 1
  of `docs/research/2026-12-13-keystore-at-rest.md`; three findings of #338 wait for the owner's word.
- **Priority 6 (simulation first, verification):** the gate has seventeen steps; the fast tests of
  the tools run in every gate (#382), the slow ones in the nightly; the firmware check builds one
  image, the default one, with the wallet (#383). Ladder of the last union of the block: Python model
  0 of 457 stories failed; Rust model 0 refused / 0 differing expectations; open non-passers:
  `gen.046` (spec), `gen.011` and `gen.047` (loopback), 12 under `legacy_sim`; the sweep of the
  369 mutants through the loopback (`crate-replay-weaker`) was not run.
- **Landed in the first block:** #361 to #386 (the coordinator's: #362, #363 to #366, #368 to #370,
  #372, #373, #379, #381, #382, #383, #385, #386; the second session's: #371, #374 to #376, #380,
  #384). Decisions D15 to D19 recorded in it. Issues closed: #305, #341, #342, #354, #356, #367, #270, #278.

## 4. How the owner reaches the sessions, and how they ask

As in the first block: the owner writes to a session in its Herdr pane (`w16:p4R` the
coordinator, `w16:p4S` the second session) or in a comment on #50; a session that needs the
owner's word asks on #50 and goes on with what does not wait for it (D9).
