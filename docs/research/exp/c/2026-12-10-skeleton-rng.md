# EXP-C, step 1: a typed skeleton before the model, and its share of the port (2026-12-10)

Experiment `EXP-C` (priority 3, registry `docs/research/registry.json`). This step is the first two lines
of its method, the ones that need no model: pick one bounded subsystem of the legacy firmware, generate
its Rust skeleton mechanically, and measure how much of the finished port that skeleton already is. The
two arms with a model (method lines 3 and 4: the harness with and without the skeleton) are not run, so
the experiment's question (does a cheap model do better on a skeleton?) is not answered here.

Tool: `tools/research/skeleton_rs.py` (`emit`, `measure`, `survey`). It reads the Python AST and the calls
the rewrite harness recorded from the legacy module; it calls no model, executes nothing of the legacy
tree and copies no recorded result into the skeleton. The numbers and the raw outputs of this step are in
`2026-12-10-skeleton-measure.json` next to this file.

## The subsystem

`src/rng.py` of the legacy firmware, read at `fa39eb7`: the entropy source and its stall check. 116 lines,
5 functions, 1 class, 2 module values, one dependency on another firmware module (`errors.BaseError`), pure
logic except one file read, 16 tests in `test/tests_native/test_rng.py`, 67 recorded calls
(`tools/rewrite-harness/dogfood/specter-diy/.rewrite/vectors/src__rng.py.json`, recorded from `8eab8c3`). `src` and `test` differ between
`fa39eb7` and `8eab8c3` in one file only (`src/apps/xpubs/xpubs.py`, 12 lines), so the module and its test are
the same. It was chosen because it is the one module port that passed every gate of the harness, so it is the
one with a finished port to compare with: `tools/rewrite-harness/dogfood/specter-diy/.rewrite/out/src/rng.rs`, 424 lines. The baseline
run that produced it (README of the harness): done in 3 attempts, 150 s of model time, 45k tokens.

## What was generated

22 holes in a file of 173 lines (69 without the tests, 104 tests):

| part | generated before any model | left as a hole |
|---|---|---|
| module values | `static ENTROPY_POOL: Mutex<[u8; 64]>` (reassigned under `global` by `feed`), `const _FP: u64` | nothing |
| class | `pub struct RNGError` with `pub const NAME: &str` | the base type: `BaseError` lives in `errors` (1 hole) |
| call graph, fill order | `get_trng_bytes`, `_expected_distinct`, `_looks_dead`, `feed`, `get_random_bytes`; no cycle | nothing |
| signatures | 5 of 5, every parameter and return typed | nothing |
| function bodies | nothing | 5 holes |
| tests | 16 `#[test] fn` with the source name, line range, number of assertions, functions called and patched | 16 bodies and one guard for setUp and tearDown |

Where each type came from (the first source in the tool's order wins):

| function | parameters (source of the type) | return | recorded calls |
|---|---|---|---|
| `get_trng_bytes` | `nbytes`: `u64` (test patch parameter) | `Vec<u8>` (one return expression of a type the rules do not give) | 0 |
| `_expected_distinct` | `nbytes`: `u64` (recorded call) | `u64` | 38 |
| `_looks_dead` | `data`: `&[u8]` (recorded call) | `bool` | 29 |
| `get_random_bytes` | `nbytes`: `u64` (test call site test/tests_native/test_rng.py:44) | `Vec<u8>` (one return expression of a type the rules do not give) | 0 |
| `feed` | `data`: `&[u8]` (call site in get_random_bytes) | `()` | 0 |

The skeleton compiles as generated: `cargo check` exits 0 with one warning (the dependency `sha2` is
unused while the holes are empty), and `cargo test` compiles and runs the 16 tests, which fail with
`not yet implemented`. So a model that fills holes starts from a crate that passes the compile gate.

## Measured: the share of the accepted port

The skeleton against the finished port, both read by the harness's own Rust scanner (`contracts_rs.parse_rust`).

| measure | skeleton | port | common | share of the port |
|---|---|---|---|---|
| code tokens, whole file | 487 | 2582 | 380 | 14.7% |
| code tokens, without the tests | 224 | 692 | 156 | 22.5% |
| code tokens, the tests | 263 | 1890 | 224 | 11.8% |
| named items (functions, tests, module values, types) | 26 | 32 | 26 | 81.2% |

A code token is the file without comments and whitespace. "Common" is a longest common subsequence, so a
token counts only when it stands in both files in the same order. Control: the skeleton against itself gives
100%.

Items of the port that the skeleton does not have (all added by the model for its own design): the function
`set_trng_override`, the static `TRNG_OVERRIDE` and `TEST_LOCK`, the trait `BaseError`, the structs `Restore`
and `Mt19937` (a test-only port of CPython's PRNG). The port has 6 functions, 16 tests, 5 module values and 5
types; the skeleton has 5, 16, 3 and 2.

Signatures of the 5 functions that both files have: 3 are the same to the letter, 5 are the same by family,
and all 5 return types are the same to the letter. The two differences are one convention: the skeleton
writes a Python int never seen negative as `u64`, the port wrote `nbytes` as `usize` (in `get_trng_bytes`
and `get_random_bytes`).

| function | skeleton | port |
|---|---|---|
| `get_trng_bytes` | `(nbytes: u64) -> Vec<u8>` | `(nbytes: usize) -> Vec<u8>` |
| `_expected_distinct` | `(mut nbytes: u64) -> u64` | `(nbytes: u64) -> u64` |
| `_looks_dead` | `(data: &[u8]) -> bool` | `(data: &[u8]) -> bool` |
| `get_random_bytes` | `(nbytes: u64) -> Result<Vec<u8>, RNGError>` | `(nbytes: usize) -> Result<Vec<u8>, RNGError>` |
| `feed` | `(data: &[u8]) -> ()` | `(data: &[u8]) -> ()` |

Lines, for orientation only (a line counts when the same normalised line is anywhere in the skeleton, so
`}` counts): 318 code lines in the port, 104 of them in the skeleton;
33 doc-comment lines, 1 of them in the skeleton.

## The generator on the other modules that have tests

Same rules, no recorded calls (only `rng` has a vectors file) and no port to compare with. "Complete" means
the rules gave every parameter and the return a type; whether those types are right is unchecked here.

| module | functions | methods | parameters | typed | complete signatures | tests |
|---|---|---|---|---|---|---|
| `src/rng.py` | 5 | 0 | 5 | 5 | 5 | 16 |
| `src/errors.py` | 0 | 0 | 0 | 0 | 0 | 16 |
| `src/helpers.py` | 15 | 0 | 31 | 21 | 5 | 1 |
| `src/platform.py` | 21 | 8 | 7 | 4 | 14 | 3 |
| `src/apps/compatibility.py` | 2 | 1 | 2 | 0 | 0 | 1 |
| `src/apps/wallets/manager.py` | 0 | 24 | 0 | 0 | 0 | 30 |
| `src/apps/wallets/wallet.py` | 0 | 28 | 0 | 0 | 0 | 53 |

Together: 45 parameters of module-level functions, 30 typed; 24 of 43 module-level functions complete (19 not); 61 methods in classes, none of them typed: the generator reads module-level functions only.

## Commands

```
S=<scratch>; mkdir -p $S/legacy; cp -r <legacy checkout>/src <legacy checkout>/test $S/legacy/   # a copy
python3 tools/research/skeleton_rs.py emit --root $S/legacy --module src/rng.py \
  --vectors tools/rewrite-harness/dogfood/specter-diy/.rewrite/vectors/src__rng.py.json --deps 'sha2 = "0.10"' --commit fa39eb7 --out $S/skeleton-rng
cd $S/skeleton-rng && CARGO_TARGET_DIR=$S/target cargo check --offline      # exit 0
cd $S/skeleton-rng && CARGO_TARGET_DIR=$S/target cargo test --offline       # 16 run, 16 fail (todo!)
python3 tools/research/skeleton_rs.py measure --skeleton $S/skeleton-rng/src/lib.rs \
  --final tools/rewrite-harness/dogfood/specter-diy/.rewrite/out/src/rng.rs --json $S/measure-rng.json
python3 tools/research/skeleton_rs.py survey --root $S/legacy --modules src/rng.py src/errors.py \
  src/helpers.py src/platform.py src/apps/compatibility.py src/apps/wallets/manager.py \
  src/apps/wallets/wallet.py --vectors-dir tools/rewrite-harness/dogfood/specter-diy/.rewrite/vectors
```

Wall time: `emit`, `measure` and `survey` together 1 s; `cargo check` 1.98 s in a warm build directory, as cargo reported it.

## The skeleton that was generated

Without the tests, as written to `src/lib.rs`:

```rust
//! Skeleton of `src/rng.py` of the legacy firmware at fa39eb7, made by
//! tools/research/skeleton_rs.py before any model was called. Everything outside a
//! `hole` is mechanical: fill each hole, then delete its marker and the `allow` lines.
//! Firmware modules this one imports (port them first): `errors`.
//! Other imports, each to be replaced by a crate or a hole: `hashlib`, `os`.
//! Fill order, callees before callers: `get_trng_bytes`, `_expected_distinct`, `_looks_dead`, `feed`, `get_random_bytes`. No cycle.

use std::sync::Mutex;

/// Source: src/rng.py:7. Reassigned under `global` by feed, so it is a locked static.
pub static ENTROPY_POOL: Mutex<[u8; 64]> = Mutex::new([0x37; 64]);

/// Source: src/rng.py:24.
#[allow(dead_code)]
const _FP: u64 = 4294967296;

/// Raised when the hardware TRNG output fails a basic sanity check.
/// Source: src/rng.py:18-21, `class RNGError(BaseError)`.
/// Hole k1 (base type): the base `BaseError` is not in this module. Port it first and make `RNGError` one of its error cases.
#[derive(Debug)]
pub struct RNGError;
impl RNGError {
    /// Source: the class attribute `NAME`.
    pub const NAME: &'static str = "RNG Error";
}

/// Source: src/rng.py:13-15.
/// Reaches outside the module (a file, a device).
/// Hole h1 (body): 0 recorded call(s) are replayed through this function; the tests reach it through module state only.
#[allow(unused_variables)]
pub fn get_trng_bytes(nbytes: u64) -> Vec<u8> {
    todo!("hole h1: the body of `get_trng_bytes` (src/rng.py:13-15)")
}

/// Expected number of distinct byte values in nbytes of healthy output.
/// Source: src/rng.py:27-42.
/// Hole h2 (body): 38 recorded call(s) are replayed through this function.
#[allow(dead_code)]
#[allow(unused_variables, unused_mut)]
fn _expected_distinct(mut nbytes: u64) -> u64 {
    todo!("hole h2: the body of `_expected_distinct` (src/rng.py:27-42)")
}

/// Detect a stalled or failed TRNG.
/// Source: src/rng.py:45-91.
/// Calls `_expected_distinct`.
/// Hole h3 (body): 29 recorded call(s) are replayed through this function.
#[allow(dead_code)]
#[allow(unused_variables)]
fn _looks_dead(data: &[u8]) -> bool {
    todo!("hole h3: the body of `_looks_dead` (src/rng.py:45-91)")
}

/// Source: src/rng.py:96-108.
/// Calls `get_trng_bytes`, `_looks_dead`, `feed`.
/// Hole h4 (body): 0 recorded call(s) are replayed through this function; the tests reach it through module state only.
#[allow(unused_variables)]
pub fn get_random_bytes(nbytes: u64) -> Result<Vec<u8>, RNGError> {
    todo!("hole h4: the body of `get_random_bytes` (src/rng.py:96-108)")
}

/// Source: src/rng.py:112-116.
/// Reassigns module state `entropy_pool`.
/// Hole h5 (body): 0 recorded call(s) are replayed through this function; the tests reach it through module state only.
#[allow(unused_variables)]
pub fn feed(data: &[u8]) -> () {
    todo!("hole h5: the body of `feed` (src/rng.py:112-116)")
}
```

The test module, its first two tests (16 in all):

```rust
#[cfg(test)]

mod tests {
    #[allow(unused_imports)]
    use super::*;

    // Source: test/tests_native/test_rng.py, class `RNGSanityCheckTest`: setUp and tearDown swap module state around each test. The port needs a guard that restores it.

    /// Source: test/tests_native/test_rng.py:24-28, 4 assertion(s). Calls `_looks_dead`.
    #[test]
    fn test_looks_dead_ignores_short_repeated_buffers() {
        todo!("hole t1: port the body of `test_looks_dead_ignores_short_repeated_buffers` (test/tests_native/test_rng.py:24)")
    }
    // ... one such pair per test
}
```

## What this does not say

- The 14.7 % is what two files share, one written by rules and one written by a model that never saw the
  skeleton. It is an upper bound on what a model would keep, not a measurement that the skeleton helps.
- One module of 116 lines, and the only one with recorded calls. The survey says the same rules leave
  19 of 43 module-level functions incomplete elsewhere and no method typed.
- Two of the five return types rest on one expression each that the rules could not type (`f.read(nbytes)`,
  `h.digest()[:nbytes]`); they were completed from how the result is used, which fits here and is checked by nothing.
- `u64` against `usize` is a convention. On the Cortex-M4 target `usize` is 32 bits, so the convention is
  not free; it is to be decided before a skeleton is used for the board.

## The paper this follows

`2504.07483` (Program Skeletons for Automated Program Translation, PLDI 2025) was read in full up to
Appendix C; the notes with section numbers are in its registry entry. For this experiment its Table 4 is the
part that matters: given the skeleton and the source fragment alone, its model still got 89 functions wrong;
with an input-output specification per fragment 61; with the specification and a check-and-refine loop 23.
The skeleton by itself moved little. The arm worth running is therefore a skeleton with a per-function
check, and the harness already has that check: the vector dispatcher replays recorded calls through one
free function at a time.
