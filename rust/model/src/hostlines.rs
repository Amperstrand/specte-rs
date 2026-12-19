//! The two lines the legacy gives for an error on the way of a request of a host, as a
//! `BaseError` prints it (src/errors.py): the alert of a `HostError` that a host raises
//! ([`host_error`]), and the alert of an error the legacy did not expect
//! ([`unexpected`]). Until this module each host of the model wrote the two its own way
//! (`sdhost`, `qrhost`); the lines are the legacy's, so they are written here once.
//!
//! The third line is what the legacy says of a request no app knows
//! ([`no_app_knows_line`]). The model wrote it in `Model::no_app_knows` and the wallet
//! wrote it in its `answer`; each still puts its own `error: ` in front of it.
//!
//! The line of the port for an error of the smartcard the key of the device is on
//! ([`smartcard_error`]) stands beside the three: it is the port's own, and written once
//! too. So does what the panel says when the card left in the middle of a request
//! ([`card_session_lost`]).

use alloc::format;
use alloc::string::String;
use core::fmt;

use crate::python_quoted;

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

/// The line of the legacy's host for a request no app knows and that makes no key
/// (`maybe_import_mnemonic` refused it, src/specter.py:650-677): what is left of the request
/// after the door of the mnemonic read its first 240 bytes (`stream.read(240)`,
/// src/specter.py:653), a hundred bytes at most (`stream.read(100)` of the refusal,
/// src/specter.py:707), as MicroPython prints bytes ([`python_quoted`]). Nothing is left,
/// `b''`, for a request of 240 bytes or fewer (#176). Without `error: ` in front: the model
/// puts it there (`Model::no_app_knows`), and so does the wallet.
pub fn no_app_knows_line(request: &str) -> String {
    let bytes = request.as_bytes();
    let rest = bytes.get(240..).unwrap_or(&[]);
    format!(
        "Can't find matching app for this request:\n\n b{}",
        python_quoted(&rest[..rest.len().min(100)])
    )
}

/// The alert of the port for an error of the smartcard the key of the device is on (the
/// Satochip): the title, then what the card said. The title is not the legacy's: the
/// legacy has no Satochip, and a keystore of the legacy raises a `BaseError` that prints
/// the name of its class (`Keystore error`, `PIN error`, src/keystore/core.py).
pub(crate) fn smartcard_error(said: impl fmt::Display) -> String {
    format!("Smartcard error: {said}")
}

/// The alert of the port when a request was refused because the session with the smartcard
/// is gone (the card left while the transaction was on the screen): what was not done, what
/// the card said, and what to do. With the title of [`smartcard_error`]: the `error` state
/// of the spec splits a line at the first `: ` into its title and its message.
pub(crate) fn card_session_lost(said: impl fmt::Display) -> String {
    format!(
        "Smartcard error: Nothing was signed ({said}).\n\nPut the card back and enter its PIN."
    )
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
            unexpected(String::from("invalid base64 QR payload")),
            "Unknown error: invalid base64 QR payload"
        );
        assert_eq!(
            unexpected(&StorageError::Absent),
            "Unknown error: the card is not present"
        );
        assert_eq!(
            unexpected(StorageError::Failed(String::from("I/O"))),
            "Unknown error: the card failed: I/O"
        );
    }

    /// The line of the legacy's host for a request no app knows: what is left of the request
    /// after the door of the mnemonic read its first 240 bytes, a hundred bytes at most, as
    /// MicroPython prints bytes (the lines the oracle wrote for each case, 2026-12-19).
    /// Both hosts of the model print it with `error: ` in front (`rust/model/tests/crypto.rs`,
    /// `rust/crypto/src/tests/host_requests.rs`).
    #[test]
    fn the_line_of_a_request_no_app_knows_is_the_legacy_s() {
        let line = |shown: &str| format!("Can't find matching app for this request:\n\n {shown}");
        let nothing = line("b''");
        // a request of 240 bytes or fewer: the door read all of it
        assert_eq!(no_app_knows_line("backup"), nothing);
        assert_eq!(no_app_knows_line("nonsense"), nothing);
        assert_eq!(no_app_knows_line("sign cHNidP8B"), nothing);
        assert_eq!(no_app_knows_line(""), nothing);
        assert_eq!(no_app_knows_line(&"x".repeat(240)), nothing);
        // what follows the 240 bytes, a hundred at most
        let sixteen = "0123456789abcdef";
        assert_eq!(
            no_app_knows_line(&format!("{}{}", "x".repeat(240), sixteen.repeat(7))),
            line(&format!("b'{}0123'", sixteen.repeat(6)))
        );
        // the escapes of Python, and a byte outside the printable ASCII
        assert_eq!(
            no_app_knows_line(&format!("{}a\nb", "x".repeat(240))),
            line("b'a\\nb'")
        );
        assert_eq!(
            no_app_knows_line(&format!("{}a\\nb", "x".repeat(240))),
            line("b'a\\\\nb'")
        );
        assert_eq!(
            no_app_knows_line(&format!("{}\u{7f}\u{0}\t", "x".repeat(240))),
            line("b'\\x7f\\x00\\t'")
        );
        // the cut is at a byte: the second byte of a character of two is printed alone
        assert_eq!(
            no_app_knows_line(&format!("{}\u{e9}zzzzz", "x".repeat(239))),
            line("b'\\xa9zzzzz'")
        );
        // a quote among the bytes that were read changes nothing; one among those that are
        // left is printed between double quotes when there is no double one
        assert_eq!(
            no_app_knows_line(&format!("it's{}", "x".repeat(236))),
            nothing
        );
        assert_eq!(
            no_app_knows_line(&format!("{}it's rest", "x".repeat(240))),
            line("b\"it's rest\"")
        );
        assert_eq!(
            no_app_knows_line(&format!("{}a\\b'c\"d", "x".repeat(240))),
            line("b'a\\\\b\\'c\"d'")
        );
    }

    /// What the panel says when the session with the card is gone at the end of a request:
    /// the title of an error of the smartcard, then that nothing was signed, why, and what
    /// to do.
    #[test]
    fn the_line_of_a_request_the_card_left_says_that_nothing_was_signed() {
        let line = card_session_lost("card is not present");
        assert_eq!(
            line,
            "Smartcard error: Nothing was signed (card is not present).\n\nPut the card back and enter its PIN."
        );
        // the title and the message the `error` state makes of it
        assert_eq!(
            line.split_once(": ").map(|(t, m)| (t, m.lines().next().unwrap_or(""))),
            Some(("Smartcard error", "Nothing was signed (card is not present)."))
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
