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

use specte_model::{Bip85, Crypto, Review, Saved, SeedQr, ShownAddress, ShownMessage, ShownXpub, Sighash};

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
        self.timed(Method::WalletPolicy, |wallet| wallet.wallet_policy(descriptor))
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

    fn saved(&self, what: Saved, network: &str) -> Result<String, String> {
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

    fn verify_pin(&mut self, pin: &str) -> Option<Result<bool, u8>> {
        // not one of the figures: the PIN is not logged, and neither is its answer
        self.inner.verify_pin(pin)
    }

    fn change_pin(&mut self, new_pin: &str) -> Option<Result<(), String>> {
        self.inner.change_pin(new_pin)
    }

    fn card_setup(&mut self, pin: &str) -> Option<Result<(), String>> {
        self.inner.card_setup(pin)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::VecDeque;
    use std::format;
    use std::string::ToString;
    use std::sync::{Arc, Mutex};
    use std::vec::Vec;

    /// A wallet that keeps every call it is told, the method first and then each argument
    /// as the call brought it, and answers with the name of the method, or what a test of
    /// that method reads.
    struct Told(Arc<Mutex<Vec<String>>>);

    impl Told {
        /// It was told `call`: kept as said, and the name of the method said back.
        fn told(&self, call: String) -> String {
            self.0.lock().unwrap().push(call.clone());
            call.split(' ').next().unwrap_or_default().to_string()
        }
    }

    impl Crypto for Told {
        fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
            Ok(self.told(format!("answer {command:?} {args:?} {network:?}")))
        }
        fn sign_message(&self, request: &str, network: &str) -> Result<String, String> {
            Ok(self.told(format!("sign_message {request:?} {network:?}")))
        }
        fn show_message(&self, request: &str, network: &str) -> Result<ShownMessage, String> {
            self.told(format!("show_message {request:?} {network:?}"));
            Err("refused".into())
        }
        fn wallet_address(
            &self,
            wallet: &str,
            index: u32,
            branch: u32,
            network: &str,
        ) -> Result<Option<ShownAddress>, String> {
            self.told(format!(
                "wallet_address {wallet:?} {index} {branch} {network:?}"
            ));
            Ok(None)
        }
        fn show_address(
            &self,
            command: &str,
            args: &str,
            network: &str,
        ) -> Result<Option<ShownAddress>, String> {
            self.told(format!("show_address {command:?} {args:?} {network:?}"));
            Ok(None)
        }
        fn slip77(&self) -> Result<String, String> {
            Ok(self.told("slip77".to_string()))
        }
        fn check_wallet(&self, name: &str, descriptor: &str) -> Result<bool, String> {
            self.told(format!("check_wallet {name:?} {descriptor:?}"));
            Ok(true)
        }
        fn add_wallet(&mut self, name: &str, descriptor: &str) -> Result<(), String> {
            self.told(format!("add_wallet {name:?} {descriptor:?}"));
            Ok(())
        }
        fn rename_wallet(&mut self, from: &str, to: &str) {
            self.told(format!("rename_wallet {from:?} {to:?}"));
        }
        fn remove_wallet(&mut self, name: &str) {
            self.told(format!("remove_wallet {name:?}"));
        }
        fn generate(&mut self, words: usize) -> Result<String, String> {
            self.told(format!("generate {words}"));
            Err("no entropy".into())
        }
        fn phrase(&self) -> Result<String, String> {
            Ok(self.told("phrase".to_string()))
        }
        fn load_mnemonic(&mut self, words: &str) -> Result<(), String> {
            self.told(format!("load_mnemonic {words:?}"));
            Ok(())
        }
        fn set_passphrase(&mut self, passphrase: &str) -> Result<bool, String> {
            self.told(format!("set_passphrase {passphrase:?}"));
            // what came with the call goes back in the refusal: the test reads it there
            Err(passphrase.to_string())
        }
        fn mnemonic_is_valid(&self, words: &str) -> bool {
            self.told(format!("mnemonic_is_valid {words:?}"));
            true
        }
        fn load_kept(&mut self, from: &str) -> Result<(), String> {
            self.told(format!("load_kept {from:?}"));
            Ok(())
        }
        fn unload(&mut self) {
            self.told("unload".to_string());
        }
        fn lock(&mut self) {
            self.told("lock".to_string());
        }
        fn unlock(&mut self) {
            self.told("unlock".to_string());
        }
        fn is_locked(&self) -> bool {
            self.told("is_locked".to_string());
            false
        }
        fn review(&mut self, psbt: &str, network: &str) -> Result<Review, String> {
            self.told(format!("review {psbt:?} {network:?}"));
            Ok(Review::default())
        }
        fn sign(&mut self, sighash: Sighash, _confirmed: [u8; 32]) -> Result<String, String> {
            Ok(self.told(format!("sign {sighash:?}")))
        }
        fn cancel(&mut self) {
            self.told("cancel".to_string());
        }
        fn seed_qr(&self, form: SeedQr) -> Result<Option<(String, Vec<u8>)>, String> {
            self.told(format!("seed_qr {}", form.name()));
            Ok(Some((form.name().to_string(), form.name().as_bytes().to_vec())))
        }
        fn bip85(&self, what: Bip85, index: u32) -> Result<Option<String>, String> {
            self.told(format!("bip85 {what:?} {index}"));
            Ok(Some(what.name().to_string()))
        }
        fn wallet_export(&self, wallet: &str) -> Result<Option<String>, String> {
            self.told(format!("wallet_export {wallet:?}"));
            Ok(Some("wallet_export".to_string()))
        }
        fn xpub_export(&self, derivation: &str, network: &str) -> Result<Option<ShownXpub>, String> {
            self.told(format!("xpub_export {derivation:?} {network:?}"));
            Ok(None)
        }
    }

    /// What came back whole: the answer of the wallet, as it was.
    fn ok<T: std::fmt::Debug + PartialEq>(got: Result<T, String>, wanted: T) {
        assert_eq!(got, Ok(wanted));
    }

    /// What came back whole: the refusal of the wallet, as it was said.
    fn no<T: std::fmt::Debug + PartialEq>(got: Result<T, String>, wanted: &str) {
        assert_eq!(got, Err(wanted.to_string()));
    }

    /// Every method of `Crypto` asked once through the wrapper, in the order of
    /// `Method::ALL`: what the wallet must be told for each, and what its answer must
    /// come back as. The arguments differ from one another, so that two of them swapped
    /// in a forward are seen. The list is as long as `Method::ALL`: a method added there
    /// does not compile without a row here.
    type Asked = (&'static str, fn(&mut TimedCrypto));

    const ASKED: [Asked; Method::ALL.len()] = [
        (r#"answer "fingerprint" "the args" "regtest""#, |wallet| {
            ok(
                wallet.answer("fingerprint", "the args", "regtest"),
                "answer".into(),
            )
        }),
        (r#"sign_message "m/0 sign me" "main""#, |wallet| {
            ok(
                wallet.sign_message("m/0 sign me", "main"),
                "sign_message".into(),
            )
        }),
        (r#"show_message "m/84h/0h sign this" "testnet""#, |wallet| {
            no(
                wallet.show_message("m/84h/0h sign this", "testnet"),
                "refused",
            )
        }),
        (r#"wallet_address "Registered" 3 1 "signet""#, |wallet| {
            ok(wallet.wallet_address("Registered", 3, 1, "signet"), None)
        }),
        (
            r#"show_address "showaddr" "wpkh m/84h/1h/0h/0/0" "regtest""#,
            |wallet| {
                ok(
                    wallet.show_address("showaddr", "wpkh m/84h/1h/0h/0/0", "regtest"),
                    None,
                )
            },
        ),
        (r#"slip77"#, |wallet| ok(wallet.slip77(), "slip77".into())),
        (
            r#"check_wallet "Cold storage" "wpkh([73c5da0a/84h/1h/0h])""#,
            |wallet| {
                ok(
                    wallet.check_wallet("Cold storage", "wpkh([73c5da0a/84h/1h/0h])"),
                    true,
                )
            },
        ),
        (
            r#"add_wallet "Savings" "wpkh([73c5da0a/84h/0h/0h])""#,
            |wallet| {
                ok(
                    wallet.add_wallet("Savings", "wpkh([73c5da0a/84h/0h/0h])"),
                    (),
                )
            },
        ),
        (r#"rename_wallet "Savings" "Spending""#, |wallet| {
            wallet.rename_wallet("Savings", "Spending")
        }),
        (r#"remove_wallet "Spending""#, |wallet| {
            wallet.remove_wallet("Spending")
        }),
        (r#"generate 24"#, |wallet| {
            no(wallet.generate(24), "no entropy")
        }),
        (r#"phrase"#, |wallet| ok(wallet.phrase(), "phrase".into())),
        (
            r#"load_mnemonic "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about""#,
            |wallet| {
                ok(wallet.load_mnemonic("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"), ())
            },
        ),
        (
            r#"set_passphrase "correct horse battery staple""#,
            |wallet| {
                no(
                    wallet.set_passphrase("correct horse battery staple"),
                    "correct horse battery staple",
                )
            },
        ),
        (
            r#"mnemonic_is_valid "zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong""#,
            |wallet| {
                assert!(
                    wallet.mnemonic_is_valid("zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong")
                )
            },
        ),
        (r#"load_kept "wallets/default.json""#, |wallet| {
            ok(wallet.load_kept("wallets/default.json"), ())
        }),
        (r#"unload"#, |wallet| wallet.unload()),
        (r#"lock"#, |wallet| wallet.lock()),
        (r#"unlock"#, |wallet| wallet.unlock()),
        (r#"is_locked"#, |wallet| assert!(!wallet.is_locked())),
        (r#"review "cHNidP8BAAA=" "regtest""#, |wallet| {
            ok(wallet.review("cHNidP8BAAA=", "regtest"), Review::default())
        }),
        (r#"sign Provided"#, |wallet| {
            ok(wallet.sign(Sighash::Provided, [0; 32]), "sign".into())
        }),
        (r#"cancel"#, |wallet| wallet.cancel()),
        (r#"seed_qr compact"#, |wallet| {
            ok(
                wallet.seed_qr(SeedQr::Compact),
                Some(("compact".to_string(), b"compact".to_vec())),
            )
        }),
        (r#"bip85 Wif 3"#, |wallet| ok(wallet.bip85(Bip85::Wif, 3), Some("wif".into()))),
        (
            r#"wallet_export "Default""#,
            |wallet| ok(wallet.wallet_export("Default"), Some("wallet_export".into())),
        ),
        (
            r#"xpub_export "m/84h/1h/0h" "regtest""#,
            |wallet| ok(wallet.xpub_export("m/84h/1h/0h", "regtest"), None),
        ),
    ];

    /// A clock a test moves: every reading is the last one plus the next step of its list.
    struct Steps(std::sync::Mutex<(u64, VecDeque<u64>)>);

    impl Steps {
        fn new(steps: &[u64]) -> Self {
            Steps(std::sync::Mutex::new((0, steps.iter().copied().collect())))
        }

        fn reading(&self) -> u64 {
            let mut kept = self.0.lock().unwrap();
            kept.0 += kept.1.pop_front().unwrap_or(0);
            kept.0
        }
    }

    /// The wrapper over the wallet that keeps its calls, with a clock that takes the given
    /// steps, one per reading: a call takes the second of each pair of readings. The third
    /// is where the wallet keeps what it was told.
    fn harness(steps: &[u64]) -> (TimedCrypto, &'static Stats, Arc<Mutex<Vec<String>>>) {
        let stats: &'static Stats = Box::leak(Box::default());
        let steps = Steps::new(steps);
        let clock: Micros = Box::new(move || steps.reading());
        let kept = Arc::new(Mutex::new(Vec::new()));
        (
            TimedCrypto::new(Box::new(Told(kept.clone())), clock, stats),
            stats,
            kept,
        )
    }

    /// What the wallet has been told so far, in order.
    fn told(kept: &Arc<Mutex<Vec<String>>>) -> Vec<String> {
        kept.lock().unwrap().clone()
    }

    /// Every call reaches the wallet with what it came with, and answers what the wallet
    /// answered; the figures say how long each took, and only those that were called.
    #[test]
    fn every_call_is_forwarded_and_timed() {
        let (mut wallet, stats, _) = harness(&[
            7, 5, // answer: began 7, ended 12: 5
            1, 30, // load_mnemonic: 30
            9, 40, // set_passphrase: 40
            2, 3, // show_message: 3
            6, 11, // show_address: 11
            8, 9, // wallet_address: 9
            4, 100, // sign: 100
        ]);
        assert_eq!(
            wallet.answer("fingerprint", "", "regtest"),
            Ok("answer".into())
        );
        assert!(wallet.load_mnemonic("abandon abandon about").is_ok());
        assert_eq!(
            wallet.set_passphrase("correct horse battery staple"),
            Err("correct horse battery staple".to_string())
        );
        assert_eq!(
            wallet.show_message("m/0 sign me", "regtest"),
            Err("refused".to_string())
        );
        assert_eq!(
            wallet.show_address("showaddr", "wpkh m/84h/1h/0h/0/0", "regtest"),
            Ok(None)
        );
        assert_eq!(
            wallet.wallet_address("Registered", 0, 0, "regtest"),
            Ok(None)
        );
        assert_eq!(wallet.sign(Sighash::Provided, [0; 32]), Ok("sign".into()));
        assert_eq!(stats.get(Method::ShowAddress).last_us, 11);
        assert_eq!(stats.get(Method::WalletAddress).calls, 1);
        assert_eq!(
            stats.get(Method::Answer),
            Figures {
                calls: 1,
                last_us: 5,
                worst_us: 5,
                total_us: 5
            }
        );
        assert_eq!(
            stats.get(Method::LoadMnemonic),
            Figures {
                calls: 1,
                last_us: 30,
                worst_us: 30,
                total_us: 30
            }
        );
        assert_eq!(stats.get(Method::Sign).worst_us, 100);
        assert_eq!(stats.get(Method::SetPassphrase).last_us, 40);
        // a method never called keeps its zeroes, and is not said
        assert_eq!(stats.get(Method::Review), Figures::default());
        let said = stats.json();
        let mut names: Vec<&str> = said
            .as_object()
            .unwrap()
            .keys()
            .map(String::as_str)
            .collect();
        names.sort_unstable();
        assert_eq!(
            names,
            [
                "answer",
                "load_mnemonic",
                "set_passphrase",
                "show_address",
                "show_message",
                "sign",
                "wallet_address"
            ]
        );
        assert_eq!(said["sign"]["worst_us"], json!(100));
        assert_eq!(said["answer"]["calls"], json!(1));
    }

    /// Every method of the wallet reaches it once, with what it came with: the method and
    /// each of its arguments, in the order they were given; its answer comes back whole;
    /// and every call is counted under its own method and said under its name. A forward
    /// that swaps two arguments, that loses an answer, or that counts a call under
    /// another method, fails here, where it compiled and passed before (#59).
    #[test]
    fn every_method_reaches_the_wallet_with_what_it_came_with() {
        let (mut wallet, stats, kept) = harness(&[]);
        for (_, ask) in ASKED {
            ask(&mut wallet);
        }
        let told = told(&kept);
        assert_eq!(told.len(), ASKED.len(), "every method is asked once");
        for (at, (said, (wanted, _))) in told.iter().zip(&ASKED).enumerate() {
            assert_eq!(said, wanted, "the call {}, from zero", at);
        }
        for (method, (said, _)) in Method::ALL.iter().zip(ASKED) {
            assert_eq!(
                stats.get(*method).calls,
                1,
                "the figures of {}",
                method.name()
            );
            assert!(
                said.starts_with(method.name()),
                "{said} is not a call of {}",
                method.name()
            );
        }
        let said = stats.json();
        let mut names: Vec<&str> = said
            .as_object()
            .unwrap()
            .keys()
            .map(String::as_str)
            .collect();
        names.sort_unstable();
        let mut wanted: Vec<&str> = Method::ALL.iter().map(|method| method.name()).collect();
        wanted.sort_unstable();
        assert_eq!(names, wanted);
    }

    /// The worst and the total grow with every call; the last is the last.
    #[test]
    fn the_worst_and_the_total_add_up() {
        let (wallet, stats, _) = harness(&[0, 10, 0, 40, 0, 25]);
        let _ = wallet.phrase();
        let _ = wallet.phrase();
        let _ = wallet.phrase();
        assert_eq!(
            stats.get(Method::Phrase),
            Figures {
                calls: 3,
                last_us: 25,
                worst_us: 40,
                total_us: 75
            }
        );
    }

    /// The total outlives its 32 bits: what the low half carries goes to the high half, as a
    /// device that signs for more than 71 minutes needs.
    #[test]
    fn the_total_carries_into_its_high_half() {
        let full = u64::from(u32::MAX);
        let (wallet, stats, _) = harness(&[0, full, 0, 10]);
        let _ = wallet.phrase();
        let _ = wallet.phrase();
        let figures = stats.get(Method::Phrase);
        assert_eq!(figures.total_us, full + 10);
        assert_eq!(figures.worst_us, full);
        assert_eq!(figures.last_us, 10);
    }

    /// The `crypto` field of a status line is said with a wallet and without one: `null`
    /// without, so that a host meets no key on a board that the loopback never shows (#59).
    #[test]
    fn the_crypto_field_is_said_without_a_wallet_too() {
        assert_eq!(Stats::status_field(None), J::Null);
        let (wallet, stats, _) = harness(&[0, 10]);
        let _ = wallet.phrase();
        assert_eq!(
            Stats::status_field(Some(stats)),
            json!({"phrase": {"calls": 1, "last_us": 10, "worst_us": 10, "total_us": 10}})
        );
    }
}
