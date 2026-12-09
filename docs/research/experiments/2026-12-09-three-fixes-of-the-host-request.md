# The request of the host in the two models: three fixes after #91 (GEN-030, its second half), 2026-12-09

Three pull requests of the research lane between 18:08 and 19:31 UTC, each one bounded change with a known answer that fails without it. #99: a request that opens no screen leaves no frame in the spec model. #106: `set_mnemonic` from a host is refused by both models, and the Rust model reads a request without a name as the legacy does, which is the second half of GEN-030. #107: the Rust model reports a request's own first popup, not that of an earlier request of the same kind. With #106 the success criteria of GEN-030 are met.

## What was wrong

1. **A frame that stayed** (#92, filed by the lane of the probe experiment). The spec model of Python pushed the current state for every request of the host (`_host`, `python/specter_harness/spec.py`, `self.stack.append(self.state)`) and popped it when the screen the request opened was closed. A request that opens no screen (`fingerprint`, `listwallets`, `getlabel`) took the path that answers from the table and never popped, so Back afterwards returned to the screen it had left. The legacy pushes only where an app calls the function `show_screen` returns (`src/gui/async_gui.py:67-83`), and those three return without calling it (`src/apps/xpubs/xpubs.py:263-264`, `src/apps/label.py:27-30`, `src/apps/wallets/manager.py:163-164`). The Rust model pushes only where a screen opens (`open_host`, `rust/model/src/lib.rs`).
2. **`set_mnemonic` answered `success`** (#88, its last line; the second half of GEN-030). The command table gives the command a row (`spec/flows/host.json`: app `(root, cross-app only)`, prefix `set_mnemonic`, `gui` a string). Both models named a host's request by that prefix and took the path that opens no screen. In the legacy no app has the prefix (the `prefixes` of `src/apps/*`): on the host path the request falls to `maybe_import_mnemonic`, where the first word is no word of the list, and it is refused with `Can't find matching app for this request`. The command exists only in `cross_app_communicate` (`src/specter.py:224-237`), where an app asks the root. In the same function of the Rust model three smaller departures (#88): any `UR:` claimed as the backup's `UR:BYTES/` (`data[:9] == b"UR:BYTES/"`, `src/apps/wallets/manager.py:171`); a first word beginning with `addwallet` taken for the command; the markers of a descriptor looked for in the whole request where the legacy reads its first 40 bytes (`stream.read(40)`, `:170`, and `:191-192` for the markers with no `?` in those bytes).
3. **The popup of the earlier request** (#93, same lane). `first_popup` of the Rust model looked for the first popup of a state from the start of the story's trace, and `Model::host` handed what it found to the test. The model drew the right screen and its variables were right; in the story `host.setlabel` (`setlabel Foo`, then `setlabel Bar`) the second request reported "Set device label to: Foo". The title of the legacy's prompt carries the requested label and its message the current one (`src/apps/label.py:36-39`).

## The change

| request | branch, from | files | merged as |
|---|---|---|---|
| #99 | `infra/spec-model-host-frame-pops`, `30d91cb`, from `653c63d` | `python/specter_harness/spec.py` (+1); `tools/specgen/test_host_frame.py` (new, three answers); `docs/research/experiments/probe_suffix.py` (1 line) | `33ae3ed`, 18:40:39 UTC |
| #106 | `model/request-named-as-the-legacy-reads-it`, `615a025`, from `4ed61c7` | `python/specter_harness/spec.py` (+5, -1); `rust/model/src/lib.rs` (+70, -13); `tools/specgen/test_host_commands.py` (+17, -3) | `2d6ace0`, 18:59:40 UTC |
| #107 | `model/a-request-reports-its-own-popup`, `24ecfe1`, from `2d6ace0` | `rust/model/src/lib.rs` (+23, -4) | `253947a`, 19:31:40 UTC |

- **#99.** One line on the path that opens no screen: `self.stack.pop()`. The instrument of the probe experiment (`probe_suffix.py`) knew the fix by its own comment text; on a `main` that carries the line it would insert a second pop, so its `FIX_NEW` was set to the line as it landed.
- **#106, the spec model.** A row whose `app` says `cross-app only` names no request of the host. The rule is read from the table, so that a row added to the table is judged by it. **#106, the Rust model** (`cmd_of`). `set_mnemonic` is not named (the compiled table of the Rust model has no `app`). A request that names no command is read by its first 40 bytes, and by nothing else: `UR:BYTES/` or the base64 prefix of a PSBT signs; a marker of a descriptor (`&`, `tr(`, `wsh(`, `sh(`) in those bytes with no `?` there adds a wallet; the scheme of an address, or `index=`, verifies an address; the rest is tried as a mnemonic. A command is named by the equality of its first word.
- **#107.** `Model::host` keeps the place where the request began in the trace, and `first_popup` looks from there.

## Measured

Each answer was written first and run on the code as it was.

| | as it was | with the change |
|---|---|---|
| #99, `tools/specgen/test_host_frame.py` (three answers) | 3 fail: `['menu.main', 'settings'] != ['menu.main']` | 3 pass; the ten answers of #91 unchanged |
| #99, the instrument `probe_suffix.py --stale-frame` | Back leads to `settings` after `fingerprint` | `menu.main`, the stack empty |
| #106, `tools/specgen/test_host_commands.py` | 11 tests, 3 answers fail: `success` where the refusal is due, twice | 11 of 11 |
| #106, the two new tests of the model crate (`cmd_of` had none) | both fail: `Some("success")` where the refusal is due; `addwalletXYZ` named `addwallet` | 2 of 2 |
| #106, the unit tests of the model crate | 38 passed | 40 passed |
| #107, the new test of the model crate | fails: the popup reported is `"\n\nSet device label to: Foo\n"` | passes: Bar in the title, Foo in the message, `error: User cancelled` |
| #107, the unit tests of the model crate | 40 passed | 41 passed |

The Rust answers of #106: `fingerprint`; `addwalletXYZ`; `bip39: x`; `backup`; `set_mnemonic` and `set_mnemonic <twelve words>`; `UR:BYTES/1/of_x`; `UR:crypto-abc`; `cHNidP8BAAAAAAAA`; `My wallet&wpkh(x)`; `tr(x)#abc`; `bc1q?x&y`; a marker or an `index=` beyond the 40th byte; `bitcoin:bc1qxy`; `BITCOIN:BC1Q`; `name index=3`.

Clippy on the model crate with warnings denied reports ten errors on `main` and the same ten with #106: none in the lines it changes. The crate is not in the formatter's shape on `main` (`cargo fmt --check` fails there), the gate does not ask it to be, and none of the three requests reformats it.

## The three ladders

`tools/specgen/verify_tier.py`, cold, the Robot steps skipped, once on the tip of #99 (`30d91cb`, 18:18 to 18:27 UTC), then on the merges of #106 (`68d27ae`, 18:47 to 18:55 UTC) and of #107 (`4238fdd`, 19:02 to 19:11 UTC). One tier came out three times: 202 stories, 2,479 steps, 2,681 snapshots.

| check | the three runs |
|---|---|
| the Python model, every story replays | 0 integrity errors, 0 of 326 stories failed |
| the Rust model against the expectations of the stories | 0 refused, **0 differing** of 2,479 |
| whole snapshots against the Python model | **52 differing fields in 11 stories** (popup 37, response 15) |
| during host requests | 66 frames, **0 differing** |

The 52 are those of GEN-013 (the two-phase host request), in the same count as on every run since they were found. The `rust` step ends with `rc=101` each time: its test of the whole snapshots fails on the 52, its test of the expectations passes.

**What these ladders say, and what they do not.** They say that nothing regressed. They do not exercise the changes they were run for:

- No story of the tier sends a request named `set_mnemonic`. The ten lines of the snapshots file that carry the word are the screen `prompt.set_mnemonic` ("Load new mnemonic?"), which stories reach by pressing "Use now" on the device's own flow.
- The tier's two tests drive the model through `act` (`rust/model/tests/stories.rs:317`), never through `Model::host`, the only caller of `first_popup`.

The proof of each change is its known answer above, and the gate's suites. No file under `python/`, `tools/`, `spec/`, `rust/` or `tests/` changed on `main` between the base of #99 and its gate, so the ladder on its tip speaks for its merge; the other two were run on the merges themselves.

## The three gates

`tools/gate.sh all` on each merge commit, four cargo jobs and a build directory of the worktree's own; every line read by hand.

| step | #99, `9b6393b` (`4ed61c7` + `30d91cb`) | #106, `68d27ae` (`33ae3ed` + `615a025`) | #107, `4238fdd` (`2d6ace0` + `24ecfe1`) |
|---|---|---|---|
| compiled spec, generated Robot suites, port map | up to date; no dangling reference | the same | the same |
| spec integrity, story replay in the spec model | 0 errors, 0 of 124 stories failed | the same | the same |
| Robot: spec model, Rust simulator, legacy simulator | 65 of 65, 65 of 65, 65 of 65 | the same | the same |
| Rust model, thirteen suites | 13 `ok`, **2,525 passed**, 0 failed | 13 `ok`, **2,527 passed**, 0 failed | 13 `ok`, **2,528 passed**, 0 failed |
| port map | 124 stories, 65 proven on every executor | the same | the same |
| the gate's word | PASS | PASS | PASS |

The Rust tests grow by the tests of the requests: 2,525, then the two of #106, then the one of #107. By hand on each merge commit: the Rust model's replay of the stories by its name (1 passed); the board crate (`cargo host-test`, 99 passed in six suites); `cargo fmt --check` clean; clippy on the device and the render crate with warnings denied, clean. After each merge the tree of `main` was read back identical to the tree of the gated merge.

The gate of #107 waited eighteen minutes for the host (19:11 to 19:29 UTC). Another lane's gate was on the host, itself waiting in `heavy`'s queue: from 19:09 UTC a ladder of a third lane, started under `heavy`, held the host's one heavy lock, and `verify_tier.py` calls `heavy` itself for the simulator's build, so under `heavy` it waits for the lock its own parent holds and does not end. This lane started its own gate when no compiler was running, beside the blocked gate. Both other lanes of the project were told; the process was not touched, not being this lane's. A ladder runs without `heavy`.

## Found on the way, not changed

- **The wallet of the Rust model's stories judges a mnemonic by the count of its words**: 12 to 24 and a multiple of three, with no word list (`rust/model/src/crypto.rs:528-534`, and its comment says so). Twelve words that are no mnemonic would open the import prompt in the model's stories. No story sends such a text; the spec model checks the words themselves.
- **The stand-in `Warned`** of the model crate's unit tests answers yes to every text asked whether it is a mnemonic (`rust/model/src/lib.rs`, the tests' module). It is what it is for; it is not a wallet to ask that question of.
- **The screen `prompt.set_mnemonic`** ("Load new mnemonic?", "App requested to load new mnemonic") is in the tier by way of "Use now (load to device)" on the flow of a new mnemonic: ten stories. The message speaks of an app, and the path that reaches it is the device's own.
- **`Model::host`** is called by no test of the tier. It is the way the probes of the port lane ask a request of the model.
- Still open, not touched here: #89 (the spec names `mnemonic_prompt` for the backup prompt where the legacy shows a `Prompt` with the table of the mnemonic in it, and no committed story fires the state), and three lines of #88: the digital and binary forms of a mnemonic, the wallet exports by file, the spaces inside a mnemonic.

## Where the legacy was read

The tree at `/root/src/specter-diy`: at `8eab8c3` in the afternoon of 2026-12-09, and at `fa39eb7` in the evening (another lane moved it, seven commits). Of the files cited here only `src/apps/xpubs/xpubs.py` differs between the two, at lines 314 to 320, below the lines cited, so every line cited reads the same at both; the lines of `src/apps/wallets/manager.py` and `src/apps/label.py` were read in the tree as it is.

## How each run was made

- The known answers: `.venv/bin/python tools/specgen/test_host_commands.py`; `.venv/bin/python tools/specgen/test_host_frame.py`; `cd rust && cargo test -p specte-model --lib` (the column "as it was" of #107 was made by putting its test alone on `main`'s function).
- A ladder: `rm -rf build/specgen; .venv/bin/python tools/specgen/verify_tier.py --out build/specgen/<name> --skip robot-spec,robot-rust_sim,robot-legacy_sim`, started detached, read back from the process table; its report in the out directory, its lists in `build/specgen/`.
- A gate, on a merge made for it: `git checkout --detach origin/main && git merge --no-ff --no-edit origin/<branch>`; `CARGO_BUILD_JOBS=4 CARGO_TARGET_DIR=<worktree>/build/cargo-target tools/gate.sh all`.
- Each merge: the guard (the `main` of the moment is the gated base; the head is the gated head; open and mergeable, `UNKNOWN` waited out; the evidence read back identical), then `gh pr merge --squash --delete-branch --match-head-commit`, then the read-back of the request, of the tree of `main`, and of the issue.

## The files of this directory

- `pr-99/ladder-30d91cb/`: `report.md`, `report.json`, `rust.log`, `rust-divergences.txt`, `snapshot-parity.txt`, `verify-92-after.out` (the ladder's own log).
- `pr-99/gate-9b6393b/`: `gate-console.log`, `gate-fuller.log`, `board-and-named-test.log`.
- `pr-106/ladder-68d27ae/` and `pr-106/gate-68d27ae/`: the same kinds of files.
- `pr-107/ladder-4238fdd/` and `pr-107/gate-4238fdd/`: the same kinds of files.

The same files are on ai-legion under `/root/evidence/specte-rs/generative-migration/proposals/gen-030/`, in `issue-92/`, `issue-88/` and `issue-93/`.
