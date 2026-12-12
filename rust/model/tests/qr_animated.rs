//! The code of a signed transaction on `alert.tx_signed`: in the form the menu of the legacy
//! gives it, and the frames of it as the clock goes. Held to the frames the legacy made
//! (`rust/qr-encode/tests/support/legacy_frames.rs`: the atlas of 2026-12-10, and the
//! encoder classes of the legacy run as they are), as the encoders are in the tests of
//! `specte-qr-encode`.

use std::collections::BTreeMap;
use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};

use specte_model::{Action, Clock, Model, ScreenWidgets, Spec, Var, snapshot_widgets};

mod legacy {
    include!("../../qr-encode/tests/support/legacy_frames.rs");
}

/// A clock a test sets: it says what it was told, and moves only when told.
struct Set(Arc<AtomicU64>);

impl Clock for Set {
    fn now_ns(&mut self) -> u64 {
        self.0.load(Ordering::SeqCst)
    }
}

/// A model on `state`, its `payload` saying what the card saved, with a clock the test sets.
fn on(state: &str, payload: &str, now: &Arc<AtomicU64>) -> Model {
    let vars = BTreeMap::from([("payload".to_string(), Var::Str(payload.to_string()))]);
    Model::with_clock(Spec::load(), state, vars, Box::new(Set(now.clone())))
}

/// The clock of the model says `ms` milliseconds.
fn at(now: &Arc<AtomicU64>, ms: u64) {
    now.store(ms * 1_000_000, Ordering::SeqCst);
}

fn unhex(text: &str) -> Vec<u8> {
    text.as_bytes()
        .chunks(2)
        .map(|pair| {
            u8::from_str_radix(std::str::from_utf8(pair).unwrap(), 16)
                .expect("a byte is two hex digits")
        })
        .collect()
}

/// The model where the user said the card should show what it saved as a code and took
/// `entry` on the menu of the forms: on `alert.tx_signed`, with the clock where it was.
fn shown_in(entry: &str, psbt: &[u8], now: &Arc<AtomicU64>) -> Model {
    let mut model = on("prompt.sd_saved", legacy::TEXT, now);
    model.set_signed_psbt(psbt.to_vec());
    assert_eq!(
        model.act(&Action::Click("Confirm".into())).unwrap().state,
        "menu.sd_qr_format"
    );
    assert_eq!(
        model.act(&Action::Click(entry.into())).unwrap().state,
        "alert.tx_signed"
    );
    model
}

/// What the screen says, from the top: where each label stands, how high, and what it says.
fn lines(vm: &ScreenWidgets) -> Vec<(i64, i64, &str)> {
    vm.labels
        .iter()
        .map(|l| (l.y, l.h, l.text.as_str()))
        .collect()
}

/// The buttons of the screen, from the top.
fn pressed(vm: &ScreenWidgets) -> Vec<&str> {
    vm.buttons.iter().map(|b| b.text.as_str()).collect()
}

/// What the card saved decides what its prompt offers, as the card host of the legacy reads
/// it (`_show_qr`, src/hosts/sd.py:154-169): a PSBT the menu of the forms, whose entries
/// are the legacy's, anything else the code of it in Text at once.
#[test]
fn a_psbt_on_the_card_leads_to_the_menu_of_forms_and_anything_else_to_the_code() {
    let now = Arc::new(AtomicU64::new(0));
    for payload in [
        legacy::TEXT,
        "psbt data of the card",
        "cHNl data of the card",
        "pset data",
    ] {
        let mut model = on("prompt.sd_saved", payload, &now);
        assert_eq!(model.snapshot().title, "Success!");
        let shown = model.act(&Action::Click("Confirm".into())).unwrap();
        assert_eq!(shown.state, "menu.sd_qr_format", "{payload:?}");
        assert_eq!(shown.title, "What format to use?");
        let entries: Vec<(&str, Option<i64>)> = shown
            .buttons
            .iter()
            .map(|b| (b.text.as_str(), b.value.as_ref().and_then(|v| v.as_i64())))
            .collect();
        assert_eq!(
            entries,
            [
                ("Text", Some(1)),
                ("Crypto-psbt", Some(2)),
                ("Legacy BCUR", Some(3))
            ]
        );
    }
    for payload in ["a note of the card", "cHNk data: base64 of something else"] {
        let mut model = on("prompt.sd_saved", payload, &now);
        let shown = model.act(&Action::Click("Confirm".into())).unwrap();
        assert_eq!(shown.state, "alert.tx_signed", "{payload:?}");
    }
}

/// The three transactions the atlas signed from the card, in the form chosen on the menu,
/// against the frames the atlas has of them: one code in Text and in Legacy BCUR, and the
/// fountain of Crypto-psbt, whose first frame the atlas read. And the screen as the
/// template has it: the title, the code, the message, Close.
#[test]
fn the_alert_shows_the_signed_transaction_as_the_legacy_did_in_three_forms() {
    let now = Arc::new(AtomicU64::new(0));
    let cases = [
        ("Text", legacy::TEXT_PSBT_HEX, legacy::TEXT, 1),
        ("Crypto-psbt", legacy::CRYPTO_PSBT_HEX, legacy::CRYPTO[0], 2),
        ("Legacy BCUR", legacy::BCUR_PSBT_HEX, legacy::BCUR, 1),
    ];
    for (entry, psbt, code, total) in cases {
        let model = shown_in(entry, &unhex(psbt), &now);
        let frame = model.signed_psbt_frame().expect("the alert shows the code");
        assert_eq!(frame.text, code, "{entry}");
        assert_eq!(
            (frame.note.as_str(), frame.part, frame.total),
            ("", 1, total),
            "{entry}"
        );

        let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
        assert_eq!(
            lines(&vm),
            [
                (20, 31, "Transaction is signed!"),
                (450, 0, "Scan it with your wallet")
            ],
            "{entry}"
        );
        assert_eq!(pressed(&vm), ["Close"], "{entry}");
        assert_eq!(
            (vm.qrs.len(), vm.qrs[0].y, vm.qrs[0].h),
            (1, 80, 350),
            "{entry}"
        );
        assert_eq!(vm.qrs[0].text, code, "{entry}");
        assert_eq!(vm.qrs[0].payload, code.as_bytes(), "{entry}");
        assert!(
            vm.qrs[0].n > 0 && vm.qrs[0].modules.len() == vm.qrs[0].n * vm.qrs[0].n,
            "{entry}"
        );
    }
}

/// The fountain of Crypto-psbt counts on (`is_infinite`): the ten frames the atlas read
/// from the panel of the legacy are the frames of the ticks of their sequence, with no
/// note, and past the length of a sequence it is not starting over.
#[test]
fn the_fountain_of_crypto_psbt_counts_on() {
    let now = Arc::new(AtomicU64::new(0));
    let model = shown_in("Crypto-psbt", &unhex(legacy::CRYPTO_PSBT_HEX), &now);
    for (seq, frame) in legacy::DECODED {
        let number: usize = seq.split('-').next().unwrap().parse().unwrap();
        at(&now, (number as u64) * 500 - 1);
        let shown = model.signed_psbt_frame().unwrap();
        assert_eq!(shown.text, frame, "the frame the atlas read, {seq}");
        assert_eq!(
            (shown.note.as_str(), shown.part, shown.total),
            ("", number, 2),
            "{seq}"
        );
    }

    // the PSBT no code holds: a sequence of four, and twelve frames of it
    at(&now, 0);
    let model = shown_in("Crypto-psbt", &unhex(legacy::LONG_PSBT_HEX), &now);
    for (tick, frame) in legacy::LONG_CRYPTO.iter().enumerate() {
        at(&now, tick as u64 * 500 + 499);
        let shown = model.signed_psbt_frame().unwrap();
        assert_eq!(shown.text, *frame, "tick {tick}");
        assert_eq!(
            (shown.note.as_str(), shown.part, shown.total),
            ("", tick + 1, 4),
            "tick {tick}"
        );
    }
}

/// A code of parts follows the clock: a part every [`DEFAULT_RATE_MS`] from the moment the
/// alert was entered, each part once and then from the first, as `animate` shows them
/// (src/gui/components/qrcode.py:26,145-153). The time before the alert was entered counts
/// for nothing. Against every part the encoder classes of the legacy make of the PSBT.
#[test]
fn the_parts_follow_the_clock_every_half_second_and_start_over() {
    let now = Arc::new(AtomicU64::new(0));
    for (entry, parts) in [
        ("Text", &legacy::LONG_TEXT[..]),
        ("Legacy BCUR", &legacy::LONG_BCUR[..]),
    ] {
        let mut model = on("prompt.sd_saved", legacy::TEXT, &now);
        model.set_signed_psbt(unhex(legacy::LONG_PSBT_HEX));
        at(&now, 60_000);
        assert_eq!(
            model.act(&Action::Click("Confirm".into())).unwrap().state,
            "menu.sd_qr_format"
        );
        at(&now, 90_000);
        assert_eq!(
            model.act(&Action::Click(entry.into())).unwrap().state,
            "alert.tx_signed"
        );

        let n = parts.len();
        // the last millisecond of every tick, twice around
        for tick in 0..2 * n {
            at(&now, 90_000 + tick as u64 * 500 + 499);
            let frame = model.signed_psbt_frame().unwrap();
            let part = tick % n + 1;
            assert_eq!(frame.text, parts[part - 1], "{entry}, tick {tick}");
            assert_eq!(
                frame.note,
                format!("Part {part} of {n}."),
                "{entry}, tick {tick}"
            );
            assert_eq!((frame.part, frame.total), (part, n), "{entry}, tick {tick}");
        }
        // the first millisecond of the next tick is the next part
        at(&now, 90_000 + 500);
        assert_eq!(model.signed_psbt_frame().unwrap().part, 2, "{entry}");
    }
}

/// The screen says which part it shows, under the title, and the code stands under that;
/// the button stays where it was. The snapshot of the state is as it was: the part is of
/// the screen, as the time goes, and of no state.
#[test]
fn the_screen_says_which_part_it_shows() {
    let now = Arc::new(AtomicU64::new(0));
    let model = shown_in("Text", &unhex(legacy::LONG_PSBT_HEX), &now);
    at(&now, 500);
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(
        lines(&vm),
        [
            (20, 31, "Transaction is signed!"),
            (56, 18, "Part 2 of 4."),
            (473, 0, "Scan it with your wallet")
        ]
    );
    assert_eq!(vm.qrs[0].text, legacy::LONG_TEXT[1]);
    assert_eq!(
        (vm.qrs[0].x, vm.qrs[0].y, vm.qrs[0].w, vm.qrs[0].h),
        (65, 103, 350, 350)
    );
    assert_eq!(pressed(&vm), ["Close"]);
    let snap = model.snapshot();
    assert_eq!((snap.note.as_str(), snap.labels.len()), ("", 0));
    let before_the_note = shown_in("Text", &unhex(legacy::TEXT_PSBT_HEX), &now);
    assert_eq!(
        lines(&snapshot_widgets(
            &before_the_note.spec,
            &before_the_note,
            &before_the_note.snapshot()
        ))
        .len(),
        2
    );
}

/// The same time gives the same frame, asked once or again.
#[test]
fn the_same_time_gives_the_same_frame() {
    let now = Arc::new(AtomicU64::new(0));
    let model = shown_in("Text", &unhex(legacy::LONG_PSBT_HEX), &now);
    at(&now, 1_234);
    let first = model.signed_psbt_frame().unwrap();
    assert_eq!(model.signed_psbt_frame(), Some(first.clone()));
    assert_eq!((first.part, first.text.as_str()), (3, legacy::LONG_TEXT[2]));
}

/// A clock that stands behind the moment the alert was entered counts nothing: the first
/// part, as at the first moment.
#[test]
fn a_clock_behind_the_opening_shows_the_first_part() {
    let now = Arc::new(AtomicU64::new(0));
    at(&now, 10_000);
    let model = shown_in("Text", &unhex(legacy::LONG_PSBT_HEX), &now);
    at(&now, 4_000);
    assert_eq!(model.signed_psbt_frame().unwrap().part, 1);
}

/// The transaction is let go of with the alert, and the form is the one the next code
/// starts from; handed to an alert already open, it is shown at once. The prompt the user
/// backs out of lets go of it too.
#[test]
fn the_transaction_is_let_go_of_with_the_alert() {
    let now = Arc::new(AtomicU64::new(0));
    let mut model = shown_in("Legacy BCUR", &unhex(legacy::BCUR_PSBT_HEX), &now);
    assert!(model.has_signed_psbt());
    // closed: nothing is under the alert (the model started on the prompt), and a pop of
    // nothing goes to the main menu
    assert_eq!(
        model.act(&Action::Click("Close".into())).unwrap().state,
        "menu.main"
    );
    assert!(
        !model.has_signed_psbt(),
        "closed: the transaction is nobody's"
    );
    assert_eq!(model.signed_psbt_frame(), None);

    let mut model = on("prompt.sd_saved", legacy::TEXT, &now);
    model.set_signed_psbt(unhex(legacy::BCUR_PSBT_HEX));
    assert_eq!(
        model.act(&Action::Click("Cancel".into())).unwrap().state,
        "menu.main"
    );
    assert!(
        !model.has_signed_psbt(),
        "backed out: the transaction is nobody's"
    );

    // no menu on the way this time: the form is Text, where the legacy starts
    let mut model = on("prompt.sd_saved", "a note of the card", &now);
    model.set_signed_psbt(unhex(legacy::TEXT_PSBT_HEX));
    assert_eq!(
        model.act(&Action::Click("Confirm".into())).unwrap().state,
        "alert.tx_signed"
    );
    assert_eq!(model.signed_psbt_frame().unwrap().text, legacy::TEXT);

    // handed nothing: as let go of
    model.set_signed_psbt(Vec::new());
    assert!(!model.has_signed_psbt());
    assert_eq!(model.signed_psbt_frame(), None);

    // handed to an alert that is open already: shown at once, in Text as no menu said else
    let mut model = on("alert.tx_signed", "", &now);
    assert_eq!(model.signed_psbt_frame(), None);
    model.set_signed_psbt(unhex(legacy::TEXT_PSBT_HEX));
    assert_eq!(model.signed_psbt_frame().unwrap().text, legacy::TEXT);
}

/// Over USB the answer is the PSBT itself and no code is made: the request is answered and
/// closed as it was, and while its alert stands it shows none.
#[test]
fn over_usb_no_code_is_made() {
    let now = Arc::new(AtomicU64::new(0));
    let mut model = on("menu.main", "", &now);
    model.host("sign psbt-a", Some("Confirm")).expect("signed");
    assert!(!model.has_signed_psbt());
    assert_eq!(model.state, "menu.main");

    let mut model = on("menu.main", "", &now);
    assert!(model.host_begin("sign psbt-a").is_some());
    assert_eq!(
        model.act(&Action::Click("Confirm".into())).unwrap().state,
        "alert.tx_signed"
    );
    assert!(model.in_host_request());
    assert_eq!(model.signed_psbt_frame(), None);
    // the alert as it was with no code given: the title alone (the row stops where the
    // code of the state is not there), and Close takes the user back all the same
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert!(vm.qrs.is_empty() && vm.buttons.is_empty());
    assert_eq!(lines(&vm), [(20, 31, "Transaction is signed!")]);
    assert_eq!(
        model.act(&Action::Click("Close".into())).unwrap().state,
        "menu.main"
    );
    assert!(!model.in_host_request());
    assert!(!model.has_signed_psbt());
}

/// An alert no transaction was handed to is as it was: no code, where the state has none;
/// the code the state was given, where it has one. Handed a transaction, its code is the one
/// the screen shows.
#[test]
fn an_alert_no_transaction_was_handed_to_is_as_it_was() {
    let now = Arc::new(AtomicU64::new(0));
    let bare = on("alert.tx_signed", "", &now);
    assert_eq!(bare.signed_psbt_frame(), None);
    let vm = snapshot_widgets(&bare.spec, &bare, &bare.snapshot());
    assert_eq!(lines(&vm), [(20, 31, "Transaction is signed!")]);
    assert!(vm.qrs.is_empty() && vm.buttons.is_empty());

    let mut given = on("alert.tx_signed", "", &now);
    given.vars.insert(
        "qr_message".to_string(),
        Var::Str("a code of the state".to_string()),
    );
    let vm = snapshot_widgets(&given.spec, &given, &given.snapshot());
    assert_eq!(vm.qrs[0].text, "a code of the state");
    assert_eq!(
        lines(&vm),
        [
            (20, 31, "Transaction is signed!"),
            (450, 0, "Scan it with your wallet")
        ]
    );
    assert_eq!(pressed(&vm), ["Close"]);

    given.set_signed_psbt(unhex(legacy::TEXT_PSBT_HEX));
    let vm = snapshot_widgets(&given.spec, &given, &given.snapshot());
    assert_eq!(vm.qrs[0].text, legacy::TEXT);
}

#[test]
fn large_forward_and_backward_clock_jumps_do_not_stall_and_stay_decodable() {
    let now = Arc::new(AtomicU64::new(1_000_000_000));
    let psbt = unhex(legacy::LONG_PSBT_HEX);
    for entry in ["Text", "Legacy BCUR", "Crypto-psbt"] {
        at(&now, 1_000);
        let model = shown_in(entry, &psbt, &now);

        at(&now, 0);
        let back = model.signed_psbt_frame().expect("backward jump frame");
        assert!(!back.text.is_empty(), "{entry}");

        let ten_years_ms: u64 = 10 * 365 * 24 * 60 * 60 * 1_000;
        at(&now, ten_years_ms);
        let mut decoder = specte_qr_encode::PsbtQrDecoder::new();
        let mut decoded = None;
        for step in 0..24u64 {
            at(&now, ten_years_ms + step * 500);
            let frame = model.signed_psbt_frame().expect("post-jump frame");
            if let Some(bytes) = decoder.receive(&frame.text).unwrap() {
                decoded = Some(bytes);
                break;
            }
        }
        assert_eq!(decoded, Some(psbt.clone()), "{entry} after 10-year jump");

        now.store(u64::MAX, Ordering::SeqCst);
        let at_max = model.signed_psbt_frame().expect("u64::MAX frame");
        assert!(!at_max.text.is_empty(), "{entry} at u64::MAX");
    }
}
