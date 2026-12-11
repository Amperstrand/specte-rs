# Two rows of #88 line 5, #128 and #131: what went wrong, how each was caught, and what holds it today

Research lane (OpenCode session `w16:p35`), 2026-12-11. Written on the word of the coordinator
`w16:p4N` (#50, 11:24 UTC): the records of #128 and #131, which were on one host and in no
repository, with what went wrong on them. The third row of the line (`signmessage`) is not begun;
its design is on #88 (comment 7618815147).

The evidence is in the directory of this note: 48 files copied unchanged from the lane's directory on
ai-legion (`/root/evidence/specte-rs/generative-migration/proposals/gen-030/issue-88/`), listed under
"Files". The nine Robot outputs (about 490 KB each) stayed there. With this note changes nothing under
`tools/`, `python/`, `rust/`, `spec/` or `tests/`. A number below names the file it is read from; a
time in a Robot file is local time of the host (+01:00), as in the file.

## The two requests

Line 5 of #88: five error lines of the command table were written `error: Application error:
<message>`; the firmware answers `error: <message>`, before any screen opens. The mechanism is in
lesson 2.36 of the retrospective, for #118.

| request | what changed | head that landed | merged |
|---|---|---|---|
| #128, `setlabel` | the line of the row; both models refuse an empty label before any screen; one step in `host.setlabel` | `debcd69` | 2026-12-09 21:47:50 UTC, `8e7e9b0` |
| #131, `getrandom` | the two lines of the row; both models refuse a count below 0 or above 1000 before any screen; a new story, `host.getrandom`; the port map and the legacy map | `af62e2b` | 2026-12-10 12:28:52 UTC, `45821a3`, by the coordinator of the window of 2026-12-10 |

The times of the merges are those of the two pull requests.

## What went wrong on #128: three small things, none of which reached `main`

From the lane's session; no file, because none of the three left one.

1. The first known answer asserted a label that neither model has. Both start with the label
   `Specter-DIY` (it is in `pr-128/gate-8b93799/host.setlabel-on-the-three-executors.json`, the answer
   of `getlabel` before any `setlabel`), so the answer was changed to compare the label before and
   after the request.
2. `main` moved between the opening of the request and its gate (#127), so the gate ran on a second
   merge, `8b93799`: `ab35423` and `debcd69` (from the lane's session; the time of that gate is the
   first line of `pr-128/gate-8b93799/gate-fuller.log`).
3. A background job launched with `&` at the end of a chain held the shell for two minutes. The
   launches are detached since (lesson 2.31).

The gate passed: 69 of 69 tests on each of the three executors and 2,531 tests in 13 `test result`
lines (`pr-128/gate-8b93799/gate-console.log`, `gate-fuller.log`). On the firmware (`legacy_sim`) the
story heard the line at 22:42:19.560: `error: Device label cannot be empty`
(`pr-128/gate-8b93799/host.setlabel-on-the-three-executors.json`). The review of lane rust-anything
had no objection and two notes (#128, comment 7566869905); the notes are lines 7 and 8 of #88
(comment 7566909249).

## What went wrong on #131: three things

### 1. The legacy map was written before the port map

**The mechanism.** `spec/legacy-map.json` carries the counts of `port/map.json` (`done`, `no test`).
A row of the port map is proven only by a story that passed on the three executors in a gate run, so
the port map can be written only after a gate. On 2026-12-09 that order was written nowhere; #214
found the same the next day, on #172.

**How it went.** The first commit wrote the legacy map with the port map of `main`. The first gate
(`7a8010d`) passed everything and stopped at its last step, as a new story makes it do
(`pr-131/gate-7a8010d/gate-console.log`: 70 of 70 on each executor, then
`GATE FAILED: gen_port_map --check`). The port map was written from that run
(`pr-131/gate-7a8010d/gen-port-map.out`: 129 stories, 70 proven on every executor) and committed
(`58afc31`). The legacy map was not written again.

**How it was caught.** By a review, and by nothing before it. The gate had no step for the legacy
map: #110 was a draft, and merged at 22:15:41 UTC, nine minutes after the review. Gates 2 and 3
passed (`pr-131/gate-f4af757/`, `pr-131/gate-3bb8b01/`: 70 of 70 on each executor, 2,532 tests in 13
`test result` lines), and neither console log has the line `== legacy map is what the tree gives`. The
evidence comment (7567301136) said that the gate passes on the head that lands. Lane rust-anything
read the head (7567341081, 22:06:01 UTC): `tools/legacy_map.py --check` exits 1 on `58afc31`. "Do not
merge as the head stands." The review was read (lesson 2.37), and that head did not land.

**The fix, twice.** The map was written again after the port map; the output of that first write is
not among the files (it was in the build directory of the gate's worktree, removed on 2026-12-11).
The next morning the branch took `main` in (the third thing), and both maps were written again in
their order: the port map from the gate that began at 07:07:23 UTC
(`pr-131/gate-6da45ca/gen-port-map.out`: 131 stories, 72 proven on every executor), then the legacy
map (`pr-131/gate-6da45ca/legacy-map-write.out`). Both were committed as `af62e2b`; the port map then
counts 94 rows done and 53 with no test (`pr-131/gate-99f7132/gate-console.log`, `rows by status`),
and the legacy map moved in the same two numbers, `done` and `no test`
(`git diff d5b3af9 45821a3 -- spec/legacy-map.json`, where the story was also added to its lists).

**What holds it today.** The step "legacy map is what the tree gives" of the gate (`tools/gate.sh`,
since #110, `40e7865`), which `tools/test_gate_legacy_map_step.sh` tries. The line of that step is in
the console log of the three gates of 2026-12-10 and in none of 2026-12-09. The order of the four
generated files is named in #214, which is open: the one place that is to say it is not written yet.

### 2. The outputs of one gate were overwritten by the next

**The mechanism.** `tools/gate.sh` writes to fixed paths in its worktree, `build/gate.log` and
`build/robot-{spec,rust,legacy}/output.xml` (`tools/gate.sh` on `main`: `LOG="$PWD/build/gate.log"`,
`--outputdir build/robot-spec`). A second gate in the same worktree replaces them.

**How it went.** The lane ran gate 2 before it had copied the files of gate 1. Of gate 1 two files are
left (`pr-131/gate-7a8010d/`: `gate-console.log` and `gen-port-map.out`); its log with the 13 `test
result` lines and its three Robot outputs are gate 2's now. The number of tests that passed in gate 1
is in no file. The evidence comment of 22:04 UTC (7567301136) said that they were lost.

**How it was caught.** By the lane, when it wrote that evidence: too late for the files. From gate 4
on, the files of a gate were copied before the next gate was started; the three gates of 2026-12-10
have five or six files each.

**What holds it today.** Nothing on `main`: the paths are the same fixed paths, and no step of the
gate or of the procedure copies the outputs of a run. The procedure of `docs/coordination/README.md`
asks for the evidence as a comment on the request, which is a reading of the files and not the files.
This still has no guard.

### 3. A branch that had merged `main` was then squashed

**The mechanism.** While #131 waited, `main` moved five times (2026-12-09 22:05 to 23:56 UTC: #130,
#129, #110, #125 and #134), and the request could not merge any more: the two generated maps
conflicted. To get a head that merges, `main` was merged into the branch (`d6beb09`), with the maps
taken from `main`, to be written again after a gate.

**How it went.** Six gates for one request:

| gate | merge that was gated | result | where |
|---|---|---|---|
| 1 | `7a8010d` | FAIL at the step of the port map, as it must: the row was proven and the map not written | `pr-131/gate-7a8010d/gate-console.log` |
| 2 | `f4af757` | PASS | `pr-131/gate-f4af757/` |
| 3 | `3bb8b01` | PASS (`main` had moved: #114) | `pr-131/gate-3bb8b01/` |
| 4 | `6da45ca` | FAIL at the step of the port map, as it must: the map was `main`'s | `pr-131/gate-6da45ca/gate-console.log` |
| 5 | `99f7132` | PASS | `pr-131/gate-99f7132/` |
| 6 | `48f9267` | PASS (`main` had moved: #139, #140, #141) | `pr-131/gate-48f9267/` |

Gates 1 to 3 ran on the branch without the merge of `main`, gates 4 to 6 on the branch with it. The
lane's own guard (five tests, below) asks that the base of the gated merge is `origin/main`, so each
move of `main` after a gate made the next gate necessary. After gate 6 the session was parked; the
coordinator of the window gated the union itself and merged the head (`45821a3`; the comments of
12:28 and 12:29 UTC on #131).

**What holds it today.** The procedure of `docs/coordination/README.md`: the gate runs in the
coordinator's worktree on the union of `origin/main` and the head; the merge names the head
(`--match-head-commit`); and the tree of `origin/main` is compared with the tree that was gated. A
lane's gate on a base that then moves is not what lands.

**What still has no guard.** The squash keeps the tree and loses the history of the branch. The five
commits of #131 (`f8eff9a`, `58afc31`, `d6beb09`, `066c136`, `af62e2b`) said in their messages why
each map was written when it was; `main` has one message for them. This note keeps the why.

### A fourth, smaller: a comment said "not measured" of what two lanes had measured

The comment of `refuses_random_count` in `rust/model/src/lib.rs` said of a count that does not fit in
an `i64` that what the legacy answers for it is not measured. The review (7567341081) and the table of
the lane of #127 and #130 (7567374439; on #88, 7567138779) had measured it: the firmware refuses such
a count. The comment was corrected (`066c136`) before the merge. A statement in a comment is checked
by its readers only.

## The ladder, three times

`tools/specgen/verify_tier.py` on `debcd69`, on `f8eff9a` and on `af62e2b`: the same tier each time,
202 stories and 2,479 steps; the Rust model against the expectations of the stories: 0 differing;
whole snapshots against the Python model: 2,681, of which 52 fields in 11 stories differ (popup 37,
response 15); during host requests 66 frames, 0 differing (`report.md` and `snapshot-parity.txt` in
each directory `ladder-*`). "0 of N stories failed" reads 330, 331 and 333 in the three reports
(`report.md`): 331 is 330 and the story `host.getrandom`; 333 is 331 and the two stories of #129. The
`rust` step ends with rc=101 each time (`verify-128.out`, `verify-131.out`): the binary of the
simulator is not built in that worktree. Lesson 2.34 stands: the ladder says that nothing regressed;
the known answers and the story on the firmware say that the change works.

On the firmware, in the last gate of #131 (at 08:25:27.099 and 08:25:27.243): `getrandom -1` answered
`error: Seriously? -1 bytes? No...`, and `getrandom 1001` answered `error: Sorry, 1k bytes max.`
(`pr-131/gate-48f9267/host.getrandom-on-the-three-executors.json`).

## The guard the lane used

Its script stood in a scratch directory (`/tmp/opencode/guard-128.sh`) and was removed with the
scratch on 2026-12-11; no copy is known. It stopped a merge unless five things held: the base of the
gated merge was `origin/main`; every comment and review on the request was listed, and their number
was the number read (lesson 2.37); the head of the request was the branch on `origin` and the second
parent of the gated merge; the evidence file was the body of exactly one comment; and the request was
open, mergeable and not a draft. Since 2026-12-11 the coordinator gates and merges (#50), so a lane
no longer runs it.

## Files

48 files, 138,190 bytes in UTF-8 and plain text, as they were on the host. By directory:

- `pr-128/gate-8b93799`: 4 files, 15,017 bytes
- `pr-128/ladder-debcd69`: 6 files, 12,766 bytes
- `pr-131/gate-3bb8b01`: 4 files, 12,128 bytes
- `pr-131/gate-48f9267`: 5 files, 18,861 bytes
- `pr-131/gate-6da45ca`: 6 files, 19,221 bytes
- `pr-131/gate-7a8010d`: 2 files, 3,678 bytes
- `pr-131/gate-99f7132`: 5 files, 18,860 bytes
- `pr-131/gate-f4af757`: 4 files, 12,128 bytes
- `pr-131/ladder-af62e2b`: 6 files, 12,766 bytes
- `pr-131/ladder-f8eff9a`: 6 files, 12,765 bytes

Each file:
- `pr-128/gate-8b93799/board-checks.log` (1,100 bytes)
- `pr-128/gate-8b93799/gate-console.log` (2,872 bytes)
- `pr-128/gate-8b93799/gate-fuller.log` (6,424 bytes)
- `pr-128/gate-8b93799/host.setlabel-on-the-three-executors.json` (4,621 bytes)
- `pr-128/ladder-debcd69/report.json` (2,052 bytes)
- `pr-128/ladder-debcd69/report.md` (1,014 bytes)
- `pr-128/ladder-debcd69/rust-divergences.txt` (126 bytes)
- `pr-128/ladder-debcd69/rust.log` (4,049 bytes)
- `pr-128/ladder-debcd69/snapshot-parity.txt` (3,371 bytes)
- `pr-128/ladder-debcd69/verify-128.out` (2,154 bytes)
- `pr-131/gate-3bb8b01/board-checks.log` (1,100 bytes)
- `pr-131/gate-3bb8b01/gate-console.log` (2,871 bytes)
- `pr-131/gate-3bb8b01/gate-fuller.log` (6,401 bytes)
- `pr-131/gate-3bb8b01/host.getrandom-on-the-three-executors.json` (1,756 bytes)
- `pr-131/gate-48f9267/board-checks.log` (1,101 bytes)
- `pr-131/gate-48f9267/gate-cargo-test.log` (5,560 bytes)
- `pr-131/gate-48f9267/gate-console.log` (3,430 bytes)
- `pr-131/gate-48f9267/gate-fuller.log` (7,014 bytes)
- `pr-131/gate-48f9267/host.getrandom-on-the-three-executors.json` (1,756 bytes)
- `pr-131/gate-6da45ca/gate-cargo-test.log` (5,560 bytes)
- `pr-131/gate-6da45ca/gate-console.log` (3,536 bytes)
- `pr-131/gate-6da45ca/gate-fuller.log` (7,120 bytes)
- `pr-131/gate-6da45ca/gen-port-map.out` (701 bytes)
- `pr-131/gate-6da45ca/host.getrandom-on-the-three-executors.json` (1,756 bytes)
- `pr-131/gate-6da45ca/legacy-map-write.out` (548 bytes)
- `pr-131/gate-7a8010d/gate-console.log` (2,977 bytes)
- `pr-131/gate-7a8010d/gen-port-map.out` (701 bytes)
- `pr-131/gate-99f7132/board-checks.log` (1,100 bytes)
- `pr-131/gate-99f7132/gate-cargo-test.log` (5,560 bytes)
- `pr-131/gate-99f7132/gate-console.log` (3,430 bytes)
- `pr-131/gate-99f7132/gate-fuller.log` (7,014 bytes)
- `pr-131/gate-99f7132/host.getrandom-on-the-three-executors.json` (1,756 bytes)
- `pr-131/gate-f4af757/board-checks.log` (1,100 bytes)
- `pr-131/gate-f4af757/gate-console.log` (2,871 bytes)
- `pr-131/gate-f4af757/gate-fuller.log` (6,401 bytes)
- `pr-131/gate-f4af757/host.getrandom-on-the-three-executors.json` (1,756 bytes)
- `pr-131/ladder-af62e2b/report.json` (2,052 bytes)
- `pr-131/ladder-af62e2b/report.md` (1,014 bytes)
- `pr-131/ladder-af62e2b/rust-divergences.txt` (126 bytes)
- `pr-131/ladder-af62e2b/rust.log` (4,049 bytes)
- `pr-131/ladder-af62e2b/snapshot-parity.txt` (3,371 bytes)
- `pr-131/ladder-af62e2b/verify-131.out` (2,154 bytes)
- `pr-131/ladder-f8eff9a/report.json` (2,052 bytes)
- `pr-131/ladder-f8eff9a/report.md` (1,014 bytes)
- `pr-131/ladder-f8eff9a/rust-divergences.txt` (126 bytes)
- `pr-131/ladder-f8eff9a/rust.log` (4,048 bytes)
- `pr-131/ladder-f8eff9a/snapshot-parity.txt` (3,371 bytes)
- `pr-131/ladder-f8eff9a/verify-131.out` (2,154 bytes)
