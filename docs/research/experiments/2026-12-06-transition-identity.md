# Transition identity, shadowing and real guard coverage

Experiment 1 of the generative-migration program (see `docs/windows/2026-12-06-unattended.md`).
Run 2026-12-06 19:27 to 21:10 UTC on ai-legion, worktree branch
`research/generative-migration` at `76d2683` (same spec as `main`), uncommitted tooling only:
`tools/specgen/identity.py`, `tools/specgen/common.py`, `tools/specgen/test_identity.py`.
Nothing under `tools/*.py` (judging files), `python/specter_harness/` or `spec/` was changed.

## Question

`tools/coverage.py` identifies a transition by `(from, do, arg)`. Rows that share that key and differ
only in their guard (PIN entry with a wrong PIN: one row for "attempts left", one for "wipe") are
credited together. Does that identity hide branches, and what is the real guard coverage of the 114
committed stories?

## Method

1. Every row of `spec/flows/*.json` gets an id `<file>:<index>` and a content fingerprint
   (`tools/specgen/common.py: Tr`).
2. Rows are grouped into *action classes*: the actions a user can perform in a state. A `click` row
   with a literal label is one class; a generic placeholder (`{{item}}`, `{{key}}`, `{{wallet name}}`)
   matches every button of the state and therefore joins every class of that state.
3. For every class, Z3 (4.8.12) answers for each row: can the guard be true at all, and can it be
   true while no earlier row of the class matches (file order, first match wins). The variables are
   typed as the spec types them; an identifier that is not a model variable is the constant `None`;
   a prose flag is false unless the harness can set it (`host request`).
4. The symbolic model is checked against the Python evaluator (`eval_expr`) on every guard of the
   spec and many valuations: 550 comparisons, 0 mismatches (`identity.py --selfcheck`).
5. The 114 stories are replayed through the unmodified interpreter with a recording subclass; the
   row that fired is identified by equality with the spec row, and every guard evaluation is logged.
6. A guard lint parses every guard with the spec compiler and reports guards the parser does not
   read completely, identifiers that are not variables, flags nothing sets, and guards the Python
   and Rust evaluators read differently (the Rust evaluator is a transcription, no build).

Reproduce:

```
.venv/bin/python tools/specgen/identity.py              # report (copy: build/specgen/identity-all.txt)
.venv/bin/python tools/specgen/identity.py --selfcheck
.venv/bin/python tools/specgen/test_identity.py         # 17 tests, 2.1 s
```

## Result

### Identity

| unit | total | touches hardware | can ever fire on the simulator | fired by 114 stories |
|---|---|---|---|---|
| keys `(from, do, arg)` (coverage.py) | 229 | 58 | 171 | 113 (97 of the simulator-testable ones) |
| transition definitions | 259 | 65 | 194 | 115 |
| definitions, after removing rows no story can ever fire | 205 | 25 | 180 | 101 |

- The 114 stories fire 114 keys but 115 definitions. Today the key identity hides exactly one fired
  definition; the per-key credit is 113/171 = 66.1 %, the per-definition credit on the rows that can
  fire is 101/180 = 56.1 %.
- One key counts as hardware although one of its two rows opens a simulator screen:
  `settings` + "keystore storage button" (row 45 to `storage.flash`, row 46 to `storage.smartcard`).
- 13 keys are credited while a sibling row with the same key never fired, among them
  `pin.enter` + wrong PIN (the wipe branch), `menu.main` + "Open SD card file", `wallet.confirm` +
  Confirm and Cancel, `numeric.bip85_index` + OK (two of three branches), `wallet.rename` + Done.
- coverage.py reports 71 of 105 states "seen" because it counts the targets of fired rows; the
  stories display 65 states.

### Rows no story can ever fire: 54 of 259

- 12 have no driver: 6 `toggle` rows (`host.settings.usb`, `host.settings.qr`, `host.settings.sd`),
  3 `select` rows and 3 `scan` rows. No story action and no harness command selects them, yet
  coverage.py counts the toggles as simulator-testable.
- 15 have a guard that is never true: a prose flag nothing sets (4 rows: `core:40`, `host:13`,
  `host:14`, `wallets:33`), identifiers that are not model variables (8 rows: `sd_absent`,
  `file_exists`, `new`), a constant variable (3 rows: `card_data`, `keystore.storage_button`).
- 27 more are only reachable through such a row: a screen whose only entry is dead makes every
  row of the screen dead. Example: `wallet.name_input` + Done (row `keys:36`, next section) is the
  only way into the GUI variant of `wallet.confirm`, so its Confirm and Cancel rows are dead too.
- Consequence: 17 of the 104 screens have no live incoming row. Nine are smartcard screens (the
  entry row compares a constant variable), the others are `sd.select_file`, `prompt.sd_saved`,
  `menu.sd_qr_format`, `prompt.file_exists`, `prompt.overwrite_sd`, `alert.key_loaded`,
  `prompt.card_overwrite`, `alert.card_swap`, `progress.card_wait`. 87 screens are enterable
  through live rows.

### The shadowing example from the mission

`menu.main` + "Open SD card file" has two rows in file order: row 39 without guard to
`alert.sd_no_files`, row 40 guarded by "the SD card has a file with an allowed extension" to
`sd.select_file`. Row 40 is dead twice: the flag is never set, and even if the harness set every
prose flag, row 39 matches first (unconditional shadow, `identity.py` section [3]). The specific row
has to stand before the general one, or the general row needs the negated guard.

### Guard coverage of the 114 stories

55 distinct guard expressions: 29 are never evaluated by any story, 21 only ever to one side, 5 to
both sides (9 %). With the gate suite alone (55 stories): 34 never, 20 one side, 1 both sides.

### Guard lint: 26 findings over 25 guards (rows, menus, commands)

| finding | guards | effect |
|---|---|---|
| identifier is not a variable | 13 | reads as None: `sd_absent` (7 guards), `file_exists` (4), `SDKeyStore` (3), `payload`, `new`, `recommended` (1 each) |
| prose flag never set | 9 | always false: payload kinds, `no matching files`, `some inputs default`, SD-file flag |
| tokens ignored by the parser | 3 | see below |
| Python and Rust evaluators disagree | 1 | `true (only_if_exist=False)` |

Neither parser reports an error for a malformed guard; it evaluates part of the text and drops the rest:

- `new wallet name != ''` (row `keys:36`, the Done key of `wallet.name_input`) is compiled to
  `["var", "new"]`. `new` is not a variable, so the guard is always false: in the spec model the
  wallet-creation screen cannot be confirmed. Confirmed against the interpreter: after
  Master public keys, Single key, Create wallet, a wallet type and a name, the Done key raises
  `SpecError: no transition`. No story presses Done there. The variable has spaces in its name,
  which the tokenizer cannot read.
- `payload is not a psbt` (row `host:14`) is compiled to `["var", "payload"]`: always false, and
  the same as the row before it.
- `true (only_if_exist=False)` (`enabled_when` of the Internal flash button) is read as the
  constant true by the compiler and by the Rust model, and as false by the Python evaluator.

### Other observations (not verified against the firmware here)

- Keyboard screens (`input`, `derivation_input`, `numeric_input`, wallet name) render no buttons in
  the model; their Back and Done rows are `click` rows with symbol labels that the key-press fallback
  of the harness cannot select (it offers the bare symbol, the rows say "Back" / "Done").
- Menu `repeat` sources other than "wallets where watchonly" all list the wallets, including the
  key-file and SD-file lists of `storage.select_file` and `sd.select_file`
  (`python/specter_harness/spec.py: menu_items`).
- The model ignores `enabled_when` when matching a click (disabled buttons stay clickable:
  `storage.media`, `wallet.export`, `storage.smartcard`.
- The pin screens render a "Next" key as a button, and the Prev arrow of `wallet.address` is not
  marked disabled at address 0; the rows behind them refuse the click.

## Limits

- "Can ever fire" is a static upper bound: state reachability ignores guards and the navigation
  stack, and hardware is a regular expression on state names. "Enterable" follows the tables
  through rows that are not dead one by one, but still ignores guards on the way. 79 live,
  non-hardware rows were never fired by the stories; how many of them a story can reach is the
  subject of experiment 2 (`2026-12-06-model-exploration.md`).
- The Python evaluator is the reference by convention. The Rust evaluator was compared through a
  transcription of `specte_model::eval`, not through the compiled model.
- The 54 dead rows are dead in the model and in the suites; whether the legacy firmware takes these
  paths (it does for the wallet Done key, to be shown by experiment 2) is a parity question, not a
  coverage one.

## Proposed changes (not made: judging files, harness and spec need the owner's word)

1. `tools/validate_spec.py`: refuse a guard whose compiled form leaves tokens unread, that names an
   identifier which is not a variable, or that the two evaluators read differently. Three guards
   fail today; each is a silent wrong branch.
2. Fix the three guards (rename `new wallet name` to an identifier, write the psbt flag as a prose
   flag the harness can set, write the `enabled_when` as `true`).
3. Order the two "Open SD card file" rows: guarded row first.
4. Count coverage per definition (`identity.py` output), and stop counting `toggle` rows as
   simulator-testable until a driver exists.
5. Give the harness a driver for `toggle`, `select` and `scan`, or declare those rows hardware-only.
