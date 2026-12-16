//! The screens a request of the host is on and what it leaves open when a row walks out of
//! it; the confirmation an action gives at the confirmation of a transaction; and the secrets
//! of the model: the variables that hold one for a time, what makes them leave with their
//! screens, what is forgotten at the end of a request and at a wipe, and the words of a key.

use super::*;

impl Model {
    /// The words of a new key are the model's only while the screen that shows them is
    /// up, under a popup of the host included: a popup is over the screen that was up when
    /// it opened, and what that screen kept, it keeps.
    pub(crate) fn words_leave_with_their_screens(&mut self) {
        if !self.in_host_request && self.state != "mnemonic.new" {
            self.set("new key words", Var::Str(String::new()));
        }
        // what the screens of a code hold of the key leaves with them: the forms of the
        // recovery phrase, and the words, keys and entropy BIP-85 derives
        if !self.in_host_request && !Self::CODE_SCREENS.contains(&self.state.as_str()) {
            for var in [
                "qr_message",
                "qr_message_hex",
                "mnemonic qr message",
                "bip85 value",
            ] {
                if self.vars.get(var).is_some_and(|held| held.as_str() != "") {
                    self.set(var, Var::Str(String::new()));
                }
            }
        }
    }

    /// How many screens a row's `$pop` takes off the stack.
    pub(crate) fn depth_of(&self, t: &Transition) -> usize {
        match &t.depth {
            J::Number(n) => n.as_i64().unwrap_or(1) as usize,
            J::String(s) if s.starts_with('$') => self
                .vars
                .get(&s[1..])
                .and_then(|v| {
                    if let Var::Int(i) = v {
                        Some(*i as usize)
                    } else {
                        None
                    }
                })
                .unwrap_or(1),
            _ => 1,
        }
    }

    /// True while the model is on one of the screens the command table names for the request
    /// under way.
    pub(crate) fn in_request_screens(&self) -> bool {
        self.command_screens(self.host_cmd.as_deref().unwrap_or(""))
            .contains(&self.state)
    }

    /// Closes what a request left open when a row walked out of it without `$pop`. The
    /// screen the request opened over stays on the stack: a row that walks out does not
    /// take it, only `$pop` does, so the way back from the walk-out closes on it. True
    /// when a wallet's screen got its own back.
    pub(crate) fn leave_request(&mut self) -> bool {
        if self.in_host_request {
            self.in_host_request = false;
            self.as_popup = false;
            self.request_over()
        } else {
            false
        }
    }

    /// The confirmation an action gives where it gives one: Confirm at the confirmation of a
    /// transaction (`tx.confirm`), on the pages of the transaction the review showed
    /// ([`Model::reviewed`]). Nothing for any other action, and nothing where the pages on
    /// the screen are not those of the review: what the user confirmed then is not the
    /// transaction the wallet will sign.
    pub(crate) fn confirmation_given(&self, state: &str, action: &Action) -> Option<Confirmation> {
        if state != "tx.confirm" || !matches!(action, Action::Click(label) if label == "Confirm") {
            return None;
        }
        let reviewed = self.reviewed.as_ref()?;
        let shown = match (self.vars.get("page lines"), self.vars.get("page2 lines")) {
            (Some(Var::List(page)), Some(Var::List(page2))) => {
                page == &reviewed.page && page2 == &reviewed.page2
            }
            _ => false,
        };
        if !shown {
            return None;
        }
        // and a row of the page is on the screen: a title that pushes every row of the page
        // off it leaves nothing that was read
        if !page_of(&self.spec, self, &self.snapshot()).is_some_and(|page| page.shown > 0) {
            return None;
        }
        let details = self.vars.get("details") == Some(&Var::Bool(true));
        let first = self.int_var(if details {
            "page2 scroll"
        } else {
            "page scroll"
        });
        Some(Confirmation {
            digest: reviewed.digest,
            details,
            first: first.max(0) as usize,
        })
    }

    /// The request of the host is over, however it ended: what was read or sent for it is
    /// forgotten here and in the wallet, and what its popup wrote over the screen under
    /// it is put back. True when a wallet's screen got its own back.
    pub(crate) fn request_over(&mut self) -> bool {
        self.review_open = false;
        self.reviewed = None;
        self.confirmed = None;
        self.host_flags.clear();
        self.host_args.zeroize();
        for var in [
            "inputs summary",
            "num_inputs",
            "page lines",
            "page2 lines",
            "custom sighash list",
            "signed_inputs",
            "sighash",
            "page scroll",
            "page2 scroll",
            "details",
        ] {
            self.vars.remove(var);
        }
        self.forget_words();
        // the words of a backup are the wallet's once it took them, and nobody's otherwise
        if self.host_cmd.as_deref() == Some("backup") {
            for var in ["payload", "mnemonic"] {
                self.vars.remove(var);
            }
        }
        self.answer_signed = None;
        self.release_signed_psbt();
        self.qr_code = None;
        let under = self.wallet_under.take();
        let back = under.is_some();
        if let Some(under) = under {
            for (name, value) in Self::WALLET_VARS.iter().zip(under) {
                match value {
                    Some(value) => {
                        self.vars.insert((*name).to_string(), value);
                    }
                    None => {
                        self.vars.remove(*name);
                    }
                }
            }
        }
        self.crypto.cancel();
        back
    }

    /// Keeps what the wallet's screens show for the screen under the popup a request is
    /// about to open: the popup writes the wallet of the request into the variables
    /// ([`Model::WALLET_VARS`]), and the screen the device was on has its own back when
    /// the request is over, whatever closes it.
    pub(crate) fn keep_wallet_screen(&mut self) {
        self.wallet_under = Some(core::array::from_fn(|at| {
            self.vars.get(Self::WALLET_VARS[at]).cloned()
        }));
    }

    /// The variables that hold a secret for a time: the PIN, a passphrase, the words of a
    /// key as they are typed, shown or sent, and what a request of the host carried of it.
    pub(crate) const SECRET_VARS: [&'static str; 13] = [
        "pin",
        "pin_tmp",
        "pin_input",
        "passphrase",
        "recover_text",
        "new key words",
        "import words",
        "mnemonic",
        "mnemonic qr message",
        "bip85 value",
        "qr_message",
        "qr_message_hex",
        "payload",
    ];

    /// The secrets the model holds for a time are not kept past a wipe: each variable is
    /// what it was at the first start (the default of the spec, or not there), let go of
    /// wiped as [`Var`] is, and what is left of the request of the host is wiped too.
    pub(crate) fn forget_secrets(&mut self) {
        for var in Self::SECRET_VARS {
            match self.spec.default_variables.get(var) {
                Some(default) => self.set(var, Var::from_json(default)),
                None => {
                    self.vars.remove(var);
                }
            }
        }
        self.host_args.zeroize();
        self.release_signed_psbt();
        self.card_key = None;
        self.old_pin = None;
        self.card_forget();
        self.qr_forget();
    }

    /// The words the host sent for an import are not the model's to keep: they are the
    /// wallet's once it took them, and nobody's when the import was not confirmed.
    fn forget_words(&mut self) {
        self.set("import words", Var::Str(String::new()));
    }

    /// Asks the wallet for a new key of `words` words and keeps what is to be shown for
    /// it: the words the wallet made, or the recorded phrase where it names none.
    pub(crate) fn make_phrase(&mut self, words: usize) -> Result<(), String> {
        let made = self.crypto.generate(words)?;
        let shown = if made.is_empty() {
            self.recorded_phrase()
        } else {
            made
        };
        self.set("new key words", Var::Str(shown));
        Ok(())
    }

    /// The phrase the spec records for its test mnemonic: what the model shows where the
    /// wallet names no words.
    pub(crate) fn recorded_phrase(&self) -> String {
        self.spec
            .test_vector("phrase")
            .unwrap_or_default()
            .to_string()
    }
}
