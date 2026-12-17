use std::collections::BTreeMap;

use base64::engine::general_purpose::STANDARD;
use base64::Engine as _;
use bitcoin::hashes::Hash as _;
use bitcoin::secp256k1::ecdsa::{RecoverableSignature, RecoveryId};
use bitcoin::secp256k1::{Message, Secp256k1};
use specte_crypto::{OsEntropy, RealCrypto};
use specte_model::{Action, Crypto, Model, RandomBytes, Spec, SystemClock, Var};
use specte_satochip::mock::MockCard;
use specte_satochip::SatochipKey;
use specte_wallet::mnemonic;
use specte_wallet::network::Network;
use specte_wallet::psbt;

const SPEC: &str = include_str!("../../model/spec.json");
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

struct DetRandom(u8);

impl RandomBytes for DetRandom {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        for b in bytes.iter_mut() {
            self.0 = self.0.wrapping_mul(31).wrapping_add(7);
            *b = self.0;
        }
        true
    }
}

fn example_psbt_b64() -> String {
    let spec = serde_json::from_str::<serde_json::Value>(SPEC).expect("spec");
    spec["commands"]["sign"]["example"]["request"]
        .as_str()
        .expect("request")
        .strip_prefix("sign ")
        .expect("sign prefix")
        .to_string()
}

fn host_answer(model: &mut Model, request: &str, confirm: Option<&str>) -> String {
    model.host(request, confirm).expect("host");
    model.host_result.clone().expect("host_result")
}

fn boot_with_card(card: MockCard) -> Model {
    let key = SatochipKey::new(card, DetRandom(1));
    let crypto = RealCrypto::with_card(Network::Regtest, Some(Box::new(OsEntropy)), Box::new(key));
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".to_string()));
    Model::with_crypto(
        Spec::load(),
        "boot",
        vars,
        Box::new(SystemClock),
        Box::new(crypto),
    )
}

#[test]
fn seeded_card_full_device_lifecycle() {
    let seed = mnemonic::to_seed(WORDS, "").expect("seed");
    let card = MockCard::v014(&seed, b"1234");
    let mut model = boot_with_card(card);

    // 1. Boots directly onto pin.enter with 5 attempts from the card; host is locked.
    assert_eq!(model.state, "pin.enter");
    assert_eq!(model.vars.get("attempts_left"), Some(&Var::Int(5)));
    assert_eq!(
        host_answer(&mut model, "fingerprint", None),
        "error: Device is locked"
    );

    // 2. Wrong PIN decrements card tries and shows pin error.
    let snap = model.act(&Action::Pin("9999".into())).expect("wrong pin");
    assert_eq!(snap.state, "alert.pin_error");
    assert_eq!(model.vars.get("attempts_left"), Some(&Var::Int(4)));
    model.act(&Action::Click("OK".into())).expect("ok");
    assert_eq!(model.state, "pin.enter");

    // 3. Correct PIN unlocks the card and jumps straight to menu.main with Default wallet.
    let snap = model.act(&Action::Pin("1234".into())).expect("right pin");
    assert_eq!(snap.state, "menu.main");
    assert_eq!(model.vars.get("mnemonic_loaded"), Some(&Var::Bool(true)));
    assert_eq!(host_answer(&mut model, "fingerprint", None), "73c5da0a");
    assert_eq!(
        host_answer(&mut model, "listwallets", None),
        "[\"Default\"]"
    );

    // 4. xpub derivation matches BIP-84 regtest abandon vector.
    let tpub = host_answer(&mut model, "xpub m/84h/1h/0h", None);
    assert_eq!(
        tpub,
        "tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M"
    );

    // 5. PSBT review + confirm + sign via Satochip card produces a valid, finalizable tx.
    let psbt_b64 = example_psbt_b64();
    let signed_b64 = host_answer(&mut model, &format!("sign {psbt_b64}"), Some("Confirm"));
    assert!(
        !signed_b64.starts_with("error:"),
        "expected signed PSBT, got: {signed_b64}"
    );
    let mut combined =
        psbt::decode(&STANDARD.decode(&psbt_b64).expect("req b64")).expect("req psbt");
    let signed = psbt::decode(&STANDARD.decode(&signed_b64).expect("resp b64")).expect("resp psbt");
    assert!(!signed.inputs[0].partial_sigs.is_empty());
    combined.combine(signed).expect("combine");
    let finalized = psbt::finalize(&combined).expect("finalize");
    let tx = finalized.extract_tx().expect("extract tx");
    assert!(!tx.input[0].witness.is_empty());

    // 6. Message signing via card produces a valid Electrum recoverable signature.
    let msg_sig_b64 = host_answer(
        &mut model,
        "signmessage m/84h/1h/0h/0/0 ascii:hello satochip",
        Some("Confirm"),
    );
    assert!(
        !msg_sig_b64.starts_with("error:"),
        "expected message signature, got: {msg_sig_b64}"
    );
    let raw_sig = STANDARD.decode(&msg_sig_b64).expect("msg sig b64");
    assert_eq!(raw_sig.len(), 65);
    let rec_id = RecoveryId::from_i32(i32::from(raw_sig[0] - 31)).expect("rec id");
    let rec_sig = RecoverableSignature::from_compact(&raw_sig[1..], rec_id).expect("rec sig");
    let secp = Secp256k1::new();
    let expected_pk = specte_wallet::HdKey::from_seed(&seed)
        .unwrap()
        .derive_private_with(
            &specte_wallet::path::parse("m/84h/1h/0h/0/0").unwrap(),
            &secp,
        )
        .unwrap()
        .public_key_with(&secp)
        .unwrap();
    let mut preimage = Vec::new();
    preimage.extend_from_slice(b"\x18Bitcoin Signed Message:\n");
    preimage.push(14);
    preimage.extend_from_slice(b"hello satochip");
    let digest = bitcoin::hashes::sha256d::Hash::hash(&preimage);
    let recovered = secp
        .recover_ecdsa(&Message::from_digest(digest.to_byte_array()), &rec_sig)
        .expect("recover");
    assert_eq!(recovered, expected_pk.inner);

    // 7. Lock device logs out card and refuses host commands until unlocked again.
    model
        .act(&Action::Click("Lock device".into()))
        .expect("lock");
    assert_eq!(model.state, "pin.enter");
    assert_eq!(
        host_answer(&mut model, "fingerprint", None),
        "error: Device is locked"
    );
    model.act(&Action::Pin("1234".into())).expect("unlock");
    assert_eq!(model.state, "menu.main");
    assert_eq!(host_answer(&mut model, "fingerprint", None), "73c5da0a");

    // 8. Change PIN on the device updates the card PIN.
    model
        .act(&Action::Click("Settings".into()))
        .expect("settings");
    model
        .act(&Action::Click("Device settings".into()))
        .expect("dev settings");
    model
        .act(&Action::Click("Change PIN code".into()))
        .expect("change pin");
    assert_eq!(model.state, "pin.change.old");
    model.act(&Action::Pin("1234".into())).expect("old pin");
    assert_eq!(model.state, "pin.setup.choose");
    model.act(&Action::Pin("5678".into())).expect("new pin");
    assert_eq!(model.state, "pin.setup.confirm");
    model.act(&Action::Pin("5678".into())).expect("confirm pin");
    assert_eq!(model.state, "alert.pin_changed");
    model.act(&Action::Click("OK".into())).expect("ok");
    model.act(&Action::Click("Back".into())).expect("back");
    assert_eq!(model.state, "menu.main");
    // Lock and verify old PIN fails, new PIN succeeds.
    model
        .act(&Action::Click("Lock device".into()))
        .expect("lock");
    let wrong = model.act(&Action::Pin("1234".into())).expect("old fails");
    assert_eq!(wrong.state, "alert.pin_error");
    model.act(&Action::Click("OK".into())).expect("ok");
    model.act(&Action::Pin("5678".into())).expect("new works");
    assert_eq!(model.state, "menu.main");

    // 9. Wipe device clears device RAM state without wiping the card seed or PIN.
    model
        .act(&Action::Click("Settings".into()))
        .expect("settings");
    model
        .act(&Action::Click("Device settings".into()))
        .expect("dev settings");
    model
        .act(&Action::Click("Wipe the device".into()))
        .expect("wipe");
    model
        .act(&Action::Click("Confirm".into()))
        .expect("confirm");
    // Card is still set up with PIN 5678 and seed 73c5da0a!
    assert_eq!(model.state, "pin.enter");
    assert_eq!(
        host_answer(&mut model, "fingerprint", None),
        "error: Device is locked"
    );
    model
        .act(&Action::Pin("5678".into()))
        .expect("re-unlock after wipe");
    assert_eq!(model.state, "menu.main");
    assert_eq!(host_answer(&mut model, "fingerprint", None), "73c5da0a");
}

#[test]
fn unseeded_card_provisions_seed_via_device_and_refuses_secret_exports() {
    let mut card = MockCard::v016_fresh();
    // Set up PIN/PUK on the card (as satochip-tool setup does), leaving it unseeded.
    {
        let mut client = specte_satochip::Satochip::new(&mut card, DetRandom(9));
        client.detect().expect("detect");
        client.setup(b"1234", b"123456789012").expect("setup");
    }
    let mut model = boot_with_card(card);
    assert_eq!(model.state, "pin.enter");
    let snap = model.act(&Action::Pin("1234".into())).expect("pin ok");
    assert_eq!(snap.state, "menu.init");

    // Import mnemonic via the host backup command (or device recovery) -> imports onto card.
    model
        .act(&Action::Click("Enter recovery phrase".into()))
        .expect("recover");
    model.act(&Action::Mnemonic(WORDS.into())).expect("words");
    let snap = model.act(&Action::Click("Done".into())).expect("done");
    assert_eq!(snap.state, "menu.main");
    assert_eq!(host_answer(&mut model, "fingerprint", None), "73c5da0a");

    // Secret-exporting flows refuse cleanly because the seed never leaves the card.
    assert!(
        host_answer(&mut model, "slip77", Some("Confirm")).starts_with("error:"),
        "slip77 must refuse for card key"
    );
    model
        .act(&Action::Click("Settings".into()))
        .expect("settings");
    model
        .act(&Action::Click("Show recovery phrase".into()))
        .expect("warn");
    assert!(
        model.act(&Action::Click("Confirm".into())).is_err(),
        "exporting mnemonic phrase must be refused before PIN"
    );
}

#[test]
fn fresh_card_is_refused_with_the_line_that_says_to_set_it_up_from_a_host() {
    let mut model = boot_with_card(MockCard::v016_fresh());
    // no PIN on the card: the device asks for one, as for a keystore of its own
    assert_eq!(model.state, "pin.setup.choose");
    assert!(model.host_closed());
    model.act(&Action::Pin("1234".into())).expect("choose");
    assert_eq!(model.state, "pin.setup.confirm");
    let refused = model.act(&Action::Pin("1234".into())).expect_err("refused");
    assert!(refused.contains("not set up"), "{refused}");
    assert!(refused.contains("satochip-tool"), "{refused}");
    assert!(model.host_closed());
}

#[test]
fn blocked_card_pin_is_an_error_not_a_wipe() {
    let seed = mnemonic::to_seed(WORDS, "").expect("seed");
    let mut model = boot_with_card(MockCard::v014(&seed, b"1234"));
    for left in (1..5).rev() {
        let snap = model.act(&Action::Pin("9999".into())).expect("wrong");
        assert_eq!(snap.state, "alert.pin_error");
        assert_eq!(model.vars.get("attempts_left"), Some(&Var::Int(left)));
        model.act(&Action::Click("OK".into())).expect("ok");
    }
    // the last try: the card blocks its PIN, and nothing of it is wiped
    let snap = model.act(&Action::Pin("9999".into())).expect("wrong");
    assert_eq!(snap.state, "error");
    assert!(model.str_var("error_message").contains("blocked"));
    assert_eq!(
        host_answer(&mut model, "fingerprint", None),
        "error: Device is locked"
    );
    // dismissing the error while locked returns to pin.enter, never menu.main/menu.init
    let back = model.act(&Action::Click("OK".into())).expect("ok");
    assert_eq!(back.state, "pin.enter");
    assert_eq!(
        host_answer(&mut model, "fingerprint", None),
        "error: Device is locked"
    );
}

#[test]
fn words_are_made_for_a_card_without_a_seed_only() {
    // a card without a seed takes the words the device makes
    let mut card = MockCard::v016_fresh();
    {
        let mut client = specte_satochip::Satochip::new(&mut card, DetRandom(9));
        client.detect().expect("detect");
        client.setup(b"1234", b"123456789012").expect("setup");
    }
    let mut model = boot_with_card(card);
    model.act(&Action::Pin("1234".into())).expect("pin ok");
    let snap = model
        .act(&Action::Click("Generate new key".into()))
        .expect("the words");
    assert_eq!(snap.state, "mnemonic.new");
    let shown = model.str_var("new key words");
    assert!(
        [12usize, 24].contains(&shown.split(' ').count()),
        "the words of BIP-39 are shown: {shown}"
    );
    assert_ne!(shown, WORDS);
    let snap = model.act(&Action::Click("Done".into())).expect("done");
    assert_eq!(snap.state, "menu.main");
    assert_ne!(host_answer(&mut model, "fingerprint", None), "73c5da0a");

    // a card with a seed is the key: no words are made for it, locked or not
    let seed = mnemonic::to_seed(WORDS, "").expect("seed");
    let key = SatochipKey::new(MockCard::v014(&seed, b"1234"), DetRandom(1));
    let mut crypto =
        RealCrypto::with_card(Network::Regtest, Some(Box::new(OsEntropy)), Box::new(key));
    assert_eq!(
        crypto.generate(24),
        Err("error: Device is locked".to_string())
    );
    assert!(matches!(
        crypto.verify_pin("1234"),
        Some(specte_model::PinOutcome::Verified { loaded: true })
    ));
    assert_eq!(
        crypto.generate(24),
        Err("error: The smartcard has a seed already".to_string())
    );
}

struct SharedSlot {
    card: std::sync::Arc<std::sync::Mutex<Option<MockCard>>>,
    wrapped_on_swapped: std::sync::Arc<std::sync::atomic::AtomicUsize>,
    counting: std::sync::Arc<std::sync::atomic::AtomicBool>,
}

impl specte_smartcard::CardTransport for SharedSlot {
    fn transmit(
        &mut self,
        apdu: &[u8],
    ) -> Result<specte_smartcard::ApduResponse, specte_smartcard::TransportError> {
        if self.counting.load(std::sync::atomic::Ordering::SeqCst)
            && apdu.get(1) == Some(&specte_satochip::protocol::ins::PROCESS_SECURE_CHANNEL)
        {
            self.wrapped_on_swapped
                .fetch_add(1, std::sync::atomic::Ordering::SeqCst);
        }
        let mut guard = self.card.lock().expect("slot lock");
        let card = guard
            .as_mut()
            .ok_or(specte_smartcard::TransportError::CardAbsent)?;
        card.transmit(apdu)
    }

    fn reset(&mut self) -> Result<Vec<u8>, specte_smartcard::TransportError> {
        let mut guard = self.card.lock().expect("slot lock");
        let card = guard
            .as_mut()
            .ok_or(specte_smartcard::TransportError::CardAbsent)?;
        card.reset()
    }
}

/// A device over a card the test can take out of its seat and put back: the model, the
/// card in the slot, whether the slot counts the commands it wraps (for a card that must
/// not be given the PIN), and what it counted.
type InTheSlot = (
    Model,
    std::sync::Arc<std::sync::Mutex<Option<MockCard>>>,
    std::sync::Arc<std::sync::atomic::AtomicBool>,
    std::sync::Arc<std::sync::atomic::AtomicUsize>,
);

fn boot_with_slot(card: MockCard) -> InTheSlot {
    let slot_card = std::sync::Arc::new(std::sync::Mutex::new(Some(card)));
    let counting = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
    let wrapped = std::sync::Arc::new(std::sync::atomic::AtomicUsize::new(0));
    let transport = SharedSlot {
        card: slot_card.clone(),
        wrapped_on_swapped: wrapped.clone(),
        counting: counting.clone(),
    };
    let key = SatochipKey::new(transport, DetRandom(1));
    let crypto = RealCrypto::with_card(Network::Regtest, Some(Box::new(OsEntropy)), Box::new(key));
    let mut vars = BTreeMap::new();
    vars.insert("network".to_string(), Var::Str("regtest".to_string()));
    let model = Model::with_crypto(
        Spec::load(),
        "boot",
        vars,
        Box::new(SystemClock),
        Box::new(crypto),
    );
    (model, slot_card, counting, wrapped)
}

#[test]
fn card_absent_or_invalid_pin_length_shows_error_not_blocked_and_ok_returns_to_pin_enter() {
    let seed = mnemonic::to_seed(WORDS, "").expect("seed");
    let (mut model, slot_card, _, _) = boot_with_slot(MockCard::v014(&seed, b"1234"));
    assert_eq!(model.state, "pin.enter");
    assert_eq!(model.vars.get("attempts_left"), Some(&Var::Int(5)));

    // 1. Policy error (short PIN): distinct error screen, attempts_left untouched, OK -> pin.enter.
    let snap = model.act(&Action::Pin("12".into())).expect("short pin");
    assert_eq!(snap.state, "error");
    assert!(!model.str_var("error_message").contains("blocked"));
    assert_eq!(model.vars.get("attempts_left"), Some(&Var::Int(5)));
    let back = model.act(&Action::Click("OK".into())).expect("ok");
    assert_eq!(back.state, "pin.enter");

    // 2. Card pulled before PIN entry: distinct error screen, not blocked, OK -> pin.enter.
    let removed = slot_card.lock().unwrap().take().unwrap();
    let snap = model.act(&Action::Pin("1234".into())).expect("absent");
    assert_eq!(snap.state, "error");
    assert!(!model.str_var("error_message").contains("blocked"));
    let back = model.act(&Action::Click("OK".into())).expect("ok");
    assert_eq!(back.state, "pin.enter");
    assert_eq!(
        host_answer(&mut model, "fingerprint", None),
        "error: Device is locked"
    );

    // 3. Card re-inserted: unlocks normally.
    *slot_card.lock().unwrap() = Some(removed);
    let snap = model.act(&Action::Pin("1234".into())).expect("unlock");
    assert_eq!(snap.state, "menu.main");
    assert_eq!(host_answer(&mut model, "fingerprint", None), "73c5da0a");
}

#[test]
fn card_removal_mid_session_locks_host_and_returns_ui_to_pin_enter() {
    let seed = mnemonic::to_seed(WORDS, "").expect("seed");
    let (mut model, slot_card, _, _) = boot_with_slot(MockCard::v014(&seed, b"1234"));
    model.act(&Action::Pin("1234".into())).expect("unlock");
    assert_eq!(model.state, "menu.main");
    assert_eq!(host_answer(&mut model, "fingerprint", None), "73c5da0a");

    // Pull the card mid-session: an uncached card-touching host call fails and invalidates the
    // session.
    let removed = slot_card.lock().unwrap().take().unwrap();
    let xpub_err = host_answer(&mut model, "xpub m/84h/1h/1h", None);
    assert!(xpub_err.starts_with("error:"), "got: {xpub_err}");

    // Immediately afterward, even cached host commands see the device as locked.
    assert_eq!(
        host_answer(&mut model, "fingerprint", None),
        "error: Device is locked"
    );

    // And the next UI action forces the model back to pin.enter.
    let snap = model
        .act(&Action::Click("Settings".into()))
        .expect("locked redirect");
    assert_eq!(snap.state, "pin.enter");

    // Re-insert the card and re-verify PIN: session recovers cleanly.
    *slot_card.lock().unwrap() = Some(removed);
    let snap = model.act(&Action::Pin("1234".into())).expect("re-unlock");
    assert_eq!(snap.state, "menu.main");
    assert_eq!(host_answer(&mut model, "fingerprint", None), "73c5da0a");
}

#[test]
fn card_taken_while_the_transaction_is_on_screen_signs_nothing_and_says_so() {
    let seed = mnemonic::to_seed(WORDS, "").expect("seed");
    let (mut model, slot_card, _, _) = boot_with_slot(MockCard::v014(&seed, b"1234"));
    model.act(&Action::Pin("1234".into())).expect("unlock");
    assert_eq!(model.state, "menu.main");

    // The transaction is on its review, and the card leaves its reader.
    let psbt_b64 = example_psbt_b64();
    model
        .host_begin(&format!("sign {psbt_b64}"))
        .expect("the request begins");
    while model.state != "tx.confirm" {
        model
            .act(&Action::Click("Confirm".into()))
            .expect("a step of the request");
    }
    let removed = slot_card.lock().unwrap().take().unwrap();

    // The user confirms: nothing is signed. The host hears the card, not a wallet that
    // would have no key, and the panel says that nothing was signed.
    let snap = model
        .act(&Action::Click("Confirm".into()))
        .expect("confirm without the card");
    let answer = model.host_result.clone().expect("the answer");
    assert!(answer.starts_with("error: "), "got: {answer}");
    assert!(
        !answer.contains("didn't add any signatures"),
        "the line of a wallet without a key: {answer}"
    );
    assert_eq!(snap.state, "error");
    assert_eq!(
        model.vars.get("error_title"),
        Some(&Var::Str("Smartcard error".to_string()))
    );
    let message = match model.vars.get("error_message") {
        Some(Var::Str(text)) => text.clone(),
        other => panic!("error_message is not a string: {other:?}"),
    };
    assert!(
        message.starts_with("Nothing was signed ("),
        "got: {message}"
    );
    assert!(
        message.ends_with("Put the card back and enter its PIN."),
        "got: {message}"
    );

    // The OK of the alert goes to the PIN, and the device is locked from then on.
    let snap = model.act(&Action::Click("OK".into())).expect("ok");
    assert_eq!(snap.state, "pin.enter");
    assert_eq!(
        host_answer(&mut model, "fingerprint", None),
        "error: Device is locked"
    );

    // The card is back and its PIN is given: the request signs.
    *slot_card.lock().unwrap() = Some(removed);
    let snap = model.act(&Action::Pin("1234".into())).expect("unlock again");
    assert_eq!(snap.state, "menu.main");
    let signed = host_answer(&mut model, &format!("sign {psbt_b64}"), Some("Confirm"));
    assert!(
        !signed.starts_with("error:"),
        "expected a signed PSBT, got: {signed}"
    );
}

#[test]
fn swapped_card_is_refused_on_unlock_before_pin_is_sent() {
    let seed = mnemonic::to_seed(WORDS, "").expect("seed");
    let (mut model, slot_card, counting, wrapped) = boot_with_slot(MockCard::v014(&seed, b"1234"));
    model.act(&Action::Pin("1234".into())).expect("unlock");
    assert_eq!(model.state, "menu.main");
    model
        .act(&Action::Click("Lock device".into()))
        .expect("lock");
    assert_eq!(model.state, "pin.enter");

    // Swap in a different card (different authentikey, even with the same PIN).
    let mut intruder = MockCard::v014(&seed, b"1234");
    intruder.another_authentikey();
    let original = slot_card.lock().unwrap().replace(intruder).unwrap();
    counting.store(true, std::sync::atomic::Ordering::SeqCst);

    let snap = model.act(&Action::Pin("1234".into())).expect("refused");
    assert_eq!(snap.state, "error");
    assert_eq!(
        wrapped.load(std::sync::atomic::Ordering::SeqCst),
        0,
        "PIN must never be transmitted to a card whose authentikey fails handshake"
    );
    let back = model.act(&Action::Click("OK".into())).expect("ok");
    assert_eq!(back.state, "pin.enter");
    assert_eq!(
        host_answer(&mut model, "fingerprint", None),
        "error: Device is locked"
    );

    // Restore original card: unlocks cleanly.
    counting.store(false, std::sync::atomic::Ordering::SeqCst);
    *slot_card.lock().unwrap() = Some(original);
    let snap = model.act(&Action::Pin("1234".into())).expect("unlock");
    assert_eq!(snap.state, "menu.main");
    assert_eq!(host_answer(&mut model, "fingerprint", None), "73c5da0a");
}

#[test]
fn card_authentikey_persistence_hook_refuses_other_card_at_first_unlock() {
    let seed = mnemonic::to_seed(WORDS, "").expect("seed");
    let card_a = MockCard::v014(&seed, b"1234");
    let pinned_ak = card_a.authentikey_public();

    let mut card_b = MockCard::v014(&seed, b"1234");
    card_b.another_authentikey();
    let key = SatochipKey::new(card_b, DetRandom(1));
    let mut crypto =
        RealCrypto::with_card(Network::Regtest, Some(Box::new(OsEntropy)), Box::new(key));
    crypto.pin_card_authentikey(pinned_ak);
    assert_eq!(crypto.card_authentikey(), Some(pinned_ak));

    assert!(matches!(
        crypto.verify_pin("1234"),
        Some(specte_model::PinOutcome::Error(_))
    ));
    assert!(crypto.is_locked());
}

#[test]
fn seed_change_on_same_card_resets_wallets_on_unlock() {
    let seed1 = mnemonic::to_seed(WORDS, "").expect("seed1");
    let words2 = "zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong";
    let seed2 = mnemonic::to_seed(words2, "").expect("seed2");
    let mut card = MockCard::v016_fresh();
    {
        let mut client = specte_satochip::Satochip::new(&mut card, DetRandom(9));
        client.detect().expect("detect");
        client.setup(b"1234", b"123456789012").expect("setup");
        client.verify_pin(b"1234").expect("pin");
        client.import_seed(&seed1).expect("import seed1");
        client.logout().expect("logout");
    }
    let (mut model, slot_card, _, _) = boot_with_slot(card);
    model.act(&Action::Pin("1234".into())).expect("unlock 1");
    assert_eq!(host_answer(&mut model, "fingerprint", None), "73c5da0a");

    // Lock, replace seed on the SAME card (same authentikey), and unlock again.
    model
        .act(&Action::Click("Lock device".into()))
        .expect("lock");
    {
        let mut guard = slot_card.lock().unwrap();
        let card = guard.as_mut().unwrap();
        let mut client = specte_satochip::Satochip::new(card, DetRandom(11));
        client.detect().expect("detect");
        client.reset_seed(b"1234").expect("reset seed");
        client.verify_pin(b"1234").expect("pin");
        client.import_seed(&seed2).expect("import seed2");
        client.logout().expect("logout");
    }
    model.act(&Action::Pin("1234".into())).expect("unlock 2");
    let fp2 = host_answer(&mut model, "fingerprint", None);
    assert_ne!(fp2, "73c5da0a");
    assert_eq!(
        host_answer(&mut model, "listwallets", None),
        "[\"Default\"]"
    );
}
