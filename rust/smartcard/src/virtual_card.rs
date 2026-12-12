use alloc::vec::Vec;

use bitcoin_hashes::{sha256, Hash, HashEngine};
use secp256k1::{Message, PublicKey, Secp256k1, SecretKey};
use zeroize::{Zeroize, Zeroizing};

use crate::apdu::{
    ApduResponse, CardTransport, TransportError, AID, CLOSE_SECURE_CHANNEL, ERR_ALREADY_UNLOCKED,
    ERR_LOCKED, ERR_NO_ATTEMPTS_LEFT, ERR_NO_PIN_SET, ERR_PIN_ALREADY_SET, ERR_UNKNOWN_CMD,
    ERR_UNKNOWN_SUBCMD, ERR_WRONG_LENGTH, ERR_WRONG_PIN, GET_PUBKEY, GET_RANDOM_CLEAR,
    OPEN_SECURE_CHANNEL, SECURE_MSG, SELECT, SW_APPLET_NOT_FOUND, SW_CLA_NOT_SUPPORTED,
    SW_CONDITIONS_NOT_SATISFIED, SW_INS_NOT_SUPPORTED, SW_OK, SW_WRONG_LENGTH,
};
use crate::channel::{
    ct_eq, decrypt_frame, derive_keys, derive_master_secret, ecdh_x, encrypt_frame,
    hmac_sha256_trunc14, SessionKeys, MAC_SIZE,
};
use crate::client::{
    PinState, CMD_CHANGE_PIN, CMD_ECHO, CMD_GET_DATA, CMD_LOCK, CMD_PIN_STATUS, CMD_SECURE_RANDOM,
    CMD_SET_DATA, CMD_SET_PIN, CMD_UNLOCK, CMD_UNSET_PIN,
};

const DEFAULT_ATR: [u8; 15] = [
    0x3B, 0xD5, 0x18, 0xFF, 0x81, 0x91, 0xFE, 0x1F, 0xC3, 0x80, 0x73, 0xC8, 0x21, 0x10, 0x0A,
];

pub struct VirtualMemoryCard {
    secp: Secp256k1<secp256k1::All>,
    card_secret: SecretKey,
    card_pubkey: PublicKey,
    rng_seed: [u8; 32],
    rng_counter: u64,
    selected: bool,
    session_keys: Option<SessionKeys>,
    iv: u32,
    pin_hash: Option<[u8; 32]>,
    attempts_left: u8,
    attempts_max: u8,
    pin_state: PinState,
    data: Vec<u8>,
}

impl Drop for VirtualMemoryCard {
    fn drop(&mut self) {
        self.data.zeroize();
        if let Some(ref mut h) = self.pin_hash {
            h.zeroize();
        }
        self.rng_seed.zeroize();
        self.session_keys = None;
    }
}

impl VirtualMemoryCard {
    pub fn new(card_secret: SecretKey, rng_seed: [u8; 32], attempts_max: u8) -> Self {
        let secp = Secp256k1::new();
        let card_pubkey = PublicKey::from_secret_key(&secp, &card_secret);
        Self {
            secp,
            card_secret,
            card_pubkey,
            rng_seed,
            rng_counter: 0,
            selected: false,
            session_keys: None,
            iv: 0,
            pin_hash: None,
            attempts_left: attempts_max,
            attempts_max,
            pin_state: PinState::NoPin,
            data: Vec::new(),
        }
    }

    pub fn card_pubkey(&self) -> PublicKey {
        self.card_pubkey
    }

    pub fn stored_data_len(&self) -> usize {
        self.data.len()
    }

    pub fn pin_state(&self) -> PinState {
        self.pin_state
    }

    fn next_random_32(&mut self) -> [u8; 32] {
        let mut engine = sha256::Hash::engine();
        engine.input(&self.rng_seed);
        engine.input(&self.rng_counter.to_be_bytes());
        self.rng_counter = self.rng_counter.wrapping_add(1);
        sha256::Hash::from_engine(engine).to_byte_array()
    }

    fn handle_open_es(&mut self, payload: &[u8]) -> ApduResponse {
        if payload.len() != 65 || payload[0] != 0x04 {
            return ApduResponse::status(SW_WRONG_LENGTH);
        }
        let host_pub = match PublicKey::from_slice(payload) {
            Ok(pk) => pk,
            Err(_) => return ApduResponse::status(SW_WRONG_LENGTH),
        };
        let shared_x = match ecdh_x(&self.secp, &self.card_secret, &host_pub) {
            Ok(x) => x,
            Err(_) => return ApduResponse::status(SW_CONDITIONS_NOT_SATISFIED),
        };
        let card_nonce = self.next_random_32();
        let master = derive_master_secret(&shared_x, &card_nonce);
        let keys = derive_keys(&master);
        let mac = hmac_sha256_trunc14(&keys.card_mac_key, &[&card_nonce]);

        let mut signed_data = [0u8; 32 + MAC_SIZE];
        signed_data[..32].copy_from_slice(&card_nonce);
        signed_data[32..].copy_from_slice(&mac);
        let digest = sha256::Hash::hash(&signed_data).to_byte_array();
        let msg = Message::from_digest(digest);
        let sig = self.secp.sign_ecdsa(&msg, &self.card_secret);
        let der = sig.serialize_der();

        let mut out = Vec::with_capacity(32 + MAC_SIZE + der.len());
        out.extend_from_slice(&card_nonce);
        out.extend_from_slice(&mac);
        out.extend_from_slice(&der);

        self.session_keys = Some(keys);
        self.iv = 0;
        ApduResponse::ok(out)
    }

    fn handle_secure_msg(&mut self, payload: &[u8]) -> ApduResponse {
        let keys = match self.session_keys.as_ref() {
            Some(k) => k,
            None => return ApduResponse::status(SW_CONDITIONS_NOT_SATISFIED),
        };
        let plain = match decrypt_frame(&keys.host_aes_key, &keys.host_mac_key, self.iv, payload) {
            Ok(p) => p,
            Err(_) => return ApduResponse::status(SW_CONDITIONS_NOT_SATISFIED),
        };
        let inner_resp = self.dispatch_inner(&plain);
        let keys = match self.session_keys.as_ref() {
            Some(k) => k,
            None => return ApduResponse::status(SW_CONDITIONS_NOT_SATISFIED),
        };
        let frame =
            match encrypt_frame(&keys.card_aes_key, &keys.card_mac_key, self.iv, &inner_resp) {
                Ok(f) => f,
                Err(_) => return ApduResponse::status(SW_CONDITIONS_NOT_SATISFIED),
            };
        self.iv = self.iv.saturating_add(1);
        ApduResponse::ok(frame)
    }

    fn ok_inner(data: &[u8]) -> Zeroizing<Vec<u8>> {
        let mut out = Zeroizing::new(Vec::with_capacity(2 + data.len()));
        out.extend_from_slice(&SW_OK.to_be_bytes());
        out.extend_from_slice(data);
        out
    }

    fn err_inner(code: u16) -> Zeroizing<Vec<u8>> {
        Zeroizing::new(code.to_be_bytes().to_vec())
    }

    fn verify_pin_and_consume(&mut self, candidate: &[u8]) -> Result<(), u16> {
        if candidate.len() != 32 {
            return Err(ERR_WRONG_LENGTH);
        }
        let stored = match self.pin_hash.as_ref() {
            Some(h) => h,
            None => return Err(ERR_NO_PIN_SET),
        };
        if ct_eq(stored, candidate) {
            self.attempts_left = self.attempts_max;
            Ok(())
        } else {
            self.attempts_left = self.attempts_left.saturating_sub(1);
            if self.attempts_left == 0 {
                self.pin_state = PinState::Bricked;
                self.data.zeroize();
                self.data.clear();
                Err(ERR_NO_ATTEMPTS_LEFT)
            } else {
                Err(ERR_WRONG_PIN)
            }
        }
    }

    fn dispatch_inner(&mut self, plain: &[u8]) -> Zeroizing<Vec<u8>> {
        if plain.len() < 2 {
            return Self::err_inner(ERR_WRONG_LENGTH);
        }
        let cmd = [plain[0], plain[1]];
        let body = &plain[2..];

        match cmd {
            CMD_ECHO => Self::ok_inner(body),
            CMD_SECURE_RANDOM => {
                let rnd = self.next_random_32();
                Self::ok_inner(&rnd)
            }
            CMD_PIN_STATUS => {
                Self::ok_inner(&[self.attempts_left, self.attempts_max, self.pin_state as u8])
            }
            CMD_UNLOCK => match self.pin_state {
                PinState::NoPin => Self::err_inner(ERR_NO_PIN_SET),
                PinState::Unlocked => Self::err_inner(ERR_ALREADY_UNLOCKED),
                PinState::Bricked => Self::err_inner(ERR_NO_ATTEMPTS_LEFT),
                PinState::Locked => match self.verify_pin_and_consume(body) {
                    Ok(()) => {
                        self.pin_state = PinState::Unlocked;
                        Self::ok_inner(&[])
                    }
                    Err(code) => Self::err_inner(code),
                },
            },
            CMD_LOCK => match self.pin_state {
                PinState::NoPin => Self::err_inner(ERR_NO_PIN_SET),
                PinState::Bricked => Self::err_inner(ERR_NO_ATTEMPTS_LEFT),
                PinState::Locked | PinState::Unlocked => {
                    self.pin_state = PinState::Locked;
                    Self::ok_inner(&[])
                }
            },
            CMD_SET_PIN => {
                if self.pin_state != PinState::NoPin {
                    return Self::err_inner(ERR_PIN_ALREADY_SET);
                }
                if body.len() != 32 {
                    return Self::err_inner(ERR_WRONG_LENGTH);
                }
                let mut hash = [0u8; 32];
                hash.copy_from_slice(body);
                self.pin_hash = Some(hash);
                self.attempts_left = self.attempts_max;
                self.pin_state = PinState::Locked;
                Self::ok_inner(&[])
            }
            CMD_CHANGE_PIN => match self.pin_state {
                PinState::NoPin => Self::err_inner(ERR_NO_PIN_SET),
                PinState::Locked => Self::err_inner(ERR_LOCKED),
                PinState::Bricked => Self::err_inner(ERR_NO_ATTEMPTS_LEFT),
                PinState::Unlocked => {
                    if body.len() != 66 || body[0] != 32 || body[33] != 32 {
                        return Self::err_inner(ERR_WRONG_LENGTH);
                    }
                    let old_h = &body[1..33];
                    let new_h = &body[34..66];
                    match self.verify_pin_and_consume(old_h) {
                        Ok(()) => {
                            let mut hash = [0u8; 32];
                            hash.copy_from_slice(new_h);
                            if let Some(ref mut prev) = self.pin_hash {
                                prev.zeroize();
                            }
                            self.pin_hash = Some(hash);
                            self.pin_state = PinState::Locked;
                            Self::ok_inner(&[])
                        }
                        Err(code) => Self::err_inner(code),
                    }
                }
            },
            CMD_UNSET_PIN => match self.pin_state {
                PinState::NoPin => Self::err_inner(ERR_NO_PIN_SET),
                PinState::Locked => Self::err_inner(ERR_LOCKED),
                PinState::Bricked => Self::err_inner(ERR_NO_ATTEMPTS_LEFT),
                PinState::Unlocked => match self.verify_pin_and_consume(body) {
                    Ok(()) => {
                        if let Some(ref mut prev) = self.pin_hash {
                            prev.zeroize();
                        }
                        self.pin_hash = None;
                        self.pin_state = PinState::NoPin;
                        Self::ok_inner(&[])
                    }
                    Err(code) => Self::err_inner(code),
                },
            },
            CMD_GET_DATA => match self.pin_state {
                PinState::Locked => Self::err_inner(ERR_LOCKED),
                PinState::Bricked => Self::err_inner(ERR_NO_ATTEMPTS_LEFT),
                PinState::NoPin | PinState::Unlocked => Self::ok_inner(&self.data),
            },
            CMD_SET_DATA => match self.pin_state {
                PinState::Locked => Self::err_inner(ERR_LOCKED),
                PinState::Bricked => Self::err_inner(ERR_NO_ATTEMPTS_LEFT),
                PinState::NoPin | PinState::Unlocked => {
                    self.data.zeroize();
                    self.data.clear();
                    self.data.extend_from_slice(body);
                    Self::ok_inner(&self.data)
                }
            },
            [0x00, _] | [0x01, _] | [0x03, _] | [0x05, _] => Self::err_inner(ERR_UNKNOWN_SUBCMD),
            _ => Self::err_inner(ERR_UNKNOWN_CMD),
        }
    }
}

impl CardTransport for VirtualMemoryCard {
    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, TransportError> {
        if apdu.len() < 4 {
            return Ok(ApduResponse::status(SW_WRONG_LENGTH));
        }
        let header: [u8; 4] = [apdu[0], apdu[1], apdu[2], apdu[3]];
        let payload = if apdu.len() == 4 {
            &[][..]
        } else {
            let lc = apdu[4] as usize;
            if apdu.len() != 5 + lc {
                return Ok(ApduResponse::status(SW_WRONG_LENGTH));
            }
            &apdu[5..]
        };

        if header == SELECT {
            if payload == AID {
                self.selected = true;
                self.session_keys = None;
                self.iv = 0;
                return Ok(ApduResponse::ok(Vec::new()));
            } else {
                self.selected = false;
                return Ok(ApduResponse::status(SW_APPLET_NOT_FOUND));
            }
        }

        if !self.selected {
            return Ok(ApduResponse::status(SW_CONDITIONS_NOT_SATISFIED));
        }

        if header[0] != 0xB0 {
            return Ok(ApduResponse::status(SW_CLA_NOT_SUPPORTED));
        }

        match header {
            GET_RANDOM_CLEAR => Ok(ApduResponse::ok(self.next_random_32().to_vec())),
            GET_PUBKEY => Ok(ApduResponse::ok(
                self.card_pubkey.serialize_uncompressed().to_vec(),
            )),
            OPEN_SECURE_CHANNEL => Ok(self.handle_open_es(payload)),
            SECURE_MSG => Ok(self.handle_secure_msg(payload)),
            CLOSE_SECURE_CHANNEL => {
                self.session_keys = None;
                self.iv = 0;
                Ok(ApduResponse::ok(Vec::new()))
            }
            _ => Ok(ApduResponse::status(SW_INS_NOT_SUPPORTED)),
        }
    }

    fn reset(&mut self) -> Result<Vec<u8>, TransportError> {
        self.selected = false;
        self.session_keys = None;
        self.iv = 0;
        if self.pin_state == PinState::Unlocked {
            self.pin_state = PinState::Locked;
        }
        Ok(DEFAULT_ATR.to_vec())
    }

    /// A card that is simulated is always in its seat.
    fn present(&mut self) -> Result<bool, TransportError> {
        Ok(true)
    }
}
