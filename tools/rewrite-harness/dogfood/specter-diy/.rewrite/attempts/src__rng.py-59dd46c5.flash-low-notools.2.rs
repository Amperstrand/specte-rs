//! Port of `rng.py`: hardware-TRNG-backed random bytes with a stall/dead
//! sanity check, an entropy pool mixed with SHA-512, and the unit tests.

use std::sync::Mutex;

use sha2::{Digest, Sha512};

/// The rolling entropy pool, seeded with 64 copies of b"7" as in the module.
/// Width: u8 bytes, length fixed at 64 (SHA-512 digest size); no overflow.
static ENTROPY_POOL: Mutex<[u8; 64]> = Mutex::new([0x37u8; 64]);

/// Fixed-point scale (Q32) used by `_expected_distinct`.
const _FP: u64 = 1u64 << 32;

/// Override installed by tests in place of the OS TRNG source.
static TRNG_OVERRIDE: Mutex<Option<Box<dyn Fn(usize) -> Vec<u8> + Send>>> = Mutex::new(None);

/// Trait mirroring `errors.BaseError`; `RNGError` is one of its subclasses.
pub trait BaseError: std::fmt::Debug {
    /// Access to the concrete type for downcasting, mirroring Python's
    /// `issubclass(..., BaseError)` / `except RNGError` behaviour.
    fn as_any(&self) -> &dyn std::any::Any;
}

/// Raised when the hardware TRNG output fails a basic sanity check.
#[derive(Debug)]
pub struct RNGError;

impl BaseError for RNGError {
    fn as_any(&self) -> &dyn std::any::Any {
        self
    }
}

impl RNGError {
    /// Readable alert name used by callers.
    pub const NAME: &'static str = "RNG Error";
}

/// Source of TRNG bytes (`os.urandom` / `/dev/urandom` in Python).
/// The OS read lives here and nowhere else; tests replace this whole
/// function. Panics only if no backend and no test override is installed.
fn get_trng_bytes(nbytes: usize) -> Vec<u8> {
    let guard = TRNG_OVERRIDE.lock().unwrap();
    match guard.as_ref() {
        Some(f) => f(nbytes),
        // No hardware access is permitted in this port; without an override
        // there is no entropy source, which is a programmer error.
        None => panic!("no TRNG backend available; install a test override"),
    }
}

/// Expected number of distinct byte values in `nbytes` of healthy output.
///
/// 256 * (1 - (255/256)**nbytes), floored. Computed in fixed point rather
/// than floats so the threshold is identical on every build.
/// Width: u64 suffices - all intermediates stay below 2^64 because the
/// Q32 factors `r` and `b` are each < 2^32 before every multiply.
fn _expected_distinct(nbytes: u64) -> u64 {
    // (255/256)**nbytes in Q32, by repeated squaring
    let mut r: u64 = _FP;
    let mut b: u64 = (255u64 * _FP) / 256;
    let mut n = nbytes;
    while n != 0 {
        if n & 1 != 0 {
            r = (r * b) / _FP;
        }
        b = (b * b) / _FP;
        n >>= 1;
    }
    (256u64 * (_FP - r)) / _FP
}

/// Detect a stalled or failed TRNG: no single byte may cover more than half
/// the buffer (for n >= 8), and the distinct-value count must be at least
/// half of `_expected_distinct(n)`. Skipped for buffers shorter than 4.
fn _looks_dead(data: &[u8]) -> bool {
    let n = data.len();
    if n < 4 {
        return false;
    }
    let mut counts = [0u64; 256];
    let mut top: u64 = 0;
    for &byte in data {
        let c = counts[byte as usize] + 1;
        counts[byte as usize] = c;
        if c > top {
            top = c;
        }
    }
    // below 8 bytes a majority value is plausible in healthy output,
    // so only the count check applies there
    if n >= 8 && top * 2 > n as u64 {
        return true;
    }
    let distinct = counts.iter().filter(|&&c| c > 0).count() as u64;
    2 * distinct < _expected_distinct(n as u64)
}

/// Install a replacement TRNG source (used by the tests only).
fn set_trng_override(f: Option<Box<dyn Fn(usize) -> Vec<u8> + Send>>) {
    *TRNG_OVERRIDE.lock().unwrap() = f;
}

/// Return `nbytes` of random data. TRNG output is sanity-checked, fed into
/// the entropy pool, and (for requests up to 64 bytes) mixed with the pool
/// via SHA-512. Requests above 64 bytes return the raw TRNG output.
///
/// Errors with `RNGError` when the TRNG output fails the sanity check.
pub fn get_random_bytes(nbytes: usize) -> Result<Vec<u8>, RNGError> {
    let d = get_trng_bytes(nbytes);
    if _looks_dead(&d) {
        return Err(RNGError);
    }
    feed(&d);
    let mut pool = ENTROPY_POOL.lock().unwrap();
    if nbytes > 64 {
        Ok(d)
    } else {
        let mut h = Sha512::new();
        h.update(pool.as_slice());
        h.update(&d);
        let digest = h.finalize();
        // Python reads the pool before hashing but reassigns it after; the
        // module replaces the pool with the digest either way.
        *pool = digest.into();
        Ok(digest.into_iter().take(nbytes).collect())
    }
}

/// Hash together the entropy pool and `data`; the digest becomes the new pool.
pub fn feed(data: &[u8]) {
    let mut pool = ENTROPY_POOL.lock().unwrap();
    let mut h = Sha512::new();
    h.update(pool.as_slice());
    h.update(data);
    let digest = h.finalize();
    *pool = digest.into();
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Serialises the tests that mutate the shared pool / TRNG override.
    static TEST_LOCK: Mutex<()> = Mutex::new(());

    struct Restore {
        _guard: std::sync::MutexGuard<'static, ()>,
        pool: [u8; 64],
    }

    impl Restore {
        fn new() -> Self {
            let guard = TEST_LOCK.lock().unwrap();
            let pool = *ENTROPY_POOL.lock().unwrap();
            set_trng_override(None);
            Restore { _guard: guard, pool }
        }
    }

    impl Drop for Restore {
        fn drop(&mut self) {
            *ENTROPY_POOL.lock().unwrap() = self.pool;
            set_trng_override(None);
        }
    }

    #[test]
    fn test_looks_dead_ignores_short_repeated_buffers() {
        assert!(!_looks_dead(b""));
        assert!(!_looks_dead(b"\x00"));
        assert!(!_looks_dead(b"\x00\x00\x00"));
        assert!(!_looks_dead(b"\xff\xff\xff"));
    }

    #[test]
    fn test_looks_dead_rejects_repeated_buffers_from_four_bytes() {
        assert!(_looks_dead(b"\x00\x00\x00\x00"));
        assert!(_looks_dead(b"\xff\xff\xff\xff"));
        assert!(_looks_dead(&[0x11u8; 32]));
    }

    #[test]
    fn test_looks_dead_allows_non_repeated_buffers() {
        assert!(!_looks_dead(b"\x00\x00\x00\x01"));
        assert!(!_looks_dead(&(0u8..32).collect::<Vec<u8>>()));
    }

    #[test]
    fn test_get_random_bytes_raises_before_feeding_dead_output() {
        let _r = Restore::new();
        *ENTROPY_POOL.lock().unwrap() = [b'A'; 64];
        set_trng_override(Some(Box::new(|nbytes: usize| vec![0u8; nbytes])));

        let mut raised = false;
        if get_random_bytes(32).is_err() {
            raised = true;
        }
        if !raised {
            panic!("Expected RNGError for repeated TRNG output");
        }

        assert_eq!(*ENTROPY_POOL.lock().unwrap(), [b'A'; 64]);
    }

    #[test]
    fn test_get_random_bytes_handles_zero_length_requests() {
        // apps/getrandom.py rejects num_bytes < 0 but permits 0, so a host
        // can reach this: _looks_dead(b"") is False, feed(b"") still advances
        // the pool, and the caller gets an empty result rather than an error
        let _r = Restore::new();
        *ENTROPY_POOL.lock().unwrap() = [b'A'; 64];
        set_trng_override(Some(Box::new(|_: usize| Vec::new())));

        assert_eq!(get_random_bytes(0).unwrap(), Vec::<u8>::new());
        assert_ne!(*ENTROPY_POOL.lock().unwrap(), [b'A'; 64]);
    }

    #[test]
    fn test_get_random_bytes_keeps_one_byte_requests_working() {
        let _r = Restore::new();
        set_trng_override(Some(Box::new(|nbytes: usize| vec![0u8; nbytes])));
        assert_eq!(get_random_bytes(1).unwrap().len(), 1);
    }

    #[test]
    fn test_get_random_bytes_returns_requested_length_for_live_output() {
        let _r = Restore::new();
        set_trng_override(Some(Box::new(|nbytes: usize| (0..nbytes as u8).collect())));
        assert_eq!(get_random_bytes(32).unwrap().len(), 32);
    }

    #[test]
    fn test_looks_dead_rejects_partially_stalled_output() {
        let mut a = vec![0u8; 31];
        a.push(0x2a);
        assert!(_looks_dead(&a));
        let mut b = vec![0u8; 26];
        b.extend(1u8..7);
        assert!(_looks_dead(&b));
    }

    #[test]
    fn test_looks_dead_rejects_majority_stall_that_survives_counting() {
        // these have enough distinct values to pass a plain distinct-count
        // threshold, but are mostly one repeated byte
        // 16 bytes = 12-word seed entropy: 13 zeros + 3 live bytes
        let mut a = vec![0u8; 13];
        a.extend(1u8..4);
        assert!(_looks_dead(&a));
        // 32 bytes = 24-word seed entropy: 25 zeros + 7 live bytes
        let mut b = vec![0u8; 25];
        b.extend(1u8..8);
        assert!(_looks_dead(&b));
        // 96 of 128 bytes stalled
        let mut c = vec![0u8; 96];
        c.extend(1u8..33);
        assert!(_looks_dead(&c));
    }

    #[test]
    fn test_looks_dead_rejects_low_variety_without_a_majority_value() {
        // no value covers half the buffer, but 8 distinct values in 32 bytes
        // is ~2^-111 for healthy output (expected is ~30)
        let mut a = Vec::new();
        for _ in 0..4 {
            a.extend(0u8..8);
        }
        assert!(_looks_dead(&a));
        // 1000 bytes with 40 distinct values - passes any fixed cap of 32
        let mut b = Vec::new();
        for _ in 0..25 {
            b.extend(0u8..40);
        }
        assert!(_looks_dead(&b));
    }

    #[test]
    fn test_looks_dead_allows_healthy_long_buffers() {
        // distinct byte values saturate at 256, so the threshold cannot grow
        // with n - 245 distinct values in 1000 bytes is healthy TRNG output
        let mut data: Vec<u8> = (0u8..245).collect();
        data = data.repeat(4);
        data.extend(0u8..20);
        assert_eq!(data.len(), 1000);
        let mut seen = data.clone();
        seen.sort_unstable();
        seen.dedup();
        assert_eq!(seen.len(), 245);
        assert!(!_looks_dead(&data));
    }

    /// Exact port of CPython's MT19937 (`random.Random(int)`), enough for
    /// `getrandbits(8)`: a single 32-bit seed word, init_by_array seeding.
    struct Mt19937 {
        mt: [u32; 624],
        idx: usize,
    }

    impl Mt19937 {
        fn new(seed: u32) -> Self {
            let mut mt = [0u32; 624];
            mt[0] = seed;
            for i in 1..624 {
                mt[i] = 1812433253u32
                    .wrapping_mul(mt[i - 1] ^ (mt[i - 1] >> 30))
                    .wrapping_add(i as u32);
            }
            let key = [seed];
            let mut i = 1usize;
            let mut j = 0usize;
            for _ in 0..624 {
                mt[i] = (mt[i] ^ (mt[i - 1] ^ (mt[i - 1] >> 30)).wrapping_mul(1664525))
                    .wrapping_add(key[j])
                    .wrapping_add(j as u32);
                i += 1;
                j += 1;
                if i >= 624 {
                    mt[0] = mt[623];
                    i = 1;
                }
                if j >= key.len() {
                    j = 0;
                }
            }
            for _ in 0..623 {
                mt[i] = (mt[i] ^ (mt[i - 1] ^ (mt[i - 1] >> 30)).wrapping_mul(1566083941))
                    .wrapping_sub(i as u32);
                i += 1;
                if i >= 624 {
                    mt[0] = mt[623];
                    i = 1;
                }
            }
            mt[0] = 0x8000_0000;
            Mt19937 { mt, idx: 624 }
        }

        fn genrand_u32(&mut self) -> u32 {
            if self.idx >= 624 {
                for i in 0..624 {
                    let y = (self.mt[i] & 0x8000_0000) | (self.mt[(i + 1) % 624] & 0x7fff_ffff);
                    let next = self.mt[(i + 397) % 624] ^ (y >> 1);
                    self.mt[i] = if y & 1 != 0 {
                        next ^ 0x9908_b0df
                    } else {
                        next
                    };
                }
                self.idx = 0;
            }
            let mut y = self.mt[self.idx];
            self.idx += 1;
            y ^= y >> 11;
            y ^= (y << 7) & 0x9d2c_5680;
            y ^= (y << 15) & 0xefc6_0000;
            y ^= y >> 18;
            y
        }

        fn getrandbits8(&mut self) -> u8 {
            (self.genrand_u32() >> 24) as u8
        }
    }

    #[test]
    fn test_looks_dead_passes_healthy_random_output() {
        // guards against a threshold tight enough to reject healthy hardware.
        // A seeded PRNG rather than os.urandom: the thresholds do have a
        // non-zero false rejection rate, which over enough CI runs would
        // eventually flake. Uniform independent bytes are what the check is
        // specified against, so a fixed stream (exact MT19937 port) tests
        // the same property without the dice roll.
        let mut prng = Mt19937::new(0x5EED_BEEF);
        for nbytes in [4usize, 8, 16, 32, 64, 128, 1000] {
            for _ in 0..100 {
                let data: Vec<u8> = (0..nbytes).map(|_| prng.getrandbits8()).collect();
                assert!(!_looks_dead(&data));
            }
        }
    }

    #[test]
    fn test_expected_distinct_matches_the_closed_form() {
        for nbytes in [1u64, 4, 8, 16, 32, 64, 128, 256, 512, 1000] {
            let r = 255.0f64 / 256.0f64;
            let expected = (256.0f64 * (1.0f64 - r.powf(nbytes as f64))) as u64;
            assert_eq!(_expected_distinct(nbytes), expected);
        }
    }

    #[test]
    fn test_get_random_bytes_checks_trng_on_the_raw_path() {
        // requests over 64 bytes return TRNG output directly, without mixing
        // in the entropy pool, so the sanity check is the only defence there
        let _r = Restore::new();
        set_trng_override(Some(Box::new(|nbytes: usize| vec![0u8; nbytes])));
        let mut raised = false;
        if get_random_bytes(100).is_err() {
            raised = true;
        }
        if !raised {
            panic!("Expected RNGError for dead TRNG output above 64 bytes");
        }
    }

    #[test]
    fn test_get_random_bytes_returns_raw_trng_above_64_bytes() {
        let _r = Restore::new();
        set_trng_override(Some(Box::new(|nbytes: usize| (0..nbytes as u8).collect())));
        let expected: Vec<u8> = (0u8..100).collect();
        assert_eq!(get_random_bytes(100).unwrap(), expected);
    }

    #[test]
    fn test_rng_error_is_a_base_error() {
        // BaseError subclasses get a readable alert in specter.py instead of
        // an "unexpected error" traceback
        let e: Box<dyn BaseError> = Box::new(RNGError);
        assert!(e.as_any().downcast_ref::<RNGError>().is_some());
        assert_eq!(RNGError::NAME, "RNG Error");
    }
}
