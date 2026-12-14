use super::*;
use alloc::vec::Vec;

/// Past the limit the receiver says so at once, before any end, keeps nothing, and drops
/// what comes until the end of that command. That end is no command, and the tail of the
/// command before it is not either: the receiver is ready again, with what follows.
#[test]
fn a_command_over_the_limit_is_said_at_the_limit_and_dropped_to_its_end() {
    let mut receiver = Receiver::with_limit(8);
    assert_eq!(
        receiver.push(b"12345678"),
        Taken::Nothing,
        "at the limit is not over it"
    );
    assert_eq!(
        receiver.push(b"9"),
        Taken::TooLong,
        "the ninth byte: said at once, with no end in sight"
    );
    assert_eq!(
        receiver.push(b"abc"),
        Taken::Nothing,
        "dropped: the command is not ended"
    );
    assert_eq!(
        receiver.push(b"def\r\n"),
        Taken::Nothing,
        "its end is no command, and its tail before the end is not either"
    );
    assert_eq!(
        receiver.push(b"getlabel\r\n"),
        Taken::Command(b"getlabel".to_vec()),
        "ready again, with what follows"
    );
}

/// A command that goes over the limit within one read is said once, and nothing is dropped
/// after it: its end came in that read, and the rest of the read is thrown away as the
/// legacy throws it (usb.py:143-145).
#[test]
fn a_command_over_the_limit_in_one_read_is_said_once() {
    let mut receiver = Receiver::with_limit(8);
    assert_eq!(receiver.push(b"123456789\r\ngetlabel\r\n"), Taken::TooLong);
    assert_eq!(
        receiver.push(b"getlabel\r\n"),
        Taken::Command(b"getlabel".to_vec())
    );
}

/// The end of a dropped command starts over: what follows it is a read of its own, and the
/// client's form (the doubled end, `hwidevice.py:265-271`) works as it does anywhere.
#[test]
fn the_end_of_a_dropped_command_starts_over_with_what_follows() {
    let mut receiver = Receiver::with_limit(8);
    assert_eq!(receiver.push(b"123456789"), Taken::TooLong);
    assert_eq!(
        receiver.push(b"\r\ngetlabel\r\n"),
        Taken::Command(b"getlabel".to_vec())
    );
    let mut receiver = Receiver::with_limit(8);
    assert_eq!(receiver.push(b"123456789"), Taken::TooLong);
    assert_eq!(
        receiver.push(b"tail\r\n\r\ngetlabel\r\n"),
        Taken::Command(b"getlabel".to_vec())
    );
    // and what follows can itself be a command under way
    let mut receiver = Receiver::with_limit(8);
    assert_eq!(receiver.push(b"123456789"), Taken::TooLong);
    assert_eq!(receiver.push(b"\r\ngetla"), Taken::Nothing);
    assert_eq!(
        receiver.push(b"bel\r\n"),
        Taken::Command(b"getlabel".to_vec())
    );
}

/// A command of exactly the limit is a command (the end is not counted); one byte more
/// is not.
#[test]
fn a_command_of_the_limit_is_taken_and_one_byte_more_is_not() {
    let mut receiver = Receiver::with_limit(8);
    assert_eq!(
        receiver.push(b"12345678\r\n"),
        Taken::Command(b"12345678".to_vec())
    );
    assert_eq!(receiver.push(b"123456789\r\n"), Taken::TooLong);
    // the start-over drops what was under way before the limit is ever reached
    let mut receiver = Receiver::with_limit(8);
    assert_eq!(receiver.push(b"12345678"), Taken::Nothing);
    assert_eq!(
        receiver.push(b"90\r\n\r\ngetlabel\r\n"),
        Taken::Command(b"getlabel".to_vec())
    );
}

/// What follows the end of a dropped command is under the limit too.
#[test]
fn what_follows_a_dropped_command_is_under_the_limit_too() {
    let mut receiver = Receiver::with_limit(8);
    assert_eq!(receiver.push(b"123456789"), Taken::TooLong);
    assert_eq!(
        receiver.push(b"\r\n123456789\r\n"),
        Taken::TooLong,
        "the next command is over the limit as well: said, and nothing dropped after"
    );
    assert_eq!(
        receiver.push(b"getlabel\r\n"),
        Taken::Command(b"getlabel".to_vec())
    );
}

/// The legacy's receiver has no limit: a command as long as a host likes is kept whole.
#[test]
fn the_legacy_receiver_keeps_a_command_of_any_length() {
    let long: Vec<u8> = (0..100_000u32).map(|n| b'a' + (n % 26) as u8).collect();
    let mut receiver = Receiver::new();
    for read in long.chunks(READ) {
        assert_eq!(
            receiver.push(read),
            Taken::Nothing,
            "nothing is ready before the end"
        );
    }
    assert_eq!(receiver.push(b"\r\n"), Taken::Command(long));
}
