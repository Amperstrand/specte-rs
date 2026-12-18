//! The codes a wallet shows for a PSBT, and the codes it shows for one to sign: Text (the
//! PSBT in base64, in one frame or in parts), Legacy BC-UR and Crypto-psbt. [`PsbtQr`]
//! makes them as the legacy makes them, and [`PsbtQrDecoder`] reads them a frame at a
//! time, as the camera host of the legacy does, within limits no frame goes past
//! ([`DecoderLimits`], the defaults or a caller's own); its documentation says where it is
//! not the legacy. [`decode_legacy_bcur_stream`] is the decoder of the legacy itself, for a
//! code in Legacy BC-UR a wallet reads over USB.

#![cfg_attr(not(feature = "std"), no_std)]

extern crate alloc;

mod base64_qr;
mod crypto_psbt;
mod decoder;
mod legacy_bcur;

use alloc::string::{String, ToString};

pub use base64_qr::Base64Encoder;
pub use crypto_psbt::{CRYPTO_PSBT_TYPE, CryptoPsbtEncoder, MAX_FOUNTAIN_JUMP, decode_cbor_bytes};
pub use decoder::{
    DEFAULT_MAX_FOUNTAIN_FRAMES, DEFAULT_MAX_FRAME_BYTES, DEFAULT_MAX_PARTS,
    DEFAULT_MAX_PAYLOAD_BYTES, DEFAULT_MAX_TOTAL_INPUT_BYTES, DecoderLimits, PsbtQrDecoder,
    decode_psbt_qr,
};
pub use legacy_bcur::{LegacyBcurEncoder, decode_legacy_bcur, decode_legacy_bcur_stream};

pub const DEFAULT_RATE_MS: u64 = 500;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Error {
    /// No bytes to encode. Not as the legacy, whose encoder in Legacy BC-UR makes one part
    /// of an empty payload (`UR:BYTES/GQDD227T`, `src/qrencoder.py:84-104`) and whose
    /// encoder in Base64 divides by zero. No path of the device encodes nothing, and the
    /// refusal is kept (#472).
    EmptyPayload,
    InvalidPartLen,
    UrEncode,
    InvalidCbor,
    InvalidLegacyBcur,
    UrDecode,
    InvalidBase64,
    FormatMismatch,
    UnsupportedUrType,
    /// A frame longer than the [`DecoderLimits::max_frame_bytes`] it was held against.
    FrameTooLarge {
        bytes: usize,
        max: usize,
    },
    /// A code that says it has more parts than the [`DecoderLimits::max_parts`] it was held
    /// against.
    TooManyParts {
        parts: usize,
        max: usize,
    },
    /// A code of more bytes than the limit it was held against: what it says of itself
    /// before it is decoded, what it decoded to, or what a stream was fed
    /// ([`DecoderLimits::max_payload_bytes`], [`DecoderLimits::max_total_input_bytes`]).
    PayloadTooLarge {
        bytes: usize,
        max: usize,
    },
    /// A fountain that holds all the frames it is given ([`DecoderLimits::max_fountain_frames`]),
    /// so the frame in hand is one more than it takes.
    TooManyFountainFrames {
        frames: usize,
        max: usize,
    },
}

impl core::fmt::Display for Error {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        match self {
            Self::EmptyPayload => write!(f, "empty payload"),
            Self::InvalidPartLen => write!(f, "part length must be greater than zero"),
            Self::UrEncode => write!(f, "UR encoding failed"),
            Self::InvalidCbor => write!(f, "invalid CBOR byte string"),
            Self::InvalidLegacyBcur => write!(f, "invalid legacy BC-UR payload"),
            Self::UrDecode => write!(f, "UR decoding failed"),
            Self::InvalidBase64 => write!(f, "invalid base64 QR payload"),
            Self::FormatMismatch => write!(f, "QR frame format mismatch"),
            Self::UnsupportedUrType => write!(f, "unsupported UR type"),
            Self::FrameTooLarge { bytes, max } => {
                write!(f, "a frame of {bytes} bytes: {max} at most")
            }
            Self::TooManyParts { parts, max } => {
                write!(f, "a code of {parts} parts: {max} at most")
            }
            Self::PayloadTooLarge { bytes, max } => {
                write!(f, "a code of {bytes} bytes: {max} at most")
            }
            Self::TooManyFountainFrames { frames, max } => {
                write!(f, "a fountain of {frames} frames: {max} at most")
            }
        }
    }
}

#[cfg(feature = "std")]
impl std::error::Error for Error {}

pub(crate) fn balanced_part_len(
    total_len: usize,
    mut part_len: usize,
    max_prefix_len: usize,
) -> usize {
    if total_len == 0 {
        return 1;
    }
    if part_len == 0 {
        part_len = 1;
    }
    if part_len > 2 * max_prefix_len {
        part_len -= max_prefix_len;
    }
    let num_parts = total_len.div_ceil(part_len);
    total_len.div_ceil(num_parts)
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum QrFormat {
    Text,
    CryptoPsbt,
    LegacyBcur,
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum EncoderInner {
    Text(Base64Encoder),
    CryptoPsbt(CryptoPsbtEncoder),
    LegacyBcur(LegacyBcurEncoder),
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PsbtQr {
    inner: EncoderInner,
}

impl PsbtQr {
    pub fn new(format: QrFormat, psbt_bytes: &[u8], max_part_len: usize) -> Result<Self, Error> {
        if psbt_bytes.is_empty() {
            return Err(Error::EmptyPayload);
        }
        if max_part_len == 0 {
            return Err(Error::InvalidPartLen);
        }
        let inner = match format {
            QrFormat::Text => EncoderInner::Text(Base64Encoder::new(psbt_bytes, max_part_len)),
            QrFormat::CryptoPsbt => {
                // The length of a part is the one the legacy's QR encoder sets before its
                // UR encoder takes it (`CryptoPSBTEncoder`, src/qrencoder.py:106-150: the
                // setter of `QREncoder.part_len` over the bytes of the PSBT, 22 kept for the
                // head of a part, then `UREncoder(.., part_len)`). Handed over as it is, a
                // 266-byte PSBT is one part where the legacy shows a fountain of two.
                let part_len =
                    balanced_part_len(psbt_bytes.len(), max_part_len, crypto_psbt::MAX_PREFIX_LEN);
                EncoderInner::CryptoPsbt(CryptoPsbtEncoder::new(psbt_bytes, part_len)?)
            }
            QrFormat::LegacyBcur => {
                EncoderInner::LegacyBcur(LegacyBcurEncoder::new(psbt_bytes, max_part_len))
            }
        };
        Ok(Self { inner })
    }

    pub fn format(&self) -> QrFormat {
        match &self.inner {
            EncoderInner::Text(_) => QrFormat::Text,
            EncoderInner::CryptoPsbt(_) => QrFormat::CryptoPsbt,
            EncoderInner::LegacyBcur(_) => QrFormat::LegacyBcur,
        }
    }

    pub fn seq_len(&self) -> usize {
        match &self.inner {
            EncoderInner::Text(e) => e.len(),
            EncoderInner::CryptoPsbt(e) => e.seq_len(),
            EncoderInner::LegacyBcur(e) => e.len(),
        }
    }

    pub fn is_animated(&self) -> bool {
        self.seq_len() > 1
    }

    pub fn full(&self, max_len: Option<usize>) -> Option<String> {
        match &self.inner {
            EncoderInner::Text(e) => e.full(max_len).map(ToString::to_string),
            EncoderInner::CryptoPsbt(_) => None,
            EncoderInner::LegacyBcur(e) => e.full(max_len),
        }
    }

    pub fn part_at(&self, index: usize) -> String {
        match &self.inner {
            EncoderInner::Text(e) => e.part(index),
            EncoderInner::CryptoPsbt(e) => e.frame(index),
            EncoderInner::LegacyBcur(e) => e.part(index),
        }
    }
}
