//! specte-model: the specter-diy user experience as an executable state machine.
//!
//! The whole behaviour is data (`spec.json`, produced by `tools/compile_spec.py`
//! from `spec/*.json`). This crate interprets it: feed the same user actions a
//! real device receives (click a button, enter a PIN, type, answer a host
//! request) and it yields the screen the user must see next.
//!
//! It has two jobs:
//! 1. be the reference the Rust firmware is written against - the navigation
//!    code of the firmware is this interpreter, specialised;
//! 2. replay the user stories (`spec/stories`) as tests, so every story is
//!    checked against the model in `cargo test` exactly as it is checked
//!    against the legacy simulator by the Robot suites.
//!
//! The crate also builds without `std` (`--no-default-features`), for the microcontroller:
//! `alloc` only. The one thing it cannot do there is read a clock, so a `no_std` caller hands
//! the model one: see [`Clock`] and the constructors [`Model::with_clock`] and
//! [`Model::with_crypto`]. With the default feature `std` the
//! model reads the system clock and [`Model::new`] exists.
//! A build without an operating system embeds only the part of the spec the device reads at
//! boot, which `build.rs` writes out of the same `spec.json`: the stories are for the tests
//! ([`SPEC_JSON`], `src/device_spec.rs`).
//!
//! The model holds no key: what the host asks of the wallet goes through [`Crypto`], and
//! the export of the key asks the wallet for its words each time it is drawn. The words
//! of a new key are the model's only while the screen that shows them is up. By default
//! the recorded answers of the spec stand in ([`VectorCrypto`]), which is what the
//! stories are replayed against; a device hands the model its wallet with
//! [`Model::with_crypto`].

#![cfg_attr(not(feature = "std"), no_std)]
extern crate alloc;

use alloc::boxed::Box;
use alloc::collections::{BTreeMap, BTreeSet};
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;
use core::cell::RefCell;
use serde::Deserialize;
use serde_json::Value as J;
use zeroize::{Zeroize, Zeroizing};

/// The spec as this build embeds it. A build with an operating system (the simulator, the
/// tests) embeds `spec.json` whole. A build without one (the firmware) embeds the part the
/// device reads at boot, which `build.rs` writes out of the same file: no story and no note
/// on where a state, a transition or a menu comes from (`src/device_spec.rs`).
#[cfg(not(target_os = "none"))]
pub const SPEC_JSON: &str = include_str!("../spec.json");
#[cfg(target_os = "none")]
pub const SPEC_JSON: &str = include_str!(concat!(env!("OUT_DIR"), "/spec.device.json"));

mod act;
mod clock;
mod compiled_spec;
mod crypto;
#[cfg(test)]
mod device_spec;
mod hex_codec;
pub mod entry;
pub mod wordlist;
mod host;
mod host_answer;
mod hostlines;
pub mod input;
pub mod keyboard;
mod kept;
mod keypad;
pub mod keystore;
mod keystore_opening;
mod menus;
mod page;
mod parts;
pub mod qr;
mod qrhost;
mod request_state;
mod saves;
mod screen_entry;
mod sdhost;
pub mod seal;
mod signed_psbt_qr;
mod smartcard;
mod snapshot;
mod storage;
mod text;
mod transition_search;
mod wallet_before;
mod wallet_screens;

pub use clock::Clock;
#[cfg(feature = "std")]
pub use clock::SystemClock;
use compiled_spec::MenuRow;
pub use compiled_spec::{
    alias, eval, format_addr, is_symbol, normalize_label, recommended_type, template, typed_number,
    typed_path, Menu, MenuItem, Spec, State, Story, Transition, Val, Var,
};
pub use crypto::{
    python_bytes, python_quoted, read_verify_address, Bip85, Crypto, Fallback, FallbackKind,
    PinOutcome, Review, Saved, SeedQr, ShownAddress, ShownMessage, ShownXpub, Sighash,
    VectorCrypto, ANOTHER_TRANSACTION, UNCONFIRMED, WARNED,
};
pub use hostlines::no_app_knows_line;
pub use keypad::{shuffle_keys, shuffle_keys_from_bytes, RandomBytes};
pub use keystore::{
    auth_word, AbsentKeyStore, Attempt, FlashKeyStore, KeyStore, KeystoreError, MemoryKeyStore,
    Opened,
};
pub use page::{char_px, page_rows, window as page_window, PageRow, PageVm};
pub use qrhost::{ScanRefused, MAX_BYTES, MAX_FRAMES, MAX_FRAME_BYTES, MAX_PARTS};
pub use saves::{Format, Gone, Save, FILES_OF_ONE_SAVE};
pub use signed_psbt_qr::QrFrame;
use signed_psbt_qr::SignedPsbtQr;
pub use smartcard::{AbsentSmartcard, Smartcard, SmartcardError};
#[cfg(feature = "std")]
pub use smartcard::{RecordedApplet, RecordedSmartcard, J3R180, J3R180_HEXID};
pub use snapshot::{Action, Button, Confirmation, Snapshot};
use specte_qr_encode::{PsbtQr, PsbtQrDecoder, QrFormat, DEFAULT_RATE_MS};
pub use storage::{AbsentCard, Entry, Erased, MemoryCard, Storage, StorageError};
pub use text::{json_string, json_string_list, plain, plain_lines, without_markup};

/// The transaction a review showed, and what it showed of it.
#[derive(Clone, Debug, PartialEq, Eq)]
struct Reviewed {
    /// The digest of the bytes the wallet read and will sign.
    digest: [u8; 32],
    /// The lines of the two pages, as the review gave them.
    page: Vec<String>,
    page2: Vec<String>,
}

// -------------------------------------------------------------------- model
/// Who says whether a PIN entry is the right one: the variables, where the keystore keeps
/// nothing or the screen asks for a PIN no row judges; the keystore, where the screen has a
/// row `correct` and a row `wrong`; or nobody, where the keystore was asked and did not
/// answer: no row is taken then (`Model::find_transition`).
#[derive(Clone, Copy, PartialEq)]
enum PinVerdict {
    Variables,
    Right,
    Wrong,
    Refused,
}

pub struct Model {
    pub spec: Spec,
    pub vars: BTreeMap<String, Var>,
    pub stack: Vec<String>,
    pub state: String,
    pub trace: Vec<Snapshot>,
    pub host_result: Option<String>,
    /// The answer to the last request a host brought that was not begun because another
    /// waited for the user ([`Model::host_begin`]): [`Model::BUSY`]. The session takes it to
    /// answer the host that asked ([`Model::take_busy_answer`]).
    busy_answer: Option<&'static str>,
    pipeline_stages: Vec<String>,
    pipeline_after: Option<String>,
    in_host_request: bool,
    as_popup: bool,
    host_cmd: Option<String>,
    /// keys of the screen's button map in the order they are shown (a shuffled keypad changes
    /// them every time the screen is shown), empty when the spec order is used
    pad: Vec<String>,
    pad_seq: u64,
    /// fallback seed of a shuffled keypad when no [`RandomBytes`] source fills (see [`Clock`]),
    /// and what says which part of a code the screen shows: behind a cell, as the screen is drawn
    /// from the model as it stands ([`Model::signed_psbt_frame`])
    clock: RefCell<Box<dyn Clock>>,
    /// optional source of random bytes for a shuffled keypad (see [`RandomBytes`]); `None` keeps
    /// the clock's order
    random: Option<Box<dyn RandomBytes>>,
    /// the wallet that answers what needs a key (see [`Crypto`])
    crypto: Box<dyn Crypto>,
    /// the card the files are saved to (see [`Storage`])
    storage: Box<dyn Storage>,
    /// the smartcard the key of the keystore can live on (see [`Smartcard`])
    smartcard: Box<dyn Smartcard>,
    /// the keystore at rest: the PIN, its count of attempts and the keys of the internal
    /// flash (see [`KeyStore`]). [`AbsentKeyStore`] where none is given: the device of
    /// today, which the model asks nothing and whose variables stand for what a keystore
    /// would keep (`Model::keystore_opens`)
    keystore: Box<dyn KeyStore>,
    /// the old PIN of a change in course, from the screen that asked for it until the row
    /// that sets the new one, where the keystore asks for it again ([`KeyStore::change_pin`]).
    /// What the local of the legacy holds meanwhile (`change_pin`, src/keystore/ram.py:353-365),
    /// and let go of as soon as the flow leaves its screens
    old_pin: Option<Zeroizing<String>>,
    /// the file a prompt of the card asks of the user while the prompt is up: the save
    /// and the place of the file among its files (see `saves`)
    card_ask: Option<(Save, usize)>,
    /// the files of the card the card host lists, from the click on its button to the
    /// choice of a file (see `sdhost`)
    card_files: Vec<String>,
    /// the file of the card a request was opened from, while it runs and until the
    /// answer the card got is let go of
    sd_file: Option<String>,
    /// the answer of the request of the card while the user is asked about a file that
    /// is there already: the name it would be written under, and what
    sd_answer: Option<(String, Zeroizing<String>)>,
    /// the reader of the code the camera is scanning, a frame at a time (see `qrhost`)
    qr_decoder: PsbtQrDecoder,
    /// the form of the code a request of the host was read from, from the scan that read
    /// it until its answer is let go of: the answer goes back as a code in that form
    qr_code: Option<QrFormat>,
    /// why the last frame of a scan was not taken, from that call to the next, for the
    /// acknowledgement of the line that brought it (`qrhost`)
    qr_last_refused: Option<ScanRefused>,
    /// the frames and the bytes the scan took, from its screen to its end (`qrhost`)
    qr_frames: usize,
    qr_fed: usize,
    /// what the smartcard said to the guard of a row that reads the data on it, from the
    /// guard until `act` reads it back (see `smartcard_step`)
    card_refused: Option<SmartcardError>,
    /// the words the smartcard gave to the row that reaches the alert of the loaded key,
    /// kept until the row that loads them into the wallet (see `smartcard_step`)
    card_key: Option<Zeroizing<String>>,
    /// the request of the host without its command word, while one is under way
    host_args: Zeroizing<String>,
    /// what the wallet read in the request under way, as the guard flags name it
    host_flags: BTreeMap<String, Val>,
    /// a sign request of the host was read and is not signed yet
    review_open: bool,
    /// the transaction the review showed, by the digest of the bytes the wallet read, and
    /// what it showed of it: what a confirmation names, and is given on
    reviewed: Option<Reviewed>,
    /// the confirmation the user gave at the confirmation of a transaction. It lives for
    /// the action that gave it: every other action starts without one (a lock, the end of
    /// the request, a wipe), and the signature spends it
    confirmed: Option<Confirmation>,
    /// what a sign request of the host was signed to, until its request is closed; a
    /// request that shows an address sets it to what the host gets, however its screen
    /// closes
    answer_signed: Option<String>,
    /// what the variables a wallet's screens share were before the popup of a request
    /// wrote the wallet of the request into them ([`Model::WALLET_VARS`]); put back when
    /// the request is over
    wallet_under: Option<[Option<Var>; Model::WALLET_VARS.len()]>,
    /// the input screens on which text was typed since each was entered from another screen:
    /// what such a screen holds when its button is tapped is what was typed on it. A screen of
    /// the legacy starts with its suggestion (`InputScreen.__init__`,
    /// src/gui/screens/input.py:109-135), which the passphrase screen has none of (`get_input`,
    /// src/gui/async_gui.py:85-97)
    typed_on: BTreeSet<String>,
    /// where the keyboard of a text screen stands: its page and the case of its letters
    /// (`keyboard::Editor`). The text typed is the variable of the screen; the editor holds no
    /// copy of it
    keyboard: keyboard::Editor,
    /// True while the device is closed to its host: from its start until the PIN is set
    /// or entered, from "Lock device" until the PIN is entered again, and for as long as
    /// the way to the export of the key asks for it. The legacy enables its hosts from its
    /// menus once the keystore is unlocked (`initmenu`, `mainmenu`, src/specter.py:243-247, :334-338)
    /// and disables them when the device is locked (`lock`, :629-635); until then nothing
    /// of the host reaches an app.
    host_closed: bool,
    /// what the model holds of what the card keeps for the key of the device: the wallets
    /// the host brought and the name of the device (`kept`)
    kept: kept::Kept,
    /// the transaction that was signed, as the code of `alert.tx_signed` shows it
    /// ([`Model::set_signed_psbt`])
    signed_psbt: Option<Zeroizing<Vec<u8>>>,
    /// the form of that code: the entry taken on `menu.sd_qr_format`, Text until then
    sd_qr_format: QrFormat,
    /// the encoder of the code, made as `alert.tx_signed` is entered
    psbt_qr: Option<SignedPsbtQr>,
    /// the clock of the model at that moment: the frames of the code are counted from it
    qr_opened_ns: u64,
    device_wallet_descriptor: Option<String>,
}

impl Model {
    /// The variables the screens of a wallet share: the wallet, the place in it the
    /// address screen is at, the address, and what the device says of the wallet.
    const WALLET_VARS: [&str; 5] = ["wallet.name", "index", "branch", "address", "policy"];

    /// Whether the device is closed to its host: no request of it is answered and no
    /// screen of it opens until the PIN is set or entered.
    pub fn host_closed(&self) -> bool {
        self.host_closed
    }

    /// The answer of a request that was not begun because another waited for the user, if the
    /// last request a host brought was one ([`Model::host_begin`]).
    pub fn busy_answer(&self) -> Option<&'static str> {
        self.busy_answer
    }

    /// Takes the answer of the request that was not begun ([`Model::busy_answer`]).
    pub fn take_busy_answer(&mut self) -> Option<&'static str> {
        self.busy_answer.take()
    }

    /// The clock the model asks for animated QR timing and as the fallback seed of a shuffled
    /// keypad (see [`Clock`]).
    pub fn set_clock(&mut self, clock: Box<dyn Clock>) {
        *self.clock.borrow_mut() = clock;
    }

    /// The time of the clock of the model. `specte-device` reads it too, to time a press on
    /// the panel against the moment the screen came up.
    pub fn now_ns(&self) -> u64 {
        self.clock.borrow_mut().now_ns()
    }

    /// The wallet behind the device (see [`Crypto`]). A wallet swapped in under a model
    /// that already holds a key keeps nothing of what the model did before.
    pub fn set_crypto(&mut self, crypto: Box<dyn Crypto>) {
        self.crypto = crypto;
    }

    /// The card of the device is another one from now on ([`Storage`]): a device with no
    /// slot for it, or one whose slot has no backend yet, gives it [`AbsentCard`], so that
    /// a save shows the error the legacy shows for a missing card. A question a prompt of
    /// the card asked is dropped with the card it was asked of.
    pub fn set_card(&mut self, card: Box<dyn Storage>) {
        self.storage = card;
        self.card_ask = None;
        self.card_files.clear();
    }

    /// The smartcard of the device is another one from now on (see [`Smartcard`]): a card
    /// swapped in under a model keeps nothing of what the model asked of the one before,
    /// and a refusal the card made that no action read yet goes with it.
    pub fn set_smartcard(&mut self, smartcard: Box<dyn Smartcard>) {
        self.smartcard = smartcard;
        self.card_refused = None;
        self.card_key = None;
    }

    /// The answers so far that nothing computed, one line per stand-in (see [`Fallback`]);
    /// empty behind a wallet. The journal of IMP-002: a story says what it passed through.
    #[cfg(feature = "std")]
    pub fn fallbacks(&self) -> Vec<Fallback> {
        // the lines of the wallet, then those of a card that is a stand-in: a write no
        // filesystem took is a line too, never a silent success
        let mut lines = self.crypto.fallbacks();
        lines.extend(self.storage.fallbacks());
        lines.extend(self.smartcard.fallbacks());
        lines
    }

    /// How many answers so far nothing computed.
    #[cfg(feature = "std")]
    pub fn fallback_count(&self) -> usize {
        self.crypto.fallback_count()
            + self.storage.fallbacks().len()
            + self.smartcard.fallbacks().len()
    }

    /// True while a host request is waiting for the user to answer a popup.
    pub fn in_host_request(&self) -> bool {
        self.in_host_request
    }

    pub fn host_cmd(&self) -> &str {
        self.host_cmd.as_deref().unwrap_or("")
    }

    /// Close the popup of a finished host request (what "OK" on the last alert does).
    pub fn close_host_popup(&mut self) -> Snapshot {
        self.enter("$pop", 1, "", None)
    }

    pub fn str_var(&self, key: &str) -> String {
        self.vars.get(key).map(|v| v.as_str()).unwrap_or_default()
    }

    /// Scrolls the page of the screen shown by `rows`: what stands below the screen comes
    /// up (`rows` above zero), what stands above it comes down. The page that is up moves,
    /// the one the details switch shows, and never past its last row. `false` where the
    /// screen has no page, or the page is at that end already.
    pub fn scroll(&mut self, rows: i64) -> bool {
        // a finger moves over every screen, and the widgets are built for a page only where
        // the screen has the lines of a review
        if !LINES_ON.contains(&self.state.as_str()) {
            return false;
        }
        let Some(page) = page_of(&self.spec, self, &self.snapshot()) else {
            return false;
        };
        let var = if self.vars.get("details") == Some(&Var::Bool(true)) {
            "page2 scroll"
        } else {
            "page scroll"
        };
        let now = match self.vars.get(var) {
            Some(Var::Int(rows)) => *rows,
            _ => 0,
        };
        let to = page_window(page.rows.len(), page.shown, now + rows) as i64;
        if to == now {
            return false;
        }
        self.set(var, Var::Int(to));
        true
    }

    /// What was typed on the current screen into the text area a keypad fills, before any
    /// masking: the entry as the model holds it. A device shows only the dots of a PIN; the
    /// digits are still here. Not what is typed on an `input` screen, whose `text` row fills
    /// the variable of that screen (`text_row_buffer`).
    pub fn typed(&self) -> String {
        self.str_var(&self.input_buffer(&self.state))
    }

    fn set(&mut self, key: &str, v: Var) {
        self.vars.insert(key.to_string(), v);
    }

    /// The files the keystore saved on the flash, by the names the legacy lists them under and
    /// in the order of its sort (`load_files`, src/keystore/flash.py:277-292): the list the
    /// model keeps (`key files`), empty where none was saved.
    fn key_files(&self) -> Vec<String> {
        let mut files = match self.vars.get("key files") {
            Some(Var::List(files)) => files.clone(),
            _ => vec![],
        };
        files.sort();
        files
    }

    /// The file of the directory of the keystore that the button of a saved key `name` stands
    /// for, as the spec writes the value of the entry (`file:{{path}}`, spec/menus.json): on
    /// the flash the file is `reckless.<name>` (`fileprefix`, src/keystore/flash.py:208-213).
    fn key_file(name: &str) -> String {
        format!("file:reckless.{name}")
    }

    /// The name a saved key goes under where `file` is the value of its button on the list
    /// ([`Model::key_file`]), and nothing where the file is not one of the keystore.
    fn name_of_key_file(file: &str) -> Option<&str> {
        file.strip_prefix("file:reckless.")
    }

    pub fn snapshot(&self) -> Snapshot {
        let st = &self.spec.states[&self.state];
        let template_id = st.screen.clone().unwrap_or_default();
        let (title, note) = if let Some(mid) = &st.menu {
            let m = &self.spec.menus[mid];
            let t = st
                .title
                .clone()
                .or(m.title.clone())
                .unwrap_or_else(|| "What do you want to do?".into());
            (t, st.note.clone().or(m.note.clone()))
        } else {
            (st.title.clone().unwrap_or_default(), st.note.clone())
        };
        Snapshot {
            legacy_class: self
                .spec
                .template_to_legacy_class
                .get(&template_id)
                .cloned()
                .unwrap_or_else(|| template_id.clone()),
            template: template_id,
            title: template(&title, &self.vars, &self.spec),
            note: note
                .map(|n| template(&n, &self.vars, &self.spec))
                .unwrap_or_default(),
            message: template(st.message.as_deref().unwrap_or(""), &self.vars, &self.spec),
            labels: self.labels_of(st).to_vec(),
            buttons: self.buttons_of(st),
            keys: self.keypad_keys(&self.state),
            popup: st.modal || self.as_popup,
            state: self.state.clone(),
        }
    }

    /// The keys the theme gives the keypad of a state's screen, the empty cell among them;
    /// nothing where the screen has no keypad.
    fn theme_keys(&self, state: &str) -> Vec<String> {
        let template = self.template_of(state).unwrap_or("");
        self.spec.theme["layout"]["keypads"][template]["keys"]
            .as_array()
            .map(|a| {
                a.iter()
                    .filter_map(|k| k.as_str().map(str::to_string))
                    .collect()
            })
            .unwrap_or_default()
    }

    /// Whether the theme shuffles the keypad of a state's screen.
    fn keypad_shuffled(&self, state: &str) -> bool {
        let template = self.template_of(state).unwrap_or("");
        self.spec.theme["layout"]["keypads"][template]["shuffle"].as_bool() == Some(true)
    }

    /// The keys of a state's keypad as they stand on the screen for this showing: the order
    /// the model rolled where the pad is shuffled ([`Model::show_screen`]), else the keys the
    /// theme gives. The panel draws these ([`Model::keypad_keys`] is what is said of them).
    pub(crate) fn pad_keys(&self, state: &str) -> Vec<String> {
        let keys = self.theme_keys(state);
        if self.keypad_shuffled(state) && !keys.is_empty() && self.pad.len() == keys.len() {
            return self.pad.clone();
        }
        keys
    }

    /// The keys of a state's keypad as the legacy's trace lists them (hil/trace_board.py
    /// :492-502): the keys the theme gives, without the empty cell; and where the pad is
    /// shuffled, the digits ascending and the other keys after them, for the order on the
    /// screen is secret by design ("shuffled digits: the order is secret by design, only the
    /// keys are known", :496-498). Nothing where the screen has no keypad.
    pub(crate) fn keypad_keys(&self, state: &str) -> Vec<String> {
        // the keyboard of a text screen says its keys as it stands, row by row (`keyboard`)
        if let Some(keys) = self.keyboard_keys(state) {
            return keys;
        }
        let keys: Vec<String> = self
            .theme_keys(state)
            .into_iter()
            .filter(|k| !k.is_empty())
            .collect();
        if !self.keypad_shuffled(state) {
            return keys;
        }
        let (mut digits, others): (Vec<String>, Vec<String>) = keys
            .into_iter()
            .partition(|k| k.chars().all(|c| c.is_ascii_digit()));
        digits.sort();
        digits.extend(others);
        digits
    }

    fn emit(&mut self) -> Snapshot {
        self.show_signed_psbt();
        let snap = self.snapshot();
        self.trace.push(snap.clone());
        snap
    }

    /// The confirmation the user just gave at the confirmation of a transaction: the
    /// transaction it names, and where the user stood on the pages. It is there between the
    /// Confirm of `tx.confirm` and the answer of the wallet to the signature, and nowhere
    /// else.
    pub fn confirmation(&self) -> Option<Confirmation> {
        self.confirmed
    }

    /// The phrase a mnemonic table shows on a state: nothing for any state whose screen has no
    /// word table (the wallet is not asked); what the user typed on a state that takes a
    /// mnemonic; on the export of the key what the wallet holds for the device, asked of it
    /// each time; on the screen of a new key what the wallet made for it while the screen is
    /// up; on an import, and on the backup request of the legacy, the words the host sent, as
    /// they were sent; on any other table a phrase a row took from the harness. Where nothing
    /// is there to show, the test vector, the key of the model device, for the wallet of the
    /// recorded answers; where the wallet holds the words of a key, no words at all, never
    /// another key's; and none either where it refuses the export of its words.
    pub fn phrase_for(&self, state: &str) -> String {
        if !shows_word_table(&self.spec, state) {
            return String::new();
        }
        let recorded = self.recorded_phrase();
        if self
            .spec
            .transitions
            .iter()
            .any(|t| t.from == state && t.do_ == Some("mnemonic".into()))
        {
            return self.str_var("recover_text");
        }
        if state == "mnemonic.export" {
            return match self.crypto.phrase() {
                Ok(held) if !held.is_empty() => held,
                Ok(_) => recorded,
                Err(_) => String::new(),
            };
        }
        // the words of the backup request of the legacy, as the host sent them: nothing
        // where it sent none
        if state == "prompt.backup" {
            return self.str_var("mnemonic");
        }
        // the table of BIP-85 lists the words the app derives from the key (`bip85 value`,
        // set where its screen is entered); where nothing was derived, no words of another
        // key stand in for them
        if state == "bip85.mnemonic" {
            return self.str_var("bip85 value");
        }
        let (held, as_sent) = match state {
            "mnemonic.new" => (self.str_var("new key words"), false),
            "mnemonic.imported" => (self.str_var("import words"), true),
            _ => (self.str_var("mnemonic"), false),
        };
        if !(held.is_empty() || (!as_sent && held.split_whitespace().count() < 12)) {
            return held;
        }
        // nothing to show: the test vector stands in for the device of the recorded
        // answers; where the wallet holds the words of a key, no words of another key are
        // shown (a table of words derived from the key, BIP-85, that this build derives none of)
        match self.crypto.phrase() {
            Ok(held) if !held.is_empty() => String::new(),
            _ => recorded,
        }
    }

    /// The words the mnemonic table of a state lists, in its order: the phrase the table
    /// shows. The screen of a new key lists the count of words the user asked for; every
    /// other table the whole phrase.
    pub fn words_shown(&self, state: &str) -> Vec<String> {
        let mut words: Vec<String> = self
            .phrase_for(state)
            .split_whitespace()
            .map(|w| w.to_string())
            .collect();
        if state == "mnemonic.new" {
            let count = self.int_var("words");
            if count > 0 {
                words.truncate(count as usize);
            }
        }
        words
    }

    /// The words against phishing of a PIN screen for the PIN typed so far: one for the empty
    /// entry, then one more for every digit (`PinScreen.__init__` and `PinScreen.cb`,
    /// src/gui/screens/input.py:223-225, 296-301). `None` where the keystore holds no secret.
    pub fn auth_words(&self, typed: &str) -> Option<String> {
        let mut words = String::new();
        for at in (0..=typed.len()).filter(|at| typed.is_char_boundary(*at)) {
            if at > 0 {
                words.push(' ');
            }
            words.push_str(self.keystore.auth_word(&typed[..at])?);
        }
        Some(words)
    }

    fn int_var(&self, key: &str) -> i64 {
        match self.vars.get(key) {
            Some(Var::Int(i)) => *i,
            Some(Var::Str(s)) => s.parse().unwrap_or(0),
            _ => 0,
        }
    }
}

/// The form of the code of a signed PSBT that an entry of `menu.sd_qr_format` names, by
/// the value the menu gives the entry: 1 Text, 2 Crypto-psbt, 3 Legacy BCUR, as the menu
/// of the legacy answers `qrfmt` (src/hosts/sd.py:165-169,179-184).
fn format_of(value: &J) -> Option<QrFormat> {
    match value.as_i64()? {
        1 => Some(QrFormat::Text),
        2 => Some(QrFormat::CryptoPsbt),
        3 => Some(QrFormat::LegacyBcur),
        _ => None,
    }
}

// ------------------------------------------------------------- view model
/// What a renderer draws: plain positioned widgets derived from the spec.
/// Toolkit-agnostic on purpose: `specte-render` (embedded-graphics) draws this, and a renderer
/// of another toolkit is to draw the same.
/// `opacity` is the text opacity in percent (100 = plain).
#[derive(Clone, Debug, PartialEq)]
pub struct Lbl {
    pub x: i64,
    pub y: i64,
    pub w: i64,
    pub h: i64,
    pub text: String,
    pub size: i64,
    pub color: String,
    pub center: bool,
    pub wrap: bool,
    pub opacity: i64,
    /// a wrapping text without a space to break at (an xpub, an address) breaks anywhere, the way
    /// lv.label breaks a word longer than its line
    pub char_wrap: bool,
}

#[derive(Clone, Debug, PartialEq)]
pub struct BtnVm {
    pub x: i64,
    pub y: i64,
    pub w: i64,
    pub h: i64,
    pub text: String,
    pub color: String,
    pub text_color: String,
    pub enabled: bool,
}

/// An ON/OFF switch: the track fills the box, the knob is a square of the box height.
/// `action` is the click label a tap sends (the toggle row of the state); empty = no row, no tap.
#[derive(Clone, Debug, PartialEq)]
pub struct SwVm {
    pub x: i64,
    pub y: i64,
    pub w: i64,
    pub h: i64,
    pub on: bool,
    pub track: String,
    pub track_on: String,
    pub knob: String,
    pub action: String,
}

/// A single-line text area: the text typed so far, centred in its box. `spacing` is the letter
/// space in px; a masked area (a PIN) holds one mask character per character typed.
#[derive(Clone, Debug, PartialEq)]
pub struct TaVm {
    pub x: i64,
    pub y: i64,
    pub w: i64,
    pub h: i64,
    pub text: String,
    pub size: i64,
    pub color: String,
    pub spacing: i64,
    /// the entry is masked (a PIN): the text is mask characters, never what was typed
    pub masked: bool,
}

/// One key of a button map (keypad). `key` is what a tap sends, as the harness names it
/// (a digit, or the LVGL symbol of OK / backspace); `text` is what is drawn on the key.
/// A blank cell has both empty and takes no tap.
#[derive(Clone, Debug, PartialEq)]
pub struct KeyVm {
    pub x: i64,
    pub y: i64,
    pub w: i64,
    pub h: i64,
    pub key: String,
    pub text: String,
    pub size: i64,
    pub color: String,
    pub text_color: String,
    /// a key a finger can press. One the screen shows inactive (lv.btnm `CTRL.INACTIVE`, the
    /// Next word and Done of the recovery keyboard until the phrase allows them) is drawn
    /// faded, takes the tap that lands on it and does nothing with it: nothing under it is
    /// reached, and no action that names it is taken
    pub enabled: bool,
}

#[derive(Clone, Debug, PartialEq)]
pub struct QrVm {
    pub x: i64,
    pub y: i64,
    pub w: i64,
    pub h: i64,
    /// the payload of the row with what the model holds filled in
    pub payload: Vec<u8>,
    /// the payload where it is text; what is not text is its lowercase hex, as the legacy
    /// shows the compact SeedQR under its code (`hexlify(qr_msg)`, src/keystore/ram.py:392)
    pub text: String,
    /// modules per side; `modules` is the code row-major, true = dark
    pub n: usize,
    pub modules: Vec<bool>,
    /// the card (box) and the dark modules, and the radius of the card
    pub card: String,
    pub module: String,
    pub radius: i64,
    /// the square the code fills (quiet zone included), whole modules like lvgl: `zoom` px per module
    pub zoom: i64,
    pub quiet: i64,
    pub mx: i64,
    pub my: i64,
    pub ms: i64,
    /// The space left around every dark module, in pixels, when the screen's "Toggle
    /// transcribe" sets it (`qr.spacing`, src/gui/components/qrcode.py:67-72: the border of
    /// the code grows to 3 px and back, and the modules stand apart as a grid); 0 otherwise.
    pub spacing: i64,
}

/// A spinner arc (lv.arc, progress.py:17-21): a ring in its box with a 30 degree
/// segment, the first frame of the legacy animation (angles 0 to 30). `width` is the
/// thickness of the ring; `track` is the ring, `color` the segment.
#[derive(Clone, Debug, PartialEq)]
pub struct ArcVm {
    pub x: i64,
    pub y: i64,
    pub w: i64,
    pub h: i64,
    pub width: i64,
    pub color: String,
    pub track: String,
}

/// A message box (lv.mbox, mnemonic.py:378-387): a panel of the box's width holding its
/// text; `overlay` is the opacity in percent of the dark screen behind it. The buttons
/// the box adds come after it in `buttons`, in a row under the text.
#[derive(Clone, Debug, PartialEq)]
pub struct MboxVm {
    pub x: i64,
    pub y: i64,
    pub w: i64,
    pub h: i64,
    pub text: String,
    pub size: i64,
    pub color: String,
    pub panel: String,
    pub radius: i64,
    pub overlay: i64,
}

/// A hold on a button of the screen, by which the panel confirms what the button signs
/// (#535: the Confirm button of `tx.confirm` and `prompt.signmessage`). `button` is its rank
/// in `buttons`. `done` is how far the hold is, of [`HELD`]: the panel lights as many of its
/// ten blocks across the top of the screen as the hold is far in tenths (#540: not on the
/// button, where the finger holding it would hide them). `words` is what the button reads in place of its
/// text after a short tap; `None` while a finger holds it.
///
/// The builder never sets a hold: the spec knows no finger. The device does, while one is on
/// the panel (`specte_device::Session`), and a screen built again has none.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct HoldVm {
    pub button: usize,
    pub done: u32,
    pub words: Option<&'static str>,
}

/// How far a hold is when it is whole ([`HoldVm::done`]).
pub const HELD: u32 = 1000;

#[derive(Clone, Debug, PartialEq)]
pub struct ScreenWidgets {
    pub template: String,
    pub labels: Vec<Lbl>,
    pub buttons: Vec<BtnVm>,
    pub switches: Vec<SwVm>,
    pub areas: Vec<TaVm>,
    pub keys: Vec<KeyVm>,
    pub qrs: Vec<QrVm>,
    pub arcs: Vec<ArcVm>,
    pub mboxes: Vec<MboxVm>,
    /// the pages of the screen (lines more than a box holds): every row of each, and the
    /// rows on the screen
    pub pages: Vec<PageVm>,
    pub background: String,
    pub topbar: String,
    /// a hold on one of the buttons, or the words a short tap left on it ([`HoldVm`]);
    /// `None` from the builder
    pub hold: Option<HoldVm>,
}

/// What [`widget_trace`] says of one widget of a template: the reading `port/rendered.json`
/// is made of (the test `rendered` of `specte-render` writes it, the tools read it).
#[derive(Clone, Debug, PartialEq)]
pub struct WidgetTrace {
    /// the widget's rank in its template; [`usize::MAX`] for a row a menu draws of itself
    pub index: usize,
    pub kind: String,
    pub role: String,
    /// an arm of the builder draws it
    pub handled: bool,
    /// for a label: the builder gives it its text now
    pub text: bool,
}

/// The type and the role a widget of a template names, for the trace (nothing is allocated).
fn kind_of(w: &J) -> &str {
    w["type"].as_str().unwrap_or("")
}

fn role_of(w: &J) -> &str {
    w["role"].as_str().unwrap_or("")
}

/// One entry of the trace, when a trace is asked for.
fn trace_entry(
    trace: &mut Option<&mut Vec<WidgetTrace>>,
    index: usize,
    kind: &str,
    role: &str,
    handled: bool,
    text: bool,
) {
    if let Some(trace) = trace.as_deref_mut() {
        trace.push(WidgetTrace {
            index,
            kind: kind.to_string(),
            role: role.to_string(),
            handled,
            text,
        });
    }
}

fn jstr(v: &J, key: &str) -> String {
    v[key].as_str().unwrap_or("").to_string()
}

fn jint(v: &J, key: &str, default: i64) -> i64 {
    v[key].as_i64().unwrap_or(default)
}

/// Where a box of a button stands on the screen: its row, its column, then the box as the
/// template met it, so that two boxes on one row are told apart by their column and two on
/// one spot by their creation.
type Place = (i64, i64, usize);

/// The box that stands k-th on the screen among `places`, met in another order: top to
/// bottom, then left to right. `None` where fewer than `k` + 1 boxes are there.
fn kth_place(places: &[Place], k: usize) -> Option<usize> {
    // the place of a box is counted among the boxes, not sorted: a screen has a handful of
    // them, and the sort of the standard library cost 8,640 bytes of the firmware
    places
        .iter()
        .position(|place| places.iter().filter(|other| other < &place).count() == k)
        .map(|at| places[at].2)
}

/// The states that show a table their screen marks optional: the table of screens says of
/// such a widget that it is not on every state of the screen, and the compiled spec keeps
/// that it is optional, not where it is. The backup app of the legacy puts a table of the
/// mnemonic 30 under the message of its prompt (`MnemonicTable(scr)`,
/// src/apps/backup.py:27-28), on the state `prompt.backup` and nowhere else.
const OPTIONAL_TABLE_ON: [&str; 1] = ["prompt.backup"];

fn shows_word_table(spec: &Spec, state: &str) -> bool {
    let Some(tpl) = spec.states.get(state).and_then(|st| st.screen.as_deref()) else {
        return false;
    };
    let Some(widgets) = spec
        .templates
        .get(tpl)
        .and_then(|t| t["widgets"].as_array())
    else {
        return false;
    };
    widgets.iter().any(|w| {
        w["type"].as_str() == Some("table")
            && (w["optional"].as_bool() != Some(true) || OPTIONAL_TABLE_ON.contains(&state))
    })
}

/// The states whose page lists the lines a request read: the confirmation of a
/// transaction, where the TransactionScreen of the legacy fills its pages with what the
/// wallet read (transaction.py:32-37, 56-99). A prompt has a page as well, and it holds the
/// message of the prompt and nothing else (prompt.py:16-18): the lines of the request that
/// is open stand in a variable the whole request long, and were drawn over the message of
/// the prompt that asks about an input of an unknown wallet.
pub(crate) const LINES_ON: [&str; 1] = ["tx.confirm"];

/// The buffer the text typed on a screen fills: the one the theme names for the text area of
/// the template (the PIN, the account number); where it names none, the variable the `text`
/// row of the state fills, which is what is typed on an input screen (#68); and the one
/// variable of the numeric screens where the state has no such row.
fn entry_buffer(theme: &J, tpl: &str, model: &Model, state: &str) -> String {
    theme["layout"]["text_areas"][tpl]["buffer"]
        .as_str()
        .map(str::to_string)
        .or_else(|| model.text_row_buffer(state))
        .unwrap_or_else(|| "account_input".to_string())
}

pub fn snapshot_widgets(spec: &Spec, model: &Model, snap: &Snapshot) -> ScreenWidgets {
    let shown = model.words_shown(&snap.state);
    widgets_of(spec, model, snap, &shown, &mut None)
}

/// The page that is up on the screen, as [`snapshot_widgets`] draws it: for what asks of the
/// page alone (a scroll, a confirmation). The wallet is asked for nothing here.
pub fn page_of(spec: &Spec, model: &Model, snap: &Snapshot) -> Option<PageVm> {
    widgets_of(spec, model, snap, &[], &mut None)
        .pages
        .into_iter()
        .next()
}

/// The view model of the screen, as [`snapshot_widgets`] builds it, and what the builder
/// decided for every widget of the template it met ([`WidgetTrace`]). A widget of the template
/// that no entry names is one no state reaches (a menu draws its own rows).
pub fn widget_trace(
    spec: &Spec,
    model: &Model,
    snap: &Snapshot,
) -> (ScreenWidgets, Vec<WidgetTrace>) {
    let mut entries = Vec::new();
    let mut trace = Some(&mut entries);
    let shown = model.words_shown(&snap.state);
    let vm = widgets_of(spec, model, snap, &shown, &mut trace);
    (vm, entries)
}

fn widgets_of(
    spec: &Spec,
    model: &Model,
    snap: &Snapshot,
    words_shown: &[String],
    trace: &mut Option<&mut Vec<WidgetTrace>>,
) -> ScreenWidgets {
    let theme = &spec.theme;
    let colors = &theme["colors"];
    let layout = &theme["layout"];
    let s = |v: &J, k: &str| jstr(v, k);
    let background = s(colors, "background");
    let net = model.str_var("network");
    let topbar = theme["network_names"]
        .get(&net)
        .or(theme["network_colors"].get(&net))
        .and_then(|c| c.as_str())
        .unwrap_or("#000000")
        .to_string();
    let mut out = ScreenWidgets {
        template: snap.template.clone(),
        labels: vec![],
        buttons: vec![],
        switches: vec![],
        areas: vec![],
        keys: vec![],
        qrs: vec![],
        arcs: vec![],
        mboxes: vec![],
        pages: vec![],
        background,
        topbar,
        hold: None,
    };
    let px_of = |font: &str| jint(&theme["fonts"][font], "px", 22);
    let style_of = |name: &str| -> (i64, String, bool) {
        let st = &theme["styles"][name];
        (
            px_of(st["font"].as_str().unwrap_or("roboto_22")),
            s(st, "color"),
            st["align"].as_str() == Some("center"),
        )
    };
    // the theme font whose line height fills a box of this height (a 31 px text area is roboto_28);
    // no font fits: the generic text size
    let font_filling = |h: i64| {
        theme["fonts"]
            .as_object()
            .and_then(|fs| fs.iter().find(|(_, f)| jint(f, "line_height", 0) == h))
            .map(|(name, _)| px_of(name))
            .unwrap_or_else(|| style_of("body").0)
    };
    let st = match spec.states.get(&snap.state) {
        Some(st) => st,
        None => return out,
    };
    let push_label = |out: &mut ScreenWidgets,
                      x: i64,
                      y: i64,
                      w: i64,
                      h: i64,
                      text: &str,
                      style: &str,
                      wrap: bool| {
        let (size, color, center) = style_of(style);
        let text = plain_lines(text);
        let char_wrap = wrap && !text.chars().any(char::is_whitespace);
        out.labels.push(Lbl {
            x,
            y,
            w,
            h,
            text,
            size,
            color,
            center,
            wrap,
            char_wrap,
            opacity: 100,
        });
    };
    if let Some(mid) = &st.menu {
        let menu = &spec.menus[mid];
        let pad = jint(layout, "padding", 20);
        let bh = jint(layout, "button_height", 70);
        let pitch = jint(layout, "button_row_pitch", 85);
        let width = jint(&theme["display"], "width", 480) - 2 * pad;
        let mut y = jint(layout, "menu_first_y", 60);
        // The rows stand in the page of the menu, and the page cuts what runs past it, as the
        // legacy's `lv.page` does: the page ends a padding above the bottom of the screen
        // (`h = 800 - y - 20`, src/gui/screens/menu.py:19), and a padding above a Back button
        // that is pinned (`set_height(h - 100)`, menu.py:54; the button at 700,
        // src/gui/common.py:140). A row is drawn inside the page alone: cut at its bottom, and
        // not at all below it, where the legacy reaches it by scrolling the page (specte-rs
        // #608: the last row of a long menu was drawn whole under the Back button). The boxes
        // are the template's (`page` and `back` of `menu`, spec/screens.json).
        let menu_widgets = spec
            .templates
            .get("menu")
            .and_then(|t| t["widgets"].as_array())
            .cloned()
            .unwrap_or_default();
        let box_of = |role: &str, default: [i64; 4]| -> [i64; 4] {
            let found: Vec<i64> = menu_widgets
                .iter()
                .find(|w| w["role"].as_str() == Some(role))
                .and_then(|w| w["box"].as_array())
                .map(|b| b.iter().filter_map(|v| v.as_i64()).collect())
                .unwrap_or_default();
            match found.try_into() {
                Ok(b) => b,
                Err(_) => default,
            }
        };
        let back_box = box_of("back", [pad, 700, width, bh]);
        let page_bottom = if menu.back.is_some() {
            back_box[1] - pad
        } else {
            let page = box_of("page", [0, y, 480, 720]);
            page[1] + page[3]
        };
        if !snap.title.is_empty() {
            trace_entry(trace, usize::MAX, "label", "title", true, true);
            push_label(
                &mut out,
                pad,
                20,
                width,
                31,
                snap.title.as_str(),
                "title",
                false,
            );
        }
        if let Some(n) = st
            .note
            .as_ref()
            .filter(|n| !n.is_empty())
            .or(menu.note.as_ref())
        {
            trace_entry(trace, usize::MAX, "label", "note", true, true);
            push_label(
                &mut out,
                pad,
                56,
                width,
                18,
                &template(n, &model.vars, spec),
                "hint",
                false,
            );
        }
        let button_color = s(colors, "button");
        let text_button = s(colors, "text_button");
        for row in model.menu_rows(spec, menu) {
            match row {
                MenuRow::Section(text) => {
                    trace_entry(trace, usize::MAX, "label", "section", true, true);
                    push_label(&mut out, pad, y + 10, width, 18, &text, "hint", false);
                    y += jint(layout, "section_title_pitch", 45);
                }
                MenuRow::Button(button) => {
                    // the part of the row inside the page; a row below the page draws nothing
                    let h = bh.min(page_bottom - y);
                    if h > 0 {
                        trace_entry(trace, usize::MAX, "btn", "item", true, true);
                        out.buttons.push(BtnVm {
                            x: pad,
                            y,
                            w: width,
                            h,
                            text: plain(&button.text),
                            color: button_color.clone(),
                            text_color: text_button.clone(),
                            enabled: true,
                        });
                    }
                    y += pitch;
                }
                MenuRow::Spacer => {
                    y += jint(layout, "menu_spacer", 40);
                }
            }
        }
        if menu.back.is_some() {
            let text = plain(
                menu.back
                    .as_ref()
                    .and_then(|b| b.get("label"))
                    .and_then(|l| l.as_str())
                    .unwrap_or("\u{F053} Back"),
            );
            trace_entry(trace, usize::MAX, "btn", "back", true, true);
            let [x, y, w, h] = back_box;
            out.buttons.push(BtnVm {
                x,
                y,
                w,
                h,
                text,
                color: button_color,
                text_color: text_button,
                enabled: true,
            });
        }
        return out;
    }
    let Some(tpl) = &st.screen else { return out };
    let widgets = spec
        .templates
        .get(tpl)
        .map(|t| t["widgets"].as_array().cloned().unwrap_or_default())
        .unwrap_or_default();
    let pad = jint(layout, "padding", 20);
    let width = jint(&theme["display"], "width", 480) - 2 * pad;
    let box_of = |w: &J| -> [i64; 4] {
        let b = w["box"]
            .as_array()
            .map(|a| {
                a.iter()
                    .map(|v| v.as_i64().unwrap_or(0))
                    .collect::<Vec<_>>()
            })
            .unwrap_or_default();
        [
            b.first().copied().unwrap_or(pad),
            b.get(1).copied().unwrap_or(0),
            b.get(2).copied().unwrap_or(width),
            b.get(3).copied().unwrap_or(0),
        ]
    };
    let button_color = s(colors, "button");
    let text_button = s(colors, "text_button");
    // toggle rows of the state (a `toggle` action, or a click on "toggle"): a switch is ON while
    // the variables its row sets already hold that value, and a tap repeats the row's action
    let toggles: Vec<&Transition> = spec
        .transitions
        .iter()
        .filter(|t| {
            t.from == snap.state
                && matches!(t.do_.as_deref(), Some("toggle") | Some("click"))
                && (t.do_.as_deref() == Some("toggle") || t.arg.as_deref() == Some("toggle"))
        })
        .collect();
    let switch_is_on = |t: Option<&Transition>| -> bool {
        t.filter(|t| !t.set.is_empty())
            .map(|t| {
                t.set.iter().all(|op| {
                    op["op"].as_str() == Some("set")
                        && model
                            .vars
                            .get(op["key"].as_str().unwrap_or(""))
                            .map(|v| *v == Var::from_json(&op["value"]))
                            .unwrap_or(false)
                })
            })
            .unwrap_or(false)
    };
    let toggle_action = |t: Option<&Transition>| -> String {
        t.map(|t| {
            if t.do_.as_deref() == Some("click") {
                t.arg.clone().unwrap_or_default()
            } else {
                "toggle".into()
            }
        })
        .unwrap_or_default()
    };
    // The rows that turn a switch a caption names: clicks on that caption (`layout.switches`
    // says which caption stands beside which switch of the template), one row to turn it and
    // one to turn it back, each behind its guard. A row whose guard holds now is open. A row
    // that would set its variable to false is open only while the switch is on, and one that
    // would set it to true only while it is off: so the open rows say where the switch stands,
    // and a tap sends the caption. A switch the screen marks optional is drawn only while a
    // row is open for it: the legacy draws the switch of SLIP-132 alone where the path has a
    // form (src/apps/xpubs/screens.py:38-44)
    let clicks_on = |caption: &str| -> Vec<&Transition> {
        spec.transitions
            .iter()
            .filter(|t| {
                t.from == snap.state
                    && t.do_.as_deref() == Some("click")
                    && t.arg.as_deref() == Some(caption)
            })
            .collect()
    };
    let open = |t: &Transition| {
        t.when
            .as_ref()
            .map(|w| eval(w, &model.vars, &BTreeMap::new()))
            .unwrap_or(true)
    };
    let turns_off = |t: &Transition| {
        t.set
            .iter()
            .any(|op| op["op"] == "set" && op["value"] == false)
    };
    let controls: Vec<(&Transition, String)> = spec
        .transitions
        .iter()
        .filter(|t| t.from == snap.state && t.do_ == Some("toggle".into()))
        .map(|t| {
            (
                t,
                template(t.arg.as_deref().unwrap_or(""), &model.vars, spec),
            )
        })
        .collect();
    // The rows a text takes at a font size of the theme, in a width: its lines one under
    // the other (a label of the legacy breaks its line at a newline), a long one broken as
    // a page breaks its lines.
    let rows_of = |text: &str, size: i64, width: i64| {
        page_rows(
            &text.split('\n').map(String::from).collect::<Vec<_>>(),
            (width / char_px(size)).max(1) as usize,
        )
        .len() as i64
    };
    let switch_on = s(colors, "success");
    let knob = s(colors, "text");
    // the label and the hint of a control are the ones the state lists for it
    // (`add_label(control["label"])`, `add_label(control.get("hint", ""), ...)`,
    // src/gui/screens/settings.py:17-23); the argument of the toggle stands in only
    // where the state lists no control at this rank
    let control_text = |field: &str, i: usize, argued: &str| {
        spec.states
            .get(&snap.state)
            .and_then(|st| st.controls.get(i))
            .map(|control| {
                control
                    .get(field)
                    .and_then(J::as_str)
                    .map(|text| template(text, &model.vars, spec))
                    .unwrap_or_default()
            })
            .unwrap_or_else(|| argued.to_string())
    };
    // The controls one under the other, as the legacy places them (settings.py:17-31):
    // the label of the first where the template puts the row of the labels; the hint of
    // a control 30 px under its label, wrapped in the width of the row and as high as the
    // lines it takes (a label of the legacy breaks its line at the width and grows with
    // it, common.py:132-133), with 2 px between two lines and one line without a text;
    // the switch 10 px under the hint, as tall as the hint is;
    // and the next control 80 px under the top of the label "OFF ... ON" the legacy
    // centres on the switch, which stands 3 px under the top of the switch with the
    // fonts of the theme (24 in a switch of 30 in the port; the legacy's switch is 33
    // high and its label 4 px under its top). The template keeps no pitch: neither does
    // the legacy. Where the column starts is the template's: the legacy's screen starts
    // it at 91, under a page that begins at the bottom of the title, and lowers it by the
    // height of a note: `DIV.page-of-a-prompt-nine-px-lower`
    // and `DIV.a-note-does-not-move-the-controls`.
    // (For each control: where its label stands from the first, and the height of its
    // hint.)
    let control_row = |role: &str| {
        widgets
            .iter()
            .find(|w| w["repeat"].as_str() == Some("controls") && role_of(w) == role)
            .map(box_of)
    };
    let first_label = control_row("control_label").map_or(100, |[_, y, _, _]| y);
    let (hint_px, hint_width) = match control_row("control_hint") {
        Some([_, _, ww, _]) => (style_of("hint").0, ww),
        None => (style_of("hint").0, 440),
    };
    let hint_line = jint(
        &theme["fonts"][theme["styles"]["hint"]["font"]
            .as_str()
            .unwrap_or("roboto_16")],
        "line_height",
        18,
    );
    // The height of the label of a hint is the legacy's: a line of its font, 18, and 2 px
    // more between two lines (`text.line_space` of a label's style in the legacy; the
    // theme of the port carries no such field, `DIV.label-lines-without-the-space-between`),
    // and one line for a label with no text, which LVGL keeps as high as a line. Measured
    // on the oracle (2026-12-30): an empty hint 18, one line 18, three lines 58.
    const LINE_SPACE: i64 = 2;
    let hint_height = |hint: &str| {
        let rows = if hint.is_empty() {
            1
        } else {
            rows_of(&plain_lines(hint), hint_px, hint_width).max(1)
        };
        rows * hint_line + (rows - 1) * LINE_SPACE
    };
    // the box of the switch, on which the label over it is centred as the legacy centres
    // the box of the label on the box of the switch (`lbl.align(switch, lv.ALIGN.CENTER,
    // 0, 0)`, settings.py:27): read, not 3 and 440 written again
    let switch_box: Option<[i64; 4]> = widgets
        .iter()
        .find(|w| w["type"].as_str() == Some("sw") && w["repeat"].as_str() == Some("controls"))
        .map(box_of);
    let places: Vec<(i64, i64)> = {
        let mut places = Vec::with_capacity(controls.len());
        let mut at = 0;
        for (i, (_, text)) in controls.iter().enumerate() {
            let hint = hint_height(&control_text("hint", i, text));
            places.push((at, hint));
            // the 3 is the label over the switch under its top, which the label's rule reads
            // as (sh - h) / 2: the same while the switch is 30 high, as the templates of the
            // tree have it; with the legacy's 33 (the open row asks for it) the label would
            // stand 4 under the top and the next control 79 under the label, not 80
            at += 30 + hint + 10 + 3 + 80;
        }
        places
    };
    for (wi, w) in widgets
        .iter()
        .enumerate()
        .filter(|(_, w)| w["repeat"].as_str() == Some("controls"))
    {
        trace_entry(
            trace,
            wi,
            kind_of(w),
            role_of(w),
            true,
            !controls.is_empty(),
        );
        let [x, _, ww, h] = box_of(w);
        for (i, (row, text)) in controls.iter().enumerate() {
            let (at, hint) = places[i];
            let switch_top = first_label + at + 30 + hint + 10;
            match s(w, "type").as_str() {
                // the label over the switch of the control, centred on it
                // (`lbl.align(switch, lv.ALIGN.CENTER, 0, 0)`, settings.py:27): 24 px in a
                // switch of 30, 3 px under its top; its text as the template writes it, the
                // run of spaces included, which folds no label of the port: the run of
                // spaces keeps OFF left of the switch and ON right of it
                "label" if role_of(w) == "switch_label" => {
                    let (size, color, _) = style_of(w["style"].as_str().unwrap_or("body"));
                    let [sx, _, sw, sh] = switch_box.unwrap_or([x, switch_top, 100, 30]);
                    out.labels.push(Lbl {
                        x: sx + sw / 2 - ww / 2,
                        y: switch_top + (sh - h) / 2,
                        w: ww,
                        h,
                        text: without_markup(w["text"].as_str().unwrap_or("")),
                        size,
                        color,
                        center: true,
                        wrap: false,
                        char_wrap: false,
                        opacity: 100,
                    });
                }
                "label" => {
                    let is_hint = role_of(w) == "control_hint";
                    let field = if is_hint { "hint" } else { "label" };
                    let text = control_text(field, i, text);
                    let (y, h) = if is_hint {
                        (first_label + at + 30, hint)
                    } else {
                        (first_label + at, h)
                    };
                    // a control without a hint makes an empty label on the legacy: nothing
                    // is drawn in the row, and the label is not repeated in it
                    if !text.is_empty() {
                        push_label(
                            &mut out,
                            x,
                            y,
                            ww,
                            h,
                            &text,
                            w["style"].as_str().unwrap_or("body"),
                            is_hint,
                        )
                    }
                }
                "sw" => out.switches.push(SwVm {
                    x,
                    y: switch_top,
                    w: ww,
                    h: h.max(30),
                    on: switch_is_on(Some(row)),
                    action: toggle_action(Some(row)),
                    track: button_color.clone(),
                    track_on: switch_on.clone(),
                    knob: knob.clone(),
                }),
                _ => {}
            }
        }
    }
    // table: the mnemonic word table (index | word pairs over 12 rows), its words from `Model::words_shown`
    let table_cols: Vec<i64> = layout["table_col_widths"]
        .as_array()
        .map(|a| a.iter().map(|v| v.as_i64().unwrap_or(0)).collect())
        .unwrap_or_else(|| vec![40, 180, 40, 180]);
    let table_rows = jint(layout, "table_rows", 12).max(1);
    let index_opacity = jint(colors, "table_index_opacity", 100);
    let words: Vec<&str> = words_shown.iter().map(String::as_str).collect();
    let push_cell =
        |out: &mut ScreenWidgets, x: i64, y: i64, w: i64, h: i64, text: &str, opacity: i64| {
            let (size, color, center) = style_of("body");
            out.labels.push(Lbl {
                x,
                y,
                w,
                h,
                text: plain(text),
                size,
                color,
                center,
                wrap: false,
                char_wrap: false,
                opacity,
            });
        };
    // a template without the network colour bar (PinScreen.network = None) draws it in the background colour
    if layout["no_topbar"]
        .as_array()
        .map(|a| a.iter().any(|t| t.as_str() == Some(tpl.as_str())))
        .unwrap_or(false)
    {
        out.topbar = out.background.clone();
    }
    // the device of the model: it derives nothing, so the test vectors of the spec stand in under
    // their names for what the key would give (the fingerprint, the one xpub it holds); `origin` is
    // the descriptor origin of the derivation the user chose: fingerprint/path without its leading m/
    let mut device = model.vars.clone();
    for (k, v) in &spec.test_mnemonic {
        if let Some(text) = v.as_str() {
            device
                .entry(k.clone())
                .or_insert_with(|| Var::Str(text.to_string()));
        }
    }
    let derivation = template(&model.str_var("derivation"), &model.vars, spec);
    if !derivation.is_empty() {
        let fingerprint = device
            .get("fingerprint")
            .map(|v| v.as_str())
            .unwrap_or_default();
        device.insert(
            "origin".into(),
            Var::Str(format!(
                "{}/{}",
                fingerprint,
                derivation.trim_start_matches("m/")
            )),
        );
    }
    let qr_row = &layout["qrs"][tpl.as_str()];
    // the switch rows at their rank, and the label row right before one that names its caption
    // (layout.switches carries the fields of the row the compiled spec drops)
    let plain_row = |w: &J| {
        w["type"].as_str() == Some("label")
            && !matches!(s(w, "role").as_str(), "title" | "note" | "message")
    };
    let switch_meta = |w: &J| {
        layout["switches"]
            .get(tpl.as_str())
            .and_then(|t| t.get(s(w, "role").as_str()))
            .cloned()
    };
    let switch_ranks: Vec<usize> = widgets
        .iter()
        .enumerate()
        .filter(|(_, w)| w["repeat"].as_str() != Some("controls") && w["type"] == "sw")
        .map(|(i, _)| i)
        .collect();
    let caption_rows: Vec<usize> = switch_ranks
        .iter()
        .copied()
        .filter(|&i| {
            i > 0
                && plain_row(&widgets[i - 1])
                && !s(&switch_meta(&widgets[i]).unwrap_or(J::Null), "label").is_empty()
        })
        .map(|i| i - 1)
        .collect();
    // the buttons a message box adds: (x, y, width, button height, buttons placed so far)
    let mut mbox_row: Option<[i64; 5]> = None;
    // for every box of a button, whether the screen marks it optional (see how the buttons
    // of the state take the boxes, after the loop)
    let mut optional_box: Vec<bool> = Vec::new();
    // A title says more lines than its box holds, and grows, as the label of the legacy
    // does (lv.label keeps its width in LONG.BREAK and grows with its text,
    // common.py:131-134). The legacy lays a screen out from its title: what the template
    // puts between the box of the title and the top of a page follows that top, and the
    // page is shorter by the growth, so that it still ends where the template puts it
    // (TransactionScreen: `self.page.set_pos(0, lbl.get_y()+20)`, `set_size(480,
    // 800-130-lbl.get_y())`, transaction.py:32-33; Prompt: `self.page.align(self.title,
    // OUT_BOTTOM_MID)`, prompt.py:17). What stands elsewhere (the buttons, a warning
    // over them) stays. Nothing of this where the template has no page: there the title
    // keeps its box. (The bottom of the title's box, its rows, its growth, the page's top.)
    let page_top = widgets
        .iter()
        .filter(|w| s(w, "type") == "page")
        .map(|w| box_of(w)[1])
        .min();
    let title_rows = widgets
        .iter()
        .find(|w| s(w, "type") == "label" && s(w, "role") == "title" && !snap.title.is_empty())
        .filter(|_| page_top.is_some())
        .map(|w| {
            let style = &s(w, "style");
            let (size, _, _) = style_of(style);
            let font = &theme["fonts"][theme["styles"][style]["font"]
                .as_str()
                .unwrap_or("roboto_22")];
            let [_, ty, tw, th] = box_of(w);
            let box_h = th.max(31);
            let rows = rows_of(&plain_lines(&snap.title), size, tw);
            (
                ty + box_h,
                rows,
                (rows * jint(font, "line_height", size) - box_h).max(0),
                page_top,
            )
        });
    let lowered = |y: i64| match title_rows {
        Some((bottom, _, grown, Some(top))) if grown > 0 && y >= bottom && y <= top => y + grown,
        _ => y,
    };
    // The screens of a code with a note: the code and its message follow the note by its
    // height and the 5 px under it. QRAlert aligns the code to the top of its page
    // (qralert.py:22) and the message under the code (:23), and the page of the legacy
    // starts under the note: the code stands at 71 without a note and at 94 with one
    // (measured on the simulator, #198)
    // The frame of the code of a signed transaction on `alert.tx_signed`
    // (`Model::signed_psbt_frame`): the code of the row is its text, and the note of the
    // screen is its note, for the clock of the model as it stands. No frame (nothing was
    // handed to the alert, or the snapshot is of another screen): the note is the state's.
    let frame = model
        .signed_psbt_frame()
        .filter(|_| snap.state == "alert.tx_signed");
    let note = frame
        .as_ref()
        .map(|f| f.note.as_str())
        .filter(|note| !note.is_empty())
        .unwrap_or(snap.note.as_str());
    let under_note = if matches!(tpl.as_str(), "qr_alert" | "qr_with_sd") && !note.is_empty() {
        jint(
            &theme["fonts"][theme["styles"]["hint"]["font"]
                .as_str()
                .unwrap_or("roboto_mono_16")],
            "line_height",
            18,
        ) + 5
    } else {
        0
    };
    // A row of the template may follow the message (`follows: "message"`): it stands under
    // the message by the height the message took, its `gap` px below it, and the message
    // is as high as the lines its text says. The legacy aligns the warning of a wallet
    // under its address so (`self.warning.align(self.message, lv.ALIGN.OUT_BOTTOM_MID, 0,
    // 15)`, wallets/screens.py:44), and the label of the message is as high as its lines
    // (add_label sets its width alone, common.py:131-134): an address of three lines
    // moves the warning down.
    let message_followed = widgets
        .iter()
        .any(|w| w["follows"].as_str() == Some("message"));
    let mut message_bottom: Option<i64> = None;
    for (wi, w) in widgets
        .iter()
        .enumerate()
        .filter(|(_, w)| w["repeat"].as_str() != Some("controls"))
    {
        // the label before a switch is the caption the arm of the switch draws
        if caption_rows.contains(&wi) {
            trace_entry(trace, wi, kind_of(w), role_of(w), true, true);
            continue;
        }
        let [x, raw_y, ww, h] = box_of(w);
        let follows_note =
            under_note * i64::from(matches!(s(w, "role").as_str(), "qr" | "message"));
        let y = if s(w, "type") == "btn" {
            raw_y
        } else {
            lowered(raw_y) + follows_note
        };
        // a row that follows the message stands under it, `gap` px below the height the
        // message took; no message drawn before it: its box
        let y = match (w["follows"].as_str(), message_bottom) {
            (Some("message"), Some(bottom)) => bottom + jint(w, "gap", 0),
            _ => y,
        };
        // a page under a title that grew is shorter by the growth
        let h = if s(w, "type") == "page" {
            h - (y - raw_y)
        } else {
            h
        };
        match (s(w, "type").as_str(), s(w, "role").as_str()) {
            ("label", "title") => {
                trace_entry(trace, wi, "label", "title", true, !snap.title.is_empty());
                if !snap.title.is_empty() {
                    // the title says its lines one under the other, as the label of the legacy
                    // does; over a page a long line is broken as a page is, and the box of the
                    // title holds what it says
                    let style = &s(w, "style");
                    let (size, color, center) = style_of(style);
                    let text = plain_lines(&snap.title);
                    let (rows, wrap) =
                        title_rows.map_or((1, false), |(_, rows, _, _)| (rows, rows > 1));
                    let font = &theme["fonts"][theme["styles"][style]["font"]
                        .as_str()
                        .unwrap_or("roboto_22")];
                    // a line without a space to break at is broken anywhere
                    let char_wrap = wrap && !text.chars().any(char::is_whitespace);
                    let height = (rows * jint(font, "line_height", size)).max(h.max(31));
                    out.labels.push(Lbl {
                        x,
                        y,
                        w: ww,
                        h: height,
                        text,
                        size,
                        color,
                        center,
                        wrap,
                        char_wrap,
                        opacity: 100,
                    });
                }
            }
            ("label", "note") => {
                trace_entry(trace, wi, "label", "note", true, !note.is_empty());
                if !note.is_empty() {
                    push_label(&mut out, x, y, ww, h.max(18), note, &s(w, "style"), false);
                }
            }
            ("label", "words") => {
                // the words against phishing: one for the empty entry, one more per digit typed,
                // from the secret of the keystore and the PIN typed so far (`Model::auth_words`);
                // none where the keystore holds no secret; the row wraps as the legacy label
                // wraps (LONG.BREAK, src/gui/common.py:132-133), so the word of the whole PIN
                // is not cut on a PIN of six digits and more
                let typed = model.str_var(&entry_buffer(theme, tpl, model, &snap.state));
                let words = model.auth_words(&typed);
                trace_entry(trace, wi, "label", role_of(w), true, words.is_some());
                if let Some(words) = &words {
                    push_label(&mut out, x, y, ww, h, words, &s(w, "style"), true);
                }
            }
            ("label", "message") => {
                // the message of the state, else the text the qr row of the template gives its
                // label, else what the template writes on the row where the device can give it
                // (`Model::row_message`: the address of a wallet in groups of six letters)
                let named = qr_row["message"].as_str().unwrap_or("");
                let text = if !snap.message.is_empty() {
                    snap.message.clone()
                } else if !named.is_empty() {
                    template(named, &device, spec)
                } else {
                    model.row_message(st)
                };
                trace_entry(
                    trace,
                    wi,
                    "label",
                    "message",
                    true,
                    !text.is_empty() && !text.contains("{{"),
                );
                if !text.is_empty() && !text.contains("{{") {
                    // by the lines the text says, one line each where they fit the width
                    // (the address of a wallet: groups of six, four to a line), and the box
                    // of the template is no floor: a label of the legacy is as high as its
                    // lines, one line too (25 px on its simulator, the warning at 518)
                    let style = &s(w, "style");
                    let h = if message_followed {
                        let (size, _, _) = style_of(style);
                        let line_h = jint(
                            &theme["fonts"][theme["styles"][style]["font"]
                                .as_str()
                                .unwrap_or("roboto_22")],
                            "line_height",
                            size,
                        );
                        let lines = plain_lines(&text).lines().count() as i64;
                        lines * line_h
                    } else {
                        h
                    };
                    push_label(&mut out, x, y, ww, h, &text, style, true);
                    message_bottom = Some(y + h);
                }
            }
            ("sw", _) => {
                trace_entry(trace, wi, "sw", role_of(w), true, false);
                // a switch: its state and its tap come from the toggle row of the state at its rank
                // (the first switch takes the first row); with no row it is as its spec row says
                // (`on`, layout.switches) and takes no tap, unless rows turn it by its caption
                // (see `clicks_on`). The label row before it is its caption, running from its
                // box up to the switch
                let rank = switch_ranks.iter().position(|&i| i == wi);
                let row = rank.and_then(|i| toggles.get(i)).copied();
                let meta = switch_meta(w).unwrap_or(J::Null);
                let caption = s(&meta, "label");
                let rows = clicks_on(&caption);
                let by_caption = !caption.is_empty() && !rows.is_empty();
                let mut on =
                    row.is_some() && switch_is_on(row) || meta["on"].as_bool().unwrap_or(false);
                let mut action = toggle_action(row);
                if by_caption {
                    let open_now: Vec<&Transition> =
                        rows.iter().copied().filter(|t| open(t)).collect();
                    if open_now.is_empty() {
                        // no row is open: the switch is not on the screen when the template has it optional
                        if w["optional"].as_bool() == Some(true) {
                            continue;
                        }
                    } else {
                        on = open_now.iter().any(|t| turns_off(t));
                    }
                    action = caption.clone();
                }
                if wi > 0 && caption_rows.contains(&(wi - 1)) {
                    let [cx, cy, cw, ch] = box_of(&widgets[wi - 1]);
                    let (size, color, _) = style_of("body");
                    let text = plain(&caption);
                    out.labels.push(Lbl {
                        x: cx,
                        y: lowered(cy),
                        w: cw.max(x - cx),
                        h: ch,
                        text,
                        size,
                        color,
                        center: false,
                        wrap: false,
                        char_wrap: false,
                        opacity: 100,
                    });
                }
                out.switches.push(SwVm {
                    x,
                    y,
                    w: ww,
                    h: h.max(30),
                    on,
                    action,
                    track: button_color.clone(),
                    track_on: switch_on.clone(),
                    knob: knob.clone(),
                });
            }
            ("table", _) if table_cols.len() >= 2 => {
                trace_entry(trace, wi, "table", role_of(w), true, false);
                if w["optional"].as_bool() == Some(true)
                    && !OPTIONAL_TABLE_ON.contains(&snap.state.as_str())
                {
                    continue;
                }
                let (iw, wd) = (table_cols[0], table_cols[1]);
                let row_h = if h > 0 { h / table_rows } else { 26 };
                for (i, word) in words.iter().enumerate() {
                    let pair = i / table_rows as usize;
                    if pair * 2 + 1 >= table_cols.len() {
                        break;
                    }
                    let cx = x + pair as i64 * (iw + wd);
                    let cy = y + (i % table_rows as usize) as i64 * row_h;
                    push_cell(
                        &mut out,
                        cx,
                        cy,
                        iw,
                        row_h,
                        &(i + 1).to_string(),
                        index_opacity,
                    );
                    push_cell(&mut out, cx + iw, cy, wd, row_h, word, 100);
                }
            }
            ("btn", _) => {
                trace_entry(trace, wi, "btn", role_of(w), true, false);
                // the box of this button, met in the template's order, which is the firmware's
                // order of creation; the buttons of the state take the boxes after the loop, in
                // the order the boxes stand on the screen
                // a state with `with_cancel` shows the optional button beside this one as a pair
                // (theme button_pair_x / button_pair_width) and this one takes the right half:
                // "when with_cancel, Next shrinks to the right half" (PinScreen)
                let mut bx = [x, y, ww, h.max(70)];
                // the "fix" button of the recovery screen stands where the screen offers it:
                // from the bottom middle of its table, by the offset the legacy aligns it with
                // (`self.fix_button.align(self.table, OUT_BOTTOM_MID, x, y)`,
                // src/gui/screens/mnemonic.py:301-307); off the screen otherwise, as its box says
                if s(w, "role") == "fix" {
                    // the offsets are read from the table's own box, as the legacy reads its size
                    // (`self.table.get_width()`, `get_height()`, mnemonic.py:302-303)
                    if let Some(table) = widgets.iter().find(|t| s(t, "type") == "table") {
                        if let Some((dx, dy)) = model.fix_button_offset(&snap.state, box_of(&table))
                        {
                            let [tx, ty, tw, th] = box_of(&table);
                            bx = [tx + tw / 2 + dx - ww / 2, ty + th + dy, ww, h.max(70)];
                        }
                    }
                }
                // the buttons a message box adds take a row under its text, side by side (lv.mbox.add_btns)
                if let Some(row) = &mut mbox_row {
                    bx = [row[0] + row[4] * (row[2] / 2), row[1], row[2] / 2, row[3]];
                    row[4] += 1;
                } else if st.with_cancel
                    && widgets[wi + 1..]
                        .iter()
                        .any(|n| n["type"] == "btn" && n["optional"].as_bool() == Some(true))
                {
                    let xs: Vec<i64> = layout["button_pair_x"]
                        .as_array()
                        .map(|a| a.iter().filter_map(|v| v.as_i64()).collect())
                        .unwrap_or_default();
                    bx = [
                        xs.get(1).copied().unwrap_or(x),
                        y,
                        jint(layout, "button_pair_width", ww),
                        h.max(70),
                    ];
                }
                // a box with a text of its own is filled already
                let own = w["text"]
                    .as_str()
                    .map(plain)
                    .filter(|t| !t.is_empty())
                    .unwrap_or_default();
                // a box the template gives an `enabled_when` can be pressed where the condition
                // holds: the state of a button the legacy sets itself (`set_state`), as the arrow
                // to the left of a wallet's address is inactive on the first address
                // (src/apps/wallets/screens.py:53-54, :99-104). The condition is read with
                // the host flags alone, fewer than the click path holds: one that names a flag
                // the click path computes while it searches (`sd_absent`, `card_data`,
                // `file_exists`) is for no box today; the model does not read `enabled` when
                // it acts, and a box that is not enabled is transparent to a tap (a switch or
                // a key under it gets it), where the inactive button of the legacy takes the
                // press itself (specte-rs #635)
                let enabled = w
                    .get("enabled_when")
                    .filter(|c| !c.is_null())
                    .is_none_or(|c| eval(c, &model.vars, &model.host_flags));
                out.buttons.push(BtnVm {
                    x: bx[0],
                    y: bx[1],
                    w: bx[2],
                    h: bx[3],
                    text: own,
                    color: button_color.clone(),
                    text_color: text_button.clone(),
                    enabled,
                });
                optional_box.push(w["optional"].as_bool() == Some(true));
            }
            ("ta", _) => {
                trace_entry(trace, wi, "ta", role_of(w), true, false);
                // single line text area: the text typed so far, in the buffer the spec names for this
                // template (the account number, the PIN); a masked area draws one mask character per
                // character typed, with the letter space the spec gives it
                let ta = &layout["text_areas"][tpl.as_str()];
                let (_, color, _) = style_of("body");
                let typed = model.str_var(&entry_buffer(theme, tpl, model, &snap.state));
                let text = match ta["mask"].as_str() {
                    Some(mask) => typed.chars().map(|_| mask).collect::<String>(),
                    None => typed,
                };
                let masked = ta["mask"].is_string();
                out.areas.push(TaVm {
                    x,
                    y,
                    w: ww,
                    h,
                    text,
                    size: font_filling(h),
                    color,
                    spacing: jint(ta, "letter_spacing", 0),
                    masked,
                });
            }
            ("btnm", _) => {
                trace_entry(trace, wi, "btnm", role_of(w), true, false);
                // the keyboard of a text screen (`keyboard`): the rows of the map as it stands,
                // each row filling the width of the box with keys of one width and the height cut
                // into as many rows as the map has, as lv.btnm lays a map out; the last key of a
                // row takes what the division left. These are the keys the device's hit test
                // reads: the geometry of a key is the same for the panel and for a finger
                if let Some(map) = model.keyboard_rows(&snap.state, role_of(w)) {
                    let (size, _, _) = style_of("body");
                    let color = s(colors, "button_map_background");
                    let glyphs = &layout["symbol_glyphs"];
                    // the letters of the recovery keyboard draw themselves in upper case, as
                    // its map has them (`keyboard`)
                    let editor = if snap.state == keyboard::RECOVERING {
                        keyboard::Editor {
                            page: keyboard::Page::Letters,
                            upper: true,
                        }
                    } else {
                        model.keyboard
                    };
                    let row_h = h / map.len() as i64;
                    for (r, row) in map.iter().enumerate() {
                        // a row can be empty (no word of the list begins as the word being typed):
                        // it lays out nothing, and divides by nothing
                        let kw = ww / row.len().max(1) as i64;
                        for (c, key) in row.iter().enumerate() {
                            let kx = x + (c as i64) * kw;
                            let kwd = if c + 1 == row.len() { x + ww - kx } else { kw };
                            // a key the theme has a glyph for (the backspace) draws the glyph
                            let text = glyphs
                                .get(key.name.as_str())
                                .and_then(|g| g.as_str())
                                .map(str::to_string)
                                .unwrap_or_else(|| editor.label(&key.name));
                            out.keys.push(KeyVm {
                                x: kx,
                                y: y + (r as i64) * row_h,
                                w: kwd,
                                h: row_h,
                                key: key.name.clone(),
                                text,
                                size,
                                color: color.clone(),
                                text_color: text_button.clone(),
                                enabled: key.enabled,
                            });
                        }
                    }
                }
                // button map: the keys and the column count of this template's keypad (theme layout),
                // the map box split evenly like lv.btnm does: `cols` keys of one width per row
                if let Some(kb) = layout["keypads"].get(tpl.as_str()) {
                    // the keys in the order they stand on the screen for this showing
                    // ([`Model::pad_keys`]); what is said of them is [`Model::keypad_keys`]
                    let rolled = model.pad_keys(&snap.state);
                    let keys: Vec<&str> = rolled.iter().map(String::as_str).collect();
                    let cols = jint(kb, "cols", 1).max(1);
                    let rows = ((keys.len() as i64) + cols - 1) / cols;
                    let (kw, kh) = (ww / cols, h / rows);
                    let (size, _, _) = style_of("body");
                    let color = s(colors, "button_map_background");
                    let glyphs = &layout["symbol_glyphs"];
                    for (i, key) in keys.iter().enumerate() {
                        // a symbol key (no font outside LVGL) draws the standard glyph of the same meaning
                        let text = glyphs
                            .get(key)
                            .and_then(|g| g.as_str())
                            .map(str::to_string)
                            .unwrap_or_else(|| plain(key));
                        out.keys.push(KeyVm {
                            x: x + (i as i64 % cols) * kw,
                            y: y + (i as i64 / cols) * kh,
                            w: kw,
                            h: kh,
                            key: (*key).to_string(),
                            text,
                            size,
                            color: color.clone(),
                            text_color: text_button.clone(),
                            enabled: true,
                        });
                    }
                }
            }
            ("qrcode", _) => {
                trace_entry(trace, wi, "qrcode", role_of(w), true, false);
                // qr code: the payload of the row (layout.qrs of the template; model variables filled in,
                // nothing stripped: the legacy passes "bitcoin:"+address verbatim) as modules, in the card
                // of the box; the code fills the shorter side with whole modules, centred, the quiet zone
                // in the card colour. A row whose payload is bytes the template names in `hex`
                // (layout.qrs) takes them from there, as lowercase hex; a variable nothing holds
                // leaves no code (the placeholder is not encoded). On `alert.tx_signed` with a
                // transaction handed to it the payload is the frame of its code, text
                let text = frame.as_ref().map(|f| f.text.clone()).unwrap_or_else(|| {
                    template(qr_row["text"].as_str().unwrap_or(""), &device, spec)
                });
                let hex = if frame.is_some() {
                    String::new()
                } else {
                    template(qr_row["hex"].as_str().unwrap_or(""), &device, spec)
                };
                let payload: Vec<u8> = if !hex.is_empty() && !hex.contains("{{") {
                    match hex_codec::unhex_lower_only(&hex) {
                        Some(bytes) => bytes,
                        None => return out,
                    }
                } else if text.contains("{{") {
                    return out;
                } else {
                    text.clone().into_bytes()
                };
                let modules = qr::encode(&payload);
                if !modules.is_empty() {
                    let n = modules.len();
                    let quiet = jint(layout, "qr_quiet_zone", 4);
                    let total = n as i64 + 2 * quiet;
                    let zoom = (ww.min(h) / total).max(1);
                    let ms = zoom * total;
                    out.qrs.push(QrVm {
                        x,
                        y,
                        w: ww,
                        h,
                        text: if payload == text.as_bytes() {
                            text
                        } else {
                            hex
                        },
                        payload,
                        n,
                        modules: modules.into_iter().flatten().collect(),
                        card: s(colors, "qr_card"),
                        module: s(colors, "qr_module"),
                        radius: jint(layout, "qr_radius", 10),
                        zoom,
                        quiet,
                        mx: x + (ww - ms) / 2,
                        my: y + (h - ms) / 2,
                        ms,
                        spacing: model.int_var("qr_spacing").max(0),
                    });
                }
            }
            ("arc", _) => {
                trace_entry(trace, wi, "arc", role_of(w), true, false);
                // spinner (lv.arc): the ring in the box and a 30 degree segment of it, the first
                // frame of the legacy animation (progress.py:19-21: angles 0 to 30)
                let d = ww.max(h).max(1);
                out.arcs.push(ArcVm {
                    x: x + (ww - d) / 2,
                    y: y + (h - d) / 2,
                    w: d,
                    h: d,
                    width: jint(layout, "arc_width", 20),
                    color: knob.clone(),
                    track: button_color.clone(),
                });
            }
            ("mbox", _) => {
                trace_entry(trace, wi, "mbox", role_of(w), true, false);
                // message box: the text the theme carries for this template (layout.mboxes: the compiled
                // spec keeps only the box), in a panel of the box's width; a box without a height is
                // centred on the screen like the legacy (mnemonic.py:387). The overlay darkens the
                // screen by half (mnemonic.py:359); the buttons after it take a row under the text
                let meta = &layout["mboxes"][tpl.as_str()];
                let text = if !snap.message.is_empty() {
                    snap.message.clone()
                } else {
                    s(meta, "text")
                };
                let (size, color, _) = style_of("body");
                let line_h = jint(
                    &theme["fonts"][theme["styles"]["body"]["font"]
                        .as_str()
                        .unwrap_or("roboto_22")],
                    "line_height",
                    24,
                );
                let inner = (ww - 2 * pad).max(1);
                let text = text.trim_matches('\n').to_string();
                // a line of the text at this font: about 11 px of width per 20 of size, like the
                // roboto label it stands for; an empty line is a blank line
                let lines: i64 = text
                    .split('\n')
                    .map(|l| {
                        if l.is_empty() {
                            1
                        } else {
                            ((l.chars().count() as i64 * size * 11 / 20) + inner - 1) / inner
                        }
                    })
                    .sum::<i64>();
                let button_h = jint(layout, "button_height", 70);
                let panel_h = lines * line_h + 2 * pad + button_h + pad;
                let top = if h > 0 {
                    y
                } else {
                    jint(&theme["display"], "height", 800) / 2 - panel_h / 2
                };
                mbox_row = Some([x, top + lines * line_h + 2 * pad, ww, button_h, 0]);
                out.mboxes.push(MboxVm {
                    x,
                    y: top,
                    w: ww,
                    h: panel_h,
                    text,
                    size,
                    color,
                    panel: button_color.clone(),
                    radius: jint(layout, "mbox_radius", 10),
                    overlay: 50,
                });
            }
            ("label", _) => {
                let text = model.label_text(spec, w);
                trace_entry(trace, wi, "label", role_of(w), true, text.is_some());
                if let Some(text) = text {
                    push_label(&mut out, x, y, ww, h, &text, &s(w, "style"), false);
                }
            }
            ("page", role) => {
                trace_entry(trace, wi, "page", role, true, false);
                // a page shows the lines the wallet read for the request, the variable of its
                // role (`page lines`, `page2 lines`): every line of it as rows from the top
                // of the box, as many rows as the box holds on the screen, and the rows beyond
                // them reached by scrolling (`page scroll`, `page2 scroll`: the first row on
                // the screen). The details switch (`details`) says which of the two is up
                if !LINES_ON.contains(&snap.state.as_str()) {
                    continue;
                }
                let details = model.vars.get("details") == Some(&Var::Bool(true));
                if details != (role == "page2") {
                    continue;
                }
                let name = if s(w, "style").is_empty() {
                    "body"
                } else {
                    &s(w, "style")
                };
                let (size, color, _) = style_of(name);
                let font = &theme["fonts"][theme["styles"][name]["font"]
                    .as_str()
                    .unwrap_or("roboto_22")];
                let line_h = jint(font, "line_height", 24);
                let scroll = match model.vars.get(&format!("{role} scroll")) {
                    Some(Var::Int(rows)) => *rows,
                    _ => 0,
                };
                if let Some(Var::List(lines)) = model.vars.get(&format!("{role} lines")) {
                    // the page begins under the switch of the details, whose box is taller
                    // than the row it stands in, so that no row runs under it
                    let (raw, y) = (y, out.switches.iter().fold(y, |top, s| top.max(s.y + s.h)));
                    let h = h - (y - raw);
                    // the lines stand in from the edges of the page as the labels of the
                    // legacy do (add_label: x = PADDING, width 480 - 2 * PADDING)
                    let (left, width) = (x + pad, ww - 2 * pad);
                    let rows = page_rows(lines, (width / char_px(size)).max(1) as usize);
                    let shown = (h / line_h).max(0) as usize;
                    out.pages.push(PageVm {
                        x: left,
                        y,
                        w: width,
                        h,
                        first: page_window(rows.len(), shown, scroll),
                        shown,
                        rows,
                        size,
                        line_h,
                        color,
                        warned: s(colors, "warning"),
                        thumb: s(colors, "text_secondary"),
                    });
                }
            }
            _ => trace_entry(trace, wi, kind_of(w), role_of(w), false, false),
        }
    }
    // a row lists its buttons as they stand on the screen, top to bottom then left to right;
    // the boxes were met in the template's order, which is the firmware's order of creation
    // (pin.change.old lists Cancel first where the firmware creates next_button first). The
    // buttons of the state take the boxes in the order the boxes stand; a box left without a
    // text is not drawn. A box the screen marks optional is for a button the state lists
    // besides the others, so it is left out while the state has a button for every box that
    // is not optional: "Close" on a QRAlert without "Toggle transcribe" stands at the bottom,
    // where the legacy puts it (qralert.py:24-26 adds the transcribe button over it).
    let fewer = snap.buttons.len() < out.buttons.len();
    let places: Vec<Place> = out
        .buttons
        .iter()
        .enumerate()
        .zip(&optional_box)
        .filter(|(_, optional)| !(fewer && **optional))
        .map(|((i, b), _)| (b.y, b.x, i))
        .collect();
    let glyphs = &layout["symbol_glyphs"];
    for (k, button) in snap.buttons.iter().enumerate() {
        if let Some(slot) = kth_place(&places, k) {
            // a button whose whole text is an LVGL symbol (the two arrows beside the code of a
            // wallet, src/apps/wallets/screens.py:51-52) draws the glyph the theme gives the
            // symbol, from the table a key of a keypad reads its own (the arm of the keypad
            // above): made plain it is nothing, and its box was left empty and dropped
            // (specte-rs #584). A symbol the theme has no glyph for draws itself. A tap sends
            // the glyph it drew; `find_transition` turns it back into its symbol
            let text = plain(&button.text);
            let text = match button.text.chars().find(|c| is_symbol(*c)) {
                Some(c) if text.is_empty() => {
                    let mut buf = [0u8; 4];
                    let symbol: &str = c.encode_utf8(&mut buf);
                    glyphs
                        .get(symbol)
                        .and_then(|g| g.as_str())
                        .unwrap_or(symbol)
                        .to_string()
                }
                _ => text,
            };
            if !text.is_empty() && out.buttons[slot].text.is_empty() {
                out.buttons[slot].text = text;
            }
        }
    }
    out.buttons.retain(|b| !b.text.is_empty());
    // state buttons without a template box: stacked from the bottom. A button of the state took
    // a box when a box stood for its rank, filled or not: the boxes left with a text are not
    // that count. A button the keyboard of the screen has among its keys is that key, not a
    // button of its own: Back and Done are keys of the keyboard of a text screen
    // (`InputScreen.CHARSET`, src/gui/screens/input.py:59-61), and a box stacked over the
    // keyboard would take every tap meant for its last rows
    let placed = places.len().min(snap.buttons.len());
    let keyboard = model.keyboard_keys(&snap.state).unwrap_or_default();
    for (i, b) in snap.buttons.iter().skip(placed).enumerate() {
        let text = plain(&b.text);
        if !text.is_empty() && !keyboard.iter().any(|key| key == &b.text) {
            out.buttons.push(BtnVm {
                x: pad,
                y: 700 - (i as i64) * 85,
                w: width,
                h: 70,
                text,
                color: button_color.clone(),
                text_color: text_button.clone(),
                enabled: true,
            });
        }
    }
    out
}

#[cfg(test)]
mod tests;
