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


## Closeout (2026-12-06T06:38:40+00:00)


Written 2026-12-06T06:38:40+00:00 from live state: ledger, origin/main, the work list.

## Outcome

- units green and merged: 0 []
- units red (branch kept): 0 []
- units parked on provider limits: 0 []

## State

origin/main:
```
a718a43 supervisor: regenerate the port map when it is the only red gate
1346610 supervisor: unattended loop of agent units judged by the gate
794b728 research: cheap-model rewrites behind mechanical gates + migration map (#2)
dd763b6 port map: rows generated from the last gate run; done means proven on every executor (#4)
71c3081 legacy map: the old -> new map of the UX surface, with ported and stubbed status
2ad7616 status: read the gate result line before treating it as a step header
165785b status: close a Robot target when the next step is also one
d8bf1ab gate: judge every Robot target by its final summary; harness: in-place screen updates
```
Full gate: run `tools/status.py` in the repo (last run per target).

## Validation

Every green unit passed the full gate in its worktree before the fast-forward push (spec model, Rust model, rust_sim, legacy firmware) and the validator again after rebase.

## Blockers

- single proof run

## Next

Remaining queue at closeout:
- divergence:crawl.004 (attempt 1)
- divergence:crawl.005 (attempt 1)
- divergence:crawl.007 (attempt 1)
- divergence:crawl.010 (attempt 1)
- divergence:crawl.012 (attempt 1)
- divergence:crawl.013 (attempt 1)
- divergence:crawl.021 (attempt 1)
- divergence:crawl.030 (attempt 1)
- divergence:crawl.037 (attempt 1)
- divergence:crawl.039 (attempt 1)
- divergence:edge.002 (attempt 1)
- divergence:edge.009 (attempt 1)
- divergence:edge.010 (attempt 1)
- divergence:edge.014 (attempt 1)
- divergence:edge.016 (attempt 1)
- divergence:edge.017 (attempt 1)
- divergence:edge.019 (attempt 1)
- divergence:edge.020 (attempt 1)
- divergence:edge.024 (attempt 1)
- divergence:edge.025 (attempt 1)
- divergence:edge.026 (attempt 1)
- divergence:edge.032 (attempt 1)
- divergence:edge.036 (attempt 1)
- divergence:edge.038 (attempt 1)
- divergence:edge.055 (attempt 1)
- divergence:edge.058 (attempt 1)
First steps: `.venv/bin/python tools/status.py`; inspect red branches with `git log --oneline origin/main..agent/<unit>`; re-arm with the systemd-run command in tools/supervisor.py.


## Closeout (2026-12-06T06:54:27+00:00)


Written 2026-12-06T06:54:27+00:00 from live state: ledger, origin/main, the work list.

## Outcome

- units green and merged: 0 []
- units red (branch kept): 1 ['divergence:crawl.004']
- units parked on provider limits: 0 []

## State

origin/main:
```
d074f5a A/B visual report of a story across executors; LVGL recolor is a colour, not text
ad9d33d supervisor: default window 8 hours; the 80-minute rule does not apply to a proof run
a718a43 supervisor: regenerate the port map when it is the only red gate
1346610 supervisor: unattended loop of agent units judged by the gate
794b728 research: cheap-model rewrites behind mechanical gates + migration map (#2)
dd763b6 port map: rows generated from the last gate run; done means proven on every executor (#4)
71c3081 legacy map: the old -> new map of the UX surface, with ported and stubbed status
2ad7616 status: read the gate result line before treating it as a step header
```
Full gate: run `tools/status.py` in the repo (last run per target).

## Validation

Every green unit passed the full gate in its worktree before the fast-forward push (spec model, Rust model, rust_sim, legacy firmware) and the validator again after rebase.

## Blockers

- single proof run

## Next

Remaining queue at closeout:
- divergence:crawl.004 (attempt 2)
- divergence:crawl.005 (attempt 1)
- divergence:crawl.007 (attempt 1)
- divergence:crawl.010 (attempt 1)
- divergence:crawl.012 (attempt 1)
- divergence:crawl.013 (attempt 1)
- divergence:crawl.021 (attempt 1)
- divergence:crawl.030 (attempt 1)
- divergence:crawl.037 (attempt 1)
- divergence:crawl.039 (attempt 1)
- divergence:edge.002 (attempt 1)
- divergence:edge.009 (attempt 1)
- divergence:edge.010 (attempt 1)
- divergence:edge.014 (attempt 1)
- divergence:edge.016 (attempt 1)
- divergence:edge.017 (attempt 1)
- divergence:edge.019 (attempt 1)
- divergence:edge.020 (attempt 1)
- divergence:edge.024 (attempt 1)
- divergence:edge.025 (attempt 1)
- divergence:edge.026 (attempt 1)
- divergence:edge.032 (attempt 1)
- divergence:edge.036 (attempt 1)
- divergence:edge.038 (attempt 1)
- divergence:edge.055 (attempt 1)
- divergence:edge.058 (attempt 1)
First steps: `.venv/bin/python tools/status.py`; inspect red branches with `git log --oneline origin/main..agent/<unit>`; re-arm with the systemd-run command in tools/supervisor.py.

## Armed (2026-12-06T06:58:13Z)

Timer `specte-supervisor.timer` fires at 2026-12-06T07:10:13Z, the service runs `tools/supervisor.py --until 2026-12-06T14:58:13Z --lanes 2` (Restart=on-failure, RuntimeMaxSec=9h). Inside the last 80 minutes of the window no new unit starts. Progress: `build/supervisor/ledger.jsonl`, then `tools/status.py`.

Restarted at 07:1xZ with one lane (`--until 2026-12-06T14:58:13Z --lanes 1`): the account is shared with about eight other active agent streams, so a second lane only adds request-rate deaths. Backoff doubles per lane; agent scopes are stopped when the supervisor stops.

Restarted again at about 07:4xZ: the first real unit was marked red only because both generated maps were stale (one of them by my own earlier spec commit); the supervisor now regenerates the maps and gates again when they are the only red gate, and a retry resumes from the work the previous attempt banked.

## First green unit, then a fault (07:17Z to 07:55Z)

- 07:17Z: `crawl.005` green on attempt 2 (47/47 on spec, rust_sim and the legacy firmware) and
  pushed to main (`b46ee58`): the merge path is proven. The fix mirrors a legacy quirk: confirming
  the USB or SD host settings ends in the "Something unexpected happened..." alert, not "Success!".
- 07:27Z: the supervisor banked that unit with `git add -A`, which captured the worktree's `.venv`
  link and pushed it to main. Every later worktree inherited it as a self-referencing loop, setup
  failed for each unit, and ten units were marked stuck in thirty seconds. Syncing the main
  checkout deleted the real virtualenv under the link. Service stopped at 07:28:30Z.
- 07:30Z to 07:53Z, on main as `892e601`: link removed from the tree, virtualenv rebuilt from
  the new `requirements.txt`, supervisor refuses symlinks and paths outside the allowed prefixes,
  infrastructure failures never count as attempts, stories reconciled by hand.
- 07:53Z: restarted with one lane; first unit `crawl.007`.

State at 07:55Z: gate suite 48 stories, edge stories 48, 96 replay in both models, work list 19
recorded paths, port map 73 of 144 rows done, 4 of 23 templates fully drawn by the Slint window.


## Closeout (2026-12-06T14:00:21+00:00)


Written 2026-12-06T14:00:21+00:00 from live state: ledger, origin/main, the work list.

## Outcome

- units green and merged: 17 ['divergence:crawl.007', 'divergence:crawl.010', 'divergence:crawl.012', 'divergence:crawl.013', 'divergence:crawl.030', 'divergence:crawl.037', 'divergence:crawl.039', 'divergence:edge.019', 'divergence:edge.024', 'divergence:edge.036', 'divergence:edge.038', 'widget:host_settings', 'widget:mnemonic_new', 'widget:numeric_input', 'widget:pin', 'widget:wallet_address', 'widget:xpub']
- units red (branch kept): 2 ['divergence:crawl.010', 'widget:host_settings']
- units parked on provider limits: 1 ['widget:numeric_input']

## State

origin/main:
```
76d2683 agent: widget:xpub (attempt 1)
3009a11 agent: widget:wallet_address (attempt 1)
0b0dac1 agent: widget:pin (attempt 1)
8c60cd2 agent: widget:numeric_input (attempt 1)
fa01f3e agent: widget:mnemonic_new (attempt 1)
63c4e64 agent: widget:host_settings (attempt 3)
c525e7b agent: divergence:edge.038 (attempt 1)
ee82575 supervisor: recorded stories that replay after the latest spec fixes (+0 on this base)
```
Full gate: run `tools/status.py` in the repo (last run per target).

## Validation

Every green unit passed the full gate in its worktree before the fast-forward push (spec model, Rust model, rust_sim, legacy firmware) and the validator again after rebase.

## Blockers

- window ended

## Next

Remaining queue at closeout:
- widget:bip85_mnemonic (attempt 1)
- widget:input (attempt 1)
- widget:mnemonic_recover (attempt 1)
- widget:progress (attempt 1)
- widget:qr_alert (attempt 1)
- widget:transaction (attempt 1)
- widget:derivation_input (attempt 1)
- widget:wallet_confirm (attempt 1)
- widget:exit_dialog (attempt 1)
- widget:mnemonic (attempt 1)
- widget:mnemonic_export (attempt 1)
- widget:mnemonic_prompt (attempt 1)
- widget:qr_with_sd (attempt 1)
First steps: `.venv/bin/python tools/status.py`; inspect red branches with `git log --oneline origin/main..agent/<unit>`; re-arm with the systemd-run command in tools/supervisor.py.
