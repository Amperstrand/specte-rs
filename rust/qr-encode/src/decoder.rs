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
//! read (until [`PsbtQrDecoder::reset`]), and an error for a frame it cannot read. What was
//! read before an error stays: a frame that counts the parts of its code otherwise, or
//! that is where a part is already, changes nothing, as in the legacy. A code whose parts
//! are all there and that does not decode is forgotten, as the legacy lets the parts of a
//! scan go when the scan is over (src/hosts/qr.py:790-796).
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
use zeroize::Zeroizing;

use crate::crypto_psbt::decode_cbor_bytes;
use crate::legacy_bcur::{
    decode_bech32_char, decode_bech32_digest, decode_legacy_bcur_payload, parse_of,
    strip_prefix_ascii_ci,
};
use crate::{Error, QrFormat};

/// The parts of an animated code as they came: how many the code has, and each where it
/// is in the code.
struct Parts {
    total: usize,
    chunks: BTreeMap<usize, Zeroizing<String>>,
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
        Self { total, chunks }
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
        if self.chunks.len() < self.total {
            return Ok(Kept::Missing);
        }
        let mut joined = String::new();
        for chunk in self.chunks.values() {
            joined.push_str(chunk);
        }
        Ok(Kept::Whole(Zeroizing::new(joined)))
    }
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
    /// A decoder that read nothing.
    pub fn new() -> Self {
        Self {
            state: State::Empty,
        }
    }

    /// Reads a frame, without the whitespace around it. `Ok(Some(bytes))` is the PSBT of
    /// a code read whole, in the form its frame says; `Err` is a frame that cannot be read,
    /// or that is of another form than the parts held; `Ok(None)` is anything else.
    pub fn receive(&mut self, frame: &str) -> Result<Option<Vec<u8>>, Error> {
        if let State::Done { .. } = self.state {
            return Ok(None);
        }
        let frame = frame.trim();
        if frame.is_empty() {
            return Err(Error::EmptyPayload);
        }
        match strip_prefix_ascii_ci(frame, "UR:") {
            Some(after) => match strip_prefix_ascii_ci(after, "BYTES/") {
                Some(after) => self.receive_legacy_bcur(after),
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
    pub fn parts_read(&self) -> Vec<bool> {
        // the parts are kept under the number they say they are, from 1
        match &self.state {
            State::Text(parts) | State::LegacyBcur { parts, .. } => {
                (1..=parts.total).map(|index| parts.chunks.contains_key(&index)).collect()
            }
            State::Done { format: QrFormat::Text | QrFormat::LegacyBcur, total } => vec![true; *total],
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

    /// Forgets what was read.
    pub fn reset(&mut self) {
        self.state = State::Empty;
    }

    /// A code is whole: the decoder gives its bytes, and reads nothing more until it is
    /// reset. A code that is nothing, or that does not decode, is forgotten.
    fn finish(
        &mut self,
        decoded: Result<Vec<u8>, Error>,
        format: QrFormat,
        total: usize,
    ) -> Result<Option<Vec<u8>>, Error> {
        match decoded {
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
    fn receive_legacy_bcur(&mut self, after: &str) -> Result<Option<Vec<u8>>, Error> {
        // a code says what it is by its fields: one is a code, two a digest and the code,
        // three where the part is, the digest, and the part
        let mut fields = after.split('/');
        let first = fields.next().unwrap_or_default();
        let second = fields.next();
        let third = fields.next();
        if third.is_some() && fields.next().is_some() {
            return Err(Error::InvalidLegacyBcur);
        }
        let with_digest = |digest: &str, code: &str| {
            decode_bech32_digest(digest)
                .and_then(|expected| decode_legacy_bcur_payload(code, Some(&expected)))
        };
        let (index, total, digest, part) = match (second, third) {
            (None, _) => {
                return self.whole(
                    decode_legacy_bcur_payload(first, None),
                    QrFormat::LegacyBcur,
                );
            }
            (Some(code), None) => {
                return self.whole(with_digest(first, code), QrFormat::LegacyBcur);
            }
            (Some(digest), Some(part)) => {
                let (index, total) = parse_of(first)?;
                (index, total, digest, part)
            }
        };
        if total == 1 {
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
                Ok(None)
            }
            Some(Err(NotKept)) => Err(Error::InvalidLegacyBcur),
            Some(Ok(Kept::Again | Kept::Missing)) => Ok(None),
            Some(Ok(Kept::Whole(joined))) => self.finish(
                decode_legacy_bcur_payload(&joined, Some(&digest)),
                QrFormat::LegacyBcur,
                total,
            ),
        }
    }

    /// A frame that is not `UR:…`: Text, or nothing the decoder reads.
    fn receive_text(&mut self, frame: &str) -> Result<Option<Vec<u8>>, Error> {
        let Some((index, total, chunk)) = text_part(frame)? else {
            // a code in one frame: the whitespace a host put in it is not of it
            let mut without = Zeroizing::new(String::new());
            let code = if frame.bytes().any(|b| b.is_ascii_whitespace()) {
                without.extend(frame.chars().filter(|c| !c.is_ascii_whitespace()));
                without.as_str()
            } else {
                frame
            };
            return self.whole(
                STANDARD.decode(code).map_err(|_| Error::InvalidBase64),
                QrFormat::Text,
            );
        };
        if !is_base64(chunk) {
            return Err(Error::InvalidBase64);
        }
        if total == 1 {
            return self.whole(
                STANDARD.decode(chunk).map_err(|_| Error::InvalidBase64),
                QrFormat::Text,
            );
        }
        let kept = match &mut self.state {
            State::Empty => None,
            State::Text(parts) => Some(parts.keep(index, total, chunk, false)),
            _ => return Err(Error::FormatMismatch),
        };
        match kept {
            None => {
                self.state = State::Text(Parts::with(total, index, chunk));
                Ok(None)
            }
            Some(Err(NotKept)) => Err(Error::InvalidBase64),
            Some(Ok(Kept::Again | Kept::Missing)) => Ok(None),
            Some(Ok(Kept::Whole(joined))) => self.finish(
                STANDARD
                    .decode(joined.as_bytes())
                    .map_err(|_| Error::InvalidBase64),
                QrFormat::Text,
                total,
            ),
        }
    }

    /// A frame of Crypto-psbt: `after` is what follows `UR:CRYPTO-PSBT/`.
    fn receive_crypto_psbt(&mut self, frame: &str, after: &str) -> Result<Option<Vec<u8>>, Error> {
        // a frame of a fountain says where it is in it (`2-6`); a code in one frame says
        // nothing
        if !after.contains('/') {
            let decoded =
                ur::decode(frame)
                    .map_err(|_| Error::UrDecode)
                    .and_then(|(kind, cbor)| {
                        if kind == ur::ur::Kind::SinglePart {
                            Ok(cbor)
                        } else {
                            Err(Error::UrDecode)
                        }
                    });
            return self.whole(
                decoded.and_then(|cbor| decode_cbor_bytes(&cbor).map(<[u8]>::to_vec)),
                QrFormat::CryptoPsbt,
            );
        }
        if !matches!(self.state, State::Empty | State::CryptoPsbt(_)) {
            return Err(Error::FormatMismatch);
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
