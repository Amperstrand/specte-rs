# The console of the harness: a line in hand 10 ms after it came, not half a second

Lane `infra/simulation-first` (#266), entry IMP-050. **A change to a file that judges the work**
(`python/specter_harness/serial_board.py`): it needs the owner's word (D1). The change is one
constant and a comment; the reader is not touched.

## Question

With `--pacing events` (#269) a step waits for nothing, and still costs 0.485 s: one read cycle of
the console. `BoardConsole` opens the port with `timeout=0.5`, and its reader asks `ser.read(4096)`.
A read of pyserial returns when the bytes asked for have come, or when the timeout is over: the
loopback answers a line of two hundred bytes in under a millisecond, and the reader hands it over
half a second later. What does a shorter timeout of the port change, and what does it cost?

## Method

- **The change.** `timeout=0.01` in `BoardConsole.__init__`, where it was `0.5`, and a comment of
  five lines. Nothing else in the file: the reader still asks `ser.read(4096)` and joins in
  `_read_console` the pieces of a line that come in more reads than one.
- **Tried, and dropped.** To ask one byte, then what is waiting (`ser.in_waiting`): an answer in
  0.19 ms, but pyserial's handler of `socket://` says 0 or 1 there (a flag, not a count), so the
  port was read a byte at a time and a dump came at 0.2 MB/s (12.8 s for 2.05 MB), where the reader
  of main takes 99 MB/s. A framebuffer dump must not pay for a quick answer.
- **Unit tests over a socket of this host.** `tools/test_serial_board.py`: a server answers the
  lines of the console tool as a board does (one line for one, in pieces, several in one write, a
  long one, two megabytes), and the real `BoardConsole` reads it over `socket://127.0.0.1:<port>`.
- **A/B on the loopback.** One binary (sha256 `aa7fa545…916d`, built from `main` at `e003f7a`; the
  change is not in Rust), run with the file of `main` (V0, `e295a8f8`) and with the change (V1,
  `d192d4e4`), each with `--pacing events` and with the default, `quiet`. The same dealing of the
  stories (fresh directories, no seconds of a run before), the real wallet, four loopbacks for the
  three suites and one for `legacy_v1` and `ways_back_v1`; with `events`, `recorded` on one loopback
  as well. The verdict of every story compared field by field (`ok`, steps passed and total,
  `errors`, `reason`), every file of the traces compared byte for byte.
- **The run of tier C** (#311): `rust/board/tools/loopback_shadow.py`, every story file, the real
  wallet, a fresh FAT card image in every device, `--pacing events`, four loopbacks a file, on the
  file of `main` and on the change; the same comparisons.
- **The port alone.** With the reader of `main` and four timeouts of the port: the time of an
  answer, the time of 2.05 MB in 1000 lines, and the CPU of the reader when nothing comes.

## Result

**The verdicts are the same, and so is every byte of every trace, in both pacings.**

With `events`, V1 against V0:

| | stories | pass | skipped | fail | not judged | verdicts equal | traces equal, `.serial` | traces equal, `.layout` |
|---|---|---|---|---|---|---|---|---|
| recorded, 4 loopbacks | 38 | 35 | 3 | 0 | 0 | yes | 38 of 38 | 38 of 38 |
| edges, 4 loopbacks | 59 | 57 | 2 | 0 | 0 | yes | 59 of 59 | 59 of 59 |
| wallet_types, 4 loopbacks | 4 | 4 | 0 | 0 | 0 | yes | 4 of 4 | 4 of 4 |
| legacy_v1, 1 loopback | 29 | 28 | 1 | 0 | 0 | yes | 29 of 29 | 29 of 29 |
| ways_back_v1, 1 loopback | 13 | 8 | 5 | 0 | 0 | yes | 13 of 13 | 13 of 13 |
| recorded, 1 loopback | 38 | 35 | 3 | 0 | 0 | yes | 38 of 38 | 38 of 38 |

With `quiet`, the default:

| | stories | pass | skipped | fail | not judged | verdicts equal | traces equal, `.serial` | traces equal, `.layout` |
|---|---|---|---|---|---|---|---|---|
| recorded, 4 loopbacks | 38 | 35 | 3 | 0 | 0 | yes | 38 of 38 | 38 of 38 |
| edges, 4 loopbacks | 59 | 57 | 2 | 0 | 0 | yes | 59 of 59 | 59 of 59 |
| wallet_types, 4 loopbacks | 4 | 4 | 0 | 0 | 0 | yes | 4 of 4 | 4 of 4 |
| legacy_v1, 1 loopback | 29 | 28 | 1 | 0 | 0 | yes | 29 of 29 | 29 of 29 |
| ways_back_v1, 1 loopback | 13 | 8 | 5 | 0 | 0 | yes | 13 of 13 | 13 of 13 |

A skipped story is one that needs a card and finds none. Both kinds of trace files are compared byte
for byte. The numbers are in `ab-report.json`.

**With `events` a step costs what the device costs.**

| | V0: the file of `main` | V1: the change | story-seconds, V0 → V1 | steps |
|---|---|---|---|---|
| recorded, 4 loopbacks | 49.1 s | 5.1 s | 145.5 → 3.9 | 256 |
| edges, 4 loopbacks | 70.7 s | 7.3 s | 219.5 → 6.1 | 383 |
| wallet_types, 4 loopbacks | 7.9 s | 1.2 s | 18.0 → 0.6 | 32 |
| legacy_v1, 1 loopback | 216.8 s | 18.8 s | 191.3 → 8.8 | 501 |
| ways_back_v1, 1 loopback | 81.4 s | 7.3 s | 69.0 → 2.3 | 142 |
| recorded, 1 loopback | 178.4 s | 17.5 s | 145.6 → 4.2 | 256 |

The three suites: 383.0 → 10.6 story-seconds. The line of a story, over the 101 stories that passed
of the three suites:

    V0:  seconds = 0.57 + 0.485 × steps      (mean residual 0.06 s)
    V1:  seconds = 0.08 + 0.004 × steps      (mean residual 0.01 s)

**The default judges the same, and ends sooner.**

| | V0: the file of `main` | V1: the change | story-seconds, V0 → V1 |
|---|---|---|---|
| recorded, 4 loopbacks | 86.3 s | 59.3 s | 283.4 → 206.2 |
| edges, 4 loopbacks | 124.2 s | 85.4 s | 427.2 → 309.9 |
| wallet_types, 4 loopbacks | 12.7 s | 8.4 s | 35.2 → 26.0 |
| legacy_v1, 1 loopback | 422.5 s | 320.0 s | 396.5 → 309.5 |
| ways_back_v1, 1 loopback | 148.4 s | 106.6 s | 135.9 → 101.3 |

The three suites: 745.8 → 542.1 story-seconds. The line of a story, over the same 101 stories:

    V0:  seconds = 0.94 + 0.970 × steps      (mean residual 0.11 s)
    V1:  seconds = 0.21 + 0.776 × steps      (mean residual 0.09 s)

**Every story, with a card in every device, is judged the same.**

The run of tier C as #311 recorded it, on the file of `main` and on the change:

| | stories | pass | skipped | fail | wall, V0 → V1 | story-seconds, V0 → V1 | traces equal, both kinds |
|---|---|---|---|---|---|---|---|
| `recorded.json` | 38 | 38 | 0 | 0 | 49.7 s → 5.0 s | 147.0 → 3.8 | 76 of 76 |
| `recorded_edges.json` | 59 | 59 | 0 | 0 | 70.6 s → 7.1 s | 221.0 → 5.9 | 118 of 118 |
| `wallet_types_v1.json` | 4 | 4 | 0 | 0 | 7.8 s → 0.9 s | 18.0 → 0.4 | 8 of 8 |
| `ways_back_v1.json` | 13 | 13 | 0 | 0 | 28.7 s → 2.5 s | 77.5 → 2.0 | 26 of 26 |
| `legacy_v1.json` | 29 | 29 | 0 | 0 | 69.5 s → 5.8 s | 191.9 → 6.7 | 58 of 58 |
| `divergences_v1.json` | 6 | 6 | 0 | 0 | 16.1 s → 1.4 s | 34.5 → 0.8 | 12 of 12 |
| `qr_payloads_v1.json` | 19 | 19 | 0 | 0 | 36.5 s → 2.9 s | 111.0 → 2.6 | 38 of 38 |
| `research.json` | 1 | 1 | 0 | 0 | 65.3 s → 2.1 s | 62.6 → 1.3 | 2 of 2 |
| all | 169 | 169 | 0 | 0 | 345.3 s → 28.7 s | 863.5 → 23.5 | 338 of 338 |

The verdict of every story is equal in every file. The stories with a step of the card, which the
A/B above had to skip for want of one, ran and passed on both sides.

**The port.** The reader of `main` over a socket of this host, for four timeouts of the port:

| timeout of the port | an answer, median | the slowest of the answers | 2.05 MB in 1000 lines | a reader when nothing comes |
|---|---|---|---|---|
| 0.5 s | 500.49 ms | 500.61 ms | 0.02 s (103 MB/s) | 0.06 % of a core |
| 0.02 s | 20.13 ms | 21.62 ms | 0.02 s (99 MB/s) | 0.45 % of a core |
| 0.01 s | 10.13 ms | 11.55 ms | 0.02 s (110 MB/s) | 0.68 % of a core |
| 0.005 s | 5.12 ms | 8.36 ms | 0.02 s (99 MB/s) | 1.40 % of a core |

The slowest answer is the slowest of 60 at 0.5 s and of 300 at the others.

**Unit tests.** `tools/test_serial_board.py`: 14 tests. On the file of `main` 12 pass and the 2 of
time fail (an answer 0.5006 s, a hundred answers 50.37 s); with the change 14 pass. They hold: an
answer in hand in a fifth of a second; a hundred answers in three seconds; two megabytes in lines of
two kilobytes in a second; a line sent in pieces is one line, and one that comes a byte at a time;
lines sent in one write are one line each; a line longer than a read of the port; a part of the
framebuffer goes to the events and to no log; a line that is not JSON, and one that is bad JSON;
numbers that start again are numbered on; nothing sent is nothing handed over; a wait for what never
comes ends with its timeout; the close ends the reader at once and without an error.

`tools/test_*.py` with the change: 270 tests in 11 files, all OK (`test_serial_board.py` included).

## What this says

- With `events`, what was left of a step was the timeout of the port: 0.485 s a step, now 0.004 s.
  What is left of a story is 0.08 s: the wipe and the first screen, and what the steps of the host
  cost.
- The default does not change in what it judges, and it ends sooner. The first screen of a step came
  up to half a second late, and the wait of 0.8 s began when it was seen; the start of a story was a
  read cycle too.
- The reader wakes 50 times as often when nothing comes and costs 0.68 % of a core a console, where
  it was 0.06 %. A line comes in as many reads as the wire takes to send it in slices of 10 ms:
  joined by the reader, as the pieces of a line always were.
- 0.01 s and not less: an answer in 10 ms is a fiftieth of what it was, and the reader costs less
  than a hundredth of a core. At 0.005 s an answer gains 5 ms more, and the reader costs twice that.
- For other lanes nothing changes: no flag, no default. `--pacing events` still needs a console that
  says it is synchronous (`"console": "sync"` in `!identity`).
- For the gate (#317): its step of the loopback is that run of every story with a card in every
  device. By hand here, with four loopbacks: 345 s on the file of `main`, 29 s with the change, of
  900 s allowed.

## Limits

- One host, one day, other lanes building at the same time (load 9 to 18 at the starts of the arms):
  the walls are of that machine. The story-seconds and the lines move less than the walls.
- The loopback only. Nothing ran on a board: its console is a serial server (rfc2217), its bytes may
  come apart, and a line at 115200 baud takes 26 ms for three hundred bytes, three reads. The test
  of a line in pieces and of a line a byte at a time is what stands for it here.
- The handler of rfc2217 (the serial server of the bench) was not exercised: no such server on this
  host. It is the reader of this file over that handler, whose read takes the pieces its thread
  received, up to the bytes asked for or the timeout.
- The close is as it was: pyserial's handler of sockets sleeps 0.3 s before the next connection may
  come ("in case of quick reconnects"), once a console.
- Not run by the lane: the gate and its legs, the coordinator's. Since #317 the gate, in mode `all`,
  replays every story of the generated suites on the loopback through this console
  (`loopback_shadow.py`, `--pacing events`, a card in every device, 900 s allowed). That run was
  made by hand here on both files instead: the table above. The three executors of the gate do not
  go through this console.

## Reproduce

    # the loopback for the host
    cd rust/board && cargo build -p specte-device --example loopback --target x86_64-unknown-linux-gnu --release
    # the unit tests: the two of time fail on the file of main, and pass with the change
    .venv/bin/python tools/test_serial_board.py
    # the three suites with events, on the file of main and then on the change; --out apart and empty
    python3 rust/board/tools/loopback_shard.py --loopback <the example> --spec fa39eb7 --suite all --shards 4 --real --pacing events --out <dir>/before
    python3 rust/board/tools/loopback_shard.py --loopback <the example> --spec fa39eb7 --suite all --shards 4 --real --pacing events --out <dir>/after
    # then compare <dir>/before/*/traces with <dir>/after/*/traces; without --pacing events, the default
    # every story with a card in every device, the run of tier C, before and after the change
    .venv/bin/python rust/board/tools/sdcard.py make <dir>/card.img --size 8
    .venv/bin/python rust/board/tools/loopback_shadow.py --loopback <the example> --sd <dir>/card.img --port-map port/map.json --shards 4 --pacing events --out <dir>/tierc-before
    .venv/bin/python rust/board/tools/loopback_shadow.py --loopback <the example> --sd <dir>/card.img --port-map port/map.json --shards 4 --pacing events --out <dir>/tierc-after

## Next

- The owner's word on the constant (D1), and a run on the board: the same stories there, with the
  traces compared, are what the loopback cannot say.
- The close of the console (0.3 s a console in pyserial's handler of sockets): worth a word only if
  consoles come and go by the hundred.
