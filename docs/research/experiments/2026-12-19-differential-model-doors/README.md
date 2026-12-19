# The two doors of a mnemonic of the model, asked with the real wallet (2026-12-19)

Until now the eight kinds of the host of the differential tool asked the wallet of the port
(`Crypto`) directly, behind the `Crypto` seam; no generated case reached `Model::host_begin`,
the door the model has for a request of a host — the door where #503 found the wider trim, by
reading. The tool asks the two doors now, with the real wallet behind them and a device that
holds a key on about half of the cases: `host_import_mnemonic`, a bare text of words that no
app claims (the import door of the device), and `host_backup`, `bip39:` with a phrase (the
backup app). 2,000 generated cases in a run of 27,000: 661 at parity, 1,339 on five families
of the ledger — four open, on the two issues filed with this record, and one accepted — none
unreachable, none unexplained. Nothing of the product was changed. For a text of valid words
the two sides open the same screen with the same words and hold the same key after the
request; a phrase of the backup that makes no mnemonic is refused alike on the two sides. What
differs is the answer of a confirmed import (accepted), the text of a refusal (#176), the
forms of a mnemonic the device reads and the models do not (#88), and the routing of a request
by its shape or by a word (#506). The tool gained two kinds, a verdict, five entries of its
ledger and a module. Lane `parity/differential-fuzz`, worktree `specte-rs-fuzz-diff`, from
`d4a51c76`.

## The question

What the model answers where the device answers otherwise when a host sends its request to
the two doors of a mnemonic: a bare text of words, which the device hands to
`maybe_import_mnemonic` when no app claims it (src/specter.py:650-677, from
`process_host_request`, :679-729), and `bip39:` with a phrase, the backup app's
(src/apps/backup.py:17-33). On the model both are `Model::host_begin`
(rust/model/src/host.rs:156) with the real wallet behind it: the screen the request opens, the
words its table shows, the line the host reads once Confirm is tapped, and the key the device
holds after it.

## The method

As on 2026-12-18 (`../2026-12-18-differential-multisig/README.md`), with two kinds more
(`tools/differential/README.md`):

- `host_import_mnemonic`: `Model::host_begin` with the real wallet for a bare text, against
  `Specter.process_host_request` of a stand-in Specter, which falls to `maybe_import_mnemonic`
  as no app claims the request;
- `host_backup`: the same door for `bip39:` and a phrase, against the same
  `process_host_request`, which hands the request to the backup app as a host reaches it.

Four strings are compared. `screen`: a state of the model, and the class of the screen the
legacy built read as its pair (`MnemonicPrompt` is `mnemonic.imported`, the `Prompt` of the
backup is `prompt.backup`); both empty where no screen opens. `words`: what the table of the
screen shows. `line`: what the host reads with Confirm tapped at every screen of the request.
`after`: the fingerprint a host reads once the request is over, or `none` where that request is
refused. The device holds a key before the request on about half of the cases (`words`, with
the passphrase of the case) and none on the others. An empty request is `unreachable` on the
two sides: the USB host of the device answers an empty line and asks no app
(src/hosts/usb.py:70-73).

The oracle runs the real `process_host_request` on a stand-in that gives it what it asks: a
GUI whose loader shows nothing, the keystore of the case, the backup app alone, and an
`init_apps` that does nothing. A screen a door builds is recorded as it is built, with the
words its table is given, and Confirm is tapped at it. `tools/differential/doors.py` restates
from the source what claims a request before a door of a mnemonic could — the `prefixes` of
the apps, the shapes the wallets app reads, the starts of the files of the compatibility app
— so that the generator makes no such request and the oracle is not asked one.

The requests of the import (`import_request_of`): a line of words in twelve cases of twenty —
the valid words of 12 to 24, the same joined by another blank or with blanks around them, a
word changed, words added or taken off, the case of the words changed, or no words at all —
and once in twenty a text past the 240 bytes the door reads (src/specter.py:653); the digital
form of the device in twelve of a hundred (four digits a word; once a group that is no index
of the list, once another checksum); its raw form in eight (16 to 32 bytes, in the characters
a text can carry); in ten a first word that is no command with a marker of a descriptor or of
an address behind it (`x tr(x)`, `abandon index=abc`); and in the rest a word that is a
command of the table of the model and the prefix of no app of the device (`import_mnemonic`,
`verify_address`, `backup`, `set_mnemonic`), alone or followed by words. Those of the backup
(`backup_request_of`): `bip39:`, then a space (three in four), two spaces, nothing or a tab,
then a phrase — the valid one, its words joined by another blank of ASCII, a word changed,
words added or taken off, the case of the words changed, or no phrase at all — with blanks of
ASCII or of Unicode around it.

## The result

**The run** (seed `2026-12-19-morning`, 27 kinds, 1,000 cases each, 27,000 cases, 192 s,
strict mode, [summary-run.json](summary-run.json)): 22,810 at parity, 3,239 known on 16
families (12 accepted, 4 open), 951 unreachable on both sides, no process died, nothing
unexplained, exit 0. The two new kinds ([numbers.txt](numbers.txt), by
[numbers.py](numbers.py)):

| kind | parity | known | unreachable |
|---|---|---|---|
| `host_import_mnemonic` | 0 | 1,000 | 0 |
| `host_backup` | 661 | 339 | 0 |

**What agrees.** A text of valid words (246: 102 of 12 words, 32 of 15, 40 of 18, 34 of 21
and 38 of 24; 138 on a device that held a key and 108 on one without): the two sides open
`mnemonic.imported` with the same words, and hold the same key after the request, all of
them; only the line differs (the family `import-answer`). Of the backup, 661 requests have
`bip39:` for their first word and reach the app on the two sides: the 241 phrases that make a
mnemonic open `prompt.backup` with the same words and answer `success`; the 420 that make
none are refused alike, `error: Invalid mnemonic!`, and no screen opens. After the request the
two sides hold the same key on 838 of the 1,000 imports and on 995 of the 1,000 backups: the
others are 153 digital or raw forms that the device loads and the model does not, and the 9
requests `import_mnemonic <words>` that the model loads and the device refuses.

**The five families** (`tools/differential/known_divergences.json`; the shortest case of each
is in [numbers.txt](numbers.txt)):

| family | state | cases | the port | the device |
|---|---|---|---|---|
| `import-refused-text` | open, #176 | 788 | refuses, printing the first 100 bytes of the request | refuses, printing what its stream holds after the door read 240 bytes: `b''` |
| `import-answer` | accepted, #150 | 246 | `success` | `error: User cancelled`: the door loads the key and returns nothing (src/specter.py:674-677; src/hosts/usb.py:77-81) |
| `import-other-forms` | open, #88 | 177 | has no such form: the refusal of a request no app knows (170), or what the bytes read as by their shape (7: `error: Can't parse descriptor`, `error: Can't verify address with unknown index`) | opens "Imported mnemonic:" with the words of the digits or of the bytes; loads the key on Confirm (158), or refuses on Confirm (19) |
| `door-routing-by-shape` | open, #506 | 91 | reads a wallet or an address behind the first word: `error: Can't parse descriptor` (52), `error: Can't verify address with unknown index` (18), its refusal with the request echoed (21) | its import door, which refuses: 45 as a text and 46 as bytes |
| `door-routing-by-word` | open, #506 | 37 | answers the command: `success` and the words loaded (9), `error: Can't verify address with unknown index` (14), its refusal with the request echoed (14) | no app has the word; its import door refuses |

**The text of a refusal (#176).** 734 texts that make no mnemonic on the door — a blank
alone, a word outside the list, words behind blanks the device does not strip, and 327
phrases of the backup whose first word is not `bip39:` (`bip39:innocent wood …`,
`bip39:\tabandon …`) — 40 raw forms of a count the door refuses and 14 digital forms that
raise in it: the two sides refuse alike and print another thing of the request. The device
prints what its stream holds after the door read 240 bytes (`stream.read(100)`,
src/specter.py:707): nothing for a request of 240 bytes or less. The models print the first
100 bytes of the request (`no_app_knows_line`, rust/model/src/hostlines.rs:38).

**The raw form and its count (measured).** The door takes 16 to 32 bytes as its raw form
(src/specter.py:660-663) and makes a mnemonic of them only where their count is a multiple of
4: `mnemonic_from_bytes` raises otherwise (embit bip39.py:99-101), and the door's refusal is
the one of a text. In the run, 81 raw forms of 16, 20, 24 or 32 bytes open the screen on the
device and load their key; 97 of another count are refused — 46 of them with a marker the
model reads (`door-routing-by-shape`), the others as `import-refused-text` (40) and
`door-routing-by-word` (11).

**The digital form (measured).** Four digits a word, the index of the word in the list
(src/specter.py:655-659). Of 110 digital forms, 96 open the screen on the device: on 77 the
checksum holds and the key loads on Confirm; on 19 it does not, the checksum not being
checked before the screen, and `set_mnemonic` refuses the words after it
(src/keystore/ram.py:63-64) — the device then answers the refusal of a request no app knows.
The 14 others raise in the door before any screen, a group that is no index of the list
(`9999`, `2048`, `abcd`). The model has no digital form: all 110 are refused on it, as a text.

**The routing (#506).** Both models read the shape of a request behind a first word that is
no command (`cmd_of`, rust/model/src/host.rs:64-78; `_host_command`,
python/specter_harness/spec.py:1131-1137); the device reads a shape only when the request
has no first word (`get_prefix`, src/app.py:32-43; `parse_stream`,
src/apps/wallets/manager.py:153-166). And the Rust model answers any command of its table by
its first word (host.rs:58-63), `import_mnemonic` and `verify_address` included, which are the
prefix of no app of the device. Of the 128 requests of the two families, the two sides refuse
alike on 119; on the 9 that end otherwise the model loads the words of `import_mnemonic` and
the device refuses them.

**Two issues were filed:** #506 (the routing, above) and #507 (the fingerprint of a device
that holds no key: the device answers `error: Unknown error`, `hexlify(None)` raising,
src/hosts/usb.py:176-178; the port `error: Device is locked`. The kinds of the doors do not
compare that line: `after` is `none` where it is refused, and the line as it was read stays
in `after_asked`).

**Three things of the tool, found on the way** (nothing of the port):

- the `print` of the specter module is a trace of the console (the error the import door
  raised, src/specter.py:706). The oracle's standard error is a pipe that nobody reads until
  the process dies, and the first full run stopped at 26,096 of 27,000 cases on its 64 KB.
  The stand-in prints nothing now (`_unprinted`), and its docstring says why;
- the key the device holds before the request was made of words that need not make one: 61
  cases of the first run asked nothing of the two sides. The key is made of words that are a
  mnemonic on the two sides now, and no case of the two kinds is unreachable;
- a tag that says whether the words of a request are a mnemonic is read as the device reads
  them (`_is_mnemonic`: the words of the list between single blanks, then the checksum): the
  `mnemonic` package takes a no-break space for a blank, where the device refuses the phrase.

## Limits

- The stand-in of the oracle holds the backup app alone. A request that another app of the
  device claims is `unreachable` on the two sides, and the generator makes none
  (`doors.py`). A claim `doors.py` missed would be asked of the import door of the oracle
  where the device asks an app: the two sides answer as they do, and a difference is a finding
  to triage, not a parity.
- Confirm is tapped at every screen. A user who cancels is not exercised by these two kinds;
  on the legacy nothing loads then, and its host answers `error: User cancelled`.
- `after` is the fingerprint a host reads, four bytes: two keys of one fingerprint are not
  told apart. It is asked of the legacy by a fresh `XpubApp` on the keystore after the
  request; the wallets the device makes of a new key (`init_apps`) are not made in the
  stand-in.
- A screen is compared by its name and by the words its table is given; how it draws them is
  not compared.
- The raw form is asked in the characters a text can carry, and the digital one in 48 to 96
  digits as the generator makes them; the door reads any 16 to 32 bytes and any such digits.
- The counts of the 25 other kinds move with the seed: 951 cases unreachable on both sides
  here, 1,020 in the run of 2026-12-18. The 12 families accepted are the same.
- The run was made in the lane worktree. The gate asks a fixed handful of cases of each of the
  two kinds in every landing (`test_orchestrator_run.py`), not the run.
