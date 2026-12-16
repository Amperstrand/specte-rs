//! The card behind the seam: what the legacy writes is written, under its name, and what
//! fails shows the error of the legacy (#136).
//!
//! Every test here drives the model with the recorded answers and a card of its own, then
//! reads the card back. The recorded answers stand in for the wallet: the content of a file
//! is then the stand-in's, and the journal says so (`tests/fallbacks.json` counts it). What
//! is the model's own is checked here: the name of every file, the moment of the write, the
//! question before a file that is there already, the error when the card refuses, and that
//! no success is shown without a file. What the real wallet writes is checked against the
//! legacy itself in `rust/board/tools/test_sdcard.py`, with the DOS tools reading the card.

use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};

use serde_json::Value as J;
use specte_model::*;

const OK: &str = "\u{F00C}";
const SAVE_KEY: &str = "\u{F0C7} Save to SD";
const BACK: &str = "\u{F053} Back";
const CANCEL: &str = "Cancel";
const CONFIRM: &str = "Confirm";
const DESCRIPTOR: &str = "{\"descriptor\": \"<descriptor with checksum>\", \"label\": \"Default\"}";
/// The file of one key with the recorded answers: the origin as the legacy builds it, and a
/// key of the shape (the version of the account type is recorded nowhere).
const ONE_KEY: &str = "[73c5da0a/84h/1h/0h]<xpub in the version of its account type>";
const ACCOUNT: &str = "[73c5da0a/84h/1h/0h]<xpub>\n[73c5da0a/86h/1h/0h]<xpub>\n[73c5da0a/49h/1h/0h]<xpub>\n[73c5da0a/44h/1h/0h]<xpub>\n[73c5da0a/48h/1h/0h/1h]<xpub>\n[73c5da0a/48h/1h/0h/2h]<xpub>\n";

/// The account file of the stand-in for an account: the six keys of the account.
fn account(account: u32) -> String {
    ["84", "86", "49", "44"]
        .iter()
        .map(|purpose| format!("[73c5da0a/{purpose}h/1h/{account}h]<xpub>\n"))
        .chain(
            [1, 2]
                .iter()
                .map(|last| format!("[73c5da0a/48h/1h/{account}h/{last}h]<xpub>\n")),
        )
        .collect()
}

/// What the card of the test holds and was asked: shared between the card the model has
/// and the test that reads it back.
#[derive(Default)]
struct Held {
    card: MemoryCard,
    /// Every write the model asked for, written or refused.
    writes: Vec<(String, Vec<u8>)>,
}

/// A card for the tests: the memory card of the crate behind a handle the test keeps,
/// told how to fail.
#[derive(Clone, Default)]
struct Told {
    held: Arc<Mutex<Held>>,
    /// The call of `write` (from 1) that fails, and how.
    fail_at: Option<(usize, StorageError)>,
    /// There, and not to be read: every call but `present` answers `Corrupt`.
    corrupt: bool,
}

impl Told {
    fn failing(at: usize, error: StorageError) -> Told {
        Told {
            fail_at: Some((at, error)),
            ..Told::default()
        }
    }
    fn corrupt() -> Told {
        Told {
            corrupt: true,
            ..Told::default()
        }
    }
    /// A card that holds files already: what an earlier session left on it.
    fn holding(files: &[(&str, &str)]) -> Told {
        let held: Handle = Arc::default();
        for (name, bytes) in files {
            held.lock()
                .expect("the card")
                .card
                .write(name, bytes.as_bytes())
                .expect("written");
        }
        Told {
            held,
            ..Told::default()
        }
    }
}

/// The test's own handle on what the card holds.
type Handle = Arc<Mutex<Held>>;

trait Read {
    fn names(&self) -> Vec<String>;
    fn bytes(&self, name: &str) -> String;
    fn writes(&self) -> Vec<(String, Vec<u8>)>;
}

impl Read for Handle {
    fn names(&self) -> Vec<String> {
        self.lock()
            .expect("the card")
            .card
            .list()
            .expect("listed")
            .into_iter()
            .map(|entry| entry.name)
            .collect()
    }
    fn bytes(&self, name: &str) -> String {
        String::from_utf8(
            self.lock()
                .expect("the card")
                .card
                .read(name)
                .expect("read"),
        )
        .expect("text")
    }
    fn writes(&self) -> Vec<(String, Vec<u8>)> {
        self.lock().expect("the card").writes.clone()
    }
}

impl Storage for Told {
    fn present(&mut self) -> bool {
        self.held.lock().expect("the card").card.present()
    }
    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        if self.corrupt {
            return Err(StorageError::Corrupt);
        }
        self.held.lock().expect("the card").card.list()
    }
    fn list_dir(&mut self, path: &str) -> Result<Vec<Entry>, StorageError> {
        if self.corrupt {
            return Err(StorageError::Corrupt);
        }
        self.held.lock().expect("the card").card.list_dir(path)
    }
    fn exists(&mut self, name: &str) -> Result<bool, StorageError> {
        if self.corrupt {
            return Err(StorageError::Corrupt);
        }
        self.held.lock().expect("the card").card.exists(name)
    }
    fn read(&mut self, name: &str) -> Result<Vec<u8>, StorageError> {
        self.held.lock().expect("the card").card.read(name)
    }
    fn write(&mut self, name: &str, data: &[u8]) -> Result<(), StorageError> {
        let mut held = self.held.lock().expect("the card");
        held.writes.push((name.to_string(), data.to_vec()));
        if self.corrupt {
            return Err(StorageError::Corrupt);
        }
        if let Some((at, error)) = &self.fail_at {
            if *at == held.writes.len() {
                return Err(error.clone());
            }
        }
        held.card.write(name, data)
    }
    fn remove(&mut self, name: &str) -> Result<(), StorageError> {
        self.held.lock().expect("the card").card.remove(name)
    }
    fn fallbacks(&self) -> Vec<Fallback> {
        self.held.lock().expect("the card").card.fallbacks()
    }
}

struct Fixed;
impl Clock for Fixed {
    fn now_ns(&mut self) -> u64 {
        1
    }
}

/// A model on a screen with the recorded answers and the card of the test; the handle is
/// the test's own on the card.
fn model_with(spec: &Spec, start: &str, card: Told) -> (Model, Handle) {
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    let crypto: Box<dyn Crypto> = Box::new(VectorCrypto::new(spec));
    let handle = card.held.clone();
    (
        Model::with_storage(
            Spec::load(),
            start,
            vars,
            Box::new(Fixed),
            crypto,
            Box::new(card),
        ),
        handle,
    )
}

/// A model with no card at all.
fn model_without_card(spec: &Spec, start: &str) -> Model {
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    let crypto: Box<dyn Crypto> = Box::new(VectorCrypto::new(spec));
    Model::with_storage(
        Spec::load(),
        start,
        vars,
        Box::new(Fixed),
        crypto,
        Box::new(AbsentCard::new()),
    )
}

/// The steps of a story of the spec.
fn steps_of(spec: &Spec, id: &str) -> Vec<J> {
    spec.stories
        .iter()
        .find(|story| story.id == id)
        .unwrap_or_else(|| panic!("the spec has the story {id}"))
        .steps
        .clone()
}

/// One step of a story through the model.
fn take(model: &mut Model, step: &J) -> Snapshot {
    let text = |key: &str| step[key].as_str().unwrap_or_default().to_string();
    let action = match step["action"].as_str().unwrap_or_default() {
        "pin" => Action::Pin(text("value")),
        "click" => Action::Click(text("label")),
        "key" => Action::Key(text("value")),
        "digits" => Action::Digits(text("value")),
        other => panic!("the test does not take a step {other}"),
    };
    model
        .act(&action)
        .unwrap_or_else(|refused| panic!("the step {step} was refused: {refused}"))
}

/// The steps of a story up to the one that clicks `label`, which is not taken.
fn up_to(model: &mut Model, steps: &[J], label: &str) {
    for step in steps {
        if step["action"].as_str() == Some("click") && step["label"].as_str() == Some(label) {
            return;
        }
        take(model, step);
    }
    panic!("no step clicks {label}");
}

/// Every step of the story.
fn all(model: &mut Model, steps: &[J]) {
    for step in steps {
        take(model, step);
    }
}

/// The last alert the model showed.
fn last_alert(model: &Model) -> Snapshot {
    model
        .trace
        .iter()
        .rev()
        .find(|snap| snap.state.starts_with("alert."))
        .expect("an alert was shown")
        .clone()
}

fn click(model: &mut Model, label: &str) -> Snapshot {
    model
        .act(&Action::Click(label.to_string()))
        .unwrap_or_else(|refused| panic!("{label} was refused: {refused}"))
}

/// The device with its key, on the main menu: the first steps of the recorded stories.
fn to_main_menu(model: &mut Model, spec: &Spec) {
    let steps = steps_of(spec, "crawl.020");
    for step in &steps[..4] {
        take(model, step);
    }
    assert_eq!(model.state, "menu.main");
}

/// The stories of the suites that save, and the two hand-written ones that save a private
/// key of BIP-85: each writes the file the legacy names, and nothing else, and the alert
/// that follows names it.
#[test]
fn the_saves_write_the_files_of_the_legacy() {
    let spec = Spec::load();
    let phrase = spec
        .test_vector("phrase")
        .expect("the phrase of the test mnemonic")
        .to_string();
    let cases = [
        (
            "crawl.013",
            "alert.wallet_exported",
            "Default.json",
            DESCRIPTOR,
            "Success!",
            "Wallet descriptor is written to\n\nDefault.json",
        ),
        (
            "crawl.019",
            "alert.bip85_saved",
            "bip85-73c5da0a-mnemonic-12-1.txt",
            phrase.as_str(),
            "Success",
            "Mnemonic is saved as\n\nbip85-73c5da0a-mnemonic-12-1.txt",
        ),
        (
            "crawl.020",
            "alert.xpub_saved_single",
            "73c5da0a-84h-1h-0h.txt",
            ONE_KEY,
            "Saved!",
            "Extended public key is saved to the file:\n\n73c5da0a-84h-1h-0h.txt",
        ),
        (
            "edge.007",
            "alert.xpub_saved_single",
            "73c5da0a-84h-1h-0h.txt",
            ONE_KEY,
            "Saved!",
            "Extended public key is saved to the file:\n\n73c5da0a-84h-1h-0h.txt",
        ),
        (
            "edge.036",
            "alert.xpub_saved",
            "specter-diy-73c5da0a-0-all.txt",
            ACCOUNT,
            "Saved!",
            "Public keys are saved to the file:\n\nspecter-diy-73c5da0a-0-all.txt",
        ),
        (
            "divergence.bip85_wif_title",
            "alert.bip85_saved",
            "bip85-73c5da0a-wif-1.txt",
            "<wif>",
            "Success",
            "Data is saved as\n\nbip85-73c5da0a-wif-1.txt",
        ),
        (
            "divergence.bip85_xprv_title",
            "alert.bip85_saved",
            "bip85-73c5da0a-xprv-1.txt",
            "<xprv>",
            "Success",
            "Data is saved as\n\nbip85-73c5da0a-xprv-1.txt",
        ),
        (
            "ways_back.bip85_entropy_saved",
            "alert.bip85_saved",
            "bip85-73c5da0a-hex-32-0.txt",
            "<32 bytes of entropy>",
            "Success",
            "Data is saved as\n\nbip85-73c5da0a-hex-32-0.txt",
        ),
    ];
    for (id, alert, file, content, title, message) in cases {
        let (mut model, card) = model_with(&spec, "boot", Told::default());
        assert!(card.names().is_empty(), "{id}: the card starts empty");
        all(&mut model, &steps_of(&spec, id));
        let shown = last_alert(&model);
        assert_eq!(
            (
                shown.state.as_str(),
                shown.title.as_str(),
                shown.message.as_str()
            ),
            (alert, title, message),
            "{id}"
        );
        assert!(
            !shown.title.contains("{{") && !shown.message.contains("{{"),
            "{id}: unresolved template in alert: {} / {}",
            shown.title,
            shown.message
        );
        assert_eq!(
            card.names(),
            vec![file.to_string()],
            "{id}: the file of the legacy, and the only one"
        );
        assert_eq!(
            card.bytes(file),
            content,
            "{id}: what the legacy writes, no newline at the end"
        );
        // the stand-ins the save passed through: the write no filesystem took, and what
        // the card is
        let asked: Vec<&str> = model.fallbacks().iter().map(|line| line.asked).collect();
        assert!(
            asked.contains(&"storage.write"),
            "{id}: a write no filesystem took is a line of the journal"
        );
        // the card is asked whether it is there only where a guard reads it
        assert_eq!(
            asked.contains(&"storage"),
            id != "crawl.019"
                && !id.starts_with("divergence.")
                && id != "ways_back.bip85_entropy_saved",
            "{id}"
        );
        // the content of every file is asked of the wallet (and says what it answered)
        assert!(
            asked.contains(&"saved"),
            "{id}: the content comes from the wallet"
        );
    }
}

/// No card: every save shows the error the legacy shows for it, and no success; nothing is
/// written.
#[test]
fn without_a_card_the_legacy_refuses_as_it_does() {
    let spec = Spec::load();
    for (id, save, title, message) in [
        ("crawl.013", "Save to SD card", "Wallet error", "SD card is not present"),
        ("crawl.019", "Save to SD card", "Error!", "Something unexpected happened...\n\nSD card is not present"),
        (
            "crawl.020",
            SAVE_KEY,
            "Error!",
            "Something unexpected happened...\n\nTraceback (most recent call last):\n  File \"specter.py\", line 132, in handle_exception\n  File \"specter.py\", line 212, in main\n  File \"specter.py\", line 377, in mainmenu\n  File \"apps/xpubs/xpubs.py\", line 137, in menu\n  File \"apps/xpubs/xpubs.py\", line 302, in show_xpub\n  File \"platform.py\", line 110, in __enter__\n  File \"platform.py\", line 77, in mount\nRuntimeError: SD card is not present\n",
        ),
        ("edge.036", "Specter-DIY (plaintext)", "Application error", "Please insert SD card"),
        ("divergence.bip85_wif_title", "Save to SD card", "Error!", "Something unexpected happened...\n\nSD card is not present"),
    ] {
        let mut model = model_without_card(&spec, "boot");
        up_to(&mut model, &steps_of(&spec, id), save);
        let shown = click(&mut model, save);
        // the alert of the error of the legacy: its class for the title, its message under;
        // an error it did not expect is the alert `Error!` (test_sdcard.py, #354)
        // the alert of the legacy: the class of the error for the title, what the error says
        // for the message (`gui.alert(e.NAME, "%s" % e)`)
        assert_eq!((model.state.as_str(), shown.title.as_str(), shown.message.as_str()), ("error", title, message), "{id}");
        // one button, OK, and it returns the device to the menu it has with its key
        assert_eq!(shown.buttons.iter().map(|button| button.text.clone()).collect::<Vec<_>>(), vec!["OK"], "{id}");
        click(&mut model, "OK");
        assert_eq!(model.state, "menu.main", "{id}: OK leaves the error");
        let journal = model.fallbacks();
        // the card is asked whether it is there only where a guard reads it, and then
        // says in the journal that it is the absent one
        let read = !id.starts_with("divergence.") && id != "crawl.019";
        assert_eq!(journal.iter().any(|line| line.asked == "storage" && line.what == "no card"), read, "{id}");
        assert!(!journal.iter().any(|line| line.asked == "storage.write"), "{id}: nothing was written");
    }
}

/// A card that is there and fails: no room, a card that cannot be read, a card in use, and
/// one that fails between the question and the write. The error of the legacy is shown, no
/// success, and the files are as they were.
#[test]
fn a_card_that_fails_shows_no_success() {
    let spec = Spec::load();
    let full = "Unknown error: the card is full";
    let unreadable = "Unknown error: the card is present and cannot be used";
    for (id, save, card, message) in [
        (
            "crawl.013",
            "Save to SD card",
            Told::failing(1, StorageError::NoRoom),
            full,
        ),
        ("crawl.013", "Save to SD card", Told::corrupt(), unreadable),
        (
            "crawl.019",
            "Save to SD card",
            Told::failing(1, StorageError::Busy),
            "Unknown error: the card is in use",
        ),
        (
            "crawl.020",
            SAVE_KEY,
            Told::failing(1, StorageError::NoRoom),
            full,
        ),
        (
            "edge.036",
            "Specter-DIY (plaintext)",
            Told::failing(1, StorageError::NoRoom),
            full,
        ),
        (
            "divergence.bip85_wif_title",
            "Save to SD card",
            Told::corrupt(),
            unreadable,
        ),
    ] {
        let (mut model, held) = model_with(&spec, "boot", card);
        up_to(&mut model, &steps_of(&spec, id), save);
        click(&mut model, save);
        assert_eq!(model.state, "error", "{id}: {message}");
        assert!(held.names().is_empty(), "{id}: nothing is on the card");
    }
    // the card fails between the question and the write: the user said yes, and the file
    // is as it was
    let card = Told {
        fail_at: Some((1, StorageError::NoRoom)),
        ..Told::holding(&[("Default.json", "old")])
    };
    let (mut model, held) = model_with(&spec, "boot", card);
    up_to(&mut model, &steps_of(&spec, "crawl.013"), "Save to SD card");
    assert_eq!(
        click(&mut model, "Save to SD card").state,
        "prompt.overwrite_sd"
    );
    assert!(held.writes().is_empty(), "nothing before the answer");
    click(&mut model, CONFIRM);
    assert_eq!(model.state, "error", "{full}");
    assert_eq!(held.bytes("Default.json"), "old");
    assert_eq!(held.writes().len(), 1, "the write was asked for once");
}

/// The second save of a file asks "Overwrite?" as the legacy does. Cancel writes nothing and
/// keeps the old bytes, and returns where the legacy returns; Confirm writes the new file.
#[test]
fn a_file_that_is_there_already_is_asked_about() {
    let spec = Spec::load();
    for (id, save, file, prompt, back_to, alert, alert_title, alert_message) in [
        (
            "crawl.013",
            "Save to SD card",
            "Default.json",
            "prompt.overwrite_sd",
            "wallet.export",
            "alert.wallet_exported",
            "Success!",
            "Wallet descriptor is written to\n\nDefault.json",
        ),
        (
            "crawl.019",
            "Save to SD card",
            "bip85-73c5da0a-mnemonic-12-1.txt",
            "prompt.bip85_overwrite_sd",
            "bip85.menu",
            "alert.bip85_saved",
            "Success",
            "Mnemonic is saved as\n\nbip85-73c5da0a-mnemonic-12-1.txt",
        ),
        (
            "edge.036",
            "Specter-DIY (plaintext)",
            "specter-diy-73c5da0a-0-all.txt",
            "prompt.xpubs_overwrite_sd",
            "menu.main",
            "alert.xpub_saved",
            "Saved!",
            "Public keys are saved to the file:\n\nspecter-diy-73c5da0a-0-all.txt",
        ),
    ] {
        // Cancel
        let (mut model, held) = model_with(&spec, "boot", Told::holding(&[(file, "old")]));
        up_to(&mut model, &steps_of(&spec, id), save);
        let shown = click(&mut model, save);
        assert_eq!(model.state, prompt, "{id}");
        assert_eq!(
            (shown.title.as_str(), shown.message.as_str()),
            (
                "Overwrite?",
                format!("File {file} already exists on the SD card. Overwrite?").as_str()
            ),
            "{id}"
        );
        assert!(
            !shown.title.contains("{{") && !shown.message.contains("{{"),
            "{id}"
        );
        assert_eq!(
            shown
                .buttons
                .iter()
                .map(|button| button.text.clone())
                .collect::<Vec<_>>(),
            vec!["Cancel", "Confirm"],
            "{id}"
        );
        assert!(
            held.writes().is_empty(),
            "{id}: nothing is written before the answer"
        );
        click(&mut model, CANCEL);
        assert_eq!(
            model.state, back_to,
            "{id}: Cancel returns where the legacy returns"
        );
        assert_eq!(held.bytes(file), "old", "{id}: Cancel keeps the old bytes");
        assert!(held.writes().is_empty(), "{id}");
        // Confirm
        let (mut model, held) = model_with(&spec, "boot", Told::holding(&[(file, "old")]));
        up_to(&mut model, &steps_of(&spec, id), save);
        click(&mut model, save);
        let shown = click(&mut model, CONFIRM);
        assert_eq!(
            model.state, alert,
            "{id}: Confirm writes, and the success follows"
        );
        assert_eq!(
            (shown.title.as_str(), shown.message.as_str()),
            (alert_title, alert_message),
            "{id}"
        );
        assert!(
            !shown.title.contains("{{") && !shown.message.contains("{{"),
            "{id}"
        );
        assert_ne!(held.bytes(file), "old", "{id}: the new file");
    }
    // the one key and the private keys of BIP-85 are replaced without a word, as the
    // legacy does (src/apps/xpubs/xpubs.py:302-304, src/apps/bip85.py:178-180)
    for (id, file, title, message) in [
        (
            "crawl.020",
            "73c5da0a-84h-1h-0h.txt",
            "Saved!",
            "Extended public key is saved to the file:\n\n73c5da0a-84h-1h-0h.txt",
        ),
        (
            "divergence.bip85_wif_title",
            "bip85-73c5da0a-wif-1.txt",
            "Success",
            "Data is saved as\n\nbip85-73c5da0a-wif-1.txt",
        ),
    ] {
        let (mut model, held) = model_with(&spec, "boot", Told::holding(&[(file, "old")]));
        all(&mut model, &steps_of(&spec, id));
        let shown = last_alert(&model);
        assert!(
            shown.state.starts_with("alert."),
            "{id}: no question, the alert at once"
        );
        assert_eq!(
            (shown.title.as_str(), shown.message.as_str()),
            (title, message),
            "{id}"
        );
        assert!(
            !shown.title.contains("{{") && !shown.message.contains("{{"),
            "{id}"
        );
        assert_ne!(held.bytes(file), "old", "{id}: replaced");
    }
}

#[test]
fn bip85_saved_alert_switches_between_mnemonic_and_data_including_overwrite() {
    let spec = Spec::load();
    let (mut model, held) = model_with(&spec, "boot", Told::default());
    to_main_menu(&mut model, &spec);
    click(&mut model, "Deterministic derivation (BIP-85)");

    for (item, entropy_bytes, expected_file, expected_message) in [
        (
            "12-word mnemonic",
            None,
            "bip85-73c5da0a-mnemonic-12-1.txt",
            "Mnemonic is saved as\n\nbip85-73c5da0a-mnemonic-12-1.txt",
        ),
        (
            "WIF key (single private key)",
            None,
            "bip85-73c5da0a-wif-1.txt",
            "Data is saved as\n\nbip85-73c5da0a-wif-1.txt",
        ),
        (
            "Master private key (xprv)",
            None,
            "bip85-73c5da0a-xprv-1.txt",
            "Data is saved as\n\nbip85-73c5da0a-xprv-1.txt",
        ),
        (
            "Raw entropy (16-64 bytes)",
            Some("32"),
            "bip85-73c5da0a-hex-32-1.txt",
            "Data is saved as\n\nbip85-73c5da0a-hex-32-1.txt",
        ),
    ] {
        click(&mut model, item);
        model.act(&Action::Digits("1".into())).expect("index digit");
        model.act(&Action::Key(OK.into())).expect("OK");
        if let Some(bytes) = entropy_bytes {
            for digit in bytes.chars() {
                model
                    .act(&Action::Digits(digit.to_string()))
                    .expect("bytes digit");
            }
            model.act(&Action::Key(OK.into())).expect("OK");
        }
        let shown = click(&mut model, "Save to SD card");
        assert_eq!(
            (
                shown.state.as_str(),
                shown.title.as_str(),
                shown.message.as_str()
            ),
            ("alert.bip85_saved", "Success", expected_message),
            "{item}"
        );
        assert!(
            !shown.title.contains("{{") && !shown.message.contains("{{"),
            "{item}"
        );
        let vm = snapshot_widgets(&model.spec, &model, &shown);
        let expected_drawn = expected_message;
        assert!(
            vm.labels.iter().any(|l| l.text == expected_drawn),
            "{item}: panel draws message: {:?}",
            vm.labels
        );
        assert!(
            vm.labels.iter().all(|l| !l.text.contains("{{"))
                && vm.buttons.iter().all(|b| !b.text.contains("{{")),
            "{item}"
        );
        assert!(held.names().contains(&expected_file.to_string()), "{item}");
        click(&mut model, "Close");
        assert_eq!(model.state, "bip85.menu", "{item}");
    }

    click(&mut model, "12-word mnemonic");
    model.act(&Action::Digits("1".into())).expect("index digit");
    model.act(&Action::Key(OK.into())).expect("OK");
    let prompt = click(&mut model, "Save to SD card");
    assert_eq!(prompt.state, "prompt.bip85_overwrite_sd");
    let shown = click(&mut model, CONFIRM);
    let expected_overwrite = "Mnemonic is saved as\n\nbip85-73c5da0a-mnemonic-12-1.txt";
    assert_eq!(
        (
            shown.state.as_str(),
            shown.title.as_str(),
            shown.message.as_str()
        ),
        ("alert.bip85_saved", "Success", expected_overwrite)
    );
    assert!(!shown.title.contains("{{") && !shown.message.contains("{{"));
    let vm = snapshot_widgets(&model.spec, &model, &shown);
    let expected_drawn = expected_overwrite;
    assert!(
        vm.labels.iter().any(|l| l.text == expected_drawn),
        "panel draws overwrite message: {:?}",
        vm.labels
    );
    assert!(
        vm.labels.iter().all(|l| !l.text.contains("{{"))
            && vm.buttons.iter().all(|b| !b.text.contains("{{"))
    );
}

/// The way back after the question of a file that is there shows the screen under it once,
/// as after a save that asked nothing. The three rows of the questions had the shape of
/// #177: each pushed a name that the row entering the screen had put on the stack already,
/// and the screen under showed twice. #190 took the push out of the rows of a save; these
/// rows were not on `main` then.
#[test]
fn the_way_back_after_the_question_shows_the_screen_under_once() {
    let spec = Spec::load();
    // the mnemonic of BIP-85: Cancel and Close both land on the menu of the app, once
    // (src/apps/bip85.py:126-127 and :130-136: `return True` both)
    let steps = steps_of(&spec, "crawl.019");
    for answer in [CANCEL, CONFIRM] {
        let (mut model, _held) = model_with(
            &spec,
            "boot",
            Told::holding(&[("bip85-73c5da0a-mnemonic-12-1.txt", "old")]),
        );
        up_to(&mut model, &steps, "Save to SD card");
        click(&mut model, "Save to SD card");
        assert_eq!(model.state, "prompt.bip85_overwrite_sd", "{answer}");
        click(&mut model, answer);
        if answer == CONFIRM {
            assert_eq!(model.state, "alert.bip85_saved");
            click(&mut model, "Close");
        }
        assert_eq!(
            model.state, "bip85.menu",
            "{answer}: the menu of the app once"
        );
        click(&mut model, BACK);
        assert_eq!(
            model.state, "menu.main",
            "{answer}: Back on it ends the app, as the legacy does"
        );
    }
    // every key of an account: the question, then the main menu either way
    // (src/apps/xpubs/xpubs.py:156-161, then :139: `return False`)
    for answer in [CANCEL, CONFIRM] {
        let (mut model, _held) = model_with(
            &spec,
            "boot",
            Told::holding(&[("specter-diy-73c5da0a-0-all.txt", "old")]),
        );
        up_to(
            &mut model,
            &steps_of(&spec, "edge.036"),
            "Specter-DIY (plaintext)",
        );
        click(&mut model, "Specter-DIY (plaintext)");
        assert_eq!(model.state, "prompt.xpubs_overwrite_sd", "{answer}");
        click(&mut model, answer);
        if answer == CONFIRM {
            assert_eq!(model.state, "alert.xpub_saved");
            click(&mut model, "Close");
        }
        assert_eq!(model.state, "menu.main", "{answer}: the app ends");
    }
    // the mnemonic in plaintext: Cancel on the question leaves `show_mnemonic` for the
    // settings (src/keystore/ram.py:404-406); after the alert the phrase is shown once
    // more, and OK on it returns to the settings (:375-411)
    let (mut model, held) = model_with(&spec, "boot", Told::holding(&[("abandon.txt", "old")]));
    to_mnemonic_export(&mut model, &spec);
    click(&mut model, "Save to SD card (plaintext)");
    click(&mut model, CONFIRM);
    assert_eq!(model.state, "prompt.mnemonic_overwrite_sd");
    click(&mut model, CANCEL);
    assert_eq!(
        model.state, "settings",
        "Cancel on the question returns to the settings"
    );
    assert_eq!(held.bytes("abandon.txt"), "old");
    let (mut model, held) = model_with(&spec, "boot", Told::holding(&[("abandon.txt", "old")]));
    to_mnemonic_export(&mut model, &spec);
    click(&mut model, "Save to SD card (plaintext)");
    click(&mut model, CONFIRM);
    click(&mut model, CONFIRM);
    assert_eq!(model.state, "alert.mnemonic_saved");
    click(&mut model, BACK);
    assert_eq!(model.state, "mnemonic.export", "the phrase once more");
    click(&mut model, "OK");
    assert_eq!(
        model.state, "settings",
        "OK on it returns to the settings, not to the phrase again"
    );
    assert_ne!(held.bytes("abandon.txt"), "old");
}

/// The device with its key, on the export of its recovery phrase, by the way of the
/// settings: the screen under it is the settings menu.
fn to_mnemonic_export(model: &mut Model, spec: &Spec) {
    to_main_menu(model, spec);
    click(model, "Settings");
    assert_eq!(model.state, "settings");
    click(model, "Show recovery phrase");
    assert_eq!(model.state, "prompt.mnemonic_warning");
    click(model, CONFIRM);
    assert_eq!(model.state, "pin.enter");
    take(
        model,
        &serde_json::json!({"action": "pin", "value": "1234"}),
    );
    assert_eq!(model.state, "mnemonic.export");
}

/// To "Select a format" for the accounts 1 to 3.
fn to_the_format_menu(spec: &Spec, card: Told) -> (Model, Handle) {
    to_the_format_menu_of(spec, card, "1", "3")
}

/// To "Select a format" for the accounts `from` to `to`.
fn to_the_format_menu_of(spec: &Spec, card: Told, from: &str, to: &str) -> (Model, Handle) {
    let (mut model, held) = model_with(spec, "boot", card);
    to_main_menu(&mut model, spec);
    for label in ["Master public keys", "Export multiple accounts"] {
        click(&mut model, label);
    }
    for (screen, entry) in [("numeric.account_start", from), ("numeric.account_end", to)] {
        assert_eq!(model.state, screen);
        for digit in entry.chars() {
            model
                .act(&Action::Digits(digit.to_string()))
                .expect("a digit");
        }
        model
            .act(&Action::Key(OK.to_string()))
            .expect("the key of the entry");
    }
    assert_eq!(model.state, "xpubs.save_format");
    (model, held)
}

/// Several accounts in the format of Cold Card: one file per account, and the question for
/// each file that is there already; a Cancel leaves that file and the loop goes on. In the
/// format of Specter-DIY the range is one file. Back on "Select a format" gives no format,
/// and the files are those of Cold Card under a name that begins with `None`.
#[test]
fn a_range_of_accounts() {
    let spec = Spec::load();
    let first = "ckcc-73c5da0a-1-all.json";
    let second = "ckcc-73c5da0a-2-all.json";
    let third = "ckcc-73c5da0a-3-all.json";
    let (mut model, held) = to_the_format_menu(
        &spec,
        Told::holding(&[(second, "old second"), (third, "old third")]),
    );
    let shown = click(&mut model, "Cold Card (json)");
    assert_eq!(
        (model.state.as_str(), model.str_var("file").as_str()),
        ("prompt.xpubs_overwrite_sd", second),
        "the first account is written, the second is asked of the user"
    );
    assert_eq!(
        shown.message,
        format!("File {second} already exists on the SD card. Overwrite?")
    );
    assert_eq!(
        held.writes().len(),
        1,
        "the first file, before the question"
    );
    let shown = click(&mut model, CANCEL);
    assert_eq!(
        (model.state.as_str(), model.str_var("file").as_str()),
        ("prompt.xpubs_overwrite_sd", third),
        "the loop goes on: the third file is asked of the user"
    );
    assert_eq!(
        shown.message,
        format!("File {third} already exists on the SD card. Overwrite?")
    );
    let shown = click(&mut model, CONFIRM);
    assert_eq!(
        (model.state.as_str(), shown.message.as_str()),
        (
            "alert.xpubs_saved_all_cc",
            "All accounts are saved to corresponding files."
        ),
        "then the alert of the legacy"
    );
    assert_eq!(
        held.names(),
        vec![first.to_string(), second.to_string(), third.to_string()]
    );
    assert_eq!(
        held.bytes(second),
        "old second",
        "the file the user cancelled is as it was"
    );
    assert_ne!(
        held.bytes(third),
        "old third",
        "the file the user confirmed is the new one"
    );

    // one file for the range in the format of Specter-DIY: every account in it
    let (mut model, held) = to_the_format_menu(&spec, Told::default());
    click(&mut model, "Specter-DIY (plaintext)");
    assert_eq!(model.state, "alert.xpubs_saved_all");
    assert_eq!(
        held.names(),
        vec!["specter-diy-73c5da0a-1-3.txt".to_string()]
    );
    assert_eq!(
        held.bytes("specter-diy-73c5da0a-1-3.txt"),
        account(1) + &account(2) + &account(3)
    );

    // Back: no format, the files of Cold Card under a name that begins with None
    let (mut model, held) = to_the_format_menu(&spec, Told::default());
    click(&mut model, BACK);
    assert_eq!(model.state, "alert.xpubs_saved_all_cc");
    assert_eq!(
        held.names(),
        vec![
            "None-73c5da0a-1-all.json".to_string(),
            "None-73c5da0a-2-all.json".to_string(),
            "None-73c5da0a-3-all.json".to_string()
        ]
    );
    assert!(held
        .bytes("None-73c5da0a-2-all.json")
        .starts_with("{\"xpub\": \"<xpub>\", \"xfp\": \"73c5da0a\", \"account\": 2"));
}

/// The rest of the ways of a range with files there: a Confirm is followed by the question
/// for the next file that is there; the alert comes whatever was left, as the legacy shows
/// it (src/apps/xpubs/xpubs.py:196-206); its OK ends the app (:139, `return False`); the
/// one file of Specter-DIY asks once (:180-184); Back gives the format None, and its files
/// ask too (:175, :196-199 through `save_all_to_sd`).
#[test]
fn the_ways_of_a_range_with_files_there() {
    let spec = Spec::load();
    let first = "ckcc-73c5da0a-1-all.json";
    let second = "ckcc-73c5da0a-2-all.json";
    let third = "ckcc-73c5da0a-3-all.json";
    // a Confirm, then the question for the next file that is there, then the alert
    let (mut model, held) = to_the_format_menu(
        &spec,
        Told::holding(&[(second, "old second"), (third, "old third")]),
    );
    click(&mut model, "Cold Card (json)");
    assert_eq!(
        (model.state.as_str(), model.str_var("file").as_str()),
        ("prompt.xpubs_overwrite_sd", second)
    );
    let shown = click(&mut model, CONFIRM);
    assert_eq!(
        (model.state.as_str(), model.str_var("file").as_str()),
        ("prompt.xpubs_overwrite_sd", third),
        "the question comes back for the third"
    );
    assert_eq!(
        shown.message,
        format!("File {third} already exists on the SD card. Overwrite?")
    );
    click(&mut model, CONFIRM);
    assert_eq!(model.state, "alert.xpubs_saved_all_cc");
    assert_eq!(
        held.writes().len(),
        3,
        "the first, the second after its Confirm, the third after its own"
    );
    assert_ne!(held.bytes(second), "old second");
    assert_ne!(held.bytes(third), "old third");
    click(&mut model, "OK");
    assert_eq!(
        model.state, "menu.main",
        "the alert's OK ends the app, as in the legacy"
    );

    // three files there and three Cancels: nothing is written, and the alert comes all the
    // same, with what was left
    let (mut model, held) = to_the_format_menu(
        &spec,
        Told::holding(&[
            (first, "old first"),
            (second, "old second"),
            (third, "old third"),
        ]),
    );
    click(&mut model, "Cold Card (json)");
    for asked in [first, second, third] {
        assert_eq!(
            (model.state.as_str(), model.str_var("file").as_str()),
            ("prompt.xpubs_overwrite_sd", asked),
            "{asked}"
        );
        click(&mut model, CANCEL);
    }
    assert_eq!(
        (model.state.as_str(), last_alert(&model).message.as_str()),
        (
            "alert.xpubs_saved_all_cc",
            "All accounts are saved to corresponding files."
        )
    );
    assert!(held.writes().is_empty(), "three files left as they were");
    click(&mut model, "OK");
    assert_eq!(model.state, "menu.main");

    // the one file of Specter-DIY: one question; Cancel leaves the file and ends the app
    // (:183-184, `return`, then :139)
    let one = "specter-diy-73c5da0a-1-3.txt";
    let (mut model, held) = to_the_format_menu(&spec, Told::holding(&[(one, "old")]));
    let shown = click(&mut model, "Specter-DIY (plaintext)");
    assert_eq!(
        (model.state.as_str(), shown.message.as_str()),
        (
            "prompt.xpubs_overwrite_sd",
            format!("File {one} already exists on the SD card. Overwrite?").as_str()
        )
    );
    click(&mut model, CANCEL);
    assert_eq!(
        (model.state.as_str(), held.bytes(one).as_str()),
        ("menu.main", "old"),
        "Cancel: no file, no alert"
    );
    let (mut model, held) = to_the_format_menu(&spec, Told::holding(&[(one, "old")]));
    click(&mut model, "Specter-DIY (plaintext)");
    click(&mut model, CONFIRM);
    assert_eq!(model.state, "alert.xpubs_saved_all");
    assert_eq!(
        held.bytes(one),
        account(1) + &account(2) + &account(3),
        "Confirm: the whole range in the one file"
    );
    click(&mut model, "OK");
    assert_eq!(model.state, "menu.main");

    // Back: no format; the files of Cold Card ask too
    let none_second = "None-73c5da0a-2-all.json";
    let (mut model, held) = to_the_format_menu(&spec, Told::holding(&[(none_second, "old")]));
    click(&mut model, BACK);
    assert_eq!(
        (model.state.as_str(), model.str_var("file").as_str()),
        ("prompt.xpubs_overwrite_sd", none_second)
    );
    assert_eq!(
        held.names(),
        vec![
            "None-73c5da0a-1-all.json".to_string(),
            none_second.to_string()
        ],
        "the first was written before the question; the second is the old one"
    );
    click(&mut model, CONFIRM);
    assert_eq!(model.state, "alert.xpubs_saved_all_cc");
    assert_eq!(
        held.names(),
        vec![
            "None-73c5da0a-1-all.json".to_string(),
            none_second.to_string(),
            "None-73c5da0a-3-all.json".to_string()
        ]
    );
    assert_ne!(held.bytes(none_second), "old");
}

/// What the legacy refuses, nothing is written for: an account number from 2^31 on and an
/// index of BIP-85 from 2^31 on. The spec has the rows where the legacy raises (#197), so
/// the model refuses there, before a card is asked for anything: a range once the format
/// is chosen, one account and an index of BIP-85 right after Done on their screens. A
/// number is never cut to what fits: an entry too large for the model to hold is read as
/// the largest it holds, and refused. The bound itself is walked in `numeric_bounds.rs`.
#[test]
fn what_the_legacy_refuses_writes_nothing() {
    let spec = Spec::load();
    // the alert of the error: the state, the title, the message
    fn error<'a>(model: &'a Model, shown: &'a Snapshot) -> (&'a str, &'a str, &'a str) {
        (
            model.state.as_str(),
            shown.title.as_str(),
            shown.message.as_str(),
        )
    }
    // a range: refused after the format is chosen, before anything is written
    // (src/apps/xpubs/xpubs.py:172-173); the larger of the two is the last, in the order
    // they were typed or the other (:170-171)
    for (from, to, choice) in [
        ("0", "2147483648", "Cold Card (json)"),
        ("4294967297", "1", "Specter-DIY (plaintext)"),
        ("2147483648", "2147483647", BACK),
    ] {
        let (mut model, held) = to_the_format_menu_of(&spec, Told::default(), from, to);
        let shown = click(&mut model, choice);
        assert_eq!(
            error(&model, &shown),
            (
                "alert.account_too_large",
                "Application error",
                "Account number too large"
            ),
            "{from} to {to}, {choice}"
        );
        assert!(
            held.writes().is_empty(),
            "{from} to {to}: nothing is written"
        );
        click(&mut model, "OK");
        assert_eq!(model.state, "menu.main");
    }
    // the last account below 2^31 is not refused as too large: the range is walked from its
    // first account. The card gives up at its 2000th file, and the model stops before it,
    // at the end of its own (`FILES_OF_ONE_SAVE`): with that end put out the test fails on
    // the count, and no mutant makes it grow
    let (mut model, held) = to_the_format_menu_of(
        &spec,
        Told::failing(2000, StorageError::NoRoom),
        "0",
        "2147483647",
    );
    let shown = click(&mut model, "Cold Card (json)");
    assert_eq!(
        error(&model, &shown),
        (
            "error",
            "Error!",
            "Something unexpected happened...\n\nthe card is full"
        ),
        "not Application error: Account number too large"
    );
    assert_eq!(
        held.names().len(),
        FILES_OF_ONE_SAVE,
        "the files are the first 1024 accounts, and no more"
    );
    assert!(
        held.names()
            .contains(&"ckcc-73c5da0a-1023-all.json".to_string())
            && !held
                .names()
                .contains(&"ckcc-73c5da0a-1024-all.json".to_string())
    );
    click(&mut model, "OK");
    assert_eq!(model.state, "menu.main");

    // an index of BIP-85 from 2^31 on: the app checks nothing and the embit raises, before
    // anything is derived or shown. An entry too large for the model to hold is read as
    // what it is (the largest it holds), not as zero, and refused like the others
    for entry in ["2147483648", "4294967297", "99999999999999999999"] {
        let (mut model, held) = model_with(&spec, "boot", Told::default());
        to_main_menu(&mut model, &spec);
        click(&mut model, "Deterministic derivation (BIP-85)");
        click(&mut model, "12-word mnemonic");
        assert_eq!(model.state, "numeric.bip85_index");
        for digit in entry.chars() {
            model
                .act(&Action::Digits(digit.to_string()))
                .expect("a digit");
        }
        model
            .act(&Action::Key(OK.to_string()))
            .expect("the key of the entry");
        let shown = last_alert(&model);
        assert_eq!(
            model.state, "alert.bip85_index",
            "{entry}: the words are not shown"
        );
        assert_eq!((shown.title.as_str(), shown.message.as_str()), ("Error!", "Something unexpected happened...\n\nTraceback (most recent call last):\n  ...\n  File \"embit/bip85.py\", line 21, in derive_entropy\nValueError: Path elements must be less than 2^31\n"), "{entry}");
        assert!(
            held.writes().is_empty(),
            "{entry}: no file for an index the legacy cannot derive"
        );
        click(&mut model, "OK");
        assert_eq!(model.state, "menu.main");
    }
    // an entry too large to hold, as the first account of a range: not the current account
    let (mut model, held) =
        to_the_format_menu_of(&spec, Told::default(), "99999999999999999999", "1");
    let shown = click(&mut model, "Specter-DIY (plaintext)");
    assert_eq!(
        error(&model, &shown),
        (
            "alert.account_too_large",
            "Application error",
            "Account number too large"
        )
    );
    assert!(held.writes().is_empty());

    // one account: the app raises on its numeric screen (src/apps/xpubs/xpubs.py:93-95),
    // and so does the model (#197): right after Done, before the menu of the keys
    let (mut model, held) = model_with(&spec, "boot", Told::default());
    to_main_menu(&mut model, &spec);
    click(&mut model, "Master public keys");
    click(&mut model, "Change account number");
    assert_eq!(model.state, "numeric.account");
    for digit in "2147483648".chars() {
        model
            .act(&Action::Digits(digit.to_string()))
            .expect("a digit");
    }
    model
        .act(&Action::Key(OK.to_string()))
        .expect("the key of the entry");
    let shown = last_alert(&model);
    assert_eq!(
        error(&model, &shown),
        (
            "alert.account_too_large",
            "Application error",
            "Account number too large"
        )
    );
    assert!(
        held.writes().is_empty(),
        "no file for an account the legacy refuses"
    );
    click(&mut model, "OK");
    assert_eq!(model.state, "menu.main");

    // a count of bytes outside 16 to 64 is refused by the spec on its own screen, where
    // the app raises (src/apps/bip85.py:162-166; the row is recorded, `alert.bip85_bytes`):
    // nothing reaches the save. The model refuses it there too, before it asks the wallet
    for (entry, lands) in [
        ("65", "alert.bip85_bytes"),
        ("64", "bip85.entropy"),
        ("15", "alert.bip85_bytes"),
        ("16", "bip85.entropy"),
    ] {
        let (mut model, held) = model_with(&spec, "boot", Told::default());
        to_main_menu(&mut model, &spec);
        click(&mut model, "Deterministic derivation (BIP-85)");
        click(&mut model, "Raw entropy (16-64 bytes)");
        for entry in ["1", entry] {
            assert!(model.state.starts_with("numeric."), "{}", model.state);
            for digit in entry.chars() {
                model
                    .act(&Action::Digits(digit.to_string()))
                    .expect("a digit");
            }
            model
                .act(&Action::Key(OK.to_string()))
                .expect("the key of the entry");
        }
        assert_eq!(model.state, lands, "{entry} bytes");
        if lands == "alert.bip85_bytes" {
            assert_eq!(
                (
                    last_alert(&model).title.as_str(),
                    last_alert(&model).message.as_str()
                ),
                (
                    "Application error",
                    "Only 16-64 bytes can be generated with BIP-85"
                )
            );
        }
        assert!(held.writes().is_empty());
    }
}

/// The mnemonic in plaintext: "Are you sure?" comes first, the file is the first word of
/// the mnemonic, the alert names it, and a file that is there is asked about. Without a card
/// the keystore refuses before the prompt.
#[test]
fn the_mnemonic_in_plaintext_is_the_first_word() {
    let spec = Spec::load();
    let phrase = spec
        .test_vector("phrase")
        .expect("the phrase of the test mnemonic")
        .to_string();
    let warning = "Your mnemonic will be saved as a simple plaintext file.\n\nAnyone with access to it will be able to read your key.\n\nContinue?";
    let (mut model, held) = model_with(&spec, "boot", Told::default());
    to_mnemonic_export(&mut model, &spec);
    let shown = click(&mut model, "Save to SD card (plaintext)");
    assert_eq!(
        (
            model.state.as_str(),
            shown.title.as_str(),
            shown.message.as_str()
        ),
        ("prompt.mnemonic_sd_warning", "Are you sure?", warning)
    );
    assert!(held.writes().is_empty(), "nothing before the answer");
    let shown = click(&mut model, CONFIRM);
    assert_eq!(model.state, "alert.mnemonic_saved");
    assert_eq!(
        shown.message,
        "You mnemonic is saved in plaintext to\n\nabandon.txt\n\nPlease keep it safe."
    );
    assert_eq!(
        held.bytes("abandon.txt"),
        phrase,
        "the words, and nothing else"
    );

    // a file there already: the question after "Are you sure?", and Cancel leaves it
    let (mut model, held) = model_with(&spec, "boot", Told::holding(&[("abandon.txt", "old")]));
    to_mnemonic_export(&mut model, &spec);
    click(&mut model, "Save to SD card (plaintext)");
    let shown = click(&mut model, CONFIRM);
    assert_eq!(
        (model.state.as_str(), shown.message.as_str()),
        (
            "prompt.mnemonic_overwrite_sd",
            "File abandon.txt already exists on the SD card. Overwrite?"
        )
    );
    click(&mut model, CANCEL);
    assert_eq!(
        model.state, "settings",
        "Cancel leaves the export of the key, to the screen under it"
    );
    assert_eq!(held.bytes("abandon.txt"), "old");
    let (mut model, held) = model_with(&spec, "boot", Told::holding(&[("abandon.txt", "old")]));
    to_mnemonic_export(&mut model, &spec);
    click(&mut model, "Save to SD card (plaintext)");
    click(&mut model, CONFIRM);
    click(&mut model, CONFIRM);
    assert_eq!(model.state, "alert.mnemonic_saved");
    assert_eq!(held.bytes("abandon.txt"), phrase);

    // no card: before the prompt
    let mut model = model_without_card(&spec, "boot");
    to_mnemonic_export(&mut model, &spec);
    let shown = click(&mut model, "Save to SD card (plaintext)");
    assert_eq!(
        (model.state.as_str(), shown.title.as_str()),
        ("error", "Keystore error"),
        "Keystore error: SD card is not present"
    );
}

/// A range too large for any card is not laid out in memory: the files of Cold Card are
/// named one at a time as the card takes them, and the one file of Specter-DIY is refused as
/// a card without room before anything is written. The legacy writes until the card is full;
/// the model writes until the card refuses or until `FILES_OF_ONE_SAVE` files, whichever
/// comes first, so that the loop ends though nothing answers it.
#[test]
fn a_range_too_large_is_refused_by_the_card() {
    let spec = Spec::load();
    // millions of accounts in the format of Cold Card: the card gives up at its third file
    let (mut model, held) = to_the_format_menu_of(
        &spec,
        Told::failing(3, StorageError::NoRoom),
        "0",
        "50000000",
    );
    click(&mut model, "Cold Card (json)");
    assert_eq!(model.state, "error", "the card said it had no room");
    assert_eq!(
        held.writes().len(),
        3,
        "three files were asked of the card, one at a time"
    );
    // the files the card took before it had no room are whole on it, as the legacy leaves them
    assert_eq!(
        held.names(),
        vec![
            "ckcc-73c5da0a-0-all.json".to_string(),
            "ckcc-73c5da0a-1-all.json".to_string()
        ]
    );
    // the one file of Specter-DIY holds every account: it is not made beyond what a card
    // holds (ONE_FILE), and nothing is written
    let (mut model, held) = to_the_format_menu_of(&spec, Told::default(), "0", "10000");
    click(&mut model, "Specter-DIY (plaintext)");
    assert_eq!(model.state, "error");
    assert!(held.writes().is_empty(), "nothing was asked of the card");
    // The end of the loop is the model's own, not the card's alone: a card with room for
    // more is answered as a full card past FILES_OF_ONE_SAVE files, and a card that refuses
    // nothing ends there too. On 2026-12-10 this test ran against a model whose write no
    // longer answered its error (a mutation left in the tree by a run cut short, and
    // committed): the save went through the fifty million accounts, a file each, and the
    // binary of the test grew to 19.9 GB. The note of it:
    // docs/research/experiments/2026-12-10-storage/growth/README.md. Where the bound is put
    // out, the first part fails on its count before the second is reached (the second would
    // grow without end: that is why the script of the mutations runs under a ceiling).
    let (mut model, held) = to_the_format_menu_of(
        &spec,
        Told::failing(2000, StorageError::NoRoom),
        "0",
        "50000000",
    );
    click(&mut model, "Cold Card (json)");
    assert_eq!(
        model.state, "error",
        "a card with room for more is answered as full past the bound"
    );
    assert_eq!(
        held.writes().len(),
        FILES_OF_ONE_SAVE,
        "the model stops before the card does"
    );
    // The range is four times the bound, not fifty million accounts: where the bound is put
    // out this part ends by itself and fails on its count, it does not grow (a run at
    // 23227ab had the part above grow under that mutant, and the ceiling killed it).
    let (mut model, held) = to_the_format_menu_of(
        &spec,
        Told::default(),
        "0",
        &(4 * FILES_OF_ONE_SAVE as u32 - 1).to_string(),
    );
    click(&mut model, "Cold Card (json)");
    assert_eq!(
        model.state, "error",
        "a card that refuses nothing is answered as full past the bound"
    );
    assert_eq!(
        held.names().len(),
        FILES_OF_ONE_SAVE,
        "the files of one save are bounded"
    );
}

/// A row that reads `file_exists` and saves nothing (the keystore of the flash asks whether its
/// file is there) keeps the variable: the card answers for the rows of the card alone.
#[test]
fn the_flag_of_the_card_is_the_card_s_only_where_the_row_saves() {
    let spec = Spec::load();
    // the variable says the file is there: the flash asks, whatever the card holds
    let (mut model, _) = model_with(&spec, "boot", Told::holding(&[("specte-wallet.json", "x")]));
    model.vars.insert("file_exists".into(), Var::Bool(true));
    model.state = String::from("storage.name");
    assert_eq!(
        click(&mut model, "\u{F00C} Done").state,
        "prompt.file_exists"
    );
    // the variable says nothing: the row goes where it goes, and the card is not asked
    let (mut model, _) = model_with(&spec, "boot", Told::holding(&[("specte-wallet.json", "x")]));
    model.state = String::from("storage.name");
    click(&mut model, "\u{F00C} Done");
    assert_eq!(model.state, "alert.key_stored");
    // a row of the card: the file on the card is what the guard reads, not the variable
    let (mut model, _) = model_with(&spec, "boot", Told::holding(&[("Default.json", "old")]));
    model.vars.insert("file_exists".into(), Var::Bool(false));
    up_to(&mut model, &steps_of(&spec, "crawl.013"), "Save to SD card");
    assert_eq!(
        click(&mut model, "Save to SD card").state,
        "prompt.overwrite_sd"
    );
}

/// The card is asked only where a guard reads it, and says what it is once.
#[test]
fn the_card_is_asked_only_where_a_guard_reads_it() {
    let spec = Spec::load();
    let (mut model, _) = model_with(&spec, "boot", Told::default());
    up_to(
        &mut model,
        &steps_of(&spec, "crawl.013"),
        "Export wallet descriptor",
    );
    click(&mut model, "Export wallet descriptor");
    click(&mut model, "Show QR code");
    click(&mut model, "Close");
    assert!(
        model.fallbacks().iter().all(|line| line.asked != "storage"),
        "the card was not asked yet"
    );
    click(&mut model, "Save to SD card");
    assert_eq!(
        model
            .fallbacks()
            .iter()
            .filter(|line| line.asked == "storage")
            .count(),
        1,
        "what it is is said once"
    );
}
