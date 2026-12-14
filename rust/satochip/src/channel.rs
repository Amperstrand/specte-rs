//! The secure channel of the applet: INS 0x81 and 0x82, the same from protocol v0.11 to
//! v0.16 (`SecureChannel.java` of v0.16-0.2, `CardEdge.java` of v0.14-0.2).
//!
//! The handshake is an ECDH of an ephemeral key of the device with an ephemeral key of the
//! card, whose public key is recovered from a self-signature on its x coordinate. The
//! session keys come from the shared x coordinate: `HMAC-SHA1(x, "sc_key")` gives the AES-128
//! key (its first 16 bytes), `HMAC-SHA1(x, "sc_mac")` the key of the MAC. A command is
//! PKCS#7-padded, encrypted in CBC with an IV of twelve random bytes and a counter that is
//! odd and grows by two, and MACed over the IV, the length and the ciphertext. A response is
//! encrypted the same way, numbered with the counter that follows, and is not MACed.

use alloc::vec::Vec;

use bitcoin_hashes::{sha1, sha256, Hash, HashEngine, Hmac, HmacEngine};
use cbc::cipher::{BlockModeDecrypt, BlockModeEncrypt, KeyIvInit};
use secp256k1::{
    ecdsa::Signature, All, Message, Parity, PublicKey, Scalar, Secp256k1, SecretKey, XOnlyPublicKey,
};
use zeroize::{Zeroize, Zeroizing};

use crate::error::Error;
use crate::protocol::{command, ins};

const BLOCK: usize = 16;
const MAC_LEN: usize = 20;
/// The most bytes of a command inside the channel: the MAC of the card takes a message of
/// 192 bytes at most (`HmacSha160.MAXMSGSIZE`), and the message is the IV, a length and
/// the ciphertext.
pub const MAX_INNER: usize = 159;

type Aes128CbcEnc = cbc::Encryptor<aes::Aes128>;
type Aes128CbcDec = cbc::Decryptor<aes::Aes128>;

pub fn hmac_sha1(key: &[u8], msg: &[u8]) -> [u8; MAC_LEN] {
    let mut engine = HmacEngine::<sha1::Hash>::new(key);
    engine.input(msg);
    Hmac::<sha1::Hash>::from_engine(engine).to_byte_array()
}

/// The x coordinate of `secret` times `point`: the shared secret the keys of the applet
/// come from. (`SharedSecret` of secp256k1 hashes the point, which the applet does not.)
pub(crate) fn ecdh_x(
    secp: &Secp256k1<All>,
    secret: &SecretKey,
    point: &PublicKey,
) -> Result<[u8; 32], Error> {
    let scalar = Scalar::from(*secret);
    let shared = point
        .mul_tweak(secp, &scalar)
        .map_err(|_| Error::Protocol("a shared point that is not on the curve"))?;
    Ok(shared.x_only_public_key().0.serialize())
}

/// The session keys of a shared x coordinate: `sc_key` and `sc_mac` of the applet.
pub fn session_keys(shared_x: &[u8; 32]) -> (Zeroizing<[u8; 16]>, Zeroizing<[u8; 20]>) {
    let session = hmac_sha1(shared_x, b"sc_key");
    let mut session_key = Zeroizing::new([0u8; 16]);
    session_key.copy_from_slice(&session[..16]);
    (session_key, Zeroizing::new(hmac_sha1(shared_x, b"sc_mac")))
}

/// PKCS#7, then AES-128-CBC.
pub fn encrypt(key: &[u8; 16], iv: &[u8; BLOCK], plaintext: &[u8]) -> Vec<u8> {
    let pad = BLOCK - plaintext.len() % BLOCK;
    let mut buf = plaintext.to_vec();
    buf.resize(plaintext.len() + pad, pad as u8);
    let mut enc = Aes128CbcEnc::new(key.into(), iv.into());
    let (blocks, rest) = buf.as_chunks_mut::<BLOCK>();
    debug_assert!(rest.is_empty());
    for block in blocks.iter_mut() {
        enc.encrypt_block(block.into());
    }
    buf
}

/// AES-128-CBC, then PKCS#7 with the padding checked.
pub fn decrypt(
    key: &[u8; 16],
    iv: &[u8; BLOCK],
    ciphertext: &[u8],
) -> Result<Zeroizing<Vec<u8>>, Error> {
    if ciphertext.is_empty() || !ciphertext.len().is_multiple_of(BLOCK) {
        return Err(Error::Channel);
    }
    let mut buf = Zeroizing::new(ciphertext.to_vec());
    let mut dec = Aes128CbcDec::new(key.into(), iv.into());
    let (blocks, rest) = buf.as_chunks_mut::<BLOCK>();
    if !rest.is_empty() {
        return Err(Error::Channel);
    }
    for block in blocks.iter_mut() {
        dec.decrypt_block(block.into());
    }
    let pad = usize::from(*buf.last().unwrap_or(&0));
    if !(1..=BLOCK).contains(&pad)
        || pad > buf.len()
        || !buf[buf.len() - pad..]
            .iter()
            .all(|byte| usize::from(*byte) == pad)
    {
        return Err(Error::Channel);
    }
    let len = buf.len();
    buf.truncate(len - pad);
    Ok(buf)
}

fn two(bytes: &[u8]) -> Result<usize, Error> {
    let Some(first) = bytes.first_chunk::<2>() else {
        return Err(Error::Protocol("a record that is too short"));
    };
    Ok(usize::from(u16::from_be_bytes(*first)))
}

/// The applet hashes what it signs with SHA-256, and signs the digest as it is.
pub(crate) fn digest_of(parts: &[&[u8]]) -> [u8; 32] {
    let mut engine = sha256::Hash::engine();
    for part in parts {
        engine.input(part);
    }
    sha256::Hash::from_engine(engine).to_byte_array()
}

fn signature_of(bytes: &[u8]) -> Result<Signature, Error> {
    Signature::from_der(bytes).map_err(|_| Error::Protocol("a signature that does not parse"))
}

pub(crate) fn verifies(
    secp: &Secp256k1<All>,
    digest: [u8; 32],
    signature: &[u8],
    key: &PublicKey,
) -> bool {
    // the applet does not make its S low, and secp256k1 refuses a high one: the S is
    // normalized first, which keeps the signature the same one
    signature_of(signature).is_ok_and(|mut signature| {
        signature.normalize_s();
        secp.verify_ecdsa(&Message::from_digest(digest), &signature, key)
            .is_ok()
    })
}

/// The public key of a signature over a digest, from its x coordinate alone: the signature
/// is tried under both parities. The applet does not make its S low, so it is normalized
/// first.
pub fn recover(
    secp: &Secp256k1<All>,
    digest: [u8; 32],
    coordx: &[u8; 32],
    signature: &[u8],
) -> Result<PublicKey, Error> {
    let mut signature = signature_of(signature)?;
    signature.normalize_s();
    let message = Message::from_digest(digest);
    let x = XOnlyPublicKey::from_slice(coordx)
        .map_err(|_| Error::Protocol("a key that is not on the curve"))?;
    for parity in [Parity::Even, Parity::Odd] {
        let key = x.public_key(parity);
        if secp.verify_ecdsa(&message, &signature, &key).is_ok() {
            return Ok(key);
        }
    }
    Err(Error::SignatureInvalid)
}

/// Reads a record the applet signs with the key it names: at `prefix` bytes into it,
/// `0x0020 | coordx | self_sig_len | self_sig`. The self-signature is over `0x0020 ||
/// coordx` and whatever stands in front (the chain code, for INS 0x6D). Gives the key and
/// the record through its self-signature.
pub fn recover_record<'a>(
    secp: &Secp256k1<All>,
    record: &'a [u8],
    prefix: usize,
) -> Result<(PublicKey, &'a [u8]), Error> {
    let Some(head) = record.get(..prefix) else {
        return Err(Error::Protocol("a key record that is too short"));
    };
    if record.get(prefix..prefix + 2) != Some(&[0x00, 0x20][..]) {
        return Err(Error::Protocol("a key record of another shape"));
    }
    let Some(coordx) = record.get(prefix + 2..prefix + 34) else {
        return Err(Error::Protocol("a key record that is too short"));
    };
    let sig_len = two(record
        .get(prefix + 34..)
        .ok_or(Error::Protocol("a key record that is too short"))?)?;
    let coordx: &[u8; 32] = coordx
        .try_into()
        .map_err(|_| Error::Protocol("a key record that is too short"))?;
    let Some(self_sig) = record.get(prefix + 36..prefix + 36 + sig_len) else {
        return Err(Error::Protocol("a key record without its signature"));
    };
    let digest = digest_of(&[head, &[0x00, 0x20], coordx]);
    Ok((
        recover(secp, digest, coordx, self_sig)?,
        &record[..prefix + 36 + sig_len],
    ))
}

/// After what a record's key signed, the applet puts the signature of its authentikey over
/// it (`auth_sig_len | auth_sig`). Reads it where the record has one, and `None` where it
/// ends: a card of v0.14 signs with the authentikey in some commands alone.
pub fn authentikey_signature(record: &[u8], self_signed: usize) -> Result<Option<&[u8]>, Error> {
    let Some(rest) = record.get(self_signed..) else {
        return Ok(None);
    };
    if rest.is_empty() {
        return Ok(None);
    }
    let sig_len = two(rest)?;
    let Some(signature) = rest.get(2..2 + sig_len) else {
        return Err(Error::Protocol(
            "a record without the signature of its authentikey",
        ));
    };
    Ok(Some(signature))
}

/// What the handshake gave.
pub struct Handshake {
    pub channel: Channel,
    /// The authentikey of the card: the one the caller pinned (the answer of the card was
    /// checked against it), or on protocol v0.16 the one the card named and signed. `None`
    /// where the card neither was checked nor named it.
    pub authentikey: Option<PublicKey>,
}

/// The request of the handshake: our ephemeral public key, uncompressed.
pub fn init_request(secret: &SecretKey, secp: &Secp256k1<All>) -> Vec<u8> {
    command(
        ins::INIT_SECURE_CHANNEL,
        0,
        0,
        &secret.public_key(secp).serialize_uncompressed(),
    )
}

/// The answer of the handshake (INS 0x81): `0x0020 | coordx | self_sig_len | self_sig |
/// auth_sig_len | auth_sig`, and on v0.16 `0x0020 | authentikey_coordx` at the end. The
/// first signature is of the ephemeral key of the card over `0x0020 || coordx`, the second
/// of its authentikey over everything before it.
pub fn init_response(
    secp: &Secp256k1<All>,
    secret: &SecretKey,
    response: &[u8],
    pinned: Option<&PublicKey>,
) -> Result<Handshake, Error> {
    let (card_ephemeral, signed) = recover_record(secp, response, 0)?;
    let after = &response[signed.len()..];
    let auth_sig = authentikey_signature(response, signed.len())?.ok_or(Error::Protocol(
        "a handshake without the signature of the authentikey",
    ))?;
    let digest = digest_of(&[signed]);
    let authentikey = match pinned {
        Some(pinned) => {
            if !verifies(secp, digest, auth_sig, pinned) {
                return Err(Error::WrongCard);
            }
            Some(*pinned)
        }
        None => {
            // v0.16 names the authentikey after its signature
            match after.get(2 + auth_sig.len()..) {
                None | Some([]) => None,
                Some([0x00, 0x20, coordx @ ..]) if coordx.len() == 32 => {
                    let coordx: &[u8; 32] = coordx
                        .try_into()
                        .map_err(|_| Error::Protocol("a handshake of another shape"))?;
                    Some(recover(secp, digest, coordx, auth_sig)?)
                }
                Some(_) => return Err(Error::Protocol("a handshake of another shape")),
            }
        }
    };
    let (session_key, mac_key) = session_keys(&ecdh_x(secp, secret, &card_ephemeral)?);
    Ok(Handshake {
        channel: Channel {
            session_key,
            mac_key,
            counter: 1,
            last: 0,
        },
        authentikey,
    })
}

/// The channel of one session: the keys and the counter of the device.
pub struct Channel {
    session_key: Zeroizing<[u8; 16]>,
    mac_key: Zeroizing<[u8; 20]>,
    /// Odd, and two more with every command.
    counter: u32,
    /// The counter of the last command: the card numbers its answer with the one after it.
    last: u32,
}

impl Drop for Channel {
    fn drop(&mut self) {
        self.session_key.zeroize();
        self.mac_key.zeroize();
    }
}

impl Channel {
    /// Wraps a command for the card: the APDU of INS 0x82, from twelve bytes of randomness.
    pub fn wrap(&mut self, inner: &[u8], random: &[u8; 12]) -> Result<Vec<u8>, Error> {
        if inner.is_empty() || inner.len() > MAX_INNER {
            return Err(Error::TooLong);
        }
        let mut iv = [0u8; BLOCK];
        iv[..12].copy_from_slice(random);
        iv[12..].copy_from_slice(&self.counter.to_be_bytes());
        let ciphertext = encrypt(&self.session_key, &iv, inner);
        let mut mac_input = Vec::with_capacity(BLOCK + 2 + ciphertext.len());
        mac_input.extend_from_slice(&iv);
        mac_input.extend_from_slice(&(ciphertext.len() as u16).to_be_bytes());
        mac_input.extend_from_slice(&ciphertext);
        let mac = hmac_sha1(&self.mac_key[..], &mac_input);
        let mut payload = Vec::with_capacity(BLOCK + 2 + ciphertext.len() + 2 + MAC_LEN);
        payload.extend_from_slice(&mac_input);
        payload.extend_from_slice(&(MAC_LEN as u16).to_be_bytes());
        payload.extend_from_slice(&mac);
        self.last = self.counter;
        self.counter = self.counter.wrapping_add(2);
        Ok(command(ins::PROCESS_SECURE_CHANNEL, 0, 0, &payload))
    }

    /// Opens the answer of a wrapped command: what came before its status word. An answer
    /// that is not what the last command was numbered with is refused.
    pub fn unwrap(&self, response: &[u8]) -> Result<Zeroizing<Vec<u8>>, Error> {
        let Some(iv) = response.get(..BLOCK) else {
            return Err(Error::Channel);
        };
        let iv: &[u8; BLOCK] = iv.try_into().map_err(|_| Error::Channel)?;
        let len = two(response.get(BLOCK..).ok_or(Error::Channel)?)?;
        if len == 0 || response.len() != BLOCK + 2 + len {
            return Err(Error::Channel);
        }
        let counter = u32::from_be_bytes(iv[12..16].try_into().map_err(|_| Error::Channel)?);
        if counter != self.last.wrapping_add(1) {
            return Err(Error::Channel);
        }
        decrypt(&self.session_key, iv, &response[BLOCK + 2..])
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The vector of the prototype client of 2026-11-15, which the farm of versions and
    /// two cards of v0.14 and v0.16 signed with.
    #[test]
    fn the_keys_of_the_handshake_are_those_of_the_applet() {
        let keys = session_keys(&[0u8; 32]);
        assert_eq!(
            &keys.0[..],
            &[
                0xa3, 0x22, 0x27, 0x62, 0x52, 0x23, 0x73, 0xfa, 0x0f, 0xf0, 0xd1, 0xca, 0xf7, 0x92,
                0x70, 0x3b
            ]
        );
        assert_eq!(keys.1.len(), 20);
    }

    #[test]
    fn what_is_wrapped_is_unwrapped() {
        let (session_key, mac_key) = session_keys(&[7u8; 32]);
        let mut channel = Channel {
            session_key,
            mac_key,
            counter: 1,
            last: 0,
        };
        let apdu = channel
            .wrap(&[0xB0, 0x3C, 0x00, 0x00, 0x00], &[3u8; 12])
            .unwrap();
        assert_eq!(&apdu[..5], &[0xB0, 0x82, 0x00, 0x00, 56]);
        assert_eq!(&apdu[5 + 12..5 + 16], &[0, 0, 0, 1]);
        assert!(channel.wrap(&[0u8; 160], &[0u8; 12]).is_err());
        // the answer: numbered with the counter that follows, and not MACed
        let iv: [u8; BLOCK] = [0u8; 12]
            .iter()
            .copied()
            .chain([0, 0, 0, 2])
            .collect::<Vec<u8>>()
            .try_into()
            .unwrap();
        let ciphertext = encrypt(&channel.session_key, &iv, b"answer");
        let mut answer = Vec::new();
        answer.extend_from_slice(&iv);
        answer.extend_from_slice(&(ciphertext.len() as u16).to_be_bytes());
        answer.extend_from_slice(&ciphertext);
        assert_eq!(&channel.unwrap(&answer).unwrap()[..], b"answer");
        // an answer of another number is refused
        let mut other = answer.clone();
        other[15] = 4;
        assert_eq!(channel.unwrap(&other), Err(Error::Channel));
    }

    #[test]
    fn a_padding_that_is_not_pkcs7_is_refused() {
        let key = [9u8; 16];
        let mut ciphertext = encrypt(&key, &[0u8; 16], b"four blocks and one byte");
        ciphertext[15] ^= 1;
        assert_eq!(decrypt(&key, &[0u8; 16], &ciphertext), Err(Error::Channel));
    }
}
