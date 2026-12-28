//! What the host gets in every place of a session, with the real wallet and with the recorded
//! answers behind the model: the negative assertions, and the page in the tree that holds the
//! table of every answer
//! (`docs/research/experiments/2026-12-10-host-session-matrix/rust-model.md`, written by
//! `the_page_in_the_tree_is_what_the_model_answers` with `SPECTE_WRITE_MATRIX=1`). The places
//! and the requests are those of `rust/model/tests/support/commands.rs`, which the tests of the
//! model replay too.

mod support {
    include!("../../model/tests/support/commands.rs");
}
use specte_crypto::{OsEntropy, RealCrypto};
use specte_model::*;
use specte_wallet::network::Network;
use std::sync::{Arc, Mutex, OnceLock};
use support::*;

/// The page this test writes (`SPECTE_WRITE_MATRIX=1`) and compares the tree to.
const PAGE: &str = concat!(
    env!("CARGO_MANIFEST_DIR"),
    "/../../docs/research/experiments/2026-12-10-host-session-matrix/rust-model.md"
);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Wallet {
    /// `specte-crypto`: the key of the stories, derived and signing.
    Real,
    /// The recorded answers of the spec: no key, the example answers.
    Recorded,
}

const WALLETS: [Wallet; 2] = [Wallet::Real, Wallet::Recorded];

/// The places where the host is heard.
const OPEN: [Place; 3] = [Place::EnteredNoKey, Place::Unlocked, Place::UnlockedAgain];

fn real(_: &Spec) -> Box<dyn Crypto> {
    Box::new(RealCrypto::with_entropy(
        Network::Regtest,
        Box::new(OsEntropy),
    ))
}

fn recorded(spec: &Spec) -> Box<dyn Crypto> {
    Box::new(VectorCrypto::new(spec))
}

/// The clock of the host.
fn clock() -> Box<dyn Clock> {
    Box::new(SystemClock)
}

fn wallet_of(wallet: Wallet) -> &'static dyn Fn(&Spec) -> Box<dyn Crypto> {
    match wallet {
        Wallet::Real => &real,
        Wallet::Recorded => &recorded,
    }
}

/// An address of the default wallet at index 0, as the real wallet answers it.
fn first_address() -> &'static str {
    static FIRST: OnceLock<String> = OnceLock::new();
    FIRST.get_or_init(|| {
        asked(
            &mut at(Place::Unlocked, &real, clock),
            "showaddr wpkh m/84h/1h/0h/0/0",
            "Close",
        )
        .1
    })
}

fn table() -> Vec<(&'static str, String)> {
    commands(first_address())
}

/// What an answer is, so that the table says the same of the real wallet whatever its entropy
/// and whatever the signature: the kind of the answer, and the error lines as they are.
fn kind(answer: &str) -> String {
    let line = answer.lines().next().unwrap_or("");
    let cut = |text: &str| text.chars().take(72).collect::<String>();
    let base64 = |text: &str| {
        !text.is_empty()
            && text
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"+/=\n".contains(&b))
    };
    if answer.starts_with("error:") {
        return cut(line);
    }
    if answer.starts_with("cHN") {
        return match specte_wallet::psbt::decode_base64(answer) {
            Ok(psbt)
                if psbt.inputs.iter().any(|i| {
                    !i.partial_sigs.is_empty()
                        || i.final_script_sig.is_some()
                        || i.final_script_witness.is_some()
                }) =>
            {
                String::from("a signed psbt")
            }
            Ok(_) => String::from("the psbt, not signed"),
            Err(_) => format!(
                "a psbt that does not decode ({})",
                cut(&answer.chars().take(12).collect::<String>())
            ),
        };
    }
    for starts in ["tpub", "xpub", "upub", "vpub"] {
        if answer.starts_with(starts) {
            return format!("xpub ({} chars)", answer.trim_end().len());
        }
    }
    let trimmed = answer.trim_end();
    if trimmed.len() == 8
        && trimmed
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
    {
        return format!("the fingerprint {trimmed}");
    }
    if ["bcrt1", "bc1", "tb1"]
        .iter()
        .any(|starts| answer.starts_with(starts))
    {
        return format!("the address {trimmed}");
    }
    if base64(trimmed) && (84..=96).contains(&trimmed.len()) {
        return format!("a signature (base64, {} chars)", trimmed.len());
    }
    if trimmed.len() == 52 && base64(trimmed) {
        return String::from("a wif");
    }
    if !trimmed.is_empty()
        && trimmed.len().is_multiple_of(2)
        && trimmed.bytes().all(|b| b.is_ascii_hexdigit())
    {
        return format!("{} hex chars", trimmed.len());
    }
    let words: Vec<&str> = trimmed.split_whitespace().collect();
    if (12..=24).contains(&words.len())
        && words
            .iter()
            .all(|w| w.chars().all(|c| c.is_ascii_lowercase()))
    {
        return String::from("A MNEMONIC");
    }
    cut(trimmed)
}

/// The request of a command of the table.
fn request_of(cmd: &str) -> String {
    table()
        .into_iter()
        .find(|(c, _)| *c == cmd)
        .expect("a command of the table")
        .1
}

/// The answer to a command in a place, when the user taps `label`: the first screen the
/// request opened, if any, and the answer.
fn cell(wallet: Wallet, place: Place, cmd: &str, label: &str) -> (Option<String>, String) {
    let mut model = at(place, wallet_of(wallet), clock);
    asked(&mut model, &request_of(cmd), label)
}

/// A long request in a cell of the table.
fn short(text: &str) -> String {
    if text.starts_with("sign cHN") {
        return String::from("`sign cHNidP8B…` (the example of the table)");
    }
    if text.len() > 64 {
        return format!("`{}…`", text.chars().take(40).collect::<String>());
    }
    format!("`{text}`")
}

/// The page of the tree: every command in every place, for each wallet.
fn page() -> String {
    let mut out = String::new();
    out.push_str(
        "# What the host gets in every place of a session: the Rust model\n\n\
         Generated by `cargo test -p specte-crypto --test session_authz` (written with \
         `SPECTE_WRITE_MATRIX=1`, compared otherwise). Do not edit: the test fails when the \
         model answers something else. The legacy column, with file and line, and the \
         differences are in `../2026-12-10-host-commands-by-session-state.md`. The places \
         and the requests: `rust/model/tests/support/commands.rs`. `refused` is the gate of the \
         model; `error: Device is locked` in an open place is the answer of a wallet that has \
         no key.\n",
    );
    for wallet in WALLETS {
        out.push_str(&format!(
            "\n## The {} wallet\n\nClosed to its host in {} places (`{}`): every one of the eighteen commands answers \
             `error: Device is locked`, no screen opens and the wallet is asked nothing.\n\n| command | request |",
            if wallet == Wallet::Real { "real" } else { "recorded" },
            CLOSED.len(),
            CLOSED.iter().map(|p| slug(*p)).collect::<Vec<_>>().join("`, `")
        ));
        for place in PLACES {
            out.push_str(&format!(" {} |", slug(place)));
        }
        out.push_str("\n|---|---|");
        for _ in PLACES {
            out.push_str("---|");
        }
        out.push('\n');
        for (cmd, request) in table() {
            out.push_str(&format!("| {cmd} | {} |", short(&request)));
            for place in PLACES {
                let (screen, answer) = cell(wallet, place, cmd, go(cmd));
                let said = match screen {
                    Some(screen) => format!("`{screen}`: {}", kind(&answer)),
                    None if answer == REFUSAL && CLOSED.contains(&place) => String::from("refused"),
                    None => kind(&answer),
                };
                out.push_str(&format!(" {said} |"));
            }
            out.push('\n');
        }
        out.push_str("\n### The open places, in words\n\nWhat the request gets when the user takes it on, and when they back out of it.\n\n| command | request |");
        for place in OPEN {
            out.push_str(&format!(" {} |", slug(place)));
        }
        out.push_str("\n|---|---|");
        for _ in OPEN {
            out.push_str("---|");
        }
        out.push('\n');
        for (cmd, request) in table() {
            out.push_str(&format!("| {cmd} | {} |", short(&request)));
            for place in OPEN {
                let (_, taken) = cell(wallet, place, cmd, go(cmd));
                let mut said = format!("`{}`: {}", go(cmd), kind(&taken).replace('|', "\\|"));
                if leave(cmd) != go(cmd) {
                    let (_, left) = cell(wallet, place, cmd, leave(cmd));
                    said.push_str(&format!(
                        "; `{}`: {}",
                        leave(cmd),
                        kind(&left).replace('|', "\\|")
                    ));
                }
                out.push_str(&format!(" {said} |"));
            }
            out.push('\n');
        }
    }
    out
}

#[test]
fn the_page_in_the_tree_is_what_the_model_answers() {
    let page = page();
    let path = std::path::Path::new(PAGE);
    if std::env::var("SPECTE_WRITE_MATRIX").is_ok() {
        std::fs::create_dir_all(path.parent().expect("the folder of the page"))
            .expect("the folder of the page");
        std::fs::write(path, &page).expect("the page is written");
        return;
    }
    let in_tree = std::fs::read_to_string(path).unwrap_or_else(|e| panic!("{} is not in the tree ({e}): run this test with SPECTE_WRITE_MATRIX=1 and commit the page", path.display()));
    let first = page
        .lines()
        .zip(in_tree.lines())
        .position(|(a, b)| a != b)
        .map_or(0, |at| at + 1);
    assert!(
        page == in_tree,
        "{} is not what the model answers (first difference at line {}): run this test with SPECTE_WRITE_MATRIX=1 and read the change before you commit it",
        path.display(),
        first
    );
}

#[test]
fn every_command_is_refused_while_the_device_is_closed() {
    // no signature, no xpub, no fingerprint, no descriptor and no mnemonic: the refusal alone
    for wallet in WALLETS {
        for place in CLOSED {
            for (cmd, request) in table() {
                let mut model = at(place, wallet_of(wallet), clock);
                let state = model.state.clone();
                let screens = model.trace.len();
                let (screen, answer) = asked(&mut model, &request, go(cmd));
                assert_eq!(answer, REFUSAL, "{wallet:?}, {cmd}, {}", slug(place));
                assert_eq!(screen, None, "{wallet:?}, {cmd}, {}", slug(place));
                assert_eq!(model.state, state, "{wallet:?}, {cmd}, {}", slug(place));
                assert_eq!(
                    model.trace.len(),
                    screens,
                    "{wallet:?}, {cmd} drew a screen, {}",
                    slug(place)
                );
                assert!(
                    !model.in_host_request(),
                    "{wallet:?}, {cmd}, {}",
                    slug(place)
                );
            }
        }
    }
}

/// The real wallet, behind a pen: every call of the model is written down.
#[derive(Clone)]
struct Spy {
    wallet: Arc<Mutex<RealCrypto>>,
    calls: Arc<Mutex<Vec<String>>>,
}

impl Spy {
    fn pair() -> (Spy, Arc<Mutex<Vec<String>>>, Arc<Mutex<RealCrypto>>) {
        let spy = Spy {
            wallet: Arc::new(Mutex::new(RealCrypto::with_entropy(
                Network::Regtest,
                Box::new(OsEntropy),
            ))),
            calls: Arc::new(Mutex::new(Vec::new())),
        };
        (spy.clone(), spy.calls.clone(), spy.wallet.clone())
    }
    fn behind(spy: &Spy) -> impl Fn(&Spec) -> Box<dyn Crypto> + '_ {
        move |_| Box::new(spy.clone())
    }
}

macro_rules! through {
    ($self:ident, $call:literal, $method:ident($($arg:expr),*)) => {{
        $self.calls.lock().unwrap().push(String::from($call));
        Crypto::$method(&*$self.wallet.lock().unwrap(), $($arg),*)
    }};
}

macro_rules! through_mut {
    ($self:ident, $call:literal, $method:ident($($arg:expr),*)) => {{
        $self.calls.lock().unwrap().push(String::from($call));
        Crypto::$method(&mut *$self.wallet.lock().unwrap(), $($arg),*)
    }};
}

impl Crypto for Spy {
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        through!(self, "answer", answer(command, args, network))
    }
    fn sign_message(&self, request: &str, network: &str) -> Result<String, String> {
        through!(self, "sign_message", sign_message(request, network))
    }
    fn show_message(&self, request: &str, network: &str) -> Result<ShownMessage, String> {
        through!(self, "show_message", show_message(request, network))
    }
    fn wallet_address(
        &self,
        wallet: &str,
        index: u32,
        branch: u32,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        through!(
            self,
            "wallet_address",
            wallet_address(wallet, index, branch, network)
        )
    }
    fn show_address(
        &self,
        command: &str,
        args: &str,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        through!(self, "show_address", show_address(command, args, network))
    }
    fn slip77(&self) -> Result<String, String> {
        through!(self, "slip77", slip77())
    }
    fn check_wallet(&self, name: &str, descriptor: &str) -> Result<bool, String> {
        through!(self, "check_wallet", check_wallet(name, descriptor))
    }
    fn add_wallet(&mut self, name: &str, descriptor: &str) -> Result<(), String> {
        through_mut!(self, "add_wallet", add_wallet(name, descriptor))
    }
    fn rename_wallet(&mut self, from: &str, to: &str) {
        through_mut!(self, "rename_wallet", rename_wallet(from, to))
    }
    fn remove_wallet(&mut self, name: &str) {
        through_mut!(self, "remove_wallet", remove_wallet(name))
    }
    fn generate(&mut self, words: usize) -> Result<String, String> {
        through_mut!(self, "generate", generate(words))
    }
    fn phrase(&self) -> Result<String, String> {
        through!(self, "phrase", phrase())
    }
    fn load_mnemonic(&mut self, words: &str) -> Result<(), String> {
        through_mut!(self, "load_mnemonic", load_mnemonic(words))
    }
    fn set_passphrase(&mut self, passphrase: &str) -> Result<bool, String> {
        through_mut!(self, "set_passphrase", set_passphrase(passphrase))
    }
    fn mnemonic_is_valid(&self, words: &str) -> bool {
        through!(self, "mnemonic_is_valid", mnemonic_is_valid(words))
    }
    fn load_kept(&mut self, from: &str) -> Result<(), String> {
        through_mut!(self, "load_kept", load_kept(from))
    }
    fn unload(&mut self) {
        through_mut!(self, "unload", unload())
    }
    fn lock(&mut self) {
        through_mut!(self, "lock", lock())
    }
    fn unlock(&mut self) {
        through_mut!(self, "unlock", unlock())
    }
    fn is_locked(&self) -> bool {
        self.wallet.lock().unwrap().is_locked()
    }
    fn review(&mut self, psbt: &str, network: &str) -> Result<Review, String> {
        through_mut!(self, "review", review(psbt, network))
    }
    fn sign(&mut self, sighash: Sighash, confirmed: [u8; 32]) -> Result<String, String> {
        through_mut!(self, "sign", sign(sighash, confirmed))
    }
    fn cancel(&mut self) {
        through_mut!(self, "cancel", cancel())
    }
}

#[test]
fn the_wallet_is_asked_nothing_while_the_device_is_closed() {
    // not the words of an import, not a label, not a signature, not a derivation: the gate of
    // the model stands before every call of the wallet
    for place in CLOSED {
        let (spy, calls, _) = Spy::pair();
        let mut model = at(place, &Spy::behind(&spy), clock);
        calls.lock().unwrap().clear();
        for (cmd, request) in table() {
            let (screen, answer) = asked(&mut model, &request, go(cmd));
            assert_eq!(answer, REFUSAL, "{cmd}, {}", slug(place));
            assert_eq!(screen, None, "{cmd}, {}", slug(place));
            assert!(
                calls.lock().unwrap().is_empty(),
                "{cmd} at {} asked the wallet: {:?}",
                slug(place),
                calls.lock().unwrap()
            );
        }
    }
}

#[test]
fn no_key_is_loaded_and_nothing_is_signed_before_the_pin() {
    let (spy, calls, _) = Spy::pair();
    let mut model = at(Place::PinSetLocked, &Spy::behind(&spy), clock);
    calls.lock().unwrap().clear();
    // the three ways a host brings a key, then the signature
    for request in [
        WORDS.to_string(),
        format!("bip39: {WORDS}"),
        format!("set_mnemonic {WORDS}"),
        SIGN.to_string(),
    ] {
        let (screen, answer) = asked(&mut model, &request, "Confirm");
        assert_eq!(answer, REFUSAL, "{request}");
        assert_eq!(screen, None, "{request}");
    }
    assert_eq!(model.state, "pin.enter");
    assert!(
        calls.lock().unwrap().is_empty(),
        "{:?}",
        calls.lock().unwrap()
    );
    // the PIN opens the device, and no key came of it: nothing is answered for a key
    pin(&mut model, PIN);
    assert_eq!(model.state, "menu.init");
    let answer = asked(&mut model, "fingerprint", "Confirm").1;
    assert!(answer.starts_with("error:"), "{answer}");
    let answer = asked(&mut model, SIGN, "Confirm").1;
    assert!(answer.starts_with("error:"), "{answer}");
}

/// The commands that open a screen the user answers.
const ASKED: [&str; 9] = [
    "sign",
    "showaddr",
    "verify_address",
    "signmessage",
    "setlabel",
    "slip77",
    "backup",
    "import_mnemonic",
    "addwallet",
];

#[test]
fn a_request_the_user_did_not_confirm_signs_nothing_and_changes_nothing() {
    // the control: confirmed, the request is signed
    let mut model = at(Place::Unlocked, &real, clock);
    let (screen, signed) = asked(&mut model, SIGN, "Confirm");
    assert_eq!(screen.as_deref(), Some("tx.confirm"));
    assert_eq!(kind(&signed), "a signed psbt", "{signed}");
    for cmd in ASKED {
        let (spy, _, wallet) = Spy::pair();
        let mut model = at(Place::Unlocked, &Spy::behind(&spy), clock);
        // a backup and an import bring another key: had their Cancel loaded it, the
        // fingerprint below would not be the one of the device
        let request = request_of(cmd).replace(WORDS, OTHER_WORDS);
        let (screen, answer) = asked(&mut model, &request, leave(cmd));
        assert!(screen.is_some(), "{cmd} opens no screen");
        assert!(!model.in_host_request(), "{cmd} is still open");
        let said = kind(&answer);
        assert!(
            !said.starts_with("a signed psbt")
                && !said.starts_with("a signature")
                && !said.starts_with("a wif")
                && said != "A MNEMONIC",
            "{cmd}: {answer}"
        );
        assert!(
            !answer.contains(XPUB) && !answer.contains(WORDS),
            "{cmd}: {answer}"
        );
        assert!(
            wallet.lock().unwrap().held().is_none(),
            "{cmd}: something is left to sign"
        );
        // the key, the wallets and the label are what they were
        assert_eq!(
            asked(&mut model, "fingerprint", "Confirm").1,
            FINGERPRINT,
            "{cmd}"
        );
        assert_eq!(
            asked(&mut model, "listwallets", "Confirm").1,
            "[\"Default\"]",
            "{cmd}"
        );
        assert_eq!(model.str_var("label"), "Specter-DIY", "{cmd}");
    }
}

#[test]
fn what_was_read_before_a_lock_is_not_signed_after_it() {
    // the wallet alone: read, locked, unlocked: nothing is left to sign. The same after a
    // wallet is added, and after the key changes
    let psbt = SIGN.strip_prefix("sign ").expect("the psbt");
    let mut wallet = RealCrypto::with_entropy(Network::Regtest, Box::new(OsEntropy));
    wallet.load_mnemonic(WORDS).expect("the key");
    assert!(wallet.review(psbt, "regtest").is_ok());
    wallet.lock();
    wallet.unlock();
    assert!(
        wallet.held().is_none(),
        "a transaction read for the signature before the lock is not signed after it"
    );
    assert!(wallet.review(psbt, "regtest").is_ok());
    wallet
        .add_wallet(
            "Another",
            &format!("wpkh([{FINGERPRINT}/44h/1h/0h]{XPUB}/0/*)"),
        )
        .expect("a wallet is added");
    assert!(
        wallet.held().is_none(),
        "a transaction read before a wallet is added is not signed after it"
    );
    assert!(wallet.review(psbt, "regtest").is_ok());
    wallet.load_mnemonic(OTHER_WORDS).expect("another key");
    assert!(
        wallet.held().is_none(),
        "a transaction read for a key is not signed after another one is loaded"
    );
    // on the device: the popup of a request is modal, the device cannot be locked under it
    let mut model = at(Place::Unlocked, &real, clock);
    assert!(model.host_begin(SIGN).is_some());
    let state = model.state.clone();
    assert!(model.act(&Action::Click("Lock device".into())).is_err());
    assert_eq!(model.state, state);
    assert!(model.in_host_request());
}

/// A sign request is read and waits; another request comes: it is not begun (`Device is
/// busy`), the first is not over and nothing of it is signed. The user backs out of it: it
/// is over, and nothing of it is signed either. The address a request answers when its
/// screen closes is not answered for another request: none is begun under that screen, and
/// the one after it has its own answer.
#[test]
fn a_request_is_over_when_the_user_ends_it_not_when_the_next_one_arrives() {
    let (spy, _, wallet) = Spy::pair();
    let mut model = at(Place::Unlocked, &Spy::behind(&spy), clock);
    // a sign request is read and waits; another request comes
    assert!(model.host_begin(SIGN).is_some());
    let waiting = model.state.clone();
    let (screen, answer) = asked(&mut model, "getlabel", "Confirm");
    assert_eq!(
        (screen.as_deref(), answer.as_str()),
        (None, "`Confirm` is refused: Device is busy"),
        "the next request is not begun"
    );
    assert_eq!(model.state, waiting, "the screen of the first is still up");
    assert!(model.in_host_request(), "the first is not over");
    // the user backs out of it: it is over, and nothing of it is signed
    tap(&mut model, "Cancel");
    assert!(!model.in_host_request());
    assert!(
        wallet.lock().unwrap().held().is_none(),
        "nothing of the request that is over is signed"
    );

    // the address a request answers when its screen closes is not answered for another request
    assert!(model.host_begin("showaddr wpkh m/84h/1h/0h/0/0").is_some());
    let (screen, answer) = asked(&mut model, "fingerprint", "Confirm");
    assert_eq!(
        (screen.as_deref(), answer.as_str()),
        (None, "`Confirm` is refused: Device is busy"),
        "no request is begun under the screen of the address"
    );
    tap(&mut model, go("showaddr"));
    let (_, answer) = asked(&mut model, "fingerprint", "Confirm");
    assert_eq!(answer, FINGERPRINT, "{answer}");
    assert_ne!(answer, first_address());
}

/// The answer is for the key that is unlocked now. Another key does not come by a later
/// request while a sign request waits: that request is not begun, and the key is the one
/// before. The request over, a later one loads the other key when the user confirms it, and
/// what was read for the key before is signed by no key.
#[test]
fn the_answer_is_for_the_key_that_is_unlocked_now() {
    let (spy, _, wallet) = Spy::pair();
    let mut model = at(Place::Unlocked, &Spy::behind(&spy), clock);
    assert!(model.host_begin(SIGN).is_some());
    // another key by a later request: not begun while the sign request waits
    let (screen, answer) = asked(&mut model, OTHER_WORDS, "Confirm");
    assert_eq!(
        (screen.as_deref(), answer.as_str()),
        (None, "`Confirm` is refused: Device is busy")
    );
    assert!(model.in_host_request(), "the sign request still waits");
    // the sign request over: the key is the one before, and a later request loads the other,
    // when the user confirms it
    tap(&mut model, "Cancel");
    assert_eq!(asked(&mut model, "fingerprint", "Confirm").1, FINGERPRINT);
    let (_, answer) = asked(&mut model, OTHER_WORDS, "Confirm");
    assert!(!answer.starts_with("error"), "{answer}");
    let other = asked(&mut model, "fingerprint", "Confirm").1;
    assert_ne!(other, FINGERPRINT);
    assert_ne!(asked(&mut model, "xpub m/44h/1h/0h", "Confirm").1, XPUB);
    assert!(
        wallet.lock().unwrap().held().is_none(),
        "what was read for the key before is signed by no key"
    );
    // locked: nothing of the key loaded now is answered, and nothing of the key before
    tap(&mut model, "Lock device");
    for (cmd, request) in table() {
        assert_eq!(asked(&mut model, &request, go(cmd)).1, REFUSAL, "{cmd}");
    }
    // unlocked again: the answers of the key that is unlocked now
    pin(&mut model, PIN);
    assert_eq!(asked(&mut model, "fingerprint", "Confirm").1, other);
}

#[test]
fn after_a_wipe_the_key_is_gone_and_the_device_is_closed() {
    let mut model = at(Place::AfterReset, &real, clock);
    for (cmd, request) in table() {
        let (screen, answer) = asked(&mut model, &request, go(cmd));
        assert_eq!(answer, REFUSAL, "{cmd}");
        assert_eq!(screen, None, "{cmd}");
    }
    // a new PIN: no key is behind it
    pin(&mut model, PIN);
    pin(&mut model, PIN);
    assert_eq!(model.state, "menu.init");
    let answer = asked(&mut model, "fingerprint", "Confirm").1;
    assert!(answer.starts_with("error:"), "{answer}");
    let answer = asked(&mut model, "showaddr wpkh m/84h/1h/0h/0/0", "Close").1;
    assert!(answer.starts_with("error:"), "{answer}");
}

#[test]
fn the_way_to_another_smartcard_closes_the_device_until_the_pin() {
    // the keystore of a card locks itself before it asks for the PIN of the card that is in
    // place: `lock`, `unlock`, `lock` again (src/keystore/memorycard.py:415-417). The wallet
    // is asked that lock, and nothing else until the PIN
    let (spy, calls, wallet) = Spy::pair();
    let mut model = at(Place::Unlocked, &Spy::behind(&spy), clock);
    to_card_switch(&mut model);
    calls.lock().unwrap().clear();
    tap(&mut model, "Confirm");
    assert_eq!(model.state, "pin.enter");
    assert_eq!(
        *calls.lock().unwrap(),
        ["lock"],
        "what the wallet was asked"
    );
    for (cmd, request) in table() {
        let (screen, answer) = asked(&mut model, &request, go(cmd));
        assert_eq!(answer, REFUSAL, "{cmd}");
        assert_eq!(screen, None, "{cmd}");
    }
    assert_eq!(
        *calls.lock().unwrap(),
        ["lock"],
        "what the wallet was asked on the PIN pad"
    );
    assert!(
        wallet.lock().unwrap().held().is_none(),
        "something is left to sign"
    );
    pin(&mut model, PIN);
    assert!(!model.host_closed());
    assert_eq!(asked(&mut model, "fingerprint", "Confirm").1, FINGERPRINT);
}

#[test]
fn the_export_asks_for_the_pin_with_the_device_closed() {
    let mut model = at(Place::ExportPin, &real, clock);
    for (cmd, request) in table() {
        let (screen, answer) = asked(&mut model, &request, go(cmd));
        assert_eq!(answer, REFUSAL, "{cmd}");
        assert_eq!(screen, None, "{cmd}");
    }
    pin(&mut model, PIN);
    assert_eq!(model.state, "mnemonic.export");
    assert_eq!(asked(&mut model, "fingerprint", "Confirm").1, FINGERPRINT);
}

#[test]
fn locked_wallet_refuses_wallet_mutations_saved_export_and_sign() {
    let psbt = SIGN.strip_prefix("sign ").expect("the psbt");
    let mut wallet = RealCrypto::with_entropy(Network::Regtest, Box::new(OsEntropy));
    wallet.load_mnemonic(WORDS).expect("the key");
    wallet
        .add_wallet(
            "Another",
            &format!("wpkh([{FINGERPRINT}/44h/1h/0h]{XPUB}/0/*)"),
        )
        .expect("a wallet is added");
    let review = wallet.review(psbt, "regtest").expect("reviewed");
    wallet.lock();
    wallet.rename_wallet("Default", "Renamed");
    wallet.remove_wallet("Another");
    assert_eq!(wallet.wallets(), ["Default", "Another"]);
    assert_eq!(
        wallet.sign(Sighash::Provided, review.digest),
        Err(String::from(REFUSAL))
    );
    assert_eq!(
        wallet.sign(Sighash::Provided, [0; 32]),
        Err(String::from(REFUSAL))
    );
    assert_eq!(
        wallet.saved(Saved::WalletDescriptor { wallet: "Default" }, "regtest"),
        Err(String::from(REFUSAL))
    );
    wallet.unlock();
    assert_eq!(wallet.wallets(), ["Default", "Another"]);
    assert_eq!(
        wallet.sign(Sighash::Provided, review.digest),
        Err(String::from("error: Nothing to sign"))
    );
}

/// The prompt of a message signature shows the text the legacy shows, and nothing else
/// (src/apps/signmessage/signmessage.py:62-68): a message that is text, between two rules;
/// one that is not, as `Hex message:` with its hex. The spec said both shapes in one
/// string, and the screen showed the second as a note at the end of the first.
#[test]
fn the_prompt_of_a_message_signature_shows_the_text_of_the_legacy() {
    for (request, shown) in [
        (
            "signmessage m/0/1 ascii:hello",
            "Message:\n\n__________________________________\nhello\n__________________________________",
        ),
        ("signmessage m/0/1 base64:AP8A", "Hex message:\n\n00ff00"),
    ] {
        let mut model = at(Place::Unlocked, &real, clock);
        let first = model.host_begin(request).expect("the prompt opens");
        assert_eq!(first.state, "prompt.signmessage");
        assert_eq!(first.message, shown, "{request}");
        assert_eq!(model.snapshot().message, shown, "{request}");
    }
}
