//! Hex as the legacy reads it (`binascii.unhexlify`): two digits to a byte. Until this
//! module the model read it three ways of its own. What they share is one digit at a
//! time ([`nibble`]); what each keeps is its own contract: [`unhex_lower_only`] refuses
//! the uppercase a compact SeedQR never has, [`unhex_ascii`] takes either case, and
//! [`unhex_32`] wants exactly 32 bytes.

use alloc::vec::Vec;

/// One digit of hex: `0-9`, `a-f`, `A-F`; `None` for anything else.
fn nibble(byte: u8) -> Option<u8> {
    match byte {
        b'0'..=b'9' => Some(byte - b'0'),
        b'a'..=b'f' => Some(byte - b'a' + 10),
        b'A'..=b'F' => Some(byte - b'A' + 10),
        _ => None,
    }
}

/// One digit of lowercase hex: `0-9`, `a-f`.
fn lower_nibble(byte: u8) -> Option<u8> {
    match byte {
        b'0'..=b'9' | b'a'..=b'f' => nibble(byte),
        _ => None,
    }
}

/// The bytes of `text`, two digits as `digit` reads them to a byte; `None` where the
/// count of digits is odd or a character is no digit.
fn bytes_of(text: &str, digit: fn(u8) -> Option<u8>) -> Option<Vec<u8>> {
    let bytes = text.as_bytes();
    if !bytes.len().is_multiple_of(2) {
        return None;
    }
    bytes
        .chunks(2)
        .map(|pair| Some((digit(pair[0])? << 4) | digit(pair[1])?))
        .collect()
}

/// The bytes of a text of lowercase hex, two digits per byte; `None` for anything else
/// (the compact SeedQR, and the `hex` of a code the layout shows).
pub(crate) fn unhex_lower_only(text: &str) -> Option<Vec<u8>> {
    bytes_of(text, lower_nibble)
}

/// The bytes of a text of hex, either case; `None` for anything else (the key of a card
/// as a transcript writes it).
#[cfg(feature = "std")]
pub(crate) fn unhex_ascii(text: &str) -> Option<Vec<u8>> {
    bytes_of(text, nibble)
}

/// The 32 bytes of a text of 64 digits of hex, either case; `None` for anything else
/// (the `pin` the keystore keeps at rest).
pub(crate) fn unhex_32(text: &str) -> Option<[u8; 32]> {
    let bytes = text.as_bytes();
    if bytes.len() != 64 {
        return None;
    }
    let mut out = [0u8; 32];
    for (slot, pair) in out.iter_mut().zip(bytes.chunks(2)) {
        *slot = (nibble(pair[0])? << 4) | nibble(pair[1])?;
    }
    Some(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use alloc::vec;

    /// A compact SeedQR is the lowercase hex of the legacy (`hexlify`): uppercase is
    /// not read.
    #[test]
    fn the_bytes_of_a_text_of_lowercase_hex() {
        assert_eq!(unhex_lower_only("00ff10"), Some(vec![0x00, 0xff, 0x10]));
        assert_eq!(unhex_lower_only(""), Some(Vec::new()));
        assert_eq!(unhex_lower_only("00FF"), None);
        assert_eq!(unhex_lower_only("00f"), None);
        assert_eq!(unhex_lower_only("00g0"), None);
    }

    #[cfg(feature = "std")]
    #[test]
    fn the_bytes_of_a_text_of_hex_in_either_case() {
        assert_eq!(unhex_ascii("00A4"), Some(vec![0x00, 0xa4]));
        assert_eq!(unhex_ascii("00a4"), Some(vec![0x00, 0xa4]));
        assert_eq!(unhex_ascii(""), Some(Vec::new()));
        assert_eq!(unhex_ascii("00a"), None);
        assert_eq!(unhex_ascii("00g4"), None);
        assert_eq!(unhex_ascii("+A"), None);
        assert_eq!(unhex_ascii("a\u{e9}0"), None);
    }

    #[test]
    fn the_thirty_two_bytes_of_a_text_of_hex() {
        assert_eq!(unhex_32(&"ab".repeat(32)), Some([0xab; 32]));
        assert_eq!(unhex_32(&"AB".repeat(32)), Some([0xab; 32]));
        assert_eq!(unhex_32(&"ab".repeat(31)), None);
        assert_eq!(unhex_32(&"ab".repeat(33)), None);
        assert_eq!(unhex_32(&"zz".repeat(32)), None);
        assert_eq!(unhex_32(""), None);
    }
}
