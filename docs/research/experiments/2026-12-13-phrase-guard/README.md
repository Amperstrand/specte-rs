# The words of the key are asked of the wallet only where a table of words is shown (`phrase-guard`, #356)

**What a user does:** nothing new. A user who starts a device, chooses a PIN, walks the menus,
reads the address of a wallet and the settings, and asks to see the recovery phrase: the words
of the key are read from the wallet when the export of the key is opened and drawn, and at no
other moment of that way.

**Who ran what:** the lane `phrase-guard` (OpenCode, coordinator `w16:p4R`) made the change,
wrote the tests and ran everything in this directory, on 2026-12-13.

## The heads

| what | commit |
|---|---|
| `origin/main` when the lane began | `d41f836` |
| `origin/main` the counts were read on first: the baseline of the counts "before" | `ae118ae` (#365: the unit tests of `specte-crypto` leave `lib.rs`; nothing under `rust/model` or `rust/board` moved) |
| `origin/main` the change sits on | `ac92a26` (#368: the scanner of the firmware is pinned) |
| the change | the commit of this directory, on `ac92a26` |
| the mutant | the change with the guard left out of `Model::phrase_for`, on `ae118ae` |

The probe was run at `d41f836` too, before the first edit of the lane: the counts were those of
`ae118ae`. The counts, the suites and the journeys below were read a first time at `ae118ae`
with the change, and again at `ac92a26` with it: the same figures. `6b9cdfa` (#366) changes no
file under `rust/`, `spec/` or `port/`; `ac92a26` (#368) changes `rust/board/Cargo.toml`,
`rust/board/Cargo.lock`, `rust/board/README.md` and `rust/board/firmware/src/gm65.rs`, beside the
two obligations pages.

## The change

1. `rust/model/src/lib.rs`: `Model::phrase_for` answers an empty phrase, and asks nothing, on
   every state whose screen has no table of words (`lib.rs:2643`). `shows_word_table`
   (`lib.rs:3169`) says which have one: the template of the screen has a `table` widget that
   `widgets_of` draws there, one that is not optional or that `OPTIONAL_TABLE_ON` turns on
   (`prompt.backup`). Six states today: `bip85.mnemonic`, `mnemonic.export`, `mnemonic.imported`,
   `mnemonic.new`, `mnemonic.recover` and `prompt.backup`. No change to `trait Crypto`, to the
   wallet, to the spec (`rust/model/spec.json` is untouched) or to what a user sees.
2. What asks the wallet for the words of the key now:
   - `lib.rs:2327`, `wallet_before`: once, on Confirm of `prompt.mnemonic_warning`, the way to
     the export, where a wallet that holds no words refuses;
   - `lib.rs:2651`, `phrase_for` on `mnemonic.export`: once a draw;
   - `lib.rs:2679`, the end of `phrase_for`: from a table of words alone, and only where its
     own words are empty or short (a recovery screen nothing is typed on, a new key without its
     words yet, an import that brought none), to choose between the test vector of the recorded
     answers and nothing;
   - `rust/model/src/saves.rs:413`: the file of the mnemonic;
   - `rust/model/src/smartcard.rs:475`: the save of the card.
3. `rust/board/tools/journey.py:1438`, `no_key_asked_before_the_pin`: the check
   `no_key_was_loaded_before_the_pin` of the journey `power-cycle` accepted `phrase` before the
   PIN. It refuses it now: at most `is_locked` may be named.
4. Regenerated with `tools/obligations.py --write`: `port/obligations.json` and
   `docs/coordination/OBLIGATIONS.md`. Two citations moved: `rust/model/src/lib.rs:3357` to
   `3373`, and `rust/board/tools/journey.py:1438` to `1442`.

## The counts: the same probe before and after

`!status` says how many times the wallet was asked of each of its methods
(`crypto.<method>.calls`). The probe reads it at nine places of one way of the loopback with
the real wallet: a fresh device, the PIN chosen, the test mnemonic of the spec recovered, the
menus, the address of the default wallet, the settings, the way to the export, the export.

```
SPECTE_LOOPBACK=<the loopback example, built for the host> python3 docs/research/experiments/2026-12-13-phrase-guard/probe.py after
```

Three records are kept here: `before.json` (`ae118ae`, without the change), `after.json` (the
change on `ac92a26`) and `mutant.json` (the mutant, on `ae118ae`). The words of the key are in
none of them.

| where `!status` is read | the screen | before | after | what the console names, after |
|---|---|---:|---:|---|
| before the PIN, on the opening screen | `PinScreen` | 1 | **0** | nothing |
| before the PIN, after a `screen` command and four requests of the host | `PinScreen` | 2 | **0** | nothing |
| at the first menu, before any tap | `Menu` | 5 | **0** | `load_mnemonic` 1 |
| after one tap | `Menu` | 6 | **0** | `load_mnemonic` 1 |
| on the address of the wallet | `WalletScreen` | 7 | **0** | `load_mnemonic` 1, `wallet_address` 1 |
| on the settings | `Menu` | 10 | **0** | the same two |
| on the warning of the export | `Prompt` | 11 | **0** | the same two |
| on the PIN pad of the way to the export, after Confirm | `PinScreen` | 13 | **1** | the same two, `lock` 1, `phrase` 1 |
| on the export of the key | `ExportMnemonicScreen` | 14 | **2** | `phrase` 2, `unlock` 1 beside them |

The numbers are calls of `phrase`. The one call on the PIN pad of the way to the export is the
pre-check of `wallet_before` on Confirm: the PIN pad itself asks nothing. The second is the draw
of the export. Along the whole way the wallet is asked for the words of the key twice, where it
was asked fourteen times. `load_mnemonic` is asked once, before and after.

Issue #356 read 5 at the first menu and 2 before the PIN at `c364425`: the same here. It read 8
after one tap; at `ae118ae` the same tap reads 6.

## The tests

1. `rust/model/tests/crypto.rs`, `drawing_screens_without_a_word_table_never_asks_the_wallet_for_the_phrase`.
   An unlocked wallet that holds twelve words, behind a fake that counts the calls:
   - the 108 states of the spec whose screen has no table of words are drawn one by one
     (`snapshot_widgets`), the PIN pads, the menus, the wallets, the address of a wallet, the
     settings and the review of a transaction among them: **0 calls**, in all;
   - the five tables that carry words of their own (`bip85.mnemonic`, `mnemonic.imported`,
     `mnemonic.new`, `mnemonic.recover`, `prompt.backup`) are drawn with their words: **0 calls**,
     and their words are on the screen;
   - `mnemonic.export` is drawn twice: **1 call a draw**, and the words of the wallet are on the
     screen. **2 calls in all.**
2. `rust/board/device/tests/loopback_wallet.rs`, `fresh_start_and_non_table_screens_never_ask_the_real_wallet_for_phrase`.
   The device crate on the host, the real wallet behind `TimedCrypto`, a fresh start. Before the
   PIN `!status` names `is_locked` at most (0 calls of `phrase`); 0 through the recovery, the
   menus, the address, the settings and the warning; 1 after Confirm; 2 on the export, whose word
   cells are the words of the key.
3. `rust/board/tools/test_power_cycle.py`, `test_what_the_console_says_of_the_wallet_before_the_pin`.
   `no_key_asked_before_the_pin` accepts nothing, or `is_locked` alone; it refuses `phrase`, alone
   and beside `is_locked`, and `load_mnemonic`, `fingerprint` and `sign`.

## The mutant

The guard left out of `Model::phrase_for`: `let _ = shows_word_table(&self.spec, state);` where
the empty phrase is returned.

| what | with the guard | with the mutant |
|---|---|---|
| test 1 | pass | **FAIL**, exit 101, at `model/tests/crypto.rs:2801:9`: `drawing alert.about asks the wallet for no phrase: 1 calls` (`left: 1`, `right: 0`) |
| test 2 | pass | **FAIL**, exit 101, at `device/tests/loopback_wallet.rs:250:5`: `before the PIN only is_locked may be asked; got ["phrase"]` |
| the probe | 0, 0, 0, 0, 0, 0, 0, 1, 2 | 1, 2, 5, 6, 7, 10, 11, 13, 14: the counts of `ae118ae` without the change (`mutant.json`) |
| the journey `power-cycle` | KNOWN FAIL, 1 of 31 checks | **FAIL**, exit 1, 2 of 31 checks: `no_key_was_loaded_before_the_pin` and `the_pin_set_before_is_the_one_asked_for`; after the restart the console names `phrase` |

The guard was put back. Tests 1 and 2, the suites and the journeys below ran on the tree that
has it.

## What stays green (the change on `ac92a26`, 2026-12-13, 20:36Z to 20:42Z)

Everything in this section was read once before at `ae118ae` with the change (the tests of the
tools at `6b9cdfa`), with the same figures.

| the command | the result |
|---|---|
| `rust/`: `cargo test -p specte-model -p specte-crypto --locked --no-fail-fast -j 4` | 406 passed, 0 failed, over 26 test binaries and doc-test runs |
| `rust/board`: `cargo host-test --locked --no-fail-fast -j 4` | 260 passed, 0 failed, over 20 |
| `rust/board`: `cargo check --locked -j 4` (the firmware, `thumbv7em-none-eabihf`) | exit 0 |
| `rust/board/tools/test_power_cycle.py` | 24 tests, OK |
| `rust/board/tools/test_qr_sign.py` | 14 tests, OK |
| the other tests of the tools that import `journey` | all OK: `test_qr_evidence` 28 (1 skipped), `test_requirements` 4, `test_stepped_clock` 2, `test_sparrow_card` 9, `test_animated_redraw` 5, `test_usb_wire` 20 (1 skipped), `test_usb_sign` 22. The two are skipped for want of `zbarimg` and of the evidence of the unit in this checkout |
| `tools/regen.py --check`, after `tools/obligations.py --write` | OK, 6 checks, at `ae118ae`, at `6b9cdfa` and at `ac92a26` with the change |
| `rust/model/tests/fallbacks.json` | no line gained, none lowered: `stories_replay_in_the_model` passes, and no story test draws a screen |

The journeys on the loopback with the real wallet and a private regtest Bitcoin Core
(`journey.py --loopback --real --probe <name> --rpc-port <a port of the run>`):

| the journey | the result |
|---|---|
| `power-cycle` | KNOWN FAIL, 1 of 31 checks fail: `the_pin_set_before_is_the_one_asked_for` (#338, as before). `no_key_was_loaded_before_the_pin` passes: after the restart the console names no method of the wallet before the PIN, and before the stop `phrase` was never asked |
| `export` (`--no-core`) | PASS |
| `qr-sign` | PASS, 0 of 52 checks fail |
| `usb-sign` | PASS, 0 of 14 checks fail |

## What this does not show

- **The board.** Nothing ran on a board: the firmware was checked for its target and was not
  flashed (the bench is the owner's). The part of the spec the firmware embeds keeps `templates`
  as they are (`rust/model/src/device_spec.rs`, `the_firmware_embeds_the_whole_spec_minus_the_stories`),
  so the guard reads the same tables there.
- **The gate, the ladder and the nightly tier.** The lane ran none of them: they are the
  coordinator's. `rust/model` changed.
- **An image older than this change** asks `phrase` before the PIN, and fails
  `no_key_was_loaded_before_the_pin` of `power-cycle` since that check is stricter. That is
  wanted.
- **Nothing leaked before the change.** The wallet refused `phrase()` while it was locked or held
  no key (`INV.locked-answers-nothing`); the defect was that the device asked on every screen.
