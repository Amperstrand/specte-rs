# Window of 2026-12-12: a second session beside the coordinator (Hermes `w16:p4S`)

A note of what a second session did under the owner's word of 2026-12-12, and of what it
left open. It changes nothing in `docs/windows/2026-12-11-ownership.md`: the coordinator of
the repository is still the session that note names. Every time below was read from a
command, not estimated. The runbook and the wake ledger of the session are on its host,
under `/root/handoffs/specte-rs-hermes-20261212/` (`MISSION.md`, `STATE.md`).

## 1. The owner's word

Given to the Hermes session of Herdr pane `w16:p4S` between 02:40Z and 02:45Z on
2026-12-12. Its first lines, verbatim:

> Specte-rs: complete the product, virtualize the peripherals, and accelerate autonomous
> engineering. ... Continue autonomous engineering for at least 12 elapsed hours, preferably
> 24 hours where resources and authorization permit. Act as the engineering coordinator for
> Specte-rs. ... One authoritative writer to main at a time. Do not duplicate existing active
> work.

The mission text describes the repository of 2026-12-10. Read the tree for what is done,
never the text.

## 2. How the role was read

The coordinator of `2026-12-11-ownership.md` was alive and landing (three merges on the
night before 02:18Z). So the session took the two lines of the word that bind both ways:
one writer to `main`, and no duplicated work.

- The coordinator stays the one that looks across the repository.
- This session is a second session with units of its own, one lane at a time. Each unit is a
  lane started by hand as the runbook says, and lands as a lane's pull request lands (D1):
  the full gate on the union, the evidence on the pull request, the claim of #50 through
  `tools/land.sh`, the tree of `origin/main` compared with the gated tree, the release.
- It starts no gate while another `tools/gate.sh all` runs. It takes nothing the coordinator
  holds. The split is on #50 (comment 7642936849, 03:00:49Z); the coordinator was told in
  its pane at 03:01:00Z and wrote nothing against it.

The owner may say otherwise at any time: one line on #50 or in the pane `w16:p4S`.

## 3. What landed

| Pull request | What | Merged | The gate on the union | What was added by hand |
|---|---|---|---|---|
| #255 | `specte-card` builds for `target_os = "none"`: the filesystem of the card is `rafalh/rust-fatfs` 0.4.0 at the commit `38b3a795`, on the host and on the board alike; `BlockDevice` gains `present`, `acquire` and `release` | `5241627`, 04:51:59Z | PASS, 04:37:32Z: 106 of 106 on the three executors; 2,703 tests of cargo | the host tests of `rust/board` (203 in 14 targets); the story suites with the real wallet and a card, 114 of 114, every card read back |
| #258 | The firmware has the card over the SDMMC slot: a mailbox without hardware in `specte-device`, the driver of the slot on an interrupt executor, the backend chosen at the boot, `sd` reported only when the card answered | `358dbd5`, 05:54:40Z | PASS, 05:40:53Z: 106 of 106; 2,703 | 214 host tests (11 new); the suites 114 of 114 |

- **The image of `main` before #258 did not change with #255**: the reproducible image of
  the tree of #255 and that of `f4fbea2` are the same file (1,324,556 bytes, sha256
  `5d4408143eff7e6beda16df8f605e8f41026056bbabca887318b42afc1d44a65`).
- **The image of `main` `358dbd5`**: 1,373,756 bytes, crc32 `0x4f268111`, sha256
  `e49f77f294c2450524c892fe6e4b231fe4bd759421c1e3bd8cc27d53004c5fe6`, built on ai-legion
  (05:56:36Z, 38.0 s) and on ai-legion-small through `rust/board/tools/second_host.py`
  (ended 05:57:55Z, `the image is the one expected`). The slot costs 49,200 bytes of the
  image; 723,396 remain of the 2 MiB.
- **Nothing ran on a board.** That the real slot is found, read and written is the bench
  list (#39, comments 7645510859 and 7645863997) and waits for the owner's word. At
  02:55Z and at 06:09Z the campaign of the bench held the board (`f469-campaign` and
  `f469-console` active on the second host).
- Filed: #260. `tools/obligations.py:903` reads a capability whose report is an
  expression as named by neither command (`CAP.sd` since #258). The tool judges the work:
  it waits for the owner's word.

The manifests of the two gates are in `docs/coordination/runs/` with this note.

## 4. What the gates taught in this window

- **A pull request that moves a line the ledger cites is refused by the gate**, even when
  it owes nothing more: `tools/obligations.py --check` fails on the citations. The road is
  short: in the worktree of the pull request, `tools/obligations.py --write`; commit the two
  files it writes on the branch of the pull request; gate again. #255 and #258 each needed
  it once (62 and 15 lines).
- **The gate runs no test of `rust/board` (#192).** A change under `rust/board` is green at
  the gate and unproven. The integration of #255 and #258 added, by hand on the merged tree:
  `cargo host-test` there, the tests of the crate of the card, `test_sdcard.py` on the
  loopback, the story suites with a card and `verify_run.py`, the build of the firmware for
  `thumbv7em-none-eabihf`, and the reproducible image compared with the image of `main`.
- **A plain build is no proof of size.** The same tree built in two checkouts of this host
  gave texts 32 bytes apart: a plain build carries the paths it was built at. Compare images
  of `build_image.py`, never sizes of a plain build.
- **One lane at a time.** The plan of the provider refused in bursts five times between
  04:05Z and 05:00Z (`Rate limit reached for requests`, each retried).

## 5. What was in course when this was written

- Lane 3, `review-slide` (the unit 104 of the ledger, `DIV.review-slide-not-felt-by-the-tools`,
  #144): a command for the slide on the loopback and on the simulator, through the gesture
  code of the board; the drag of the mouse in the window of the simulator; a journey that
  reads a review of more than two screens to its last line. Started 05:55:29Z.
- The watchdog of the coordinator (`tools/coordinator_watch.py`) armed on `w16:p4R` at
  03:00:07Z until 14:50Z, and started again at each of its ends: no event by 06:09Z.

## 6. What waits for the owner

1. The board: the image of `main` on the board, and the five stories that save with a card
   (#39). It needs the end of the campaign of the bench.
2. #260, the reading of a computed report by the ledger.
3. What `2026-12-11-ownership.md` already lists: the drafts under D1, the decisions of the
   models and of the record, secret storage on the device.
4. Whether the second session was wanted as a second session or as the coordinator: if the
   latter, one line and it takes the integration point for good.

## 7. A wake of this session

1. `date -u`; read `STATE.md` to its last entry; sweep the logs of its watchers.
2. The last word on #50; `origin/main`; the open pull requests; `herdr agent list`.
3. For a pull request of this session that is ready: `tools/integrate-pr.sh` (in the handoff
   directory), which gates the union and runs by hand what the gate does not; then the
   evidence, `tools/land.sh claim`, the merge after 60 s, the tree compared, the release.
4. One lane at a time, from the `main` of the moment.
5. An entry in `STATE.md`, and a checkpoint on #50 every second hour.
