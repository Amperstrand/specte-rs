# 2026-12-31 — toolchain pins and mutation coverage of `screen_entry.rs` (SPECTER-DIFF-FUZZ)

The package "toolchain pins + mutation coverage" of specte-rs#442 (amperstrand-ops#761), authored
on x280 — where nothing was built or run — for the HP to verify. The plan it verifies is
`kill-plan.md` beside this file. Pins, looked up on crates.io and static.rust-lang.org on
2026-12-31T15:20Z: `proptest =1.12.0`, `libfuzzer-sys =0.4.13`; the HP image carries
`cargo-fuzz 0.13.2`, `cargo-mutants 27.1.0` and `nightly-2026-12-30` (1.103.0-nightly).

## Measured on the HP (2026-12-31, v2 image, rounds pins-1…9; consoles beside this directory)

| what | measured | round |
|---|---|---|
| the 23 killing tests, unmutated tree | **23 passed, 0 failed** (0.06 s) | pins-4, pins-5 |
| proptest in the crate | **1 passed** (256 cases, 5.3 s) | pins-3, 4, 5 |
| proptest through the public API (the driver) | **1 passed** (128 cases, 2.3 s) | pins-4, pins-5 |
| `cargo +nightly-2026-12-30 fuzz run screen_entry` (from a copy of the seeds) | **93 runs in 124 s, no crash** | pins-5 |
| `cargo +nightly-2026-12-30 fuzz run pin_pad` | **68 runs in 131 s, no crash** | pins-5 |
| cargo-mutants over a **slice** of `screen_entry.rs` (`--examine-re` on the lines 119/123/148/149/155: 16 listed, 12 of them on the plan's rows #14–#24) | **16 tested in 3 min: 13 caught, 3 missed** (in place, the unit tests as judge); 11 of the 12 on the plan's lines caught | pins-9 |
| cargo-mutants, the rest of the file (rows #1–#13, #25–#40) | **not measured** (unsliced: 2566 mutants, an hour was not enough — pins-6) | — |

Every round: 0 egress decisions. Two of the 23 tests and the fuzz harness's text parser were
wrong as first written and were fixed with their reason (kill-plan §E; the parser took a mutated
seed line as a 25-character tap — pins-3). cargo-mutants, as the HP has it (27.1.0): `--offline`
and `--locked` are not its flags (the config carries them — once, or cargo refuses); `--in-place`
takes no `--jobs`, and is needed, since the tree it copies cannot build `specte-model` (the
integration tests include files of `docs/`); `--lib` for the test run is the config key
`additional_cargo_test_args` only; `--test-package specte-model` is accepted.

## What was added

| where | what |
|---|---|
| `rust/model/src/tests/screen_entry_mutants.rs` (23 tests, registered in `tests/mod.rs`) | one test per row or group of rows of the kill plan: `enter` (`$pop`, `$pipeline`, `$self`, the error alert, the boot with a card, the automatic rows), `text_row_buffer`, `key_taken` (digit, `h`, `/`, the left arrow, the close key, a foreign key), `show_screen` (the mask, the shuffled pad, the unshuffled pads), `start_pipeline`/`next_stage`. A wallet whose card answers `card_pin_tries` (`Card`) reaches the boot block no existing test reached |
| `rust/model/src/tests/screen_entry_props.rs` | proptest: random sequences of taps, presses, lifts, feeds and resets on `pin.enter`, `numeric.account`, `derivation.input`, with the invariants the touch tier names (`tools/differential/touch.py` `violations`, read only) and a twin model fed mirrored digits (the pairing of the masked pad) |
| `rust/fuzz-driver/tests/screen_entry_props.rs` | the same invariants through the **public** API of the model, run by the `cargo test` of the workspace |
| `rust/Cargo.toml` | `[workspace.dependencies] proptest = "=1.12.0"`, `workspace.exclude = ["fuzz-driver/fuzz"]` |
| `rust/model/Cargo.toml`, `rust/fuzz-driver/Cargo.toml` | `[dev-dependencies] proptest = { workspace = true }` (the host alone) |
| `rust/fuzz-driver/fuzz/` | the cargo-fuzz crate (its own `[workspace]`, the `ur` patch of the root, `libfuzzer-sys = "=0.4.13"`): `src/lib.rs` (bytes → events → model calls, the invariants), `fuzz_targets/screen_entry.rs`, `fuzz_targets/pin_pad.rs`, and a text seed corpus under `corpus/screen_entry/` (9 cases) and `corpus/pin_pad/` (4) |
| `rust/.cargo/mutants.toml` | cargo-mutants: offline and locked for every cargo call, `timeout_multiplier = 2.0`, only `model/src/**` examined, tests/benches/examples excluded |
| `.gitignore` | what the fuzz crate builds and finds |

**`rust/Cargo.lock` was not updated** (no cargo on the authoring host): see "The lockfile".

## The lockfile — before anything else (one online step, or from the index snapshot)

`proptest` is a new dev-dependency of `specte-model` and `specte-fuzz-driver`, so every
`--locked` command below fails until the lockfile holds it. In the stage, with the index
reachable once:

```
cd rust
cargo metadata --format-version 1 > /dev/null      # adds the missing packages, moves nothing else
git diff --stat Cargo.lock                          # additions only: proptest 1.12.0 and its tree
cargo vendor <vendor-dir>                           # the lane's vendor step, as before
```

Packages to add, exactly: **`proptest = "=1.12.0"`** plus whatever it resolves to — proptest
1.12.0's own dependencies as the index has them on 2026-12-31 (the proptest 1.x tree: `bit-set`,
`rand 0.9.x`, `rand_core`, `regex-syntax`, `rusty-fork`, `tempfiles`, … — exact versions are
whatever `cargo metadata` writes; the author could not read the index and names none). The fuzz
crate has its own `Cargo.lock` (`rust/fuzz-driver/fuzz/Cargo.lock`, written by its first build;
`libfuzzer-sys` is exactly pinned, its few build dependencies are not) — commit it or not, as
the lane's policy says; nothing in the workspace reads it.

## The commands, inside the HP VM's stage dir

Every command with what it must print on success. A test that fails on the unmutated tree is a
wrong test and is written up as such; no criterion is relaxed to get a pass.

1. **The killing tests** (the heart):
   ```
   cd rust
   cargo test -p specte-model --offline --locked --lib tests::screen_entry_mutants
   ```
   Must print `running 23 tests` … `23 passed; 0 failed; 0 ignored`.
2. **The property tests** (in the crate, and through the public API):
   ```
   cargo test -p specte-model --offline --locked --lib tests::screen_entry_props
   cargo test -p specte-fuzz-driver --offline --locked --test screen_entry_props
   ```
   Each must print `1 passed`. A proptest failure prints its minimal failing sequence — keep it.
3. **Nothing else moved** — the whole workspace as the gate runs it:
   ```
   cargo test --workspace --offline --locked
   cargo build -p specte-model --offline --locked --no-default-features
   ```
   `test result: ok.` everywhere (the story replay included); the `no_std` build still builds
   (the new tests and `proptest` are dev-only). And the workspace root does not see the fuzz
   crate: `cargo metadata --offline --locked --no-deps --format-version 1 | grep -c
   '"specte-fuzz"'` prints `0`.
4. **The mutation slice with the unit tests in the judge** — measured once, on a slice (pins-9),
   and why it is a slice: unsliced, cargo-mutants finds 2566 mutants for this file under its own
   grammar (`--file` filters nothing) and an hour in place did not finish them (pins-6). The slice
   is the plan's rows #14–#24, taken by a regex on the line numbers of the mutant names:
   ```
   cd rust
   cargo mutants --list --test-package specte-model --examine-re 'screen_entry\.rs:(119|123|148|149|155):'   # the record: 16
   cargo mutants --in-place --test-package specte-model --timeout 180 \
       --examine-re 'screen_entry\.rs:(119|123|148|149|155):' --output ../build/mutants-inplace
   ```
   with `additional_cargo_test_args = ["--lib"]` in the config of the guest's copy (the unit tests
   as the judge). Printed: `16 mutants tested in 3m: 3 missed, 13 caught`. A copy-based run needs
   `--lib` among the *cargo* args (`additional_cargo_args`) and not among the test args, and the
   vendor by an absolute path in `$HOME/.cargo/config.toml` — it failed twice on that in pins-9
   and has not yet been run to a verdict that way. A row that is `missed` is a wrong hypothesis or
   an equivalent: kill-plan §F says which, per mutant.
5. **The fuzz targets** (nightly, host only, outside the workspace). Once, for the fuzz crate's
   own workspace (its `Cargo.lock` is committed; its vendor is unpacked by the job beside it):
   ```
   cd rust/fuzz-driver/fuzz
   cargo +nightly-2026-12-30 fetch                 # once, where the index is reachable
   ```
   Then, each for two minutes (bounded on purpose), **from a copy of the seed corpus** (the run
   adds units to it), and with `RUSTUP_TOOLCHAIN` unset so that `+nightly-2026-12-30` is what
   cargo-fuzz's own cargo calls use:
   ```
   cp -a fuzz/corpus/screen_entry ../../../build/corpus-screen_entry
   env -u RUSTUP_TOOLCHAIN cargo +nightly-2026-12-30 fuzz run screen_entry -- -max_total_time=120 -runs=200000 <abs path of the copy>
   env -u RUSTUP_TOOLCHAIN cargo +nightly-2026-12-30 fuzz run pin_pad     -- -max_total_time=120 -runs=200000 <abs path of the copy>
   ```
   (`cargo fuzz` takes no `--offline`: the config beside the fuzz crate says `[net] offline`.
   Measured, pins-5: 93 and 68 runs, no crash.) Must print `Done … runs in … second(s)` and
   **no** `panicked at` / `ERROR: libFuzzer: deadly signal`. A crash is written under
   `fuzz/artifacts/<target>/`: keep it, its case is the finding (the panic line names the
   invariant and the step; a text case replays with `cargo +nightly-2026-12-30 fuzz run
   screen_entry <file>`). Without `-max_total_time` the run is unbounded — do not.

## What is NOT covered

- **The device.** The pointer is the harness's here (press/lift bookkeeping by the rule of
  `2e20165`); the real `Session::touch` of `specte-device`, its settle and hold timers and its
  geometry are the touch tier's (`tools/differential/touch.py`), not these tests. The four
  directed cases of `kill-plan.md` §C are for that tier; they were not added here (the
  directory belongs to another agent).
- **The legacy.** Nothing here compares to the legacy: every assertion is the port against its
  own documented behavior (`key_taken`, `show_screen`, `start_pipeline`, `eval`) and the tier's
  invariants.
- **Mutants outside `screen_entry.rs`.** The 23 tests also cover `keypad.rs` and parts of
  `lib.rs` (the widgets' mask, the pad keys) incidentally; no other file had its mutants
  enumerated or judged.
- **`Spec::load()` per iteration** in the fuzz targets (the `Spec` is not `Clone`): a
  millisecond-scale parse bounds the exec/s; a `reset` of a model, or a `Clone` spec, would
  remove it — a change to the model crate, not made here.
- **The equivalence argued, not run**: #40 of the plan (`227:40`) is equivalent on `spec.json`
  as it stands and is killed only by the injected pipeline; #22 and #34 rest on a foreign key
  being refused (`act` → "no transition for …"), which is the model's contract, not a story's.
- **Nothing was executed.** Every count above (`23`, `9`, `4`) is what was written, not what
  ran; the first command of the HP run is the record.
