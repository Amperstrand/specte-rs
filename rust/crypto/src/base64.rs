//! Thin adapter over the `base64` crate (RFC 4648 standard alphabet, canonical padding,
//! strict trailing-bit rejection) preserving the legacy whitespace stripping
//! ([`without_whitespace`]) before decoding wire requests.

use alloc::string::String;
use alloc::vec::Vec;
use base64::engine::general_purpose::STANDARD;
use base64::Engine as _;

/// The text without the whitespace of the line (line breaks, tabs and spaces).
pub fn without_whitespace(text: &str) -> String {
    text.chars().filter(|c| !c.is_ascii_whitespace()).collect()
}

/// The bytes a base64 text stands for. `None` for any character outside the standard
/// alphabet, noncanonical trailing bits, loose/missing/excess padding, or wrong length.
pub fn decode(text: &str) -> Option<Vec<u8>> {
    STANDARD.decode(text).ok()
}

/// The base64 text of `bytes`, with canonical padding.
pub fn encode(bytes: &[u8]) -> String {
    STANDARD.encode(bytes)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Every length, both ways, and the RFC 4648 test vectors.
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
        assert_eq!(decode("").as_deref(), Some(&b""[..]));
        assert_eq!(encode(b"f"), "Zg==");
        assert_eq!(encode(b"fo"), "Zm8=");
        assert_eq!(encode(b"foo"), "Zm9v");
        assert_eq!(encode(b"foob"), "Zm9vYg==");
        assert_eq!(encode(b"fooba"), "Zm9vYmE=");
        assert_eq!(encode(b"foobar"), "Zm9vYmFy");
    }

    /// What the line of a host must never be read as: loose padding, other alphabets,
    /// whitespace, noncanonical trailing bits, and text of the wrong length.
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
            "Zh==",
            "Zj==",
            "Zm9=",
            "Zm+=",
        ] {
            assert!(decode(bad).is_none(), "{bad:?}");
        }
        assert_eq!(decode("Zg==").as_deref(), Some(&b"f"[..]));
        assert_eq!(decode("====").map(|v| v.len()), None);
    }

    #[test]
    fn large_payload_round_trip_with_line_wrapping() {
        let payload: Vec<u8> = (0..32_768usize)
            .map(|i| ((i * 131 + 17) & 0xff) as u8)
            .collect();
        let encoded = encode(&payload);
        let mut wrapped = String::with_capacity(encoded.len() + encoded.len() / 64 * 2);
        for chunk in encoded.as_bytes().chunks(64) {
            wrapped.push_str(core::str::from_utf8(chunk).unwrap());
            wrapped.push_str("\r\n");
        }
        assert!(decode(&wrapped).is_none());
        let cleaned = without_whitespace(&wrapped);
        assert_eq!(decode(&cleaned).as_deref(), Some(&payload[..]));
    }
}
