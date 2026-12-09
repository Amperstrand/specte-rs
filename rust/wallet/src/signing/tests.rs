use super::*;
use alloc::vec;
use bitcoin::absolute::LockTime;
use bitcoin::bip32::ChildNumber;
use bitcoin::hashes::{sha256d, Hash};
use bitcoin::hex::DisplayHex;
use bitcoin::key::PublicKey;
use bitcoin::psbt::PsbtSighashType;
use bitcoin::sighash::EcdsaSighashType;
use bitcoin::transaction::Version;
use bitcoin::{OutPoint, ScriptBuf, Sequence, TxIn, Txid, Witness};
use core::str::FromStr;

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
        Sequence::MAX,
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
        Sequence::MAX,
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
        Sequence::MAX,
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
        Sequence::MAX,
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
        Sequence::MAX,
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
        Sequence::MAX,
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
        Sequence::MAX,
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
        Sequence::MAX,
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

/// "Only sign ALL": the user saw the sighash flags and chose the default type. The
/// inputs that carry another standard type are left unsigned, and the request goes on
/// with the rest; the finding says which.
#[test]
fn only_sign_all_leaves_the_unusual_inputs_unsigned() {
    let (wallet, _) = ordinary();
    let mut psbt = Psbt::deserialize(&bytes(
        &[
            Spend::ours(&wallet, 0, 0, 10_000),
            Spend::ours(&wallet, 0, 1, 10_000),
        ],
        &[Pay::change(&wallet, 1, 0, 19_700)],
        None,
        Sequence::MAX,
    ))
    .expect("psbt");
    psbt.inputs[1].sighash_type = Some(PsbtSighashType::from_str("3").expect("type"));
    let bytes = psbt.serialize();

    let mut policy = Policy::new(&wallet.descriptor, Network::Main);
    policy.skip_unusual_sighash = true;
    let request = Request::parse(&bytes, &policy).expect("parsed");
    assert!(request.allowed(), "{:?}", request.summary().findings);
    assert_eq!(request.ours().collect::<Vec<_>>(), [0]);
    assert_eq!(request.summary().ours, 1);
    assert_eq!(codes(request.summary()), ["sighash"]);
    assert!(request.summary().findings[0]
        .detail
        .ends_with("left unsigned under this policy"));
    assert_eq!(request.summary().spending.to_sat(), 10_000);

    let secp = Secp256k1::new();
    let signer = Signer::new_with(&secp, &wallet.root).expect("signer");
    let signed = read(&bytes, &policy)
        .expect("allowed")
        .sign(&signer, &secp)
        .expect("signed");
    assert_eq!(signed.signatures.len(), 1);
    assert_eq!(signed.psbt.inputs[0].partial_sigs.len(), 1);
    assert!(signed.psbt.inputs[1].partial_sigs.is_empty());
}

/// "Only sign ALL" on a request where every input of the wallet carries another type:
/// nothing is left to sign, and the request is denied as such.
#[test]
fn only_sign_all_with_no_default_input_is_nothing_to_sign() {
    let (wallet, _) = ordinary();
    let bytes = bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::change(&wallet, 1, 0, 9_700)],
        Some(2),
        Sequence::MAX,
    );
    let mut policy = Policy::new(&wallet.descriptor, Network::Main);
    policy.skip_unusual_sighash = true;
    let request = Request::parse(&bytes, &policy).expect("parsed");
    assert_eq!(request.ours().count(), 0);
    let denied = request.authorize().expect_err("denied");
    assert_eq!(denied.finding.code, "nothing-to-sign");
}

/// A type the crate cannot sign stops the request whatever the policy says about the
/// standard ones.
#[test]
fn only_sign_all_does_not_take_a_type_that_cannot_be_signed() {
    let (wallet, _) = ordinary();
    let mut psbt = Psbt::deserialize(&bytes(
        &[
            Spend::ours(&wallet, 0, 0, 10_000),
            Spend::ours(&wallet, 0, 1, 10_000),
        ],
        &[Pay::change(&wallet, 1, 0, 19_700)],
        None,
        Sequence::MAX,
    ))
    .expect("psbt");
    psbt.inputs[1].sighash_type = Some(PsbtSighashType::from_str("4").expect("type"));
    let mut policy = Policy::new(&wallet.descriptor, Network::Main);
    policy.skip_unusual_sighash = true;
    let denied = read(&psbt.serialize(), &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "sighash");
    assert!(denied
        .finding
        .detail
        .ends_with("which this wallet cannot sign"));
}

#[test]
fn without_a_utxo_the_request_is_denied() {
    let (wallet, _) = ordinary();
    let mut psbt = Psbt::deserialize(&bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::change(&wallet, 1, 0, 9_000)],
        None,
        Sequence::MAX,
    ))
    .expect("psbt");
    psbt.inputs[0].witness_utxo = None;
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let denied = read(&psbt.serialize(), &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "no-utxo");
}

#[test]
fn a_denial_carries_the_summary() {
    let (wallet, bytes) = ordinary();
    let mut policy = Policy::new(&wallet.descriptor, Network::Main);
    policy.max_fee = Some(Amount::from_sat(200));
    let request = Request::parse(&bytes, &policy).expect("parsed");
    let denied = request.authorize().expect_err("denied");
    assert_eq!(denied.finding.code, "fee-limit");
    assert_eq!(denied.summary.spending.to_sat(), 20_000);
    assert!(denied.to_string().contains("fee-limit"));
}

#[test]
fn a_derivation_of_the_seed_outside_the_descriptor_is_denied() {
    let (wallet, _) = ordinary();
    let mut psbt = Psbt::deserialize(&bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::change(&wallet, 1, 0, 9_000)],
        None,
        Sequence::MAX,
    ))
    .expect("psbt");
    // Another account of the same seed, named on the wallet's input: the signer would
    // sign with it, for a transaction the review never mentioned.
    let elsewhere = wallet
        .root
        .derive(&[84 + HARDENED, HARDENED, HARDENED + 1, 0, 0])
        .expect("key")
        .public_key()
        .expect("public key");
    let other = [84 + HARDENED, HARDENED, HARDENED + 1, 0, 0]
        .into_iter()
        .map(ChildNumber::from)
        .collect();
    psbt.inputs[0]
        .bip32_derivation
        .insert(elsewhere.inner, (wallet.fingerprint, other));
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let denied = read(&psbt.serialize(), &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "unknown-derivation");
}

/// Two wallets of one device share the seed. With the other wallet in the policy, its input
/// is shown as its own and left to it; without the list it is a key of the seed the
/// descriptor does not place.
#[test]
fn an_input_of_another_wallet_of_the_seed_is_that_wallets() {
    let (wallet, _) = ordinary();
    let account = [84 + HARDENED, HARDENED, 1 + HARDENED];
    let zpub = wallet
        .root
        .derive(&account)
        .expect("account")
        .to_public()
        .expect("public")
        .with_version(slip132::version(Network::Main, "zpub").expect("zpub"));
    let text = format!(
        "wpkh([{}/84h/0h/1h]{}/{{0,1}}/*)",
        wallet.fingerprint.as_bytes().to_lower_hex_string(),
        zpub.to_base58(None).expect("base58")
    );
    let other = Descriptor::parse(&text).expect("descriptor");
    let path: DerivationPath = [84 + HARDENED, HARDENED, 1 + HARDENED, 0, 0]
        .into_iter()
        .map(ChildNumber::from)
        .collect();
    let theirs = Spend {
        script: other.address(0, 0).expect("address").script_pubkey,
        key: wallet
            .root
            .derive(&[84 + HARDENED, HARDENED, 1 + HARDENED, 0, 0])
            .expect("key")
            .public_key()
            .expect("public key"),
        fingerprint: wallet.fingerprint,
        path,
        sat: 5_000,
    };
    let bytes = bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000), theirs],
        &[Pay::change(&wallet, 1, 0, 13_000)],
        None,
        Sequence::MAX,
    );

    let mut policy = Policy::new(&wallet.descriptor, Network::Main);
    policy.allow_foreign_inputs = true;
    let denied = read(&bytes, &policy).expect_err("denied without the list");
    assert_eq!(denied.finding.code, "unknown-derivation");

    let others = [&other];
    policy.other_wallets = &others;
    let request = Request::parse(&bytes, &policy).expect("parsed");
    assert!(request.allowed(), "{:?}", request.summary().findings);
    assert_eq!(request.summary().spending.to_sat(), 10_000);
    assert_eq!(request.summary().theirs.to_sat(), 5_000);
    assert_eq!(request.summary().ours, 1);
    assert!(request.ours().eq(0..1));
    assert_eq!(request.summary().fee.to_sat(), 2_000);
    assert!(
        request
            .summary()
            .findings
            .iter()
            .any(|finding| finding.code == "other-wallet" && finding.severity == Severity::Warn),
        "{:?}",
        request.summary().findings
    );
    let secp = Secp256k1::new();
    let signer = Signer::new_with(&secp, &wallet.root).expect("signer");
    let signed = request
        .authorize()
        .expect("allowed")
        .sign(&signer, &secp)
        .expect("signed");
    assert_eq!(signed.psbt.inputs[0].partial_sigs.len(), 1);
    assert!(
        signed.psbt.inputs[1].partial_sigs.is_empty(),
        "left to the other wallet"
    );
}

#[test]
fn a_derivation_of_another_wallet_on_the_wallets_input_is_left_alone() {
    let (wallet, _) = ordinary();
    let other = wallet_of(0x43);
    let mut psbt = Psbt::deserialize(&bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::change(&wallet, 1, 0, 9_000)],
        None,
        Sequence::MAX,
    ))
    .expect("psbt");
    let (_, cosigner) = address(&other, 0, 0);
    psbt.inputs[0]
        .bip32_derivation
        .insert(cosigner.inner, (other.fingerprint, path(0, 0)));
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let request = Request::parse(&psbt.serialize(), &policy).expect("parsed");
    assert!(request.allowed(), "{:?}", request.summary().findings);
    let secp = Secp256k1::new();
    let signer = Signer::new_with(&secp, &wallet.root).expect("signer");
    let signed = request
        .authorize()
        .expect("allowed")
        .sign(&signer, &secp)
        .expect("signed");
    assert_eq!(signed.signatures.len(), 1);
    // The PSBT goes back as it came, with the cosigner's derivation.
    assert_eq!(signed.psbt.inputs[0].bip32_derivation.len(), 2);
}

#[test]
fn a_cosigner_can_its_own_sighash_type() {
    let (wallet, _) = ordinary();
    let mut psbt = Psbt::deserialize(&bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000), Spend::foreign(5_000)],
        &[Pay::change(&wallet, 1, 0, 14_700)],
        None,
        Sequence::MAX,
    ))
    .expect("psbt");
    // SIGHASH_SINGLE on the other wallet's input: not this wallet's business.
    psbt.inputs[1].sighash_type = Some(PsbtSighashType::from_str("3").expect("type"));
    let mut policy = Policy::new(&wallet.descriptor, Network::Main);
    policy.allow_foreign_inputs = true;
    let request = Request::parse(&psbt.serialize(), &policy).expect("parsed");
    assert!(request.allowed(), "{:?}", request.summary().findings);
    assert_eq!(codes(request.summary()), ["foreign-input"]);
}

#[test]
fn amounts_that_do_not_add_up_are_denied() {
    let (wallet, _) = ordinary();
    let bytes = bytes(
        &[Spend::ours(&wallet, 0, 0, u64::MAX)],
        &[
            Pay::change(&wallet, 1, 0, u64::MAX),
            Pay::change(&wallet, 1, 1, 1),
        ],
        None,
        Sequence::MAX,
    );
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let denied = read(&bytes, &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "amount-overflow");
}

#[test]
fn an_output_without_an_address_form_is_shown_by_its_script() {
    let (wallet, _) = ordinary();
    let anyone = ScriptBuf::from_bytes(vec![0x51]);
    let bytes = bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::to(anyone, 9_000)],
        None,
        Sequence::MAX,
    );
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let request = Request::parse(&bytes, &policy).expect("parsed");
    let summary = request.summary();
    assert_eq!(summary.payments[0].destination, Destination::External);
    assert!(summary.payments[0].address.is_none());
    assert!(summary.to_string().contains("\nscript 51 9000 sat"));
    assert_eq!(codes(summary), ["unknown-script"]);
}

#[test]
fn an_input_spending_another_transaction_is_denied() {
    let (wallet, _) = ordinary();
    let spend = Spend::ours(&wallet, 0, 0, 10_000);
    let mut psbt = Psbt::deserialize(&bytes(
        core::slice::from_ref(&spend),
        &[Pay::change(&wallet, 1, 0, 9_000)],
        None,
        Sequence::MAX,
    ))
    .expect("psbt");
    // A legacy input: its utxo is the whole transaction, which must be the one named.
    let funding = bitcoin::Transaction {
        version: Version::TWO,
        lock_time: LockTime::ZERO,
        input: Vec::new(),
        output: vec![TxOut {
            value: Amount::from_sat(10_000),
            script_pubkey: spend.script.clone(),
        }],
    };
    psbt.inputs[0].witness_utxo = None;
    psbt.inputs[0].non_witness_utxo = Some(funding);
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let denied = read(&psbt.serialize(), &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "utxo-mismatch");

    let named = psbt.inputs[0]
        .non_witness_utxo
        .as_ref()
        .expect("utxo")
        .compute_txid();
    psbt.unsigned_tx.input[0].previous_output.txid = named;
    let request = Request::parse(&psbt.serialize(), &policy).expect("parsed");
    assert!(request.allowed(), "{:?}", request.summary().findings);
    assert_eq!(request.summary().spending.to_sat(), 10_000);
}

#[test]
fn an_input_missing_its_scripts_is_denied() {
    let root = HdKey::from_seed(&[0x44; 64]).expect("root");
    let fingerprint = Fingerprint::from(root.my_fingerprint().expect("fingerprint"));
    let ypub = root
        .derive(&ACCOUNT)
        .expect("account")
        .to_public()
        .expect("public")
        .with_version(slip132::version(Network::Main, "ypub").expect("ypub"));
    let text = format!(
        "sh(wpkh([{}/84h/0h/0h]{}/{{0,1}}/*))",
        fingerprint.as_bytes().to_lower_hex_string(),
        ypub.to_base58(None).expect("base58")
    );
    let descriptor = Descriptor::parse(&text).expect("descriptor");
    let derived = descriptor.derive(0, 0).expect("derived");
    let key = root
        .derive(&[84 + HARDENED, HARDENED, HARDENED, 0, 0])
        .expect("key")
        .public_key()
        .expect("public key");
    let spend = Spend {
        script: derived.script_pubkey.clone(),
        key,
        fingerprint,
        path: path(0, 0),
        sat: 10_000,
    };
    let outside = address(&wallet_of(0x42), 0, 500).0;
    let mut psbt = Psbt::deserialize(&bytes(
        &[spend],
        &[Pay::to(outside, 9_000)],
        None,
        Sequence::MAX,
    ))
    .expect("psbt");
    let policy = Policy::new(&descriptor, Network::Main);
    // Without its redeem script the signer would refuse it after the user's word.
    let denied = read(&psbt.serialize(), &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "script-mismatch");

    // With it: the wallet's input, and it signs.
    psbt.inputs[0].redeem_script = derived.redeem_script.clone();
    let request = Request::parse(&psbt.serialize(), &policy).expect("parsed");
    assert!(request.allowed(), "{:?}", request.summary().findings);
    let secp = Secp256k1::new();
    let signer = Signer::new_with(&secp, &root).expect("signer");
    let signed = request
        .authorize()
        .expect("allowed")
        .sign(&signer, &secp)
        .expect("signed");
    let finalized = psbt::finalize_with(&secp, &signed.psbt).expect("finalized");
    let transaction = psbt::extract(&finalized).expect("transaction");
    assert!(!transaction.input[0].witness.is_empty());
}

#[test]
fn a_sighash_type_that_cannot_be_signed_is_denied() {
    let (wallet, _) = ordinary();
    let mut psbt = Psbt::deserialize(&bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::change(&wallet, 1, 0, 9_000)],
        None,
        Sequence::MAX,
    ))
    .expect("psbt");
    psbt.inputs[0].sighash_type = Some(PsbtSighashType::from_str("4").expect("type"));
    let mut policy = Policy::new(&wallet.descriptor, Network::Main);
    policy.allow_unusual_sighash = true;
    let denied = read(&psbt.serialize(), &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "sighash");
}

#[test]
fn a_signer_of_another_wallet_signs_nothing_and_says_so() {
    let (wallet, _) = ordinary();
    let mut psbt = Psbt::deserialize(&bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::change(&wallet, 1, 0, 9_000)],
        None,
        Sequence::MAX,
    ))
    .expect("psbt");
    // A signature the host put there is not the wallet's.
    let key = address(&wallet, 0, 0).1;
    // The wallet key's signature over another message, with the type SIGHASH_ALL.
    let secret = wallet
        .root
        .derive(&[84 + HARDENED, HARDENED, HARDENED, 0, 0])
        .expect("key")
        .secret_key()
        .expect("secret");
    let other =
        Secp256k1::signing_only().sign_ecdsa(&secp256k1::Message::from_digest([0; 32]), &secret);
    let stale = bitcoin::ecdsa::Signature {
        signature: other,
        sighash_type: EcdsaSighashType::All,
    };
    psbt.inputs[0].partial_sigs.insert(key, stale);
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let secp = Secp256k1::new();
    let stranger = Signer::new_with(&secp, &wallet_of(0x43).root).expect("signer");
    let authorization = read(&psbt.serialize(), &policy).expect("allowed");
    assert!(authorization.sign(&stranger, &secp).is_err());

    // The wallet's own signer signs over it.
    let signer = Signer::new_with(&secp, &wallet.root).expect("signer");
    let authorization = read(&psbt.serialize(), &policy).expect("allowed");
    let signed = authorization.sign(&signer, &secp).expect("signed").psbt;
    assert_ne!(signed.inputs[0].partial_sigs[&key], stale);
}

#[test]
fn a_payment_to_a_receiving_address_is_shown_as_one() {
    let (wallet, _) = ordinary();
    let mine = address(&wallet, 0, 0).0;
    let bytes = bytes(
        &[Spend::ours(&wallet, 0, 1, 10_000)],
        &[Pay::to(mine, 9_000)],
        None,
        Sequence::MAX,
    );
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let request = Request::parse(&bytes, &policy).expect("parsed");
    let summary = request.summary();
    assert_eq!(summary.payments[0].destination, Destination::External);
    assert_eq!(summary.change.to_sat(), 0);
    assert!(summary.to_string().contains("\nbc1q"), "{}", summary);
}

#[test]
fn bytes_after_the_psbt_are_refused() {
    let (wallet, bytes) = ordinary();
    let mut more = bytes.clone();
    more.push(0x00);
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    assert!(matches!(
        Request::parse(&more, &policy),
        Err(Error::PSBTError)
    ));
    assert!(psbt::decode(&more).is_err());
    let psbt = psbt::decode(&bytes).expect("decoded");
    assert_eq!(psbt::encode(&psbt), bytes);
}

#[test]
fn a_finalized_input_of_the_wallet_is_denied() {
    let (wallet, _) = ordinary();
    let mut psbt = Psbt::deserialize(&bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::change(&wallet, 1, 0, 9_000)],
        None,
        Sequence::MAX,
    ))
    .expect("psbt");
    psbt.inputs[0].final_script_witness = Some(Witness::default());
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let denied = read(&psbt.serialize(), &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "finalized-input");
}

#[test]
fn the_spend_shown_is_the_wallets_own() {
    let (wallet, _) = ordinary();
    let bytes = bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000), Spend::foreign(5_000)],
        &[Pay::change(&wallet, 1, 0, 14_700)],
        None,
        Sequence::MAX,
    );
    let mut policy = Policy::new(&wallet.descriptor, Network::Main);
    policy.allow_foreign_inputs = true;
    let summary = Request::parse(&bytes, &policy).expect("parsed").summary;
    assert_eq!(summary.spending.to_sat(), 10_000);
    assert_eq!(summary.theirs.to_sat(), 5_000);
    assert!(
        summary
            .to_string()
            .contains("spend 10000 sat and 5000 sat of other wallets, fee 300 sat"),
        "{summary}"
    );
}

#[test]
fn the_policy_does_not_print_its_keys() {
    let (wallet, _) = ordinary();
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let printed = format!("{policy:?}");
    assert!(printed.contains("Wpkh"), "{printed}");
    assert!(!printed.contains("zpub"), "{printed}");
}

#[test]
fn a_derivation_the_wallet_cannot_follow_is_denied() {
    let (wallet, _) = ordinary();
    let mut spend = Spend::ours(&wallet, 0, 0, 10_000);
    // A hardened index where the wallet's wildcard is not hardened.
    spend.path = [84 + HARDENED, HARDENED, HARDENED, 0, HARDENED]
        .into_iter()
        .map(ChildNumber::from)
        .collect();
    let bytes = bytes(
        &[spend],
        &[Pay::change(&wallet, 1, 0, 9_000)],
        None,
        Sequence::MAX,
    );
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let denied = read(&bytes, &policy).expect_err("denied");
    assert_eq!(denied.finding.code, "bad-derivation");
}

#[test]
fn replaceable_is_what_bip_125_calls_it() {
    let (wallet, _) = ordinary();
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let none: [&'static str; 0] = [];
    for (sequence, replaceable) in [
        (0xFFFF_FFFC, true),
        (0xFFFF_FFFD, true),
        (0xFFFF_FFFE, false),
        (0xFFFF_FFFF, false),
    ] {
        let bytes = bytes(
            &[Spend::ours(&wallet, 0, 0, 10_000)],
            &[Pay::change(&wallet, 1, 0, 9_000)],
            None,
            Sequence::from_consensus(sequence),
        );
        let summary = Request::parse(&bytes, &policy).expect("parsed").summary;
        let expected: [&'static str; 1] = ["replaceable"];
        assert_eq!(
            codes(&summary),
            if replaceable {
                expected.as_slice()
            } else {
                none.as_slice()
            },
            "sequence {sequence}"
        );
    }
}

#[test]
fn a_lock_time_that_no_input_enables_is_not_reported() {
    let (wallet, _) = ordinary();
    let mut psbt = Psbt::deserialize(&bytes(
        &[Spend::ours(&wallet, 0, 0, 10_000)],
        &[Pay::change(&wallet, 1, 0, 9_000)],
        None,
        Sequence::MAX,
    ))
    .expect("psbt");
    psbt.unsigned_tx.lock_time = LockTime::from_consensus(500_000);
    let policy = Policy::new(&wallet.descriptor, Network::Main);
    let summary = Request::parse(&psbt.serialize(), &policy)
        .expect("parsed")
        .summary;
    assert!(codes(&summary).is_empty(), "{:?}", summary.findings);

    psbt.unsigned_tx.input[0].sequence = Sequence::from_consensus(0xFFFF_FFFE);
    let summary = Request::parse(&psbt.serialize(), &policy)
        .expect("parsed")
        .summary;
    assert_eq!(codes(&summary), ["locktime"]);
}
