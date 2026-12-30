//! The keystore over a [`Storage`]: [`FlashKeyStore`], the four files of the legacy read and
//! written as the legacy does. The trait, the types it answers and the format of the files are
//! those of the parent module.

use super::*;
use crate::RandomBytes;

/// Product keystore over any [`Storage`] (internal flash FAT12 on host and STM32 firmware).
///
/// `no_std` + `alloc` only; never reaches for randomness itself (`R: RandomBytes`).
pub struct FlashKeyStore<S: Storage, R: RandomBytes> {
    storage: S,
    random: R,
    opened: bool,
    locked: bool,
    secret: Option<Zeroizing<[u8; SECRET_LEN]>>,
    pin: Option<[u8; 32]>,
    attempts_max: u8,
    attempts_left: u8,
    enc_secret: Option<Zeroizing<[u8; SECRET_LEN]>>,
}

impl<S: Storage, R: RandomBytes> fmt::Debug for FlashKeyStore<S, R> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("FlashKeyStore")
            .field("opened", &self.opened)
            .field("locked", &self.locked)
            .field("pin_set", &self.pin.is_some())
            .field("attempts_left", &self.attempts_left)
            .field("attempts_max", &self.attempts_max)
            .field("secret", &self.secret.as_ref().map(|_| "[redacted]"))
            .field(
                "enc_secret",
                &self.enc_secret.as_ref().map(|_| "[redacted]"),
            )
            .finish()
    }
}

impl<S: Storage, R: RandomBytes> FlashKeyStore<S, R> {
    pub fn new(storage: S, random: R) -> Self {
        Self {
            storage,
            random,
            opened: false,
            locked: true,
            secret: None,
            pin: None,
            attempts_max: DEFAULT_ATTEMPTS_MAX,
            attempts_left: DEFAULT_ATTEMPTS_MAX,
            enc_secret: None,
        }
    }

    pub fn storage(&self) -> &S {
        &self.storage
    }

    pub fn storage_mut(&mut self) -> &mut S {
        &mut self.storage
    }

    pub fn into_storage(self) -> S {
        self.storage
    }

    fn clear_memory(&mut self) {
        self.opened = false;
        self.locked = true;
        self.secret = None;
        if let Some(mut p) = self.pin.take() {
            p.zeroize();
        }
        self.attempts_max = DEFAULT_ATTEMPTS_MAX;
        self.attempts_left = DEFAULT_ATTEMPTS_MAX;
        self.enc_secret = None;
    }

    fn draw_bytes<const N: usize>(&mut self) -> Result<Zeroizing<[u8; N]>, KeystoreError> {
        let mut buf = Zeroizing::new([0u8; N]);
        if !self.random.fill(buf.as_mut()) {
            return Err(KeystoreError::Entropy);
        }
        Ok(buf)
    }

    fn save_aead(
        &mut self,
        path: &str,
        key: &[u8; 32],
        plaintext: &[u8],
    ) -> Result<(), KeystoreError> {
        let iv = self.draw_bytes::<IV_SIZE>()?;
        let sealed = seal::aead_encrypt(key, b"", plaintext, &iv);
        self.storage
            .write(path, &sealed)
            .map_err(KeystoreError::Storage)
    }

    fn save_state(&mut self) -> Result<(), KeystoreError> {
        let secret = Zeroizing::new(*self.secret.as_deref().ok_or(KeystoreError::NotOpened)?);
        let expected = PinState {
            pin: self.pin,
            attempts_max: self.attempts_max,
            attempts_left: self.attempts_left,
        };
        let json = format_pin_json(&expected);
        let pin_path = format!("{KEYSTORE_DIR}/pin");
        self.save_aead(&pin_path, &secret, json.as_bytes())?;
        // Verify read-back (`src/keystore/flash.py:171-172`).
        let readback = self
            .storage
            .read(&pin_path)
            .map_err(KeystoreError::Storage)?;
        let loaded = parse_pin_file(&readback, &secret).map_err(|()| KeystoreError::Corrupt)?;
        if loaded != expected {
            return Err(KeystoreError::Corrupt);
        }
        Ok(())
    }

    fn create_empty_pin_file(&mut self) -> Result<(), KeystoreError> {
        self.pin = None;
        self.attempts_max = DEFAULT_ATTEMPTS_MAX;
        self.attempts_left = DEFAULT_ATTEMPTS_MAX;
        self.save_state()
    }

    fn create_fresh_keystore(&mut self) -> Result<Opened, KeystoreError> {
        let secret = self.draw_bytes::<SECRET_LEN>()?;
        self.storage
            .write(&format!("{KEYSTORE_DIR}/secret"), secret.as_ref())
            .map_err(KeystoreError::Storage)?;
        self.secret = Some(secret);
        self.create_empty_pin_file()?;
        self.opened = true;
        self.locked = false;
        self.enc_secret = None;
        Ok(Opened::Fresh)
    }

    /// What a wipe leaves on the medium: the storage erased, and an empty volume made in its
    /// place ([`Erased::Volume`]): `Ok(true)`, and nothing of the keystore, nor of anything
    /// beside it in the filesystem, stays in the flash (#338, slice S6-a). **The erase is
    /// asked first, and no file is taken off one by one before it** (the review of #560, N2).
    /// Taken off first, the files left their bytes in the clusters of a volume that no
    /// longer knew them, for as long as the erase had not come; a loss of power in that
    /// time started a device without a PIN on a volume that still held them. Asked first,
    /// the erase leaves a loss of power two things only: the keystore whole as it was
    /// (nothing had begun), or a flash that is blank or is not a volume, which the next
    /// start erases and makes anew ([`Self::fail_corrupt_and_wipe`]). Never a volume with
    /// the bytes of the keystore on it and no PIN asked for them.
    ///
    /// A storage that cannot be erased refuses ([`StorageError::CannotErase`]) and changes
    /// nothing: there, and there only, the folder and everything beside it are taken off as
    /// before, the bytes staying in the medium: `Ok(false)`. The refusal is a variant of the
    /// error and is not known by its words: an erase that was attempted and failed is the
    /// error of the storage, whatever its text, and nothing else is done.
    fn wipe_media(&mut self) -> Result<bool, KeystoreError> {
        match self.storage.erase_media(Erased::Volume) {
            Ok(()) => return Ok(true),
            Err(StorageError::CannotErase) => {}
            Err(failed) => return Err(KeystoreError::Storage(failed)),
        }
        match remove_tree(&mut self.storage, "") {
            Ok(()) | Err(StorageError::NotFound) => Ok(false),
            Err(err) => Err(KeystoreError::Storage(err)),
        }
    }

    /// The keystore does not hold together: it is wiped, and where the medium could be erased
    /// a keystore without a PIN is made on the empty volume, so that the device starts as new
    /// and a PIN can be chosen in the same run. It is what the boot of the legacy does where
    /// its flash holds no filesystem: it makes one without a word (`FR_NO_FILESYSTEM`,
    /// `init_flash_fs_part`, ports/stm32/main.c:271-278). Where the medium cannot be
    /// erased, or the erase failed, the keystore stays wiped and closed. It is asked for a
    /// storage that answered [`StorageError::Corrupt`], which is the device answering with
    /// bytes that are no volume; one that did not answer answers [`StorageError::Failed`]
    /// and is left alone, as the legacy formats nothing it could not read
    /// (`ports/stm32/main.c:280-286`; the review of #560, N3).
    fn fail_corrupt_and_wipe(&mut self) -> Opened {
        if matches!(self.wipe_media(), Ok(true)) && self.create_fresh_keystore().is_err() {
            self.clear_memory();
        }
        Opened::Corrupt
    }

    fn list_key_names(&mut self) -> Result<Vec<String>, KeystoreError> {
        let entries = match self.storage.list_dir(KEYSTORE_DIR) {
            Ok(entries) => entries,
            Err(StorageError::NotFound) => return Ok(Vec::new()),
            Err(err) => return Err(KeystoreError::Storage(err)),
        };
        let mut names = Vec::new();
        for entry in entries {
            if entry.directory {
                continue;
            }
            if let Some(display) = key_display_name(&entry.name) {
                names.push(display);
            }
        }
        names.sort();
        Ok(names)
    }

    /// Takes off the temporary files (`<name>.tmp`) that a write or a wipe which lost power
    /// left in the folder. They are never read; best effort, since a fresh keystore follows.
    fn remove_tmp_entries(&mut self) {
        let Ok(entries) = self.storage.list_dir(KEYSTORE_DIR) else {
            return;
        };
        for entry in entries {
            if !entry.directory && is_tmp_entry(&entry.name) {
                let _ = self
                    .storage
                    .remove(&format!("{KEYSTORE_DIR}/{}", entry.name));
            }
        }
    }

    /// `src/keystore/flash.py:174-188`, in its order, so the draws and the files are the
    /// legacy's. Called where no PIN is set, or after `change_pin` asked the old one.
    fn set_pin_unlocked(&mut self, new: &str) -> Result<(), KeystoreError> {
        let secret = Zeroizing::new(*self.secret.as_deref().ok_or(KeystoreError::NotOpened)?);

        // Follow `src/keystore/flash.py:174-188` in exact order so RNG draws and files match.
        let verifier = compute_pin_verifier(&secret, new);
        let pin_secret = derive_pin_secret(&secret, new);
        self.pin = Some(verifier);
        self.save_state()?;

        if self.enc_secret.is_none() {
            self.enc_secret = Some(self.draw_bytes::<SECRET_LEN>()?);
        }
        let enc_secret =
            Zeroizing::new(*self.enc_secret.as_deref().expect("enc_secret initialized"));
        self.save_aead(
            &format!("{KEYSTORE_DIR}/enc_secret"),
            &pin_secret,
            enc_secret.as_ref(),
        )?;

        match self.verify(new)? {
            Attempt::Verified => Ok(()),
            Attempt::Wrong { left, max } => Err(KeystoreError::WrongPin { left, max }),
            Attempt::Exhausted => Err(KeystoreError::Exhausted),
            Attempt::Corrupt => Err(KeystoreError::Corrupt),
        }
    }

    fn load_enc_secret(&mut self, pin_secret: &[u8; 32]) -> Result<bool, KeystoreError> {
        let path = format!("{KEYSTORE_DIR}/enc_secret");
        let exists = self.storage.exists(&path).map_err(KeystoreError::Storage)?;
        if exists {
            let raw = self.storage.read(&path).map_err(KeystoreError::Storage)?;
            let Ok((adata, plain)) = seal::aead_decrypt(&raw, pin_secret) else {
                return Ok(false);
            };
            if !adata.is_empty() || plain.len() != SECRET_LEN {
                return Ok(false);
            }
            let mut key = Zeroizing::new([0u8; SECRET_LEN]);
            key.copy_from_slice(&plain);
            self.enc_secret = Some(key);
            Ok(true)
        } else {
            let key = self.draw_bytes::<SECRET_LEN>()?;
            self.save_aead(&path, pin_secret, key.as_ref())?;
            self.enc_secret = Some(key);
            Ok(true)
        }
    }
}

impl<S: Storage, R: RandomBytes> KeyStore for FlashKeyStore<S, R> {
    fn open(&mut self) -> Result<Opened, KeystoreError> {
        self.clear_memory();
        let entries = match self.storage.list_dir(KEYSTORE_DIR) {
            Ok(entries) => entries,
            Err(StorageError::NotFound) => return self.create_fresh_keystore(),
            Err(StorageError::Corrupt) => return Ok(self.fail_corrupt_and_wipe()),
            Err(err) => return Err(KeystoreError::Storage(err)),
        };

        let mut has_secret = false;
        let mut has_pin = false;
        let mut enc_secret_size: Option<usize> = None;
        let mut key_files: Vec<(String, usize)> = Vec::new();

        for entry in entries {
            if entry.directory || is_tmp_entry(&entry.name) {
                continue;
            }
            if entry.name.eq_ignore_ascii_case("secret") {
                has_secret = true;
            } else if entry.name.eq_ignore_ascii_case("pin") {
                has_pin = true;
            } else if entry.name.eq_ignore_ascii_case("enc_secret") {
                enc_secret_size = Some(entry.size as usize);
            } else if let Some(display) = key_display_name(&entry.name) {
                key_files.push((display, entry.size as usize));
            }
        }

        if !has_secret && !has_pin && enc_secret_size.is_none() && key_files.is_empty() {
            self.remove_tmp_entries();
            return self.create_fresh_keystore();
        }
        if !has_secret {
            return Ok(self.fail_corrupt_and_wipe());
        }

        let secret_bytes = match self.storage.read(&format!("{KEYSTORE_DIR}/secret")) {
            Ok(bytes) => Zeroizing::new(bytes),
            Err(StorageError::Corrupt) | Err(StorageError::NotFound) => {
                return Ok(self.fail_corrupt_and_wipe());
            }
            Err(err) => return Err(KeystoreError::Storage(err)),
        };
        if secret_bytes.len() != SECRET_LEN {
            return Ok(self.fail_corrupt_and_wipe());
        }
        let mut secret = Zeroizing::new([0u8; SECRET_LEN]);
        secret.copy_from_slice(&secret_bytes);

        if !has_pin {
            // Q6 & T4: a missing `pin` beside `enc_secret` or any key file is Corrupt, never Fresh.
            if enc_secret_size.is_some() || !key_files.is_empty() {
                return Ok(self.fail_corrupt_and_wipe());
            }
            self.secret = Some(secret);
            self.remove_tmp_entries();
            self.create_empty_pin_file()?;
            self.opened = true;
            self.locked = false;
            self.enc_secret = None;
            return Ok(Opened::Fresh);
        }

        let pin_raw = match self.storage.read(&format!("{KEYSTORE_DIR}/pin")) {
            Ok(bytes) => bytes,
            Err(StorageError::Corrupt) | Err(StorageError::NotFound) => {
                return Ok(self.fail_corrupt_and_wipe());
            }
            Err(err) => return Err(KeystoreError::Storage(err)),
        };
        let Ok(state) = parse_pin_file(&pin_raw, &secret) else {
            return Ok(self.fail_corrupt_and_wipe());
        };
        if state.pin.is_some() && state.attempts_left == 0 {
            return Ok(self.fail_corrupt_and_wipe());
        }

        // Structural truncation checks (Test F): reject truncated `enc_secret` or `reckless.*`
        // at boot without rejecting same-length tampered files (Test G).
        if let Some(size) = enc_secret_size {
            if size != ENC_SECRET_FILE_LEN {
                return Ok(self.fail_corrupt_and_wipe());
            }
        }
        for (_, size) in &key_files {
            if !is_valid_key_file_size(*size) {
                return Ok(self.fail_corrupt_and_wipe());
            }
        }

        self.secret = Some(secret);
        self.pin = state.pin;
        self.attempts_max = state.attempts_max;
        self.attempts_left = state.attempts_left;
        self.enc_secret = None;
        self.opened = true;

        match self.pin {
            None => {
                self.locked = false;
                Ok(Opened::Fresh)
            }
            Some(_) => {
                self.locked = true;
                let mut files: Vec<String> = key_files.into_iter().map(|(n, _)| n).collect();
                files.sort();
                Ok(Opened::Locked {
                    left: self.attempts_left,
                    max: self.attempts_max,
                    files,
                })
            }
        }
    }

    fn verify(&mut self, pin: &str) -> Result<Attempt, KeystoreError> {
        if !self.opened {
            return Err(KeystoreError::NotOpened);
        }
        let Some(stored_pin) = self.pin else {
            return Err(KeystoreError::PinNotSet);
        };
        let secret = Zeroizing::new(*self.secret.as_deref().ok_or(KeystoreError::NotOpened)?);

        // 1. Spend and persist one attempt BEFORE looking at the PIN (`flash.py:115-125`).
        self.attempts_left = self.attempts_left.saturating_sub(1);
        if self.save_state().is_err() {
            let _ = self.wipe();
            return Ok(Attempt::Corrupt);
        }
        // 2. If no attempts remain, wipe the keystore immediately (`flash.py:120-122`).
        if self.attempts_left == 0 {
            let _ = self.wipe();
            return Ok(Attempt::Exhausted);
        }

        // 3. Compare verifier in constant time (`seal::ct_eq`, section 1.8).
        let computed = compute_pin_verifier(&secret, pin);
        if !seal::ct_eq(&computed, &stored_pin) {
            return Ok(Attempt::Wrong {
                left: self.attempts_left,
                max: self.attempts_max,
            });
        }

        // 4. Right PIN: reset attempts, persist, derive `pin_secret`, and unwrap `enc_secret`.
        let prev_left = self.attempts_left;
        self.attempts_left = self.attempts_max;
        if let Err(err) = self.save_state() {
            self.attempts_left = prev_left;
            self.locked = true;
            return Err(err);
        }

        let pin_secret = derive_pin_secret(&secret, pin);
        let unwrapped = self.load_enc_secret(&pin_secret)?;
        if !unwrapped {
            // Q5: undecryptable `enc_secret` after verified PIN wipes the keystore cleanly.
            let _ = self.wipe();
            return Ok(Attempt::Corrupt);
        }

        self.locked = false;
        Ok(Attempt::Verified)
    }

    fn set_pin(&mut self, new: &str) -> Result<(), KeystoreError> {
        if !self.opened {
            return Err(KeystoreError::NotOpened);
        }
        match self.pin {
            Some(_) if self.locked => return Err(KeystoreError::Locked),
            // The setup of the PIN is the only way here (`ram.py:351-365` asks the old one
            // for a change): a PIN that is set is not replaced behind the user's back.
            Some(_) => return Err(KeystoreError::PinSet),
            None => {}
        }
        self.set_pin_unlocked(new)
    }

    fn change_pin(&mut self, old: &str, new: &str) -> Result<(), KeystoreError> {
        match self.verify(old)? {
            Attempt::Verified => self.set_pin_unlocked(new),
            Attempt::Wrong { left, max } => Err(KeystoreError::WrongPin { left, max }),
            Attempt::Exhausted => Err(KeystoreError::Exhausted),
            Attempt::Corrupt => Err(KeystoreError::Corrupt),
        }
    }

    fn load_words(&mut self, name: &str) -> Result<Zeroizing<String>, KeystoreError> {
        if !self.opened {
            return Err(KeystoreError::NotOpened);
        }
        if self.pin.is_none() {
            return Err(KeystoreError::PinNotSet);
        }
        if self.locked {
            return Err(KeystoreError::Locked);
        }
        let enc_secret = Zeroizing::new(*self.enc_secret.as_deref().ok_or(KeystoreError::Locked)?);
        validate_key_name(name)?;

        let path = key_file_path(name);
        let raw = match self.storage.read(&path) {
            Ok(raw) => raw,
            Err(StorageError::NotFound) if name == "Default" => {
                match self.storage.read(&format!("{KEYSTORE_DIR}/{KEY_PREFIX}")) {
                    Ok(raw) => raw,
                    Err(StorageError::NotFound) => return Err(KeystoreError::NotFound),
                    Err(err) => return Err(KeystoreError::Storage(err)),
                }
            }
            Err(StorageError::NotFound) => return Err(KeystoreError::NotFound),
            Err(err) => return Err(KeystoreError::Storage(err)),
        };
        let (adata, mut plain) =
            seal::aead_decrypt(&raw, &enc_secret).map_err(KeystoreError::Seal)?;
        if !adata.is_empty() {
            return Err(KeystoreError::Corrupt);
        }
        let bytes = core::mem::take(&mut *plain);
        match String::from_utf8(bytes) {
            Ok(text) => Ok(Zeroizing::new(text)),
            Err(err) => {
                let mut raw_bytes = err.into_bytes();
                raw_bytes.zeroize();
                Err(KeystoreError::InvalidUtf8)
            }
        }
    }

    fn save_words(&mut self, name: &str, words: &str) -> Result<(), KeystoreError> {
        if !self.opened {
            return Err(KeystoreError::NotOpened);
        }
        if self.pin.is_none() {
            return Err(KeystoreError::PinNotSet);
        }
        if self.locked {
            return Err(KeystoreError::Locked);
        }
        let enc_secret = Zeroizing::new(*self.enc_secret.as_deref().ok_or(KeystoreError::Locked)?);
        validate_key_name(name)?;

        let path = key_file_path(name);
        self.save_aead(&path, &enc_secret, words.as_bytes())?;
        // Read back and verify (`src/keystore/flash.py:240-241`).
        let loaded = self.load_words(name)?;
        if !seal::ct_eq(loaded.as_bytes(), words.as_bytes()) {
            return Err(KeystoreError::Corrupt);
        }
        Ok(())
    }

    fn files(&mut self) -> Result<Vec<String>, KeystoreError> {
        if !self.opened {
            return Err(KeystoreError::NotOpened);
        }
        self.list_key_names()
    }

    fn remove(&mut self, name: &str) -> Result<(), KeystoreError> {
        if !self.opened {
            return Err(KeystoreError::NotOpened);
        }
        if self.pin.is_none() {
            return Err(KeystoreError::PinNotSet);
        }
        if self.locked {
            return Err(KeystoreError::Locked);
        }
        validate_key_name(name)?;
        let path = key_file_path(name);
        match self.storage.remove(&path) {
            Ok(()) => Ok(()),
            Err(StorageError::NotFound) if name == "Default" => {
                match self.storage.remove(&format!("{KEYSTORE_DIR}/{KEY_PREFIX}")) {
                    Ok(()) => Ok(()),
                    Err(StorageError::NotFound) => Err(KeystoreError::NotFound),
                    Err(err) => Err(KeystoreError::Storage(err)),
                }
            }
            Err(StorageError::NotFound) => Err(KeystoreError::NotFound),
            Err(err) => Err(KeystoreError::Storage(err)),
        }
    }

    fn wipe(&mut self) -> Result<(), KeystoreError> {
        self.clear_memory();
        self.wipe_media().map(|_| ())
    }

    fn erase_media(&mut self) -> Result<(), KeystoreError> {
        self.clear_memory();
        match self.storage.erase_media(Erased::Blank) {
            Ok(()) => Ok(()),
            // a medium that has no erase: the wipe stands for the erase, and what it can take
            // off is taken off
            Err(StorageError::CannotErase) => self.wipe(),
            // an erase that failed, or any other answer of the storage: the error of the
            // storage, whatever its text, and nothing else is done. The wipe does not stand
            // for it: asked of the medium again, it would erase for a volume where blank was
            // asked
            Err(failed) => Err(KeystoreError::Storage(failed)),
        }
    }

    fn auth_word(&self, pin_part: &str) -> Option<&'static str> {
        // the secret stands in clear while the keystore is locked too (`keystore/secret`),
        // so the words are the legacy's on a locked boot as on a fresh one
        self.secret
            .as_ref()
            .map(|secret| auth_word(secret, pin_part))
    }

    fn lock(&mut self) {
        self.locked = true;
        self.enc_secret = None;
    }
}
