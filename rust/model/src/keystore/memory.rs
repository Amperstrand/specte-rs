//! The stand-in keystore of the tests: [`MemoryKeyStore`], the logic of [`FlashKeyStore`] over
//! a card in RAM, saying what it is in the stand-in journal.

use super::*;
use crate::{MemoryCard, RandomBytes};

/// Stand-in keystore running the full [`FlashKeyStore`] logic over files in RAM.
///
/// Says what it is in the stand-in journal (`std` only) without ever recording any secret.
pub struct MemoryKeyStore<R: RandomBytes> {
    inner: FlashKeyStore<MemoryCard, R>,
    #[cfg(feature = "std")]
    said: core::cell::Cell<bool>,
    #[cfg(feature = "std")]
    journal: core::cell::RefCell<Vec<Fallback>>,
}

impl<R: RandomBytes> fmt::Debug for MemoryKeyStore<R> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("MemoryKeyStore")
            .field("inner", &self.inner)
            .finish()
    }
}

impl<R: RandomBytes> MemoryKeyStore<R> {
    pub fn new(random: R) -> Self {
        Self {
            inner: FlashKeyStore::new(MemoryCard::new(), random),
            #[cfg(feature = "std")]
            said: core::cell::Cell::new(false),
            #[cfg(feature = "std")]
            journal: core::cell::RefCell::new(Vec::new()),
        }
    }

    #[cfg(feature = "std")]
    fn announce(&self) {
        if !self.said.replace(true) {
            self.journal.borrow_mut().push(noted(
                FallbackKind::Placeholder,
                "keystore",
                "memory keystore",
            ));
        }
    }

    #[cfg(not(feature = "std"))]
    fn announce(&self) {}

    #[cfg(feature = "std")]
    fn note_write(&self, label: &str) {
        self.journal
            .borrow_mut()
            .push(noted(FallbackKind::Placeholder, "keystore.write", label));
    }

    #[cfg(not(feature = "std"))]
    fn note_write(&self, _label: &str) {}
}

impl<R: RandomBytes> KeyStore for MemoryKeyStore<R> {
    fn open(&mut self) -> Result<Opened, KeystoreError> {
        self.announce();
        self.inner.open()
    }

    fn verify(&mut self, pin: &str) -> Result<Attempt, KeystoreError> {
        self.announce();
        self.inner.verify(pin)
    }

    fn set_pin(&mut self, new: &str) -> Result<(), KeystoreError> {
        self.announce();
        let res = self.inner.set_pin(new);
        if res.is_ok() {
            self.note_write("pin");
        }
        res
    }

    fn change_pin(&mut self, old: &str, new: &str) -> Result<(), KeystoreError> {
        self.announce();
        let res = self.inner.change_pin(old, new);
        if res.is_ok() {
            self.note_write("pin");
        }
        res
    }

    fn load_words(&mut self, name: &str) -> Result<Zeroizing<String>, KeystoreError> {
        self.announce();
        self.inner.load_words(name)
    }

    fn save_words(&mut self, name: &str, words: &str) -> Result<(), KeystoreError> {
        self.announce();
        let res = self.inner.save_words(name, words);
        if res.is_ok() {
            self.note_write("key");
        }
        res
    }

    fn files(&mut self) -> Result<Vec<String>, KeystoreError> {
        self.announce();
        self.inner.files()
    }

    fn remove(&mut self, name: &str) -> Result<(), KeystoreError> {
        self.announce();
        self.inner.remove(name)
    }

    fn wipe(&mut self) -> Result<(), KeystoreError> {
        self.announce();
        self.inner.wipe()
    }

    fn auth_word(&self, pin_part: &str) -> Option<&'static str> {
        self.inner.auth_word(pin_part)
    }

    fn lock(&mut self) {
        self.inner.lock();
    }

    #[cfg(feature = "std")]
    fn fallbacks(&self) -> Vec<Fallback> {
        self.journal.borrow().clone()
    }
}
