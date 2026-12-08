//! The wallet of the device behind the model's [`Crypto`] seam, on `specte-wallet`: what
//! the recorded answers of the spec stand in for, done for real.
//!
//! One key: the root of a BIP-39 mnemonic, loaded from words that were typed, recovered
//! or imported, or made from an [`Entropy`] source. While it is loaded the device holds
//! the words (the export shows them) and the master blinding key of SLIP-77; `unload`
//! wipes the key. With the key comes the wallet the legacy makes on its first start,
//! `Default`: `wpkh` at `m/84h/<coin>/0h`. A wallet the host adds is a name and a
//! descriptor, and everything lives in memory for the session: nothing is stored.
//!
//! What this build refuses rather than fakes: a key from storage (`load_kept`), a wallet
//! made on the device, the screens that show an address of the device's own (`showaddr`,
//! `verify_address`), Liquid (`addasset`, `dumpassets`) and taproot.
//!
//! The lines of error are those of the line protocol, `error: <class>: <what>`, with the
//! name of the legacy exception the wallet crate reports for the same mistake.

#![cfg_attr(not(feature = "std"), no_std)]
extern crate alloc;

mod base64;
mod message;
mod sign;

use alloc::boxed::Box;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;

use bip39::{Language, Mnemonic};
use bitcoin::hex::{Case, DisplayHex};
use specte_model::{Crypto, Review, Sighash};
use specte_wallet::descriptor::Descriptor;
use specte_wallet::path::{self, HARDENED};
use specte_wallet::{mnemonic, HdKey};
use zeroize::Zeroizing;

/// The network a wallet is on, as the wallet crate names them.
pub use specte_wallet::network::Network;

/// The line of a refusal: the class of the legacy exception, and what was found.
pub fn refused(class: &str, what: impl AsRef<str>) -> String {
    format!("error: {}: {}", class, what.as_ref())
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
        let seed = Zeroizing::new(
            mnemonic::to_seed(words, "").map_err(|e| refused(e.class(), "Invalid mnemonic"))?,
        );
        let root =
            HdKey::from_seed(&seed[..]).map_err(|e| refused(e.class(), "Invalid mnemonic"))?;
        let fingerprint = root
            .my_fingerprint()
            .map_err(|e| refused(e.class(), "Invalid mnemonic"))?;
        Ok(Loaded {
            root,
            fingerprint,
            words: Zeroizing::new(words.to_string()),
            blinding: Zeroizing::new(message::master_blinding_key(&seed[..])),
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

    /// The key at a derivation path.
    pub fn derive(&self, derivation: &[u32]) -> Result<HdKey, specte_wallet::Error> {
        self.root.derive(derivation)
    }

    /// The master blinding key of SLIP-77.
    pub fn blinding(&self) -> [u8; 32] {
        *self.blinding
    }
}

/// A wallet of the device: a name and the descriptor its addresses derive from.
struct Wallet {
    name: String,
    descriptor: Descriptor,
}

/// The wallet of the device: one key, the wallets made from it or added by the host, on
/// the network the device is on.
pub struct RealCrypto {
    network: Network,
    key: Option<Loaded>,
    wallets: Vec<Wallet>,
    pending: Option<sign::Pending>,
    entropy: Option<Box<dyn Entropy + Send>>,
}

impl RealCrypto {
    /// The wallet on a network, without a source of entropy: a new key is refused until
    /// one is given with [`Self::with_entropy`].
    pub fn new(network: Network) -> Self {
        RealCrypto {
            network,
            key: None,
            wallets: Vec::new(),
            pending: None,
            entropy: None,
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

    /// The names of the wallets, in the order the device lists them.
    pub fn wallets(&self) -> Vec<String> {
        self.wallets
            .iter()
            .map(|wallet| wallet.name.clone())
            .collect()
    }

    /// The key loaded, as [`Crypto::load_mnemonic`] loads it.
    pub fn load_words(&mut self, words: &str) -> Result<(), String> {
        let key = Loaded::load(words)?;
        let wallet = default_wallet(&key, self.network)?;
        self.wallets = vec![wallet];
        self.key = Some(key);
        self.pending = None;
        Ok(())
    }

    /// The loaded key, or the refusal of the legacy for a device without one.
    pub fn key(&self) -> Result<&Loaded, String> {
        self.key
            .as_ref()
            .ok_or_else(|| refused("AppError", "Device is locked"))
    }

    /// The network a request names, and the device's own when it names none.
    fn network_of(&self, name: &str) -> Network {
        Network::from_name(name).unwrap_or(self.network)
    }

    /// The account key at a path, as the legacy `xpub` command answers it: the public
    /// extended key, with the version of the network.
    fn xpub(&self, args: &str, network: Network) -> Result<String, String> {
        let version = network
            .version("xpub")
            .ok_or_else(|| refused("WalletError", "Unknown network"))?;
        Ok(self
            .key()?
            .root
            .derive(
                &path::parse(args)
                    .map_err(|_| refused("ValueError", format!("Invalid path: \"{args}\"")))?,
            )
            .and_then(|key| key.to_public())
            .and_then(|key| key.with_version(version).to_base58(None))
            .map_err(|e| refused(e.class(), "Derivation failed"))?)
    }

    /// The bytes of entropy the legacy `getrandom` command answers: the count asked for,
    /// 32 by default and at most 1000, in lowercase hex.
    fn random(&self, args: &str) -> Result<String, String> {
        let count = match args.trim() {
            "" => 32,
            text => text
                .parse::<i64>()
                .map_err(|_| refused("ValueError", "not a number"))?,
        };
        if count < 0 {
            return Err(refused(
                "AppError",
                format!("Seriously? {count} bytes? No..."),
            ));
        }
        if count > 1000 {
            return Err(refused("AppError", "Sorry, 1k bytes max."));
        }
        let mut bytes = Zeroizing::new(vec![0u8; count as usize]);
        if !self
            .entropy
            .as_ref()
            .is_some_and(|source| source.fill(&mut bytes))
        {
            return Err(refused("AppError", "Device has no source of entropy"));
        }
        Ok(bytes.to_hex_string(Case::Lower))
    }

    /// The descriptor of a wallet the host sends, read as the legacy `parse_wallet` reads
    /// it: not twice the same.
    fn read_wallet(&self, descriptor: &str) -> Result<Descriptor, String> {
        let descriptor = Descriptor::parse_wallet(descriptor)
            .map_err(|_| refused("WalletError", "Can't parse descriptor"))?;
        if self
            .wallets
            .iter()
            .any(|wallet| wallet.descriptor.to_string() == descriptor.to_string())
        {
            return Err(refused(
                "WalletError",
                "Wallet with this descriptor already exists",
            ));
        }
        Ok(descriptor)
    }

    /// Whether the wallet may be added: the descriptor parses, is new, and has its keys
    /// on the network of the device.
    fn admit(&self, descriptor: &Descriptor) -> Result<(), String> {
        if self
            .wallets
            .iter()
            .any(|wallet| wallet.descriptor.to_string() == descriptor.to_string())
        {
            return Err(refused(
                "WalletError",
                "Wallet with this descriptor already exists",
            ));
        }
        if !descriptor.check_network(self.network) {
            return Err(refused(
                "WalletError",
                format!(
                    "Some keys don't belong to the {} network!",
                    self.network.name()
                ),
            ));
        }
        Ok(())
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
                    &key.root.derive(&origin.derivation)
                }
                Some(_) => continue,
                None => &Ok(key.root.clone()),
            };
            let Ok(mine) = mine.as_ref().map(HdKey::to_public) else {
                continue;
            };
            let Ok(mine) = mine
                .as_ref()
                .map(|mine| mine.with_version(theirs.version()))
                .map(|k| k.to_base58(None))
            else {
                continue;
            };
            if mine.as_deref() == Ok(extended) {
                return Ok(true);
            }
        }
        Ok(false)
    }
}

/// The wallet the legacy makes with a new key (`create_default_wallet`): `wpkh` at
/// `m/84h/<coin>/0h`, with the account key in the version of the network.
fn default_wallet(key: &Loaded, network: Network) -> Result<Wallet, String> {
    let derivation = [
        84 + HARDENED,
        network.bip32_coin_type() + HARDENED,
        HARDENED,
    ];
    let xpub = key
        .root
        .derive(&derivation)
        .and_then(|key| key.to_public())
        .and_then(|key| {
            key.with_version(
                network
                    .version("xpub")
                    .ok_or(specte_wallet::Error::WalletError)?,
            )
            .to_base58(None)
        })
        .map_err(|e| refused(e.class(), "Derivation failed"))?;
    let text = format!(
        "wpkh([{}]{}/{{0,1}}/*)",
        path::with_fingerprint(key.fingerprint, &derivation),
        xpub
    );
    let descriptor =
        Descriptor::parse_wallet(&text).map_err(|e| refused(e.class(), "Invalid descriptor"))?;
    Ok(Wallet {
        name: String::from("Default"),
        descriptor,
    })
}

impl Crypto for RealCrypto {
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        match command {
            "fingerprint" => Ok(self.key()?.fingerprint_text()),
            "xpub" => self.xpub(args, self.network_of(network)),
            "getrandom" => self.random(args),
            "listwallets" => Ok(format!(
                "[{}]",
                self.wallets()
                    .iter()
                    .map(|name| format!("\"{}\"", name.replace('\\', "\\\\").replace('"', "\\\"")))
                    .collect::<Vec<_>>()
                    .join(", ")
            )),
            // the requests with a screen the model opens itself, and those of another build
            "signmessage" | "slip77" => Err(refused(
                "AppError",
                "the device asks before it answers this",
            )),
            "showaddr" | "verify_address" | "set_mnemonic" | "backup" | "addasset"
            | "dumpassets" => Err(refused("AppError", "not in this build")),
            _ => Err(refused(
                "HostError",
                "Can't find matching app for this request",
            )),
        }
    }

    fn sign_message(&self, request: &str, _network: &str) -> Result<String, String> {
        message::sign_message(self.key()?, request)
    }

    fn slip77(&self) -> Result<String, String> {
        message::blinding_wif(self.key()?, self.network)
    }

    fn check_wallet(&self, _name: &str, descriptor: &str) -> Result<bool, String> {
        let parsed = self.read_wallet(descriptor)?;
        self.admit(&parsed)?;
        self.owns(&parsed)
    }

    fn add_wallet(&mut self, name: &str, descriptor: &str) -> Result<(), String> {
        if descriptor.is_empty() {
            return Err(refused(
                "WalletError",
                "A wallet made on the device is not in this build: add it from the host",
            ));
        }
        let parsed = self.read_wallet(descriptor)?;
        self.admit(&parsed)?;
        let name = if name.is_empty() { "Imported" } else { name };
        self.wallets.push(Wallet {
            name: String::from(name),
            descriptor: parsed,
        });
        Ok(())
    }

    fn rename_wallet(&mut self, from: &str, to: &str) {
        if let Some(wallet) = self.wallets.iter_mut().find(|wallet| wallet.name == from) {
            wallet.name = String::from(to);
        }
    }

    fn remove_wallet(&mut self, name: &str) {
        self.wallets.retain(|wallet| wallet.name != name);
    }

    fn generate(&mut self, words: usize) -> Result<String, String> {
        // 32 bits of entropy for every three words, and only the counts of BIP-39
        if words % 3 != 0 || !(12..=24).contains(&words) {
            return Err(refused("KeyStoreError", "Invalid mnemonic length"));
        }
        let mut entropy = Zeroizing::new(vec![0u8; words * 4 / 3]);
        if !self
            .entropy
            .as_ref()
            .is_some_and(|source| source.fill(&mut entropy))
        {
            return Err(refused("AppError", "Device has no source of entropy"));
        }
        let mnemonic = Mnemonic::from_entropy_in(Language::English, &entropy)
            .map_err(|e| refused("KeyStoreError", e.to_string()))?;
        Ok(mnemonic.to_string())
    }

    fn phrase(&self) -> Result<String, String> {
        Ok(self.key()?.words.to_string())
    }

    fn load_mnemonic(&mut self, words: &str) -> Result<(), String> {
        self.load_words(words)
    }

    fn load_kept(&mut self, _from: &str) -> Result<(), String> {
        Err(refused(
            "AppError",
            "No storage on this device: load the key from words",
        ))
    }

    fn unload(&mut self) {
        self.key = None;
        self.wallets.clear();
        self.pending = None;
    }

    fn review(&mut self, psbt: &str, network: &str) -> Result<Review, String> {
        self.key()?;
        let (review, pending) = sign::review(&self.wallets, self.network_of(network), psbt)?;
        self.pending = Some(pending);
        Ok(review)
    }

    fn sign(&mut self, sighash: Sighash) -> Result<String, String> {
        let Some(pending) = self.pending.take() else {
            return Err(refused("AppError", "Nothing to sign"));
        };
        sign::sign(self.key()?, &self.wallets, pending, sighash)
    }

    fn cancel(&mut self) {
        self.pending = None;
    }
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

    /// Without a key everything that needs one is the refusal of the legacy for a device
    /// that is locked.
    #[test]
    fn without_a_key_nothing_of_the_key_is_answered() {
        let crypto = RealCrypto::new(Network::Regtest);
        assert_eq!(
            said(crypto.answer("fingerprint", "", "")),
            err("error: AppError: Device is locked")
        );
        assert_eq!(
            said(crypto.answer("xpub", "m", "")),
            err("error: AppError: Device is locked")
        );
        assert_eq!(
            said(crypto.phrase()),
            err("error: AppError: Device is locked")
        );
        assert_eq!(said(crypto.answer("listwallets", "", "")), ok("[]"));
    }

    /// A mnemonic the device cannot make a key of is refused, and changes nothing.
    #[test]
    fn an_invalid_mnemonic_is_refused() {
        let mut crypto = RealCrypto::new(Network::Regtest);
        assert_eq!(
            said(crypto.load_words("abandon abandon").map(|_| "")),
            err("error: KeyStoreError: Invalid mnemonic")
        );
        assert!(!crypto.has_key());
        assert!(crypto.wallets().is_empty());
        crypto.load_words(WORDS).expect("loaded");
        let before = crypto.wallets();
        assert_eq!(
            said(crypto.load_words("abandon abandon about about").map(|_| "")),
            err("error: KeyStoreError: Invalid mnemonic")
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

    /// A new key has the count BIP-39 knows, and needs a source that gives; entropy of
    /// zeroes is the test mnemonic of the spec.
    #[test]
    fn a_new_key_needs_a_source_and_a_count_of_bip39() {
        let mut crypto = RealCrypto::new(Network::Regtest);
        assert_eq!(
            said(crypto.generate(12)),
            err("error: AppError: Device has no source of entropy")
        );
        let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(Dry));
        assert_eq!(
            said(crypto.generate(12)),
            err("error: AppError: Device has no source of entropy")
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
                err("error: KeyStoreError: Invalid mnemonic length"),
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
        let main = crypto.answer("xpub", "m/44h/1h/0h", "main").expect("xpub");
        assert!(main.starts_with("xpub6") && main.len() == 111, "{main}");
        assert_eq!(
            said(crypto.answer("xpub", "m/44x", "regtest")),
            err("error: ValueError: Invalid path: \"m/44x\"")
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
            err("error: AppError: Seriously? -1 bytes? No...")
        );
        assert_eq!(
            said(crypto.answer("getrandom", "1001", "")),
            err("error: AppError: Sorry, 1k bytes max.")
        );
        assert_eq!(
            said(crypto.answer("getrandom", "lots", "")),
            err("error: ValueError: not a number")
        );
        assert_eq!(
            said(RealCrypto::new(Network::Regtest).answer("getrandom", "", "")),
            err("error: AppError: Device has no source of entropy")
        );
    }

    /// What has a screen the model opens is not answered from the table; what is of
    /// another build is refused by name; what no app knows is the legacy's own refusal.
    #[test]
    fn the_requests_outside_the_table_are_refused() {
        let crypto = loaded(Network::Regtest);
        for command in ["signmessage", "slip77"] {
            assert_eq!(
                said(crypto.answer(command, "", "")),
                err("error: AppError: the device asks before it answers this"),
                "{command}"
            );
        }
        for command in [
            "showaddr",
            "verify_address",
            "set_mnemonic",
            "backup",
            "addasset",
            "dumpassets",
        ] {
            assert_eq!(
                said(crypto.answer(command, "", "")),
                err("error: AppError: not in this build"),
                "{command}"
            );
        }
        assert_eq!(
            said(crypto.answer("nonsense", "", "")),
            err("error: HostError: Can't find matching app for this request")
        );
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
                err("error: WalletError: Wallet with this descriptor already exists"),
                "{name}"
            );
            assert_eq!(
                crypto.add_wallet(name, again).unwrap_err(),
                "error: WalletError: Wallet with this descriptor already exists",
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
            err("error: WalletError: Can't parse descriptor")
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
            err("error: WalletError: Some keys don't belong to the regtest network!")
        );
        // a wallet made on the device is not of this build
        assert_eq!(crypto.add_wallet("Made", "").unwrap_err(), "error: WalletError: A wallet made on the device is not in this build: add it from the host");
        // rename and remove follow the names
        crypto.rename_wallet("Legacy", "Savings");
        assert_eq!(crypto.wallets(), ["Default", "Savings"]);
        crypto.rename_wallet("Nope", "Whatever");
        crypto.remove_wallet("Savings");
        assert_eq!(crypto.wallets(), ["Default"]);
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
            err("error: AppError: No storage on this device: load the key from words")
        );
        assert!(!crypto.has_key());
    }
}
