# The way back showed the screen under it twice: seven more rows pushed a name that was on the stack already (#188)

The seven rows are the ones the note of #177 and #132 left (`2026-12-10-ways-back-from-a-stale-push.md`): the QR alert
of BIP-85, the storage on flash after a save and after a delete, and the three rows of the creation of a wallet from
the screen of a master public key. Each pushed the name of the screen it starts from, which the row that had entered
that screen had put on the stack already. **With `"push": null` on the seven rows, the four ways back recorded on the
legacy simulator pass on the three executors: 104 of 104 stories of the gate tier on the spec model, on `rust_sim` and
on `legacy_sim`, with the `main` of 2026-12-11 merged; and the walk of every button names no way back that shows a screen twice, in 23,095 clicks.** Two
other ways were recorded and are not stories: the two models cannot walk them, and each is a finding below.

The recordings are from 2026-12-10, on the legacy simulator at `fa39eb7`. The tables of `main` are those of
`2fc4e42` (2026-12-11); the rest is the tree of the pull request. The files named here are in the directory of this
note.

## The rows

| file | row | what it pushed |
|---|---|---|
| `spec/flows/keys.json` | `bip85.mnemonic` -> `bip85.qr` (Show QR code) | `bip85.menu` |
| `spec/flows/keys.json` | `storage.name` -> `alert.key_stored` (Done, no file of that name) | `storage.flash` |
| `spec/flows/keys.json` | `prompt.file_exists` -> `alert.key_stored` (Confirm) | `storage.flash` |
| `spec/flows/core.json` | `storage.select_file` -> `alert.key_deleted` (the file chosen) | `storage.flash` |
| `spec/flows/keys.json` | `xpub.show` -> `xpubs.create_wallet` (Create wallet) | `xpubs.menu` |
| `spec/flows/keys.json` | `xpubs.create_wallet` -> `wallet.name_input` (the type chosen) | `xpubs.menu` |
| `spec/flows/keys.json` | `wallet.name_input` -> `wallet.confirm` (Done) | `xpubs.menu` |

In each the name pushed was the one that the row entering the screen had put on the stack. The rows have
`"push": null` now, as the eight rows of #177 and #132 have.

What the legacy does, once: Close on the QR alert shows the menu of the derivation (`src/apps/bip85.py:112-142`);
OK on the alert of the storage shows the storage menu (`src/keystore/flash.py:275-362`); Back on the menu of
the types and Back on the screen of the name show the menu of the keys (`src/apps/xpubs/xpubs.py:350-352`,
`373-379`).

## The four ways back

| way back | the legacy simulator | the tables of `main`, in the spec model | with the change |
|---|---|---|---|
| BIP-85, a derivation: Show QR code, Close on the alert, Back | the menu of the derivation, then the main menu | Close: the menu; Back: the menu again | as the legacy |
| the storage on flash: a key saved, OK on the alert, Back, Back | the storage menu, then the settings, then the main menu | OK: the storage menu; Back: the storage menu again | as the legacy |
| a wallet from a master public key: the menu of the types, Back | the menu of the keys, then the main menu | Back: the menu of the keys; Back: the menu of the keys again | as the legacy |
| the same, on the screen of the name, Back | the menu of the keys, then the main menu | Back: the menu of the keys; Back: the menu of the keys again | as the legacy |

Every expectation is the output of the legacy simulator; the stories are in `spec/stories/ways_back_v1.json`
(`ways_back.bip85_qr`, `ways_back.flash_key_stored`, `ways_back.xpubs_type_menu_back`, `ways_back.xpubs_name_input_back`).
Replayed in the spec model on the tables of `main` (the seven pushes put back), the four fail at their last steps,
4 of 4; with the change none fails (`before-after.txt`). `tools/validate_spec.py` on the tree: `integrity errors: 0,
stories failed: 0/145` (`validate-after.txt`).

What a story cannot see is held by the tests: the stack as it was before the detour, in
`tools/specgen/test_ways_back.py` (23 tests) and in `rust/model/tests/ways_back.rs` (9 tests), and the seven rows in
the tables of both models, pushing nothing (`test_ways_back.txt`, `rust-model-tests.txt`).

## Every button of every screen

`explore_lib.py` (in the directory of the note of #177 and #132) takes every screen that the stories of the gate tier
reach (a state with its variables and its stack) and clicks every enabled button, five taps deep. A way back is named
when a `$pop` of depth 1 lands on the screen it was taken on: the screen under is shown twice.

| tables | clicks | screens with variables seen | ways back that show a screen twice |
|---|---|---|---|
| of `main` (`2fc4e42`), depth 5 | 32,835 | 10,257 | 3: `bip85.menu`, `storage.flash`, `xpubs.menu` |
| with the seven rows changed, depth 5 | 23,095 | 7,291 | none |

The three on `main` are the screens of the seven rows (`walk-depth-5-on-the-tables-of-main.txt`,
`walk-depth-5-with-the-seven-rows-changed.txt`).

## Reading the tables

`read-the-tables.py` (the same directory) names each row that pushes a name which may be on top of the stack while
the screen it starts from is shown. On the tables of `main` it names the seven; with the change none
(`read-the-tables.txt`). The three rows that #172 added in the night, told to it on 2026-12-10, were changed there
before its merge: the reading of `main` names none of them.

## Two ways the models cannot walk

1. **The screen of the file selection lists the wallets, not the saved key files** (`the-list-of-the-files.txt`).
   The legacy, after a key is saved on flash as `My key`, lists `My key` and `Cancel`. The two models list the
   wallets: `Default`, `Default`, `Cancel`. The menu of `storage.select_file` holds the item
   `{"repeat": "saved key files (reckless.<name>)", …}`, and both models expand every `repeat` over the wallets
   (`python/specter_harness/spec.py`, `menu_items`; `tools/compile_spec.py`, the menus). So no story can choose the
   file to delete. The way `flash_key_deleted` is recorded (16 steps), not a story. The row is held by the tests of
   the tables, and its way back by the spec model's test with the selection taken as the model takes it: OK shows the
   storage menu once. The Rust model has no action that takes a `select` row.
2. **No wallet is ever made from the screen of a master public key** (`the-guard-no-model-reads.txt`). The row that
   takes Done on the screen of the name is guarded by `new wallet name != ''`. The variable's name has spaces, and
   no model reads it: the spec model's `eval_expr` reads the word `new`, and the compiled tables of the Rust model hold
   `["var", "new"]`. Done does nothing in both models. The legacy makes the wallet: the way `xpubs_wallet_created` is
   recorded (12 steps): Done -> `Add wallet "My wallet"?`, Confirm -> the menu of the keys, Back -> the main menu.
   Only two variables have a name with spaces in a `set` key: `new wallet name` and `seed name`; no guard reads the
   second.

Both are in the files of the owner and of the protected compiler; they are said on their own issues.

## The ledgers

The port map is written from the outputs of a gate run of the head with the `main` of 2026-12-11 (`0b5a7a1`) merged
(`1f634cf`): 101 rows done of 151, 49 with no test, 1 with no ui element; 164 stories, 104 proven on every executor.
The first writing was from a run of the union `674cf0d`, on the `main` of the day before: 98 rows done, 52 with no
test; 145 stories, 85 proven. The row of the save on flash (`src/keystore/flash.py:341`) is exercised now, by
`ways_back.flash_key_stored`. The journal of the stand-ins is recorded again: seven lines for the four stories (the
key fixture of `generate` in each, the answer of `bip85 mnemonic` in the story of the QR, the answer of `xpub_export`
in the two stories of the master public key). The obligations ledger is written with `--accept-additions`: three
obligations are added, `STANDIN.ways_back.bip85_qr`, `STANDIN.ways_back.xpubs_name_input_back` and
`STANDIN.ways_back.xpubs_type_menu_back`, because their stories show a screen whose answers are recorded stand-ins,
as every story does that shows it; eight are closed: the port-map row and the state of `alert.key_stored`, and the six
transitions `alert.key_stored: OK`, `storage.flash: Back`, `storage.name: Done` and its text, `wallet.name_input: Back`
and `xpubs.create_wallet: Back`, which the four stories fire now. (On `674cf0d`: two added, nine closed.)

## Where the gates ran

On ai-legion-small, in a rig of the lane, said on #50 on 2026-12-10: ai-legion had about 2.5 GB available, and the
guard of the lane ended its own gate at 2,274 MiB. The tool is the tree's own `tools/gate.sh`, unmodified, on a
checkout at the commit and nothing else (`dirty files in the checkout: 0`), as `ubuntu` with two capabilities only
(what `tools/netns-exec` needs), in a scope under `MemoryMax=14G`. The build directory and the cargo home are the
rig's own. The root of the legacy is a copy of its own: the tree `fa39eb7` and the built unix binary (the sha256 of
ai-legion's), with `f469-disco/libs` whose embit sources the spec model reads. rustc and cargo 1.100.1, as on
ai-legion. Three runs: `66dab3a` on 2026-12-10, 22:46Z to 22:48Z (85, 85, 85; 16 Rust targets, 2,593 tests), the
union `674cf0d` on 2026-12-11, 09:33Z to 09:34Z (85, 85, 85; 17 Rust targets, 2,619 tests), and the head `58c55b3`
on 2026-12-11, 09:48Z to 09:49Z (104, 104, 104; 18 Rust targets, 2,631 tests); each before the ledgers of its head
were written, so its last steps said stale.

On ai-legion, by the coordinator `w16:p4N`, to which the lane handed the unit over: the same `tools/gate.sh all`,
under `heavy`, with the build directory of the lane and four jobs, in the worktree the lane kept. One run: `1f634cf`,
the head `58c55b3` with `main` at `0b5a7a1` merged, 10:49:05Z to 10:50:47Z (104, 104, 104; 18 Rust targets, 2,639
tests), red on `obligations --check` and `gen_port_map --check` only. The ledgers above are written from its outputs.
The gate of the head that carries them is on the pull request.

## The files

| file | what it holds |
|---|---|
| `record.py` | the recorder: a path walked on the legacy simulator, with every screen it shows |
| `record-legacy-the-six-ways.json` | the six ways on the legacy simulator: the four of the stories, and the two the models cannot walk |
| `make-stories.py` | writes the four stories into `spec/stories/ways_back_v1.json` from the recordings |
| `before-after-188.py`, `before-after.txt` | the four stories replayed in the spec model, before and after; the two ways the models cannot walk; the delete with its selection taken as the model takes it |
| `validate-before-the-five-ways.txt`, `validate-after.txt` | `tools/validate_spec.py` with the five ways on the tables of `main`, and with the four on the tree |
| `test_ways_back.txt`, `rust-model-tests.txt` | the tests of the two models on the tree |
| `walk-depth-5-on-the-tables-of-main.txt`, `walk-depth-5-with-the-seven-rows-changed.txt` | the walk of every button, and its two results |
| `read-the-tables.txt` | the reading of the tables of `main` and of the tree |
| `the-list-of-the-files.txt` | the first finding |
| `the-guard-no-model-reads.txt` | the second finding |

From the root of a checkout: `.venv/bin/python docs/research/experiments/2026-12-10-the-seven-other-rows/<script>`.
