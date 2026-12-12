use std::collections::BTreeMap;
use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};

use base64::Engine as _;
use base64::engine::general_purpose::STANDARD;
use bitcoin::absolute::LockTime;
use bitcoin::bip32::{ChildNumber, Fingerprint};
use bitcoin::hashes::{Hash, sha256d};
use bitcoin::psbt::{Input, Psbt};
use bitcoin::secp256k1::{Secp256k1, SecretKey};
use bitcoin::transaction::Version;
use bitcoin::{Amount, OutPoint, PublicKey, ScriptBuf, Sequence, Transaction, TxIn, TxOut, Txid};
use embedded_graphics::geometry::Size;
use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use serde_json::{Value as J, json};
use specte_crypto::{Entropy, Network, RealCrypto};
use specte_device::{Board, Flow, Session};
use specte_model::{Clock, Model, Spec, Var};
use specte_render::{Canvas, draw};
use specte_wallet::network::p2wpkh;
use specte_wallet::path::HARDENED;
use specte_wallet::psbt;

const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

const DEFAULT: [u32; 3] = [84 + HARDENED, 1 + HARDENED, HARDENED];
const WIDTH: u32 = 480;
const HEIGHT: u32 = 800;

struct FixedEntropy;

impl Entropy for FixedEntropy {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        bytes.fill(0x5a);
        true
    }
}

#[derive(Clone, Default)]
struct Stepped(Arc<AtomicU64>);

impl Clock for Stepped {
    fn now_ns(&mut self) -> u64 {
        self.0.load(Ordering::SeqCst)
    }
}

struct SteppedBoard(Stepped);

impl Board for SteppedBoard {
    fn status(&mut self) -> J {
        json!({})
    }

    fn identity(&mut self) -> J {
        json!({"board": "test", "console": "sync", "clock": "step"})
    }

    fn step_clock(&mut self, ms: u64) -> bool {
        self.0
            .0
            .fetch_add(ms.saturating_mul(1_000_000), Ordering::SeqCst);
        true
    }
}

fn wallet() -> RealCrypto {
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(FixedEntropy));
    crypto.load_words(WORDS).expect("load mnemonic");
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

fn seven_payment_psbt(crypto: &RealCrypto) -> (String, PublicKey) {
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
    (STANDARD.encode(psbt.serialize()), in_pub)
}

fn send(session: &mut Session, board: &mut SteppedBoard, cmd: &J) -> Vec<J> {
    let mut out = Vec::new();
    let flow = session.command(cmd.to_string().as_bytes(), &mut out, board);
    assert_eq!(flow, Flow::Open, "{cmd}");
    out.iter()
        .map(|line| serde_json::from_str(line).expect("json line"))
        .collect()
}

fn render_png(session: &Session) -> Vec<u8> {
    let mut pixels = vec![Rgb888::BLACK; (WIDTH * HEIGHT) as usize];
    let mut canvas = Canvas::new(&mut pixels, Size::new(WIDTH, HEIGHT)).expect("canvas");
    draw(&mut canvas, session.screen());
    specte_render::png::encode(&canvas).expect("encode png")
}

#[test]
fn session_scan_review_slide_confirm_and_render_animated_qr_frames() {
    let crypto = wallet();
    let (psbt_b64, in_pub) = seven_payment_psbt(&crypto);
    let clock = Stepped::default();
    let mut board = SteppedBoard(clock.clone());
    let vars = BTreeMap::from([
        ("network".to_string(), Var::Str("regtest".into())),
        ("pin_set".to_string(), Var::Bool(false)),
        ("first_boot".to_string(), Var::Bool(true)),
        ("mnemonic_loaded".to_string(), Var::Bool(true)),
        ("wallets".to_string(), Var::List(vec!["Default".into()])),
    ]);
    let mut session = Session::new(Model::with_crypto(
        Spec::load(),
        "menu.main",
        vars,
        Box::new(clock),
        Box::new(crypto),
    ));
    session.opening();

    let open = send(&mut session, &mut board, &json!({"cmd": "click", "text": "Scan QR code"}));
    assert_eq!(open[0]["template"], "progress");
    assert_eq!(open[0]["title"], "Scanning...");

    let chunks: Vec<&str> = psbt_b64
        .as_bytes()
        .chunks(140)
        .map(|c| std::str::from_utf8(c).expect("ascii"))
        .collect();
    let total_in = chunks.len();
    assert!(total_in > 2);

    for (idx, chunk) in chunks.iter().enumerate() {
        if idx == 1 {
            let seq_before = session.seq();
            let refused = send(
                &mut session,
                &mut board,
                &json!({"cmd": "scan", "frame": "abandon abandon about"}),
            );
            assert_eq!(refused.len(), 1);
            assert_eq!(refused[0]["ok"], false);
            assert_eq!(refused[0]["refused"], "conflict");
            assert_eq!(refused[0]["part"], 1);
            assert_eq!(refused[0]["of"], total_in);
            assert_eq!(session.seq(), seq_before);
        }
        let part = format!("p{}of{} {chunk}", idx + 1, total_in);
        let out = send(&mut session, &mut board, &json!({"cmd": "scan", "frame": part}));
        assert_eq!(out.len(), 2, "{out:?}");
        if idx + 1 < total_in {
            assert_eq!(out[0]["template"], "progress");
            assert_eq!(out[0]["labels"], json!([format!("Part {} of {total_in}.", idx + 1)]));
            assert_eq!(out[1]["part"], idx + 1);
            assert_eq!(out[1]["of"], total_in);
        } else {
            assert_eq!(out[0]["template"], "transaction");
            assert_eq!(out[1]["complete"], true);
        }
    }

    // Slide the review page and toggle details before authorizing
    let slid = send(&mut session, &mut board, &json!({"cmd": "slide", "rows": 4}));
    assert_eq!(slid[1]["ok"], true);
    assert_eq!(slid[1]["moved"], 4);
    let toggled = send(&mut session, &mut board, &json!({"cmd": "click", "text": "toggle"}));
    assert_eq!(toggled[0]["template"], "transaction");
    assert!(session.model().in_host_request());

    // Confirm signs with the real wallet and opens alert.tx_signed (no host event)
    let confirmed = send(&mut session, &mut board, &json!({"cmd": "click", "text": "Confirm"}));
    assert_eq!(confirmed.len(), 2, "{confirmed:?}");
    assert!(confirmed.iter().all(|e| e["event"] != "host"));
    assert_eq!(confirmed[0]["template"], "qr_alert");
    assert_eq!(confirmed[0]["title"], "Transaction is signed!");

    let frame0 = session.model().signed_psbt_frame().expect("frame 0");
    assert!(frame0.total > 1, "expected multi-part signed QR, got {}", frame0.total);
    assert_eq!(session.screen().qrs.len(), 1);
    let mut rendered = vec![render_png(&session)];
    let mut texts = vec![frame0.text.clone()];

    for expected_part in 2..=frame0.total {
        let ticked = send(&mut session, &mut board, &json!({"cmd": "tick", "ms": 500}));
        assert_eq!(ticked.len(), 2, "{ticked:?}");
        assert_eq!(ticked[1]["ok"], true);
        assert_eq!(ticked[1]["part"], expected_part);
        assert_eq!(ticked[1]["of"], frame0.total);
        assert!(session.take_screen().is_some());
        let f = session.model().signed_psbt_frame().expect("frame");
        assert_eq!(f.part, expected_part);
        texts.push(f.text);
        rendered.push(render_png(&session));
    }

    // Every animated frame renders distinct pixels
    for i in 0..rendered.len() {
        for j in (i + 1)..rendered.len() {
            assert_ne!(rendered[i], rendered[j], "frames {i} and {j} rendered identically");
        }
    }
    // One more 500ms tick wraps back to part 1 with identical pixels
    let wrapped = send(&mut session, &mut board, &json!({"cmd": "tick", "ms": 500}));
    assert_eq!(wrapped[1]["part"], 1);
    assert_eq!(render_png(&session), rendered[0]);

    // Reassemble the p<i>of<n> frames and verify the ECDSA signature
    let joined: String = texts
        .iter()
        .map(|t| t.split_once(' ').expect("p<i>of<n> prefix").1)
        .collect();
    let signed_b64 = session.model().host_result.as_deref().expect("host_result");
    assert_eq!(joined, signed_b64);
    let signed_psbt = psbt::decode_base64(&joined).expect("signed psbt");
    let sig = signed_psbt.inputs[0]
        .partial_sigs
        .get(&in_pub)
        .expect("partial signature");
    assert!(
        psbt::verify_signature(&signed_psbt, 0, &in_pub, &der(sig)).expect("verify"),
        "ECDSA signature invalid"
    );

    let closed = send(&mut session, &mut board, &json!({"cmd": "click", "text": "Close"}));
    assert_eq!(closed[0]["template"], "menu");
    assert!(!session.model().has_signed_psbt());
}
