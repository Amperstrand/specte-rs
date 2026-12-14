//! The keystore at rest (`#338`, steps b and c): `/flash/keystore` of the legacy Specter-DIY.
//!
//! Follows the legacy file format byte for byte (`src/keystore/ram.py`,
//! `src/keystore/flash.py`, `src/helpers.py`), `no_std` + `alloc` only so the same code runs
//! on the host and in the STM32F469 firmware:
//!
//! | File | Content | Sealed with |
//! |---|---|---|
//! | `keystore/secret` | 32 random bytes in clear (`ram.py:155-163`) | none |
//! | `keystore/pin` | JSON `{pin, pin_attempts_left, pin_attempts_max}` (`flash.py:161-172`) | `secret` |
//! | `keystore/enc_secret` | 32 random bytes (`flash.py:182-186`) | `tagged_hash("pin", secret \|\| pin)` |
//! | `keystore/reckless.<name>` | UTF-8 BIP-39 words (`flash.py:227-268`) | `enc_secret` |
//!
//! The keys of `keystore/pin` are written in the order the simulator of the legacy seals
//! them (`keystore-of-the-legacy/fixture.json:29`), which is not the order of the literal
//! at `flash.py:164-168`; whether the firmware of a board writes the same order is not
//! known here (no image of a device was read, Q6), and any order is read.
//!
//! Security properties enforced here (`docs/research/2026-12-13-keystore-at-rest.md`):
//! - The PIN is passed by reference (`&str`), never kept in any field, and compared in
//!   constant time (`seal::ct_eq`).
//! - Attempt count is decremented and persisted to `keystore/pin` **before** comparing the
//!   PIN (`flash.py:117-118`); ten wrong PINs erase the keystore (`flash.py:120-122`). The
//!   wipe comes before the comparison in the firmware too (`flash.py:120-122` before
//!   `:127-130`), so the right PIN on the last attempt wipes there as here; the spec model
//!   lets it through (`spec/flows/core.json:448-457`).
//! - A missing `pin` file beside `enc_secret` or any `reckless.*` key file is `Corrupt`,
//!   never `Fresh` (Q6, T4).
//! - Undecryptable `enc_secret` after a verified PIN (e.g. power cut mid-PIN-change) wipes
//!   the keystore and returns `Attempt::Corrupt` (Q5).
//! - Secret material (`secret`, `enc_secret`, derived keys, decrypted words) is wrapped in
//!   [`Zeroizing`] and redacted from `Debug` and stand-in journals.
//! - `wipe` takes every file off the filesystem; the bytes stay in the flash until the board
//!   erases its sectors (`specte_card::nor::NorCache::erase_all`, the step of the board,
//!   slice S6). Nothing here claims T9.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use core::fmt;

use serde::Deserialize;
use zeroize::{Zeroize, Zeroizing};

use crate::seal::{self, SealError, AES_BLOCK, IV_SIZE, MAC_SIZE};
#[cfg(feature = "std")]
use crate::{Fallback, FallbackKind};
use crate::{MemoryCard, RandomBytes, Storage, StorageError};

/// Directory inside the internal flash filesystem holding the four legacy keystore files.
pub const KEYSTORE_DIR: &str = "keystore";

/// Default maximum PIN attempts (`flash.py:43-44`).
pub const DEFAULT_ATTEMPTS_MAX: u8 = 10;

/// Legacy internal-flash key file prefix (`flash.py:208-213`).
pub const KEY_PREFIX: &str = "reckless";

/// Length of `secret` and `enc_secret` raw keys in bytes.
pub const SECRET_LEN: usize = 32;

/// Exact sealed size of `keystore/enc_secret`: `1 (adata len) + 16 (IV) + 48 (3 AES blocks) + 32 (MAC)`.
pub const ENC_SECRET_FILE_LEN: usize = 1 + IV_SIZE + 3 * AES_BLOCK + MAC_SIZE;

/// Minimum sealed size of a non-empty `reckless.<name>` file: `1 + 16 + 16 + 32 = 65` bytes.
pub const MIN_SEALED_KEY_FILE_LEN: usize = 1 + IV_SIZE + AES_BLOCK + MAC_SIZE;

/// Fixed non-ciphertext framing bytes of a sealed file with empty `adata`: `1 + 16 + 32 = 49`.
const SEALED_FRAMING_LEN: usize = 1 + IV_SIZE + MAC_SIZE;

/// Result of opening the keystore once at boot (`FlashKeyStore.load_secret` + `load_state`).
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Opened {
    /// No PIN is set (`pin` absent on fresh storage, or `pin: null`).
    Fresh,
    /// A PIN is set (`pin` holds a 32-byte verifier) and the keystore is locked.
    Locked {
        left: u8,
        max: u8,
        files: Vec<String>,
    },
    /// The keystore state is invalid or tampered. The keystore has been wiped and the caller
    /// must surface the legacy critical wipe alert.
    Corrupt,
}

/// Result of verifying a PIN (`FlashKeyStore._unlock`).
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Attempt {
    /// The PIN matched, attempts were reset to `max`, `enc_secret` was decrypted, and the
    /// keystore is now unlocked.
    Verified,
    /// The PIN did not match; `left` attempts remain out of `max` (already persisted).
    Wrong { left: u8, max: u8 },
    /// The final attempt was spent (`left == 0`): the keystore has been wiped.
    Exhausted,
    /// Unrecoverable state encountered while verifying (storage failure spending the attempt,
    /// or `enc_secret` failed to decrypt per Q5): the keystore has been wiped.
    Corrupt,
}

/// Errors returned by [`KeyStore`] operations. Never contains secret material.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum KeystoreError {
    /// Device has no persistent keystore (`AbsentKeyStore`).
    Absent,
    /// `open()` has not been called yet, or the keystore was wiped and must be reopened.
    NotOpened,
    /// No PIN is set (`pin: null`): no key may be loaded from or saved to internal flash.
    PinNotSet,
    /// Keystore is locked; verify the PIN first.
    Locked,
    /// A PIN is set: it is changed through `change_pin`, which asks the old one.
    PinSet,
    /// Wrong PIN supplied to `change_pin`.
    WrongPin { left: u8, max: u8 },
    /// All PIN attempts were exhausted during `change_pin`; the keystore was wiped.
    Exhausted,
    /// Unrecoverable keystore corruption detected; the keystore was wiped.
    Corrupt,
    /// Key file name is empty, contains a path separator, or collides with temporary files.
    InvalidName,
    /// Named key file does not exist (`KeyStoreError("Key is not saved")`).
    NotFound,
    /// Random byte source refused to fill bytes.
    Entropy,
    /// Legacy AEAD decryption error on a key file (`SealError`).
    Seal(SealError),
    /// Decrypted key file was not valid UTF-8.
    InvalidUtf8,
    /// Underlying storage error.
    Storage(StorageError),
}

impl fmt::Display for KeystoreError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            KeystoreError::Absent => f.write_str("no keystore on this device"),
            KeystoreError::NotOpened => f.write_str("keystore has not been opened"),
            KeystoreError::PinNotSet => f.write_str("PIN is not set"),
            KeystoreError::Locked => f.write_str("Keystore is locked"),
            KeystoreError::PinSet => f.write_str("a PIN is set already"),
            KeystoreError::WrongPin { left, max } => {
                write!(f, "Invalid PIN!\n{left} of {max} attempts left...")
            }
            KeystoreError::Exhausted => f.write_str("No more PIN attempts!\nWipe!"),
            KeystoreError::Corrupt => {
                f.write_str("Something went terribly wrong!\nDevice is wiped!")
            }
            KeystoreError::InvalidName => f.write_str("invalid key file name"),
            KeystoreError::NotFound => f.write_str("Key is not saved"),
            KeystoreError::Entropy => f.write_str("random number generator failed"),
            KeystoreError::Seal(e) => write!(f, "{e}"),
            KeystoreError::InvalidUtf8 => f.write_str("stored words are not valid UTF-8"),
            KeystoreError::Storage(e) => write!(f, "keystore storage error: {e}"),
        }
    }
}

/// The keystore at rest: `/flash/keystore` of the legacy, on internal flash.
pub trait KeyStore: Send {
    /// Read once at the start: fresh (no PIN), locked (a PIN is set), or corrupt.
    fn open(&mut self) -> Result<Opened, KeystoreError>;
    /// Spends one attempt before the PIN is looked at, as the legacy does.
    fn verify(&mut self, pin: &str) -> Result<Attempt, KeystoreError>;
    /// Sets the PIN of a keystore that has none (the setup, `pin.setup.confirm`). Where one
    /// is set it answers `Locked` or [`KeystoreError::PinSet`].
    fn set_pin(&mut self, new: &str) -> Result<(), KeystoreError>;
    /// Asks the old PIN (spending an attempt when it is wrong), then sets the new one.
    fn change_pin(&mut self, old: &str, new: &str) -> Result<(), KeystoreError>;
    /// `reckless.<name>`: the words, or why not.
    fn load_words(&mut self, name: &str) -> Result<Zeroizing<String>, KeystoreError>;
    fn save_words(&mut self, name: &str, words: &str) -> Result<(), KeystoreError>;
    fn files(&mut self) -> Result<Vec<String>, KeystoreError>;
    fn remove(&mut self, name: &str) -> Result<(), KeystoreError>;
    /// Takes the folder, and everything beside it in the filesystem, off. The bytes stay in
    /// the flash until the board erases its sectors (slice S6): T9 is not claimed here.
    fn wipe(&mut self) -> Result<(), KeystoreError>;
    /// Locks the keystore in memory and wipes `enc_secret` from RAM.
    fn lock(&mut self) {}
    /// Whether this keystore keeps nothing from one start to the next ([`AbsentKeyStore`],
    /// the device of today). The model then asks it nothing and leaves its variables as they
    /// were given: they stand for what a keystore would keep. A keystore that keeps
    /// something is asked, and what it answers is what the variables are.
    fn keeps_nothing(&self) -> bool {
        false
    }
    /// Stand-in journal lines (`std` only); empty for [`FlashKeyStore`].
    #[cfg(feature = "std")]
    fn fallbacks(&self) -> Vec<Fallback> {
        Vec::new()
    }
}

#[derive(Deserialize)]
struct PinStateJson {
    pin: Option<String>,
    pin_attempts_max: u8,
    pin_attempts_left: u8,
}

#[derive(Clone, Debug, PartialEq, Eq)]
struct PinState {
    pin: Option<[u8; 32]>,
    attempts_max: u8,
    attempts_left: u8,
}

fn hex_lower(bytes: &[u8]) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let mut out = String::with_capacity(bytes.len() * 2);
    for &b in bytes {
        out.push(HEX[(b >> 4) as usize] as char);
        out.push(HEX[(b & 0x0f) as usize] as char);
    }
    out
}

fn unhex_32(text: &str) -> Option<[u8; 32]> {
    let bytes = text.as_bytes();
    if bytes.len() != 64 {
        return None;
    }
    let mut out = [0u8; 32];
    for (i, slot) in out.iter_mut().enumerate() {
        let hi = hex_nibble(bytes[2 * i])?;
        let lo = hex_nibble(bytes[2 * i + 1])?;
        *slot = (hi << 4) | lo;
    }
    Some(out)
}

fn hex_nibble(b: u8) -> Option<u8> {
    match b {
        b'0'..=b'9' => Some(b - b'0'),
        b'a'..=b'f' => Some(b - b'a' + 10),
        b'A'..=b'F' => Some(b - b'A' + 10),
        _ => None,
    }
}

fn compute_pin_verifier(secret: &[u8; 32], pin: &str) -> [u8; 32] {
    let key = Zeroizing::new(seal::tagged_hash("pin", secret));
    seal::hmac_sha256(key.as_ref(), &[pin.as_bytes()])
}

fn derive_pin_secret(secret: &[u8; 32], pin: &str) -> Zeroizing<[u8; 32]> {
    let mut material = Zeroizing::new(Vec::with_capacity(SECRET_LEN + pin.len()));
    material.extend_from_slice(secret);
    material.extend_from_slice(pin.as_bytes());
    Zeroizing::new(seal::tagged_hash("pin", &material))
}

fn is_tmp_entry(name: &str) -> bool {
    let lower = name.to_ascii_lowercase();
    lower.ends_with(".tmp")
}

/// Extracts the display name of a legacy `reckless.<name>` (or bare `reckless` -> `"Default"`)
/// file (`src/keystore/flash.py:279-291`), ignoring `.tmp` temporary files left by `Fat::write`.
fn key_display_name(entry_name: &str) -> Option<String> {
    if is_tmp_entry(entry_name) {
        return None;
    }
    let lower = entry_name.to_ascii_lowercase();
    if lower == KEY_PREFIX {
        return Some(String::from("Default"));
    }
    if lower.starts_with("reckless.") && entry_name.len() > KEY_PREFIX.len() + 1 {
        return Some(entry_name[KEY_PREFIX.len() + 1..].to_string());
    }
    None
}

fn validate_key_name(name: &str) -> Result<(), KeystoreError> {
    if name.is_empty()
        || name == "."
        || name == ".."
        || name.contains('/')
        || name.contains('\\')
        || name.contains('\0')
        || name.eq_ignore_ascii_case("tmp")
        || name.to_ascii_lowercase().ends_with(".tmp")
    {
        return Err(KeystoreError::InvalidName);
    }
    Ok(())
}

fn key_file_path(name: &str) -> String {
    format!("{KEYSTORE_DIR}/{KEY_PREFIX}.{name}")
}

fn parse_pin_file(raw: &[u8], secret: &[u8; 32]) -> Result<PinState, ()> {
    let (adata, plain) = seal::aead_decrypt(raw, secret).map_err(|_| ())?;
    if !adata.is_empty() {
        return Err(());
    }
    let text = core::str::from_utf8(&plain).map_err(|_| ())?;
    let parsed: PinStateJson = serde_json::from_str(text).map_err(|_| ())?;
    if parsed.pin_attempts_max == 0 || parsed.pin_attempts_left > parsed.pin_attempts_max {
        return Err(());
    }
    let pin = match parsed.pin {
        None => None,
        Some(hex_str) => Some(unhex_32(&hex_str).ok_or(())?),
    };
    Ok(PinState {
        pin,
        attempts_max: parsed.pin_attempts_max,
        attempts_left: parsed.pin_attempts_left,
    })
}

fn format_pin_json(state: &PinState) -> Zeroizing<String> {
    // The bytes the simulator of the legacy seals: the separators of MicroPython's
    // `json.dumps` (`", "`, `": "`) and the keys in the order its dictionary gives them
    // there (`keystore-of-the-legacy/fixture.json:29`). Not the order of the literal at
    // `src/keystore/flash.py:164-168`, which lists `pin_attempts_max` first: a file of a
    // board may hold the other order, and `parse_pin_file` reads both.
    let pin_val = match state.pin {
        Some(ref bytes) => format!("\"{}\"", hex_lower(bytes)),
        None => String::from("null"),
    };
    Zeroizing::new(format!(
        "{{\"pin\": {}, \"pin_attempts_left\": {}, \"pin_attempts_max\": {}}}",
        pin_val, state.attempts_left, state.attempts_max
    ))
}

fn is_valid_key_file_size(len: usize) -> bool {
    len >= MIN_SEALED_KEY_FILE_LEN && (len - SEALED_FRAMING_LEN).is_multiple_of(AES_BLOCK)
}

fn remove_tree<S: Storage>(storage: &mut S, dir: &str) -> Result<(), StorageError> {
    let entries = if dir.is_empty() {
        storage.list()?
    } else {
        match storage.list_dir(dir) {
            Ok(entries) => entries,
            Err(StorageError::NotFound) => return Ok(()),
            Err(err) => return Err(err),
        }
    };
    for entry in entries {
        let path = if dir.is_empty() {
            entry.name
        } else {
            format!("{dir}/{}", entry.name)
        };
        if entry.directory {
            remove_tree(storage, &path)?;
            match storage.remove(&path) {
                Ok(()) | Err(StorageError::NotFound) => {}
                Err(err) => return Err(err),
            }
        } else {
            storage.remove(&path)?;
        }
    }
    Ok(())
}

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

    fn fail_corrupt_and_wipe(&mut self) -> Opened {
        let _ = self.wipe();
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
        match remove_tree(&mut self.storage, "") {
            Ok(()) | Err(StorageError::NotFound) => Ok(()),
            Err(err) => Err(KeystoreError::Storage(err)),
        }
    }

    fn lock(&mut self) {
        self.locked = true;
        self.enc_secret = None;
    }
}

#[cfg(feature = "std")]
#[inline]
fn noted(kind: FallbackKind, asked: &'static str, what: &str) -> Fallback {
    Fallback {
        kind,
        asked,
        what: what.to_string(),
    }
}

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

    fn lock(&mut self) {
        self.inner.lock();
    }

    #[cfg(feature = "std")]
    fn fallbacks(&self) -> Vec<Fallback> {
        self.journal.borrow().clone()
    }
}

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

#[cfg(test)]
mod unhex_32_pin {
    use super::*;

    #[test]
    fn the_thirty_two_bytes_of_a_text_of_hex() {
        assert_eq!(unhex_32(&"ab".repeat(32)), Some([0xab; 32]));
        assert_eq!(unhex_32(&"AB".repeat(32)), Some([0xab; 32]));
        assert_eq!(unhex_32(&"ab".repeat(31)), None);
        assert_eq!(unhex_32(&"ab".repeat(33)), None);
        assert_eq!(unhex_32(&"zz".repeat(32)), None);
        assert_eq!(unhex_32(""), None);
    }
}
