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
}

impl CardTransport for PcscCard {
    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, TransportError> {
        let mut buffer = [0u8; 261];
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
