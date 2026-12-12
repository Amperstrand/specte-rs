//! The reader of the codes on the frames the legacy made: a code of the atlas is read
//! whole in its three forms, a code of the encoders of this crate is read whole whatever
//! way its frames come, and what is not a frame of the code is refused and leaves what was
//! read.

use base64::Engine as _;
use base64::engine::general_purpose::STANDARD;
use specte_qr_encode::{
    Base64Encoder, CRYPTO_PSBT_TYPE, CryptoPsbtEncoder, Error, LegacyBcurEncoder, PsbtQr,
    PsbtQrDecoder, QrFormat, decode_legacy_bcur, decode_psbt_qr,
};

mod legacy {
    include!("support/legacy_frames.rs");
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

fn synthetic_psbt(size: usize) -> Vec<u8> {
    let mut out = Vec::with_capacity(size);
    out.extend_from_slice(b"psbt\xff");
    let mut state: u32 = 0x1234_5678;
    while out.len() < size {
        state = state.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        out.push((state >> 24) as u8);
    }
    out.truncate(size);
    out
}

/// The frame with its last character changed for another of the code: a frame read wrong.
fn flip_last(frame: &str) -> String {
    let mut frame = frame.to_string();
    let last = frame.pop().expect("a frame is not empty");
    frame.push(if last == 'Q' { 'P' } else { 'Q' });
    frame
}

#[test]
fn a_code_of_the_atlas_in_one_frame_is_read_whole() {
    let mut dec = PsbtQrDecoder::default();
    assert_eq!(dec.format(), None);
    assert_eq!(dec.progress(), (0, 0));
    assert!(!dec.is_complete());
    assert_eq!(
        format!("{dec:?}"),
        "PsbtQrDecoder { format: None, progress: (0, 0), complete: false }"
    );

    let text = unhex(legacy::TEXT_PSBT_HEX);
    assert_eq!(dec.receive(legacy::TEXT).unwrap(), Some(text.clone()));
    assert_eq!(dec.format(), Some(QrFormat::Text));
    assert_eq!(dec.progress(), (1, 1));
    assert!(dec.is_complete());
    // the code is read: nothing more is until the decoder is reset, and nothing of a code
    // is written out
    assert_eq!(dec.receive(legacy::TEXT).unwrap(), None);
    assert!(!format!("{dec:?}").contains("cHN"), "{dec:?}");
    assert_eq!(decode_psbt_qr(legacy::TEXT).unwrap(), Some(text.clone()));
    // the parts of the legacy say where they are, and a code in one frame does too
    let one = Base64Encoder::new(&text, 1000).part(0);
    assert!(one.starts_with("p1of1 "), "{one}");
    assert_eq!(
        decode_psbt_qr(&one).unwrap(),
        Some(unhex(legacy::TEXT_PSBT_HEX))
    );

    let bcur = unhex(legacy::BCUR_PSBT_HEX);
    dec.reset();
    assert_eq!(dec.format(), None);
    assert!(!dec.is_complete());
    assert_eq!(dec.receive(legacy::BCUR).unwrap(), Some(bcur.clone()));
    assert_eq!(dec.format(), Some(QrFormat::LegacyBcur));
    assert_eq!(dec.progress(), (1, 1));
    assert!(dec.is_complete());
    assert_eq!(decode_psbt_qr(legacy::BCUR).unwrap(), Some(bcur.clone()));
    // in lower case, with the whitespace and the end of line a host or a scanner leaves
    let lower = format!("  {}\r\n", legacy::BCUR.to_ascii_lowercase());
    assert_eq!(decode_psbt_qr(&lower).unwrap(), Some(bcur.clone()));
    // with the digest of the whole before the code: what the camera host of the legacy
    // writes of a code it read in parts (`process_bcur`, src/hosts/qr.py:974-981)
    let code = LegacyBcurEncoder::new(&bcur, 1000);
    let with_digest = format!("UR:BYTES/{}/{}", code.enc_hash(), code.payload());
    assert_eq!(decode_psbt_qr(&with_digest).unwrap(), Some(bcur.clone()));
    assert_eq!(decode_legacy_bcur(&[&with_digest]).unwrap(), bcur.clone());
    // a part of one, read as the whole code
    let one = format!("ur:bytes/1of1/{}/{}", code.enc_hash(), code.payload());
    assert_eq!(decode_psbt_qr(&one).unwrap(), Some(bcur));
    assert_eq!(
        decode_legacy_bcur(&[&one]).unwrap(),
        unhex(legacy::BCUR_PSBT_HEX)
    );
}

#[test]
fn a_code_of_the_atlas_in_one_frame_of_crypto_psbt_is_read_whole() {
    let psbt = synthetic_psbt(35);
    let enc = CryptoPsbtEncoder::new(&psbt, 100).unwrap();
    assert!(enc.is_single_part());
    let single = enc.frame(0);
    assert_eq!(decode_psbt_qr(&single).unwrap(), Some(psbt.clone()));
    assert_eq!(
        decode_psbt_qr(&single.to_ascii_lowercase()).unwrap(),
        Some(psbt.clone())
    );
    // a fountain of one fragment is written `1-1`, and is read whole in one frame
    let mut of_ur = ur::Encoder::new(enc.cbor_payload(), 100, CRYPTO_PSBT_TYPE).unwrap();
    let one_of_one = of_ur.next_part().unwrap();
    assert!(
        one_of_one.starts_with("ur:crypto-psbt/1-1/"),
        "{one_of_one}"
    );
    assert_eq!(decode_psbt_qr(&one_of_one).unwrap(), Some(psbt));
}

#[test]
fn a_code_in_one_frame_of_text_is_read_whole_however_a_host_breaks_it() {
    let psbt = synthetic_psbt(120);
    let b64 = STANDARD.encode(&psbt);
    let wrapped: String = b64
        .as_bytes()
        .chunks(32)
        .map(|c| std::str::from_utf8(c).unwrap())
        .collect::<Vec<_>>()
        .join("\r\n");
    assert_eq!(decode_psbt_qr(&wrapped).unwrap(), Some(psbt.clone()));
    let spaced = format!("{} {}", &b64[..10], &b64[10..]);
    assert_eq!(decode_psbt_qr(&spaced).unwrap(), Some(psbt.clone()));
    assert_eq!(decode_psbt_qr(&format!(" {b64}\r\n")).unwrap(), Some(psbt));
}

#[test]
fn the_codes_of_the_atlas_in_parts_are_read_whole_however_their_frames_come() {
    let long = unhex(legacy::LONG_PSBT_HEX);

    // Text: a part out of turn, one twice, the last where the first was looked for
    let mut dec = PsbtQrDecoder::new();
    assert_eq!(dec.receive(legacy::LONG_TEXT[2]).unwrap(), None);
    assert_eq!(dec.format(), Some(QrFormat::Text));
    assert_eq!(dec.progress(), (1, 4));
    assert_eq!(dec.receive(legacy::LONG_TEXT[0]).unwrap(), None);
    assert_eq!(dec.progress(), (2, 4));
    assert_eq!(dec.receive(legacy::LONG_TEXT[0]).unwrap(), None);
    assert_eq!(dec.progress(), (2, 4));
    assert_eq!(dec.receive(legacy::LONG_TEXT[3]).unwrap(), None);
    assert_eq!(dec.progress(), (3, 4));
    assert_eq!(
        dec.receive(legacy::LONG_TEXT[1]).unwrap(),
        Some(long.clone())
    );
    assert!(dec.is_complete());
    assert_eq!(dec.progress(), (4, 4));

    // Legacy BC-UR: backwards, every part read again in lower case
    dec.reset();
    for (step, part) in legacy::LONG_BCUR.iter().rev().enumerate() {
        let read = dec.receive(part).unwrap();
        assert_eq!(dec.format(), Some(QrFormat::LegacyBcur));
        if step + 1 < legacy::LONG_BCUR.len() {
            assert_eq!(read, None);
            assert_eq!(dec.progress(), (step + 1, 6));
            assert_eq!(dec.receive(&part.to_ascii_lowercase()).unwrap(), None);
            assert_eq!(dec.progress(), (step + 1, 6));
        } else {
            assert_eq!(read, Some(long.clone()));
            assert!(dec.is_complete());
            assert_eq!(dec.progress(), (6, 6));
        }
    }

    // Crypto-psbt: the two fragments of the atlas
    let crypto = unhex(legacy::CRYPTO_PSBT_HEX);
    dec.reset();
    assert_eq!(dec.receive(legacy::CRYPTO[0]).unwrap(), None);
    assert_eq!(dec.format(), Some(QrFormat::CryptoPsbt));
    assert_eq!(dec.progress(), (1, 2));
    assert_eq!(
        dec.receive(legacy::CRYPTO[1]).unwrap(),
        Some(crypto.clone())
    );
    assert!(dec.is_complete());
    assert_eq!(dec.progress(), (2, 2));

    // neither fragment, only frames from further in the fountain: the ten the atlas read
    // from the panel of the legacy, without its first two
    dec.reset();
    let mut read = None;
    for (_, frame) in &legacy::DECODED[2..] {
        if let Some(bytes) = dec.receive(frame).unwrap() {
            read = Some(bytes);
            break;
        }
    }
    assert_eq!(read, Some(crypto.clone()));

    // a sequence of four, with the frames of its first and third fragment left out
    dec.reset();
    let mut read = None;
    for (idx, frame) in legacy::LONG_CRYPTO.iter().enumerate() {
        if idx == 0 || idx == 2 {
            continue;
        }
        if let Some(bytes) = dec.receive(frame).unwrap() {
            read = Some(bytes);
            break;
        }
        let (done, total) = dec.progress();
        assert_eq!(total, 4);
        assert!(done <= 4, "{done} of {total}");
    }
    assert_eq!(read, Some(long));

    // the first frames of a code in parts are no code for a decoder of one frame
    assert_eq!(decode_psbt_qr(legacy::LONG_TEXT[0]).unwrap(), None);
    assert_eq!(decode_psbt_qr(legacy::LONG_BCUR[0]).unwrap(), None);
    assert_eq!(decode_psbt_qr(legacy::CRYPTO[0]).unwrap(), None);
}

#[test]
fn the_parts_read_are_one_mark_each_where_the_legacy_shows_them() {
    // a part out of turn, one twice: the mark stands where the part is in the code
    let mut dec = PsbtQrDecoder::new();
    assert_eq!(dec.parts_read(), Vec::<bool>::new());
    assert_eq!(dec.receive(legacy::LONG_TEXT[2]).unwrap(), None);
    assert_eq!(dec.parts_read(), [false, false, true, false]);
    assert_eq!(dec.receive(legacy::LONG_TEXT[0]).unwrap(), None);
    assert_eq!(dec.receive(legacy::LONG_TEXT[0]).unwrap(), None);
    assert_eq!(dec.parts_read(), [true, false, true, false]);

    dec.reset();
    assert_eq!(dec.receive(legacy::LONG_BCUR[4]).unwrap(), None);
    assert_eq!(dec.parts_read(), [false, false, false, false, true, false]);

    // a fountain has no part of its own: how far it is, is a share
    dec.reset();
    assert_eq!(dec.receive(legacy::CRYPTO[0]).unwrap(), None);
    assert_eq!(dec.progress(), (1, 2));
    assert_eq!(dec.parts_read(), Vec::<bool>::new());

    // a code read whole has every part
    dec.reset();
    for frame in legacy::LONG_TEXT {
        dec.receive(frame).unwrap();
    }
    assert!(dec.is_complete());
    assert_eq!(dec.parts_read(), [true; 4]);
    dec.reset();
    assert_eq!(dec.receive(legacy::BCUR).unwrap().map(|_| ()), Some(()));
    assert_eq!(dec.parts_read(), [true]);
}

#[test]
fn a_code_of_every_form_is_read_whole_from_the_parts_the_facade_shows() {
    for size in [35, 266, 600, 4096] {
        let psbt = synthetic_psbt(size);
        for format in [QrFormat::Text, QrFormat::LegacyBcur, QrFormat::CryptoPsbt] {
            let qr = PsbtQr::new(format, &psbt, 200).unwrap();
            let mut dec = PsbtQrDecoder::new();
            let mut idx = 0;
            let read = loop {
                let frame = qr.part_at(idx);
                if let Some(bytes) = dec.receive(&frame).unwrap() {
                    break bytes;
                }
                idx += 1;
                assert!(idx < 500, "not read whole: {format:?} of {size} bytes");
            };
            assert_eq!(read, psbt, "{format:?} of {size} bytes");
            assert_eq!(dec.format(), Some(format));
            assert!(dec.is_complete());
            assert_eq!(dec.progress(), (qr.seq_len(), qr.seq_len()));
        }
    }
}

#[test]
fn a_code_over_65535_bytes_in_legacy_bcur_is_read_with_the_length_of_the_legacy() {
    let large = synthetic_psbt(66_000);
    let single = LegacyBcurEncoder::new(&large, 20_000)
        .full(None)
        .expect("a code in one frame");
    assert_eq!(decode_psbt_qr(&single).unwrap(), Some(large.clone()));
    assert_eq!(decode_legacy_bcur(&[&single]).unwrap(), large);
}

#[test]
fn a_frame_that_is_no_frame_of_the_code_is_refused() {
    let mut dec = PsbtQrDecoder::new();

    // nothing
    assert_eq!(dec.receive(""), Err(Error::EmptyPayload));
    assert_eq!(dec.receive("   \r\n\t "), Err(Error::EmptyPayload));

    // UR of a type that is no PSBT, or of none
    for other in [
        "UR:CRYPTO-HDKEY/OTADTPD",
        "ur:crypto-account/oeadtpd",
        "UR:FOO/BAR",
        "UR:",
    ] {
        assert_eq!(
            PsbtQrDecoder::new().receive(other),
            Err(Error::UnsupportedUrType),
            "{other}"
        );
    }

    // Legacy BC-UR that is not read: a checksum read wrong, a character that is not of
    // the code, a part of a fountain of BC-UR 2.0, too many fields
    assert_eq!(
        dec.receive(&flip_last(legacy::BCUR)),
        Err(Error::InvalidLegacyBcur)
    );
    let digest = legacy::LONG_BCUR[0]
        .split('/')
        .nth(2)
        .expect("the digest of the code");
    for unreadable in [
        "UR:BYTES/!!!not-bech32!!!".to_string(),
        "UR:BYTES/".to_string(),
        "UR:BYTES/1-2/LPADBBCSIECYVDIDATKPFEGHIHJTCXIABDFEVLMS".to_string(),
        format!("UR:BYTES/2OF6/{digest}/AAAA/BAAA"),
    ] {
        assert_eq!(
            dec.receive(&unreadable),
            Err(Error::InvalidLegacyBcur),
            "{unreadable}"
        );
    }
    assert_eq!(dec.format(), None, "nothing is held of what was refused");

    // the parts of a code read to the end and not decoding are forgotten
    let mut dec = PsbtQrDecoder::new();
    for part in &legacy::LONG_BCUR[..5] {
        assert_eq!(dec.receive(part).unwrap(), None);
    }
    assert_eq!(
        dec.receive(&flip_last(legacy::LONG_BCUR[5])),
        Err(Error::InvalidLegacyBcur)
    );
    assert_eq!(dec.format(), None, "the parts of the code are forgotten");
    assert_eq!(
        dec.receive(legacy::BCUR).unwrap(),
        Some(unhex(legacy::BCUR_PSBT_HEX))
    );

    // Text: a part that says what it is not. The legacy reads `0` as the last part and
    // keeps what it read last where a part comes twice with another text
    let mut dec = PsbtQrDecoder::new();
    for unreadable in [
        "not!base64!",
        "p0of2 AAAA",
        "p3of2 AAAA",
        "p1of0 AAAA",
        "p1of2 ",
        "p1of2 !not-b64!",
        "p1of2of3 AAAA",
        "p1o0f2 AAAA",
    ] {
        assert_eq!(
            dec.receive(unreadable),
            Err(Error::InvalidBase64),
            "{unreadable}"
        );
    }
    assert_eq!(dec.format(), None);
    // a frame that only looks like a part is a code in one frame, as in the legacy
    assert_eq!(
        decode_psbt_qr("P1OF AAAA")
            .unwrap()
            .map(|bytes| bytes.len()),
        Some(6)
    );
    let looks_like_a_part = decode_psbt_qr("p1of2of3of4x AAAA").unwrap();
    assert_eq!(looks_like_a_part.map(|bytes| bytes.len()), Some(12));
    // and a code in parts of Text read to the end with its padding read wrong
    let mut dec = PsbtQrDecoder::new();
    for part in &legacy::LONG_TEXT[..3] {
        assert_eq!(dec.receive(part).unwrap(), None);
    }
    assert_eq!(
        dec.receive(&format!("{}==", legacy::LONG_TEXT[3])),
        Err(Error::InvalidBase64)
    );
    assert_eq!(dec.format(), None, "the parts of the code are forgotten");
    assert_eq!(
        dec.receive(legacy::TEXT).unwrap(),
        Some(unhex(legacy::TEXT_PSBT_HEX))
    );

    // Crypto-psbt that does not decode, or is no CBOR byte string
    assert_eq!(
        PsbtQrDecoder::new().receive("UR:CRYPTO-PSBT/not-valid-bytewords"),
        Err(Error::UrDecode)
    );
    let no_cbor = ur::encode(&[0xFF, 0xFF], &ur::Type::Custom(CRYPTO_PSBT_TYPE));
    assert_eq!(
        PsbtQrDecoder::new().receive(&no_cbor),
        Err(Error::InvalidCbor)
    );
    // a frame of another fountain
    let mut dec = PsbtQrDecoder::new();
    assert_eq!(dec.receive(legacy::CRYPTO[0]).unwrap(), None);
    assert_eq!(dec.receive(legacy::LONG_CRYPTO[0]), Err(Error::UrDecode));
    assert_eq!(dec.progress(), (1, 2));
    assert_eq!(
        dec.receive(legacy::CRYPTO[1]).unwrap(),
        Some(unhex(legacy::CRYPTO_PSBT_HEX))
    );
}

#[test]
fn a_frame_that_is_not_kept_changes_nothing_of_the_code() {
    let long = unhex(legacy::LONG_PSBT_HEX);

    // Legacy BC-UR: another count of parts, another digest, a part that is where one is
    let mut dec = PsbtQrDecoder::new();
    assert_eq!(dec.receive(legacy::LONG_BCUR[0]).unwrap(), None);
    assert_eq!(
        dec.receive(&legacy::LONG_BCUR[1].replacen("2OF6", "2OF5", 1)),
        Err(Error::InvalidLegacyBcur)
    );
    let other = LegacyBcurEncoder::new(&synthetic_psbt(500), 150);
    assert_eq!(
        dec.receive(&format!("UR:BYTES/2OF6/{}/QQQQ", other.enc_hash())),
        Err(Error::InvalidLegacyBcur)
    );
    assert_eq!(
        dec.receive(&flip_last(legacy::LONG_BCUR[0])),
        Err(Error::InvalidLegacyBcur)
    );
    assert_eq!(dec.progress(), (1, 6));
    assert_eq!(dec.format(), Some(QrFormat::LegacyBcur));
    let mut read = None;
    for part in &legacy::LONG_BCUR[1..] {
        read = dec.receive(part).unwrap();
    }
    assert_eq!(read, Some(long.clone()));

    // Text: another count of parts, a part that is where one is
    let mut dec = PsbtQrDecoder::new();
    assert_eq!(dec.receive(legacy::LONG_TEXT[0]).unwrap(), None);
    assert_eq!(
        dec.receive(&legacy::LONG_TEXT[1].replacen("p2of4", "p2of3", 1)),
        Err(Error::InvalidBase64)
    );
    assert_eq!(dec.receive("p1of4 AAAA"), Err(Error::InvalidBase64));
    assert_eq!(dec.progress(), (1, 4));
    assert_eq!(dec.format(), Some(QrFormat::Text));
    let mut read = None;
    for part in &legacy::LONG_TEXT[1..] {
        read = dec.receive(part).unwrap();
    }
    assert_eq!(read, Some(long));
}

#[test]
fn a_frame_of_another_form_is_refused_while_parts_are_held() {
    let single_ur = CryptoPsbtEncoder::new(&synthetic_psbt(35), 100)
        .unwrap()
        .frame(0);
    let single_text = Base64Encoder::new(&synthetic_psbt(35), 300).part(0);

    let mut dec = PsbtQrDecoder::new();
    assert_eq!(dec.receive(legacy::LONG_TEXT[0]).unwrap(), None);
    assert_eq!(
        dec.receive(legacy::LONG_BCUR[0]),
        Err(Error::FormatMismatch)
    );
    assert_eq!(dec.receive(legacy::CRYPTO[0]), Err(Error::FormatMismatch));
    assert_eq!(dec.receive(legacy::BCUR), Err(Error::FormatMismatch));
    assert_eq!(dec.receive(&single_ur), Err(Error::FormatMismatch));
    assert_eq!(dec.progress(), (1, 4));

    let mut dec = PsbtQrDecoder::new();
    assert_eq!(dec.receive(legacy::LONG_BCUR[0]).unwrap(), None);
    assert_eq!(
        dec.receive(legacy::LONG_TEXT[0]),
        Err(Error::FormatMismatch)
    );
    assert_eq!(dec.receive(legacy::CRYPTO[0]), Err(Error::FormatMismatch));
    assert_eq!(dec.receive(legacy::TEXT), Err(Error::FormatMismatch));
    assert_eq!(dec.receive(&single_text), Err(Error::FormatMismatch));
    assert_eq!(dec.receive(&single_ur), Err(Error::FormatMismatch));
    assert_eq!(dec.progress(), (1, 6));

    let mut dec = PsbtQrDecoder::new();
    assert_eq!(dec.receive(legacy::CRYPTO[0]).unwrap(), None);
    assert_eq!(
        dec.receive(legacy::LONG_TEXT[0]),
        Err(Error::FormatMismatch)
    );
    assert_eq!(
        dec.receive(legacy::LONG_BCUR[0]),
        Err(Error::FormatMismatch)
    );
    assert_eq!(dec.receive(legacy::TEXT), Err(Error::FormatMismatch));
    assert_eq!(dec.receive(legacy::BCUR), Err(Error::FormatMismatch));
    assert_eq!(dec.receive(&single_ur), Err(Error::FormatMismatch));
    assert_eq!(dec.progress(), (1, 2));
}
