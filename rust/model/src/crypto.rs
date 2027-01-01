//! The wallet behind the device: what the model asks for when a key is needed.
//!
//! The model is navigation. It knows the screens a request of the host goes through and
//! the answers the spec records; it holds no key and derives nothing. Everything a key
//! is needed for goes through [`Crypto`], so the same model runs twice: on the simulator
//! and in the story tests, with the recorded answers of the spec ([`VectorCrypto`]), and
//! on a device, with a wallet crate behind the same calls.
//!
//! The methods that answer the host answer with the line the device gives it: `Ok` is
//! the answer, `Err` the `error: …` line. Nothing falls back to a default: a wallet that
//! cannot answer says so.

use alloc::collections::BTreeMap;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use crate::{Spec, Val};

/// What `prompt.signmessage` shows of a request: the path of the key as the title names
/// it, and the message as the legacy shows it, whole: under `Message:` between two
/// rules, or `Hex message:` with its hex (src/apps/signmessage/signmessage.py:62-68).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ShownMessage {
    /// The path of the key: `m/84h/1h/0h/0/0`.
    pub path: String,
    /// The message as the screen shows it.
    pub message: String,
}

/// What the screen of a wallet's address shows: the wallet the address is of, its
/// place in it, the address, and what the device says of the wallet.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ShownAddress {
    /// The wallet that owns the address, as the device lists it.
    pub wallet: String,
    /// The index of the address in its branch.
    pub index: u32,
    /// The branch of the wallet the address is in: 0 is receiving, 1 is change.
    pub branch: u32,
    /// The address. Empty where the wallet knows none (the recorded answers): the screen
    /// keeps what it showed.
    pub address: String,
    /// One line on the wallet's policy, as the legacy `Wallet.policy` writes it.
    pub policy: String,
}

/// What the app "Deterministic derivation (BIP-85)" derives from the key of the device
/// (src/apps/bip85.py): the entry its menu gives and the index the user typed.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Bip85 {
    /// A mnemonic of 12, 18 or 24 words (:107-109).
    Mnemonic(usize),
    /// A private key as WIF text (:146).
    Wif,
    /// A master private key, base58 (:150).
    Xprv,
    /// So many bytes of entropy, 16 to 64, as lowercase hex (:167-168).
    Hex(usize),
}

impl Bip85 {
    /// The name of the derivation, as the journal prints it.
    pub fn name(self) -> &'static str {
        match self {
            Bip85::Mnemonic(_) => "mnemonic",
            Bip85::Wif => "wif",
            Bip85::Xprv => "xprv",
            Bip85::Hex(_) => "entropy",
        }
    }
}

/// The form of the code of the recovery phrase, as the menu "Select encoding format" offers
/// it (src/keystore/ram.py:379).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SeedQr {
    /// SeedQR (digits): four digits per word.
    Digits,
    /// Compact SeedQR (binary): the entropy itself, which is not text.
    Compact,
    /// Plaintext: the words.
    Plaintext,
}

impl SeedQr {
    /// The name of the form, as the journal prints it.
    pub fn name(self) -> &'static str {
        match self {
            SeedQr::Digits => "digits",
            SeedQr::Compact => "compact",
            SeedQr::Plaintext => "plaintext",
        }
    }
}

/// What the screen of a master public key shows and encodes (`show_xpub`,
/// src/apps/xpubs/xpubs.py:280-296; `XPubScreen`, src/apps/xpubs/screens.py:8-27): the
/// account key in its canonical form, the same key in the SLIP-132 form its path calls for,
/// and the origin that goes before it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ShownXpub {
    /// The account public key with the `xpub` version of the network.
    pub canonical: String,
    /// The same key with the SLIP-132 version of its account type; nothing where the path
    /// has none (taproot, the BIP-44 account), and the legacy draws no switch for it.
    pub slip132: String,
    /// `[fingerprint/84h/1h/0h]`: the key origin the device reports.
    pub origin: String,
}

/// Why an answer of the device was a stand-in: what it is made of, when nothing computed it.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum FallbackKind {
    /// An answer the spec or the tests record: the `example.response` of a command, the
    /// PSBT of the `sign` example, the words of the test mnemonic.
    Recorded,
    /// A string of the shape of the answer, made up: the signature, the master blinding key.
    Shaped,
    /// Nothing is known: the screen keeps what its tables write, or shows a placeholder.
    Placeholder,
    /// A rule of the tables answers in place of the request: `success` for a command the
    /// spec gives no example for, a path looked for in a descriptor, words counted.
    Rule,
}

impl FallbackKind {
    /// The name of the kind, as the journal prints it.
    pub fn name(self) -> &'static str {
        match self {
            FallbackKind::Recorded => "recorded",
            FallbackKind::Shaped => "shaped",
            FallbackKind::Placeholder => "placeholder",
            FallbackKind::Rule => "rule",
        }
    }
}

/// One line of the journal of the stand-ins (IMP-002): an answer the device gave that
/// nothing computed.
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Fallback {
    /// Why it is a stand-in.
    pub kind: FallbackKind,
    /// The call of the wallet that was asked: `answer`, `sign_message`, `phrase`, ...
    pub asked: &'static str,
    /// What was asked for: the command of the host, the wallet of an address.
    pub what: String,
}

/// A request to verify an address, as the legacy reads it before it looks for a wallet
/// (`VERIFY_ADDRESS` of the wallets app): the address, and the index in the wallet the
/// request names, as `%d` would write it; `None` when it names none. `Err` is the line
/// the legacy answers, and no screen opens: the lines are the ones of its simulator,
/// which repeats the message of an exception it does not know after `Unknown error`.
pub fn read_verify_address(request: &str) -> Result<(String, Option<String>), String> {
    // the legacy steps over a leading `bitcoin:` or `BITCOIN:`, then drops every `bitcoin:` left
    let data = match request.get(..8) {
        Some("bitcoin:") | Some("BITCOIN:") => &request[8..],
        _ => request,
    };
    let data = data.replace("bitcoin:", "");
    if !data.contains("index=") || !data.contains('?') {
        return Err(String::from(
            "error: Can't verify address with unknown index",
        ));
    }
    let parts: Vec<&str> = data.split('?').collect();
    if parts.len() != 2 {
        // `split` of the legacy asks two values of what it splits, and raises where there
        // are more: an exception its wallets app does not plan
        return Err(unknown());
    }
    // the first argument called `index` says the index
    let mut index = None;
    for arg in parts[1].split('&') {
        if let Some(digits) = arg.strip_prefix("index=") {
            index = Some(python_int(digits)?);
            break;
        }
    }
    Ok((String::from(parts[0]), index))
}

/// A text as MicroPython prints it (`mp_str_print_quoted`, measured on its simulator):
/// between single quotes, or between double quotes when it has a single quote and no
/// double one; a quote of its own kind, a backslash, a line break, a return and a tab as
/// the escapes of Python write them (`\'`, `\\`, `\n`, `\r`, `\t`), and every other byte
/// outside the printable ASCII as `\xNN`.
pub fn python_quoted(bytes: &[u8]) -> String {
    let quote = if bytes.contains(&b'\'') && !bytes.contains(&b'"') {
        '"'
    } else {
        '\''
    };
    let mut out = String::new();
    out.push(quote);
    for byte in bytes {
        match *byte {
            b'\n' => out.push_str("\\n"),
            b'\r' => out.push_str("\\r"),
            b'\t' => out.push_str("\\t"),
            b'\\' => out.push_str("\\\\"),
            0x20..=0x7e => {
                if *byte == quote as u8 {
                    out.push('\\');
                }
                out.push(*byte as char);
            }
            _ => out.push_str(&format!("\\x{byte:02x}")),
        }
    }
    out.push(quote);
    out
}

/// A text as MicroPython prints the bytes of it (`%r` of the legacy's `HostError`):
/// `b'...'` around what [`python_quoted`] writes of its first hundred bytes.
pub fn python_bytes(text: &str) -> String {
    let bytes = text.as_bytes();
    format!("b{}", python_quoted(&bytes[..bytes.len().min(100)]))
}

/// An integer as MicroPython's `int()` reads the index of a request to verify an
/// address (`int(arg[6:])` of the legacy's wallets app, measured on its simulator): the
/// whitespace of ASCII before it, a sign, digits, the whitespace of ASCII after them.
/// Answered as `%d` writes the number back: no sign in front of a positive one, no
/// zeros in front. The number stays text: Python's integers have no end, and the legacy
/// prints the number it was given however large it is. What does not read so is
/// [`unknown`], the line of the device for the `ValueError` its `int()` raises. Underscores
/// anywhere, and a `0x`, `0b` or `0o` prefix, that its `int()` reads are not read here (the
/// ledger of the wallet crate, entry 14).
fn python_int(text: &str) -> Result<String, String> {
    let text = text.trim_start_matches(is_space);
    let (negative, rest) = match text.as_bytes().first() {
        Some(b'-') => (true, &text[1..]),
        Some(b'+') => (false, &text[1..]),
        _ => (false, text),
    };
    let digits = rest.trim_end_matches(is_space);
    if digits.is_empty() || !digits.bytes().all(|byte| byte.is_ascii_digit()) {
        return Err(unknown());
    }
    let digits = digits.trim_start_matches('0');
    if digits.is_empty() {
        return Ok(String::from("0"));
    }
    let mut number = String::new();
    if negative {
        number.push('-');
    }
    number.push_str(digits);
    Ok(number)
}

/// The line of the device for an exception its wallets app does not plan
/// (src/hosts/usb.py:176-178). The simulator of the legacy answers the text of the
/// exception after the two words (`usb.py:174-175`), where the stories were recorded; the
/// port answers as the device does (#479).
fn unknown() -> String {
    String::from("error: Unknown error")
}

/// The whitespace MicroPython steps over in the text it reads a number from, and the
/// one its `str.strip()` takes off the ends of a text: that of ASCII (a no-break space
/// is not one, measured).
pub(crate) fn is_space(c: char) -> bool {
    matches!(c, ' ' | '\t' | '\n' | '\r' | '\x0b' | '\x0c')
}

/// What the device read in the PSBT the host sent: what the screens before the
/// signature show.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Review {
    /// Inputs of the transaction.
    pub inputs: usize,
    /// Inputs that already carry a final scriptSig or witness.
    pub signed: usize,
    /// The text under "Inputs:" of the transaction screen: per wallet an amount with
    /// its unit, then `from "<wallet>"`, one per line.
    pub summary: String,
    /// The lines of the first page of the transaction screen: where the coins go,
    /// then the fee.
    pub page: Vec<String>,
    /// The lines of the second page: the inputs.
    pub page2: Vec<String>,
    /// The warnings of the transaction, one per line, as the legacy `add_warnings` makes
    /// them: the pages start with them under a line "WARNING!".
    pub warnings: Vec<String>,
    /// An input carries a sighash type other than the default.
    pub custom_sighash: bool,
    /// Every input carries one, so "only sign ALL" has nothing left to sign.
    pub only_custom_sighash: bool,
    /// The inputs with their sighash types, one per line, for the prompt.
    pub sighash_list: String,
    /// An input belongs to no wallet of the device.
    pub unknown_wallet: bool,
    /// The transaction, by the digest of the bytes the wallet read and will sign (SHA-256
    /// of them): what the confirmation of the user names ([`Crypto::sign`]).
    pub digest: [u8; 32],
}

impl Review {
    /// What was read, as the guard flags of the `tx.sign` pipeline and of its screens
    /// name it.
    pub fn flags(&self) -> BTreeMap<String, Val> {
        let mut flags = BTreeMap::new();
        if self.custom_sighash {
            flags.insert("custom sighash flags present".into(), Val::Bool(true));
            if !self.only_custom_sighash {
                flags.insert("some inputs default".into(), Val::Bool(true));
            }
        }
        if self.unknown_wallet {
            flags.insert(
                "an input belongs to no imported wallet".into(),
                Val::Bool(true),
            );
        }
        flags
    }
}

/// The mark of a line of the pages of a [`Review`] that the legacy draws in its warning
/// style: the LVGL warning symbol (`lv.SYMBOL.WARNING`, the icon of a prompt that warns,
/// prompt.py:34), which no font outside LVGL has. The view model drops the mark and keeps
/// the colour of the warning (common.py:118-120).
pub const WARNED: &str = "\u{F071}";

/// What the host is answered where the signing path finds no confirmation to sign for:
/// none was given at the confirmation of the transaction, or it was voided since (a lock,
/// the end of the request).
pub const UNCONFIRMED: &str = "unconfirmed: the transaction was not confirmed on the device";

/// What the host is answered where the confirmation names a transaction other than the
/// one the wallet holds for the signature.
pub const ANOTHER_TRANSACTION: &str = "unconfirmed: the confirmation names another transaction";

/// What the user decided on the prompt about sighash flags, for the signature that
/// follows it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Sighash {
    /// Every input of the wallet is signed with the sighash type it carries: the user
    /// went on anyway, or there was nothing to ask.
    Provided,
    /// Only the inputs of the default type are signed ("Only sign ALL"); the others are
    /// left as they are.
    DefaultOnly,
}

/// A file the legacy saves to the card, of those whose content the wallet makes. The
/// model names the file and writes it through [`crate::Storage`]; the wallet gives the
/// bytes (`Crypto::saved`). The variants are the saves of the legacy, each cited where
/// its content is made.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Saved<'a> {
    /// The descriptor file of a wallet: the descriptor of its first branch with the
    /// checksum the legacy adds, and the name of the wallet
    /// (`src/apps/wallets/wallet.py:75-84`).
    WalletDescriptor { wallet: &'a str },
    /// Every key of one account, in the format of Specter-DIY (`specter-diy`) or in the
    /// generic JSON of Cold Card (`ckcc`) (`_dump_account`,
    /// `src/apps/xpubs/xpubs.py:208-255`).
    AccountKeys { format: &'a str, account: u32 },
    /// A mnemonic of BIP-85, of 12, 18 or 24 words (`src/apps/bip85.py:107-109`).
    Bip85Mnemonic { words: usize, index: u32 },
    /// A private key of BIP-85 (`src/apps/bip85.py:144-147`).
    Bip85Wif { index: u32 },
    /// A master private key of BIP-85 (`src/apps/bip85.py:148-151`).
    Bip85Xprv { index: u32 },
    /// Entropy of BIP-85, in lowercase hex (`src/apps/bip85.py:152-169`).
    Bip85Entropy { bytes: usize, index: u32 },
    /// One key as its screen shows it: the origin `[fingerprint/path]`, then the key in
    /// the version of its account type where SLIP-132 has one, else in the plain version
    /// (`XPubScreen.__init__`, src/apps/xpubs/screens.py:19-24; `show_xpub`,
    /// src/apps/xpubs/xpubs.py:284-297). `derivation` is the path without a trailing slash.
    SingleKey { derivation: &'a str },
}

impl Saved<'_> {
    /// What was asked for, as the journal names it.
    pub fn asked(self) -> &'static str {
        match self {
            Saved::WalletDescriptor { .. } => "wallet descriptor",
            Saved::AccountKeys { .. } => "account keys",
            Saved::Bip85Mnemonic { .. } => "bip85 mnemonic",
            Saved::Bip85Wif { .. } => "bip85 wif",
            Saved::Bip85Xprv { .. } => "bip85 xprv",
            Saved::Bip85Entropy { .. } => "bip85 entropy",
            Saved::SingleKey { .. } => "one key",
        }
    }
}

/// The result of verifying a PIN against a hardware-backed keystore ([`Crypto::verify_pin`]).
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum PinOutcome {
    /// PIN accepted; `loaded` is true when a seed is present and its key is loaded.
    Verified { loaded: bool },
    /// Wrong PIN; `tries_left` remaining before the card blocks the PIN (`0` means blocked).
    Wrong { tries_left: u8 },
    /// A card, channel, or identity error (card absent, wrong card, invalid PIN length,
    /// transport failure): not a wrong PIN and not a wipe.
    Error(String),
}

/// The wallet behind the device.
///
/// A `Send` wallet: the simulator shares one model between its threads. The methods
/// that answer the host answer with the line the device gives it: `Ok` is the answer,
/// `Err` the `error: …` line.
pub trait Crypto: Send {
    /// A command of the host that needs the key and shows no screen: `fingerprint`,
    /// `xpub <path>`, and every command of the spec's command table. `args` is the
    /// request without its command word; `network` is the network the device is on.
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String>;
    /// A signature over a message, base64, after the `prompt.signmessage` screen:
    /// `request` is what follows the command word (the derivation path, the message).
    fn sign_message(&self, request: &str, network: &str) -> Result<String, String>;
    /// What the prompt of a message signature shows, read from the request before the
    /// screen opens: the user signs what the screen shows. `request` is what follows the
    /// command word. A request the wallet cannot read is an `Err`, and no screen opens.
    /// The template of the state is `{{message}}` alone, so this is the whole text of
    /// the prompt.
    fn show_message(&self, request: &str, network: &str) -> Result<ShownMessage, String>;
    /// The screen of one of the wallets' addresses: the wallet `wallet` at `index` of
    /// `branch`, on the network. `Ok(None)` where the wallet knows nothing of the place:
    /// the screen keeps what its tables write. An empty `address` is no address, and the
    /// screen keeps the one it showed, while the policy is said all the same (the
    /// recorded answers). `Err` where the wallet refuses the place (a wallet the device
    /// does not have, a branch or an index it cannot derive): the line is what the legacy
    /// answers, and the screen shows no address.
    fn wallet_address(
        &self,
        wallet: &str,
        index: u32,
        branch: u32,
        network: &str,
    ) -> Result<Option<ShownAddress>, String>;
    /// A request of the host that shows an address: `showaddr <script type> <path>[,<path>...]`
    /// (`command` is `showaddr`, `args` what follows the word) or a request to verify an
    /// address (`verify_address`, `args` the whole request). The legacy finds the wallet
    /// that owns the address before any screen opens, and refuses without one: an `Err`
    /// is the line it answers, and no screen opens. `Ok(None)` where nothing is known of
    /// addresses, but the legacy would not refuse either.
    fn show_address(
        &self,
        command: &str,
        args: &str,
        network: &str,
    ) -> Result<Option<ShownAddress>, String>;
    /// The master blinding key as a WIF, after the `prompt.slip77` screen.
    fn slip77(&self) -> Result<String, String>;
    /// Reads the wallet descriptor the host wants to add, before anything is shown:
    /// `Ok(true)` when one of its keys is the device's. A descriptor the device
    /// refuses (it cannot be read, it is already there, its keys are of another
    /// network) is an `Err`.
    fn check_wallet(&self, name: &str, descriptor: &str) -> Result<bool, String>;
    /// The line of policy the screen that asks to confirm a wallet shows for the wallet
    /// the host wants to add (`ConfirmWalletScreen(w.name, w.full_policy, …)`,
    /// src/apps/wallets/manager.py:681): asked of the wallet that was asked about, after
    /// [`check_wallet`](Self::check_wallet) took the descriptor. `Ok(None)` where the
    /// wallet knows nothing of the policy and would not refuse either: the screen keeps
    /// what its variable holds.
    fn wallet_policy(&self, _descriptor: &str) -> Result<Option<String>, String> {
        Ok(None)
    }
    fn device_wallet_descriptor(
        &self,
        _wallet_type: &str,
        _derivation: &str,
        _network: &str,
    ) -> Result<Option<String>, String> {
        Ok(None)
    }
    /// The user confirmed adding a wallet. An empty descriptor is a wallet made on the
    /// device from its own key.
    fn add_wallet(&mut self, name: &str, descriptor: &str) -> Result<(), String>;
    /// A wallet of the device was renamed. Nothing is done while the device is locked.
    fn rename_wallet(&mut self, from: &str, to: &str);
    /// A wallet was deleted on the device. Nothing is done while the device is locked.
    fn remove_wallet(&mut self, name: &str);
    /// The user asked for a fresh key ("Generate new key") of `words` words: the wallet
    /// makes one and answers with the words to show the user, or with none where the
    /// screen shows the recorded ones. The words shown become the key of the device
    /// with [`load_mnemonic`](Self::load_mnemonic) when the user is done.
    fn generate(&mut self, words: usize) -> Result<String, String>;
    /// The recovery phrase of the key of the device, for the screen that exports it.
    /// Answered with the words, or with none where the screen shows the recorded ones.
    /// Asked first where the way to the export begins: a wallet that cannot give the
    /// phrase answers `Err`, and the way is refused before a PIN is asked for. Asked again
    /// each time the export is drawn, when `Err` shows no words rather than other ones.
    fn phrase(&self) -> Result<String, String>;
    /// The words of a mnemonic reached the device, typed by the user or sent by the
    /// host: the key of the device from now on, and its wallets are the default one.
    /// Words the device cannot make a key of are an `Err`, and nothing changes. A key
    /// that is loaded ends a lock.
    fn load_mnemonic(&mut self, words: &str) -> Result<(), String>;
    /// A passphrase was entered in the settings: the key of the device is derived again
    /// from its words with it, as the legacy does (`set_mnemonic(password=pwd)`,
    /// src/specter.py:419-424), and is that key until another one is loaded. The wallet
    /// keeps no passphrase. Says whether the key is another one than it was: then the wallets
    /// are the default one. A device without a key, or that the user locked: an `Err`.
    fn set_passphrase(&mut self, passphrase: &str) -> Result<bool, String>;
    /// Whether words make a key, as the legacy's `bip39.mnemonic_is_valid` says before it
    /// shows a prompt for them, or answers a request no app knows. Nothing is loaded.
    fn mnemonic_is_valid(&self, words: &str) -> bool;
    /// The key the wallet kept for the device is loaded instead: `storage` (a file of
    /// the SD card) or `card`. A key that is not there, or cannot be read, is an `Err`.
    fn load_kept(&mut self, from: &str) -> Result<(), String>;
    /// The key is gone, as after a wipe: with every wallet, every request read and a
    /// lock ended.
    fn unload(&mut self);
    /// The user locked the device. The key stays where the wallet keeps it, and nothing
    /// is answered, shown or derived for it until `unlock`, `unload` or another key is
    /// loaded: every request is an `Err` with the line of the legacy for a locked keystore.
    fn lock(&mut self);
    /// The PIN was entered again after `lock`: the key is back.
    fn unlock(&mut self);
    /// Whether the device is locked. The model asks before it opens a screen or answers
    /// a request of the host by itself, where the wallet is not asked: a locked device
    /// shows nothing of the host and answers it with the line of the legacy's apps.
    fn is_locked(&self) -> bool;
    /// Reads the PSBT the host sent, base64, for the screens before the signature.
    /// A request the device refuses to sign is an `Err` here, and nothing is shown.
    fn review(&mut self, psbt: &str, network: &str) -> Result<Review, String>;
    /// Signs what was read, after the user confirmed: the PSBT with the signatures,
    /// base64. `sighash` is what the user chose on the prompt about sighash flags.
    /// `confirmed` is the digest of the transaction the user confirmed at its review
    /// ([`Review::digest`]): what was read is signed where it is that transaction, and
    /// nothing is where it is another ([`ANOTHER_TRANSACTION`]) or nothing was read.
    fn sign(&mut self, sighash: Sighash, confirmed: [u8; 32]) -> Result<String, String>;
    /// The whole of a file the legacy saves to the card ([`Saved`]), on the network
    /// `network` names. Nothing is written here: the model writes what this answers
    /// through [`crate::Storage`]. A wallet that cannot make the file says so: `Err` is
    /// the line of the legacy for it, and no file is written and no success shown.
    fn saved(&self, what: Saved<'_>, network: &str) -> Result<String, String> {
        let _ = network;
        Err(format!(
            "error: Unknown error: the wallet makes no {}",
            what.asked()
        ))
    }
    /// The answers so far that nothing computed, one line each (see [`Fallback`]); empty
    /// behind a wallet. `std` only: a device does not carry the journal.
    #[cfg(feature = "std")]
    fn fallbacks(&self) -> Vec<Fallback> {
        Vec::new()
    }
    /// How many answers so far nothing computed.
    #[cfg(feature = "std")]
    fn fallback_count(&self) -> usize {
        0
    }
    /// The recovery phrase of the device in the form its code takes (`show_mnemonic`,
    /// src/keystore/ram.py:386-396): what the screen shows under the code, and the bytes of
    /// the code, which are not text in the compact form. `Ok(None)` only where nothing is
    /// known of a key and the flows hold what the legacy shows for the test mnemonic (the
    /// recorded answers): the screen shows that. A device without a key, or that the user
    /// locked: an `Err`, and the screen shows nothing. A wallet that does not answer this
    /// does not get the stand-in: `Err`.
    fn seed_qr(&self, _form: SeedQr) -> Result<Option<(String, Vec<u8>)>, String> {
        Err(String::from("not in this build"))
    }
    /// What the app of BIP-85 derives from the key of the device at `index`
    /// (src/apps/bip85.py:106-116, :144-174): the text the screen shows and encodes.
    /// `Ok(None)` only from the recorded answers, where the flows hold what the legacy
    /// derives from the test mnemonic. A device without a key, or that the user locked: an
    /// `Err`, and the screen shows nothing. A wallet that does not answer this does not get
    /// the stand-in: `Err`.
    fn bip85(&self, _what: Bip85, _index: u32) -> Result<Option<String>, String> {
        Err(String::from("not in this build"))
    }
    /// The export of a wallet as the legacy encodes it (`export_menu`,
    /// src/apps/wallets/wallet.py:78-87): `json.dumps` of the descriptor of the first
    /// branch with its checksum, then the label. `Ok(None)` only from the recorded answers,
    /// where the flows hold what the legacy encodes for the Default wallet on regtest. A
    /// wallet the device does not have is an `Err`; a wallet that does not answer this does
    /// not get the stand-in.
    fn wallet_export(&self, _wallet: &str) -> Result<Option<String>, String> {
        Err(String::from("not in this build"))
    }
    /// What the screen of a master public key shows for a derivation, with the fingerprint
    /// of the device in its origin (`show_xpub`, src/apps/xpubs/xpubs.py:280-296).
    /// `Ok(None)` only from the recorded answers. A derivation the wallet refuses is an
    /// `Err`, and the screen shows no key.
    fn xpub_export(&self, _derivation: &str, _network: &str) -> Result<Option<ShownXpub>, String> {
        Err(String::from("not in this build"))
    }
    /// The fingerprint of the public key at a derivation, eight hex digits, as a
    /// frontend names a key by it: the Krux frontend shows the fingerprint of the first
    /// child of the master key (`Key.__init__`, src/krux/key.py:181), where the Specter
    /// frontend shows the master's ([`Crypto::answer`] `fingerprint`). `Ok(None)` only
    /// from the recorded answers; a derivation the wallet refuses is an `Err`.
    fn child_fingerprint(&self, _derivation: &str, _network: &str) -> Result<Option<String>, String> {
        Ok(None)
    }
    /// The request is over, however it ended (answered, signed, backed out): what was
    /// read for it is forgotten, and nothing is left that a later tap could sign.
    fn cancel(&mut self);
    /// Remaining and maximum PIN attempts for a hardware-backed keystore (such as a Satochip
    /// smartcard) that is already set up at boot. `None` for software/RAM keystores.
    fn card_pin_tries(&mut self) -> Option<(u8, u8)> {
        None
    }
    /// Verifies a PIN against a hardware-backed keystore (`pin.enter` / `pin.change.old`).
    /// `None` means the model checks against its own `pin` variable as usual.
    fn verify_pin(&mut self, _pin: &str) -> Option<PinOutcome> {
        None
    }
    /// Changes the PIN on a hardware-backed keystore after `pin.change.old` verified the old
    /// PIN. `None` means the model keeps the new PIN locally as usual.
    fn change_pin(&mut self, _new_pin: &str) -> Option<Result<(), String>> {
        None
    }
    /// Whether the key of the device is on a hardware card (such as a Satochip smartcard),
    /// in its seat or not. Always `false` for software/RAM keystores.
    fn on_card(&self) -> bool {
        false
    }
    /// Whether a hardware-backed keystore (such as a Satochip smartcard) lost its session
    /// asynchronously (card removed, transport error, wrong card) and must return to
    /// `pin.enter`. Always `false` for software/RAM keystores.
    fn card_session_lost(&self) -> bool {
        false
    }
    /// A PIN is chosen on a device whose keystore is a hardware card that has none yet
    /// (`pin.setup.choose`). `None` means the keystore is the model's own; `Some(Err(line))`
    /// refuses the row with the line, as a card that has to be set up from a host is.
    fn card_setup(&mut self, _pin: &str) -> Option<Result<(), String>> {
        None
    }
}

/// The answers the spec records, where the model used to keep them: what the
/// simulator answers with and what the stories are replayed against.
///
/// No key, no derivation. The fingerprint and the one xpub of the test mnemonic, the
/// PSBT of the `sign` example with its signature, a string of the right shape where the
/// flow tables name a placeholder, and `success` for a command the spec gives no example
/// for: the rule of the spec's command table. Every key it is asked to load, it has.
///
/// It keeps the journal of its stand-ins ([`Fallback`]): every answer it gives is one, and
/// the story test says of each story how many it passed through.
pub struct VectorCrypto {
    /// The `example.response` of every command that has one.
    examples: BTreeMap<String, String>,
    /// What the screen of a master public key shows for the test mnemonic where the spec
    /// records it (`test_mnemonic["xpub screens"]`: `network/derivation` to the key in its
    /// canonical form, its SLIP-132 form and its origin), as the legacy simulator showed it.
    screens: BTreeMap<String, ShownXpub>,
    /// The words of the test mnemonic of the spec: what the screens show where the wallet
    /// derives none, the mnemonic of BIP-85 among them.
    phrase: String,
    /// The line of the policy the spec records for the wallet the test mnemonic makes
    /// (`test_mnemonic["wallet policy"]`): what the screen of an address says of the wallet.
    policy: String,
    /// The wallets of the device, by name: none until a key comes, then the default one,
    /// as the wallet of a key keeps them (`RealCrypto` in `specte-crypto`). The screen of an
    /// address asks for one of them by its name, and another name is refused, as that
    /// wallet refuses it.
    wallets: Vec<String>,
    /// One line per answer it gave. `std` only: a device does not carry the journal.
    #[cfg(feature = "std")]
    journal: core::cell::RefCell<Vec<Fallback>>,
}

impl VectorCrypto {
    /// The recorded answers of a spec.
    pub fn new(spec: &Spec) -> VectorCrypto {
        // the commands are a map already, so the examples take its order one by one: a
        // `collect` into a map sorts them, and that sort of the standard library is more
        // flash than every answer
        let mut examples = BTreeMap::new();
        for (id, command) in &spec.commands {
            if let Some(response) = command["example"]["response"].as_str() {
                examples.insert(id.clone(), response.to_string());
            }
        }
        let screens = spec
            .test_mnemonic
            .get("xpub screens")
            .and_then(|screens| screens.as_object())
            .map(|screens| {
                screens
                    .iter()
                    .filter_map(|(where_, shown)| {
                        let text = |key: &str| shown[key].as_str().map(str::to_string);
                        Some((
                            where_.clone(),
                            ShownXpub {
                                canonical: text("canonical")?,
                                slip132: text("slip132")?,
                                origin: text("origin")?,
                            },
                        ))
                    })
                    .collect()
            })
            .unwrap_or_default();
        VectorCrypto {
            examples,
            screens,
            // a text of the test mnemonic, read as one (the map holds the screens of the keys too)
            phrase: spec
                .test_vector("phrase")
                .map(str::to_string)
                .unwrap_or_default(),
            policy: spec
                .test_mnemonic
                .get("wallet policy")
                .and_then(|p| p["value"].as_str())
                .unwrap_or_default()
                .to_string(),
            wallets: Vec::new(),
            #[cfg(feature = "std")]
            journal: core::cell::RefCell::new(Vec::new()),
        }
    }

    /// A key came to be the key of the device: its wallet is the default one, and whatever
    /// wallets were there before are of the key that was (`WalletManager.init` and
    /// `create_default_wallet`, src/apps/wallets/manager.py:83-99 and :753-766).
    fn key_came(&mut self) {
        self.wallets.clear();
        self.wallets.push(String::from("Default"));
    }

    /// Write one line of the journal. This wallet has no key, so every answer it gives is
    /// a stand-in. Nothing is formatted on the way, so a device, which keeps no journal,
    /// keeps nothing of it either.
    #[inline]
    fn record(&self, kind: FallbackKind, asked: &'static str, what: &str) {
        #[cfg(feature = "std")]
        self.journal.borrow_mut().push(Fallback {
            kind,
            asked,
            what: what.to_string(),
        });
        #[cfg(not(feature = "std"))]
        let _ = (kind, asked, what);
    }
}

impl Crypto for VectorCrypto {
    fn answer(&self, command: &str, _args: &str, _network: &str) -> Result<String, String> {
        // a command the spec gives no example for gets `success`: the rule of its table
        let kind = if self.examples.contains_key(command) {
            FallbackKind::Recorded
        } else {
            FallbackKind::Rule
        };
        self.record(kind, "answer", command);
        Ok(self
            .examples
            .get(command)
            .cloned()
            .unwrap_or_else(|| "success".into()))
    }

    fn sign_message(&self, _request: &str, _network: &str) -> Result<String, String> {
        // a base64 line of the length the legacy answer has
        self.record(FallbackKind::Shaped, "sign_message", "");
        Ok("A".repeat(87) + "=")
    }

    fn show_message(&self, request: &str, _network: &str) -> Result<ShownMessage, String> {
        // the recorded answers have no message: the path as the legacy titles it (a path
        // behind a fingerprint is shown without it), and the placeholder of the spec
        // where the message goes
        let data = request.trim();
        if let Some((derivation_path, message)) = data.split_once(' ') {
            if !derivation_path.starts_with('m') {
                let fp = self
                    .examples
                    .get("fingerprint")
                    .map(String::as_str)
                    .unwrap_or("73c5da0a");
                let given = derivation_path.get(..8).unwrap_or(derivation_path);
                if !given.eq_ignore_ascii_case(fp) {
                    return Err(String::from("error: Not my fingerprint"));
                }
            }
            if !message.starts_with("ascii:") && !message.starts_with("base64:") {
                return Err(String::from("error: Invalid message encoding!"));
            }
        }
        let token = data.split(' ').next().unwrap_or("");
        let path = match (token.strip_prefix('m'), token.chars().count() > 8) {
            (Some(_), _) | (None, false) => String::from(token),
            (None, true) => format!("m{}", token.chars().skip(8).collect::<String>()),
        };
        self.record(FallbackKind::Placeholder, "show_message", &path);
        Ok(ShownMessage {
            path,
            message: String::from("{{message}}"),
        })
    }

    fn wallet_address(
        &self,
        wallet: &str,
        index: u32,
        branch: u32,
        _network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        // the address is none and the screen keeps what it showed. The policy is the one
        // the spec records for the wallet the test mnemonic makes, as the legacy writes it
        // for a wallet the device makes from its own key. A wallet the device does not
        // have is refused, as the wallet of a key refuses it: nothing is then said of it,
        // so no line of an earlier ask of the screen stands in for the wallet's own
        self.record(FallbackKind::Placeholder, "wallet_address", wallet);
        if !self.wallets.iter().any(|known| known.as_str() == wallet) {
            return Err(String::from("error: Wallet not found"));
        }
        Ok(Some(ShownAddress {
            wallet: wallet.to_string(),
            index,
            branch,
            address: String::new(),
            policy: self.policy.clone(),
        }))
    }

    fn show_address(
        &self,
        command: &str,
        args: &str,
        _network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        // a request to verify an address that names no index is refused before any wallet
        // is looked for, with or without one; the rest is the rule of the command table
        if command == "verify_address" {
            read_verify_address(args)?;
        }
        self.record(FallbackKind::Placeholder, "show_address", command);
        Ok(None)
    }

    fn slip77(&self) -> Result<String, String> {
        // a WIF of the length a compressed one has
        self.record(FallbackKind::Shaped, "slip77", "");
        Ok("L".repeat(52))
    }

    fn check_wallet(&self, name: &str, descriptor: &str) -> Result<bool, String> {
        // the model only holds the m/44h/1h/0h xpub of the test mnemonic
        self.record(FallbackKind::Rule, "check_wallet", name);
        Ok(!descriptor.contains("/84h/1h/0h]"))
    }

    fn wallet_policy(&self, descriptor: &str) -> Result<Option<String>, String> {
        let policy = if descriptor.starts_with("pkh(") {
            String::from("Legacy, single key")
        } else if descriptor.starts_with("sh(wpkh(") {
            String::from("Nested Segwit, single key")
        } else if descriptor.starts_with("wpkh(") {
            String::from("Native Segwit, single key")
        } else {
            self.policy.clone()
        };
        Ok(Some(policy))
    }

    fn device_wallet_descriptor(
        &self,
        wallet_type: &str,
        derivation: &str,
        _network: &str,
    ) -> Result<Option<String>, String> {
        let origin = format!(
            "[{}{}]",
            self.examples
                .get("fingerprint")
                .map(String::as_str)
                .unwrap_or_default(),
            derivation.trim_end_matches('/').trim_start_matches('m'),
        );
        let xpub = self
            .examples
            .get("xpub")
            .map(String::as_str)
            .unwrap_or_default();
        let key_expr = format!("{origin}{xpub}/{{0,1}}/*");
        let descriptor = match wallet_type {
            "Native Segwit" => format!("wpkh({key_expr})"),
            "Nested Segwit" => format!("sh(wpkh({key_expr}))"),
            "Legacy" => format!("pkh({key_expr})"),
            "Taproot" => format!("tr({key_expr})"),
            _ => return Ok(None),
        };
        Ok(Some(descriptor))
    }

    fn add_wallet(&mut self, name: &str, _descriptor: &str) -> Result<(), String> {
        // the device lists the wallet from now on, by the name the wallet of a key gives it
        let name = name.trim();
        self.wallets.push(String::from(if name.is_empty() {
            "Untitled"
        } else {
            name
        }));
        Ok(())
    }

    fn rename_wallet(&mut self, from: &str, to: &str) {
        let to = to.trim();
        if to.is_empty() {
            return;
        }
        if let Some(wallet) = self
            .wallets
            .iter_mut()
            .find(|wallet| wallet.as_str() == from)
        {
            *wallet = String::from(to);
        }
    }

    fn remove_wallet(&mut self, name: &str) {
        self.wallets.retain(|wallet| wallet.as_str() != name);
    }

    fn generate(&mut self, _words: usize) -> Result<String, String> {
        // the screen shows the recorded phrase
        self.record(FallbackKind::Recorded, "generate", "");
        Ok(String::new())
    }

    fn phrase(&self) -> Result<String, String> {
        // the export shows the recorded phrase
        self.record(FallbackKind::Recorded, "phrase", "");
        Ok(String::new())
    }

    fn load_mnemonic(&mut self, _words: &str) -> Result<(), String> {
        self.key_came();
        Ok(())
    }

    fn set_passphrase(&mut self, _passphrase: &str) -> Result<bool, String> {
        // the recorded answers are those of one key, whatever is typed: the Python model
        // has no rule for a passphrase either
        Ok(false)
    }

    fn mnemonic_is_valid(&self, words: &str) -> bool {
        // the recorded stories import phrases that are keys, and the wallet holds no
        // word list: BIP-39's counts say whether there is anything to read
        self.record(FallbackKind::Rule, "mnemonic_is_valid", "");
        let count = words.split_whitespace().count();
        count.is_multiple_of(3) && (12..=24).contains(&count)
    }

    fn load_kept(&mut self, _from: &str) -> Result<(), String> {
        self.key_came();
        Ok(())
    }

    fn unload(&mut self) {
        self.wallets.clear();
    }

    fn lock(&mut self) {
        // nothing to lock: the recorded answers stand in for a device whose key is
        // always there, as the tables of the Python model do
    }

    fn unlock(&mut self) {}

    fn is_locked(&self) -> bool {
        false
    }

    fn review(&mut self, _psbt: &str, _network: &str) -> Result<Review, String> {
        // the plain regtest vector: one unsigned input of the Default wallet, the
        // default sighash type, nothing to warn about; what was read is not recorded,
        // so the title keeps the placeholder of the spec
        self.record(FallbackKind::Recorded, "review", "psbt");
        Ok(Review {
            inputs: 1,
            signed: 0,
            summary: String::from("{{inputs summary}}"),
            ..Review::default()
        })
    }

    fn sign(&mut self, _sighash: Sighash, _confirmed: [u8; 32]) -> Result<String, String> {
        // USB answers with the PSBT itself: the model declares the legacy vector
        self.record(FallbackKind::Recorded, "sign", "");
        self.examples
            .get("sign")
            .cloned()
            .ok_or_else(|| "error: Unknown error".into())
    }

    fn seed_qr(&self, form: SeedQr) -> Result<Option<(String, Vec<u8>)>, String> {
        // no key: the flows hold what the legacy shows for the test mnemonic in each form
        self.record(FallbackKind::Recorded, "seed_qr", form.name());
        Ok(None)
    }

    fn bip85(&self, what: Bip85, _index: u32) -> Result<Option<String>, String> {
        // no key, no derivation: the flows hold what the legacy derives from the test
        // mnemonic at index 0
        self.record(FallbackKind::Recorded, "bip85", what.name());
        Ok(None)
    }

    fn wallet_export(&self, wallet: &str) -> Result<Option<String>, String> {
        // no wallet: the flows hold what the legacy encodes for the Default wallet on
        // regtest
        self.record(FallbackKind::Recorded, "wallet_export", wallet);
        Ok(None)
    }

    fn xpub_export(&self, derivation: &str, network: &str) -> Result<Option<ShownXpub>, String> {
        // what the legacy showed for the test mnemonic where the spec records it; elsewhere the
        // one xpub the spec holds, in no SLIP-132 form, under the origin of the derivation, as
        // this wallet always answered the screen (`answer("xpub")` under `[fingerprint/path]`)
        self.record(FallbackKind::Recorded, "xpub_export", derivation);
        Ok(Some(
            match self.screens.get(&format!("{network}/{derivation}")) {
                Some(shown) => shown.clone(),
                None => ShownXpub {
                    canonical: self.examples.get("xpub").cloned().unwrap_or_default(),
                    slip132: String::new(),
                    // the origin of the path as the legacy writes it, without a trailing slash (`show_xpub`)
                    origin: format!(
                        "[{}{}]",
                        self.examples
                            .get("fingerprint")
                            .map(String::as_str)
                            .unwrap_or_default(),
                        derivation.trim_end_matches('/').trim_start_matches('m')
                    ),
                },
            },
        ))
    }

    /// What the spec records, and where it records nothing a text of the shape of the
    /// answer between angle brackets, as the tables of the spec name a value it does not
    /// have. Each is a stand-in, and journaled as one. The descriptor of a wallet, the keys
    /// of an account and the private material of BIP-85 are recorded nowhere in the spec;
    /// the mnemonic of BIP-85 is the recorded phrase, which is what the screen shows
    /// where the wallet derives none.
    fn saved(&self, what: Saved<'_>, network: &str) -> Result<String, String> {
        let kind = if matches!(what, Saved::Bip85Mnemonic { .. }) {
            FallbackKind::Recorded
        } else {
            FallbackKind::Shaped
        };
        self.record(kind, "saved", what.asked());
        Ok(match what {
            Saved::WalletDescriptor { wallet } => format!(
                "{{\"descriptor\": \"<descriptor with checksum>\", \"label\": {}}}",
                crate::json_string(wallet)
            ),
            Saved::AccountKeys { format, account } => {
                // the coin of the network, as the legacy's tables give it
                let coin = i32::from(network != "main");
                let fingerprint = self
                    .examples
                    .get("fingerprint")
                    .map(String::as_str)
                    .unwrap_or("<fingerprint>");
                let lines: [String; 6] = [
                    format!("[{fingerprint}/84h/{coin}h/{account}h]<xpub>\n"),
                    format!("[{fingerprint}/86h/{coin}h/{account}h]<xpub>\n"),
                    format!("[{fingerprint}/49h/{coin}h/{account}h]<xpub>\n"),
                    format!("[{fingerprint}/44h/{coin}h/{account}h]<xpub>\n"),
                    format!("[{fingerprint}/48h/{coin}h/{account}h/1h]<xpub>\n"),
                    format!("[{fingerprint}/48h/{coin}h/{account}h/2h]<xpub>\n"),
                ];
                if format == "specter-diy" {
                    lines.concat()
                } else {
                    let coin = coin as u32;
                    let entry = |name: &str, script: &str, deriv: String| {
                        format!(
                            ", \"{name}\": {{\"name\": \"{script}\", \"deriv\": \"{deriv}\", \"xpub\": \"<xpub>\", \"_pub\": \"<xpub>\"}}"
                        )
                    };
                    let mut text = format!(
                        "{{\"xpub\": \"<xpub>\", \"xfp\": \"{fingerprint}\", \"account\": {account}, \"chain\": \"<chain>\"}}"
                    );
                    text.push_str(&entry(
                        "bip84",
                        "p2wpkh",
                        format!("m/84'/{coin}'/{account}'"),
                    ));
                    text.push_str(&entry("bip86", "p2tr", format!("m/86'/{coin}'/{account}'")));
                    text.push_str(&entry(
                        "bip49",
                        "p2sh-p2wpkh",
                        format!("m/49'/{coin}'/{account}'"),
                    ));
                    text.push_str(&entry(
                        "bip44",
                        "p2pkh",
                        format!("m/44'/{coin}'/{account}'"),
                    ));
                    text.push_str(&entry(
                        "bip48_1",
                        "p2sh-p2wsh",
                        format!("m/48'/{coin}'/{account}'/1'"),
                    ));
                    text.push_str(&entry(
                        "bip48_2",
                        "p2wsh",
                        format!("m/48'/{coin}'/{account}'/2'"),
                    ));
                    text
                }
            }
            Saved::Bip85Mnemonic { .. } => self.phrase.clone(),
            Saved::Bip85Wif { .. } => String::from("<wif>"),
            Saved::Bip85Xprv { .. } => String::from("<xprv>"),
            Saved::Bip85Entropy { bytes, .. } => format!("<{bytes} bytes of entropy>"),
            // the origin as the wallet of the legacy builds it (`show_xpub`); the key in the
            // version of its account type is recorded nowhere in the spec
            Saved::SingleKey { derivation } => {
                let origin = derivation.trim_end_matches('/').trim_start_matches('m');
                format!("[73c5da0a{origin}]<xpub in the version of its account type>")
            }
        })
    }

    fn cancel(&mut self) {}

    #[cfg(feature = "std")]
    fn fallbacks(&self) -> Vec<Fallback> {
        self.journal.borrow().clone()
    }

    #[cfg(feature = "std")]
    fn fallback_count(&self) -> usize {
        self.journal.borrow().len()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A request as Python prints the bytes of it: the characters of ASCII, the escapes
    /// of Python for the rest, the quotes Python picks, and no more than the hundred
    /// bytes the legacy reads.
    #[test]
    fn a_request_is_shown_as_python_shows_bytes() {
        assert_eq!(python_bytes("nonsense"), "b'nonsense'");
        assert_eq!(python_bytes("a'b"), "b\"a'b\"");
        assert_eq!(python_bytes("a'b\"c"), "b'a\\'b\"c'");
        assert_eq!(python_bytes("line\nnext"), "b'line\\nnext'");
        assert_eq!(python_bytes("back\\slash"), "b'back\\\\slash'");
        assert_eq!(python_bytes("\u{7f}\u{0}\t"), "b'\\x7f\\x00\\t'");
        assert_eq!(python_bytes("\u{e9}"), "b'\\xc3\\xa9'");
        // two bytes for the character, so the cut is at the hundredth byte
        let long = "\u{e9}".repeat(60);
        assert_eq!(python_bytes(&long).matches("xa9").count(), 50);
    }

    /// The wallet of the recorded answers has no word list: it counts the words as BIP-39
    /// counts its mnemonics, so a request that is not a phrase is told before any screen.
    #[test]
    fn the_recorded_wallet_counts_the_words() {
        let spec = Spec::load();
        let crypto = VectorCrypto::new(&spec);
        let phrase = spec.test_vector("phrase").expect("the phrase").to_string();
        assert!(crypto.mnemonic_is_valid(&phrase));
        assert!(crypto.mnemonic_is_valid(&format!("{}vote", "zoo ".repeat(23))));
        for words in ["backup", "bip39: word", "zoo zoo zoo", "zoo zoo zoo zoo"] {
            assert!(!crypto.mnemonic_is_valid(words), "{words}");
        }
    }

    /// The recorded answers, under the names of the commands; nothing else.
    #[test]
    fn the_vectors_answer_what_the_tables_answered() {
        let spec = Spec::load();
        let mut crypto = VectorCrypto::new(&spec);
        assert_eq!(
            crypto.answer("fingerprint", "", "regtest"),
            Ok("73c5da0a".to_string())
        );
        assert_eq!(
            crypto.answer("xpub", "m/44h/1h/0h", "regtest"),
            Ok(spec
                .test_vector("xpub_m44h1h0h")
                .expect("the xpub")
                .to_string())
        );
        let placeholder = crypto.sign_message("", "regtest").expect("a signature");
        assert_eq!(placeholder.len(), 88);
        assert_eq!(crypto.slip77().map(|s| s.len()), Ok(52));
        // a command the spec gives no example for, and one it gives no table line for
        assert_eq!(
            crypto.answer("getrandom", "", "regtest"),
            Ok("success".to_string())
        );
        assert_eq!(
            crypto.answer("slip77", "", "regtest"),
            Ok("success".to_string())
        );
        assert_eq!(
            crypto.review("", "regtest"),
            Ok(Review {
                inputs: 1,
                summary: String::from("{{inputs summary}}"),
                ..Review::default()
            })
        );
        // the recorded PSBT either way: what the user chose is not the vector's
        let digest = Review::default().digest;
        assert_eq!(
            crypto.sign(Sighash::Provided, digest),
            Ok(spec.commands["sign"]["example"]["response"]
                .as_str()
                .unwrap()
                .to_string())
        );
        assert_eq!(
            crypto.sign(Sighash::DefaultOnly, digest),
            crypto.sign(Sighash::Provided, digest)
        );
    }

    /// What was read, in the words of the guards.
    #[test]
    fn the_flags_of_a_review_are_what_its_screens_ask() {
        assert!(Review::default().flags().is_empty());
        let all: Review = Review {
            custom_sighash: true,
            only_custom_sighash: true,
            unknown_wallet: true,
            ..Review::default()
        };
        let flags = all.flags();
        assert_eq!(flags.len(), 2, "{flags:?}");
        assert!(flags.contains_key("custom sighash flags present"));
        assert!(
            !flags.contains_key("some inputs default"),
            "nothing left for ALL"
        );
        let some = Review {
            custom_sighash: true,
            only_custom_sighash: false,
            ..Review::default()
        };
        assert_eq!(some.flags().len(), 2);
        assert!(some.flags().contains_key("some inputs default"));
    }

    /// Every way a key can come to the device takes: the screen shows the recorded phrase.
    #[test]
    fn every_way_a_key_comes_is_taken() {
        let spec = Spec::load();
        let mut crypto = VectorCrypto::new(&spec);
        assert_eq!(crypto.generate(12), Ok(String::new()));
        assert_eq!(crypto.load_mnemonic("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"), Ok(()));
        assert_eq!(crypto.load_kept("storage"), Ok(()));
        assert_eq!(crypto.load_kept("card"), Ok(()));
    }

    /// The one wallet whose keys are the model's is the one on m/44h/1h/0h of the test
    /// mnemonic.
    #[test]
    fn only_the_recorded_account_is_ours() {
        let spec = Spec::load();
        let crypto = VectorCrypto::new(&spec);
        let xpub = spec.test_vector("xpub_m44h1h0h").expect("the xpub");
        assert_eq!(
            crypto.check_wallet("Legacy", &format!("wpkh([73c5da0a/44h/1h/0h]{xpub}/0/*)")),
            Ok(true)
        );
        assert_eq!(
            crypto.check_wallet("Foreign", &format!("wpkh([73c5da0a/84h/1h/0h]{xpub}/0/*)")),
            Ok(false)
        );
    }

    /// The index of a request as MicroPython's `int()` reads it, measured on the
    /// interpreter of the legacy's simulator (1.12.0): the whitespace of ASCII before
    /// and after the digits, a sign, and a number without sign or zeros in front.
    #[test]
    fn an_index_is_read_as_micropython_reads_it() {
        let read = |text: &str| python_int(text);
        for (text, number) in [
            (" 1 ", "1"),
            ("1\t", "1"),
            ("12  ", "12"),
            (" -1", "-1"),
            ("-1 ", "-1"),
            ("\r1", "1"),
            ("1\r", "1"),
            (" \t\r\n\u{b}\u{c}0", "0"),
            ("+0", "0"),
            ("-0", "0"),
            ("00012", "12"),
            ("+2147483648", "2147483648"),
        ] {
            assert_eq!(read(text), Ok(number.to_string()), "{text:?}");
        }
    }

    /// What MicroPython's `int()` does not read is `Unknown error`, as the device answers
    /// the `ValueError` of the legacy. The simulator of the legacy answers the message of
    /// the exception after the two words; the port does not (#479).
    #[test]
    fn what_is_not_an_index_is_unknown_error() {
        for text in [
            "abc ", "  abc", " abc ", "- ", "+ ", "+ 1", "-\t", "--1", "1 x", "", " ", "+",
            "\u{a0}", "1\u{a0}",
        ] {
            assert_eq!(
                python_int(text),
                Err(String::from("error: Unknown error")),
                "{text:?}"
            );
        }
    }

    /// A text as MicroPython prints it (`mp_str_print_quoted`), measured on the same
    /// interpreter.
    #[test]
    fn a_text_is_printed_as_micropython_prints_it() {
        for (text, shown) in [
            ("plain", "'plain'"),
            ("a'b", "\"a'b\""),
            ("it's", "\"it's\""),
            ("a\"b", "'a\"b'"),
            ("a'b\"c", "'a\\'b\"c'"),
            ("\"", "'\"'"),
            ("'", "\"'\""),
            ("a\\", "'a\\\\'"),
            ("line\nnext", "'line\\nnext'"),
            ("a\rb", "'a\\rb'"),
            ("\u{e9}", "'\\xc3\\xa9'"),
            ("\u{7f}", "'\\x7f'"),
            ("x\u{85}y", "'x\\xc2\\x85y'"),
        ] {
            assert_eq!(python_quoted(text.as_bytes()), shown, "{text:?}");
        }
    }

    /// What a request to verify an address names: the address and the index, as text;
    /// what it names in a way MicroPython does not read, and what it lacks.
    #[test]
    fn a_request_to_verify_an_address_is_read_to_its_index() {
        let address = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";
        let read = |request: &str| read_verify_address(request);
        assert_eq!(
            read(&format!("bitcoin:{address}?index=12")),
            Ok((address.to_string(), Some("12".to_string())))
        );
        assert_eq!(
            read(&format!("{address}?a=1&index=+0&b=2")),
            Ok((address.to_string(), Some("0".to_string())))
        );
        assert_eq!(
            read(&format!("bitcoin:{address}?index=abc ")),
            Err(String::from("error: Unknown error"))
        );
        assert_eq!(
            read(&format!("bitcoin:{address}?a=1?index=0")),
            Err(String::from("error: Unknown error"))
        );
        assert_eq!(
            read(&format!("bitcoin:{address}")),
            Err(String::from(
                "error: Can't verify address with unknown index"
            ))
        );
    }
}
