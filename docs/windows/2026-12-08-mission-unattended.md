# Unattended window: 2026-12-08, the mission window (specte-rs)

Written 2026-12-08T11:10Z (clock read in the turn that started the window; this file at 11:22Z).

## Mission

The owner's brief of 11:10Z: deliver a polished, functional Specter-DIY Rust port, working
autonomously for at least twelve hours, and make each later development cycle faster and more
reliable. Five logical tracks: A the genuine firmware, B simulator testing and UX, C physical
hardware verification, D development tooling, E integration and independent verification. The
first priority is genuine Bitcoin functionality through the `Crypto` seam, then the six user
journeys in the brief's order (recover a key, export xpubs, register a wallet, review a
transaction, sign and export, session and persistence).

The session that writes this file is, for this window, the coordinator of
`docs/coordination/README.md`. Its worktrees: `specte-rs-mission` (detached at `origin/main`,
the gate and the window notes) and `specte-rs-mission-hw` (branch `mission/wallet-on-board`,
the firmware and the board evidence).

## Grant and its limits (owner, 2026-12-08 about 11:10Z)

What the brief says, and what this session takes from it:

- **Hardware, permitted.** "For this mission, autonomous hardware testing is desired on the
  designated Specter-DIY development board. Use only the established development seat and
  synthetic test material." The board is the one on the labgrid place `f469-specter-film`
  (STM32F469I-DISCO, ST-LINK `066FFF505567494867224125`, exporter `ai-legion-small-nfc`).
  On it, unattended: acquire the place, flash a candidate image at `0x08000000` **only when
  the board does not already run it** (the owner's decision of 2026-12-07, IMP-028), reset
  it, wipe its test state (`!wipe`), run stories and console commands, read the framebuffer.
  The owner's words of 2026-12-07 stand under it: the F469 bench board is for specter testing.
- **Never**, in this window as in any other: option bytes, readout protection, fuses, a
  device of another project, the shared labgrid configuration, a storage medium that holds
  unknown data (no card goes into the slot), the two `f469-*.service` units of the ccid lane
  (stay stopped) and `/tmp/opencode/overnight-stop` (stays where it is).
- **Bound recovery.** Two flashing or boot failures in a row on one image: the board is left
  alone, the diagnostics are kept, and the host work goes on. The restore image of the
  legacy firmware is `ai-legion-small:/opt/bench/backups/specter-hil-3380443c.bin` (sha256
  `3380443c…`, 1,517,396 bytes, written with `st-flash write <file> 0x08000000`, then
  `reset run` from OpenOCD).
- **Commit, push, pull requests: permitted** in the worktrees of this window, on its own
  branches, by explicit path; the window notes and `docs/coordination/STATUS.md` go to `main`
  as the coordinator's ledger. Merges follow `docs/coordination/README.md`: gated, the tree
  compared, the evidence on the pull request.
- **Still the owner's word, unchanged by the brief:** a merge of a pull request that changes a
  file that judges the work (`tools/gate.sh`, `tools/supervisor.py`, `tools/status.py`,
  `python/specter_harness/`, the spec and map generators), `spec/` and the stories, the
  device UI stack, publishing, SeedSigner and Krux. Pull requests #25 (touches
  `python/specter_harness/serial_board.py`) and #26 (touches `spec/flows/core.json`) are gated
  and evidenced in this window, not merged by it.

## State at open (verified 11:10Z to 11:20Z)

- `origin/main` is `59ac529` (2026-12-08 04:48 UTC). It carries the real wallet behind the
  `Crypto` seam (pull request #27: fingerprint, xpub, getrandom, listwallets, signmessage,
  slip77, the review and the signature of a PSBT), the simulator's `SPECTER_WALLET=real`, the
  loopback's `--wallet=real`, and the firmware feature `wallet`. The firmware with the wallet
  has never run on a board.
- Open pull requests: #25 `rust/board-on-hardware` (the board run of the port: 97 stories, 92
  pass, 5 skipped on an SD card, 0 fail; `!fb`, the console fixes), #26
  `infra/row-order-view-model` (a rule of the view model; touches `spec/`), #29
  `research/EXP-A-20261208` (EXP-A step 4).
- The board runs the port without the wallet, image `3a15de53…` (852,752 bytes), built from
  `f92c26a` of #25. The place is free. Nothing of specte-rs runs on `ai-legion-small`.
- Other lanes seen live at the open: an OpenCode lane in the worktree `specte-rs-wallet-stack`
  (Herdr pane `w16:p3B`), extending the real wallet to the rest of the host command table
  (`showaddr`, `verify_address`; software only, no hardware); the shared checkout
  `/root/rewrite/specte-rs` holds the uncommitted audit of 2026-12-08 (not this window's).
- The host is near its limits: 15 GB free of 937, the swap full, about 3.9 GB of memory
  available. Builds of this window run with `-j 4` and a private build directory.

## Lanes of this window

| lane | who | paths |
|---|---|---|
| the firmware with the wallet on the board: identity of the image, the timings, the entropy of the chip | the mission session, `specte-rs-mission-hw` | `rust/board/`, `tools/` (new files), `docs/` |
| the artifact queue and the hardware worker | the mission session | `tools/`, `docs/` |
| the gate of the open pull requests | the mission session, `specte-rs-mission` | nothing of its own |
| the rest of the host command table | the lane of `specte-rs-wallet-stack` | `rust/wallet/`, `rust/crypto/`, `rust/model/` |

## Wake protocol

A wake reads `date -u`, this file's ledger, `python3 tools/lanes.py`, and `/root/bench/SEATS.md`
(the holder of the board). It acts on what is in flight; it opens nothing new after 22:30 UTC.

## Ledger

- 2026-12-08T11:10Z open. Worktrees made; `origin/main + #25` merged cleanly into
  `mission/wallet-on-board` except two texts (README, the loopback example), combined by hand.
  The firmware with the wallet built from it: 2,082,228 bytes, sha256 `851b3e10…`, 14,956
  bytes left in the flash.
