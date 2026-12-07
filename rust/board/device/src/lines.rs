//! Lines of text over a byte stream: one message per line.
//!
//! The harness protocol is JSON lines. On the way in a line ends with `\n`; a `\r`
//! before it is dropped, so a terminal's CRLF reads the same. On the way out a line is
//! built in a fixed buffer: no heap, and text that does not fit is left out whole.

use core::fmt;

/// The end of a line as the board writes it: what a terminal expects.
pub const EOL: &[u8] = b"\r\n";

/// Splits a byte stream into lines, without the line end.
///
/// A line longer than the buffer is dropped whole: its bytes are skipped up to the next
/// `\n`, so the stream is in step again at the next line.
#[derive(Debug)]
pub struct LineReader<const N: usize> {
    buf: [u8; N],
    len: usize,
    overlong: bool,
    dropped: usize,
}

impl<const N: usize> LineReader<N> {
    pub const fn new() -> Self {
        Self {
            buf: [0; N],
            len: 0,
            overlong: false,
            dropped: 0,
        }
    }

    /// Feed one byte. Returns the line, without its end, when the byte ends one.
    ///
    /// Nothing is returned for a line that was too long; [`dropped`](Self::dropped)
    /// counts it.
    pub fn push(&mut self, byte: u8) -> Option<&[u8]> {
        if byte == b'\n' {
            let len = core::mem::take(&mut self.len);
            if core::mem::take(&mut self.overlong) {
                self.dropped += 1;
                return None;
            }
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

    /// Feed a chunk of bytes, calling `line` for every line it completes.
    pub fn feed(&mut self, bytes: &[u8], mut line: impl FnMut(&[u8])) {
        for &byte in bytes {
            if let Some(complete) = self.push(byte) {
                line(complete);
            }
        }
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
