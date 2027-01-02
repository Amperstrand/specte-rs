//! The keystore at rest on the loopback (`--flash=<image>`, #338 slices S5 and S6-a): the
//! tests C, D, E, K, L, N and R of the design at the level of the device, behind its console
//! (`docs/research/2026-12-13-keystore-at-rest.md`, section 3.2), and what a wipe erases.
//!
//! The device is the one the example builds (`examples/loopback/common.rs`), with the real
//! wallet. The flash is a file of 96 KiB that stands for sectors 2 to 4 of the board
//! (`specte_card::nor`). A loss of power is the session forgotten where it stands: nothing
//! more is asked of it, and the next device is built on the same image. `--flash-fail=N` is
//! the injector: the power is lost at the Nth erase or program of the run.
//!
//! What a cut left is never read by the device under test: a copy of the image is opened by
//! the seam alone (`FlashKeyStore::open`), another is read by the DOS tools of the host
//! (`rust/board/tools/sdcard.py`); then the device is built again on the image, and its
//! first screen and the PIN it takes are what the seam said it would find.
//!
//! What is claimed here, and where a claim stops:
//! - a wipe erases (slice S6-a): after the tenth wrong PIN, after the wipe of the user and
//!   after `!wipe`, nothing of the keystore is on the image. The tests judge it byte for
//!   byte, and as the DOS tools read the volume (`what_the_keystore_holds`, `still_on`). What
//!   the firmware of the board erases is not claimed: it keeps no keystore yet (slice S6-b),
//!   and the sectors read back on a bench are S6-c;
//! - a key saved to the flash (slice S7) is on the image sealed under `enc_secret`, never
//!   in clear: its words are searched for on the image and in what the device says;
//! - the words against phishing of a PIN screen are the legacy's word over the secret on the
//!   flash, on the panel; a device that keeps no keystore draws none.

#![allow(dead_code)]

mod freed {
    include!("../../../crypto/tests/support/freed.rs");
}
#[global_allocator]
static DUMP: freed::Dumping = freed::Dumping;

#[path = "../examples/loopback/common.rs"]
mod common;
#[path = "../examples/loopback/scanner.rs"]
mod scanner;

use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

use bitcoin::absolute::LockTime;
use bitcoin::bip32::{ChildNumber, Fingerprint};
use bitcoin::hashes::{sha256d, Hash};
use bitcoin::psbt::{Input, Psbt};
use bitcoin::secp256k1::{Secp256k1, SecretKey};
use bitcoin::transaction::Version;
use bitcoin::{
    Amount, OutPoint, PublicKey, ScriptBuf, Sequence, Transaction, TxIn, TxOut, Txid, Witness,
};
use embedded_graphics::geometry::Size;
use embedded_graphics::pixelcolor::Rgb888;
use embedded_graphics::prelude::RgbColor;
use serde_json::{json, Value as J};
use specte_card::{open_flash, Fat, FileBlocks, ImageSectors, SECTORS};
use specte_crypto::{Network, RealCrypto};
use specte_device::{Flow, Session};
use specte_model::seal;
use specte_model::{
    auth_word, Attempt, FlashKeyStore, KeyStore, Opened, RandomBytes, Storage, StorageError,
};
use specte_render::{draw, parse_color, Canvas};
use specte_wallet::network::p2wpkh;
use specte_wallet::path::HARDENED;
use specte_wallet::psbt;

use common::{build_device, open_keystore, say, DeviceArgs, Incoming, Panel};
use freed::Freed;

/// Sectors 2 to 4 of the STM32F469: the 96 KiB the keystore has.
const FLASH: usize = 96 * 1024;
/// The PIN the devices choose.
const PIN: &str = "1234";
/// The PIN a change leaves.
const NEW: &str = "4321";
const WRONG: &str = "0000";
/// The test mnemonic of the repository.
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
/// The fingerprint of the test mnemonic.
const FINGERPRINT: &str = "73c5da0a";
/// A name for a key that is no word of the mnemonic it keeps.
const KEY: &str = "Vault";
/// The account of the default wallet, and of the coin the tests spend: `m/84h/1h/0h` on
/// regtest.
const ACCOUNT: [u32; 3] = [84 + HARDENED, 1 + HARDENED, HARDENED];

struct Scratch(PathBuf);

impl Scratch {
    fn new(name: &str) -> Scratch {
        let dir = std::env::temp_dir().join(format!(
            "specte-loopback-keystore-{}-{name}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).expect("the directory of the scratch");
        Scratch(dir)
    }

    fn path(&self, name: &str) -> PathBuf {
        self.0.join(name)
    }
}

impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// An image of a new chip: `FF` only.
fn erased(path: &Path) {
    fs::write(path, vec![0xFF; FLASH]).expect("the erased image");
}

/// A copy of an image, under a name of its own: what is read is never what the device holds.
fn a_copy(image: &Path, scratch: &Scratch, name: &str) -> PathBuf {
    let to = scratch.path(name);
    fs::copy(image, &to).unwrap_or_else(|e| panic!("a copy of {}: {e}", image.display()));
    to
}

/// The device the loopback builds, behind the lines of its console. `said` is every line it
/// said, `answer` the lines of the last one it took.
struct Device {
    panel: Panel,
    session: Session,
    said: Vec<String>,
    answer: Vec<String>,
}

impl Device {
    /// The device started on an erased chip (the image is made where there is none).
    fn none() -> Device {
        Device::built(&["regtest".to_string()])
    }

    /// The device started on the flash image, the power lost from the `fail_from`-th erase or
    /// program on where it is said, and on a card where one is named.
    fn on(flash: &Path, fail_from: Option<u64>, card: Option<&Path>) -> Device {
        let mut args = vec![
            "regtest".to_string(),
            format!("--flash={}", flash.display()),
        ];
        if let Some(from) = fail_from {
            args.push(format!("--flash-fail={from}"));
        }
        if let Some(card) = card {
            args.push(format!("--sd={}", card.display()));
        }
        Device::built(&args)
    }

    fn start(flash: &Path, fail_from: Option<u64>) -> Device {
        Device::on(flash, fail_from, None)
    }

    fn built(args: &[String]) -> Device {
        let (panel, mut session) = build_device("loopback", &DeviceArgs::parse(args));
        // the first line of the console of the loopback: the screen the device comes up on
        let opening = session.opening();
        let mut device = Device {
            panel,
            session,
            said: vec![opening],
            answer: Vec::new(),
        };
        device.drawn();
        device
    }

    /// What the loop does with a screen the session holds: it is drawn, and let go.
    fn drawn(&mut self) {
        if self.session.take_screen().is_some() {
            self.panel.show(&self.session);
        }
    }

    fn line(&mut self, line: &str) -> Flow {
        let mut out = Vec::new();
        let flow = self
            .session
            .command(line.as_bytes(), &mut out, &mut self.panel);
        self.answer = out;
        self.said.extend(self.answer.iter().cloned());
        self.drawn();
        flow
    }

    /// A line the device is expected to take without the console ending.
    fn ask(&mut self, line: &str) {
        assert_eq!(self.line(line), Flow::Open, "{line}");
    }

    /// The PIN typed, whatever the device answers.
    fn enter(&mut self, pin: &str) {
        self.ask(&json!({ "cmd": "pin", "value": pin }).to_string());
    }

    /// The PIN typed, and taken.
    fn pin(&mut self, pin: &str) {
        self.enter(pin);
        self.taken("pin");
    }

    /// A button tapped by a part of its text, whatever the device answers.
    fn press(&mut self, part: &str) {
        let text = self
            .session
            .screen()
            .buttons
            .iter()
            .find(|button| button.text.contains(part))
            .map(|button| button.text.clone())
            .unwrap_or_else(|| part.to_string());
        self.ask(&json!({ "cmd": "click", "text": text }).to_string());
    }

    /// A button tapped, and taken.
    fn tap(&mut self, part: &str) {
        self.press(part);
        self.taken("click");
    }

    /// Whether the device took the last command: its acknowledgement says so.
    fn taken(&self, cmd: &str) -> bool {
        let taken = self
            .answer
            .iter()
            .filter_map(|line| serde_json::from_str::<J>(line).ok())
            .any(|event| event["event"] == "ack" && event["cmd"] == cmd && event["ok"] == true);
        assert!(
            taken,
            "{cmd} refused: {} on {}",
            self.answer.join(" | "),
            self.where_is()
        );
        taken
    }

    fn snapshot(&self) -> specte_model::Snapshot {
        self.session.model().snapshot()
    }

    fn state(&self) -> String {
        self.snapshot().state
    }

    fn title(&self) -> String {
        self.snapshot().title
    }

    fn message(&self) -> String {
        self.snapshot().message
    }

    fn where_is(&self) -> String {
        let shown = self.snapshot();
        format!(
            "{} ({:?}), {:?}, {:?}",
            shown.state,
            shown.title,
            shown.message,
            shown
                .buttons
                .iter()
                .map(|button| &button.text)
                .collect::<Vec<_>>()
        )
    }

    /// A request of the host, and what the device answered it.
    fn host(&mut self, request: &str) -> String {
        self.ask(&json!({ "cmd": "host", "request": request }).to_string());
        self.answer
            .iter()
            .filter_map(|line| serde_json::from_str::<J>(line).ok())
            .filter(|event| event["event"] == "host")
            .last()
            .map(|event| match event["result"].as_str() {
                Some(result) => result.to_string(),
                None => event["result"].to_string(),
            })
            .unwrap_or_else(|| panic!("no answer to {request}: {}", self.answer.join(" | ")))
    }

    fn event(&mut self, line: &str, event: &str) -> J {
        self.ask(line);
        self.answer
            .iter()
            .filter_map(|said| serde_json::from_str::<J>(said).ok())
            .find(|said| said["event"] == event)
            .unwrap_or_else(|| panic!("no {event} in {}", self.answer.join(" | ")))
    }

    fn status(&mut self) -> J {
        self.event("!status", "status")
    }

    fn identity(&mut self) -> J {
        self.event("!identity", "identity")
    }

    /// A text typed on the screen of an entry, and taken.
    fn typed(&mut self, text: &str) {
        self.ask(&json!({ "cmd": "type", "value": text }).to_string());
        self.taken("type");
    }

    /// A request of the host that asks the user: the prompts of the review are confirmed on
    /// the way, the confirmation signs, and what the device answered is returned.
    fn signed(&mut self, request: &str) -> String {
        self.ask(&json!({ "cmd": "host", "request": request }).to_string());
        let mut answers = self.answer.clone();
        for _ in 0..3 {
            if self.snapshot().template != "prompt" {
                break;
            }
            self.tap("Confirm");
            answers.extend(self.answer.iter().cloned());
        }
        assert_eq!(
            self.snapshot().template,
            "transaction",
            "{}",
            self.where_is()
        );
        self.tap("Confirm");
        answers.extend(self.answer.iter().cloned());
        answers
            .iter()
            .filter_map(|line| serde_json::from_str::<J>(line).ok())
            .filter(|event| event["event"] == "host")
            .last()
            .map(|event| match event["result"].as_str() {
                Some(result) => result.to_string(),
                None => event["result"].to_string(),
            })
            .unwrap_or_else(|| panic!("no answer to {request}: {}", answers.join(" | ")))
    }

    /// The erases and programs attempted on the image since the device started.
    fn flash_ops(&self) -> u64 {
        self.panel
            .flash_ops()
            .expect("the device counts the operations of its flash")
    }
}

fn at_the_first_screen(device: &Device, title: &str) {
    assert_eq!(
        device.title(),
        title,
        "the first screen: {}",
        device.where_is()
    );
}

/// The PIN of a new device: chosen, confirmed, and the menu without a key.
fn set_the_pin(device: &mut Device) {
    at_the_first_screen(device, "Choose your PIN code");
    device.pin(PIN);
    assert_eq!(device.title(), "Confirm your PIN code");
    device.pin(PIN);
    assert_eq!(device.state(), "menu.init", "{}", device.where_is());
}

/// The device opened by its PIN: past the pad, on a menu of its own. Where the start warned
/// of attempts spent, the right PIN lands on `menu.main` (the pop under a stack the warning
/// left empty), and where it did not, on `menu.init`: the model's, and not this slice's.
fn opened(device: &Device) -> bool {
    device.state().starts_with("menu.")
}

/// A start on a keystore with a PIN: where attempts were spent, the warning of the legacy
/// says how many are left; then the pad.
fn at_the_pad(device: &mut Device) {
    if device.title() == "Warning!" {
        let message = device.message();
        let (left, _) = message
            .split_once(" of 10 attempts")
            .expect("the warning says the count");
        let left: u8 = left
            .rsplit(' ')
            .next()
            .expect("the count")
            .parse()
            .expect("a number");
        assert_eq!(
            message,
            format!("You only have {left} of 10 attempts\nto enter correct PIN code!")
        );
        assert!(left < 10, "the warning at a full count: {message}");
        device.tap("OK");
    }
    at_the_first_screen(device, "Enter your PIN code");
}

/// A start on a keystore with a PIN, and the PIN that opens it.
fn unlock(device: &mut Device) {
    at_the_pad(device);
    device.pin(PIN);
    assert_eq!(
        device.state(),
        "menu.init",
        "the PIN opens the device: {}",
        device.where_is()
    );
}

/// A wrong PIN: the alert of the legacy, with what is left, and the pad again.
fn a_wrong_pin(device: &mut Device, left: u8) {
    device.pin(WRONG);
    assert_eq!(device.title(), "PIN error");
    assert_eq!(
        device.message(),
        format!("Invalid PIN!\n{left} of 10 attempts left...")
    );
    device.tap("OK");
    at_the_first_screen(device, "Enter your PIN code");
}

fn device_settings(device: &mut Device) {
    unlock(device);
    device.tap("Device settings");
    assert_eq!(device.state(), "settings.device", "{}", device.where_is());
}

/// Settings, a change of the PIN: `PIN` then `NEW`.
fn change_the_pin(device: &mut Device) {
    device_settings(device);
    change_the_pin_from_settings(device);
}

/// Settings, a change of the PIN, from the screen of the device: `PIN` then `NEW`.
fn change_the_pin_from_settings(device: &mut Device) {
    assert_eq!(device.state(), "settings.device", "{}", device.where_is());
    device.tap("Change PIN code");
    assert_eq!(device.title(), "First enter your old PIN code");
    device.pin(PIN);
    assert_eq!(device.title(), "Choose your PIN code");
    device.pin(NEW);
    assert_eq!(device.title(), "Confirm your PIN code");
    device.pin(NEW);
    assert_eq!(device.title(), "Success!");
    device.tap("OK");
}

/// Settings, "Wipe the device", Confirm.
fn wipe_by_the_user(device: &mut Device) {
    device_settings(device);
    device.tap("Wipe the device");
    assert_eq!(
        device.title(),
        "Wiping the device will erase everything in the internal storage!"
    );
    device.tap("Confirm");
    assert_eq!(
        device.title(),
        "Choose your PIN code",
        "{}",
        device.where_is()
    );
}

/// What became of a device built again on what a cut left, once a PIN was tried.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum Tried {
    /// Opened by the first PIN tried.
    First,
    /// Opened by another of the PINs tried.
    Another,
    /// The PIN was taken for the new one where `enc_secret` was still the old one's: the
    /// keystore wiped itself and fails closed (Q5 of the design).
    Wiped,
}

/// Which of the PINs opens the device, from the pad the device came up on: the first that
/// does; or the wipe of Q5.
fn the_pin_that_opens(device: &mut Device, candidates: &[&str], said: &str) -> Tried {
    at_the_pad(device);
    for (at, pin) in candidates.iter().enumerate() {
        device.pin(pin);
        if opened(device) {
            return if at == 0 {
                Tried::First
            } else {
                Tried::Another
            };
        }
        match device.state().as_str() {
            "alert.pin_error" => {
                device.tap("OK");
                at_the_pad(device);
            }
            "alert.critical_wipe" => {
                assert_eq!(
                    device.message(),
                    "Critical error, the device will be wiped.\n\nNo more PIN attempts!\nWipe!"
                );
                device.tap("OK");
                at_the_first_screen(device, "Choose your PIN code");
                return Tried::Wiped;
            }
            _ => panic!("{said}: {pin}: {}", device.where_is()),
        }
    }
    panic!("{said}: none of {candidates:?} opens the device")
}

/// A flash image as a device leaves it that started on an erased chip, chose its PIN and lost
/// its power.
fn with_a_pin(scratch: &Scratch) -> PathBuf {
    let flash = scratch.path("flash.img");
    erased(&flash);
    let mut device = Device::start(&flash, None);
    set_the_pin(&mut device);
    flash
}

/// A flash image as a device leaves it that started on an erased chip and lost its power
/// before choosing a PIN: the volume is made, the folder of the keystore holds no PIN.
fn without_a_pin(scratch: &Scratch) -> PathBuf {
    let flash = scratch.path("formatted.img");
    erased(&flash);
    let device = Device::start(&flash, None);
    at_the_first_screen(&device, "Choose your PIN code");
    assert_eq!(kept(&flash, scratch), Kept::Fresh);
    flash
}

/// The random bytes of a test: the byte at `n` is `n`.
struct Counted(u64);

impl RandomBytes for Counted {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        for byte in bytes.iter_mut() {
            *byte = self.0 as u8;
            self.0 += 1;
        }
        true
    }
}

/// What the seam alone finds on an image.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum Kept {
    /// `FF` only: a new chip, or the state after the erase of the board.
    Erased,
    /// No PIN: the device without one.
    Fresh,
    /// A PIN is set, and `left` attempts are left.
    Locked { left: u8 },
    /// What does not hold together: wiped, as the legacy fails closed.
    Corrupt,
}

/// A copy of the image opened by the keystore alone, as a start would read it.
fn kept(image: &Path, scratch: &Scratch) -> Kept {
    let copy = a_copy(image, scratch, "kept.img");
    let raw = fs::read(&copy).expect("the copy");
    let erased = raw.iter().all(|&byte| byte == 0xFF);
    let mut keystore = FlashKeyStore::new(
        open_flash(ImageSectors::open(&copy).expect("the copy of the image opens"))
            .expect("the volume"),
        Counted(0),
    );
    match keystore
        .open()
        .expect("the keystore answers of what it finds")
    {
        Opened::Fresh if erased => Kept::Erased,
        Opened::Fresh => Kept::Fresh,
        Opened::Locked { left, .. } => Kept::Locked { left },
        Opened::Corrupt => Kept::Corrupt,
    }
}

/// The files of the folder of the keystore on the image, as they are: read on a copy by the
/// storage alone, where no keystore was opened (an open makes a fresh folder, or wipes).
fn files(image: &Path, scratch: &Scratch) -> Result<Vec<(String, Vec<u8>)>, StorageError> {
    let copy = a_copy(image, scratch, "files.img");
    let keystore = FlashKeyStore::new(
        open_flash(ImageSectors::open(&copy).expect("the copy of the image opens"))
            .expect("the volume"),
        Counted(0),
    );
    let mut storage = keystore.into_storage();
    let mut read = Vec::new();
    for entry in storage.list_dir("keystore")? {
        if entry.directory {
            continue;
        }
        let bytes = storage.read(&format!("keystore/{}", entry.name))?;
        read.push((format!("keystore/{}", entry.name), bytes));
    }
    read.sort();
    Ok(read)
}

fn names(files: &[(String, Vec<u8>)]) -> Vec<&str> {
    files.iter().map(|(name, _)| name.as_str()).collect()
}

/// Whether the bytes are in the image, as they are.
fn holds(image: &[u8], wanted: &[u8]) -> bool {
    image.windows(wanted.len()).any(|at| at == wanted)
}

/// The image, as bytes.
fn the(image: &Path) -> Vec<u8> {
    fs::read(image).unwrap_or_else(|e| panic!("{}: {e}", image.display()))
}

/// The erased byte in every place of the image.
fn all_erased(image: &[u8]) -> bool {
    image.iter().all(|&byte| byte == 0xFF)
}

/// What a wipe must take off the medium, each under its name: the secret in clear,
/// `enc_secret` as it is sealed and as it is opened, the key it is sealed with, and every
/// file of the keystore as it was sealed. Read on a copy of an image that holds a PIN.
fn what_the_keystore_holds(image: &Path, scratch: &Scratch, pin: &str) -> Vec<(String, Vec<u8>)> {
    let (secret, enc_secret, pin_secret) = secrets_of(image, scratch, pin);
    let mut held = vec![
        (String::from("the secret in clear"), secret.to_vec()),
        (String::from("`enc_secret` opened"), enc_secret),
        (
            String::from("the key `enc_secret` is sealed with"),
            pin_secret.to_vec(),
        ),
    ];
    held.extend(files(image, scratch).expect("the folder of the keystore"));
    held
}

/// The first of it that is on the image, in a run of its first sixteen bytes; `None` where
/// none is.
fn still_on<'a>(image: &[u8], held: &'a [(String, Vec<u8>)]) -> Option<&'a str> {
    held.iter()
        .find(|(_, bytes)| {
            let run = &bytes[..bytes.len().min(16)];
            holds(image, run)
        })
        .map(|(name, _)| name.as_str())
}

/// Where the files of the volume begin, as its boot sector says: after the reserved sectors,
/// the copies of its table and the entries of its root.
fn files_at(raw: &[u8]) -> usize {
    let word = |at: usize| u16::from_le_bytes([raw[at], raw[at + 1]]) as usize;
    let sector = word(11);
    let reserved = word(14);
    let fats = usize::from(raw[16]);
    let table_sectors = word(22);
    let root_entries = word(17);
    (reserved + fats * table_sectors) * sector + root_entries * 32
}

/// The entry of a cluster in the first table of the volume (FAT12).
fn table_entry(raw: &[u8], cluster: usize) -> u16 {
    let sector = u16::from_le_bytes([raw[11], raw[12]]) as usize;
    let reserved = u16::from_le_bytes([raw[14], raw[15]]) as usize;
    let table = &raw[reserved * sector..];
    let at = cluster * 3 / 2;
    if cluster.is_multiple_of(2) {
        u16::from(table[at]) | (u16::from(table[at + 1] & 0x0f) << 8)
    } else {
        (u16::from(table[at]) >> 4) | (u16::from(table[at + 1]) << 4)
    }
}

/// Whether the image begins with a volume: the signature at the end of a boot sector.
fn is_a_volume(raw: &[u8]) -> bool {
    &raw[510..512] == b"\x55\xaa"
}

/// An empty volume, and nothing in its clusters: every byte after the tables of the volume
/// is the erased byte.
fn an_empty_volume(raw: &[u8], said: &str) {
    assert_eq!(
        &raw[510..512],
        b"\x55\xaa",
        "{said}: no volume on the image"
    );
    let from = files_at(raw);
    let left = raw[from..].iter().filter(|&&byte| byte != 0xFF).count();
    assert_eq!(
        left,
        0,
        "{said}: bytes after the tables of the volume that are not the erased byte, of {}",
        raw.len() - from
    );
}

/// Every cluster of the volume that holds no file (a `0` in its table) is the erased byte.
/// Read where nothing was rewritten since the volume was made: a file rewritten leaves its
/// old bytes in the cluster it let go.
fn free_clusters_erased(raw: &[u8], said: &str) {
    let files_at = files_at(raw);
    let sector = u16::from_le_bytes([raw[11], raw[12]]) as usize;
    let clusters = (raw.len() - files_at) / sector;
    for cluster in 2..2 + clusters {
        if table_entry(raw, cluster) == 0 {
            let from = files_at + (cluster - 2) * sector;
            assert!(
                all_erased(&raw[from..from + sector]),
                "{said}: cluster {cluster} holds no file and is not the erased byte"
            );
        }
    }
}

/// `secret` in clear, `enc_secret` opened, and the key `enc_secret` is sealed with: the three
/// the keystore keeps, read on a copy of an image by the same arithmetic as the legacy
/// (`rust/model/src/keystore.rs`).
fn secrets_of(image: &Path, scratch: &Scratch, pin: &str) -> ([u8; 32], Vec<u8>, [u8; 32]) {
    let files = files(image, scratch).expect("the folder of the keystore");
    let secret: [u8; 32] = files
        .iter()
        .find(|(name, _)| name == "keystore/secret")
        .map(|(_, bytes)| bytes.as_slice())
        .filter(|bytes| bytes.len() == 32)
        .and_then(|bytes| bytes.try_into().ok())
        .expect("`keystore/secret`, 32 bytes");
    let sealed = files
        .iter()
        .find(|(name, _)| name == "keystore/enc_secret")
        .map(|(_, bytes)| bytes.clone())
        .expect("`keystore/enc_secret`");
    let pin_secret = seal::tagged_hash("pin", &[secret.as_slice(), pin.as_bytes()].concat());
    let (_, opened) =
        seal::aead_decrypt(&sealed, &pin_secret).expect("`enc_secret` opens under the PIN");
    (secret, opened.to_vec(), pin_secret)
}

/// The test mnemonic recovered: `Done` on the screen of the recovery phrase, and the main
/// menu.
fn recover_the_test_mnemonic(device: &mut Device) {
    device.tap("Enter recovery phrase");
    device.ask(&json!({ "cmd": "mnemonic", "value": WORDS }).to_string());
    device.tap("Done");
    assert_eq!(device.state(), "menu.main", "{}", device.where_is());
}

/// The key of the device saved to the flash under `KEY`, from the screens: Settings, the
/// storage, `Save key`, `Internal flash`, the name, `Done`; the alert of the save, and the
/// menu of the storage.
fn save_the_key(device: &mut Device) {
    device.tap("Settings");
    device.tap("Flash & SD card storage");
    device.tap("Save key");
    device.tap("Internal flash");
    device.typed(KEY);
    device.tap("Done");
    assert_eq!(device.title(), "Success!", "{}", device.where_is());
    device.tap("OK");
    assert_eq!(device.state(), "storage.flash", "{}", device.where_is());
}

/// A flash image as a device leaves it that started on an erased chip, chose its PIN,
/// recovered the test mnemonic and saved the key under `KEY`.
fn with_a_key(scratch: &Scratch) -> PathBuf {
    let flash = scratch.path("key.img");
    erased(&flash);
    let mut device = Device::start(&flash, None);
    set_the_pin(&mut device);
    recover_the_test_mnemonic(&mut device);
    save_the_key(&mut device);
    flash
}

/// What the seam alone makes of a key on an image, on a copy: the words where the keystore
/// lists the name and the file opens under the PIN; nothing where it lists no such name. A
/// file it lists that does not open is refused, not let through as absent.
fn loaded_by_the_seam(image: &Path, scratch: &Scratch, pin: &str, name: &str) -> Option<String> {
    let copy = a_copy(image, scratch, "seam.img");
    let mut keystore = FlashKeyStore::new(
        open_flash(ImageSectors::open(&copy).expect("the copy of the image opens"))
            .expect("the volume"),
        Counted(0),
    );
    assert!(
        matches!(
            keystore.open().expect("the seam opens it"),
            Opened::Locked { .. }
        ),
        "a keystore with a PIN"
    );
    assert!(
        matches!(keystore.verify(pin), Ok(Attempt::Verified)),
        "the PIN opens it"
    );
    let listed = keystore.files().expect("the seam lists the keys");
    match keystore.load_words(name) {
        Ok(words) => Some(words.to_string()),
        Err(_) if !listed.iter().any(|kept| kept == name) => None,
        Err(refused) => panic!("{name} is listed and does not open: {refused}"),
    }
}

/// A key of a seed the device does not hold.
fn other(seed: u8) -> PublicKey {
    let secret = SecretKey::from_slice(&[seed; 32]).expect("a secret key");
    PublicKey::new(bitcoin::secp256k1::PublicKey::from_secret_key(
        &Secp256k1::new(),
        &secret,
    ))
}

/// The transaction of the test: it spends the first coin of the account of the key and pays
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
            witness: Witness::default(),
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

/// That the signature the device gave is one over the transaction, for the coin's key.
fn the_signature_verifies(answer: &str, public: &PublicKey) {
    let answered = psbt::decode_base64(answer)
        .unwrap_or_else(|refused| panic!("the answer is a PSBT: {answer} / {refused}"));
    let signature = answered.inputs[0].partial_sigs[public].clone();
    let mut der = signature.signature.serialize_der().to_vec();
    der.push(signature.sighash_type.to_u32() as u8);
    assert!(
        psbt::verify_signature(&answered, 0, public, &der).expect("verifiable"),
        "the signature of the device over the transaction: {answer}"
    );
}

/// The injector: `whole` once on a copy of `base`, to know how many erases and programs the
/// action takes; then `step` on a copy for each of them, the power lost at that one, and the
/// session forgotten where it stands. Said for each cut: the image it left, and what the seam
/// finds on it.
fn every_cut(
    base: &Path,
    scratch: &Scratch,
    name: &str,
    whole: impl FnOnce(&mut Device),
    step: impl Fn(&mut Device),
) -> (u64, Vec<(u64, PathBuf, Kept)>) {
    let probe = a_copy(base, scratch, &format!("{name}-whole.img"));
    let mut device = Device::start(&probe, None);
    whole(&mut device);
    let total = device.flash_ops();
    assert!(
        total > 0,
        "{name}: nothing was written to the flash, and the injector has nothing to cut"
    );
    drop(device);
    let mut cuts = Vec::new();
    for cut in 1..=total {
        let image = a_copy(base, scratch, &format!("{name}-cut-{cut}.img"));
        let mut device = Device::start(&image, Some(cut));
        step(&mut device);
        drop(device);
        let found = kept(&image, scratch);
        cuts.push((cut, image, found));
    }
    (total, cuts)
}

/// A device built again on what each cut left: its first screen and the PIN it takes are
/// what the seam said it would find. Said: what became of the starts on a keystore with a PIN.
fn started_again(
    cuts: &[(u64, PathBuf, Kept)],
    pins: &[&str],
    said: &str,
) -> BTreeMap<Tried, usize> {
    let mut tried = BTreeMap::new();
    for (cut, image, found) in cuts {
        let mut device = Device::start(image, None);
        match found {
            Kept::Locked { .. } => {
                *tried
                    .entry(the_pin_that_opens(
                        &mut device,
                        pins,
                        &format!("{said}, stop {cut}"),
                    ))
                    .or_insert(0) += 1;
            }
            Kept::Erased | Kept::Fresh | Kept::Corrupt => {
                at_the_first_screen(&device, "Choose your PIN code");
            }
        }
    }
    tried
}

/// How many cuts gave each class.
fn classes(cuts: &[(u64, PathBuf, Kept)]) -> BTreeMap<Kept, usize> {
    let mut seen = BTreeMap::new();
    for (_, _, found) in cuts {
        *seen.entry(*found).or_insert(0) += 1;
    }
    seen
}

/// L: on the image a cut left, a missing `pin` beside an `enc_secret` or a key file is
/// `Corrupt`, never `Fresh`: the port's one rule over the legacy.
fn no_pin_beside_a_key(image: &Path, scratch: &Scratch, said: &str) {
    let Ok(files) = files(image, scratch) else {
        return;
    };
    let names = names(&files);
    let key = names
        .iter()
        .any(|name| name.ends_with("/enc_secret") || name.contains("reckless"));
    if key && !names.contains(&"keystore/pin") {
        assert_eq!(
            kept(image, scratch),
            Kept::Corrupt,
            "{said}: a missing `pin` beside a key file: {names:?}"
        );
    }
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

fn fsck_is_clean(image: &Path) {
    let checked = dos(&["fsck", &image.to_string_lossy()]);
    assert!(
        checked.status.success(),
        "{}: {}",
        image.display(),
        dos_said(&checked)
    );
}

/// The root of an image, as the DOS tools list it: the name of each entry, and whether it is
/// a folder.
fn root(image: &Path) -> Vec<(String, bool)> {
    let listed = dos(&["list", &image.to_string_lossy()]);
    assert!(
        listed.status.success(),
        "{}: {}",
        image.display(),
        dos_said(&listed)
    );
    String::from_utf8_lossy(&listed.stdout)
        .lines()
        .map(|line| serde_json::from_str::<J>(line).expect("one entry per line"))
        .map(|entry| {
            (
                entry["name"].as_str().expect("the name").to_string(),
                entry["directory"] == true,
            )
        })
        .collect()
}

/// A text as the forms a line could carry a secret in: itself, its hex, its base64.
fn forms(bytes: &[u8]) -> Vec<String> {
    let hex: String = bytes.iter().map(|byte| format!("{byte:02x}")).collect();
    const TABLE: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut base64 = String::new();
    for three in bytes.chunks(3) {
        let held = [
            three[0],
            *three.get(1).unwrap_or(&0),
            *three.get(2).unwrap_or(&0),
        ];
        base64.push(TABLE[(held[0] >> 2) as usize] as char);
        base64.push(TABLE[(((held[0] & 0x03) << 4) | (held[1] >> 4)) as usize] as char);
        base64.push(if three.len() > 1 {
            TABLE[(((held[1] & 0x0f) << 2) | (held[2] >> 6)) as usize] as char
        } else {
            '='
        });
        base64.push(if three.len() > 2 {
            TABLE[(held[2] & 0x3f) as usize] as char
        } else {
            '='
        });
    }
    let mut said = vec![hex.to_lowercase(), hex.to_uppercase(), base64.clone()];
    said.push(base64.trim_end_matches('=').to_string());
    said.push(base64.replace('+', "-").replace('/', "_"));
    said
}

/// Whether a line of the console holds a secret in any of its forms.
fn line_holds(line: &str, secret: &[u8], forms: &[String]) -> Option<String> {
    if line.as_bytes().windows(secret.len()).any(|at| at == secret) {
        return Some("itself".to_string());
    }
    forms
        .iter()
        .find(|form| line.contains(form.as_str()))
        .cloned()
}

/// R, and the flags: an image of `FF` is a new device; `!identity` says what keeps the PIN;
/// without the image the device is what it was.
#[test]
fn an_erased_flash_is_a_fresh_device_and_the_flags_say_what_keeps_the_pin() {
    let scratch = Scratch::new("fresh");
    let flash = scratch.path("flash.img");
    erased(&flash);
    assert_eq!(
        kept(&flash, &scratch),
        Kept::Erased,
        "before any device started on it"
    );

    let args = DeviceArgs::parse(&[
        "regtest".to_string(),
        format!("--flash={}", flash.display()),
        "--flash-fail=3".to_string(),
    ]);
    assert_eq!(args.flash.as_deref(), Some(flash.to_str().unwrap()));
    assert_eq!(args.flash_fail_from, Some(3));

    let mut device = Device::start(&flash, None);
    at_the_first_screen(&device, "Choose your PIN code");
    assert_eq!(device.identity()["keystore"], "flash");

    // the filesystem is made, as the DOS tools read it; the folder holds the device secret
    // and no PIN, no `enc_secret` and no key
    fsck_is_clean(&flash);
    assert_eq!(root(&flash), [("keystore".to_string(), true)]);
    assert_eq!(
        names(&files(&flash, &scratch).expect("the folder")),
        ["keystore/pin", "keystore/secret"]
    );
    assert_eq!(kept(&flash, &scratch), Kept::Fresh);

    // without the image: no keystore, and the device is what it was
    let mut none = Device::none();
    at_the_first_screen(&none, "Choose your PIN code");
    assert_eq!(none.identity()["keystore"], "absent");
}

/// The screen the device holds, as the firmware's `show` draws it: the view model of the
/// session through the renderer of the board, on a panel of the board's size.
fn screen_of(session: &Session) -> Vec<Rgb888> {
    let mut pixels = vec![Rgb888::BLACK; 480 * 800];
    draw(
        &mut Canvas::new(&mut pixels, Size::new(480, 800)).expect("the panel's size"),
        session.screen(),
    );
    pixels
}

/// How many pixels of the cell (`x`, `y`, `w`, `h`) of the screen are not of the ground.
fn ink_in(pixels: &[Rgb888], cell: (i32, i32, i32, i32), ground: Rgb888) -> usize {
    let (x, y, w, h) = cell;
    (y..y + h)
        .flat_map(|row| (x..x + w).map(move |column| (column, row)))
        .filter(|(column, row)| pixels[*row as usize * 480 + *column as usize] != ground)
        .count()
}

/// The words against phishing of a PIN screen (`pin`, role `words`; the legacy draws them from
/// the secret of its keystore, `get_auth_word`, src/keystore/ram.py:165-175): a device that
/// keeps a keystore draws the word of the empty entry in the row, made from the secret on its
/// flash, and one word more per digit typed; a device that keeps no keystore draws nothing there.
#[test]
fn the_pin_screen_shows_the_words_against_phishing_of_the_flash() {
    // the box the spec gives the row: as the view model says it, and as the pixels are counted
    const ROW: (i64, i64, i64, i64) = (20, 171, 440, 24);
    const CELL: (i32, i32, i32, i32) = (20, 171, 440, 24);
    let words_row = |device: &Device| -> Vec<String> {
        device
            .session
            .screen()
            .labels
            .iter()
            .filter(|l| (l.x, l.y, l.w, l.h) == ROW)
            .map(|l| l.text.clone())
            .collect()
    };

    // no keystore: no secret, no word, and the row of the words stays of the ground colour
    let bare = Device::none();
    at_the_first_screen(&bare, "Choose your PIN code");
    assert_eq!(words_row(&bare), Vec::<String>::new());
    let ground = parse_color(&bare.session.screen().background);
    assert_eq!(
        ink_in(&screen_of(&bare.session), CELL, ground),
        0,
        "no secret, no word"
    );

    // a keystore on a chip: the word on the panel is the one the secret on the flash gives
    let scratch = Scratch::new("pin-words");
    let flash = scratch.path("words.img");
    erased(&flash);
    let mut device = Device::start(&flash, None);
    at_the_first_screen(&device, "Choose your PIN code");
    let secret: [u8; 32] = files(&flash, &scratch)
        .expect("the folder of the keystore")
        .iter()
        .find(|(name, _)| name == "keystore/secret")
        .map(|(_, bytes)| bytes.as_slice().try_into().expect("32 bytes"))
        .expect("the secret is on the flash");
    let first = auth_word(&secret, "");
    assert_eq!(words_row(&device), [first]);
    assert!(
        ink_in(&screen_of(&device.session), CELL, ground) > 20,
        "the word is on the panel"
    );

    // a digit typed: one word more, the word of that digit, and both on the panel
    device.ask(&json!({ "cmd": "digits", "value": "1" }).to_string());
    assert_eq!(
        words_row(&device),
        [format!("{first} {}", auth_word(&secret, "1"))]
    );
    assert!(
        ink_in(&screen_of(&device.session), CELL, ground) > 40,
        "two words are on the panel"
    );
}

/// S5: the loopback twice on one image. The PIN is set in the first, and it is the one asked
/// for in the second.
#[test]
fn the_pin_set_before_is_the_one_asked_for_at_the_next_start() {
    let scratch = Scratch::new("twice");
    let flash = scratch.path("flash.img");
    erased(&flash);
    {
        let mut first = Device::start(&flash, None);
        set_the_pin(&mut first);
    }
    let mut second = Device::start(&flash, None);
    at_the_first_screen(&second, "Enter your PIN code");
    assert_eq!(second.host("fingerprint"), "error: Device is locked");
    assert_eq!(second.host("listwallets"), "error: Device is locked");
    a_wrong_pin(&mut second, 9);
    second.pin(PIN);
    assert_eq!(second.state(), "menu.init");
    assert_ne!(
        second.host("listwallets"),
        "error: Device is locked",
        "the host is answered once the PIN is in"
    );
    drop(second);
    let third = Device::start(&flash, None);
    at_the_first_screen(&third, "Enter your PIN code");

    // without an image the device keeps no PIN: as it was
    {
        let mut none = Device::none();
        set_the_pin(&mut none);
    }
    let none = Device::none();
    at_the_first_screen(&none, "Choose your PIN code");
}

/// C: a wrong PIN spends one attempt, and releases nothing.
#[test]
fn a_wrong_pin_spends_one_attempt_and_releases_nothing() {
    let scratch = Scratch::new("wrong");
    let flash = with_a_pin(&scratch);
    let before = files(&flash, &scratch).expect("the folder of the keystore");

    let mut device = Device::start(&flash, None);
    at_the_first_screen(&device, "Enter your PIN code");
    let refused = "error: Device is locked";
    for request in ["fingerprint", "xpub m/84h/1h/0h", "sign x", "listwallets"] {
        assert_eq!(device.host(request), refused, "{request}");
    }
    assert_eq!(
        device.title(),
        "Enter your PIN code",
        "no screen of a request opened"
    );
    let said_before = device.said.len();

    a_wrong_pin(&mut device, 9);

    let answer = device.said[said_before..].concat();
    assert!(!answer.contains(PIN), "the PIN in an event: {answer}");
    assert!(
        !answer.contains(WRONG),
        "the wrong PIN in an event: {answer}"
    );
    drop(device);

    // no file changed but `pin`
    let after = files(&flash, &scratch).expect("the folder of the keystore");
    assert_eq!(names(&after), names(&before));
    for (name, bytes) in &after {
        let was = &before
            .iter()
            .find(|(was, _)| was == name)
            .expect("the file was there")
            .1;
        if name == "keystore/pin" {
            assert_ne!(bytes, was, "`pin` holds the count");
        } else {
            assert_eq!(bytes, was, "{name} changed");
        }
    }
    // the count is on the image, and a new model on the same image sees it
    assert_eq!(kept(&flash, &scratch), Kept::Locked { left: 9 });
    let mut again = Device::start(&flash, None);
    at_the_pad(&mut again);
    a_wrong_pin(&mut again, 8);
    // only the right PIN puts it back
    again.pin(PIN);
    assert!(
        opened(&again),
        "the PIN opens the device: {}",
        again.where_is()
    );
    drop(again);
    assert_eq!(kept(&flash, &scratch), Kept::Locked { left: 10 });
}

/// D: the count is on the image before the PIN is looked at. The injector stops after the
/// write of `pin`, and the count is one less at the next start; stopped anywhere in the
/// write, it leaves the keystore whole: as before, or gone as the legacy is in the window of
/// an erase, never a count half written.
#[test]
fn the_count_is_spent_before_the_pin_is_checked() {
    let scratch = Scratch::new("count");
    let flash = with_a_pin(&scratch);
    let (total, cuts) = every_cut(
        &flash,
        &scratch,
        "count",
        |device| a_wrong_pin(device, 9),
        |device| device.enter(WRONG),
    );
    for (cut, image, found) in &cuts {
        assert!(
            matches!(
                found,
                Kept::Locked { left: 10 } | Kept::Erased | Kept::Corrupt
            ),
            "cut {cut} of {total}: {found:?}: the write of the count was cut in half"
        );
        let mut device = Device::start(image, None);
        match found {
            Kept::Locked { .. } => a_wrong_pin(&mut device, 9),
            _ => at_the_first_screen(&device, "Choose your PIN code"),
        }
    }
    eprintln!(
        "a wrong PIN, the power lost at each of its {total} erases and programs: {:?}",
        classes(&cuts)
    );

    // the injector stops after the write of `pin`: nothing more is written, and the next
    // start finds one attempt less
    let image = a_copy(&flash, &scratch, "after-pin.img");
    let mut device = Device::start(&image, Some(total + 1));
    a_wrong_pin(&mut device, 9);
    assert_eq!(
        device.flash_ops(),
        total,
        "something was written after the injector stopped"
    );
    drop(device);
    assert_eq!(kept(&image, &scratch), Kept::Locked { left: 9 });
    let mut next = Device::start(&image, None);
    at_the_pad(&mut next);
    a_wrong_pin(&mut next, 8);
}

/// E: the tenth wrong PIN takes the keystore off, and the device starts as new. The wipe
/// erases the medium under it (S6-a): at the alert the image is an empty volume with the
/// erased byte in every cluster, and nothing of the keystore that was there is on it, there
/// nor after a new PIN is chosen in the same run.
#[test]
fn the_tenth_wrong_pin_takes_the_keystore_off() {
    let scratch = Scratch::new("tenth");
    let flash = with_a_pin(&scratch);
    let held = what_the_keystore_holds(&flash, &scratch, PIN);

    let mut device = Device::start(&flash, None);
    at_the_first_screen(&device, "Enter your PIN code");
    for left in (1..=9).rev() {
        a_wrong_pin(&mut device, left);
    }
    device.pin(WRONG);
    assert_eq!(device.title(), "Error!");
    assert_eq!(
        device.message(),
        "Critical error, the device will be wiped.\n\nNo more PIN attempts!\nWipe!"
    );
    assert_eq!(
        device.host("fingerprint"),
        "error: Device is locked",
        "the host is refused"
    );
    // the files are gone, read where the keystore is wiped and nothing made yet
    assert!(
        matches!(files(&flash, &scratch), Ok(gone) if gone.is_empty())
            || files(&flash, &scratch) == Err(StorageError::NotFound),
        "the files are gone"
    );
    // and so is every byte that held them: the sectors erased, an empty volume made in
    // their place in the same call, as the DOS tools read it too
    let raw = the(&flash);
    assert!(
        still_on(&raw, &held).is_none(),
        "after the tenth wrong PIN the image holds {}",
        still_on(&raw, &held).unwrap_or_default()
    );
    an_empty_volume(&raw, "after the tenth wrong PIN");
    fsck_is_clean(&flash);
    assert!(
        root(&flash).is_empty(),
        "the root of the volume: {:?}",
        root(&flash)
    );
    device.tap("OK");
    at_the_first_screen(&device, "Choose your PIN code");
    assert_eq!(
        device.host("listwallets"),
        "error: Device is locked",
        "the host is refused after it too"
    );
    // the device is new: no PIN, no `enc_secret`, no key, and nothing of the keystore that
    // was there; every cluster that holds no file is still the erased byte
    assert_eq!(kept(&flash, &scratch), Kept::Fresh);
    let after = files(&flash, &scratch).expect("the folder of the keystore");
    assert_eq!(names(&after), ["keystore/pin", "keystore/secret"]);
    let raw = the(&flash);
    assert!(
        !holds(&raw, PIN.as_bytes()),
        "the PIN in clear on the flash"
    );
    assert!(
        still_on(&raw, &held).is_none(),
        "once the device is new the image holds {}",
        still_on(&raw, &held).unwrap_or_default()
    );
    free_clusters_erased(&raw, "once the device is new");

    // a new PIN is chosen in the same run, and it opens the device; at the next start it is
    // the one asked for
    device.pin(NEW);
    device.pin(NEW);
    assert_eq!(device.state(), "menu.init", "{}", device.where_is());
    assert_ne!(
        device.host("listwallets"),
        "error: Device is locked",
        "the host is answered under the PIN chosen in the same run"
    );
    drop(device);
    let raw = the(&flash);
    assert!(
        still_on(&raw, &held).is_none(),
        "after the PIN chosen the image holds {}",
        still_on(&raw, &held).unwrap_or_default()
    );
    let mut next = Device::start(&flash, None);
    assert_eq!(
        the_pin_that_opens(&mut next, &[PIN, NEW], "after the wipe"),
        Tried::Another,
        "the old PIN must not open it"
    );
}

/// K: the wipe of the user takes the keystore off and leaves the card; `!wipe` starts the
/// device over. Both erase the flash under it (S6-a): the wipe of the user leaves an empty
/// volume that holds nothing of the keystore, read by the seam alone too, where nothing is
/// written after it; `!wipe` leaves the image as a chip never written.
#[test]
fn the_wipe_of_the_user_takes_the_keystore_off_and_leaves_the_card() {
    let scratch = Scratch::new("wipe");
    let flash = with_a_pin(&scratch);
    let held = what_the_keystore_holds(&flash, &scratch, PIN);
    let card = scratch.path("card.img");
    volume(&card);
    // the folder of step (a) on the card
    Fat::new(
        FileBlocks::open(card.to_str().expect("the path of the card"))
            .expect("the image of the card"),
    )
    .write("specte-rs/label", b"Power cycle")
    .expect("the folder of step (a)");
    let before = fs::read(&card).expect("the card");

    // what the wipe of the keystore leaves, read on a copy where nothing is written after
    // it: the sectors erased and an empty volume in their place, and no file taken off one
    // by one before them (S6-a2 of #338)
    let by_the_seam = a_copy(&flash, &scratch, "by_the_seam.img");
    let mut keystore = FlashKeyStore::new(
        open_flash(ImageSectors::open(&by_the_seam).expect("the copy of the image opens"))
            .expect("the volume"),
        Counted(0),
    );
    assert!(
        matches!(
            keystore.open().expect("the seam opens it"),
            Opened::Locked { left: 10, .. }
        ),
        "a keystore with its PIN"
    );
    assert_eq!(keystore.wipe(), Ok(()));
    let ops = keystore.into_storage().into_device().into_inner().ops();
    assert_eq!(
        ops, 5,
        "the three sectors erased, and the empty volume made in the first: five erases and programs"
    );
    let raw = the(&by_the_seam);
    assert!(
        still_on(&raw, &held).is_none(),
        "after the wipe by the seam alone the image holds {}",
        still_on(&raw, &held).unwrap_or_default()
    );
    an_empty_volume(&raw, "after the wipe by the seam alone");
    fsck_is_clean(&by_the_seam);
    assert!(root(&by_the_seam).is_empty());

    let mut device = Device::on(&flash, None, Some(&card));
    // the wipe asked for and cancelled: nothing happens
    device_settings(&mut device);
    device.tap("Wipe the device");
    device.tap("Cancel");
    assert_eq!(
        device.state(),
        "menu.init",
        "the prompt closed on the menu it came from"
    );
    assert_eq!(kept(&flash, &scratch), Kept::Locked { left: 10 });
    device.tap("Device settings");
    device.tap("Wipe the device");
    assert_eq!(
        device.title(),
        "Wiping the device will erase everything in the internal storage!"
    );
    device.tap("Confirm");
    at_the_first_screen(&device, "Choose your PIN code");
    assert_eq!(kept(&flash, &scratch), Kept::Fresh);
    drop(device);
    // nothing of the keystore that was there is on the image, and nothing in a cluster that
    // holds no file of the new one
    let raw = the(&flash);
    assert!(
        still_on(&raw, &held).is_none(),
        "after the wipe of the user the image holds {}",
        still_on(&raw, &held).unwrap_or_default()
    );
    free_clusters_erased(&raw, "after the wipe of the user");
    assert_eq!(root(&flash), [(String::from("keystore"), true)]);
    fsck_is_clean(&flash);

    // the card is untouched: byte for byte, and as the DOS tools read it
    assert_eq!(
        fs::read(&card).expect("the card"),
        before,
        "the card changed"
    );
    let label = dos(&["cat", &card.to_string_lossy(), "specte-rs/label"]);
    assert!(label.status.success(), "{}", dos_said(&label));
    assert_eq!(label.stdout, b"Power cycle");
    fsck_is_clean(&card);

    // `!wipe`: the device starts over, on the same images, and the flash is left as a chip
    // never written (S6-a): the card is the same, the next start is that of a new chip
    let mut device = Device::on(&flash, None, Some(&card));
    assert_eq!(device.line("!wipe"), Flow::Reset);
    assert!(
        device
            .answer
            .iter()
            .any(|line| line.contains(r#""wiping":true"#)),
        "{}",
        device.answer.join(" | ")
    );
    drop(device);
    let raw = the(&flash);
    let left = raw.iter().filter(|&&byte| byte != 0xFF).count();
    assert_eq!(
        left, 0,
        "`!wipe` leaves bytes of the flash that are not the erased byte"
    );
    assert_eq!(kept(&flash, &scratch), Kept::Erased);
    let next = Device::on(&flash, None, Some(&card));
    at_the_first_screen(&next, "Choose your PIN code");
    assert_eq!(fs::read(&card).expect("the card"), before);
}

/// S6-a: `!wipe` reaches the keystore. From the pad of a device that keeps a key under its
/// PIN, and from the menu of one it has opened, the line is answered as it always was, and
/// what it leaves is the erased byte in all of the 96 KiB: the three erases of the sectors,
/// and nothing written after them. The start after is that of a chip never written: a device
/// without a PIN, which takes a new one in that run, and at the start after that the PIN of
/// before does not open it.
#[test]
fn wipe_on_the_console_erases_the_flash_and_the_start_after_is_a_new_chip() {
    let scratch = Scratch::new("console-wipe");
    let with_key = with_a_key(&scratch);
    let with_pin = with_a_pin(&scratch);
    let held = what_the_keystore_holds(&with_key, &scratch, PIN);

    for (said, image, opened) in [
        ("a device that keeps a key, at its pad", &with_key, false),
        ("a device with its PIN, on its menu", &with_pin, true),
    ] {
        let mut device = Device::start(image, None);
        if opened {
            unlock(&mut device);
        } else {
            at_the_first_screen(&device, "Enter your PIN code");
        }
        let before = device.flash_ops();
        assert_eq!(device.line("!wipe"), Flow::Reset, "{said}");
        let ack: J = serde_json::from_str(&device.answer[0]).expect("the acknowledgement");
        assert_eq!(
            ack,
            json!({
                "event": "ack",
                "cmd": "!wipe",
                "ok": true,
                "error": null,
                "seq": ack["seq"].clone(),
                "wiping": true,
            }),
            "{said}: {}",
            device.answer.join(" | ")
        );
        assert_eq!(device.answer.len(), 1, "{said}");
        assert_eq!(
            device.flash_ops() - before,
            3,
            "{said}: the three sectors erased, and nothing written after them"
        );
        drop(device);
        let raw = the(image);
        let left = raw.iter().filter(|&&byte| byte != 0xFF).count();
        assert_eq!(left, 0, "{said}: `!wipe` leaves the flash erased");
        assert_eq!(kept(image, &scratch), Kept::Erased, "{said}");

        // the start after: a new chip, a device without a PIN, and a new one taken in that run
        let mut next = Device::start(image, None);
        at_the_first_screen(&next, "Choose your PIN code");
        next.pin(NEW);
        next.pin(NEW);
        assert_eq!(next.state(), "menu.init", "{said}: {}", next.where_is());
        assert_ne!(
            next.host("listwallets"),
            "error: Device is locked",
            "{said}: the host is answered under the PIN chosen in the same run"
        );
        drop(next);
        let raw = the(image);
        assert!(
            still_on(&raw, &held).is_none(),
            "{said}: the image holds {}",
            still_on(&raw, &held).unwrap_or_default()
        );
        fsck_is_clean(image);

        // and at the start after that, the PIN of before does not open it
        let mut again = Device::start(image, None);
        assert_eq!(
            the_pin_that_opens(&mut again, &[PIN, NEW], said),
            Tried::Another,
            "{said}: the PIN before `!wipe` must not open it"
        );
    }
}

/// S6-a: the power lost at each of the three erases of `!wipe`. The line is answered as
/// always (the device starts over) and says that the erase failed. What the
/// cut left is the device as it was, where the erase had not begun: its PIN is asked for
/// again; or a flash the start after makes anew: no PIN, and a new one taken in that run.
/// Never a device without its PIN beside the bytes of the keystore that was there.
#[test]
fn a_power_cut_inside_the_erase_of_wipe_on_the_console_leaves_the_device_closed_or_new() {
    let scratch = Scratch::new("console-wipe-cut");
    let with_key = with_a_key(&scratch);
    let held = what_the_keystore_holds(&with_key, &scratch, PIN);

    for cut in 1..=3 {
        let image = a_copy(&with_key, &scratch, &format!("cut-{cut}.img"));
        let mut device = Device::start(&image, Some(cut));
        at_the_first_screen(&device, "Enter your PIN code");
        assert_eq!(device.line("!wipe"), Flow::Reset, "stop {cut}");
        let ack: J = serde_json::from_str(&device.answer[0]).expect("the acknowledgement");
        assert_eq!(ack["wiping"], true, "stop {cut}");
        assert_eq!(
            ack["ok"], false,
            "stop {cut}: the erase failed, and the acknowledgement says so"
        );
        assert!(
            ack["error"]
                .as_str()
                .unwrap_or_default()
                .contains("PowerLoss"),
            "stop {cut}: the acknowledgement says why: {}",
            device.answer.join(" | ")
        );
        drop(device);

        let left = still_on(&the(&image), &held);
        let mut next = Device::start(&image, None);
        match left {
            // the erase had not begun: the device is as it was, and asks for its PIN
            Some(what) => {
                assert_eq!(
                    cut, 1,
                    "stop {cut}: the image holds {what} after an erase began"
                );
                at_the_pad(&mut next);
                next.pin(PIN);
                assert_eq!(next.state(), "menu.init", "stop {cut}: {}", next.where_is());
            }
            // a flash the start after makes anew: no PIN, and a new one taken in the same run
            None => {
                at_the_first_screen(&next, "Choose your PIN code");
                next.pin(NEW);
                next.pin(NEW);
                assert_eq!(next.state(), "menu.init", "stop {cut}: {}", next.where_is());
            }
        }
    }
}

/// S6-a: an image that is not a volume comes up as a device without a PIN, and takes a new
/// one in the same run; the start erases the medium under it, so that what its clusters still
/// held is gone. Two shapes, both with every byte of the keystore that was there still in the
/// clusters when the device is started: the tables of the volume under a fill of bytes
/// without order, and a volume whose boot sector is damaged. The third shape is the image of
/// the device as it was before its PIN was chosen, put back: a device without a PIN already.
/// Not here, and why: an image put back from after the PIN was chosen is the device with its
/// PIN, which asks for it (Q4 of the design; `a_replayed_keystore`, in the tests of the
/// model).
#[test]
fn an_image_that_is_not_a_volume_comes_up_as_a_device_without_a_pin() {
    let scratch = Scratch::new("not-a-volume");
    let with_key = with_a_key(&scratch);
    let held = what_the_keystore_holds(&with_key, &scratch, PIN);

    // the tables of the volume (boot sector, the copies of its table, the root) under a fill
    // of bytes without order; the clusters as they were
    let filled = a_copy(&with_key, &scratch, "filled.img");
    let fill = {
        let mut raw = the(&filled);
        let tables = files_at(&raw);
        let mut x: u64 = 0x2026_1214_0638;
        for byte in &mut raw[..tables] {
            x ^= x >> 12;
            x ^= x << 25;
            x ^= x >> 27;
            *byte = (x.wrapping_mul(0x2545_F491_4F6C_DD1D) >> 56) as u8;
        }
        let fill = raw[..tables].to_vec();
        fs::write(&filled, &raw).expect("the image filled");
        fill
    };
    // a volume whose boot sector is damaged: the signature and its first byte
    let damaged = a_copy(&with_key, &scratch, "damaged.img");
    {
        let mut raw = the(&damaged);
        raw[0] = 0x00;
        raw[510] = 0x12;
        fs::write(&damaged, &raw).expect("the damaged image");
    }
    // the image of the device as it was before its PIN was chosen
    let earlier = a_copy(&without_a_pin(&scratch), &scratch, "earlier.img");

    // what the three hold before the device is started on them
    for (said, image) in [
        ("the image filled", &filled),
        ("the damaged volume", &damaged),
    ] {
        let raw = the(image);
        assert!(
            still_on(&raw, &held).is_some(),
            "{said}: the clusters of the keystore are on it before the start"
        );
        assert_eq!(
            kept(image, &scratch),
            Kept::Corrupt,
            "{said}: the seam alone"
        );
    }
    assert!(
        still_on(&the(&earlier), &held).is_none(),
        "the image of before holds nothing of the keystore of after"
    );

    for (said, image) in [
        ("the image filled", &filled),
        ("the damaged volume", &damaged),
        ("the image of before", &earlier),
    ] {
        let mut device = Device::start(image, None);
        at_the_first_screen(&device, "Choose your PIN code");
        // a new PIN in the same run
        device.pin(NEW);
        device.pin(NEW);
        assert_eq!(
            device.state(),
            "menu.init",
            "{said}: a PIN is set in the same run: {}",
            device.where_is()
        );
        assert_ne!(
            device.host("listwallets"),
            "error: Device is locked",
            "{said}: the host is answered under the PIN chosen in the same run"
        );
        drop(device);

        // nothing of the keystore that was there is on the image, the volume is whole, and
        // at the next start the PIN chosen is the one asked for
        let raw = the(image);
        assert!(
            still_on(&raw, &held).is_none(),
            "{said}: the image holds {}",
            still_on(&raw, &held).unwrap_or_default()
        );
        for run in fill.chunks(16) {
            assert!(
                !holds(&raw, run),
                "{said}: a run of the fill is still on the image"
            );
        }
        fsck_is_clean(image);
        assert_eq!(root(image), [(String::from("keystore"), true)], "{said}");
        let mut next = Device::start(image, None);
        assert_eq!(
            the_pin_that_opens(&mut next, &[PIN, NEW], said),
            Tried::Another,
            "{said}: the PIN of the keystore that was on the image must not open it"
        );
    }
}

/// L: the injector stops after each erase and program of a write. The keystore is whole as
/// before, or whole as new, or fails closed; and the PIN that works is the old one or the
/// new one. In the wipe (S6-a, made right by the review of #560: the erase is asked first
/// and no file is taken off one by one), the bytes of the keystore that was there are on
/// the flash a stop left only where the wipe had not begun, its folder on the volume and
/// its PIN asked for: the window of before, a volume without the folder and with the bytes,
/// is no more.
#[test]
fn a_power_cut_in_the_middle_of_a_write_leaves_the_keystore_whole() {
    let scratch = Scratch::new("cuts");

    // the first PIN
    let formatted = without_a_pin(&scratch);
    let (total, cuts) = every_cut(
        &formatted,
        &scratch,
        "first",
        |device| set_the_pin(device),
        |device| {
            device.enter(PIN);
            device.enter(PIN);
        },
    );
    let tried = started_again(&cuts, &[PIN], "the first PIN");
    let seen = classes(&cuts);
    eprintln!(
        "the first PIN, the power lost at each of its {total} erases and programs: {seen:?}; the starts with a PIN: {tried:?}"
    );
    assert!(
        seen.contains_key(&Kept::Fresh),
        "a stop before the PIN is written leaves the device without one: {seen:?}"
    );
    assert!(
        seen.contains_key(&Kept::Locked { left: 10 }),
        "a stop after it leaves the PIN set: {seen:?}"
    );
    for (cut, image, _) in &cuts {
        no_pin_beside_a_key(image, &scratch, &format!("the first PIN, stop {cut}"));
    }

    // a change of PIN
    let with_pin = with_a_pin(&scratch);
    let (total, cuts) = every_cut(
        &with_pin,
        &scratch,
        "change",
        |device| change_the_pin(device),
        |device| {
            device.enter(PIN);
            device.press("Device settings");
            device.press("Change PIN code");
            device.enter(PIN);
            device.enter(NEW);
            device.enter(NEW);
        },
    );
    let tried = started_again(&cuts, &[PIN, NEW], "a change of PIN");
    let seen = classes(&cuts);
    eprintln!(
        "a change of PIN, the power lost at each of its {total} erases and programs: {seen:?}; the starts with a PIN: {tried:?}"
    );
    assert!(
        tried.get(&Tried::First).copied().unwrap_or(0)
            + tried.get(&Tried::Another).copied().unwrap_or(0)
            > 0,
        "no stop in a change leaves a PIN that opens: the old one or the new one, {seen:?}, {tried:?}"
    );
    for (cut, image, _) in &cuts {
        no_pin_beside_a_key(image, &scratch, &format!("a change of PIN, stop {cut}"));
    }

    // the wipe: the unlock, then the three sectors erased and an empty volume made in the
    // first, and the keystore made anew (S6-a2 of #338: the erase is asked first, and no
    // file is taken off one by one)
    let (total, cuts) = every_cut(
        &with_pin,
        &scratch,
        "wipe",
        |device| wipe_by_the_user(device),
        |device| {
            device.enter(PIN);
            device.press("Device settings");
            device.press("Wipe the device");
            device.press("Confirm");
        },
    );
    let seen = classes(&cuts);
    eprintln!("the wipe, the power lost at each of its {total} erases and programs: {seen:?}");
    assert_eq!(
        total, 13,
        "the unlock (4), the three sectors erased, the empty volume made (2), and the keystore made anew (4)"
    );
    assert_eq!(seen.get(&Kept::Erased), Some(&8), "{seen:?}");
    assert_eq!(seen.get(&Kept::Fresh), Some(&2), "{seen:?}");
    assert_eq!(seen.get(&Kept::Locked { left: 10 }), Some(&2), "{seen:?}");
    assert_eq!(seen.get(&Kept::Locked { left: 9 }), Some(&1), "{seen:?}");
    assert!(
        !seen.contains_key(&Kept::Corrupt),
        "{seen:?}: a keystore small enough to lie in the first sector leaves no bytes beside a volume gone"
    );

    // what a stop leaves of the keystore that was there, read before the device is started
    // again on it: the bytes of it are on the image only where the wipe had not begun, with
    // the folder on the volume and the PIN asked for. Never a volume that holds the bytes
    // and does not know the folder: that was the window of the wipe, one stop wide.
    let held = what_the_keystore_holds(&with_pin, &scratch, PIN);
    assert!(
        still_on(&the(&with_pin), &held).is_some(),
        "the control of the search: the image the wipe begins on holds a run of what is looked for"
    );
    let (mut found_on, mut windows) = (0, 0);
    for (cut, image, found) in &cuts {
        let Some(what) = still_on(&the(image), &held) else {
            continue;
        };
        found_on += 1;
        if matches!(found, Kept::Locked { .. }) {
            continue;
        }
        windows += 1;
        eprintln!("the wipe, stop {cut}: the image holds {what}, and the seam finds {found:?}");
    }
    assert!(
        found_on > 0,
        "the control of the search: the bytes of the keystore are found on the image of a stop; none found at all would let the count below pass for free"
    );
    assert_eq!(
        windows, 0,
        "the wipe has no window: the bytes of the keystore that was there are never left on an image that asks for no PIN"
    );

    let tried = started_again(&cuts, &[PIN], "the wipe");
    eprintln!("the wipe, the starts with a PIN: {tried:?}");
    assert_eq!(
        tried.get(&Tried::First),
        Some(&3),
        "{tried:?}: the stops before the wipe began"
    );
    assert!(
        seen.contains_key(&Kept::Fresh),
        "a stop after the wipe leaves no PIN: {seen:?}"
    );
    for (cut, image, _) in &cuts {
        no_pin_beside_a_key(image, &scratch, &format!("the wipe, stop {cut}"));
    }

    // and once the device has started again on what a stop left, the bytes of the keystore
    // that was there are off the flash, or that keystore is whole on it and asked for its
    // PIN: the stops before the wipe began.
    for (cut, image, _) in &cuts {
        if let Some(what) = still_on(&the(image), &held) {
            assert!(
                matches!(kept(image, &scratch), Kept::Locked { .. }),
                "the wipe, stop {cut}: after the start the image holds {what} and no keystore with a PIN"
            );
        }
    }
}

/// The keys a keystore keeps to lie in the three sectors: with the folder, the three files
/// of a keystore and the key of `with_a_key`, more than the 21 clusters of the first sector
/// and the 32 of the second.
const WIDE_KEYS: usize = 64;

/// A flash image as a device leaves it that started on an erased chip, chose its PIN,
/// recovered the test mnemonic, saved the key under `KEY`, and kept `WIDE_KEYS` keys more,
/// written by the seam alone as `save_words` writes them from the screens. The folder of
/// the keystore lies in the three sectors, so that the erase of the first leaves the bytes
/// of the others on the flash.
fn with_keys_in_the_three_sectors(scratch: &Scratch) -> PathBuf {
    let flash = with_a_key(scratch);
    let mut keystore = FlashKeyStore::new(
        open_flash(ImageSectors::open(&flash).expect("the image opens")).expect("the volume"),
        Counted(0x40),
    );
    assert!(
        matches!(
            keystore.open().expect("the keystore opens"),
            Opened::Locked { .. }
        ),
        "a keystore behind its PIN"
    );
    assert!(
        matches!(keystore.verify(PIN), Ok(Attempt::Verified)),
        "the PIN opens it"
    );
    for at in 0..WIDE_KEYS {
        keystore
            .save_words(&format!("k{at:02}"), WORDS)
            .expect("saved");
    }
    let mut kept = vec![String::from(KEY)];
    kept.extend((0..WIDE_KEYS).map(|at| format!("k{at:02}")));
    kept.sort();
    assert_eq!(keystore.files().expect("the keys"), kept, "the keys kept");
    flash
}

/// S6-a2 of #338 (the review of #560, N2): the wipe erases first and takes no file off one
/// by one, and the power is lost at each of its nine erases and programs, on a keystore whose
/// files lie in the three sectors: the erase of the first leaves the bytes of the others on
/// the flash. Read before the device is started again on what a stop of the wipe left, the
/// bytes of the keystore that was there are on the image only where the wipe had not touched
/// the flash (the folder is on the volume, and its PIN is asked for) or where the sector
/// that holds the boot sector is erased, and no volume is left to hold them (the seam wipes
/// what it finds there, as the legacy does): never on a volume. And once the device is
/// started again: either the old PIN opens it, or nothing of the keystore that was there is
/// on the flash.
///
/// The unlock before the wipe writes on the flash too, on so large a keystore. A stop in one
/// of its writes is a stop in a write and not in the wipe, and is held to the last property
/// alone.
#[test]
fn a_power_cut_inside_the_wipe_leaves_the_keystore_whole_or_the_flash_without_a_volume() {
    let scratch = Scratch::new("wipe-wide");
    let wide = with_keys_in_the_three_sectors(&scratch);

    // what the unlock alone costs on a keystore of so many files: a stop in one of its
    // writes is not a stop in the wipe
    let mut device = Device::start(&wide, None);
    unlock(&mut device);
    assert_eq!(device.state(), "menu.init", "{}", device.where_is());
    let unlock_ops = device.flash_ops();
    drop(device);
    eprintln!("the unlock of a keystore in the three sectors: {unlock_ops} erases and programs");
    let held = what_the_keystore_holds(&wide, &scratch, PIN);

    let (total, cuts) = every_cut(&wide, &scratch, "wide-wipe", wipe_by_the_user, |device| {
        device.enter(PIN);
        device.press("Device settings");
        device.press("Wipe the device");
        device.press("Confirm");
    });
    let seen = classes(&cuts);
    eprintln!(
        "the wipe of a keystore in the three sectors, the power lost at each of its {total} erases and programs ({} of the unlock, {} of the wipe): {seen:?}",
        unlock_ops,
        total - unlock_ops
    );
    assert_eq!(
        total - unlock_ops,
        9,
        "the three sectors erased, the empty volume made (2), and the keystore made anew (4)"
    );

    // the nine stops of the wipe, in order: its first erase is lost, and the flash is as it
    // was; its second and its third, and the bytes of the sectors not yet erased are on a
    // flash without a volume; then, of the six erases and programs that make the volume and
    // the keystore anew, each erase that is lost leaves the flash as the one before it left
    // it, and each program that is lost leaves its sector erased: blank, blank, the empty
    // volume, blank, the empty volume with the secret of the new keystore alone, blank
    let wipe: Vec<Kept> = cuts
        .iter()
        .filter(|(cut, _, _)| *cut > unlock_ops)
        .map(|(_, _, found)| *found)
        .collect();
    assert_eq!(
        wipe,
        [
            Kept::Locked { left: 10 },
            Kept::Corrupt,
            Kept::Corrupt,
            Kept::Erased,
            Kept::Erased,
            Kept::Fresh,
            Kept::Erased,
            Kept::Fresh,
            Kept::Erased,
        ],
        "the nine stops of the wipe, in order"
    );

    // what each of the nine leaves, read before the device is started again on it
    let folder = files(&wide, &scratch).expect("the folder of the keystore");
    let whole = names(&folder);
    for (cut, image, found) in cuts.iter().filter(|(cut, _, _)| *cut > unlock_ops) {
        let at = cut - unlock_ops;
        let said = format!("the wipe of a keystore in the three sectors, stop {at} of the wipe");
        let raw = the(image);
        let on = still_on(&raw, &held);
        let off = || on.unwrap_or_default();
        match at {
            // whole: its bytes on the flash, its folder on the volume, and its PIN asked for
            1 => {
                assert!(on.is_some() && is_a_volume(&raw), "{said}: {on:?}");
                assert_eq!(
                    names(&files(image, &scratch).expect("the folder of the keystore")),
                    whole,
                    "{said}"
                );
            }
            // the sector that holds the boot sector erased: no volume, and the bytes of the
            // sectors the erases had not reached still on the flash
            2 | 3 => {
                assert_eq!(*found, Kept::Corrupt, "{said}");
                assert!(
                    on.is_some()
                        && all_erased(&raw[..SECTORS[0].size])
                        && !all_erased(&raw)
                        && !is_a_volume(&raw),
                    "{said}"
                );
            }
            // blank
            4 | 5 | 7 | 9 => {
                assert_eq!(*found, Kept::Erased, "{said}");
                assert!(
                    on.is_none() && all_erased(&raw) && !is_a_volume(&raw),
                    "{said}: {}",
                    off()
                );
            }
            // the empty volume made
            6 => {
                assert_eq!(*found, Kept::Fresh, "{said}");
                assert!(on.is_none() && is_a_volume(&raw), "{said}: {}", off());
                fsck_is_clean(image);
                let listed = root(image);
                assert!(listed.is_empty(), "{said}: {listed:?}");
                assert_eq!(
                    files(image, &scratch),
                    Err(StorageError::NotFound),
                    "{said}"
                );
            }
            // the empty volume, and the secret of the new keystore alone on it
            8 => {
                assert_eq!(*found, Kept::Fresh, "{said}");
                assert!(on.is_none() && is_a_volume(&raw), "{said}: {}", off());
                fsck_is_clean(image);
                assert_eq!(root(image), [(String::from("keystore"), true)], "{said}");
                assert_eq!(
                    names(&files(image, &scratch).expect("the folder of the new keystore")),
                    ["keystore/secret"],
                    "{said}"
                );
            }
            _ => unreachable!("nine stops"),
        }
    }

    // the starts after: every stop that left the keystore whole, those of the unlock included,
    // asks for the PIN of before
    let tried = started_again(&cuts, &[PIN], "the wipe of a keystore in the three sectors");
    eprintln!("the wipe of a keystore in the three sectors, the starts with a PIN: {tried:?}");
    let intact = cuts
        .iter()
        .filter(|(_, _, found)| matches!(found, Kept::Locked { .. }))
        .count();
    assert_eq!(
        tried.get(&Tried::First),
        Some(&intact),
        "{tried:?}: the stops that left the keystore whole"
    );

    // and on every other, those of the unlock included: nothing of the keystore that was
    // there is on the flash. On the stops of the wipe, moreover the volume is whole, and
    // the PIN of before does not open the device
    for (cut, image, found) in &cuts {
        if matches!(found, Kept::Locked { .. }) {
            continue;
        }
        let said = format!("the wipe of a keystore in the three sectors, stop {cut} of the run");
        let raw = the(image);
        assert!(
            still_on(&raw, &held).is_none(),
            "{said}: after the start the image holds {}",
            still_on(&raw, &held).unwrap_or_default()
        );
        if *cut <= unlock_ops {
            continue;
        }
        fsck_is_clean(image);
        assert_eq!(root(image), [(String::from("keystore"), true)], "{said}");
        // a PIN is chosen on it, and the PIN of before does not open the device
        let mut next = Device::start(image, None);
        at_the_first_screen(&next, "Choose your PIN code");
        next.pin(NEW);
        next.pin(NEW);
        assert_eq!(next.state(), "menu.init", "{}", next.where_is());
        drop(next);
        let mut next = Device::start(image, None);
        assert_eq!(
            the_pin_that_opens(&mut next, &[PIN, NEW], &said),
            Tried::Another,
            "{said}: the PIN of the keystore that was there must not open it"
        );
    }
}

/// N: no byte of the keystore leaves by the console, and none stays in the memory the session
/// let go of, from its first screen to its start over. The PIN itself is typed on the console
/// (`{"cmd":"pin",...}`), so what is searched for in what the device says is the secret,
/// `enc_secret` and the key it is sealed with, in every form a line could carry them.
#[test]
fn no_byte_of_the_keystore_leaves_by_the_console_or_stays_in_the_memory() {
    let scratch = Scratch::new("leaks");
    let flash = with_a_pin(&scratch);
    let (secret, enc_secret, pin_secret) = secrets_of(&flash, &scratch, PIN);
    let new_pin_secret = seal::tagged_hash("pin", &[secret.as_slice(), NEW.as_bytes()].concat());
    let needles: [&[u8]; 4] = [&secret, &enc_secret, &pin_secret, &new_pin_secret];
    let forms: Vec<Vec<String>> = needles.iter().map(|needle| forms(needle)).collect();

    // The window is the whole life of the device (#523). The buffers of the filesystem let
    // the secret go while the device reads and writes the keystore, long before the start
    // over; what the allocator makes of them after that is not one thing on every host. A
    // window around the start over alone sees the secret only where a later allocation
    // found it and lived to the start over.
    Freed::arm(&needles, &[], &[]);
    let mut device = Device::start(&flash, None);
    a_wrong_pin(&mut device, 9);
    device.pin(PIN);
    device.tap("Device settings");
    change_the_pin_from_settings(&mut device);
    device.status();
    device.identity();
    // every line the device said, from the first screen of the boot on. The journal of the
    // stand-ins is a build with `std` alone: this one has none, and `FlashKeyStore` keeps no
    // journal in any
    let lines = device.said.clone();

    device.session.start_over();
    Freed::disarm();

    for line in &lines {
        for (needle, forms) in needles.iter().zip(&forms) {
            assert!(
                line_holds(line, needle, forms).is_none(),
                "a line of the device holds the {} bytes of the keystore: {line}",
                needle.len()
            );
        }
    }
    // what the memory the device let go of in its life still holds
    let holding = Freed::holding();
    assert_eq!(
        Freed::evicted(),
        0,
        "the dump let a kept block go: what it held was not read"
    );
    for (at, found) in holding.iter().enumerate() {
        eprintln!(
            "in the life of the device, blocks let go as they were that hold secret {at}: {}",
            found.len()
        );
    }
    for (at, found) in holding.iter().enumerate() {
        // What each block is, with every secret masked (#523): said before the assert, so
        // that a failure says what it found. On 2026-12-20, on a hosted runner and on 4
        // runs of 7 — never on the host of the lanes — the block was one of 3200 bytes
        // holding the raw secret once near its end, at an offset that moved between runs,
        // with erased flash after it: the bytes of the image of a flash sector as the
        // filesystem had let it go, in a block handed out later over that memory (on the
        // host of the lanes the block was the keypad of a screen, 2176 bytes). The image
        // is wiped before it is let go since; `rust/board/card/tests/no_byte_left.rs`.
        for (where_, len) in found {
            let kept = Freed::at(*where_).unwrap_or_default();
            let mut shown = kept.clone();
            for needle in needles.iter() {
                let mut from = 0;
                while let Some(hit) = shown[from..]
                    .windows(needle.len())
                    .position(|w| w == *needle)
                {
                    let at_hit = from + hit;
                    shown[at_hit..at_hit + needle.len()].fill(b'*');
                    from = at_hit + needle.len();
                }
            }
            eprintln!(
                "a block let go as it was holds the secret {at}: {where_}, {len} bytes, {kept_len} kept, masked: {shown:02x?}",
                kept_len = kept.len()
            );
        }
        assert!(
            found.is_empty(),
            "a block let go as it was holds the secret {at}: {found:?}"
        );
    }
}

/// A line of the console as the device said it, without the row of suggestions the recovery
/// screen shows for nothing typed. The row names the first four words of the BIP-39 list
/// (`lookup("", 4)`, src/gui/screens/mnemonic.py:248) — words of the list and not of the key,
/// and "abandon" is the first of them; the device lists each as a key (`"key": true`). Exactly
/// those keys are left out of a screen event of the recovery screen (its template is
/// `mnemonic_recover`), wherever they stand in it. Any other key of that screen, the same
/// words on any other screen, anything that is no key, and any line that is no such event are
/// read as they were said: a word of the key is still found wherever the device says it
/// outside that row.
fn without_the_suggestions(said: &str) -> String {
    let Ok(mut line) = serde_json::from_str::<serde_json::Value>(said) else {
        return said.to_string();
    };
    let is_the_recovery_screen = line.get("event").and_then(serde_json::Value::as_str)
        == Some("screen")
        && line.get("template").and_then(serde_json::Value::as_str) == Some("mnemonic_recover");
    let Some(buttons) = line
        .get_mut("buttons")
        .and_then(serde_json::Value::as_array_mut)
    else {
        return said.to_string();
    };
    if !is_the_recovery_screen {
        return said.to_string();
    }
    let suggested = specte_model::keyboard::suggestions("");
    buttons.retain(|b| {
        !(b.get("key").and_then(serde_json::Value::as_bool) == Some(true)
            && b.get("text")
                .and_then(serde_json::Value::as_str)
                .is_some_and(|text| suggested.contains(&text)))
    });
    line.to_string()
}

/// What `a_key_at_rest_is_loaded_at_the_next_start_with_no_word_typed` leaves out, and no more:
/// the row of suggestions of the recovery screen. For nothing typed the row shows the first
/// four words of the BIP-39 list, and the device lists each as a key; those keys go, wherever
/// they stand in that screen's event. Every other key of that screen stays, the same words on
/// another screen stay, what is no key stays, and a line that is no screen event is given back
/// as it was.
#[test]
fn the_leak_test_leaves_out_the_row_of_suggestions_of_the_recovery_screen_alone() {
    use specte_model::keyboard::{suggestions, DONE};

    assert_eq!(suggestions(""), ["abandon", "ability", "able", "about"]);
    let key = |text: &str| serde_json::json!({"text": text, "value": null, "key": true});
    let button = |text: &str| serde_json::json!({"text": text, "value": "fix"});
    let screen = |template: &str, buttons: serde_json::Value| {
        serde_json::json!({
            "event": "screen",
            "seq": 3,
            "template": template,
            "title": "Enter your recovery phrase",
            "buttons": buttons,
        })
        .to_string()
    };
    let texts = |line: &str| -> Vec<String> {
        serde_json::from_str::<serde_json::Value>(line).expect("a line of the console")["buttons"]
            .as_array()
            .expect("the buttons")
            .iter()
            .map(|b| b["text"].as_str().unwrap_or("").to_string())
            .collect()
    };
    // the row as the device lists it for nothing typed: the four words as keys
    let said = screen(
        "mnemonic_recover",
        serde_json::json!([
            key("Q"),
            key(DONE),
            key("abandon"),
            key("ability"),
            key("able"),
            key("about")
        ]),
    );
    assert_eq!(texts(&without_the_suggestions(&said)), ["Q", DONE]);
    // wherever they stand: a suggestion before Done goes; a key that is no suggestion after
    // Done stays
    let said = screen(
        "mnemonic_recover",
        serde_json::json!([key("about"), key(DONE), key("letter"), button("fix")]),
    );
    assert_eq!(
        texts(&without_the_suggestions(&said)),
        [DONE, "letter", "fix"]
    );
    // on another screen the same words are read: a word of the key there is still found
    let said = screen("menu_main", serde_json::json!([key(DONE), key("abandon")]));
    assert_eq!(without_the_suggestions(&said), said);
    // what is no key on the recovery screen stays
    let said = screen(
        "mnemonic_recover",
        serde_json::json!([button("abandon"), key("letter")]),
    );
    assert_eq!(
        texts(&without_the_suggestions(&said)),
        ["abandon", "letter"]
    );
    // and a line that is no screen event is given back as it was
    for said in [
        r#"{"event":"ack","cmd":"mnemonic","ok":true,"error":null,"seq":4,"buttons":[{"text":"abandon","value":null,"key":true}]}"#
            .to_string(),
        "abandon".to_string(),
    ] {
        assert_eq!(without_the_suggestions(&said), said);
    }
}

/// Q and Q7 at the level of the device: a key saved to the flash from the screens is on
/// the image under its name, beside the secrets, and no word of it is in clear there or on
/// the console. The start after opens by the PIN with no key in the wallet, and `Load key`
/// with no word typed makes it the key of the device again: the fingerprint, the account
/// key, and a signature over a coin of the key. The words go from the keystore to the
/// wallet once, and the wallet is asked for no phrase on the way.
#[test]
fn a_key_at_rest_is_loaded_at_the_next_start_with_no_word_typed() {
    let scratch = Scratch::new("key");
    let flash = scratch.path("flash.img");
    erased(&flash);
    let mut device = Device::start(&flash, None);
    set_the_pin(&mut device);
    recover_the_test_mnemonic(&mut device);
    let account = device.host("xpub m/84h/1h/0h");
    assert!(account.starts_with("tpub"), "{account}");
    save_the_key(&mut device);
    let said = device.said.clone();
    drop(device);
    for said in &said {
        // the row of suggestions of the recovery screen names the first four words of the
        // list — "abandon" among them — and no word of the key: the row is left out here
        let line = without_the_suggestions(said);
        assert!(
            !line.contains("abandon"),
            "a word of the key on the console: {line}"
        );
    }

    // what the image holds: the file of the key beside the secrets, and no word in clear
    let files = files(&flash, &scratch).expect("the folder of the keystore");
    let names = names(&files);
    assert!(names.contains(&"keystore/reckless.Vault"), "{names:?}");
    assert!(names.contains(&"keystore/enc_secret"), "{names:?}");
    assert_eq!(kept(&flash, &scratch), Kept::Locked { left: 10 });
    fsck_is_clean(&flash);
    let raw = fs::read(&flash).expect("the image");
    assert!(
        !holds(&raw, WORDS.as_bytes()),
        "the words of the key in clear on the flash"
    );
    assert!(
        !holds(&raw, b"abandon"),
        "a word of the key in clear on the flash"
    );

    // the start after: the PIN loads no key, and the host is answered nothing of one
    let mut device = Device::start(&flash, None);
    unlock(&mut device);
    let status = device.status();
    assert_eq!(
        status["crypto"]["load_mnemonic"],
        J::Null,
        "the PIN loaded no key: {status}"
    );
    let refused = device.host("fingerprint");
    assert!(
        refused.starts_with("error"),
        "no key before the file is chosen: {refused}"
    );

    // the file chosen: the words go from the keystore to the wallet, and from nowhere else
    device.tap("Load key");
    assert_eq!(
        device.state(),
        "storage.select_file",
        "{}",
        device.where_is()
    );
    device.tap(KEY);
    assert_eq!(device.title(), "Success!", "{}", device.where_is());
    let status = device.status();
    assert_eq!(
        status["crypto"]["load_mnemonic"]["calls"],
        json!(1),
        "the words went from the keystore to the wallet, once: {status}"
    );
    assert_eq!(
        status["crypto"]["phrase"],
        J::Null,
        "and the wallet was asked for no phrase: {status}"
    );
    device.tap("OK");
    assert_eq!(device.state(), "menu.main", "{}", device.where_is());
    assert_eq!(device.host("fingerprint"), FINGERPRINT);
    assert_eq!(
        device.host("xpub m/84h/1h/0h"),
        account,
        "the key is the one that was saved"
    );

    // and it signs for a coin of the key
    let mut wallet = RealCrypto::new(Network::Regtest);
    wallet.load_words(WORDS).expect("the test mnemonic");
    let (request, public) = spending(&wallet, 100_000);
    let answer = device.signed(&format!("sign {request}"));
    the_signature_verifies(&answer, &public);
    for line in &device.said {
        assert!(
            !line.contains("abandon"),
            "a word of the key on the console: {line}"
        );
    }
}

/// K with a key at rest: the wipe of the user takes the file of the key off the flash with
/// the PIN and the secrets, and the device that starts over has nothing to load.
#[test]
fn the_wipe_of_the_user_takes_the_key_off_the_flash() {
    let scratch = Scratch::new("wipe-key");
    let flash = with_a_key(&scratch);
    let held = what_the_keystore_holds(&flash, &scratch, PIN);
    let mut device = Device::start(&flash, None);
    wipe_by_the_user(&mut device);
    drop(device);

    let files = files(&flash, &scratch).expect("the folder of the keystore");
    let names = names(&files);
    assert!(
        !names
            .iter()
            .any(|name| name.contains("reckless") || name.ends_with("/enc_secret")),
        "the key and what it is sealed with are gone: {names:?}"
    );
    assert_eq!(kept(&flash, &scratch), Kept::Fresh);
    let raw = the(&flash);
    assert!(
        !holds(&raw, b"reckless.Vault") && !holds(&raw, b"abandon"),
        "nothing of the key file is on the image as the device leaves it"
    );
    // and nothing of the rest of it, in the files or in the clusters they were in (S6-a):
    // the wipe erased the medium under the files it took off
    assert!(
        still_on(&raw, &held).is_none(),
        "after the wipe of the user the image holds {}",
        still_on(&raw, &held).unwrap_or_default()
    );
    free_clusters_erased(&raw, "after the wipe of the user");
    fsck_is_clean(&flash);

    // the device starts over: nothing to load
    let mut device = Device::start(&flash, None);
    set_the_pin(&mut device);
    device.tap("Load key");
    assert_eq!(
        device.snapshot().labels,
        ["INTERNAL STORAGE", "NO FILES FOUND"],
        "{}",
        device.where_is()
    );
}

/// L, for the save of a key: the power lost at each erase and program of the save itself
/// leaves the keystore whole as before, the key saved whole as new, or blank: sector 2
/// holds the whole volume here, and a loss of power between its erase and its program
/// leaves the flash as a chip never written, a device without a PIN and without keys, as
/// a legacy device starts in the same window (`rust/board/card/src/nor.rs`). Never a file
/// that is half under its name, never a keystore without its PIN beside a key file. The
/// injector counts from the start of the device, and the PIN alone writes four times (the
/// attempt spent, and the count set back): the save is the erase and the program after
/// them.
#[test]
fn a_power_cut_in_the_save_of_a_key_leaves_the_keystore_whole() {
    let scratch = Scratch::new("key-cut");
    let with_key = with_a_key(&scratch);
    let to_the_name = |device: &mut Device| {
        device.tap("Settings");
        device.tap("Flash & SD card storage");
        device.tap("Save key");
        device.tap("Internal flash");
    };
    let typed = json!({ "cmd": "type", "value": "Spare" }).to_string();
    let mnemonic = json!({ "cmd": "mnemonic", "value": WORDS }).to_string();

    // the whole save once, to know where its erases and programs are
    let probe = a_copy(&with_key, &scratch, "key-whole.img");
    let mut device = Device::start(&probe, None);
    unlock(&mut device);
    let before_the_save = device.flash_ops();
    recover_the_test_mnemonic(&mut device);
    to_the_name(&mut device);
    device.typed("Spare");
    device.tap("Done");
    assert_eq!(device.title(), "Success!", "{}", device.where_is());
    let total = device.flash_ops();
    assert!(total > before_the_save, "the save writes to the flash");
    drop(device);

    let whole = [
        "keystore/enc_secret",
        "keystore/pin",
        "keystore/reckless.Spare",
        "keystore/reckless.Vault",
        "keystore/secret",
    ];
    let mut became = BTreeMap::new();
    let mut spare = [0, 0];
    for cut in before_the_save + 1..=total {
        let image = a_copy(&with_key, &scratch, &format!("key-cut-{cut}.img"));
        let mut device = Device::start(&image, Some(cut));
        device.enter(PIN);
        device.press("Enter recovery phrase");
        device.ask(&mnemonic);
        device.press("Done");
        device.press("Settings");
        device.press("Flash & SD card storage");
        device.press("Save key");
        device.press("Internal flash");
        device.ask(&typed);
        device.press("Done");
        // a keystore that cannot say whether a file is there asks the user, and a Confirm
        // after the cut is refused: the screen stays where it is
        if device.state() == "prompt.file_exists" {
            device.press("Confirm");
            assert_eq!(
                device.state(),
                "prompt.file_exists",
                "stop {cut}: nothing is written over a flash that fails"
            );
        }
        drop(device);

        let found = kept(&image, &scratch);
        *became.entry(found).or_insert(0) += 1;
        match found {
            Kept::Locked { left: 10 } => {}
            Kept::Erased => {
                let raw = fs::read(&image).expect("the image");
                assert!(
                    raw.iter().all(|&byte| byte == 0xFF),
                    "stop {cut}: nothing is left on the flash"
                );
                at_the_first_screen(&Device::start(&image, None), "Choose your PIN code");
                continue;
            }
            other => panic!("stop {cut}: {other:?}"),
        }
        let files = files(&image, &scratch).expect("the folder of the keystore");
        let names = names(&files);
        assert!(
            names.iter().all(|name| whole.contains(name)),
            "stop {cut}: {names:?}"
        );
        assert_eq!(
            loaded_by_the_seam(&image, &scratch, PIN, KEY).as_deref(),
            Some(WORDS),
            "stop {cut}: the key saved before is whole"
        );
        match loaded_by_the_seam(&image, &scratch, PIN, "Spare") {
            Some(words) => {
                assert_eq!(words, WORDS, "stop {cut}: the key saved opens to the words");
                spare[0] += 1;
            }
            None => spare[1] += 1,
        }
    }
    eprintln!(
        "the save of a key, the power lost at each of its {} erases and programs ({} to {} of the run): what the seam found {became:?}; the key saved whole at {} cuts, not saved at {}",
        total - before_the_save,
        before_the_save + 1,
        total,
        spare[0],
        spare[1]
    );
    assert!(
        became.contains_key(&Kept::Locked { left: 10 }),
        "no cut leaves the keystore whole with its PIN: {became:?}"
    );
    assert!(
        spare[1] > 0,
        "no cut falls before the save is done: {spare:?}"
    );
}

/// The image of the flash is refused where it is not one: made erased where there is none,
/// and a file of another size is left as it is.
#[test]
fn the_image_of_the_flash_is_made_erased_and_never_written_over() {
    let scratch = Scratch::new("image");
    // the power lost from an erase or program on, without an image to lose it on
    let args = DeviceArgs::parse(&["regtest".to_string(), "--flash-fail=3".to_string()]);
    let said = open_keystore(&args)
        .err()
        .expect("--flash-fail without --flash");
    assert!(said.contains("--flash-fail"), "{said}");

    // the power lost before the first erase or program is no cut
    let flash = scratch.path("flash.img");
    erased(&flash);
    let args = DeviceArgs::parse(&[
        "regtest".to_string(),
        format!("--flash={}", flash.display()),
        "--flash-fail=0".to_string(),
    ]);
    assert!(open_keystore(&args).err().is_some(), "--flash-fail=0");

    // an image that is not there is made: 96 KiB, erased, and the volume made on it at
    // once, as a device that starts on a new chip leaves it
    let made = scratch.path("made.img");
    let args = DeviceArgs::parse(&["regtest".to_string(), format!("--flash={}", made.display())]);
    assert!(open_keystore(&args)
        .ok()
        .expect("the image is made")
        .is_some());
    let raw = fs::read(&made).expect("the image made");
    assert_eq!(raw.len(), FLASH, "the 96 KiB of the board");
    // made erased, and the volume the board mounts is made on it at once
    assert!(
        raw.iter().all(|&byte| byte == 0xFF) || is_volume(&made),
        "made erased, or the volume on it"
    );

    // a file of another size is refused, and not written over
    let odd = scratch.path("odd.img");
    fs::write(&odd, b"not a flash").expect("the file");
    let args = DeviceArgs::parse(&["regtest".to_string(), format!("--flash={}", odd.display())]);
    let said = open_keystore(&args).err().expect("a file of another size");
    assert!(said.contains(&FLASH.to_string()), "{said}");
    assert_eq!(fs::read(&odd).expect("the file"), b"not a flash");
}

/// Whether the DOS tools take the file for a FAT volume, with nothing wrong in it.
fn is_volume(image: &Path) -> bool {
    dos(&["fsck", &image.to_string_lossy()]).status.success()
}

/// An empty raw FAT volume in `image`, as `rust/board/tools/sdcard.py make` makes one: a file
/// of the size, and `mkfs.vfat -I`.
fn volume(image: &Path) {
    let file = fs::File::create(image).expect("the image");
    file.set_len(4 * 1024 * 1024).expect("sized");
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
