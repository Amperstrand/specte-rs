//! Signatures that are not of a transaction: a message signed with a key of the device,
//! the way Electrum wallets check it, and the master blinding key of SLIP-77. Both are
//! what the legacy `signmessage` and `blindingkeys` apps answer, in their format. The
//! request of a message signature is read once, for the screen that shows it and for the
//! signature.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use crate::stripped;

use bitcoin::hashes::{sha256d, Hash, HashEngine};
use bitcoin::hex::{Case, DisplayHex, FromHex};
use bitcoin::secp256k1::ecdsa::{RecoverableSignature, RecoveryId};
use bitcoin::secp256k1::hashes::hmac::{Hmac, HmacEngine};
use bitcoin::secp256k1::hashes::sha512;
use bitcoin::secp256k1::{Message, Secp256k1, SecretKey, Signing, Verification};
use specte_wallet::key::Wif;
use specte_wallet::network::Network;
use specte_wallet::path::{self, HARDENED};
use zeroize::Zeroizing;

use specte_model::ShownMessage;

use crate::{base64, refused, Loaded, RemoteKey};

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
pub fn sign_message<C: Signing>(
    secp: &Secp256k1<C>,
    key: &Loaded,
    request: &str,
) -> Result<String, String> {
    let (derivation, message) = read(Some(key.fingerprint()), request)?;
    let secret = key
        .derive_with(secp, &derivation)
        .and_then(|key| key.secret_key())
        .map_err(|_| refused("Unknown error"))?;
    let signature =
        secp.sign_ecdsa_recoverable(&Message::from_digest(message_hash(&message)), &secret);
    let (recovery, compact) = signature.serialize_compact();
    let mut ser = Vec::with_capacity(65);
    // 27, the recovery id, and 4 for a compressed public key
    ser.push(27 + recovery.to_i32() as u8 + 4);
    ser.extend_from_slice(&compact);
    Ok(base64::encode(&ser))
}

/// Signs a message using a hardware-backed [`RemoteKey`], recovering the Electrum recovery
/// id against the card's derived public key.
pub fn sign_message_by<C: Signing + Verification>(
    secp: &Secp256k1<C>,
    fingerprint: [u8; 4],
    card: &mut dyn RemoteKey,
    request: &str,
) -> Result<String, String> {
    let (derivation, message) = read(Some(fingerprint), request)?;
    let digest = message_hash(&message);
    let msg = Message::from_digest(digest);
    let mut signature = card.sign_hash(&derivation, &digest)?;
    signature.normalize_s();
    let pubkey = card
        .extended_public(&derivation)?
        .public_key_with(secp)
        .map_err(|_| refused("Unknown error"))?;
    let compact = signature.serialize_compact();
    let rec_id = (0..4)
        .find_map(|id| {
            let rid = RecoveryId::from_i32(id).ok()?;
            let rec = RecoverableSignature::from_compact(&compact, rid).ok()?;
            let recovered = secp.recover_ecdsa(&msg, &rec).ok()?;
            (recovered == pubkey.inner).then_some(id as u8)
        })
        .ok_or_else(|| refused("Unknown error"))?;
    let mut ser = Vec::with_capacity(65);
    ser.push(27 + rec_id + 4);
    ser.extend_from_slice(&compact);
    Ok(base64::encode(&ser))
}

/// A request of a message signature as the legacy reads it: the steps of the path and the
/// bytes of the message. A path that starts with the fingerprint of the device instead of
/// `m` has to name the key of the device, so a device without a key refuses it (the
/// legacy cannot be asked anything then: this is the line of its other apps); a path that
/// does not parse is refused the way the legacy's host answers a `ValueError`.
fn read(fingerprint: Option<[u8; 4]>, request: &str) -> Result<(Vec<u32>, Vec<u8>), String> {
    // the legacy splits the stripped request at the first space
    let request = stripped(request);
    let (token, message) = request
        .split_once(' ')
        .ok_or_else(|| refused("Invalid data encoding"))?;
    let path = if let Some(rest) = token.strip_prefix('m') {
        String::from(rest)
    } else {
        // the first eight characters of the token as hex. What is not hex (the slash
        // after a fingerprint of fewer than eight characters) is a `binascii` error in
        // the legacy, answered as an exception it does not know; fewer than four bytes
        // are not the fingerprint of the device
        let asked = Vec::<u8>::from_hex(token.get(..8).unwrap_or(token))
            .map_err(|_| refused("Unknown error"))?;
        let mine = fingerprint.ok_or_else(|| refused("Device is locked"))?;
        if asked != mine {
            return Err(refused("Not my fingerprint"));
        }
        String::from(token.get(8..).unwrap_or(""))
    };
    let steps = path::parse(&format!("m{path}")).map_err(|_| refused("Unknown error"))?;
    let message = match message.strip_prefix("ascii:") {
        Some(text) => text.as_bytes().to_vec(),
        // the base64 of a host may carry line breaks: they are not of the text
        None => base64::decode(&base64::without_whitespace(
            message
                .strip_prefix("base64:")
                .ok_or_else(|| refused("Invalid message encoding!"))?,
        ))
        .ok_or_else(|| refused("Invalid message encoding!"))?,
    };
    Ok((steps, message))
}

/// The rule the legacy writes above and under the text of a message, thirty-four
/// underscores (src/apps/signmessage/signmessage.py:63,65).
pub const RULE: &str = "__________________________________";

/// What the prompt of a message signature shows, as the legacy makes it: the path of the
/// key as the title names it, and the message between two rules: its bytes decoded as
/// text, or `Hex message:` with their hex when they are not UTF-8 (the MicroPython of
/// the device checks no other encoding than UTF-8, whatever the name it is given; its
/// check is the loose `utf8_check`, so an overlong form, a surrogate or a code point
/// above U+10FFFF is text there, and hex here).
pub fn show(fingerprint: Option<[u8; 4]>, request: &str) -> Result<ShownMessage, String> {
    let (steps, message) = read(fingerprint, request)?;
    let path = core::iter::once(String::from("m"))
        .chain(steps.iter().map(|step| {
            if *step >= HARDENED {
                format!("{}h", step - HARDENED)
            } else {
                format!("{step}")
            }
        }))
        .collect::<Vec<_>>()
        .join("/");
    // the decoding of the legacy fails on bytes that are not UTF-8, and the message is
    // shown as hex instead; as text it goes between two rules
    // (src/apps/signmessage/signmessage.py:62-68)
    let message = match core::str::from_utf8(&message) {
        Ok(text) => format!("Message:\n\n{RULE}\n{text}\n{RULE}"),
        Err(_) => format!("Hex message:\n\n{}", message.to_hex_string(Case::Lower)),
    };
    Ok(ShownMessage { path, message })
}

/// The master blinding key of SLIP-77, the way embit derives it for the legacy: the
/// right half of the HMAC-SHA-512 of `0x00` and the label `SLIP-0077`, under the left
/// half of the HMAC-SHA-512 of the seed under `Symmetric key seed`.
pub fn master_blinding_key(seed: &[u8]) -> Zeroizing<[u8; 32]> {
    let mut engine = HmacEngine::<sha512::Hash>::new(b"Symmetric key seed");
    HashEngine::input(&mut engine, seed);
    let root = Zeroizing::new(*Hmac::from_engine(engine).as_byte_array());
    let mut engine = HmacEngine::<sha512::Hash>::new(&root[..32]);
    HashEngine::input(&mut engine, b"\x00SLIP-0077");
    let node = Zeroizing::new(*Hmac::from_engine(engine).as_byte_array());
    Zeroizing::new(core::array::from_fn(|at| node[32 + at]))
}

/// The blinding key as the legacy answers `slip77`: the WIF of the master key on the
/// network the device is on.
pub fn blinding_wif(key: &Loaded, network: Network) -> Result<String, String> {
    let blinding = key.blinding();
    let secret = SecretKey::from_slice(&blinding[..]).map_err(|_| refused("Unknown error"))?;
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

    /// The master blinding key is the one embit derives for the legacy
    /// (`master_blinding_from_seed`, with the first vector of SLIP-0077: a seed of
    /// thirty-two characters `5`), and the one of the test mnemonic: the BIP-39 seed of
    /// the words, then the two HMACs of SLIP-0077, computed in Python.
    #[test]
    fn the_blinding_key_is_the_slip_77_one() {
        assert_eq!(
            master_blinding_key(&[b'5'; 32])
                .as_slice()
                .to_hex_string(Case::Lower),
            "4457fe1c2138f6f05b057a71600d8b0813ab73ab138e715fe62b7ba70a282a23"
        );
        let key = Loaded::load(WORDS).expect("key");
        assert_eq!(
            key.blinding().as_slice().to_hex_string(Case::Lower),
            "9c8e4f05c7711a98c838be228bcb84924d4570ca53f35fa1c793e58841d47023"
        );
    }

    /// A message is signed with the key at the path, in the format Electrum reads, and
    /// the signature gives back the public key of that path.
    #[test]
    fn a_message_signature_is_the_key_s_proof() {
        let secp = Secp256k1::new();
        let key = Loaded::load(WORDS).expect("key");
        let signature =
            sign_message(&secp, &key, "m/84h/1h/0h/0/0 ascii:hello specter").expect("signed");
        assert_eq!(signature.len(), 88);
        let bytes = base64::decode(&signature).expect("base64");
        let (compact, recovery) = recover(&bytes);
        assert_eq!(bytes[0], 27 + recovery.to_i32() as u8 + 4);
        let public = secp
            .recover_ecdsa(
                &Message::from_digest(message_hash(b"hello specter")),
                &compact,
            )
            .expect("recovered");
        let derived = key
            .derive_with(&secp, &path::parse("m/84h/1h/0h/0/0").expect("path"))
            .expect("derived");
        assert_eq!(
            derived.public_key_with(&secp).expect("public key").inner,
            public
        );
        // the same message signed again is the same signature: the nonce is deterministic
        assert_eq!(
            sign_message(&secp, &key, "m/84h/1h/0h/0/0 ascii:hello specter").expect("signed"),
            signature
        );
    }

    /// The path may start with the fingerprint of the device, and only with that; the
    /// message is `ascii:` or `base64:`, and nothing else. The request is stripped, and a
    /// text that is not eight characters of hex is no fingerprint, whatever its bytes.
    #[test]
    fn the_request_is_read_as_the_legacy_reads_it() {
        let secp = Secp256k1::signing_only();
        let key = Loaded::load(WORDS).expect("key");
        let plain = sign_message(&secp, &key, "m/0/1 ascii:Hello World!").expect("signed");
        let hex = sign_message(&secp, &key, "73c5da0a/0/1 ascii:Hello World!").expect("signed");
        assert_eq!(hex, plain);
        let b64 = sign_message(&secp, &key, "m/0/1 base64:SGVsbG8gV29ybGQh").expect("signed");
        assert_eq!(b64, plain);
        // whitespace around the request, and line breaks in the base64, change nothing
        assert_eq!(
            sign_message(&secp, &key, "  m/0/1 ascii:Hello World! \n").expect("signed"),
            plain
        );
        assert_eq!(
            sign_message(&secp, &key, "m/0/1 base64:SGVsbG8g\nV29ybGQh").expect("signed"),
            plain
        );
        assert_eq!(
            sign_message(&secp, &key, "73c5da0b/0/1 ascii:x"),
            Err("error: Not my fingerprint".into())
        );
        for (request, line) in [
            // not eight bytes of hex at the place of the fingerprint: a `binascii` error
            // in the legacy
            ("73c5da0/0/1 ascii:x", "error: Unknown error"),
            ("73c5da0h/0/1 ascii:x", "error: Unknown error"),
            ("\u{e9}\u{e9}\u{e9}/0/1 ascii:x", "error: Unknown error"),
            (
                "\u{e9}\u{e9}\u{e9}\u{e9}/0/1 ascii:x",
                "error: Unknown error",
            ),
            ("m/0/1", "error: Invalid data encoding"),
            ("m/x ascii:x", "error: Unknown error"),
            ("m/0/1 rot13:x", "error: Invalid message encoding!"),
            ("m/0/1 base64:*", "error: Invalid message encoding!"),
        ] {
            assert_eq!(
                sign_message(&secp, &key, request),
                Err(line.to_string()),
                "{request}"
            );
        }
        // a message with spaces in it is one message
        assert_ne!(
            sign_message(&secp, &key, "m/0/1 ascii:Hello World!").expect("signed"),
            sign_message(&secp, &key, "m/0/1 ascii:Hello").expect("signed")
        );
    }

    /// The prompt of a message signature shows the path as the legacy writes it and the
    /// message as text, or as hex when it is not UTF-8; the device needs no key to show a
    /// request that names its path with `m`, and refuses one that names a fingerprint.
    #[test]
    fn the_screen_of_a_message_signature_shows_the_message() {
        let key = Loaded::load(WORDS).expect("key");
        let shown = |request: &str| show(Some(key.fingerprint()), request);
        // as the legacy puts a text on the screen: between two rules (signmessage.py:62-68);
        // the rule is the literal of the legacy, thirty-four underscores
        assert_eq!(RULE.len(), 34);
        let framed = |text: &str| format!("Message:\n\n{RULE}\n{text}\n{RULE}");
        // stripped as the legacy strips bytes: the whitespace of ASCII, a vertical tab
        // included
        assert_eq!(
            shown(" m/0/1 ascii:hi\x0b\n").expect("shown").message,
            framed("hi")
        );
        // text in UTF-8 is text, whatever `decode("ascii")` is asked for
        assert_eq!(
            shown("m/0/1 base64:w6k=").expect("shown").message,
            framed("\u{e9}")
        );
        assert_eq!(
            shown("m/84h/1h/0h/0/0 ascii:hello specter").expect("shown"),
            ShownMessage {
                path: String::from("m/84h/1h/0h/0/0"),
                message: framed("hello specter")
            }
        );
        assert_eq!(
            shown("73c5da0a/0/1 ascii:hi").expect("shown"),
            ShownMessage {
                path: String::from("m/0/1"),
                message: framed("hi")
            }
        );
        assert_eq!(
            shown("m/0h base64:AP8A").expect("shown"),
            ShownMessage {
                path: String::from("m/0h"),
                message: String::from("Hex message:\n\n00ff00")
            }
        );
        // the bytes of ASCII are text, line breaks included
        assert_eq!(
            shown("m/0/1 ascii:a\nb").expect("shown").message,
            framed("a\nb")
        );
        assert!(show(None, "m/0/1 ascii:x").is_ok());
        assert_eq!(
            show(None, "73c5da0a/0/1 ascii:x"),
            Err(String::from("error: Device is locked"))
        );
        assert_eq!(
            shown("73c5da0b/0/1 ascii:x"),
            Err(String::from("error: Not my fingerprint"))
        );
        // a token that is hex but not four bytes is not the fingerprint of the device
        assert_eq!(
            shown("abcd ascii:x"),
            Err(String::from("error: Not my fingerprint"))
        );
        assert_eq!(
            shown("abcd/0/1 ascii:x"),
            Err(String::from("error: Unknown error"))
        );
    }

    /// What the loose check of the legacy lets pass, the strict check of the port refuses:
    /// `utf8_check` of the MicroPython of the device takes any lead byte from 0xc0 to 0xf7
    /// followed by the right count of continuation bytes
    /// (f469-disco/micropython/py/unicode.c:177-202), and `decode("ascii")` asks for no other
    /// check (py/objstr.c:156-168): an overlong form, a surrogate or a code point above
    /// U+10FFFF is text there, and stands between the rules. Measured on the oracle on
    /// 2026-12-29 (`bin/micropython_unix`): `ed a0 80` gives one character, U+D800; `c0 80`
    /// gives U+0000; `f4 90 80 80` gives U+110000. The port keeps the check of the standard:
    /// the person sees the bytes, never a decoding the standard forbids. A divergence
    /// recorded as an open decision (`message-not-strict-utf8`, #581). (`base64:7YCg`,
    /// the vector #581 named for the surrogate, is `ed 80 a0`: a character of Hangul, text
    /// on both.) The whole class, measured on the oracle by the reader of #604
    /// (2026-12-30), in three tables: what the legacy takes as text and the port as hex;
    /// what both take as hex; what both take as text. The port is held to every row of the
    /// three tables: a mirror of the loose check is seen, and the kinds of a stricter check
    /// that the third table holds (U+FFFE and U+FFFF, a NUL, the empty message, a leading
    /// and a trailing space, a tab, DEL, U+FEFF). A check stricter in another way (a
    /// control character other than NUL, line feed, tab and DEL; a length limit) is
    /// held by no test of the crate.
    #[test]
    fn a_message_the_loose_check_of_the_legacy_lets_pass_is_hex_here() {
        // the lead bytes 0xc0 to 0xf7 with their continuation bytes: an overlong form, a
        // surrogate, a code point above U+10FFFF (the last two, 0xf5 to 0xf7, reach
        // U+1FFFFF on the legacy)
        for (request, hex) in [
            ("m/0/1 base64:7aCA", "eda080"),
            ("m/0/1 base64:wIA=", "c080"),
            ("m/0/1 base64:9JCAgA==", "f4908080"),
            ("m/0/1 base64:wb8=", "c1bf"),
            ("m/0/1 base64:4ICA", "e08080"),
            ("m/0/1 base64:8ICAgA==", "f0808080"),
            ("m/0/1 base64:9YCAgA==", "f5808080"),
            ("m/0/1 base64:97+/vw==", "f7bfbfbf"),
        ] {
            assert_eq!(
                show(None, request).map(|shown| shown.message),
                Ok(format!("Hex message:\n\n{hex}")),
                "{request}"
            );
        }
        // a lead byte 0xf8 or more, a truncated sequence, a stray continuation byte, a
        // byte that is no lead, a lead byte followed by one that is no continuation
        // (`c0 41`): hex on the legacy too
        for (request, hex) in [
            ("m/0/1 base64:+IiAgIA=", "f888808080"),
            ("m/0/1 base64:/oSAgIA=", "fe84808080"),
            ("m/0/1 base64:wA==", "c0"),
            ("m/0/1 base64:4IA=", "e080"),
            ("m/0/1 base64:8JCA", "f09080"),
            ("m/0/1 base64:wEE=", "c041"),
            ("m/0/1 base64:gA==", "80"),
            ("m/0/1 base64:AP8A", "00ff00"),
        ] {
            assert_eq!(
                show(None, request).map(|shown| shown.message),
                Ok(format!("Hex message:\n\n{hex}")),
                "{request}"
            );
        }
        // text on both: the last character of the plane, the two the standard leaves out
        // of characters but admits of encodings, a NUL, the empty message, an emoji, the
        // ends of the surrogate range, the character the issue named, the smallest lead the
        // standard admits (U+00BF, `c2 bf`, against the overlong `c1 bf` of the first
        // table), a space before and after, a tab, DEL, U+FEFF
        let framed = |text: &str| format!("Message:\n\n{RULE}\n{text}\n{RULE}");
        for (request, text) in [
            ("m/0/1 base64:7YCg", "\u{D020}"),
            ("m/0/1 base64:9I+/vw==", "\u{10FFFF}"),
            ("m/0/1 base64:77++", "\u{FFFE}"),
            ("m/0/1 base64:77+/", "\u{FFFF}"),
            ("m/0/1 base64:AA==", "\0"),
            ("m/0/1 base64:YQBi", "a\0b"),
            ("m/0/1 base64:", ""),
            ("m/0/1 base64:8J+YgA==", "\u{1F600}"),
            ("m/0/1 base64:7Z+/", "\u{D7FF}"),
            ("m/0/1 base64:7oCA", "\u{E000}"),
            ("m/0/1 base64:wr8=", "\u{BF}"),
            ("m/0/1 base64:IGE=", " a"),
            ("m/0/1 base64:YSA=", "a "),
            ("m/0/1 base64:CQ==", "\t"),
            ("m/0/1 base64:fw==", "\u{7F}"),
            ("m/0/1 base64:77u/", "\u{FEFF}"),
        ] {
            assert_eq!(
                show(None, request).map(|shown| shown.message),
                Ok(framed(text)),
                "{request}"
            );
        }
    }

    /// The blinding key is answered as a WIF, compressed, with the prefix of the network:
    /// `base58check` of the key of the test mnemonic, in Python.
    #[test]
    fn the_blinding_key_is_a_wif() {
        let key = Loaded::load(WORDS).expect("key");
        let wif = blinding_wif(&key, Network::Main).expect("wif");
        assert_eq!(wif, "L2U2zGBgimb2vNee3bTw2y936PDJZXq3p7nMXEWuPP5MmpE1nCfv");
        let test = blinding_wif(&key, Network::Regtest).expect("wif");
        assert_eq!(test, "cSq2TBBY9qHJ5p7uS1H4QHe6icWiDyvjt9vpdeyQtVjN2ZKiyGYP");
        let parsed = Wif::parse(&test).expect("parsed");
        assert_eq!(parsed.secret.secret_bytes()[..], key.blinding()[..]);
        assert!(parsed.compressed);
    }
}
