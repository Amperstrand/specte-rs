use super::*;
use alloc::vec::Vec;

/// The command ends before its end, and nothing was ready before the write that ended it.
#[test]
fn a_read_without_an_end_is_kept_and_no_command_is_ready() {
    // usb.py:119-121: "if we don't have EOL in the data" the read is written to the file
    let mut receiver = Legacy::new();
    assert_eq!(receiver.push(b"fingerprint"), None);
    assert_eq!(receiver.push(b" xxxxxxxxxx"), None);
    assert_eq!(
        receiver.push(b"\r\n").as_deref(),
        Some(b"fingerprint xxxxxxxxxx".as_slice())
    );
    assert!(
        receiver.push(b"\r\n").unwrap().is_empty(),
        "the command before is not kept"
    );
}

/// A command is ready when the read that holds its end comes, and a read of nothing is
/// not a command (usb.py:112-113, :140-149).
#[test]
fn a_command_is_ready_when_its_end_comes_and_an_empty_read_gives_nothing() {
    let mut receiver = Legacy::new();
    assert_eq!(receiver.push(b"finger"), None);
    assert_eq!(receiver.push(b"print\r"), Some(b"fingerprint".to_vec()));
    assert_eq!(receiver.push(b""), None);
}

#[test]
fn line_feed_ends_a_command() {
    // usb.py:124, third in the list; usb.py:140-142
    assert_eq!(ready(&[b"fingerprint\n"]), Some(b"fingerprint".to_vec()));
}

#[test]
fn carriage_return_ends_a_command() {
    // usb.py:124, second in the list
    assert_eq!(ready(&[b"fingerprint\r"]), Some(b"fingerprint".to_vec()));
}

/// A carriage return is looked for before a line feed (usb.py:124: `\r\n`, then `\r`, then
/// `\n`): it ends the command where it is, and the line feeds inside stay in the command.
/// With the two apart in that list a doubled line feed would start over first, and nothing
/// would be ready.
#[test]
fn a_carriage_return_ends_a_command_that_holds_line_feeds() {
    assert_eq!(
        ready(&[b"hello\n\ngetlabel\r"]),
        Some(b"hello\n\ngetlabel".to_vec())
    );
    // with a line feed alone at its end, the doubled one starts over as anywhere
    assert_eq!(ready(&[b"hello\n\ngetlabel\n"]), Some(b"getlabel".to_vec()));
}

#[test]
fn carriage_return_and_line_feed_end_one_command_together() {
    // usb.py:124, first in the list: both belong to the end, the command has neither
    assert_eq!(ready(&[b"fingerprint\r\n"]), Some(b"fingerprint".to_vec()));
    assert_eq!(
        ready(&[b"addwallet name desc\r\n"]),
        Some(b"addwallet name desc".to_vec())
    );
}

/// A command longer than a read comes in reads of 64 bytes, none with an end, and is
/// whole when its end comes (usb.py:110, :119-121).
#[test]
fn a_long_command_is_kept_whole_across_reads() {
    let long: Vec<u8> = (0..200u32).map(|n| b'a' + (n % 26) as u8).collect();
    let reads: Vec<&[u8]> = long.chunks(READ).collect();
    assert_eq!(reads.len(), 4, "200 bytes are four reads");
    let mut writes = reads;
    writes.push(b"\r\n");
    assert_eq!(
        ready(&writes),
        Some(long),
        "the command is the bytes before the end"
    );
}

/// A doubled end means the host starts over: what came before is dropped, and only what
/// follows the doubled end is the command (usb.py:125-139).
#[test]
fn a_doubled_end_starts_over() {
    // \n\n
    let mut receiver = Legacy::new();
    assert_eq!(receiver.push(b"finger"), None, "a command under way");
    assert_eq!(
        receiver.push(b"print\n\naddwa"),
        None,
        "the start-over, then an unfinished command"
    );
    assert_eq!(
        receiver.push(b"llet a b\n"),
        Some(b"addwallet a b".to_vec())
    );

    // \r\r
    let mut receiver = Legacy::new();
    assert_eq!(
        receiver.push(b"junk\r\rfingerprint\r"),
        Some(b"fingerprint".to_vec())
    );

    // \r\n\r\n: the client's own way of asking (hwidevice.py:265-271, `prepare_cmd`)
    let mut receiver = Legacy::new();
    assert_eq!(
        receiver.push(b"junk\r\n\r\nfingerprint\r\n"),
        Some(b"fingerprint".to_vec())
    );
}

/// After a start-over the command can be unfinished: it is kept for what follows
/// (usb.py:135-139).
#[test]
fn what_follows_a_doubled_end_is_kept_when_it_has_no_end_yet() {
    let mut receiver = Legacy::new();
    assert_eq!(receiver.push(b"old\r\n\r\nfinger"), None);
    assert_eq!(receiver.push(b"print\r\n"), Some(b"fingerprint".to_vec()));
}

/// Only the first command of a read is kept; the rest is thrown away (usb.py:143-145).
#[test]
fn only_the_first_command_of_a_read_is_kept() {
    assert_eq!(
        ready(&[b"fingerprint\r\nxpub m/0\r\n"]),
        Some(b"fingerprint".to_vec())
    );
    assert_eq!(ready(&[b"one\ntwo\nthree\n"]), Some(b"one".to_vec()));
}

/// A doubled end is looked for before a single one, for each kind of end in the order of
/// the legacy (usb.py:124-128): `\r\n` is looked for first, so a `\n\n` earlier in the
/// read does not start over.
#[test]
fn the_ends_are_looked_for_in_the_order_of_the_legacy() {
    // the read has \n\n and then \r\n: \r\n\r\n is not in it, \r\n is, so the command
    // is everything before the \r\n
    assert_eq!(ready(&[b"a\n\nb\r\n"]), Some(b"a\n\nb".to_vec()));
    // \r\r is found only when no \r\n is in the read
    assert_eq!(ready(&[b"a\r\rb\r\n"]), Some(b"a\r\rb".to_vec()));
    // and starts over when it is
    assert_eq!(ready(&[b"a\r\rb\r"]), Some(b"b".to_vec()));
}

/// A read of nothing is not a command (usb.py:111-113).
#[test]
fn nothing_read_gives_no_command() {
    let mut receiver = Legacy::new();
    assert_eq!(receiver.push(b""), None);
    assert_eq!(
        receiver.push(b"fingerprint\r\n").as_deref(),
        Some(b"fingerprint".as_slice())
    );
}

/// An empty command is a command: it is ready, and it is empty (usb.py:141-149).
#[test]
fn an_empty_command_is_ready_and_empty() {
    assert_eq!(ready(&[b"\r\n"]), Some(Vec::new()));
    assert_eq!(ready(&[b"\n"]), Some(Vec::new()));
    // the start-over alone leaves an empty command under way, not a ready one
    // (usb.py:135-139: the part after the doubled end has no end, so it is kept)
    let mut receiver = Legacy::new();
    assert_eq!(receiver.push(b"\r\n\r\n"), None);
    assert_eq!(receiver.push(b"\r\n"), Some(Vec::new()));
    assert_eq!(
        receiver.push(b"\r\n\r\n\r\n"),
        Some(Vec::new()),
        "in one read, the third end completes it"
    );
    assert_eq!(ready(&[b"junk\r\n\r\n\r\n"]), Some(Vec::new()));
}

/// The carriage return and the line feed of one end, read apart, are two commands for
/// the legacy: the first ends at the carriage return (usb.py:124), the second is the
/// empty command the line feed makes (usb.py:141).
#[test]
fn an_end_that_comes_in_two_reads_ends_two_commands() {
    let mut receiver = Legacy::new();
    assert_eq!(
        receiver.push(b"fingerprint\r"),
        Some(b"fingerprint".to_vec())
    );
    assert_eq!(receiver.push(b"\n"), Some(Vec::new()));
}

/// A read is what `usb.read(64)` gives: 64 bytes at most (usb.py:110). The limit is the
/// transport's to keep, so it is checked in debug builds alone.
#[test]
fn a_read_is_at_most_64_bytes() {
    let mut receiver = Legacy::new();
    assert_eq!(
        receiver.push(&[b'x'; READ]),
        None,
        "a full read without an end is kept"
    );
    assert_eq!(
        receiver.push(b"\r\n").unwrap().len(),
        READ,
        "and it is whole"
    );
    let too_long = [b'x'; READ + 1];
    let refused = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        let mut receiver = Legacy::new();
        receiver.push(&too_long)
    }));
    assert!(
        refused.is_err(),
        "a read of 65 bytes is not a read of the port"
    );
}

#[test]
fn find_and_after_last_say_where_a_part_is() {
    assert_eq!(find(b"abcabc", b"bc"), Some(1));
    assert_eq!(find(b"abc", b""), None, "nothing is nowhere");
    assert_eq!(find(b"", b"a"), None);
    assert_eq!(find(b"ab", b"abc"), None);
    assert_eq!(after_first(b"abcabc", b"bc"), Some(b"abc".as_slice()));
    // the legacy's split (usb.py:129) and arr[-1] (usb.py:134): the parts do not overlap
    assert_eq!(
        after_last(b"a\r\n\r\nb\r\n\r\nc", b"\r\n\r\n"),
        Some(b"c".as_slice())
    );
    assert_eq!(
        after_last(b"\r\r\r", b"\r\r"),
        Some(b"\r".as_slice()),
        "one doubled end, one end"
    );
    assert_eq!(
        after_last(b"\r\n\r\n\r\n", b"\r\n\r\n"),
        Some(b"\r\n".as_slice())
    );
    assert_eq!(after_last(b"a\r\r\rb", b"\r\r"), Some(b"\rb".as_slice()));
    assert_eq!(
        after_last(b"abc", b"bc"),
        Some(b"".as_slice()),
        "found, and nothing follows it"
    );
    assert_eq!(after_last(b"abc", b"x"), None, "not found");
}

#[test]
fn three_carriage_returns_start_over_and_end_an_empty_command() {
    // b"old\r\r\r".split(b"\r\r") is [b"old", b"\r"]: what follows the last doubled end is
    // one more end, which completes an empty command (usb.py:129-141)
    let mut receiver = Legacy::new();
    assert_eq!(receiver.push(b"old\r\r\r"), Some(Vec::new()));
    assert_eq!(receiver.push(b"new\r"), Some(b"new".to_vec()));
}
