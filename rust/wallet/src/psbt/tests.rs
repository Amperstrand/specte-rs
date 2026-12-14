use super::*;
use bitcoin::absolute::LockTime;
use bitcoin::transaction::Version;
use bitcoin::{Amount, OutPoint, PubkeyHash, Sequence, TxIn, TxOut, Txid};

/// A PSBT with one P2PKH input funded by a made-up transaction (no coin exists).
fn one_p2pkh_input(secret: &SecretKey, number: Option<u32>) -> Psbt {
    let key = PublicKey::new(secret.public_key(&Secp256k1::signing_only()));
    let spent = ScriptBuf::new_p2pkh(&PubkeyHash::hash(&key.inner.serialize()));
    let input = |txid, vout| TxIn {
        previous_output: OutPoint { txid, vout },
        script_sig: ScriptBuf::new(),
        sequence: Sequence::ENABLE_RBF_NO_LOCKTIME,
        witness: Witness::default(),
    };
    let output = |value| TxOut {
        value: Amount::from_sat(value),
        script_pubkey: spent.clone(),
    };
    let funding = Transaction {
        version: Version::TWO,
        lock_time: LockTime::ZERO,
        input: vec![input(Txid::all_zeros(), 0)],
        output: vec![output(10_000_000)],
    };
    let spend = Transaction {
        version: Version::TWO,
        lock_time: LockTime::ZERO,
        input: vec![input(funding.compute_txid(), 0)],
        output: vec![output(9_000_000)],
    };
    let mut psbt = Psbt::from_unsigned_tx(spend).expect("one input, one output");
    psbt.inputs[0].non_witness_utxo = Some(funding);
    psbt.inputs[0].sighash_type =
        number.map(|number| PsbtSighashType::from(sighash_type(number).expect("standard type")));
    psbt
}

/// The smallest case of ledger 1: one P2PKH input, signed, then finalized, for the
/// six sighash types and for no type given (`SIGHASH_ALL`). The scriptSig is the
/// signature with its sighash byte, then the key the script names.
#[test]
fn finalizes_one_p2pkh_input() {
    let secret = SecretKey::from_slice(&[0x07; 32]).expect("a key");
    let signer = Signer::from_secret(&secret).expect("signer");
    let key = PublicKey::new(secret.public_key(&Secp256k1::signing_only()));
    for number in [1, 2, 3, 0x81, 0x82, 0x83, 0] {
        let mut psbt = one_p2pkh_input(&secret, (number != 0).then_some(number));
        let signed = signer.sign(&mut psbt, None).expect("signed");
        assert_eq!(signed.len(), 1, "sighash type {number}");
        let finalized = finalize(&psbt).expect("finalized");
        let input = &finalized.inputs[0];
        let mut expected = vec![signed[0].signature.len() as u8];
        expected.extend_from_slice(&signed[0].signature);
        expected.extend_from_slice(&[0x21]);
        expected.extend_from_slice(&key.inner.serialize());
        assert_eq!(
            input
                .final_script_sig
                .as_ref()
                .expect("scriptSig")
                .as_bytes(),
            expected.as_slice(),
            "sighash type {number}"
        );
        assert!(input.final_script_witness.is_none());
        assert_eq!(input.non_witness_utxo, psbt.inputs[0].non_witness_utxo);
        assert!(input.partial_sigs.is_empty());
        let transaction = extract(&finalized).expect("transaction");
        assert_eq!(
            transaction.input[0].script_sig.as_bytes(),
            expected.as_slice()
        );
    }
}

/// The key of a signer is wiped when the signer is dropped, whichever way it goes
/// out of scope; a copy taken before it still signs.
#[test]
fn a_dropped_signer_leaves_no_secret_behind() {
    let root = HdKey::from_seed(&[0x07; 64]).expect("root");
    let signer = Signer::new(&root).expect("signer");
    let before = signer.secret.secret_bytes();
    let mut slot = core::mem::MaybeUninit::<Signer>::uninit();
    let at = slot.as_mut_ptr();
    // SAFETY: `at` is valid for one `Signer`, written here and dropped in place.
    let copy = unsafe {
        at.write(signer);
        let copy = core::ptr::read(at);
        core::ptr::drop_in_place(at);
        let after = core::ptr::read_volatile(&(*at).secret).secret_bytes();
        assert_ne!(after, before, "the secret was not wiped");
        copy
    };
    let mut psbt = one_p2pkh_input(&root.secret_key().expect("the key of the root"), None);
    assert_eq!(copy.sign(&mut psbt, None).expect("signed").len(), 1);
}

fn key_source(
    fingerprint: [u8; 4],
    path: &[u32],
) -> (bitcoin::bip32::Fingerprint, bitcoin::bip32::DerivationPath) {
    (
        bitcoin::bip32::Fingerprint::from(fingerprint),
        path.iter().map(|&step| ChildNumber::from(step)).collect(),
    )
}

fn funded_psbt(spent: ScriptBuf, value: u64, with_witness_utxo: bool) -> Psbt {
    let tx_in = |txid, vout| TxIn {
        previous_output: OutPoint { txid, vout },
        script_sig: ScriptBuf::new(),
        sequence: Sequence::ENABLE_RBF_NO_LOCKTIME,
        witness: Witness::default(),
    };
    let tx_out = |sat, script| TxOut {
        value: Amount::from_sat(sat),
        script_pubkey: script,
    };
    let funding = Transaction {
        version: Version::TWO,
        lock_time: LockTime::ZERO,
        input: vec![tx_in(Txid::all_zeros(), 0)],
        output: vec![tx_out(value, spent.clone())],
    };
    let spend = Transaction {
        version: Version::TWO,
        lock_time: LockTime::ZERO,
        input: vec![tx_in(funding.compute_txid(), 0)],
        output: vec![tx_out(value - 1_000, spent.clone())],
    };
    let mut psbt = Psbt::from_unsigned_tx(spend).expect("psbt");
    psbt.inputs[0].non_witness_utxo = Some(funding);
    if with_witness_utxo {
        psbt.inputs[0].witness_utxo = Some(tx_out(value, spent));
    }
    psbt
}

/// The PSBT without its input and output maps: its global map.
fn the_global_map(psbt: &Psbt) -> Psbt {
    let mut global = psbt.clone();
    global.inputs.clear();
    global.outputs.clear();
    global
}

/// The transaction a PSBT finalizes to, in the wire format.
fn final_bytes(psbt: &Psbt) -> Vec<u8> {
    transaction_bytes(&extract(&finalize(psbt).expect("final")).expect("tx"))
}

/// The form of the transaction of the proof: a Segwit input whose request holds a
/// non-witness UTXO, a witness UTXO, a derivation, a proprietary and an unknown key, in
/// a PSBT with an xpub, an unknown key of the global map and an output map. The answer
/// holds the witness UTXO, the signature and the sighash type, the global map that came
/// and no output map, and it finalizes to the transaction the request does.
#[test]
fn strip_for_response_segwit_keeps_the_witness_utxo_and_the_signature() {
    let root = HdKey::from_seed(&[0x11; 64]).expect("root");
    let signer = Signer::new(&root).expect("signer");
    let fp = root.my_fingerprint().expect("fp");
    let path = [84 + HARDENED, 1 + HARDENED, HARDENED, 0, 0];
    let child = root.derive(&path).expect("child");
    let pubkey = child.public_key().expect("pubkey");
    let spent = network::p2wpkh(&pubkey);

    let mut psbt = funded_psbt(spent.clone(), 100_000, true);
    let xpub = bitcoin::bip32::Xpub::from_str(
        &root
            .to_public()
            .expect("xpub")
            .to_base58(None)
            .expect("b58"),
    )
    .expect("decode xpub");
    psbt.xpub.insert(xpub, key_source(fp, &[]));
    psbt.unknown.insert(
        bitcoin::psbt::raw::Key {
            type_value: 0x07,
            key: b"g".to_vec(),
        },
        b"global".to_vec(),
    );
    psbt.inputs[0].sighash_type = Some(PsbtSighashType::from(SIGHASH_ALL));
    psbt.inputs[0]
        .bip32_derivation
        .insert(pubkey.inner, key_source(fp, &path));
    psbt.inputs[0].proprietary.insert(
        bitcoin::psbt::raw::ProprietaryKey {
            prefix: b"test".to_vec(),
            subtype: 1,
            key: b"k".to_vec(),
        },
        b"v".to_vec(),
    );
    psbt.inputs[0].unknown.insert(
        bitcoin::psbt::raw::Key {
            type_value: 0xfe,
            key: b"u".to_vec(),
        },
        b"val".to_vec(),
    );
    psbt.outputs[0]
        .bip32_derivation
        .insert(pubkey.inner, key_source(fp, &path));
    psbt.outputs[0].redeem_script = Some(spent.clone());
    psbt.outputs[0].witness_script = Some(spent.clone());
    psbt.outputs[0].unknown.insert(
        bitcoin::psbt::raw::Key {
            type_value: 0xfe,
            key: b"o".to_vec(),
        },
        b"out".to_vec(),
    );

    assert_eq!(signer.sign(&mut psbt, None).expect("signed").len(), 1);
    let signed = psbt.clone();

    strip_for_response(&mut psbt);

    assert_eq!(the_global_map(&psbt), the_global_map(&signed));
    assert_eq!(psbt.outputs[0], Output::default());
    assert_eq!(
        psbt.inputs[0],
        Input {
            witness_utxo: Some(TxOut {
                value: Amount::from_sat(100_000),
                script_pubkey: spent,
            }),
            partial_sigs: signed.inputs[0].partial_sigs.clone(),
            sighash_type: Some(PsbtSighashType::from(SIGHASH_ALL)),
            ..Input::default()
        }
    );
    let roundtripped = decode(&encode(&psbt)).expect("decode");
    assert_eq!(final_bytes(&roundtripped), final_bytes(&signed));
}

/// A legacy input is answered with its signature alone: the legacy's view keeps no
/// non-witness UTXO either. The answer is not final on its own; the host adds the
/// signature to its own PSBT, as the legacy's client does (`hwidevice.py`, `sign_tx`),
/// and that PSBT finalizes to the transaction the signed request does.
#[test]
fn strip_for_response_legacy_p2pkh_answers_the_signature_alone() {
    let root = HdKey::from_seed(&[0x22; 64]).expect("root");
    let signer = Signer::new(&root).expect("signer");
    let fp = root.my_fingerprint().expect("fp");
    let path = [44 + HARDENED, 1 + HARDENED, HARDENED, 0, 0];
    let pubkey = root
        .derive(&path)
        .expect("child")
        .public_key()
        .expect("pubkey");
    let spent = ScriptBuf::new_p2pkh(&PubkeyHash::hash(&pubkey.inner.serialize()));

    let mut request = funded_psbt(spent, 100_000, false);
    request.inputs[0]
        .bip32_derivation
        .insert(pubkey.inner, key_source(fp, &path));
    request.outputs[0]
        .bip32_derivation
        .insert(pubkey.inner, key_source(fp, &path));
    let mut psbt = request.clone();

    assert_eq!(signer.sign(&mut psbt, None).expect("signed").len(), 1);
    let signed = psbt.clone();

    strip_for_response(&mut psbt);

    assert_eq!(the_global_map(&psbt), the_global_map(&signed));
    assert_eq!(psbt.outputs[0], Output::default());
    assert_eq!(
        psbt.inputs[0],
        Input {
            partial_sigs: signed.inputs[0].partial_sigs.clone(),
            ..Input::default()
        }
    );
    assert!(
        finalize(&psbt).is_err(),
        "no utxo is left to finalize the input with"
    );

    let answer = decode(&encode(&psbt)).expect("decode");
    request.inputs[0].partial_sigs = answer.inputs[0].partial_sigs.clone();
    assert_eq!(final_bytes(&request), final_bytes(&signed));
}

/// A nested Segwit input (P2SH-P2WPKH): the answer keeps the witness UTXO, the redeem
/// script and the signature, and finalizes to the transaction the request does.
#[test]
fn strip_for_response_p2sh_p2wpkh_keeps_the_redeem_script() {
    let root = HdKey::from_seed(&[0x33; 64]).expect("root");
    let signer = Signer::new(&root).expect("signer");
    let fp = root.my_fingerprint().expect("fp");
    let path = [49 + HARDENED, 1 + HARDENED, HARDENED, 0, 0];
    let pubkey = root
        .derive(&path)
        .expect("child")
        .public_key()
        .expect("pubkey");
    let redeem = network::p2wpkh(&pubkey);
    let spent = network::p2sh(&redeem);

    let mut psbt = funded_psbt(spent.clone(), 100_000, true);
    psbt.inputs[0].redeem_script = Some(redeem.clone());
    psbt.inputs[0]
        .bip32_derivation
        .insert(pubkey.inner, key_source(fp, &path));

    assert_eq!(signer.sign(&mut psbt, None).expect("signed").len(), 1);
    let signed = psbt.clone();

    strip_for_response(&mut psbt);

    assert_eq!(the_global_map(&psbt), the_global_map(&signed));
    assert_eq!(psbt.outputs[0], Output::default());
    assert_eq!(
        psbt.inputs[0],
        Input {
            witness_utxo: Some(TxOut {
                value: Amount::from_sat(100_000),
                script_pubkey: spent,
            }),
            partial_sigs: signed.inputs[0].partial_sigs.clone(),
            redeem_script: Some(redeem),
            ..Input::default()
        }
    );
    let roundtripped = decode(&encode(&psbt)).expect("decode");
    assert_eq!(final_bytes(&roundtripped), final_bytes(&signed));
}

/// A multisig input (P2WSH, 2 of 2): the PSBT of the second signer already holds the
/// signature of the first, and the answer keeps both, with the witness UTXO and the
/// witness script, and finalizes to the transaction the request does.
#[test]
fn strip_for_response_p2wsh_multisig_keeps_the_witness_script_and_both_signatures() {
    let root1 = HdKey::from_seed(&[0x44; 64]).expect("root1");
    let root2 = HdKey::from_seed(&[0x55; 64]).expect("root2");
    let path = [48 + HARDENED, 1 + HARDENED, HARDENED, 2 + HARDENED, 0, 0];
    let pk1 = root1.derive(&path).expect("c1").public_key().expect("pk1");
    let pk2 = root2.derive(&path).expect("c2").public_key().expect("pk2");
    let fp1 = root1.my_fingerprint().expect("fp1");
    let fp2 = root2.my_fingerprint().expect("fp2");

    let mut witness_bytes = Vec::new();
    witness_bytes.push(0x52);
    witness_bytes.push(33);
    witness_bytes.extend_from_slice(&pk1.inner.serialize());
    witness_bytes.push(33);
    witness_bytes.extend_from_slice(&pk2.inner.serialize());
    witness_bytes.push(0x52);
    witness_bytes.push(0xae);
    let witness_script = ScriptBuf::from_bytes(witness_bytes);
    let spent = network::p2wsh(&witness_script);

    let mut psbt = funded_psbt(spent.clone(), 100_000, true);
    psbt.inputs[0].witness_script = Some(witness_script.clone());
    psbt.inputs[0]
        .bip32_derivation
        .insert(pk1.inner, key_source(fp1, &path));
    psbt.inputs[0]
        .bip32_derivation
        .insert(pk2.inner, key_source(fp2, &path));

    assert_eq!(
        Signer::new(&root1)
            .expect("s1")
            .sign(&mut psbt, None)
            .expect("sign1")
            .len(),
        1
    );
    assert_eq!(
        Signer::new(&root2)
            .expect("s2")
            .sign(&mut psbt, None)
            .expect("sign2")
            .len(),
        1
    );
    let signed = psbt.clone();

    strip_for_response(&mut psbt);

    assert_eq!(the_global_map(&psbt), the_global_map(&signed));
    assert_eq!(psbt.outputs[0], Output::default());
    assert_eq!(
        psbt.inputs[0],
        Input {
            witness_utxo: Some(TxOut {
                value: Amount::from_sat(100_000),
                script_pubkey: spent,
            }),
            partial_sigs: signed.inputs[0].partial_sigs.clone(),
            witness_script: Some(witness_script),
            ..Input::default()
        }
    );
    let roundtripped = decode(&encode(&psbt)).expect("decode");
    assert_eq!(final_bytes(&roundtripped), final_bytes(&signed));
}
