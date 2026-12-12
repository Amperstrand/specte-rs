# Window of 2026-12-11: one session owns the coordination of specte-rs

Written 2026-12-11 (clock read in the turn that wrote each stamp) by the session that owns the
coordination of the repository since that day: OpenCode, Herdr agent `specte-rs-owner`, pane
`w16:p4N`, worktree `/root/src/worktrees/specte-rs-owner`. The comments it names are on
https://github.com/Amperstrand/specte-rs/issues/50.

## 1. The owner's word

Given to that session between 09:45Z (when it started) and 10:12Z (its first call) on 2026-12-11,
verbatim:

> take over ownership of the spect-rs project from other sub agents that may have been working on it (check what other agents are reachable via herdr first)

The word names no end: the window lasts until the owner says otherwise. How the session reads it:

- **It is the one coordinator of the repository**, as `docs/coordination/README.md` defines the
  role: it merges, banks, records and looks across. Every other session on the repository handed
  over what it held and starts nothing more (section 3).
- **The rules are those that stood**: `AGENTS.md`, `docs/coordination/DECISIONS.md` (D1 to D8),
  the runbook. A pull request merges when the full gate passes and its evidence is on it.
- **What the word does not give stays the owner's**, as before: the bench and every device action,
  the six files of D1, the rest of what `AGENTS.md` keeps to the owner. The grants of the windows
  before this one are not carried over: the hardware grant of 2026-12-10 ended with that window at
  06:55Z.

## 2. What the takeover did

1. 10:13Z to 10:18Z: `herdr agent list`; the pane of every session on the repository read; the
   handoff directories under `/root/handoffs/` read.
2. 10:19:10Z: `CLOSEOUT` as the first line of `/root/handoffs/specte-rs-next-20261210/STATE.md`,
   the switch that the keeper of the mission `specte-rs-next` names. The keeper (PID 35667) ended
   at 10:20:06Z on that line, by its own rule, after leg 4, and was not started again. Nothing was
   killed.
3. 10:21:33Z: the session of the mission (`w16:p2H`) yielded: comment 7617272610. It closed the tab
   of leg 4 and ended its timer.
4. 10:22:19Z: the notice, comment 7617293028: the word, what follows from it, and every session
   named with what is asked of it.
5. 10:23Z to 10:25Z: the request delivered in the pane of each session: bring what is in hand to
   its next stop, commit and push, stop or name what runs, write one comment of handover on #50,
   end the turn.
6. 10:24:51Z to 10:31:47Z: the handovers on #50 (section 3).
7. 10:36:13Z: the state taken over, checked on GitHub and in the trees: comment 7617662779.
8. `docs/coordination/STATUS.md` written again by `tools/lanes.py`.

## 3. The sessions, and what became of each

Read from `herdr agent list` between 10:13Z and 10:34Z.

| pane | agent | what it held | its handover | what it left |
|---|---|---|---|---|
| `w16:p2H` | Hermes | the mission `specte-rs-next`: its keeper and its legs | yielded, 10:21:33Z | nothing running; `/root/.cargo-target-specte-next` (6.5 GB), now the build directory of this session |
| `w16:p4M` | Hermes | leg 4 of the mission: #184 and #167 in the merge procedure | unit A finished: both merged (`7b4d16f`, `e9002a8`), the claim released at 10:13:29Z, comment 7617183167, `HANDOVER` in `STATE.md` at 10:18:29Z | nothing |
| `w16:p41` | OpenCode | the coordinator of the window of 2026-12-10 (ended): four worktrees, a build directory, a scratch directory, two idle shells | comment 7617540328 (GitHub: 10:31:47Z) | the four worktrees (`-gate-1210` is the gate worktree of this session since), `/root/.cargo-target-specte-coordinator` (7.6 GB) and `/tmp/opencode/specte-coord` (7.5 GB) in quarantine until 2027-01-10, two idle shells (panes `w16:p46`, `w16:p4C`), its own pane |
| `w16:p48` | Hermes | the lanes of the second host (`sig`, `storage`, `storage-infra`, `qr`, `qr2`, `vusb`), the queue worker, the drafts #211 and #213 | comment 7617472581: every claim released, the queue worker stopped at 10:26:24Z | nothing running on either host; the rig `~/specte-virt/` on the second host |
| `w16:p3Y` | OpenCode | the triage lane: the unit of #188, not yet a pull request | comment 7617358856 | the worktree `specte-rs-stale-push` and its build directory (4.1 GB), kept for #188; a gate rig on the second host (4.2 GB) |
| `w16:p3V` | OpenCode | the recovery session of 2026-12-10: the experiment `perf/legacy-tap-poll`, not to merge | comment 7617420051 | the worktree `specte-rs-perf-tap`; scratch under `/tmp/opencode/perf-*` |
| `w16:p3X` | OpenCode | `mission-hw`, parked since 2026-12-10 15:07Z | comment 7617418247: every claim released | nothing running; `~/specte-second-host` on the second host; evidence under `/root/evidence/specte-rs/mission-hw/` |
| `w16:p35` | OpenCode | the research lane: the claim of line 5 of #88 | comment 7617499155: the claim released | three trees it calls ready (`specte-rs-gen030-b`, `specte-rs-review-merge`, `/tmp/opencode/gen030-review-135/wt`), 7.3 GB with their build files |
| `w16:p3W` | OpenCode `specte-rs-port` | the lane rust-anything: no claim, no pull request | comment 7617387863 | three trees (`specte-rs-rust-anything` with its `.venv`; two of merged units); `/tmp/opencode/spike005` |
| `w16:p2G` | Hermes | a mission of another repository | not asked: it is not on this repository | its own |

The table is as of the takeover. What was removed since is in section 8; what the research lane did after
its handover, on a word of the owner in its pane, is there too.

## 4. The state taken over

Numbers from commands between 10:27Z and 10:36Z, on `origin/main` `e9002a8`.

- `main` is `e9002a8` (#167, 10:13:13Z), the tree that was gated (`eca91974…`). No claim stands.
- `tools/status.py` on `e9002a8`: a spec of 111 states, 319 transitions and 18 host commands; 44
  hand-written stories and 57 recorded (gate); 147 of 319 transitions fired (118 of 181 that the
  simulator can test, 65.2 %; 71 need hardware fixtures); 79 of 111 states seen (28 are
  hardware-only); 9 of 18 host commands exercised; the port map 100 `done`, 50 `no test`, 1
  `no ui element`; the legacy map: 47 items, 7 ported, 29 stubbed, 5 specified, 6 missing.
- The last gates, on the trees that landed on 2026-12-11: PASS on each, 100 tests, 100 passed,
  0 failed on each of `spec`, `rust_sim`, `legacy_sim`; 18 Rust test binaries, 2,635 passed
  (`/root/handoffs/specte-rs-next-20261210/STATE.md`, the entries of #184 and #167).
- Pull requests: 142; 133 merged, 5 open and all drafts, 4 closed without a merge. Issues: 57 open.
- The five drafts:
  - #180 (`d0286ed`, merges clean) and #212 (`bd5bd5f`, merges clean): the reference firmware,
    #212 first. The owner's word under D1.
  - #215 (`49ddd61`, conflicts with `main`): the gate refuses the false greens. D1.
  - #213 (`90bb5cd`, conflicts): the alert of an error of the spec model. D1; never run to its end.
  - #211 (`5e78dc3`, conflicts): the signature of the port as the bytes of the legacy. Banked; it
    may not compile; it waits for a lane.
- The board `f469-specter-film`: the image of `main` at `dd3e799` (`14a9c386…`), up, the seat
  free, no whole run of a hold on it. It does not run the `main` of the day: since `dd3e799` twelve
  commits on `main` changed 69 files under `rust/`. The campaign of the bench (`f469-campaign.service` and
  `f469-console.service` on the second host) resets the board and holds its console port.
- Trees (`docs/coordination/STATUS.md`, 10:29Z): 25 worktrees, 2 local branches without one, 11
  branches on the remote, 17 flags. The only trees with uncommitted files: the main checkout
  (1 file: two lines of the claim log in `docs/handoff/hermes.md`, the research wake of
  2026-12-10), `specte-rs-coord` (6 files, four days old) and `specte-rs-rewrite-harness`
  (194 files, six days old).
- Nothing of the repository runs on either host: no gate, simulator, loopback, Robot, lane,
  keeper, watcher or supervisor; the queue worker of the second host is stopped (0 queued,
  0 running).
- The disk of ai-legion: 91 % used, 83 GB free. `/root/.cargo-target-specte-*` is 37 GB together;
  the shared `/root/.cargo-target` is 33 GB.

## 5. What waits for the owner

As the issues and the handovers say. The coordinator prepares each decision and leaves the word
to the owner (`docs/coordination/README.md`, "What the coordinator does not decide").

1. The reference firmware, IMP-001 (#82): #212, then #180. The default proposed on #180 and #82:
   the tree is the reference.
2. The drafts under D1: #215 and #213; and #192 (the gate runs no test of `rust/board`).
3. The decisions of the models and of the record: #149, #189, the rule proposed on #177, #150,
   #69, #122; and #220 and #221, which touch files that judge.
4. Two merges of 2026-12-10 changed a file of D1 on a word given to another session, each quoted
   on its pull request: #191 (`tools/gate.sh`, on the word of about 19:10Z to `w16:p2H`) and #173
   (the waits of the harness, on the word of 21:35Z to the recovery session). The coordinator of
   that window flagged them on #56. The owner confirms them, or asks for a revert.
5. The bench: the campaign of the bench (Amperstrand/conwrt-bench#171; its stop switch is
   `/tmp/opencode/overnight-stop` on the second host), and after it the whole run of the image of
   `main` on the board (95 minutes; owed since #184). No device action without the owner's word.
6. The cleanup of what is not plainly dead: the two trees with uncommitted files, the 14 local
   branches that are on no remote (#56), the build directories, and the processes that belong to
   no session on the repository (`bitcoind -regtest` on 18553, `Xvfb :99`, two `opencode serve`
    and one suspended `opencode` of 2026-12-05, the virtual card of the bench). Since the checkpoint
    of 11:45Z: `/root/.cargo-target-specte-triage-stalepush` (4.4 GB) is free, and the lane that
    made it allowed its removal when #188 landed.
7. The third row of line 5 of #88 (`signmessage`): designed, not begun; the design is on #88
    (comment 7618815147). It is written in `python/specter_harness/spec.py`, one of the six files,
   as #128 and #131 were. One word for the row, or for the rows of that line, starts it; one fresh
   session does it in one pull request.
8. #224: the screen of the file selection lists the wallets in both models where the legacy lists
   the saved key files. The change is in `python/specter_harness/spec.py` and
   `tools/compile_spec.py`: the owner's word, like #149 and #189.
9. The research wake. The job `specte-rs-research-wake` of the Hermes cron is enabled still (every
   day at 06:40, the next on 2026-12-12; the run of 2026-12-11 ended in `error`; it reads in the
   main checkout, and the two lines of the claim log that are uncommitted there are its work of
   2026-12-10). Under section 7 it is the one wake that is left. The owner says whether it stays
   or is disabled.
10. #228, the inventory of what is duplicated: the defaults it proposes and whether they have the
    word (`tools/land.sh` in the repository; `docs/handoff/hermes.md` closed into the runbook; an
    index of the handoff directories; one draft by decision for the gate). And `Land early` in
    `AGENTS.md`, a rule for every session that the coordinator wrote on the owner's word: the owner
    amends it, or says so and it goes.
11. #179: the order in which the stories get a real implementation, now that the replay of the 117 is
    on `main` (#231). The recommended default is on #179 (comment 7623109876): first the twelve
    stories that are the only witness of 8 of the 12 mutants that only the counter of stand-ins sees.

## 6. Next, in order

The plan of the session. The owner may re-order it; each unit lands by the rule of D1 or waits,
as said in section 5. What landed is in section 8.

1. This note, the handover (`docs/handoff/hermes.md`), the pointer of the runbook, and the ledger:
    one pull request of documents. **Landed: #222, `0b5a7a1`.**
2. #188 (`spec/seven-more-stale-pushes`): what the head lacks is what a run of the head writes
   (the port map, the ledger, the legacy map); then the gate, the pull request with its evidence,
   the claim, the merge, the release. **Landed: #223, `0ed9aed`; #188 is closed.**
3. Unit B of the mission, on the direction the owner gave `w16:p2H` on the morning of 2026-12-11
   (comment 7614480460: "see if there are things that you can simplify or deduplicate so that we
   get a more unified direction for the project"): a section `Land early` in `AGENTS.md`; the
   inventory of what is duplicated as an issue, every count from a command; one pull request with
   only what needs no decision.
   **Landed on 2026-12-11: the section is in `AGENTS.md`; the inventory is #228 (four groups, each
   with a recommended default and whether it needs the owner); nothing needed no decision, so the
   pull request of documents is all (#229).**
4. Hygiene by content: the trees and the branches that a handover calls ready and whose content is
   on `main`; never one with uncommitted files or a process. The build directories wait (section 5).
   **Done for what a handover had called ready by 11:41Z** (section 8).
5. Unit C: the finding of #179 (92 of 117 mutants killed through a stand-in). Unit D: #137, the
   Card seam. **Unit C landed on 2026-12-11: #230, `efdb3ee` (the lane `specte-rs-kills-standins`,
   started by hand: the 117 named, one row per kill, the tool and its tests, the note), and #231,
   `31c77d6` (the replay of the 117: 92 through a stand-in, 12 by the stand-in alone, the table by
   story). What stays the owner's: the order of the stories, on #179. Unit D is not started: it is
   the next unit, a lane of its own, and its proof on the board is the owner's.**
6. The units the virtualization lane named next: #200 (the encoder's limit of 213 bytes) and the
   card as a host (the brief `sdhost`, built on #172).
7. #226, found by the ladder of #223: which model departs from the legacy after `addwallet` on the
   screen of a wallet. A lane reads the legacy first; the owner's word only if the spec model is
   the one that departs.

## 7. The wake protocol

- One coordinator, this session. Nothing wakes it and nothing replaces it: no supervisor, no
  keeper, no watch runs. A lane is started by hand, in a worktree of its own, when a unit needs
  one, and closes when its pull request merges (D2).
- A wake is the five steps of the runbook ("A wake"), then the claim of the integration point on
  #50 before each merge, and the release after it.
- The worktrees of the coordinator: `specte-rs-owner` (its checkout) and `specte-rs-gate-1210`
  (the gate worktree, taken over from `w16:p41` and re-pointed to the `main` of the moment).
- The build directories of the coordinator, one by checkout as the runbook says (decision 8):
  `/root/.cargo-target-specte-next` for the gate worktree (taken over from the mission), and
  `/root/.cargo-target-specte-owner` for its own checkout (copied on 2026-12-11 from the build
  directory of the triage lane).
- A checkpoint goes here and in the claim log of `docs/handoff/hermes.md`.

## 8. Checkpoints

- **2026-12-11T10:36Z, the takeover.** Eight sessions handed over; nothing of the repository runs
  on either host; no claim stands; `main` at `e9002a8`. Sections 4 and 5 are the state of that
  minute.
- **2026-12-11T11:45Z, the first units landed.** Read between 11:41Z and 11:44Z. `main` at `f8525b8`; no claim; no lane works;
  nothing of the repository runs on either host.
  - Landed, each on a green gate on the union, with the tree of `main` compared with the gated
    tree: #222, the record of the takeover (`0b5a7a1`, 10:47:03Z); #223, the unit of #188
    (`0ed9aed`, 11:33:20Z; #188 closed); #225, the records of #128 and #131 (`f8525b8`,
    11:40:30Z), made by the research lane `w16:p35` on a word of the owner given in its pane
    after its handover. The lane stopped after it.
  - #223: the nightly tier 60 of 60 on each executor. The ladder exits 2 on the head and on the
    parent `0b5a7a1`, the same tier on both, and the lines are the same (53 expectations, 137
    fields of the snapshots): the change moved nothing between the models. Both runs are beside
    the note of #172, in `docs/research/experiments/2026-12-11-ladder-after-the-storage-seam/`.
  - Filed: #224 and #226, and what #188 adds on #124. The design of the third row of line 5 of
    #88 is on #88 (comment 7618815147).
  - Hygiene by content: seven trees and four local branches whose content is on `main`
    (`specte-rs-gen030-b`, `specte-rs-review-merge`, `/tmp/opencode/gen030-review-135` with its
    worktree and its scratch, `specte-rs-legacy-reboot`, `specte-rs-gate-legacy-map`,
    `specte-rs-stale-push`, `specte-rs-records-128-131`). Worktrees 25 to 19. The build
    directories are all still there: 41.5 GB in ten (`/root/.cargo-target-specte-*`); `-next`
    and `-owner` are in use.
  - Numbers (`tools/status.py` on `f8525b8`): 153 of 319 transitions fired (124 of 181 that the
    simulator can test, 68.5 %); 81 of 111 states seen; 9 of 18 host commands; the port map 101
    `done`, 49 `no test`, 1 `no ui element`. Pull requests: 145; 136 merged, 5 open drafts (the
    same five), 4 closed without a merge. Issues: 58 open. The disk of ai-legion: 91 % used,
    86 GB free.
- **2026-12-11T11:58Z, Unit B landed.** `main` at `a23f842` before it; no claim; no lane works; nothing of
  the repository runs on either host.
  - `AGENTS.md` has the section `Land early`: the owner's direction of the morning as a rule of the
    repository, in six lines. It is a rule for every session, written by the coordinator on the
    owner's word quoted in its first line: the owner amends it, or says so and it goes.
  - #228 is the inventory of what is duplicated: the tools and scripts that start, watch or land the
    work of other sessions (seven, none running); the places where status is written by hand (six in
    the repository and three outside, besides #50); the pull requests that overlap (three pairs among
    the five drafts). Each with a recommended default and whether it needs the owner. Nothing was
    removed for it: no duplicate was found that needs no decision, except what section 8 of 11:45Z
    already removed by content.
  - What #228 asks the owner: one land script in the repository in place of four outside it (no word
    needed); the closing of `docs/handoff/hermes.md` into the runbook (a word: `AGENTS.md` names the
    file); an index of the three handoff directories of specte-rs under `/root/handoffs/` (a word:
    they belong to sessions); one draft by decision for the gate (#180 and #212; a word: D1).
  - The manifest of the gate of #227 is committed (`docs/coordination/runs/`).
- **2026-12-11T14:13Z, the fourth checkpoint.** `main` at `31c77d6`; no claim; no lane works; nothing of the
  repository runs on either host.
  - Landed, each on a green gate on the union, with the tree of `main` compared with the gated
    tree: #229, the section `Land early` and the inventory #228 (`06871e5`, 12:04:28Z); #230, Unit C
    (`efdb3ee`, 13:42:13Z); #231, the replay of the 117 (`31c77d6`, 13:58:56Z). Seven pull requests
    landed on 2026-12-11 by the coordinator, each on that road.
  - The lane `specte-rs-kills-standins` (`w16:p4P`) was started by hand at 12:13Z for #230, by the
    procedure the runbook now has ("Starting one lane by hand"). It claimed on #179 at 12:19Z,
    opened a draft at 12:37Z, said ready at 13:33Z and stopped at 13:34:00Z. Its worktree is
    removed and its tab is closed.
  - The runbook has two sections more: "Starting one lane by hand" and "The end of a lane". The
    second answers a question of the owner, asked through the research lane `w16:p35` at 13:22Z:
    after each merge the coordinator tells the lane whether anything more is wanted of it; the
    lane does not guess, and the owner does not have to ask. `w16:p35` was told "close" at 13:23Z.
  - Unit 5 of the mission: one comment on #54 (7619996882, 12:10:47Z) with the state of the two
    waits. #187 and #172 are merged; the image of the board (`dd3e799`) has the first and not the
    second, and is 17 commits behind `main`; both waits are one run of the two story suites on the
    board from a new image of `main`, about 95 minutes, which waits for the owner's word (section 5).
  - #179 has the word that needs the owner, with a recommended default (comment 7623109876).
  - The manifests of the gates of #229, #230 and #231 are committed (`docs/coordination/runs/`).
  - Hygiene: the worktree, the branch and the tab of the lane; the scratch of the replay (150 MB).
    Worktrees: 16 (19 at the checkpoint of 11:45Z; the tree of the lane is one of the three that
    went).

- **Fifth checkpoint (15:02Z, `main` at `a7e5599`):** owner's interview (~14:30Z, two rounds, all
  recommended defaults) recorded on #50 (comment 7624241641) and on each issue (#179, #180, #212,
  #215, #213, #211, #54, #228, #88, #224, #124, #56).
  - **Landed:** #232 (fourth checkpoint, `59131c5`, 14:20:53Z) and #212 (D1 word: `legacy_commit`
    moved to `fa39eb7`, `a7e5599`, 15:01:00Z).
  - **#180 held on one remaining item:** on `a7e5599` + #180, `tools/test_oracle_identity.py`
    passes (18/18), and `tools/oracle_identity.py` exits 1 only because `/root/src/specter-diy`
    has submodule `f469-disco` at `6388913-dirty` instead of `ada1de2` (comment 7624553955 on #180).
    Held until the owner cleans `f469-disco` or approves excluding it.
  - **Actions completed under the owner's words:** Hermes cron `specte-rs-research-wake`
    (`09ef0643d3cf`) paused at 14:50:30Z; free build directory
    `/root/.cargo-target-specte-triage-stalepush` (4.4 GB) removed.
  - **Active lane:** `card-seam` (Unit 4, #137, `model/card-seam`, pane `w16:p4Q`, running since
    14:29Z).
  - **Next:** this docs PR (`AGENTS.md` lane-end line, `tools/land.sh`, closing `hermes.md`,
    handoff index, manifests of #232 and #212), board image build + run when `f469-specter-film`
    frees, digest of open decisions, then lanes one at a time (#179 twelve stories, #88, #224, #124).

- **Sixth checkpoint (18:50Z, `main` at `7328b47`, coordinator `w16:p4R`):** autonomous product
  completion and ecosystem alignment phase started from `41f2106`.
  - **Landed:** #235 (`model/card-seam`, `7328b47`, 18:46:08Z, tree `4fa05a74` == gated union
    `97fba502`). Gate PASS: 104/104 `spec`, 2,648 Rust tests, 104/104 `rust_sim`, 104/104
    `legacy_sim`, `gen_port_map --check` 101 done / 49 no test / 1 no ui element. Manifest
    committed as `docs/coordination/runs/2026-12-11T18-28-15Z-gate-97fba50.json`. Completed lane
    worktree `specte-rs-card-seam` and local branch `model/card-seam` removed.
  - **Fresh reproducible firmware baseline (`7328b47`, `--features wallet`, `opt-level = "s"`):**
    `specte-board.bin` = **1,862,716 B** (`text` 1,862,628 B, `data` 84 B, `bss` 8,320 B;
    234,436 B free of 2 MiB flash; `crc32 = 0x477ee259`, `sha256 = 70655857…`, built in 42.2 s).
  - **Bounded upstream research completed (A–D, read-only):**
    - A (QR/UR): `qrcodegen-no-heap` 1.8.1 (MIT, local cache, used by `gm65-scanner`) for #200;
      `foundation-ur` 0.5.1 (MIT, Passport 2) for #201 (reject `foundation-urtypes` GPL-3.0-or-later).
    - B (Storage): `rafalh/rust-fatfs` `master` rev `38b3a795` (MIT, `no_std + alloc + lfn`) over
      `embassy-stm32` 0.6.0 4-bit `SDIO` (`PC8..12`, `PD2`, `PG2`, `DMA2_CH3`) with BPB validation
      and raw+MBR support (`embedded-sdmmc` disqualified on read-only LFN / no rename / no raw / no FAT12).
    - C (Security): concrete hardening units for `Model.vars` plain-`String` secret cleanup,
      `ZeroizingSecretKey` + `zeroize_stack`, `RealCrypto::sign` fail-closed pending invalidation,
      lock checks on `rename_wallet`/`remove_wallet`, and RNG volatile clear + CRNGT + SHA-256
      conditioning.
    - D (Duplication & runtime data): `rust/model/spec.json` is 672,978 B; runtime-only minified
      representation (dropping `stories`, `test_mnemonic`, `source`, `example`) is 137,399 B
      (**535,579 B / 79.6% reduction**); `base64` 0.22.1 and `png` 0.18.1 are already in
      `rust/Cargo.lock`.
  - **Next (sequential, small independently landable PRs):**
    1. This PR: permanent ecosystem-first engineering policy in `AGENTS.md`, gate manifest of #235,
       checkpoint 6, `STATUS.md`.
    2. Replace custom Base64 (`rust/crypto/src/base64.rs` -> `base64` crate, `no_std + alloc`).
    3. Consolidate PNG generation (`rust/sim/src/png.rs` + `rust/board/render/src/png.rs` -> `png` crate on host).
    4. Replace custom QR encoder (`qrcodegen-no-heap`, #200, ZBar + ZXing verified).
    5. Remove development data from embedded firmware (#217, runtime-only spec).
    6. Security hardening (plain-`String` secret cleanup, `ZeroizingSecretKey`, fail-closed pending tx, lock guards, RNG hardening).
    7. Foundation-compatible UR / animated QR communication (#201).
    8. Genuine embedded FAT storage (`rust-fatfs` `no_std` + STM32 SDMMC).
    9. Hardware-faithful interactive simulator (`embedded-graphics-simulator` over `specte-device`).
    10. Physical USB transport adapter, Bitcoin simplification, and permanent Sparrow regtest regression.

- **Seventh checkpoint (23:55Z, `main` at `5cd156f`, coordinator `w16:p4R`):** nine pull requests
  landed since the sixth, each on a green gate on the union, with the tree of `main` compared with
  the gated tree.
  - **Landed:** #236, the policy of `AGENTS.md`, the manifest of #235 and the sixth checkpoint
    (`af9d7e2`, 20:52:20Z); #237, the base64 of the wire from the `base64` crate, #74 (`6586f15`,
    21:04:20Z); #238, the PNG files of the evidence from the `png` crate (`cfab932`, 21:16:19Z);
    #239, the firmware embeds the part of the spec it reads at boot, #217: 531,600 bytes of the
    flash back (`e8006e6`, 21:33:20Z); #240, the QR encoder of the widget rows from
    `qrcodegen-no-heap`, #200 (`e62ec2a`, 21:47:02Z); #241, the `signmessage` row of #88, under the
    word of comment 7624258956 (`b93b3c5`, 22:00:09Z); #244, the finding of #124 (`a2a56b0`,
    23:24:58Z); #245, the row of #224 (`f65bda0`, 23:43:43Z); #246, the loopback run replayed on
    the stories it took (`5cd156f`, 23:51:15Z).
  - **Item 6 of the owner's words is done:** the three rows under D1, each in one pull request.
    For #244 and #245 two fresh sessions were started by hand, each alone in its own worktree, with
    one pull request each; both ended when their pull request was in.
  - **Item 1, the first unit of #179:** #242 (the spec model draws the line of the policy on the
    screens of a wallet, and two corrections to the ledger) and #243, on #242 (the screen event of
    the model carries the line; three stories expect it on ten steps; the firmware stops embedding
    the comments of the reader). Both gated PASS; both are drafts that wait for the word. The
    digest is on #179 (comment 7635658427), with two questions for the nine recorded stories left.
  - **Ten digests of the decisions still open** were posted on their issues, with an index on #50
    (comment 7633857322).
  - **Images:** after #241, with the wallet 1,335,492 bytes and without it 476,080; after #245,
    1,342,356 and 483,856. The step of #245 is code of the Rust model for the list of the saved key
    files (6,504 and 7,400 bytes of `text`); it is said on #245 and on #224, since no gate holds a
    budget of size.
  - **What the gates taught in this stretch:**
    - A pull request that makes a story prove rows moves `port/map.json`, and nothing writes it but
      a gate run. The road is: the gate; `tools/gen_port_map.py` in the worktree of the gate; then
      `tools/legacy_map.py --write`, which reads the port map; then `tools/obligations.py --write`,
      which cites the lines of both; then the gate again. #244 took three runs (the third for a
      ledger not written again after the map: the coordinator's miss), #245 two.
    - Two tests of `tools/test_run_stories.py` were red on `main` from the landing of #241, and no
      gate runs that suite: fixed by #246.
    - The branch of #245 was rebased on `main` after #244 landed, and the push that publishes a
      rebased branch replaces the head before it. Nobody asked for that; a branch that needs `main`
      gets a merge from here on.
  - **Hygiene:** the worktrees, the local branches and the build directories of the three lanes
    whose pull requests are merged (`specte-rs-guard-name`, `specte-rs-select-files`,
    `specte-rs-signmessage`): removed, 8.2 GB. Worktrees 21 to 18. Not this coordinator's, and left
    for the owner: `/root/.cargo-target-specte-rs-card-seam` (4.3 GB; the lane `card-seam`, whose
    #235 is merged) and `/root/.cargo-target-specte-rust-anything` (3.4 GB; the worktree
    `specte-rs-rust-anything`, parked). The disk of ai-legion: 93 % used, 70 GB free.
  - **Numbers** (`tools/status.py` on `5cd156f`): 157 of 319 transitions fired (128 of 181 that the
    simulator can test, 70.7 %); 83 of 111 states seen (74.8 %); 9 of 18 host commands; the port map
    102 `done`, 48 `no test`, 1 `no ui element`; 166 stories (50 written by hand, 57 recorded in
    the gate tier, 59 recorded edges in the nightly tier).
  - **What waits for the owner:** the word on #242, then #243; Q1 and Q2 of the nine recorded
    stories on #179; the word on #180 (digest 7633814281); whether #124 and #224 close as they are;
    the board run, when the seat `f469-specter-film` frees.
  - **Next:** #243 rebased and landed when #242 has its word; #215, which conflicts with `main` in
    `tools/gate.sh`, in its own lane after #180; then the units after the sixth checkpoint that are
    not landed: the hardening of the secrets of the model, the UR codes (#201), the storage on FAT.

- **Eighth checkpoint (06:30Z 2026-12-12, `main` at `ab1d1ac`, coordinator `w16:p4R`; the numbers
  are of the tree of `837f527f`, which is the same code):** nine pull
  requests of the coordinator landed since the seventh, each on a green gate on the union, with the
  tree of `main` compared with the gated tree; two of a second session landed beside them.
  - **A second session works beside the coordinator**, under the owner's word of 2026-12-12 (Hermes,
    `w16:p4S`; its notice on #50 is comment 7642936849, 03:00Z). The split it states and the
    coordinator kept: the coordinator stays the one who merges, banks and looks across; the second
    session takes units of its own, one lane at a time, and lands each as a lane's pull request
    lands (the full gate, the evidence, the claim of #50, the tree compared). One gate runs at a
    time on the host; the claim stays the one writer. It took #136, the card on the board, and
    ledger unit 104 (#144, the slide of the review on the simulator and on the loopback). Its own
    note is `docs/windows/2026-12-12-second-session.md` (#261).
  - **Landed by the coordinator:** #248, `mktemp -d` checked in the nine tests of the gate's steps,
    #233 (`ba205af`, 00:14:38Z); #249, the alert of BIP-85 says Mnemonic or Data, #208 (`e28420d`,
    02:10:21Z); #250, the lock refuses every request and the model wipes the secrets it holds
    (`b0b2348`, 02:17:42Z); #251, the signer grinds the nonce as the legacy does, #181 (`929160e`,
    03:27:59Z); #253, `tools/regen.py`: the generated chain in one order, #214 (`936acd0`,
    03:32:56Z); #252, the crate `specte-qr-encode`, on `ur` 0.5.2, the first step of #201
    (`d005897`, 03:38:13Z); #254, one secp256k1 context for the session, 19,296 bytes of the flash
    back (`f4fbea2`, 03:42:30Z); #259, the code of the signed transaction on its alert, a function
    of the clock, the second step of #201 (`6ae0703`, 06:01:54Z); #257, the numeric screens refuse
    an account number and an index of BIP-85 from 2^31 on, #197 (`837f527f`, 06:06:44Z).
  - **Landed by the second session:** #255, the card of the board in `specte-card` for
    `target_os = "none"` (`5241627`, 04:51:59Z); #258, the firmware has the card over the SDMMC slot
    of the board (`358dbd5`, 05:54:40Z). The proof on the board waits for the owner's word (#39).
  - **Images of `837f527f`** (`rust/board/tools/build_image.py`, toolchain 1.100.1): with the wallet
    **1,401,140 bytes** (text 1,401,052, data 84, bss 10,248; 696,012 free of the 2 MiB), without it
    **563,584 bytes** (text 563,496, data 80, bss 9,688). At the seventh: 1,342,356 and 483,856.
    What moved them: the card over the slot (#258), and the encoders of the code in the firmware
    (#259: 24,360 bytes with the wallet and 26,104 without, for a path no device reaches yet),
    against the 19,296 bytes #254 gave back. No gate holds a budget of size.
  - **Numbers** (`tools/status.py` on `837f527f`): 113 states, 330 transitions; 160 of 330 fired
    (130 of 187 that the simulator can test, 69.5 %); 85 of 113 states seen (75.2 %); 9 of 18 host
    commands; the port map 106 `done`, 46 `no test`, 1 `no ui element`; 169 stories (53 written by
    hand, 57 recorded in the gate tier, 59 recorded edges in the nightly tier). The gate tier is
    109 tests on each executor (106 since #246). The ledger: 363 owed (354 open, 9 in course), 133
    work units; #257 takes 5 and closes 3, said in full on #257. Pull requests before the two of
    the checkpoints (#261, #262): 176; 165 merged, 7 open (the six drafts and #256), 4 closed
    without a merge. Issues: 60 open.
  - **Built and waiting for the word: #256 (#182).** The answer to `sign` carries the maps the
    legacy answers with: the 13 transactions of the proof of #182 byte for byte. The `sign` example
    of the spec and the oracle disagree on the witness UTXO; the digest with four questions is on
    #182 (comment 7645714981). The draft #211 has its own #182.
  - **What the gates taught in this stretch:**
    - The obligations ledger cites lines. A pull request that moves a cited line, by itself or by a
      merge of `main`, fails the gate on `obligations --check`. The ledger is written again in the
      branch of the pull request, then the gate runs on the new union (#250, #254, #256, #257,
      #259).
    - A pull request that adds stories walks the whole chain, in two gates (#257): the gate for the
      evidence; `tools/gen_port_map.py` from it; the journal of the stand-ins recorded again
      (`tools/obligations.py --write --journal`); `--accept-additions` where the ledger grows, said
      in full on the pull request; the gate again. `tools/regen.py` (#253) holds the order. A lane
      that may not touch a dated directory leaves the journal to the coordinator.
    - A gate that passed is worth nothing once `main` moves. #259 passed on `main` `5241627`, #258
      landed meanwhile, and the union was gated again after a merge of `main`.
  - **Hygiene:** the worktrees, the branches and the build directories of the lanes whose pull
    requests are merged are removed. Worktrees on the host: 20 once the one of this pull request is
    gone (18 at the seventh). Of this coordinator: the gate, `specte-rs-owner`, the draft of #242
    and `specte-rs-psbt-strip` (#256). The disk of ai-legion: 93 % used, 67 GB free.
  - **What waits for the owner:** the word on #242, then #243; Q1 and Q2 of the nine recorded
    stories on #179; the word on #180 (digest 7633814281); the word on #256 (#182); the board run;
    the five questions of #59; whether #233, #208, #181, #214, #197, #124 and #224 close as they
    are (their pull requests say `Refs`).
  - **Next:** #201, the path of the signed transaction on a device and the driver of its animation;
    #132 and the notes of #84 that need no word; #216 and #176, whose designs go to the owner as
    digests first (the spec model of Python is D1); #243 by a merge of `main` when #242 has its
    word. The rows 2 to 4 of #59 are on `main` since #108 (`9beb203`); its nits and its five
    questions, the conditioning of the seed material among them, are the owner's.

- **Ninth checkpoint (14:30Z 2026-12-12, `main` at `0b49b97`, coordinator `w16:p4R`):** nine pull
  requests of the coordinator and four of the second session (`w16:p4S`, Hermes) landed since the
  eighth checkpoint (`c4a912e`), each on a green gate on the union with `origin/main^{tree}`
  compared to the gated tree.
  - **Owner's words of 2026-12-12 recorded verbatim with provenance:**
    1. **13:43Z, relayed by pane `w16:p51`:**
       > tell the co-ordinator to do what it recomends for 192 so that we are not blocked and so that we can continue to make progress. also ask it to prioritize reviewing and merging things into main so that branches dont keep falling behind. its ok if we introduce breaking things into main since we can always clan up later
       - Authorizes #192 option A (D1, digest `7633813200`; landed as #284) and sets review/merge
         into `main` ahead of starting new units (unblocked #256 on the oracle-bytes default of
         #182). D1 still requires a passing gate and explicit owner authorization for other D1 files.
    2. **~13:55Z, given in session to `w16:p4S` (Hermes), quoted on #50 (`7652789698`):**
       > we dont care about pixel perfect and in fact we dont even care too much about the visual stuff for now. that can always be perfected later where we do a/b visual comparisons and then define some tests about what needs to be visible etc. i think over optimizing for this now is not a priority and may cost us a lot of time whereas doing it later is likely to be easier
       - Pauses visual polish, spacing, typography, and pixel-comparison work until a later pass.
    3. **14:14Z, owner convergence steering direction (converge, simplify, finish), relayed via
       `w16:p54` and recorded on #50 (`7653074136`):**
       - Primary milestone: human-operable physical signer end to end. P0 order after #256 and #192:
         (1) one consolidated physical SD acceptance campaign on #39 (when authorized) while
         preserving virtual SD/Sparrow regressions (`#272`/`sparrow_card.py`); (2) complete genuine
         virtual QR import+export workflow (#201); (3) resolve critical signing/authz/input-boundary
         items (#277 owner decisions + one-reading fix, #144 review completeness + Confirm-before-scroll
         policy, #149); (4) land #266 simulation-first optimizations (`w16:p4X`) and broadcast usable
         commands (`--pacing events`, PR B, D1-proposed `serial_board.py` PR C). Every new unit
         answers the 5 scope-drift questions; active workstreams are classified at integration points.
    4. **14:28Z (given before 14:24Z), relayed by pane `w16:p51`:**
       > it has also been decided to focus on embedded graphics for now and get back to slint or other things later since that should simplify things and speed up development
       - Settles the headline of #279: build on `specte-render` (embedded-graphics) now; Slint is
         deferred, not dropped.
    5. **14:34Z, standing direction, relayed by pane `w16:p51` and quoted on #50 (`7653382828`):**
       > make sure we are not holding anything back. i would rather sessions make sensible decisions then get stuck. lets keep driving forwards and also look at how we can improve our tooling
       - Unblocks the items that waited on an owner reply today: D1 drafts/proposals (#242/#243,
         #215, #213, #180, #270, #260, #266 PR C), open policy/design digests (#277, #149, #144
         Confirm-before-scroll, #278, #279 remaining items, #59, #176, #216, #157+#158), and
         issue closures (#124, #224, etc.). Sessions take the sensible decision (starting from
         recommended defaults), write the decision and reason on the item, pass the full gate, and
         keep driving forward. Host/bench contention rules still stand. Tooling improvements are
         being inventoried by `w16:p51`.
  - **Landed by the coordinator since the eighth checkpoint:** #265, refresh `test_identity` FACTS
    and semantic row lookups, #133 (`ea0d6f8`); #264, `no_std` `MemoryCard`/`SecureChannel` APDU
    client and `VirtualMemoryCard`, #137 (`590ce8e`); #268, Legacy BC-UR PSBT decode, camera reader,
    O(1) fountain frames, wiped buffers, #201 (`a268d99`); #276, legacy card data byte for byte and
    real Smartcard over APDU, #137 (`f8d28b2`); #269, synchronous console `--pacing events`, #266
    (`0fa9e91`); #281, shuffled PIN keypad from chip RNG (`SharedChipEntropy`), #59 (`18c9450`,
    13:40:55Z); #282, adversarial PSBT input table (143 PSBTs vs legacy oracle; ledger +1
    `DIV.psbt-input-read-twice`), #277 (`a562b2a`, 13:49:44Z); #256, strip signed PSBT response to
    legacy oracle maps, #182 (`6adbeb4`, 14:19:34Z); #284, `rust/board` host tests (224/14,
    `--locked`) and `specte-board` firmware `cargo check --locked` (plain + `wallet`,
    `thumbv7em-none-eabihf`, `env -u RUSTUP_TOOLCHAIN`) in `tools/gate.sh`, #192 (`0b49b97`,
    14:26:53Z; warm added time 23 s, all 11 `tools/test_gate_*.sh` passing).
  - **Landed by the second session (`w16:p4S`, Hermes):** #263, review scroll on loopback and
    simulator, #144 (`3fc1f68`); #267, SD card as a host, #136 (`e3ea2dd`); #272, Sparrow by the
    card end to end, #271 (`711d9e0`); #275, `story_report.py` end-to-end story report, #273
    (`d89c16f`, 12:49:59Z).
  - **Manifests committed (`docs/coordination/runs/`):** all nine coordinator gates (#265, #264,
    #268, #276, #269, #281, #282, #256, #284).
  - **Active workstream classification (at `0b49b97`):**
    - *Complete & integrate:* #283 (`fix/blank-lines`, #274, coordinated by `w16:p4S`); #266 PR B
      (`specte-rs-dev-profile`, `w16:p4X`); `w16:p53` (`review/index-warning`, `specte-rs-index-warning`);
      tiny follow-up to `rust/board/tools/usb_wire.py` after #256.
    - *Continue (P0 next):* #201 genuine virtual QR import+export workflow (next slice: scanner input
      and animated export on device/loopback).
    - *Unblocked by the 14:34Z standing direction (take sensible decision, record reason, gate, land):*
      #277 one-reading fix (recommended defaults `7652763932`), #242 (then #243), #215, #213,
      #180, #270, #260, #266 PR C (`serial_board.py`), #149, #144 Confirm-before-scroll, #278,
      #279 remaining items, #59 open questions, #176, #216, #157+#158, issue closures (#124, #224,
      #233, #208, #181, #214, #197).
    - *Blocked on bench/seat contention:* physical SD acceptance campaign on #39 (another campaign
      holds the board).
    - *Closed as superseded:* #211 (closed at 14:28Z: #181 and #182 are on `main`, #176 stays on its
      own issue).
  - **Firmware of `main` (`6adbeb4e` / `0b49b97`, `--features wallet`, `build_image.py`, toolchain
    1.100.1):** **1,426,388 bytes** (`text` 1,426,300, `data` 84, `bss` 10,400; 670,764 bytes free
    of 2 MiB flash), CRC32 `0x6ce2a750`, SHA-256 `2a85f258…`.
  - **Numbers (`tools/status.py` and `obligations.py` on `0b49b97`):** 113 states, 330 transitions
    (160 fired; 130/187 simulator-testable = 69.5%); 85/113 states seen (75.2%); 9/18 host commands;
    port map 106 `done`, 46 `no test`, 1 `no ui element`; 169 stories (109 proven on every executor);
    gate runs 2,837 `rust/` tests (38 suites) + 224 `rust/board` host tests (14 suites) + both
    firmware checks + 109/109 Robot ×3; obligations ledger 366 owed (357 open, 9 in course), 137
    work units.
  - **Hygiene:** completed coordinator worktrees/branches (`specte-rs-keypad-entropy`,
    `specte-rs-psbt-reading`, `specte-rs-psbt-strip`, `specte-rs-gate-board`) removed. Disk `/`:
    96% used, 40 GB free.

- **Tenth checkpoint (17:05Z 2026-12-12, `main` at `8805fa4`, coordinator `w16:p4R`):** nine pull
  requests landed since the ninth checkpoint (`0b49b97`): six by coordinator `w16:p4R` (`#285`,
  `#242`, `#286`, `#243`, `#291`, `#290`) and three by the second session `w16:p4S` (`#283`,
  `#287`, `#293`), each on a green gate on the union with `origin/main^{tree}` verified against
  the gated tree.
  - **Owner's words of 2026-12-12 (15:09Z–15:58Z) recorded verbatim with provenance:**
    1. **15:09Z, quoted on #50 (`7654066281`):**
       > the panel works (it is assumed to work). i dont have an sd card, so lets skip that for now. instead lets focus on getting stuff merged. its ok to merge even if things have not been fully tested so that we can speed up the process of consolidating our progress. i approve automeated approvals and merges
       - Recorded as D10 (`docs/coordination/DECISIONS.md`): physical SD-card bench campaign on #39
         is skipped for now; automated approvals and merges are authorized to consolidate progress.
         The merge discipline holds: one writer of `main`, claim/release on #50, gate on the union
         with `main`, and any red or untested scope written on the PR.
    2. **15:36Z, consolidation direction, recorded by `w16:p54` on #50 (`7654528780`):**
       - Strategic direction: **"Simulate the hardware, not the application"** — one authoritative
         implementation of wallet behaviour, one primary virtual device running the actual firmware
         application code, one primary embedded renderer, one shared acceptance test suite,
         multiple hardware targets.
       - Six priorities in order (recorded as D12): (1) virtual device consolidation (`#279`,
         `#278`, `#288`), (2) performance (`#266`), (3) security (`#277`), (4) feature completion
         (USB, SD, QR `#201`/`#200`, keystores, smartcard, recovery), (5) simplification (`#280`,
         `#228`, retire redundant paths once coverage is accounted for), (6) future wallet
         portability (modified by the 15:58Z word below: no SeedSigner spike until Specter-DIY is
         complete).
    3. **15:58Z, relayed by pane `w16:p51` and quoted on #50 (`7655116489`):**
       > fee limit: just file an issue for it and document it. then merge. these are details that we can get back to later. seedsigner skin is not at all a priority: we will finish specter-diy port first. and then if there are legacy things that we can depricate or stop focusing on, lets update agents.md so that the direction of the project is clear. then continue working
       - Recorded as D13 and D14 (`docs/coordination/DECISIONS.md`) and written into `AGENTS.md`
         (`## The direction of the project`) and `README.md`: fee limit tracked in `#289` and
         documented (`DIV.no-fee-limit` closed as decision); SeedSigner/Krux deferred until
         Specter-DIY is complete (no SeedSigner spike); `DIV.not-in-this-build` (taproot, Liquid
         `addasset`/`dumpassets`, `set_mnemonic`) closed as scope; playbook Parts 04–08/11 and
         `tools/rewrite-harness/` deferred until the Specter-DIY port is complete.
  - **Landed since the ninth checkpoint (`0b49b97` -> `8805fa4`):**
    - `#285` (`869749f`, `w16:p4R`): ninth checkpoint, owner words, nine gate manifests, `STATUS.md`.
    - `#283` (`aabbd65`, `w16:p4S`, Refs `#274`): message blank lines preserved across render/model/sim.
    - `#242` (`ca9a813`, `w16:p4R`, `#179`, D1): spec model policy line on wallet screens and stand-in ledger check.
    - `#286` (`8486248`, `w16:p4R`, Refs `#166`, D1): gate refuses three false greens (`validate_spec`, `specte-sim` build, 0-test Robot).
    - `#243` (`2e951f9`, `w16:p4R`, `#179`): address screen carries policy line with two proving stories.
    - `#287` (`8958521`, `w16:p4S`, Refs `#144`): review warns of output derived beyond wallet gap limit.
    - `#291` (`06c2dc8`, `w16:p4R`, Refs `#228`): `tools/land.sh gate`/`ready`/merge guard, `tools/second_reader.py`, board logs in `tools/manifest.py`.
    - `#293` (`8940c91`, `w16:p4S`, Refs `#279`): desktop framebuffer window showing `specte-render` with mouse-to-touch seam.
    - `#290` (`8805fa4`, `w16:p4R`, Refs `#277`): one validated PSBT input reading (`specte_wallet::psbt::spent`) shared by review, policy and signing; second reader caught two real defects (forged P2SH redeem script; `u64` sum overflow in `screens()`), both fixed and re-reviewed `APPROVE`; closes `DIV.psbt-input-read-twice`.
  - **Ledger decisions closed in this PR under D9, D13, D14:** `DIV.hosts-before-pin` (`#149`,
    digest `7633808269` default A: keep both differences as accepted), `DIV.no-fee-limit` (`#289`,
    D13), `DIV.not-in-this-build` (taproot, Liquid, `set_mnemonic`, D14).
  - **In flight / handed off at close-out:** `qr-io-2` (`#201`, branch `qr/virtual-scanner-io`),
    `error-alert-213b` (`#213`, branch `infra/error-alert-of-the-spec-model`, D1), `#292`
    (`board/real-path`, `w16:p4S`, Refs `#288`), `#215` (remaining slice `tools/sim_identity.py`),
    `#180` (blocked on host oracle submodule `f469-disco` `6388913` vs named `ada1de2`, lands last).


