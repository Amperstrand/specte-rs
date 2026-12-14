use super::*;
use std::collections::VecDeque;
use std::format;
use std::string::ToString;
use std::sync::{Arc, Mutex};
use std::vec::Vec;

mod figures;
mod forwarding;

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
        Ok(Some((
            form.name().to_string(),
            form.name().as_bytes().to_vec(),
        )))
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
