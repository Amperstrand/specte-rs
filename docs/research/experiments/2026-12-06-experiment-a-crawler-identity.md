# Experiment A: what a screen is to the crawler, measured on five identities

2026-12-06, 14:04 to 14:51 UTC, the second improvement session (OpenCode). Backlog entry
`IMP-003`. Status: measured. Nothing in the firmware, the tools or the rules was changed; the
patch is a proposal in `2026-12-06-process-improvement/crawler-identity.patch`.

Baseline: `main` at `3009a11` for every arm (five copies made with `git archive`, one patched
file, verified identical in the five copies). The crawler file did not change up to `76d2683`,
and the patch applies to the working tree at `76d2683` (`git apply --check`).

## Question

The crawler identifies a screen by what it looks like: class, popup flag, title, buttons
(`sid_of`). A screen that carries a mode the firmware keeps off-screen is one state for the
crawler and several for the firmware. Does a richer identity produce a better work list: more
divergences that are real, fewer stories that are wrong?

## Method

Five identities, selected by the environment variable `CRAWL_IDENTITY`:

| identity | a screen is one state per ... |
|---|---|
| `visual` | class, popup flag, masked title and buttons (what the crawler does today; the control) |
| `content` | the same, plus labels, note and message (volatile text masked) |
| `semantic` | `content`, plus the network the screen is shown on |
| `history` | `content`, plus the action that led to the screen |
| `full` | `history`, plus the network |

Every arm crawled the legacy simulator with the same budget: 80 sessions, at most 1500 s, depth
40. The control is valid: it reproduced the recording of 5 December exactly: the same 173 edges
and the same 68 states, compared as sets.

Work list of an arm: `recorded_stories(ctx, 40, 60)`, the candidates and the filter the
supervisor's reconcile uses (`crawl_legacy.py stories --max 40`): a story is on the work list
when the spec model cannot replay it.

Firmware verdict of a story (`2026-12-06-process-improvement/replay_stories.py`): the story is
replayed on a fresh legacy simulator; it replays when every expectation of every step holds.
Replayed on the firmware in every arm: every story on the work list, every story that is
spliced under the semantic identity, and 15 sampled stories the spec model replays. The
replayer computes each story's spec result itself (the spec model, in process).

## Result

| arm | edges | states | time | stale paths | candidates | replay in the spec model | on the work list | of which replay on the firmware |
|---|---|---|---|---|---|---|---|---|
| `visual` (control) | 173 | 68 | 672 s | 0 | 99 | 97 | 2 | 0 |
| `content` | 180 | 78 | 658 s | 2 | 100 | 98 | 2 | 0 |
| `semantic` | 224 | 112 | 688 s | 2 | 100 | 98 | 2 | 0 |
| `history` | 304 | 142 | 776 s | 2 | 100 | 96 | 4 | 4 |
| `full` | 345 | 178 | 815 s | 2 | 100 | 94 | 6 | 6 |

Stories replayed on the firmware: 31, 25, 17, 20 and 21; 108 of 114 replay. The six that do
not replay are the work-list stories of the first three arms: all six are the same path,
`Select a format`.
## Findings

1. **The work list of the control contains no real divergence.** `crawl.010` and `edge.038`
   fail on the firmware at the same step: after `Master public keys`, `Export all keys for
   this account`, `Cold Card (json)` the device shows the alert `Saved!`, not `Success!`.
   The spec model is right and the stories are wrong.

   The production loop spent two units on this path. `divergence:crawl.010` landed green
   (`6a4a8f8`, 09:05 UTC) and `divergence:edge.038` landed green (`c525e7b`, 11:06 UTC);
   both changed the keys flow of the spec, the second also the port map. Together they used
   51 minutes of agent time (34.5 and 16.5, in the ledger). At `76d2683` both stories are on
   the work list again with the same errors (`step 6: title: expected 'Success!', device shows
   'Saved!'`), and neither is in a suite. No change to the spec makes this story pass, because
   the story joins two visits that the firmware keeps apart.

2. **Why the stories are wrong: a splice.** The path joins two visits to the menu
   `Select a format` that are the same screen and not the same state. The first was reached
   by `Export all keys for this account` (session 25), the second by `Export multiple
   accounts` (session 26). The export mode is carried off-screen; only the action that led
   to the menu tells the two apart.

3. **Content and network do not see the mode; the incoming action does.** The splice is in the
   work list of the `visual`, `content` and `semantic` arms (two stories each) and in neither
   history arm. In the control's own graph, 22 of the 68 screens are reached by two or more
   different actions (10 by two, 5 by three, 4 by four, one each by six, seven and eight): 118
   pairs of screen and incoming action for 68 screens.

4. **The history arms found six divergences the firmware confirms** (they replay on the
   firmware and fail in the spec model). Four in `history`, the same four and two more in
   `full`; none is among the control's 99 candidates.

   | path (after `Generate new key`, `Done`) | the firmware shows | the spec model shows |
   |---|---|---|
   | `Deterministic derivation (BIP-85)`, `Raw entropy (16-64 bytes)`, index, `OK`, bytes, `OK` | `alert` `Application error` | `qr_with_sd`, title `{{Derived private key\|Derived master private key\|Derived N-byte entropy}}` |
   | `...`, `WIF key (single private key)`, index, `OK`, `Save to SD card` | title `Derived private key` | the same template text, unresolved |
   | `...`, `Master private key (xprv)`, index, `OK`, `Save to SD card` | title `Derived master private key` | the same template text, unresolved |
   | `Settings`, `Flash & SD card storage`, `Delete key`, `Cancel` | menu `What do you want to do?` | alert `Success!` |
   | `full` only: `Settings`, `Switch network (Regtest)`, `Bitcoin Mainnet`, `Device settings`, `Communication`, `USB communication`, `Confirm`, `OK` | no transition for `OK` in `alert.settings_confirm_error` | `OK` leaves the alert |
   | `full` only: the same switch to mainnet, `Back`, `Wallets`, `Default`, next, `Settings`, `Show detailed information` | note `Receiving address #0` | note `Receiving address #1` |

   None of the six is a defect of the legacy. On every path the firmware does the sensible
   thing and the spec is wrong or incomplete: it stores an unresolved template as the title
   of `bip85.result`, does not check the number of bytes, answers `Cancel` on `Delete key`
   with `Success!`, has no way out of `alert.settings_confirm_error` while a key is loaded,
   and keeps the address index after `Show detailed information`.

   Correction of 21:16 UTC: the first version of this table had its two column headers swapped
   and concluded that the legacy was at fault on two paths and that the owner had to decide
   between mirroring and fixing. That was wrong. The replay errors of the spec model read
   `expected X, device shows Y`, where X is the story's expectation, which the firmware
   matched, and Y is what the spec model showed. Nothing had been written to the spec when
   this was found.

5. **Cost of the history identity, same budget:** 15 per cent more time (776 s against 672 s),
   1.76 times the edges, 2.1 times the states. For `full`: 21 per cent more time, twice the
   edges, 2.6 times the states.

6. **The trade is breadth, not only depth.** In the same 80 sessions the `history` arm reaches
   six screens the control never reached (`Select a file`, `Number of bytes to generate`,
   `Derived private key`, `Derived master private key`, `Derived 24-word mnemonic`,
   `Application error`) and misses four of the control's 62 visually distinct screens (two
   `What do you want to do?` menus, `Derived 12-word mnemonic`, `Delete wallet?`). Which
   screens are reached is a side effect of the different path selection; a longer budget would
   let the control reach the six too.

7. **The semantic split adds no oracle validity in this sample.** All 24 stories spliced
   under the semantic identity (14 of the control, 8 of `content`, 2 of `history`) replay on
   the firmware: on those paths the network did not change the behaviour.

8. **An error of this session, corrected.** A first pass labelled the content and semantic
   arms as holding firmware-confirmed divergences. It was wrong: `stories` defaults to
   `--max 60` and the reconcile uses `--max 40`, so the ids of the work lists did not line up
   with the candidates. The replayer now replays every story through the spec model itself;
   the table above is from that run. Numbers from the first pass are withdrawn.

9. **A limit of the content-based identities: the mask is incomplete.** Every arm but the
   control had two stale paths. Three arms had the same one twice: the wallet address screen,
   whose text depends on the key generated in the session, so it is one state per session
   until its text is masked by screen. Each history arm had it once and, once more, a session
   in which an SD-card file listing failed with `Host error`: of the simulator, not of the
   identity.

## Two findings outside the question

- **The phrase the crawler types is not a valid mnemonic.** `PHRASE` in `crawl_legacy.py` is
  `abandon` nine times, `about`, `abandon`, `about`: its BIP-39 checksum is wrong (checked
  against the word list of the `bip39` crate and SHA-256). On the firmware the device stays on
  the recovery screen, and `Done` leads to the alert `Keystore error`; the crawler never went
  past a typed phrase. With a valid phrase, `Done` leads to the main menu. The
  recorded story that types the phrase (`edge.009`) pins a rejected phrase without saying so.
  The spec model sets `recover_valid` to true on every `mnemonic` action, so it cannot tell
  the two apart either; the spec says `Done is enabled only for a valid checksum`.
- **A screen the spec does not describe.** On `Number of bytes to generate`, the digit `1`
  and `OK` lead to the alert `Application error`, `Only 16-64 bytes can be generated with
  BIP-85`, and `OK` returns to the main menu (session 38 of both history arms). The spec has
  one transition out of `numeric.bip85_bytes`, unconditional, to the result screen. Observed in
  the recording; not replayed as a story.

## Proposal (IMP-003)

Make `history` the identity of the crawler: `CRAWL_IDENTITY` defaults to `history`, and the
recording is crawled again. Before that: mask the text of screens that depends on the key, by
screen, the way the harness masks traces; replace `PHRASE` by a valid mnemonic; decide what
the recording's older keys mean for the stored stories (they are regenerated by
`crawl_legacy.py stories`, never edited).

Expected, from this run: the work list contains real divergences only (4 against 0 of 2), at
15 per cent more time per crawl. Not expected: more stories replaying in the spec model (96
against 97, within the cap of 100 candidates).

## Reproduction

```
R=/root/rewrite/specte-rs                  # the checkout; its interpreter is used read-only
PY=$R/.venv/bin/python
A=$R/docs/research/experiments/2026-12-06-process-improvement
S=$(mktemp -d /tmp/opencode/specte-exp-a.XXXXXX)   # a scratch copy, never a lane's checkout
mkdir $S/a-history && git -C $R archive 3009a11 | tar -x -C $S/a-history
patch -d $S/a-history -p1 < $A/crawler-identity.patch
cd $S/a-history
CRAWL_IDENTITY=history tools/netns-exec $PY -B tools/crawl_legacy.py crawl --sessions 80 --seconds 1500
tools/netns-exec $PY -B $A/replay_stories.py $S/a-history out.json 15
```

The patch is relative to the repository: apply it in a scratch copy, never in a checkout that
another lane uses. The crawler writes below its own tree (`build/crawl/legacy_sim`), never to
the shared recording.

## Evidence

- `2026-12-06-process-improvement/experiment-a-table.txt`: the table, with the path and the
  spec error of every story on a work list.
- `2026-12-06-process-improvement/crawler-identity.patch`: 183 lines, one file.
- `2026-12-06-process-improvement/replay_stories.py`: the firmware verdict.
- `2026-12-06-process-improvement/confirmed-divergence-stories.json`: the ten stories that
  fail in the spec model and replay on the firmware (six paths), with their steps in the
  format of `spec/stories/*.json`, the errors of the spec model and the verdict. The input
  of IMP-020; without it the six paths could be had again only by a new crawl.
- `2026-12-06-process-improvement/export_divergences.py`: makes that file from a recording
  and its replay results.
- `2026-12-06-process-improvement/experiment-a-replay-{visual,content,semantic,history,full}.json`:
  the verdict of every story replayed in an arm (spec model, firmware, splice marks); the
  table above is the sum of these five files.
- The recordings of the five arms were under `/tmp/opencode/specte-imp2` and are not kept
  (generated output, 0.6 to 1.5 MB each). To have them again: the reproduction above, one
  crawl per identity.
