//! A jCardSim applet over the TCP port of its simulator (`simulator.jar -p PORT`): the
//! bench proves a version of the applet on it before a card has it. The stream has no
//! framing — a command is answered with one response, and the end of the response is the
//! silence after it, which is how the bridge of the bench (`vicc.py`) reads it too.
//!
//! The simulator has no power cycle: the applet lives in the JVM until the simulator is
//! killed, so [`CardTransport::reset`] is refused.

use std::io::{Read, Write};
use std::net::TcpStream;
use std::time::Duration;

use specte_smartcard::{ApduResponse, CardTransport, TransportError};

/// The first answer of a command may take a handshake of the applet; the ones after it
/// are pieces of the same response.
const FIRST_ANSWER: Duration = Duration::from_secs(30);
const QUIET: Duration = Duration::from_millis(150);
const BUFFER: usize = 261;

pub struct SimCard {
    stream: TcpStream,
    address: String,
}

impl SimCard {
    pub fn connect(address: &str) -> Result<Self, TransportError> {
        let stream = TcpStream::connect(address).map_err(|_| TransportError::CardAbsent)?;
        stream
            .set_nodelay(true)
            .map_err(|_| TransportError::CommunicationFailed)?;
        Ok(Self {
            stream,
            address: address.to_string(),
        })
    }

    pub fn address(&self) -> &str {
        &self.address
    }
}

impl CardTransport for SimCard {
    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, TransportError> {
        self.stream
            .write_all(apdu)
            .map_err(|_| TransportError::CommunicationFailed)?;
        let mut answer = Vec::new();
        let mut buffer = [0u8; BUFFER];
        loop {
            let wait = if answer.is_empty() {
                FIRST_ANSWER
            } else {
                QUIET
            };
            self.stream
                .set_read_timeout(Some(wait))
                .map_err(|_| TransportError::CommunicationFailed)?;
            match self.stream.read(&mut buffer) {
                Ok(0) => return Err(TransportError::CommunicationFailed),
                Ok(read) => answer.extend_from_slice(&buffer[..read]),
                Err(error)
                    if matches!(
                        error.kind(),
                        std::io::ErrorKind::WouldBlock | std::io::ErrorKind::TimedOut
                    ) =>
                {
                    break
                }
                Err(_) => return Err(TransportError::CommunicationFailed),
            }
        }
        let status = answer
            .len()
            .checked_sub(2)
            .ok_or(TransportError::MalformedResponse)?;
        let sw = u16::from_be_bytes([answer[status], answer[status + 1]]);
        answer.truncate(status);
        Ok(ApduResponse { data: answer, sw })
    }

    fn reset(&mut self) -> Result<Vec<u8>, TransportError> {
        Err(TransportError::Unsupported)
    }
}
