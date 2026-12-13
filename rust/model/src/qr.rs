//! QR encoder of the `qrcode` widget rows: the `qrcodegen-no-heap` crate (ISO/IEC 18004),
//! in byte mode at error correction level M and with mask 0: the code of a payload is the one
//! the encoder written here drew until 2026-12-11, which held versions 1 to 10. Versions 1 to
//! 40 now: 2,331 bytes at that level where 213 were held before; a longer payload gives an
//! empty matrix and no code is drawn.

use alloc::vec;
use alloc::vec::Vec;
use qrcodegen_no_heap::{Mask, QrCode, QrCodeEcc, Version};

/// The code as rows of modules (true = dark); empty for no payload or one that does not fit.
/// The payload is bytes: text where it is text, and what is not (the compact SeedQR is the
/// entropy itself, src/keystore/ram.py:391).
pub fn encode(payload: &[u8]) -> Vec<Vec<bool>> {
    if payload.is_empty() {
        return vec![];
    }
    // the crate writes through two slices of its own size, and the data at the head of the first
    let room = Version::MAX.buffer_len();
    let mut data_and_scratch = vec![0u8; room.max(payload.len())];
    let mut codewords = vec![0u8; room];
    data_and_scratch[..payload.len()].copy_from_slice(payload);
    let code = QrCode::encode_binary(
        &mut data_and_scratch,
        payload.len(),
        &mut codewords,
        QrCodeEcc::Medium,
        Version::MIN,
        Version::MAX,
        Some(Mask::new(0)),
        false,
    );
    match code {
        Ok(code) => {
            let n = code.size();
            (0..n)
                .map(|y| (0..n).map(|x| code.get_module(x, y)).collect())
                .collect()
        }
        Err(_) => vec![],
    }
}
