use alloc::vec::Vec;
use core::fmt;

use bitcoin_hashes::{sha256, Hash};
use secp256k1::{PublicKey, Secp256k1, SecretKey};
use zeroize::Zeroizing;

use crate::apdu::{
    build_apdu, CardTransport, TransportError, AID, CLOSE_SECURE_CHANNEL, ERR_WRONG_LENGTH,
    GET_PUBKEY, GET_RANDOM_CLEAR, OPEN_SECURE_CHANNEL, SECURE_MSG, SELECT, SW_OK,
};
use crate::channel::{ChannelError, SecureChannel};

pub const CMD_ECHO: [u8; 2] = [0x00, 0x00];
pub const CMD_SECURE_RANDOM: [u8; 2] = [0x01, 0x00];
pub const CMD_PIN_STATUS: [u8; 2] = [0x03, 0x00];
pub const CMD_UNLOCK: [u8; 2] = [0x03, 0x01];
pub const CMD_LOCK: [u8; 2] = [0x03, 0x02];
pub const CMD_CHANGE_PIN: [u8; 2] = [0x03, 0x03];
pub const CMD_SET_PIN: [u8; 2] = [0x03, 0x04];
pub const CMD_UNSET_PIN: [u8; 2] = [0x03, 0x05];
pub const CMD_GET_DATA: [u8; 2] = [0x05, 0x00];
pub const CMD_SET_DATA: [u8; 2] = [0x05, 0x01];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PinState {
    NoPin = 0,
    Locked = 1,
    Unlocked = 2,
    Bricked = 3,
}

impl PinState {
    pub fn from_byte(b: u8) -> Option<Self> {
        match b {
            0 => Some(Self::NoPin),
            1 => Some(Self::Locked),
            2 => Some(Self::Unlocked),
            3 => Some(Self::Bricked),
            _ => None,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PinStatus {
    pub attempts_left: u8,
    pub attempts_max: u8,
    pub state: PinState,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ClientError {
    Transport(TransportError),
    IsoStatus(u16),
    Channel(ChannelError),
    InvalidPubkey,
    InvalidResponse,
}

impl fmt::Display for ClientError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Transport(e) => write!(f, "transport error: {}", e),
            Self::IsoStatus(sw) => write!(f, "ISO status word {:04x}", sw),
            Self::Channel(e) => write!(f, "channel error: {}", e),
            Self::InvalidPubkey => write!(f, "invalid secp256k1 public key"),
            Self::InvalidResponse => write!(f, "unexpected response from card"),
        }
    }
}

impl From<TransportError> for ClientError {
    fn from(e: TransportError) -> Self {
        Self::Transport(e)
    }
}

impl From<ChannelError> for ClientError {
    fn from(e: ChannelError) -> Self {
        Self::Channel(e)
    }
}

pub struct MemoryCardClient<T: CardTransport> {
    transport: T,
    secp: Secp256k1<secp256k1::All>,
    channel: SecureChannel,
}

impl<T: CardTransport> MemoryCardClient<T> {
    pub fn new(transport: T) -> Self {
        Self {
            transport,
            secp: Secp256k1::new(),
            channel: SecureChannel::new(),
        }
    }

    pub fn transport(&self) -> &T {
        &self.transport
    }

    pub fn transport_mut(&mut self) -> &mut T {
        &mut self.transport
    }

    pub fn channel(&self) -> &SecureChannel {
        &self.channel
    }

    pub fn reset(&mut self) -> Result<Vec<u8>, ClientError> {
        self.channel.close();
        Ok(self.transport.reset()?)
    }

    fn send_apdu(
        &mut self,
        header: [u8; 4],
        payload: Option<&[u8]>,
    ) -> Result<Vec<u8>, ClientError> {
        let apdu = build_apdu(header, payload)
            .map_err(|_| ClientError::Channel(ChannelError::CardError(ERR_WRONG_LENGTH)))?;
        let resp = self.transport.transmit(&apdu)?;
        if resp.sw != SW_OK {
            return Err(ClientError::IsoStatus(resp.sw));
        }
        Ok(resp.data)
    }

    pub fn select(&mut self) -> Result<(), ClientError> {
        self.send_apdu(SELECT, Some(&AID))?;
        Ok(())
    }

    pub fn get_random_clear(&mut self) -> Result<[u8; 32], ClientError> {
        let data = self.send_apdu(GET_RANDOM_CLEAR, None)?;
        data.try_into().map_err(|_| ClientError::InvalidResponse)
    }

    pub fn get_pubkey(&mut self) -> Result<PublicKey, ClientError> {
        let data = self.send_apdu(GET_PUBKEY, None)?;
        if data.len() != 65 || data[0] != 0x04 {
            return Err(ClientError::InvalidPubkey);
        }
        let pubkey = PublicKey::from_slice(&data).map_err(|_| ClientError::InvalidPubkey)?;
        self.channel.set_card_pubkey(pubkey);
        Ok(pubkey)
    }

    pub fn open_channel(&mut self, host_ephemeral: &SecretKey) -> Result<[u8; 4], ClientError> {
        if self.channel.card_pubkey().is_none() {
            self.get_pubkey()?;
        }
        let host_pub = PublicKey::from_secret_key(&self.secp, host_ephemeral);
        let uncompressed = host_pub.serialize_uncompressed();
        let resp = self.send_apdu(OPEN_SECURE_CHANNEL, Some(&uncompressed))?;
        let fp = self
            .channel
            .finish_open_es(&self.secp, host_ephemeral, &resp)?;
        Ok(fp)
    }

    pub fn close_channel(&mut self) -> Result<(), ClientError> {
        self.send_apdu(CLOSE_SECURE_CHANNEL, None)?;
        self.channel.close();
        Ok(())
    }

    fn secure_request(&mut self, payload: &[u8]) -> Result<Zeroizing<Vec<u8>>, ClientError> {
        let frame = self.channel.encrypt(payload)?;
        let resp = self.send_apdu(SECURE_MSG, Some(&frame))?;
        let plain = self.channel.decrypt(&resp)?;
        self.channel.advance_iv();
        if plain.len() < 2 {
            return Err(ClientError::Channel(ChannelError::InvalidResponse));
        }
        let code = u16::from_be_bytes([plain[0], plain[1]]);
        if code != SW_OK {
            return Err(ClientError::Channel(ChannelError::CardError(code)));
        }
        Ok(Zeroizing::new(plain[2..].to_vec()))
    }

    pub fn ping(&mut self) -> Result<(), ClientError> {
        let mut req = Vec::with_capacity(6);
        req.extend_from_slice(&CMD_ECHO);
        req.extend_from_slice(b"ping");
        let resp = self.secure_request(&req)?;
        if resp.as_slice() != b"ping" {
            return Err(ClientError::InvalidResponse);
        }
        Ok(())
    }

    pub fn get_random(&mut self) -> Result<[u8; 32], ClientError> {
        let resp = self.secure_request(&CMD_SECURE_RANDOM)?;
        resp.as_slice()
            .try_into()
            .map_err(|_| ClientError::InvalidResponse)
    }

    pub fn pin_status(&mut self) -> Result<PinStatus, ClientError> {
        let resp = self.secure_request(&CMD_PIN_STATUS)?;
        if resp.len() != 3 {
            return Err(ClientError::InvalidResponse);
        }
        let state = PinState::from_byte(resp[2]).ok_or(ClientError::InvalidResponse)?;
        Ok(PinStatus {
            attempts_left: resp[0],
            attempts_max: resp[1],
            state,
        })
    }

    pub fn unlock(&mut self, pin: &str) -> Result<(), ClientError> {
        let hash = Zeroizing::new(sha256::Hash::hash(pin.as_bytes()).to_byte_array());
        let mut req = Zeroizing::new(Vec::with_capacity(34));
        req.extend_from_slice(&CMD_UNLOCK);
        req.extend_from_slice(hash.as_ref());
        self.secure_request(&req)?;
        Ok(())
    }

    pub fn lock(&mut self) -> Result<(), ClientError> {
        self.secure_request(&CMD_LOCK)?;
        Ok(())
    }

    pub fn set_pin(&mut self, pin: &str) -> Result<(), ClientError> {
        let hash = Zeroizing::new(sha256::Hash::hash(pin.as_bytes()).to_byte_array());
        let mut req = Zeroizing::new(Vec::with_capacity(34));
        req.extend_from_slice(&CMD_SET_PIN);
        req.extend_from_slice(hash.as_ref());
        self.secure_request(&req)?;
        Ok(())
    }

    pub fn change_pin(&mut self, old_pin: &str, new_pin: &str) -> Result<(), ClientError> {
        let h1 = Zeroizing::new(sha256::Hash::hash(old_pin.as_bytes()).to_byte_array());
        let h2 = Zeroizing::new(sha256::Hash::hash(new_pin.as_bytes()).to_byte_array());
        let mut req = Zeroizing::new(Vec::with_capacity(2 + 1 + 32 + 1 + 32));
        req.extend_from_slice(&CMD_CHANGE_PIN);
        req.push(32);
        req.extend_from_slice(h1.as_ref());
        req.push(32);
        req.extend_from_slice(h2.as_ref());
        self.secure_request(&req)?;
        Ok(())
    }

    pub fn unset_pin(&mut self, pin: &str) -> Result<(), ClientError> {
        let hash = Zeroizing::new(sha256::Hash::hash(pin.as_bytes()).to_byte_array());
        let mut req = Zeroizing::new(Vec::with_capacity(34));
        req.extend_from_slice(&CMD_UNSET_PIN);
        req.extend_from_slice(hash.as_ref());
        self.secure_request(&req)?;
        Ok(())
    }

    pub fn get_data(&mut self) -> Result<Zeroizing<Vec<u8>>, ClientError> {
        self.secure_request(&CMD_GET_DATA)
    }

    pub fn set_data(&mut self, data: &[u8]) -> Result<Zeroizing<Vec<u8>>, ClientError> {
        let mut req = Zeroizing::new(Vec::with_capacity(2 + data.len()));
        req.extend_from_slice(&CMD_SET_DATA);
        req.extend_from_slice(data);
        self.secure_request(&req)
    }
}
