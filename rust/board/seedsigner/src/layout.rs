//! The layout of a screen: the view that is up, as the widgets the renderer draws
//! (`specte_model::ScreenWidgets`, the same type the Specter frontend derives from its spec)
//! and as the snapshot the console hears of (`specte_model::Snapshot`). The boxes are
//! computed here, in the frontend, as the Specter frontend computes its own; the renderer
//! draws boxes and the device finds what a tap lands on, neither knowing a screen.
//!
//! The geometry is the upstream's (GUIConstants, components.py:25-110): a top bar of 48 px
//! with the title, the back arrow at its left and the power button at its right where the
//! screen has them; buttons of 32 px, 4 px apart, 8 px from the edges. The icons the upstream
//! draws from its icon fonts are not drawn: the labels stand alone (`docs/seedsigner.md`).

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;

use specte_model::{BtnVm, Button, KeyVm, Lbl, ScreenWidgets, Snapshot, TaVm};

use crate::theme as t;
use crate::ui::{Tap, Ui};
use crate::view::{Page, Setting, View, XpubStep};

/// A thing drawn on a screen, for the device to say what a tap landed on: a button or a key
/// of the screen, by its index among those of its kind.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Thing {
    Button(usize),
    Key(usize),
}

impl Thing {
    pub fn index(&self) -> usize {
        match self {
            Thing::Button(i) | Thing::Key(i) => *i,
        }
    }
}

fn hex(s: &str) -> String {
    s.to_string()
}

/// A builder of the widgets of one screen.
struct Screen {
    w: i64,
    h: i64,
    widgets: ScreenWidgets,
    taps: Vec<(Thing, Tap)>,
}

impl Screen {
    fn new(w: i64, h: i64, template: &str) -> Screen {
        Screen {
            w,
            h,
            widgets: ScreenWidgets {
                template: template.to_string(),
                labels: Vec::new(),
                buttons: Vec::new(),
                switches: Vec::new(),
                areas: Vec::new(),
                keys: Vec::new(),
                qrs: Vec::new(),
                arcs: Vec::new(),
                mboxes: Vec::new(),
                pages: Vec::new(),
                background: hex(t::BACKGROUND),
                topbar: hex(t::BACKGROUND),
                hold: None,
            },
            taps: Vec::new(),
        }
    }

    fn label(&mut self, x: i64, y: i64, w: i64, h: i64, text: &str, size: i64, color: &str, center: bool, wrap: bool) {
        self.widgets.labels.push(Lbl {
            x,
            y,
            w,
            h,
            text: text.to_string(),
            size,
            color: hex(color),
            center,
            wrap,
            opacity: 100,
            char_wrap: false,
        });
    }

    /// A button, and what a tap on it does.
    fn button(&mut self, x: i64, y: i64, w: i64, h: i64, text: &str, selected: bool, enabled: bool, tap: Tap) -> usize {
        let index = self.widgets.buttons.len();
        self.widgets.buttons.push(BtnVm {
            x,
            y,
            w,
            h,
            text: text.to_string(),
            color: hex(if selected { t::ACCENT } else { t::BUTTON_BACKGROUND }),
            text_color: hex(if selected { t::BUTTON_SELECTED_FONT } else { t::BUTTON_FONT }),
            enabled,
        });
        if enabled {
            self.taps.push((Thing::Button(index), tap));
        }
        index
    }

    fn key(&mut self, x: i64, y: i64, w: i64, h: i64, text: &str, sends: &str, selected: bool, active: bool, tap: Option<Tap>) -> usize {
        let index = self.widgets.keys.len();
        self.widgets.keys.push(KeyVm {
            x,
            y,
            w,
            h,
            key: if active { sends.to_string() } else { String::new() },
            text: text.to_string(),
            enabled: active,
            size: t::KEY_SIZE,
            color: hex(if selected {
                t::ACCENT
            } else if active {
                t::BUTTON_BACKGROUND
            } else {
                t::BACKGROUND
            }),
            text_color: hex(if selected {
                t::BUTTON_SELECTED_FONT
            } else if active {
                t::BUTTON_FONT
            } else {
                t::KEY_INACTIVE_FONT
            }),
        });
        if let Some(tap) = tap.filter(|_| active) {
            self.taps.push((Thing::Key(index), tap));
        }
        index
    }

    /// The top bar: the title, and the back arrow at its left where the screen has one. The
    /// arrow is focused (`focused`) when the joystick left the screen for it.
    fn top_bar(&mut self, title: &str, has_back: bool, focused: bool) {
        let mut min_x = t::EDGE_PADDING;
        if has_back {
            self.button(
                t::EDGE_PADDING,
                8,
                t::TOP_NAV_BUTTON,
                t::TOP_NAV_BUTTON,
                "←",
                focused,
                true,
                Tap::Back,
            );
            min_x = t::EDGE_PADDING + t::TOP_NAV_BUTTON + t::COMPONENT_PADDING;
        }
        self.label(min_x, 0, self.w - 2 * min_x, t::TOP_NAV_HEIGHT, title, t::TITLE_SIZE, t::BUTTON_FONT, true, false);
    }

    /// The top bar of the Home screen: the title and the power button at its right.
    fn top_bar_power(&mut self, title: &str, focused: bool) {
        self.label(
            t::EDGE_PADDING,
            0,
            self.w - 2 * t::EDGE_PADDING - t::TOP_NAV_BUTTON - t::COMPONENT_PADDING,
            t::TOP_NAV_HEIGHT,
            title,
            t::TITLE_SIZE,
            t::BUTTON_FONT,
            true,
            false,
        );
        self.button(
            self.w - t::EDGE_PADDING - t::TOP_NAV_BUTTON,
            8,
            t::TOP_NAV_BUTTON,
            t::TOP_NAV_BUTTON,
            "⏻",
            focused,
            true,
            Tap::Power,
        );
    }

    /// A list of buttons under the top bar, centred where it fits and scrolled from the top
    /// of the body where it does not (`ButtonListScreen`).
    fn list(&mut self, labels: &[(&str, bool, Tap)], selected: usize, scroll: Option<usize>) {
        let pitch = t::LIST_PITCH;
        let body_top = t::TOP_NAV_HEIGHT;
        let list_h = (labels.len() as i64) * pitch - t::LIST_ITEM_PADDING;
        let fits = body_top + list_h + t::EDGE_PADDING <= self.h;
        let (y0, first) = if fits {
            (body_top + (self.h - body_top - list_h) / 2, 0)
        } else {
            (body_top, scroll.unwrap_or(0))
        };
        for (row, (label, enabled, tap)) in labels.iter().enumerate().skip(first) {
            let y = y0 + (row - first) as i64 * pitch;
            if y + t::BUTTON_HEIGHT > self.h - t::EDGE_PADDING + t::LIST_ITEM_PADDING {
                break;
            }
            self.button(t::EDGE_PADDING, y, self.w - 2 * t::EDGE_PADDING, t::BUTTON_HEIGHT, label, row == selected, *enabled, *tap);
        }
        if !fits {
            if first > 0 {
                self.label(self.w / 2 - 10, body_top - 12, 20, 10, "↑", 10, t::BUTTON_FONT, true, false);
            }
            let last_visible = first + ((self.h - t::EDGE_PADDING - y0) / pitch) as usize;
            if last_visible < labels.len() {
                self.label(self.w / 2 - 10, self.h - 14, 20, 10, "↓", 10, t::BUTTON_FONT, true, false);
            }
        }
    }

    /// A row of buttons at the bottom of the screen.
    fn bottom_buttons(&mut self, labels: &[(&str, bool, Tap)], selected: usize) {
        let pitch = t::LIST_PITCH;
        let n = labels.len() as i64;
        let y0 = self.h - t::EDGE_PADDING - (n * pitch - t::LIST_ITEM_PADDING);
        for (row, (label, enabled, tap)) in labels.iter().enumerate() {
            self.button(
                t::EDGE_PADDING,
                y0 + row as i64 * pitch,
                self.w - 2 * t::EDGE_PADDING,
                t::BUTTON_HEIGHT,
                label,
                row == selected,
                *enabled,
                *tap,
            );
        }
    }

    /// The number of rows of a list that fit under the top bar.
    fn visible_rows(&self) -> usize {
        ((self.h - t::EDGE_PADDING - t::TOP_NAV_HEIGHT) / t::LIST_PITCH).max(1) as usize
    }
}

/// The snapshot of a view: what the console and the tests read. The `note` says where the
/// focus is (`focus=N`, or `focus=top`), and for the entry of a word how many letters are
/// locked in; the `labels` are the words that match what is typed; the `keys` are the
/// letters the keyboard takes. Nothing typed in secret is in it.
pub fn snapshot(w: i64, h: i64, view: &View, ui: &Ui) -> Snapshot {
    let mut snap = Snapshot {
        template: String::new(),
        legacy_class: view.name().to_string(),
        title: String::new(),
        note: String::new(),
        message: String::new(),
        labels: Vec::new(),
        buttons: Vec::new(),
        keys: Vec::new(),
        popup: false,
        state: view.state().to_string(),
    };
    let _ = (w, h);
    let focus = |nav: &crate::nav::ListNav| if nav.top_nav { "focus=top".to_string() } else { format!("focus={}", nav.selected) };
    let focus_grid = |nav: &crate::nav::GridNav| if nav.top_nav { "focus=top".to_string() } else { format!("focus={}", nav.selected) };
    // a plain screen has no button to focus: only the bar can be
    let focus_plain = |nav: &crate::nav::PlainNav| if nav.top_nav { "focus=top".to_string() } else { String::new() };
    let button = |text: &str| Button {
        text: text.to_string(),
        value: None,
    };
    match view {
        View::Home { nav } => {
            snap.template = "ss.home".into();
            snap.title = "Home".into();
            for b in ["Scan", "Seeds", "Tools", "Settings"] {
                snap.buttons.push(button(b));
            }
            snap.note = if nav.top_nav { "focus=top".into() } else { format!("focus={}", nav.selected) };
        }
        View::PowerOptions { nav } => {
            snap.template = "ss.list".into();
            snap.title = "Reset / Power".into();
            snap.buttons = vec![button("Restart"), button("Power off")];
            snap.note = focus_grid(nav);
        }
        View::Restart => {
            snap.template = "ss.status".into();
            snap.title = "Restarting".into();
            snap.message = "SeedSigner is restarting.\n\nAll in-memory data will be wiped.".into();
        }
        View::PowerOff => {
            snap.template = "ss.status".into();
            snap.title = "Just Unplug It".into();
            snap.message = "It is safe to disconnect power at any time.".into();
        }
        View::SeedsMenu { nav } => {
            snap.template = "ss.list".into();
            snap.title = "In-Memory Seeds".into();
            for seed in ui.seeds() {
                let label = if seed.has_passphrase() {
                    format!("{}*", seed.fingerprint)
                } else {
                    seed.fingerprint.clone()
                };
                snap.buttons.push(Button {
                    text: label,
                    value: None,
                });
            }
            snap.buttons.push(button("Load a seed"));
            snap.note = focus(nav);
        }
        View::LoadSeed { nav } => {
            snap.template = "ss.list".into();
            snap.title = "Load a Seed".into();
            snap.buttons = vec![button("Scan a SeedQR"), button("Enter 12-word seed"), button("Enter 24-word seed"), button("Create a seed")];
            snap.note = focus(nav);
        }
        View::SeedOptions { seed, nav } => {
            snap.template = "ss.list".into();
            snap.title = ui.seeds().get(*seed).map_or("", |s| s.fingerprint.as_str()).to_string();
            snap.buttons = vec![
                button("Scan transaction"),
                button("Export xpub"),
                button("Address explorer"),
                button("Backup seed"),
                button("Discard seed"),
            ];
            snap.note = focus(nav);
        }
        View::DiscardSeed { seed, nav } => {
            snap.template = "ss.warning".into();
            snap.title = "Discard Seed?".into();
            snap.message = format!(
                "Wipe seed {} from the device?",
                ui.seeds().get(*seed).map_or("", |s| s.fingerprint.as_str())
            );
            snap.buttons = vec![button("Keep seed"), button("Discard")];
            snap.note = focus(nav);
        }
        View::MnemonicEntry { num_words, index, word, .. } => {
            snap.template = "ss.mnemonic".into();
            snap.title = format!("Seed Word #{}", index + 1);
            snap.note = format!(
                "{} of {} words; {} letters; {} matches; highlight={}",
                // the words taken before this one (in a review, the words are all in place)
                index,
                num_words,
                // the letters the entry shows: the locked ones and the one over the cursor,
                // as the upstream counts them (`letters`, seed_screens.py:404-405)
                word.shown_letters().chars().count(),
                word.words().len(),
                word.highlighted()
            );
            snap.labels = word.words().iter().map(|s| s.to_string()).collect();
            snap.keys = word.alphabet().iter().map(|c| c.to_string()).collect();
            snap.keys.push("DEL".to_string());
            snap.buttons = vec![button("<top>")];
            if word.top_nav {
                snap.note = format!("{};focus=top", snap.note);
            }
        }
        View::MnemonicInvalid { num_words, nav, .. } => {
            snap.template = "ss.warning".into();
            snap.title = "Invalid Mnemonic!".into();
            snap.message = "Checksum failure; not a valid seed phrase.".into();
            snap.buttons = vec![button("Review & edit"), button("Discard")];
            snap.note = format!("{num_words} words; {}", focus(nav));
        }
        View::FinalizeSeed { seed, nav } => {
            snap.template = "ss.status".into();
            snap.title = "Finalize Seed".into();
            snap.message = ui.seeds().get(*seed).map_or("", |s| s.fingerprint.as_str()).to_string();
            if ui.settings.passphrase == crate::view::PassphrasePolicy::Disabled {
                snap.buttons = vec![button("Done")];
            } else {
                snap.buttons = vec![button("Done"), button("BIP-39 Passphrase")];
            }
            snap.note = focus(nav);
        }
        View::Passphrase { entry, .. } => {
            snap.template = "ss.keyboard".into();
            snap.title = "BIP-39 Passphrase".into();
            snap.note = format!(
                "{} characters; page={}{}",
                entry.entry.len(),
                page_name(entry.page),
                if entry.top_nav { ";focus=top" } else { "" }
            );
            snap.buttons = vec![button("ABC"), button("123"), button("Save")];
        }
        View::PassphraseExit { seed, nav } => {
            let has = ui.seeds().get(*seed).is_some_and(|s| s.has_passphrase());
            snap.template = "ss.warning".into();
            snap.title = if has { "Discard passphrase?" } else { "Skip passphrase?" }.into();
            if has {
                snap.buttons = vec![button("Edit passphrase"), button("Discard passphrase")];
            } else {
                snap.buttons = vec![button("Edit passphrase"), button("Skip passphrase")];
            }
            snap.note = focus(nav);
        }
        View::ReviewPassphrase { seed, nav } => {
            snap.template = "ss.status".into();
            snap.title = "Verify Passphrase".into();
            snap.message = ui.seeds().get(*seed).map_or("", |s| s.fingerprint.as_str()).to_string();
            snap.note = format!(
                "changes fingerprint; passphrase {} characters; {}",
                ui.seeds().get(*seed).map_or(0, |s| s.passphrase.len()),
                focus(nav)
            );
            snap.buttons = vec![button("Edit passphrase"), button("Done")];
        }
        View::BackupMenu { nav, .. } => {
            snap.template = "ss.list".into();
            snap.title = "Backup Seed".into();
            snap.buttons = vec![button("View seed words"), button("Export as SeedQR")];
            snap.note = focus(nav);
        }
        View::SeedWordsWarning { nav, .. } => {
            snap.template = "ss.warning".into();
            snap.title = "Caution".into();
            snap.message = "You must keep your seed words private & away from all online devices.".into();
            snap.buttons = vec![button("I understand")];
            snap.note = focus(nav);
        }
        View::SeedWords { seed, page, nav } => {
            let words: Vec<&str> = ui.seeds().get(*seed).map(|s| s.mnemonic.split_whitespace().collect()).unwrap_or_default();
            let pages = words.len().div_ceil(4);
            snap.template = "ss.seed_words".into();
            snap.title = format!("Seed Words: {}/{}", page + 1, pages.max(1));
            for (i, word) in words.iter().skip(page * 4).take(4).enumerate() {
                snap.labels.push(format!("{}. {}", page * 4 + i + 1, word));
            }
            if *page + 1 < pages {
                snap.buttons = vec![button("Next")];
            } else {
                snap.buttons = vec![button("Done")];
            }
            snap.note = focus(nav);
        }
        View::Settings { menu, nav } => {
            snap.template = "ss.list".into();
            snap.title = menu.title().into();
            snap.buttons = Setting::at(*menu).iter().map(|s| button(s.label())).collect();
            snap.note = focus(nav);
        }
        View::SettingValue { setting, nav } => {
            let (labels, current) = ui.setting_values_labelled(*setting);
            snap.template = "ss.list".into();
            snap.title = "Settings".into();
            snap.message = setting.label().to_string();
            snap.buttons = labels.iter().map(|l| button(l)).collect();
            let selected = if nav.top_nav { "top".to_string() } else { nav.selected.to_string() };
            snap.note = format!("current={current}; focus={selected}");
        }
        View::Version { nav } => {
            snap.template = "ss.status".into();
            snap.title = "Version".into();
            snap.message = format!("specte-rs SeedSigner mode {}", ui.version);
            snap.note = focus_plain(nav);
        }
        View::Tools { nav } => {
            snap.template = "ss.list".into();
            snap.title = "Tools".into();
            snap.buttons = ["New seed (camera)", "New seed (dice)", "Calc 12th/24th word", "Address explorer", "Verify address"]
                .iter()
                .map(|s| button(s))
                .collect();
            snap.note = focus(nav);
        }
        View::Warning { title, headline, text, buttons, nav, screen } => {
            snap.template = "ss.warning".into();
            snap.legacy_class = screen.to_string();
            snap.title = title.clone();
            snap.note = headline.clone();
            snap.message = text.clone();
            snap.buttons = buttons.iter().map(|b| button(b)).collect();
            snap.note = format!("{}; {}", headline, focus(nav));
        }
        View::NotImplemented { text, nav } => {
            snap.template = "ss.warning".into();
            snap.title = "Work In Progress".into();
            snap.note = "Not Yet Implemented".into();
            snap.message = text.clone();
            snap.buttons = vec![button("Back to main menu")];
            snap.note = format!("Not Yet Implemented; {}", focus(nav));
        }
        View::Error { headline, text, nav } => {
            snap.template = "ss.error".into();
            snap.title = "Error".into();
            snap.note = format!("{headline}; {}", focus(nav));
            snap.message = text.clone();
            snap.buttons = vec![button("Back to Main Menu")];
        }
        View::Scan { title } => {
            snap.template = "ss.scan".into();
            snap.title = title.clone();
            snap.message = "Align a QR code within the frame".into();
        }
        View::XpubStep { step, nav, .. } => {
            snap.template = "ss.list".into();
            snap.title = match step {
                XpubStep::SigType | XpubStep::ScriptType => "Export Xpub",
                XpubStep::QrFormat => "Xpub QR Format",
                XpubStep::Warning => "Caution",
            }
            .into();
            if *step == XpubStep::Warning {
                snap.message = "Xpub can be used to view all future transactions.".into();
            }
            snap.buttons = step.labels().iter().map(|l| button(l)).collect();
            snap.note = focus(nav);
        }
        View::XpubDetails { seed, path, xpub, nav } => {
            snap.template = "ss.xpub".into();
            snap.title = "Xpub Details".into();
            snap.note = focus(nav);
            snap.labels = vec![
                format!("Fingerprint: {}", ui.seeds().get(*seed).map_or("", |s| s.fingerprint.as_str())),
                format!("Derivation: {path}"),
                format!("Xpub: {xpub}"),
            ];
            snap.buttons = vec![button("Export xpub")];
        }
    }
    snap
}

fn page_name(page: Page) -> &'static str {
    match page {
        Page::Letters => "letters",
        Page::Digits => "digits",
        Page::Symbols => "symbols",
        Page::More => "more",
    }
}

/// The widgets of the view that is up, and what a tap on each thing drawn does.
pub fn widgets(w: i64, h: i64, view: &View, ui: &Ui) -> (ScreenWidgets, Vec<(Thing, Tap)>) {
    let mut s = Screen::new(w, h, &snapshot(w, h, view, ui).template);
    let body_top = t::TOP_NAV_HEIGHT;
    match view {
        View::Home { nav } => {
            s.top_bar_power("Home", nav.top_nav);
            let gap = t::COMPONENT_PADDING;
            let bw = (w - 2 * t::EDGE_PADDING - gap) / 2;
            let bh = (h - body_top - 2 * gap - t::EDGE_PADDING) / 2;
            let y0 = body_top + gap;
            for (i, label) in ["Scan", "Seeds", "Tools", "Settings"].iter().enumerate() {
                let x = t::EDGE_PADDING + (i % 2) as i64 * (bw + gap);
                let y = y0 + (i / 2) as i64 * (bh + gap);
                s.button(x, y, bw, bh, label, !nav.top_nav && nav.selected == i, true, Tap::Choose(i));
            }
        }
        // two large buttons on one row (`LargeButtonScreen` of two buttons)
        View::PowerOptions { nav } => {
            s.top_bar("Reset / Power", true, nav.top_nav);
            let gap = t::COMPONENT_PADDING;
            let bw = (w - 2 * t::EDGE_PADDING - gap) / 2;
            let bh = 2 * t::BUTTON_HEIGHT;
            let y = body_top + (h - body_top - bh) / 2;
            for (i, label) in ["Restart", "Power off"].iter().enumerate() {
                let x = t::EDGE_PADDING + i as i64 * (bw + gap);
                s.button(x, y, bw, bh, label, !nav.top_nav && nav.selected == i, true, Tap::Choose(i));
            }
        }
        View::Restart => {
            s.top_bar("Restarting", false, false);
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, h - body_top - 2 * t::COMPONENT_PADDING, "SeedSigner is restarting.\n\nAll in-memory data will be wiped.", t::BODY_SIZE, t::BUTTON_FONT, true, true);
        }
        View::PowerOff => {
            s.top_bar("Just Unplug It", false, false);
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, h - body_top - 2 * t::COMPONENT_PADDING, "It is safe to disconnect power at any time.", t::BODY_SIZE, t::BUTTON_FONT, true, true);
        }
        View::SeedsMenu { nav } => {
            s.top_bar("In-Memory Seeds", true, nav.top_nav);
            let mut labels: Vec<(String, bool, Tap)> = Vec::new();
            for (i, seed) in ui.seeds().iter().enumerate() {
                let label = if seed.has_passphrase() { format!("{}*", seed.fingerprint) } else { seed.fingerprint.clone() };
                labels.push((label, true, Tap::Choose(i)));
            }
            let load = labels.len();
            labels.push(("Load a seed".to_string(), true, Tap::Choose(load)));
            list_of(&mut s, &labels, nav, true);
        }
        View::LoadSeed { nav } => {
            s.top_bar("Load a Seed", true, nav.top_nav);
            list_of(
                &mut s,
                &[
                    ("Scan a SeedQR".to_string(), true, Tap::Choose(0)),
                    ("Enter 12-word seed".to_string(), true, Tap::Choose(1)),
                    ("Enter 24-word seed".to_string(), true, Tap::Choose(2)),
                    ("Create a seed".to_string(), true, Tap::Choose(3)),
                ],
                nav,
                true,
            );
        }
        View::SeedOptions { seed, nav } => {
            let title = ui.seeds().get(*seed).map_or("", |s| s.fingerprint.as_str()).to_string();
            s.top_bar(&title, true, nav.top_nav);
            list_of(
                &mut s,
                &[
                    ("Scan transaction".to_string(), true, Tap::Choose(0)),
                    ("Export xpub".to_string(), true, Tap::Choose(1)),
                    ("Address explorer".to_string(), true, Tap::Choose(2)),
                    ("Backup seed".to_string(), true, Tap::Choose(3)),
                    ("Discard seed".to_string(), true, Tap::Choose(4)),
                ],
                nav,
                true,
            );
        }
        View::DiscardSeed { seed, nav } => {
            let text = format!("Wipe seed {} from the device?", ui.seeds().get(*seed).map_or("", |s| s.fingerprint.as_str()));
            s.top_bar("Discard Seed?", false, nav.top_nav);
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, 3 * t::BODY_SIZE, &text, t::BODY_SIZE, t::BUTTON_FONT, true, true);
            s.bottom_buttons(&[("Keep seed", true, Tap::Choose(0)), ("Discard", true, Tap::Choose(1))], nav.selected);
        }
        View::MnemonicEntry { words: _, index, word, .. } => {
            s.top_bar(&format!("Seed Word #{}", index + 1), true, word.top_nav);
            // the letters typed, with the one under the cursor after them
            let mut shown = word.shown_letters();
            shown.push('|');
            let (_, window) = fit(&shown, 28);
            s.widgets.areas.push(TaVm {
                x: t::EDGE_PADDING,
                y: body_top,
                w: w - 2 * t::EDGE_PADDING,
                h: t::TEXT_ENTRY_HEIGHT,
                text: window,
                size: t::ENTRY_SIZE,
                color: hex(t::ACCENT),
                spacing: 2,
                masked: false,
            });
            let matches_w = 10 * t::COMPONENT_PADDING - 8;
            let kb_x = t::EDGE_PADDING;
            let kb_w = w - 2 * t::EDGE_PADDING - t::COMPONENT_PADDING - matches_w;
            let kb_y = body_top + t::TEXT_ENTRY_HEIGHT + t::COMPONENT_PADDING;
            let kb_h = h - t::EDGE_PADDING - kb_y;
            let (rows, cols) = (t::MNEMONIC_ROWS as i64, t::MNEMONIC_COLS as i64);
            let (kw, kh) = (kb_w / cols, kb_h / rows);
            let active: Vec<char> = word.alphabet().to_vec();
            for (i, k) in word.keyboard().keys.iter().enumerate() {
                let (text, sends, is_letter) = match k.kind {
                    crate::nav::KeyKind::Char(c) => (c.to_string(), c.to_string(), true),
                    crate::nav::KeyKind::Backspace => ("DEL".to_string(), "DEL".to_string(), false),
                    _ => continue,
                };
                let on = is_letter && active.contains(&text.chars().next().unwrap_or(' '));
                let selected = !word.top_nav && word.keyboard().row == k.row && word.keyboard().col == k.col;
                s.key(
                    kb_x + k.col as i64 * kw,
                    kb_y + k.row as i64 * kh,
                    kw * k.span as i64 - 2,
                    kh - 2,
                    &text,
                    &sends,
                    selected,
                    on || !is_letter,
                    Some(Tap::Key(i)),
                );
            }
            // the words that match, the highlighted one as a button (seed_screens.py:190-239)
            let list_x = kb_x + kb_w + t::COMPONENT_PADDING;
            let list_w = w - t::EDGE_PADDING - list_x;
            let row_h = t::CANDIDATE_SIZE;
            let hl_h = (t::BUTTON_HEIGHT * 3 / 4) as i64;
            let y0 = body_top + t::COMPONENT_PADDING;
            let words = word.words();
            let hl = word.highlighted();
            let first = hl.saturating_sub(t::CANDIDATE_HIGHLIGHT_ROW);
            for (row, i) in (first..words.len().min(first + t::CANDIDATE_ROWS)).enumerate() {
                let y = if row <= t::CANDIDATE_HIGHLIGHT_ROW {
                    y0 + row as i64 * row_h
                } else {
                    y0 + t::CANDIDATE_HIGHLIGHT_ROW as i64 * row_h + hl_h + (row - t::CANDIDATE_HIGHLIGHT_ROW - 1) as i64 * row_h
                };
                if i == hl {
                    s.button(list_x, y, list_w, hl_h, words[i], true, true, Tap::Candidate(i));
                } else {
                    s.label(list_x, y, list_w, row_h, words[i], t::CANDIDATE_SIZE, t::CANDIDATE, false, false);
                }
            }
        }
        View::MnemonicInvalid { nav, .. } => {
            s.top_bar("Invalid Mnemonic!", false, nav.top_nav);
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, 48, "Checksum failure; not a valid seed phrase.", t::BODY_SIZE, t::BUTTON_FONT, true, true);
            s.bottom_buttons(&[("Review & edit", true, Tap::Choose(0)), ("Discard", true, Tap::Choose(1))], nav.selected);
        }
        View::FinalizeSeed { seed, nav } => {
            s.top_bar("Finalize Seed", false, nav.top_nav);
            let fp = ui.seeds().get(*seed).map_or("", |s| s.fingerprint.as_str()).to_string();
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, 40, &fp, t::ENTRY_SIZE, t::ACCENT, true, false);
            if ui.settings.passphrase == crate::view::PassphrasePolicy::Disabled {
                s.bottom_buttons(&[("Done", true, Tap::Choose(0))], nav.selected);
            } else {
                s.bottom_buttons(&[("Done", true, Tap::Choose(0)), ("BIP-39 Passphrase", true, Tap::Choose(1))], nav.selected);
            }
        }
        View::Passphrase { entry, .. } => {
            s.top_bar("BIP-39 Passphrase", true, entry.top_nav);
            let (cursor, window) = entry.entry.window(26);
            let mut shown: String = window.chars().take(cursor).collect();
            shown.push('|');
            shown.extend(window.chars().skip(cursor));
            s.widgets.areas.push(TaVm {
                x: t::EDGE_PADDING,
                y: body_top,
                w: w - 2 * t::EDGE_PADDING,
                h: t::TEXT_ENTRY_HEIGHT,
                text: shown,
                size: t::ENTRY_SIZE,
                color: hex(t::ACCENT),
                spacing: 2,
                masked: false,
            });
            let panel_w = 7 * t::COMPONENT_PADDING;
            let kb_x = t::EDGE_PADDING;
            let kb_w = w - 2 * t::EDGE_PADDING - t::COMPONENT_PADDING - panel_w;
            let kb_y = body_top + t::TEXT_ENTRY_HEIGHT + t::COMPONENT_PADDING;
            let kb_h = h - t::EDGE_PADDING - kb_y;
            let (kw, kh) = (kb_w / 6, kb_h / 5);
            for (i, k) in entry.keyboard.keys.iter().enumerate() {
                let text = key_text(k.kind);
                s.key(
                    kb_x + k.col as i64 * kw,
                    kb_y + k.row as i64 * kh,
                    kw * k.span as i64 - 2,
                    kh - 2,
                    &text,
                    &text,
                    !entry.top_nav && entry.keyboard.row == k.row && entry.keyboard.col == k.col,
                    true,
                    Some(Tap::Key(i)),
                );
            }
            let px = kb_x + kb_w + t::COMPONENT_PADDING;
            for (row, (label, tap)) in [("ABC", Tap::Soft(crate::nav::SoftKey::Case)), ("123", Tap::Soft(crate::nav::SoftKey::Page)), ("✓", Tap::Soft(crate::nav::SoftKey::Save))].iter().enumerate() {
                s.button(px, kb_y + row as i64 * (kh + 2), panel_w, kh, label, false, true, *tap);
            }
        }
        View::PassphraseExit { seed, nav } => {
            let has = ui.seeds().get(*seed).is_some_and(|s| s.has_passphrase());
            s.top_bar(if has { "Discard passphrase?" } else { "Skip passphrase?" }, false, nav.top_nav);
            s.bottom_buttons(
                &[("Edit passphrase", true, Tap::Choose(0)), (if has { "Discard passphrase" } else { "Skip passphrase" }, true, Tap::Choose(1))],
                nav.selected,
            );
        }
        View::ReviewPassphrase { seed, nav } => {
            s.top_bar("Verify Passphrase", false, nav.top_nav);
            let fp = ui.seeds().get(*seed).map_or("", |s| s.fingerprint.as_str()).to_string();
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, t::BODY_SIZE, "changes fingerprint", t::BODY_SIZE, t::LABEL_FONT, true, false);
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING + t::BODY_SIZE, w - 2 * t::EDGE_PADDING, t::ENTRY_SIZE, &fp, t::ENTRY_SIZE, t::ACCENT, true, false);
            s.bottom_buttons(&[("Edit passphrase", true, Tap::Choose(0)), ("Done", true, Tap::Choose(1))], nav.selected);
        }
        View::BackupMenu { nav, .. } => {
            s.top_bar("Backup Seed", true, nav.top_nav);
            list_of(&mut s, &[("View seed words".to_string(), true, Tap::Choose(0)), ("Export as SeedQR".to_string(), true, Tap::Choose(1))], nav, true);
        }
        View::SeedWordsWarning { nav, .. } => {
            s.top_bar("Caution", true, nav.top_nav);
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, 80, "You must keep your seed words private & away from all online devices.", t::BODY_SIZE, t::WARNING, true, true);
            s.bottom_buttons(&[("I understand", true, Tap::Choose(0))], nav.selected);
        }
        View::SeedWords { seed, page, nav } => {
            let words: Vec<&str> = ui.seeds().get(*seed).map(|s| s.mnemonic.split_whitespace().collect()).unwrap_or_default();
            let pages = words.len().div_ceil(4);
            s.top_bar(&format!("Seed Words: {}/{}", page + 1, pages.max(1)), true, nav.top_nav);
            for (i, word) in words.iter().skip(page * 4).take(4).enumerate() {
                let y = body_top + t::COMPONENT_PADDING + i as i64 * (t::ENTRY_SIZE + t::COMPONENT_PADDING);
                s.label(t::EDGE_PADDING, y, w - 2 * t::EDGE_PADDING, t::ENTRY_SIZE, &format!("{}. {}", page * 4 + i + 1, word), t::ENTRY_SIZE, t::INFO, false, false);
            }
            if *page + 1 < pages {
                s.bottom_buttons(&[("Next", true, Tap::Choose(0))], nav.selected);
            } else {
                s.bottom_buttons(&[("Done", true, Tap::Choose(0))], nav.selected);
            }
        }
        View::Settings { menu, nav } => {
            s.top_bar(menu.title(), true, nav.top_nav);
            let labels: Vec<(String, bool, Tap)> = crate::view::Setting::at(*menu)
                .iter()
                .enumerate()
                .map(|(i, s)| (s.label().to_string(), s.enabled(), Tap::Choose(i)))
                .collect();
            list_of(&mut s, &labels, nav, false);
        }
        View::SettingValue { setting, nav } => {
            s.top_bar("Settings", true, nav.top_nav);
            let (labels, current) = ui.setting_values_labelled(*setting);
            let _ = current;
            let labels: Vec<(String, bool, Tap)> = labels.iter().enumerate().map(|(i, l)| (l.to_string(), true, Tap::Choose(i))).collect();
            list_of(&mut s, &labels, nav, true);
        }
        View::Version { nav } => {
            s.top_bar("Version", true, nav.top_nav);
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, 80, &format!("specte-rs SeedSigner mode {}", ui.version), t::BODY_SIZE, t::ACCENT, true, true);
        }
        View::Tools { nav } => {
            s.top_bar("Tools", true, nav.top_nav);
            let labels: Vec<(String, bool, Tap)> = ["New seed (camera)", "New seed (dice)", "Calc 12th/24th word", "Address explorer", "Verify address"]
                .iter()
                .enumerate()
                .map(|(i, l)| (l.to_string(), true, Tap::Choose(i)))
                .collect();
            list_of(&mut s, &labels, nav, true);
        }
        View::Warning { title, headline, text, buttons, nav, .. } => {
            s.top_bar(title, false, nav.top_nav);
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, t::TITLE_SIZE + 4, headline, t::TITLE_SIZE, t::WARNING, true, false);
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING + t::TITLE_SIZE + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, 60, text, t::BODY_SIZE, t::BUTTON_FONT, true, true);
            let labels: Vec<(&str, bool, Tap)> = buttons.iter().enumerate().map(|(i, b)| (b.as_str(), true, Tap::Choose(i))).collect();
            s.bottom_buttons(&labels, nav.selected);
        }
        View::NotImplemented { text, nav } => {
            s.top_bar("Work In Progress", true, nav.top_nav);
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, t::TITLE_SIZE + 4, "Not Yet Implemented", t::TITLE_SIZE, t::WARNING, true, false);
            s.label(t::EDGE_PADDING, body_top + 2 * t::COMPONENT_PADDING + t::TITLE_SIZE, w - 2 * t::EDGE_PADDING, 60, text, t::BODY_SIZE, t::BUTTON_FONT, true, true);
            s.bottom_buttons(&[("Back to main menu", true, Tap::Choose(0))], nav.selected);
        }
        View::Error { headline, text, nav } => {
            s.top_bar("Error", true, nav.top_nav);
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, t::TITLE_SIZE + 4, headline, t::TITLE_SIZE, t::ERROR, true, false);
            s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING + t::TITLE_SIZE + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, 60, text, t::BODY_SIZE, t::BUTTON_FONT, true, true);
            s.bottom_buttons(&[("Back to Main Menu", true, Tap::Choose(0))], nav.selected);
        }
        View::Scan { title } => {
            s.top_bar(title, true, false);
            s.label(t::EDGE_PADDING, body_top, w - 2 * t::EDGE_PADDING, h - body_top - t::EDGE_PADDING, "Align a QR code within the frame", t::BODY_SIZE, t::BUTTON_FONT, true, true);
        }
        View::XpubStep { step, nav, .. } => {
            s.top_bar(
                match step {
                    XpubStep::SigType | XpubStep::ScriptType => "Export Xpub",
                    XpubStep::QrFormat => "Xpub QR Format",
                    XpubStep::Warning => "Caution",
                },
                true,
                nav.top_nav,
            );
            if *step == XpubStep::Warning {
                s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, t::TITLE_SIZE + 4, "Privacy Leak!", t::TITLE_SIZE, t::WARNING, true, false);
                s.label(t::EDGE_PADDING, body_top + t::COMPONENT_PADDING + t::TITLE_SIZE + t::COMPONENT_PADDING, w - 2 * t::EDGE_PADDING, 60, "Xpub can be used to view all future transactions.", t::BODY_SIZE, t::BUTTON_FONT, true, true);
                let labels: Vec<(&str, bool, Tap)> = step.labels().iter().enumerate().map(|(i, b)| (*b, true, Tap::Choose(i))).collect();
                s.bottom_buttons(&labels, nav.selected);
            } else {
                let labels: Vec<(String, bool, Tap)> = step.labels().iter().enumerate().map(|(i, l)| (l.to_string(), true, Tap::Choose(i))).collect();
                list_of(&mut s, &labels, nav, true);
            }
        }
        View::XpubDetails { seed, path, xpub, nav } => {
            s.top_bar("Xpub Details", true, nav.top_nav);
            let fp = ui.seeds().get(*seed).map_or("", |s| s.fingerprint.as_str()).to_string();
            let mut y = body_top + t::COMPONENT_PADDING;
            for (k, v) in [("Fingerprint", fp), ("Derivation", path.clone()), ("Xpub", xpub.clone())] {
                s.label(t::EDGE_PADDING, y, w - 2 * t::EDGE_PADDING, t::BODY_SIZE, &format!("{k}: {v}"), t::BODY_SIZE, t::LABEL_FONT, false, false);
                y += t::BODY_SIZE + t::COMPONENT_PADDING / 2;
            }
            s.bottom_buttons(&[("Export xpub", true, Tap::Choose(0))], nav.selected);
        }
    }
    (s.widgets, s.taps)
}

fn list_of(s: &mut Screen, labels: &[(String, bool, Tap)], nav: &crate::nav::ListNav, fits_or_scroll: bool) {
    let refs: Vec<(&str, bool, Tap)> = labels.iter().map(|(l, e, t)| (l.as_str(), *e, *t)).collect();
    let visible = s.visible_rows();
    let scroll = if labels.len() > visible { Some(nav.scroll(visible)) } else { None };
    let _ = fits_or_scroll;
    s.list(&refs, nav.selected, scroll);
}

fn key_text(kind: crate::nav::KeyKind) -> String {
    use crate::nav::KeyKind::*;
    match kind {
        Char(c) => c.to_string(),
        Space => "SPACE".to_string(),
        Backspace => "DEL".to_string(),
        Delete => "DEL→".to_string(),
        CursorLeft => "←".to_string(),
        CursorRight => "→".to_string(),
    }
}

/// Cuts a text to `shown` characters, keeping its end where it is longer.
fn fit(text: &str, shown: usize) -> (usize, String) {
    let chars: Vec<char> = text.chars().collect();
    if chars.len() <= shown {
        return (chars.len(), text.to_string());
    }
    (shown, chars[chars.len() - shown..].iter().collect())
}
