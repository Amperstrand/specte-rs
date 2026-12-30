//! The recorded examples of the spec against the real wallet: for every command that
//! has an example, what the legacy answered is what the wallet answers, and for `sign`
//! the signatures are the recorded ones. The rest of the file is the device flow on
//! PSBTs built here: the pages of the confirmation, the choices at the signature, the
//! wallets of one device, what is refused, and what survives between the review and the
//! signature.

use bitcoin::hashes::{sha256d, Hash};
use bitcoin::key::Secp256k1;
use bitcoin::psbt::{Input, Psbt, PsbtSighashType};
use bitcoin::secp256k1::SecretKey;
use bitcoin::sighash::EcdsaSighashType;
use bitcoin::{Amount, OutPoint, PublicKey, ScriptBuf, Sequence, Transaction, TxIn, TxOut, Txid};
use core::str::FromStr;
use specte_crypto::{OsEntropy, RealCrypto};
use specte_model::{Crypto, Sighash, ANOTHER_TRANSACTION, WARNED};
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

/// Signs what the wallet read last, as a caller that has no confirmation of its own names
/// it: by the digest the review gave ([`RealCrypto::held`]). Nothing read: a digest that
/// is none's, and the wallet's own refusal.
fn sign(crypto: &mut RealCrypto, sighash: Sighash) -> Result<String, String> {
    crypto.sign(sighash, crypto.held().unwrap_or([0; 32]))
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
    /// The script the spent output pays to.
    script: ScriptBuf,
    /// The key of the device the script is paid to.
    key: PublicKey,
    /// The fingerprint the input names for the key.
    fingerprint: [u8; 4],
    /// The derivation from the fingerprint to the key.
    path: Vec<u32>,
    /// The value of the spent output, in satoshi.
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

/// An output that carries data, as the wire has it: `OP_RETURN`, then the bytes.
fn data(bytes: &[u8]) -> TxOut {
    let mut script = vec![0x6a, bytes.len() as u8];
    script.extend_from_slice(bytes);
    TxOut {
        value: Amount::from_sat(0),
        script_pubkey: ScriptBuf::from_bytes(script),
    }
}

/// An output with the derivation of the wallet it pays, as a host that knows the
/// wallet sends it.
fn belongs(psbt: &mut Psbt, at: usize, spend: &Spend) {
    psbt.outputs[at].bip32_derivation.insert(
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
}

/// A partial signature as the wire has it: DER, then the sighash type.
fn der(signature: &bitcoin::ecdsa::Signature) -> Vec<u8> {
    let mut bytes = signature.signature.serialize_der().to_vec();
    bytes.push(signature.sighash_type.to_u32() as u8);
    bytes
}

/// What the legacy answers when no input could be signed.
const NOTHING_SIGNED: &str = "error: We didn't add any signatures!\n\nMaybe you forgot to import the wallet?\n\nScan the wallet descriptor to import it.";

/// The legacy's `separate` (`gui/common.py`), as it is: `letters` characters to a group,
/// the groups joined by `separator`, the last one padded with spaces.
fn separate(text: &str, letters: usize, separator: &str) -> String {
    let groups = text
        .as_bytes()
        .chunks(letters)
        .map(|group| String::from_utf8_lossy(group).into_owned())
        .collect::<Vec<_>>()
        .join(separator);
    let extra = if !text.len().is_multiple_of(letters) {
        " ".repeat(letters - text.len() % letters)
    } else {
        String::new()
    };
    format!("{groups}{extra}")
}

/// An address as the pages of the wallet write it: the legacy's `format_addr` with six
/// letters (src/gui/common.py:195-210; `words=3` by default, `words=4` under a label on the
/// first page and on the page of the details), the label as it is, its lines and its
/// padding. Written out here as the legacy writes it, apart from the function of the model
/// the wallet calls: it is the oracle.
fn shown(text: &str, words: usize) -> String {
    separate(&separate(text, 6, " "), words * 7, "\n")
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
    // the address as the legacy writes it: six characters to a group, three to a line
    // under no label, the last group and the last line padded, one label of three lines;
    // the first page of the example has no label: its output of a label is the change of
    // `Default`, which nothing is warned about, so it is on the second page only. The four
    // groups to a line under a label are compared in
    // `two_wallets_of_one_device_sign_their_own_inputs`
    assert_eq!(
        review.page,
        [
            "0.10000000 tBTC to".to_string(),
            "bcrt1q 9sf2z3 x74jfv \ndcm7ez jld4sh crs9k8 \n4yew26 2e            ".to_string(),
            "Fee: 11139 satoshi (0.11%)".to_string(),
        ]
    );
    let mut page2 = vec![
        "1 INPUT".to_string(),
        "0: 0.98998026 tBTC from Default".to_string(),
        // the example is replaceable
        "Seq: 0xFFFFFFFD (RBF enabled)".to_string(),
        "2 OUTPUTS".to_string(),
        // the change of the single wallet of the transaction, at index 2 of its
        // second branch; the payment is of no wallet of the device
        "0: 0.88986887 tBTC to Default change #2".to_string(),
    ];
    page2.push(shown(&change, 4));
    page2.push("1: 0.10000000 tBTC to ".to_string());
    page2.push(shown(&outside, 4));
    page2.extend(
        [
            "Fee:  11139 satoshi (0.11%)",
            "Transaction Version: 2",
            "Locktime: 0 (Block Height)",
        ]
        .map(String::from),
    );
    assert_eq!(review.page2, page2);

    let (_, recorded) = example("sign");
    let signed = sign(&mut crypto, Sighash::Provided).expect("signed");
    assert_eq!(signatures(&signed), signatures(&recorded));
    // the request is over: nothing is signed twice
    assert_eq!(
        sign(&mut crypto, Sighash::Provided),
        Err("error: Nothing to sign".to_string())
    );
}

/// The lock of the device closes what was read for the signature: reviewed, locked, the
/// PIN entered again, there is nothing to sign.
#[test]
fn a_lock_closes_the_transaction_read_for_the_signature() {
    let mut crypto = wallet();
    crypto.review(&example_psbt(), "regtest").expect("reviewed");
    crypto.lock();
    assert_eq!(
        sign(&mut crypto, Sighash::Provided),
        Err("error: Device is locked".to_string())
    );
    crypto.unlock();
    assert_eq!(
        sign(&mut crypto, Sighash::Provided),
        Err("error: Nothing to sign".to_string())
    );
}

/// The signature is for the transaction the confirmation names, and for no other. Read,
/// then asked to sign for the digest of another transaction, the wallet signs nothing and
/// says so; what it read stays for its own confirmation, and the signature spends it.
#[test]
fn the_signature_is_for_the_transaction_the_confirmation_names() {
    let mut crypto = wallet();
    let review = crypto.review(&example_psbt(), "regtest").expect("reviewed");
    assert_eq!(
        crypto.held(),
        Some(review.digest),
        "the review names what the wallet holds"
    );
    // another transaction has another digest, and the same one the same
    let mut elsewhere = wallet();
    let other = request(
        &[spend(&elsewhere, &DEFAULT, 0, 0, 100_000_000)],
        &[pay(1_000)],
    );
    let other = elsewhere
        .review(&other, "regtest")
        .expect("reviewed")
        .digest;
    assert_ne!(review.digest, other);
    assert_eq!(
        wallet()
            .review(&example_psbt(), "regtest")
            .expect("reviewed")
            .digest,
        review.digest
    );
    // the confirmation names another transaction: no signature
    assert_eq!(
        crypto.sign(Sighash::Provided, other),
        Err(format!("error: {ANOTHER_TRANSACTION}"))
    );
    assert_eq!(
        crypto.held(),
        Some(review.digest),
        "what was read stays for its own confirmation"
    );
    let (_, recorded) = example("sign");
    let signed = sign(&mut crypto, Sighash::Provided).expect("signed");
    assert_eq!(signatures(&signed), signatures(&recorded));
    // spent by the signature
    assert_eq!(
        crypto.sign(Sighash::Provided, review.digest),
        Err("error: Nothing to sign".to_string())
    );
}

/// A PSBT whose every input is signed already is shown like any other, asked about, and
/// answered as it came.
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
    // the legacy shows the transaction before it asks whether to go on; a finalized
    // PSBT carries no derivations, so its input is of no wallet the device knows
    assert!(review.unknown_wallet);
    assert_eq!(review.summary, "0.98998026 tBTC\nfrom \"Unknown wallet\"");
    assert!(
        !review.page.is_empty() && !review.page2.is_empty(),
        "{:?}",
        review.page
    );
    assert_eq!(
        sign(&mut crypto, Sighash::Provided).expect("as it came"),
        done
    );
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
        sign(&mut crypto, Sighash::DefaultOnly).unwrap_err(),
        "error: We didn't add any signatures!\n\nMaybe you forgot to import the wallet?\n\nScan the wallet descriptor to import it."
    );
    let mut crypto = wallet();
    crypto.review(&only_custom, "regtest").expect("reviewed");
    let signed = sign(&mut crypto, Sighash::Provided).expect("signed");
    assert_eq!(signatures(&signed)[0].len(), 1);
    // and it is the signature of the key of the input, over the input as SIGHASH_SINGLE
    let psbt = psbt::decode_base64(&signed).expect("psbt");
    let key = spend(&crypto, &DEFAULT, 1, 0, 0).key;
    let signature = psbt.inputs[0].partial_sigs[&key];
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
    let signed = signatures(&sign(&mut crypto, Sighash::DefaultOnly).expect("signed"));
    assert_eq!(signed.len(), 2);
    assert_eq!(
        (signed[0].len(), signed[1].len()),
        (1, 0),
        "the second is left as it is"
    );
    assert_eq!(signed[0][0].sighash_type, all);
    let mut crypto = wallet();
    crypto.review(&text, "regtest").expect("reviewed");
    let signed = signatures(&sign(&mut crypto, Sighash::Provided).expect("signed"));
    assert_eq!((signed[0].len(), signed[1].len()), (1, 1));
    assert_eq!(
        (signed[0][0].sighash_type, signed[1][0].sighash_type),
        (all, single)
    );
}

/// An input of no wallet of the device is shown as such and left alone; a request where
/// no input is the device's is shown the same, and the signature fails as it fails in the
/// legacy.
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
    // both pages say first what is wrong with the transaction, under a line of warning
    assert_eq!(review.warnings, ["Mixed inputs from different wallets!"]);
    let top = warned("Mixed inputs from different wallets!");
    assert_eq!(review.page2[..2], top[..]);
    assert_eq!(review.page2[2], "2 INPUTS");
    assert_eq!(review.page2[3], "0: 0.00010000 tBTC from Default");
    assert_eq!(review.page2[5], "1: 0.00005000 tBTC from Unknown wallet");
    let signed = signatures(&sign(&mut crypto, Sighash::Provided).expect("signed"));
    assert_eq!(signed.len(), 2);
    assert_eq!((signed[0].len(), signed[1].len()), (1, 0));

    let none = request(&[foreign], &[pay(4_000)]);
    let review = crypto.review(&none, "regtest").expect("shown");
    assert_eq!(review.summary, "0.00005000 tBTC\nfrom \"Unknown wallet\"");
    assert_eq!(
        sign(&mut crypto, Sighash::Provided),
        Err(NOTHING_SIGNED.to_string())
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
                script_pubkey: to_legacy.clone(),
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
    assert_eq!(review.warnings, ["Mixed inputs from different wallets!"]);
    assert_eq!(review.page2[5], "1: 0.00005000 tBTC from Legacy");
    // the output to `Legacy` carries no derivation: the legacy names no wallet for it,
    // and it is a payment on the first page
    let mut page = warned("Mixed inputs from different wallets!");
    page.push("0.00004000 tBTC to".to_string());
    page.push(shown(
        &address(&TxOut {
            value: Amount::from_sat(4_000),
            script_pubkey: to_legacy.clone(),
        }),
        3,
    ));
    page.push("0.00010800 tBTC to".to_string());
    page.push(shown(&address(&pay(10_800)), 3));
    page.push("Fee: 200 satoshi (1.35%)".to_string());
    assert_eq!(review.page, page);

    let psbt =
        psbt::decode_base64(&sign(&mut crypto, Sighash::Provided).expect("signed")).expect("psbt");
    for (index, spend) in [&from_default, &from_legacy].iter().enumerate() {
        assert_eq!(psbt.inputs[index].partial_sigs.len(), 1, "input {index}");
        let signature = psbt.inputs[index].partial_sigs[&spend.key];
        assert!(
            psbt::verify_signature(&psbt, index, &spend.key, &der(&signature)).expect("verifiable"),
            "input {index}"
        );
    }

    // the same, with the derivation on the output: it is named a payment of that wallet
    let mut psbt = psbt::decode_base64(&text).expect("psbt");
    belongs(&mut psbt, 0, &spend(&crypto, &LEGACY, 0, 5, 0));
    let mut crypto = wallet();
    crypto
        .add_wallet("Legacy", &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)"))
        .expect("added");
    let review = crypto
        .review(&psbt::encode_base64(&psbt), "regtest")
        .expect("reviewed");
    assert_eq!(review.page[3], "This wallet (Legacy) #5");
    // under a label the address takes four groups to a line, on this page as on the page
    // of the details (`show_output` of the legacy, gui/screens/transaction.py:256-286:
    // `format_addr(address, words=4)` under a label, three without one): the groups of six,
    // a space between, the last line padded to the width of a full one. Written out as the
    // legacy writes it: the first page of a label of the form `This wallet (...) #n`
    assert_eq!(
        review.page[4],
        "bcrt1q 53724q 6cywuz svq5e3 \nnvdeuw repu69 jsc6ul mx     "
    );
    assert_eq!(
        review.page2[8],
        "0: 0.00004000 tBTC to This wallet (Legacy) #5"
    );
    // a single wallet paying itself on its second branch is change, on the second page only
    let change = spend(&crypto, &LEGACY, 1, 7, 0);
    let mut psbt = psbt::decode_base64(&request(
        &[spend(&crypto, &LEGACY, 0, 0, 10_000)],
        &[
            TxOut {
                value: Amount::from_sat(4_000),
                script_pubkey: change.script.clone(),
            },
            pay(5_000),
        ],
    ))
    .expect("psbt");
    belongs(&mut psbt, 0, &change);
    let mut crypto = wallet();
    crypto
        .add_wallet(
            "Legacy",
            &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/{{0,1}}/*)"),
        )
        .expect("added");
    crypto.remove_wallet("Default");
    let review = crypto
        .review(&psbt::encode_base64(&psbt), "regtest")
        .expect("reviewed");
    let mut page = vec!["0.00005000 tBTC to".to_string()];
    page.push(shown(&address(&pay(5_000)), 3));
    page.push("Fee: 1000 satoshi (20.00%)".to_string());
    assert_eq!(review.page, page);
    assert_eq!(review.page2[4], "0: 0.00004000 tBTC to Legacy change #7");

    // the legacy gives a change output a label of another form (`"%s change #%d"`,
    // apps/wallets/manager.py:604), and under any label not empty the address takes four
    // groups to a line (gui/screens/transaction.py:264-271), not under the one form alone.
    // A change output nothing is warned about stays on the second page, so this one is
    // derived far beyond the last index the wallet used, which is warned about
    // (manager.py:611-620)
    let far = spend(&crypto, &LEGACY, 1, 200, 0);
    let mut psbt = psbt::decode_base64(&request(
        &[spend(&crypto, &LEGACY, 0, 0, 10_000)],
        &[
            TxOut {
                value: Amount::from_sat(4_000),
                script_pubkey: far.script.clone(),
            },
            pay(5_000),
        ],
    ))
    .expect("psbt");
    belongs(&mut psbt, 0, &far);
    let mut crypto = wallet();
    crypto
        .add_wallet(
            "Legacy",
            &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/{{0,1}}/*)"),
        )
        .expect("added");
    crypto.remove_wallet("Default");
    let review = crypto
        .review(&psbt::encode_base64(&psbt), "regtest")
        .expect("reviewed");
    let mut page = vec![
        "0.00004000 tBTC to".to_string(),
        "Legacy change #200".to_string(),
        // the address as the legacy writes it under a label: four groups of six to a line,
        // the last line padded to the width of a full one
        "bcrt1q fc3ljl 8ndq7c wsxwx0 \nt203uz ax74u5 amkpml 0v     ".to_string(),
        format!("{WARNED}WARNING! Derivation index is by 200 larger than last known used index 0!"),
        "0.00005000 tBTC to".to_string(),
    ];
    page.push(shown(&address(&pay(5_000)), 3));
    page.push("Fee: 1000 satoshi (20.00%)".to_string());
    assert_eq!(review.page, page);

    // the third form of a label: an output of a wallet of two branches, on its second, while
    // another wallet spends too. It is not change, the legacy's rule being one wallet alone
    // (`len(wallets) == 1`, apps/wallets/manager.py:561), so it is named with its branch
    // (`"This wallet (%s) %s#%d"`, with `branch %d ` in its second place, manager.py:609-610)
    // and is a payment on the first page, four groups under its label
    let own = spend(&crypto, &LEGACY, 1, 7, 0);
    let mut psbt = psbt::decode_base64(&request(
        &[
            spend(&crypto, &DEFAULT, 1, 0, 10_000),
            spend(&crypto, &LEGACY, 0, 0, 5_000),
        ],
        &[
            TxOut {
                value: Amount::from_sat(4_000),
                script_pubkey: own.script.clone(),
            },
            pay(10_800),
        ],
    ))
    .expect("psbt");
    belongs(&mut psbt, 0, &own);
    let mut crypto = wallet();
    crypto
        .add_wallet(
            "Legacy",
            &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/{{0,1}}/*)"),
        )
        .expect("added");
    let review = crypto
        .review(&psbt::encode_base64(&psbt), "regtest")
        .expect("reviewed");
    let mut page = warned("Mixed inputs from different wallets!");
    page.push("0.00004000 tBTC to".to_string());
    page.push("This wallet (Legacy) branch 1 #7".to_string());
    // the address as the legacy writes it under a label: four groups of six to a line, the
    // last line padded to the width of a full one
    page.push("bcrt1q hpqaf3 mwmkje vx5j68 \ndcermd 3rmfwm 6xhy4a 00     ".to_string());
    page.push("0.00010800 tBTC to".to_string());
    page.push(shown(&address(&pay(10_800)), 3));
    page.push("Fee: 200 satoshi (1.35%)".to_string());
    assert_eq!(review.page, page);
}

/// Two wallets of the device that place the same input: it is shown once, under the
/// first of them, and signed once.
#[test]
fn overlapping_wallets_count_an_input_once() {
    let legacy = format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)");
    let wider = format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/{{0,1}}/*)");
    let text = request(
        &[
            spend(&wallet(), &LEGACY, 0, 0, 10_000),
            spend(&wallet(), &LEGACY, 0, 3, 7_000),
        ],
        &[pay(16_000)],
    );
    let mut crypto = wallet();
    crypto.remove_wallet("Default");
    crypto.add_wallet("Legacy", &legacy).expect("added");
    crypto.add_wallet("Wider", &wider).expect("added");
    let review = crypto.review(&text, "regtest").expect("reviewed");
    assert_eq!(review.summary, "0.00017000 tBTC\nfrom \"Legacy\"");
    assert_eq!(review.page2[1], "0: 0.00010000 tBTC from Legacy");
    assert_eq!(review.page2[3], "1: 0.00007000 tBTC from Legacy");
    let psbt =
        psbt::decode_base64(&sign(&mut crypto, Sighash::Provided).expect("signed")).expect("psbt");
    assert_eq!(
        (
            psbt.inputs[0].partial_sigs.len(),
            psbt.inputs[1].partial_sigs.len()
        ),
        (1, 1)
    );
}

/// A wallet the device cannot sign for is shown with its inputs, and nothing of it is
/// signed; the others are.
#[test]
fn a_watch_only_wallet_is_shown_and_not_signed() {
    // the keys of the device, under the fingerprint of another seed: not of the key
    let watch = format!("wpkh([09090909/44h/1h/0h]{TPUB44}/0/*)");
    let mut crypto = wallet();
    assert_eq!(crypto.check_wallet("Watch", &watch), Ok(false));
    crypto.add_wallet("Watch", &watch).expect("added");
    let theirs = Spend {
        fingerprint: [9; 4],
        ..spend(&crypto, &LEGACY, 0, 0, 5_000)
    };
    let text = request(
        &[spend(&crypto, &DEFAULT, 1, 0, 10_000), theirs.clone()],
        &[pay(14_000)],
    );
    let review = crypto.review(&text, "regtest").expect("reviewed");
    assert!(!review.unknown_wallet);
    assert_eq!(
        review.summary,
        "0.00010000 tBTC\nfrom \"Default\"\n0.00005000 tBTC\nfrom \"Watch\""
    );
    assert_eq!(review.warnings, ["Mixed inputs from different wallets!"]);
    assert_eq!(
        review.page2[5],
        "1: 0.00005000 tBTC from Watch (watch-only)"
    );
    let signed = signatures(&sign(&mut crypto, Sighash::Provided).expect("signed"));
    assert_eq!((signed[0].len(), signed[1].len()), (1, 0));
    // a wallet whose inputs are the only ones: it is shown, and nothing can be signed
    let none = request(&[theirs], &[pay(4_000)]);
    let review = crypto.review(&none, "regtest").expect("shown");
    assert_eq!(review.summary, "0.00005000 tBTC\nfrom \"Watch\"");
    assert_eq!(
        review.page2[1],
        "0: 0.00005000 tBTC from Watch (watch-only)"
    );
    assert_eq!(
        sign(&mut crypto, Sighash::Provided),
        Err(NOTHING_SIGNED.to_string())
    );
}

/// The title lists who spends in the order of the inputs, an input of no wallet in its
/// place.
#[test]
fn the_title_follows_the_order_of_the_inputs() {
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
        &[
            spend(&crypto, &DEFAULT, 1, 0, 10_000),
            foreign,
            spend(&crypto, &DEFAULT, 1, 1, 7_000),
        ],
        &[pay(21_000)],
    );
    let mut crypto = wallet();
    let review = crypto.review(&text, "regtest").expect("reviewed");
    assert_eq!(
        review.summary,
        "0.00017000 tBTC\nfrom \"Default\"\n0.00005000 tBTC\nfrom \"Unknown wallet\""
    );
    assert_eq!(review.page2[5], "1: 0.00005000 tBTC from Unknown wallet");
}

/// The lines both pages of a transaction with warnings start with.
fn warned(warning: &str) -> Vec<String> {
    vec![format!("{WARNED}WARNING!"), format!("{WARNED}{warning}")]
}

/// An output that carries data is on the first page, as the bytes of its script; a fee
/// of nothing is not a line.
#[test]
fn data_is_shown_and_no_fee_is_not() {
    let crypto = wallet();
    let text = request(
        &[spend(&crypto, &DEFAULT, 1, 0, 10_000)],
        &[pay(9_000), data(b"hello")],
    );
    let mut crypto = wallet();
    let review = crypto.review(&text, "regtest").expect("reviewed");
    let mut page = vec!["0.00009000 tBTC to".to_string()];
    page.push(shown(&address(&pay(9_000)), 3));
    page.push("0.00000000 tBTC to".to_string());
    // the bytes of the script, in groups of six like an address
    page.push(shown("6a0568656c6c6f", 3));
    page.push("Fee: 1000 satoshi (11.11%)".to_string());
    assert_eq!(review.page, page);
    // the address on the second page, then the label of the data output: one line, four
    // groups of six
    assert_eq!(review.page2[7], shown("6a0568656c6c6f", 4));
    let free = request(&[spend(&crypto, &DEFAULT, 1, 0, 10_000)], &[pay(10_000)]);
    let review = crypto.review(&free, "regtest").expect("reviewed");
    let mut page = vec!["0.00010000 tBTC to".to_string()];
    page.push(shown(&address(&pay(10_000)), 3));
    assert_eq!(review.page, page);
    assert!(!review.page2.iter().any(|line| line.starts_with("Fee")));
}

/// Blue Wallet names the keys by a fingerprint of zeroes: where the key is the device's,
/// the device fills its own fingerprint, as the legacy does, and signs.
#[test]
fn a_zero_fingerprint_is_filled_where_the_key_is_the_devices() {
    let crypto = wallet();
    let text = request(
        &[Spend {
            fingerprint: [0; 4],
            ..spend(&crypto, &DEFAULT, 1, 0, 10_000)
        }],
        &[pay(9_000)],
    );
    let mut crypto = wallet();
    let review = crypto.review(&text, "regtest").expect("reviewed");
    assert!(!review.unknown_wallet);
    assert_eq!(review.summary, "0.00010000 tBTC\nfrom \"Default\"");
    let signed = sign(&mut crypto, Sighash::Provided).expect("signed");
    assert_eq!(signatures(&signed)[0].len(), 1);
    let psbt = psbt::decode_base64(&signed).expect("psbt");
    let expected_key = spend(&crypto, &DEFAULT, 1, 0, 10_000).key;
    let signature = psbt.inputs[0].partial_sigs[&expected_key];
    assert!(psbt::verify_signature(&psbt, 0, &expected_key, &der(&signature)).expect("verifiable"));
    assert!(psbt.inputs[0].bip32_derivation.is_empty());
    // the key of another seed named by zeroes: nothing is filled, and it is of no wallet
    let key = PublicKey::new(bitcoin::secp256k1::PublicKey::from_secret_key(
        &Secp256k1::new(),
        &SecretKey::from_slice(&[8; 32]).expect("secret"),
    ));
    let text = request(
        &[Spend {
            script: network::p2wpkh(&key),
            key,
            fingerprint: [0; 4],
            path: vec![0, 0],
            sat: 5_000,
        }],
        &[pay(4_000)],
    );
    let mut crypto = wallet();
    let review = crypto.review(&text, "regtest").expect("shown");
    assert!(review.unknown_wallet);
    assert_eq!(
        sign(&mut crypto, Sighash::Provided),
        Err(NOTHING_SIGNED.to_string())
    );
}

/// The wallets that placed an input before are asked first, as the legacy does: an input
/// that two of them place is the one detected before, not the first of the list.
#[test]
fn a_wallet_detected_before_places_what_two_could() {
    let mut crypto = wallet();
    crypto.remove_wallet("Default");
    crypto
        .add_wallet("Legacy", &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)"))
        .expect("added");
    crypto
        .add_wallet(
            "Wider",
            &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/{{0,1}}/*)"),
        )
        .expect("added");
    // the first input is on the second branch: only `Wider` places it
    let text = request(
        &[
            spend(&crypto, &LEGACY, 1, 0, 10_000),
            spend(&crypto, &LEGACY, 0, 3, 7_000),
        ],
        &[pay(16_000)],
    );
    let review = crypto.review(&text, "regtest").expect("reviewed");
    assert_eq!(review.summary, "0.00017000 tBTC\nfrom \"Wider\"");
    assert_eq!(review.page2[1], "0: 0.00010000 tBTC from Wider");
    assert_eq!(review.page2[3], "1: 0.00007000 tBTC from Wider");
}

/// What was read for the signature does not outlive the wallets it was read against:
/// a request refused after one accepted, a wallet renamed, added or removed, and the
/// request is over before the signature.
#[test]
fn nothing_stale_is_signed() {
    let mut crypto = wallet();
    crypto.review(&example_psbt(), "regtest").expect("reviewed");
    assert!(crypto.review("AAAA", "regtest").is_err());
    assert_eq!(
        sign(&mut crypto, Sighash::Provided).unwrap_err(),
        "error: Nothing to sign"
    );
    for change in ["rename", "add", "remove", "unload"] {
        let mut crypto = wallet();
        crypto.review(&example_psbt(), "regtest").expect("reviewed");
        match change {
            "rename" => crypto.rename_wallet("Default", "Renamed"),
            "add" => crypto
                .add_wallet("Legacy", &format!("wpkh([73c5da0a/44h/1h/0h]{TPUB44}/0/*)"))
                .expect("added"),
            "remove" => crypto.remove_wallet("Default"),
            _ => crypto.unload(),
        }
        assert_eq!(
            sign(&mut crypto, Sighash::Provided).unwrap_err(),
            "error: Nothing to sign",
            "{change}"
        );
    }
    // a wallet that is not there to find is no reason to fail: the name it was read
    // under does not matter
    let mut crypto = wallet();
    crypto.review(&example_psbt(), "regtest").expect("reviewed");
    crypto.remove_wallet("Nope");
    assert_eq!(
        signatures(&sign(&mut crypto, Sighash::Provided).expect("signed"))[0].len(),
        1
    );
}

/// The request is base64 as a host sends it, line breaks included.
#[test]
fn the_request_takes_the_line_breaks_of_a_host() {
    let example = example_psbt();
    let mut broken = String::new();
    for (at, piece) in example.as_bytes().chunks(20).enumerate() {
        if at > 0 {
            broken.push('\n');
        }
        broken.push_str(core::str::from_utf8(piece).expect("base64"));
    }
    let mut crypto = wallet();
    crypto.review(&broken, "regtest").expect("reviewed");
    assert_eq!(
        signatures(&sign(&mut crypto, Sighash::Provided).expect("signed"))[0].len(),
        1
    );
}

/// What the device refuses to sign, and what it refuses at all.
#[test]
fn what_is_refused() {
    let mut crypto = wallet();
    // the legacy reads the prefix of a PSBT in base64 before anything else
    for text in ["not base64", "AAAA"] {
        assert_eq!(
            crypto.review(text, "regtest").unwrap_err(),
            "error: Invalid PSBT magic!",
            "{text}"
        );
    }
    assert_eq!(
        crypto.review("cHNidP8B", "regtest").unwrap_err(),
        "error: Invalid PSBT:\n\nthe bytes are not a PSBT"
    );
    assert_eq!(
        sign(&mut crypto, Sighash::Provided).unwrap_err(),
        "error: Nothing to sign"
    );
    crypto.review(&example_psbt(), "regtest").expect("reviewed");
    crypto.cancel();
    assert_eq!(
        sign(&mut crypto, Sighash::Provided).unwrap_err(),
        "error: Nothing to sign"
    );

    // a type Bitcoin does not define
    let mut psbt = psbt::decode_base64(&example_psbt()).expect("psbt");
    for weird in ["4", "0"] {
        psbt.inputs[0].sighash_type = Some(PsbtSighashType::from_str(weird).expect("type"));
        assert_eq!(
            crypto
                .review(&psbt::encode_base64(&psbt), "regtest")
                .unwrap_err(),
            format!("error: Unknown sighash type: {weird}!")
        );
    }

    // an input that names a key of the device's seed at a path no wallet has
    let mut outside = spend(&crypto, &DEFAULT, 1, 0, 10_000);
    outside.path = vec![49 + HARDENED, 1 + HARDENED, HARDENED, 0, 0];
    assert!(crypto
        .review(&request(&[outside], &[pay(9_000)]), "regtest")
        .unwrap_err()
        .starts_with("error: "));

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
        .starts_with("error: "));
}

/// What the port answers a `sign` with is what the legacy answered: the bytes of the oracle
/// (the legacy simulator on its wire, `fa39eb7`) for the confirmed transaction and the
/// twelve of the proof of 2026-12-10 (#182). The request holds a non-witness UTXO and a
/// derivation on its input; the answer holds neither, and finalizes to the transaction Core
/// finalized from the oracle's answer.
#[test]
fn the_signed_psbt_is_the_bytes_the_legacy_answered() {
    let path = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../docs/research/experiments/2026-12-10-usb-wire-protocol/proof/proof.json");
    let proof: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&path).expect("proof.json"))
            .expect("proof.json parses");
    assert_eq!(proof["findings"]["the_maps"], "#182");
    let transcript = proof["transcript"].as_array().expect("transcript");
    let step = |name: &str| {
        transcript
            .iter()
            .find(|entry| entry["name"] == name)
            .unwrap_or_else(|| panic!("no step {name}"))
    };
    let confirmed = step("sign, confirmed");
    let twelve = step("sign, twelve transactions")["rows"]
        .as_array()
        .expect("rows");
    assert_eq!(twelve.len(), 12);

    // the finding, as the proof read it with Core (`decodepsbt`): the fields of the first
    // input of the request, of the oracle's answer, and of the port's answer of the day
    let maps = |who: &str| -> Vec<&str> {
        confirmed["maps"][who]
            .as_array()
            .expect("maps")
            .iter()
            .map(|field| field.as_str().expect("field"))
            .collect()
    };
    assert_eq!(
        maps("given"),
        ["bip32_derivs", "non_witness_utxo", "witness_utxo"]
    );
    assert_eq!(maps("oracle"), ["partial_signatures", "witness_utxo"]);
    assert_eq!(
        maps("port"),
        [
            "bip32_derivs",
            "non_witness_utxo",
            "partial_signatures",
            "witness_utxo"
        ]
    );

    let mut crypto = wallet();
    for row in std::iter::once(confirmed).chain(twelve) {
        let name = row["name"].as_str().expect("row name");
        let written: String = row["writes"]
            .as_array()
            .expect("writes")
            .iter()
            .map(|chunk| chunk.as_str().expect("chunk"))
            .collect();
        let req = written
            .strip_prefix("sign ")
            .map(str::trim)
            .unwrap_or_else(|| panic!("{name}: not a sign of a PSBT"));
        let reply = row["oracle"]["exchanges"][0]["reply"]
            .as_str()
            .expect("oracle reply");
        let by_oracle = reply
            .strip_prefix("ACK\r\n")
            .and_then(|rest| rest.strip_suffix("\r\n"))
            .unwrap_or_else(|| panic!("{name}: {reply}"));

        let request = psbt::decode_base64(req).expect("request");
        assert!(
            request.inputs[0].non_witness_utxo.is_some(),
            "{name}: the request holds a non-witness UTXO"
        );
        assert!(
            !request.inputs[0].bip32_derivation.is_empty(),
            "{name}: the request holds a derivation"
        );

        crypto.review(req, "regtest").expect("reviewed");
        let signed = sign(&mut crypto, Sighash::Provided).expect("signed");
        assert_eq!(
            signed, by_oracle,
            "{name}: the answer of the port is not the answer of the oracle"
        );

        let answer = psbt::decode_base64(&signed).expect("answer");
        assert_eq!(
            answer.inputs[0],
            Input {
                witness_utxo: request.inputs[0].witness_utxo.clone(),
                partial_sigs: answer.inputs[0].partial_sigs.clone(),
                ..Input::default()
            },
            "{name}: the input holds the witness UTXO and the signature, and nothing else"
        );
        assert!(
            answer
                .outputs
                .iter()
                .all(|output| *output == bitcoin::psbt::Output::default()),
            "{name}: no output map"
        );
        let (key, signature) = answer.inputs[0]
            .partial_sigs
            .first_key_value()
            .expect("a signature");
        assert!(
            psbt::verify_signature(&request, 0, key, &der(signature)).expect("verifiable"),
            "{name}: the signature signs the request"
        );

        // the answer of the day was the maps of the request with the signature
        let mut unstripped = request.clone();
        unstripped.inputs[0].partial_sigs = answer.inputs[0].partial_sigs.clone();
        assert_eq!(psbt::encode_base64(&unstripped).len(), 592, "{name}");
        assert_eq!(signed.len(), 356, "{name}");

        let transaction =
            psbt::extract(&psbt::finalize(&answer).expect("finalized")).expect("transaction");
        assert_eq!(
            psbt::transaction_bytes(&transaction).len(),
            row["core"][0]["bytes"].as_u64().expect("bytes") as usize,
            "{name}"
        );
        assert_eq!(
            transaction.compute_txid().to_string(),
            row["core"][0]["txid"].as_str().expect("txid"),
            "{name}"
        );
    }
}

/// The `sign` example of the spec is answered with the maps of the legacy as well: the
/// input holds the witness UTXO and the signature, not the derivation of the request; no
/// output holds a map; and the answer finalizes.
#[test]
fn the_example_psbt_is_answered_with_the_maps_of_the_legacy() {
    let request = psbt::decode_base64(&example_psbt()).expect("request");
    assert!(request.inputs[0].witness_utxo.is_some());
    assert!(!request.inputs[0].bip32_derivation.is_empty());
    assert!(!request.outputs[0].bip32_derivation.is_empty());

    let mut crypto = wallet();
    crypto.review(&example_psbt(), "regtest").expect("reviewed");
    let signed = sign(&mut crypto, Sighash::Provided).expect("signed");

    let answer = psbt::decode_base64(&signed).expect("answer");
    assert_eq!(
        answer.inputs[0],
        Input {
            witness_utxo: request.inputs[0].witness_utxo.clone(),
            partial_sigs: answer.inputs[0].partial_sigs.clone(),
            ..Input::default()
        }
    );
    assert!(answer
        .outputs
        .iter()
        .all(|output| *output == bitcoin::psbt::Output::default()));
    assert!(psbt::finalize(&answer).is_ok());
}
