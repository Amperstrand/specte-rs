//! Slice S3 adversarial tests for `specte_model::keystore` (`#338`, steps b and c).
//!
//! Tests A, B, F, G, H, I, J, Q, and R of `docs/research/2026-12-13-keystore-at-rest.md`
//! section 3.2, plus order-of-decrement, ten-attempt wipe, PIN change, and stand-in journal
//! invariants. Each test names the legacy line(s) it holds to (`fa39eb7`, read-only oracle).

use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

use serde_json::Value;
use specte_model::seal::{aead_decrypt, aead_encrypt, sha256, SealError};
use specte_model::{
    AbsentKeyStore, Attempt, Entry, Erased, FallbackKind, FlashKeyStore, KeyStore, KeystoreError,
    MemoryCard, MemoryKeyStore, Opened, RandomBytes, Storage, StorageError,
};

const FIXTURE_JSON: &str = include_str!("keystore-of-the-legacy/fixture.json");
const LEGACY_SECRET: &[u8] = include_bytes!("keystore-of-the-legacy/keystore/secret");
const LEGACY_PIN: &[u8] = include_bytes!("keystore-of-the-legacy/keystore/pin");
const LEGACY_ENC_SECRET: &[u8] = include_bytes!("keystore-of-the-legacy/keystore/enc_secret");
const LEGACY_KEY_FILE: &[u8] = include_bytes!("keystore-of-the-legacy/keystore/reckless.abandon");

const TEST_MNEMONIC: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const TEST_PIN: &str = "1234";
const KEY_NAME: &str = "abandon";

/// Deterministic byte sequence `bytes((offset + i) & 0xff for i in range(n))` matching
/// `rust/model/tests/keystore-of-the-legacy/generate.py:67-79`.
#[derive(Clone, Debug)]
struct FixedSeq {
    offset: usize,
}

impl FixedSeq {
    fn from(offset: usize) -> Self {
        Self { offset }
    }

    fn consumed(&self) -> usize {
        self.offset
    }
}

impl RandomBytes for FixedSeq {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        for b in bytes.iter_mut() {
            *b = (self.offset & 0xff) as u8;
            self.offset += 1;
        }
        true
    }
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

fn golden_card() -> MemoryCard {
    let mut card = MemoryCard::new();
    card.write("keystore/secret", LEGACY_SECRET).unwrap();
    card.write("keystore/pin", LEGACY_PIN).unwrap();
    card.write("keystore/enc_secret", LEGACY_ENC_SECRET)
        .unwrap();
    card.write("keystore/reckless.abandon", LEGACY_KEY_FILE)
        .unwrap();
    card
}

fn assert_keystore_wiped(storage: &mut impl Storage) {
    assert_eq!(
        storage.list_dir("keystore"),
        Err(StorageError::NotFound),
        "keystore folder must be completely wiped"
    );
    assert_eq!(storage.list(), Ok(vec![]), "no residual files after wipe");
}

/// The legacy simulator, when `SPECTER_LEGACY_ROOT` names a checkout of it with
/// `bin/micropython_unix` built. No path of this host is written in the test.
fn find_legacy_oracle() -> Option<PathBuf> {
    std::env::var_os("SPECTER_LEGACY_ROOT")
        .map(PathBuf::from)
        .filter(|root| root.join("bin/micropython_unix").is_file())
}

fn run_legacy_verify(
    oracle: &Path,
    ks_dir: &Path,
    pin: &str,
    key_name: &str,
    scratch: &Path,
) -> Value {
    let generate_py =
        Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/keystore-of-the-legacy/generate.py");
    let out = Command::new(oracle.join("bin/micropython_unix"))
        .arg("-X")
        .arg("heapsize=64M")
        .arg(&generate_py)
        .arg(scratch)
        .arg("verify")
        .arg(ks_dir)
        .arg(pin)
        .arg(key_name)
        .arg(oracle)
        .output()
        .expect("run legacy micropython_unix generate.py verify");
    assert!(
        out.status.success(),
        "legacy verify failed (exit {:?}): stdout={} stderr={}",
        out.status.code(),
        String::from_utf8_lossy(&out.stdout),
        String::from_utf8_lossy(&out.stderr)
    );
    serde_json::from_slice(&out.stdout).expect("legacy verify JSON output")
}

/// Test A (`docs/research/2026-12-13-keystore-at-rest.md` section 3.2):
/// Holds to `src/keystore/ram.py:130-138`, `src/keystore/flash.py:49-63,109-150,254-268`.
#[test]
fn legacy_keystore_is_read_by_the_port() {
    let fixture: Value = serde_json::from_str(FIXTURE_JSON).unwrap();
    let spec: Value = serde_json::from_str(include_str!("../spec.json")).unwrap();
    assert_eq!(
        spec["test_mnemonic"]["fingerprint"].as_str().unwrap(),
        fixture["fingerprint"].as_str().unwrap()
    );

    let mut ks = FlashKeyStore::new(golden_card(), FixedSeq::from(0xA0));
    assert_eq!(
        ks.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: vec![String::from(KEY_NAME)],
        })
    );
    // Locked keystore refuses to release words before PIN verification.
    assert_eq!(ks.load_words(KEY_NAME), Err(KeystoreError::Locked));

    assert_eq!(ks.verify(TEST_PIN), Ok(Attempt::Verified));
    let words = ks.load_words(KEY_NAME).expect("load golden key words");
    assert_eq!(words.as_str(), TEST_MNEMONIC);
    assert_eq!(
        hex(&sha256(words.as_bytes())),
        fixture["words_sha256"].as_str().unwrap()
    );
    assert_eq!(ks.files(), Ok(vec![String::from(KEY_NAME)]));

    // Legacy bare `keystore/reckless` lists, loads, and removes as `"Default"` (`flash.py:279-291`).
    let mut bare_card = MemoryCard::new();
    bare_card.write("keystore/secret", LEGACY_SECRET).unwrap();
    bare_card.write("keystore/pin", LEGACY_PIN).unwrap();
    bare_card
        .write("keystore/enc_secret", LEGACY_ENC_SECRET)
        .unwrap();
    bare_card
        .write("keystore/reckless", LEGACY_KEY_FILE)
        .unwrap();
    let mut bare = FlashKeyStore::new(bare_card, FixedSeq::from(0xB0));
    assert_eq!(
        bare.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: vec![String::from("Default")],
        })
    );
    assert_eq!(bare.verify(TEST_PIN), Ok(Attempt::Verified));
    assert_eq!(bare.load_words("Default").unwrap().as_str(), TEST_MNEMONIC);
    assert_eq!(bare.remove("Default"), Ok(()));
    assert_eq!(bare.files(), Ok(vec![]));
}

/// Test B (`docs/research/2026-12-13-keystore-at-rest.md` section 3.2):
/// Holds to `src/keystore/flash.py:71-82,161-188,216-243`, `generate.py:170-211`.
/// Proves byte-for-byte identity with the legacy golden folder, which is the legacy's own
/// answer recorded in `fixture.json` and runs everywhere. When `SPECTER_LEGACY_ROOT` names
/// the legacy simulator, its `generate.py verify` also reads both keystores live; the test
/// says in its output whether that half ran.
#[test]
fn port_keystore_is_read_by_the_legacy() {
    let fixture: Value = serde_json::from_str(FIXTURE_JSON).unwrap();

    // 1. With the golden fixed random sequence, the port writes byte-identical files.
    let mut ks = FlashKeyStore::new(MemoryCard::new(), FixedSeq::from(0));
    assert_eq!(ks.open(), Ok(Opened::Fresh));
    assert_eq!(ks.set_pin(TEST_PIN), Ok(()));
    assert_eq!(ks.save_words(KEY_NAME, TEST_MNEMONIC), Ok(()));

    let mut storage = ks.into_storage();
    let port_secret = storage.read("keystore/secret").expect("secret");
    let port_pin = storage.read("keystore/pin").expect("pin");
    let port_enc_secret = storage.read("keystore/enc_secret").expect("enc_secret");
    let port_key = storage.read("keystore/reckless.abandon").expect("key file");

    assert_eq!(
        port_secret.as_slice(),
        LEGACY_SECRET,
        "secret matches legacy"
    );
    assert_eq!(port_pin.as_slice(), LEGACY_PIN, "pin matches legacy");
    assert_eq!(
        port_enc_secret.as_slice(),
        LEGACY_ENC_SECRET,
        "enc_secret matches legacy"
    );
    assert_eq!(
        port_key.as_slice(),
        LEGACY_KEY_FILE,
        "reckless.abandon matches legacy"
    );

    // Recorded legacy verification in fixture.json holds for these exact bytes.
    assert_eq!(fixture["verified_by_legacy"]["ok"].as_bool(), Some(true));
    assert_eq!(
        fixture["verified_by_legacy"]["fingerprint"].as_str(),
        Some("73c5da0a")
    );

    // 2. When the read-only legacy simulator is given, verify directly with the legacy's own
    //    FlashKeyStore: both the golden-sequence files AND an independent PIN/RNG.
    let oracle = find_legacy_oracle();
    eprintln!(
        "test B, the legacy reads the port: {}",
        if oracle.is_some() {
            "the legacy simulator verifies both keystores"
        } else {
            "SPECTER_LEGACY_ROOT not given, the recorded answer of fixture.json stands"
        }
    );
    if let Some(oracle) = oracle {
        let base = std::env::temp_dir().join(format!("specte-ks-test-b-{}", std::process::id()));
        let _ = fs::remove_dir_all(&base);
        let dir1 = base.join("golden_port");
        fs::create_dir_all(&dir1).unwrap();
        fs::write(dir1.join("secret"), &port_secret).unwrap();
        fs::write(dir1.join("pin"), &port_pin).unwrap();
        fs::write(dir1.join("enc_secret"), &port_enc_secret).unwrap();
        fs::write(dir1.join("reckless.abandon"), &port_key).unwrap();

        let res1 = run_legacy_verify(&oracle, &dir1, TEST_PIN, KEY_NAME, &base.join("scratch1"));
        assert_eq!(res1["ok"].as_bool(), Some(true), "{res1}");
        assert_eq!(res1["is_pin_set"].as_bool(), Some(true));
        assert_eq!(res1["is_locked_before_unlock"].as_bool(), Some(true));
        assert_eq!(res1["unlocked"].as_bool(), Some(true));
        assert_eq!(res1["pin_attempts_left_after_unlock"].as_u64(), Some(10));
        assert_eq!(res1["fingerprint"].as_str(), Some("73c5da0a"));
        assert_eq!(
            res1["words_sha256"].as_str(),
            fixture["words_sha256"].as_str()
        );

        // Non-golden PIN, key name, and RNG sequence written by the port, verified by legacy.
        let mut ks2 = FlashKeyStore::new(MemoryCard::new(), FixedSeq::from(0x55));
        assert_eq!(ks2.open(), Ok(Opened::Fresh));
        assert_eq!(ks2.set_pin("567890"), Ok(()));
        assert_eq!(ks2.save_words("second", TEST_MNEMONIC), Ok(()));
        let mut st2 = ks2.into_storage();

        let dir2 = base.join("other_port");
        fs::create_dir_all(&dir2).unwrap();
        fs::write(dir2.join("secret"), st2.read("keystore/secret").unwrap()).unwrap();
        fs::write(dir2.join("pin"), st2.read("keystore/pin").unwrap()).unwrap();
        fs::write(
            dir2.join("enc_secret"),
            st2.read("keystore/enc_secret").unwrap(),
        )
        .unwrap();
        fs::write(
            dir2.join("reckless.second"),
            st2.read("keystore/reckless.second").unwrap(),
        )
        .unwrap();

        let res2 = run_legacy_verify(&oracle, &dir2, "567890", "second", &base.join("scratch2"));
        assert_eq!(res2["ok"].as_bool(), Some(true), "{res2}");
        assert_eq!(res2["unlocked"].as_bool(), Some(true));
        assert_eq!(res2["fingerprint"].as_str(), Some("73c5da0a"));
        assert_eq!(
            res2["words_sha256"].as_str(),
            fixture["words_sha256"].as_str()
        );

        let _ = fs::remove_dir_all(&base);
    }
}

/// Test F (`docs/research/2026-12-13-keystore-at-rest.md` section 3.2):
/// Holds to `src/keystore/flash.py:49-69`, `src/helpers.py:85-106`, threat T3.
/// Every file (`secret`, `pin`, `enc_secret`, `reckless.abandon`) cut short to
/// `0, 1, 31, 32, 33`, and `len - 1` bytes (where `< len`) makes `open()` fail closed
/// (`Opened::Corrupt`), wipe the keystore folder, load no key, and start fresh on next open.
#[test]
fn a_truncated_keystore_fails_closed() {
    let files: [(&str, &[u8]); 4] = [
        ("keystore/secret", LEGACY_SECRET),
        ("keystore/pin", LEGACY_PIN),
        ("keystore/enc_secret", LEGACY_ENC_SECRET),
        ("keystore/reckless.abandon", LEGACY_KEY_FILE),
    ];

    for (path, orig) in files {
        let mut cuts = vec![0usize, 1, 31, 32, 33, orig.len() - 1];
        cuts.retain(|&n| n < orig.len());
        cuts.sort_unstable();
        cuts.dedup();

        for len in cuts {
            let mut card = golden_card();
            card.write(path, &orig[..len]).unwrap();

            let mut ks = FlashKeyStore::new(card, FixedSeq::from(0xB0));
            assert_eq!(
                ks.open(),
                Ok(Opened::Corrupt),
                "{path} truncated to {len} bytes must open as Corrupt"
            );
            assert!(
                ks.load_words(KEY_NAME).is_err(),
                "{path} truncated to {len}: no key may load"
            );

            let mut storage = ks.into_storage();
            assert_keystore_wiped(&mut storage);

            // After wipe, a fresh boot opens cleanly as Fresh.
            let mut rebooted = FlashKeyStore::new(storage, FixedSeq::from(0xC0));
            assert_eq!(rebooted.open(), Ok(Opened::Fresh));
        }
    }
}

/// Test G (`docs/research/2026-12-13-keystore-at-rest.md` section 3.2):
/// Holds to `test/tests/test_keystore.py:37-80`, `src/keystore/flash.py:56-69,142-150,254-268`,
/// threat T3, and Q5.
/// - Bit flip at first or last byte of `secret` or `pin`: `open()` wipes and returns `Corrupt`.
/// - Bit flip at first or last byte of `enc_secret`: `open()` asks for PIN (`Locked`),
///   wrong PIN spends an attempt, right PIN fails to open `enc_secret` -> per Q5 wipes and
///   returns `Attempt::Corrupt`; no key loads.
/// - Bit flip at first or last byte of `reckless.abandon`: `open()` asks for PIN (`Locked`),
///   right PIN verifies (`Attempt::Verified`), `load_words` fails closed with
///   `KeystoreError::Seal(SealError::InvalidHmac)` and releases no partial word.
#[test]
fn a_corrupted_keystore_fails_closed() {
    // 1. Flip first or last byte of `secret` or `pin` -> Corrupt & wiped at open().
    for (path, orig) in [
        ("keystore/secret", LEGACY_SECRET),
        ("keystore/pin", LEGACY_PIN),
    ] {
        for idx in [0usize, orig.len() - 1] {
            let mut tampered = orig.to_vec();
            tampered[idx] ^= 0x01;
            let mut card = golden_card();
            card.write(path, &tampered).unwrap();

            let mut ks = FlashKeyStore::new(card, FixedSeq::from(0x10));
            assert_eq!(
                ks.open(),
                Ok(Opened::Corrupt),
                "{path} bit flip at {idx} must be Corrupt at open"
            );
            assert!(ks.load_words(KEY_NAME).is_err());
            let mut storage = ks.into_storage();
            assert_keystore_wiped(&mut storage);
        }
    }

    // 2. Flip first or last byte of `enc_secret` -> PIN is asked, wrong PIN decrements count,
    //    right PIN fails AEAD on enc_secret -> Q5 wipes and returns Attempt::Corrupt.
    for idx in [0usize, LEGACY_ENC_SECRET.len() - 1] {
        let mut tampered = LEGACY_ENC_SECRET.to_vec();
        tampered[idx] ^= 0x01;
        let mut card = golden_card();
        card.write("keystore/enc_secret", &tampered).unwrap();

        let mut ks = FlashKeyStore::new(card, FixedSeq::from(0x20));
        assert_eq!(
            ks.open(),
            Ok(Opened::Locked {
                left: 10,
                max: 10,
                files: vec![String::from(KEY_NAME)],
            }),
            "enc_secret flip at {idx}: PIN must still be asked"
        );
        assert_eq!(ks.verify("0000"), Ok(Attempt::Wrong { left: 9, max: 10 }));
        assert_eq!(
            ks.verify(TEST_PIN),
            Ok(Attempt::Corrupt),
            "enc_secret flip at {idx}: right PIN detects bad enc_secret and wipes (Q5)"
        );
        assert!(ks.load_words(KEY_NAME).is_err());
        let mut storage = ks.into_storage();
        assert_keystore_wiped(&mut storage);
    }

    // 3. Flip first or last byte of `reckless.abandon` -> PIN is asked, PIN verifies,
    //    load_words returns Seal(InvalidHmac) (the legacy error), no partial word.
    for idx in [0usize, LEGACY_KEY_FILE.len() - 1] {
        let mut tampered = LEGACY_KEY_FILE.to_vec();
        tampered[idx] ^= 0x01;
        let mut card = golden_card();
        card.write("keystore/reckless.abandon", &tampered).unwrap();

        let mut ks = FlashKeyStore::new(card, FixedSeq::from(0x30));
        assert_eq!(
            ks.open(),
            Ok(Opened::Locked {
                left: 10,
                max: 10,
                files: vec![String::from(KEY_NAME)],
            })
        );
        assert_eq!(ks.verify(TEST_PIN), Ok(Attempt::Verified));
        assert_eq!(
            ks.load_words(KEY_NAME),
            Err(KeystoreError::Seal(SealError::InvalidHmac)),
            "key file flip at {idx}: must fail with legacy InvalidHmac"
        );
    }
}

/// Test H (`docs/research/2026-12-13-keystore-at-rest.md` section 3.2):
/// Holds to `src/keystore/flash.py:56-69`, `test/tests/test_keystore.py:37-57`.
/// - Whole folder from another device: its PIN is asked and its keys load (nothing binds to MCU).
/// - Mixed folder (another device's `pin` beside this device's `secret`): bad MAC -> Corrupt & wiped.
#[test]
fn a_substituted_keystore_is_another_device() {
    // Build a second device's keystore with distinct RNG, PIN, and key name.
    let mut other_ks = FlashKeyStore::new(MemoryCard::new(), FixedSeq::from(0x70));
    assert_eq!(other_ks.open(), Ok(Opened::Fresh));
    assert_eq!(other_ks.set_pin("9876"), Ok(()));
    assert_eq!(other_ks.save_words("other", TEST_MNEMONIC), Ok(()));
    let mut other_card = other_ks.into_storage();

    // 1. Whole folder of the other device opens as that device's keystore.
    let mut whole = FlashKeyStore::new(other_card.clone(), FixedSeq::from(0x90));
    assert_eq!(
        whole.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: vec![String::from("other")],
        })
    );
    assert_eq!(
        whole.verify(TEST_PIN),
        Ok(Attempt::Wrong { left: 9, max: 10 })
    );
    assert_eq!(whole.verify("9876"), Ok(Attempt::Verified));
    assert_eq!(
        whole.load_words("other").expect("other key loads").as_str(),
        TEST_MNEMONIC
    );

    // 2. Only the other device's `pin` placed beside this device's `secret` -> Corrupt & wiped.
    let other_pin = other_card.read("keystore/pin").unwrap();
    let mut mixed_card = golden_card();
    mixed_card.write("keystore/pin", &other_pin).unwrap();

    let mut mixed = FlashKeyStore::new(mixed_card, FixedSeq::from(0xA0));
    assert_eq!(mixed.open(), Ok(Opened::Corrupt));
    assert!(mixed.load_words(KEY_NAME).is_err());
    let mut storage = mixed.into_storage();
    assert_keystore_wiped(&mut storage);
}

/// Test I (`docs/research/2026-12-13-keystore-at-rest.md` section 3.2, Q4 & Q5):
/// Holds to `src/keystore/flash.py:109-188`, threat T5.
/// - Replaying an older copy of the whole folder restores attempts (legacy behaviour, Q4).
/// - Mixing old `pin` with new `enc_secret` (or new `pin` with old `enc_secret`, mid-change_pin
///   power cut per Q5) fails closed: wipes the folder with `Attempt::Corrupt`, never loops.
#[test]
fn a_replayed_keystore() {
    // 1. Whole-folder replay after spending 3 attempts restores 10 attempts (Q4).
    let snapshot_before = golden_card();
    let mut ks = FlashKeyStore::new(snapshot_before.clone(), FixedSeq::from(0x10));
    assert_eq!(
        ks.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: vec![String::from(KEY_NAME)],
        })
    );
    for expected_left in [9u8, 8, 7] {
        assert_eq!(
            ks.verify("0000"),
            Ok(Attempt::Wrong {
                left: expected_left,
                max: 10,
            })
        );
    }
    // Reopen on current storage confirms 7 left.
    let mut reopened_spent = FlashKeyStore::new(ks.into_storage(), FixedSeq::from(0x20));
    assert_eq!(
        reopened_spent.open(),
        Ok(Opened::Locked {
            left: 7,
            max: 10,
            files: vec![String::from(KEY_NAME)],
        })
    );
    // Reopen on replayed older snapshot restores 10 attempts.
    let mut replayed = FlashKeyStore::new(snapshot_before.clone(), FixedSeq::from(0x30));
    assert_eq!(
        replayed.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: vec![String::from(KEY_NAME)],
        })
    );

    // 2. Change PIN from "1234" to "5678", producing a new `pin` and re-wrapped `enc_secret`.
    let old_pin_bytes = snapshot_before.clone().read("keystore/pin").unwrap();
    let old_enc_secret_bytes = snapshot_before.clone().read("keystore/enc_secret").unwrap();

    let mut changer = FlashKeyStore::new(snapshot_before, FixedSeq::from(0x40));
    assert!(matches!(changer.open(), Ok(Opened::Locked { .. })));
    assert_eq!(changer.change_pin(TEST_PIN, "5678"), Ok(()));
    let mut after_change = changer.into_storage();
    let new_pin_bytes = after_change.read("keystore/pin").unwrap();
    let new_enc_secret_bytes = after_change.read("keystore/enc_secret").unwrap();

    // 2a. Old `pin` beside new `enc_secret`: opens as Locked, old PIN matches verifier,
    //     fails to unwrap new `enc_secret` -> wipes and returns Attempt::Corrupt (Q5).
    let mut old_pin_new_enc = after_change.clone();
    old_pin_new_enc
        .write("keystore/pin", &old_pin_bytes)
        .unwrap();
    let mut mixed1 = FlashKeyStore::new(old_pin_new_enc, FixedSeq::from(0x50));
    assert!(matches!(mixed1.open(), Ok(Opened::Locked { .. })));
    assert_eq!(mixed1.verify(TEST_PIN), Ok(Attempt::Corrupt));
    let mut st1 = mixed1.into_storage();
    assert_keystore_wiped(&mut st1);
    assert_eq!(
        FlashKeyStore::new(st1, FixedSeq::from(0x60)).open(),
        Ok(Opened::Fresh),
        "after wipe device recovers to Fresh, never an error loop"
    );

    // 2b. New `pin` beside old `enc_secret` (exact power-cut state mid-_set_pin, Q5):
    //     new PIN matches verifier, fails to unwrap old `enc_secret` -> wipes & Attempt::Corrupt.
    let mut new_pin_old_enc = after_change;
    new_pin_old_enc
        .write("keystore/pin", &new_pin_bytes)
        .unwrap();
    new_pin_old_enc
        .write("keystore/enc_secret", &old_enc_secret_bytes)
        .unwrap();
    assert_ne!(new_enc_secret_bytes, old_enc_secret_bytes);
    let mut mixed2 = FlashKeyStore::new(new_pin_old_enc, FixedSeq::from(0x70));
    assert!(matches!(mixed2.open(), Ok(Opened::Locked { .. })));
    assert_eq!(mixed2.verify("5678"), Ok(Attempt::Corrupt));
    let mut st2 = mixed2.into_storage();
    assert_keystore_wiped(&mut st2);
    assert_eq!(
        FlashKeyStore::new(st2, FixedSeq::from(0x80)).open(),
        Ok(Opened::Fresh)
    );
}

/// Test J (`docs/research/2026-12-13-keystore-at-rest.md` section 3.2, T4, Q6, Q10):
/// Holds to `src/keystore/flash.py:51-55,71-75,84-98,182-186`.
/// - `pin: null` (with and without key files): `open()` is `Fresh` (no PIN asked),
///   no key loads (`PinNotSet`), and saving to internal flash is refused (`PinNotSet`).
/// - Missing `pin` beside `enc_secret` or `reckless.*` is `Corrupt`, NEVER `Fresh` (Q6, T4).
#[test]
fn a_keystore_without_a_pin() {
    let secret: [u8; 32] = LEGACY_SECRET.try_into().unwrap();
    let null_pin_json = br#"{"pin": null, "pin_attempts_left": 10, "pin_attempts_max": 10}"#;
    let iv = [0x21u8; 16];
    let sealed_null_pin = aead_encrypt(&secret, b"", null_pin_json, &iv);

    // 1. `pin: null` WITHOUT key files.
    let mut card_no_keys = MemoryCard::new();
    card_no_keys.write("keystore/secret", &secret).unwrap();
    card_no_keys
        .write("keystore/pin", &sealed_null_pin)
        .unwrap();

    let mut ks = FlashKeyStore::new(card_no_keys, FixedSeq::from(0x10));
    assert_eq!(ks.open(), Ok(Opened::Fresh));
    assert_eq!(ks.verify(TEST_PIN), Err(KeystoreError::PinNotSet));
    assert_eq!(ks.load_words(KEY_NAME), Err(KeystoreError::PinNotSet));
    assert_eq!(
        ks.save_words(KEY_NAME, TEST_MNEMONIC),
        Err(KeystoreError::PinNotSet)
    );

    // 2. `pin: null` WITH key files beside it: still Fresh (no PIN asked), refuses load & save.
    let mut card_with_keys = MemoryCard::new();
    card_with_keys.write("keystore/secret", &secret).unwrap();
    card_with_keys
        .write("keystore/pin", &sealed_null_pin)
        .unwrap();
    card_with_keys
        .write("keystore/reckless.abandon", LEGACY_KEY_FILE)
        .unwrap();

    let mut ks_with = FlashKeyStore::new(card_with_keys, FixedSeq::from(0x20));
    assert_eq!(ks_with.open(), Ok(Opened::Fresh));
    assert_eq!(ks_with.load_words(KEY_NAME), Err(KeystoreError::PinNotSet));
    assert_eq!(
        ks_with.save_words("newkey", TEST_MNEMONIC),
        Err(KeystoreError::PinNotSet)
    );

    // 3. Missing `pin` beside `enc_secret` -> Corrupt, NEVER Fresh (Q6, T4).
    let mut missing_pin_with_enc = MemoryCard::new();
    missing_pin_with_enc
        .write("keystore/secret", &secret)
        .unwrap();
    missing_pin_with_enc
        .write("keystore/enc_secret", LEGACY_ENC_SECRET)
        .unwrap();
    let mut ks_bad1 = FlashKeyStore::new(missing_pin_with_enc, FixedSeq::from(0x30));
    assert_eq!(ks_bad1.open(), Ok(Opened::Corrupt));
    assert_keystore_wiped(&mut ks_bad1.into_storage());

    // 4. Missing `pin` beside `reckless.abandon` -> Corrupt, NEVER Fresh (Q6, T4).
    let mut missing_pin_with_key = MemoryCard::new();
    missing_pin_with_key
        .write("keystore/secret", &secret)
        .unwrap();
    missing_pin_with_key
        .write("keystore/reckless.abandon", LEGACY_KEY_FILE)
        .unwrap();
    let mut ks_bad2 = FlashKeyStore::new(missing_pin_with_key, FixedSeq::from(0x40));
    assert_eq!(ks_bad2.open(), Ok(Opened::Corrupt));
    assert_keystore_wiped(&mut ks_bad2.into_storage());
}

/// Test Q (`docs/research/2026-12-13-keystore-at-rest.md` section 3.2):
/// Holds to `src/keystore/ram.py:90,155-163`, `src/keystore/flash.py:71-82,161-188,227-243`,
/// `src/helpers.py:33-82`.
/// With the fixed random sequence from `fixture.json`, `open()`, `set_pin("1234")`, and
/// `save_words("abandon", TEST_MNEMONIC)` make the legacy's eight draws, each at its offset
/// and of its length, and produce the four golden files byte for byte; the JSON sealed in
/// `keystore/pin` is the one the legacy sealed.
#[test]
fn the_files_the_port_writes_are_the_files_of_the_legacy() {
    use std::sync::{Arc, Mutex};

    let fixture: Value = serde_json::from_str(FIXTURE_JSON).unwrap();
    // Every draw as `(offset, length)` in the fixed sequence, to compare with the legacy's.
    struct RecordingSeq {
        inner: FixedSeq,
        draws: Arc<Mutex<Vec<(usize, usize)>>>,
    }
    impl RandomBytes for RecordingSeq {
        fn fill(&mut self, bytes: &mut [u8]) -> bool {
            self.draws
                .lock()
                .unwrap()
                .push((self.inner.consumed(), bytes.len()));
            self.inner.fill(bytes)
        }
    }

    let draws = Arc::new(Mutex::new(Vec::new()));
    let mut ks = FlashKeyStore::new(
        MemoryCard::new(),
        RecordingSeq {
            inner: FixedSeq::from(0),
            draws: draws.clone(),
        },
    );
    assert_eq!(ks.open(), Ok(Opened::Fresh));
    assert_eq!(ks.set_pin(TEST_PIN), Ok(()));
    assert_eq!(ks.save_words(KEY_NAME, TEST_MNEMONIC), Ok(()));

    let draws_of_the_legacy: Vec<(i64, i64)> = fixture["random_sequence"]["draws"]
        .as_array()
        .unwrap()
        .iter()
        .map(|draw| {
            (
                draw["offset"].as_i64().unwrap(),
                draw["len"].as_i64().unwrap(),
            )
        })
        .collect();
    let draws_of_the_port: Vec<(i64, i64)> = draws
        .lock()
        .unwrap()
        .iter()
        .map(|(offset, len)| (*offset as i64, *len as i64))
        .collect();
    assert_eq!(draws_of_the_port, draws_of_the_legacy);

    let mut st = ks.into_storage();
    let pin_file = st.read("keystore/pin").expect("pin");
    let secret: [u8; 32] = LEGACY_SECRET.try_into().unwrap();
    let (_, pin_json) = aead_decrypt(&pin_file, &secret).expect("the legacy's seal opens");
    assert_eq!(
        pin_json.as_slice(),
        fixture["pin_json"].as_str().unwrap().as_bytes(),
        "keystore/pin holds the JSON the legacy sealed, its keys in its order"
    );

    for (name, expected) in [
        ("secret", LEGACY_SECRET),
        ("pin", LEGACY_PIN),
        ("enc_secret", LEGACY_ENC_SECRET),
        ("reckless.abandon", LEGACY_KEY_FILE),
    ] {
        let actual = st.read(&format!("keystore/{name}")).expect(name);
        assert_eq!(actual.as_slice(), expected, "file {name} byte mismatch");
        assert_eq!(
            hex(&sha256(&actual)),
            fixture["files"][name]["sha256"].as_str().unwrap(),
            "file {name} sha256 mismatch"
        );
    }
}

/// Test R (`docs/research/2026-12-13-keystore-at-rest.md` section 3.2):
/// Holds to `test/tests/test_keystore.py:26-36`, `src/keystore/flash.py:51-55,71-82`.
/// An empty/freshly formatted storage (folder absent) opens as `Fresh`, initializes
/// `secret` and empty `pin` (`pin: null`), and after `wipe()` everything in the storage
/// (including files outside `keystore/`) is erased and the next `open()` is `Fresh`.
#[test]
fn a_fresh_or_erased_flash_is_a_fresh_device() {
    let mut card = MemoryCard::new();
    assert_eq!(card.list(), Ok(vec![]));
    assert_eq!(card.exists("keystore/pin"), Ok(false));

    let mut ks = FlashKeyStore::new(card, FixedSeq::from(0));
    assert_eq!(ks.open(), Ok(Opened::Fresh));
    assert_eq!(ks.files(), Ok(vec![]));

    // Set PIN, save a key, and also put a sibling file outside `keystore/` to prove wipe()
    // erases both the folder and everything beside it in the filesystem (section 2.4).
    assert_eq!(ks.set_pin(TEST_PIN), Ok(()));
    assert_eq!(ks.save_words(KEY_NAME, TEST_MNEMONIC), Ok(()));
    ks.storage_mut()
        .write("settings.json", b"{\"unit\":\"sat\"}")
        .unwrap();

    assert_eq!(ks.wipe(), Ok(()));
    let mut wiped_storage = ks.into_storage();
    assert_keystore_wiped(&mut wiped_storage);

    let mut after_wipe = FlashKeyStore::new(wiped_storage, FixedSeq::from(0x40));
    assert_eq!(after_wipe.open(), Ok(Opened::Fresh));
    assert_eq!(after_wipe.files(), Ok(vec![]));
}

/// Slice S6-a of #338, the storage that cannot be erased: the card in RAM of these tests, as
/// a card or a file of a host behind a volume on the board (`Storage::erase_media` is
/// refused there, and the refusal says what it is). Nothing changes in what the wipe does on
/// it: the files are taken off (`wipe`), and the factory reset of the console
/// (`KeyStore::erase_media`) is the same, the wipe standing for the erase. A keystore found
/// corrupt is wiped as before and is not opened: a PIN cannot be set before the next start,
/// where the device is new (slice S3, tests F and G; the limitation of S4 for these
/// stand-ins, unchanged).
#[test]
fn a_storage_that_cannot_be_erased_refuses_and_the_wipe_stands_for_the_erase() {
    let mut card = MemoryCard::new();
    assert_eq!(
        card.erase_media(Erased::Volume),
        Err(StorageError::CannotErase),
        "a card in RAM cannot be erased, and says so"
    );
    assert_eq!(
        card.erase_media(Erased::Blank),
        Err(StorageError::CannotErase)
    );

    // the factory reset of the console: the files off, and nothing refused
    let mut ks = FlashKeyStore::new(golden_card(), FixedSeq::from(0xD0));
    assert!(matches!(ks.open(), Ok(Opened::Locked { left: 10, .. })));
    assert_eq!(ks.erase_media(), Ok(()));
    let mut storage = ks.into_storage();
    assert_keystore_wiped(&mut storage);

    // a keystore found corrupt on a storage that cannot be erased: wiped, and not opened
    let mut card = golden_card();
    card.write("keystore/secret", &LEGACY_SECRET[..31]).unwrap();
    let mut ks = FlashKeyStore::new(card, FixedSeq::from(0xE0));
    assert_eq!(ks.open(), Ok(Opened::Corrupt));
    assert_eq!(ks.set_pin(TEST_PIN), Err(KeystoreError::NotOpened));
    let mut storage = ks.into_storage();
    assert_keystore_wiped(&mut storage);
    let mut next = FlashKeyStore::new(storage, FixedSeq::from(0xF0));
    assert_eq!(next.open(), Ok(Opened::Fresh));
}

/// Storage wrapper that fails on the Nth write call (1-based) to prove attempt count is
/// decremented and written to storage BEFORE the PIN verifier is compared (section 1.5).
struct FailOnWrite {
    inner: MemoryCard,
    writes: usize,
    fail_on: Option<usize>,
    log: Vec<String>,
}

impl FailOnWrite {
    fn new(inner: MemoryCard, fail_on: Option<usize>) -> Self {
        Self {
            inner,
            writes: 0,
            fail_on,
            log: Vec::new(),
        }
    }
}

impl Storage for FailOnWrite {
    fn present(&mut self) -> bool {
        self.inner.present()
    }
    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        self.inner.list()
    }
    fn list_dir(&mut self, path: &str) -> Result<Vec<Entry>, StorageError> {
        self.inner.list_dir(path)
    }
    fn exists(&mut self, name: &str) -> Result<bool, StorageError> {
        self.inner.exists(name)
    }
    fn read(&mut self, name: &str) -> Result<Vec<u8>, StorageError> {
        self.inner.read(name)
    }
    fn write(&mut self, name: &str, data: &[u8]) -> Result<(), StorageError> {
        self.writes += 1;
        self.log.push(name.to_string());
        if self.fail_on == Some(self.writes) {
            return Err(StorageError::Failed(String::from("injected power loss")));
        }
        self.inner.write(name, data)
    }
    fn remove(&mut self, name: &str) -> Result<(), StorageError> {
        self.inner.remove(name)
    }
}

/// Holds to `src/keystore/flash.py:115-125` (section 1.5):
/// The attempt counter MUST be decremented and persisted to `keystore/pin` BEFORE checking
/// whether the PIN matches. Even when the RIGHT PIN is passed, if writing the decremented
/// count fails, verification MUST fail closed (`Attempt::Corrupt`), never `Verified`.
#[test]
fn count_is_spent_and_written_before_pin_is_checked() {
    // 1. Fail on the very first write during verify(RIGHT_PIN): must NOT unlock!
    let wrapper = FailOnWrite::new(golden_card(), Some(1));
    let mut ks = FlashKeyStore::new(wrapper, FixedSeq::from(0x10));
    assert!(matches!(
        ks.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            ..
        })
    ));
    assert_eq!(
        ks.verify(TEST_PIN),
        Ok(Attempt::Corrupt),
        "storage failure while persisting decremented count must fail closed even for right PIN"
    );
    assert!(ks.load_words(KEY_NAME).is_err());

    // 2. Fail on the second write during verify(RIGHT_PIN) (after decrement succeeded, before
    //    reset write): the decremented count (9) is already persisted on flash!
    let wrapper2 = FailOnWrite::new(golden_card(), Some(2));
    let mut ks2 = FlashKeyStore::new(wrapper2, FixedSeq::from(0x20));
    assert!(matches!(
        ks2.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            ..
        })
    ));
    // Second write (resetting to 10) fails -> returns Storage error (count on flash is 9).
    let res = ks2.verify(TEST_PIN);
    assert!(
        res.is_err(),
        "reset write failure must return error, got {res:?}"
    );
    let storage_after = ks2.into_storage().inner;
    let mut reopened = FlashKeyStore::new(storage_after, FixedSeq::from(0x30));
    assert_eq!(
        reopened.open(),
        Ok(Opened::Locked {
            left: 9,
            max: 10,
            files: vec![String::from(KEY_NAME)],
        }),
        "decremented count (9) must already be persisted before PIN check"
    );
}

/// Holds to `src/keystore/flash.py:117-122` (section 1.6, T2):
/// Nine wrong PINs decrement 10 -> 1, persisting after every single attempt; the tenth
/// attempt wipes the entire keystore folder and returns `Attempt::Exhausted`.
#[test]
fn ten_wrong_pins_erase_the_keystore_folder() {
    let mut ks = FlashKeyStore::new(golden_card(), FixedSeq::from(0x10));
    assert_eq!(
        ks.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: vec![String::from(KEY_NAME)],
        })
    );

    for expected_left in (1u8..=9).rev() {
        assert_eq!(
            ks.verify("9999"),
            Ok(Attempt::Wrong {
                left: expected_left,
                max: 10,
            })
        );
        // Reopen on the same storage to verify every single decrement persisted.
        let storage = ks.into_storage();
        ks = FlashKeyStore::new(storage, FixedSeq::from(0x20 + expected_left as usize));
        assert_eq!(
            ks.open(),
            Ok(Opened::Locked {
                left: expected_left,
                max: 10,
                files: vec![String::from(KEY_NAME)],
            })
        );
    }

    // Tenth wrong PIN wipes the folder and returns Exhausted.
    assert_eq!(ks.verify("9999"), Ok(Attempt::Exhausted));
    assert!(ks.load_words(KEY_NAME).is_err());
    let mut storage = ks.into_storage();
    assert_keystore_wiped(&mut storage);
}

/// Holds to `src/keystore/flash.py:157-188` (section 1.4 & 1.5):
/// Changing the PIN verifies the old PIN, re-wraps `enc_secret` under the new PIN, and leaves
/// `reckless.<name>` untouched byte for byte while unlocking cleanly under the new PIN.
#[test]
fn change_pin_rewraps_enc_secret_without_reencrypting_key_files() {
    let mut ks = FlashKeyStore::new(golden_card(), FixedSeq::from(0x10));
    assert!(matches!(ks.open(), Ok(Opened::Locked { .. })));

    // Wrong old PIN is refused and spends one attempt.
    assert_eq!(
        ks.change_pin("0000", "5678"),
        Err(KeystoreError::WrongPin { left: 9, max: 10 })
    );

    // Right old PIN succeeds; key file bytes do NOT change.
    assert_eq!(ks.change_pin(TEST_PIN, "5678"), Ok(()));
    let mut st = ks.into_storage();
    assert_eq!(
        st.read("keystore/reckless.abandon").unwrap().as_slice(),
        LEGACY_KEY_FILE,
        "change_pin must not re-encrypt key files"
    );
    assert_ne!(
        st.read("keystore/enc_secret").unwrap().as_slice(),
        LEGACY_ENC_SECRET,
        "enc_secret must be re-wrapped under new PIN"
    );

    // Reopen: old PIN fails, new PIN unlocks and loads original words.
    let mut ks2 = FlashKeyStore::new(st, FixedSeq::from(0x60));
    assert_eq!(
        ks2.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: vec![String::from(KEY_NAME)],
        })
    );
    assert_eq!(
        ks2.verify(TEST_PIN),
        Ok(Attempt::Wrong { left: 9, max: 10 })
    );
    assert_eq!(ks2.verify("5678"), Ok(Attempt::Verified));
    assert_eq!(ks2.load_words(KEY_NAME).unwrap().as_str(), TEST_MNEMONIC);
}

/// Holds to section 2.4 & threat T8:
/// - `MemoryKeyStore` implements the full keystore in RAM and records placeholder journal lines
///   without leaking any byte of the PIN, words, `secret`, or `enc_secret`.
/// - `AbsentKeyStore` answers `Fresh`, keeps nothing, and journals every `set_pin` / `change_pin`
///   without logging the PIN.
/// - `Debug` output of `FlashKeyStore` and `MemoryKeyStore` never prints secret bytes.
#[test]
fn memory_and_absent_keystores_journal_without_leaking_secrets() {
    let secret_pin = "424242";

    // 1. MemoryKeyStore
    let mut mem = MemoryKeyStore::new(FixedSeq::from(0x33));
    assert_eq!(mem.open(), Ok(Opened::Fresh));
    assert_eq!(mem.set_pin(secret_pin), Ok(()));
    assert_eq!(mem.save_words("wallet1", TEST_MNEMONIC), Ok(()));
    assert_eq!(mem.files(), Ok(vec![String::from("wallet1")]));
    mem.lock();
    assert_eq!(mem.load_words("wallet1"), Err(KeystoreError::Locked));
    assert_eq!(
        mem.verify("000000"),
        Ok(Attempt::Wrong { left: 9, max: 10 })
    );
    assert_eq!(mem.verify(secret_pin), Ok(Attempt::Verified));
    assert_eq!(mem.load_words("wallet1").unwrap().as_str(), TEST_MNEMONIC);
    assert_eq!(mem.remove("wallet1"), Ok(()));
    assert_eq!(mem.files(), Ok(vec![]));

    let mem_journal = mem.fallbacks();
    assert!(
        mem_journal
            .iter()
            .any(|f| f.kind == FallbackKind::Placeholder && f.asked == "keystore"),
        "MemoryKeyStore must announce itself in the journal: {mem_journal:?}"
    );
    let mem_debug = format!("{mem:?} {mem_journal:?}");
    assert!(
        !mem_debug.contains(secret_pin),
        "PIN leaked in debug/journal"
    );
    assert!(
        !mem_debug.contains("abandon"),
        "mnemonic leaked in debug/journal"
    );

    // 2. AbsentKeyStore
    let mut absent = AbsentKeyStore::new();
    assert_eq!(absent.open(), Ok(Opened::Fresh));
    assert_eq!(absent.set_pin(secret_pin), Ok(()));
    assert_eq!(absent.set_pin("999999"), Ok(()));
    assert_eq!(absent.verify(secret_pin), Err(KeystoreError::Absent));
    assert_eq!(
        absent.save_words("k", TEST_MNEMONIC),
        Err(KeystoreError::Absent)
    );
    assert_eq!(absent.load_words("k"), Err(KeystoreError::Absent));
    assert_eq!(absent.files(), Ok(vec![]));
    assert_eq!(absent.wipe(), Ok(()));

    let abs_journal = absent.fallbacks();
    assert!(
        abs_journal
            .iter()
            .any(|f| f.asked == "keystore" && f.what == "no keystore"),
        "AbsentKeyStore must identify itself in journal: {abs_journal:?}"
    );
    let set_pin_lines: Vec<_> = abs_journal
        .iter()
        .filter(|f| f.asked == "keystore.set_pin")
        .collect();
    assert_eq!(
        set_pin_lines.len(),
        2,
        "AbsentKeyStore must journal EVERY set_pin call: {abs_journal:?}"
    );
    let abs_debug = format!("{absent:?} {abs_journal:?}");
    assert!(
        !abs_debug.contains(secret_pin),
        "PIN leaked in AbsentKeyStore"
    );
    assert!(
        !abs_debug.contains("999999"),
        "PIN leaked in AbsentKeyStore"
    );

    // 3. FlashKeyStore Debug redaction
    let mut flash = FlashKeyStore::new(golden_card(), FixedSeq::from(0));
    assert!(matches!(flash.open(), Ok(Opened::Locked { .. })));
    assert_eq!(flash.verify(TEST_PIN), Ok(Attempt::Verified));
    let flash_debug = format!("{flash:?}");
    assert!(
        !flash_debug.contains("00010203"),
        "secret leaked in FlashKeyStore Debug"
    );
    assert!(
        !flash_debug.contains("40414243"),
        "enc_secret leaked in FlashKeyStore Debug"
    );
}

/// Holds to threat T7 & fail-closed design: a locked keystore refuses `set_pin`, `save_words`,
/// `load_words`, and `remove`, and invalid/path-traversal key names are refused.
#[test]
fn locked_keystore_refuses_set_pin_save_load_and_remove() {
    let mut ks = FlashKeyStore::new(golden_card(), FixedSeq::from(0x10));
    assert!(matches!(ks.open(), Ok(Opened::Locked { .. })));

    assert_eq!(ks.set_pin("0000"), Err(KeystoreError::Locked));
    assert_eq!(
        ks.save_words("x", TEST_MNEMONIC),
        Err(KeystoreError::Locked)
    );
    assert_eq!(ks.load_words(KEY_NAME), Err(KeystoreError::Locked));
    assert_eq!(ks.remove(KEY_NAME), Err(KeystoreError::Locked));

    // Unlock and verify path traversal / invalid names are rejected.
    assert_eq!(ks.verify(TEST_PIN), Ok(Attempt::Verified));
    for bad in ["", ".", "..", "../pin", "a/b", "a\\b", "foo.tmp", "tmp"] {
        assert_eq!(
            ks.save_words(bad, TEST_MNEMONIC),
            Err(KeystoreError::InvalidName),
            "bad key name {bad:?} must be rejected"
        );
    }

    // Unlocked too, a PIN that is set is not replaced: the old one is asked (`ram.py:351-365`).
    assert_eq!(ks.set_pin("0000"), Err(KeystoreError::PinSet));
    assert_eq!(ks.verify("0000"), Ok(Attempt::Wrong { left: 9, max: 10 }));
    assert_eq!(ks.change_pin(TEST_PIN, "5678"), Ok(()));
}

/// S4 gives the model `Box<dyn KeyStore>` (`docs/research/2026-12-13-keystore-at-rest.md`,
/// slice S4): the trait takes a trait object, and every keystore is `Send`, also there.
#[test]
fn every_keystore_is_send_and_works_behind_the_trait_object() {
    fn assert_send<T: Send>() {}
    assert_send::<FlashKeyStore<MemoryCard, FixedSeq>>();
    assert_send::<MemoryKeyStore<FixedSeq>>();
    assert_send::<AbsentKeyStore>();
    assert_send::<Box<dyn KeyStore>>();

    let mut keystores: Vec<Box<dyn KeyStore>> = vec![
        Box::new(MemoryKeyStore::new(FixedSeq::from(0x11))),
        Box::new(AbsentKeyStore::new()),
        Box::new(FlashKeyStore::new(golden_card(), FixedSeq::from(0x12))),
    ];
    assert_eq!(keystores[0].open(), Ok(Opened::Fresh));
    assert_eq!(keystores[1].open(), Ok(Opened::Fresh));
    assert_eq!(
        keystores[2].open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: vec![String::from(KEY_NAME)],
        })
    );
    assert_eq!(keystores[2].verify(TEST_PIN), Ok(Attempt::Verified));
    assert_eq!(
        keystores[2].load_words(KEY_NAME).unwrap().as_str(),
        TEST_MNEMONIC
    );
    keystores[2].lock();
    assert_eq!(
        keystores[2].load_words(KEY_NAME),
        Err(KeystoreError::Locked)
    );
    assert_eq!(keystores[0].set_pin("4242"), Ok(()));
    assert_eq!(keystores[1].set_pin("4242"), Ok(()));
}

/// Holds to threat T4 and the power-cut rules of the design: a temporary file (`<name>.tmp`)
/// that a write or a wipe which lost power left in the folder is never a key file. Where the
/// keystore starts fresh it is taken off; beside a whole locked keystore it is left alone
/// until the next write of that name.
#[test]
fn temporary_files_left_by_a_cut_are_taken_off_where_the_keystore_starts_fresh() {
    // 1. Only a cut `secret.tmp`: the first boot lost power while writing the secret.
    let mut card = MemoryCard::new();
    card.write("keystore/secret.tmp", LEGACY_SECRET).unwrap();
    let mut ks = FlashKeyStore::new(card, FixedSeq::from(0x10));
    assert_eq!(ks.open(), Ok(Opened::Fresh));
    let mut card = ks.into_storage();
    assert_eq!(card.exists("keystore/secret.tmp"), Ok(false));
    assert_eq!(card.exists("keystore/secret"), Ok(true));
    assert_eq!(card.exists("keystore/pin"), Ok(true));

    // 2. A cut key file beside a `secret` whose `pin` is gone and which has no `enc_secret`.
    let mut card = MemoryCard::new();
    card.write("keystore/secret", LEGACY_SECRET).unwrap();
    card.write("keystore/reckless.abandon.tmp", LEGACY_KEY_FILE)
        .unwrap();
    let mut ks = FlashKeyStore::new(card, FixedSeq::from(0x20));
    assert_eq!(ks.open(), Ok(Opened::Fresh));
    assert_eq!(ks.files(), Ok(vec![]));
    assert_eq!(
        ks.into_storage().exists("keystore/reckless.abandon.tmp"),
        Ok(false)
    );

    // 3. The same cut file beside the whole locked keystore: not a key file, not touched.
    let mut card = golden_card();
    card.write("keystore/reckless.abandon.tmp", LEGACY_KEY_FILE)
        .unwrap();
    let mut ks = FlashKeyStore::new(card, FixedSeq::from(0x30));
    assert_eq!(
        ks.open(),
        Ok(Opened::Locked {
            left: 10,
            max: 10,
            files: vec![String::from(KEY_NAME)],
        })
    );
    assert!(ks
        .into_storage()
        .exists("keystore/reckless.abandon.tmp")
        .unwrap());
}

// ------------------------------------------------------------------------------------------------
// S6-a2 of #338: the review of #560, N3 and N2, at the seam of the storage.
// ------------------------------------------------------------------------------------------------

/// A storage that answers every call but the erase with one error, and says what it was
/// asked: a card behind a device that did not answer (the card of the port answers `Failed`
/// for a read the device refused), or one whose bytes were read and are no volume
/// (`Corrupt`). The erase answers `Ok`.
struct Answering {
    answer: StorageError,
    asked: Vec<&'static str>,
}

impl Storage for Answering {
    fn present(&mut self) -> bool {
        true
    }

    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        self.asked.push("list");
        Err(self.answer.clone())
    }

    fn list_dir(&mut self, _: &str) -> Result<Vec<Entry>, StorageError> {
        self.asked.push("list_dir");
        Err(self.answer.clone())
    }

    fn exists(&mut self, _: &str) -> Result<bool, StorageError> {
        self.asked.push("exists");
        Err(self.answer.clone())
    }

    fn read(&mut self, _: &str) -> Result<Vec<u8>, StorageError> {
        self.asked.push("read");
        Err(self.answer.clone())
    }

    fn write(&mut self, _: &str, _: &[u8]) -> Result<(), StorageError> {
        self.asked.push("write");
        Err(self.answer.clone())
    }

    fn remove(&mut self, _: &str) -> Result<(), StorageError> {
        self.asked.push("remove");
        Err(self.answer.clone())
    }

    fn erase_media(&mut self, _: Erased) -> Result<(), StorageError> {
        self.asked.push("erase_media");
        Ok(())
    }
}

/// S6-a2 of #338 (the review of #560, N3): the start asks the storage for the folder of
/// the keystore, and what the answer is decides what follows. `Corrupt`: the bytes were
/// read, and make no volume the device can use; the storage is erased and a keystore
/// without a PIN is made on it (G8 of the design). Any other error, `Failed` first: the
/// device did not answer, and nothing is known of what it holds, so nothing is wiped: to
/// wipe there would be to erase a keystore that may be whole, for a card pulled at the
/// wrong moment. The legacy makes the same difference at its mount: `FR_NO_FILESYSTEM`
/// formats, `FR_DISK_ERR` does not (`init_flash_fs_part`, ports/stm32/main.c:270-286).
#[test]
fn a_storage_that_does_not_answer_at_the_start_is_an_error_and_nothing_is_erased() {
    // 1. the device did not answer: the error, and the erase is not asked
    for answer in [
        StorageError::Failed(String::from("IO error: the card did not answer")),
        StorageError::Busy,
    ] {
        let mut ks = FlashKeyStore::new(
            Answering {
                answer: answer.clone(),
                asked: Vec::new(),
            },
            FixedSeq::from(0x10),
        );
        assert_eq!(ks.open(), Err(KeystoreError::Storage(answer)));
        assert_eq!(
            ks.into_storage().asked,
            ["list_dir"],
            "nothing was erased, and no file was touched"
        );
    }

    // and the keystore stays closed: it lists nothing, and wipes nothing
    let mut ks = FlashKeyStore::new(
        Answering {
            answer: StorageError::Failed(String::from("IO error: the card did not answer")),
            asked: Vec::new(),
        },
        FixedSeq::from(0x20),
    );
    assert_eq!(
        ks.open(),
        Err(KeystoreError::Storage(StorageError::Failed(String::from(
            "IO error: the card did not answer"
        ))))
    );
    assert_eq!(ks.files(), Err(KeystoreError::NotOpened));

    // 2. the bytes were read, and are no volume: erased first, then a keystore without a
    //    PIN is made (the stand-in refuses the write of its secret: the keystore stays
    //    wiped, and closed to a PIN)
    let mut ks = FlashKeyStore::new(
        Answering {
            answer: StorageError::Corrupt,
            asked: Vec::new(),
        },
        FixedSeq::from(0x30),
    );
    assert_eq!(ks.open(), Ok(Opened::Corrupt));
    assert_eq!(
        ks.into_storage().asked,
        ["list_dir", "erase_media", "write"],
        "the erase is asked before anything is written on the volume"
    );
}

/// What the medium behind a taped card answers the erase: a medium with an erase,
/// everything gone at once; one without, the refusal of every card of the characterization;
/// and one whose erase was attempted and failed, the medium between its two states. The
/// last failed with the words the refusal wore before it was a variant: it is still a
/// failed erase.
#[derive(Clone, Copy)]
enum Medium {
    Erased,
    Refused,
    Failed,
    FailedSayingWhatTheRefusalSaid,
}

/// A card in memory behind a tape that says each call the keystore made of it.
struct Taped {
    card: MemoryCard,
    medium: Medium,
    tape: Vec<String>,
}

impl Storage for Taped {
    fn present(&mut self) -> bool {
        true
    }

    fn list(&mut self) -> Result<Vec<Entry>, StorageError> {
        self.tape.push(String::from("list"));
        self.card.list()
    }

    fn list_dir(&mut self, path: &str) -> Result<Vec<Entry>, StorageError> {
        self.tape.push(format!("list_dir {path}"));
        self.card.list_dir(path)
    }

    fn exists(&mut self, name: &str) -> Result<bool, StorageError> {
        self.tape.push(format!("exists {name}"));
        self.card.exists(name)
    }

    fn read(&mut self, name: &str) -> Result<Vec<u8>, StorageError> {
        self.tape.push(format!("read {name}"));
        self.card.read(name)
    }

    fn write(&mut self, name: &str, data: &[u8]) -> Result<(), StorageError> {
        self.tape.push(format!("write {name}"));
        self.card.write(name, data)
    }

    fn remove(&mut self, name: &str) -> Result<(), StorageError> {
        self.tape.push(format!("remove {name}"));
        self.card.remove(name)
    }

    fn erase_media(&mut self, erased: Erased) -> Result<(), StorageError> {
        self.tape.push(format!("erase_media {erased:?}"));
        match self.medium {
            Medium::Erased => {
                self.card = MemoryCard::new();
                Ok(())
            }
            Medium::Refused => Err(StorageError::CannotErase),
            Medium::Failed => Err(StorageError::Failed(String::from("the erase failed"))),
            Medium::FailedSayingWhatTheRefusalSaid => Err(StorageError::Failed(String::from(
                "this card cannot be erased",
            ))),
        }
    }
}

/// A keystore of the legacy's fixture on a card that holds a file beside it, behind a tape.
fn taped(medium: Medium) -> Taped {
    let mut card = golden_card();
    card.write("Default.json", b"{}").unwrap();
    Taped {
        card,
        medium,
        tape: Vec::new(),
    }
}

fn opens(ks: &mut FlashKeyStore<Taped, FixedSeq>) -> usize {
    assert!(
        matches!(ks.open(), Ok(Opened::Locked { left: 10, .. })),
        "a keystore behind its PIN"
    );
    ks.storage_mut().tape.len()
}

/// S6-a2 of #338 (the review of #560, N2): the wipe asks the erase first. On a medium with
/// an erase that is the whole of it: no file is listed, taken off or written before the
/// medium is erased, so that a loss of power in the wipe never leaves the bytes of the
/// keystore on a volume that does not ask for their PIN. Only where the medium refuses, for
/// it has no erase, are the folder and everything beside it taken off one by one, as the
/// wipe did before, the bytes staying in the medium. An erase that was attempted and failed
/// is the error of the storage, and nothing else is done — whatever its text: before the
/// second prerequisite of S6-b the refusal was known by its words, and an erase that failed
/// saying them was taken for the refusal.
#[test]
fn the_wipe_asks_the_erase_first_and_takes_no_file_off_where_the_medium_is_erased() {
    // 1. a medium with an erase: the erase is the whole of the wipe, behind a PIN or not
    for opened in [true, false] {
        let mut ks = FlashKeyStore::new(taped(Medium::Erased), FixedSeq::from(0x10));
        let at = if opened { opens(&mut ks) } else { 0 };
        assert_eq!(ks.wipe(), Ok(()), "opened: {opened}");
        let mut card = ks.into_storage();
        assert_eq!(
            card.tape[at..],
            [String::from("erase_media Volume")],
            "opened: {opened}: nothing is listed, taken off or written before the erase"
        );
        assert_eq!(
            card.card.list(),
            Ok(vec![]),
            "opened: {opened}: nothing stays"
        );
    }

    // 2. a medium without an erase: the refusal, then the files taken off one by one
    let mut ks = FlashKeyStore::new(taped(Medium::Refused), FixedSeq::from(0x20));
    let at = opens(&mut ks);
    assert_eq!(ks.wipe(), Ok(()));
    let mut card = ks.into_storage();
    assert_eq!(
        card.tape[at..],
        [
            "erase_media Volume",
            "list",
            "remove Default.json",
            "list_dir keystore",
            "remove keystore/enc_secret",
            "remove keystore/pin",
            "remove keystore/reckless.abandon",
            "remove keystore/secret",
            "remove keystore",
        ],
        "the refusal, then everything off"
    );
    assert_eq!(card.card.list(), Ok(vec![]));

    // 3. an erase that failed: the error of the storage, and nothing else
    let mut ks = FlashKeyStore::new(taped(Medium::Failed), FixedSeq::from(0x30));
    let at = opens(&mut ks);
    assert_eq!(
        ks.wipe(),
        Err(KeystoreError::Storage(StorageError::Failed(String::from(
            "the erase failed"
        ))))
    );
    let mut card = ks.into_storage();
    assert_eq!(card.tape[at..], [String::from("erase_media Volume")]);
    assert_eq!(
        card.card.list().unwrap().len(),
        2,
        "the file beside the keystore and the folder of the keystore are still there"
    );
    assert_eq!(card.card.list_dir("keystore").unwrap().len(), 4);

    // 4. an erase that failed saying what the refusal says: a failed erase still — the
    //    error of the storage, and nothing else; no file taken off one by one
    let mut ks = FlashKeyStore::new(
        taped(Medium::FailedSayingWhatTheRefusalSaid),
        FixedSeq::from(0x40),
    );
    let at = opens(&mut ks);
    assert_eq!(
        ks.wipe(),
        Err(KeystoreError::Storage(StorageError::Failed(String::from(
            "this card cannot be erased"
        ))))
    );
    let mut card = ks.into_storage();
    assert_eq!(
        card.tape[at..],
        [String::from("erase_media Volume")],
        "the erase alone: no file listed or taken off"
    );
    assert_eq!(
        card.card.list().unwrap().len(),
        2,
        "the file beside the keystore and the folder of the keystore are still there"
    );
    assert_eq!(
        card.card.list_dir("keystore").unwrap().len(),
        4,
        "the files of the keystore are still there"
    );
}

// ------------------------------------------------------------------------------------------------
// S6-b of #338, item 3: what the factory reset of the console answers when the erase fails.
// ------------------------------------------------------------------------------------------------

/// S6-b of #338, item 3: what `!wipe` answers when the erase fails. The factory reset asks
/// the medium for `Blank`, once. A medium that has no erase refuses, and the wipe stands for
/// the erase (`a_storage_that_cannot_be_erased_refuses_and_the_wipe_stands_for_the_erase`).
/// An erase that was attempted and failed is the error of the storage, and nothing else is
/// done: no wipe stands for it, so no second erase is asked and no volume is made where
/// blank was asked, and no file is taken off. The memory of the keystore is cleared,
/// whatever the medium answers. Before this the failed erase fell to the wipe, which asked
/// the erase again, for a volume.
#[test]
fn a_failed_erase_of_the_factory_reset_is_the_error_and_nothing_else_is_done() {
    let mut ks = FlashKeyStore::new(taped(Medium::Failed), FixedSeq::from(0x50));
    let at = opens(&mut ks);
    assert!(
        ks.auth_word("").is_some(),
        "the secret of the keystore is in the memory, locked or not"
    );

    assert_eq!(
        ks.erase_media(),
        Err(KeystoreError::Storage(StorageError::Failed(String::from(
            "the erase failed"
        )))),
        "the error of the storage"
    );
    assert_eq!(
        ks.auth_word(""),
        None,
        "the secret is not in the memory any more, whatever the medium answered"
    );
    assert_eq!(
        ks.files(),
        Err(KeystoreError::NotOpened),
        "and the keystore is closed"
    );

    let mut card = ks.into_storage();
    assert_eq!(
        card.tape[at..],
        [String::from("erase_media Blank")],
        "asked for Blank once and for a volume never: nothing else was asked"
    );
    assert_eq!(
        card.card.list().unwrap().len(),
        2,
        "the file beside the keystore and the folder of the keystore are still there"
    );
    assert_eq!(
        card.card.list_dir("keystore").unwrap().len(),
        4,
        "the files of the keystore are still there"
    );
}
