//! One JSON object per line in, one JSON object per line out.
//! `tools/wallet_vectors/core_check.py` uses it to drive the crate from a Python process
//! against a regtest node. Commands: `accounts` (three account keys of a mnemonic),
//! `address` (the scripts of a form at an index), `sign`, `finalize`, `extract`.

use std::io::{self, BufRead, Write};

use bitcoin::key::PublicKey;
use bitcoin::ScriptBuf;
use serde_json::{json, Value};
use specte_wallet::key::HdKey;
use specte_wallet::network::{self, Network};
use specte_wallet::psbt;
use specte_wallet::{mnemonic, path::HARDENED, Error};

/// The testnet versions of an extended key.
const TPRV: [u8; 4] = [0x04, 0x35, 0x83, 0x94];
const TPUB: [u8; 4] = [0x04, 0x35, 0x87, 0xcf];

/// A form: the scriptPubKey that gets funded and what a PSBT needs to spend it.
struct Form {
    script_pubkey: ScriptBuf,
    redeem: Option<ScriptBuf>,
    witness: Option<ScriptBuf>,
    keys: Vec<(PublicKey, String)>,
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|byte| format!("{byte:02x}")).collect()
}

fn form(name: &str, keys: Vec<(PublicKey, String)>) -> Result<Form, Error> {
    let (first, all) = (keys[0].0, keys);
    let sorted = name.contains("sorted");
    let mut members = all;
    if sorted {
        members.sort_by_key(|(key, _)| key.to_bytes());
    }
    let multi = || {
        let mut builder = bitcoin::script::Builder::new().push_int(2);
        for (key, _) in &members {
            builder = builder.push_key(key);
        }
        builder
            .push_int(3)
            .push_opcode(bitcoin::opcodes::all::OP_CHECKMULTISIG)
            .into_script()
    };
    Ok(match name {
        "pkh" => Form {
            script_pubkey: network::p2pkh(&first),
            redeem: None,
            witness: None,
            keys: members,
        },
        "wpkh" => Form {
            script_pubkey: network::p2wpkh(&first),
            redeem: None,
            witness: None,
            keys: members,
        },
        "sh(wpkh)" => Form {
            script_pubkey: network::p2sh(&network::p2wpkh(&first)),
            redeem: Some(network::p2wpkh(&first)),
            witness: None,
            keys: members,
        },
        "wsh(multi)" | "wsh(sortedmulti)" => {
            let script = multi();
            Form {
                script_pubkey: network::p2wsh(&script),
                redeem: None,
                witness: Some(script),
                keys: members,
            }
        }
        "sh(multi)" | "sh(sortedmulti)" => {
            let script = multi();
            Form {
                script_pubkey: network::p2sh(&script),
                redeem: Some(script),
                witness: None,
                keys: members,
            }
        }
        "sh(wsh(multi))" | "sh(wsh(sortedmulti))" => {
            let script = multi();
            let witness = network::p2wsh(&script);
            Form {
                script_pubkey: network::p2sh(&witness),
                redeem: Some(witness),
                witness: Some(script),
                keys: members,
            }
        }
        _ => return Err(Error::ValueError),
    })
}

fn run(job: &Value) -> Result<Value, Error> {
    let text = |name: &str| {
        job[name]
            .as_str()
            .unwrap_or_else(|| panic!("job without {name}"))
    };
    match text("cmd") {
        "accounts" => {
            let root = HdKey::from_seed(&mnemonic::to_seed(text("mnemonic"), "")?)?;
            let coin = job["coin"].as_u64().expect("coin") as u32;
            let mut accounts = Vec::new();
            for account in 0..3u32 {
                let key = root.derive(&[
                    48 + HARDENED,
                    coin + HARDENED,
                    account + HARDENED,
                    2 + HARDENED,
                ])?;
                accounts.push(json!({
                    "xprv": key.to_base58(Some(TPRV))?,
                    "xpub": key.to_public()?.to_base58(Some(TPUB))?,
                    "fingerprint": hex(&key.my_fingerprint()?),
                }));
            }
            Ok(json!({ "accounts": accounts }))
        }
        "address" => {
            let index = job["index"].as_u64().expect("index") as u32;
            let keys = job["xpubs"]
                .as_array()
                .expect("xpubs")
                .iter()
                .map(|xpub| {
                    let key = HdKey::parse(xpub.as_str().expect("xpub"))?;
                    Ok((
                        key.derive(&[0, index])?.public_key()?,
                        hex(&key.my_fingerprint()?),
                    ))
                })
                .collect::<Result<Vec<_>, Error>>()?;
            let form = form(text("form"), keys)?;
            Ok(json!({
                "address": Network::Regtest.address(&form.script_pubkey)?.to_string(),
                "script_pubkey": hex(form.script_pubkey.as_bytes()),
                "redeem_script": form.redeem.as_ref().map(|script| hex(script.as_bytes())),
                "witness_script": form.witness.as_ref().map(|script| hex(script.as_bytes())),
                "pubkeys": form.keys.iter().map(|(key, _)| hex(&key.to_bytes())).collect::<Vec<_>>(),
                "derivations": form.keys.iter().map(|(_, fingerprint)| json!([fingerprint, index])).collect::<Vec<_>>(),
            }))
        }
        "sign" => {
            let mut psbt = psbt::decode_base64(text("psbt"))?;
            // `inputs` limits the signatures kept; the others are signed with SIGHASH_ALL
            // (their digest does not depend on it) and dropped again
            let chosen: Vec<usize> = match job.get("inputs") {
                Some(Value::Array(items)) => items
                    .iter()
                    .map(|item| item.as_u64().expect("input") as usize)
                    .collect(),
                _ => (0..psbt.inputs.len()).collect(),
            };
            for key in job["keys"].as_array().expect("keys") {
                let signer = psbt::Signer::new(&HdKey::parse(key.as_str().expect("key"))?)?;
                if chosen.len() == psbt.inputs.len() {
                    signer.sign(&mut psbt, None)?;
                    continue;
                }
                let mut copy = psbt.clone();
                for (index, input) in copy.inputs.iter_mut().enumerate() {
                    if !chosen.contains(&index) {
                        input.sighash_type = Some(bitcoin::psbt::PsbtSighashType::from(
                            bitcoin::sighash::EcdsaSighashType::All,
                        ));
                    }
                }
                signer.sign(&mut copy, None)?;
                for index in &chosen {
                    psbt.inputs[*index].partial_sigs = copy.inputs[*index].partial_sigs.clone();
                }
            }
            let signed: usize = chosen
                .iter()
                .map(|index| psbt.inputs[*index].partial_sigs.len())
                .sum();
            Ok(json!({ "psbt": psbt::encode_base64(&psbt), "signed": signed }))
        }
        "finalize" => {
            let psbt = psbt::finalize(&psbt::decode_base64(text("psbt"))?)?;
            Ok(json!({ "psbt": psbt::encode_base64(&psbt) }))
        }
        "extract" => {
            let transaction = psbt::extract(&psbt::decode_base64(text("psbt"))?)?;
            Ok(json!({ "tx": hex(&psbt::transaction_bytes(&transaction)) }))
        }
        other => panic!("unknown command {other}"),
    }
}

fn main() {
    for line in io::stdin().lock().lines() {
        let job: Value = serde_json::from_str(&line.expect("line")).expect("JSON line");
        let answer = match run(&job) {
            Ok(answer) => answer,
            Err(error) => json!({ "error": format!("{error:?}"), "class": error.class() }),
        };
        println!("{answer}");
        io::stdout().flush().expect("stdout");
    }
}
