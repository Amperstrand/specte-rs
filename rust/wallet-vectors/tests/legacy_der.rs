//! The DER of the legacy's signer, byte for byte. Every `psbt.sign` vector of the legacy
//! (`vectors/legacy/signing.json`: 515, recorded by `tools/wallet_vectors/record_legacy.py`
//! from `PSBTView.sign_input`, the function behind the sign command of the device) holds the
//! signatures the legacy answered. The rule `verify-signature` lets the bytes of the port
//! differ from them ("the legacy grinds nonces"): until #181 the port signed with the first
//! nonce, and about one signature in two had a high R. Since the port grinds as the legacy
//! does (`psbt::sign_digest`), this test holds it to the bytes on all of them.
//!
//! The replay is the one of `common::replay` for a `psbt.sign`, written here again because
//! that module is the crate's own: nothing of what judges the other vectors is changed.

use core::str::FromStr;
use std::path::Path;

use bitcoin::bip32::{ChildNumber, DerivationPath};
use bitcoin::hex::{Case, DisplayHex, FromHex};
use bitcoin::key::PublicKey;
use serde_json::Value;
use specte_wallet::error::Error;
use specte_wallet::key::{HdKey, Wif};
use specte_wallet::path::HARDENED;
use specte_wallet::psbt::{self, Signer};

fn steps(text: &str) -> Result<Vec<u32>, Error> {
    Ok(DerivationPath::from_str(text)
        .map_err(|_| Error::ValueError)?
        .into_iter()
        .map(|step| match step {
            ChildNumber::Normal { index } => *index,
            ChildNumber::Hardened { index } => *index + HARDENED,
        })
        .collect())
}

/// One signing key of a vector, as `common::replay` reads it: an extended key text is the
/// keystore root; `wif` is one private key; `key` with a `path` is the key the root derives
/// on that path.
fn signer(key: &Value) -> Result<Signer, Error> {
    if let Some(text) = key.as_str() {
        return psbt::Signer::new(&HdKey::parse(text)?);
    }
    if let Some(text) = key.get("wif").and_then(Value::as_str) {
        return psbt::Signer::from_secret(&Wif::parse(text)?.secret);
    }
    let root = HdKey::parse(key["key"].as_str().ok_or(Error::ValueError)?)?;
    match key.get("path").and_then(Value::as_str) {
        None => psbt::Signer::new(&root),
        Some(path) => psbt::Signer::from_secret(&root.derive(&steps(path)?)?.secret_key()?),
    }
}

fn number(given: &Value, name: &str) -> Result<Option<u64>, Error> {
    match given.get(name) {
        None | Some(Value::Null) => Ok(None),
        Some(value) => value.as_u64().ok_or(Error::ValueError).map(Some),
    }
}

#[test]
fn every_signature_of_the_legacy_signer_is_the_signature_of_the_port() {
    let path = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../vectors/legacy/signing.json");
    let text = std::fs::read_to_string(&path)
        .unwrap_or_else(|error| panic!("{}: {error}", path.display()));
    let file: Value = serde_json::from_str(&text).expect("the vectors parse");
    assert_eq!(
        file["source"]["commit"],
        "8eab8c3db924fc4e925b7c5191e8e48a9fbcebaf"
    );
    assert_eq!(
        file["recorded"]["embit"]["commit"], "eb6104fd85d3becabba628756cd5e1b75619f3a1",
        "the embit of the vectors is the one the oracle froze"
    );
    let (mut compared, mut signatures, mut rejected, mut outside) = (0, 0, 0, 0);
    for vector in file["vectors"].as_array().expect("vectors") {
        if vector["kind"] != "psbt.sign" {
            continue;
        }
        // outside the first slice (taproot, PSBTv2): not replayed, as `common::run` does not
        if vector["tags"].as_array().into_iter().flatten().any(|tag| {
            tag.as_str()
                .is_some_and(|tag| tag.starts_with("out of slice: "))
        }) {
            outside += 1;
            continue;
        }
        let reject = vector["compare"]
            .as_array()
            .into_iter()
            .flatten()
            .any(|rule| rule == "reject");
        let id = vector["id"].as_str().expect("id");
        let given = &vector["given"];
        let mut psbt = psbt::decode_base64(given["psbt_base64"].as_str().expect("the psbt"))
            .unwrap_or_else(|error| panic!("{id}: the psbt does not parse: {error:?}"));
        let required = number(given, "sighash")
            .expect("the sighash asked for")
            .map(|number| number as u32);
        let index = number(given, "input")
            .expect("the input asked for")
            .map(|number| number as usize);
        let mut produced = Vec::new();
        let mut refused = false;
        for key in given["keys"].as_array().expect("keys") {
            let signer = signer(key)
                .unwrap_or_else(|error| panic!("{id}: the key does not parse: {error:?}"));
            let signed = match index {
                Some(index) => signer.sign_input(&mut psbt, index, required),
                None => signer.sign(&mut psbt, required),
            };
            if reject {
                // the legacy refuses it too (a sighash type Bitcoin does not define): the
                // class of the refusal is the one of the vector
                let error = signed
                    .err()
                    .unwrap_or_else(|| panic!("{id}: the port signed what the legacy refuses"));
                let wanted = vector["expected"]["error"]
                    .as_str()
                    .expect("the error of the vector");
                assert!(
                    wanted == "any" || wanted == error.class(),
                    "{id}: the legacy refuses with {wanted}, the port with {}",
                    error.class()
                );
                refused = true;
                break;
            }
            produced.extend(
                signed.unwrap_or_else(|error| panic!("{id}: the port refused to sign: {error:?}")),
            );
        }
        if refused {
            rejected += 1;
            continue;
        }
        compared += 1;
        let wanted = vector
            .get("signatures")
            .unwrap_or_else(|| &vector["expected"]["signatures"])
            .as_array()
            .unwrap_or_else(|| panic!("{id}: the vector holds no signatures"));
        for signature in wanted {
            let input =
                usize::try_from(signature["input"].as_u64().expect("input")).expect("an input");
            let pubkey = PublicKey::from_slice(
                &Vec::<u8>::from_hex(signature["pubkey"].as_str().expect("pubkey"))
                    .expect("hex pubkey"),
            )
            .expect("a public key");
            let der = Vec::<u8>::from_hex(signature["signature"].as_str().expect("signature"))
                .expect("hex signature");
            assert!(
                der.len() <= 71,
                "{id}: a signature of the legacy is over 70 bytes of DER"
            );
            let mine = produced
                .iter()
                .find(|signed| signed.input == input && signed.pubkey == pubkey)
                .unwrap_or_else(|| {
                    panic!(
                        "{id}: the port signed nothing for input {input} and the key of the vector"
                    )
                });
            signatures += 1;
            if mine.signature != der {
                panic!(
                    "{id}: input {input}: the DER of the port is not the legacy's\n  port:   {}\n  legacy: {}",
                    mine.signature.to_hex_string(Case::Lower),
                    der.to_hex_string(Case::Lower)
                );
            }
        }
    }
    assert_eq!(
        compared + rejected + outside,
        515,
        "every vector of the legacy signer is seen"
    );
    assert!(
        compared > 500 && rejected > 0,
        "{compared} compared, {rejected} rejected"
    );
    println!("{compared} vectors of the legacy signer ({outside} outside the slice), {signatures} signatures: the bytes of the port are the legacy's; {rejected} the legacy refuses and the port refuses");
}
