//! What the wallet asks of what is outside it: where entropy comes from (`Entropy`, and `OsEntropy` on a
//! host), and the hardware keystore that may hold the key (`RemoteKey`, with `PinCheck`).

use super::*;

/// Where the entropy of a new key and of `getrandom` comes from.
pub trait Entropy {
    /// Fills `bytes` with entropy, and says whether it did: a source that cannot makes
    /// the caller refuse instead of showing a key that is not random.
    fn fill(&self, bytes: &mut [u8]) -> bool;
}

/// The source of entropy of a host: the random device of the kernel.
#[cfg(feature = "std")]
pub struct OsEntropy;

#[cfg(feature = "std")]
impl Entropy for OsEntropy {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        use std::io::Read;
        std::fs::File::open("/dev/urandom")
            .and_then(|mut file| file.read_exact(bytes))
            .is_ok()
    }
}

/// Result of verifying a PIN against an external hardware keystore (such as a Satochip card).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PinCheck {
    /// PIN accepted; `seeded` is true when a seed is already present on the card.
    Verified { seeded: bool },
    /// Wrong PIN; `tries_left` remaining before the card blocks the PIN.
    Wrong { tries_left: u8 },
}

/// An external key backend whose seed never leaves its own hardware (for example a Satochip
/// JavaCard applet). The device asks it for PIN verification, BIP-32 public keys and 32-byte
/// ECDSA signatures.
pub trait RemoteKey: Send {
    /// Remaining and maximum PIN attempts at boot when the card is set up; `None` if not set up.
    fn pin_tries(&mut self) -> Result<Option<(u8, u8)>, String>;
    /// Verifies the PIN against the card.
    fn verify_pin(&mut self, pin: &[u8]) -> Result<PinCheck, String>;
    /// Changes the card PIN using the PIN already verified in this session.
    fn change_pin(&mut self, new_pin: &[u8]) -> Result<(), String>;
    /// Logs out of the card (clears verified PIN state; never wipes the seed).
    fn logout(&mut self);
    /// The card's authentikey, once known from the handshake (v0.16) or `EXPORT_AUTHENTIKEY`
    /// (v0.14).
    fn authentikey(&self) -> Option<bitcoin::secp256k1::PublicKey>;
    /// Pins the expected authentikey of the card: any card answering with another key is
    /// refused before credentials are sent to it.
    fn pin_authentikey(&mut self, key: bitcoin::secp256k1::PublicKey);
    /// Whether the card session was lost (transport failure, card removed, or wrong card)
    /// and requires a fresh PIN verification before further use.
    fn session_lost(&self) -> bool;
    /// Imports a 64-byte BIP-39 seed onto an unseeded card.
    fn import_seed(&mut self, seed: &[u8; 64]) -> Result<(), String>;
    /// Master key fingerprint (first 4 bytes of HASH160 of the master public key).
    fn fingerprint(&mut self) -> Result<[u8; 4], String>;
    /// Public extended key at `derivation` (`&[]` is the master public key).
    fn extended_public(&mut self, derivation: &[u32]) -> Result<HdKey, String>;
    /// Signs a 32-byte ECDSA digest with the key at `derivation`.
    fn sign_hash(
        &mut self,
        derivation: &[u32],
        digest: &[u8; 32],
    ) -> Result<bitcoin::secp256k1::ecdsa::Signature, String>;
}
