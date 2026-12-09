# rust-anything: read and run once. Direct use is no; six mechanisms go to the backlog

Spike of 2026-12-09, 11:30 to 15:40 CET, on host ai-legion, by the session of the owner (Herdr
pane `w16:p3W`, worktree `specte-rs-rust-anything`, branch `research/rust-anything-learnings`).

Inputs: rust-anything at `d84f6854` for the source and v5.2.0 for the binary; the legacy firmware
at `fa39eb7` (`shared/simulator-root`; the spec pins `8eab8c3`). The numbers of this repository
were read from the tree of `origin/main` at `4d74729` (`port/map.json`, `spec/legacy-map.json`)
and quoted from the records of 2026-12-06 and 2026-12-09; nothing was replayed. Nothing under
`rust/`, `spec/`, `port/`, `tests/`, `tools/` or `python/` was changed. Paths of rust-anything
are relative to its repository at `d84f6854`. The raw outputs are in the directory beside this
file.

## Question

The owner asked for a quick spike of rust-anything (MIT; 15,486 stars and 1,321 forks on
2026-12-09; 228,154 lines of Rust in 1,489 commits since 2026-11-16; "Rewrite your app in Rust,
piece by piece, checked against the original at every step"): can specte-rs use it to port the
firmware, or should it take what the method knows into its own loops?

## Method

1. Three read-only studies of the source at `d84f6854`: the oracle and the 23 checks of `gate`;
   `DECISIONS.md`, the 168 entries of `docs/pitfalls.md`, the whole-app mode, `obligations` and
   the skill; and the documents of this repository, for the number each mechanism answers.
2. The release binary v5.2.0, confined in bubblewrap: an empty network namespace; a root made of
   read-only `/usr` only, so that nothing of `/root`, `/etc`, `/home` or `/var` is visible; one
   writable scratch directory (`ra.sh` beside this file). On a plain copy of the legacy tree made
   with `git archive`: `doctor`, `analyze .`, `obligations .`.
3. Every quotation, every line number that a claim rests on and every number in the two output
   files was read again by hand before it was written here. The rest comes from the studies.

## Result 1: direct use is no

| What rust-anything assumes | What the firmware is | Evidence |
|---|---|---|
| The original runs on CPython, and the port is a PyO3 `abi3` module that `enable` rebinds into the source | MicroPython: the unix port in the simulator, bare metal on the board | `src/codegen.rs:2357-2360`, `src/enable.rs:21-22, 574`; the words `micropython`, `no_std` and bare metal appear nowhere in its repository |
| Dependencies are PyPI packages with a crate | `micropython`, `pyb`, `lvgl`, `ucryptolib`, `uscard`, `utime`, `uctypes` are built-in modules | `obligations.fa39eb7.txt`: "package micropython is not one rust-anything knows"; `analyze.fa39eb7.txt`: every one with Rust `?` and fit `unknown` |
| A unit is a module whose functions take arguments and return values | 39 of the 76 files under `src/` (7,590 of 11,549 lines) import modules that exist only in the MicroPython build or on hardware (`hardware-import-files.txt`); 127 `async def` | `src/lang/python.rs:1681, 1721-1725` makes `async` an export blocker |
| The app is a CLI or an HTTP server behind a process boundary | Two simulators that speak TCP and are compared by semantic snapshots, and a board | `docs/whole-apps.md:97-104`; all the TCP code of the tool is HTTP |
| A recording made on this machine vouches for the port | The board is the target | The tool's own C rule: "a recording on this machine cannot vouch for the target" (`src/analyze.rs:1405`) |

## Result 2: what its own tools say about the legacy tree at `fa39eb7`

| Command | Seconds | Peak memory | What it says |
|---|---:|---:|---|
| `doctor` | - | - | Runtime versions only: CPython 3.12 is `ok`. Nothing names a Python dialect. |
| `analyze .` | 0.15 | 23 MB | 30 units, 91 files, 10,828 lines. Ready 7, Caution 22, Blocked 1. "0 UI files." Writes nothing. |
| `obligations .` | 0.31 | 34 MB | `export` partial, 832; `error-path` partial, 157; `command`, `route` and `env` unknown; then each site it could not enumerate, with the reason. |

- The four "best first ports" are `tools/embed_git_info.py`, `src/apps/` (6 files),
  `src/keystore/javacard/` and `hwidevice.py`: host tooling and the desktop client, not firmware.
- The lowest readiness is where the behaviour is: `src/apps/wallets/` 0, `src/hosts/` 0,
  `src/gui/screens/` 3, `src/keystore/` 13 (168 async sites).
- `src/helpers.py` is blocked: `__import__` at its lines 110 and 118.
- A hole of the kind its own `docs/pitfalls.md` describes: `analyze` does not flag `src/rng.py`
  as clock-and-random, although its line 10 is `from os import urandom as get_trng_bytes`, and
  `--pin-clock` pins `time` and `random`, not `os.urandom` (`src/pin.rs`,
  `src/harness_py.rs:466-538`). A recording of `get_random_bytes` cannot be deterministic, and
  nothing says so.

## Result 3: six mechanisms, and the entry of the backlog each one sharpens

None of the six needs the tool. Each turns a measured weakness of this repository into a refusal
(M1, M2) or into a unit of work (M3 to M6).

| # | The mechanism in rust-anything | The weakness it answers, here | Entry |
|---|---|---|---|
| M1 | A fallback journal: one line for each call the original still answers; the rate "only goes down" (`skills/rust-anything/whole-app.md:171`); `lift` refuses while one is unexplained (`DECISIONS.md:150-154`) | `host.signmessage` accepts 87 times the letter A; `xpub` is one table entry for every path (`2026-12-06-seeded-defects.md`); 30 of 47 legacy items are stubbed (`spec/legacy-map.json`); a row is `done` while its answer is a constant (IMP-002) | IMP-002 |
| M2 | A check that cannot run fails: the recording holds a SHA-256 per source file of the original and a hash of the cases; a missing file, a changed file and a smaller recording are refused (`src/recording.rs:1424-1624`, DECISIONS L16) | The spec pins `8eab8c3` and the shared simulator root has diverged from it (`fa39eb7`: 7 commits on its side, 8 on the side of the pin; six lines under `src/`); the legacy map counts 120 stories where the port map counts 124; `port/map.json` says `gate_run: "unknown"`; a `rust_sim` run can judge a simulator built from another checkout (IMP-022) | IMP-001 |
| M3 | The state after the step: `explore` records each transition followed by the calls that tell the state it reaches from every other state found (DECISIONS L22) | "The recorded stories check text along forward paths, not consequences ... A port in which Cancel wipes the device passes all 99 stories" (`2026-12-06-seeded-defects.md`) | IMP-008 |
| M4 | An obligations ledger: per family `complete`, `partial` or `unknown`, with each site it could not enumerate and why; each item linked to the cases that exercise it; `--check` names what blocks done; a waiver writes an ADR, an attestation carries a fingerprint, and no MCP tool can waive (`DECISIONS.md:156`) | 56 port-map rows without a test, 10 of 18 host commands never exercised by a story, 154 of 272 transitions never fired: "None of these is a unit today" (IMP-026) | IMP-026, IMP-009 |
| M5 | Inputs that no story and no test produced: a generator with edge pools, a recorded failing case for each export that fails on purpose, and fresh inputs and one-change perturbations through both sides at every `gate` | Both models accept three malformed requests that the firmware refuses; 2 of 8 probes give different answers (`2026-12-06-seeded-defects.md`) | IMP-016 |
| M6 | Each planted fault is refused by the check meant for it, a catch by another check fails the run, and a known gap is a row with its reason and the mitigation checked: 34 rows, 30 caught, 2 known gaps (`docs/how-it-works.md:646-649`) | 6 of 13 seeded defects noticed (`2026-12-06-seeded-defects.md`); 71 of 373 mutants killed by the 55 gate stories (`docs/research/exp/e/2026-12-09-mutation-baseline.md`) | IMP-008 |

## What this says

1. **The two answer different questions.** rust-anything asks whether a function, seen through a
   bridge on one machine, returns what the original returns. specte-rs asks whether a device, seen
   through its screen and its host protocol, behaves as the firmware does, on simulators and on
   the board. The first cannot see a UI state machine, a MicroPython built-in or a target on
   hardware. The second has no generator of inputs, and no ledger of what is still a stand-in.
2. **What is worth taking is bookkeeping about proof, not a way of porting.** The six mechanisms
   are cheap. M1 is the first to build: it is small, and it makes `done` mean what it says.
3. **The limits of the tool bound what its mechanisms promise.** Its state search stops at 8
   calls, at 100 states and at 30,000 runs a class (DECISIONS L22), so a threshold at the tenth
   wrong PIN is not found by it either. Its Python lane is verified on one module of CPython
   (`docs/real-world-languages.md:20`); "Not measured yet: the skill in agent runs"
   (`docs/STATUS.md:19`); "No results are published yet" (`docs/evals.md:6`). Its risk detector
   missed the entropy source of `src/rng.py`.
4. **Where specte-rs is ahead.** The same generated stories on four executors, one of them the
   firmware and one the board; a spec model as a second implementation; `no_std`; a model that
   holds no key, with time through `Clock` and answers through `Crypto`. rust-anything has no UI
   state machine, no second implementation and no target on hardware. Its checks on tests
   (`fewer_asserts`, `skip_not_preserved`), its rules file and its test baseline are at parity
   with the rewrite harness.

## Limits

- No `bridge`, `record`, `diff` or `gate` of rust-anything ran, and `selftest` did not either:
  each compiles crates, and the host was short of memory on 2026-12-09 (earlyoom ended a release
  build of the tool at 13:13 CET). The teeth of its gate on this firmware were read, not measured.
- The binary is v5.2.0 and has no build attestation (the API answers 404); the source read is
  `d84f6854`. The binary ran confined and was deleted.
- `analyze` and `obligations` ran on `fa39eb7`, not on the pinned `8eab8c3`.
- The numbers of specte-rs were not replayed for this record; each one names its source.
- Line numbers of rust-anything other than those named in Method, step 3 come from the studies.

## Next

1. M1, as the next step of IMP-002: a fallback journal. Claimed on its own issue.
2. Then M4, as the next step of IMP-026: the ledger that gives the supervisor its units.
3. Parked, for a window with memory to spare: `bridge`, `record` and `gate` of rust-anything on
   `src/rng.py`, and `selftest`.

## Reproduce

```
gh repo fork erkamyaman/rust-anything --clone=false
git clone git@github.com:Amperstrand/rust-anything.git /root/src/rust-anything
git -C /root/src/rust-anything remote add upstream https://github.com/erkamyaman/rust-anything.git
git -C /root/src/rust-anything checkout --detach d84f6854

W=<scratch>
mkdir -p $W/work $W/run
git -C /root/src/specter-diy archive fa39eb7 | tar -x -C $W/work/specter-diy
gh release download v5.2.0 -R erkamyaman/rust-anything \
    -p 'rust-anything-v5.2.0-x86_64-unknown-linux-gnu.tar.gz' -p SHA256SUMS -D $W
(cd $W && grep x86_64-unknown-linux-gnu.tar.gz SHA256SUMS | sha256sum -c -)
tar -xzf $W/rust-anything-v5.2.0-x86_64-unknown-linux-gnu.tar.gz -C $W/run

RA_BIN=$W/run/rust-anything-v5.2.0-x86_64-unknown-linux-gnu/rust-anything RA_WORK=$W/work \
    ./ra.sh analyze .
RA_BIN=$W/run/rust-anything-v5.2.0-x86_64-unknown-linux-gnu/rust-anything RA_WORK=$W/work \
    ./ra.sh obligations .

# the files that need a MicroPython built-in or a hardware module
cd $W/work/specter-diy/src && grep -rlE '^\s*(import|from)\s+(lvgl|lvqr|pyb|utime|machine|uasyncio|sdcard|ucryptolib|uhashlib|ustruct|usecp256k1|secp256k1|uscard|ubinascii|ujson|uctypes|display|stm|sdram|microur|micropython)\b' --include='*.py' . | sort
grep -rE '^\s*async def ' . --include='*.py' | wc -l      # 127
```

`analyze` and `obligations` need no toolchain and no network. `doctor` exits 1 inside the
confinement because the toolchains of the host are not visible there.
