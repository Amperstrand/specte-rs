//! What the wallet must do before a row is applied, or the row is refused: the key
//! loaded from the keystore, from the card or from the words typed, a phrase made for
//! the screen of a new key, the passphrase that derives the key again, the lock and
//! the unlock with the PIN, a wallet added; and the files the keystore keeps after a
//! save or a delete.

use super::*;

impl Model {
    /// The files the keystore of the flash keeps, as the legacy keeps them: the row that ends
    /// on the alert of a save adds the file of the name typed on the screen of the name
    /// (`save_mnemonic`, src/keystore/flash.py:227-239), the row of a delete removes the file
    /// chosen on the list (`delete_mnemonic`, :295-306). The list of the selection reads them
    /// (`buttons_of`).
    ///
    /// Where the keystore at rest keeps the files, its list is the model's once the row is
    /// done with the flash (`keystore_step`): a save on the flash, and a delete, after which
    /// nothing is saved where nothing is left. Where it keeps nothing the list follows the
    /// row alone.
    pub(crate) fn keep_key_files(&mut self, row: &Transition, chosen: Option<&J>) {
        let saved_to_the_flash =
            row.to.as_deref() == Some("alert.key_stored") && self.str_var("media") != "sd";
        let deleted = row.to.as_deref() == Some("alert.key_deleted");
        if !self.keystore.keeps_nothing() {
            if saved_to_the_flash || deleted {
                if let Ok(files) = self.keystore.files() {
                    self.set("key files", Var::List(files.clone()));
                    if deleted {
                        self.set("key_saved", Var::Bool(!files.is_empty()));
                    }
                }
            }
            return;
        }
        let mut files = self.key_files();
        match row.to.as_deref() {
            Some("alert.key_stored") => {
                // a key saved to the SD card is a file of the card, not of the flash
                // (src/keystore/sdcard.py:61-91)
                let name = self.str_var("seed name");
                if saved_to_the_flash && !name.is_empty() && !files.contains(&name) {
                    files.push(name);
                }
            }
            Some("alert.key_deleted") => match chosen.and_then(J::as_str) {
                Some(file) => files.retain(|name| Self::key_file(name) != file),
                None => return,
            },
            _ => return,
        }
        files.sort();
        self.set("key files", Var::List(files));
    }

    /// What the wallet must do before a row is applied, or the row is refused: the model
    /// never says a key is loaded, or a wallet added, that the wallet does not have.
    /// `chosen` is the value the list gave for the file clicked. A key at rest on the flash
    /// is the keystore's to open: on the row of the list that chooses the file, from the
    /// init menu or from the menu of the storage, the words go from the keystore to the
    /// wallet before the alert that says the key is loaded (`load_mnemonic`,
    /// src/keystore/flash.py:254-268), and the OK of the alert loads nothing again. The PIN
    /// loads no key: the legacy takes the file out of the keystore where the user chooses
    /// it, alone (src/specter.py:280-285). A file the keystore cannot open refuses the row,
    /// and the wallet keeps the key it had. Where the keystore keeps nothing the wallet is
    /// asked for the file of the SD card, as the Python model reads it.
    pub(crate) fn wallet_before(
        &mut self,
        t: &Transition,
        chosen: Option<&J>,
    ) -> Result<(), String> {
        if t.from == "storage.select_file"
            && matches!(
                t.to.as_deref(),
                Some("alert.key_loaded" | "alert.key_loaded_storage")
            )
            && !self.keystore.keeps_nothing()
        {
            let name = chosen
                .and_then(J::as_str)
                .and_then(Self::name_of_key_file)
                .ok_or(String::from("the file chosen is not one of the keystore"))?;
            let words = self
                .keystore
                .load_words(name)
                .map_err(|refused| format!("the keystore refused the load: {refused}"))?;
            self.crypto.load_mnemonic(&words)?;
            self.kept_key_came();
            return Ok(());
        }
        // the screen of a new key shows what the wallet makes for it: when the screen
        // opens, and again when the user asks for another count of words. Its Done makes
        // the words shown the key. A return to the screen (a popup over it closed) makes
        // no new key: the words the user may have written down stay.
        if t.to.as_deref() == Some("mnemonic.new") {
            self.make_phrase(self.int_var("words").max(0) as usize)?;
        }
        // the export of the key asks the wallet for its words each time it is drawn. The
        // way to it begins here (a PIN is entered on the way), so a wallet that cannot
        // give them refuses the way where it can still be turned down
        if t.from == "prompt.mnemonic_warning" && t.push.as_deref() == Some("mnemonic.export") {
            self.crypto.phrase()?;
        }
        if t.from == "mnemonic.new" {
            for op in &t.set {
                if op["key"].as_str() == Some("words") {
                    self.make_phrase(op["value"].as_i64().unwrap_or(12).max(0) as usize)?;
                }
            }
        }
        // the backup of the legacy makes the words of the request the key of the device
        // when the user confirms them. The wallets are the default one again, as after an
        // import of the legacy (`set_mnemonic` calls `init_apps`); its backup app calls the
        // keystore alone and leaves the wallets of the key before in place
        // (src/apps/backup.py): a wallet of another key is not kept here
        if t.from == "prompt.backup" && t.arg.as_deref() == Some("Confirm") {
            self.crypto.load_mnemonic(&self.str_var("payload"))?;
            self.set("mnemonic_loaded", Var::Bool(true));
            self.set("wallets", Var::List(vec![String::from("Default")]));
            self.kept_key_came();
        }
        // the passphrase of the settings derives the key again from the words that are
        // loaded, as the legacy does (`set_mnemonic(password=pwd)` and `init_apps`,
        // src/specter.py:419-424): what the screen holds is what was typed on it since it
        // was entered, so nothing typed is the key of the words alone again. The wallets are
        // those of the fingerprint that comes of it, the default one where the key is
        // another one (src/apps/wallets/manager.py:83-99, `create_default_wallet` :753-766)
        if t.from == "input.passphrase" && t.arg.as_deref() == Some("\u{F00C} Done") {
            let typed = if self.typed_on.contains(t.from.as_str()) {
                self.str_var("passphrase")
            } else {
                String::new()
            };
            let another = self.crypto.set_passphrase(&typed)?;
            if another {
                self.set("wallets", Var::List(vec![String::from("Default")]));
                self.kept_key_came();
            }
        }
        // the user locks the device: the wallet keeps the key and refuses everything for
        // it until the PIN is entered again
        if t.from == "menu.main" && t.arg.as_deref() == Some("Lock device") {
            self.crypto.lock();
            self.keystore.lock();
            self.host_closed = true;
        }
        // the way to the export asks for the PIN with the key locked, as the keystore of
        // the legacy locks itself before it asks (`show_mnemonic`, src/keystore/ram.py):
        // nothing is answered for the key until the PIN is right, and the right PIN ends
        // the lock as below
        if t.from == "prompt.mnemonic_warning" && t.to.as_deref() == Some("pin.enter") {
            self.crypto.lock();
            self.keystore.lock();
            self.host_closed = true;
        }
        // the way to another smartcard asks for the PIN of the card that is in place with the
        // keystore locked: `lock`, `unlock`, `lock` again (src/keystore/memorycard.py:415-417),
        // so nothing is answered for the key until the PIN is right
        if t.from == "prompt.card_switch" && t.to.as_deref() == Some("pin.enter") {
            self.crypto.lock();
            self.keystore.lock();
            self.host_closed = true;
        }
        // the PIN was right: the key of a device the user locked is back (on a device that
        // was not locked the call changes nothing), and the device is open to its host
        // again, as the main menu of the legacy enables it after `lock` and `unlock`
        // (src/specter.py:367-370, :334-338)
        if t.from == "pin.enter"
            && t.do_.as_deref() == Some("pin")
            && t.arg.as_deref() == Some("correct")
        {
            self.crypto.unlock();
            self.host_closed = false;
        }
        // the PIN is set: the keystore is unlocked from here (`setup_pin`, `_set_pin`,
        // src/keystore/ram.py:289-294) and the init menu that follows enables the hosts.
        // The other row of the screen leads to the alert of a PIN that does not match
        if t.from == "pin.setup.confirm" && t.to.as_deref() != Some("alert.pin_mismatch") {
            self.host_closed = false;
        }
        for op in &t.set {
            if op["op"].as_str() != Some("set") || op["key"].as_str() != Some("mnemonic_loaded") {
                continue;
            }
            if op["value"].as_bool() != Some(true) {
                // a wipe: the phrase the model showed goes with the key
                self.crypto.unload();
                self.kept_key_left();
                self.forget_secrets();
                continue;
            }
            // where the key comes from is the screen the row is on
            match t.from.as_str() {
                "storage.select_file" | "alert.key_loaded_storage" => {
                    if self.keystore.keeps_nothing() {
                        self.crypto.load_kept("storage")?;
                    }
                }
                // the words the card gave when its alert was reached, where it gave any;
                // a card that reads nothing leaves what the wallet kept for the device
                "alert.card_key_loaded" => match self.card_key.take() {
                    Some(words) => self.crypto.load_mnemonic(&words)?,
                    None => self.crypto.load_kept("card")?,
                },
                // the words the new-key screen showed, the ones typed on the recover
                // screen, or the ones the host sent to the import screen: which of them,
                // the screen the row is on says. The words of an import are forgotten
                // with the request, which its Confirm always ends
                _ => {
                    let words = match t.from.as_str() {
                        "mnemonic.new" => self.words_shown("mnemonic.new").join(" "),
                        "mnemonic.imported" => self.str_var("import words"),
                        _ => self.str_var("recover_text"),
                    };
                    self.crypto.load_mnemonic(&words)?;
                }
            }
            self.kept_key_came();
        }
        if t.from == "wallet.confirm" && t.arg.as_deref() == Some("Confirm") {
            if let Some(name) = t
                .set
                .iter()
                .find(|op| op["op"] == "wallet_append")
                .map(|op| self.str_var(op["key"].as_str().unwrap_or_default()))
            {
                let (_, descriptor) = if self.in_host_request {
                    self.host_wallet()
                } else {
                    (
                        String::new(),
                        self.device_wallet_descriptor.take().unwrap_or_default(),
                    )
                };
                self.crypto.add_wallet(&name, &descriptor)?;
                // and the card keeps it, for the next start of the device (`kept`)
                self.kept_wallet_stored(&name, &descriptor);
            }
        } else if t.from == "wallet.confirm" {
            self.device_wallet_descriptor = None;
        }
        Ok(())
    }
}
