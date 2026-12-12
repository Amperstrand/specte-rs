//! No crate reads a descriptor as the legacy device writes it: the name before the last
//! `&`, the checksum comment, blanks, extended key versions `bitcoin::bip32` cannot
//! decode, a branch set of one, and one error type for every parse problem where the
//! device shows a class. No crate prints a descriptor the way the device prints it
//! either. So this module reads the keys the way the device does, gives `miniscript`
//! one plain descriptor per branch for the script and the derived keys, maps its
//! errors to the legacy classes, and prints what the device prints.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;

use bitcoin::hex::{Case, DisplayHex, FromHex};
use bitcoin::key::PublicKey;
use bitcoin::secp256k1::{Secp256k1, Signing, Verification};
use bitcoin::{Address, ScriptBuf};
use miniscript::descriptor::DescriptorType;
use miniscript::{Descriptor as ScriptDescriptor, DescriptorPublicKey};

use crate::{
    error::Error,
    key::{HdKey, Wif},
    network::Network,
    path::{self, KeyOrigin, HARDENED},
    slip132,
};

/// The descriptor forms the device carries.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    /// `pkh(key)`
    Pkh,
    /// `wpkh(key)`
    Wpkh,
    /// `sh(wpkh(key))`
    ShWpkh,
    /// `sh(multi(k, keys))` or `sh(sortedmulti(k, keys))`
    ShMulti,
    /// `wsh(multi(k, keys))` or `wsh(sortedmulti(k, keys))`
    WshMulti,
    /// `sh(wsh(multi(k, keys)))` or `sh(wsh(sortedmulti(k, keys)))`
    ShWshMulti,
}

/// A descriptor with its keys read the way the device reads them, and the text the
/// device prints for it.
#[derive(Clone)]
pub struct Descriptor {
    /// One descriptor per branch, as `miniscript` parsed it with the branch set replaced
    /// by its element: they give the script and the derived keys. Shorter than
    /// `num_branches` when the keys carry different numbers of branches.
    parsed: Vec<ScriptDescriptor<DescriptorPublicKey>>,
    keys: Vec<Key>,
    text: String,
    kind: Kind,
    /// Whether the multisig keys are sorted in the script.
    sorted: bool,
    threshold: Option<u32>,
    num_branches: usize,
}

/// One derived address of a descriptor.
#[derive(Clone, Debug)]
pub struct Derived {
    /// Output script of the address.
    pub script_pubkey: ScriptBuf,
    /// Witness script, for the `wsh` forms.
    pub witness_script: Option<ScriptBuf>,
    /// Redeem script, for the `sh` forms.
    pub redeem_script: Option<ScriptBuf>,
    /// The derived descriptor as the device prints it.
    text: String,
}

/// What the legacy prints for the descriptor.
impl core::fmt::Display for Descriptor {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        f.write_str(&self.text)
    }
}

/// What the legacy prints for the derived descriptor.
impl core::fmt::Display for Derived {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        f.write_str(&self.text)
    }
}

impl Derived {
    /// The address of the derived output on a network.
    pub fn address(&self, network: Network) -> Result<Address, Error> {
        network.address(&self.script_pubkey)
    }
}

/// `add_checksum` of the legacy (f469-disco/libs/common/embit/src/embit/descriptor/
/// checksum.py:64-68): the descriptor up to a `#`, then `#` and the checksum of the Output
/// Script Descriptor (BIP-380), which is what the legacy's `checksum` computes there. The
/// checksum is the `miniscript` crate's; a character the checksum does not read is a
/// `DescriptorError`, as it is there.
pub fn add_checksum(descriptor: &str) -> Result<String, Error> {
    let descriptor = descriptor.split('#').next().unwrap_or("");
    let mut engine = miniscript::descriptor::checksum::Engine::new();
    engine.input(descriptor).map_err(|_| Error::DescriptorError)?;
    Ok(format!("{descriptor}#{}", engine.checksum()))
}

/// One key of a wallet as the legacy `get_key_dicts` lists it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct KeyDict {
    /// The key as the descriptor text names it.
    pub pubkey: String,
    /// The same key with the `xpub` (or `xprv`) version.
    pub canonical: String,
    /// The same key with the SLIP-132 version of the descriptor form.
    pub slip132: String,
    /// Whether the key is private.
    pub is_private: bool,
    /// Whether the key is the nothing-up-my-sleeve point the legacy uses for
    /// wallet policies (`ec.NUMS_PUBKEY`).
    pub is_nums: bool,
}

/// The BIP-341 nothing-up-my-sleeve point (`ec.NUMS_PUBKEY` of the legacy), compressed.
const NUMS: &str = "0250929b74c1a04954b78b4b6035e97a5e078a5a0f28ec96d547bfee9ace803ac0";

/// The base58 alphabet: every extended key is a run of exactly 111 of its characters.
const BASE58: &str = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";

/// The public key in hex, as the legacy prints a bare key: always compressed.
fn compressed(key: PublicKey) -> String {
    key.inner.serialize().to_hex_string(Case::Lower)
}

/// `text` with every extended key replaced by what `replace` returns for it. Keys are
/// found by their length alone, so paths and public keys are never taken for a key.
fn map_keys(text: &str, mut replace: impl FnMut(&HdKey, &str) -> Option<String>) -> String {
    let mut out = String::with_capacity(text.len());
    let mut run = String::new();
    for character in text.chars().chain(core::iter::once('\0')) {
        if BASE58.contains(character) {
            run.push(character);
            continue;
        }
        let replacement = if run.len() == 111 {
            HdKey::parse(&run).ok().and_then(|key| replace(&key, &run))
        } else {
            None
        };
        out.push_str(replacement.as_deref().unwrap_or(&run));
        run.clear();
        out.push(character);
    }
    out.pop();
    out
}

/// Branch sets in the form both the legacy and this module read: `{0,1}` becomes
/// `<0;1>`. A set left open stays as it is, for the key reader to refuse.
fn sets(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut rest = text;
    while let Some(at) = rest.find('{') {
        let Some(end) = rest[at + 1..].find('}') else {
            break;
        };
        out.push_str(&rest[..at]);
        out.push('<');
        let list = &rest[at + 1..at + 1 + end];
        if list.contains(';') {
            out.push_str(list);
        } else {
            out.push_str(&list.replace(',', ";"));
        }
        out.push('>');
        rest = &rest[at + 1 + end + 1..];
    }
    out.push_str(rest);
    out
}

/// What the legacy reads off the first bytes of a text (`Descriptor.from_string`).
struct Form<'a> {
    kind: Kind,
    /// Whether the text says `sortedmulti`.
    sorted: bool,
    /// `k` of a multisig.
    threshold: Option<u32>,
    /// The key arguments, as written.
    tokens: Vec<&'a str>,
}

/// The form of a text, `k` for a multisig, and the key arguments (`Descriptor.from_string`
/// of the legacy). Written here because `miniscript` has no notion of the device's
/// forms, nor of the legacy error classes: a text that starts with none of the forms is
/// a `ValueError`, so is a missing closing parenthesis, while anything else after the
/// last one is a `DescriptorError`. Whatever the legacy reads instead of a multisig
/// fails as a miniscript.
fn head(core: &str) -> Result<Form<'_>, Error> {
    let (kind, inner) = if let Some(inner) = core.strip_prefix("sh(wsh(") {
        (Kind::ShWshMulti, inner)
    } else if let Some(inner) = core.strip_prefix("sh(wpkh(") {
        (Kind::ShWpkh, inner)
    } else if let Some(inner) = core.strip_prefix("wsh(") {
        (Kind::WshMulti, inner)
    } else if let Some(inner) = core.strip_prefix("wpkh(") {
        (Kind::Wpkh, inner)
    } else if let Some(inner) = core.strip_prefix("sh(") {
        (Kind::ShMulti, inner)
    } else if let Some(inner) = core.strip_prefix("pkh(") {
        (Kind::Pkh, inner)
    } else if core.starts_with("tr(") {
        return Err(Error::OutOfSlice);
    } else {
        return Err(Error::ValueError);
    };
    let multisig = matches!(kind, Kind::ShMulti | Kind::WshMulti | Kind::ShWshMulti);
    let (sorted, inner) = if !multisig {
        (false, inner)
    } else if let Some(rest) = inner.strip_prefix("sortedmulti(") {
        (true, rest)
    } else if let Some(rest) = inner.strip_prefix("multi(") {
        (false, rest)
    } else {
        return Err(Error::MiniscriptError);
    };
    // The legacy reads up to the closing parenthesis of the innermost form, then expects
    // one more for every wrapper.
    let closers = match kind {
        Kind::Pkh | Kind::Wpkh => 1,
        Kind::ShWpkh | Kind::ShMulti | Kind::WshMulti => 2,
        Kind::ShWshMulti => 3,
    };
    let (body, mut rest) = inner.split_once(')').ok_or(Error::ValueError)?;
    for _ in 1..closers {
        rest = rest.strip_prefix(')').ok_or(Error::ValueError)?;
    }
    if !rest.is_empty() {
        return Err(Error::DescriptorError);
    }
    let mut parts = body.split(',');
    let threshold = if multisig {
        Some(
            parts
                .next()
                .unwrap_or("")
                .parse()
                .map_err(|_| Error::MiniscriptError)?,
        )
    } else {
        None
    };
    let tokens: Vec<&str> = parts.collect();
    if !multisig && tokens.len() != 1 {
        return Err(Error::ValueError);
    }
    Ok(Form {
        kind,
        sorted,
        threshold,
        tokens,
    })
}

/// The legacy error class of a `miniscript` parse error. Written here because
/// `miniscript` reports every parse problem as one error type, and the device shows the
/// class.
fn classify(error: &miniscript::Error) -> Error {
    let text = error.to_string();
    const KEY: [&str; 10] = [
        "xpub",
        "xprv",
        "tprv",
        "tpub",
        "base58",
        "version",
        "key too short",
        "checksum",
        "secret key",
        "private key",
    ];
    const SCRIPT: [&str; 3] = ["multi", "nknown", "threshold"];
    if KEY.iter().any(|word| text.contains(word)) {
        Error::HDError
    } else if SCRIPT.iter().any(|word| text.contains(word)) {
        Error::MiniscriptError
    } else {
        Error::DescriptorError
    }
}

/// The form of a parsed descriptor, when it is one the device carries. A `sh` or `wsh`
/// around anything but a multisig is `OutOfSlice`.
fn kind_of(parsed: &ScriptDescriptor<DescriptorPublicKey>) -> Result<Kind, Error> {
    Ok(match parsed.desc_type() {
        DescriptorType::Pkh => Kind::Pkh,
        DescriptorType::Wpkh => Kind::Wpkh,
        DescriptorType::ShWpkh => Kind::ShWpkh,
        DescriptorType::Sh | DescriptorType::ShSortedMulti => Kind::ShMulti,
        DescriptorType::Wsh | DescriptorType::WshSortedMulti => Kind::WshMulti,
        DescriptorType::ShWsh | DescriptorType::ShWshSortedMulti => Kind::ShWshMulti,
        _ => return Err(Error::OutOfSlice),
    })
}

/// The text parsed by `miniscript`, with the legacy error class of a failure and a
/// context of the caller. A descriptor of private keys comes back in its public form
/// (`Descriptor::parse_descriptor`).
fn parse_miniscript_with<C: Signing>(
    secp: &Secp256k1<C>,
    text: &str,
) -> Result<ScriptDescriptor<DescriptorPublicKey>, Error> {
    ScriptDescriptor::<DescriptorPublicKey>::parse_descriptor(secp, text)
        .map(|(parsed, _)| parsed)
        .map_err(|error| classify(&error))
}

/// The descriptor as the legacy prints it (`Descriptor.to_string`).
fn render(kind: Kind, sorted: bool, threshold: Option<u32>, keys: &[Key]) -> String {
    let listed: Vec<String> = keys.iter().map(Key::show).collect();
    let inner = match threshold {
        None => format!(
            "{}({})",
            if kind == Kind::Pkh { "pkh" } else { "wpkh" },
            listed.first().map(String::as_str).unwrap_or("")
        ),
        Some(threshold) => format!(
            "{}({threshold},{})",
            if sorted { "sortedmulti" } else { "multi" },
            listed.join(",")
        ),
    };
    match kind {
        Kind::Pkh | Kind::Wpkh => inner,
        Kind::ShWpkh | Kind::ShMulti => format!("sh({inner})"),
        Kind::WshMulti => format!("wsh({inner})"),
        Kind::ShWshMulti => format!("sh(wsh({inner}))"),
    }
}

/// One element of the derivation that may follow a key of a descriptor.
#[derive(Clone, Debug, PartialEq, Eq)]
enum Step {
    /// A fixed index.
    Fixed(u32),
    /// A set of branches, `<0;1>`: the branch is the position in the set.
    Set(Vec<Step>),
    /// The wildcard: the index of the address.
    Star,
}

impl Step {
    /// Whether the wildcard is this step, or one of a set.
    fn is_wildcard(&self) -> bool {
        match self {
            Step::Star => true,
            Step::Set(items) => items.iter().any(Step::is_wildcard),
            Step::Fixed(_) => false,
        }
    }

    /// One element as the legacy reads it (`AllowedDerivation.parse_element`): a set may
    /// not contain a set, and its items are read the same way.
    fn parse(element: &str, allow_hardened: bool, allow_set: bool) -> Result<Step, Error> {
        if element == "*" {
            return Ok(Step::Star);
        }
        let (close, split) = match element.as_bytes().first() {
            Some(b'{') => ('}', ','),
            Some(b'<') => ('>', ';'),
            _ => return index(element, allow_hardened).map(Step::Fixed),
        };
        if !element.ends_with(close) {
            return index(element, allow_hardened).map(Step::Fixed);
        }
        if element.len() < 2 {
            return Err(Error::IndexError);
        }
        if !allow_set {
            return Err(Error::ArgumentError);
        }
        let items = element[1..element.len() - 1]
            .split(split)
            .map(|item| Step::parse(item, allow_hardened, false))
            .collect::<Result<Vec<Step>, Error>>()?;
        Ok(Step::Set(items))
    }

    fn show(&self) -> String {
        fn text(index: u32) -> String {
            if index >= HARDENED {
                format!("{}h", index - HARDENED)
            } else {
                format!("{index}")
            }
        }
        match self {
            Step::Fixed(index) => text(*index),
            Step::Set(items) => format!(
                "<{}>",
                items.iter().map(Step::show).collect::<Vec<_>>().join(";")
            ),
            Step::Star => String::from("*"),
        }
    }
}

/// One index of a derivation as the legacy reads it: a hardened index only where
/// `allow_hardened` says, and below `2^31`. An empty index is an `IndexError`, a
/// non-number a `ValueError`.
fn index(item: &str, allow_hardened: bool) -> Result<u32, Error> {
    let Some(&last) = item.as_bytes().last() else {
        return Err(Error::IndexError);
    };
    let (body, hardened) = match last {
        b'h' | b'H' | b'\'' => (&item[..item.len() - 1], true),
        _ => (item, false),
    };
    if hardened && !allow_hardened {
        return Err(Error::ArgumentError);
    }
    if body.starts_with('-') {
        return Err(Error::ArgumentError);
    }
    let number: u32 = body.parse().map_err(|_| Error::ValueError)?;
    if number >= HARDENED {
        return Err(Error::ArgumentError);
    }
    Ok(if hardened { number + HARDENED } else { number })
}

/// The key itself.
#[derive(Clone, Debug)]
enum Material {
    /// An extended key with the version the text came with.
    Extended(HdKey),
    /// A public key in hex.
    PublicKey(PublicKey),
    /// A private key in WIF.
    Wif(Wif),
}

/// A key of a descriptor as the legacy keeps it: the key, where it comes from, and the
/// derivation that may follow it. Written here because no crate keeps an extended key
/// of a version `bitcoin::bip32` cannot decode, and none prints the derivation as the
/// device does.
#[derive(Clone, Debug)]
struct Key {
    material: Material,
    origin: Option<KeyOrigin>,
    /// The derivation that may follow the key; empty for none.
    steps: Vec<Step>,
}

impl Key {
    /// One key argument as the legacy reads it (`Key.read_from`): an optional origin
    /// `[fingerprint/path]`, the key, and an optional derivation.
    fn parse(token: &str) -> Result<Key, Error> {
        let (origin, rest) = match token.strip_prefix('[') {
            Some(rest) => {
                let end = rest.find(']').ok_or(Error::ArgumentError)?;
                (Some(path::parse_origin(&rest[..end])?), &rest[end + 1..])
            }
            None => (None, token),
        };
        let (text, derivation) = rest.split_once('/').unwrap_or((rest, ""));
        // The legacy reads a set up to its first closing bracket: one left open is
        // refused before the key is read.
        if let Some(at) = derivation.find(['<', '{']) {
            let close = if derivation.as_bytes()[at] == b'{' {
                '}'
            } else {
                '>'
            };
            if !derivation[at + 1..].contains(close) {
                return Err(Error::ArgumentError);
            }
        }
        let bytes = text.as_bytes();
        let material = if matches!(bytes.first(), Some(b'0'))
            && matches!(text.len(), 66 | 130)
            && matches!(&bytes[..2], b"02" | b"03" | b"04")
        {
            let raw = Vec::<u8>::from_hex(text).map_err(|_| Error::ValueError)?;
            Material::PublicKey(PublicKey::from_slice(&raw).map_err(|_| Error::ValueError)?)
        } else if matches!(bytes.get(1..4), Some(b"pub" | b"prv")) {
            Material::Extended(HdKey::parse(text)?)
        } else {
            Material::Wif(Wif::parse(text)?)
        };
        // Only an extended private key may be followed by hardened steps.
        let allow_hardened = matches!(&material, Material::Extended(key) if key.is_private());
        let mut steps = Vec::new();
        if !derivation.is_empty() {
            for element in derivation.split('/') {
                steps.push(Step::parse(element, allow_hardened, true)?);
            }
            let wildcards = steps.iter().filter(|step| step.is_wildcard()).count();
            let sets = steps
                .iter()
                .filter(|step| matches!(step, Step::Set(_)))
                .count();
            if wildcards > 1 || sets > 1 || !matches!(material, Material::Extended(_)) {
                return Err(Error::ArgumentError);
            }
        }
        Ok(Key {
            material,
            origin,
            steps,
        })
    }

    fn is_private(&self) -> bool {
        match &self.material {
            Material::Extended(key) => key.is_private(),
            Material::PublicKey(_) => false,
            Material::Wif(_) => true,
        }
    }

    /// The public key of the key, with a context of the caller.
    fn public_key_with<C: Signing>(&self, secp: &Secp256k1<C>) -> Result<PublicKey, Error> {
        match &self.material {
            Material::Extended(key) => key.public_key_with(secp),
            Material::PublicKey(key) => Ok(*key),
            Material::Wif(wif) => Ok(wif.public_key_with(secp)),
        }
    }

    fn is_nums_with<C: Signing>(&self, secp: &Secp256k1<C>) -> Result<bool, Error> {
        Ok(compressed(self.public_key_with(secp)?) == NUMS)
    }

    /// The key as the legacy prints it (`Key.to_string`).
    fn show(&self) -> String {
        let mut out = String::new();
        if let Some(origin) = &self.origin {
            out.push('[');
            out.push_str(&path::with_fingerprint(
                origin.fingerprint,
                &origin.derivation,
            ));
            out.push(']');
        }
        match &self.material {
            Material::Extended(key) => out.push_str(&key.to_base58(None).unwrap_or_default()),
            Material::PublicKey(key) => out.push_str(&compressed(*key)),
            Material::Wif(wif) => out.push_str(&wif.to_string()),
        }
        for step in &self.steps {
            out.push('/');
            out.push_str(&step.show());
        }
        out
    }

    /// The key with the branch set replaced by its element, for `miniscript`: it has
    /// no branch sets of its own.
    fn at_branch(&self, branch: u32) -> Result<Key, Error> {
        let steps = self
            .steps
            .iter()
            .map(|step| match step {
                Step::Set(items) => match items.get(branch as usize) {
                    Some(Step::Fixed(index)) => Ok(Step::Fixed(*index)),
                    _ => Err(Error::ArgumentError),
                },
                other => Ok(other.clone()),
            })
            .collect::<Result<Vec<Step>, Error>>()?;
        Ok(Key {
            material: self.material.clone(),
            origin: self.origin.clone(),
            steps,
        })
    }

    /// The number of branches the key carries (`Key.num_branches`).
    fn num_branches(&self) -> usize {
        self.steps
            .iter()
            .find_map(|step| match step {
                Step::Set(items) => Some(items.len()),
                _ => None,
            })
            .unwrap_or(1)
    }

    /// The concrete derivation of one address (`AllowedDerivation.fill`).
    fn fill(&self, index: u32, branch: u32) -> Result<Vec<u32>, Error> {
        if index >= HARDENED {
            return Err(Error::ArgumentError);
        }
        self.steps
            .iter()
            .map(|step| match step {
                Step::Fixed(fixed) => Ok(*fixed),
                Step::Star => Ok(index),
                Step::Set(items) => match items.get(branch as usize) {
                    Some(Step::Fixed(item)) => Ok(*item),
                    _ => Err(Error::ArgumentError),
                },
            })
            .collect()
    }

    /// The key of one address (`Key.derive`), with a context of the caller: one that
    /// signs and verifies, as the key may be either. The derived key, with the steps
    /// added to its origin.
    fn derive_with<C: Signing + Verification>(
        &self,
        index: u32,
        branch: u32,
        secp: &Secp256k1<C>,
    ) -> Result<Key, Error> {
        if self.steps.is_empty() {
            return Ok(self.clone());
        }
        let steps = self.fill(index, branch)?;
        let Material::Extended(key) = &self.material else {
            return Err(Error::ArgumentError);
        };
        let child = key.derive_with(&steps, secp)?;
        let origin = match &self.origin {
            Some(origin) => {
                let mut derivation = origin.derivation.clone();
                derivation.extend_from_slice(&steps);
                KeyOrigin {
                    fingerprint: origin.fingerprint,
                    derivation,
                }
            }
            None => {
                let fingerprint = if key.is_private() {
                    key.my_fingerprint_with(secp)?
                } else {
                    key.public_fingerprint()?
                };
                KeyOrigin {
                    fingerprint,
                    derivation: steps,
                }
            }
        };
        Ok(Key {
            material: Material::Extended(child),
            origin: Some(origin),
            steps: Vec::new(),
        })
    }

    /// The index and branch a derivation path selects on this key (`Key.check_derivation`),
    /// with a context of the caller.
    fn claim_with<C: Signing>(&self, secp: &Secp256k1<C>, claim: &KeyOrigin) -> Option<(u32, u32)> {
        let mut rest = None;
        if let Some(origin) = &self.origin {
            if origin.fingerprint == claim.fingerprint
                && claim.derivation.starts_with(&origin.derivation)
            {
                rest = Some(&claim.derivation[origin.derivation.len()..]);
            }
        }
        if let Material::Extended(key) = &self.material {
            if key.my_fingerprint_with(secp).ok() == Some(claim.fingerprint) {
                rest = Some(&claim.derivation[..]);
            }
        }
        let rest = rest?;
        if rest.len() != self.steps.len() {
            return None;
        }
        let mut index = None;
        let mut branch = 0;
        for (step, value) in self.steps.iter().zip(rest) {
            match step {
                Step::Fixed(fixed) if fixed == value => {}
                Step::Set(items) => {
                    branch = items
                        .iter()
                        .position(|item| matches!(item, Step::Fixed(found) if found == value))?
                        as u32
                }
                Step::Star => index = Some(*value),
                _ => return None,
            }
        }
        index.map(|index| (index, branch))
    }
}

/// How much of a wallet text is read before the descriptor itself is parsed.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reading {
    /// `Descriptor.from_string` of the legacy: the text as it is, a checksum comment allowed.
    Strict,
    /// `Wallet.from_descriptor` of the legacy firmware: checksum comment and blanks
    /// ignored, the default derivation added.
    Wallet,
    /// The same call in the legacy's host test setup: checksum comment and blanks
    /// ignored, no default derivation.
    Native,
}

impl Descriptor {
    /// `Descriptor.from_string` of the legacy: the text as it is, a checksum comment allowed.
    pub fn parse(text: &str) -> Result<Descriptor, Error> {
        Descriptor::read(text, Reading::Strict)
    }

    /// The same, with a context of the caller.
    pub fn parse_with<C: Signing>(secp: &Secp256k1<C>, text: &str) -> Result<Descriptor, Error> {
        Descriptor::read_with(secp, text, Reading::Strict)
    }

    /// `Wallet.from_descriptor` of the legacy firmware: checksum comment and blanks
    /// ignored, and the default derivation `/<0;1>/*` added when every key is an extended
    /// key without one.
    pub fn parse_wallet(text: &str) -> Result<Descriptor, Error> {
        Descriptor::read(text, Reading::Wallet)
    }

    /// The same, with a context of the caller.
    pub fn parse_wallet_with<C: Signing>(
        secp: &Secp256k1<C>,
        text: &str,
    ) -> Result<Descriptor, Error> {
        Descriptor::read_with(secp, text, Reading::Wallet)
    }

    /// The text read the given way.
    pub fn read(raw: &str, reading: Reading) -> Result<Descriptor, Error> {
        Descriptor::read_with(&Secp256k1::signing_only(), raw, reading)
    }

    /// The text read the given way, with a context of the caller.
    pub fn read_with<C: Signing>(
        secp: &Secp256k1<C>,
        raw: &str,
        reading: Reading,
    ) -> Result<Descriptor, Error> {
        let text = sets(&match reading {
            Reading::Strict => String::from(raw),
            _ => raw.split('#').next().unwrap_or("").replace(' ', ""),
        });
        // The legacy reads a trailing `#...` as a checksum comment, whatever it says.
        let form = head(text.split('#').next().unwrap_or(""))?;
        let mut keys = form
            .tokens
            .iter()
            .map(|token| Key::parse(token))
            .collect::<Result<Vec<Key>, Error>>()?;
        // `k` of the multisig must count at least one key and at most all of them.
        if let Some(threshold) = form.threshold {
            if threshold < 1 || threshold as usize > keys.len() {
                return Err(Error::MiniscriptError);
            }
        }
        // The default derivation of the legacy, `/<0;1>/*`: added when every key is an
        // extended key without one.
        let plain = keys
            .iter()
            .all(|key| matches!(key.material, Material::Extended(_)) && key.steps.is_empty());
        if plain && reading == Reading::Wallet {
            for key in &mut keys {
                key.steps = vec![Step::Set(vec![Step::Fixed(0), Step::Fixed(1)]), Step::Star];
            }
        }
        let num_branches = keys.iter().map(Key::num_branches).max().unwrap_or(1);
        // One descriptor per branch, in the text `miniscript` reads: versions it knows,
        // and the branch set replaced by its element. A key with fewer branches than
        // another ends the list.
        let mut parsed = Vec::new();
        for branch in 0..num_branches {
            let shown: Result<Vec<Key>, Error> = keys
                .iter()
                .map(|key| key.at_branch(branch as u32))
                .collect();
            let Ok(shown) = shown else {
                break;
            };
            let single = render(form.kind, form.sorted, form.threshold, &shown);
            let single = map_keys(&single, |key, _| {
                let standard = slip132::standard(key.version())
                    .filter(|standard| *standard != key.version())?;
                key.with_version(standard).to_base58(None).ok()
            });
            parsed.push(parse_miniscript_with(secp, &single)?);
        }
        let Some(first) = parsed.first() else {
            return Err(Error::OutOfSlice);
        };
        if kind_of(first)? != form.kind {
            return Err(Error::OutOfSlice);
        }
        let sorted = matches!(
            first.desc_type(),
            DescriptorType::ShSortedMulti
                | DescriptorType::WshSortedMulti
                | DescriptorType::ShWshSortedMulti
        );
        let text = render(form.kind, sorted, form.threshold, &keys);
        Ok(Descriptor {
            parsed,
            keys,
            text,
            kind: form.kind,
            sorted,
            threshold: form.threshold,
            num_branches,
        })
    }

    /// The form of the descriptor.
    pub fn kind(&self) -> Kind {
        self.kind
    }

    /// Whether the descriptor is a multisig.
    pub fn is_multisig(&self) -> bool {
        self.threshold.is_some()
    }

    /// Whether the multisig keys are sorted in the script.
    pub fn is_sorted(&self) -> bool {
        self.sorted
    }

    /// `k` of a `k`-of-`n` multisig.
    pub fn threshold(&self) -> Option<u32> {
        self.threshold
    }

    /// What the legacy says of the wallet in a line (`Wallet.policy`): the class of
    /// its script, then `single key`, or `k of n multisig`, with ` (sorted)` where the
    /// keys are sorted in the script. Measured on the legacy simulator for the three
    /// single-key classes; the multisig line is the text of embit's `brief_policy`.
    pub fn policy(&self) -> String {
        let class = match self.kind {
            Kind::Pkh | Kind::ShMulti => "Legacy",
            Kind::Wpkh | Kind::WshMulti => "Native Segwit",
            Kind::ShWpkh | Kind::ShWshMulti => "Nested Segwit",
        };
        match self.threshold {
            Some(k) => format!(
                "{class}, {k} of {} multisig{}",
                self.keys.len(),
                if self.sorted { " (sorted)" } else { "" }
            ),
            None => format!("{class}, single key"),
        }
    }

    /// The number of address branches the descriptor derives (`{0,1}` gives two).
    pub fn num_branches(&self) -> usize {
        self.num_branches
    }

    /// `str(self.descriptor.branch(index))` of the legacy (`Descriptor.branch`,
    /// f469-disco/libs/common/embit/src/embit/descriptor/descriptor.py:67-86): the
    /// descriptor with the branch set of every key replaced by its element `index`. A
    /// key that has no such branch is an `ArgumentError`.
    pub fn branch(&self, index: u32) -> Result<String, Error> {
        let shown = self.keys.iter().map(|key| key.at_branch(index)).collect::<Result<Vec<Key>, Error>>()?;
        Ok(render(self.kind, self.sorted, self.threshold, &shown))
    }

    /// Whether any key of the descriptor is private.
    pub fn has_private_keys(&self) -> bool {
        self.keys.iter().any(Key::is_private)
    }

    /// Whether the device holds no key of the wallet.
    pub fn is_watchonly(&self) -> bool {
        !self.has_private_keys()
    }

    /// The keys as the legacy prints them.
    pub fn keys(&self) -> Vec<String> {
        self.keys.iter().map(Key::show).collect()
    }

    /// The keys as the legacy `get_key_dicts` lists them for a network, with the version
    /// of the descriptor form: `ypub` for `sh(wpkh)`, `zpub` for `wpkh`, `Ypub` for
    /// `sh(wsh(multi))`, `Zpub` for `wsh(multi)`, `xpub` for `pkh` and `sh(multi)`.
    pub fn key_dicts(&self, network: Network) -> Vec<KeyDict> {
        self.key_dicts_with(&Secp256k1::signing_only(), network)
    }

    /// The same, with a context of the caller.
    pub fn key_dicts_with<C: Signing>(
        &self,
        secp: &Secp256k1<C>,
        network: Network,
    ) -> Vec<KeyDict> {
        let name = match self.kind {
            Kind::Pkh | Kind::ShMulti => "xpub",
            Kind::Wpkh => "zpub",
            Kind::ShWpkh => "ypub",
            Kind::WshMulti => "Zpub",
            Kind::ShWshMulti => "Ypub",
        };
        let with = |text: &str, name: &str| {
            map_keys(text, |key, _| {
                let name = if key.is_private() {
                    format!("{}prv", &name[..1])
                } else {
                    String::from(name)
                };
                key.with_version(slip132::version(network, &name)?)
                    .to_base58(None)
                    .ok()
            })
        };
        self.keys
            .iter()
            .map(|key| {
                let pubkey = key.show();
                let is_private = key.is_private();
                KeyDict {
                    canonical: with(&pubkey, "xpub"),
                    slip132: with(&pubkey, name),
                    pubkey,
                    is_private,
                    is_nums: key.is_nums_with(secp).unwrap_or(false),
                }
            })
            .collect()
    }

    /// `Wallet.parse` of the legacy: `name&descriptor`, the name being everything before
    /// the last `&` (`Untitled` when there is none).
    pub fn parse_named(text: &str, reading: Reading) -> Result<(String, Descriptor), Error> {
        Descriptor::parse_named_with(&Secp256k1::signing_only(), text, reading)
    }

    /// The same, with a context of the caller.
    pub fn parse_named_with<C: Signing>(
        secp: &Secp256k1<C>,
        text: &str,
        reading: Reading,
    ) -> Result<(String, Descriptor), Error> {
        let (name, text) = match text.rfind('&') {
            Some(at) => (String::from(&text[..at]), &text[at + 1..]),
            None => (String::from("Untitled"), text),
        };
        Ok((name, Descriptor::read_with(secp, text, reading)?))
    }

    /// Whether every key belongs to a network (`Descriptor.check_network` of the legacy):
    /// the version of every extended key and the prefix of every WIF key must be one
    /// the network lists.
    pub fn check_network(&self, network: Network) -> bool {
        self.keys.iter().all(|key| match &key.material {
            Material::Extended(key) => slip132::name(network, key.version()).is_some(),
            Material::Wif(wif) => wif.prefix == network.wif_prefix(),
            Material::PublicKey(_) => true,
        })
    }

    /// The output at an index of a branch, as the legacy `Descriptor.derive` derives it:
    /// a branch beyond the set of a key fails on that key (`ArgumentError`), and so does
    /// a hardened index where a key has a wildcard.
    pub fn derive(&self, index: u32, branch: u32) -> Result<Derived, Error> {
        self.derive_with(index, branch, &Secp256k1::new())
    }

    /// The output at an index of a branch, with a context of the caller (one that signs
    /// and verifies when a key is private).
    pub fn derive_with<C: Signing + Verification>(
        &self,
        index: u32,
        branch: u32,
        secp: &Secp256k1<C>,
    ) -> Result<Derived, Error> {
        let keys = self
            .keys
            .iter()
            .map(|key| key.derive_with(index, branch, secp))
            .collect::<Result<Vec<Key>, Error>>()?;
        self.derived(index, branch, keys, secp)
    }

    /// The script of the output from the keys derived for it.
    fn derived<C: Verification>(
        &self,
        index: u32,
        branch: u32,
        keys: Vec<Key>,
        secp: &Secp256k1<C>,
    ) -> Result<Derived, Error> {
        // The branch is one of every key with a set at this point (a key with fewer
        // branches than another failed above), and no key has a set when none was
        // built for it: the legacy ignores the branch there.
        let descriptor = self
            .parsed
            .get(branch as usize)
            .or_else(|| self.parsed.first())
            .ok_or(Error::ArgumentError)?
            .derived_descriptor(secp, index)
            .map_err(|_| Error::ArgumentError)?;
        let explicit = descriptor
            .explicit_script()
            .map_err(|_| Error::WalletError)?;
        let (witness_script, redeem_script) = match self.kind {
            Kind::WshMulti => (Some(explicit), None),
            // The redeem script of the P2SH output is the P2WSH of the witness script.
            Kind::ShWshMulti => (Some(explicit.clone()), Some(explicit.to_p2wsh())),
            Kind::ShMulti | Kind::ShWpkh => (None, Some(explicit)),
            Kind::Pkh | Kind::Wpkh => (None, None),
        };
        Ok(Derived {
            script_pubkey: descriptor.script_pubkey(),
            witness_script,
            redeem_script,
            text: render(self.kind, self.sorted, self.threshold, &keys),
        })
    }

    /// The output at an index of a branch, as the legacy `Wallet.get_descriptor` derives
    /// it: the branch must be one of the descriptor and the index must not be hardened
    /// (`WalletError`), then what `derive` gives.
    pub fn address(&self, index: u32, branch: u32) -> Result<Derived, Error> {
        if branch as usize >= self.num_branches || index >= HARDENED {
            return Err(Error::WalletError);
        }
        self.derive(index, branch)
    }

    /// The output at an index of a branch with the checks of `address`, with a context of
    /// the caller.
    pub fn address_with<C: Signing + Verification>(
        &self,
        secp: &Secp256k1<C>,
        index: u32,
        branch: u32,
    ) -> Result<Derived, Error> {
        if branch as usize >= self.num_branches || index >= HARDENED {
            return Err(Error::WalletError);
        }
        self.derive_with(index, branch, secp)
    }

    /// The index and branch a full derivation path selects (`Descriptor.check_derivation`
    /// of the legacy). `None` when the path is not one of this descriptor, or stops
    /// before its wildcard.
    pub fn check_derivation(&self, fingerprint: [u8; 4], derivation: &[u32]) -> Option<(u32, u32)> {
        self.check_derivation_with(&Secp256k1::signing_only(), fingerprint, derivation)
    }

    /// The same, with a context of the caller.
    pub fn check_derivation_with<C: Signing>(
        &self,
        secp: &Secp256k1<C>,
        fingerprint: [u8; 4],
        derivation: &[u32],
    ) -> Option<(u32, u32)> {
        let claim = KeyOrigin {
            fingerprint,
            derivation: derivation.to_vec(),
        };
        self.keys
            .iter()
            .find_map(|key| key.claim_with(secp, &claim))
    }

    /// The fingerprints a derivation of this wallet's seed can name: the origin of each
    /// of its keys, and each extended key itself. A derivation with one of them that
    /// `check_derivation` does not place names a key of the seed outside the descriptor.
    pub fn root_fingerprints(&self) -> Vec<[u8; 4]> {
        self.root_fingerprints_with(&Secp256k1::signing_only())
    }

    /// The same, with a context of the caller.
    pub fn root_fingerprints_with<C: Signing>(&self, secp: &Secp256k1<C>) -> Vec<[u8; 4]> {
        let mut roots: Vec<[u8; 4]> = Vec::new();
        let mut add = |fingerprint: [u8; 4]| {
            if !roots.contains(&fingerprint) {
                roots.push(fingerprint);
            }
        };
        for key in &self.keys {
            if let Some(origin) = &key.origin {
                add(origin.fingerprint);
            }
            if let Material::Extended(extended) = &key.material {
                if let Ok(fingerprint) = extended.my_fingerprint_with(secp) {
                    add(fingerprint);
                }
            }
        }
        roots
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// One context of the caller serves a wallet: its keys, its outputs and the paths it
    /// places give what the forms without a context give (which make a context of their
    /// own per call, and per key).
    #[test]
    fn one_context_gives_what_a_context_per_call_gives() {
        let secp = Secp256k1::new();
        let root = HdKey::from_seed(&[0x5a; 64]).expect("root");
        let account = [84 + HARDENED, HARDENED, HARDENED];
        let fingerprint = root.my_fingerprint_with(&secp).expect("fingerprint");
        let zpub = root
            .derive_with(&account, &secp)
            .expect("account")
            .to_public_with(&secp)
            .expect("public")
            .with_version(slip132::version(Network::Main, "zpub").expect("zpub"));
        let keys = format!(
            "([{}/84h/0h/0h]{}/{{0,1}}/*)",
            fingerprint.to_hex_string(Case::Lower),
            zpub.to_base58(None).expect("base58")
        );
        for text in [format!("wpkh{keys}"), format!("sh(wpkh{keys})")] {
            let descriptor = Descriptor::parse_with(&secp, &text).expect("descriptor");
            for network in [Network::Main, Network::Test] {
                assert_eq!(
                    descriptor.key_dicts_with(&secp, network),
                    descriptor.key_dicts(network),
                    "{text}"
                );
            }
            assert_eq!(
                descriptor.root_fingerprints_with(&secp),
                descriptor.root_fingerprints(),
                "{text}"
            );
            for (index, branch) in [(0, 0), (7, 1)] {
                let mine = descriptor
                    .derive_with(index, branch, &secp)
                    .expect("output");
                let theirs = descriptor.derive(index, branch).expect("output");
                assert_eq!(
                    mine.script_pubkey, theirs.script_pubkey,
                    "{text} at {index}/{branch}"
                );
                assert_eq!(mine.text, theirs.text, "{text} at {index}/{branch}");
                let derivation: Vec<u32> = account.iter().copied().chain([branch, index]).collect();
                assert_eq!(
                    descriptor.check_derivation_with(&secp, fingerprint, &derivation),
                    descriptor.check_derivation(fingerprint, &derivation),
                    "{text} at {index}/{branch}"
                );
            }
        }
    }
}
