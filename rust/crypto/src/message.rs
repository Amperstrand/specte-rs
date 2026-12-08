//! Signatures that are not of a transaction: a message signed with a key of the device,
//! the way Electrum wallets check it, and the master blinding key of SLIP-77. Both are
//! what the legacy `signmessage` and `blindingkeys` apps answer, in their format.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use bitcoin::hashes::{sha256d, Hash, HashEngine};
use bitcoin::hex::FromHex;
use bitcoin::secp256k1::hashes::hmac::{Hmac, HmacEngine};
use bitcoin::secp256k1::hashes::sha512;
use bitcoin::secp256k1::{Message, Secp256k1, SecretKey};
use specte_wallet::key::Wif;
use specte_wallet::network::Network;
use specte_wallet::path;

use crate::{base64, refused, Loaded};

/// The hash a message is signed over: SHA-256d of the prefix Electrum defined, the length
/// of the message as a CompactSize in front of it.
pub fn message_hash(message: &[u8]) -> [u8; 32] {
    let mut bytes = Vec::with_capacity(message.len() + 25);
    bytes.extend_from_slice(b"\x18Bitcoin Signed Message:\n");
    compact_size(message.len(), &mut bytes);
    bytes.extend_from_slice(message);
    sha256d::Hash::hash(&bytes).to_byte_array()
}

/// A length as a CompactSize of Bitcoin: one byte under 253, then two, four, eight.
fn compact_size(length: usize, out: &mut Vec<u8>) {
    match length {
        0..=0xfc => out.push(length as u8),
        0xfd..=0xffff => {
            out.push(0xfd);
            out.extend_from_slice(&(length as u16).to_le_bytes());
        }
        0x1_0000..=0xffff_ffff => {
            out.push(0xfe);
            out.extend_from_slice(&(length as u32).to_le_bytes());
        }
        _ => {
            out.push(0xff);
            out.extend_from_slice(&(length as u64).to_le_bytes());
        }
    }
}

/// The signature of a message, as the legacy `signmessage` command answers it: base64 of
/// a header byte and the compact 64-byte signature. `request` is what follows the
/// command word: the derivation path (or a fingerprint followed by one), a space, and
/// the message, `ascii:` or `base64:` encoded. The key is the one the device loaded.
pub fn sign_message(key: &Loaded, request: &str) -> Result<String, String> {
    let (derivation, message) = request
        .split_once(' ')
        .ok_or_else(|| refused("AppError", "Invalid data encoding"))?;
    // a path that starts with the fingerprint of the device instead of `m`
    let derivation = if let Some(rest) = derivation.strip_prefix('m') {
        String::from(rest)
    } else {
        if derivation.len() < 8 {
            return Err(refused("AppError", "Invalid data encoding"));
        }
        let fingerprint = Vec::<u8>::from_hex(&derivation[..8])
            .map_err(|_| refused("AppError", "Invalid data encoding"))?;
        if fingerprint != key.fingerprint() {
            return Err(refused("AppError", "Not my fingerprint"));
        }
        String::from(&derivation[8..])
    };
    let derivation = path::parse(&format!("m{derivation}"))
        .map_err(|e| refused(e.class(), "Invalid data encoding"))?;
    let message = match message.strip_prefix("ascii:") {
        Some(text) => text.as_bytes().to_vec(),
        None => base64::decode(
            message
                .strip_prefix("base64:")
                .ok_or_else(|| refused("AppError", "Invalid message encoding!"))?,
        )
        .ok_or_else(|| refused("AppError", "Invalid message encoding!"))?,
    };
    let secret = key
        .derive(&derivation)
        .and_then(|key| key.secret_key())
        .map_err(|_| refused("KeyStoreError", "Derivation failed"))?;
    let signature = Secp256k1::signing_only()
        .sign_ecdsa_recoverable(&Message::from_digest(message_hash(&message)), &secret);
    let (recovery, compact) = signature.serialize_compact();
    let mut ser = Vec::with_capacity(65);
    // 27, the recovery id, and 4 for a compressed public key
    ser.push(27 + recovery.to_i32() as u8 + 4);
    ser.extend_from_slice(&compact);
    Ok(base64::encode(&ser))
}

/// The master blinding key of SLIP-77: the left half of HMAC-SHA-512 of the seed under
/// the key `SLIP-0077`.
pub fn master_blinding_key(seed: &[u8]) -> [u8; 32] {
    let mut engine = HmacEngine::<sha512::Hash>::new(b"SLIP-0077");
    HashEngine::input(&mut engine, seed);
    let mac = Hmac::from_engine(engine);
    let mut key = [0u8; 32];
    key.copy_from_slice(&mac.as_byte_array()[..32]);
    key
}

/// The blinding key as the legacy answers `slip77`: the WIF of the master key on the
/// network the device is on.
pub fn blinding_wif(key: &Loaded, network: Network) -> Result<String, String> {
    let secret = SecretKey::from_slice(&key.blinding())
        .map_err(|_| refused("KeyStoreError", "Invalid blinding key"))?;
    Ok(Wif {
        secret,
        compressed: true,
        prefix: network.wif_prefix(),
    }
    .to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    use bitcoin::hex::{Case, DisplayHex};
    use bitcoin::secp256k1::ecdsa::{RecoverableSignature, RecoveryId};

    /// The compact signature and its recovery id from a message signature as this
    /// module answers it (the header byte without its 27 and its 4).
    fn recover(signature: &[u8]) -> (RecoverableSignature, RecoveryId) {
        let id = RecoveryId::from_i32(i32::from(signature[0]) - 31).expect("recovery id");
        (
            RecoverableSignature::from_compact(&signature[1..], id).expect("compact"),
            id,
        )
    }

    /// The test mnemonic of the spec.
    const WORDS: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

    /// The digest Electrum defines, for lengths around the CompactSize boundaries; the
    /// values are from the reference implementation of the hash (Python's `hashlib`).
    #[test]
    fn the_message_hash_is_the_electrum_one() {
        let hex = |message: &[u8]| message_hash(message).to_hex_string(Case::Lower);
        assert_eq!(
            hex(b"Hello World!"),
            "de4e9524586d6fce45667f9ff12f661e79870c4105fa0fb58af976619bb11432"
        );
        assert_eq!(
            hex(b""),
            "80e795d4a4caadd7047af389d9f7f220562feb6196032e2131e10563352c4bcc"
        );
        assert_eq!(
            hex(&vec![b'y'; 252]),
            "1c4ceb49d23f4d49b2e1fea9174e45f9989261582e79972b33e7e9c27d24b8f9"
        );
        assert_eq!(
            hex(&vec![b'y'; 253]),
            "543e8f88792c73dbefc10550b58a3b3c077c08a04db638d3011f66a78cacfcc2"
        );
        assert_eq!(
            hex(&vec![b'x'; 300]),
            "cfaa374801123c07586b32d81c6a355bb6c2b2fe3c0564c8a91c0edbc6bafdc3"
        );
        assert_eq!(
            hex(&(0u8..=255).chain(0u8..=255).collect::<Vec<u8>>()),
            "362b9e74a6203803fa72c5adc1da691029a289b448881b44c5378306e48e8975"
        );
    }

    /// SLIP-77's test vector: HMAC-SHA-512 of the seed `000102…0f` under `SLIP-0077`.
    #[test]
    fn the_blinding_key_is_the_slip_77_one() {
        let seed: Vec<u8> = (0u8..=15).collect();
        assert_eq!(
            master_blinding_key(&seed).to_hex_string(Case::Lower),
            "ad094fafe44eec7fcd0bc086b600af11642d7c12df3fa848c51becfb775a4f3b"
        );
        assert_eq!(
            master_blinding_key(&[0u8; 64]).to_hex_string(Case::Lower),
            "e0149784bea12010eac1804fb044bc85e8a137407ad5cda50a9821936fff0c4b"
        );
    }

    /// A message is signed with the key at the path, in the format Electrum reads, and
    /// the signature gives back the public key of that path.
    #[test]
    fn a_message_signature_is_the_key_s_proof() {
        let key = Loaded::load(WORDS).expect("key");
        let signature = sign_message(&key, "m/84h/1h/0h/0/0 ascii:hello specter").expect("signed");
        assert_eq!(signature.len(), 88);
        let bytes = base64::decode(&signature).expect("base64");
        let (compact, recovery) = recover(&bytes);
        assert_eq!(bytes[0], 27 + recovery.to_i32() as u8 + 4);
        let secp = Secp256k1::new();
        let public = secp
            .recover_ecdsa(
                &Message::from_digest(message_hash(b"hello specter")),
                &compact,
            )
            .expect("recovered");
        let derived = key
            .derive(&path::parse("m/84h/1h/0h/0/0").expect("path"))
            .expect("derived");
        assert_eq!(derived.public_key().expect("public key").inner, public);
        // the same message signed again is the same signature: the nonce is deterministic
        assert_eq!(
            sign_message(&key, "m/84h/1h/0h/0/0 ascii:hello specter").expect("signed"),
            signature
        );
    }

    /// The path may start with the fingerprint of the device, and only with that; the
    /// message is `ascii:` or `base64:`, and nothing else.
    #[test]
    fn the_request_is_read_as_the_legacy_reads_it() {
        let key = Loaded::load(WORDS).expect("key");
        let plain = sign_message(&key, "m/0/1 ascii:Hello World!").expect("signed");
        let hex = sign_message(&key, "73c5da0a/0/1 ascii:Hello World!").expect("signed");
        assert_eq!(hex, plain);
        let b64 = sign_message(&key, "m/0/1 base64:SGVsbG8gV29ybGQh").expect("signed");
        assert_eq!(b64, plain);
        assert_eq!(
            sign_message(&key, "73c5da0b/0/1 ascii:x"),
            Err("error: AppError: Not my fingerprint".into())
        );
        assert_eq!(
            sign_message(&key, "73c5da0/0/1 ascii:x"),
            Err("error: AppError: Invalid data encoding".into())
        );
        assert_eq!(
            sign_message(&key, "m/0/1"),
            Err("error: AppError: Invalid data encoding".into())
        );
        assert_eq!(
            sign_message(&key, "m/0/1 rot13:x"),
            Err("error: AppError: Invalid message encoding!".into())
        );
        assert_eq!(
            sign_message(&key, "m/0/1 base64:*"),
            Err("error: AppError: Invalid message encoding!".into())
        );
        // a message with spaces in it is one message
        assert_ne!(
            sign_message(&key, "m/0/1 ascii:Hello World!").expect("signed"),
            sign_message(&key, "m/0/1 ascii:Hello").expect("signed")
        );
    }

    /// The blinding key is answered as a WIF, compressed, with the prefix of the network.
    #[test]
    fn the_blinding_key_is_a_wif() {
        let key = Loaded::load(WORDS).expect("key");
        let wif = blinding_wif(&key, Network::Main).expect("wif");
        assert_eq!(wif.len(), 52);
        assert!(wif.starts_with('L') || wif.starts_with('K'), "{wif}");
        let test = blinding_wif(&key, Network::Regtest).expect("wif");
        assert!(test.starts_with('c'), "{test}");
        assert_ne!(wif, test);
        let parsed = Wif::parse(&wif).expect("parsed");
        assert_eq!(parsed.secret.secret_bytes(), key.blinding());
        assert!(parsed.compressed);
    }
}
