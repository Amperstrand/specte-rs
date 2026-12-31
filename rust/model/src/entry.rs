//! A text being typed, with a cursor in it: what a keyboard writes into, and what a text
//! entry shows. One implementation for every frontend that types (the SeedSigner frontend's
//! passphrase and derivation-path keyboards; the `input` and `mnemonic_recover` keyboards of
//! the Specter-DIY spec when the compiler forwards their keys).
//!
//! The text is wiped when the entry is let go of, whatever was typed into it: the entry does
//! not know whether it holds a passphrase or a label, so it holds every text as if it were
//! the secret one. [`TextEntry::masked`] is what a screen, an event or a log may show of it.

use alloc::string::{String, ToString};
use alloc::vec::Vec;
use zeroize::Zeroizing;

/// The longest text an entry takes when none is given: BIP-39 reads a passphrase of any
/// length, and a device has a panel, not a file, to show it on. A keyboard that types a
/// mnemonic word takes a shorter one.
pub const DEFAULT_MAX: usize = 100;

#[derive(Clone)]
pub struct TextEntry {
    text: Zeroizing<String>,
    cursor: usize,
    max: usize,
}

impl TextEntry {
    /// An empty entry that takes `max` characters at most.
    pub fn with_max(max: usize) -> TextEntry {
        TextEntry {
            text: Zeroizing::new(String::new()),
            cursor: 0,
            max,
        }
    }

    /// An empty entry that takes [`DEFAULT_MAX`] characters at most.
    pub fn new() -> TextEntry {
        TextEntry::with_max(DEFAULT_MAX)
    }

    /// An entry that starts with `initial`, the cursor at its end. The text is copied into
    /// the entry, and `initial` is the caller's to let go of.
    pub fn from_text(initial: &str, max: usize) -> TextEntry {
        let mut e = TextEntry::with_max(max);
        for c in initial.chars() {
            e.insert(c);
        }
        e
    }

    /// Takes everything out and puts the cursor at the start.
    pub fn clear(&mut self) {
        self.text.clear();
        self.cursor = 0;
    }

    /// Puts `c` at the cursor and moves the cursor after it. `false`, and nothing written,
    /// where the entry is full or `c` is not one character of text (a control character).
    pub fn insert(&mut self, c: char) -> bool {
        if self.text.chars().count() >= self.max || c.is_control() {
            return false;
        }
        let at = self.byte_of(self.cursor);
        self.text.insert(at, c);
        self.cursor += 1;
        true
    }

    /// Takes the character before the cursor away and moves the cursor back onto it. `false`
    /// at the start.
    pub fn backspace(&mut self) -> bool {
        if self.cursor == 0 {
            return false;
        }
        self.cursor -= 1;
        let at = self.byte_of(self.cursor);
        self.text.remove(at);
        true
    }

    /// Takes the character at the cursor away. `false` at the end.
    pub fn delete(&mut self) -> bool {
        let at = self.byte_of(self.cursor);
        if at >= self.text.len() {
            return false;
        }
        self.text.remove(at);
        true
    }

    /// Moves the cursor one character left. `false` at the start.
    pub fn left(&mut self) -> bool {
        if self.cursor == 0 {
            return false;
        }
        self.cursor -= 1;
        true
    }

    /// Moves the cursor one character right. `false` at the end.
    pub fn right(&mut self) -> bool {
        if self.cursor >= self.text.chars().count() {
            return false;
        }
        self.cursor += 1;
        true
    }

    /// Moves the cursor to the end.
    pub fn end(&mut self) {
        self.cursor = self.text.chars().count();
    }

    /// How many characters are typed.
    pub fn len(&self) -> usize {
        self.text.chars().count()
    }

    pub fn is_empty(&self) -> bool {
        self.text.is_empty()
    }

    /// Where the cursor is, in characters from the start.
    pub fn cursor(&self) -> usize {
        self.cursor
    }

    /// The text typed, for the one that reads it to use it (the wallet, a derivation path).
    pub fn text(&self) -> &str {
        &self.text
    }

    /// The text as it is to be shown when nothing of it may be seen: `mask` once per
    /// character typed.
    pub fn masked(&self, mask: char) -> String {
        self.text.chars().map(|_| mask).collect()
    }

    /// The text cut around the cursor to fit `shown` characters: what a narrow entry shows
    /// when the text is longer than it. The cursor stays in what is shown.
    pub fn window(&self, shown: usize) -> (usize, String) {
        let chars: Vec<char> = self.text.chars().collect();
        if chars.len() <= shown {
            return (self.cursor, self.text.to_string());
        }
        // the cursor in the middle where it can, the end of the text at the end otherwise
        let mut start = self.cursor.saturating_sub(shown / 2);
        start = start.min(chars.len() - shown);
        (self.cursor - start, chars[start..start + shown].iter().collect())
    }

    fn byte_of(&self, char_at: usize) -> usize {
        self.text.char_indices().nth(char_at).map_or(self.text.len(), |(b, _)| b)
    }
}

impl Drop for TextEntry {
    fn drop(&mut self) {
        // Zeroizing<String> wipes its text on drop; the cursor is no secret
        self.cursor = 0;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn typing_puts_each_character_after_the_last() {
        let mut e = TextEntry::new();
        assert!(e.insert('a'));
        assert!(e.insert('b'));
        assert!(e.insert('c'));
        assert_eq!(e.text(), "abc");
        assert_eq!(e.cursor(), 3);
        assert_eq!(e.len(), 3);
        assert!(!e.is_empty());
    }

    #[test]
    fn backspace_takes_the_character_before_the_cursor() {
        let mut e = TextEntry::from_text("abc", 10);
        assert!(e.backspace());
        assert_eq!(e.text(), "ab");
        assert!(!e.right());
        e.left();
        e.left();
        e.left();
        assert!(!e.left(), "at the start");
        assert!(!e.backspace());
    }

    #[test]
    fn the_cursor_moves_and_inserts_where_it_is() {
        let mut e = TextEntry::from_text("ac", 10);
        e.left();
        e.left();
        e.right();
        assert_eq!(e.cursor(), 1);
        assert!(e.insert('b'));
        assert_eq!(e.text(), "abc");
        assert_eq!(e.cursor(), 2);
        assert!(e.delete());
        assert_eq!(e.text(), "ab");
        assert!(!e.delete());
        e.end();
        assert_eq!(e.cursor(), 2);
    }

    #[test]
    fn an_entry_takes_no_more_than_its_maximum() {
        let mut e = TextEntry::with_max(2);
        assert!(e.insert('x'));
        assert!(e.insert('y'));
        assert!(!e.insert('z'));
        assert_eq!(e.text(), "xy");
    }

    #[test]
    fn a_control_character_is_not_text() {
        let mut e = TextEntry::new();
        assert!(!e.insert('\n'));
        assert!(!e.insert('\u{1}'));
        assert!(e.insert(' '));
        assert!(e.insert('!'));
        assert_eq!(e.text(), " !");
    }

    #[test]
    fn what_is_shown_of_it_is_masks() {
        let mut e = TextEntry::from_text("hunter2", 10);
        assert_eq!(e.masked('*'), "*******");
        assert_eq!(e.masked('●').chars().count(), 7);
        e.clear();
        assert!(e.is_empty());
        assert_eq!(e.masked('*'), "");
        assert_eq!(e.cursor(), 0);
    }

    #[test]
    fn a_long_text_is_shown_in_a_window_around_the_cursor() {
        let mut e = TextEntry::from_text("abcdefghij", 20);
        e.left();
        e.left();
        let (cursor, shown) = e.window(4);
        assert_eq!(shown, "ghij");
        assert_eq!(cursor, 2);
        e.left();
        e.left();
        e.left();
        e.left();
        e.left();
        let (cursor, shown) = e.window(4);
        assert_eq!(shown.chars().count(), 4);
        assert!(cursor < 4);
        let (c, s) = e.window(50);
        assert_eq!(s, "abcdefghij");
        assert_eq!(c, e.cursor());
    }

    #[test]
    fn the_text_survives_more_than_ascii() {
        let mut e = TextEntry::with_max(5);
        assert!(e.insert('é'));
        assert!(e.insert('€'));
        assert_eq!(e.len(), 2);
        assert!(e.backspace());
        assert_eq!(e.text(), "é");
    }
}
