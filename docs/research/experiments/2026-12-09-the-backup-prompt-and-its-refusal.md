# The backup prompt is a prompt with the table of the mnemonic under its message; words that make no key are refused before any screen (#89, #118)

The research lane, 2026-12-09, 20:08 to 21:07 UTC. Three pull requests were merged: #115 (the
issue #89), #117 and #118. The logs of their gates and ladders are in the directory of this
file, copied unchanged from the lane's evidence directory.

## What was wrong

- The spec said the backup prompt was the screen `mnemonic_prompt` (`spec/flows/host.json`, the
  state `prompt.backup`). The firmware makes no such screen for that request: the backup app
  of the legacy makes a `Prompt` and adds a table to it (`src/apps/backup.py:26-29`). The
  legacy simulator said so for every generated story that sent `bip39: <words>`: `popup
  mismatch: screen: expected mnemonic_prompt, device shows prompt (Prompt)`. The spec's own
  answer had the wrong screen written into it: `test_a_phrase_with_bip39_opens_the_backup_prompt`
  asserted `MnemonicPrompt`.
- The spec model opened the backup prompt for words that make no key, and answered as for a
  true phrase. Measured at 20:20 UTC: `bip39: zebra`, `bip39:` alone, twelve words with no
  checksum: a `Prompt`, and `success` or `error: User cancelled`. It judged the words of no
  request but an import.
- The row of the command `backup` wrote its error as `error: Application error: Invalid
  mnemonic!`. The firmware answers `error: Invalid mnemonic!`. The device crate's console had
  measured that line on 12-08 (the `experiment` of GEN-030 in the backlog), and the Rust model
  said it since `fc23409`.

## The legacy

`src/apps/backup.py:23-25` judges the words after the prefix, before it makes a screen: `if not
bip39.mnemonic_is_valid(mnemonic): raise AppError("Invalid mnemonic!")`. The error reaches the
host through `src/hosts/usb.py:169-170`, `except BaseError as e: self.respond(b"error: %s" %
e)`, and `respond` writes the data and a line end (`:99-101`). The error prints no name of its
own: `src/errors.py` is six lines, `BaseError` has a `NAME` and no `__str__`. So the host is
answered `error: Invalid mnemonic!`.

Words that make a key: `scr = Prompt("Load this mnemonic to memory?", "Mnemonic:")`, a
`MnemonicTable` added to the screen and aligned under the message, 30 below
(`table.align(scr.message, lv.ALIGN.OUT_BOTTOM_MID, 0, 30)`); Cancel answers `error: User
cancelled`; Confirm loads the words and answers `success`.

## The change

**#115, merged as `86b15b2`.** The state `prompt.backup` names the screen `prompt`: on the
three executors it is then the template `prompt`, the class `Prompt`, what the firmware reports.
The screen `prompt` gains a widget of the role `table`, marked optional, at `[20, 118, 440,
312]`. The Rust view model draws an optional table only on the states named in one constant,
`OPTIONAL_TABLE_ON = ["prompt.backup"]`; its words are the request's, which the model kept
already. A story, `host.backup`, sends `bip39: <phrase>` twice: Cancel, then Confirm; it
expects the class, the title, the message and the two answers. `rust/model/tests/fallbacks.json`
names the story (two stand-ins: the generator of the key and the judge of the words). The port
map was generated again from the gate that proved the story.

The top of the table, 118, is the top of a one-line message (60 and about 28) plus the legacy's
30: documented from the code, **not measured on the panel**. The story checks the class, the
title, the message and the answers, not the place of the table.

**#117, merged as `14f8732`.** `spec/legacy-map.json`, written again by `tools/legacy_map.py
--write` after #115: 128 stories; the state `prompt.backup` from `no test` to `done`. The gate
has no step for that file (#110).

**#118, merged as `6cbeeca`.** One rule in the spec model, beside its one refusal: a request
named `backup` whose words, after the prefix, make no key is refused, no screen, with the line
of its row; the row corrected, with a note that says where the line comes from. The Rust
model's line is unchanged, with the reason beside it and a known answer for two inputs. The
story `host.backup` begins with `bip39: zebra`, expecting `error: Invalid mnemonic!`.

## Measured

Each answer was written first and run on the code as it was.

| | as it was | with the change |
|---|---|---|
| the Rust view model, the state `prompt.backup` | `mnemonic_prompt`, `MnemonicPrompt`; a table under the title, no message | `prompt`, `Prompt`; the message; 24 cells of the table at 118, the first `1  abandon`, the last `12  about` |
| the spec model, `bip39: <phrase>` | `MnemonicPrompt` (asserted by its own answer) | `Prompt`, `prompt` |
| the spec model, `bip39:` + a word / nothing / twelve words with no checksum | a `Prompt`; `success` or `error: User cancelled` | no screen; `error: Invalid mnemonic!`; state and stack untouched |
| the Rust model, `bip39: zebra`, `bip39:` | no screen; `error: Invalid mnemonic!` | the same; an answer says it |
| the model crate, every target | 42 unit tests | 43 (one new in #115, one in #118), 60 crypto vectors, the replay of the stories |

**The firmware, asked by the story.** In the gate's own Robot records (the files
`host.backup-on-the-three-executors.json` of the gates of #118) the story is PASS on the spec
model, the Rust simulator and the legacy simulator, and so is each of its steps:
`Host Request Should Return  bip39: zebra  error: Invalid mnemonic!` on the firmware, and the
two steps on the prompt, Cancel and Confirm. The keyword compares the decoded answer with the
expected line for equality (`python/specter_harness/keywords.py:184-190`).

## The gates

| request | merge | result | Rust suites | stories | Robot, the three executors |
|---|---|---|---|---|---|
| #115 | `517f0b6` | FAIL, at its last step only: the port map stale | 13 of 13 ok; 2,529 passed | 0 of 128 failed | 69 of 69, 69 of 69, 69 of 69 |
| #115 | `0e8a644` | PASS | 13 of 13 ok; 2,529 passed | 0 of 128 failed | 69 of 69, 69 of 69, 69 of 69 |
| #117 | `09c8328` | PASS | 13 of 13 ok; 2,529 passed | 0 of 128 failed | 69 of 69, 69 of 69, 69 of 69 |
| #118 | `e8ef168` | PASS | 13 of 13 ok; 2,530 passed | 0 of 128 failed | 69 of 69, 69 of 69, 69 of 69 |
| #118 | `7d0ed75` | PASS (`main` moved after the first gate) | 13 of 13 ok; 2,530 passed | 0 of 128 failed | 69 of 69, 69 of 69, 69 of 69 |

Each gate was read by hand: thirteen lines of `test result`, thirteen `ok`, no `FAILED` line in
the fuller log.
Of the first gate of #115 the fuller log is not in the directory: the second gate wrote over it
before it was copied. That line of the table is the reading made at the time; the console of
the run is there.

The board's checks, by hand, per merge: the Rust model's replay of the stories by its name and
the board crate's `cargo host-test` passed on every merge. `cargo fmt --check` (nine places)
and clippy with warnings denied (`very complex type`, `device/src/timed.rs:550`) were red on
every merge from `517f0b6` to `e8ef168`: `main`'s, from the board commit `9beb203`, measured on
`main` by itself at 20:17 UTC and not touched by these requests; the board lane was told at
20:17 UTC and put them right in `b86b8a3`; on `7d0ed75` all four are rc=0.

The stopgap, by hand (the gate has no step for it, #110): `tools/legacy_map.py --check` exits
1 on `main` at `86b15b2`, after #115 merged without the review that named it; 0 on `09c8328`
and on every merge after.

## The ladders

On `040df57` (the head of #115) and on `ae149fa` (the head of #118), each 202 stories, 2,479
steps, 2,681 snapshots: the Rust model against the spec model, 0 differing expectations of
2,479; whole snapshots 52 differing fields in 11 stories (popup 37, response 15), the figures
of every run of the day; 66 frames during host requests, 0 differing. The `rust` step ends
rc=101 as always, on the snapshot test and those 52. The generated tier stands on
`prompt.backup` five times; the parity file names no field of it. Neither ladder is the proof
of its change: the tier sends no words that make no key.

## A wrong turn, on the branch of #118 and corrected there

The first commit took its line from the row of the command and wrote `error: Application
error: Invalid mnemonic!` into both models, the story and two answers, without reading how the
legacy prints an error. An answer not of this lane caught it: `words_that_make_no_key_get_no_prompt`
(`rust/model/tests/crypto.rs`, of 12-08) failed. Reading `src/errors.py` and `src/hosts/usb.py`
settled which line is the firmware's. The second commit corrected the five places and the row.

## Found on the way, and not changed

- Five error lines of three rows of the command table are written in the same wrong shape
  (`signmessage`, `getrandom`, `setlabel`): not measured; on #88, line 5.
- The Rust model judges the words of a `bip39:` request by their count: twelve with a wrong
  checksum open its prompt where the legacy and the spec model refuse. Not measured; on #88,
  line 6.
- The record of 12-08 (`2026-12-08-board-tool-host-requests.md`) gives the legacy's answer for
  the invalid words as the row had it. It is the board lane's record; it is named here, not
  edited.

## How #115 merged, and what the guard is now

The rust-anything lane reviewed #115 at 20:21 UTC and named the stale legacy map, asking for
it to be written again before the merge. The look made for objections hid the comment (it
filtered by a name that every lane posts under), and the guard asked only whether the last
comment was the lane's evidence. #115 merged at 20:27 UTC with that review unread. Since then
the guard of this lane lists every comment on a request with its time, and merges only when
each has been read; it stopped twice on #117 and #118 for a comment not yet read, as it should.

## The files of this directory

- `pr-115/ladder-040df57/`: the report of the ladder, its console, the Rust step's log, the
  parity files.
- `pr-115/gate-517f0b6/`: the console of the first gate, which failed at its last step.
- `pr-115/gate-0e8a644/`: the console and the fuller log of the second gate, the board's
  checks, clippy's words on `main` by itself.
- `pr-117/gate-09c8328/`: the gate, the board's checks, the legacy map's check on `main`.
- `pr-118/ladder-ae149fa/`, `pr-118/gate-e8ef168/`, `pr-118/gate-7d0ed75/`: the ladder; the two
  gates with the board's checks and the story's record on the three executors.
