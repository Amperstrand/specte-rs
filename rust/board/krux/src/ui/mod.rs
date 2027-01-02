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
    button, Addresses, Capture, Editor, MenuKind, Nav, Outcome, PassphraseFlow, PassphraseReview, Prompt, PromptPurpose, QrCode, QrStyle,
    Secret, SettingKind, SettingValue, View, WalletInfo, WordsEntry, WordsStage, ENTER, PAGE, PAGE_PREV,
};

/// What a tap on the panel does on a screen: the frontend lays a screen out and says what
/// each thing it drew is for ([`Ui::widgets`]); the device finds what a tap lands on and
/// hands it back as one of these.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Tap {
    /// The row at this index of the screen's rows: a menu item, Yes or No, or a word of
    /// the editor; the editor's Esc and Go pass 24 and 25, its own index, whatever the
    /// length of the mnemonic.
    Choose(usize),
    /// The key of the keypad under the tap, by its index among the keys of the screen.
    Key(usize),
    /// A button of the device: a cell of the pad of a setting names one (`<` is PAGE_PREV,
    /// Go is ENTER, `>` is PAGE), and the tap is that press and nothing else.
    Press(Key),
}

/// What became of a frame the camera read.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Scanned {
    /// The frame was taken; the screen says what it was.
    Taken,
    /// No scan is open.
    NoScan,
}

/// The policy of a wallet as the settings name it (`POLICY_TYPE_NAMES`, src/krux/key.py:78-82).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Policy {
    SingleSig,
    MultiSig,
    Miniscript,
}

impl Policy {
    pub const NAMES: [&'static str; 3] = ["Single-sig", "Multisig", "Miniscript"];

    /// The script types the policy has, and the place among them of the one it takes where
    /// the value kept is not one of them: `policy_type` is a `LinkedCategorySetting` and
    /// sets the categories and the default of `script_type` each time it is read
    /// (`SINGLESIG_SCRIPT_NAMES` taking `Native Segwit - 84`; `MULTISIG_SCRIPT_NAMES` and
    /// `MINISCRIPT_SCRIPT_NAMES` taking `Native Segwit - 48`; src/krux/krux_settings.py:148-171,
    /// src/krux/key.py:83-92).
    pub fn scripts(self) -> (&'static [&'static str], usize) {
        match self {
            Policy::SingleSig => (&["Legacy - 44", "Nested Segwit - 49", "Native Segwit - 84", "Taproot - 86"], 2),
            Policy::MultiSig => (&["Legacy - 45", "Nested Segwit - 48", "Native Segwit - 48"], 2),
            Policy::Miniscript => (&["Native Segwit - 48", "Taproot - 48"], 0),
        }
    }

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
/// src/krux/key.py:83-88), and the purpose of its derivation.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Script {
    Legacy,
    NestedSegwit,
    NativeSegwit,
    Taproot,
}

impl Script {
    pub const NAMES: [&'static str; 4] = ["Legacy - 44", "Nested Segwit - 49", "Native Segwit - 84", "Taproot - 86"];

    /// The one a name of the settings says, where it says one of the single-sig.
    pub fn named(name: &str) -> Option<Script> {
        Self::NAMES.iter().position(|n| *n == name).map(Self::at)
    }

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
    /// The value kept for the script type, a name as the settings keep one (`CategorySetting`
    /// keeps the string): it counts where it is among the policy's script types.
    pub script: &'static str,
}

impl Default for Settings {
    fn default() -> Settings {
        Settings { network: "main", policy: Policy::SingleSig, script: "Native Segwit - 84" }
    }
}

/// The name of the key's wallet on the device's list, and of the default the loader makes
/// that it takes the place of ([`Ui::register_wallet`]).
const WALLET_NAME: &str = "Krux";
const DEFAULT_WALLET: &str = "Default";

impl Settings {
    /// The script type in effect (`CategorySetting.__get__`, after the link above set the
    /// policy's categories): the value kept where it is among them, else the policy's own.
    pub fn script_type(&self) -> &'static str {
        let (names, own) = self.policy.scripts();
        if names.contains(&self.script) { self.script } else { names[own] }
    }

    /// The derivation a wallet is made at by default, for the network and as the login makes
    /// it (`Key.get_default_derivation` with no account, src/krux/key.py:277-317), written as
    /// `Key.format_derivation` writes it for the screen (the hardened steps as "h").
    pub fn derivation(&self) -> String {
        let coin = usize::from(self.network == "test");
        let script = self.script_type();
        match self.policy {
            Policy::SingleSig => {
                let purpose = Script::named(script).map(|s| s.purpose()).unwrap_or(84);
                format!("m/{purpose}h/{coin}h/0h")
            }
            // BIP 45 names a cosigner index where the others name an account, and the
            // wallets in use leave it out (`_derivation_path_str`): "m/45h" alone
            Policy::MultiSig if script == "Legacy - 45" => "m/45h".to_string(),
            Policy::MultiSig => {
                let step = if script == "Nested Segwit - 48" { 1 } else { 2 };
                format!("m/48h/{coin}h/0h/{step}h")
            }
            Policy::Miniscript => format!("m/48h/{coin}h/0h/2h"),
        }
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
    /// Krux frontend reads its own (the default wallet's), as the upstream does: the device's
    /// network is its value at the start, the testnets of the device being the testnet.
    pub fn new(crypto: Box<dyn Crypto>, clock: Box<dyn Clock>, network: &str, width: i64, height: i64) -> Ui {
        let settings = Settings { network: if matches!(network, "test" | "testnet" | "signet" | "regtest") { "test" } else { "main" }, ..Settings::default() };
        Ui {
            crypto,
            clock: RefCell::new(clock),
            preamble: RefCell::new(Vec::new()),
            width,
            height,
            stack: vec![View::Disclaimer { page: 0 }],
            wallet: None,
            settings,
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
    pub fn menu_offset(&self, kind: MenuKind) -> MenuOffset {
        // the menu of the passphrase is built with `disable_statusbar=True`
        // (`PassphraseEditor.load_passphrase_menu`), a wallet loaded or not
        let disabled = kind.0 == Menu::Passphrase.state();
        if self.wallet.is_some() && !disabled {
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
            // `list_address_type`: "0." and a thin space before the address
            .map(|(i, a)| crate::format::fit_to_line(a, &format!("{}.\u{2009}", list.first as usize + i), 3))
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
            View::QrCode { qr } => match qr.style {
                QrStyle::Page => {
                    // the loop of the page draws the code alone from its first turn on
                    qr.redrawn = true;
                    match key {
                        ENTER => {
                            // PROCEED: the touch is active again on a device with a touch
                            self.buttons_active = false;
                            Nav::Return(Outcome::Esc)
                        }
                        // `TOGGLE_BRIGHTNESS`: PAGE, and a swipe, turn the code
                        PAGE | PAGE_PREV | crate::view::LONG_PAGE | crate::view::LONG_PAGE_PREV => {
                            qr.toggle();
                            Nav::Stay
                        }
                        // a fast navigation turns nothing here: the loop draws the code again
                        _ => Nav::Stay,
                    }
                }
                QrStyle::Seed => {
                    // `draw_grided_qr` draws the code and its title anew at every turn
                    qr.redrawn = false;
                    match key {
                        // the loop ends, and the menu of the QR is up
                        ENTER => Nav::To(Ui::menu(Menu::QrExport)),
                        // `toggle_brightness`, where the view has no tools of transcription
                        PAGE if !qr.tools => {
                            qr.toggle();
                            Nav::Stay
                        }
                        // with the tools (`transcript_tools`), PAGE and a swipe change the
                        // mode: a grid the code is transcribed from, which is not built here;
                        // the screen says so rather than drawing a label that promises it
                        PAGE | PAGE_PREV | crate::view::LONG_PAGE | crate::view::LONG_PAGE_PREV if qr.tools => {
                            Nav::To(View::not_built("SeedQR", "the modes of transcription of the QR view are not built in this frontend"))
                        }
                        _ => Nav::Stay,
                    }
                }
            },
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
            View::PubKeyText { info, .. } => {
                // from the first press in its menu on, the loop redraws the menu's area
                // alone; the box above it stands as it was drawn (`_pub_key_text`)
                info.redrawn = true;
                match info.nav.key(key, 2) {
                    // "Save to SD card" is disabled: no card in this build
                    Some(crate::nav::Done::Choose(1)) => Nav::Return(Outcome::Esc),
                    _ => Nav::Stay,
                }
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
            // a cell of the pad of a setting: the button it names, and no click of a row
            Tap::Press(key) => self.run(view, key),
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
            // the menu over a QR code (`SeedQRView.display_qr`): back to the code, or its brightness turned
            "qr_shown" => Nav::Return(Outcome::QrShown),
            "qr_toggle" => Nav::Return(Outcome::QrToggled),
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
            // the values are the policy's, and the one set is among them (`Settings::script_type`)
            "setting_script_type" => {
                let (values, _) = self.settings.policy.scripts();
                let index = values.iter().position(|v| *v == self.settings.script_type()).unwrap_or(0);
                Nav::To(View::SettingValue { setting: SettingValue { title: "Script Type".to_string(), values: values.to_vec(), index, kind: SettingKind::ScriptType } })
            }
            "words" => Nav::To(View::WordsEntry {
                entry: WordsEntry { words: Vec::new(), stage: WordsStage::Proceed, asked_done: false, passphrase: None, mnemonic: None },
            }),
            // the title of the upstream's capture (`QRCodeCapture.qr_capture_loop`)
            "qr_code" => Nav::To(View::QrCapture { title: "Press PAGE to toggle mode".to_string() }),
            "about" => Nav::To(View::Notice {
                notice: crate::view::Notice { text: crate::format::about_text(), kind: crate::view::NoticeKind::AboutText, until: None },
            }),
            "backup" => Nav::To(Ui::menu(Menu::Backup)),
            "backup_qr" => Nav::To(Ui::menu(Menu::BackupQr)),
            // `display_standard_qr`: the words, a plain QR with its title
            "backup_plaintext_qr" => {
                let words = self.wallet.as_ref().map(|w| w.mnemonic.to_string()).unwrap_or_default();
                Nav::To(View::QrCode { qr: QrCode::page("Plaintext QR".to_string(), words.into_bytes(), false) })
            }
            // `display_seed_qr`: the number of each word in the list, four digits
            "backup_seed_qr" => {
                let Some(wallet) = self.wallet.as_ref() else { return Nav::To(View::not_built("SeedQR", "no key is loaded")) };
                let numbers: String = wallet
                    .mnemonic
                    .split_whitespace()
                    .map(|word| format!("{:04}", specte_model::wordlist::words().iter().position(|w| *w == word).unwrap_or(0)))
                    .collect();
                // `SeedQRView.display_qr` with its transcript tools says a swipe changes the mode
                let mut qr = QrCode::seed("SeedQR\nSwipe to change mode".to_string(), numbers.into_bytes());
                qr.tools = true;
                Nav::To(View::QrCode { qr })
            }
            "public_key" => Nav::To(Ui::menu(Menu::PublicKey)),
            "pubkey_text_xpub" => self.pub_key_text(false),
            "pubkey_text_zpub" => self.pub_key_text(true),
            "pubkey_qr_xpub" => self.pub_key_qr(false),
            "pubkey_qr_zpub" => self.pub_key_qr(true),
            "wallet" => Nav::To(Ui::menu(Menu::Wallet)),
            // `Home.passphrase` asks before the editor opens, and makes the wallet anew with the passphrase
            "wallet_passphrase" => Nav::To(View::Prompt {
                prompt: Prompt { text: "Add or change wallet\npassphrase?".to_string(), header: None, answer: true, purpose: PromptPurpose::WalletPassphrase, toggled: false, redrawn: false },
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
            SettingKind::ScriptType => self.settings.script = setting.values[setting.index],
        }
    }

    /// The About page's QR (`Login.about`): the code encodes the address of the project
    /// alone; the hardware and the version are written under it.
    fn about_qr(&self) -> View {
        let title = "selfcustody.github.io/krux";
        let msg = format!("{title}\nHardware: amigo\nVersion: {}", t::VERSION);
        View::QrCode { qr: QrCode::page(msg, title.as_bytes().to_vec(), true) }
    }

    // ------------------------------------------------------------------ public keys and addresses

    /// The public key of the account, as text under a box (`PubkeyView._pub_key_text`), with
    /// the menu under it: "Save to SD card", disabled with no card, and "< Back".
    fn pub_key_text(&mut self, slip132: bool) -> Nav {
        let Some(shown) = self.account_pubkey(slip132) else {
            return Nav::To(View::not_built("Extended Public Key", "no key is loaded"));
        };
        // `info_text = "\n\n" + derivation_str(pretty=True) + "\n\n" + xpub`, as the display
        // breaks it in lines (`to_lines`): two blank, the path, a blank, the key in lines of
        // the columns of the panel; the menu starts a blank line under it
        let text = format!("\n\n{}\n\n{shown}", self.derivation_pretty());
        let info = crate::format::lines_of(&text);
        let height = (info.len() as i64 + 1) * t::FONT_HEIGHT;
        Nav::To(View::PubKeyText {
            info: crate::view::PubKeyText {
                info,
                fingerprint: self.fingerprint_pretty(),
                nav: MenuNav::new(MenuNav::max_lines_below(height, 2, false)),
                redrawn: false,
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
        Nav::To(View::QrCode { qr: QrCode::seed(title.to_string(), expression.into_bytes()) })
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
    /// "[<fingerprint>/84h/0h/0h]<xpub>", the fingerprint the one at `m/0`.
    fn key_expression(&mut self, slip132: bool) -> Option<String> {
        let pubkey = self.account_pubkey(slip132)?;
        let wallet = self.wallet.as_ref()?;
        // `Key.key_expression`: the fingerprint, then the path without its "m" (which
        // keeps its slash), then the key
        Some(format!("[{}{}]{}", wallet.fingerprint, &wallet.derivation[1..], pubkey))
    }

    /// The derivation as the screens write it (`Key.format_derivation(derivation, pretty=True)`):
    /// "↳ m/84'/0'/0'".
    fn derivation_pretty(&self) -> String {
        self.wallet.as_ref().map_or(String::new(), |w| format!("\u{21B3}\u{2009}{}", w.derivation))
    }

    /// The fingerprint as the screens write it (`Key.format_fingerprint(fp, pretty=True)`):
    /// "⊚ 73c5480d".
    fn fingerprint_pretty(&self) -> String {
        self.wallet.as_ref().map_or(String::new(), |w| crate::format::pretty_fingerprint(&w.fingerprint))
    }

    /// A page of the addresses of a branch (`Addresses.list_address_type`): the first page;
    /// the next ones by the range item at the end of the list.
    fn address_list(&mut self, branch: u32) -> Nav {
        let mut list = Addresses { branch, first: 0, addresses: Vec::new() };
        // a list that cannot be read says why, and does not stand there empty
        match self.refresh_addresses(&mut list) {
            Ok(()) => Nav::To(View::AddressList { list, nav: MenuNav::new(MenuNav::max_lines(1, false)) }),
            Err(e) => Nav::To(View::not_built("List Addresses", &e)),
        }
    }

    /// The addresses of the page, as the wallet derives them at the account's path
    /// (`Wallet.obtain_addresses`): the branch and the index, through the `Crypto` seam,
    /// with the key read and its wallet on the list first.
    fn refresh_addresses(&mut self, list: &mut Addresses) -> Result<(), String> {
        list.addresses.clear();
        let wallet = self.wallet.clone().ok_or("no key is loaded")?;
        let script = wallet.script.legacy_script().ok_or_else(|| format!("{} is not in this build", wallet.script.name()))?;
        self.load_for(&wallet)?;
        let request = |index: u32| format!("{script} {}/{}/{}", wallet.derivation, list.branch, index);
        for i in 0..Self::max_addresses() as u32 {
            let index = list.first + i;
            match self.crypto.show_address("showaddr", &request(index), wallet.network) {
                Ok(Some(shown)) if !shown.address.is_empty() => list.addresses.push(shown.address),
                Ok(_) => break,
                Err(e) => return Err(format!("error: {e}")),
            }
        }
        if list.addresses.is_empty() {
            return Err(format!("error: the key derived no address at {}", request(list.first)));
        }
        Ok(())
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
            if let Err(e) = self.refresh_addresses(list) {
                return Nav::To(View::not_built("List Addresses", &e));
            }
            return Nav::Stay;
        }
        let Some(address) = list.addresses.get(at).cloned() else { return Nav::Stay };
        // the title of the QR is the prefix of the list and the address as it is spaced
        let title = format!("{}.\u{2009}{}", list.first as usize + at, crate::format::format_address(&address));
        let mut qr = QrCode::seed(title, address.into_bytes());
        qr.address = true;
        Nav::To(View::QrCode { qr })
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

    /// Reads the key of the wallet into the crypto seam, where a screen asks the wallet of
    /// it, and puts its wallet on the device's list ([`Ui::register_wallet`]): the loader
    /// makes a default wallet of the key at every reading, which the one of the settings takes.
    fn load_for(&mut self, wallet: &Loaded) -> Result<(), String> {
        self.crypto.load_mnemonic(&wallet.mnemonic)?;
        self.crypto.set_passphrase(&wallet.passphrase)?;
        let coin = usize::from(wallet.network == "test");
        self.register_wallet(wallet.script, wallet.network, coin)
    }

    /// The key's wallet goes on the device's list, in the place of the default the loader
    /// makes, as the settings name it: the script type and the network. It is made by the
    /// seam the Specter device adds a wallet by (`device_wallet_descriptor`, then
    /// `add_wallet`, which checks that the key owns it): the addresses of the key are read
    /// against it (`showaddr` places the path on a wallet of the list), as nothing else of
    /// the Specter frontend is.
    fn register_wallet(&mut self, script: Script, network: &'static str, coin: usize) -> Result<(), String> {
        let kind = match script {
            Script::Legacy => "Legacy",
            Script::NestedSegwit => "Nested Segwit",
            Script::NativeSegwit | Script::Taproot => "Native Segwit",
        };
        let derivation = format!("m/{}h/{coin}h/0h", script.purpose());
        self.crypto.remove_wallet(WALLET_NAME);
        self.crypto.remove_wallet(DEFAULT_WALLET);
        // the key is the same on every network: the wallet goes on the list in the network
        // the device's wallet is on, whichever the settings say (the list checks the version
        // of the keys against the network the device was started with), the settings' first
        let mut last = Ok(());
        for name in [network, "main", "test", "regtest"] {
            last = self
                .crypto
                .device_wallet_descriptor(kind, &derivation, name)
                .and_then(|descriptor| match descriptor {
                    Some(descriptor) => self.crypto.add_wallet(WALLET_NAME, &descriptor),
                    None => Ok(()),
                });
            if last.is_ok() {
                return Ok(());
            }
            self.crypto.remove_wallet(WALLET_NAME);
        }
        last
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
                | View::PubKeyText { .. }
                | View::SettingValue { .. },
                Outcome::Esc,
            ) => Nav::Stay,
            // the menu over a QR code ends both ("< Back to Menu" is `MENU_EXIT` for the
            // caller); its other items hand the code what to do
            (View::QrCode { .. }, Outcome::Esc) => Nav::Return(Outcome::Esc),
            (View::QrCode { qr }, Outcome::QrToggled) => {
                qr.toggle();
                Nav::Stay
            }
            (View::QrCode { .. }, Outcome::QrShown) => Nav::Stay,
            // "Reboot" and "Restore factory settings" say Yes: the device starts over
            (View::Menu { .. }, Outcome::Prompt(PromptPurpose::Reboot, true) | Outcome::Prompt(PromptPurpose::FactorySettings, true)) => {
                Nav::Replace(View::PowerOff { text: text::REBOOTING.to_string() })
            }
            // "Shutdown" says Yes, from a menu or from the disclaimer's acknowledgment
            (
                View::Menu { .. } | View::DisclaimerAck { .. },
                Outcome::Prompt(PromptPurpose::Shutdown, true),
            ) => Nav::Replace(View::PowerOff { text: text::SHUTTING_DOWN.to_string() }),
            // "Add or change wallet passphrase?" said Yes: the editor of a passphrase, over the Wallet menu
            (View::Menu { .. }, Outcome::Prompt(PromptPurpose::WalletPassphrase, true)) => {
                let mnemonic = self.wallet.as_ref().map(|w| w.mnemonic.clone()).unwrap_or_default();
                Nav::To(View::PassphraseFlow { flow: PassphraseFlow { mnemonic, typed: None } })
            }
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
        let derivation = self.settings.derivation();
        // the policy as `generate_wallet_info` names it: a miniscript wallet of taproot
        // says so when it is the login that shows it
        let policy = match self.settings.policy {
            Policy::Miniscript if self.settings.script_type() == "Taproot - 48" => "TR Miniscript".to_string(),
            policy => policy.name().to_string(),
        };
        let mut info = vec![
            String::new(),
            network.to_string(),
            policy,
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
            // the fingerprint as the typed words show it: `⊚`, a thin space and the hex
            self.stack.push(View::editor(&self.stack_words(), &crate::format::pretty_fingerprint(&fingerprint)));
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
        // the single-sig policy has the single-sig script types only
        let script = Script::named(settings.script_type()).unwrap_or(Script::NativeSegwit);
        if script.legacy_script().is_none() {
            return Err(format!("{} is not in this build", script.name()));
        }
        self.crypto.load_mnemonic(mnemonic).map_err(|e| format!("error: {e}"))?;
        if let Err(e) = self.crypto.set_passphrase(&passphrase) {
            self.crypto.unload();
            return Err(format!("error: {e}"));
        }
        let coin = usize::from(settings.network == "test");
        if let Err(e) = self.register_wallet(script, settings.network, coin) {
            self.crypto.unload();
            return Err(format!("error: {e}"));
        }
        let fingerprint = self.crypto.answer("fingerprint", "", settings.network).unwrap_or_default();
        Ok(Loaded {
            mnemonic: mnemonic.clone(),
            passphrase,
            fingerprint,
            network: settings.network,
            script,
            // `DER_SINGLE` ("m/%dh/%dh/%dh", key.py:36): the three steps hardened, as the
            // upstream writes them (`Key.derivation`, also in its key expression)
            derivation: format!("m/{}h/{coin}h/0h", script.purpose()),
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

    /// The way an item of the menu that is up names, taken as a press on it takes it; the
    /// menu stays under the screen it opens.
    fn take(ui: &mut Ui, way: &'static str) {
        let nav = ui.flow(0, way, "");
        let top = ui.stack.pop().expect("a screen is up");
        ui.settle(nav, top);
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

    /// The script type follows the policy: `policy_type` is linked to `script_type`
    /// (`LinkedCategorySetting`), so after Multisig is chosen the Script Type page lists the
    /// multisig names and opens on the policy's own, and turned to a multisig type then back
    /// to Single-sig it opens on the single-sig default. The walk `p2_walk_05` stood
    /// unresolved in the comparison until this.
    #[test]
    fn the_script_type_follows_the_policy_type() {
        let mut ui = started();
        ui.stack.clear();
        ui.stack.push(Ui::menu(Menu::DefaultWallet));
        ui.key(Key::Press); // the first press wakes the buttons
        ui.key(Key::Key1); // Policy Type
        ui.key(Key::Press);
        assert_eq!(ui.snapshot().title, "Policy Type");
        assert_eq!(ui.snapshot().message, "Single-sig");
        ui.key(Key::Key1);
        assert_eq!(ui.snapshot().message, "Multisig");
        ui.key(Key::Press); // Go
        assert_eq!(ui.snapshot().state, "menu.settings.default_wallet");
        ui.key(Key::Key1); // Script Type
        ui.key(Key::Press);
        assert_eq!(ui.snapshot().title, "Script Type");
        assert_eq!(ui.snapshot().message, "Native Segwit - 48");
        ui.key(Key::Key2);
        assert_eq!(ui.snapshot().message, "Nested Segwit - 48");
        ui.key(Key::Press);
        ui.key(Key::Key2); // Policy Type again
        ui.key(Key::Press);
        assert_eq!(ui.snapshot().message, "Multisig");
        ui.key(Key::Key2);
        ui.key(Key::Press);
        ui.key(Key::Key1); // Script Type
        ui.key(Key::Press);
        // the multisig type kept is not one of the single-sig: the default is shown
        assert_eq!(ui.snapshot().message, "Native Segwit - 84");
        // the derivations the login shows for each (`Key.get_default_derivation`)
        assert_eq!(Settings::default().derivation(), "m/84h/0h/0h");
        assert_eq!(Settings { policy: Policy::MultiSig, ..Settings::default() }.derivation(), "m/48h/0h/0h/2h");
        assert_eq!(Settings { policy: Policy::MultiSig, script: "Legacy - 45", ..Settings::default() }.derivation(), "m/45h");
        assert_eq!(Settings { policy: Policy::Miniscript, ..Settings::default() }.derivation(), "m/48h/0h/0h/2h");
        assert_eq!(Settings { network: "test", ..Settings::default() }.derivation(), "m/84h/1h/0h");
    }

    /// The account key and the first addresses of the mnemonic of the stories are those of
    /// the test vector of BIP-84 (bitcoin/bips, bip-0084.mediawiki, read on 2027-01-01); embit,
    /// the library of the upstream, says the same. The three steps of the account's path
    /// are hardened: a coin-type step that is not sends the key elsewhere, and nothing on the
    /// screens says so.
    #[test]
    fn the_account_key_and_the_addresses_are_those_of_the_bip84_vector() {
        const XPUB: &str = "xpub6CatWdiZiodmUeTDp8LT5or8nmbKNcuyvz7WyksVFkKB4RHwCD3XyuvPEbvqAQY3rAPshWcMLoP2fMFMKHPJ4ZeZXYVUhLv1VMrjPC7PW6V";
        const ZPUB: &str = "zpub6rFR7y4Q2AijBEqTUquhVz398htDFrtymD9xYYfG1m4wAcvPhXNfE3EfH1r1ADqtfSdVCToUG868RvUUkgDKf31mGDtKsAYz2oz2AGutZYs";
        let mut ui = started();
        ui.load_words("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about").expect("the words of the stories");
        assert_eq!(ui.wallet().map(|w| w.derivation.as_str()), Some("m/84h/0h/0h"));
        for (way, key) in [("pubkey_text_xpub", XPUB), ("pubkey_text_zpub", ZPUB)] {
            take(&mut ui, way);
            let View::PubKeyText { info, .. } = ui.view() else { panic!("{way}: {:?}", states(&ui)) };
            let text = info.info.join("\n");
            assert!(text.contains("↳\u{2009}m/84h/0h/0h"), "{way}: {text}");
            // the key in lines of the columns of the panel (25), nine lines for the menu under it
            assert_eq!(info.info.len(), 9, "{way}: {text}");
            let pieces: Vec<String> = (0..5).map(|i| key[i * 25..(i * 25 + 25).min(key.len())].to_string()).collect();
            assert_eq!(info.info[4..9], pieces[..], "{way}: {text}");
            ui.stack.pop();
        }
        take(&mut ui, "pubkey_qr_xpub");
        let View::QrCode { qr, .. } = ui.view() else { panic!("{:?}", states(&ui)) };
        assert_eq!(qr.data, format!("[73c5da0a/84h/0h/0h]{XPUB}").as_bytes());
        assert_eq!(qr.style, QrStyle::Seed);
        // the code is drawn whole, its title a padding under the QR offset of the display
        let draws = ui.draws();
        assert!(draws.iter().any(|d| matches!(d, crate::layout::Draw::Text { y: 335, text, .. } if text == "XPUB")), "{draws:?}");
        assert!(!draws.iter().any(|d| matches!(d, crate::layout::Draw::Text { text, .. } if text.contains("brightness"))), "{draws:?}");
        // the buttons wake on the first press (the device has a touch); ENTER: the menu
        // of the QR, in the order of the upstream
        ui.key(Key::Press);
        ui.key(Key::Press);
        assert_eq!(ui.snapshot().state, "menu.qr_export", "{:?}", states(&ui));
        assert_eq!(ui.snapshot().buttons.iter().map(|b| b.text.as_str()).collect::<Vec<_>>(), ["Return to QR Viewer", "Toggle Brightness", "Save QR Image to SD Card", "Print as QR", "< Back to Menu"]);
        // "Return to QR Viewer": the code again, whole
        ui.key(Key::Press);
        let View::QrCode { qr, .. } = ui.view() else { panic!("{:?}", states(&ui)) };
        assert_eq!(qr.style, QrStyle::Seed);
        assert!(ui.draws().iter().any(|d| matches!(d, crate::layout::Draw::Text { y: 335, text, .. } if text == "XPUB")), "{:?}", ui.draws());
        // the menu again, "Toggle Brightness": the code is drawn with its brightness turned
        ui.key(Key::Press);
        ui.key(Key::Key1);
        ui.key(Key::Press);
        let View::QrCode { qr, .. } = ui.view() else { panic!("{:?}", states(&ui)) };
        assert_eq!(qr.white, Some(true));
        // the menu a third time, on its first item again: PAGE_PREV wraps to "< Back to
        // Menu", and the screen ends: the menu the code was opened from is up (Home here,
        // the way being taken by its name)
        ui.key(Key::Press);
        ui.key(Key::Key2);
        ui.key(Key::Press);
        assert_eq!(ui.snapshot().buttons.iter().map(|b| b.text.as_str()).collect::<Vec<_>>(), ["Backup Mnemonic", "Extended Public Key", "Wallet", "Address", "Sign", "Reboot"]);
        for (way, first) in [("addresses_receive", "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu"), ("addresses_change", "bc1q8c6fshw2dlwun7ekn9qwf37cu2rn755upcp6el")] {
            take(&mut ui, way);
            let View::AddressList { list, .. } = ui.view() else { panic!("{way}: {:?}", states(&ui)) };
            assert_eq!(list.addresses.first().map(String::as_str), Some(first), "{way}");
            assert_eq!(list.addresses.len(), Ui::max_addresses());
            // the first address as a code: its title the number of the list and the address
            // spaced, the words of the title one in two drawn in the highlight colour
            let title = format!("{}.\u{2009}{}", list.first, crate::format::format_address(&list.addresses[0]));
            ui.key(Key::Press);
            let View::QrCode { qr, .. } = ui.view() else { panic!("{way}: {:?}", states(&ui)) };
            assert_eq!(qr.title, title, "{way}");
            assert!(qr.address);
            let draws = ui.draws();
            let words: Vec<(i64, i64, String)> = draws
                .iter()
                .filter_map(|d| match d {
                    crate::layout::Draw::Text { x, y, text } => Some((*x, *y, text.clone())),
                    _ => None,
                })
                .collect();
            // "0. bc1q cr8t e4kr 609g cawu tmrz a0j4 xv80 jy8z 306f yu": three lines, as the
            // reference recorded them (the x of the Amigo, from the right)
            let expected = [
                (28, 335, "0.\u{2009}bc1q cr8t e4kr 609g".to_string()),
                (16, 359, "cawu tmrz a0j4 xv80 jy8z".to_string()),
                (118, 383, "306f yu".to_string()),
                (208, 335, "bc1q".to_string()),
                (88, 335, "e4kr".to_string()),
                (256, 359, "cawu".to_string()),
                (136, 359, "a0j4".to_string()),
                (16, 359, "jy8z".to_string()),
                (118, 383, "yu".to_string()),
            ];
            if way == "addresses_receive" {
                for e in expected {
                    assert!(words.contains(&e), "{way}: {e:?} not in {words:?}");
                }
            } else {
                // the change branch: its own address in its three lines, and as many words drawn again
                assert!(words.contains(&(28, 335, "0.\u{2009}bc1q 8c6f shw2 dlwu".to_string())), "{way}: {words:?}");
                // its three lines and six words drawn again
                assert_eq!(words.len(), 9, "{way}: {words:?}");
            }
            ui.stack.pop();
            ui.stack.pop();
        }
    }

    /// A finger on the editor's Esc asks whether to leave it, and one on Go brings the
    /// wallet's information: the regions under the two words pass their own index, as the
    /// buttons do, wherever they stand among the rows of the panel.
    #[test]
    fn a_finger_on_the_editors_esc_asks_and_one_on_go_brings_the_wallet() {
        let to_editor = |ui: &mut Ui| {
            take(ui, "load_mnemonic");
            take(ui, "qr_code");
            assert_eq!(ui.scan("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"), Scanned::Taken);
            let View::Editor { editor } = ui.view() else { panic!("{:?}", states(&ui)) };
            assert!(editor.valid);
        };
        let mut ui = started();
        to_editor(&mut ui);
        let _ = ui.widgets();
        assert_eq!(ui.tap_of_button(12), Some(Tap::Choose(24)), "the row after the twelve words is Esc");
        assert_eq!(ui.tap_of_button(13), Some(Tap::Choose(25)), "and the last row is Go");
        ui.tap(Tap::Choose(24));
        let View::Prompt { prompt } = ui.view() else { panic!("{:?}", states(&ui)) };
        assert_eq!(prompt.purpose, PromptPurpose::EscEditor);
        // No keeps the editor up, Yes leaves it
        ui.tap(Tap::Choose(0));
        assert!(matches!(ui.view(), View::Editor { editor } if editor.valid), "{:?}", states(&ui));
        ui.tap(Tap::Choose(24));
        ui.tap(Tap::Choose(1));
        assert!(!matches!(ui.view(), View::Editor { .. }), "{:?}", states(&ui));
        let mut ui = started();
        to_editor(&mut ui);
        ui.tap(Tap::Choose(25));
        assert_eq!(states(&ui), ["menu.login", "menu.load_mnemonic", "load.words", "login.wallet_info"], "{:?}", states(&ui));
    }

    /// Under a finger the editor draws the lines between its rows and the one down the
    /// middle under Esc and Go, where the panel's display mirrors a line a pixel in.
    #[test]
    fn the_editor_under_a_finger_draws_its_rows_and_the_middle_line_as_the_upstream_does() {
        let mut ui = started();
        take(&mut ui, "load_mnemonic");
        take(&mut ui, "qr_code");
        assert_eq!(ui.scan("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"), Scanned::Taken);
        let lines = |ui: &Ui| -> Vec<(i64, i64, i64, i64)> {
            crate::layout::draws(t::WIDTH, t::HEIGHT, ui.view(), ui)
                .iter()
                .filter_map(|d| match d {
                    crate::layout::Draw::Line { x0, y0, x1, y1, .. } => Some((*x0, *y0, *x1, *y1)),
                    _ => None,
                })
                .collect()
        };
        // no button was pressed since the start: the buttons are asleep and the lines are up
        // thirteen from the header (58) a row (30) apart, from 5 to 315 mirrored a pixel
        // in, and the one down the middle, a line of text high under the words
        let rows: Vec<(i64, i64, i64, i64)> = (0..=12).map(|i| (4, 58 + 30 * i, 314, 58 + 30 * i)).collect();
        let expected = [rows, vec![(159, 436, 159, 460)]].concat();
        assert_eq!(lines(&ui), expected, "{:?}", crate::layout::draws(t::WIDTH, t::HEIGHT, ui.view(), &ui));
        ui.tap(Tap::Choose(24));
        ui.tap(Tap::Choose(0));
        assert_eq!(lines(&ui), expected, "{:?}", crate::layout::draws(t::WIDTH, t::HEIGHT, ui.view(), &ui));
        // the first press wakes the buttons and is no key of the screen: the lines of the
        // touch are gone, and the editor is still up
        assert!(ui.key(Key::Key1));
        assert!(lines(&ui).is_empty(), "{:?}", crate::layout::draws(t::WIDTH, t::HEIGHT, ui.view(), &ui));
        assert!(matches!(ui.view(), View::Editor { editor } if editor.valid), "{:?}", states(&ui));
    }

    /// A plaintext mnemonic QR is read into the editor, as the upstream reads it
    /// (`load_key_from_qr_code`, mnemonic_loader.py:59-131), with the title of the capture
    /// where it draws it (`qr_capture_loop`); any other frame says it is not built; a frame
    /// with no scan open is not taken.
    #[test]
    fn a_plain_mnemonic_qr_is_read_into_the_editor_and_any_other_frame_says_it_is_not_built() {
        let twelve = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
        // the twenty-four words of the stories: the entropy of all zeros in 32 bytes (`abandon` ×23, `art`)
        for (words, count) in [(twelve.to_string(), 12), ( format!("{} art", vec!["abandon"; 23].join(" ")), 24)] {
            let mut ui = started();
            take(&mut ui, "load_mnemonic");
            take(&mut ui, "qr_code");
            assert!(ui.scan_open());
            let drawn = crate::layout::draws(t::WIDTH, t::HEIGHT, ui.view(), &ui);
            let title = drawn.iter().find_map(|d| match d {
                crate::layout::Draw::Text { x, y, text } => Some((*x, *y, text.clone())),
                _ => None,
            });
            // "Press PAGE to toggle mode", centred a line over the last two of the panel
            assert_eq!(title, Some((10, t::BOTTOM_LINE - 2 * t::FONT_HEIGHT, "Press PAGE to toggle mode".to_string())), "{count} words: {drawn:?}");
            assert_eq!(ui.scan(&words), Scanned::Taken);
            let View::Editor { editor } = ui.view() else { panic!("{count} words: {:?}", states(&ui)) };
            assert_eq!(editor.words.len(), count);
            // the fingerprint as the typed words show it
            assert!(editor.valid && editor.fingerprint.starts_with("\u{229A}\u{2009}"), "{count} words: {:?} valid {}", editor.fingerprint, editor.valid);
        }
        let mut ui = started();
        take(&mut ui, "load_mnemonic");
        take(&mut ui, "qr_code");
        assert_eq!(ui.scan("hello world, not a mnemonic"), Scanned::Taken);
        assert_eq!(ui.view().state(), "not_built");
        // no scan is open: a frame is not taken
        assert_eq!(ui.scan(twelve), Scanned::NoScan);
    }

    /// A finger on "No" answers No: the touch regions of a prompt are bound as the panel
    /// shows its words, mirrored — No on the right of the panel, Yes on its left — as the
    /// upstream takes its index (`Page.prompt`: 0 is No, 1 is Yes).
    #[test]
    fn a_finger_on_no_of_a_prompt_answers_no() {
        // the Factory Settings prompt, over the Settings menu
        let to_prompt = |ui: &mut Ui| {
            take(ui, "settings");
            take(ui, "factory_settings");
            let View::Prompt { prompt } = ui.view() else { panic!("{:?}", states(&ui)) };
            assert_eq!(prompt.purpose, PromptPurpose::FactorySettings);
        };
        let mut ui = started();
        to_prompt(&mut ui);
        // the words as the panel shows them: No on the right, Yes on the left, and each
        // region under its word (the bindings are those of the widgets last laid out)
        let widgets = ui.widgets();
        assert_eq!(ui.tap_of_button(0), Some(Tap::Choose(0)), "the first row of the panel is No");
        assert_eq!(ui.tap_of_button(1), Some(Tap::Choose(1)), "the second row is Yes");
        let (no_x0, no_w, yes_x0, yes_w) = (widgets.buttons[0].x, widgets.buttons[0].w, widgets.buttons[1].x, widgets.buttons[1].w);
        assert!(no_x0 > yes_x0, "No at {no_x0}, Yes at {yes_x0}");
        let drawn = crate::layout::draws(t::WIDTH, t::HEIGHT, ui.view(), &ui);
        let place = |word: &str| drawn.iter().find_map(|d| match d {
            crate::layout::Draw::Text { x, text, .. } if text == word => Some(*x),
            _ => None,
        });
        let (no_x, yes_x) = (place("No").expect("No is drawn"), place("Yes").expect("Yes is drawn"));
        assert!(no_x >= no_x0 && yes_x >= yes_x0 && yes_x < yes_x0 + yes_w, "No drawn at {no_x} (region {no_x0}..{}), Yes at {yes_x} (region {yes_x0}..{})", no_x0 + no_w, yes_x0 + yes_w);
        ui.tap(Tap::Choose(0));
        assert_eq!(states(&ui), ["menu.login", "menu.settings"], "No left the Settings menu up: {:?}", states(&ui));
        // Yes reboots the device, as the upstream's factory reset does
        let mut ui = started();
        to_prompt(&mut ui);
        ui.tap(Tap::Choose(1));
        assert_eq!(states(&ui), ["menu.login", "power.off"], "Yes did not reboot: {:?}", states(&ui));
    }
}
