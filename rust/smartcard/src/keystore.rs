//! The keystore of the legacy over the card: `MemoryCard` of src/keystore/memorycard.py,
//! with the data of the card as the legacy writes it ([`crate::data`]), for any transport
//! of the card protocol ([`CardTransport`]).
//!
//! What is here is what the keystore of the legacy does with the data of the card:
//!
//! - it connects when a call needs the card (`check_card`, memorycard.py:300-329): no card
//!   in the reader is [`SmartcardError::Absent`], a reader that cannot be reached is
//!   `Unreachable`, a card without the applet is `NoApplet`;
//! - it names the card by its fingerprint (`hexid`, :356-358);
//! - it reads and writes the data of the card (`get_secret`, `save_secret`);
//! - it puts the key on the card (`save_mnemonic`, :257-265) and takes it off
//!   (`_get_mnemonic`, :279-287).
//!
//! What is not here is the PIN of the card. The legacy asks for it and unlocks the card
//! inside `check_card(check_pin=True)`; the port has no screen for it yet, so a card that is
//! locked answers `0501` and the call refuses with the line of that code. A host that has
//! the PIN reaches the client through [`CardKeystore::client`].
//!
//! The device secret (`self.secret` of the legacy: 32 random bytes in
//! `/flash/keystore/secret`, src/keystore/ram.py:155-163) and the source of the IV of a
//! save are arguments: the keystore keeps no file and reaches for no randomness itself.

use alloc::string::{String, ToString};
use alloc::vec::Vec;

use secp256k1::SecretKey;
use specte_model::{Smartcard, SmartcardError};
use zeroize::Zeroizing;

use crate::apdu::{CardTransport, TransportError};
use crate::channel::{ChannelError, IV_SIZE};
use crate::client::{ClientError, MemoryCardClient};
use crate::data::{
    entropy_to_words, hexid, parse_data, serialize_data, words_to_entropy, DataError, Random,
    Secrets,
};

/// The keystore of the legacy over a card reached through `T`, with the device secret and
/// the source of the IV of a save.
pub struct CardKeystore<T: CardTransport, R> {
    client: MemoryCardClient<T>,
    secret: Zeroizing<Vec<u8>>,
    random: R,
    /// `self.connected` of the legacy: the channel is open and the last call went through.
    connected: bool,
}

impl<T: CardTransport, R: Random> CardKeystore<T, R> {
    pub fn new(transport: T, secret: Vec<u8>, random: R) -> Self {
        Self {
            client: MemoryCardClient::new(transport),
            secret: Zeroizing::new(secret),
            random,
            connected: false,
        }
    }

    /// The client of the card protocol, for what the keystore does not do with it: the PIN
    /// of the card, the bytes of the card's random source.
    pub fn client(&mut self) -> &mut MemoryCardClient<T> {
        &mut self.client
    }

    /// Connects to the card if the call needs it to (`check_card`, memorycard.py:300-329,
    /// without its PIN). A call that needs the card starts with this.
    pub fn connect(&mut self) -> Result<(), SmartcardError> {
        // no card in the reader: the legacy waits for one here (:301-309), which the model shows
        if !matches!(self.client.transport_mut().present(), Ok(true)) {
            return Err(SmartcardError::Absent);
        }
        if self.connected {
            // the legacy pings first, and connects again when that fails (:310-316)
            if self.client.ping().is_ok() {
                return Ok(());
            }
            self.connected = false;
        }
        // a new connection: the card starts over, locked again if it has a PIN
        if self.client.reset().is_err() {
            return Err(SmartcardError::Unreachable);
        }
        // any failure of the selection is "Failed to select the applet" in the legacy (:323-326)
        self.client.select().map_err(|_| SmartcardError::NoApplet)?;
        // the ephemeral key of the host: 32 random bytes (securechannel.py:83-85)
        let mut bytes = Zeroizing::new([0u8; 32]);
        if !self.random.fill(&mut *bytes) {
            return Err(SmartcardError::Failed(String::from(
                "Device has no source of entropy",
            )));
        }
        let host = SecretKey::from_slice(&*bytes)
            .map_err(|_| SmartcardError::Failed(String::from("Invalid private key")))?;
        self.client.open_channel(&host).map_err(raised)?;
        self.connected = true;
        Ok(())
    }

    fn read(&mut self) -> Result<Zeroizing<Vec<u8>>, SmartcardError> {
        self.client.get_data().map_err(raised)
    }
}

/// What the client refused, in the lines of the legacy: `AppletException("Card is not
/// present")` is an absent card, `ISOException` and `SecureError` carry the word or the code
/// (applet.py:33, securechannel.py:194-195), and the rest is an exception the legacy did not
/// expect, written with what it says.
fn raised(error: ClientError) -> SmartcardError {
    let said = error.to_string();
    match error {
        ClientError::Transport(TransportError::CardAbsent) => SmartcardError::Absent,
        ClientError::IsoStatus(sw) | ClientError::Channel(ChannelError::CardError(sw)) => {
            SmartcardError::Refused(alloc::format!("{sw:04x}"))
        }
        // what the channel of the legacy raises (securechannel.py:102-103, :135, :164-165)
        ClientError::Channel(ChannelError::InvalidMac) => {
            SmartcardError::Failed(String::from("Wrong HMAC."))
        }
        ClientError::Channel(ChannelError::InvalidSignature) => {
            SmartcardError::Failed(String::from("Signature is invalid"))
        }
        ClientError::Channel(ChannelError::InvalidPadding) => {
            SmartcardError::Failed(String::from("Wrong padding"))
        }
        _ => SmartcardError::Failed(said),
    }
}

impl From<DataError> for SmartcardError {
    fn from(error: DataError) -> Self {
        match error {
            DataError::DifferentDevice => SmartcardError::Keystore(String::from(
                "Looks like stored data is created on a different device.",
            )),
            // an `AssertionError` says nothing: the line of the port says "Unknown error: "
            DataError::Cut => SmartcardError::Failed(String::new()),
            other => SmartcardError::Failed(other.message()),
        }
    }
}

impl<T: CardTransport + Send, R: Random + Send> Smartcard for CardKeystore<T, R> {
    /// `isCardInserted()` of the reader.
    fn present(&mut self) -> bool {
        matches!(self.client.transport_mut().present(), Ok(true))
    }

    /// The fingerprint of the card, over the channel: `hexid` (memorycard.py:356-358).
    fn fingerprint(&mut self) -> Result<String, SmartcardError> {
        self.connect()?;
        let pubkey = self
            .client
            .channel()
            .card_pubkey()
            .ok_or(SmartcardError::NoApplet)?;
        let sec: [u8; 65] = pubkey
            .serialize_uncompressed()
            .try_into()
            .unwrap_or([0; 65]);
        Ok(hexid(&sec))
    }

    /// `applet.get_secret()`: what the card holds.
    fn secret(&mut self) -> Result<Vec<u8>, SmartcardError> {
        self.connect()?;
        Ok(self.read()?.to_vec())
    }

    /// `applet.save_secret(data)`.
    fn save_secret(&mut self, data: &[u8]) -> Result<(), SmartcardError> {
        self.connect()?;
        self.client.set_data(data).map(|_| ()).map_err(raised)
    }

    /// `save_mnemonic` (memorycard.py:257-265) without its screens: the entropy of the
    /// words goes on the card as the records of the legacy, for this device or in the plain
    /// form. The card connects first, as the legacy does, and asks for the words then.
    fn save_key(
        &mut self,
        words: &mut dyn FnMut() -> Result<String, String>,
        encrypted: bool,
    ) -> Result<(), SmartcardError> {
        self.connect()?;
        let words = Zeroizing::new(
            words()
                .map_err(|_| SmartcardError::Failed(String::from("the wallet gives no phrase")))?,
        );
        // `bip39.mnemonic_to_bytes(self.mnemonic)` (:260)
        let entropy = words_to_entropy(&words)?;
        let mut iv = [0u8; IV_SIZE];
        if !self.random.fill(&mut iv) {
            return Err(SmartcardError::Failed(String::from(
                "Device has no source of entropy",
            )));
        }
        let data = serialize_data(
            &Secrets {
                enc: None,
                entropy: Some(&entropy),
            },
            &self.secret,
            encrypted,
            &iv,
        )?;
        self.client.set_data(&data).map(|_| ()).map_err(raised)
    }

    /// `_get_mnemonic` (memorycard.py:279-287): the words of the entropy the card holds.
    /// A card without a key, a card that holds records without the entropy, and a card that
    /// was emptied all refuse with "Key is not saved", as the legacy does while
    /// `_is_key_saved` is false.
    fn read_key(&mut self) -> Result<Option<String>, SmartcardError> {
        self.connect()?;
        let data = self.read()?;
        if data.is_empty() {
            return Err(SmartcardError::Keystore(String::from("Key is not saved")));
        }
        let parsed = parse_data(&data, &self.secret)?;
        let Some(entropy) = parsed.entropy else {
            return Err(SmartcardError::Keystore(String::from("Key is not saved")));
        };
        let words = entropy_to_words(&entropy)?;
        Ok(Some(String::from(&*words)))
    }
}
