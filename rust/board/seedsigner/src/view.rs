//! The views of the frontend, and how one leads to the next: the upstream's `View` classes
//! and `Destination`s (src/seedsigner/views/*.py, view.py:126-182) as one enum with the
//! state of each screen in it. A view is one screen; what the user does on it is answered
//! with a [`Nav`], which the frontend follows ([`crate::Ui::key`]).
//!
//! The labels are the upstream's, in its language (English): what is mirrored is what the
//! user reads (README, "A mirror, not a fork").

use alloc::string::{String, ToString};
use alloc::vec::Vec;

use specte_model::entry::TextEntry;
use zeroize::Zeroizing;

use crate::nav::{GridNav, Keyboard, KeyKind, ListNav, WordEntry};

/// Where the user goes after a screen.
#[derive(Clone)]
pub enum Nav {
    /// The screen stays: the focus moved, or nothing happened.
    Stay,
    /// The next screen, the one on top of the way back.
    To(View),
    /// The next screen in place of this one: this one is not kept on the way back
    /// (`skip_current_view`).
    Replace(View),
    /// Back one screen (`BackStackView`).
    Back,
    /// The next screen, and nothing behind it (`clear_history`).
    ClearTo(View),
}

/// A seed the device holds in its memory (`SeedStorage`): the words, the passphrase the
/// user gave them, and what the wallet says of them. The words and the passphrase are wiped
/// when the seed is let go of.
#[derive(Clone)]
pub struct Seed {
    pub mnemonic: Zeroizing<String>,
    pub passphrase: Zeroizing<String>,
    /// the fingerprint of the key, eight hex digits
    pub fingerprint: String,
    pub words: usize,
}

impl Seed {
    pub fn has_passphrase(&self) -> bool {
        !self.passphrase.is_empty()
    }
}

/// The denomination an amount is read in (`SETTING__DENOMINATION`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Denomination {
    Btc,
    Sats,
    Threshold,
    Hybrid,
}

impl Denomination {
    pub const ALL: [Denomination; 4] = [
        Denomination::Btc,
        Denomination::Sats,
        Denomination::Threshold,
        Denomination::Hybrid,
    ];

    pub fn label(&self) -> &'static str {
        match self {
            Denomination::Btc => "BTC",
            Denomination::Sats => "sats",
            Denomination::Threshold => "Threshold at 0.01",
            Denomination::Hybrid => "BTC | sats hybrid",
        }
    }
}

/// Whether a BIP-39 passphrase is asked for (`SETTING__PASSPHRASE`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PassphrasePolicy {
    Disabled,
    Enabled,
    Required,
}

impl PassphrasePolicy {
    pub const ALL: [PassphrasePolicy; 3] = [
        PassphrasePolicy::Enabled,
        PassphrasePolicy::Disabled,
        PassphrasePolicy::Required,
    ];

    pub fn label(&self) -> &'static str {
        match self {
            PassphrasePolicy::Enabled => "Enabled",
            PassphrasePolicy::Disabled => "Disabled",
            PassphrasePolicy::Required => "Required",
        }
    }
}

/// The settings the frontend keeps (`SettingsMenuView` and what it changes). They live in
/// the memory of the device, as the upstream's do without a card to keep them on
/// (`persistent_settings` is Disabled: there is no card in the slot of the device today).
#[derive(Clone, Debug, PartialEq)]
pub struct Settings {
    pub network: String,
    pub denomination: Denomination,
    pub passphrase: PassphrasePolicy,
    pub privacy_warnings: bool,
}

impl Settings {
    pub fn new(network: &str) -> Settings {
        Settings {
            network: network.to_string(),
            denomination: Denomination::Threshold,
            passphrase: PassphrasePolicy::Enabled,
            privacy_warnings: true,
        }
    }
}

/// An entry of the Settings menu.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Setting {
    Language,
    PersistentSettings,
    Denomination,
    Advanced,
    IoTest,
    Donate,
    Version,
    /// the entries of "Advanced"
    Network,
    Passphrase,
    PrivacyWarnings,
}

impl Setting {
    pub fn label(&self) -> &'static str {
        match self {
            Setting::Language => "Language",
            Setting::PersistentSettings => "Persistent settings",
            Setting::Denomination => "Denomination display",
            Setting::Advanced => "Advanced",
            Setting::IoTest => "I/O test",
            Setting::Donate => "Donate",
            Setting::Version => "Version",
            Setting::Network => "Bitcoin network",
            Setting::Passphrase => "BIP-39 passphrase",
            Setting::PrivacyWarnings => "Show privacy warnings",
        }
    }

    /// The entries of the Settings menu, in the order the upstream shows them
    /// (settings_definition.py:556-587).
    pub const MENU: [Setting; 7] = [
        Setting::Language,
        Setting::PersistentSettings,
        Setting::Denomination,
        Setting::Advanced,
        Setting::IoTest,
        Setting::Donate,
        Setting::Version,
    ];

    pub const ADVANCED: [Setting; 3] = [Setting::Network, Setting::Passphrase, Setting::PrivacyWarnings];

    /// The entries of the menu at a level.
    pub fn at(advanced: bool) -> &'static [Setting] {
        if advanced {
            &Self::ADVANCED
        } else {
            &Self::MENU
        }
    }

    /// Whether the entry can be changed on this device.
    pub fn enabled(&self) -> bool {
        !matches!(self, Setting::Language | Setting::PersistentSettings | Setting::IoTest)
    }
}

/// The words of a mnemonic being typed, each wiped when the entry is let go of.
pub type Words = Zeroizing<Vec<String>>;

/// The pages of the keyboard of a passphrase.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Page {
    Letters,
    Digits,
    Symbols,
    More,
}

/// The entry of a BIP-39 passphrase (`SeedAddPassphraseScreen`).
#[derive(Clone)]
pub struct PassphraseEntry {
    pub entry: TextEntry,
    pub page: Page,
    pub upper: bool,
    pub keyboard: Keyboard,
    /// the back arrow of the top bar is focused: the cursor left the keyboard over its top
    pub top_nav: bool,
}

impl PassphraseEntry {
    pub fn new() -> PassphraseEntry {
        let mut p = PassphraseEntry {
            entry: TextEntry::new(),
            page: Page::Letters,
            upper: false,
            keyboard: Keyboard::new(5, 6, &Self::letters(false)),
            top_nav: false,
        };
        p.relayout();
        p
    }

    fn letters(upper: bool) -> Vec<(KeyKind, usize)> {
        let mut keys: Vec<(KeyKind, usize)> = ('a'..='z')
            .map(|c| {
                let c = if upper { c.to_ascii_uppercase() } else { c };
                (KeyKind::Char(c), 1)
            })
            .collect();
        keys.push((KeyKind::Space, 1));
        keys.push((KeyKind::CursorLeft, 1));
        keys.push((KeyKind::CursorRight, 1));
        keys.push((KeyKind::Backspace, 1));
        keys
    }

    fn digits() -> Vec<(KeyKind, usize)> {
        let mut keys: Vec<(KeyKind, usize)> = ('0'..='9').map(|c| (KeyKind::Char(c), 1)).collect();
        keys.push((KeyKind::Space, 2));
        keys.push((KeyKind::CursorLeft, 1));
        keys.push((KeyKind::CursorRight, 1));
        keys.push((KeyKind::Backspace, 1));
        keys
    }

    /// The first page of symbols (`!@#$%&();:,.-+='\"?`, seed_screens.py:671).
    fn symbols() -> Vec<(KeyKind, usize)> {
        let mut keys: Vec<(KeyKind, usize)> = "!@#$%&();:,.-+='\"?".chars().map(|c| (KeyKind::Char(c), 1)).collect();
        keys.push((KeyKind::Space, 1));
        keys.push((KeyKind::CursorLeft, 1));
        keys.push((KeyKind::CursorRight, 1));
        keys.push((KeyKind::Backspace, 2));
        keys
    }

    /// The second page of symbols (`^*[]}__\\|<>/\`~`).
    fn more() -> Vec<(KeyKind, usize)> {
        let mut keys: Vec<(KeyKind, usize)> = "^*[]}\\|<>/`~_".chars().map(|c| (KeyKind::Char(c), 1)).collect();
        keys.push((KeyKind::Space, 1));
        keys.push((KeyKind::CursorLeft, 1));
        keys.push((KeyKind::CursorRight, 1));
        keys.push((KeyKind::Backspace, 2));
        keys
    }

    fn relayout(&mut self) {
        let keys = match self.page {
            Page::Letters => Self::letters(self.upper),
            Page::Digits => Self::digits(),
            Page::Symbols => Self::symbols(),
            Page::More => Self::more(),
        };
        let (row, col) = (self.keyboard.row, self.keyboard.col);
        self.keyboard = Keyboard::new(5, 6, &keys);
        self.keyboard.select(row, col);
    }

    /// A tap on the key at `index` of the keyboard: the cursor goes there.
    pub fn tap_key(&mut self, index: usize) -> bool {
        if let Some(k) = self.keyboard.keys.get(index) {
            self.keyboard.row = k.row;
            self.keyboard.col = k.col;
            return true;
        }
        false
    }

    /// `KEY1` toggles the case of the letters, and comes back to them from another page.
    pub fn toggle_case(&mut self) {
        if self.page == Page::Letters {
            self.upper = !self.upper;
        } else {
            self.page = Page::Letters;
        }
        self.relayout();
    }

    /// `KEY2` turns the pages: the digits, then the two pages of symbols, then the letters.
    pub fn next_page(&mut self) {
        self.page = match self.page {
            Page::Letters => Page::Digits,
            Page::Digits => Page::Symbols,
            Page::Symbols => Page::More,
            Page::More => Page::Letters,
        };
        self.relayout();
    }

    /// A click of the joystick on the key under the cursor.
    pub fn press(&mut self) -> bool {
        match self.keyboard.current() {
            KeyKind::Char(c) => self.entry.insert(c),
            KeyKind::Space => self.entry.insert(' '),
            KeyKind::Backspace => self.entry.backspace(),
            KeyKind::Delete => self.entry.delete(),
            KeyKind::CursorLeft => self.entry.left(),
            KeyKind::CursorRight => self.entry.right(),
        }
    }
}

/// One screen of the frontend.
#[derive(Clone)]
pub enum View {
    /// The Home screen (`MainMenuView`).
    Home { nav: GridNav },
    /// "Reset / Power" (`PowerOptionsView`).
    PowerOptions { nav: ListNav },
    /// "Power off" (`PowerOffView`): the device needs no power off; back.
    PowerOff,
    /// "In-Memory Seeds" (`SeedsMenuView`).
    SeedsMenu { nav: ListNav },
    /// "Load a Seed" (`LoadSeedView`).
    LoadSeed { nav: ListNav },
    /// The menu of one seed (`SeedOptionsView`), titled with its fingerprint.
    SeedOptions { seed: usize, nav: ListNav },
    /// "Discard Seed?" (`SeedDiscardView`).
    DiscardSeed { seed: usize, nav: ListNav },
    /// The entry of a mnemonic, a word at a time (`SeedMnemonicEntryView`): `index` is the
    /// word being typed, among `words` typed so far (a review starts again at the first,
    /// with every word in place to be taken again or retyped).
    MnemonicEntry { num_words: usize, words: Words, index: usize, word: WordEntry },
    /// "Invalid Mnemonic!" (`SeedMnemonicInvalidView`).
    MnemonicInvalid { num_words: usize, words: Words, nav: ListNav },
    /// "Finalize Seed" (`SeedFinalizeView`).
    FinalizeSeed { seed: usize, nav: ListNav },
    /// "BIP-39 Passphrase" (`SeedAddPassphraseView`).
    Passphrase { seed: usize, entry: PassphraseEntry },
    /// "Discard passphrase?" / "Skip passphrase?" (`SeedAddPassphraseExitDialogView`).
    PassphraseExit { seed: usize, nav: ListNav },
    /// "Verify Passphrase" (`SeedReviewPassphraseView`).
    ReviewPassphrase { seed: usize, nav: ListNav },
    /// "Backup Seed" (`SeedBackupView`).
    BackupMenu { seed: usize, nav: ListNav },
    /// The warning before the words are shown (`SeedWordsWarningView`).
    SeedWordsWarning { seed: usize, nav: ListNav },
    /// The words of a seed, four to a page (`SeedWordsView`).
    SeedWords { seed: usize, page: usize, nav: ListNav },
    /// "Settings" (`SettingsMenuView`): the menu, or its "Advanced" part (`advanced`).
    Settings { advanced: bool, nav: ListNav },
    /// One setting and its values (`SettingsEntryUpdateSelectionView`).
    SettingValue { setting: Setting, nav: ListNav },
    /// "Version" (`VersionView`).
    Version { nav: ListNav },
    /// "Tools" (`ToolsMenuView`): what is not built yet says so.
    Tools { nav: ListNav },
    /// A warning with a headline and a text (`WarningScreen`, `DireWarningScreen`).
    Warning {
        screen: &'static str,
        title: String,
        headline: String,
        text: String,
        buttons: Vec<String>,
        nav: ListNav,
    },
    /// "Work In Progress" (`NotYetImplementedView`).
    NotImplemented { text: String, nav: ListNav },
    /// "System Error" (`ErrorView`).
    Error { headline: String, text: String, nav: ListNav },
    /// "Scan a QR code" (`ScanView`): waits for the camera.
    Scan { title: String },
    /// The xpub of a seed, its details (`SeedExportXpubDetailsView`): the account public key
    /// was read from the wallet when the screen opened.
    XpubDetails { seed: usize, path: String, xpub: String, nav: ListNav },
}

impl View {
    /// A tap on the button at `index`: the focus goes there (and leaves the top bar).
    pub fn select(&mut self, index: usize) {
        match self {
            View::Home { nav } => {
                nav.selected = index.min(3);
                nav.top_nav = false;
            }
            View::PowerOptions { nav }
            | View::SeedsMenu { nav }
            | View::LoadSeed { nav }
            | View::SeedOptions { nav, .. }
            | View::DiscardSeed { nav, .. }
            | View::MnemonicInvalid { nav, .. }
            | View::FinalizeSeed { nav, .. }
            | View::PassphraseExit { nav, .. }
            | View::ReviewPassphrase { nav, .. }
            | View::BackupMenu { nav, .. }
            | View::SeedWordsWarning { nav, .. }
            | View::SeedWords { nav, .. }
            | View::Settings { nav, .. }
            | View::SettingValue { nav, .. }
            | View::Version { nav }
            | View::Tools { nav }
            | View::Warning { nav, .. }
            | View::NotImplemented { nav, .. }
            | View::Error { nav, .. }
            | View::XpubDetails { nav, .. } => {
                nav.selected = index;
                nav.top_nav = false;
            }
            View::MnemonicEntry { word, .. } => word.top_nav = false,
            _ => {}
        }
    }

    /// A tap on the top bar: it takes the focus, wherever the list's was.
    pub fn focus_top_bar(&mut self) {
        match self {
            View::Home { nav } => nav.top_nav = true,
            View::PowerOptions { nav }
            | View::SeedsMenu { nav }
            | View::LoadSeed { nav }
            | View::SeedOptions { nav, .. }
            | View::DiscardSeed { nav, .. }
            | View::MnemonicInvalid { nav, .. }
            | View::FinalizeSeed { nav, .. }
            | View::PassphraseExit { nav, .. }
            | View::ReviewPassphrase { nav, .. }
            | View::BackupMenu { nav, .. }
            | View::SeedWordsWarning { nav, .. }
            | View::SeedWords { nav, .. }
            | View::Settings { nav, .. }
            | View::SettingValue { nav, .. }
            | View::Version { nav }
            | View::Tools { nav }
            | View::Warning { nav, .. }
            | View::NotImplemented { nav, .. }
            | View::Error { nav, .. }
            | View::XpubDetails { nav, .. } => nav.top_nav = true,
            View::MnemonicEntry { word, .. } => word.top_nav = true,
            _ => {}
        }
    }

    pub fn home() -> View {
        View::Home {
            nav: GridNav::new(),
        }
    }

    pub fn settings() -> View {
        View::Settings {
            advanced: false,
            nav: ListNav::new(),
        }
    }

    pub fn not_implemented(text: &str) -> View {
        View::NotImplemented {
            text: text.to_string(),
            nav: ListNav::new(),
        }
    }

    pub fn error(headline: &str, text: &str) -> View {
        View::Error {
            headline: headline.to_string(),
            text: text.to_string(),
            nav: ListNav::new(),
        }
    }

    /// The name of the view, as the upstream's class is named.
    pub fn name(&self) -> &'static str {
        match self {
            View::Home { .. } => "MainMenuView",
            View::PowerOptions { .. } => "PowerOptionsView",
            View::PowerOff => "PowerOffView",
            View::SeedsMenu { .. } => "SeedsMenuView",
            View::LoadSeed { .. } => "LoadSeedView",
            View::SeedOptions { .. } => "SeedOptionsView",
            View::DiscardSeed { .. } => "SeedDiscardView",
            View::MnemonicEntry { .. } => "SeedMnemonicEntryView",
            View::MnemonicInvalid { .. } => "SeedMnemonicInvalidView",
            View::FinalizeSeed { .. } => "SeedFinalizeView",
            View::Passphrase { .. } => "SeedAddPassphraseView",
            View::PassphraseExit { .. } => "SeedAddPassphraseExitDialogView",
            View::ReviewPassphrase { .. } => "SeedReviewPassphraseView",
            View::BackupMenu { .. } => "SeedBackupView",
            View::SeedWordsWarning { .. } => "SeedWordsWarningView",
            View::SeedWords { .. } => "SeedWordsView",
            View::Settings { .. } => "SettingsMenuView",
            View::SettingValue { .. } => "SettingsEntryUpdateSelectionView",
            View::Version { .. } => "VersionView",
            View::Tools { .. } => "ToolsMenuView",
            View::Warning { .. } => "WarningView",
            View::NotImplemented { .. } => "NotYetImplementedView",
            View::Error { .. } => "ErrorView",
            View::Scan { .. } => "ScanView",
            View::XpubDetails { .. } => "SeedExportXpubDetailsView",
        }
    }

    /// The name of the state, for the console (`"state"` of a snapshot).
    pub fn state(&self) -> &'static str {
        match self {
            View::Home { .. } => "home",
            View::PowerOptions { .. } => "power.options",
            View::PowerOff => "power.off",
            View::SeedsMenu { .. } => "seeds.menu",
            View::LoadSeed { .. } => "seed.load",
            View::SeedOptions { .. } => "seed.options",
            View::DiscardSeed { .. } => "seed.discard",
            View::MnemonicEntry { .. } => "seed.mnemonic.entry",
            View::MnemonicInvalid { .. } => "seed.mnemonic.invalid",
            View::FinalizeSeed { .. } => "seed.finalize",
            View::Passphrase { .. } => "seed.passphrase",
            View::PassphraseExit { .. } => "seed.passphrase.exit",
            View::ReviewPassphrase { .. } => "seed.passphrase.review",
            View::BackupMenu { .. } => "seed.backup",
            View::SeedWordsWarning { .. } => "seed.words.warning",
            View::SeedWords { .. } => "seed.words",
            View::Settings { .. } => "settings",
            View::SettingValue { .. } => "settings.entry",
            View::Version { .. } => "settings.version",
            View::Tools { .. } => "tools",
            View::Warning { .. } => "warning",
            View::NotImplemented { .. } => "not_implemented",
            View::Error { .. } => "error",
            View::Scan { .. } => "scan",
            View::XpubDetails { .. } => "seed.xpub.details",
        }
    }
}
