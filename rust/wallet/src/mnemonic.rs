//! The `bip39` crate does the work; this module exists only because the legacy device
//! reports a mnemonic with unknown words, a wrong word count or a bad checksum as
//! `KeyStoreError`, a class no crate returns.

use bip39::{Language, Mnemonic};

use crate::error::Error;

/// Whether the mnemonic is a valid English BIP-39 mnemonic: known words, a valid word
/// count and a valid checksum.
pub fn is_valid(mnemonic: &str) -> bool {
    Mnemonic::parse_in(Language::English, mnemonic).is_ok()
}

/// 64 bytes of PBKDF2-HMAC-SHA512 over the mnemonic, salted with `mnemonic` and the
/// passphrase, as BIP-39 defines it. An invalid mnemonic is a `KeyStoreError`.
pub fn to_seed(mnemonic: &str, passphrase: &str) -> Result<[u8; 64], Error> {
    let parsed =
        Mnemonic::parse_in(Language::English, mnemonic).map_err(|_| Error::KeyStoreError)?;
    Ok(parsed.to_seed(passphrase))
}
