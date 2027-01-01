//! The navigation of the Krux screens, as the upstream's own: the window of a menu over its
//! items (`ListView`, `Menu._process_page`, src/krux/pages/__init__.py:606-740), the keypad
//! and its cursor (`Keypad`, `KeypadLayout`, src/krux/pages/keypads.py), and the word search
//! of the mnemonic entry (`MnemonicEditor.autocomplete`, `possible_letters`,
//! src/krux/pages/mnemonic_editor.py:26-95) over the one BIP-39 list of the tree
//! (`specte_model::wordlist`).
//!
//! The device's buttons are the upstream's three: `Press` is its ENTER (the Amigo's button
//! A), `Key1` its PAGE (button B), `Key2` its PAGE_PREV (button C); held for a second,
//! `PressLong` is what the upstream maps a long press of ENTER to (its `SWIPE_LEFT`, which
//! the keypad takes as "next keyset"), `Key1Long` its `FAST_FORWARD` and `Key2Long` its
//! `FAST_BACKWARD` (input.py:24-29, 292-300). The touch is a tap the device hands over as
//! the thing it landed on ([`crate::ui::Tap`]).

use alloc::string::{String, ToString};
use alloc::vec::Vec;

use specte_model::input::Key;
use specte_model::wordlist;

use crate::theme as t;

/// The letters of the keypad of a mnemonic word (`LETTERS`, pages/__init__.py:43).
pub const LETTERS: &str = "abcdefghijklmnopqrstuvwxyz";
/// The upper-case keyset of the passphrase (`UPPERCASE_LETTERS`).
pub const UPPERCASE: &str = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
/// `NUM_SPECIAL_1`, `NUM_SPECIAL_2`: the two keysets of digits and signs of the passphrase.
pub const NUM_SPECIAL_1: &str = "1234567890 !#$%()&*'";
pub const NUM_SPECIAL_2: &str = "<>.,\"[]:;/{}^~|-+=_\\?@`";
/// `DIGITS`.
pub const DIGITS: &str = "1234567890";

/// The keysets the passphrase is typed with (`PassphraseEditor._load_passphrase`,
/// src/krux/pages/wallet_settings.py:131), in their order.
pub const PASSPHRASE_KEYSETS: [&str; 4] = [LETTERS, UPPERCASE, NUM_SPECIAL_1, NUM_SPECIAL_2];

/// `FIXED_KEYS` (keypads.py:18): Del, Esc and Go at the end of every keypad.
pub const FIXED_KEYS: usize = 3;

/// The labels of the three fixed keys, in their order.
pub const DEL_LABEL: &str = "<";
pub const ESC_LABEL: &str = "Esc";
pub const GO_LABEL: &str = "Go";

/// What a menu does with a press: the item chosen, by its index in the whole list, or
/// nothing.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Done {
    /// ENTER on the item at this index of the whole list.
    Choose(usize),
}

/// A fixed-size, sliding window over a longer list (`ListView`, pages/__init__.py:606-657).
/// The list's length is given at every call, as menus build their lists where they are shown.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ListView {
    /// how many items the window shows
    pub max: usize,
    /// the first item of the whole list the window shows
    pub offset: usize,
}

impl ListView {
    pub fn new(max: usize) -> ListView {
        ListView { max: max.max(1), offset: 0 }
    }

    /// How many items the window shows (`__len__`).
    pub fn len(&self, total: usize) -> usize {
        self.max.min(total.saturating_sub(self.offset))
    }

    /// The whole list's index of the item at `at` of the window (`index`).
    pub fn index(&self, at: usize) -> usize {
        self.offset + at
    }

    /// Slides the window one page forward, wrapping around (`move_forward`).
    pub fn forward(&mut self, total: usize) {
        self.offset += self.max;
        if self.offset >= total {
            self.offset = 0;
        }
    }

    /// Slides the window one page backward, wrapping around (`move_backward`).
    pub fn backward(&mut self, total: usize) {
        if total == 0 {
            self.offset = 0;
            return;
        }
        let pages = (total + self.max - 1) / self.max;
        let last = (pages - 1) * self.max;
        self.offset = if self.offset >= self.max { self.offset - self.max } else { last };
    }
}

/// The cursor of a menu: the item selected in the window, and the window (`Menu.run_loop`,
/// `Menu._process_page`, `Menu._process_page_prev`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct MenuNav {
    pub selected: usize,
    pub view: ListView,
}

impl MenuNav {
    pub fn new(max: usize) -> MenuNav {
        MenuNav { selected: 0, view: ListView::new(max) }
    }

    /// How many lines of a menu the Amigo shows under its status bar (`max_menu_lines`,
    /// display.py:549-559): the height less the bar, over two lines per item; one less where
    /// any item of the menu wraps to two lines.
    pub fn max_lines(item_lines: usize, any_wraps: bool) -> usize {
        let one_line_fit = ((t::HEIGHT - t::STATUS_BAR_HEIGHT) / (2 * t::FONT_HEIGHT)) as usize;
        let total_lines = item_lines + usize::from(any_wraps);
        if total_lines > item_lines {
            one_line_fit - 1
        } else {
            one_line_fit
        }
    }

    /// The same for a menu drawn under a box of its own (`menu_offset` given: `_draw_menu`
    /// under an info box), where the status bar is off.
    pub fn max_lines_below(offset: i64, item_lines: usize, any_wraps: bool) -> usize {
        let one_line_fit = ((t::HEIGHT - offset) / (2 * t::FONT_HEIGHT)).max(1) as usize;
        let total_lines = item_lines + usize::from(any_wraps);
        if total_lines > item_lines {
            one_line_fit.saturating_sub(1).max(1)
        } else {
            one_line_fit
        }
    }

    /// A press of a button on the menu, of `total` items: ENTER chooses the selected item;
    /// PAGE and its long press go to the next item, wrapping to the first item of the next
    /// page; PAGE_PREV and its long press to the previous one, from the first item of a page
    /// to the last of the page before. ENTER on a long press is no choice.
    pub fn key(&mut self, key: Key, total: usize) -> Option<Done> {
        let len = self.view.len(total);
        if len == 0 {
            return None;
        }
        match key {
            Key::Press => Some(Done::Choose(self.view.index(self.selected))),
            // a swipe to the left (`Menu._process_swipe_up`, without a function): the first
            // item of the page after
            Key::PressLong => {
                self.selected = 0;
                self.view.forward(total);
                None
            }
            Key::Key1 | Key::Key1Long => {
                self.selected = self.page(self.selected, total);
                None
            }
            Key::Key2 | Key::Key2Long => {
                self.selected = self.page_prev(self.selected, total);
                None
            }
            _ => None,
        }
    }

    /// `_process_page`: the next item, wrapping around the window; from the last item to the
    /// first of the next page.
    pub fn page(&mut self, at: usize, total: usize) -> usize {
        let len = self.view.len(total);
        let next = (at + 1) % len;
        if next == 0 {
            self.view.forward(total);
        }
        next
    }

    /// `_process_page_prev`: the item before; from the first item of a page to the last item
    /// of the page before.
    pub fn page_prev(&mut self, at: usize, total: usize) -> usize {
        let len = self.view.len(total);
        if len == 0 {
            return 0;
        }
        let mut next = (at + len - 1) % len;
        if next == len - 1 {
            self.view.backward(total);
            next = self.view.len(total) - 1;
        }
        next
    }
}

/// The geometry of a keypad (`KeypadLayout`, keypads.py:31-56): a grid as wide as the square
/// root of the count of its keys, the fixed keys at the end.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct KeypadLayout {
    pub width: usize,
    pub height: usize,
    /// `width * height`: the indices a key can have
    pub max_index: usize,
    pub key_h_spacing: i64,
    pub key_v_spacing: i64,
    /// the top of each row of keys, and the bottom of the last (`y_keypad_map`)
    pub y_keypad_map: Vec<i64>,
    /// the left of each column, and the right of the last (`x_keypad_map`)
    pub x_keypad_map: Vec<i64>,
}

impl KeypadLayout {
    pub fn new(max_keys_count: usize) -> KeypadLayout {
        // `math.floor(math.sqrt(max_keys_count))`, in whole numbers
        let mut width = 1;
        while (width + 1) * (width + 1) <= max_keys_count {
            width += 1;
        }
        let height = (max_keys_count + width - 1) / width;
        let max_index = width * height;
        let key_h_spacing = (t::WIDTH - t::DEFAULT_PADDING) / width as i64;
        let key_v_spacing =
            (t::HEIGHT - t::DEFAULT_PADDING - (t::DEFAULT_PADDING + t::FONT_HEIGHT * 3)) / height as i64;
        let y_keypad_map =
            (0..=height).map(|y| y as i64 * key_v_spacing + (t::DEFAULT_PADDING + t::FONT_HEIGHT * 3)).collect();
        let mut x_keypad_map = alloc::vec![0];
        for x in 1..width {
            x_keypad_map.push(x as i64 * key_h_spacing + t::MINIMAL_PADDING);
        }
        x_keypad_map.push(t::WIDTH);
        KeypadLayout { width, height, max_index, key_h_spacing, key_v_spacing, y_keypad_map, x_keypad_map }
    }

    /// The column and the row of the key at `index`, as the grid lays the keys out.
    pub fn place(&self, index: usize) -> (usize, usize) {
        (index % self.width, index / self.width)
    }
}

/// The cursor of a keypad and the keyset it shows (`Keypad`, keypads.py:58-310).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Keypad {
    /// the keysets, whole
    pub keysets: &'static [&'static str],
    pub keyset_index: usize,
    pub layout: KeypadLayout,
    pub cur_key_index: usize,
    /// the cursor moved forward last (`moving_forward`)
    pub moving_forward: bool,
    /// the keys the buffer lets be typed (`possible_keys`), None where every key is possible
    pub possible: Option<Vec<char>>,
}

impl Keypad {
    /// A keypad over `keysets` whose next keys `possible` allows (None: every key).
    pub fn new(keysets: &'static [&'static str], possible: Option<Vec<char>>) -> Keypad {
        let max_keys_count =
            keysets.iter().map(|k| k.len()).max().unwrap_or(0) + FIXED_KEYS + usize::from(keysets.len() > 1);
        Keypad {
            keysets,
            keyset_index: 0,
            layout: KeypadLayout::new(max_keys_count),
            cur_key_index: 0,
            moving_forward: true,
            possible,
        }
    }

    /// The keys shown (`keys`).
    pub fn keys(&self) -> &'static str {
        self.keysets[self.keyset_index]
    }

    pub fn has_more_key(&self) -> bool {
        self.keysets.len() > 1
    }

    fn count_more_key(&self) -> usize {
        usize::from(self.has_more_key())
    }

    /// The dummy keys that keep the fixed keys at the bottom right (`empty_keys`).
    pub fn empty_keys(&self) -> usize {
        self.layout.max_index - self.total_keys()
    }

    pub fn total_keys(&self) -> usize {
        self.keys().len() + FIXED_KEYS + self.count_more_key()
    }

    /// The index of the "More" key, where the keypad has one.
    pub fn more_index(&self) -> Option<usize> {
        self.has_more_key().then(|| self.del_index() - 1)
    }

    pub fn del_index(&self) -> usize {
        self.keys().len() + self.empty_keys() + self.count_more_key()
    }

    pub fn esc_index(&self) -> usize {
        self.del_index() + 1
    }

    pub fn go_index(&self) -> usize {
        self.esc_index() + 1
    }

    /// Starts over when the keyset changes (`reset`).
    pub fn reset(&mut self, possible: Option<Vec<char>>) {
        self.cur_key_index = 0;
        self.possible = possible;
        self.moving_forward = true;
    }

    /// The letters the buffer may take next (`compute_possible_keys`).
    pub fn compute_possible(&mut self, possible: Option<Vec<char>>) {
        self.possible = possible;
    }

    /// Whether the key at `index` is a letter key that is possible (`draw_keys` fades the
    /// others; `None` for a fixed key).
    pub fn key_possible(&self, index: usize) -> Option<bool> {
        if index < self.keys().len() {
            let key = self.keys()[index..].chars().next();
            Some(match (&self.possible, key) {
                (_, None) => false,
                (None, _) => true,
                (Some(possible), Some(c)) => possible.contains(&c),
            })
        } else {
            None
        }
    }

    /// What the key at `index` shows (`draw_keys`): a letter, a fixed key, or the first
    /// three letters of the next keyset on the "More" key; None for a dummy key.
    pub fn label(&self, index: usize) -> Option<String> {
        let len = self.keys().len();
        if index < len {
            return Some(self.keys()[index..].chars().next().map(String::from).unwrap_or_default());
        }
        if index == self.del_index() {
            return Some(DEL_LABEL.to_string());
        }
        if index == self.esc_index() {
            return Some(ESC_LABEL.to_string());
        }
        if index == self.go_index() {
            return Some(GO_LABEL.to_string());
        }
        if self.more_index() == Some(index) {
            let next = self.keysets[(self.keyset_index + 1) % self.keysets.len()];
            return Some(next.chars().take(3).collect());
        }
        None
    }

    /// Moves the cursor to the next possible key in the direction it moves (`get_valid_index`):
    /// over the letters the buffer does not take.
    pub fn get_valid_index(&mut self) {
        while self.cur_key_index < self.keys().len() && self.key_possible(self.cur_key_index) == Some(false) {
            if self.moving_forward {
                self.cur_key_index = (self.cur_key_index + 1) % self.layout.max_index;
                // jump over the dummy keys
                if self.cur_key_index >= self.keys().len() && self.cur_key_index < self.keys().len() + self.empty_keys() {
                    self.cur_key_index += self.empty_keys();
                }
            } else if self.cur_key_index > 0 {
                self.cur_key_index -= 1;
            } else {
                self.cur_key_index = self.layout.max_index - 1;
            }
        }
    }

    /// `navigate`: PAGE and its long press go to the next key, PAGE_PREV and its long press
    /// to the previous one; a long ENTER is the swipe that changes the keyset (`SWIPE_LEFT`,
    /// `next_keyset`).
    pub fn navigate(&mut self, key: Key) {
        match key {
            Key::Key1 | Key::Key1Long => self.next_key(),
            Key::Key2 | Key::Key2Long => self.previous_key(),
            Key::PressLong => self.next_keyset(),
            _ => {}
        }
    }

    /// `_next_key`.
    pub fn next_key(&mut self) {
        self.moving_forward = true;
        self.cur_key_index = (self.cur_key_index + 1) % self.layout.max_index;
        if self.cur_key_index == self.keys().len() {
            self.cur_key_index += self.empty_keys();
        }
    }

    /// `_previous_key`.
    pub fn previous_key(&mut self) {
        self.moving_forward = false;
        if self.cur_key_index == self.keys().len() + self.empty_keys() {
            self.cur_key_index = self.keys().len() - 1;
        } else {
            self.cur_key_index = (self.cur_key_index + self.layout.max_index - 1) % self.layout.max_index;
        }
    }

    /// `next_keyset`: where the keypad has more than one.
    pub fn next_keyset(&mut self) {
        if self.has_more_key() {
            self.keyset_index = (self.keyset_index + 1) % self.keysets.len();
        }
    }

    /// `previous_keyset`: where the keypad has more than one.
    pub fn previous_keyset(&mut self) {
        if self.has_more_key() {
            self.keyset_index = (self.keyset_index + self.keysets.len() - 1) % self.keysets.len();
        }
    }
}

/// The words of the list that start with `prefix` (`MnemonicEditor.autocomplete` over
/// `compute_search_ranges`): the one word, where exactly one does.
pub fn autocomplete(prefix: &str) -> Option<&'static str> {
    if prefix.is_empty() {
        return None;
    }
    let mut matches = wordlist::candidates(prefix);
    if matches.len() == 1 {
        Some(matches.remove(0))
    } else {
        None
    }
}

/// The next letters a word starting with `prefix` may take (`possible_letters`); every
/// first letter of the list for an empty prefix. The order is the list's, as the upstream's
/// `search_ranges` keeps it (a dict in the order of the first occurrence).
pub fn possible_letters(prefix: &str) -> Vec<char> {
    possible_letters_in(wordlist::words().as_slice(), prefix)
}

/// The same over a list of the upstream's choosing (`alt_wordlist`: the final words of a new
/// mnemonic).
pub fn possible_letters_in(words: &[&'static str], prefix: &str) -> Vec<char> {
    if prefix.is_empty() {
        let mut firsts = Vec::new();
        for word in words {
            let first = word.chars().next().unwrap_or('a');
            if !firsts.contains(&first) {
                firsts.push(first);
            }
        }
        return firsts;
    }
    let mut letters = Vec::new();
    for word in words.iter().filter(|w| w.starts_with(prefix)) {
        let mut chars = word.chars();
        for _ in 0..prefix.chars().count() {
            chars.next();
        }
        if let Some(c) = chars.next() {
            if !letters.contains(&c) {
                letters.push(c);
            }
        }
    }
    letters
}

/// `autocomplete` over a list of the upstream's choosing: the one word that starts with
/// the prefix, where exactly one does.
pub fn autocomplete_in(words: &[&'static str], prefix: &str) -> Option<&'static str> {
    if prefix.is_empty() {
        return None;
    }
    let mut matches = words.iter().copied().filter(|w| w.starts_with(prefix));
    let first = matches.next()?;
    matches.next().is_none().then_some(first)
}

/// Whether a word is in the BIP-39 list.
pub fn is_word(word: &str) -> bool {
    wordlist::is_word(word)
}

#[cfg(test)]
mod tests {
    use super::*;
    use alloc::vec;

    #[test]
    fn a_short_menu_pages_through_its_items() {
        let mut nav = MenuNav::new(9);
        for at in 1..5 {
            assert_eq!(nav.key(Key::Key1, 5), None);
            assert_eq!(nav.selected, at);
        }
        assert_eq!(nav.key(Key::Key1, 5), None);
        assert_eq!(nav.selected, 0);
        assert_eq!(nav.view.offset, 0);
        assert_eq!(nav.key(Key::Press, 5), Some(Done::Choose(0)));
    }

    #[test]
    fn a_long_menu_turns_its_pages() {
        // 11 items on a 9-line window: two pages, the second of two items
        let mut nav = MenuNav::new(9);
        for _ in 0..9 {
            nav.key(Key::Key1, 11);
        }
        assert_eq!(nav.view.offset, 9);
        assert_eq!(nav.selected, 0);
        assert_eq!(nav.key(Key::Press, 11), Some(Done::Choose(9)));
        nav.key(Key::Key1, 11);
        nav.key(Key::Key1, 11);
        assert_eq!(nav.view.offset, 0);
        assert_eq!(nav.key(Key::Press, 11), Some(Done::Choose(0)));
        nav.key(Key::Key2, 11);
        assert_eq!(nav.view.offset, 9);
        assert_eq!(nav.selected, 1);
        assert_eq!(nav.key(Key::Press, 11), Some(Done::Choose(10)));
    }

    #[test]
    fn the_letters_keypad_lays_its_fixed_keys_out() {
        let pad = Keypad::new(&[LETTERS], None);
        assert_eq!(pad.layout.width, 5);
        assert_eq!(pad.layout.height, 6);
        assert_eq!(pad.layout.max_index, 30);
        assert_eq!(pad.empty_keys(), 1);
        assert_eq!(pad.del_index(), 27);
        assert_eq!(pad.esc_index(), 28);
        assert_eq!(pad.go_index(), 29);
        assert_eq!(pad.label(0).as_deref(), Some("a"));
        assert_eq!(pad.label(26), None);
        assert_eq!(pad.label(27).as_deref(), Some("<"));
        assert_eq!(pad.label(28).as_deref(), Some("Esc"));
        assert_eq!(pad.label(29).as_deref(), Some("Go"));
    }

    #[test]
    fn the_passphrase_keypad_has_a_more_key() {
        // the layout is made for the longest keyset (26) with the fixed keys and the More
        // key: 30 keys, 5 by 6 (`KeypadLayout`); the More key sits before Del
        let pad = Keypad::new(&PASSPHRASE_KEYSETS, None);
        assert_eq!(pad.total_keys(), 26 + 3 + 1);
        assert_eq!(pad.layout.max_index, 30);
        assert_eq!(pad.empty_keys(), 0);
        assert_eq!(pad.del_index(), 27);
        assert_eq!(pad.more_index(), Some(26));
        assert_eq!(pad.label(26).as_deref(), Some("ABC"));
        // a shorter keyset keeps the fixed keys at the bottom right, and the More key names
        // the keyset after it
        let mut pad = Keypad::new(&PASSPHRASE_KEYSETS, None);
        pad.next_keyset();
        pad.next_keyset();
        assert_eq!(pad.empty_keys(), 6);
        assert_eq!(pad.del_index(), 27);
        assert_eq!(pad.label(26).as_deref(), Some("<>."));
    }

    #[test]
    fn the_cursor_skips_the_letters_a_word_does_not_take() {
        let mut pad = Keypad::new(&[LETTERS], Some(possible_letters("ab")));
        pad.get_valid_index();
        assert_eq!(pad.cur_key_index, 0);
        // forward from "ab": b is spent, the next possible letter is i
        pad.cur_key_index = 1;
        pad.moving_forward = true;
        pad.get_valid_index();
        assert_eq!(pad.cur_key_index, 8);
        // backward from i: down to a
        pad.cur_key_index = 7;
        pad.moving_forward = false;
        pad.get_valid_index();
        assert_eq!(pad.cur_key_index, 0);
    }

    #[test]
    fn the_search_of_the_words_is_the_upstream_s() {
        assert_eq!(autocomplete("aba"), Some("abandon"));
        assert_eq!(autocomplete("ab"), None);
        assert_eq!(autocomplete(""), None);
        assert_eq!(possible_letters("ab"), vec!['a', 'i', 'l', 'o', 's', 'u']);
        // the list has no word under x
        assert_eq!(possible_letters("").len(), 25);
        assert!(!possible_letters("").contains(&'x'));
        assert!(possible_letters("").starts_with(&['a', 'b', 'c']));
    }
}
