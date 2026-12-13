#![no_std]
#![forbid(unsafe_code)]

extern crate alloc;
#[cfg(feature = "std")]
extern crate std;

pub mod apdu;
pub mod channel;
pub mod client;
pub mod data;
pub mod keystore;
pub mod virtual_card;

pub use apdu::{
    ApduResponse, CardTransport, TranscriptExchange, TranscriptTransport, TransportError, AID,
    CLOSE_SECURE_CHANNEL, ERR_ALREADY_UNLOCKED, ERR_LOCKED, ERR_NOT_IMPLEMENTED,
    ERR_NO_ATTEMPTS_LEFT, ERR_NO_PIN_SET, ERR_PIN_ALREADY_SET, ERR_UNKNOWN_CMD, ERR_UNKNOWN_SUBCMD,
    ERR_WRONG_LENGTH, ERR_WRONG_PIN, GET_PUBKEY, GET_RANDOM_CLEAR, OPEN_SECURE_CHANNEL, SECURE_MSG,
    SELECT, SW_APPLET_NOT_FOUND, SW_OK,
};
pub use channel::{ct_eq, ChannelError, SecureChannel, SessionKeys};
pub use client::{ClientError, MemoryCardClient, PinState, PinStatus};
pub use data::{
    aead_decrypt, aead_encrypt, decrypt, encrypt, tagged_hash, DataError, Parsed, SealError,
    Secrets,
};
pub use keystore::CardKeystore;
pub use virtual_card::VirtualMemoryCard;
