//! The screens of the frontend as one enum with the state of each in it: every screen a
//! loop of the upstream draws (`Menu.run_loop`, `Page.prompt`, `Page.capture_from_keypad`,
//! `MnemonicEditor.edit`, ...), and the frames of the way the upstream's call stack holds a
//! flow (`Login._load_key_from_words` driving the keypad, the prompts and the editor). A
//! frame that is not a screen of its own is *transparent*: when it comes to the top, it
//! pushes the screen that comes next ([`crate::Ui::step`]); what the screen it pushed
//! returned is given to it ([`crate::Ui::resume`]).
//!
//! The labels are the upstream's, in its language (English): what is mirrored is what the
//! user reads (`docs/krux.md`, "A mirror, not a fork").

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use specte_model::input::Key;
use zeroize::Zeroizing;

use crate::nav::{Keypad, MenuNav};
use crate::theme as t;

/// Where the user goes after an input on a screen.
#[derive(Clone)]
pub enum Nav {
    /// The screen stays: the cursor moved, the answer turned, or nothing happened.
    Stay,
    /// The next screen, the one on top of the way back.
    To(View),
    /// The next screen in place of this one: this one is not kept.
    Replace(View),
    /// The screen is over: it returns what the user did to the frame under it.
    Return(Outcome),
    /// The flow ends here: the screen comes up with nothing behind it (`MENU_EXIT` to
    /// `login`, `clear_history`).
    ClearTo(View),
}

/// `Zeroizing<String>` by another name, for an enum that derives `PartialEq`.
pub type Secret = Zeroizing<String>;

/// What a screen returns to the frame under it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Outcome {
    /// A prompt ended: which one, and whether it said Yes.
    Prompt(PromptPurpose, bool),
    /// The keypad said Go, or the one word it matched: its buffer. The letters are the
    /// user's; the one who reads them wipes them when done.
    Buffer(Secret),
    /// A keypad said Esc, a menu said Back, a screen ended: the way it was on is left.
    Esc,
    /// The editor said Go: the mnemonic, whole.
    Mnemonic(Secret),
    /// The editor said Esc: nothing.
    Nothing,
    /// The passphrase flow said Yes to its passphrase.
    Passphrase(Secret),
    /// The menu of a QR code said "Return to QR Viewer": the code stays.
    QrShown,
    /// The menu of a QR code said "Toggle Brightness": the code turns it.
    QrToggled,
}

/// Why a prompt is up: what its answer does on the frame under it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum PromptPurpose {
    /// "Proceed?" under "Enter each word of your BIP39 mnemonic." (`_load_key_from_keypad`).
    WordsProceed,
    /// "n.\n\nword\n\n": whether the word typed is kept.
    ConfirmWord(usize, String),
    /// "Done?" after the twelfth word.
    DoneWords,
    /// "Are you sure?" from Esc on a keypad (`Page.esc_prompt`).
    EscCapture,
    /// "Are you sure?" from Esc on the editor (`MnemonicEditor.edit`).
    EscEditor,
    /// "Are you sure?" from Back on the wallet's information (`Login._load_key_from_words`).
    WalletInfoBack,
    /// "Are you sure?" of "Reboot" (`Home.shutdown`).
    Reboot,
    /// "Are you sure?" of "Shutdown" (`Page.shutdown`), from the disclaimer or anywhere.
    Shutdown,
    /// "Restore factory settings and reboot?" (`SettingsPage.restore_settings`).
    FactorySettings,
    /// "Add or change wallet passphrase?" under the Wallet menu (`Home.passphrase`,
    /// home.py:89-94).
    WalletPassphrase,
}

/// A prompt for Yes or No (`Page.prompt`), with the text of the screen above it where one
/// is (`_load_key_from_keypad` draws the title, then the prompt).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Prompt {
    pub text: String,
    pub header: Option<String>,
    /// the answer selected: Yes unless turned
    pub answer: bool,
    /// the answer was turned at the input before the screen was drawn: the loop of the
    /// prompt erased the area of Yes and No first (`Page.prompt`)
    pub toggled: bool,
    /// an input came to the prompt before: the loop of the prompt draws Yes and No alone
    /// from then on, the text above staying as it was drawn
    pub redrawn: bool,
    pub purpose: PromptPurpose,
}

/// A screen with a text and nothing to choose: any button ends it (`wait_for_button`).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Notice {
    pub text: String,
    pub kind: NoticeKind,
    /// when the message is over, in nanoseconds of the device: a message the upstream
    /// flashes for a while and goes on from (`Page.flash_text`) is over at its duration;
    /// None where a button ends it
    pub until: Option<u64>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum NoticeKind {
    /// "Loading…" (`Login._load_key_from_words`): drawn, and the Home menu over it at once
    Loading,
    /// "Checking for SD card…" (`SettingsPage._settings_exit_check`): drawn, and the
    /// message about the card over it at once
    CheckingSd,
    /// `Page.flash_text`: on the panel for its duration, then the flow goes on
    Flash,
    /// The text of the About page, before its QR (`Disclaimer.show`, not acknowledging).
    AboutText,
}

/// The capture of a word or a passphrase on the keypad (`Page.capture_from_keypad`).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Capture {
    /// "Word 1", "Passphrase"...
    pub title: String,
    /// the keys typed so far; wiped when the screen goes
    pub buffer: Secret,
    pub pad: Keypad,
    /// whether Esc asks first (`esc_prompt`)
    pub esc_prompt: bool,
    /// the buffer autocompletes to the one word it matches (`autocomplete_fn`)
    pub autocomplete: bool,
    /// the words the autocomplete takes from: the whole list, or the final words of a new
    /// mnemonic (`alt_wordlist`)
    pub final_words: Option<Vec<&'static str>>,
    /// the header shows "« swipe »" instead of its title at this draw: the More key was
    /// pressed and no swipe was made yet (`capture_from_keypad`, `show_swipe_hint`)
    pub hint: bool,
    /// no swipe was made in this capture (`swipe_has_not_been_used`)
    pub swipe_unused: bool,
}

/// The review of the words before the wallet is made (`MnemonicEditor.edit`).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Editor {
    pub words: Vec<String>,
    /// the cursor: a word, 24 (Esc) or 25 (Go) (`GO_INDEX`, `ESC_INDEX`)
    pub button_index: usize,
    /// the checksum of the words verifies (`valid_checksum`)
    pub valid: bool,
    pub new: bool,
    /// the fingerprint the header shows where the checksum verifies
    /// (`Key.extract_fingerprint(mnemonic)`), empty where it does not
    pub fingerprint: String,
    /// the words as the editor was opened on them (`initial_mnemonic`): one changed
    /// since is drawn in the highlight colour
    pub initial: Vec<String>,
}

/// The information of the key and the menu under it (`Login._wallet_info_menu`): the lines
/// of the box, the fingerprint and the network drawn over it, and the menu.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct WalletInfo {
    /// the lines of the box: the network, the policy, the derivation, the passphrase
    pub info: Vec<String>,
    /// the fingerprint as the screen writes it: "⊚ 73c5480d"
    pub fingerprint: String,
    pub network: String,
    /// "Load Wallet", "Passphrase", "Customize", "< Back"; or "Continue", "Wallet Options",
    /// "< Back" for a new mnemonic
    pub new: bool,
    /// the menu under the box: `offset` is the box's height
    pub nav: MenuNav,
    /// the cursor moved under the box since the screen was drawn: the loop of the menu
    /// redraws the menu alone (`Menu.run_loop`, the area under `menu_offset`), and the box
    /// above stays as it was
    pub partial: bool,
}

/// The review of a passphrase (`PassphraseEditor.load_passphrase_menu`): the fingerprint,
/// the count and the text, and the prompt under them.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PassphraseReview {
    pub fingerprint: String,
    pub passphrase: Secret,
    /// the answer selected: Yes unless turned
    pub answer: bool,
}

/// How a QR code screen goes on.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum QrStyle {
    /// `Page.display_qr_codes` (the About page's code, the mnemonic as plaintext): the title
    /// under the code at the QR offset of the display, the hint of the brightness between
    /// the text and the bottom line, and PROCEED ends the screen with the buttons asleep.
    Page,
    /// `SeedQRView.display_qr`: the title a padding lower, every turn drawing the code and
    /// the title anew; PAGE turns the brightness; PROCEED opens the menu of the QR
    /// (`Menu::QrExport`), which ends the screen.
    Seed,
}

/// A QR code shown: its title, its payload and its brightness.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct QrCode {
    /// the text under the code (`display_qr_codes`' title), broken in lines there
    pub title: String,
    /// the prefix up to ":" of a line is drawn in the highlight colour
    /// (`highlight_prefix` of the About page)
    pub highlight: bool,
    /// an input came to the code before: the loop draws the code alone from then on
    pub redrawn: bool,
    pub data: Vec<u8>,
    /// the foreground of the code: the dark theme's `None`, white or dark grey
    pub white: Option<bool>,
    pub style: QrStyle,
    /// the words of the title are drawn again, one in two, in the highlight colour
    /// (`_qr_highlight_addr`: the QR of an address)
    pub address: bool,
    /// `transcript_tools`: the title says a swipe changes the mode, and PAGE and its
    /// long press would go to a mode of transcription, which is not built here
    pub tools: bool,
}

impl QrCode {
    /// The code the About page and a mnemonic as plaintext show (`Page.display_qr_codes`).
    pub fn page(title: String, data: Vec<u8>, highlight: bool) -> QrCode {
        QrCode { title, highlight, redrawn: false, data, white: None, style: QrStyle::Page, address: false, tools: false }
    }

    /// The code a key, an address or a SeedQR shows (`SeedQRView(ctx, data, title)` then
    /// `display_qr`).
    pub fn seed(title: String, data: Vec<u8>) -> QrCode {
        QrCode { title, highlight: false, redrawn: false, data, white: None, style: QrStyle::Seed, address: false, tools: false }
    }

    /// The brightness one turn further (`toggle_brightness`: none, white, dark grey).
    pub fn toggle(&mut self) {
        self.white = match self.white {
            Some(true) => Some(false),
            Some(false) => None,
            None => Some(true),
        };
    }
}

/// A screen that says a way is not built in this frontend, and waits for a button: the way
/// (the item of the menu) and why.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct NotBuilt {
    pub what: String,
    pub detail: String,
}

impl View {
    /// The screen that says a way is not built, and waits for a button.
    pub fn not_built(what: &str, detail: &str) -> View {
        View::NotBuilt { what: NotBuilt { what: what.to_string(), detail: detail.to_string() } }
    }

    /// A keypad for the word `n` of a mnemonic, or for the word `n` under the editor
    /// (`_load_key_from_keypad`, `MnemonicEditor.edit_word`): over the whole list, or over
    /// the final words of a new mnemonic.
    pub fn capture_word(n: usize) -> View {
        View::Capture {
            capture: Capture {
                title: format!("Word {n}"),
                buffer: Zeroizing::new(String::new()),
                pad: Keypad::new(&[crate::nav::LETTERS], Some(crate::nav::possible_letters(""))),
                esc_prompt: true,
                autocomplete: true,
                final_words: None,
                hint: false,
                swipe_unused: true,
            },
        }
    }

    /// A keypad for a passphrase, over its four keysets (`PassphraseEditor._load_passphrase`).
    pub fn capture_passphrase() -> View {
        View::Capture {
            capture: Capture {
                title: "Passphrase".to_string(),
                buffer: Zeroizing::new(String::new()),
                pad: Keypad::new(&crate::nav::PASSPHRASE_KEYSETS, None),
                esc_prompt: true,
                autocomplete: false,
                final_words: None,
                hint: false,
                swipe_unused: true,
            },
        }
    }

    /// The review of the words before the wallet is made (`MnemonicEditor(mnemonic).edit()`).
    pub fn editor(words: &[String], fingerprint: &str) -> View {
        View::Editor {
            editor: Editor {
                words: words.to_vec(),
                button_index: 25,
                valid: !fingerprint.is_empty(),
                new: false,
                fingerprint: fingerprint.to_string(),
                initial: words.to_vec(),
            },
        }
    }
}

/// The category screen of a setting (`SettingsPage.category_setting`): its title, its
/// values, the one chosen.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SettingValue {
    pub title: String,
    /// the values as the screen shows them
    pub values: Vec<&'static str>,
    pub index: usize,
    pub kind: SettingKind,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SettingKind {
    Network,
    PolicyType,
    ScriptType,
}

/// The public key of the account as text, with the menu under it (`PubkeyView._pub_key_text`).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PubKeyText {
    /// the lines of the box: the derivation, a blank line, the key
    pub info: Vec<String>,
    pub fingerprint: String,
    pub nav: MenuNav,
    /// the box of the information stands on the panel: once it is drawn, a press in the
    /// menu redraws the menu's area alone (`Menu.run_loop` under the box), never the box
    pub redrawn: bool,
}

/// The addresses of a page of the list (`Addresses.list_address_type`).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Addresses {
    /// 0: receive, 1: change
    pub branch: u32,
    /// the index of the first address of the page
    pub first: u32,
    pub addresses: Vec<String>,
}

/// The flow of the entry of a mnemonic by words (`MnemonicLoader._load_key_from_keypad`
/// and `Login._load_key_from_words`): a frame without a screen, driving the prompt, the
/// keypad, the editor and the wallet's information.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct WordsEntry {
    /// the words confirmed so far
    pub words: Vec<String>,
    pub stage: WordsStage,
    /// whether "Done?" was asked after the twelfth word
    pub asked_done: bool,
    /// the passphrase chosen for the key, None while none was
    pub passphrase: Option<Secret>,
    /// the words of the mnemonic whole, once the editor said Go
    pub mnemonic: Option<Secret>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum WordsStage {
    /// the title and "Proceed?" first
    Proceed,
    /// a word at a time
    Entering,
    /// the review of the words
    Editor,
    /// the wallet's information
    WalletInfo,
}

/// The passphrase of a key (`PassphraseEditor`): a frame without a screen, from its menu to
/// its review; its result goes to the frame that asked for it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PassphraseFlow {
    /// the words the fingerprint is read with
    pub mnemonic: Secret,
    /// the passphrase typed, once typed
    pub typed: Option<Secret>,
}

/// The screens, and the frames of a flow.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum View {
    /// The disclaimer of the boot, a page at a time (`Disclaimer.show(acknowledge=True)`).
    Disclaimer { page: usize },
    /// "I understand" / "Shutdown" under the warning (`Disclaimer._acknowledge`).
    DisclaimerAck { nav: MenuNav },
    /// A prompt for Yes or No.
    Prompt { prompt: Prompt },
    /// A text and any button ends it.
    Notice { notice: Notice },
    /// The entry of a word or a passphrase on the keypad.
    Capture { capture: Capture },
    /// The review of the words.
    Editor { editor: Editor },
    /// The information of a key and its menu.
    WalletInfo { info: WalletInfo },
    /// The passphrase review and its prompt.
    PassphraseReview { review: PassphraseReview },
    /// A QR code.
    QrCode { qr: QrCode },
    /// A way this frontend does not build; says so, and waits.
    NotBuilt { what: NotBuilt },
    /// "Rebooting…" or "Shutting down…": the end of the device until it starts over.
    PowerOff { text: String },
    /// A menu of the upstream: its items are read from [`crate::menus`] by kind.
    Menu { kind: MenuKind, nav: MenuNav },
    /// The addresses of a page of the list, and the menu over them.
    AddressList { list: Addresses, nav: MenuNav },
    /// The category screen of a setting.
    SettingValue { setting: SettingValue },
    /// The public key as text, with its menu.
    PubKeyText { info: PubKeyText },
    /// The capture of a QR code (`QRCodeCapture.qr_capture_loop`): the camera's frames
    /// come here.
    QrCapture { title: String },
    /// The entry of a mnemonic by words.
    WordsEntry { entry: WordsEntry },
    /// The passphrase of a key.
    PassphraseFlow { flow: PassphraseFlow },
}

/// The menu a `View::Menu` shows, by the name [`crate::menus::Menu::state`] gives it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct MenuKind(pub &'static str);

impl View {
    /// Whether the view is a screen of its own; a frame that is not one pushes the screen
    /// that comes next ([`crate::Ui::step`]).
    pub fn is_screen(&self) -> bool {
        match self {
            View::WordsEntry { .. } | View::PassphraseFlow { .. } => false,
            // a message drawn on the way to the next screen is no screen
            View::Notice { notice } => !matches!(notice.kind, NoticeKind::Loading | NoticeKind::CheckingSd),
            _ => true,
        }
    }

    /// The name of the screen: the upstream's page and method.
    pub fn name(&self) -> &'static str {
        match self {
            View::Disclaimer { .. } => "Disclaimer.show",
            View::DisclaimerAck { .. } => "Disclaimer._acknowledge",
            View::Prompt { .. } => "Page.prompt",
            View::Notice { notice } => match notice.kind {
                NoticeKind::Loading => "Login._load_key_from_words",
                NoticeKind::CheckingSd => "SettingsPage._settings_exit_check",
                NoticeKind::Flash => "Page.flash_text",
                NoticeKind::AboutText => "Disclaimer.show",
            },
            View::Capture { capture } if capture.autocomplete => "MnemonicLoader._load_key_from_keypad",
            View::Capture { .. } => "PassphraseEditor._load_passphrase",
            View::Editor { .. } => "MnemonicEditor.edit",
            View::WalletInfo { .. } => "Login._wallet_info_menu",
            View::PassphraseReview { .. } => "PassphraseEditor.load_passphrase_menu",
            View::QrCode { .. } => "SeedQRView.display_qr",
            View::NotBuilt { .. } => "specte-krux: not built",
            View::PowerOff { text } if text == "Shutting down…" => "Page.shutdown",
            View::PowerOff { .. } => "Home.shutdown",
            View::Menu { .. } => "Menu.run_loop",
            View::AddressList { .. } => "Addresses.list_address_type",
            View::SettingValue { .. } => "SettingsPage.category_setting",
            View::PubKeyText { .. } => "PubkeyView._pub_key_text",
            View::QrCapture { .. } => "QRCodeCapture.qr_capture_loop",
            View::WordsEntry { .. } => "MnemonicLoader._load_key_from_keypad",
            View::PassphraseFlow { .. } => "PassphraseEditor.load_passphrase_menu",
        }
    }

    /// Where in the application the screen is, for the console's `state`.
    pub fn state(&self) -> &'static str {
        match self {
            View::Disclaimer { .. } => "boot.disclaimer",
            View::DisclaimerAck { .. } => crate::menus::Menu::DisclaimerAck.state(),
            View::Prompt { prompt } => match prompt.purpose {
                PromptPurpose::WordsProceed => "load.words.proceed",
                PromptPurpose::ConfirmWord(_, _) => "load.words.confirm",
                PromptPurpose::DoneWords => "load.words.done",
                PromptPurpose::EscCapture => "esc",
                PromptPurpose::EscEditor => "mnemonic.editor.esc",
                PromptPurpose::WalletInfoBack => "login.wallet_info.back",
                PromptPurpose::Reboot => "home.reboot",
                PromptPurpose::Shutdown => "shutdown",
                PromptPurpose::FactorySettings => "settings.factory",
                PromptPurpose::WalletPassphrase => "wallet.passphrase.ask",
            },
            View::Notice { notice } => match notice.kind {
                NoticeKind::Loading => "loading",
                NoticeKind::CheckingSd => "settings.exit.check_sd",
                NoticeKind::Flash => "flash",
                NoticeKind::AboutText => "about.text",
            },
            View::Capture { capture } if capture.autocomplete => "mnemonic.word.entry",
            View::Capture { .. } => "passphrase.entry",
            View::Editor { .. } => "mnemonic.editor",
            View::WalletInfo { info } => if info.new { "login.wallet_info.new" } else { "login.wallet_info" },
            View::PassphraseReview { .. } => "passphrase.review",
            View::QrCode { .. } => "qr",
            View::NotBuilt { .. } => "not_built",
            View::PowerOff { .. } => "power.off",
            View::Menu { kind, .. } => kind.0,
            View::AddressList { .. } => "addresses.list",
            View::SettingValue { .. } => "settings.value",
            View::PubKeyText { .. } => "pubkey.text",
            View::QrCapture { .. } => "qr.capture",
            View::WordsEntry { .. } => "load.words",
            View::PassphraseFlow { .. } => "passphrase",
        }
    }

    /// The menu rows the screen draws, and their index: what a tap on a row chooses.
    pub fn row_count(&self) -> usize {
        match self {
            View::Menu { kind, .. } => crate::menus::row_count_of(kind.0),
            View::DisclaimerAck { .. } => 2,
            View::WalletInfo { info, .. } => if info.new { 3 } else { 4 },
            View::AddressList { list, .. } => list.addresses.len() + 2,
            View::PubKeyText { .. } => 2,
            View::Prompt { .. } => 2,
            View::Editor { editor, .. } => if editor.words.len() == 12 { 14 } else { 26 },
            View::SettingValue { .. } => 3,
            _ => 0,
        }
    }

    /// A tap on the row `at` of the screen, before the click: the cursor goes there.
    pub fn select(&mut self, at: usize) {
        match self {
            View::DisclaimerAck { nav } | View::Menu { nav, .. } | View::AddressList { nav, .. } => {
                nav.selected = at.min(nav.view.max.saturating_sub(1));
            }
            View::WalletInfo { info } => info.nav.selected = at.min(if info.new { 2 } else { 3 }),
            View::PubKeyText { info } => info.nav.selected = at.min(1),
            // a row of the panel: the words, then Esc and Go wherever they stand among the words
            // of a twelve word mnemonic; the regions of Esc and Go pass their own index (24, 25),
            // as the buttons do
            View::Editor { editor } => editor.button_index = if at >= 24 || at < editor.words.len() { at } else if at == editor.words.len() { 24 } else { 25 },
            View::Prompt { prompt } => prompt.answer = at == 1,
            View::PassphraseReview { review } => review.answer = at == 1,
            _ => {}
        }
    }
}

/// The three buttons of the device as the upstream names them (`BUTTON_ENTER`, `BUTTON_PAGE`,
/// `BUTTON_PAGE_PREV`, input.py:18-20), in the vocabulary of the device.
pub const ENTER: Key = Key::Press;
pub const PAGE: Key = Key::Key1;
pub const PAGE_PREV: Key = Key::Key2;
/// The long presses: `SWIPE_LEFT`, `FAST_FORWARD`, `FAST_BACKWARD` (input.py:24-29).
pub const LONG_ENTER: Key = Key::PressLong;
pub const LONG_PAGE: Key = Key::Key1Long;
pub const LONG_PAGE_PREV: Key = Key::Key2Long;

/// The button of the device a key is, or None where it is none of the three (a joystick
/// direction: the device has no such button).
pub fn button(key: Key) -> Option<Key> {
    match key {
        Key::Press | Key::Key1 | Key::Key2 | Key::PressLong | Key::Key1Long | Key::Key2Long => Some(key),
        _ => None,
    }
}

/// `View::wallet_info`: the menu under a box of `lines` lines and the padding.
pub fn wallet_info(new: bool, lines: usize) -> WalletInfo {
    let height = lines as i64 * t::FONT_HEIGHT + t::DEFAULT_PADDING;
    WalletInfo {
        info: Vec::new(),
        fingerprint: String::new(),
        network: String::new(),
        new,
        nav: MenuNav::new(MenuNav::max_lines_below(height, if new { 3 } else { 4 }, false)),
        partial: false,
    }
}
