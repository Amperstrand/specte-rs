//! What the tests of `rust/crypto` read to see what a wipe left (`INV.no-byte-left`), on
//! the encoders and the decoder: a buffer of theirs that is let go is let go as zeros.
//! What it cannot see is what a copy inside the `ur` crate holds (`fountain::Encoder`):
//! that crate has no wipe, and is let go as it is.

// The dump is written for the edition 2021 of `rust/crypto`: here its unsafe calls are
// said to be what they are there.
#[allow(unsafe_op_in_unsafe_fn)]
mod freed {
    include!("../../crypto/tests/support/freed.rs");
}

#[global_allocator]
static DUMP: freed::Dumping = freed::Dumping;

use freed::Freed;
use specte_qr_encode::{Base64Encoder, CryptoPsbtEncoder, LegacyBcurEncoder, PsbtQrDecoder};
use zeroize::Zeroizing;

fn unique_psbt(size: usize) -> Vec<u8> {
    let mut out = Vec::with_capacity(size);
    out.extend_from_slice(b"psbt\xff");
    let mut state: u32 = 0xCAFE_BABE;
    while out.len() < size {
        state = state.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        out.push((state >> 24) as u8);
    }
    out.truncate(size);
    out
}

/// That the dump sees what is let go as it was, and nothing of what is wiped first: what
/// the tests here read is not a dump that keeps nothing.
#[test]
fn the_dump_sees_a_copy_let_go_as_it_was_and_nothing_of_one_wiped() {
    let secret = b"0123456789abcdef0123456789abcdef";
    let copy = String::from_utf8(secret.to_vec()).expect("text");
    Freed::arm(&[secret], &[], &[]);
    drop(copy);
    Freed::disarm();
    assert_eq!(Freed::evicted(), 0);
    assert_eq!(Freed::holding()[0].len(), 1);

    let copy = Zeroizing::new(String::from_utf8(secret.to_vec()).expect("text"));
    Freed::arm(&[secret], &[], &[]);
    drop(copy);
    Freed::disarm();
    assert_eq!(Freed::evicted(), 0);
    assert!(Freed::holding()[0].is_empty());
}

#[test]
fn base64_encoder_wipes_encoded_buffer_on_drop() {
    let psbt = unique_psbt(180);
    let enc = Base64Encoder::new(&psbt, 120);
    let encoded_addr = enc.encoded().as_ptr() as usize;
    let secret = enc.encoded().as_bytes().to_vec();

    Freed::arm(&[&secret[..32]], &[], &[encoded_addr]);
    drop(enc);
    Freed::disarm();

    assert_eq!(Freed::evicted(), 0);
    assert!(
        Freed::holding()[0].is_empty(),
        "Base64Encoder leaked encoded bytes on drop"
    );
    let dumped = Freed::at(encoded_addr).expect("encoded buffer was freed");
    assert!(
        dumped.iter().all(|&b| b == 0),
        "Base64Encoder buffer was not zeroed before free"
    );
}

#[test]
fn legacy_bcur_encoder_wipes_payload_and_hash_on_drop() {
    let psbt = unique_psbt(180);
    let enc = LegacyBcurEncoder::new(&psbt, 120);
    let payload_addr = enc.payload().as_ptr() as usize;
    let hash_addr = enc.enc_hash().as_ptr() as usize;
    let payload_secret = enc.payload().as_bytes()[..32].to_vec();
    let hash_secret = enc.enc_hash().as_bytes()[..32].to_vec();

    Freed::arm(
        &[&payload_secret, &hash_secret],
        &[],
        &[payload_addr, hash_addr],
    );
    drop(enc);
    Freed::disarm();

    assert_eq!(Freed::evicted(), 0);
    assert!(
        Freed::holding()[0].is_empty(),
        "LegacyBcurEncoder leaked payload on drop"
    );
    assert!(
        Freed::holding()[1].is_empty(),
        "LegacyBcurEncoder leaked hash on drop"
    );
    assert!(
        Freed::at(payload_addr)
            .expect("payload buffer freed")
            .iter()
            .all(|&b| b == 0)
    );
    assert!(
        Freed::at(hash_addr)
            .expect("hash buffer freed")
            .iter()
            .all(|&b| b == 0)
    );
}

#[test]
fn crypto_psbt_encoder_wipes_cbor_and_cached_frames_on_drop() {
    let psbt = unique_psbt(240);
    let enc = CryptoPsbtEncoder::new(&psbt, 80).unwrap();
    let cbor_addr = enc.cbor_payload().as_ptr() as usize;
    let cbor_secret = enc.cbor_payload()[..32].to_vec();

    // The frames are read before the dump is armed: their text is the copy of the test's.
    // What is let go with the encoder is the frame it cached, and the buffer of the CBOR.
    // Not read here: the fragments the `ur` crate keeps inside its encoder, which are
    // let go as they are.
    let f1 = enc.frame(1);
    let f1_secret = f1.as_bytes()[..32].to_vec();
    drop(f1);

    Freed::arm(&[&cbor_secret, &f1_secret], &[], &[cbor_addr]);
    drop(enc);
    Freed::disarm();

    assert_eq!(Freed::evicted(), 0);
    let dumped_cbor = Freed::at(cbor_addr).expect("cbor buffer freed");
    assert!(
        dumped_cbor.iter().all(|&b| b == 0),
        "CryptoPsbtEncoder cbor buffer was not zeroed before free"
    );
    assert!(
        Freed::holding()[1].is_empty(),
        "CryptoPsbtEncoder leaked cached uppercase frame on drop"
    );
}

#[test]
fn decoder_wipes_accumulated_text_and_bcur_parts_on_drop_and_reset() {
    let psbt = unique_psbt(400);

    // 1. Text multipart accumulation wiped on drop
    let b64 = Base64Encoder::new(&psbt, 150);
    assert!(b64.len() >= 2);
    let part0 = b64.part(0);
    let chunk0 = part0.split_once(' ').unwrap().1.as_bytes()[..32].to_vec();
    let mut dec = PsbtQrDecoder::new();
    assert_eq!(dec.receive(&part0).unwrap(), None);

    Freed::arm(&[&chunk0], &[], &[]);
    drop(dec);
    Freed::disarm();

    assert_eq!(Freed::evicted(), 0);
    assert!(
        Freed::holding()[0].is_empty(),
        "PsbtQrDecoder leaked accumulated Text part on drop"
    );

    // 2. Legacy BC-UR multipart accumulation wiped on reset
    let bcur = LegacyBcurEncoder::new(&psbt, 200);
    assert!(bcur.len() >= 2);
    let bpart0 = bcur.part(0);
    let bchunk0 = bpart0.rsplit_once('/').unwrap().1.as_bytes()[..32].to_vec();
    let mut dec = PsbtQrDecoder::new();
    assert_eq!(dec.receive(&bpart0).unwrap(), None);

    Freed::arm(&[&bchunk0], &[], &[]);
    dec.reset();
    Freed::disarm();

    assert_eq!(Freed::evicted(), 0);
    assert!(
        Freed::holding()[0].is_empty(),
        "PsbtQrDecoder leaked accumulated LegacyBcur part on reset"
    );
}

#[test]
fn decoder_wipes_oversized_payload_and_parts_on_limit_error() {
    use specte_qr_encode::{DecoderLimits, Error};

    // 102 bytes are 136 characters in base64: more than the limit of the payload, and few
    // enough to be decoded before they are refused
    let psbt = unique_psbt(102);
    let b64 = Base64Encoder::new(&psbt, 60);
    assert!(b64.len() >= 2);
    let mut dec = PsbtQrDecoder::with_limits(DecoderLimits {
        max_payload_bytes: 100,
        ..DecoderLimits::DEFAULT
    });

    let part0 = b64.part(0);
    let chunk0 = part0.split_once(' ').unwrap().1.as_bytes()[..32].to_vec();
    let raw_secret = psbt[..32].to_vec();
    assert_eq!(dec.receive(&part0), Ok(None));

    Freed::arm(&[&chunk0, &raw_secret], &[], &[]);
    let mut last_err = None;
    for i in 1..b64.len() {
        if let Err(err) = dec.receive(&b64.part(i)) {
            last_err = Some(err);
            break;
        }
    }
    Freed::disarm();

    assert_eq!(
        last_err,
        Some(Error::PayloadTooLarge {
            bytes: psbt.len(),
            max: 100
        })
    );
    assert_eq!(Freed::evicted(), 0);
    assert!(
        Freed::holding()[0].is_empty(),
        "PsbtQrDecoder leaked accumulated Text part on PayloadTooLarge reset"
    );
    assert!(
        Freed::holding()[1].is_empty(),
        "PsbtQrDecoder leaked decoded payload bytes on PayloadTooLarge"
    );
}
