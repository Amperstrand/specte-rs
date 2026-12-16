//! The card as a host: a request opened from a file of the card, and the answer written
//! next to it (#136, `sdhost` in the crate; the legacy: `SDHost`, src/hosts/sd.py).
//!
//! Every test here drives the model from a click on `Open SD card file`, with a card of
//! its own behind the seam, and reads the card back. The wallet is the recorded answers
//! of the spec with one read of a PSBT in front of them: what is signed is the answer the
//! spec records for the `sign` example, and what the file on the card holds is the
//! request of that example. What is the model's own is checked here: the list as the
//! legacy makes it, the request as the legacy hands it to its apps, the name of the file,
//! the question before a file that is there already, the errors of the legacy, and that
//! nothing is shown as saved without a file. What the real wallet signs is checked
//! against Bitcoin Core on the loopback (`rust/board/tools/journey.py`, `sd_host`).

use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};

use specte_model::*;

const OPEN: &str = "Open SD card file";
const CANCEL: &str = "Cancel";
const CONFIRM: &str = "Confirm";
/// The fingerprint of the test mnemonic, as the spec records it.
const FINGERPRINT: &str = "73c5da0a";

struct Fixed;
impl Clock for Fixed {
    fn now_ns(&mut self) -> u64 {
        1
    }
}

/// What the card of the test holds and was asked: shared between the card the model has
/// and the test that reads it back.
#[derive(Default)]
struct Held {
    card: MemoryCard,
    /// Every write the model asked for, written or refused.
    writes: Vec<(String, Vec<u8>)>,
    /// How the call named fails, from the first time it is made.
    fail: BTreeMap<&'static str, StorageError>,
    /// What the listing shows besides the files of the card: a directory, say.
    others: Vec<Entry>,
}

/// A card for the tests: the memory card of the crate behind a handle the test keeps,
/// told how to fail.
#[derive(Clone, Default)]
struct Card(Arc<Mutex<Held>>);

impl Card {
    /// A card that holds files already: what an earlier session left on it.
    fn holding(files: &[(&str, &str)]) -> Card {
        let card = Card::default();
        for (name, text) in files {
            card.0
                .lock()
                .expect("the card")
                .card
                .write(name, text.as_bytes())
                .expect("written");
        }
        card
    }
    fn failing(call: &'static str, how: StorageError) -> Card {
        let card = Card::default();
        card.0.lock().expect("the card").fail.insert(call, how);
        card
    }
    fn names(&self) -> Vec<String> {
        self.0
            .lock()
            .expect("the card")
            .card
            .list()
            .expect("listed")
            .into_iter()
            .map(|entry| entry.name)
            .collect()
    }
    fn bytes(&self, name: &str) -> String {
        let mut held = self.0.lock().expect("the card");
        let read = held.card.read(name).unwrap_or_else(|failed| {
            let held: Vec<String> = held
                .card
                .list()
                .expect("listed")
                .into_iter()
                .map(|entry| entry.name)
                .collect();
            panic!("read {name}: {failed:?}; the card holds {held:?}")
        });
        String::from_utf8(read).expect("text")
    }
    fn writes(&self) -> Vec<(String, Vec<u8>)> {
        self.0.lock().expect("the card").writes.clone()
    }
}

impl Storage for Card {
    fn present(&mut self) -> bool {
        true
    }
    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        let mut held = self.0.lock().expect("the card");
        if let Some(how) = held.fail.get("list") {
            return Err(how.clone());
        }
        let mut entries = held.others.clone();
        entries.extend(held.card.list().expect("listed"));
        Ok(entries)
    }
    fn list_dir(&mut self, path: &str) -> Result<Vec<Entry>, StorageError> {
        let mut held = self.0.lock().expect("the card");
        if let Some(how) = held.fail.get("list_dir") {
            return Err(how.clone());
        }
        held.card.list_dir(path)
    }
    fn exists(&mut self, name: &str) -> Result<bool, StorageError> {
        let mut held = self.0.lock().expect("the card");
        if let Some(how) = held.fail.get("exists") {
            return Err(how.clone());
        }
        held.card.exists(name)
    }
    fn read(&mut self, name: &str) -> Result<Vec<u8>, StorageError> {
        let mut held = self.0.lock().expect("the card");
        if let Some(how) = held.fail.get("read") {
            return Err(how.clone());
        }
        held.card.read(name)
    }
    fn write(&mut self, name: &str, data: &[u8]) -> Result<(), StorageError> {
        let mut held = self.0.lock().expect("the card");
        held.writes.push((name.to_string(), data.to_vec()));
        if let Some(how) = held.fail.get("write") {
            return Err(how.clone());
        }
        held.card.write(name, data)
    }
    fn remove(&mut self, name: &str) -> Result<(), StorageError> {
        self.0.lock().expect("the card").card.remove(name)
    }
}

/// The recorded answers of the spec, with what the tests decide in front: what the
/// wallet read in a PSBT, what it signs, and whether it refuses every command.
struct Wallet {
    recorded: VectorCrypto,
    review: Result<Review, String>,
    signature: Result<String, String>,
    /// The line every answer of a command is refused with, where there is one.
    refused: Option<String>,
    locked: bool,
    /// The PSBTs the wallet was asked to read.
    reviews: Arc<Mutex<Vec<String>>>,
}

impl Wallet {
    fn new(spec: &Spec) -> Wallet {
        Wallet {
            recorded: VectorCrypto::new(spec),
            review: Ok(Review {
                inputs: 1,
                ..Review::default()
            }),
            signature: Ok(String::new()),
            refused: None,
            locked: false,
            reviews: Arc::default(),
        }
    }
    fn signing(mut self, signature: Result<String, String>) -> Wallet {
        self.signature = signature;
        self
    }
    fn reading(mut self, review: Result<Review, String>) -> Wallet {
        self.review = review;
        self
    }
    fn refusing_every_answer(mut self, line: &str) -> Wallet {
        self.refused = Some(line.to_string());
        self
    }
    fn locked(mut self) -> Wallet {
        self.locked = true;
        self
    }
}

impl Crypto for Wallet {
    fn answer(&self, command: &str, args: &str, network: &str) -> Result<String, String> {
        match &self.refused {
            Some(line) => Err(line.clone()),
            None => self.recorded.answer(command, args, network),
        }
    }
    fn sign_message(&self, request: &str, network: &str) -> Result<String, String> {
        self.recorded.sign_message(request, network)
    }
    fn show_message(&self, request: &str, network: &str) -> Result<ShownMessage, String> {
        self.recorded.show_message(request, network)
    }
    fn wallet_address(
        &self,
        wallet: &str,
        index: u32,
        branch: u32,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.recorded.wallet_address(wallet, index, branch, network)
    }
    fn show_address(
        &self,
        command: &str,
        args: &str,
        network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        self.recorded.show_address(command, args, network)
    }
    fn slip77(&self) -> Result<String, String> {
        self.recorded.slip77()
    }
    fn check_wallet(&self, name: &str, descriptor: &str) -> Result<bool, String> {
        self.recorded.check_wallet(name, descriptor)
    }
    fn add_wallet(&mut self, _name: &str, _descriptor: &str) -> Result<(), String> {
        Ok(())
    }
    fn rename_wallet(&mut self, _from: &str, _to: &str) {}
    fn remove_wallet(&mut self, _name: &str) {}
    fn generate(&mut self, words: usize) -> Result<String, String> {
        self.recorded.generate(words)
    }
    fn phrase(&self) -> Result<String, String> {
        self.recorded.phrase()
    }
    fn load_mnemonic(&mut self, _words: &str) -> Result<(), String> {
        Ok(())
    }
    fn set_passphrase(&mut self, _passphrase: &str) -> Result<bool, String> {
        Ok(false)
    }
    fn mnemonic_is_valid(&self, words: &str) -> bool {
        self.recorded.mnemonic_is_valid(words)
    }
    fn load_kept(&mut self, _from: &str) -> Result<(), String> {
        Ok(())
    }
    fn unload(&mut self) {}
    fn lock(&mut self) {}
    fn unlock(&mut self) {}
    fn is_locked(&self) -> bool {
        self.locked
    }
    fn review(&mut self, psbt: &str, _network: &str) -> Result<Review, String> {
        self.reviews
            .lock()
            .expect("the reads")
            .push(psbt.to_string());
        self.review.clone()
    }
    fn sign(&mut self, _sighash: Sighash, _confirmed: [u8; 32]) -> Result<String, String> {
        self.signature.clone()
    }
    fn cancel(&mut self) {}
}

/// The `example` of a command of the spec: its request and the answer recorded for it.
fn example(spec: &Spec, id: &str) -> (String, String) {
    let example = &spec.commands[id]["example"];
    (
        example["request"].as_str().expect("a request").to_string(),
        example["response"]
            .as_str()
            .expect("a response")
            .to_string(),
    )
}

/// The model on a state with the wallet and the card behind it, as a device without a PIN
/// on regtest whose key is loaded: an alert closed from its OK lands on the main menu.
fn model_with(state: &str, wallet: Wallet, card: Box<dyn Storage>) -> Model {
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".into()));
    vars.insert("mnemonic_loaded".to_string(), Var::Bool(true));
    vars.insert("wallets".to_string(), Var::List(vec!["Default".into()]));
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let mut model =
        Model::with_crypto(Spec::load(), state, vars, Box::new(Fixed), Box::new(wallet));
    model.set_card(card);
    model
}

fn model_on(state: &str, wallet: Wallet, card: Card) -> Model {
    model_with(state, wallet, Box::new(card))
}

/// What the wallet was asked to read: kept by the test beside the model.
type Reads = Arc<Mutex<Vec<String>>>;

/// A device on its main menu with a card: the sign example of the spec on the card, in
/// the form the legacy writes it (without the word of the command), and the wallet that
/// signs it as the spec records the answer.
struct Device {
    model: Model,
    card: Card,
    psbt: String,
    signed: String,
    reads: Reads,
}

fn device(holding: &[(&str, &str)]) -> Device {
    let spec = Spec::load();
    let (request, response) = example(&spec, "sign");
    let psbt = request
        .strip_prefix("sign ")
        .expect("a sign request")
        .to_string();
    let mut files: Vec<(&str, &str)> = vec![("sparrow.psbt", psbt.as_str())];
    files.extend(holding.iter().copied());
    let card = Card::holding(&files);
    let wallet = Wallet::new(&spec).signing(Ok(response.clone()));
    let reads = wallet.reviews.clone();
    Device {
        model: model_on("menu.main", wallet, card.clone()),
        card,
        psbt,
        signed: response,
        reads,
    }
}

/// The click on the button of the card host.
fn open(model: &mut Model) -> Snapshot {
    model
        .act(&Action::Click(OPEN.into()))
        .expect("the card host answers")
}

fn texts(snap: &Snapshot) -> Vec<&str> {
    snap.buttons.iter().map(|b| b.text.as_str()).collect()
}

fn values(snap: &Snapshot) -> Vec<Option<String>> {
    snap.buttons
        .iter()
        .map(|b| {
            b.value
                .as_ref()
                .and_then(|v| v.as_str())
                .map(str::to_string)
        })
        .collect()
}

/// The list is the one the legacy makes: the files of the root whose name ends with one
/// of its extensions whatever the case, in the order of its one sort and by extension in
/// the order it asks for them, a directory and a file of another kind left out, a long
/// name cut as it cuts it, and `Cancel` last (`select_file`, `truncate`,
/// src/hosts/sd.py:66-100).
#[test]
fn the_list_is_the_one_the_legacy_makes() {
    let spec = Spec::load();
    let long = "abcdefghijklmnopqrstuvwxyz0123456789.txt";
    let card = Card::holding(&[
        ("b.txt", "x"),
        ("A.Psbt", "x"),
        ("decoy.md", "x"),
        ("c.json", "{}"),
        (long, "x"),
        ("sparrow.psbt", "x"),
    ]);
    card.0.lock().expect("the card").others.push(Entry {
        name: "folder.psbt".into(),
        directory: true,
        size: 0,
    });
    let mut model = model_on("menu.main", Wallet::new(&spec), card.clone());

    let snap = open(&mut model);
    assert_eq!(snap.state, "sd.select_file");
    assert_eq!(snap.template, "menu");
    assert_eq!(snap.title, "Select a file");
    assert_eq!(
        snap.labels,
        [".PSBT FILES", ".TXT FILES", ".JSON FILES"],
        "a section per extension, in the order of the legacy"
    );
    assert_eq!(
        texts(&snap),
        [
            "A.Psbt",
            "sparrow.psbt",
            "abcdefghijklmnopqr...23456789.txt",
            "b.txt",
            "c.json",
            CANCEL
        ]
    );
    assert_eq!(
        values(&snap),
        [
            Some("/sd/A.Psbt".into()),
            Some("/sd/sparrow.psbt".into()),
            Some(format!("/sd/{long}")),
            Some("/sd/b.txt".into()),
            Some("/sd/c.json".into()),
            None
        ],
        "the value of a file is its path where the legacy mounts the card"
    );
    assert_eq!(
        model.stack,
        ["menu.main"],
        "the list was pushed over the main menu"
    );
    assert!(card.writes().is_empty(), "nothing is written to list");
}

/// A name is whole under 34 characters and cut from 34 (`truncate`); a section without a
/// file says so, as the legacy's menu does (`%s files - No files`), and its title is not
/// shown: the line stands in its place (src/hosts/sd.py:91-92).
#[test]
fn names_are_cut_where_the_legacy_cuts_them_and_an_empty_section_says_so() {
    let spec = Spec::load();
    let whole = "abcdefghijklmnopqrstuvwxyz012.txt";
    let cut = "abcdefghijklmnopqrstuvwxyz0123.txt";
    let card = Card::holding(&[(whole, "x"), (cut, "x")]);
    let mut model = model_on("menu.main", Wallet::new(&spec), card);
    let snap = open(&mut model);
    assert_eq!(whole.chars().count(), 33);
    assert_eq!(cut.chars().count(), 34);
    assert_eq!(
        snap.labels,
        [".PSBT FILES - NO FILES", ".TXT FILES", ".JSON FILES - NO FILES"],
        "a section without a file is its line alone, where the legacy puts it in place of the title"
    );
    assert_eq!(
        texts(&snap),
        [whole, "abcdefghijklmnopqr...wxyz0123.txt", CANCEL]
    );
}

#[test]
fn the_view_model_draws_every_file_button_and_every_header_whole() {
    let spec = Spec::load();
    let card = Card::holding(&[
        ("sparrow.psbt", "x"),
        ("fingerprint.txt", "x"),
        ("notes.md", "x"),
    ]);
    let mut model = model_on("menu.main", Wallet::new(&spec), card);
    let snap = open(&mut model);
    assert_eq!(snap.state, "sd.select_file");
    let vm = snapshot_widgets(&model.spec, &model, &snap);

    let drawn_labels: Vec<&str> = vm.labels.iter().map(|l| l.text.as_str()).collect();
    assert_eq!(
        drawn_labels,
        [
            "Select a file",
            ".PSBT FILES",
            ".TXT FILES",
            ".JSON FILES - NO FILES"
        ],
        "the title and all three section headers whole"
    );
    assert_eq!(&drawn_labels[1..], snap.labels.as_slice());

    let drawn_buttons: Vec<&str> = vm.buttons.iter().map(|b| b.text.as_str()).collect();
    assert_eq!(
        drawn_buttons,
        ["sparrow.psbt", "fingerprint.txt", CANCEL],
        "one button per listed file with the name the snapshot has, and Cancel"
    );
    assert_eq!(drawn_buttons, texts(&snap));

    let label_y = |text: &str| vm.labels.iter().find(|l| l.text == text).expect(text).y;
    let button_y = |text: &str| vm.buttons.iter().find(|b| b.text == text).expect(text).y;
    assert!(label_y("Select a file") < label_y(".PSBT FILES"));
    assert!(label_y(".PSBT FILES") < button_y("sparrow.psbt"));
    assert!(button_y("sparrow.psbt") < label_y(".TXT FILES"));
    assert!(label_y(".TXT FILES") < button_y("fingerprint.txt"));
    assert!(button_y("fingerprint.txt") < label_y(".JSON FILES - NO FILES"));
    assert!(label_y(".JSON FILES - NO FILES") < button_y(CANCEL));
    assert_eq!(
        button_y(CANCEL),
        700,
        "Cancel stays at the foot of the screen"
    );

    let card = Card::holding(&[("sparrow.psbt", "x")]);
    let mut model = model_on("menu.main", Wallet::new(&spec), card);
    let snap = open(&mut model);
    let vm = snapshot_widgets(&model.spec, &model, &snap);
    assert_eq!(
        vm.labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        [
            "Select a file",
            ".PSBT FILES",
            ".TXT FILES - NO FILES",
            ".JSON FILES - NO FILES"
        ]
    );
    assert_eq!(
        vm.buttons
            .iter()
            .map(|b| b.text.as_str())
            .collect::<Vec<_>>(),
        ["sparrow.psbt", CANCEL]
    );

    let long = "abcdefghijklmnopqrstuvwxyz0123456789.txt";
    let card = Card::holding(&[("sparrow.psbt", "x"), (long, "x")]);
    let mut model = model_on("menu.main", Wallet::new(&spec), card);
    let snap = open(&mut model);
    let vm = snapshot_widgets(&model.spec, &model, &snap);
    assert_eq!(
        vm.buttons
            .iter()
            .map(|b| b.text.as_str())
            .collect::<Vec<_>>(),
        ["sparrow.psbt", "abcdefghijklmnopqr...23456789.txt", CANCEL]
    );
}

/// A card without a file of the kinds the legacy lists is the alert of the spec, with
/// the way back gone (`HostError`, src/hosts/sd.py:80-82; an exception unwinds to the main
/// loop of the legacy, src/specter.py:204-218). No card at all, or one that cannot be
/// read, is an error before the list.
#[test]
fn a_card_without_a_file_is_the_alert_and_no_card_is_an_error_of_the_host() {
    let spec = Spec::load();
    let mut model = model_on(
        "menu.main",
        Wallet::new(&spec),
        Card::holding(&[("readme.md", "x"), ("keys.bip", "x")]),
    );
    let snap = open(&mut model);
    assert_eq!(snap.state, "alert.sd_no_files");
    assert_eq!(snap.title, "Host error");
    assert!(
        snap.message
            .ends_with("No matching files found on the SD card\nAllowed: .psbt, .txt, .json"),
        "{}",
        snap.message
    );
    assert!(model.stack.is_empty(), "the alert has no way back");
    assert_eq!(
        model
            .act(&Action::Click("OK".into()))
            .expect("the alert closes")
            .state,
        "menu.main"
    );

    let mut model = model_with("menu.main", Wallet::new(&spec), Box::new(AbsentCard::new()));
    let snap = open(&mut model);
    assert_eq!(snap.title, "Host error", "{}", snap.message);
    assert_eq!(
        snap.message, "SD card is not inserted",
        "the line of the legacy for a card that is not there"
    );
    assert_eq!(
        model
            .act(&Action::Click("OK".into()))
            .expect("the alert closes")
            .state,
        "menu.main"
    );

    let mut model = model_on(
        "menu.main",
        Wallet::new(&spec),
        Card::failing("list", StorageError::Corrupt),
    );
    let snap = open(&mut model);
    assert_eq!(
        snap.title, "Error!",
        "an error the legacy did not expect (#354)"
    );
    assert_eq!(
        snap.message,
        "Something unexpected happened...\n\nthe card is present and cannot be used"
    );
}

/// `Cancel` on the list is the end of it: nothing was asked of the wallet and nothing
/// written, and the main menu is back (`return None`, src/hosts/sd.py:46-47).
#[test]
fn cancel_on_the_list_comes_back_and_nothing_happens() {
    let spec = Spec::load();
    let card = Card::holding(&[("sparrow.psbt", "x")]);
    let mut model = model_on("menu.main", Wallet::new(&spec), card.clone());
    open(&mut model);
    let snap = model.act(&Action::Click(CANCEL.into())).expect("back");
    assert_eq!(snap.state, "menu.main");
    assert!(model.stack.is_empty());
    assert!(!model.in_host_request());
    assert_eq!(model.host_result, None);
    assert!(card.writes().is_empty());
}

/// A PSBT on the card is a request to sign: reviewed and confirmed on the device, as over
/// USB; then the answer is written next to the file, under the name the legacy gives it,
/// and the prompt of the legacy tells of it (`send_data`, src/hosts/sd.py:114-141). The
/// file the request came from is as it was, and no screen says the transaction is signed:
/// that alert is the last screen of the way over USB.
#[test]
fn a_psbt_on_the_card_is_signed_on_the_device_and_written_next_to_itself() {
    let mut d = device(&[]);
    let snap = open(&mut d.model);
    assert_eq!(snap.state, "sd.select_file");
    let snap = d
        .model
        .act(&Action::Click("sparrow.psbt".into()))
        .expect("the request opens");
    assert_eq!(
        snap.state, "tx.confirm",
        "the review comes first, and nothing is signed before the user"
    );
    assert!(
        !snap.popup,
        "the screens of a request of the card are screens, not popups"
    );
    assert!(d.card.writes().is_empty());
    assert_eq!(
        *d.reads.lock().expect("the reads"),
        [d.psbt.clone()],
        "the file was handed to the wallet as the request without the word of its command"
    );

    let snap = d.model.act(&Action::Click(CONFIRM.into())).expect("signed");
    assert_eq!(snap.state, "prompt.sd_saved");
    assert_eq!(snap.title, "Success!");
    assert_eq!(
        snap.message,
        "\n\nProcessed request is saved to\n\nsparrow.signed.73c5da0a.psbt\n\nShow as QR code?"
    );
    assert_eq!(texts(&snap), [CANCEL, CONFIRM]);
    assert!(
        d.model
            .trace
            .iter()
            .all(|snap| snap.state != "alert.tx_signed"),
        "{:?}",
        d.model.trace.iter().map(|s| &s.state).collect::<Vec<_>>()
    );
    assert!(!d.model.in_host_request());
    assert!(
        d.model.stack.is_empty(),
        "the prompt has the main menu under it and nothing more"
    );
    let mut names = d.card.names();
    names.sort();
    assert_eq!(names, ["sparrow.psbt", "sparrow.signed.73c5da0a.psbt"]);
    assert_eq!(
        d.card.bytes("sparrow.signed.73c5da0a.psbt"),
        d.signed,
        "the answer of the wallet is the file, as it is"
    );
    assert_eq!(
        d.card.bytes("sparrow.psbt"),
        d.psbt,
        "the file the request came from is as it was"
    );
    assert_eq!(d.card.writes().len(), 1);

    // the prompt is left: the main menu is back, and nothing of the answer stays
    let snap = d.model.act(&Action::Click(CANCEL.into())).expect("left");
    assert_eq!(snap.state, "menu.main");
    assert!(d.model.stack.is_empty());
    assert!(
        d.model.vars.get("payload").is_none(),
        "the answer is let go of"
    );
    assert!(!d.model.has_signed_psbt());
}

/// The prompt offers the code of what was saved, as the legacy does: for a PSBT the menu
/// of the forms, then the code of the PSBT itself (`_show_qr`, src/hosts/sd.py:148-163);
/// for anything else the code of the text.
#[test]
fn the_prompt_offers_the_code_of_what_was_saved() {
    let mut d = device(&[]);
    open(&mut d.model);
    d.model
        .act(&Action::Click("sparrow.psbt".into()))
        .expect("the review");
    d.model.act(&Action::Click(CONFIRM.into())).expect("saved");
    let snap = d
        .model
        .act(&Action::Click(CONFIRM.into()))
        .expect("the forms");
    assert_eq!(snap.state, "menu.sd_qr_format");
    assert!(texts(&snap).contains(&"Text"), "{:?}", snap.labels);
    let snap = d
        .model
        .act(&Action::Click("Text".into()))
        .expect("the code");
    assert_eq!(snap.state, "alert.tx_signed");
    let frame = d.model.signed_psbt_frame().expect("a code");
    assert_eq!(frame.part, 1);
    if frame.total == 1 {
        assert_eq!(
            frame.text, d.signed,
            "the code is of the PSBT the answer is the base64 of"
        );
    } else {
        assert!(
            d.signed.starts_with(&frame.text),
            "the first part of the base64 of the PSBT: {}",
            frame.text
        );
    }
    let snap = d.model.act(&Action::Click("Close".into())).expect("closed");
    assert_eq!(snap.state, "menu.main");
    assert!(!d.model.has_signed_psbt());
    assert!(d.model.vars.get("payload").is_none());
}

/// A file that is there already is asked about before anything is written: `Cancel`
/// leaves it and shows nothing more, `Confirm` writes over it (`Overwrite?`,
/// src/hosts/sd.py:123-126).
#[test]
fn a_file_that_is_there_already_is_asked_about() {
    let mut d = device(&[("sparrow.signed.73c5da0a.psbt", "what was there")]);
    open(&mut d.model);
    d.model
        .act(&Action::Click("sparrow.psbt".into()))
        .expect("the review");
    let snap = d.model.act(&Action::Click(CONFIRM.into())).expect("asked");
    assert_eq!(snap.state, "dyn.sd_overwrite");
    assert_eq!(snap.title, "Overwrite?");
    assert_eq!(
        snap.message,
        "File sparrow.signed.73c5da0a.psbt exists. Overwrite?"
    );
    assert_eq!(texts(&snap), [CANCEL, CONFIRM]);
    assert!(
        d.card.writes().is_empty(),
        "nothing is written before the answer"
    );

    let snap = d
        .model
        .act(&Action::Click(CANCEL.into()))
        .expect("left as it was");
    assert_eq!(snap.state, "menu.main");
    assert_eq!(
        d.card.bytes("sparrow.signed.73c5da0a.psbt"),
        "what was there"
    );
    assert!(d.card.writes().is_empty());
    assert!(
        d.model.vars.get("payload").is_none(),
        "the answer of the request backed out is let go of"
    );

    open(&mut d.model);
    d.model
        .act(&Action::Click("sparrow.psbt".into()))
        .expect("the review");
    let snap = d
        .model
        .act(&Action::Click(CONFIRM.into()))
        .expect("asked again");
    assert_eq!(snap.state, "dyn.sd_overwrite");
    let snap = d
        .model
        .act(&Action::Click(CONFIRM.into()))
        .expect("written over");
    assert_eq!(snap.state, "prompt.sd_saved");
    assert_eq!(d.card.bytes("sparrow.signed.73c5da0a.psbt"), d.signed);
    assert_eq!(d.card.writes().len(), 1);
}

/// Two quirks of the legacy are kept: a file that starts with the word of the command is
/// not given a second one, and `.PSBT` is a file to sign in the list but not one where the
/// name of the answer is made, so it ends with `completed` as any other file does; every
/// `.psbt` of a name is replaced (`endswith(".psbt")`, src/hosts/sd.py:55, :104-111).
#[test]
fn the_word_of_the_command_is_not_doubled_and_an_uppercase_psbt_is_completed() {
    let spec = Spec::load();
    let (request, signed) = example(&spec, "sign");
    let psbt = request
        .strip_prefix("sign ")
        .expect("a sign request")
        .to_string();
    let twice = "two.psbt.psbt";
    let card = Card::holding(&[
        ("told.psbt", &format!("sign {psbt}")),
        ("X.PSBT", &psbt),
        (twice, &psbt),
    ]);
    let mut model = model_on(
        "menu.main",
        Wallet::new(&spec).signing(Ok(signed.clone())),
        card.clone(),
    );
    let snap = open(&mut model);
    assert_eq!(texts(&snap), ["X.PSBT", "told.psbt", twice, CANCEL]);

    let snap = model
        .act(&Action::Click("told.psbt".into()))
        .expect("the request opens");
    assert_eq!(
        snap.state, "tx.confirm",
        "the file is a request as it stands"
    );
    let snap = model.act(&Action::Click(CONFIRM.into())).expect("saved");
    assert_eq!(snap.state, "prompt.sd_saved");
    assert!(
        snap.message.contains("told.signed.73c5da0a.psbt"),
        "{}",
        snap.message
    );
    assert_eq!(card.bytes("told.signed.73c5da0a.psbt"), signed);
    model.act(&Action::Click(CANCEL.into())).expect("left");

    open(&mut model);
    let snap = model
        .act(&Action::Click("X.PSBT".into()))
        .expect("the request opens");
    assert_eq!(
        snap.state, "tx.confirm",
        "a PSBT without the word of the command is a request to sign as its payload says"
    );
    let snap = model.act(&Action::Click(CONFIRM.into())).expect("saved");
    assert!(
        snap.message.contains("X.completed.73c5da0a.PSBT"),
        "{}",
        snap.message
    );
    assert_eq!(card.bytes("X.completed.73c5da0a.PSBT"), signed);
    model.act(&Action::Click(CANCEL.into())).expect("left");

    open(&mut model);
    let snap = model
        .act(&Action::Click(twice.into()))
        .expect("the request opens");
    assert_eq!(snap.state, "tx.confirm");
    let snap = model.act(&Action::Click(CONFIRM.into())).expect("saved");
    assert!(
        snap.message
            .contains("two.signed.73c5da0a.psbt.signed.73c5da0a.psbt"),
        "every `.psbt` of the name is replaced: {}",
        snap.message
    );
}

/// What the wallet refuses is the alert of the host with the message of the refusal
/// (`raise HostError(str(e))`): a binary PSBT, which the card host hands to the wallet
/// with the word of the command before it, as over USB.
#[test]
fn what_the_wallet_refuses_is_the_alert_of_the_host_and_nothing_is_written() {
    let spec = Spec::load();
    let refused = "error: Invalid PSBT magic!";
    let wallet = Wallet::new(&spec).reading(Err(refused.to_string()));
    let card = Card::default();
    let binary: &[u8] = b"psbt\xff\x00\xff\x01q\x00\x00\x00\x00\x00\x00\x00\x01";
    card.0
        .lock()
        .expect("the card")
        .card
        .write("sparrow.psbt", binary)
        .expect("written");
    let mut model = model_on("menu.main", wallet, card.clone());
    open(&mut model);
    let snap = model
        .act(&Action::Click("sparrow.psbt".into()))
        .expect("an alert");
    assert_eq!(snap.title, "Host error");
    assert_eq!(
        snap.message, "Invalid PSBT magic!",
        "the message alone, as a BaseError prints it"
    );
    assert!(
        model.stack.is_empty(),
        "an error unwinds to the main loop of the legacy"
    );
    assert_eq!(
        model
            .act(&Action::Click("OK".into()))
            .expect("the alert closes")
            .state,
        "menu.main"
    );
    assert!(!model.in_host_request());
    assert!(card.writes().is_empty());
}

/// A file that is gone between the list and the choice: the legacy raises before its
/// menu (`HostError`, src/hosts/sd.py:80-82); the row of the spec says the same.
#[test]
fn a_file_gone_since_the_list_is_no_matching_file() {
    let spec = Spec::load();
    let card = Card::failing("read", StorageError::NotFound);
    let _ = card
        .0
        .lock()
        .expect("the card")
        .card
        .write("sparrow.psbt", b"x")
        .expect("written");
    let mut model = model_on("menu.main", Wallet::new(&spec), card);
    open(&mut model);
    let snap = model
        .act(&Action::Click("sparrow.psbt".into()))
        .expect("an alert");
    assert_eq!(snap.title, "Host error");
    assert_eq!(snap.message, "No matching files found on the SD card");
}

/// An answer that needs no screen is written at once, as the legacy's main menu hands
/// what an app answers straight to `send_data` (src/specter.py:387): under a name that
/// ends with `completed.<fingerprint>`.
#[test]
fn an_answer_that_needs_no_screen_is_written_at_once() {
    let spec = Spec::load();
    let card = Card::holding(&[
        ("fp.txt", "fingerprint"),
        ("wallets.json", "listwallets"),
        ("line.txt", "fingerprint\n"),
    ]);
    let mut model = model_on("menu.main", Wallet::new(&spec), card.clone());
    open(&mut model);
    let snap = model
        .act(&Action::Click("fp.txt".into()))
        .expect("answered");
    assert_eq!(snap.state, "prompt.sd_saved");
    assert!(
        snap.message
            .ends_with("fp.completed.73c5da0a.txt\n\nShow as QR code?"),
        "{}",
        snap.message
    );
    assert_eq!(card.bytes("fp.completed.73c5da0a.txt"), FINGERPRINT);
    assert!(!snap.popup);
    // the code of an answer that is not a PSBT is the text of it
    let snap = model.act(&Action::Click(CONFIRM.into())).expect("the code");
    assert_eq!(snap.state, "alert.tx_signed");
    assert_eq!(
        model.signed_psbt_frame().expect("a code").text,
        "NzNjNWRhMGE=",
        "base64 of the answer"
    );
    assert_eq!(
        model
            .act(&Action::Click("Close".into()))
            .expect("closed")
            .state,
        "menu.main"
    );

    open(&mut model);
    let snap = model
        .act(&Action::Click("wallets.json".into()))
        .expect("answered");
    assert_eq!(snap.state, "prompt.sd_saved");
    assert!(
        snap.message.contains("wallets.completed.73c5da0a.json"),
        "{}",
        snap.message
    );
    assert_eq!(
        card.bytes("wallets.completed.73c5da0a.json"),
        "[\"Default\"]"
    );

    // a file that ends with a line break is a request no app knows: the legacy takes the
    // word of the command as the first 20 bytes up to a space, break included
    // (`get_prefix`, src/app.py:32-37)
    model
        .act(&Action::Click(CANCEL.into()))
        .expect("the prompt is left");
    open(&mut model);
    let snap = model
        .act(&Action::Click("line.txt".into()))
        .expect("an alert");
    assert_eq!(snap.title, "Host error");
    assert!(
        snap.message.starts_with("Can't find matching app"),
        "{}",
        snap.message
    );
    assert_eq!(
        card.names().len(),
        5,
        "the three files and the two answers: nothing more is written"
    );
}

/// A request the user backs out of writes nothing and shows nothing: the `False` of the
/// legacy's rule goes nowhere (src/specter.py:386-387).
#[test]
fn a_request_the_user_backs_out_of_writes_nothing() {
    let spec = Spec::load();
    let card = Card::holding(&[
        ("sparrow.psbt", "cHNidP8B"),
        ("msg.txt", "signmessage m/84h/1h/0h/0/0 ascii:hello"),
    ]);
    let mut model = model_on("menu.main", Wallet::new(&spec), card.clone());
    open(&mut model);
    assert_eq!(
        model
            .act(&Action::Click("sparrow.psbt".into()))
            .expect("the review")
            .state,
        "tx.confirm"
    );
    let snap = model
        .act(&Action::Click(CANCEL.into()))
        .expect("backed out");
    assert_eq!(snap.state, "menu.main");
    assert!(!model.in_host_request());
    assert!(model.stack.is_empty());

    open(&mut model);
    let snap = model
        .act(&Action::Click("msg.txt".into()))
        .expect("the prompt");
    assert_eq!(snap.state, "prompt.signmessage");
    let snap = model
        .act(&Action::Click(CANCEL.into()))
        .expect("backed out");
    assert_eq!(snap.state, "menu.main");
    assert!(!model.in_host_request());
    assert!(card.writes().is_empty(), "nothing was written");
    assert_eq!(card.names().len(), 2, "no file was made");
}

/// An error of an app is the alert of the host with its message, and nothing is written:
/// a locked device, and a command the wallet refuses.
#[test]
fn an_error_of_an_app_is_the_alert_of_the_host() {
    let spec = Spec::load();
    let card = Card::holding(&[("fp.txt", "fingerprint")]);
    let mut model = model_on("menu.main", Wallet::new(&spec).locked(), card.clone());
    open(&mut model);
    let snap = model
        .act(&Action::Click("fp.txt".into()))
        .expect("an alert");
    assert_eq!(snap.title, "Host error");
    assert!(
        !snap.message.is_empty(),
        "the line of the legacy for a locked keystore: {}",
        snap.message
    );
    assert!(card.writes().is_empty());

    let mut model = model_on(
        "menu.main",
        Wallet::new(&spec).refusing_every_answer("error: Device is locked"),
        card.clone(),
    );
    open(&mut model);
    let snap = model
        .act(&Action::Click("fp.txt".into()))
        .expect("an alert");
    assert_eq!(snap.title, "Host error");
    assert_eq!(snap.message, "Device is locked");
    assert!(model.stack.is_empty());
    assert!(card.writes().is_empty());
    assert_eq!(
        model
            .act(&Action::Click("OK".into()))
            .expect("the alert closes")
            .state,
        "menu.main"
    );
}

/// A card that cannot be asked, or that fails at the write, shows an error and no
/// success, and the file is as it was (`reset_and_mount`, `send_data`).
#[test]
fn a_card_that_fails_at_the_save_shows_the_error_and_no_success() {
    let spec = Spec::load();
    let bare = device(&[]);
    let cases: [(&'static str, StorageError, &str, &str); 4] = [
        (
            "exists",
            StorageError::Corrupt,
            "Error!",
            "the card is present and cannot be used",
        ),
        (
            "exists",
            StorageError::Absent,
            "Host error",
            "SD card is not inserted",
        ),
        ("write", StorageError::NoRoom, "Error!", "the card is full"),
        (
            "write",
            StorageError::Absent,
            "Error!",
            "the card is not present",
        ),
    ];
    for (call, how, title, message) in cases {
        let message = if title == "Error!" {
            &format!("Something unexpected happened...\n\n{message}")
        } else {
            message
        };
        let card = Card::failing(call, how);
        let _ = card
            .0
            .lock()
            .expect("the card")
            .card
            .write("sparrow.psbt", bare.psbt.as_bytes())
            .expect("written");
        let mut model = model_on(
            "menu.main",
            Wallet::new(&spec).signing(Ok(bare.signed.clone())),
            card.clone(),
        );
        open(&mut model);
        assert_eq!(
            model
                .act(&Action::Click("sparrow.psbt".into()))
                .expect("the review")
                .state,
            "tx.confirm"
        );
        let snap = model.act(&Action::Click(CONFIRM.into())).expect("an alert");
        assert_eq!(
            (snap.title.as_str(), snap.message.as_str()),
            (title, message),
            "a failure of {call}"
        );
        assert!(
            model
                .trace
                .iter()
                .all(|snap| snap.state != "prompt.sd_saved"),
            "no success without the file"
        );
        assert!(!model.has_signed_psbt());
        assert!(
            model.vars.get("payload").is_none(),
            "the answer does not stay in the model"
        );
        assert_eq!(
            card.names(),
            ["sparrow.psbt"],
            "nothing more is on the card after a failure of {call}"
        );
    }
}

/// The import menu keeps the row the spec has: its alert of a card without a file,
/// whatever the card holds. A card that is not there is the error of the host there too.
#[test]
fn the_import_menu_keeps_its_alert() {
    let spec = Spec::load();
    let card = Card::holding(&[("words.txt", "x")]);
    let mut model = model_on("import.source", Wallet::new(&spec), card);
    assert_eq!(open(&mut model).state, "alert.sd_no_files");
    let mut model = model_with(
        "import.source",
        Wallet::new(&spec),
        Box::new(AbsentCard::new()),
    );
    assert_eq!(open(&mut model).message, "SD card is not inserted");
}

/// The way over USB is as it was: the alert of the signed transaction is its last screen,
/// and nothing goes to the card.
#[test]
fn the_way_over_usb_shows_its_alert_and_writes_nothing() {
    let spec = Spec::load();
    let (request, signed) = example(&spec, "sign");
    let card = Card::default();
    let mut model = model_on(
        "menu.main",
        Wallet::new(&spec).signing(Ok(signed)),
        card.clone(),
    );
    let first = model.host_begin(&request).expect("the review");
    assert_eq!(first.state, "tx.confirm");
    assert!(first.popup, "a request over USB is a popup");
    let snap = model.act(&Action::Click(CONFIRM.into())).expect("signed");
    assert_eq!(snap.state, "alert.tx_signed");
    assert!(card.writes().is_empty());
}
