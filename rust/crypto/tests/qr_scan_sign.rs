//! A PSBT comes in as a code on the scan screen of the model, in the three forms the legacy
//! reads, is signed with the real wallet, and leaves as an animated code in the form that
//! came in (#201; the clock and the bounds of #299 on the host of #296). The frames of the
//! answer are read one at a time by stepping the clock of the model, and are assembled again
//! by the decoder of the port; the signature is verified against the key of the input.
//!
//! The wallet is the real one (`RealCrypto`) behind the mnemonic of the tests. No real
//! secret is anywhere in this file.

use std::collections::BTreeMap;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;

use base64::engine::general_purpose::STANDARD;
use base64::Engine as _;
use bitcoin::absolute::LockTime;
use bitcoin::bip32::{ChildNumber, Fingerprint};
use bitcoin::hashes::{sha256d, Hash};
use bitcoin::psbt::{Input, Psbt};
use bitcoin::secp256k1::{Secp256k1, SecretKey};
use bitcoin::transaction::Version;
use bitcoin::{Amount, OutPoint, PublicKey, ScriptBuf, Sequence, Transaction, TxIn, TxOut, Txid};
use specte_crypto::{Entropy, Network, RealCrypto};
use specte_model::{Action, Clock, Model, Spec, Var};
use specte_qr_encode::{Base64Encoder, CryptoPsbtEncoder, LegacyBcurEncoder, PsbtQrDecoder};
use specte_wallet::network::p2wpkh;
use specte_wallet::path::HARDENED;
use specte_wallet::psbt;

const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

const DEFAULT: [u32; 3] = [84 + HARDENED, 1 + HARDENED, HARDENED];

const SCAN: &str = "Scan QR code";
const MAIN: &str = "menu.main";

struct FixedEntropy;

impl Entropy for FixedEntropy {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        bytes.fill(0x5a);
        true
    }
}

/// A clock that stands still until the test moves it: the one a device steps with a
/// `tick`, in the small.
struct SteppedClock(Arc<AtomicU64>);

impl Clock for SteppedClock {
    fn now_ns(&mut self) -> u64 {
        self.0.load(Ordering::SeqCst)
    }
}

fn wallet() -> RealCrypto {
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(FixedEntropy));
    crypto.load_words(WORDS).expect("load test mnemonic");
    crypto
}

fn other_pubkey(seed: u8) -> PublicKey {
    let secret = SecretKey::from_slice(&[seed; 32]).expect("secret");
    PublicKey::new(bitcoin::secp256k1::PublicKey::from_secret_key(
        &Secp256k1::new(),
        &secret,
    ))
}

fn der(sig: &bitcoin::ecdsa::Signature) -> Vec<u8> {
    let mut bytes = sig.signature.serialize_der().to_vec();
    bytes.push(sig.sighash_type.to_u32() as u8);
    bytes
}

/// A PSBT of one input and seventeen outputs: long enough for its signature to be a code
/// in parts.
fn seven_payment_psbt(crypto: &RealCrypto) -> (Vec<u8>, PublicKey) {
    let key = crypto.key().expect("key");
    let mut in_path = DEFAULT.to_vec();
    in_path.extend([0, 0]);
    let in_pub = key
        .derive(&in_path)
        .expect("derive input")
        .public_key_with(&Secp256k1::new())
        .expect("input pubkey");
    let in_script = p2wpkh(&in_pub);

    let mut chg_path = DEFAULT.to_vec();
    chg_path.extend([1, 5]);
    let chg_pub = key
        .derive(&chg_path)
        .expect("derive change")
        .public_key_with(&Secp256k1::new())
        .expect("change pubkey");

    let mut outputs: Vec<TxOut> = (0..16)
        .map(|i| TxOut {
            value: Amount::from_sat(5_000_000 + i),
            script_pubkey: p2wpkh(&other_pubkey(0x11 + i as u8)),
        })
        .collect();
    outputs.push(TxOut {
        value: Amount::from_sat(19_900_000),
        script_pubkey: p2wpkh(&chg_pub),
    });

    let unsigned = Transaction {
        version: Version::TWO,
        lock_time: LockTime::ZERO,
        input: vec![TxIn {
            previous_output: OutPoint {
                txid: Txid::from_raw_hash(sha256d::Hash::hash(&[1u8; 32])),
                vout: 0,
            },
            script_sig: ScriptBuf::new(),
            sequence: Sequence::ENABLE_RBF_NO_LOCKTIME,
            witness: bitcoin::Witness::default(),
        }],
        output: outputs,
    };
    let mut psbt = Psbt::from_unsigned_tx(unsigned).expect("psbt");
    let fp = Fingerprint::from(key.fingerprint());
    psbt.inputs[0] = Input {
        witness_utxo: Some(TxOut {
            value: Amount::from_sat(100_000_000),
            script_pubkey: in_script,
        }),
        ..Input::default()
    };
    psbt.inputs[0].bip32_derivation.insert(
        in_pub.inner,
        (fp, in_path.into_iter().map(ChildNumber::from).collect()),
    );
    psbt.outputs[16].bip32_derivation.insert(
        chg_pub.inner,
        (fp, chg_path.into_iter().map(ChildNumber::from).collect()),
    );
    // the bytes of the PSBT, as the wallet writes them
    let bytes = STANDARD
        .decode(psbt::encode_base64(&psbt).as_bytes())
        .expect("the PSBT in base64");
    (bytes, in_pub)
}

fn model_with_wallet(now: &Arc<AtomicU64>) -> Model {
    let vars = BTreeMap::from([
        ("network".to_string(), Var::Str("regtest".into())),
        ("pin_set".to_string(), Var::Bool(false)),
        ("first_boot".to_string(), Var::Bool(true)),
        ("mnemonic_loaded".to_string(), Var::Bool(true)),
        ("wallets".to_string(), Var::List(vec!["Default".into()])),
    ]);
    Model::with_crypto(
        Spec::load(),
        MAIN,
        vars,
        Box::new(SteppedClock(now.clone())),
        Box::new(wallet()),
    )
}

#[test]
fn a_code_comes_in_in_three_forms_is_signed_and_leaves_as_an_animated_code_in_the_form_it_came() {
    let crypto = wallet();
    let (unsigned_bytes, in_pub) = seven_payment_psbt(&crypto);

    let text_enc = Base64Encoder::new(&unsigned_bytes, 120);
    let bcur_enc = LegacyBcurEncoder::new(&unsigned_bytes, 140);
    let ur_enc = CryptoPsbtEncoder::new(&unsigned_bytes, 120).expect("ur encoder");

    let text_frames: Vec<String> = (0..text_enc.len()).map(|i| text_enc.part(i)).collect();
    let bcur_frames: Vec<String> = (0..bcur_enc.len()).map(|i| bcur_enc.part(i)).collect();
    let ur_frames: Vec<String> = (0..ur_enc.seq_len()).map(|i| ur_enc.frame(i)).collect();

    assert!(text_frames.len() > 2);
    assert!(bcur_frames.len() > 2);
    assert!(ur_frames.len() > 2);

    for (name, frames, expected_prefix) in [
        ("text", text_frames, "p1of"),
        ("legacy_bcur", bcur_frames, "UR:BYTES/"),
        ("crypto_psbt", ur_frames, "UR:CRYPTO-PSBT/"),
    ] {
        let total = frames.len();
        let now = Arc::new(AtomicU64::new(0));
        let mut model = model_with_wallet(&now);

        let open = model.act(&Action::Click(SCAN.into())).expect("open scan");
        assert_eq!(open.state, "qr.scan", "{name}");
        assert_eq!(model.scan_progress(), Some((0, 0)), "{name}");

        let mut i = 0;
        let mut probed = false;
        while i < total {
            if i == 1 && !probed {
                probed = true;
                // a frame of another code, while a part is held: the scan ends with the alert
                // of the host, as the way of the legacy ends; its OK is the menu, and the
                // next scan reads the code again from its first part
                let alert = model
                    .act(&Action::Scan("abandon abandon about".into()))
                    .expect("the frame is taken: the scan ends");
                assert_eq!(
                    (alert.state.as_str(), alert.title.as_str()),
                    ("error", "Host error"),
                    "{name}"
                );
                assert_eq!(model.scan_refused(), Some("conflict"), "{name}");
                assert_eq!(
                    model.scan_progress(),
                    None,
                    "{name}: the scan is over, and its parts with it"
                );
                assert!(
                    !model.in_host_request(),
                    "{name}: nothing reached the wallet"
                );
                assert_eq!(
                    model.act(&Action::Click("OK".into())).expect("OK").state,
                    MAIN,
                    "{name}"
                );
                model
                    .act(&Action::Click(SCAN.into()))
                    .expect("the scan opens again");
                assert_eq!(
                    model.scan_progress(),
                    Some((0, 0)),
                    "{name}: the scan starts with nothing held"
                );
                i = 0;
            }
            let snap = model
                .act(&Action::Scan(frames[i].clone()))
                .expect("scan part");
            if i + 1 < total {
                assert_eq!(snap.state, "qr.scan", "{name} part {}", i + 1);
                assert_eq!(
                    model.scan_progress().map(|(_, of)| of),
                    Some(total),
                    "{name}: the code says how many parts it has"
                );
                assert_eq!(model.scan_refused(), None, "{name} part {}", i + 1);
            } else {
                assert_eq!(snap.state, "tx.confirm", "{name} complete");
            }
            i += 1;
        }

        // Toggle to details and back before confirming
        let details = model
            .act(&Action::Click("toggle".into()))
            .expect("toggle on");
        assert_eq!(details.state, "tx.confirm", "{name}");
        assert!(model.in_host_request(), "{name}");
        model
            .act(&Action::Click("toggle".into()))
            .expect("toggle off");

        // Confirm signs with RealCrypto and stays on alert.tx_signed
        let alert = model
            .act(&Action::Click("Confirm".into()))
            .expect("confirm");
        assert_eq!(alert.state, "alert.tx_signed", "{name}");
        let signed_b64 = model
            .host_result
            .clone()
            .expect("host_result holds signed psbt");
        let signed_bytes = STANDARD
            .decode(signed_b64.as_bytes())
            .expect("valid base64");

        let first = model.signed_psbt_frame().expect("first frame");
        assert!(
            first.total > 1,
            "{name}: expected multi-part export, got {}",
            first.total
        );
        assert!(
            first.text.starts_with(expected_prefix),
            "{name}: expected prefix {expected_prefix:?}, got {:?}",
            first.text
        );
        // the clock stands still: the same time is the same frame
        assert_eq!(
            model.signed_psbt_frame().expect("frame").part,
            first.part,
            "{name}"
        );

        // Step the clock 500ms at a time and reassemble through PsbtQrDecoder: the first
        // frame is the one of time zero, then one by each step
        let mut decoder = PsbtQrDecoder::new();
        let mut reassembled = None;
        let mut seen = 0;
        for step in 0..(first.total + 2) {
            now.store(step as u64 * 500 * 1_000_000, Ordering::SeqCst);
            let frame = model.signed_psbt_frame().expect("animated frame");
            assert_eq!(frame.part, step + 1, "{name}: the frame of the tick");
            seen += 1;
            if let Some(decoded) = decoder.receive(&frame.text).expect("valid export frame") {
                reassembled = Some(decoded);
                break;
            }
        }
        assert_eq!(
            seen, first.total,
            "{name}: the code was whole at its last frame"
        );
        let reassembled = reassembled.expect("animated export reassembles");
        assert_eq!(
            reassembled, signed_bytes,
            "{name}: reassembled bytes mismatch"
        );

        let signed_psbt = psbt::decode_base64(&signed_b64).expect("decode signed psbt");
        let sig = signed_psbt.inputs[0]
            .partial_sigs
            .get(&in_pub)
            .expect("partial signature present");
        assert!(
            psbt::verify_signature(&signed_psbt, 0, &in_pub, &der(sig)).expect("verify"),
            "{name}: ECDSA signature invalid"
        );

        let closed = model
            .act(&Action::Click("Close".into()))
            .expect("close alert");
        assert_eq!(closed.state, MAIN, "{name}");
        assert!(
            !model.has_signed_psbt(),
            "{name}: signed psbt cleared on Close"
        );
        assert_eq!(model.signed_psbt_frame(), None, "{name}");
    }
}

#[test]
fn a_cancel_at_the_review_of_a_code_leaves_no_signature() {
    let crypto = wallet();
    let (unsigned_bytes, _) = seven_payment_psbt(&crypto);
    let ur_enc = CryptoPsbtEncoder::new(&unsigned_bytes, 140).expect("ur encoder");

    let now = Arc::new(AtomicU64::new(0));
    let mut model = model_with_wallet(&now);
    model.act(&Action::Click(SCAN.into())).expect("open scan");
    for i in 0..ur_enc.seq_len() {
        let snap = model
            .act(&Action::Scan(ur_enc.frame(i)))
            .expect("scan fragment");
        if snap.state == "tx.confirm" {
            break;
        }
    }
    assert_eq!(model.state, "tx.confirm");
    let back = model.act(&Action::Click("Cancel".into())).expect("cancel");
    assert_eq!(back.state, MAIN);
    assert!(!model.in_host_request());
    assert!(!model.has_signed_psbt());
    assert_eq!(model.host_result.as_deref(), Some("error: User cancelled"));
}
