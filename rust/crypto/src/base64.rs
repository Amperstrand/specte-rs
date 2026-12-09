//! Base64 of the wire. The `bitcoin` crate offers it under `std` only, and the PSBT the
//! host sends and gets is base64 on the line of a device without an operating system, so
//! the codec is here: the standard alphabet, with padding, and a decoder that refuses
//! everything else. A request may carry line breaks and spaces: they are dropped before
//! the text is decoded ([`without_whitespace`]), as the legacy's decoder skips them.

use alloc::string::String;
use alloc::vec::Vec;

/// The standard alphabet of RFC 4648.
const ALPHABET: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

/// The text without the whitespace of the line (line breaks, tabs and spaces).
pub fn without_whitespace(text: &str) -> String {
    text.chars().filter(|c| !c.is_ascii_whitespace()).collect()
}

/// The bytes a base64 text stands for. `None` for a character outside the alphabet (the
/// legacy skips one: a decision, the device refuses what it did not read whole), a length
/// that is not a multiple of four, or padding followed by more text.
pub fn decode(text: &str) -> Option<Vec<u8>> {
    let bytes = text.as_bytes();
    if !bytes.len().is_multiple_of(4) {
        return None;
    }
    let mut out = Vec::with_capacity(bytes.len() / 4 * 3);
    let mut chunk = [0u8; 4];
    for (at, piece) in bytes.chunks(4).enumerate() {
        let last = at == bytes.len() / 4 - 1;
        let pads = piece.iter().rev().take_while(|b| **b == b'=').count();
        if pads > 2 || (pads > 0 && !last) || (pads > 0 && piece[..4 - pads].contains(&b'=')) {
            return None;
        }
        for (i, b) in piece.iter().enumerate() {
            let value = match b {
                b'A'..=b'Z' => b - b'A',
                b'a'..=b'z' => b - b'a' + 26,
                b'0'..=b'9' => b - b'0' + 52,
                b'+' => 62,
                b'/' => 63,
                b'=' if i >= 4 - pads => 0,
                _ => return None,
            };
            chunk[i] = value;
        }
        let trio = [
            chunk[0] << 2 | chunk[1] >> 4,
            chunk[1] << 4 | chunk[2] >> 2,
            chunk[2] << 6 | chunk[3],
        ];
        out.extend_from_slice(&trio[..3 - pads]);
    }
    Some(out)
}

/// The base64 text of `bytes`, with padding.
pub fn encode(bytes: &[u8]) -> String {
    let mut out = String::with_capacity(bytes.len().div_ceil(3) * 4);
    for piece in bytes.chunks(3) {
        let b = [
            piece[0],
            *piece.get(1).unwrap_or(&0),
            *piece.get(2).unwrap_or(&0),
        ];
        out.push(ALPHABET[(b[0] >> 2) as usize] as char);
        out.push(ALPHABET[((b[0] & 3) << 4 | b[1] >> 4) as usize] as char);
        out.push(if piece.len() > 1 {
            ALPHABET[((b[1] & 15) << 2 | b[2] >> 6) as usize] as char
        } else {
            '='
        });
        out.push(if piece.len() > 2 {
            ALPHABET[(b[2] & 63) as usize] as char
        } else {
            '='
        });
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Every length, both ways, and the two test vectors of RFC 4648.
    #[test]
    fn round_trip() {
        for len in 0..=70 {
            let bytes: Vec<u8> = (0..len as u8)
                .map(|i| i.wrapping_mul(37).wrapping_add(len as u8))
                .collect();
            let text = encode(&bytes);
            assert_eq!(decode(&text).as_deref(), Some(&bytes[..]), "length {len}");
        }
        assert_eq!(encode(b""), "");
        assert_eq!(encode(b"f"), "Zg==");
        assert_eq!(encode(b"fo"), "Zm8=");
        assert_eq!(encode(b"foo"), "Zm9v");
        assert_eq!(encode(b"foob"), "Zm9vYg==");
        assert_eq!(encode(b"fooba"), "Zm9vYmE=");
        assert_eq!(encode(b"foobar"), "Zm9vYmFy");
    }

    /// What the line of a host must never be read as: loose padding, other alphabets,
    /// whitespace, and text of the wrong length.
    #[test]
    fn the_decoder_refuses_what_is_not_the_standard_alphabet() {
        for bad in [
            "Zg",
            "Zg=",
            "Zg===",
            "Z===g",
            "Zm9vYg==Zm9v",
            "Zm9v Yg==",
            "Zm9v\n",
            "Zm9-",
            "Zm9_",
            "Zg==Zg==",
            "====",
            "Zg===Zg==",
        ] {
            assert!(decode(bad).is_none(), "{bad:?}");
        }
        assert_eq!(decode("Zg==").as_deref(), Some(&b"f"[..]));
        assert_eq!(decode("====").map(|v| v.len()), None);
    }
}
