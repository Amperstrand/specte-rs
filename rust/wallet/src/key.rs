//! No `no_std` crate compatible with `bitcoin = "=0.32.102"` holds an extended key of every
//! SLIP-132 version the device shows (`bitcoin::bip32` decodes only `x` and `t`, and `slip132`
//! 0.10.2 evaluated for #74 requires `std`, pins `bitcoin ^0.29.2`, and does not zeroize extended
//! private keys on drop), so `HdKey` keeps the 78 raw zeroized bytes and leaves the cryptography
//! to `bitcoin::bip32` and `secp256k1`. WIF private keys are here for the same reason: the prefix
//! is the device's choice.
//!
//! Every operation that needs a secp256k1 context comes twice: the method named without
//! a suffix makes a context of its own, and the one with the `_with` suffix takes the
//! caller's. Firmware that holds one context for the whole device calls the `_with`
//! methods and never allocates one per call.

use alloc::string::String;

use bitcoin::bip32::{ChainCode, ChildNumber, Fingerprint, Xpriv, Xpub};
use bitcoin::key::PublicKey;
use bitcoin::secp256k1::{Secp256k1, SecretKey, Signing, Verification};
use zeroize::{Zeroize, Zeroizing};

use crate::{error::Error, network, path::HARDENED};

/// An extended key: 78 bytes starting with the version, exactly as it travels in base58.
/// The version is whatever the key came with: the crate does not need to know it.
/// The bytes are wiped when the key is dropped.
#[derive(Clone, PartialEq, Eq)]
pub struct HdKey {
    raw: [u8; 78],
}

impl Drop for HdKey {
    fn drop(&mut self) {
        self.raw.zeroize();
    }
}

/// Where the key sits in its tree, never the key itself: a key may end up in a log, and
/// a private key must not.
impl core::fmt::Debug for HdKey {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        f.debug_struct("HdKey")
            .field("private", &self.is_private())
            .field("depth", &self.depth())
            .field("child", &self.child_number())
            .finish()
    }
}

fn four(bytes: &[u8]) -> [u8; 4] {
    [bytes[0], bytes[1], bytes[2], bytes[3]]
}

fn thirtytwo(bytes: &[u8]) -> [u8; 32] {
    bytes.try_into().expect("32 bytes")
}

/// An extended private key for as long as one calculation needs it. The scalar and the
/// chain code are wiped where they are when the guard is let go, however the calculation
/// ended: by its answer or by a refusal on the way.
struct GuardedXpriv(Xpriv);

impl Drop for GuardedXpriv {
    fn drop(&mut self) {
        // the scalar by the erasure of `secp256k1`, the chain code as zeros where it lies
        self.0.private_key.non_secure_erase();
        let chain: &mut [u8] = self.0.chain_code.as_mut();
        chain.zeroize();
    }
}

impl core::ops::Deref for GuardedXpriv {
    type Target = Xpriv;

    fn deref(&self) -> &Xpriv {
        &self.0
    }
}

/// The private key of 78 raw bytes, held behind its guard.
fn xpriv(raw: &[u8; 78]) -> Result<GuardedXpriv, Error> {
    Ok(GuardedXpriv(Xpriv {
        network: bitcoin::NetworkKind::Main,
        depth: raw[4],
        parent_fingerprint: Fingerprint::from(four(&raw[5..9])),
        child_number: ChildNumber::from(u32::from_be_bytes(four(&raw[9..13]))),
        private_key: SecretKey::from_slice(&raw[46..78]).map_err(|_| Error::HDError)?,
        chain_code: ChainCode::from(thirtytwo(&raw[13..45])),
    }))
}

fn xpub(raw: &[u8; 78]) -> Result<Xpub, Error> {
    Ok(Xpub {
        network: bitcoin::NetworkKind::Main,
        depth: raw[4],
        parent_fingerprint: Fingerprint::from(four(&raw[5..9])),
        child_number: ChildNumber::from(u32::from_be_bytes(four(&raw[9..13]))),
        public_key: bitcoin::secp256k1::PublicKey::from_slice(&raw[45..78])
            .map_err(|_| Error::HDError)?,
        chain_code: ChainCode::from(thirtytwo(&raw[13..45])),
    })
}

impl HdKey {
    /// Master key of a BIP-39 seed, with mainnet `xprv` version. The seed is the caller's
    /// to wipe: a device calls [`crate::mnemonic::root_key`], which wipes it.
    pub fn from_seed(seed: &[u8]) -> Result<HdKey, Error> {
        let master = GuardedXpriv(
            Xpriv::new_master(bitcoin::NetworkKind::Main, seed).map_err(|_| Error::HDError)?,
        );
        Ok(HdKey {
            raw: master.encode(),
        })
    }

    /// Decodes base58 text. A wrong checksum is a `ValueError`. An unknown version, a key
    /// that is not a valid curve point or scalar, or depth zero with a parent or an index
    /// is an `HDError`.
    pub fn parse(text: &str) -> Result<HdKey, Error> {
        let bytes =
            Zeroizing::new(bitcoin::base58::decode_check(text).map_err(|_| Error::ValueError)?);
        if bytes.len() < 78 {
            return Err(Error::HDError);
        }
        // the bytes are the key, so the copy here is wiped where it is, whatever the
        // checks say of it
        let mut raw = Zeroizing::new([0u8; 78]);
        raw.copy_from_slice(&bytes[..78]);
        let key = HdKey { raw: *raw };
        if key.depth() == 0 && key.parent_fingerprint() != [0, 0, 0, 0] {
            return Err(Error::HDError);
        }
        if key.is_private() {
            xpriv(&raw)?;
        } else {
            xpub(&raw)?;
        }
        let encoded = Zeroizing::new(bitcoin::base58::encode_check(&raw[..]));
        let tag = encoded.as_bytes()[1..4].to_vec();
        if tag != if key.is_private() { b"prv" } else { b"pub" } {
            return Err(Error::HDError);
        }
        if key.depth() == 0 && key.child_number() != 0 {
            return Err(Error::HDError);
        }
        Ok(key)
    }

    /// An extended key from its 78 bytes, checked as [`Self::parse`] checks them: what a
    /// crate of ours builds a key with that no text carries yet (`crate::bip85`).
    pub fn from_raw(raw: [u8; 78]) -> Result<HdKey, Error> {
        // the bytes are the key, so the copy here is wiped where it is, whatever the
        // checks say of it
        let raw = Zeroizing::new(raw);
        let key = HdKey { raw: *raw };
        if key.depth() == 0 && key.parent_fingerprint() != [0, 0, 0, 0] {
            return Err(Error::HDError);
        }
        if key.is_private() {
            xpriv(&raw)?;
        } else {
            xpub(&raw)?;
        }
        let encoded = Zeroizing::new(bitcoin::base58::encode_check(&raw[..]));
        if encoded.as_bytes()[1..4] != *if key.is_private() { b"prv" } else { b"pub" } {
            return Err(Error::HDError);
        }
        if key.depth() == 0 && key.child_number() != 0 {
            return Err(Error::HDError);
        }
        Ok(key)
    }

    /// Whether the key carries a secret.
    pub fn is_private(&self) -> bool {
        self.raw[45] == 0
    }

    /// Version bytes.
    pub fn version(&self) -> [u8; 4] {
        four(&self.raw[..4])
    }

    /// The same key with other version bytes.
    pub fn with_version(&self, version: [u8; 4]) -> HdKey {
        let mut raw = self.raw;
        raw[..4].copy_from_slice(&version);
        HdKey { raw }
    }

    /// Depth in the tree, zero for a master key.
    pub fn depth(&self) -> u8 {
        self.raw[4]
    }

    /// Fingerprint of the parent key.
    pub fn parent_fingerprint(&self) -> [u8; 4] {
        four(&self.raw[5..9])
    }

    /// Index of the key at its parent.
    pub fn child_number(&self) -> u32 {
        u32::from_be_bytes(four(&self.raw[9..13]))
    }

    /// Base58Check, with the key's own version unless other bytes are passed.
    /// A version whose base58 form does not say `prv` or `pub` for this key is an `HDError`.
    /// For a private key the text is the key: wiping it is the caller's work.
    pub fn to_base58(&self, version: Option<[u8; 4]>) -> Result<String, Error> {
        let text = bitcoin::base58::encode_check(
            &self.with_version(version.unwrap_or(self.version())).raw,
        );
        let tag = text.as_bytes().get(1..4);
        if tag != Some(if self.is_private() { b"prv" } else { b"pub" }) {
            return Err(Error::HDError);
        }
        Ok(text)
    }

    /// The secret scalar, a copy of its own: wiping it is the caller's work. `HDError` for
    /// a public key.
    pub fn secret_key(&self) -> Result<SecretKey, Error> {
        if !self.is_private() {
            return Err(Error::HDError);
        }
        SecretKey::from_slice(&self.raw[46..78]).map_err(|_| Error::HDError)
    }

    /// The public key.
    pub fn public_key(&self) -> Result<PublicKey, Error> {
        self.public_key_with(&Secp256k1::signing_only())
    }

    /// The public key, with a context of the caller.
    pub fn public_key_with<C: Signing>(&self, secp: &Secp256k1<C>) -> Result<PublicKey, Error> {
        if self.is_private() {
            let parent = xpriv(&self.raw)?;
            Ok(PublicKey::new(parent.private_key.public_key(secp)))
        } else {
            Ok(PublicKey::new(xpub(&self.raw)?.public_key))
        }
    }

    /// First four bytes of HASH160 of the public key.
    pub fn my_fingerprint(&self) -> Result<[u8; 4], Error> {
        self.my_fingerprint_with(&Secp256k1::signing_only())
    }

    /// First four bytes of HASH160 of the public key, with a context of the caller.
    pub fn my_fingerprint_with<C: Signing>(&self, secp: &Secp256k1<C>) -> Result<[u8; 4], Error> {
        Ok(four(&network::hash160(
            &self.public_key_with(secp)?.inner.serialize(),
        )))
    }

    /// Child key. An index of 2^31 or more is a hardened step, as the legacy reads it;
    /// a hardened child of a public key is an `HDError`. The child keeps the version of
    /// the parent.
    pub fn child(&self, index: u32) -> Result<HdKey, Error> {
        if self.is_private() {
            self.child_private_with(index, &Secp256k1::signing_only())
        } else {
            self.child_public_with(index, &Secp256k1::verification_only())
        }
    }

    /// The child key, with a context of the caller: a private parent needs one that
    /// signs, a public parent one that verifies.
    pub fn child_with<C: Signing + Verification>(
        &self,
        index: u32,
        secp: &Secp256k1<C>,
    ) -> Result<HdKey, Error> {
        if self.is_private() {
            self.child_private_with(index, secp)
        } else {
            self.child_public_with(index, secp)
        }
    }

    /// The child of a private key, with a context that signs. `HDError` for a public key.
    pub fn child_private_with<C: Signing>(
        &self,
        index: u32,
        secp: &Secp256k1<C>,
    ) -> Result<HdKey, Error> {
        if !self.is_private() {
            return Err(Error::HDError);
        }
        let number = if index >= HARDENED {
            ChildNumber::from_hardened_idx(index - HARDENED).map_err(|_| Error::HDError)?
        } else {
            ChildNumber::Normal { index }
        };
        let parent = xpriv(&self.raw)?;
        let child = GuardedXpriv(
            parent
                .derive_priv(secp, &[number])
                .map_err(|_| Error::HDError)?,
        );
        Ok(HdKey {
            raw: child.encode(),
        }
        .with_version(self.version()))
    }

    /// The child of a public key, with a context that verifies. `HDError` for a private
    /// key or a hardened index.
    pub fn child_public_with<C: Verification>(
        &self,
        index: u32,
        secp: &Secp256k1<C>,
    ) -> Result<HdKey, Error> {
        if self.is_private() || index >= HARDENED {
            return Err(Error::HDError);
        }
        let raw = xpub(&self.raw)?
            .ckd_pub(secp, ChildNumber::Normal { index })
            .map_err(|_| Error::HDError)?
            .encode();
        Ok(HdKey { raw }.with_version(self.version()))
    }

    /// Derives a path, child by child.
    pub fn derive(&self, path: &[u32]) -> Result<HdKey, Error> {
        if path.is_empty() {
            return Ok(self.clone());
        }
        if self.is_private() {
            self.derive_private_with(path, &Secp256k1::signing_only())
        } else {
            self.derive_public_with(path, &Secp256k1::verification_only())
        }
    }

    /// Derives a path, child by child, with a context of the caller.
    pub fn derive_with<C: Signing + Verification>(
        &self,
        path: &[u32],
        secp: &Secp256k1<C>,
    ) -> Result<HdKey, Error> {
        if self.is_private() {
            self.derive_private_with(path, secp)
        } else {
            self.derive_public_with(path, secp)
        }
    }

    /// Derives a path with a context that only signs: every key of the path is private.
    pub fn derive_private_with<C: Signing>(
        &self,
        path: &[u32],
        secp: &Secp256k1<C>,
    ) -> Result<HdKey, Error> {
        let mut key = self.clone();
        for &index in path {
            key = key.child_private_with(index, secp)?;
        }
        Ok(key)
    }

    /// Derives a path with a context that only verifies: every key of the path is public.
    pub fn derive_public_with<C: Verification>(
        &self,
        path: &[u32],
        secp: &Secp256k1<C>,
    ) -> Result<HdKey, Error> {
        let mut key = self.clone();
        for &index in path {
            key = key.child_public_with(index, secp)?;
        }
        Ok(key)
    }

    /// First four bytes of HASH160 of the public key of a public key, without a context.
    /// `HDError` for a private key.
    pub fn public_fingerprint(&self) -> Result<[u8; 4], Error> {
        if self.is_private() {
            return Err(Error::HDError);
        }
        Ok(four(&network::hash160(
            &xpub(&self.raw)?.public_key.serialize(),
        )))
    }

    /// The public key with the same derivation. `HDError` for a key that is already public
    /// or has a version without a public counterpart.
    pub fn to_public(&self) -> Result<HdKey, Error> {
        self.to_public_with(&Secp256k1::signing_only())
    }

    /// The public key with the same derivation, with a context of the caller.
    pub fn to_public_with<C: Signing>(&self, secp: &Secp256k1<C>) -> Result<HdKey, Error> {
        let version = crate::slip132::pub_version_for_priv(self.version()).ok_or(Error::HDError)?;
        let parent = xpriv(&self.raw)?;
        let public = Xpub {
            network: parent.network,
            depth: parent.depth,
            parent_fingerprint: parent.parent_fingerprint,
            child_number: parent.child_number,
            public_key: parent.private_key.public_key(secp),
            chain_code: parent.chain_code,
        };
        Ok(HdKey {
            raw: public.encode(),
        }
        .with_version(version))
    }
}

/// A WIF private key. `Copy`, so the secret is not wiped when a `Wif` is dropped: it
/// is the key of a descriptor with private keys in it, which nothing of the device
/// flow of this crate loads.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Wif {
    /// The secret scalar.
    pub secret: SecretKey,
    /// Whether the key is exported for a compressed public key.
    pub compressed: bool,
    /// First byte of the WIF text: `0x80` on mainnet, `0xef` elsewhere.
    pub prefix: u8,
}

impl Wif {
    /// Decodes WIF text: a known prefix, 32 bytes, and a `0x01` flag when compressed.
    pub fn parse(text: &str) -> Result<Wif, Error> {
        let bytes =
            Zeroizing::new(bitcoin::base58::decode_check(text).map_err(|_| Error::ValueError)?);
        let (prefix, rest) = bytes.split_first().ok_or(Error::ValueError)?;
        let (secret, flag) = match rest.len() {
            32 => (rest, None),
            33 if rest[32] == 0x01 => (&rest[..32], Some(())),
            _ => return Err(Error::ValueError),
        };
        if !matches!(*prefix, 0x80 | 0xef) {
            return Err(Error::ValueError);
        }
        Ok(Wif {
            secret: SecretKey::from_slice(secret).map_err(|_| Error::ValueError)?,
            compressed: flag.is_some(),
            prefix: *prefix,
        })
    }

    /// The public key.
    pub fn public_key(&self) -> PublicKey {
        self.public_key_with(&Secp256k1::signing_only())
    }

    /// The public key, with a context of the caller.
    pub fn public_key_with<C: Signing>(&self, secp: &Secp256k1<C>) -> PublicKey {
        PublicKey::new(self.secret.public_key(secp))
    }
}

/// WIF text.
impl core::fmt::Display for Wif {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        // the whole of the text in one buffer that never grows: a buffer that grows lets
        // go of the block that held the secret, as it was
        let mut bytes = Zeroizing::new([0u8; 34]);
        let secret = Zeroizing::new(self.secret.secret_bytes());
        bytes[0] = self.prefix;
        bytes[1..33].copy_from_slice(&secret[..]);
        let of = if self.compressed {
            bytes[33] = 0x01;
            &bytes[..]
        } else {
            &bytes[..33]
        };
        let text = Zeroizing::new(bitcoin::base58::encode_check(of));
        f.write_str(&text)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{descriptor::Descriptor, mnemonic, network::Network, slip132};
    use bitcoin::hex::{DisplayHex, FromHex};

    const SEED: &str = "5eb00bbddcf069084889a8ab9155568165f5c453ccb85e70811aaed6f6da5fc19a5ac40b389cd370d086206dec8aa6c43daea6690f20ad3d8d48b2d2ce9e38e4";

    /// A private key prints where it sits, never what it is.
    #[test]
    fn the_debug_of_a_key_is_not_the_key() {
        let root = mnemonic::root_key(
            "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about",
            "",
        )
        .expect("root");
        let shown = format!("{root:?}");
        assert!(shown.starts_with("HdKey { private: true"), "{shown}");
        let xprv = root.to_base58(None).expect("xprv");
        assert!(!shown.contains(&xprv[..20]), "{shown}");
        let seed = Vec::<u8>::from_hex(SEED).expect("hex");
        let key = HdKey::from_seed(&seed).expect("key");
        let shown = format!("{key:?}");
        let head: Vec<String> = (0..12).map(|i| key.raw[i].to_string()).collect();
        assert!(!shown.contains(&head.join(", ")), "{shown}");
    }

    /// BIP-84 vector 1, derived with a context of the caller and with the path of the
    /// legacy: the same keys, the same addresses.
    #[test]
    fn a_context_of_the_caller_derives_what_a_local_one_does() {
        let seed = Vec::<u8>::from_hex(SEED).expect("hex");
        let secp = Secp256k1::new();
        let root = HdKey::from_seed(&seed).expect("root");
        let zprv = slip132::version(Network::Main, "zprv").expect("zprv");
        let zpub = slip132::version(Network::Main, "zpub").expect("zpub");
        let account = [84 + HARDENED, HARDENED, HARDENED];
        let local = root.derive(&account).expect("account");
        assert_eq!(local, root.derive_with(&account, &secp).expect("account"));
        assert_eq!(
            local.to_base58(Some(zprv)).expect("zprv"),
            "zprvAdG4iTXWBoARxkkzNpNh8r6Qag3irQB8PzEMkAFeTRXxHpbF9z4QgEvBRmfvqWvGp42t42nvgGpNgYSJA9iefm1yYNZKEm7z6qUWCroSQnE"
        );
        assert_eq!(
            root.my_fingerprint_with(&secp).expect("fingerprint"),
            root.my_fingerprint().expect("fingerprint")
        );
        assert_eq!(
            root.my_fingerprint()
                .expect("fingerprint")
                .to_lower_hex_string(),
            "73c5da0a"
        );
        let public = local
            .to_public_with(&secp)
            .expect("zpub key")
            .with_version(zpub);
        let text = format!(
            "wpkh([73c5da0a/84h/0h/0h]{}/{{0,1}}/*)",
            public.to_base58(None).expect("base58")
        );
        let descriptor = Descriptor::parse_with(&secp, &text).expect("descriptor");
        let local = descriptor.address(0, 0).expect("address");
        let shared = descriptor.address_with(&secp, 0, 0).expect("address");
        assert_eq!(local.script_pubkey, shared.script_pubkey);
        assert_eq!(
            shared.address(Network::Main).expect("address").to_string(),
            "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu"
        );
        assert_eq!(
            descriptor
                .address_with(&secp, 0, 1)
                .expect("change")
                .address(Network::Main)
                .expect("address")
                .to_string(),
            "bc1q8c6fshw2dlwun7ekn9qwf37cu2rn755upcp6el"
        );
    }

    #[test]
    fn a_dropped_key_leaves_no_bytes_behind() {
        let key = HdKey::from_seed(&[0x42; 64]).expect("key");
        let text = key.to_base58(None).expect("base58");
        let copy = key.clone();
        let mut slot = [0xff; 78];
        let at = slot.as_mut_ptr() as *mut HdKey;
        // SAFETY: `at` points to 78 bytes, valid for a value of that size.
        unsafe {
            at.write(key);
            core::ptr::drop_in_place(at);
            assert!(core::ptr::read(at.cast::<[u8; 78]>())
                .iter()
                .all(|&byte| byte == 0));
        }
        assert_eq!(copy.to_base58(None).expect("base58"), text);
    }

    /// A private key held for a calculation is wiped where it was when the calculation
    /// lets it go: the scalar by the erasure of `secp256k1`, the chain code as zeros.
    #[test]
    fn a_key_held_for_a_calculation_is_wiped_when_it_is_let_go() {
        let key = HdKey::from_seed(&[0x42; 64]).expect("key");
        let held = xpriv(&key.raw).expect("the key as `bitcoin` holds it");
        let scalar = held.private_key.secret_bytes();
        let chain = held.chain_code;
        let mut erased = held.private_key;
        erased.non_secure_erase();
        assert_ne!(
            scalar,
            erased.secret_bytes(),
            "the scalar is not what an erased one is"
        );
        assert_ne!(
            chain,
            ChainCode::from([0u8; 32]),
            "the chain code is not zeros"
        );
        assert_eq!(core::mem::size_of::<SecretKey>(), 32);

        let mut slot = core::mem::MaybeUninit::new(held);
        let at = slot.as_mut_ptr();
        // SAFETY: the guard is at `at`, it is let go of once here, and its bytes are read
        // before the slot is.
        unsafe {
            let scalar_at = core::ptr::addr_of!((*at).0.private_key) as *const u8;
            let chain_at = core::ptr::addr_of!((*at).0.chain_code);
            core::ptr::drop_in_place(at);
            assert_eq!(
                core::slice::from_raw_parts(scalar_at, 32),
                &erased.secret_bytes()[..],
                "the scalar is left where it was"
            );
            assert_eq!(
                *chain_at,
                ChainCode::from([0u8; 32]),
                "the chain code is left where it was"
            );
        }
    }

    /// The text of a WIF key is the base58 of its bytes, with the flag of a compressed key
    /// or without it, and parses back to the key.
    #[test]
    fn the_text_of_a_wif_is_its_bytes_compressed_or_not() {
        let secret = SecretKey::from_slice(&[0x11; 32]).expect("a scalar");
        for (compressed, prefix, long) in [(true, 0x80, 34), (false, 0xef, 33)] {
            let wif = Wif {
                secret,
                compressed,
                prefix,
            };
            let text = wif.to_string();
            let bytes = Zeroizing::new(bitcoin::base58::decode_check(&text).expect("base58check"));
            assert_eq!(bytes.len(), long, "compressed: {compressed}");
            assert_eq!(bytes[0], prefix);
            assert_eq!(&bytes[1..33], &[0x11; 32]);
            assert_eq!(
                *bytes.last().expect("bytes"),
                if compressed { 0x01 } else { 0x11 }
            );
            assert_eq!(Wif::parse(&text).expect("the key again"), wif);
        }
    }
}
