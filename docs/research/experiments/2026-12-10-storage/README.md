# The card is a file: the port writes what the legacy writes, and the suites prove it

Date: 2026-12-10 (lane `storage`, one shot, on the host ai-legion-small; no board was touched).
Issues: #136 (steps 2 and 3 of its plan), #54 (milestone 2), #171 (the BIP-85 of the firmware),
#177 (the way back from an alert of a save), #172 (the pull request of the lane). The runs were
made on the branch `board/storage-seam` at `cf3812d`, with a build directory of its own.

## Question

The five stories that save a file passed on `main` with a loopback that said a card was present
and wrote nothing (`2026-12-10-virtual-board.md`): the suites proved the screens, not the
storage. With a storage behind the seam and a card that is a FAT image, three things are asked:

1. Do both story suites pass on the loopback with the real wallet **and a card**, none skipped?
2. Is what is in the image afterwards what the legacy writes: its names, its bytes?
3. Does a test that reads the file fail where nothing was written?

## Method

- **The seam.** `Storage` in `rust/model/src/storage.rs` (present, list, exists, read, write,
  remove; every call answers an error that says what happened). The two flags of the card
  (`sd_absent`, `file_exists`) are answered by the card when a guard reads them. The write is an
  effect of the row the legacy writes in (`rust/model/src/saves.rs`): one function per save
  names the file, cited to the file and line of the legacy, and the same function names the file
  of the write.
- **The card.** `rust/board/card`: `fatfs` 0.3.6 over a block device; on the host the device is
  the image file. The loopback takes `--sd=<image>`; `loopback_console.py --sd IMAGE --sd-keep
  DIR` gives every device a copy of the image, so that a fresh device has a fresh card.
- **What reads an image is never the port.** `rust/board/tools/sdcard.py`: `make` (`mkfs.vfat
  -I`: raw, as the legacy mounts its card), `list`, `cat`, `put`, `get` (`mtools`), `fsck`
  (`fsck.fat -n`).
- **The expectations are the legacy's own.** `rust/board/tools/legacy_files.py` runs the
  functions of the legacy under CPython, from its tree (`Descriptor.branch`, `add_checksum`,
  `XpubApp._dump_account`, `bip85.derive_*` of the embit the firmware vendors), with a keystore
  that answers what the legacy's keystore answers for the test mnemonic. For a key made on the
  device the bytes cannot be known in advance: there the form of the file is checked
  (`verify_run.py`: the checksum of BIP-380, every key decodes and sits at its depth and index,
  the mnemonic is one BIP-39 accepts).
- **Three kinds of runs**, each kept here:
  1. both suites through `tools/run_stories.py` against the console with a card
     (`run_suites.sh`), then `verify_run.py` on the card of every story;
  2. A/B/A on the five stories (`run_aba.sh`): A is `main` at `2a6c24c` in a plain copy, with
     its loopback changed in the copy alone to answer `"sd": true`; B is the head;
  3. mutations: the write put out, the file left under its temporary name, a newline added,
  the question before a file removed, the failure of the card swallowed
     (`mutation-model.txt`, `mutation-device.txt`).
- And beside them: `cargo test -p specte-model`, `-p specte-wallet`, `-p specte-crypto`;
  `cargo host-test` and `cargo build` in `rust/board`; the Python tests of the tools of the
  board (`host-checks.txt`); the journey of the card (`journey-card.json`).

## Result

### 1. Both suites, with the real wallet and a card (`suite-recorded.log`, `suite-edges.log`)

| run | suite | stories | pass | skipped | fail | steps judged | cards wrong |
|---|---|---|---|---|---|---|---|
| head `cf3812d`, wallet and card | `recorded` | 38 | 38 | 0 | 0 | 256 | 0 of 38 |
| head `cf3812d`, wallet and card | `edges` | 59 | 59 | 0 | 0 | 383 | 0 of 59 |
| `main` `cd4e6de`, wallet, no card (the note of the morning) | `recorded` | 38 | 35 | 3 | 0 | 253 | |
| `main` `cd4e6de`, wallet, no card (the note of the morning) | `edges` | 59 | 57 | 2 | 0 | 380 | |

97 stories, 0 skipped, 0 fail. The three and the two that were skipped are the card: they run
now, and each leaves one file on its card (`suite-cards.txt` has the listing of every card;
`suite-cards.json` what was checked):

| story | what it saves | the file on its card | bytes |
|---|---|---|---|
| `crawl.013` | the descriptor of the wallet `Default` | `Default.json` | 188 |
| `crawl.019` | a mnemonic of BIP-85, 12 words, index 1 | `bip85-<fingerprint>-mnemonic-12-1.txt` | 72 to 74 |
| `crawl.020`, `edge.007` | one key, `m/84h/1h/0h` | `<fingerprint>-84h-1h-0h.txt` | 111 |
| `edge.036` | every key of the account 0, Specter-DIY | `specter-diy-<fingerprint>-0-all.txt` | 798 |

Every other card is empty; every card is clean for `fsck.fat -n`; no `<name>.tmp` is left.

### 2. The bytes are the legacy's (fixed key: the test mnemonic)

`rust/board/tools/test_sdcard.py` and the journey of the card drive the loopback with the real
wallet, load the test mnemonic, and read the image back with the DOS tools. Seven files, each
equal, byte for byte, to what the legacy's functions write (`journey-card/card/`):

| file | bytes | made by |
|---|---|---|
| `Default.json` | 188 | `Descriptor.branch(0)`, `add_checksum`, the object of `export_menu` |
| `specter-diy-73c5da0a-0-all.txt` | 798 | `XpubApp._dump_account`, six lines |
| `ckcc-73c5da0a-0-all.json` | 1,981 | `XpubApp._dump_account`, the JSON of Cold Card |
| `73c5da0a-84h-1h-0h.txt` | 111 | the key of the screen, `tpub…` |
| `bip85-73c5da0a-mnemonic-12-1.txt` | 73 | `bip85.derive_mnemonic` |
| `bip85-73c5da0a-wif-1.txt` | 52 | `bip85.derive_wif` |
| `abandon.txt` | 93 | the words of the mnemonic |

The wallet's answers are held to the same files in Rust (`rust/crypto`,
`the_files_are_the_legacy_s`, against `rust/crypto/tests/files-of-the-legacy/`). No newline
where the legacy writes none; one after every line of the account file of Specter-DIY.

### 3. A/B/A on the five stories (`aba/`)

| run | the five stories | files in their cards |
|---|---|---|
| A1: `main` at `2a6c24c`, its loopback saying `"sd": true` | 5 pass | 0 |
| B: the head `cf3812d`, with an image | 5 pass | 5 |
| A2: `main` again | 5 pass | 0 |

`aba/binaries.txt` has the SHA-256 of the two loopbacks. The copy of `main` is `git archive
2a6c24c` under a directory of work, not a worktree; its loopback differs from the one built
from `main` by one word (`"sd": false` made `true`), and by nothing else.

The stories pass in A and in B alike: they judge screens. The check of the files tells them
apart.

### 4. Mutations (`mutation-model.txt`, `mutation-device.txt`; `mutate_model.sh` makes the first)

Each mutation was made in the source, the tests were run, and the source was put back; the
last line of each log is the run on the source as it is.

| mutation | `rust/model/tests/storage.rs` (7) | the card crate (7) | `test_sdcard.py` (9) | the journey of the card | the five stories |
|---|---|---|---|---|---|
| **MU1**: the write put out (its call commented) | 6 fail; and the journal of the stand-ins says 7 stories pass through fewer | (not its code) | 5 fail | **FAIL**: `DosFailed: mtype could not read Default.json` | **5 pass, 0 files in their cards** |
| **MC1**: the file left under `<name>.tmp` (no rename) | | 5 fail | 2 fail: `test_every_save_writes_the_file_of_the_legacy`, `test_the_second_save_asks_and_cancel_keeps_the_old_bytes` | **FAIL**: the same error | **5 pass**, 5 files named `*.tmp` |
| **MC2**: a newline written after the content | 3 fail | 5 fail | 2 fail (the same two) | **FAIL**: `the_files_are_the_legacy_s_under_its_names`, `the_bytes_are_the_legacy_s` | 5 pass |
| MU2: the name of the mnemonic of BIP-85 says `words` for `mnemonic` | 2 fail | | | | |
| MU3: a newline after the content (in the model) | 3 fail | | | | |
| MU4: no question before a file that is there | 4 fail | | | | |
| MU5: the failure of the card swallowed (a success shown) | 2 fail | | | | |
| none (the source as it is) | 7 pass | 7 pass | 9 pass | PASS | 5 pass, 5 files |

The tests that read a file fail for every mutation that changes a file, and the journey of the
card fails with it. The five stories pass under MU1, MC1 and MC2 as under the source as it
is: they judge screens.

Under MU1 the journal of the stand-ins says it too: with the write gone the memory card has
no line to write, and seven stories pass through fewer stand-ins than
`rust/model/tests/fallbacks.json` keeps.

A mutation that does not compile is no evidence: the script says so and goes on (a first MU2,
which dropped an argument of a `format!`, was refused by the compiler).

### 5. The negative ways (`test_sdcard.py`)

Without `--sd`: `!status` says `"sd": false`, and each save ends in the error of the legacy
(`Wallet error`, `Application error`, `Unknown error`, `Keystore error`). A damaged boot sector:
the card is there, every save ends in `Unknown error`, and the image is unchanged, byte for
byte. A card filled from the host: `Unknown error`, no file, the volume clean. A card told to
fail between the question and the write (`--sd-fail=1`): "Overwrite?" is asked, Confirm ends in
`Unknown error`, and the old file is as it was. A file that is there already: "Overwrite?" is
asked before anything is written; Cancel keeps the old bytes.

## What this says

1. **A success screen now stands for a file.** On the port, each of the five stories leaves the
   file the legacy names, and the bytes are the legacy's where the key is known.
2. **Milestone 2 is reached in the virtual loopback, the card included**: 97 of 97 stories,
   none skipped, with the wallet and a card.
3. **The suites alone cannot tell a storage from its screen** (A and B pass alike). What tells
   is a test that reads the card with a tool that is not the port. The journey of the card and
   the tests of the card are that, and they fail under every mutation above.
4. **The BIP-85 of the firmware is the published BIP-85** (#171; the first version of this
   note and of the issue said otherwise, and was wrong): the words in
   `bip85-…-mnemonic-12-1.txt` are what the embit the firmware vendors derives, and what the
   vectors of `bip-0085.mediawiki` say for their key. The module of the port is held to the
   vectors of the BIP, to the firmware's answers and to `bip85_extended` 1.1.0 by its tests.

## What it does not say

- **Nothing of the board.** The card is a file on a host. The slot of the board has no backend
  (`fatfs` without `std` needs a nightly toolchain; the BSP has no driver of the slot: #172).
- **The bytes are the legacy's for the test mnemonic alone.** For a key made on the device the
  files are checked for their form and their consistency, not against the key: the legacy's
  functions need the words, and the stories mask them.
- **The card as a host is not ported.** "Open SD card file" still answers "No matching files
  found on the SD card" whatever the card holds: every card is empty when a story begins, so
  the answer is true in these runs, and it would be false on a card with a `.psbt`, `.txt` or
  `.json` file (the import and the signed file of `src/hosts/sd.py` are another unit).

## Limits

- The files carry no time: `fatfs` writes `1980-00-00 0:00` (its default `TimeProvider`), where
  the legacy stamps the clock of the device.
- The port shows the screen under an alert of a save twice on the way back (#177): the drives
  of the card take the extra tap.
- The alert of BIP-85 says `{{Mnemonic|Data}} is saved as`: the prose alternation of the spec,
  printed as it is; the legacy says `Mnemonic` or `Data`. Not changed here.
- The state `error` of the model shows the title of the error alone, where the legacy shows its
  message too: every error row of the spec, not the card's.
- `tools/gen_port_map.py --check` cannot check without the outputs of a gate, which this lane
  does not run; `tools/legacy_map.py --check` says `STALE` (the three prompts added to the spec
  are unmapped in `port/map.json` until the gate regenerates the port map). Both files are left
  as they are.
- One run of each: the figures are those of these runs, on this host, on this day.
- **The seam costs flash.** The firmware, release, the profile of the board (`host-checks.txt`):
  with the wallet 1,654,892 bytes of text where `main` at `2a6c24c` has 1,621,564 (+33,328);
  442,176 are left of the 2 MiB. The firmware has the absent card: the slot of the board has no
  backend, and a save on the board shows the error of the legacy, never a success with nothing
  written.

## Reproduce

From the checkout, with `mkfs.vfat`, `mtools` and `fsck.fat` on the host, and
`SPECTER_LEGACY_ROOT` naming the tree of the legacy (its `f469-disco/libs/common/embit/src` and
its `src`):

    .venv/bin/python -m unittest discover -s rust/board/tools -p 'test_*.py'
    .venv/bin/python rust/board/tools/journey.py --loopback --real --card --no-core --out build/journey-card
    docs/research/experiments/2026-12-10-storage/run_suites.sh . build/storage-run <label>
    docs/research/experiments/2026-12-10-storage/verify_run.py --keep build/storage-run/<label>/recorded --suite recorded
    docs/research/experiments/2026-12-10-storage/verify_run.py --keep build/storage-run/<label>/edges --suite edges
    docs/research/experiments/2026-12-10-storage/run_aba.sh . build/aba 2a6c24c <label>

## Next

- The backend of the slot of the board (#172 says what it needs): then the journeys and both
  suites on the board with a card in it (#39, #54).
- The card as a host: the import of a transaction and the signed file back (`src/hosts/sd.py`).
- #177, and the three limits above, each a small change to the spec with a test beside it.
