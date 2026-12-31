//! The frontend as the device drives it: the controller of the upstream
//! (src/seedsigner/controller.py:238-375) over the views of [`crate::view`], the seeds the
//! device holds, and the settings. The device gives it a press of a button
//! ([`Ui::key`]), a tap on the panel ([`Ui::tap`]), a frame of the camera ([`Ui::scan`])
//! and the passing of time; it takes from it the screen to draw ([`Ui::snapshot`],
//! [`Ui::widgets`]).
//!
//! What the wallet knows comes through the `Crypto` seam and from nowhere else: the words
//! typed are read by the wallet core (`mnemonic_is_valid`, `load_mnemonic`), the
//! fingerprint is its answer, and the passphrase is set through it. The frontend keeps the
//! words of a seed in its memory only as long as the seed is loaded, wiped when it is let
//! go of ([`zeroize`]), and never says them to a screen: a snapshot carries what the user
//! can read off the panel and nothing typed in secret (the passphrase is a count of its
//! characters, the letters of a word being typed are the words that match them).

use alloc::boxed::Box;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;

use specte_model::input::Key;
use specte_model::{Clock, Crypto, Snapshot};
use zeroize::Zeroizing;

use crate::nav::{is_click, Done, Exit, KeyKind, ListNav, WordEntry};
use crate::view::{Denomination, Nav, PassphraseEntry, PassphrasePolicy, Seed, Setting, Settings, View, Words};

/// What a tap on the panel does on a screen: the frontend lays a screen out and says what
/// each thing it drew is for ([`Ui::widgets`]); the device finds what a tap lands on and
/// hands it back as one of these.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Tap {
    /// The button at this index of the screen's list (or grid).
    Choose(usize),
    /// The back arrow of the top bar.
    Back,
    /// The power button of the top bar.
    Power,
    /// The key of the keyboard under the tap, by its index among the keys of the screen.
    Key(usize),
    /// The word of the candidate list at this index.
    Candidate(usize),
    /// One of the buttons drawn beside a keyboard, worked by a button beside the joystick.
    Soft(crate::nav::SoftKey),
}

/// What became of a frame the camera read.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Scanned {
    /// The frame was taken; the screen says what it was.
    Taken,
    /// No scan is open.
    NoScan,
}

pub struct Ui {
    crypto: Box<dyn Crypto>,
    clock: Box<dyn Clock>,
    width: i64,
    height: i64,
    /// the screens on the way back, the one that is up at the end
    stack: Vec<View>,
    seeds: Vec<Seed>,
    pub settings: Settings,
    /// the version the Version screen says
    pub version: String,
    /// the layouts of the screen that is up: what a tap on each thing does
    taps: Vec<(crate::layout::Thing, Tap)>,
}

impl Ui {
    /// The frontend on a panel of `width` by `height`, with the wallet behind `crypto`, the
    /// clock `clock`, on the network `network`, starting at its Home screen.
    pub fn new(crypto: Box<dyn Crypto>, clock: Box<dyn Clock>, network: &str, width: i64, height: i64) -> Ui {
        Ui {
            crypto,
            clock,
            width,
            height,
            stack: vec![View::home()],
            seeds: Vec::new(),
            settings: Settings::new(network),
            version: "0.1.0".to_string(),
            taps: Vec::new(),
        }
    }

    pub fn width(&self) -> i64 {
        self.width
    }

    pub fn height(&self) -> i64 {
        self.height
    }

    pub fn now_ns(&mut self) -> u64 {
        self.clock.now_ns()
    }

    /// The network the device is on.
    pub fn network(&self) -> &str {
        &self.settings.network
    }

    /// The screen that is up.
    pub fn view(&self) -> &View {
        self.stack.last().expect("a view is always up")
    }

    /// The screens on the way back.
    pub fn depth(&self) -> usize {
        self.stack.len()
    }

    /// Where the cursor of the keyboard of the screen that is up is (the row, the column),
    /// for a harness that plays the joystick; `None` on a screen without a keyboard.
    pub fn cursor(&self) -> Option<(usize, usize)> {
        match self.view() {
            View::MnemonicEntry { word, .. } => Some((word.keyboard().row, word.keyboard().col)),
            View::Passphrase { entry, .. } => Some((entry.keyboard.row, entry.keyboard.col)),
            _ => None,
        }
    }

    /// The seeds in the memory of the device.
    pub fn seeds(&self) -> &[Seed] {
        &self.seeds
    }

    /// How many seeds the device holds.
    pub fn seed_count(&self) -> usize {
        self.seeds.len()
    }

    /// The device starts over: every seed is let go of, and the Home screen is up.
    pub fn start_over(&mut self) {
        self.seeds.clear();
        self.stack.clear();
        self.stack.push(View::home());
    }

    /// Puts the view that was run back where the way it ends says: on top of the way back
    /// under the next one, in place for a screen that replaces it, or nowhere where the user
    /// went back.
    fn follow(&mut self, view: View, nav: Nav) {
        match nav {
            Nav::Stay => self.stack.push(view),
            Nav::To(next) => {
                self.stack.push(view);
                self.stack.push(next);
            }
            Nav::Replace(next) => self.stack.push(next),
            Nav::Back => {
                if self.stack.is_empty() {
                    self.stack.push(View::home());
                }
            }
            Nav::ClearTo(next) => {
                self.stack.clear();
                self.stack.push(next);
            }
        }
    }

    /// A press of a button of the device. `false` where the frontend does not know the
    /// screen that is up (it is never so).
    pub fn key(&mut self, key: Key) -> bool {
        let Some(mut view) = self.stack.pop() else {
            self.stack.push(View::home());
            return false;
        };
        let nav = self.run(&mut view, key);
        self.follow(view, nav);
        true
    }

    /// A tap on the panel, on the thing the device found under it.
    pub fn tap(&mut self, tap: Tap) -> bool {
        let Some(mut view) = self.stack.pop() else {
            self.stack.push(View::home());
            return false;
        };
        let nav = self.run_tap(&mut view, tap);
        self.follow(view, nav);
        true
    }

    fn run(&mut self, view: &mut View, key: Key) -> Nav {
        match view {
            View::Home { nav } => match nav.key(key, 4, false, true) {
                Some(Done::Choose(0)) => Nav::To(View::Scan {
                    title: "Scan a QR code".to_string(),
                }),
                Some(Done::Choose(1)) => Nav::To(View::SeedsMenu {
                    nav: ListNav::new(),
                }),
                Some(Done::Choose(2)) => Nav::To(View::Tools {
                    nav: ListNav::new(),
                }),
                Some(Done::Choose(3)) => Nav::To(View::settings()),
                Some(Done::Power) | Some(Done::Back) => Nav::To(View::PowerOptions {
                    nav: ListNav::new(),
                }),
                None => Nav::Stay,
                _ => Nav::Stay,
            },
            View::PowerOptions { nav } => match nav.key(key, 2, true, false) {
                Some(Done::Back) => Nav::Back,
                Some(Done::Choose(0)) => Nav::Replace(View::PowerOff),
                Some(Done::Choose(1)) => Nav::Replace(View::PowerOff),
                None => Nav::Stay,
                _ => Nav::Stay,
            },
            View::PowerOff => {
                if is_click(key) {
                    Nav::Back
                } else {
                    Nav::Stay
                }
            }
            View::SeedsMenu { nav } => {
                let len = self.seeds.len() + 1;
                match nav.key(key, len, true, false) {
                    Some(Done::Back) => Nav::Back,
                    Some(Done::Choose(i)) if i + 1 == len => Nav::To(View::LoadSeed {
                        nav: ListNav::new(),
                    }),
                    Some(Done::Choose(i)) => Nav::To(View::SeedOptions {
                        seed: i,
                        nav: ListNav::new(),
                    }),
                    None => Nav::Stay,
                    _ => Nav::Stay,
                }
            }
            View::LoadSeed { nav } => match nav.key(key, 3, true, false) {
                Some(Done::Back) => Nav::Back,
                Some(Done::Choose(0)) => Nav::To(View::Scan {
                    title: "Scan a SeedQR".to_string(),
                }),
                Some(Done::Choose(i)) => Nav::To(View::MnemonicEntry {
                    num_words: if i == 1 { 12 } else { 24 },
                    words: Zeroizing::new(Vec::new()),
                    index: 0,
                    word: WordEntry::new(),
                }),
                None => Nav::Stay,
                _ => Nav::Stay,
            },
            View::SeedOptions { seed, nav } => {
                let seed = *seed;
                let items = self.seed_options(seed);
                match nav.key(key, items.len(), true, false) {
                    Some(Done::Back) => Nav::Back,
                    Some(Done::Choose(i)) => match items[i] {
                        SeedOption::ScanTransaction => Nav::To(View::Scan {
                            title: "Scan Transaction".to_string(),
                        }),
                        SeedOption::ExportXpub => self.export_xpub(seed),
                        SeedOption::AddressExplorer => Nav::To(View::not_implemented("Address explorer")),
                        SeedOption::BackupSeed => Nav::To(View::BackupMenu {
                            seed,
                            nav: ListNav::new(),
                        }),
                        SeedOption::DiscardSeed => Nav::To(View::DiscardSeed {
                            seed,
                            nav: ListNav::new(),
                        }),
                    },
                    None => Nav::Stay,
                    _ => Nav::Stay,
                }
            }
            View::DiscardSeed { seed, nav } => match nav.key(key, 2, true, false) {
                Some(Done::Back) | Some(Done::Choose(0)) => Nav::Back,
                Some(Done::Choose(1)) => {
                    self.seeds.remove(*seed);
                    self.unload_if_last();
                    Nav::ClearTo(View::SeedsMenu {
                        nav: ListNav::new(),
                    })
                }
                None => Nav::Stay,
                _ => Nav::Stay,
            },
            View::MnemonicEntry { num_words, words, index, word } => {
                match key {
                    Key::Press | Key::Key1 | Key::Key2 | Key::Key3 => {
                        if word.top_nav {
                            // the back arrow of the top bar: back one word, or out of the entry
                            if key != Key::Press {
                                return Nav::Stay;
                            }
                            if *index == 0 {
                                return Nav::Back;
                            }
                            let again = View::MnemonicEntry {
                                num_words: *num_words,
                                words: words.clone(),
                                index: *index - 1,
                                word: WordEntry::from_word(words.get(*index - 1).map_or("", |w| w.as_str())),
                            };
                            return Nav::Replace(again);
                        }
                        let Some(chosen) = word.act(key) else {
                            return Nav::Stay;
                        };
                        if *index < words.len() {
                            words[*index] = chosen.to_string();
                        } else {
                            words.push(chosen.to_string());
                        }
                        if *index + 1 == *num_words {
                            return self.mnemonic_done(*num_words, words.clone());
                        }
                        Nav::Replace(View::MnemonicEntry {
                            num_words: *num_words,
                            words: words.clone(),
                            index: *index + 1,
                            word: WordEntry::new(),
                        })
                    }
                    _ => {
                        if word.top_nav {
                            match key {
                                Key::Down => word.enter(Exit::Top),
                                Key::Up => word.enter(Exit::Bottom),
                                _ => {}
                            }
                            word.top_nav = false;
                            return Nav::Stay;
                        }
                        if word.r#move(key).is_some() {
                            word.top_nav = true;
                        }
                        Nav::Stay
                    }
                }
            }
            View::MnemonicInvalid { num_words, words, nav } => match nav.key(key, 2, false, false) {
                Some(Done::Choose(0)) => Nav::Replace(View::MnemonicEntry {
                    num_words: *num_words,
                    words: words.clone(),
                    index: 0,
                    word: WordEntry::from_word(words.first().map_or("", |w| w.as_str())),
                }),
                Some(Done::Choose(1)) => Nav::ClearTo(View::home()),
                None => Nav::Stay,
                _ => Nav::Stay,
            },
            View::FinalizeSeed { seed, nav } => {
                let len = match self.settings.passphrase {
                    PassphrasePolicy::Disabled => 1,
                    _ => 2,
                };
                match nav.key(key, len, true, false) {
                    Some(Done::Back) => Nav::Back,
                    // "Done" ends the flow and returns to the seed's menu with nothing
                    // behind it (seed_views.py:303-344: clear_history)
                    Some(Done::Choose(0)) => Nav::ClearTo(View::SeedOptions {
                        seed: *seed,
                        nav: ListNav::new(),
                    }),
                    Some(Done::Choose(1)) => Nav::To(View::Passphrase {
                        seed: *seed,
                        entry: PassphraseEntry::new(),
                    }),
                    None => Nav::Stay,
                    Some(_) => Nav::Stay,
                }
            }
            View::Passphrase { seed, entry } => {
                match key {
                    Key::Key3 => {
                        // save: the passphrase is the seed's
                        let typed = Zeroizing::new(entry.entry.text().to_string());
                        self.set_passphrase(*seed, typed);
                        Nav::Replace(View::ReviewPassphrase {
                            seed: *seed,
                            nav: ListNav::new(),
                        })
                    }
                    Key::Key1 => {
                        entry.toggle_case();
                        Nav::Stay
                    }
                    Key::Key2 => {
                        entry.next_page();
                        Nav::Stay
                    }
                    Key::Up => {
                        if entry.top_nav {
                            // already on the back arrow: no further up
                        } else if entry.keyboard.row == 0 {
                            entry.top_nav = true;
                        } else {
                            entry.keyboard.r#move(Key::Up);
                        }
                        Nav::Stay
                    }
                    Key::Down => {
                        if entry.top_nav {
                            entry.top_nav = false;
                            entry.keyboard.enter(crate::nav::Exit::Top);
                        } else {
                            entry.keyboard.r#move(Key::Down);
                        }
                        Nav::Stay
                    }
                    // the back arrow out of the entry asks whether the passphrase is
                    // skipped (seed_views.py:348-412)
                    Key::Press if entry.top_nav => Nav::Replace(View::PassphraseExit {
                        seed: *seed,
                        nav: ListNav::new(),
                    }),
                    Key::Press => {
                        entry.press();
                        Nav::Stay
                    }
                    _ => {
                        if !entry.top_nav {
                            entry.keyboard.r#move(key);
                        }
                        Nav::Stay
                    }
                }
            }
            View::PassphraseExit { seed, nav } => match nav.key(key, 2, false, false) {
                Some(Done::Choose(0)) => Nav::Replace(View::Passphrase {
                    seed: *seed,
                    entry: PassphraseEntry::new(),
                }),
                Some(Done::Choose(1)) => Nav::Replace(View::SeedOptions {
                    seed: *seed,
                    nav: ListNav::new(),
                }),
                _ => Nav::Stay,
            },
            View::ReviewPassphrase { seed, nav } => match nav.key(key, 2, true, false) {
                Some(Done::Back) | Some(Done::Choose(0)) => Nav::Replace(View::Passphrase {
                    seed: *seed,
                    entry: PassphraseEntry::new(),
                }),
                Some(Done::Choose(1)) => Nav::ClearTo(View::SeedOptions {
                    seed: *seed,
                    nav: ListNav::new(),
                }),
                None => Nav::Stay,
                Some(_) => Nav::Stay,
            },
            View::BackupMenu { seed, nav } => match nav.key(key, 2, true, false) {
                Some(Done::Back) => Nav::Back,
                Some(Done::Choose(0)) => Nav::To(View::SeedWordsWarning {
                    seed: *seed,
                    nav: ListNav::new(),
                }),
                Some(Done::Choose(1)) => Nav::To(View::not_implemented("Export as SeedQR")),
                None => Nav::Stay,
                Some(_) => Nav::Stay,
            },
            View::SeedWordsWarning { seed, nav } => match nav.key(key, 1, false, false) {
                Some(Done::Choose(0)) => Nav::Replace(View::SeedWords {
                    seed: *seed,
                    page: 0,
                    nav: ListNav::new(),
                }),
                None => Nav::Stay,
                Some(_) => Nav::Stay,
            },
            View::SeedWords { seed, page, nav } => {
                let words = self.seeds[*seed].words;
                let pages = words.div_ceil(4);
                let last = *page + 1 >= pages;
                let len = if last { 1 } else { 2 };
                match nav.key(key, len, true, false) {
                    Some(Done::Back) => Nav::Back,
                    Some(Done::Choose(0)) if !last => {
                        *page += 1;
                        *nav = ListNav::new();
                        Nav::Stay
                    }
                    Some(Done::Choose(_)) => Nav::Back,
                    None => Nav::Stay,
                    _ => Nav::Stay,
                }
            }
            View::Settings { advanced, nav } => {
                let menu: &[Setting] = Setting::at(*advanced);
                match nav.key(key, menu.len(), true, false) {
                Some(Done::Back) => Nav::Back,
                Some(Done::Choose(i)) => match menu[i] {
                    Setting::Advanced => Nav::To(View::Settings {
                        advanced: true,
                        nav: ListNav::new(),
                    }),
                    Setting::Version => Nav::To(View::Version {
                        nav: ListNav::new(),
                    }),
                    s if s.enabled() => Nav::To(View::SettingValue {
                        setting: s,
                        nav: ListNav::new(),
                    }),
                    s => Nav::To(View::not_implemented(s.label())),
                },
                None => Nav::Stay,
                _ => Nav::Stay,
                }
            }
            View::SettingValue { setting, nav } => {
                let (labels, _current) = self.setting_values(*setting);
                match nav.key(key, labels.len(), true, false) {
                    Some(Done::Back) => Nav::Back,
                    Some(Done::Choose(i)) => {
                        self.set_setting(*setting, i);
                        Nav::Stay
                    }
                    None => Nav::Stay,
                    _ => Nav::Stay,
                }
            }
            View::Version { nav } => match nav.key(key, 1, true, false) {
                Some(Done::Back) | Some(Done::Choose(0)) => Nav::Back,
                None => Nav::Stay,
                _ => Nav::Stay,
            },
            View::Tools { nav } => {
                const TOOLS: [&str; 5] = [
                    "New seed (camera)",
                    "New seed (dice)",
                    "Calc 12th/24th word",
                    "Address explorer",
                    "Verify address",
                ];
                match nav.key(key, TOOLS.len(), true, false) {
                    Some(Done::Back) => Nav::Back,
                    Some(Done::Choose(i)) => Nav::To(View::not_implemented(TOOLS[i])),
                    None => Nav::Stay,
                    _ => Nav::Stay,
                }
            }
            View::Warning { buttons, nav, .. } => {
                let len = buttons.len();
                match nav.key(key, len, false, false) {
                    Some(Done::Choose(_)) => Nav::Back,
                    None => Nav::Stay,
                    Some(_) => Nav::Stay,
                }
            }
            View::NotImplemented { nav, .. } => match nav.key(key, 1, true, false) {
                Some(Done::Back) | Some(Done::Choose(0)) => Nav::ClearTo(View::home()),
                None => Nav::Stay,
                Some(_) => Nav::Stay,
            },
            View::Error { nav, .. } => match nav.key(key, 1, true, false) {
                Some(Done::Back) | Some(Done::Choose(0)) => Nav::ClearTo(View::home()),
                None => Nav::Stay,
                Some(_) => Nav::Stay,
            },
            View::Scan { .. } => match key {
                // the camera screen goes back with left or right (scan_screens.py:263-265)
                Key::Left | Key::Right => Nav::Back,
                _ => Nav::Stay,
            },
            View::XpubDetails { seed, nav, .. } => match nav.key(key, 1, true, false) {
                Some(Done::Back) | Some(Done::Choose(0)) => {
                    let _ = seed;
                    Nav::Back
                }
                None => Nav::Stay,
                Some(_) => Nav::Stay,
            },
        }
    }

    fn run_tap(&mut self, view: &mut View, tap: Tap) -> Nav {
        // A tap chooses what it lands on, as a click on the focused button would: the focus
        // goes to what was tapped, then the click is made. What a tap cannot do (scroll a
        // list with a finger, hold a key) it does not pretend to.
        match tap {
            Tap::Choose(i) => {
                view.select(i);
                self.run(view, Key::Press)
            }
            Tap::Back | Tap::Power => {
                view.focus_top_bar();
                self.run(view, Key::Press)
            }
            Tap::Soft(k) => self.run(
                view,
                match k {
                    crate::nav::SoftKey::Case => Key::Key1,
                    crate::nav::SoftKey::Page => Key::Key2,
                    crate::nav::SoftKey::Save => Key::Key3,
                },
            ),
            Tap::Candidate(i) => {
                if let View::MnemonicEntry { word, .. } = view {
                    word.set_highlighted(i);
                }
                self.run(view, Key::Key2)
            }
            Tap::Key(i) => match view {
                View::MnemonicEntry { word, .. } => {
                    if word.tap_key(i) {
                        return self.run(view, Key::Press);
                    }
                    Nav::Stay
                }
                View::Passphrase { entry, .. } => {
                    if entry.tap_key(i) {
                        return self.run(view, Key::Press);
                    }
                    Nav::Stay
                }
                _ => Nav::Stay,
            },
        }
    }

    fn seed_options(&self, _seed: usize) -> Vec<SeedOption> {
        vec![
            SeedOption::ScanTransaction,
            SeedOption::ExportXpub,
            SeedOption::AddressExplorer,
            SeedOption::BackupSeed,
            SeedOption::DiscardSeed,
        ]
    }

    fn export_xpub(&mut self, seed: usize) -> Nav {
        // The upstream asks the sig type and the script type; the device today exports the
        // single-sig native Segwit account, the path the Specter frontend exports too.
        let path = "m/84h/0h/0h".to_string();
        let xpub = self.xpub_of(seed, &path);
        Nav::To(View::XpubDetails {
            seed,
            path,
            xpub,
            nav: ListNav::new(),
        })
    }

    fn mnemonic_done(&mut self, num_words: usize, words: Words) -> Nav {
        let joined = Zeroizing::new(words.join(" "));
        if !self.crypto.mnemonic_is_valid(&joined) {
            return Nav::Replace(View::MnemonicInvalid {
                num_words,
                words,
                nav: ListNav::new(),
            });
        }
        match self.load_seed(&joined, Zeroizing::new(String::new())) {
            Ok(seed) => {
                let index = self.seeds.len();
                self.seeds.push(seed);
                Nav::Replace(View::FinalizeSeed {
                    seed: index,
                    nav: ListNav::new(),
                })
            }
            Err(e) => Nav::Replace(View::Error {
                headline: "Invalid Mnemonic!".to_string(),
                text: e,
                nav: ListNav::new(),
            }),
        }
    }

    /// Reads the words into the wallet and makes a seed of them: the fingerprint is the
    /// wallet's answer. The wallet is asked nothing until the words are whole.
    fn load_seed(&mut self, mnemonic: &Zeroizing<String>, passphrase: Zeroizing<String>) -> Result<Seed, String> {
        self.crypto
            .load_mnemonic(mnemonic)
            .map_err(|e| format!("error: {e}"))?;
        self.crypto.set_passphrase(&passphrase).map_err(|e| format!("error: {e}"))?;
        let fingerprint = self
            .crypto
            .answer("fingerprint", "", &self.settings.network)
            .map_err(|e| format!("error: {e}"))?;
        Ok(Seed {
            mnemonic: mnemonic.clone(),
            passphrase,
            fingerprint,
            words: mnemonic.split_whitespace().count(),
        })
    }

    /// Sets or changes the passphrase of a seed: the words are read into the wallet again
    /// with it, and the fingerprint is read again.
    fn set_passphrase(&mut self, seed: usize, passphrase: Zeroizing<String>) {
        if let Some(s) = self.seeds.get(seed) {
            let words = Zeroizing::new(s.mnemonic.to_string());
            if let Ok(mut anew) = self.load_seed(&words, passphrase) {
                if let Some(old) = self.seeds.get_mut(seed) {
                    core::mem::swap(old, &mut anew);
                }
            }
        }
    }

    /// Lets the wallet go of a seed that is no longer loaded.
    fn unload_if_last(&mut self) {
        if self.seeds.is_empty() {
            self.crypto.unload();
        }
    }

    /// The values a setting takes, by their labels, and the index of the one it has.
    pub fn setting_values_labelled(&self, setting: Setting) -> (Vec<&'static str>, usize) {
        self.setting_values(setting)
    }

    /// The account public key of a seed at a derivation path, as the wallet writes it
    /// (`xpub_export`); the seed is read into the wallet first, as the wallet holds one key
    /// at a time and the frontend keeps the seeds.
    pub fn xpub_of(&mut self, seed: usize, path: &str) -> String {
        let Some(s) = self.seeds.get(seed) else {
            return String::new();
        };
        let words = Zeroizing::new(s.mnemonic.to_string());
        let passphrase = Zeroizing::new(s.passphrase.to_string());
        if self.crypto.load_mnemonic(&words).is_err() {
            return String::new();
        }
        let _ = self.crypto.set_passphrase(&passphrase);
        match self.crypto.xpub_export(path, &self.settings.network) {
            Ok(Some(shown)) => shown.canonical,
            _ => String::new(),
        }
    }

    fn setting_values(&self, setting: Setting) -> (Vec<&'static str>, usize) {
        match setting {
            Setting::Denomination => (
                Denomination::ALL.iter().map(|d| d.label()).collect(),
                Denomination::ALL.iter().position(|d| *d == self.settings.denomination).unwrap_or(0),
            ),
            Setting::Network => (
                vec!["Mainnet", "Testnet", "Regtest"],
                ["mainnet", "testnet", "regtest"].iter().position(|n| *n == self.settings.network).unwrap_or(0),
            ),
            Setting::Passphrase => (
                PassphrasePolicy::ALL.iter().map(|p| p.label()).collect(),
                PassphrasePolicy::ALL.iter().position(|p| *p == self.settings.passphrase).unwrap_or(0),
            ),
            Setting::PrivacyWarnings => (
                vec!["Enabled", "Disabled"],
                if self.settings.privacy_warnings { 0 } else { 1 },
            ),
            _ => (vec![], 0),
        }
    }

    fn set_setting(&mut self, setting: Setting, index: usize) {
        match setting {
            Setting::Denomination => {
                if let Some(d) = Denomination::ALL.get(index) {
                    self.settings.denomination = *d;
                }
            }
            Setting::Network => {
                self.settings.network = ["mainnet", "testnet", "regtest"][index.min(2)].to_string();
            }
            Setting::Passphrase => {
                if let Some(p) = PassphrasePolicy::ALL.get(index) {
                    self.settings.passphrase = *p;
                }
            }
            Setting::PrivacyWarnings => self.settings.privacy_warnings = index == 0,
            _ => {}
        }
    }

    /// Whether the scan screen is up: the camera hands its frames to the device only then.
    pub fn scan_open(&self) -> bool {
        matches!(self.stack.last(), Some(View::Scan { .. }))
    }

    /// A frame the camera read while the scan screen is up. The frame is not kept: a code
    /// may carry a seed (a SeedQR), and nothing is done with it yet.
    pub fn scan(&mut self, frame: &str) -> Scanned {
        if self.scan_open() {
            // The device today reads a frame and says so; what a SeedQR or a PSBT becomes
            // is the work that follows (docs/seedsigner.md, "Not yet").
            self.stack.pop();
            if self.stack.is_empty() {
                self.stack.push(View::home());
            }
            Scanned::Taken
        } else {
            Scanned::NoScan
        }
    }

    /// What the screen shows, for the console and the tests: the screen by its upstream
    /// class, its title, its buttons, the keys its keyboard takes and the words that match
    /// what is typed. Nothing typed in secret is in it.
    pub fn snapshot(&self) -> Snapshot {
        crate::layout::snapshot(self.width, self.height, self.view(), self)
    }

    /// What the panel draws, and what a tap on each thing on it does.
    pub fn widgets(&mut self) -> specte_model::ScreenWidgets {
        let (widgets, taps) = crate::layout::widgets(self.width, self.height, self.view(), self);
        self.taps = taps;
        widgets
    }

    /// What a tap at the `at`-th thing drawn on the screen does, as the device found it
    /// ([`crate::layout::Thing`]).
    pub fn tap_of(&self, thing: crate::layout::Thing, index: usize) -> Option<Tap> {
        self.taps.iter().find(|(t, _)| *t == thing && t.index() == index).map(|(_, tap)| *tap)
    }
}

#[derive(Clone, Copy)]
enum SeedOption {
    ScanTransaction,
    ExportXpub,
    AddressExplorer,
    BackupSeed,
    DiscardSeed,
}

impl SeedOption {
    #[allow(dead_code)]
    fn label(&self) -> &'static str {
        match self {
            SeedOption::ScanTransaction => "Scan transaction",
            SeedOption::ExportXpub => "Export xpub",
            SeedOption::AddressExplorer => "Address explorer",
            SeedOption::BackupSeed => "Backup seed",
            SeedOption::DiscardSeed => "Discard seed",
        }
    }
}

/// The letters the keyboard of a word takes, as the console names them.
pub fn active_letters(word: &WordEntry) -> Vec<String> {
    word.alphabet().iter().map(|c| c.to_string()).collect()
}

/// The kind of a key, for the layout.
pub fn key_kind(k: KeyKind) -> KeyKind {
    k
}

/// The theme, for the layout.
pub use crate::theme as look;

/// A snapshot with nothing in it, for the tests of the device.
pub fn blank() -> Snapshot {
    Snapshot {
        template: "ss.blank".to_string(),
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
