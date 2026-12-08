//! The recorded examples of the spec against the real wallet: for every command that
//! has an example, what the legacy answered is what the wallet answers, and for `sign`
//! the signatures are the recorded ones. The rest of the file is the device flow on
//! PSBTs built here: the pages of the confirmation, the choices at the signature, the
//! wallets of one device, and what is refused.

use bitcoin::hashes::{sha256d, Hash};
use bitcoin::key::Secp256k1;
use bitcoin::psbt::{Input, Psbt, PsbtSighashType};
use bitcoin::secp256k1::SecretKey;
use bitcoin::sighash::EcdsaSighashType;
use bitcoin::{Amount, OutPoint, PublicKey, ScriptBuf, Sequence, Transaction, TxIn, TxOut, Txid};
use core::str::FromStr;
use specte_crypto::{OsEntropy, RealCrypto};
use specte_model::{Crypto, Sighash};
use specte_wallet::network::{self, Network};
use specte_wallet::path::HARDENED;
use specte_wallet::psbt::{self, Signer};

/// The spec of the model, where the recorded answers are.
const SPEC: &str = include_str!("../../model/spec.json");

/// The test mnemonic of the spec.
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

/// The account key of the test mnemonic at `m/44h/1h/0h`.
const TPUB44: &str = "tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba";

/// The account of the default wallet, `84h/1h/0h`.
const DEFAULT: [u32; 3] = [84 + HARDENED, 1 + HARDENED, HARDENED];

/// The account of the `Legacy` wallet of the stories, `44h/1h/0h`.
const LEGACY: [u32; 3] = [44 + HARDENED, 1 + HARDENED, HARDENED];

/// `request` and `response` of the example of a command.
fn example(command: &str) -> (String, String) {
    let spec = serde_json::from_str::<serde_json::Value>(SPEC).expect("spec");
    let example = &spec["commands"][command]["example"];
    (
        example["request"].as_str().expect("request").to_string(),
        example["response"].as_str().expect("response").to_string(),
    )
}

/// The wallet with the key of the test mnemonic, on regtest as the stories are.
fn wallet() -> RealCrypto {
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(OsEntropy));
    crypto.load_words(WORDS).expect("loaded");
    crypto
}

/// The request of the `sign` example without its command word.
fn example_psbt() -> String {
    example("sign")
        .0
        .strip_prefix("sign ")
        .expect("sign ")
        .to_string()
}

/// An input of a request: what it spends, and the derivation it names.
#[derive(Clone)]
struct Spend {
    script: ScriptBuf,
    key: PublicKey,
    fingerprint: [u8; 4],
    path: Vec<u32>,
    sat: u64,
}

/// An address of an account of the key, as an input: the address at `branch/index`.
fn spend(crypto: &RealCrypto, account: &[u32], branch: u32, index: u32, sat: u64) -> Spend {
    let mut path = account.to_vec();
    path.extend([branch, index]);
    let key = crypto
        .key()
        .expect("key")
        .derive(&path)
        .expect("derived")
        .public_key_with(&Secp256k1::new())
        .expect("public key");
    Spend {
        script: network::p2wpkh(&key),
        key,
        fingerprint: crypto.key().expect("key").fingerprint(),
        path,
        sat,
    }
}

/// A PSBT as the host sends it: every input funded with a witness utxo and named with
/// a derivation, one output per payment, nothing signed, locktime disabled.
fn request(spends: &[Spend], pays: &[TxOut]) -> String {
    let tx = Transaction {
        version: bitcoin::transaction::Version::TWO,
        lock_time: bitcoin::absolute::LockTime::ZERO,
        input: spends
            .iter()
            .enumerate()
            .map(|(at, _)| TxIn {
                previous_output: OutPoint {
                    txid: Txid::from_raw_hash(sha256d::Hash::hash(&[at as u8; 32])),
                    vout: 0,
                },
                script_sig: ScriptBuf::new(),
                sequence: Sequence::MAX,
                witness: bitcoin::Witness::default(),
            })
            .collect(),
        output: pays.to_vec(),
    };
    let mut psbt = Psbt::from_unsigned_tx(tx).expect("psbt");
    for (at, spend) in spends.iter().enumerate() {
        let mut input = Input {
            witness_utxo: Some(TxOut {
                value: Amount::from_sat(spend.sat),
                script_pubkey: spend.script.clone(),
            }),
            ..Input::default()
        };
        input.bip32_derivation.insert(
            spend.key.inner,
            (
                bitcoin::bip32::Fingerprint::from(spend.fingerprint),
                spend
                    .path
                    .iter()
                    .map(|index| bitcoin::bip32::ChildNumber::from(*index))
                    .collect(),
            ),
        );
        psbt.inputs[at] = input;
    }
    psbt::encode_base64(&psbt)
}

/// An output to an address nobody of the device knows: never change.
fn pay(sat: u64) -> TxOut {
    let secret = SecretKey::from_slice(&[9; 32]).expect("a secret key");
    let key = PublicKey::new(bitcoin::secp256k1::PublicKey::from_secret_key(
        &Secp256k1::new(),
        &secret,
    ));
    TxOut {
        value: Amount::from_sat(sat),
        script_pubkey: network::p2wpkh(&key),
    }
}

/// A partial signature as the wire has it: DER, then the sighash type.
fn der(signature: &bitcoin::ecdsa::Signature) -> Vec<u8> {
    let mut bytes = signature.signature.serialize_der().to_vec();
    bytes.push(signature.sighash_type.to_u32() as u8);
    bytes
}

/// The address an output pays to.
fn address(output: &TxOut) -> String {
    Network::Regtest
        .address(&output.script_pubkey)
        .expect("address")
        .to_string()
}

/// The signatures of a PSBT, per input.
fn signatures(text: &str) -> Vec<Vec<bitcoin::ecdsa::Signature>> {
    let psbt = psbt::decode_base64(text).expect("psbt");
    psbt.inputs
        .iter()
        .map(|input| input.partial_sigs.values().cloned().collect())
        .collect()
}

/// For every command that has an example of the key, the wallet answers what the
/// legacy answered.
#[test]
fn the_examples_of_the_key_are_answered_as_recorded() {
    for command in ["fingerprint", "xpub", "listwallets"] {
        let (request, recorded) = example(command);
        let (name, args) = request.split_once(' ').unwrap_or((&request, ""));
        assert_eq!(
            wallet().answer(name, args, "regtest").expect("answered"),
            recorded,
            "{command}"
        );
    }
}

/// The pages of the confirmation for the example, and its signature: what the wallet
/// signs is the partial signature the legacy recorded (the PSBT around it is the
/// serialization of the `bitcoin` crate, not the one of the legacy).
#[test]
fn the_example_is_reviewed_and_signed_as_recorded() {
    let mut crypto = wallet();
    let review = crypto.review(&example_psbt(), "regtest").expect("reviewed");
    assert_eq!((review.inputs, review.signed), (1, 0));
    assert!(!review.custom_sighash && !review.only_custom_sighash && !review.unknown_wallet);
    assert_eq!(review.summary, "0.98998026 tBTC\nfrom \"Default\"");
    let psbt = psbt::decode_base64(&example_psbt()).expect("psbt");
    let outside = address(&psbt.unsigned_tx.output[1]);
    let change = address(&psbt.unsigned_tx.output[0]);
    assert_eq!(
        review.page,
        [
            "0.10000000 tBTC to".to_string(),
            outside.clone(),
            "Fee: 11139 satoshi (0.11%)".to_string(),
        ]
    );
    assert_eq!(
        review.page2,
        [
            "1 INPUT",
            "0: 0.98998026 tBTC from Default",
            // the example is replaceable
            "Seq: 0xFFFFFFFD (RBF enabled)",
            "2 OUTPUTS",
            &format!("0: 0.88986887 tBTC to {change}"),
            &format!("1: 0.10000000 tBTC to {outside}"),
            "Fee:  11139 satoshi (0.11%)",
            "Transaction Version: 2",
            "Locktime: 0 (Block Height)",
        ]
        .map(String::from)
    );

    let (_, recorded) = example("sign");
    let signed = crypto.sign(Sighash::Provided).expect("signed");
    assert_eq!(signatures(&signed), signatures(&recorded));
    // the request is over: nothing is signed twice
    assert_eq!(
        crypto.sign(Sighash::Provided),
        Err("error: AppError: Nothing to sign".to_string())
    );
}

/// A PSBT whose every input is signed already is asked about, and answered as it came.
#[test]
fn an_already_signed_psbt_is_answered_as_it_came() {
    let mut crypto = wallet();
    let mut psbt = psbt::decode_base64(&example_psbt()).expect("psbt");
    let secp = Secp256k1::new();
    let root = crypto.key().expect("key").derive(&[]).expect("root");
    Signer::new_with(&secp, &root)
        .expect("signer")
        .sign(&mut psbt, None)
        .expect("signed");
    let done = psbt::encode_base64(&psbt::finalize_with(&secp, &psbt).expect("final"));
    let review = crypto.review(&done, "regtest").expect("reviewed");
    assert_eq!((review.inputs, review.signed), (1, 1));
    assert!(review.summary.is_empty() && review.page.is_empty() && review.page2.is_empty());
    assert_eq!(crypto.sign(Sighash::Provided).expect("as it came"), done);
}

/// The choice of the prompt about sighash flags is the policy at the signature: with
/// "Only sign ALL" the inputs of another type are left as they are.
#[test]
fn the_sighash_choice_decides_what_is_signed() {
    let single = EcdsaSighashType::Single;
    let all = EcdsaSighashType::All;

    // every input of another type: nothing is left for "Only sign ALL"
    let mut psbt = psbt::decode_base64(&example_psbt()).expect("psbt");
    psbt.inputs[0].sighash_type = Some(PsbtSighashType::from(single));
    let only_custom = psbt::encode_base64(&psbt);
    let mut crypto = wallet();
    let review = crypto.review(&only_custom, "regtest").expect("reviewed");
    assert!(review.custom_sighash && review.only_custom_sighash);
    assert_eq!(review.sighash_list, "Input 0: SINGLE");
    assert_eq!(review.page2[3], "SINGLE");
    assert_eq!(
        crypto.sign(Sighash::DefaultOnly).unwrap_err(),
        "error: WalletError: We didn't add any signatures!\n\nMaybe you forgot to import the wallet?\n\nScan the wallet descriptor to import it."
    );
    let mut crypto = wallet();
    crypto.review(&only_custom, "regtest").expect("reviewed");
    let signed = crypto.sign(Sighash::Provided).expect("signed");
    assert_eq!(signatures(&signed)[0].len(), 1);
    // and it is the signature of the key of the input, over the input as SIGHASH_SINGLE
    let psbt = psbt::decode_base64(&signed).expect("psbt");
    let key = spend(&crypto, &DEFAULT, 1, 0, 0).key;
    let signature = psbt.inputs[0].partial_sigs[&key].clone();
    assert_eq!(signature.sighash_type, single);
    assert!(psbt::verify_signature(&psbt, 0, &key, &der(&signature)).expect("verifiable"));

    // one input of the default type, one of another: the first is signed either way
    let crypto = wallet();
    let text = request(
        &[
            spend(&crypto, &DEFAULT, 1, 0, 98_998_026),
            spend(&crypto, &DEFAULT, 1, 1, 1_000),
        ],
        &[pay(98_000_000)],
    );
    let mut psbt = psbt::decode_base64(&text).expect("psbt");
    psbt.inputs[1].sighash_type = Some(PsbtSighashType::from(single));
    let text = psbt::encode_base64(&psbt);
    let mut crypto = wallet();
    let review = crypto.review(&text, "regtest").expect("reviewed");
    assert!(review.custom_sighash && !review.only_custom_sighash);
    assert_eq!(review.sighash_list, "Input 1: SINGLE");
    let signed = signatures(&crypto.sign(Sighash::DefaultOnly).expect("signed"));
    assert_eq!(signed.len(), 2);
    assert_eq!(
        (signed[0].len(), signed[1].len()),
        (1, 0),
        "the second is left as it is"
    );
    assert_eq!(signed[0][0].sighash_type, all);
    let mut crypto = wallet();
    crypto.review(&text, "regtest").expect("reviewed");
    let signed = signatures(&crypto.sign(Sighash::Provided).expect("signed"));
    assert_eq!((signed[0].len(), signed[1].len()), (1, 1));
    assert_eq!(
        (signed[0][0].sighash_type, signed[1][0].sighash_type),
        (all, single)
    );
}

/// An input of no wallet of the device is shown as such and left alone; a request where
/// no input is the device's is refused.
#[test]
fn an_input_of_no_wallet_is_shown_and_left_alone() {
    let crypto = wallet();
    let key = PublicKey::new(bitcoin::secp256k1::PublicKey::from_secret_key(
        &Secp256k1::new(),
        &SecretKey::from_slice(&[8; 32]).expect("secret"),
    ));
    let foreign = Spend {
        script: network::p2wpkh(&key),
        key,
        fingerprint: [1, 2, 3, 4],
        path: vec![0, 0],
        sat: 5_000,
    };
    let text = request(
        &[spend(&crypto, &DEFAULT, 1, 0, 10_000), foreign.clone()],
        &[pay(14_000)],
    );
    let mut crypto = wallet();
    let review = crypto.review(&text, "regtest").expect("reviewed");
    assert!(review.unknown_wallet);
    assert_eq!(
        review.summary,
        "0.00010000 tBTC\nfrom \"Default\"\n0.00005000 tBTC\nfrom \"Unknown wallet\""
    );
    assert_eq!(review.page2[1], "0: 0.00010000 tBTC from Default");
    assert_eq!(review.page2[3], "1: 0.00005000 tBTC from Unknown wallet");
    let signed = signatures(&crypto.sign(Sighash::Provided).expect("signed"));
    assert_eq!(signed.len(), 2);
    assert_eq!((signed[0].len(), signed[1].len()), (1, 0));

    let none = request(&[foreign], &[pay(4_000)]);
    assert_eq!(
        crypto.review(&none, "regtest").unwrap_err(),
        "error: WalletError: nothing-to-sign: no input is the device's"
    );
}

/// Two wallets of one device: each signs its own inputs with its own keys, and the
/// change of either is not a payment.
#[test]
fn two_wallets_of_one_device_sign_their_own_inputs() {
    let mut crypto = wallet();
    crypto
        .add_wallet("Legacy", &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)"))
        .expect("added");
    let from_default = spend(&crypto, &DEFAULT, 1, 0, 10_000);
    let from_legacy = spend(&crypto, &LEGACY, 0, 0, 5_000);
    // the change of `Legacy`, an address of its one branch
    let to_legacy = spend(&crypto, &LEGACY, 0, 5, 0).script;
    let text = request(
        &[from_default.clone(), from_legacy.clone()],
        &[
            TxOut {
                value: Amount::from_sat(4_000),
                script_pubkey: to_legacy,
            },
            pay(10_800),
        ],
    );
    let review = crypto.review(&text, "regtest").expect("reviewed");
    assert!(!review.unknown_wallet);
    assert_eq!(
        review.summary,
        "0.00010000 tBTC\nfrom \"Default\"\n0.00005000 tBTC\nfrom \"Legacy\""
    );
    assert_eq!(review.page2[3], "1: 0.00005000 tBTC from Legacy");
    assert_eq!(review.page.len(), 3, "{:?}", review.page);
    assert_eq!(review.page[2], "Fee: 200 satoshi (1.85%)");

    let psbt = psbt::decode_base64(&crypto.sign(Sighash::Provided).expect("signed")).expect("psbt");
    for (index, spend) in [&from_default, &from_legacy].iter().enumerate() {
        assert_eq!(psbt.inputs[index].partial_sigs.len(), 1, "input {index}");
        let signature = psbt.inputs[index].partial_sigs[&spend.key].clone();
        assert!(
            psbt::verify_signature(&psbt, index, &spend.key, &der(&signature)).expect("verifiable"),
            "input {index}"
        );
    }
}

/// What the device refuses to sign, and what it refuses at all.
#[test]
fn what_is_refused() {
    let mut crypto = wallet();
    assert_eq!(
        crypto.review("not base64", "regtest").unwrap_err(),
        "error: PSBTError: Invalid PSBT"
    );
    assert_eq!(
        crypto.review("AAAA", "regtest").unwrap_err(),
        "error: PSBTError: Invalid PSBT"
    );
    assert_eq!(
        crypto.sign(Sighash::Provided).unwrap_err(),
        "error: AppError: Nothing to sign"
    );
    crypto.review(&example_psbt(), "regtest").expect("reviewed");
    crypto.cancel();
    assert_eq!(
        crypto.sign(Sighash::Provided).unwrap_err(),
        "error: AppError: Nothing to sign"
    );

    // a type Bitcoin does not define
    let mut psbt = psbt::decode_base64(&example_psbt()).expect("psbt");
    psbt.inputs[0].sighash_type = Some(PsbtSighashType::from_str("4").expect("type"));
    assert_eq!(
        crypto
            .review(&psbt::encode_base64(&psbt), "regtest")
            .unwrap_err(),
        "error: WalletError: Unknown sighash type: 4!"
    );

    // an input that names a key of the device's seed at a path no wallet has
    let mut outside = spend(&crypto, &DEFAULT, 1, 0, 10_000);
    outside.path = vec![49 + HARDENED, 1 + HARDENED, HARDENED, 0, 0];
    assert!(crypto
        .review(&request(&[outside], &[pay(9_000)]), "regtest")
        .unwrap_err()
        .starts_with("error: WalletError: "));

    // an input without the utxo it spends
    let mut psbt = psbt::decode_base64(&request(
        &[spend(&crypto, &DEFAULT, 1, 0, 10_000)],
        &[pay(9_000)],
    ))
    .expect("psbt");
    psbt.inputs[0].witness_utxo = None;
    assert!(crypto
        .review(&psbt::encode_base64(&psbt), "regtest")
        .unwrap_err()
        .starts_with("error: WalletError: "));
}
