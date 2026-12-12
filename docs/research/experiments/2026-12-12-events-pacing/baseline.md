# The baseline of the simulation-first lane (2026-12-12)

The lane (#266) asks where the time of a simulated run goes. Everything below was measured
before any change, on `main` at `c4a912e` with a clean tree, on the build host (20 cores; other
lanes were building at the same time, the load was 4 to 5). The numbers are of that day and of
that machine: measure again before quoting them elsewhere. The raw logs are not in the tree;
every section names the command that gives its numbers.

## 1. The loopback is fast

`cargo build -p specte-device --example loopback --target x86_64-unknown-linux-gnu` in
`rust/board`, through `heavy`, four jobs, sccache, a target directory of this lane alone:

| profile | seconds | sha256 of the example | bytes |
|---|---|---|---|
| debug | 45.5 | `35f4389d…a704` | 94,137,592 |
| release | 91.8 | `9485df0b…9984` | 18,881,400 |

The debug build asked sccache for 110 compiles and got 4 hits: a commit that other lanes had
built on this host was not in their cache (the cache keys depend on the path of the checkout;
IMP-022, #58).

Spoken to over its own stdin and stdout, one line at a time (`subprocess.Popen` of the example,
a line written, the answer read up to its acknowledgement):

| | release | debug |
|---|---|---|
| start to the first screen | 5.0 ms | 29.8 ms |
| a command (`pin`, `click`, `gen_key`) | 0.1 to 0.8 ms | 0.1 to 26.2 ms |
| `done` (the key is made) | 2.3 ms | |
| `!fb` (48 lines) | 0.6 ms | 6.0 ms |

## 2. The console in front of it is slow

The story tool does not speak to the example: it speaks to `loopback_console.py`, over a
pyserial `socket://` URL, through `BoardConsole` (`python/specter_harness/serial_board.py`).
The same commands, timed from `BoardConsole` (release and debug alike):

| | |
|---|---|
| open, boot, wipe | 506 ms |
| every command | 500.4 to 500.6 ms |
| close | 300.1 ms |

pyserial alone over the same socket, asked by hand:

| call | |
|---|---|
| `read(4096)` with the timeout of `BoardConsole` (0.5 s) | 500.6 ms |
| `read_until(b"\n")` | 0.23 ms |
| `read(1)`, then what is waiting | 0.04 ms |
| `close()` | 300.1 ms |

So a command costs 500 ms because the console reads 4096 bytes at a time and waits the whole
timeout for them; the example has answered in under a millisecond. `close()` costs 300 ms
because pyserial's handler sleeps that long after it closed (`serial/urlhandler/`), so that a
server sees the end of the connection before the next one.

## 3. What a story costs

The three suites (101 stories, 671 steps that act, none of them a request of the host), with
the real wallet, on the loopback:

| | wall | story-seconds |
|---|---|---|
| four loopbacks (`loopback_shard.py --shards 4`) | 223.07 s | 745.8 |
| one loopback, `wallet_types` (4 stories) | 40.44 s | |
| one loopback, `recorded` (38 stories) | 316.06 s | |

The 10th of December gave 222 s and 833 s for the same runs
(`docs/research/experiments/2026-12-10-simulated-hardware-first.md`); a week of work on the
device changed nothing here, which is what one expects when the time is not the device's.

Over the 101 stories the time of a story is a line:

    story seconds = 0.93 + 0.970 × (steps that act)

(mean of the residuals 0.11 s). A story costs 0.93 s to begin (wipe, reboot, the first screen)
and 0.97 s a step. Of the 745.8 story-seconds:

| | seconds | share |
|---|---|---|
| the designed wait of a step (0.8 s, the screen may still settle) | 537 | 72 % |
| the read of the console (the 0.5 s cycle of section 2, in phase with the wait) | 114 | 15 % |
| the wipe at the start of a story (0.5 s) | 50 | 7 % |
| the close at the end of a story (0.3 s) | 30 | 4 % |
| the device, the tool, the judging | 15 | 2 % |

The four shards of one suite end within 10 % of each other (`recorded` 73.0, 76.0, 65.2 and
69.2 story-seconds), so the dealing costs about 10 % more; it is the smallest term.

## 4. The journeys

`rust/board/tools/journey.py --real --card`: 14 journeys, all pass; the sum of their seconds
is 5.390 (release) and 9.049 (debug); by hand around the command, 14.1 s and 14.7 s of wall.

## 5. The tests

| | |
|---|---|
| `tools/test_*.py` | 190 tests, OK, 13.5 s |
| `cargo host-test` in `rust/board` | 214 tests; warm 23.3 s, cold 31.8 s (nextest: 15.9 s) |
| slowest of them (nextest) | `specte-device::stories::stories_replay_through_the_session_line_by_line` 15.6 s; `specte-render::screens::every_state_of_the_spec_draws_into_one_sheet` 4.3 s |
| `cargo test -q --no-fail-fast` in `rust` (what the gate runs) | warm 45.8 s, cold 64.4 s |
| `specte-crypto`, the binary of `session_authz` (12 tests) | 21.39 s; 4.05 s and 4.23 s with `CARGO_PROFILE_DEV_OPT_LEVEL=3` (two runs, in a target directory of its own) |

The tests of the crypto crate are slow because the dev profile compiles the C library of
secp256k1 (`secp256k1-sys`) unoptimized. A `[profile.dev.package…]` with an opt-level for that
crate alone would take some 17 s from every gate; it is a change to `rust/Cargo.toml`, measured
but not made here.

## What this says

1. The time of a simulated run is waiting, and most of it is a wait the tool chose (0.8 s a
   step) for a device that shows a screen while it goes on answering. The loopback answers a
   line whole. A step on a synchronous console can be judged on what the console said for it:
   `tools/run_stories.py --pacing events` (`README.md` of this directory).
2. What is left after that is the read of the console: 0.5 s a step, in
   `python/specter_harness/serial_board.py`, a file that judges the work. A smaller read timeout
   there, with partial lines kept together, is the next gain and needs the owner's word.
3. The build is not where the time of a run goes; the cache that misses across checkouts is a
   cost of every lane's first build (IMP-022).
