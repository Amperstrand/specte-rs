//! The camera as a host: the scan screen, the frames it takes and the ones it refuses, and
//! the request a whole code becomes (`rust/model/src/qrhost.rs`).

use std::collections::BTreeMap;
use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};

use base64::Engine as _;
use specte_model::{Action, Clock, Model, Refused, Spec, Var, snapshot_widgets};
use specte_model::{MAX_BYTES, MAX_FRAME_BYTES, MAX_FRAMES, MAX_PARTS};
use specte_qr_encode::{Base64Encoder, CryptoPsbtEncoder, LegacyBcurEncoder};

/// A clock a test sets: it says what it was told, and moves only when told.
struct Set(Arc<AtomicU64>);

impl Clock for Set {
    fn now_ns(&mut self) -> u64 {
        self.0.load(Ordering::SeqCst)
    }
}

/// The model on `state`, with the variables the firmware boots with.
fn on(state: &str, now: &Arc<AtomicU64>) -> Model {
    let vars = BTreeMap::from([
        ("network".to_string(), Var::Str("regtest".into())),
        ("pin_set".to_string(), Var::Bool(false)),
        ("first_boot".to_string(), Var::Bool(true)),
        ("mnemonic_loaded".to_string(), Var::Bool(true)),
        ("wallets".to_string(), Var::List(vec!["Default".into()])),
    ]);
    Model::with_clock(Spec::load(), state, vars, Box::new(Set(now.clone())))
}

/// The example sign request of the spec: the PSBT as the request carries it, in base64,
/// and the answer recorded for it.
fn example() -> (String, String) {
    let spec = Spec::load();
    let example = &spec.commands["sign"]["example"];
    let request = example["request"].as_str().unwrap();
    (
        request.strip_prefix("sign ").unwrap().to_string(),
        example["response"].as_str().unwrap().to_string(),
    )
}

fn scan(model: &mut Model) {
    let shown = model.act(&Action::Click("Scan QR code".into())).expect("the scan opens");
    assert_eq!(shown.state, "qr.scan");
}

/// The model where the scan is open on the main menu.
fn scanning(now: &Arc<AtomicU64>) -> Model {
    let mut model = on("menu.main", &now);
    scan(&mut model);
    model
}

fn frame(line: &str) -> Action {
    Action::Scan(line.to_string())
}

/// The scan screen from the main menu: what it shows, and that Cancel leaves it with
/// nothing of the scan kept.
#[test]
fn the_scan_opens_from_the_main_menu_and_cancel_leaves_it() {
    let now = Arc::new(AtomicU64::new(0));
    let mut model = on("menu.main", &now);
    scan(&mut model);
    let snap = model.snapshot();
    assert_eq!(snap.template, "progress");
    assert_eq!(snap.title, "Scanning...");
    assert_eq!(snap.message, "Point scanner to the QR code");
    assert_eq!(snap.buttons.iter().map(|b| b.text.as_str()).collect::<Vec<_>>(), ["Cancel"]);
    assert!(snap.popup);
    assert_eq!(model.scan_progress(), Some((0, 0)));
    assert!(!model.vars.contains_key("progress"), "nothing is read: nothing is said");

    let (text, _) = example();
    let code = Base64Encoder::new(text.as_bytes(), 24);
    let n = code.len();
    assert!(n > 2, "the example in parts: {n}");
    let part = code.part(0);
    let shown = model.act(&frame(&part)).expect("a part is taken");
    assert_eq!(shown.state, "qr.scan");
    assert_eq!(model.scan_progress(), Some((1, n)));
    assert_eq!(model.vars["progress"], Var::Str(format!("Part 1 of {n}.")));
    assert_eq!(shown.labels, [format!("Part 1 of {n}.")]);
    let vm = snapshot_widgets(&model.spec, &model, &shown);
    assert!(vm.labels.iter().any(|l| l.text == format!("Part 1 of {n}.")));

    let back = model.act(&Action::Click("Cancel".into())).expect("Cancel leaves the scan");
    assert_eq!(back.state, "menu.main");
    assert_eq!(model.scan_progress(), None);
    assert!(!model.vars.contains_key("progress"), "{:?}", model.vars.keys().collect::<Vec<_>>());

    // the next scan starts empty: the part read before is nobody's
    scan(&mut model);
    assert_eq!(model.scan_progress(), Some((0, 0)));
    assert!(!model.vars.contains_key("progress"));
}

/// A PSBT in parts of Text comes through the review to the alert with the code of what
/// was signed, as over USB and as from a file of the card; the alert stays up until the
/// user closes it, and the answer is the one recorded for the example.
#[test]
fn a_code_in_text_parts_becomes_a_sign_request_and_the_alert_shows_what_was_signed() {
    let now = Arc::new(AtomicU64::new(0));
    let mut model = scanning(&now);
    let (text, signed) = example();
    let code = Base64Encoder::new(text.as_bytes(), 24);
    for at in 0..code.len() - 1 {
        let line = code.part(at);
        let shown = model.act(&frame(&line)).expect("a part is taken");
        assert_eq!(shown.state, "qr.scan", "part {}", at + 1);
        assert_eq!(model.scan_progress(), Some((at + 1, code.len())));
    }
    assert!(model.vars.contains_key("progress"));
    let last = code.part(code.len() - 1);
    let shown = model.act(&frame(&last)).expect("the code is whole");
    assert_eq!(shown.state, "tx.confirm", "{shown:?}");
    assert_eq!(shown.template, "transaction");
    assert_eq!(model.scan_progress(), None, "the scan is over");
    assert!(!model.vars.contains_key("progress"));
    assert!(model.in_host_request());
    assert_eq!(model.host_cmd(), "sign");

    let alert = model.act(&Action::Click("Confirm".into())).expect("the wallet signs");
    assert_eq!(alert.state, "alert.tx_signed");
    assert_eq!(alert.title, "Transaction is signed!");
    assert_eq!(model.host_result.as_deref(), Some(signed.as_str()));
    let code = model.signed_psbt_frame().expect("the alert shows the code");
    assert_eq!(code.text, signed, "the answer in Text, whole in one code");
    assert_eq!((code.note.as_str(), code.part, code.total), ("", 1, 1));
    assert!(model.in_host_request(), "the alert is the last screen of the request");

    let back = model.act(&Action::Click("Close".into())).expect("Close leaves the alert");
    assert_eq!(back.state, "menu.main");
    assert!(!model.in_host_request());
    assert!(!model.has_signed_psbt(), "the code is nobody's once the alert is left");
    assert_eq!(model.signed_psbt_frame(), None);
}

/// A code in one frame, in each of the three forms: the base64 of a PSBT as a host sends
/// it, Legacy BC-UR, and Crypto-psbt; and the last two in parts too, with a frame read
/// again on the way.
#[test]
fn a_code_is_read_whole_in_one_frame_and_in_parts_in_three_forms() {
    let now = Arc::new(AtomicU64::new(0));
    let (text, _) = example();
    let bytes = base64::engine::general_purpose::STANDARD.decode(text.as_bytes()).unwrap();
    let whole = Base64Encoder::new(&bytes, 10_000).encoded().to_string();

    let mut model = scanning(&now);
    let shown = model.act(&frame(&whole)).expect("the base64, as the host sends it");
    assert_eq!(shown.state, "tx.confirm");

    let mut model = scanning(&now);
    let one = LegacyBcurEncoder::new(&bytes, 10_000).full(None).expect("one code");
    let shown = model.act(&frame(&one)).expect("a code in Legacy BC-UR");
    assert_eq!(shown.state, "tx.confirm");

    let mut model = scanning(&now);
    let one = CryptoPsbtEncoder::new(&bytes, 10_000).unwrap();
    assert!(one.is_single_part());
    let shown = model.act(&frame(&one.frame(0))).expect("a code in Crypto-psbt");
    assert_eq!(shown.state, "tx.confirm");

    let mut model = scanning(&now);
    let code = LegacyBcurEncoder::new(&bytes, 20);
    assert!(code.len() > 2);
    for at in 0..code.len() {
        let line = code.part(at);
        let shown = model.act(&frame(&line)).expect("a part of Legacy BC-UR");
        let last = at + 1 == code.len();
        assert_eq!(shown.state, if last { "tx.confirm" } else { "qr.scan" }, "part {}", at + 1);
        if !last {
            assert_eq!(model.scan_progress(), Some((at + 1, code.len())));
        }
    }

    let mut model = scanning(&now);
    let code = CryptoPsbtEncoder::new(&bytes, 20).unwrap();
    let mut whole = false;
    for at in 0..code.seq_len() {
        let line = code.frame(at);
        if at == 3 {
            // a frame read again is the same part, and says so is the scan
            let again = model.act(&frame(&code.frame(1))).expect("a frame read again");
            assert_eq!(again.state, "qr.scan");
        }
        let shown = model.act(&frame(&line)).expect("a fragment of Crypto-psbt");
        let (done, total) = model.scan_progress().unwrap_or((0, 0));
        if shown.state == "tx.confirm" {
            whole = true;
            break;
        }
        assert!(total >= code.seq_len() || done <= total, "{done} of {total}");
    }
    assert!(whole, "the fragments of the sequence make the code");
}

/// A frame of another code than the one being read is refused, and nothing of the code
/// changes: a part with another count, a code in one frame, a frame of another form, a
/// plain text. The legacy raises there (`Invalid prefix`, `Checksum mismatch`), and its
/// way ends; the port keeps what it read and the scan goes on.
#[test]
fn a_frame_of_another_code_is_a_conflict_and_nothing_of_the_code_changes() {
    let now = Arc::new(AtomicU64::new(0));
    let (text, _) = example();
    let bytes = base64::engine::general_purpose::STANDARD.decode(text.as_bytes()).unwrap();
    let code = Base64Encoder::new(text.as_bytes(), 24);
    let n = code.len();
    let first = code.part(0);

    let mut model = scanning(&now);
    model.act(&frame(&first)).expect("the first part");
    let others = [
        Base64Encoder::new(text.as_bytes(), 40).part(0),
        LegacyBcurEncoder::new(&bytes, 10_000).full(None).unwrap(),
        CryptoPsbtEncoder::new(&bytes, 10_000).unwrap().frame(0),
        "abandon abandon about".to_string(),
        text.clone(),
    ];
    for other in others {
        let refused = model.act(&frame(&other)).expect_err("of another code");
        assert!(refused.contains("another code"), "{refused}");
        assert_eq!(model.state, "qr.scan");
        assert_eq!(model.scan_progress(), Some((1, n)), "{other}");
    }
    // the code is still the one being read
    for at in 1..n {
        let line = code.part(at);
        let shown = model.act(&frame(&line)).expect("the code goes on");
        assert_eq!(shown.state, if at + 1 == n { "tx.confirm" } else { "qr.scan" });
    }

    // the same from a code of Legacy BC-UR and from the fountain
    let bcur = LegacyBcurEncoder::new(&bytes, 20);
    let mut model = scanning(&now);
    let line = bcur.part(0);
    model.act(&frame(&line)).expect("the first part");
    for other in [first.clone(), "abandon abandon about".to_string()] {
        let refused = model.act(&frame(&other)).expect_err("of another code");
        assert!(refused.contains("another code"), "{refused}");
        assert_eq!(model.scan_progress(), Some((1, bcur.len())));
    }
    let mut model = scanning(&now);
    let fountain = CryptoPsbtEncoder::new(&bytes, 20).unwrap();
    model.act(&frame(&fountain.frame(0))).expect("the first fragment");
    for other in [first, "abandon abandon about".to_string()] {
        let refused = model.act(&frame(&other)).expect_err("of another code");
        assert!(refused.contains("another code"), "{refused}");
        assert_eq!(model.state, "qr.scan");
    }
}

/// A frame read wrong is not a code, and nothing changes: a part whose text is not of a
/// code, a UR of a type the scan does not read, a part that is not a part. An empty frame
/// says nothing.
#[test]
fn a_frame_read_wrong_is_unreadable_and_nothing_changes() {
    let now = Arc::new(AtomicU64::new(0));
    let (text, _) = example();
    let code = Base64Encoder::new(text.as_bytes(), 24);
    let n = code.len();
    let mut model = scanning(&now);
    model.act(&frame(&code.part(0))).expect("the first part");
    let wrong = [
        format!("p1of{n} !!!! not a code"),
        "p1of0 cHNi".to_string(),
        "p2of1 cHNi".to_string(),
        "UR:CRYPTO-HDKEY/LPADAOCF".to_string(),
        "UR:BYTES/1OF2/abcdefghijklmnopqrstuvwxyz/@@@@@@".to_string(),
    ];
    for line in wrong {
        let refused = model.act(&frame(&line)).expect_err("read wrong");
        assert!(refused.contains("not a code"), "{line:?}: {refused}");
        assert_eq!(model.scan_progress(), Some((1, n)), "{line:?}");
    }
    let refused = model.scan_frame("  ").expect_err("nothing to read");
    assert_eq!(refused, Refused::Empty);
    // the code is still the one being read
    let last = code.part(n - 1);
    for at in 1..n - 1 {
        let line = code.part(at);
        let _ = model.act(&frame(&line)).expect("a part is taken");
    }
    assert_eq!(model.act(&frame(&last)).expect("whole").state, "tx.confirm");
}

/// What is beyond what a scan takes is refused before it is read: a frame longer than
/// one, a code with more parts than a scan takes, and a scan that took all its frames.
#[test]
fn what_is_beyond_the_bounds_is_refused() {
    let now = Arc::new(AtomicU64::new(0));
    let (text, _) = example();
    let mut model = scanning(&now);
    let long = "x".repeat(MAX_FRAME_BYTES + 1);
    assert_eq!(model.scan_frame(&long), Err(Refused::TooLong(long.len())));
    assert_eq!(model.scan_progress(), Some((0, 0)), "nothing of it was taken");

    // a code of more parts than a scan takes: each of its parts says so
    let many = Base64Encoder::new(text.as_bytes(), 1);
    assert!(many.len() > MAX_PARTS, "{} parts", many.len());
    for at in 0..3 {
        let line = many.part(at);
        assert_eq!(
            model.scan_frame(&line),
            Err(Refused::TooManyParts(many.len())),
            "part {at}"
        );
    }
    assert_eq!(model.scan_progress(), Some((0, 0)), "nothing of it was kept");

    // the frames: a part read again is taken, and counts. A scan that starts over counts
    // from zero
    model.act(&Action::Click("Cancel".into())).expect("Cancel leaves the scan");
    scan(&mut model);
    let code = Base64Encoder::new(text.as_bytes(), 24);
    model.scan_frame(&code.part(0)).expect("the first part");
    let again = code.part(0);
    for _ in 1..MAX_FRAMES {
        model.scan_frame(&again).expect("read again");
    }
    assert_eq!(model.scan_frame(&again), Err(Refused::Spent));
    assert_eq!(model.scan_progress(), Some((1, code.len())), "what was read stays");

    // the bytes: parts of 4,000 bytes
    let big = "cHNi".to_string() + &base64::engine::general_purpose::STANDARD.encode(vec![7u8; 3_000]);
    let mut model = scanning(&now);
    let big = Base64Encoder::new(big.as_bytes(), 3_000);
    let (mut fed, mut spent) = (0usize, false);
    for _ in 0.. {
        let line = big.part(0);
        fed += line.len();
        match model.scan_frame(&line) {
            Err(Refused::Spent) => {
                spent = true;
                break;
            }
            Err(other) => panic!("{other:?}"),
            Ok(_) => {}
        }
    }
    assert!(spent);
    assert!(fed <= MAX_BYTES + 3_000, "{fed}");
}

/// A code that is not a PSBT is a request as its text is, as from any host: a command of
/// the table is answered with no screen, and what no app knows ends as the alert of the
/// host, with the way back gone.
#[test]
fn a_plain_code_is_a_request_as_its_text_is() {
    let now = Arc::new(AtomicU64::new(0));
    let mut model = scanning(&now);
    let shown = model.act(&frame("fingerprint")).expect("a command of the table");
    assert_eq!(shown.state, "menu.main", "the scan closed on the screen it opened over");
    assert_eq!(model.host_result.as_deref(), Some("73c5da0a"));
    assert_eq!(model.scan_progress(), None);

    let mut model = scanning(&now);
    let shown = model.act(&frame("hello world")).expect("no app knows it");
    assert_eq!(shown.state, "dyn.error");
    assert_eq!(shown.title, "Host error");
    assert!(shown.message.contains("Can't find matching app"), "{}", shown.message);
    let ok = model.act(&Action::Click("OK".into())).expect("the alert closes");
    assert_eq!(ok.state, "menu.main");
}

/// No scan, no frame: on another screen a frame is refused and nothing changes.
#[test]
fn no_scan_open_no_frame_is_taken() {
    let now = Arc::new(AtomicU64::new(0));
    let mut model = on("menu.main", &now);
    assert_eq!(model.scan_frame("abandon abandon about"), Err(Refused::NoScan));
    let refused = model.act(&Action::Scan("p1of2 cHNi".into())).expect_err("no scan");
    assert!(refused.contains("no scan is open"), "{refused}");
    assert_eq!(model.state, "menu.main");
    // and of a scan left by Cancel
    scan(&mut model);
    model.act(&Action::Click("Cancel".into())).expect("Cancel leaves the scan");
    assert_eq!(model.scan_frame("p1of2 cHNi"), Err(Refused::NoScan));
}

/// Which part of the code the alert shows is of the screen, as the time goes, and of no
/// state: the labels of the screen say it, the snapshot does not; the clock steps, and the
/// screen follows.
#[test]
fn the_alert_says_on_its_screen_which_part_of_the_code_it_shows() {
    let now = Arc::new(AtomicU64::new(0));
    let mut model = on("alert.tx_signed", &now);
    let psbt = {
        let mut bytes = b"psbt\xff".to_vec();
        bytes.extend((0..1_500u32).map(|at| at as u8));
        bytes
    };
    model.set_signed_psbt(psbt);
    let total = model.signed_psbt_frame().expect("the code").total;
    assert!(total > 2, "{total} parts");
    let said = |model: &Model| {
        snapshot_widgets(&model.spec, model, &model.snapshot())
            .labels
            .iter()
            .map(|label| label.text.clone())
            .collect::<Vec<_>>()
    };
    let first = [String::from("Transaction is signed!"), format!("Part 1 of {total}."), String::from("Scan it with your wallet")];
    assert_eq!(said(&model), first);
    assert_eq!(model.snapshot().note, "", "the state says nothing of a part");
    now.store(500 * 1_000_000, Ordering::SeqCst);
    assert_eq!(model.signed_psbt_frame().unwrap().part, 2);
    assert_eq!(said(&model)[1], format!("Part 2 of {total}."));
}

#[test]
fn the_alert_answers_in_the_same_format_the_camera_read() {
    let now = Arc::new(AtomicU64::new(0));
    let (text, _) = example();
    let bytes = base64::engine::general_purpose::STANDARD.decode(text.as_bytes()).unwrap();

    // Legacy BCUR in -> Legacy BCUR out
    let mut model = scanning(&now);
    let bcur = LegacyBcurEncoder::new(&bytes, 20);
    for at in 0..bcur.len() {
        model.act(&frame(&bcur.part(at))).expect("part");
    }
    assert_eq!(model.state, "tx.confirm");
    let alert = model.act(&Action::Click("Confirm".into())).expect("confirm");
    assert_eq!(alert.state, "alert.tx_signed");
    let out = model.signed_psbt_frame().expect("frame");
    assert!(out.text.starts_with("UR:BYTES/"), "{}", out.text);
    model.act(&Action::Click("Close".into())).expect("close");

    // Crypto-psbt in -> Crypto-psbt fountain out
    let mut model = scanning(&now);
    let fountain = CryptoPsbtEncoder::new(&bytes, 20).unwrap();
    for at in 0..fountain.seq_len() {
        let shown = model.act(&frame(&fountain.frame(at))).expect("fragment");
        if shown.state == "tx.confirm" {
            break;
        }
    }
    assert_eq!(model.state, "tx.confirm");
    let alert = model.act(&Action::Click("Confirm".into())).expect("confirm");
    assert_eq!(alert.state, "alert.tx_signed");
    let f0 = model.signed_psbt_frame().expect("frame 0");
    assert!(f0.text.starts_with("UR:CRYPTO-PSBT/"), "{}", f0.text);
    now.store(500 * 1_000_000, Ordering::SeqCst);
    let f1 = model.signed_psbt_frame().expect("frame 1");
    assert!(f1.text.starts_with("UR:CRYPTO-PSBT/"), "{}", f1.text);
    if f0.total > 1 {
        assert_ne!(f0.text, f1.text);
    }
    model.act(&Action::Click("Close".into())).expect("close");
    assert!(!model.has_signed_psbt());

    // Cancel at review leaves no code and returns to main menu
    let mut model = scanning(&now);
    let one = LegacyBcurEncoder::new(&bytes, 10_000).full(None).expect("one code");
    assert_eq!(model.act(&frame(&one)).expect("whole").state, "tx.confirm");
    let back = model.act(&Action::Click("Cancel".into())).expect("cancel");
    assert_eq!(back.state, "menu.main");
    assert!(!model.in_host_request());
    assert!(!model.has_signed_psbt());
    assert_eq!(model.host_result.as_deref(), Some("error: User cancelled"));
}
