# `heavy` called inside a heavy job: the queue of the host stood still for 27 minutes (2026-12-09)

**What this is.** On 2026-12-09, from 19:09:25 to 19:36:56 UTC, one `heavy` job on ai-legion
held the host's one build lock while a second `heavy` inside it waited for that same lock. Every
heavy job on the host queued behind the two of them, and none began. The cause is in the script,
not in the command: `heavy` did not tell a call made inside a job from a call made outside one, so
any job whose command called `heavy` again could stop the queue for good. The script now tells them
apart. This is the incident, the cause, the guard, its one limit, and the fourteen checks the guard
was put through.

## The incident

`2026-12-09-heavy-called-inside-a-heavy-job/journal.txt` has the lines of the host's journal
(`journalctl -t heavy --utc -o short-iso`), from the first `queue:` to the first jobs that began
after it.

- 19:09:25 UTC. `[2210883]` queues and begins: `heavy .venv/bin/python tools/specgen/verify_tier.py
  --out build/specgen/verify-main-2d6ace0 --skip robot-spec,robot-rust_sim,robot-legacy_sim`. The
  command began `heavy heavy`: the job's own command is a `heavy`.
- The same second. `[2210890]` queues: that second `heavy`. It waits for the lock that `[2210883]`,
  its own parent, holds. It never begins: the journal has its `queue:` and no `start:`.
- In the next fifteen minutes five more jobs queue behind it, and none begins: `--help` (19:12:53,
  someone looking at the queue), the `bwrap` of a build in the box (19:13:40),
  `cargo test --locked -q -p specte-model --no-fail-fast` (19:13:50 and 19:24:46), and
  `tools/gate.sh all` (19:18:40).
- 19:36:56 UTC. `[2210883]` ends with rc=143: it was sent a `SIGTERM`. The journal does not say by
  whom. `tools/gate.sh all` begins in the same second, eighteen minutes after it queued.

For twenty-seven minutes and thirty-one seconds the lock was held and nothing ran under it. The
command of the job never started: the `heavy` in front of it did not return.

Written plainly, `heavy .venv/bin/python tools/specgen/verify_tier.py …`, the end would have been
the same a moment later. `verify_tier.py` runs its own cargo build through `heavy`
(`tools/specgen/verify_tier.py`, line 140), and that `heavy cargo build -q -p specte-sim` would
have waited for the lock of the job it belongs to.

## The cause

The script of 2026-10-11 (`heavy.2026-10-11`, kept beside this record) made every call the same
way: `exec 9>"$LOCK"`, then `flock 9`. A lock of `flock` belongs to the open file description, and
`exec 9>` makes a new one each time. The second `heavy` did not share its parent's lock: it asked
for a lock of its own, on the file its parent had locked. Nothing in the script told the two calls
apart, and nothing bounded the wait. The job could only end from outside.

## The guard

`heavy` beside this record is the script as it stands on the host, installed at 21:23 UTC.

A call made inside a job does not queue. It runs at once, in the turn of the job it belongs to, and
so still under that job's lock: the host keeps one heavy job at a time. A call is known to be inside
a job by what a child inherits from the job, either of the two:

- `HEAVY_JOB` is in the environment, the number of the process of the job's `heavy`. The script puts
  it there when it takes the lock. The number must be of a process that is alive and that the caller
  descends from. A number from a job that is over, or from a shell that is no ancestor of the
  caller, makes the call queue like any other.
- Descriptor 9 is inherited and is the lock itself: `/proc/$$/fd/9` points at the lock file, and
  `flock -n 9` succeeds at once, as it does for a lock the descriptor already has. This is the sign
  that is left when the environment is not handed on.

A nested call writes `start: [pid] user: cmd (nested in <pid>: no queue)` instead of `queue:` and
`start:`, with `inherited` in place of the number when the descriptor alone told it. Its `done :`
line is that of any call. A call of cargo, nested or not, gets the sccache environment as before.

## The limit of the guard

A nested call that carries neither sign is not known, and it waits as before, for good: one started
by a daemon from inside a job, or one behind a wrapper that clears the environment and closes the
descriptors. No bound was put on the wait. A `heavy` that gives up its place after some seconds
would end the honest waiters too, the builds that queue behind a long job. The rule is the first
defence, and `AGENTS.md` now says it: nothing inside a heavy job calls `heavy` again, and no command
begins `heavy heavy`.

To see the queue: `journalctl -t heavy -f` for the lines as they come, and
`fuser -v /tmp/heavy-build.lock` for who holds the lock and who waits. A waiter whose parent is the
holder is the shape of this incident.

## The checks

`test.sh` tries the guard on a copy of the script whose lock and journal tag are its own
(`t/the-lock`, `heavy-guard-test`), so nothing in it touches the queue of the host. `test.out` is
what it printed: fourteen checks, none failed. The times are those of the copy's calls.

| # | check | result |
|---|---|---|
| 1 | plain: `heavy echo` | runs, and the output is the command's |
| 2 | plain: the `start:` line is in the journal | yes |
| 3 | nested: `heavy heavy echo` | runs at once, 0.02 s |
| 4 | nested: the journal says `nested` | yes |
| 5 | nested through Python's `subprocess`, which closes the descriptors and hands the environment on | runs at once, 0.04 s |
| 6 | nested with the environment cleared (`env -i`): known by the descriptor alone | runs at once, 0.01 s |
| 7 | a nested call that drops both signs: descriptors closed, environment cleared | waited the 4.00 s of the limit, and the journal does not call it nested: the limit, as said |
| 8 | the queue holds: the second of two jobs begins when the first is done | the second waited 2.51 s |
| 9 | a stale `HEAVY_JOB`: a number that is no ancestor of the caller | queues like any call |
| 10 | `HEAVY_JOB` of a live ancestor, set by hand | taken as nested: the variable is `heavy`'s own word |
| 11 | the exit code | the command's: 7 comes back as 7 |
| 12 | `cargo`, not nested | `RUSTC_WRAPPER=sccache`, `SCCACHE_DIR=/var/cache/sccache`, `HEAVY_JOB` set |
| 13 | `cargo`, nested | the same environment |
| 14 | a command that is not cargo | no sccache environment |

On the host, after the install, in the host's own journal (the end of `journal.txt`):
`heavy sh -c 'echo "inside: HEAVY_JOB=$HEAVY_JOB"'` prints the number of its job, and
`heavy heavy echo nested-on-the-host` begins at once, with `(nested in 3379958: no queue)` in the
journal. That was at 21:24:13 UTC.

## Where the script lives

In one place: `/usr/local/bin/heavy` on ai-legion. The rule that names it is in `/root/AGENTS.md`,
the home-level file, which is not in a repository, and no copy of the script was found in
`Amperstrand/ops` (`fad0bf2`). This directory keeps both versions. The install was a rename into
place: the old file moved to `/usr/local/share/heavy/heavy.2026-10-11`, and the new one moved in.

## What is not in it

The guard was not tried through a daemon, `ssh` or `sudo`. Those are the cases where both signs are
lost, and check 7 is that case made by hand. At 21:30 UTC no nested call had run on the host since
the install besides the one made to see it: the lines at the end of `journal.txt` are all of them.
