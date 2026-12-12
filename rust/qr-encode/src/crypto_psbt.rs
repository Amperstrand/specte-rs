use alloc::string::String;
use alloc::vec::Vec;

use crate::Error;

pub const CRYPTO_PSBT_TYPE: &str = "crypto-psbt";
/// `CryptoPSBTEncoder.MAX_PREFIX_LEN` of the legacy (src/qrencoder.py:108).
pub const MAX_PREFIX_LEN: usize = 22;

fn encode_cbor_bytes(raw: &[u8]) -> Vec<u8> {
    let len = raw.len();
    let mut out = Vec::with_capacity(len + 5);
    if len < 24 {
        out.push(0x40 + len as u8);
    } else if len <= 0xFF {
        out.push(0x58);
        out.push(len as u8);
    } else if len <= 0xFFFF {
        out.push(0x59);
        out.extend_from_slice(&(len as u16).to_be_bytes());
    } else {
        out.push(0x5A);
        out.extend_from_slice(&(len as u32).to_be_bytes());
    }
    out.extend_from_slice(raw);
    out
}

pub fn decode_cbor_bytes(cbor: &[u8]) -> Result<&[u8], Error> {
    if cbor.is_empty() {
        return Err(Error::InvalidCbor);
    }
    let (len, offset) = match cbor[0] {
        b @ 0x40..=0x57 => ((b - 0x40) as usize, 1),
        0x58 if cbor.len() >= 2 => (usize::from(cbor[1]), 2),
        0x59 if cbor.len() >= 3 => (usize::from(u16::from_be_bytes([cbor[1], cbor[2]])), 3),
        0x5A if cbor.len() >= 5 => (
            u32::from_be_bytes([cbor[1], cbor[2], cbor[3], cbor[4]]) as usize,
            5,
        ),
        _ => return Err(Error::InvalidCbor),
    };
    if cbor.len() != offset + len {
        return Err(Error::InvalidCbor);
    }
    Ok(&cbor[offset..])
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CryptoPsbtEncoder {
    cbor: Vec<u8>,
    max_fragment_len: usize,
    seq_len: usize,
    cursor: usize,
}

impl CryptoPsbtEncoder {
    pub fn new(psbt_bytes: &[u8], max_fragment_len: usize) -> Result<Self, Error> {
        if psbt_bytes.is_empty() {
            return Err(Error::EmptyPayload);
        }
        if max_fragment_len == 0 {
            return Err(Error::InvalidPartLen);
        }
        let cbor = encode_cbor_bytes(psbt_bytes);
        let enc = ur::Encoder::new(&cbor, max_fragment_len, CRYPTO_PSBT_TYPE)
            .map_err(|_| Error::UrEncode)?;
        let seq_len = enc.fragment_count();
        Ok(Self {
            cbor,
            max_fragment_len,
            seq_len,
            cursor: 0,
        })
    }

    pub fn seq_len(&self) -> usize {
        self.seq_len
    }

    pub fn is_single_part(&self) -> bool {
        self.seq_len == 1
    }

    pub fn cbor_payload(&self) -> &[u8] {
        &self.cbor
    }

    pub fn frame(&self, idx: usize) -> String {
        if self.seq_len == 1 {
            return ur::encode(&self.cbor, &ur::Type::Custom(CRYPTO_PSBT_TYPE))
                .to_ascii_uppercase();
        }
        let mut enc = ur::Encoder::new(&self.cbor, self.max_fragment_len, CRYPTO_PSBT_TYPE)
            .expect("validated in CryptoPsbtEncoder::new");
        let mut part = String::new();
        for _ in 0..=idx {
            part = enc.next_part().expect("ur fountain next_part");
        }
        part.to_ascii_uppercase()
    }

    pub fn next_part(&mut self) -> String {
        let s = self.frame(self.cursor);
        if self.seq_len > 1 {
            self.cursor += 1;
        }
        s
    }
}
