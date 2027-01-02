//! The actions of the model: [`Model::act`], what one action does to the model, one case at
//! a time. What the model holds, its constructors, its accessors and its widgets are in the
//! root of the crate.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;

use crate::compiled_spec::{alias, normalize_label, Val, Var};
use crate::crypto::PinOutcome;
use crate::format_of;
use crate::saves::Gone;
use crate::smartcard::Asked;
use crate::snapshot::{Action, Snapshot};
use crate::storage::StorageError;
use crate::text::plain;
use crate::{hostlines, keyboard, qrhost, sdhost, Model};

impl Model {
    pub fn act(&mut self, action: &Action) -> Result<Snapshot, String> {
        self.host_result = None;
        // no confirmation outlives the action that gave it: the one this action gives, if it
        // gives one, is taken by the signature in the same action
        self.confirmed = None;
        if let Action::Host { request, confirm } = action {
            return self.host(request, confirm.as_deref());
        }
        // a frame the camera read: the scan makes the code of it, and a code that is whole
        // is a request of the host (`qrhost`)
        if let Action::Scan(frame) = action {
            return self.scan_frame(frame);
        }
        if let Action::Digits(d) = action {
            // a digit of the keyboard of a text screen is a key of the keyboard, as its other
            // keys are (the device sends the digit of a keypad as `digits`): it is typed where
            // the text of the screen goes (`keyboard`); where the page shown has no digit the
            // rows say it as they say any key
            if self.text_keyboard() {
                // ([`Model::keyboard_key`] says whether the page shown has that digit); a
                // numeric screen has a `text` row too and no keyboard: its rows take the digit
                if let Some(None) = self.keyboard_key(d) {
                    return Ok(self.emit());
                }
                return Err(format!(
                    "no transition for {:?} in state {:?}",
                    action.kind(),
                    self.state
                ));
            }
            let buf = self.input_buffer(&self.state);
            let cur = self.str_var(&buf);
            self.set(&buf, Var::Str(cur + d));
            return Ok(self.emit());
        }
        // the clear key of a masked keypad (LVGL SYMBOL.CLOSE, PinScreen.reset): the entry starts
        // over and the screen stays; the flow tables have no row for it
        if let Action::Key(k) = action {
            if k == "\u{F00D}"
                && self.pad.iter().any(|p| p == k)
                && self.text_area(&self.state)["mask"].is_string()
            {
                let buf = self.input_buffer(&self.state);
                self.set(&buf, Var::Str(String::new()));
                return Ok(self.emit());
            }
        }
        // the keys no row takes change the entry and the screen stays, as the legacy's
        // screens act on them (`Model::key_taken`); the Back key of the derivation pad
        // (`PATH_CHARSET`, src/gui/screens/input.py:332) is the click of the screen's Back row
        if let Action::Key(k) = action {
            if k == "Back" && self.template_of(&self.state) == Some("derivation_input") {
                return self.act(&Action::Click("Back".into()));
            }
            // a key of the keyboard of a text screen types into the text of the screen, changes
            // its page or its case, or stands for Done or Back, which the rows decide
            // (`keyboard`, as `InputScreen.cb` acts before any flow)
            let stood_for = if self.text_keyboard() {
                self.keyboard_key(k)
            } else {
                self.recover_key(k)
            };
            if let Some(stood_for) = stood_for {
                return match stood_for {
                    Some(click) => self.act(&click),
                    None => Ok(self.emit()),
                };
            }
            if self.key_taken(k) {
                return Ok(self.emit());
            }
        }
        // the "fix" button of the recovery screen: the phrase with the checksum of its entropy,
        // where the screen offers the button (`keyboard`; no row of the tables names it). The
        // recovery screen's alone: a click on "fix" on any other screen is a click its rows
        // take, as a name a user gives — a key saved under "fix" is chosen on the list of the
        // storage by that click (`select_file`, src/keystore/flash.py:294-306)
        if self.state == keyboard::RECOVERING
            && matches!(action, Action::Click(label) if plain(label) == "fix")
        {
            return self.recover_fix().ok_or_else(|| {
                format!(
                    "no transition for {:?} in state {:?}",
                    action.kind(),
                    self.state
                )
            });
        }
        // The prompt of the card host for a file that is there already: its Cancel leaves
        // the file and shows nothing more, its Confirm writes over it (`send_data`,
        // src/hosts/sd.py:123-140; `sdhost`)
        if self.state == sdhost::OVERWRITE {
            if let Action::Click(label) = action {
                let label = label.trim();
                if label == "Cancel" || label == "Confirm" {
                    return match self.card_overwrite_answered(label == "Confirm") {
                        Ok(snap) => Ok(snap),
                        Err(line) => Ok(self.card_alert(&line)),
                    };
                }
            }
        }
        // A file of the list is chosen: the card host runs what it holds as a request of
        // the host (`get_data`, src/hosts/sd.py:53-60; `sdhost`)
        if self.state == sdhost::SELECT {
            if let Action::Click(label) = action {
                if let Some(path) =
                    self.card_file_chosen(label, &normalize_label(&alias(label, &self.spec)))
                {
                    return match self.card_open(&path) {
                        Ok(snap) => Ok(snap),
                        Err(line) => Ok(self.card_alert(&line)),
                    };
                }
            }
        }
        // The button of the card host: the card is mounted and listed before anything is
        // shown (`reset_and_mount`, `select_file`; `sdhost`)
        let host_opens = sdhost::MENUS.contains(&self.state.as_str())
            && matches!(action, Action::Click(label) if normalize_label(&alias(label, &self.spec)) == normalize_label(sdhost::OPEN));
        if host_opens {
            if let Err(failed) = self.card_host_opens() {
                let line = if failed == StorageError::Absent {
                    sdhost::not_inserted()
                } else {
                    hostlines::unexpected(&failed)
                };
                return Ok(self.card_alert(&line));
            }
        }
        let from_card = self.sd_file.is_some();
        let from_camera = self.qr_code.is_some();
        let overlay = if let Action::Pin(p) = action {
            Some(p.as_str())
        } else {
            None
        };
        let prev_state = self.state.clone();
        let was_request = self.in_host_request;
        let was_closed = self.host_closed;
        // The key of the device is on a smartcard that lost its session (card pulled,
        // transport error, wrong card): the keystore is locked from that moment, and the
        // next action, on whatever screen, takes the device back to its PIN screen. An
        // error shown while the card keystore of a device with a PIN is locked (a blocked
        // card, a card that is not there) ends there too, and not in a menu that needs
        // the key of the device
        let pin_set = self.vars.get("pin_set") == Some(&Var::Bool(true));
        if self.state == "error" && self.crypto.on_card() && pin_set && self.crypto.is_locked() {
            if let Action::Click(label) = action {
                if normalize_label(&alias(label, &self.spec)) == "OK" {
                    self.leave_request();
                    self.host_closed = true;
                    self.stack.clear();
                    return Ok(self.enter("pin.enter", 1, "", None));
                }
            }
        } else if self.crypto.card_session_lost() && !self.host_closed {
            self.leave_request();
            self.crypto.lock();
            self.host_closed = true;
            self.stack.clear();
            return Ok(self.enter("pin.enter", 1, "", None));
        }
        // what the smartcard says to a guard is said to this action alone
        self.card_refused = None;
        let mut pin_verdict = None;
        let mut card_loaded = false;
        if matches!(self.state.as_str(), "pin.enter" | "pin.change.old") {
            if let Action::Pin(p) = action {
                if let Some(check) = self.crypto.verify_pin(p) {
                    match check {
                        PinOutcome::Verified { loaded } => {
                            pin_verdict = Some(true);
                            card_loaded = loaded;
                        }
                        PinOutcome::Wrong { tries_left } => {
                            pin_verdict = Some(false);
                            self.set("attempts_left", Var::Int(i64::from(tries_left) + 1));
                        }
                        PinOutcome::Error(line) => {
                            let msg = line.strip_prefix("error: ").unwrap_or(&line);
                            let text = hostlines::smartcard_error(msg);
                            if self.crypto.is_locked() {
                                self.host_closed = true;
                            }
                            return Ok(self.enter("error", 1, "", Some(&text)));
                        }
                    }
                }
            }
        }
        let (t, mut flags, value) = self
            .find_transition(action, overlay, pin_verdict)
            .ok_or_else(|| {
                format!(
                    "no transition for {:?} in state {:?}",
                    action.kind(),
                    self.state
                )
            })?;
        let mut card_pin_changed = false;
        if prev_state == "pin.setup.confirm" && t.to.as_deref() != Some("alert.pin_mismatch") {
            if let Action::Pin(p) = action {
                if self.str_var("pin_flow") == "change" {
                    if let Some(res) = self.crypto.change_pin(p) {
                        res?;
                        card_pin_changed = true;
                    }
                } else if let Some(res) = self.crypto.card_setup(p) {
                    res?;
                    card_pin_changed = true;
                }
            }
        }
        // the keystore at rest is asked before anything of the row is set, and a keystore
        // that refuses refuses the whole row (`keystore_step`): the file chosen on the list
        // is the one it may remove
        if !card_pin_changed {
            self.keystore_step(&t, action, &prev_state, value.as_ref())?;
        }
        // what the card host saved is let go of where the prompt that told of it, or the
        // code of it, is left (`sdhost`)
        if from_card
            && !self.in_host_request
            && t.to.as_deref() == Some("$pop")
            && matches!(self.state.as_str(), sdhost::SAVED | sdhost::CODE)
        {
            self.card_answer_left();
        }
        // the scan of the camera host starts with nothing read, and what it read is let go
        // of where its screen is left: the scan of the legacy ends with its screen (`scan`,
        // src/hosts/qr.py:767-796; `qrhost`)
        if (prev_state == qrhost::SCAN && t.to.as_deref() != Some("$self"))
            || t.to.as_deref() == Some(qrhost::SCAN)
        {
            self.qr_reset_scan();
        }
        self.confirmed = self.confirmation_given(&prev_state, action);
        // the files the keystore of the flash keeps follow the row: the row of a save adds
        // one, the row of a delete removes the one chosen (`keep_key_files`)
        self.keep_key_files(&t, value.as_ref());
        // the entry taken on the menu of the forms is the form of the code of the signed
        // transaction (`qrfmt` of `_show_qr`, src/hosts/sd.py:165-169,179-184): the value
        // of the entry, as the menu of the legacy gives it
        if prev_state == "menu.sd_qr_format" && t.to.as_deref() == Some("alert.tx_signed") {
            if let Some(format) = value.as_ref().and_then(format_of) {
                self.sd_qr_format = format;
                self.psbt_qr = None;
            }
        }
        flags.insert(
            "$value".into(),
            value.as_ref().map(Val::from_json).unwrap_or(Val::Null),
        );
        if let Action::Pin(p) = action {
            flags.insert("$pin".into(), Val::Str(p.clone()));
        }
        if let Action::Text(v) | Action::Mnemonic(v) = action {
            flags.insert("$text".into(), Val::Str(v.clone()));
        }
        if let Action::Click(l) = action {
            // `$label` is the text as sent, the glyph a tap drew included: no row a glyph can
            // take reads it, as the row of a click is chosen by its symbol (`find_transition`)
            flags.insert("$label".into(), Val::Str(l.clone()));
        }
        self.wallet_before(&t, value.as_ref())?;
        if prev_state == "pin.enter"
            && pin_verdict == Some(true)
            && self.vars.get("mnemonic_loaded") != Some(&Var::Bool(true))
        {
            if card_loaded {
                if self.stack.last().map(String::as_str) == Some("menu.init") {
                    if let Some(top) = self.stack.last_mut() {
                        *top = String::from("menu.main");
                    }
                }
                self.set("mnemonic_loaded", Var::Bool(true));
                self.set("wallets", Var::List(vec![String::from("Default")]));
                self.kept_key_came();
            } else if self.stack.is_empty() {
                self.stack.push(String::from("menu.init"));
            }
        }
        // the smartcard: what the row asks of the card is asked before anything of the row is
        // set, and a card that does not answer refuses the whole row (`smartcard`)
        let refused = self.card_refused.take();
        let asked = self.smartcard_step(&t, refused);
        if asked == Asked::Answered {
            self.apply_set(&t.set, &flags);
        }
        // the device opens to its host with this row: the name the card keeps for it is its
        // name from here, and the key that came with the row makes the wallets the card keeps
        // for it the device's; the name the host asked for is final: the card keeps it (`kept`)
        if was_closed && !self.host_closed {
            self.kept_label_loads();
        }
        if self.kept_key_is_new() && asked == Asked::Answered {
            self.kept_wallets_load();
        }
        if asked == Asked::Answered && Model::kept_label_final(&t.set) {
            self.kept_label_stored();
        }
        // the screen of a wallet's address shows what the wallet derives for the index it is at
        if t.to.as_deref() == Some("wallet.address")
            || (prev_state == "wallet.address" && t.to.as_deref() == Some("$self"))
        {
            self.show_wallet_address();
        }
        // the screen of a master public key shows the key of the device at the derivation
        // the user chose
        if t.to.as_deref() == Some("xpub.show") {
            self.show_xpub();
        }
        if t.to.as_deref() == Some("wallet.confirm") && !self.in_host_request {
            self.show_device_wallet_confirm();
        }
        // a switch of the screen of a master public key was tapped: the caption and the code follow it
        if prev_state == "xpub.show" && t.to.as_deref() == Some("$self") {
            self.show_xpub_text();
        }
        // the screens whose code is a payload of its own, as the legacy passes `qr_message`
        // to `QRAlert` and `QRWithSD`, hold what the wallet gives for them
        self.show_code(t.to.as_deref().unwrap_or(""));
        self.host_result = self.map_host_result(t.host_result.as_deref());
        let mut target = t.to.clone().unwrap_or_default();
        let mut error = t.error.clone();
        let mut push = t.push.clone();
        // the card: a row that saves writes here, under the name and with the content of
        // the legacy, or stops on its prompt; a save that fails shows the error of the
        // legacy and no success (`saves`)
        match asked {
            // the smartcard refused: the alert of the legacy, and nothing of the row was set
            Asked::Refused(line) => {
                target = String::from("error");
                error = Some(line);
            }
            // the legacy waits on its screen for a card that is not there: no way back is
            // pushed onto a screen that has no row out of it
            Asked::Waiting => {
                target = String::from("progress.card_wait");
                push = None;
            }
            Asked::Answered => match self.card_step(&t) {
                Err(line) => {
                    target = String::from("error");
                    error = Some(line);
                }
                // the next file of a range is there already after an answer to the same save:
                // the question again, instead of where the row says
                Ok(Some(Gone::Prompt { state })) => target = state,
                Ok(None) => {}
            },
        }
        // a smartcard whose PIN has no try left is blocked, not wiped: its seed is safe
        // and its PUK unblocks it, so the alert of the wipe of the keystore of the device
        // is not what is shown
        if target == "alert.critical_wipe"
            && pin_verdict == Some(false)
            && self.vars.get("attempts_left") == Some(&Var::Int(1))
        {
            target = String::from("error");
            error = Some(hostlines::smartcard_error(
                "The PIN of the smartcard is blocked.\n\nNo more PIN attempts! Unblock it with \
                 its PUK code.",
            ));
        }
        let depth = self.depth_of(&t);
        if let Some(push) = &push {
            self.stack.push(if push == "$from" {
                prev_state.clone()
            } else {
                push.clone()
            });
        }
        if target == "boot" {
            // the device starts over (a wipe, a reboot): closed to its host as at its
            // first start, where every host of the legacy is disabled (src/hosts/core.py:44).
            // No request can be open here: the three rows to `boot` start from alerts and
            // prompts of the device that no command of the host opens
            self.host_closed = true;
            // the keystore at rest is read again as at a boot: the device starts over
            // (`keystore_opens`)
            self.keystore_opens();
        }
        // The confirmation of the review of a transaction the camera brought signs where it
        // signs over USB, and the camera host shows the answer as a code, in the form the
        // request came in: the alert of the code is the last screen of the way (`send_data`,
        // src/hosts/qr.py:1091-1099; `qrhost`)
        if from_camera
            && ((prev_state == "tx.confirm" && target == sdhost::CODE)
                || (target == "$next" && self.pipeline_stages.is_empty()))
        {
            if let Err(line) = self.qr_sign_shown() {
                return Ok(self.qr_alert(&line));
            }
        }
        // The confirmation of the review of a transaction the card brought signs where it
        // signs over USB, and the card host saves the answer at once: the alert that
        // offers the code is the last screen of the way over USB alone (`send_data`
        // follows the answer of the app, src/specter.py:387; `sdhost`)
        if from_card
            && ((prev_state == "tx.confirm" && target == sdhost::CODE)
                || (target == "$next" && self.pipeline_stages.is_empty()))
        {
            return match self.card_sign_end() {
                Ok(snap) => Ok(snap),
                Err(line) => Ok(self.card_alert(&line)),
            };
        }
        if target == "$next" {
            let snap = self.next_stage();
            let signed = self.signed();
            self.words_leave_with_their_screens();
            if !signed {
                return Ok(self.request_refused());
            }
            return Ok(snap);
        }
        if prev_state == "pin.setup.confirm"
            && self.state != "alert.pin_mismatch"
            && matches!(action, Action::Pin(_))
        {
            // the new PIN was confirmed: it is the PIN from now on (set below after enter)
        }
        // what the request was signed to, read before the screen changes: closing the request
        // forgets it, and it is the answer whatever closed it
        let signed = self.answer_signed.clone();
        let mut snap = self.enter(
            &target,
            depth,
            t.pipeline.as_deref().unwrap_or("tx.sign"),
            error.as_deref(),
        );
        if !self.signed() {
            return Ok(self.request_refused());
        }
        if was_request && (target == "$pop" || !self.in_request_screens()) {
            // the request is over, and its tables do not always say how it ended: a popup that
            // closed, or a Cancel, is a user who backed out, a way that went through is a success
            let back = self.leave_request();
            // the screen the way ended on is a screen: a popup only where it is a modal one
            let modal = self.spec.states.get(&self.state).is_some_and(|st| st.modal);
            snap.popup = modal || self.as_popup;
            // a wallet's screen got its own back after the way was drawn: what is returned
            // and kept of the screen says again what the device is on
            if back {
                snap = self.snapshot();
            }
            if let Some(last) = self.trace.last_mut() {
                *last = snap.clone();
            }
            if self.host_result.is_none() {
                // a request that was signed answers with what was signed, whatever closed it.
                // The USB host of the legacy answers a mnemonic it was sent with "error: User
                // cancelled" either way (src/hosts/usb.py, measured on its simulator), and the
                // key is loaded on a confirm all the same (src/specter.py); the command table of
                // the spec says success, and that is answered here
                self.host_result = Some(signed.unwrap_or_else(|| {
                    let tapped = plain(&t.arg.clone().unwrap_or_default()).to_ascii_lowercase();
                    let backed_out = target == "$pop"
                        || tapped.starts_with("cancel")
                        || tapped.starts_with("back");
                    if backed_out {
                        "error: User cancelled"
                    } else {
                        "success"
                    }
                    .to_string()
                }));
            }
        }
        // The request came from a file of the card, and it is over: what the app answered
        // goes where the main menu of the legacy sends it (src/specter.py:385-387): an
        // answer to the card, an error to the alert of the host (`sdhost`)
        if from_card && was_request && !self.in_host_request {
            match self.card_answer_end() {
                Ok(Some(shown)) => {
                    if let Some(last) = self.trace.last_mut() {
                        *last = shown.clone();
                    }
                    snap = shown;
                }
                Ok(None) => {}
                Err(line) => return Ok(self.card_alert(&line)),
            }
        }
        // The request came from the camera, and it is over: an answer that is an error is
        // the alert of the host, as it is for the card (src/specter.py:385-387; `qrhost`)
        if from_camera && was_request && !self.in_host_request {
            if let Err(line) = self.qr_answer_end() {
                return Ok(self.qr_alert(&line));
            }
        }
        // the entry of the screen that is left starts over where the legacy's does: a masked
        // entry (the PIN) at every showing, and a derivation screen empties its entry on OK
        // and on Back (`DerivationScreen.cb`, src/gui/screens/input.py:381-383 and :374-376)
        // and a numeric one on OK (`NumericScreen.cb`, :461-463); the new screen of the
        // legacy starts empty for the same reason (their `__init__`, :354 and :440), and
        // this is what makes the next one start empty here. The row has read the entry by
        // now, and a row that stays on the screen keeps it. The input screen of the legacy,
        // which starts from a suggestion, is not in this rule; and the `digits` command on a
        // screen without an entry still writes the one variable (the console only)
        if self.text_area(&prev_state)["mask"].is_string()
            || (target != "$self"
                && matches!(
                    self.template_of(&prev_state),
                    Some("numeric_input" | "derivation_input")
                ))
        {
            let buf = self.input_buffer(&prev_state);
            self.set(&buf, Var::Str(String::new()));
        }
        // what was typed on an input screen is what it holds while it is shown and under
        // screens shown over it, one screen of its own for each: the legacy loads the same
        // screen again when a popup closes (`close_popup`, src/gui/async_gui.py:62-65). It
        // starts over where the screen is entered again from another screen, where the legacy
        // makes a new one. What the `text` row of the spec fills outlives the screen
        if self.state != prev_state && target != "$pop" {
            self.typed_on.remove(&self.state);
        }
        if matches!(action, Action::Text(_)) {
            self.typed_on.insert(self.state.clone());
        }
        // the warning of a text screen leaves with the screen (`keyboard`)
        self.keyboard_left(&prev_state);
        if prev_state == "pin.setup.confirm" && self.state != "alert.pin_mismatch" {
            if let Action::Pin(p) = action {
                if card_pin_changed || !self.keystore.keeps_nothing() {
                    // the PIN is the card's or keystore's: the entry that confirmed it
                    // is let go of with the screen it was typed on
                    self.set("pin_tmp", Var::Null);
                } else {
                    // the variables stand for the keystore: the PIN is the one they keep
                    self.set("pin", Var::Str(p.clone()));
                }
                let max = if let Var::Int(m) = self
                    .vars
                    .get("attempts_max")
                    .cloned()
                    .unwrap_or(Var::Int(10))
                {
                    m
                } else {
                    10
                };
                self.set("attempts_left", Var::Int(max));
            }
        }
        // the old PIN of a change is kept for the screens of the change alone
        if self.old_pin.is_some()
            && !matches!(
                self.state.as_str(),
                "pin.setup.choose" | "pin.setup.confirm" | "alert.pin_mismatch"
            )
        {
            self.old_pin = None;
        }
        self.words_leave_with_their_screens();
        Ok(snap)
    }
}
