//! The commands of the applet a wallet needs, inside the secure channel, with the retries
//! of `pysatochip`: a command the card refuses for a channel it lost is sent once more
//! over a new handshake, with the PIN verified again where the card was given one.

use alloc::vec;
use alloc::vec::Vec;
use core::fmt;

use secp256k1::{ecdsa::Signature, All, Message, PublicKey, Secp256k1, SecretKey};
use specte_model::RandomBytes;
use specte_smartcard::{ApduResponse, CardTransport};
use zeroize::Zeroizing;

use crate::channel::{self, Channel};
use crate::error::Error;
use crate::protocol::{
    self, ins, sw, APPLET_AID, CLA, FACTORY_RESET_P1, FACTORY_RESET_P2, PACKAGE_AID, PIN_MAX,
    PIN_MIN,
};

/// What `GET_STATUS` says of a card.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Status {
    /// The protocol of the applet, as the card reports it: `(0x00, 0x0E)` is v0.14-0.2 and
    /// `(0x00, 0x10)` is v0.16-0.2.
    pub protocol: (u8, u8),
    pub applet: (u8, u8),
    /// The tries the PIN and the PUK have left, as the card counts them.
    pub pin_tries: u8,
    pub puk_tries: u8,
    /// The card has a second factor: the wallet refuses it.
    pub needs_2fa: bool,
    pub seeded: bool,
    pub setup_done: bool,
}

impl Status {
    /// The first twelve bytes of the answer, which every version sends.
    pub fn parse(data: &[u8]) -> Result<Status, Error> {
        let Some(data) = data.get(..12) else {
            return Err(Error::Protocol("a status that is too short"));
        };
        Ok(Status {
            protocol: (data[0], data[1]),
            applet: (data[2], data[3]),
            pin_tries: data[4],
            puk_tries: data[5],
            needs_2fa: data[8] == 1,
            seeded: data[9] == 1,
            setup_done: data[10] == 1,
        })
    }

    /// Whether the protocol of the card is `major.minor` or a later one.
    pub fn at_least(&self, major: u8, minor: u8) -> bool {
        (self.protocol.0, self.protocol.1) >= (major, minor)
    }
}

impl fmt::Display for Status {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            f,
            "protocol {}.{}, applet {}.{}, PIN tries {}, PUK tries {}, {}, {}",
            self.protocol.0,
            self.protocol.1,
            self.applet.0,
            self.applet.1,
            self.pin_tries,
            self.puk_tries,
            if self.seeded { "seeded" } else { "no seed" },
            if self.setup_done {
                "set up"
            } else {
                "not set up"
            }
        )
    }
}

/// An extended public key of the card: the public key at a path and its chain code.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ExtendedKey {
    pub public: PublicKey,
    pub chaincode: [u8; 32],
}

/// The applet on a card, over a transport. The seed is the card's: nothing here holds it.
pub struct Satochip<T, R> {
    transport: T,
    random: R,
    secp: Secp256k1<All>,
    /// `None` until the card was selected; a transport that reset its card makes it stale.
    selected: bool,
    channel: Option<Channel>,
    status: Status,
    /// The PIN the card took, for the session alone: the card forgets it where it opens a
    /// channel anew (protocol v0.16) and after some commands, and it is sent again.
    pin: Option<Zeroizing<Vec<u8>>>,
    /// The authentikey of the card once the card named it or signed with it: every record
    /// it signs afterwards is checked against it.
    authentikey: Option<PublicKey>,
}

fn pin_policy(pin: &[u8]) -> Result<(), Error> {
    if (PIN_MIN..=PIN_MAX).contains(&pin.len()) {
        Ok(())
    } else {
        Err(Error::InvalidPin)
    }
}

impl<T: CardTransport, R: RandomBytes> Satochip<T, R> {
    pub fn new(transport: T, random: R) -> Self {
        Satochip {
            transport,
            random,
            secp: Secp256k1::new(),
            selected: false,
            channel: None,
            status: Status {
                protocol: (0, 0),
                applet: (0, 0),
                pin_tries: 0,
                puk_tries: 0,
                needs_2fa: false,
                seeded: false,
                setup_done: false,
            },
            pin: None,
            authentikey: None,
        }
    }

    /// The transport and the source of randomness back.
    pub fn into_inner(self) -> (T, R) {
        (self.transport, self.random)
    }

    /// The transport, for a card the caller resets or asks about.
    pub fn transport(&mut self) -> &mut T {
        &mut self.transport
    }

    /// The last status the card gave.
    pub fn status(&self) -> Status {
        self.status
    }

    /// The authentikey of the card, where it is known.
    pub fn authentikey(&self) -> Option<PublicKey> {
        self.authentikey
    }

    /// Pins the authentikey of the card the key was provisioned on: a card that answers
    /// with another one is refused from here on (`Error::WrongCard`).
    pub fn pin_authentikey(&mut self, key: PublicKey) {
        self.authentikey = Some(key);
    }

    /// Whether the PIN of the card was verified in this session.
    pub fn pin_verified(&self) -> bool {
        self.pin.is_some()
    }

    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, Error> {
        Ok(self.transport.transmit(apdu)?)
    }

    fn error_of(&self, status: u16) -> Error {
        match status {
            0x63C0..=0x63CF => Error::WrongPin((status as u8) & 0x0F),
            sw::IDENTITY_BLOCKED | 0x6983 => Error::Blocked,
            sw::UNAUTHORIZED => Error::Unauthenticated,
            sw::SETUP_NOT_DONE => Error::NotSetUp,
            sw::SETUP_ALREADY_DONE => Error::AlreadySetUp,
            sw::BIP32_UNINITIALIZED_SEED => Error::NotSeeded,
            sw::BIP32_INITIALIZED_SEED => Error::AlreadySeeded,
            sw::NO_MEMORY_LEFT => Error::CacheFull,
            sw::SECURE_CHANNEL_REQUIRED..=sw::SECURE_CHANNEL_WRONG_MAC => Error::Channel,
            other => Error::Card(other),
        }
    }

    fn random<const N: usize>(&mut self) -> Result<[u8; N], Error> {
        let mut out = [0u8; N];
        if self.random.fill(&mut out) {
            Ok(out)
        } else {
            Err(Error::NoRandomness)
        }
    }

    /// Selects the applet by its AID, and by the AID of its package where a JCRE knows it
    /// under that alone (`pysatochip` selects the package). The card closes its channel on
    /// a SELECT.
    pub fn select(&mut self) -> Result<(), Error> {
        let mut apdu = vec![0x00, 0xA4, 0x04, 0x00, APPLET_AID.len() as u8];
        apdu.extend_from_slice(&APPLET_AID);
        let mut response = self.transmit(&apdu)?;
        if response.sw == sw::FILE_NOT_FOUND {
            let mut apdu = vec![0x00, 0xA4, 0x04, 0x00, PACKAGE_AID.len() as u8];
            apdu.extend_from_slice(&PACKAGE_AID);
            response = self.transmit(&apdu)?;
        }
        if response.sw != sw::OK {
            return Err(Error::NotFound);
        }
        self.channel = None;
        self.selected = true;
        Ok(())
    }

    /// `GET_STATUS`, in the clear: the one command every version answers without a channel.
    pub fn get_status(&mut self) -> Result<Status, Error> {
        if !self.selected {
            self.select()?;
        }
        let response = self.transmit(&protocol::command(ins::GET_STATUS, 0, 0, &[]))?;
        if response.sw != sw::OK {
            return Err(self.error_of(response.sw));
        }
        self.status = Status::parse(&response.data)?;
        Ok(self.status)
    }

    /// Selects the applet and reads its status: whether the card in the seat is a Satochip,
    /// and what state it is in.
    pub fn detect(&mut self) -> Result<Status, Error> {
        self.get_status()
    }

    /// The handshake (INS 0x81) with a new ephemeral key of ours. The card forgets the PIN
    /// with it on protocol v0.16.
    pub fn open_channel(&mut self) -> Result<(), Error> {
        let bytes = Zeroizing::new(self.random::<32>()?);
        let secret = SecretKey::from_slice(&bytes[..]).map_err(|_| Error::NoRandomness)?;
        let response = self.transmit(&channel::init_request(&secret, &self.secp))?;
        if response.sw != sw::OK {
            self.channel = None;
            return Err(self.error_of(response.sw));
        }
        let handshake = channel::init_response(
            &self.secp,
            &secret,
            &response.data,
            self.authentikey.as_ref(),
        )?;
        if handshake.authentikey.is_some() {
            self.authentikey = handshake.authentikey;
        }
        self.channel = Some(handshake.channel);
        Ok(())
    }

    fn ensure_channel(&mut self) -> Result<(), Error> {
        if self.channel.is_none() {
            self.open_channel()?;
        }
        Ok(())
    }

    /// A new handshake, with the PIN given again where one was verified in this session.
    fn reopen(&mut self) -> Result<(), Error> {
        if !self.selected {
            self.select()?;
        }
        self.open_channel()?;
        if let Some(pin) = self.pin.clone() {
            self.verify_pin_inner(&pin)?;
        }
        Ok(())
    }

    /// Sends a command inside the channel and gives what came before the status word. Lost
    /// channel (`9C20` to `9C23`): a new handshake, and once more. A PIN the card forgot
    /// (`9C06`): given again, and once more.
    fn secure(&mut self, inner: &[u8]) -> Result<Vec<u8>, Error> {
        if self.status.needs_2fa {
            return Err(Error::TwoFactor);
        }
        if !self.selected {
            self.select()?;
        }
        self.ensure_channel()?;
        let (mut reopened, mut verified) = (false, false);
        loop {
            let random = self.random::<12>()?;
            let apdu = self
                .channel
                .as_mut()
                .ok_or(Error::Channel)?
                .wrap(inner, &random)?;
            let response = self.transmit(&apdu)?;
            let outcome = match response.sw {
                sw::OK => Some(match response.data.is_empty() {
                    true => Ok(Vec::new()),
                    false => self
                        .channel
                        .as_ref()
                        .ok_or(Error::Channel)?
                        .unwrap(&response.data)
                        .map(|data| data.to_vec()),
                }),
                sw::SECURE_CHANNEL_REQUIRED..=sw::SECURE_CHANNEL_WRONG_MAC if !reopened => {
                    reopened = true;
                    self.reopen()?;
                    None
                }
                sw::UNAUTHORIZED if !verified && self.pin.is_some() => {
                    verified = true;
                    if let Some(pin) = self.pin.clone() {
                        self.verify_pin_inner(&pin)?;
                    }
                    None
                }
                status => Some(Err(self.error_of(status))),
            };
            if let Some(outcome) = outcome {
                return outcome;
            }
        }
    }

    fn verify_pin_inner(&mut self, pin: &[u8]) -> Result<(), Error> {
        let inner = Zeroizing::new(protocol::command(ins::VERIFY_PIN, 0, 0, pin));
        match self.secure(&inner) {
            Ok(_) => {
                self.pin = Some(Zeroizing::new(pin.to_vec()));
                // the tries of the card start over: read what it says
                let _ = self.get_status();
                // a card of v0.14 does not name its authentikey in the handshake: read it,
                // so that every record it signs from here on is checked
                if self.authentikey.is_none() && self.status.setup_done {
                    let _ = self.get_authentikey();
                }
                Ok(())
            }
            Err(error @ (Error::WrongPin(_) | Error::Blocked)) => {
                self.pin = None;
                let _ = self.get_status();
                Err(error)
            }
            Err(error) => Err(error),
        }
    }

    /// Verifies the PIN (`0x42`) and keeps it for the session.
    pub fn verify_pin(&mut self, pin: &[u8]) -> Result<(), Error> {
        pin_policy(pin)?;
        self.verify_pin_inner(pin)
    }

    /// Changes the PIN (`0x44`): the card checks the old one itself.
    pub fn change_pin(&mut self, old: &[u8], new: &[u8]) -> Result<(), Error> {
        pin_policy(old)?;
        pin_policy(new)?;
        let mut data = Zeroizing::new(vec![old.len() as u8]);
        data.extend_from_slice(old);
        data.push(new.len() as u8);
        data.extend_from_slice(new);
        self.secure(&protocol::command(ins::CHANGE_PIN, 0, 0, &data))?;
        self.pin = Some(Zeroizing::new(new.to_vec()));
        Ok(())
    }

    /// Changes the PIN using the PIN already verified in this session.
    pub fn change_verified_pin(&mut self, new: &[u8]) -> Result<(), Error> {
        let Some(old) = self.pin.clone() else {
            return Err(Error::Unauthenticated);
        };
        self.change_pin(&old, new)
    }

    /// Unblocks a blocked PIN with the PUK (`0x46`), with a new PIN where one is given.
    /// Up to v0.15 the PUK goes in the clear of the command and the PIN stays what it was;
    /// v0.16 takes both with a length in front.
    pub fn unblock_pin(&mut self, puk: &[u8], new_pin: Option<&[u8]>) -> Result<(), Error> {
        pin_policy(puk)?;
        if let Some(new_pin) = new_pin {
            pin_policy(new_pin)?;
            if !self.status.at_least(0, 16) {
                return Err(Error::NotOnThisVersion { needs: (0, 16) });
            }
        }
        let mut data = Zeroizing::new(Vec::new());
        let mut p1 = 0;
        if self.status.at_least(0, 16) {
            data.push(puk.len() as u8);
            data.extend_from_slice(puk);
            if let Some(new_pin) = new_pin {
                data.push(new_pin.len() as u8);
                data.extend_from_slice(new_pin);
            }
        } else {
            data.extend_from_slice(puk);
            p1 = 0;
        }
        self.secure(&protocol::command(ins::UNBLOCK_PIN, p1, 0, &data))?;
        if let Some(new_pin) = new_pin {
            self.pin = Some(Zeroizing::new(new_pin.to_vec()));
        }
        self.status.pin_tries = 5;
        Ok(())
    }

    /// Forgets the PIN on the card (`0x60`) and here. The channel stays.
    pub fn logout(&mut self) -> Result<(), Error> {
        self.secure(&protocol::command(ins::LOGOUT_ALL, 0, 0, &[]))?;
        self.pin = None;
        Ok(())
    }

    /// Sets a card up (`0x2A`): the PIN and the PUK it takes from here on, five tries for
    /// the PIN and three for the PUK. The layout is the one both v0.14 and v0.16 read in
    /// full: the PIN of the second slot is random and known to nobody, and the derivation
    /// cache of v0.14 has 32 places (256 do not fit a J3R180 on v0.14-0.2: `6F00`).
    pub fn setup(&mut self, pin: &[u8], puk: &[u8]) -> Result<(), Error> {
        pin_policy(pin)?;
        pin_policy(puk)?;
        if self.status.setup_done {
            return Err(Error::AlreadySetUp);
        }
        let unused = Zeroizing::new(self.random::<16>()?);
        let mut data = Zeroizing::new(vec![8]);
        data.extend_from_slice(b"Muscle00");
        data.extend_from_slice(&[5, 3]);
        data.push(pin.len() as u8);
        data.extend_from_slice(pin);
        data.push(puk.len() as u8);
        data.extend_from_slice(puk);
        data.extend_from_slice(&[1, 1, 16]);
        data.extend_from_slice(&unused[..]);
        data.extend_from_slice(&[16]);
        data.extend_from_slice(&unused[..]);
        data.extend_from_slice(&32u16.to_be_bytes());
        data.extend_from_slice(&0u16.to_be_bytes());
        data.extend_from_slice(&[1, 1, 1]);
        self.secure(&protocol::command(ins::SETUP, 0, 0, &data))?;
        self.pin = None;
        self.status.setup_done = true;
        self.status.pin_tries = 5;
        self.status.puk_tries = 3;
        Ok(())
    }

    /// Puts a seed on the card (`0x6C`), 16 to 64 bytes: the BIP-32 master key of it is
    /// the card's from here on. Gives the authentikey, which the response is signed with.
    pub fn import_seed(&mut self, seed: &[u8]) -> Result<PublicKey, Error> {
        if !(16..=64).contains(&seed.len()) {
            return Err(Error::Protocol("a seed of 16 to 64 bytes that is needed"));
        }
        let data = Zeroizing::new(self.secure(&protocol::command(
            ins::BIP32_IMPORT_SEED,
            seed.len() as u8,
            0,
            seed,
        ))?);
        let (authentikey, _) = channel::recover_record(&self.secp, &data, 0)?;
        self.authentikey = Some(authentikey);
        self.status.seeded = true;
        Ok(authentikey)
    }

    /// Wipes the seed of the card (`0x77`), PIN and setup staying: the PIN is in the
    /// command, and the card forgets it afterwards. Not on v0.14-0.2, where the command
    /// clears the curve of the key object and no key derives afterwards (the cardbench of
    /// 2026-11-02): a card of that version takes a factory reset instead.
    pub fn reset_seed(&mut self, pin: &[u8]) -> Result<(), Error> {
        pin_policy(pin)?;
        if !self.status.at_least(0, 16) {
            return Err(Error::NotOnThisVersion { needs: (0, 16) });
        }
        if !self.status.seeded {
            return Err(Error::NotSeeded);
        }
        let inner = Zeroizing::new(protocol::command(
            ins::BIP32_RESET_SEED,
            pin.len() as u8,
            0,
            pin,
        ));
        self.secure(&inner)?;
        self.status.seeded = false;
        Ok(())
    }

    /// The authentikey of the card (`0xAD`): made when the applet was installed, never
    /// changed by a seed or a reset. A card of v0.14 wants the PIN verified first.
    pub fn get_authentikey(&mut self) -> Result<PublicKey, Error> {
        let data = self.secure(&protocol::command(ins::EXPORT_AUTHENTIKEY, 0, 0, &[]))?;
        let (authentikey, _) = channel::recover_record(&self.secp, &data, 0)?;
        self.authentikey = Some(authentikey);
        Ok(authentikey)
    }

    /// The extended public key at a path (`0x6D`), at most ten steps deep. Both signatures
    /// of the record are checked: the one of the key itself, which tells the parity of its
    /// y, and the one of the authentikey where it is known. `for_signing` leaves the key on
    /// the card for the signature that follows; without it the card does not keep the key.
    pub fn extended_key(&mut self, path: &[u32], for_signing: bool) -> Result<ExtendedKey, Error> {
        if path.len() > 10 {
            return Err(Error::TooLong);
        }
        if !self.status.setup_done {
            return Err(Error::NotSetUp);
        }
        if !self.status.seeded {
            return Err(Error::NotSeeded);
        }
        let mut data = Vec::with_capacity(4 * path.len());
        for step in path {
            data.extend_from_slice(&step.to_be_bytes());
        }
        let p2 = if for_signing { 0x00 } else { 0x40 };
        let response = match self.secure(&protocol::command(
            ins::BIP32_GET_EXTENDED_KEY,
            path.len() as u8,
            p2,
            &data,
        )) {
            Err(Error::CacheFull) => {
                // v0.14 caches every key it derives, and its cache is full: wiped with 0x80
                self.secure(&protocol::command(
                    ins::BIP32_GET_EXTENDED_KEY,
                    path.len() as u8,
                    p2 | 0x80,
                    &data,
                ))?
            }
            response => response?,
        };
        let Some(chaincode) = response.get(..32) else {
            return Err(Error::Protocol("an extended key that is too short"));
        };
        let (public, signed) = channel::recover_record(&self.secp, &response, 32)?;
        if let Some(authentikey) = &self.authentikey {
            let signature = channel::authentikey_signature(&response, signed.len())?.ok_or(
                Error::Protocol("an extended key without the signature of the authentikey"),
            )?;
            if !channel::verifies(
                &self.secp,
                channel::digest_of(&[signed]),
                signature,
                authentikey,
            ) {
                return Err(Error::WrongCard);
            }
        }
        let mut bytes = [0u8; 32];
        bytes.copy_from_slice(chaincode);
        Ok(ExtendedKey {
            public,
            chaincode: bytes,
        })
    }

    /// A signature (`0x7A`, DER, with a low S) over the 32-byte digest a transaction gives,
    /// with the key at a path, which is derived in the same session: on v0.16 the card
    /// keeps a derived key for its signature in RAM alone. The signature is checked against
    /// the key before it is given back: the card does not make its S low, and a fault is not
    /// a signature.
    pub fn sign_hash(&mut self, path: &[u32], digest: &[u8; 32]) -> Result<Vec<u8>, Error> {
        let key = self.extended_key(path, true)?;
        self.sign_staged(&key, digest)
    }

    /// The signature with the key the last [`Self::extended_key`] left for signing.
    fn sign_staged(&mut self, key: &ExtendedKey, digest: &[u8; 32]) -> Result<Vec<u8>, Error> {
        let der = self.secure(&protocol::command(
            ins::SIGN_TRANSACTION_HASH,
            0xFF,
            0,
            digest,
        ))?;
        let mut signature = Signature::from_der(&der)
            .map_err(|_| Error::Protocol("a signature that does not parse"))?;
        signature.normalize_s();
        if self
            .secp
            .verify_ecdsa(&Message::from_digest(*digest), &signature, &key.public)
            .is_err()
        {
            return Err(Error::SignatureInvalid);
        }
        Ok(signature.serialize_der().to_vec())
    }

    /// Back to the state the applet was installed in (`0xFD` on v0.16, in the channel; on
    /// the cards before, `0xFF` in the clear, the first command after each of five power
    /// cycles, which the transport's reset gives). The seed, the PIN and the PUK go; the
    /// authentikey stays.
    pub fn factory_reset(&mut self) -> Result<(), Error> {
        if !self.status.setup_done {
            return Err(Error::NotSetUp);
        }
        if self.status.at_least(0, 16) {
            self.secure(&protocol::command(
                ins::RESET_TO_FACTORY,
                FACTORY_RESET_P1,
                FACTORY_RESET_P2,
                &[],
            ))?;
        } else {
            for left in (0..5u16).rev() {
                self.transport.reset()?;
                self.select()?;
                let response = self.transmit(&[CLA, ins::RESET_TO_FACTORY_OLD, 0, 0, 0])?;
                if response.sw != sw::RESET_DONE | left {
                    return Err(self.error_of(response.sw));
                }
            }
        }
        self.channel = None;
        self.pin = None;
        self.status = Status {
            seeded: false,
            setup_done: false,
            pin_tries: 0,
            puk_tries: 0,
            ..self.status
        };
        Ok(())
    }

    /// The label of the card (`0x3D`), where it has one.
    pub fn label(&mut self) -> Result<Vec<u8>, Error> {
        let data = self.secure(&protocol::command(ins::CARD_LABEL, 0, 1, &[]))?;
        let Some(len) = data.first().copied() else {
            return Err(Error::Protocol("a label without its length"));
        };
        let label = data
            .get(1..1 + usize::from(len))
            .ok_or(Error::Protocol("a label that is too short"))?;
        Ok(label.to_vec())
    }

    /// Names the card (`0x3D`), with 64 bytes at most.
    pub fn set_label(&mut self, label: &[u8]) -> Result<(), Error> {
        if label.len() > 64 {
            return Err(Error::TooLong);
        }
        let mut data = vec![label.len() as u8];
        data.extend_from_slice(label);
        self.secure(&protocol::command(ins::CARD_LABEL, 0, 0, &data))
            .map(|_| ())
    }
}
