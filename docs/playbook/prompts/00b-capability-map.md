# Task: capability map across wallet projects (Part 00b, sidequest)

You are a technical cartographer. Goal: one machine-readable map that answers, for a list of
capabilities, "where is this done in project X, and how", across four wallet projects. A reader is
an agent that has never seen the code and must answer questions such as "how does SeedSigner sign
a transaction?" with file paths and symbol names. Start your first reply with the list of the
section headings of this file, in order.

## What exists already (read it first; the map links to it, it does not replace it)

- `/root/rewrite/specte-rs/docs/playbook/prior-art.md`: which repositories exist and what they
  provide. Sections 1 and 9.
- `/root/rewrite/specte-rs/port/map.json` and `/root/rewrite/specte-rs/docs/framework.md`: the
  lane's own maps for specter-diy (spec row to Rust module; what generalises to SeedSigner).
- `/root/rewrite/specte-rs/docs/research/wallet-test-vectors.md` section 4.1: the lane's fixed
  list of vector kinds. Use those names for wallet capabilities where they fit.

## Projects (all read-only)

| Key | Where | Language | Notes |
|---|---|---|---|
| `specter-diy` | `/root/src/worktrees/specter-diy-testbed` (commit `8eab8c3`) | Python | the legacy device; vendored `embit` under `f469-disco/libs/common/embit/` |
| `seedsigner` | clone it yourself, see below | Python | a Pi Zero wallet with a camera; the closest relative of the legacy device |
| `specte-rs` | `/root/rewrite/specte-rs` (record `git rev-parse HEAD`) for spec, stories, harness, model; `/root/src/worktrees/specte-rs-wallet-core` for the wallet crate (uncommitted work; say so) | Rust, Python | the rewrite |
| `micronuts` | `/root/src/micronuts` (record `git rev-parse HEAD`) | Rust | firmware for the same board; ecash, not on-chain signing |

Clone SeedSigner once, shallow, into your scratch directory:
`git clone --depth 1 --branch dev https://github.com/SeedSigner/SeedSigner /tmp/opencode/specter-capmap/repos/seedsigner`.
Record the commit hash you got. If the clone fails, record `seedsigner` as "not reached" and
continue with the other three.

## The capability vocabulary (version 1; use these ids exactly)

Wallet: `wallet.mnemonic.generate`, `wallet.mnemonic.restore`, `wallet.seed.storage`,
`wallet.derivation`, `wallet.xpub.export`, `wallet.descriptor.parse`, `wallet.address.derive`,
`wallet.psbt.parse`, `wallet.psbt.sign`, `wallet.psbt.finalize`, `wallet.message.sign`,
`wallet.bip85`, `wallet.wallet_registry`, `wallet.ur`, `wallet.qr_payload`.

Device: `device.boot`, `device.display.render`, `device.ui.navigation`, `device.input`,
`device.qr.acquire`, `device.rng`, `device.storage`, `device.host_link`, `device.smartcard`,
`device.firmware.update`, `device.power`.

Auth: `auth.pin`, `auth.wipe`.

A capability a project does not have is an entry with `"status": "absent"`. A capability you
could not settle is `"status": "not established"` with the reason. Never guess.

## Output (in `/tmp/opencode/specter-capmap/`)

1. `capability-map.json`, schema version 1:
   - top level: `schema`, `generated` (date), `projects` (key, repository url, commit or
     "working tree", language, hardware, licence as stated in the repository, notes);
   - `capabilities`: one object per capability id, with `summary` (one sentence, what the
     capability is) and `implementations`: one object per project that has it;
   - an implementation: `status`, `summary` (one sentence), `how` (two to five sentences: the
     approach, the library, the algorithm, the quirks), `entry_points` (list of path, symbol,
     line), `libraries`, `tests` (paths), `quirks` (list), `confidence` (`verified` when you read
     the code at that place, `claimed` when taken from a document), `same_as` (another project
     it shares code or a library with, and what is shared).
   - One JSON object per line is not required; readable indentation, at most 150 KB.
2. `render.py`, a script with no dependencies that reads the JSON and writes `capability-map.md`:
   first a matrix (capability × project: status and first entry point), then one section per
   capability with the implementations. Run it.
3. At the end of `capability-map.md`, a section "Worked examples" that answers three questions
   from the map alone, each with file paths and symbols: (a) how SeedSigner signs a PSBT;
   (b) how Specter DIY signs a PSBT and where the two differ; (c) which project has the most
   reusable implementation of showing a QR code, and why.
4. `PROGRESS.md`: which capabilities are done for which project, and what is next. Update it after
   every group of capabilities.

## Rules of evidence

- `verified` only after a search confirmed that the symbol exists in that file at that commit.
  Line numbers are allowed only together with the commit.
- Read in bounded chunks: `grep -n` with `head`, never whole files where ten lines will do.
- Every path in the output is relative to the project root as named in the table.
- Nothing is built, installed or run except `git`, `grep`-like searches and `render.py`.
- Nothing is written outside `/tmp/opencode/specter-capmap/`. The four projects stay untouched
  (`git status --short` of the three local trees must be identical before and after; record both).

## Budget

Stop after 150 tool steps or 75 minutes, whichever comes first, write what is done to
`PROGRESS.md`, run `render.py`, and report. A map that covers the wallet capabilities completely
and the device capabilities partly is a good result. Write `capability-map.json` incrementally:
after each group (wallet, device, auth), never only at the end.

## Standing rules

- English only. No commits, no pushes, no pull requests.
- Never kill a process you did not start. Install nothing. Do not start, repair or mention
  restoring any CI runner. Do not use the bench.
- Do not modify anything under `/root/rewrite`, `/root/src`, or the wallet agent's scratch
  `/tmp/opencode/specter-wallet`.
- A note from the supervisor never means stop. Answer it in one or two sentences and keep working;
  never wait for a reply.
- If a premise of this file is false, stop and report what you found.
- If your context was compacted, read this file and `PROGRESS.md` again before continuing.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup. Validation lists: capabilities covered per project, counts of `verified`, `claimed`,
`absent`, `not established`, and the before-and-after `git status` of the three local trees.

---
Executed 2026-12-05 22:15 to 22:51 by agent `capability-cartographer` (36 minutes, 109 of 150
tool steps, read-only). Result in `capability-map/`. All 402 entry points were re-checked by the
supervisor. Two premises of this file were too loose: the status vocabulary says `implemented` in
one place while the agent rightly used `present`, and the 150 KB limit forced the worked examples
into a separate file. For a refresh of one project, run the same task with that project only.
