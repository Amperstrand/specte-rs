//! The layout of a screen: the view that is up, as the widgets the renderer draws
//! (`specte_model::ScreenWidgets`, the same type the Specter frontend derives from its spec)
//! and as the snapshot the console hears of (`specte_model::Snapshot`). The boxes are
//! computed here, in the frontend, as the upstream computes its own; the renderer draws
//! boxes and the device finds what a tap lands on, neither knowing a screen.
//!
//! The geometry is the upstream's for the Amigo (`Display`, src/krux/display.py:30-50):
//! a font of 12 by 24, a status bar of 29, ten pixels of padding; menus centred on the
//! panel (`Menu._draw_menu`), the keypad in a grid under its header (`KeypadLayout`),
//! Yes and No under a prompt (`Page.prompt`). The icons the upstream draws (`···`, the
//! outline of a selected row) are drawn as the renderer can: a selected row is a filled
//! button, in the colour the text had (`docs/krux.md`, "Known divergences").

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;

use specte_model::qr;
use specte_model::{BtnVm, Button, KeyVm, Lbl, QrVm, ScreenWidgets, Snapshot};

use crate::format;
use crate::theme as t;
use crate::ui::text;
use crate::ui::{Tap, Ui};
use crate::view::{NoticeKind, View};

/// A thing drawn on a screen, for the device to say what a tap landed on: a row (a menu
/// item, Yes or No, a word, a setting's pad) by its index among the buttons of the screen,
/// or a key of the keypad by its index among the keys of the screen.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Thing {
    Row(usize),
    Key(usize),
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
                background: t::BLACK.to_string(),
                topbar: t::BLACK.to_string(),
                hold: None,
            },
            taps: Vec::new(),
        }
    }

    /// A line of text at (x, y), in the colour and the size said.
    fn text(&mut self, x: i64, y: i64, text: &str, color: &str, size: i64) {
        if text.is_empty() {
            return;
        }
        self.widgets.labels.push(Lbl {
            x,
            y,
            w: self.w - x,
            h: size,
            text: text.to_string(),
            size,
            color: color.to_string(),
            center: false,
            wrap: false,
            opacity: 100,
            char_wrap: false,
        });
    }

    /// `draw_hcentered_text`: the lines of a text, each centred, from `y` down.
    fn centered(&mut self, text: &str, y: i64, color: &str) -> usize {
        let lines = format::lines_of(text);
        for (i, line) in lines.iter().enumerate() {
            self.text((self.w - line.chars().count() as i64 * t::FONT_WIDTH) / 2, y + i as i64 * t::FONT_HEIGHT, line, color, t::TEXT_SIZE);
        }
        lines.len()
    }

    /// A row: a button the height of its lines, filled with the text colour where it is
    /// selected (`Menu._draw_menu`), and what a tap on it does. A row that is not
    /// selected is drawn in the background colour, so the panel shows text alone.
    fn row(&mut self, x: i64, y: i64, w: i64, h: i64, lines: &[String], selected: bool, enabled: bool, color: &str, tap: Tap) -> usize {
        let index = self.widgets.buttons.len();
        self.widgets.buttons.push(BtnVm {
            x,
            y,
            w,
            h,
            text: lines.join("\n"),
            color: if selected { color.to_string() } else { t::BACKGROUND.to_string() },
            text_color: if selected { t::BACKGROUND.to_string() } else { color.to_string() },
            enabled,
        });
        if enabled {
            self.taps.push((Thing::Row(index), tap));
        }
        index
    }

    /// A key of the keypad: its cell of the grid, the letter at the cell's centre, drawn
    /// faded where the buffer does not take it (`Keypad.draw_keys`); a faded key takes no tap.
    fn key(&mut self, x: i64, y: i64, w: i64, h: i64, text: &str, color: &str, possible: bool, tap: Option<Tap>) {
        let index = self.widgets.keys.len();
        self.widgets.keys.push(KeyVm {
            x,
            y,
            w,
            h,
            key: if possible { text.to_string() } else { String::new() },
            text: text.to_string(),
            size: t::TEXT_SIZE,
            color: if possible { t::FRAME.to_string() } else { t::BACKGROUND.to_string() },
            text_color: if possible { color.to_string() } else { t::DISABLED.to_string() },
        });
        if let Some(tap) = tap.filter(|_| possible) {
            self.taps.push((Thing::Key(index), tap));
        }
    }
}

/// The snapshot of a view: what the console and the tests read. The `message` is the text
/// of the screen (a prompt, a notice, the lines of a box); the `labels` the rows of a menu
/// as the window shows them and the lines a text takes; the `buttons` the rows a tap
/// chooses; the `keys` the letters the keypad takes; the `note` says where the cursor is
/// and how many letters are typed. Nothing typed in secret is in it.
pub fn snapshot(w: i64, h: i64, view: &View, ui: &Ui) -> Snapshot {
    let _ = (w, h);
    let mut snap = Snapshot {
        template: format!("krux.{}", view.state()),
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
    let button = |text: &str| Button { text: text.to_string(), value: None };
    match view {
        View::Disclaimer { page } => {
            let pages = format::disclaimer_pages(false);
            snap.message = pages.get(*page).cloned().unwrap_or_default();
            snap.note = format!("page={}", page + 1);
        }
        View::DisclaimerAck { nav } => {
            snap.message = format!("{}\n\nI understand\nShutdown", text::OWN_RISK);
            snap.buttons = vec![button("I understand"), button("Shutdown")];
            snap.note = format!("focus={}", nav.selected);
        }
        View::Prompt { prompt } => {
            snap.title = prompt.header.clone().unwrap_or_default();
            snap.message = prompt.text.clone();
            snap.buttons = vec![button("No"), button("Yes")];
            snap.note = format!("answer={}", if prompt.answer { "Yes" } else { "No" });
        }
        View::Notice { notice } => {
            snap.message = notice.text.clone();
            snap.note = "any button".to_string();
        }
        View::NotBuilt { what } => {
            snap.message = format!("{}\n\n{}\n\nNot built in this Specte-RS frontend.\nThis is not an official Krux distribution.", what.what, what.detail);
        }
        View::PowerOff { text } => snap.message = text.clone(),
        View::QrCode { qr } => {
            snap.title = qr.title.clone();
            snap.message = qr.lines.join("\n");
            snap.note = "any button: back; PAGE: brightness".to_string();
        }
        View::QrCapture { title } => {
            snap.title = title.clone();
            snap.message = "Waiting for QR code…".to_string();
            snap.note = "scan open".to_string();
        }
        View::Menu { kind, nav } => {
            snap.title = String::new();
            snap.buttons = ui.menu_items(*kind).iter().map(|i| button(&i.label)).collect();
            snap.note = format!("focus={} window={}..{}", nav.selected, nav.view.offset + 1, nav.view.offset + nav.view.len(snap.buttons.len()));
        }
        View::AddressList { list, nav } => {
            snap.buttons = ui.address_rows(list).iter().map(|l| button(l)).collect();
            snap.note = format!("focus={} first={} branch={}", nav.selected, list.first, list.branch);
        }
        View::WalletInfo { info, .. } => {
            snap.message = info.info.join("\n");
            snap.title = info.fingerprint.clone();
            snap.buttons = if info.new {
                vec![button("Continue"), button("Wallet Options"), button("< Back")]
            } else {
                vec![button("Load Wallet"), button("Passphrase"), button("Customize"), button("< Back")]
            };
            snap.note = format!("focus={}", info.nav.selected);
        }
        View::PassphraseReview { review } => {
            snap.title = review.fingerprint.clone();
            snap.message = format!("{} ({}):\n{}\nProceed?", text::PASSPHRASE, review.passphrase.chars().count(), text::PASSPHRASE);
            snap.buttons = vec![button("No"), button("Yes")];
            snap.note = format!("answer={} len={}", if review.answer { "Yes" } else { "No" }, review.passphrase.chars().count());
        }
        View::SettingValue { setting } => {
            snap.title = setting.title.clone();
            snap.message = setting.values[setting.index].to_string();
            snap.buttons = vec![button("<"), button("Go"), button(">")];
            snap.note = format!("value={}", setting.values[setting.index]);
        }
        View::PubKeyText { info, .. } => {
            snap.title = info.fingerprint.clone();
            snap.message = info.info.join("\n");
            snap.buttons = vec![button("Save to SD card"), button("< Back")];
            snap.note = format!("focus={}", info.nav.selected);
        }
        View::Editor { editor } => {
            let words: Vec<String> = editor.words.iter().enumerate().map(|(i, w)| format!(" {}. {}", i + 1, w)).collect();
            snap.title = format!("{}\n{}", text::BIP39_MNEMONIC, editor.fingerprint);
            snap.buttons = words.iter().map(|w| button(w)).collect();
            snap.buttons.push(button("Esc"));
            snap.buttons.push(button("Go"));
            snap.note = format!("focus={} checksum={}", editor.button_index, editor.valid);
        }
        View::Capture { capture } => {
            snap.title = capture.title.clone();
            snap.message = format!("{}\n{}", capture.title, "*".repeat(capture.buffer.chars().count()));
            snap.keys = ui.possible_keys(capture).iter().map(|c| c.to_string()).collect();
            snap.note = format!("focus={} keyset={} typed={}", capture.pad.cur_key_index, capture.pad.keyset_index, capture.buffer.chars().count());
        }
        View::WordsEntry { entry } => {
            snap.message = format!("{} words", entry.words.len());
            snap.note = format!("{:?}", entry.stage);
        }
        View::PassphraseFlow { flow } => {
            snap.note = if flow.typed.is_some() { "typed" } else { "menu" }.to_string();
        }
    }
    snap
}

/// The widgets of the screen, and what a tap on each thing drawn does.
pub fn widgets(w: i64, h: i64, view: &View, ui: &Ui) -> (ScreenWidgets, Vec<(Thing, Tap)>) {
    let mut s = Screen::new(w, h, &format!("krux.{}", view.state()));
    let active = ui.buttons_active();
    match view {
        View::Disclaimer { page } => {
            let pages = format::disclaimer_pages(false);
            let text = pages.get(*page).cloned().unwrap_or_default();
            let lines = format::lines_of(&text);
            let y = ((s.h - lines.len() as i64 * t::FONT_HEIGHT) / 2).max(0);
            for (i, line) in lines.iter().enumerate() {
                s.text((s.w - line.chars().count() as i64 * t::FONT_WIDTH) / 2, y + i as i64 * t::FONT_HEIGHT, line, t::FOREGROUND, t::TEXT_SIZE);
            }
        }
        View::DisclaimerAck { nav } => {
            let lines = format::lines_of(text::OWN_RISK);
            let offset_y = t::DEFAULT_PADDING;
            for (i, line) in lines.iter().enumerate() {
                s.text((s.w - line.chars().count() as i64 * t::FONT_WIDTH) / 2, offset_y + i as i64 * t::FONT_HEIGHT, line, t::HIGHLIGHT, t::TEXT_SIZE);
            }
            let menu_offset = t::DEFAULT_PADDING + (lines.len() as i64 + 1) * t::FONT_HEIGHT;
            menu_rows(&mut s, &rows(&["I understand", "Shutdown"]), nav.selected, menu_offset, active);
        }
        View::Prompt { prompt } => {
            let (y, lines) = prompt_lines(&mut s, &prompt.text, prompt.header.as_deref());
            let rows_y = y + (lines as i64 + 1) * t::FONT_HEIGHT - 3 * t::FONT_HEIGHT / 2;
            prompt_rows(&mut s, rows_y, prompt.answer, active);
        }
        View::Notice { notice } => {
            let lines = format::lines_of(&notice.text);
            let y = ((s.h - lines.len() as i64 * t::FONT_HEIGHT) / 2).max(0);
            let color = match notice.kind {
                NoticeKind::AboutText => t::FOREGROUND,
                _ => t::FOREGROUND,
            };
            for (i, line) in lines.iter().enumerate() {
                s.text((s.w - line.chars().count() as i64 * t::FONT_WIDTH) / 2, y + i as i64 * t::FONT_HEIGHT, line, color, t::TEXT_SIZE);
            }
        }
        View::NotBuilt { what } => {
            let text = format!("{}\n\n{}\n\nNot built in this Specte-RS frontend.", what.what, what.detail);
            let lines = format::lines_of(&text);
            let y = ((s.h - lines.len() as i64 * t::FONT_HEIGHT) / 2).max(0);
            for (i, line) in lines.iter().enumerate() {
                s.text((s.w - line.chars().count() as i64 * t::FONT_WIDTH) / 2, y + i as i64 * t::FONT_HEIGHT, line, t::ERROR, t::TEXT_SIZE);
            }
        }
        View::PowerOff { text } | View::QrCapture { title: text } => {
            let y = s.h / 2;
            s.centered(text, y, t::FOREGROUND);
        }
        View::QrCode { qr } => qr_widgets(&mut s, &qr.data, &qr.title, &qr.lines, qr.white),
        View::Menu { kind, nav } => {
            let items = ui.menu_items(*kind);
            let window: Vec<(String, bool)> = items
                .iter()
                .skip(nav.view.offset)
                .take(nav.view.len(items.len()))
                .map(|i| (i.label.clone(), i.act != crate::menus::Act::Disabled))
                .collect();
            if ui.is_logged_in() {
                status_bar(&mut s, ui);
            }
            menu_rows(&mut s, &window, nav.selected, t::STATUS_BAR_HEIGHT, active);
        }
        View::AddressList { list, nav } => {
            let rows = ui.address_rows(list);
            let window: Vec<(String, bool)> = rows
                .iter()
                .skip(nav.view.offset)
                .take(nav.view.len(rows.len()))
                .map(|l| (l.clone(), true))
                .collect();
            if ui.is_logged_in() {
                status_bar(&mut s, ui);
            }
            menu_rows(&mut s, &window, nav.selected, t::STATUS_BAR_HEIGHT, active);
        }
        View::WalletInfo { info } => {
            // the box with the information, the fingerprint and the network over it
            let y = t::DEFAULT_PADDING;
            for (i, line) in info.info.iter().enumerate() {
                let color = match i {
                    1 => t::network_color(ui.network()),
                    _ => t::FOREGROUND,
                };
                s.text((s.w - line.chars().count() as i64 * t::FONT_WIDTH) / 2, y + i as i64 * t::FONT_HEIGHT, line, color, t::TEXT_SIZE);
            }
            let fingerprint = crate::format::lines_of(&info.fingerprint).first().cloned().unwrap_or_default();
            s.text((s.w - fingerprint.chars().count() as i64 * t::FONT_WIDTH) / 2, y, &fingerprint, t::HIGHLIGHT, t::TEXT_SIZE);
            let menu_offset = info.info.len() as i64 * t::FONT_HEIGHT + t::DEFAULT_PADDING;
            let rows: Vec<(String, bool)> = if info.new {
                vec![("Continue".to_string(), true), ("Wallet Options".to_string(), true), ("< Back".to_string(), true)]
            } else {
                vec![("Load Wallet".to_string(), true), ("Passphrase".to_string(), true), ("Customize".to_string(), false), ("< Back".to_string(), true)]
            };
            menu_rows(&mut s, &rows, info.nav.selected, menu_offset, active);
        }
        View::PassphraseReview { review } => {
            let y = t::DEFAULT_PADDING;
            let fingerprint = crate::format::lines_of(&review.fingerprint).first().cloned().unwrap_or_default();
            s.text((s.w - fingerprint.chars().count() as i64 * t::FONT_WIDTH) / 2, y, &fingerprint, t::HIGHLIGHT, t::TEXT_SIZE);
            s.centered(&format!("{} ({}):", text::PASSPHRASE, review.passphrase.chars().count()), t::DEFAULT_PADDING + 2 * t::FONT_HEIGHT, t::HIGHLIGHT);
            // the passphrase is drawn as it is on the panel: the user reads what was typed
            let shown = review.passphrase.to_string();
            for line in format::lines_of(&shown) {
                s.centered(&line, t::DEFAULT_PADDING + 3 * t::FONT_HEIGHT, t::FOREGROUND);
            }
            s.centered(text::PROCEED, t::BOTTOM_PROMPT_LINE, t::FOREGROUND);
            let rows_y = t::BOTTOM_PROMPT_LINE + 2 * t::FONT_HEIGHT - 3 * t::FONT_HEIGHT / 2;
            prompt_rows(&mut s, rows_y, review.answer, active);
        }
        View::SettingValue { setting } => {
            let title_lines = format::lines_of(&setting.title);
            let title_lines_n = title_lines.len() as i64;
            let offset_y = ((s.h - (title_lines_n + 2) * t::FONT_HEIGHT) / 2).max(0);
            for (i, line) in title_lines.iter().enumerate() {
                s.text((s.w - line.chars().count() as i64 * t::FONT_WIDTH) / 2, offset_y + i as i64 * t::FONT_HEIGHT, line, t::HIGHLIGHT, t::TEXT_SIZE);
            }
            let value = setting.values[setting.index];
            let color = match (setting.kind, value) {
                (crate::view::SettingKind::Network, "main") => t::MAIN_TXT_COLOR,
                (crate::view::SettingKind::Network, _) => t::TEST_TXT_COLOR,
                _ => t::FOREGROUND,
            };
            s.centered(value, offset_y + (title_lines_n + 1) * t::FONT_HEIGHT, color);
            settings_pad(&mut s);
        }
        View::PubKeyText { info, .. } => {
            let y = t::FONT_HEIGHT;
            for (i, line) in info.info.iter().enumerate() {
                s.text((s.w - line.chars().count() as i64 * t::FONT_WIDTH) / 2, y + i as i64 * t::FONT_HEIGHT, line, t::FOREGROUND, t::TEXT_SIZE);
            }
            s.text((s.w - info.fingerprint.chars().count() as i64 * t::FONT_WIDTH) / 2, y, &info.fingerprint, t::HIGHLIGHT, t::TEXT_SIZE);
            let menu_offset = (info.info.len() as i64 + 1) * t::FONT_HEIGHT;
            menu_rows(&mut s, &[("Save to SD card".to_string(), false), ("< Back".to_string(), true)], info.nav.selected, menu_offset, active);
        }
        View::Editor { editor } => {
            let fingerprint = if editor.valid { editor.fingerprint.clone() } else { String::new() };
            s.centered(text::BIP39_MNEMONIC, t::MINIMAL_PADDING, t::FOREGROUND);
            if !fingerprint.is_empty() {
                s.centered(&fingerprint, t::MINIMAL_PADDING, t::HIGHLIGHT);
            }
            let header_offset = 2 * t::MINIMAL_PADDING + t::FONT_HEIGHT;
            let pad = s.h * 3 / 4 / 12;
            let y = header_offset + (pad - t::FONT_HEIGHT) / 2;
            let two = editor.words.len() == 24;
            for (i, word) in editor.words.iter().enumerate() {
                let (row, col) = if two { (i / 2, i % 2) } else { (i, 0) };
                let x = if two && col == 1 { t::MINIMAL_PADDING + s.w / 2 } else { t::DEFAULT_PADDING };
                let selected = active && editor.button_index == i;
                let text = format!("{:>2}. {}", i + 1, word);
                // the last word of a loaded mnemonic whose checksum does not verify is
                // red (`MnemonicEditor._map_words`, `word_color`)
                let color = if i + 1 == editor.words.len() && !editor.valid && !editor.new {
                    t::ERROR
                } else {
                    t::FOREGROUND
                };
                let h = pad;
                s.row(x, y + row as i64 * pad, s.w / 2, h, &[text], selected, true, color, Tap::Choose(i));
            }
            let y_region = header_offset + 12 * pad;
            let go_color = if editor.valid { t::GO } else { t::DISABLED };
            let (esc_sel, go_sel) = if active { (editor.button_index == 24, editor.button_index == 25) } else { (false, false) };
            s.row(t::DEFAULT_PADDING, y_region - t::FONT_HEIGHT / 2, s.w / 2 - 2 * t::DEFAULT_PADDING, 2 * t::FONT_HEIGHT, &[crate::nav::ESC_LABEL.to_string()], esc_sel, true, t::ESC_NO, Tap::Choose(24));
            s.row(s.w / 2 + t::DEFAULT_PADDING, y_region - t::FONT_HEIGHT / 2, s.w / 2 - 2 * t::DEFAULT_PADDING, 2 * t::FONT_HEIGHT, &[crate::nav::GO_LABEL.to_string()], go_sel, true, go_color, Tap::Choose(25));
        }
        View::Capture { capture } => {
            let title_lines = format::lines_of(&capture.title);
            let big = title_lines.len() > 1;
            let mut offset_y = if big { t::MINIMAL_PADDING } else { t::DEFAULT_PADDING };
            for line in &title_lines {
                s.centered(line, offset_y, t::HIGHLIGHT);
                offset_y += t::FONT_HEIGHT;
            }
            offset_y += t::FONT_HEIGHT / 2;
            // the buffer, as the panel shows it: the letters typed, for a word; the
            // passphrase for its own review only, masked here
            let shown = if capture.autocomplete { capture.buffer.to_string() } else { "*".repeat(capture.buffer.chars().count()) };
            s.centered(&shown, offset_y, t::FOREGROUND);
            keypad(&mut s, capture, active);
        }
        View::WordsEntry { .. } | View::PassphraseFlow { .. } => {}
    }
    (s.widgets, s.taps)
}

/// The rows of a menu where every one is enabled, as the layout of a menu takes them.
fn rows(labels: &[&str]) -> Vec<(String, bool)> {
    labels.iter().map(|l| (l.to_string(), true)).collect()
}

/// The status bar (`Menu.draw_status_bar`): the fingerprint of the wallet and "Test" on testnet.
fn status_bar(s: &mut Screen, ui: &Ui) {
    let fp = ui.wallet().map(|w| w.fingerprint.clone()).unwrap_or_default();
    if ui.network() == "test" {
        s.text(12, t::STATUS_BAR_HEIGHT - t::FONT_HEIGHT - 1, "Test", t::GREEN, t::TEXT_SIZE);
    }
    s.text((s.w - fp.chars().count() as i64 * t::FONT_WIDTH) / 2, t::STATUS_BAR_HEIGHT - t::FONT_HEIGHT - 1, &fp, t::HIGHLIGHT, t::TEXT_SIZE);
}

/// The rows of a menu (`Menu._draw_menu` with the status bar, or `_draw_touch_menu` where
/// the buttons are not active): centred on the panel under `menu_offset`, the selected row
/// filled; with the touch, the rows share the panel and are divided.
fn menu_rows(s: &mut Screen, items: &[(String, bool)], selected: usize, menu_offset: i64, active: bool) {
    let n = items.len() as i64;
    if n == 0 {
        return;
    }
    let lines_of = |text: &str| format::lines_of(text);
    let extra_lines: i64 = items.iter().map(|(l, _)| lines_of(l).len() as i64 - 1).sum();
    let mut offset_y = if menu_offset > t::STATUS_BAR_HEIGHT {
        menu_offset + t::FONT_HEIGHT
    } else {
        let mut y = s.h - ((n * 2 + extra_lines) * t::FONT_HEIGHT);
        y /= 2;
        y + t::FONT_HEIGHT / 2
    };
    offset_y = offset_y.max(t::STATUS_BAR_HEIGHT) + 2;
    let mut items_pad = (s.h - t::STATUS_BAR_HEIGHT - (n + extra_lines) * t::FONT_HEIGHT).max(0);
    items_pad /= (n - 1).max(1);
    items_pad = items_pad.min(t::FONT_HEIGHT);
    if !active {
        // the touch menu: the rows share the height under the offset (`_draw_touch_menu`)
        let region = (s.h - menu_offset - t::DEFAULT_PADDING).max(n * t::FONT_HEIGHT);
        for (i, (label, enabled)) in items.iter().enumerate() {
            let lines = lines_of(label);
            let y = menu_offset + region * i as i64 / n;
            let color = if *enabled { t::FOREGROUND } else { t::DISABLED };
            s.row(0, y, s.w, region / n, &lines, false, *enabled, color, Tap::Choose(i));
        }
        return;
    }
    for (i, (label, enabled)) in items.iter().enumerate() {
        let lines = lines_of(label);
        let color = if *enabled { t::FOREGROUND } else { t::DISABLED };
        let delta_y = lines.len() as i64 * t::FONT_HEIGHT + items_pad;
        s.row(0, offset_y + 1 - items_pad / 2, s.w, delta_y - 2, &lines, i == selected, *enabled, color, Tap::Choose(i));
        offset_y += delta_y;
    }
}

/// The text of a prompt and the header above it, centred (`Page.prompt`, and
/// `_load_key_from_keypad`'s title): the lines and where Yes and No go under them.
fn prompt_lines(s: &mut Screen, text: &str, header: Option<&str>) -> (i64, usize) {
    let mut y = s.h / 2;
    if let Some(header) = header {
        let lines = format::lines_of(header);
        for (i, line) in lines.iter().enumerate() {
            s.centered(line, t::DEFAULT_PADDING + i as i64 * t::FONT_HEIGHT, t::HIGHLIGHT);
        }
        y = t::BOTTOM_PROMPT_LINE;
    }
    let lines = format::lines_of(text);
    let start = y - (lines.len() as i64 - 1) * t::FONT_HEIGHT;
    for (i, line) in lines.iter().enumerate() {
        s.centered(line, start + i as i64 * t::FONT_HEIGHT, t::FOREGROUND);
    }
    (start, lines.len())
}

/// Yes and No under a prompt (`Page.prompt`): No at the left, Yes at the right, the
/// selected half outlined where the buttons act.
fn prompt_rows(s: &mut Screen, y: i64, answer: bool, active: bool) {
    let half = s.w / 2 - 2 * t::DEFAULT_PADDING;
    let (no_sel, yes_sel) = if active { (!answer, answer) } else { (false, false) };
    let no_x = s.w / 4 - 2 * t::FONT_WIDTH;
    let yes_x = s.w * 3 / 4 - 2 * t::FONT_WIDTH;
    s.row(no_x, y, half.max(1), 2 * t::FONT_HEIGHT - 2, &["No".to_string()], no_sel, true, t::ESC_NO, Tap::Choose(0));
    s.row(yes_x, y, half.max(1), 2 * t::FONT_HEIGHT - 2, &["Yes".to_string()], yes_sel, true, t::GO, Tap::Choose(1));
}

/// The "<", "Go", ">" pad of a setting's screen (`SettingsPage._draw_settings_pad`).
fn settings_pad(s: &mut Screen) {
    let offset_y = s.h * 2 / 3;
    let button_width = (s.w - 2 * t::DEFAULT_PADDING) / 3;
    for (i, label) in ["<", "Go", ">"].iter().enumerate() {
        let x = t::DEFAULT_PADDING + button_width * i as i64;
        s.row(x, offset_y, button_width - 1, 3 * t::FONT_HEIGHT, &[label.to_string()], false, true, t::FOREGROUND, Tap::Choose(i));
    }
}

/// The keys of a keypad (`Keypad.draw_keys`), in the grid of its layout, and what a tap on
/// each does.
fn keypad(s: &mut Screen, capture: &crate::view::Capture, _active: bool) {
    let pad = &capture.pad;
    let layout = pad.layout.clone();
    for row in 0..layout.height {
        for col in 0..layout.width {
            let index = row * layout.width + col;
            if index >= layout.max_index {
                break;
            }
            let Some(label) = pad.label(index) else { continue };
            let x = layout.x_keypad_map[col];
            let y = layout.y_keypad_map[row];
            let w = layout.x_keypad_map[col + 1] - x;
            let possible = pad.key_possible(index).unwrap_or(true);
            let color = if index == pad.del_index() {
                t::DEL
            } else if index == pad.esc_index() {
                t::ESC_NO
            } else if index == pad.go_index() {
                t::GO
            } else if pad.more_index() == Some(index) {
                t::TOGGLE
            } else {
                t::FOREGROUND
            };
            s.key(x, y, w, layout.key_v_spacing, &label, color, possible, Some(Tap::Key(index)));
        }
    }
}

/// A QR code, drawn as the upstream's standard mode draws it (`SeedQRView.draw_grided_qr`),
/// with its title and lines under it.
fn qr_widgets(s: &mut Screen, data: &[u8], title: &str, lines: &[String], white: Option<bool>) {
    let modules = qr::encode(data);
    if !modules.is_empty() {
        let n = modules.len() as i64;
        let max_width = s.w - t::DEFAULT_PADDING;
        let scale = (max_width / (n + 2)).max(1);
        let ms = scale * (n + 2);
        let x = (s.w - ms) / 2;
        let y = t::DEFAULT_PADDING;
        let card = match white {
            Some(true) => t::WHITE.to_string(),
            Some(false) => t::DARKGREY.to_string(),
            None => t::WHITE.to_string(),
        };
        s.widgets.qrs.push(QrVm {
            x,
            y,
            w: ms,
            h: ms,
            payload: data.to_vec(),
            text: String::from_utf8_lossy(data).to_string(),
            n: n as usize,
            modules: modules.into_iter().flatten().collect(),
            card,
            module: t::BLACK.to_string(),
            radius: 0,
            zoom: scale,
            quiet: 1,
            mx: x,
            my: y,
            ms,
            spacing: 0,
        });
        let y_under = s.w + t::MINIMAL_PADDING + t::DEFAULT_PADDING;
        s.centered(title, y_under, t::FOREGROUND);
        for (i, line) in lines.iter().enumerate() {
            s.centered(line, y_under + (i + 1) as i64 * t::FONT_HEIGHT, t::HIGHLIGHT);
        }
    }
}

