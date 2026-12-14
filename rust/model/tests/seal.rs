//! Slice S0 and S1 tests for `specte_model::seal` and the golden legacy keystore fixture
//! (`rust/model/tests/keystore-of-the-legacy/`).
//!
//! Each test names the legacy line(s) it holds to (`fa39eb7`, read-only oracle).

use serde_json::Value;
use specte_model::seal::{
    aead_decrypt, aead_encrypt, compact_to_bytes, ct_eq, decrypt, encrypt, hmac_sha256,
    read_compact, sha256, tagged_hash, SealError, AES_BLOCK, IV_SIZE, MAC_SIZE,
};

const FIXTURE_JSON: &str = include_str!("keystore-of-the-legacy/fixture.json");
const LEGACY_SECRET: &[u8] = include_bytes!("keystore-of-the-legacy/keystore/secret");
const LEGACY_PIN: &[u8] = include_bytes!("keystore-of-the-legacy/keystore/pin");
const LEGACY_ENC_SECRET: &[u8] = include_bytes!("keystore-of-the-legacy/keystore/enc_secret");
const LEGACY_KEY_FILE: &[u8] = include_bytes!("keystore-of-the-legacy/keystore/reckless.abandon");

const TEST_MNEMONIC: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

fn unhex(s: &str) -> Vec<u8> {
    assert_eq!(s.len() % 2, 0);
    (0..s.len() / 2)
        .map(|i| u8::from_str_radix(&s[2 * i..2 * i + 2], 16).unwrap())
        .collect()
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

fn assert_sealed_file_format(raw: &[u8], expected_len: usize, name: &str) {
    assert_eq!(raw.len(), expected_len, "{name}: exact file length");
    assert!(
        raw.len() >= 1 + IV_SIZE + AES_BLOCK + MAC_SIZE,
        "{name}: shorter than minimum sealed file"
    );
    assert_eq!(
        raw[0], 0x00,
        "{name}: keystore passes adata=b\"\" (ram.py:90)"
    );
    let ct_len = raw.len() - 1 - IV_SIZE - MAC_SIZE;
    assert!(
        ct_len > 0 && ct_len % AES_BLOCK == 0,
        "{name}: ciphertext block alignment"
    );
}

/// Slice S0 fixture proof: holds to `src/keystore/ram.py:90,155-163`,
/// `src/keystore/flash.py:49-63,127-145,161-186,227-268`, and `src/helpers.py:33-106`.
#[test]
fn golden_legacy_keystore_fixture_matches_format_verifier_and_test_mnemonic() {
    let fixture: Value = serde_json::from_str(FIXTURE_JSON).unwrap();
    assert_eq!(
        fixture["legacy_commit"].as_str().unwrap(),
        "fa39eb7f9787c59a2a7f47e7970b2f281be606cd"
    );
    assert_eq!(fixture["network"].as_str().unwrap(), "regtest");
    // the words are the repository's test mnemonic: the phrase and the fingerprint of the spec
    let spec: Value = serde_json::from_str(include_str!("../spec.json")).unwrap();
    assert_eq!(
        spec["test_mnemonic"]["phrase"].as_str().unwrap(),
        TEST_MNEMONIC
    );
    assert_eq!(fixture["fingerprint"].as_str().unwrap(), "73c5da0a");
    assert_eq!(
        spec["test_mnemonic"]["fingerprint"].as_str().unwrap(),
        fixture["fingerprint"].as_str().unwrap()
    );
    assert_eq!(fixture["pin_attempts_max"].as_u64().unwrap(), 10);
    assert_eq!(fixture["pin_attempts_left"].as_u64().unwrap(), 10);

    let pin = fixture["pin"].as_str().unwrap();
    assert_eq!(pin, "1234");

    assert_eq!(
        LEGACY_SECRET.len(),
        32,
        "secret is 32 bytes in clear (ram.py:158)"
    );
    assert_sealed_file_format(LEGACY_PIN, 177, "pin");
    assert_sealed_file_format(LEGACY_ENC_SECRET, 97, "enc_secret");
    assert_sealed_file_format(LEGACY_KEY_FILE, 145, "reckless.abandon");

    for (name, raw) in [
        ("secret", LEGACY_SECRET),
        ("pin", LEGACY_PIN),
        ("enc_secret", LEGACY_ENC_SECRET),
        ("reckless.abandon", LEGACY_KEY_FILE),
    ] {
        let meta = &fixture["files"][name];
        assert_eq!(raw.len(), meta["len"].as_u64().unwrap() as usize, "{name}");
        assert_eq!(
            hex(&sha256(raw)),
            meta["sha256"].as_str().unwrap(),
            "{name}"
        );
    }

    let secret: [u8; 32] = LEGACY_SECRET.try_into().unwrap();
    let draws = fixture["random_sequence"]["draws"].as_array().unwrap();
    assert_eq!(draws.len(), 8);
    assert_eq!(hex(&secret), draws[0]["hex"].as_str().unwrap());

    let (pin_adata, pin_plain) = aead_decrypt(LEGACY_PIN, &secret).unwrap();
    assert!(pin_adata.is_empty(), "pin file has empty adata (ram.py:90)");
    let pin_text = core::str::from_utf8(&pin_plain).unwrap();
    assert_eq!(pin_text, fixture["pin_json"].as_str().unwrap());

    let pin_obj: Value = serde_json::from_str(pin_text).unwrap();
    let verifier_hex = pin_obj["pin"].as_str().unwrap();
    let verifier = unhex(verifier_hex);
    assert_eq!(
        verifier.len(),
        32,
        "PIN verifier is 32 bytes (flash.py:177-178)"
    );
    assert_eq!(verifier_hex, fixture["pin_verifier"].as_str().unwrap());
    assert_eq!(pin_obj["pin_attempts_max"].as_u64().unwrap(), 10);
    assert_eq!(pin_obj["pin_attempts_left"].as_u64().unwrap(), 10);

    let pin_hmac_key = tagged_hash("pin", &secret);
    let computed_verifier = hmac_sha256(&pin_hmac_key, &[pin.as_bytes()]);
    assert!(ct_eq(&computed_verifier, &verifier));
    assert!(!ct_eq(&hmac_sha256(&pin_hmac_key, &[b"9999"]), &verifier));

    let mut pin_material = Vec::with_capacity(32 + pin.len());
    pin_material.extend_from_slice(&secret);
    pin_material.extend_from_slice(pin.as_bytes());
    let pin_secret = tagged_hash("pin", &pin_material);

    let (enc_adata, enc_plain) = aead_decrypt(LEGACY_ENC_SECRET, &pin_secret).unwrap();
    assert!(enc_adata.is_empty());
    assert_eq!(enc_plain.len(), 32, "enc_secret is 32 bytes (flash.py:183)");
    assert_eq!(hex(&enc_plain), draws[3]["hex"].as_str().unwrap());
    let enc_secret: [u8; 32] = enc_plain.as_slice().try_into().unwrap();

    let (key_adata, words_plain) = aead_decrypt(LEGACY_KEY_FILE, &enc_secret).unwrap();
    assert!(key_adata.is_empty());
    let words = core::str::from_utf8(&words_plain).unwrap();
    assert_eq!(words, TEST_MNEMONIC);
    assert_eq!(
        hex(&sha256(words.as_bytes())),
        fixture["words_sha256"].as_str().unwrap()
    );

    let pin_iv: [u8; IV_SIZE] = unhex(draws[6]["hex"].as_str().unwrap()).try_into().unwrap();
    let enc_iv: [u8; IV_SIZE] = unhex(draws[4]["hex"].as_str().unwrap()).try_into().unwrap();
    let key_iv: [u8; IV_SIZE] = unhex(draws[7]["hex"].as_str().unwrap()).try_into().unwrap();
    assert_eq!(
        aead_encrypt(&secret, b"", pin_text.as_bytes(), &pin_iv),
        LEGACY_PIN
    );
    assert_eq!(
        aead_encrypt(&pin_secret, b"", &enc_secret, &enc_iv),
        LEGACY_ENC_SECRET
    );
    assert_eq!(
        aead_encrypt(&enc_secret, b"", TEST_MNEMONIC.as_bytes(), &key_iv),
        LEGACY_KEY_FILE
    );
}

/// Slice S1: sealed empty file — holds to `src/helpers.py:39-49,70-106` and `src/keystore/ram.py:90`.
#[test]
fn sealed_empty_file_has_no_iv_or_ciphertext_and_round_trips() {
    let key = [0x11u8; 32];
    let iv_a = [0xa0u8; IV_SIZE];
    let iv_b = [0x55u8; IV_SIZE];

    let sealed_a = aead_encrypt(&key, b"", b"", &iv_a);
    let sealed_b = aead_encrypt(&key, b"", b"", &iv_b);
    assert_eq!(sealed_a.len(), 1 + MAC_SIZE);
    assert_eq!(sealed_a[0], 0x00);
    assert_eq!(
        sealed_a, sealed_b,
        "empty plaintext consumes no IV (helpers.py:79-80)"
    );

    let (adata, plain) = aead_decrypt(&sealed_a, &key).unwrap();
    assert!(adata.is_empty());
    assert!(plain.is_empty());

    let raw_ct = encrypt(b"", &key, &iv_a);
    assert_eq!(raw_ct.len(), IV_SIZE + AES_BLOCK);
    assert_eq!(&raw_ct[..IV_SIZE], &iv_a);
    assert!(decrypt(&raw_ct, &key).unwrap().is_empty());
}

/// Slice S1: sealed 32-byte file — holds to `src/helpers.py:45-48,61-67,70-106`
/// and `src/keystore/flash.py:182-186`.
#[test]
fn sealed_32_byte_file_adds_full_padding_block_and_round_trips() {
    let key = [0x22u8; 32];
    let iv: [u8; IV_SIZE] = core::array::from_fn(|i| 0x60 + i as u8);
    let plain32: [u8; 32] = core::array::from_fn(|i| 0x40 + i as u8);

    let sealed = aead_encrypt(&key, b"", &plain32, &iv);
    assert_eq!(
        sealed.len(),
        1 + IV_SIZE + 48 + MAC_SIZE,
        "32-byte plaintext adds full 16-byte padding block (helpers.py:45-48)"
    );
    assert_eq!(sealed[0], 0x00);
    assert_eq!(&sealed[1..1 + IV_SIZE], &iv);

    let (adata, back) = aead_decrypt(&sealed, &key).unwrap();
    assert!(adata.is_empty());
    assert_eq!(back.as_slice(), &plain32);

    let plain15 = [0x01u8; 15];
    let sealed15 = aead_encrypt(&key, b"", &plain15, &iv);
    assert_eq!(sealed15.len(), 1 + IV_SIZE + AES_BLOCK + MAC_SIZE);
    assert_eq!(
        aead_decrypt(&sealed15, &key).unwrap().1.as_slice(),
        &plain15
    );

    let plain16 = [0x02u8; 16];
    let sealed16 = aead_encrypt(&key, b"", &plain16, &iv);
    assert_eq!(sealed16.len(), 1 + IV_SIZE + 2 * AES_BLOCK + MAC_SIZE);
    assert_eq!(
        aead_decrypt(&sealed16, &key).unwrap().1.as_slice(),
        &plain16
    );

    let mut with_marker = [0x00u8; 32];
    with_marker[0] = 0x80;
    with_marker[15] = 0x80;
    with_marker[31] = 0x80;
    let sealed_marker = aead_encrypt(&key, b"", &with_marker, &iv);
    assert_eq!(sealed_marker.len(), 97);
    assert_eq!(
        aead_decrypt(&sealed_marker, &key).unwrap().1.as_slice(),
        &with_marker
    );
}

/// Slice S1: flipped bit — holds to `src/helpers.py:91-97`.
#[test]
fn flipped_bit_in_any_byte_or_key_fails_closed() {
    let key = [0x33u8; 32];
    let iv = [0x77u8; IV_SIZE];
    let plain32: [u8; 32] = core::array::from_fn(|i| i as u8);

    for adata in [&b""[..], &b"sdiy\x00\x01\x02\x03\x04"[..]] {
        let sealed = aead_encrypt(&key, adata, &plain32, &iv);
        for pos in 0..sealed.len() {
            let mut tampered = sealed.clone();
            tampered[pos] ^= 1 << (pos % 8);
            let err = aead_decrypt(&tampered, &key).unwrap_err();
            assert_eq!(err, SealError::InvalidHmac, "pos={pos}");
            assert_eq!(err.class(), "Exception");
            assert_eq!(err.message(), "Invalid HMAC");
        }

        let mut wrong_key = key;
        wrong_key[31] ^= 0x01;
        assert_eq!(
            aead_decrypt(&sealed, &wrong_key),
            Err(SealError::InvalidHmac)
        );
    }
}

/// Slice S1: short and truncated files — holds to `src/helpers.py:52-67,85-106`
/// and `embit/compact.py:29-41`.
#[test]
fn short_or_truncated_files_fail_closed() {
    let key = [0x44u8; 32];
    let iv = [0x88u8; IV_SIZE];
    let plain32 = [0x99u8; 32];
    let sealed = aead_encrypt(&key, b"", &plain32, &iv);

    for cut in [0usize, 1, 15, 16, 31, 32, 33, 48, 64, sealed.len() - 1] {
        assert_eq!(
            aead_decrypt(&sealed[..cut], &key),
            Err(SealError::InvalidHmac),
            "truncated to {cut} bytes"
        );
    }

    let hmac_key = tagged_hash("hmac", &key);
    let with_mac = |payload: &[u8]| -> Vec<u8> {
        let mut out = payload.to_vec();
        out.extend_from_slice(&hmac_sha256(&hmac_key, &[payload]));
        out
    };

    assert_eq!(
        aead_decrypt(&with_mac(b""), &key),
        Err(SealError::EmptyStream),
        "empty payload under valid MAC (embit/compact.py:35)"
    );
    assert_eq!(
        aead_decrypt(&with_mac(b"\x10ab"), &key),
        Err(SealError::InvalidLength),
        "short adata under valid MAC (helpers.py:102)"
    );
    assert_eq!(
        aead_decrypt(&with_mac(&[0x00; 16]), &key),
        Err(SealError::Iv),
        "15-byte IV under valid MAC (helpers.py:54-57)"
    );
    assert_eq!(
        aead_decrypt(&with_mac(&[0x00; 1 + IV_SIZE + 15]), &key),
        Err(SealError::BlockSize),
        "non-block ciphertext under valid MAC (helpers.py:58)"
    );

    for short in [0usize, 1, 15] {
        assert_eq!(decrypt(&vec![0u8; short], &key), Err(SealError::Iv));
    }
    assert!(decrypt(&[0u8; IV_SIZE], &key).unwrap().is_empty());
    for bad_len in [17usize, 31, 33] {
        assert_eq!(
            decrypt(&vec![0u8; bad_len], &key),
            Err(SealError::BlockSize)
        );
    }
}

/// Slice S1 primitives: holds to `src/helpers.py:33-36`, `src/keystore/flash.py:127-130`,
/// and `embit/compact.py:5-41`.
#[test]
fn primitives_match_legacy_definitions() {
    assert!(ct_eq(b"", b""));
    assert!(ct_eq(b"abcdef", b"abcdef"));
    assert!(!ct_eq(b"abcdef", b"abcde"));
    assert!(!ct_eq(b"abcdef", b"bbcdef"));
    assert!(!ct_eq(b"abcdef", b"abcdeg"));

    let tag_hash = sha256(b"pin");
    let mut manual = Vec::new();
    manual.extend_from_slice(&tag_hash);
    manual.extend_from_slice(&tag_hash);
    manual.extend_from_slice(LEGACY_SECRET);
    assert_eq!(tagged_hash("pin", LEGACY_SECRET), sha256(&manual));

    assert_eq!(compact_to_bytes(0), [0x00]);
    assert_eq!(compact_to_bytes(252), [0xfc]);
    assert_eq!(compact_to_bytes(253), [0xfd, 0xfd, 0x00]);
    assert_eq!(compact_to_bytes(65536), [0xfe, 0x00, 0x00, 0x01, 0x00]);
    assert_eq!(read_compact(&[0x00]), Ok((0, 1)));
    assert_eq!(read_compact(&[0x09]), Ok((9, 1)));
    assert_eq!(read_compact(&[0xfd, 0x01]), Ok((1, 2)));
    assert_eq!(read_compact(&[]), Err(SealError::EmptyStream));
}
