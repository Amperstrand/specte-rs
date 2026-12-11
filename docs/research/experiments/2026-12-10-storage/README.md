# The card is a file: the port writes what the legacy writes, and the suites prove it

Date: 2026-12-10 and 11 (lane `storage`, one shot, on the host ai-legion-small; no board was
touched). Issues: #136 (steps 2 and 3 of its plan), #54 (milestone 2), #171 (the BIP-85 of the
port), #172 (the pull request of the lane), #177 and #188 (the way back from an alert of a
save), #193 (a test that grew to 19.9 GB), #194 (the alert of an error), #196 (the obligations
ledger and the lines of the card), #197 (the numeric screens of the legacy).

**Where the numbers come from.** One run of `evidence.sh` at `ae166b7` (with `main` at
`dd3e799` merged: the story runner that judges a look and a request with a confirm, and the
wire protocol of #178 in the loopback and its console), every build and every test under a
memory ceiling: the four story suites, the journeys, A/B/A, the checks and the mutants.
`run-final.log` is the log of the run, and every file read below is what that run kept, made
by the scripts as they are in this directory. The commit after `ae166b7` is these files and
this text.

## Question

The five stories that save a file passed on `main` with a loopback that said a card was
present and wrote nothing (`2026-12-10-virtual-board.md`): the suites proved the screens, not
the storage. With a storage behind the seam and a card that is a FAT image, three things are
asked:

1. Do the story suites pass on the loopback with the real wallet **and a card**, none skipped?
2. Is what is in the image afterwards what the legacy writes: its names, its bytes?
3. Does a test that reads the file fail where nothing was written?

## Method

- **The seam.** `Storage` in `rust/model/src/storage.rs` (present, list, exists, read, write,
  remove; every call answers an error that says what happened). The two flags of the card
  (`sd_absent`, `file_exists`) are answered by the card when a guard reads them. The write is
  an effect of the row the legacy writes in (`rust/model/src/saves.rs`): one function per
  save names the file, cited to the file and line of the legacy, and the same function names
  the file of the write.
- **The card.** `rust/board/card`: `fatfs` 0.3.6 over a block device; on the host the device
  is the image file. A file is written under a temporary name and put under its own once it
  is whole on the device; no room is said before anything is written. The loopback takes
  `--sd=<image>`; `loopback_console.py --sd IMAGE --sd-keep DIR` gives every device a copy of
  the image, so that a fresh device has a fresh card.
- **What reads an image is never the port.** `rust/board/tools/sdcard.py`: `make` (`mkfs.vfat
  -I`: raw, as the legacy mounts its card), `list`, `cat`, `put`, `get` (`mtools`), `fsck`
  (`fsck.fat -n`).
- **The expectations are the legacy's own.** `rust/board/tools/legacy_files.py` runs the
  functions of the legacy under CPython, from its tree (`Descriptor.branch`, `add_checksum`,
  `XpubApp._dump_account`, `bip85.derive_*` of the embit the firmware vendors, imported from
  the tree and never from an embit installed on the host), with a keystore that answers what
  the legacy's keystore answers for the test mnemonic. For a key made on the device the bytes
  cannot be known in advance: there the form of the file is checked (`verify_run.py`: the
  checksum of BIP-380, every key decodes and sits at its depth and index, a mnemonic is one
  BIP-39 accepts).
- **The runs**, each kept here and made by `evidence.sh`:
  1. the four story suites through `tools/run_stories.py` against the console with a card
     (`run_suites.sh`), then `verify_run.py` on the card of every story;
  2. the journeys on the loopback, the one of the card included (`journey.py --card`);
  3. A/B/A on the five stories (`run_aba.sh`): A is `main` at `2a6c24c` in a plain copy, with
     its loopback changed in the copy alone to answer `"sd": true`; B is the head;
  4. the mutants (`mutate_model.sh`, `mutate_device.sh`, `mutate_bip85.sh`);
  5. every check (`checks.sh`).
- `legacy_root.sh` makes the tree of the legacy as the tools read it (`SPECTER_LEGACY_ROOT`);
  `ceiling.sh` is what every script sources to run under a memory ceiling, or refuse.

## Result

### 1. The four story suites, with the real wallet and a card (`suite/`)

| suite | stories | pass | skipped | fail | cards wrong |
|---|---|---|---|---|---|
| `recorded` | 38 | 38 | 0 | 0 | 0 of 38 |
| `edges` | 59 | 59 | 0 | 0 | 0 of 59 |
| `wallet_types` | 4 | 4 | 0 | 0 | 0 of 4 |
| `ways_back` | 9 | 9 | 0 | 0 | 0 of 9 |

110 stories, 0 skipped, 0 fail (`suite/verify.txt`; the logs are `suite/<suite>.log`, the
listing of every card `suite/<suite>-cards.txt`, what was checked of each
`suite/<suite>-cards.json`; `suite/loopback.sha256` is the binary that was driven). On
`main` at `cd4e6de`, without a card, the three and the two that were skipped are these very
stories: they run now, and each leaves one file on its card:

| story | what it saves | the file on its card | bytes |
|---|---|---|---|
| `crawl.013` | the descriptor of the wallet `Default` | `Default.json` | 188 |
| `crawl.019`, `ways_back.bip85_mnemonic_saved` | a mnemonic of BIP-85, 12 words, index 1 | `bip85-<fingerprint>-mnemonic-12-1.txt` | 68 to 82 in the runs made (81 and 72 in this one) |
| `crawl.020`, `edge.007` | one key, `m/84h/1h/0h` | `<fingerprint>-84h-1h-0h.txt` | 131 |
| `edge.036` | every key of the account 0, Specter-DIY | `specter-diy-<fingerprint>-0-all.txt` | 798 |
| `ways_back.bip85_wif_saved` | a WIF of BIP-85, index 1 | `bip85-<fingerprint>-wif-1.txt` | 52 |
| `ways_back.bip85_xprv_saved` | an xprv of BIP-85, index 1 | `bip85-<fingerprint>-xprv-1.txt` | 111 |
| `ways_back.bip85_entropy_saved` | 32 bytes of entropy of BIP-85 | `bip85-<fingerprint>-hex-32-0.txt` | 64 |
| `ways_back.mnemonic_saved` | the mnemonic in plaintext | `<first word>.txt` | 74 to 83 in the runs made (76 in this one) |

Every other card is empty; every card is clean for `fsck.fat -n`; no temporary file is left.
The key of these stories is made on the device, so their files are checked for their form.

### 2. The bytes are the legacy's (fixed key: the test mnemonic)

`rust/board/tools/test_sdcard.py` and the journey of the card drive the loopback with the real
wallet, load the test mnemonic, and read the image back with the DOS tools. Nine files in the
journey of the card (`journey/`), each equal, byte for byte, to what the legacy's functions
write, and four more in the test of a range of accounts:

| file | bytes | made by |
|---|---|---|
| `Default.json` | 188 | `Descriptor.branch(0)`, `add_checksum`, the object of `export_menu` |
| `specter-diy-73c5da0a-0-all.txt` | 798 | `XpubApp._dump_account`, six lines |
| `ckcc-73c5da0a-0-all.json` | 1,981 | `XpubApp._dump_account`, the JSON of Cold Card |
| `73c5da0a-84h-1h-0h.txt` | 131 | the key of the screen: the origin, then the key in the version SLIP-132 gives its account type |
| `bip85-73c5da0a-mnemonic-12-1.txt` | 73 | `bip85.derive_mnemonic` |
| `bip85-73c5da0a-wif-1.txt` | 52 | `bip85.derive_wif` |
| `bip85-73c5da0a-xprv-1.txt` | 111 | `bip85.derive_xprv` |
| `bip85-73c5da0a-hex-32-1.txt` | 64 | `bip85.derive_hex` |
| `abandon.txt` | 93 | the words of the mnemonic |
| `specter-diy-73c5da0a-1-3.txt`, `ckcc-73c5da0a-{1,2,3}-all.json` | | `_dump_account` for each account of a range |

The wallet's answers are held to the same files in Rust (`rust/crypto`,
`the_files_are_the_legacy_s`, against `rust/crypto/tests/files-of-the-legacy/`). No newline
where the legacy writes none; one after every line of the account file of Specter-DIY.

The twelve journeys pass (`journey-run.log`): identity, recover, export, **card**, export-more,
derivation, passphrase, session, reset, generate, again, words24.

### 3. A/B/A on the five stories (`aba/`)

| run | the five stories | files in their cards |
|---|---|---|
| A1: `main` at `2a6c24c`, its loopback saying `"sd": true` | 5 pass | 0 |
| B: the head `ae166b7`, with an image | 5 pass | 5 |
| A2: `main` again | 5 pass | 0 |

`aba-run.log` has the SHA-256 of the two loopbacks. The copy of `main` is `git archive
2a6c24c` under a directory of work, not a worktree; its loopback differs from the one built
from `main` by one word (`"sd": false` made `true`), and by nothing else.

The stories pass in A and in B alike: they judge screens. The check of the files tells them
apart.

### 4. Mutations (`mutation-model.txt`, `mutation-device.txt`, `mutation-bip85.txt`)

Each mutant is made in the source, the tests are run, and the source is put back from git.
The last block of `mutation-device.txt` is the run on the source as it is; the other two
logs end with the state of git after the restore (no change, no `MUTATION`), and
`evidence.sh` refuses to end well if `rust/`, `spec/` or `tools/` are not as committed. A
mutant is no evidence if its
anchor is not found, if it does not compile, or if a test grows under it and the ceiling
kills it: the script says so, counts it, and exits 1. None of the 24 is.

**The model** (`mutate_model.sh`, at `ae166b7`): the tests of the storage are 12. None of
the thirteen made a test grow.

| mutant | tests that fail |
|---|---|
| **MU1**: the write put out | 10 of 12, and the replay of the stories |
| MU2: the name of the mnemonic of BIP-85 says `words` | 3 |
| MU3: a newline after the content | 4 |
| MU4: no question before a file that is there | 6 |
| MU6: the alert of an error cannot be left | 2 |
| MU7: the card answers `file_exists` for a row that saves nothing | 1 |
| **MU8**: the end of its own that a range has, put out | 2, on their counts: no test grows |
| **MU5**: the failure of the card shown as success | 3 |
| MU9: an index of BIP-85 cut to what fits | 1 |
| MU10: a range not refused whole before its first file | 1 |
| MU11: a range in Cold Card without its card says the line of the mount | the unit test of the lines |
| MU12: an account number cut to what fits | 1 |
| MU13: an entry too large to hold, read as zero | 1 |

**The card** (`mutate_device.sh`): the tests of the crate are 9, those of the tools 11; the
five stories are run on the loopback built with the mutant.

| mutant | the card crate | `test_sdcard.py` | the journey of the card | the five stories |
|---|---|---|---|---|
| **MD1**: the write put out | 7 fail | 7 fail | **FAIL**: `DosFailed: mtype could not read Default.json` | **5 pass, 0 files in their cards** |
| **MD2**: the file stays under its temporary name | 6 fail | 2 fail, 1 error | **FAIL**: the same error | **5 pass**, 5 files named `*.tmp` |
| **MD3**: a newline after the bytes | 6 fail | 3 fail | **FAIL**: `the_files_are_the_legacy_s_under_its_names`, `the_bytes_are_the_legacy_s` | 5 pass, 5 files |
| MD5: the card says a file is not there | 3 fail | 3 fail | pass | 5 pass, 5 files |
| MD4: no room is not said before anything is written | 1 fail | 1 fail | pass | 5 pass, 5 files |
| MD6: a directory without a free entry is not a card without room | 1 fail | 1 fail | pass | 5 pass, 5 files |
| none (the source as it is) | 9 pass | 11 pass | pass | 5 pass, 5 files |

**The BIP-85** (`mutate_bip85.sh`): five mutants of `rust/wallet/src/bip85.rs` (the HMAC keyed
with another message, the halves of the xprv swapped, the mnemonic under the application of
the xprv, the WIF from the second half, a byte of hex in uppercase); each fails 3 or 4 of the
5 tests of the module, and each is seen by `the_crate_of_the_ecosystem_derives_the_same`.

The tests that read a file fail for every mutation that changes a file, and the journey of the
card fails with it. The five stories pass under every mutant of the card as under the source:
they judge screens.

### 5. The negative ways (`test_sdcard.py`)

Without `--sd`: `!status` says `"sd": false`, and each save ends in the error of the legacy
(`Wallet error`, `Application error`, `Unknown error`, `Keystore error`); OK on it returns to
the main menu. A damaged boot sector: the card is there, every save ends in `Unknown error`,
and the image is unchanged, byte for byte. A card filled from the host: `Unknown error`, no
file, the volume clean. A root directory that is full (512 entries on the
image `mkfs.vfat` makes here, and a file takes two or more): a new file is refused with
"the card is full", and so is the replacement of a file the card holds, which stays as it
is. A card told to fail between the question and the write (`--sd-fail=1`): "Overwrite?" is
asked, Confirm ends in `Unknown error`, and the old file is as it was. A file that is there
already: "Overwrite?" is asked before anything is written; Cancel keeps the old bytes. A
range of accounts, 3 to 1 and 1 to 3: one file in the format of Specter-DIY, three in the
format of Cold Card, the bytes of the legacy.

### 6. Every check (`host-checks.txt`, `checks.sh`)

`cargo test --workspace` in `rust/`; `cargo host-test` in `rust/board`; the firmware builds
for the board; the example of the device builds for the host; the 114 tests of the tools of
the board (2 skipped: a seat of the bench, and the serial client of the wire, which needs
`socat`); `tools/validate_spec.py`: integrity errors 0, stories
failed 0/141; what is generated is what the tools write (the `--check` of `compile_spec`,
`gen_robot` and `legacy_map` exit 0). `tools/gen_port_map.py --check` cannot check without
the outputs of the gate, which this lane does not run.

### 7. The queue of the host (`host-queue-result.json`)

The head itself, `ae166b7`, verified by the queue of the host (`verify-commit.sh`: a
worktree of its own, a venv of its own, every step under a ceiling, the suites in a
namespace of the network): every step exits 0 (the Rust tests of the workspace, those of the
device crate, the firmware for the board, the example for the host, the three story suites
of `tools/run_stories.py`). Its loopback has **no card**, so the five stories that save are
skipped there, as they are on `main`: 101 stories, 96 pass, 5 skipped, 0 fail. With a card
they run (section 1).

## The growth of a test (#193)

On 2026-12-10 the binary of the tests of the storage grew to 19.9 GB on the host, which was
rebooted at the owner's word. Two causes: a mutation left in the tree by a run cut short and
committed unseen (`e6d81e7`: the write of a save no longer answered its error), and a loop
whose end was the card's alone. What holds it, and the logs under a ceiling of 2G, are in
`growth/README.md`: at `e6d81e7` the binary is killed at 2022 MiB; with the fix (`5265257`)
the ten tests of then pass in 0.77 s and it holds 12 MiB at most. Every script of this
directory runs under a ceiling or refuses (`ceiling.sh`).

## What this says

1. **A success screen now stands for a file.** On the port, each of the ten stories that save
   leaves the file the legacy names, and the bytes are the legacy's where the key is known.
2. **Milestone 2 is reached in the virtual loopback, the card included**: 110 of 110 stories,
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
  (the third change of the brief was not made: `fatfs` without `std` needs a nightly
  toolchain, and the BSP has no driver of the slot). The firmware has the absent card: a save
  on the board shows the error of the legacy, never a success with nothing written.
- **The bytes are the legacy's for the test mnemonic alone.** For a key made on the device the
  files are checked for their form and their consistency, not against the key: the legacy's
  functions need the words, and the stories mask them.
- **The card as a host is not ported.** "Open SD card file" still answers "No matching files
  found on the SD card" whatever the card holds. Every card is empty when a story begins, so
  the answer is true in these runs; a session that saves a file and then opens the card would
  see the difference. `Storage::list`, `read` and `remove` are there for it; the import and
  the signed file of `src/hosts/sd.py` are another unit.
- **One run of each.** The figures are those of these runs, on this host, on this day.

## Limits

- **The journal of the stand-ins owes more, and the ledger does not read it** (#196). Twelve
  stories pass through more stand-ins than on `main`, and three kinds of stand-in have no
  class in `tools/obligations.py`, whose `--check` refuses this tree. For the owner.
- **A directory without room is a card without room for any save**, the replacement of a
  file the card holds included, which stays as it is: the legacy truncates that file where
  it is and goes on. The write of the port is whole or none, and needs a temporary file
  beside the old one. And where the directory has fewer free entries than a long name
  needs, `fatfs` may have written part of that name when it stops: an entry that belongs to
  no file, which `fsck` reports and takes back.
- The files carry no time: `fatfs` writes `1980-00-00 0:00` (its default `TimeProvider`),
  where the legacy stamps the clock of the device.
- The alert of BIP-85 says `{{Mnemonic|Data}} is saved as`: the prose alternation of the spec,
  printed as it is; the legacy says `Mnemonic` or `Data`. Not changed here.
- The spec model shows the alert of an error with Back and no way out of it, where the legacy
  shows OK and returns to the main menu (#194). The Rust model does what the legacy does.
- The numeric screens of the legacy refuse a number from 2^31 on, and the spec has no row for
  it (#197): the Rust model refuses at the save, with the line of the legacy, and writes
  nothing; the screens before the save are shown all the same.
- A range has an end of its own in the port, `FILES_OF_ONE_SAVE` (1024 files; #193). The bound
  is the port's and not the legacy's: past it the save ends with the line of a card that has
  no room, where the legacy would go on. It is above what the root directory of a FAT12 or
  FAT16 card holds.
- Past that bound, and on a card that is full, the port says `Unknown error: the card is
  full`; by its `handle_exception` (src/specter.py:145-154) the legacy shows the alert of an
  error it did not expect, with the traceback of the exception (`OSError`). Read in the
  source: no card was filled at the board.
- `tools/gen_port_map.py --check` cannot check without the outputs of a gate, which this lane
  does not run; `port/map.json` is as `main` leaves it.

## The flash

The firmware, release, the profile of the board: text, data, bss, and what is left of the
2,097,152 bytes of the chip. The head is measured by `checks.sh` (`host-checks.txt`);
`main` by `flash.sh` in a worktree and a build directory of its own, with the same toolchain
(`flash-main-10afdce.txt`). `main` at `dd3e799` brings the wire protocol (#178) into the
device crate: built in the directory of the lane after the merge, the firmware has the same
figures as before it. The two checkouts have paths of different lengths, and the panic
messages carry theirs: a difference of about a hundred bytes is that, not code.

| firmware | this branch, `ae166b7` | `main` at `10afdce` | the lane costs |
|---|---|---|---|
| the recorded answers | 875,484, 80, 7,920: 1,221,588 left | 847,112, 80, 7,904: 1,249,960 left | +28,372 |
| with the wallet | 1,740,864, 84, 8,400: 356,204 left | 1,705,524, 84, 8,384: 391,544 left | +35,340 |

## The files

| file | what it holds |
|---|---|
| `evidence.sh` | the run of everything at a committed head, under ceilings |
| `ceiling.sh` | what the scripts source: `ceiling_needed`, `under`, `ceiling_kept`, `left_running` |
| `run_suites.sh`, `verify_run.py`, `suite/` | the four story suites with a card, and what every card holds |
| `journey-run.log`, `journey/` | the twelve journeys; the nine files of the journey of the card |
| `run_aba.sh`, `aba-run.log`, `aba/` | A/B/A on the five stories |
| `mutate_model.sh`, `mutate_device.sh`, `mutate_bip85.sh`, `mutation-*.txt` | the mutants and what each fails |
| `checks.sh`, `host-checks.txt` | every check of the lane |
| `growth.sh`, `growth/` | the test that grew (#193), and `growth/README.md` |
| `host-queue-result.json` | what the queue of the host says of `ae166b7`, and the commit it verified |
| `legacy_root.sh` | the tree of the legacy as the tools read it |
| `flash.sh`, `flash-main-10afdce.txt` | the firmware of another commit, built in a directory of its own |

## Reproduce

From the root of a checkout, with `mkfs.vfat`, `mtools` and `fsck.fat` on the host:

    docs/research/experiments/2026-12-10-storage/legacy_root.sh     # SPECTER_LEGACY_ROOT
    SPECTER_LEGACY_ROOT=<it> docs/research/experiments/2026-12-10-storage/evidence.sh <label>

and alone:

    SPECTER_LEGACY_ROOT=<it> .venv/bin/python -m unittest discover -s rust/board/tools -p 'test_*.py'
    SPECTER_LOOPBACK=<the example built for the host> .venv/bin/python rust/board/tools/journey.py --loopback --real --card --no-core --out build/journey
    docs/research/experiments/2026-12-10-storage/run_suites.sh . build/suites <label>
    docs/research/experiments/2026-12-10-storage/run_aba.sh . build/aba 2a6c24c <label>
