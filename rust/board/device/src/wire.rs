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

impl Default for Receiver {
    fn default() -> Self {
        Self::new()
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
mod tests;
