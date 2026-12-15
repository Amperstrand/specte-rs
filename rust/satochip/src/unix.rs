//! A card reached through a socket of the host: `satochip-tool serve` holds the reader and
//! relays the commands, so that the device on the host (the loopback) needs no library of
//! pcscd in its binary.
//!
//! A frame is a tag, a length of two bytes and a payload. The device asks with `0x01`
//! (transmit an APDU), `0x02` (reset the card) and `0x03` (is a card in the seat); the relay
//! answers with `0x81` and the payload (the APDU response as the reader gives it, data and
//! status word), or with `0x80` and the text of the failure.

use std::io::{self, Read, Write};
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::Path;

use specte_smartcard::{ApduResponse, CardTransport, TransportError};

const TRANSMIT: u8 = 0x01;
const RESET: u8 = 0x02;
const PRESENT: u8 = 0x03;
const ANSWER: u8 = 0x81;
const FAILURE: u8 = 0x80;

fn read_frame(stream: &mut UnixStream) -> io::Result<(u8, Vec<u8>)> {
    let mut head = [0u8; 3];
    stream.read_exact(&mut head)?;
    let len = usize::from(u16::from_be_bytes([head[1], head[2]]));
    let mut payload = vec![0u8; len];
    stream.read_exact(&mut payload)?;
    Ok((head[0], payload))
}

fn write_frame(stream: &mut UnixStream, tag: u8, payload: &[u8]) -> io::Result<()> {
    let mut frame = Vec::with_capacity(3 + payload.len());
    frame.push(tag);
    frame.extend_from_slice(&(payload.len() as u16).to_be_bytes());
    frame.extend_from_slice(payload);
    stream.write_all(&frame)
}

/// The card of a relay, for the device.
pub struct UnixCard {
    stream: UnixStream,
}

impl UnixCard {
    /// Connects to the socket of a relay.
    pub fn connect(path: &str) -> io::Result<Self> {
        Ok(UnixCard {
            stream: UnixStream::connect(path)?,
        })
    }

    fn call(&mut self, tag: u8, payload: &[u8]) -> Result<Vec<u8>, TransportError> {
        write_frame(&mut self.stream, tag, payload).map_err(|_| TransportError::CardAbsent)?;
        match read_frame(&mut self.stream) {
            Ok((ANSWER, payload)) => Ok(payload),
            Ok((FAILURE, payload)) if payload == b"unsupported" => Err(TransportError::Unsupported),
            Ok((FAILURE, _)) | Err(_) => Err(TransportError::CommunicationFailed),
            Ok(_) => Err(TransportError::MalformedResponse),
        }
    }
}

impl CardTransport for UnixCard {
    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, TransportError> {
        let raw = self.call(TRANSMIT, apdu)?;
        ApduResponse::from_raw(&raw)
    }

    fn reset(&mut self) -> Result<Vec<u8>, TransportError> {
        self.call(RESET, &[])
    }

    fn present(&mut self) -> Result<bool, TransportError> {
        Ok(self.call(PRESENT, &[])? != [0])
    }
}

/// Makes the socket a relay listens on, in the place of a stale one.
pub fn listen(path: &str) -> io::Result<UnixListener> {
    let path = Path::new(path);
    match UnixListener::bind(path) {
        Ok(listener) => Ok(listener),
        Err(error) if path.exists() => {
            // a relay that is gone leaves its socket: one that is alive refuses the probe
            if UnixStream::connect(path).is_ok() {
                return Err(error);
            }
            std::fs::remove_file(path)?;
            UnixListener::bind(path)
        }
        Err(error) => Err(error),
    }
}

/// Relays one device at a time to the card, until the socket goes.
pub fn serve<C: CardTransport>(mut card: C, listener: UnixListener) -> io::Result<()> {
    for stream in listener.incoming() {
        let mut stream = stream?;
        while let Ok((tag, payload)) = read_frame(&mut stream) {
            let (tag, payload) = match tag {
                TRANSMIT => match card.transmit(&payload) {
                    Ok(response) => (
                        ANSWER,
                        response
                            .data
                            .into_iter()
                            .chain(response.sw.to_be_bytes())
                            .collect(),
                    ),
                    Err(error) => (FAILURE, error.to_string().into_bytes()),
                },
                RESET => match card.reset() {
                    Ok(atr) => (ANSWER, atr),
                    Err(TransportError::Unsupported) => (FAILURE, b"unsupported".to_vec()),
                    Err(error) => (FAILURE, error.to_string().into_bytes()),
                },
                PRESENT => match card.present() {
                    Ok(present) => (ANSWER, vec![u8::from(present)]),
                    Err(error) => (FAILURE, error.to_string().into_bytes()),
                },
                other => (FAILURE, format!("unknown request {other}").into_bytes()),
            };
            write_frame(&mut stream, tag, &payload)?;
        }
    }
    Ok(())
}
