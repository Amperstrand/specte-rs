//! The wallet of the device behind a clock: how long every call took.
//!
//! The wallet of a microcontroller derives with the small tables of its curves, and a story
//! that passes on the board says nothing of how long the user waited for the screen. This
//! stands between the model and the wallet: [`TimedCrypto`] is the wallet as the model sees
//! it, and keeps, for every method of `Crypto`, how many times it was called and how long
//! the last call, the worst one and all of them together took, in microseconds of the clock
//! it is given. A board says the figures in its `!status` line; a test reads them to tell a
//! change of latency from a change of behaviour.
//!
//! The figures are kept apart from the wrapper ([`Stats`]), so a board reads them while the
//! model holds the wallet. Every figure is an atomic count, as wide as the microcontroller has
//! them, 32 bits: the wallet the model holds has to be `Send`, so the figures cannot be
//! cells, and the total is kept in two halves that carry into one another, because a device
//! that stays on for days signs for longer than 71 minutes.

use core::sync::atomic::{AtomicU32, Ordering};

use alloc::boxed::Box;
use alloc::string::String;
use alloc::vec::Vec;

use serde_json::{json, Value as J};

use specte_model::{
    Bip85, Crypto, Review, Saved, SeedQr, ShownAddress, ShownMessage, ShownXpub, Sighash,
};

/// The clock the wrapper asks: microseconds since the board came up.
pub type Micros = Box<dyn Fn() -> u64 + Send>;

/// What the clock said of one method: a reading of [`Stat`].
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Figures {
    /// How many times the method was called.
    pub calls: u64,
    /// How long the last call took.
    pub last_us: u64,
    /// How long the slowest call took.
    pub worst_us: u64,
    /// How long every call took together.
    pub total_us: u64,
}

impl Figures {
    /// As a status line says it.
    pub fn json(&self) -> J {
        json!({
            "calls": self.calls,
            "last_us": self.last_us,
            "worst_us": self.worst_us,
            "total_us": self.total_us,
        })
    }
}

/// The calls of one method, as they add up.
#[derive(Debug, Default)]
pub struct Stat {
    calls: AtomicU32,
    last_us: AtomicU32,
    worst_us: AtomicU32,
    /// The total, low half: what it carries goes to `total_us_high`.
    total_us_low: AtomicU32,
    total_us_high: AtomicU32,
}

impl Stat {
    fn saw(&self, took: u64) {
        let took = took.min(u64::from(u32::MAX)) as u32;
        self.calls.fetch_add(1, Ordering::Relaxed);
        self.last_us.store(took, Ordering::Relaxed);
        self.worst_us.fetch_max(took, Ordering::Relaxed);
        let (_, carried) = self
            .total_us_low
            .fetch_add(took, Ordering::Relaxed)
            .overflowing_add(took);
        if carried {
            self.total_us_high.fetch_add(1, Ordering::Relaxed);
        }
    }

    /// The figures as they stand.
    pub fn figures(&self) -> Figures {
        let low = u64::from(self.total_us_low.load(Ordering::Relaxed));
        Figures {
            calls: u64::from(self.calls.load(Ordering::Relaxed)),
            last_us: u64::from(self.last_us.load(Ordering::Relaxed)),
            worst_us: u64::from(self.worst_us.load(Ordering::Relaxed)),
            total_us: (u64::from(self.total_us_high.load(Ordering::Relaxed)) << 32) | low,
        }
    }
}

/// One method of `Crypto`, as the figures are kept for it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Method {
    Answer,
    SignMessage,
    ShowMessage,
    WalletAddress,
    ShowAddress,
    Slip77,
    CheckWallet,
    WalletPolicy,
    DeviceWalletDescriptor,
    AddWallet,
    RenameWallet,
    RemoveWallet,
    Generate,
    Phrase,
    LoadMnemonic,
    SetPassphrase,
    MnemonicIsValid,
    LoadKept,
    Unload,
    Lock,
    Unlock,
    IsLocked,
    Review,
    Sign,
    Cancel,
    SeedQr,
    Bip85,
    WalletExport,
    XpubExport,
}

impl Method {
    /// The name under which the figures are said: the method of `Crypto`, as Rust spells it.
    pub const fn name(self) -> &'static str {
        match self {
            Method::Answer => "answer",
            Method::SignMessage => "sign_message",
            Method::ShowMessage => "show_message",
            Method::WalletAddress => "wallet_address",
            Method::ShowAddress => "show_address",
            Method::Slip77 => "slip77",
            Method::CheckWallet => "check_wallet",
            Method::WalletPolicy => "wallet_policy",
            Method::DeviceWalletDescriptor => "device_wallet_descriptor",
            Method::AddWallet => "add_wallet",
            Method::RenameWallet => "rename_wallet",
            Method::RemoveWallet => "remove_wallet",
            Method::Generate => "generate",
            Method::Phrase => "phrase",
            Method::LoadMnemonic => "load_mnemonic",
            Method::SetPassphrase => "set_passphrase",
            Method::MnemonicIsValid => "mnemonic_is_valid",
            Method::LoadKept => "load_kept",
            Method::Unload => "unload",
            Method::Lock => "lock",
            Method::Unlock => "unlock",
            Method::IsLocked => "is_locked",
            Method::Review => "review",
            Method::Sign => "sign",
            Method::Cancel => "cancel",
            Method::SeedQr => "seed_qr",
            Method::Bip85 => "bip85",
            Method::WalletExport => "wallet_export",
            Method::XpubExport => "xpub_export",
        }
    }

    const ALL: [Method; 27] = [
        Method::Answer,
        Method::SignMessage,
        Method::ShowMessage,
        Method::WalletAddress,
        Method::ShowAddress,
        Method::Slip77,
        Method::CheckWallet,
        Method::AddWallet,
        Method::RenameWallet,
        Method::RemoveWallet,
        Method::Generate,
        Method::Phrase,
        Method::LoadMnemonic,
        Method::SetPassphrase,
        Method::MnemonicIsValid,
        Method::LoadKept,
        Method::Unload,
        Method::Lock,
        Method::Unlock,
        Method::IsLocked,
        Method::Review,
        Method::Sign,
        Method::Cancel,
        Method::SeedQr,
        Method::Bip85,
        Method::WalletExport,
        Method::XpubExport,
    ];
}

/// The figures of every method, for a board to read while the model holds the wallet.
#[derive(Debug, Default)]
pub struct Stats {
    answer: Stat,
    sign_message: Stat,
    show_message: Stat,
    wallet_address: Stat,
    show_address: Stat,
    slip77: Stat,
    check_wallet: Stat,
    wallet_policy: Stat,
    device_wallet_descriptor: Stat,
    add_wallet: Stat,
    rename_wallet: Stat,
    remove_wallet: Stat,
    generate: Stat,
    phrase: Stat,
    load_mnemonic: Stat,
    set_passphrase: Stat,
    mnemonic_is_valid: Stat,
    load_kept: Stat,
    unload: Stat,
    lock: Stat,
    unlock: Stat,
    is_locked: Stat,
    review: Stat,
    sign: Stat,
    cancel: Stat,
    seed_qr: Stat,
    bip85: Stat,
    wallet_export: Stat,
    xpub_export: Stat,
}

impl Stats {
    /// The figures of one method.
    pub fn get(&self, method: Method) -> Figures {
        self.stat(method).figures()
    }

    /// The `crypto` field of a `!status` line, said the same from a board and from the
    /// loopback: the figures where a wallet keeps them, `null` where there is no wallet.
    pub fn status_field(stats: Option<&Stats>) -> J {
        stats.map(Stats::json).unwrap_or(J::Null)
    }

    /// The methods that were called, each under its name; a method never called is left
    /// out, so the line stays as short as what happened.
    pub fn json(&self) -> J {
        let mut said = serde_json::Map::new();
        for method in Method::ALL {
            let figures = self.get(method);
            if figures.calls > 0 {
                said.insert(method.name().into(), figures.json());
            }
        }
        J::Object(said)
    }

    fn stat(&self, method: Method) -> &Stat {
        match method {
            Method::Answer => &self.answer,
            Method::SignMessage => &self.sign_message,
            Method::ShowMessage => &self.show_message,
            Method::WalletAddress => &self.wallet_address,
            Method::ShowAddress => &self.show_address,
            Method::Slip77 => &self.slip77,
            Method::CheckWallet => &self.check_wallet,
            Method::WalletPolicy => &self.wallet_policy,
            Method::DeviceWalletDescriptor => &self.device_wallet_descriptor,
            Method::AddWallet => &self.add_wallet,
            Method::RenameWallet => &self.rename_wallet,
            Method::RemoveWallet => &self.remove_wallet,
            Method::Generate => &self.generate,
            Method::Phrase => &self.phrase,
            Method::LoadMnemonic => &self.load_mnemonic,
            Method::SetPassphrase => &self.set_passphrase,
            Method::MnemonicIsValid => &self.mnemonic_is_valid,
            Method::LoadKept => &self.load_kept,
            Method::Unload => &self.unload,
            Method::Lock => &self.lock,
            Method::Unlock => &self.unlock,
            Method::IsLocked => &self.is_locked,
            Method::Review => &self.review,
            Method::Sign => &self.sign,
            Method::Cancel => &self.cancel,
            Method::SeedQr => &self.seed_qr,
            Method::Bip85 => &self.bip85,
            Method::WalletExport => &self.wallet_export,
            Method::XpubExport => &self.xpub_export,
        }
    }
}

/// A wallet behind the model's `Crypto` seam, timed: every call goes to the wallet as it
/// came, and what it took is kept in the `Stats` the wrapper was given.
pub struct TimedCrypto {
    inner: Box<dyn Crypto>,
    now: Micros,
    stats: &'static Stats,
}

impl TimedCrypto {
    /// The wallet `inner` behind the clock `now`, its figures kept in `stats`.
    pub fn new(inner: Box<dyn Crypto>, now: Micros, stats: &'static Stats) -> TimedCrypto {
        TimedCrypto { inner, now, stats }
    }

    /// A call of a method that takes the wallet as it is.
    fn timed<T>(&self, method: Method, call: impl FnOnce(&dyn Crypto) -> T) -> T {
        let began = (self.now)();
        let out = call(self.inner.as_ref());
        let took = (self.now)().saturating_sub(began);
        self.stats.stat(method).saw(took);
        out
    }

    /// A call of a method that changes the wallet.
    fn timed_mut<T>(&mut self, method: Method, call: impl FnOnce(&mut dyn Crypto) -> T) -> T {
        let began = (self.now)();
        let out = call(self.inner.as_mut());
        let took = (self.now)().saturating_sub(began);
        self.stats.stat(method).saw(took);
        out
    }
}

impl Crypto for TimedCrypto {
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        self.timed(Method::Answer, |wallet| {
            wallet.answer(command, args, network)
        })
    }

    fn sign_message(&self, request: &str, network: &str) -> Result<String, String> {
        self.timed(Method::SignMessage, |wallet| {
            wallet.sign_message(request, network)
        })
    }

    fn show_message(&self, request: &str, network: &str) -> Result<ShownMessage, String> {
        self.timed(Method::ShowMessage, |wallet| {
            wallet.show_message(request, network)
        })
    }

    fn wallet_address(
        &self,
        wallet: &str,
        index: u32,
        branch: u32,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.timed(Method::WalletAddress, |inner| {
            inner.wallet_address(wallet, index, branch, network)
        })
    }

    fn show_address(
        &self,
        command: &str,
        args: &str,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.timed(Method::ShowAddress, |wallet| {
            wallet.show_address(command, args, network)
        })
    }

    fn slip77(&self) -> Result<String, String> {
        self.timed(Method::Slip77, |wallet| wallet.slip77())
    }

    fn check_wallet(&self, name: &str, descriptor: &str) -> Result<bool, String> {
        self.timed(Method::CheckWallet, |wallet| {
            wallet.check_wallet(name, descriptor)
        })
    }

    fn wallet_policy(&self, descriptor: &str) -> Result<Option<String>, String> {
        self.timed(Method::WalletPolicy, |wallet| {
            wallet.wallet_policy(descriptor)
        })
    }

    fn device_wallet_descriptor(
        &self,
        wallet_type: &str,
        derivation: &str,
        network: &str,
    ) -> Result<Option<String>, String> {
        self.timed(Method::DeviceWalletDescriptor, |wallet| {
            wallet.device_wallet_descriptor(wallet_type, derivation, network)
        })
    }

    fn add_wallet(&mut self, name: &str, descriptor: &str) -> Result<(), String> {
        self.timed_mut(Method::AddWallet, |wallet| {
            wallet.add_wallet(name, descriptor)
        })
    }

    fn rename_wallet(&mut self, from: &str, to: &str) {
        self.timed_mut(Method::RenameWallet, |wallet| {
            wallet.rename_wallet(from, to)
        })
    }

    fn remove_wallet(&mut self, name: &str) {
        self.timed_mut(Method::RemoveWallet, |wallet| wallet.remove_wallet(name))
    }

    fn generate(&mut self, words: usize) -> Result<String, String> {
        self.timed_mut(Method::Generate, |wallet| wallet.generate(words))
    }

    fn phrase(&self) -> Result<String, String> {
        self.timed(Method::Phrase, |wallet| wallet.phrase())
    }

    fn load_mnemonic(&mut self, words: &str) -> Result<(), String> {
        self.timed_mut(Method::LoadMnemonic, |wallet| wallet.load_mnemonic(words))
    }

    fn mnemonic_is_valid(&self, words: &str) -> bool {
        self.timed(Method::MnemonicIsValid, |wallet| {
            wallet.mnemonic_is_valid(words)
        })
    }

    fn set_passphrase(&mut self, passphrase: &str) -> Result<bool, String> {
        self.timed_mut(Method::SetPassphrase, |wallet| {
            wallet.set_passphrase(passphrase)
        })
    }

    fn load_kept(&mut self, from: &str) -> Result<(), String> {
        self.timed_mut(Method::LoadKept, |wallet| wallet.load_kept(from))
    }

    fn unload(&mut self) {
        self.timed_mut(Method::Unload, |wallet| wallet.unload())
    }

    fn lock(&mut self) {
        self.timed_mut(Method::Lock, |wallet| wallet.lock())
    }

    fn unlock(&mut self) {
        self.timed_mut(Method::Unlock, |wallet| wallet.unlock())
    }

    fn is_locked(&self) -> bool {
        self.timed(Method::IsLocked, |wallet| wallet.is_locked())
    }

    fn review(&mut self, psbt: &str, network: &str) -> Result<Review, String> {
        self.timed_mut(Method::Review, |wallet| wallet.review(psbt, network))
    }

    fn sign(&mut self, sighash: Sighash, confirmed: [u8; 32]) -> Result<String, String> {
        self.timed_mut(Method::Sign, |wallet| wallet.sign(sighash, confirmed))
    }

    fn saved(&self, what: Saved<'_>, network: &str) -> Result<String, String> {
        // not one of the figures: a file of the card is neither an answer to the host nor
        // a screen, and what a save takes is the write of the card
        self.inner.saved(what, network)
    }

    fn cancel(&mut self) {
        self.timed_mut(Method::Cancel, |wallet| wallet.cancel())
    }

    fn seed_qr(&self, form: SeedQr) -> Result<Option<(String, Vec<u8>)>, String> {
        self.timed(Method::SeedQr, |wallet| wallet.seed_qr(form))
    }

    fn bip85(&self, what: Bip85, index: u32) -> Result<Option<String>, String> {
        self.timed(Method::Bip85, |wallet| wallet.bip85(what, index))
    }

    fn wallet_export(&self, wallet: &str) -> Result<Option<String>, String> {
        self.timed(Method::WalletExport, |inner| inner.wallet_export(wallet))
    }

    fn xpub_export(&self, derivation: &str, network: &str) -> Result<Option<ShownXpub>, String> {
        self.timed(Method::XpubExport, |wallet| {
            wallet.xpub_export(derivation, network)
        })
    }

    fn card_pin_tries(&mut self) -> Option<(u8, u8)> {
        // not one of the figures: a question of the boot, answered once
        self.inner.card_pin_tries()
    }

    fn verify_pin(&mut self, pin: &str) -> Option<specte_model::PinOutcome> {
        // not one of the figures: the PIN is not logged, and neither is its answer
        self.inner.verify_pin(pin)
    }

    fn change_pin(&mut self, new_pin: &str) -> Option<Result<(), String>> {
        self.inner.change_pin(new_pin)
    }

    fn on_card(&self) -> bool {
        self.inner.on_card()
    }

    fn card_session_lost(&self) -> bool {
        self.inner.card_session_lost()
    }

    fn card_setup(&mut self, pin: &str) -> Option<Result<(), String>> {
        self.inner.card_setup(pin)
    }
}

#[cfg(test)]
mod tests;
