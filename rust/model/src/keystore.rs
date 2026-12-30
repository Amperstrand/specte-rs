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
//! - `wipe`, where the storage can be erased ([`Storage::erase_media`]: the NOR flash of
//!   the board, `specte_card::nor::NorCache`), erases its sectors first and makes an empty
//!   volume in their place, so that nothing of what was there stays in the flash (T9, #338
//!   slice S6-a) and no loss of power in the wipe leaves the bytes of the keystore beside a
//!   volume that asks for no PIN (the review of #560). A storage that cannot be erased
//!   takes every file off the filesystem, and the bytes stay where they were. `erase_media`
//!   is the factory reset of the console (`!wipe`): as `wipe`, and the medium left blank.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use core::fmt;

use serde::Deserialize;
use zeroize::{Zeroize, Zeroizing};

use crate::seal::{self, SealError, AES_BLOCK, IV_SIZE, MAC_SIZE};
use crate::{Erased, Storage, StorageError};
#[cfg(feature = "std")]
use crate::{Fallback, FallbackKind};

mod absent;
mod flash;
mod memory;

pub use absent::AbsentKeyStore;
pub use flash::FlashKeyStore;
pub use memory::MemoryKeyStore;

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
    /// The keystore was invalid or tampered, and has been wiped: the files are off and,
    /// where the storage can be erased, its medium is erased with an empty volume in its
    /// place, on which a new keystore without a PIN was made, so that one can be chosen in
    /// the same run. Where it cannot be erased, none can be set before the next start
    /// ([`KeystoreError::NotOpened`]). The device starts as new.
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
    /// Where the medium behind the storage can be erased ([`Storage::erase_media`]), erases
    /// it and makes an empty volume in its place: the folder, and everything beside it in
    /// the filesystem, gone at once, and nothing of the keystore stays in the flash. The
    /// erase is asked first and no file is taken off one by one before it, so that a loss
    /// of power in the wipe never leaves the bytes of the keystore on a volume that does not
    /// ask for its PIN. A storage that cannot be erased keeps what this was before: the
    /// files taken off, the bytes where they were. Asks no PIN.
    fn wipe(&mut self) -> Result<(), KeystoreError>;
    /// The factory reset of the console (`!wipe`): as [`wipe`](Self::wipe), and where the
    /// medium can be erased it is left blank, with no volume: the next start makes one, as on
    /// a chip that never was written. It is `platform.wipe` of the legacy (src/platform.py:360-387):
    /// the files of its filesystems deleted, the internal flash written over with random
    /// bytes, and the board restarted, where what does not mount is made anew
    /// (`init_flash_fs_part`, ports/stm32/main.c:270-278, the way of the F469DISC;
    /// `init_flash_fs`, `:235-242`, is the way of a board without
    /// `MICROPY_HW_BDEV2_IOCTL`); here the erase stands for the random bytes. An erase that
    /// failed is the error of the storage, and no wipe stands for it: nothing else is asked
    /// of the medium. A keystore that keeps nothing has nothing to erase.
    fn erase_media(&mut self) -> Result<(), KeystoreError> {
        self.wipe()
    }
    /// Locks the keystore in memory and wipes `enc_secret` from RAM.
    fn lock(&mut self) {}
    /// Whether this keystore keeps nothing from one start to the next ([`AbsentKeyStore`],
    /// the device of today). The model then asks it nothing and leaves its variables as they
    /// were given: they stand for what a keystore would keep. A keystore that keeps
    /// something is asked, and what it answers is what the variables are.
    fn keeps_nothing(&self) -> bool {
        false
    }
    /// The word against phishing for the part of the PIN typed so far, from the secret of the
    /// keystore ([`auth_word`]). `None` where the keystore holds no secret: not opened, wiped,
    /// or none ([`AbsentKeyStore`]). The PIN screen then draws no word.
    fn auth_word(&self, pin_part: &str) -> Option<&'static str> {
        let _ = pin_part;
        None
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

/// `RAMKeyStore.get_auth_word` (src/keystore/ram.py:165-175): the BIP-39 word of number
/// `be16(HMAC-SHA256(tagged_hash("auth", secret), part)) mod 2048`. The list counts 2048 words
/// (11 bits), so the remainder makes no offset (`ram.py:172-173`). The legacy asks it with the
/// empty part when the PIN screen opens, and with the PIN typed so far after every digit
/// (`PinScreen.__init__` and `PinScreen.cb`, src/gui/screens/input.py:223-225, 296-301), so
/// that a device, or a card, other than the one that keeps the secret shows other words.
pub fn auth_word(secret: &[u8; 32], pin_part: &str) -> &'static str {
    let key = Zeroizing::new(seal::tagged_hash("auth", secret));
    let mac = seal::hmac_sha256(key.as_ref(), &[pin_part.as_bytes()]);
    let number = u16::from_be_bytes([mac[0], mac[1]]) as usize;
    bip39::Language::English.word_list()[number % 2048]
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
        Some(hex_str) => Some(crate::hex_codec::unhex_32(&hex_str).ok_or(())?),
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

#[cfg(feature = "std")]
#[inline]
fn noted(kind: FallbackKind, asked: &'static str, what: &str) -> Fallback {
    Fallback {
        kind,
        asked,
        what: what.to_string(),
    }
}
