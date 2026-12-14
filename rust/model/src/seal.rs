//! The legacy Specter-DIY AEAD seal (`src/helpers.py:33-106`, `embit/compact.py:5-41`).
//!
//! Format of a sealed record or file:
//! `<compact-len(adata)> <adata> [<16-byte IV> <AES-256-CBC ciphertext>] <32-byte HMAC-SHA256>`
//!
//! Keys are derived from the 32-byte input key as `tagged_hash("aes", key)` and
//! `tagged_hash("hmac", key)`. Plaintext is padded with ISO 7816-4 (`0x80` followed by zero
//! bytes to a 16-byte block boundary, adding a whole block when already aligned); empty
//! plaintext emits no IV or ciphertext.
//!
//! What the legacy raises for data it cannot take is [`SealError`], by the class and the
//! message of the legacy. The IV of every encryption is an argument here, so that nothing
//! in this module reaches for randomness itself.

use alloc::vec::Vec;
use core::fmt;

use aes::Aes256;
use bitcoin_hashes::{sha256, Hash, HashEngine, Hmac, HmacEngine};
use cbc::cipher::{BlockModeDecrypt, BlockModeEncrypt, KeyIvInit};
use zeroize::Zeroizing;

pub const AES_BLOCK: usize = 16;
pub const IV_SIZE: usize = 16;
pub const MAC_SIZE: usize = 32;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SealError {
    /// `Exception("Invalid HMAC")` (`src/helpers.py:97`).
    InvalidHmac,
    /// `Exception("Invalid length")` (`src/helpers.py:102`).
    InvalidLength,
    /// `Exception("Invalid padding")` (`src/helpers.py:65`).
    InvalidPadding,
    /// `RuntimeError("Can't read one byte from the stream")` (`embit/compact.py:35`).
    EmptyStream,
    /// `ValueError("IV")` (`src/helpers.py:54-57`).
    Iv,
    /// `ValueError("blksize % 16")` (`src/helpers.py:58`).
    BlockSize,
}

impl SealError {
    pub fn class(&self) -> &'static str {
        match self {
            Self::InvalidHmac | Self::InvalidLength | Self::InvalidPadding => "Exception",
            Self::EmptyStream => "RuntimeError",
            Self::Iv | Self::BlockSize => "ValueError",
        }
    }

    pub fn message(&self) -> &'static str {
        match self {
            Self::InvalidHmac => "Invalid HMAC",
            Self::InvalidLength => "Invalid length",
            Self::InvalidPadding => "Invalid padding",
            Self::EmptyStream => "Can't read one byte from the stream",
            Self::Iv => "IV",
            Self::BlockSize => "blksize % 16",
        }
    }
}

impl fmt::Display for SealError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}: {}", self.class(), self.message())
    }
}

/// Constant-time byte-slice equality.
pub fn ct_eq(a: &[u8], b: &[u8]) -> bool {
    if a.len() != b.len() {
        return false;
    }
    let mut diff = 0u8;
    for (&x, &y) in a.iter().zip(b.iter()) {
        diff |= x ^ y;
    }
    diff == 0
}

pub fn sha256(data: &[u8]) -> [u8; 32] {
    sha256::Hash::hash(data).to_byte_array()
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

/// HMAC-SHA256 of the parts, whole.
pub fn hmac_sha256(key: &[u8], parts: &[&[u8]]) -> [u8; 32] {
    let mut engine = HmacEngine::<sha256::Hash>::new(key);
    for part in parts {
        engine.input(part);
    }
    Hmac::<sha256::Hash>::from_engine(engine).to_byte_array()
}

/// The padding of the legacy (helpers.py:45-48): `80`, then zeros to the block.
pub fn iso7816_pad(data: &[u8]) -> Zeroizing<Vec<u8>> {
    let rem = (data.len() + 1) % AES_BLOCK;
    let pad_zeros = if rem == 0 { 0 } else { AES_BLOCK - rem };
    let mut buf = Zeroizing::new(Vec::with_capacity(data.len() + 1 + pad_zeros));
    buf.extend_from_slice(data);
    buf.push(0x80);
    buf.resize(data.len() + 1 + pad_zeros, 0x00);
    buf
}

pub fn aes256_cbc_encrypt(
    key: &[u8; 32],
    iv: &[u8; IV_SIZE],
    padded_plaintext: &[u8],
) -> Result<Vec<u8>, SealError> {
    if padded_plaintext.is_empty() || !padded_plaintext.len().is_multiple_of(AES_BLOCK) {
        return Err(SealError::BlockSize);
    }
    let mut buf = padded_plaintext.to_vec();
    let mut enc = cbc::Encryptor::<Aes256>::new(key.into(), iv.into());
    let (blocks, rem) = buf.as_chunks_mut::<AES_BLOCK>();
    if !rem.is_empty() {
        return Err(SealError::BlockSize);
    }
    for b in blocks.iter_mut() {
        enc.encrypt_block(b.into());
    }
    Ok(buf)
}

pub fn aes256_cbc_decrypt(
    key: &[u8; 32],
    iv: &[u8; IV_SIZE],
    ciphertext: &[u8],
) -> Result<Zeroizing<Vec<u8>>, SealError> {
    if ciphertext.is_empty() || !ciphertext.len().is_multiple_of(AES_BLOCK) {
        return Err(SealError::BlockSize);
    }
    let mut buf = Zeroizing::new(ciphertext.to_vec());
    let mut dec = cbc::Decryptor::<Aes256>::new(key.into(), iv.into());
    let (blocks, rem) = buf.as_chunks_mut::<AES_BLOCK>();
    if !rem.is_empty() {
        return Err(SealError::BlockSize);
    }
    for b in blocks.iter_mut() {
        dec.decrypt_block(b.into());
    }
    Ok(buf)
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
pub fn read_compact(data: &[u8]) -> Result<(usize, usize), SealError> {
    let first = *data.first().ok_or(SealError::EmptyStream)?;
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
    let mut buffer = iso7816_pad(plain);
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
pub fn decrypt(ct: &[u8], key: &[u8; 32]) -> Result<Zeroizing<Vec<u8>>, SealError> {
    let iv: [u8; IV_SIZE] = ct[..IV_SIZE.min(ct.len())]
        .try_into()
        .map_err(|_| SealError::Iv)?;
    let rest = &ct[IV_SIZE..];
    if !rest.len().is_multiple_of(AES_BLOCK) {
        return Err(SealError::BlockSize);
    }
    if rest.is_empty() {
        return Ok(Zeroizing::new(Vec::new()));
    }
    let mut plain = aes256_cbc_decrypt(key, &iv, rest)?;
    let end = plain.iter().rposition(|&byte| byte == 0x80);
    match end {
        Some(end) if plain[end + 1..].iter().all(|&byte| byte == 0) => {
            plain.truncate(end);
            Ok(plain)
        }
        None if plain.iter().all(|&byte| byte == 0) => Ok(Zeroizing::new(Vec::new())),
        _ => Err(SealError::InvalidPadding),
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

/// What [`aead_decrypt`] gives: the associated data, and the plaintext.
pub type Decrypted = (Zeroizing<Vec<u8>>, Zeroizing<Vec<u8>>);

/// `helpers.aead_decrypt` (helpers.py:85-106): the associated data and the plaintext.
pub fn aead_decrypt(data: &[u8], key: &[u8; 32]) -> Result<Decrypted, SealError> {
    // the last 32 bytes are the MAC, the rest is what it is the MAC of; less than 32 bytes
    // is a MAC that matches nothing
    let split = data.len().saturating_sub(MAC_SIZE);
    let (ct, mac) = (&data[..split], &data[split..]);
    let hmac_key = Zeroizing::new(tagged_hash("hmac", key));
    if !ct_eq(&hmac_sha256(hmac_key.as_ref(), &[ct]), mac) {
        return Err(SealError::InvalidHmac);
    }
    let (len, used) = read_compact(ct)?;
    // the stream gives what is left of it, and the length is checked against that
    let adata = &ct[used..used.saturating_add(len).min(ct.len())];
    if adata.len() != len {
        return Err(SealError::InvalidLength);
    }
    let rest = &ct[used + adata.len()..];
    if rest.is_empty() {
        return Ok((Zeroizing::new(adata.to_vec()), Zeroizing::new(Vec::new())));
    }
    let aes_key = Zeroizing::new(tagged_hash("aes", key));
    Ok((Zeroizing::new(adata.to_vec()), decrypt(rest, &aes_key)?))
}
