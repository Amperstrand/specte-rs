# IMP-001, what the gate trusts: the legacy oracle names another commit than the spec, and nothing asks

Experiment of 2026-12-09, from 16:20 CET, on host ai-legion, by the session of the owner (Herdr
pane `w16:p3W`, worktree `specte-rs-rust-anything`, branch `imp-001/oracle-fingerprints`). On
`origin/main` at `5108707`. The legacy tree is the one the simulator uses by default,
`/root/src/specter-diy`, at `fa39eb7`, with a simulator binary built on 2026-12-09 at 11:57. From
`2026-12-09-rust-anything.md`, M2. The raw outputs are in the directory beside this file.

## Question

IMP-001: the gate can pass while its legacy suite runs an oracle nobody names. What does the gate
trust? Where is each input pinned, which pins are checked, and what is each one today?

## Method

1. `tools/gate.sh` (82 lines) was read line by line, and every input a step trusts was listed. For
   each one the tree was searched for what pins it and for what checks the pin (`legacy_commit`,
   `identity_info`, `gate_run`).
2. `docs/research/experiments/oracle_fingerprints.py` reads the pins and the inputs and prints one
   block per input: what it is now, what is expected of it, and a verdict (`agrees`, `drift`,
   `stale`, `unpinned`, `unknown`). It uses the helpers of the simulator module
   (`default_legacy_root`, `newer_sources`), so it looks at what the harness looks at.
3. It ran twice: read only, and with `--identity` under `tools/netns-exec`, which starts the
   simulator once and asks it what it runs. That is the `identity` command the harness sends at
   every start.

## Result

**11 inputs: 4 agree, 2 drift, 1 is stale, 3 are unpinned, 1 is unknown.**

| The input | Today | Verdict |
|---|---|---|
| The commit the spec names as the legacy (`spec/theme.json`) | `8eab8c3`, the same in the compiled spec | agrees |
| The legacy tree the simulator runs | `fa39eb7` on `shared/simulator-root`: 7 commits on its side of the pin, 8 on the side of the pin; one file under `src/` differs | drift |
| The commit the frozen application names | `fa39eb7`; the running binary says so | drift |
| `src/` of the legacy tree | clean | agrees |
| The simulator binary, `bin/micropython_unix` | SHA-256 `38c55f9d97c4f639a44ce713ae129f31b1453c59a5483fe4da533d3b122af03e`, 2,588,088 bytes, built 2026-12-09 11:57, kept by no version control | unpinned |
| The frozen application against its sources | 0 files newer than the binary | agrees |
| `spec/legacy-map.json` | made from `8eab8c3`; 120 stories, where `spec/stories` has 124 | stale |
| `port/map.json` | `gate_run: unknown` | unknown |
| The Python packages | 4 named in `requirements.txt`, none with a version; in `.venv`: robotframework 7.5.1, pillow 13.0.0, pyserial 3.5, numpy 2.5.5 | unpinned |
| The Rust compiler | rustc 1.100.1, the default of the host; no `rust-toolchain` file | unpinned |
| The Rust dependencies | `rust/Cargo.lock` is in the tree | agrees |

What the gate does with them, from `tools/gate.sh`:

- **Checked against the tree:** the compiled spec, the generated Robot suites, the rows of the
  port map.
- **Never read by the gate:** the commit of the legacy tree, the commit the frozen application
  names, the digest of the binary. The simulator computes all three at every start, in
  `identity()`, and keeps them in `identity_info`, which nothing reads.
- **Verified at run time, by the simulator only:** the binary carries a frozen application, and no
  file the build freezes is newer than the binary. Both held today.
- **On shape, not on count:** a suite passes when its last summary line ends in `, 0 failed`;
  `cargo test` passes on any one line reading `test result: ok. 1 passed` (three test binaries
  print that line today); the spec replay passes on `integrity errors: 0, stories failed: 0/`,
  whatever the total. IMP-001 names the first two.
- **Which oracle ran today:** both merges of this session (#80, #81) ran the legacy suite on
  `fa39eb7`, 65 of 65 stories each, on a tree the spec does not name.

**A correction.** The record `2026-12-09-rust-anything.md` and the backlog said the simulator root
is "seven commits ahead" of the pin. It has diverged: 7 commits on one side, 8 on the other. Both
say so now.

## What this says

1. **The inputs of the gate are pinned and checked. The reference oracle is not.** Its tree, its
   commit and its binary are whatever a directory of the host holds. The simulator finds that
   directory at a path written in `python/specter_harness/legacy_sim.py`
   (`/root/src/specter-diy`, or `SPECTER_LEGACY_ROOT`).
2. **The drift is small and known:** one file under `src/`, six lines
   (`src/apps/xpubs/xpubs.py`). That is not the point. The point is that the gate would pass with
   sixty lines, because nothing compares.
3. **The rule of rust-anything (M2) fits in four lines:** the root is at the pin, the frozen
   application names the pin, the binary has the digest that was recorded, and the identity is
   written into `build/gate.log`. A missing or different one fails the gate. That is a change to
   `tools/gate.sh`, a file of D1: the owner's word.
4. **A decision comes before the rule:** which firmware is the reference. Either the spec moves to
   `fa39eb7` and the legacy map is made again (124 stories), or the simulator root returns to
   `8eab8c3`.
5. **The same hole, smaller:** the Python packages (a worktree borrows the `.venv` of another
   checkout by symlink) and the Rust compiler have no recorded version.
6. **The port map cannot say which run proved its rows.** The gate compares them through
   `without_gate_run`, which drops the time of the run.

## Limits

- One host, one day. The digest of the binary changes at the next `make unix`.
- "Checked by the gate" is a reading of `tools/gate.sh` and of `legacy_sim.py`; a check somewhere
  else was not found by search.
- `unpinned` says that nothing records an expectation. Whether one should is for each input to
  decide; the tool prints what there is to record.
- Without `--identity` the tool reads `src/git_info.py` of the legacy tree: what the build wrote.
  The run with `--identity` confirmed it today.

## Next

1. The owner's decision on the reference: `8eab8c3` or `fa39eb7`.
2. The owner's word for the four lines of the gate: root, frozen commit, digest of the binary,
  identity in `build/gate.log`.
3. The first rule of IMP-001, expected counts: 65, 65 and 65 by suite, and the story test by name.

## Reproduce

```
python3 docs/research/experiments/oracle_fingerprints.py
tools/netns-exec .venv/bin/python docs/research/experiments/oracle_fingerprints.py --identity
```

The exit status is 1 while an input drifts or is stale.
