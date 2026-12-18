//! The end of a request of the host: the signature for the transaction the user confirmed at
//! its review, taken wherever the request ends on it, and the refusal of the wallet; the name
//! and the descriptor of the wallet the host wants to add; what a result of the flow tables
//! becomes on a host; and the `set` an entry of the flow carries, applied to the variables.

use super::*;

impl Model {
    /// The last screen of a request that was signed: USB answers with the PSBT itself,
    /// so the answer is made the moment that screen is reached. The signature is for the
    /// transaction the user confirmed at its review, and for no other: the wallet is asked
    /// with the digest the confirmation names, and nothing is signed where no confirmation
    /// was given ([`UNCONFIRMED`]) or where the wallet holds another transaction
    /// ([`ANOTHER_TRANSACTION`]). `false` when nothing was signed: the host has the line of
    /// the refusal, and the screen that says the transaction is signed must not stay up.
    pub(crate) fn signed(&mut self) -> bool {
        if !(self.review_open && self.state == "alert.tx_signed" && self.host_result.is_none()) {
            return true;
        }
        self.sign_reviewed()
    }

    /// The signature for the transaction the user confirmed at its review, and for no
    /// other ([`Model::signed`]): taken wherever the request ends on it, before the alert
    /// of the way over USB for the request of a file of the card (`sdhost`). `false` when
    /// nothing was signed, and the host has the line of the refusal.
    pub(crate) fn sign_reviewed(&mut self) -> bool {
        self.review_open = false;
        let Some(confirmed) = self.confirmed.take() else {
            self.host_result = Some(format!("error: {UNCONFIRMED}"));
            return false;
        };
        // what the user chose on the prompt about sighash flags is the spec's variable
        // `sighash`: `ALL` is "Only sign ALL", anything else the types provided
        let sighash = if self.str_var("sighash") == "ALL" {
            Sighash::DefaultOnly
        } else {
            Sighash::Provided
        };
        match self.crypto.sign(sighash, confirmed.digest) {
            Ok(answer) => {
                self.host_result = Some(answer.clone());
                self.answer_signed = Some(answer);
                true
            }
            Err(refused) => {
                self.host_result = Some(refused);
                false
            }
        }
    }

    /// The request ends here with a refusal of the wallet: back to the screen the request
    /// came from, the way a request the user backed out of ends.
    ///
    /// Not when the session with the card is gone (the card left while the transaction was on
    /// screen): nothing was signed, the keystore is locked from that moment, and the user is
    /// told so on the panel ([`hostlines::card_session_lost`]), as the camera and the card
    /// hosts tell of an error. The OK of the alert goes to the PIN screen, where the user is
    /// asked for the card again.
    pub(crate) fn request_refused(&mut self) -> Snapshot {
        self.leave_request();
        if self.crypto.card_session_lost() {
            self.crypto.lock();
            self.host_closed = true;
            self.stack.clear();
            let said = self
                .host_result
                .as_deref()
                .and_then(|line| line.strip_prefix("error: "))
                .unwrap_or("the card did not answer");
            let line = hostlines::card_session_lost(said);
            return self.enter("error", 1, "", Some(&line));
        }
        self.close_host_popup()
    }

    /// The name and the descriptor of the wallet the host wants to add, as `Wallet.parse` of
    /// the device gives them (src/apps/wallets/wallet.py:298-306): the name is what stands
    /// before the last `&`, so that a name may hold one, and `Untitled` without one. Two
    /// things are the port's own, said in the README of `rust/crypto`: the blanks at the ends
    /// of a name are not part of it, and an empty name is no name (#470).
    pub(crate) fn host_wallet(&self) -> (String, String) {
        let (name, descriptor) = match self.host_args.rsplit_once('&') {
            Some((name, descriptor)) => (name.trim(), descriptor),
            None => ("Untitled", self.host_args.as_str()),
        };
        let name = if name.is_empty() { "Untitled" } else { name };
        (name.to_string(), descriptor.to_string())
    }

    pub(crate) fn map_host_result(&self, result: Option<&str>) -> Option<String> {
        // the placeholders of the flow tables: what the wallet answers to the request
        let refused = |r: Result<String, String>| r.unwrap_or_else(|refused| refused);
        match result {
            Some("<base64 signature>") => Some(refused(
                self.crypto
                    .sign_message(&self.host_args, &self.str_var("network")),
            )),
            Some("<wif>") => Some(refused(self.crypto.slip77())),
            Some("<label>") => Some(self.str_var("label")),
            other => other.map(str::to_string),
        }
    }

    pub(crate) fn apply_set(&mut self, ops: &[J], flags: &BTreeMap<String, Val>) {
        for op in ops {
            let kind = op["op"].as_str().unwrap_or("");
            let key = op["key"].as_str().unwrap_or("");
            let fval = |name: &str| flags.get(name).cloned().unwrap_or(Val::Null);
            match kind {
                "clear_stack" => self.stack.clear(),
                "set" => self.set(key, Var::from_json(&op["value"])),
                "set_from" => {
                    let from = op["from"].as_str().unwrap_or("");
                    let mut v = match from {
                        "pin" | "text" | "label" => fval(&format!("${}", from)),
                        "value" => fval("$value"),
                        "recommended type" => match recommended_type(&self.str_var("derivation")) {
                            Some(t) => Val::Str(t.to_string()),
                            None => Val::Null,
                        },
                        "index+1" => Val::Int(self.int_var("index") + 1),
                        "index-1" => Val::Int((self.int_var("index") - 1).max(0)),
                        "changed" => Val::Bool(true),
                        "-1" => Val::Int(self.int_var("attempts_left") - 1),
                        "attempts_max" => Val::Int(self.int_var("attempts_max")),
                        "account_input or 0" => {
                            Val::Int(typed_number(&self.str_var("account_input")).unwrap_or(0))
                        }
                        "account_input or account" => Val::Int(
                            typed_number(&self.str_var("account_input"))
                                .unwrap_or_else(|| self.int_var("account")),
                        ),
                        "m/$text" => Val::Str(typed_path(&self.str_var("account_input"))),
                        "12 + 6*item for mnemonics" => {
                            Val::Int(12 + 6 * self.int_var("bip85.item"))
                        }
                        "derived" => Val::Str("derived mnemonic".into()),
                        "payload" => Val::Str(String::new()),
                        "mnemonic" => fval("$text"),
                        "rename_text" => Val::Str(self.str_var("rename_text")),
                        "request_label" => Val::Str(self.str_var("label_new")),
                        "current_label" => Val::Str(self.str_var("current label")),
                        _ => Val::Null,
                    };
                    let var = match &mut v {
                        Val::Str(s) => Var::Str(core::mem::take(s)),
                        Val::Int(i) => Var::Int(*i),
                        Val::Bool(b) => Var::Bool(*b),
                        Val::Null => Var::Null,
                    };
                    if key == "wallet.name" && from == "rename_text" {
                        let old = self.str_var("wallet.name");
                        let new = self.str_var("rename_text");
                        if let Some(Var::List(l)) = self.vars.get_mut("wallets") {
                            for w in l.iter_mut() {
                                if *w == old {
                                    *w = new.clone();
                                }
                            }
                        }
                        if old != new {
                            self.crypto.rename_wallet(&old, &new);
                            self.kept_wallet_renamed(&old, &new);
                        }
                    }
                    self.set(key, var);
                }
                "dec" => self.set(key, Var::Int(self.int_var(key) - 1)),
                "inc" => self.set(key, Var::Int(self.int_var(key) + 1)),
                "index+1" => self.set(key, Var::Int(self.int_var("index") + 1)),
                "index-1" => self.set(key, Var::Int((self.int_var("index") - 1).max(0))),
                "account_from_input" => {
                    let parsed = self.str_var("account_input").parse::<i64>().ok();
                    let v = parsed.unwrap_or(match op["fallback"].as_str() {
                        Some("account") => self.int_var("account"),
                        _ => 0,
                    });
                    self.set(key, Var::Int(v));
                }
                "derive_path" => {
                    self.set(key, Var::Str(typed_path(&self.str_var("account_input"))))
                }
                "wallet_remove_current" => {
                    let name = self.str_var(key);
                    if let Some(Var::List(l)) = self.vars.get_mut("wallets") {
                        l.retain(|w| *w != name);
                    }
                    self.crypto.remove_wallet(&name);
                    self.kept_wallet_removed(&name);
                }
                "wallet_append" => {
                    let name = self.str_var(key);
                    if let Some(Var::List(l)) = self.vars.get_mut("wallets") {
                        l.push(name);
                    }
                }
                _ => {}
            }
        }
    }
}
