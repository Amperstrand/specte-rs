//! Port of `rng.py`: same names, same behaviour, the unit tests ported below.
//!
//! Python integers are unbounded; the fixed-point arithmetic in
//! `_expected_distinct` fits comfortably in `u64` (values are Q32 fixed point,
//! products are at most `(2^32 - 1)^2 < 2^64`).

use std::fs::File;
use std::io::Read;
use std::sync::Mutex;

use sha2::Digest;

/// Raised when the hardware TRNG output fails a basic sanity check.
#[derive(Debug)]
pub struct RngError;

impl RngError {
    /// Readable alert name, as `RNGError.NAME` in the Python module.
    pub const NAME: &'static str = "RNG Error";

    /// Error message used when the TRNG output fails the sanity check.
    pub const MESSAGE: &'static str = "TRNG returned no entropy";
}

impl std::fmt::Display for RngError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(Self::MESSAGE)
    }
}

/// The analogue of subclassing `errors.BaseError`.
impl std::error::Error for RngError {}

/// Module-level mutable state, guarded so the tests can patch it like the
/// Python module does.
static ENTROPY_POOL: Mutex<[u8; 64]> = Mutex::new([b'7'; 64]);

/// The swappable TRNG source (`rng.get_trng_bytes` in Python).
type TrngFn = fn(usize) -> Vec<u8>;

static GET_TRNG_BYTES: Mutex<TrngFn> = Mutex::new(get_trng_bytes);

/// The one small I/O boundary: `os.urandom`, falling back to `/dev/urandom`.
fn get_trng_bytes(nbytes: usize) -> Vec<u8> {
    let mut buf = vec![0u8; nbytes];
    let mut f = File::open("/dev/urandom").expect("cannot open /dev/urandom");
    f.read_exact(&mut buf).expect("cannot read /dev/urandom");
    buf
}

/// Replace the TRNG source (test hook mirroring patching `rng.get_trng_bytes`).
pub fn set_get_trng_bytes(f: TrngFn) {
    *GET_TRNG_BYTES.lock().unwrap() = f;
}

/// Restore the default TRNG source (`tearDown` support).
pub fn reset_get_trng_bytes() {
    *GET_TRNG_BYTES.lock().unwrap() = get_trng_bytes;
}

/// Read the current entropy pool (test hook mirroring reading `rng.entropy_pool`).
pub fn entropy_pool() -> [u8; 64] {
    *ENTROPY_POOL.lock().unwrap()
}

/// Overwrite the entropy pool (test hook mirroring assigning `rng.entropy_pool`).
pub fn set_entropy_pool(pool: &[u8; 64]) {
    *ENTROPY_POOL.lock().unwrap() = *pool;
}

/// Fixed-point scale factor: 1.0 in Q32.
const _FP: u64 = 1u64 << 32;

/// Expected number of distinct byte values in `nbytes` of healthy output.
///
/// `256 * (1 - (255/256)**nbytes)`, floored. Computed in fixed point rather
/// than floats so the threshold is identical on every build.
fn _expected_distinct(nbytes: usize) -> u64 {
    // (255/256)**nbytes in Q32, by repeated squaring
    let mut r = _FP;
    let mut b = (255u64 * _FP) / 256;
    let mut n = nbytes as u64;
    while n != 0 {
        if n & 1 != 0 {
            r = (r * b) / _FP;
        }
        b = (b * b) / _FP;
        n >>= 1;
    }
    (256u64 * (_FP - r)) / _FP
}

/// Detect a stalled or failed TRNG.
///
/// Two checks: no single byte value may cover more than half the buffer (for
/// buffers of 8 bytes or more), and the number of distinct values must be at
/// least half of what healthy output gives. Skipped for very small requests.
fn _looks_dead(data: &[u8]) -> bool {
    let n = data.len();
    if n < 4 {
        return false;
    }
    let mut counts = [0u64; 256];
    let mut top = 0u64;
    for &byte in data {
        let c = counts[byte as usize] + 1;
        counts[byte as usize] = c;
        if c > top {
            top = c;
        }
    }
    // below 8 bytes a majority value is plausible in healthy output
    if n >= 8 && top * 2 > n as u64 {
        return true;
    }
    let distinct = counts.iter().filter(|&&c| c > 0).count() as u64;
    2 * distinct < _expected_distinct(n)
}

/// Generate `nbytes` random bytes: TRNG output, sanity checked, mixed into the
/// entropy pool; raw TRNG output is returned for requests above 64 bytes.
pub fn get_random_bytes(nbytes: usize) -> Result<Vec<u8>, RngError> {
    let trng = *GET_TRNG_BYTES.lock().unwrap();
    let d = trng(nbytes);
    if _looks_dead(&d) {
        return Err(RngError);
    }
    feed(&d);
    // if more than 64 - just do trng
    if nbytes > 64 {
        Ok(d)
    } else {
        let mut pool = entropy_pool();
        let mut h = sha2::Sha512::new();
        h.update(pool);
        h.update(&d);
        let digest = h.finalize();
        pool.copy_from_slice(&digest);
        *ENTROPY_POOL.lock().unwrap() = pool;
        Ok(digest[..nbytes].to_vec())
    }
}

/// Hash together the entropy pool and the data received.
pub fn feed(data: &[u8]) {
    let pool = entropy_pool();
    let mut h = sha2::Sha512::new();
    h.update(pool);
    h.update(data);
    let digest = h.finalize();
    let mut new_pool = [0u8; 64];
    new_pool.copy_from_slice(&digest);
    *ENTROPY_POOL.lock().unwrap() = new_pool;
}

// Minimal MT19937 so the ported `test_looks_dead_passes_healthy_random_output`
// replays the exact same fixed stream the Python test generates with
// `random.Random(0x5EEDBEEF)` (Python seeds via `init_by_array`).
pub struct Mt19937 {
    pub mt: [u32; 624],
    pub idx: usize,
}

impl Mt19937 {
    pub fn init_genrand(seed: u32) -> Self {
        let mut mt = [0u32; 624];
        mt[0] = seed;
        for i in 1..624 {
            mt[i] = 1812433253u32
                .wrapping_mul(mt[i - 1] ^ (mt[i - 1] >> 30))
                .wrapping_add(i as u32);
        }
        Mt19937 { mt, idx: 624 }
    }

    pub fn new(seed: u32) -> Self {
        // Python: CPython's `random.Random(int)` uses init_by_array with the
        // 32-bit words of the absolute value of the seed as the key.
        let mut key = Vec::new();
        let mut s = seed as u64;
        while s != 0 {
            key.push((s & 0xffff_ffff) as u32);
            s >>= 32;
        }
        if key.is_empty() {
            key.push(0);
        }
        let mut mt = Self::init_genrand(19650218); // CPython uses 19650218
        let mut i = 1usize;
        let mut j = 0usize;
        let mut k = 624usize.max(key.len());
        while k > 0 {
            mt.mt[i] = (mt.mt[i]
                ^ ((mt.mt[i - 1] ^ (mt.mt[i - 1] >> 30)).wrapping_mul(1664525)))
            .wrapping_add(key[j])
            .wrapping_add(j as u32);
            i += 1;
            j += 1;
            if i >= 624 {
                mt.mt[0] = mt.mt[623];
                i = 1;
            }
            if j >= key.len() {
                j = 0;
            }
            k -= 1;
        }
        k = 623;
        while k > 0 {
            mt.mt[i] = (mt.mt[i]
                ^ ((mt.mt[i - 1] ^ (mt.mt[i - 1] >> 30)).wrapping_mul(1566083941)))
            .wrapping_sub(i as u32);
            i += 1;
            if i >= 624 {
                mt.mt[0] = mt.mt[623];
                i = 1;
            }
            k -= 1;
        }
        mt.mt[0] = 0x8000_0000;
        mt
    }

    pub fn genrand_u32(&mut self) -> u32 {
        if self.idx >= 624 {
            for i in 0..624 {
                let y = (self.mt[i] & 0x8000_0000) | (self.mt[(i + 1) % 624] & 0x7fff_ffff);
                let mut next = self.mt[(i + 397) % 624] ^ (y >> 1);
                if y & 1 != 0 {
                    next ^= 0x9908_b0df;
                }
                self.mt[i] = next;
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

    /// `getrandbits(8)`: one 32-bit word, top 8 bits.
    pub fn getrandbits8(&mut self) -> u8 {
        (self.genrand_u32() >> 24) as u8
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // setUp / tearDown: save and restore the patched module state
    fn setup() {
        set_get_trng_bytes(get_trng_bytes);
        set_entropy_pool(&[b'7'; 64]);
    }

    fn teardown() {
        reset_get_trng_bytes();
        set_entropy_pool(&[b'7'; 64]);
    }

    fn with_patched_trng(f: TrngFn, body: impl FnOnce()) {
        setup();
        set_get_trng_bytes(f);
        body();
        teardown();
    }

    fn trng_zeros(nbytes: usize) -> Vec<u8> {
        vec![0u8; nbytes]
    }

    fn trng_empty(_nbytes: usize) -> Vec<u8> {
        Vec::new()
    }

    fn trng_range(nbytes: usize) -> Vec<u8> {
        (0..nbytes as u8).collect()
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
        with_patched_trng(trng_zeros, || {
            set_entropy_pool(&[b'A'; 64]);
            match get_random_bytes(32) {
                Err(_) => {}
                Ok(_) => panic!("Expected RNGError for repeated TRNG output"),
            }
            assert_eq!(entropy_pool(), [b'A'; 64]);
        });
    }

    #[test]
    fn test_get_random_bytes_handles_zero_length_requests() {
        with_patched_trng(trng_empty, || {
            set_entropy_pool(&[b'A'; 64]);
            assert_eq!(get_random_bytes(0).unwrap(), Vec::<u8>::new());
            assert_ne!(entropy_pool(), [b'A'; 64]);
        });
    }

    #[test]
    fn test_get_random_bytes_keeps_one_byte_requests_working() {
        with_patched_trng(trng_zeros, || {
            assert_eq!(get_random_bytes(1).unwrap().len(), 1);
        });
    }

    #[test]
    fn test_get_random_bytes_returns_requested_length_for_live_output() {
        with_patched_trng(trng_range, || {
            assert_eq!(get_random_bytes(32).unwrap().len(), 32);
        });
    }

    #[test]
    fn test_looks_dead_rejects_partially_stalled_output() {
        let mut buf = vec![0u8; 31];
        buf.push(0x2a);
        assert!(_looks_dead(&buf));
        let mut buf: Vec<u8> = vec![0u8; 26];
        buf.extend(1u8..7);
        assert!(_looks_dead(&buf));
    }

    #[test]
    fn test_looks_dead_rejects_majority_stall_that_survives_counting() {
        // 16 bytes = 12-word seed entropy: 13 zeros + 3 live bytes
        let mut buf: Vec<u8> = vec![0u8; 13];
        buf.extend(1u8..4);
        assert!(_looks_dead(&buf));
        // 32 bytes = 24-word seed entropy: 25 zeros + 7 live bytes
        let mut buf: Vec<u8> = vec![0u8; 25];
        buf.extend(1u8..8);
        assert!(_looks_dead(&buf));
        // 96 of 128 bytes stalled
        let mut buf: Vec<u8> = vec![0u8; 96];
        buf.extend(1u8..33);
        assert!(_looks_dead(&buf));
    }

    #[test]
    fn test_looks_dead_rejects_low_variety_without_a_majority_value() {
        assert!(_looks_dead(&[0u8, 1, 2, 3, 4, 5, 6, 7].repeat(4)));
        assert!(_looks_dead(&(0u8..40).collect::<Vec<u8>>().repeat(25)));
    }

    #[test]
    fn test_looks_dead_allows_healthy_long_buffers() {
        let mut data: Vec<u8> = (0u8..245).collect::<Vec<u8>>().repeat(4);
        data.extend(0u8..20);
        assert_eq!(data.len(), 1000);
        let mut distinct = data.clone();
        distinct.sort_unstable();
        distinct.dedup();
        assert_eq!(distinct.len(), 245);
        assert!(!_looks_dead(&data));
    }

    #[test]
    fn test_looks_dead_passes_healthy_random_output() {
        // A seeded PRNG rather than os.urandom: a fixed stream tests the same
        // property without the dice roll.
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
        for nbytes in [1usize, 4, 8, 16, 32, 64, 128, 256, 512, 1000] {
            let closed = (256.0 * (1.0 - (255.0 / 256.0f64).powi(nbytes as i32))) as u64;
            assert_eq!(_expected_distinct(nbytes), closed);
        }
    }

    #[test]
    fn test_get_random_bytes_checks_trng_on_the_raw_path() {
        with_patched_trng(trng_zeros, || {
            match get_random_bytes(100) {
                Err(_) => {}
                Ok(_) => panic!("Expected RNGError for dead TRNG output above 64 bytes"),
            }
        });
    }

    #[test]
    fn test_get_random_bytes_returns_raw_trng_above_64_bytes() {
        with_patched_trng(trng_range, || {
            assert_eq!(get_random_bytes(100).unwrap(), trng_range(100));
        });
    }

    #[test]
    fn test_rng_error_is_a_base_error() {
        fn assert_is_error<E: std::error::Error>() {}
        assert_is_error::<RngError>();
        assert_eq!(RngError::NAME, "RNG Error");
    }
}
