use base64::Engine as _;
use base64::engine::general_purpose::STANDARD;
use specte_qr_encode::{
    Base64Encoder, CryptoPsbtEncoder, DEFAULT_RATE_MS, Error, LegacyBcurEncoder, PsbtQr, QrFormat,
    decode_cbor_bytes, decode_legacy_bcur,
};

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

        // Same tick produces identical frame
        let f0a = qr.frame_for_tick(0, DEFAULT_RATE_MS);
        let f0b = qr.frame_for_tick(499, DEFAULT_RATE_MS);
        let f1 = qr.frame_for_tick(500, DEFAULT_RATE_MS);
        assert_eq!(f0a, f0b);
        assert_ne!(f0a, f1);
        assert_eq!(f1, qr.part_at(1));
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
