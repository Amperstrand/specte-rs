//! No crate knows what the `fingerprint` and `xpub` commands of the device answer (the
//! account public key with the version its account type calls for, the origin line of
//! the account file), so this module builds those texts from `HdKey` and `slip132`.

use alloc::format;
use alloc::string::String;
use alloc::vec::Vec;

use bitcoin::hex::{Case, DisplayHex};
use bitcoin::secp256k1::{Secp256k1, Signing};

use crate::{error::Error, key::HdKey, network::Network, path, slip132};

/// One account type the device offers in its "Master public keys" menu and account file.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct AccountType {
    /// Name of the account type in the legacy file format.
    pub name: &'static str,
    /// Script type as the legacy names it.
    pub script_type: &'static str,
    /// First path step.
    pub purpose: u32,
    /// Hardened step after the account, for the two BIP-48 multisig types.
    pub last_hardened: Option<u32>,
}

/// The account types, in the order the device lists them.
pub const ACCOUNT_TYPES: [AccountType; 6] = [
    AccountType {
        name: "bip84",
        script_type: "p2wpkh",
        purpose: 84,
        last_hardened: None,
    },
    AccountType {
        name: "bip86",
        script_type: "p2tr",
        purpose: 86,
        last_hardened: None,
    },
    AccountType {
        name: "bip49",
        script_type: "p2sh-p2wpkh",
        purpose: 49,
        last_hardened: None,
    },
    AccountType {
        name: "bip44",
        script_type: "p2pkh",
        purpose: 44,
        last_hardened: None,
    },
    AccountType {
        name: "bip48_1",
        script_type: "p2sh-p2wsh",
        purpose: 48,
        last_hardened: Some(1),
    },
    AccountType {
        name: "bip48_2",
        script_type: "p2wsh",
        purpose: 48,
        last_hardened: Some(2),
    },
];

/// `m/84'/0'/0'`: the path of an account as the legacy prints it.
pub fn account_path(account_type: &AccountType, network: Network, account: u32) -> String {
    let mut path = format!(
        "m/{}'/{}'/{}'",
        account_type.purpose,
        network.bip32_coin_type(),
        account
    );
    if let Some(last) = account_type.last_hardened {
        path.push_str(&format!("/{last}'"));
    }
    path
}

/// What the xpub screen of the device shows.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct XpubExport {
    /// The path the host asked for, without trailing slash.
    pub derivation: String,
    /// The account public key with plain `xpub` version.
    pub canonical: String,
    /// The same key with the SLIP-132 version of the account type, when that differs.
    pub slip132: Option<String>,
    /// `[fingerprint/84h/0h/0h]`: the key origin the device reports.
    pub prefix: String,
}

/// Answer of the `xpub <path>` command.
///
/// `legacy_fingerprint` is the fingerprint the legacy device reports, which is the
/// identifier of `m/0`, not of the master key.
pub fn export(
    root: &HdKey,
    derivation: &str,
    network: Network,
    legacy_fingerprint: [u8; 4],
) -> Result<XpubExport, Error> {
    export_with(
        &Secp256k1::signing_only(),
        root,
        derivation,
        network,
        legacy_fingerprint,
    )
}

/// Formats an already-derived public extended key at `derivation` for the export screen.
pub fn export_from_key(
    xpub: &HdKey,
    derivation: &str,
    network: Network,
    legacy_fingerprint: [u8; 4],
) -> Result<XpubExport, Error> {
    let derivation = derivation.trim_end_matches('/');
    let indexes = path::parse(derivation)?;
    let account_version = slip132::detect_version(&indexes, "xpub", Some(network))?;
    let plain = network.version("xpub").ok_or(Error::ValueError)?;
    let canonical = xpub.to_base58(Some(plain))?;
    let slip132 = xpub.to_base58(Some(account_version))?;
    let prefix = format!(
        "[{}{}]",
        legacy_fingerprint.as_slice().to_hex_string(Case::Lower),
        &derivation[1..]
    );
    Ok(XpubExport {
        derivation: String::from(derivation),
        slip132: if slip132 == canonical {
            None
        } else {
            Some(slip132)
        },
        canonical,
        prefix,
    })
}

/// The same, with a context of the caller.
pub fn export_with<C: Signing>(
    secp: &Secp256k1<C>,
    root: &HdKey,
    derivation: &str,
    network: Network,
    legacy_fingerprint: [u8; 4],
) -> Result<XpubExport, Error> {
    let derivation = derivation.trim_end_matches('/');
    let indexes = path::parse(derivation)?;
    let xpub = root
        .derive_private_with(&indexes, secp)?
        .to_public_with(secp)?;
    export_from_key(&xpub, derivation, network, legacy_fingerprint)
}

/// The account file of the device: one `[fingerprint/84h/0h/0h]xpub` line per account type.
pub fn account_file(
    root: &HdKey,
    network: Network,
    account: u32,
    legacy_fingerprint: [u8; 4],
) -> Result<Vec<String>, Error> {
    account_file_with(
        &Secp256k1::signing_only(),
        root,
        network,
        account,
        legacy_fingerprint,
    )
}

/// The account file built by deriving public keys through `derive`.
pub fn account_file_by(
    mut derive: impl FnMut(&[u32]) -> Result<HdKey, Error>,
    network: Network,
    account: u32,
    legacy_fingerprint: [u8; 4],
) -> Result<Vec<String>, Error> {
    let plain = network.version("xpub").ok_or(Error::ValueError)?;
    ACCOUNT_TYPES
        .iter()
        .map(|account_type| {
            let derivation = account_path(account_type, network, account);
            let xpub = derive(&path::parse(&derivation)?)?;
            let shown = derivation.replace("m/", "").replace('\'', "h");
            let fingerprint = legacy_fingerprint.as_slice().to_hex_string(Case::Lower);
            Ok(format!(
                "[{fingerprint}/{shown}]{}",
                xpub.to_base58(Some(plain))?
            ))
        })
        .collect()
}

/// The same, with a context of the caller.
pub fn account_file_with<C: Signing>(
    secp: &Secp256k1<C>,
    root: &HdKey,
    network: Network,
    account: u32,
    legacy_fingerprint: [u8; 4],
) -> Result<Vec<String>, Error> {
    account_file_by(
        |indexes| {
            root.derive_private_with(indexes, secp)?
                .to_public_with(secp)
        },
        network,
        account,
        legacy_fingerprint,
    )
}

/// The account file text built by deriving public keys through `derive`.
pub fn account_file_text_by(
    derive: impl FnMut(&[u32]) -> Result<HdKey, Error>,
    network: Network,
    account: u32,
    legacy_fingerprint: [u8; 4],
) -> Result<String, Error> {
    let mut text = String::new();
    for line in account_file_by(derive, network, account, legacy_fingerprint)? {
        text.push_str(&line);
        text.push('\n');
    }
    Ok(text)
}

/// The account file in the format of Specter-DIY, as the BIP-85 app of the legacy writes
/// it (`_dump_account`, src/apps/xpubs/xpubs.py:221-228): what [`account_file`] lists, one
/// line after the other, each ended by a line feed: the last one too, because
/// `f.write(...)` writes one after every key.
pub fn account_file_text(
    root: &HdKey,
    network: Network,
    account: u32,
    legacy_fingerprint: [u8; 4],
) -> Result<String, Error> {
    account_file_text_with(
        &Secp256k1::signing_only(),
        root,
        network,
        account,
        legacy_fingerprint,
    )
}

/// The same, with a context of the caller.
pub fn account_file_text_with<C: Signing>(
    secp: &Secp256k1<C>,
    root: &HdKey,
    network: Network,
    account: u32,
    legacy_fingerprint: [u8; 4],
) -> Result<String, Error> {
    let mut text = String::new();
    for line in account_file_with(secp, root, network, account, legacy_fingerprint)? {
        text.push_str(&line);
        text.push('\n');
    }
    Ok(text)
}

/// A string as `json.dump` writes it on CPython: in double quotes, the quote and the
/// backslash escaped, and every other character below the space as Python writes it
/// (`json.dumps` with `ensure_ascii`), which is all the file needs: its other text is
/// base58, hex and the names of the account types.
fn json_string(text: &str) -> String {
    let mut out = String::from("\"");
    for c in text.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 || c as u32 > 0x7e => {
                out.push_str(&format!("\\u{:04x}", c as u32))
            }
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

/// The account file in the generic JSON format of Cold Card, as the same app writes it
/// (`_dump_account`, src/apps/xpubs/xpubs.py:229-255): one object, in the order the
/// legacy fills it, with the separators `json.dump` uses (`, ` and `: `), and no newline
/// at the end.
pub fn coldcard_file(
    root: &HdKey,
    network: Network,
    account: u32,
    legacy_fingerprint: [u8; 4],
) -> Result<String, Error> {
    coldcard_file_with(
        &Secp256k1::signing_only(),
        root,
        network,
        account,
        legacy_fingerprint,
    )
}

/// The Coldcard JSON file built by deriving public keys through `derive` (where `&[]` is master).
pub fn coldcard_file_by(
    mut derive: impl FnMut(&[u32]) -> Result<HdKey, Error>,
    network: Network,
    account: u32,
    legacy_fingerprint: [u8; 4],
) -> Result<String, Error> {
    let plain = network.version("xpub").ok_or(Error::ValueError)?;
    let fingerprint = legacy_fingerprint.as_slice().to_hex_string(Case::Lower);
    let base58 = |key: &HdKey, version: [u8; 4]| key.to_base58(Some(version));
    let master = derive(&[])?;
    let mut text = format!(
        "{{\"xpub\": {}, \"xfp\": \"{}\", \"account\": {}, \"chain\": \"{}\"",
        json_string(&base58(&master, plain)?),
        fingerprint,
        account,
        if network.is_main() { "BTC" } else { "XTN" },
    );
    for account_type in &ACCOUNT_TYPES {
        let derivation = account_path(account_type, network, account);
        let indexes = path::parse(&derivation)?;
        let xpub = derive(&indexes)?;
        let slip132 = slip132::detect_version(&indexes, "xpub", Some(network))?;
        text.push_str(&format!(
            ", \"{}\": {{\"name\": {}, \"deriv\": {}, \"xpub\": {}, \"_pub\": {}}}",
            account_type.name,
            json_string(account_type.script_type),
            json_string(&derivation),
            json_string(&base58(&xpub, plain)?),
            json_string(&base58(&xpub, slip132)?),
        ));
    }
    text.push('}');
    Ok(text)
}

/// The same, with a context of the caller.
pub fn coldcard_file_with<C: Signing>(
    secp: &Secp256k1<C>,
    root: &HdKey,
    network: Network,
    account: u32,
    legacy_fingerprint: [u8; 4],
) -> Result<String, Error> {
    coldcard_file_by(
        |indexes| {
            if indexes.is_empty() {
                root.to_public_with(secp)
            } else {
                root.derive_private_with(indexes, secp)?
                    .to_public_with(secp)
            }
        },
        network,
        account,
        legacy_fingerprint,
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    /// One context of the caller serves every export: each form with a context gives what
    /// the form without one gives (which makes a context of its own per call), on the two
    /// networks of the device.
    #[test]
    fn one_context_gives_what_a_context_per_call_gives() {
        let secp = Secp256k1::new();
        let root = HdKey::from_seed(&[0x5a; 64]).expect("root");
        let fingerprint = root.my_fingerprint_with(&secp).expect("fingerprint");
        for network in [Network::Main, Network::Test] {
            for derivation in [
                "m/84h/0h/0h",
                "m/49h/1h/0h",
                "m/48h/0h/0h/1h",
                "m/48h/0h/0h/2h",
                "m",
            ] {
                assert_eq!(
                    export_with(&secp, &root, derivation, network, fingerprint),
                    export(&root, derivation, network, fingerprint),
                    "{derivation}"
                );
            }
            assert_eq!(
                account_file_with(&secp, &root, network, 0, fingerprint),
                account_file(&root, network, 0, fingerprint),
                "the account file"
            );
            assert_eq!(
                account_file_text_with(&secp, &root, network, 1, fingerprint),
                account_file_text(&root, network, 1, fingerprint),
                "the text of the account file"
            );
            assert_eq!(
                coldcard_file_with(&secp, &root, network, 0, fingerprint),
                coldcard_file(&root, network, 0, fingerprint),
                "the file of Coldcard"
            );
        }
    }
}
