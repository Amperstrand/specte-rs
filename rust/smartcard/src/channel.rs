use alloc::vec::Vec;
use core::fmt;

use aes::Aes256;
use bitcoin_hashes::{sha256, Hash, HashEngine, Hmac, HmacEngine};
use cbc::cipher::{BlockModeDecrypt, BlockModeEncrypt, KeyIvInit};
use secp256k1::{ecdsa::Signature, Message, PublicKey, Scalar, Secp256k1, SecretKey};
use zeroize::{Zeroize, Zeroizing};

pub const AES_BLOCK: usize = 16;
pub const IV_SIZE: usize = 16;
pub const MAC_SIZE: usize = 14;
pub const MAX_IV: u32 = 1 << 16;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ChannelError {
    NotOpen,
    MissingCardPubkey,
    InvalidHandshakeLength,
    InvalidMac,
    InvalidSignature,
    InvalidPadding,
    InvalidCiphertextLength,
    InvalidResponse,
    IvExhausted,
    CryptoError,
    CardError(u16),
}

impl fmt::Display for ChannelError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::NotOpen => write!(f, "secure channel is not open"),
            Self::MissingCardPubkey => write!(f, "card public key is not set"),
            Self::InvalidHandshakeLength => write!(f, "invalid handshake response length"),
            Self::InvalidMac => write!(f, "wrong HMAC"),
            Self::InvalidSignature => write!(f, "invalid card signature"),
            Self::InvalidPadding => write!(f, "wrong ISO 7816-4 padding"),
            Self::InvalidCiphertextLength => write!(f, "invalid ciphertext length"),
            Self::InvalidResponse => write!(f, "malformed secure response"),
            Self::IvExhausted => write!(f, "secure channel IV counter exhausted"),
            Self::CryptoError => write!(f, "cryptographic operation failed"),
            Self::CardError(code) => write!(f, "card returned secure error {:04x}", code),
        }
    }
}

#[derive(Clone)]
pub struct SessionKeys {
    pub host_aes_key: [u8; 32],
    pub card_aes_key: [u8; 32],
    pub host_mac_key: [u8; 32],
    pub card_mac_key: [u8; 32],
    pub shared_fingerprint: [u8; 4],
}

impl Drop for SessionKeys {
    fn drop(&mut self) {
        self.host_aes_key.zeroize();
        self.card_aes_key.zeroize();
        self.host_mac_key.zeroize();
        self.card_mac_key.zeroize();
        self.shared_fingerprint.zeroize();
    }
}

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

pub fn ecdh_x(
    secp: &Secp256k1<secp256k1::All>,
    privkey: &SecretKey,
    pubkey: &PublicKey,
) -> Result<Zeroizing<[u8; 32]>, ChannelError> {
    let scalar = Scalar::from(*privkey);
    let point = pubkey
        .mul_tweak(secp, &scalar)
        .map_err(|_| ChannelError::CryptoError)?;
    let serialized = point.serialize();
    let mut x = Zeroizing::new([0u8; 32]);
    x.copy_from_slice(&serialized[1..33]);
    Ok(x)
}

pub fn derive_master_secret(shared_x: &[u8; 32], card_nonce: &[u8; 32]) -> Zeroizing<[u8; 32]> {
    let mut engine = sha256::Hash::engine();
    engine.input(shared_x);
    engine.input(card_nonce);
    Zeroizing::new(sha256::Hash::from_engine(engine).to_byte_array())
}

pub fn derive_keys(master_secret: &[u8; 32]) -> SessionKeys {
    let derive = |prefix: &[u8]| -> [u8; 32] {
        let mut engine = sha256::Hash::engine();
        engine.input(prefix);
        engine.input(master_secret);
        sha256::Hash::from_engine(engine).to_byte_array()
    };
    let fp_hash = sha256::Hash::hash(master_secret).to_byte_array();
    let mut shared_fingerprint = [0u8; 4];
    shared_fingerprint.copy_from_slice(&fp_hash[..4]);
    SessionKeys {
        host_aes_key: derive(b"host_aes"),
        card_aes_key: derive(b"card_aes"),
        host_mac_key: derive(b"host_mac"),
        card_mac_key: derive(b"card_mac"),
        shared_fingerprint,
    }
}

/// HMAC-SHA256 of the parts, whole.
pub fn hmac_sha256(key: &[u8], parts: &[&[u8]]) -> [u8; 32] {
    let mut engine = HmacEngine::<sha256::Hash>::new(key);
    for part in parts {
        engine.input(part);
    }
    Hmac::<sha256::Hash>::from_engine(engine).to_byte_array()
}

pub fn hmac_sha256_trunc14(key: &[u8; 32], parts: &[&[u8]]) -> [u8; MAC_SIZE] {
    let full = hmac_sha256(key, parts);
    let mut out = [0u8; MAC_SIZE];
    out.copy_from_slice(&full[..MAC_SIZE]);
    out
}

pub fn iso7816_pad(data: &[u8]) -> Zeroizing<Vec<u8>> {
    let rem = (data.len() + 1) % AES_BLOCK;
    let pad_zeros = if rem == 0 { 0 } else { AES_BLOCK - rem };
    let mut buf = Zeroizing::new(Vec::with_capacity(data.len() + 1 + pad_zeros));
    buf.extend_from_slice(data);
    buf.push(0x80);
    buf.resize(data.len() + 1 + pad_zeros, 0x00);
    buf
}

pub fn iso7816_unpad(padded: &[u8]) -> Result<Zeroizing<Vec<u8>>, ChannelError> {
    if padded.is_empty() || !padded.len().is_multiple_of(AES_BLOCK) {
        return Err(ChannelError::InvalidPadding);
    }
    let mut i = padded.len();
    while i > 0 {
        i -= 1;
        match padded[i] {
            0x00 => continue,
            0x80 => return Ok(Zeroizing::new(padded[..i].to_vec())),
            _ => return Err(ChannelError::InvalidPadding),
        }
    }
    Err(ChannelError::InvalidPadding)
}

pub fn aes256_cbc_encrypt(
    key: &[u8; 32],
    iv: &[u8; IV_SIZE],
    padded_plaintext: &[u8],
) -> Result<Vec<u8>, ChannelError> {
    if padded_plaintext.is_empty() || !padded_plaintext.len().is_multiple_of(AES_BLOCK) {
        return Err(ChannelError::InvalidCiphertextLength);
    }
    let mut buf = padded_plaintext.to_vec();
    let mut enc = cbc::Encryptor::<Aes256>::new(key.into(), iv.into());
    let (blocks, rem) = buf.as_chunks_mut::<AES_BLOCK>();
    if !rem.is_empty() {
        return Err(ChannelError::InvalidCiphertextLength);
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
) -> Result<Zeroizing<Vec<u8>>, ChannelError> {
    if ciphertext.is_empty() || !ciphertext.len().is_multiple_of(AES_BLOCK) {
        return Err(ChannelError::InvalidCiphertextLength);
    }
    let mut buf = Zeroizing::new(ciphertext.to_vec());
    let mut dec = cbc::Decryptor::<Aes256>::new(key.into(), iv.into());
    let (blocks, rem) = buf.as_chunks_mut::<AES_BLOCK>();
    if !rem.is_empty() {
        return Err(ChannelError::InvalidCiphertextLength);
    }
    for b in blocks.iter_mut() {
        dec.decrypt_block(b.into());
    }
    Ok(buf)
}

pub fn iv_bytes(counter: u32) -> [u8; IV_SIZE] {
    (counter as u128).to_be_bytes()
}

pub fn encrypt_frame(
    aes_key: &[u8; 32],
    mac_key: &[u8; 32],
    iv_counter: u32,
    plaintext: &[u8],
) -> Result<Vec<u8>, ChannelError> {
    let padded = iso7816_pad(plaintext);
    let iv = iv_bytes(iv_counter);
    let mut ct = aes256_cbc_encrypt(aes_key, &iv, &padded)?;
    let mac = hmac_sha256_trunc14(mac_key, &[&iv, &ct]);
    ct.extend_from_slice(&mac);
    Ok(ct)
}

pub fn decrypt_frame(
    aes_key: &[u8; 32],
    mac_key: &[u8; 32],
    iv_counter: u32,
    frame: &[u8],
) -> Result<Zeroizing<Vec<u8>>, ChannelError> {
    if frame.len() < AES_BLOCK + MAC_SIZE {
        return Err(ChannelError::InvalidCiphertextLength);
    }
    let split = frame.len() - MAC_SIZE;
    let ct = &frame[..split];
    let recv_mac = &frame[split..];
    if !ct.len().is_multiple_of(AES_BLOCK) {
        return Err(ChannelError::InvalidCiphertextLength);
    }
    let iv = iv_bytes(iv_counter);
    let expected_mac = hmac_sha256_trunc14(mac_key, &[&iv, ct]);
    if !ct_eq(&expected_mac, recv_mac) {
        return Err(ChannelError::InvalidMac);
    }
    let plain = aes256_cbc_decrypt(aes_key, &iv, ct)?;
    iso7816_unpad(&plain)
}

pub struct SecureChannel {
    card_pubkey: Option<PublicKey>,
    keys: Option<SessionKeys>,
    iv: u32,
    is_open: bool,
}

impl Default for SecureChannel {
    fn default() -> Self {
        Self::new()
    }
}

impl SecureChannel {
    pub fn new() -> Self {
        Self {
            card_pubkey: None,
            keys: None,
            iv: 0,
            is_open: false,
        }
    }

    pub fn set_card_pubkey(&mut self, pubkey: PublicKey) {
        self.card_pubkey = Some(pubkey);
    }

    pub fn card_pubkey(&self) -> Option<PublicKey> {
        self.card_pubkey
    }

    pub fn is_open(&self) -> bool {
        self.is_open
    }

    pub fn iv(&self) -> u32 {
        self.iv
    }

    pub fn shared_fingerprint(&self) -> Option<[u8; 4]> {
        self.keys.as_ref().map(|k| k.shared_fingerprint)
    }

    pub fn finish_open_es(
        &mut self,
        secp: &Secp256k1<secp256k1::All>,
        host_ephemeral: &SecretKey,
        card_response: &[u8],
    ) -> Result<[u8; 4], ChannelError> {
        let card_pubkey = self.card_pubkey.ok_or(ChannelError::MissingCardPubkey)?;
        if card_response.len() <= 32 + MAC_SIZE {
            return Err(ChannelError::InvalidHandshakeLength);
        }
        let mut card_nonce = [0u8; 32];
        card_nonce.copy_from_slice(&card_response[..32]);
        let recv_mac = &card_response[32..32 + MAC_SIZE];
        let raw_sig = &card_response[32 + MAC_SIZE..];

        let shared_x = ecdh_x(secp, host_ephemeral, &card_pubkey)?;
        let master = derive_master_secret(&shared_x, &card_nonce);
        let keys = derive_keys(&master);

        let expected_mac = hmac_sha256_trunc14(&keys.card_mac_key, &[&card_nonce]);
        if !ct_eq(&expected_mac, recv_mac) {
            return Err(ChannelError::InvalidMac);
        }

        let mut signed_data = [0u8; 32 + MAC_SIZE];
        signed_data[..32].copy_from_slice(&card_nonce);
        signed_data[32..].copy_from_slice(recv_mac);
        let digest = sha256::Hash::hash(&signed_data).to_byte_array();
        let msg = Message::from_digest(digest);

        let mut sig = Signature::from_der(raw_sig).map_err(|_| ChannelError::InvalidSignature)?;
        sig.normalize_s();
        secp.verify_ecdsa(&msg, &sig, &card_pubkey)
            .map_err(|_| ChannelError::InvalidSignature)?;

        let fp = keys.shared_fingerprint;
        self.keys = Some(keys);
        self.iv = 0;
        self.is_open = true;
        Ok(fp)
    }

    pub fn encrypt(&self, plaintext: &[u8]) -> Result<Vec<u8>, ChannelError> {
        if !self.is_open {
            return Err(ChannelError::NotOpen);
        }
        if self.iv >= MAX_IV {
            return Err(ChannelError::IvExhausted);
        }
        let keys = self.keys.as_ref().ok_or(ChannelError::NotOpen)?;
        encrypt_frame(&keys.host_aes_key, &keys.host_mac_key, self.iv, plaintext)
    }

    pub fn decrypt(&self, frame: &[u8]) -> Result<Zeroizing<Vec<u8>>, ChannelError> {
        if !self.is_open {
            return Err(ChannelError::NotOpen);
        }
        let keys = self.keys.as_ref().ok_or(ChannelError::NotOpen)?;
        decrypt_frame(&keys.card_aes_key, &keys.card_mac_key, self.iv, frame)
    }

    pub fn advance_iv(&mut self) {
        self.iv = self.iv.saturating_add(1);
    }

    pub fn close(&mut self) {
        self.keys = None;
        self.iv = 0;
        self.is_open = false;
        self.card_pubkey = None;
    }
}
