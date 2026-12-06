# EXP-E, step 0: which transitions of `spec/flows` one generated story fires

Test fire of the research wake (Hermes cron), 2026-12-06, 22:29Z to 22:37 UTC, run at the
owner's request while the night window was open. EXP-A stayed with the night window.

- Base: `origin/main` at `37edfb2`, branch `research/EXP-E-20261206`, own worktree.
- Tool: `tools/research/story_coverage.py`, new in this commit. It imports the recorder of
  `tools/coverage.py` (`Recording`, `key`, `hardware_transition`) and `validate_spec.replay`.
  `tools/coverage.py` and `python/specter_harness/` are not changed.

## What was measured, and what was not

Measured: the transitions of `spec/flows/` that each of the 55 tests of the two generated
suites fire on the spec model (`tests/robot/generated/recorded.robot`, 38 tests;
`legacy_v1.robot`, 17 tests), and two of them row by row: `wallets.rename` and
`wallets.browse_default`.

Not measured: no story was amplified, no variant was replayed on the Rust model or on the
legacy simulator, no mutant was run. EXP-E's method starts with a mutation baseline and no
mutation tool for Rust is installed on this host (registry question Q3). This file is the
coverage half of that baseline, nothing more. The experiment's status is `running`, not
`done`.

## Commands

```
git -C /root/rewrite/specte-rs fetch origin
git -C /root/rewrite/specte-rs worktree add -b research/EXP-E-20261206 \
    /root/src/worktrees/specte-rs-research-20261206 origin/main
ln -s /root/rewrite/specte-rs/.venv /root/src/worktrees/specte-rs-research-20261206/.venv
cd /root/src/worktrees/specte-rs-research-20261206

PYTHONDONTWRITEBYTECODE=1 python3 tools/coverage.py --json      # section 1
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/research/story_coverage.py --all    # section 2
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/research/story_coverage.py --gaps   # section 3
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/research/story_coverage.py wallets.rename   # section 4
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/research/story_coverage.py --pick   # section 5
```

Nothing is written by these commands and no device is started. All 55 tests replay on the
spec model without error.

## Numbers

### 1. Baseline over all 114 stories: `tools/coverage.py --json`

{
  "transitions_total": 259,
  "transitions_fired": 113,
  "transitions_simulator_testable": 171,
  "transitions_simulator_fired": 97,
  "states_total": 105,
  "states_seen": 71,
  "host_commands_total": 18,
  "host_commands_exercised": 8,
  "host_commands_simulator_testable": 18,
  "stories": 114,
  "coverage_simulator_percent": 56.7,
  "coverage_states_percent": 67.6
}

The compiled spec holds 114 stories: `recorded.json` 38, `legacy_v1.json` 17 (these 55 are
the generated suites) and `recorded_edges.json` 59, which is not generated into
`tests/robot/generated/`.

### 2. The 55 generated tests, one line each: `--all`

Columns: story steps, transition occurrences, distinct rows, distinct keys, simulator-testable
rows, hardware rows, states, by flow file.

compiled spec: 259 transitions, 229 distinct keys (from, do, arg); 114 stories; generated suites: legacy_v1.robot 17 tests, recorded.robot 38 tests
suite              test                   steps fired dist keys  sim  hw  st  errors  by file
legacy_v1.robot    onboarding.new_key         9     4    4    4    4   0   6  none                                     core:4
legacy_v1.robot    onboarding.pin_mismatch    10     5    4    3    4   0   4  none                                     core:4
legacy_v1.robot    onboarding.recover        11     5    5    5    5   0   6  none                                     core:5
legacy_v1.robot    onboarding.recover_wrong_pin    13     8    8    8    8   0   8  none                                     core:8
legacy_v1.robot    settings.navigate         22    13   12   12   12   0  10  none                                     core:12
legacy_v1.robot    settings.change_pin       17    12   10   10   10   0  10  none                                     core:10
legacy_v1.robot    wallets.browse_default    27    16   15   15   15   0  11  none                                     core:5 wallets:10
legacy_v1.robot    wallets.rename            17    13   12   12   12   0  10  none                                     core:5 wallets:7
legacy_v1.robot    xpubs.single_key          17    10   10   10   10   0   9  none                                     core:5 keys:5
legacy_v1.robot    bip85.derive_mnemonic     14     9    9    9    9   0   9  none                                     core:5 keys:4
legacy_v1.robot    host.setlabel              9     4    4    4    4   0   6  none                                     core:4
legacy_v1.robot    host.signmessage           7     7    7    7    7   0   7  none                                     core:5 host:2
legacy_v1.robot    host.addwallet            12     9    9    9    9   0   8  none                                     core:6 host:2 wallets:1
legacy_v1.robot    host.sign_cancel           6     6    6    6    6   0   7  none                                     core:5 wallets:1
legacy_v1.robot    host.sign_confirm          6     6    6    6    6   0   8  none                                     core:5 wallets:1
legacy_v1.robot    host.addwallet_foreign     7     6    6    6    6   0   7  none                                     core:5 wallets:1
legacy_v1.robot    settings.network_label    26    16   11   11   11   0  10  none                                     core:11
recorded.robot     crawl.001                  9     9    9    9    8   1  11  none                                     core:5 wallets:4
recorded.robot     crawl.002                 11     9    9    9    9   0  10  none                                     core:5 keys:4
recorded.robot     crawl.003                  9     8    8    8    8   0  10  none                                     core:5 keys:3
recorded.robot     crawl.004                  8     8    8    8    8   0   8  none                                     core:8
recorded.robot     crawl.005                  6     6    6    6    6   0   8  none                                     core:6
recorded.robot     crawl.006                  8     8    8    8    8   0  10  none                                     core:5 keys:3
recorded.robot     crawl.007                  8     8    8    8    8   0  10  none                                     core:6 keys:2
recorded.robot     crawl.008                  9     9    9    9    9   0  10  none                                     core:5 wallets:4
recorded.robot     crawl.009                  8     8    7    7    7   0   8  none                                     core:5 wallets:2
recorded.robot     crawl.011                  8     7    7    7    7   0   9  none                                     core:5 keys:2
recorded.robot     crawl.012                  4     4    4    4    3   1   6  none                                     core:4
recorded.robot     crawl.013                  9     9    9    9    9   0  11  none                                     core:5 wallets:4
recorded.robot     crawl.014                  8     8    8    8    8   0  10  none                                     core:5 wallets:3
recorded.robot     crawl.015                  8     8    8    8    8   0  10  none                                     core:5 wallets:3
recorded.robot     crawl.016                  9     8    8    8    8   0   9  none                                     core:5 keys:3
recorded.robot     crawl.017                  9     8    7    7    7   0   8  none                                     core:5 keys:2
recorded.robot     crawl.018                  9     8    8    8    7   1  10  none                                     core:5 keys:3
recorded.robot     crawl.019                  9     8    8    8    8   0  10  none                                     core:5 keys:3
recorded.robot     crawl.020                  7     7    7    7    7   0   9  none                                     core:5 keys:2
recorded.robot     crawl.021                  7     7    7    7    7   0   8  none                                     core:7
recorded.robot     crawl.022                  7     7    7    7    7   0   8  none                                     core:7
recorded.robot     crawl.023                  7     7    7    7    7   0   8  none                                     core:7
recorded.robot     crawl.024                  7     7    7    7    7   0   8  none                                     core:7
recorded.robot     crawl.025                  7     7    7    7    7   0   8  none                                     core:7
recorded.robot     crawl.026                  6     6    6    6    6   0   8  none                                     core:5 keys:1
recorded.robot     crawl.027                  6     6    6    6    6   0   8  none                                     core:5 keys:1
recorded.robot     crawl.028                  6     6    6    6    6   0   8  none                                     core:6
recorded.robot     crawl.029                  6     6    6    6    6   0   8  none                                     core:6
recorded.robot     crawl.030                  5     5    5    5    4   1   7  none                                     core:5
recorded.robot     crawl.031                  5     5    5    5    4   1   7  none                                     core:5
recorded.robot     crawl.032                  5     5    5    5    5   0   7  none                                     core:5
recorded.robot     crawl.033                  4     4    4    4    4   0   6  none                                     core:4
recorded.robot     crawl.034                  4     4    4    4    4   0   6  none                                     core:4
recorded.robot     crawl.035                  4     4    4    4    4   0   6  none                                     core:4
recorded.robot     crawl.036                  4     4    4    4    4   0   6  none                                     core:4
recorded.robot     crawl.037                  4     4    4    4    3   1   6  none                                     core:3 host:1
recorded.robot     crawl.038                  3     3    3    3    3   0   5  none                                     core:3
recorded.robot     crawl.039                  3     3    3    3    3   0   5  none                                     core:3
union of the 55 tests of the generated suites: 87 distinct transitions (86 keys), 81 simulator-testable, 6 hardware; by file: core:41 host:5 keys:21 wallets:20
union of all 114 stories: 114 distinct transitions (113 keys), 100 simulator-testable, 14 hardware; by file: core:57 host:7 keys:30 wallets:20

### 3. Rows against keys: `--gaps`

`tools/coverage.py` identifies a transition by the key (from, do, arg). The compiled spec has
259 rows and 229 keys, so 30 rows share a key with another row (core 7, host 7, keys 13,
wallets 5), and the key of a hardware row is counted as hardware even when a simulator-testable
row has the same key (171 simulator-testable keys against 194 simulator-testable rows).

stories matched to the generated tests: 55; 114 stories replayed, 259 rows, 229 keys
by key: the generated tests fire 78 of the 171 simulator-testable keys (45.6 %); all stories fire 97 (56.7 %)
by row:                                                             rows  sim   hw
all rows                                                            259  194   65
fired by the generated tests                                         87   81    6
fired by any story                                                  114  100   14
never fired, key never fired (what coverage.py --list prints)       128   81   47
never fired, a row with the same key fired                           17   13    4

rows never fired by any story although a row with the same key fired:
    10 core.json     pin.enter                          pin    wrong                      when attempts_left <= 1 -> alert.critical_wipe
    40 core.json     menu.main                          click  Open SD card file          when the SD card has a file with an allowed extension -> sd.select_file
    46 core.json     settings                           click  {{keystore.storage_button  when keystore.storage_button == 'Smartcard storage' -> storage.smartcard
   111 host.json     alert.sd_no_files                  click  OK                         when mnemonic_loaded -> menu.main
   145 keys.json     xpubs.save_format                  click   Back                     when xpubs.export == 'range' and sd_absent -> error
   146 keys.json     xpubs.save_format                  click   Back                     when xpubs.export == 'range' and not sd_absent -> alert.xpubs_saved_all_cc
   147 keys.json     xpubs.save_format                  click  Specter-DIY (plaintext)    when xpubs.export == 'account' and sd_absent -> error
   151 keys.json     xpubs.save_format                  click  Specter-DIY (plaintext)    when xpubs.export == 'range' -> alert.xpubs_saved_all
   165 keys.json     numeric.bip85_index                key                              when bip85.item == 5 -> numeric.bip85_bytes
   166 keys.json     numeric.bip85_index                key                              when bip85.item == 3 or bip85.item == 4 -> bip85.result
   179 keys.json     storage.flash                      click  Save key                   when not mnemonic_loaded -> error
   180 keys.json     storage.flash                      click  Save key                   when mnemonic_loaded and keystore.storage_button == 'Flash storage' -> storage.name
   234 wallets.json  wallet.export                      click  Save to SD card            when not sd_absent and file_exists -> prompt.overwrite_sd
   237 wallets.json  wallet.export                      click  Save to SD card            when sd_absent -> error
   241 wallets.json  wallet.rename                      click   Done                     when rename_text == '' or rename_text == wallet.name -> $pop
   247 wallets.json  wallet.confirm                     click  Cancel                     when None -> $pop
   248 wallets.json  wallet.confirm                     click  Confirm                    when None -> $pop

Checks: 128 + 17 = 145 = 259 - 114. 81 + 13 = 94 = 194 - 100. The 81 rows in the fourth line
are the rows `tools/coverage.py --list` prints.

### 4. One story in full: `wallets.rename` (`legacy_v1.robot`)

It is the only test of the generated suites with a text step: `Type Text` occurs once in
`tests/robot/generated/` (`legacy_v1.robot`, this test, the value `Savings`) and in none of the
38 recorded tests, which reach an input screen but never type.

test wallets.rename of legacy_v1.robot (story file legacy_v1.json): 17 steps, 13 transition occurrences, 12 distinct transitions (12 keys), 12 simulator-testable, 0 hardware, 10 states, 0 unmatched; replay errors: none
 idx file           x cls  from                               do     arg                        when                       -> to | push
   4 core.json      1 sim  pin.setup.choose                   pin    any                        None                       -> pin.setup.confirm
   5 core.json      1 sim  pin.setup.confirm                  pin    any                        pin == pin_tmp             -> $pop
  13 core.json      1 sim  menu.init                          click  Generate new key           None                       -> mnemonic.new
  18 core.json      1 sim  mnemonic.new                       click   Done                     None                       -> menu.main
  35 core.json      1 sim  menu.main                          click  Wallets                    None                       -> wallets.list
 217 wallets.json   1 sim  wallets.list                       click   Back                     None                       -> $pop
 218 wallets.json   2 sim  wallets.list                       click  {{wallet name}}            None                       -> wallet.address
 219 wallets.json   1 sim  wallet.address                     click  Close                      None                       -> $pop
 222 wallets.json   1 sim  wallet.address                     click   Settings                 None                       -> wallet.menu
 228 wallets.json   1 sim  wallet.menu                        click   Change the name          None                       -> wallet.rename
 239 wallets.json   1 sim  wallet.rename                      text   $text                      None                       -> $self
 240 wallets.json   1 sim  wallet.rename                      click   Done                     rename_text != '' and ren  -> $pop

### 5. The test with the most steps: `wallets.browse_default` (`--pick`)

test wallets.browse_default of legacy_v1.robot (story file legacy_v1.json): 27 steps, 16 transition occurrences, 15 distinct transitions (15 keys), 15 simulator-testable, 0 hardware, 11 states, 0 unmatched; replay errors: none
 idx file           x cls  from                               do     arg                        when                       -> to | push
   4 core.json      1 sim  pin.setup.choose                   pin    any                        None                       -> pin.setup.confirm
   5 core.json      1 sim  pin.setup.confirm                  pin    any                        pin == pin_tmp             -> $pop
  13 core.json      1 sim  menu.init                          click  Generate new key           None                       -> mnemonic.new
  18 core.json      1 sim  mnemonic.new                       click   Done                     None                       -> menu.main
  35 core.json      1 sim  menu.main                          click  Wallets                    None                       -> wallets.list
 217 wallets.json   1 sim  wallets.list                       click   Back                     None                       -> $pop
 218 wallets.json   1 sim  wallets.list                       click  {{wallet name}}            None                       -> wallet.address
 219 wallets.json   1 sim  wallet.address                     click  Close                      None                       -> $pop
 220 wallets.json   1 sim  wallet.address                     click                            None                       -> $self
 221 wallets.json   1 sim  wallet.address                     click                            index > 0                  -> $self
 222 wallets.json   2 sim  wallet.address                     click   Settings                 None                       -> wallet.menu
 225 wallets.json   1 sim  wallet.menu                        click  Show detailed information  None                       -> wallet.info
 226 wallets.json   1 sim  wallet.info                        click   Back                     None                       -> wallet.address
 227 wallets.json   1 sim  wallet.menu                        click  Export wallet descriptor   None                       -> wallet.export
 230 wallets.json   1 sim  wallet.export                      click   Back                     None                       -> wallet.address

### 6. Runtime

`/usr/bin/time -f %e`, three runs for the first two, two for the third: `tools/coverage.py
--json` 0.10 s; `story_coverage.py --all --json` 0.10, 0.11, 0.10 s; one story (`wallets.rename`)
0.04 s. The replay of the spec model costs nothing that matters; the cost of EXP-E is in the
Rust model replays and the mutation runs, which were not run.

## Findings

1. **The 55 generated tests fire 87 distinct rows, 81 of them simulator-testable; all 114
   stories fire 114 rows, 100 simulator-testable.** The 59 stories of `recorded_edges.json` add
   27 rows, 19 of them simulator-testable. By key, the generated tests fire 78 (45.6 %) of
   the 171 simulator-testable keys and all stories 97 (56.7 %). Source: `--gaps`.
2. **The status line's key hides 17 rows.** They were never fired by any story, but a row with
   the same key was, so the 56.7 % count them as covered. 13 are simulator-testable
   (core 1, keys 8, wallets 4); all 17 are core 3, host 1, keys 8, wallets 5. The list is in the
   output of `--gaps`. For EXP-E's
   `measure` ("transitions newly covered") the count must therefore be by row, as
   `tools/research/story_coverage.py` does it. Whether `tools/coverage.py` should count by row
   is the owner's decision (it is a file that reports the work); nothing is changed here.
3. **`wallets.rename` is the amplification target the entry's note names, and it has three
   unexercised rows next to its path** (`spec/flows/wallets.json`, indexes of the compiled
   spec): row 241, Done with an empty or an unchanged name (never fired by any story, and
   hidden behind row 240, Done with a new name); row 242, Back from the rename screen (never
   fired, listed by `--list`); row 223, reaching the rename screen by clicking the title on the
   address screen (never fired, listed). Three mechanical variants of this one story are
   expected to fire them (not run in this step): Done without typing, Back instead of Done,
   and the title instead of Settings.
   The story fires 12 distinct rows (core 5, wallets 7), all simulator-testable.
4. **A recorder must drop `_flags`.** The rows the model returns from `_find_transition` carry
   a `_flags` key that is not in the compiled spec; a comparison that does not drop it matches
   no row (observed in the first run of the script: 0 of 16 rows matched).

## What this prepares, and what stays open

- Next step of EXP-E, not done: amplify `wallets.rename` with the three variants of finding 3,
  keep those the legacy simulator accepts, replay them on the spec model and the Rust model,
  count the rows newly fired (expected: up to three) and the mutants killed.
- Open before any mutant count: no mutation tool for Rust on this host (Q3: `cargo-mutants`
  not installed). Needed: the owner's word to install it, or the method's fallback, a
  hand-made mutant set.
- Not read in this step: none of the six items of EXP-E (DSpot, Meta TestGen-LLM, the
  event-flow model, Sapienz, AALpy, Randoop). No item status was raised.

## Process observations of the test fire

- The holder of EXP-A (the night window) is written in the wake ledger of
  `docs/windows/2026-12-06-night-unattended.md`, not in the claim log of
  `docs/handoff/hermes.md` (section 6). A wake that follows the rule "take a `running` one only
  if the claim log shows nobody holding it" cannot see that holder.
