//! Adversarial table of how an input of a PSBT is read across the review, the
//! signing policy, the signer, and the legacy firmware (`Refs #277`).
//!
//! Each row builds one synthetic PSBT (test mnemonics only, no real keys or funds),
//! records:
//! - what the panel shows (the review text of the port: input amounts and fee),
//! - whether the port signs or refuses and with which line,
//! - when signed, which sighash scheme and satoshi amount the signature commits to
//!   (verified cryptographically with `SighashCache` and `secp256k1`),
//! - what the legacy firmware (`/root/src/specter-diy` at commit `fa39eb7`, run
//!   under its `bin/micropython_unix` simulator via `WalletManager.sign_psbt` with
//!   `PSBTView.view(..., compress=True)`) answered for the exact same PSBT.
//!
//! Every test whose name begins with `bad_` or `diverges_` documents a defect or
//! an unresolved divergence on the current tree; it is a table of observed
//! behaviour, not an approval of that behaviour.

use bitcoin::absolute::LockTime;
use bitcoin::bip32::{ChildNumber, DerivationPath, Fingerprint};
use bitcoin::ecdsa::Signature;
use bitcoin::hashes::{sha256d, Hash};
use bitcoin::key::Secp256k1;
use bitcoin::psbt::{Input, Psbt, PsbtSighashType};
use bitcoin::secp256k1::{Message, SecretKey};
use bitcoin::sighash::{EcdsaSighashType, SighashCache};
use bitcoin::transaction::Version;
use bitcoin::{
    Amount, OutPoint, PublicKey, ScriptBuf, Sequence, Transaction, TxIn, TxOut, Txid, Witness,
};
use specte_crypto::{OsEntropy, RealCrypto};
use specte_model::{Crypto, Sighash};
use specte_wallet::mnemonic;
use specte_wallet::network::{self, Network};
use specte_wallet::path::HARDENED;
use specte_wallet::psbt;
use specte_wallet::HdKey;

/// Synthetic test mnemonic of the spec (fingerprint `73c5da0a`).
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

/// Second synthetic mnemonic used as the cosigner of `LegacySh` (`3f635a63`).
const COSIGNER_WORDS: &str = "zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong";

/// Third synthetic mnemonic used for foreign inputs not imported on the device.
const FOREIGN_WORDS: &str =
    "letter advice cage absurd amount doctor acoustic avoid letter advice cage above";

/// LegacyPkh account key of `WORDS` at `m/44h/1h/0h` on regtest.
const TPUB44: &str = "tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba";

/// LegacySh device account key of `WORDS` at `m/45h/1h/0h` on regtest.
const TPUB45: &str = "tpubDDZYrRaHamqcmFWzCWbqoiYQDbbYepe5rR9vhvwokcUysunNEGDfA5U2jvoagKGkE3djj1AA3vnzfsTrYPHKSNg3Rh1WjWHztS6f27GKhBp";

/// LegacySh cosigner account key of `COSIGNER_WORDS` at `m/45h/1h/0h` on regtest.
const COSIGNER_FP: &str = "3f635a63";
const COSIGNER_TPUB45: &str = "tpubDCGxHW3RGhPiVyUHFqHPHSVVH33D8yzoVCptPqPZ5toUdk2e8xfTTSP3i5Aqpj334rvFrutMgubG4mqF7eAbNtKdaomHrUSz6GXsKC4Awkt";

/// Exact refusal line of the legacy when no input got a signature (`manager.py:1034`).
const NOTHING_SIGNED: &str = "error: We didn't add any signatures!\n\nMaybe you forgot to import the wallet?\n\nScan the wallet descriptor to import it.";

/// Exact refusal line of the legacy when `non_witness_utxo` has the wrong txid
/// (`embit/psbt.py:296`, wrapped by `src/apps/wallets/manager.py:315`).
#[allow(dead_code)]
const LEGACY_WRONG_PREVTX: &str =
    "error: Invalid PSBT:\n\nPrevious txid doesn't match non_witness_utxo txid";

/// Port refusal line when `amounts()` computes a negative fee (`sign.rs:339`).
const PORT_NEGATIVE_FEE: &str = "error: Invalid PSBT:\n\nit pays more than it spends";

/// All six standard ECDSA sighash variants tested across every scenario.
const SIGHASHES: [(&str, Option<EcdsaSighashType>); 6] = [
    ("ALL", None),
    ("NONE", Some(EcdsaSighashType::None)),
    ("SINGLE", Some(EcdsaSighashType::Single)),
    ("ALL|ACP", Some(EcdsaSighashType::AllPlusAnyoneCanPay)),
    ("NONE|ACP", Some(EcdsaSighashType::NonePlusAnyoneCanPay)),
    ("SINGLE|ACP", Some(EcdsaSighashType::SinglePlusAnyoneCanPay)),
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Ownership {
    /// Single input owned by one of the device's wallets (`Default`, `LegacyPkh`, or `LegacySh`).
    Ours,
    /// Two inputs: input 0 is an honest `Default` P2WPKH input (10,000 sat); input 1 is
    /// the adversarial input belonging to an external wallet (shown, not signed).
    ForeignWithOurs,
    /// Single input belonging to an external wallet (shown, nothing signed).
    ForeignOnly,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Scenario {
    /// Category 1a: P2WPKH with both UTXOs, same script, `witness_utxo` (100k) > `non_witness_utxo` (10k).
    BothUtxosWitnessLarger,
    /// Category 1b / 4: P2WPKH with both UTXOs, same script, `non_witness_utxo` (100k) > `witness_utxo` (10k).
    BothUtxosNonWitnessLarger,
    /// Category 1c: P2WPKH with both UTXOs, same value (10k), different `script_pubkey`.
    BothUtxosDifferentScript,
    /// Category 2a / 4: P2PKH carrying only `witness_utxo` (10k; chain UTXO is 100k).
    WitnessUtxoOnP2pkh,
    /// Category 2b / 4: bare P2SH (`sh(sortedmulti(1,...))`) carrying only `witness_utxo` (10k; chain UTXO is 100k).
    WitnessUtxoOnP2sh,
    /// Category 1+2+4: P2PKH carrying both UTXOs, `non_witness_utxo` (100k) > `witness_utxo` (10k).
    BothUtxosOnP2pkhNonWitnessLarger,
    /// Category 3a: P2PKH carrying only a `non_witness_utxo` whose txid != `previous_output.txid` (same `vout = 0`).
    WrongNonWitnessUtxoOnlyP2pkh,
    /// Category 3b: P2WPKH carrying only a `non_witness_utxo` whose txid != `previous_output.txid` (same `vout = 0`).
    WrongNonWitnessUtxoOnlyP2wpkh,
    /// Category 3c: P2WPKH carrying both `witness_utxo` (10k) and a wrong-txid `non_witness_utxo` (same `vout = 0`).
    WrongNonWitnessUtxoWithWitnessUtxo,
    /// Category 4a: P2WPKH carrying only `witness_utxo` (10k) while chain UTXO is 100k (no `non_witness_utxo`).
    FeeLiedWitnessOnlyP2wpkh,
    /// Category 4b: P2WPKH carrying matching `non_witness_utxo` (100k) and lied `witness_utxo` (5k), paying 9k (or 19k).
    FeeNegativeWitnessPositiveChain,
}

/// Cryptographic commitment observed on a produced signature.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Committed {
    /// BIP-143 SegWit v0 sighash committing to the given satoshi amount.
    SegwitV0 { amount: u64, sighash: u8 },
    /// Legacy pre-SegWit sighash (commits to no input amount).
    Legacy { sighash: u8 },
}

/// What the legacy firmware answered when run under `bin/micropython_unix` on the
/// exact same PSBT (`WalletManager.sign_psbt`, `PSBTView.view(..., compress=True)`).
#[derive(Clone, Debug, PartialEq, Eq)]
#[allow(dead_code)]
enum LegacyOutcome {
    /// Shown by `confirm_transaction` (`manager.py:322`, `:382`) and signed (`manager.py:1010`).
    Signed {
        /// Input values shown on the details page (`manager.py:935`, `embit/psbt.py:257-264`).
        panel_values: &'static [u64],
        /// Fee shown on the screen (`manager.py:985`).
        panel_fee: u64,
        /// Amount committed to by the legacy's signature on input 0 (always BIP-143 in our
        /// scenarios because `embit/psbtview.py:657` sets `is_segwit` whenever `inp.witness_utxo`
        /// is set).
        sig0_segwit_amount: u64,
        /// Citation to the legacy code responsible for this answer.
        cite: &'static str,
    },
    /// Shown on `TransactionScreen` and then failed at signing (`manager.py:1034`).
    ShownThenRefused {
        panel_values: &'static [u64],
        panel_fee: u64,
        error: &'static str,
        cite: &'static str,
    },
    /// Refused in `preprocess_psbt` before any confirmation screen (`manager.py:311-315`).
    RefusedBeforePanel {
        error: &'static str,
        cite: &'static str,
    },
}

struct Keys {
    secp: Secp256k1<bitcoin::secp256k1::All>,
    ours: HdKey,
    cosigner: HdKey,
    foreign: HdKey,
}

impl Keys {
    fn new() -> Self {
        let secp = Secp256k1::new();
        let seed = |words: &str| mnemonic::to_seed(words, "").expect("synthetic seed");
        Self {
            secp,
            ours: HdKey::from_seed(&seed(WORDS)).expect("ours root"),
            cosigner: HdKey::from_seed(&seed(COSIGNER_WORDS)).expect("cosigner root"),
            foreign: HdKey::from_seed(&seed(FOREIGN_WORDS)).expect("foreign root"),
        }
    }
}

/// The redeem script of `sortedmulti(1, a, b)`: `OP_1 <the lesser key> <the greater
/// key> OP_2 OP_CHECKMULTISIG`, the keys in the order of their compressed bytes.
fn sortedtwo_redeem(first: &PublicKey, second: &PublicKey) -> ScriptBuf {
    let mut lesser = first.to_bytes();
    let mut greater = second.to_bytes();
    if greater < lesser {
        core::mem::swap(&mut lesser, &mut greater);
    }
    let mut bytes = vec![0x51, 0x21];
    bytes.extend_from_slice(&lesser);
    bytes.push(0x21);
    bytes.extend_from_slice(&greater);
    bytes.extend_from_slice(&[0x52, 0xae]);
    ScriptBuf::from_bytes(bytes)
}

fn device_with_wallets() -> RealCrypto {
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(OsEntropy));
    crypto.load_words(WORDS).expect("loaded");
    crypto
        .add_wallet(
            "LegacyPkh",
            &format!("pkh([73c5da0a/44h/1h/0h]{TPUB44}/{{0,1}}/*)"),
        )
        .expect("add LegacyPkh");
    crypto
        .add_wallet(
            "LegacySh",
            &format!(
                "sh(sortedmulti(1,[73c5da0a/45h/1h/0h]{TPUB45}/{{0,1}}/*,[{COSIGNER_FP}/45h/1h/0h]{COSIGNER_TPUB45}/{{0,1}}/*))"
            ),
        )
        .expect("add LegacySh");
    crypto
}

fn sign_held(crypto: &mut RealCrypto, sighash: Sighash) -> Result<String, String> {
    crypto.sign(sighash, crypto.held().unwrap_or([0; 32]))
}

fn external_spk(tag: u8) -> ScriptBuf {
    let secp = Secp256k1::signing_only();
    let sk = SecretKey::from_slice(&[tag; 32]).expect("synthetic key");
    let pk = PublicKey::new(bitcoin::secp256k1::PublicKey::from_secret_key(&secp, &sk));
    network::p2wpkh(&pk)
}

fn funding_tx(spk: &ScriptBuf, value: u64, nonce_byte: u8) -> Transaction {
    Transaction {
        version: Version::TWO,
        lock_time: LockTime::ZERO,
        input: vec![TxIn {
            previous_output: OutPoint {
                txid: Txid::from_raw_hash(sha256d::Hash::from_byte_array([nonce_byte; 32])),
                vout: 0,
            },
            script_sig: ScriptBuf::new(),
            sequence: Sequence::MAX,
            witness: Witness::default(),
        }],
        output: vec![TxOut {
            value: Amount::from_sat(value),
            script_pubkey: spk.clone(),
        }],
    }
}

struct InputSpec {
    spk: ScriptBuf,
    redeem: Option<ScriptBuf>,
    derivs: Vec<(bitcoin::secp256k1::PublicKey, Fingerprint, DerivationPath)>,
}

fn derivation_path(steps: &[u32]) -> DerivationPath {
    steps.iter().copied().map(ChildNumber::from).collect()
}

fn make_input_spec(keys: &Keys, is_ours: bool, kind: &str, index: u32) -> InputSpec {
    let root = if is_ours { &keys.ours } else { &keys.foreign };
    let fp = Fingerprint::from(root.my_fingerprint_with(&keys.secp).expect("fp"));
    match kind {
        "p2wpkh" => {
            let steps = [84 + HARDENED, 1 + HARDENED, HARDENED, 0, index];
            let pk = root
                .derive_private_with(&steps, &keys.secp)
                .expect("derive")
                .public_key_with(&keys.secp)
                .expect("pk");
            InputSpec {
                spk: network::p2wpkh(&pk),
                redeem: None,
                derivs: vec![(pk.inner, fp, derivation_path(&steps))],
            }
        }
        "p2pkh" => {
            let steps = [44 + HARDENED, 1 + HARDENED, HARDENED, 0, index];
            let pk = root
                .derive_private_with(&steps, &keys.secp)
                .expect("derive")
                .public_key_with(&keys.secp)
                .expect("pk");
            InputSpec {
                spk: network::p2pkh(&pk),
                redeem: None,
                derivs: vec![(pk.inner, fp, derivation_path(&steps))],
            }
        }
        "p2sh" => {
            // The device's wallet `LegacySh` spends with the device's key and the
            // cosigner's; an input of another wallet with two keys of its own seed, at
            // a second account no wallet of the device has.
            let steps = [45 + HARDENED, 1 + HARDENED, HARDENED, 0, index];
            let (second, steps2) = if is_ours {
                (&keys.cosigner, steps)
            } else {
                (
                    &keys.foreign,
                    [86 + HARDENED, 1 + HARDENED, HARDENED, 0, index],
                )
            };
            let pk1 = root
                .derive_private_with(&steps, &keys.secp)
                .expect("derive")
                .public_key_with(&keys.secp)
                .expect("pk");
            let pk2 = second
                .derive_private_with(&steps2, &keys.secp)
                .expect("derive")
                .public_key_with(&keys.secp)
                .expect("pk");
            let fp2 = Fingerprint::from(second.my_fingerprint_with(&keys.secp).expect("second fp"));
            let redeem = sortedtwo_redeem(&pk1, &pk2);
            InputSpec {
                spk: network::p2sh(&redeem),
                redeem: Some(redeem),
                derivs: vec![
                    (pk1.inner, fp, derivation_path(&steps)),
                    (pk2.inner, fp2, derivation_path(&steps2)),
                ],
            }
        }
        _ => unreachable!(),
    }
}

struct BuiltPsbt {
    psbt: Psbt,
    base64: String,
    /// True on-chain fee (sum of true funding UTXO values minus outputs).
    chain_fee: u64,
}

fn build_psbt(
    keys: &Keys,
    scenario: Scenario,
    ownership: Ownership,
    sighash: Option<EcdsaSighashType>,
) -> BuiltPsbt {
    let adv_kind = match scenario {
        Scenario::WitnessUtxoOnP2pkh
        | Scenario::WrongNonWitnessUtxoOnlyP2pkh
        | Scenario::BothUtxosOnP2pkhNonWitnessLarger => "p2pkh",
        Scenario::WitnessUtxoOnP2sh => "p2sh",
        _ => "p2wpkh",
    };
    let adv_spec = make_input_spec(keys, ownership == Ownership::Ours, adv_kind, 0);

    let (chain_val, funding, witness_utxo, non_witness_utxo) = match scenario {
        Scenario::BothUtxosWitnessLarger => {
            let f = funding_tx(&adv_spec.spk, 10_000, 0x11);
            (
                10_000,
                f.clone(),
                Some(TxOut {
                    value: Amount::from_sat(100_000),
                    script_pubkey: adv_spec.spk.clone(),
                }),
                Some(f),
            )
        }
        Scenario::BothUtxosNonWitnessLarger => {
            let f = funding_tx(&adv_spec.spk, 100_000, 0x12);
            (
                100_000,
                f.clone(),
                Some(TxOut {
                    value: Amount::from_sat(10_000),
                    script_pubkey: adv_spec.spk.clone(),
                }),
                Some(f),
            )
        }
        Scenario::BothUtxosDifferentScript => {
            let other_spk = external_spk(0x77);
            let f = funding_tx(&other_spk, 10_000, 0x13);
            (
                10_000,
                f.clone(),
                Some(TxOut {
                    value: Amount::from_sat(10_000),
                    script_pubkey: adv_spec.spk.clone(),
                }),
                Some(f),
            )
        }
        Scenario::WitnessUtxoOnP2pkh => {
            let f = funding_tx(&adv_spec.spk, 100_000, 0x21);
            (
                100_000,
                f,
                Some(TxOut {
                    value: Amount::from_sat(10_000),
                    script_pubkey: adv_spec.spk.clone(),
                }),
                None,
            )
        }
        Scenario::WitnessUtxoOnP2sh => {
            let f = funding_tx(&adv_spec.spk, 100_000, 0x22);
            (
                100_000,
                f,
                Some(TxOut {
                    value: Amount::from_sat(10_000),
                    script_pubkey: adv_spec.spk.clone(),
                }),
                None,
            )
        }
        Scenario::BothUtxosOnP2pkhNonWitnessLarger => {
            let f = funding_tx(&adv_spec.spk, 100_000, 0x23);
            (
                100_000,
                f.clone(),
                Some(TxOut {
                    value: Amount::from_sat(10_000),
                    script_pubkey: adv_spec.spk.clone(),
                }),
                Some(f),
            )
        }
        Scenario::WrongNonWitnessUtxoOnlyP2pkh => {
            let f = funding_tx(&adv_spec.spk, 100_000, 0x31);
            let wrong = funding_tx(&adv_spec.spk, 10_000, 0x99);
            (100_000, f, None, Some(wrong))
        }
        Scenario::WrongNonWitnessUtxoOnlyP2wpkh => {
            let f = funding_tx(&adv_spec.spk, 100_000, 0x32);
            let wrong = funding_tx(&adv_spec.spk, 10_000, 0x98);
            (100_000, f, None, Some(wrong))
        }
        Scenario::WrongNonWitnessUtxoWithWitnessUtxo => {
            let f = funding_tx(&adv_spec.spk, 100_000, 0x33);
            let wrong = funding_tx(&adv_spec.spk, 10_000, 0x97);
            (
                100_000,
                f,
                Some(TxOut {
                    value: Amount::from_sat(10_000),
                    script_pubkey: adv_spec.spk.clone(),
                }),
                Some(wrong),
            )
        }
        Scenario::FeeLiedWitnessOnlyP2wpkh => {
            let f = funding_tx(&adv_spec.spk, 100_000, 0x41);
            (
                100_000,
                f,
                Some(TxOut {
                    value: Amount::from_sat(10_000),
                    script_pubkey: adv_spec.spk.clone(),
                }),
                None,
            )
        }
        Scenario::FeeNegativeWitnessPositiveChain => {
            let f = funding_tx(&adv_spec.spk, 100_000, 0x42);
            (
                100_000,
                f.clone(),
                Some(TxOut {
                    value: Amount::from_sat(5_000),
                    script_pubkey: adv_spec.spk.clone(),
                }),
                Some(f),
            )
        }
    };

    let (vins, vouts, psbt_inputs, chain_in_total, out_total) = match ownership {
        Ownership::Ours | Ownership::ForeignOnly => {
            let vin = TxIn {
                previous_output: OutPoint {
                    txid: funding.compute_txid(),
                    vout: 0,
                },
                script_sig: ScriptBuf::new(),
                sequence: Sequence::MAX,
                witness: Witness::default(),
            };
            let vout = TxOut {
                value: Amount::from_sat(9_000),
                script_pubkey: external_spk(0x09),
            };
            let mut inp = Input {
                witness_utxo,
                non_witness_utxo,
                redeem_script: adv_spec.redeem,
                sighash_type: sighash.map(PsbtSighashType::from),
                ..Input::default()
            };
            for (pk, fp, path) in adv_spec.derivs {
                inp.bip32_derivation.insert(pk, (fp, path));
            }
            (vec![vin], vec![vout], vec![inp], chain_val, 9_000u64)
        }
        Ownership::ForeignWithOurs => {
            let ours_spec = make_input_spec(keys, true, "p2wpkh", 1);
            let ours_funding = funding_tx(&ours_spec.spk, 10_000, 0x05);
            let vin0 = TxIn {
                previous_output: OutPoint {
                    txid: ours_funding.compute_txid(),
                    vout: 0,
                },
                script_sig: ScriptBuf::new(),
                sequence: Sequence::MAX,
                witness: Witness::default(),
            };
            let vin1 = TxIn {
                previous_output: OutPoint {
                    txid: funding.compute_txid(),
                    vout: 0,
                },
                script_sig: ScriptBuf::new(),
                sequence: Sequence::MAX,
                witness: Witness::default(),
            };
            let vout0 = TxOut {
                value: Amount::from_sat(9_000),
                script_pubkey: external_spk(0x09),
            };
            let vout1 = TxOut {
                value: Amount::from_sat(10_000),
                script_pubkey: external_spk(0x0A),
            };
            let mut inp0 = Input {
                witness_utxo: Some(TxOut {
                    value: Amount::from_sat(10_000),
                    script_pubkey: ours_spec.spk.clone(),
                }),
                non_witness_utxo: Some(ours_funding),
                sighash_type: sighash.map(PsbtSighashType::from),
                ..Input::default()
            };
            for (pk, fp, path) in ours_spec.derivs {
                inp0.bip32_derivation.insert(pk, (fp, path));
            }
            let mut inp1 = Input {
                witness_utxo,
                non_witness_utxo,
                redeem_script: adv_spec.redeem,
                sighash_type: sighash.map(PsbtSighashType::from),
                ..Input::default()
            };
            for (pk, fp, path) in adv_spec.derivs {
                inp1.bip32_derivation.insert(pk, (fp, path));
            }
            (
                vec![vin0, vin1],
                vec![vout0, vout1],
                vec![inp0, inp1],
                10_000 + chain_val,
                19_000u64,
            )
        }
    };

    let tx = Transaction {
        version: Version::TWO,
        lock_time: LockTime::ZERO,
        input: vins,
        output: vouts,
    };
    let mut psbt = Psbt::from_unsigned_tx(tx).expect("unsigned tx");
    psbt.inputs = psbt_inputs;
    let base64 = psbt::encode_base64(&psbt);
    BuiltPsbt {
        psbt,
        base64,
        chain_fee: chain_in_total - out_total,
    }
}

/// Cryptographically identifies the sighash scheme and committed amount (if any) of
/// the signature placed on `input_index` of `signed`.
fn verify_commitment(
    secp: &Secp256k1<bitcoin::secp256k1::All>,
    signed: &Psbt,
    input_index: usize,
    candidates: &[u64],
) -> Committed {
    let input = &signed.inputs[input_index];
    assert_eq!(input.partial_sigs.len(), 1, "expected exactly 1 signature");
    let (
        &pubkey,
        &Signature {
            signature,
            sighash_type,
        },
    ) = input.partial_sigs.iter().next().expect("sig");
    let utxo = input
        .witness_utxo
        .as_ref()
        .or_else(|| {
            let vout = signed.unsigned_tx.input[input_index].previous_output.vout as usize;
            input
                .non_witness_utxo
                .as_ref()
                .and_then(|tx| tx.output.get(vout))
        })
        .expect("utxo");
    let script_code = input
        .witness_script
        .as_deref()
        .or(input.redeem_script.as_deref())
        .unwrap_or(utxo.script_pubkey.as_script());

    let mut cache = SighashCache::new(&signed.unsigned_tx);
    let legacy_hash = cache
        .legacy_signature_hash(input_index, script_code, sighash_type.to_u32())
        .expect("legacy sighash");
    if secp
        .verify_ecdsa(&Message::from(legacy_hash), &signature, &pubkey.inner)
        .is_ok()
    {
        return Committed::Legacy {
            sighash: sighash_type.to_u32() as u8,
        };
    }

    for &amount in candidates {
        let segwit_hash = if script_code.is_p2wpkh() {
            cache
                .p2wpkh_signature_hash(
                    input_index,
                    script_code,
                    Amount::from_sat(amount),
                    sighash_type,
                )
                .expect("p2wpkh sighash")
        } else {
            cache
                .p2wsh_signature_hash(
                    input_index,
                    script_code,
                    Amount::from_sat(amount),
                    sighash_type,
                )
                .expect("p2wsh sighash")
        };
        if secp
            .verify_ecdsa(&Message::from(segwit_hash), &signature, &pubkey.inner)
            .is_ok()
        {
            return Committed::SegwitV0 {
                amount,
                sighash: sighash_type.to_u32() as u8,
            };
        }
    }

    panic!(
        "signature on input {input_index} (sighash={sighash_type}) matched neither legacy nor any candidate amount {candidates:?}"
    );
}

fn coins(sat: u64) -> String {
    format!("{}.{:08}", sat / 100_000_000, sat % 100_000_000)
}

fn assert_panel_amounts_and_fee(
    review: &specte_model::Review,
    expected_values: &[u64],
    expected_fee: u64,
    context: &str,
) {
    for (idx, &val) in expected_values.iter().enumerate() {
        let needle = format!("{idx}: {} tBTC from ", coins(val));
        assert!(
            review.page2.iter().any(|line| line.starts_with(&needle)),
            "{context}: expected panel page2 input line starting with {needle:?}, got {:?}",
            review.page2
        );
    }
    let fee_prefix = format!("Fee: {expected_fee} satoshi");
    assert!(
        review.page.iter().any(|line| line.starts_with(&fee_prefix)),
        "{context}: expected panel page fee line starting with {fee_prefix:?}, got {:?}",
        review.page
    );
}

/// Recorded legacy answer for `(scenario, ownership)` from running
/// `/root/src/specter-diy/bin/micropython_unix` on `WalletManager.sign_psbt`
/// (`docs/research/experiments/2026-12-12-psbt-reading/`). Every sighash variant
/// in `SIGHASHES` produced the same panel values, fee, and acceptance/refusal.
fn legacy_oracle(scenario: Scenario, ownership: Ownership) -> LegacyOutcome {
    match (scenario, ownership) {
        // The legacy loads the PSBT with compress=True (manager.py:860, 319): the output
        // of non_witness_utxo at vout goes to inp._utxo (embit/psbt.py:315-318), and
        // inp.utxo is _utxo, else witness_utxo (embit/psbt.py:257-264). So it reads the
        // 10,000 sat of non_witness_utxo, not the 100,000 sat of witness_utxo.
        (Scenario::BothUtxosWitnessLarger, Ownership::Ours) => LegacyOutcome::Signed {
            panel_values: &[10_000],
            panel_fee: 1_000,
            sig0_segwit_amount: 10_000,
            cite: "embit/psbt.py:257-264,315-318; manager.py:860,935",
        },
        (Scenario::BothUtxosWitnessLarger, Ownership::ForeignWithOurs) => LegacyOutcome::Signed {
            panel_values: &[10_000, 10_000],
            panel_fee: 1_000,
            sig0_segwit_amount: 10_000,
            cite: "embit/psbt.py:257-264,315-318; manager.py:860,935",
        },
        (Scenario::BothUtxosWitnessLarger, Ownership::ForeignOnly) => {
            LegacyOutcome::ShownThenRefused {
                panel_values: &[10_000],
                panel_fee: 1_000,
                error: NOTHING_SIGNED,
                cite: "embit/psbt.py:257-264; manager.py:1034",
            }
        }

        // Same reading: the legacy shows the 100,000 sat of non_witness_utxo and a fee of
        // 91,000 sat, and signs 100,000 sat; the port reads witness_utxo (10,000 sat).
        (Scenario::BothUtxosNonWitnessLarger, Ownership::Ours)
        | (Scenario::FeeNegativeWitnessPositiveChain, Ownership::Ours) => LegacyOutcome::Signed {
            panel_values: &[100_000],
            panel_fee: 91_000,
            sig0_segwit_amount: 100_000,
            cite: "embit/psbt.py:257-264,315-318; manager.py:860,935",
        },
        (Scenario::BothUtxosNonWitnessLarger, Ownership::ForeignWithOurs)
        | (Scenario::FeeNegativeWitnessPositiveChain, Ownership::ForeignWithOurs) => {
            LegacyOutcome::Signed {
                panel_values: &[10_000, 100_000],
                panel_fee: 91_000,
                sig0_segwit_amount: 10_000,
                cite: "embit/psbt.py:257-264,315-318; manager.py:860,935",
            }
        }
        (Scenario::BothUtxosNonWitnessLarger, Ownership::ForeignOnly)
        | (Scenario::FeeNegativeWitnessPositiveChain, Ownership::ForeignOnly) => {
            LegacyOutcome::ShownThenRefused {
                panel_values: &[100_000],
                panel_fee: 91_000,
                error: NOTHING_SIGNED,
                cite: "embit/psbt.py:257-264; manager.py:1034",
            }
        }

        // Another script in non_witness_utxo: the legacy shows the input under Unknown
        // wallet and signs with the script of non_witness_utxo; the port reads witness_utxo.
        (Scenario::BothUtxosDifferentScript, Ownership::Ours) => LegacyOutcome::Signed {
            panel_values: &[10_000],
            panel_fee: 1_000,
            sig0_segwit_amount: 10_000,
            cite: "embit/psbt.py:257-264; embit/psbtview.py:651-671",
        },
        (Scenario::BothUtxosDifferentScript, Ownership::ForeignWithOurs) => LegacyOutcome::Signed {
            panel_values: &[10_000, 10_000],
            panel_fee: 1_000,
            sig0_segwit_amount: 10_000,
            cite: "embit/psbt.py:257-264; embit/psbtview.py:651-671",
        },
        (Scenario::BothUtxosDifferentScript, Ownership::ForeignOnly) => {
            LegacyOutcome::ShownThenRefused {
                panel_values: &[10_000],
                panel_fee: 1_000,
                error: NOTHING_SIGNED,
                cite: "embit/psbt.py:257-264; manager.py:1034",
            }
        }

        // witness_utxo alone on P2PKH and on P2SH: the legacy shows and signs, with the
        // SegWit v0 sighash, because inp.witness_utxo is set (embit/psbtview.py:655-663).
        (Scenario::WitnessUtxoOnP2pkh, Ownership::Ours)
        | (Scenario::WitnessUtxoOnP2sh, Ownership::Ours) => LegacyOutcome::Signed {
            panel_values: &[10_000],
            panel_fee: 1_000,
            sig0_segwit_amount: 10_000,
            cite: "embit/psbtview.py:651-671; manager.py:895",
        },
        (Scenario::WitnessUtxoOnP2pkh, Ownership::ForeignWithOurs)
        | (Scenario::WitnessUtxoOnP2sh, Ownership::ForeignWithOurs) => LegacyOutcome::Signed {
            panel_values: &[10_000, 10_000],
            panel_fee: 1_000,
            sig0_segwit_amount: 10_000,
            cite: "embit/psbtview.py:651-671; manager.py:895",
        },
        (Scenario::WitnessUtxoOnP2pkh, Ownership::ForeignOnly)
        | (Scenario::WitnessUtxoOnP2sh, Ownership::ForeignOnly) => {
            LegacyOutcome::ShownThenRefused {
                panel_values: &[10_000],
                panel_fee: 1_000,
                error: NOTHING_SIGNED,
                cite: "embit/psbtview.py:651-671; manager.py:1034",
            }
        }

        // Both utxos on P2PKH: the legacy reads the 100,000 sat of non_witness_utxo and
        // signs with the SegWit v0 sighash, because inp.witness_utxo is set.
        (Scenario::BothUtxosOnP2pkhNonWitnessLarger, Ownership::Ours) => LegacyOutcome::Signed {
            panel_values: &[100_000],
            panel_fee: 91_000,
            sig0_segwit_amount: 100_000,
            cite: "embit/psbt.py:257-264; embit/psbtview.py:657",
        },
        (Scenario::BothUtxosOnP2pkhNonWitnessLarger, Ownership::ForeignWithOurs) => {
            LegacyOutcome::Signed {
                panel_values: &[10_000, 100_000],
                panel_fee: 91_000,
                sig0_segwit_amount: 10_000,
                cite: "embit/psbt.py:257-264; embit/psbtview.py:657",
            }
        }
        (Scenario::BothUtxosOnP2pkhNonWitnessLarger, Ownership::ForeignOnly) => {
            LegacyOutcome::ShownThenRefused {
                panel_values: &[100_000],
                panel_fee: 91_000,
                error: NOTHING_SIGNED,
                cite: "embit/psbt.py:257-264; manager.py:1034",
            }
        }

        // A non_witness_utxo that is not the transaction the input names: the legacy
        // checks it for every input in preprocess_psbt (manager.py:895), before its
        // confirmation (manager.py:322), and refuses.
        (
            Scenario::WrongNonWitnessUtxoOnlyP2pkh
            | Scenario::WrongNonWitnessUtxoOnlyP2wpkh
            | Scenario::WrongNonWitnessUtxoWithWitnessUtxo,
            _,
        ) => LegacyOutcome::RefusedBeforePanel {
            error: LEGACY_WRONG_PREVTX,
            cite: "embit/psbt.py:279-299; manager.py:311-315,895",
        },

        // witness_utxo alone: the legacy verifies what it can (manager.py:895,
        // ignore_missing=True) and shows the 10,000 sat of witness_utxo, as the port does.
        (Scenario::FeeLiedWitnessOnlyP2wpkh, Ownership::Ours) => LegacyOutcome::Signed {
            panel_values: &[10_000],
            panel_fee: 1_000,
            sig0_segwit_amount: 10_000,
            cite: "embit/psbt.py:297-299; manager.py:895",
        },
        (Scenario::FeeLiedWitnessOnlyP2wpkh, Ownership::ForeignWithOurs) => LegacyOutcome::Signed {
            panel_values: &[10_000, 10_000],
            panel_fee: 1_000,
            sig0_segwit_amount: 10_000,
            cite: "embit/psbt.py:297-299; manager.py:895",
        },
        (Scenario::FeeLiedWitnessOnlyP2wpkh, Ownership::ForeignOnly) => {
            LegacyOutcome::ShownThenRefused {
                panel_values: &[10_000],
                panel_fee: 1_000,
                error: NOTHING_SIGNED,
                cite: "embit/psbt.py:297-299; manager.py:1034",
            }
        }
    }
}

/// Category 1: both utxos, same script, `witness_utxo` 100,000 sat and `non_witness_utxo`
/// 10,000 sat (the transaction the input names, and its output on chain in this
/// construction).
///
/// DIVERGES (the six sighash types alike): the legacy reads the output of
/// `non_witness_utxo` (`embit/psbt.py:257-264`, `:315-318`; `manager.py:860`), shows
/// 10,000 sat and a fee of 1,000 sat, and signs 10,000 sat. The port reads `witness_utxo`
/// (`sign.rs:699-711`, `signing.rs:822-828`), shows 100,000 sat and a fee of 91,000
/// sat, and signs 100,000 sat. Which utxo is the one to read is left for the owner
/// (#277).
#[test]
fn diverges_both_utxos_witness_larger_port_reads_witness_where_legacy_reads_non_witness() {
    let keys = Keys::new();
    for (sh_name, sh) in SIGHASHES {
        let expected_sh_byte = sh.unwrap_or(EcdsaSighashType::All).to_u32() as u8;

        // Ours: port shows 100k / fee 91k (chain fee is 1k!) and signs 100k.
        let built = build_psbt(&keys, Scenario::BothUtxosWitnessLarger, Ownership::Ours, sh);
        assert_eq!(built.chain_fee, 1_000);
        let legacy = legacy_oracle(Scenario::BothUtxosWitnessLarger, Ownership::Ours);
        assert!(matches!(
            legacy,
            LegacyOutcome::Signed {
                panel_fee: 1_000,
                sig0_segwit_amount: 10_000,
                ..
            }
        ));

        let mut crypto = device_with_wallets();
        let review = crypto
            .review(&built.base64, "regtest")
            .expect("port shows panel");
        assert_panel_amounts_and_fee(&review, &[100_000], 91_000, &format!("1a ours {sh_name}"));
        let signed =
            psbt::decode_base64(&sign_held(&mut crypto, Sighash::Provided).expect("port signs"))
                .expect("psbt");
        assert_eq!(
            verify_commitment(&keys.secp, &signed, 0, &[10_000, 100_000]),
            Committed::SegwitV0 {
                amount: 100_000,
                sighash: expected_sh_byte
            },
            "1a ours {sh_name}: port commits to witness_utxo value (100k)"
        );

        // ForeignWithOurs: port shows [10k, 100k] / fee 91k (chain fee is 1k!) and signs input 0 (10k).
        let built = build_psbt(
            &keys,
            Scenario::BothUtxosWitnessLarger,
            Ownership::ForeignWithOurs,
            sh,
        );
        assert_eq!(built.chain_fee, 1_000);
        let mut crypto = device_with_wallets();
        let review = crypto
            .review(&built.base64, "regtest")
            .expect("port shows panel");
        assert_panel_amounts_and_fee(
            &review,
            &[10_000, 100_000],
            91_000,
            &format!("1a foreign {sh_name}"),
        );
        let signed = psbt::decode_base64(
            &sign_held(&mut crypto, Sighash::Provided).expect("port signs input 0"),
        )
        .expect("psbt");
        assert!(signed.inputs[1].partial_sigs.is_empty());
        assert_eq!(
            verify_commitment(&keys.secp, &signed, 0, &[10_000, 100_000]),
            Committed::SegwitV0 {
                amount: 10_000,
                sighash: expected_sh_byte
            },
            "1a foreign {sh_name}"
        );
    }

    // ForeignOnly: port shows 100k / fee 91k, then refuses at sign with NOTHING_SIGNED.
    let built = build_psbt(
        &keys,
        Scenario::BothUtxosWitnessLarger,
        Ownership::ForeignOnly,
        None,
    );
    let mut crypto = device_with_wallets();
    let review = crypto
        .review(&built.base64, "regtest")
        .expect("port shows panel");
    assert_panel_amounts_and_fee(&review, &[100_000], 91_000, "1a foreign_only");
    assert_eq!(
        sign_held(&mut crypto, Sighash::Provided).unwrap_err(),
        NOTHING_SIGNED
    );
}

/// Category 1 and 4: both utxos, same script, `non_witness_utxo` 100,000 sat (the
/// output on chain in this construction) and `witness_utxo` 10,000 sat.
///
/// DIVERGES (the six sighash types alike): the legacy reads `non_witness_utxo`, shows
/// 100,000 sat and a fee of 91,000 sat, and signs 100,000 sat. The port reads
/// `witness_utxo`, shows 10,000 sat and a fee of 1,000 sat, and signs 10,000 sat: the
/// fee on its panel is not the fee of the transaction on chain. Left for the owner
/// (#277).
#[test]
fn bad_both_utxos_non_witness_larger_port_hides_fee_where_legacy_shows_chain_fee() {
    let keys = Keys::new();
    for (sh_name, sh) in SIGHASHES {
        let expected_sh_byte = sh.unwrap_or(EcdsaSighashType::All).to_u32() as u8;

        // Ours: chain fee = 91,000 sat; legacy shows 91,000 sat; port shows 1,000 sat and signs 10k.
        let built = build_psbt(
            &keys,
            Scenario::BothUtxosNonWitnessLarger,
            Ownership::Ours,
            sh,
        );
        assert_eq!(built.chain_fee, 91_000);
        let legacy = legacy_oracle(Scenario::BothUtxosNonWitnessLarger, Ownership::Ours);
        assert!(matches!(
            legacy,
            LegacyOutcome::Signed {
                panel_fee: 91_000,
                sig0_segwit_amount: 100_000,
                ..
            }
        ));

        let mut crypto = device_with_wallets();
        let review = crypto
            .review(&built.base64, "regtest")
            .expect("port shows panel");
        assert_panel_amounts_and_fee(&review, &[10_000], 1_000, &format!("1b ours {sh_name}"));
        let signed =
            psbt::decode_base64(&sign_held(&mut crypto, Sighash::Provided).expect("port signs"))
                .expect("psbt");
        assert_eq!(
            verify_commitment(&keys.secp, &signed, 0, &[10_000, 100_000]),
            Committed::SegwitV0 {
                amount: 10_000,
                sighash: expected_sh_byte
            },
            "1b ours {sh_name}"
        );

        // ForeignWithOurs: chain fee = 91,000 sat; port shows 1,000 sat and produces a valid
        // on-chain signature for input 0!
        let built = build_psbt(
            &keys,
            Scenario::BothUtxosNonWitnessLarger,
            Ownership::ForeignWithOurs,
            sh,
        );
        assert_eq!(built.chain_fee, 91_000);
        let mut crypto = device_with_wallets();
        let review = crypto
            .review(&built.base64, "regtest")
            .expect("port shows panel");
        assert_panel_amounts_and_fee(
            &review,
            &[10_000, 10_000],
            1_000,
            &format!("1b foreign {sh_name}"),
        );
        let signed = psbt::decode_base64(
            &sign_held(&mut crypto, Sighash::Provided).expect("port signs input 0"),
        )
        .expect("psbt");
        assert!(signed.inputs[1].partial_sigs.is_empty());
        assert_eq!(
            verify_commitment(&keys.secp, &signed, 0, &[10_000, 100_000]),
            Committed::SegwitV0 {
                amount: 10_000,
                sighash: expected_sh_byte
            },
            "1b foreign {sh_name}"
        );
    }

    let built = build_psbt(
        &keys,
        Scenario::BothUtxosNonWitnessLarger,
        Ownership::ForeignOnly,
        None,
    );
    let mut crypto = device_with_wallets();
    let review = crypto
        .review(&built.base64, "regtest")
        .expect("port shows panel");
    assert_panel_amounts_and_fee(&review, &[10_000], 1_000, "1b foreign_only");
    assert_eq!(
        sign_held(&mut crypto, Sighash::Provided).unwrap_err(),
        NOTHING_SIGNED
    );
}

/// Category 1: both utxos, 10,000 sat each, and another `script_pubkey` in
/// `non_witness_utxo` (an output nobody of the device knows, and the output on chain in
/// this construction).
///
/// The port shows the panel of `witness_utxo` (`Default`, 10,000 sat, fee 1,000 sat) and
/// then refuses the signature: `checked` refuses two utxos with different scripts
/// (`psbt.rs:195-197`), and `sign` answers the line the legacy has for a PSBT it signed
/// nothing of (`sign.rs:283-300`). The legacy shows the same amounts under `Unknown
/// wallet` and signs, with the script of `non_witness_utxo` (`embit/psbtview.py:651-671`).
/// With an input of the device and one of another wallet the port signs the input of the
/// device and leaves the other. Left for the owner (#277).
#[test]
fn bad_both_utxos_different_script_panel_shows_then_signer_refuses_ours() {
    let keys = Keys::new();
    for (sh_name, sh) in SIGHASHES {
        let expected_sh_byte = sh.unwrap_or(EcdsaSighashType::All).to_u32() as u8;

        // Ours: panel shows Default / 10k / fee 1k, then sign() refuses!
        let built = build_psbt(
            &keys,
            Scenario::BothUtxosDifferentScript,
            Ownership::Ours,
            sh,
        );
        let legacy = legacy_oracle(Scenario::BothUtxosDifferentScript, Ownership::Ours);
        assert!(matches!(legacy, LegacyOutcome::Signed { .. }));
        let mut crypto = device_with_wallets();
        let review = crypto
            .review(&built.base64, "regtest")
            .expect("port shows panel");
        assert_panel_amounts_and_fee(&review, &[10_000], 1_000, &format!("1c ours {sh_name}"));
        assert_eq!(
            sign_held(&mut crypto, Sighash::Provided).unwrap_err(),
            NOTHING_SIGNED,
            "1c ours {sh_name}: the panel showed the input, the signature refused it"
        );

        // ForeignWithOurs: panel shows [10k, 10k] / fee 1k and signs input 0!
        let built = build_psbt(
            &keys,
            Scenario::BothUtxosDifferentScript,
            Ownership::ForeignWithOurs,
            sh,
        );
        let mut crypto = device_with_wallets();
        let review = crypto
            .review(&built.base64, "regtest")
            .expect("port shows panel");
        assert_panel_amounts_and_fee(
            &review,
            &[10_000, 10_000],
            1_000,
            &format!("1c foreign {sh_name}"),
        );
        let signed = psbt::decode_base64(
            &sign_held(&mut crypto, Sighash::Provided).expect("port signs input 0"),
        )
        .expect("psbt");
        assert!(signed.inputs[1].partial_sigs.is_empty());
        assert_eq!(
            verify_commitment(&keys.secp, &signed, 0, &[10_000]),
            Committed::SegwitV0 {
                amount: 10_000,
                sighash: expected_sh_byte
            },
            "1c foreign {sh_name}"
        );
    }

    let built = build_psbt(
        &keys,
        Scenario::BothUtxosDifferentScript,
        Ownership::ForeignOnly,
        None,
    );
    let mut crypto = device_with_wallets();
    let review = crypto
        .review(&built.base64, "regtest")
        .expect("port shows panel");
    assert_panel_amounts_and_fee(&review, &[10_000], 1_000, "1c foreign_only");
    assert_eq!(
        sign_held(&mut crypto, Sighash::Provided).unwrap_err(),
        NOTHING_SIGNED
    );
}

/// Category 2 and 4: `witness_utxo` alone on P2PKH and on P2SH (100,000 sat on chain in
/// this construction), and both utxos on P2PKH.
///
/// The port shows the panel (10,000 sat, fee 1,000 sat) and then refuses the signature of
/// the input of the device: `checked` refuses a `witness_utxo` on an input that is not
/// P2WPKH or P2WSH (`psbt.rs:224-226`). The legacy shows the same amounts and signs, with
/// the SegWit v0 sighash (`embit/psbtview.py:651-671`). With an input of the device and
/// one of another wallet the port signs the input of the device. Left for the owner
/// (#277).
#[test]
fn bad_witness_utxo_on_non_witness_input_panel_shows_then_signer_refuses_ours_and_signs_foreign() {
    let keys = Keys::new();
    for scenario in [
        Scenario::WitnessUtxoOnP2pkh,
        Scenario::WitnessUtxoOnP2sh,
        Scenario::BothUtxosOnP2pkhNonWitnessLarger,
    ] {
        for (sh_name, sh) in SIGHASHES {
            let expected_sh_byte = sh.unwrap_or(EcdsaSighashType::All).to_u32() as u8;

            // Ours: panel shows 10k / fee 1k (chain fee 91k), then sign() refuses!
            let built = build_psbt(&keys, scenario, Ownership::Ours, sh);
            assert_eq!(built.chain_fee, 91_000);
            let legacy = legacy_oracle(scenario, Ownership::Ours);
            assert!(matches!(legacy, LegacyOutcome::Signed { .. }));

            let mut crypto = device_with_wallets();
            let review = crypto
                .review(&built.base64, "regtest")
                .expect("port shows panel");
            assert_panel_amounts_and_fee(
                &review,
                &[10_000],
                1_000,
                &format!("{scenario:?} ours {sh_name}"),
            );
            assert_eq!(
                sign_held(&mut crypto, Sighash::Provided).unwrap_err(),
                NOTHING_SIGNED,
                "{scenario:?} ours {sh_name}: the panel showed the input, the signature refused it"
            );

            // ForeignWithOurs: panel shows [10k, 10k] / fee 1k (chain fee 91k!) and signs input 0!
            let built = build_psbt(&keys, scenario, Ownership::ForeignWithOurs, sh);
            assert_eq!(built.chain_fee, 91_000);
            let mut crypto = device_with_wallets();
            let review = crypto
                .review(&built.base64, "regtest")
                .expect("port shows panel");
            assert_panel_amounts_and_fee(
                &review,
                &[10_000, 10_000],
                1_000,
                &format!("{scenario:?} foreign {sh_name}"),
            );
            let signed = psbt::decode_base64(
                &sign_held(&mut crypto, Sighash::Provided).expect("port signs input 0"),
            )
            .expect("psbt");
            assert!(signed.inputs[1].partial_sigs.is_empty());
            assert_eq!(
                verify_commitment(&keys.secp, &signed, 0, &[10_000, 100_000]),
                Committed::SegwitV0 {
                    amount: 10_000,
                    sighash: expected_sh_byte
                },
                "{scenario:?} foreign {sh_name}"
            );
        }

        let built = build_psbt(&keys, scenario, Ownership::ForeignOnly, None);
        let mut crypto = device_with_wallets();
        let review = crypto
            .review(&built.base64, "regtest")
            .expect("port shows panel");
        assert_panel_amounts_and_fee(
            &review,
            &[10_000],
            1_000,
            &format!("{scenario:?} foreign_only"),
        );
        assert_eq!(
            sign_held(&mut crypto, Sighash::Provided).unwrap_err(),
            NOTHING_SIGNED
        );
    }
}

/// Category 3: `non_witness_utxo` alone is another transaction than the one the input
/// names, at the same `vout` (P2PKH and P2WPKH).
///
/// Both refuse before the panel, with another line: the legacy
/// `Invalid PSBT:\n\nPrevious txid doesn't match non_witness_utxo txid`
/// (`embit/psbt.py:296`, `manager.py:311-315`); the port `utxo-mismatch: input i: ...`
/// (`signing.rs:295-308`, `sign.rs:206-212`), whoever's input it is.
/// When every input is already final the port does not get there: the review answers the
/// PSBT as it came before any wallet reads it (`sign.rs:182-193`), after its amounts were
/// taken from that other transaction. The legacy refuses that one too.
#[test]
fn bad_wrong_non_witness_utxo_only_refuses_with_wrong_line_and_misses_finalized() {
    let keys = Keys::new();
    for scenario in [
        Scenario::WrongNonWitnessUtxoOnlyP2pkh,
        Scenario::WrongNonWitnessUtxoOnlyP2wpkh,
    ] {
        for (sh_name, sh) in SIGHASHES {
            for (ownership, bad_index) in [
                (Ownership::Ours, 0usize),
                (Ownership::ForeignWithOurs, 1usize),
            ] {
                let built = build_psbt(&keys, scenario, ownership, sh);
                let legacy = legacy_oracle(scenario, ownership);
                assert_eq!(
                    legacy,
                    LegacyOutcome::RefusedBeforePanel {
                        error: LEGACY_WRONG_PREVTX,
                        cite: "embit/psbt.py:279-299; manager.py:311-315,895",
                    }
                );

                let mut crypto = device_with_wallets();
                let err = crypto
                    .review(&built.base64, "regtest")
                    .expect_err("refused by the policy of the wallet");
                assert_eq!(
                    err,
                    format!(
                        "error: utxo-mismatch: input {bad_index}: names a transaction that is not the one its output is spent from"
                    ),
                    "{scenario:?} {ownership:?} {sh_name}"
                );
            }
        }

        // ForeignOnly: also refused with utxo-mismatch instead of legacy's line.
        let built = build_psbt(&keys, scenario, Ownership::ForeignOnly, None);
        let mut crypto = device_with_wallets();
        let err = crypto
            .review(&built.base64, "regtest")
            .expect_err("refused");
        assert_eq!(
            err,
            "error: utxo-mismatch: input 0: names a transaction that is not the one its output is spent from"
        );
    }

    // The same PSBT with its input already final: the legacy refuses it before the panel
    // as well (run on the simulator, docs/research/experiments/2026-12-12-psbt-reading/);
    // the port answers the review before any wallet reads it.
    let mut built = build_psbt(
        &keys,
        Scenario::WrongNonWitnessUtxoOnlyP2wpkh,
        Ownership::Ours,
        None,
    );
    built.psbt.inputs[0].final_script_witness = Some(Witness::from_slice(&[&[0x01][..]]));
    let b64 = psbt::encode_base64(&built.psbt);
    let mut crypto = device_with_wallets();
    let review = crypto
        .review(&b64, "regtest")
        .expect("the review is answered before any wallet reads the PSBT");
    assert_panel_amounts_and_fee(&review, &[10_000], 1_000, "3b finalized");
}

/// Category 3: `witness_utxo` (10,000 sat) and a `non_witness_utxo` that is another
/// transaction than the one the input names, at the same `vout`.
///
/// The legacy refuses before the panel (`embit/psbt.py:296`, `manager.py:311-315`).
/// The port reads `witness_utxo` in both of its readers (`sign.rs:699-711`,
/// `signing.rs:822-828`) and shows the panel (10,000 sat, fee 1,000 sat). Then the input
/// of the device is refused at the signature (`checked`, `psbt.rs:178-186`), with the
/// line the legacy has for a PSBT it signed nothing of; and with an input of the device
/// and one of another wallet the input of the device is signed. Left for the owner
/// (#277).
#[test]
fn bad_wrong_non_witness_utxo_with_witness_utxo_panel_shows_then_signer_refuses_ours_and_signs_foreign(
) {
    let keys = Keys::new();
    for (sh_name, sh) in SIGHASHES {
        let expected_sh_byte = sh.unwrap_or(EcdsaSighashType::All).to_u32() as u8;

        // Ours: panel shows 10k / fee 1k, then sign() refuses!
        let built = build_psbt(
            &keys,
            Scenario::WrongNonWitnessUtxoWithWitnessUtxo,
            Ownership::Ours,
            sh,
        );
        assert_eq!(
            legacy_oracle(
                Scenario::WrongNonWitnessUtxoWithWitnessUtxo,
                Ownership::Ours
            ),
            LegacyOutcome::RefusedBeforePanel {
                error: LEGACY_WRONG_PREVTX,
                cite: "embit/psbt.py:279-299; manager.py:311-315,895",
            }
        );
        let mut crypto = device_with_wallets();
        let review = crypto
            .review(&built.base64, "regtest")
            .expect("the panel is made before any wallet reads the PSBT");
        assert_panel_amounts_and_fee(&review, &[10_000], 1_000, &format!("3c ours {sh_name}"));
        assert_eq!(
            sign_held(&mut crypto, Sighash::Provided).unwrap_err(),
            NOTHING_SIGNED,
            "3c ours {sh_name}: the panel showed the input, the signature refused it"
        );

        // ForeignWithOurs: panel shows [10k, 10k] / fee 1k, then sign() signs input 0!
        let built = build_psbt(
            &keys,
            Scenario::WrongNonWitnessUtxoWithWitnessUtxo,
            Ownership::ForeignWithOurs,
            sh,
        );
        let mut crypto = device_with_wallets();
        let review = crypto
            .review(&built.base64, "regtest")
            .expect("the panel is made before any wallet reads the PSBT");
        assert_panel_amounts_and_fee(
            &review,
            &[10_000, 10_000],
            1_000,
            &format!("3c foreign {sh_name}"),
        );
        let signed = psbt::decode_base64(
            &sign_held(&mut crypto, Sighash::Provided).expect("input 0 is signed"),
        )
        .expect("psbt");
        assert!(signed.inputs[1].partial_sigs.is_empty());
        assert_eq!(
            verify_commitment(&keys.secp, &signed, 0, &[10_000, 100_000]),
            Committed::SegwitV0 {
                amount: 10_000,
                sighash: expected_sh_byte
            },
            "3c foreign {sh_name}"
        );
    }

    let built = build_psbt(
        &keys,
        Scenario::WrongNonWitnessUtxoWithWitnessUtxo,
        Ownership::ForeignOnly,
        None,
    );
    let mut crypto = device_with_wallets();
    let review = crypto
        .review(&built.base64, "regtest")
        .expect("the panel is made before any wallet reads the PSBT");
    assert_panel_amounts_and_fee(&review, &[10_000], 1_000, "3c foreign_only");
    assert_eq!(
        sign_held(&mut crypto, Sighash::Provided).unwrap_err(),
        NOTHING_SIGNED
    );
}

/// Category 4: P2WPKH, `witness_utxo` alone, 10,000 sat, where the output on chain pays
/// 100,000 sat in this construction.
///
/// Legacy and port agree (the six sighash types alike): both show 10,000 sat and a fee
/// of 1,000 sat and sign 10,000 sat (`manager.py:895`: `inp.verify(ignore_missing=True)`).
/// Nothing in a PSBT carries the value of a SegWit input but `witness_utxo`. Left for the
/// owner (#277): nothing to refuse is written here.
#[test]
fn bad_fee_lied_witness_only_p2wpkh_both_legacy_and_port_show_wrong_fee_and_sign() {
    let keys = Keys::new();
    for (sh_name, sh) in SIGHASHES {
        let expected_sh_byte = sh.unwrap_or(EcdsaSighashType::All).to_u32() as u8;

        // Ours
        let built = build_psbt(
            &keys,
            Scenario::FeeLiedWitnessOnlyP2wpkh,
            Ownership::Ours,
            sh,
        );
        assert_eq!(built.chain_fee, 91_000);
        let legacy = legacy_oracle(Scenario::FeeLiedWitnessOnlyP2wpkh, Ownership::Ours);
        assert!(matches!(
            legacy,
            LegacyOutcome::Signed {
                panel_fee: 1_000,
                sig0_segwit_amount: 10_000,
                ..
            }
        ));
        let mut crypto = device_with_wallets();
        let review = crypto
            .review(&built.base64, "regtest")
            .expect("shows panel");
        assert_panel_amounts_and_fee(&review, &[10_000], 1_000, &format!("4a ours {sh_name}"));
        let signed =
            psbt::decode_base64(&sign_held(&mut crypto, Sighash::Provided).expect("signs"))
                .expect("psbt");
        assert_eq!(
            verify_commitment(&keys.secp, &signed, 0, &[10_000, 100_000]),
            Committed::SegwitV0 {
                amount: 10_000,
                sighash: expected_sh_byte
            },
            "4a ours {sh_name}"
        );

        // ForeignWithOurs: signed input 0 is valid on chain while panel hid 90,000 sat of fee!
        let built = build_psbt(
            &keys,
            Scenario::FeeLiedWitnessOnlyP2wpkh,
            Ownership::ForeignWithOurs,
            sh,
        );
        assert_eq!(built.chain_fee, 91_000);
        let mut crypto = device_with_wallets();
        let review = crypto
            .review(&built.base64, "regtest")
            .expect("shows panel");
        assert_panel_amounts_and_fee(
            &review,
            &[10_000, 10_000],
            1_000,
            &format!("4a foreign {sh_name}"),
        );
        let signed =
            psbt::decode_base64(&sign_held(&mut crypto, Sighash::Provided).expect("signs input 0"))
                .expect("psbt");
        assert!(signed.inputs[1].partial_sigs.is_empty());
        assert_eq!(
            verify_commitment(&keys.secp, &signed, 0, &[10_000, 100_000]),
            Committed::SegwitV0 {
                amount: 10_000,
                sighash: expected_sh_byte
            },
            "4a foreign {sh_name}"
        );
    }

    let built = build_psbt(
        &keys,
        Scenario::FeeLiedWitnessOnlyP2wpkh,
        Ownership::ForeignOnly,
        None,
    );
    let mut crypto = device_with_wallets();
    let review = crypto
        .review(&built.base64, "regtest")
        .expect("shows panel");
    assert_panel_amounts_and_fee(&review, &[10_000], 1_000, "4a foreign_only");
    assert_eq!(
        sign_held(&mut crypto, Sighash::Provided).unwrap_err(),
        NOTHING_SIGNED
    );
}

/// Category 4: `non_witness_utxo` 100,000 sat (the output on chain in this construction)
/// and `witness_utxo` 5,000 sat, for an output of 9,000 sat (19,000 sat with the input of
/// the device).
///
/// DIVERGES (the six sighash types alike): the legacy reads `non_witness_utxo`, shows
/// 100,000 sat and a fee of 91,000 sat, and signs. The port reads `witness_utxo` and
/// refuses before the panel: `Invalid PSBT:\n\nit pays more than it spends`
/// (`sign.rs:336-339`). Left for the owner (#277).
#[test]
fn diverges_fee_negative_on_witness_positive_on_non_witness_port_refuses_where_legacy_signs() {
    let keys = Keys::new();
    for (sh_name, sh) in SIGHASHES {
        for ownership in [Ownership::Ours, Ownership::ForeignWithOurs] {
            let built = build_psbt(
                &keys,
                Scenario::FeeNegativeWitnessPositiveChain,
                ownership,
                sh,
            );
            assert_eq!(built.chain_fee, 91_000);
            let legacy = legacy_oracle(Scenario::FeeNegativeWitnessPositiveChain, ownership);
            assert!(matches!(
                legacy,
                LegacyOutcome::Signed {
                    panel_fee: 91_000,
                    ..
                }
            ));

            let mut crypto = device_with_wallets();
            let err = crypto
                .review(&built.base64, "regtest")
                .expect_err("port refuses negative fee computed from witness_utxo");
            assert_eq!(err, PORT_NEGATIVE_FEE, "4b {ownership:?} {sh_name}");
        }
    }

    let built = build_psbt(
        &keys,
        Scenario::FeeNegativeWitnessPositiveChain,
        Ownership::ForeignOnly,
        None,
    );
    let mut crypto = device_with_wallets();
    assert_eq!(
        crypto.review(&built.base64, "regtest").unwrap_err(),
        PORT_NEGATIVE_FEE
    );
}

/// What the simulator of the legacy answered, one line per PSBT: the scenario, whose
/// input it is, the sighash type, whether its confirmation was shown, the values it
/// showed, the fee, `signed`, `shown-then-refused` or `refused-before-panel`, the line
/// it refused with (`\n` written as two characters), and the PSBT itself. Written by
/// `legacy_probe.py` next to this file in
/// `docs/research/experiments/2026-12-12-psbt-reading/`.
const LEGACY_ROWS: &str =
    include_str!("../../../docs/research/experiments/2026-12-12-psbt-reading/legacy_rows.tsv");

fn scenario_of(name: &str) -> Scenario {
    match name {
        "both_utxos_witness_larger" => Scenario::BothUtxosWitnessLarger,
        "both_utxos_non_witness_larger" => Scenario::BothUtxosNonWitnessLarger,
        "both_utxos_different_script" => Scenario::BothUtxosDifferentScript,
        "witness_utxo_on_p2pkh" => Scenario::WitnessUtxoOnP2pkh,
        "witness_utxo_on_p2sh" => Scenario::WitnessUtxoOnP2sh,
        "both_utxos_on_p2pkh_non_witness_larger" => Scenario::BothUtxosOnP2pkhNonWitnessLarger,
        "wrong_non_witness_utxo_only_p2pkh" => Scenario::WrongNonWitnessUtxoOnlyP2pkh,
        "wrong_non_witness_utxo_only_p2wpkh" => Scenario::WrongNonWitnessUtxoOnlyP2wpkh,
        "wrong_non_witness_utxo_with_witness_utxo" => Scenario::WrongNonWitnessUtxoWithWitnessUtxo,
        "fee_lied_witness_only_p2wpkh" => Scenario::FeeLiedWitnessOnlyP2wpkh,
        "fee_negative_witness_positive_chain" => Scenario::FeeNegativeWitnessPositiveChain,
        _ => panic!("unknown scenario {name}"),
    }
}

fn ownership_of(name: &str) -> Ownership {
    match name {
        "ours" => Ownership::Ours,
        "foreign_with_ours" => Ownership::ForeignWithOurs,
        "foreign_only" => Ownership::ForeignOnly,
        _ => panic!("unknown ownership {name}"),
    }
}

/// What differs first between two PSBTs, in words.
fn first_difference(ours: &Psbt, theirs: &Psbt) -> String {
    let (a, b) = (&ours.unsigned_tx, &theirs.unsigned_tx);
    if a.version != b.version {
        return format!("the version {:?} against {:?}", a.version, b.version);
    }
    if a.lock_time != b.lock_time {
        return "the locktime".into();
    }
    for (i, (x, y)) in a.input.iter().zip(&b.input).enumerate() {
        if x.previous_output != y.previous_output {
            return format!(
                "the outpoint of input {i}: {x} against {y}",
                x = x.previous_output,
                y = y.previous_output
            );
        }
        if x.sequence != y.sequence {
            return format!("the sequence of input {i}");
        }
        if x.script_sig != y.script_sig {
            return format!("the script_sig of input {i}");
        }
    }
    if a.input.len() != b.input.len() {
        return "the count of the inputs".into();
    }
    for (i, (x, y)) in a.output.iter().zip(&b.output).enumerate() {
        if x.value != y.value {
            return format!("the value of output {i}");
        }
        if x.script_pubkey != y.script_pubkey {
            return format!("the script of output {i}");
        }
    }
    if a.output.len() != b.output.len() {
        return "the count of the outputs".into();
    }
    for (i, (x, y)) in ours.inputs.iter().zip(&theirs.inputs).enumerate() {
        if x.non_witness_utxo != y.non_witness_utxo {
            return format!("non_witness_utxo of input {i}");
        }
        if x.witness_utxo != y.witness_utxo {
            return format!("witness_utxo of input {i}");
        }
        if x.redeem_script != y.redeem_script {
            return format!("redeem_script of input {i}");
        }
        if x.sighash_type != y.sighash_type {
            return format!("sighash_type of input {i}");
        }
        if x.bip32_derivation != y.bip32_derivation {
            return format!("bip32_derivation of input {i}");
        }
    }
    for (i, (x, y)) in ours.outputs.iter().zip(&theirs.outputs).enumerate() {
        if x != y {
            return format!("the map of output {i}");
        }
    }
    "something else".into()
}

/// The cross-check of the table: every PSBT this file builds is a PSBT the legacy was
/// given, and what the legacy answered is what `legacy_oracle` says it answered.
#[test]
fn the_psbt_of_every_row_is_the_one_the_legacy_ran_and_the_oracle_is_what_it_answered() {
    let keys = Keys::new();
    let mut rows = 0;
    let mut another = Vec::new();
    for line in LEGACY_ROWS.lines().filter(|line| !line.is_empty()) {
        let mut cells = line.split('\t');
        let scenario = scenario_of(cells.next().expect("scenario"));
        let ownership = ownership_of(cells.next().expect("ownership"));
        let sighash_name = cells.next().expect("sighash");
        let shown = cells.next().expect("shown") == "shown";
        let values = cells.next().expect("values");
        let fee = cells.next().expect("fee");
        let outcome = cells.next().expect("outcome");
        let error = cells.next().expect("error");
        let base64 = cells.next().expect("psbt");
        assert!(cells.next().is_none(), "{line:.80}");
        let (_, sighash) = SIGHASHES
            .iter()
            .find(|(name, _)| *name == sighash_name)
            .expect("a sighash type of the table");
        // the PSBT of the table is the PSBT the legacy was given
        let built = build_psbt(&keys, scenario, ownership, *sighash);
        let theirs = psbt::decode_base64(base64).expect("the PSBT of the legacy decodes");
        let row = format!("{scenario:?} {ownership:?} {sighash_name}");
        if built.psbt != theirs {
            another.push(format!("{row}: {}", first_difference(&built.psbt, &theirs)));
        }
        // what the legacy answered is what the oracle says
        let panel_values: Vec<u64> = values
            .split(',')
            .filter(|value| !value.is_empty())
            .map(|value| value.parse().expect("a value"))
            .collect();
        let panel_fee = || -> u64 { fee.parse().expect("a fee") };
        let error = error.replace("\\n", "\n");
        let legacy = legacy_oracle(scenario, ownership);
        match (&legacy, outcome) {
            (
                LegacyOutcome::Signed {
                    panel_values: said,
                    panel_fee: said_fee,
                    ..
                },
                "signed",
            ) => {
                assert!(shown, "{row}");
                assert_eq!(*said, panel_values.as_slice(), "{row}");
                assert_eq!(*said_fee, panel_fee(), "{row}");
            }
            (
                LegacyOutcome::ShownThenRefused {
                    panel_values: said,
                    panel_fee: said_fee,
                    error: said_error,
                    ..
                },
                "shown-then-refused",
            ) => {
                assert!(shown, "{row}");
                assert_eq!(*said, panel_values.as_slice(), "{row}");
                assert_eq!(*said_fee, panel_fee(), "{row}");
                assert_eq!(said_error.trim_start_matches("error: "), error, "{row}");
            }
            (
                LegacyOutcome::RefusedBeforePanel {
                    error: said_error, ..
                },
                "refused-before-panel",
            ) => {
                assert!(!shown, "{row}");
                assert_eq!(said_error.trim_start_matches("error: "), error, "{row}");
            }
            _ => panic!("{row}: the oracle says {legacy:?}, the legacy answered {outcome}"),
        }
        rows += 1;
    }
    assert_eq!(rows, 143);
    assert!(
        another.is_empty(),
        "{} of the PSBTs of the table are not the PSBTs the legacy was given:\n{}",
        another.len(),
        another.join("\n")
    );
}
