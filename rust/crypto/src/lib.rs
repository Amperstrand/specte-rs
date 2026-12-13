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
/// answers `Unknown error` alone.
fn unhex(text: &str) -> Result<Vec<u8>, String> {
    if !text.len().is_multiple_of(2) {
        return Err(refused("Unknown error odd-length string"));
    }
    if !text.bytes().all(|byte| byte.is_ascii_hexdigit()) {
        return Err(refused("Unknown error non-hex digit found"));
    }
    Vec::<u8>::from_hex(text).map_err(|_| refused("Unknown error non-hex digit found"))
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
mod tests {
    use super::*;
    use bitcoin::secp256k1::SecretKey;
    use specte_wallet::key::Wif;

    /// The test mnemonic of the spec.
    pub const WORDS: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

    /// The account key of the test mnemonic at `m/44h/1h/0h`: the recorded answer of the
    /// `xpub` example of the spec.
    pub const TPUB44: &str =
        "tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba";

    /// What the wallet said: whether it answered, and the line.
    fn said<T: ToString>(result: Result<T, String>) -> (bool, String) {
        match result {
            Ok(answer) => (true, answer.to_string()),
            Err(refused) => (false, refused),
        }
    }

    /// It answered this.
    fn ok(text: &str) -> (bool, String) {
        (true, text.to_string())
    }

    /// It refused with this line.
    fn err(text: &str) -> (bool, String) {
        (false, text.to_string())
    }

    /// An entropy source that gives the same bytes again and again.
    struct Fixed(Vec<u8>);

    impl Entropy for Fixed {
        fn fill(&self, bytes: &mut [u8]) -> bool {
            for (at, byte) in bytes.iter_mut().enumerate() {
                *byte = self.0[at % self.0.len()];
            }
            true
        }
    }

    /// An entropy source that has nothing to give.
    struct Dry;

    impl Entropy for Dry {
        fn fill(&self, _bytes: &mut [u8]) -> bool {
            false
        }
    }

    /// The wallet of the test mnemonic on a network.
    fn loaded(network: Network) -> RealCrypto {
        let mut crypto = RealCrypto::new(network);
        crypto.load_words(WORDS).expect("loaded");
        crypto
    }

    /// With the key comes the wallet the legacy makes with it: `wpkh`, `84h`, the coin
    /// of the network, the fingerprint of the key.
    #[test]
    fn the_default_wallet_is_the_legacy_one() {
        let mut crypto = RealCrypto::new(Network::Regtest);
        assert!(crypto.wallets().is_empty());
        crypto.load_words(WORDS).expect("loaded");
        assert!(crypto.has_key());
        assert_eq!(crypto.wallets(), ["Default"]);
        assert_eq!(said(crypto.answer("fingerprint", "", "")), ok("73c5da0a"));
        let wallet = crypto.wallets[0].descriptor.to_string();
        assert!(
            wallet.starts_with("wpkh([73c5da0a/84h/1h/0h]tpub"),
            "{wallet}"
        );
        // the set of branches as the legacy prints it
        assert!(wallet.ends_with("/<0;1>/*)"), "{wallet}");
        let crypto = loaded(Network::Main);
        let wallet = crypto.wallets[0].descriptor.to_string();
        assert!(
            wallet.starts_with("wpkh([73c5da0a/84h/0h/0h]xpub"),
            "{wallet}"
        );
    }

    /// The passphrase of the `passphrase` journey of `rust/board/tools/journey.py`: test
    /// material, not a secret.
    const PASSPHRASE: &str = "correct horse battery staple";

    /// The account key of the test mnemonic at `m/84h/1h/0h` with that passphrase: what the
    /// journey derives (`account_of`), beside the fingerprint `6090b661` it checks against
    /// the `mnemonic` and `bip32` libraries of Python.
    const TPUB84_PHRASE: &str =
        "tpubDDGvosuctbQjWPd2aqe1a3yR1C2LvbeUBni5DyG2mAGmJfkUdYza5RAChEruy6SoxX1V1S2DF24TanufVYPpQo8So9RsDmM1StdhrRJWxdt";

    /// A passphrase derives the key again from the words of the key, as the legacy does for
    /// one entered in its settings (`set_mnemonic(password=pwd)` and `init_apps`,
    /// src/specter.py:419-424): the device answers the fingerprint and the account key of
    /// the words and the passphrase, and nothing of the words alone; the words are still
    /// those of the key; the wallets are the default one of the new key. The same key
    /// again keeps the wallets, an empty passphrase is the key of the words alone, and a
    /// device without a key or that the user locked is refused.
    #[test]
    fn a_passphrase_derives_the_key_again_from_the_words() {
        let mut crypto = loaded(Network::Regtest);
        let plain = said(crypto.answer("xpub", "m/84h/1h/0h", ""));
        assert_eq!(said(crypto.answer("fingerprint", "", "")), ok("73c5da0a"));
        crypto
            .add_wallet("Legacy", &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)"))
            .expect("a wallet of the key");
        assert_eq!(crypto.wallets(), ["Default", "Legacy"]);
        assert_eq!(crypto.with_passphrase(PASSPHRASE), Ok(true));
        assert_eq!(crypto.wallets(), ["Default"]);
        let wallet = crypto.wallets[0].descriptor.to_string();
        assert!(
            wallet.starts_with("wpkh([6090b661/84h/1h/0h]tpub"),
            "{wallet}"
        );
        assert_eq!(said(crypto.answer("fingerprint", "", "")), ok("6090b661"));
        assert_eq!(said(crypto.answer("xpub", "m/84h/1h/0h", "")), ok(TPUB84_PHRASE));
        assert_eq!(said(crypto.phrase()), ok(WORDS));
        // the wallet of the words alone is not the device's any more
        assert_eq!(
            said(crypto.check_wallet("Legacy", &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)"))),
            ok("false")
        );
        crypto
            .add_wallet("Legacy", &format!("wpkh([6090b661/84h/1h/0h]{TPUB84_PHRASE}/0/*)"))
            .expect("a wallet of the new key");
        // the same passphrase gives the key that is loaded: the wallets stay, as they live
        // under the fingerprint of the key
        assert_eq!(crypto.with_passphrase(PASSPHRASE), Ok(false));
        assert_eq!(crypto.wallets(), ["Default", "Legacy"]);
        assert_eq!(said(crypto.answer("fingerprint", "", "")), ok("6090b661"));
        // an empty passphrase is the key of the words alone
        assert_eq!(crypto.with_passphrase(""), Ok(true));
        assert_eq!(crypto.wallets(), ["Default"]);
        assert_eq!(said(crypto.answer("fingerprint", "", "")), ok("73c5da0a"));
        assert_eq!(said(crypto.answer("xpub", "m/84h/1h/0h", "")), plain);
        // no key, or the user locked the device: the refusal of the legacy
        let mut bare = RealCrypto::new(Network::Regtest);
        assert_eq!(
            Crypto::set_passphrase(&mut bare, PASSPHRASE),
            Err(refused("Device is locked"))
        );
        crypto.lock();
        assert_eq!(
            Crypto::set_passphrase(&mut crypto, PASSPHRASE),
            Err(refused("Device is locked"))
        );
        crypto.unlock();
        assert_eq!(said(crypto.answer("fingerprint", "", "")), ok("73c5da0a"));
    }

    /// Without a key everything that needs one is the refusal of the legacy for a device
    /// that is locked.
    #[test]
    fn without_a_key_nothing_of_the_key_is_answered() {
        let crypto = RealCrypto::new(Network::Regtest);
        assert_eq!(
            said(crypto.answer("fingerprint", "", "")),
            err("error: Device is locked")
        );
        assert_eq!(
            said(crypto.answer("xpub", "m", "")),
            err("error: Device is locked")
        );
        assert_eq!(said(crypto.phrase()), err("error: Device is locked"));
        assert_eq!(said(crypto.answer("listwallets", "", "")), ok("[]"));
    }

    /// Words make a key or not, as the legacy's `bip39.mnemonic_is_valid` says: the test
    /// mnemonic yes, words of the word list with a wrong checksum or count no, and the
    /// word `backup` no.
    #[test]
    fn words_are_a_key_or_not_before_any_prompt() {
        let crypto = RealCrypto::new(Network::Regtest);
        assert!(crypto.mnemonic_is_valid(WORDS));
        assert!(crypto.mnemonic_is_valid(&format!("  {WORDS}  ")));
        for words in ["abandon abandon", "backup", "bip39: word", "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon"] {
            assert!(!crypto.mnemonic_is_valid(words), "{words}");
        }
    }

    /// A mnemonic the device cannot make a key of is refused, and changes nothing.
    #[test]
    fn an_invalid_mnemonic_is_refused() {
        let mut crypto = RealCrypto::new(Network::Regtest);
        assert_eq!(
            said(crypto.load_words("abandon abandon").map(|_| "")),
            err("error: Invalid mnemonic")
        );
        assert!(!crypto.has_key());
        assert!(crypto.wallets().is_empty());
        crypto.load_words(WORDS).expect("loaded");
        let before = crypto.wallets();
        assert_eq!(
            said(crypto.load_words("abandon abandon about about").map(|_| "")),
            err("error: Invalid mnemonic")
        );
        assert!(crypto.has_key());
        assert_eq!(crypto.wallets(), before);
    }

    /// `unload` is the wipe of the key: nothing of it stays, not the wallets, not the words.
    #[test]
    fn unload_forgets_everything() {
        let mut crypto = loaded(Network::Regtest);
        assert_eq!(said(crypto.phrase()), ok(WORDS));
        crypto.unload();
        assert!(!crypto.has_key());
        assert!(crypto.wallets().is_empty());
        assert!(crypto.phrase().is_err());
    }

    /// `lock` is the lock of the legacy's keystore: the key stays, and nothing is answered
    /// for it, not even the wallets, until `unlock`, the wipe or another key; then
    /// everything is as before. The model asks the same through the seam.
    #[test]
    fn a_locked_device_answers_nothing_until_it_is_unlocked() {
        let mut crypto = loaded(Network::Regtest);
        let fingerprint = said(crypto.answer("fingerprint", "", ""));
        let xpub = said(crypto.answer("xpub", "m/84h/1h/0h", ""));
        let wallets = said(crypto.answer("listwallets", "", ""));
        crypto.lock();
        assert!(crypto.is_locked());
        assert!(Crypto::is_locked(&crypto), "the same through the seam");
        assert!(crypto.has_key());
        assert_eq!(crypto.wallets(), ["Default"]);
        for (command, args) in [
            ("fingerprint", ""),
            ("xpub", "m/84h/1h/0h"),
            ("listwallets", ""),
            ("getrandom", "32"),
            ("nonsense", ""),
        ] {
            assert_eq!(
                said(crypto.answer(command, args, "")),
                err("error: Device is locked"),
                "{command}"
            );
        }
        assert_eq!(said(crypto.phrase()), err("error: Device is locked"));
        assert_eq!(said(crypto.slip77()), err("error: Device is locked"));
        assert_eq!(
            said(crypto.sign_message("signmessage 73c5da0a m/0 hello", "")),
            err("error: Device is locked")
        );
        assert_eq!(
            said(
                crypto
                    .show_message("signmessage 73c5da0a m/0 hello", "")
                    .map(|_| "")
            ),
            err("error: Device is locked")
        );
        let address = |shown: Result<Option<ShownAddress>, String>| {
            said(shown.map(|shown| shown.map_or(String::new(), |s| s.address)))
        };
        assert_eq!(
            address(crypto.wallet_address("Default", 0, 0, "")),
            err("error: Device is locked")
        );
        assert_eq!(
            address(crypto.show_address("showaddr", "wpkh m/84h/1h/0h/0/0", "")),
            err("error: Device is locked")
        );
        assert_eq!(
            said(crypto.check_wallet("Legacy", "wpkh([73c5da0a/84h/1h/0h]tpubDC5/0/*)")),
            err("error: Device is locked")
        );
        assert_eq!(
            said(
                crypto
                    .add_wallet("Legacy", "wpkh([73c5da0a/84h/1h/0h]tpubDC5/0/*)")
                    .map(|_| "")
            ),
            err("error: Device is locked")
        );
        assert_eq!(
            said(crypto.review("", "").map(|review| review.inputs)),
            err("error: Device is locked")
        );
        assert_eq!(
            said(crypto.sign(Sighash::Provided, [0; 32])),
            err("error: Device is locked")
        );
        assert_eq!(
            said(crypto.saved(Saved::WalletDescriptor { wallet: "Default" }, "regtest")),
            err("error: Device is locked")
        );
        crypto.rename_wallet("Default", "Renamed");
        assert_eq!(crypto.wallets(), ["Default"]);
        crypto.remove_wallet("Default");
        assert_eq!(crypto.wallets(), ["Default"]);
        crypto.unlock();
        assert!(!crypto.is_locked());
        assert_eq!(said(crypto.answer("fingerprint", "", "")), fingerprint);
        assert_eq!(said(crypto.answer("xpub", "m/84h/1h/0h", "")), xpub);
        assert_eq!(said(crypto.answer("listwallets", "", "")), wallets);
        // the wipe and a key that is loaded end the lock as well
        crypto.lock();
        crypto.unload();
        assert!(!crypto.is_locked());
        assert!(!Crypto::is_locked(&crypto));
        crypto.lock();
        crypto.load_words(WORDS).expect("loaded");
        assert!(!crypto.is_locked());
    }

    /// While the device is locked no wallet is renamed or removed and nothing is read or
    /// signed, a review read before included: the lock answers, and the review is kept.
    #[test]
    fn locked_rename_remove_and_sign_fail_closed() {
        const EXAMPLE_PSBT: &str = "cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YFAAAAABYAFC80qhzwClOwVaKRoDp9RfCmmItSIgYDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6UYc8XaClQAAIABAACAAAAAgAEAAAAAAAAAACICAzra7/AYOHv1KHXP0Kgv8paA8ELhUBDLW3FrKXZzZpg2GHPF2gpUAACAAQAAgAAAAIABAAAAAgAAAAAA";
        let mut crypto = loaded(Network::Regtest);
        crypto
            .add_wallet("Legacy", &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)"))
            .expect("added");
        let review = crypto.review(EXAMPLE_PSBT, "regtest").expect("reviewed");
        let digest = review.digest;

        // the lock between a review and its confirmation, by the flag alone: `lock` itself
        // lets the review go first
        crypto.locked = true;
        crypto.rename_wallet("Default", "Hijacked");
        crypto.remove_wallet("Legacy");
        assert_eq!(crypto.wallets(), ["Default", "Legacy"]);
        assert_eq!(
            crypto.review(EXAMPLE_PSBT, "regtest").err(),
            Some(refused("Device is locked"))
        );
        assert_eq!(crypto.held(), Some(digest));
        for confirmed in [[0xff; 32], digest] {
            assert_eq!(
                crypto.sign(Sighash::Provided, confirmed),
                Err(refused("Device is locked"))
            );
            assert_eq!(crypto.held(), Some(digest));
        }
    }

    /// A new key has the count BIP-39 knows, and needs a source that gives; entropy of
    /// zeroes is the test mnemonic of the spec.
    #[test]
    fn a_new_key_needs_a_source_and_a_count_of_bip39() {
        let mut crypto = RealCrypto::new(Network::Regtest);
        assert_eq!(
            said(crypto.generate(12)),
            err("error: Device has no source of entropy")
        );
        let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(Dry));
        assert_eq!(
            said(crypto.generate(12)),
            err("error: Device has no source of entropy")
        );
        let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(Fixed(vec![0])));
        assert_eq!(said(crypto.generate(12)), ok(WORDS));
        let words = crypto.generate(24).expect("24 words");
        assert_eq!(words.split_whitespace().count(), 24);
        assert!(
            words.starts_with("abandon abandon") && words.ends_with(" art"),
            "{words}"
        );
        for count in [0, 13, 27] {
            assert_eq!(
                said(crypto.generate(count)),
                err("error: Invalid mnemonic length"),
                "{count}"
            );
        }
    }

    /// The extended key is read at the path the host sends, in the version of the network
    /// of the request; the notation with `'` is the one with `h`.
    #[test]
    fn the_xpub_is_read_at_the_path_with_the_version_of_the_network() {
        let crypto = loaded(Network::Regtest);
        assert_eq!(
            said(crypto.answer("xpub", "m/44h/1h/0h", "regtest")),
            ok(TPUB44)
        );
        assert_eq!(
            said(crypto.answer("xpub", "m/44'/1'/0'", "regtest")),
            ok(TPUB44)
        );
        assert_eq!(
            said(crypto.answer("xpub", "44h/1h/0h", "regtest")),
            ok(TPUB44)
        );
        assert_eq!(said(crypto.answer("xpub", "m/44h/1h/0h", "")), ok(TPUB44));
        // the request is stripped as the legacy strips bytes: the whitespace of ASCII,
        // a vertical tab included
        assert_eq!(
            said(crypto.answer("xpub", " m/44h/1h/0h \n", "")),
            ok(TPUB44)
        );
        assert_eq!(
            said(crypto.answer("xpub", "\x0bm/44h/1h/0h\x0c", "")),
            ok(TPUB44)
        );
        // a space that is not of ASCII is not stripped, and makes the path invalid
        assert_eq!(
            said(crypto.answer("xpub", "\u{a0}m/44h/1h/0h", "")),
            err("error: Invalid path: \"\u{a0}m/44h/1h/0h\"")
        );
        // the same key with the version of mainnet: the account key with the four
        // version bytes of `xpub`, encoded with `base58check` in Python
        assert_eq!(
            said(crypto.answer("xpub", "m/44h/1h/0h", "main")),
            ok("xpub6BhcvYN2qwQKRviMKKBTfRcK1RmCTmM7JHsg67r3rwvymhUEt8gPHhnkugQaQ7UN8M5FfhEUfyVuSaK5fQzfUpvAcCxN4bAT9jyySbPGsTs")
        );
        assert_eq!(
            said(crypto.answer("xpub", "m/44x", "regtest")),
            err("error: Invalid path: \"m/44x\"")
        );
        // the device says whether it is locked before it reads the path, as the legacy does
        let locked = RealCrypto::new(Network::Regtest);
        assert_eq!(
            said(locked.answer("xpub", "m/44x", "regtest")),
            err("error: Device is locked")
        );
    }

    /// `getrandom` answers what the source gives, in hex: 32 bytes by default, a thousand at most.
    #[test]
    fn getrandom_answers_hex_within_the_limits() {
        let crypto =
            RealCrypto::with_entropy(Network::Regtest, Box::new(Fixed((0u8..=32).collect())));
        assert_eq!(
            said(crypto.answer("getrandom", "", "")),
            ok("000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f")
        );
        assert_eq!(said(crypto.answer("getrandom", "4", "")), ok("00010203"));
        assert_eq!(said(crypto.answer("getrandom", "0", "")), ok(""));
        assert_eq!(
            said(crypto.answer("getrandom", "-1", "")),
            err("error: Seriously? -1 bytes? No...")
        );
        assert_eq!(
            said(crypto.answer("getrandom", "1001", "")),
            err("error: Sorry, 1k bytes max.")
        );
        // what is not a count asks for the default, as the legacy reads it
        let default = said(crypto.answer("getrandom", "", "")).1;
        assert_eq!(said(crypto.answer("getrandom", "lots", "")), ok(&default));
        assert_eq!(said(crypto.answer("getrandom", "5.5", "")), ok(&default));
        // a number too long for any count is past a limit, and over the negative one
        // keeps its digits in the line
        let long = "9".repeat(40);
        assert_eq!(
            said(crypto.answer("getrandom", &long, "")),
            err("error: Sorry, 1k bytes max.")
        );
        assert_eq!(
            said(crypto.answer("getrandom", &format!("-{long}"), "")),
            err(&format!("error: Seriously? -{long} bytes? No..."))
        );
        assert_eq!(
            said(crypto.answer("getrandom", " 12 ", "")),
            ok(&default[..24])
        );
        assert_eq!(
            said(RealCrypto::new(Network::Regtest).answer("getrandom", "", "")),
            err("error: Device has no source of entropy")
        );
    }

    /// What has a screen the model opens is not answered from the table; what is of
    /// another build is refused by name; what no app knows is the legacy's own refusal.
    #[test]
    fn the_requests_outside_the_table_are_refused() {
        let crypto = loaded(Network::Regtest);
        for command in ["signmessage", "slip77", "showaddr", "verify_address"] {
            assert_eq!(
                said(crypto.answer(command, "", "")),
                err("error: the device asks before it answers this"),
                "{command}"
            );
        }
        for command in ["set_mnemonic", "addasset", "dumpassets"] {
            assert_eq!(
                said(crypto.answer(command, "", "")),
                err("error: not in this build"),
                "{command}"
            );
        }
        // the backup is the model's (it loads the words itself): the wallet knows no
        // command of that name
        assert_eq!(
            said(crypto.answer("backup", "", "")),
            err("error: Can't find matching app for this request:\n\n b'backup'")
        );
        // no app knows it: the legacy says so, and shows the request as Python prints it
        assert_eq!(
            said(crypto.answer("nonsense", "", "")),
            err("error: Can't find matching app for this request:\n\n b'nonsense'")
        );
        assert_eq!(
            said(crypto.answer("sign", "cHNidP8B", "")),
            err("error: Can't find matching app for this request:\n\n b'sign cHNidP8B'")
        );
    }

    /// The line of policy the screen of confirmation shows is the one of the wallet the
    /// host asked about (`confirm_new_wallet`, src/apps/wallets/manager.py:671-681:
    /// `ConfirmWalletScreen(w.name, w.full_policy, …)`), read from its descriptor before
    /// the wallet is the device's: the line `Descriptor::policy` gives, the one the screen
    /// of an address of that wallet says once it is added. A descriptor the device refuses
    /// for the check is refused for its line too, with the same line.
    #[test]
    fn the_policy_of_a_wallet_asked_about_is_its_own() {
        let mut crypto = loaded(Network::Regtest);
        let native = format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)");
        let root = crypto.answer("xpub", "m", "regtest").expect("root");
        let old = format!("pkh({root}/0/*)");
        assert_eq!(crypto.wallet_policy(&native), Ok(Some(String::from("Native Segwit, single key"))));
        assert_eq!(crypto.wallet_policy(&old), Ok(Some(String::from("Legacy, single key"))));
        // refused as the check refuses it
        assert_eq!(crypto.wallet_policy("wpkh(").unwrap_err(), "error: Can't parse descriptor");
        crypto.add_wallet("Legacy", &old).expect("added");
        assert_eq!(
            crypto.wallet_policy(&old).unwrap_err(),
            "error: Wallet with this descriptor already exists"
        );
        // the wallet, once added, says the same line on the screen of its address
        let shown = crypto.wallet_address("Legacy", 0, 0, "regtest").expect("the wallet").expect("the place");
        assert_eq!(shown.policy, "Legacy, single key");
    }

    /// The wallets the host adds: the descriptor has to parse, to be new, to be of the
    /// network, and one of its keys to be the device's.
    #[test]
    fn a_wallet_the_host_adds_is_checked() {
        let mut crypto = loaded(Network::Regtest);
        let legacy = format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)");
        assert_eq!(
            said(
                crypto
                    .check_wallet("Legacy", &legacy)
                    .map(|mine| mine.to_string())
            ),
            ok("true")
        );
        crypto.add_wallet("Legacy", &legacy).expect("added");
        assert_eq!(crypto.wallets(), ["Default", "Legacy"]);
        assert_eq!(
            said(crypto.answer("listwallets", "", "")),
            ok("[\"Default\", \"Legacy\"]")
        );
        let default = crypto.wallets[0].descriptor.to_string();
        for (name, again) in [
            ("Again", legacy.as_str()),
            ("Default again", default.as_str()),
        ] {
            assert_eq!(
                said(
                    crypto
                        .check_wallet(name, again)
                        .map(|mine| mine.to_string())
                ),
                err("error: Wallet with this descriptor already exists"),
                "{name}"
            );
            assert_eq!(
                crypto.add_wallet(name, again).unwrap_err(),
                "error: Wallet with this descriptor already exists",
                "{name}"
            );
        }
        // the fingerprint of the device, but at a path the key was not derived for
        let foreign = format!("wpkh([73c5da0a/84h/1h/0h]{TPUB44}/0/*)");
        assert_eq!(
            said(
                crypto
                    .check_wallet("Foreign", &foreign)
                    .map(|mine| mine.to_string())
            ),
            ok("false")
        );
        // another fingerprint
        let other = format!("wpkh([00000000/44h/1h/0h]{TPUB44}/0/*)");
        assert_eq!(
            said(
                crypto
                    .check_wallet("Other", &other)
                    .map(|mine| mine.to_string())
            ),
            ok("false")
        );
        // the root key itself, without an origin
        let root = crypto.answer("xpub", "m", "regtest").expect("root");
        assert_eq!(
            said(
                crypto
                    .check_wallet("Root", &format!("pkh({root}/0/*)"))
                    .map(|mine| mine.to_string())
            ),
            ok("true")
        );
        // not a descriptor
        assert_eq!(
            said(
                crypto
                    .check_wallet("Bad", "wpkh(")
                    .map(|mine| mine.to_string())
            ),
            err("error: Can't parse descriptor")
        );
        // a key of another network
        let wif = Wif {
            secret: SecretKey::from_slice(&[7; 32]).expect("secret"),
            compressed: true,
            prefix: 0x80,
        }
        .to_string();
        assert_eq!(
            said(
                crypto
                    .check_wallet("Main", &format!("wpkh({wif})"))
                    .map(|mine| mine.to_string())
            ),
            err("error: Some keys don't belong to the Regtest network!")
        );
        // the name of the network in the sentence is the one embit gives it
        assert_eq!(
            said(
                loaded(Network::Main)
                    .check_wallet("Legacy", &legacy)
                    .map(|mine| mine.to_string())
            ),
            err("error: Some keys don't belong to the Mainnet network!")
        );
        // a wallet made on the device is not of this build
        assert_eq!(
            crypto.add_wallet("Made", "").unwrap_err(),
            "error: A wallet made on the device is not in this build: add it from the host"
        );
        // rename and remove follow the names; a name is stripped, and an empty one is no name
        crypto.rename_wallet("Legacy", "Savings");
        assert_eq!(crypto.wallets(), ["Default", "Savings"]);
        crypto.rename_wallet("Nope", "Whatever");
        crypto.rename_wallet("Savings", "  ");
        assert_eq!(crypto.wallets(), ["Default", "Savings"]);
        crypto.rename_wallet("Savings", "  My Wallet ");
        assert_eq!(crypto.wallets(), ["Default", "My Wallet"]);
        crypto.add_wallet(" Padded ", "wpkh([73c5da0a/49h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/*)").expect("added");
        assert_eq!(crypto.wallets(), ["Default", "My Wallet", "Padded"]);
        crypto.remove_wallet("My Wallet");
        crypto.remove_wallet("Nope");
        assert_eq!(crypto.wallets(), ["Default", "Padded"]);
    }

    /// The names go over the line as JSON quotes them: a quote or a backslash in a name
    /// the host gave is escaped.
    #[test]
    fn wallet_names_are_quoted_as_json_quotes_them() {
        let mut crypto = loaded(Network::Regtest);
        crypto.add_wallet("My \"Wallet\"\\", "wpkh([73c5da0a/49h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/*)").expect("added");
        assert_eq!(
            said(crypto.answer("listwallets", "", "")),
            ok(r#"["Default", "My \"Wallet\"\\"]"#)
        );
    }

    /// `load_kept` has no storage behind it in this build, and says so.
    #[test]
    fn nothing_is_kept() {
        let mut crypto = RealCrypto::new(Network::Regtest);
        assert_eq!(
            said(crypto.load_kept("storage").map(|_| "")),
            err("error: No storage on this device: load the key from words")
        );
        assert!(!crypto.has_key());
    }

    /// The descriptor of the wallet `Nested` of the legacy simulator's probe of
    /// 2026-12-08: `sh(wpkh(key/49h/1h/0h/{0,1}/*))`.
    const NESTED: &str =
        "sh(wpkh([73c5da0a/49h/1h/0h]tpubDD7tXK8KeQ3YY83yWq755fHY2JW8Ha8Q765tknUM5rSvjPcGWfUppDFMpQ1ScziKfW3ZNtZvAD7M3u7bSs7HofjTD3KP3YxPK7X6hwV8Rk2/{0,1}/*))";

    /// The descriptor of the wallet `Legacy` of the same probe: `pkh(key/44h/1h/0h/0/*)`.
    const LEGACY: &str =
        "pkh([73c5da0a/44h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/*)";

    /// The first receiving address of the `Default` wallet of the test mnemonic on regtest.
    const A0: &str = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";

    /// What an address screen says: wallet, index, branch, address, policy.
    type Screen = Option<(String, u32, u32, String, String)>;

    /// The same screen, in the shape the tests compare.
    fn screen(wallet: &str, index: u32, branch: u32, address: &str, policy: &str) -> Screen {
        Some((
            wallet.to_string(),
            index,
            branch,
            address.to_string(),
            policy.to_string(),
        ))
    }

    /// A refusal line.
    fn line(text: &str) -> Result<Screen, String> {
        Err(text.to_string())
    }

    /// The three wallets of the legacy simulator's probe of 2026-12-08, on regtest.
    fn three_wallets() -> RealCrypto {
        let mut crypto = loaded(Network::Regtest);
        for (name, descriptor) in [("Nested", NESTED), ("Legacy", LEGACY)] {
            crypto.add_wallet(name, descriptor).expect("added");
        }
        crypto
    }

    /// What `show_address` shows, in the shape the tests compare.
    fn showing(crypto: &RealCrypto, command: &str, args: &str) -> Result<Screen, String> {
        crypto.show_address(command, args, "regtest").map(|shown| {
            shown.map(|shown| {
                (
                    shown.wallet,
                    shown.index,
                    shown.branch,
                    shown.address,
                    shown.policy,
                )
            })
        })
    }

    /// The address screens of the legacy simulator (probe of 2026-12-08, regtest): the
    /// address of each index and branch, and the line the screen says of the wallet.
    #[test]
    fn the_address_screen_shows_what_the_legacy_shows() {
        let crypto = three_wallets();
        let wallet_address = |wallet: &str, index: u32, branch: u32| {
            crypto
                .wallet_address(wallet, index, branch, "regtest")
                .map(|shown| {
                    shown.map(|shown| {
                        (
                            shown.wallet,
                            shown.index,
                            shown.branch,
                            shown.address,
                            shown.policy,
                        )
                    })
                })
        };
        let single = "Native Segwit, single key";
        assert_eq!(
            wallet_address("Default", 0, 0),
            Ok(screen("Default", 0, 0, A0, single))
        );
        assert_eq!(
            wallet_address("Default", 1, 0),
            Ok(screen(
                "Default",
                1,
                0,
                "bcrt1qd7spv5q28348xl4myc8zmh983w5jx32cs707jh",
                single
            ))
        );
        assert_eq!(
            wallet_address("Default", 0, 1),
            Ok(screen(
                "Default",
                0,
                1,
                "bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw",
                single
            ))
        );
        assert_eq!(
            wallet_address("Nested", 0, 0),
            Ok(screen(
                "Nested",
                0,
                0,
                "2Mww8dCYPUpKHofjgcXcBCEGmniw9CoaiD2",
                "Nested Segwit, single key"
            ))
        );
        assert_eq!(
            wallet_address("Legacy", 0, 0),
            Ok(screen(
                "Legacy",
                0,
                0,
                "mkpZhYtJu2r87Js3pDiWJDmPte2NRZ8bJV",
                "Legacy, single key"
            ))
        );
        assert_eq!(
            wallet_address("Nope", 0, 0),
            line("error: Wallet not found")
        );
        assert_eq!(
            wallet_address("Default", 0, 2),
            line("error: Invalid branch index 2 - can be between 0 and 2")
        );
        // the count of the branches is what the line says, not the last of them
        assert_eq!(
            wallet_address("Legacy", 0, 1),
            line("error: Invalid branch index 1 - can be between 0 and 1")
        );
        assert_eq!(
            wallet_address("Default", 0x8000_0000, 0),
            line("error: Invalid index 2147483648")
        );
        assert_eq!(
            wallet_address("Default", u32::MAX, 0),
            line("error: Invalid index 4294967295")
        );
        // the branch is refused first
        assert_eq!(
            wallet_address("Default", u32::MAX, 9),
            line("error: Invalid branch index 9 - can be between 0 and 2")
        );
    }

    /// `showaddr` as the legacy simulator answers it: the address of the key of the device
    /// at the path, and the wallet that owns it with the index and branch of the path.
    #[test]
    fn showaddr_answers_the_address_of_the_key_at_the_path() {
        let crypto = three_wallets();
        let single = "Native Segwit, single key";
        assert_eq!(
            showing(&crypto, "showaddr", "wpkh m/84h/1h/0h/0/0"),
            Ok(screen("Default", 0, 0, A0, single))
        );
        assert_eq!(
            showing(&crypto, "showaddr", "wpkh 73c5da0a/84h/1h/0h/0/0"),
            Ok(screen("Default", 0, 0, A0, single))
        );
        assert_eq!(
            showing(&crypto, "showaddr", "wpkh 73c5da0a/84h/1h/0h/1/0"),
            Ok(screen(
                "Default",
                0,
                1,
                "bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw",
                single
            ))
        );
        assert_eq!(
            showing(&crypto, "showaddr", "wpkh 73c5da0a/84h/1h/0h/0/1"),
            Ok(screen(
                "Default",
                1,
                0,
                "bcrt1qd7spv5q28348xl4myc8zmh983w5jx32cs707jh",
                single
            ))
        );
        assert_eq!(
            showing(&crypto, "showaddr", "sh-wpkh m/49h/1h/0h/0/0"),
            Ok(screen(
                "Nested",
                0,
                0,
                "2Mww8dCYPUpKHofjgcXcBCEGmniw9CoaiD2",
                "Nested Segwit, single key"
            ))
        );
        assert_eq!(
            showing(&crypto, "showaddr", "sh-wpkh 73c5da0a/49h/1h/0h/1/0"),
            Ok(screen(
                "Nested",
                0,
                1,
                "2MvdUi5o3f2tnEFh9yGvta6FzptTZtkPJC8",
                "Nested Segwit, single key"
            ))
        );
        assert_eq!(
            showing(&crypto, "showaddr", "pkh m/44h/1h/0h/0/0"),
            Ok(screen(
                "Legacy",
                0,
                0,
                "mkpZhYtJu2r87Js3pDiWJDmPte2NRZ8bJV",
                "Legacy, single key"
            ))
        );
    }

    /// `showaddr` for an address no wallet owns, or with what the legacy cannot read: the
    /// line of its simulator, and no screen.
    #[test]
    fn showaddr_refuses_what_the_legacy_refuses() {
        let crypto = three_wallets();
        let refused = |args: &str| showing(&crypto, "showaddr", args);
        assert_eq!(refused("wpkh"), line("error: Too many arguments"));
        assert_eq!(refused("wpkh a b c d"), line("error: Too many arguments"));
        assert_eq!(
            refused("wpkh 73c5da0a/84h/1h/0h/0/0,m/84h/1h/0h/1/0"),
            line("error: Invalid number of paths, expected 1")
        );
        assert_eq!(
            refused("foo m/84h/1h/0h/0/0"),
            line("error: Unsupported script type: b'foo'")
        );
        assert_eq!(
            refused("wpkh m/84h/1h/0h/0/0 deadbeef"),
            line("error: Unsupported script type: b'wpkh'")
        );
        assert_eq!(
            refused("wpkh m/84h/1h/0h/0/0 zz"),
            line("error: Unknown error non-hex digit found")
        );
        assert_eq!(
            refused("wpkh m/84h/1h/0h/0/0, m/44h/1h/0h/0/0"),
            line("error: Unknown error odd-length string")
        );
        assert_eq!(
            refused("wpkh foo"),
            line("error: Unknown error odd-length string")
        );
        assert_eq!(
            refused("pkh m/84h/1h/0h/0/0"),
            line("error: Can't find wallet owning address mzYpQmSAGYWWyTLiLGbGaG8T3rHdjNcV11")
        );
        assert_eq!(
            refused("sh-wpkh m/84h/1h/0h/0/0"),
            line("error: Can't find wallet owning address 2NB84vJ7RpPfRKaQbByMUK4d49nge4GFyfM")
        );
        assert_eq!(refused("wpkh m/44h/1h/0h/0/0"), line("error: Can't find wallet owning address bcrt1q8gk5z3dy7zv9ywe7synlrk58elz4hrnegvpv6m"));
        assert_eq!(refused("wpkh 73c5da0a"), line("error: Can't find wallet owning address bcrt1qw0za5zsr6tggqwmnruzzg2a5pnkjlzaucg7lgj"));
        assert_eq!(refused("wpkh 73c5da0a/84h/1h/0h/1000001/0"), line("error: Can't find wallet owning address bcrt1qlcxpqkt3rydaq3kgelvhj3gm0a2v9xgyw2vfgm"));
        assert_eq!(
            refused("wsh m/84h/1h/0h/0/0 51201111111111111111111111111111111111111111111111111111111111111111"),
            line("error: Can't find wallet owning address bcrt1qaryc02tr48pttcumrdjpwdemnx0jm76vz2y94nex37slaa3tf2vsfp3e03")
        );
    }

    /// A request to verify an address as the legacy simulator answers it: the wallet that
    /// owns the address at the index of the request; its refusals.
    #[test]
    fn verify_address_finds_the_wallet_at_the_index() {
        let crypto = three_wallets();
        let verify = |request: &str| showing(&crypto, "verify_address", request);
        let single = "Native Segwit, single key";
        let verified = || Ok(screen("Default", 0, 0, A0, single));
        assert_eq!(verify(&format!("bitcoin:{A0}?index=0")), verified());
        assert_eq!(verify(&format!("BITCOIN:{A0}?index=0")), verified());
        assert_eq!(verify(&format!("bitcoin:{A0}?foo=1&index=0")), verified());
        assert_eq!(verify(&format!("bitcoin:{A0}?index=0&index=1")), verified());
        assert_eq!(verify(&format!("bitcoin:{A0}?index=+0")), verified());
        assert_eq!(verify(&format!("bitcoin:bitcoin:{A0}?index=0")), verified());
        assert_eq!(
            verify("bitcoin:bcrt1qd7spv5q28348xl4myc8zmh983w5jx32cs707jh?index=1"),
            Ok(screen(
                "Default",
                1,
                0,
                "bcrt1qd7spv5q28348xl4myc8zmh983w5jx32cs707jh",
                single
            ))
        );
        assert_eq!(
            verify(&format!("bitcoin:{A0}?index=abc")),
            line("error: Unknown error invalid syntax for integer with base 10: 'abc'")
        );
        assert_eq!(
            verify(&format!("bitcoin:{A0}?index=")),
            line("error: Unknown error invalid syntax for integer with base 10: ''")
        );
        assert_eq!(
            verify(&format!("bitcoin:{A0}?a=1?index=0")),
            line("error: Unknown error too many values to unpack (expected 2)")
        );
        assert_eq!(
            verify(&format!("bitcoin:{A0}index=0")),
            line("error: Can't verify address with unknown index")
        );
        assert_eq!(
            verify(&format!("bitcoin:{A0}")),
            line("error: Can't verify address with unknown index")
        );
        assert_eq!(
            verify(&format!("bitcoin:{A0}?index=5")),
            line(&format!("error: Can't find wallet owning address {A0}"))
        );
        assert_eq!(
            verify(&format!("bitcoin:{A0}?index=-1")),
            line("error: Invalid index -1")
        );
        // an index of the hardened range or more is refused with its number, however
        // large, by the first wallet asked; the last index in range is looked for
        assert_eq!(
            verify(&format!("bitcoin:{A0}?index=2147483648")),
            line("error: Invalid index 2147483648")
        );
        assert_eq!(
            verify(&format!("bitcoin:{A0}?index=4294967296")),
            line("error: Invalid index 4294967296")
        );
        assert_eq!(
            verify(&format!("bitcoin:{A0}?index=99999999999999999999")),
            line("error: Invalid index 99999999999999999999")
        );
        assert_eq!(
            verify(&format!("bitcoin:{A0}?index=-2147483648")),
            line("error: Invalid index -2147483648")
        );
        assert_eq!(
            verify(&format!("bitcoin:{A0}?index=2147483647")),
            line(&format!("error: Can't find wallet owning address {A0}"))
        );
        // the number as the legacy prints it: no sign in front, no zeros in front
        assert_eq!(
            verify(&format!("bitcoin:{A0}?index=+2147483648")),
            line("error: Invalid index 2147483648")
        );
        assert_eq!(
            verify(&format!(
                "bitcoin:{A0}?index=000000000000000000000000000000002147483648"
            )),
            line("error: Invalid index 2147483648")
        );
        // with no wallet on the device no owner is found, whatever the index
        let empty = RealCrypto::new(Network::Regtest);
        assert_eq!(
            showing(&empty, "verify_address", &format!("bitcoin:{A0}?index=-1")),
            line(&format!("error: Can't find wallet owning address {A0}"))
        );
        assert_eq!(verify("bitcoin:bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw?index=0"), line("error: Can't find wallet owning address bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw"));
    }

    /// The wallet `Shared` of the same probe: two account keys of the device in a
    /// `wsh(sortedmulti(…))`, as its simulator was asked to add it.
    const SHARED: &str =
        "wsh(sortedmulti(1,[73c5da0a/48h/1h/0h]tpubDCAEGbq3DZjU3xe5kuwhddqa4jQDUMw1bnWEL6RqH2LJVREpCZE9BZNHvzcoBEAKqApr85YWPSuvq9NCrCaTtr7rNWRzmJ2ri4CTqWnTH8Z/0/*,[73c5da0a/48h/1h/1h]tpubDCAEGbq3DZjU6kNtAZKFyA6JMSfdtntZisoY8Mjyv6aqtD8oHYRaezThEz8eSFTMn2RUFT8moAsAj41rt97Hoch3We5DjDqAnEcDz6qKXkm/0/*))";

    /// The witness script of its first receiving output: the redeem script a host sends
    /// with `showaddr wsh`.
    const WITNESS: &str =
        "512103abd29bbe2031c3810e973178f5b4bb7dba7ccdb6cbcbe5345b07336630609acd2103bb1642713d9846723badcc8030aadb4073d24872973cd82a19437ef919f3d79a52ae";

    /// The first receiving address of `Shared` on regtest.
    const SHARED_A0: &str = "bcrt1q2ek00n3gkeytxg2val90zf3qfgl7lmw2d6evhr8mxjuspkcka65s8afzau";

    /// `showaddr` with several paths and a redeem script, the way a host asks for the
    /// address of a multisig wallet: the owner is looked for from the first of the
    /// paths (`find_wallet_from_address`, `paths[0]`), so one whose first path is
    /// another wallet's finds none. The lines are the ones of the legacy's simulator.
    #[test]
    fn showaddr_with_several_paths_looks_for_the_owner_from_the_first() {
        let mut crypto = three_wallets();
        // the two account keys, as the legacy's simulator answers them
        assert_eq!(
            crypto.answer("xpub", "m/48h/1h/0h", "").as_deref(),
            Ok("tpubDCAEGbq3DZjU3xe5kuwhddqa4jQDUMw1bnWEL6RqH2LJVREpCZE9BZNHvzcoBEAKqApr85YWPSuvq9NCrCaTtr7rNWRzmJ2ri4CTqWnTH8Z")
        );
        crypto.add_wallet("Shared", SHARED).expect("added");
        // the script the host sends is the one of the wallet's first output
        let shared = crypto
            .wallets
            .iter()
            .find(|wallet| wallet.name == "Shared")
            .expect("the wallet");
        assert_eq!(
            shared
                .descriptor
                .address_with(&Secp256k1::new(), 0, 0)
                .expect("derived")
                .witness_script
                .map(|script| script.as_bytes().to_lower_hex_string()),
            Some(WITNESS.to_string())
        );
        let multi = "Native Segwit, 1 of 2 multisig (sorted)";
        let wsh = |paths: &str| showing(&crypto, "showaddr", &format!("wsh {paths} {WITNESS}"));
        let mine = Ok(screen("Shared", 0, 0, SHARED_A0, multi));
        assert_eq!(wsh("73c5da0a/48h/1h/0h/0/0,73c5da0a/48h/1h/1h/0/0"), mine);
        assert_eq!(wsh("73c5da0a/48h/1h/0h/0/0"), mine);
        // the path of the second key places the wallet the same
        assert_eq!(wsh("73c5da0a/48h/1h/1h/0/0,73c5da0a/48h/1h/0h/0/0"), mine);
        // the first path is another wallet's: no owner, though the second is the wallet's
        let nobody = || {
            line(&format!(
                "error: Can't find wallet owning address {SHARED_A0}"
            ))
        };
        assert_eq!(
            wsh("73c5da0a/84h/1h/0h/0/0,73c5da0a/48h/1h/0h/0/0"),
            nobody()
        );
        assert_eq!(
            wsh("73c5da0a/49h/1h/0h/0/0,73c5da0a/49h/1h/0h/1/0"),
            nobody()
        );
        // nested, the script is no output of the wallet
        assert_eq!(
            showing(
                &crypto,
                "showaddr",
                &format!("sh-wsh 73c5da0a/48h/1h/0h/0/0,73c5da0a/48h/1h/1h/0/0 {WITNESS}")
            ),
            line("error: Can't find wallet owning address 2N91VK9pssYQcGucQUCoxwDdabtgD5taeZ4")
        );
        // the address verifies at its index
        assert_eq!(
            showing(
                &crypto,
                "verify_address",
                &format!("bitcoin:{SHARED_A0}?index=0")
            ),
            mine
        );
    }
}

/// What the wallet answers for the card is what the legacy writes: byte for byte, against
/// files made by the legacy's own functions under CPython
/// (`tests/files-of-the-legacy/`, and its README).
#[cfg(test)]
mod files_of_the_legacy {
    use super::*;

    /// The test mnemonic of the spec: public test material.
    const WORDS: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

    #[test]
    fn the_files_are_the_legacy_s() {
        let mut crypto = RealCrypto::new(Network::Regtest);
        crypto.load_words(WORDS).expect("loaded");
        let of = |what: Saved| crypto.saved(what, "regtest").expect("the file");
        assert_eq!(of(Saved::WalletDescriptor { wallet: "Default" }), include_str!("../tests/files-of-the-legacy/Default.json"));
        assert_eq!(of(Saved::AccountKeys { format: "specter-diy", account: 0 }), include_str!("../tests/files-of-the-legacy/specter-diy-73c5da0a-0-all.txt"));
        assert_eq!(of(Saved::AccountKeys { format: "ckcc", account: 0 }), include_str!("../tests/files-of-the-legacy/ckcc-73c5da0a-0-all.json"));
        assert_eq!(of(Saved::Bip85Mnemonic { words: 12, index: 1 }), include_str!("../tests/files-of-the-legacy/bip85-73c5da0a-mnemonic-12-1.txt"));
        assert_eq!(of(Saved::Bip85Wif { index: 1 }), include_str!("../tests/files-of-the-legacy/bip85-73c5da0a-wif-1.txt"));
        assert_eq!(of(Saved::Bip85Xprv { index: 1 }), include_str!("../tests/files-of-the-legacy/bip85-73c5da0a-xprv-1.txt"));
        assert_eq!(of(Saved::Bip85Entropy { bytes: 32, index: 1 }), include_str!("../tests/files-of-the-legacy/bip85-73c5da0a-hex-32-1.txt"));
        // the words of the device are the file of the mnemonic in plaintext
        assert_eq!(crypto.phrase().expect("the words"), include_str!("../tests/files-of-the-legacy/abandon.txt"));
        // without a key nothing is made
        let empty = RealCrypto::new(Network::Regtest);
        assert!(empty.saved(Saved::WalletDescriptor { wallet: "Default" }, "regtest").is_err());
    }

    /// The file of one key is the text of the screen of the legacy: the origin, then the key
    /// in the version SLIP-132 gives its account type (`vpub` for BIP-84 on testnet), not the
    /// plain `tpub` the `xpub` command answers.
    #[test]
    fn the_one_key_is_what_the_screen_of_the_legacy_shows() {
        let mut crypto = RealCrypto::new(Network::Regtest);
        crypto.load_words(WORDS).expect("loaded");
        let file = crypto.saved(Saved::SingleKey { derivation: "m/84h/1h/0h" }, "regtest").expect("the file");
        assert_eq!(file, include_str!("../tests/files-of-the-legacy/73c5da0a-84h-1h-0h.txt"));
        assert!(file.starts_with("[73c5da0a/84h/1h/0h]vpub"), "{file}");
        // the plain key is what the host reads, and it is not what the card holds
        let plain = crypto.answer("xpub", "m/84h/1h/0h", "regtest").expect("the key");
        assert!(plain.starts_with("tpub") && !file.contains(&plain));
        // a trailing slash is the legacy's too (`derivation.rstrip("/")`)
        assert_eq!(crypto.saved(Saved::SingleKey { derivation: "m/84h/1h/0h/" }, "regtest").expect("the file"), file);
    }
}
