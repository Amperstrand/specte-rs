//! What a screen shows and what the user does on it: the snapshot of a screen (`Snapshot`,
//! its `Button`s and the `Confirmation` the user gave) and the `Action` the user takes.

use super::*;

// ------------------------------------------------------------------ snapshot
#[derive(Clone, Debug, PartialEq)]
pub struct Button {
    pub text: String,
    pub value: Option<J>,
}

/// The confirmation the user gave at the confirmation of a transaction.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Confirmation {
    /// The transaction it names: the digest of the bytes the wallet read.
    pub digest: [u8; 32],
    /// The page that was up (`true`: the details) and its row at the top of the screen.
    pub details: bool,
    pub first: usize,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Snapshot {
    pub template: String,
    pub legacy_class: String,
    pub title: String,
    pub note: String,
    pub message: String,
    pub labels: Vec<String>,
    pub buttons: Vec<Button>,
    /// the keys of the keypad of the screen as the legacy's trace lists them: where the pad is
    /// shuffled, the digits ascending and the other keys after them, for the order on the
    /// screen is secret by design; nothing where the screen has no keypad. They are not
    /// buttons ([`Snapshot::buttons`]): nothing of the layout takes them, and what the device
    /// says of its screen marks them as keys
    pub keys: Vec<String>,
    pub popup: bool,
    pub state: String,
}

#[derive(Clone, Debug)]
pub enum Action {
    Click(String),
    Pin(String),
    Text(String),
    Digits(String),
    Mnemonic(String),
    Key(String),
    Host {
        request: String,
        confirm: Option<String>,
    },
    /// A frame the camera read, while the device is on its scan screen (`qrhost`).
    Scan(String),
}

impl Action {
    pub fn kind(&self) -> &'static str {
        match self {
            Action::Click(_) => "click",
            Action::Pin(_) => "pin",
            Action::Text(_) => "text",
            Action::Digits(_) => "digits",
            Action::Mnemonic(_) => "mnemonic",
            Action::Key(_) => "key",
            Action::Host { .. } => "host",
            Action::Scan(_) => "scan",
        }
    }
}
