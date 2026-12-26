# The second generation of the visual differential testing: a day's spike (2026-12-26)

A report: it says what was true at its commits, and is not rewritten. The method, the classes
and the thresholds are in `docs/visual-parity.md` (section 9 is what this spike added).

**Question.** Can the review of what the legacy and the port draw be made cheaper in time, in
tokens and in attention, with a cache keyed by content, the elements of the two sides, causes held
against the known, a package to run again, a history, a bounded walk and a calibration, without a
judge, without a second inventory and without a threshold moved?

**Answer.** Yes, on every measure, with one qualification: the largest gain is not in time but in
what there is to read. A comparison read again costs 5 s instead of 10 minutes; the 187 clusters of
170 stories stand under 77 causes (54 roots), of which 10 are of priority 0 and name 538 screens;
and 515 screens that the pixels and the devices' accounts called a layout difference are
security-critical once the elements are kept. The qualification is that the walk of the states no
story exercises reaches a screen of the right kind, not the state: the captures do not say which
state of the spec a step is in. Everything was measured on a host shared with other sessions (load
average 12–26), so the times are of a loaded host and are given with their conditions.

Legacy oracle `fa39eb7f9787` against the port at `2bc0398f` (the loopback example rebuilt from
this branch; the renderer is that of `main`, `e072cd14`): the same 170 stories, on two executors,
in two runs, with the elements of every screen. The captures, the triplets and the atlas are not
committed (479 MB under `build/visual/`); this folder keeps what the numbers rest on.

## 1. What was built

| of the eight | what | where | what holds it |
|---|---|---|---|
| 1 incremental | a capture is taken again when its inputs changed (the driver, the story, the binary) and its run is not kept; the facts of a screen are cached under the digest of the content they were measured from | `capture.py`, `cache.py`, `compare.py` | 5 tests; the recapture of 222 story-runs with 458 kept; 1733 screens read again in 5 s |
| 2 the elements | what each implementation says it draws: the legacy's trace, the port's `!widgets`; paired by text, by the row of the spec, by kind and place; three rules keep it honest | `tree.py`, `compare.py` | 8 tests; 515 screens moved from layout to security-critical; the calibration's 6 cases of the port's defects |
| 3 the causes | a row not drawn, a row unreached, a value not put into a text, the letters of another size, a control not there or drawn twice, the legacy's own; with the spec's row, the port's function and the obligation to look at | `causes.py` | 2 tests (the PIN word is one cause, of priority 0, with its obligation); 187 clusters under 77 causes (54 roots); the calibration |
| 4 repro | a package per cause: the screen, the rule, where to look, and the steps of the story up to the screen; `--check` takes them again and says whether the cause still shows | `repro.py` | 1 test; 10 packages for the 10 causes of priority 0 (8.6 kB each); 3 taken again with `--check`, each persisting on its screen (4–17 s) |
| 5 history | an entry per comparison: the classes, the causes, the roots; the difference from the entry before | `history.py` | 1 test; `r1` against `t1`: 0 causes gone, 13 new, 64 persisting |
| 6 the walk | the transitions of the spec into the states no story exercises, taken as candidates, captured on both sides, compared | `explore.py` | the run of the 16 candidates (`exploration.json` here) |
| 7 calibration | 11 cases whose answer is known: 6 defects of the port, 2 the legacy's own, 2 harmless, 1 control | `calibrate.py`, `calibration.json` | 1 test; 11 of 11 on `t1`; 8 passed, 3 skipped on `r1`/`r2`, which keep no elements |
| 8 framebuffer | a capture encoded as the firmware sends a frame (`!fb`, run-length) and decoded by the harness of the board | `framebuffer.py` | 1 test (a frame comes back whole); 9 screens, 0 differ after the wire |

The mutations (12 screens changed on purpose) stay the proof that the tool sees a defect:
19 passed, 0 failed, 1 skipped in 95 s. The unit tests went from 37 to 57 (6 s).

## 2. Before and after

All of 2026-12-26. The figures of the first generation are of the morning and of `r1`/`r2`; those
of the second of the afternoon and of `t1`/`t2` unless said otherwise.

| measure | first generation | second generation | conditions |
|---|---|---|---|
| compare, from nothing | 568 s, 8 workers | 640 s, 6 workers (`--no-cache`: every screen computed) | the second with the elements of 1733 screens, under load 14–26 |
| compare, the first run with the cache on | — | 251 s: 771 computed, 962 read (`r1`/`r2`) | 1733 screens are 760 distinct comparisons: the same screen is met in many stories |
| compare, again | 568 s (nothing was kept) | 5.1 s: 1733 read, 0 computed | |
| atlas | ≈60 s | 53 s | under load 24 |
| capture, the first | 1914 s, 310 story-runs (6.2 s a story-run) | 2139 s, 340 story-runs (6.3 s a story-run) | the elements cost 2% of a capture |
| capture, the port's binary changed | 1914 s | 797 s: 222 story-runs, 458 kept | the legacy's 340 and the stories' files untouched |
| capture, nothing changed | 1914 s | 1.0 s for 340 kept runs; an unlocked run compares its inputs story by story (2.1 s for the first: the digests of the two binaries) | a story edited: that story, on both sides |
| clusters to read (P0+P2) | 74 | 71 of 187, under 77 causes (54 roots) | 70 to fix, 4 the legacy's own, 3 reported only |
| causes of priority 0 | 8 clusters, 32 screens | 10 causes, 538 screens, all the port's | below |
| repro packages | 0 | 10 | 8.6 kB of JSON and an image each |
| the proof it sees a defect | the mutations 19/0/1 | the mutations 19/0/1, and the calibration 11 of 11 | |
| the states of the spec a story reaches | 82 of 114 | 82 of 114; the walk reached the screens of 2 more | the walk is no proof of coverage (section 5) |

What the same captures say of the tool itself. On `r1`/`r2` (no elements in those captures) the
classes moved on 5 screens of 1733 and nowhere else (security 32 → 27, layout 1075 → 1080): the
policy texts of the wallet said another way, which are one finding now and decide nothing. On
`t1`/`t2`, with the elements:

| class | screens | |
|---|---|---|
| LAYOUT_DIFFERENCE | 1051 | the floor: the port's pixel font against the legacy's |
| SECURITY_CRITICAL_DIFFERENCE | 547 | PIN 373, mnemonic_new 111, wallet_address 31, alert 16, host_settings 7, derivation_input 5, transaction 2, prompt 2 |
| SEMANTIC_DIFFERENCE | 132 | |
| NONDETERMINISTIC_CAPTURE | 3 | progress screens of the simulator that move by themselves |

Against the 32 security-critical screens the first generation's tool names on the same stories
(`r1`/`r2`): the 515 more are the anti-phishing word of the PIN screen, the switch to 24 words,
the address under its code, none of them in what the port says it draws.

## 3. What the tool had wrong, and the screen that showed it

Each was found by looking at a triplet the tool had marked, which is what the triplets are for.

1. **The legacy's trace is not all that the legacy draws.** `xpub`: captions the legacy draws were
   "not drawn", and the port "drew them twice". Its simulator registers what its own code
   instantiates; a caption a button draws itself is not in the trace. Only a text the legacy
   draws and the port does not, and a control the port draws twice, decide a class.
2. **An element instantiated may be invisible.** The PIN screen's anti-phishing words before a digit
   is typed are in the legacy's trace and not on its screen. The legacy's image is looked at
   before a text is said to be drawn.
3. **The ink was looked for in the wrong image.** The image the measures are made of has the random
   content painted over; the words were erased there, and the 373 screens of the PIN were a layout
   difference in one run and security-critical in the next. The image as captured is looked at now.
4. **A role is where the spec puts a row, not what an element says.** `mnemonic_export`: the row
   `save_sd` fell on the legacy's 'Show as QR code', which was paired with the port's 'Save to SD
   card (plaintext)'; the legacy's own was left alone and the port was said not to draw it, on 8
   screens. The image showed both. The texts pair the elements first.
5. **A finding's code in the class was not the finding's code.** The PIN words decided
   `SECURITY_CRITICAL_DIFFERENCE` on 373 screens and their cluster was P3: the class said
   `tree_text_a`, the finding `text_only_on_a`, so the cluster could not see that it had decided.
6. **The elements were not in the digest of the tool.** A change to `tree.py` would have left the
   facts of the cache in place. They are in it.
7. **`--no-cache` wrote nothing**, so the run after it was not the cheap one. It reads nothing and
   writes what it computes.
8. **The policy texts of the wallet**, the same words with another punctuation, were a
   security-critical difference on 5 screens. They are one finding, `wording`, that decides nothing.
9. **A popup's elements are not those of the screen at rest.** The port's tree describes the screen
   under a popup. Nothing is said of the elements outside the stable phase.
10. **A calibration case stood on a defect that was the tool's own** (the 8 screens of 4). It is
    re-pointed at a real one, and said here so that the 11 of 11 is read with it.

## 4. The differences that are the port's, seen in the images

Each looked at in its triplet of `t1`; the causes name them (`p0-causes.json` here). For the owner
to decide; nothing was filed.

| screen | what the legacy shows and the port does not | the port's own account | screens |
|---|---|---|---|
| `pin` | the anti-phishing word under the digits | the row `words` is in `rows_not_drawn`; an obligation is open | 373 |
| `mnemonic_new` | `Use 24 words` beside its switch | the row `switch_label` is in `rows_not_drawn`; an obligation is open | 111 |
| `wallet_address` | the address under its code, in groups: the band under the code is the background alone on the port | the row `message` is unreached in the port's inventory, and no obligation tracks it | 30 |
| `wallet_address` | `Settings` above `Close`: the port draws `Close` above `Settings`, and both at two places | the rows `menubtn`, `close` unreached | 31 |
| `wallet_address` | `Receiving address 0` | a text the snapshot holds and the screen does not | 5 |
| `host_settings` | the hint under a setting | the row `control_hint` is in `rows_not_drawn`; an obligation is open | 7 |
| `derivation_input` | `Back`, and the `m/` before the path | `Back` not among the controls; `prefix` never drawn | 5 |
| `transaction` | the amount | the field is not the same on the two screens | 2 |
| `alert` | the key's name where the text has `{{name}}` | a value not put into the text | 2 |
| `prompt` | `Message: ____` | a text the legacy shows and the port does not | 2 |
| `menu` | the section `SD CARD` and its `NO FILES FOUND` when the card is empty | | 4 |

The legacy's own, recorded and not laid at the port's door: the `#ff9a00` markup of the PIN
subtitle (drawn as markup, not as a colour), `Firmware version unknown` in About (the simulator's
environment), a traceback on `legacy_failure`.

## 5. The walk of the states no story exercises

32 of the 114 states of the spec are reached by no story. The spec has 45 transitions into them.
A blind walk (40 candidates: every control no story clicks, in the order met) was refused by the
harness on 56 of 80 story-runs: `device rejected command … no transition for "click" in state …`,
because the control is not one the spec has a transition for from that state. A walk guided by the
spec (16 candidates: a story of the known steps up to the state, then the transition) was refused
on 20 of 32 story-runs for another reason: the story ended in a state of the same template and
another id (the menus). Of the 6 candidates that ran to their end, 2 reached the screen of a state no story reaches
(`blinding.key`: 'Standard SLIP-77 blinding key'; and the `error` alert, after 'Save to SD' with a
card present, where the spec expects an error and the screen says 'Saved!'); 4 screens were new
to the stories. 238 s to capture and compare.

**Verdict.** Kept as a candidate generator, not as a proof of coverage. It would reach the states
if the captures said, per step, which state of the spec they are in (the harness knows it), and if
a candidate were cut when the state it is in is not the one the transition names.

## 6. The framebuffer, without a board

The firmware can dump its panel over the console (`!fb`, run-length encoded, `protocol.rs`), and
the harness of the board can decode a frame (`serial_board.py`). 9 screens of `crawl.009`, encoded
from the port's captures and decoded by that harness: 0 differ. 23,160 bytes a screen on average
and 36,647 at most: 2.0 s at 115200 baud, 0.23 s at 1 Mbaud. The firmware has no way to inject a
touch (the panel's controller is the only source of input), so an executor of the board would
compare what a story makes the real device show, as frames, against the same story's captures.
`tools/visual.py framebuffer --run t1 --stories crawl.009` says it again.

## 7. The gate, and what is not done

The gate was run by the lane that built this, for the evidence (`tools/land.sh gate 565`, on the
union of the head and `main`, 18:14 CET, 6.5 minutes): PASS — cargo test 3002 of 3002, the board
host tests 359 of 360 (1 skipped), the three Robot suites 110 each, the tools tests 69 files (916
tests: 914 passed, 2 skipped). Two runs before it are told on the pull request: one without a
`.venv` in the worktree made for the gate (59 tools tests could not start), one that stopped
without a word at the board host tests. `docs/verification.md` says a lane does not run the gate
on its own work: whether this run counts is for the owner and the coordinator.

- A fix of the port's 10 causes: this session changed the tool only. The causes, their screens,
  the rows and the obligations are in `p0-causes.json`.
- The walk as a proof of coverage (section 5), and the executor of the board (section 6).

## 8. What to keep, what to drop

Keep: the cache of facts (5 s against 10 minutes), the captures kept by their inputs, the
elements (515 screens the pixels could not see), the causes (77 to read against 187 clusters),
the calibration (the one measure that says the tool is right, not only busy), the history, the
packages. Keep the walk as a generator of candidates, with the state id in the captures. The
framebuffer encoding is kept for the day a board is on the bench; it changes nothing today.

Dropped or deferred: clustering by the port's renderer functions (the port's tree names a widget
and a box, not the function that drew it: the causes name `widgets_of` and the panel for every
cause, which says nothing); and the selection of stories by what a change touched, beyond the
inputs of a capture, which was not attempted.

**The shortest prompt that gets this again:**

> Specte-RS visual parity, one session. Worktree from `main`. `tools/visual.py capture --all
> --repeat 2 --workers 6 --loopback <the loopback example>`; `compare --all --workers 6`;
> `causes --priority 0`; `calibrate`; `history`; `repro all --priority 0`; `scorecard`. Read
> `build/visual/causes.json` from the top: for each cause of priority 0 or 1 open one triplet
> under `build/visual/triplets/` and say, with a file and a line, whether it is a defect of the
> port, a divergence of the legacy, or a mistake of the tool; a cause that is the tool's is fixed
> in the tool and a case is added to `tools/visual/calibration.json`. Report the classes by kind,
> the causes by root, the screens to look at, the calibration, and what the tool got wrong.
> Never move a threshold, never accept a divergence, never change the judges.

## 9. Evidence

On `tools/visual-parity-gen2`: `8f202b10`, `2bc0398f`, `14de7d83`, `3f181e18`, `0282b0ec`,
`2b038337`, `e91a04fb`, `43f71ce9`, `374f7be3` (the tool) and the commits that carry this report.
The gate's record: `build/gate-565.union`, `gate.log` and `manifest-565.json` in the worktree made
for the gate (`/root/src/worktrees/specte-rs-gate-565/build/`, not committed), and the evidence
comment of pull request #565.

In this folder: `scorecards.json` (before and after), `p0-causes.json`, `calibration.json`,
`history.json` (`r1` and `t1`), `exploration.json`, `framebuffer.json`, `self-check.json`.

In a checkout that has the run, under `build/visual/` (not committed): `runs/*.full.json` and
`*.warm.json` (the timed runs), `results-*.jsonl`, `causes.json`, `repro/`, `triplets/`,
`atlas/`, `self-check.log`, `chain2.load` (the load average of the timed runs).
