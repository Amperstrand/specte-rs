# The way back showed the screen under it twice: eight rows pushed a name that was on the stack already (#177, #132)

Eight rows of the flows pushed the name of the screen they start from, which the row that had
entered that screen had put on the stack already. The `$pop` of the way back took the second name
and left the first, so the screen under showed twice where the legacy shows it once. **With
`"push": null` on the eight rows, the nine ways back recorded on the legacy simulator pass on the
three executors: 81 of 81 stories of the gate tier on the spec model, on `rust_sim` and on
`legacy_sim`.** The same shape is in seven more rows (#188), and one rule in the two models would
take the fifteen.

The numbers are from 2026-12-10: the legacy simulator at `fa39eb7`, and the pull request's tree
for the rest. The files named here are in the directory of this note.

## The rows

| file | row | what it pushed |
|---|---|---|
| `spec/flows/keys.json` | `bip85.mnemonic`, `bip85.wif`, `bip85.xprv`, `bip85.entropy` -> `alert.bip85_saved` (Save to SD card) | `bip85.menu` |
| `spec/flows/core.json` | `prompt.mnemonic_sd_warning` -> `alert.mnemonic_saved` (Confirm) | `mnemonic.export` |
| `spec/flows/wallets.json` | `wallet.address` -> `wallet.rename` (the title row); `wallet.menu` -> `wallet.rename` (Change the name); `wallet.menu` -> `prompt.wallet_delete` (Delete wallet) | `wallets.list` |

In each the name pushed was the one that the row entering the screen had put on the stack. The
rows have `"push": null` now, as `xpub.show -> alert.xpub_saved_single` has.

## The nine ways back

| way back | the legacy simulator | the tables of `main`, in the spec model | with the change |
|---|---|---|---|
| BIP-85, four derivations: Save to SD card, Close on the alert, Back | the menu of the derivation, then the main menu | Close: the menu; Back: the menu again | as the legacy |
| the recovery phrase in plaintext: Back on the alert, OK | the phrase once more, then the settings | Back: the phrase; OK: the phrase again | as the legacy |
| the name screen of a wallet: Back, or Done | the list of wallets, then the main menu | the list; Back: the list again | as the legacy |
| the prompt of the delete: Cancel, or Confirm | the list of wallets, then the main menu | the list; Back: the list again | as the legacy |

Every expectation is the output of the legacy simulator; the stories are
`spec/stories/ways_back_v1.json`. Replayed in the spec model on the tables of `main` (the eight
pushes put back), the nine stories fail at their last step, 9 of 9; with the change none fails
(`stories-on-the-tables-of-main-and-after.txt`, `validate-after.txt`).

The name screen entered by the `title` of the address screen is not a story: the simulators have
no button for it. The spec model holds that way (`tools/specgen/test_ways_back.py`).

## Every button of every screen

`explore_lib.py` takes every screen that the stories of the gate tier reach (206 or 207 seeds: a state
with its variables and its stack) and clicks every enabled button, so many taps deep. A way back
is named when a `$pop` of depth 1 lands on the screen it was taken on: the screen under is shown
twice.

| tables | clicks | screens with variables seen | ways back that show a screen twice |
|---|---|---|---|
| of `main` (the eight pushes put back), depth 3 | 3,629 | 1,235 | 5: `bip85.menu`, `mnemonic.export`, `storage.flash`, `wallets.list`, `xpubs.menu` |
| with the eight rows changed, depth 5 | 21,823 | 6,880 | 3: `bip85.menu`, `storage.flash`, `xpubs.menu` |

The three that stay are the seven rows of #188 (`the-seven-other-rows-walks.txt`, with the
sequence of the legacy simulator for each, recorded in
`legacy-simulator-the-five-other-ways.json`).

## Reading the tables

`read-the-tables.py` names each row that pushes a name which may be on top of the stack while the
screen it starts from is shown, where every `$pop` way out of the screen entered, and of the name
pushed, has depth 1. On the tables of `main` it names 15 rows: the eight and the seven. With the
change it names the seven (`read-the-tables.txt`).

## One rule in the two models

*A push of a name that is already on the stack adds nothing; the name that is there stays, and
what lies above it is dropped.* `whatif-rule.py` applies it on top of the spec model, in one
process; `python/specter_harness/` is not touched.

| tables | stories | ways back that show a screen twice |
|---|---|---|
| of `main` (the eight pushes put back), with the rule | 141 of 141 | none, in 20,789 clicks |
| with the eight rows changed, with the rule | 141 of 141 | none, in 20,789 clicks |

So the rule alone makes the eight rows harmless, and takes the seven of #188 with it. It has to
come into the Rust model and into the spec model together, or the two stop agreeing on the tables
as they are. The spec model is the owner's.

## Another difference of the spec model, met on the way (#189)

On the raw entropy of BIP-85 the spec model keeps the index that was typed on the screen of the
number of bytes: `1`, then `32`, gives `132`, which is refused. The legacy derives 32 bytes with
index 1, and the Rust model starts the second screen empty (`digits-kept-by-the-spec-model.txt`).
For that reason the story of the raw entropy takes the default index.

## The files

| file | what it holds |
|---|---|
| `record.py` | the recorder: a path walked on the legacy simulator, with every screen it shows |
| `legacy-simulator-the-five-other-ways.json` | the five ways of #188 on the legacy simulator |
| `before-after.py`, `stories-on-the-tables-of-main-and-after.txt` | the nine stories replayed in the spec model, before and after |
| `validate-after.txt` | `tools/validate_spec.py` with the change |
| `explore_lib.py`, `walk-depth-3-without-the-change.txt`, `walk-depth-5-with-the-eight-rows-changed.txt` | the walk of every button, and its two results |
| `the-seven-other-rows-walks.txt` | the seven other rows, walked one by one in the spec model |
| `read-the-tables.py`, `read-the-tables.txt` | the reading of the tables, and what it names |
| `whatif-rule.py`, `one-rule-in-the-models.txt` | the rule applied on top of the spec model |
| `digits-kept-by-the-spec-model.txt` | the walk of #189 in the spec model |

From the root of a checkout: `.venv/bin/python docs/research/experiments/2026-12-10-ways-back-from-a-stale-push/<script>`,
with `tree` or `main` as the argument where the script takes one, and the depth after it.
