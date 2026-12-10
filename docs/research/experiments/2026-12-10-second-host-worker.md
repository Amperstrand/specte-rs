# The second host as a worker: one command, measured (2026-12-10)

Written at 13:15Z by the lane of #127 and #130 (the worktree `specte-rs-mission-hw`): the first
slice of unit 8 of the window of 2026-12-10 (`docs/windows/2026-12-10-completion-window.md`,
"the second host as a deterministic worker, measured"). The tool is
`rust/board/tools/second_host.py`; its tests are `rust/board/tools/test_second_host.py` (16, run
by hand: nothing is sent and nothing is built there). The evidence is in
`/root/evidence/specte-rs/mission-hw/2026-12-10-unit-8-second-host/` on ai-legion.

## Question

Does the second host of the lab, ai-legion-small (16 cores, a plain user that may not make a
mount namespace), build the image of a commit from one command given on ai-legion, and the same
bytes as ai-legion?

## What the command does

1. A bundle of `HEAD` of the checkout goes over ssh: the commit, never the working tree.
2. There the commit is fetched from the bundle and checked out.
3. `cargo fetch --locked` brings the crates of the lock file; the first call of cargo there makes
   rustup install the toolchain of the pin where the pin applies.
4. The container of the box goes there by its id (`docker save` of this host into `docker load`
   of that one) when that host has it not, and is tagged as here: `image.json` names the same box.
5. `build_image.py --check`, then `build_image.py --box docker --no-queue` in a build directory
   that is new (a cold build), with `--expect` passed on.

Each step says on stderr how long it took. Nothing runs there between two commands.

## What was measured (12:58 to 13:10 UTC)

| the step | the first time | after |
|---|---|---|
| the bundle of the commit (5.3 MB), made and sent | 2.1 s | 1.8 s |
| the commit checked out there | 0.6 s | 1.5 s |
| the toolchain of the pin and the crates of the lock | 49.7 s and 14.6 s, two attempts | 0.5 s |
| the box, the image by its id, sent there | 110.7 s | 0.6 s |
| the check of `build_image.py` there | 0.6 s | 0.5 s |
| the build, 4 jobs, a build directory that is new | | 38.7 to 39.2 s |

A build with everything kept is 44 s in all, 39 of them the build. The toolchain was installed in
the first attempt at the crates, which failed after 49.7 s on a fault of the first draft of the
tool (`cargo fetch` has no `-p`); by itself the same install took 38 s on 2026-12-09
(`2026-12-09-reproducible-image.md`).

## What it shows

- `5a200cc` (`main` at the time) built on both hosts gives the image
  `3f259435a22473221e0186b276e7f2d6fcf2a462acf7c85a20511d7f4c56ab8c` (1,619,596 bytes, CRC
  `0xc283e623`) and the ELF `b1f1fd6e5833424436716dad34f3bb83ce9a0e68309d830f6a1d86d9ca1b71ff`:
  on ai-legion in 39.5 s, on ai-legion-small in 39.2 s, the same bytes, and `differs` is 0.
- `cd4e6de` on the second host with `--expect` gives
  `88ac4f67a33152d9db127082e85b5d4ae960980bd40ac77f9596b35383ddd53b` (1,617,932 bytes), the
  image that the board ran for the milestone 1 (`2026-12-10-m1-on-the-image-of-main.md`):
  "the image is the one expected", exit status 0.
- `5a200cc` with the hash of another commit: "the image is not the one expected", and the exit
  status 4.
- The image of `main` changed with its commits after `cd4e6de`: at `5a200cc` it is
  `3f259435…`, not the `88ac4f67…` that the board ran for the milestone 1. The image of
  `5a200cc` ran on no board.

## What the second host keeps

`~/specte-second-host` of the user `ubuntu`: the commits sent and a checkout for each, the home of
cargo with the crates of the lock file, the home of rustup with the toolchain of the pin, the
outputs and one build directory (2.8 GB after three builds). And the container
`specte-image-box:1` in its docker. Both go with `ssh ai-legion-small rm -rf --
specte-second-host` and `ssh ai-legion-small docker rmi specte-image-box:1`.

## What is not in the slice

The queue of jobs that persists, with inputs that cannot change; the manifest of the evidence
(#82); the three pieces of #58 as it is written; a build of anything but the image; a run on the
board.
