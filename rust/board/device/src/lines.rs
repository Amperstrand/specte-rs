//! Lines of text over a byte stream: one message per line.
//!
//! The harness protocol is JSON lines. On the way in a line ends with `\n`; a `\r`
//! before it is dropped, so a terminal's CRLF reads the same. On the way out a line is
//! built in a fixed buffer: no heap, and text that does not fit is left out whole.
//!
//! What a line said is not the reader's to keep: a PIN and the words of a mnemonic come
//! over it as any command does, so the bytes of a line are wiped once it was given out.

use core::fmt;

/// The end of a line as the board writes it: what a terminal expects.
pub const EOL: &[u8] = b"\r\n";

/// Splits a byte stream into lines, without the line end.
///
/// A line longer than the buffer is dropped whole: its bytes are skipped up to the next
/// `\n`, so the stream is in step again at the next line.
///
/// The bytes of a line are wiped once the line was given out: by [`feed`](Self::feed) as
/// soon as it was taken, by [`push`](Self::push) when the next byte comes. What is being
/// received stays until then, or until [`wipe`](Self::wipe).
pub struct LineReader<const N: usize> {
    buf: [u8; N],
    len: usize,
    /// How much of the buffer the line given out last fills: wiped when the next byte comes.
    spent: usize,
    overlong: bool,
    dropped: usize,
}

impl<const N: usize> LineReader<N> {
    pub const fn new() -> Self {
        Self {
            buf: [0; N],
            len: 0,
            spent: 0,
            overlong: false,
            dropped: 0,
        }
    }

    /// Feed one byte. Returns the line, without its end, when the byte ends one.
    ///
    /// Nothing is returned for a line that was too long; [`dropped`](Self::dropped)
    /// counts it. The line returned stays readable until the next byte is fed.
    pub fn push(&mut self, byte: u8) -> Option<&[u8]> {
        self.wipe_spent();
        if byte == b'\n' {
            let len = core::mem::take(&mut self.len);
            if core::mem::take(&mut self.overlong) {
                self.dropped += 1;
                self.buf.fill(0);
                return None;
            }
            self.spent = len;
            return Some(&self.buf[..len]);
        }
        if byte == b'\r' {
            return None;
        }
        if self.len == N {
            self.overlong = true;
            return None;
        }
        self.buf[self.len] = byte;
        self.len += 1;
        None
    }

    /// Feed a chunk of bytes, calling `line` for every line it completes. The bytes of a line
    /// are wiped as soon as `line` returned.
    pub fn feed(&mut self, bytes: &[u8], mut line: impl FnMut(&[u8])) {
        for &byte in bytes {
            if let Some(complete) = self.push(byte) {
                let len = complete.len();
                line(complete);
                self.spent = len;
                self.wipe_spent();
            }
        }
    }

    /// Forgets everything received: the bytes of the last line and of the one under way.
    /// What still comes of the line under way is dropped, up to its end.
    pub fn wipe(&mut self) {
        self.spent = self.len.max(self.spent);
        self.wipe_spent();
        self.overlong |= self.len > 0;
        self.len = 0;
    }

    fn wipe_spent(&mut self) {
        self.buf[..self.spent].fill(0);
        self.spent = 0;
    }

    /// How many lines were dropped so far for being too long.
    pub fn dropped(&self) -> usize {
        self.dropped
    }

    /// The bytes of the line being received.
    pub fn partial(&self) -> &[u8] {
        &self.buf[..self.len]
    }
}

/// Says how full the reader is, never what it holds.
impl<const N: usize> fmt::Debug for LineReader<N> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("LineReader")
            .field("received", &self.len)
            .field("buffer", &N)
            .field("overlong", &self.overlong)
            .field("dropped", &self.dropped)
            .finish()
    }
}

/// A line under construction in a fixed buffer.
///
/// Text that does not fit is left out whole, piece by piece, so the buffer always holds
/// whole characters and [`as_str`](Self::as_str) is always valid.
#[derive(Debug)]
pub struct LineBuf<const N: usize> {
    buf: [u8; N],
    len: usize,
    truncated: bool,
}

impl<const N: usize> LineBuf<N> {
    pub const fn new() -> Self {
        Self {
            buf: [0; N],
            len: 0,
            truncated: false,
        }
    }

    pub fn clear(&mut self) {
        self.len = 0;
        self.truncated = false;
    }

    pub fn as_bytes(&self) -> &[u8] {
        &self.buf[..self.len]
    }

    pub fn as_str(&self) -> &str {
        core::str::from_utf8(self.as_bytes()).unwrap_or_default()
    }

    /// True when text was left out because it did not fit.
    pub fn is_truncated(&self) -> bool {
        self.truncated
    }

    pub fn len(&self) -> usize {
        self.len
    }

    pub fn is_empty(&self) -> bool {
        self.len == 0
    }

    fn put(&mut self, text: &str) {
        let bytes = text.as_bytes();
        if self.len + bytes.len() > N {
            self.truncated = true;
            return;
        }
        self.buf[self.len..self.len + bytes.len()].copy_from_slice(bytes);
        self.len += bytes.len();
    }
}

impl<const N: usize> fmt::Write for LineBuf<N> {
    fn write_str(&mut self, s: &str) -> fmt::Result {
        self.put(s);
        Ok(())
    }
}

impl<const N: usize> Default for LineReader<N> {
    fn default() -> Self {
        Self::new()
    }
}

impl<const N: usize> Default for LineBuf<N> {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use std::string::{String, ToString};
    use std::vec::Vec;

    use super::*;

    fn strs(items: &[&str]) -> Vec<String> {
        items.iter().map(|s| s.to_string()).collect()
    }

    fn collect<const N: usize>(bytes: &[u8]) -> (Vec<String>, usize) {
        let mut reader = LineReader::<N>::new();
        let mut lines = Vec::new();
        reader.feed(bytes, |line| {
            lines.push(String::from_utf8_lossy(line).into_owned())
        });
        (lines, reader.dropped())
    }

    #[test]
    fn newline_ends_a_line() {
        assert_eq!(collect::<32>(b"one\ntwo\n"), (strs(&["one", "two"]), 0));
    }

    #[test]
    fn crlf_reads_the_same_as_lf() {
        assert_eq!(collect::<32>(b"one\r\ntwo\r\n"), (strs(&["one", "two"]), 0));
        assert_eq!(collect::<32>(b"a\r\n\r\nb\n"), (strs(&["a", "", "b"]), 0));
    }

    #[test]
    fn a_line_arriving_byte_by_byte_is_one_line() {
        let mut reader = LineReader::<32>::new();
        let mut got = Vec::new();
        for &byte in b"{\"cmd\":\"screen\"}\n" {
            if let Some(line) = reader.push(byte) {
                got.push(String::from_utf8_lossy(line).into_owned());
            }
        }
        assert_eq!(got, strs(&["{\"cmd\":\"screen\"}"]));
        assert_eq!(reader.partial(), b"");
    }

    #[test]
    fn a_line_without_its_end_is_kept_until_it_comes() {
        let (lines, _) = collect::<32>(b"not finished");
        assert!(lines.is_empty());
        let mut reader = LineReader::<32>::new();
        reader.feed(b"not finished", |_| {});
        assert_eq!(reader.partial(), b"not finished");
        let mut got = Vec::new();
        reader.feed(b" yet\n", |line| {
            got.push(String::from_utf8_lossy(line).into_owned())
        });
        assert_eq!(got, strs(&["not finished yet"]));
    }

    #[test]
    fn a_line_too_long_is_dropped_whole_and_counted() {
        let (lines, dropped) = collect::<8>(b"short\n0123456789abcdef\nok\n");
        assert_eq!(lines, strs(&["short", "ok"]));
        assert_eq!(dropped, 1);
    }

    #[test]
    fn a_dropped_line_lets_the_next_one_through_intact() {
        let (lines, _) = collect::<8>(b"0123456789ABCDEF{\"cmd\":\"quit\"}\nquit\n");
        assert_eq!(lines, strs(&["quit"]));
    }

    #[test]
    fn a_line_exactly_the_size_of_the_buffer_fits() {
        let (lines, dropped) = collect::<8>(b"12345678\n123456789\n");
        assert_eq!(lines, strs(&["12345678"]));
        assert_eq!(dropped, 1);
    }

    #[test]
    fn an_empty_line_is_an_empty_line() {
        assert_eq!(collect::<8>(b"\n\n"), (strs(&["", ""]), 0));
    }

    #[test]
    fn a_bare_cr_is_dropped() {
        assert_eq!(collect::<8>(b"a\rb\n"), (strs(&["ab"]), 0));
    }

    #[test]
    fn the_bytes_of_a_line_do_not_stay_in_the_reader() {
        // fed in chunks: wiped as soon as the line was taken
        let mut reader = LineReader::<32>::new();
        reader.feed(b"{\"cmd\":\"pin\",\"value\":\"1234\"}\n", |_| {});
        assert!(reader.buf.iter().all(|&b| b == 0), "{:?}", reader.buf);
        // fed byte by byte: readable until the next byte comes, wiped with it
        let mut reader = LineReader::<32>::new();
        let take = |reader: &mut LineReader<32>, bytes: &[u8]| {
            let mut got = Vec::new();
            for &byte in bytes {
                if let Some(line) = reader.push(byte) {
                    got.push(String::from_utf8_lossy(line).into_owned());
                }
            }
            got
        };
        assert_eq!(take(&mut reader, b"secret\n"), strs(&["secret"]));
        assert_eq!(
            reader.buf[..6],
            *b"secret",
            "readable until the next byte comes"
        );
        assert_eq!(take(&mut reader, b"next\n"), strs(&["next"]));
        assert_eq!(
            reader.buf[..6],
            *b"next\0\0",
            "what the line before filled and this one does not is wiped"
        );
        reader.push(b'x');
        assert_eq!(
            reader.buf[..5],
            [b'x', 0, 0, 0, 0],
            "the next byte wipes it"
        );
        // a line dropped for being too long goes the same way
        let mut reader = LineReader::<8>::new();
        let mut got = Vec::new();
        for &byte in b"0123456789abcdef\n" {
            if let Some(line) = reader.push(byte) {
                got.push(String::from_utf8_lossy(line).into_owned());
            }
        }
        assert!(got.is_empty());
        assert_eq!(reader.dropped(), 1);
        assert!(reader.buf.iter().all(|&b| b == 0), "{:?}", reader.buf);
    }

    #[test]
    fn wipe_forgets_the_line_under_way_too() {
        let mut reader = LineReader::<32>::new();
        reader.feed(b"a pin half typed", |_| {});
        assert_eq!(reader.partial(), b"a pin half typed");
        reader.wipe();
        assert_eq!(reader.partial(), b"");
        assert!(reader.buf.iter().all(|&b| b == 0));
        // the rest of that line is dropped with it, and the reader goes on
        let mut got = Vec::new();
        reader.feed(b" typed\nok\n", |line| {
            got.push(String::from_utf8_lossy(line).into_owned())
        });
        assert_eq!(got, strs(&["ok"]));
        assert_eq!(reader.dropped(), 1);
    }

    #[test]
    fn the_debug_of_a_reader_does_not_show_what_it_received() {
        let mut reader = LineReader::<32>::new();
        reader.feed(b"secret-under-way", |_| {});
        let said = std::format!("{reader:?}");
        assert!(!said.contains("secret"), "{said}");
        assert!(said.contains("received: 16"), "{said}");
    }

    #[test]
    fn a_line_buffer_formats_and_fits() {
        use core::fmt::Write;
        let rest = String::from("defg");
        let mut line = LineBuf::<8>::new();
        write!(line, "abc{}", rest).unwrap();
        assert_eq!(line.as_str(), "abcdefg");
        assert_eq!(line.len(), 7);
        assert!(!line.is_empty());
        assert!(!line.is_truncated());
    }

    #[test]
    fn a_line_buffer_leaves_out_what_does_not_fit_whole_pieces() {
        use core::fmt::Write;
        // The argument is computed, so it is a piece of its own and not merged into the text.
        let rest = String::from("defghij");
        let mut line = LineBuf::<8>::new();
        write!(line, "abc{}", rest).unwrap();
        assert_eq!(line.as_str(), "abc");
        assert!(line.is_truncated());
        assert_eq!(line.as_bytes(), b"abc");
    }

    #[test]
    fn a_line_buffer_never_cuts_inside_a_character() {
        use core::fmt::Write;
        let dots = String::from("•••••");
        let mut line = LineBuf::<8>::new();
        write!(line, "ab{}", dots).unwrap();
        assert_eq!(line.as_str(), "ab");
        assert!(line.is_truncated());
        let mut line = LineBuf::<8>::new();
        write!(line, "{}", String::from("••")).unwrap();
        assert_eq!(line.as_str(), "••");
        assert!(!line.is_truncated());
    }

    #[test]
    fn a_cleared_line_buffer_starts_over() {
        use core::fmt::Write;
        let mut line = LineBuf::<8>::new();
        write!(line, "too long to fit").unwrap();
        assert!(line.is_truncated());
        line.clear();
        assert!(line.is_empty());
        write!(line, "fits").unwrap();
        assert_eq!(line.as_str(), "fits");
        assert!(!line.is_truncated());
    }
}
