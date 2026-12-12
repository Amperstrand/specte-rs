# 2026-12-12: the card as a host (`Open SD card file`)

Lane `sd-host`. Issue: #136. Unit: the card is a host — a request is opened from a file of the
card, and the answer is written next to it. This directory is the evidence of the unit.

Status: done. A result below is one a run file says (`journey.json` of the run); the text points
to it.

## What the legacy does (read, and run)

Oracle: `/root/src/specter-diy`, read only. Lines are of that checkout. Since this unit the host
of the card of the legacy runs as well, under CPython (`rust/board/tools/legacy_files.py`,
`CardHost`): the module `src/hosts/sd.py` as it stands, with its card a dict of the test and its
GUI a record of what it is asked. What it says is what the journey holds the port to.

- `SDHost.button = "Open SD card file"` (`src/hosts/sd.py:16`); the main menu calls
  `host.get_data()` (`src/specter.py:379`), and sends the answer back with `host.send_data(*res)`
  (`src/specter.py:387`) when the app returned something that is not `True`, `False` or `None`.
- `get_data` (`src/hosts/sd.py:43-64`): `reset_and_mount`, then
  `select_file([".psbt", ".txt", ".json"])`. `None` means the user cancelled. The file chosen is
  copied to the frame; a `.psbt` (as `endswith` sees the name: with regard to the case) that
  does not already start with `sign ` gets that prefix (`:55-60`).
- `reset_and_mount` (`src/hosts/sd.py:26-33`): `HostError("SD card is not inserted")` when no
  card is in the device; the mount itself raises `RuntimeError` (`src/platform.py:76-77`).
- `select_file` (`src/hosts/sd.py:71-100`): the files of the root whose name ends with one of
  the extensions (lower-cased) and that are files (`0x8000`); none → `HostError` (`:80-82`);
  sorted; grouped by extension in the order of the extensions; names over 33 characters are
  `18 + "..." + 12` (`:66-69`); the menu `Select a file`, last button `Cancel`. **A group
  without a file is its line alone**: `buttons += [(None, "%s files - No files" % ext)]` takes
  the place of `title + barr` (`:91-92`), so the title of that group is not shown.
- `completed_filename` (`src/hosts/sd.py:102-111`): the suffix is `.` + the fingerprint of the
  device; `.psbt` → `.signed<suffix>.psbt` (every `.psbt` of the name is replaced); otherwise
  `completed<suffix>` goes before the last part of the name.
- `send_data` (`src/hosts/sd.py:114-142`): mounts again; a file of that name already there →
  prompt `Overwrite?` / `File <name> exists. Overwrite?`, and `Cancel` writes nothing and shows
  nothing more; the answer is written whole; prompt `Success!` / `\n\nProcessed request is saved
  to\n\n<name>\n\nShow as QR code?`; `Confirm` → the QR of what was saved (`_show_qr`, `:148-187`:
  base64 is decoded first, and a PSBT then offers `Text`, `Crypto-psbt`, `Legacy BCUR`).
- An error of an app reaches the user as `HostError(str(e))` (`src/specter.py` —
  `process_host_request`): the alert is titled `Host error` and carries the message alone
  (`src/errors.py:1-6`: a `BaseError` prints no name of its own). The exception unwinds to the
  main loop, so the navigation stack is gone (`src/specter.py:204-218`).

## What the spec says (frozen here: a change to it is proposed on the pull request, not made)

- `spec/flows/core.json:757-775`: from the main menu, `Open SD card file` goes to
  `alert.sd_no_files` (no guard), and to `sd.select_file` behind the prose guard *the SD card has
  a file with an allowed extension* (compiled to `["flag", …]`, `rust/model/spec.json:28197`).
- `spec/flows/host.json:276-306`: the states `sd.select_file`, `alert.sd_no_files`,
  `prompt.sd_saved`, `menu.sd_qr_format`. `spec/flows/host.json:458`: from `import.source`, the
  same button goes to the alert with no guard.
- `spec/menus.json:712-764`: the menu `sd.select_file` (three sections, each `{{path}}` /
  `{{truncated name}}`, repeated over *files on the card*; `Cancel`), the menu `sd.qr_format`.
- **What the compiler makes of it** (`tools/compile_spec.py:162-173`): a `repeat` that is not
  `saved key files …` is compiled to `wallets` or `watchonly`, and its `label`, `value` and
  `empty_section` are dropped. The compiled menu is three times `{"section": ".<ext> files"},
  {"repeat": "wallets"}` (`rust/model/spec.json`, `menus`), and the entry of the card of
  `storage.select_file` (`spec/menus.json:650-656`) is compiled the same way.
- `spec/flows/host.json:23`: the response is *written next to the input as
  `<name>.signed.<fingerprint>.<ext>`*, for every file; the legacy writes `completed.<fp>` before
  the last part of any name that does not end in `.psbt`.
- `port/obligations.json`: the three states are *a state no story reaches*, and the transitions
  out of them *a transition no story fires*. No story drives the list: the recorded ones stop at
  `Load key` (`crawl.038`, `edge.001`, `edge.060`), which is the list of the keystore.

## What `main` does with a card that holds a request

`before/`: the journey of this branch against the loopback built from `origin/main` `590ce8e`
(`SPECTE_LOOPBACK`). The image holds `sparrow.psbt` (a PSBT of Core), `fingerprint.txt` and
`notes.md`; the device is unlocked, on its main menu, and `Open SD card file` is tapped.

The alert of a card without a file (`before/console.log:59-60`): title `Host error`, message
`\n\nNo matching files found on the SD card\nAllowed: .psbt, .txt, .json`, the one button `OK`.
The row without the guard is the one that fires: the flag it would need is not a flag the model
answers, and the list of the card is never asked for. The journey stops there (`before/
journey.json`: `sd-host` false, `the screen shows no button 'Cancel': it shows ['OK']`), and the
run ends with the status 1.

## The change

- `rust/model/src/sdhost.rs` (new) and its hooks in `rust/model/src/lib.rs`:
  - the click is the host's when it is `Open SD card file` on `menu.main` or `import.source`.
    The card is listed through the `Storage` seam (`list()`: files alone, the name's ending
    without regard to the case, in one sort). No file → the alert `alert.sd_no_files` and the
    stack cleared, as the unguarded row says. Files → `sd.select_file`, and the three compiled
    entries are told apart by the section they sit under: the buttons are the files of that
    extension, cut as the legacy cuts them, with the path `/sd/<name>` for value; a section
    without a file is its line, and its title is not shown (`labels_of`).
  - a file chosen is read and run as a request of the host (`host_begin`), `sign ` before a
    `.psbt` that has it not. It goes through the review and the confirmation on the device as a
    request over USB does: nothing of the card skips the panel, and a device that is locked
    answers as it answers any request.
  - when the request is over, the answer is written under `completed_filename` of the legacy.
    A file of that name that is there already asks first (`Overwrite?`: `Cancel` writes nothing
    and shows nothing more); then `prompt.sd_saved`, whose `Confirm` goes on to
    `menu.sd_qr_format` for a PSBT. A request that was refused, or cancelled, writes nothing and
    shows nothing. An `error:` of a host is the alert `Host error` with its message; an error
    that is not a `BaseError` in the legacy is `Unknown error: …`; a card that fails is said as
    the card fails (`SD card is not inserted`, `the card is present and cannot be used`,
    `the card is full`, `the card is not present`).
  - the request and the answer are held zeroized and let go of with the other secrets of a
    request (`forget_secrets`, `host_begin`).
  - `rust/model/Cargo.toml`: `base64 = 0.22.1` (MIT or Apache-2.0, `alloc`, `no_std`): the QR of
    a PSBT shown from the card is the bytes of the PSBT, as `_show_qr` decodes them.
- `rust/model/tests/sdhost.rs`: 16 tests with the fakes of the crate (a card behind the seam,
  the wallet by vectors, the clock fixed): the list, the names cut, the empty section, the alert
  and the card that is not there, the signing and the file written next to its request, the
  code, the overwrite asked and both answers to it, the refusals of the wallet and of a host,
  a card that fails at the save, the two ways that show their alert and write nothing.
- `rust/board/tools/legacy_files.py`: `CardHost`, the host of the card of the legacy under
  CPython (`select_file`, `completed_filename`, `truncate`, `get_data`, `send_data`).
- `rust/board/tools/journey.py`: the journey `sd-host`, alone (`--probe sd-host`) or after the
  journey of the card (`--card`).
- `rust/board/tools/test_sdhost.py`: the oracle held to the source of the legacy, and the
  loopback with an image held to the oracle.

## The runs

All on the loopback (`127.0.0.1`, lines and no port), the real wallet, an image behind the
`Storage` seam, and a `bitcoind` of the run on a free port of the host (the journey starts it
and stops it). The key is the test mnemonic of the stories. To run one:

```
cd rust && heavy env CARGO_BUILD_JOBS=4 CARGO_TARGET_DIR=<a target dir> PYTHONDONTWRITEBYTECODE=1 \
  ../.venv/bin/python board/tools/journey.py --loopback --real --probe sd-host --out <a directory>
```

(`SPECTE_LOOPBACK=<a loopback already built>` to name the device.)

- `after/`: the branch before `main` was merged (`919fd6a`). `sd-host`: **PASS**, 16 of 16.
- `after-again/`: the branch with `origin/main` `590ce8e` merged (`ad896e2`). `sd-host`: **PASS**,
  16 of 16, in 2.343 s; `recover` and `identity` pass around it.
- `before/`: `main` `590ce8e`. `sd-host`: **FAIL** (above).

The sixteen checks of `after-again/journey.json`, and where the console log shows them:

| check | console log |
| --- | --- |
| `the_device_says_a_card_is_there`, `the_storage_behind_the_seam_is_an_image` | `!status`: `sd: true`; `!identity`: `storage: image` |
| `the_list_is_the_one_the_legacy_makes_of_the_card` | `:59-60`: `Select a file`, buttons `sparrow.psbt`, `fingerprint.txt`, `Cancel`; sections `.PSBT FILES`, `.TXT FILES`, `.JSON FILES - NO FILES` |
| `cancel_on_the_list_writes_nothing` | `:62`: the main menu; the image as it was |
| `the_answer_is_written_at_once_as_the_legacy_names_and_tells_of_it` | `:71-72`: `Success!` for `fingerprint.completed.73c5da0a.txt` |
| `a_file_that_is_there_already_is_asked_about_and_cancel_leaves_it` | `:78-83`: the file written is in the list as `fingerprint.comple...73c5da0a.txt`; `Overwrite?`; `Cancel` leaves it |
| `confirm_writes_over_it_and_tells_of_the_write` | `:89-93` |
| `the_file_opens_as_a_request_reviewed_on_the_device` | `:101-102`: `sparrow.psbt` opens `Inputs: 0.50000000 tBTC from "Default"`, `Cancel` and `Confirm`, not a popup (as the legacy shows it: `popup=False`, `src/specter.py:379-387`) |
| `the_answer_is_written_next_to_the_request_as_the_legacy_names_and_tells_of_it` | `:104-105`: `Success!` for `sparrow.signed.73c5da0a.psbt`; the request is as it was |
| `the_prompt_offers_the_code_of_the_psbt` | `:107-111`: `What format to use?` → `Text` → `Transaction is signed!` |
| `core_finalized`, `core_mempool`, `core_mined` | `after-again/sd-host/sparrow.signed.73c5da0a.psbt`, read off the image with `mtype`: finalized, taken to the mempool, mined, one confirmation; `txid 8137b1588468a654c2dbf39be645ee0f8f5d1fb192c37c25f17c30bbb4c65a34` |
| `the_card_is_the_legacy_s_after_the_same_taps` | the image and the card of `CardHost` after the same taps: the same five names and the same bytes |
| `the_volume_is_clean` | `fsck.fat -n`: 0 |
| `a_card_without_a_file_is_the_error_of_the_legacy` | `:134-135`: `Host error`, the message of `select_file` of the legacy run on the same card |

The pictures are those the journey took: `01-confirmation.png` (the signing over the console of
`recover`), `02-sd-host-review.png` (the review of the file of the card),
`03-sd-host-no-files.png` (the alert).

Run by hand besides, on the branch with `main` merged: `cd rust && cargo test -q --no-fail-fast`
(32 test binaries, 2762 tests passed, status 0) and `cargo build -q -p specte-sim` (status 0);
`python -m unittest discover -s rust/board/tools -p test_sdhost.py` (9 tests, OK);
`cargo check --target thumbv7em-none-eabihf -p specte-device` of the board (status 0).

`flash/size.txt`: the image of the board is 20,512 bytes longer (`.text` 565,936 → 586,448) and
holds 48 bytes more in `bss`, built on the host of the lane for the two trees.

## Proposed to the owner (not made here)

1. `spec/menus.json`, `sd.select_file`: the legacy shows the line of a section without a file in
   place of its title (`src/hosts/sd.py:91-92`); the spec has the three `section` entries above
   the repeated ones. The port follows the legacy. Either the compiler drops the title of a
   section whose repeated entry has an `empty_section` and no file, or the menu loses its three
   `section` entries.
2. `tools/compile_spec.py:162-173`: `files on the card` (and `specterdiy<hexid>.<name> files on
   the SD card`) should keep their `label`, `value` and `empty_section`, as `saved key files`
   keeps its `empty_section`. The model works around the folding by the section the entry sits
   under.
3. `spec/flows/host.json:23`: the name of the response for a file that does not end in `.psbt`
   is `<name>.completed.<fingerprint>.<ext>`.
4. `spec/flows/host.json:458`: the `Open SD card file` of `import.source` has no guard where the
   one of the main menu has one. The unit leaves that way as the spec has it: it still shows the
   alert whatever the card holds.
5. A story for each of the three states the ledger names (`STATE.sd.select_file`,
   `STATE.prompt.sd_saved`, `STATE.menu.sd_qr_format`): the ledger moves only with a story, and
   stories are not this lane's to write.
