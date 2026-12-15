use alloc::collections::BTreeMap;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use secp256k1::ecdsa::Signature;
use secp256k1::{All, Secp256k1};
use specte_crypto::{refused, PinCheck, RemoteKey};
use specte_model::RandomBytes;
use specte_smartcard::CardTransport;
use specte_wallet::path::HARDENED;
use specte_wallet::HdKey;

use crate::{Error, ExtendedKey, Satochip};

const MAX_PIN_TRIES: u8 = 5;

pub struct SatochipKey<C, R> {
    client: Satochip<C, R>,
    detected: bool,
    secp: Secp256k1<All>,
    cache: BTreeMap<Vec<u32>, HdKey>,
}

impl<C: CardTransport, R: RandomBytes> SatochipKey<C, R> {
    pub fn new(transport: C, random: R) -> Self {
        Self {
            client: Satochip::new(transport, random),
            detected: false,
            secp: Secp256k1::new(),
            cache: BTreeMap::new(),
        }
    }

    pub fn client(&self) -> &Satochip<C, R> {
        &self.client
    }

    pub fn client_mut(&mut self) -> &mut Satochip<C, R> {
        &mut self.client
    }

    fn ensure_detected(&mut self) -> Result<(), String> {
        if self.client.session_lost() {
            self.detected = false;
            self.cache.clear();
        }
        if !self.detected {
            self.client.detect().map_err(|e| refused(e.to_string()))?;
            self.detected = true;
        }
        Ok(())
    }

    fn derive_from_cache(&self, derivation: &[u32]) -> Option<HdKey> {
        if let Some(hit) = self.cache.get(derivation) {
            return Some(hit.clone());
        }
        for prefix_len in (0..derivation.len()).rev() {
            let tail = &derivation[prefix_len..];
            if tail.iter().any(|&step| step >= HARDENED) {
                break;
            }
            if let Some(base) = self.cache.get(&derivation[..prefix_len]) {
                if let Ok(derived) = base.derive_public_with(tail, &self.secp) {
                    return Some(derived);
                }
            }
        }
        None
    }

    fn extended_from_card(&mut self, derivation: &[u32]) -> Result<HdKey, String> {
        if let Some(hit) = self.derive_from_cache(derivation) {
            return Ok(hit);
        }
        let parent_fp = if derivation.is_empty() {
            [0u8; 4]
        } else {
            let parent = self.extended_from_card(&derivation[..derivation.len() - 1])?;
            parent
                .my_fingerprint_with(&self.secp)
                .map_err(|_| refused("Unknown error"))?
        };
        let card_key = self
            .client
            .extended_key(derivation, false)
            .map_err(|e| refused(e.to_string()))?;
        let depth = u8::try_from(derivation.len()).map_err(|_| refused("Derivation too deep"))?;
        let child = derivation.last().copied().unwrap_or(0);
        let hd = build_public_hd(&card_key, depth, parent_fp, child)?;
        self.cache.insert(derivation.to_vec(), hd.clone());
        Ok(hd)
    }
}

fn build_public_hd(
    key: &ExtendedKey,
    depth: u8,
    parent: [u8; 4],
    child: u32,
) -> Result<HdKey, String> {
    let mut raw = [0u8; 78];
    raw[..4].copy_from_slice(&[0x04, 0x88, 0xB2, 0x1E]);
    raw[4] = depth;
    raw[5..9].copy_from_slice(&parent);
    raw[9..13].copy_from_slice(&child.to_be_bytes());
    raw[13..45].copy_from_slice(&key.chaincode);
    raw[45..78].copy_from_slice(&key.public.serialize());
    HdKey::from_raw(raw).map_err(|_| refused("Invalid key from card"))
}

impl<C: CardTransport + Send, R: RandomBytes + Send> RemoteKey for SatochipKey<C, R> {
    fn pin_tries(&mut self) -> Result<Option<(u8, u8)>, String> {
        let status = self.client.detect().map_err(|e| refused(e.to_string()))?;
        self.detected = true;
        if status.needs_2fa {
            return Err(refused("Satochip 2FA is not supported"));
        }
        if !status.setup_done {
            return Ok(None);
        }
        Ok(Some((status.pin_tries, MAX_PIN_TRIES)))
    }

    fn verify_pin(&mut self, pin: &[u8]) -> Result<PinCheck, String> {
        self.ensure_detected()?;
        match self.client.verify_pin(pin) {
            Ok(()) => Ok(PinCheck::Verified {
                seeded: self.client.status().seeded,
            }),
            Err(Error::WrongPin(tries_left)) => Ok(PinCheck::Wrong { tries_left }),
            Err(Error::Blocked) => Ok(PinCheck::Wrong { tries_left: 0 }),
            Err(other) => Err(refused(format!("{other}"))),
        }
    }

    fn change_pin(&mut self, new_pin: &[u8]) -> Result<(), String> {
        self.ensure_detected()?;
        self.client
            .change_verified_pin(new_pin)
            .map_err(|e| refused(e.to_string()))
    }

    fn logout(&mut self) {
        self.cache.clear();
        self.detected = false;
        let _ = self.client.logout();
    }

    fn authentikey(&self) -> Option<secp256k1::PublicKey> {
        self.client.authentikey()
    }

    fn pin_authentikey(&mut self, key: secp256k1::PublicKey) {
        self.client.pin_authentikey(key);
    }

    fn session_lost(&self) -> bool {
        self.client.session_lost()
    }

    fn import_seed(&mut self, seed: &[u8; 64]) -> Result<(), String> {
        self.ensure_detected()?;
        self.cache.clear();
        self.client
            .import_seed(seed)
            .map(|_| ())
            .map_err(|e| refused(e.to_string()))
    }

    fn fingerprint(&mut self) -> Result<[u8; 4], String> {
        self.ensure_detected()?;
        let master = self.extended_from_card(&[])?;
        master
            .my_fingerprint_with(&self.secp)
            .map_err(|_| refused("Unknown error"))
    }

    fn extended_public(&mut self, derivation: &[u32]) -> Result<HdKey, String> {
        self.ensure_detected()?;
        self.extended_from_card(derivation)
    }

    fn sign_hash(&mut self, derivation: &[u32], digest: &[u8; 32]) -> Result<Signature, String> {
        self.ensure_detected()?;
        let der = self
            .client
            .sign_hash(derivation, digest)
            .map_err(|e| refused(e.to_string()))?;
        Signature::from_der(&der).map_err(|_| refused("Invalid signature from card"))
    }
}
