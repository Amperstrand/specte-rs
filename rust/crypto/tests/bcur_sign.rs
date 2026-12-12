//! A PSBT in BC-UR, the encoding of its QR: the legacy decodes it over USB
//! (`bcur_decode_stream`, f469-disco/libs/common/bcur.py:44-156), and the wallet reads it
//! here as it reads the same PSBT in base64: on the same pages, and signed with the
//! signature the legacy recorded. The code the panel of the legacy showed is in the atlas
//! (`rust/qr-encode/tests/support/legacy_frames.rs`), and is read here as it is.

#[allow(dead_code)]
mod atlas {
    include!("../../qr-encode/tests/support/legacy_frames.rs");
}
#[allow(dead_code)]
mod support {
    include!("../../model/tests/support/commands.rs");
}

use base64::engine::general_purpose::STANDARD;
use base64::Engine as _;
use bitcoin::psbt::Psbt;
use specte_crypto::{OsEntropy, RealCrypto};
use specte_model::{Clock, Crypto, Sighash, Spec, SystemClock};
use specte_qr_encode::{CryptoPsbtEncoder, LegacyBcurEncoder, PsbtQrDecoder};
use specte_wallet::network::Network;
use specte_wallet::psbt;
use support::{asked, at, Place};

/// The spec of the model, where the recorded answers are.
const SPEC: &str = include_str!("../../model/spec.json");

/// The test mnemonic of the spec.
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

/// The `request` of the example of `sign`: the PSBT in base64.
fn request() -> String {
    let spec = serde_json::from_str::<serde_json::Value>(SPEC).expect("spec");
    spec["commands"]["sign"]["example"]["request"]
        .as_str()
        .expect("request")
        .strip_prefix("sign ")
        .expect("the command word")
        .to_string()
}

/// The `response` of the example of `sign`: what the legacy answered.
fn recorded() -> String {
    let spec = serde_json::from_str::<serde_json::Value>(SPEC).expect("spec");
    spec["commands"]["sign"]["example"]["response"]
        .as_str()
        .expect("response")
        .to_string()
}

/// The wallet with the key of the test mnemonic, on regtest as the stories are.
fn wallet() -> RealCrypto {
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(OsEntropy));
    crypto.load_words(WORDS).expect("loaded");
    crypto
}

/// Signs what the wallet read last, as a caller that has no confirmation of its own names
/// it: by the digest the review gave.
fn sign(crypto: &mut RealCrypto, sighash: Sighash) -> Result<String, String> {
    crypto.sign(sighash, crypto.held().unwrap_or([0; 32]))
}

fn read(base64: &str) -> Psbt {
    psbt::decode_base64(base64).expect("a PSBT in base64")
}

/// The signatures of the inputs of a PSBT, in their order.
fn signatures(psbt: &Psbt) -> Vec<Vec<bitcoin::ecdsa::Signature>> {
    psbt.inputs
        .iter()
        .map(|input| input.partial_sigs.values().cloned().collect())
        .collect()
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

fn real(_: &Spec) -> Box<dyn Crypto> {
    Box::new(RealCrypto::with_entropy(
        Network::Regtest,
        Box::new(OsEntropy),
    ))
}

fn clock() -> Box<dyn Clock> {
    Box::new(SystemClock)
}

/// The frame with its last character changed for another of the code: a frame read wrong.
fn flip_last(frame: &str) -> String {
    let mut frame = frame.to_string();
    let last = frame.pop().expect("a frame is not empty");
    frame.push(if last == 'Q' { 'P' } else { 'Q' });
    frame
}

#[test]
fn a_psbt_in_bc_ur_is_reviewed_and_signed_as_the_same_in_base64() {
    let request = request();
    let psbt = STANDARD.decode(&request).expect("base64");
    let legacy = LegacyBcurEncoder::new(&psbt, 10_000);
    let single = legacy.full(None).expect("a code in one frame");
    let with_digest = format!("UR:BYTES/{}/{}", legacy.enc_hash(), legacy.payload());
    let one_of_one = format!("ur:bytes/1of1/{}/{}", legacy.enc_hash(), legacy.payload());
    let in_lines: String = single
        .as_bytes()
        .chunks(40)
        .map(|c| std::str::from_utf8(c).expect("the code is ASCII"))
        .collect::<Vec<_>>()
        .join("\r\n");
    let of_ur = CryptoPsbtEncoder::new(&psbt, 10_000).expect("a code in one frame");
    let expected = signatures(&read(&recorded()));

    let mut base = wallet();
    let of_base64 = base
        .review(&request, "regtest")
        .expect("reviewed in base64");
    for (form, code) in [
        ("UR:BYTES/<code>", single.clone()),
        ("UR:BYTES/<digest>/<code>", with_digest),
        ("ur:bytes/1of1/<digest>/<code>", one_of_one),
        ("UR:BYTES/<code>, in lines", in_lines),
        ("UR:CRYPTO-PSBT/<code>", of_ur.frame(0)),
        ("ur:crypto-psbt/<code>", of_ur.frame(0).to_ascii_lowercase()),
    ] {
        let mut crypto = wallet();
        let review = crypto
            .review(&code, "regtest")
            .unwrap_or_else(|refused| panic!("{form} is refused: {refused}"));
        assert_eq!(review.inputs, of_base64.inputs, "{form}");
        assert_eq!(review.signed, of_base64.signed, "{form}");
        assert_eq!(review.summary, of_base64.summary, "{form}");
        assert_eq!(review.page, of_base64.page, "{form}");
        assert_eq!(review.page2, of_base64.page2, "{form}");
        assert!(
            !review.custom_sighash && !review.only_custom_sighash && !review.unknown_wallet,
            "{form}"
        );
        let signed = sign(&mut crypto, Sighash::Provided)
            .unwrap_or_else(|refused| panic!("{form} is not signed: {refused}"));
        assert_eq!(signatures(&read(&signed)), expected, "{form}");
    }
    // a frame of a code in lines is refused the same as the code
    let tampered = flip_last(&single);
    let mut crypto = wallet();
    assert_eq!(
        crypto.review(&tampered, "regtest").err().as_deref(),
        Some("error: Unknown error")
    );
}

/// The request of a host with no command word, as the request of the legacy is for a code
/// in BC-UR (`parse_stream`, src/apps/wallets/manager.py:170-174): the device opens the
/// confirmation of the transaction, and the host gets the PSBT the legacy recorded.
#[test]
fn a_bare_bcur_request_opens_the_confirmation_and_is_answered_with_the_signed_psbt() {
    let psbt = STANDARD.decode(request()).expect("base64");
    let code = LegacyBcurEncoder::new(&psbt, 10_000)
        .full(None)
        .expect("a code in one frame");
    assert!(code.starts_with("UR:BYTES/"));

    let mut model = at(Place::Unlocked, &real, clock);
    let (screen, answer) = asked(&mut model, &code, "Confirm");
    assert_eq!(screen.as_deref(), Some("tx.confirm"), "{answer}");
    assert_eq!(signatures(&read(&answer)), signatures(&read(&recorded())));
}

/// A code the scanner reads in parts, in both forms that have parts: the reader of this
/// port makes the PSBT of them however their frames come, and the wallet reviews and signs
/// that PSBT.
#[test]
fn a_psbt_read_in_parts_is_reviewed_and_signed() {
    let psbt = STANDARD.decode(request()).expect("base64");
    let expected = signatures(&read(&recorded()));

    // Legacy BC-UR: the last part first, the first twice
    let parts = LegacyBcurEncoder::new(&psbt, 120);
    assert!(parts.len() > 1, "the code has parts");
    let mut decoder = PsbtQrDecoder::new();
    let mut made = None;
    for i in (0..parts.len()).rev() {
        if let Some(bytes) = decoder.receive(&parts.part(i)).expect("a part is read") {
            made = Some(bytes);
        }
    }
    assert_eq!(made, Some(psbt.clone()));
    // as the camera host of the legacy hands what it read to the wallets: the digest, then
    // the parts in the order of the code (`process_bcur`, src/hosts/qr.py:914-985)
    let whole = format!("UR:BYTES/{}/{}", parts.enc_hash(), parts.payload());
    let mut crypto = wallet();
    crypto.review(&whole, "regtest").expect("reviewed");
    let signed = sign(&mut crypto, Sighash::Provided).expect("signed");
    assert_eq!(signatures(&read(&signed)), expected);

    // Crypto-psbt: a fountain with every other frame left out
    let fountain = CryptoPsbtEncoder::new(&psbt, 80).expect("a fountain");
    assert!(fountain.seq_len() > 1, "the code is a fountain");
    let mut decoder = PsbtQrDecoder::new();
    let mut made = None;
    for idx in (0..200).step_by(2) {
        if let Some(bytes) = decoder
            .receive(&fountain.frame(idx))
            .expect("a frame is read")
        {
            made = Some(bytes);
            break;
        }
    }
    let made = made.expect("the fountain is read whole");
    assert_eq!(made, psbt);
    // the PSBT the reader made goes to the wallet in the form it reads
    let mut crypto = wallet();
    crypto
        .review(&STANDARD.encode(&made), "regtest")
        .expect("reviewed");
    let signed = sign(&mut crypto, Sighash::Provided).expect("signed");
    assert_eq!(signatures(&read(&signed)), expected);
}

/// What is not a PSBT in BC-UR is refused with the line the host of the legacy for USB
/// gives (`src/hosts/usb.py:169-178`), and nothing is left to sign.
#[test]
fn what_is_not_a_psbt_in_bc_ur_is_refused_as_the_legacy_refuses_it() {
    let psbt = STANDARD.decode(request()).expect("base64");
    let single = LegacyBcurEncoder::new(&psbt, 10_000)
        .full(None)
        .expect("a code in one frame");
    let parts = LegacyBcurEncoder::new(&psbt, 120);
    let fountain = CryptoPsbtEncoder::new(&psbt, 80).expect("a fountain");
    let no_psbt = LegacyBcurEncoder::new(b"no psbt here", 1000)
        .full(None)
        .expect("a code in one frame");
    let no_psbt_ur = CryptoPsbtEncoder::new(b"no psbt here", 1000)
        .expect("a code in one frame")
        .frame(0);
    let mut crypto = wallet();

    // the decoder of the legacy fails on these with an error that is not one of its own,
    // and the host answers without the text of it
    for unreadable in [
        flip_last(&single).as_str(),
        "UR:BYTES/",
        "UR:BYTES/!!!not-bech32!!!",
        parts.part(0).as_str(),
    ] {
        assert_eq!(
            crypto.review(unreadable, "regtest").err().as_deref(),
            Some("error: Unknown error"),
            "{unreadable}"
        );
    }
    assert_eq!(
        sign(&mut crypto, Sighash::Provided),
        Err("error: Nothing to sign".to_string())
    );

    // a code that says what is no PSBT
    for not_a_psbt in [&no_psbt, &no_psbt_ur] {
        assert_eq!(
            crypto.review(not_a_psbt, "regtest").err().as_deref(),
            Some("error: Invalid PSBT:\n\nthe bytes are not a PSBT"),
            "{not_a_psbt}"
        );
    }

    // BC-UR 2.0 is no form the legacy knows over USB, and a frame of a fountain is no code
    // alone: both have the line of what is no PSBT by what it starts with
    // (`src/apps/wallets/manager.py:216`)
    for no_magic in [
        "UR:CRYPTO-PSBT/not-valid-bytewords",
        fountain.frame(0).as_str(),
        "UR:CRYPTO-HDKEY/OTADTPD",
        "not base64",
        "AAAA",
    ] {
        assert_eq!(
            crypto.review(no_magic, "regtest").err().as_deref(),
            Some("error: Invalid PSBT magic!"),
            "{no_magic}"
        );
    }
}

/// What the legacy answers when no input could be signed, as `recorded.rs` has it.
const NOTHING_SIGNED: &str = "error: We didn't add any signatures!\n\nMaybe you forgot to import the wallet?\n\nScan the wallet descriptor to import it.";

/// The code the panel of the legacy showed for a PSBT it had signed (`sd.psbt.bcur` of the
/// atlas): read as the decoder of the legacy read it. The transaction is of the key of the
/// card the legacy ran with, of no wallet here: it is shown, as the legacy shows a
/// transaction it cannot sign, and the signature is refused with the line the legacy has
/// when it signed nothing.
#[test]
fn the_code_the_legacy_showed_is_read_and_reviewed() {
    let shown = Psbt::deserialize(&unhex(atlas::BCUR_PSBT_HEX)).expect("the PSBT the code says");
    assert_eq!(shown.inputs.len(), 1);
    assert_eq!(signatures(&shown).len(), 1);
    let mut crypto = wallet();
    let review = crypto.review(atlas::BCUR, "regtest").expect("reviewed");
    assert_eq!(review.inputs, 1);
    assert!(
        !review.page.is_empty() && !review.page2.is_empty(),
        "{:?}",
        review.page
    );
    assert_eq!(
        sign(&mut crypto, Sighash::Provided),
        Err(NOTHING_SIGNED.to_string())
    );
}
