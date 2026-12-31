//! The keyboards the legacy's text screens type with, as one editor reads them: a keyboard is
//! rows of keys, and a key is a thing it does ([`KeyId`]) besides the text it draws; the editor
//! is where the keyboard of the screen stands (its page and its case, [`Editor`]) and what the
//! caller of the screen asks of its text ([`Limits`]). The text itself is not here: it stays in
//! the variable of the screen (a passphrase is one of the model's secrets and leaves with its
//! screen), so the editor holds no second copy of it.
//!
//! The maps are the legacy's, in its order: `InputScreen.CHARSET` and `CHARSET_EXTRA`
//! (src/gui/screens/input.py:15-107) and the keyboard of `RecoverMnemonicScreen`
//! (src/gui/screens/mnemonic.py:186-224). A button map of LVGL fills its width with each of
//! its rows and cuts its height into as many rows as it has (`lv.btnm`): the box of every key
//! follows from the map and the box of the map alone, and the panel and the device's hit test
//! read the same keys ([`KeyVm`](crate::KeyVm)).
//!
//! What a key does is the legacy's screen's own (`InputScreen.cb`, :150-193): a character is
//! added to the text, the left arrow takes the last character, the shift key changes the case
//! of the letters, `#@` and `aA` change the page, space adds a space, Done submits the text
//! once it passes the limits, and Back leaves. A key of the map that is no key here changes
//! nothing.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use crate::{Action, Model, Var};

/// The shift key while the letters are lower case (`lv.SYMBOL.UP`): it makes them upper case.
pub const SHIFT: &str = "\u{F077}";
/// The shift key while the letters are upper case (`lv.SYMBOL.DOWN`): it makes them lower case.
pub const SHIFT_LOWERED: &str = "\u{F078}";
/// The left arrow alone (`lv.SYMBOL.LEFT`): the backspace.
pub const BACKSPACE: &str = "\u{F053}";
/// The left arrow with "Back": the key that leaves the screen.
pub const BACK: &str = "\u{F053} Back";
/// The space key, as the legacy's map writes it.
pub const SPACE: &str = "[    space    ]";
/// Done (`lv.SYMBOL.OK` with "Done"): the key that submits the text.
pub const DONE: &str = "\u{F00C} Done";
/// The key of the symbol page.
pub const SYMBOLS_PAGE: &str = "#@";
/// The key of the letter page.
pub const LETTERS_PAGE: &str = "aA";
/// The key that ends the word being typed on the recovery keyboard.
pub const NEXT_WORD: &str = "Next word";
/// The template of the legacy's `InputScreen` (spec/screens.json): the text screens.
pub const INPUT_TEMPLATE: &str = "input";

/// A key of the keyboards, by what it does: the identity of the key, apart from the text it
/// draws (a letter draws itself in the case of the keyboard; the shift key draws the arrow of
/// the case it changes to).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum KeyId {
    /// A character the key types: a letter, in either case as it is named (the keyboard's case
    /// decides what it types), a digit, or a symbol of the symbol page.
    Char(char),
    /// The letters change their case.
    Shift,
    /// The symbol page comes up.
    Symbols,
    /// The letter page comes up.
    Letters,
    /// The last character goes.
    Backspace,
    /// A space is typed.
    Space,
    /// The text is submitted, where it passes the limits.
    Done,
    /// The screen is left.
    Back,
    /// The word being typed ends (the recovery keyboard).
    NextWord,
}

impl KeyId {
    /// The key a name says: the name of a key as the maps write it and as a tap sends it
    /// (`KeyVm::key`), without regard to the case of a letter. `None` where the name is no key.
    pub fn of(name: &str) -> Option<KeyId> {
        Some(match name {
            SHIFT | SHIFT_LOWERED => KeyId::Shift,
            SYMBOLS_PAGE => KeyId::Symbols,
            LETTERS_PAGE => KeyId::Letters,
            BACKSPACE => KeyId::Backspace,
            SPACE => KeyId::Space,
            DONE | "\u{F00C}" => KeyId::Done,
            BACK => KeyId::Back,
            NEXT_WORD => KeyId::NextWord,
            _ => {
                let mut chars = name.chars();
                let c = chars.next()?;
                if chars.next().is_some() || !c.is_ascii() {
                    // the maps are ASCII: an LVGL symbol they have no key for (the close key
                    // of a keypad) and a letter outside ASCII are no key
                    return None;
                }
                if c.is_ascii_alphabetic() {
                    KeyId::Char(c.to_ascii_lowercase())
                } else {
                    KeyId::Char(c)
                }
            }
        })
    }
}

/// The letter page of the text keyboard (`CHARSET`): the digits, two rows of ten with `#@`
/// at the head of the second, the shift key beside the last eight letters and the backspace
/// after them, and the last row: Back, space and Done. Forty-two keys in five rows.
pub const LETTERS: [&[&str]; 5] = [
    &["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"],
    &["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"],
    &[SYMBOLS_PAGE, "a", "s", "d", "f", "g", "h", "j", "k", "l"],
    &[SHIFT, "z", "x", "c", "v", "b", "n", "m", BACKSPACE],
    &[BACK, SPACE, DONE],
];

/// The symbol page of the text keyboard (`CHARSET_EXTRA`), in the shape of the letter page.
pub const SYMBOLS: [&[&str]; 5] = [
    &["!", "@", "#", "$", "%", "^", "&", "*", "(", ")"],
    &["~", "<", ">", "/", "\\", "{", "}", "[", "]"],
    &[LETTERS_PAGE, "\"", "'", "_", "-", "=", "+"],
    &["`", ":", ";", ",", ".", "|", "?", BACKSPACE],
    &[BACK, SPACE, DONE],
];

/// The keyboard of the recovery screen (`RecoverMnemonicScreen`): the letters in upper case
/// and no shift, and "Next word" where the text keyboard has its space.
pub const RECOVER: [&[&str]; 4] = [
    &["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"],
    &["a", "s", "d", "f", "g", "h", "j", "k", "l"],
    &["z", "x", "c", "v", "b", "n", "m", BACKSPACE],
    &[BACK, NEXT_WORD, DONE],
];

/// A page of the text keyboard.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Page {
    /// The letters, the digits and the keys of the shift.
    #[default]
    Letters,
    /// The symbols.
    Symbols,
}

/// Where the keyboard of a text screen stands: its page and the case of its letters. It is
/// made anew where the screen is entered from another screen, as the legacy makes a new screen
/// (`InputScreen.__init__` sets the letter page, :128-129); under a screen shown over it the
/// keyboard stays as it was.
///
/// The legacy keeps the case in a class attribute that its screens change as they go
/// (`self.CHARSET[i] = ...`, :164-166), so a shift on one screen is still there on the next;
/// that is not kept here: a keyboard starts in lower case.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Editor {
    pub page: Page,
    pub upper: bool,
}

impl Editor {
    /// The keys of the keyboard as it stands, row by row, each by its name.
    pub fn rows(&self) -> &'static [&'static [&'static str]] {
        match self.page {
            Page::Letters => &LETTERS,
            Page::Symbols => &SYMBOLS,
        }
    }

    /// The text a key draws, where the theme has no glyph for it: a letter in the case of the
    /// keyboard, the shift key the arrow of the case it changes to (the legacy's map holds
    /// `SYMBOL.UP` while the letters are lower case and `SYMBOL.DOWN` while they are upper),
    /// Back and Done without their symbol (as the buttons of a screen draw them), and every
    /// other key its own name.
    pub fn label(&self, key: &str) -> String {
        match KeyId::of(key) {
            Some(KeyId::Char(c)) if c.is_ascii_alphabetic() => {
                let mut text = String::with_capacity(1);
                text.push(if self.upper {
                    c.to_ascii_uppercase()
                } else {
                    c
                });
                text
            }
            Some(KeyId::Shift) => String::from(if self.upper { "\u{2193}" } else { "\u{2191}" }),
            Some(KeyId::Back) => String::from("Back"),
            Some(KeyId::Done) => String::from("Done"),
            _ => key.to_string(),
        }
    }

    /// The character a key of the map types, where it types one: a letter in the case of the
    /// keyboard, as the legacy adds the text of the key (`add_text(c)`, :192); a digit or a
    /// symbol as it is; a space for the space key.
    pub fn typed(&self, key: KeyId) -> Option<char> {
        match key {
            KeyId::Char(c) if c.is_ascii_alphabetic() => Some(if self.upper {
                c.to_ascii_uppercase()
            } else {
                c
            }),
            KeyId::Char(c) => Some(c),
            KeyId::Space => Some(' '),
            KeyId::Shift
            | KeyId::Symbols
            | KeyId::Letters
            | KeyId::Backspace
            | KeyId::Done
            | KeyId::Back
            | KeyId::NextWord => None,
        }
    }

    /// What a key does to the keyboard itself: nothing, a change of page, or a change of case.
    pub fn turn(&mut self, key: KeyId) {
        match key {
            KeyId::Shift => self.upper = !self.upper,
            KeyId::Symbols => self.page = Page::Symbols,
            KeyId::Letters => self.page = Page::Letters,
            _ => {}
        }
    }
}

/// What the caller of an input screen asks of its text (`InputScreen.__init__`, :109-117):
/// the least and the most characters it takes, and whether the spaces around it are dropped
/// before it is judged and returned (`strip`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Limits {
    pub min: usize,
    pub max: Option<usize>,
    pub strip: bool,
}

/// No limit: the passphrase screen (`AsyncGUI.get_input`, src/gui/async_gui.py:85-97, names
/// none of them).
pub const FREE: Limits = Limits {
    min: 0,
    max: None,
    strip: false,
};

/// The most characters a text screen holds. The text area of the legacy grows without bound
/// (`lv.ta`); the heap of the device does not, so a key that would type past this bound
/// changes nothing (a deliberate divergence, `port/ledger.json`).
pub const MAX_TYPED: usize = 128;

impl Limits {
    /// What the callers of the legacy ask of the four text screens: a name is at least one
    /// character that is not a space (`FlashKeyStore.get_input`, src/keystore/flash.py:308-317;
    /// `xpubs.py:373-377`; `manager.py:137-142`: `min_length=1, strip=True`), and the passphrase
    /// is anything (`FREE`). `None` for a screen that is not a text screen of the legacy.
    pub fn of(state: &str) -> Option<Limits> {
        match state {
            "storage.name" | "wallet.name_input" | "wallet.rename" => Some(Limits {
                min: 1,
                max: None,
                strip: true,
            }),
            "input.passphrase" => Some(FREE),
            _ => None,
        }
    }

    /// The text as the limits judge it and as Done returns it: the spaces around it dropped
    /// where the caller asks (`check_text`, :195-197; `strip`, :183-184).
    pub fn judged<'t>(&self, text: &'t str) -> &'t str {
        if self.strip {
            text.trim()
        } else {
            text
        }
    }

    /// The warning the screen shows for `text` (`check_text`, :198-205), or nothing where Done
    /// takes it. The legacy counts the characters of Python (`len`), the characters.
    pub fn warning(&self, text: &str) -> Option<String> {
        let held = self.judged(text);
        let count = held.chars().count();
        if count < self.min {
            Some(if self.strip {
                format!("Enter at least {} non-space character", self.min)
            } else {
                format!("Enter at least {} character", self.min)
            })
        } else if self.max.is_some_and(|max| count > max) {
            Some(format!(
                "Value is too long! Must be between {} and {} characters",
                self.min,
                self.max.unwrap_or_default()
            ))
        } else {
            None
        }
    }
}

/// The keyboards of the text screens: what the model asks of them and what a key does.
impl Model {
    /// Whether a state is a text screen: one on the template of the legacy's `InputScreen`
    /// (the passphrase and the three names), whose `text` row fills the variable its keyboard
    /// types into ([`Model::text_row_buffer`]). A numeric screen has a `text` row for the
    /// console too, and no keyboard: its keys are its keypad's.
    pub(crate) fn text_screen(&self, state: &str) -> bool {
        self.template_of(state) == Some(INPUT_TEMPLATE)
    }

    /// Whether the screen shown is a text screen ([`Self::text_screen`]).
    pub(crate) fn text_keyboard(&self) -> bool {
        self.text_screen(&self.state)
    }

    /// The keyboard of a text screen as it stands: its rows of keys, each by its name; `None`
    /// where the state has no text keyboard. The panel lays the rows out ([`crate::widgets_of`])
    /// and the device's hit test reads the keys it drew.
    pub(crate) fn keyboard_map(&self, state: &str) -> Option<&'static [&'static [&'static str]]> {
        if !self.text_screen(state) {
            return None;
        }
        Some(self.keyboard.rows())
    }

    /// The keys of the keyboard of a text screen as it stands, row by row, each by its name;
    /// `None` where the state has no text keyboard. What the device says of its screen among
    /// the keys of a keypad, as the legacy's trace lists the keys of a keyboard.
    pub(crate) fn keyboard_keys(&self, state: &str) -> Option<Vec<String>> {
        Some(
            self.keyboard_map(state)?
                .iter()
                .copied()
                .flatten()
                .map(|key| key.to_string())
                .collect(),
        )
    }

    /// A key of the keyboard of the text screen shown, as the legacy's screen takes it ahead of
    /// the rows of the flow tables (`InputScreen.cb`, src/gui/screens/input.py:150-193): a
    /// character goes into the text of the screen (the variable its `text` row fills; a
    /// letter in the case of the keyboard), the left arrow takes the last character, the
    /// shift key changes the case, `#@` and `aA` the page; after each of them the screen stays.
    /// Done judges the text as the legacy does (`check_text`, :195-207): where it falls short
    /// the warning of the screen says so and the screen stays; where it passes, the text
    /// stands as Done returns it (the spaces around it dropped where the caller asks) and the
    /// key stands for the click on Done, which the rows decide. Back lets the text go of with
    /// the screen and stands for the click on Back. The warning follows the text after every
    /// change, as `check_text` runs after every key.
    ///
    /// `None` where the screen has no text keyboard or the key is no key of it: the rows
    /// decide. `Some(None)` where the screen stays; `Some(Some(click))` where the key stands
    /// for a button.
    pub(crate) fn keyboard_key(&mut self, key: &str) -> Option<Option<Action>> {
        if !self.text_keyboard() {
            return None;
        }
        let buffer = self.text_row_buffer(&self.state)?;
        let id = KeyId::of(key)?;
        // only a key of the page the keyboard shows is a key: a finger reaches what is drawn
        if !self
            .keyboard
            .rows()
            .iter()
            .copied()
            .flatten()
            .any(|shown| KeyId::of(shown) == Some(id))
        {
            return None;
        }
        let limits = Limits::of(&self.state).unwrap_or(FREE);
        let held = self.str_var(&buffer);
        if id == KeyId::Done {
            return match limits.warning(&held) {
                Some(warning) => {
                    self.set("warning", Var::Str(warning));
                    Some(None)
                }
                None => {
                    self.vars.remove("warning");
                    self.set(&buffer, Var::Str(limits.judged(&held).to_string()));
                    Some(Some(Action::Click(DONE.into())))
                }
            };
        }
        if id == KeyId::Back {
            // the text is let go of with the screen, as the legacy empties its area before it
            // leaves (:186-187)
            self.vars.remove("warning");
            self.set(&buffer, Var::Str(String::new()));
            return Some(Some(Action::Click(BACK.into())));
        }
        let mut text = held.clone();
        // a key the legacy follows with `check_text`: a character, a space or the backspace,
        // where it changed the text or not (:157-159, :189-192); the shift and the pages are
        // followed by nothing (:160-175)
        let mut judged = false;
        match (self.keyboard.typed(id), id) {
            // a text screen holds so much and no more (`MAX_TYPED`)
            (Some(c), _) if held.chars().count() < MAX_TYPED => {
                text.push(c);
                judged = true;
            }
            (None, KeyId::Backspace) => {
                text.pop();
                judged = true;
            }
            _ => {}
        }
        if text != held {
            self.set(&buffer, Var::Str(text));
            // what the screen holds is what was typed on it, as after its `text` row
            self.typed_on.insert(self.state.clone());
        }
        if judged {
            // the warning follows the text as the legacy's does: a name without a character
            // shows its warning after a backspace that found nothing to delete, too
            let held = self.str_var(&buffer);
            match limits.warning(&held) {
                Some(warning) => self.set("warning", Var::Str(warning)),
                None => {
                    self.vars.remove("warning");
                }
            }
        }
        self.keyboard.turn(id);
        Some(None)
    }

    /// A text screen entered shows its keyboard as it was made: the legacy makes a new screen
    /// each time it shows one (`InputScreen.__init__` sets the letter page, :128-129), while
    /// the text the screen holds stays what was typed on it. The warning of a text screen
    /// leaves with the screen ([`Model::keyboard_left`]).
    pub(crate) fn keyboard_entered(&mut self) {
        if self.text_keyboard() {
            self.keyboard = Editor::default();
        }
    }

    /// A text screen was left for another screen: its warning is not shown over that one. The
    /// warning of another screen (the address beyond the gap limit of a wallet) is not the
    /// keyboard's and stays.
    pub(crate) fn keyboard_left(&mut self, prev_state: &str) {
        if self.state != prev_state && self.text_screen(prev_state) {
            self.vars.remove("warning");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_maps_are_the_legacy_s_in_its_shape() {
        // CHARSET: five rows of 10, 10, 9, 8 and 3 keys; the last row on both pages
        let shape = |map: &[&[&str]]| Vec::from_iter(map.iter().map(|row| row.len()));
        assert_eq!(shape(&LETTERS), [10, 10, 10, 9, 3]);
        assert_eq!(shape(&SYMBOLS), [10, 9, 7, 8, 3]);
        assert_eq!(shape(&RECOVER), [10, 9, 8, 3]);
        assert_eq!(
            LETTERS[0],
            ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"]
        );
        assert_eq!(
            LETTERS[3],
            [SHIFT, "z", "x", "c", "v", "b", "n", "m", BACKSPACE]
        );
        assert_eq!(LETTERS[4], [BACK, SPACE, DONE]);
        assert_eq!(SYMBOLS[2][0], LETTERS_PAGE);
        assert_eq!(SYMBOLS[3], ["`", ":", ";", ",", ".", "|", "?", BACKSPACE]);
        assert_eq!(RECOVER[3], [BACK, NEXT_WORD, DONE]);
        for map in [LETTERS.as_slice(), SYMBOLS.as_slice(), RECOVER.as_slice()] {
            for key in map.iter().copied().flatten() {
                assert!(KeyId::of(key).is_some(), "{key:?} is a key");
                assert!(!key.is_empty(), "no cell of these maps is blank");
            }
        }
    }

    #[test]
    fn a_key_is_what_it_does_not_what_it_draws() {
        assert_eq!(KeyId::of("q"), Some(KeyId::Char('q')));
        assert_eq!(
            KeyId::of("Q"),
            Some(KeyId::Char('q')),
            "the case of the name is no identity"
        );
        assert_eq!(KeyId::of("5"), Some(KeyId::Char('5')));
        assert_eq!(KeyId::of("!"), Some(KeyId::Char('!')));
        assert_eq!(KeyId::of(SHIFT), Some(KeyId::Shift));
        assert_eq!(KeyId::of(SHIFT_LOWERED), Some(KeyId::Shift));
        assert_eq!(KeyId::of(BACKSPACE), Some(KeyId::Backspace));
        assert_eq!(KeyId::of(BACK), Some(KeyId::Back));
        assert_eq!(KeyId::of(DONE), Some(KeyId::Done));
        assert_eq!(
            KeyId::of("\u{F00C}"),
            Some(KeyId::Done),
            "the symbol alone, as the legacy reads it"
        );
        assert_eq!(KeyId::of(SPACE), Some(KeyId::Space));
        assert_eq!(KeyId::of(SYMBOLS_PAGE), Some(KeyId::Symbols));
        assert_eq!(KeyId::of(LETTERS_PAGE), Some(KeyId::Letters));
        assert_eq!(KeyId::of(NEXT_WORD), Some(KeyId::NextWord));
        for no_key in ["", "ab", "Next", "\u{F00D}", " qa", "é"] {
            assert_eq!(KeyId::of(no_key), None, "{no_key:?}");
        }
    }

    #[test]
    fn the_labels_follow_the_page_and_the_case() {
        let mut editor = Editor::default();
        assert_eq!(editor.page, Page::Letters);
        assert_eq!(editor.label("q"), "q");
        assert_eq!(editor.label(SHIFT), "\u{2191}");
        assert_eq!(editor.label(BACK), "Back");
        assert_eq!(editor.label(DONE), "Done");
        assert_eq!(editor.label(SPACE), SPACE);
        editor.turn(KeyId::Shift);
        assert!(editor.upper);
        assert_eq!(editor.label("q"), "Q");
        assert_eq!(editor.label(SHIFT), "\u{2193}");
        assert_eq!(editor.typed(KeyId::Char('q')), Some('Q'));
        editor.turn(KeyId::Symbols);
        assert_eq!(editor.page, Page::Symbols);
        assert_eq!(editor.rows()[0][0], "!");
        assert_eq!(editor.label("&"), "&");
        editor.turn(KeyId::Letters);
        assert_eq!(editor.page, Page::Letters);
        assert!(editor.upper, "the page does not change the case");
    }

    #[test]
    fn the_limits_of_the_legacy_s_callers() {
        assert_eq!(Limits::of("input.passphrase"), Some(FREE));
        for named in ["storage.name", "wallet.name_input", "wallet.rename"] {
            let limits = Limits::of(named).expect("a named screen");
            assert_eq!((limits.min, limits.strip), (1, true), "{named}");
        }
        assert_eq!(Limits::of("menu.main"), None);
        assert_eq!(Limits::of("derivation.input"), None);
    }

    #[test]
    fn the_warnings_are_the_legacy_s_words() {
        let named = Limits::of("wallet.rename").unwrap();
        assert_eq!(
            named.warning(""),
            Some("Enter at least 1 non-space character".into())
        );
        assert_eq!(named.warning(" a "), None);
        assert_eq!(named.judged(" a "), "a");
        assert_eq!(FREE.warning(""), None);
        assert_eq!(FREE.judged(" a "), " a ");
        let bounded = Limits {
            min: 2,
            max: Some(4),
            strip: false,
        };
        assert_eq!(
            bounded.warning("a"),
            Some("Enter at least 2 character".into()),
            "as the legacy writes it, with no plural"
        );
        assert_eq!(
            bounded.warning("abcde"),
            Some("Value is too long! Must be between 2 and 4 characters".into())
        );
        assert_eq!(bounded.warning("ab"), None);
    }
}
