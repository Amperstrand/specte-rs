use alloc::format;
use alloc::string::String;
use alloc::vec::Vec;
use bitcoin_hashes::sha256;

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

fn cbor_bytes_prefix(size: usize) -> Vec<u8> {
    if size <= 23 {
        alloc::vec![0x40 + size as u8]
    } else if size <= 255 {
        alloc::vec![0x58, size as u8]
    } else if size <= 65_535 {
        let be = (size as u16).to_be_bytes();
        alloc::vec![0x59, be[0], be[1]]
    } else {
        let be = (size as u32).to_be_bytes();
        alloc::vec![0x60, be[0], be[1], be[2], be[3]]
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

fn decode_bech32_char(b: u8) -> Option<u8> {
    let upper = b.to_ascii_uppercase();
    CHARSET_UPPER
        .iter()
        .position(|&c| c == upper)
        .map(|pos| pos as u8)
}

fn decode_bech32_raw(s: &str) -> Result<Vec<u8>, Error> {
    if s.len() < 6 {
        return Err(Error::InvalidLegacyBcur);
    }
    let mut polymod = bech32_polymod_update(0, 1);
    let mut values = Vec::with_capacity(s.len());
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
        return Err(Error::InvalidLegacyBcur);
    }
    Ok(out)
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LegacyBcurEncoder {
    payload: String,
    enc_hash: String,
    part_len: usize,
}

impl LegacyBcurEncoder {
    pub fn new(raw_bytes: &[u8], max_part_len: usize) -> Self {
        let prefix = cbor_bytes_prefix(raw_bytes.len());
        let mut cbor = Vec::with_capacity(prefix.len() + raw_bytes.len());
        cbor.extend_from_slice(&prefix);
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

    let (joined_payload, expected_hash) = if parts.len() == 1 {
        let s = parts[0];
        let rest = s
            .strip_prefix("UR:BYTES/")
            .or_else(|| s.strip_prefix("ur:bytes/"))
            .ok_or(Error::InvalidLegacyBcur)?;
        let segs: Vec<&str> = rest.split('/').collect();
        match segs.as_slice() {
            [payload] => (String::from(*payload), None),
            [of_part, hash, payload] => {
                let (i, n) = parse_of(of_part)?;
                if i != 1 || n != 1 {
                    return Err(Error::InvalidLegacyBcur);
                }
                (String::from(*payload), Some(*hash))
            }
            _ => return Err(Error::InvalidLegacyBcur),
        }
    } else {
        let mut expected_n: Option<usize> = None;
        let mut expected_h: Option<&str> = None;
        let mut ordered: Vec<Option<&str>> = Vec::new();
        for &part in parts {
            let rest = part
                .strip_prefix("UR:BYTES/")
                .or_else(|| part.strip_prefix("ur:bytes/"))
                .ok_or(Error::InvalidLegacyBcur)?;
            let segs: Vec<&str> = rest.split('/').collect();
            let [of_part, hash, chunk] = segs.as_slice() else {
                return Err(Error::InvalidLegacyBcur);
            };
            let (i, n) = parse_of(of_part)?;
            if i == 0 || i > n {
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
            match expected_h {
                None => expected_h = Some(*hash),
                Some(eh) if !eh.eq_ignore_ascii_case(hash) => return Err(Error::InvalidLegacyBcur),
                _ => {}
            }
            ordered[i - 1] = Some(*chunk);
        }
        let mut joined = String::new();
        for slot in ordered {
            joined.push_str(slot.ok_or(Error::InvalidLegacyBcur)?);
        }
        (joined, expected_h)
    };

    let cbor = decode_bech32_raw(&joined_payload)?;
    if let Some(hash_str) = expected_hash {
        let expected_digest = decode_bech32_raw(hash_str)?;
        let actual_digest = sha256::Hash::hash(&cbor);
        if expected_digest.as_slice() != actual_digest.as_byte_array() {
            return Err(Error::InvalidLegacyBcur);
        }
    }

    if cbor.is_empty() {
        return Err(Error::InvalidLegacyBcur);
    }
    let (cbor_len, offset) = match cbor[0] {
        b @ 0x40..=0x57 => ((b - 0x40) as usize, 1),
        0x58 if cbor.len() >= 2 => (usize::from(cbor[1]), 2),
        0x59 if cbor.len() >= 3 => (usize::from(u16::from_be_bytes([cbor[1], cbor[2]])), 3),
        0x60 if cbor.len() >= 5 => (
            u32::from_be_bytes([cbor[1], cbor[2], cbor[3], cbor[4]]) as usize,
            5,
        ),
        _ => return Err(Error::InvalidLegacyBcur),
    };
    if cbor.len() != offset + cbor_len {
        return Err(Error::InvalidLegacyBcur);
    }
    Ok(cbor[offset..].to_vec())
}

fn parse_of(s: &str) -> Result<(usize, usize), Error> {
    let upper = s.to_ascii_uppercase();
    let (a, b) = upper.split_once("OF").ok_or(Error::InvalidLegacyBcur)?;
    let i = a.parse::<usize>().map_err(|_| Error::InvalidLegacyBcur)?;
    let n = b.parse::<usize>().map_err(|_| Error::InvalidLegacyBcur)?;
    Ok((i, n))
}
