//! The data the legacy puts on its smartcard: this crate answers
//! `fixtures/card-data-legacy.json`, which the legacy's own code computed on its own
//! simulator (the `$comment` of the file says how), and a card of the legacy's protocol holds
//! what the legacy wrote for it, and gives it back as the legacy does.

use std::collections::BTreeMap;

use secp256k1::SecretKey;
use serde_json::Value;
use specte_model::Smartcard;
use specte_smartcard::apdu::{ApduResponse, CardTransport, TransportError};
use specte_smartcard::channel::IV_SIZE;
use specte_smartcard::data::*;
use specte_smartcard::{CardKeystore, VirtualMemoryCard};

const LEGACY: &str = include_str!("fixtures/card-data-legacy.json");

fn unhex(s: &str) -> Vec<u8> {
    (0..s.len() / 2)
        .map(|i| u8::from_str_radix(&s[2 * i..2 * i + 2], 16).unwrap())
        .collect()
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

fn key(s: &str) -> [u8; 32] {
    unhex(s).try_into().unwrap()
}

/// What the legacy raised: its class and its message.
fn raised(then: &Value) -> (String, String) {
    (
        then["class"].as_str().unwrap().to_string(),
        then["message"].as_str().unwrap().to_string(),
    )
}

fn is_raised(then: &Value) -> bool {
    then.get("class").is_some()
}

/// The legacy's records as this crate reads them, by tag and value in hex, sorted.
fn records_of(value: &Value) -> BTreeMap<String, String> {
    value
        .as_array()
        .unwrap()
        .iter()
        .map(|r| {
            (
                r["k"].as_str().unwrap().to_string(),
                r["v"].as_str().unwrap().to_string(),
            )
        })
        .collect()
}

fn read_back(parsed: &Parsed) -> BTreeMap<String, String> {
    let mut out = BTreeMap::new();
    if let Some(enc) = &parsed.enc {
        out.insert(hex(b"enc"), hex(enc));
    }
    if let Some(entropy) = &parsed.entropy {
        out.insert(hex(b"entropy"), hex(entropy));
    }
    out
}

/// The records of a row of the file, as the legacy wrote them.
struct Object(Vec<(Vec<u8>, Vec<u8>)>);

impl Object {
    fn of(object: &Value) -> Self {
        Self(
            object
                .as_array()
                .unwrap()
                .iter()
                .map(|r| {
                    (
                        unhex(r["k"].as_str().unwrap()),
                        unhex(r["v"].as_str().unwrap()),
                    )
                })
                .collect(),
        )
    }

    fn secrets(&self) -> Secrets<'_> {
        let find = |name: &str| {
            self.0
                .iter()
                .find(|(k, _)| k == name.as_bytes())
                .map(|(_, v)| v.as_slice())
        };
        Secrets {
            enc: find("enc"),
            entropy: find("entropy"),
        }
    }
}

/// The source of the IV of the file: always the same bytes.
struct FixedRandom(Vec<u8>);

impl Random for FixedRandom {
    fn fill(&self, bytes: &mut [u8]) -> bool {
        for (i, byte) in bytes.iter_mut().enumerate() {
            *byte = self.0[i % self.0.len()];
        }
        true
    }
}

/// A source with nothing to give.
struct NoRandom;

impl Random for NoRandom {
    fn fill(&self, _bytes: &mut [u8]) -> bool {
        false
    }
}

/// A card in a seat that can be emptied, or a reader that goes silent.
struct Seat {
    inner: VirtualMemoryCard,
    occupied: bool,
    silent: bool,
}

impl CardTransport for Seat {
    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, TransportError> {
        if self.silent {
            return Err(TransportError::CommunicationFailed);
        }
        if !self.occupied {
            return Err(TransportError::CardAbsent);
        }
        self.inner.transmit(apdu)
    }

    fn reset(&mut self) -> Result<Vec<u8>, TransportError> {
        if self.silent {
            return Err(TransportError::CommunicationFailed);
        }
        self.inner.reset()
    }

    fn present(&mut self) -> Result<bool, TransportError> {
        Ok(self.occupied)
    }
}

const WORDS12: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const WORDS24: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art";
const S1: [u8; 32] = [
    0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x0e, 0x0f,
    0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d, 0x1e, 0x1f,
];
const S2: [u8; 32] = [
    0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2a, 0x2b, 0x2c, 0x2d, 0x2e, 0x2f,
    0x30, 0x31, 0x32, 0x33, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x3a, 0x3b, 0x3c, 0x3d, 0x3e, 0x3f,
];

fn card() -> VirtualMemoryCard {
    VirtualMemoryCard::new(SecretKey::from_slice(&[0x42; 32]).unwrap(), [0x99; 32], 3)
}

fn keystore<T: CardTransport, R: Random>(
    transport: T,
    secret: [u8; 32],
    random: R,
) -> CardKeystore<T, R> {
    CardKeystore::new(transport, secret.to_vec(), random)
}

fn over_iv() -> FixedRandom {
    let legacy: Value = serde_json::from_str(LEGACY).unwrap();
    FixedRandom(unhex(legacy["iv"].as_str().unwrap()))
}

#[test]
fn tagged_hash_is_the_legacy_s() {
    let legacy: Value = serde_json::from_str(LEGACY).unwrap();
    let rows = legacy["tagged_hash"].as_array().unwrap();
    assert_eq!(rows.len(), 7);
    for row in rows {
        let (tag, data, hash) = (
            row[0].as_str().unwrap(),
            unhex(row[1].as_str().unwrap()),
            row[2].as_str().unwrap(),
        );
        assert_eq!(hex(&tagged_hash(tag, &data)), hash, "{tag}");
    }
}

#[test]
fn the_compact_length_is_embit_s() {
    let legacy: Value = serde_json::from_str(LEGACY).unwrap();
    for row in legacy["compact_lengths"].as_array().unwrap() {
        let len = row[0].as_u64().unwrap() as usize;
        let bytes = unhex(row[1].as_str().unwrap());
        assert_eq!(compact_to_bytes(len), bytes, "{len}");
        assert_eq!(read_compact(&bytes), Ok((len, bytes.len())), "{len}");
    }
}

#[test]
fn the_aead_round_trips_as_the_legacy_did_it() {
    let legacy: Value = serde_json::from_str(LEGACY).unwrap();
    let iv: [u8; IV_SIZE] = unhex(legacy["iv"].as_str().unwrap()).try_into().unwrap();
    let rows = legacy["aead"].as_array().unwrap();
    assert_eq!(rows.len(), 28);
    let mut round_trips = 0;
    for row in rows {
        if row.get("refused").is_some() {
            continue;
        }
        let (key, adata, plain, ct) = (
            key(row["key"].as_str().unwrap()),
            unhex(row["adata"].as_str().unwrap()),
            unhex(row["plaintext"].as_str().unwrap()),
            unhex(row["ciphertext"].as_str().unwrap()),
        );
        assert_eq!(
            aead_encrypt(&key, &adata, &plain, &iv),
            ct,
            "{}",
            row["name"]
        );
        let (adata_back, plain_back) = aead_decrypt(&ct, &key).unwrap();
        assert_eq!(
            (adata_back.to_vec(), plain_back.to_vec()),
            (adata.clone(), plain.clone()),
            "{}",
            row["name"]
        );
        // the IV of the file is the one the legacy took: it is where it put it
        if !plain.is_empty() {
            let at = compact_to_bytes(adata.len()).len() + adata.len();
            assert_eq!(&ct[at..at + IV_SIZE], &iv);
        }
        round_trips += 1;
    }
    assert_eq!(round_trips, 13);
}

#[test]
fn what_the_legacy_refuses_is_refused_the_same_way() {
    let legacy: Value = serde_json::from_str(LEGACY).unwrap();
    for row in legacy["aead"].as_array().unwrap() {
        if row.get("refused").is_none() {
            continue;
        }
        let (key, ct) = (
            key(row["key"].as_str().unwrap()),
            unhex(row["ciphertext"].as_str().unwrap()),
        );
        let name = row["name"].as_str().unwrap();
        let got = match aead_decrypt(&ct, &key) {
            Ok((adata, plain)) => format!("ok {:?} {:?}", adata.to_vec(), plain.to_vec()),
            Err(e) => format!("{} {}", e.class(), e.message()),
        };
        let then = &row["then"];
        let want = if is_raised(then) {
            let (class, message) = raised(then);
            format!("{class} {message}")
        } else {
            let ok = then["ok"].as_array().unwrap();
            format!(
                "ok {:?} {:?}",
                unhex(ok[0].as_str().unwrap()),
                unhex(ok[1].as_str().unwrap())
            )
        };
        assert_eq!(got, want, "{name}");
    }
}

#[test]
fn decrypt_follows_the_legacy() {
    let legacy: Value = serde_json::from_str(LEGACY).unwrap();
    for row in legacy["decrypt"].as_array().unwrap() {
        // the legacy's AES takes a key of 16 bytes for an AES-128: this crate's takes 32, by type
        if row["name"] == "a key that is not one" {
            continue;
        }
        let (k, ct) = (
            key(row["key"].as_str().unwrap()),
            unhex(row["ciphertext"].as_str().unwrap()),
        );
        let got = match decrypt(&ct, &k) {
            Ok(plain) => format!("ok {}", hex(&plain)),
            Err(e) => format!("{} {}", e.class(), e.message()),
        };
        let then = &row["then"];
        let want = if is_raised(then) {
            let (class, message) = raised(then);
            format!("{class} {message}")
        } else {
            format!("ok {}", then["ok"].as_str().unwrap())
        };
        assert_eq!(got, want, "{}", row["name"]);
    }
}

#[test]
fn the_records_are_the_legacy_s() {
    let legacy: Value = serde_json::from_str(LEGACY).unwrap();
    let iv: [u8; IV_SIZE] = unhex(legacy["iv"].as_str().unwrap()).try_into().unwrap();
    let rows = legacy["records"].as_array().unwrap();
    assert_eq!(rows.len(), 16);
    for row in rows {
        let name = row["name"].as_str().unwrap();
        let secret = unhex(row["secret"].as_str().unwrap());
        let encrypt = row["encrypt"].as_bool().unwrap();
        let data = unhex(row["data"].as_str().unwrap());
        assert_eq!(
            serialize_data(&Object::of(&row["object"]).secrets(), &secret, encrypt, &iv),
            Ok(data.clone()),
            "{name}"
        );
        let parsed = parse_data(&data, &secret).unwrap();
        assert_eq!(
            records_of(&row["parsed"]["ok"][0]),
            read_back(&parsed),
            "{name}"
        );
        assert_eq!(
            parsed.encrypted,
            row["parsed"]["ok"][1].as_bool().unwrap(),
            "{name}"
        );
        // read by a device with another secret
        let other = parse_data(&data, &S2);
        let want = &row["other_device"];
        if is_raised(want) {
            let err = other.err().expect(name);
            assert_eq!(
                (err.class().to_string(), err.message()),
                raised(want),
                "{name}"
            );
        } else {
            let other = other.unwrap();
            assert_eq!(records_of(&want["ok"][0]), read_back(&other), "{name}");
            assert_eq!(other.encrypted, want["ok"][1].as_bool().unwrap(), "{name}");
        }
    }
}

#[test]
fn data_the_legacy_refuses_is_refused_the_same_way() {
    let legacy: Value = serde_json::from_str(LEGACY).unwrap();
    for row in legacy["refused"].as_array().unwrap() {
        let (secret, data) = (
            unhex(row["secret"].as_str().unwrap()),
            unhex(row["data"].as_str().unwrap()),
        );
        let got = match parse_data(&data, &secret) {
            Ok(_) => "ok".to_string(),
            Err(e) => format!("{} {}", e.class(), e.message()),
        };
        let want = if is_raised(&row["then"]) {
            let (class, message) = raised(&row["then"]);
            format!("{class} {message}")
        } else {
            "ok".to_string()
        };
        assert_eq!(got, want, "{}", row["name"]);
    }
}

#[test]
fn records_the_legacy_never_writes_are_read_as_it_reads_them() {
    let legacy: Value = serde_json::from_str(LEGACY).unwrap();
    for row in legacy["odd_records"].as_array().unwrap() {
        let name = row["name"].as_str().unwrap();
        let data = unhex(row["data"].as_str().unwrap());
        let plain = unhex(row["plaintext"].as_str().unwrap());
        // the file was packed with the legacy's own aead_encrypt: so does this crate
        let iv: [u8; IV_SIZE] = unhex(legacy["iv"].as_str().unwrap()).try_into().unwrap();
        let adata = [MAGIC.as_slice(), &tagged_hash("scid", &S1)[..4]].concat();
        assert_eq!(
            aead_encrypt(&tagged_hash("scenc", &S1), &adata, &plain, &iv),
            data,
            "{name}"
        );
        let then = &row["then"];
        if is_raised(then) {
            let err = parse_data(&data, &S1).err().expect(name);
            assert_eq!(
                (err.class().to_string(), err.message()),
                raised(then),
                "{name}"
            );
            continue;
        }
        let parsed = parse_data(&data, &S1).unwrap();
        assert_eq!(records_of(&then["ok"][0]), read_back(&parsed), "{name}");
        // and what the legacy makes of the entropy, it makes
        let words = &row["words"];
        if !words.is_null() {
            let got = match &parsed.entropy {
                Some(entropy) => match entropy_to_words(entropy) {
                    Ok(words) => format!("ok {}", words.as_str()),
                    Err(e) => format!("{} {}", e.class(), e.message()),
                },
                None => "no entropy".to_string(),
            };
            let want = if is_raised(words) {
                let (class, message) = raised(words);
                format!("{class} {message}")
            } else {
                format!("ok {}", words["ok"].as_str().unwrap())
            };
            assert_eq!(got, want, "{name}");
        }
    }
}

#[test]
fn what_the_legacy_cannot_write_is_refused_the_same_way() {
    let legacy: Value = serde_json::from_str(LEGACY).unwrap();
    for row in legacy["not_written"].as_array().unwrap() {
        let err = serialize_data(
            &Object::of(&row["object"]).secrets(),
            &S1,
            row["encrypt"].as_bool().unwrap(),
            &[0; IV_SIZE],
        )
        .err()
        .unwrap();
        assert_eq!(
            (err.class().to_string(), err.message()),
            raised(&row["then"]),
            "{}",
            row["name"]
        );
    }
}

#[test]
fn the_phrase_and_its_entropy_go_both_ways_as_in_the_legacy() {
    let legacy: Value = serde_json::from_str(LEGACY).unwrap();
    for row in legacy["mnemonics"].as_array().unwrap() {
        let (words, entropy) = (
            row["words"].as_str().unwrap(),
            unhex(row["entropy"].as_str().unwrap()),
        );
        assert_eq!(words_to_entropy(words).unwrap().to_vec(), entropy);
        assert_eq!(entropy_to_words(&entropy).unwrap().as_str(), words);
    }
    for row in legacy["phrase_refused"].as_array().unwrap() {
        let err = words_to_entropy(row["words"].as_str().unwrap())
            .err()
            .expect("refused");
        assert_eq!(
            (err.class().to_string(), err.message()),
            raised(&row["then"]),
            "{}",
            row["name"]
        );
    }
    for row in legacy["from_bytes_refused"].as_array().unwrap() {
        let len: usize = row["name"]
            .as_str()
            .unwrap()
            .split(' ')
            .next()
            .unwrap()
            .parse()
            .unwrap();
        let err = entropy_to_words(&vec![0u8; len]).err().expect("refused");
        assert_eq!(
            (err.class().to_string(), err.message()),
            raised(&row["then"]),
            "{}",
            row["name"]
        );
    }
}

#[test]
fn the_fingerprint_of_the_card_is_the_one_the_legacy_shows() {
    let legacy: Value = serde_json::from_str(LEGACY).unwrap();
    let rows = legacy["fingerprints"].as_array().unwrap();
    assert_eq!(rows.len(), 3);
    for row in rows {
        let sec: [u8; 65] = unhex(row["sec"].as_str().unwrap()).try_into().unwrap();
        // the legacy keeps the key as libsecp256k1 does, x and y backwards (securechannel.py:57)
        assert_eq!(row["held_is_x_then_y_little_endian"], true);
        assert_eq!(
            hexid(&sec),
            row["hexid"].as_str().unwrap(),
            "{}",
            row["name"]
        );
        // hashing the 65 bytes as they are is another name: the one the port used to show
        assert_eq!(
            hex(&tagged_hash("smartcard/pubkey", &sec)[..4]),
            row["hexid_of_the_65_bytes"].as_str().unwrap()
        );
        assert_ne!(row["hexid"], row["hexid_of_the_65_bytes"]);
    }
    // the form is the same on the 64-bit simulator and on the 32-bit board
    for row in legacy["pubkey_layouts"].as_array().unwrap() {
        assert_eq!(row["same"], true);
        assert_eq!(row["unix"], row["board"]);
    }
}

// ------------------------------------------------------ over the protocol of the card

fn file_data(section: &str, name: &str) -> Vec<u8> {
    let legacy: Value = serde_json::from_str(LEGACY).unwrap();
    legacy[section]
        .as_array()
        .unwrap()
        .iter()
        .find(|r| r["name"] == name)
        .map(|r| unhex(r["data"].as_str().unwrap()))
        .unwrap()
}

/// What the card answered to `GET_PUBKEY`, before it went into the keystore.
fn sec_of(card: &VirtualMemoryCard) -> [u8; 65] {
    let mut sec = [0u8; 65];
    sec.copy_from_slice(&card.card_pubkey().serialize_uncompressed());
    sec
}

fn words_of(words: &'static str) -> impl FnMut() -> Result<String, String> {
    move || Ok(String::from(words))
}

#[test]
fn a_card_of_the_protocol_holds_what_the_legacy_wrote_and_gives_it_back() {
    let sec = sec_of(&card());
    let mut store = keystore(card(), S1, over_iv());
    assert!(store.present());
    // the fingerprint comes over the channel, from the key the card answered with
    assert_eq!(store.fingerprint().unwrap(), hexid(&sec));

    // twelve words, encrypted: what the card holds is what the legacy wrote, byte for byte
    store.save_key(&mut words_of(WORDS12), true).unwrap();
    assert_eq!(
        store.secret().unwrap(),
        file_data("records", "the entropy of twelve words, encrypted")
    );
    assert_eq!(store.read_key().unwrap().as_deref(), Some(WORDS12));

    // twenty-four words, in the plain form
    store.save_key(&mut words_of(WORDS24), false).unwrap();
    assert_eq!(
        store.secret().unwrap(),
        file_data(
            "records",
            "the entropy of twenty-four words, in the plain form"
        )
    );
    assert_eq!(store.read_key().unwrap().as_deref(), Some(WORDS24));

    // the delete of the legacy empties the card, and the card has no key then
    store.save_secret(&[]).unwrap();
    assert!(store.secret().unwrap().is_empty());
    assert_eq!(
        store.read_key().unwrap_err().line(),
        "Keystore error: Key is not saved"
    );
}

#[test]
fn what_the_legacy_wrote_on_a_card_is_read_as_the_legacy_reads_it() {
    // the bytes the legacy wrote, on a card as any card holds them
    let mut store = keystore(card(), S1, over_iv());
    store.connect().unwrap();
    store
        .client()
        .set_data(&file_data(
            "records",
            "the entropy of twenty-four words, encrypted",
        ))
        .unwrap();
    assert_eq!(store.read_key().unwrap().as_deref(), Some(WORDS24));

    // the plain form reads on a device with another secret, the encrypted form does not
    let mut other = keystore(card(), S2, over_iv());
    other.connect().unwrap();
    other
        .client()
        .set_data(&file_data(
            "records",
            "the entropy of twelve words, in the plain form",
        ))
        .unwrap();
    assert_eq!(other.read_key().unwrap().as_deref(), Some(WORDS12));
    other
        .client()
        .set_data(&file_data(
            "records",
            "the entropy of twelve words, encrypted",
        ))
        .unwrap();
    assert_eq!(
        other.read_key().unwrap_err().line(),
        "Keystore error: Looks like stored data is created on a different device."
    );
}

#[test]
fn tampered_and_odd_data_on_a_card_is_refused_with_the_line_of_the_legacy() {
    let mut store = keystore(card(), S1, over_iv());
    store.connect().unwrap();
    for (section, name, line) in [
        ("refused", "the MAC flipped", "Unknown error: Invalid HMAC"),
        (
            "refused",
            "four bytes that are not the id of the device",
            "Keystore error: Looks like stored data is created on a different device.",
        ),
        (
            "refused",
            "five bytes",
            "Keystore error: Looks like stored data is created on a different device.",
        ),
        ("odd_records", "a cut record", "Unknown error: "),
        (
            "odd_records",
            "the entropy, then a stray byte",
            "Unknown error: bytes index out of range",
        ),
        (
            "odd_records",
            "an entropy of 17 bytes",
            "Unknown error: Byte array should be multiple of 4 long (16, 20, ..., 32)",
        ),
        (
            "odd_records",
            "a record of a tag the legacy does not know, alone",
            "Keystore error: Key is not saved",
        ),
    ] {
        store.client().set_data(&file_data(section, name)).unwrap();
        assert_eq!(store.read_key().unwrap_err().line(), line, "{name}");
    }
}

/// A card that is never there to be selected.
struct WithoutApplet;

impl CardTransport for WithoutApplet {
    fn transmit(&mut self, _: &[u8]) -> Result<ApduResponse, TransportError> {
        Ok(ApduResponse::status(0x6a82))
    }

    fn reset(&mut self) -> Result<Vec<u8>, TransportError> {
        Ok(Vec::new())
    }
}

#[test]
fn a_card_that_is_not_there_or_says_nothing_is_named_as_in_the_legacy() {
    // no card in the seat
    let mut store = keystore(
        Seat {
            inner: card(),
            occupied: false,
            silent: false,
        },
        S1,
        over_iv(),
    );
    assert!(!store.present());
    assert_eq!(
        store.read_key().unwrap_err().line(),
        "Unknown error: Card is not present"
    );
    // a reader that cannot be reached
    let mut store = keystore(
        Seat {
            inner: card(),
            occupied: true,
            silent: true,
        },
        S1,
        over_iv(),
    );
    assert_eq!(store.read_key().unwrap_err().name(), "unreachable");
    assert_eq!(
        store
            .save_key(&mut words_of(WORDS12), true)
            .unwrap_err()
            .name(),
        "unreachable"
    );
    // a card without the applet
    let mut store = keystore(WithoutApplet, S1, over_iv());
    assert_eq!(store.fingerprint().unwrap_err().name(), "no applet");
}

#[test]
fn a_locked_card_answers_its_code() {
    let mut store = keystore(card(), S1, over_iv());
    store.connect().unwrap();
    store.client().set_pin("1234").unwrap();
    // locked: the port has no screen for the PIN of the card, so the code is what shows
    let err = store.read_key().unwrap_err();
    assert_eq!(
        err,
        specte_model::SmartcardError::Refused(String::from("0501"))
    );
    assert_eq!(err.line(), "Unknown error: the card answered 0501");
    // a host with the PIN unlocks the card, and the keystore goes on over the same channel
    store.client().unlock("1234").unwrap();
    store.save_key(&mut words_of(WORDS12), true).unwrap();
    assert_eq!(store.read_key().unwrap().as_deref(), Some(WORDS12));
}

#[test]
fn without_a_source_of_entropy_nothing_is_saved() {
    let mut store = keystore(card(), S1, NoRandom);
    // the IV is what a save needs the source for: the card is not even reached
    assert_eq!(
        store
            .save_key(&mut words_of(WORDS12), true)
            .unwrap_err()
            .line(),
        "Unknown error: Device has no source of entropy"
    );
    assert_eq!(
        store.secret().unwrap_err().line(),
        "Unknown error: Device has no source of entropy"
    );
}

#[test]
fn the_channel_is_opened_again_when_it_is_gone() {
    let mut store = keystore(card(), S1, over_iv());
    store.save_key(&mut words_of(WORDS12), true).unwrap();
    // the channel is closed behind the keystore's back: the next call opens it again
    store.client().close_channel().unwrap();
    assert_eq!(store.read_key().unwrap().as_deref(), Some(WORDS12));
    // a host gives the card a PIN and unlocks it; then the channel is gone again: the card
    // is locked after the new connection, as it is after any reset, and says its code
    store.client().set_pin("1234").unwrap();
    store.client().unlock("1234").unwrap();
    store.client().close_channel().unwrap();
    assert_eq!(
        store.read_key().unwrap_err().line(),
        "Unknown error: the card answered 0501"
    );
}

#[test]
fn what_the_legacy_cannot_make_of_words_is_refused_with_its_line() {
    let mut store = keystore(card(), S1, over_iv());
    for (words, line) in [
        ("abandon abandon", "Unknown error: Invalid recovery phrase"),
        ("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon zoo", "Unknown error: Checksum verification failed"),
        ("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon zzzz", "Unknown error: Word 'zzzz' is not in the dictionary"),
    ] {
        assert_eq!(store.save_key(&mut words_of(words), true).unwrap_err().line(), line, "{words}");
    }
    assert!(store.secret().unwrap().is_empty(), "nothing was written");
}
