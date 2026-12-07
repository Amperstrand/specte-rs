//! No crate type holds an extended key of a version `bitcoin::bip32` cannot decode, and
//! that is every SLIP-132 name the device shows (only `x` and `t` decode), so `HdKey`
//! keeps the 78 raw bytes and leaves the cryptography to `bitcoin::bip32` and
//! `secp256k1`. WIF private keys are here for the same reason: the prefix is the
//! device's choice.

use alloc::string::String;
use alloc::vec;

use bitcoin::bip32::{ChainCode, ChildNumber, Fingerprint, Xpriv, Xpub};
use bitcoin::key::PublicKey;
use bitcoin::secp256k1::{Secp256k1, SecretKey};

use crate::{error::Error, network, path::HARDENED};

/// An extended key: 78 bytes starting with the version, exactly as it travels in base58.
/// The version is whatever the key came with: the crate does not need to know it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct HdKey {
    raw: [u8; 78],
}

fn four(bytes: &[u8]) -> [u8; 4] {
    [bytes[0], bytes[1], bytes[2], bytes[3]]
}

fn thirtytwo(bytes: &[u8]) -> [u8; 32] {
    bytes.try_into().expect("32 bytes")
}

fn xpriv(raw: &[u8; 78]) -> Result<Xpriv, Error> {
    Ok(Xpriv {
        network: bitcoin::NetworkKind::Main,
        depth: raw[4],
        parent_fingerprint: Fingerprint::from(four(&raw[5..9])),
        child_number: ChildNumber::from(u32::from_be_bytes(four(&raw[9..13]))),
        private_key: SecretKey::from_slice(&raw[46..78]).map_err(|_| Error::HDError)?,
        chain_code: ChainCode::from(thirtytwo(&raw[13..45])),
    })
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
    /// Master key of a BIP-39 seed, with mainnet `xprv` version.
    pub fn from_seed(seed: &[u8]) -> Result<HdKey, Error> {
        let master =
            Xpriv::new_master(bitcoin::NetworkKind::Main, seed).map_err(|_| Error::HDError)?;
        Ok(HdKey {
            raw: master.encode(),
        })
    }

    /// Decodes base58 text. A wrong checksum is a `ValueError`. An unknown version, a key
    /// that is not a valid curve point or scalar, or depth zero with a parent or an index
    /// is an `HDError`.
    pub fn parse(text: &str) -> Result<HdKey, Error> {
        let bytes = bitcoin::base58::decode_check(text).map_err(|_| Error::ValueError)?;
        if bytes.len() < 78 {
            return Err(Error::HDError);
        }
        let mut raw = [0u8; 78];
        raw.copy_from_slice(&bytes[..78]);
        let key = HdKey { raw };
        if key.depth() == 0 && key.parent_fingerprint() != [0, 0, 0, 0] {
            return Err(Error::HDError);
        }
        if key.is_private() {
            xpriv(&raw)?;
        } else {
            xpub(&raw)?;
        }
        let tag = bitcoin::base58::encode_check(&raw).as_bytes()[1..4].to_vec();
        if tag != if key.is_private() { b"prv" } else { b"pub" } {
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

    /// The secret scalar. `HDError` for a public key.
    pub fn secret_key(&self) -> Result<SecretKey, Error> {
        if !self.is_private() {
            return Err(Error::HDError);
        }
        SecretKey::from_slice(&self.raw[46..78]).map_err(|_| Error::HDError)
    }

    /// The public key.
    pub fn public_key(&self) -> Result<PublicKey, Error> {
        if self.is_private() {
            let public = xpriv(&self.raw)?
                .private_key
                .public_key(&Secp256k1::signing_only());
            Ok(PublicKey::new(public))
        } else {
            Ok(PublicKey::new(xpub(&self.raw)?.public_key))
        }
    }

    /// First four bytes of HASH160 of the public key.
    pub fn my_fingerprint(&self) -> Result<[u8; 4], Error> {
        Ok(four(&network::hash160(
            &self.public_key()?.inner.serialize(),
        )))
    }

    /// Child key. An index of 2^31 or more is a hardened step, as the legacy reads it;
    /// a hardened child of a public key is an `HDError`. The child keeps the version of
    /// the parent.
    pub fn child(&self, index: u32) -> Result<HdKey, Error> {
        let raw = if self.is_private() {
            let number = if index >= HARDENED {
                ChildNumber::from_hardened_idx(index - HARDENED).map_err(|_| Error::HDError)?
            } else {
                ChildNumber::Normal { index }
            };
            xpriv(&self.raw)?
                .derive_priv(&Secp256k1::signing_only(), &[number])
                .map_err(|_| Error::HDError)?
                .encode()
        } else {
            if index >= HARDENED {
                return Err(Error::HDError);
            }
            xpub(&self.raw)?
                .ckd_pub(
                    &Secp256k1::verification_only(),
                    ChildNumber::Normal { index },
                )
                .map_err(|_| Error::HDError)?
                .encode()
        };
        Ok(HdKey { raw }.with_version(self.version()))
    }

    /// Derives a path, child by child.
    pub fn derive(&self, path: &[u32]) -> Result<HdKey, Error> {
        let mut key = *self;
        for &index in path {
            key = key.child(index)?;
        }
        Ok(key)
    }

    /// The public key with the same derivation. `HDError` for a key that is already public
    /// or has a version without a public counterpart.
    pub fn to_public(&self) -> Result<HdKey, Error> {
        let version = crate::slip132::pub_version_for_priv(self.version()).ok_or(Error::HDError)?;
        let parent = xpriv(&self.raw)?;
        let public = Xpub {
            network: parent.network,
            depth: parent.depth,
            parent_fingerprint: parent.parent_fingerprint,
            child_number: parent.child_number,
            public_key: parent.private_key.public_key(&Secp256k1::signing_only()),
            chain_code: parent.chain_code,
        };
        Ok(HdKey {
            raw: public.encode(),
        }
        .with_version(version))
    }
}

/// A WIF private key.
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
        let bytes = bitcoin::base58::decode_check(text).map_err(|_| Error::ValueError)?;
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
        PublicKey::new(self.secret.public_key(&Secp256k1::signing_only()))
    }
}

/// WIF text.
impl core::fmt::Display for Wif {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        let mut bytes = vec![self.prefix];
        bytes.extend_from_slice(&self.secret.secret_bytes());
        if self.compressed {
            bytes.push(0x01);
        }
        f.write_str(&bitcoin::base58::encode_check(&bytes))
    }
}
