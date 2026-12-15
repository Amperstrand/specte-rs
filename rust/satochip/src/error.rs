//! What can go wrong between the device and the applet.

use core::fmt;

use specte_smartcard::TransportError;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Error {
    Transport(TransportError),
    /// A status word of the applet that names nothing here.
    Card(u16),
    /// The card has no Satochip applet (`6A82` to the SELECT).
    NotFound,
    /// The PIN or the PUK was wrong: the tries the card has left.
    WrongPin(u8),
    /// The PIN or the PUK has no try left (`9C0C`).
    Blocked,
    /// The PIN was not verified in this session (`9C06`).
    Unauthenticated,
    /// `9C04`: the card was never set up, or was reset to its factory state.
    NotSetUp,
    /// `9C07`.
    AlreadySetUp,
    /// `9C14`.
    NotSeeded,
    /// `9C17`.
    AlreadySeeded,
    /// `9C01` again, after the derivation cache of the card was reset.
    CacheFull,
    /// A record of the card was signed by another key than the authentikey it gave first:
    /// another card, or a card in the middle.
    WrongCard,
    /// A signature of the card verifies under neither parity of the key it names.
    SignatureInvalid,
    /// The secure channel is not what the card has (`9C20` to `9C23` that a new handshake
    /// did not cure), or a frame of it does not parse.
    Channel,
    /// A command of more bytes than the channel of the card takes.
    TooLong,
    InvalidPin,
    /// The card has a second factor: the wallet does not speak to one.
    TwoFactor,
    /// The card is of a protocol that has no such command.
    NotOnThisVersion {
        needs: (u8, u8),
    },
    NoRandomness,
    /// A response of a shape the applet does not send.
    Protocol(&'static str),
    /// A message of the tool for its user.
    Use(alloc::string::String),
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Transport(error) => error.fmt(f),
            Self::Card(sw) => write!(f, "the card refused with SW {sw:04X}"),
            Self::NotFound => write!(f, "no Satochip applet on this card"),
            Self::WrongPin(left) => write!(f, "wrong PIN, {left} tries left"),
            Self::Blocked => write!(f, "the PIN is blocked: unblock it with the PUK"),
            Self::Unauthenticated => write!(f, "the PIN of the card was not verified"),
            Self::NotSetUp => write!(f, "the card was not set up"),
            Self::AlreadySetUp => write!(f, "the card was set up already"),
            Self::NotSeeded => write!(f, "the card holds no seed"),
            Self::AlreadySeeded => write!(f, "the card holds a seed already"),
            Self::CacheFull => write!(f, "the card has no memory left to derive keys"),
            Self::WrongCard => write!(f, "the card is not the one that was provisioned"),
            Self::SignatureInvalid => write!(f, "a signature of the card does not verify"),
            Self::Channel => write!(f, "the secure channel of the card was lost"),
            Self::TooLong => write!(f, "the command is longer than the card takes"),
            Self::InvalidPin => write!(f, "a PIN is 4 to 16 bytes"),
            Self::TwoFactor => write!(f, "the card has a second factor, which is not supported"),
            Self::NotOnThisVersion { needs } => {
                write!(
                    f,
                    "the card needs protocol {}.{} for that",
                    needs.0, needs.1
                )
            }
            Self::NoRandomness => write!(f, "no source of randomness"),
            Self::Protocol(what) => write!(f, "the card answered {what}"),
            Self::Use(message) => f.write_str(message),
        }
    }
}

impl From<TransportError> for Error {
    fn from(error: TransportError) -> Self {
        Error::Transport(error)
    }
}

#[cfg(feature = "std")]
impl std::error::Error for Error {}
