//! A card in a reader of pcscd: the transport of the tool on a host.

use alloc::vec::Vec;
use std::ffi::CString;

use pcsc::{Card, Context, Disposition, Protocols, ShareMode};
use specte_smartcard::{ApduResponse, CardTransport, TransportError};

use crate::error::Error;

pub struct PcscCard {
    // the card lives as long as the context of pcscd it was found through
    #[allow(dead_code)]
    context: Context,
    reader: CString,
    card: Card,
}

fn transport(error: pcsc::Error) -> TransportError {
    match error {
        pcsc::Error::NoReadersAvailable | pcsc::Error::NoSmartcard | pcsc::Error::RemovedCard => {
            TransportError::CardAbsent
        }
        _ => TransportError::CommunicationFailed,
    }
}

/// Whether pcscd says by `error` that the card left the reader since it was given its handle:
/// it was removed, reset or unpowered, the reader holds no card now, or the reader is not
/// there. The handle is not good after that, and the card is taken again
/// ([`PcscCard::transmit`]). Anything else is the card's answer or the line's, and is the
/// error of the transport as it is.
fn card_left(error: pcsc::Error) -> bool {
    matches!(
        error,
        pcsc::Error::RemovedCard
            | pcsc::Error::ResetCard
            | pcsc::Error::UnpoweredCard
            | pcsc::Error::NoSmartcard
            | pcsc::Error::ReaderUnavailable
    )
}

impl PcscCard {
    /// The readers of the host.
    pub fn readers() -> Result<Vec<String>, Error> {
        let context = Context::establish(pcsc::Scope::User).map_err(transport)?;
        let mut names = Vec::new();
        for reader in context.list_readers_owned().map_err(transport)? {
            names.push(reader.to_string_lossy().into_owned());
        }
        Ok(names)
    }

    /// The card in `reader` (a name, or a part of one), or in the one reader that has a
    /// card where no reader is named.
    pub fn open(reader: Option<&str>) -> Result<Self, Error> {
        let context = Context::establish(pcsc::Scope::User).map_err(transport)?;
        let readers = context.list_readers_owned().map_err(transport)?;
        let candidates: Vec<&CString> = match reader {
            Some(part) => readers
                .iter()
                .filter(|name| name.to_string_lossy().contains(part))
                .collect(),
            None => readers.iter().collect(),
        };
        if candidates.is_empty() {
            return Err(Error::Transport(TransportError::CardAbsent));
        }
        let mut last = TransportError::CardAbsent;
        for name in candidates {
            match context.connect(name, ShareMode::Shared, Protocols::T1) {
                Ok(card) => {
                    return Ok(PcscCard {
                        context,
                        reader: name.clone(),
                        card,
                    });
                }
                Err(error) => last = transport(error),
            }
        }
        Err(Error::Transport(last))
    }

    /// The name of the reader the card is in.
    pub fn reader(&self) -> String {
        self.reader.to_string_lossy().into_owned()
    }

    /// The ATR of the card as pcscd gives it: what the reader says of the card in it, for
    /// a tool that reports the slot it reached (`status --json`).
    pub fn atr(&self) -> Result<Vec<u8>, Error> {
        let status = self.card.status2_owned().map_err(transport)?;
        Ok(status.atr().to_vec())
    }
}

impl CardTransport for PcscCard {
    /// The command goes to the card, and where the card left the reader since it was taken
    /// (a card pulled while a transaction was on the screen of the device, put back after),
    /// it is taken again and the command goes once more: a reader that is always there, as
    /// the one of a desktop, must not need the relay to be started again for a card that
    /// comes back. The session the card had is gone with its power, and what the card
    /// answers to the command says so to the client ([`crate::Satochip`]). A card that is
    /// not back: the error says so ([`TransportError::CardAbsent`]).
    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, TransportError> {
        let mut buffer = [0u8; 261];
        let error = match self.card.transmit(apdu, &mut buffer) {
            Ok(raw) => return ApduResponse::from_raw(raw),
            Err(error) => error,
        };
        if !card_left(error) {
            return Err(transport(error));
        }
        self.card
            .reconnect(ShareMode::Shared, Protocols::T1, Disposition::ResetCard)
            .map_err(transport)?;
        let raw = self.card.transmit(apdu, &mut buffer).map_err(transport)?;
        ApduResponse::from_raw(raw)
    }

    /// A power cycle: the card is powered down and up again, which is what the factory
    /// reset of v0.14 counts.
    fn reset(&mut self) -> Result<Vec<u8>, TransportError> {
        self.card
            .reconnect(ShareMode::Shared, Protocols::T1, Disposition::UnpowerCard)
            .map_err(transport)?;
        Ok(self
            .card
            .status2_owned()
            .map(|status| status.atr().to_vec())
            .unwrap_or_default())
    }

    fn present(&mut self) -> Result<bool, TransportError> {
        Ok(true)
    }
}
