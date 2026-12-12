//! The data the legacy puts on its smartcard, as its own code writes and reads it:
//! `MemoryCard.serialize_data` and `MemoryCard.parse_data` (src/keystore/memorycard.py:155-203)
//! over the AEAD of src/helpers.py (`encrypt`, `decrypt`, `aead_encrypt`, `aead_decrypt`,
//! :39-106).
//!
//! ## The form
//!
//! The records are `<tag> <len> <value>`, in the order of `MemoryCard.KEYS` (:33): `01` is the
//! encryption key of the wallet (`enc`), `02` the entropy of the recovery phrase (`entropy`),
//! only those present. They are wrapped once:
//!
//! ```text
//! <compact length of the associated data> <associated data> <IV> <ciphertext> <MAC>
//! ```
//!
//! - the length is embit's compact length (`compact.to_bytes`, embit/compact.py:5-18);
//! - the associated data is the magic `sdiy 00` (`MAGIC`) and four bytes that say whose data
//!   it is;
//! - the ciphertext is AES-256-CBC of the records, padded with `80` and zeros (`encrypt`,
//!   helpers.py:39-49), behind the 16 bytes of the IV;
//! - the MAC is HMAC-SHA256 over everything before it.
//!
//! Two forms, chosen at the save (:162-171):
//!
//! | form | key of it all | the four bytes |
//! |---|---|---|
//! | encrypted | `tagged_hash("scenc", device secret)` | `tagged_hash("scid", device secret)[:4]` |
//! | plain | `cc` 32 times | `00 00 00 00` |
//!
//! with the AES key `tagged_hash("aes", key)` and the MAC key `tagged_hash("hmac", key)`.
//! "Plain" is the word of the legacy: the records are encrypted all the same, with a key
//! everybody has, so that any device reads them. The device secret is the 32 random bytes
//! the legacy keeps in `/flash/keystore/secret` (src/keystore/ram.py:155-163).
//!
//! Nothing here is strong by today's measure, and nothing here improves it: a card that a
//! device running the legacy wrote must keep working, so the form is the legacy's, byte for
//! byte, and what the legacy raises for data it cannot take is [`DataError`], by the class
//! and the message of the legacy.
//!
//! The IV of every encryption is the one thing a save takes from the entropy source of the
//! device: an argument here, so that nothing in this module reaches for randomness itself.
//! The tests of the crate answer the file `tests/fixtures/card-data-legacy.json` with this
//! module, which the legacy's own code computed on its own simulator.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use core::fmt;

use aes::Aes256;
use bip39::{Language, Mnemonic};
use bitcoin_hashes::{sha256, Hash, HashEngine};
use cbc::cipher::{BlockModeEncrypt, KeyIvInit};
use zeroize::Zeroizing;

use crate::channel::{aes256_cbc_decrypt, ct_eq, hmac_sha256, iso7816_pad, AES_BLOCK, IV_SIZE};

/// `MemoryCard.MAGIC`: the first five bytes of the associated data (memorycard.py:32).
pub const MAGIC: [u8; 5] = *b"sdiy\x00";
/// The tag of the encryption key of the wallet (`KEYS[b"\x01"]`, memorycard.py:33).
pub const TAG_ENC: u8 = 0x01;
/// The tag of the entropy of the recovery phrase (`KEYS[b"\x02"]`, memorycard.py:33).
pub const TAG_ENTROPY: u8 = 0x02;
/// The key of the plain form (memorycard.py:170).
pub const PLAIN_KEY: [u8; 32] = [0xcc; 32];
/// The size of the MAC: SHA-256 whole (helpers.py:90-91).
pub const MAC_SIZE: usize = 32;
/// The fingerprint of the device inside the associated data: `tagged_hash("scid", …)` cut
/// to four bytes (memorycard.py:166, :177).
const SCID_SIZE: usize = 4;
/// The magic and the fingerprint together: nine bytes, so the compact length before them is
/// one byte, `09`.
const ADATA_SIZE: usize = MAGIC.len() + SCID_SIZE;

/// What the legacy raises for data it cannot take, by class and by message: [`class`] and
/// [`message`] give the two a test compares with what the legacy raised.
///
/// [`class`]: DataError::class
/// [`message`]: DataError::message
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum DataError {
    /// `Exception("Invalid HMAC")`: the MAC is not the MAC of the data (helpers.py:97).
    InvalidHmac,
    /// `Exception("Invalid length")`: the associated data is shorter than its length says
    /// (helpers.py:102).
    InvalidLength,
    /// `Exception("Invalid padding")`: what the AES gave back does not end the way the
    /// legacy pads (helpers.py:65).
    InvalidPadding,
    /// `RuntimeError("Can't read one byte from the stream")`: no data at all under the MAC
    /// (embit/compact.py:35).
    EmptyStream,
    /// `ValueError("IV")`: the data does not hold an IV of 16 bytes.
    Iv,
    /// `ValueError("blksize % 16")`: the ciphertext is not a multiple of 16 bytes.
    BlockSize,
    /// `ValueError("bytes value out of range")`: a record longer than 255 bytes, which the
    /// one byte of its length cannot say (memorycard.py:160).
    TooLong,
    /// `ValueError("Byte array should be multiple of 4 long (16, 20, ..., 32)")`: entropy
    /// that makes no phrase (embit/bip39.py:100-101).
    EntropyLength,
    /// `ValueError("Invalid recovery phrase")`: the wrong number of words (embit/bip39.py:14-16).
    InvalidPhrase,
    /// `ValueError("Word '%s' is not in the dictionary")` (embit/bip39.py:23-24).
    UnknownWord(String),
    /// `ValueError("Checksum verification failed")` (embit/bip39.py:60-61).
    Checksum,
    /// `KeyStoreError("Looks like stored data is created on a different device.")`: the
    /// four bytes are neither this device's nor the plain form's (memorycard.py:188-190).
    DifferentDevice,
    /// `IndexError("bytes index out of range")`: a tag without the byte of its length
    /// (memorycard.py:198).
    NoLength,
    /// `assert len(v) == l`: a record cut short (memorycard.py:200). An `AssertionError`
    /// says nothing.
    Cut,
}

impl DataError {
    /// The class of the exception the legacy raises.
    pub fn class(&self) -> &'static str {
        match self {
            Self::InvalidHmac | Self::InvalidLength | Self::InvalidPadding => "Exception",
            Self::EmptyStream => "RuntimeError",
            Self::Iv
            | Self::BlockSize
            | Self::TooLong
            | Self::EntropyLength
            | Self::InvalidPhrase
            | Self::UnknownWord(_)
            | Self::Checksum => "ValueError",
            Self::DifferentDevice => "KeyStoreError",
            Self::NoLength => "IndexError",
            Self::Cut => "AssertionError",
        }
    }

    /// The message of the exception the legacy raises.
    pub fn message(&self) -> String {
        match self {
            Self::InvalidHmac => String::from("Invalid HMAC"),
            Self::InvalidLength => String::from("Invalid length"),
            Self::InvalidPadding => String::from("Invalid padding"),
            Self::EmptyStream => String::from("Can't read one byte from the stream"),
            Self::Iv => String::from("IV"),
            Self::BlockSize => String::from("blksize % 16"),
            Self::TooLong => String::from("bytes value out of range"),
            Self::EntropyLength => {
                String::from("Byte array should be multiple of 4 long (16, 20, ..., 32)")
            }
            Self::InvalidPhrase => String::from("Invalid recovery phrase"),
            Self::UnknownWord(word) => format!("Word '{word}' is not in the dictionary"),
            Self::Checksum => String::from("Checksum verification failed"),
            Self::DifferentDevice => {
                String::from("Looks like stored data is created on a different device.")
            }
            Self::NoLength => String::from("bytes index out of range"),
            Self::Cut => String::new(),
        }
    }
}

impl fmt::Display for DataError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}: {}", self.class(), self.message())
    }
}

/// A source of random bytes, as the legacy's `rng.get_random_bytes` is for the IV of a save
/// (helpers.py:41): it fills the buffer, and says whether it could. A source that cannot
/// makes the caller refuse instead of saving under an IV that is not random.
pub trait Random {
    /// Fills `bytes` with random bytes, and says whether it did.
    fn fill(&self, bytes: &mut [u8]) -> bool;
}

/// `helpers.tagged_hash` (helpers.py:33-36): `sha256(sha256(tag) + sha256(tag) + data)`.
pub fn tagged_hash(tag: &str, data: &[u8]) -> [u8; 32] {
    let hashtag = sha256::Hash::hash(tag.as_bytes()).to_byte_array();
    let mut engine = sha256::Hash::engine();
    engine.input(&hashtag);
    engine.input(&hashtag);
    engine.input(data);
    sha256::Hash::from_engine(engine).to_byte_array()
}

/// `embit.compact.to_bytes` (embit/compact.py:5-18): the length in as few bytes as it takes,
/// `fc`, `fd`, `fe`, `ff` saying how many follow.
pub fn compact_to_bytes(len: usize) -> Vec<u8> {
    let mut order = 0usize;
    while order < 3 && len >> (8 << order) != 0 {
        order += 1;
    }
    if order == 0 && len < 0xfd {
        return alloc::vec![len as u8];
    }
    let order = order.max(1);
    let mut out = alloc::vec![0xfc + order as u8];
    out.extend_from_slice(&(len as u64).to_le_bytes()[..1 << order]);
    out
}

/// `embit.compact.read_from` (embit/compact.py:29-41) at the start of `data`: the length,
/// and how many bytes it took.
pub fn read_compact(data: &[u8]) -> Result<(usize, usize), DataError> {
    let first = *data.first().ok_or(DataError::EmptyStream)?;
    if first < 0xfd {
        return Ok((first as usize, 1));
    }
    let wanted = 1usize << (first - 0xfc);
    // a stream that runs short gives what it has: the legacy reads the bytes that are there
    let rest = &data[1..data.len().min(1 + wanted)];
    let mut value = 0usize;
    for (i, byte) in rest.iter().enumerate() {
        value |= (*byte as usize) << (8 * i);
    }
    Ok((value, 1 + rest.len()))
}

/// `helpers.encrypt` (helpers.py:39-49): the IV, then AES-256-CBC of the data with `80` and
/// zeros to the block.
pub fn encrypt(plain: &[u8], key: &[u8; 32], iv: &[u8; IV_SIZE]) -> Vec<u8> {
    let padded = iso7816_pad(plain);
    let mut buffer = Zeroizing::new(padded.to_vec());
    let mut aes = cbc::Encryptor::<Aes256>::new(key.into(), iv.into());
    let (blocks, _) = buffer.as_chunks_mut::<AES_BLOCK>();
    for block in blocks.iter_mut() {
        aes.encrypt_block(block.into());
    }
    let mut out = Vec::with_capacity(IV_SIZE + buffer.len());
    out.extend_from_slice(iv);
    out.extend_from_slice(&buffer);
    out
}

/// `helpers.decrypt` (helpers.py:52-67): the first 16 bytes are the IV, the rest is the
/// ciphertext. The legacy splits what the AES gives back on every `80`, wants nothing but
/// zeros after the last of them, and joins the rest back: the data ends at its last `80`,
/// an `80` inside it stays. A block that is all zeros has no `80` to end at, passes as it
/// is, and comes back empty.
pub fn decrypt(ct: &[u8], key: &[u8; 32]) -> Result<Zeroizing<Vec<u8>>, DataError> {
    let iv: [u8; IV_SIZE] = ct[..IV_SIZE.min(ct.len())]
        .try_into()
        .map_err(|_| DataError::Iv)?;
    let rest = &ct[IV_SIZE..];
    if !rest.len().is_multiple_of(AES_BLOCK) {
        return Err(DataError::BlockSize);
    }
    if rest.is_empty() {
        return Ok(Zeroizing::new(Vec::new()));
    }
    let mut plain = aes256_cbc_decrypt(key, &iv, rest).map_err(|_| DataError::BlockSize)?;
    let end = plain.iter().rposition(|&byte| byte == 0x80);
    match end {
        Some(end) if plain[end + 1..].iter().all(|&byte| byte == 0) => {
            plain.truncate(end);
            Ok(plain)
        }
        None if plain.iter().all(|&byte| byte == 0) => Ok(Zeroizing::new(Vec::new())),
        _ => Err(DataError::InvalidPadding),
    }
}

/// `helpers.aead_encrypt` (helpers.py:70-82): the compact length of the associated data,
/// the data, the encryption of the plaintext if there is one (nothing is encrypted, and no
/// IV is taken, for a plaintext of no byte), and the MAC of it all.
pub fn aead_encrypt(key: &[u8; 32], adata: &[u8], plaintext: &[u8], iv: &[u8; IV_SIZE]) -> Vec<u8> {
    let mut data = compact_to_bytes(adata.len());
    data.extend_from_slice(adata);
    if !plaintext.is_empty() {
        let aes_key = Zeroizing::new(tagged_hash("aes", key));
        data.extend_from_slice(&encrypt(plaintext, &aes_key, iv));
    }
    let hmac_key = Zeroizing::new(tagged_hash("hmac", key));
    data.extend_from_slice(&hmac_sha256(hmac_key.as_ref(), &[&data]));
    data
}

/// `helpers.aead_decrypt` (helpers.py:85-106): the associated data and the plaintext.
pub fn aead_decrypt(
    data: &[u8],
    key: &[u8; 32],
) -> Result<(Zeroizing<Vec<u8>>, Zeroizing<Vec<u8>>), DataError> {
    // the last 32 bytes are the MAC, the rest is what it is the MAC of; less than 32 bytes
    // is a MAC that matches nothing
    let split = data.len().saturating_sub(MAC_SIZE);
    let (ct, mac) = (&data[..split], &data[split..]);
    let hmac_key = Zeroizing::new(tagged_hash("hmac", key));
    if !ct_eq(&hmac_sha256(hmac_key.as_ref(), &[ct]), mac) {
        return Err(DataError::InvalidHmac);
    }
    let (len, used) = read_compact(ct)?;
    // the stream gives what is left of it, and the length is checked against that
    let adata = &ct[used..used.saturating_add(len).min(ct.len())];
    if adata.len() != len {
        return Err(DataError::InvalidLength);
    }
    let rest = &ct[used + adata.len()..];
    if rest.is_empty() {
        return Ok((Zeroizing::new(adata.to_vec()), Zeroizing::new(Vec::new())));
    }
    let aes_key = Zeroizing::new(tagged_hash("aes", key));
    Ok((Zeroizing::new(adata.to_vec()), decrypt(rest, &aes_key)?))
}

/// The records to put on the card: the legacy's object, its keys the names of `KEYS`
/// (memorycard.py:33). A record that is absent is not written.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Secrets<'a> {
    /// `enc`: the encryption key of the wallet.
    pub enc: Option<&'a [u8]>,
    /// `entropy`: the entropy of the recovery phrase.
    pub entropy: Option<&'a [u8]>,
}

impl Secrets<'_> {
    fn records(&self) -> impl Iterator<Item = (u8, &[u8])> {
        [(TAG_ENC, self.enc), (TAG_ENTROPY, self.entropy)]
            .into_iter()
            .filter_map(|(tag, value)| value.map(|value| (tag, value)))
    }
}

/// `MemoryCard.serialize_data` (memorycard.py:155-172): the records in the order of `KEYS`,
/// wrapped for the device or in the plain form.
pub fn serialize_data(
    secrets: &Secrets<'_>,
    secret: &[u8],
    encrypt: bool,
    iv: &[u8; IV_SIZE],
) -> Result<Vec<u8>, DataError> {
    let mut records = Vec::new();
    for (tag, value) in secrets.records() {
        // `bytes([len(obj[v])])`: one byte for the length, so no more than 255
        let len = u8::try_from(value.len()).map_err(|_| DataError::TooLong)?;
        records.extend_from_slice(&[tag, len]);
        records.extend_from_slice(value);
    }
    if encrypt {
        let adata = [&MAGIC[..], &tagged_hash("scid", secret)[..SCID_SIZE]].concat();
        let key = Zeroizing::new(tagged_hash("scenc", secret));
        Ok(aead_encrypt(&key, &adata, &records, iv))
    } else {
        let adata = [&MAGIC[..], &[0u8; SCID_SIZE][..]].concat();
        Ok(aead_encrypt(&PLAIN_KEY, &adata, &records, iv))
    }
}

/// What `parse_data` answers: the records it knows, as it read them.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Parsed {
    /// The `enc` record, where there is one.
    pub enc: Option<Zeroizing<Vec<u8>>>,
    /// The `entropy` record, where there is one.
    pub entropy: Option<Zeroizing<Vec<u8>>>,
    /// Whether the records were wrapped for a device (`encrypt=True` at the save), which is
    /// so for anything that carries the four bytes of a device, this one or another.
    pub encrypted: bool,
}

/// `MemoryCard.parse_data` (memorycard.py:174-203): the four bytes say the form and the
/// device, the MAC and the padding are checked, and a record of a tag the legacy does not
/// know is read and dropped. The same record twice keeps the last one, as a dict does.
pub fn parse_data(data: &[u8], secret: &[u8]) -> Result<Parsed, DataError> {
    let scid = tagged_hash("scid", secret);
    let scid = &scid[..SCID_SIZE];
    let prefix = &data[..(ADATA_SIZE + 1).min(data.len())];
    let (key, encrypted) = if prefix == [&[ADATA_SIZE as u8][..], &MAGIC[..], scid].concat() {
        (tagged_hash("scenc", secret), true)
    } else if prefix == [&[ADATA_SIZE as u8][..], &MAGIC[..], &[0u8; SCID_SIZE][..]].concat() {
        (PLAIN_KEY, false)
    } else {
        return Err(DataError::DifferentDevice);
    };
    let (_adata, plain) = aead_decrypt(data, &key)?;
    let mut parsed = Parsed {
        encrypted,
        ..Parsed::default()
    };
    let mut at = 0;
    while at < plain.len() {
        let tag = plain[at];
        at += 1;
        let len = *plain.get(at).ok_or(DataError::NoLength)? as usize;
        at += 1;
        let value = plain.get(at..at + len).ok_or(DataError::Cut)?;
        at += len;
        match tag {
            TAG_ENC => parsed.enc = Some(Zeroizing::new(value.to_vec())),
            TAG_ENTROPY => parsed.entropy = Some(Zeroizing::new(value.to_vec())),
            _ => {}
        }
    }
    Ok(parsed)
}

/// `bip39.mnemonic_to_bytes` (embit/bip39.py:10-63): the entropy of the phrase, which is
/// what the legacy stores for the key (memorycard.py:260). The legacy splits on single
/// spaces, wants a number of words that is a multiple of three from 12 to 24, and refuses a
/// word that is not in its list before it looks at the checksum.
pub fn words_to_entropy(words: &str) -> Result<Zeroizing<Vec<u8>>, DataError> {
    let count = words.split(' ').count();
    if !count.is_multiple_of(3) || !(12..=24).contains(&count) {
        return Err(DataError::InvalidPhrase);
    }
    for word in words.split(' ') {
        if Language::English.find_word(word).is_none() {
            return Err(DataError::UnknownWord(String::from(word)));
        }
    }
    match Mnemonic::parse_in_normalized(Language::English, words) {
        Ok(mnemonic) => Ok(Zeroizing::new(mnemonic.to_entropy())),
        // the count and the words are checked above: the checksum is what is left to fail
        Err(_) => Err(DataError::Checksum),
    }
}

/// `bip39.mnemonic_from_bytes` (embit/bip39.py:99-115): the phrase of the entropy.
pub fn entropy_to_words(entropy: &[u8]) -> Result<Zeroizing<String>, DataError> {
    if !entropy.len().is_multiple_of(4) || !(16..=32).contains(&entropy.len()) {
        return Err(DataError::EntropyLength);
    }
    match Mnemonic::from_entropy_in(Language::English, entropy) {
        Ok(mnemonic) => Ok(Zeroizing::new(mnemonic.to_string())),
        Err(_) => Err(DataError::EntropyLength),
    }
}

/// The fingerprint of a card as the legacy shows it (`hexid`, memorycard.py:356-358): the
/// first four bytes of `tagged_hash("smartcard/pubkey", …)` over the public key of the card
/// as its channel keeps it. `SecureChannel.get_card_pubkey` (securechannel.py:53-59) parses
/// the 65 bytes the card answers into the form libsecp256k1 keeps a point in: x and y, each
/// a 256-bit little-endian number (`secp256k1_pubkey_save`, secp256k1.c:293-305, with the
/// field elements of 64 bytes of both the 64-bit and the 32-bit builds), which is the x and
/// the y of the key backwards. `sec` is the 65 bytes the card answers, `04` first.
pub fn hexid(sec: &[u8; 65]) -> String {
    let mut held = [0u8; 64];
    for (i, byte) in held.iter_mut().enumerate() {
        let coordinate = 1 + (i / 32) * 32;
        *byte = sec[coordinate + 31 - i % 32];
    }
    to_hex(&tagged_hash("smartcard/pubkey", &held)[..SCID_SIZE])
}

fn to_hex(bytes: &[u8]) -> String {
    const DIGITS: &[u8; 16] = b"0123456789abcdef";
    let mut out = String::with_capacity(bytes.len() * 2);
    for &byte in bytes {
        out.push(DIGITS[(byte >> 4) as usize] as char);
        out.push(DIGITS[(byte & 0x0f) as usize] as char);
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn bytes(hex: &str) -> Vec<u8> {
        (0..hex.len() / 2)
            .map(|i| u8::from_str_radix(&hex[2 * i..2 * i + 2], 16).unwrap())
            .collect()
    }

    #[test]
    fn the_fingerprint_of_the_card_is_the_legacy_s_way_of_its_key() {
        // the card of the transcript of 2026-12-10: the legacy shows `016149f8` for it
        let sec: [u8; 65] = bytes("045a5b5731d0481b55d5d582079273064d970e1b2a8cf208dca5a1e71d77b390c386ca43be8bc463ba455a379ca5c366e153890b644992a56b7ae02b60f3150885").try_into().unwrap();
        assert_eq!(hexid(&sec), "016149f8");
        // the same four bytes hashed over the 65 bytes are not it
        assert_eq!(
            to_hex(&tagged_hash("smartcard/pubkey", &sec)[..4]),
            "bca4e01f"
        );
    }

    #[test]
    fn the_compact_length_grows_a_byte_at_a_time() {
        assert_eq!(compact_to_bytes(0), [0x00]);
        assert_eq!(compact_to_bytes(252), [0xfc]);
        assert_eq!(compact_to_bytes(253), [0xfd, 0xfd, 0x00]);
        assert_eq!(compact_to_bytes(65536), [0xfe, 0x00, 0x00, 0x01, 0x00]);
        assert_eq!(read_compact(&[0x09]).unwrap(), (9, 1));
        assert_eq!(read_compact(&[0xfd, 0x01]).unwrap(), (1, 2));
        assert_eq!(read_compact(&[]), Err(DataError::EmptyStream));
    }
}
