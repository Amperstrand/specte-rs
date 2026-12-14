//! The wallet of the device behind the model's [`Crypto`] seam, on `specte-wallet`: what
//! the recorded answers of the spec stand in for, done for real.
//!
//! One key: the root of a BIP-39 mnemonic, loaded from words that were typed, recovered
//! or imported, or made from an [`Entropy`] source. While it is loaded the device holds
//! the words (the export shows them) and the master blinding key of SLIP-77; `unload`
//! wipes the key, and `lock` refuses everything for it until `unlock`, the wipe or another
//! key. With the key
//! comes the wallet the legacy makes on its first start,
//! `Default`: `wpkh` at `m/84h/<coin>/0h`. A wallet the host adds is a name and a
//! descriptor, and everything lives in memory for the session: nothing is stored.
//!
//! What this build refuses rather than fakes: a key from storage (`load_kept`), a wallet
//! made on the device, `set_mnemonic`, Liquid (`addasset`, `dumpassets`) and taproot.
//! The backup of the legacy (`bip39:` and the words) is the model's: it loads the words
//! with [`Crypto::load_mnemonic`] when the user confirms them.
//!
//! The lines of error are those of the legacy's USB host: `error: ` and the message of
//! its exception, nothing else (the class of the exception is the title of the alert the
//! device shows when its own menu fails, never a word on the wire).

#![cfg_attr(not(feature = "std"), no_std)]
extern crate alloc;

mod base64;
mod message;
/// What the wallet leaves in the memory it used: tests alone (`INV.no-byte-left`).
#[cfg(all(test, feature = "std"))]
mod no_byte_left;
mod sign;

use alloc::boxed::Box;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;

use bip39::{Language, Mnemonic};
use bitcoin::hex::error::HexToBytesError;
use bitcoin::hex::{Case, DisplayHex, FromHex};
use bitcoin::secp256k1::{All, Secp256k1, Signing};
use bitcoin::ScriptBuf;
use specte_model::{Bip85, Crypto, Review, Saved, SeedQr, ShownAddress, ShownMessage, ShownXpub, Sighash, ANOTHER_TRANSACTION};
use specte_wallet::descriptor::{self, Descriptor};
use specte_wallet::network::{p2pkh, p2sh, p2wpkh};
use specte_wallet::path::{self, HARDENED};
use specte_wallet::{bip85, mnemonic, xpub, HdKey};
use zeroize::Zeroizing;

/// The network a wallet is on, as the wallet crate names them.
pub use specte_wallet::network::Network;

/// The PSBT a request of the host carries, as the legacy reads the request before it looks
/// at the PSBT: the forms it takes, and the lines it answers when it reads none. What
/// [`Crypto::review`] reads first.
pub use sign::psbt_bytes;

/// The line of a refusal, as the legacy's USB host answers an exception of the device
/// (`error: %s` with what the exception says).
pub fn refused(what: impl AsRef<str>) -> String {
    format!("error: {}", what.as_ref())
}

/// A request as the legacy's host strips its bytes before it reads them
/// (`bytes.strip()` of Python): the whitespace of ASCII, a vertical tab and a form feed
/// included.
pub(crate) fn stripped(request: &str) -> &str {
    request.trim_matches(|c: char| matches!(c, ' ' | '\t' | '\n' | '\r' | '\x0b' | '\x0c'))
}

/// Hex digits as the legacy reads them (`binascii.unhexlify` of MicroPython): the two
/// lines are what its simulator answers for text that is not hex, where the device
/// answers `Unknown error` alone. An odd count of digits is said before a character that
/// is no digit, as the legacy says it.
fn unhex(text: &str) -> Result<Vec<u8>, String> {
    Vec::<u8>::from_hex(text).map_err(|why| {
        refused(match why {
            HexToBytesError::OddLengthString(_) => "Unknown error odd-length string",
            HexToBytesError::InvalidChar(_) => "Unknown error non-hex digit found",
        })
    })
}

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

/// The key of the device while it is loaded.
pub struct Loaded {
    /// The root key: BIP-32 master key of the seed.
    root: HdKey,
    /// First four bytes of HASH160 of the root public key.
    fingerprint: [u8; 4],
    /// The words, for the export of the key.
    words: Zeroizing<String>,
    /// The master blinding key of SLIP-77, for Liquid wallets.
    blinding: Zeroizing<[u8; 32]>,
}

impl Loaded {
    /// The key of a mnemonic, with an empty passphrase as the legacy loads it.
    pub fn load(words: &str) -> Result<Self, String> {
        Loaded::load_with(&Secp256k1::signing_only(), words, "")
    }

    /// The key of a mnemonic and a passphrase, with a context of the caller: the
    /// passphrase salts the seed, so another one is another key. The passphrase itself is
    /// not kept, only the words are.
    pub fn load_with<C: Signing>(
        secp: &Secp256k1<C>,
        words: &str,
        passphrase: &str,
    ) -> Result<Self, String> {
        let seed = Zeroizing::new(
            mnemonic::to_seed(words, passphrase).map_err(|_| refused("Invalid mnemonic"))?,
        );
        let root = HdKey::from_seed(&seed[..]).map_err(|_| refused("Invalid mnemonic"))?;
        let fingerprint = root
            .my_fingerprint_with(secp)
            .map_err(|_| refused("Invalid mnemonic"))?;
        Ok(Loaded {
            root,
            fingerprint,
            words: Zeroizing::new(words.to_string()),
            blinding: message::master_blinding_key(&seed[..]),
        })
    }

    /// The fingerprint of the key, as the host reads it: eight lowercase hex characters.
    pub fn fingerprint_text(&self) -> String {
        self.fingerprint.to_hex_string(Case::Lower)
    }

    /// The fingerprint of the key.
    pub fn fingerprint(&self) -> [u8; 4] {
        self.fingerprint
    }

    /// The key at a derivation path. Open for what reads the key of the device on a host
    /// (the loopback, the recorded answers); the device's own flow does not derive outside
    /// a wallet's descriptor.
    pub fn derive(&self, derivation: &[u32]) -> Result<HdKey, specte_wallet::Error> {
        self.root.derive(derivation)
    }

    /// The key at a derivation path, with a context of the caller.
    pub fn derive_with<C: Signing>(
        &self,
        secp: &Secp256k1<C>,
        derivation: &[u32],
    ) -> Result<HdKey, specte_wallet::Error> {
        self.root.derive_private_with(derivation, secp)
    }

    /// The master blinding key of SLIP-77, a copy of its own: wiping it is the caller's
    /// work ([`Zeroizing`]).
    pub fn blinding(&self) -> Zeroizing<[u8; 32]> {
        Zeroizing::new(*self.blinding)
    }

    /// The words of the key, to derive it again with a passphrase. A copy of its own:
    /// wiping it is the caller's work ([`Zeroizing`]).
    pub fn words(&self) -> Zeroizing<String> {
        Zeroizing::new(self.words.to_string())
    }
}

/// A wallet of the device: a name and the descriptor its addresses derive from.
struct Wallet {
    /// What the device lists and the screens show.
    name: String,
    /// The form of the wallet, as it was read.
    descriptor: Descriptor,
    /// Whether one of its keys is the device's, so that the device can sign for it
    /// (what the legacy calls a wallet that is not watch-only).
    signable: bool,
    /// What an output of the wallet is held against, for each of its branches: the gap
    /// limit when the wallet comes, and the last index the wallet used and the gap limit
    /// over it once it signed (`Wallet.gaps` of the legacy, src/apps/wallets/wallet.py:38).
    /// Kept for the session alone: nothing is stored.
    gaps: Vec<u32>,
}

/// The wallet of the device: one key, the wallets made from it or added by the host, on
/// the network the device is on.
pub struct RealCrypto {
    /// The network the device is on: the version of its keys and of its addresses.
    network: Network,
    /// The secp256k1 context of the wallet, made once and shared by every derivation,
    /// check, descriptor parse and signature of the session.
    secp: Secp256k1<All>,
    /// The key, while one is loaded, in a block of its own. `unload` lets that block go,
    /// and the key wipes itself where it was before the block is let go of. A key in place
    /// would answer as well; it would not wipe as well: `None` assigned over it writes the
    /// bytes of a temporary of the stack where the key was.
    key: Option<Box<Loaded>>,
    /// The wallets of the session, in the order the device lists them.
    wallets: Vec<Wallet>,
    /// The transaction read for the signature and not signed or closed yet.
    pending: Option<sign::Pending>,
    /// Where a new key and `getrandom` come from, when the device has a source.
    entropy: Option<Box<dyn Entropy + Send>>,
    /// Whether the user locked the device and the PIN was not entered again: the key
    /// stays loaded, as in the keystore of the legacy (its lock is a flag too), and
    /// nothing is answered for it meanwhile.
    locked: bool,
}

impl RealCrypto {
    /// The wallet on a network, without a source of entropy: a new key is refused until
    /// one is given with [`Self::with_entropy`].
    pub fn new(network: Network) -> Self {
        RealCrypto {
            network,
            secp: Secp256k1::new(),
            key: None,
            wallets: Vec::new(),
            pending: None,
            entropy: None,
            locked: false,
        }
    }

    /// The same, with the source a new key and `getrandom` are made from.
    pub fn with_entropy(network: Network, entropy: Box<dyn Entropy + Send>) -> Self {
        RealCrypto {
            entropy: Some(entropy),
            ..Self::new(network)
        }
    }

    /// The network the device is on.
    pub fn network(&self) -> Network {
        self.network
    }

    /// Whether a key is loaded.
    pub fn has_key(&self) -> bool {
        self.key.is_some()
    }

    /// Whether the user locked the device and the PIN was not entered again.
    pub fn is_locked(&self) -> bool {
        self.locked
    }

    /// The digest of the transaction the wallet holds for the signature, as the review of
    /// it gave it ([`Review::digest`]): `None` where it holds none (nothing was read, a
    /// lock, a cancellation). A caller that shows no confirmation of its own, the tests of
    /// the wallet, names what it read with this.
    pub fn held(&self) -> Option<[u8; 32]> {
        self.pending.as_ref().map(sign::Pending::digest)
    }

    /// The names of the wallets, in the order the device lists them.
    pub fn wallets(&self) -> Vec<String> {
        self.wallets
            .iter()
            .map(|wallet| wallet.name.clone())
            .collect()
    }

    /// The key loaded, as [`Crypto::load_mnemonic`] loads it.
    pub fn load_words(&mut self, words: &str) -> Result<(), String> {
        let key = Loaded::load_with(&self.secp, words, "")?;
        let wallet = default_wallet(&self.secp, &key, self.network)?;
        self.wallets = vec![wallet];
        self.key = Some(Box::new(key));
        self.pending = None;
        self.locked = false;
        Ok(())
    }

    /// The key of the device derived again from its words with `passphrase`, as the legacy
    /// does for a passphrase entered in its settings (`set_mnemonic(password=pwd)` and
    /// `init_apps`, src/specter.py:419-424). The wallets of the legacy live under the
    /// fingerprint of the key (`WalletManager.init`, src/apps/wallets/manager.py:83-99), so
    /// they stay where the passphrase gives the key that is loaded, and are the default one
    /// (`create_default_wallet`, :753-766) where it gives another key. The legacy finds the
    /// wallets of a key again when the user comes back to it; nothing is kept here of a key
    /// that was left. The passphrase is not kept, and the words are all the device keeps: after
    /// a start the legacy has a key again when the user loads the words from its card
    /// (`load_mnemonic`, then `init_apps`, src/specter.py:279-284), and here no key survives a
    /// start. Nothing is loaded, or the user locked the device: the refusal of [`Self::key`].
    /// Says whether the key is another one than it was.
    pub fn with_passphrase(&mut self, passphrase: &str) -> Result<bool, String> {
        let words = self.key()?.words();
        let key = Loaded::load_with(&self.secp, &words, passphrase)?;
        let before = self.key.as_deref().map(Loaded::fingerprint);
        let another = before != Some(key.fingerprint());
        if another {
            self.wallets = vec![default_wallet(&self.secp, &key, self.network)?];
        }
        self.key = Some(Box::new(key));
        // what was read for the signature was read against the key as it was
        self.pending = None;
        Ok(another)
    }

    /// The loaded key, or the refusal of the legacy for a device without a key or that
    /// the user locked.
    pub fn key(&self) -> Result<&Loaded, String> {
        match self.key.as_deref() {
            Some(key) if !self.locked => Ok(key),
            _ => Err(refused("Device is locked")),
        }
    }

    /// The refusal of the legacy for a request to a locked device (`Device is locked`,
    /// the line of its xpubs app): the host of the legacy is disabled meanwhile, and
    /// answers nothing at all.
    fn unlocked(&self) -> Result<(), String> {
        if self.locked {
            Err(refused("Device is locked"))
        } else {
            Ok(())
        }
    }

    /// The network a request names, and the device's own when it names none.
    fn network_of(&self, name: &str) -> Network {
        Network::from_name(name).unwrap_or(self.network)
    }

    /// A command of the host answered for a device that is not locked ([`Self::key`]
    /// refuses for one without a key).
    fn answered(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        match command {
            "fingerprint" => Ok(self.key()?.fingerprint_text()),
            "xpub" => self.xpub(args, self.network_of(network)),
            "getrandom" => self.random(args),
            // the names as the legacy writes them: `json.dumps` of Python
            "listwallets" => Ok(format!(
                "[{}]",
                self.wallets()
                    .iter()
                    .map(|name| specte_model::json_string(name))
                    .collect::<Vec<_>>()
                    .join(", ")
            )),
            // the requests with a screen the model opens itself, and those of another build
            "signmessage" | "slip77" | "showaddr" | "verify_address" => {
                Err(refused("the device asks before it answers this"))
            }
            "set_mnemonic" | "addasset" | "dumpassets" => Err(refused("not in this build")),
            // no app knows the request: the legacy says so, and shows the request
            _ => Err(refused(format!(
                "Can't find matching app for this request:\n\n {}",
                // the legacy prints what is left of the request after it tried to read it
                // as a mnemonic; the request is printed from its first byte here
                specte_model::python_bytes(&if args.is_empty() {
                    String::from(command)
                } else {
                    format!("{command} {args}")
                })
            ))),
        }
    }

    /// The account key at a path, as the legacy `xpub` command answers it: the public
    /// extended key, with the version of the network. The device says first whether it
    /// is locked, as the legacy does, then reads the path.
    fn xpub(&self, args: &str, network: Network) -> Result<String, String> {
        self.key()?;
        let path = stripped(args);
        let derivation =
            path::parse(path).map_err(|_| refused(format!("Invalid path: \"{path}\"")))?;
        self.key()?
            .root
            .derive_private_with(&derivation, &self.secp)
            .and_then(|key| key.to_public_with(&self.secp))
            .and_then(|key| key.with_version(version(network)).to_base58(None))
            // the derivation of a path that parses does not fail; if it does the legacy
            // answers with the line it has for an exception it does not know
            .map_err(|_| refused("Unknown error"))
    }

    /// The address screen of one of the wallets, as the legacy `WalletScreen` shows it:
    /// the address at `index` of `branch`, and the line it says of the wallet. Refused
    /// as `Wallet.get_descriptor` refuses (src/apps/wallets/wallet.py): a branch the
    /// wallet has not, by the count of its branches, then an index of the hardened range.
    fn address_screen(
        &self,
        wallet: &Wallet,
        index: u32,
        branch: u32,
        network: Network,
    ) -> Result<ShownAddress, String> {
        let branches = wallet.descriptor.num_branches();
        if branch as usize >= branches {
            return Err(refused(format!(
                "Invalid branch index {branch} - can be between 0 and {branches}"
            )));
        }
        if index >= HARDENED {
            return Err(refused(format!("Invalid index {index}")));
        }
        let address = wallet
            .descriptor
            .address_with(&self.secp, index, branch)
            .and_then(|derived| derived.address(network))
            // in range, as `address_with` checks the same two: a derivation that fails
            // past them answers with the class the wallet crate gives it
            .map_err(|other| refused(other.to_string()))?;
        Ok(ShownAddress {
            wallet: wallet.name.clone(),
            index,
            branch,
            address: address.to_string(),
            policy: wallet.descriptor.policy(),
        })
    }

    /// The wallet that owns `address`, as the legacy `find_wallet_from_address` finds it
    /// from the path the address was derived by: the first eight hex characters of the
    /// path are the fingerprint of the key it was derived from when the path does not
    /// start with `m`; the device's own fingerprint otherwise.
    fn owner_of(
        &self,
        address: &str,
        path: &str,
        network: Network,
    ) -> Result<ShownAddress, String> {
        // a fingerprint that is not four bytes names no key of any wallet
        let (fingerprint, derivation) = if path.starts_with('m') {
            (
                Some(self.key()?.fingerprint()),
                path::parse(path).map_err(|_| refused("Unknown error"))?,
            )
        } else {
            let fingerprint = unhex(path.get(..8).unwrap_or(path))?.try_into().ok();
            let derivation = path::parse(&format!("m{}", path.get(8..).unwrap_or("")))
                .map_err(|_| refused("Unknown error"))?;
            (fingerprint, derivation)
        };
        for wallet in &self.wallets {
            let placed = fingerprint.and_then(|fingerprint| {
                wallet
                    .descriptor
                    .check_derivation_with(&self.secp, fingerprint, &derivation)
            });
            if let Some((index, branch)) = placed {
                let shown = self.address_screen(wallet, index, branch, network)?;
                if shown.address == address {
                    return Ok(shown);
                }
            }
        }
        Err(refused(format!(
            "Can't find wallet owning address {address}"
        )))
    }

    /// The legacy `showaddr`: `<script type> <path>[,<path>...] [<redeem script>]`. The
    /// address comes from the key of the device at the path, or from the script the host
    /// sends; then the wallet that owns it is looked for from the first of the paths
    /// (`find_wallet_from_address`), and nothing is shown without one.
    fn derived_address(&self, args: &str, network: Network) -> Result<ShownAddress, String> {
        let parts: Vec<&str> = args.split(' ').collect();
        let (script_type, path, redeem) = match parts.as_slice() {
            [script_type, path] => (*script_type, *path, None),
            [script_type, path, redeem] => (*script_type, *path, Some(*redeem)),
            _ => return Err(refused("Too many arguments")),
        };
        let unsupported = || refused(format!("Unsupported script type: b'{script_type}'"));
        let script = match redeem {
            Some(hex) => {
                let redeem = ScriptBuf::from_bytes(unhex(hex)?);
                match script_type {
                    "wsh" => ScriptBuf::new_p2wsh(&redeem.wscript_hash()),
                    "sh-wsh" => p2sh(&ScriptBuf::new_p2wsh(&redeem.wscript_hash())),
                    "sh" => p2sh(&redeem),
                    _ => return Err(unsupported()),
                }
            }
            None => {
                if path.split(',').count() != 1 {
                    return Err(refused("Invalid number of paths, expected 1"));
                }
                // a path behind a fingerprint loses the eight characters of it
                let derivation = if path.starts_with("m/") {
                    path::parse(path)
                } else {
                    path::parse(&format!("m{}", path.get(8..).unwrap_or("")))
                }
                .map_err(|_| refused("Unknown error"))?;
                let public = self
                    .key()?
                    .root
                    .derive_private_with(&derivation, &self.secp)
                    .and_then(|key| key.public_key_with(&self.secp))
                    .map_err(|_| refused("Unknown error"))?;
                match script_type {
                    "wpkh" => p2wpkh(&public),
                    "sh-wpkh" => p2sh(&p2wpkh(&public)),
                    "pkh" => p2pkh(&public),
                    _ => return Err(unsupported()),
                }
            }
        };
        let address = network
            .address(&script)
            .map_err(|_| refused("Unknown error"))?
            .to_string();
        self.owner_of(&address, path.split(',').next().unwrap_or(path), network)
    }

    /// The legacy `VERIFY_ADDRESS`: the wallet that owns the address at the index the
    /// request names, on its receiving branch. The index reaches the first wallet as it
    /// is (`find_wallet_from_address` asks it for the address before any is compared):
    /// one that is negative or of the hardened range or more is refused with its
    /// number, however large, and with no wallet on the device no owner is found.
    fn verified_address(&self, request: &str, network: Network) -> Result<ShownAddress, String> {
        let (address, index) = specte_model::read_verify_address(request)?;
        let index =
            index.ok_or_else(|| refused(format!("Can't find wallet owning address {address}")))?;
        for wallet in &self.wallets {
            let number = index
                .parse::<i64>()
                .ok()
                .filter(|number| (0..i64::from(HARDENED)).contains(number));
            let Some(number) = number else {
                return Err(refused(format!("Invalid index {index}")));
            };
            let shown = self.address_screen(wallet, number as u32, 0, network)?;
            if shown.address == address {
                return Ok(shown);
            }
        }
        Err(refused(format!(
            "Can't find wallet owning address {address}"
        )))
    }

    /// The bytes of entropy the legacy `getrandom` command answers: the count asked for,
    /// 32 where there is none to read, at most 1000, in lowercase hex.
    fn random(&self, args: &str) -> Result<String, String> {
        let text = args.trim();
        let count = match text.parse::<i128>() {
            Ok(count) => count,
            // what does not read as a count asks for the default, except for a number too
            // long to be one, which is past a limit either way
            Err(_) => {
                let digits = text.strip_prefix('-').unwrap_or(text);
                if digits.is_empty() || !digits.bytes().all(|byte| byte.is_ascii_digit()) {
                    32
                } else if text.starts_with('-') {
                    return Err(refused(format!("Seriously? {text} bytes? No...")));
                } else {
                    return Err(refused("Sorry, 1k bytes max."));
                }
            }
        };
        if count < 0 {
            return Err(refused(format!("Seriously? {count} bytes? No...")));
        }
        if count > 1000 {
            return Err(refused("Sorry, 1k bytes max."));
        }
        let mut bytes = Zeroizing::new(vec![0u8; count as usize]);
        if !self
            .entropy
            .as_ref()
            .is_some_and(|source| source.fill(&mut bytes))
        {
            return Err(refused("Device has no source of entropy"));
        }
        Ok(bytes.to_hex_string(Case::Lower))
    }

    /// The descriptor of a wallet the host sends, as the legacy `parse_wallet` and
    /// `check_network` read it: it parses, it is not one the device already has, and its
    /// keys are on the network of the device.
    fn checked(&self, descriptor: &str) -> Result<Descriptor, String> {
        let descriptor = Descriptor::parse_wallet_with(&self.secp, descriptor)
            // the legacy adds the text of embit's error; the wallet crate has only the class
            .map_err(|_| refused("Can't parse descriptor"))?;
        if self
            .wallets
            .iter()
            .any(|wallet| wallet.descriptor.to_string() == descriptor.to_string())
        {
            return Err(refused("Wallet with this descriptor already exists"));
        }
        if !descriptor.check_network(self.network) {
            return Err(refused(format!(
                "Some keys don't belong to the {} network!",
                shown_network(self.network)
            )));
        }
        Ok(descriptor)
    }

    /// Whether one of the keys of the descriptor is the device's (`Keystore.owns` of the
    /// legacy): a key without an origin has to be the root key itself, one with the
    /// fingerprint of the device has to be what the device derives at the origin's path.
    fn owns(&self, descriptor: &Descriptor) -> Result<bool, String> {
        let key = self.key()?;
        for text in descriptor.keys() {
            // the optional `[fingerprint/path]`, then the key, then its derivation
            let (origin, rest) = match text.strip_prefix('[') {
                Some(rest) => match rest.find(']') {
                    Some(end) => (Some(path::parse_origin(&rest[..end])), &rest[end + 1..]),
                    None => continue,
                },
                None => (None, text.as_str()),
            };
            let extended = rest.split('/').next().unwrap_or(rest);
            let Ok(theirs) = HdKey::parse(extended) else {
                // a bare public key or a WIF key: never a key of the device
                continue;
            };
            let mine = match origin {
                Some(Ok(origin)) if origin.fingerprint == key.fingerprint => {
                    key.root.derive_private_with(&origin.derivation, &self.secp)
                }
                Some(_) => continue,
                None => Ok(key.root.clone()),
            };
            let Ok(mine) = mine
                .and_then(|mine| mine.to_public_with(&self.secp))
                .and_then(|mine| mine.with_version(theirs.version()).to_base58(None))
            else {
                continue;
            };
            if mine == extended {
                return Ok(true);
            }
        }
        Ok(false)
    }
}

/// The version bytes of an extended key of a kind on a network. Every network has the
/// kinds the device reads; `main` stands in where one would not.
fn version(network: Network) -> [u8; 4] {
    network.version("xpub").unwrap_or([0x04, 0x88, 0xb2, 0x1e])
}

/// The name of a network as the legacy writes it in a sentence: the names embit gives
/// its networks.
fn shown_network(network: Network) -> String {
    match network {
        Network::Main => String::from("Mainnet"),
        Network::Test => String::from("Testnet"),
        Network::Signet => String::from("Signet"),
        Network::Regtest => String::from("Regtest"),
    }
}

/// The gaps a wallet of the legacy starts with (`Wallet.__init__`,
/// src/apps/wallets/wallet.py:38): the gap limit over every branch of its descriptor.
fn gaps_of(descriptor: &Descriptor) -> Vec<u32> {
    vec![sign::GAP_LIMIT; descriptor.num_branches()]
}

/// The wallet the legacy makes with a new key (`create_default_wallet`): `wpkh` at
/// `m/84h/<coin>/0h`, with the account key in the version of the network.
fn default_wallet(secp: &Secp256k1<All>, key: &Loaded, network: Network) -> Result<Wallet, String> {
    let derivation = [
        84 + HARDENED,
        network.bip32_coin_type() + HARDENED,
        HARDENED,
    ];
    let xpub = key
        .root
        .derive_private_with(&derivation, secp)
        .and_then(|key| key.to_public_with(secp))
        .and_then(|key| {
            key.with_version(
                network
                    .version("xpub")
                    .ok_or(specte_wallet::Error::WalletError)?,
            )
            .to_base58(None)
        })
        .map_err(|_| refused("Unknown error"))?;
    let text = format!(
        "wpkh([{}]{}/{{0,1}}/*)",
        path::with_fingerprint(key.fingerprint, &derivation),
        xpub
    );
    // the descriptor of the default wallet parses: its text is made here
    let descriptor =
        Descriptor::parse_wallet_with(secp, &text).map_err(|_| refused("Unknown error"))?;
    let gaps = gaps_of(&descriptor);
    Ok(Wallet {
        name: String::from("Default"),
        descriptor,
        signable: true,
        gaps,
    })
}

impl Crypto for RealCrypto {
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        // the device says first whether it is locked, as the legacy's host is silent
        // meanwhile: nothing is answered, not the wallets, not the requests no app knows
        self.unlocked()?;
        self.answered(command, args, network)
    }

    fn sign_message(&self, request: &str, _network: &str) -> Result<String, String> {
        message::sign_message(&self.secp, self.key()?, request)
    }

    fn show_message(&self, request: &str, _network: &str) -> Result<ShownMessage, String> {
        self.unlocked()?;
        message::show(self.key.as_deref(), request)
    }

    fn wallet_address(
        &self,
        wallet: &str,
        index: u32,
        branch: u32,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.unlocked()?;
        let wallet = self
            .wallets
            .iter()
            .find(|known| known.name == wallet)
            .ok_or_else(|| refused("Wallet not found"))?;
        self.address_screen(wallet, index, branch, self.network_of(network))
            .map(Some)
    }

    fn show_address(
        &self,
        command: &str,
        args: &str,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.unlocked()?;
        let network = self.network_of(network);
        match command {
            "showaddr" => self.derived_address(args, network),
            "verify_address" => self.verified_address(args, network),
            _ => Err(refused("not in this build")),
        }
        .map(Some)
    }

    fn slip77(&self) -> Result<String, String> {
        message::blinding_wif(self.key()?, self.network)
    }

    fn check_wallet(&self, _name: &str, descriptor: &str) -> Result<bool, String> {
        self.unlocked()?;
        let parsed = self.checked(descriptor)?;
        self.owns(&parsed)
    }

    fn wallet_policy(&self, descriptor: &str) -> Result<Option<String>, String> {
        // the wallet the host was asked about says its own line, as the screen of one of
        // its addresses does (`address_screen`)
        self.unlocked()?;
        Ok(Some(self.checked(descriptor)?.policy()))
    }

    fn device_wallet_descriptor(
        &self,
        wallet_type: &str,
        derivation: &str,
        network: &str,
    ) -> Result<Option<String>, String> {
        self.unlocked()?;
        let key = self.key()?;
        let network = self.network_of(network);
        let shown = specte_wallet::xpub::export_with(
            &self.secp,
            &key.root,
            derivation,
            network,
            key.fingerprint,
        )
        .map_err(|_| refused("Unknown error"))?;
        let key_expr = format!("{}{}/{{0,1}}/*", shown.prefix, shown.canonical);
        let descriptor = match wallet_type {
            "Native Segwit" => format!("wpkh({key_expr})"),
            "Nested Segwit" => format!("sh(wpkh({key_expr}))"),
            "Legacy" => format!("pkh({key_expr})"),
            "Taproot" => format!("tr({key_expr})"),
            _ => return Ok(None),
        };
        Ok(Some(descriptor))
    }

    fn add_wallet(&mut self, name: &str, descriptor: &str) -> Result<(), String> {
        self.unlocked()?;
        if descriptor.is_empty() {
            return Err(refused(
                "A wallet made on the device is not in this build: add it from the host",
            ));
        }
        let parsed = self.checked(descriptor)?;
        let signable = self.owns(&parsed)?;
        let name = name.trim();
        let name = if name.is_empty() { "Imported" } else { name };
        let gaps = gaps_of(&parsed);
        self.wallets.push(Wallet {
            name: String::from(name),
            descriptor: parsed,
            signable,
            gaps,
        });
        // what was read for the signature was read against the wallets as they were
        self.pending = None;
        Ok(())
    }

    fn rename_wallet(&mut self, from: &str, to: &str) {
        if self.locked {
            return;
        }
        let to = to.trim();
        if to.is_empty() {
            return;
        }
        if let Some(wallet) = self.wallets.iter_mut().find(|wallet| wallet.name == from) {
            wallet.name = String::from(to);
            self.pending = None;
        }
    }

    fn remove_wallet(&mut self, name: &str) {
        if self.locked {
            return;
        }
        let before = self.wallets.len();
        self.wallets.retain(|wallet| wallet.name != name);
        if self.wallets.len() != before {
            self.pending = None;
        }
    }

    fn generate(&mut self, words: usize) -> Result<String, String> {
        // 32 bits of entropy for every three words, and only the counts of BIP-39
        if !words.is_multiple_of(3) || !(12..=24).contains(&words) {
            return Err(refused("Invalid mnemonic length"));
        }
        let mut entropy = Zeroizing::new(vec![0u8; words * 4 / 3]);
        if !self
            .entropy
            .as_ref()
            .is_some_and(|source| source.fill(&mut entropy))
        {
            return Err(refused("Device has no source of entropy"));
        }
        let mnemonic = Mnemonic::from_entropy_in(Language::English, &entropy)
            .map_err(|e| refused(e.to_string()))?;
        Ok(mnemonic.to_string())
    }

    fn phrase(&self) -> Result<String, String> {
        Ok(self.key()?.words.to_string())
    }

    fn load_mnemonic(&mut self, words: &str) -> Result<(), String> {
        self.load_words(words)
    }

    fn set_passphrase(&mut self, passphrase: &str) -> Result<bool, String> {
        self.with_passphrase(passphrase)
    }

    fn mnemonic_is_valid(&self, words: &str) -> bool {
        specte_wallet::mnemonic::is_valid(words)
    }

    fn load_kept(&mut self, _from: &str) -> Result<(), String> {
        Err(refused(
            "No storage on this device: load the key from words",
        ))
    }

    fn unload(&mut self) {
        self.key = None;
        self.wallets.clear();
        self.pending = None;
        self.locked = false;
    }

    fn lock(&mut self) {
        self.locked = true;
        // a transaction read for the signature and not signed is not signed after the PIN
        self.pending = None;
    }

    fn unlock(&mut self) {
        self.locked = false;
    }

    fn is_locked(&self) -> bool {
        RealCrypto::is_locked(self)
    }

    fn review(&mut self, psbt: &str, network: &str) -> Result<Review, String> {
        self.unlocked()?;
        // a transaction read before is not the one read now
        self.pending = None;
        let key = self.key()?;
        let (mut review, pending) = sign::review(
            &self.secp,
            &self.wallets,
            key,
            self.network_of(network),
            psbt,
        )?;
        // the confirmation of the user names the transaction by this
        review.digest = pending.digest();
        self.pending = Some(pending);
        Ok(review)
    }

    fn sign(&mut self, sighash: Sighash, confirmed: [u8; 32]) -> Result<String, String> {
        self.unlocked()?;
        let Some(pending) = self.pending.as_ref() else {
            return Err(refused("Nothing to sign"));
        };
        // the signature is for the transaction the user confirmed and for no other: what
        // is read is signed where the confirmation names it, and the reading stays for it
        if pending.digest() != confirmed {
            return Err(refused(ANOTHER_TRANSACTION));
        }
        let pending = self.pending.take().expect("read above");
        // the user confirmed: the gaps of the wallets that spend here move over what they
        // placed, before anything is signed, as in the legacy (`sign_psbtview`): they move
        // when no signature is added all the same
        pending.moves_gaps(&mut self.wallets);
        sign::sign(&self.secp, self.key()?, pending, sighash)
    }

    fn seed_qr(&self, form: SeedQr) -> Result<Option<(String, Vec<u8>)>, String> {
        self.unlocked()?;
        let words = self.key()?.words();
        let shown = specte_wallet::mnemonic::seed_qr(&words, seed_form(form)).map_err(|_| refused("Invalid mnemonic"))?;
        Ok(Some(shown))
    }

    fn bip85(&self, what: Bip85, index: u32) -> Result<Option<String>, String> {
        self.unlocked()?;
        let root = &self.key()?.root;
        // what the app refuses it refuses before a screen (a count of words or of bytes the
        // BIP has no form for, an index from 2^31 on): the screens of the model keep those
        // out, so anything left is an exception the legacy does not name
        let shown = match what {
            Bip85::Mnemonic(words) => bip85::derive_mnemonic_with(&self.secp, root, words, index),
            Bip85::Wif => bip85::derive_wif_with(&self.secp, root, index),
            Bip85::Xprv => bip85::derive_xprv_with(&self.secp, root, index),
            Bip85::Hex(bytes) => bip85::derive_hex_with(&self.secp, root, bytes, index)
                .map(|bytes| bip85::hex_text(&bytes)),
        };
        shown.map(Some).map_err(|_| refused("Unknown error"))
    }

    fn wallet_export(&self, wallet: &str) -> Result<Option<String>, String> {
        self.unlocked()?;
        let wallet = self
            .wallets
            .iter()
            .find(|known| known.name == wallet)
            .ok_or_else(|| refused("Wallet not found"))?;
        Ok(Some(exported(&wallet.descriptor, &wallet.name)?))
    }

    fn xpub_export(&self, derivation: &str, network: &str) -> Result<Option<ShownXpub>, String> {
        self.unlocked()?;
        let key = self.key()?;
        let network = self.network_of(network);
        let shown = specte_wallet::xpub::export_with(
            &self.secp,
            &key.root,
            derivation,
            network,
            key.fingerprint,
        )
        .map_err(|_| refused("Unknown error"))?;
        Ok(Some(ShownXpub {
            canonical: shown.canonical,
            slip132: shown.slip132.unwrap_or_default(),
            origin: shown.prefix,
        }))
    }

    /// The files of the legacy as its wallet makes them, for the card (`Crypto::saved`):
    /// the descriptor with the checksum the legacy adds (`add_checksum` of embit), every
    /// key of an account in either format (`_dump_account`, src/apps/xpubs/xpubs.py:208-255),
    /// and the four derivations of BIP-85 as the firmware makes them (`crate` `specte-wallet`,
    /// `bip85`). The JSON is that of `json.dump`: `, ` and `: `, and no newline at the end.
    fn saved(&self, what: Saved, _network: &str) -> Result<String, String> {
        self.unlocked()?;
        // every string of the files goes as `json.dump` writes it
        let quote = specte_model::json_string;
        match what {
            Saved::WalletDescriptor { wallet } => {
                // src/apps/wallets/wallet.py:75-84
                let wallet = self
                    .wallets
                    .iter()
                    .find(|held| held.name == wallet)
                    .ok_or_else(|| refused("Unknown error"))?;
                let checked = |branch: u32| {
                    wallet
                        .descriptor
                        .branch(branch)
                        .and_then(|branch| descriptor::add_checksum(&branch))
                        .map_err(|_| refused("Unknown error"))
                };
                let first = checked(0)?;
                if wallet.descriptor.num_branches() <= 2 {
                    return Ok(format!("{{\"descriptor\": {}, \"label\": {}}}", quote(&first), quote(&wallet.name)));
                }
                let branches: Vec<String> = (0..wallet.descriptor.num_branches() as u32)
                    .map(checked)
                    .collect::<Result<Vec<String>, String>>()?
                    .iter()
                    .map(|branch| quote(branch))
                    .collect();
                Ok(format!(
                    "{{\"descriptor\": {}, \"label\": {}, \"branches\": [{}]}}",
                    quote(&first),
                    quote(&wallet.name),
                    branches.join(", ")
                ))
            }
            Saved::AccountKeys { format, account } => {
                let key = self.key()?;
                let made = if format == "specter-diy" {
                    xpub::account_file_text_with(
                        &self.secp,
                        &key.root,
                        self.network,
                        account,
                        key.fingerprint(),
                    )
                } else {
                    xpub::coldcard_file_with(
                        &self.secp,
                        &key.root,
                        self.network,
                        account,
                        key.fingerprint(),
                    )
                };
                made.map_err(|_| refused("Unknown error"))
            }
            Saved::Bip85Mnemonic { words, index } => {
                bip85::derive_mnemonic_with(&self.secp, &self.key()?.root, words, index)
                    .map_err(|_| refused("Unknown error"))
            }
            Saved::Bip85Wif { index } => {
                bip85::derive_wif_with(&self.secp, &self.key()?.root, index)
                    .map_err(|_| refused("Unknown error"))
            }
            Saved::Bip85Xprv { index } => {
                bip85::derive_xprv_with(&self.secp, &self.key()?.root, index)
                    .map_err(|_| refused("Unknown error"))
            }
            Saved::Bip85Entropy { bytes, index } => {
                bip85::derive_hex_with(&self.secp, &self.key()?.root, bytes, index)
                    .map(|raw| bip85::hex_text(&raw))
                    .map_err(|_| refused("Unknown error"))
            }
            // the text of the screen of the legacy: the origin, then the key in the version
            // of its account type where SLIP-132 has one (`XPubScreen.__init__`)
            Saved::SingleKey { derivation } => {
                let key = self.key()?;
                let shown = xpub::export_with(
                    &self.secp,
                    &key.root,
                    derivation,
                    self.network,
                    key.fingerprint(),
                )
                .map_err(|_| refused("Unknown error"))?;
                Ok(format!("{}{}", shown.prefix, shown.slip132.as_deref().unwrap_or(&shown.canonical)))
            }
        }
    }

    fn cancel(&mut self) {
        self.pending = None;
    }
}

/// The form of the code of the recovery phrase, as the wallet crate names it.
fn seed_form(form: SeedQr) -> specte_wallet::mnemonic::SeedQr {
    match form {
        SeedQr::Digits => specte_wallet::mnemonic::SeedQr::Digits,
        SeedQr::Compact => specte_wallet::mnemonic::SeedQr::Compact,
        SeedQr::Plaintext => specte_wallet::mnemonic::SeedQr::Plaintext,
    }
}

/// What the legacy encodes for the export of a wallet (`export_menu`,
/// src/apps/wallets/wallet.py:78-87): `json.dumps(obj)`, an object of the descriptor of the
/// first branch with its checksum (`add_checksum(str(self.descriptor.branch(0)))`) and the
/// label, with the descriptors of every branch besides where the wallet has more than two.
fn exported(descriptor: &Descriptor, name: &str) -> Result<String, String> {
    let first = descriptor.branch(0).map_err(|_| refused("Unknown error"))?;
    let first = specte_wallet::descriptor::add_checksum(&first).map_err(|_| refused("Unknown error"))?;
    let mut text = format!(
        "{{\"descriptor\": {}, \"label\": {}}}",
        specte_model::json_string(&first),
        specte_model::json_string(name)
    );
    if descriptor.num_branches() > 2 {
        let mut branches = Vec::new();
        for branch in 0..descriptor.num_branches() {
            let text = descriptor.branch(branch as u32).map_err(|_| refused("Unknown error"))?;
            branches.push(specte_wallet::descriptor::add_checksum(&text).map_err(|_| refused("Unknown error"))?);
        }
        text.pop();
        text.push_str(", \"branches\": [");
        text.push_str(&branches.iter().map(|branch| specte_model::json_string(branch)).collect::<Vec<_>>().join(", "));
        text.push_str("]}");
    }
    Ok(text)
}

#[cfg(test)]
mod tests;
