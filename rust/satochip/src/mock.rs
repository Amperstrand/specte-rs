//! A Satochip in memory, for the tests: the applet's side of the channel and of its
//! commands, written from the protocol alone (`PROTOCOL.md` of 2026-12-14). It makes every
//! signature with a high S, as the card does, and its BIP-32 is the one of `specte-wallet`.

use alloc::vec;
use alloc::vec::Vec;

use bitcoin_hashes::{sha256, Hash, HashEngine};
use secp256k1::{ecdsa::Signature, All, Message, PublicKey, Secp256k1, SecretKey};
use specte_smartcard::{ApduResponse, CardTransport, TransportError};
use specte_wallet::HdKey;
use zeroize::Zeroizing;

use crate::channel;
use crate::protocol::{ins, sw, APPLET_AID, CLA, PACKAGE_AID};

const ORDER: [u8; 32] = [
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFE,
    0xBA, 0xAE, 0xDC, 0xE6, 0xAF, 0x48, 0xA0, 0x3B, 0xBF, 0xD2, 0x5E, 0x8C, 0xD0, 0x36, 0x41, 0x41,
];

struct Session {
    key: Zeroizing<[u8; 16]>,
    mac: Zeroizing<[u8; 20]>,
    counter: u32,
}

pub struct MockCard {
    pub secp: Secp256k1<All>,
    pub protocol: (u8, u8),
    pub setup_done: bool,
    pub seeded: bool,
    pub pin: Option<Vec<u8>>,
    pub puk: Option<Vec<u8>>,
    pub tries: u8,
    pub verified: bool,
    pub ephemeral: SecretKey,
    pub authentikey: SecretKey,
    root: Option<HdKey>,
    pub(crate) staged: Option<HdKey>,
    session: Option<Session>,
    pub label: Vec<u8>,
    pub exchanges: usize,
    /// The card lost its session (a reset, a deselect): the next wrapped command is
    /// refused, once.
    pub lose_channel: bool,
    /// v0.14: the state of the reset dance.
    first_after_reset: bool,
    reset_left: u8,
}

fn status(code: u16) -> Result<ApduResponse, TransportError> {
    Ok(ApduResponse::status(code))
}

fn sha256_of(parts: &[&[u8]]) -> [u8; 32] {
    let mut engine = sha256::Hash::engine();
    for part in parts {
        engine.input(part);
    }
    sha256::Hash::from_engine(engine).to_byte_array()
}

/// `n - s`, with the order of secp256k1.
fn complement(mut s: [u8; 32]) -> [u8; 32] {
    let mut borrow = 0i32;
    for (out, order) in s.iter_mut().rev().zip(ORDER.iter().rev()) {
        let value = i32::from(*order) - i32::from(*out) - borrow;
        borrow = if value < 0 { 1 } else { 0 };
        *out = value as u8;
    }
    s
}

/// A DER signature with a high S.
fn signed_high(secp: &Secp256k1<All>, secret: &SecretKey, digest: [u8; 32]) -> Vec<u8> {
    let signature = secp.sign_ecdsa(&Message::from_digest(digest), secret);
    let compact = signature.serialize_compact();
    let (r, s) = compact.split_at(32);
    let s: &[u8; 32] = s.try_into().expect("thirty-two bytes");
    // already high: kept; low: replaced by its complement
    let mut low = signature;
    low.normalize_s();
    let s = if low == signature { complement(*s) } else { *s };
    let mut compact = Vec::with_capacity(64);
    compact.extend_from_slice(r);
    compact.extend_from_slice(&s);
    Signature::from_compact(&compact)
        .expect("a signature of the curve")
        .serialize_der()
        .to_vec()
}

/// The 78 bytes of an extended key in base58, with its four bytes of checksum.
pub(crate) fn base58(text: &str) -> Vec<u8> {
    const ALPHABET: &[u8] = b"123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
    let mut digits = Vec::new();
    for byte in text.bytes() {
        let Some(value) = ALPHABET.iter().position(|letter| *letter == byte) else {
            break;
        };
        let mut carry = value as u32;
        for digit in digits.iter_mut() {
            carry += u32::from(*digit) * 58;
            *digit = carry as u8;
            carry >>= 8;
        }
        while carry > 0 {
            digits.push(carry as u8);
            carry >>= 8;
        }
    }
    digits.reverse();
    let mut bytes = text
        .bytes()
        .take_while(|byte| *byte == b'1')
        .map(|_| 0u8)
        .collect::<Vec<u8>>();
    bytes.extend(digits);
    bytes
}

impl MockCard {
    /// A card of protocol v0.14-0.2 that is set up with `pin` and holds `seed`.
    pub fn v014(seed: &[u8], pin: &[u8]) -> Self {
        MockCard {
            secp: Secp256k1::new(),
            protocol: (0x00, 0x0E),
            setup_done: true,
            seeded: true,
            pin: Some(pin.to_vec()),
            puk: Some(b"1234567890123456".to_vec()),
            tries: 5,
            verified: false,
            ephemeral: SecretKey::from_slice(&[0x11u8; 32]).unwrap(),
            authentikey: SecretKey::from_slice(&[0x22u8; 32]).unwrap(),
            root: Some(HdKey::from_seed(seed).expect("a seed")),
            staged: None,
            session: None,
            label: Vec::new(),
            exchanges: 0,
            lose_channel: false,
            first_after_reset: true,
            reset_left: 0,
        }
    }

    /// A card of protocol v0.16-0.2 as a fresh install leaves it: no PIN, no seed.
    pub fn v016_fresh() -> Self {
        MockCard {
            protocol: (0x00, 0x10),
            setup_done: false,
            seeded: false,
            pin: None,
            puk: None,
            tries: 0,
            root: None,
            ..Self::v014(&[0u8; 32], b"1234")
        }
    }

    pub fn v016(&self) -> bool {
        self.protocol.1 >= 0x10
    }

    /// Another card in the seat: the same channel, another authentikey.
    pub fn another_authentikey(&mut self) {
        self.authentikey = SecretKey::from_slice(&[0x44u8; 32]).unwrap();
    }

    /// The authentikey of the card, as a public key.
    pub fn authentikey_public(&self) -> PublicKey {
        self.authentikey.public_key(&self.secp)
    }

    fn status_bytes(&self) -> Vec<u8> {
        vec![
            self.protocol.0,
            self.protocol.1,
            0,
            2,
            if self.setup_done { self.tries } else { 0 },
            if self.setup_done { 3 } else { 0 },
            0,
            0,
            0,
            u8::from(self.seeded),
            u8::from(self.setup_done),
            1,
        ]
    }

    fn two(len: usize) -> [u8; 2] {
        (len as u16).to_be_bytes()
    }

    /// `prefix | 0x0020 | x | self_sig_len | self_sig | auth_sig_len | auth_sig`.
    pub(crate) fn record(&self, prefix: &[u8], key: &HdKey) -> Vec<u8> {
        let public = key.public_key_with(&self.secp).expect("a key of the curve");
        let secret = key.secret_key().expect("a private key");
        let mut record = prefix.to_vec();
        record.extend_from_slice(&[0x00, 0x20]);
        record.extend_from_slice(&public.inner.x_only_public_key().0.serialize());
        let self_sig = signed_high(&self.secp, &secret, sha256_of(&[&record]));
        record.extend_from_slice(&Self::two(self_sig.len()));
        record.extend_from_slice(&self_sig);
        let auth_sig = self
            .secp
            .sign_ecdsa(
                &Message::from_digest(sha256_of(&[&record])),
                &self.authentikey,
            )
            .serialize_der()
            .to_vec();
        record.extend_from_slice(&Self::two(auth_sig.len()));
        record.extend_from_slice(&auth_sig);
        record
    }

    /// `0x0020 | x | sig_len | sig` of the authentikey.
    fn authentikey_record(&self) -> Vec<u8> {
        let public = self.authentikey.public_key(&self.secp);
        let mut record = vec![0x00, 0x20];
        record.extend_from_slice(&public.x_only_public_key().0.serialize());
        let signature = signed_high(&self.secp, &self.authentikey, sha256_of(&[&record]));
        record.extend_from_slice(&Self::two(signature.len()));
        record.extend_from_slice(&signature);
        record
    }

    fn handshake_record(&self) -> Vec<u8> {
        let mut record = Vec::new();
        record.extend_from_slice(&[0x00, 0x20]);
        record.extend_from_slice(
            &self
                .ephemeral
                .public_key(&self.secp)
                .x_only_public_key()
                .0
                .serialize(),
        );
        let self_sig = signed_high(&self.secp, &self.ephemeral, sha256_of(&[&record]));
        record.extend_from_slice(&Self::two(self_sig.len()));
        record.extend_from_slice(&self_sig);
        let auth_sig = self
            .secp
            .sign_ecdsa(
                &Message::from_digest(sha256_of(&[&record])),
                &self.authentikey,
            )
            .serialize_der()
            .to_vec();
        record.extend_from_slice(&Self::two(auth_sig.len()));
        record.extend_from_slice(&auth_sig);
        if self.v016() {
            record.extend_from_slice(&[0x00, 0x20]);
            record.extend_from_slice(
                &self
                    .authentikey
                    .public_key(&self.secp)
                    .x_only_public_key()
                    .0
                    .serialize(),
            );
        }
        record
    }

    fn factory_state(&mut self) {
        self.setup_done = false;
        self.seeded = false;
        self.pin = None;
        self.puk = None;
        self.tries = 0;
        self.verified = false;
        self.root = None;
        self.staged = None;
        self.session = None;
    }

    fn process(&mut self, data: &[u8]) -> Result<ApduResponse, TransportError> {
        if self.lose_channel {
            self.lose_channel = false;
            self.session = None;
            return status(0x9C21);
        }
        let Some(session) = self.session.as_ref() else {
            return status(0x9C21);
        };
        let Some(iv) = data.get(..16) else {
            return status(0x6700);
        };
        let Some(len) = data.get(16..18) else {
            return status(0x6700);
        };
        let len = usize::from(u16::from_be_bytes([len[0], len[1]]));
        let Some(ciphertext) = data.get(18..18 + len) else {
            return status(0x6700);
        };
        let Some(mac_len) = data.get(18 + len..20 + len) else {
            return status(0x6700);
        };
        let mac_len = usize::from(u16::from_be_bytes([mac_len[0], mac_len[1]]));
        let Some(mac) = data.get(20 + len..20 + len + mac_len) else {
            return status(0x6700);
        };
        if mac_len != 20 {
            return status(sw::SECURE_CHANNEL_WRONG_MAC);
        }
        let mut mac_input = Vec::with_capacity(18 + len);
        mac_input.extend_from_slice(iv);
        mac_input.extend_from_slice(&(len as u16).to_be_bytes());
        mac_input.extend_from_slice(ciphertext);
        if channel::hmac_sha1(&session.mac[..], &mac_input) != mac {
            return status(sw::SECURE_CHANNEL_WRONG_MAC);
        }
        let mut counter = [0u8; 4];
        counter.copy_from_slice(&iv[12..16]);
        let counter = u32::from_be_bytes(counter);
        if counter % 2 == 0 || counter <= self.session.as_ref().map_or(0, |session| session.counter)
        {
            return status(sw::SECURE_CHANNEL_WRONG_IV);
        }
        let iv: &[u8; 16] = iv.try_into().expect("sixteen bytes");
        let Ok(inner) = channel::decrypt(&session.key, iv, ciphertext) else {
            return status(0x6F00);
        };
        if inner.first() != Some(&CLA) {
            return status(0x6E00);
        }
        if let Some(session) = self.session.as_mut() {
            session.counter = counter + 1;
        }
        match self.dispatch(&inner) {
            Err(code) => status(code),
            Ok(answer) if answer.is_empty() => status(sw::OK),
            Ok(answer) => {
                let Some(session) = self.session.as_ref() else {
                    return status(0x9C21);
                };
                let mut iv = [0u8; 12].to_vec();
                iv.extend_from_slice(&(counter + 1).to_be_bytes());
                let ciphertext = channel::encrypt(
                    &session.key,
                    iv.as_slice().try_into().expect("sixteen bytes"),
                    &answer,
                );
                let mut payload = iv;
                payload.extend_from_slice(&Self::two(ciphertext.len()));
                payload.extend_from_slice(&ciphertext);
                Ok(ApduResponse::ok(payload))
            }
        }
    }

    fn dispatch(&mut self, inner: &[u8]) -> Result<Vec<u8>, u16> {
        let Some(header) = inner.get(..5) else {
            return Err(0x6700);
        };
        let (instruction, p1, p2, lc) = (header[1], header[2], header[3], usize::from(header[4]));
        let Some(data) = inner.get(5..5 + lc) else {
            return Err(0x6700);
        };
        if !self.setup_done
            && ![ins::SETUP, ins::GET_STATUS, ins::EXPORT_AUTHENTIKEY].contains(&instruction)
        {
            return Err(sw::SETUP_NOT_DONE);
        }
        let pin = || {
            if self.verified {
                Ok(())
            } else {
                Err(sw::UNAUTHORIZED)
            }
        };
        match instruction {
            ins::GET_STATUS => Ok(self.status_bytes()),
            ins::SETUP => {
                if self.setup_done {
                    return Err(sw::SETUP_ALREADY_DONE);
                }
                let mut at = 1 + usize::from(data[0]);
                let (pin_tries, _) = (data[at], data[at + 1]);
                at += 2;
                let len = usize::from(data[at]);
                let pin = data[at + 1..at + 1 + len].to_vec();
                at += 1 + len;
                let len = usize::from(data[at]);
                let puk = data[at + 1..at + 1 + len].to_vec();
                self.pin = Some(pin);
                self.puk = Some(puk);
                self.tries = pin_tries;
                self.setup_done = true;
                self.verified = false;
                Ok(Vec::new())
            }
            ins::VERIFY_PIN => {
                let Some(pin) = &self.pin else {
                    return Ok(Vec::new());
                };
                if self.tries == 0 {
                    return Err(sw::IDENTITY_BLOCKED);
                }
                if data == pin {
                    self.verified = true;
                    self.tries = 5;
                    Ok(Vec::new())
                } else {
                    self.tries -= 1;
                    self.verified = false;
                    Err(0x63C0 | u16::from(self.tries))
                }
            }
            ins::CHANGE_PIN => {
                let len = usize::from(data[0]);
                if self.tries == 0 {
                    return Err(sw::IDENTITY_BLOCKED);
                }
                if data[1..1 + len] != self.pin.clone().unwrap_or_default() {
                    self.tries -= 1;
                    self.verified = false;
                    return Err(0x63C0 | u16::from(self.tries));
                }
                let at = 1 + len;
                let new_len = usize::from(data[at]);
                self.pin = Some(data[at + 1..at + 1 + new_len].to_vec());
                self.verified = false;
                Ok(Vec::new())
            }
            ins::UNBLOCK_PIN => {
                if self.tries != 0 {
                    return Err(0x9C03);
                }
                let puk = if self.v016() {
                    &data[1..1 + usize::from(data[0])]
                } else {
                    data
                };
                if Some(puk) != self.puk.as_deref() {
                    return Err(0x63C0 | 2);
                }
                self.tries = 5;
                if self.v016() && data.len() > 1 + puk.len() {
                    let at = 1 + puk.len();
                    self.pin = Some(data[at + 1..at + 1 + usize::from(data[at])].to_vec());
                }
                self.verified = false;
                Ok(Vec::new())
            }
            ins::LOGOUT_ALL => {
                self.verified = false;
                Ok(Vec::new())
            }
            ins::EXPORT_AUTHENTIKEY => {
                pin()?;
                Ok(self.authentikey_record())
            }
            ins::BIP32_IMPORT_SEED => {
                pin()?;
                if self.seeded {
                    return Err(sw::BIP32_INITIALIZED_SEED);
                }
                let root = HdKey::from_seed(data).map_err(|_| 0x6F00u16)?;
                self.root = Some(root);
                self.seeded = true;
                Ok(self.authentikey_record())
            }
            ins::BIP32_RESET_SEED => {
                if !self.seeded {
                    return Err(sw::BIP32_UNINITIALIZED_SEED);
                }
                if Some(data) != self.pin.as_deref() {
                    self.tries -= 1;
                    return Err(0x63C0 | u16::from(self.tries));
                }
                self.seeded = false;
                self.root = None;
                self.staged = None;
                self.verified = false;
                Ok(Vec::new())
            }
            ins::BIP32_GET_EXTENDED_KEY => {
                pin()?;
                if !self.seeded {
                    return Err(sw::BIP32_UNINITIALIZED_SEED);
                }
                if p1 > 10 || data.len() != 4 * usize::from(p1) {
                    return Err(0x9C10);
                }
                let path = data
                    .as_chunks::<4>()
                    .0
                    .iter()
                    .map(|step| u32::from_be_bytes(*step))
                    .collect::<Vec<u32>>();
                let key = self
                    .root
                    .as_ref()
                    .expect("a seed")
                    .derive_private_with(&path, &self.secp)
                    .map_err(|_| 0x6F00u16)?;
                if p2 & 0x40 == 0 {
                    self.staged = Some(key.clone());
                }
                // the chain code in front, and a self-signature over everything
                let raw = base58(&key.to_base58(None).map_err(|_| 0x6F00u16)?);
                Ok(self.record(&raw[13..45], &key))
            }
            ins::SIGN_TRANSACTION_HASH => {
                pin()?;
                let Some(key) = &self.staged else {
                    return Err(0x9C13);
                };
                let mut digest = [0u8; 32];
                digest.copy_from_slice(&data[..32]);
                Ok(signed_high(
                    &self.secp,
                    &key.secret_key().map_err(|_| 0x6F00u16)?,
                    digest,
                ))
            }
            ins::RESET_TO_FACTORY => {
                if p1 != 0xAA || p2 != 0x55 {
                    return Err(0x6A86);
                }
                self.factory_state();
                Ok(Vec::new())
            }
            ins::CARD_LABEL => match p2 {
                1 => {
                    let mut answer = vec![self.label.len() as u8];
                    answer.extend_from_slice(&self.label);
                    Ok(answer)
                }
                0 => {
                    self.label = data[1..1 + usize::from(data[0])].to_vec();
                    Ok(Vec::new())
                }
                _ => Err(0x9C11),
            },
            _ => Err(0x6D00),
        }
    }
}

impl CardTransport for MockCard {
    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, TransportError> {
        self.exchanges += 1;
        match (
            apdu.first().copied().unwrap_or(0),
            apdu.get(1).copied().unwrap_or(0),
        ) {
            (0x00, 0xA4) => {
                self.session = None;
                match apdu.get(5..) {
                    Some(aid) if aid == APPLET_AID || aid == PACKAGE_AID => {
                        self.verified = false;
                        Ok(ApduResponse::ok(Vec::new()))
                    }
                    _ => status(sw::FILE_NOT_FOUND),
                }
            }
            (CLA, ins::GET_STATUS) => Ok(ApduResponse::ok(self.status_bytes())),
            (CLA, ins::INIT_SECURE_CHANNEL) => {
                let client = PublicKey::from_slice(&apdu[5..70])
                    .map_err(|_| TransportError::UnexpectedApdu)?;
                if self.v016() {
                    // the PIN is bound to the channel on v0.16
                    self.verified = false;
                }
                let (key, mac) = channel::session_keys(
                    &channel::ecdh_x(&self.secp, &self.ephemeral, &client)
                        .expect("a key of the curve"),
                );
                self.session = Some(Session {
                    key,
                    mac,
                    counter: 0,
                });
                Ok(ApduResponse::ok(self.handshake_record()))
            }
            (CLA, ins::PROCESS_SECURE_CHANNEL) => self.process(&apdu[5..]),
            (CLA, ins::RESET_TO_FACTORY_OLD) => {
                if !self.first_after_reset {
                    return status(0xFFFF);
                }
                self.first_after_reset = false;
                if self.reset_left == 0 {
                    self.reset_left = 5;
                }
                self.reset_left -= 1;
                if self.reset_left == 0 {
                    self.factory_state();
                }
                status(sw::RESET_DONE | u16::from(self.reset_left))
            }
            _ => status(0x6D00),
        }
    }

    fn reset(&mut self) -> Result<Vec<u8>, TransportError> {
        self.first_after_reset = true;
        self.session = None;
        self.verified = false;
        Ok(vec![0x3B, 0xD5])
    }

    fn present(&mut self) -> Result<bool, TransportError> {
        Ok(true)
    }
}
