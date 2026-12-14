use alloc::vec::Vec;
use core::fmt;

pub const AID: [u8; 6] = [0xB0, 0x0B, 0x51, 0x11, 0xCB, 0x01];

pub const SELECT: [u8; 4] = [0x00, 0xA4, 0x04, 0x00];
pub const GET_RANDOM_CLEAR: [u8; 4] = [0xB0, 0xB1, 0x00, 0x00];
pub const GET_PUBKEY: [u8; 4] = [0xB0, 0xB2, 0x00, 0x00];
pub const OPEN_SECURE_CHANNEL: [u8; 4] = [0xB0, 0xB4, 0x00, 0x00];
pub const SECURE_MSG: [u8; 4] = [0xB0, 0xB6, 0x00, 0x00];
pub const CLOSE_SECURE_CHANNEL: [u8; 4] = [0xB0, 0xB7, 0x00, 0x00];

pub const SW_OK: u16 = 0x9000;
pub const SW_APPLET_NOT_FOUND: u16 = 0x6A82;
pub const SW_WRONG_LENGTH: u16 = 0x6700;
pub const SW_CONDITIONS_NOT_SATISFIED: u16 = 0x6985;
pub const SW_INS_NOT_SUPPORTED: u16 = 0x6D00;
pub const SW_CLA_NOT_SUPPORTED: u16 = 0x6E00;

pub const ERR_WRONG_LENGTH: u16 = 0x0403;
pub const ERR_UNKNOWN_CMD: u16 = 0x0404;
pub const ERR_UNKNOWN_SUBCMD: u16 = 0x0405;
pub const ERR_NOT_IMPLEMENTED: u16 = 0x0406;

pub const ERR_LOCKED: u16 = 0x0501;
pub const ERR_WRONG_PIN: u16 = 0x0502;
pub const ERR_NO_ATTEMPTS_LEFT: u16 = 0x0503;
pub const ERR_ALREADY_UNLOCKED: u16 = 0x0504;
pub const ERR_NO_PIN_SET: u16 = 0x0505;
pub const ERR_PIN_ALREADY_SET: u16 = 0x0506;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ApduResponse {
    pub data: Vec<u8>,
    pub sw: u16,
}

impl ApduResponse {
    pub fn ok(data: Vec<u8>) -> Self {
        Self { data, sw: SW_OK }
    }

    pub fn status(sw: u16) -> Self {
        Self {
            data: Vec::new(),
            sw,
        }
    }

    pub fn is_ok(&self) -> bool {
        self.sw == SW_OK
    }

    pub fn from_raw(raw: &[u8]) -> Result<Self, TransportError> {
        if raw.len() < 2 {
            return Err(TransportError::MalformedResponse);
        }
        let split = raw.len() - 2;
        let sw = u16::from_be_bytes([raw[split], raw[split + 1]]);
        Ok(Self {
            data: raw[..split].to_vec(),
            sw,
        })
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum TransportError {
    CardAbsent,
    CommunicationFailed,
    MalformedResponse,
    UnexpectedApdu,
    TranscriptExhausted,
    /// The transport has no such operation: a simulator has no power cycle.
    Unsupported,
}

impl fmt::Display for TransportError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::CardAbsent => write!(f, "card is not present"),
            Self::CommunicationFailed => write!(f, "failed to communicate with card"),
            Self::MalformedResponse => write!(f, "malformed APDU response"),
            Self::UnexpectedApdu => write!(f, "APDU did not match recorded transcript"),
            Self::TranscriptExhausted => write!(f, "recorded transcript has no more exchanges"),
            Self::Unsupported => write!(f, "the transport cannot do that"),
        }
    }
}

pub trait CardTransport {
    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, TransportError>;
    fn reset(&mut self) -> Result<Vec<u8>, TransportError>;
    /// Whether there is a card to talk to: `isCardInserted()` of the reader of the legacy
    /// (src/keystore/javacard/applets/applet.py:28). A transport that cannot feel the seat
    /// answers `Ok(true)`: to it a card is in, and one that is not answers
    /// [`TransportError::CardAbsent`] at its first command.
    fn present(&mut self) -> Result<bool, TransportError> {
        Ok(true)
    }
}

/// A transport behind a mutable reference is the transport: a caller that holds the card
/// for other work lends it.
impl<T: CardTransport + ?Sized> CardTransport for &mut T {
    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, TransportError> {
        (**self).transmit(apdu)
    }

    fn reset(&mut self) -> Result<Vec<u8>, TransportError> {
        (**self).reset()
    }

    fn present(&mut self) -> Result<bool, TransportError> {
        (**self).present()
    }
}

/// A transport in a box is the transport.
impl<T: CardTransport + ?Sized> CardTransport for alloc::boxed::Box<T> {
    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, TransportError> {
        (**self).transmit(apdu)
    }

    fn reset(&mut self) -> Result<Vec<u8>, TransportError> {
        (**self).reset()
    }

    fn present(&mut self) -> Result<bool, TransportError> {
        (**self).present()
    }
}

pub fn build_apdu(header: [u8; 4], payload: Option<&[u8]>) -> Result<Vec<u8>, u16> {
    let mut out = Vec::with_capacity(4 + payload.map_or(0, |p| 1 + p.len()));
    out.extend_from_slice(&header);
    if let Some(data) = payload {
        let len = u8::try_from(data.len()).map_err(|_| ERR_WRONG_LENGTH)?;
        out.push(len);
        out.extend_from_slice(data);
    }
    Ok(out)
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct TranscriptExchange {
    pub request: Vec<u8>,
    pub response: Vec<u8>,
    pub sw: u16,
}

#[derive(Clone, Debug)]
pub struct TranscriptTransport {
    atr: Vec<u8>,
    exchanges: Vec<TranscriptExchange>,
    cursor: usize,
}

impl TranscriptTransport {
    pub fn new(atr: Vec<u8>, exchanges: Vec<TranscriptExchange>) -> Self {
        Self {
            atr,
            exchanges,
            cursor: 0,
        }
    }

    pub fn remaining(&self) -> usize {
        self.exchanges.len().saturating_sub(self.cursor)
    }
}

impl CardTransport for TranscriptTransport {
    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, TransportError> {
        let ex = self
            .exchanges
            .get(self.cursor)
            .ok_or(TransportError::TranscriptExhausted)?;
        if ex.request.as_slice() != apdu {
            return Err(TransportError::UnexpectedApdu);
        }
        self.cursor += 1;
        Ok(ApduResponse {
            data: ex.response.clone(),
            sw: ex.sw,
        })
    }

    fn reset(&mut self) -> Result<Vec<u8>, TransportError> {
        self.cursor = 0;
        Ok(self.atr.clone())
    }
}
