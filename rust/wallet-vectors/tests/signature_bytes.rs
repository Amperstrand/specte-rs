//! The bytes of the signatures, where the other test of the crate asks whether they verify.
//! The legacy device signs with the nonce of RFC 6979, ground to a DER of 70 bytes at most,
//! and the crate signs the same bytes (#181). Held to it here over the vectors recorded from
//! the legacy signer, over the transactions the proof of #181 had the legacy simulator and
//! the port sign, and over the vectors of BIP-174 and of HWI that hold signatures made
//! without the grind.

use core::str::FromStr;
use std::path::Path;

use bitcoin::hex::FromHex;
use bitcoin::key::PublicKey;
use serde_json::Value;
use specte_wallet::error::Error;
use specte_wallet::key::{HdKey, Wif};
use specte_wallet::psbt::{self, Signed, Signer};
use specte_wallet::{mnemonic, path};

/// The test mnemonic of the stories.
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

/// One of the files of the repository, read as JSON.
fn read(relative: &str) -> Value {
    let at = Path::new(env!("CARGO_MANIFEST_DIR")).join(relative);
    let text =
        std::fs::read_to_string(&at).unwrap_or_else(|error| panic!("{}: {error}", at.display()));
    serde_json::from_str(&text).unwrap_or_else(|error| panic!("{}: {error}", at.display()))
}

/// One signing key of a vector, as `common::replay` reads it: an extended key text is the
/// keystore root; `wif` is one private key; `key` with a `path` is the key the root derives
/// on that path. Written here again because that module is the judge of the other vectors.
fn signer(key: &Value) -> Result<Signer, Error> {
    if let Some(text) = key.as_str() {
        return psbt::Signer::new(&HdKey::parse(text)?);
    }
    if let Some(text) = key.get("wif").and_then(Value::as_str) {
        return Signer::from_secret(&Wif::parse(text)?.secret);
    }
    let root = HdKey::parse(key["key"].as_str().ok_or(Error::ValueError)?)?;
    match key.get("path").and_then(Value::as_str) {
        None => Signer::new(&root),
        Some(text) => Signer::from_secret(&root.derive(&path::parse(text)?)?.secret_key()?),
    }
}

/// What a `psbt.sign` vector asks: the PSBT, the sighash type asked for, and the one input
/// asked for, if any.
struct Asked {
    psbt: bitcoin::Psbt,
    required: Option<u32>,
    input: Option<usize>,
}

fn asked(vector: &Value) -> Result<Asked, Error> {
    let given = &vector["given"];
    let text = given["psbt_base64"].as_str().ok_or(Error::ValueError)?;
    let number = |name: &str| -> Result<Option<u32>, Error> {
        match given.get(name) {
            None | Some(Value::Null) => Ok(None),
            Some(value) => value
                .as_u64()
                .and_then(|number| u32::try_from(number).ok())
                .map(Some)
                .ok_or(Error::ValueError),
        }
    };
    Ok(Asked {
        psbt: psbt::decode_base64(text)?,
        required: number("sighash")?,
        input: number("input")?.map(|index| index as usize),
    })
}

/// The signatures the crate adds to the PSBT of a vector for every key of it, a fresh PSBT
/// for each key: with the signer as it is, or without the grind.
fn signed(asked: &Asked, keys: &Value, grind: bool) -> Result<Vec<Signed>, Error> {
    let mut signed = Vec::new();
    for key in keys.as_array().ok_or(Error::ValueError)? {
        let mut psbt = asked.psbt.clone();
        let signer = signer(key)?;
        let signer = if grind {
            signer
        } else {
            signer.without_grinding()
        };
        signed.extend(match asked.input {
            Some(index) => signer.sign_input(&mut psbt, index, asked.required)?,
            None => signer.sign(&mut psbt, asked.required)?,
        });
    }
    Ok(signed)
}

/// A signature a file holds: the input, the public key and the bytes (DER with the sighash
/// byte).
struct Held {
    input: usize,
    pubkey: PublicKey,
    bytes: Vec<u8>,
}

fn held(input: usize, pubkey: &str, signature: &str) -> Held {
    Held {
        input,
        pubkey: PublicKey::from_str(pubkey).expect("the public key"),
        bytes: Vec::from_hex(signature).expect("the hex of the signature"),
    }
}

/// A signature of a vector: `{input, pubkey, sighash_type, signature}`.
fn held_of_vector(signature: &Value) -> Held {
    let text = |name: &str| signature[name].as_str().expect("a field of the signature");
    held(
        usize::try_from(
            signature["input"]
                .as_u64()
                .expect("the input of the signature"),
        )
        .expect("the input of the signature"),
        text("pubkey"),
        text("signature"),
    )
}

/// The one signature of `signed` made for an input with a public key.
fn the_one<'a>(signed: &'a [Signed], held: &Held) -> &'a Signed {
    signed
        .iter()
        .find(|signed| signed.input == held.input && signed.pubkey == held.pubkey)
        .unwrap_or_else(|| panic!("no signature for input {} and {}", held.input, held.pubkey))
}

/// Whether the R of a DER signature is high: 33 bytes, a zero in front of a number over
/// 2^255.
fn r_is_high(der: &[u8]) -> bool {
    der.len() > 3 && der[3] == 0x21
}

/// Every signature the legacy signer made for the 515 vectors of `vectors/legacy/signing.json`
/// is the signature of the crate, byte for byte: 264 signatures over 510 vectors, under the
/// six sighash types. The 5 the legacy refuses, the crate refuses with the same error.
#[test]
fn every_signature_of_the_legacy_signer_is_the_signature_of_the_crate() {
    let file = read("../../vectors/legacy/signing.json");
    assert_eq!(file["schema"], 1);
    assert_eq!(
        file["source"]["commit"],
        "8eab8c3db924fc4e925b7c5191e8e48a9fbcebaf"
    );
    assert_eq!(
        file["recorded"]["embit"]["commit"],
        "eb6104fd85d3becabba628756cd5e1b75619f3a1"
    );
    let (mut compared, mut refused, mut signatures) = (0, 0, 0);
    let (mut high, mut low) = (0, 0);
    for vector in file["vectors"].as_array().expect("the vectors") {
        let id = vector["id"].as_str().expect("the id of the vector");
        let asked = asked(vector).unwrap_or_else(|error| panic!("{id}: {error:?}"));
        let reject = vector["compare"]
            .as_array()
            .expect("the rules of the vector")
            .iter()
            .any(|rule| rule == "reject");
        let mut produced = Vec::new();
        let mut refusal: Option<Error> = None;
        for key in vector["given"]["keys"]
            .as_array()
            .expect("the keys of the vector")
        {
            let signer = signer(key).unwrap_or_else(|error| panic!("{id}: {error:?}"));
            let mut psbt = asked.psbt.clone();
            let result = match asked.input {
                Some(index) => signer.sign_input(&mut psbt, index, asked.required),
                None => signer.sign(&mut psbt, asked.required),
            };
            match result {
                Ok(signed) => produced.extend(signed),
                Err(error) => {
                    refusal = Some(error);
                    break;
                }
            }
        }
        if reject {
            let error =
                refusal.unwrap_or_else(|| panic!("{id}: the crate signs what the legacy refuses"));
            let wanted = vector["expected"]["error"]
                .as_str()
                .expect("the error of the vector");
            assert!(
                wanted == "any" || wanted == error.class(),
                "{id}: {error:?}, not the {wanted} of the legacy"
            );
            refused += 1;
            continue;
        }
        let wanted = vector["signatures"]
            .as_array()
            .unwrap_or_else(|| panic!("{id}: the vector holds no signature"));
        assert_eq!(
            produced.len(),
            wanted.len(),
            "{id}: {} signatures for {}",
            produced.len(),
            wanted.len()
        );
        for signature in wanted {
            let held = held_of_vector(signature);
            let mine = the_one(&produced, &held);
            assert_eq!(
                mine.signature, held.bytes,
                "{id}: the DER of the crate is not the legacy's"
            );
            assert_eq!(
                mine.sighash_type,
                u32::try_from(
                    signature["sighash_type"]
                        .as_u64()
                        .expect("the sighash type")
                )
                .expect("the sighash type")
            );
            assert!(mine.signature.len() <= 71, "{id}: a DER over 70 bytes");
            if r_is_high(&mine.signature) {
                high += 1;
            } else {
                low += 1;
            }
            signatures += 1;
        }
        compared += 1;
    }
    println!(
        "{compared} vectors compared, {refused} refused, {signatures} signatures ({low} with a low R, {high} with a high R in 70 bytes)"
    );
    assert_eq!((compared, refused, signatures), (510, 5, 264));
}

/// The twelve transactions the proof of #181 had the legacy simulator and the port sign, and
/// the one Bitcoin Core confirmed (`proof.json` of the experiment of 2026-12-10): the crate
/// gives the bytes of the oracle in each. Without the grind it gives the bytes the port
/// answered then: other bytes in the transactions whose first nonce is high, as the proof
/// says, and the same elsewhere.
#[test]
fn the_signatures_of_the_proof_are_the_bytes_of_the_oracle() {
    let proof =
        read("../../docs/research/experiments/2026-12-10-usb-wire-protocol/proof/proof.json");
    assert_eq!(
        proof["oracle"]["application"]["commit"],
        "fa39eb7f9787c59a2a7f47e7970b2f281be606cd"
    );
    assert_eq!(proof["findings"]["high_r"], "#181");
    let root =
        HdKey::from_seed(&mnemonic::to_seed(WORDS, "").expect("the seed of the test mnemonic"))
            .expect("the root of the test mnemonic");
    assert_eq!(
        root.my_fingerprint().expect("the fingerprint of the root"),
        [0x73, 0xc5, 0xda, 0x0a]
    );
    let signer = Signer::new(&root).expect("signer");
    let transcript = proof["transcript"].as_array().expect("the transcript");
    let step = |name: &str| {
        transcript
            .iter()
            .find(|step| step["name"] == name)
            .unwrap_or_else(|| panic!("no step {name} in the proof"))
    };
    let twelve = step("sign, twelve transactions");
    let confirmed = step("sign, confirmed");
    let rows = twelve["rows"].as_array().expect("the rows of the step");
    assert_eq!(rows.len(), 12);
    let (mut same, mut other) = (0, 0);
    for row in rows.iter().chain(std::iter::once(confirmed)) {
        let name = row["name"].as_str().expect("the name of the row");
        let written = row["writes"]
            .as_array()
            .expect("what the host wrote")
            .iter()
            .map(|write| write.as_str().expect("a line of the host"))
            .collect::<String>();
        let request = written
            .strip_prefix("sign ")
            .unwrap_or_else(|| panic!("{name}: not a sign request"))
            .trim();
        // what Core read back of the transaction each of the two signed: the signature and its key
        let read_back = |of: usize| {
            let read = &row["core"][of]["signatures"][0];
            held(
                0,
                read[1].as_str().expect("the public key"),
                read[0].as_str().expect("the signature"),
            )
        };
        let (oracle, port) = (read_back(0), read_back(1));
        let (mut once, mut twice) = (
            psbt::decode_base64(request).expect("the PSBT of the request"),
            psbt::decode_base64(request).expect("the PSBT of the request"),
        );
        let ground = signer.sign_input(&mut once, 0, None).expect("signed");
        let plain = signer
            .clone()
            .without_grinding()
            .sign_input(&mut twice, 0, None)
            .expect("signed");
        assert_eq!((ground.len(), plain.len()), (1, 1), "{name}");
        assert_eq!(
            ground[0].signature, oracle.bytes,
            "{name}: the bytes of the crate are not the bytes of the oracle"
        );
        assert_eq!(
            plain[0].signature, port.bytes,
            "{name}: the first nonce does not give the bytes the port answered"
        );
        assert_eq!(oracle.pubkey, port.pubkey, "{name}");
        assert!(
            !r_is_high(&oracle.bytes),
            "{name}: the oracle signs a high R"
        );
        assert!(ground[0].signature.len() <= 71, "{name}");
        // the proof says itself whether the two answers were the same bytes
        let was_the_same = match row.get("same_bytes") {
            Some(same) => same.as_bool().expect("same_bytes"),
            None => row["the_same_bytes"].as_bool().expect("the_same_bytes"),
        };
        assert_eq!(was_the_same, oracle.bytes == port.bytes, "{name}");
        if let Some(high) = row.get("high_r") {
            assert_eq!(
                high,
                &serde_json::json!([r_is_high(&oracle.bytes), r_is_high(&port.bytes)]),
                "{name}: the flags of a high R in the proof"
            );
        }
        if oracle.bytes == port.bytes {
            same += 1;
        } else {
            other += 1;
        }
    }
    assert_eq!(
        (same, other),
        (6, 7),
        "the same bytes in 6, other bytes in 7"
    );
}

/// The public vectors that hold the bytes of their signatures were made without the grind:
/// the three of BIP-174 (`bip174-005` to `007`), whose rule compares the bytes, and the two
/// signer cases of HWI (`hwi-001`, `hwi-002`), whose rule only verifies them. The signer that
/// grinds gives other bytes for the three signatures whose R is high, and the same bytes for
/// the other nine. The signer without the grind gives all twelve, which is why
/// `common::replay` signs the vectors of BIP-174 that way. The vectors are not touched.
#[test]
fn the_signatures_made_without_the_grind() {
    let sources = [
        (
            "../../vectors/external/bip174.json",
            "c597d68e983096f623817c9feb1692d46722eb89",
            &[
                "psbt.sign/bip174-005",
                "psbt.sign/bip174-006",
                "psbt.sign/bip174-007",
            ][..],
            (6, 2),
        ),
        (
            "../../vectors/external/hwi_psbt.json",
            "e63a0af2bf5c7c60b8cc71d99aba59068e8be0f0",
            &["psbt.sign/hwi-001", "psbt.sign/hwi-002"][..],
            (3, 1),
        ),
    ];
    for (at, commit, ids, counts) in sources {
        let file = read(at);
        assert_eq!(file["schema"], 1);
        assert_eq!(file["source"]["commit"], commit);
        let (mut seen, mut same, mut other) = (Vec::new(), 0, 0);
        for vector in file["vectors"].as_array().expect("the vectors") {
            if vector["kind"] != "psbt.sign" {
                continue;
            }
            // BIP-174 names the signatures in `expected`; HWI keeps them apart from it
            let wanted = vector["expected"]
                .get("signatures")
                .or_else(|| vector.get("signatures"))
                .and_then(Value::as_array);
            let Some(wanted) = wanted else {
                continue;
            };
            let id = vector["id"].as_str().expect("the id of the vector");
            seen.push(id);
            let asked = asked(vector).unwrap_or_else(|error| panic!("{id}: {error:?}"));
            let ground = signed(&asked, &vector["given"]["keys"], true)
                .unwrap_or_else(|error| panic!("{id}: {error:?}"));
            let plain = signed(&asked, &vector["given"]["keys"], false)
                .unwrap_or_else(|error| panic!("{id}: {error:?}"));
            assert_eq!(
                (ground.len(), plain.len()),
                (wanted.len(), wanted.len()),
                "{id}"
            );
            for signature in wanted {
                let held = held_of_vector(signature);
                let mine = the_one(&ground, &held);
                assert_eq!(
                    the_one(&plain, &held).signature,
                    held.bytes,
                    "{id}: the signature without the grind is not the one of the vector"
                );
                if mine.signature == held.bytes {
                    same += 1;
                } else {
                    other += 1;
                    // the signature of the vector has a high R; the one of the crate is valid,
                    // low, and made for the same sighash type
                    assert!(r_is_high(&held.bytes), "{id}");
                    assert!(!r_is_high(&mine.signature), "{id}");
                    assert!(mine.signature.len() <= 71, "{id}");
                    assert_eq!(mine.signature.last(), held.bytes.last(), "{id}");
                    assert!(
                        psbt::verify_signature(
                            &asked.psbt,
                            held.input,
                            &held.pubkey,
                            &mine.signature
                        )
                        .expect("the digest"),
                        "{id}: the signature of the crate does not verify"
                    );
                }
            }
        }
        assert_eq!(seen, ids, "{at}");
        assert_eq!(
            (same, other),
            counts,
            "{at}: the same bytes in one, other bytes in the other"
        );
    }
}
