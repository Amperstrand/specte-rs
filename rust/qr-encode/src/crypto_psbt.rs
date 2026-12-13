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
/// The most steps of the fountain one frame of [`CryptoPsbtEncoder::frame`] costs. A
/// frame asked for further ahead than the fountain reaches in that many, or behind where
/// it stands, stands a fountain up anew, so that a clock that jumps costs one step and
/// not the distance.
pub const MAX_FOUNTAIN_JUMP: usize = 256;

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

/// The longest CBOR byte string, head included, that holds a PSBT of at most
/// `max_payload_bytes` bytes: the head is as long as [`encode_cbor_bytes`] writes it.
pub(crate) fn max_cbor_bytes(max_payload_bytes: usize) -> usize {
    let header = if max_payload_bytes < 24 {
        1
    } else if max_payload_bytes <= 0xFF {
        2
    } else if max_payload_bytes <= 0xFFFF {
        3
    } else {
        5
    };
    max_payload_bytes.saturating_add(header)
}

/// The fountain of the message, where it stands, and the frame it made last.
struct Fountain {
    encoder: ur::Encoder<'static>,
    /// The index of the code the fountain was stood on: its next part is `origin` plus
    /// one more than the parts it made.
    origin: usize,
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
///
/// A fountain stands on one index of the code, its origin, and counts on from there. A
/// frame asked for further ahead than the fountain reaches in [`MAX_FOUNTAIN_JUMP`]
/// steps, or behind where it stands, stands a fountain up anew instead of counting the
/// way: on the frame asked for, which gives the first fragment of the code there, unless
/// that is one of the first frames of the code, where it stands on the first and counts
/// up to it. The index of the code is where the frames are counted from and is in none of
/// them, so every frame is one a decoder of the fountain reads, whatever index it was
/// asked for at: a clock that jumps ahead by years costs one step, and one that starts
/// over, no more than any other frame.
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
    /// many, then what the fountain makes of the message from there on. One fountain step
    /// for a frame asked for in turn, none for the one just made, and at most
    /// [`MAX_FOUNTAIN_JUMP`] for any other, which stands a fountain up anew where counting
    /// on would take more, however far the clock jumped.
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
        let need_reanchor = match slot.as_ref() {
            None => true,
            // behind where a part is already, the fountain cannot go by counting on; and
            // further ahead than a jump takes, it is stood up on the frame asked for
            Some(f) => {
                idx < f.origin || {
                    let ahead = idx - f.origin;
                    ahead < f.encoder.current_index()
                        || ahead - f.encoder.current_index() >= MAX_FOUNTAIN_JUMP
                }
            }
        };
        if need_reanchor {
            let origin = if idx < MAX_FOUNTAIN_JUMP { 0 } else { idx };
            let encoder = ur::Encoder::new(&self.cbor, self.max_fragment_len, CRYPTO_PSBT_TYPE)
                .expect("the message is not empty and a fragment has a length, as `new` checked");
            *slot = Some(Fountain {
                encoder,
                origin,
                last: None,
            });
        }
        let fountain = slot.as_mut().expect("a fountain stands");
        let target = idx - fountain.origin;
        let mut part = String::new();
        while fountain.encoder.current_index() <= target {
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

    #[test]
    fn large_clock_jumps_reanchor_in_constant_steps_and_stay_decodable() {
        let mut psbt = b"psbt\xff".to_vec();
        psbt.extend((0..400u32).map(|i| (i.wrapping_mul(13) >> 2) as u8));
        let enc = CryptoPsbtEncoder::new(&psbt, 80).expect("an encoder");
        assert!(enc.seq_len() > 2);

        let _ = enc.frame(0);
        assert_eq!(enc.computed(), 1);

        let big = 1_000_000_000usize;
        let f0 = enc.frame(big);
        assert_eq!(enc.computed(), 2, "huge forward jump costs one step");
        assert_eq!(enc.frame(big), f0, "same tick hits cache");
        assert_eq!(enc.computed(), 2);

        let mut dec = crate::PsbtQrDecoder::new();
        assert_eq!(dec.receive(&f0).unwrap(), None);
        let mut decoded = None;
        for step in 1..=enc.seq_len() + 2 {
            let frame = enc.frame(big + step);
            if let Some(bytes) = dec.receive(&frame).unwrap() {
                decoded = Some(bytes);
                break;
            }
        }
        assert_eq!(decoded, Some(psbt.clone()));
        assert!(
            enc.computed() <= (enc.seq_len() + 4) as u64,
            "only one step per subsequent tick after re-anchor: {}",
            enc.computed()
        );

        let before_max = enc.computed();
        let at_max = enc.frame(usize::MAX);
        assert_eq!(enc.computed(), before_max + 1, "usize::MAX costs one step");
        assert!(at_max.starts_with("UR:CRYPTO-PSBT/1-"));

        let before_back = enc.computed();
        let _ = enc.frame(500_000_000);
        assert_eq!(
            enc.computed(),
            before_back + 1,
            "large backward jump costs one step"
        );

        let before_small = enc.computed();
        let at_5 = enc.frame(5);
        assert_eq!(
            enc.computed(),
            before_small + 6,
            "a frame from behind: the way up to it from the first"
        );
        let fresh = CryptoPsbtEncoder::new(&psbt, 80).expect("fresh encoder");
        assert_eq!(at_5, fresh.frame(5));

        // the most a frame costs by counting on is MAX_FOUNTAIN_JUMP steps, had for the
        // frame that far ahead of the first; one further stands a fountain up anew, which
        // gives the first fragment of the code there
        let near = CryptoPsbtEncoder::new(&psbt, 80).expect("an encoder");
        let _ = near.frame(0);
        let edge = MAX_FOUNTAIN_JUMP;
        let _ = near.frame(edge);
        assert_eq!(
            near.computed(),
            edge as u64 + 1,
            "the distance, by counting on"
        );
        // the same two frames asked of an encoder that has made none: the one before the
        // jump is had by counting on, for the jump's worth of steps; the one at the jump
        // stands a fountain up where it is
        let inside = CryptoPsbtEncoder::new(&psbt, 80).expect("an encoder");
        let _ = inside.frame(edge - 1);
        assert_eq!(
            inside.computed(),
            edge as u64,
            "the frame before the jump, of a fresh encoder"
        );
        let at = CryptoPsbtEncoder::new(&psbt, 80).expect("an encoder");
        let at_frame = at.frame(edge);
        assert_eq!(
            at.computed(),
            1,
            "the frame at the jump, of a fresh encoder"
        );
        assert!(at_frame.starts_with("UR:CRYPTO-PSBT/1-"), "{at_frame}");
        let far_frame = near.frame(edge + MAX_FOUNTAIN_JUMP + 1);
        assert_eq!(near.computed(), edge as u64 + 2, "too far ahead: one step");
        assert!(far_frame.starts_with("UR:CRYPTO-PSBT/1-"), "{far_frame}");
        let _ = near.frame(edge + MAX_FOUNTAIN_JUMP + 2);
        assert_eq!(
            near.computed(),
            edge as u64 + 3,
            "and on from there: one step"
        );
    }

    /// The fountain counts on for as long as it is asked in turn, past any count a
    /// sequence number was ever held to: no index starts it over but a jump.
    #[test]
    fn the_fountain_counts_on_in_turn_without_starting_over() {
        let mut psbt = b"psbt\xff".to_vec();
        psbt.extend((0..60u32).map(|i| (i.wrapping_mul(29) >> 1) as u8));
        let enc = CryptoPsbtEncoder::new(&psbt, 40).expect("an encoder");
        let seq_len = enc.seq_len();
        assert!(seq_len > 1);
        let last = 70_000;
        let mut frame = String::new();
        for idx in 0..=last {
            frame.zeroize();
            frame = enc.frame(idx);
        }
        assert_eq!(
            enc.computed(),
            last as u64 + 1,
            "one step a frame, to the end"
        );
        let head = format!("UR:CRYPTO-PSBT/{}-{seq_len}/", last + 1);
        assert!(frame.starts_with(&head), "{frame}");
    }

    /// No frame costs more than MAX_FOUNTAIN_JUMP steps of the fountain, wherever the
    /// clock jumped to, and every one is a frame of the code: asked in turn, far ahead,
    /// at the last index there is, from behind, and over again.
    #[test]
    fn no_frame_costs_more_steps_than_the_jump_whatever_index_it_is_asked_at() {
        let mut psbt = b"psbt\xff".to_vec();
        psbt.extend((0..60u32).map(|i| (i.wrapping_mul(29) >> 1) as u8));
        let enc = CryptoPsbtEncoder::new(&psbt, 4).expect("an encoder");
        assert!(enc.seq_len() > 2, "a fountain");
        let mut decoder = crate::PsbtQrDecoder::new();
        let jump = MAX_FOUNTAIN_JUMP;
        let asked = [
            0usize,
            // the first index a fountain is stood on rather than counted to
            jump + 1,
            2,
            jump - 1,
            jump,
            jump + 2,
            1_000,
            65_536,
            1 << 40,
            usize::MAX - 1,
            usize::MAX,
            7,
            0,
            // the most a frame costs by counting on
            jump,
        ];
        for &idx in &asked {
            let before = enc.computed();
            let frame = enc.frame(idx);
            let steps = enc.computed() - before;
            assert!(
                steps <= MAX_FOUNTAIN_JUMP as u64,
                "frame {idx}: {steps} steps"
            );
            assert!(frame.starts_with("UR:CRYPTO-PSBT/"), "{frame}");
            decoder.receive(&frame).expect("a frame of the code");
        }
    }
}
