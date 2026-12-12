# A step judged on what a synchronous console said for it: `--pacing events`

Lane `infra/simulation-first` (#266). A change to how the story tool waits, not to what it
judges: the files that judge (`python/specter_harness/`, the gate) are not touched.

## Question

The story tool waits 0.8 s after every step for a screen that may still be coming, and a step
costs 0.97 s in all (`baseline.md`, section 3). The loopback of `rust/board` answers a line
whole. If a step were judged on what the console said for it, with nothing waited for, would
the verdicts and the traces stay the same, and how much time would it save?

## Method

- **The loopback says it.** Its `!identity` has `"console": "sync"`: every line is answered
  whole, every screen of the answer and its acknowledgement written before the next line is
  read. That was already true; the example now says so.
  `rust/board/tools/test_loopback_line.py` holds the saying against the doing, on the example
  itself: nothing comes after the acknowledgement of a line (a PIN entry, a click, `screen`, a
  request of the host, `!status`, `!fb`), and two lines written one after the other, before a
  word of the answer is read, are answered one whole after the other.
- **The tool uses it.** `tools/run_stories.py --pacing {quiet,events}`. `quiet` is the default
  and is what ran before. With `events` a step takes its screens from the console's trace: what
  was said after the step's command, up to its acknowledgement. The judging is the same code on
  the same screens, with the same cap of 8 screens and the same walk over the screens that come
  later. When a command shows no screen, the screen is asked for as before. After a request of
  the host the tool consumes the acknowledgement that `BoardUSB.query` leaves in the queue, so
  that it cannot end the next request. The summary of a run says under `"pacing"` which one ran.
  `rust/board/tools/loopback_shard.py --pacing` gives the flag to every shard, and the union
  says which the shards ran with.
- **Nothing runs where it cannot hold.** `--pacing events` is refused, with the exit code 2,
  before any story runs: without `--target serial`, or on a device whose `!identity` does not
  say `"console": "sync"` (the firmware of the board does not).
- **A/B.** One binary (sha256 `50ee4b75…b0b5`, built from `main` at `3fc1f68` with the change of
  this directory), run twice: `quiet`, then `events`. The same dealing of the stories (fresh
  directories, no seconds of a run before), the real wallet, four loopbacks for the three
  suites and one for `legacy_v1` and `ways_back_v1`. The verdict of every story compared field
  by field (`ok`, steps passed and total, `errors`, `reason`), and every file of the traces
  compared byte for byte. With `events`, `recorded` on one loopback as well. Read a second
  time on the tree that carries `main` at `e3ea2dd` (#267 merged into the branch, head
  `c62426d`), with the binary of that tree (sha256 `6799f083…eece`).

## Result

**The verdicts are the same, and so is every byte of every trace.**

| | stories | pass | skipped | fail | not judged | traces equal |
|---|---|---|---|---|---|---|
| recorded | 38 | 35 | 3 | 0 | 0 | 38 of 38 |
| edges | 59 | 57 | 2 | 0 | 0 | 59 of 59 |
| wallet_types | 4 | 4 | 0 | 0 | 0 | 4 of 4 |
| legacy_v1 (26 steps of the host) | 29 | 28 | 1 | 0 | 0 | 29 of 29 |
| ways_back_v1 | 13 | 8 | 5 | 0 | 0 | 13 of 13 |

In both pacings. A skipped story is one that needs a card and finds none. Both kinds of trace
files are equal, the `.serial.json` and the `.layout.json`. The numbers are in
`ab-report.json`.

The second read gives the same: the verdicts, and every wall within 0.1 s (`recorded` 86.0 s
against 49.0 s, `legacy_v1` 422.8 s against 214.8 s, the others as in the table). Every file of
the traces of the second read is equal to the one of the first: 286 under `quiet`, 362 under
`events`. The binary of the second read has the change of #267 (a request opened from the card,
in the model); it shows in nothing of these stories.

**It takes about half the time.**

| | quiet | events |
|---|---|---|
| recorded, 4 loopbacks | 86.1 s | 49.0 s |
| edges, 4 loopbacks | 124.1 s | 70.6 s |
| wallet_types, 4 loopbacks | 12.6 s | 7.8 s |
| the three suites, story-seconds | 745.8 | 383.0 |
| legacy_v1, 1 loopback | 422.1 s | 214.8 s |
| ways_back_v1, 1 loopback | 147.9 s | 81.5 s |
| recorded, 1 loopback | 316.1 s * | 178.1 s |

\* Of the baseline (`baseline.md`, section 3: `main` at `c4a912e`), not of this pair.

The line of a story, over the 101 stories of the three suites:

    quiet:   seconds = 0.94 + 0.970 × steps      (mean residual 0.11 s)
    events:  seconds = 0.57 + 0.485 × steps      (mean residual 0.06 s)

**Unit tests.** `tools/test_run_stories.py`: 62 tests (17 new). A device that says its screens
the moment a command is answered (`SaidConsole` refuses any wait), with the requests of the host
going through `BoardUSB` itself: a step judged on what was said with no wait; the trace the one
the waits give; a screen shown ten seconds later is shown with the answer; the screen an action
leaves is the one judged; an action that shows nothing has the screen asked for; the
acknowledgement of one request does not end the next, and without `settled` it does; a request
the device refuses, one whose acknowledgement never comes, one of more screens than one pass
takes; the three suites replayed in `events` on the traces of the board give the verdicts of the
board (96 pass, 5 skipped); `legacy_v1` likewise, its 26 steps of the host included; the two
refusals and the run that follows a console that says it.

`rust/board/tools`: `test_loopback_shard.py` 15 tests (4 new: the pacing to every shard, what
the union says, the flag through `main`), `test_loopback_line.py` 3 (new). Against the binary
built before the change, the two tests of the doing pass and the one of the saying fails with
`KeyError: 'console'`: the loopback was synchronous already, it did not say so.

`tools/test_*.py`: 207 tests in 8 files, OK. `rust/board/tools/test_*.py` at `c62426d`: 177 tests
in 14 files, OK, three skipped for what the host has not: `hwilib` (`test_usb_wire.py`), a Python
with the legacy's `embit` (`test_qr_evidence.py`), the bench host (`test_vcard.py`).
`test_sdhost.py` (9 tests) came with #267.

## What this says

- The 0.8 s wait of a step was hiding most of the other cost. In `quiet` a step is 0.97 s: the
  wait, and 0.17 s in which the console's read cycle happens to end. In `events` nothing is
  waited for and a step is 0.485 s: one read cycle of the console, 0.5 s
  (`python/specter_harness/serial_board.py`, `timeout=0.5`, `ser.read(4096)`), which the
  example answers in under a millisecond.
- So the two changes are worth about half each and ten times together: with a read timeout of
  some milliseconds a step would cost what the device costs. That change is in a file that
  judges the work and needs the owner's word (#266).
- The loopback is the only device that says it today. A board whose firmware answered its
  console line by line could say the same and get the same; until then the tool refuses, and
  the stories on the board run as before.

## Limits

- One host, one day, other lanes building at the same time (load 4 to 5): the walls are of that
  machine. The story-seconds and the laws move less than the walls.
- The loopback only. Nothing ran on a board.
- `events` waits for nothing within a step; the start of a story (wipe, the first screen) and
  the end of it (the close) are still the console's: 0.57 s a story.
- `legacy_v1` and `ways_back_v1` were run on one loopback only. They are the files with steps
  of the host, which is what they are here for.

## Reproduce

    # the loopback for the host
    cd rust/board && cargo build -p specte-device --example loopback --target x86_64-unknown-linux-gnu --release
    # the unit tests
    .venv/bin/python tools/test_run_stories.py
    .venv/bin/python rust/board/tools/test_loopback_line.py
    .venv/bin/python rust/board/tools/test_loopback_shard.py
    # a suite, both ways; --out apart, and empty: a run's seconds file deals the next run's shards
    python3 rust/board/tools/loopback_shard.py --loopback <the example> --spec fa39eb7 --suite all --shards 4 --real --out <dir>/quiet
    python3 rust/board/tools/loopback_shard.py --loopback <the example> --spec fa39eb7 --suite all --shards 4 --real --out <dir>/events --pacing events
    # then compare <dir>/quiet/*/traces with <dir>/events/*/traces

## Next

- The read timeout and the close of the console (`serial_board.py`): proposed with these
  numbers, to be tested in an infrastructure worktree.
- `--pacing events` as the default of the shard tool, once more than the loopback says it.
