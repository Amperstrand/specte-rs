//! The wire of Specter-DIY on its USB port, the device side: the framing of the legacy's
//! `USBHost` and nothing else.
//!
//! The source is `src/hosts/usb.py` of the oracle tree (the legacy at `fa39eb7`), cited below
//! by its lines. A host writes a command ended by a line end and reads `ACK`, then the answer
//! ended by a line end. What a command means is not asked here: the receiver says when a line
//! is ready ([`Receiver::push`]) and the sender writes what it is given ([`Sender`]). The
//! text of an answer is the model's, as it is on the console line.
//!
//! - Receiving (`read_to_file`, usb.py:103-149): the port is read 64 bytes at a time, and
//!   what one read holds is all the legacy judges: `\r\n`, `\r` and `\n` all end a command; a
//!   doubled end (`\r\n\r\n`, `\r\r`, `\n\n`) means the host starts over, and everything
//!   before it is dropped; of a read that carries more than one command only the first is
//!   kept. The reads are the transport's: the caller gives one read per call.
//! - Sending (`update`, usb.py:151-179, and `process_command`, :66-89): the device writes
//!   `ACK\r\n` first, then the answer: a stream in pieces of 32 bytes and then an empty line
//!   (`_send_data`), `success`, `error: User cancelled` or `error: <message>`, each as its
//!   data and then `\r\n` (`respond`).
//! - The empty command is answered with an empty line before the manager is asked (usb.py:70-73):
//!   [`take`] says which a command is.
//! - A limit on the bytes of one command is not the legacy's (usb.py:117: a file, with the room
//!   the card has): [`Receiver::new`] has none, [`Receiver::with_limit`] is a port's choice.
//!
//! The answers the simulator wrote for a list of commands are recorded in
//! `tests/wire_vectors.json` and replayed against this codec by `tests/wire.rs`.

use alloc::vec::Vec;

/// How many bytes the device reads from the port at a time (usb.py:110).
pub const READ: usize = 64;

/// How many bytes of a stream the device writes at a time (usb.py:93).
pub const PIECE: usize = 32;

/// What the device writes first, for every command it took (usb.py:15, written at :162).
pub const ACK: &[u8] = b"ACK\r\n";

/// The end of a line as the device writes it (usb.py:101).
pub const EOL: &[u8] = b"\r\n";

/// The ends of a command, in the order the legacy looks for them (usb.py:124).
const ENDS: [&[u8]; 3] = [b"\r\n", b"\r", b"\n"];

/// Where the first `needle` is in `haystack`.
fn find(haystack: &[u8], needle: &[u8]) -> Option<usize> {
    if needle.is_empty() || needle.len() > haystack.len() {
        return None;
    }
    (0..=haystack.len() - needle.len()).find(|&at| &haystack[at..at + needle.len()] == needle)
}

/// Whether `haystack` holds `part` once at least, and if so what follows it.
fn after_first<'a>(haystack: &'a [u8], part: &[u8]) -> Option<&'a [u8]> {
    find(haystack, part).map(|at| &haystack[at + part.len()..])
}

/// What follows the last `part` of `haystack`, as the legacy's `bytes.split` finds its parts
/// (usb.py:129): from the left, each after the one before it, so `\r\r\r` is one `\r\r` and a
/// `\r`. `None` when there is none.
fn after_last<'a>(haystack: &'a [u8], part: &[u8]) -> Option<&'a [u8]> {
    let mut rest = after_first(haystack, part)?;
    while let Some(next) = after_first(rest, part) {
        rest = next;
    }
    Some(rest)
}

/// What one read of the port brought, for the device (usb.py:158-162).
#[derive(Debug, PartialEq, Eq)]
pub enum Taken {
    /// The command under way is not complete: nothing is ready.
    Nothing,
    /// A command is ready: its bytes, without their end.
    Command(Vec<u8>),
    /// The command under way went over the limit of the receiver
    /// ([`Receiver::with_limit`]). It is not a command: nothing of it is kept, and the
    /// receiver drops what comes until the end of it.
    TooLong,
}

/// The receiving side: what the port brought of the command under way.
///
/// It is the legacy's file `<path>/data` (usb.py:117): empty when no command is under way.
/// [`Receiver::new`] is as the legacy: the file has no limit of its own, so the receiver has
/// none, and it keeps the whole command. That is for where the legacy's behaviour is replayed
/// (the recordings of the oracle) and for nothing that a host can reach: a host that sends
/// bytes with no end would grow it until the allocator fails. [`Receiver::with_limit`] bounds
/// the bytes of one command, which is a choice of a port and not of the legacy. Past the limit
/// the receiver says [`Taken::TooLong`] at once, keeps nothing of that command, and drops what
/// comes until its end: that end starts over, with what follows it, as the doubled end does.
#[derive(Debug)]
pub struct Receiver {
    data: Vec<u8>,
    /// The most one command may hold, in bytes; `None` is the legacy's: no limit.
    limit: Option<usize>,
    /// A command went over the limit: what comes is dropped until its end.
    dropping: bool,
}

impl Receiver {
    /// As the legacy (usb.py:117: a file, with the room the card has): no limit on the bytes
    /// of one command.
    pub const fn new() -> Receiver {
        Receiver {
            data: Vec::new(),
            limit: None,
            dropping: false,
        }
    }

    /// With a limit on the bytes of one command, its end not counted: a command over it is
    /// not taken, and the receiver says [`Taken::TooLong`] as soon as it knows, which is
    /// before the end of that command when the limit is crossed by a read that holds no end.
    pub const fn with_limit(limit: usize) -> Receiver {
        Receiver {
            data: Vec::new(),
            limit: Some(limit),
            dropping: false,
        }
    }

    /// One read of the port, at most [`READ`] bytes. [`Taken::Command`] when the read
    /// completed one: the command without its end, which is the legacy's file read back
    /// (usb.py:165); the device is ready for the next.
    ///
    /// What one read holds decides, as it does for the legacy: a `\r\n` that comes in two
    /// reads is two commands there, the second empty.
    pub fn push(&mut self, read: &[u8]) -> Taken {
        debug_assert!(
            read.len() <= READ,
            "the port is read {READ} bytes at a time (usb.py:110)"
        );
        // if we didn't get anything - return
        if read.is_empty() {
            return Taken::Nothing;
        }
        if self.dropping {
            // check if we don't have EOL in the data: the command that went over the limit
            // is not ended yet
            if !read.iter().any(|byte| matches!(byte, b'\n' | b'\r')) {
                return Taken::Nothing;
            }
            // it ends in this read: the receiver is ready again, whatever it finds in it
            self.dropping = false;
            if has_doubled_end(read) {
                // the host starts over, as anywhere (usb.py:128-134): nothing is held
                return self.of_the_legacy(read);
            }
            // the first end of this read ends the command that was too long: its own end
            // is not a command, and what follows it is a read of its own
            return match first_end(read) {
                Some(after) => self.of_the_legacy(&read[after..]),
                None => {
                    self.dropping = true;
                    Taken::Nothing
                }
            };
        }
        self.of_the_legacy(read)
    }

    /// The rule of the legacy for one read (`read_to_file`, usb.py:110-149), from what is held,
    /// with the limit of the receiver over it.
    fn of_the_legacy(&mut self, read: &[u8]) -> Taken {
        // if we didn't get anything - return
        if read.is_empty() {
            return Taken::Nothing;
        }
        // check if we don't have EOL in the data
        if !read.iter().any(|byte| matches!(byte, b'\n' | b'\r')) {
            self.data.extend_from_slice(read);
            return self.kept();
        }
        // if we do - there is a command
        let mut res = read;
        let line = 'ends: {
            for eol in ENDS {
                // check if we have two EOL at once: the host wants to start over
                // (eol * 2, usb.py:128)
                let (twice, len) = twice(eol);
                if let Some(rest) = after_last(res, &twice[..len]) {
                    // cleanup and start over; this is the part we care about: arr[-1]
                    self.data.clear();
                    res = rest;
                    // if command is not complete yet we write and return
                    if find(res, eol).is_none() {
                        self.data.extend_from_slice(res);
                        return self.kept();
                    }
                }
                if let Some(at) = find(res, eol) {
                    // only one command at a time is allowed, throw everything else away
                    break 'ends &res[..at];
                }
            }
            // the read holds `\n` or `\r`, and so does the part kept after a doubled end
            // that was not returned above: one of the three ends is in it
            unreachable!("a read with an end of a line has one of the three")
        };
        self.data.extend_from_slice(line);
        // the end of the command is in this read: over the limit, nothing is left to drop
        if self.over_the_limit() {
            return self.too_long(true);
        }
        Taken::Command(core::mem::take(&mut self.data))
    }

    /// What is held when no end came in the read: kept, or said too long.
    fn kept(&mut self) -> Taken {
        if self.over_the_limit() {
            return self.too_long(false);
        }
        Taken::Nothing
    }

    /// Whether the command under way is over the limit of the receiver.
    fn over_the_limit(&self) -> bool {
        self.limit.is_some_and(|limit| self.data.len() > limit)
    }

    /// Past the limit: nothing of the command is kept. `ended` says its end came in the read,
    /// so there is nothing left to drop.
    fn too_long(&mut self, ended: bool) -> Taken {
        self.data.clear();
        self.dropping = !ended;
        Taken::TooLong
    }
}

/// `eol * 2` (usb.py:128), in an array as long as the longest of them doubled: said with its length.
fn twice(eol: &[u8]) -> ([u8; 2 * 2], usize) {
    let mut out = [0u8; 2 * 2];
    out[..eol.len()].copy_from_slice(eol);
    out[eol.len()..2 * eol.len()].copy_from_slice(eol);
    (out, 2 * eol.len())
}

/// Whether the read holds an end of a line doubled, of any of the three kinds.
fn has_doubled_end(read: &[u8]) -> bool {
    ENDS.iter().any(|eol| {
        let (twice, len) = twice(eol);
        after_last(read, &twice[..len]).is_some()
    })
}

/// Where the first end of a line in `read` ends: the earliest by its place, a `\r\n` before
/// the `\r` alone. `None` when the read holds none.
fn first_end(read: &[u8]) -> Option<usize> {
    let mut first: Option<(usize, usize)> = None;
    for eol in ENDS {
        if let Some(at) = find(read, eol) {
            if first.is_none_or(|(start, _)| at < start) {
                first = Some((at, at + eol.len()));
            }
        }
    }
    first.map(|(_, after)| after)
}

/// Where the device writes: the legacy's `self.usb.write`, called once for each of its calls
/// in [`Sender::ack`](Sender::ack), [`respond`](Sender::respond) and
/// [`send_data`](Sender::send_data).
pub trait Port {
    fn write(&mut self, bytes: &[u8]);
}

/// The sending side.
pub struct Sender<'a> {
    port: &'a mut dyn Port,
}

impl<'a> Sender<'a> {
    pub fn new(port: &'a mut dyn Port) -> Sender<'a> {
        Sender { port }
    }

    /// The device took the command and is processing it (usb.py:162).
    pub fn ack(&mut self) {
        self.port.write(ACK);
    }

    /// The data, then the end of a line: two writes (usb.py:99-101).
    pub fn respond(&mut self, data: &[u8]) {
        self.port.write(data);
        self.port.write(EOL);
    }

    /// A stream in pieces of [`PIECE`] bytes, then an empty line (usb.py:91-97).
    pub fn send_data(&mut self, data: &[u8]) {
        for piece in data.chunks(PIECE) {
            self.port.write(piece);
        }
        self.respond(b"");
    }

    /// What the device came to for a command, in the form the device gives it (as on the
    /// console line, `{"event":"host","result":..}`): `success` (usb.py:81), `error: <message>`
    /// (usb.py:79 for the user's refusal, :170 for an error of the legacy's own types), each
    /// written by [`respond`](Self::respond); or data, a stream (usb.py:83-89).
    ///
    /// The form is told by its text, as a host tells it on the wire. Data that begins with
    /// `error: ` (a label, say) is then written as an error is, in one piece where the legacy
    /// would write it in pieces of 32: the same bytes either way.
    pub fn answer(&mut self, result: &str) {
        if result == "success" || result.starts_with("error: ") {
            self.respond(result.as_bytes());
        } else {
            self.send_data(result.as_bytes());
        }
    }
}

/// What a command the device took is, before anyone is asked (usb.py:66-77): the device reads
/// its first bytes, and when there are none it answers an empty line itself.
#[derive(Debug, PartialEq, Eq)]
pub enum Command<'a> {
    /// The empty command: answered with an empty line, and the manager is asked nothing.
    Empty,
    /// A command for the manager (`process_host_request`): its bytes, without their end.
    ForTheManager(&'a [u8]),
}

/// Says of the bytes of a command which they are (usb.py:70-73: "if empty command - return
/// \r\n back").
pub fn take(command: &[u8]) -> Command<'_> {
    if command.is_empty() {
        Command::Empty
    } else {
        Command::ForTheManager(command)
    }
}

/// A port that keeps what was written to it, write by write.
#[derive(Debug, Default)]
pub struct Written {
    /// Each write of the device, in order, as the legacy calls them.
    pub writes: Vec<Vec<u8>>,
}

impl Written {
    /// Everything written, as the host reads it.
    pub fn bytes(&self) -> Vec<u8> {
        self.writes.concat()
    }
}

impl Port for Written {
    fn write(&mut self, bytes: &[u8]) {
        self.writes.push(bytes.to_vec());
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use alloc::format;
    use alloc::vec;
    use alloc::vec::Vec;

    fn ready(writes: &[&[u8]]) -> Option<Vec<u8>> {
        let mut receiver = Legacy::new();
        let mut line = None;
        for write in writes {
            assert!(
                line.is_none(),
                "a line was ready before the last write: {line:?}"
            );
            line = receiver.push(write);
        }
        line
    }

    /// The legacy's receiver, with no limit, read as the tests of its rule always have: a
    /// command, or nothing. (The limit is [`Receiver::with_limit`], tested apart.)
    struct Legacy(Receiver);

    impl Legacy {
        fn new() -> Legacy {
            Legacy(Receiver::new())
        }

        fn push(&mut self, read: &[u8]) -> Option<Vec<u8>> {
            match self.0.push(read) {
                Taken::Nothing => None,
                Taken::Command(command) => Some(command),
                Taken::TooLong => panic!("the legacy's receiver has no limit"),
            }
        }
    }

    fn sent(answer: impl Fn(&mut Sender)) -> Written {
        let mut written = Written::default();
        answer(&mut Sender::new(&mut written));
        written
    }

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
}
