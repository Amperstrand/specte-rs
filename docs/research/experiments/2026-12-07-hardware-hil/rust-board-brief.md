# Brief: the Rust port on the STM32F469I-DISCO (session `specte-rs-rust-board`)

Written 2026-12-07 by the coordinating OpenCode session (the one that landed `IMP-021` and
started `specte-hil-spike`). You were started by it, on the owner's words below. Read this file
to the end before the first command. Times in this file are UTC.

## The owner's words (verbatim)

> you are authorized to make changes to any amperstrand repository. the one i care mostly about
> testing today is amperstrand/specter-diy and amperstrand/specte-rs so that they get fully
> tested on stm32f469

And earlier the same day:

> then once that is done, we can do the same with rust. eventually i could hook up two devices
> so that we have one running the old specter-diy and one running the rust port and we could
> quite literally film or watch in real time how the user workflow maps to eachother by running
> the tests in parallel

## What this session is for

Get the Rust port of specte-rs running on the real board, the STM32F469I-DISCO, so that the
same stories that run against the legacy firmware can run against the port on hardware.

There is no board target in the repository today (`rust/Cargo.toml` has the members `model` and
`sim` only). This is the long pole of the day and it will not finish today. Be honest about
that in every report. Two milestones, in this order:

1. **It boots and shows a screen.** A crate in the Rust workspace builds for
   `thumbv7em-none-eabihf`, boots on the board through clocks, SDRAM and display, and draws the
   port's first screen (the one the simulator draws at start) on the panel. Touch is initialized
   and a touch is turned into a pointer event.
2. **The harness can drive it.** The board answers the protocol the harness already uses for
   `rust_sim`, over a serial line, so `SPECTER_TARGET` can point a story at the board.

Stop and write a six-heading report at the end of each milestone, and whenever you are blocked.

## Start from this, not from zero

- `/root/rewrite/specte-rs/docs/playbook/prior-art.md`: the survey "Rust Specter DIY on
  STM32F469I-DISCO (Part 00)". It names what exists and what to adopt:
  - the in-house board support package `embassy-stm32f469i-disco`, revision `1c0dd34`
    (DSI/LTDC display, SDRAM, touch, clocks, USB PHY reset), checked out under
    `/root/.cargo/git/checkouts/embassy-stm32f469i-disco-9caf3071772c1b14/1c0dd34/` (the
    survey calls it `BSP/`);
  - the firmware skeleton to adopt as a template: `/root/src/micronuts/firmware`
    (`src/main.rs:30-128`, `src/hardware_impl.rs`: executor, USB CDC task, heap in SDRAM,
    self-test);
  - `/root/src/ccid-firmware-rs/crates/boards/src/stm32f469.rs`, also proven on this board.
- `/root/rewrite/specte-rs/docs/playbook/prompts/07-board-support.md`, `08-panel-check.md`,
  `11-board-bringup.md`: each is marked "UNDER REVISION, do not run as written" and says it
  must be rewritten against the survey first. The owner's authorization covers `docs/playbook/`,
  so rewrite them against the survey, keep the revision notes truthful, then do the work.
- How the simulator renders and how the harness talks to it: read `rust/sim` and
  `python/specter_harness/` (the target contract is in `python/specter_harness/device.py`).
  The harness has executors `spec`, `rust_sim` and `legacy_sim`; the fourth, `serial`, is
  being built for the legacy firmware by the other session (see below). Agree with its line
  once it exists rather than inventing a second one.
- The Rust targets `thumbv7em-none-eabi` and `thumbv7em-none-eabihf` are installed.

## Where to work

- Your own worktree of specte-rs from `origin/main`: `/root/src/worktrees/specte-rs-rust-board`,
  on a branch you own, for example `rust/board-f469`. Create it yourself
  (`git -C /root/rewrite/specte-rs worktree add ...`); do not work in `/root/rewrite/specte-rs`.
- Every checkout shares one Cargo build directory (`~/.cargo/config.toml`), and two worktrees
  have corrupted each other's artifacts that way. Use a private one for every cargo command:
  `CARGO_TARGET_DIR=/root/.cargo-target-specte-board`.
- Cross builds of embassy and Slint are heavy: run them as `heavy cargo build ...` (one heavy
  job on the host at a time; `journalctl -t heavy -f` to watch).

## The board

- One F469-DISCO is in use for this work, on `ai-legion-small` (the bench host; all physical
  work happens there, never on `ai-legion`). Another F469 on `ai-legion` belongs to the ccid
  project: do not touch it.
- **The board is busy.** The session `specte-hil-spike` is running the legacy firmware and the
  stories on it. Do not flash, reset or open the console of the board until you have a window.
  To get one: finish everything that does not need the board, then stop and ask in your pane
  ("ready for the board: what, how long"). The owner or the coordinating session will answer.
- When you do get the board: the on-board ST-LINK has the serial `066FFF505567494867224125`;
  `openocd`, `st-flash`, `probe-rs` are installed on `ai-legion-small` (check what is there
  before relying on it). Before the first flash of an image that has no backup, take a read-back
  copy and put it under `/opt/bench/backups/`. Leave installed whatever firmware you find, and
  flash only what a test needs: the owner decided today that the board is flashed only as
  needed. `st-flash reset` can leave the core parked at the reset vector after OpenOCD has been
  used; OpenOCD `reset run` is the reliable reset.
- Until you have the board, prove what you can without it: the crate builds for the target,
  `cargo size` and `nm` are sane, and the parts that do not touch hardware are covered by host
  tests. Say in the report what was run on hardware and what was only built.

## Rules that bind you

- Read `/root/AGENTS.md` and the `AGENTS.md` of each repository you touch, first. English
  only. One owner per branch: never commit to a branch someone else owns. No sub-agents.
- The owner's authorization lifts the per-file gates of specte-rs (`rust/`,
  `python/specter_harness/`, `docs/playbook/` and the like) for this work. It does not lift
  these: never weaken a story to make it pass; generated files are regenerated through the
  tools, never edited; logs and build artifacts stay out of the index; no secrets or real keys
  anywhere near a device (test material is synthetic).
- Commit each finished unit on your own branch. Push only to the remote `amperstrand` and open
  a PR with the target named (`gh pr create -R Amperstrand/specte-rs ...`); in other
  repositories named `origin` may be an upstream project (in `specter-diy` it is
  cryptoadvance/specter-diy, which is external): never push there. Do not merge to `main`.
- `tools/gate.sh` is never run in the shared checkout; run it from your worktree with your
  private `CARGO_TARGET_DIR`, and only when your change should keep the gate green.
- Anything you did not start is not yours to kill. That includes two user units of another lane
  on `ai-legion-small`, `f469-campaign.service` and `f469-console.service`.
- Nothing you start may outlive your lane: no systemd units, timers, cron, tmux, `--restart
  always` containers. Take your scratch with you when the lane closes.
- Do not edit `docs/handoff/hermes.md` or `docs/research/experiment-backlog.json` in
  `/root/rewrite/specte-rs`: two other sessions write them. Keep your reports in your own
  worktree under `docs/research/experiments/2026-12-07-hardware-hil/`, named `rust-board-*.md`,
  and list in each report the backlog entries you would add. The coordinating session records
  them.

## What to report

Six headings at every stop: Outcome, State, Validation, Blockers, Next, Cleanup. State what ran
on the board and what was only built. The first report is due when you have read the survey
and the two prior-art trees and know your plan: keep it short, then continue.
