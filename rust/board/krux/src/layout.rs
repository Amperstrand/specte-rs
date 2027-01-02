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
use crate::nav::KeypadLayout;
use crate::theme as t;
use crate::ui::text;
use crate::ui::{Tap, Ui};
use crate::menus::Item as MenuItem;
use crate::view::{NoticeKind, QrCode, QrStyle, View};

/// A thing drawn on a screen, for the device to say what a tap landed on: a row (a menu
/// item, Yes or No, a word, a setting's pad) by its index among the buttons of the screen,
/// or a key of the keypad by its index among the keys of the screen.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Thing {
    Row(usize),
    Key(usize),
}

/// One thing a screen draws, as the upstream's `Display` draws it (`draw_string`,
/// `fill_rectangle`, `draw_qr_code`): the log the reference executor reads off the
/// upstream's own display module, and this frontend's layout writes beside its widgets, so
/// that the comparison of `tools/krux/compare.py` is made of the same calls on both sides.
#[derive(Clone, Debug, PartialEq, Eq, serde::Serialize)]
pub enum Draw {
    /// a string at (x, y), the top left of its first line
    Text { x: i64, y: i64, text: String },
    /// a rectangle filled (`fill_rectangle`), its colour the RGB565 word of the panel
    Fill { x: i64, y: i64, w: i64, h: i64, color: u16 },
    /// an outline (`Display.outline`): the frame of a key, the choice of a prompt
    Outline { x: i64, y: i64, w: i64, h: i64, color: u16 },
    /// a line from (x0, y0) to (x1, y1) (`draw_line`, `draw_hline`, `draw_vline`)
    Line { x0: i64, y0: i64, x1: i64, y1: i64, color: u16 },
    /// a QR code of `n` modules a side, its card at (x, y), and a hash of the bytes
    /// encoded: what is scanned is the data, and the module count is the encoder's
    Qr { x: i64, y: i64, n: usize, d: u64 },
    /// the panel cleared (`Display.clear`): what was drawn before is gone
    Clear,
}

/// A builder of the widgets of one screen.
struct Screen {
    w: i64,
    h: i64,
    widgets: ScreenWidgets,
    taps: Vec<(Thing, Tap)>,
    log: Vec<Draw>,
}

impl Screen {
    fn new(w: i64, h: i64, template: &str) -> Screen {
        Screen {
            w,
            h,
            log: Vec::new(),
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

    // The Amigo draws with its x coordinates flipped (`Display.flipped_x_coordinates`, the
    // board's `flipped_x`: display.py:367-416): a string, a rectangle and a line are
    // mirrored on the panel's axis. Every place is computed as the upstream computes it and
    // flipped here, once, as its display does.

    fn flip_text(&self, x: i64, text: &str) -> i64 {
        (self.w - x - text.chars().count() as i64 * t::FONT_WIDTH).max(0)
    }

    fn flip_fill(&self, x: i64, w: i64) -> i64 {
        self.w - x - w
    }

    fn flip_outline(&self, x: i64, w: i64) -> i64 {
        self.w - x - 1 - w
    }

    /// `Display.draw_line` on the Amigo: both ends a pixel in where they are on the
    /// panel, then mirrored: the start is the mirrored end.
    fn flip_line(&self, x0: i64, x1: i64) -> (i64, i64) {
        let (a, b) = (if x0 < self.w { x0 + 1 } else { x0 }, if x1 < self.w { x1 + 1 } else { x1 });
        (self.w - b, self.w - a)
    }

    /// A line of text at (x, y), in the colour and the size said.
    fn text(&mut self, x: i64, y: i64, text: &str, color: &str, size: i64) {
        if text.is_empty() {
            return;
        }
        let x = self.flip_text(x, text);
        self.log.push(Draw::Text { x, y, text: text.to_string() });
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

    /// A key of the keypad (`Keypad.draw_keys`, keypads.py:146-216) in the cell of `col`
    /// and `row` of the layout: the cell outlined in the frame's colour, on a device with a
    /// touch, and again in the foreground where it is the current one and the buttons act;
    /// the letter at the cell's centre, in its colour, or faded and unoutlined where the
    /// buffer does not take it. A faded key takes no tap.
    fn key(&mut self, layout: &KeypadLayout, col: usize, row: usize, text: &str, color: &str, possible: bool, current: bool, active: bool, tap: Option<Tap>) {
        let x = layout.x_keypad_map[col];
        let x = if x == 0 { t::MINIMAL_PADDING } else { x };
        let y = layout.y_keypad_map[row];
        let (hs, vs) = (layout.key_h_spacing, layout.key_v_spacing);
        let tx = x + (hs - text.chars().count() as i64 * t::FONT_WIDTH) / 2;
        let ty = y + (vs - t::FONT_HEIGHT) / 2;
        if possible {
            s_outline(self, x + 1, y + 1, hs - 2, vs - 2, t::FRAME);
        }
        self.log.push(Draw::Text { x: self.flip_text(tx, text), y: ty, text: text.to_string() });
        if possible && current && active {
            s_outline(self, x + 1, y + 1, hs - 2, vs - 2, t::FOREGROUND);
        }
        // the touch region of the cell: a column of the map wide, a row high
        let region_x = layout.x_keypad_map[col];
        let region_w = layout.x_keypad_map[col + 1] - region_x;
        let index = self.widgets.keys.len();
        self.widgets.keys.push(KeyVm {
            x: self.flip_fill(region_x, region_w),
            y,
            w: region_w,
            h: vs,
            key: if possible { text.to_string() } else { String::new() },
            text: text.to_string(),
            size: t::TEXT_SIZE,
            color: t::BACKGROUND.to_string(),
            text_color: if possible { color.to_string() } else { t::DISABLED.to_string() },
            enabled: possible,
        });
        if let Some(tap) = tap.filter(|_| possible) {
            self.taps.push((Thing::Key(index), tap));
        }
    }
}

/// An outline as the upstream's `Display.outline` hands it to the panel: mirrored on the
/// Amigo, one pixel inside the place computed.
fn s_outline(s: &mut Screen, x: i64, y: i64, w: i64, h: i64, color: &str) {
    s.log.push(Draw::Outline { x: s.flip_outline(x, w), y, w, h, color: t::five_six(color) });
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
            snap.title = String::new();
            snap.message = qr.title.clone();
            snap.note = match qr.style {
                QrStyle::Page => "any button: back; PAGE: brightness".to_string(),
                QrStyle::Seed => "ENTER: the menu of the QR; PAGE: brightness".to_string(),
            };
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
            // the passphrase is counted, never written
            snap.message = format!("{} ({}):\n{}\nProceed?", text::PASSPHRASE, review.passphrase.chars().count(), "*".repeat(review.passphrase.chars().count()));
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
pub fn widgets(w: i64, h: i64, view: &View, ui: &Ui) -> (ScreenWidgets, Vec<Draw>, Vec<(Thing, Tap)>) {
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
            menu_rows(&mut s, &["I understand".to_string(), "Shutdown".to_string()], nav.selected, &[true, true], menu_offset, active);
        }
        View::Prompt { prompt } => {
            let (y, lines) = prompt_lines(&mut s, &prompt.text, prompt.header.as_deref(), !prompt.toggled && !prompt.redrawn);
            // a line and a blank after the text (`Page.prompt`), the words where the loop
            // of the prompt draws them
            let rows_y = y + (lines as i64 + 1) * t::FONT_HEIGHT;
            prompt_rows(&mut s, rows_y, prompt.answer, prompt.toggled, active);
        }
        View::Notice { notice } => {
            // a message of a moment starts with a clear (`Page.flash_text`)
            if !matches!(notice.kind, NoticeKind::AboutText) {
                s.log.push(Draw::Clear);
            }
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
        View::PowerOff { text } => {
            let y = s.h / 2;
            s.centered(text, y, t::FOREGROUND);
        }
        View::QrCapture { title } => {
            // the title of the capture, a line over the last two, under the preview
            // (`qr_capture_loop`, qr_capture.py:143-150: `BOTTOM_LINE - FONT_HEIGHT * 2` on the
            // Amigo)
            s.centered(title, t::BOTTOM_LINE - 2 * t::FONT_HEIGHT, t::FOREGROUND);
        }
        View::QrCode { qr } => qr_widgets(&mut s, &qr),
        View::Menu { kind, nav } => {
            let items = ui.menu_items(*kind);
            let window: Vec<MenuItem> = items.iter().skip(nav.view.offset).take(nav.view.len(items.len())).cloned().collect();
            let offset = ui.menu_offset(*kind);
            if offset.rows <= t::STATUS_BAR_HEIGHT {
                // `Menu.run_loop` clears the panel at every turn, before the rows and the bar
                s.log.push(Draw::Clear);
            }
            if let Some(bar) = offset.bar {
                status_bar(&mut s, ui, bar);
            }
            let labels: Vec<String> = window.iter().map(|i| i.label.clone()).collect();
            let enabled: Vec<bool> = window.iter().map(|i| i.act != crate::menus::Act::Disabled).collect();
            menu_rows(&mut s, &labels, nav.selected, &enabled, offset.rows, active);
        }
        View::AddressList { list, nav } => {
            let rows = ui.address_rows(list);
            let window: Vec<String> = rows.iter().skip(nav.view.offset).take(nav.view.len(rows.len())).cloned().collect();
            let enabled = vec![true; window.len()];
            status_bar(&mut s, ui, t::STATUS_BAR_HEIGHT);
            menu_rows(&mut s, &window, nav.selected, &enabled, t::STATUS_BAR_HEIGHT, active);
        }
        View::WalletInfo { info } => {
            // `_wallet_info_menu` (login.py:202-232): the box of the information, a line and
            // a blank under the words of the path; the fingerprint and the name of the
            // network over it; the menu under the box
            let y = t::DEFAULT_PADDING;
            if !info.partial {
            s.log.push(Draw::Clear);
            let box_w = s.w - 2 * t::DEFAULT_PADDING + 6;
            s.log.push(Draw::Fill { x: s.flip_fill(t::DEFAULT_PADDING - 3, box_w), y: y - 1, w: box_w, h: info.info.len() as i64 * t::FONT_HEIGHT + 2, color: t::five_six(t::INFO_BACKGROUND) });
            for (i, line) in info.info.iter().enumerate() {
                let color = match i {
                    1 => t::network_color(ui.network()),
                    _ => t::FOREGROUND,
                };
                s.centered(line, y + i as i64 * t::FONT_HEIGHT, color);
            }
            s.centered(&info.fingerprint, y, t::HIGHLIGHT);
            s.centered(&info.info[1].clone(), y + t::FONT_HEIGHT, t::network_color(ui.network()));
            }
            let menu_offset = info.info.len() as i64 * t::FONT_HEIGHT + t::DEFAULT_PADDING;
            let rows: Vec<String> = if info.new {
                vec!["Continue".to_string(), "Wallet Options".to_string(), "< Back".to_string()]
            } else {
                vec!["Load Wallet".to_string(), "Passphrase".to_string(), "Customize".to_string(), "< Back".to_string()]
            };
            // every item is drawn as the upstream draws it; "Customize" says it is not built
            let enabled: Vec<bool> = vec![true; if info.new { 3 } else { 4 }];
            menu_rows(&mut s, &rows, info.nav.selected, &enabled, menu_offset, active);
        }
        View::PassphraseReview { review } => {
            let y = t::DEFAULT_PADDING;
            let fingerprint = crate::format::lines_of(&review.fingerprint).first().cloned().unwrap_or_default();
            s.text((s.w - fingerprint.chars().count() as i64 * t::FONT_WIDTH) / 2, y, &fingerprint, t::HIGHLIGHT, t::TEXT_SIZE);
            s.centered(&format!("{} ({}):", text::PASSPHRASE, review.passphrase.chars().count()), t::DEFAULT_PADDING + 2 * t::FONT_HEIGHT, t::HIGHLIGHT);
            // the passphrase is drawn as it is on the panel, for the user to read what was
            // typed; the record of the screen counts its letters: no passphrase is in a
            // recording (`docs/krux.md`)
            let shown = review.passphrase.to_string();
            let count = shown.chars().count();
            for (i, line) in format::lines_of(&shown).iter().enumerate() {
                let unflipped = (s.w - line.chars().count() as i64 * t::FONT_WIDTH) / 2;
                let y = t::DEFAULT_PADDING + 3 * t::FONT_HEIGHT + i as i64 * t::FONT_HEIGHT;
                s.log.push(Draw::Text { x: s.flip_text(unflipped, &"*".repeat(count)), y, text: "*".repeat(count) });
                s.widgets.labels.push(Lbl { x: s.flip_text(unflipped, line), y, w: s.w - unflipped, h: t::TEXT_SIZE, text: line.clone(), size: t::TEXT_SIZE, color: t::FOREGROUND.to_string(), center: false, wrap: false, opacity: 100, char_wrap: false });
            }
            s.centered(text::PROCEED, t::BOTTOM_PROMPT_LINE, t::FOREGROUND);
            let rows_y = t::BOTTOM_PROMPT_LINE + 2 * t::FONT_HEIGHT;
            prompt_rows(&mut s, rows_y, review.answer, false, active);
        }
        View::SettingValue { setting } => {
            // `category_setting` (settings_page.py:343-395): the title and the value centred
            // as a block of two lines more, the pad under them
            s.log.push(Draw::Clear);
            let title_lines = format::lines_of(&setting.title);
            let title_lines_n = (title_lines.len() + 1) as i64;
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
            s.centered(value, offset_y + title_lines_n * t::FONT_HEIGHT, color);
            settings_pad(&mut s);
        }
        View::PubKeyText { info, .. } => {
            // `_pub_key_text` (pub_key_view.py:61-88): the box of the information
            // (`info_box`, display.py:433-441), the lines of the derivation and of the key
            // under it, the fingerprint over them in the highlight colour; the menu under
            // the box, a blank line under the text
            let y = t::FONT_HEIGHT;
            let before = s.log.len();
            let box_w = s.w - 2 * t::DEFAULT_PADDING + 6;
            s.log.push(Draw::Fill { x: s.flip_fill(t::DEFAULT_PADDING - 3, box_w), y: y - 1, w: box_w, h: info.info.len() as i64 * t::FONT_HEIGHT + 2, color: t::five_six(t::INFO_BACKGROUND) });
            for (i, line) in info.info.iter().enumerate() {
                if !line.is_empty() {
                    s.text((s.w - line.chars().count() as i64 * t::FONT_WIDTH) / 2, y + i as i64 * t::FONT_HEIGHT, line, t::FOREGROUND, t::TEXT_SIZE);
                }
            }
            s.text((s.w - info.fingerprint.chars().count() as i64 * t::FONT_WIDTH) / 2, y, &info.fingerprint, t::HIGHLIGHT, t::TEXT_SIZE);
            if info.redrawn {
                // the box was drawn when the screen opened, and the loop of its menu redraws
                // the menu's area alone: the calls of the box are not the panel's again (the
                // labels stay for the renderer)
                s.log.drain(before..);
            }
            let menu_offset = (info.info.len() as i64 + 1) * t::FONT_HEIGHT;
            menu_rows(&mut s, &["Save to SD card".to_string(), "< Back".to_string()], info.nav.selected, &[false, true], menu_offset, active);
        }
        View::Editor { editor } => {
            // `_draw_header` (mnemonic_editor.py:136-160): the title, and the fingerprint over
            // it where the checksum verifies
            s.centered(text::BIP39_MNEMONIC, t::MINIMAL_PADDING, t::FOREGROUND);
            if editor.valid {
                // the header has the fingerprint as its second line, and the page draws
                // the fingerprint again in the highlight colour
                s.centered(&editor.fingerprint, t::MINIMAL_PADDING + t::FONT_HEIGHT, t::FOREGROUND);
                s.centered(&editor.fingerprint, t::MINIMAL_PADDING + t::FONT_HEIGHT, t::HIGHLIGHT);
            }
            let header_offset = 2 * t::MINIMAL_PADDING + (1 + usize::from(editor.valid)) as i64 * t::FONT_HEIGHT;
            // `_map_words` (162-258): the words over three quarters of the panel, a line each,
            // the number in two columns; the selected one in the background's colour on its own
            let pad = s.h * 3 / 4 / 12;
            let two = editor.words.len() == 24;
            let x_padding = if two { t::MINIMAL_PADDING } else { t::DEFAULT_PADDING };
            let n = editor.words.len();
            for i in 0..n {
                let (row, col) = if two { (i % 12, i / 12) } else { (i, 0) };
                let x = x_padding + col as i64 * s.w / 2;
                let y_region = header_offset + row as i64 * pad;
                let word = &editor.words[i];
                let text = format!("{:>2}. {}", i + 1, word);
                let selected = active && editor.button_index == i;
                let color = if i + 1 == n && !editor.new && !editor.valid {
                    t::ERROR
                } else if editor.initial.get(i).is_some_and(|w| w != word) {
                    t::HIGHLIGHT
                } else {
                    t::FOREGROUND
                };
                s.log.push(Draw::Text { x: s.flip_text(x, &text), y: y_region + (pad - t::FONT_HEIGHT) / 2, text: text.clone() });
                s.widgets.buttons.push(BtnVm {
                    x: s.flip_fill(col as i64 * s.w / 2, s.w / 2),
                    y: y_region,
                    w: s.w / 2,
                    h: pad,
                    text,
                    color: if selected { color.to_string() } else { t::BACKGROUND.to_string() },
                    text_color: if selected { t::BACKGROUND.to_string() } else { color.to_string() },
                    enabled: true,
                });
                s.taps.push((Thing::Row(s.widgets.buttons.len() - 1), Tap::Choose(i)));
            }
            if !active {
                // the lines between the rows, where the touch is: `draw_hline(MINIMAL_PADDING,
                // y, width - 2 * MINIMAL_PADDING)` (`_map_words`), mirrored a pixel in
                let lines = if two { 12 } else { n };
                let (x0, x1) = s.flip_line(t::MINIMAL_PADDING, s.w - t::MINIMAL_PADDING);
                for i in 0..=lines {
                    let y = header_offset + i as i64 * pad;
                    s.log.push(Draw::Line { x0, y0: y, x1, y1: y, color: t::five_six(t::FRAME) });
                }
                if two {
                    let x = s.w - (s.w / 2 + 1);
                    s.log.push(Draw::Line { x0: x, y0: header_offset, x1: x, y1: header_offset + 12 * pad, color: t::five_six(t::FRAME) });
                }
            }
            // `draw_proceed_menu` (pages/__init__.py:583-616): Esc and Go centred in their
            // halves, a line below the words, as high as the panel has room for
            let y_region = header_offset + (pad - t::FONT_HEIGHT) / 2 + 12 * pad;
            let go_esc_y = (s.h - (y_region + t::FONT_HEIGHT + t::MINIMAL_PADDING)) / 2 + y_region;
            s.log.push(Draw::Text { x: s.flip_text((s.w / 2 - t::FONT_WIDTH * 3) / 2, crate::nav::ESC_LABEL), y: go_esc_y, text: crate::nav::ESC_LABEL.to_string() });
            s.log.push(Draw::Text { x: s.flip_text((s.w / 2 - t::FONT_WIDTH * 2) / 2 + s.w / 2, crate::nav::GO_LABEL), y: go_esc_y, text: crate::nav::GO_LABEL.to_string() });
            let half = s.w / 2 - 2 * t::DEFAULT_PADDING;
            for (index, x, c) in [(24, t::DEFAULT_PADDING, t::ESC_NO), (25, s.w / 2 + t::DEFAULT_PADDING, t::GO)] {
                if active && editor.button_index == index {
                    s.log.push(Draw::Outline { x: s.flip_outline(x, half), y: go_esc_y - t::FONT_HEIGHT / 2, w: half, h: 2 * t::FONT_HEIGHT, color: t::five_six(c) });
                }
                s.widgets.buttons.push(BtnVm {
                    x: s.flip_fill(x, half),
                    y: go_esc_y - t::FONT_HEIGHT / 2,
                    w: half,
                    h: 2 * t::FONT_HEIGHT,
                    text: if index == 24 { crate::nav::ESC_LABEL.to_string() } else { crate::nav::GO_LABEL.to_string() },
                    color: t::BACKGROUND.to_string(),
                    text_color: if index == 25 && !editor.valid { t::DISABLED.to_string() } else { c.to_string() },
                    enabled: true,
                });
                s.taps.push((Thing::Row(s.widgets.buttons.len() - 1), Tap::Choose(index)));
            }
            if !active {
                // and where the touch is, a line down the middle between the two, a line of
                // text high (`draw_proceed_menu`: `draw_vline(width // 2, y, FONT_HEIGHT)`)
                let x = s.w - (s.w / 2 + 1);
                s.log.push(Draw::Line { x0: x, y0: go_esc_y, x1: x, y1: go_esc_y + t::FONT_HEIGHT, color: t::five_six(t::FRAME) });
            }
        }
        View::Capture { capture } => {
            // `_print_keypad_header` (pages/__init__.py:236-277): the title in the highlight
            // colour, one line, where the buffer fits under it; then a line and a half (two
            // where the title wraps) and the buffer, in the foreground
            let big = format::lines_of(&capture.title).len() > 1;
            let mut offset_y = if big { t::MINIMAL_PADDING } else { t::DEFAULT_PADDING };
            let shown = if capture.autocomplete { capture.buffer.to_string() } else { "*".repeat(capture.buffer.chars().count()) };
            if shown.chars().count() as i64 * t::FONT_WIDTH < s.w {
                let title = if capture.hint { "\u{AB} swipe \u{BB}".to_string() } else { format::lines_of(&capture.title).into_iter().next().unwrap_or_default() };
                s.centered(&title, offset_y, t::HIGHLIGHT);
                offset_y += if big { 2 * t::FONT_HEIGHT } else { 3 * t::FONT_HEIGHT / 2 };
            }
            s.centered(&shown, offset_y, t::FOREGROUND);
            keypad(&mut s, capture, active);
            // `draw_keyset_index`: a small bar a keyset under the keys, the current one bright
            if capture.pad.has_more_key() {
                let n = capture.pad.keysets.len() as i64;
                let bar = (t::FONT_WIDTH + t::FONT_WIDTH / 3) * n;
                let x_offset = (s.w - bar) / 2;
                let y = *capture.pad.layout.y_keypad_map.last().unwrap_or(&s.h) + 2;
                for i in 0..n {
                    let color = if i as usize == capture.pad.keyset_index { t::FOREGROUND } else { t::FRAME };
                    let x = x_offset + (t::FONT_WIDTH + t::FONT_WIDTH / 3) * i;
                    s.log.push(Draw::Fill { x: s.flip_fill(x, t::FONT_WIDTH), y, w: t::FONT_WIDTH, h: t::FONT_HEIGHT / 6, color: t::five_six(color) });
                }
            }
        }
        View::WordsEntry { .. } | View::PassphraseFlow { .. } => {}
    }
    (s.widgets, s.log, s.taps)
}

/// The log of what the screen draws, as the reference executor reads the upstream's
/// display: the comparison of the two is made of these.
pub fn draws(w: i64, h: i64, view: &View, ui: &Ui) -> Vec<Draw> {
    widgets(w, h, view, ui).1
}

/// The rows of a menu as the Amigo draws them: the touch menu (`Menu._draw_touch_menu`,
/// pages/__init__.py:1000-1060), on a device with a touch, whichever input is active. The
/// rows share the panel under `menu_offset`, one region each, the first reaching the top of
/// the panel where nothing is above it and the last its bottom; the lines of a row are
/// centred in its region; where the buttons act, the selected row is filled; where the
/// touch is, the rows are divided by lines. A menu under a box of its own clears the area
/// of the box first (`Menu.run_loop`).
fn menu_rows(s: &mut Screen, items: &[String], selected: usize, enabled: &[bool], menu_offset: i64, active: bool) {
    let n = items.len() as i64;
    if n == 0 {
        return;
    }
    if menu_offset > t::STATUS_BAR_HEIGHT {
        s.log.push(Draw::Fill { x: s.flip_fill(0, s.w), y: menu_offset, w: s.w, h: s.h - menu_offset, color: t::five_six(t::BACKGROUND) });
    }
    let lines_of = |text: &str| -> usize { format::lines_of(text).len() };
    // the regions: `offset_y` counts the lines of every row and a blank one between
    let mut weights = Vec::new();
    let mut total = 0;
    for item in items {
        let w = lines_of(item) + 1;
        weights.push(w);
        total += w;
    }
    let multiplier = (s.h - menu_offset - t::DEFAULT_PADDING) as f64 / total.max(1) as f64;
    let mut bounds = Vec::with_capacity(n as usize + 1);
    let mut y = 0;
    for w in &weights {
        bounds.push((y as f64 * multiplier) as i64 + menu_offset);
        y += *w;
    }
    bounds.push(s.h);
    if bounds[0] < t::STATUS_BAR_HEIGHT {
        bounds[0] = 0;
    }
    for i in 0..n as usize {
        let region_h = bounds[i + 1] - bounds[i];
        let lines = format::lines_of(&items[i]);
        let offset_y_item = (region_h - lines.len() as i64 * t::FONT_HEIGHT) / 2 + bounds[i];
        let color = if enabled[i] { t::FOREGROUND } else { t::DISABLED };
        let selected_here = active && selected == i;
        if selected_here {
            s.log.push(Draw::Fill {
                x: s.flip_fill(0, s.w),
                y: offset_y_item + 1 - t::FONT_HEIGHT / 2,
                w: s.w,
                h: (lines.len() + 1) as i64 * t::FONT_HEIGHT,
                color: t::five_six(color),
            });
        }
        for (j, line) in lines.iter().enumerate() {
            let y = offset_y_item + j as i64 * t::FONT_HEIGHT;
            s.log.push(Draw::Text { x: s.flip_text((s.w - line.chars().count() as i64 * t::FONT_WIDTH) / 2, line), y, text: line.clone() });
        }
        if !active && i > 0 {
            // the divider of the touch menu: `draw_hline(0, y, width)` (`Display.draw_line`
            // mirrors a line a pixel in)
            let (x0, x1) = s.flip_line(0, s.w - 1);
            s.log.push(Draw::Line { x0, y0: bounds[i], x1, y1: bounds[i], color: t::five_six(t::FRAME) });
        }
        // the widget: a row over the region, filled where selected, taking the tap
        let text_color = if selected_here { t::BACKGROUND } else { color };
        s.widgets.buttons.push(BtnVm {
            x: s.flip_fill(0, s.w),
            y: bounds[i],
            w: s.w,
            h: region_h,
            text: lines.join("\n"),
            color: if selected_here { color.to_string() } else { t::BACKGROUND.to_string() },
            text_color: text_color.to_string(),
            enabled: enabled[i],
        });
        // the label of each line, drawn where the upstream draws it (the button's text is
        // centred by the renderer; the lines are placed here as the record has them)
        if selected_here {
            s.widgets.buttons.last_mut().expect("a button").text_color = t::BACKGROUND.to_string();
        }
    }
    // what a tap on each row does: the row at its index among the buttons
    let first = s.widgets.buttons.len() - n as usize;
    for i in 0..n as usize {
        if enabled[i] {
            s.taps.push((Thing::Row(first + i), Tap::Choose(i)));
        }
    }
    // the labels of the rows are not drawn twice: the button draws its text; the record
    // above is the comparison's. The lines the touch draws are the record's alone.
}

/// The status bar (`Menu.draw_status_bar`): the bar of the information's colour, the
/// fingerprint of the wallet and "Test" on testnet. The words are on the panel too: without
/// them a menu would not say which key is loaded, nor that the network is a testnet.
fn status_bar(s: &mut Screen, ui: &Ui, height: i64) {
    s.log.push(Draw::Fill { x: s.flip_fill(0, s.w), y: 0, w: s.w, h: height, color: t::five_six(t::INFO_BACKGROUND) });
    let fp = ui.wallet().map(|w| crate::format::lines_of(&w.fingerprint).first().cloned().unwrap_or_default()).unwrap_or_default();
    let y = height - t::FONT_HEIGHT - 1;
    if ui.network() == "test" {
        s.text(12, y, "Test", t::FOREGROUND, t::TEXT_SIZE);
    }
    let fp = crate::format::pretty_fingerprint(&fp);
    let x = (s.w - fp.chars().count() as i64 * t::FONT_WIDTH) / 2;
    if fp.is_empty() {
        // the record keeps the call the upstream makes; the panel has no word to draw
        s.log.push(Draw::Text { x: s.flip_text(x, &fp), y, text: fp });
    } else {
        s.text(x, y, &fp, t::FOREGROUND, t::TEXT_SIZE);
    }
}

/// The text of a prompt and the header above it, centred (`Page.prompt`, and
/// `_load_key_from_keypad`'s title): the lines and where Yes and No go under them.
fn prompt_lines(s: &mut Screen, text: &str, header: Option<&str>, draw: bool) -> (i64, usize) {
    let mut y = s.h / 2;
    if let Some(header) = header {
        // the title was drawn before the prompt (`_load_key_from_keypad`): the loop of the
        // prompt draws Yes and No alone
        let lines = format::lines_of(header);
        if draw {
            for (i, line) in lines.iter().enumerate() {
                s.centered(line, t::DEFAULT_PADDING + i as i64 * t::FONT_HEIGHT, t::HIGHLIGHT);
            }
        }
        y = t::BOTTOM_PROMPT_LINE;
    }
    let lines = format::lines_of(text);
    let start = y - (lines.len() as i64 - 1) * t::FONT_HEIGHT;
    if draw {
        for (i, line) in lines.iter().enumerate() {
            s.centered(line, start + i as i64 * t::FONT_HEIGHT, t::FOREGROUND);
        }
    }
    (start, lines.len())
}

/// Yes and No under a prompt (`Page.prompt`, pages/__init__.py:448-548): the words at `y`,
/// Yes at three quarters of the width and No at a quarter, in their colours; where the
/// buttons act, the chosen half is outlined from half a line above; where the touch is, a
/// line stands between the halves. When the answer was turned at this input, the loop of
/// the prompt erased the area first (`fill_rectangle` of the background).
///
/// The halves are what a tap chooses, each half of the width from `y` less three halves of
/// a line: the one where Yes is drawn answers Yes, the other No (`docs/krux.md`, "Known
/// divergences": the regions of the upstream are not mirrored on the Amigo).
fn prompt_rows(s: &mut Screen, y: i64, answer: bool, toggled: bool, active: bool) {
    let usable = s.w - 2 * t::DEFAULT_PADDING;
    if toggled {
        s.log.push(Draw::Fill { x: s.flip_fill(0, s.w), y: y - t::FONT_HEIGHT, w: s.w, h: 3 * t::FONT_HEIGHT, color: t::five_six(t::BACKGROUND) });
    }
    s.log.push(Draw::Text { x: s.flip_text(s.w * 3 / 4 - t::FONT_WIDTH * 3 / 2, "Yes"), y, text: "Yes".to_string() });
    s.log.push(Draw::Text { x: s.flip_text(s.w / 4 - t::FONT_WIDTH, "No"), y, text: "No".to_string() });
    if active {
        // the outline of the chosen half, in its colour: Yes from the middle of the width,
        // No from the padding
        let (x, c) = if answer { (s.w / 2, t::GO) } else { (t::DEFAULT_PADDING, t::ESC_NO) };
        s.log.push(Draw::Outline { x: s.flip_outline(x, usable / 2), y: y - t::FONT_HEIGHT / 2, w: usable / 2, h: 2 * t::FONT_HEIGHT - 2, color: t::five_six(c) });
    } else {
        // `draw_vline` at the middle: a line a half above the words, two lines long
        let x = s.w - (s.w / 2 + 1);
        s.log.push(Draw::Line { x0: x, y0: y - t::FONT_HEIGHT / 2, x1: x, y1: y - t::FONT_HEIGHT / 2 + 2 * t::FONT_HEIGHT, color: t::five_six(t::FRAME) });
    }
    // The touch regions (`x_keypad_map` [0, w/2, w], `y_keypad_map` [y-36, y+60]). A row of
    // a prompt is No at 0 and Yes at 1 (`View::select`), and a region lies where its word is
    // drawn on the Amigo's panel: Yes on the left, No on the right. The panel draws each
    // word in its region, in the colour of its answer where that is the one chosen (the
    // outline of the record): the words above are the comparison's alone.
    let region_h = (y - 3 * t::FONT_HEIGHT / 2 + 4 * t::FONT_HEIGHT).min(s.h) - (y - 3 * t::FONT_HEIGHT / 2);
    for (x, tap, word) in [(t::DEFAULT_PADDING, Tap::Choose(0), "No"), (s.w / 2 + t::DEFAULT_PADDING, Tap::Choose(1), "Yes")] {
        let chosen = active && ((word == "Yes") == answer);
        s.widgets.buttons.push(BtnVm {
            x: s.flip_fill(x, usable / 2),
            y: y - 3 * t::FONT_HEIGHT / 2,
            w: usable / 2,
            h: region_h,
            text: word.to_string(),
            color: if chosen { if answer { t::GO.to_string() } else { t::ESC_NO.to_string() } } else { t::BACKGROUND.to_string() },
            text_color: if chosen { t::BACKGROUND.to_string() } else { t::FOREGROUND.to_string() },
            enabled: true,
        });
        s.taps.push((Thing::Row(s.widgets.buttons.len() - 1), tap));
    }
}

/// The "<", "Go", ">" pad of a setting's screen (`SettingsPage._draw_settings_pad`): three
/// cells outlined in the frame's colour two thirds down, the words a line under the top
/// of the cells. The pad is for the touch: a tap on a cell is the button it names, and
/// the buttons need no cursor: "<" is PAGE_PREV, "Go" is ENTER and ">" is PAGE
/// (`touch_to_physical`).
fn settings_pad(s: &mut Screen) {
    let offset_y = s.h * 2 / 3;
    let button_width = (s.w - 2 * t::DEFAULT_PADDING) / 3;
    for (i, label) in ["<", "Go", ">"].iter().enumerate() {
        let key = [crate::view::PAGE_PREV, crate::view::ENTER, crate::view::PAGE][i];
        let x = t::DEFAULT_PADDING + button_width * i as i64;
        s.log.push(Draw::Outline { x: s.flip_outline(x, button_width - 1), y: offset_y, w: button_width - 1, h: 3 * t::FONT_HEIGHT, color: t::five_six(t::FRAME) });
        s.log.push(Draw::Text { x: s.flip_text(x + (button_width - label.chars().count() as i64 * t::FONT_WIDTH) / 2, label), y: offset_y + t::FONT_HEIGHT, text: label.to_string() });
        s.widgets.buttons.push(BtnVm {
            x: s.flip_fill(x, button_width),
            y: offset_y,
            w: button_width,
            h: 3 * t::FONT_HEIGHT,
            text: label.to_string(),
            color: t::BACKGROUND.to_string(),
            text_color: t::FOREGROUND.to_string(),
            enabled: true,
        });
        s.taps.push((Thing::Row(s.widgets.buttons.len() - 1), Tap::Press(key)));
    }
}

/// The keys of a keypad (`Keypad.draw_keys`), in the grid of its layout, and what a tap on
/// each does.
fn keypad(s: &mut Screen, capture: &crate::view::Capture, active: bool) {
    let pad = &capture.pad;
    let layout = pad.layout.clone();
    for row in 0..layout.height {
        for col in 0..layout.width {
            let index = row * layout.width + col;
            if index >= layout.max_index {
                break;
            }
            let Some(label) = pad.label(index) else { continue };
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
            let current = active && index == pad.cur_key_index;
            s.key(&layout, col, row, &label, color, possible, current, active, Some(Tap::Key(index)));
        }
    }
}

/// A QR code page: `Page.display_qr_codes` (pages/__init__.py:285-380: the About page's
/// code, a mnemonic as plaintext) or `SeedQRView.display_qr` (qr_view.py:498-579: a key's
/// code, an address's, a SeedQR's). The title lines are drawn centred under the code at
/// the QR offset of the display (a padding lower for a SeedQRView), the part before ":"
/// again in the highlight colour where the page says so and, for an address, each second
/// word of the title too (`_qr_highlight_addr`, `display_addr_highlighted`); the page
/// draws the hint "PAGE to toggle brightness" between the text and the bottom line; the
/// code is drawn from the corner (0,0) over the width. The modules are the encoder's
/// (`specte_model::qr`); the data is what both encode.
fn qr_widgets(s: &mut Screen, qr: &QrCode) {
    let modules = qr::encode(&qr.data);
    if modules.is_empty() {
        return;
    }
    let lines = format::lines_of(&qr.title);
    let title_y = s.w + t::MINIMAL_PADDING + if qr.style == QrStyle::Seed { t::DEFAULT_PADDING } else { 0 };
    // the loop of the page draws the code alone from its second turn on;
    // `draw_grided_qr` draws the code and its title anew at every turn
    let drawn = match qr.style {
        QrStyle::Page => !qr.redrawn,
        QrStyle::Seed => true,
    };
    if drawn {
        s.log.push(Draw::Clear);
        let mut y = title_y;
        let mut alternate = true;
        for (i, line) in lines.iter().enumerate() {
            if line.is_empty() {
                continue;
            }
            let x = (s.w - line.chars().count() as i64 * t::FONT_WIDTH) / 2;
            s.log.push(Draw::Text { x: s.flip_text(x, line), y, text: line.clone() });
            if qr.highlight {
                if let Some(at) = line.find(':') {
                    let prefix = &line[..at + 1];
                    s.log.push(Draw::Text { x: s.flip_text(x, prefix), y, text: prefix.to_string() });
                }
            }
            if qr.address {
                // the index and its dot are not a word of the address (`addr_prefix`); the
                // highlight alternates over the words, on from the first, across the lines
                let index = ".\u{2009}";
                let (skip, skip_chars) = match line.find(index) {
                    // the byte the words start at, and how many characters that is
                    Some(at) if i == 0 => (at + index.len(), at + index.chars().count()),
                    _ => (0, 0),
                };
                let mut part_x = x + skip_chars as i64 * t::FONT_WIDTH;
                for part in line[skip..].split(' ') {
                    if alternate {
                        s.log.push(Draw::Text { x: s.flip_text(part_x, part), y, text: part.to_string() });
                    }
                    part_x += (part.chars().count() + 1) as i64 * t::FONT_WIDTH;
                    alternate = !alternate;
                }
            }
            y += t::FONT_HEIGHT;
        }
        if qr.style == QrStyle::Page {
            let cursor_y = (y + (t::TOTAL_LINES - 1) * t::FONT_HEIGHT) / 2;
            if cursor_y < (t::TOTAL_LINES - 1) * t::FONT_HEIGHT {
                s.log.push(Draw::Text { x: s.flip_text((s.w - "PAGE to toggle brightness".chars().count() as i64 * t::FONT_WIDTH) / 2, "PAGE to toggle brightness"), y: cursor_y, text: "PAGE to toggle brightness".to_string() });
            }
        }
    }
    let white = qr.white;
    let n = modules.len() as i64;
    let scale = (s.w / (n + 2)).max(1);
    let ms = scale * (n + 2);
    let (x, y) = ((s.w - ms) / 2, (ms - scale * n) / 2);
    s.log.push(Draw::Qr { x: 0, y: 0, n: modules.len(), d: fnv(&qr.data) });
    s.widgets.qrs.push(QrVm {
        x,
        y,
        w: ms,
        h: ms,
        payload: qr.data.to_vec(),
        text: String::from_utf8_lossy(&qr.data).to_string(),
        n: n as usize,
        modules: modules.into_iter().flatten().collect(),
        card: match white {
            Some(true) => t::WHITE.to_string(),
            Some(false) => t::DARKGREY.to_string(),
            None => t::BLACK.to_string(),
        },
        module: t::BLACK.to_string(),
        radius: 0,
        zoom: scale,
        quiet: 1,
        mx: x,
        my: y,
        ms,
        spacing: 0,
    });
    for (i, line) in lines.iter().enumerate() {
        let y = title_y + i as i64 * t::FONT_HEIGHT;
        if line.is_empty() {
            continue;
        }
        let unflipped = (s.w - line.chars().count() as i64 * t::FONT_WIDTH) / 2;
        let x = s.flip_text(unflipped, line);
        s.widgets.labels.push(Lbl { x, y, w: s.w - x, h: t::TEXT_SIZE, text: line.clone(), size: t::TEXT_SIZE, color: t::FOREGROUND.to_string(), center: false, wrap: false, opacity: 100, char_wrap: false });
    }
}

/// FNV-1a over bytes: a hash of what a QR code encodes, for the comparison of the data.
pub fn fnv(bytes: &[u8]) -> u64 {
    let mut hash: u64 = 0xcbf2_9ce4_8422_2325;
    for b in bytes {
        hash ^= *b as u64;
        hash = hash.wrapping_mul(0x0000_0100_0000_01b3);
    }
    hash
}

