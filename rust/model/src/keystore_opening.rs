//! What the model asks of the keystore at rest: how it is read as at a boot, who says
//! whether a PIN entry is the right one, what a row asks of it before anything of the row
//! is set (a wipe, a PIN set or changed, a key saved under a name, a file removed), what the
//! factory reset of the console asks of it (`Model::wipe_keystore`), and the screens where
//! the device waits for the PIN that opens it to its host.

use super::*;

impl Model {
    /// Reads the keystore at rest as at a boot, before a row is taken: what it keeps is what
    /// the variables say from here, and the rows of the boot choose the screen from them (the
    /// PIN is asked, the spent attempts are warned of, or a PIN is chosen). A keystore that
    /// keeps nothing is asked nothing: its variables stand as they were given. A keystore
    /// that cannot be read is a device that waits for its PIN, closed to its host: never a
    /// start without the PIN (docs/research/2026-12-13-keystore-at-rest.md, section 3.1, T3).
    pub(crate) fn keystore_opens(&mut self) {
        if self.keystore.keeps_nothing() {
            return;
        }
        let (pin_set, left, max, files) = match self.keystore.open() {
            Ok(Opened::Locked { left, max, files }) => {
                (true, i64::from(left), i64::from(max), files)
            }
            // a corrupt keystore wiped itself and the device starts as new: the alert of the
            // legacy for it is not shown (a finding on #338, the row S4)
            Ok(Opened::Fresh) | Ok(Opened::Corrupt) => (false, 0, 0, Vec::new()),
            Err(_) => {
                self.set("pin_set", Var::Bool(true));
                return;
            }
        };
        let max = if pin_set {
            max
        } else {
            self.int_var("attempts_max").max(1)
        };
        let left = if pin_set { left } else { max };
        self.set("pin_set", Var::Bool(pin_set));
        self.set("attempts_max", Var::Int(max));
        self.set("attempts_left", Var::Int(left));
        // a key saved to the flash is a file of the keystore (`is_key_saved`,
        // src/keystore/flash.py:246-250)
        self.set("key_saved", Var::Bool(!files.is_empty()));
        self.set("key files", Var::List(files));
    }

    /// `!wipe` on the console: the factory reset of the legacy board (`platform.wipe`,
    /// src/platform.py:360-387: the files deleted, the internal flash written over, and the
    /// board restarted). The keystore at rest is asked to take everything off its medium and
    /// to erase it ([`KeyStore::erase_media`]) before the session is let go of and the chip
    /// resets. A keystore that keeps nothing ([`KeyStore::keeps_nothing`]) is asked nothing,
    /// as everywhere: there is nothing to erase, and the start over leaves the device as
    /// fresh. Why the keystore could not, where it could not; the device starts over either
    /// way, as the legacy's does.
    pub fn wipe_keystore(&mut self) -> Result<(), KeystoreError> {
        if self.keystore.keeps_nothing() {
            return Ok(());
        }
        self.keystore.erase_media()
    }

    /// Who says whether a PIN entry is the right one: the variables, where the keystore keeps
    /// nothing or the screen asks for a PIN no row judges; the keystore, where the screen has
    /// a row `correct` and a row `wrong`; or nobody, where the keystore was asked and did not
    /// answer: no row is taken then (`Model::find_transition`).
    ///
    /// Asks the keystore for a PIN entry, once for the action: it spends an attempt before it
    /// looks at the PIN, as the legacy does (`_unlock`, src/keystore/flash.py:115-125). The
    /// count is what the keystore says: for a wrong PIN the rows read the count before the
    /// entry and take one off themselves, so one more than it has left is written; for the
    /// last attempt, or a keystore that found itself corrupt and wiped itself, none is left,
    /// and the row of the critical alert is the one the rows take. The PIN goes in by
    /// reference and is not kept.
    pub(crate) fn keystore_verdict(&mut self, pin: &str) -> PinVerdict {
        match self.keystore.verify(pin) {
            Ok(Attempt::Verified) => PinVerdict::Right,
            Ok(Attempt::Wrong { left, max }) => {
                self.set("attempts_max", Var::Int(i64::from(max)));
                self.set("attempts_left", Var::Int(i64::from(left) + 1));
                PinVerdict::Wrong
            }
            Ok(Attempt::Exhausted) | Ok(Attempt::Corrupt) => {
                self.set("attempts_left", Var::Int(0));
                PinVerdict::Wrong
            }
            // nothing is counted by the model, and nothing of the PIN is kept
            Err(_) => PinVerdict::Refused,
        }
    }

    /// What a row asks of the keystore at rest, asked before anything of the row is set: the
    /// rows that start the device over take the folder of the keystore off first (a wipe after
    /// the last attempt, src/specter.py:133-136; the wipe of the user, :599-606); the screen
    /// that confirms a PIN sets it in the keystore, or changes it where the old one was asked
    /// (`setup_pin`, src/keystore/ram.py:289-294; `change_pin`, :351-365); the screen that
    /// asked for the old PIN keeps it until then. A key is saved to the flash here, under the
    /// name typed and with the words of the wallet, before the alert that says so: on the
    /// Done of the name, or on the Confirm that answers the question about a file that is
    /// there already, and nowhere where the user chose the SD card (`save_mnemonic`,
    /// src/keystore/flash.py:216-243). A file chosen on the list is removed here before the
    /// alert that says so, `chosen` being the file the list gave, and only a file of the
    /// keystore (`delete_mnemonic`, :294-306). The legacy takes no empty name
    /// (`min_length=1`, :315), and a keystore without a PIN has no `enc_secret` to seal
    /// with (`is_ready`, :100-107): both refuse. A keystore that keeps nothing is asked
    /// nothing: the variables stand for what it would keep. A keystore that refuses refuses
    /// the row: nothing is set and the screen does not change, so no success screen stands for
    /// what was not kept (section 2.4 of the design).
    pub(crate) fn keystore_step(
        &mut self,
        t: &Transition,
        action: &Action,
        from: &str,
        chosen: Option<&J>,
    ) -> Result<(), String> {
        if self.keystore.keeps_nothing() {
            return Ok(());
        }
        if t.to.as_deref() == Some("boot") && matches!(from, "alert.critical_wipe" | "prompt.wipe")
        {
            return self
                .keystore
                .wipe()
                .map_err(|refused| format!("the keystore refused the wipe: {refused}"));
        }
        if t.to.as_deref() == Some("alert.key_stored") && self.str_var("media") != "sd" {
            let name = self.str_var("seed name");
            let words = Zeroizing::new(self.crypto.phrase()?);
            return self
                .keystore
                .save_words(&name, &words)
                .map_err(|refused| format!("the keystore refused the save: {refused}"));
        }
        if t.to.as_deref() == Some("alert.key_deleted") {
            let Some(name) = chosen.and_then(J::as_str).and_then(Self::name_of_key_file) else {
                return Err(String::from("the file chosen is not one of the keystore"));
            };
            return self
                .keystore
                .remove(name)
                .map_err(|refused| format!("the keystore refused the delete: {refused}"));
        }
        if from == "settings.device" && t.to.as_deref() == Some("pin.change.old") {
            self.old_pin = None;
        }
        let Action::Pin(pin) = action else {
            return Ok(());
        };
        if from == "pin.change.old" && t.arg.as_deref() == Some("correct") {
            self.old_pin = Some(Zeroizing::new(pin.clone()));
        }
        if from == "pin.setup.confirm" && t.to.as_deref() != Some("alert.pin_mismatch") {
            let refused = |e: KeystoreError| format!("the keystore refused the PIN: {e}");
            if self.str_var("pin_flow") == "change" {
                let Some(old) = self.old_pin.take() else {
                    return Err("the old PIN of this change was not asked for".into());
                };
                self.keystore.change_pin(&old, pin).map_err(refused)?;
            } else {
                self.keystore.set_pin(pin).map_err(refused)?;
            }
        }
        Ok(())
    }

    /// Whether a screen is one where the device waits for the PIN that opens it to its
    /// host: its start, and the screens the PIN flow of the boot and of the lock is made
    /// of, the ones a wrong PIN leads to included. Not the screen that changes the PIN of
    /// a device already open (`change_pin`, src/keystore/ram.py:351-365, which locks
    /// nothing).
    pub(crate) fn waits_for_pin(state: &str) -> bool {
        matches!(
            state,
            "boot"
                | "pin.setup.choose"
                | "pin.setup.confirm"
                | "alert.pin_mismatch"
                | "pin.enter"
                | "alert.pin_error"
                | "alert.pin_attempts_warning"
                | "alert.critical_wipe"
        )
    }
}
