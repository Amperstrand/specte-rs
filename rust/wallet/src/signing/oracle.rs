//! The answers of the legacy simulator, kept in `oracle_answers.json` beside this file
//! (`rust/board/tools/legacy_answers.py record`: the tree `fa39eb7` on the wire, the test
//! mnemonic of the stories, transactions of Bitcoin Core on regtest), replayed through the
//! signer of the port. For every input of every case the vectors name the digest, the
//! derivation, the DER signature the oracle answered and the counter it ground (`grinds`: 0
//! when its first nonce gave an R under 2^225). The first four tests need nothing but what the
//! crate gives: the signer (`Signer::sign`), the nonce functions of `secp256k1`, and the
//! digest of `Psbt::sighash_ecdsa`.

use alloc::string::String;
use alloc::vec::Vec;

use bitcoin::bip32::{ChildNumber, DerivationPath};
use bitcoin::hex::FromHex;
use bitcoin::key::PublicKey;
use bitcoin::psbt::Psbt;
use bitcoin::psbt::PsbtSighashType;
use bitcoin::secp256k1::{All, Message, Secp256k1, SecretKey};
use bitcoin::sighash::{EcdsaSighashType, SighashCache};
use core::str::FromStr;
use serde_json::Value;

use crate::key::HdKey;
use crate::path::HARDENED;
use crate::psbt::{self, Signer};

/// The vectors: the file is read by the compiler, so the tests cannot run without it.
const ORACLE: &str = include_str!("oracle_answers.json");
/// The tree of the legacy the vectors are the oracle's of (the tree the stories were made on).
const TREE: &str = "fa39eb7f9787c59a2a7f47e7970b2f281be606cd";
/// The test mnemonic of the stories (public).
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
/// The longest DER the legacy takes from a first nonce, and the last counter it tries (embit
/// `src/embit/ec.py:218-232`): the numbers of the rule, written here, so that the tests that
/// hold the code of today to the oracle need nothing the branch adds.
const OVER: usize = 70;
const AT_MOST: u32 = 200;
/// The cases hold more signatures than the proof of the wire signs, and as many whose first
/// nonce is low as ones the legacy grinds: a set without the second kind would pass a signer
/// that never grinds.
const LEAST_GROUND: usize = 10;

/// One input the oracle signed.
struct Row {
    index: usize,
    path: Vec<u32>,
    pubkey: PublicKey,
    sighash: u32,
    digest: [u8; 32],
    der: Vec<u8>,
    first_nonce_bytes: usize,
    grinds: u32,
}

/// One request the oracle answered.
struct Case {
    name: String,
    request: Vec<u8>,
    oracle: Vec<u8>,
    rows: Vec<Row>,
}

fn words(text: &str) -> Vec<u32> {
    DerivationPath::from_str(text)
        .expect("a derivation")
        .into_iter()
        .map(|step| match step {
            ChildNumber::Normal { index } => *index,
            ChildNumber::Hardened { index } => *index + HARDENED,
        })
        .collect()
}

/// What a base64 text of the vectors holds, as the port reads a request.
fn bytes_of(text: &str) -> Vec<u8> {
    use bitcoin::base64::Engine;
    bitcoin::base64::engine::general_purpose::STANDARD
        .decode(text.split_whitespace().collect::<String>().as_bytes())
        .unwrap_or_else(|error| panic!("not base64: {error:?}"))
}

fn cases() -> Vec<Case> {
    let vectors: Value = serde_json::from_str(ORACLE).expect("the vectors parse");
    assert_eq!(
        vectors["legacy"]["tree"], TREE,
        "the vectors say whose they are"
    );
    assert_eq!(
        vectors["oracle"]["application"]["commit"], TREE,
        "the oracle is that tree"
    );
    vectors["cases"]
        .as_array()
        .expect("cases")
        .iter()
        .map(|case| {
            let name = case["name"].as_str().expect("name").to_string();
            let request = bytes_of(case["request"].as_str().expect("request"));
            let oracle = bytes_of(case["oracle"].as_str().expect("oracle"));
            let rows = case["inputs"]
                .as_array()
                .expect("inputs")
                .iter()
                .map(|row| {
                    let digest =
                        Vec::<u8>::from_hex(row["digest"].as_str().expect("digest")).expect("hex");
                    Row {
                        index: row["index"].as_u64().expect("index") as usize,
                        path: words(row["path"].as_str().expect("path")),
                        pubkey: PublicKey::from_slice(
                            &Vec::<u8>::from_hex(row["pubkey"].as_str().expect("pubkey"))
                                .expect("hex"),
                        )
                        .expect("a public key"),
                        sighash: row["sighash"].as_u64().expect("sighash") as u32,
                        digest: digest.try_into().expect("32 bytes"),
                        der: Vec::<u8>::from_hex(row["der"].as_str().expect("der")).expect("hex"),
                        first_nonce_bytes: row["first_nonce_bytes"].as_u64().expect("first nonce")
                            as usize,
                        grinds: row["grinds"].as_u64().expect("grinds") as u32,
                    }
                })
                .collect();
            Case {
                name,
                request,
                oracle,
                rows,
            }
        })
        .collect()
}

fn the_root() -> HdKey {
    crate::mnemonic::root_key(WORDS, "").expect("the root of the test mnemonic")
}

/// The digest `Psbt::sighash_ecdsa` computes for an input with the sighash type of the row.
fn digest_of(psbt: &mut Psbt, row: &Row) -> bitcoin::secp256k1::Message {
    let saved = psbt.inputs[row.index].sighash_type;
    psbt.inputs[row.index].sighash_type = Some(PsbtSighashType::from(
        EcdsaSighashType::from_standard(row.sighash).expect("a standard type"),
    ));
    let mut cache = SighashCache::new(psbt.unsigned_tx.clone());
    let message = psbt
        .sighash_ecdsa(row.index, &mut cache)
        .expect("the digest")
        .0;
    psbt.inputs[row.index].sighash_type = saved;
    message
}

/// The key of the test mnemonic on the path of a row, and its digest.
fn key_of(
    root: &HdKey,
    secp: &Secp256k1<All>,
    row: &Row,
) -> (SecretKey, bitcoin::secp256k1::Message) {
    let key = root.derive_with(&row.path, secp).expect("the path");
    assert_eq!(
        key.public_key_with(secp).expect("key"),
        row.pubkey,
        "the key of the path"
    );
    (
        key.secret_key().expect("private"),
        bitcoin::secp256k1::Message::from_digest(row.digest),
    )
}

/// Every signature is the oracle's, byte for byte, through the signer: on the code of
/// 2026-12-11 (`secp.sign_ecdsa` alone) the inputs the oracle ground gave another DER.
#[test]
fn every_signature_is_the_signature_of_the_oracle() {
    let secp = Secp256k1::new();
    let root = the_root();
    let signer = Signer::new_with(&secp, &root).expect("signer");
    let (mut signed, mut ground) = (0, 0);
    for case in cases() {
        let mut psbt = psbt::decode(&case.request).expect("the request");
        let signatures = signer
            .sign(&mut psbt, None)
            .unwrap_or_else(|error| panic!("{}: {error:?}", case.name));
        for row in &case.rows {
            let label = format!("{}: input {}", case.name, row.index);
            assert_eq!(
                digest_of(&mut psbt, row),
                Message::from_digest(row.digest),
                "{label}: the digest"
            );
            let (_, message) = key_of(&root, &secp, row);
            secp.verify_ecdsa(
                &message,
                &bitcoin::secp256k1::ecdsa::Signature::from_der(&row.der).expect("DER"),
                &row.pubkey.inner,
            )
            .expect("{label}: the signature of the oracle verifies on its digest");
            let mut expected = row.der.clone();
            expected.push(row.sighash as u8);
            let mine = signatures
                .iter()
                .find(|signed| signed.input == row.index && signed.pubkey == row.pubkey)
                .unwrap_or_else(|| panic!("{label}: the port signed nothing there"));
            assert_eq!(
                mine.signature, expected,
                "{label}: the DER of the port is the oracle's"
            );
            signed += 1;
            ground += usize::from(row.grinds > 0);
        }
    }
    assert!(signed >= 40, "{signed} signatures replayed");
    assert!(
        ground >= LEAST_GROUND,
        "{ground} of them ground by the oracle"
    );
}

/// The set holds the cases that differ today: the first nonce of the crate's plain
/// `sign_ecdsa` gives a DER over 70 bytes exactly on the inputs the oracle ground, and the
/// counter the vectors name is the one whose nonce gave the oracle's signature.
#[test]
fn the_first_nonce_is_high_exactly_where_the_oracle_grounds() {
    let secp = Secp256k1::new();
    let root = the_root();
    let (mut low, mut high, mut counters) = (0, 0, 0);
    for case in cases() {
        for row in &case.rows {
            let label = format!("{}: input {}", case.name, row.index);
            let (secret, message) = key_of(&root, &secp, row);
            let first = secp.sign_ecdsa(&message, &secret).serialize_der().len();
            assert_eq!(first, row.first_nonce_bytes, "{label}: the first nonce");
            assert_eq!(
                first > OVER,
                row.grinds > 0,
                "{label}: over 70 bytes is a grind"
            );
            if row.grinds == 0 {
                low += 1;
                continue;
            }
            high += 1;
            counters = counters.max(row.grinds as usize);
            let mut noncedata = [0u8; 32];
            noncedata[..4].copy_from_slice(&row.grinds.to_le_bytes());
            let ground = secp
                .sign_ecdsa_with_noncedata(&message, &secret, &noncedata)
                .serialize_der();
            assert_eq!(
                &ground[..],
                row.der,
                "{label}: the counter {} of the vectors",
                row.grinds
            );
        }
    }
    assert!(
        low >= LEAST_GROUND && high >= LEAST_GROUND,
        "{low} low, {high} high"
    );
    assert!(
        counters >= 2,
        "a counter past the first is in the set (the largest is {counters})"
    );
}

/// A grinding with a first counter and an endianness of its own, for the mutants: the loop
/// of [`sign_digest`] on the nonce functions of the crate.
fn grind(
    secp: &Secp256k1<All>,
    message: &bitcoin::secp256k1::Message,
    secret: &SecretKey,
    from: u32,
    big_endian: bool,
) -> bitcoin::secp256k1::ecdsa::Signature {
    let mut signature = secp.sign_ecdsa(message, secret);
    let mut counter = from;
    while signature.serialize_der().len() > OVER {
        let mut noncedata = [0u8; 32];
        let bytes = if big_endian {
            counter.to_be_bytes()
        } else {
            counter.to_le_bytes()
        };
        noncedata[..4].copy_from_slice(&bytes);
        signature = secp.sign_ecdsa_with_noncedata(message, secret, &noncedata);
        counter += 1;
        if counter > from + AT_MOST - 1 {
            break;
        }
    }
    signature
}

type Mutant = fn(
    &Secp256k1<All>,
    &bitcoin::secp256k1::Message,
    &SecretKey,
) -> bitcoin::secp256k1::ecdsa::Signature;

/// Three mutants of the grinding differ from the oracle on inputs it ground — at least one,
/// and none it did not ground: the loop removed (the signer of 2026-12-11), the counter begun
/// at 0, and the counter in big-endian. The two last give other bytes on other inputs too,
/// where their first nonce already has a low R.
#[test]
fn three_mutants_of_the_grinding_differ_from_the_oracle() {
    let mutants: [(&str, Mutant); 3] = [
        ("the loop removed", |secp, message, secret| {
            secp.sign_ecdsa(message, secret)
        }),
        ("the counter begun at 0", |secp, message, secret| {
            grind(secp, message, secret, 0, false)
        }),
        ("the counter in big-endian", |secp, message, secret| {
            grind(secp, message, secret, 1, true)
        }),
    ];
    let secp = Secp256k1::new();
    let root = the_root();
    for (name, mutant) in mutants {
        let (mut differs, mut ground, mut first) = (0, 0, String::new());
        for case in cases() {
            for row in &case.rows {
                let (secret, message) = key_of(&root, &secp, row);
                if mutant(&secp, &message, &secret).serialize_der()[..] != row.der[..] {
                    if differs == 0 {
                        first = format!("{}: input {}", case.name, row.index);
                    }
                    differs += 1;
                }
                ground += usize::from(row.grinds > 0);
            }
        }
        assert!(ground > 0, "the set holds inputs the oracle ground");
        assert!(differs > 0, "{name}: it gives the bytes of the oracle on every input ground: the vectors cannot tell it from the port");
        assert!(
            differs <= ground,
            "{name}: it differs on an input the oracle did not ground"
        );
        // said for the record: a mutant that tries another nonce first differs only where that
        // nonce gives a low R (14 of the 23 inputs ground with the counter at 0, on the vectors
        // of 2026-12-11); the others differ wherever the oracle ground
        eprintln!("{name}: differs on {differs} of {ground} inputs ground; the first: {first}");
    }
}

/// The signer never answers a DER over 70 bytes, and the answer of the port is the oracle's
/// bytes: the global map as the request holds it, and of every input the utxo, the
/// signatures and the scripts.
#[test]
fn the_answer_is_the_bytes_of_the_oracle() {
    let secp = Secp256k1::new();
    let root = the_root();
    let signer = Signer::new_with(&secp, &root).expect("signer");
    let mut count = 0;
    for case in cases() {
        let mut psbt = psbt::decode(&case.request).expect("the request");
        for signature in signer.sign(&mut psbt, None).expect("signed") {
            assert!(
                signature.signature.len() <= OVER + 1,
                "{}: a high R",
                case.name
            );
        }
        let sent = psbt::global(&case.request).expect("the global map of the request");
        let answer =
            psbt::answer(sent, &psbt).unwrap_or_else(|error| panic!("{}: {error:?}", case.name));
        assert_eq!(
            answer, case.oracle,
            "{}: the answer of the port is the oracle's",
            case.name
        );
        count += 1;
    }
    assert!(count >= 8);
}

/// What the oracle's answers hold, read with the crate: the rule the port follows, said on
/// the oracle's bytes and not on the port's.
#[test]
fn the_answers_of_the_oracle_hold_the_global_map_and_the_essentials_alone() {
    let mut answers = 0;
    for case in cases() {
        let request = psbt::decode(&case.request).expect("the request");
        let oracle = psbt::decode(&case.oracle).expect("the answer");
        let name = &case.name;
        assert_eq!(
            psbt::global(&case.oracle).expect("global"),
            psbt::global(&case.request).expect("global"),
            "{name}: the global map is the request's bytes"
        );
        assert_eq!(oracle.inputs.len(), request.inputs.len(), "{name}");
        assert_eq!(oracle.outputs.len(), request.outputs.len(), "{name}");
        for (asked, answered) in request.inputs.iter().zip(&oracle.inputs) {
            assert!(
                answered.non_witness_utxo.is_none(),
                "{name}: no non-witness utxo goes back"
            );
            assert!(
                answered.bip32_derivation.is_empty(),
                "{name}: no derivation goes back"
            );
            assert!(
                answered.unknown.is_empty()
                    && answered.final_script_sig.is_none()
                    && answered.final_script_witness.is_none(),
                "{name}"
            );
            assert_eq!(
                answered.witness_utxo, asked.witness_utxo,
                "{name}: the witness utxo stays"
            );
            assert_eq!(
                answered.redeem_script, asked.redeem_script,
                "{name}: the redeem script stays"
            );
            assert_eq!(
                answered.witness_script, asked.witness_script,
                "{name}: the witness script stays"
            );
            assert_eq!(
                answered.sighash_type, asked.sighash_type,
                "{name}: the sighash type stays"
            );
            assert!(
                !answered.partial_sigs.is_empty(),
                "{name}: a signature on every input"
            );
        }
        for (asked, answered) in request.outputs.iter().zip(&oracle.outputs) {
            assert_eq!(
                *answered,
                Default::default(),
                "{name}: nothing of an output goes back, not even {}",
                asked.unknown.len()
            );
        }
        answers += 1;
    }
    assert!(answers >= 8);
}
