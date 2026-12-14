use super::*;
use alloc::format;
use alloc::vec;

/// The device writes its acknowledgement first (usb.py:15, :162).
#[test]
fn the_acknowledgement_is_ack_and_the_end_of_a_line() {
    assert_eq!(ACK, b"ACK\r\n");
    let written = sent(|s| s.ack());
    assert_eq!(written.writes, vec![b"ACK\r\n".to_vec()], "one write");
}

/// `respond` writes the data, then the end of a line (usb.py:99-101).
#[test]
fn respond_writes_the_data_then_the_end_of_a_line() {
    let written = sent(|s| s.respond(b"error: User cancelled"));
    assert_eq!(
        written.writes,
        vec![b"error: User cancelled".to_vec(), b"\r\n".to_vec()]
    );
    let empty = sent(|s| s.respond(b""));
    assert_eq!(
        empty.writes,
        vec![b"".to_vec(), b"\r\n".to_vec()],
        "the empty answer is an empty line"
    );
    assert_eq!(empty.bytes(), b"\r\n");
}

/// A stream goes in pieces of 32 bytes, then an empty line (usb.py:91-97).
#[test]
fn a_stream_is_sent_in_pieces_of_32_bytes_then_an_empty_line() {
    let written = sent(|s| s.send_data(&[b'a'; 70]));
    assert_eq!(
        written.writes,
        vec![
            b"a".repeat(32),
            b"a".repeat(32),
            b"a".repeat(6),
            b"".to_vec(),
            b"\r\n".to_vec()
        ]
    );
    assert_eq!(written.bytes().len(), 72, "70 bytes and the end of a line");
}

/// A stream shorter than a piece is one write, then the empty line (usb.py:93-97).
#[test]
fn a_stream_shorter_than_a_piece_is_one_write_and_an_empty_line() {
    let written = sent(|s| s.send_data(b"73c5da0a"));
    assert_eq!(
        written.writes,
        vec![b"73c5da0a".to_vec(), b"".to_vec(), b"\r\n".to_vec()]
    );
}

/// A stream of exactly a piece is one piece, then the empty line (usb.py:93-97).
#[test]
fn a_stream_of_32_bytes_is_one_piece_and_an_empty_line() {
    let written = sent(|s| s.send_data(&[b'z'; 32]));
    assert_eq!(
        written.writes,
        vec![b"z".repeat(32), b"".to_vec(), b"\r\n".to_vec()]
    );
}

/// `success` and an error are the data and the end of a line, two writes (usb.py:79-81,
/// :170); any other result is a stream (usb.py:83-89).
#[test]
fn an_answer_is_success_a_line_of_error_or_a_stream() {
    let written = sent(|s| s.answer("success"));
    assert_eq!(written.bytes(), b"success\r\n");
    assert_eq!(
        written.writes.len(),
        2,
        "respond, not a stream: the data, then the end"
    );

    let written = sent(|s| s.answer("error: User cancelled"));
    assert_eq!(written.bytes(), b"error: User cancelled\r\n");
    assert_eq!(
        written.writes.len(),
        2,
        "an error is responded to, in one piece"
    );
    let long = format!("error: {}", "m".repeat(100));
    let written = sent(|s| s.answer(&long));
    assert_eq!(
        written.writes.len(),
        2,
        "a long error too: respond, not a stream"
    );

    let written = sent(|s| s.answer("73c5da0a"));
    assert_eq!(written.bytes(), b"73c5da0a\r\n");
    let long = "x".repeat(100);
    let written = sent(|s| s.answer(&long));
    assert_eq!(written.bytes(), format!("{long}\r\n").as_bytes());
    assert_eq!(
        written.writes.len(),
        4 + 2,
        "four pieces of 32 bytes, an empty write, the end"
    );
}

/// The empty command is answered with an empty line before the manager is asked
/// (usb.py:70-73): `take` says it is the empty one, and the answer is the end of a line.
#[test]
fn the_empty_command_is_answered_with_an_empty_line() {
    assert_eq!(take(b""), Command::Empty);
    assert_eq!(
        take(b"fingerprint"),
        Command::ForTheManager(b"fingerprint".as_slice())
    );
    assert_eq!(
        take(b" "),
        Command::ForTheManager(b" ".as_slice()),
        "a space is not nothing: the device asks the manager (label.py:33-35)"
    );
    let written = sent(|s| {
        s.ack();
        if take(b"") == Command::Empty {
            s.respond(b"");
        }
    });
    assert_eq!(written.bytes(), b"ACK\r\n\r\n");
}
