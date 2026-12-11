# The kills that went through a stand-in: what a pass of the stories proves

2026-12-11. The lane `kills-standins` of the completion window: worktree `specte-rs-kills-standins`, branch
`research/kills-through-a-stand-in`, pull request #230. It takes up the finding that #179 left open. The tiers
and the classes of stand-in are those of `docs/coordination/OBLIGATIONS.md` (#155): tier A is the
characterization gate, recorded expectations against recorded answers; a stand-in there is `recorded`,
`placeholder`, `rule` or `shaped`. The replay of the 117 and the table by story for
the whole 92 were added by the coordinator `w16:p4N` on 2026-12-11: the section "The replay of the
117".

## The question

#179 wrote that 92 of the 117 mutants of `rust/model` that its story replay killed were killed through a stand-in
of the journal of `rust/model/tests/fallbacks.json`. Which 92, in which stories, through which stand-ins? And what
does the pass of a story prove, where the stand-ins are the witness of the kill?

## The method

- **The committed record, read twice.** The two JSONs of #179, `docs/research/exp/e/2026-12-10-mutants-under-every-test.json`
  (the first run) and `...-after.json` (the second), with `tools/research/mutate_model.py standins` as this lane
  leaves the tool. The tool of #179 kept one integer.
- **The 117, named.** A plain copy of the tree of the record (`git archive 5b0e012`), `enumerate` on it (452
  mutants), then `standins --mutants ... --unnamed`: everything enumerated, less every row the record keeps and
  its unviable. The copy has the `model_sha256` of the record (`ebdbfb91...`), which is the proof that it is the
  tree of the record: its commit is `unknown` to the tool, since the copy is no checkout.
- **One real mutant, replayed on that copy.** Under `heavy`, one worker, `-j 4`, with the tool of this lane:
  `lib.rs:1281:28:eq_to_ne`. It was the one run the lane was allowed. Two `run` calls were made on it: the first
  showed a defect of the first version of the change (under Limits), the second is the record.
- Nothing under `spec/`, `tests/` or `rust/model/` was changed, no file that judges work, and `tools/gate.sh`
  was not run.

## The result

**1. The record keeps the count alone.** Of 452 mutants enumerated, 331 are alive under the stories and 4 are
unviable: 117 are killed (97 under the gate stories, 18 under other stories, 2 naming no story). The second run
counts 92 kills through a stand-in, the first 12. Neither JSON keeps one row of a kill through a stand-in, and the
scratch of the runs is gone. Which 92, which stories and which stand-ins, is not in the record. The 117 are named
in `2026-12-11-kills-through-a-stand-in/killed-under-the-stories.json`: 115 in `lib.rs` and 2 in `crypto.rs`; by
function `act` 10, `find_transition` 10, `match_templated` 9, `enter` 8, `key_taken` 8, `cmp` 7, `wallet_before` 7,
`confirmation_given` 6, `host_begin` 6, and 46 more in 24 functions.

**2. One of the 92, named and read.** `lib.rs:1281:28:eq_to_ne`, in `wallet_before`: `==` becomes `!=` in
`if t.to.as_deref() == Some("mnemonic.new") {`. The stories kill it, and the stand-in alone kills it:

- no step of any of the 132 stories differs on the mutant;
- 40 stories pass through one `recorded generate` more than the journal keeps, and no story through one fewer;
- 33 of the 40 are stories on which the unmutated model asks nothing of the wallet: `crawl.005`, `crawl.012`,
  `crawl.030`, `crawl.031`, `crawl.033` to `crawl.039`, `edge.001`, `edge.002`, `edge.009` to `edge.020`,
  `edge.031` to `edge.033`, `home.menus_exact`, `onboarding.pin_mismatch`, `pin.wrong_until_wipe`,
  `wipe.cancel_no_key`, `wipe.confirm`;
- 7 keep one or two and passed through one more: `host.addwallet`, `host.addwallet_foreign`, `host.sign_cancel`,
  `wipe.cancel` (2 where the journal keeps 1); `host.sign_confirm`, `host.signmessage`, `onboarding.recover`
  (3 where it keeps 2);
- all 40 are gate stories.

The tool wrote the table: `2026-12-11-kills-through-a-stand-in/one-mutant.md`, from `one-mutant.json`.

**3. The journal of the unmutated model, on the tree of the record.** The control of the replay printed it, and
the record keeps it now: 99 of the 132 stories pass through a stand-in; 151 stand-ins distinct per story. By
kind: `recorded` 133, `placeholder` 14, `rule` 3, `shaped` 1. By call: `generate` 92, `answer` 37,
`wallet_address` 13, `check_wallet` 2, `review` 2, and one each of `phrase`, `mnemonic_is_valid`,
`show_message`, `sign_message`, `sign`.

**4. What a replay costs on this host, by the measure of one mutant.** 3.7 s for the first build in a new
scratch (under `heavy`, with sccache), 0.4 s for the build of the mutant, 1.6 s for the replay of the 132
stories, 10 s for the whole `run` with its two controls. The 117 killed would take about four minutes on one
worker by that measure, and one to two on four.

## What this says

- **The score of the stories under the stories.** 117 of the 448 viable mutants are killed: 26.1 %. 92 of them
  name a stand-in: 20.5 %. By an expectation alone, at most 25 can be killed: 5.6 %. Whether an expectation
  failed on any of the 92 as well, the record does not say: the score of the expectations alone lies between
  5.6 % and 26.1 %, and only a replay of the 117 closes the bracket.
- **The one that was sampled was killed by the journal alone.** No expectation of 132 stories sees the mutant of
  `lib.rs:1281`. What sees it is the counter of stand-ins per story. On it, the pass of a story proves: its
  recorded expectations hold, and it passes through no more stand-ins than the journal keeps. The second half
  is the busier witness on this tree, by the count of #179: 92 of the 117.
- **In the words of the ledger.** These stories pass at tier A. A pass at tier A on a `placeholder` says
  nothing of the value the placeholder answers, which is the ledger's "through a placeholder no expectation of
  theirs can see" (28 stories on `main`). The journal adds one thing to such a pass, and one only: the count of
  stand-ins the story went through did not grow.
- **What is the owner's.** Which stories get a real implementation first. The tool can give the order once the
  117 are replayed; this lane gives one real row and the bracket.

## Limits

- **One mutant was replayed, not 92.** That it was killed by the stand-in alone says nothing of the other 91:
  the lane chose `lib.rs:1281` by reading, before it ran.
  Closed by the coordinator the same day: the section "The replay of the 117".
- **The journal counts; it does not identify.** The assertion of `stories.rs` compares, per story, a number of
  stand-ins distinct. A mutant that swaps two stand-ins of one story and keeps the count passes the assertion.
  The rows the tool keeps now hold the lines, so a replay shows such a swap; the verdict of the test does not.
- **The first version of the change filed a kill `no-end`.** It ran every story run with `--nocapture`, to read
  the journal. The harness of rustc 1.100.1 prints under `--nocapture` what the test wrote right after the line
  that names the test, on the same line, and the verdict on a line of its own: the line of verdict that the tool
  reads is not there, and a kill of 40 stories was filed `no-end`. The fixtures had imitated the format of a
  captured run. Since `43d37c4` the unmutated model alone runs with `--nocapture`, a mutant runs as on
  `main`, and a verdict on a line of its own is read.
- **The committed JSONs of #179 are as they were.** They were not rewritten: without the scratch, a JSON written
  by hand would be a record nobody measured.

## The replay of the 117 (the coordinator `w16:p4N`, 2026-12-11T13:43:47Z to 13:46:01Z)

The lane stopped at one mutant and left the replay of the whole list to the coordinator's
word. It was given on #50 and the replay ran the same day: the same plain copy of `5b0e012`,
the tool as #230 left it, `run --jobs 2 --build-jobs 4` under `heavy`, two minutes and
fourteen seconds. Three files beside this note, all written by the tool from that one run:
`replay-117.json` (the record), `replay-117.md` (the table by story), `replay-117-report.md`
(the report); `replay-117-run.log` is what the run printed.

1. **The classes are those of the record.** 117 mutants judged: killed-gate 97,
   killed-other 18, no-story 2; no timeout, no run without an end, no alive, no build
   timeout, nothing unviable. The unmutated model was judged alive before the first mutant
   and after the last one, by both workers (`replay-117-run.log`).
2. **92 of the 117 went through a stand-in:** 81 of the 97 gate kills and 11 of the 18
   other kills. The count of the second run of #179, now with one row per kill.
3. **The bracket of "What this says" is closed.** 80 of the 92 are seen by an expectation
   too (a step of a story went otherwise); 12 are seen by the stand-in alone. By an
   expectation alone, 25 + 80 = 105 of the 448 viable mutants are killed: 23.4 % (the
   bracket ran from 5.6 % to 26.1 %). The counter of stand-ins is the only witness of 12:
   2.7 % of the 448, 10.3 % of the 117.
4. **The 12** are in four functions: `act` 4, `wallet_before` 3, `phrase_for` 3,
   `words_leave_with_their_screens` 2. Two name one story; the others name from 11 to 132
   stories: `lib.rs:1111:28:eq_to_ne` (`act`) is witnessed by the counter of every one of the
   132 stories, and no expectation of any of them sees it.
5. **Which stories get a real implementation first is the owner's** (#179, with a
   RECOMMENDED DEFAULT). What the table gives for that order: every one of the 132 stories
   is the only witness of at least one of the 12, and twelve stories are the only witness of
   8 of them (`crawl.001`, `crawl.008`, `crawl.009`, `crawl.013`, `crawl.014`, `crawl.015`,
   `divergence.wallet_address_after_info`, `edge.003`, `edge.004`, `edge.005`,
   `wallets.browse_default`, `wallets.rename`). Separately, six stories are named alone by
   kills (`host.sign_confirm` 9, `wallet_type.legacy_custom_derivation` 7,
   `wallets.rename` 3, `host.getrandom` 2, `edge.048` 2, `settings.change_pin` 1); of
   those 24 kills, 22 are seen by an expectation too.

## How to reproduce

```
git archive 5b0e012 rust spec tools/research/mutate_model.py | tar -x -C /tmp/opencode/kills/base
cp tools/research/mutate_model.py /tmp/opencode/kills/base/tools/research/     # the tool as it is on #230
cd /tmp/opencode/kills/base
python3 tools/research/mutate_model.py enumerate --files lib.rs crypto.rs --out /tmp/opencode/kills/mutants-5b0e012.json
python3 tools/research/mutate_model.py standins --record <checkout>/docs/research/exp/e/2026-12-10-mutants-under-every-test-after.json \
    <checkout>/docs/research/exp/e/2026-12-10-mutants-under-every-test.json --mutants /tmp/opencode/kills/mutants-5b0e012.json
python3 tools/research/mutate_model.py standins --record .../2026-12-10-mutants-under-every-test-after.json \
    --mutants /tmp/opencode/kills/mutants-5b0e012.json --unnamed /tmp/opencode/kills/killed.json
heavy python3 tools/research/mutate_model.py run --scratch /tmp/opencode/kills/S --mutants <one row of the list> --jobs 1 --build-jobs 4
python3 tools/research/mutate_model.py report --scratch /tmp/opencode/kills/S --mutants <the same list> --json /tmp/opencode/kills/one.json
python3 tools/research/mutate_model.py standins --record /tmp/opencode/kills/one.json --out /tmp/opencode/kills/one.md
```

`enumerate --out` takes a path outside the repository; the tool refuses to write inside it. The next step is the
replay of the whole `killed-under-the-stories.json` with the same `run`, which takes the word of the coordinator
for the host: entry IMP-048 of `docs/research/experiment-backlog.json`.
