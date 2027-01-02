//! The rows of a menu and the labels of a screen: what a menu of the spec lists on a state
//! of the model, entry by entry, with what a repeated entry of it stands for (the files of
//! the keystore, the files of a card, the wallets); and the texts the other label rows of
//! a screen show beside its title, its note and its message, and the lines of its pages.

use super::*;

impl Model {
    pub fn menu_items(&self, menu: &Menu) -> Vec<MenuItem> {
        let flags = BTreeMap::new();
        menu.items
            .iter()
            .filter(|it| {
                it.when
                    .as_ref()
                    .map(|w| eval(w, &self.vars, &flags))
                    .unwrap_or(true)
            })
            .cloned()
            .collect()
    }

    /// What a repeated entry of a menu stands for: whether it has anything to list, and the
    /// rows of it. Where it has nothing, the rows are the line the spec gives for an empty
    /// section (`empty_section`), uppercased as a section is, and nothing where it gives none.
    fn repeated_rows(&self, spec: &Spec, it: &MenuItem) -> (bool, Vec<MenuRow>) {
        let line =
            |text: &str| MenuRow::Section(template(text, &self.vars, spec).to_ascii_uppercase());
        let empty = |it: &MenuItem| it.empty_section.as_deref().map(line).into_iter().collect();
        if it.repeat.as_deref() == Some("key files") {
            let files = self.key_files();
            if files.is_empty() {
                return (false, empty(it));
            }
            let rows = files
                .into_iter()
                .map(|name| {
                    let value = Self::key_file(&name);
                    MenuRow::Button(Button {
                        text: name,
                        value: Some(J::from(value)),
                    })
                })
                .collect();
            return (true, rows);
        }
        if it.repeat.as_deref() == Some(sdhost::CARD_FILES) {
            // the kind of file is the section the entry repeats under (`.psbt files` is `.psbt`)
            let buttons = Self::extension_of(it.section.as_deref())
                .map(|extension| self.card_buttons(extension));
            return match buttons {
                Some(buttons) if !buttons.is_empty() => {
                    (true, buttons.into_iter().map(MenuRow::Button).collect())
                }
                _ => (false, empty(it)),
            };
        }
        if matches!(it.repeat.as_deref(), Some("wallets") | Some("watchonly")) {
            let watchonly = it.repeat.as_deref() == Some("watchonly");
            let rows: Vec<MenuRow> = match self.vars.get("wallets") {
                Some(Var::List(l)) => l.clone(),
                _ => vec![],
            }
            .into_iter()
            .filter(|w| watchonly == w.ends_with(" (watch-only)"))
            .map(|w| {
                let value = format!("wallet:{}", w.trim_end_matches(" (watch-only)"));
                MenuRow::Button(Button {
                    text: w,
                    value: Some(J::from(value)),
                })
            })
            .collect();
            return (!rows.is_empty(), rows);
        }
        (false, empty(it))
    }

    pub(crate) fn menu_rows(&self, spec: &Spec, menu: &Menu) -> Vec<MenuRow> {
        let mut out = vec![];
        for it in self.menu_items(menu) {
            if it.repeat.is_some() {
                // an entry that repeats under a section of its own is a group of the menu of
                // the legacy: the title stands over what it has, and where it has nothing the
                // line of the entry stands alone, with no title above it (`select_file`,
                // src/hosts/sd.py:88-95)
                let (any, rows) = self.repeated_rows(spec, &it);
                if let Some(title) = it.section.as_deref().filter(|_| any) {
                    out.push(MenuRow::Section(
                        template(title, &self.vars, spec).to_ascii_uppercase(),
                    ));
                }
                out.extend(rows);
                continue;
            }
            if let Some(s) = &it.section {
                out.push(MenuRow::Section(
                    template(s, &self.vars, spec).to_ascii_uppercase(),
                ));
                continue;
            }
            if let Some(label) = &it.label {
                out.push(MenuRow::Button(Button {
                    text: template(label, &self.vars, spec),
                    value: it.value.clone(),
                }));
            } else {
                out.push(MenuRow::Spacer);
            }
        }
        out
    }

    /// The buttons of a state: menu entries (with the back button) or the explicit list.
    pub fn buttons_of(&self, st: &State) -> Vec<Button> {
        if let Some(mid) = &st.menu {
            let menu = &self.spec.menus[mid];
            let mut out: Vec<Button> = self
                .menu_rows(&self.spec, menu)
                .into_iter()
                .filter_map(|row| match row {
                    MenuRow::Button(button) => Some(button),
                    MenuRow::Section(_) | MenuRow::Spacer => None,
                })
                .collect();
            if let Some(back) = &menu.back {
                let label = back
                    .get("label")
                    .and_then(|l| l.as_str())
                    .unwrap_or("\u{F053} Back")
                    .to_string();
                out.push(Button {
                    text: label,
                    value: back.get("value").cloned(),
                });
            }
            return out;
        }
        st.buttons
            .iter()
            .map(|b| {
                let a = alias(b, &self.spec);
                Button {
                    text: template(&a, &self.vars, &self.spec),
                    value: None,
                }
            })
            .collect()
    }

    /// What a label row of another role shows, as [`labels_of`](Self::labels_of) lists it and
    /// as [`widgets_of`] draws it: the variable it is named by, where the row has no text of
    /// its own or only a single bare placeholder (`{{...}}`, as on `wallet_address` warning or
    /// `progress`). Where the row in the compiled spec carries literal text around its
    /// variables (for example `"Policy: {{policy}}"` on `wallet_confirm` and `wallet_info`,
    /// src/apps/wallets/screens.py:129-130), the row shows that text with its variables
    /// filled in. A row whose variable is empty, or is not a text, shows nothing.
    ///
    /// A row the spec writes as it is shown, with nothing to fill in, is a label of the legacy
    /// that says one thing on every screen of its template: "Use 24 words" beside the switch
    /// of a new mnemonic (src/gui/screens/mnemonic.py:75-79) and the hint under it (`:101`),
    /// and "m/" before the derivation path (src/gui/screens/input.py:348-351). It is shown as
    /// it is written. A row the screen marks optional is made only where the legacy has what
    /// it names (`slip_label` of `xpub`, only with a SLIP-132 to switch to,
    /// src/apps/xpubs/screens.py:39-45): it waits, as every row of a variable does.
    pub(crate) fn label_text(&self, spec: &Spec, row: &J) -> Option<String> {
        let text = row["text"].as_str().filter(|t| !t.is_empty());
        if let Some(written) = text.filter(|t| !t.contains("{{")) {
            if row["optional"].as_bool() != Some(true) {
                return Some(written.to_string());
            }
        }
        let role = row["role"].as_str()?;
        let Var::Str(value) = self.vars.get(role)? else {
            return None;
        };
        if value.is_empty() {
            return None;
        }
        let text = row["text"].as_str().filter(|t| !t.is_empty());
        let bare = text
            .and_then(|t| t.strip_prefix("{{").and_then(|s| s.strip_suffix("}}")))
            .is_some_and(|inner| !inner.contains("{{") && !inner.contains("}}"));
        Some(match text {
            Some(text) if !bare => template(text, &self.vars, spec),
            _ => value.clone(),
        })
    }

    /// The texts a screen shows beside its title, its note and its message: the sections
    /// of a menu, what the other label rows of its template show ([`Self::label_text`]),
    /// and the lines of the pages of the confirmation of a signature. On the legacy each of
    /// them is a label of its own (`add_label`), and its simulator lists them among the
    /// labels of the screen (`hil/trace_board.py`, the registry of `add_label`). A row of the
    /// style `plain` stands for a label the legacy makes without that helper (`lv.label`):
    /// it is on the screen, and not among the ones it lists.
    pub(crate) fn labels_of(&self, st: &State) -> Vec<String> {
        let mut out = vec![];
        if let Some(mid) = &st.menu {
            let menu = &self.spec.menus[mid];
            return self
                .menu_rows(&self.spec, menu)
                .into_iter()
                .filter_map(|row| match row {
                    MenuRow::Section(text) => Some(text),
                    MenuRow::Button(_) | MenuRow::Spacer => None,
                })
                .collect();
        }
        if let Some(screen) = st.screen.as_deref() {
            let rows: Vec<&J> = self
                .spec
                .templates
                .get(screen)
                .and_then(|t| t["widgets"].as_array())
                .into_iter()
                .flatten()
                .collect();
            for row in &rows {
                if row["type"].as_str() != Some("label") {
                    continue;
                }
                if row["role"].as_str() == Some("message") {
                    // the message of the state is a field of the snapshot; what its row shows
                    // where the state has none is a label, and is said as one
                    let text = self.row_message(st);
                    if !text.is_empty() && !text.contains("{{") {
                        out.push(text);
                    }
                    continue;
                }
                if matches!(row["role"].as_str(), Some("title" | "note")) {
                    continue;
                }
                // the label over the switch of a control is said with the controls, one each
                if row["role"].as_str() == Some("switch_label") {
                    continue;
                }
                if row["style"].as_str() == Some("plain") {
                    continue;
                }
                if let Some(text) = self.label_text(&self.spec, row) {
                    out.push(text);
                }
            }
            // the lines are said where they are drawn, on the confirmation alone ([`LINES_ON`]):
            // the prompts a request goes through first have the page of the template and draw
            // none, and the legacy's registry holds the labels of a screen of its own
            if LINES_ON.contains(&self.state.as_str()) {
                // the pages of the screen: the lines the wallet wrote for the request, of both
                // pages, the one the switch of the details hides too. On the legacy every line of
                // either page is a label, and its simulator lists the labels of the page out of
                // sight beside those of the page that is up (transaction.py:74-166). Without them
                // the device said no amount and no address of a transaction it asks to sign
                let pages = rows.iter().filter(|w| w["type"].as_str() == Some("page"));
                for page in pages {
                    let Some(role) = page["role"].as_str() else {
                        continue;
                    };
                    let Some(Var::List(lines)) = self.vars.get(&format!("{role} lines")) else {
                        continue;
                    };
                    // a warning is one label on the legacy: "WARNING!" over the warnings of the
                    // transaction, "WARNING! <the first>" over those of an output, the rest one
                    // under the other (transaction.py:68-72, 97-99, 279-285). The wallet writes
                    // the lines of a label marked with the glyph ([`WARNED`]), the first with
                    // "WARNING!"; a line is said as the legacy registers its label, without the
                    // glyph and with its spaces as written ([`without_markup`])
                    let mut warning: Option<Vec<String>> = None;
                    for line in lines.iter().filter(|l| !l.trim().is_empty()) {
                        let text = line.strip_prefix(WARNED).unwrap_or(line);
                        let warned = line.starts_with(WARNED);
                        if let (true, false, Some(open)) =
                            (warned, text.starts_with("WARNING!"), &mut warning)
                        {
                            open.push(without_markup(text));
                            continue;
                        }
                        if let Some(open) = warning.take() {
                            out.push(open.join("\n"));
                        }
                        if warned && text.starts_with("WARNING!") {
                            warning = Some(vec![without_markup(text)]);
                        } else {
                            out.push(without_markup(line));
                        }
                    }
                    if let Some(open) = warning.take() {
                        out.push(open.join("\n"));
                    }
                }
            }
        }
        // the controls of a screen of settings are labels on the legacy, their hints too
        // (`add_label(control["label"])`, `add_label(control.get("hint", ""), ...)`,
        // src/gui/screens/settings.py:17-23), and the simulator of the legacy lists them.
        // The label the legacy puts over the switch of each control (`add_label(" OFF ...
        // ON ", scr=self.page)`, settings.py:26), where the template of the screen has its
        // row, is said as the registry of the simulator lists it: the text as it was
        // given, its run of spaces included
        let over_switch: Option<String> = st
            .screen
            .as_deref()
            .and_then(|screen| self.spec.templates.get(screen))
            .and_then(|t| t["widgets"].as_array())
            .and_then(|rows| {
                rows.iter()
                    .find(|w| w["role"].as_str() == Some("switch_label"))
                    .and_then(|w| w["text"].as_str())
            })
            .map(without_markup);
        for control in &st.controls {
            for field in ["label", "hint"] {
                if let Some(text) = control.get(field).and_then(J::as_str) {
                    let text = template(text, &self.vars, &self.spec);
                    if !text.is_empty() && !text.contains("{{") {
                        out.push(text);
                    }
                }
            }
            if let Some(text) = &over_switch {
                out.push(text.clone());
            }
        }
        out
    }

    /// What the `message` row of the screen of `st` shows where the state has no message of its
    /// own: the text the template writes on the row, where the device can give it. On
    /// `wallet_address` that is the address in groups of six letters, four to a line
    /// (`{{address grouped by 6}}`; `format_addr(addr, words=4)` is the message of the screen on
    /// the legacy, src/apps/wallets/screens.py:18-21). Nothing where the state has a message, or
    /// where the row names something the device has no answer for.
    pub(crate) fn row_message(&self, st: &State) -> String {
        if st.message.as_deref().is_some_and(|m| !m.is_empty()) {
            return String::new();
        }
        let row = st
            .screen
            .as_deref()
            .and_then(|screen| self.spec.templates.get(screen))
            .and_then(|t| t["widgets"].as_array())
            .and_then(|rows| {
                rows.iter().find(|w| {
                    w["type"].as_str() == Some("label") && w["role"].as_str() == Some("message")
                })
            });
        row.map(|w| template(w["text"].as_str().unwrap_or(""), &self.vars, &self.spec))
            .unwrap_or_default()
    }
}
