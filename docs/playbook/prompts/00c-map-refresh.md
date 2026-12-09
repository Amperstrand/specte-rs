# Task: Part 00c: refresh the specte-rs column of the capability map

You are a technical cartographer. The capability map
`/root/rewrite/specte-rs/docs/playbook/capability-map/capability-map.json` (schema 1) was taken on
2026-12-05 at 22:46, while the Rust wallet crate was still being written. The crate is finished
now. Goal of this run, and nothing else: the 28 `specte-rs` implementations of the map re-anchored
to the crate as it is now, and nothing else in the map changed. Start your first reply with the
list of the section headings of this file, in order.

## Reading budget

Read the five items below and then write. At most five reads before the first write; after that,
at most three reads between two writes. No read longer than 120 lines, except of the file you are
editing.

1. `rust/wallet/README.md` in the worktree: the sections "What is verified, and against what",
   "Ledger of known deviations", "Own modules, and why no crate provides them".
2. The first twelve lines of each of the ten files in `rust/wallet/src/` of the worktree.
3. The `specte-rs` implementations of the map, printed by a script, not read by eye.
4. `projects` and the keys of one capability of the map (its structure).
5. `render.py` next to the map: its argument parser.

## Where things are

- Read-only: the worktree `/root/src/worktrees/specte-rs-wallet-core` (branch
  `amperstrand/specter-wallet-core`, commit `b2a2aa6`, nothing committed: the crate is the
  untracked `rust/wallet/`), and `/root/rewrite/specte-rs` (another agent's working tree).
- Your write area: `/tmp/opencode/specter-capmap-refresh/`. Copy `capability-map.json`,
  `render.py` and `worked-examples.json` from
  `/root/rewrite/specte-rs/docs/playbook/capability-map/` into it and work on the copies.
- Nothing is built, installed or run except your own Python scripts (`PYTHONDONTWRITEBYTECODE=1`).
- Append to `PROGRESS.md` in your write area and keep it current.

## What to deliver

1. **The 28 `specte-rs` implementations, re-anchored**, in the copy of the JSON. For each
   capability: `status` (`present`, `partial`, `absent`) and `confidence` (`verified` only when
   your script has seen the line) according to the README's verification table; `summary`; `how`;
   `entry_points` with the path relative to the worktree root (`rust/wallet/src/<module>.rs`),
   the symbol and the line; the tests that cover it (`rust/wallet-vectors/tests/vectors.rs` and
   the kinds of vectors that belong to the capability, with their counts). In `projects`, the
   entry `specte-rs`: commit `b2a2aa6`, and a note that the crate is uncommitted work taken on
   2026-12-06 at the time of the run.
   Capacities the crate does not have stay `absent`; the map's other 84 implementations are not
   touched.
2. **`check_specte_rs.py`**: re-reads the JSON and confirms every specte-rs entry point (the file
   exists under the worktree, the symbol is within three lines of the recorded line), and prints
   the counts. Its output is part of the report.
3. **Proof that nothing else changed**: a comparison of the old and the new JSON with the
   `specte-rs` implementations, `projects.specte-rs` and `generated` taken out; it must come out
   empty. Print the method and the result.
4. **`capability-map.md`**, rendered by `render.py` from the copy; the worked examples are not
   changed.
5. `PROGRESS.md`.

## Limits

- 80 tool steps or 40 minutes, whichever comes first.
- The JSON stays under 150 KB (it is 148,960 bytes). If it would grow, make the notation more
  compact first. Never drop the content of another project.
- A single write over about 10 KB can be truncated by the write tool: write large files in pieces
  of about 10 KB and parse the file after the last piece.
- Keep tool outputs small: `grep -n` with `head`, never a whole file where ten lines will do.
- English only. No commits, no pushes, no pull requests. Do not start, repair or mention
  restoring any CI runner. Do not use the bench. Never kill a process you did not start.
- A note from the supervisor never means stop. Answer it in one or two sentences and keep working;
  never wait for a reply.
- If a premise of this file is false, record it and continue when the deliverables are unchanged;
  stop and report when they are not.
- If your context was compacted, read this file and `PROGRESS.md` again before continuing.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup. Validation contains the counts of the check script and the result of the
nothing-else-changed comparison.
