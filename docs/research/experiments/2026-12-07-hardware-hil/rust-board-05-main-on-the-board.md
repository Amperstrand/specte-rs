# Report 5: the merged main on the board (2026-12-09)

The wallet firmware as `main` builds it, on the STM32F469I-DISCO, over the second unattended
window: written by OpenOCD instead of `st-flash`, and driven as a user drives it, in twelve
journeys in one run, by the two story suites of the spec and by the table of the host's
requests. Alongside, two things the window was asked to look at. What the profile of the
board costs, measured in images of one commit, for the evidence pull request #45 asks for.
And a fault of the chip found on the way: the CRC unit loses a word written just after its
reset, which made the image built at `opt-level = 2` refuse itself at boot. It was measured
in three experiments on the board and fixed with a barrier. Mission window of 2026-12-09,
lane `board/main-on-the-board` (pull request #48, not merged). The evidence is in
[`rust-board-05-evidence/`](rust-board-05-evidence/): every line of the console of each run,
the pictures the board gave, the report of each run, the boot report and the story suites,
the table of the host's requests, the lines of the three experiments and the generators that
made them, the lines of the disassemblies that matter, and the digests of the
images.

Everything below was taken on the image `main` builds at `66d823a` with `opt-level = "s"`
(set for one build): 1,585,924 bytes, sha256
`09a0d087e367d73af68a6a930a8bc052f97b0be591c93531fb2d3763c0c38e4a`, `image.crc32`
`0x67608587`, unless another image is named.

## Outcome

- **The image of `main` is on the board, written by OpenOCD.** `tools/hw_worker.py
  --writer openocd` has OpenOCD write the file (`program <file> 0x08000000 verify reset
  exit`), verifies what was written and resets the board itself. `DEMCR` read `0x01000000`
  before the write and after it (no vector catch set), and the board came up on a reset of
  its own with no reset by the debugger: what `st-flash` 1.8.0 leaves behind, OpenOCD does
  not. Fifteen writes were made this way in the window, one after the other, each
  verified on the first write and no other, each after a whole read of the flash to
  `/opt/bench/backups/` of the bench host, and each followed by a board that came up on its
  own ([the log of the first](rust-board-05-evidence/worker-1-the-write.log)). One thing
  OpenOCD does set: its configuration of the target (`target/stm32f4x.cfg`, at every
  connect) sets the three low-power bits of `DBGMCU_CR` (`0xE0042004` reads `0x7` after the
  window), which keep the clocks on in the low-power modes for a debugger and stay over a
  reset. The firmware only sleeps, it does not stop or stand by.
- **The twelve journeys of `tools/journey.py` in one run**, on the board (00:18Z,
  [the report](rust-board-05-evidence/journeys-main/journey.json),
  [the console](rust-board-05-evidence/journeys-main/console.log)). Eleven pass and one is
  known to fail, on a defect of the port:

  | journey | on the board | said |
  |---|---|---|
  | `identity` | PASS | the board, the spec `8eab8c3d`, the real wallet, `image_unit: PASS`, `image_is_the_file: true` |
  | `recover` | PASS, 35.7 s | fingerprint `73c5da0a` and the account's master public key, equal to a derivation written in the tool and to the vector of BIP-84 |
  | `export` | PASS, 20.6 s | the code on the panel is the key's |
  | `export-more` | PASS, 65.0 s | for `84h`, `86h` and `49h`: the code on the panel is the key of that path, and the device says the same (a defect #40 took) |
  | `derivation` | PASS, 43.4 s | `84h/1h/5h/7h` typed on the keypad: the key of that path, as derived here and as the console says it (a defect #42 took) |
  | `passphrase` | **KNOWN FAIL**, 15.2 s | the key does not change with a passphrase entered in the settings (defect 5 below) |
  | `register` | PASS, 33.2 s | Core registers a wallet from the code the panel showed; its first address `bcrt1q8gk5z3dy…` is the one derived here; the device is asked and takes it; it signs for it; Core mines |
  | `session` | PASS, 29.9 s | `Lock device` asks for the PIN, and the locked device refuses `fingerprint`, `xpub` and a transaction; the same key after the PIN (a defect #40 took) |
  | `reset` | PASS, 12.8 s | after `!reset` the device is fresh: `fingerprint` answers `Device is locked` |
  | `generate` | PASS, 69.3 s | a key made from the entropy of the chip (`ce0c284f`): the words read from the panel derive to it |
  | `again` | PASS, 20.8 s | after a reset, another key (`89d124b2`) |
  | `words24` | PASS, 42.3 s | a phrase of 24 words, the vector of BIP-39: fingerprint `5436d724` and the master public key as derived here, and the code on the panel is the key's |

- **Sixteen runs of the journeys on this image, and no fault of its own.** Six
  after a write (00:18Z to 02:46Z), three one after the other with no write between (02:58Z
  to 03:19Z), and one every 40 minutes after that, to the end of the window (03:40Z to
  07:47Z): each twelve journeys, eleven pass every time, `passphrase` says `KNOWN FAIL`
  every time, nothing else fails, and every run begins with `image_unit: PASS`. To recover
  a key takes 35.6 to 36.9 s, 24 words 42.2 to 42.4 s, to make a key 66 to 70 s
  ([every run](rust-board-05-evidence/soak2.log) is in the evidence). On this image the two
  story suites ran too (below).

  | began | before it | recover a key | 24 words | make a key | verdict |
  |---|---|---|---|---|---|
  | 00:18Z | after the write | 35.7 s | 42.3 s | 69.3 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 01:36Z | after a write | 35.9 s | 42.3 s | 69.3 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 01:49Z | after a write | 35.7 s | 42.3 s | 68.2 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 01:59Z | after a write | 35.7 s | 42.2 s | 69.4 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 02:21Z | after a write | 36.9 s | 42.2 s | 69.1 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 02:46Z | after a write | 35.7 s | 42.3 s | 67.2 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 02:58Z | a reset alone, three in a row | 35.8 s | 42.3 s | 68.5 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 03:05Z | a reset alone, three in a row | 35.6 s | 42.3 s | 69.2 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 03:12Z | a reset alone, three in a row | 35.8 s | 42.2 s | 69.3 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 03:40Z | a reset alone, every 40 minutes | 36.9 s | 42.3 s | 70.2 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 04:20Z | a reset alone, every 40 minutes | 35.7 s | 42.4 s | 68.5 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 05:00Z | a reset alone, every 40 minutes | 35.6 s | 42.2 s | 67.6 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 05:40Z | a reset alone, every 40 minutes | 35.9 s | 42.3 s | 68.3 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 06:20Z | a reset alone, every 40 minutes | 36.7 s | 42.3 s | 66.1 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 07:00Z | a reset alone, every 40 minutes | 35.7 s | 42.2 s | 69.5 s | 11 PASS, `passphrase` KNOWN FAIL |
  | 07:40Z | a reset alone, every 40 minutes | 35.6 s | 42.3 s | 67.4 s | 11 PASS, `passphrase` KNOWN FAIL |

- **The story suites, through the harness.** The recorded suite: 38 stories, 35 pass, 3
  skipped on an SD card, 0 fail, 253 of 256 steps, in 312 s. The edges suite: 59 stories, 57
  pass, 2 skipped, 0 fail, 380 of 383 steps, in 471 s
  ([recorded](rust-board-05-evidence/stories-recorded.log),
  [edges](rust-board-05-evidence/stories-edges.log), the console of each beside them). The
  harness was driven with `--spec 8eab8c3d`: the Rust port has no bundle for `--image` to
  read (a finding below).
- **Every request of the host's table is sent and judged** (`tools/commands.py`, 00:25Z,
  [the table](rust-board-05-evidence/commands-main/commands.md)): 23 requests, 32 checks,
  none false. `showaddr` and `verify_address` answer as the legacy does; `set_mnemonic`,
  `addasset` and `dumpassets` are not in this build and the key is unchanged; the `backup`
  request of the legacy is taken and the bare word `backup` is refused.
- **The same source at `"z"` and with the five crates of the crypto stack at `3` passes the
  journeys on the board** (the table below), and at `opt-level = 2` the board refuses itself
  at boot: the fault of the CRC unit, the next subsection.
- **A fault of the CRC unit of the chip is found, measured and fixed.** A word written to the
  unit in the first cycle or two after the write that resets it is lost. The firmware puts a
  barrier after each reset now, and the check stays in the boot report.
- **The profile of the board, measured**: the size of six builds of one commit, what the text
  is made of, and what each costs on the board. For #45.

### The CRC unit of the chip loses a word written just after its reset

- **What was seen.** Among the images of the profile study was one built at `opt-level = 2`:
  1,962,516 bytes, `0xb34af61f`. On the board it refused itself at every boot (three: after
  the write, on a reset of its own, and when the journeys began): `identity: FAIL`,
  `image_unit: "FAIL"`, with `image_is_the_file: true`
  ([the worker's log](rust-board-05-evidence/candidates/o2/worker.log)). So the unit had
  read the whole image right, and the example `123456789` wrong. The same source at `"s"`,
  at `"z"` and with the five crates at `3` passed. The tools held: a board that does not
  agree with its own model is refused before any journey runs (`JourneyError: the device is
  not the one this run is for`); the next image of the study was written a minute later.
- **It is the code, not the model.** In the disassembly of that image the first word of the
  example is a constant the compiler held in a register, and it is stored to `DR` one
  instruction after the second of two writes of the reset bit of `CR` (`0x800a58c` and
  `0x800a590`, then the word at `0x800a598`); at `"s"` the first word is stored seventeen
  instructions after the reset
  ([the disassemblies](rust-board-05-evidence/crc-unit/disassembly-excerpts.txt)). The model
  the unit is held against was folded to a constant by the compiler (`unit == 0xAE24E09D`)
  and is right
  ([`model-of-the-unit.py`](rust-board-05-evidence/crc-unit/model-of-the-unit.py)).
- **Experiment 1** (01:46Z): an image with a function that feeds the example to the unit
  five ways and prints what it said. The check passed in that build (the code changed, and
  the compiler moved the writes), and the line of the experiment was left out by the
  console's short-line function, which holds 160 bytes. Nothing was learned: two faults of
  the experiment, both avoided after.
- **Experiment 2** (01:56Z,
  [`the console`](rust-board-05-evidence/crc-unit/experiment-2-console.log)):
  the register moves of the failing image in assembly, with `k` no-ops between the reset
  write and the word (`k` = 0..32), for one reset write and for two, each in a function of
  its own; and 256 tries of the firmware's own way, the clock reset included. The same on
  both boots:

  ```
  crc-probe: fresh=0/256 tight=0/256 one=[ 1:0x45d09418] two=[] rcc=[ 1] k0=0xae24e09d/0xae24e09d control=0xae24e09d
  ```

  One of 66 gaps lost the word: `k` = 1 after a single reset write, and the same gap after
  the clock reset. The value said, `0x45d09418`, is the example without its first word (the
  model says the same): the word is not garbled, it is lost. The gap of one instruction
  lost the word after one reset write and not after two: the phase of the clock of the bus
  counts, and the next experiment made it a variable of its own.
- **Experiment 3** (02:08Z,
  [`the console`](rust-board-05-evidence/crc-unit/experiment-3-console.log); the chip:
  `DBGMCU_IDCODE` `0x10006434`, revision `0x1000`, a Cortex-M4 r0p1):
  the phase made a variable. `p` no-ops before the reset write (`p` = 0..7; the clock of
  `APB1` is a quarter of the chip's), `g` after it (`g` = 0..3), 64 tries each, for four
  ways of the reset: one write, two writes, a write read back in `DR`, and a write followed
  by `dsb`. Each digit is how many of the 64 tries lost the word (`f`: 15 or more). The
  same line on both boots (rows: `g` = 0..3; columns: `p` = 0..7):

  ```
  crc-probe3: p0..7 g0..3 reps 64
    plain1=[0ffff0ff|ffffffff|00000000|00000000]
    plain2=[fff0ff0f|f00ff00f|00000000|00000000]
    read  =[0ff0f00f|00000000|00000000|00000000]
    dsb   =[00000000|00000000|00000000|00000000]
    cr1   =[0fffffff|0fffffff|0fffffff|0fffffff]
    drreset=[00000000|00000000|00000000|00000000]
    values=[ 0x45d09418]
  ```

  - One write: with nothing between it and the word, the word is lost at six phases of
    eight; with one instruction, at eight; with two or three, at none.
  - Two writes (what `Crc::new` and `digest` make): lost at six phases with nothing between
    the second and the word, at four with one instruction, at none with two or three.
  - The reset read back in `DR`: lost at four phases of eight when the word follows the
    read at once; kept with one to three instructions after the read. A read is not a wait.
  - `dsb` after the reset write: no word lost, at any of the thirty-two pairs, 64 tries
    each, on two boots.
  - What is read in that time: `CR` still says its reset bit set, and `DR` still says what
    it said before the reset, within three instructions after the write, at every phase.
    The reset has not taken effect yet.
- **The vendor's forum has it since 2017**, for an STM32F407, with the same three
  conclusions (one `nop` is not enough and two are; a `dsb` is; a read-back is not), and
  the reference manual names no time to wait:
  [`crc-unit-reset.md`](rust-board-05-evidence/crc-unit-reset.md). The reference manual of
  the family says of the reset bit only that it "can only be set, it is automatically
  cleared by hardware" (RM0090, the chapter of the CRC unit), and names no time; on this
  board the bit still reads set within three instructions after the write.
- **The fix** (`firmware/src/image.rs`, `start_over`): the unit is started over before each
  of its two computations, and a barrier follows the reset:

  ```rust
  fn start_over(crc: &mut Crc<'_>) {
      crc.reset();
      cortex_m::asm::dsb();
  }
  ```

  A first form of it read `DR` back instead, and passed on the board (eight instructions
  came between the read and the word in that build: `image_unit: PASS`, the journeys pass,
  [the log](rust-board-05-evidence/crc-unit/fix-read-back-o2-worker.log)). The third
  experiment says a read is not enough by itself, so the barrier replaced it before the
  change was committed.
- **Verified on the board, with the barrier**: at `opt-level = 2` (1,962,516 bytes,
  `0x705b49db`) `image_unit: PASS` at all seven readings of its window and the journeys pass
  ([the log](rust-board-05-evidence/crc-unit/fix-o2-dsb-worker.log)); at `"s"` (1,585,932
  bytes, `0x6fa73a47`) the same
  ([the log](rust-board-05-evidence/crc-unit/fix-s-dsb-worker.log)); then the image of `main`
  was written back and came up as before
  ([the log](rust-board-05-evidence/crc-unit/main-back-4-worker.log)).

### What the profile of the board costs

Six builds of `66d823a` with the real wallet, each in a target directory of its own: five
link and each of them was written to the board (four with the journeys on them, and the
image at `2` refused itself until the barrier was in), and the sixth does not link
([the table with the digests](rust-board-05-evidence/profile/table.md)):

| build | text | image | left of 2,097,152 | on the board |
|---|---|---|---|---|
| `opt-level = "z"` | 1,341,384 | 1,341,476 | 755,676 | `image_unit: PASS`, journeys pass |
| `opt-level = "s"` (the image of `main`) | 1,585,832 | 1,585,924 | 511,228 | `image_unit: PASS`, journeys pass |
| `"s"` and the five crates of the crypto stack at `3` | 1,691,704 | 1,691,796 | 405,356 | `image_unit: PASS`, journeys pass |
| `opt-level = 2` | 1,962,388 | 1,962,516 | 134,636 | **refuses itself**: `image_unit: FAIL` at three boots; passes with the barrier |
| `opt-level = 3` | does not link | | 5,900 over | |

- **`"z"` takes 244,448 bytes less than `"s"`** (1,341,476 against 1,585,924), **and
  `opt-level = 2` takes 376,592 bytes more**, for 134,636 left: not a build to put on the
  board by default, with the spec and the wallet still growing.
- **What the wallet's calls cost** (`!status`, the firmware's own figures, `w2-timing.py`;
  from run to run on one image they are the same to the millisecond):

  | image | load a mnemonic | review a transaction | sign | parse the spec | recover a key (a journey's total) |
  |---|---|---|---|---|---|
  | `"s"` (sixteen runs) | 871 ms | 5.65 s | 5.74 s | 269 ms | 35.6 to 36.9 s |
  | `"z"` | 1,057 ms | 5.84 s | 5.93 s | 443 ms | 36.2 s |
  | `"s"` + the five crates at `3` | 611 ms | 6.32 s | 6.41 s | 275 ms | 37.1 s |
  | `opt-level = 2` (two images) | 604 ms | 6.32 s | 6.42 s | 246 to 248 ms | 37.2 s and 40.5 s |

  The second calls of a run (after a key is made) are within 130 ms of the first. The crypto
  crates at `3`, and at `2`, do not make the wallet faster where the user waits: the two
  calls that make a review and a signing are 12 % longer than at `"s"`, for 105,872 bytes,
  and only the loading of a mnemonic is shorter (30 %). Smaller code is faster here: `"s"`
  and `"z"` review and sign in 5.7 to 5.9 s where `2` and `3` take 6.3 to 6.4 s. `"z"` saves
  244 KB and gives some of it back in time: the spec takes 65 % longer to parse (443 ms
  against 269) and a mnemonic 21 % longer to load. A journey's total is the host's work too,
  and it moves from run to run where the firmware's figures do not: between these images it
  says nothing.
- **What the text is.** At `"s"`, 889,584 bytes: `miniscript` 225,836 (25 %), the wallet
  71,870, `bitcoin` 68,690, the model 61,492, `serde_json` 40,932; the five crates of the
  crypto stack together 98,732 (11 %); 214,816 bytes are core and `alloc` code, not
  attributed ([by crate](rust-board-05-evidence/profile/size-s.txt)). The room goes into the
  descriptors the wallet and `miniscript` compile for each key type and each context, not
  into the cryptography: the largest functions are
  `specte_wallet::descriptor::Descriptor::read_with` (32,672 bytes),
  `Descriptor::from_tree` (18,974) and `Descriptor::parse_descriptor` (14,760), and
  `Miniscript::translate_pk_ctx` is compiled seven times over, once per pair of a key type
  and a context (7.8 to 8.5 KB each). That is where the next 100 KiB would come from, if it
  is needed.
- **The image is not independent of where it is built.** It carries absolute paths: 9 of
  the checkout (the files of `specte-crypto`, `specte-model` and `specte-wallet`, which the
  board's workspace names by a path outside its root, in the panic locations) and 1 of the
  target directory (`embassy-stm32`'s generated code). The same commit at `"s"` built
  three times on one host: 1,585,924 bytes in `specte-rs-mission-hw`, 1,585,844 in
  `specte-rs-mission` (a shorter path), and 1,585,932 in a target directory with a longer
  name. So the `image.crc32` of `!identity` names a build, not a commit: a manifest
  (`tools/firmware.py`) is good for the file it was made from, and the figures of the flash
  in a document are one build's.
- **Disclosed:** the first pass of the study (the variants at `"z"` and at `2`, the first
  time) was built into the shared target directory `/root/.cargo-target` before
  `CARGO_TARGET_DIR` was set for it. Nothing was committed from there, and every figure in
  this report comes from a build in a directory of this lane's own.

### The tools, changed on the board

- `tools/hw_worker.py`: `--writer openocd` (above), `DEMCR` read before and after a write
  by the debugger, writing nothing (`demcr_after_write` on the report); the whole flash is
  read to the bench host before any write; two writes that do not bring the board up leave
  it alone, with what ran before written back; `--no-journey` brings the board up and runs
  no journey; `--then` runs a command once the console is closed; the exit code is 0 when
  what was asked was done.
- `tools/journey.py`: four more journeys in the run (`derivation`, `passphrase`, `words24`,
  and the lock in `session`), each run alone too with `--probe`; a journey that fails on a
  defect the port still has says `KNOWN FAIL`, with the checks that fail, and does not
  count against the exit code; and a tool never taps what is not on the screen: a `click`
  that names no button the screen shows ends the journey, where the device would take it
  as another button (a finding below).
- Both were checked on the loopback first (all twelve pass there except `passphrase`,
  [the report](rust-board-05-evidence/loopback)), then on the board: seventeen board windows
  through `hw_worker.py`, fifteen of them with a write.

### Findings for other lanes

- **For the research lane** (`tools/run_stories.py` is theirs): with `--image` on a raw
  image file it stops on a `TypeError` (line 277, `got[0][:16]`) instead of saying that
  the file is not a bundle ([the log](rust-board-05-evidence/stories-crash)). The Rust port
  has no bundle; `--spec <commit>` is the way to drive it.
- **For the wallet-stack lane** (`rust/model`): `match_templated` (`rust/model/src/lib.rs:859`)
  is true for any clicked label, so a `click` that names no button on the screen acts as
  the first entry of a templated menu. The tools refuse such a click now; the model does
  not.
- **For the wallet-stack lane**, defect 5: a passphrase entered in the settings does not
  change the key. The legacy derives the key again from its words with the passphrase
  (`set_mnemonic(password=..)`, `src/specter.py:402`); the port goes on answering the key
  of the words alone: the fingerprint stays `73c5da0a` where BIP-39 with that passphrase
  gives `6090b661`. `tools/journey.py --probe passphrase` says `KNOWN FAIL` until it is
  fixed ([what the journey saw](rust-board-05-evidence/passphrase-explore)).
- **For #45**: the evidence above. `"s"` is what `main` runs on the board and what this
  report proves; `2` does not fit with a margin and trips the CRC unit; the crypto crates
  at `3` are not a gain where the user waits; `"z"` saves 244 KB and gives 65 % back on the
  time to parse the spec and 21 % on the time to load a mnemonic.

## State

- **The board** (the place `f469-specter-film`): on the image of `main`, `0x67608587`,
  booted on a reset of its own, as the last journey left it; the place is given back and
  the ledger of seats (`/root/bench/SEATS.md`) has a released entry for every hold of the
  window.
- **The branch** `board/main-on-the-board`, pushed: three commits on `66d823a` (the
  tools, the fix of `image.rs`, the README and this report with its evidence) and the ones
  after them that wrote these lines. Pull request #48 against `main`, open, not merged: the owner's
  word merges it. `main` is not touched by this lane outside the ledger.
- **The gate on the merge of the branch onto `main`** (`tools/gate.sh all` in the
  coordinator's worktree, the three commits merged onto `main` at `367f92f`, 03:29Z to
  03:30Z): PASS. The spec is whole (0 integrity errors) and its stories replay in the model
  (120 of 120); the Robot suites pass on the three executors (61 of 61 each); the Rust model
  replays the stories (every crate `ok`); the port map has no dangling reference. The two
  commits after it change this report and the evidence of its last runs only, and the gate
  said PASS on each head too; the evidence for each head is a comment on the pull request.
- **Left on disk**: the lane's worktree (`/root/src/worktrees/specte-rs-mission-hw`), the
  scratch of the window under `/tmp/opencode/mission`, and fifteen whole reads of the flash
  under `/opt/bench/backups/` on the bench host (Cleanup). The scratch worktree of the
  experiments and this lane's target directories were removed at the close of the window.
- **Nothing is left running** that this window started: no worker, no console, no
  `st-util`, no Bitcoin Core of a journey (the tool starts one for a run and stops it after).

## Validation

- `tools/journey.py` on the board through `tools/hw_worker.py`: sixteen times on the image of
  `main` (00:18Z to 07:40Z), twelve journeys each, eleven PASS and `passphrase` KNOWN FAIL;
  the same at `"z"`, at `"s"` with the five crates at `3`,
  at `2` with the read-back form of the fix and at `2` and at `"s"` with the barrier; at `2`
  without the fix refused at `identity` (three boots), no journey ran.
- `tools/commands.py` on the board: 23 requests, 32 checks, none false.
- `tools/run_stories.py`: recorded 35/38 pass (3 skipped), edges 57/59 pass (2 skipped).
- `cargo host-test` in `rust/board`, `ruff` on the two tools: no finding this lane added
  (the ones `ruff` names were there before, under this host's configuration).
- The three experiments of the CRC unit: the lines above, the same on two boots each.
- `python3 w2-crc-model.py`: the model's value of the example is `0xae24e09d`, what the
  unit says when it is well; the first word lost is `0x45d09418`, what it said when it was
  not.

## Blockers

- None for this lane. Two decisions are the owner's: #45 (the profile of the board), and
  whether the fix of `image.rs` rides in this pull request or is split out.

## Next

- The owner's word on #45 and on pull request #48.

## Cleanup

- `/root/src/worktrees/specte-rs-mission-hw` (branch `board/main-on-the-board`): `kept` until
  pull request #48 is merged or closed.
- `/tmp/opencode/mission/w2-exp-tree` (the scratch worktree of the experiments, at `66d823a`
  with the generated probes, nothing of it for commit): `gc-ready`, and removed at the close
  of the window (`git worktree remove --force`; the generators and the diff of the probes
  are in the evidence).
- Target directories of this lane (`/root/.cargo-target-specte-mission-*`): `gc-ready`, and
  removed at the close of the window.
- `/tmp/opencode/mission` (logs, consoles, images): `kept` until pull request #48 is merged,
  then `gc-ready`.
- Evidence committed with this report: `rust-board-05-evidence/` (no image file in it; the
  digests are in `images.json`).
- The reads of the flash on the bench host (`/opt/bench/backups/specte-before-20261209-*.bin`,
  2 MiB each): `kept` until the image of `main` with the barrier is on the board in a later
  window; the owner may delete them after.
