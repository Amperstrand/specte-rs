//! The frontend as the device drives it: the pages of the upstream (src/krux/pages/*.py)
//! as frames of a stack — every screen a loop of the upstream, every flow the frames its
//! call stack holds — the key the device holds, and the settings it reads. The device gives
//! it a press of a button ([`Ui::key`]), a tap on the panel ([`Ui::tap`]), a frame of the
//! camera ([`Ui::scan`]) and the passing of time; it takes from it the screen to draw
//! ([`Ui::snapshot`], [`Ui::widgets`]).
//!
//! What the wallet knows comes through the `Crypto` seam and from nowhere else: the words
//! typed are read by the wallet core (`mnemonic_is_valid`, `load_mnemonic`), the fingerprint
//! and the public keys are its answers (`child_fingerprint`, `xpub_export`), and the
//! addresses are derived by it (`show_address`). The frontend keeps the words of a key in
//! its memory only as long as the key is loaded, wiped when it is let go of ([`zeroize`]),
//! and never says them to a snapshot: a snapshot carries what the user can read off the
//! panel and nothing typed in secret (the passphrase is a count of its characters; the
//! letters of a word being typed are the words that match them).
//!
//! The settings persist nothing: the upstream keeps them on its SD card or its flash, and
//! this frontend has neither (as the SeedSigner mode does not, D23): a setting changed
//! lasts until the device starts over, as the upstream's last with no card in the slot
//! ("Changes will last until shutdown").

use alloc::boxed::Box;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;
use core::cell::RefCell;

use specte_model::input::Key;
use specte_model::{Clock, Crypto, Snapshot};
use zeroize::Zeroizing;

use crate::menus::{by_state, Act, Item, Menu};
use crate::nav::{autocomplete, autocomplete_in, is_word, MenuNav};
use crate::theme as t;
use crate::view::{
    button, Addresses, Capture, Editor, MenuKind, Nav, Outcome, PassphraseFlow, PassphraseReview, Prompt, PromptPurpose, QrCode,
    Secret, SettingKind, SettingValue, View, WalletInfo, WordsEntry, WordsStage, ENTER, PAGE, PAGE_PREV,
};

/// What a tap on the panel does on a screen: the frontend lays a screen out and says what
/// each thing it drew is for ([`Ui::widgets`]); the device finds what a tap lands on and
/// hands it back as one of these.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Tap {
    /// The row at this index of the screen's rows: a menu item, Yes or No, a word of the
    /// editor, or a key of the settings pad (`0` is `<`, `2` is `>`).
    Choose(usize),
    /// The key of the keypad under the tap, by its index among the keys of the screen.
    Key(usize),
}

/// What became of a frame the camera read.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Scanned {
    /// The frame was taken; the screen says what it was.
    Taken,
    /// No scan is open.
    NoScan,
}

/// The policy of a wallet as the settings name it (`POLICY_TYPE_NAMES`, src/krux/key.py:66-70).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Policy {
    SingleSig,
    MultiSig,
    Miniscript,
}

impl Policy {
    pub const NAMES: [&'static str; 3] = ["Single-sig", "Multisig", "Miniscript"];

    pub fn at(index: usize) -> Policy {
        match index {
            0 => Policy::SingleSig,
            1 => Policy::MultiSig,
            _ => Policy::Miniscript,
        }
    }

    pub fn index(&self) -> usize {
        match self {
            Policy::SingleSig => 0,
            Policy::MultiSig => 1,
            Policy::Miniscript => 2,
        }
    }

    pub fn name(&self) -> &'static str {
        Self::NAMES[self.index()]
    }
}

/// The script type of a single-sig wallet as the settings name it (`SINGLESIG_SCRIPT_NAMES`,
/// src/krux/key.py:71-76), and the purpose of its derivation.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Script {
    Legacy,
    NestedSegwit,
    NativeSegwit,
    Taproot,
}

impl Script {
    pub const NAMES: [&'static str; 4] = ["Legacy - 44", "Nested Segwit - 49", "Native Segwit - 84", "Taproot - 86"];

    pub fn at(index: usize) -> Script {
        match index {
            0 => Script::Legacy,
            1 => Script::NestedSegwit,
            2 => Script::NativeSegwit,
            _ => Script::Taproot,
        }
    }

    pub fn index(&self) -> usize {
        match self {
            Script::Legacy => 0,
            Script::NestedSegwit => 1,
            Script::NativeSegwit => 2,
            Script::Taproot => 3,
        }
    }

    pub fn name(&self) -> &'static str {
        Self::NAMES[self.index()]
    }

    /// The purpose of its derivation (`SINGLESIG_SCRIPT_PURPOSE`).
    pub fn purpose(&self) -> u32 {
        match self {
            Script::Legacy => 44,
            Script::NestedSegwit => 49,
            Script::NativeSegwit => 84,
            Script::Taproot => 86,
        }
    }

    /// The script the legacy host names an address of this type by (`showaddr`); None where
    /// this build has none (taproot, D14).
    pub fn legacy_script(&self) -> Option<&'static str> {
        match self {
            Script::Legacy => Some("pkh"),
            Script::NestedSegwit => Some("sh-wpkh"),
            Script::NativeSegwit => Some("wpkh"),
            Script::Taproot => None,
        }
    }

    /// Whether the account key has a SLIP-132 version the public key menu lists
    /// (`PubkeyView.public_key`): the legacy has none.
    pub fn has_version(&self) -> bool {
        !matches!(self, Script::Legacy | Script::Taproot)
    }
}

/// The settings the frontend reads, in memory alone: the default wallet's
/// (`DefaultWallet`, src/krux/krux_settings.py:140-179), as the upstream's defaults.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Settings {
    /// "main" or "test" (`MAIN_TXT`, `TEST_TXT`): the network the wallet is made for.
    pub network: &'static str,
    pub policy: Policy,
    pub script: Script,
}

impl Default for Settings {
    fn default() -> Settings {
        Settings { network: "main", policy: Policy::SingleSig, script: Script::NativeSegwit }
    }
}

/// The key the device holds (`ctx.wallet.key`): the words, the passphrase, and what the
/// wallet says of them. The words and the passphrase are wiped when the key is let go of.
#[derive(Clone, Debug)]
pub struct Loaded {
    pub mnemonic: Secret,
    pub passphrase: Secret,
    /// the fingerprint of the first child of the master key, eight hex digits, as the
    /// upstream names a key (`Key.__init__`, key.py:181)
    pub fingerprint: String,
    pub network: &'static str,
    pub script: Script,
    /// the derivation of its account: "m/84'/0'/0'"
    pub derivation: String,
}

/// The texts of the upstream, as its `en` says them.
pub mod text {
    pub const ARE_YOU_SURE: &str = "Are you sure?";
    pub const PROCEED: &str = "Proceed?";
    pub const LOADING: &str = "Loading…";
    pub const DONE: &str = "Done?";
    pub const ENTER_WORDS: &str = "Enter each word of your BIP39 mnemonic.";
    pub const REBOOTING: &str = "Rebooting…";
    pub const SHUTTING_DOWN: &str = "Shutting down…";
    pub const DISCLAIMER_1: &str =
        "Krux is a research and development project, made by nerds building tools for their own interests, open to the world.";
    pub const DISCLAIMER_2: &str = "Innovative features may have undiscovered flaws that endanger funds.";
    pub const OWN_RISK: &str = "Use it at your own risk.";
    pub const CHECKING_SD: &str = "Checking for SD card…";
    pub const SD_NOT_DETECTED: &str = "SD card not detected.\n\nChanges will last until shutdown.";
    pub const NO_PASSPHRASE: &str = "No Passphrase";
    pub const PASSPHRASE: &str = "Passphrase";
    pub const BIP39_MNEMONIC: &str = "BIP39 Mnemonic";
    pub const MENU_SYMBOL: &str = "···";
    pub const RESTORE: &str = "Restore factory settings and reboot?";
}

pub struct Ui {
    crypto: Box<dyn Crypto>,
    /// the clock, behind a cell: the device asks the time of a screen it only borrows
    clock: RefCell<Box<dyn Clock>>,
    /// what the way drew before the screen that is up, since the input: the messages the
    /// upstream draws on its way to a screen ("Loading…", "Checking for SD card…"). It is
    /// part of the record of the screen, as the record of the reference is everything drawn
    /// since the last clear.
    preamble: RefCell<Vec<crate::layout::Draw>>,
    width: i64,
    height: i64,
    /// the frames of the way: the screen up at the end, the flows under it
    stack: Vec<View>,
    /// the key in the memory of the device, once a wallet is loaded
    wallet: Option<Loaded>,
    pub settings: Settings,
    /// whether the buttons act (`Input.buttons_active`): on a device with a touch they start
    /// inactive, and the first press of a button only wakes them (`ACTIVATING_BUTTONS`)
    buttons_active: bool,
    /// whether the disclaimer was acknowledged in this session
    acknowledged: bool,
    /// the layout of the screen that is up: what a tap on each thing drawn does, as the
    /// last layout said ([`Ui::widgets`]); behind a cell for the same reason
    taps: RefCell<Vec<(crate::layout::Thing, Tap)>>,
}

impl Ui {
    /// The frontend on a panel of `width` by `height`, with the wallet behind `crypto`, the
    /// clock `clock`, starting at its disclaimer, as the device does with no acknowledgment
    /// stored (the frontend has no storage). `network` is the device's own setting: the
    /// Krux frontend reads its own (the default wallet's), as the upstream does.
    pub fn new(crypto: Box<dyn Crypto>, clock: Box<dyn Clock>, _network: &str, width: i64, height: i64) -> Ui {
        Ui {
            crypto,
            clock: RefCell::new(clock),
            preamble: RefCell::new(Vec::new()),
            width,
            height,
            stack: vec![View::Disclaimer { page: 0 }],
            wallet: None,
            settings: Settings::default(),
            buttons_active: false,
            acknowledged: false,
            taps: RefCell::new(Vec::new()),
        }
    }

    /// The frontend starting at its Login menu, the disclaimer acknowledged before, as the
    /// upstream's own screenshot campaign starts it (`generate-device-screenshots.sh`). The
    /// buttons start inactive all the same: the device has a touch.
    pub fn acknowledged(mut self) -> Ui {
        self.acknowledged = true;
        self.stack = vec![Ui::menu(Menu::Login)];
        self
    }

    /// A menu of the upstream, its window as large as the panel shows.
    pub fn menu(which: Menu) -> View {
        let rows = which.items(false).len();
        // no item of a menu of the upstream wraps on the Amigo's 25 columns
        let any_wraps = false;
        View::Menu { kind: MenuKind(which.state()), nav: MenuNav::new(MenuNav::max_lines(rows, any_wraps)) }
    }

    pub fn width(&self) -> i64 {
        self.width
    }

    pub fn height(&self) -> i64 {
        self.height
    }

    pub fn now_ns(&self) -> u64 {
        self.clock.borrow_mut().now_ns()
    }

    /// The screen that is up.
    pub fn view(&self) -> &View {
        self.stack.last().expect("a screen is always up")
    }

    /// The screens on the way back.
    pub fn depth(&self) -> usize {
        self.stack.len()
    }

    /// The key in the memory of the device, where one is loaded.
    pub fn wallet(&self) -> Option<&Loaded> {
        self.wallet.as_ref()
    }

    /// Whether a wallet is loaded (`ctx.is_logged_in`).
    pub fn is_logged_in(&self) -> bool {
        self.wallet.is_some()
    }

    /// Whether the buttons act (the touch turns them off; the next press turns them on).
    pub fn buttons_active(&self) -> bool {
        self.buttons_active
    }

    /// Whether the disclaimer was acknowledged in this session.
    pub fn is_acknowledged(&self) -> bool {
        self.acknowledged
    }

    /// The network the settings of the wallet are made for, as the device names it.
    pub fn network(&self) -> &'static str {
        self.settings.network
    }

    /// The device starts over: the key is let go of, the settings are the defaults again,
    /// and the disclaimer is up.
    pub fn start_over(&mut self) {
        self.unload();
        self.settings = Settings::default();
        self.buttons_active = false;
        self.acknowledged = false;
        self.stack.clear();
        self.stack.push(View::Disclaimer { page: 0 });
    }

    /// Lets the wallet go of the key and wipes the words.
    fn unload(&mut self) {
        self.crypto.unload();
        // the words and the passphrase are wiped as the key is let go of (`Zeroizing`)
        self.wallet = None;
    }

    /// The items of the menu that is up, as the upstream lists them for this device.
    pub fn menu_items(&self, kind: MenuKind) -> Vec<Item> {
        by_state(kind.0).map_or_else(Vec::new, |m| m.items(self.wallet.is_some()))
    }

    /// Where the rows of a menu start and whether the status bar is drawn over them
    /// (`Menu.__init__`): the bar of the wallet loaded, or the padding of the panel where
    /// the menu disables it (no wallet, no battery) or has a box of its own above.
    pub fn menu_offset(&self, _kind: MenuKind) -> MenuOffset {
        if self.wallet.is_some() {
            MenuOffset { rows: t::STATUS_BAR_HEIGHT, bar: Some(t::STATUS_BAR_HEIGHT) }
        } else {
            MenuOffset { rows: t::DEFAULT_PADDING, bar: None }
        }
    }

    /// The rows of a page of the address list (`Addresses.list_address_type`): the addresses
    /// as the screen fits them, then the range of the next page, then "< Back".
    pub fn address_rows(&self, list: &Addresses) -> Vec<String> {
        let max = Self::max_addresses();
        let mut rows: Vec<String> = list
            .addresses
            .iter()
            .enumerate()
            .map(|(i, a)| crate::format::fit_to_line(a, &format!("{}\u{2009}", list.first as usize + i), 3))
            .collect();
        rows.push(format!(
            "{}…{}",
            list.first as usize + list.addresses.len(),
            list.first as usize + list.addresses.len() + max - 1
        ));
        rows.push("< Back".to_string());
        rows
    }

    /// How many addresses a page of the list holds (`max_addresses = max_menu_lines() - 3`).
    pub fn max_addresses() -> usize {
        MenuNav::max_lines(1, false) - 3
    }

    /// The words the editor shows, as the mnemonic is read.
    pub fn editor_words(&self) -> Vec<String> {
        match self.view() {
            View::Editor { editor } => editor.words.clone(),
            _ => Vec::new(),
        }
    }

    // ------------------------------------------------------------------ inputs

    /// A press of a button of the device. `false` where the frontend does not know the button.
    pub fn key(&mut self, key: Key) -> bool {
        let Some(key) = button(key) else {
            return false;
        };
        if !self.buttons_active {
            // The first press of a button after the touch only wakes the buttons
            // (`_handle_button_press`, input.py:279-281): the upstream answers the screen
            // with `ACTIVATING_BUTTONS`, a button no screen knows, which the screens that
            // take any button take all the same (`Disclaimer.show`, `wait_for_button`), and
            // the others do not. It is `Up` here: a button of no Krux screen.
            self.buttons_active = true;
            if !key.is_long() {
                self.input(Ok(Key::Up));
                return true;
            }
        }
        self.input(Ok(key));
        true
    }

    /// A tap on the panel, on the thing the device found under it.
    pub fn tap(&mut self, tap: Tap) -> bool {
        self.buttons_active = false;
        self.input(Err(tap));
        true
    }

    /// One input event: a button (`Ok`) or a tap (`Err`). The event is taken by the screen
    /// that is up, once; after that the frames push, replace and return among themselves
    /// until a screen is up again, and a frame that is not a screen pushes the screen that
    /// comes next ([`Ui::step`]).
    fn input(&mut self, event: Result<Key, Tap>) {
        self.preamble.borrow_mut().clear();
        self.drive(Some(event));
        self.expire();
    }

    /// The messages of a moment that are over: the upstream went on from them when their
    /// duration passed, and so does the device; what they drew is gone before the screen
    /// that follows, as on the upstream (`flash_text` ends with a clear).
    fn expire(&mut self) {
        loop {
            let Some(top) = self.stack.pop() else {
                self.stack.push(Ui::menu(Menu::Login));
                return;
            };
            let over = match &top {
                View::Notice { notice } => notice.until.is_some_and(|until| self.now_ns() >= until),
                _ => false,
            };
            if !over {
                self.stack.push(top);
                return;
            }
            let View::Notice { notice } = &top else { unreachable!() };
            let text = notice.text.clone();
            let mut preamble = self.preamble.borrow_mut();
            preamble.push(crate::layout::Draw::Clear);
            let x = (self.width - text.chars().count() as i64 * t::FONT_WIDTH) / 2;
            preamble.push(crate::layout::Draw::Text { x, y: (self.height - t::FONT_HEIGHT) / 2, text });
            preamble.push(crate::layout::Draw::Clear);
            drop(preamble);
            // the message ends as a button would end it: the frame under goes on, and the
            // screens it pushes are driven to the one that is up
            if !self.settle(Nav::Return(Outcome::Esc), top) {
                self.drive(None);
            }
        }
    }

    fn drive(&mut self, event: Option<Result<Key, Tap>>) {
        let mut event = event;
        let mut guard = 0;
        loop {
            guard += 1;
            if guard > 128 {
                // a flow that cannot end: the device is where a person would find it
                self.stack.clear();
                self.stack.push(if self.wallet.is_some() { Ui::menu(Menu::Home) } else { Ui::menu(Menu::Login) });
                return;
            }
            let Some(mut top) = self.stack.pop() else {
                self.stack.push(Ui::menu(Menu::Login));
                return;
            };
            let nav = if !top.is_screen() {
                match self.step(&mut top) {
                    Some(next) => {
                        self.stack.push(top);
                        self.stack.push(next);
                        continue;
                    }
                    None => {
                        // the flow is over and nothing is under it: the device is home
                        self.stack.clear();
                        self.stack.push(if self.wallet.is_some() { Ui::menu(Menu::Home) } else { Ui::menu(Menu::Login) });
                        return;
                    }
                }
            } else if let Some(event) = event.take() {
                match event {
                    Ok(key) => self.run(&mut top, key),
                    Err(tap) => self.run_tap(&mut top, tap),
                }
            } else {
                // the event was taken and a screen is up: the way has settled
                self.stack.push(top);
                return;
            };
            if !self.settle(nav, top) {
                return;
            }
        }
    }

    /// Follows where a screen said to go, `top` being the screen that said it. `false` when
    /// the way has settled (a screen is up and nothing is left to do); `true` to go on: a
    /// flow is on top, or a screen returned to the frame under it.
    fn settle(&mut self, nav: Nav, top: View) -> bool {
        match nav {
            Nav::Stay => {
                // a flow on top pushes its screen at once; a screen stays
                let screen = top.is_screen();
                self.stack.push(top);
                !screen
            }
            Nav::To(next) => {
                let screen = next.is_screen();
                self.stack.push(top);
                self.stack.push(next);
                !screen
            }
            Nav::Replace(next) => {
                let screen = next.is_screen();
                self.stack.push(next);
                !screen
            }
            Nav::ClearTo(next) => {
                self.stack.clear();
                self.stack.push(next);
                false
            }
            Nav::Return(outcome) => {
                // the frame under it takes the outcome, and may hand an outcome on itself
                let mut child = top;
                let mut outcome = outcome;
                loop {
                    let Some(mut under) = self.stack.pop() else {
                        self.stack.push(Ui::menu(Menu::Login));
                        return false;
                    };
                    match self.resume(&mut under, &child, outcome) {
                        Nav::Return(handed) => {
                            child = under;
                            outcome = handed;
                        }
                        nav => {
                            return self.settle(nav, under);
                        }
                    }
                }
            }
        }
    }


    // ------------------------------------------------------------------ the screen up

    /// A press on the screen that is up.
    fn run(&mut self, view: &mut View, key: Key) -> Nav {
        match view {
            View::Disclaimer { page } => {
                // any button turns the page; the last page goes to the acknowledgment
                if *page + 1 < crate::format::disclaimer_pages(false).len() {
                    *page += 1;
                    Nav::Stay
                } else {
                    Nav::Replace(View::DisclaimerAck { nav: MenuNav::new(2) })
                }
            }
            View::DisclaimerAck { nav } => match nav.key(key, 2) {
                Some(crate::nav::Done::Choose(0)) => {
                    self.acknowledged = true;
                    Nav::ClearTo(Ui::menu(Menu::Login))
                }
                Some(_) => Nav::To(View::Prompt {
                    prompt: Prompt { text: text::ARE_YOU_SURE.to_string(), header: None, answer: true, purpose: PromptPurpose::Shutdown, toggled: false, redrawn: false },
                }),
                None => Nav::Stay,
            },
            View::Prompt { prompt } => match key {
                ENTER => Nav::Return(Outcome::Prompt(prompt.purpose.clone(), prompt.answer)),
                PAGE | PAGE_PREV => {
                    // the answer turns, and the loop erases the area before it draws again
                    prompt.answer = !prompt.answer;
                    prompt.toggled = true;
                    prompt.redrawn = true;
                    Nav::Stay
                }
                _ => {
                    // any other button, a fast navigation too, only makes the loop draw Yes
                    // and No again (`Page.prompt`)
                    prompt.toggled = false;
                    prompt.redrawn = true;
                    Nav::Stay
                }
            },
            View::Notice { notice } => match notice.kind {
                // not screens: the way draws them and goes on (`Ui::step`)
                crate::view::NoticeKind::Loading => Nav::Stay,
                crate::view::NoticeKind::CheckingSd => Nav::Replace(View::Notice {
                    notice: crate::view::Notice { text: text::SD_NOT_DETECTED.to_string(), kind: crate::view::NoticeKind::Flash, until: None },
                }),
                // the message is on the panel for its duration: the upstream sleeps then,
                // and a button that comes before it is over is not taken
                crate::view::NoticeKind::Flash => match notice.until {
                    Some(until) if self.now_ns() < until => Nav::Stay,
                    _ => Nav::Return(Outcome::Esc),
                },
                // the About page: its QR replaces the text, and ends at the menu (`about`)
                crate::view::NoticeKind::AboutText => Nav::Replace(self.about_qr()),
            },
            View::NotBuilt { .. } => Nav::Return(Outcome::Esc),
            View::QrCode { qr } => {
                // the loop of the code draws the code alone from its first turn on
                qr.redrawn = true;
                match key {
                ENTER => {
                    // PROCEED: the touch is active again on a device with a touch
                    self.buttons_active = false;
                    Nav::Return(Outcome::Esc)
                }
                // `toggle_brightness` (qr_view.py:518-524)
                PAGE => {
                    qr.white = match qr.white {
                        Some(true) => Some(false),
                        Some(false) => None,
                        None => Some(true),
                    };
                    Nav::Stay
                }
                // a fast navigation turns nothing here: the loop draws the code again
                _ => Nav::Stay,
                }
            }
            View::PowerOff { .. } => Nav::Stay,
            View::QrCapture { .. } => Nav::Return(Outcome::Esc),
            View::Editor { editor } => self.editor(editor, key),
            View::Capture { capture } => self.capture(capture, key),
            View::Menu { kind, nav } => {
                let items = self.menu_items(*kind);
                match nav.key(key, items.len()) {
                    Some(crate::nav::Done::Choose(at)) => {
                        let item = items.get(at).cloned();
                        self.choose(at, item)
                    }
                    None => Nav::Stay,
                }
            }
            View::AddressList { list, nav } => {
                let rows = self.address_rows(list);
                match nav.key(key, rows.len()) {
                    Some(crate::nav::Done::Choose(at)) => self.address_chosen(list, nav, at),
                    None => Nav::Stay,
                }
            }
            View::WalletInfo { info } => {
                let items: &[&str] = if info.new { &["Continue", "Wallet Options"] } else { &["Load Wallet", "Passphrase", "Customize"] };
                if matches!(key, PAGE | PAGE_PREV | crate::view::LONG_PAGE | crate::view::LONG_PAGE_PREV) {
                    // the loop of the menu draws the menu alone when the cursor moves
                    info.partial = true;
                }
                // "< Back" asks whether the key is left (`Login._load_key_from_words`)
                match info.nav.key(key, items.len() + 1) {
                    Some(crate::nav::Done::Choose(0)) => self.load_wallet(),
                    // a new mnemonic's "Wallet Options" opens the menu of a key that is loaded
                    Some(crate::nav::Done::Choose(1)) if info.new => Nav::Replace(View::WalletInfo { info: self.wallet_info(false) }),
                    Some(crate::nav::Done::Choose(1)) => Nav::To(View::PassphraseFlow {
                        flow: PassphraseFlow { mnemonic: self.loading_mnemonic().unwrap_or_default(), typed: None },
                    }),
                    Some(crate::nav::Done::Choose(2)) if !info.new => Nav::To(View::not_built("Customize", "WalletSettings")),
                    Some(crate::nav::Done::Choose(_)) => Nav::To(View::Prompt {
                        prompt: Prompt { text: text::ARE_YOU_SURE.to_string(), header: None, answer: true, purpose: PromptPurpose::WalletInfoBack, toggled: false, redrawn: false },
                    }),
                    None => Nav::Stay,
                }
            }
            View::PassphraseReview { review } => match key {
                ENTER => Nav::Return(if review.answer { Outcome::Passphrase(review.passphrase.clone()) } else { Outcome::Esc }),
                PAGE | PAGE_PREV | crate::view::LONG_PAGE | crate::view::LONG_PAGE_PREV => {
                    review.answer = !review.answer;
                    Nav::Stay
                }
                _ => Nav::Stay,
            },
            View::SettingValue { setting } => match key {
                ENTER => Nav::Return(Outcome::Esc),
                // a fast navigation (a long press) turns nothing (`category_setting`)
                PAGE => {
                    setting.index = (setting.index + 1) % setting.values.len();
                    self.apply(setting);
                    Nav::Stay
                }
                PAGE_PREV => {
                    setting.index = (setting.index + setting.values.len() - 1) % setting.values.len();
                    self.apply(setting);
                    Nav::Stay
                }
                _ => Nav::Stay,
            },
            View::PubKeyText { info, .. } => match info.nav.key(key, 2) {
                // "Save to SD card" is disabled: no card in this build
                Some(crate::nav::Done::Choose(1)) => Nav::Return(Outcome::Esc),
                _ => Nav::Stay,
            },
            View::WordsEntry { .. } | View::PassphraseFlow { .. } => Nav::Stay,
        }
    }

    /// A tap on the screen that is up, on the thing the device found under it.
    fn run_tap(&mut self, view: &mut View, tap: Tap) -> Nav {
        match tap {
            // the touch sets the index, the click is made (`Menu.run_loop`, touch)
            Tap::Choose(at) => {
                if view.row_count() == 0 {
                    return Nav::Stay;
                }
                view.select(at);
                self.run(view, ENTER)
            }
            // a key of the keypad: ENTER on it, where the buffer takes it (`touch_to_physical`)
            Tap::Key(at) => {
                let View::Capture { capture } = view else { return Nav::Stay };
                let possible = capture.pad.key_possible(at) != Some(false);
                capture.pad.cur_key_index = at;
                capture.pad.moving_forward = true;
                if possible {
                    self.run(view, ENTER)
                } else {
                    Nav::Stay
                }
            }
        }
    }

    // ------------------------------------------------------------------ the menus

    /// An item of a menu was chosen: where the way goes.
    fn choose(&mut self, at: usize, item: Option<Item>) -> Nav {
        let Some(item) = item else { return Nav::Stay };
        match item.act {
            Act::Disabled => Nav::Stay,
            Act::NotBuilt => Nav::To(View::not_built(&item.label, "not built in this frontend")),
            Act::Flow(flow) => self.flow(at, flow, &item.label),
        }
    }

    /// The way an item names, by the name [`crate::menus`] gives it.
    fn flow(&mut self, _at: usize, flow: &'static str, label: &str) -> Nav {
        match flow {
            "back" => Nav::Return(Outcome::Esc),
            "load_mnemonic" => Nav::To(Ui::menu(Menu::LoadMnemonic)),
            "new_mnemonic" => Nav::To(Ui::menu(Menu::NewMnemonic)),
            "other_formats" => Nav::To(Ui::menu(Menu::OtherFormats)),
            "word_numbers" => Nav::To(Ui::menu(Menu::WordNumbers)),
            "stackbit" => Nav::To(Ui::menu(Menu::Stackbit)),
            "from_storage" => Nav::To(Ui::menu(Menu::Storage)),
            "tools" => Nav::To(Ui::menu(Menu::Tools)),
            "settings" => Nav::To(Ui::menu(Menu::Settings)),
            "ns" => Nav::To(View::not_built(label, "the settings of this namespace")),
            "ns_default_wallet" => Nav::To(Ui::menu(Menu::DefaultWallet)),
            "factory_settings" => Nav::To(View::Prompt {
                prompt: Prompt { text: text::RESTORE.to_string(), header: None, answer: true, purpose: PromptPurpose::FactorySettings, toggled: false, redrawn: false },
            }),
            "settings_back" => Nav::To(View::Notice {
                notice: crate::view::Notice { text: text::CHECKING_SD.to_string(), kind: crate::view::NoticeKind::CheckingSd, until: None },
            }),
            "setting_network" => Nav::To(View::SettingValue {
                setting: SettingValue {
                    title: "Network".to_string(),
                    values: vec!["main", "test"],
                    index: usize::from(self.settings.network == "test"),
                    kind: SettingKind::Network,
                },
            }),
            "setting_policy_type" => Nav::To(View::SettingValue {
                setting: SettingValue { title: "Policy Type".to_string(), values: Policy::NAMES.to_vec(), index: self.settings.policy.index(), kind: SettingKind::PolicyType },
            }),
            "setting_script_type" => Nav::To(View::SettingValue {
                setting: SettingValue { title: "Script Type".to_string(), values: Script::NAMES.to_vec(), index: self.settings.script.index(), kind: SettingKind::ScriptType },
            }),
            "words" => Nav::To(View::WordsEntry {
                entry: WordsEntry { words: Vec::new(), stage: WordsStage::Proceed, asked_done: false, passphrase: None, mnemonic: None },
            }),
            "qr_code" => Nav::To(View::QrCapture { title: "Scan a QR code".to_string() }),
            "about" => Nav::To(View::Notice {
                notice: crate::view::Notice { text: crate::format::about_text(), kind: crate::view::NoticeKind::AboutText, until: None },
            }),
            "backup" => Nav::To(Ui::menu(Menu::Backup)),
            "backup_qr" => Nav::To(Ui::menu(Menu::BackupQr)),
            "backup_plaintext_qr" => {
                let words = self.wallet.as_ref().map(|w| w.mnemonic.to_string()).unwrap_or_default();
                let view = View::QrCode { qr: QrCode { title: String::new(), highlight: false, redrawn: false, data: words.into_bytes(), white: None } };
                Nav::To(view)
            }
            "public_key" => Nav::To(Ui::menu(Menu::PublicKey)),
            "pubkey_text_xpub" => self.pub_key_text(false),
            "pubkey_text_zpub" => self.pub_key_text(true),
            "pubkey_qr_xpub" => self.pub_key_qr(false),
            "pubkey_qr_zpub" => self.pub_key_qr(true),
            "wallet" => Nav::To(Ui::menu(Menu::Wallet)),
            "wallet_passphrase" => Nav::To(View::PassphraseFlow {
                flow: PassphraseFlow { mnemonic: self.wallet.as_ref().map(|w| w.mnemonic.clone()).unwrap_or_default(), typed: None },
            }),
            "address" => Nav::To(Ui::menu(Menu::Address)),
            "list_addresses" => Nav::To(Ui::menu(Menu::ReceiveChange)),
            "addresses_receive" => self.address_list(0),
            "addresses_change" => self.address_list(1),
            "sign" => Nav::To(Ui::menu(Menu::Sign)),
            "reboot" => Nav::To(View::Prompt {
                prompt: Prompt { text: text::ARE_YOU_SURE.to_string(), header: None, answer: true, purpose: PromptPurpose::Reboot, toggled: false, redrawn: false },
            }),
            "type_passphrase" => Nav::To(View::capture_passphrase()),
            "acknowledge" => {
                self.acknowledged = true;
                Nav::ClearTo(Ui::menu(Menu::Login))
            }
            "shutdown" => Nav::To(View::Prompt {
                prompt: Prompt { text: text::ARE_YOU_SURE.to_string(), header: None, answer: true, purpose: PromptPurpose::Shutdown, toggled: false, redrawn: false },
            }),
            other => Nav::To(View::not_built(other, "no such way")),
        }
    }

    /// A category setting was turned: the value is the setting's (`setting.__set__`).
    fn apply(&mut self, setting: &SettingValue) {
        match setting.kind {
            SettingKind::Network => self.settings.network = if setting.index == 0 { "main" } else { "test" },
            SettingKind::PolicyType => self.settings.policy = Policy::at(setting.index),
            SettingKind::ScriptType => self.settings.script = Script::at(setting.index),
        }
    }

    /// The About page's QR (`Login.about`): the code encodes the address of the project
    /// alone; the hardware and the version are written under it.
    fn about_qr(&self) -> View {
        let title = "selfcustody.github.io/krux";
        let msg = format!("{title}\nHardware: amigo\nVersion: {}", t::VERSION);
        View::QrCode { qr: QrCode { title: msg, highlight: true, redrawn: false, data: title.as_bytes().to_vec(), white: None } }
    }

    // ------------------------------------------------------------------ public keys and addresses

    /// The public key of the account, as text under a box (`PubkeyView._pub_key_text`), with
    /// the menu under it: "Save to SD card", disabled with no card, and "< Back".
    fn pub_key_text(&mut self, slip132: bool) -> Nav {
        let Some(shown) = self.account_pubkey(slip132) else {
            return Nav::To(View::not_built("Extended Public Key", "no key is loaded"));
        };
        let derivation = self.derivation_pretty();
        let info = vec![String::new(), derivation, String::new(), shown];
        let lines = crate::format::lines_of(&info.join("\n")).len();
        let height = (lines as i64 + 1) * t::FONT_HEIGHT;
        Nav::To(View::PubKeyText {
            info: crate::view::PubKeyText {
                info,
                fingerprint: self.fingerprint_pretty(),
                nav: MenuNav::new(MenuNav::max_lines_below(height, 2, false)),
            },
        })
    }

    /// The QR of the public key (`PubkeyView._pub_key_qr`): the key expression under the
    /// title of the version.
    fn pub_key_qr(&mut self, slip132: bool) -> Nav {
        let Some(expression) = self.key_expression(slip132) else {
            return Nav::To(View::not_built("Extended Public Key", "no key is loaded"));
        };
        let title = if slip132 { "ZPUB" } else { "XPUB" };
        Nav::To(View::QrCode { qr: QrCode { title: title.to_string(), highlight: false, redrawn: false, data: expression.into_bytes(), white: None } })
    }

    /// The account public key of the wallet, the `xpub` of the network or its SLIP-132
    /// version, through the `Crypto` seam (`xpub_export`), with the key read into the wallet
    /// first as the wallet holds one key at a time.
    fn account_pubkey(&mut self, slip132: bool) -> Option<String> {
        let wallet = self.wallet.clone()?;
        self.load_for(&wallet).ok()?;
        let shown = self.crypto.xpub_export(&wallet.derivation, wallet.network).ok()??;
        Some(if slip132 { shown.slip132 } else { shown.canonical })
    }

    /// The key expression of the account (`Key.key_expression`):
    /// "[<fingerprint>/84'/0'/0']<xpub>", the fingerprint the one at `m/0`.
    fn key_expression(&mut self, slip132: bool) -> Option<String> {
        let pubkey = self.account_pubkey(slip132)?;
        let wallet = self.wallet.as_ref()?;
        Some(format!("[{}/{}]{}", wallet.fingerprint, &wallet.derivation[1..], pubkey))
    }

    /// The derivation as the screens write it (`Key.format_derivation(derivation, pretty=True)`):
    /// "↳ m/84'/0'/0'".
    fn derivation_pretty(&self) -> String {
        self.wallet.as_ref().map_or(String::new(), |w| format!("\u{21B3}\u{2009}{}", w.derivation))
    }

    /// The fingerprint as the screens write it (`Key.format_fingerprint(fp, pretty=True)`):
    /// "⊚ 73c5480d".
    fn fingerprint_pretty(&self) -> String {
        self.wallet.as_ref().map_or(String::new(), |w| format!("\u{229C}\u{2009}{}", w.fingerprint))
    }

    /// A page of the addresses of a branch (`Addresses.list_address_type`): the first page;
    /// the next ones by the range item at the end of the list.
    fn address_list(&mut self, branch: u32) -> Nav {
        let mut list = Addresses { branch, first: 0, addresses: Vec::new() };
        self.refresh_addresses(&mut list);
        Nav::To(View::AddressList { list, nav: MenuNav::new(MenuNav::max_lines(1, false)) })
    }

    /// The addresses of the page, as the wallet derives them at the account's path
    /// (`Wallet.obtain_addresses`): the branch and the index, through the `Crypto` seam.
    fn refresh_addresses(&mut self, list: &mut Addresses) {
        list.addresses.clear();
        let Some(wallet) = self.wallet.clone() else { return };
        let Some(script) = wallet.script.legacy_script() else { return };
        if self.load_for(&wallet).is_err() {
            return;
        }
        for i in 0..Self::max_addresses() as u32 {
            let index = list.first + i;
            let request = format!("{script} {}/{}/{}", wallet.derivation, list.branch, index);
            match self.crypto.show_address("showaddr", &request, wallet.network) {
                Ok(Some(shown)) if !shown.address.is_empty() => list.addresses.push(shown.address),
                _ => break,
            }
        }
    }

    /// An item of the list of addresses was chosen: an address is shown, the range item
    /// turns the page, Back returns.
    fn address_chosen(&mut self, list: &mut Addresses, nav: &mut MenuNav, at: usize) -> Nav {
        let rows = self.address_rows(list).len();
        if at + 1 == rows {
            return Nav::Return(Outcome::Esc);
        }
        if at + 2 == rows {
            list.first += Self::max_addresses() as u32;
            *nav = MenuNav::new(nav.view.max);
            self.refresh_addresses(list);
            return Nav::Stay;
        }
        let Some(address) = list.addresses.get(at).cloned() else { return Nav::Stay };
        let title = format!("{}\u{2009}{}", list.first as usize + at, crate::format::format_address(&address));
        Nav::To(View::QrCode { qr: QrCode { title, highlight: false, redrawn: false, data: address.into_bytes(), white: None } })
    }

    /// The words of the entry under the screen that is up, for the editor pushed by a scan.
    fn stack_words(&self) -> Vec<String> {
        self.stack
            .iter()
            .rev()
            .find_map(|v| match v {
                View::WordsEntry { entry } => Some(entry.words.clone()),
                _ => None,
            })
            .unwrap_or_default()
    }

    /// Reads the key of the wallet into the crypto seam, where a screen asks the wallet of it.
    fn load_for(&mut self, wallet: &Loaded) -> Result<(), String> {
        self.crypto.load_mnemonic(&wallet.mnemonic)?;
        self.crypto.set_passphrase(&wallet.passphrase)?;
        Ok(())
    }

    // ------------------------------------------------------------------ the flows under the screens

    /// The frame on top is not a screen: it pushes the screen that comes next, or returns
    /// None where the flow is over.
    fn step(&mut self, frame: &mut View) -> Option<View> {
        match frame {
            View::WordsEntry { entry } => match entry.stage {
                WordsStage::Proceed => Some(View::Prompt {
                    prompt: Prompt { text: text::PROCEED.to_string(), header: Some(text::ENTER_WORDS.to_string()), answer: true, purpose: PromptPurpose::WordsProceed, toggled: false, redrawn: false },
                }),
                WordsStage::Entering | WordsStage::Editor => {
                    let n = entry.words.len();
                    if matches!(entry.stage, WordsStage::Entering) {
                        // after the twelfth word, "Done?" asks whether the mnemonic is whole
                        if n == 12 && !entry.asked_done {
                            return Some(View::Prompt {
                                prompt: Prompt { text: text::DONE.to_string(), header: None, answer: true, purpose: PromptPurpose::DoneWords, toggled: false, redrawn: false },
                            });
                        }
                        // twenty-four words end the entry: the editor follows (`_load_key_from_keypad`)
                        if n >= 24 {
                            entry.stage = WordsStage::Editor;
                        }
                    }
                    if matches!(entry.stage, WordsStage::Entering) {
                        Some(View::capture_word(n + 1))
                    } else {
                        // the editor is a new instance each time it is shown, its checksum
                        // read and its fingerprint shown where the checksum verifies
                        let mnemonic = entry.mnemonic.clone().unwrap_or_else(|| Zeroizing::new(entry.words.join(" ")));
                        let fingerprint = self.fingerprint_with(&mnemonic, &Zeroizing::new(String::new()));
                        let words: Vec<String> = mnemonic.split_whitespace().map(String::from).collect();
                        // `Key.extract_fingerprint(mnemonic)`: the symbol and the eight digits
                        Some(View::editor(&words, &crate::format::pretty_fingerprint(&fingerprint)))
                    }
                }
                WordsStage::WalletInfo => Some(View::WalletInfo { info: self.wallet_info_of(false, entry.mnemonic.clone(), entry.passphrase.clone()) }),
            },
            // a message the upstream draws on its way to the next screen (`display.clear()`,
            // the text, and on): no screen, part of the record of the screen that follows
            View::Notice { notice } if matches!(notice.kind, crate::view::NoticeKind::Loading | crate::view::NoticeKind::CheckingSd) => match notice.kind {
                crate::view::NoticeKind::Loading => {
                    let text = notice.text.clone();
                    self.preamble.borrow_mut().push(crate::layout::Draw::Clear);
                    self.preamble.borrow_mut().push(crate::layout::Draw::Text { x: (self.width - text.chars().count() as i64 * t::FONT_WIDTH) / 2, y: (self.height - t::FONT_HEIGHT) / 2, text });
                    Some(Ui::menu(Menu::Home))
                }
                crate::view::NoticeKind::CheckingSd => {
                    let text = notice.text.clone();
                    self.preamble.borrow_mut().push(crate::layout::Draw::Clear);
                    self.preamble.borrow_mut().push(crate::layout::Draw::Text { x: (self.width - text.chars().count() as i64 * t::FONT_WIDTH) / 2, y: (self.height - t::FONT_HEIGHT) / 2, text });
                    // no card is in the device: the message that the changes last until
                    // shutdown, for as long as the upstream keeps it
                    self.preamble.borrow_mut().push(crate::layout::Draw::Clear);
                    Some(View::Notice { notice: crate::view::Notice { text: text::SD_NOT_DETECTED.to_string(), kind: crate::view::NoticeKind::Flash, until: Some(self.now_ns() + t::PERSIST_MS * 1_000_000) } })
                }
                _ => None,
            },
            View::PassphraseFlow { flow } => match &flow.typed {
                None => Some(Ui::menu(Menu::Passphrase)),
                Some(passphrase) => {
                    let fingerprint = crate::format::pretty_fingerprint(&self.fingerprint_with(&flow.mnemonic, passphrase));
                    Some(View::PassphraseReview { review: PassphraseReview { fingerprint, passphrase: passphrase.clone(), answer: true } })
                }
            },
            _ => None,
        }
    }

    /// A screen under another gave its outcome to the frame that was under it.
    fn resume(&mut self, under: &mut View, child: &View, outcome: Outcome) -> Nav {
        let _ = child;
        match (&mut *under, outcome) {
            // the prompt "Are you sure?" of a keypad's Esc: the capture ends or goes on
            (View::Capture { .. }, Outcome::Prompt(PromptPurpose::EscCapture, true)) => Nav::Return(Outcome::Esc),
            (View::Capture { capture }, Outcome::Prompt(PromptPurpose::EscCapture, false)) => {
                // the keypad stays, its buffer kept
                capture.pad.compute_possible(self.possible_for(capture));
                Nav::Stay
            }
            // the editor's Esc asks first
            (View::Editor { .. }, Outcome::Prompt(PromptPurpose::EscEditor, true)) => Nav::Return(Outcome::Nothing),
            (View::Editor { .. }, Outcome::Prompt(PromptPurpose::EscEditor, false)) => Nav::Stay,
            // a word typed on the editor's keypad is kept when the prompt says Yes
            (View::Editor { editor }, Outcome::Buffer(word)) => {
                let at = editor.button_index;
                let text = format!("{}.\n\n{}\n\n", at + 1, word.as_str());
                Nav::To(View::Prompt { prompt: Prompt { text, header: None, answer: true, purpose: PromptPurpose::ConfirmWord(at, word.to_string()), toggled: false, redrawn: false } })
            }
            (View::Editor { editor }, Outcome::Prompt(PromptPurpose::ConfirmWord(at, word), true)) => {
                if let Some(slot) = editor.words.get_mut(at) {
                    *slot = word;
                }
                self.editor_checksum(editor);
                Nav::Stay
            }
            (View::Editor { .. }, Outcome::Prompt(PromptPurpose::ConfirmWord(..), false)) => Nav::Stay,
            (View::Editor { editor }, Outcome::Esc) => {
                let _ = editor;
                Nav::Return(Outcome::Nothing)
            }
            // the words typed for a key
            (View::WordsEntry { entry }, Outcome::Prompt(PromptPurpose::WordsProceed, true)) => {
                entry.stage = WordsStage::Entering;
                Nav::Stay
            }
            (View::WordsEntry { entry }, Outcome::Prompt(PromptPurpose::WordsProceed, false)) => {
                let _ = entry;
                Nav::Return(Outcome::Esc)
            }
            (View::WordsEntry { entry }, Outcome::Buffer(word)) => {
                // a word that is no BIP-39 word is typed again (`_load_key_from_keypad`)
                if is_word(&word) {
                    let n = entry.words.len();
                    let text = format!("{}.\n\n{}\n\n", n + 1, word.as_str());
                    Nav::To(View::Prompt { prompt: Prompt { text, header: None, answer: true, purpose: PromptPurpose::ConfirmWord(n, word.to_string()), toggled: false, redrawn: false } })
                } else {
                    Nav::Stay
                }
            }
            (View::WordsEntry { entry }, Outcome::Prompt(PromptPurpose::ConfirmWord(_, word), true)) => {
                entry.words.push(word);
                Nav::Stay
            }
            (View::WordsEntry { entry }, Outcome::Prompt(PromptPurpose::DoneWords, true)) => {
                entry.asked_done = true;
                entry.stage = WordsStage::Editor;
                Nav::Stay
            }
            (View::WordsEntry { entry }, Outcome::Prompt(PromptPurpose::DoneWords, false)) => {
                entry.asked_done = true;
                Nav::Stay
            }
            (View::WordsEntry { entry }, Outcome::Mnemonic(mnemonic)) => {
                entry.mnemonic = Some(mnemonic);
                entry.stage = WordsStage::WalletInfo;
                Nav::Stay
            }
            (View::WordsEntry { .. }, Outcome::Nothing | Outcome::Esc) => Nav::Return(Outcome::Esc),
            (View::WordsEntry { entry }, Outcome::Prompt(PromptPurpose::WalletInfoBack, true)) => {
                let _ = entry;
                self.unload();
                Nav::Return(Outcome::Esc)
            }
            (View::WordsEntry { .. }, Outcome::Prompt(PromptPurpose::WalletInfoBack, false)) => Nav::Stay,
            // a passphrase chosen for the key being loaded
            (View::WordsEntry { entry }, Outcome::Passphrase(passphrase)) => {
                entry.passphrase = Some(passphrase);
                Nav::Replace(View::WalletInfo { info: self.wallet_info(false) })
            }
            (View::WalletInfo { info }, Outcome::Passphrase(passphrase)) => {
                let new = info.new;
                // the passphrase chosen is the key's from now on (`_load_key_from_words`):
                // the words flow keeps it, and the information is made anew with it
                if let Some(entry) = self.stack.iter_mut().rev().find_map(|v| match v {
                    View::WordsEntry { entry } => Some(entry),
                    _ => None,
                }) {
                    entry.passphrase = Some(passphrase);
                }
                Nav::Replace(View::WalletInfo { info: self.wallet_info(new) })
            }
            (View::WalletInfo { info }, Outcome::Esc) => {
                // the loop of the key's information starts over: a new menu, its cursor at
                // the first item, the box drawn whole
                let new = info.new;
                Nav::Replace(View::WalletInfo { info: self.wallet_info(new) })
            }
            // the Back of the passphrase menu, or the Esc of its keypad: the editor ends
            // and the key's information is back (`load_passphrase_menu` returns None)
            // the passphrase typed on the menu's keypad, or its Esc: the editor gets it
            // (`_clicked_item` returns what the item's handler returned)
            (View::Menu { kind, .. }, outcome @ (Outcome::Esc | Outcome::Buffer(_))) if *kind == crate::view::MenuKind(Menu::Passphrase.state()) => Nav::Return(outcome),
            // a message drawn on the way hands what ended it to the frame under
            (View::Notice { notice }, outcome) if matches!(notice.kind, crate::view::NoticeKind::Loading | crate::view::NoticeKind::CheckingSd) => Nav::Return(outcome),
            // the Back of the Settings menu, once the message about the card is over: the
            // Login menu is back as it was (`_settings_exit_check` ends the page)
            (View::Menu { kind, .. }, Outcome::Esc) if *kind == crate::view::MenuKind(Menu::Settings.state()) && matches!(child, View::Notice { .. }) => {
                Nav::Return(Outcome::Esc)
            }
            (View::WalletInfo { info }, Outcome::Prompt(PromptPurpose::WalletInfoBack, true)) => {
                let _ = info;
                self.unload();
                Nav::Return(Outcome::Esc)
            }
            // the loop starts over: the key is made anew, the box and the menu drawn whole
            (View::WalletInfo { info }, Outcome::Prompt(PromptPurpose::WalletInfoBack, false)) => {
                // a new menu under the box: the cursor at its first item
                info.partial = false;
                info.nav.selected = 0;
                Nav::Stay
            }
            (View::WalletInfo { .. }, Outcome::Prompt(..)) => Nav::Stay,
            // the passphrase of the wallet loaded, from its Home menu (`Home.passphrase`)
            (View::Menu { .. }, Outcome::Passphrase(passphrase)) => {
                self.set_wallet_passphrase(passphrase);
                Nav::Stay
            }
            // the passphrase flow: the keypad's buffer is reviewed, the review's Yes is the answer
            (View::PassphraseFlow { flow }, Outcome::Buffer(passphrase)) => {
                flow.typed = Some(passphrase);
                Nav::Stay
            }
            (View::PassphraseFlow { flow }, Outcome::Esc) => {
                flow.typed = None;
                Nav::Return(Outcome::Esc)
            }
            (View::PassphraseFlow { flow }, Outcome::Passphrase(passphrase)) => {
                flow.typed = Some(passphrase.clone());
                Nav::Return(Outcome::Passphrase(passphrase))
            }
            (View::PassphraseFlow { .. }, Outcome::Prompt(..)) => Nav::Stay,
            // a menu under another menu: Back keeps the menu under it; a setting's screen
            // and a public key's text end the same way
            (
                View::Menu { .. }
                | View::AddressList { .. }
                | View::NotBuilt { .. }
                | View::QrCode { .. }
                | View::PubKeyText { .. }
                | View::SettingValue { .. },
                Outcome::Esc,
            ) => Nav::Stay,
            // "Reboot" and "Restore factory settings" say Yes: the device starts over
            (View::Menu { .. }, Outcome::Prompt(PromptPurpose::Reboot, true) | Outcome::Prompt(PromptPurpose::FactorySettings, true)) => {
                Nav::Replace(View::PowerOff { text: text::REBOOTING.to_string() })
            }
            // "Shutdown" says Yes, from a menu or from the disclaimer's acknowledgment
            (
                View::Menu { .. } | View::DisclaimerAck { .. },
                Outcome::Prompt(PromptPurpose::Shutdown, true),
            ) => Nav::Replace(View::PowerOff { text: text::SHUTTING_DOWN.to_string() }),
            (View::Menu { .. } | View::DisclaimerAck { .. }, Outcome::Prompt(..)) => Nav::Stay,
            (View::DisclaimerAck { .. }, _) => Nav::Stay,
            // a screen that ended over a flow: the flow goes on as before
            _ => Nav::Stay,
        }
    }

    /// The passphrase of the wallet loaded is changed (`Home.passphrase`): the key is made
    /// anew with it, as the upstream builds a new `Key`.
    fn set_wallet_passphrase(&mut self, passphrase: Secret) {
        let Some(old) = self.wallet.as_ref() else { return };
        let words = old.mnemonic.clone();
        match self.make_key(&words, passphrase, self.settings) {
            Ok(loaded) => self.wallet = Some(loaded),
            Err(_) => {}
        }
    }

    // ------------------------------------------------------------------ the keypad

    /// A press on the keypad of a capture (`Page.capture_from_keypad`).
    fn capture(&mut self, capture: &mut Capture, key: Key) -> Nav {
        // the header is drawn anew at every turn: the hint of the swipe shows once, after
        // the More key, and a swipe ends the hints
        capture.hint = false;
        let enter = key == ENTER;
        if !enter {
            // `pad.navigate(btn)`, then the loop draws the keys and `get_valid_index`
            // moves the cursor off a letter the buffer does not take
            if key.is_long() {
                capture.swipe_unused = false;
            }
            capture.pad.navigate(key);
            capture.pad.get_valid_index();
            return Nav::Stay;
        }
        capture.pad.moving_forward = true;
        let at = capture.pad.cur_key_index;
        let len = capture.pad.keys().chars().count();
        if at == capture.pad.del_index() {
            capture.buffer.pop();
            let possible = self.possible_for(capture);
            capture.pad.compute_possible(possible);
            return Nav::Stay;
        }
        if at == capture.pad.esc_index() {
            if capture.esc_prompt {
                return Nav::To(View::Prompt {
                    prompt: Prompt { text: text::ARE_YOU_SURE.to_string(), header: None, answer: true, purpose: PromptPurpose::EscCapture, toggled: false, redrawn: false },
                });
            }
            return Nav::Return(Outcome::Esc);
        }
        if at == capture.pad.go_index() {
            return Nav::Return(Outcome::Buffer(capture.buffer.clone()));
        }
        if capture.pad.more_index() == Some(at) {
            if capture.swipe_unused {
                capture.hint = true;
            }
            capture.pad.next_keyset();
            let possible = self.possible_for(capture);
            capture.pad.reset(possible);
            return Nav::Stay;
        }
        if at < len {
            let typed = capture.pad.keys().chars().nth(at).unwrap_or('a');
            capture.buffer.push(typed);
            if capture.autocomplete {
                if let Some(word) = self.autocomplete_of(capture) {
                    *capture.buffer = word.to_string();
                    return Nav::Return(Outcome::Buffer(capture.buffer.clone()));
                }
            }
            let possible = self.possible_for(capture);
            capture.pad.compute_possible(possible);
            capture.pad.get_valid_index();
        }
        Nav::Stay
    }

    /// The letters the keypad of the capture takes: what the panel fades and what a
    /// snapshot says of the keys; every letter where the buffer takes any.
    pub fn possible_keys(&self, capture: &Capture) -> Vec<char> {
        self.possible_for(capture).unwrap_or_else(|| capture.pad.keys().chars().collect())
    }

    /// `MnemonicEditor.calculate_checksum`: the words verify, and the header's fingerprint
    /// is the key's where they do.
    fn editor_checksum(&mut self, editor: &mut Editor) {
        let joined = Zeroizing::new(editor.words.join(" "));
        editor.valid = self.crypto.mnemonic_is_valid(&joined);
        editor.fingerprint = if editor.valid { self.fingerprint_with(&joined, &Zeroizing::new(String::new())) } else { String::new() };
    }

    /// The letters the buffer lets be typed next: over the whole list, or over the final
    /// words of a new mnemonic (`possible_letters_fn`); None where every key is possible.
    fn possible_for(&self, capture: &Capture) -> Option<Vec<char>> {
        match (&capture.final_words, capture.autocomplete) {
            (Some(words), _) => Some(crate::nav::possible_letters_in(words, &capture.buffer)),
            (None, true) => Some(crate::nav::possible_letters(&capture.buffer)),
            (None, false) => None,
        }
    }

    /// `autocomplete_fn`: the one word of the list that starts with the buffer, where one does.
    fn autocomplete_of(&self, capture: &Capture) -> Option<&'static str> {
        match &capture.final_words {
            Some(words) => autocomplete_in(words, &capture.buffer),
            None => autocomplete(&capture.buffer),
        }
    }

    // ------------------------------------------------------------------ the editor

    /// A press on the review of the words (`MnemonicEditor.edit`): the cursor is a word,
    /// 24 (Esc) or 25 (Go); for twelve words it skips from 11 to 24.
    fn editor(&mut self, editor: &mut Editor, key: Key) -> Nav {
        let twelve = editor.words.len() == 12;
        match key {
            ENTER => {
                if editor.button_index == 25 {
                    if editor.valid {
                        Nav::Return(Outcome::Mnemonic(Zeroizing::new(editor.words.join(" "))))
                    } else {
                        Nav::Stay
                    }
                } else if editor.button_index == 24 {
                    Nav::To(View::Prompt {
                        prompt: Prompt { text: text::ARE_YOU_SURE.to_string(), header: None, answer: true, purpose: PromptPurpose::EscEditor, toggled: false, redrawn: false },
                    })
                } else {
                    // the word under the cursor is typed anew on the keypad (`edit_word`)
                    Nav::To(View::capture_word(editor.button_index + 1))
                }
            }
            PAGE | crate::view::LONG_PAGE => {
                editor.button_index += 1;
                if twelve && editor.button_index == 12 {
                    editor.button_index += 12;
                }
                editor.button_index %= 26;
                Nav::Stay
            }
            PAGE_PREV | crate::view::LONG_PAGE_PREV => {
                editor.button_index = (editor.button_index + 25) % 26;
                if twelve && editor.button_index == 23 {
                    editor.button_index -= 12;
                }
                Nav::Stay
            }
            _ => Nav::Stay,
        }
    }

    // ------------------------------------------------------------------ the wallet's information

    /// The words of the key being loaded, where one is.
    fn loading_mnemonic(&self) -> Option<Secret> {
        self.stack.iter().rev().find_map(|v| match v {
            View::WordsEntry { entry } => entry.mnemonic.clone(),
            _ => None,
        })
    }

    /// The information of a key as the upstream writes it (`Utils.generate_wallet_info`,
    /// with `is_login=True`) and the line of its passphrase (`Login._load_key_from_words`).
    fn wallet_info(&mut self, new: bool) -> WalletInfo {
        self.wallet_info_of(new, self.loading_mnemonic(), self.loading_passphrase())
    }

    /// The same, for the words and the passphrase said: the flow frame hands them where it
    /// is the frame being stepped, off the stack.
    fn wallet_info_of(&mut self, new: bool, words: Option<Secret>, passphrase: Option<Secret>) -> WalletInfo {
        let network = t::network_name(self.settings.network);
        let coin = usize::from(self.settings.network == "test");
        let derivation = format!("m/{}h/{}h/0h", self.settings.script.purpose(), coin);
        let mut info = vec![
            String::new(),
            network.to_string(),
            self.settings.policy.name().to_string(),
            format!("\u{21B3}\u{2009}{derivation}"),
        ];
        // `Utils.generate_wallet_info(..., is_login=True)`: the network, the policy, the
        // derivation as `Key.format_derivation` writes it (the hardened steps as "h");
        // then the line of the passphrase (`_load_key_from_words`)
        if !new {
            let passphrase = self.loading_passphrase();
            match passphrase {
                Some(p) if !p.is_empty() => info.push(format!("{} ({}): *…*", text::PASSPHRASE, p.chars().count())),
                _ => info.push(text::NO_PASSPHRASE.to_string()),
            }
        }
        let lines = info.len();
        let words = words.unwrap_or_default();
        let passphrase = passphrase.unwrap_or_else(|| Zeroizing::new(String::new()));
        let fingerprint = crate::format::pretty_fingerprint(&self.fingerprint_with(&words, &passphrase));
        WalletInfo { info, fingerprint, network: network.to_string(), new, nav: crate::view::wallet_info(new, lines).nav, partial: false }
    }

    /// The passphrase chosen for the key being loaded, where one was.
    fn loading_passphrase(&self) -> Option<Secret> {
        self.stack.iter().rev().find_map(|v| match v {
            View::WordsEntry { entry } => entry.passphrase.clone(),
            _ => None,
        })
    }

    /// The fingerprint of the key being loaded, as the editor shows it: of the words with
    /// no passphrase (`Key.extract_fingerprint(mnemonic)`), read through the wallet.

    /// The fingerprint as the upstream names a key by it (`Key.extract_fingerprint`: embit's
    /// `fingerprint` of the child at m/0 is its parent's, the master's): the words read into
    /// the wallet with the passphrase, and the wallet's answer, eight hex digits. The words
    /// read are the wallet's from then on, as they would be on the device.
    fn fingerprint_with(&mut self, mnemonic: &Secret, passphrase: &Secret) -> String {
        if self.crypto.load_mnemonic(mnemonic).is_err() {
            return String::new();
        }
        let _ = self.crypto.set_passphrase(passphrase);
        self.crypto.answer("fingerprint", "", self.settings.network).unwrap_or_default()
    }

    // ------------------------------------------------------------------ the camera

    /// Whether a scan is open: the camera hands its frames to the device only then.
    pub fn scan_open(&self) -> bool {
        matches!(self.stack.last(), Some(View::QrCapture { .. }))
    }

    /// A frame the camera read while the scan screen is up (`MnemonicLoader.load_key_from_qr_code`):
    /// plain words, twelve or twenty-four, are a mnemonic and go to the editor; every other
    /// format (SeedQR, Compact SeedQR, a KEF, a UR) is not built, and the screen says so.
    pub fn scan(&mut self, frame: &str) -> Scanned {
        if !self.scan_open() {
            return Scanned::NoScan;
        }
        let words: Vec<String> = frame.split_whitespace().map(String::from).collect();
        if (words.len() == 12 || words.len() == 24) && words.iter().all(|w| is_word(w)) {
            let joined = Zeroizing::new(words.join(" "));
            let fingerprint = self.fingerprint_with(&joined, &Zeroizing::new(String::new()));
            // the editor's Go goes to the wallet's information, as the words typed do
            self.stack.pop();
            self.stack.push(View::WordsEntry {
                entry: WordsEntry { words, stage: WordsStage::WalletInfo, asked_done: true, passphrase: None, mnemonic: Some(joined) },
            });
            self.stack.push(View::editor(&self.stack_words(), &fingerprint));
            return Scanned::Taken;
        }
        self.stack.pop();
        self.stack.push(View::not_built("QR Code", "SeedQR, Compact SeedQR, KEF and UR are not built in this frontend"));
        Scanned::Taken
    }

    // ------------------------------------------------------------------ what the panel draws

    /// What the screen shows, for the console and the tests: the screen by its upstream
    /// page, its text, its rows, the cursor, the buffer, the keys the keypad takes. Nothing
    /// typed in secret is in it.
    pub fn snapshot(&self) -> Snapshot {
        crate::layout::snapshot(self.width, self.height, self.view(), self)
    }

    /// The log of what the screen draws, for the comparison with the upstream
    /// ([`crate::layout::draws`]).
    pub fn draws(&self) -> Vec<crate::layout::Draw> {
        // what the way drew before the screen, then the screen
        self.preamble.borrow().iter().cloned().chain(crate::layout::draws(self.width, self.height, self.view(), self)).collect()
    }

    /// What the panel draws; what a tap on each thing on it does is kept from the same
    /// layout ([`Ui::tap_of_button`], [`Ui::tap_of_key`]).
    pub fn widgets(&self) -> specte_model::ScreenWidgets {
        let (widgets, _, taps) = crate::layout::widgets(self.width, self.height, self.view(), self);
        *self.taps.borrow_mut() = taps;
        widgets
    }

    /// What a tap on the `at`-th row of the screen drawn does.
    pub fn tap_of_button(&self, at: usize) -> Option<Tap> {
        self.taps
            .borrow()
            .iter()
            .find(|(t, _)| matches!(t, crate::layout::Thing::Row(i) if *i == at))
            .map(|(_, tap)| *tap)
    }

    /// What a tap on the `at`-th key of the screen drawn does.
    pub fn tap_of_key(&self, at: usize) -> Option<Tap> {
        self.taps
            .borrow()
            .iter()
            .find(|(t, _)| matches!(t, crate::layout::Thing::Key(i) if *i == at))
            .map(|(_, tap)| *tap)
    }

    /// The words of a mnemonic, whole: the shortcut of a console (`{"cmd":"mnemonic",..}`),
    /// where a person types them a word at a time on the screen. A valid mnemonic is read
    /// into the wallet and the Home menu comes up; an invalid one is refused, as the device
    /// refuses it (D21). The words are let go of here whatever came of them.
    pub fn load_words(&mut self, words: &str) -> Result<(), String> {
        let count = words.split_whitespace().count();
        if count != 12 && count != 24 {
            return Err("Invalid mnemonic length".to_string());
        }
        let joined = Zeroizing::new(words.trim().to_string());
        if !self.crypto.mnemonic_is_valid(&joined) {
            return Err("Checksum failure; not a valid seed phrase.".to_string());
        }
        match self.make_key(&joined, Zeroizing::new(String::new()), self.settings) {
            Ok(loaded) => {
                self.wallet = Some(loaded);
                self.stack.clear();
                self.stack.push(Ui::menu(Menu::Home));
                Ok(())
            }
            Err(e) => Err(e),
        }
    }

    /// "Load Wallet": the key is made from the words the flow holds and its passphrase, and
    /// the Home menu is up with nothing behind it (`ctx.wallet = Wallet(key)`, `MENU_EXIT`).
    fn load_wallet(&mut self) -> Nav {
        let Some(words) = self.loading_mnemonic() else {
            return Nav::To(View::not_built("Load Wallet", "no key is being loaded"));
        };
        let passphrase = self.loading_passphrase().unwrap_or_else(|| Zeroizing::new(String::new()));
        match self.make_key(&words, passphrase, self.settings) {
            Ok(loaded) => {
                // "Loading…" is drawn, and the Home menu over it
                self.wallet = Some(loaded);
                self.stack.clear();
                Nav::Replace(View::Notice { notice: crate::view::Notice { text: text::LOADING.to_string(), kind: crate::view::NoticeKind::Loading, until: None } })
            }
            Err(e) => Nav::To(View::not_built("Load Wallet", &e)),
        }
    }

    /// Reads the words into the wallet and makes the key of them, with the derivation the
    /// settings name; the fingerprint is the wallet's answer. A policy or a script this
    /// build does not build is refused here: the way says so and nothing is loaded.
    fn make_key(&mut self, mnemonic: &Secret, passphrase: Secret, settings: Settings) -> Result<Loaded, String> {
        if settings.policy != Policy::SingleSig {
            return Err(format!("{} wallets are not built in this frontend", settings.policy.name()));
        }
        if settings.script.legacy_script().is_none() {
            return Err(format!("{} is not in this build", settings.script.name()));
        }
        self.crypto.load_mnemonic(mnemonic).map_err(|e| format!("error: {e}"))?;
        if let Err(e) = self.crypto.set_passphrase(&passphrase) {
            self.crypto.unload();
            return Err(format!("error: {e}"));
        }
        let fingerprint = self.crypto.answer("fingerprint", "", settings.network).unwrap_or_default();
        let coin = usize::from(settings.network == "test");
        Ok(Loaded {
            mnemonic: mnemonic.clone(),
            passphrase,
            fingerprint,
            network: settings.network,
            script: settings.script,
            derivation: format!("m/{}'/{}/0'", settings.script.purpose(), coin),
        })
    }
}

/// Where the rows of a menu start, and the height of its status bar where it has one.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct MenuOffset {
    pub rows: i64,
    pub bar: Option<i64>,
}

/// A snapshot with nothing in it, for the tests of the device.
pub fn blank() -> Snapshot {
    Snapshot {
        template: "krux.blank".to_string(),
        legacy_class: "Blank".to_string(),
        title: String::new(),
        note: String::new(),
        message: String::new(),
        labels: Vec::new(),
        buttons: Vec::new(),
        keys: Vec::new(),
        popup: false,
        state: "blank".to_string(),
    }
}

/// The tests of the flows: what the device shows after a way of inputs. The crypto is the
/// wallet's; the clock steps past the messages of a moment.
#[cfg(test)]
mod tests {
    use super::*;
    use alloc::vec;
    use core::sync::atomic::{AtomicU64, Ordering};
    use specte_crypto::{Network, RealCrypto};

    struct Stepping;
    impl Clock for Stepping {
        fn now_ns(&mut self) -> u64 {
            static STEP: AtomicU64 = AtomicU64::new(0);
            STEP.fetch_add(3_000_000_000, Ordering::Relaxed) + 3_000_000_000
        }
    }

    fn started() -> Ui {
        Ui::new(Box::new(RealCrypto::new(Network::Main)), Box::new(Stepping), "main", t::WIDTH, t::HEIGHT).acknowledged()
    }

    fn states(ui: &Ui) -> Vec<&'static str> {
        ui.stack.iter().map(|v| v.state()).collect()
    }

    #[test]
    fn the_back_of_settings_ends_at_the_login_menu() {
        let mut ui = started();
        // the first press wakes the buttons; Settings is the third item of the Login menu
        for key in [Key::Press, Key::Key1, Key::Key1, Key::Press] {
            ui.key(key);
        }
        assert_eq!(ui.snapshot().state, "menu.settings");
        ui.key(Key::Key2);
        ui.key(Key::Press);
        let states = states(&ui);
        assert_eq!(ui.snapshot().state, "menu.login", "{states:?}");
        // the message about the card was drawn on the way, and is over
        assert!(ui.preamble.borrow().iter().any(|draw| matches!(draw, crate::layout::Draw::Text { text, .. } if text.contains("SD card"))), "{:?}", ui.preamble.borrow());
    }

    #[test]
    fn the_passphrase_typed_is_reviewed_and_kept() {
        let mut ui = started();
        let words = Secret::new("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about".to_string());
        ui.stack.clear();
        ui.stack.push(View::WordsEntry { entry: WordsEntry { words: Vec::new(), stage: WordsStage::WalletInfo, asked_done: true, passphrase: None, mnemonic: Some(words.clone()) } });
        ui.stack.push(View::PassphraseFlow { flow: PassphraseFlow { mnemonic: words, typed: None } });
        ui.key(Key::Press);
        assert_eq!(ui.snapshot().state, "menu.passphrase");
        ui.key(Key::Press);
        assert_eq!(ui.snapshot().state, "passphrase.entry");
        // "h" is the eighth key; the More key the twenty-seventh
        for _ in 0..7 {
            ui.key(Key::Key1);
        }
        ui.key(Key::Press);
        assert_eq!(ui.snapshot().note, "focus=7 keyset=0 typed=1");
        for _ in 0..19 {
            ui.key(Key::Key1);
        }
        assert_eq!(ui.snapshot().note, "focus=26 keyset=0 typed=1");
        ui.key(Key::Press);
        assert_eq!(ui.snapshot().note, "focus=0 keyset=1 typed=1");
        // the hint of the swipe is drawn for the More key, once
        assert!(ui.draws().iter().any(|draw| matches!(draw, crate::layout::Draw::Text { text, .. } if text == "\u{AB} swipe \u{BB}")));
        // a swipe (a long press of PAGE) moves the cursor and ends the hints
        ui.key(Key::Key1Long);
        assert_eq!(ui.snapshot().note, "focus=1 keyset=1 typed=1");
        for _ in 0..25 {
            ui.key(Key::Key1);
        }
        ui.key(Key::Press);
        assert_eq!(ui.snapshot().note, "focus=0 keyset=2 typed=1");
        assert!(ui.draws().iter().all(|draw| !matches!(draw, crate::layout::Draw::Text { text, .. } if text == "\u{AB} swipe \u{BB}")));
        // Go: the review, with the count and the text (the cursor jumps over the six
        // empty keys between the twenty and the fixed ones)
        for _ in 0..23 {
            ui.key(Key::Key1);
        }
        assert_eq!(ui.snapshot().note, "focus=29 keyset=2 typed=1");
        ui.key(Key::Press);
        let snapshot = ui.snapshot();
        assert_eq!(snapshot.state, "passphrase.review", "{:?}", states(&ui));
        assert!(snapshot.message.contains("Passphrase (1):"));
    }
}
