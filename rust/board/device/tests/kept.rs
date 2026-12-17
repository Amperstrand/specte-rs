//! The twin of `rust/model/tests/kept.rs` on the virtual device (#338, step (a)): the wallet
//! the host brings and the name of the device are kept on a card that is FAT, and are back
//! after the device is started again on it, with the real wallet behind the seam as the
//! loopback holds it (`TimedCrypto`).
//!
//! The card is the image of the host behind `FileBlocks`, as the loopback takes it with
//! `--sd=<image>`. The volume is made by `mkfs.vfat`, as `rust/board/tools/sdcard.py make`
//! makes one, and what it holds is read back by the DOS tools through that script: never by
//! the code under test. A power cycle is a second `Session` on the same image; the first is
//! forgotten where it stands, unmounted by nobody, as a device is that loses its power.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::process::Command;

use bitcoin::absolute::LockTime;
use bitcoin::bip32::{ChildNumber, Fingerprint};
use bitcoin::hashes::{sha256d, Hash};
use bitcoin::psbt::{Input, Psbt};
use bitcoin::secp256k1::{Secp256k1, SecretKey};
use bitcoin::transaction::Version;
use bitcoin::{Amount, OutPoint, PublicKey, ScriptBuf, Sequence, Transaction, TxIn, TxOut, Txid};
use serde_json::{json, Value as J};
use specte_card::{Fat, FileBlocks};
use specte_crypto::{Entropy, Network, RealCrypto};
use specte_device::timed::{Method, Stats, TimedCrypto};
use specte_device::{Board, Flow, Session};
use specte_model::{AbsentCard, Clock, Model, Spec, Var};
use specte_wallet::network::p2wpkh;
use specte_wallet::path::HARDENED;
use specte_wallet::psbt;

/// The test mnemonic of the stories.
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const PIN: &str = "1234";
const DONE: &str = "\u{F00C} Done";
/// The wallet the journey of the power cycle registers, as its host sends it.
const DESCRIPTOR: &str = "wpkh([73c5da0a/44h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/*)";
const WALLET: &str = "power_cycle";
const NAME: &str = "Power cycle";
/// The account of the wallet above: BIP 44, regtest, account 0.
const ACCOUNT: [u32; 3] = [44 + HARDENED, 1 + HARDENED, HARDENED];

struct FixedClock;
impl Clock for FixedClock {
    fn now_ns(&mut self) -> u64 {
        1
    }
}

struct StubEntropy;
impl Entropy for StubEntropy {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        for (i, b) in bytes.iter_mut().enumerate() {
            *b = (i as u8).wrapping_add(1);
        }
        true
    }
}

struct TestBoard {
    stats: Option<&'static Stats>,
    card: bool,
}

impl Board for TestBoard {
    fn status(&mut self) -> J {
        json!({
            "sd": self.card,
            "crypto": Stats::status_field(self.stats),
        })
    }

    fn identity(&mut self) -> J {
        json!({
            "board": "loopback",
            "wallet": self.stats.is_some(),
            "crypto": if self.stats.is_some() { "specte-wallet" } else { "recorded" },
        })
    }
}

/// The device starting on a card: `None` is no card in the slot. The figures of the wallet
/// are what the test reads to know what the model asked of it.
fn device(card: Option<&str>) -> (Session, TestBoard) {
    let stats: &'static Stats = Box::leak(Box::default());
    let real = RealCrypto::with_entropy(Network::Regtest, Box::new(StubEntropy));
    let wallet: Box<dyn specte_model::Crypto> =
        Box::new(TimedCrypto::new(Box::new(real), Box::new(|| 0), stats));
    let storage: Box<dyn specte_model::Storage> = match card {
        Some(image) => Box::new(Fat::new(
            FileBlocks::open(image).expect("the image of the card"),
        )),
        None => Box::new(AbsentCard::new()),
    };
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".to_string()));
    let session = Session::new(Model::with_storage(
        Spec::load(),
        "boot",
        vars,
        Box::new(FixedClock),
        wallet,
        storage,
    ));
    let board = TestBoard {
        stats: Some(stats),
        card: card.is_some(),
    };
    (session, board)
}

/// One line of the console, and what the device answers.
fn say(session: &mut Session, board: &mut TestBoard, cmd: &J) -> Vec<J> {
    let mut out = Vec::new();
    let flow = session.command(cmd.to_string().as_bytes(), &mut out, board);
    assert_eq!(flow, Flow::Open, "{cmd}");
    out.iter()
        .map(|line| serde_json::from_str(line).expect("one JSON value per line"))
        .collect()
}

fn click(session: &mut Session, board: &mut TestBoard, text: &str) -> Vec<J> {
    say(session, board, &json!({ "cmd": "click", "text": text }))
}

/// A request of the host, confirmed where the request asks the user, and what was answered.
fn host(
    session: &mut Session,
    board: &mut TestBoard,
    request: &str,
    confirm: Option<&str>,
) -> String {
    let mut cmd = json!({ "cmd": "host", "request": request });
    if let Some(confirm) = confirm {
        cmd["confirm"] = json!(confirm);
    }
    let said = say(session, board, &cmd);
    let answered = said
        .iter()
        .find(|line| line["event"] == "host")
        .unwrap_or_else(|| panic!("the host is answered: {said:?}"));
    answered["result"]
        .as_str()
        .unwrap_or_else(|| panic!("the answer is text: {answered:?}"))
        .to_string()
}

/// A new PIN, the recovery phrase of the stories, `Done`: the main menu, the key loaded.
fn unlock(session: &mut Session, board: &mut TestBoard) {
    for _ in 0..2 {
        say(session, board, &json!({ "cmd": "pin", "value": PIN }));
    }
    click(session, board, "Enter recovery phrase");
    say(
        session,
        board,
        &json!({ "cmd": "mnemonic", "value": WORDS }),
    );
    click(session, board, DONE);
    assert_eq!(session.screen().template, "menu", "the main menu");
}

/// Where the images of a test go.
fn scratch(name: &str) -> PathBuf {
    let dir =
        std::env::temp_dir().join(format!("specte-device-kept-{}-{name}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("a directory for the image");
    dir
}

/// An empty raw FAT volume in `image`, as `rust/board/tools/sdcard.py make` makes one:
/// a file of the size, and `mkfs.vfat -I`.
fn volume(image: &Path, mib: u64) {
    let file = std::fs::File::create(image).expect("the image");
    file.set_len(mib * 1024 * 1024).expect("sized");
    drop(file);
    let done = Command::new("mkfs.vfat")
        .arg("-I")
        .arg("-n")
        .arg("SPECTE")
        .arg(image)
        .output()
        .expect("mkfs.vfat, as rust/board/tools/sdcard.py needs it");
    assert!(
        done.status.success(),
        "{}",
        String::from_utf8_lossy(&done.stderr)
    );
}

/// One call of `rust/board/tools/sdcard.py`: the DOS tools of the host, and never the code
/// under test.
fn dos(args: &[&str]) -> std::process::Output {
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..");
    let own = root.join(".venv/bin/python");
    let python = if own.is_file() {
        own
    } else {
        PathBuf::from("python3")
    };
    Command::new(python)
        .arg(root.join("rust/board/tools/sdcard.py"))
        .args(args)
        .output()
        .expect("python3, for rust/board/tools/sdcard.py")
}

fn dos_said(output: &std::process::Output) -> String {
    format!(
        "{}{}",
        String::from_utf8_lossy(&output.stdout),
        String::from_utf8_lossy(&output.stderr)
    )
}

/// What the DOS tools give for a file of the card, as text.
fn on_the_card(image: &Path, path: &str) -> String {
    let read = dos(&["cat", &image.to_string_lossy(), path]);
    assert!(read.status.success(), "{path}: {}", dos_said(&read));
    String::from_utf8(read.stdout).expect("text")
}

/// A key of a seed the device does not hold.
fn other(seed: u8) -> PublicKey {
    let secret = SecretKey::from_slice(&[seed; 32]).expect("a secret key");
    PublicKey::new(bitcoin::secp256k1::PublicKey::from_secret_key(
        &Secp256k1::new(),
        &secret,
    ))
}

/// The transaction of the test: it spends the first coin of the registered wallet and pays
/// an address nobody of the device knows. The PSBT is as a host sends it: the input funded
/// with a witness utxo and named with its derivation, nothing signed.
fn spending(wallet: &RealCrypto, sat: u64) -> (String, PublicKey) {
    let key = wallet.key().expect("the key of the test mnemonic");
    let path = [ACCOUNT[0], ACCOUNT[1], ACCOUNT[2], 0, 0];
    let public = key
        .derive(&path)
        .expect("derived")
        .public_key_with(&Secp256k1::new())
        .expect("the public key");
    let unsigned = Transaction {
        version: Version::non_standard(2),
        lock_time: LockTime::from_consensus(0),
        input: vec![TxIn {
            previous_output: OutPoint {
                txid: Txid::from_raw_hash(sha256d::Hash::hash(&[1; 32])),
                vout: 0,
            },
            script_sig: ScriptBuf::new(),
            sequence: Sequence::MAX,
            witness: bitcoin::Witness::default(),
        }],
        output: vec![TxOut {
            value: Amount::from_sat(sat - 1_000),
            script_pubkey: p2wpkh(&other(7)),
        }],
    };
    let mut psbt = Psbt::from_unsigned_tx(unsigned).expect("a PSBT");
    psbt.inputs[0] = Input {
        witness_utxo: Some(TxOut {
            value: Amount::from_sat(sat),
            script_pubkey: p2wpkh(&public),
        }),
        ..Input::default()
    };
    psbt.inputs[0].bip32_derivation.insert(
        public.inner,
        (
            Fingerprint::from(key.fingerprint()),
            path.iter().map(|index| ChildNumber::from(*index)).collect(),
        ),
    );
    (psbt::encode_base64(&psbt), public)
}

/// The host asks for the signature: the prompts of the review are confirmed on the way, and
/// the confirmation signs. What the device answered is returned.
fn signed(session: &mut Session, board: &mut TestBoard, request: &str) -> String {
    let mut answers = say(
        session,
        board,
        &json!({ "cmd": "host", "request": request }),
    );
    for _ in 0..3 {
        if session.screen().template != "prompt" {
            break;
        }
        answers.extend(click(session, board, "Confirm"));
    }
    assert_eq!(
        session.screen().template,
        "transaction",
        "at the confirmation: {answers:?}"
    );
    answers.extend(click(session, board, "Confirm"));
    let answered = answers
        .iter()
        .find(|line| line["event"] == "host")
        .expect("the host is answered");
    answered["result"]
        .as_str()
        .expect("the answer is text")
        .to_string()
}

/// The wallet the host brought and the name of the device are on the card under the folder
/// of the port, where the DOS tools read them; the device started again on the same card
/// lists the wallet, answers the name, and the wallet behind the seam has the wallet: it is
/// asked to add it once, and it signs for a coin of that wallet. Before the PIN the wallet
/// is asked nothing of the key. The words of the key are nowhere on the card.
#[test]
fn the_wallet_and_the_name_are_back_after_the_device_is_started_again_on_the_same_card() {
    let dir = scratch("kept");
    let image = dir.join("card.img");
    volume(&image, 8);

    let (mut first, mut board) = device(Some(&image.to_string_lossy()));
    unlock(&mut first, &mut board);
    assert_eq!(
        host(&mut first, &mut board, "getlabel", None),
        "Specter-DIY"
    );
    let added = host(
        &mut first,
        &mut board,
        &format!("addwallet {WALLET}&{DESCRIPTOR}"),
        Some("Confirm"),
    );
    assert_eq!(added, "success");
    assert_eq!(
        host(&mut first, &mut board, "listwallets", None),
        r#"["Default", "power_cycle"]"#
    );
    assert_eq!(
        host(
            &mut first,
            &mut board,
            &format!("setlabel {NAME}"),
            Some("Confirm")
        ),
        NAME
    );
    // the power is lost: the session is forgotten, unmounted by nobody
    std::mem::forget(first);

    // what the card holds, by the DOS tools of the host
    let mut wallet = RealCrypto::with_entropy(Network::Regtest, Box::new(StubEntropy));
    wallet
        .load_words(WORDS)
        .expect("the key of the test mnemonic");
    let fingerprint = wallet.key().expect("the key").fingerprint_text();
    let folder = format!("specte-rs/{fingerprint}/regtest/0");
    let listed = dos(&["list", &image.to_string_lossy()]);
    assert!(listed.status.success(), "{}", dos_said(&listed));
    let listed = String::from_utf8_lossy(&listed.stdout);
    assert!(
        listed.contains(r#""name": "specte-rs""#) && listed.contains(r#""directory": true"#),
        "{listed}"
    );
    assert_eq!(
        on_the_card(&image, &format!("{folder}/descriptor")),
        DESCRIPTOR
    );
    assert_eq!(
        on_the_card(&image, &format!("{folder}/meta")),
        format!("{{\"name\": \"{WALLET}\"}}")
    );
    assert_eq!(on_the_card(&image, "specte-rs/label"), NAME);
    let checked = dos(&["fsck", &image.to_string_lossy()]);
    assert!(checked.status.success(), "{}", dos_said(&checked));
    // the words of the key are nowhere on the card, in either encoding of a text
    let bytes = std::fs::read(&image).expect("the image");
    let wide: Vec<u8> = WORDS.encode_utf16().flat_map(u16::to_le_bytes).collect();
    assert!(
        !bytes.windows(WORDS.len()).any(|w| w == WORDS.as_bytes()),
        "the phrase in UTF-8"
    );
    assert!(
        !bytes.windows(wide.len()).any(|w| w == wide),
        "the phrase in UTF-16"
    );

    // the device is started again on the same card
    let (mut again, board) = device(Some(&image.to_string_lossy()));
    let mut board = board;
    let stats = board.stats.expect("the wallet keeps its figures");
    assert_eq!(
        host(&mut again, &mut board, "listwallets", None),
        "error: Device is locked",
        "before the PIN the host is answered nothing"
    );
    assert_eq!(
        stats.get(Method::Answer).calls,
        0,
        "and the wallet is asked nothing of the key before the PIN"
    );
    unlock(&mut again, &mut board);
    assert_eq!(
        host(&mut again, &mut board, "listwallets", None),
        r#"["Default", "power_cycle"]"#
    );
    assert_eq!(host(&mut again, &mut board, "getlabel", None), NAME);
    assert_eq!(
        stats.get(Method::AddWallet).calls,
        1,
        "the wallet behind the seam was given the wallet of the card"
    );
    assert_eq!(
        stats.get(Method::Answer).calls,
        1,
        "and asked for the fingerprint of the key once, for the folder"
    );
    // and it signs for a coin of that wallet
    let (request, public) = spending(&wallet, 100_000);
    let answer = signed(&mut again, &mut board, &format!("sign {request}"));
    let answered = psbt::decode_base64(&answer)
        .unwrap_or_else(|refused| panic!("the answer is a PSBT: {answer} / {refused}"));
    let signature = answered.inputs[0].partial_sigs[&public].clone();
    let mut der = signature.signature.serialize_der().to_vec();
    der.push(signature.sighash_type.to_u32() as u8);
    assert!(
        psbt::verify_signature(&answered, 0, &public, &der).expect("verifiable"),
        "the signature of the device over the transaction: {answer}"
    );
    assert_eq!(stats.get(Method::Sign).calls, 1);
    drop(again);
    let _ = std::fs::remove_dir_all(&dir);
}

/// A card that is FAT and holds nothing of the port: the device asks its wallet nothing of
/// the key beyond loading it (the fingerprint is for the folder, and there is none), and
/// writes nothing to start with.
#[test]
fn a_card_that_holds_nothing_of_the_port_costs_no_question_to_the_wallet() {
    let dir = scratch("empty");
    let image = dir.join("card.img");
    volume(&image, 8);
    let (mut session, board) = device(Some(&image.to_string_lossy()));
    let mut board = board;
    let stats = board.stats.expect("the wallet keeps its figures");
    unlock(&mut session, &mut board);
    assert_eq!(
        host(&mut session, &mut board, "listwallets", None),
        r#"["Default"]"#
    );
    assert_eq!(
        host(&mut session, &mut board, "getlabel", None),
        "Specter-DIY"
    );
    assert_eq!(
        stats.get(Method::Answer).calls,
        0,
        "the fingerprint of the key is not asked where the card holds no folder of the port"
    );
    drop(session);
    let listed = dos(&["list", &image.to_string_lossy()]);
    assert!(listed.status.success(), "{}", dos_said(&listed));
    assert!(
        !String::from_utf8_lossy(&listed.stdout).contains("specte-rs"),
        "nothing of the port is on the card: {}",
        dos_said(&listed)
    );
    let _ = std::fs::remove_dir_all(&dir);
}

/// With no card in the slot the device starts as a fresh one each time: a wallet the host
/// brings and a name are the device's for the session, and nothing shows.
#[test]
fn with_no_card_the_device_is_a_fresh_one_at_each_start() {
    let (mut first, mut board) = device(None);
    unlock(&mut first, &mut board);
    assert_eq!(
        host(
            &mut first,
            &mut board,
            &format!("addwallet {WALLET}&{DESCRIPTOR}"),
            Some("Confirm")
        ),
        "success"
    );
    assert_eq!(
        host(&mut first, &mut board, "listwallets", None),
        r#"["Default", "power_cycle"]"#
    );
    assert_eq!(
        host(
            &mut first,
            &mut board,
            &format!("setlabel {NAME}"),
            Some("Confirm")
        ),
        NAME
    );
    drop(first);

    let (mut again, mut board) = device(None);
    unlock(&mut again, &mut board);
    assert_eq!(
        host(&mut again, &mut board, "listwallets", None),
        r#"["Default"]"#
    );
    assert_eq!(
        host(&mut again, &mut board, "getlabel", None),
        "Specter-DIY"
    );
}
