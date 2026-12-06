# Unattended window: 2026-12-06 (specte-rs)

Written 2026-12-06T06:36:30Z (clock read in the same call that wrote this file).

## Mission

Drain the work list of the spec with agent lanes while every gate stays green on
main: the 26 recorded paths the spec model does not reproduce, then the screen
templates whose widget types the Slint port does not render yet.

## State at open (verified)

- origin/main at open: `794b728 research: cheap-model rewrites behind mechanical gates + migration map (#2)` (three commits of the rewrite-harness lane landed
  right before the window: cheap-model rewrites behind gates, generated port map, legacy map).

## Decisions (owner, at grant time)

- Green units land as a fast-forward push to main.
- Progress is reported by build/supervisor/ledger.jsonl and tools/status.py only.
- After the work list: render the pending widget types (keypad, mnemonic table,
  switch), not Krux yet.
- Two agent lanes, staggered by 90 seconds.

## The loop (tools/supervisor.py)

One unit = one worktree (branch agent/<unit> from origin/main) + one bounded
opencode run with docs/prompts/supervisor-brief.md + the full gate in the
worktree. Green: rebase onto origin/main, validator and cargo test again,
push to main, worktree and branch removed, ledger row "green" with the commit.
Red: branch kept, row "red" with the gate summary; three attempts, then "stuck".
Provider usage limit: no dispatches for 60 minutes (build/supervisor/park_until).
Request rate limit: the lane waits 10 minutes. After a green divergence unit the
recorded stories are regenerated from the crawl recording on a clean checkout,
so paths that now replay join the suite.

Inside the last 80 minutes no new unit starts. At the end: build/supervisor/closeout.md.

## Wake protocol

Nothing polls. A wake (yours or a sibling's) reads, in this order:
1. build/supervisor/ledger.jsonl (last rows) and build/supervisor/closeout.md
2. tools/status.py
3. git log origin/main, git worktree list, git branch --list 'agent/*'
then acts: bank anything finished on disk, inspect red branches with
git log --oneline origin/main..agent/<unit>, re-arm with the systemd-run command
in tools/supervisor.py if the window is still open.

## Owner-gated (parked)

- Publishing the repo, licensing text, hardware target.
- Anything that needs the smartcard, SD card or camera fixtures.
