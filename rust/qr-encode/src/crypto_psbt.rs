use alloc::string::String;
use alloc::vec::Vec;
#[cfg(test)]
use core::cell::Cell;
use core::cell::RefCell;
use core::fmt;
use zeroize::Zeroize;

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
    let (len, offset): (usize, usize) = match cbor[0] {
        b @ 0x40..=0x57 => ((b - 0x40) as usize, 1),
        0x58 if cbor.len() >= 2 => (usize::from(cbor[1]), 2),
        0x59 if cbor.len() >= 3 => (usize::from(u16::from_be_bytes([cbor[1], cbor[2]])), 3),
        0x5A if cbor.len() >= 5 => (
            u32::from_be_bytes([cbor[1], cbor[2], cbor[3], cbor[4]]) as usize,
            5,
        ),
        _ => return Err(Error::InvalidCbor),
    };
    if offset.checked_add(len) != Some(cbor.len()) {
        return Err(Error::InvalidCbor);
    }
    Ok(&cbor[offset..])
}

/// The fountain of the message, where it stands, and the frame it made last.
struct Fountain {
    encoder: ur::Encoder<'static>,
    /// The index of the last frame made, and the frame.
    last: Option<(usize, String)>,
}

impl Drop for Fountain {
    fn drop(&mut self) {
        if let Some((_, frame)) = &mut self.last {
            frame.zeroize();
        }
    }
}

/// The code of Crypto-psbt (`UR:CRYPTO-PSBT`): one frame when the PSBT is short, else a
/// fountain of frames that counts on for as long as the screen is shown.
///
/// The fountain of `ur` makes its frames one after the other: the frame at an index is
/// had by standing the fountain on that index, a step at a time. The encoder keeps the
/// fountain where the last frame asked for left it, so that a frame asked for in turn
/// (the next one, the one just shown again, or one a little ahead) costs a step or none,
/// where a fountain started again for each frame costs the whole way up to it.
pub struct CryptoPsbtEncoder {
    cbor: Vec<u8>,
    max_fragment_len: usize,
    seq_len: usize,
    cursor: usize,
    fountain: RefCell<Option<Fountain>>,
    /// How many frames the fountain made since the encoder was made.
    #[cfg(test)]
    computed: Cell<u64>,
}

impl fmt::Debug for CryptoPsbtEncoder {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("CryptoPsbtEncoder")
            .field("cbor_len", &self.cbor.len())
            .field("max_fragment_len", &self.max_fragment_len)
            .field("seq_len", &self.seq_len)
            .field("cursor", &self.cursor)
            .finish()
    }
}

impl Clone for CryptoPsbtEncoder {
    /// A copy starts its fountain over: where the fountain of the other stands is not
    /// what was encoded, and the frames are the same.
    fn clone(&self) -> Self {
        Self {
            cbor: self.cbor.clone(),
            max_fragment_len: self.max_fragment_len,
            seq_len: self.seq_len,
            cursor: self.cursor,
            fountain: RefCell::new(None),
            #[cfg(test)]
            computed: Cell::new(0),
        }
    }
}

impl PartialEq for CryptoPsbtEncoder {
    fn eq(&self, other: &Self) -> bool {
        self.cbor == other.cbor
            && self.max_fragment_len == other.max_fragment_len
            && self.seq_len == other.seq_len
            && self.cursor == other.cursor
    }
}

impl Eq for CryptoPsbtEncoder {}

impl Drop for CryptoPsbtEncoder {
    fn drop(&mut self) {
        self.cbor.zeroize();
        *self.fountain.get_mut() = None;
    }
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
        // the fountain cuts the message in as many fragments as its length takes at the
        // greatest length of one (`fountain::Encoder::new`), which is the length of the
        // sequence: shown in `tests` of this file, over every length and cut
        let seq_len = cbor.len().div_ceil(max_fragment_len);
        Ok(Self {
            cbor,
            max_fragment_len,
            seq_len,
            cursor: 0,
            fountain: RefCell::new(None),
            #[cfg(test)]
            computed: Cell::new(0),
        })
    }

    /// The length of the sequence: how many fragments the PSBT is cut in, and so how
    /// many frames there are before the fountain counts on.
    pub fn seq_len(&self) -> usize {
        self.seq_len
    }

    pub fn is_single_part(&self) -> bool {
        self.seq_len == 1
    }

    pub fn cbor_payload(&self) -> &[u8] {
        &self.cbor
    }

    /// The frame at `idx`: the fragment `idx + 1` of the sequence while there are that
    /// many, then what the fountain makes of the message from there on.
    pub fn frame(&self, idx: usize) -> String {
        if self.seq_len == 1 {
            let mut single = ur::encode(&self.cbor, &ur::Type::Custom(CRYPTO_PSBT_TYPE));
            single.make_ascii_uppercase();
            return single;
        }
        let mut slot = self.fountain.borrow_mut();
        if let Some(fountain) = slot.as_ref()
            && let Some((at, frame)) = &fountain.last
            && *at == idx
        {
            return frame.clone();
        }
        // a frame behind the fountain's next index can't be had by counting on: start over
        if slot
            .as_ref()
            .is_none_or(|f| idx < f.encoder.current_index())
        {
            let encoder = ur::Encoder::new(&self.cbor, self.max_fragment_len, CRYPTO_PSBT_TYPE)
                .expect("the message is not empty and a fragment has a length, as `new` checked");
            *slot = Some(Fountain {
                encoder,
                last: None,
            });
        }
        let fountain = slot.as_mut().expect("a fountain stands");
        let mut part = String::new();
        while fountain.encoder.current_index() <= idx {
            part.zeroize();
            part = fountain
                .encoder
                .next_part()
                .expect("a part of the fountain is an array of five items, which CBOR writes");
            #[cfg(test)]
            self.computed.set(self.computed.get() + 1);
        }
        part.make_ascii_uppercase();
        let frame = part.clone();
        if let Some((_, old)) = &mut fountain.last {
            old.zeroize();
        }
        fountain.last = Some((idx, part));
        frame
    }

    pub fn next_part(&mut self) -> String {
        let s = self.frame(self.cursor);
        if self.seq_len > 1 {
            self.cursor += 1;
        }
        s
    }

    /// How many frames the fountain made since the encoder was made.
    #[cfg(test)]
    pub(crate) fn computed(&self) -> u64 {
        self.computed.get()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The encoder does not stand a fountain up to learn the length of a sequence: it
    /// counts. The count is the one `ur` gives, over the lengths and the cuts.
    #[test]
    fn the_length_of_the_sequence_is_the_one_of_ur() {
        let long = |size: usize| -> Vec<u8> {
            let mut out = Vec::with_capacity(size);
            out.extend_from_slice(b"psbt\xff");
            let mut state: u32 = 0x1234_5678;
            while out.len() < size {
                state = state.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
                out.push((state >> 24) as u8);
            }
            out.truncate(size);
            out
        };
        for size in [1, 2, 23, 24, 100, 266, 1000, 4096] {
            let cbor = encode_cbor_bytes(&long(size));
            for cut in [1, 2, 3, 5, 7, 15, 22, 50, 100, 1000, 10_000] {
                let of_ur = ur::Encoder::new(&cbor, cut, CRYPTO_PSBT_TYPE)
                    .expect("a fountain")
                    .fragment_count();
                assert_eq!(
                    CryptoPsbtEncoder::new(&cbor[cbor.len() - size..], cut)
                        .expect("an encoder")
                        .seq_len(),
                    of_ur,
                    "{size} bytes at a cut of {cut}"
                );
            }
        }
    }

    /// A frame asked for in turn costs the fountain one step; the same frame again costs
    /// none; a jump costs the distance; a frame from behind costs the way up to it. A
    /// fountain started again for each frame would cost the whole way up to it every
    /// time: 601 frames in turn are 601 steps here, and 181,201 there.
    #[test]
    fn a_frame_in_turn_costs_one_step_of_the_fountain() {
        let mut psbt = b"psbt\xff".to_vec();
        psbt.extend((0..2000u32).map(|i| (i.wrapping_mul(7) >> 3) as u8));
        let enc = CryptoPsbtEncoder::new(&psbt, 4).expect("an encoder");
        let last = 600;
        assert!(enc.seq_len() > 500, "a fountain of many fragments");
        for idx in 0..=last {
            enc.frame(idx);
        }
        assert_eq!(
            enc.computed(),
            u64::try_from(last + 1).unwrap(),
            "one step a frame"
        );
        for _ in 0..10 {
            enc.frame(last);
        }
        assert_eq!(enc.computed(), 601, "the frame just made again: no step");
        enc.frame(last + 1);
        assert_eq!(enc.computed(), 602, "the frame after it: one step");
        enc.frame(700);
        assert_eq!(
            enc.computed(),
            701,
            "a jump ahead from 601 to 700: 99 steps"
        );
        enc.frame(3);
        assert_eq!(
            enc.computed(),
            705,
            "from behind: the way up to it, 4 steps"
        );
        enc.frame(4);
        assert_eq!(enc.computed(), 706, "and on from there: one step");
        let single = CryptoPsbtEncoder::new(&psbt[..20], 100).expect("a single-part encoder");
        assert!(single.is_single_part());
        let _ = single.frame(0);
        assert_eq!(
            single.computed(),
            0,
            "a single frame makes no fountain step"
        );
    }
}
