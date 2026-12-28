//! The commands of the host (USB) and their dispatch on [`Model`].

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;

use zeroize::{Zeroize, Zeroizing};

use crate::crypto::is_space;
use crate::{json_string_list, no_app_knows_line, Action, Model, Review, Reviewed, Snapshot, Var};

/// The words as the backup app of the legacy reads them: `stream.read().strip()`
/// (src/apps/backup.py:23). `str.strip()` on the device takes off the blanks of ASCII
/// only (measured on the oracle, 2026-12-18: U+00A0, U+2028 and U+3000 stay, where the
/// `str::trim` of Rust would take them): words behind another blank make no key there.
fn device_strip(words: &str) -> &str {
    words.trim_matches(is_space)
}

impl Model {
    /// Whether the first 40 bytes of a request say `index=`, as the legacy reads them
    /// (`parse_stream` of its wallets app, `stream.read(40)`).
    fn names_an_index(request: &str) -> bool {
        let head = request.as_bytes();
        let head = &head[..head.len().min(40)];
        head.windows(6).any(|window| window == b"index=")
    }

    /// The popup a host request showed first (later screens of the same request are not reported),
    /// looked for from `from`, where the request began in the trace: a request a story makes again
    /// is its own request, and reports its own popup (#93).
    fn first_popup(latest: &Snapshot, first_state: &str, model: &Model, from: usize) -> Snapshot {
        for s in &model.trace[from.min(model.trace.len())..] {
            if s.state == first_state && s.popup {
                return s.clone();
            }
        }
        latest.clone()
    }

    // ------------------------------------------------------------ host (USB)
    /// Which row of the command table handles this request, as the host of the legacy names
    /// it (`process_host_request`, src/specter.py): a command is said by its first word,
    /// cut at the space, as each app compares it for equality; the backup is said by `bip39:`
    /// (`src/apps/backup.py`), and the word `backup` alone is the request of no app.
    /// `set_mnemonic` is a call between apps (`cross_app_communicate`, src/specter.py:224-237):
    /// no app of the host has the prefix.
    ///
    /// The first word is what the 20 first bytes of the request hold before a blank, and a
    /// request shorter than 20 bytes with no blank is its own word (`get_prefix`,
    /// src/app.py:32-43). A word that no app has names nothing, and nothing more is read of
    /// the request: it is tried as a mnemonic, as the legacy tries it (#506). The two rows
    /// the table detects by the payload, `import_mnemonic` and `verify_address`, are never
    /// said by a word. A request that has no first word is read by its first 40 bytes, and by
    /// nothing else, as the wallets app reads it (`parse_stream`,
    /// src/apps/wallets/manager.py:153-203): `UR:BYTES/` or the base64 prefix of a PSBT
    /// signs; a marker of a descriptor with no `?` there adds a wallet; the scheme of an
    /// address, or `index=`, verifies an address. What is left is tried as a mnemonic.
    pub(crate) fn cmd_of(&self, request: &str) -> String {
        let bytes = request.as_bytes();
        let word: Option<&str> = match bytes[..bytes.len().min(20)].iter().position(|b| *b == b' ')
        {
            Some(blank) => Some(&request[..blank]),
            None if bytes.len() < 20 => Some(request),
            None => None,
        };
        match word {
            Some("bip39:") => return "backup".into(),
            Some(word) if word != "set_mnemonic" && self.said_by_a_word(word) => {
                return word.to_owned();
            }
            Some(_) => return "import_mnemonic".into(),
            None => {}
        }
        let head = &bytes[..bytes.len().min(40)];
        let says = |marker: &[u8]| head.windows(marker.len()).any(|window| window == marker);
        if request.starts_with("cHNi") || request.starts_with("UR:BYTES/") {
            "sign".into()
        } else if (says(b"&") || says(b"tr(") || says(b"wsh(") || says(b"sh(")) && !says(b"?") {
            "addwallet".into()
        } else if request.starts_with("bitcoin:")
            || request.starts_with("BITCOIN:")
            || Self::names_an_index(request)
        {
            "verify_address".into()
        } else {
            "import_mnemonic".into()
        }
    }

    /// Whether a row of the command table is said by this first word: its `prefix` is the
    /// word (`spec/flows/host.json`). The rows detected by the payload say `(detected)`
    /// there, and the exports of other wallet software say so too.
    fn said_by_a_word(&self, word: &str) -> bool {
        self.spec
            .commands
            .get(word)
            .and_then(|row| row.get("prefix"))
            .and_then(serde_json::Value::as_str)
            == Some(word)
    }

    /// The screens the command table names for this command, without their notes.
    pub(crate) fn command_screens(&self, cmd_id: &str) -> Vec<String> {
        self.spec
            .commands
            .get(cmd_id)
            .and_then(|c| c["gui"].as_array())
            .map(|a| {
                a.iter()
                    .filter_map(|g| {
                        g.as_str()
                            .map(|x| x.split(" (").next().unwrap_or("").to_string())
                    })
                    .collect()
            })
            .unwrap_or_default()
    }

    /// First screen the command table names for this command, if any.
    fn host_first_screen(&self, cmd_id: &str) -> Option<String> {
        self.command_screens(cmd_id)
            .iter()
            .find(|g| {
                self.spec.states.contains_key(g.as_str()) && !g.starts_with("prompt.wallet_nokey")
            })
            .cloned()
    }

    /// The line of the legacy's host for a request no app knows and that makes no key
    /// (`maybe_import_mnemonic` refused it): what is left of the request after its first
    /// 240 bytes, as MicroPython prints a hundred bytes at most ([`no_app_knows_line`]).
    pub(crate) fn no_app_knows(request: &str) -> String {
        format!("error: {}", no_app_knows_line(request))
    }

    /// Answer of a command that needs no interaction (fingerprint, listwallets, ...):
    /// what the model holds, or what the wallet answers.
    fn table_answer(&mut self, cmd_id: &str) -> String {
        match cmd_id {
            "listwallets" => {
                let names: Vec<String> = match self.vars.get("wallets") {
                    Some(Var::List(l)) => l.clone(),
                    _ => vec![],
                };
                // the names as the legacy writes them: `json.dumps` of Python
                json_string_list(&names)
            }
            "getlabel" => {
                let l = self.str_var("label");
                if l.is_empty() {
                    "Specter-DIY".into()
                } else {
                    l
                }
            }
            other => {
                let network = self.str_var("network");
                let args = self.host_args.clone();
                self.crypto
                    .answer(other, &args, &network)
                    .unwrap_or_else(|refused| refused)
            }
        }
    }

    /// Show a host-opened screen above the current one.
    fn open_host(&mut self, state: &str) -> Snapshot {
        self.stack.push(self.state.clone());
        self.in_host_request = true;
        self.as_popup = true;
        self.state = state.to_string();
        self.emit()
    }

    /// Begin a host request. `Some(snapshot)` is the first popup the user must
    /// answer on the device; `None` means the answer comes from the tables.
    pub fn host_begin(&mut self, request: &str) -> Option<Snapshot> {
        // what a request of the card's or the camera's left open is not this request's
        self.card_forget();
        self.qr_forget();
        let cmd_id = self.cmd_of(request);
        if self.in_host_request {
            // a request still open is over before this one begins, and the screen under it is back
            self.in_host_request = false;
            self.as_popup = false;
            self.state = self.stack.pop().unwrap_or_else(|| "menu.main".into());
            self.request_over();
        }
        self.host_result = None;
        self.answer_signed = None;
        self.wallet_under = None;
        self.host_cmd = Some(cmd_id.clone());
        // a request told by its payload (a bare PSBT, a descriptor, the words of a mnemonic)
        // is all args; one with its command word is what follows the word, or what follows
        // the prefix the legacy knows it by (`bip39:` of the backup). The two rows the table
        // detects by the payload are all args whoever says their name: no app of the legacy
        // has the word, and it tries `import_mnemonic <words>` as a mnemonic, word and all
        // (#506)
        let said = if cmd_id == "backup" {
            "bip39:"
        } else {
            cmd_id.as_str()
        };
        let word = format!("{said} ");
        let by_payload = matches!(cmd_id.as_str(), "import_mnemonic" | "verify_address");
        self.host_args = Zeroizing::new(if by_payload {
            request.to_string()
        } else {
            match request.strip_prefix(&word) {
                Some(args) => args.to_string(),
                None if request == said => String::new(),
                None => request.to_string(),
            }
        });
        self.host_flags.clear();
        self.in_host_request = false;
        self.as_popup = false;
        // a device closed to its host is asked nothing of it, not even what the model
        // would show or answer by itself (the words of an import or of a backup, a
        // label, the list of the wallets): the legacy disables its hosts until the PIN is
        // set or entered and for as long as a lock lasts (`Host.enabled`,
        // src/hosts/core.py:44, `enable` from the menus, src/specter.py:243-247, :334-338, `disable`
        // from `Specter.lock`, :629-635), and its apps refuse with their line
        // (src/apps/xpubs/xpubs.py:258-259). Asked before the first screen, where every
        // request of the host begins: the lock of the model covers every wallet, the one
        // of the recorded answers included, and `is_locked` what a wallet knows of it
        if self.host_closed || self.crypto.is_locked() {
            self.host_result = Some(String::from("error: Device is locked"));
            return None;
        }
        let first = self.host_first_screen(&cmd_id);
        let first = match first.as_deref() {
            Some("prompt.signmessage") => {
                // the user signs what the screen shows: the wallet reads the request
                // before the screen opens
                match self
                    .crypto
                    .show_message(&self.host_args, &self.str_var("network"))
                {
                    Err(refused) => {
                        self.host_result = Some(refused);
                        None
                    }
                    Ok(shown) => {
                        self.set("path", Var::Str(shown.path));
                        self.set("message", Var::Str(shown.message));
                        Some(self.open_host("prompt.signmessage"))
                    }
                }
            }
            Some("prompt.setlabel") => {
                // the label is read after the prefix and stripped, and one that is nothing
                // raises before the Prompt is made (src/apps/label.py:33-35); a request of the
                // word alone is left at its end by `get_prefix` (src/app.py), so there is no
                // label to read. The USB host answers "error: " and the message of the error
                // alone (src/hosts/usb.py:169-170), as for the words of a backup
                if request
                    .split_once(' ')
                    .map_or("", |(_, label)| label)
                    .trim()
                    .is_empty()
                {
                    self.host_result = Some(String::from("error: Device label cannot be empty"));
                    None
                } else {
                    let new_label = request
                        .split_once(' ')
                        .map_or_else(String::new, |(_, label)| label.to_string());
                    let old_label = self.str_var("label");
                    self.set("label_new", Var::Str(new_label.clone()));
                    self.set("current label", Var::Str(old_label));
                    self.set("label", Var::Str(new_label));
                    Some(self.open_host("prompt.setlabel"))
                }
            }
            Some("wallet.confirm") => {
                let (name, descriptor) = self.host_wallet();
                self.set("new_wallet_name", Var::Str(name.clone()));
                // whether one of the keys is the device's is the wallet's to say; the wallet
                // of the device is written over only where a popup opens
                let screen = match self.crypto.check_wallet(&name, &descriptor) {
                    Err(refused) => Err(refused),
                    Ok(mine) => Ok(if mine {
                        "wallet.confirm"
                    } else {
                        "prompt.wallet_nokey"
                    }),
                };
                // the line of the policy is the wallet's too: the legacy asks the wallet it
                // was asked about (`confirm_new_wallet`,
                // src/apps/wallets/manager.py:671-681), and the screen of confirmation shows
                // it, also where the warning that no key is the device's comes first. Where
                // the wallet knows none, the model keeps what it holds; where it refuses,
                // no line of another wallet stands in for this one
                let policy = match screen.as_ref() {
                    Err(_) => None,
                    Ok(_) => match self.crypto.wallet_policy(&descriptor) {
                        Ok(policy) => policy,
                        Err(_) => Some(String::new()),
                    },
                };
                // A wallet that refuses the check refuses the request: the host is answered
                // with its refusal (a locked device says so: `INV.locked-answers-nothing`),
                // never left waiting for an answer that does not come.
                match screen {
                    Err(refused) => {
                        self.host_result = Some(refused);
                        None
                    }
                    Ok(screen) => {
                        self.keep_wallet_screen();
                        self.set("wallet.name", Var::Str(name));
                        if let Some(policy) = policy {
                            self.set("policy", Var::Str(policy));
                        }
                        Some(self.open_host(screen))
                    }
                }
            }
            Some("mnemonic.imported") => {
                // the legacy reads the first line of the request as the words of a mnemonic
                // (`maybe_import_mnemonic`, src/specter.py: cut at a carriage return, then
                // at a line feed) and judges that line as it is cut (`bip39.mnemonic_is_valid`
                // strips nothing, :666-670): a blank before or after the words is refused.
                // Its other forms of one (digits, raw bytes) are not in this build, and what
                // makes no key gets no screen: the answer is that of a request no app knows
                let first = self
                    .host_args
                    .split('\r')
                    .next()
                    .unwrap_or("")
                    .split('\n')
                    .next()
                    .unwrap_or("")
                    .to_string();
                if self.crypto.mnemonic_is_valid(&first) {
                    self.set("import words", Var::Str(first));
                    Some(self.open_host("mnemonic.imported"))
                } else {
                    self.host_result = Some(Self::no_app_knows(request));
                    None
                }
            }
            Some("prompt.slip77") => {
                // the legacy refuses before any screen when the device has no key
                match self.crypto.slip77() {
                    Err(refused) => {
                        self.host_result = Some(refused);
                        None
                    }
                    Ok(_) => Some(self.open_host("prompt.slip77")),
                }
            }
            Some("wallet.address") => {
                let network = self.str_var("network");
                // the legacy finds the wallet that owns the address before any screen
                // opens, and answers without one when it finds none
                match self.crypto.show_address(&cmd_id, &self.host_args, &network) {
                    Err(refused) => {
                        self.host_result = Some(refused);
                        None
                    }
                    Ok(shown) => {
                        if let Some(shown) = &shown {
                            self.keep_wallet_screen();
                            self.show_address(shown);
                        }
                        // the legacy answers the address it was asked for, or success for
                        // one it verified, however the screen closes: Close is how it ends.
                        // Where no address is known the command table's rule answers
                        let answer = match shown.as_ref() {
                            _ if cmd_id == "verify_address" => String::from("success"),
                            Some(shown) => shown.address.clone(),
                            None => String::from("success"),
                        };
                        self.answer_signed = Some(answer);
                        Some(self.open_host("wallet.address"))
                    }
                }
            }
            Some("prompt.backup") => {
                // the legacy's backup app shows the words of the request and loads them when
                // the user confirms; words that make no key are refused before any screen
                // (src/apps/backup.py:23-25), and the USB host answers "error: " and the message
                // of the error alone: `self.respond(b"error: %s" % e)` (src/hosts/usb.py:169-170),
                // and the error of an app prints no name of its own (src/errors.py)
                let words = device_strip(&self.host_args).to_string();
                if !self.crypto.mnemonic_is_valid(&words) {
                    self.host_result = Some(String::from("error: Invalid mnemonic!"));
                    None
                } else {
                    // the table lists `mnemonic`, and the row of Confirm takes it from `payload`
                    self.set("payload", Var::Str(words.clone()));
                    self.set("mnemonic", Var::Str(words));
                    Some(self.open_host("prompt.backup"))
                }
            }
            _ if cmd_id == "sign" => {
                let network = self.str_var("network");
                let psbt = self.host_args.clone();
                match self.crypto.review(&psbt, &network) {
                    Err(refused) => {
                        // a request the wallet refuses to sign gets no screen
                        self.host_result = Some(refused);
                        None
                    }
                    Ok(review) => {
                        self.set("signed_inputs", Var::Int(review.signed as i64));
                        self.set("num_inputs", Var::Int(review.inputs as i64));
                        self.set("inputs summary", Var::Str(review.summary.clone()));
                        self.set("page lines", Var::List(review.page.clone()));
                        self.set("page2 lines", Var::List(review.page2.clone()));
                        // the legacy forces the switch of the details on when an input
                        // carries a sighash type (transaction.py:18-29)
                        self.set("details", Var::Bool(review.custom_sighash));
                        self.set("custom sighash list", Var::Str(review.sighash_list.clone()));
                        self.host_flags = Review::flags(&review);
                        self.reviewed = Some(Reviewed {
                            digest: review.digest,
                            page: review.page.clone(),
                            page2: review.page2.clone(),
                        });
                        self.review_open = true;
                        self.stack.push(self.state.clone());
                        self.in_host_request = true;
                        self.as_popup = true;
                        self.start_pipeline("tx.sign");
                        Some(self.trace.last().unwrap().clone())
                    }
                }
            }
            _ if cmd_id == "getrandom" && self.refuses_random_count() => None,
            _ => {
                self.host_result = Some(self.table_answer(&cmd_id));
                // what was asked is not kept past its answer
                self.host_args.zeroize();
                None
            }
        };
        self.words_leave_with_their_screens();
        first
    }

    /// Whether the app of the legacy refuses the count of a `getrandom` request before anything
    /// is shown, and if so, with the line written to the answer: the count after the prefix,
    /// one that is no number leaving the default of 32 bytes; a negative count, or one over
    /// 1000, raises, and the line of a negative count carries the count
    /// (src/apps/getrandom.py:31-40). The USB host answers "error: " and the message of the
    /// error alone (src/hosts/usb.py:169-170). A count that does not fit in an `i64` is the
    /// default here, where the runtime of the simulator parses it and the app refuses it
    /// (#88); the build of the device may differ from the simulator's.
    fn refuses_random_count(&mut self) -> bool {
        let count: i64 = self.host_args.trim().parse().unwrap_or(32);
        if (0..=1000).contains(&count) {
            return false;
        }
        self.host_result = Some(if count < 0 {
            format!("error: Seriously? {count} bytes? No...")
        } else {
            String::from("error: Sorry, 1k bytes max.")
        });
        // what was asked is not kept past its answer
        self.host_args.zeroize();
        true
    }

    /// A host request driven to its end by always tapping `confirm`, as the stories do.
    pub fn host(&mut self, request: &str, confirm: Option<&str>) -> Result<Snapshot, String> {
        let confirm = confirm.unwrap_or("Confirm").to_string();
        let from = self.trace.len();
        let Some(first) = self.host_begin(request) else {
            return Ok(self.snapshot());
        };
        let first_state = self.state.clone();
        let mut snap = first;
        let screens = self.command_screens(self.host_cmd.as_deref().unwrap_or(""));
        for _ in 0..16 {
            if !self.in_host_request
                || self.host_result.is_some()
                || self.state == "alert.tx_signed"
                || !screens.contains(&self.state)
            {
                break;
            }
            self.act(&Action::Click(confirm.clone()))?;
            snap = self.trace.last().unwrap().clone();
        }
        if first_state == "prompt.setlabel"
            && self.host_result.as_deref() == Some("error: User cancelled")
        {
            let old = self.str_var("current label");
            self.set("label", Var::Str(old));
        }
        if self.host_cmd.as_deref() == Some("sign") && self.state == "alert.tx_signed" {
            // USB answers with the PSBT itself: no QR alert stays up
            self.signed();
            self.enter("$pop", 1, "", None);
        }
        Ok(Self::first_popup(&snap, &first_state, self, from))
    }
}
