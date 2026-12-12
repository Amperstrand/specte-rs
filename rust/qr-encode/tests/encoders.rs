use base64::Engine as _;
use base64::engine::general_purpose::STANDARD;
use specte_qr_encode::{
    Base64Encoder, CryptoPsbtEncoder, DEFAULT_RATE_MS, Error, LegacyBcurEncoder, PsbtQr, QrFormat,
    decode_cbor_bytes, decode_legacy_bcur,
};

/// The frames of the codes of the legacy as the legacy made them, and the transactions they
/// say: the atlas of 2026-12-10 and the encoder classes of the legacy run as they are.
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

#[test]
fn legacy_cross_check_small_payload() {
    let mut small = b"psbt\xff".to_vec();
    small.extend(1u8..30u8);

    // 1. Base64 cross-check against legacy Base64QREncoder
    let b64 = Base64Encoder::new(&small, 300);
    assert_eq!(
        b64.full(Some(858)),
        Some("cHNidP8BAgMEBQYHCAkKCwwNDg8QERITFBUWFxgZGhscHQ==")
    );
    assert_eq!(b64.len(), 1);
    assert_eq!(
        b64.part(0),
        "p1of1 cHNidP8BAgMEBQYHCAkKCwwNDg8QERITFBUWFxgZGhscHQ=="
    );

    // 2. Legacy BC-UR 1.0 cross-check against /root/src/specter-diy/.../bcur.py
    let bcur = LegacyBcurEncoder::new(&small, 300);
    assert_eq!(
        bcur.payload(),
        "TQ38QUMZWNLSZQSRQSZSVPCGPY9QKRQDPC83QYGJZV2P29SHRQV35XCUR53MQY6T"
    );
    assert_eq!(
        bcur.enc_hash(),
        "N346K5UST49Z39MWJTKFMWW3FXXHPLEYTWCFV0L8C5S49WQW8E7SQD25J2"
    );
    assert_eq!(bcur.len(), 1);
    assert_eq!(
        bcur.full(Some(858)).as_deref(),
        Some("UR:BYTES/TQ38QUMZWNLSZQSRQSZSVPCGPY9QKRQDPC83QYGJZV2P29SHRQV35XCUR53MQY6T")
    );
    assert_eq!(decode_legacy_bcur(&[&bcur.part(0)]).unwrap(), small);

    // 3. BC-UR 2.0 single-part cross-check against microur UREncoder
    let ur1 = CryptoPsbtEncoder::new(&small, 100).unwrap();
    assert_eq!(ur1.seq_len(), 1);
    assert!(ur1.is_single_part());
    let single = ur1.frame(0);
    assert_eq!(
        single,
        "UR:CRYPTO-PSBT/HDCPJOJKIDJYZMADAOAXAAAHAMATAYASBKBDBNBTBABSBEBYBGBWBBBZCMCHCSCFCYCWCECALETAGYDM"
    );
    let (kind, decoded_cbor) = ur::decode(&single).unwrap();
    assert_eq!(kind, ur::ur::Kind::SinglePart);
    assert_eq!(decode_cbor_bytes(&decoded_cbor).unwrap(), small.as_slice());

    // 4. BC-UR 2.0 multi-part + fountain frames 1..=6 cross-check against microur UREncoder
    let ur2 = CryptoPsbtEncoder::new(&small, 15).unwrap();
    assert_eq!(ur2.seq_len(), 3);
    let expected_frames = [
        "UR:CRYPTO-PSBT/1-3/LPADAXCSDKCYLETAGYDMGSHDCPJOJKIDJYZMADAOAXAAAHVLSBTSDW",
        "UR:CRYPTO-PSBT/2-3/LPAOAXCSDKCYLETAGYDMGSAMATAYASBKBDBNBTBABSBEBYFZFPLRFW",
        "UR:CRYPTO-PSBT/3-3/LPAXAXCSDKCYLETAGYDMGSBGBWBBBZCMCHCSCFCYCWCECATBDKFTCF",
        "UR:CRYPTO-PSBT/4-3/LPAAAXCSDKCYLETAGYDMGSGEEHIEIYJYIAVDCSCSCSCSCSLTCFWZWY",
        "UR:CRYPTO-PSBT/5-3/LPAHAXCSDKCYLETAGYDMGSHDCPJOJKIDJYZMADAOAXAAAHRSIMFYDW",
        "UR:CRYPTO-PSBT/6-3/LPAMAXCSDKCYLETAGYDMGSGEEHIEIYJYIAVDCSCSCSCSCSPTGAFRJT",
    ];
    for (idx, expected) in expected_frames.iter().enumerate() {
        assert_eq!(ur2.frame(idx), *expected, "frame {idx} mismatch");
    }
}

#[test]
fn base64_chunking_and_round_trip() {
    let psbt = synthetic_psbt(600);
    let enc = Base64Encoder::new(&psbt, 300);
    assert_eq!(enc.full(Some(500)), None);
    assert!(enc.full(Some(1000)).is_some());
    assert_eq!(enc.len(), 3);

    let mut reassembled = String::new();
    for i in 0..enc.len() {
        let p = enc.part(i);
        let prefix = format!("p{}of{} ", i + 1, enc.len());
        assert!(p.starts_with(&prefix));
        reassembled.push_str(&p[prefix.len()..]);
    }
    assert_eq!(enc.part(enc.len()), enc.part(0));
    let decoded = STANDARD.decode(&reassembled).unwrap();
    assert_eq!(decoded, psbt);
}

#[test]
fn legacy_bcur_multipart_and_tamper_checks() {
    for size in [200, 600, 4096] {
        let psbt = synthetic_psbt(size);
        let enc = LegacyBcurEncoder::new(&psbt, 300);
        let parts: Vec<String> = (0..enc.len()).map(|i| enc.part(i)).collect();
        // Reverse order to verify order-independent assembly
        let reversed_refs: Vec<&str> = parts.iter().rev().map(String::as_str).collect();
        let decoded = decode_legacy_bcur(&reversed_refs).unwrap();
        assert_eq!(decoded, psbt, "size {size} round-trip failed");
    }

    // Tampered payload must fail checksum
    let psbt = synthetic_psbt(200);
    let enc = LegacyBcurEncoder::new(&psbt, 200);
    let mut tampered = enc.part(0);
    let last = tampered.pop().unwrap();
    tampered.push(if last == 'Q' { 'P' } else { 'Q' });
    let mut parts: Vec<String> = (0..enc.len()).map(|i| enc.part(i)).collect();
    parts[0] = tampered;
    let refs: Vec<&str> = parts.iter().map(String::as_str).collect();
    assert_eq!(decode_legacy_bcur(&refs), Err(Error::InvalidLegacyBcur));
}

#[test]
fn crypto_psbt_fountain_round_trip_with_drops() {
    for (size, frag_len) in [(200, 100), (600, 120), (4096, 200)] {
        let psbt = synthetic_psbt(size);
        let enc = CryptoPsbtEncoder::new(&psbt, frag_len).unwrap();
        assert!(enc.seq_len() > 1);

        // Drop every even-indexed frame so decoder must use fountain XOR frames
        let mut decoder = ur::Decoder::default();
        let mut idx = 0usize;
        while !decoder.complete() {
            let frame = enc.frame(idx);
            assert!(frame.starts_with("UR:CRYPTO-PSBT/"));
            if idx % 2 == 1 || idx >= enc.seq_len() {
                decoder.receive(&frame).unwrap();
            }
            idx += 1;
            assert!(
                idx < 500,
                "fountain decoder did not converge for size {size}"
            );
        }
        assert_eq!(decoder.ur_type(), Some("crypto-psbt"));
        let cbor = decoder.message().unwrap().unwrap();
        let recovered = decode_cbor_bytes(&cbor).unwrap();
        assert_eq!(recovered, psbt.as_slice());
    }
}

#[test]
fn psbt_qr_facade_and_tick_determinism() {
    let psbt = synthetic_psbt(600);
    for fmt in [QrFormat::Text, QrFormat::CryptoPsbt, QrFormat::LegacyBcur] {
        let qr = PsbtQr::new(fmt, &psbt, 200).unwrap();
        assert_eq!(qr.format(), fmt);
        assert!(qr.is_animated());

        // The frame of a tick is the frame of its index, and the index of a tick is the
        // tick by the rate: the ticks before the first rate change show the first frame
        let at_tick = |tick: u64| qr.part_at((tick / DEFAULT_RATE_MS) as usize);
        assert_eq!(at_tick(0), at_tick(DEFAULT_RATE_MS - 1));
        assert_eq!(at_tick(0), qr.part_at(0));
        assert_ne!(at_tick(0), at_tick(DEFAULT_RATE_MS));
        assert_eq!(at_tick(DEFAULT_RATE_MS), qr.part_at(1));
    }

    assert_eq!(
        PsbtQr::new(QrFormat::Text, b"", 200),
        Err(Error::EmptyPayload)
    );
    assert_eq!(
        PsbtQr::new(QrFormat::CryptoPsbt, &psbt, 0),
        Err(Error::InvalidPartLen)
    );
}

/// The codes the legacy drew for the transactions it signed from its card, against the
/// atlas of 2026-12-10: made with `FRAME_SIZE` as the legacy makes them, and taken as the
/// legacy took them. Its three moments each signed another transaction, which the atlas
/// keeps by its code alone: each is taken back out by a decoder that is not an encoder's
/// (base64, `decode_legacy_bcur`, the fountain decoder of the `ur` crate), and what the
/// encoders make of it must be the atlas, byte for byte.
#[test]
fn the_frames_of_the_atlas() {
    let text = unhex(legacy::TEXT_PSBT_HEX);
    assert_eq!(
        STANDARD.encode(&text),
        legacy::TEXT,
        "the Text code is the base64 of it"
    );
    // two parts the legacy would show one after the other (356 characters at 178), and one
    // code holds it: the screen shows it whole, and no part follows
    let qr = PsbtQr::new(QrFormat::Text, &text, 300).unwrap();
    assert_eq!(qr.full(Some(858)).as_deref(), Some(legacy::TEXT));
    assert_eq!(qr.seq_len(), 2);

    let bcur = unhex(legacy::BCUR_PSBT_HEX);
    assert_eq!(
        decode_legacy_bcur(&[legacy::BCUR]).unwrap(),
        bcur,
        "the Legacy BCUR code is it"
    );
    // as in Text: two parts of 219 characters, and one code holds it
    let qr = PsbtQr::new(QrFormat::LegacyBcur, &bcur, 300).unwrap();
    assert_eq!(qr.full(Some(858)).as_deref(), Some(legacy::BCUR));
    assert_eq!(qr.seq_len(), 2);

    let crypto = unhex(legacy::CRYPTO_PSBT_HEX);
    // its fragments 1-2 and 2-2 are the transaction, whole
    let mut decoder = ur::Decoder::default();
    decoder.receive(legacy::CRYPTO[0]).unwrap();
    decoder.receive(legacy::CRYPTO[1]).unwrap();
    assert!(decoder.complete());
    assert_eq!(decoder.ur_type(), Some("crypto-psbt"));
    let cbor = decoder.message().unwrap().unwrap();
    assert_eq!(
        decode_cbor_bytes(&cbor).unwrap(),
        crypto.as_slice(),
        "the fountain is of it"
    );

    // a sequence of two, as the legacy's: the length of a part is balanced over the bytes of
    // the PSBT before the UR encoder takes it (266 bytes at 300 give 266, not 300)
    let qr = PsbtQr::new(QrFormat::CryptoPsbt, &crypto, 300).unwrap();
    assert_eq!(qr.seq_len(), 2);
    assert!(qr.is_animated());
    for (idx, frame) in legacy::CRYPTO.iter().enumerate() {
        assert_eq!(qr.part_at(idx), *frame, "frame {idx}");
    }
    for (seq, frame) in legacy::DECODED {
        let idx: usize = seq.split('-').next().unwrap().parse::<usize>().unwrap() - 1;
        assert_eq!(qr.part_at(idx), frame, "the frame the atlas read, {seq}");
    }
}

/// A PSBT no form holds in one code, against what the encoder classes of the legacy make
/// of it: every part of Text and of Legacy BCUR once, then from the first, as `part` wraps;
/// and twelve frames of the fountain of Crypto-psbt, a sequence of four that counts on. What
/// the decoders make of the parts is the PSBT again.
#[test]
fn the_frames_of_a_psbt_no_code_holds() {
    let long = unhex(legacy::LONG_PSBT_HEX);

    let qr = PsbtQr::new(QrFormat::Text, &long, 300).unwrap();
    assert_eq!(qr.full(Some(858)), None, "no code holds it");
    assert_eq!(qr.seq_len(), legacy::LONG_TEXT.len());
    for (idx, part) in legacy::LONG_TEXT.iter().enumerate() {
        assert_eq!(qr.part_at(idx), *part, "Text, part {}", idx + 1);
    }
    assert_eq!(
        qr.part_at(legacy::LONG_TEXT.len()),
        legacy::LONG_TEXT[0],
        "Text starts over"
    );
    let mut reassembled = String::new();
    for part in legacy::LONG_TEXT {
        reassembled.push_str(&part[6..]);
    }
    assert_eq!(STANDARD.decode(reassembled).unwrap(), long);

    let qr = PsbtQr::new(QrFormat::LegacyBcur, &long, 300).unwrap();
    assert_eq!(qr.full(Some(858)), None, "no code holds it");
    assert_eq!(qr.seq_len(), legacy::LONG_BCUR.len());
    for (idx, part) in legacy::LONG_BCUR.iter().enumerate() {
        assert_eq!(qr.part_at(idx), *part, "Legacy BCUR, part {}", idx + 1);
    }
    assert_eq!(
        qr.part_at(legacy::LONG_BCUR.len()),
        legacy::LONG_BCUR[0],
        "Legacy BCUR starts over"
    );
    assert_eq!(decode_legacy_bcur(&legacy::LONG_BCUR).unwrap(), long);

    let qr = PsbtQr::new(QrFormat::CryptoPsbt, &long, 300).unwrap();
    assert_eq!(qr.full(Some(858)), None, "the fountain is never whole");
    assert_eq!(qr.seq_len(), 4);
    for (idx, frame) in legacy::LONG_CRYPTO.iter().enumerate() {
        assert_eq!(qr.part_at(idx), *frame, "Crypto-psbt, frame {idx}");
    }
    let mut decoder = ur::Decoder::default();
    let mut idx = 0;
    while !decoder.complete() {
        decoder.receive(&qr.part_at(idx)).unwrap();
        idx += 1;
        assert!(idx < 500, "the fountain decoder did not converge");
    }
    let cbor = decoder.message().unwrap().unwrap();
    assert_eq!(decode_cbor_bytes(&cbor).unwrap(), long.as_slice());
}

#[test]
fn cached_fountain_matches_fresh_encoder_across_access_patterns() {
    let psbt = synthetic_psbt(600);
    let enc = CryptoPsbtEncoder::new(&psbt, 120).unwrap();
    assert!(enc.seq_len() > 1);

    // Reference frames from a fresh ur::Encoder stepped sequentially
    let mut reference = Vec::with_capacity(200);
    let mut fresh =
        ur::Encoder::new(enc.cbor_payload(), 120, specte_qr_encode::CRYPTO_PSBT_TYPE).unwrap();
    for _ in 0..200 {
        let mut s = fresh.next_part().unwrap();
        s.make_ascii_uppercase();
        reference.push(s);
    }

    // Sequential 0..200
    for (idx, expected) in reference.iter().enumerate() {
        assert_eq!(enc.frame(idx), *expected, "sequential frame {idx}");
    }

    // Repeated index, backward jump, forward jump, sequential again
    for idx in [199, 199, 0, 1, 50, 50, 51, 17, 18, 19, 150, 12, 199] {
        assert_eq!(enc.frame(idx), reference[idx], "pattern frame {idx}");
    }

    // Clone and PartialEq are independent of internal fountain cache state
    let cloned = enc.clone();
    assert_eq!(enc, cloned);
    assert_eq!(cloned.frame(0), reference[0]);
    assert_eq!(cloned.frame(75), reference[75]);
    assert_eq!(enc, cloned);
}
