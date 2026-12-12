//! The `given` side of a vector, replayed against the wallet core. Every kind maps to
//! one function here; the compare rules live in the parent module.

use super::hex;
use bitcoin::hashes::Hash;
use serde_json::{json, Map, Value};
use specte_wallet::descriptor::Reading;
use specte_wallet::error::Error;
use specte_wallet::{
    descriptor::Descriptor, key::HdKey, mnemonic, network::Network, path, psbt, slip132, xpub,
};

type Replayed = Result<Value, Error>;

fn text<'a>(given: &'a Value, name: &str) -> Result<&'a str, Error> {
    given
        .get(name)
        .and_then(Value::as_str)
        .ok_or(Error::ValueError)
}

fn optional<'a>(given: &'a Value, name: &str) -> Option<&'a str> {
    given.get(name).and_then(Value::as_str)
}

fn number(given: &Value, name: &str) -> Result<Option<u32>, Error> {
    match given.get(name) {
        None | Some(Value::Null) => Ok(None),
        Some(value) => value
            .as_u64()
            .and_then(|number| u32::try_from(number).ok())
            .map(Some)
            .ok_or(Error::ValueError),
    }
}

fn flag(given: &Value, name: &str) -> bool {
    given.get(name).and_then(Value::as_bool).unwrap_or(false)
}

fn network(given: &Value) -> Result<Option<Network>, Error> {
    match optional(given, "network") {
        None => Ok(None),
        Some(name) => Network::from_name(name).map(Some).ok_or(Error::ValueError),
    }
}

/// A version is given as eight hex characters or as one of the names the crate knows.
fn version(given: &Value, name: &str) -> Result<Option<[u8; 4]>, Error> {
    match optional(given, name) {
        None => Ok(None),
        Some(name) if name.len() == 8 => hex::decode(name)?
            .try_into()
            .map(Some)
            .map_err(|_| Error::ValueError),
        Some(name) => {
            let network = network(given)?.unwrap_or(Network::Main);
            network.version(name).map(Some).ok_or(Error::ValueError)
        }
    }
}

fn root_key(given: &Value) -> Result<HdKey, Error> {
    if let Some(seed) = optional(given, "seed") {
        return HdKey::from_seed(&hex::decode(seed)?);
    }
    if let Some(mnemonic) = optional(given, "mnemonic") {
        return HdKey::from_seed(&mnemonic::to_seed(
            mnemonic,
            optional(given, "passphrase").unwrap_or(""),
        )?);
    }
    HdKey::parse(text(given, "key")?)
}

fn to_seed(given: &Value) -> Replayed {
    let seed = mnemonic::to_seed(
        text(given, "mnemonic")?,
        optional(given, "passphrase").unwrap_or(""),
    )?;
    Ok(json!({ "seed": hex::encode(&seed) }))
}

fn derive(given: &Value) -> Replayed {
    let root = root_key(given)?;
    let mut out = Map::new();
    if let Some(which) = optional(given, "fingerprint") {
        let fingerprint = match which {
            "legacy" => root.child(0)?.parent_fingerprint(),
            "master" => root.my_fingerprint()?,
            _ => return Err(Error::ValueError),
        };
        out.insert("fingerprint".into(), json!(hex::encode(&fingerprint)));
    }
    let path = optional(given, "path").unwrap_or("m");
    let key = root.derive(&path::parse(path)?)?;
    let public_version = version(given, "version_pub")?;
    let private_version = version(given, "version_prv")?;
    let xpub = if key.is_private() {
        key.to_public()?.to_base58(public_version)?
    } else {
        key.to_base58(public_version)?
    };
    if key.is_private() {
        out.insert("xprv".into(), json!(key.to_base58(private_version)?));
        out.insert(
            "secret".into(),
            json!(hex::encode(&key.secret_key()?.secret_bytes())),
        );
        if let Some(network) = network(given)? {
            let wif = specte_wallet::key::Wif {
                secret: key.secret_key()?,
                compressed: true,
                prefix: network.wif_prefix(),
            };
            out.insert("wif".into(), json!(wif.to_string()));
        }
    }
    out.insert("xpub".into(), json!(xpub));
    out.insert(
        "pubkey".into(),
        json!(hex::encode(&key.public_key()?.inner.serialize())),
    );
    out.insert(
        "my_fingerprint".into(),
        json!(hex::encode(&key.my_fingerprint()?)),
    );
    out.insert(
        "parent_fingerprint".into(),
        json!(hex::encode(&key.parent_fingerprint())),
    );
    out.insert("depth".into(), json!(key.depth()));
    out.insert("child_number".into(), json!(key.child_number()));
    if flag(given, "export") {
        let network = network(given)?.ok_or(Error::ValueError)?;
        let export = xpub::export(&root, path, network, root.my_fingerprint()?)?;
        out.insert("canonical".into(), json!(export.canonical));
        out.insert("slip132".into(), json!(export.slip132));
        out.insert("prefix".into(), json!(export.prefix));
    }
    if flag(given, "detect_version") {
        let indexes = path::parse(path)?;
        out.insert(
            "account_prv".into(),
            json!(hex::encode(&slip132::detect_version(
                &indexes,
                "xprv",
                network(given)?
            )?)),
        );
        out.insert(
            "account_pub".into(),
            json!(hex::encode(&slip132::detect_version(
                &indexes,
                "xpub",
                network(given)?
            )?)),
        );
    }
    Ok(Value::Object(out))
}

fn parse_key_or_path(given: &Value) -> Replayed {
    if let Some(path) = optional(given, "path") {
        return Ok(json!({ "indexes": path::parse(path)? }));
    }
    let key = HdKey::parse(text(given, "key")?)?;
    Ok(json!({
        "key": key.to_base58(None)?,
        "is_private": key.is_private(),
        "depth": key.depth(),
        "child_number": key.child_number(),
        "parent_fingerprint": hex::encode(&key.parent_fingerprint()),
        "my_fingerprint": hex::encode(&key.my_fingerprint()?),
    }))
}

/// `given.wallet` names how the text was read: `true` is `from_descriptor` of the legacy
/// firmware, `"native"` the same call in its host test setup, absent `Descriptor.from_string`.
fn read_descriptor(given: &Value) -> Result<(Option<String>, Descriptor), Error> {
    let reading = match given.get("wallet") {
        None | Some(Value::Bool(false)) => Reading::Strict,
        Some(Value::Bool(true)) => Reading::Wallet,
        Some(Value::String(mode)) if mode == "native" => Reading::Native,
        _ => return Err(Error::ValueError),
    };
    let text = text(given, "descriptor")?;
    if flag(given, "named") {
        let (name, descriptor) = Descriptor::parse_named(text, reading)?;
        Ok((Some(name), descriptor))
    } else {
        Ok((None, Descriptor::read(text, reading)?))
    }
}

fn parse_descriptor(given: &Value) -> Replayed {
    let (name, descriptor) = read_descriptor(given)?;
    let mut out = json!({
        "descriptor": descriptor.to_string(),
        "num_branches": descriptor.num_branches(),
        "is_multisig": descriptor.is_multisig(),
        "sorted": descriptor.is_sorted(),
        "threshold": descriptor.threshold(),
        "has_private_keys": descriptor.has_private_keys(),
        "watchonly": descriptor.is_watchonly(),
    });
    if let Some(name) = name {
        out["name"] = json!(name);
    }
    if let Some(network) = network(given)? {
        out["network_ok"] = json!(descriptor.check_network(network));
        if flag(given, "key_dicts") {
            let keys: Vec<Value> = descriptor
                .key_dicts(network)
                .iter()
                .map(|key| {
                    json!({
                        "canonical": key.canonical,
                        "slip132": key.slip132,
                        "pubkey": key.pubkey,
                        "is_private": key.is_private,
                        "is_nums": key.is_nums,
                    })
                })
                .collect();
            out["keys"] = Value::Array(keys);
        }
    }
    Ok(out)
}

fn derive_descriptor(vector: &Value) -> Replayed {
    let given = vector.get("given").ok_or(Error::ValueError)?;
    let (_, descriptor) = read_descriptor(given)?;
    let mut out = Map::new();
    // A derivation path is only looked up on the descriptor (`check_derivation` of the
    // legacy): what it selects is the answer.
    let (index, branch) = match given.get("derivation") {
        Some(derivation) => {
            let fingerprint: [u8; 4] = hex::decode(text(derivation, "fingerprint")?)?
                .try_into()
                .map_err(|_| Error::ValueError)?;
            return match descriptor
                .check_derivation(fingerprint, &path::parse(text(derivation, "path")?)?)
            {
                Some((index, branch)) => {
                    Ok(json!({ "found": true, "index": index, "branch": branch }))
                }
                None => Ok(json!({ "found": false })),
            };
        }
        None => (
            number(given, "index")?.unwrap_or(0),
            number(given, "branch")?.unwrap_or(0),
        ),
    };
    // `Wallet.get_address` of the legacy checks the branch and the index before it
    // derives (`WalletError`); `Descriptor.derive` does not.
    let tagged = |tag: &str| {
        vector
            .get("tags")
            .and_then(Value::as_array)
            .is_some_and(|tags| tags.iter().any(|item| item.as_str() == Some(tag)))
    };
    let derived = if tagged("get_address") {
        descriptor.address(index, branch)?
    } else {
        descriptor.derive(index, branch)?
    };
    out.insert("descriptor".into(), json!(derived.to_string()));
    out.insert(
        "script_pubkey".into(),
        json!(hex::encode(derived.script_pubkey.as_bytes())),
    );
    out.insert(
        "witness_script".into(),
        json!(derived
            .witness_script
            .as_ref()
            .map(|script| hex::encode(script.as_bytes()))),
    );
    out.insert(
        "redeem_script".into(),
        json!(derived
            .redeem_script
            .as_ref()
            .map(|script| hex::encode(script.as_bytes()))),
    );
    if let Some(network) = network(given)? {
        out.insert(
            "address".into(),
            json!(derived.address(network)?.to_string()),
        );
    }
    Ok(Value::Object(out))
}

fn encode_address(given: &Value) -> Replayed {
    let script = bitcoin::ScriptBuf::from(hex::decode(text(given, "script_pubkey")?)?);
    let network = network(given)?.ok_or(Error::ValueError)?;
    Ok(json!({ "address": network.address(&script)?.to_string() }))
}

fn decode_psbt(given: &Value) -> Result<bitcoin::Psbt, Error> {
    psbt::decode_base64(text(given, "psbt_base64")?)
}

fn parse_psbt(given: &Value) -> Replayed {
    let psbt = decode_psbt(given)?;
    Ok(json!({ "psbt_base64": psbt::encode_base64(&psbt) }))
}

/// One signing key of a vector: an extended key text is the keystore root; `wif` is one
/// private key; `key` with a `path` is the key the root derives on that path.
fn signer(key: &Value) -> Result<psbt::Signer, Error> {
    if let Some(text) = key.as_str() {
        return psbt::Signer::new(&HdKey::parse(text)?);
    }
    if let Some(text) = key.get("wif").and_then(Value::as_str) {
        return psbt::Signer::from_secret(&specte_wallet::key::Wif::parse(text)?.secret);
    }
    let root = HdKey::parse(key["key"].as_str().ok_or(Error::ValueError)?)?;
    match key.get("path").and_then(Value::as_str) {
        None => psbt::Signer::new(&root),
        Some(path) => psbt::Signer::from_secret(&root.derive(&path::parse(path)?)?.secret_key()?),
    }
}

fn sign_psbt(vector: &Value) -> Replayed {
    let given = &vector["given"];
    let mut psbt = decode_psbt(given)?;
    // BIP-174 holds signatures made with the nonce of RFC 6979 alone; two of them have a
    // high R, which the crate grinds away as the legacy does (#181). A BIP-174 vector whose
    // rule compares the bytes of its signatures is replayed without the grind
    // (`Signer::without_grinding`); the vectors are not touched, and no other vector goes
    // without the grind.
    let unground = vector["source"]["path"] == "bip-0174.mediawiki"
        && vector["expected"].get("signatures").is_some();
    // `sighash` is the type asked for; absent, every input signs with its own
    let required = number(given, "sighash")?;
    let input = number(given, "input")?
        .map(usize::try_from)
        .transpose()
        .map_err(|_| Error::ValueError)?;
    let keys = given
        .get("keys")
        .and_then(Value::as_array)
        .ok_or(Error::ValueError)?;
    let mut signatures = Vec::new();
    for key in keys {
        let signer = signer(key)?;
        let signer = if unground {
            signer.without_grinding()
        } else {
            signer
        };
        signatures.extend(match input {
            Some(index) => signer.sign_input(&mut psbt, index, required)?,
            None => signer.sign(&mut psbt, required)?,
        });
    }
    signatures.sort_by(|a, b| {
        (a.input, a.pubkey.inner.serialize()).cmp(&(b.input, b.pubkey.inner.serialize()))
    });
    let rows: Vec<Value> = signatures
        .iter()
        .map(|signed| {
            json!({
                "input": signed.input,
                "pubkey": hex::encode(&signed.pubkey.inner.serialize()),
                "sighash_type": signed.sighash_type,
                "signature": hex::encode(&signed.signature),
            })
        })
        .collect();
    let signed: Vec<Value> = signatures
        .iter()
        .map(|signed| {
            json!([
                signed.input,
                hex::encode(&signed.pubkey.inner.serialize()),
                signed.sighash_type as u8
            ])
        })
        .collect();
    let count = signatures.len();
    Ok(json!({
        "psbt_base64": psbt::encode_base64(&psbt),
        "signatures": rows,
        "signed": signed,
        "count": count,
    }))
}

fn finalize_psbt(given: &Value) -> Replayed {
    let psbt = psbt::finalize(&decode_psbt(given)?)?;
    Ok(json!({ "psbt_base64": psbt::encode_base64(&psbt) }))
}

fn extract_psbt(given: &Value) -> Replayed {
    let transaction = psbt::extract(&decode_psbt(given)?)?;
    Ok(
        json!({ "tx_hex": hex::encode(&psbt::transaction_bytes(&transaction)), "txid": transaction.compute_txid().to_string() }),
    )
}

fn legacy_sighash(given: &Value) -> Replayed {
    let transaction: bitcoin::Transaction =
        bitcoin::consensus::deserialize(&hex::decode(text(given, "tx_hex")?)?)
            .map_err(|_| Error::ValueError)?;
    let index = usize::try_from(number(given, "input_index")?.ok_or(Error::ValueError)?)
        .map_err(|_| Error::ValueError)?;
    let script = bitcoin::ScriptBuf::from(hex::decode(text(given, "script_pubkey")?)?);
    let sighash_type = psbt::sighash_type(number(given, "sighash")?.ok_or(Error::ValueError)?)?;
    let sighash = bitcoin::sighash::SighashCache::new(&transaction)
        .legacy_signature_hash(index, &script, sighash_type.to_u32())
        .map_err(|_| Error::PSBTError)?;
    Ok(json!({ "sighash": hex::encode(&sighash.to_byte_array()) }))
}

/// Replays the `given` side of a vector and returns what the crate computed.
pub fn replay(vector: &Value) -> Replayed {
    let given = &vector["given"];
    match vector["kind"].as_str().ok_or(Error::ValueError)? {
        "bip39.to_seed" => to_seed(given),
        "bip32.derive" => derive(given),
        "bip32.parse" => parse_key_or_path(given),
        "descriptor.parse" => parse_descriptor(given),
        "descriptor.derive" => derive_descriptor(vector),
        "address.encode" => encode_address(given),
        "psbt.parse" => parse_psbt(given),
        "psbt.sign" => sign_psbt(vector),
        "psbt.finalize" => finalize_psbt(given),
        "psbt.extract" => extract_psbt(given),
        "sighash.legacy" => legacy_sighash(given),
        kind => panic!("the harness cannot replay kind {kind}"),
    }
}
