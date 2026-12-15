//! The device without a keystore: [`AbsentKeyStore`], which keeps nothing from one start to
//! the next.

use super::*;

/// The device of today without a persistent keystore: answers `Fresh` and keeps nothing.
///
/// Journals once on `open()` and at every `set_pin` / `change_pin` so a success screen never
/// silently stands for nothing written (`rust/model/src/storage.rs:161-167`), while never
/// retaining or logging any byte of the PIN.
#[derive(Clone, Debug, Default)]
pub struct AbsentKeyStore {
    #[cfg(feature = "std")]
    said: core::cell::Cell<bool>,
    #[cfg(feature = "std")]
    journal: core::cell::RefCell<Vec<Fallback>>,
}

impl AbsentKeyStore {
    pub fn new() -> Self {
        Self::default()
    }

    #[cfg(feature = "std")]
    fn announce(&self) {
        if !self.said.replace(true) {
            self.journal.borrow_mut().push(noted(
                FallbackKind::Placeholder,
                "keystore",
                "no keystore",
            ));
        }
    }

    #[cfg(not(feature = "std"))]
    fn announce(&self) {}
}

impl KeyStore for AbsentKeyStore {
    fn open(&mut self) -> Result<Opened, KeystoreError> {
        self.announce();
        Ok(Opened::Fresh)
    }

    fn verify(&mut self, _pin: &str) -> Result<Attempt, KeystoreError> {
        self.announce();
        Err(KeystoreError::Absent)
    }

    fn set_pin(&mut self, _new: &str) -> Result<(), KeystoreError> {
        self.announce();
        #[cfg(feature = "std")]
        self.journal.borrow_mut().push(noted(
            FallbackKind::Placeholder,
            "keystore.set_pin",
            "nothing kept",
        ));
        Ok(())
    }

    fn change_pin(&mut self, _old: &str, _new: &str) -> Result<(), KeystoreError> {
        self.announce();
        #[cfg(feature = "std")]
        self.journal.borrow_mut().push(noted(
            FallbackKind::Placeholder,
            "keystore.change_pin",
            "nothing kept",
        ));
        Ok(())
    }

    fn load_words(&mut self, _name: &str) -> Result<Zeroizing<String>, KeystoreError> {
        self.announce();
        Err(KeystoreError::Absent)
    }

    fn save_words(&mut self, _name: &str, _words: &str) -> Result<(), KeystoreError> {
        self.announce();
        Err(KeystoreError::Absent)
    }

    fn files(&mut self) -> Result<Vec<String>, KeystoreError> {
        self.announce();
        Ok(Vec::new())
    }

    fn remove(&mut self, _name: &str) -> Result<(), KeystoreError> {
        self.announce();
        Err(KeystoreError::Absent)
    }

    fn wipe(&mut self) -> Result<(), KeystoreError> {
        self.announce();
        Ok(())
    }

    fn keeps_nothing(&self) -> bool {
        true
    }

    #[cfg(feature = "std")]
    fn fallbacks(&self) -> Vec<Fallback> {
        self.journal.borrow().clone()
    }
}
