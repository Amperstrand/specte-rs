# IMP-021: a work-list story is replayed on the firmware before a unit is built for it

Status: landed. On `origin/main` as `ffd796d` (the change) and `a9efa43` (the heading of a
unit's brief), pushed 2026-12-07 at 08:06 UTC on the owner's "land it", rebased onto `7e81c8d`
(pull requests #5, #6 and #9 had been merged under it). It changes two files that judge the
work and adds one tool; nothing else. The owner's "go" of 2026-12-07 was taken as the decision
for the entry. The infrastructure worktree is removed; the patches below are the record of
what was reviewed, cut on `9a35364`.

## Question

A story is on the work list because the spec model cannot replay it. When the story itself is
wrong, the unit built for it can turn green only without making anything right. On 2026-12-06
two stories (`crawl.010`, `edge.038`) were wrong: the firmware shows the alert `Saved!` with
`Close` where they expect `Success!` with `OK`, and two units spent 51 minutes making the spec
model agree with them, both green.

## What was changed

- `tools/replay_on_firmware.py` (new). Replays recorded stories on the legacy simulator and
  prints one verdict per story as the last line: `ok` true, false (with the step, what the
  firmware showed and what the story expected) or null when no verdict was reached. One boot of
  the simulator per story, through the crawler's own session functions, so an id means the same
  path as in the suites and the work list. Runs under the project's venv inside the private
  network namespace, as the firmware runs of the gate do.
- `tools/supervisor.py`.
  - A divergence unit is built only from stories of the work list whose verdict is `ok: true`.
    A story the firmware does not replay is dropped from its unit; a unit survives only with at
    least one story that replays. A story without a verdict is not queued either: nothing is
    proven for it.
  - Verdicts are kept in `build/supervisor/firmware_verdicts.json` under a signature of the
    work list and the recording; a change in either makes them stale, and they are taken again.
    The queue is rebuilt before every claim, so the replay runs only when a verdict is missing.
  - A story that got no verdict is replayed once per supervisor run, not at every claim. The
    replay runs ten stories per process, so one run that hangs costs ten verdicts, not all.
  - `--dry-run` stays read-only: it reads the verdicts and starts no simulator; it names the
    stories that have none.
  - New `--check-worklist`: replays the stories without a verdict, keeps the answers, prints
    one line per story and the queue that follows. No unit starts. It writes no ledger line.
- `tools/status.py`. One line under the work list: how many of its stories the firmware replays
  and which it does not; `stale` when the verdicts do not belong to the current work list.
- Optional, `imp-021-brief-heading.patch`: a unit's brief headed the spec model's errors "The
  legacy firmware showed". Those lines are what the spec model shows where the story expects
  what the firmware did; the old heading told an agent the opposite of the truth. It now reads
  "The spec model shows, where the story expects what the firmware did". This is beyond the
  entry's experiment; drop it if unwanted.

## Verification

All run by hand in the infrastructure worktree, with a private copy of the crawl recording
(read only; the crawler's `stories` command was not run): first on `d40c9ca` (2026-12-07,
07:40 to 07:46 UTC), then again on `origin/main` at `9a35364` after pull request #5 was
merged under it (07:53 to 07:55 UTC). The numbers below are from the second base. After the
rebase onto `7e81c8d` (#6, #9), where #6 also changes `tools/status.py`, the 21 checks were run
a third time and pass; `--check-worklist` on the landed tree took 14 s and left the queue empty
(`imp-021-check-worklist-landed.txt`, `imp-021-status-after-landing.txt`).
`tools/gate.sh` was not run: no spec, story, harness or Rust file changed, and `git diff
--stat` shows the two tools only.

| check | result |
|---|---|
| the two stories of the work list, by the script | both do not replay: step 6, the firmware shows `Alert 'Saved!'` with `Close`; the story expects `Success!` with `OK`. 14 s for both |
| eight other recorded stories (`crawl.001` to `005`, `edge.001` to `003`) | all eight replay; 71 s |
| `--check-worklist` on the real work list | `firmware replays 0 of 2`; no divergence unit; **the queue is empty**; 14 s. On `d40c9ca`, before #5, 19 widget units followed |
| a synthetic work list: the two trap stories, a true story under the same cause, an id the recording does not know | one unit, `divergence:text-saved`, holding the true story alone; the unknown id has no verdict and is not queued; 21 s |
| `--dry-run` after that | 0 s, no simulator started, served from the kept verdicts, one line naming the id without a verdict |
| 21 checks with a stand-in for the replay (`imp-021-test_supervisor_filter.py`) | all pass: fail closed when the replay gives no answer; tried once per run; a foreign, stale, damaged or other-format cache is ignored; a null verdict is not kept; a true divergence unit still holds the widget units back; the brief names the spec model. On both bases |
| the status line | `stale` for verdicts of another work list; then `firmware replays 0 of 2 of them; does not replay 2 (crawl.010, edge.038)` |
| compile | both tools and the script compile under `/usr/bin/python3` (3.12, the supervisor's interpreter) and under the venv |
| the patches | applied in order to `main`'s two tools they reproduce the worktree byte for byte; the main patch alone leaves the heading as it was; `git apply --check` on the checkout is clean |

One mistake in the check script itself was found and fixed on the way (it created a directory
that already existed), and one of its assertions had a guessed value where a count belonged;
the count replaced it. A third came with the second base: one check asserted that widget units
follow the dropped trap, true on `d40c9ca` and false on `9a35364`; it now asserts the invariant,
no divergence unit and nothing but widget units after it.

## Findings beyond the entry

- A divergence unit's gate does not contain the unit's own stories: the gate runs the stories
  under `spec/stories`, and the work list is read by no gate. IMP-021 decides which stories may
  get a unit; it does not judge the unit against them. Written as `IMP-025`.
- Pull request #5 was merged while this was built (07:51 UTC) and #6 at 07:59 UTC, and they
  change what landing IMP-021 leads to. With the drawn widget types in step with the window
  and the status in step with both, `tools/status.py` on the landed tree counts 23 of 23
  templates fully rendered and no pending widget type; so once IMP-021 screens the work list,
  the supervisor's queue is empty. What is not proven needs hardware or new stories: 56 port-map rows without a test, 58 transitions that need hardware fixtures, 25 hardware-only states, 10 of 18 host commands never exercised. The loop has no unit
  source for them. `IMP-026`.

## Not done

- The checkout's `main` is not reconciled: it carries another lane's unpushed commit `6661081`
  and is 5 behind `origin/main`, so the supervisor in the checkout still runs the old code
  until that commit is rebased or merged. The check after landing ran on the landed tree.
- The verdicts do not go stale when the firmware or the simulator changes, only when the work
  list or the recording does. `VERDICT_FORMAT` is the switch for that.

## Evidence

All in `docs/research/experiments/2026-12-07-process-improvement/`:

- `imp-021.patch`: the change, 333 lines, without the heading hunk.
- `imp-021-brief-heading.patch`: the optional hunk, 11 lines.
- `imp-021-replay-trap.json`, `imp-021-replay-controls.json`: the script's verdicts for the two
  stories and for the eight controls.
- `imp-021-check-worklist-real.txt`, `imp-021-check-worklist-synthetic.txt`,
  `imp-021-dry-run.txt`: the queue in the three situations.
- `imp-021-checks.txt`: the 21 checks.
- `imp-021-test_supervisor_filter.py`: the check script.
- `imp-021-status-line.txt`: the status line.
- `imp-021-check-worklist-landed.txt`, `imp-021-status-after-landing.txt`: the queue and the
  full status on the landed tree (`a9efa43`).
- `imp-021-apply.py`: the script that made the edits, for the record.
