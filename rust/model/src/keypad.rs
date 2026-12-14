//! Shuffled keypad ordering for the PIN pad (`src/gui/screens/input.py:227-236`):
//! the [`RandomBytes`] seam, unbiased rejection sampling via [`shuffle_keys_from_bytes`],
//! and the deterministic splitmix64 fallback [`shuffle_keys`].

use alloc::string::String;
use alloc::vec::Vec;

/// Random bytes for the order of a shuffled keypad (the PIN pad, `src/gui/screens/input.py:
/// 227-236`).
///
/// A model has one or none (`Model::with_random_bytes`). Where one is given, every showing of a
/// shuffled keypad asks it for bytes and ignores the clock; where none is given, or where
/// [`RandomBytes::fill`] returns `false` (or rejects too many out-of-range tail bytes), the order
/// falls back to the clock ([`crate::Clock`]) so the pad still changes without adding a refusal or
/// a new screen.
///
/// The model asks for a `Send` source: the simulator shares one model between its threads.
pub trait RandomBytes: Send {
    /// Fills `bytes` with random bytes and returns `true`, or returns `false` when no bytes could
    /// be read.
    fn fill(&mut self, bytes: &mut [u8]) -> bool;
}

/// `keys` in a new order: a Fisher-Yates shuffle driven by a counter-based generator
/// (splitmix64), used when a model has no [`RandomBytes`] source or when that source refuses.
pub fn shuffle_keys(keys: &[String], seed: u64) -> Vec<String> {
    let mut out: Vec<String> = keys.to_vec();
    let mut x = seed;
    for i in (1..out.len()).rev() {
        x = x.wrapping_add(0x9E3779B97F4A7C15);
        let mut z = x;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58476D1CE4E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D049BB133111EB);
        z ^= z >> 31;
        out.swap(i, (z % (i as u64 + 1)) as usize);
    }
    out
}

/// Maximum rejected bytes tolerated per cell before treating the source as stuck and falling back
/// to the clock. For `n <= 10` the rejection probability per draw is at most 6/256, so 64
/// consecutive rejections has probability below 10^-104 for uniform bytes.
const MAX_REJECTIONS_PER_CELL: usize = 64;

/// `keys` in a new order drawn from `source`, following the legacy PIN keypad
/// (`src/gui/screens/input.py:227-236`): starts from `keys` in sorted order (`"0"`..=`"9"` for
/// the ten digits), removes one key per draw until one remains, and puts the last remaining key at
/// the end (behind the clear key on the PIN pad).
///
/// Uses unbiased rejection sampling instead of the legacy's raw `byte % len(buttons)`: for a
/// remaining count `n`, bytes at or above `256 - (256 % n)` are discarded and redrawn. Raw modulo
/// over 256 values gives a 26:25 (~4%) bias on ten digits (`256 = 25 * 10 + 6`). Rejection removes
/// that bias so every permutation is equally likely; for bytes below the cutoff the order matches
/// the legacy byte for byte, and nothing recorded or signed depends on the layout.
///
/// Returns `None` if `keys.len() > 256`, if `source.fill` returns `false`, or if more than
/// [`MAX_REJECTIONS_PER_CELL`] bytes are rejected for a single cell; the caller then falls back to
/// [`shuffle_keys`] with the clock.
pub fn shuffle_keys_from_bytes(
    keys: &[String],
    source: &mut dyn RandomBytes,
) -> Option<Vec<String>> {
    if keys.len() <= 1 {
        return Some(keys.to_vec());
    }
    if keys.len() > 256 {
        return None;
    }
    let mut pool = keys.to_vec();
    pool.sort();
    let mut out = Vec::with_capacity(pool.len());
    while pool.len() > 1 {
        let n = pool.len();
        let limit = 256 - (256 % n);
        let mut byte = [0u8; 1];
        let mut chosen = None;
        for _ in 0..MAX_REJECTIONS_PER_CELL {
            if !source.fill(&mut byte) {
                return None;
            }
            let v = usize::from(byte[0]);
            if v < limit {
                chosen = Some(v % n);
                break;
            }
        }
        let idx = chosen?;
        out.push(pool.remove(idx));
    }
    if let Some(last) = pool.pop() {
        out.push(last);
    }
    Some(out)
}
