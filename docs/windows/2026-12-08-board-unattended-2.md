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

- 2026-12-09T01:20Z, checkpoint 1 (1 h 44 min in). **`main` at `66d823a` is on the board
  (`opt-level = "s"`, 1,585,924 bytes, `image.crc32 0x67608587`), written once with OpenOCD.
  On it the journeys pass with the three defects #40 and #42 took seen fixed, every check of
  the host's table passes, and the two story suites pass as before the merges (35 of 38 and
  57 of 59, the rest skipped where a story needs an SD card). A passphrase entered in the
  settings does not change the key: a defect the port still has.**
  - **The write by OpenOCD** (00:13Z; the whole flash read before it to
    `/opt/bench/backups/specte-before-20261209-001252.bin`): `program <image> 0x08000000
    verify reset exit` wrote, verified and reset. `DEMCR` read `0x01000000` before it and
    `0x01000000` after it (after `st-flash` it reads `0x01000501` in window 1), and the
    board came up with no reset by the debugger, and again on its own reset. One write, and
    three more in flight below.
  - **The journeys on the image of `main`** (00:18Z to 00:25Z): identity PASS; recover 35.7 s
    (the vector of BIP-84, `73c5da0a`; the transaction is mined); export 20.6 s;
    export-more 65.0 s (`m/84h/1h/0h`, `m/86h/1h/0h`, `m/49h/1h/0h`); derivation PASS in
    43.4 s (typed `84h/1h/5h/7h/`, the key shown is the key of that path: #42);
    passphrase KNOWN FAIL in 15.2 s; register 33.2 s; session PASS in 29.9 s (a locked device
    refuses, #40); reset 12.8 s; generate 69.3 s (key `ce0c284f`, the words on the panel are
    the key's); again 20.8 s; 24 words PASS in 42.3 s (the vector `abandon`
    twenty-three times, then `art`: fingerprint `5436d724`, the master public key derived
    here).
    The wallet's calls: `load_mnemonic` 871 ms, `review` 5.65 s, `sign` 5.74 s.
  - **The passphrase.** In the legacy, "Enter passphrase" derives the key again from its
    words with what was entered (`src/specter.py`, `settingsmenu`). In the port the
    fingerprint is `73c5da0a` before and after; the key of the words and "correct horse
    battery staple" is `6090b661` (derived here and checked against the `mnemonic` and
    `bip32` libraries of Python). The same on the loopback. It is the wallet stack lane's
    file to change (`rust/model/`); this lane records it as `--probe passphrase`.
  - **The host command table** (00:25Z to 00:29Z): `ok`, no FAIL, on the image of `main`.
  - **The story suites** (00:40Z to 01:16Z; the tool's own identity read of the board says
    `image.crc32 0x67608587`): recorded 38 stories, 35 pass, 3 skipped, 0 fail (253 of 256
    steps); edges 59 stories, 57 pass, 2 skipped, 0 fail (380 of 383 steps). The first two
    attempts ran nothing: this lane gave the tool `--image` with a raw image, where the tool
    wants `--spec` for a port; the tool stopped at its check, by a crash (`TypeError`, line
    277) where a refusal was due. A finding for the research lane, the tool's owner.
  - **The profile, what links** (this tree at `66d823a`, one toolchain, private target
    directories): `opt-level = 3` does not link (5,900 over; 3,680 at `9bd08b0` before #40 and
    #42); `"s"` 1,585,924 bytes (511,228 left); `"s"` with the five crypto crates at `3`
    (`secp256k1-sys`, `secp256k1`, `bitcoin_hashes`, `bip39`, `specte-crypto`) 1,691,796
    (405,356 left); `2` 1,962,516 (134,636 left); `"z"` 1,341,476 (755,676 left). The
    firmware without the wallet: `3` 854,544, `"s"` 730,448. Of the text of `"s"` (889,584
    bytes) `miniscript` is a quarter and `bitcoin` (the PSBT) a twelfth: the descriptor code,
    compiled once for each of its four contexts. The candidates' cost in time on the board is
    being measured: four writes with OpenOCD, `z`, `2`, the split, and the image of `main`
    written back (01:16Z on).
  - **The image depends on where it is built.** It carries nine absolute paths of the
    checkout and one of the target directory. The same commit built three times on this host:
    1,585,924, 1,585,844 and 1,585,932 bytes. The 80 bytes #45 found between two lanes' images
    are of this kind (not checked to the byte).
  - **The seat**: 00:12Z to 00:18Z (the write; the worker stopped on a fault of its own, a
    missing argument, fixed), 00:18Z to 00:30Z (the journeys and the table), 00:31Z to
    00:32Z (nothing ran), 00:40Z to 01:16Z (the stories: 36 minutes for an estimate of 25),
    01:16Z on (the candidates). The seats board says each.
  - **A fault of this lane's, on the host**: two builds of the profile went to the shared
    target directory `/root/.cargo-target` (no `CARGO_TARGET_DIR` in the script). They wrote
    `thumbv7em-none-eabihf/release/specte-board` and build-script output directories of their
    own hashes; no file of another lane's was overwritten (`ccid-firmware` there is untouched).
    The later builds use private directories.
  - **The branch** `board/main-on-the-board` (from `66d823a`): the tools are edited and not
    committed yet. `journey.py`: the derivation, the passphrase and the 24 words, four probes
    (`session`, `export-more`, `derivation`, `passphrase`), and a guard that refuses a click
    naming a button the screen does not show (the device took such a click as the first
    entry of the menu). `hw_worker.py`: `--writer openocd`, the read of `DEMCR` after a write,
    `--no-journey` and `--then`. On the loopback with the real wallet every journey passes
    except the passphrase (KNOWN FAIL). Report 5 follows with the candidates and the soak.
- 2026-12-09T03:36Z, checkpoint 2 (4 h 0 min in). **The work of the window is on pull request
  #48 (`board/main-on-the-board`, four commits on `66d823a`; the gate says PASS on its head,
  `2fa801d`), not merged: the owner's word merges it. The board is on the image of `main`
  (`0x67608587`, booted on its own reset); the seat is free and every hold of the window is
  released on the seats board.**
  - **The journeys, nine times on the image of `main`** (00:18Z to 03:19Z; the last three one
    after the other with no write between, a soak of 22 minutes): each time twelve journeys,
    eleven PASS and `passphrase` KNOWN FAIL (a defect of the port, below), nothing else
    failing. To recover a key 35.6 to 36.9 s, 24 words 42.2 to 42.3 s. The wallet's own
    figures the same to the millisecond in all nine: `load_mnemonic` 871 ms, `review` 5.65 s,
    `sign` 5.74 s.
  - **The write by OpenOCD, fifteen times** (the first at 00:12Z, the last at 02:45Z): each
    verified on the first write and no other, `DEMCR` `0x01000000` before and after each (58
    readings, all the same), the board up on its own reset after each, no reset by the
    debugger. Each came after a whole read of the flash (fifteen files of 2 MiB under
    `/opt/bench/backups/` on the bench host). One thing OpenOCD does set: its configuration of
    the target sets the three low-power bits of `DBGMCU_CR` at every connect (`0xE0042004`
    reads `0x7`, and stays so over a reset). The firmware only sleeps; the journeys pass as
    before.
  - **The CRC unit of the chip loses a word written just after its reset.** Seen first at
    01:24Z: the image of `66d823a` at `opt-level = 2` refused itself at every boot
    (`image_unit: FAIL`; the compiler stored the first word of the manual's example one
    instruction after the reset write). Measured in two experiments on the board (the same on
    two boots each): the word is lost at 6 phases of the 8 of the clock of the bus with
    nothing between the reset write and it, at all 8 with one instruction, at none with two
    or more; a read of `DR` between the two does not help (4 phases of 8); a `dsb` after the
    reset write loses none at any of the 32 pairs. The vendor's forum has it since 2017 for an
    F407 ("CRC data ignored after CRC reset"); the reference manual names no time. **The fix**:
    `firmware/src/image.rs` starts the unit over with a barrier after each reset. Verified on
    the board: at `2` (1,962,516 bytes, `0x705b49db`) and at `"s"` (1,585,932, `0x6fa73a47`)
    `image_unit: PASS` at all seven readings of each window and the journeys pass. It rides in
    #48 as its own commit; the owner may ask for it to be split out.
  - **The chip**: `DBGMCU_IDCODE` `0x10006434` (a revision `0x1000`, the F469), `CPUID`
    `0x410fc241` (a Cortex-M4 r0p1), read through the debugger at 02:56Z, writing nothing.
  - **The profile, in time (for #45; a comment with the table is on #45).** The firmware's own
    figures, one image each at `66d823a`: `load_mnemonic` 871 ms at `"s"`, 1,057 at `"z"`
    (+21 %), 611 with the five crypto crates at `3` (−30 %), 604 at `2`; `review` and `sign`
    5.65 s and 5.74 s at `"s"`, 5.84 and 5.93 at `"z"`, 6.32 and 6.41 with the crates at `3`
    and at `2` (+12 %); the spec parsed in 269 ms at `"s"`, 443 at `"z"`, 275 with the crates
    at `3`, 246 to 248 at `2`. The journeys' totals move from run to run and separate nothing.
  - **The tools on the branch**: `hw_worker.py` (`--writer openocd`, the read of `DEMCR`,
    `--no-journey`, `--then`, the exit code) and `journey.py` (the derivation, the passphrase,
    24 words, the lock; four probes; KNOWN FAIL; a click that names no button on the screen is
    refused). `cargo host-test` in `rust/board` passes; `ruff` names what it named before.
  - **Findings for other lanes.** For the research lane: `tools/run_stories.py` stops on a
    `TypeError` (line 277) when `--image` names a raw image, where a refusal is due; the Rust
    port is driven with `--spec`. For the wallet-stack lane: `match_templated`
    (`rust/model/src/lib.rs:859`) is true for any clicked label, so a click naming no button
    on the screen acts as the first entry of a templated menu (the tools refuse such a click
    now; the model does not); a passphrase entered in the settings does not change the key
    (`--probe passphrase`: the fingerprint stays `73c5da0a` where the passphrase gives
    `6090b661`); and where the flash goes: `Descriptor::read_with` (32,672 bytes at `"s"`),
    `Descriptor::from_tree` (18,974), `Descriptor::parse_descriptor` (14,760), and
    `Miniscript::translate_pk_ctx` compiled seven times over.
  - **The seat**: 01:16Z to 01:43Z (the candidates), 01:46Z to 01:56Z (the first experiment
    and `main` back), 01:56Z to 02:06Z (the second), 02:08Z to 02:28Z (the third, the first
    form of the fix, `main` back), 02:28Z to 02:53Z (the fix at `2` and at `"s"`, `main`
    back), 02:54Z to 02:57Z (the revision of the chip read), 02:57Z to 03:19Z (the soak). The
    seats board has a released entry for each.
  - **Faults of this lane's**: the first experiment said nothing (its line was longer than the
    console's short-line function keeps: 160 bytes) and a window was spent on it; a `pkill -f`
    with a pattern that matched this lane's own shell (02:03Z; nothing lost); the first form
    of the fix (the reset read back in `DR`) was on the board for one window before the
    barrier replaced it, as the seats board says; the two builds in the shared target
    directory (checkpoint 1).
  - **Left running**: nothing of this lane's (no worker, no console, no `st-util`, no Bitcoin
    Core of a journey). **On disk**: the lane's worktree (kept until #48 is merged or closed),
    the scratch worktree of the experiments and this lane's target directories (removed when
    the window closes), `/tmp/opencode/mission` (kept until #48 is merged).
  - **Next**: the owner's word on #48 and on #45. Checkpoint 3 at 05:30Z, the last at 07:30Z;
    the window closes by 09:30Z.
- 2026-12-09T05:10Z, checkpoint 3 (5 h 34 min in). **Nothing new since checkpoint 2. Pull
  request #48 is open (head `2fa801d`, the gate PASS), not merged: the owner's word. The
  board is on the image of `main` (`0x67608587`). The behavior over hours is being watched:
  twelve runs of the journeys on this image from 00:18Z to 05:07Z, and each time eleven
  PASS, `passphrase` KNOWN FAIL, nothing else failing.**
  - **The runs so far**: the six after a write (00:18Z to 02:46Z), three one after the other
    (02:58Z to 03:19Z), and one every 40 minutes since (03:40Z, 04:20Z, 05:00Z). To recover
    a key 35.6 to 36.9 s, 24 words 42.2 to 42.4 s, to make a key 67 to 70 s; the wallet's
    figures the same in each. Four more runs are planned (05:40Z, 06:20Z, 07:00Z, 07:40Z),
    and no run begins after 08:00Z.
  - **The seat**: each run holds the place for seven minutes under the entry of 03:40Z of the
    seats board (`…~est=15m~soak2-<n>-of-7`), which is released when the last run is over.
    Between the runs the place is free.
  - **Since checkpoint 2**: the comment with the evidence for #45 is on #45; the gate's
    evidence is on #48. The findings for other lanes are as checkpoint 2 has them.
  - **Left running**: the script of the spaced soak alone (`w2-soak2.sh`, pid in
    `/tmp/opencode/mission/w2-soak2.pid`); it ends by itself. **Next**: when the last run is
    over, the report gets the table of every run in one more commit (gated again, its
    evidence on #48); the seats board and this ledger are closed by 09:30Z.
- 2026-12-09T07:30Z, checkpoint 4 (7 h 54 min in). **Nothing new. Pull request #48 is open
  (head `2fa801d`, the gate PASS), not merged. The board is on the image of `main`
  (`0x67608587`). Fifteen runs of the journeys on this image from 00:18Z to 07:07Z: each
  time eleven PASS, `passphrase` KNOWN FAIL, nothing else failing; the last run begins at
  07:40Z, and nothing is opened after it.**
  - **The runs**: six after a write, three one after the other, six one every 40 minutes
    (03:40Z to 07:00Z). To recover a key 35.6 to 36.9 s, 24 words 42.2 to 42.4 s, to make a
    key 66 to 70 s. The wallet's figures the same in each.
  - **The seat**: the entry of 03:40Z of the seats board covers the holds of the spaced
    soak; it is released when the last run is over.
  - **Left running**: the script of the spaced soak alone; it ends by itself at about 07:50Z.
    **Next**: the close of the window by 09:30Z: the report gets the table of every run in
    one more commit (gated again, its evidence on #48), the scratch of the experiments is
    removed, the seats board and this ledger get their last entries.
- 2026-12-09T08:10Z, closeout (the window ends 09:36Z; nothing was opened after 07:40Z, the
  last run of the journeys). **The work of the window is on pull request #48
  (`board/main-on-the-board`, five commits on `66d823a`, head `ec7843a`; the gate says PASS
  on its heads), not merged: the owner's word. The board is on the image of `main`
  (`0x67608587`), booted on its own reset; the seat is free and every hold of the window is
  released on the seats board.**
  - **Outcome**. The tree of the evening's merges, on the board: written by OpenOCD fifteen
    times (`DEMCR` as it was before each; `DBGMCU_CR` set by OpenOCD's configuration of the
    target), the twelve journeys of a run sixteen times over the window (00:18Z to 07:47Z),
    the host's table (23 requests, 32 checks, none false), the two story suites (35 of 38
    and 57 of 59 pass; five stop as skipped at a step that needs an SD card, and no card
    goes into the slot). The tools are the regression harness the
    window asked for (the lock, the export on the panel, the `backup` request, the custom
    derivation, 24 words), and a run says `KNOWN FAIL` for the passphrase (defect 5, the
    wallet-stack lane's). The evidence for #45 is on #45: six builds of one commit, their
    size, what the text is, and what each costs in time. **A fault of the chip was found,
    measured and fixed**: the CRC unit loses a word written just after its reset; the image
    at `opt-level = 2` refused itself at boot through it; `image.rs` now puts a barrier
    after each reset, and the image at `2` and at `"s"` pass on the board with it. Report 5
    has all of it, with its evidence.
  - **State**. The board on the image of `main` (`0x67608587`), at the screen the last
    journey left, healthy. Pull request #48 open, its gate's evidence on it; #45 untouched
    but for the comment. Nothing of this window runs on the board, on the bench host or on
    this host. The image of `main` is kept at `/tmp/opencode/mission/specte-board-wallet-main.bin`
    for the next write.
  - **Validation**. `tools/gate.sh all` on the merge of the branch onto `main`: PASS on
    `adf170c`, on `2fa801d` and on `ec7843a` (integrity errors 0, stories 120 of 120 in the
    model, Robot 61 of 61 on each of the three executors, the Rust model's 2,512 tests).
    `cargo host-test` in `rust/board` passes; `ruff` on the two tools names what it named
    before. On the board: sixteen runs of the journeys on the image of `main`, the same
    verdicts each time; the image at `2` without the fix refused at three boots; with it,
    `image_unit: PASS` at seven readings at `2` and at `"s"`.
  - **Blockers**. None for this lane. Two decisions are the owner's: the word on #48 (and
    whether the fix of the CRC unit rides in it or is split out), and #45.
  - **Next**. The owner's word on #48 and on #45. For the research lane: `run_stories.py`
    crashes on `--image` with a raw image where a refusal is due. For the wallet-stack lane:
    defect 5 (the passphrase), `match_templated` true for any clicked label, and where the
    flash goes (`Descriptor::read_with` 32,672 bytes, `Descriptor::from_tree` 18,974,
    `Descriptor::parse_descriptor` 14,760).
  - **Cleanup**. `/root/src/worktrees/specte-rs-mission-hw` (branch pushed): `kept` until
    #48 is merged or closed. `/tmp/opencode/mission` (logs, consoles, images): `kept` until
    #48 is merged, then `gc-ready`. The scratch worktree of the experiments
    (`/tmp/opencode/mission/w2-exp-tree`): `gc-ready`, removed at the close (its whole diff
    is in the evidence). This lane's six target directories
    (`/root/.cargo-target-specte-mission-*`, 6.4 GB): `gc-ready`, removed at the close.
    The coordinator's target directory: not this lane's, untouched. On the bench host,
    fifteen whole reads of the flash under `/opt/bench/backups/` (2 MiB each): `kept` until
    the image of `main` with the barrier is on the board in a later window; the owner may
    delete them after.
