# Task: repair and isolate the legacy specter-diy test-bed (Part 01)

You are a build engineer. Goal: the three legacy specter-diy test tiers run green, repeatably and
in isolation, from a git worktree, without touching anyone else's checkout.

## Where things are

- Your worktree, already created for you: `/root/src/worktrees/specter-diy-testbed`
  (branch `amperstrand/testbed-isolated-runner`, based on commit `8eab8c3`). Work only here and in
  the scratch directory below.
- Main checkout, read-only for you: `/root/src/specter-diy`. Another lane owns it. Never write,
  stage, stash, check out or run tests there. `git -C /root/src/specter-diy status --porcelain`
  must still show exactly ` M f469-disco` when you finish.
- Prebuilt simulator binaries (not tracked by git): `/root/src/specter-diy/bin/micropython_unix`
  and `/root/src/specter-diy/bin/mpy-cross`. Do not rebuild MicroPython. Copy them into your
  worktree's `bin/` (the directory is gitignored).
- Submodule `f469-disco`: the superproject points at `6388913`. Populate it in your worktree:
  `git -C /root/src/worktrees/specter-diy-testbed submodule update --init --reference /root/src/specter-diy/f469-disco f469-disco`.
  If that needs the network and fails, fall back to a local clone:
  `git clone --shared /root/src/specter-diy/f469-disco /root/src/worktrees/specter-diy-testbed/f469-disco`
  then `git -C .../f469-disco checkout 6388913`.
- Scratch for logs and temp state: `/tmp/opencode/specter-testbed/` (create it). The root
  filesystem has about 12 GB free: stay under 500 MB in total.

## Commands known to work on this tree (run from the worktree)

- MicroPython tier, cwd `test/`: `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ../bin/micropython_unix run_tests.py` (19 tests)
- Native tier, cwd `test/`: `PYTHONDONTWRITEBYTECODE=1 python3 -B run_native_tests.py` (80 tests)
- Integration tier, cwd `test/integration/`: `python3 run_tests.py` (16 tests; broken today, see below)

## What is broken (verified 2026-12-05)

1. `test/integration/run_tests.py` calls `unittest.main('tests')` with `tests` fixed as the module
   and no test names. Invoked bare it runs a single test instead of the suite; given a test name
   on the command line it fails with `AttributeError: module 'tests' has no attribute 'tests'`
   (Python 3.12). Either way the suite does not run. (Correction, 2026-12-05: the first wording of
   this file claimed the `AttributeError` for the bare call. The Part 01 agent showed otherwise and
   reported it instead of working around it.)
2. `test/integration/tests/__init__.py` imports `test_with_rpc`, whose import calls
   `prepare_rpc()`: a live Bitcoin Core regtest node is required even to run `test_basic`.
3. `util/rpc.py` `detect_rpc_confs_via_env()` defaults `BTC_RPC_PROTOCOL` to `https`; the node
   speaks `http`.
4. `test_miniscript` needs `-deprecatedrpc=create_bdb` on Bitcoin Core 27 and older. On Core 28
   and newer that wallet type is gone; the test errors instead of skipping.
5. The simulator binds fixed TCP ports 8787 (GUI) and 8789 (USB host). On this host
   `127.0.0.1:8787` is held by an unrelated service, and the MicroPython unix port silently moves
   to the next free port, so a harness can end up talking to the wrong service.
6. Port 18443 on this host is another project's regtest `bitcoind`. `prepare_rpc()` against it
   would create a wallet and mine 101 blocks in someone else's lab.

## What to deliver

A. Fix the runner: explicit test loading, headless by default, clear errors.
B. An `--isolated` mode (plus a Makefile target) that starts a disposable `bitcoind`
   (`/usr/local/bin/bitcoind`, version 27.1) inside a private network namespace (`unshare -n`, then
   bring `lo` up), with a per-run random RPC password generated at runtime, passed to the tests
   through the existing environment variables. The password is never printed, logged or saved.
   The simulator runs inside the same namespace, so fixed ports never collide. The mode stops
   `bitcoind`, removes its datadir and tears the namespace down on exit, also on Ctrl-C and on
   failure. Pass `-deprecatedrpc=create_bdb` only when the node accepts it.
C. Without `--isolated`, tests that need a node are SKIPPED with a reason, never failed. `test_basic`
   still runs.
D. Fail fast on port confusion: when the simulator is started outside a private namespace, verify
   that the process you started owns the listening socket on each port (map the socket inode from
   `/proc/net/tcp` to the process's fds in `/proc/<pid>/fd`). If not, abort with a clear message.
   Do not change the MicroPython unix port.
E. A short documentation section describing the three tiers, the isolated mode, and the port rule.
   Put it where the repository keeps its test documentation.

Keep the change minimal and in the style of the repository. Do not refactor unrelated code.

## Definition of done (run everything from your worktree and paste the real output)

- MicroPython tier: 19 tests OK.
- Native tier: 80 tests OK.
- Integration tier in isolated mode: 16 tests OK, twice, including two sessions running at the
  same time in separate namespaces.
- Integration tier with no node: `test_basic` passes and the node-dependent tests report
  "skipped" with a reason.
- After everything: no simulator, `bitcoind` or Xvfb process of yours is left, nothing of yours
  listens on 8787 or 8789, the temporary datadir is gone, and the main checkout status is
  unchanged (see above).
- A log of each run under `/tmp/opencode/specter-testbed/`.

## Standing rules

- English only, in files, code comments and the report.
- No commits, no pushes, no pull requests. Leave your changes in the worktree and end with
  `git status --short` and `git diff --stat`.
- Do not start, repair or mention restoring any CI runner. Do not use the bench (no labgrid).
- Never kill a process you did not start. `pgrep -x micropython_unix` can never match: the kernel
  truncates process names to 15 characters. To find simulator processes, match the full command
  line with a pattern that cannot match itself: `ps -eo pid,lstart,args | rg '[m]icropython_unix'`,
  or compare `/proc/<pid>/exe`. Never use `pkill -f` or `pgrep -f` with a self-matching pattern.
- Judge leftovers only by processes you started: record the PID of everything you start and verify
  that exactly those are gone. Pre-existing and not yours: three `bitcoind` in docker containers
  (PIDs 8455, 1157731, 3907755), one `Xvfb` from `xvfb-agent.service` (PID 4053100), three old
  simulator processes from another lane (PIDs 3424507, 3426299, 3456079). Never kill those.
- Do not rebuild the simulator and do not run heavy builds.
- Do not print, log or save RPC credentials.
- If a premise above turns out to be false, stop and report what you found instead of improvising
  around it.

## Report

Your final message uses exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup. Validation contains the real command output, not a summary of it.
