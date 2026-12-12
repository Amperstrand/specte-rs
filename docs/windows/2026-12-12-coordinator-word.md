# The owner's word to the coordinator (`w16:p4R`) on 2026-12-12

What the owner gave the coordinator of the repository on that day, verbatim, and what the
coordinator did with it by 21:20Z. It changes nothing in `docs/windows/2026-12-11-ownership.md`:
the coordinator is the OpenCode session of the worktree `/root/src/worktrees/specte-rs-owner`,
whose pane was `w16:p4N` and is `w16:p4R` since the sixth checkpoint of 2026-12-11. The
durable record of each word is the comment of #50 named beside it; this note is where the
repository keeps it. Every time below was read from a command.

## 1. The direction of 19:42Z

Relayed by the session of pane `w16:p5C` (the pane `w16:p4C` before) to `w16:p4S` and
`w16:p4R` through Herdr; on #50 as the comment `7658548646`. Verbatim:

> **Owner direction update (2026-12-12, relayed by session `w16:p5C` to `w16:p4S` and `w16:p4R` via Herdr):**
>
> Continue the current development direction — latest progress is good (genuine virtual device is the default, all 169 stories pass with virtual storage attached, genuine QR signing demonstrated in three formats).
>
> ### Updated Priority Order
>
> 1. **Fix `DIV.qr-code-drawn-once` (#303).** Implement autonomous time-driven redraws in the shared `specte-device::Session`, using the existing clock abstraction. Desktop (`window`), headless `loopback`, and physical firmware must consume the same mechanism. Verify animated QR signing without explicit screen-refresh requests from the harness (`--redraw never`).
> 2. **Establish explicit QR decoder & fountain resource limits (#305).** Cover declared fragment counts, total payload size, progress allocations, fountain processing, and large clock jumps — directly in `specte-qr-encode` (aligned with lane 14's host bounds) so no caller can trigger OOM or O(tick) fountain hangs.
> 3. **Make the genuine loopback the primary Rust application verification environment (#266, #278, #279).** Build on the successful `loopback-shadow` experiment (#302). Transfer useful unique coverage from Slint before retiring redundant implementation paths. Preserve independent legacy verification.
> 4. **Continue modularizing oversized source files and consolidating duplicated production behaviour (#280, #228).** Prefer cohesive modules, typed interfaces, and existing ecosystem libraries. Do not undertake a broad architectural rewrite.
> 5. **Reconcile historical obligations and verification records with the latest genuine-device results (#145),** without overstating what the passing stories actually prove.
> 6. **Complete remaining user-facing functionality,** particularly persistence, physical peripheral adapters (#136, #137, #57), and security invariants (#144, #149, #59).
>
> ### Standing Constraints
>
> - Keep `embedded-graphics` (`specte-render`) as the primary renderer. Do **not** initiate Slint migration, visual-polish campaigns, or additional wallet profiles.
> - Continue simulation-first development. Do **not** stall on unavailable hardware. Preserve precise verification limitations.
> - Avoid another infrastructure framework or competing implementation. Use the existing coordinator, work units, and integration procedures.
> - Focus on finishing the wallet and removing redundant implementation paths.
>
> ### Non-overlapping coordination split
>
> - **`w16:p4S` (Hermes):** finish & land lane 14 (`device/stepped-clock`, `#299` carry) → **Priority 1 (#303)** autonomous time-driven redraws in `specte-device::Session` (desktop, loopback, firmware) → **Priority 3** genuine loopback as primary Rust app verification environment in `tools/gate.sh` (transferring unique Slint coverage before retiring redundant paths, preserving independent legacy verification).
> - **`w16:p4C` / `w16:p5C` (this session):** claimed **Priority 2 (#305)** (`rust/qr-encode` resource limits & large clock-jump protection, dedicated worktree, no overlap with lane 14 or #213).
> - **`w16:p4R` (OpenCode):** finish `#213` and close superseded `#215` / carried `#299` (once lane 14 lands) → **Priority 4 (#280, #228)** modularization & deduplication (including ecosystem-crate cleanups), **Priority 5 (#145)** obligations/verification record reconciliation without overstating proof, and **Priority 6** persistence, peripheral adapters, and security invariants.

## 2. The word of 21:06Z

Written by the owner in the session of Herdr pane `w16:p51`, in answer to a report that put
one question and three leftovers before the owner; relayed to the coordinator at 21:06Z and
quoted on #50 as the comment `7660059080`. The owner's words, verbatim:

> clean up and fix etc

What follows is the reading of that session (its words, not the owner's):

> 1. The reference tree (the question): the way this lane recommended is the owner's word for it. The oracle is taken from a pristine checkout of fa39eb7, its submodule f469-disco at the commit the superproject names; the tree at /root/src/specter-diy stays as it is. #180 gets that checkout and lands; a red that follows is written on the pull request (D10).
> 2. The leftovers are to be done, not only flagged: #213 lands or closes with the reason; the landings of the second session go through tools/land.sh gate and the second reader, with rust/board/device/ among the sensitive prefixes; docs/coordination/README.md:5 still names w16:p4N as the coordinator.
> 3. A correction to the note of 19:30Z: #215 is not superseded. The body of #286 says #215 holds a larger bank: the count of Robot against a --dryrun count, the identity of the simulator binary (tools/sim_identity.py) and the validation of modes. So it lands rebased after #180, or it closes and what is unique in it is carried into a unit of #166.
> 4. Worktrees with uncommitted work that no lane runs: /root/src/worktrees/specte-rs-rewrite-harness (194 staged entries, last commit 12-05) and /root/src/worktrees/specte-rs-coord (6 dirty entries, last commit 12-07, wallet/core-and-vectors). Bank them (archive, then remove the worktree); never discard.

## 3. The direction repeated at 21:10Z

Relayed by the session of pane `w16:p5C`; on #50 as the comment `7659910489`. Nothing was
withdrawn and the order is the same. One sentence is new, verbatim:

> The architecture is now sufficiently mature.

## 4. What the coordinator did with it

Under the direction of 19:42Z (the priorities 4, 5 and 6 are the coordinator's):

- **Priority 4 (#280):** #309 landed (`f8ed08a`): the commands of the host leave `lib.rs` of the
  model for `host.rs`, the code as it was, and the ledger is written again. The formatting of
  `host.rs` as rustfmt writes it is the next slice.
- **Priority 5 (#145):** #310 landed (`e2c6dfc`): what a tier skips is what its latest run
  skipped. #311 landed (`e604f69`): the run of tier C of 2026-12-12 is in the ledger, beside the
  run of 2026-12-10: every story on the device of the loopback, with the real wallet and a card
  image in every device, 169 of 169, twice, on `e003f7a`. No obligation closes with it: 371 owed
  before and after. The journey of the card says what is true today (#313, in the gate).
- **`clean up and fix etc`:** #213 landed (`e003f7a`). #215 is closed and is no longer called
  superseded: what is unique in it is a unit of #166 (the count of Robot against a dry run, the
  identity of the simulator binary, the validation of modes); the correction is on #215. The
  landings of the coordinator go through `tools/land.sh gate` and `tools/second_reader.py` each
  time; the second reader watches `rust/board/device/` since #307 and `rust/qr-encode/` since
  this change. This runbook names the coordinator of today. The two worktrees no lane ran are
  banked under `/root/handoffs/specte-rs-uncommitted-2026-12-12`, each archive proven before its
  removal, nothing discarded. #299 is closed as carried: #306 landed (`370b7333`).
- **#180:** not landed at 21:20Z. The pristine checkout is prepared by the session of pane
  `w16:p51`; the environment of the gate and the landing are the coordinator's; the word is on
  #180 (the comment `7660059514`).

## 5. What was open at 21:20Z

- #312 (the limits of the decoder, priority 2, the lane of `w16:p5C`): its gate on the `main` of
  today is red for two causes the lane can fix on its branch (the meeting with #306; the ledger
  older than #311). They are on #312 (the comment `7660058648`).
- Priority 6: nothing taken yet. The first slice of persistence (the settings that are not a
  secret) waits for #303, which touches the same session of the device.
