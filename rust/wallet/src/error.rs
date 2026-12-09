//! Errors of the wallet core.
//!
//! No crate reports a mistake under the class name the legacy firmware raises for it,
//! and that name is all the host shows, so every variant here carries that name.
//! A recorded legacy vector and this crate then report the same class for the same bad
//! input, and nothing more: messages are never compared.

use core::fmt;

/// A mistake in the input, or an operation the first slice leaves out.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Error {
    /// Malformed text or number, a script without an address form (`ValueError`).
    ValueError,
    /// An empty derivation step (`IndexError`).
    IndexError,
    /// A key, derivation step or index the descriptor does not allow (`ArgumentError`).
    ArgumentError,
    /// A descriptor that is structurally wrong (`DescriptorError`).
    DescriptorError,
    /// A miniscript fragment that is structurally wrong (`MiniscriptError`).
    MiniscriptError,
    /// An extended key key that is not valid BIP-32, or a derivation that cannot be done (`HDError`).
    HDError,
    /// A PSBT that cannot be parsed, is inconsistent, or cannot be signed or finalized (`PSBTError`).
    PSBTError,
    /// A sighash type Bitcoin does not define (`TransactionError`).
    TransactionError,
    /// A wallet-level mistake: index out of range, wrong network (`WalletError`).
    WalletError,
    /// A mnemonic that is not valid BIP-39 (`KeyStoreError`).
    KeyStoreError,
    /// A request the application layer refuses (`AppError`).
    AppError,
    /// Valid input, but outside the first slice: taproot, general miniscript policies, Liquid.
    OutOfSlice,
}

impl Error {
    /// The name of the legacy exception class this error corresponds to.
    pub fn class(self) -> &'static str {
        match self {
            Error::ValueError => "ValueError",
            Error::IndexError => "IndexError",
            Error::ArgumentError => "ArgumentError",
            Error::DescriptorError => "DescriptorError",
            Error::MiniscriptError => "MiniscriptError",
            Error::HDError => "HDError",
            Error::PSBTError => "PSBTError",
            Error::TransactionError => "TransactionError",
            Error::WalletError => "WalletError",
            Error::KeyStoreError => "KeyStoreError",
            Error::AppError => "AppError",
            Error::OutOfSlice => "OutOfSlice",
        }
    }
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(self.class())
    }
}

#[cfg(feature = "std")]
impl std::error::Error for Error {}
