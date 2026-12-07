# Experiment C: a firmware atlas, generated instead of written

2026-12-06, the second improvement session (OpenCode). Backlog entry `IMP-005`. Status:
measured. Nothing in the firmware, the tools or the rules was changed. The generator is kept
as `2026-12-06-process-improvement/atlas.py` (481 lines, the standard library only).

## Question

Can one generated page show what is known about every state of the firmware (its proof, its
port, where it comes from, when it was added) better and cheaper than a page that is written
by hand? The mission asks for the value of the automated and of the manual approach to be
measured.

## What it is

`atlas.py --root <tree> --out <dir>` reads only files of the repository and its `build/`
directory and writes one HTML file: 311 KB, 0.3 s to build. It loads nothing from outside: its two
scripts are inline, and the 192 addresses outside the page are links to the legacy source
at its commit, for navigation.

| source | what the atlas takes from it |
|---|---|
| `rust/model/spec.json` | the states, their transitions and guards, the host commands |
| `spec/stories/*.json` | which gate or nightly story reaches a state, a transition, a command |
| `tools/coverage.py` | the sets "reached by a story" and "simulator-testable" |
| `port/map.json`, `spec/legacy-map.json` | the port row and the status of the legacy UX item |
| `spec/legacy/inventory.json` | the legacy source of a state (file and line) |
| `spec/screens.json`, `spec/theme.json` | the widget types a template needs |
| `rust/model/src/lib.rs` | the widget types the Rust renderer has an arm for (the model builds the view-model of a screen; the Slint window `rust/sim/ui/app.slint` draws it) |
| `wireframes/`, legacy screenshots | the picture of a state, when there is one |
| `build/crawl/legacy_sim/crawl.json` | the recorded screens and their arriving edges |
| `build/supervisor/ledger.jsonl`, `git log` | the units of the day; the commit that first named a state |

The page: nine tiles with the numbers of the day, a flow map (one column per distance from
boot, one box per state, coloured by its proof), and six tables: states (105 rows),
transitions (259), host commands (18), screen templates (23), legacy UX items (47), history
of the spec (39 commits). A state row can be clicked to see its record. The page was opened in
headless Chrome and read; the screenshot (467 KB) is not kept.

## What the first run showed

Numbers at `76d2683` with the `build/` directory of the main checkout: 71 of 105 states
reached by a story, 97 of 171 simulator-testable transitions fired, 8 of 18 host commands
sent, 114 stories (17 hand-written, 38 recorded for the gate, 59 nightly), 18 green units of
58 ledger rows.

1. **The status line understates what the window draws.** The atlas says 16 of 23 templates
   are drawn completely (static reading of the renderer's source); the status line says 4. The
   status line uses a fixed set of three widget types in `tools/status.py`
   (`RENDERED_WIDGET_TYPES`), unchanged while three units of the day gave the renderer an arm
   for five widget types: switch and table (`widget:mnemonic_new`, 12:13 UTC), button matrix
   and text area (`widget:numeric_input`, 12:56), QR code (`widget:wallet_address`, 13:35).
   The atlas reads the set from the source of the model at every run; a first version of it
   held the set as a constant, which was the same weakness one day younger. It also names the seven
   templates that are still incomplete: `progress`, `input`, `derivation_input`,
   `numeric_input`, `mnemonic_new`, `mnemonic_recover`, `exit_dialog`.
2. **Eighteen states reached by no story, by name**: `alert.key_deleted`, `alert.key_loaded`,
   `alert.key_stored`, `alert.mnemonic_saved`, `alert.pin_attempts_warning`,
   `alert.wallet_exported`, `alert.xpub_saved`, `blinding.key`, `mnemonic.imported`,
   `modal.mnemonic_exit`, `numeric.bip85_bytes`, `prompt.already_signed`, `prompt.backup`,
   `prompt.file_exists`, `prompt.setlabel`, `prompt.sighash`, `prompt.slip77`,
   `prompt.unknown_wallet`. The status line has the count only. (Corrected below: three of
   the eighteen are reached.)
3. **Ten host commands sent by no story**: `addasset`, `backup`, the three exports
   (ColdCard, Specter, BlueWallet), `dumpassets`, `getrandom`, `import_mnemonic`,
   `set_mnemonic`, `showaddr`, `slip77`, `verify_address`.
4. **Pictures without states, states without pictures.** Two wireframes name a state that
   does not exist (`alert.settings_updated`, `prompt.reboot_required`); five states have no
   wireframe (`alert.qr_settings_confirm_error`, `alert.sd_no_files`,
   `alert.settings_confirm_error`, `blinding.key`, `boot`). Eight legacy screenshots are
   named by story step (`01_pin_choose` to `08_prompt_reboot`), so no state can be linked to
   its picture.
5. **Seventeen recorded screens match no spec state by template and title** (98 arriving
   edges), among them `menu / Select a format`, the screen of the splice in Experiment A.
   The join by template and title is too weak; it needs the identity of Experiment A.
6. **The spec grows slowly.** Of 105 states, 101 were named in the first commit of the spec
   (`8590dc3`, 5 December); four were added since: `alert.settings_confirm_error` and
   `alert.qr_settings_confirm_error` (`d0f6acd`, 07:47 UTC, a divergence unit),
   `alert.sd_no_files` (`6e5c347`, 10:06 UTC, a divergence unit), `blinding.key`
   (`4b5110f`, 06:57 UTC). The history column is informative for those four only.

## An error the atlas inherits

The atlas reads "reached by a story" from `tools/coverage.py`. That tool derives the set
from the transitions a story fires, looked up by the key (from, action, argument). Twenty-one
such keys are shared by 51 transitions that differ in guard and target, and the tool credits
the first transition with the key, not the one that fired. A host flow sets the state
directly, without a transition, so its prompt is never credited.

Measured over the 114 stories (the spec model, with every assignment to its state recorded):

| set | states |
|---|---|
| credited by `coverage.py` (the headline) | 71 |
| targets of the transitions actually fired | 67 |
| states the model is in while a story replays | 66 |
| credited, never entered by the model in any story | 8: `alert.critical_wipe`, `alert.key_loaded_storage`, `alert.xpubs_saved_all`, `alert.xpubs_saved_all_cc`, `bip85.result`, `mnemonic.export`, `sd.select_file`, `storage.smartcard` |
| entered, not credited | 3: `alert.wallet_exported`, `alert.xpub_saved`, `prompt.setlabel` |

So "71 of 105 states reached" should be 66 of 105, and three of the eighteen states in
finding 2 are reached. The story `host.setlabel` is the clear case: it replays with no error
on every executor, its fifth step asserts the popup (`Set device label to: Foo`), the model
is in `prompt.setlabel` twice during the replay, and the tool does not count the state.

## Automated against manual

| | the atlas | the capability map (`docs/playbook/capability-map/`) |
|---|---|---|
| question | which spec state has proof, a port row, a source, a history | which of four projects implements a capability, where, proven by which vectors |
| how it is made | derived; no row is written | 112 rows written by an agent (28 capabilities in four projects), with scripts that find the lines again |
| cost of one run | 0.3 s | 36 minutes of an agent, 109 tool steps, then verification by the supervisor (`prompts/00b-capability-map.md`) |
| fresh for another tree | `--root <tree>` | the refresh script re-anchors the specte-rs column |
| what it cannot do | judge; it shows the claim of the port map, not the truth | stay true when the code moves, without the refresh |
| first run found | six points above, and the error it inherits | its own findings, in its file |

They answer different questions; neither replaces the other. The measured value of the
automated page is that every number on it can be regenerated for any commit in under a
second, so a number cannot be stale by a day as the status line's "4 of 23" was. Its limit is
the same: it is as right as its sources, and finding 2 was wrong in three states until the
trace of the model was taken.

## Proposal (IMP-005)

1. Move the generator to `tools/atlas.py`; the supervisor regenerates it into
   `build/atlas/` after every green unit (not committed, like the rest of `build/`).
2. Add a column "entered by the model" from the trace of the story replays next to the
   column of `coverage.py`, so the two numbers are seen together. The same trace is the fix
   for `coverage.py` itself (a change to a tool that reports on the work: the owner's word,
   an infrastructure worktree).
3. Name the legacy screenshots by state, not by story step.
4. Join recorded screens to spec states by the identity of Experiment A.

## Reproduction

```
python3 docs/research/experiments/2026-12-06-process-improvement/atlas.py \
    --root /root/rewrite/specte-rs --out /tmp/opencode/atlas-out
```

It reads `build/` of the tree given; a tree without `build/` gives zeros for the recording
and the ledger, and says so in the tiles.

## Evidence

- `2026-12-06-process-improvement/atlas.py`: the generator.
- The page itself is derived data and is not kept under `docs/`.
- `2026-12-06-process-improvement/coverage_trace.py`: the measurement of the table "An
  error the atlas inherits". `coverage_trace.py <tree>` replays the 114 stories with a model
  that records every assignment to its state and compares the sets. Run on `3009a11` and on
  `76d2683`: the same numbers (774 transitions fired, 21 shared keys, 71, 67, 66, 8, 3).
