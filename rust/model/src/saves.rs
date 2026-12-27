//! What the legacy writes to its card, and when: the saves of the firmware as effects of
//! the rows that stand for them.
//!
//! Until this module the model had the branches of a card (`sd_absent`, `file_exists`) and
//! nothing behind them: a card that was always there and always empty let the five stories
//! that save end on "Success!" with no file anywhere (#136). Now a row the legacy writes in
//! writes here, through [`Storage`], under the name the legacy gives the file and with the
//! content the legacy puts in it; the two flags of the card are answered by the card
//! itself, when a guard reads them (`Model::find_transition`); and a write that fails
//! shows the error the legacy shows, and no success.
//!
//! One rule runs through it, the rule of the legacy: **the name asked of the card before
//! the write is the name of the write.** `SDCard.file_exists(fname)` is asked with the
//! same `fname` that `sd.open(fname, "w")` takes, so one function names a file, and the
//! guard and the write both ask it.
//!
//! What the legacy writes, from its source (the oracle, `specter-diy` at `fa39eb7`):
//!
//! | save | file | content | asks before the write |
//! |---|---|---|---|
//! | the descriptor of a wallet (`src/apps/wallets/wallet.py:88-99`) | `<name or wallet>.json` | `{"descriptor": <first branch, with checksum>, "label": <name>}`, and `"branches"` where the wallet has more than two; no newline | is the card there; is the file there |
//! | every key of one account (`src/apps/xpubs/xpubs.py:141-161`) | `<specter-diy or ckcc>-<fingerprint>-<account>-all.<txt or json>` | six `[fingerprint/path]xpub` lines (`:221-228`), or the JSON of Cold Card (`:229-255`) | is the card there; is the file there |
//! | several accounts (`:163-206`) | Specter-DIY: `<format>-<fingerprint>-<from>-<to>.txt`, one file; Cold Card: one file per account, as above | the same, for every account of the range | is the file there (no check of the card) |
//! | one key (`:300-309`) | `<fingerprint>-<derivation with - for />.txt` | the key as the screen shows it | nothing: an absent card fails in the mount, a file there is replaced without a word |
//! | a mnemonic of BIP-85 (`src/apps/bip85.py:118-136`) | `bip85-<fingerprint>-mnemonic-<words>-<index>.txt` | the words | is the file there |
//! | a WIF, an xprv, entropy of BIP-85 (`:143-187`) | `bip85-<fingerprint>-<wif or xprv or hex-<bytes>>-<index>.txt` | the text of the screen | nothing |
//! | the mnemonic in plaintext (`src/keystore/ram.py:397-409`) | `<first word>.txt` | the words | is the card there, before "Are you sure?"; is the file there, after it |
//!
//! Every file is written as `sd.open(fname, "w")` writes on CPython, which is what the
//! simulator of the legacy is: no newline after a text, one after every line of the
//! Specter-DIY account file, and JSON with the separators of `json.dump`.

use alloc::format;
use alloc::string::{String, ToString};

use serde_json::Value as J;

use crate::{template, Model, Saved, StorageError, Transition, Var};

/// The format of an account file, as `save_menu` of the legacy names it
/// (`src/apps/xpubs/xpubs.py:390-403`), and a third: no format chosen, which is what Back
/// on "Select a format" gives the export of several accounts (`:132-135`). The files are
/// then those of Cold Card, under names that begin with `None` (`:146`: `"%s-%s-%d-all.%s"`
/// of a format that is `None`). A quirk of the legacy, kept as it is.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Format {
    /// Specter-DIY (plaintext): `txt`, one line per key.
    SpecterDiy,
    /// Cold Card (json).
    ColdCard,
    /// No format: the files of Cold Card under a name that begins with `None`.
    None,
}

impl Format {
    /// The word the name of the file begins with (`export_specter_diy` is
    /// `"specter-diy"`, `export_coldcard` is `"ckcc"`; `:20-22`).
    fn prefix(self) -> &'static str {
        match self {
            Format::SpecterDiy => "specter-diy",
            Format::ColdCard => "ckcc",
            Format::None => "None",
        }
    }

    /// The extension of the file: `txt` for Specter-DIY, `json` for the rest (`:145`).
    fn extension(self) -> &'static str {
        match self {
            Format::SpecterDiy => "txt",
            _ => "json",
        }
    }

    /// What [`Saved::AccountKeys`] names the format: the content is the same for the
    /// third as for Cold Card (`:229`, the `else` of `_dump_account`).
    fn asked(self) -> &'static str {
        match self {
            Format::SpecterDiy => "specter-diy",
            _ => "ckcc",
        }
    }
}

/// A save of the legacy to the card: which file, from which row.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Save {
    /// The descriptor of a wallet (`src/apps/wallets/wallet.py:88-99`).
    WalletDescriptor,
    /// Every key of one account (`src/apps/xpubs/xpubs.py:141-161`).
    Account { format: Format },
    /// Every key of each account of a range (`src/apps/xpubs/xpubs.py:163-206`).
    Accounts { format: Format },
    /// One key, as its screen shows it (`src/apps/xpubs/xpubs.py:300-309`).
    SingleKey,
    /// A mnemonic of BIP-85 (`src/apps/bip85.py:118-136`).
    Bip85Mnemonic,
    /// A WIF, a master private key or entropy of BIP-85 (`src/apps/bip85.py:143-187`).
    Bip85Data,
    /// The mnemonic of the device in plaintext (`src/keystore/ram.py:397-409`).
    Mnemonic,
}

/// The prompt of the wallet, in the spec since the flows were written.
const WALLET_PROMPT: &str = "prompt.overwrite_sd";
/// The prompts added with this module to `spec/flows`, one per place the legacy asks.
const XPUBS_PROMPT: &str = "prompt.xpubs_overwrite_sd";
const BIP85_PROMPT: &str = "prompt.bip85_overwrite_sd";
const MNEMONIC_PROMPT: &str = "prompt.mnemonic_overwrite_sd";

/// The label of the save button of the screen of one key, with the glyph of the legacy
/// before the words (`lv.SYMBOL.SAVE + " Save to SD"`, src/apps/xpubs/screens.py:51), as
/// the rows of the spec name it.
const SAVE: &str = "\u{F0C7} Save to SD";
/// The Back button of the menus, as the rows of the spec name it.
const BACK: &str = "\u{F053} Back";

/// The states of the spec that are a prompt of the card.
const PROMPTS: [&str; 4] = [WALLET_PROMPT, XPUBS_PROMPT, BIP85_PROMPT, MNEMONIC_PROMPT];

/// Where the rows that save end: the alerts that say a file is written, and the prompts that
/// ask before it is. A row that ends there is a save (`Save::of`); one the model knows no
/// file for is refused (`Model::card_step`).
const SAVED: [&str; 11] = [
    "alert.wallet_exported",
    "alert.xpub_saved",
    "alert.xpub_saved_single",
    "alert.xpubs_saved_all",
    "alert.xpubs_saved_all_cc",
    "alert.bip85_saved",
    "alert.mnemonic_saved",
    WALLET_PROMPT,
    XPUBS_PROMPT,
    BIP85_PROMPT,
    MNEMONIC_PROMPT,
];

impl Save {
    /// The save a row of the spec stands for: the row that writes, and the row that asks
    /// first for a file that is there. `None` for every other row. `export` is the
    /// variable `xpubs.export` of the spec where the row is on "Select a format": `range`
    /// when several accounts are exported. The answers of a prompt are not rows of a save
    /// here: one prompt serves several saves, and what was asked is the model's
    /// (`Model::card_step`).
    pub fn of(row: &Transition, export: &str) -> Option<Save> {
        let from = row.from.as_str();
        let arg = row.arg.as_deref().unwrap_or("");
        let to = row.to.as_deref().unwrap_or("");
        // where the row ends: the alert of the save, or the prompt that asks before it
        let ends = |alerts: &[&str], prompt: &str| to == prompt || alerts.contains(&to);
        let format = match arg {
            "Specter-DIY (plaintext)" => Format::SpecterDiy,
            "Cold Card (json)" => Format::ColdCard,
            // Back on the format menu, in the export of several accounts alone: no format
            BACK => Format::None,
            _ => Format::ColdCard,
        };
        let on_format_menu = matches!(from, "xpubs.save_format" if matches!(arg, "Specter-DIY (plaintext)" | "Cold Card (json)" | BACK));
        match (from, arg) {
            // src/apps/wallets/wallet.py:88-99
            ("wallet.export", "Save to SD card")
                if ends(&["alert.wallet_exported"], WALLET_PROMPT) =>
            {
                Some(Save::WalletDescriptor)
            }
            // src/apps/xpubs/xpubs.py:101-104 (one account) and :132-135 (several)
            _ if on_format_menu
                && ends(
                    &[
                        "alert.xpub_saved",
                        "alert.xpubs_saved_all",
                        "alert.xpubs_saved_all_cc",
                    ],
                    XPUBS_PROMPT,
                ) =>
            {
                Some(if export == "range" || arg == BACK {
                    Save::Accounts { format }
                } else {
                    Save::Account { format }
                })
            }
            // src/apps/xpubs/xpubs.py:300-309
            ("xpub.show", SAVE) if to == "alert.xpub_saved_single" => Some(Save::SingleKey),
            // src/apps/bip85.py:118-136, then :176-187
            ("bip85.mnemonic", "Save to SD card") if ends(&["alert.bip85_saved"], BIP85_PROMPT) => {
                Some(Save::Bip85Mnemonic)
            }
            ("bip85.wif" | "bip85.xprv" | "bip85.entropy", "Save to SD card")
                if to == "alert.bip85_saved" =>
            {
                Some(Save::Bip85Data)
            }
            // src/keystore/ram.py:400-409
            ("prompt.mnemonic_sd_warning", "Confirm")
                if ends(&["alert.mnemonic_saved"], MNEMONIC_PROMPT) =>
            {
                Some(Save::Mnemonic)
            }
            _ => None,
        }
    }

    /// The prompt the legacy shows for a file that is there already; `None` where it shows
    /// none and replaces the file: `sd.open(filename, "w")` with no question before it
    /// (src/apps/xpubs/xpubs.py:302-304, src/apps/bip85.py:178-180).
    fn prompt(self) -> Option<&'static str> {
        match self {
            Save::WalletDescriptor => Some(WALLET_PROMPT),
            Save::Account { .. } | Save::Accounts { .. } => Some(XPUBS_PROMPT),
            Save::Bip85Mnemonic => Some(BIP85_PROMPT),
            Save::Mnemonic => Some(MNEMONIC_PROMPT),
            Save::SingleKey | Save::Bip85Data => None,
        }
    }

    /// The line of the legacy when the card is not there and the save came that far: what
    /// the app raises, or the `RuntimeError` of the mount where the app raises nothing
    /// (`SDCard.mount`, src/platform.py:76-78, which `handle_exception` shows as an error
    /// it did not expect, src/specter.py:150-156).
    pub(crate) fn absent(self) -> &'static str {
        match self {
            // src/apps/wallets/wallet.py:90
            Save::WalletDescriptor => "Wallet error: SD card is not present",
            // src/apps/xpubs/xpubs.py:150-151: the save of one account, and that of every
            // account of a range in the format of Cold Card, which goes through it
            // (`save_all_to_sd`, :196-199)
            Save::Account { .. }
            | Save::Accounts {
                format: Format::ColdCard | Format::None,
            } => "Application error: Please insert SD card",
            // src/keystore/ram.py:398-399
            Save::Mnemonic => "Keystore error: SD card is not present",
            // no check of the app: the mount raises (the range of Specter-DIY is one file,
            // `export_multiple_accounts_xpubs`, src/apps/xpubs/xpubs.py:180-181)
            Save::Accounts {
                format: Format::SpecterDiy,
            }
            | Save::SingleKey
            | Save::Bip85Mnemonic
            | Save::Bip85Data => "Unknown error: SD card is not present",
        }
    }
}

/// Whether a guard expression reads a flag of the card, anywhere in it. The compiler of
/// the spec writes a bare name of `spec/menus.json` as `["flag", name]` where a table
/// calls it a flag, and as `["var", name]` where a row says it as a word
/// (`tools/compile_spec.py`); the model reads both from the flags first
/// ([`crate::compiled_spec::value_of`]).
pub fn reads(expr: &J, flag: &str) -> bool {
    match expr.as_array() {
        Some(parts) if !parts.is_empty() => {
            (matches!(parts[0].as_str(), Some("flag") | Some("var"))
                && parts.get(1).and_then(J::as_str) == Some(flag))
                || parts[1..].iter().any(|part| reads(part, flag))
        }
        _ => false,
    }
}

/// Where the device goes instead of where the row says, because of the card.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Gone {
    /// A file is there already and the legacy asks before it writes. The prompt pushes
    /// nothing and its rows push nothing: the name the way back takes is the one the row
    /// that entered the screen of the save put on the stack (rows that pushed it a second
    /// time showed the screen under twice: #177, taken out by #190).
    Prompt { state: String },
}

/// The most files one save writes. In the legacy a range in the format of Cold Card is a
/// file per account until the card refuses one (`export_multiple_accounts_xpubs`,
/// src/apps/xpubs/xpubs.py:196-199), and a card with room takes them all. The loop of the
/// model has an end of its own too, because its end was the card's alone: a card that
/// refuses nothing (a stand-in, a backend at fault, a write whose error went unseen) made
/// a range typed large into a save without end, and on 2026-12-10 the binary of a test
/// grew to 19.9 GB (`docs/research/experiments/2026-12-10-storage/growth/`). Past this
/// many files the save ends with the line of a card that has no room. The bound is the
/// port's and not the legacy's: a range with more accounts than this is cut here where the
/// legacy writes it whole.
pub const FILES_OF_ONE_SAVE: usize = 1024;

/// The most one file is laid out to be in memory before the card is asked for it: a bound of
/// the device, not of any card. Every file the legacy writes on the way of a save is under
/// 2 KiB; a range of accounts in the format of Specter-DIY is one file for them all, which
/// the legacy writes to the card until the card is full, leaving it cut. The model makes the
/// file whole first, so a range that would not fit here is refused as a card without room.
const ONE_FILE: usize = 1 << 20;

/// The line of the legacy for a keystore without words
/// (`KeyStoreError("Recovery phrase is not loaded")`, src/keystore/ram.py).
fn not_loaded() -> String {
    String::from("Keystore error: Recovery phrase is not loaded")
}

/// An account number from 2^31 on: the app of the xpubs refuses it with its own error,
/// for one account on its numeric screen (src/apps/xpubs/xpubs.py:93-95) and for a range
/// before anything is written, after the format was chosen (:172-173). The spec has the
/// rows where the legacy raises since #197 (`alert.account_too_large`), so the model
/// refuses there, before a save is reached. This is the bound of the save itself, for a
/// model that comes to it with such an account anyway: nothing is written either way.
fn account_too_large() -> String {
    String::from("Application error: Account number too large")
}

/// An index of BIP-85 from 2^31 on: the app checks nothing, and the embit it uses raises
/// before a screen shows anything (`ValueError("Path elements must be less than 2^31")`,
/// f469-disco/libs/common/embit/src/embit/bip85.py:20-21): an error the legacy did not
/// expect. The spec has the row where it raises since #197 (`alert.bip85_index`); this is
/// the bound of the save itself.
fn index_too_large() -> String {
    String::from("Unknown error: ValueError: Path elements must be less than 2^31")
}

/// A count of bytes outside 16 to 64: refused by the app on its numeric screen
/// (`AppError("Only 16-64 bytes can be generated with BIP-85")`, src/apps/bip85.py:162-166).
fn bytes_outside() -> String {
    String::from("Application error: Only 16-64 bytes can be generated with BIP-85")
}

/// The first number an index or an account number cannot be (`0x80000000`).
const TOO_LARGE: u32 = 0x8000_0000;

/// An account number as the app of the xpubs takes it, or the line of the legacy.
fn account_number(value: i64) -> Result<u32, String> {
    u32::try_from(value)
        .ok()
        .filter(|value| *value < TOO_LARGE)
        .ok_or_else(account_too_large)
}

/// An index of BIP-85 as its embit takes it, or the line of the legacy.
fn bip85_index(value: i64) -> Result<u32, String> {
    u32::try_from(value)
        .ok()
        .filter(|value| *value < TOO_LARGE)
        .ok_or_else(index_too_large)
}

/// A count of bytes of BIP-85, 16 to 64, or the line of the legacy.
fn bip85_bytes(value: i64) -> Result<u32, String> {
    u32::try_from(value)
        .ok()
        .filter(|value| (16..=64).contains(value))
        .ok_or_else(bytes_outside)
}

/// The line for a row of the spec that ends on a save the model knows no file for: the port
/// is not the legacy there, and a success would be false.
fn not_a_save() -> String {
    String::from("Unknown error: the port makes no file for this save")
}

/// The line shown for what the wallet answered: the legacy raises where its keystore or its
/// wallet gives nothing, and shows the error it did not expect (`handle_exception`,
/// src/specter.py:150-156). The line of the USB host (`error: …`) carries only the message.
pub(crate) fn raised(answer: String) -> String {
    let message = answer
        .strip_prefix("error: ")
        .unwrap_or(&answer)
        .to_string();
    if message.contains(": ") {
        message
    } else {
        format!("Unknown error: {message}")
    }
}

impl Model {
    /// The fingerprint of the device as the legacy writes it in the name of a file
    /// (`hexlify(self.keystore.fingerprint).decode()`): what the wallet answers the host.
    pub(crate) fn fingerprint(&self) -> Result<String, String> {
        let network = self.str_var("network");
        self.crypto.answer("fingerprint", "", &network)
    }

    /// `<name or wallet>.json`: the wallet's own name, or `wallet` where it has none
    /// (`fname = "%s.json" % (self.name or "wallet")`, src/apps/wallets/wallet.py:92).
    fn wallet_file(&self) -> String {
        let name = self.str_var("wallet.name");
        format!("{}.json", if name.is_empty() { "wallet" } else { &name })
    }

    /// `<format>-<fingerprint>-<account>-all.<txt or json>`
    /// (src/apps/xpubs/xpubs.py:145-148).
    fn account_file(&self, format: Format, account: i64) -> Result<String, String> {
        Ok(format!(
            "{}-{}-{}-all.{}",
            format.prefix(),
            self.fingerprint()?,
            account,
            format.extension()
        ))
    }

    /// The first and the last account of a range, as the legacy loops over them: the smaller
    /// first (`if from_account > to_account`, src/apps/xpubs/xpubs.py:170-171).
    fn range(&self) -> (i64, i64) {
        let (from, to) = (self.int_var("from_account"), self.int_var("to_account"));
        (from.min(to), from.max(to))
    }

    /// The account of the `which`-th file of a range in the format of Cold Card; `None`
    /// past the last.
    fn account_at(&self, which: usize) -> Option<i64> {
        let (from, to) = self.range();
        from.checked_add(i64::try_from(which).ok()?)
            .filter(|account| *account <= to)
    }

    /// `<format>-<fingerprint>-<from>-<to>.txt`: the one file of Specter-DIY
    /// (src/apps/xpubs/xpubs.py:177-179).
    fn accounts_file(&self, format: Format) -> Result<String, String> {
        let (from, to) = self.range();
        Ok(format!(
            "{}-{}-{}-{}.txt",
            format.prefix(),
            self.fingerprint()?,
            from,
            to
        ))
    }

    /// `<fingerprint>-<derivation>.txt`: the derivation without its `m/` and with `-` for
    /// every `/` (`src/apps/xpubs/xpubs.py:301`), the one of the screen without a trailing
    /// slash (`:282`).
    fn single_key_file(&self) -> Result<String, String> {
        // the derivation as the screen resolved it (`{{coin}}` and `{{account}}` of the
        // menus filled in), without a trailing slash
        let derivation = template(&self.str_var("derivation"), &self.vars, &self.spec);
        let derivation = derivation.trim_end_matches('/');
        Ok(format!(
            "{}-{}.txt",
            self.fingerprint()?,
            derivation
                .strip_prefix("m/")
                .unwrap_or(derivation)
                .replace('/', "-")
        ))
    }

    /// `bip85-<fingerprint>-mnemonic-<words>-<index>.txt` (src/apps/bip85.py:119-121).
    fn bip85_mnemonic_file(&self) -> Result<String, String> {
        Ok(format!(
            "bip85-{}-mnemonic-{}-{}.txt",
            self.fingerprint()?,
            self.int_var("n"),
            self.int_var("index")
        ))
    }

    /// `bip85-<fingerprint>-<wif or xprv or hex-<bytes>>-<index>.txt`
    /// (src/apps/bip85.py:147-151, :169, :177), for the screen the save is on.
    fn bip85_data_file(&self, screen: &str) -> Result<String, String> {
        let what = match screen {
            "bip85.wif" => String::from("wif"),
            "bip85.xprv" => String::from("xprv"),
            _ => format!("hex-{}", self.int_var("bytes")),
        };
        Ok(format!(
            "bip85-{}-{what}-{}.txt",
            self.fingerprint()?,
            self.int_var("index")
        ))
    }

    /// The words of the device for the file of the mnemonic: the wallet's, or the recorded
    /// phrase where the wallet names none, as the export of the key shows them.
    fn mnemonic_words(&mut self) -> Result<String, String> {
        let held = self.crypto.phrase()?;
        Ok(if held.is_empty() {
            self.recorded_phrase()
        } else {
            held
        })
    }

    /// The name of the file at `which` among those of the save, and `None` past the last:
    /// one function per save, and each is the one the write uses. One file for every save
    /// but the export of several accounts in the format of Cold Card, which has one per
    /// account (src/apps/xpubs/xpubs.py:196-199). Asked one file at a time, as the save
    /// goes: a range of accounts is not laid out in memory before the first file is asked
    /// of the card. `screen` is the state the save was begun on: it says which of the three
    /// BIP-85 screens saves. `Err` where the wallet gives no fingerprint or no words: the
    /// legacy raises there too, before it opens a file.
    pub fn file_at(
        &mut self,
        save: Save,
        which: usize,
        screen: &str,
    ) -> Result<Option<String>, String> {
        // every save is one file but the range of Cold Card: past it there is nothing, and
        // the wallet is asked for nothing
        if which > 0
            && !matches!(
                save,
                Save::Accounts {
                    format: Format::ColdCard | Format::None
                }
            )
        {
            return Ok(None);
        }
        Ok(Some(match save {
            Save::WalletDescriptor => self.wallet_file(),
            // the current account (`self.account` of the app)
            Save::Account { format } => self.account_file(format, self.int_var("account"))?,
            Save::Accounts {
                format: Format::SpecterDiy,
            } => self.accounts_file(Format::SpecterDiy)?,
            // the account of this file: the loop of the legacy is at the `which`-th of the
            // range, the smaller first
            Save::Accounts { format } => match self.account_at(which) {
                Some(account) => self.account_file(format, account)?,
                None => return Ok(None),
            },
            Save::SingleKey => self.single_key_file()?,
            Save::Bip85Mnemonic => self.bip85_mnemonic_file()?,
            Save::Bip85Data => self.bip85_data_file(screen)?,
            Save::Mnemonic => {
                // `fname = "%s.txt" % self.mnemonic.split()[0]`
                let words = self.mnemonic_words()?;
                let first = words.split_whitespace().next().ok_or_else(not_loaded)?;
                format!("{first}.txt")
            }
        }))
    }

    /// What the wallet answers for a file ([`Saved`]), or the line of the legacy for an
    /// error it did not expect: the wallet answers the host `error: …` with the message
    /// alone, and the device shows it under the alert of an unknown error (`raised`).
    fn saved(&self, what: Saved<'_>, network: &str) -> Result<String, String> {
        self.crypto.saved(what, network).map_err(raised)
    }

    /// The content of the file at `which` among those of the save, from the wallet
    /// ([`Saved`]) or from what the screen shows.
    fn content_of(&mut self, save: Save, which: usize, screen: &str) -> Result<String, String> {
        let network = self.str_var("network");
        // What the legacy refuses, the model refuses, with the line of the legacy, and
        // nothing is written. A number is never cut to what fits: an index of 2^32+1 was
        // derived as the index 1 and written under the name of 2^32+1.
        match save {
            Save::WalletDescriptor => {
                let wallet = self.str_var("wallet.name");
                self.saved(Saved::WalletDescriptor { wallet: &wallet }, &network)
            }
            Save::Account { format } => self.saved(
                Saved::AccountKeys {
                    format: format.asked(),
                    account: account_number(self.int_var("account"))?,
                },
                &network,
            ),
            // one file per account, or every account of the range appended to one file
            // (`for account in range(...)`, src/apps/xpubs/xpubs.py:186-188, :197-199)
            Save::Accounts { format } => {
                if format == Format::SpecterDiy {
                    let (from, to) = self.range();
                    // the last account was refused before the first file was asked of the
                    // card (`card_write`); the first is not above it
                    let mut text = String::new();
                    for account in from..=to {
                        text.push_str(&self.saved(
                            Saved::AccountKeys {
                                format: "specter-diy",
                                account: account_number(account)?,
                            },
                            &network,
                        )?);
                        // The legacy writes its lines to the card until the card is full and
                        // leaves the file cut. The file is made whole here before the card is
                        // asked for it, so a range too large for one file of this device is
                        // refused as a card without room: nothing is written, and the error is
                        // the one the legacy shows when the card is full
                        if text.len() > ONE_FILE {
                            return Err(Self::card_failed(save, &StorageError::NoRoom));
                        }
                    }
                    Ok(text)
                } else {
                    let account = self
                        .account_at(which)
                        .ok_or_else(|| Self::card_failed(save, &StorageError::NotFound))?;
                    self.saved(
                        Saved::AccountKeys {
                            format: "ckcc",
                            account: account_number(account)?,
                        },
                        &network,
                    )
                }
            }
            // the key as its screen shows it: the text of the message is what is saved
            // (`self.message.get_text()`, src/apps/xpubs/screens.py:56-61): the origin and
            // the key, as the wallet composes them for the screen of the legacy
            Save::SingleKey => {
                let derivation = template(&self.str_var("derivation"), &self.vars, &self.spec);
                self.saved(
                    Saved::SingleKey {
                        derivation: derivation.trim_end_matches('/'),
                    },
                    &network,
                )
            }
            Save::Bip85Mnemonic => self.saved(
                Saved::Bip85Mnemonic {
                    words: self.int_var("n") as usize,
                    index: bip85_index(self.int_var("index"))?,
                },
                &network,
            ),
            Save::Bip85Data => {
                let index = bip85_index(self.int_var("index"))?;
                match screen {
                    "bip85.wif" => self.saved(Saved::Bip85Wif { index }, &network),
                    "bip85.xprv" => self.saved(Saved::Bip85Xprv { index }, &network),
                    _ => self.saved(
                        Saved::Bip85Entropy {
                            bytes: bip85_bytes(self.int_var("bytes"))? as usize,
                            index,
                        },
                        &network,
                    ),
                }
            }
            // the words are the device's own: nothing to refuse
            Save::Mnemonic => self.mnemonic_words(),
        }
    }

    /// The line of the legacy for a save that did not reach the card.
    pub(crate) fn card_failed(save: Save, failed: &StorageError) -> String {
        match failed {
            StorageError::Absent => save.absent().to_string(),
            // the mount, the open or the write of a card that is there raises in the
            // legacy, and its alert is the one for an error it did not expect: the model
            // writes the exception as it writes an unknown one
            other => format!("Unknown error: {other}"),
        }
    }

    /// What a row does to the card.
    ///
    /// A row that saves writes its files, each asked of the card under the name the
    /// legacy gives it; one that is there already stops the save on the prompt of the
    /// legacy, after `file` says which. A row that answers such a prompt writes what was
    /// asked of, or leaves it as it is and goes on with the rest of the range, as the
    /// legacy does (`if not confirm: return`, src/apps/xpubs/xpubs.py:183-184, :156-157).
    /// `Ok(None)` when the row goes where it says. `Err` is the line of the legacy for a
    /// save that failed: nothing further is written and no success is shown. In a range of
    /// Cold Card the question comes back for the next file that is there already: then the
    /// row is answered with the prompt again, and the row goes where it says only when every
    /// file is written or left.
    pub(crate) fn card_step(&mut self, row: &Transition) -> Result<Option<Gone>, String> {
        if PROMPTS.contains(&row.from.as_str()) {
            // what the prompt that is up asked is the model's: one prompt serving several
            // saves. Nothing (a model set on the prompt by hand): nothing is written, and
            // the row goes where it says
            let Some((save, asked)) = self.card_ask.take() else {
                return Ok(None);
            };
            let confirm = row.arg.as_deref() == Some("Confirm");
            let (first, confirmed) = match (save, confirm) {
                // a cancel in a range of Cold Card leaves that file; the loop goes on
                (
                    Save::Accounts {
                        format: Format::ColdCard | Format::None,
                    },
                    false,
                ) => (asked + 1, None),
                (_, true) => (asked, Some(asked)),
                // every other save is one file, or one for the range: the user backed out
                _ => return Ok(None),
            };
            return self.card_write(save, first, confirmed, "");
        }
        let to = row.to.as_deref().unwrap_or("");
        let Some(save) = Save::of(row, &self.str_var("xpubs.export")) else {
            // a row that ends on a save the model knows no file for would be a success
            // said for nothing written: the error of the legacy instead
            return if SAVED.contains(&to) {
                Err(not_a_save())
            } else {
                Ok(None)
            };
        };
        self.card_write(save, 0, None, &row.from)
    }

    /// The files from `first` on, each named as it is come to ([`Self::file_at`]). The one at
    /// `confirmed` is written without a question, because the user said so; any other that
    /// is on the card already is asked of the user, and the save stops there. `screen` is
    /// the state the save began on. `Ok(None)` when every file is written.
    fn card_write(
        &mut self,
        save: Save,
        first: usize,
        confirmed: Option<usize>,
        screen: &str,
    ) -> Result<Option<Gone>, String> {
        let mut which = first;
        // a range is refused whole before its first file is asked of the card, as the
        // legacy refuses it (src/apps/xpubs/xpubs.py:172-173): its last account is the
        // larger of the two (:170-171)
        if let Save::Accounts { .. } = save {
            account_number(self.range().1)?;
        }
        while let Some(name) = self.file_at(save, which, screen).map_err(raised)? {
            // the end of the loop is the model's own too ([`FILES_OF_ONE_SAVE`])
            if which >= FILES_OF_ONE_SAVE {
                return Err(Self::card_failed(save, &StorageError::NoRoom));
            }
            // a file that is there already is asked about where the legacy asks
            // ("File %s already exists on the SD card. Overwrite?"), and replaced without a
            // word where it does not
            let there = if save.prompt().is_some() {
                self.storage
                    .exists(&name)
                    .map_err(|failed| Self::card_failed(save, &failed))?
            } else {
                false
            };
            if there && confirmed != Some(which) {
                self.set("file", Var::Str(name));
                self.card_ask = Some((save, which));
                let state = save.prompt().expect("a save that asks has a prompt");
                return Ok(Some(Gone::Prompt {
                    state: state.to_string(),
                }));
            }
            let content = self.content_of(save, which, screen)?;
            self.storage
                .write(&name, content.as_bytes())
                .map_err(|failed| Self::card_failed(save, &failed))?;
            // the alert of the legacy names the file
            self.set("file", Var::Str(name.clone()));
            if save == Save::Mnemonic {
                // "You mnemonic is saved in plaintext to\n\n<first word>.txt" (ram.py:409)
                let first = name.trim_end_matches(".txt").to_string();
                self.set("first word", Var::Str(first));
            }
            which += 1;
        }
        self.card_ask = None;
        Ok(None)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The lines of the legacy for a save that does not reach the card, one per save and
    /// per failure: what the app raises, or the error it did not expect.
    #[test]
    fn the_errors_are_the_legacy_s_lines() {
        // what the apps raise before they write
        assert_eq!(
            Save::WalletDescriptor.absent(),
            "Wallet error: SD card is not present"
        );
        assert_eq!(
            Save::Account {
                format: Format::SpecterDiy
            }
            .absent(),
            "Application error: Please insert SD card"
        );
        assert_eq!(
            Save::Mnemonic.absent(),
            "Keystore error: SD card is not present"
        );
        // a range in the format of Cold Card is saved account by account through the
        // save of one account, which checks (src/apps/xpubs/xpubs.py:150-151, :196-199)
        for save in [
            Save::Accounts {
                format: Format::ColdCard,
            },
            Save::Accounts {
                format: Format::None,
            },
        ] {
            assert_eq!(
                save.absent(),
                "Application error: Please insert SD card",
                "{save:?}"
            );
        }
        // where no app checks, the mount raises, and the legacy shows an error it did
        // not expect: the one file of a range in the format of Specter-DIY among them
        for save in [
            Save::Accounts {
                format: Format::SpecterDiy,
            },
            Save::SingleKey,
            Save::Bip85Mnemonic,
            Save::Bip85Data,
        ] {
            assert_eq!(
                save.absent(),
                "Unknown error: SD card is not present",
                "{save:?}"
            );
        }
        // what the apps refuse before they write
        assert_eq!(
            account_too_large(),
            "Application error: Account number too large"
        );
        assert_eq!(
            index_too_large(),
            "Unknown error: ValueError: Path elements must be less than 2^31"
        );
        assert_eq!(
            bytes_outside(),
            "Application error: Only 16-64 bytes can be generated with BIP-85"
        );
        // every other failure of the card is an error the legacy did not expect, and it
        // says what the card said
        for (failed, said) in [
            (
                StorageError::Corrupt,
                "the card is present and cannot be used",
            ),
            (StorageError::NoRoom, "the card is full"),
            (StorageError::NotFound, "the card is missing the file"),
            (StorageError::Busy, "the card is in use"),
            (StorageError::CannotErase, "the card cannot be erased"),
        ] {
            assert_eq!(
                Model::card_failed(Save::WalletDescriptor, &failed),
                format!("Unknown error: {said}")
            );
        }
        assert_eq!(
            Model::card_failed(Save::SingleKey, &StorageError::Absent),
            "Unknown error: SD card is not present",
            "an absent card is not a failure of the device: it is the absence"
        );
        assert_eq!(
            Model::card_failed(
                Save::Account {
                    format: Format::ColdCard
                },
                &StorageError::Absent
            ),
            "Application error: Please insert SD card"
        );
    }

    /// What the wallet answers becomes the line the device shows: the line of the USB host
    /// carries only the message, and a message with no class is an error the legacy did not
    /// expect.
    #[test]
    fn what_the_wallet_answers_is_shown_as_the_legacy_would() {
        assert_eq!(
            raised(String::from("error: Device is locked")),
            "Unknown error: Device is locked"
        );
        assert_eq!(
            raised(String::from("error: Wallet error: no such wallet")),
            "Wallet error: no such wallet"
        );
        assert_eq!(raised(String::from("made up")), "Unknown error: made up");
        assert_eq!(
            raised(not_loaded()),
            "Keystore error: Recovery phrase is not loaded"
        );
        assert_eq!(
            not_a_save(),
            "Unknown error: the port makes no file for this save"
        );
    }

    /// A guard reads the two flags of the card however the compiler wrote its name.
    #[test]
    fn a_guard_is_read_for_the_flags_of_the_card() {
        let flag = serde_json::json!(["not", ["var", "sd_absent"]]);
        assert!(reads(&flag, "sd_absent") && !reads(&flag, "file_exists"));
        let both = serde_json::json!([
            "and",
            ["flag", "sd_absent"],
            ["not", ["var", "file_exists"]]
        ]);
        assert!(reads(&both, "sd_absent") && reads(&both, "file_exists"));
        let other = serde_json::json!(["==", ["var", "xpubs.export"], ["lit", "range"]]);
        assert!(!reads(&other, "sd_absent") && !reads(&other, "file_exists"));
        // the comparison's operator is no flag
        let lit = serde_json::json!(["==", ["var", "format"], ["lit", "sd_absent"]]);
        assert!(!reads(&lit, "sd_absent"));
    }
}
