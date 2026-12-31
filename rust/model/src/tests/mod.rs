//! The tests of the view model of the crate, one module per subject, and the stand-ins they share.

use super::*;

#[cfg(test)]
mod confirmation;
#[cfg(test)]
mod guards;
#[cfg(test)]
mod host_requests;
#[cfg(test)]
mod host_settings;
#[cfg(test)]
mod input_screens;
#[cfg(test)]
mod keypad_order;
#[cfg(test)]
mod literal_rows;
#[cfg(test)]
mod menus;
#[cfg(test)]
mod model;
#[cfg(test)]
mod one_request;
#[cfg(test)]
mod pin_words;
#[cfg(test)]
mod qr_codes;
#[cfg(test)]
mod screen_entry_mutants;
#[cfg(test)]
mod screen_entry_props;
#[cfg(test)]
mod transaction_lines;
#[cfg(test)]
mod wallet_address_line;
#[cfg(test)]
mod wallet_screens;
#[cfg(test)]
mod widgets;
#[cfg(test)]
mod xpub_screen;

/// The model on a state with a wallet of the test behind it.
fn model_with(state: &str, crypto: Box<dyn Crypto>) -> Model {
    Model::with_crypto(
        Spec::load(),
        state,
        BTreeMap::new(),
        Box::new(FixedClock(1)),
        crypto,
    )
}

/// A wallet that reads one transaction at a time and signs only for the digest of what
/// it read, as the wallet of the port does (`RealCrypto::sign`): the digest is a
/// stand-in for SHA-256 of the bytes, another one for another request. What it is asked
/// to sign, it tells in `asked`.
struct Bound {
    read: Option<[u8; 32]>,
    asked: std::sync::Arc<std::sync::Mutex<Vec<[u8; 32]>>>,
}

/// The digest a [`Bound`] wallet gives a request.
fn digest(request: &str) -> [u8; 32] {
    let mut digest = [0u8; 32];
    for (at, byte) in request.bytes().enumerate() {
        digest[at % 32] ^= byte.wrapping_add(at as u8);
    }
    digest
}

impl Bound {
    fn new() -> (Self, std::sync::Arc<std::sync::Mutex<Vec<[u8; 32]>>>) {
        let asked = std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
        (
            Self {
                read: None,
                asked: std::sync::Arc::clone(&asked),
            },
            asked,
        )
    }
}

impl Crypto for Bound {
    fn answer(&self, _command: &str, _args: &str, _network: &str) -> Result<String, String> {
        Ok(String::new())
    }
    fn sign_message(&self, _request: &str, _network: &str) -> Result<String, String> {
        Ok(String::new())
    }
    fn show_message(&self, _request: &str, _network: &str) -> Result<ShownMessage, String> {
        Ok(ShownMessage {
            path: String::new(),
            message: String::new(),
        })
    }
    fn wallet_address(
        &self,
        _wallet: &str,
        _index: u32,
        _branch: u32,
        _network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        Ok(None)
    }
    fn show_address(
        &self,
        _command: &str,
        _args: &str,
        _network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        Ok(None)
    }
    fn slip77(&self) -> Result<String, String> {
        Ok(String::new())
    }
    fn check_wallet(&self, _name: &str, _descriptor: &str) -> Result<bool, String> {
        Ok(false)
    }
    fn add_wallet(&mut self, _name: &str, _descriptor: &str) -> Result<(), String> {
        Ok(())
    }
    fn rename_wallet(&mut self, _from: &str, _to: &str) {}
    fn remove_wallet(&mut self, _name: &str) {}
    fn generate(&mut self, _words: usize) -> Result<String, String> {
        Ok(String::new())
    }
    fn phrase(&self) -> Result<String, String> {
        Ok(String::new())
    }
    fn load_mnemonic(&mut self, _words: &str) -> Result<(), String> {
        Ok(())
    }
    fn set_passphrase(&mut self, _passphrase: &str) -> Result<bool, String> {
        Ok(false)
    }
    fn mnemonic_is_valid(&self, _words: &str) -> bool {
        true
    }
    fn load_kept(&mut self, _from: &str) -> Result<(), String> {
        Ok(())
    }
    fn unload(&mut self) {}
    fn lock(&mut self) {}
    fn unlock(&mut self) {}
    fn is_locked(&self) -> bool {
        false
    }
    fn review(&mut self, psbt: &str, _network: &str) -> Result<Review, String> {
        // the lines the legacy shows, more than one screen holds: a payment, and the input
        self.read = Some(digest(psbt));
        let lines = |what: &str| (0..30).map(|at| format!("{at}: {what}")).collect();
        Ok(Review {
            inputs: 1,
            summary: String::from("0.10000000 tBTC\nfrom \"Default\""),
            page: lines("0.09000000 tBTC to bcrt1q"),
            page2: lines("0.10000000 tBTC from Default"),
            digest: digest(psbt),
            ..Review::default()
        })
    }
    fn sign(&mut self, _sighash: Sighash, confirmed: [u8; 32]) -> Result<String, String> {
        self.asked.lock().unwrap().push(confirmed);
        if self.read == Some(confirmed) {
            Ok("signed".into())
        } else {
            Err(format!("error: {ANOTHER_TRANSACTION}"))
        }
    }
    fn cancel(&mut self) {
        self.read = None;
    }
}

/// The model on the confirmation of a transaction a [`Bound`] wallet read from
/// `request`, and what that wallet was asked to sign.
fn over(request: &str) -> (Model, std::sync::Arc<std::sync::Mutex<Vec<[u8; 32]>>>) {
    let (wallet, asked) = Bound::new();
    let mut model = model_with("menu.main", Box::new(wallet));
    assert_eq!(
        model.host_begin(request).expect("a screen").state,
        "tx.confirm",
        "{request}"
    );
    (model, asked)
}

fn vm_of(state: &str) -> (Model, ScreenWidgets) {
    let spec = Spec::load();
    let model = Model::new(spec, state, BTreeMap::new());
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    (model, vm)
}

/// A clock that always says the same time.
struct FixedClock(u64);

impl Clock for FixedClock {
    fn now_ns(&mut self) -> u64 {
        self.0
    }
}
