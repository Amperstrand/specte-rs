# The board's morning on the host in four minutes: simulated hardware first

**Session:** the Hermes session, the host-only lane of the window of 2026-12-10 (#136 to #138).
**Status:** measured on 2026-12-10: on the loopback at `f22a51d`, with the real wallet behind the
model's `Crypto` seam; on the board at `3cf5861`, from the run of the coordinator
(`/tmp/opencode/specte-coord/m3-3cf5861/suites.txt`, 12:34Z to 13:12Z).
**Questions:** how much of what the board did this morning can the host do, in what time, and
what is left for the board?

## Short answer

Everything the board ran for milestone 1 and for the story suites of milestone 2 runs on the
host, against an image of `main`, with the same result: the twelve journeys (12 of 12 pass)
and the three story suites (101 stories: 96 pass, 5 skipped, 0 fail). On the board that is
8 minutes 30 seconds and 37 minutes 36 seconds (`docs/windows/2026-12-10-completion-window.md`
rounds the second to 38 minutes); on the host it was 14 seconds and 222 seconds. The seat of
the board is the bottleneck of the window, and most of what waits for it does not need it.

## What was measured

| Run | On the board | On one loopback | On four loopbacks |
|---|---|---|---|
| The twelve journeys (`rust/board/tools/journey.py`) | 8 min 30 s | 14 s, 12 pass | not sharded |
| Recorded suite, 38 stories | 850 s | 316 s | 86 s |
| Edge suite, 59 stories | 1,299 s | 477 s | 124 s |
| Wallet types suite, 4 stories | 107 s | 40 s | 12 s |
| The three suites together, 101 stories | 2,256 s | 833 s (13 min 53 s) | 222 s |

Both loopback columns are the same image and the same stories: one loopback took 3.8 times the
time of four, and the board ten times.

The three suites gave 96 pass, 5 skipped, 0 fail, 0 not judged on the board, on one loopback
and on four loopbacks. The five skipped are the stories whose step needs an SD card (#136).

The commands, in a checkout of `f22a51d` with the venv of `requirements.txt`:

```
tools/netns-exec .venv/bin/python rust/board/tools/journey.py --loopback --real --out build/journey-loopback
python3 rust/board/tools/loopback_shard.py --loopback <the example built for the host> \
    --spec 8eab8c3 --shards 4 --real --out build/shards
```

The journeys ran from 14:10:24Z to 14:10:38Z; the three suites on four loopbacks from
14:01:56Z to 14:05:39Z; the three suites one after the other on one loopback from 14:17:18Z
to 14:31:15Z.

## Why the loopback is faster, and why four are four times faster

- The loopback is the port's own device crate compiled for the host. It is the source of the
  firmware, not the binary of the board: no boot, no flash, a console over a socket and a
  framebuffer read from memory.
- A story's time is pacing: the waits that its steps and the animations of the UI have, not
  computing. The 101 stories took 829 s of their own on the board (315, 474 and 40) and 745 s
  on one loopback (283, 427 and 35), 3.8 to 13.8 s a story. What the board adds is around the
  stories: every story begins with the data of the device erased and a reboot (`--wipe` of
  `tools/run_stories.py`), which is 14 s a story on the board (850 s for the recorded suite
  against 315 s of stories) and under 1 s on the loopback (316 s against 283 s).
- The recorded suite took 316 s on one loopback at `cd4e6de` this morning (06:49:52Z to
  06:55:08Z) and 316 s at `f22a51d`: the same waits, to the second, on another image.
- A story is no faster on one loopback than on the board, and the stories are independent: so
  the gain of the loopback is in what is around a story, and the gain of four loopbacks is in
  running four stories at once, each on a device of its own.
- The journeys are the other case, where it is computing: the journey of the 24 words took
  42.3 s on the board (`hw_worker.log`) and 0.3 s on the loopback, and the twelve took
  8 minutes 30 seconds on the board and 14 s on the loopback.
- The shards are dealt by the time a story took at the run before, when there is one (a file
  of seconds is written beside the result), else in the order of the suite.

## The tool, and what it does not do

`rust/board/tools/loopback_shard.py` starts one loopback behind the console tool for every
shard, gives every shard its story ids, runs the story tool once per shard and stops the
loopbacks. It judges nothing: what comes out is what the story tool judged. A shard whose story
tool ends non-zero, or a story missing from the union, fails the run. Its 11 unit tests need no
loopback (`rust/board/tools/test_loopback_shard.py`).

## Pitfalls met on the way (none is a defect of the port)

1. The default target of the crate is the board's. `cargo build -p specte-device --example
   loopback`, without `--target`, fails with 48 errors that look like a broken tree (no
   standard library, no allocator). `cargo host-run`, or an explicit
   `--target x86_64-unknown-linux-gnu`, is right. For a minute I took the failure for a
   regression of main.
2. The gate builds neither the example nor the tools of the loopback: a tree whose virtual
   board does not build can pass the gate. At `f22a51d` it builds. A leg of the gate that
   builds it is a change to `tools/gate.sh`, a file that judges the work: the owner's word.
3. A unit test of mine started the real console tool and, failing, left it running. It was
   stopped by hand; the test now stops what it starts.

## What simulated hardware does not stand in for

Flash, the chip, the screen, the slot of the SD card, the reader, the USB and the serial line,
boot, power: milestone 3 keeps the board. The board is also where a seam that the loopback
stands in for is told from one that works: the loopback proves the logic of the port and the
wallet behind it, not the hardware.

## What follows (for the coordinator; none of it is done here)

1. Between wakes, the journeys and the three suites on four loopbacks are a pass of the
   acceptance of milestone 2 in under four minutes, with no seat. The board would then run once
   at the end of a stretch of merges, not after each one.
2. The legs of the gate on the simulators (`rust_sim`, `legacy_sim`: 71 tests each) can be
   sharded the same way. Not measured.
3. The journeys can run more than one at a time (each needs a loopback and a Bitcoin Core of
   its own, in a netns of its own). At 14 s there is little to gain until the probes and the
   stories run together.
4. The second host (#159) can take shards off the bench host: the loopback is a binary of the
   architecture of the host. Not measured.
5. The five stories that wait for an SD card pass on the loopback with a storage seam over a
   FAT image (#136); that is storage logic on simulated hardware, not a screen that says the
   card is there.
