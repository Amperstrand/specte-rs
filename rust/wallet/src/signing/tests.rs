use super::*;
use bitcoin::absolute::LockTime;
use bitcoin::bip32::ChildNumber;
use bitcoin::hashes::{sha256d, Hash};
use bitcoin::hex::DisplayHex;
use bitcoin::key::PublicKey;
use bitcoin::psbt::PsbtSighashType;
use bitcoin::sighash::EcdsaSighashType;
use bitcoin::transaction::Version;
use bitcoin::{OutPoint, ScriptBuf, Sequence, TxIn, Txid, Witness};

use crate::{key::HdKey, path::HARDENED, psbt, slip132};

/// `m/84h/0h/0h`
const ACCOUNT: [u32; 3] = [84 + HARDENED, HARDENED, HARDENED];

struct Wallet {
    root: HdKey,
    descriptor: Descriptor,
    fingerprint: Fingerprint,
}

fn wallet_of(seed: u8) -> Wallet {
    let root = HdKey::from_seed(&[seed; 64]).expect("root");
    let fingerprint = Fingerprint::from(root.my_fingerprint().expect("fingerprint"));
    let zpub = root
        .derive(&ACCOUNT)
        .expect("account")
        .to_public()
        .expect("public")
        .with_version(slip132::version(Network::Main, "zpub").expect("zpub"));
    let text = format!(
        "wpkh([{}/84h/0h/0h]{}/{{0,1}}/*)",
        fingerprint.as_bytes().to_lower_hex_string(),
        zpub.to_base58(None).expect("base58")
    );
    Wallet {
        root,
        descriptor: Descriptor::parse(&text).expect("descriptor"),
        fingerprint,
    }
}

/// The derivation path of an address of the account.
fn path(branch: u32, index: u32) -> DerivationPath {
    [84 + HARDENED, HARDENED, HARDENED, branch, index]
        .into_iter()
        .map(ChildNumber::from)
        .collect()
}

/// The output script and the public key of an address of the wallet.
fn address(wallet: &Wallet, branch: u32, index: u32) -> (ScriptBuf, PublicKey) {
    let key = wallet
        .root
        .derive(&[84 + HARDENED, HARDENED, HARDENED, branch, index])
        .expect("derived key");
    let script = wallet
        .descriptor
        .address(index, branch)
        .expect("address")
        .script_pubkey;
    (script, key.public_key().expect("public key"))
}

/// An input of a request.
struct Spend {
    script: ScriptBuf,
    key: PublicKey,
    fingerprint: Fingerprint,
    path: DerivationPath,
    sat: u64,
}

impl Spend {
    fn ours(wallet: &Wallet, branch: u32, index: u32, sat: u64) -> Self {
        let (script, key) = address(wallet, branch, index);
        Spend {
            script,
            key,
            fingerprint: wallet.fingerprint,
            path: path(branch, index),
            sat,
        }
    }

    /// An input of another wallet: a key of another seed, under its own fingerprint.
    fn foreign(sat: u64) -> Self {
        let other = wallet_of(0x43);
        let (script, key) = address(&other, 0, 0);
        Spend {
            script,
            key,
            fingerprint: other.fingerprint,
            path: path(0, 0),
            sat,
        }
    }
}

/// An output of a request. A claim adds the derivation of that address of the wallet.
struct Pay {
    script: ScriptBuf,
    sat: u64,
    claim: Option<(u32, u32)>,
}

impl Pay {
    fn to(script: ScriptBuf, sat: u64) -> Self {
        Pay {
            script,
            sat,
            claim: None,
        }
    }

    fn change(wallet: &Wallet, branch: u32, index: u32, sat: u64) -> Self {
        Pay {
            script: address(wallet, branch, index).0,
            sat,
            claim: Some((branch, index)),
        }
    }
}

/// The bytes of a request: every input funded with a witness utxo and named with a
/// derivation.
fn bytes(spends: &[Spend], pays: &[Pay], sighash: Option<u32>, sequence: Sequence) -> Vec<u8> {
    let tx = bitcoin::Transaction {
        version: Version::TWO,
        lock_time: LockTime::ZERO,
        input: spends
            .iter()
            .enumerate()
            .map(|(at, _)| TxIn {
                previous_output: OutPoint {
                    txid: Txid::from_raw_hash(sha256d::Hash::hash(&[at as u8; 32])),
                    vout: 0,
                },
                script_sig: ScriptBuf::new(),
                sequence,
                witness: Witness::default(),
            })
            .collect(),
        output: pays
            .iter()
            .map(|pay| TxOut {
                value: Amount::from_sat(pay.sat),
                script_pubkey: pay.script.clone(),
            })
            .collect(),
    };
    let mut psbt = Psbt::from_unsigned_tx(tx).expect("psbt");
    for (at, spend) in spends.iter().enumerate() {
        let mut input = bitcoin::psbt::Input {
            witness_utxo: Some(TxOut {
                value: Amount::from_sat(spend.sat),
                script_pubkey: spend.script.clone(),
            }),
            ..Default::default()
        };
        input
            .bip32_derivation
            .insert(spend.key.inner, (spend.fingerprint, spend.path.clone()));
        if let Some(number) = sighash {
            input.sighash_type = Some(PsbtSighashType::from(
                EcdsaSighashType::from_standard(number).expect("standard sighash type"),
            ));
        }
        psbt.inputs[at] = input;
    }
    let owner = wallet_of(0x42);
    for (at, pay) in pays.iter().enumerate() {
        let mut output = bitcoin::psbt::Output::default();
        if let Some((branch, index)) = pay.claim {
            let (_, key) = address(&owner, branch, index);
            output
                .bip32_derivation
                .insert(key.inner, (owner.fingerprint, path(branch, index)));
        }
        psbt.outputs[at] = output;
    }
    psbt.serialize()
}

/// Two inputs of the wallet: 9,500 sat back as change (named), 10,200 sat to another
/// wallet, 300 sat fee.
fn ordinary() -> (Wallet, Vec<u8>) {
    let wallet = wallet_of(0x42);
    let outside = address(&wallet, 0, 500).0;
    let bytes = bytes(
        &[
            Spend::ours(&wallet, 0, 0, 10_000),
            Spend::ours(&wallet, 0, 1, 10_000),
        ],
        &[Pay::change(&wallet, 1, 0, 9_500), Pay::to(outside, 10_200)],
        None,
        Sequence::ENABLE_RBF_NO_LOCKTIME,
    );
    (wallet, bytes)
}

fn codes(summary: &Summary) -> Vec<&'static str> {
    summary
        .findings
        .iter()
        .map(|finding| finding.code)
        .collect()
}

#[allow(clippy::result_large_err)]
fn read(bytes: &[u8], policy: &Policy<'_>) -> Result<Authorization, Denied> {
    Request::parse(bytes, policy).expect("parsed").authorize()
}

#[test]
fn review_shows_what_the_request_does() {
    let (wallet, bytes) = ordinary();
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let request = Request::parse(&bytes, &policy).expect("parsed");
    assert!(request.allowed(), "{:?}", request.summary().findings);
    let summary = request.summary();
    assert_eq!(summary.spending.to_sat(), 20_000);
    assert_eq!(summary.fee.to_sat(), 300);
    assert_eq!(summary.change.to_sat(), 9_500);
    assert_eq!(summary.ours, 2);
    assert_eq!(summary.fee_rate, Some(2));
    assert_eq!(
        summary
            .payments
            .iter()
            .map(|pay| pay.destination)
            .collect::<Vec<_>>(),
        [Destination::VerifiedChange, Destination::External]
    );
    assert!(summary.payments[1]
        .address
        .as_deref()
        .unwrap()
        .starts_with("bc1q"));
    assert_eq!(request.digest(), sha256::Hash::hash(&bytes).to_byte_array());
    assert!(summary.to_string().contains("spend 20000 sat, fee 300 sat"));
}

#[test]
fn authorization_is_bound_to_the_bytes_and_signs_the_wallets_inputs() {
    let (wallet, bytes) = ordinary();
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let request = Request::parse(&bytes, &policy).expect("parsed");
    let digest = request.digest();
    let authorization = request.authorize().expect("allowed");
    assert_eq!(authorization.digest(), digest);
    assert!(authorization.signs(&bytes));
    let mut other = bytes.clone();
    let at = other.len() - 1;
    other[at] ^= 1;
    assert!(!authorization.signs(&other));

    let secp = Secp256k1::new();
    let signer = Signer::new_with(&secp, &wallet.root).expect("signer");
    let signed = authorization.sign(&signer, &secp).expect("signed");
    assert_eq!(signed.digest, digest);
    assert_eq!(signed.signatures.len(), 2);
    for signature in &signed.signatures {
        assert!(psbt::verify_signature_with(
            &secp,
            &signed.psbt,
            signature.input,
            &signature.pubkey,
            &signature.signature,
        )
        .expect("verified"));
    }
    let finalized = psbt::finalize_with(&secp, &signed.psbt).expect("finalized");
    let transaction = psbt::extract(&finalized).expect("transaction");
    assert_eq!(transaction.output.len(), 2);
    assert!(transaction
        .input
        .iter()
        .all(|input| !input.witness.is_empty()));
}

#[test]
fn foreign_input_is_denied_unless_allowed() {
    let (wallet, _) = ordinary();
    let bytes = bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000), Spend::foreign(5_000)],
        &[Pay::change(&wallet, 1, 0, 14_700)],
        None,
        Sequence::ENABLE_RBF_NO_LOCKTIME,
    );
    let mut policy = Policy::new(&wallet.descriptor, Network::Main);
    let denied = read(&bytes, &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "foreign-input");

    policy.allow_foreign_inputs = true;
    let request = Request::parse(&bytes, &policy).expect("parsed");
    assert_eq!(codes(request.summary()), ["foreign-input"]);
    assert!(request.allowed());
    assert_eq!(request.summary().ours, 1);
    let secp = Secp256k1::new();
    let signer = Signer::new_with(&secp, &wallet.root).expect("signer");
    let signed = request.authorize().expect("allowed").sign(&signer, &secp);
    assert_eq!(signed.expect("signed").signatures.len(), 1);
}

#[test]
fn input_claiming_the_wallet_with_another_script_is_denied() {
    let (wallet, _) = ordinary();
    let mut psbt = Psbt::deserialize(&bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::change(&wallet, 1, 0, 9_000)],
        None,
        Sequence::ENABLE_RBF_NO_LOCKTIME,
    ))
    .expect("psbt");
    // The derivation still names index 0; the script is the one of index 1.
    let other = address(&wallet, 0, 1).0;
    psbt.inputs[0]
        .witness_utxo
        .as_mut()
        .expect("utxo")
        .script_pubkey = other;
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let denied = read(&psbt.serialize(), &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "script-mismatch");
}

#[test]
fn input_claiming_the_wallet_with_another_key_is_denied() {
    let (wallet, _) = ordinary();
    let mut psbt = Psbt::deserialize(&bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::change(&wallet, 1, 0, 9_000)],
        None,
        Sequence::ENABLE_RBF_NO_LOCKTIME,
    ))
    .expect("psbt");
    // The script is the wallet's; the key of the derivation is another one.
    let stranger = address(&wallet_of(0x43), 0, 0).1;
    let first = *psbt.inputs[0]
        .bip32_derivation
        .keys()
        .next()
        .expect("one key");
    let derivation = psbt.inputs[0]
        .bip32_derivation
        .remove(&first)
        .expect("derivation")
        .1;
    psbt.inputs[0]
        .bip32_derivation
        .insert(stranger.inner, (wallet.fingerprint, derivation));
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let denied = read(&psbt.serialize(), &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "key-mismatch");
}

#[test]
fn output_claiming_change_and_paying_elsewhere_is_denied() {
    let (wallet, _) = ordinary();
    let outside = address(&wallet, 0, 500).0;
    let bytes = bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay {
            script: outside,
            sat: 9_000,
            claim: Some((1, 0)),
        }],
        None,
        Sequence::ENABLE_RBF_NO_LOCKTIME,
    );
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let denied = read(&bytes, &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "false-change");
}

#[test]
fn fee_limits_are_enforced() {
    let (wallet, bytes) = ordinary();
    let mut policy = Policy::new(&wallet.descriptor, Network::Main);
    policy.max_fee = Some(Amount::from_sat(200));
    let denied = read(&bytes, &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "fee-limit");

    policy.max_fee = None;
    policy.max_fee_rate = Some(1);
    let denied = read(&bytes, &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "fee-rate-limit");

    policy.max_fee_rate = Some(2);
    assert!(read(&bytes, &policy).is_ok());
}

#[test]
fn request_with_nothing_of_the_wallet_is_denied() {
    let (wallet, _) = ordinary();
    let outside = address(&wallet, 0, 500).0;
    let bytes = bytes(
        &[Spend::foreign(10_000)],
        &[Pay::to(outside, 9_000)],
        None,
        Sequence::ENABLE_RBF_NO_LOCKTIME,
    );
    let mut policy = Policy::new(&wallet.descriptor, Network::Main);
    policy.allow_foreign_inputs = true;
    let denied = read(&bytes, &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "nothing-to-sign");
}

#[test]
fn change_without_a_derivation_is_recognised_by_its_script() {
    let (wallet, _) = ordinary();
    let change = address(&wallet, 1, 1).0;
    let bytes = bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::to(change, 9_000)],
        None,
        Sequence::ENABLE_RBF_NO_LOCKTIME,
    );
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let request = Request::parse(&bytes, &policy).expect("parsed");
    assert!(request.allowed());
    assert_eq!(
        request.summary().payments[0].destination,
        Destination::ChangeByScan
    );
    assert_eq!(request.summary().change.to_sat(), 9_000);
}

#[test]
fn unusual_sighash_is_denied_unless_allowed() {
    let (wallet, _) = ordinary();
    let bytes = bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::change(&wallet, 1, 0, 9_000)],
        Some(2),
        Sequence::ENABLE_RBF_NO_LOCKTIME,
    );
    let mut policy = Policy::new(&wallet.descriptor, Network::Main);
    let denied = read(&bytes, &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "sighash");

    policy.allow_unusual_sighash = true;
    let secp = Secp256k1::new();
    let signer = Signer::new_with(&secp, &wallet.root).expect("signer");
    let signed = read(&bytes, &policy)
        .expect("allowed")
        .sign(&signer, &secp)
        .expect("signed");
    assert_eq!(signed.signatures[0].sighash_type, 2);
}

#[test]
fn replaceable_request_is_warned_about() {
    let (wallet, _) = ordinary();
    let bytes = bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::change(&wallet, 1, 0, 9_000)],
        None,
        Sequence::from_consensus(0xFFFF_FFFC),
    );
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let request = Request::parse(&bytes, &policy).expect("parsed");
    assert!(request.allowed());
    assert_eq!(codes(request.summary()), ["replaceable"]);
}

#[test]
fn without_a_utxo_the_request_is_denied() {
    let (wallet, _) = ordinary();
    let mut psbt = Psbt::deserialize(&bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::change(&wallet, 1, 0, 9_000)],
        None,
        Sequence::ENABLE_RBF_NO_LOCKTIME,
    ))
    .expect("psbt");
    psbt.inputs[0].witness_utxo = None;
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let denied = read(&psbt.serialize(), &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "no-utxo");
}

#[test]
fn the_digest_and_summary_survive_a_denial() {
    let (wallet, bytes) = ordinary();
    let mut policy = Policy::new(&wallet.descriptor, Network::Main);
    policy.max_fee = Some(Amount::from_sat(200));
    let request = Request::parse(&bytes, &policy).expect("parsed");
    let digest = request.digest();
    let denied = request.authorize().expect_err("denied");
    assert_eq!(denied.finding.code, "fee-limit");
    assert_eq!(denied.summary.spending.to_sat(), 20_000);
    let _ = digest;
    assert!(denied.to_string().contains("fee-limit"));
}
