//! The smartcard of the legacy's keystore: what the model asks of it, and what the legacy
//! shows when it is not there.
//!
//! The legacy has a second keystore beside its flash, `MemoryCard` (src/keystore/memorycard.py):
//! the key lives on a PIN-protected Java Card with the applet `MemoryCardApplet` (AID
//! `B00B5111CB01`), and the device operates only while the card is in. The port has had the
//! screens of that keystore since the spec was compiled (`storage.smartcard` and its prompts
//! and alerts, read from the source: no recording reaches them) and nothing behind them:
//! "Save key to the card" went on to "Your key is stored on the smartcard now." with no card
//! anywhere.
//!
//! Everything the model does to the card goes through [`Smartcard`], as everything it does to
//! the SD card goes through [`crate::Storage`]. The two are not one seam: `AbsentCard` and
//! `MemoryCard` of `storage` are the stand-ins of the SD card, and this seam keeps the name the
//! legacy gives the keystore (`MemoryCard.NAME`, "Smartcard"). The same model runs with no
//! smartcard ([`AbsentSmartcard`]), with the card of a transcript that was recorded
//! ([`RecordedSmartcard`]), and, later, with a backend that speaks to a card.
//!
//! ## What the legacy sends
//!
//! PC/SC, T=1. In the clear, CLA `B0`:
//!
//! | APDU | answer |
//! |---|---|
//! | `00 A4 04 00 06 B00B5111CB01`: select the applet | `9000` |
//! | `B0 B1 00 00`: 32 random bytes (the keystore never calls it) | the bytes, `9000` |
//! | `B0 B2 00 00`: the static public key of the card | 65 bytes `04 x y`, `9000` |
//! | `B0 B3 00 00 <host key 65> <host nonce 32>`: the channel, static-static (never used) | `<card nonce 32> <HMAC 14> <DER signature>` |
//! | `B0 B4 00 00 41 <host key 65>`: the channel, ephemeral-static (the mode of the keystore) | `<card nonce 32> <HMAC 14> <DER signature>` |
//! | `B0 B5 00 00 41 <host key 65>`: the channel, ephemeral-ephemeral (never used) | `<card ephemeral key 65> <HMAC 14> <DER signature>` |
//! | `B0 B6 00 00 <len> <ciphertext> <HMAC 14>`: a secure message | `9000`, and encrypted `<code> <data>` |
//! | `B0 B7 00 00`: close the channel | `9000` |
//!
//! The channel (`SecureChannel`, src/keystore/javacard/applets/securechannel.py): the shared
//! secret is the x coordinate of ECDH(host ephemeral key, static key of the card), then
//! `SHA-256(shared | card nonce)`; four keys `SHA-256(name | secret)` for `host_aes`,
//! `card_aes`, `host_mac` and `card_mac`; AES-256-CBC, the IV a counter of 16 bytes, padding
//! `80 00 …`; `HMAC-SHA256(key, IV | ciphertext)` cut to 14 bytes, over the ciphertext.
//!
//! Inside it the payload is `<CMD> <SUBCMD> <data>`, answered by `<code> <data>`:
//!
//! | CMD SUBCMD | data | answer |
//! |---|---|---|
//! | `00 00` | `ping` | the same, `9000` |
//! | `01 00` | | 32 random bytes |
//! | `03 00` | | attempts left, attempts max, status: `00` no PIN, `01` locked, `02` unlocked, `03` bricked |
//! | `03 01` | `SHA-256(PIN)` | unlocks the card |
//! | `03 02` | | locks it |
//! | `03 03` | `<len> SHA-256(old) <len> SHA-256(new)` | changes the PIN |
//! | `03 04`, `03 05` | `SHA-256(PIN)` | sets the PIN, unsets it |
//! | `05 00` | | the stored data |
//! | `05 01` | the data | stores it, and answers it |
//!
//! The codes of the channel: `0403` wrong length, `0404` unknown command, `0405` unknown
//! subcommand, `0406` not implemented, `0501` locked, `0502` wrong PIN, `0503` no attempts
//! left, `0504` already unlocked, `0505` no PIN set, `0506` PIN already set. The keystore
//! names two of them (`_unlock`, memorycard.py:112-130): a wrong PIN and the wipe after the
//! last one. What the card holds is the entropy of the phrase and, in the encrypted form, its
//! key, as `<tag> <len> <value>` records wrapped once (`serialize_data`, :155-172;
//! `aead_encrypt`, src/helpers.py:70-83).
//!
//! ## What the trait carries, and what not yet
//!
//! The calls the screens of the keystore make: whether a card is in, which card (its
//! fingerprint), what it holds, what it holds from now, the key put on it and taken off it
//! again. The PIN of the card, the channel and the random bytes are not calls of the model
//! yet: no screen reaches them without the keystore being the smartcard's from the boot on,
//! which the port does not do.
//!
//! The key is packed and read the way of the legacy by a card that can (`CardKeystore` of
//! `specte-smartcard`, over `tests/fixtures/card-data-legacy.json`); a stand-in that packs
//! nothing keeps refusing the save on the line that says so, and reads nothing. A delete is
//! whole for every card: it is the empty write of the legacy.

use alloc::format;
use alloc::string::String;
use alloc::vec::Vec;

#[cfg(feature = "std")]
use crate::crypto::{Fallback, FallbackKind};
use crate::{Model, Transition, Var};
use zeroize::Zeroizing;

/// The applet of the legacy on the card.
#[cfg(feature = "std")]
pub const AID: &str = "B00B5111CB01";
/// `SELECT`, as the client sends it (src/keystore/javacard/applets/applet.py:24-25).
#[cfg(feature = "std")]
const SELECT: &str = "00A404";
/// The static public key of the card, in the clear (`GET_PUBKEY`).
#[cfg(feature = "std")]
const GET_PUBKEY: &str = "B0B20000";

/// Why a call on the smartcard did not do what was asked.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum SmartcardError {
    /// No card in the reader: `AppletException("Card is not present")`, applet.py:29.
    Absent,
    /// The card is there and does not answer: `KeyStoreError("Failed to communicate with the
    /// card.")`, memorycard.py:320-322.
    Unreachable,
    /// The applet of the legacy is not on the card: `KeyStoreError("Failed to select the
    /// applet")`, memorycard.py:323-326.
    NoApplet,
    /// The card answered a status word that is not `9000` (`ISOException`, applet.py:33), or
    /// a code of the channel the keystore does not name (`SecureError`,
    /// securechannel.py:195): the word or the code, in hex.
    Refused(String),
    /// The transcript of the card holds no answer for the call.
    Unrecorded,
    /// The card failed in another way; the text says how.
    Failed(String),
    /// `KeyStoreError` with the text: what the keystore of the legacy says about the data
    /// of the card itself, as the save of the SD card says it of a file.
    Keystore(String),
}

impl SmartcardError {
    /// The name of the refusal, as the journal and the tests have it.
    pub fn name(&self) -> &'static str {
        match self {
            SmartcardError::Absent => "absent",
            SmartcardError::Unreachable => "unreachable",
            SmartcardError::NoApplet => "no applet",
            SmartcardError::Refused(_) => "refused",
            SmartcardError::Unrecorded => "not recorded",
            SmartcardError::Failed(_) => "failed",
            SmartcardError::Keystore(_) => "keystore error",
        }
    }

    /// The alert of the legacy for this refusal: the name of its error for the title and
    /// what it says for the message, as `saves` writes the errors of the SD card. An
    /// exception the legacy did not expect is written as unknown, the port's form for it.
    pub fn line(&self) -> String {
        match self {
            SmartcardError::Absent => String::from("Unknown error: Card is not present"),
            SmartcardError::Unreachable => {
                String::from("Keystore error: Failed to communicate with the card.")
            }
            SmartcardError::NoApplet => String::from("Keystore error: Failed to select the applet"),
            SmartcardError::Refused(code) => format!("Unknown error: the card answered {code}"),
            SmartcardError::Unrecorded => String::from(NOT_RECORDED),
            SmartcardError::Failed(text) => format!("Unknown error: {text}"),
            SmartcardError::Keystore(text) => format!("Keystore error: {text}"),
        }
    }
}

/// The message of [`SmartcardError::Unrecorded`].
const NOT_RECORDED: &str =
    "Unknown error: the transcript of the card holds no answer for this call";

/// The smartcard of the keystore, as its screens ask of it. A card that is in connects,
/// selects the applet and opens its channel before it answers, as `check_card` does
/// (src/keystore/memorycard.py:300-332): what fails there is [`SmartcardError::Unreachable`]
/// or [`SmartcardError::NoApplet`].
pub trait Smartcard: Send {
    /// Whether a card is in the reader (`connection.isCardInserted()`).
    fn present(&mut self) -> bool;
    /// The fingerprint the legacy shows for the card: `hexid`, the first four bytes in hex of
    /// `tagged_hash("smartcard/pubkey", <static public key of the card>)`
    /// (memorycard.py:356-358).
    fn fingerprint(&mut self) -> Result<String, SmartcardError>;
    /// What the card holds (`GET_SECRET`), nothing on a card that holds no key.
    fn secret(&mut self) -> Result<Vec<u8>, SmartcardError>;
    /// What the card holds from now (`SET_SECRET`): the whole of `data` and nothing of what
    /// was there. With no data it is the delete of the legacy (memorycard.py:294-298).
    fn save_secret(&mut self, data: &[u8]) -> Result<(), SmartcardError>;
    /// The key of the wallet goes on the card (`save_mnemonic`, memorycard.py:257-265):
    /// the entropy of the words as the records of the legacy, for this device or in the
    /// plain form. `words` gives the phrase when the card asks for it: a card that cannot
    /// save says so first, as `check_card` does. A card that packs nothing refuses, and
    /// nothing is written.
    fn save_key(
        &mut self,
        _words: &mut dyn FnMut() -> Result<String, String>,
        _encrypted: bool,
    ) -> Result<(), SmartcardError> {
        Err(SmartcardError::Failed(String::from(
            "the port makes no data for this save",
        )))
    }
    /// The key that is on the card, as words (`_get_mnemonic`, memorycard.py:279-287): the
    /// records of the legacy read back, the entropy made a phrase again. `Ok(None)` is a
    /// card that reads nothing. A card without a key refuses.
    fn read_key(&mut self) -> Result<Option<String>, SmartcardError> {
        Ok(None)
    }
    /// The answers so far that nothing computed, one line per stand-in (see [`Fallback`]).
    #[cfg(feature = "std")]
    fn fallbacks(&self) -> Vec<Fallback> {
        Vec::new()
    }
}

/// One line of the journal of the stand-ins for a smartcard that is one.
#[cfg(feature = "std")]
#[inline]
fn noted(kind: FallbackKind, asked: &'static str, what: &str) -> Fallback {
    Fallback {
        kind,
        asked,
        what: what.to_string(),
    }
}

/// No card in the reader: what a device without a reader for one answers, and the build of
/// every model by default. `present` is `false`; everything else is
/// [`SmartcardError::Absent`].
///
/// **A stand-in for a device without a smartcard, and it says so in the journal**: one line,
/// the first time the model asks whether a card is in. Nothing else is ever answered `Ok`:
/// the model shows what the legacy shows for a card that is not there, and no success.
#[derive(Clone, Debug, Default)]
pub struct AbsentSmartcard {
    /// Whether the journal already has the line of this card. `std` only.
    #[cfg(feature = "std")]
    said: core::cell::Cell<bool>,
    /// The journal: the one line. `std` only.
    #[cfg(feature = "std")]
    journal: core::cell::RefCell<Vec<Fallback>>,
}

impl AbsentSmartcard {
    /// A device with no card in it.
    pub fn new() -> AbsentSmartcard {
        AbsentSmartcard::default()
    }
}

impl Smartcard for AbsentSmartcard {
    fn present(&mut self) -> bool {
        #[cfg(feature = "std")]
        if !self.said.replace(true) {
            self.journal.borrow_mut().push(noted(
                FallbackKind::Placeholder,
                "smartcard",
                "no card",
            ));
        }
        false
    }

    fn fingerprint(&mut self) -> Result<String, SmartcardError> {
        Err(SmartcardError::Absent)
    }

    fn secret(&mut self) -> Result<Vec<u8>, SmartcardError> {
        Err(SmartcardError::Absent)
    }

    fn save_secret(&mut self, _data: &[u8]) -> Result<(), SmartcardError> {
        Err(SmartcardError::Absent)
    }

    #[cfg(feature = "std")]
    fn fallbacks(&self) -> Vec<Fallback> {
        self.journal.borrow().clone()
    }
}

/// What a transcript records of the applet of the legacy: the exchange in the clear that asks
/// for the key of the card.
#[cfg(feature = "std")]
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RecordedApplet {
    /// The static public key of the card: `04`, then x and y, 65 bytes.
    pub pubkey: Vec<u8>,
    /// The fingerprint the legacy shows for the card ([`Smartcard::fingerprint`]), when the
    /// recorder wrote it: a transcript recorded before it did has none.
    pub hexid: Option<String>,
}

/// The card of a transcript: what `rust/board/tools/card_record.py` wrote down, exchange by
/// exchange, answered again as it was answered then.
///
/// **A stand-in, and it says so.** Two exchanges are recorded today, both in the clear: the
/// SELECT of the applet and the key of the card. Nothing inside the secure channel was ever
/// recorded, by the legacy or by the port, so this card answers nothing inside it: a call the
/// transcript does not hold is [`SmartcardError::Unrecorded`], never a made-up answer. A
/// transcript whose SELECT was refused is a card without the applet: everything but `present`
/// is [`SmartcardError::NoApplet`], as the virtual card is today.
#[cfg(feature = "std")]
#[derive(Clone, Debug)]
pub struct RecordedSmartcard {
    /// The ATR of the card, in hex.
    pub atr: String,
    /// The reader the card was in.
    pub reader: String,
    /// The applet of the legacy on the card, when its SELECT was answered `9000`.
    pub applet: Option<RecordedApplet>,
    /// Whether the journal already has the line of this card.
    said: core::cell::Cell<bool>,
    /// One line per call that answered from the transcript.
    journal: core::cell::RefCell<Vec<Fallback>>,
}

#[cfg(feature = "std")]
impl RecordedSmartcard {
    /// The card a transcript recorded (`rust/board/tools/fixtures/*.json`): `card` for what
    /// was in the reader, `exchanges` for what it answered.
    pub fn from_transcript(transcript: &str) -> Result<RecordedSmartcard, String> {
        let root: serde_json::Value = serde_json::from_str(transcript)
            .map_err(|why| format!("not a transcript of a card: {why}"))?;
        let text_at = |place: &str| {
            root.pointer(place)
                .and_then(serde_json::Value::as_str)
                .map(str::to_string)
                .ok_or_else(|| format!("the transcript has no {place}"))
        };
        let atr = text_at("/card/atr")?;
        let reader = root
            .pointer("/card/reader")
            .and_then(serde_json::Value::as_str)
            .unwrap_or_default()
            .to_string();
        let hexid = root
            .pointer("/card/hexid")
            .and_then(serde_json::Value::as_str)
            .map(str::to_string);
        let exchanges = root
            .get("exchanges")
            .and_then(serde_json::Value::as_array)
            .ok_or_else(|| String::from("the transcript has no exchanges"))?;
        // the answer of an exchange whose request is `request`: its data and its status word
        let answer = |request: &str| {
            exchanges.iter().find(|exchange| {
                exchange
                    .get("request")
                    .and_then(serde_json::Value::as_str)
                    .is_some_and(|sent| {
                        sent.eq_ignore_ascii_case(request)
                            || (request == SELECT
                                && sent.to_ascii_uppercase().starts_with(SELECT)
                                && sent.to_ascii_uppercase().contains(AID))
                    })
            })
        };
        let empty = || RecordedSmartcard {
            atr: atr.clone(),
            reader: reader.clone(),
            applet: None,
            said: core::cell::Cell::new(false),
            journal: core::cell::RefCell::new(Vec::new()),
        };
        let selected = answer(SELECT)
            .ok_or_else(|| String::from("the transcript holds no SELECT of the applet"))?;
        if !selected
            .get("sw")
            .and_then(serde_json::Value::as_str)
            .is_some_and(|sw| sw.eq_ignore_ascii_case("9000"))
        {
            // the card is there and the applet is not
            return Ok(empty());
        }
        let key = answer(GET_PUBKEY).ok_or_else(|| {
            String::from("the applet is selected and the transcript holds no key of the card")
        })?;
        if !key
            .get("sw")
            .and_then(serde_json::Value::as_str)
            .is_some_and(|sw| sw.eq_ignore_ascii_case("9000"))
        {
            return Err(String::from(
                "the applet is selected and the card did not answer its key",
            ));
        }
        let pubkey = key
            .get("response")
            .and_then(serde_json::Value::as_str)
            .and_then(crate::hex_codec::unhex_ascii)
            .filter(|key| key.len() == 65 && key[0] == 4)
            .ok_or_else(|| String::from("the key of the card is not 65 bytes from 04"))?;
        Ok(RecordedSmartcard {
            applet: Some(RecordedApplet { pubkey, hexid }),
            ..empty()
        })
    }

    /// The card of the fixture of the tree: a Gemalto PC Twin reader and the card of the
    /// legacy, with the applet of the legacy on it (`card-j3r180-50920920.json`). Its
    /// fingerprint was recorded by nobody: [`J3R180_HEXID`] is what the legacy computes for
    /// the key of that transcript.
    pub fn j3r180() -> RecordedSmartcard {
        let mut card = RecordedSmartcard::from_transcript(J3R180)
            .expect("the fixture of the tree is a transcript of the card");
        if let Some(applet) = card.applet.as_mut() {
            applet.hexid = Some(String::from(J3R180_HEXID));
        }
        card
    }
}

/// The transcript of the fixture of the tree.
#[cfg(feature = "std")]
pub const J3R180: &str = include_str!("../../board/tools/fixtures/card-j3r180-50920920.json");

/// The fingerprint the legacy shows for the card of [`J3R180`]: the first four bytes, in hex,
/// of `tagged_hash("smartcard/pubkey", <key of the card>)` (`hexid`,
/// src/keystore/memorycard.py:356-358; `tagged_hash`, src/helpers.py:33-36), where the key is
/// the 64 bytes its `secp256k1.ec_pubkey_parse` keeps of the 65 the card answers
/// (src/keystore/javacard/applets/securechannel.py:57): x then y, each backwards. The legacy
/// answers `016149f8` for the key of the transcript, taken through its own
/// `SecureChannel.get_card_pubkey()` and `hexid`
/// (docs/research/experiments/2026-12-12-smartcard-data/). Over the 65 bytes as the card
/// answers them it would be `bca4e01f`: the form this constant had until #137 came here.
/// The recorder writes the fingerprint into the transcripts it takes from now on, and
/// `rust/board/tools/test_card_record.py` computes it again from the fixture.
#[cfg(feature = "std")]
pub const J3R180_HEXID: &str = "016149f8";

#[cfg(feature = "std")]
impl Smartcard for RecordedSmartcard {
    fn present(&mut self) -> bool {
        if !self.said.replace(true) {
            self.journal.borrow_mut().push(noted(
                FallbackKind::Recorded,
                "smartcard",
                "a recorded card",
            ));
        }
        true
    }

    fn fingerprint(&mut self) -> Result<String, SmartcardError> {
        let applet = self.applet.as_ref().ok_or(SmartcardError::NoApplet)?;
        let hexid = applet.hexid.clone().ok_or(SmartcardError::Unrecorded)?;
        self.journal.borrow_mut().push(noted(
            FallbackKind::Recorded,
            "smartcard.fingerprint",
            &hexid,
        ));
        Ok(hexid)
    }

    fn secret(&mut self) -> Result<Vec<u8>, SmartcardError> {
        self.applet.as_ref().ok_or(SmartcardError::NoApplet)?;
        Err(SmartcardError::Unrecorded)
    }

    fn save_secret(&mut self, _data: &[u8]) -> Result<(), SmartcardError> {
        self.applet.as_ref().ok_or(SmartcardError::NoApplet)?;
        Err(SmartcardError::Unrecorded)
    }

    fn fallbacks(&self) -> Vec<Fallback> {
        self.journal.borrow().clone()
    }
}

/// What became of a row of the smartcard once the card was asked.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) enum Asked {
    /// The card answered what the row asks, or the row asks nothing of it: the row goes on.
    Answered,
    /// The legacy waits for a card that is not there (`check_card`, memorycard.py:301-309):
    /// "Smartcard is not inserted / Please insert the smartcard...", a progress screen
    /// without a button. The port has no event for a card that arrives, as the row of the
    /// spec that leads there from the swap has none: the screen stays until the device
    /// starts over.
    Waiting,
    /// The legacy shows an error: the line.
    Refused(String),
}

/// Save, load and delete begin with `check_card`: without a card the legacy waits; a card
/// that is there and fails gives its error.
fn gated(refused: SmartcardError) -> Asked {
    match refused {
        SmartcardError::Absent => Asked::Waiting,
        other => Asked::Refused(other.line()),
    }
}

/// The line for the load the port does not make (`parse_data`, :174-203): as above.
fn read_nothing() -> String {
    String::from("Unknown error: the port cannot read what the card holds yet")
}

/// Whether the smartcard holds data, for a guard that reads `card_data`: the card's to say,
/// as a file of the SD card is the SD card's (`card_flags`). A card that does not answer
/// refuses the row: what it said goes to `refused`, where `act` reads it back before anything
/// of the row is set.
pub(crate) fn data_of_the_card(
    smartcard: &mut dyn Smartcard,
    refused: &mut Option<SmartcardError>,
) -> bool {
    match smartcard.secret() {
        Ok(data) => !data.is_empty(),
        Err(said) => {
            *refused = Some(said);
            false
        }
    }
}

impl Model {
    /// What a row asks of the smartcard, asked before the row sets anything. `refused` is
    /// what the card said to the guard that chose the row.
    pub(crate) fn smartcard_step(
        &mut self,
        t: &Transition,
        refused: Option<SmartcardError>,
    ) -> Asked {
        // the menu of the card: whether one is in, and which (storage_menu, memorycard.py:359-364)
        if t.to.as_deref() == Some("storage.smartcard") {
            let there = self.smartcard.present();
            let hexid = self.smartcard.fingerprint().unwrap_or_default();
            self.set("card_inserted", Var::Bool(there));
            self.set("card hexid", Var::Str(hexid));
            return Asked::Answered;
        }
        let to = t.to.as_deref().unwrap_or("");
        match (t.from.as_str(), to) {
            // the data of the card was asked by the guard that chose between the two prompts
            ("storage.smartcard", "prompt.card_encrypt" | "prompt.card_overwrite") => {
                refused.map_or(Asked::Answered, gated)
            }
            // the key goes on the card here (save_mnemonic, :257-271): encrypted, or in the
            // plain form, as the button of the prompt said
            ("prompt.card_encrypt", "alert.card_saved") => {
                let encrypted = t.set.iter().any(|op| {
                    op["op"].as_str() == Some("set")
                        && op["key"].as_str() == Some("encrypted")
                        && op["value"].as_bool() == Some(true)
                });
                match self
                    .smartcard
                    .save_key(&mut || self.crypto.phrase(), encrypted)
                {
                    Ok(()) => Asked::Answered,
                    Err(refused) => gated(refused),
                }
            }
            // load_mnemonic, _get_mnemonic (:279-292)
            ("storage.smartcard", "alert.card_key_loaded") => match refused
                .map_or_else(|| self.smartcard.secret().map(|data| data.is_empty()), Err)
            {
                Err(refused) => gated(refused),
                // a card that holds nothing: "Key is not saved" (:282)
                Ok(true) => Asked::Refused(String::from("Keystore error: Key is not saved")),
                // the words the card gives are kept for the row that loads them
                Ok(false) => match self.smartcard.read_key() {
                    Ok(Some(words)) => {
                        self.card_key = Some(Zeroizing::new(words));
                        Asked::Answered
                    }
                    Ok(None) => Asked::Refused(read_nothing()),
                    Err(SmartcardError::Absent) => Asked::Waiting,
                    Err(other) => Asked::Refused(other.line()),
                },
            },
            // delete_mnemonic (:294-298): the empty write, asked at the confirm of the prompt
            ("prompt.card_delete", "alert.card_key_deleted") => {
                match refused.map_or_else(|| self.smartcard.save_secret(&[]), Err) {
                    Err(refused) => gated(refused),
                    Ok(()) => Asked::Answered,
                }
            }
            // show_card_info (:444-446) reads the card before it shows anything, and without
            // check_card: a card that is not there is the exception the applet raises, not the
            // wait. The port shows the line of check_card for a card it cannot select.
            ("storage.smartcard", "alert.card_info") => {
                let held = self.smartcard.secret();
                let hexid = self.smartcard.fingerprint();
                match (held, hexid) {
                    (Err(refused), _) | (Ok(_), Err(refused)) => Asked::Refused(refused.line()),
                    (Ok(_), Ok(hexid)) => {
                        self.set("hexid", Var::Str(hexid));
                        Asked::Answered
                    }
                }
            }
            _ => Asked::Answered,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Every refusal says what the legacy says: the name of its error, or unknown.
    #[test]
    fn the_lines_of_the_refusals_are_the_legacy_s() {
        assert_eq!(
            SmartcardError::Absent.line(),
            "Unknown error: Card is not present"
        );
        assert_eq!(
            SmartcardError::Unreachable.line(),
            "Keystore error: Failed to communicate with the card."
        );
        assert_eq!(
            SmartcardError::NoApplet.line(),
            "Keystore error: Failed to select the applet"
        );
        assert_eq!(
            SmartcardError::Refused(String::from("6a82")).line(),
            "Unknown error: the card answered 6a82"
        );
        assert_eq!(
            SmartcardError::Failed(String::from("busy")).line(),
            "Unknown error: busy"
        );
        // an exception that says nothing: the form of the port, and nothing after it
        assert_eq!(
            SmartcardError::Failed(String::new()).line(),
            "Unknown error: "
        );
        assert_eq!(
            SmartcardError::Keystore(String::from("Key is not saved")).line(),
            "Keystore error: Key is not saved"
        );
        assert_eq!(
            SmartcardError::Unrecorded.line(),
            "Unknown error: the transcript of the card holds no answer for this call"
        );
    }

    /// A transcript that is not one is refused by name.
    #[test]
    fn a_transcript_says_what_it_lacks() {
        assert_eq!(
            RecordedSmartcard::from_transcript("{}").err().as_deref(),
            Some("the transcript has no /card/atr")
        );
        assert_eq!(
            RecordedSmartcard::from_transcript(r#"{"card":{"atr":"3B"},"exchanges":[{"request":"B0B20000","response":"","sw":"9000"}]}"#).err().as_deref(),
            Some("the transcript holds no SELECT of the applet")
        );
        assert_eq!(
            RecordedSmartcard::from_transcript(r#"{"card":{"atr":"3B"},"exchanges":[{"request":"00A4040006B00B5111CB01","response":"","sw":"9000"}]}"#).err().as_deref(),
            Some("the applet is selected and the transcript holds no key of the card")
        );
        // a key that is not 65 bytes from 04 is not the key the legacy shows
        assert_eq!(
            RecordedSmartcard::from_transcript(r#"{"card":{"atr":"3B"},"exchanges":[{"request":"00A4040006B00B5111CB01","response":"","sw":"9000"},{"request":"B0B20000","response":"0200","sw":"9000"}]}"#).err().as_deref(),
            Some("the key of the card is not 65 bytes from 04")
        );
        // the applet is selected, and the card did not answer its key
        assert_eq!(
            RecordedSmartcard::from_transcript(r#"{"card":{"atr":"3B"},"exchanges":[{"request":"00A4040006B00B5111CB01","response":"","sw":"9000"},{"request":"B0B20000","response":"","sw":"6D00"}]}"#).err().as_deref(),
            Some("the applet is selected and the card did not answer its key")
        );
    }
}
