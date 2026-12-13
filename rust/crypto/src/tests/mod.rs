//! Unit tests of `specte-crypto`, grouped by subject, and the stand-ins they share.

use super::*;

#[cfg(test)]
mod addresses;
#[cfg(test)]
mod files_of_the_legacy;
#[cfg(test)]
mod host_requests;
#[cfg(test)]
mod keys;
#[cfg(test)]
mod lock;
#[cfg(test)]
mod wallets;

/// The test mnemonic of the spec.
pub const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

/// The account key of the test mnemonic at `m/44h/1h/0h`: the recorded answer of the
/// `xpub` example of the spec.
pub const TPUB44: &str =
    "tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba";

/// What the wallet said: whether it answered, and the line.
fn said<T: ToString>(result: Result<T, String>) -> (bool, String) {
    match result {
        Ok(answer) => (true, answer.to_string()),
        Err(refused) => (false, refused),
    }
}

/// It answered this.
fn ok(text: &str) -> (bool, String) {
    (true, text.to_string())
}

/// It refused with this line.
fn err(text: &str) -> (bool, String) {
    (false, text.to_string())
}

/// An entropy source that gives the same bytes again and again.
struct Fixed(Vec<u8>);

impl Entropy for Fixed {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        for (at, byte) in bytes.iter_mut().enumerate() {
            *byte = self.0[at % self.0.len()];
        }
        true
    }
}

/// An entropy source that has nothing to give.
struct Dry;

impl Entropy for Dry {
    fn fill(&self, _bytes: &mut [u8]) -> bool {
        false
    }
}

/// The wallet of the test mnemonic on a network.
fn loaded(network: Network) -> RealCrypto {
    let mut crypto = RealCrypto::new(network);
    crypto.load_words(WORDS).expect("loaded");
    crypto
}
