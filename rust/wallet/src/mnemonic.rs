//! The `bip39` crate does the work; this module exists only because the legacy device
//! reports a mnemonic with unknown words, a wrong word count or a bad checksum as
//! `KeyStoreError`, a class no crate returns, and because the crate reads a mnemonic
//! with more ease than the device does.
//!
//! The words are read as the device reads them (D21, 2026-12-18). [`is_valid`] is
//! `bip39.mnemonic_is_valid` of the legacy, which asks `mnemonic_to_bytes`
//! (f469-disco/libs/common/embit/src/embit/bip39.py:10-63): the words are what a split on
//! one space gives, each is in the list as written, and nothing is normalized. [`to_seed`],
//! and what is built on it, are `RAMKeyStore.set_mnemonic` (src/keystore/ram.py:54-64):
//! the words are stripped as `str.strip()` does it on the device, then judged as above.
//!
//! A caller that wants the key of the words alone calls [`root_key`]: the seed never
//! leaves that function, and its bytes are wiped the moment the key is built. One that
//! needs the seed itself calls [`to_seed`] and wipes it when it is done, as the loader of a
//! key in `rust/crypto` does. The parsed mnemonic, which is the words in another form, wipes
//! itself when it is dropped (the `zeroize` feature of `bip39`).

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use bip39::{Language, Mnemonic};
use bitcoin::hex::{Case, DisplayHex};
use zeroize::Zeroizing;

use crate::{error::Error, key::HdKey};

/// The blank `str.strip()` of the MicroPython of the device takes off: that of ASCII, a
/// vertical tab and a form feed included, and nothing else. Measured on the oracle
/// (`fa39eb7`, 2026-12-18): U+0085, U+00A0, U+1680, U+2000 to U+200A, U+2028, U+2029,
/// U+202F, U+205F and U+3000 stay, where the `str::trim` of Rust would take them.
fn is_device_blank(c: char) -> bool {
    matches!(c, ' ' | '\t' | '\n' | '\u{0b}' | '\u{0c}' | '\r')
}

/// The words as the device holds them: `mnemonic.strip()` before `set_mnemonic` judges
/// them (src/keystore/ram.py:62).
pub fn strip(words: &str) -> &str {
    words.trim_matches(is_device_blank)
}

/// The mnemonic as the device reads one: the words are what a split on one space gives
/// (`bip39.py:13`), so a double, a leading or a trailing space is no word (`:20-21`), and
/// they are read as written: the crate alone would take a word in any spelling NFKD makes
/// one, and between any blanks (`Mnemonic::parse_in`).
fn parse(words: &str) -> Result<Mnemonic, Error> {
    if words.split(' ').any(str::is_empty) {
        return Err(Error::KeyStoreError);
    }
    let parsed = Mnemonic::parse_in(Language::English, words).map_err(|_| Error::KeyStoreError)?;
    if parsed.words().ne(words.split(' ')) {
        return Err(Error::KeyStoreError);
    }
    Ok(parsed)
}

/// Whether the mnemonic is a valid English BIP-39 mnemonic: known words, a valid word
/// count and a valid checksum, as `bip39.mnemonic_is_valid` of the legacy says
/// (`bip39.py:66-72`). The words are judged as they are: a blank before or after them,
/// or another than one space between them, makes no mnemonic.
pub fn is_valid(mnemonic: &str) -> bool {
    parse(mnemonic).is_ok()
}

/// 64 bytes of PBKDF2-HMAC-SHA512 over the mnemonic, salted with `mnemonic` and the
/// passphrase, as the legacy takes both (`mnemonic_to_seed` of the embit vendored in the
/// firmware, f469-disco/libs/common/embit/src/embit/bip39.py:75-87): the passphrase salts the seed as it
/// was typed, not in the form NFKD gives it. An invalid mnemonic is a `KeyStoreError`.
/// The words are those of [`strip`], as `set_mnemonic` holds them before it derives.
///
/// The seed is returned as it is: wiping it is the caller's work. A caller that only
/// wants the key of it calls [`root_key`].
pub fn to_seed(mnemonic: &str, passphrase: &str) -> Result<[u8; 64], Error> {
    let parsed = parse(strip(mnemonic))?;
    Ok(parsed.to_seed_normalized(passphrase))
}

/// The master key of a mnemonic: the BIP-39 seed of [`to_seed`], made an [`HdKey`] at
/// once. The seed is wiped when the key is built, and the key wipes itself when it is
/// dropped. An invalid mnemonic is a `KeyStoreError`.
pub fn root_key(mnemonic: &str, passphrase: &str) -> Result<HdKey, Error> {
    let seed = Zeroizing::new(to_seed(mnemonic, passphrase)?);
    HdKey::from_seed(&seed[..])
}

/// The form of the code of the recovery phrase, as the menu of the legacy offers it
/// ("Select encoding format", src/keystore/ram.py:379).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SeedQr {
    /// SeedQR (digits): four digits per word, the index of the word in the word list.
    Digits,
    /// Compact SeedQR (binary): the entropy itself.
    Compact,
    /// Plaintext: the words.
    Plaintext,
}

/// What the screen "Your mnemonic as QR code" shows under its code, and the bytes of the
/// code, for a phrase in one of the three forms (`show_mnemonic`, src/keystore/ram.py:386-396).
/// The two are the same in two forms; in the compact one the screen shows the entropy as
/// lowercase hex (`hexlify(qr_msg).decode()`) and the code holds the bytes. An invalid
/// mnemonic is a `KeyStoreError`.
pub fn seed_qr(words: &str, form: SeedQr) -> Result<(String, Vec<u8>), Error> {
    let words = strip(words);
    let mnemonic = parse(words)?;
    Ok(match form {
        // `qr_msg = self.mnemonic; msg = self.mnemonic`: the phrase as the device holds it
        SeedQr::Plaintext => (words.to_string(), words.as_bytes().to_vec()),
        // `("000"+str(n))[-4:]` over the index of every word
        SeedQr::Digits => {
            let text: String = mnemonic
                .word_indices()
                .map(|index| format!("{index:04}"))
                .collect();
            (text.clone(), text.into_bytes())
        }
        SeedQr::Compact => {
            let entropy = mnemonic.to_entropy();
            (entropy.to_hex_string(Case::Lower), entropy)
        }
    })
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

    /// The words are what a split on one space gives (`bip39.py:13`): another blank than
    /// one space between them, or one before or after them, and the device refuses the
    /// mnemonic (`bip39.mnemonic_is_valid`; judged before any screen, src/specter.py:669-670).
    #[test]
    fn the_words_are_split_on_one_space() {
        let leading = format!(" {WORDS}");
        let trailing = format!("{WORDS} ");
        let double = format!("{}about", "abandon  ".repeat(11));
        let tab = WORDS.replace(' ', "\t");
        let nbsp = WORDS.replace(' ', "\u{a0}");
        let ideographic = format!("\u{3000}{WORDS}\u{3000}");
        for written in [leading.as_str(), trailing.as_str()] {
            assert!(!is_valid(written), "{written:?}");
        }
        for written in [
            double.as_str(),
            tab.as_str(),
            nbsp.as_str(),
            ideographic.as_str(),
        ] {
            assert!(!is_valid(written), "{written:?}");
            assert_eq!(
                to_seed(written, ""),
                Err(Error::KeyStoreError),
                "{written:?}"
            );
        }
    }

    /// The crate reads a word in any spelling NFKD makes one; the device reads it as
    /// written, and a word not in the list is no word (`bip39.py:20-21`).
    #[test]
    fn the_words_are_read_as_written() {
        let fullwidth = WORDS.replace('a', "\u{ff41}");
        let decomposed = WORDS.replace('o', "\u{f6}");
        for written in [fullwidth.as_str(), decomposed.as_str()] {
            assert!(!is_valid(written), "{written:?}");
            assert_eq!(
                root_key(written, ""),
                Err(Error::KeyStoreError),
                "{written:?}"
            );
        }
        assert!(!is_valid(&WORDS.to_uppercase()));
    }

    /// `set_mnemonic` strips the words before it judges them (src/keystore/ram.py:62),
    /// with the `str.strip()` of the device: the blanks of ASCII, and not the others
    /// (measured on the oracle, 2026-12-18). `bip39.mnemonic_is_valid` strips nothing.
    #[test]
    fn the_key_is_made_of_the_words_the_device_strips() {
        let key = to_seed(WORDS, "").expect("the seed of the words");
        for padded in [
            format!("\t{WORDS}\r\n"),
            format!(" {WORDS} "),
            format!("\u{b}{WORDS}\u{c}"),
        ] {
            assert!(!is_valid(&padded), "judged as written: {padded:?}");
            assert_eq!(to_seed(&padded, ""), Ok(key), "{padded:?}");
        }
        for kept in [
            format!("\u{a0}{WORDS}"),
            format!("{WORDS}\u{2028}"),
            format!("\u{3000}{WORDS}"),
        ] {
            assert_eq!(to_seed(&kept, ""), Err(Error::KeyStoreError), "{kept:?}");
        }
    }

    /// The three forms of the code of the recovery phrase, as the legacy's simulator shows
    /// them for the test mnemonic (#198): the words, four digits per word, and the entropy
    /// itself under its hex.
    #[test]
    fn the_code_of_the_phrase_in_its_three_forms() {
        let (text, bytes) = seed_qr(WORDS, SeedQr::Plaintext).expect("plaintext");
        assert_eq!((text.as_str(), bytes.as_slice()), (WORDS, WORDS.as_bytes()));
        // the phrase as the device holds it: stripped (`self.mnemonic`)
        let (text, bytes) = seed_qr(&format!(" {WORDS}\t"), SeedQr::Plaintext).expect("plaintext");
        assert_eq!((text.as_str(), bytes.as_slice()), (WORDS, WORDS.as_bytes()));
        let (digits, bytes) = seed_qr(WORDS, SeedQr::Digits).expect("digits");
        assert_eq!(digits, format!("{}{}", "0000".repeat(11), "0003"));
        assert_eq!(bytes, digits.as_bytes());
        let (hex, bytes) = seed_qr(WORDS, SeedQr::Compact).expect("compact");
        assert_eq!(hex, "0".repeat(32));
        assert_eq!(bytes, [0u8; 16]);
        // a phrase of 24 words: BIP-85's vector, 32 bytes of zero entropy
        let words = ["abandon"; 23]
            .iter()
            .copied()
            .chain(["art"])
            .collect::<Vec<_>>()
            .join(" ");
        let (hex, bytes) = seed_qr(&words, SeedQr::Compact).expect("compact, 24 words");
        assert_eq!((hex.len(), bytes.len()), (64, 32));
        assert_eq!(bytes, [0u8; 32]);
        let (digits, _) = seed_qr(&words, SeedQr::Digits).expect("digits, 24 words");
        assert_eq!(digits.len(), 96);
        assert!(digits.starts_with("0000"));
        assert!(digits.ends_with("0102"), "art is the word 102 of the list");
        // words that make no phrase make no code
        assert_eq!(
            seed_qr("abandon abandon", SeedQr::Digits),
            Err(Error::KeyStoreError)
        );
    }
}
