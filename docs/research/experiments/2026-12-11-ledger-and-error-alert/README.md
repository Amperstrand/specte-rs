# The ledger reads the lines of the card, and the alert of an error has its way out (#196, #194)

Date: 2026-12-11. Lane `infra/ledger-and-error-alert`: one shot, in a worktree apart, from `main`
at `4ae4a81`. Both changes are to what judges, so both are the owner's word under D1: the
pull request is a draft and says so in its title. #172 (`board/storage-seam`, a draft at
`34bc01e`) is not touched: it is read here, and merged into trees that are never pushed.

## Change 1: the obligations ledger reads the lines of the card (#196)

### The class and the rule, in `tools/obligations.py`

Written where the other kinds are (`CARD_BY`, beside `ANSWERED_BY`, `SHOWN_BY` and `BOTH`),
and in `stand_rank`:

| call of the journal | what it is | class | why |
|---|---|---|---|
| `storage` | the card says what it is: the card of the memory, or no card | a stand-in | the card of the tests, not a filesystem |
| `storage.write` | a write the card of the memory took | a stand-in | a write a filesystem took is genuine, and is never a line of the journal: only the card of the memory says its writes (`rust/model/src/storage.rs`) |
| `saved` | the content of a file, as the wallet answered it | recorded where the answers are recorded | the journal gives it the kind of that answer: `recorded` for the mnemonic of BIP-85 (the phrase of the test vector), `shaped`, read as a placeholder, for every other file |

The rule: no step of a story judges a line of the card, whatever the step expects of the
answer the host is given or of the panel. What judges it is what reads the card, named per
call in `port/ledger.json` (`elsewhere`), as for a value a story does not compare. And a
journal line of a kind that is not a stand-in's (`genuine`) is refused, where the tool of
`main` stopped on a `KeyError`. A reference to a test can now name a method of a class of a
file of Python's unittest (`def <test>(self`): the tests that read a card with the DOS tools
are of that kind.

The judges named in `port/ledger.json` are tests of #172, a branch that is not on `main`:

| call | judged by |
|---|---|
| `storage` | `rust/model/tests/storage.rs`: `without_a_card_the_legacy_refuses_as_it_does`, `the_card_is_asked_only_where_a_guard_reads_it`; `rust/board/tools/test_sdcard.py`: `test_without_a_card_the_saves_show_the_error_of_the_legacy` |
| `storage.write` | `rust/board/card/tests/card.rs`: `the_seam_on_fat12_fat16_and_fat32`, `a_write_cut_short_leaves_the_old_file_or_none_of_the_new_one`; `rust/board/tools/test_sdcard.py`: `test_every_save_writes_the_file_of_the_legacy` |
| `saved` | `rust/crypto/src/lib.rs`: `the_files_are_the_legacy_s`; `rust/board/tools/test_sdcard.py`: `test_every_save_writes_the_file_of_the_legacy` |

### What it judges differently, named

| what | before: the tool of `main` | after |
|---|---|---|
| the ledger of `main` | `port/obligations.json`, `docs/coordination/OBLIGATIONS.md` and the journal of the experiment | **the same bytes**: the three sha256 are equal before and after the tool of this tree records the journal again and writes the ledger (`ledger/prove-ledger.txt`, part 1) |
| a tree with the lines of the card (`main` with #172 merged) | refused: "the journal has a stand-in this tool does not read: `saved`, `storage`, `storage.write`" (exit 2): no ledger at all | a ledger, and `--check` passes (`with-storage-merged/before.txt`, `after.txt`) |
| 8 stories that save | not "a story whose pass rests on a stand-in" (they rested on the key fixture alone) | `STANDIN.crawl.019`, `STANDIN.edge.036`, `STANDIN.divergence.bip85_wif_title`, `STANDIN.divergence.bip85_xprv_title`, `STANDIN.ways_back.bip85_mnemonic_saved`, `STANDIN.ways_back.bip85_wif_saved`, `STANDIN.ways_back.bip85_xprv_saved`, `STANDIN.ways_back.bip85_entropy_saved`: each with its lines of the card and their judges |
| 4 stories that already rested on a stand-in (`crawl.013`, `crawl.020`, `edge.007`, `ways_back.mnemonic_saved`) | judged elsewhere for what they rested on | the same, and their lines of the card judged elsewhere by the tests above |
| the 3 prompts of #172 that no story reaches, and their 6 rows | (the tree was refused) | owed: `STATE.prompt.bip85_overwrite_sd`, `STATE.prompt.mnemonic_overwrite_sd`, `STATE.prompt.xpubs_overwrite_sd`, and `TRANS.prompt-*_overwrite_sd.click.Cancel` and `.Confirm` for each |
| a journal line of a kind that is not a stand-in's | `KeyError: 'genuine'` | refused: "the journal has a kind this tool does not read: genuine" |
| a method of a file of unittest as the judge of a value | refused: "no test function" | read, with its line |

The counts of the tree with #172 merged, before and after are the same tree read by the
two tools, so "before" is the ledger of `main` (which has no line of the card) and "after"
the ledger the tool writes there (`with-storage-merged/stories-before-after.txt`):

| | `main` | `main` with #172 and the change |
|---|---|---|
| stories that pass at tier A on a stand-in | 43 | 51 |
| of them blind (a placeholder no expectation of theirs can see) | 16 | 27 |
| judged by the story | 5 | 5 |
| judged elsewhere | 37 | 45 |
| judged nowhere | 0 | 0 |
| owed | 338 (333 open, 5 in course) | 355 (350 open, 5 in course): 17 added, 0 closed |

The 27 stories whose row differs also count 15 that have no line of the card: for them only
the line of the judge in `rust/crypto/src/lib.rs` moved (#172 added lines there).

### The proof

`prove-ledger.sh`, under a ceiling, in three parts (`ledger/prove-ledger.txt`):

1. on this tree: the tool of `main`, then the tool of this tree, each `--journal --check`
   (and `--write` for the second); the sha256 of the three files before and after; and the
   three files as the tree holds them: 0 differ;
2. the tests of the tool: 31 (30 before, and one for the lines of the card, on journals made
   for the test); the mutation check: 53 mutations, each killed by the tests (48 before, and
   5 for the lines of the card) (`ledger/mutation-check.txt`);
3. another tree, made by the script and never pushed, its branch deleted with it: `main`
   with `board/storage-seam` merged and the four files of the change on top. The tool of
   `main` refuses it; with the change `--journal`, `--write --accept-additions`, `--check`
   and `--journal --check` all end well, and the tests of the tool pass on that tree too.

`ledger/tool-of-main-on-what-it-does-not-read.txt`: the tool of `main` on a journal line of
the kind `genuine` (a crash) and on a method of unittest as a judge (a refusal).

### What it does not do

- `genuine`, as the kind of a story, says that the real wallet computed its answers at a
  tier. It says nothing of the card: no run on record says whether it had one, and on the
  simulator with the real wallet the write is the card of the memory's still. The page says so
  where a story rests on a line of the card.
- The journey of the card (`the_bytes_are_the_legacy_s`, `the_files_are_the_legacy_s_under_its_names`)
  judges those lines too, and is not cited: a check of a journey needs a record of a journey
  run in the tree, and that record is on #172.
- The runs of #172 with the real wallet and a card are not in `port/ledger.json`: their
  records are on #172.
- The judges are tests of #172. If #172 renames one, the tool refuses by name.
