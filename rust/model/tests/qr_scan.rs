//! The camera as a host: a code the scanner reads becomes the request of the host, and
//! the signed transaction goes back as a code (#294; `qrhost` in the crate; the legacy:
//! `QRHost`, src/hosts/qr.py, and the main menu that calls it, src/specter.py:379-387).
//!
//! The frames are the ones the legacy made (`rust/qr-encode/tests/support/legacy_frames.rs`:
//! the atlas of 2026-12-10, and the encoder classes of the legacy run as they are), and
//! what the wallet is asked to read is the transaction the legacy decoded from them. The
//! wallet is the recorded answers of the spec with one read of a PSBT in front of them:
//! what is signed is the answer the spec records for the `sign` example, and what the
//! wallet read is what the code said. What is the model's own is checked here: the screen
//! of the scan, a code read whole in the three forms opening the review as `sign` does,
//! the parts of a code read as they come, the answer as a code in the form that came in,
//! the lines of the legacy for what it refuses, that the device recovers, why a frame was
//! not taken, and what a scan takes at most (#299, carried onto this host).

use std::collections::BTreeMap;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};

use base64::Engine as _;
use specte_model::*;
use specte_qr_encode::{
    Base64Encoder, CryptoPsbtEncoder, LegacyBcurEncoder, PsbtQrDecoder, QrFormat,
    DEFAULT_MAX_PAYLOAD_BYTES,
};

mod legacy {
    include!("../../qr-encode/tests/support/legacy_frames.rs");
}

const SCAN: &str = "Scan QR code";
const CANCEL: &str = "Cancel";
const CONFIRM: &str = "Confirm";
const CLOSE: &str = "Close";
const MAIN: &str = "menu.main";

/// A clock a test sets: it says what it was told, and moves only when told.
struct Set(Arc<AtomicU64>);

impl Clock for Set {
    fn now_ns(&mut self) -> u64 {
        self.0.load(Ordering::SeqCst)
    }
}

/// The recorded answers of the spec, with what the tests decide in front: what the wallet
/// read in a PSBT, what it signs, and what it was asked to sign them with.
struct Wallet {
    recorded: VectorCrypto,
    signature: Result<String, String>,
    reads: Arc<Mutex<Vec<String>>>,
    confirmed: Arc<Mutex<Vec<[u8; 32]>>>,
}

impl Wallet {
    fn new(spec: &Spec, signature: Result<String, String>) -> Wallet {
        Wallet {
            recorded: VectorCrypto::new(spec),
            signature,
            reads: Arc::default(),
            confirmed: Arc::default(),
        }
    }
}

impl Crypto for Wallet {
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        self.recorded.answer(command, args, network)
    }
    fn sign_message(&self, request: &str, network: &str) -> Result<String, String> {
        self.recorded.sign_message(request, network)
    }
    fn show_message(&self, request: &str, network: &str) -> Result<ShownMessage, String> {
        self.recorded.show_message(request, network)
    }
    fn wallet_address(
        &self,
        wallet: &str,
        index: u32,
        branch: u32,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.recorded.wallet_address(wallet, index, branch, network)
    }
    fn show_address(
        &self,
        command: &str,
        args: &str,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.recorded.show_address(command, args, network)
    }
    fn slip77(&self) -> Result<String, String> {
        self.recorded.slip77()
    }
    fn check_wallet(&self, name: &str, descriptor: &str) -> Result<bool, String> {
        self.recorded.check_wallet(name, descriptor)
    }
    fn add_wallet(&mut self, _name: &str, _descriptor: &str) -> Result<(), String> {
        Ok(())
    }
    fn rename_wallet(&mut self, _from: &str, _to: &str) {}
    fn remove_wallet(&mut self, _name: &str) {}
    fn generate(&mut self, words: usize) -> Result<String, String> {
        self.recorded.generate(words)
    }
    fn phrase(&self) -> Result<String, String> {
        self.recorded.phrase()
    }
    fn load_mnemonic(&mut self, _words: &str) -> Result<(), String> {
        Ok(())
    }
    fn set_passphrase(&mut self, _passphrase: &str) -> Result<bool, String> {
        Ok(false)
    }
    fn mnemonic_is_valid(&self, words: &str) -> bool {
        self.recorded.mnemonic_is_valid(words)
    }
    fn load_kept(&mut self, _from: &str) -> Result<(), String> {
        Ok(())
    }
    fn unload(&mut self) {}
    fn lock(&mut self) {}
    fn unlock(&mut self) {}
    fn is_locked(&self) -> bool {
        false
    }
    fn review(&mut self, psbt: &str, _network: &str) -> Result<Review, String> {
        self.reads.lock().expect("the reads").push(psbt.to_string());
        Ok(Review {
            inputs: 1,
            ..Review::default()
        })
    }
    fn sign(&mut self, _sighash: Sighash, confirmed: [u8; 32]) -> Result<String, String> {
        self.confirmed
            .lock()
            .expect("the confirmations")
            .push(confirmed);
        self.signature.clone()
    }
    fn cancel(&mut self) {}
}

/// The `example` of a command of the spec: its request and the answer recorded for it.
fn example(spec: &Spec, id: &str) -> (String, String) {
    let example = &spec.commands[id]["example"];
    (
        example["request"].as_str().expect("a request").to_string(),
        example["response"]
            .as_str()
            .expect("a response")
            .to_string(),
    )
}

/// The model on a state with the wallet behind it, as a device without a PIN on regtest
/// whose key is loaded, and a clock the test sets.
fn model_on(state: &str, wallet: Wallet, now: &Arc<AtomicU64>) -> Model {
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("mnemonic_loaded".to_string(), Var::Bool(true));
    vars.insert("wallets".to_string(), Var::List(vec!["Default".into()]));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    Model::with_crypto(
        Spec::load(),
        state,
        vars,
        Box::new(Set(now.clone())),
        Box::new(wallet),
    )
}

/// A device on its main menu with a scan open, and what its wallet was asked.
struct Device {
    model: Model,
    now: Arc<AtomicU64>,
    reads: Arc<Mutex<Vec<String>>>,
    confirmed: Arc<Mutex<Vec<[u8; 32]>>>,
}

impl Device {
    /// The clock of the model says `ms` milliseconds.
    fn at(&mut self, ms: u64) {
        self.now.store(ms * 1_000_000, Ordering::SeqCst);
    }
    fn read(&self) -> Vec<String> {
        self.reads.lock().expect("the reads").clone()
    }
    fn click(&mut self, label: &str) -> Snapshot {
        self.model
            .act(&Action::Click(label.into()))
            .expect("the click has a row")
    }
    /// What the alert of an error says: its state, its title and its message.
    fn said(snap: &Snapshot) -> (String, String, String) {
        (snap.state.clone(), snap.title.clone(), snap.message.clone())
    }
}

/// A device on its main menu with a scan open, a wallet that signs `signature`.
fn scanning(signature: Result<String, String>) -> Device {
    let spec = Spec::load();
    let wallet = Wallet::new(&spec, signature);
    let (reads, confirmed) = (wallet.reads.clone(), wallet.confirmed.clone());
    let now = Arc::new(AtomicU64::new(0));
    let mut model = model_on(MAIN, wallet, &now);
    let scan = model
        .act(&Action::Click(SCAN.into()))
        .expect("the scan opens");
    assert_eq!(scan.state, "qr.scan");
    Device {
        model,
        now,
        reads,
        confirmed,
    }
}

fn unhex(text: &str) -> Vec<u8> {
    text.as_bytes()
        .chunks(2)
        .map(|pair| {
            u8::from_str_radix(std::str::from_utf8(pair).expect("hex"), 16)
                .expect("a byte is two hex digits")
        })
        .collect()
}

fn b64(bytes: &[u8]) -> String {
    base64::engine::general_purpose::STANDARD.encode(bytes)
}

/// The marks of the screen of a scan for the parts of a code (`set_progress`,
/// src/gui/screens/progress.py): one per part, green where it is read.
fn marks(parts: &[bool]) -> String {
    const READ: &str = "#00F100 \u{F00C}# ";
    const MISSING: &str = "#FF9A00 \u{F00D}# ";
    parts
        .iter()
        .map(|&there| if there { READ } else { MISSING })
        .collect::<Vec<_>>()
        .join(" ")
}

/// The code of the signed transaction on `alert.tx_signed`, read back frame by frame as
/// the clock of the model moves: what it decodes to, and in what form.
fn read_back(device: &mut Device) -> (Vec<u8>, QrFormat) {
    let mut decoder = PsbtQrDecoder::new();
    let mut ms = 0;
    let (bytes, format) = loop {
        device.at(ms);
        let frame = device
            .model
            .signed_psbt_frame()
            .expect("the alert shows a code")
            .text;
        if let Some(bytes) = decoder.receive(&frame).expect("a frame of a code") {
            break (bytes, decoder.format().expect("the decoder says the form"));
        }
        ms += specte_qr_encode::DEFAULT_RATE_MS as u64;
        assert!(ms < 60_000, "the code is never whole");
    };
    (bytes, format)
}

#[test]
fn the_scan_opens_over_the_main_menu_as_the_legacy_opens_it() {
    // `show_progress(self, "Scanning...", "Point scanner to the QR code")`
    // (src/hosts/qr.py:1064-1066) over the menu, with its Cancel (`Progress`, button
    // "Cancel", src/gui/specter.py:47-54); the Cancel is `host.abort` (src/gui/specter.py:54)
    let mut d = scanning(Ok(String::new()));
    let scan = d.model.snapshot();
    assert_eq!(scan.title, "Scanning...");
    assert_eq!(scan.message, "Point scanner to the QR code");
    assert_eq!(
        scan.buttons
            .iter()
            .map(|b| b.text.as_str())
            .collect::<Vec<_>>(),
        [CANCEL]
    );
    assert!(scan.popup, "the screen of the scan is over the menu");
    assert_eq!(d.model.stack, [MAIN]);
    assert_eq!(d.click(CANCEL).state, MAIN);
    assert!(d.read().is_empty(), "nothing was read");
}

#[test]
fn a_code_in_one_frame_is_the_request_as_it_is_and_opens_the_review_as_sign_does() {
    // one code that is not in parts ends the scan as it is (`update`,
    // src/hosts/qr.py:821-855), and the main menu hands it to its apps as any request
    // (src/specter.py:385): here in Text
    let now = Arc::new(AtomicU64::new(0));
    let mut d = scanning(Ok(String::new()));
    let review = d.model.scan_frame(legacy::TEXT).expect("the code is read");
    assert_eq!(review.state, "tx.confirm");
    assert_eq!(
        d.read(),
        [legacy::TEXT],
        "what the wallet read is the code as it came"
    );
    // the screens of a request the camera brought are screens, not popups
    // (`process_host_request(stream, popup=False)`, src/specter.py:385)
    assert!(!review.popup);
    assert_eq!(
        d.model.stack,
        [MAIN],
        "the review opens over the menu the scan was opened from"
    );

    // the review is the one `sign` opens over USB, screen for screen
    let mut usb = model_on(MAIN, Wallet::new(&Spec::load(), Ok(String::new())), &now);
    let over_usb = usb
        .host_begin(&format!("sign {}", legacy::TEXT))
        .expect("the review opens");
    assert_eq!(review.title, over_usb.title);
    assert_eq!(review.message, over_usb.message);
    assert_eq!(review.labels, over_usb.labels);
    assert_eq!(
        review
            .buttons
            .iter()
            .map(|b| b.text.as_str())
            .collect::<Vec<_>>(),
        over_usb
            .buttons
            .iter()
            .map(|b| b.text.as_str())
            .collect::<Vec<_>>()
    );

    // a cancel on the review is a user who backed out: the menu again, nothing signed
    assert_eq!(d.click(CANCEL).state, MAIN);
    assert!(d.confirmed.lock().expect("the confirmations").is_empty());

    // one code in Legacy BC-UR is read whole: the PSBT the legacy's decoder gave
    let mut d = scanning(Ok(String::new()));
    let review = d.model.scan_frame(legacy::BCUR).expect("the code is read");
    assert_eq!(review.state, "tx.confirm");
    assert_eq!(d.read(), [b64(&unhex(legacy::BCUR_PSBT_HEX))]);
    assert_eq!(d.click(CANCEL).state, MAIN);

    // two fragments of a fountain: the first is a part, the second reads the code whole
    let mut d = scanning(Ok(String::new()));
    let part = d
        .model
        .scan_frame(legacy::CRYPTO[0])
        .expect("the frame is read");
    assert_eq!(part.state, "qr.scan", "the scan goes on");
    assert_eq!(part.labels, ["50%"], "a fountain shows how far it is");
    assert!(d.read().is_empty(), "nothing is read of a part");
    let review = d
        .model
        .scan_frame(legacy::CRYPTO[1])
        .expect("the frame is read");
    assert_eq!(review.state, "tx.confirm");
    assert_eq!(d.read(), [b64(&unhex(legacy::CRYPTO_PSBT_HEX))]);
}

#[test]
fn the_parts_of_a_code_are_read_as_they_come_and_the_screen_says_how_far_they_are() {
    let whole = b64(&unhex(legacy::LONG_PSBT_HEX));
    let no = false;

    // Text: a part out of turn, one twice, then the rest (`process_normal`)
    let mut d = scanning(Ok(String::new()));
    for (frame, parts) in [
        (legacy::LONG_TEXT[2], vec![no, no, true, no]),
        (legacy::LONG_TEXT[0], vec![true, no, true, no]),
        (legacy::LONG_TEXT[0], vec![true, no, true, no]),
        (legacy::LONG_TEXT[3], vec![true, no, true, true]),
    ] {
        let snap = d.model.scan_frame(frame).expect("the part is read");
        assert_eq!(snap.state, "qr.scan");
        assert_eq!(snap.title, "Scanning...", "the screen of the scan stays");
        assert_eq!(snap.labels, [marks(&parts)], "{frame}");
        assert!(d.read().is_empty(), "a part is not read by the wallet");
    }
    let review = d
        .model
        .scan_frame(legacy::LONG_TEXT[1])
        .expect("the part is read");
    assert_eq!(review.state, "tx.confirm");
    assert_eq!(d.read(), [whole.clone()]);

    // Legacy BC-UR, backwards (`process_bcur`)
    let mut d = scanning(Ok(String::new()));
    let mut parts = vec![no; 6];
    for (at, frame) in legacy::LONG_BCUR.iter().enumerate().rev() {
        parts[at] = true;
        let snap = d.model.scan_frame(frame).expect("the part is read");
        if at > 0 {
            assert_eq!(snap.state, "qr.scan");
            assert_eq!(snap.labels, [marks(&parts)]);
        }
    }
    assert_eq!(d.model.state, "tx.confirm");
    assert_eq!(d.read(), [whole.clone()]);

    // Crypto-psbt: the fountain of the atlas, its frames one at a time (`process_bcur2`)
    let mut d = scanning(Ok(String::new()));
    let mut read = false;
    for frame in legacy::LONG_CRYPTO {
        let snap = d.model.scan_frame(frame).expect("the frame is read");
        if snap.state == "tx.confirm" {
            read = true;
            break;
        }
        assert!(
            snap.labels.iter().all(|l| l.ends_with('%')),
            "a fountain shows a share: {:?}",
            snap.labels
        );
    }
    assert!(read, "the fountain reads the code whole");
    assert_eq!(d.read(), [whole]);
}

#[test]
fn the_signed_transaction_is_shown_as_a_code_in_the_form_that_came_in() {
    // `send_data` picks the encoder by the form the request came in (src/hosts/qr.py:1091-1099)
    let signature = example(&Spec::load(), "sign").1;
    for (form, frames) in [
        (QrFormat::Text, vec![legacy::TEXT.to_string()]),
        (QrFormat::LegacyBcur, vec![legacy::BCUR.to_string()]),
        (
            QrFormat::CryptoPsbt,
            legacy::CRYPTO[..2].iter().map(|f| f.to_string()).collect(),
        ),
    ] {
        let mut d = scanning(Ok(signature.clone()));
        for frame in &frames {
            d.model
                .scan_frame(frame)
                .unwrap_or_else(|refused| panic!("{form:?}: {refused}"));
        }
        assert_eq!(d.model.state, "tx.confirm", "{form:?}");
        let alert = d.click(CONFIRM);
        assert_eq!(alert.state, "alert.tx_signed", "{form:?}");
        // the meta the wallets app gives (src/apps/wallets/manager.py:220)
        assert_eq!(alert.title, "Transaction is signed!");
        assert_eq!(alert.message, "Scan it with your wallet");
        assert_eq!(
            alert
                .buttons
                .iter()
                .map(|b| b.text.as_str())
                .collect::<Vec<_>>(),
            [CLOSE]
        );
        assert!(d.model.has_signed_psbt(), "{form:?}");
        assert_eq!(
            d.confirmed.lock().expect("the confirmations").len(),
            1,
            "signed once, with the review's confirmation"
        );

        // the code is the signed transaction, in the form that came in
        let (bytes, shown_in) = read_back(&mut d);
        assert_eq!(shown_in, form);
        assert_eq!(
            bytes,
            base64::engine::general_purpose::STANDARD
                .decode(&signature)
                .expect("the answer is a PSBT in base64"),
            "{form:?}"
        );

        // the alert is let go of and the menu is back: the code is nobody's any more
        assert_eq!(d.click(CLOSE).state, MAIN);
        assert!(!d.model.has_signed_psbt());
    }
}

#[test]
fn a_wallet_that_refuses_to_sign_is_the_alert_of_the_host() {
    // an error of an app is `HostError` (`process_host_request`, src/specter.py:385), and
    // the legacy shows the name of its class and the message alone (src/errors.py)
    let mut d = scanning(Err(String::from("error: Not enough keys to sign")));
    d.model.scan_frame(legacy::TEXT).expect("the code is read");
    let alert = d.click(CONFIRM);
    assert_eq!(
        Device::said(&alert),
        (
            "error".into(),
            "Host error".into(),
            "Not enough keys to sign".into()
        )
    );
    assert!(!d.model.has_signed_psbt(), "no code is made of a refusal");
    assert_eq!(d.click("OK").state, MAIN);
}

#[test]
fn a_code_no_app_knows_is_the_alert_of_the_host_with_the_line_of_the_legacy() {
    // the code is the request as it is, and no app knows it nor does it make a key
    // (`maybe_import_mnemonic`, src/specter.py:650-677): the alert shows what is left of
    // the code after the first 240 bytes, nothing here (src/specter.py:707, #176)
    let mut d = scanning(Ok(String::new()));
    let alert = d.model.scan_frame("hello world").expect("the code is read");
    assert_eq!(
        Device::said(&alert),
        (
            "error".into(),
            "Host error".into(),
            "Can't find matching app for this request:\n\n b''".into()
        )
    );
    // the device recovers: the alert's OK is the menu, and the next scan reads a code
    assert_eq!(d.click("OK").state, MAIN);
    d.click(SCAN);
    let review = d.model.scan_frame(legacy::TEXT).expect("the code is read");
    assert_eq!(review.state, "tx.confirm");
}

#[test]
fn a_part_of_another_code_ends_the_scan_with_the_line_of_the_legacy() {
    let host = |message: &str| {
        (
            "error".to_string(),
            "Host error".to_string(),
            message.to_string(),
        )
    };

    // another count of parts: `n != len(self.parts)` (src/hosts/qr.py:962-963, :1031-1032)
    let mut d = scanning(Ok(String::new()));
    d.model
        .scan_frame(legacy::LONG_TEXT[2])
        .expect("the part is read");
    let alert = d
        .model
        .scan_frame(
            "p1of3 cHNidP8BAHECAAAAAUf8zxFNzRJgnNCtCVVyaF49OoCMgz+uB0DFGmnfmiQFAQAAAAD9////",
        )
        .expect("the frame is taken");
    assert_eq!(Device::said(&alert), host("Invalid prefix"));
    assert_eq!(d.click("OK").state, MAIN);

    let mut d = scanning(Ok(String::new()));
    d.model
        .scan_frame(legacy::LONG_BCUR[0])
        .expect("the part is read");
    let other = legacy::LONG_BCUR[1].replace("2OF6", "2OF4");
    let alert = d.model.scan_frame(&other).expect("the frame is taken");
    assert_eq!(Device::said(&alert), host("Invalid prefix"));

    // another digest: `hsh != self.bcur_hash` (src/hosts/qr.py:964-966)
    let mut d = scanning(Ok(String::new()));
    d.model
        .scan_frame(legacy::LONG_BCUR[0])
        .expect("the part is read");
    let digest = legacy::LONG_BCUR[1]
        .split('/')
        .nth(2)
        .expect("the digest")
        .to_string();
    let other = legacy::LONG_BCUR[1].replace(
        &digest,
        "TYQS5URNVF607QGQWYPQQQQQQYC59NQ5ZCJRZVRKSQ56GS3FHWZ70GTUGT3XANQ9G9Z80N24",
    );
    let alert = d.model.scan_frame(&other).expect("the frame is taken");
    assert_eq!(Device::said(&alert), host("Checksum mismatch"));
    // nothing of the refused scan is kept: the next one starts with nothing read
    assert_eq!(d.click("OK").state, MAIN);
    d.click(SCAN);
    let part = d
        .model
        .scan_frame(legacy::LONG_TEXT[1])
        .expect("the part is read");
    assert_eq!(part.labels, [marks(&[false, true, false, false])]);

    // a part in Text where a word was looked for, and a word that is no `pMofN`
    // (`char is None`, `parse_prefix`, src/hosts/qr.py:990-999, :1049-1052)
    let mut d = scanning(Ok(String::new()));
    d.model
        .scan_frame(legacy::LONG_TEXT[2])
        .expect("the part is read");
    let alert = d
        .model
        .scan_frame("cHNidP8BAHECAAAAAUf8zxFNzRJgnNCtCVVyaF49OoCMgz+uB0DFGmnfmiQFAQAAAAD9////")
        .expect("the frame is taken");
    assert_eq!(
        Device::said(&alert),
        host("Invalid QR code part encoding: b'cHNidP8BAH'")
    );
    let mut d = scanning(Ok(String::new()));
    d.model
        .scan_frame(legacy::LONG_TEXT[2])
        .expect("the part is read");
    let alert = d
        .model
        .scan_frame(
            "x1of4 cHNidP8BAHECAAAAAUf8zxFNzRJgnNCtCVVyaF49OoCMgz+uB0DFGmnfmiQFAQAAAAD9////",
        )
        .expect("the frame is taken");
    assert_eq!(
        Device::said(&alert),
        host("Invalid prefix, should be in pMofN format")
    );

    // `of` in capitals is no `of` to the legacy (`b"of" not in chunk`, src/hosts/qr.py:1050-1051)
    let mut d = scanning(Ok(String::new()));
    d.model
        .scan_frame(legacy::LONG_TEXT[2])
        .expect("the part is read");
    let alert = d
        .model
        .scan_frame(
            "p1OF4 cHNidP8BAHECAAAAAUf8zxFNzRJgnNCtCVVyaF49OoCMgz+uB0DFGmnfmiQFAQAAAAD9////",
        )
        .expect("the frame is taken");
    assert_eq!(
        Device::said(&alert),
        host("Invalid prefix, should be in pMofN format")
    );

    // a word of Legacy BC-UR with no `OF` in it, printed as it was read (`char is None or
    // b"OF" not in chunk.upper()`, src/hosts/qr.py:926-934)
    let mut d = scanning(Ok(String::new()));
    d.model
        .scan_frame(legacy::LONG_BCUR[0])
        .expect("the part is read");
    let other = legacy::LONG_BCUR[1].replace("2OF6", "xYzW");
    let alert = d.model.scan_frame(&other).expect("the frame is taken");
    assert_eq!(
        Device::said(&alert),
        host("Invalid QR code part encoding: b'xYzW'")
    );
    let mut d = scanning(Ok(String::new()));
    d.model
        .scan_frame(legacy::LONG_BCUR[0])
        .expect("the part is read");
    let other = legacy::LONG_BCUR[1].replace("2OF6", "2OF9");
    let alert = d.model.scan_frame(&other).expect("the frame is taken");
    assert_eq!(Device::said(&alert), host("Invalid prefix"));
}

#[test]
fn a_frame_only_the_decoder_refuses_ends_the_scan_and_says_what_it_said() {
    // where the legacy raises no line of its host for a frame and only the decoder
    // refuses it, the scan ends with the alert of an error the legacy did not expect,
    // which says what the decoder said
    let word_without_numbers = legacy::LONG_BCUR[1].replace("2OF6", "XOFY");
    let cases: [(&str, &str, Vec<&str>, &str); 6] = [
        (
            "a code in UR that is no code, which the app of the legacy fails on later",
            "",
            vec!["ur:bytes/not-a-code"],
            "Unknown error: invalid legacy BC-UR payload",
        ),
        (
            "a word of Legacy BC-UR with `OF` and no numbers, where the parse of the legacy fails",
            legacy::LONG_BCUR[0],
            vec![&word_without_numbers],
            "Unknown error: invalid legacy BC-UR payload",
        ),
        (
            "numbers that are no numbers in a part of Text, where the parse of the legacy fails",
            legacy::LONG_TEXT[2],
            vec!["paxofby cHNidP8BAHECAAAAAUf8zxFNzRJg"],
            "Unknown error: invalid base64 QR payload",
        ),
        (
            "a part of Text that is not base64",
            legacy::LONG_TEXT[2],
            vec!["p1of4 $$$"],
            "Unknown error: invalid base64 QR payload",
        ),
        (
            "a part read again with another text",
            legacy::LONG_TEXT[2],
            vec!["p3of4 cHNidP8BAHECAAAAAUf8zxFNzRJg"],
            "Unknown error: invalid base64 QR payload",
        ),
        (
            "a frame of another form where parts are held",
            legacy::LONG_TEXT[2],
            vec![legacy::CRYPTO[0]],
            "Unknown error: QR frame format mismatch",
        ),
    ];
    for (what, before, frames, line) in cases {
        let mut d = scanning(Ok(String::new()));
        if !before.is_empty() {
            d.model.scan_frame(before).expect("the part is read");
        }
        let mut alert = None;
        for frame in &frames {
            alert = Some(d.model.scan_frame(frame).expect("the frame is taken"));
        }
        let alert = alert.expect("a frame");
        let (_, said) = line.split_once(": ").expect("a title");
        assert_eq!(
            Device::said(&alert),
            (
                "error".into(),
                "Error!".into(),
                format!("Something unexpected happened...\n\n{said}")
            ),
            "{what}"
        );
        assert!(
            d.read().is_empty(),
            "{what}: nothing was read by the wallet"
        );
        assert_eq!(d.click("OK").state, MAIN, "{what}: the device recovers");
    }
}

/// A count a frame says is read against the limit of the decoder before a part of it is
/// kept and before the screen is given a mark for each: the legacy makes its list of the
/// parts as long as the frame says (`self.parts = [None] * n`, src/hosts/qr.py:1008). The
/// scan ends as for a code beyond what it takes, and the line says the count.
#[test]
fn a_frame_that_says_more_parts_than_a_decoder_takes_is_refused_before_a_part_is_kept() {
    let digest = legacy::LONG_BCUR[0]
        .split('/')
        .nth(2)
        .expect("the digest of the code");
    let bcur = format!("UR:BYTES/1OF99999999/{digest}/QQQQ");
    for (what, frame, parts) in [
        ("a part of Text", "p1of999999 AAAA", 999_999),
        ("a part of Legacy BC-UR", bcur.as_str(), 99_999_999),
    ] {
        let mut d = scanning(Ok(String::new()));
        let alert = d
            .model
            .scan_frame(frame)
            .expect("the frame is taken: the scan ends");
        beyond(
            &alert,
            "too many parts",
            &format!("a code of {parts} parts: {MAX_PARTS} at most"),
        );
        assert_eq!(d.model.scan_refused(), Some("too many parts"), "{what}");
        assert_eq!(d.model.scan_progress(), None, "{what}");
        assert!(
            d.read().is_empty(),
            "{what}: nothing was read by the wallet"
        );
        assert_eq!(d.click("OK").state, MAIN, "{what}: the device recovers");
    }
}

/// A code that decodes to more than the decoder takes, in parts a scan may hold, is
/// refused by the decoder when its last part comes. The scan ends as one that is spent,
/// and nothing of the code reaches the wallet.
#[test]
fn a_code_of_more_bytes_than_a_decoder_takes_ends_the_scan_and_names_it() {
    // 300,000 bytes are 400,000 characters of base64: 256 parts (the encoder keeps ten
    // characters of each for `p<m>of<n> `), each a frame a scan takes, and the scan well
    // inside the bytes it takes
    let bytes = vec![0x5A; 300_000];
    let code = Base64Encoder::new(&bytes, 1_573);
    assert_eq!(code.len(), MAX_PARTS);
    let mut d = scanning(Ok(String::new()));
    for idx in 0..code.len() - 1 {
        let part = d
            .model
            .scan_frame(&code.part(idx))
            .expect("the part is taken");
        assert_eq!(part.state, "qr.scan", "part {idx}");
    }
    assert_eq!(d.model.scan_progress(), Some((MAX_PARTS - 1, MAX_PARTS)));
    assert_eq!(d.model.scan_refused(), None);

    let last = code.part(MAX_PARTS - 1);
    let alert = d
        .model
        .scan_frame(&last)
        .expect("the frame is taken: the scan ends");
    beyond(
        &alert,
        "spent",
        &format!(
            "a code of {} bytes: {DEFAULT_MAX_PAYLOAD_BYTES} at most",
            bytes.len()
        ),
    );
    assert_eq!(d.model.scan_refused(), Some("spent"));
    assert_eq!(d.model.scan_progress(), None);
    assert!(d.read().is_empty(), "nothing was read by the wallet");
    assert_eq!(d.click("OK").state, MAIN);
}

#[test]
fn a_frame_changes_nothing_where_no_scan_is_open() {
    let now = Arc::new(AtomicU64::new(0));
    let mut model = model_on(MAIN, Wallet::new(&Spec::load(), Ok(String::new())), &now);
    let refused = model.scan_frame(legacy::TEXT).expect_err("no scan is open");
    assert!(refused.contains("no scan is open"), "{refused}");
    assert_eq!(model.state, MAIN);

    // the list of the sources of an import reads a code as words alone: not in this build
    let mut model = model_on(
        "import.source",
        Wallet::new(&Spec::load(), Ok(String::new())),
        &now,
    );
    let scan = model
        .act(&Action::Click(SCAN.into()))
        .expect("the scan opens");
    assert_eq!(scan.state, "qr.scan");
    let refused = model
        .scan_frame(legacy::TEXT)
        .expect_err("not a request from there");
    assert!(refused.contains("not in this build"), "{refused}");
    assert_eq!(model.state, "qr.scan", "the scan is still open");

    // an empty frame is no frame
    let mut d = scanning(Ok(String::new()));
    let refused = d.model.scan_frame("  \r\n").expect_err("nothing was read");
    assert!(refused.contains("read nothing"), "{refused}");
    assert_eq!(d.model.state, "qr.scan");
    assert!(d.read().is_empty());
}

#[test]
fn what_a_scan_read_is_let_go_of_where_its_screen_is_left() {
    // the scan ends with its screen, and its parts with it (`scan`, src/hosts/qr.py:789-796)
    let mut d = scanning(Ok(String::new()));
    d.model
        .scan_frame(legacy::LONG_TEXT[1])
        .expect("the part is read");
    assert_eq!(d.click(CANCEL).state, MAIN);
    d.click(SCAN);
    let part = d
        .model
        .scan_frame(legacy::LONG_TEXT[2])
        .expect("the part is read");
    assert_eq!(
        part.labels,
        [marks(&[false, false, true, false])],
        "the part read before the cancel is gone"
    );
}

/// A frame is an action of the model, under the name the spec gives the step (`do: scan`),
/// and goes where `Model::scan_frame` goes.
#[test]
fn a_frame_is_an_action_of_the_model() {
    let now = Arc::new(AtomicU64::new(0));
    let mut model = model_on(MAIN, Wallet::new(&Spec::load(), Ok(String::new())), &now);
    assert_eq!(Action::Scan(legacy::TEXT.into()).kind(), "scan");
    assert_eq!(model.scan_progress(), None, "no scan is open");
    assert!(model.act(&Action::Scan(legacy::TEXT.into())).is_err());
    assert_eq!(model.scan_refused(), Some("no scan"));

    model
        .act(&Action::Click(SCAN.into()))
        .expect("the scan opens");
    assert_eq!(
        model.scan_progress(),
        Some((0, 0)),
        "the scan is open, and read nothing"
    );
    let shown = model
        .act(&Action::Scan(legacy::TEXT.into()))
        .expect("the code is read");
    assert_eq!(shown.state, "tx.confirm");
    assert_eq!(model.scan_refused(), None);
}

/// A frame not taken says why (`Model::scan_refused`). One that changes nothing is refused
/// alone, and the scan stays where it is; one of another code (`conflict`) or read wrong
/// (`unreadable`) ends the scan with the alert of the host, as the legacy's way ends, and
/// its OK is the menu the scan was opened from.
#[test]
fn a_frame_not_taken_says_why() {
    // the example as a code of Text in parts: the PSBT in base64, a part at a time
    let bytes = base64::engine::general_purpose::STANDARD
        .decode(legacy::TEXT.as_bytes())
        .expect("a PSBT in base64");
    let code = Base64Encoder::new(&bytes, 24);
    let n = code.len();
    assert!(n > 2);

    // nothing changes: the scan stays open, and what it said stays until the next frame
    let mut d = scanning(Ok(String::new()));
    d.model.scan_frame("  \r\n").expect_err("nothing was read");
    assert_eq!(d.model.scan_refused(), Some("empty"));
    assert_eq!(d.model.scan_progress(), Some((0, 0)));
    let part = d.model.scan_frame(&code.part(0)).expect("the first part");
    assert_eq!(part.state, "qr.scan");
    assert_eq!(d.model.scan_refused(), None, "a frame taken is no refusal");

    // a frame of another code, while parts are held
    let of_another_code = [
        Base64Encoder::new(&bytes, 40).part(0),
        legacy::TEXT.to_string(),
        String::from("abandon abandon about"),
        legacy::LONG_TEXT[2].to_string(),
    ];
    for frame in of_another_code {
        let mut d = scanning(Ok(String::new()));
        d.model.scan_frame(&code.part(0)).expect("the first part");
        let alert = d
            .model
            .scan_frame(&frame)
            .expect("the frame is taken: the scan ends");
        assert_eq!(Device::said(&alert).0, "error", "{frame}");
        assert_eq!(alert.title, "Host error", "{frame}");
        assert_eq!(d.model.scan_refused(), Some("conflict"), "{frame}");
        assert_eq!(
            d.model.scan_progress(),
            None,
            "the scan is over, and its parts with it"
        );
        assert!(d.read().is_empty(), "nothing reached the wallet");
        assert_eq!(d.click("OK").state, MAIN, "{frame}");
    }

    // a frame read wrong
    let wrong = [
        format!("p1of{n} !!!! not a code"),
        String::from("p1of0 cHNi"),
        String::from("UR:CRYPTO-HDKEY/LPADAOCF"),
    ];
    for frame in wrong {
        let mut d = scanning(Ok(String::new()));
        d.model.scan_frame(&code.part(0)).expect("the first part");
        let alert = d
            .model
            .scan_frame(&frame)
            .expect("the frame is taken: the scan ends");
        assert_eq!(Device::said(&alert).0, "error", "{frame}");
        assert_eq!(d.model.scan_refused(), Some("unreadable"), "{frame}");
        assert_eq!(d.click("OK").state, MAIN, "{frame}");
    }
}

/// What a scan ends with when a frame is beyond what it takes: the alert of the host,
/// under the title the legacy gives an error it did not expect; the line names the kind
/// first, and `Model::scan_refused` says it.
fn beyond(snap: &Snapshot, kind: &str, line: &str) {
    assert_eq!(Device::said(snap).0, "error", "{snap:?}");
    assert_eq!(snap.title, "Error!", "{snap:?}");
    assert_eq!(
        snap.message,
        format!("Something unexpected happened...\n\n{kind}: {line}")
    );
}

/// A frame of more bytes than the line of the console carries ends the scan and is named.
/// At the bound itself, a part of 4,000 bytes is a part like any other.
#[test]
fn a_frame_beyond_the_bytes_a_scan_takes_ends_the_scan_and_names_it() {
    // at the bound: a part of 4,000 bytes is read
    let at = format!("p1of2 {}", "A".repeat(MAX_FRAME_BYTES - 6));
    assert_eq!(at.len(), MAX_FRAME_BYTES);
    let mut d = scanning(Ok(String::new()));
    let part = d
        .model
        .scan_frame(&at)
        .expect("the frame at the bound is taken");
    assert_eq!(part.state, "qr.scan");
    assert_eq!(d.model.scan_progress(), Some((1, 2)));
    assert_eq!(d.model.scan_refused(), None);

    // one byte more: the scan ends
    let long = format!("{at}B");
    let alert = d
        .model
        .scan_frame(&long)
        .expect("the frame is taken: the scan ends");
    beyond(
        &alert,
        "too long",
        &format!("a frame of {} bytes: {MAX_FRAME_BYTES} at most", long.len()),
    );
    assert_eq!(d.model.scan_refused(), Some("too long"));
    assert_eq!(d.model.scan_progress(), None);
    assert_eq!(d.click("OK").state, MAIN);
}

/// A code that says it has more parts than a scan takes ends the scan and is named, in
/// each of the three forms. At the bound itself, a code of 256 parts is read, part by part.
#[test]
fn a_code_beyond_the_parts_a_scan_takes_ends_the_scan_and_names_it() {
    // at the bound: the first of 256 parts
    let at = Base64Encoder::new(&vec![0u8; 768], 4);
    assert_eq!(at.len(), MAX_PARTS);
    let mut d = scanning(Ok(String::new()));
    let part = d
        .model
        .scan_frame(&at.part(0))
        .expect("the part at the bound is taken");
    assert_eq!(part.state, "qr.scan");
    assert_eq!(d.model.scan_progress(), Some((1, MAX_PARTS)));
    assert_eq!(d.model.scan_refused(), None);

    // one part more, in each of the three forms
    let bytes = base64::engine::general_purpose::STANDARD
        .decode(legacy::TEXT.as_bytes())
        .expect("a PSBT in base64");
    let text = Base64Encoder::new(&bytes, 1);
    let bcur = LegacyBcurEncoder::new(&bytes, 1);
    let fountain = CryptoPsbtEncoder::new(&bytes, 1).expect("an encoder");
    let many = [
        (text.part(0), text.len()),
        (bcur.part(0), bcur.len()),
        (fountain.frame(0), fountain.seq_len()),
    ];
    for (frame, total) in many {
        assert!(total > MAX_PARTS, "{frame}");
        let mut d = scanning(Ok(String::new()));
        let alert = d
            .model
            .scan_frame(&frame)
            .expect("the frame is taken: the scan ends");
        beyond(
            &alert,
            "too many parts",
            &format!("a code of {total} parts: {MAX_PARTS} at most"),
        );
        assert_eq!(d.model.scan_refused(), Some("too many parts"));
        assert_eq!(
            d.model.scan_progress(),
            None,
            "the scan is over, and its parts with it"
        );
        assert!(d.read().is_empty(), "nothing reached the wallet");
        assert_eq!(d.click("OK").state, MAIN);
    }
}

/// A scan that took all its frames ends with the next, and names it. At the bound itself,
/// the 1,024th frame of a scan reads the last part of its code: a part read again is
/// taken, and counts, as the fountain keeps every fragment it was fed.
#[test]
fn a_scan_beyond_its_frames_ends_the_scan_and_names_it() {
    let bytes = base64::engine::general_purpose::STANDARD
        .decode(legacy::TEXT.as_bytes())
        .expect("a PSBT in base64");
    let code = Base64Encoder::new(&bytes, 24);
    let n = code.len();
    let first = code.part(0);

    // at the bound: the last frame a scan takes reads the last part of its code
    let mut d = scanning(Ok(String::new()));
    for _ in 0..(MAX_FRAMES - (n - 1)) {
        let part = d
            .model
            .scan_frame(&first)
            .expect("a part read again is taken, and counts");
        assert_eq!(part.state, "qr.scan");
    }
    assert_eq!(d.model.scan_progress(), Some((1, n)));
    for at in 1..n {
        d.model
            .scan_frame(&code.part(at))
            .expect("a part of the code");
    }
    let whole = d.model.snapshot();
    assert_eq!(
        whole.state, "tx.confirm",
        "the code is whole after {MAX_FRAMES} frames: {} {}",
        whole.title, whole.message
    );
    assert_eq!(d.model.scan_refused(), None);

    // one frame more: the scan ends
    let mut d = scanning(Ok(String::new()));
    for _ in 0..MAX_FRAMES {
        d.model.scan_frame(&first).expect("taken");
    }
    assert_eq!(
        d.model.scan_progress(),
        Some((1, n)),
        "the scan is none the worse at its bound"
    );
    assert_eq!(d.model.scan_refused(), None);
    let alert = d.model.scan_frame(&code.part(1)).expect("the scan ends");
    beyond(
        &alert,
        "spent",
        &format!("the scan took {MAX_FRAMES} frames or {MAX_BYTES} bytes"),
    );
    assert_eq!(d.model.scan_refused(), Some("spent"));
    assert_eq!(d.model.scan_progress(), None);
    assert!(d.read().is_empty(), "nothing reached the wallet");

    // the next scan counts from zero
    d.click("OK");
    d.click(SCAN);
    let part = d
        .model
        .scan_frame(&first)
        .expect("the next scan takes a frame");
    assert_eq!(
        (part.state.as_str(), d.model.scan_progress()),
        ("qr.scan", Some((1, n)))
    );
}

/// A scan that took all its bytes ends with the next, and names it. At the bound itself,
/// the frame that brings a scan to its last byte is taken: 262 parts of 4,000 bytes, the
/// most a frame may be, and one more of what is left.
#[test]
fn a_scan_beyond_its_bytes_ends_the_scan_and_names_it() {
    let first = format!("p1of3 {}", "A".repeat(MAX_FRAME_BYTES - 6));
    let full = MAX_BYTES / MAX_FRAME_BYTES;
    let rest = MAX_BYTES - full * MAX_FRAME_BYTES;
    assert!(rest > 6 && full < MAX_FRAMES);

    // at the bound: the frame that brings the scan to its last byte
    let mut d = scanning(Ok(String::new()));
    for _ in 0..full {
        d.model.scan_frame(&first).expect("taken");
    }
    let part = d
        .model
        .scan_frame(&format!("p2of3 {}", "A".repeat(rest - 6)))
        .expect("the last byte of a scan is taken");
    assert_eq!(
        (part.state.as_str(), d.model.scan_progress()),
        ("qr.scan", Some((2, 3)))
    );
    assert_eq!(d.model.scan_refused(), None);

    // one byte more: the scan ends
    let alert = d.model.scan_frame("p3of3 AAAA").expect("the scan ends");
    beyond(
        &alert,
        "spent",
        &format!("the scan took {MAX_FRAMES} frames or {MAX_BYTES} bytes"),
    );
    assert_eq!(d.model.scan_refused(), Some("spent"));
    assert_eq!(d.model.scan_progress(), None);
    assert!(d.read().is_empty(), "nothing reached the wallet");
    assert_eq!(d.click("OK").state, MAIN);
}
