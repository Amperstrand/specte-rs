//! The search for the row an action takes, with the flags its guards read: the flags
//! of the host and of the PIN entry, the verdict the keystore gives on a PIN, the
//! flags the card answers when a guard reads them (`sd_absent`, `file_exists`), and
//! what a click on a name of the screen is worth against the argument of a row.

use super::*;

impl Model {
    /// The row an action takes, with the flags its guards read. The flags of the card are
    /// the card's to answer (`sd_absent`, `file_exists`), and they are answered when a
    /// guard reads them, not before: the card is asked nothing on a screen whose rows do
    /// not name it. `file_exists` asks for the name the legacy would write from this row
    /// (`Model::file_at`), the name the write takes if the row fires.
    pub(crate) fn find_transition(
        &mut self,
        action: &Action,
        pin_overlay: Option<&str>,
        pin_verdict: Option<bool>,
    ) -> Option<(Transition, BTreeMap<String, Val>, Option<J>)> {
        let mut flags: BTreeMap<String, Val> = self.host_flags.clone();
        if self.in_host_request {
            flags.insert("host request".into(), Val::Bool(true));
        }
        if let Some(p) = pin_overlay {
            flags.insert("$pin".into(), Val::Str(p.to_string()));
        }
        let label = match action {
            // a tap sends what the panel draws, and a button whose whole text is an LVGL symbol
            // draws the glyph the theme gives it (`widgets_of`): the glyph stands for its
            // symbol, which is what the rows of the spec name (the arrows of wallet.address)
            Action::Click(l) => Some(normalize_label(&alias(
                &self.symbol_of_glyph(l),
                &self.spec,
            ))),
            _ => None,
        };
        // a file of a list is chosen by a click on its name: the row `select` of the screen takes
        // it, as the Menu of the legacy returns the file (`select_file`, src/keystore/flash.py:275)
        let file_chosen = label
            .as_deref()
            .and_then(|want| self.menu_value(want))
            .filter(|v| v.as_str().is_some_and(|file| file.starts_with("file:")));
        let mut value: Option<J> = None;
        // A PIN entry is the keystore's to judge where the screen has a row `correct` and a
        // row `wrong`: the keystore spends an attempt before it looks at the PIN, as the
        // legacy does, so it is asked once for the action and its answer chooses the row.
        // The screens that choose or confirm a new PIN judge nothing (`pin_tmp`)
        let verdict = match pin_verdict {
            Some(true) => PinVerdict::Right,
            Some(false) => PinVerdict::Wrong,
            None => match action {
                Action::Pin(p) if self.screen_judges_a_pin() => match self.keystore.keeps_nothing()
                {
                    true => PinVerdict::Variables,
                    false => self.keystore_verdict(p),
                },
                _ => PinVerdict::Variables,
            },
        };
        for at in 0..self.spec.transitions.len() {
            let row = &self.spec.transitions[at];
            let select = row.do_.as_deref() == Some("select");
            let same_kind = row.do_ == Some(action.kind().into());
            if row.from != self.state || !(same_kind || (select && file_chosen.is_some())) {
                continue;
            }
            // The card host of the legacy shows its alert only where the card holds no
            // file it lets the user choose, and its menu where it holds one
            // (`select_file`, src/hosts/sd.py:80-99): which of the two rows of the main
            // menu is taken is the card's to say (`sdhost`)
            if row.from == "menu.main"
                && row.to.as_deref() == Some(sdhost::NO_FILES)
                && !self.card_files.is_empty()
            {
                continue;
            }
            match action {
                Action::Click(_) => {
                    let want = label.as_deref().unwrap_or("");
                    let arg = row.arg.clone().unwrap_or_default();
                    if select {
                        value = file_chosen.clone();
                    } else if arg == "title" {
                        continue;
                    } else if arg.contains("{{") {
                        if !self.match_templated(&arg, want, &mut flags, &mut value) {
                            continue;
                        }
                    } else if normalize_label(&alias(&arg, &self.spec)) != want {
                        continue;
                    } else {
                        value = self.menu_value(want);
                    }
                }
                Action::Pin(p) => match row.arg.as_deref() {
                    Some("correct") => match verdict {
                        // the variables stand for the keystore: the PIN is the one they keep
                        PinVerdict::Variables => {
                            if *p != self.str_var("pin") {
                                continue;
                            }
                        }
                        PinVerdict::Right => {}
                        PinVerdict::Wrong | PinVerdict::Refused => continue,
                    },
                    Some("wrong") => match verdict {
                        PinVerdict::Variables => {
                            if *p == self.str_var("pin") || self.str_var("pin").is_empty() {
                                continue;
                            }
                        }
                        PinVerdict::Wrong => {}
                        PinVerdict::Right | PinVerdict::Refused => continue,
                    },
                    _ => {}
                },
                Action::Text(v) | Action::Mnemonic(v) => {
                    flags.insert("$text".into(), Val::Str(v.clone()));
                }
                Action::Key(k) if row.arg.as_deref() != Some(k.as_str()) => continue,
                _ => {}
            }
            let guard_vars = self.vars.clone();
            if row
                .when
                .as_ref()
                .is_some_and(|when| saves::reads(when, "file_exists"))
            {
                // the card is asked for the file of this row, and the model is the
                // card's alone meanwhile: the row is taken by value
                let row = row.clone();
                if let Some(when) = &row.when {
                    self.card_flags(when, &row, &mut flags);
                }
                if !row
                    .when
                    .as_ref()
                    .map(|w| eval(w, &guard_vars, &flags))
                    .unwrap_or(true)
                {
                    continue;
                }
                return Some((row, flags, value));
            }
            if let Some(when) = &row.when {
                if saves::reads(when, "sd_absent") {
                    flags.insert("sd_absent".into(), Val::Bool(!self.storage.present()));
                }
                // whether the card holds a file the card host lets the user choose is
                // what its list holds, made as its button was clicked (`sdhost`)
                if saves::reads(when, sdhost::HAS_FILE) {
                    flags.insert(
                        sdhost::HAS_FILE.into(),
                        Val::Bool(!self.card_files.is_empty()),
                    );
                }
                // the data on the smartcard is the card's to say, as a file of the SD card is
                // the SD card's: a card that does not answer refuses the row, and what it said
                // is kept for `act` (`smartcard_step`)
                if saves::reads(when, "card_data") {
                    let data = smartcard::data_of_the_card(
                        self.smartcard.as_mut(),
                        &mut self.card_refused,
                    );
                    flags.insert("card_data".into(), Val::Bool(data));
                }
                // whether the payload is a PSBT is read from the payload itself, as the card
                // host of the legacy reads it from the stream it saved (`_show_qr`,
                // src/hosts/sd.py:155-163): the prompt that offers the code of a PSBT leads
                // to the menu of its forms, of anything else to the code in Text
                if saves::reads(when, "payload is a psbt") {
                    flags.insert(
                        "payload is a psbt".into(),
                        Val::Bool(self.payload_is_psbt()),
                    );
                }
            }
            if !row
                .when
                .as_ref()
                .map(|w| eval(w, &guard_vars, &flags))
                .unwrap_or(true)
            {
                continue;
            }
            return Some((row.clone(), flags, value));
        }
        None
    }

    /// Whether the screen shown has a row that judges a PIN entry (`correct`, `wrong`): the
    /// entry, the old PIN of a change, and the PIN of a device the user locked or that asks
    /// for it on a way to its key.
    fn screen_judges_a_pin(&self) -> bool {
        self.spec.transitions.iter().any(|t| {
            t.from == self.state
                && t.do_.as_deref() == Some("pin")
                && matches!(t.arg.as_deref(), Some("correct" | "wrong"))
        })
    }

    /// The flags of the card a guard reads, answered by the card: `sd_absent` is true when
    /// no card is there; `file_exists` asks for the name the legacy would write from the
    /// row (`Model::file_at`), the name the write takes if the row fires. A card that cannot
    /// say has no file: the write that follows answers the error. For a key of the flash
    /// the name typed is kept under, the keystore says whether the file is there
    /// (`platform.file_exists(fullpath)`, src/keystore/flash.py:229). A keystore that
    /// cannot say is asked about as if it did: nothing is written over without the user's
    /// word, and the save that follows answers the error.
    fn card_flags(&mut self, when: &J, row: &Transition, flags: &mut BTreeMap<String, Val>) {
        if saves::reads(when, "sd_absent") {
            let absent = Val::Bool(!self.storage.present());
            flags.insert("sd_absent".into(), absent);
        }
        if saves::reads(when, "file_exists") {
            // the card answers for a row that saves; another row that reads the name keeps
            // the variable, as the Python model reads it, where the keystore of the flash
            // keeps nothing
            if let Some(save) = Save::of(row, &self.str_var("xpubs.export")) {
                let there = self
                    .file_at(save, 0, &row.from)
                    .ok()
                    .flatten()
                    .and_then(|name| self.storage.exists(&name).ok())
                    .unwrap_or(false);
                flags.insert("file_exists".into(), Val::Bool(there));
            } else if row.from == "storage.name"
                && self.str_var("media") != "sd"
                && !self.keystore.keeps_nothing()
            {
                let name = self.str_var("seed name");
                let there = self
                    .keystore
                    .files()
                    .map_or(true, |files| files.contains(&name));
                flags.insert("file_exists".into(), Val::Bool(there));
            }
        }
    }

    /// The value a click on `label` carries: the value of the button of the screen it names.
    fn menu_value(&self, label: &str) -> Option<J> {
        self.button_named(label).and_then(|b| b.value)
    }

    /// The button of the screen shown that a click on `label` names, both as `normalize_label`
    /// has them and as the screen shows them, without the colour markup of LVGL that a tap
    /// does not send either (`rust/board/device/src/session.rs:187`): `None` when the screen
    /// shows no button of that name.
    fn button_named(&self, label: &str) -> Option<Button> {
        self.buttons_of(&self.spec.states[&self.state])
            .into_iter()
            .find(|b| normalize_label(&plain(&b.text)) == label)
    }

    /// Whether a click on a row whose label is a template is a click on a button the screen
    /// shows: a tap lands on a button that is drawn, so a label the screen does not show is
    /// refused, where a generic placeholder took any label as its first entry (#52).
    fn match_templated(
        &self,
        arg: &str,
        want: &str,
        flags: &mut BTreeMap<String, Val>,
        value: &mut Option<J>,
    ) -> bool {
        if arg == "{{keystore.load_button}}" {
            return want == normalize_label(&self.str_var("keystore.load_button"));
        }
        if arg == "{{keystore.storage_button}}" {
            return want == normalize_label(&self.str_var("keystore.storage_button"));
        }
        if arg.starts_with("Switch network") {
            return want == normalize_label(&template(arg, &self.vars, &self.spec));
        }
        if arg == "{{network item}}" {
            let names: Vec<(String, String)> =
                self.spec.network_names.clone().into_iter().collect();
            if let Some((net, _)) = names.iter().find(|(_, name)| want == normalize_label(name)) {
                flags.insert("$value".into(), Val::Str(net.clone()));
                *value = Some(J::from(net.clone()));
                return true;
            }
            return false;
        }
        // generic placeholder ({{item}}, {{wallet name}}...): the clicked menu entry is the value
        let Some(button) = self.button_named(want) else {
            return false;
        };
        *value = button.value;
        true
    }

    /// The LVGL symbol a text stands for when it is a glyph of the theme
    /// (`layout.symbol_glyphs`, read the other way); the text itself when it is none.
    fn symbol_of_glyph(&self, text: &str) -> String {
        self.spec.theme["layout"]["symbol_glyphs"]
            .as_object()
            .and_then(|glyphs| {
                glyphs
                    .iter()
                    .find(|(_, glyph)| glyph.as_str() == Some(text))
                    .map(|(symbol, _)| symbol.clone())
            })
            .unwrap_or_else(|| text.to_string())
    }
}
