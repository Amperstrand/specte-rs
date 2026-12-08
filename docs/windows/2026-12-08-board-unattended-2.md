# Unattended window: 2026-12-08, the board window after the mission window (specte-rs)

Written 2026-12-08T23:55Z (clock read in the turn that started the window: 23:36Z).

## Mission

The owner's word, given in the session of the mission window at its closeout, 23:36Z of
2026-12-08: "go. work unattended for 10 hours". The session takes it as the grant of the
mission window (`2026-12-08-mission-unattended.md`), for ten hours from 23:36Z: until
09:36Z of 2026-12-09. If the owner meant less, the word ends it; the board is then left as
the seats board says it is.

What the window is for, in that time:

1. The tree that resulted from the evening's merges (#31, #42, #41), built and run on the
   board: the journeys, the probes, the host command table and the two story suites.
2. The tools of the board as the regression harness of what was fixed: the lock, the export
   on the panel, the `backup` request (#40), and the entry of the custom derivation (#42),
   which report 4 left standing.
3. Evidence for the owner's decision on the profile of the board (#45): what links, and
   what it costs on the board.
4. What a write leaves behind, measured with a second tool (OpenOCD), for every lane that
   writes this board.
5. A phrase of 24 words, on the loopback and on the board.
6. The behavior over hours: runs of the journeys on the image of `main`, whenever the seat
   is free.

The session keeps the worktree `specte-rs-mission-hw` (a new branch from `origin/main` for
this window) and `specte-rs-mission` (detached at `origin/main`, the window notes).

## Grant and its limits (owner, 2026-12-08 23:36Z)

As the mission window's, which stands word for word (its "Grant and its limits"): hardware
permitted on the place `f469-specter-film` alone; a write at `0x08000000` only when the board
does not already run the image; never an option byte, readout protection, fuse, a device of
another project, the shared labgrid configuration, a storage medium of unknown content (no
card goes into the slot), the two `f469-*.service` units of the ccid lane, or
`/tmp/opencode/overnight-stop`; bound recovery (two flashing or boot failures in a row on one
image: the board is left alone, and the host work goes on); commits, pushes and pull requests
on the window's own branches, by explicit path; the window notes and
`docs/coordination/STATUS.md` to `main` as the coordinator's ledger. Merges follow
`docs/coordination/README.md`: gated, the tree compared, the evidence on the pull request.

Still the owner's word, unchanged: a merge (the window gates and evidences; it merges
nothing), the profile of the board (#45), `spec/` and the stories, the files that judge, the
device UI stack, the files of other lanes (`rust/model/`, `rust/crypto/`, `rust/wallet/`,
`docs/playbook/`, `docs/prompts/`).

One thing is new and said plainly: the window may write the board through OpenOCD
(`program <image> 0x08000000 verify reset exit`) as well as through `st-flash`, to measure
what each leaves behind in the debugger's registers. The same address, the same rules, the
same backup before every write.

## State at open (verified 23:36Z to 23:55Z)

- `origin/main` is `cbc6441`. The evening's merges, on the owner's word for the order #31,
  #42, #41: #31 `9bd08b0` (the firmware with the real wallet on the board and the journeys
  that judge it), #42 `2b3ed1c` (the keys of the derivation and numeric keypads; the entry
  of those screens), #41 `dad0090` (a proposal in the theme).
- Open: #45 `proposal/board-profile-s`, the release profile of the board at
  `opt-level = "s"` (one line in `rust/board/Cargo.toml`, the README), gated at `833da5a`,
  waiting for the owner's word. On `main` as it stands the wallet firmware (feature
  `wallet`) links only with `"s"`: 3,680 bytes over at `opt-level = 3`.
- The board runs `12be3b67…` (1,584,852 bytes, `image.crc32 0x577de0e7`): the image of
  `1bb7cf3` of #31 with `opt-level = "s"`, written once at 20:35Z. It is at the PIN screen,
  after a reset, and came up on its own reset at 20:52Z. The place is free.
- The worktree `specte-rs-mission-hw` is on the merged branch `mission/wallet-on-board`, clean.
- Nothing of specte-rs runs on `ai-legion-small`.

## Wake protocol

A wake reads `date -u`, this file's ledger, `python3 tools/lanes.py`, and `/root/bench/SEATS.md`
(the holder of the board). It acts on what is in flight; it opens nothing new after 08:30 UTC
of 2026-12-09, and the window is closed, with the six headings, by 09:30 UTC.

## Ledger

- 2026-12-08T23:36Z open. The state above read; the first window's closeout stands
  (`2026-12-08-mission-unattended.md`, checkpoint 5 and the session's closeout). This note.
