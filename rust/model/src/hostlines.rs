//! The two lines the legacy gives for an error on the way of a request of a host, as a
//! `BaseError` prints it (src/errors.py): the alert of a `HostError` that a host raises
//! ([`host_error`]), and the alert of an error the legacy did not expect
//! ([`unexpected`]). Until this module each host of the model wrote the two its own way
//! (`sdhost`, `qrhost`); the lines are the legacy's, so they are written here once. The
//! line of the port for an error of the smartcard the key of the device is on
//! ([`smartcard_error`]) stands beside them: it is the port's own, and written once too.

use alloc::format;
use alloc::string::String;
use core::fmt;

/// The alert of the legacy for an error of a host (`raise HostError(str(e))`): the name
/// of its class, and the message alone, as a `BaseError` prints it (src/errors.py).
pub(crate) fn host_error(message: impl fmt::Display) -> String {
    format!("Host error: {message}")
}

/// The alert of the legacy for an error it did not expect (`gui.error`): what was said.
/// A call on the card that is there raises in the legacy, and what it says is what the
/// card said; a frame the camera host refuses says what the decoder said.
pub(crate) fn unexpected(said: impl fmt::Display) -> String {
    format!("Unknown error: {said}")
}

/// The alert of the port for an error of the smartcard the key of the device is on (the
/// Satochip): the title, then what the card said. The title is not the legacy's: the
/// legacy has no Satochip, and a keystore of the legacy raises a `BaseError` that prints
/// the name of its class (`Keystore error`, `PIN error`, src/keystore/core.py).
pub(crate) fn smartcard_error(said: impl fmt::Display) -> String {
    format!("Smartcard error: {said}")
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::StorageError;

    /// The lines the legacy showed for them; two of the card host are rows of the spec
    /// (`Host error: SD card is not inserted`, `Host error: No matching files found on the
    /// SD card`, src/hosts/sd.py:80).
    #[test]
    fn the_two_lines_of_an_error_are_the_legacy_s() {
        assert_eq!(
            host_error("No matching files found on the SD card"),
            "Host error: No matching files found on the SD card"
        );
        assert_eq!(
            host_error(String::from("Invalid prefix")),
            "Host error: Invalid prefix"
        );
        assert_eq!(
            unexpected("Checksum mismatch"),
            "Unknown error: Checksum mismatch"
        );
        assert_eq!(
            unexpected(&String::from("invalid base64 QR payload")),
            "Unknown error: invalid base64 QR payload"
        );
        assert_eq!(
            unexpected(&StorageError::Absent),
            "Unknown error: the card is not present"
        );
        assert_eq!(
            unexpected(&StorageError::Failed(String::from("I/O"))),
            "Unknown error: the card failed: I/O"
        );
    }

    /// The line of the port for the smartcard the key of the device is on: what the
    /// model shows for a PIN the card is not given (`Error::InvalidPin` of the client).
    #[test]
    fn the_line_of_an_error_of_the_smartcard_is_the_port_s() {
        assert_eq!(
            smartcard_error("a PIN is 4 to 16 bytes"),
            "Smartcard error: a PIN is 4 to 16 bytes"
        );
    }
}
