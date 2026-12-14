//! The reader of the codes a wallet shows for its PSBT, a frame at a time: the three forms
//! the encoders of this crate make, as the camera host of the legacy tells them apart
//! (`process_chunk`, src/hosts/qr.py:880-899).
//!
//! - **Text**: the PSBT in base64, in one frame or in parts that each say where they are
//!   (`p2of4 …`): `process_normal` (src/hosts/qr.py:986-1047).
//! - **Legacy BC-UR**: `UR:BYTES/` and the PSBT behind a CBOR byte string in Bech32, in one
//!   frame (`UR:BYTES/<code>`, or with the digest of the whole before it,
//!   `UR:BYTES/<digest>/<code>`) or in parts (`UR:BYTES/2OF6/<digest>/<part>`):
//!   `process_bcur` (src/hosts/qr.py:914-985), and over USB `bcur_decode_stream`
//!   (f469-disco/libs/common/bcur.py:44-156).
//! - **Crypto-psbt**: `UR:CRYPTO-PSBT/` and the PSBT behind a CBOR byte string in
//!   Bytewords, in one frame or as a fountain (`UR:CRYPTO-PSBT/2-6/…`): `process_bcur2`
//!   (src/hosts/qr.py:901-912).
//!
//! [`PsbtQrDecoder::receive`] gives the bytes of the PSBT when a code is read whole,
//! `Ok(None)` for a part of a code still being read and for every frame after a code was
//! read (until [`PsbtQrDecoder::reset`]), and an error for a frame it cannot read or that
//! is beyond a limit. What was read before an error stays: a frame that counts the parts
//! of its code otherwise, or that is where a part is already, changes nothing, as in the
//! legacy. A code whose parts are all there and that does not decode is forgotten, as the
//! legacy lets the parts of a scan go when the scan is over (src/hosts/qr.py:790-796).
//!
//! Where this is not the legacy:
//!
//! - A part is `p<m>of<n>` with digits only, and `m` is at least one. The legacy also
//!   reads a part with `m = 0` as the last of its code (`self.parts[m - 1]`,
//!   src/hosts/qr.py:1036), and a sign before a number.
//! - A part read again with another text is refused; the legacy keeps the one it read
//!   last (src/hosts/qr.py:1036).
//! - The digest a code in Legacy BC-UR carries is checked against what the code decodes
//!   to. The legacy only tells the parts of one code from those of another by it
//!   (src/hosts/qr.py:964-966), and over USB skips it (src/apps/wallets/manager.py:229-235).
//! - A frame `UR:CRYPTO-…` of another type than `crypto-psbt` is refused; the legacy gives
//!   every one of them to its decoder of UR (src/hosts/qr.py:895-897).
//! - The characters of a part are read strictly, all but the whitespace around a frame and
//!   that inside a code of Text in one frame: the legacy reads past every character its
//!   base64 does not know.
//! - What a frame says is held against the limits ([`DecoderLimits`]) before anything is
//!   held or made for it: the parts a code says it has, the bytes of a frame and of a
//!   scan, the frames of a fountain, and the bytes a code decodes to. The legacy raises
//!   for the one bound it has, a frame longer than its buffer (`READ_BUFFER_LEN`,
//!   src/hosts/qr.py:840-841), and follows the counts a frame says.
//! - The fountain of the `ur` crate (`ur::Decoder`) keeps the fragments it read until the
//!   decoder is let go of, and lets them go as they are: the crate has no wipe. What this
//!   crate holds is wiped ([`zeroize`]).

use alloc::collections::BTreeMap;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;
use base64::Engine as _;
use base64::engine::general_purpose::STANDARD;
use core::fmt;
use zeroize::{Zeroize, Zeroizing};

use crate::crypto_psbt::{decode_cbor_bytes, max_cbor_bytes};
use crate::legacy_bcur::{
    decode_bech32_char, decode_bech32_digest, decode_legacy_bcur_payload, parse_of,
    strip_prefix_ascii_ci,
};
use crate::{Error, QrFormat};

/// The most parts a code may say it has, in any of the three forms. The count a frame
/// says is read against this before anything follows it: the legacy makes its list of the
/// parts as long as the first frame of Text says (`self.parts = [None] * n`,
/// src/hosts/qr.py:1004-1008), and for a frame of a fountain that mixes fragments the
/// fountain of `ur` makes a list and a table of weights, each as long as the count, for
/// every such frame (`choose_fragments`, `choose_degree`).
pub const DEFAULT_MAX_PARTS: usize = 256;

/// The longest frame the decoder reads. The legacy reads a frame from its scanner into a
/// buffer of 4096 bytes (`READ_BUFFER_LEN`, src/hosts/qr.py:23) and raises for a longer
/// one (src/hosts/qr.py:840-841); a QR code holds less than that, and a code this crate
/// reads where no camera is may hold more.
pub const DEFAULT_MAX_FRAME_BYTES: usize = 512 * 1024;

/// The bytes of the frames the decoder accepts in one scan, the parts it holds and the
/// frames of a fountain alike.
pub const DEFAULT_MAX_TOTAL_INPUT_BYTES: usize = 1024 * 1024;

/// The longest PSBT a code may decode to.
pub const DEFAULT_MAX_PAYLOAD_BYTES: usize = 256 * 1024;

/// The most frames of a fountain the decoder reads in one scan, a frame read again
/// counted with the rest: for a frame that is not one fragment of the code, the fountain
/// of `ur` chooses the fragments to mix before it tells a frame read again, so that
/// frame costs what a new one does. A code is whole with some more frames than it has
/// fragments, as a rule. Past this the scan stays as it is until the decoder is reset.
/// The legacy reads a fountain for as long as frames come (src/hosts/qr.py:903).
pub const DEFAULT_MAX_FOUNTAIN_FRAMES: usize = 1024;

/// What [`PsbtQrDecoder`] holds a frame against, before anything is kept or made for it.
/// The legacy has the one bound of its buffer, and follows every count a frame says.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct DecoderLimits {
    /// The most parts a code may say it has, in any of the three forms.
    pub max_parts: usize,
    /// The longest frame the decoder reads, around the frame with nothing.
    pub max_frame_bytes: usize,
    /// The bytes of the frames the decoder accepts in one scan.
    pub max_total_input_bytes: usize,
    /// The longest PSBT a code may decode to.
    pub max_payload_bytes: usize,
    /// The most frames of a fountain the decoder reads in one scan.
    pub max_fountain_frames: usize,
}

impl DecoderLimits {
    pub const DEFAULT: Self = Self {
        max_parts: DEFAULT_MAX_PARTS,
        max_frame_bytes: DEFAULT_MAX_FRAME_BYTES,
        max_total_input_bytes: DEFAULT_MAX_TOTAL_INPUT_BYTES,
        max_payload_bytes: DEFAULT_MAX_PAYLOAD_BYTES,
        max_fountain_frames: DEFAULT_MAX_FOUNTAIN_FRAMES,
    };
}

impl Default for DecoderLimits {
    fn default() -> Self {
        Self::DEFAULT
    }
}

/// The parts of an animated code as they came: how many the code has, and each where it
/// is in the code.
struct Parts {
    total: usize,
    chunks: BTreeMap<usize, Zeroizing<String>>,
    /// The bytes of the parts held: the length of the code once it is whole.
    stored_bytes: usize,
}

/// What became of a part that was kept.
enum Kept {
    /// It was there already.
    Again,
    /// It is new, and parts are still missing.
    Missing,
    /// It is new and it was the last: the parts, in the order of the code.
    Whole(Zeroizing<String>),
}

/// A part that was not kept.
struct NotKept;

impl Parts {
    /// The parts of a code of `total`, with one part.
    fn with(total: usize, index: usize, chunk: &str) -> Self {
        let mut chunks = BTreeMap::new();
        chunks.insert(index, Zeroizing::new(chunk.to_string()));
        Self {
            total,
            chunks,
            stored_bytes: chunk.len(),
        }
    }

    /// Keeps a part. `any_case` reads a part again as the same when it differs in case
    /// only.
    fn keep(
        &mut self,
        index: usize,
        total: usize,
        chunk: &str,
        any_case: bool,
    ) -> Result<Kept, NotKept> {
        // of another code, or where a part is and not that part: nothing changes
        if total != self.total {
            return Err(NotKept);
        }
        if let Some(had) = self.chunks.get(&index) {
            let same = had.as_str() == chunk || (any_case && had.eq_ignore_ascii_case(chunk));
            return if same { Ok(Kept::Again) } else { Err(NotKept) };
        }
        self.chunks.insert(index, Zeroizing::new(chunk.to_string()));
        self.stored_bytes += chunk.len();
        if self.chunks.len() < self.total {
            return Ok(Kept::Missing);
        }
        let mut joined = String::with_capacity(self.stored_bytes);
        for chunk in self.chunks.values() {
            joined.push_str(chunk);
        }
        Ok(Kept::Whole(Zeroizing::new(joined)))
    }
}

/// The major types of CBOR read here: an unsigned integer, a byte string and an array.
const CBOR_UNSIGNED: u8 = 0;
const CBOR_BYTES: u8 = 2;
const CBOR_ARRAY: u8 = 4;

/// The head of the CBOR item at `at`: its major type, and its argument, which is the
/// value of an integer or the length of an array or of a byte string. The argument is an
/// integer that fits a `usize`; an item written another way is not read.
fn read_cbor_head(cbor: &[u8], at: &mut usize) -> Result<(u8, usize), Error> {
    let head = *cbor.get(*at).ok_or(Error::UrDecode)?;
    *at += 1;
    let (major, info) = (head >> 5, head & 0x1F);
    let width = match info {
        value @ 0..=23 => return Ok((major, usize::from(value))),
        24 => 1,
        25 => 2,
        26 => 4,
        27 => 8,
        _ => return Err(Error::UrDecode),
    };
    let bytes = cbor.get(*at..*at + width).ok_or(Error::UrDecode)?;
    *at += width;
    let value = bytes
        .iter()
        .fold(0u64, |value, &byte| (value << 8) | u64::from(byte));
    let value = usize::try_from(value).map_err(|_| Error::UrDecode)?;
    Ok((major, value))
}

/// What the CBOR of a frame of a fountain says of its code: how many fragments the code
/// has, and how many bytes it counts. Read before the frame is given to the fountain of
/// `ur`, which follows both: for a frame that mixes fragments the fountain makes a list
/// and a table of weights, each as long as the count (`choose_fragments`,
/// `choose_degree`), and it holds what it is given against the count until the code is
/// whole. The frame is read as the crate reads it (`Part::decode`): an array of five,
/// four unsigned integers and a byte string. Nothing here refuses a frame the crate reads.
fn fountain_part_sizes(cbor: &[u8]) -> Result<(usize, usize), Error> {
    let mut at = 0;
    let (major, len) = read_cbor_head(cbor, &mut at)?;
    if major != CBOR_ARRAY || len != 5 {
        return Err(Error::UrDecode);
    }
    let mut numbers = [0; 4];
    for number in &mut numbers {
        let (major, value) = read_cbor_head(cbor, &mut at)?;
        if major != CBOR_UNSIGNED {
            return Err(Error::UrDecode);
        }
        *number = value;
    }
    let (major, data_len) = read_cbor_head(cbor, &mut at)?;
    if major != CBOR_BYTES || at.checked_add(data_len).is_none_or(|end| end > cbor.len()) {
        return Err(Error::UrDecode);
    }
    Ok((numbers[1], numbers[2]))
}

/// Where a frame of Text says it is: `<m>of<n>` and the part, when the frame starts as the
/// parts of the legacy start: `p<m>of<n>` in lower case, digits only, the first word and
/// not longer than ten characters (`process_normal`, src/hosts/qr.py:988-1002;
/// `parse_prefix`, src/hosts/qr.py:1049-1058). `Ok(None)` is a frame that does not: a
/// code in one frame.
fn text_part(frame: &str) -> Result<Option<(usize, usize, &str)>, Error> {
    let Some((head, rest)) = frame.split_once(' ') else {
        return Ok(None);
    };
    let Some(after) = head.strip_prefix('p') else {
        return Ok(None);
    };
    let Some((m, n)) = after.split_once("of") else {
        return Ok(None);
    };
    if head.len() > 10 {
        return Ok(None);
    }
    let digits = |s: &str| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit());
    let (index, total) = match (m.parse::<usize>(), n.parse::<usize>()) {
        (Ok(index), Ok(total)) if digits(m) && digits(n) && index >= 1 && index <= total => {
            (index, total)
        }
        _ => return Err(Error::InvalidBase64),
    };
    let chunk = rest.trim();
    if chunk.is_empty() {
        return Err(Error::InvalidBase64);
    }
    Ok(Some((index, total, chunk)))
}

/// Whether `chunk` is base64 and nothing else.
fn is_base64(chunk: &str) -> bool {
    chunk
        .bytes()
        .all(|b| b.is_ascii_alphanumeric() || b"+/=".contains(&b))
}

/// What is read so far.
enum State {
    /// Nothing.
    Empty,
    /// Parts of a code in Text.
    Text(Parts),
    /// Parts of a code in Legacy BC-UR, and the digest they give.
    LegacyBcur {
        parts: Parts,
        digest: Zeroizing<[u8; 32]>,
    },
    /// The fountain of a code in Crypto-psbt.
    CryptoPsbt(ur::Decoder),
    /// A code was read whole: its form, and how many parts it has.
    Done { format: QrFormat, total: usize },
}

/// The reader of the codes of a PSBT, a frame at a time.
///
/// ```
/// use specte_qr_encode::{LegacyBcurEncoder, PsbtQrDecoder};
///
/// let code = LegacyBcurEncoder::new(b"psbt\xff", 10_000)
///     .full(None)
///     .expect("a code in one frame");
/// let mut decoder = PsbtQrDecoder::new();
/// assert_eq!(decoder.receive(&code), Ok(Some(b"psbt\xff".to_vec())));
/// assert!(decoder.is_complete());
/// // the code is read: nothing more is, until the decoder is reset
/// assert_eq!(decoder.receive(&code), Ok(None));
/// decoder.reset();
/// assert!(!decoder.is_complete());
/// ```
pub struct PsbtQrDecoder {
    state: State,
    limits: DecoderLimits,
    total_input_bytes: usize,
    fountain_frames: usize,
}

impl Default for PsbtQrDecoder {
    fn default() -> Self {
        Self::new()
    }
}

impl fmt::Debug for PsbtQrDecoder {
    /// The form, how far the code is and whether it is read: a part is the PSBT in the
    /// making, and is not shown.
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("PsbtQrDecoder")
            .field("format", &self.format())
            .field("progress", &self.progress())
            .field("complete", &self.is_complete())
            .finish()
    }
}

impl PsbtQrDecoder {
    /// A decoder that read nothing, held to [`DecoderLimits::DEFAULT`].
    pub fn new() -> Self {
        Self::with_limits(DecoderLimits::DEFAULT)
    }

    /// A decoder that read nothing, held to `limits`.
    pub fn with_limits(limits: DecoderLimits) -> Self {
        Self {
            state: State::Empty,
            limits,
            total_input_bytes: 0,
            fountain_frames: 0,
        }
    }

    /// What the decoder holds a frame against.
    pub fn limits(&self) -> DecoderLimits {
        self.limits
    }

    /// Reads a frame, without the whitespace around it. `Ok(Some(bytes))` is the PSBT of
    /// a code read whole, in the form its frame says; `Err` is a frame that cannot be read,
    /// that is beyond a limit, or that is of another form than the parts held; `Ok(None)`
    /// is anything else.
    pub fn receive(&mut self, frame: &str) -> Result<Option<Vec<u8>>, Error> {
        if let State::Done { .. } = self.state {
            return Ok(None);
        }
        let frame = frame.trim();
        if frame.is_empty() {
            return Err(Error::EmptyPayload);
        }
        if frame.len() > self.limits.max_frame_bytes {
            return Err(Error::FrameTooLarge {
                bytes: frame.len(),
                max: self.limits.max_frame_bytes,
            });
        }
        let fed = self.total_input_bytes.saturating_add(frame.len());
        if fed > self.limits.max_total_input_bytes {
            return Err(Error::PayloadTooLarge {
                bytes: fed,
                max: self.limits.max_total_input_bytes,
            });
        }
        match strip_prefix_ascii_ci(frame, "UR:") {
            Some(after) => match strip_prefix_ascii_ci(after, "BYTES/") {
                Some(after) => self.receive_legacy_bcur(frame.len(), after),
                None => match strip_prefix_ascii_ci(after, "CRYPTO-PSBT/") {
                    Some(after) => self.receive_crypto_psbt(frame, after),
                    None => Err(Error::UnsupportedUrType),
                },
            },
            None => self.receive_text(frame),
        }
    }

    /// Whether a code was read whole.
    pub fn is_complete(&self) -> bool {
        matches!(self.state, State::Done { .. })
    }

    /// How many parts of the code are read, and how many it has. `(0, 0)` where nothing
    /// is.
    pub fn progress(&self) -> (usize, usize) {
        match &self.state {
            State::Empty => (0, 0),
            State::Text(parts) | State::LegacyBcur { parts, .. } => {
                (parts.chunks.len(), parts.total)
            }
            State::CryptoPsbt(decoder) => (
                decoder.resolved_fragment_count().unwrap_or(0),
                decoder.fragment_count(),
            ),
            State::Done { total, .. } => (*total, *total),
        }
    }

    /// For each part of the code, whether it was read, in the order of the code: what the
    /// camera host of the legacy shows a mark for on its screen of a scan
    /// (`Progress.set_progress`, src/gui/screens/progress.py). Nothing where no part was
    /// read yet, and for a fountain, whose fragments are not one part of the code each
    /// (the legacy shows how far that one is as a share: [`PsbtQrDecoder::progress`]).
    /// No more marks than a code may have parts ([`DecoderLimits::max_parts`]): a frame
    /// that says more is refused before a part of it is held.
    pub fn parts_read(&self) -> Vec<bool> {
        // the parts are kept under the number they say they are, from 1
        match &self.state {
            State::Text(parts) | State::LegacyBcur { parts, .. } => (1..=parts.total)
                .map(|index| parts.chunks.contains_key(&index))
                .collect(),
            State::Done {
                format: QrFormat::Text | QrFormat::LegacyBcur,
                total,
            } => vec![true; *total],
            State::Empty | State::CryptoPsbt(_) | State::Done { .. } => Vec::new(),
        }
    }

    /// The form of the code being read, or read.
    pub fn format(&self) -> Option<QrFormat> {
        match &self.state {
            State::Empty => None,
            State::Text(_) => Some(QrFormat::Text),
            State::LegacyBcur { .. } => Some(QrFormat::LegacyBcur),
            State::CryptoPsbt(_) => Some(QrFormat::CryptoPsbt),
            State::Done { format, .. } => Some(*format),
        }
    }

    /// Forgets what was read. The limits stay.
    pub fn reset(&mut self) {
        self.state = State::Empty;
        self.total_input_bytes = 0;
        self.fountain_frames = 0;
    }

    /// A code is whole: the decoder gives its bytes, and reads nothing more until it is
    /// reset. A code that is nothing, longer than [`DecoderLimits::max_payload_bytes`], or
    /// that does not decode, is forgotten.
    fn finish(
        &mut self,
        decoded: Result<Vec<u8>, Error>,
        format: QrFormat,
        total: usize,
    ) -> Result<Option<Vec<u8>>, Error> {
        match decoded {
            Ok(mut bytes) if bytes.len() > self.limits.max_payload_bytes => {
                let said = Error::PayloadTooLarge {
                    bytes: bytes.len(),
                    max: self.limits.max_payload_bytes,
                };
                bytes.zeroize();
                self.reset();
                Err(said)
            }
            Ok(bytes) if !bytes.is_empty() => {
                self.state = State::Done { format, total };
                Ok(Some(bytes))
            }
            Ok(_) => {
                self.reset();
                Err(Error::EmptyPayload)
            }
            Err(error) => {
                self.reset();
                Err(error)
            }
        }
    }

    /// A code in one frame, which only stands where no part of a code is held.
    fn whole(
        &mut self,
        decoded: Result<Vec<u8>, Error>,
        format: QrFormat,
    ) -> Result<Option<Vec<u8>>, Error> {
        if !matches!(self.state, State::Empty) {
            return Err(Error::FormatMismatch);
        }
        self.finish(decoded, format, 1)
    }

    /// A frame of Legacy BC-UR: `after` is what follows `UR:BYTES/`.
    fn receive_legacy_bcur(
        &mut self,
        frame_len: usize,
        after: &str,
    ) -> Result<Option<Vec<u8>>, Error> {
        // a code says what it is by its fields: one is a code, two a digest and the code,
        // three where the part is, the digest, and the part
        let mut fields = after.split('/');
        let first = fields.next().unwrap_or_default();
        let second = fields.next();
        let third = fields.next();
        if third.is_some() && fields.next().is_some() {
            return Err(Error::InvalidLegacyBcur);
        }
        let max_payload = self.limits.max_payload_bytes;
        let with_digest = |digest: &str, code: &str| {
            decode_bech32_digest(digest)
                .and_then(|expected| decode_legacy_bcur_payload(code, Some(&expected), max_payload))
        };
        let (index, total, digest, part) = match (second, third) {
            (None, _) => {
                if !matches!(self.state, State::Empty) {
                    return Err(Error::FormatMismatch);
                }
                return self.whole(
                    decode_legacy_bcur_payload(first, None, max_payload),
                    QrFormat::LegacyBcur,
                );
            }
            (Some(code), None) => {
                if !matches!(self.state, State::Empty) {
                    return Err(Error::FormatMismatch);
                }
                return self.whole(with_digest(first, code), QrFormat::LegacyBcur);
            }
            (Some(digest), Some(part)) => {
                let (index, total) = parse_of(first)?;
                (index, total, digest, part)
            }
        };
        if total > self.limits.max_parts {
            return Err(Error::TooManyParts {
                parts: total,
                max: self.limits.max_parts,
            });
        }
        if total == 1 {
            if !matches!(self.state, State::Empty) {
                return Err(Error::FormatMismatch);
            }
            return self.whole(with_digest(digest, part), QrFormat::LegacyBcur);
        }
        // the checksum of a part is over the whole code and is read when the parts are
        // joined: here only that the part is made of the characters of a code
        if part.is_empty() || !part.bytes().all(|b| decode_bech32_char(b).is_some()) {
            return Err(Error::InvalidLegacyBcur);
        }
        let digest = Zeroizing::new(decode_bech32_digest(digest)?);
        let kept = match &mut self.state {
            State::Empty => None,
            State::LegacyBcur { parts, digest: had } => {
                Some(if had.as_slice() == digest.as_slice() {
                    parts.keep(index, total, part, true)
                } else {
                    Err(NotKept)
                })
            }
            _ => return Err(Error::FormatMismatch),
        };
        match kept {
            None => {
                self.state = State::LegacyBcur {
                    parts: Parts::with(total, index, part),
                    digest,
                };
                self.total_input_bytes += frame_len;
                Ok(None)
            }
            Some(Err(NotKept)) => Err(Error::InvalidLegacyBcur),
            Some(Ok(Kept::Again | Kept::Missing)) => {
                self.total_input_bytes += frame_len;
                Ok(None)
            }
            Some(Ok(Kept::Whole(joined))) => self.finish(
                decode_legacy_bcur_payload(&joined, Some(&digest), max_payload),
                QrFormat::LegacyBcur,
                total,
            ),
        }
    }

    /// A code in Text, refused as too large before it is decoded when it cannot decode to
    /// [`DecoderLimits::max_payload_bytes`] bytes or fewer.
    fn decode_base64_bounded(&self, code: &str) -> Result<Vec<u8>, Error> {
        // four characters of base64 are three bytes, and one or two of padding
        let most = (code.len() / 4).saturating_mul(3);
        if most > self.limits.max_payload_bytes.saturating_add(2) {
            return Err(Error::PayloadTooLarge {
                bytes: most,
                max: self.limits.max_payload_bytes,
            });
        }
        STANDARD
            .decode(code.as_bytes())
            .map_err(|_| Error::InvalidBase64)
    }

    /// A frame that is not `UR:…`: Text, or nothing the decoder reads.
    fn receive_text(&mut self, frame: &str) -> Result<Option<Vec<u8>>, Error> {
        let Some((index, total, chunk)) = text_part(frame)? else {
            if !matches!(self.state, State::Empty) {
                return Err(Error::FormatMismatch);
            }
            // a code in one frame: the whitespace a host put in it is not of it
            let mut without = Zeroizing::new(String::new());
            let code = if frame.bytes().any(|b| b.is_ascii_whitespace()) {
                without.extend(frame.chars().filter(|c| !c.is_ascii_whitespace()));
                without.as_str()
            } else {
                frame
            };
            let decoded = self.decode_base64_bounded(code);
            return self.whole(decoded, QrFormat::Text);
        };
        if total > self.limits.max_parts {
            return Err(Error::TooManyParts {
                parts: total,
                max: self.limits.max_parts,
            });
        }
        if !is_base64(chunk) {
            return Err(Error::InvalidBase64);
        }
        if total == 1 {
            if !matches!(self.state, State::Empty) {
                return Err(Error::FormatMismatch);
            }
            let decoded = self.decode_base64_bounded(chunk);
            return self.whole(decoded, QrFormat::Text);
        }
        let kept = match &mut self.state {
            State::Empty => None,
            State::Text(parts) => Some(parts.keep(index, total, chunk, false)),
            _ => return Err(Error::FormatMismatch),
        };
        match kept {
            None => {
                self.state = State::Text(Parts::with(total, index, chunk));
                self.total_input_bytes += frame.len();
                Ok(None)
            }
            Some(Err(NotKept)) => Err(Error::InvalidBase64),
            Some(Ok(Kept::Again | Kept::Missing)) => {
                self.total_input_bytes += frame.len();
                Ok(None)
            }
            Some(Ok(Kept::Whole(joined))) => {
                let decoded = self.decode_base64_bounded(&joined);
                self.finish(decoded, QrFormat::Text, total)
            }
        }
    }

    /// A frame of Crypto-psbt: `after` is what follows `UR:CRYPTO-PSBT/`.
    fn receive_crypto_psbt(&mut self, frame: &str, after: &str) -> Result<Option<Vec<u8>>, Error> {
        // a frame of a fountain says where it is in it (`2-6`); a code in one frame says
        // nothing
        if !after.contains('/') {
            if !matches!(self.state, State::Empty) {
                return Err(Error::FormatMismatch);
            }
            // Bytewords write two characters for a byte, and four bytes of a checksum after
            // the data: nothing longer than that decodes to what a code may hold
            if after.len() / 2 > max_cbor_bytes(self.limits.max_payload_bytes).saturating_add(4) {
                return Err(Error::PayloadTooLarge {
                    bytes: after.len() / 2,
                    max: max_cbor_bytes(self.limits.max_payload_bytes),
                });
            }
            let decoded =
                ur::decode(frame)
                    .map_err(|_| Error::UrDecode)
                    .and_then(|(kind, cbor)| {
                        let cbor = Zeroizing::new(cbor);
                        if kind == ur::ur::Kind::SinglePart {
                            decode_cbor_bytes(&cbor).map(<[u8]>::to_vec)
                        } else {
                            Err(Error::UrDecode)
                        }
                    });
            return self.whole(decoded, QrFormat::CryptoPsbt);
        }
        if !matches!(self.state, State::Empty | State::CryptoPsbt(_)) {
            return Err(Error::FormatMismatch);
        }
        if self.fountain_frames >= self.limits.max_fountain_frames {
            return Err(Error::TooManyFountainFrames {
                frames: self.fountain_frames,
                max: self.limits.max_fountain_frames,
            });
        }
        // read once for what it says of its code, before the fountain of `ur` is given it
        let (kind, part_cbor) = ur::decode(frame).map_err(|_| Error::UrDecode)?;
        let part_cbor = Zeroizing::new(part_cbor);
        if kind != ur::ur::Kind::MultiPart {
            return Err(Error::UrDecode);
        }
        let (seq_count, msg_len) = fountain_part_sizes(&part_cbor)?;
        if seq_count > self.limits.max_parts {
            return Err(Error::TooManyParts {
                parts: seq_count,
                max: self.limits.max_parts,
            });
        }
        if msg_len > max_cbor_bytes(self.limits.max_payload_bytes) {
            return Err(Error::PayloadTooLarge {
                bytes: msg_len,
                max: max_cbor_bytes(self.limits.max_payload_bytes),
            });
        }
        let first = matches!(self.state, State::Empty);
        if first {
            // read on a fountain of its own first, so that a frame that cannot be read
            // leaves the decoder as it was
            let mut decoder = ur::Decoder::default();
            decoder.receive(frame).map_err(|_| Error::UrDecode)?;
            self.state = State::CryptoPsbt(decoder);
        }
        let State::CryptoPsbt(decoder) = &mut self.state else {
            return Err(Error::FormatMismatch);
        };
        if !first {
            decoder.receive(frame).map_err(|_| Error::UrDecode)?;
        }
        self.fountain_frames += 1;
        self.total_input_bytes += frame.len();
        if !decoder.complete() {
            return Ok(None);
        }
        let total = decoder.fragment_count();
        let cbor = Zeroizing::new(
            decoder
                .message()
                .map_err(|_| Error::UrDecode)?
                .ok_or(Error::UrDecode)?,
        );
        self.finish(
            decode_cbor_bytes(&cbor).map(<[u8]>::to_vec),
            QrFormat::CryptoPsbt,
            total,
        )
    }
}

/// A code of a PSBT in one frame, in any form [`PsbtQrDecoder`] reads. `Ok(None)` is a
/// part of an animated code, which only a decoder that stays reads whole.
pub fn decode_psbt_qr(frame: &str) -> Result<Option<Vec<u8>>, Error> {
    PsbtQrDecoder::new().receive(frame)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Where a frame of Text says it is: `p<m>of<n>` in lower case, digits only, the part
    /// one of `n`, in the first word and in ten characters. A first word that does not
    /// start so is a code in one frame; one that starts so and stands no way is refused.
    #[test]
    fn the_first_word_says_whether_a_frame_is_a_part_and_which_one() {
        assert_eq!(text_part("p1of2 AAAA"), Ok(Some((1, 2, "AAAA"))));
        assert_eq!(text_part("p01of2   AAAA  "), Ok(Some((1, 2, "AAAA"))));
        assert_eq!(text_part("p2of2 A"), Ok(Some((2, 2, "A"))));
        // no start of a part: a code in one frame, whatever follows
        let one_frame = [
            "AAAA",
            "x1of2 AAAA",
            "p AAAA",
            "p1of2",
            "p1OF2 AAAA",
            "p1x2 AAAA",
            "p1 of2 A",
            "p123456789of2 AAAA",
        ];
        for frame in one_frame {
            assert_eq!(text_part(frame), Ok(None), "{frame:?}");
        }
        // the start of a part whose numbers stand no way, or without its part
        let refused = [
            "p0of2 A", "p3of2 A", "p1of0 A", "p+1of2 A", "p-1of2 A", "p1of2 ",
        ];
        for frame in refused {
            assert_eq!(text_part(frame), Err(Error::InvalidBase64), "{frame:?}");
        }
    }
}
