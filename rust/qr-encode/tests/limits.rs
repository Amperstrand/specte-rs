use base64::Engine as _;
use base64::engine::general_purpose::STANDARD;
use specte_qr_encode::{
    Base64Encoder, CRYPTO_PSBT_TYPE, CryptoPsbtEncoder, DEFAULT_MAX_FOUNTAIN_FRAMES,
    DEFAULT_MAX_FRAME_BYTES, DEFAULT_MAX_PARTS, DEFAULT_MAX_PAYLOAD_BYTES,
    DEFAULT_MAX_TOTAL_INPUT_BYTES, DecoderLimits, Error, LegacyBcurEncoder, PsbtQr, PsbtQrDecoder,
    QrFormat, decode_legacy_bcur, decode_legacy_bcur_stream, decode_psbt_qr,
};

#[allow(dead_code)]
mod legacy {
    include!("support/legacy_frames.rs");
}

fn synthetic_psbt(size: usize) -> Vec<u8> {
    let mut out = Vec::with_capacity(size);
    out.extend_from_slice(b"psbt\xff");
    let mut state: u32 = 0x5EED_CAFE;
    while out.len() < size {
        state = state.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        out.push((state >> 24) as u8);
    }
    out.truncate(size);
    out
}

fn push_cbor_u32(out: &mut Vec<u8>, v: u32) {
    if v < 24 {
        out.push(v as u8);
    } else if v <= 0xFF {
        out.push(0x18);
        out.push(v as u8);
    } else if v <= 0xFFFF {
        out.push(0x19);
        out.extend_from_slice(&(v as u16).to_be_bytes());
    } else {
        out.push(0x1A);
        out.extend_from_slice(&v.to_be_bytes());
    }
}

fn craft_ur_fountain_frame(
    uri_seq: usize,
    uri_seq_len: usize,
    cbor_seq: u32,
    cbor_seq_count: u32,
    msg_len: u32,
    checksum: u32,
    data: &[u8],
) -> String {
    let mut cbor = Vec::new();
    cbor.push(0x85);
    push_cbor_u32(&mut cbor, cbor_seq);
    push_cbor_u32(&mut cbor, cbor_seq_count);
    push_cbor_u32(&mut cbor, msg_len);
    push_cbor_u32(&mut cbor, checksum);
    if data.len() < 24 {
        cbor.push(0x40 + data.len() as u8);
    } else if data.len() <= 0xFF {
        cbor.push(0x58);
        cbor.push(data.len() as u8);
    } else {
        cbor.push(0x59);
        cbor.extend_from_slice(&(data.len() as u16).to_be_bytes());
    }
    cbor.extend_from_slice(data);
    let body = ur::bytewords::encode(&cbor, ur::bytewords::Style::Minimal);
    format!(
        "UR:{}/{}-{}/{}",
        CRYPTO_PSBT_TYPE.to_ascii_uppercase(),
        uri_seq,
        uri_seq_len,
        body.to_ascii_uppercase()
    )
}

#[test]
fn declared_fragment_counts_and_progress_allocations_are_bounded() {
    let mut dec = PsbtQrDecoder::new();
    assert_eq!(dec.limits(), DecoderLimits::DEFAULT);
    assert_eq!(DEFAULT_MAX_PARTS, 256);

    assert_eq!(
        dec.receive("p1of257 AAAA"),
        Err(Error::TooManyParts {
            parts: 257,
            max: DEFAULT_MAX_PARTS
        })
    );
    assert_eq!(
        dec.receive("p1of999999 AAAA"),
        Err(Error::TooManyParts {
            parts: 999_999,
            max: DEFAULT_MAX_PARTS
        })
    );
    assert_eq!(dec.format(), None);
    assert!(dec.parts_read().is_empty());

    assert_eq!(
        dec.receive(&format!("p1of{DEFAULT_MAX_PARTS} AAAA")),
        Ok(None)
    );
    assert_eq!(dec.parts_read().len(), DEFAULT_MAX_PARTS);
    assert!(dec.parts_read()[0]);
    assert!(!dec.parts_read()[DEFAULT_MAX_PARTS - 1]);

    let digest = legacy::LONG_BCUR[0].split('/').nth(2).unwrap();
    let mut dec = PsbtQrDecoder::new();
    assert_eq!(
        dec.receive(&format!("UR:BYTES/1OF257/{digest}/QQQQ")),
        Err(Error::TooManyParts {
            parts: 257,
            max: DEFAULT_MAX_PARTS
        })
    );
    assert_eq!(
        dec.receive(&format!("UR:BYTES/1OF999999999/{digest}/QQQQ")),
        Err(Error::TooManyParts {
            parts: 999_999_999,
            max: DEFAULT_MAX_PARTS
        })
    );
    assert_eq!(dec.format(), None);
    assert!(dec.parts_read().is_empty());

    let bcur_huge_parts = [
        format!("UR:BYTES/1OF257/{digest}/QQQQ"),
        format!("UR:BYTES/2OF257/{digest}/QQQQ"),
    ];
    let refs: Vec<&str> = bcur_huge_parts.iter().map(String::as_str).collect();
    assert_eq!(
        decode_legacy_bcur(&refs),
        Err(Error::TooManyParts {
            parts: 257,
            max: DEFAULT_MAX_PARTS
        })
    );

    let adversarial_ur = craft_ur_fountain_frame(
        1_000_001,
        1_000_000,
        1_000_001,
        1_000_000,
        1_000_000,
        0x1122_3344,
        b"abcd",
    );
    assert_eq!(
        dec.receive(&adversarial_ur),
        Err(Error::TooManyParts {
            parts: 1_000_000,
            max: DEFAULT_MAX_PARTS
        })
    );
    let just_over_ur = craft_ur_fountain_frame(1, 257, 1, 257, 1028, 0x1122_3344, b"abcd");
    assert_eq!(
        dec.receive(&just_over_ur),
        Err(Error::TooManyParts {
            parts: 257,
            max: DEFAULT_MAX_PARTS
        })
    );
    assert_eq!(dec.format(), None);
    assert!(dec.parts_read().is_empty());
}

#[test]
fn custom_max_parts_enforced_across_all_three_formats() {
    let limits = DecoderLimits {
        max_parts: 3,
        ..DecoderLimits::DEFAULT
    };
    let mut dec = PsbtQrDecoder::with_limits(limits);

    assert_eq!(
        dec.receive(legacy::LONG_TEXT[0]),
        Err(Error::TooManyParts {
            parts: 4,
            max: limits.max_parts
        })
    );
    assert_eq!(
        dec.receive(legacy::LONG_BCUR[0]),
        Err(Error::TooManyParts {
            parts: 6,
            max: limits.max_parts
        })
    );
    assert_eq!(
        dec.receive(legacy::LONG_CRYPTO[0]),
        Err(Error::TooManyParts {
            parts: 4,
            max: limits.max_parts
        })
    );
    assert_eq!(dec.format(), None);
    assert!(dec.parts_read().is_empty());

    let psbt = synthetic_psbt(240);
    for format in [QrFormat::Text, QrFormat::LegacyBcur, QrFormat::CryptoPsbt] {
        let qr = PsbtQr::new(format, &psbt, 220).unwrap();
        assert!(qr.seq_len() <= 3, "{format:?} seq_len {}", qr.seq_len());
        dec.reset();
        let mut out = None;
        for idx in 0..20 {
            if let Some(bytes) = dec.receive(&qr.part_at(idx)).unwrap() {
                out = Some(bytes);
                break;
            }
            assert!(dec.parts_read().len() <= limits.max_parts);
        }
        assert_eq!(out, Some(psbt.clone()), "{format:?}");
        assert!(dec.parts_read().len() <= limits.max_parts);
    }
}

#[test]
fn frame_size_total_input_and_payload_size_limits_are_enforced() {
    let oversized_frame = "A".repeat(DEFAULT_MAX_FRAME_BYTES + 1);
    assert_eq!(
        decode_psbt_qr(&oversized_frame),
        Err(Error::FrameTooLarge {
            bytes: DEFAULT_MAX_FRAME_BYTES + 1,
            max: DEFAULT_MAX_FRAME_BYTES
        })
    );
    assert_eq!(
        decode_legacy_bcur(&[&oversized_frame]),
        Err(Error::FrameTooLarge {
            bytes: DEFAULT_MAX_FRAME_BYTES + 1,
            max: DEFAULT_MAX_FRAME_BYTES
        })
    );

    let tight = DecoderLimits {
        max_frame_bytes: 120,
        max_total_input_bytes: 200,
        max_payload_bytes: 80,
        ..DecoderLimits::DEFAULT
    };

    let mut dec = PsbtQrDecoder::with_limits(tight);
    let long_frame = format!("p1of2 {}", "A".repeat(120));
    assert_eq!(
        dec.receive(&long_frame),
        Err(Error::FrameTooLarge {
            bytes: long_frame.len(),
            max: tight.max_frame_bytes
        })
    );
    assert_eq!(dec.format(), None);

    let big_psbt = synthetic_psbt(81);
    let b64_single = STANDARD.encode(&big_psbt);
    assert!(b64_single.len() <= tight.max_frame_bytes);
    assert_eq!(
        dec.receive(&b64_single),
        Err(Error::PayloadTooLarge {
            bytes: big_psbt.len(),
            max: tight.max_payload_bytes
        })
    );
    assert_eq!(dec.format(), None);

    let b64_multi = Base64Encoder::new(&big_psbt, 60);
    assert!(b64_multi.len() >= 2);
    dec.reset();
    let mut err = None;
    for i in 0..b64_multi.len() {
        match dec.receive(&b64_multi.part(i)) {
            Ok(None) => {}
            Ok(Some(_)) => panic!("oversized multipart text must not succeed"),
            Err(e) => {
                err = Some(e);
                break;
            }
        }
    }
    assert_eq!(
        err,
        Some(Error::PayloadTooLarge {
            bytes: big_psbt.len(),
            max: tight.max_payload_bytes
        })
    );
    assert_eq!(dec.format(), None);

    let bcur_big = LegacyBcurEncoder::new(&big_psbt, 1000).full(None).unwrap();
    let mut dec_bcur = PsbtQrDecoder::with_limits(DecoderLimits {
        max_frame_bytes: 1000,
        max_total_input_bytes: 1000,
        max_payload_bytes: 80,
        ..DecoderLimits::DEFAULT
    });
    assert_eq!(
        dec_bcur.receive(&bcur_big),
        Err(Error::PayloadTooLarge { bytes: 86, max: 82 })
    );
    assert_eq!(dec_bcur.format(), None);

    let ur_big_single = CryptoPsbtEncoder::new(&big_psbt, 1000).unwrap().frame(0);
    assert_eq!(
        dec_bcur.receive(&ur_big_single),
        Err(Error::PayloadTooLarge {
            bytes: ur_big_single["UR:CRYPTO-PSBT/".len()..].len() / 2,
            max: 82,
        })
    );

    let ur_big_multi = CryptoPsbtEncoder::new(&big_psbt, 45).unwrap();
    assert!(ur_big_multi.seq_len() >= 2);
    assert_eq!(
        dec_bcur.receive(&ur_big_multi.frame(0)),
        Err(Error::PayloadTooLarge { bytes: 83, max: 82 })
    );
    assert_eq!(dec_bcur.format(), None);

    let inflated_msg_len = craft_ur_fountain_frame(1, 2, 1, 2, 500_000, 0x1122_3344, b"abcd");
    assert_eq!(
        PsbtQrDecoder::new().receive(&inflated_msg_len),
        Err(Error::PayloadTooLarge {
            bytes: 500_000,
            max: DEFAULT_MAX_PAYLOAD_BYTES + 5
        })
    );

    // a frame that cannot complete is held like any other, as the fountain of `ur` holds it
    let impossible = craft_ur_fountain_frame(1, 2, 1, 2, 100, 0x1122_3344, b"abcd");
    assert_eq!(PsbtQrDecoder::new().receive(&impossible), Ok(None));

    let mut dec_total = PsbtQrDecoder::with_limits(DecoderLimits {
        max_frame_bytes: 120,
        max_total_input_bytes: 130,
        max_payload_bytes: 500,
        ..DecoderLimits::DEFAULT
    });
    let part1 = format!("p1of3 {}", "A".repeat(70));
    let part2 = format!("p2of3 {}", "B".repeat(70));
    assert_eq!(dec_total.receive(&part1), Ok(None));
    assert_eq!(
        dec_total.receive(&part2),
        Err(Error::PayloadTooLarge {
            bytes: part1.len() + part2.len(),
            max: 130
        })
    );
    assert_eq!(dec_total.progress(), (1, 3));

    dec_total.reset();
    assert_eq!(dec_total.format(), None);
    let ok_psbt = synthetic_psbt(30);
    assert_eq!(
        dec_total.receive(&STANDARD.encode(&ok_psbt)).unwrap(),
        Some(ok_psbt)
    );
}

#[test]
fn legacy_bcur_stream_enforces_payload_and_input_limits() {
    let over_input = vec![b'Q'; DEFAULT_MAX_TOTAL_INPUT_BYTES + 1];
    assert_eq!(
        decode_legacy_bcur_stream(&over_input),
        Err(Error::PayloadTooLarge {
            bytes: DEFAULT_MAX_TOTAL_INPUT_BYTES + 1,
            max: DEFAULT_MAX_TOTAL_INPUT_BYTES,
        })
    );

    let over_payload = synthetic_psbt(DEFAULT_MAX_PAYLOAD_BYTES + 1);
    let encoded = LegacyBcurEncoder::new(&over_payload, 1_000_000)
        .full(None)
        .unwrap();
    let raw_code = &encoded["UR:BYTES/".len()..];
    assert_eq!(
        decode_legacy_bcur_stream(raw_code.as_bytes()),
        Err(Error::PayloadTooLarge {
            bytes: DEFAULT_MAX_PAYLOAD_BYTES + 1,
            max: DEFAULT_MAX_PAYLOAD_BYTES
        })
    );
}

#[test]
fn fountain_processing_enforces_max_fountain_frames_without_losing_state_on_bad_frames() {
    let psbt = synthetic_psbt(600);
    let enc = CryptoPsbtEncoder::new(&psbt, 60).unwrap();
    assert!(enc.seq_len() >= 8);

    let limits = DecoderLimits {
        max_fountain_frames: 4,
        ..DecoderLimits::DEFAULT
    };
    let mut dec = PsbtQrDecoder::with_limits(limits);

    assert_eq!(dec.receive(&enc.frame(0)), Ok(None));
    assert_eq!(dec.progress(), (1, enc.seq_len()));

    let too_many = craft_ur_fountain_frame(1, 257, 1, 257, 300, 0x1122_3344, b"abcd");
    assert_eq!(
        dec.receive(&too_many),
        Err(Error::TooManyParts {
            parts: 257,
            max: DEFAULT_MAX_PARTS
        })
    );
    assert_eq!(dec.receive(legacy::LONG_CRYPTO[0]), Err(Error::UrDecode));
    assert_eq!(dec.progress(), (1, enc.seq_len()));
    assert_eq!(dec.receive(&enc.frame(1)), Ok(None));
    assert_eq!(dec.receive(&enc.frame(2)), Ok(None));
    assert_eq!(dec.receive(&enc.frame(3)), Ok(None));
    assert_eq!(
        dec.receive(&enc.frame(4)),
        Err(Error::TooManyFountainFrames { frames: 4, max: 4 })
    );

    dec.reset();
    let small_psbt = synthetic_psbt(90);
    let small_enc = CryptoPsbtEncoder::new(&small_psbt, 50).unwrap();
    assert_eq!(small_enc.seq_len(), 2);
    assert_eq!(dec.receive(&small_enc.frame(0)), Ok(None));
    assert_eq!(dec.receive(&small_enc.frame(1)).unwrap(), Some(small_psbt));

    let mut default_dec = PsbtQrDecoder::new();
    let frame0 = enc.frame(0);
    for _ in 0..DEFAULT_MAX_FOUNTAIN_FRAMES {
        assert_eq!(default_dec.receive(&frame0), Ok(None));
    }
    assert_eq!(
        default_dec.receive(&frame0),
        Err(Error::TooManyFountainFrames {
            frames: DEFAULT_MAX_FOUNTAIN_FRAMES,
            max: DEFAULT_MAX_FOUNTAIN_FRAMES,
        })
    );
}
