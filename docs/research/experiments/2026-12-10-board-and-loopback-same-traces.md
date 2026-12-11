# The board and the loopback of the second host give the same traces: 101 stories (#54, #56)

On the same firmware bytes, the three story suites ran twice on 2026-12-10: on the board
`f469-specter-film` (the coordinator's run of 16:24 to 17:01 UTC) and on the loopback of the port
on the second host `ai-legion-small` (the verify job of the Hermes session, 15:50 to 16:06 UTC).
The two runs left one trace per story: every action, and every screen observed after it, with the
volatile text masked. **The 101 traces are equal, step for step: 1,431 steps on each side, 665
actions and 766 screens.**

| suite | stories | steps | actions | screens | traces equal |
|---|---|---|---|---|---|
| `recorded` | 38 | 544 | 253 | 291 | 38 of 38 |
| `edges` | 59 | 819 | 380 | 439 | 59 of 59 |
| `wallet_types` | 4 | 68 | 32 | 36 | 4 of 4 |
| the three | 101 | 1,431 | 665 | 766 | 101 of 101 |

The five stories that stop at a step which needs an SD card are among the 101: both targets
report no card, and their traces are equal up to that step.

## The two sides

| | the board | the loopback of the second host |
|---|---|---|
| what ran | the firmware `specte-board` with the wallet, cross-built for `thumbv7em-none-eabihf` | the crate of the device built for the host, behind the loopback console of the port |
| commit, tree | `eb0d4eb`, `fed37e73c6b4…` | `ce72164`, `ef5ef0920668…` |
| the bytes | `3227c742511eebb5…`, 1,675,644: the file the board was written with, and the image the board says it runs | `61ed6bef36e2e1b5…`, 82,027,560: the binary the job hashed before the suites |
| toolchain | rustc 1.100.1, at fixed paths (`rust/board/tools/build_image.py`) | rustc 1.99.0, on `ai-legion-small` |
| ran | 16:24:06 to 17:01:33 UTC | 15:49:57 to 16:06:01 UTC (the suites: 316 s, 477 s, 40 s) |
| where the files are | the coordinator's scratch `/tmp/opencode/specte-coord/m7-eb0d4eb/` | `/root/handoffs/specte-rs-virt-20261210/evidence/main-ce72164/` (a copy of the second host's; its archive `main-ce72164.tgz`, sha256 `f9d82880f112e789…`) |

The two commits are not one: `eb0d4eb` is `ce72164` and #155. The image of each was built
(`image.json` of both): the same sha256, so the firmware the board ran is the tree of `ce72164`
for everything of the firmware. The loopback is not that image: it is another build, for another
machine and with another toolchain. That is what makes the equality worth a record.

**A limit of the loopback's side, said plainly: its binary is named, its source is not.** The
step of the job that should have built the loopback stopped at its own command line
(`cargo host-run --no-run`, refused by cargo 1.99: `loopback-build rc=1 seconds=0`), and the
suites ran on the binary that was already there. The files of the job say which binary ran, and
not from which source it was built: the commit it checked out is `ce72164`, and that is all.
The script was corrected after that run (`verify-commit.sh` builds the example for the host as a
target; the runs of that host after it say `loopback-build rc=0`), so the next run of the job on
a commit of `main` gives a comparison with both sides pinned. The equality below is between the
board and that binary, `61ed6bef…`.

## How it was read

`trace-ab.json` in the folder of this note is the result of `trace_ab.py` there, run from a
checkout of `main` with the command written in its first lines. For each story it compares the
two files as the runs wrote them (`traces/<story>.serial.json`): are the step lists equal (the
actions and the screens), and what does the comparator of the harness find
(`specter_harness.device.diff_traces`, which reads the screens). Both give nothing to report:
101 step lists equal, 0 screens differing.

**The controls**, on the first story of `recorded` (`crawl.001`), so that a comparator which read
nothing could not pass: another story's trace on the other side gives 15 differences; one button
of one screen changed gives 1; the screens of the menu removed give 61. A changed label of one
action gives none: the comparator of the harness reads the screens and not the actions. That is
why the step lists are compared too, and for that control they differ.

## What it shows, and what it does not

- **It shows** that for these 101 stories the binary of the loopback did what the firmware of
  the board did: the same action is taken at each step, and the screen after it has the same
  class, title, note, buttons, message and labels. The board's side is pinned to its tree; the
  loopback's is pinned to a binary.
- **So the verify job of the second host stands in for the board for the three suites** on a
  commit, in 14 minutes there where the board takes 37, with no hand at the bench: on one tree
  and once, and on the condition that the job builds the binary it hashes (it does since its
  correction). The traces it leaves are compared with the board's by the script of this note.
- **It does not show** what a trace does not carry: the pixels (the traces name screens and
  texts; the pictures of the panel are the journeys' and a hand's), the time, and what the
  console cannot drive (the slide of a finger, #39). It does not cover the journeys, which take
  Bitcoin Core and the host's own requests, nor the table of the host, nor the 31 stories outside
  the three suites (the second host's job did not run them; on the board they ran at 17:20 to
  17:43 UTC, #54).
- The volatile text is masked in both (`<masked>` in place of words, fingerprints, paths): two
  runs that show different words on purpose read the same here.

The read was made once, on one tree. A second tree and its two runs are needed before it is
called a property; the script is there for the next one.

## The second read, with both sides pinned (2026-12-10, read at 20:33 UTC)

The second tree is `ae2c2ac` (#179 on `main`), and this time the loopback was built by the
coordinator on ai-legion, so its source is named as well as its bytes. The script is the same
(`trace_ab.py` in the directory of this note); the result is `trace-ab-pinned.json` beside it.

| | the board | the loopback of the host |
|---|---|---|
| commit | `eb0d4eb` | `ae2c2ac` |
| the bytes | the image `3227c742511eebb5…`, 1,675,644: the file the board was written with | the example `loopback`, sha256 `50eba4ef2dda0662…` |
| ran | the run of 16:11 to 17:01 UTC, read again | 19:26:43 to 19:32:39 UTC (`recorded` 316 s, `wallet_types` 40 s) |
| where the files are | the coordinator's scratch `/tmp/opencode/specte-coord/m7-eb0d4eb/` | `/tmp/opencode/specte-coord/ab/loop-evidence/` |

| suite | stories | steps | actions | screens | traces equal |
|---|---|---|---|---|---|
| `recorded` | 38 | 544 | 253 | 291 | 38 of 38 |
| `edges` | 59 | 819 | 380 | 439 | 59 of 59 |
| `wallet_types` | 4 | 68 | 32 | 36 | 4 of 4 |
| the three | 101 | 1,431 | 665 | 766 | 101 of 101 |

**The second read gives what the first gave: 101 traces equal, and the same counts on each
line.** The controls of the comparator, run on the story `crawl.001`: another story put on the
other side gives 15 steps that differ; one button changed on a screen gives 1; the screens of
the menu removed from one side give 61; one action changed is not seen by the comparator, which
reads screens only (0), and the lists of steps then differ, which the comparator says apart. So
the equality is of what a trace carries, and the comparator does not call equal what is not.

What is still not shown is what the first read did not show: the pixels, the time, the slide of
a finger (#39), the journeys, the table of the host, and the stories outside the three suites.
