//! The `bip39` crate does the work; this module exists only because the legacy device
//! reports a mnemonic with unknown words, a wrong word count or a bad checksum as
//! `KeyStoreError`, a class no crate returns.
//!
//! A caller that wants the key of the words alone calls [`root_key`]: the seed never
//! leaves that function, and its bytes are wiped the moment the key is built. One that
//! needs the seed itself calls [`to_seed`] and wipes it when it is done, as the loader of a
//! key in `rust/crypto` does. The parsed mnemonic, which is the words in another form, wipes
//! itself when it is dropped (the `zeroize` feature of `bip39`).

use bip39::{Language, Mnemonic};
use zeroize::Zeroizing;

use crate::{error::Error, key::HdKey};

/// Whether the mnemonic is a valid English BIP-39 mnemonic: known words, a valid word
/// count and a valid checksum.
pub fn is_valid(mnemonic: &str) -> bool {
    Mnemonic::parse_in(Language::English, mnemonic).is_ok()
}

/// 64 bytes of PBKDF2-HMAC-SHA512 over the mnemonic, salted with `mnemonic` and the
/// passphrase, as the legacy takes both (`mnemonic_to_seed` of the embit vendored in the
/// firmware, f469-disco/libs/common/embit/src/embit/bip39.py:75-87): the passphrase salts the seed as it
/// was typed, not in the form NFKD gives it. An invalid mnemonic is a `KeyStoreError`.
///
/// The seed is returned as it is: wiping it is the caller's work. A caller that only
/// wants the key of it calls [`root_key`].
pub fn to_seed(mnemonic: &str, passphrase: &str) -> Result<[u8; 64], Error> {
    let parsed =
        Mnemonic::parse_in(Language::English, mnemonic).map_err(|_| Error::KeyStoreError)?;
    Ok(parsed.to_seed_normalized(passphrase))
}

/// The master key of a mnemonic: the BIP-39 seed of [`to_seed`], made an [`HdKey`] at
/// once. The seed is wiped when the key is built, and the key wipes itself when it is
/// dropped. An invalid mnemonic is a `KeyStoreError`.
pub fn root_key(mnemonic: &str, passphrase: &str) -> Result<HdKey, Error> {
    let seed = Zeroizing::new(to_seed(mnemonic, passphrase)?);
    HdKey::from_seed(&seed[..])
}

#[cfg(test)]
mod tests {
    use super::*;
    use bitcoin::hex::{DisplayHex, FromHex};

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

    /// The passphrase salts the seed as BIP-39's first vector has it.
    #[test]
    fn the_seed_is_the_first_vector_of_bip39() {
        let seed = to_seed(WORDS, "TREZOR").expect("seed");
        let first = <[u8; 64]>::from_hex(
            "c55257c360c07c72029aebc1b53c05ed0362ada38ead3e3e9efa3708e534955\
             31f09a6987599d18264c1e1c92f2cf141630c7a3c4ab7c81b2f001698e7463b04",
        )
        .expect("the vector");
        assert_eq!(seed, first);
    }

    /// The passphrase salts the seed as it was typed, as the legacy's embit does
    /// (`mnemonic_to_seed`, f469-disco/libs/common/embit/src/embit/bip39.py:75-87): not in the form
    /// NFKD gives it, which BIP-39 asks for and the device does not do. The seed is what
    /// `hashlib.pbkdf2_hmac` of Python derives for the same bytes.
    #[test]
    fn the_passphrase_salts_the_seed_as_typed() {
        let typed = to_seed(WORDS, "caf\u{e9}").expect("seed");
        let decomposed = to_seed(WORDS, "cafe\u{301}").expect("seed");
        let expected = <[u8; 64]>::from_hex(
            "3f71749629d237c8505c83d334e9a05d9430650ee41a5da768cb4bfe1ebd0882\
             d4ee4fe800aed9a22d8769a9bd404eedec49dcdb80b4e07e624312de775e995e",
        )
        .expect("the seed of the words and the passphrase as typed");
        assert_eq!(typed, expected);
        assert_ne!(typed, decomposed, "two spellings are two salts");
    }

    /// Unknown words, a wrong count or a bad checksum: no key, and always the one error
    /// the legacy reports.
    #[test]
    fn an_invalid_mnemonic_gives_no_key() {
        assert_eq!(root_key("abandon abandon", ""), Err(Error::KeyStoreError));
        assert_eq!(root_key("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon", ""), Err(Error::KeyStoreError));
    }
}
