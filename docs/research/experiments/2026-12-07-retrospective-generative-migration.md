# Learning from the generative-migration session

Written 2026-12-07 by the research session that ran the six experiments of 2026-12-06 and
landed their patches. Question: what does that session teach about making the work better and
repeatable? Method: the session's own records read against what was measured afterwards, the
reports, the logs with their timestamps and the git reflog. "Verified" means seen in a file or
a log today. Everything here is on `main` (the commits are named where it matters) or on the
branch named with it.

## 1. The session in time

| when (UTC) | what | time |
|---|---|---|
| 12-06 19:27 | start of the session | |
| night | six experiments (E1 to E6), the report, the proposed backlog entries | |
| 12-07 07:25 to 08:17 | first landing run: the patches applied on `d40c9ca`, measured, merged into the local `main` (`6661081`) | 52 min |
| 08:17 to about 08:45 | the same change measured again on the merged tree: the tier regenerated, replayed on the firmware, the nightly suite on three executors | 28 min |
| 09:22 to 09:55 | second landing run: `origin/main` had moved by nine commits; the change re-based onto `219f7b5` and measured a third time, then pushed | 33 min |
| 09:56 to 10:05 | the tools committed (`352ce53`), after eight of seventeen known-answer tests were restated for the new tables | 9 min |
| 10:05 to 10:36 | one command for the whole verification ladder; whole snapshots of the two models compared for the first time | 31 min |
| 10:36 to 10:58 | four proposals for files that judge work, each one commit on an infrastructure branch, measured once each and once together | 22 min |
| 11:11 to 11:38 | E7, whole button lists in the generated stories: two more seeded defects die between the models; on the firmware, 42 differences beyond the keyboards | 27 min |
| 11:38 to 11:54 | the ladder reports every measure (coverage, mutants); one run holds them all; `main` moved a third time, rebased | 16 min |
| 11:54 to 12:26 | the tracer of the firmware simulator read against the firmware's source: 32 of E7's 42 were the tracer's; two commits, pull request #14. #13 merged at 12:07 by the owner's review lane; the tracer's measurement, one minute old, stopped and repeated on the rebased tip | 32 min |
| 13:32 to 13:57 | the owner's word on pull request #14 (review and merge): a third commit from the review; gate, nightly tier and ladder in a worktree of its own, with a build directory of its own; merged as `0b71305` | 1 min |
| 14:04 to 14:18 | E8, the eleven button checks: one decision is clean (the four text-input rows); the gate refuses the second three times, because the Rust view model fills the boxes in the order of the row | 14 min |
| 14:18 to 14:50 | the clean commit measured (gate, nightly tier, ladder, the firmware's lists); E8 written; pull request #17 | 32 min |
| 12-07 14:47 to 14:49 | the PIN row again: a rule of the view model that needs no new data, the boxes filled as they stand; the row, the compiled spec and the test in one commit `3a4c578` | 2 min |
| 12-07 14:49 to 15:12 | that commit measured on `780ec59`: gate PASS, nightly 59 of 59, the ladder clean, 335 of 339 button checks equal without the keys | 23 min |
| 12-07 15:12 to 12-08 02:43 | the session waited; eight commits of other lanes landed on `main` (the board port, the wallet crates, the model built without std and with the wallet as a trait), 659 of their lines in the file the commit edits | 11 h 31 min |
| 12-08 02:43 to 02:46 | progress and the other lanes checked; the commit rebased onto `9b4e8ad` without conflict; one comment put back with its code: `9419828` | 3 min |
| 12-08 02:46 to 03:26 | measured again in a worktree with a build directory of its own; the Rust step red; the baseline on `main` alone, the same; two defects of the ladder found and one fixed; pull request #26 | 40 min |
| 12-08 03:26 to 04:54 | the session waited; the model lane's `59ac529` (04:48 UTC) restored the sign review's title; the owner's word on pull request #26 | 1 h 28 min |
| 12-08 04:54 to 05:18 | the commit reviewed (which screens the rule reaches) and measured on the merge with `main` `59ac529`: gate PASS, nightly 59 of 59, 0 expectations differ, 52 snapshot fields (`main`'s own) | 24 min |
| 12-08 05:18 to 14:13 | the session waited; the mission window opened at 11:10 UTC and its coordinator gated #26 at 12:50 UTC without merging it | 8 h 55 min |
| 12-08 14:13 to 14:20 | the runbook read; the gate on the merge with `main` as it stood; the evidence on the pull request; `main` moved by one document under the merge and the guard stopped the first attempt; merged as `c41e4ac` | 7 min |
| 12-08 14:20 to 14:26 | the records of #26 written and lesson 2.13 added; the records as pull request #32 | 6 min |
| 12-08 14:26 to 14:32 | #32 reviewed and merged by the procedure (`e7e8b5d`), on the owner's word | 6 min |
| 12-08 14:32 to 14:42 | the parity's blind spot closed: a frame while a host request is open, on both sides; measured on the tier (66 frames, 0 differ); shown to bite | 10 min |
| 12-08 14:42 to 15:20 | the whole ladder with the change: the first run had whole button lists and the simulator steps on, so the firmware stopped every story at the keys of its PIN screen (the README says so); run again on the subset tier; meanwhile gen.029's cause measured by hand in the model | 38 min |
| 12-08 15:20 to 15:33 | pull request #33 opened with the gate's evidence on it; on the owner's word (15:33 UTC) merged as `0745db1` | 13 min |
| 12-08 15:33 to 15:45 | the plan reviewed; the board found possible as a test: the seat free, the image on the board, the tool proven on it by the mission window | 12 min |
| 12-08 15:45 to 16:19 | the generated tier on the board (E10): 17 min of the seat lost before the run was watched (lesson 2.16), then 15 min of run; 375 steps judged by the device, 22 stories pass, 0 fail | 34 min |
| 12-08 16:19 to 16:25 | a false line on the seats board and three lines sent to a seat that was no longer this lane's (lesson 2.15); both told where the next lane reads | 6 min |
| 14:43 to 14:44 | the owner's word on pull request #17 ("go. merge and continue"): merged as `780ec59`; `main` had moved by documents only since the measurement | 1 min |
| 12:26 to 12:40 | the comparison tool read as an instrument too (it compared with a different rule on the two sides); one rule, the counts taken again, everything pushed (`f67306e`) | 14 min |
| 12-08 16:44 to 16:48 | pull request #30 reviewed and merged on the owner's word (`c720e41`); its ladder on the merged tree: 0 of 2,481 steps differ | 4 min |
| 12-08 19:07 to 19:34 | pull request #40 gated and measured with the whole ladder; its 30 differing steps traced to the generator and the spec model, not to the request (lesson 2.25); merged (`fc23409`) | 27 min |
| 12-08 19:10 to 19:54 | the board tool given the request of the host and its text step fixed, both reproduced on the loopback of the device crate (E11; lesson 2.23); the 36 stories judged on it: 24 pass, 5 fail, none unjudged | 44 min |
| 12-08 19:54 to 20:14 | the generator's requests corrected and the tier regenerated with the whole ladder on it (lesson 2.25); the seat asked for once and refused while the mission lane's series held it (nothing sent); asked for again when their loops had ended | 20 min |
| 12-08 20:14 to 20:35 | the board run (E11): 36 stories, 398 steps judged by the device, 24 pass, 5 fail, none unjudged; watched from its first second; the seat given back after 21 min | 21 min |
| 12-08 20:35 to 20:51 | #43 merged (`295e436`); #42 and #41 gated as evidence, none merged (each asks the owner's word); the records #44 merged (`8a8cc5e`) | 16 min |
| 12-08 20:55 to 21:11 | on the owner's word for the order #31, #42, #41: #31 gated, its board crate, format, lint and the loopback by hand; the guard finding `main` moved by two documents under the gate (lesson 2.26); gated again and merged (`9bd08b0`) | 16 min |
| 12-08 21:11 to 21:18 | #42's lane asked to put `main` under its branch and to say when its head is final; the profile of the board brought as a proposal measured on four builds (#45) and gated; a tool's failure inside a script, caught by a read-back (lesson 2.27) | 7 min |
| 12-08 21:18 to 21:48 | #42: its lane asked to put `main` under its head and to say when it is final; gated on that head (`e49e8c7`, re-based; its cold ladder, the lines of `main`) and merged (`2b3ed1c`) | 30 min |
| 12-08 21:48 to 22:06 | #41: one conflict in the model's file, resolved by its lane; gated (`da90a02`) and merged (`dad0090`): the order of the owner's word complete | 18 min |
| 12-08 22:10 to 22:20 | the keypad of the derivation screen seen through the loopback's framebuffer (`tools/fb.py --loopback`): drawn as the theme says, the keys act; the label `m/` of the legacy's screen missing from both models (GEN-032; lesson 2.28) | 10 min |
| 12-09 11:49 to 11:53 | the derivation screen read on the board's own panel through its console (`!fb`): the keypad of #41 drawn, the keys of #42 acting, the three pictures the same files as the loopback's; the seat released, the board as found | 5 min |
| 12-09 12:04 to 12:17 | GEN-030 (#71): two ladders side by side (`main` and the branch: 15 differing steps, then 0), the change committed (`86aec58`), its full ladder started detached; the session killed by the host's lack of memory | 13 min |
| 12-09 13:44 | the full ladder ended by itself: 0 differing steps; the build of the simulator lost to the same lack of memory | 87 min, unattended |
| 12-09 16:53 to 17:31 | resumed from a handoff: `main` had moved twice (gated on `a00e14e`, then on `da0e19c`); #88 and #89 filed; #91 opened, gated and merged (`549e920`); the second half of GEN-030 found open (lessons 2.29 to 2.31) | 38 min |
| 12-09 18:08 to 18:40 | #92 claimed: the frame the spec model kept under a request that opens no screen; three known answers, one line, the instrument corrected, a ladder and a gate; #99 opened and merged (`33ae3ed`) (lessons 2.34, 2.35) | 32 min |
| 12-09 18:41 to 18:59 | GEN-030's second half, with two smaller lines of #88: a host's `set_mnemonic` refused by both models, the Rust model's naming read by the first 40 bytes; a formatter run undone before anything was committed, a failing test found to be its stand-in's; #106 opened and merged (`2d6ace0`); the success criteria of GEN-030 met (lessons 2.32, 2.33) | 19 min |
| 12-09 19:00 to 19:31 | #93: the Rust model reports a request's own first popup; the ladder read as showing no regression and not the change; the gate waited 18 min while another lane's gate sat behind a ladder started under `heavy`; #107 opened and merged (`253947a`) | 31 min |
| 12-09 20:08 to 21:05 | #89: the backup prompt on the screen `prompt` with the table under its message (#115), merged with a review unread that named a stale legacy map, written again (#117); the spec model refuses words that make no key with the firmware's line (#118), after a first commit that trusted a row of the spec over the firmware; two gates for #118, `main` moving between them; the guard gained its fifth test | 57 min |

One change was measured three times: about 1 h 50 min, in the first 15 hours of the session.

## 2. What went wrong, and what changed

### 2.1 A comparison between the models that was weaker than the harness

The differential test of the generated stories (`rust/model/tests/generated_divergences.rs`
when staged) compared a message with `contains`. It had the rule of
`rust/model/tests/stories.rs:54-55`, the Rust story test of the gate, which the improvement
session had listed on 2026-12-06 as IMP-016: the harness compares a message as the exact text.
With the weaker rule the test said "0 differing steps" in two documents while 40 steps of 30
stories differed: the Rust model kept `{{file}}` where the spec model shows an empty file
name. Nothing found it until the generated tier ran on rust_sim for the first time,
minutes before the push.

Changed: the test compares as the harness does; the model was fixed (`4e8f9f2`); the documents
were corrected (`f1bdc09`). Proposal 5.2 makes the Rust story test of the gate exact too.

Rule: a comparison between models takes its rules from the harness
(`python/specter_harness/expectations.py`), never from another test. A tier is verified when
it has run on every executor.

### 2.2 The generator and the Robot suites disagreed on a default

A story whose setup names no network ran on `main` in the Python model and on `regtest` in
every Robot suite, because `Start Device` hands its network to the backend
(`python/specter_harness/device.py:179`). Seven of the 45 firmware-replayable stories failed
on a label that names the current network. The failure looked like a difference between the
spec model and the firmware; it was a difference between two defaults.

Changed: the explorer pins the network the suites use (`tools/specgen/explore.py`,
`ROBOT_NETWORK`), recorded as GEN-015. Proposal 5.4 removes the second default.

### 2.3 The change was measured three times because `main` moved twice

The first measurement (07:25 to 07:44) was made on `d40c9ca`. By 09:22 `origin/main` was nine
commits further, none of them touching the four files of the change, and the only gate input
that differed was `spec/legacy-map.json`. The change had to be re-based and measured again
before it could be pushed. The improvement session measured the same thing inside the
supervisor (IMP-015: of 36 red rows, 24 were infrastructure).

Changed: the order of a landing, written down in section 3: fetch, worktree from `origin/main`,
measure there, fetch again, push. Measure on the commit that will be pushed, never on a
branch of one's own. It happened a third time while this was written (11:51: three commits,
none touching a measured file). The step that keeps it cheap: `git diff --name-only` from the
measured commit to the new `origin/main`, and a new measurement only when a measured path is
in the list. A fourth time, an hour later, #13 was merged while a measurement on the previous
`main` was a minute old: it was stopped (its processes, found by the worktree's path) and
repeated on the rebased tip. A fifth time, overnight: eleven and a half hours after the PIN-row
commit was measured, `main` was eight commits further, 659 of the changed lines in
`rust/model/src/lib.rs`. The rebase was clean and proved nothing: the second measurement found
the Rust step red, and only a baseline on `main` alone showed that `main` was (2.12).

### 2.4 A command timeout turned into a list of failures

The shell of the session kills a command after 120 seconds. A Robot suite on rust_sim takes
two minutes and on the firmware simulator ten. Two runs were killed that way, and each
printed "Test execution stopped due to a fatal error" for every story it did not run: lines
that look like failing stories. Both lists were nearly reported.

Changed: long runs go to the background and the exit status and the last summary line are
read before any count is; `verify_tier.py` runs them without a timeout and reads `output.xml`.

### 2.5 Known-answer tests stated facts of one commit

`tools/specgen/test_identity.py` named rows by their position in a file and stated counts:
259 rows, twelve rows without a driver, a dead guard at `core:40`. IMP-020 changed the tables;
on `main` eight of the seventeen tests failed: the rows had moved by one to eight positions.
The tests were run only because the tools were about to be committed.

Changed: rows are named by what they are (where they start, where they go, what drives them);
the counts live in one block `FACTS` with the commit they hold for, and the first test says
"the tables changed since <commit>: re-derive FACTS" when they do.

Rule: a fact about the spec that a test states carries the commit it was read at.

### 2.6 A record written before it was true

The landing document of the first run said the infrastructure worktree was removed while it
still existed, and it named three of the firmware failures from memory: one was a stale stack
after a wallet rename, not an address screen; two were on the recovery screen, not after a
rename. All of it was caught by reading the `output.xml` and the traces again, before the
commit.

Rule: a close-out is read from the state (worktree list, `git status`, the evidence files),
never written from the intention.

### 2.7 The simulator a rust_sim run starts is the one cargo built last

`python/specter_harness/rust_sim.py:37-47` takes the first `specte-sim` it finds; every
worktree of the host builds into `/root/.cargo-target`, so another lane's build replaces the
binary under a running measurement. IMP-022 measured this once inside a hand run. In this
session the provenance was checked by hand each time (the binary built at 09:25 was checked
for a symbol of the commit under test).

Changed: `verify_tier.py` names the binary in its report and lists the sources newer than
it. A real guard is proposal 5.5.

### 2.8 A flag no story looks at

The first comparison of whole snapshots between the two models (10:05) found 127 snapshots of
74 stories in which the spec model says `popup: true` and the Rust model `false`: the main
menu and the wallet screens after a host request. The firmware traces show the main menu with
`popup: false` after a host request (`gen.023` step 22, `gen.028` step 18 of the tier's
traces), so the spec model is wrong. The cause is `python/specter_harness/spec.py:407-408`:
the reset compares `target` with `$pop` after lines 389 to 394 have already replaced it, and
a request answered from the tables (line 685 sets the flag, the branch at 790 returns without
clearing it) never passes `$pop` at all. No story expects `popup` (0 of 370, committed and
generated), so the gate cannot see it.

Changed: `rust/snapshot_parity.rs` is a step of the ladder, and the fix is proposal 5.1,
tested: 127 differences become 0, and the generated tier goes from 250 to 202 stories with
the same 197 rows reached. The 48 stories had differed only by the flag.

Rule: expectations look at some fields of some steps; a standing comparison of whole snapshots
is what finds a difference no expectation names.

### 2.9 An exit status read after a command substitution

The script that ran the gate on the proposal branch printed `rc=0` for every step, and the
gate had failed its first step: the script read `$?` inside an `echo` after a `$(date)`, so
every line carried the exit status of `date`. The failure was real and correct: the fourth
proposal changes six committed stories, and the compiled spec that embeds them was stale. The
gate caught it; my wrapper hid it. It was found by reading the gate's own last line.

Changed: the compiled spec is regenerated in the same commit; the script reads the status
into a variable first.

Rule: a verdict is read from the line of the tool that produced it, never from a wrapper's.
And a change to a story file goes with the regeneration of `rust/model/spec.json`.

### 2.10 Differences that were the instrument's

E7 found 42 screen checks on which the firmware's button list differs from the spec model's
whole list, beyond the keyboards, and wrote them down as "five classes of difference between
the spec model and the firmware" (`9f7b456`). An hour later the firmware's source was read for
the first of them, the buttons listed twice on every prompt: the firmware draws two buttons.
The double listing came from `tools/legacy_sim/trace_sim.py`, the launcher that produces the
harness's traces of the simulator: it registers the two buttons of a pair twice, and it lists
buttons in the order the firmware creates them. Thirty-two of the 42 were the tracer's. Ten
are the spec model's or recorded differences, and one more, the order of a single spec row,
appeared once the tracer reported positions.

It happened again inside the correction, with the other instrument: the comparison tool
(`tools/specgen/button_diff.py`) left the symbols without a word out of the device's list and
not out of the model's, which counted the arrows of the wallet screen, shown by the firmware
and listed by the model, as a difference. A run with the tracer's debug switch showed the
arrows in the snapshot; the tool was read after the device. The rule is the same on both sides
now.

Changed: two commits on the tracer (pull request #14), measured on `7f74eff`; the tool
compares with one rule for both sides; E7 carries both corrections; the backlog has GEN-023.

Rule: a difference between the model and the device is read in both instruments before it is
recorded as a difference of the device: the tool that compares, then the one that produces
the snapshot, then the firmware's source. A document that is corrected says so where it was
wrong, and counts its first version's numbers again.

### 2.11 The order of a row was an interface

E8 decided that the spec row `pin.change.old` should list Cancel before Next, as the firmware
draws them, and reordered it. The gate refused it in ninety seconds:
`view_model_tests::pin_screen_with_cancel_shows_the_button_pair`. The first repair changed
the test, in the wrong direction; its failure's own lines had not been read. Read, they said
that the view model had drawn Cancel at x 250 and Next at x 20: the Rust view model fills the
template's button boxes in the order of the row (`snapshot_widgets`, arm `("btn", _)`), and
Cancel stood on the left only because the row listed it second. The compiled spec carries no
text for a box, so nothing there can pair a button with its box except the order.

Changed: the commit was dropped and kept as patches, and the backlog has GEN-025. Four minutes
later a third rule that needs no new data, the boxes filled as they stand, put the row back
into a proposal (proposal 10).

Rule: when the gate refuses, its failure's own lines are read before anything is changed. An
order that a consumer fills "in order" is an interface, and it is changed at the consumer
first, never at the table alone.

### 2.12 A result file outlives its run

The second measurement of the PIN-row commit, on a `main` eight commits further, ended the
Rust step with exit 101. The ladder said "a step did not run" and printed, in the same report,
a parity row of 0 differing fields in 2,683 snapshots: the file of the day before, still in
`build/specgen/`, copied into the run's folder and counted. The verdict was right, because the
ladder refuses a file that is not fresh; the row was not. And cargo had stopped at the first
failing test, so the parity test had not run at all. With both tests run, the parity of that
day's `main` is 52 differing fields, not 0: `popup` 37 and `response` 15, after host requests.
The same on `main` without the commit (GEN-026).

Changed: the two result files are removed before the Rust step, cargo runs with
`--no-fail-fast`, and a file that was not written is reported with the step's exit code
(`a214e5d`). The blind spot named above was closed the same day (E9, `9b2ff89`): the frames
shown while a host request is open are compared since then; 66 frames, 0 fields differ in 0 stories on the tier.

Rule: a check reads only what its own run wrote, from a place it cleared first. A tool that
stops at the first failure must not report the others as never run. And before the code is
blamed, the data is read as the tool reads it: this took ten minutes longer because a printout
counted steps from zero where the tool counts from one, and filtered on a name that is not the
stored one.

### 2.13 The runbook was on `main`, and the lane went on as before

`docs/coordination/README.md` reached `main` on 12-07 at 12:41 UTC: the coordinator is the one
lane that merges, and a worker lane never pushes to `main`. This lane did not read it. On a
standing word given before it (12-06, "commit and push"), it pushed its records straight to
`main` three times on 12-07 after the runbook and once on 12-08 (`a214e5d`, `a905d28`, 03:28
UTC), and it would have merged #26 as it had merged #14 and #17, without the merge procedure,
had the pull request's comment by the coordinator not led it to the runbook at 14:13.

Changed: #26 was merged by the runbook's procedure (a detached worktree at `origin/main`, the
head merged without fast-forward, `tools/gate.sh all` with a build directory of its own, the
gate's own result line, the evidence on the pull request, the head pinned at the merge, the
read-back and the tree comparison). The records of this lane go through a pull request from
here: #32, merged by the same procedure on the owner's word at 14:26 UTC (`e7e8b5d`). A guard on `origin/main` stopped a first attempt: `main` had moved by one document under
the gate; the merge was repeated against the new tip and the tree comparison names that
document.

Rule: at each start, what changed on `main` under `docs/coordination/` and `docs/windows/` is
read before a standing word is acted on; a standing word is read under the newest rules, and a
conflict between the two is said to the owner, not resolved silently.

### 2.14 The README said so

To measure E9 the whole ladder was run with `--exact-buttons` and the simulator steps on. The
firmware stopped all 36 stories at the keys of its PIN screen, and twelve minutes went before
the cause was read. The README of the tools says it in a sentence ("On the firmware simulator no
story passes then"), in the paragraph on whole button lists.

Changed: the ladder prints a note at the start of a run when the two are combined, and an option
used rarely is read in the tool's README before it is used.

Rule: a row that contradicts the run before it is read in the run's own log before it is
written anywhere.

### 2.15 A refused acquire did not stop the script

The script that meant to reset the board and read its screen had three commands in a row:
acquire the place, find the console, send. The acquire was refused, because the mission lane had
taken the seat eighteen seconds earlier, and the script went on to the next two. Three lines went
to a console this lane did not hold, during another lane's run. None was answered, and nothing
shows they reached the board; that is luck, not procedure.

Changed: every sequence that means to touch a board runs under one guard: `labgrid-client … acquire`
must succeed, or nothing else runs (`&&`, or a script that exits). A release is followed by no
command at all; the next touch is a new acquisition.

Rule: the labgrid place is the lock, as on every other bench seat; a script that does not stop
when the lock is refused has no business near the board.

### 2.16 Holding a seat is watching it

The seat was acquired at 15:45 UTC with an estimate of thirty minutes. The first run died on its
first line (the serial module was missing), and nobody looked: the log was read when the owner's
next message came, seventeen minutes later. In the same minutes a line was written on the seats
board that said the board had been reset, from a command whose failure was in the tool's exit code.

Changed: a run on a seat is watched from its first second (the first lines of its log are read
before the next step of the lane), and a line about a board's state is written after that state
was read, never from the intent of a command.

Rule: a seat is not a reservation; it is the other lanes' time.

### 2.17 The console answered only when spoken to again

The first dump of the framebuffer on the board came back as a header and eighteen empty lines,
and the next one moved only when another command was sent. The driver of the UART
(`BufferedUartTx`, embassy-stm32 0.6) takes a buffer only as long as its ring buffer, 512
bytes, refuses a longer one, and returns to a writer that waits for room without registering a
waker. The firmware wrote whole lines, 851 bytes at the longest, and dropped what `write_all`
gave back. The loopback writes to a pipe, where the fault cannot appear, so every check on the
host was green.

Changed: the firmware writes a line in pieces of 256 bytes and waits for each before it gives
the next; what the driver refuses is counted as `tx_errors` in `!status`, 0 from then on. The
README has the trap.

Rule: a result a driver returns is never dropped on a board, and what the board refuses is
counted where `!status` says it. A device that answers only when it is spoken to again is
waiting for a wake, not for time.

### 2.18 The first screen came before the marker

`SerialBoard.wipe` took its marker, the last sequence number, after the answer to `!wipe` had
come back. The reader thread keeps counting while that answer is waited for: the port is up in
2.6 s and had shown its first screen by then, so the marker included it, and the wait for a
screen after the marker ran into its timeout (`no screen within 60 s after !wipe`) on a board
that had shown nothing but screens. The legacy firmware boots in about 20 s, which is why no
run had ever seen it.

Changed: the marker is taken before `!wipe` is sent.

Rule: a marker is taken before the event it measures, never after an answer that can take as
long as the event. A harness proven on a slow device holds assumptions about speed; a faster
device is a new test of the harness, not only of the device.

### 2.19 A part of a line taken for a line

`SerialPort.readline` in `rust/board/tools/console.py` handed back what pyserial's own
`readline` returns when its time is up: the part of a line that has arrived. A line of a
framebuffer dump is 851 bytes and takes longer than the timeout at 115200 baud, so a line
failed to parse when it was long, and never when it was short.

Changed: the reader keeps what arrived and returns a line only whole, or nothing.

Rule: a reader of lines says "no line" or "a whole line"; a part of a line is neither.

### 2.20 The bytes left were a fact of one commit

The README said that the build with the wallet leaves 2,888 bytes of the board's flash. It was
true of the commit it was measured on. On `c82a00d` that build does not link: 6,752 bytes over
(`rust-lld: section '.rodata' will not fit in region 'FLASH'`). `c720e41`, the derivation of
the wallets' addresses, took it over; 11,988 bytes were left at `4383c99`. No gate builds the
firmware for the board, so nothing said so. The lane of pull request #25 found it when it
built the tree merged with `main`, both ways, before asking for its merge; with that pull
request merged the build is 13,344 bytes over.

Changed: that lane builds both images at every change of the firmware and writes what the
linker says in the README; proposal 11 asks the gate to do it.

Rule: a build that must fit is built, for the target it must fit on, by whoever changes it; the
number is read from the linker, not from a table.

### 2.21 A pull request that waited for a word

Pull request #25 changed `python/specter_harness/serial_board.py` (the marker of 2.18, and a
reader that ends quietly), and a change to that file is the owner's word. The request for that
word stood in the body of the pull request, among its changes. The request was opened at
02:12 UTC and was still open at 17:00 UTC: no window merged it, `main` moved nineteen commits
under it, two texts that both sides had changed (the README and the loopback example) were
combined by hand twice, once by the mission lane and once by the lane that owned the branch,
and #31, built on #25, was held behind it.

Changed: a pull request that needs the owner's word asks for it in its first line, and the lane
asks for it where the owner reads, when it opens the request.

Rule: a gated pull request is a question asked once, out loud; a branch is merged while its
base is fresh, or it is merged again.

### 2.22 The flash tool writes what it is given

`st-flash` 1.8 writes the file it is given at the address it is given, as a raw image; it
does not read the sections of an ELF, so a write made with the ELF would put the headers where
the vector table belongs. And once OpenOCD has been used on the programmer, the reset of
`st-flash` leaves the core parked at the reset vector: three times a board that had just been
written sat still until OpenOCD's `reset run`.

Changed: a raw image from `objcopy`, the listener open before the write, and the board's first
boot report read before anything is concluded; both traps are in the README of the board.

Rule: "written" is what the tool says and "running" is what the board says; a write to a board
is finished when the board's own first line has been read.

### 2.23 A cause written from a message

E10 recorded the cause of `KeyError: 'text'` as the report of its keys by the port, with a line
number of the crawler. The board's log held the message and nothing else; the line was guessed,
and no line was read, nothing reproduced. The guess stood in E10, in GEN-029 and in the report
for three hours, and it named a file of another lane as at fault. The loopback of the device
crate, driven through a pseudo-terminal from the harness's board target, reproduced the fault
in its first story and in ten seconds: the crawler's step table, where a step named `text` was
looked up in a map that spelled it `type`. The port was not involved.

Changed: E10's row, a correction section in E10, the crawler admits both names, and the loopback
is served as a console (`rust/board/tools/loopback_console.py`), so the board target runs
without a board before anything is asked of the seat.

Rule: a cause enters a record when it has been reproduced, or it is written as not yet
reproduced. A message is a question.

### 2.24 A tier with whole button lists, given by path

The ladder had a guard for its own flag: with `--exact-buttons` it says that no story passes on
the firmware simulator, because the firmware lists the keys of its keyboards among the buttons.
A tier file handed to it by `--stories` got no such guard, and the report called every such
file "buttons as subset", whatever it compared. The ladder of pull request #40 was given the
file with whole lists; its firmware step printed 0 of 36, against 17 of 36 four hours earlier.
That zero was a question for some minutes: the request under review, or something on the host?
The firmware's checkout and its binary carry the dates of 11-26, no file of it had changed that
day; then the first failing line named the PIN screen with ten digits among its buttons, and
the ladder's own README had the answer. The request under review changes nothing the firmware
simulator runs: its five differing stories are model-only.

Changed: the ladder reads what the stories compare from the stories themselves, prints the note
for a file as for the flag, and its report says what was compared.

The same trap stood in another column of the same run an hour later: the mutants the new tier
kills were read as 13 before and 11 after, a loss, until the two files were read tier by tier:
13 is what whole lists kill, 11 what presence kills, and the new tier kills 13 with whole lists
as the old one did.

Rule: a tool says what it measured from the thing it measured, never from the way it was asked.
A zero is a result when the instrument agrees it could have been a pass; two numbers are
compared when they come from one instrument.

### 2.25 The generator's requests were never asked of the firmware

The tier carried a bare `backup` request from its first generation on: ten steps in five
stories, each answered by the spec model with the mnemonic prompt. Pull request #40 was the
first model to refuse it, as the legacy does, and the ladder flagged the 30 steps. The first
reading of that was half a truth: the spec model and the legacy source disagree. They do; but
the spec's table agrees with the legacy (`prefix: "bip39:"`), and the bare word came from a
literal in the generator of the tier, kept alive by a rule of the spec model that names a
command by the first word of the request being its id. A second literal, `set_mnemonic`, is a
call between apps inside the legacy, which no app answers from a host; the port takes it for a
request and answers `success` for Cancel as for Confirm.

Changed: every request the generator adds by hand is checked against the prefixes the legacy's
apps claim (the list is in E11); the generator offers `bip39: <phrase>`; stories with
`set_mnemonic` are model-only; the spec model's rule and the port's answer are GEN-030, for the
owner's word.

Rule: a request written into a generator is a claim about the firmware; it is read in the
firmware's own list of what it answers before a hundred stories send it.

### 2.26 A gate is of one merge

#31's head (`1bb7cf3`) was gated on `main` at `8a8cc5e` and the board crate was checked by
hand, which took eight minutes. In those minutes the mission window's coordinator wrote
its checkpoint to `main` (two documents). At the merge the guard compared `main` with the
base that had been gated and refused: the merge was made again on `main` as it stood, gated
again (PASS, the same figures: the tree differed in the two documents), and merged with its
tree compared with the gated one. The head had not moved; only its base had.

Changed: nothing; the guard reads the base that was gated, not the one at the start.

Rule: a gate is of one head on one `main`; when `main` moves, the merge is another merge,
and it is gated again.

### 2.27 A tool that failed inside a script

The text of #45 was to get its gate line. `gh pr edit` failed (its query names a field the
host has deprecated); the script went on, wrote no comment file, and the next command failed
on the missing file. That the text was still the old one came out only because the write
was read back and the placeholder counted. The REST call did what the command could not.

Changed: a write is read back where it was made; a command's exit code is looked at before
the next one runs; a worktree made for a gate gets the interpreter's link (`.venv`) before its
first run: the first gate of #47 said FAIL on a change of three documents, every step but the
Rust tests stopped by `.venv/bin/python: No such file or directory`, and nothing was merged on
it.

Rule: a write is done when it is read back, not when its command has returned; a script
that goes on past a failure owes the failure a line of its own; a FAIL is read to its cause
before the gate is run again.

### 2.28 An agreement between the models is not the legacy

The keypad of the derivation screen (#41) had been drawn by no eye when it was merged: the gate
replays no screen of the serial target, and its lane said so. It was looked at through the loopback
device's framebuffer, with the repository's own tool, in ten minutes and without a seat. The keypad
was there and its keys acted. The same picture showed what no instrument could: the legacy's label
`m/` before the entry was not drawn, because neither model carries a label for that state, and every
check that evening compared one model with the other. A missing thing that both models miss is
invisible to a ladder.

Changed: a screen changed in the theme or in the flows gets its picture taken and looked at before
it is called seen (`rust/board/tools/fb.py --loopback`); the picture goes to the evidence.

Rule: parity between the models says they agree, not that either is the legacy; the panel is an
executor too, and it is read with a picture.

### 2.29 A check with nothing to compare says "the same"

Three times in one day a comparison passed on empty inputs, each time in the voice of a true line.
The release of the board's seat said IDENTICAL after comparing two files that were not there. The
read-back of two issues said identical after splitting their addresses at the first colon and
comparing two empty strings. A count of the snapshot differences anchored its pattern to a line
that begins with two spaces, found 0 fields in four listings, and called the four sets the same.

Changed: a comparison in a check prints what it compared, how many things and from which files,
and refuses to pass on an empty input.

Rule: a check that can pass on nothing is not a check; it says how many things it compared, or it
says nothing.

### 2.30 A line cut off is not a fact

The issue of the departures (#88) was drafted with five lines. One said that the Rust model takes
`wpkh(` for a descriptor: a line my own output had cut off after `starts_wit`. Checked at the
source before filing, the model has no such line; the departure was the old spec model's, and the
change of the day removed it. The issue was filed with four.

Changed: before a record cites a line of code, the line is read whole, by a search for its exact
text, in the file it cites.

Rule: a tool's output that ends in an ellipsis is a question, not an answer.

### 2.31 What must outlive the session is started detached, and its result written to a file

The session died at 12:17 UTC with the host out of memory. The full ladder, started with
`setsid nohup`, a log on disk and its report in a file, ran to its end and was read five hours
later. The filing of two issues, run in the foreground of the session, left no trace but a draft.
A handoff restated a rule from memory, that the spec model needs the owner's word; D1 says
otherwise, and the owner corrected it.

Changed: a run longer than a tool call is started detached, with its log and its result on disk; a
handoff quotes a rule with its file and its entry.

Rule: the session is not the keeper of a run; the disk is.

### 2.32 The formatter runs where the tree is already in its shape

`cargo fmt -p specte-model` was run to tidy a few lines of the request in a file of 3,400. The
crate is not in the formatter's shape on `main` (`cargo fmt --check` fails there too), and the
formatter rewrote some two thousand lines in four files, nearly all of them other lanes' code. It was
undone from git before anything was committed, and the three edits of the request were put
back by hand: its diff stayed at three files.

Changed: before a formatter runs, `--check` is run on the unchanged tree; where it fails, the
formatter is not run at all.

Rule: a formatter is a change like any other. It runs where the tree already agrees with it,
never as a step on the way to something else.

### 2.33 A test that fails may be asking its stand-in

A test of the Rust model failed where the model was right. The wallet the unit tests are
built with, `Warned`, answers yes to every text asked whether it is a mnemonic, so under it any
request without a name opened the import prompt. Given the wallet the stories run with, which
judges by the count of the words, the test passed and said what it was written to say.

Changed: a known answer about what makes a key is asked of the wallet the stories run with,
not of a stand-in that says yes.

Rule: when a test fails, what the stand-in answers is read before the model is changed.

### 2.34 A ladder says that nothing regressed; a known answer says that the change works

Three ladders were run on the three merges, one tier each time, and all gave the same figures.
None of them exercised the change it was run for. No story of the tier sends `set_mnemonic` to
the host: the ten lines of the run that carry the word are a screen reached by pressing "Use
now". And the tier's tests drive the model through `act`, never through `Model::host`, the
only caller of the function #107 changed. For a minute the word's being in the files of the run
was taken for the request's being in the tier.

Changed: the evidence on a request says which of the two its ladder gives, and rests the proof
of the change on the known answer that fails without it; whether the tier sends the changed
request is read from the run's files, by what the steps do, before the ladder is called
evidence.

Rule: a ladder proves the absence of a regression. Only a known answer that fails without the
change proves the change.

### 2.35 A run is started when the process table says so

The first ladder of #99 was aimed at a log in a directory that did not exist. The redirect
failed, no log was written, and for a minute the run existed only in the line that said it had
started. The second was read back from the process table before it was relied on: its process,
its working directory, the time of its own log.

Changed: the directory is made before a log is redirected into it, and every start is read back
from the process table.

Rule: a run is started when the process table says so, not when the command that meant to
start it has returned.

### 2.36 A row of the spec is a document to check, not a measurement

The row of the backup command wrote its error as `error: Application error: Invalid
mnemonic!`. The first commit of #118 took that line into both models, the story and two
answers. An answer of another lane, written against the console of the device crate, failed;
and the legacy's host answers `error: ` and the message of the error alone. The device crate
had measured the firmware's line a day earlier. It stood in the text of the backlog.

Changed: the row is corrected, with a note that says where its line comes from; the spec
model reads its row; and the story asks the firmware in every gate.

Rule: before a line of the spec is written into a model, find where the legacy says it, and
where the firmware was heard to say it.

### 2.37 The guard asks whether every comment was read

#115 merged at 20:27 UTC with a review on it that had not been read. The look made for
objections filtered the comments by a name that every lane posts under; the guard compared the
last comment with the evidence file, and the evidence was last because it was posted after the
review. The review named a generated map that the request left stale, and it landed stale.

Changed: the guard lists every comment on a request with its time, and has a fifth test: the
number of the comments equals the number read. It stopped on #117, and on #118, each time for a
comment that had arrived and was not yet read.

Rule: on a request of several lanes the last comment is whoever wrote last. Read the list, not
the end of it.

### 2.38 A step joined with a semicolon does not wait for the test before it

The first commit of #118 was made and pushed while the run of the whole crate beside it was
red: the test and the commit were joined with `;`, so the second ran whatever the first said.
The red was the answer of another lane that the commit had broken.

Changed: a step that follows a test is joined to its result (`&&`, or the code read into a
variable and tested), and a run's line is read before the next step starts.

Rule: a command that must wait for a test says so in its own text.

### 2.39 A generated map is written after the map it counts (2026-12-11)

#131 wrote the legacy map before the port map it takes its counts from. The gate of that day had no
step for it, two gates passed, and a review caught it (#131, comment 7567341081). The same request
lost the outputs of its first gate to its second, and took `main` in before it was squashed: six
gates for one row. The gate asks for the legacy map since #110; the order of the four generated files
is named in #214 and written nowhere else yet; the outputs of a gate are still copied by hand. The
account, with its files, is in `2026-12-11-setlabel-and-getrandom-what-went-wrong.md`.

## 3. What is repeatable now

```
.venv/bin/python tools/specgen/verify_tier.py --out build/specgen/verify-$(git rev-parse --short HEAD) &
```

| step | what it guards | time |
|---|---|---|
| generate (`explore.py`) | 202 stories to 197 of the 272 rows (250 before #13) | 6 min, 37 s with the cache |
| `tools/validate_spec.py` | every story replays in the Python model | 1 s |
| `tools/compile_spec.py` | the tier is in `rust/model/spec.json` | 1 s |
| `generated_divergences.rs` | the Rust model meets every expectation, a message exactly | 17 s for both |
| `snapshot_parity.rs` | the Rust model shows what the Python model shows, in every field | |
| `tools/gen_robot.py` | the suites exist | 1 s |
| `mutate.py`, with `--defects FILE` | which seeded defects the committed stories and the tier notice | 20 s |
| Robot, spec model | the stories replay through the harness | 1 s |
| Robot, rust_sim | the Rust window's model under the harness | 2 min |
| Robot, firmware simulator | the firmware | 10 min |

The three Robot steps run at the same time: 10 min 41 s wall clock on `352ce53`. The ladder refuses a
tree that carries changes in the files it regenerates, and puts the tree back whatever
happens. Its exit status is 0 when the models agree, 2 when they do not, 1 when a step did
not run; what the firmware shows is reported. `--stories FILE` verifies a tier that exists,
`--exact-buttons` the tier with whole button lists (E7), `--defects FILE` adds the seeded-defect
measure to the report.

The order of a landing, learned in 2.3:

1. `git fetch origin`; an infrastructure worktree from `origin/main`; the change applied there.
2. generated files regenerated in the same commit as their source (`rust/model/spec.json`
   embeds the stories; the gate's first step refuses a stale one);
3. `heavy cargo build -q -p specte-sim` in `rust/` (about 90 s), then `tools/gate.sh`: it
   takes 85 s with warm builds.
4. the nightly suite on the three executors (about a minute each), and the ladder.
5. commit; move the local `main` (`merge --ff-only`, or `reset --keep` when it carries
   another session's files); `git fetch origin` again; push when `origin/main` is unchanged.
6. the worktree removed, the report read from the state.

## 4. The measures of the improvement loop, on `main` today

The baseline of the improvement session is `experiments/2026-12-06-baseline.md` (commit
`2e0ddf8`). The same measures, taken today on `main`: before #13 (the counts at `352ce53`,
the mutants at `d75cd19`; the model code is the same in both) and after it, at `7f74eff`.
An empty cell means: unchanged, or not taken again.

| measure | 12-06, `2e0ddf8` | 12-07 before #13 | 12-07 after #13, `7f74eff` | source |
|---|---|---|---|---|
| specified | 104 states, 246 transitions | 108 states, 272 transitions | | `tools/compile_spec.py` |
| stories | 99 | 120 committed; the generated tier adds 250 | 120 committed; the generated tier adds 202 | `spec/stories/` |
| transitions fired by the committed stories | 99 of 246 (92 of 173 simulator-testable) | 118 of 272 (102 of 177 simulator-testable) | same | `tools/coverage.py --json` |
| states seen by the committed stories | 65 of 104 | 74 of 108 | same | same |
| host commands exercised by the committed stories | 8 of 18 | 8 of 18 | same | same |
| rows the committed stories fire, counted per row | not counted | 124 of 272 | same (`test_identity.py` passes) | `tools/specgen/identity.py` |
| rows the generated tier reaches | none | 197 of 272 (172 of the 189 live simulator rows) | same, in 202 stories | `explore.py` |
| transitions fired with the generated tier added | not counted | 178 of 272 (152 of 177 simulator-testable) | same | `tools/coverage.py --json` |
| seeded defects | 13: 6 noticed, 7 alive | 15 mutants apply: committed stories kill 8, the generated tier 12, with whole button lists 14 (E7) | same | `verify_tier.py --defects`; `2026-12-07-whole-button-lists.md` |
| model against model | 8 requests: 2 answers differ | 2,606 steps: 0 expectations differ; 2,856 whole snapshots: 127 differ, one cause (2.8) | 2,481 steps: 0 differ; 2,683 whole snapshots: 0 differ | the ladder |
| the generated tier on the firmware | none | 45 stories: 25 pass; 20 differences between the spec model and the firmware, listed in the landing document | 36 stories: 17 pass; 19 differences | Robot `legacy_sim` |
| the generated tier on rust_sim | none | 43 of 45 (GEN-017, GEN-013) | 35 of 36 (GEN-013) | Robot `rust_sim` |
| the generated tier on the spec model | none | 43 of 45 (the same two) | 35 of 36 | Robot spec |
| the firmware's buttons against the model's whole list | not compared | 387 screen checks: 191 equal as the harness compares, 345 without the keyboard keys; 42 left, of which 32 the tracer's (2.10) | 339 screen checks, with the tracer of #14: 203 and 328; 11 left; with the rows of pull request #17 (`0b15e0b`), not merged: 333; 6 left | `tools/specgen/button_diff.py` (E7, E8) |

On `9b4e8ad` (12-08 03:21 UTC, both Rust tests run): 2,481 steps, 10 expectations differ; 2,683 whole snapshots, 52 fields differ, `popup` 37 and `response` 15, all after host requests; `rust_sim` 34 of 36. The same without the PIN-row commit (GEN-026).

One run of the ladder holds every row it measures (11 min 09 s):
`build/specgen/verify-main-final/report.md`. It ran before the rebase onto `abdb46d`; for every
file the ladder reads the tree measured is that of `a8083b4` (the commits in between touch
`README.md`, `docs/` and `tools/lanes.py`). The column after #13 is the ladder's report on
`4f25098` (`7f74eff` plus the two commits of #14, which change no story's result).

Two tools count what the stories fire and do not count alike: `tools/coverage.py` by key
(`from`, action, argument), `identity.py` per row of the tables. Each number is given as its
tool prints it.

The generated tier is the largest single change in these measures: it reaches 62 rows that
no committed story fires, and it kills four of the seven defects the committed stories leave
alive; two more die when a story compares the whole button list, which the generated stories
carry with `--exact-buttons` (E7). That form holds between the two models and not against the
firmware, which lists the keys of its keyboards among its buttons.

## 5. Proposals for the owner's word

Each one changes a file that judges work, so each is a proposal: one commit each on the
branch `infra/verify-proposals` (pull request #13), measured alone and together (5.7). Each commit
stands alone. Proposals 1 to 4 were merged at 12:07 UTC as `7f74eff`, by the lane the owner
asked to review and merge: it verified them in a worktree of its own and repeated the gate
and the nightly tier on the `main` of the moment (the pull request's comment). Proposal 8 was
merged at 13:57 UTC as `0b71305` by the research session itself, on the owner's word ("review and
merge if you think it is an improvement"): measured again in a worktree of its own, with a
build directory of its own and no cache of earlier runs; the review added a third commit (two
buttons at one position keep the order of their creation); 5 to 7 are not written.

1. **`python/specter_harness/spec.py`: clear the popup flag** (2.8, GEN-018), commit
   `f072802`. Measured alone: the ladder's snapshot comparison goes from 127 differing
   snapshots of 2,856 to 0 of 2,683; the generated tier from 250 to 202 stories with the same
   197 rows reached.
2. **`rust/model/tests/stories.rs:54-55`: a message is a text of the screen**, as the harness
   compares it (IMP-016, GEN-019), commit `511ea7b`. Measured alone: `cargo test --test
   stories` passes with the 120 committed stories. `buttons_exact` and `response_regex` are
   still missing from that test (the session's own test under `tools/specgen/rust/` compares
   `buttons_exact` since E7).
3. **`tools/gen_robot.py`: a label with a line break** (GEN-017), commit `57ac71f`. A break
   is escaped twice: once for the Python literal Robot parses the list with, once for Robot's
   reader. Measured alone: the story runs on the spec model; the committed suites do not
   change.
4. **One named network per story** (GEN-015), commit `b12b22a`. The integrity check refuses a
   setup without a network, and the six committed stories that had none
   (`spec/stories/divergences_v1.json`) name `regtest`, the network the suites already ran
   them on; the compiled spec is regenerated in the same commit. Measured alone: with the six
   setups as on `main` the rule reports 6 errors; after it, integrity errors 0, stories 0 of
   120.
5. **A rust_sim run refuses a simulator older than its sources, or builds into a target
   directory of its own** (IMP-022). Not written: a rule by modification time would refuse
   every fresh checkout on this host. The ladder reports the binary and the sources newer
   than it.
6. **The ladder as a standing check**: nightly on `main`, and the two Rust comparisons as a
   step of the gate on a tier kept in the repository. Its first run found one defect (2.8)
   that 370 stories and the gate had not; running the tier on rust_sim by hand had found
   another shortly before (2.1).
7. **A third form of the button comparison, for the firmware** (E7, GEN-022): the whole list
   in order, after the keyboard keys and symbols without a word are left out. With it the
   generated stories could carry whole lists on every executor, and 11 screen checks in three
   classes, and at recorded differences, say where the spec model's buttons differ from the
   firmware's.
8. **The tracer of the firmware simulator** (2.10, GEN-023), commits `9277d00`, `4f25098` and `3d16e21`,
   pull request #14, merged as `0b71305`: a button of a pair is registered once, and the snapshot lists buttons
   as they stand on the screen. Measured on `7f74eff`: gate PASS 61 of 61 on three executors,
   nightly 59 of 59, the ladder clean with the figures of `main`.
9. **The four text-input rows list Back and Done** (E8, GEN-024), commit `0b15e0b`, pull
   request #17, merged at 14:44 UTC as `780ec59` on the owner's word: the spec model lists the buttons of a row and nothing of the template, the
   recovery rows list the keys of their keyboard that carry a word, and the four rows of the
   text-input screen list none, although every story that types a name clicks Done. Measured on
   `8faf317`: gate PASS 61 of 61 on three executors, nightly 59 of 59, the ladder clean with the figures of `main`; on the firmware 333 of 339 button checks equal without the keys (328 before). Not proposed, because the gate refuses it: the order of `pin.change.old`
   (GEN-025).

10. **The view model fills a screen's button boxes as they stand, and `pin.change.old` lists
    Cancel first** (E8, GEN-025), commit `9419828` on pull request #26: a row lists its buttons
    as they stand; the boxes take them in that order. Measured on `780ec59` (as `3a4c578`):
    gate PASS 61 of 61 on three executors, nightly 59 of 59, the ladder clean; on the firmware
    335 of 339 button checks equal without the keys. Measured again on `9b4e8ad`: gate PASS,
    nightly 59 of 59, 335 of 339; the ladder's Rust step red with exactly what `main` does
    alone (GEN-026). The owner's word came at 12-08 04:54 UTC ("review and merge"); a third
    measurement on the merge with `59ac529` and the gate on the merge with `main` as it stood
    are on the pull request; merged at 14:19 UTC as `c41e4ac` by the research lane, by the
    runbook's procedure (2.13).

11. **The gate builds the firmware for the board, with and without the wallet, and fails when
    one does not fit.** On `c82a00d` the build with the wallet is 6,752 bytes over the flash
    of the board (2.20), and no gate sees it. Two `cargo build --release` for
    `thumbv7em-none-eabihf` in the gate, with the bytes left in the status, took about a
    minute each on a warm build directory when this was measured. Not put into the gate: the
    gate is the owner's, and the lane that proposes this changed it for nobody. Until the
    profile of the board is decided (`opt-level = "s"` or `low-memory`; the README of the
    board has both figures), no image with the wallet goes on the board.

Found on `main` while measuring, and not proposed, because the model lane is at work there:
since `9b4e8ad` the two models disagree after host requests, 10 expectations and 52
whole-snapshot fields on the generated tier (GEN-026). Which of the two is what the firmware
does is the first question; the committed suites do not see it. The model lane took it the same
hour: `59ac529` (04:48 UTC) restores the title, so the 10 expectations are 0 again and
`rust_sim` is 35 of 36, and puts the 52 fields to the owner's decision.

### 5.7 The four changes together

On `b12b22a` (`main` `767213d` plus the four commits), 10:56 to 11:09 UTC:

| check | `main` | with the four |
|---|---|---|
| `tools/gate.sh` | PASS | PASS: 61 of 61 on three executors, cargo 13 + 1 + 1, compiled spec and suites up to date |
| nightly suite, spec model, rust_sim, firmware simulator | 59, 59, 59 | 59, 59, 59 |
| ladder: stories that fail in the Python model | 0 of 370 | 0 of 322 |
| ladder: expectations that differ | 0 of 2,606 | 0 of 2,481 |
| ladder: whole snapshots that differ | 127 of 2,856 | 0 of 2,683 |
| ladder: the tier on the spec model, rust_sim, firmware | 43, 43, 25 of 45 | 35, 35, 17 of 36 |

The tier is not the same on both sides: the first change removes 48 stories that differed only
by the leaked flag, so 45 firmware-replayable stories become 36.

## 6. Limits

- The numbers of section 4 are of one day and one commit; they are to be taken again the
  same way before they are compared with a later day.
- The snapshot comparison is between the two models. Against the firmware there is only what
  a story expects: the harness compares the fields a story names, so a difference in a field
  no story names (like the popup flag) would not be seen on the firmware simulator either.
- The ladder's freshness check of the simulator is by modification time; a file rewritten by
  a checkout with the same content reads as newer (it did in the first run).
- The firmware failures of the tier (20 before #13, 19 after) are classified by hand from
  messages and traces; the classification is in the landing document, not in the report.
- The firmware's button lists (E7) were read from the traces of the run with the subset form,
  aligned by order and by title; the 42 checks left are classified from the lists, not from
  the firmware's code.
- This retrospective is written by the session it reads. Its records are complete for the
  landings (logs with timestamps) and thin for the night (the experiments have documents,
  not times).
