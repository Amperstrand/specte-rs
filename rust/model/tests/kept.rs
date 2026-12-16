//! What the card keeps for the device between two starts (#338, step (a)): the wallets the
//! host brings and the name of the device (`rust/model/src/kept.rs`).
//!
//! Every test here drives the model with the recorded answers on a card of its own (the
//! memory card of the crate, behind a handle that writes down what it was asked), and then
//! starts a **second model on the same card**, as the start of a device after a power cycle
//! is: nothing of the first survives, the key is loaded again, and what the device lists
//! comes from the card. What the wallet behind the seam has is asked through it: the screen
//! of an address opens for a wallet it has and refuses one it does not.
//!
//! What a card that is FAT does with a path is `rust/board/card/tests/card.rs`. End to end,
//! with the real wallet and a volume the DOS tools read back: `rust/board/device/tests/
//! kept.rs`, and the journey of the power cycle (`rust/board/tools/journey.py`).

mod support {
    include!("support/commands.rs");
}

use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};

use specte_model::*;

/// The network of the stories.
const NETWORK: &str = "regtest";
/// The folder of the wallets of the test mnemonic on the card: the fingerprint the
/// recorded wallet answers, on the network of the stories.
const KEY: &str = "specte-rs/73c5da0a/regtest";
const LEGACY: &str = "Legacy";
/// The descriptor of the story `host.addwallet`, as the host sends it.
const DESCRIPTOR: &str = "wpkh([73c5da0a/44h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/*)";
const ADD_LEGACY: &str = "addwallet Legacy&wpkh([73c5da0a/44h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/*)";

/// What the card of the test holds and was asked: shared between the card the model has
/// and the test that reads it back, and between the models of one test, which start on it
/// one after the other.
#[derive(Default)]
struct Held {
    card: MemoryCard,
    /// Every write the model asked for and that went in, in order.
    writes: Vec<(String, Vec<u8>)>,
    /// Every write the model asked for, written or refused: the count a refusal is told by.
    asks: usize,
    /// The write of the model (from 1) that is refused, and every one after it; `how`.
    refuse_from: Option<(usize, StorageError)>,
    /// There, and not to be read: every call but `present` answers `Corrupt`.
    corrupt: bool,
}

#[derive(Clone, Default)]
struct Card(Arc<Mutex<Held>>);

impl Card {
    /// A card that holds files already: what an earlier start of the device left on it.
    fn holding(files: &[(&str, &str)]) -> Card {
        let card = Card::default();
        for (name, bytes) in files {
            card.0
                .lock()
                .expect("the card")
                .card
                .write(name, bytes.as_bytes())
                .expect("written");
        }
        card
    }

    /// A card that refuses every write from the `from`-th, with `how`.
    fn refusing(from: usize, how: StorageError) -> Card {
        Card(Arc::new(Mutex::new(Held {
            refuse_from: Some((from, how)),
            ..Held::default()
        })))
    }

    /// A card that is there and cannot be read.
    fn corrupt() -> Card {
        Card(Arc::new(Mutex::new(Held {
            corrupt: true,
            ..Held::default()
        })))
    }

    fn with<T>(&self, read: impl FnOnce(&mut Held) -> T) -> T {
        read(&mut self.0.lock().expect("the card"))
    }

    /// The entries of the root of the card.
    fn names(&self) -> Vec<String> {
        self.with(|held| {
            held.card
                .list()
                .expect("listed")
                .into_iter()
                .map(|entry| entry.name)
                .collect()
        })
    }

    fn holds(&self, path: &str) -> bool {
        self.with(|held| held.card.exists(path).expect("asked"))
    }

    /// A file of the card as text.
    fn bytes(&self, path: &str) -> String {
        String::from_utf8(self.with(|held| held.card.read(path).expect("read"))).expect("text")
    }

    fn writes(&self) -> Vec<(String, Vec<u8>)> {
        self.with(|held| held.writes.clone())
    }
}

impl Storage for Card {
    fn present(&mut self) -> bool {
        true
    }
    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        self.with(|held| {
            if held.corrupt {
                Err(StorageError::Corrupt)
            } else {
                held.card.list()
            }
        })
    }
    fn list_dir(&mut self, path: &str) -> Result<Vec<Entry>, StorageError> {
        self.with(|held| {
            if held.corrupt {
                Err(StorageError::Corrupt)
            } else {
                held.card.list_dir(path)
            }
        })
    }
    fn exists(&mut self, name: &str) -> Result<bool, StorageError> {
        self.with(|held| {
            if held.corrupt {
                Err(StorageError::Corrupt)
            } else {
                held.card.exists(name)
            }
        })
    }
    fn read(&mut self, name: &str) -> Result<Vec<u8>, StorageError> {
        self.with(|held| {
            if held.corrupt {
                Err(StorageError::Corrupt)
            } else {
                held.card.read(name)
            }
        })
    }
    fn write(&mut self, name: &str, data: &[u8]) -> Result<(), StorageError> {
        let mut held = self.0.lock().expect("the card");
        if held.corrupt {
            return Err(StorageError::Corrupt);
        }
        held.asks += 1;
        if let Some((from, how)) = &held.refuse_from {
            if held.asks >= *from {
                return Err(how.clone());
            }
        }
        held.card.write(name, data)?;
        held.writes.push((name.to_string(), data.to_vec()));
        Ok(())
    }
    fn remove(&mut self, name: &str) -> Result<(), StorageError> {
        self.with(|held| {
            if held.corrupt {
                Err(StorageError::Corrupt)
            } else {
                held.card.remove(name)
            }
        })
    }
}

struct Fixed;
impl Clock for Fixed {
    fn now_ns(&mut self) -> u64 {
        1
    }
}

/// A model starting on a screen, with the recorded answers and a card of the test.
fn model_on(start: &str, network: &str, card: Box<dyn Storage>) -> Model {
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str(network.to_string()));
    let crypto: Box<dyn Crypto> = Box::new(VectorCrypto::new(&Spec::load()));
    Model::with_storage(Spec::load(), start, vars, Box::new(Fixed), crypto, card)
}

/// A new PIN is set and the recovery phrase of the stories is entered: the device is on
/// its main menu, its key loaded, open to its host.
fn unlock(model: &mut Model) {
    for _ in 0..2 {
        support::pin(model, support::PIN);
    }
    support::tap(model, "Enter recovery phrase");
    model
        .act(&Action::Mnemonic(support::WORDS.into()))
        .expect("the words are taken");
    support::tap(model, "<DONE>");
    assert_eq!(model.state, "menu.main");
}

/// The device starts again on the card: a model that holds nothing of an earlier one.
fn started_again(card: &Card, network: &str) -> Model {
    let mut model = model_on("boot", network, Box::new(card.clone()));
    unlock(&mut model);
    model
}

/// A request of the host, and what it was answered.
fn asked(model: &mut Model, request: &str, confirm: Option<&str>) -> String {
    model
        .act(&Action::Host {
            request: request.to_string(),
            confirm: confirm.map(String::from),
        })
        .expect("the request reaches the device");
    model.host_result.clone().expect("the host was answered")
}

fn wallets(model: &mut Model) -> String {
    asked(model, "listwallets", None)
}

/// How many times the wallet was asked for the fingerprint of the key.
fn fingerprint_asks(model: &Model) -> usize {
    model
        .fallbacks()
        .iter()
        .filter(|line| line.asked == "answer" && line.what == "fingerprint")
        .count()
}

/// Whether an alert was shown since the model started.
fn no_alert(model: &Model) -> bool {
    !model
        .trace
        .iter()
        .any(|snap| snap.state.starts_with("alert.") || snap.state == "error")
}

/// The list of the wallets: from the main menu, or from where a request of the host leaves
/// the device, which is the list already.
fn into_wallets(model: &mut Model) {
    if model.state == "menu.main" {
        support::tap(model, "Wallets");
    }
    assert_eq!(model.state, "wallets.list");
}

/// The way of the story `wallets.rename`, on another wallet.
fn rename(model: &mut Model, from: &str, to: &str) {
    into_wallets(model);
    support::tap(model, from);
    support::tap(model, "<SETTINGS>");
    support::tap(model, "<EDIT>");
    model
        .act(&Action::Text(to.into()))
        .expect("the name is typed");
    support::tap(model, "<DONE>");
}

/// The way of the story `ways_back.delete_confirm`, on another wallet.
fn remove(model: &mut Model, wallet: &str) {
    into_wallets(model);
    support::tap(model, wallet);
    support::tap(model, "<SETTINGS>");
    support::tap(model, "\u{F014} Delete wallet");
    support::tap(model, "Confirm");
}

/// A wallet the host brings is kept on the card at its Confirm, and only there: two files
/// under the folder of the port, the descriptor as the host sent it and the name the device
/// lists. Nothing else is written, the name of the device least of all.
#[test]
fn a_wallet_the_host_brings_is_kept_on_the_card_under_the_folder_of_the_port() {
    let card = Card::default();
    let mut model = started_again(&card, NETWORK);
    assert_eq!(
        card.writes(),
        Vec::<(String, Vec<u8>)>::new(),
        "a start of the device writes nothing"
    );
    assert_eq!(
        asked(&mut model, ADD_LEGACY, Some("Cancel")),
        "error: User cancelled"
    );
    assert_eq!(
        card.writes(),
        Vec::<(String, Vec<u8>)>::new(),
        "and a request refused writes nothing"
    );
    assert_eq!(asked(&mut model, ADD_LEGACY, Some("Confirm")), "success");
    assert_eq!(wallets(&mut model), r#"["Default", "Legacy"]"#);
    assert_eq!(
        card.writes(),
        [
            (
                format!("{KEY}/0/descriptor"),
                DESCRIPTOR.as_bytes().to_vec()
            ),
            (format!("{KEY}/0/meta"), br#"{"name": "Legacy"}"#.to_vec()),
        ]
    );
    // the root of the card shows the folder of the port, and not the files in it
    assert_eq!(card.names(), ["specte-rs"]);
    assert_eq!(
        card.holds("specte-rs/label"),
        false,
        "no name was asked for"
    );
}

/// The device starts again on the same card: the wallet is the device's from the card, the
/// host is answered its name, and the wallet behind the seam has it (the screen of an
/// address opens for it, where it refuses a wallet it does not have). The wallet was asked
/// for the fingerprint of the key once, for the folder.
#[test]
fn the_device_started_again_on_the_same_card_lists_the_wallet_and_the_wallet_has_it() {
    let card = Card::default();
    let mut first = started_again(&card, NETWORK);
    asked(&mut first, ADD_LEGACY, Some("Confirm"));
    let mut again = started_again(&card, NETWORK);
    assert_eq!(wallets(&mut again), r#"["Default", "Legacy"]"#);
    support::tap(&mut again, "Wallets");
    support::tap(&mut again, LEGACY);
    let shown = again.snapshot();
    assert_eq!(
        shown.state, "wallet.address",
        "{} / {}",
        shown.title, shown.message
    );
    assert!(shown.title.contains(LEGACY), "{}", shown.title);
    assert_eq!(fingerprint_asks(&again), 1);
    assert_eq!(
        card.writes().len(),
        2,
        "a start of the device writes nothing"
    );
    // where the card holds no folder of the port, the wallet is asked nothing of the key
    let empty = Card::default();
    let mut none = started_again(&empty, NETWORK);
    assert_eq!(wallets(&mut none), r#"["Default"]"#);
    assert_eq!(fingerprint_asks(&none), 0);
}

/// The folder of a wallet is the fingerprint of its key and the network of the device:
/// what lies under another is not loaded, and a wallet is written under the one of the
/// device.
#[test]
fn a_wallet_is_kept_under_the_fingerprint_of_its_key_and_the_network_of_the_device() {
    let card = Card::holding(&[
        ("specte-rs/00000000/regtest/0/descriptor", DESCRIPTOR),
        (
            "specte-rs/00000000/regtest/0/meta",
            r#"{"name": "Another key"}"#,
        ),
        ("specte-rs/73c5da0a/main/0/descriptor", DESCRIPTOR),
        ("specte-rs/73c5da0a/main/0/meta", r#"{"name": "On main"}"#),
    ]);
    let mut on_regtest = started_again(&card, NETWORK);
    assert_eq!(
        wallets(&mut on_regtest),
        r#"["Default"]"#,
        "the wallets of another key and of another network are not this device's"
    );
    let mut on_main = started_again(&card, "main");
    assert_eq!(wallets(&mut on_main), r#"["Default", "On main"]"#);
    // and a wallet goes under the network of the device that takes it
    assert_eq!(
        asked(&mut on_regtest, ADD_LEGACY, Some("Confirm")),
        "success"
    );
    assert!(card.holds(&format!("{KEY}/0/descriptor")), "under regtest");
    assert!(
        !card.holds("specte-rs/73c5da0a/main/1/descriptor"),
        "and nowhere else"
    );
    assert_eq!(card.names(), ["specte-rs"]);
}

/// An empty card, a card that cannot be read and no card: nothing is loaded, nothing is
/// asked of the wallet beyond the key, and no screen says anything.
#[test]
fn an_empty_card_a_corrupt_card_and_no_card_load_nothing_and_say_nothing() {
    let empty = Card::default();
    let mut model = started_again(&empty, NETWORK);
    assert_eq!(wallets(&mut model), r#"["Default"]"#);
    assert_eq!(
        fingerprint_asks(&model),
        0,
        "nothing is asked of the wallet where the card holds no folder of the port"
    );
    assert!(no_alert(&model));

    let corrupt = Card::corrupt();
    let mut model = started_again(&corrupt, NETWORK);
    assert_eq!(wallets(&mut model), r#"["Default"]"#);
    assert!(no_alert(&model));

    let mut model = model_on("boot", NETWORK, Box::new(AbsentCard::new()));
    unlock(&mut model);
    assert_eq!(wallets(&mut model), r#"["Default"]"#);
    assert_eq!(
        model.vars.get("label"),
        Some(&Var::Str("Specter-DIY".into()))
    );
    assert!(no_alert(&model));
}

/// A rename and a removal on the device follow the wallet on the card, the next wallet
/// takes the number after the highest one (as the legacy numbers its folders,
/// manager.py:780-791), and the default wallet, which has no folder, is renamed for the
/// session alone.
#[test]
fn a_rename_and_a_removal_follow_the_wallet_on_the_card() {
    let card = Card::default();
    let mut model = started_again(&card, NETWORK);
    asked(&mut model, ADD_LEGACY, Some("Confirm"));
    asked(
        &mut model,
        &format!("addwallet Second&{}", DESCRIPTOR.replace("/0/*", "/1/*")),
        Some("Confirm"),
    );
    assert!(
        card.holds(&format!("{KEY}/1/meta")),
        "the second wallet is under the next number"
    );
    rename(&mut model, LEGACY, "Savings");
    assert_eq!(wallets(&mut model), r#"["Default", "Savings", "Second"]"#);
    assert_eq!(
        card.bytes(&format!("{KEY}/0/meta")),
        r#"{"name": "Savings"}"#
    );
    assert_eq!(
        card.bytes(&format!("{KEY}/0/descriptor")),
        DESCRIPTOR,
        "the descriptor is as it was"
    );
    assert_eq!(
        card.bytes(&format!("{KEY}/1/meta")),
        r#"{"name": "Second"}"#
    );

    let mut again = started_again(&card, NETWORK);
    assert_eq!(wallets(&mut again), r#"["Default", "Savings", "Second"]"#);
    remove(&mut again, "Savings");
    assert_eq!(wallets(&mut again), r#"["Default", "Second"]"#);
    assert_eq!(
        card.holds(&format!("{KEY}/0/descriptor")),
        false,
        "the two files go"
    );
    assert_eq!(card.holds(&format!("{KEY}/0/meta")), false);
    assert!(
        card.holds(&format!("{KEY}/1/descriptor")),
        "and the others stay"
    );
    assert_eq!(
        asked(
            &mut again,
            &format!("addwallet Third&{}", DESCRIPTOR.replace("/0/*", "/2/*")),
            Some("Confirm")
        ),
        "success"
    );
    assert!(
        card.holds(&format!("{KEY}/2/meta")),
        "after the highest, and not in the place of the one removed"
    );

    // the default wallet has no folder: a rename of it is for the session
    let written = card.writes().len();
    rename(&mut again, "Default", "Mine");
    assert_eq!(wallets(&mut again), r#"["Mine", "Second", "Third"]"#);
    assert_eq!(card.writes().len(), written, "nothing was written for it");
    let mut third = started_again(&card, NETWORK);
    assert_eq!(
        wallets(&mut third),
        r#"["Default", "Second", "Third"]"#,
        "the removal holds over a start, in numeric order"
    );
}

/// The name the host asks for is kept at its Confirm, as one file. A Cancel writes
/// nothing, an empty name is refused before any screen, and the device started again
/// answers the name: from the moment its host may ask, which is the PIN.
#[test]
fn the_name_of_the_device_is_kept_on_the_card_and_is_answered_after_a_start() {
    let card = Card::default();
    let mut model = started_again(&card, NETWORK);
    assert_eq!(asked(&mut model, "getlabel", None), "Specter-DIY");
    assert_eq!(asked(&mut model, "setlabel Foo", Some("Confirm")), "Foo");
    assert_eq!(asked(&mut model, "getlabel", None), "Foo");
    assert_eq!(
        card.writes(),
        [("specte-rs/label".to_string(), b"Foo".to_vec())]
    );
    assert_eq!(
        asked(&mut model, "setlabel Bar", Some("Cancel")),
        "error: User cancelled"
    );
    assert_eq!(
        asked(&mut model, "getlabel", None),
        "Foo",
        "a Cancel changes nothing"
    );
    assert_eq!(
        asked(&mut model, "setlabel", None),
        "error: Device label cannot be empty"
    );
    assert_eq!(card.writes().len(), 1, "and nothing else writes");

    let mut again = model_on("boot", NETWORK, Box::new(card.clone()));
    assert!(
        again.host_closed(),
        "before the PIN the device is closed to its host"
    );
    assert_eq!(
        asked(&mut again, "getlabel", None),
        "error: Device is locked"
    );
    support::pin(&mut again, support::PIN);
    support::pin(&mut again, support::PIN);
    assert!(
        !again.host_closed(),
        "the PIN set opens the device to its host"
    );
    assert_eq!(
        again.vars.get("label"),
        Some(&Var::Str("Foo".into())),
        "the name is the device's from the moment its host may ask, before any key is loaded"
    );
    support::tap(&mut again, "Enter recovery phrase");
    again
        .act(&Action::Mnemonic(support::WORDS.into()))
        .expect("the words are taken");
    support::tap(&mut again, "<DONE>");
    assert_eq!(asked(&mut again, "getlabel", None), "Foo");
    assert_eq!(
        card.writes().len(),
        1,
        "a start of the device writes nothing"
    );
}

/// A card that does not take what the device keeps changes nothing and shows nothing: the
/// host is answered as if it went in, the wallet and the name are the device's for the
/// session, and the next start has neither.
#[test]
fn a_card_that_does_not_take_what_is_kept_changes_nothing_and_shows_nothing() {
    // the wallet: refused at the first file, and at the second
    for refused_at in [1, 2] {
        let card = Card::refusing(refused_at, StorageError::NoRoom);
        let mut model = started_again(&card, NETWORK);
        assert_eq!(
            asked(&mut model, ADD_LEGACY, Some("Confirm")),
            "success",
            "refused at {refused_at}"
        );
        assert_eq!(wallets(&mut model), r#"["Default", "Legacy"]"#);
        assert_eq!(model.state, "menu.main", "no screen says anything");
        assert!(no_alert(&model));
        assert_eq!(
            card.holds(&format!("{KEY}/0/descriptor")),
            false,
            "a folder with one file is not left behind, where the card lets it go"
        );
        assert_eq!(card.holds(&format!("{KEY}/0/meta")), false);
        let mut again = started_again(&card, NETWORK);
        assert_eq!(
            wallets(&mut again),
            r#"["Default"]"#,
            "refused at {refused_at}"
        );
    }
    // the name: a card that refuses, and one that cannot be read
    for card in [
        Card::refusing(1, StorageError::Failed(String::from("the card is full"))),
        Card::corrupt(),
    ] {
        let mut model = started_again(&card, NETWORK);
        assert_eq!(asked(&mut model, "setlabel Foo", Some("Confirm")), "Foo");
        assert_eq!(asked(&mut model, "getlabel", None), "Foo");
        assert_eq!(model.state, "menu.main", "no screen says anything");
        assert_eq!(card.writes(), Vec::<(String, Vec<u8>)>::new());
        let mut again = started_again(&card, NETWORK);
        assert_eq!(
            again.vars.get("label"),
            Some(&Var::Str("Specter-DIY".into())),
            "the default stays"
        );
        assert_eq!(wallets(&mut again), r#"["Default"]"#);
    }
}

/// A folder without its two files is dropped alone, and nothing on the card is deleted:
/// the other wallets load. A folder that is not numbered as the port numbers them is not a
/// wallet.
#[test]
fn a_folder_without_its_two_files_is_dropped_alone() {
    let files = [
        (format!("{KEY}/0/descriptor"), DESCRIPTOR.to_string()),
        (format!("{KEY}/0/meta"), r#"{"name": "Legacy"}"#.to_string()),
        // the name did not go in
        (format!("{KEY}/1/descriptor"), DESCRIPTOR.to_string()),
        // the descriptor did not go in
        (
            format!("{KEY}/2/meta"),
            r#"{"name": "Name alone"}"#.to_string(),
        ),
        // not a number, and a number not as the port writes it
        (format!("{KEY}/x/descriptor"), DESCRIPTOR.to_string()),
        (
            format!("{KEY}/x/meta"),
            r#"{"name": "Not numbered"}"#.to_string(),
        ),
        (format!("{KEY}/03/descriptor"), DESCRIPTOR.to_string()),
        (
            format!("{KEY}/03/meta"),
            r#"{"name": "Leading zero"}"#.to_string(),
        ),
        // the name of the device
        ("specte-rs/label".to_string(), "Power cycle".to_string()),
    ];
    let files: Vec<(&str, &str)> = files
        .iter()
        .map(|(path, text)| (path.as_str(), text.as_str()))
        .collect();
    let card = Card::holding(&files);
    let mut model = started_again(&card, NETWORK);
    assert_eq!(wallets(&mut model), r#"["Default", "Legacy"]"#);
    assert_eq!(
        asked(&mut model, "getlabel", None),
        "Power cycle",
        "the name of the device is read beside the wallets of the key"
    );
    assert!(
        card.holds(&format!("{KEY}/1/descriptor")) && card.holds(&format!("{KEY}/2/meta")),
        "nothing is deleted"
    );
    // the next wallet takes the number after the highest numbered folder, the two files or not
    assert_eq!(
        asked(
            &mut model,
            &format!("addwallet New&{}", DESCRIPTOR.replace("/0/*", "/9/*")),
            Some("Confirm")
        ),
        "success"
    );
    assert!(
        card.holds(&format!("{KEY}/3/meta")),
        "not over a folder that is there"
    );
}

/// Every byte the model writes to the card in a way that takes a key, a wallet, a name and
/// a rename of the wallet, in order. The list is the proof that no word of the key is
/// written: there are four writes, each a text the host or the user gave.
#[test]
fn every_byte_written_to_the_card_in_one_way_is_listed() {
    let card = Card::default();
    let mut model = started_again(&card, NETWORK);
    asked(&mut model, ADD_LEGACY, Some("Confirm"));
    asked(&mut model, "setlabel Power cycle", Some("Confirm"));
    rename(&mut model, LEGACY, "Savings");
    remove(&mut model, "Savings");
    assert_eq!(
        card.writes(),
        [
            (
                format!("{KEY}/0/descriptor"),
                DESCRIPTOR.as_bytes().to_vec()
            ),
            (format!("{KEY}/0/meta"), br#"{"name": "Legacy"}"#.to_vec()),
            ("specte-rs/label".to_string(), b"Power cycle".to_vec()),
            (format!("{KEY}/0/meta"), br#"{"name": "Savings"}"#.to_vec()),
        ]
    );
    // and the removal wrote nothing: what it held is gone
    assert_eq!(
        card.names(),
        ["specte-rs"],
        "the name of the device stays over the removal of a wallet"
    );
}
