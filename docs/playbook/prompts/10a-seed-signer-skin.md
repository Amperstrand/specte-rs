# Task: Part 10a: SeedSigner's behaviour as data, and whether the lane's spec vocabulary can carry it

You are a technical cartographer and protocol analyst. The project has decided (D15 in
`/root/rewrite/specte-rs/docs/playbook/reasoning.md`): one Rust core, several skins. Specter DIY
is the first skin, written as data in the specte-rs lane's spec. SeedSigner is to be the second.
Goal of this run, and nothing else: SeedSigner's real behaviour turned into data by script, a
draft of that data in the lane's vocabulary, and a verdict with evidence on both sides: what fits
unchanged, what needs an addition to the vocabulary, what would force a change of the core. This
run measures; it does not build. Start your first reply with the list of the section headings of
this file, in order.

## Inputs, all read-only

- SeedSigner source: `/tmp/opencode/specter-capmap/repos/seedsigner` (branch `dev`, commit
  `de8de4f`). Relevant: `src/seedsigner/controller.py`, `src/seedsigner/views/*.py` (8 files,
  124 View classes), `src/seedsigner/gui/screens/*.py` (56 Screen classes),
  `src/seedsigner/models/*.py`, `src/seedsigner/helpers/*.py`, `src/seedsigner/hardware/*.py`.
- The lane's spec vocabulary: `/root/rewrite/specte-rs/spec/`:
  `theme.json` (`$comment`, `legacy_commit`, `display`, `colors`, `network_colors`, `fonts`,
  `styles`, `layout`, `lvgl_symbols`, `back_button`);
  `screens.json` (`screen_base` with `legacy_class`, `module`, `widgets`, `result`; 23 `screens`,
  each with `legacy_class`, `module`, `base`, `purpose`, `widgets`, `result`, `inputs`, `source`);
  `menus.json` (22 `menus`, each with `title`, `note`, `source`, `items`, `back`);
  `flows/{core,host,keys,wallets}.json` (`id`, `states` with `screen`, `menu`, `source`;
  `transitions` with `from`, `do`, `arg`, `to`, `source`);
  `stories/{legacy_v1,recorded,recorded_edges}.json` (`stories`, each with `id`, `title`, `tags`,
  `setup`, `steps`); `legacy-map.json`; `legacy/inventory.json` (77 `modules`, each with `path`,
  `lines`, `classes`, `functions`, `gui_calls`); `legacy/strings.json`.
  The model that replays stories: `python/specter_harness/spec.py`; the validator:
  `tools/validate_spec.py`. What the lane itself says generalises: `docs/framework.md`,
  `docs/parity.md`.
- The capability map: `/root/rewrite/specte-rs/docs/playbook/capability-map/capability-map.md`.
  Its worked example "(a) How does SeedSigner sign a PSBT?" names the views, screens and lines of
  that journey; start there.
- A map of a tree that another agent is editing is a snapshot: the wallet crate in
  `/root/src/worktrees/specte-rs-wallet-core` is being edited by another agent. Do not read it.

## Reading budget

Read, then write. At most ten reads before the first write, each of at most 150 lines, except:
one whole flow file, the first screen of `screens.json`, and up to 300 lines of
`python/specter_harness/spec.py`. SeedSigner is not read file by file: it is crawled by the
script you write (Python `ast`; SeedSigner is never imported, nothing of it is executed). After
the first write, at most three reads between two writes.

## Deliverables, all in `/tmp/opencode/specter-seed-signer/`

1. `crawl_seed_signer.py`: the crawler (standard library only, run with
   `PYTHONDONTWRITEBYTECODE=1 python3 -B crawl_seed_signer.py`). It writes:
2. `seed-signer-inventory.json`, modelled on the lane's `legacy/inventory.json`: `source` (repo,
   commit, branch), `module_count`, `class_count`, `function_count`, `navigation_call_count`,
   `modules`: for every file of the five directories: `path`, `lines`, `classes` with their base
   classes, `functions`, and the calls that navigate or draw (with line numbers).
3. `seed-signer-strings.json`, modelled on the lane's `legacy/strings.json`: every user-visible
   string with file and line (screen titles, body texts, footer and button labels, menu labels).
4. `seed-signer-navigation.json`: the navigation graph. For every View: the destinations its code
   can reach (the transition calls it makes and what they target), each with file and line;
   back edges and cycles marked as such.
5. `seed-signer-screens.json`: a draft of SeedSigner's screens in the lane's `screens.json`
   schema, as a standalone file with `screen_base` and `screens`, the keys exactly as in the
   lane's file; `legacy_class` filled with the SeedSigner class, `source` with file and line.
   Every Screen class of SeedSigner appears here or is listed in `FIT.md` under "does not fit".
6. `seed-signer-flows.json`: drafts in the lane's flow schema (`id`, `states`, `transitions`)
   for exactly five journeys: (a) start with no seed, generate a new seed; (b) load a seed from
   12 or 24 words; (c) sign a PSBT scanned from a QR code and show the signed QR code;
   (d) export an xpub as a QR code; (e) verify an address: scan, show whether it matches.
   Every state and transition with `source` file and line.
7. `seed-signer-stories.json`: one story per journey in the lane's story schema. Drafted, not
   replayed. State in the report whether `tools/validate_spec.py` and
   `python/specter_harness/spec.py` could replay them as they are, and what would be needed.
8. `FIT.md`: the verdict. A table with one row per construct of the lane's vocabulary (theme
   tokens, `lvgl_symbols`, `back_button`, the screen base types, the menu model, the flow state
   machine with its `do` and `arg` actions, the host transport over USB, the wallet registry and
   storage, stories) against the SeedSigner fact that answers it. Three verdicts only: "fits
   unchanged", "fits with an addition to the vocabulary", "does not fit; the core would have to
   change". Evidence on both sides in every row: SeedSigner file and line; lane file and key.
   Then two lists: what SeedSigner has that the Specter skin lacks (the camera scan loop with
   its multi-part QR codes, seeds held in memory for a session only, animated QR display, the
   settings file, the hardware: buttons, display, LEDs, buzzer, camera), and what Specter has
   that SeedSigner lacks (touch, the USB link to a desktop, the wallet registry, SD card,
   smartcard).
9. `PROGRESS.md`: kept current after every deliverable.

Before you start and after you are done, write `git status --short` of `/root/rewrite/specte-rs`
and of the SeedSigner clone to `git-status-before.txt` and `git-status-after.txt`. They must be
identical.

## Limits

- 200 tool steps or 90 minutes; stop when the deliverables are done, whichever comes first.
- No JSON over 300 KB. A single write over about 10 KB can be truncated by the write tool:
  write large files in pieces of about 10 KB and parse each file after the last piece.
- Nothing is built, installed or run except your own crawler. Nothing is written outside
  `/tmp/opencode/specter-seed-signer/`.
- Keep tool outputs small: `grep -n` with `head`, never a whole file where ten lines will do.
- English only. No commits, no pushes, no pull requests. Do not start, repair or mention
  restoring any CI runner. Do not use the bench. Never kill a process you did not start; when
  listing processes, show pid, executable and start time only.
- Do not modify anything under `/root/rewrite`, `/root/src`, or other agents' scratch directories.
- A note from the supervisor never means stop. Answer it in one or two sentences and keep working;
  never wait for a reply.
- If a premise of this file is false, record it and continue when the deliverables are unchanged;
  stop and report when they are not.
- If your context was compacted, read this file and `PROGRESS.md` again before continuing.

## Report

Final message with exactly these six headings: Outcome, State, Validation, Blockers, Next,
Cleanup. The first three sentences of Outcome are the verdict: how much of SeedSigner fits the
lane's vocabulary unchanged, what needs an addition, what does not fit. Validation names the
counts (views, screens, strings, navigation edges) and how they were checked.
