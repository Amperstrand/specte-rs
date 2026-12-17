//! How one line of the harness is read and how the session answers it: the hex of an APDU, the noise around a
//! line, a key that is one digit, and the acknowledgement event of a command.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use serde_json::{json, Value as J};

pub(super) fn is_digit(key: &str) -> bool {
    key.len() == 1 && key.as_bytes()[0].is_ascii_digit()
}

/// The bytes of a line of hex, in either case; blanks between them are fine. `Err` for a
/// line that is not hex: a character that is not a digit of hex, or a byte of one digit.
pub(super) fn from_hex(text: &str) -> Result<Vec<u8>, String> {
    let mut digits: Vec<u32> = Vec::new();
    for c in text.chars().filter(|c| !c.is_whitespace()) {
        digits.push(
            c.to_digit(16)
                .ok_or_else(|| format!("the apdu is not hex: {c}"))?,
        );
    }
    if !digits.len().is_multiple_of(2) {
        return Err("the apdu is not hex: a byte of one digit".into());
    }
    Ok(digits
        .chunks(2)
        .map(|pair| (pair[0] << 4 | pair[1]) as u8)
        .collect())
}

/// The bytes as a line of hex, lower case.
pub(super) fn to_hex(bytes: &[u8]) -> String {
    bytes.iter().map(|byte| format!("{byte:02x}")).collect()
}

/// The line without what a terminal or a fresh flash adds around it.
pub(super) fn trim(line: &[u8]) -> &[u8] {
    let noise = |b: u8| matches!(b, 0 | b' ' | b'\t' | b'\r' | b'\n');
    let start = line.iter().position(|b| !noise(*b)).unwrap_or(line.len());
    let end = line
        .iter()
        .rposition(|b| !noise(*b))
        .map_or(start, |i| i + 1);
    &line[start..end]
}

pub(super) fn ack(cmd: &str, seq: u64, ok: bool, error: Option<&str>) -> String {
    said(cmd, seq, ok, error, J::Null)
}

/// The acknowledgement of a command, with the fields that are the command's own.
pub(super) fn said(cmd: &str, seq: u64, ok: bool, error: Option<&str>, fields: J) -> String {
    let mut event = json!({"event": "ack", "cmd": cmd, "ok": ok, "error": error, "seq": seq});
    merge(&mut event, fields);
    event.to_string()
}

/// The board's fields join the event; anything the board does not say is left out.
pub(super) fn merge(event: &mut J, fields: J) {
    if let (J::Object(event), J::Object(fields)) = (event, fields) {
        event.extend(fields);
    }
}
