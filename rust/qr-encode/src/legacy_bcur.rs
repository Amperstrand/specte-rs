use alloc::format;
use alloc::string::String;
use alloc::vec::Vec;
use bitcoin_hashes::sha256;
use zeroize::{Zeroize, Zeroizing};

use crate::{Error, balanced_part_len};

pub const MAX_PREFIX_LEN: usize = 73;

const CHARSET_UPPER: &[u8; 32] = b"QPZRY9X8GF2TVDW0S3JN54KHCE6MUA7L";
const GENERATOR: [u32; 5] = [
    0x3B6A_57B2,
    0x2650_8E6D,
    0x1EA1_19FA,
    0x3D42_33DD,
    0x2A14_62B3,
];
const POLYMOD_CONST: u32 = 0x3FFF_FFFF;

pub(crate) fn strip_prefix_ascii_ci<'a>(s: &'a str, prefix: &str) -> Option<&'a str> {
    let bytes = s.as_bytes();
    let p = prefix.as_bytes();
    if bytes.len() >= p.len() && bytes[..p.len()].eq_ignore_ascii_case(p) {
        Some(&s[p.len()..])
    } else {
        None
    }
}

pub(crate) fn find_ascii_ci(haystack: &str, needle_lower: &[u8]) -> Option<usize> {
    if needle_lower.is_empty() {
        return Some(0);
    }
    haystack
        .as_bytes()
        .windows(needle_lower.len())
        .position(|w| w.eq_ignore_ascii_case(needle_lower))
}

fn bech32_polymod_update(value: u8, chk: u32) -> u32 {
    let top = chk >> 25;
    let mut chk = ((chk & 0x01FF_FFFF) << 5) ^ u32::from(value);
    for (i, &g) in GENERATOR.iter().enumerate() {
        if ((top >> i) & 1) != 0 {
            chk ^= g;
        }
    }
    chk
}

fn cbor_bytes_prefix(size: usize) -> ([u8; 5], usize) {
    if size <= 23 {
        ([0x40 + size as u8, 0, 0, 0, 0], 1)
    } else if size <= 255 {
        ([0x58, size as u8, 0, 0, 0], 2)
    } else if size <= 65_535 {
        let be = (size as u16).to_be_bytes();
        ([0x59, be[0], be[1], 0, 0], 3)
    } else {
        let be = (size as u32).to_be_bytes();
        ([0x60, be[0], be[1], be[2], be[3]], 5)
    }
}

fn encode_bech32_raw(bytes: &[u8]) -> String {
    let mut polymod = bech32_polymod_update(0, 1);
    let mut out = String::with_capacity((bytes.len() * 8).div_ceil(5) + 6);

    let mut acc: u32 = 0;
    let mut bits: u32 = 0;
    for &b in bytes {
        acc = ((acc << 8) | u32::from(b)) & 0x0FFF;
        bits += 8;
        while bits >= 5 {
            bits -= 5;
            let idx = ((acc >> bits) & 31) as u8;
            polymod = bech32_polymod_update(idx, polymod);
            out.push(CHARSET_UPPER[usize::from(idx)] as char);
        }
    }
    if bits > 0 {
        let idx = ((acc << (5 - bits)) & 31) as u8;
        polymod = bech32_polymod_update(idx, polymod);
        out.push(CHARSET_UPPER[usize::from(idx)] as char);
    }

    for _ in 0..6 {
        polymod = bech32_polymod_update(0, polymod);
    }
    polymod ^= POLYMOD_CONST;
    for i in 0..6 {
        let idx = ((polymod >> (5 * (5 - i))) & 31) as usize;
        out.push(CHARSET_UPPER[idx] as char);
    }
    out
}

pub(crate) fn decode_bech32_char(b: u8) -> Option<u8> {
    let upper = b.to_ascii_uppercase();
    CHARSET_UPPER
        .iter()
        .position(|&c| c == upper)
        .map(|pos| pos as u8)
}

pub(crate) fn decode_bech32_raw(s: &str) -> Result<Vec<u8>, Error> {
    if s.len() < 6 {
        return Err(Error::InvalidLegacyBcur);
    }
    let mut polymod = bech32_polymod_update(0, 1);
    let mut values = Zeroizing::new(Vec::with_capacity(s.len()));
    for b in s.bytes() {
        if b == b'\r' || b == b'\n' {
            continue;
        }
        let v = decode_bech32_char(b).ok_or(Error::InvalidLegacyBcur)?;
        polymod = bech32_polymod_update(v, polymod);
        values.push(v);
    }
    if values.len() < 6 || polymod != POLYMOD_CONST {
        return Err(Error::InvalidLegacyBcur);
    }
    let data_vals = &values[..values.len() - 6];
    let mut out = Vec::with_capacity((data_vals.len() * 5) / 8);
    let mut acc: u32 = 0;
    let mut bits: u32 = 0;
    for &v in data_vals {
        acc = ((acc << 5) | u32::from(v)) & 0x0FFF;
        bits += 5;
        while bits >= 8 {
            bits -= 8;
            out.push(((acc >> bits) & 0xFF) as u8);
        }
    }
    if bits >= 5 || ((acc << (8 - bits)) & 0xFF) != 0 {
        out.zeroize();
        return Err(Error::InvalidLegacyBcur);
    }
    Ok(out)
}

pub(crate) fn decode_bech32_digest(hash_str: &str) -> Result<[u8; 32], Error> {
    let digest = Zeroizing::new(decode_bech32_raw(hash_str)?);
    let array: [u8; 32] = digest
        .as_slice()
        .try_into()
        .map_err(|_| Error::InvalidLegacyBcur)?;
    Ok(array)
}

pub(crate) fn decode_legacy_bcur_payload(
    payload: &str,
    expected_digest: Option<&[u8; 32]>,
) -> Result<Vec<u8>, Error> {
    let cbor = Zeroizing::new(decode_bech32_raw(payload)?);
    if let Some(expected) = expected_digest {
        let actual = sha256::Hash::hash(&cbor);
        if expected.as_slice() != actual.as_byte_array() {
            return Err(Error::InvalidLegacyBcur);
        }
    }
    if cbor.is_empty() {
        return Err(Error::InvalidLegacyBcur);
    }
    let (cbor_len, offset): (usize, usize) = match cbor[0] {
        b @ 0x40..=0x57 => ((b - 0x40) as usize, 1),
        0x58 if cbor.len() >= 2 => (usize::from(cbor[1]), 2),
        0x59 if cbor.len() >= 3 => (usize::from(u16::from_be_bytes([cbor[1], cbor[2]])), 3),
        // the legacy writes, and reads, the `0x60` of a text string for a length over
        // 65535: with the `0x5A` CBOR gives a byte string it stops with "Invalid CBOR
        // encoding" (`bcur_decode_stream`, f469-disco/libs/common/bcur.py:113-116)
        0x60 if cbor.len() >= 5 => (
            u32::from_be_bytes([cbor[1], cbor[2], cbor[3], cbor[4]]) as usize,
            5,
        ),
        _ => return Err(Error::InvalidLegacyBcur),
    };
    if offset.checked_add(cbor_len) != Some(cbor.len()) {
        return Err(Error::InvalidLegacyBcur);
    }
    Ok(cbor[offset..].to_vec())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A code of more than 65535 bytes is read as the legacy reads it: behind the `0x60`
    /// the legacy writes, never behind the `0x5A` CBOR gives a byte string.
    #[test]
    fn a_long_code_has_the_length_of_the_legacy() {
        let long = alloc::vec![0x5Au8; 70_000];
        let code = LegacyBcurEncoder::new(&long, 1_000_000)
            .full(None)
            .expect("a code in one frame");
        assert_eq!(decode_legacy_bcur(&[&code]), Ok(long.clone()));
        let mut as_cbor = alloc::vec![0x5Au8];
        as_cbor.extend_from_slice(&u32::try_from(long.len()).unwrap().to_be_bytes());
        as_cbor.extend_from_slice(&long);
        let code = format!("UR:BYTES/{}", encode_bech32_raw(&as_cbor));
        assert_eq!(decode_legacy_bcur(&[&code]), Err(Error::InvalidLegacyBcur));
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LegacyBcurEncoder {
    payload: String,
    enc_hash: String,
    part_len: usize,
}

impl Drop for LegacyBcurEncoder {
    fn drop(&mut self) {
        self.payload.zeroize();
        self.enc_hash.zeroize();
    }
}

impl LegacyBcurEncoder {
    pub fn new(raw_bytes: &[u8], max_part_len: usize) -> Self {
        let (prefix_buf, prefix_len) = cbor_bytes_prefix(raw_bytes.len());
        let mut cbor = Zeroizing::new(Vec::with_capacity(prefix_len + raw_bytes.len()));
        cbor.extend_from_slice(&prefix_buf[..prefix_len]);
        cbor.extend_from_slice(raw_bytes);

        let payload = encode_bech32_raw(&cbor);
        let digest = sha256::Hash::hash(&cbor);
        let enc_hash = encode_bech32_raw(digest.as_byte_array());
        let part_len = balanced_part_len(payload.len(), max_part_len, MAX_PREFIX_LEN);
        Self {
            payload,
            enc_hash,
            part_len,
        }
    }

    pub fn payload(&self) -> &str {
        &self.payload
    }

    pub fn enc_hash(&self) -> &str {
        &self.enc_hash
    }

    pub fn part_len(&self) -> usize {
        self.part_len
    }

    pub fn full(&self, max_len: Option<usize>) -> Option<String> {
        if max_len.is_some_and(|m| self.payload.len() + 9 > m) {
            None
        } else {
            Some(format!("UR:BYTES/{}", self.payload))
        }
    }

    pub fn len(&self) -> usize {
        self.payload.len().div_ceil(self.part_len)
    }

    pub fn is_empty(&self) -> bool {
        self.payload.is_empty()
    }

    pub fn part(&self, idx: usize) -> String {
        let n = self.len();
        if n == 1 {
            return format!("UR:BYTES/{}", self.payload);
        }
        let i = idx % n;
        let start = i * self.part_len;
        let end = (start + self.part_len).min(self.payload.len());
        format!(
            "UR:BYTES/{}OF{}/{}/{}",
            i + 1,
            n,
            self.enc_hash,
            &self.payload[start..end]
        )
    }
}

pub fn decode_legacy_bcur(parts: &[&str]) -> Result<Vec<u8>, Error> {
    if parts.is_empty() {
        return Err(Error::InvalidLegacyBcur);
    }

    if parts.len() == 1 {
        let s = parts[0].trim();
        let rest = strip_prefix_ascii_ci(s, "UR:BYTES/").ok_or(Error::InvalidLegacyBcur)?;
        let segs: Vec<&str> = rest.split('/').collect();
        return match segs.as_slice() {
            [payload] if !payload.is_empty() => decode_legacy_bcur_payload(payload, None),
            [hash, payload] if !hash.is_empty() && !payload.is_empty() => {
                let expected = Zeroizing::new(decode_bech32_digest(hash)?);
                decode_legacy_bcur_payload(payload, Some(&expected))
            }
            [of_part, hash, payload] if !hash.is_empty() && !payload.is_empty() => {
                let (i, n) = parse_of(of_part)?;
                if i != 1 || n != 1 {
                    return Err(Error::InvalidLegacyBcur);
                }
                let expected = Zeroizing::new(decode_bech32_digest(hash)?);
                decode_legacy_bcur_payload(payload, Some(&expected))
            }
            _ => Err(Error::InvalidLegacyBcur),
        };
    }

    let mut expected_n: Option<usize> = None;
    let mut expected_digest: Option<Zeroizing<[u8; 32]>> = None;
    let mut ordered: Vec<Option<&str>> = Vec::new();
    for &raw_part in parts {
        let part = raw_part.trim();
        let rest = strip_prefix_ascii_ci(part, "UR:BYTES/").ok_or(Error::InvalidLegacyBcur)?;
        let segs: Vec<&str> = rest.split('/').collect();
        let [of_part, hash, chunk] = segs.as_slice() else {
            return Err(Error::InvalidLegacyBcur);
        };
        if hash.is_empty() || chunk.is_empty() {
            return Err(Error::InvalidLegacyBcur);
        }
        let (i, n) = parse_of(of_part)?;
        if n > parts.len() {
            return Err(Error::InvalidLegacyBcur);
        }
        match expected_n {
            None => {
                expected_n = Some(n);
                ordered.resize(n, None);
            }
            Some(en) if en != n => return Err(Error::InvalidLegacyBcur),
            _ => {}
        }
        let digest = Zeroizing::new(decode_bech32_digest(hash)?);
        match &expected_digest {
            None => expected_digest = Some(digest),
            Some(ed) if *ed != digest => return Err(Error::InvalidLegacyBcur),
            _ => {}
        }
        if let Some(prev) = ordered[i - 1]
            && !prev.eq_ignore_ascii_case(chunk)
        {
            return Err(Error::InvalidLegacyBcur);
        }
        ordered[i - 1] = Some(*chunk);
    }

    let total_len: usize = ordered
        .iter()
        .map(|slot| slot.map(str::len).ok_or(Error::InvalidLegacyBcur))
        .sum::<Result<usize, Error>>()?;
    let mut joined = Zeroizing::new(String::with_capacity(total_len));
    for slot in ordered {
        joined.push_str(slot.ok_or(Error::InvalidLegacyBcur)?);
    }
    decode_legacy_bcur_payload(&joined, expected_digest.as_deref())
}

pub(crate) fn parse_of(s: &str) -> Result<(usize, usize), Error> {
    let of_pos = find_ascii_ci(s, b"of").ok_or(Error::InvalidLegacyBcur)?;
    let a = &s[..of_pos];
    let b = &s[of_pos + 2..];
    if a.is_empty()
        || b.is_empty()
        || !a.bytes().all(|c| c.is_ascii_digit())
        || !b.bytes().all(|c| c.is_ascii_digit())
    {
        return Err(Error::InvalidLegacyBcur);
    }
    let i = a.parse::<usize>().map_err(|_| Error::InvalidLegacyBcur)?;
    let n = b.parse::<usize>().map_err(|_| Error::InvalidLegacyBcur)?;
    if i == 0 || n == 0 || i > n {
        return Err(Error::InvalidLegacyBcur);
    }
    Ok((i, n))
}
