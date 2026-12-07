//! The `bip39` crate does the work; this module exists only because the legacy device
//! reports a mnemonic with unknown words, a wrong word count or a bad checksum as
//! `KeyStoreError`, a class no crate returns.
//!
//! A device calls [`root_key`]: the seed never leaves the function, and its bytes are
//! wiped the moment the key is built. The parsed mnemonic, which is the words in another
//! form, wipes itself when it is dropped (the `zeroize` feature of `bip39`).

use bip39::{Language, Mnemonic};
use zeroize::Zeroizing;

use crate::{error::Error, key::HdKey};

/// Whether the mnemonic is a valid English BIP-39 mnemonic: known words, a valid word
/// count and a valid checksum.
pub fn is_valid(mnemonic: &str) -> bool {
    Mnemonic::parse_in(Language::English, mnemonic).is_ok()
}

/// 64 bytes of PBKDF2-HMAC-SHA512 over the mnemonic, salted with `mnemonic` and the
/// passphrase, as BIP-39 defines it. An invalid mnemonic is a `KeyStoreError`.
///
/// The seed is returned as it is: wiping it is the caller's work. A caller that only
/// wants the key of it calls [`root_key`].
pub fn to_seed(mnemonic: &str, passphrase: &str) -> Result<[u8; 64], Error> {
    let parsed =
        Mnemonic::parse_in(Language::English, mnemonic).map_err(|_| Error::KeyStoreError)?;
    Ok(parsed.to_seed(passphrase))
}

/// The master key of a mnemonic: the BIP-39 seed of [`to_seed`], made an [`HdKey`] at
/// once. The seed is wiped when the key is built, and the key wipes itself when it is
/// dropped. An invalid mnemonic is a `KeyStoreError`.
pub fn root_key(mnemonic: &str, passphrase: &str) -> Result<HdKey, Error> {
    let parsed =
        Mnemonic::parse_in(Language::English, mnemonic).map_err(|_| Error::KeyStoreError)?;
    let seed = Zeroizing::new(parsed.to_seed(passphrase));
    HdKey::from_seed(&seed[..])
}

#[cfg(test)]
mod tests {
    use super::*;
    use bitcoin::hex::DisplayHex;

    /// The test mnemonic of the spec: twelve words with a valid checksum.
    const WORDS: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

    /// The root key is BIP-32 master key of the seed, at the fingerprint the legacy
    /// reports for its test mnemonic.
    #[test]
    fn the_root_key_is_the_key_of_the_seed() {
        let root = root_key(WORDS, "").expect("root key");
        let seed = to_seed(WORDS, "").expect("seed");
        assert_eq!(root, HdKey::from_seed(&seed).expect("key of the seed"));
        assert_eq!(
            root.my_fingerprint()
                .expect("fingerprint")
                .to_lower_hex_string(),
            "73c5da0a"
        );
    }

    /// The passphrase salts the seed: a different one is a different key.
    #[test]
    fn the_passphrase_is_part_of_the_key() {
        let plain = root_key(WORDS, "").expect("root key");
        let with = root_key(WORDS, "TREZOR").expect("root key");
        assert_ne!(plain, with);
    }

    /// Unknown words, a wrong count or a bad checksum: no key, and always the one error
    /// the legacy reports.
    #[test]
    fn an_invalid_mnemonic_gives_no_key() {
        assert_eq!(root_key("abandon abandon", ""), Err(Error::KeyStoreError));
        assert_eq!(root_key("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon", ""), Err(Error::KeyStoreError));
    }
}
