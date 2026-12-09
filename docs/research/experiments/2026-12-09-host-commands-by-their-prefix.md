# A request of the host, named as the legacy names it (GEN-030, its first half), 2026-12-09

## What was wrong

The spec model of Python named a command by the first word of the request being the id of a row
of the command table. The backup app of the legacy knows `bip39:`, which is the prefix of a row and
not its id, so every `bip39:` request fell to the import of a mnemonic: the spec model opened
"Imported mnemonic:" where the legacy, the firmware and the Rust model open "Load this mnemonic to
memory?". And every request no app took was imported without a question, the bare word `backup`
included, where the legacy answers `Can't find matching app for this request`. On the tiers of the
day, fifteen steps differed between the two models, all of them `bip39:` requests.

## The change

Pull request #91, merged as `549e920` at 17:31:39 UTC (the research lane; the tree of `main` after
the merge is the tree of the gated merge `da0e19c`). Two files: `python/specter_harness/spec.py`
(+56, -12) and `tools/specgen/test_host_commands.py` (new, ten known answers). Three rules, each
with the line of the legacy that says it:

1. **By the prefix of its row.** A command whose row gives a prefix is said by the first word of the
   request, cut at the space, being that prefix. The legacy's apps compare for equality
   (`prefix == b"fingerprint"`, and so on), its base app reads the prefix up to the first space, and
   its backup app keeps `prefixes = [b"bip39:"]` (`src/apps/backup.py`). The word `backup` alone is
   the request of no app.
2. **By the payload, where the legacy reads one.** `UR:BYTES/` or the base64 prefix of a PSBT is a
   signing request; `&`, `tr(`, `wsh(` or `sh(` in the first 40 bytes, without a `?` there, is a
   wallet to add; the scheme of an address, or `index=` in the first 40 bytes, is an address to
   verify (`parse_stream`, the wallets app). The old spec model took `wpkh(` for a descriptor and
   an address for a mnemonic; the legacy does neither.
3. **Refused unless a mnemonic.** What no app takes is tried as a mnemonic, in its text form: the
   first line must satisfy the bip39 of the firmware (embit in the legacy's tree, the user module
   uebmit in the firmware). If it does not, the host gets the legacy's error with the request as its
   first hundred bytes, and no screen opens.

The ten known answers fail on the model as it was (6 failures, 20 errors) and pass on the model as
it is (10 of 10).

## Measured

`tools/specgen/verify_tier.py`, each checkout generating its own tier of 202 stories and the Rust
model replaying it; the Robot steps skipped in these runs.

| | `main` `188e2d1` | the branch `86aec58` | `main` `460931c` | the merge `a00e14e` |
|---|---|---|---|---|
| when | 12:04 to 12:15 UTC | 12:04 to 12:15 UTC | 17:11 to 17:19 UTC | 17:14 to 17:21 UTC |
| the spec model replays its tier | 0 errors, 0 of 326 failed | 0 errors, 0 of 326 failed | 0 errors, 0 of 326 failed | 0 errors, 0 of 326 failed |
| the Rust model against the expectations | 2,491 steps, 0 refused, **15 differing** | 2,501 steps, 0 refused, **0 differing** | 2,491 steps, 0 refused, **15 differing** | 2,501 steps, 0 refused, **0 differing** |
| whole snapshots against the spec model's | 2,693, **52 differing in 11 stories** | 2,703, **52 differing in 11 stories** | 2,693, **52 differing in 11 stories** | 2,703, **52 differing in 11 stories** |
| of which, during a host request | 56 frames, **45 differing** | 66 frames, **0 differing** | 56 frames, **45 differing** | 66 frames, **0 differing** |

The fifteen steps before are all `bip39:` (`rust-divergences.txt` of each run). The 52 fields that
remain are the same fifty-two lines in the four runs (popup 37, response 15): the `response` the
spec model's two-phase path leaves unset and the `popup` flag, which is GEN-013. The one commit
`main` took between the merge `a00e14e` and the merge that was gated (`da0e19c`: the board's worker
and its test) changes no file the ladder reads.

## The full ladder on the branch

`build/specgen/verify-after-full` on `86aec58`, 12:17:06 to 13:44:21 UTC, with the Robot steps.
A tier of 202 stories and 2,501 steps, 37 of them replayable on the firmware.

| check | result |
|---|---|
| Python model, every story replays | 0 integrity errors, 0 of 326 stories failed |
| Rust model, the stories' expectations | 2,501 steps, 0 refused, 0 differing |
| Rust model, whole snapshots | 2,703 snapshots, 52 differing in 11 stories; during host requests 66 frames, 0 differing |
| Robot spec | 36 of 37 (`gen.029`: a wallet whose key is not the device's opens two popups; the keyword taps one) |
| Robot legacy_sim | 17 of 37 (seventeen failures without a request of the host; `gen.028` is the backup prompt, #89; `gen.029` and `gen.030` the two popups and a title with a placeholder) |
| Robot rust_sim | not run: the build of the simulator failed, the compiler processes of three unrelated crates dying while the host was out of memory |

Last night's full ladder on `main` `e49e8c7`, on another tier, gave 36, 35 and 18 of 37 (#42).

## The two gates

`tools/gate.sh all`, four cargo jobs, a build directory of the worktree's own.

| the merge | the gate's word | stories in the spec model | Robot, spec, rust_sim, legacy_sim | Rust model, thirteen suites | read by hand |
|---|---|---|---|---|---|
| `a00e14e` (the branch into `main` `460931c`) | PASS | 0 errors, 0 of 124 failed | 65, 65, 65 of 65 | 2,525 passed, 0 failed | thirteen `ok`, none failed |
| `da0e19c` (the branch into `main` `13d8051`) | PASS | 0 errors, 0 of 124 failed | 65, 65, 65 of 65 | 2,525 passed, 0 failed | thirteen `ok`, none failed |

`main` moved between the two, so the gate ran twice and the second is the one the merge rests on.
By hand on each: the Rust model's replay of the stories by its name (1 passed), the board crate
(`cargo host-test` 99 passed in six suites, `cargo fmt --check`, clippy on the device and the render
crate with warnings denied).

## Found on the way, not changed

- **#88.** The digital and binary forms of a mnemonic, and the exports by file: neither model reads
  them. `UR:` and spaces in a mnemonic: the Rust model is broader or more lenient than the legacy.
  Two smaller ones in the same function of the Rust model (the markers of a descriptor searched in
  the whole request; a first word that merely begins with `addwallet`).
- **#89.** The spec names a `mnemonic_prompt` for the backup prompt; the legacy's backup app shows a
  `Prompt` with a mnemonic table in it (`src/apps/backup.py:26`). No committed story fires the
  state; the change sends a `bip39:` request there for the first time, and the legacy simulator's
  replay of `gen.028` shows the difference.
- **The second half of GEN-030, still open.** A host's `set_mnemonic <mnemonic>` is answered
  `success`, with no screen, by both models: the row of the command table names it, and its `gui`
  is a string where each model looks for a list. The legacy's host path refuses it: no app has the
  prefix, so the request falls to the mnemonic check and gets `Can't find matching app`. The
  command lives in the calls between apps, where an app asks the root and the device prompts "Load
  new mnemonic?" (`src/specter.py:224-237`). #91 does not change what the models answer there. It
  is the last line of #88.

## How each run was made

```
.venv/bin/python tools/specgen/test_host_commands.py
.venv/bin/python tools/specgen/verify_tier.py --out build/specgen/<name> \
    [--skip robot-spec,robot-rust_sim,robot-legacy_sim] [--stories <tier>] [--build-sim]
tools/gate.sh all            # in a detached worktree at the merge of origin/main and the branch
```

## The files of this directory

- `before-main-188e2d1/`, `after-86aec58/`, `before-main-460931c/`, `after-merge-a00e14e/`: the
  ladder's `report.md`, `snapshot-parity.txt` (every whole-snapshot difference, a line a field)
  and `rust-divergences.txt` (every differing step) of each run.
- `full-ladder-86aec58/`: the report of the full ladder, the logs of its two Robot runs, and the
  log of the simulator's build that failed.
- `gate-a00e14e/`, `gate-da0e19c/`: each gate's console log and fuller log, and the two checks made
  by hand (the stories' replay by name, the board crate).
