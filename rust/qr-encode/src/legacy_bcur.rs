use alloc::format;
use alloc::string::String;
use alloc::vec::Vec;
use bitcoin_hashes::sha256;
use zeroize::{Zeroize, Zeroizing};

use crate::crypto_psbt::max_cbor_bytes;
use crate::{
    DEFAULT_MAX_FRAME_BYTES, DEFAULT_MAX_PARTS, DEFAULT_MAX_PAYLOAD_BYTES,
    DEFAULT_MAX_TOTAL_INPUT_BYTES, Error, balanced_part_len,
};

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

/// `sout.write(buf, count)`, as the legacy writes to a file: at most `count` bytes of `buf`,
/// and all of `buf` when the count is negative (the unix binary of the legacy writes the
/// whole buffer then, and the count is negative where the legacy does not look).
fn write_counted(sout: &mut Vec<u8>, buf: &[u8], count: i64) {
    let n = if count < 0 {
        buf.len()
    } else {
        (count as usize).min(buf.len())
    };
    sout.extend_from_slice(&buf[..n]);
}

/// `convertbits_chunk` over `lin` values of five bits (`bcur.py`:18-41): the bytes they make
/// are written to `outarr`, the last one padded with zeros. Says how many were written: what
/// the buffer held beyond them stays, as it stays in the legacy.
fn five_bits_to_bytes(values: &[u8; 8], lin: usize, outarr: &mut [u8; 5]) -> usize {
    let mut acc: u32 = 0;
    let mut bits: u32 = 0;
    let mut idx = 0;
    for &value in &values[..lin] {
        acc = ((acc << 5) | u32::from(value)) & 0x0FFF;
        bits += 5;
        while bits >= 8 {
            bits -= 8;
            outarr[idx] = ((acc >> bits) & 0xFF) as u8;
            idx += 1;
        }
    }
    if bits != 0 {
        outarr[idx] = ((acc << (8 - bits)) & 0xFF) as u8;
        idx += 1;
    }
    idx
}

/// The decoder of the legacy over a stream, `bcur_decode_stream`
/// (`f469-disco/libs/common/bcur.py`:44-156), read from the bytes of `code`: a CBOR byte
/// string in Bech32, in upper case, in lower case or in both. The wallet reads a request in
/// Legacy BC-UR with it, as the wallets app of the legacy hands it the request over USB
/// (`SIGN_BCUR`, `src/apps/wallets/manager.py`:226-248); it is a transliteration, so that
/// what the legacy decodes is decoded and what it refuses is refused:
///
/// - the characters are read eight at a time. A carriage return or a line feed ends the
///   block where it stands and the rest of the block is dropped; any other character that
///   is not of the charset is refused (`Invalid character`);
/// - the first block says the length, as `0x40` to `0x57`, `0x58`, `0x59` or `0x60` (the
///   legacy writes a `0x60` over 65535 bytes, and stops on the `0x5A` CBOR gives a byte
///   string: `Invalid CBOR encoding`); the blocks go on until the length is written, and the
///   length is never held against what was written: a code that says more than it holds is
///   decoded short, and one of less than four bytes is decoded with the rest of its block
///   after it, as the legacy decodes it;
/// - the checksum is the six characters that follow the data, at most: those a block of the
///   data took count, and so does a character of the charset that follows them, which fails
///   the checksum (`Invalid bech32 checksum`); a carriage return or a line feed ends there;
/// - nothing after the six is read.
///
/// Not as the legacy, which reads a code of any length: a code of more than
/// [`DEFAULT_MAX_TOTAL_INPUT_BYTES`] bytes, or that decodes to more than
/// [`DEFAULT_MAX_PAYLOAD_BYTES`] bytes, is refused (`PayloadTooLarge`).
///
/// `Err` is what the legacy raises there, and its host answers `Unknown error`.
pub fn decode_legacy_bcur_stream(code: &[u8]) -> Result<Vec<u8>, Error> {
    if code.len() > DEFAULT_MAX_TOTAL_INPUT_BYTES {
        return Err(Error::PayloadTooLarge {
            bytes: code.len(),
            max: DEFAULT_MAX_TOTAL_INPUT_BYTES,
        });
    }
    let refused = Error::InvalidLegacyBcur;
    let mut out = Zeroizing::new(Vec::new());
    // one buffer of five bytes for the whole run, as in the legacy: what a block leaves in
    // it beyond what it wrote, the next block writes after
    let mut outarr = [0u8; 5];
    let mut idxarr = [0u8; 8];
    let mut polymod = bech32_polymod_update(0, 1);
    let mut at = 0;
    let mut ltot: i64 = 0;
    let mut cbor_len: Option<i64> = None;
    loop {
        let end = (at + 8).min(code.len());
        let block = &code[at..end];
        at = end;
        let mut l = block.len();
        for (i, &b) in block.iter().enumerate() {
            match decode_bech32_char(b) {
                Some(value) => {
                    idxarr[i] = value;
                    polymod = bech32_polymod_update(value, polymod);
                }
                None if b == b'\r' || b == b'\n' => {
                    l = i;
                    break;
                }
                None => return Err(refused),
            }
        }
        if l == 0 {
            break;
        }
        let lout = five_bits_to_bytes(&idxarr, l, &mut outarr) as i64;
        match cbor_len {
            None => {
                let (len, skip) = match outarr[0] {
                    0x40..=0x57 => (i64::from(outarr[0] - 0x40), 1),
                    0x58 => (i64::from(outarr[1]), 2),
                    0x59 => (i64::from(u16::from_be_bytes([outarr[1], outarr[2]])), 3),
                    0x60 => (
                        i64::from(u32::from_be_bytes([
                            outarr[1], outarr[2], outarr[3], outarr[4],
                        ])),
                        5,
                    ),
                    _ => return Err(refused),
                };
                cbor_len = Some(len);
                // behind a `0x60` the header is the whole block: the legacy writes nothing of it
                if skip < 5 {
                    write_counted(&mut out, &outarr[skip..], lout - skip as i64);
                    ltot += lout - skip as i64;
                }
            }
            Some(len) => {
                if len < ltot + lout {
                    write_counted(&mut out, &outarr, len - ltot);
                    break;
                }
                write_counted(&mut out, &outarr, lout);
                ltot += lout;
            }
        }
        if out.len() > DEFAULT_MAX_PAYLOAD_BYTES {
            return Err(Error::PayloadTooLarge {
                bytes: out.len(),
                max: DEFAULT_MAX_PAYLOAD_BYTES,
            });
        }
        if l < 8 {
            break;
        }
    }
    // the checksum: up to six characters after the data
    let end = (at + 6).min(code.len());
    for &b in &code[at..end] {
        match decode_bech32_char(b) {
            Some(value) => polymod = bech32_polymod_update(value, polymod),
            None if b == b'\r' || b == b'\n' => break,
            None => return Err(refused),
        }
    }
    if polymod != POLYMOD_CONST {
        return Err(refused);
    }
    Ok(core::mem::take(&mut *out))
}

/// A code in Legacy BC-UR without `UR:BYTES/`: the PSBT behind a CBOR byte string in
/// Bech32, checked against `expected_digest` when the code gives one. A code too long to
/// decode to `max_payload_bytes` bytes or fewer is refused as too large before it is
/// decoded.
pub(crate) fn decode_legacy_bcur_payload(
    payload: &str,
    expected_digest: Option<&[u8; 32]>,
    max_payload_bytes: usize,
) -> Result<Vec<u8>, Error> {
    // five bits a character, and six characters of checksum after the data
    let max_chars = max_cbor_bytes(max_payload_bytes)
        .saturating_mul(8)
        .div_ceil(5)
        .saturating_add(6);
    let chars = payload
        .bytes()
        .filter(|&b| b != b'\r' && b != b'\n')
        .count();
    if chars > max_chars {
        return Err(Error::PayloadTooLarge {
            bytes: chars.saturating_mul(5) / 8,
            max: max_cbor_bytes(max_payload_bytes),
        });
    }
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
    if cbor_len > max_payload_bytes {
        return Err(Error::PayloadTooLarge {
            bytes: cbor_len,
            max: max_payload_bytes,
        });
    }
    Ok(cbor[offset..].to_vec())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The numbers of a part, `<m>of<n>`: `of` in either case, digits only, and the part
    /// one of `n`.
    #[test]
    fn the_numbers_of_a_part_are_digits_and_the_part_is_one_of_them_all() {
        assert_eq!(parse_of("1of2"), Ok((1, 2)));
        assert_eq!(parse_of("2OF4"), Ok((2, 4)));
        assert_eq!(parse_of("2Of4"), Ok((2, 4)));
        assert_eq!(parse_of("1oF1"), Ok((1, 1)));
        assert_eq!(parse_of("007of7"), Ok((7, 7)));
        assert_eq!(parse_of("1of007"), Ok((1, 7)));
        // no part zero, none beyond the last, no number missing or no number
        let refused = [
            "0of2",
            "3of2",
            "1of0",
            "of2",
            "1of",
            "o",
            "",
            "+1of2",
            "-1of2",
            "1 of2",
            "1of2x",
            "1of2of3",
            "99999999999999999999of1",
            "\u{660}of2",
            "1of\u{660}",
        ];
        for word in refused {
            assert_eq!(parse_of(word), Err(Error::InvalidLegacyBcur), "{word:?}");
        }
    }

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

    /// The bytes of their hex.
    fn unhex(text: &str) -> Vec<u8> {
        text.as_bytes()
            .chunks(2)
            .map(|pair| {
                u8::from_str_radix(std::str::from_utf8(pair).expect("hex"), 16).expect("a byte")
            })
            .collect()
    }

    /// The code the encoder of the legacy makes for `payload`, and its digest, as the
    /// frames of a wallet carry them.
    fn code_of(payload: &[u8]) -> (String, String) {
        let encoder = LegacyBcurEncoder::new(payload, 1_000_000);
        let full = encoder.full(None).expect("a code in one frame");
        (
            full[b"UR:BYTES/".len()..].to_string(),
            encoder.enc_hash().to_string(),
        )
    }

    /// What the legacy wrote when its decoder was run on these codes for this transliteration
    /// (`bcur_decode_stream` of the legacy tree, under MicroPython and under CPython).
    #[test]
    fn the_decoder_of_the_legacy_reads_the_codes_of_the_legacy() {
        for n in [
            4usize, 5, 7, 8, 23, 24, 25, 100, 255, 256, 300, 65_535, 65_536, 70_000,
        ] {
            let payload: Vec<u8> = (0..n).map(|i| (i * 7 % 256) as u8).collect();
            let (code, _) = code_of(&payload);
            assert_eq!(
                decode_legacy_bcur_stream(code.as_bytes()),
                Ok(payload.clone()),
                "{n} bytes"
            );
            assert_eq!(
                decode_legacy_bcur_stream(code.to_ascii_lowercase().as_bytes()),
                Ok(payload.clone()),
                "{n} bytes in lower case"
            );
            for eol in ["\n", "\r\n", "\r", "\n\n"] {
                let mut with_eol = code.clone();
                with_eol.push_str(eol);
                assert_eq!(
                    decode_legacy_bcur_stream(with_eol.as_bytes()),
                    Ok(payload.clone()),
                    "{n} bytes then {eol:?}"
                );
            }
        }
    }

    /// A payload of less than four bytes leaves room in its first block, and the legacy
    /// writes what the block holds after the payload: the checksum bits, then what its
    /// buffer still held. Read as it reads it: the bytes are what the legacy wrote on these
    /// codes, whole and with a line feed where the test puts it.
    #[test]
    fn a_short_payload_is_decoded_with_the_rest_of_its_block_as_the_legacy_decodes_it() {
        for (payload, whole, cut) in [
            (&[0x75u8][..], "75086f1e0200086f1e", "75086f00"),
            (&[0x75u8, 0xcd][..], "75cd66c85bd6cd66c8", "75cd66c0"),
            (&[0x75u8, 0xcd, 0x25][..], "75cd2503db121a8003", "75cd2500"),
        ] {
            let (code, _) = code_of(payload);
            assert_eq!(
                decode_legacy_bcur_stream(code.as_bytes()),
                Ok(unhex(whole)),
                "{code}"
            );
            // the block ends at the line feed: the rest of it is dropped, and the checksum
            // is read after the block
            let cut_at_line_feed = format!("{}\n{}", &code[..7], &code[7..]);
            assert_eq!(
                decode_legacy_bcur_stream(cut_at_line_feed.as_bytes()),
                Ok(unhex(cut)),
                "{cut_at_line_feed:?}"
            );
        }
    }

    /// The quirks of the decoder over a code too short to stand: a line feed ends the block
    /// the rest of which is dropped, a count the legacy does not look at writes what its
    /// buffer holds, and what comes after the checksum is not read. The answers are the
    /// legacy's, run on the same codes.
    #[test]
    fn a_code_too_short_to_stand_is_read_as_the_legacy_reads_it() {
        assert_eq!(
            decode_legacy_bcur_stream(b"t\r\nxxxxxD68JK9"),
            Ok(vec![0, 0, 0])
        );
        assert_eq!(
            decode_legacy_bcur_stream(b"t\r\nxxxxxD68JK9\n"),
            Ok(vec![0, 0, 0])
        );
        assert_eq!(
            decode_legacy_bcur_stream(b"ty\r\nxxxxNFETVM"),
            Ok(vec![0, 0])
        );
        assert_eq!(
            decode_legacy_bcur_stream(b"g\r\nxxxxxRFJYC6"),
            Ok(Vec::new())
        );
        assert_eq!(
            decode_legacy_bcur_stream(b"f\r\nxxxxx7LX39G"),
            Ok(Vec::new())
        );
        for refused in [
            &b"t"[..],
            b"t\r\n",
            b"t xxxxxxD68JK9",
            b"t\nxxxxxxD68\nzz",
            b"h\r\nxxxxxF9FQJ3",
        ] {
            assert_eq!(
                decode_legacy_bcur_stream(refused),
                Err(Error::InvalidLegacyBcur)
            );
        }
    }

    /// What the decoder of the legacy refuses, each as it raised on the code
    /// (`Invalid character`, `Invalid CBOR encoding`, `Invalid bech32 checksum`).
    #[test]
    fn the_decoder_of_the_legacy_refuses_what_the_legacy_refuses() {
        let (code, digest) = code_of(&[0x75u8; 40]);
        let with = |at: usize, what: &str| format!("{}{}{}", &code[..at], what, &code[at..]);
        for at in [1, 7, 8, 9, 16, 17, 20, code.len() - 7, code.len() - 1] {
            for refused in [
                "\n", "\r", "\r\n", " ", "\t", "b", "1", "o", "i", "-", "_", "!",
            ] {
                assert_eq!(
                    decode_legacy_bcur_stream(with(at, refused).as_bytes()),
                    Err(Error::InvalidLegacyBcur),
                    "{refused:?} at {at}"
                );
            }
        }
        // after the checksum: a line ends the code; anything else is read, and fails it
        for read in [" ", "\t", "x", "XYZ", "abcdef", "0", "\0", "b"] {
            let mut request = code.clone();
            request.push_str(read);
            assert_eq!(
                decode_legacy_bcur_stream(request.as_bytes()),
                Err(Error::InvalidLegacyBcur),
                "{read:?} after the checksum"
            );
        }
        // a character changed, the code cut, or made longer
        let mut changed = code.clone();
        changed.replace_range(0..1, if &code[..1] == "F" { "G" } else { "F" });
        assert_eq!(
            decode_legacy_bcur_stream(changed.as_bytes()),
            Err(Error::InvalidLegacyBcur)
        );
        for cut in [code.len() - 1, code.len() - 7, 20, 13] {
            assert_eq!(
                decode_legacy_bcur_stream(&code.as_bytes()[..cut]),
                Err(Error::InvalidLegacyBcur),
                "cut to {cut}"
            );
        }
        for longer in [
            code.clone() + "a",
            code[..code.len() - 6].to_string() + "aaa" + &code[code.len() - 6..],
        ] {
            assert_eq!(
                decode_legacy_bcur_stream(longer.as_bytes()),
                Err(Error::InvalidLegacyBcur)
            );
        }
        // the case of a character is nothing: the legacy reads both
        let mut mixed = code.clone();
        mixed.replace_range(5..6, &code[5..6].to_ascii_lowercase());
        assert!(decode_legacy_bcur_stream(mixed.as_bytes()).is_ok());
        // a digest before the code is nothing the decoder sees
        let (one, one_digest) = code_of(&[0x75u8]);
        assert!(decode_legacy_bcur_stream(format!("{one_digest}/{one}").as_bytes()).is_err());
        assert_eq!(
            decode_legacy_bcur_stream(digest.as_bytes()),
            Err(Error::InvalidLegacyBcur)
        );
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

    // what PsbtQrDecoder holds a frame against
    if let Some(bytes) = parts
        .iter()
        .map(|part| part.trim().len())
        .find(|&len| len > DEFAULT_MAX_FRAME_BYTES)
    {
        return Err(Error::FrameTooLarge {
            bytes,
            max: DEFAULT_MAX_FRAME_BYTES,
        });
    }
    let bytes = parts
        .iter()
        .map(|part| part.trim().len())
        .fold(0, usize::saturating_add);
    if bytes > DEFAULT_MAX_TOTAL_INPUT_BYTES {
        return Err(Error::PayloadTooLarge {
            bytes,
            max: DEFAULT_MAX_TOTAL_INPUT_BYTES,
        });
    }

    if parts.len() == 1 {
        let s = parts[0].trim();
        let rest = strip_prefix_ascii_ci(s, "UR:BYTES/").ok_or(Error::InvalidLegacyBcur)?;
        let segs: Vec<&str> = rest.split('/').collect();
        return match segs.as_slice() {
            [payload] if !payload.is_empty() => {
                decode_legacy_bcur_payload(payload, None, DEFAULT_MAX_PAYLOAD_BYTES)
            }
            [hash, payload] if !hash.is_empty() && !payload.is_empty() => {
                let expected = Zeroizing::new(decode_bech32_digest(hash)?);
                decode_legacy_bcur_payload(payload, Some(&expected), DEFAULT_MAX_PAYLOAD_BYTES)
            }
            [of_part, hash, payload] if !hash.is_empty() && !payload.is_empty() => {
                let (i, n) = parse_of(of_part)?;
                if i != 1 || n != 1 {
                    return Err(Error::InvalidLegacyBcur);
                }
                let expected = Zeroizing::new(decode_bech32_digest(hash)?);
                decode_legacy_bcur_payload(payload, Some(&expected), DEFAULT_MAX_PAYLOAD_BYTES)
            }
            _ => Err(Error::InvalidLegacyBcur),
        };
    }

    let mut expected_n: Option<usize> = None;
    let mut expected_digest: Option<Zeroizing<[u8; 32]>> = None;
    let mut ordered: Vec<Option<&str>> = Vec::new();
    for raw_part in parts {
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
        if n > DEFAULT_MAX_PARTS {
            return Err(Error::TooManyParts {
                parts: n,
                max: DEFAULT_MAX_PARTS,
            });
        }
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
    decode_legacy_bcur_payload(
        &joined,
        expected_digest.as_deref(),
        DEFAULT_MAX_PAYLOAD_BYTES,
    )
}

/// The numbers of a part, `<m>` and `<n>`, as the decoders of this crate take them:
/// digits only, and the part one of `n` (`1 <= m <= n`). `None` where that does not
/// hold; the one who asks says which error it is.
pub(crate) fn part_count(m: &str, n: &str) -> Option<(usize, usize)> {
    let digits = |s: &str| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit());
    if !digits(m) || !digits(n) {
        return None;
    }
    let (m, n) = (m.parse().ok()?, n.parse().ok()?);
    (m >= 1 && m <= n).then_some((m, n))
}

/// The numbers of a part of a code in the form of the legacy BC-UR: the `<m>of<n>`
/// segment of a `UR:BYTES/` frame, with `of` in either case.
pub(crate) fn parse_of(s: &str) -> Result<(usize, usize), Error> {
    let of_pos = find_ascii_ci(s, b"of").ok_or(Error::InvalidLegacyBcur)?;
    part_count(&s[..of_pos], &s[of_pos + 2..]).ok_or(Error::InvalidLegacyBcur)
}
