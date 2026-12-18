# The alignment: the port reads a mnemonic as the device reads it (2026-12-18)

By D21 (`docs/coordination/DECISIONS.md`, the words on #501) the port aligns with the
legacy device, and the difference it had on the blanks of a mnemonic is taken out:
`mnemonic-spaces` (#88, line 4), `DIV.mnemonic-spaces` of `port/ledger.json`. The port read
a key of words between any blanks, where the device refuses them. It reads them as the
device does now, on every path. **The run of the differential tool says the two agree: the
same 25,000 cases as [the full run of `main`](../2026-12-18-differential-multisig/full-run-of-main.md),
and the 407 rows that stood on `mnemonic-spaces` are at parity, none other moved.** Lane
`parity/differential-fuzz`, worktree `specte-rs-fuzz-diff`, on `main` at `9c83734b`; the
record of the run is [summary-run.json](summary-run.json).

## The question

What does the device do with the blanks of a mnemonic, what did the port do, and does the
run of the tool say they agree once the port does the same?

## What the device does (`fa39eb7`, the tree of the oracle)

Two rules, at two doors:

- **`bip39.mnemonic_is_valid(mnemonic)`** asks `mnemonic_to_bytes`
  (`f469-disco/libs/common/embit/src/embit/bip39.py:10-63`): the words are what a split on
  one space gives (`:13`), each is in the list as written (`:20-21`), the count is 12 to 24
  in steps of three (`:14-15`), and the checksum is compared (`:61-62`). Nothing is stripped
  and nothing is normalized. So a blank before or after the words, a second one between two
  words, a tab, a no-break space, or a word in another spelling is no mnemonic.
- **`RAMKeyStore.set_mnemonic(mnemonic, password)`** (`src/keystore/ram.py:54-66`) keeps
  `mnemonic.strip()` (`:62`), judges that (`:63-64`), and makes the key of it
  (`mnemonic_to_seed(self.mnemonic, password)`, `bip39.py:75-87`). So a blank the strip
  takes off at the ends is no error on a load.

The `str.strip()` of the MicroPython of the oracle takes off **six characters and no
others**: `09 0A 0B 0C 0D 20`. Measured on 2026-12-18 with [strip_set.py](strip_set.py), 33
characters asked one by one, the answer in [strip_set.txt](strip_set.txt): U+0085, U+00A0,
U+1680, U+2000 to U+200A, U+2028, U+2029, U+202F, U+205F and U+3000, which the White_Space
of Unicode counts and the `str::trim` of Rust takes, stay with the words; U+001C to U+001F,
which the `strip` of Python takes, stay as well.

Which rule a door uses:

| door of the legacy | words handed on | rule |
|---|---|---|
| text import, init menu (`Specter.import_mnemonic`, `src/specter.py:299-326`) | the request decoded, cut at `\r`, then at `\n` | judged as cut, no strip (`:320`) |
| text import, main menu (`maybe_import_mnemonic`, `src/specter.py:650-677`) | the same | judged as cut, no strip (`:669-670`) |
| backup app over USB (`src/apps/backup.py:22-30`) | `stream.read().strip()` | stripped, then judged (`:23-25`) |
| every load | `set_mnemonic` | stripped, then judged (`ram.py:62-64`) |

## What the port did (`9a84e819`)

- `is_valid` was `Mnemonic::parse_in(Language::English, mnemonic).is_ok()`
  (`rust/wallet/src/mnemonic.rs:29-31`), and `to_seed`, `root_key` and `seed_qr` the same.
  The crate splits the words on any whitespace of Unicode and reads a word in any spelling
  NFKD makes one (`bip39-3.0.0/src/lib.rs:589-603`, `:673-680`): the port made a key of
  `abandon  abandon …` and of a phrase in fullwidth letters, and said they were valid.
- The model trimmed the first line of an import (`rust/model/src/host.rs:296`) and the
  words of a backup (`:349`) with `str::trim`, the White_Space of Unicode: a no-break space
  before the words was refused by the device and read as a key by the port.
- The key kept the words as they were given (`Loaded::load_with`, `rust/crypto/src/lib.rs`).

## What it does now

- `rust/wallet/src/mnemonic.rs`: one reading, [`parse`]: the words are what a split on one
  space gives and no piece is empty; then the crate reads them, and answers only if what it
  read is the pieces as written (`parsed.words()` beside `words.split(' ')`). `is_valid` is
  `parse(mnemonic).is_ok()`, the rule of `bip39.mnemonic_is_valid`. `to_seed`, `root_key`
  and `seed_qr` read `strip(words)`, the rule of `set_mnemonic`, where `strip` takes off
  the six characters the oracle does.
- `rust/crypto/src/lib.rs`: the key holds `strip(words)`, as the device holds
  `self.mnemonic`.
- `rust/model/src/host.rs`: an import hands the wallet the first line as it is cut, and a
  backup the words stripped as the device strips them (`device_strip`); the model judged
  nothing of this by itself before, and judges nothing now.
- `tools/differential/known_divergences.json`: the entry `mnemonic-spaces` is gone, the
  family with it. `port/ledger.json`: `DIV.mnemonic-spaces` is closed.

The tests, each naming the line of the legacy it reads: in `rust/wallet/src/mnemonic.rs`,
`the_words_are_split_on_one_space` (leading, trailing, doubled, tab, U+00A0, U+3000),
`the_words_are_read_as_written` (fullwidth, NFKD, uppercase), `the_key_is_made_of_the_words_
the_device_strips` (the six taken, the others kept, `is_valid` stripping nothing); in
`rust/crypto/src/tests/keys.rs`, the assertion of `words_are_a_key_or_not_before_any_prompt`
that a padded phrase is a key is turned to the device's answer (it said so in its own
words all along: "as the legacy's `bip39.mnemonic_is_valid` says"), and
`the_key_holds_the_words_the_device_strips`; in `rust/model/tests/crypto.rs`,
`an_import_hands_the_wallet_the_words_as_cut` and
`the_backup_strips_the_blanks_of_the_device_and_no_others`.

## What the run says

Same seed, so same cases: every row of the run after has the id and the case of the run
before. Before: `main` at `9a84e819`, the driver `b0e08919…713a22`. After: the driver
`4a3c577b…d251bd`, built of the code of this record. The oracle in both: `110c0373…6206f0`.

| | before | after |
|---|---|---|
| total | `known 2,289, parity 21,691, unreachable-input 1,020` | `known 1,882, parity 22,098, unreachable-input 1,020` |
| families of the ledger | 12, all accepted | 11, all accepted |
| `mnemonic-spaces` | 407 | — (no longer a family) |
| `mnemonic_is_valid` | parity 820, `value-mismatch` 180 | parity 1,000 |
| `seed` | parity 882, `legacy-refuses` 118 | parity 1,000 |
| `root_key` | parity 891, `legacy-refuses` 109 | parity 1,000 |
| rows whose words carry another blank than one space (the tag `mnemonic:blanks`) | 620: 407 known, 213 parity | 620 at parity |
| unexplained | 0 | 0 |
| process deaths (legacy, port) | 0, 0 | 0, 0 |

**407 rows moved, all to parity, and no other row moved:** 180 of `mnemonic_is_valid`
(`value-mismatch` → `parity`), 118 of `seed` and 109 of `root_key` (`legacy-refuses` →
`parity`). The 1,020 cases neither side can take are the same ones, a mnemonic with its last
word taken off or replaced. The other eleven families keep their counts to the case, and so
does every one of the eight kinds of the host.

So, on the words of a mnemonic, the port is as the device is on what was asked.

## The difference that stays, recorded

- **The legacy keeps the words it refused** (`src/keystore/ram.py:61-64`;
  [the survey](README.md), "The finding on the way"). The port does not: a refused load
  changes nothing, not the key, not the wallets, not the words of the key
  (`an_invalid_mnemonic_is_refused`, `rust/crypto/src/tests/keys.rs`). It is an error of
  the legacy that the port does not copy, a difference on purpose under D21.
- **The spec model counts words.** `VectorCrypto::mnemonic_is_valid`
  (`rust/model/src/crypto.rs`), the wallet of the stories recorded by the spec, holds no
  word list and says yes to twelve pieces of any text. It is the stand-in of an executor,
  not of the device, and no user reaches it; it is not changed here.

## How it was read

(1) The code: the two sides at the commits named, by line. (2) The oracle: twice, with a
script kept beside this file each time (`strip_set.py`; `refused_set_mnemonic.py` for the
finding). (3) The run: before on `main` and after on the code of this record, with the seed
`2026-12-18-evening`, 1,000 cases per kind, in the strict mode, in 162.2 s and 158.8 s.

## Limits

- The kinds of the host of the tool ask the `Crypto` seam of the port (`root_key`), not
  `Model::host_begin`: what the model hands the wallet for an import and for a backup is
  pinned by its two tests and by reading, not by the run.
- Nothing ran on a device: the device is the oracle, its MicroPython built at `fa39eb7`.
- `docs/research/registry.json` still carries the finding in its `follow_up` ("EXP-A
  finding: … accepts a mnemonic with double, leading or trailing spaces … Decide: make the
  port strict (single spaces, as the firmware) or record the leniency …"). It is decided
  (D21) and done; the registry is the research's to clean, and the obligations ledger says
  the divergence is closed while the registry carries it.
