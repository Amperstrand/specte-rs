# A test of the storage grew to 19.9 GB: a mutation left in a commit, and a loop whose end was the card's alone (#193)

Date: 2026-12-10 (lane `storage`, on the host ai-legion-small). The issue is #193; the fix is
on #172 at `c9ff38b`, and the logs here are of `e6d81e7` and of `5265257`.

## What happened

`cargo test --workspace` in `rust/` of the lane, at `e6d81e7`: the binary of the tests of the
storage of the model (`rust/model/tests/storage.rs`) grew to 19.9 GB of resident memory, ate
the 12 GB of swap and starved the host (a load of 57) until it was rebooted at the owner's
word. It had run for two hours when it was seen: `top-rss` in
`~/ai-legion-small-thrash-2026-12-10.txt` on the host names it
(`target/storage/debug/deps/storage-821ee185b3b3f15e --quiet`, 60.9 % of the memory).

## Why: two faults, and one of them was in a commit

1. **A mutation was committed unseen.** `e6d81e7` carried this line in `rust/model/src/saves.rs`:

   ```rust
   let _ = self.storage.write(&name, content.as_bytes());
   ```

   It is the mutant MU5 of `../mutate_model.sh` (the failure of the card shown as success). A
   run of that script was cut short by a restart of the host in its last mutant. The script of
   then put the file back at its end only: the line stayed in the tree, and the next commit
   took it. No test ran between the two. `a_card_that_fails_shows_no_success` fails on that
   line.
2. **The loop of a range ended on the card alone.** `card_write` writes the files of a range
   in the format of Cold Card until the card refuses one, as the legacy does
   (`export_multiple_accounts_xpubs`, src/apps/xpubs/xpubs.py:196-199). A card that refuses
   nothing refuses nothing. With the error of the card swallowed, the test
   `a_range_too_large_is_refused_by_the_card` (a range of fifty million accounts, against a
   card told to give up at its third file) wrote a file per account into the card of the
   memory.

## Evidence

`growth.sh <checkout> <label> 2G` builds the binary of the tests of the storage at a checkout,
keeps it under its label, and runs it alone under a ceiling of 2G with no swap. The binary
dies alone, and the host is not touched to get the evidence.

| | `at-e6d81e7.log` | `at-the-fix.log` |
|---|---|---|
| commit | `e6d81e7`, the head of #172 then | `5265257` |
| the write answers its error | no (`let _ = …`) | yes |
| an end of its own for the loop | none | `FILES_OF_ONE_SAVE` |
| `a_card_that_fails_shows_no_success` | FAILED | ok |
| `a_range_too_large_is_refused_by_the_card` | never ends | ok |
| the most the binary held | 2022 MiB, read every fifth of a second | 12 MiB |
| how it ended | killed at 10 s: `Memory cgroup out of memory: Killed process 25152 (storage-test-at) … anon-rss:2092712kB` | the ten tests pass in 0.77 s |

On the host that night the ceiling was 19.9 GB and the swap: the kernel had nothing to kill
before the swap was gone.

## What holds it

- **The write answers its error** (`c9ff38b`): the error of the card ends the save with the
  line of the legacy, and no success is shown.
- **The loop has an end of its own**, `FILES_OF_ONE_SAVE` (1024 files): past it a save ends
  with the line of a card that has no room. It is a bound of the port and not of the legacy,
  and the module says so.
- **A test holds both.** `a_range_too_large_is_refused_by_the_card`: a card that would have
  taken more (`Told::failing(2000, …)`) is stopped at 1024 files, and a card that refuses
  nothing ends there too. Where the bound is put out, the first part fails on its count before
  the second is reached, so no mutant of the bound makes the test grow.
- **The mutants** (`../mutation-model.txt`): MU5, the error swallowed, fails three tests of
  the storage; MU8, the end of a range put out, fails two, on their counts; MU9 and MU12 (a
  number cut to what fits) and MU13 (an entry too large to hold, read as zero) fail one
  each. None is killed by the ceiling. A run at `23227ab` had a test grow under MU8: a test
  then walked a range against a card that refuses nothing, which is the end of the model
  alone. No part of a test does that now (a card gives up at its 2000th file, or the range
  is four times the bound), and the script counts a test the ceiling kills as no evidence.

## The guards of the script of the mutants

`../mutate_model.sh` (thirteen mutants) mutates the tree it stands in, which is how the mutant of the night
stayed. Now: it runs only on files clean in git, and puts them back from git at a signal, at
the end, and in the trap on EXIT (a signal ends the run: a trap that put the files back and
went on to the next mutant would open the window of a commit again); every mutated line
carries the word `MUTATION`, and it refuses to start while one is in the tree; a mutant whose
anchor is not found exactly once, that does not compile, or under which a test grows and the
ceiling kills it, is said to be no evidence and counted, and the script exits 1 if there is
one (the first run of the script of that night passed over two such mutants in silence); it
exits well only if the files are as committed; every cargo call runs under a memory ceiling,
and without one the script refuses to run.

Every build and every test of the lane runs under a ceiling since: `../ceiling.sh` is what the
scripts source, and a script that cannot have one refuses (`../checks.sh`).

## The files

| file | what it holds |
|---|---|
| `../growth.sh` | the run: build, keep the binary apart, run under a ceiling, read the most it held from outside |
| `at-e6d81e7.log` | the binary at the head that carried the mutation: killed by the ceiling |
| `at-the-fix.log` | the binary at `5265257`: ten tests, 12 MiB |
| `../mutation-model.txt` | the mutants of the model, each with the tests that fail by name |
| `../host-checks.txt` | every check of the lane at its head, under a ceiling |
| `../ceiling.sh` | what the scripts source to run under a ceiling, or refuse |
