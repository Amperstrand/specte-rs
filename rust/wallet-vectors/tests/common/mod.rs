//! Loads every vector file and applies the three compare rules, each implemented once.

mod replay;

use std::path::{Path, PathBuf};
use std::sync::OnceLock;

use bitcoin::key::PublicKey;
use serde_json::Value;
use specte_wallet::error::Error;
use specte_wallet::psbt;

/// Hex through the crates' own codec, under the two short names the replay code uses.
pub(super) mod hex {
    use bitcoin::hex::{Case, DisplayHex, FromHex};

    pub fn encode(bytes: &[u8]) -> String {
        bytes.to_hex_string(Case::Lower)
    }

    pub fn decode(text: &str) -> Result<Vec<u8>, specte_wallet::Error> {
        Vec::<u8>::from_hex(text).map_err(|_| specte_wallet::Error::ValueError)
    }
}

/// The kinds a vector may have.
const KINDS: [&str; 19] = [
    "bip32.derive",
    "bip32.parse",
    "bip39.entropy_to_mnemonic",
    "bip39.to_seed",
    "bip85.derive",
    "descriptor.parse",
    "descriptor.derive",
    "address.encode",
    "sighash.legacy",
    "sighash.taproot",
    "psbt.parse",
    "psbt.sign",
    "psbt.finalize",
    "psbt.extract",
    "ur.encode",
    "ur.decode",
    "message.sign",
    "change.classify",
    "rng.mix",
];

/// The compare rules.
const RULES: [&str; 3] = ["exact", "verify-signature", "reject"];

/// Keys whose text is hex: they compare by bytes, so the case of the letters does not matter.
const HEX_KEYS: [&str; 16] = [
    "seed",
    "script_pubkey",
    "witness_script",
    "redeem_script",
    "sighash",
    "tx_hex",
    "signature",
    "pubkey",
    "public_key",
    "fingerprint",
    "my_fingerprint",
    "parent_fingerprint",
    "witness",
    "script_sig",
    "txid",
    "version",
];

struct VectorFile {
    path: PathBuf,
    value: Value,
}

fn collect(dir: &Path, paths: &mut Vec<PathBuf>) {
    for entry in std::fs::read_dir(dir).expect("read vectors directory") {
        let path = entry.expect("directory entry").path();
        if path.is_dir() {
            collect(&path, paths);
        } else if path
            .extension()
            .is_some_and(|extension| extension == "json")
        {
            paths.push(path);
        }
    }
}

/// Every JSON file under `vectors/` that holds a list of vectors. The manifest holds none
/// and is skipped.
fn files() -> &'static [VectorFile] {
    static FILES: OnceLock<Vec<VectorFile>> = OnceLock::new();
    FILES.get_or_init(|| {
        let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../vectors");
        let mut paths = Vec::new();
        collect(&root, &mut paths);
        paths.sort();
        paths
            .iter()
            .filter_map(|path| {
                let text = std::fs::read_to_string(path).expect("read vector file");
                let value = serde_json::from_str(&text)
                    .unwrap_or_else(|error| panic!("{}: {error}", path.display()));
                let file = VectorFile {
                    path: path.clone(),
                    value,
                };
                file.value.get("vectors").is_some().then_some(file)
            })
            .collect()
    })
}

fn check_schema(id: &str, path: &Path, vector: &Value) {
    let fail = |what: &str| -> ! { panic!("{id} in {}: {what}", path.display()) };
    if vector["schema"] != 1 {
        fail("does not carry schema 1");
    }
    if !KINDS.contains(&vector["kind"].as_str().unwrap_or("")) {
        fail("has a kind outside the fixed list");
    }
    for key in ["source", "given", "expected", "compare"] {
        if vector.get(key).is_none() {
            fail(&format!("lacks {key}"));
        }
    }
    if ["repo", "commit", "path"]
        .iter()
        .any(|key| vector["source"][key].as_str().is_none_or(str::is_empty))
    {
        fail("has a source without repository, commit or path");
    }
    let compare = vector["compare"]
        .as_array()
        .unwrap_or_else(|| fail("does not compare with a list of rules"));
    if compare.is_empty()
        || compare
            .iter()
            .any(|rule| !RULES.contains(&rule.as_str().unwrap_or("")))
    {
        fail("has a compare rule outside exact, verify-signature and reject");
    }
}

/// First place where the expected value differs from the actual one. Only the keys the
/// vector expects are looked at.
fn first_difference(expected: &Value, actual: &Value, key: &str) -> Option<String> {
    match (expected, actual) {
        (Value::Object(wanted), Value::Object(found)) => {
            wanted
                .iter()
                .find_map(|(name, value)| match found.get(name) {
                    None => Some(format!("{name}: missing in the result")),
                    Some(found) => first_difference(value, found, name),
                })
        }
        (Value::Array(wanted), Value::Array(found)) if wanted.len() == found.len() => wanted
            .iter()
            .zip(found)
            .enumerate()
            .find_map(|(index, (value, found))| {
                first_difference(value, found, &format!("{key}[{index}]"))
            }),
        (Value::String(wanted), Value::String(found)) => {
            let name = key.split('[').next().unwrap_or(key);
            let same_hex = HEX_KEYS.contains(&name)
                && hex::decode(wanted)
                    .ok()
                    .zip(hex::decode(found).ok())
                    .is_some_and(|(a, b)| a == b);
            (!(same_hex || wanted == found))
                .then(|| format!("{key}: expected {wanted}, got {found}"))
        }
        _ => (expected != actual).then(|| format!("{key}: expected {expected}, got {actual}")),
    }
}

fn exact(id: &str, expected: &Value, result: &Result<Value, Error>) {
    let actual = result.as_ref().unwrap_or_else(|error| {
        panic!(
            "{id}: a result was expected, the crate returned {}",
            error.class()
        )
    });
    if let Some(difference) = first_difference(expected, actual, "") {
        panic!("{id}: not exact, {difference}");
    }
}

fn reject(id: &str, expected: &Value, result: &Result<Value, Error>) {
    let error = result
        .as_ref()
        .err()
        .unwrap_or_else(|| panic!("{id}: a rejection was expected, the crate accepted the input"));
    let wanted = expected["error"]
        .as_str()
        .unwrap_or_else(|| panic!("{id}: reject without an expected error"));
    assert!(
        wanted == "any" || wanted == error.class(),
        "{id}: expected error {wanted}, the crate returned {}",
        error.class()
    );
}

fn valid_signature(id: &str, psbt: &bitcoin::Psbt, signature: &Value, what: &str) {
    let input = usize::try_from(signature["input"].as_u64().expect("signature input"))
        .expect("signature input");
    let pubkey = PublicKey::from_slice(
        &hex::decode(signature["pubkey"].as_str().expect("signature pubkey")).expect("hex pubkey"),
    )
    .expect("pubkey");
    let bytes =
        hex::decode(signature["signature"].as_str().expect("signature")).expect("hex signature");
    assert!(
        psbt::verify_signature(psbt, input, &pubkey, &bytes)
            .unwrap_or_else(|error| panic!("{id}: no digest for input {input}: {}", error.class())),
        "{id}: the {what} signature of input {input} is not valid for the digest the crate computes"
    );
}

/// `verify-signature`: every signature of the source must be valid for the digest the
/// crate computes, every signature of the crate must be valid too, and for each signature
/// of the source the crate must have produced one for the same input and key with the
/// same sighash byte (the DER bytes may differ: the legacy grinds nonces). The source's
/// signatures are `expected.signatures`, or `signatures` of the vector when they are not
/// compared with `exact`.
fn verify_signature(id: &str, vector: &Value, result: &Result<Value, Error>) {
    let actual = result.as_ref().unwrap_or_else(|error| {
        panic!(
            "{id}: signatures were expected, the crate returned {}",
            error.class()
        )
    });
    let psbt = psbt::decode_base64(
        vector["given"]["psbt_base64"]
            .as_str()
            .unwrap_or_else(|| panic!("{id}: no psbt in given")),
    )
    .unwrap_or_else(|error| panic!("{id}: the given psbt does not parse: {}", error.class()));
    let source = if vector.get("signatures").is_some() {
        &vector["signatures"]
    } else {
        &vector["expected"]["signatures"]
    };
    let wanted = source
        .as_array()
        .unwrap_or_else(|| panic!("{id}: verify-signature needs signatures"));
    let produced = actual["signatures"]
        .as_array()
        .unwrap_or_else(|| panic!("{id}: the crate produced no signatures field"));
    for signature in wanted {
        valid_signature(id, &psbt, signature, "expected");
        let mine = produced
            .iter()
            .find(|mine| {
                mine["input"] == signature["input"]
                    && mine["pubkey"].as_str().is_some_and(|pubkey| {
                        pubkey.eq_ignore_ascii_case(signature["pubkey"].as_str().unwrap_or(""))
                    })
            })
            .unwrap_or_else(|| {
                panic!(
                    "{id}: the crate produced no signature for input {} and the expected pubkey",
                    signature["input"]
                )
            });
        let wanted_bytes = hex::decode(signature["signature"].as_str().expect("signature"))
            .expect("hex signature");
        let mine_bytes =
            hex::decode(mine["signature"].as_str().expect("signature")).expect("hex signature");
        assert!(
            mine_bytes.last() == wanted_bytes.last(),
            "{id}: signature of input {} has another sighash byte: expected {:02x?}, got {:02x?}",
            signature["input"],
            wanted_bytes.last(),
            mine_bytes.last()
        );
    }
    for signature in produced {
        valid_signature(id, &psbt, signature, "crate");
    }
}

/// Runs one vector: finds it, checks it against the schema, replays it, compares it.
fn find(id: &str) -> (&Path, &Value) {
    files()
        .iter()
        .find_map(|file| {
            file.value["vectors"]
                .as_array()
                .and_then(|vectors| vectors.iter().find(|vector| vector["id"] == id))
                .map(|vector| (file.path.as_path(), vector))
        })
        .unwrap_or_else(|| panic!("vector {id} is in no file under vectors/"))
}

pub fn run(id: &str) {
    let (path, vector) = find(id);
    check_schema(id, path, vector);
    let result = replay::replay(vector);
    for rule in vector["compare"].as_array().expect("checked by the schema") {
        match rule.as_str().expect("checked by the schema") {
            "exact" => exact(id, &vector["expected"], &result),
            "verify-signature" => verify_signature(id, vector, &result),
            "reject" => reject(id, &vector["expected"], &result),
            _ => unreachable!("checked by the schema"),
        }
    }
}

/// A vector whose input is outside the first slice: not replayed, only counted.
pub fn outside_slice(id: &str) {
    let (_, vector) = find(id);
    let tagged = vector["tags"].as_array().into_iter().flatten().any(|tag| {
        tag.as_str()
            .is_some_and(|tag| tag.starts_with("out of slice: "))
    });
    assert!(tagged, "{id} is not tagged outside the slice");
}

/// Prints, for the ledger, how many vectors are not replayed and why.
pub fn out_of_slice(reasons: &[(&str, usize)]) {
    for (reason, count) in reasons {
        println!("outside the slice, not replayed: {reason}: {count}");
    }
}
