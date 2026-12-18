//! No crate parses a derivation path with the error classes of the legacy device
//! (`IndexError` for an empty step, `ValueError` for a non-number) nor writes it the
//! way the device prints it, so this module does: text in, numbers out.
//!
//! A step is read in decimal, with a sign. The `int()` of MicroPython reads more (`0x10`,
//! `1__0`, a vertical tab as a blank, a negative number), so the device reads another path
//! than the one written: not reproduced (D16), see entry 14 of the ledger in the README of
//! the crate (#467, #468, #469).

use alloc::format;
use alloc::string::String;
use alloc::vec::Vec;

use bitcoin::hex::{Case, DisplayHex, FromHex};

use crate::error::Error;

/// First hardened index.
pub const HARDENED: u32 = 0x8000_0000;

/// Fingerprint and path of the key an extended key descends from.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct KeyOrigin {
    /// First four bytes of HASH160 of the parent public key.
    pub fingerprint: [u8; 4],
    /// Path from the parent to the key.
    pub derivation: Vec<u32>,
}

pub(crate) fn parse_int(text: &str) -> Result<i128, Error> {
    let text = text.trim_matches(|c: char| c.is_ascii_whitespace());
    let (negative, digits) = match text.strip_prefix('-') {
        Some(rest) => (true, rest),
        None => (false, text.strip_prefix('+').unwrap_or(text)),
    };
    if digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit()) {
        return Err(Error::ValueError);
    }
    let mut value: i128 = 0;
    for b in digits.bytes() {
        value = value * 10 + i128::from(b - b'0');
        if value > 1 << 64 {
            break;
        }
    }
    Ok(if negative { -value } else { value })
}

/// `m`, `m/84h/0'/1`, `84H/0`: a hardened step ends in `h`, `H` or `'`.
/// An empty step is an `IndexError`, a non-number a `ValueError`.
pub fn parse(path: &str) -> Result<Vec<u32>, Error> {
    let trimmed = path.trim_end_matches('/');
    let mut items: Vec<&str> = trimmed.split('/').collect();
    if items.first() == Some(&"m") {
        items.remove(0);
    }
    items.iter().map(|item| parse_item(item)).collect()
}

fn parse_item(item: &str) -> Result<u32, Error> {
    let (hardened, body) = match item.as_bytes().last() {
        None => return Err(Error::IndexError),
        Some(b'h') | Some(b'H') | Some(b'\'') => (true, &item[..item.len() - 1]),
        Some(_) => (false, item),
    };
    let number = parse_int(body)?;
    let value = if hardened {
        number + i128::from(HARDENED)
    } else {
        number
    };
    if (0..1 << 32).contains(&value) {
        Ok(value as u32)
    } else {
        Err(Error::HDError)
    }
}

fn suffix(path: &[u32]) -> String {
    let mut out = String::new();
    for &index in path {
        out.push_str(&format!(
            "/{}{}",
            index % HARDENED,
            if index >= HARDENED { "h" } else { "" }
        ));
    }
    out
}

/// `m/84h/0h/0h`
pub fn to_string(path: &[u32]) -> String {
    format!("m{}", suffix(path))
}

/// `f73ada8d/84h/0h/0h`, as written inside the brackets of a descriptor key.
pub fn with_fingerprint(fingerprint: [u8; 4], path: &[u32]) -> String {
    format!(
        "{}{}",
        fingerprint.as_slice().to_hex_string(Case::Lower),
        suffix(path)
    )
}

/// The text inside the brackets of a descriptor key: eight hex characters, then a path.
/// A fingerprint of another length is an `ArgumentError`.
pub fn parse_origin(text: &str) -> Result<KeyOrigin, Error> {
    let (fingerprint_text, rest) = text.split_once('/').unwrap_or((text, ""));
    let fingerprint = Vec::<u8>::from_hex(fingerprint_text).map_err(|_| Error::ValueError)?;
    if fingerprint.len() != 4 {
        return Err(Error::ArgumentError);
    }
    let derivation = parse(&format!("m/{rest}"))?;
    Ok(KeyOrigin {
        fingerprint: [
            fingerprint[0],
            fingerprint[1],
            fingerprint[2],
            fingerprint[3],
        ],
        derivation,
    })
}
