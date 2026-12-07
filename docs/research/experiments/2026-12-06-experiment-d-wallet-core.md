# Experiment D: the wallet crate behind one trait, checked against the firmware

2026-12-06, the second improvement session (OpenCode). Backlog entries `IMP-007` and
`IMP-016`. Status: measured. Nothing in a lane's worktree, in the firmware or in the tools
was changed. The change is a proposal in `2026-12-06-process-improvement/wallet-core.patch`
(271 lines), made in a scratch copy of `3009a11` plus a copy of the wallet crate.

## Question

The Rust model answers `fingerprint` and `xpub` from literals of the spec: one fingerprint and
one xpub, whatever the path asked. Can the real wallet crate stand behind the same answers
without changing what the 114 stories see, and does it answer what the firmware answers?

## What was built

A scratch tree: `git archive 3009a11` plus `rust/wallet` copied from the wallet-core
worktree (`/root/src/worktrees/specte-rs-wallet-core`, `b2a2aa6`, the crate uncommitted there).
Workspace members `model`, `sim`, `wallet`; the model depends on
`specte-wallet = { path = "../wallet" }`.

| file | change |
|---|---|
| `rust/model/src/wallet.rs` (new, 154 lines) | `pub trait WalletCore { fn fingerprint(&self) -> Result<String, String>; fn xpub(&self, derivation: &str) -> Result<String, String> }`; `TableCore::from_spec`, the literals of the spec; `SpecteCore::new(mnemonic, Network)`, the crate |
| `rust/model/src/lib.rs` | field `core: Box<dyn WalletCore>`, built as `TableCore` in `Model::new`; `pub fn set_core`; `table_answer` asks the core for `fingerprint` and `xpub` |
| `rust/model/examples/probe.rs` (new, 34 lines) | one JSON line per request: the request, the table's answer, the core's answer, the core's error |
| `rust/Cargo.toml`, `rust/model/Cargo.toml` | the member and the dependency |

The default core is the table, so the model's behaviour is unchanged until a caller sets the
real core. That is decision D14 of the playbook (mock and real core behind one trait).

## Result

**Tests.** `cargo test -p specte-model --offline`: 15 unit tests pass (10 existing, 5 new);
`tests/stories.rs` passes: the 114 stories replay. The five new tests: the table answers
what the model answered before; the core reproduces the two literals of the spec from the
mnemonic alone; six account types give six keys; the core follows the mnemonic and the
network, the table does not; a path that is not a path, and a mnemonic with a wrong checksum,
are refused (`KeyStoreError`, the class name of the legacy device).

**Firmware differential.** `wallet_diff.py` boots the legacy simulator, enters a phrase on
`Enter recovery phrase`, presses `Done`, and sends the same nine requests to the firmware's
host port, to the table and to the core. Result in `2026-12-06-process-improvement/experiment-d-differential.json`, with the two
outputs of the probe (`experiment-d-probe-test.jsonl`, `experiment-d-probe-zoo.jsonl`).

| phrase | firmware answers | core equal to the firmware | table equal to the firmware |
|---|---|---|---|
| the mnemonic of the stories (`abandon` ... `about`) | 9 of 9 | 9 of 9 | 2 of 9 |
| `zoo` eleven times, `wrong` (a valid checksum) | 9 of 9 | 9 of 9 | 0 of 9 |
| the phrase of the crawler (wrong checksum) | none: `Done` leads to the alert `Keystore error` | refuses all 9 (`KeyStoreError`) | 9 answers, all invented |

The nine requests: `fingerprint`; `xpub` for `m/44h/1h/0h`, `m/49h/1h/0h`, `m/84h/1h/0h`,
`m/86h/1h/0h`, `m/48h/1h/0h/1h`, `m/48h/1h/0h/2h`, `m/44h/1h/0h/0/0`, `m/84h/1h/1h`. The table
is right twice: the fingerprint and the first path; the other seven paths get the xpub of
`m/44h/1h/0h`.

So the core reproduces 18 of 18 answers of the firmware on two valid mnemonics, and the
table 2 of 18. A false alarm was checked and dismissed: answers for neighbouring paths share a
long prefix (version, depth, parent fingerprint), and `xpub m` begins with
`tpubD6NzVbkrYhZ4W` for every mnemonic; the ten answers of a mnemonic are distinct.

**A fact the spec does not carry.** The firmware answers `xpub <path>` with the plain `tpub`
version byte, not with a version of SLIP-132; the crate can produce both
(`xpub::export` gives `canonical` and `slip132`), and the core returns `canonical`.

## What this does not show

- No executor runs with the real core. The Rust simulator and the legacy simulator's host
  port still answer from the table. The switch is one call (`Model::set_core`) in the setup
  of the simulator; it was not made.
- `signmessage` was not done; the entry speaks of three commands.
- No story sends a path the table does not hold (the stories of `IMP-016`): without such a
  story, the difference between the two cores is invisible to the gate.
- The differential ran on the legacy simulator, not on a device.
- The wallet crate belongs to another lane and is uncommitted; its own README counts 2335
  passing tests for its two crates, which was not re-run here.

## Proposal (IMP-007)

1. Land the patch in the integrated tree once the wallet crate is committed: trait, table
   core as the default, the five tests. Behaviour-preserving by construction.
2. Add the two stories of `IMP-016` (a path other than `/84h/1h/0h`; an invalid path refused)
   with expectations taken from the firmware; then set the real core in the simulator and
   make the stories gate.
3. Keep the differential as a nightly check: nine requests, three phrases, the firmware
   against the core.

## Reproduction

```
R=/root/rewrite/specte-rs
S=$(mktemp -d /tmp/opencode/specte-exp-d.XXXXXX)
mkdir $S/tree && git -C $R archive 3009a11 | tar -x -C $S/tree
cp -r /root/src/worktrees/specte-rs-wallet-core/rust/wallet $S/tree/rust/wallet   # read only
patch -d $S/tree -p1 < $R/docs/research/experiments/2026-12-06-process-improvement/wallet-core.patch
export CARGO_TARGET_DIR=$S/target
cd $S/tree/rust
cargo test -p specte-model --offline -j 8
cargo build -p specte-model --example probe --offline
$S/tree/tools/netns-exec $R/.venv/bin/python -B \
    $R/docs/research/experiments/2026-12-06-process-improvement/wallet_diff.py \
    $S/tree $S/target/debug/examples/probe $S/out.json
```

The target directory of the session was 561 MB in debug mode; build it in scratch and delete
it afterwards. The patch applies to the working tree at `76d2683` (`git apply --check`);
`rust/wallet` is not part of it.

## Evidence

- `2026-12-06-process-improvement/wallet-core.patch`: the change, without the crate.
- `2026-12-06-process-improvement/wallet_diff.py`: the differential; the probe is in the patch.
- `2026-12-06-process-improvement/experiment-d-differential.json`: the three phrases, nine
  requests each, firmware, table and core side by side.
- `/root/src/worktrees/specte-rs-wallet-core/rust/wallet/README.md`: the crate, in its lane.
