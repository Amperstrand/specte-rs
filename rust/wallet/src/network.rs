//! No crate names the networks as the legacy device does (`main`, `test`, `signet`,
//! `regtest`) together with the version bytes and WIF prefixes it checks a key
//! against, so this module does; the address of a script comes from `bitcoin::Address`.

use alloc::vec::Vec;

use bitcoin::hashes::{hash160, Hash};
use bitcoin::key::PublicKey;
use bitcoin::{Address, PubkeyHash, Script, ScriptBuf, ScriptHash, WPubkeyHash, WScriptHash};

use crate::{error::Error, slip132};

/// Mainnet, testnet, signet and regtest, as the legacy device names them.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Network {
    /// Bitcoin mainnet.
    Main,
    /// Bitcoin testnet.
    Test,
    /// Bitcoin signet.
    Signet,
    /// Bitcoin regtest.
    Regtest,
}

impl Network {
    /// Every network, in the order the legacy lists them.
    pub const ALL: [Network; 4] = [
        Network::Main,
        Network::Test,
        Network::Signet,
        Network::Regtest,
    ];

    /// `main`, `test`, `signet` or `regtest`.
    pub fn from_name(name: &str) -> Option<Network> {
        match name {
            "main" => Some(Network::Main),
            "test" => Some(Network::Test),
            "signet" => Some(Network::Signet),
            "regtest" => Some(Network::Regtest),
            _ => None,
        }
    }

    /// The legacy name of the network.
    pub fn name(self) -> &'static str {
        match self {
            Network::Main => "main",
            Network::Test => "test",
            Network::Signet => "signet",
            Network::Regtest => "regtest",
        }
    }

    /// Whether the network is mainnet.
    pub fn is_main(self) -> bool {
        self == Network::Main
    }

    /// The same network as the `bitcoin` crate names it.
    pub fn bitcoin(self) -> bitcoin::Network {
        match self {
            Network::Main => bitcoin::Network::Bitcoin,
            Network::Test => bitcoin::Network::Testnet,
            Network::Signet => bitcoin::Network::Signet,
            Network::Regtest => bitcoin::Network::Regtest,
        }
    }

    /// BIP-44 coin type: 0 on mainnet, 1 everywhere else.
    pub fn bip32_coin_type(self) -> u32 {
        u32::from(!self.is_main())
    }

    /// First byte of a WIF private key on this network.
    pub fn wif_prefix(self) -> u8 {
        if self.is_main() {
            0x80
        } else {
            0xef
        }
    }

    /// Version bytes of an extended key name (`xpub`, `zprv`, ...), `None` for an unknown name.
    pub fn version(self, name: &str) -> Option<[u8; 4]> {
        slip132::version(self, name)
    }

    /// Every extended key version the network defines, private and public.
    pub fn all_versions(self) -> Vec<[u8; 4]> {
        slip132::NAMES
            .iter()
            .filter_map(|name| self.version(name))
            .collect()
    }

    /// Address of a scriptPubKey.
    pub fn address(self, script: &Script) -> Result<Address, Error> {
        Address::from_script(script, self.bitcoin()).map_err(|_| Error::ValueError)
    }
}

/// HASH160, as used for public key hashes and script hashes.
pub fn hash160(data: &[u8]) -> [u8; 20] {
    hash160::Hash::hash(data).to_byte_array()
}

/// P2PKH script of a compressed public key.
pub fn p2pkh(key: &PublicKey) -> ScriptBuf {
    ScriptBuf::new_p2pkh(&PubkeyHash::hash(&key.inner.serialize()))
}

/// P2WPKH script of a compressed public key.
pub fn p2wpkh(key: &PublicKey) -> ScriptBuf {
    ScriptBuf::new_p2wpkh(&WPubkeyHash::hash(&key.inner.serialize()))
}

/// P2SH script of the redeem script.
pub fn p2sh(script: &Script) -> ScriptBuf {
    ScriptBuf::new_p2sh(&ScriptHash::hash(script.as_bytes()))
}

/// P2WSH script of the witness script.
pub fn p2wsh(script: &Script) -> ScriptBuf {
    ScriptBuf::new_p2wsh(&WScriptHash::hash(script.as_bytes()))
}
