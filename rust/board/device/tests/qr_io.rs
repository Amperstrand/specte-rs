//! The device behind a clock a line steps, with the real wallet: a PSBT comes in as a code
//! of Text, part by part on the `scan` line; a frame of another code ends the scan with the
//! alert of the host, and the code is read again from its first part; the review is slid and
//! confirmed; the signed transaction leaves as an animated code, whose frames are read one
//! at a time, each after a `tick` (#201; the clock and the bounds of #299 on the host of
//! #296, `Session::scan` and `Session::tick`; `rust/crypto/tests/qr_scan_sign.rs` does the
//! same at the model, in the three forms).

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
use embedded_graphics::geometry::Size;
use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use serde_json::{json, Value as J};
use specte_crypto::{Entropy, Network, RealCrypto};
use specte_device::{Board, Flow, Session};
use specte_model::{Clock, Model, Spec, Var};
use specte_qr_encode::PsbtQrDecoder;
use specte_render::{draw, Canvas};
use specte_wallet::network::p2wpkh;
use specte_wallet::path::HARDENED;
use specte_wallet::psbt;

const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

const DEFAULT: [u32; 3] = [84 + HARDENED, 1 + HARDENED, HARDENED];
const WIDTH: u32 = 480;
const HEIGHT: u32 = 800;

/// The words are the test mnemonic of the spec. No real secret is anywhere in this file.
struct FixedEntropy;

impl Entropy for FixedEntropy {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        bytes.fill(0x5a);
        true
    }
}

/// A clock that stands still until a line steps it: the one of the loopback with
/// `--clock=step`, in the small.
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

/// A PSBT of one input and seventeen outputs: long enough for its signature to be a code
/// in parts, as the review of it is longer than a screen.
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

/// The panel as it was drawn for the screen last shown, as the picture a dump of the
/// frame buffer gives.
fn render_png(session: &Session) -> Vec<u8> {
    let mut pixels = vec![Rgb888::BLACK; (WIDTH * HEIGHT) as usize];
    let mut canvas = Canvas::new(&mut pixels, Size::new(WIDTH, HEIGHT)).expect("canvas");
    draw(&mut canvas, session.screen());
    specte_render::png::encode(&canvas).expect("encode png")
}

#[test]
fn a_code_comes_in_part_by_part_is_signed_and_leaves_as_an_animated_code_frame_by_frame() {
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

    let open = send(
        &mut session,
        &mut board,
        &json!({"cmd": "click", "text": "Scan QR code"}),
    );
    assert_eq!(open[0]["template"], "progress");
    assert_eq!(open[0]["title"], "Scanning...");

    let chunks: Vec<&str> = psbt_b64
        .as_bytes()
        .chunks(140)
        .map(|c| std::str::from_utf8(c).expect("ascii"))
        .collect();
    let total_in = chunks.len();
    assert!(total_in > 2);

    let mut idx = 0;
    let mut probed = false;
    while idx < total_in {
        if idx == 1 && !probed {
            probed = true;
            // a frame of another code, while a part is held: the scan ends with the alert of
            // the host, as the way of the legacy ends, and the acknowledgement says why and
            // how far the code was
            let seq_before = session.seq();
            let refused = send(
                &mut session,
                &mut board,
                &json!({"cmd": "scan", "frame": "abandon abandon about"}),
            );
            assert_eq!(refused.len(), 2, "{refused:?}");
            assert_eq!(refused[0]["title"], "Host error");
            let ack = &refused[1];
            assert_eq!(
                (
                    ack["cmd"].clone(),
                    ack["ok"].clone(),
                    ack["refused"].clone(),
                    ack["part"].clone(),
                    ack["of"].clone()
                ),
                (
                    json!("scan"),
                    json!(false),
                    json!("conflict"),
                    json!(1),
                    json!(total_in)
                )
            );
            assert_eq!(
                ack["error"], refused[0]["message"],
                "the acknowledgement carries the line of the alert"
            );
            assert_eq!(session.seq(), seq_before + 1, "the alert is a screen shown");
            assert!(
                !session.model().in_host_request(),
                "nothing reached the wallet"
            );
            // its OK is the menu the scan was opened from, and the scan starts over
            let back = send(
                &mut session,
                &mut board,
                &json!({"cmd": "click", "text": "OK"}),
            );
            assert_eq!(back[0]["template"], "menu");
            let open = send(
                &mut session,
                &mut board,
                &json!({"cmd": "click", "text": "Scan QR code"}),
            );
            assert_eq!(open[0]["template"], "progress");
            idx = 0;
        }
        let part = format!("p{}of{} {}", idx + 1, total_in, chunks[idx]);
        let out = send(
            &mut session,
            &mut board,
            &json!({"cmd": "scan", "frame": part}),
        );
        assert_eq!(out.len(), 2, "{out:?}");
        if idx + 1 < total_in {
            // the screen of the scan says how far the code is: a mark for each part, green
            // where it is read
            assert_eq!(out[0]["template"], "progress");
            let labels = out[0]["labels"]
                .as_array()
                .expect("the labels of the screen");
            assert_eq!(labels.len(), 1, "{out:?}");
            let marks = labels[0].as_str().expect("marks");
            assert_eq!(
                marks.matches("# ").count(),
                total_in,
                "a mark for each part of the code"
            );
            assert_eq!(
                marks.matches("#00F100").count(),
                idx + 1,
                "green where a part is read"
            );
            assert_eq!(
                out[1],
                json!({"event": "ack", "cmd": "scan", "ok": true, "error": null, "seq": out[0]["seq"], "part": idx + 1, "of": total_in}),
                "part {}",
                idx + 1
            );
        } else {
            assert_eq!(out[0]["template"], "transaction");
            assert_eq!(
                out[1],
                json!({"event": "ack", "cmd": "scan", "ok": true, "error": null, "seq": out[0]["seq"], "complete": true})
            );
        }
        idx += 1;
    }

    // Slide the review page and toggle details before authorizing
    let slid = send(
        &mut session,
        &mut board,
        &json!({"cmd": "slide", "rows": 4}),
    );
    assert_eq!(slid[1]["ok"], true);
    assert_eq!(slid[1]["moved"], 4);
    let toggled = send(
        &mut session,
        &mut board,
        &json!({"cmd": "click", "text": "toggle"}),
    );
    assert_eq!(toggled[0]["template"], "transaction");
    assert!(session.model().in_host_request());

    // Confirm signs with the real wallet and opens alert.tx_signed (no host event)
    let confirmed = send(
        &mut session,
        &mut board,
        &json!({"cmd": "click", "text": "Confirm"}),
    );
    assert_eq!(confirmed.len(), 2, "{confirmed:?}");
    assert!(confirmed.iter().all(|e| e["event"] != "host"));
    assert_eq!(confirmed[0]["template"], "qr_alert");
    assert_eq!(confirmed[0]["title"], "Transaction is signed!");

    let frame0 = session.model().signed_psbt_frame().expect("frame 0");
    assert!(
        frame0.total > 1,
        "expected multi-part signed QR, got {}",
        frame0.total
    );
    assert_eq!(frame0.part, 1);
    assert_eq!(session.screen().qrs.len(), 1);
    let mut rendered = vec![render_png(&session)];
    let mut texts = vec![frame0.text.clone()];

    // the clock stands still: asked again, the panel is the same frame
    assert_eq!(session.model().signed_psbt_frame().expect("frame").part, 1);
    assert_eq!(render_png(&session), rendered[0]);

    for expected_part in 2..=frame0.total {
        let ticked = send(&mut session, &mut board, &json!({"cmd": "tick", "ms": 500}));
        assert_eq!(ticked.len(), 2, "{ticked:?}");
        assert_eq!(
            ticked[1],
            json!({"event": "ack", "cmd": "tick", "ok": true, "error": null, "seq": ticked[0]["seq"], "ms": 500, "part": expected_part, "of": frame0.total})
        );
        assert!(session.take_screen().is_some(), "the panel draws the frame");
        let f = session.model().signed_psbt_frame().expect("frame");
        assert_eq!((f.part, f.total), (expected_part, frame0.total));
        texts.push(f.text);
        rendered.push(render_png(&session));
    }

    // Every animated frame renders distinct pixels
    for i in 0..rendered.len() {
        for j in (i + 1)..rendered.len() {
            assert_ne!(
                rendered[i], rendered[j],
                "frames {i} and {j} rendered identically"
            );
        }
    }
    // One more 500ms tick wraps back to part 1 with identical pixels
    let wrapped = send(&mut session, &mut board, &json!({"cmd": "tick", "ms": 500}));
    assert_eq!(wrapped[1]["part"], 1);
    assert_eq!(render_png(&session), rendered[0]);

    // The frames are a code the decoder reads: the p<i>of<n> frames are the signed PSBT
    let mut decoder = PsbtQrDecoder::new();
    let joined = texts
        .iter()
        .map(|t| {
            decoder
                .receive(t)
                .expect("a frame the decoder reads")
                .map(|bytes| STANDARD.encode(bytes))
        })
        .collect::<Vec<_>>();
    assert!(joined[..joined.len() - 1].iter().all(Option::is_none));
    let signed_b64 = session.model().host_result.as_deref().expect("host_result");
    assert_eq!(joined.last().unwrap().as_deref(), Some(signed_b64));
    // ... and the ECDSA signature is the input key's
    let signed_psbt = psbt::decode_base64(signed_b64).expect("signed psbt");
    let sig = signed_psbt.inputs[0]
        .partial_sigs
        .get(&in_pub)
        .expect("partial signature");
    assert!(
        psbt::verify_signature(&signed_psbt, 0, &in_pub, &der(sig)).expect("verify"),
        "ECDSA signature invalid"
    );

    let closed = send(
        &mut session,
        &mut board,
        &json!({"cmd": "click", "text": "Close"}),
    );
    assert_eq!(closed[0]["template"], "menu");
    assert!(!session.model().has_signed_psbt());
}

#[test]
fn refresh_redraws_crypto_psbt_fountain_without_screen_command() {
    use specte_qr_encode::{PsbtQr, QrFormat};

    let crypto = wallet();
    let (psbt_b64, in_pub) = seven_payment_psbt(&crypto);
    let psbt_bytes = STANDARD.decode(&psbt_b64).expect("decode fixture");
    let encoder = PsbtQr::new(QrFormat::CryptoPsbt, &psbt_bytes, 300).expect("fountain encoder");

    let clock = Stepped::default();
    let mut board = SteppedBoard(clock.clone());
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let model = Model::with_crypto(
        Spec::load(),
        "menu.main",
        vars,
        Box::new(clock),
        Box::new(crypto),
    );
    let mut session = Session::new(model);
    session.opening();
    assert!(session.take_screen().is_some());
    assert!(!session.refresh());

    send(
        &mut session,
        &mut board,
        &json!({"cmd": "click", "text": "Scan QR code"}),
    );
    let _ = session.take_screen();
    for idx in 0..64 {
        let frame = encoder.part_at(idx);
        let out = send(
            &mut session,
            &mut board,
            &json!({"cmd": "qr", "frame": frame}),
        );
        let _ = session.take_screen();
        if out[1].get("complete") == Some(&json!(true)) {
            break;
        }
    }
    assert_eq!(session.model().state, "tx.confirm");
    board.step_clock(1_000);
    assert!(!session.refresh(), "review screen is not animated");
    assert!(session.take_screen().is_none());

    let confirmed = send(
        &mut session,
        &mut board,
        &json!({"cmd": "click", "text": "Confirm"}),
    );
    assert_eq!(confirmed[0]["template"], "qr_alert");
    assert!(session.take_screen().is_some());
    let seq_at_alert = session.seq();

    let mut rendered = vec![render_png(&session)];
    let mut texts = vec![session.model().signed_psbt_frame().expect("frame 0").text];
    assert!(!session.refresh(), "unchanged clock does not redraw");

    for expected_part in 2..=4 {
        board.step_clock(500);
        assert!(session.refresh(), "clock crossing 500 ms triggers redraw");
        assert_eq!(session.seq(), seq_at_alert, "refresh emits no screen event");
        assert!(session.take_screen().is_some(), "panel receives new frame");
        let f = session.model().signed_psbt_frame().expect("fountain frame");
        assert_eq!(f.part, expected_part);
        assert!(f.total > 1);
        texts.push(f.text);
        rendered.push(render_png(&session));
        assert!(
            !session.refresh(),
            "second poll at same time does not redraw"
        );
    }

    for i in 0..rendered.len() {
        for j in (i + 1)..rendered.len() {
            assert_ne!(rendered[i], rendered[j], "frames {i} and {j} identical");
            assert_ne!(texts[i], texts[j], "texts {i} and {j} identical");
        }
    }

    let mut decoder = PsbtQrDecoder::new();
    let mut decoded_b64 = None;
    for idx in 0..32 {
        let text = if idx < texts.len() {
            texts[idx].clone()
        } else {
            board.step_clock(500);
            assert!(session.refresh());
            let _ = session.take_screen();
            session.model().signed_psbt_frame().expect("frame").text
        };
        if let Some(bytes) = decoder.receive(&text).expect("valid fountain frame") {
            decoded_b64 = Some(STANDARD.encode(bytes));
            break;
        }
    }
    let signed_b64 = decoded_b64.expect("fountain decoded");
    let signed_psbt = psbt::decode_base64(&signed_b64).expect("signed psbt");
    let sig = signed_psbt.inputs[0]
        .partial_sigs
        .get(&in_pub)
        .expect("partial sig");
    assert!(psbt::verify_signature(&signed_psbt, 0, &in_pub, &der(sig)).expect("verify"));

    let closed = send(
        &mut session,
        &mut board,
        &json!({"cmd": "click", "text": "Close"}),
    );
    assert_eq!(closed[0]["template"], "menu");
    let _ = session.take_screen();
    board.step_clock(1_000);
    assert!(!session.refresh(), "menu after Close is not animated");
}

/// The PSBT of this test for the tools that drive a loopback built from this crate
/// (`rust/board/tools/test_stepped_clock.py` reads it from `tools/fixtures`): the file is
/// made here, with the codec of `rust-bitcoin`, where `SPECTE_FIXTURES` names the folder,
/// and never by hand. Without the variable this writes nothing.
///
/// `SPECTE_FIXTURES=rust/board/tools/fixtures cargo host-test --test qr_io`
#[test]
fn the_psbt_of_this_test_for_the_tools() {
    let Some(folder) = std::env::var_os("SPECTE_FIXTURES") else {
        return;
    };
    let (psbt_b64, _) = seven_payment_psbt(&wallet());
    let path = std::path::Path::new(&folder).join("seven-payment.psbt.base64");
    std::fs::write(&path, psbt_b64).expect("the PSBT of the test, written for the tools");
}
