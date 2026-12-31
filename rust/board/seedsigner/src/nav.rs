//! The joystick at work: the focus of a list, of the grid of the Home screen, of a keyboard,
//! and the entry of a mnemonic word. Pure state and rules, with no screen and no wallet, so
//! that each rule is one test away from the upstream loop it mirrors
//! (src/seedsigner/gui/screens/screen.py:474-571 for the list, :659-738 for the grid,
//! gui/keyboard.py:410- for the keys, gui/screens/seed_screens.py:255-413 for the word).
//!
//! Two words say where the focus is: a screen **selects** one of its buttons, and the top
//! bar of a screen (the back arrow on the left, the power button on the right on the Home
//! screen) is **focused** when the joystick left the list for it.

use alloc::string::String;
use alloc::vec::Vec;

use specte_model::input::Key;
use specte_model::wordlist;

/// What a screen answers the view that runs it, when the user has chosen.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Done {
    /// The button at this index of the screen.
    Choose(usize),
    /// The back arrow of the top bar.
    Back,
    /// The power button of the top bar.
    Power,
}

/// Whether a press is one that chooses: the click of the joystick or any of the three
/// buttons beside it (`KEYS__ANYCLICK`, buttons.py:205).
pub fn is_click(key: Key) -> bool {
    matches!(key, Key::Press | Key::Key1 | Key::Key2 | Key::Key3)
}

/// Which button of the top bar a click chooses: the back arrow where the screen has one,
/// else the power button (`TopNav.selected_button`, components.py:1756).
pub fn top_nav_choice(has_back: bool) -> Done {
    if has_back {
        Done::Back
    } else {
        Done::Power
    }
}

// ---------------------------------------------------------------- the plain screen
/// The top bar of a screen that has nothing else to take input (the Version screen): left or
/// up selects the bar, down or right leaves it, a click on the bar is the button of the bar,
/// and every other key does nothing (`BaseTopNavScreen._run`, screen.py:233-262).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PlainNav {
    pub top_nav: bool,
}

impl PlainNav {
    pub fn new() -> PlainNav {
        PlainNav { top_nav: false }
    }

    pub fn key(&mut self, key: Key, has_back: bool, has_power: bool) -> Option<Done> {
        match key {
            Key::Left | Key::Up if !self.top_nav => self.top_nav = true,
            Key::Down | Key::Right if self.top_nav => self.top_nav = false,
            Key::Press | Key::Key1 | Key::Key2 | Key::Key3 if self.top_nav => return Some(top_nav_choice(has_back)),
            _ => {}
        }
        let _ = has_power;
        None
    }
}

// ---------------------------------------------------------------- the list

/// The focus in a list of buttons under the top bar (`ButtonListScreen`).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ListNav {
    /// the button selected, by its index
    pub selected: usize,
    /// the top bar is focused
    pub top_nav: bool,
}

impl ListNav {
    pub fn new() -> ListNav {
        ListNav {
            selected: 0,
            top_nav: false,
        }
    }

    /// One press of a button on a list of `len` buttons under a top bar that has a back
    /// arrow (`has_back`) and a power button (`has_power`). Returns what the user chose,
    /// where a press chooses; `None` where the press moved the focus or did nothing.
    ///
    /// The rules are those of `ButtonListScreen._run` (screen.py:474-571):
    ///
    /// - Left, or Up on the first button, moves the focus to the top bar, where the bar has
    ///   a button to focus; with no button there, the press does nothing.
    /// - Up moves up one button, and no further at the first: a list does not wrap.
    /// - Down moves down one button, and no further at the last. Down or Right, with the top
    ///   bar focused, brings the focus back to the list on the button that was selected.
    /// - Right does nothing in a list.
    /// - A click chooses the button selected, or the button of the top bar focused.
    pub fn key(&mut self, key: Key, len: usize, has_back: bool, has_power: bool) -> Option<Done> {
        if len == 0 {
            return None;
        }
        let has_nav = has_back || has_power;
        match key {
            Key::Left if !self.top_nav => {
                if has_nav {
                    self.top_nav = true;
                }
            }
            Key::Up if !self.top_nav && self.selected == 0 => {
                if has_nav {
                    self.top_nav = true;
                }
            }
            Key::Up => {
                if !self.top_nav {
                    self.selected -= 1;
                }
            }
            Key::Down | Key::Right => {
                if key == Key::Right && !self.top_nav {
                    // nothing to do with this input
                } else if self.selected == len - 1 {
                    if self.top_nav {
                        self.top_nav = false;
                    }
                } else if self.top_nav {
                    self.top_nav = false;
                } else {
                    self.selected += 1;
                }
            }
            Key::Press | Key::Key1 | Key::Key2 | Key::Key3 => {
                return Some(if self.top_nav {
                    top_nav_choice(has_back)
                } else {
                    Done::Choose(self.selected)
                });
            }
            _ => {}
        }
        None
    }

    /// The first row of the list that is on the screen, so that the selected button of a list
    /// longer than the screen is on it: the list scrolls one row for each move past its
    /// end (screen.py:517-522, :552-559).
    pub fn scroll(&self, visible: usize) -> usize {
        if visible == 0 {
            return 0;
        }
        self.selected
            .saturating_add(1)
            .saturating_sub(visible)
            .min(self.selected)
    }
}

// ---------------------------------------------------------------- the grid

/// The focus in the grid of the Home screen (`LargeButtonScreen`): four buttons in two
/// rows of two, or two in one row, under a top bar.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct GridNav {
    pub selected: usize,
    pub top_nav: bool,
}

impl GridNav {
    pub fn new() -> GridNav {
        GridNav {
            selected: 0,
            top_nav: false,
        }
    }

    /// One press on a grid of `len` buttons (two or four). The rules are those of
    /// `LargeButtonScreen._run` (screen.py:659-738):
    ///
    /// - Up, on the top row, focuses the top bar; on the bottom row of four, moves up one row.
    /// - Down, with the top bar focused, comes back to the grid; on the bottom row does
    ///   nothing; otherwise moves down one row.
    /// - Right moves right one column, and from the top bar comes back to the grid where the
    ///   bar has no power button.
    /// - Left moves left one column; from the left column it focuses the top bar, where the
    ///   bar has a back arrow.
    /// - A click chooses the button selected, or the button of the top bar focused.
    pub fn key(&mut self, key: Key, len: usize, has_back: bool, has_power: bool) -> Option<Done> {
        match key {
            Key::Up => {
                if self.selected <= 1 {
                    self.top_nav = true;
                } else if len == 4 {
                    self.selected -= 2;
                }
            }
            Key::Down => {
                if self.top_nav {
                    self.top_nav = false;
                } else if self.selected >= 2 {
                    // the bottom row: nowhere to go
                } else if len == 4 {
                    self.selected += 2;
                }
            }
            Key::Right if !self.top_nav => {
                if self.selected % 2 == 0 && self.selected + 1 < len {
                    self.selected += 1;
                }
            }
            Key::Right if self.top_nav && !has_power => {
                self.top_nav = false;
            }
            Key::Left if !self.top_nav => {
                if self.selected % 2 == 1 {
                    self.selected -= 1;
                } else if has_back {
                    self.top_nav = true;
                }
            }
            Key::Press | Key::Key1 | Key::Key2 | Key::Key3 => {
                return Some(if self.top_nav {
                    top_nav_choice(has_back)
                } else {
                    Done::Choose(self.selected)
                });
            }
            _ => {}
        }
        None
    }
}

// -------------------------------------------------------------- the keyboard

/// A key of a keyboard: a character, or a key that edits.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum KeyKind {
    /// A character of the text.
    Char(char),
    /// A space.
    Space,
    /// Takes the character before the cursor.
    Backspace,
    /// Takes the character at the cursor.
    Delete,
    /// Moves the cursor left.
    CursorLeft,
    /// Moves the cursor right.
    CursorRight,
}

/// The buttons drawn beside a keyboard that the three buttons beside the joystick work
/// (`SeedAddPassphraseScreen`, seed_screens.py:888-966): the case, the page, the save.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SoftKey {
    Case,
    Page,
    Save,
}

/// Where the joystick left the keyboard.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Exit {
    Top,
    Bottom,
    Left,
    Right,
}

/// One key of a keyboard grid: what it is, its row, the column it starts at and how many
/// columns it spans (a delete key may be wider than a letter).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct KeyAt {
    pub kind: KeyKind,
    pub row: usize,
    pub col: usize,
    pub span: usize,
}

/// The cursor on a keyboard grid (`Keyboard`, gui/keyboard.py): the joystick moves it from key
/// to key; off the top or the bottom of the grid it leaves the keyboard, to the top bar; left
/// and right wrap from one end of a row to the other.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Keyboard {
    pub rows: usize,
    pub cols: usize,
    pub keys: Vec<KeyAt>,
    /// where the cursor is: the row, and the column it is over
    pub row: usize,
    pub col: usize,
}

impl Keyboard {
    /// A keyboard of `rows` rows and `cols` columns whose keys are laid out in the order
    /// given, each on the next free cell of its row; a key may span cells.
    pub fn new(rows: usize, cols: usize, keys: &[(KeyKind, usize)]) -> Keyboard {
        let mut at = Vec::with_capacity(keys.len());
        let (mut row, mut col) = (0, 0);
        for (kind, span) in keys {
            let span = (*span).max(1);
            if col + span > cols {
                row += 1;
                col = 0;
            }
            at.push(KeyAt {
                kind: *kind,
                row,
                col,
                span,
            });
            col += span;
            if col >= cols {
                row += 1;
                col = 0;
            }
        }
        Keyboard {
            rows,
            cols,
            keys: at,
            row: 0,
            col: 0,
        }
    }

    /// The key under the cursor.
    pub fn current(&self) -> KeyKind {
        self.at(self.row, self.col).map(|k| k.kind).unwrap_or(KeyKind::Space)
    }

    fn at(&self, row: usize, col: usize) -> Option<KeyAt> {
        self.keys
            .iter()
            .copied()
            .find(|k| k.row == row && col >= k.col && col < k.col + k.span)
    }

    /// Moves the cursor onto the key at (`row`, `col`), the nearest key where no key starts
    /// there.
    pub fn select(&mut self, row: usize, col: usize) {
        if let Some(k) = self.at(row, col) {
            self.row = row;
            self.col = k.col;
        } else if let Some(k) = self.keys.iter().copied().filter(|k| k.row == row).last() {
            self.row = row;
            self.col = k.col;
        }
    }

    /// Moves the cursor onto the first key of the given kind.
    pub fn select_kind(&mut self, kind: KeyKind) {
        if let Some(k) = self.keys.iter().copied().find(|k| k.kind == kind) {
            self.row = k.row;
            self.col = k.col;
        }
    }

    /// One move of the joystick (`Keyboard.update_from_input`, gui/keyboard.py:410-): the
    /// cursor goes to the key next to the one it is on; left and right wrap around the row,
    /// top and bottom leave the keyboard. Returns where it left, where it did.
    pub fn r#move(&mut self, key: Key) -> Option<Exit> {
        match key {
            Key::Right => {
                let cur = self.at(self.row, self.col)?;
                let next = cur.col + cur.span;
                if next >= self.cols {
                    self.col = self.first_of_row(self.row);
                } else {
                    self.col = next;
                }
                None
            }
            Key::Left => {
                let cur = self.at(self.row, self.col)?;
                if cur.col == 0 {
                    self.col = self.last_of_row(self.row);
                } else {
                    self.col = cur.col - 1;
                }
                None
            }
            Key::Down => {
                if self.row + 1 >= self.rows {
                    return Some(Exit::Bottom);
                }
                self.row += 1;
                self.settle();
                None
            }
            Key::Up => {
                if self.row == 0 {
                    return Some(Exit::Top);
                }
                self.row -= 1;
                self.settle();
                None
            }
            _ => None,
        }
    }

    /// The joystick came back onto the keyboard from the top bar, over its top or bottom
    /// edge, keeping the column (`ENTER_TOP`, `ENTER_BOTTOM`).
    pub fn enter(&mut self, from: Exit) {
        match from {
            Exit::Top => self.row = 0,
            Exit::Bottom => self.row = self.rows.saturating_sub(1),
            Exit::Left => self.col = 0,
            Exit::Right => self.col = self.last_of_row(self.row),
        }
        self.settle();
    }

    fn settle(&mut self) {
        if self.at(self.row, self.col).is_none() {
            // the column is past the last key of the row: the last key takes the cursor
            if let Some(k) = self.keys.iter().copied().filter(|k| k.row == self.row).last() {
                self.col = k.col;
            }
        }
    }

    fn first_of_row(&self, row: usize) -> usize {
        self.keys.iter().find(|k| k.row == row).map_or(0, |k| k.col)
    }

    fn last_of_row(&self, row: usize) -> usize {
        self.keys.iter().filter(|k| k.row == row).last().map_or(0, |k| k.col)
    }
}

// -------------------------------------------------------- the mnemonic word

/// The entry of one word of a mnemonic (`SeedMnemonicEntryScreen`,
/// seed_screens.py:24-413): the letters locked in so far, the letter the joystick is over,
/// the letters the keyboard takes for the next one, and the words that match.
///
/// The letters typed are the secret being typed; nothing here says them to a screen or an
/// event: the words that match are public (the word list is), and so are the letters the
/// keyboard takes.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct WordEntry {
    keyboard: Keyboard,
    /// the letters locked in
    locked: Vec<char>,
    /// the letter the cursor is over, where the keyboard takes it; `None` over a key the
    /// keyboard does not take, over delete, or after a letter was locked in
    live: Option<char>,
    /// the letters the next locked letter may be
    alphabet: Vec<char>,
    /// the words that begin with the letters, the live one included
    words: Vec<&'static str>,
    /// the word the list highlights
    highlighted: usize,
    /// the top bar of the screen is focused: the cursor left the keyboard over its top
    pub top_nav: bool,
}

impl WordEntry {
    /// The keyboard of a mnemonic word: `a` to `z` on five rows of six, and a delete key on
    /// the last row four cells wide (seed_screens.py:52-65); the cursor starts on `a`, which
    /// is the live letter (`initial_letters = ["a"]`, :79-90), and no word is listed until
    /// the joystick moves or the letter is locked in (`possible_words = []`).
    pub fn new() -> WordEntry {
        let mut keys: Vec<(KeyKind, usize)> = ('a'..='z').map(|c| (KeyKind::Char(c), 1)).collect();
        keys.push((KeyKind::Backspace, 4));
        let keyboard = Keyboard::new(theme_rows(), theme_cols(), &keys);
        let e = WordEntry {
            keyboard,
            locked: Vec::new(),
            live: Some('a'),
            alphabet: ('a'..='z').collect(),
            words: Vec::new(),
            highlighted: 0,
            top_nav: false,
        };
        e
    }

    /// Follows the key the cursor was put on by hand (a tap): the live letter and the words
    /// are those of the key it is on now.
    pub fn hover_now(&mut self) {
        self.hover();
    }

    /// Puts the cursor on the key at `index` of the keyboard (a tap on a key), and follows
    /// the key it is on now.
    pub fn tap_key(&mut self, index: usize) -> bool {
        if let Some(k) = self.keyboard.keys.get(index) {
            self.keyboard.row = k.row;
            self.keyboard.col = k.col;
            self.hover();
            return true;
        }
        false
    }

    /// Highlights the word at `index` of the list, where there is one.
    pub fn set_highlighted(&mut self, index: usize) {
        if index < self.words.len() {
            self.highlighted = index;
        }
    }

    /// An entry that starts with the letters of `word` locked in (a word the user is
    /// reviewing: the words that match are the word itself, and it is chosen again or
    /// taken apart letter by letter).
    pub fn from_word(word: &str) -> WordEntry {
        let mut e = WordEntry::new();
        if word.is_empty() {
            return e;
        }
        for c in word.chars().take(8) {
            e.locked.push(c);
        }
        e.live = None;
        e.recalc();
        // the cursor goes to the last letter locked in (`set_selected_key(letters[-2])`,
        // seed_screens.py:86-89)
        if let Some(&last) = e.locked.last() {
            e.keyboard.select_kind(KeyKind::Char(last));
        }
        e
    }

    /// The letters locked in: for the one that reads them, never for a screen.
    pub fn locked(&self) -> &[char] {
        &self.locked
    }

    /// How many letters are locked in.
    pub fn len(&self) -> usize {
        self.locked.len()
    }

    pub fn is_empty(&self) -> bool {
        self.locked.is_empty()
    }

    /// The letters the next letter may be, each once, from `a` to `z`.
    pub fn alphabet(&self) -> &[char] {
        &self.alphabet
    }

    /// The words that begin with what is typed, the live letter included.
    pub fn words(&self) -> &[&'static str] {
        &self.words
    }

    /// The index of the word the list highlights.
    pub fn highlighted(&self) -> usize {
        self.highlighted
    }

    pub fn keyboard(&self) -> &Keyboard {
        &self.keyboard
    }

    /// Whether the cursor is over a letter the keyboard takes.
    pub fn on_active_letter(&self) -> bool {
        matches!(self.keyboard.current(), KeyKind::Char(c) if self.alphabet.contains(&c))
    }

    fn prefix(&self) -> String {
        self.locked.iter().collect()
    }

    /// The letters typed and the one over the cursor: `locked` then the live letter, as
    /// the text entry shows it (seed_screens.py:404-405).
    fn shown(&self) -> String {
        let mut s = self.prefix();
        if let Some(c) = self.live {
            s.push(c);
        }
        s
    }

    /// What the text entry over the keyboard shows: the letters typed, as the screen shows
    /// them to the user.
    pub fn shown_letters(&self) -> String {
        self.shown()
    }

    fn recalc(&mut self) {
        // `calc_possible_alphabet` (seed_screens.py:135-148): with a letter locked in, the
        // letters the words that begin with them go on with; with none, every letter
        if self.locked.is_empty() {
            self.alphabet = ('a'..='z').collect();
            self.words = Vec::new();
        } else {
            self.alphabet = wordlist::next_letters(&self.prefix());
            self.words = wordlist::candidates(&self.prefix());
        }
        self.highlighted = 0;
    }

    /// The joystick moved onto a key (`:377-399`): over a letter the keyboard takes, that
    /// letter is the live one and the words are those that begin with the letters and it;
    /// over a letter it does not take, nothing changes; over delete, the live letter is
    /// blanked and the words stay as they were.
    fn hover(&mut self) {
        match self.keyboard.current() {
            KeyKind::Char(c) if self.alphabet.contains(&c) => {
                self.live = Some(c);
                self.words = wordlist::candidates(&self.shown());
                self.highlighted = 0;
            }
            KeyKind::Backspace => {
                self.live = None;
            }
            _ => {}
        }
    }

    /// A move of the joystick: the cursor moves, then the entry follows the key it is on.
    /// Returns where the cursor left the keyboard, for the screen to focus its top bar.
    pub fn r#move(&mut self, key: Key) -> Option<Exit> {
        let left = self.keyboard.r#move(key);
        if left.is_none() && matches!(key, Key::Up | Key::Down | Key::Left | Key::Right) {
            self.hover();
        }
        left
    }

    /// The joystick came back from the top bar onto the keyboard, over its top or bottom.
    pub fn enter(&mut self, from: Exit) {
        self.keyboard.enter(from);
        self.hover();
    }

    /// The joystick was clicked (`:352-376`): over a letter the keyboard takes, the live
    /// letter (or that letter, where the cursor was put there by the entry) is locked in;
    /// over delete, the last letter locked in comes out; anywhere else nothing happens.
    /// Returns `true` where a letter changed.
    pub fn press(&mut self) -> bool {
        match self.keyboard.current() {
            KeyKind::Char(c) if self.alphabet.contains(&c) => {
                self.locked.push(c);
                self.live = None;
                self.recalc();
                if self.alphabet.len() == 1 {
                    // only one letter can come next: the cursor goes to it
                    self.keyboard.select_kind(KeyKind::Char(self.alphabet[0]));
                }
                true
            }
            KeyKind::Backspace => {
                if self.locked.pop().is_none() {
                    return false;
                }
                self.live = None;
                self.recalc();
                true
            }
            _ => false,
        }
    }

    /// Scrolls the list of words (`KEY1` up, `KEY3` down, :312-334): the highlighted word
    /// moves by one and no further than either end.
    pub fn scroll(&mut self, down: bool) {
        if self.words.is_empty() {
            return;
        }
        if down {
            self.highlighted = (self.highlighted + 1).min(self.words.len() - 1);
        } else {
            self.highlighted = self.highlighted.saturating_sub(1);
        }
    }

    /// The word the list highlights (`KEY2`, :321-323), where there is one.
    pub fn choose(&self) -> Option<&'static str> {
        self.words.get(self.highlighted).copied()
    }

    /// One press of a button of the device other than a move: the click, the three buttons,
    /// as the screen takes them. Returns the word chosen, where one was.
    pub fn act(&mut self, key: Key) -> Option<&'static str> {
        match key {
            Key::Press => {
                self.press();
                None
            }
            Key::Key1 => {
                self.scroll(false);
                None
            }
            Key::Key3 => {
                self.scroll(true);
                None
            }
            Key::Key2 => self.choose(),
            _ => None,
        }
    }
}

#[cfg(not(test))]
fn theme_rows() -> usize {
    crate::theme::MNEMONIC_ROWS
}

#[cfg(not(test))]
fn theme_cols() -> usize {
    crate::theme::MNEMONIC_COLS
}

#[cfg(test)]
fn theme_rows() -> usize {
    5
}

#[cfg(test)]
fn theme_cols() -> usize {
    6
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_list_moves_down_and_up_without_wrapping() {
        let mut nav = ListNav::new();
        for i in 1..4 {
            assert_eq!(nav.key(Key::Down, 4, true, false), None);
            assert_eq!(nav.selected, i);
        }
        assert_eq!(nav.key(Key::Down, 4, true, false), None);
        assert_eq!(nav.selected, 3, "no further than the last");
        assert_eq!(nav.key(Key::Up, 4, true, false), None);
        assert_eq!(nav.selected, 2);
        assert_eq!(nav.key(Key::Right, 4, true, false), None);
        assert_eq!(nav.selected, 2, "right does nothing in a list");
    }

    #[test]
    fn up_from_the_first_button_and_left_focus_the_top_bar() {
        let mut nav = ListNav::new();
        assert_eq!(nav.key(Key::Up, 3, true, false), None);
        assert!(nav.top_nav);
        nav.key(Key::Down, 3, true, false);
        assert!(!nav.top_nav);
        assert_eq!(nav.key(Key::Left, 3, true, false), None);
        assert!(nav.top_nav);
        assert_eq!(nav.key(Key::Right, 3, true, false), None);
        assert!(!nav.top_nav, "right comes back from the top bar");
    }

    #[test]
    fn the_top_bar_keeps_the_selected_button() {
        let mut nav = ListNav::new();
        nav.key(Key::Down, 4, true, false);
        nav.key(Key::Down, 4, true, false);
        nav.key(Key::Left, 4, true, false);
        assert!(nav.top_nav);
        nav.key(Key::Down, 4, true, false);
        assert_eq!((nav.selected, nav.top_nav), (2, false), "back on the same button");
        nav.key(Key::Left, 4, true, false);
        nav.key(Key::Up, 4, true, false);
        assert!(nav.top_nav, "up on the top bar goes no further");
    }

    #[test]
    fn a_click_chooses_the_button_or_the_top_bar() {
        for k in [Key::Press, Key::Key1, Key::Key2, Key::Key3] {
            let mut nav = ListNav::new();
            nav.key(Key::Down, 3, true, false);
            assert_eq!(nav.key(k, 3, true, false), Some(Done::Choose(1)));
            nav.key(Key::Left, 3, true, false);
            assert_eq!(nav.key(k, 3, true, false), Some(Done::Back));
            nav.key(Key::Left, 3, false, true);
            assert_eq!(nav.key(k, 3, false, true), Some(Done::Power));
        }
    }

    #[test]
    fn a_list_with_no_button_in_its_top_bar_takes_no_focus_there() {
        let mut nav = ListNav::new();
        nav.key(Key::Left, 2, false, false);
        assert!(!nav.top_nav, "nothing to focus");
        nav.key(Key::Up, 2, false, false);
        assert!(!nav.top_nav);
        assert_eq!(nav.key(Key::Up, 1, false, false), None);
        assert_eq!(nav.key(Key::Press, 1, false, false), Some(Done::Choose(0)));
    }

    #[test]
    fn from_the_top_bar_down_at_the_last_button_comes_back() {
        let mut nav = ListNav::new();
        nav.key(Key::Down, 2, true, false);
        nav.key(Key::Down, 2, true, false);
        nav.key(Key::Left, 2, true, false);
        assert!(nav.top_nav);
        nav.key(Key::Down, 2, true, false);
        assert_eq!((nav.selected, nav.top_nav), (1, false));
    }

    #[test]
    fn the_list_scrolls_to_keep_the_selected_button_on_the_screen() {
        let mut nav = ListNav::new();
        assert_eq!(nav.scroll(5), 0);
        for _ in 0..7 {
            nav.key(Key::Down, 10, true, false);
        }
        assert_eq!(nav.selected, 7);
        assert_eq!(nav.scroll(5), 3, "rows 3 to 7 are on the screen");
        for _ in 0..7 {
            nav.key(Key::Up, 10, true, false);
        }
        assert_eq!(nav.scroll(5), 0);
    }

    #[test]
    fn the_home_grid_moves_as_a_grid() {
        let mut g = GridNav::new();
        assert_eq!(g.key(Key::Right, 4, false, true), None);
        assert_eq!(g.selected, 1);
        assert_eq!(g.key(Key::Down, 4, false, true), None);
        assert_eq!(g.selected, 3);
        assert_eq!(g.key(Key::Down, 4, false, true), None);
        assert_eq!(g.selected, 3, "the bottom row goes no further");
        assert_eq!(g.key(Key::Left, 4, false, true), None);
        assert_eq!(g.selected, 2);
        assert_eq!(g.key(Key::Up, 4, false, true), None);
        assert_eq!(g.selected, 0);
        assert_eq!(g.key(Key::Up, 4, false, true), None);
        assert!(g.top_nav, "up from the top row focuses the top bar");
        assert_eq!(g.key(Key::Press, 4, false, true), Some(Done::Power));
        g.key(Key::Down, 4, false, true);
        assert_eq!((g.selected, g.top_nav), (0, false));
    }

    #[test]
    fn left_from_the_home_grid_edge_does_not_focus_a_bar_with_no_back_arrow() {
        let mut g = GridNav::new();
        g.key(Key::Left, 4, false, true);
        assert!(!g.top_nav, "the Home bar has a power button, no back arrow");
        g.key(Key::Up, 4, false, true);
        assert!(g.top_nav);
        g.key(Key::Right, 4, false, true);
        assert!(g.top_nav, "right stays on a bar with a power button");
        let mut two = GridNav::new();
        two.key(Key::Right, 2, true, false);
        assert_eq!(two.selected, 1);
        two.key(Key::Down, 2, true, false);
        assert_eq!(two.selected, 1, "two buttons: one row");
        two.key(Key::Left, 2, true, false);
        assert_eq!(two.selected, 0);
        two.key(Key::Left, 2, true, false);
        assert!(two.top_nav, "the back arrow takes the focus");
        two.key(Key::Right, 2, true, false);
        assert!(!two.top_nav);
    }

    fn abc() -> Keyboard {
        let keys: Vec<(KeyKind, usize)> = ('a'..='f')
            .chain('g'..='l')
            .map(|c| (KeyKind::Char(c), 1))
            .collect();
        Keyboard::new(2, 6, &keys)
    }

    #[test]
    fn the_keyboard_cursor_wraps_within_a_row_and_leaves_over_top_and_bottom() {
        let mut kb = abc();
        assert_eq!(kb.current(), KeyKind::Char('a'));
        assert_eq!(kb.r#move(Key::Left), None);
        assert_eq!(kb.current(), KeyKind::Char('f'), "left from the first wraps to the last");
        assert_eq!(kb.r#move(Key::Right), None);
        assert_eq!(kb.current(), KeyKind::Char('a'));
        assert_eq!(kb.r#move(Key::Up), Some(Exit::Top));
        assert_eq!(kb.r#move(Key::Down), None);
        assert_eq!(kb.current(), KeyKind::Char('g'));
        assert_eq!(kb.r#move(Key::Right), None);
        assert_eq!(kb.current(), KeyKind::Char('h'));
        assert_eq!(kb.r#move(Key::Up), None);
        assert_eq!(kb.current(), KeyKind::Char('b'), "the column is kept");
        assert_eq!(kb.r#move(Key::Down), None);
        assert_eq!(kb.current(), KeyKind::Char('h'));
        assert_eq!(kb.r#move(Key::Down), Some(Exit::Bottom));
    }

    #[test]
    fn a_wide_key_takes_the_cursor_over_its_whole_width() {
        let keys = [
            (KeyKind::Char('y'), 1),
            (KeyKind::Char('z'), 1),
            (KeyKind::Backspace, 4),
            (KeyKind::Char('a'), 1),
        ];
        let mut kb = Keyboard::new(2, 6, &keys);
        assert_eq!((kb.keys[0].row, kb.keys[0].col), (0, 0));
        assert_eq!((kb.keys[2].row, kb.keys[2].col, kb.keys[2].span), (0, 2, 4));
        assert_eq!((kb.keys[3].row, kb.keys[3].col), (1, 0));
        kb.r#move(Key::Right);
        kb.r#move(Key::Right);
        assert_eq!(kb.current(), KeyKind::Backspace);
        assert_eq!(kb.col, 2);
        kb.r#move(Key::Right);
        assert_eq!(kb.current(), KeyKind::Char('y'), "past the wide key wraps");
        kb.r#move(Key::Left);
        assert_eq!(kb.current(), KeyKind::Backspace);
    }

    #[test]
    fn the_keyboard_lays_out_rows_of_six() {
        let e = WordEntry::new();
        let kb = e.keyboard();
        assert_eq!(kb.keys.len(), 27);
        assert_eq!((kb.keys[25].row, kb.keys[25].col), (4, 1), "z");
        assert_eq!((kb.keys[26].row, kb.keys[26].col, kb.keys[26].span), (4, 2, 4), "delete");
        assert_eq!(e.alphabet().len(), 26, "every letter before the first is locked in");
        assert!(e.words().is_empty(), "no word is listed before a letter is locked in");
    }

    #[test]
    fn locking_a_letter_narrows_the_keyboard_and_lists_the_words() {
        let mut e = WordEntry::new();
        assert!(e.press(), "a is locked in");
        assert_eq!(e.locked(), &['a']);
        assert!(e.alphabet().contains(&'b') && e.alphabet().contains(&'c') && !e.alphabet().contains(&'z'));
        assert_eq!(e.words().first(), Some(&"abandon"));
        assert!(e.words().contains(&"ability"));
        // the cursor is still on a: a second letter a is not possible after "a"? "aa" no word
        assert!(!e.on_active_letter());
        assert!(!e.press(), "a letter the keyboard does not take is not locked in");
        assert_eq!(e.locked(), &['a']);
    }

    #[test]
    fn the_live_letter_follows_the_cursor_and_only_an_active_letter_is_shown() {
        let mut e = WordEntry::new();
        // walk the top row: a, b, c, d are letters that begin words
        e.r#move(Key::Right); // b
        assert!(e.on_active_letter());
        assert!(e.words().iter().all(|w| w.starts_with("b")));
        e.r#move(Key::Right); // c
        assert!(e.on_active_letter());
        e.r#move(Key::Right); // d
        assert!(e.on_active_letter(), "d begins day");
        assert!(e.words().iter().all(|w| w.starts_with("d")));
        // A quirk of the upstream worth holding: before any letter is locked in, the
        // keyboard takes every letter, x too, though no word of the list begins with it
        // (seed_screens.py:147: `possible_alphabet = "abcdefghijklmnopqrstuvwxyz"`).
        e.keyboard.select_kind(KeyKind::Char('x'));
        assert!(e.on_active_letter(), "every letter is taken before the first is locked in");
        e.r#move(Key::Left); // w
        assert!(e.on_active_letter());
        assert!(e.words().iter().all(|w| w.starts_with("w")));
        // once a letter is locked in, only the letters that go on are taken: no word
        // begins with "az" (while "axis" makes x a letter that goes on after a)
        e.keyboard.select_kind(KeyKind::Char('a'));
        assert!(e.press());
        assert!(e.alphabet().contains(&'x'), "axis");
        e.keyboard.select_kind(KeyKind::Char('z'));
        assert!(!e.on_active_letter(), "z begins no word that begins with a");
        assert!(!e.press(), "and is not locked in");
        assert_eq!(e.locked(), &['a']);
    }

    #[test]
    fn a_word_is_chosen_from_the_list_with_key2_and_scrolled_with_key1_and_key3() {
        let mut e = WordEntry::new();
        assert_eq!(e.choose(), None);
        e.press(); // a
        let n = e.words().len();
        assert!(n > 3);
        assert_eq!(e.highlighted(), 0);
        e.act(Key::Key3);
        assert_eq!(e.highlighted(), 1);
        e.act(Key::Key3);
        assert_eq!(e.highlighted(), 2);
        e.act(Key::Key1);
        assert_eq!(e.highlighted(), 1);
        assert_eq!(e.choose(), Some(e.words()[1]));
        for _ in 0..n + 5 {
            e.act(Key::Key3);
        }
        assert_eq!(e.highlighted(), n - 1, "no further than the last word");
        for _ in 0..n + 5 {
            e.act(Key::Key1);
        }
        assert_eq!(e.highlighted(), 0, "no further than the first word");
    }

    #[test]
    fn the_word_abandon_is_typed_letter_by_letter() {
        let mut e = WordEntry::new();
        for c in "abandon".chars() {
            e.keyboard.select_kind(KeyKind::Char(c));
            assert!(e.on_active_letter(), "{c} is a letter the keyboard takes after {:?}", e.locked());
            assert!(e.press(), "{c} is locked in");
        }
        assert_eq!(e.locked(), &['a', 'b', 'a', 'n', 'd', 'o', 'n']);
        assert_eq!(e.words(), &["abandon"]);
        assert!(e.alphabet().is_empty(), "nothing comes after abandon");
        assert_eq!(e.choose(), Some("abandon"));
    }

    #[test]
    fn when_one_letter_can_come_next_the_cursor_jumps_to_it() {
        let mut e = WordEntry::new();
        for c in "abando".chars() {
            e.keyboard.select_kind(KeyKind::Char(c));
            e.press();
        }
        assert_eq!(e.locked(), &['a', 'b', 'a', 'n', 'd', 'o']);
        assert_eq!(e.alphabet(), &['n']);
        assert_eq!(e.keyboard.current(), KeyKind::Char('n'), "the cursor went to the only letter");
        assert!(e.press());
        assert_eq!(e.locked(), &['a', 'b', 'a', 'n', 'd', 'o', 'n']);
    }

    #[test]
    fn delete_takes_the_last_letter_out_and_reopens_the_keyboard() {
        let mut e = WordEntry::new();
        for c in "aband".chars() {
            e.keyboard.select_kind(KeyKind::Char(c));
            e.press();
        }
        e.keyboard.select_kind(KeyKind::Backspace);
        assert!(e.press());
        assert_eq!(e.locked(), &['a', 'b', 'a', 'n']);
        assert!(e.alphabet().contains(&'d'));
        e.keyboard.select_kind(KeyKind::Backspace);
        for _ in 0..10 {
            let before = e.len();
            let changed = e.press();
            assert_eq!(changed, before > 0);
        }
        assert!(e.is_empty());
        assert_eq!(e.alphabet().len(), 26);
    }

    #[test]
    fn moving_off_the_top_focuses_the_top_bar_and_coming_back_lands_on_the_top_row() {
        let mut e = WordEntry::new();
        e.r#move(Key::Down);
        e.r#move(Key::Right);
        assert_eq!(e.keyboard.current(), KeyKind::Char('h'));
        assert_eq!(e.r#move(Key::Up), None);
        assert_eq!(e.r#move(Key::Up), Some(Exit::Top));
        e.enter(Exit::Bottom);
        assert_eq!(e.keyboard.row, 4);
        for row in (0..4).rev() {
            assert_eq!(e.r#move(Key::Up), None);
            assert_eq!(e.keyboard.row, row);
        }
        assert_eq!(e.r#move(Key::Up), Some(Exit::Top));
        e.enter(Exit::Top);
        assert_eq!(e.keyboard.row, 0);
        assert_eq!(e.r#move(Key::Down), None);
        assert_eq!(e.r#move(Key::Down), None);
        assert_eq!(e.r#move(Key::Down), None);
        assert_eq!(e.r#move(Key::Down), None);
        assert_eq!(e.r#move(Key::Down), Some(Exit::Bottom));
    }

    #[test]
    fn hovering_delete_blanks_the_live_letter_and_leaves_the_words() {
        let mut e = WordEntry::new();
        for _ in 0..4 {
            e.r#move(Key::Down); // y
        }
        e.r#move(Key::Right); // z
        assert_eq!(e.keyboard.current(), KeyKind::Char('z'));
        let shown = e.shown_letters();
        assert_eq!(shown, "z");
        let words = e.words().to_vec();
        assert!(!words.is_empty());
        e.r#move(Key::Right); // delete
        assert_eq!(e.keyboard.current(), KeyKind::Backspace);
        assert_eq!(e.shown_letters(), "", "the live letter is blanked over delete");
        assert_eq!(e.words(), words, "the words stay as they were");
    }
}
