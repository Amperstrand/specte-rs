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
- 2026-12-08T12:27Z, checkpoint 1 (1 h 17 min in). **The firmware with the real wallet runs
  on the board and signs.** Branch `mission/wallet-on-board` (pushed: 7 commits of this
  window over `main` + #25).
  - **On the board** (STM32F469I-DISCO, place `f469-specter-film`), image sha256
    `6d6f44d806bc2f5cc6f18f3bb0cd8459e952f7c2bdd3ee4c8e4607da374f9811`, 2,090,244 bytes:
    `!identity` says `wallet: true`, `crypto: specte-wallet`, `entropy: stm32-rng`, and
    `image: {bytes: 2090244, crc32: 0xcca77078}`: the chip's own CRC unit reads of its flash
    what the host computes from the file, and the unit agrees with the software model
    (`image_unit: PASS`). The journeys (`rust/board/tools/journey.py`, run on the board by
    `hw_worker.py`), all passed, none taking the board's word for itself:
    recover 37.9 s (fingerprint `73c5da0a` and the xpub of BIP-84's vector, equal to a
    derivation written in the tool; a PSBT built by a private Bitcoin Core node from the
    xpub, signed on the board by tapping Confirm, Core finalizes, accepts and mines it:
    `f3e993c9…`), reset 12.9 s (fresh device), generate 50.1 s (a key made from the entropy
    of the chip: the 12 words read from the panel (`!fb`, tesseract) carry the checksum of
    BIP-39 and derive to the fingerprint the board answers, `a26c7964`; Core mines what it
    signed too: `c2c8d2b0…`), again 20.5 s (another key, `388932f3`).
  - **Figures of the wallet on the board** (`!status`, microseconds): `load_mnemonic`
    602 ms, `review` 6.37 s, `sign` 6.46 s, `answer` (fingerprint, xpub) 59 ms. Screen:
    draw and present 224 to 231 ms, present alone 156 to 158 ms; `rx_errors` and
    `tx_errors` 0; 12.21 MB of heap free, stable.
  - **Defects found on the way, fixed in the branch**: (1) a line of the console was 512
    bytes, and every request to sign a real PSBT (588 bytes for the smallest) was dropped
    whole, with no answer: 4,096 now; (2) the first version of the self-test of the CRC unit
    held the unit against the wrong model (the unpadded example); the unit was right, the
    reference was not; (3) the OCR of the words needed the lines found by their row numbers.
  - **The board was not where the seats board said**: it ran the legacy firmware
    (`!identity` of the legacy, git `df349173…`), not the port `3a15de53…`. Read whole before
    anything was written: `ai-legion-small:/opt/bench/backups/specte-before-20261208-121227.bin`
    (sha256 `0b6037dc…`, 2 MiB, the legacy image; `specter-hil-3380443c.bin` untouched). The
    wallet image v4 that ran between the two fixes is `specte-before-20261208-121549.bin`.
  - **Flash**: 6,948 bytes left of 2 MiB at `opt-level = 3` with the small tables. The wallet
    stack lane's `showaddr`/`verify_address` will not fit there: the decision between
    `opt-level = "s"` (1,568,276 bytes for the wallet build of main) and `low-memory` is the
    owner's; until then the board runs what fits.
  - **Seat**: taken 12:10Z as `specte-rs#mission-20261208~est=1h~wallet-on-board`, released
    by the worker on every exit; the wallet-stack lane was notified over Herdr at 12:10Z. (Written at 12:27Z; the first copy of this entry said 12:35Z.)
  - **Running**: the harness's recorded story suite on the wallet image (seat held, est 1 h);
    one private regtest node of my own exploration (pid 465578, datadir
    `/tmp/opencode/mission/regtest`) goes when the evidence is written.
- 2026-12-08T13:05Z, checkpoint 2 (1 h 55 min in). **The harness drives the wallet image as it
  drives the board without it, and the open pull requests are gated.**
  - **Story suites on the board**, image `6d6f44d8…` (the one checkpoint 1 named), every
    story from a wipe and a reboot: recorded 38 stories, 35 pass, 3 skipped (SD card), 0 fail,
    256 steps, 3.8 to 12.8 s a story (12:24Z to 12:39Z); edges 59 stories, 57 pass, 2 skipped
    (SD card), 0 fail, 383 steps, 4.8 to 11.3 s (12:41Z to 13:01Z). The same figures as report 3
    for the port without the wallet (253 and 380 steps there).
  - **A correction of figures.** The "bytes left in the flash" of checkpoint 1 (6,948) and of
    the opening entry (14,956) were counted from the text and data `size` reports; the image is
    40 bytes longer than that (the firmware says its length in `!identity`). Counted from the
    image: **6,908 left** for the wallet build (2,090,244 bytes), 1,238,496 for the recorded
    answers; the image of the opening left 14,924. README and pull request #31 say so now.
  - **One more change to the firmware, and so one more image.** Clippy (`-D warnings`) refused
    the constant-size `chunks_exact` in the CRC reader and in the entropy filler: both take
    `as_chunks::<4>()` now (commit `db17eaf`; nothing changes in what they do). The image the
    branch builds is `0a0ebce30c47787474dc121c2341321eb3b44bc27b71800e2e16fafa3b4f032a`,
    2,090,244 bytes, CRC `0x2707073d`. Gate of the lane at that commit: `cargo host-test` 78 + 1,
    11 + 8 pass; clippy clean for the device crate (host, all targets) and the firmware (with
    and without the wallet); `cargo fmt --check` clean.
  - **Running now**: the final board run on that image, seat held as
    `specte-rs#mission-20261208~est=1h~wallet-final-image` since 13:01Z: the journeys, then the
    two suites again (about 35 min; `/tmp/opencode/mission/final-run.log`,
    `bash /tmp/opencode/mission/final-run.sh`). The flash as it was (image `6d6f44d8…`) is read
    back first: `ai-legion-small:/opt/bench/backups/specte-before-20261208-130201.bin`
    (sha256 `53ac31df…`).
  - **Pull request #31** opened on the lane (`mission/wallet-on-board` against `main`): the
    firmware, the tools, and the evidence; report 4 drafted beside report 3 (to be committed
    with the final numbers). Not merged.
  - **Gates** (`tools/gate.sh all`, coordinator worktree, its own build directory, each head
    merged into `main` `3941426`):
    - #29 `research/EXP-A-20261208`, head `c35e5f4c`: PASS (spec 0 errors, stories 0/120
      failed; Robot spec, rust_sim, legacy_sim 61/61 each; Rust 2,471 tests pass; port map
      91/56/1). Docs and one research script, no file that judges, no spec: **merged** by the
      procedure at 12:52:34Z as `90755f15`; the tree of `main` equals the gated tree
      (`d8b26efb…`). Evidence and read-back on the pull request.
    - #26 `infra/row-order-view-model`, head `94198286a`: PASS, the same figures. It changes
      `spec/flows/core.json`: **not merged**, the owner's word; evidence on the pull request.
    - #25 `rust/board-on-hardware`, head `82e9d5dfe`: **does not merge into `main` any more**
      (conflicts in `rust/board/README.md` and `rust/board/device/examples/loopback.rs`, both
      changed by #27 and #28 after that head). What was checked in its place is on the pull
      request; #31 carries the same change, combined.
- Seen, not read: another lane built `cargo build --release -p specte-board --features wallet`
  through `heavy` at 12:12:56Z, 12:13:17Z (both `rc=0`) and 12:13:44Z (`rc=101`, build
  directory `/tmp/opencode/landing-target`). The journal keeps the commands, not the error: a
  link that overflowed the flash is the likely one. Not this window's build; nobody was
  asked.
- 2026-12-08T14:18Z, checkpoint 3 (3 h 08 min in). **The wallet is verified on the board on the
  final image; the six journeys of the brief are judged; three defects of the port are found and
  handed to the wallet stack lane.**
  - **Final run on the image the branch builds** (`0a0ebce3…`, CRC `0x2707073d`, built at
    `db17eaf`), 13:01Z to 13:47Z, seat held throughout. The journeys as the tool stood pass:
    recover 37.3 s (Core mines `7e868348…`), reset 12.5 s, generate 49.8 s (key `8631f31c`,
    the words read off the panel without a wrong letter, Core `099ee60c…`), again 20.4 s. The
    story suites: recorded 38 stories, 35 pass, 3 skipped (SD card), 0 fail, 256 steps, 3.8 to
    12.3 s a story; edges 59 stories, 57 pass, 2 skipped, 0 fail, 383 steps, 4.8 to 11.3 s: the
    figures of the image before, again.
  - **Four writes, one boot report that did not come.** After the third write (the final image)
    no boot report came in 180 s although `st-flash` had verified the write; the worker wrote
    the same image once more and the board came up. Why, is not established; the bound of the
    grant (two) was not reached. No write since 13:00Z: the four runs behind began with a
    reset over the console (`hw_worker.py --no-flash`).
  - **The journeys of the brief** (`journey.py`, commit `301f024`). `export` reads the code on
    the panel (`!fb`, `zbarimg`) and holds it against the key's master public key, derived in
    the tool and asked of the device. `register` registers a wallet with Core from that code
    (its first address derived here, Bech32) and with the device (`addwallet`, which asks
    before it takes it), and the device signs for it. On the board, one run, 13:56Z to 14:00Z:
    recover 38.0 s (`8369ca30…`), export 19.4 s, register 32.2 s (`d9db8695…`), reset 12.7 s,
    again 20.2 s pass. **`generate` fails on one check**: key `6a221214` is made from the
    entropy, the words on the panel are its words, its fingerprint and master public key are
    answered right, Core mines what it signs (`d23ba68a…`), and the code on the panel is the
    public test vector's.
  - **Three defects of the port**, none in the files of this lane; the wallet stack lane was
    told at 13:20Z over Herdr (`w16:p3B`), with the traces and the places in its code.
    1. *`Lock device` does not lock*: the key is answered over the console and a transaction is
       shown over the PIN screen and signed after one tap. Probe `session`, on the board: 3 of
       6 checks fail, 44.8 s. The spec's transition clears nothing, and "Device is locked"
       comes only from a key that is not loaded (`rust/crypto/src/lib.rs:207`).
    2. *The export on the panel is the test vector's key*, whatever the key and the
       derivation: every code reads the same `tpubDC5FS…`. The screen is drawn from the model's
       variables, where "the test vectors of the spec stand in"; with the real wallet nothing
       replaces them. Probe `export-more`, on the board: 3 of 6 checks fail, 64.5 s. Wallet
       software that registers a device by this code watches a key the world knows.
    3. *"Enter custom derivation" is a stub*: no letter can be typed; what is entered becomes
       `m/<digits>`.
    Both probes are in the tool (`--probe session`, `--probe export-more`), say `KNOWN FAIL`
    while the defects stand, and `PASS` the day they are fixed.
  - **The tool**: a journey that fails goes on record and the run goes on. The reading of the
    words off the panel had cut the letters that stand taller than the digits on one run (three
    words; the run stopped there): each line is read with the room to the gap, the whole
    picture beside it as a second reading, and a word still off by the checksum; that picture
    reads right now. The derivation is held against BIP-84, BIP-173 and the spec's own vectors
    at every start.
  - **Report 4** is committed with its evidence (commit `41c136a`):
    `docs/research/experiments/2026-12-07-hardware-hil/rust-board-04-wallet-on-the-board.md`;
    the Status of `rust/board/README.md` says the same.
  - **Pull request #31** (`mission/wallet-on-board`, head `41c136a`): body rewritten. Gate of
    the head merged into `main` `de47049` (as `2809593c`): **PASS**, 14:14Z: spec 0 errors,
    stories 0/120 failed; Robot spec, rust_sim and legacy_sim 61/61 each; Rust 2,471 tests; port
    map 91 of 148 rows done, 56 `no test`, 1 `no ui element`. Evidence on the pull request.
    **Not merged**: it carries #25's change to a judging file.
  - **Board**: runs `0a0ebce3…`, at the PIN screen after a reset; the seat is free; `BOARD
    AFTER` is written on the seats board, with what the board ran before the window (the legacy
    firmware).
  - **Running**: nothing of this window, on the board, on `ai-legion-small` or here. The regtest
    node of the exploration (pid 465578) is stopped; the nodes of the journey runs went with
    their runs.
  - **For the owner** (the blockers of report 4): the flash profile (6,908 bytes left at
    `opt-level = 3`; `opt-level = "s"` gives about 529,000); the three defects above and the
    lane that fixes them; what the device keeps, since nothing survives a reset today.
