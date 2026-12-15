//! The client against the card in memory: every command on both sides of the channel, and
//! the retries.

use bitcoin_hashes::Hash;
use secp256k1::{ecdsa::Signature, All, Message, Secp256k1};
use specte_smartcard::CardTransport;
use specte_wallet::{key::HdKey, mnemonic};

use crate::mock::base58;
use crate::mock::MockCard;
use crate::protocol::{ins, sw, CLA};
use crate::{Error, Satochip};

const ABANDON: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const H: u32 = 1 << 31;
const ACCOUNT: [u32; 3] = [84 + H, H, H];

/// A source of randomness that counts: different at every call, never zero.
struct Counter(u8);

impl specte_model::RandomBytes for Counter {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        self.0 = self.0.wrapping_add(1).max(1);
        bytes.fill(self.0);
        true
    }
}

fn seed() -> [u8; 64] {
    mnemonic::to_seed(ABANDON, "").expect("the words of the spec")
}

fn client(card: &mut MockCard) -> Satochip<&mut MockCard, Counter> {
    Satochip::new(card, Counter(0))
}

fn digest_of(text: &[u8]) -> [u8; 32] {
    bitcoin_hashes::sha256::Hash::hash(text).to_byte_array()
}

#[test]
fn the_status_of_the_two_cards_of_the_bench_is_read() {
    // the card of ai-legion, 2026-12-14: Satochip v0.14-0.2, PIN and PUK at five and three tries, seeded
    let status = crate::Status::parse(&[
        0x00, 0x0E, 0x00, 0x02, 0x05, 0x03, 0x05, 0x03, 0x00, 0x01, 0x01, 0x01,
    ])
    .unwrap();
    assert_eq!(status.protocol, (0x00, 0x0E));
    assert_eq!((status.pin_tries, status.puk_tries), (5, 3));
    assert!(status.seeded && status.setup_done && !status.needs_2fa);
    assert!(!status.at_least(0, 16));
    assert_eq!(
        status.to_string(),
        "protocol 0.14, applet 0.2, PIN tries 5, PUK tries 3, seeded, set up"
    );
    // the card of the F469: a fresh install of v0.16-0.2
    let status = crate::Status::parse(&[
        0x00, 0x10, 0x00, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01, 0, 0, 0, 0, 0, 0,
    ])
    .unwrap();
    assert_eq!(status.protocol, (0x00, 0x10));
    assert!(status.at_least(0, 16));
    assert!(!status.seeded && !status.setup_done);
    assert_eq!(
        crate::Status::parse(&[0x00, 0x10]),
        Err(Error::Protocol("a status that is too short"))
    );
}

#[test]
fn the_card_is_unlocked_derived_from_and_signed_with() {
    let secp = Secp256k1::<All>::new();
    let seed = seed();
    let mut card = MockCard::v014(&seed, b"1234");
    let mut client = client(&mut card);
    let status = client.detect().unwrap();
    assert_eq!((status.protocol, status.pin_tries), ((0x00, 0x0E), 5));
    // without the PIN, the card gives no key
    assert_eq!(
        client.extended_key(&ACCOUNT, false),
        Err(Error::Unauthenticated)
    );
    assert_eq!(client.verify_pin(b"123"), Err(Error::InvalidPin));
    assert_eq!(client.verify_pin(b"0000"), Err(Error::WrongPin(4)));
    assert!(!client.pin_verified());
    client.verify_pin(b"1234").unwrap();
    assert!(client.pin_verified());
    assert_eq!(client.status().pin_tries, 5);
    // the authentikey was read after the PIN: every record is checked against it from here on
    assert_eq!(
        client.authentikey(),
        Some(client.transport().authentikey_public())
    );
    for index in [0u32, 1, 2, 1009] {
        let mut path = ACCOUNT.to_vec();
        path.extend([0, index]);
        let key = client.extended_key(&path, false).unwrap();
        let local = HdKey::from_seed(&seed)
            .unwrap()
            .derive_private_with(&path, &secp)
            .unwrap();
        assert_eq!(
            key.public,
            secp256k1::PublicKey::from_slice(&local.public_key_with(&secp).unwrap().to_bytes())
                .unwrap()
        );
        let raw = base58(&local.to_base58(None).unwrap());
        assert_eq!(key.chaincode[..], raw[13..45]);
        // the card signs with a high S: what comes back is low, and verifies under the key
        let digest = digest_of(b"a transaction digest");
        let der = client.sign_hash(&path, &digest).unwrap();
        let mut signature = Signature::from_der(&der).unwrap();
        let high = signature;
        signature.normalize_s();
        assert_eq!(signature, high);
        secp.verify_ecdsa(&Message::from_digest(digest), &signature, &key.public)
            .unwrap();
    }
    assert!(client.transport().staged.is_some());
    client.logout().unwrap();
    assert!(!client.pin_verified());
    assert_eq!(
        client.extended_key(&ACCOUNT, false),
        Err(Error::Unauthenticated)
    );
}

#[test]
fn a_wrong_pin_is_counted_until_the_card_blocks() {
    let seed = seed();
    let mut card = MockCard::v014(&seed, b"1234");
    let mut client = client(&mut card);
    client.detect().unwrap();
    for left in (0..5).rev() {
        assert_eq!(client.verify_pin(b"4321"), Err(Error::WrongPin(left)));
    }
    // the fifth wrong PIN blocks the card: it says so from here on
    assert_eq!(client.verify_pin(b"4321"), Err(Error::Blocked));
    assert_eq!(client.status().pin_tries, 0);
    // unblocked with the PUK, which v0.14 takes without a new PIN
    assert_eq!(
        client.unblock_pin(b"1234567890123456", Some(b"5678")),
        Err(Error::NotOnThisVersion { needs: (0, 16) })
    );
    client.unblock_pin(b"1234567890123456", None).unwrap();
    client.verify_pin(b"1234").unwrap();
    client.change_pin(b"1234", b"4321").unwrap();
    assert_eq!(client.verify_pin(b"1234"), Err(Error::WrongPin(4)));
    client.verify_pin(b"4321").unwrap();
}

#[test]
fn a_fresh_card_of_v016_is_set_up_given_a_seed_read_and_reset() {
    let secp = Secp256k1::<All>::new();
    let seed = seed();
    let mut card = MockCard::v016_fresh();
    let mut client = client(&mut card);
    let status = client.detect().unwrap();
    assert!(!status.setup_done && status.at_least(0, 16));
    assert_eq!(client.extended_key(&ACCOUNT, false), Err(Error::NotSetUp));
    client.setup(b"1234", b"1234567890123456").unwrap();
    assert_eq!(
        client.setup(b"1234", b"1234567890123456"),
        Err(Error::AlreadySetUp)
    );
    assert_eq!(client.import_seed(&seed), Err(Error::Unauthenticated));
    client.verify_pin(b"1234").unwrap();
    assert_eq!(
        client.import_seed(&seed[..15]),
        Err(Error::Protocol("a seed of 16 to 64 bytes that is needed"))
    );
    // on v0.16 the handshake names the authentikey: known before anything else
    let authentikey = client.authentikey().unwrap();
    assert_eq!(authentikey, client.transport().authentikey_public());
    assert_eq!(client.import_seed(&seed).unwrap(), authentikey);
    assert_eq!(client.import_seed(&seed), Err(Error::AlreadySeeded));
    let mut path = ACCOUNT.to_vec();
    path.extend([0, 7]);
    let key = client.extended_key(&path, false).unwrap();
    let local = HdKey::from_seed(&seed)
        .unwrap()
        .derive_private_with(&path, &secp)
        .unwrap();
    assert_eq!(
        key.public,
        secp256k1::PublicKey::from_slice(&local.public_key_with(&secp).unwrap().to_bytes())
            .unwrap()
    );
    // a new handshake logs the PIN out on v0.16: the client gives it again by itself
    client.open_channel().unwrap();
    assert!(!client.transport().verified);
    let digest = digest_of(b"another digest");
    let signature = Signature::from_der(&client.sign_hash(&path, &digest).unwrap()).unwrap();
    secp.verify_ecdsa(&Message::from_digest(digest), &signature, &key.public)
        .unwrap();
    assert!(client.transport().verified);
    // a card that lost its session (a reset in the seat): the client opens a channel again
    client.transport().lose_channel = true;
    assert_eq!(client.extended_key(&path, false).unwrap(), key);
    // the label goes around too
    client.set_label(b"specte-rs").unwrap();
    assert_eq!(client.label().unwrap(), b"specte-rs");
    // the seed goes, the PIN stays: v0.16 alone has the command, and it logs out the PIN
    client.reset_seed(b"1234").unwrap();
    assert!(!client.status().seeded);
    assert!(!client.pin_verified());
    assert_eq!(client.extended_key(&path, false), Err(Error::NotSeeded));
    client.verify_pin(b"1234").unwrap();
    client.import_seed(&seed).unwrap();
    assert!(client.status().seeded);
    // the factory reset: in the channel, and everything of the setup goes
    client.factory_reset().unwrap();
    assert!(!client.status().setup_done && !client.status().seeded);
    assert!(!client.transport().setup_done && !client.pin_verified());
    assert_eq!(client.reset_seed(b"1234"), Err(Error::NotSeeded));
}

#[test]
fn a_card_of_v014_resets_in_the_clear_after_five_power_cycles() {
    let seed = seed();
    let mut card = MockCard::v014(&seed, b"1234");
    let mut client = client(&mut card);
    client.detect().unwrap();
    // 0x77 is not for v0.14-0.2: it clears the curve of the key object
    assert_eq!(
        client.reset_seed(b"1234"),
        Err(Error::NotOnThisVersion { needs: (0, 16) })
    );
    assert!(client.transport().staged.is_none());
    let exchanges = client.transport().exchanges;
    client.factory_reset().unwrap();
    assert!(client.transport().exchanges > exchanges);
    assert_eq!(client.transport().reset().unwrap(), vec![0x3B, 0xD5]);
    assert!(!client.status().setup_done);
    assert_eq!(client.factory_reset(), Err(Error::NotSetUp));
    // set up again, with a seed again
    client.detect().unwrap();
    client.setup(b"1234", b"1234567890123456").unwrap();
    client.verify_pin(b"1234").unwrap();
    client.import_seed(&seed).unwrap();
    let mut path = ACCOUNT.to_vec();
    path.extend([0, 0]);
    let local = HdKey::from_seed(&seed).unwrap();
    let secp = Secp256k1::<All>::new();
    assert_eq!(
        client.extended_key(&path, false).unwrap().public,
        secp256k1::PublicKey::from_slice(
            &local
                .derive_private_with(&path, &secp)
                .unwrap()
                .public_key_with(&secp)
                .unwrap()
                .to_bytes()
        )
        .unwrap()
    );
}

#[test]
fn a_card_that_answers_with_another_authentikey_is_refused() {
    let seed = seed();
    let mut card = MockCard::v014(&seed, b"1234");
    let mut client = client(&mut card);
    client.detect().unwrap();
    client.verify_pin(b"1234").unwrap();
    let mut path = ACCOUNT.to_vec();
    path.extend([0, 3]);
    assert!(client.extended_key(&path, false).is_ok());
    // another card in the seat, or one in the middle: same channel, another authentikey
    client.transport().another_authentikey();
    assert_eq!(client.extended_key(&path, false), Err(Error::WrongCard));
    assert_eq!(
        client.sign_hash(&path, &digest_of(b"x")),
        Err(Error::WrongCard)
    );
    // and in the handshake of a new channel
    assert_eq!(client.open_channel(), Err(Error::WrongCard));
}

/// A card that keeps what it was asked.
struct Spy<'a> {
    card: &'a mut MockCard,
    sent: Vec<Vec<u8>>,
}

impl CardTransport for Spy<'_> {
    fn transmit(
        &mut self,
        apdu: &[u8],
    ) -> Result<specte_smartcard::ApduResponse, specte_smartcard::TransportError> {
        self.sent.push(apdu.to_vec());
        self.card.transmit(apdu)
    }

    fn reset(&mut self) -> Result<Vec<u8>, specte_smartcard::TransportError> {
        self.card.reset()
    }
}

#[test]
fn every_command_is_sent_with_its_length_even_where_it_has_no_data() {
    // the rule of the gotchas: a command of four bytes is padded on the way to a reader,
    // and v0.14 reads the padding as its data: five bytes at least, always
    let seed = seed();
    let mut card = MockCard::v014(&seed, b"1234");
    let mut spy = Spy {
        card: &mut card,
        sent: Vec::new(),
    };
    let mut client = Satochip::new(&mut spy, Counter(0));
    client.detect().unwrap();
    client.verify_pin(b"1234").unwrap();
    client.extended_key(&ACCOUNT, false).unwrap();
    client.factory_reset().unwrap();
    let instructions = spy
        .sent
        .iter()
        .map(|apdu| (apdu[0], apdu[1]))
        .collect::<Vec<_>>();
    assert_eq!(instructions.first(), Some(&(0x00, 0xA4)));
    assert_eq!(instructions[1], (0xB0, ins::GET_STATUS));
    assert_eq!(instructions[2], (0xB0, ins::INIT_SECURE_CHANNEL));
    assert_eq!(instructions.last(), Some(&(0xB0, 0xFF)));
    for apdu in &spy.sent {
        assert_eq!(apdu.len(), 5 + usize::from(apdu[4]), "{apdu:02X?}");
    }
    assert!(spy
        .sent
        .iter()
        .any(|apdu| apdu[1] == 0x82 && apdu.len() > 5 + 16));
}

#[test]
fn the_record_of_a_derivation_is_checked_before_it_is_a_key() {
    let seed = seed();
    let card = MockCard::v014(&seed, b"1234");
    let secp = Secp256k1::<All>::new();
    let key = HdKey::from_seed(&seed)
        .unwrap()
        .derive_private_with(&ACCOUNT, &secp)
        .unwrap();
    let mut response = card.record(&base58(&key.to_base58(None).unwrap())[13..45], &key);
    let (public, signed) = crate::channel::recover_record(&secp, &response, 32).unwrap();
    assert_eq!(
        public,
        secp256k1::PublicKey::from_slice(&key.public_key_with(&secp).unwrap().to_bytes()).unwrap()
    );
    let signature = crate::channel::authentikey_signature(&response, signed.len())
        .unwrap()
        .unwrap();
    assert!(crate::channel::verifies(
        &secp,
        crate::channel::digest_of(&[signed]),
        signature,
        &card.authentikey_public()
    ));
    // a byte changed in the chain code: the self-signature does not verify any more
    response[0] ^= 1;
    assert_eq!(
        crate::channel::recover_record(&secp, &response, 32),
        Err(Error::SignatureInvalid)
    );
    assert!(crate::channel::recover_record(&secp, &response[..40], 32).is_err());
}

#[test]
fn the_applet_is_selected_by_either_aid() {
    let seed = seed();
    let mut card = MockCard::v014(&seed, b"1234");
    assert!(card
        .transmit(&[
            0x00, 0xA4, 0x04, 0x00, 9, 0x53, 0x61, 0x74, 0x6F, 0x43, 0x68, 0x69, 0x70, 0x00
        ])
        .unwrap()
        .is_ok());
    assert!(card
        .transmit(&[0x00, 0xA4, 0x04, 0x00, 8, 0x53, 0x61, 0x74, 0x6F, 0x43, 0x68, 0x69, 0x70])
        .unwrap()
        .is_ok());
    assert_eq!(
        card.transmit(&[0x00, 0xA4, 0x04, 0x00, 1, 0x00])
            .unwrap()
            .sw,
        sw::FILE_NOT_FOUND
    );
    assert_eq!(
        card.transmit(&[0xB0, ins::GET_STATUS, 0, 0, 0])
            .unwrap()
            .data
            .len(),
        12
    );
}

#[test]
fn logout_clears_pin_and_never_replays_when_channel_is_lost() {
    let seed = seed();
    let mut card = MockCard::v016_fresh();
    let mut spy = Spy {
        card: &mut card,
        sent: Vec::new(),
    };
    let mut client = Satochip::new(&mut spy, Counter(0));
    client.detect().unwrap();
    client.setup(b"1234", b"1234567890123456").unwrap();
    client.verify_pin(b"1234").unwrap();
    client.import_seed(&seed).unwrap();
    assert!(client.pin_verified());
    assert!(client.transport().card.verified);

    // Channel is lost right before logout: logout must NOT open a new channel or replay the
    // PIN, and must still log out the card via SELECT and drop local PIN + channel state.
    client.transport().card.lose_channel = true;
    client.transport().sent.clear();
    client.logout().unwrap();

    let instructions: Vec<(u8, u8)> = client
        .transport()
        .sent
        .iter()
        .map(|apdu| (apdu[0], apdu[1]))
        .collect();
    assert!(
        !instructions.contains(&(0xB0, ins::INIT_SECURE_CHANNEL)),
        "logout must not reopen channel: {instructions:02X?}"
    );
    assert!(
        instructions.contains(&(0x00, 0xA4)),
        "logout must SELECT to guarantee card-side LogOutAll: {instructions:02X?}"
    );
    assert!(!client.pin_verified());
    assert!(!client.transport().card.verified);
    assert_eq!(
        client.extended_key(&ACCOUNT, false),
        Err(Error::Unauthenticated)
    );
}

/// Fault-injecting wrapper around `MockCard` for bounded recovery and transport-loss tests.
struct Faulty<'a> {
    card: &'a mut MockCard,
    always_sw: Option<u16>,
    absent: bool,
    fail_on_wrapped_nth: Option<usize>,
    wrapped_count: usize,
    handshakes: usize,
}

impl CardTransport for Faulty<'_> {
    fn transmit(
        &mut self,
        apdu: &[u8],
    ) -> Result<specte_smartcard::ApduResponse, specte_smartcard::TransportError> {
        if self.absent {
            return Err(specte_smartcard::TransportError::CardAbsent);
        }
        if apdu.get(1) == Some(&ins::INIT_SECURE_CHANNEL) {
            self.handshakes += 1;
        }
        if apdu.get(1) == Some(&ins::PROCESS_SECURE_CHANNEL) {
            self.wrapped_count += 1;
            if let Some(sw) = self.always_sw {
                return Ok(specte_smartcard::ApduResponse::status(sw));
            }
            if self.fail_on_wrapped_nth == Some(self.wrapped_count) {
                return Ok(specte_smartcard::ApduResponse::status(0x6F00));
            }
        }
        self.card.transmit(apdu)
    }

    fn reset(&mut self) -> Result<Vec<u8>, specte_smartcard::TransportError> {
        if self.absent {
            return Err(specte_smartcard::TransportError::CardAbsent);
        }
        self.card.reset()
    }
}

#[test]
fn endless_channel_loss_is_bounded_to_one_reopen() {
    let seed = seed();
    let mut card = MockCard::v014(&seed, b"1234");
    let mut faulty = Faulty {
        card: &mut card,
        always_sw: None,
        absent: false,
        fail_on_wrapped_nth: None,
        wrapped_count: 0,
        handshakes: 0,
    };
    let mut client = Satochip::new(&mut faulty, Counter(0));
    client.detect().unwrap();
    client.verify_pin(b"1234").unwrap();
    client.transport().handshakes = 0;
    client.transport().wrapped_count = 0;
    // Card now refuses every wrapped APDU with SECURE_CHANNEL_NOT_INITIALIZED (9C21).
    client.transport().always_sw = Some(0x9C21);

    assert_eq!(client.extended_key(&ACCOUNT, false), Err(Error::Channel));
    assert_eq!(
        client.transport().handshakes,
        1,
        "at most one channel reopen per command"
    );
    assert!(
        client.transport().wrapped_count <= 2,
        "bounded wrapped attempts, got {}",
        client.transport().wrapped_count
    );
}

#[test]
fn endless_unauthorized_is_bounded_to_one_pin_replay() {
    let seed = seed();
    let mut card = MockCard::v014(&seed, b"1234");
    let mut faulty = Faulty {
        card: &mut card,
        always_sw: None,
        absent: false,
        fail_on_wrapped_nth: None,
        wrapped_count: 0,
        handshakes: 0,
    };
    let mut client = Satochip::new(&mut faulty, Counter(0));
    client.detect().unwrap();
    client.verify_pin(b"1234").unwrap();
    client.transport().wrapped_count = 0;
    client.transport().always_sw = Some(sw::UNAUTHORIZED);

    assert_eq!(
        client.extended_key(&ACCOUNT, false),
        Err(Error::Unauthenticated)
    );
    assert!(
        client.transport().wrapped_count <= 2,
        "at most one PIN replay attempt, got {}",
        client.transport().wrapped_count
    );
}

#[test]
fn transport_error_invalidates_session_and_requires_fresh_pin() {
    let seed = seed();
    let mut card = MockCard::v014(&seed, b"1234");
    let mut faulty = Faulty {
        card: &mut card,
        always_sw: None,
        absent: false,
        fail_on_wrapped_nth: None,
        wrapped_count: 0,
        handshakes: 0,
    };
    let mut client = Satochip::new(&mut faulty, Counter(0));
    client.detect().unwrap();
    client.verify_pin(b"1234").unwrap();
    assert!(!client.session_lost());
    assert!(client.pin_verified());

    // Pull the card: transport fails, session is invalidated and cached PIN is dropped.
    client.transport().absent = true;
    assert_eq!(
        client.extended_key(&ACCOUNT, false),
        Err(Error::Transport(
            specte_smartcard::TransportError::CardAbsent
        ))
    );
    assert!(client.session_lost());
    assert!(!client.pin_verified());

    // Re-seat the card: cached PIN is gone, so derivation is refused until fresh verify_pin.
    client.transport().absent = false;
    assert_eq!(
        client.extended_key(&ACCOUNT, false),
        Err(Error::Unauthenticated)
    );
    client.verify_pin(b"1234").unwrap();
    assert!(!client.session_lost());
    assert!(client.extended_key(&ACCOUNT, false).is_ok());
}

#[test]
fn change_pin_re_verifies_new_pin_and_wrong_old_pin_clears_session() {
    let seed = seed();
    let mut card = MockCard::v014(&seed, b"1234");
    let mut client = client(&mut card);
    client.detect().unwrap();
    client.verify_pin(b"1234").unwrap();
    client.change_pin(b"1234", b"5678").unwrap();
    // Both card and client must already be verified with the new PIN (no lazy 9C06 needed).
    assert!(client.pin_verified());
    assert!(client.transport().verified);
    assert!(client.extended_key(&ACCOUNT, false).is_ok());

    // Wrong old PIN fails, decrements tries on card and status, and clears session PIN.
    assert_eq!(client.change_pin(b"1234", b"9999"), Err(Error::WrongPin(4)));
    assert!(!client.pin_verified());
    assert!(!client.transport().verified);
    assert_eq!(client.status().pin_tries, 4);
}

#[test]
fn unblock_pin_v016_refreshes_tries_and_verifies_new_pin() {
    let seed = seed();
    let mut card = MockCard::v016_fresh();
    let mut client = client(&mut card);
    client.detect().unwrap();
    client.setup(b"1234", b"1234567890123456").unwrap();
    client.verify_pin(b"1234").unwrap();
    client.import_seed(&seed).unwrap();
    for left in (0..5).rev() {
        assert_eq!(client.verify_pin(b"0000"), Err(Error::WrongPin(left)));
    }
    assert_eq!(client.verify_pin(b"0000"), Err(Error::Blocked));
    assert_eq!(client.status().pin_tries, 0);

    client
        .unblock_pin(b"1234567890123456", Some(b"4321"))
        .unwrap();
    assert_eq!(client.status().pin_tries, 5);
    assert!(client.pin_verified());
    assert!(client.transport().verified);
    assert!(client.extended_key(&ACCOUNT, false).is_ok());
}

#[test]
fn tampered_v016_handshake_authentikey_is_refused() {
    let secp = Secp256k1::<All>::new();
    let mut card = MockCard::v016_fresh();
    let host = secp256k1::SecretKey::from_slice(&[0x33u8; 32]).unwrap();
    let req = crate::channel::init_request(&host, &secp);
    let resp = card.transmit(&req).unwrap();
    assert!(resp.is_ok());

    // Valid unpinned v0.16 handshake recovers the card's authentikey.
    let ok = crate::channel::init_response(&secp, &host, &resp.data, None).unwrap();
    assert_eq!(ok.authentikey, Some(card.authentikey_public()));

    // Substitute another valid curve key's x-coordinate: signature must fail, not return None.
    let mut tampered_key = resp.data.clone();
    let other = secp256k1::SecretKey::from_slice(&[0x44u8; 32])
        .unwrap()
        .public_key(&secp)
        .x_only_public_key()
        .0
        .serialize();
    let start = tampered_key.len() - 32;
    tampered_key[start..].copy_from_slice(&other);
    assert_eq!(
        crate::channel::init_response(&secp, &host, &tampered_key, None).err(),
        Some(Error::SignatureInvalid)
    );

    // Truncated trailing authentikey bytes: must fail with Protocol error, not return None.
    let truncated = &resp.data[..resp.data.len() - 4];
    assert!(matches!(
        crate::channel::init_response(&secp, &host, truncated, None),
        Err(Error::Protocol(_))
    ));
}

#[test]
fn v014_verify_pin_fails_if_export_authentikey_fails() {
    let seed = seed();
    let mut card = MockCard::v014(&seed, b"1234");
    // Wrapped #1 = VERIFY_PIN, wrapped #2 = EXPORT_AUTHENTIKEY: fail #2.
    let mut faulty = Faulty {
        card: &mut card,
        always_sw: None,
        absent: false,
        fail_on_wrapped_nth: Some(2),
        wrapped_count: 0,
        handshakes: 0,
    };
    let mut client = Satochip::new(&mut faulty, Counter(0));
    client.detect().unwrap();
    assert_eq!(client.verify_pin(b"1234"), Err(Error::Card(0x6F00)));
    assert!(!client.pin_verified());
    assert!(client.session_lost());
    assert_eq!(client.authentikey(), None);
}

#[test]
fn reopen_selects_the_applet_again_after_a_cold_reset_under_the_client() {
    let seed = seed();
    let mut card = MockCard::v014(&seed, b"1234");
    let mut spy = Spy {
        card: &mut card,
        sent: Vec::new(),
    };
    let mut client = Satochip::new(&mut spy, Counter(0));
    client.detect().unwrap();
    client.verify_pin(b"1234").unwrap();
    // Simulate a transport-level cold reset the client did not initiate: the card drops its
    // channel and verified PIN while the client still believes the applet is selected.
    client.transport().card.reset().unwrap();
    client.transport().sent.clear();
    // On 9C21, reopen() must send SELECT before INIT_SECURE_CHANNEL, replay the PIN once,
    // and complete the derivation.
    let key = client.extended_key(&ACCOUNT, false).unwrap();
    let instructions: Vec<(u8, u8)> = client
        .transport()
        .sent
        .iter()
        .map(|apdu| (apdu[0], apdu[1]))
        .collect();
    let select_pos = instructions
        .iter()
        .position(|&pair| pair == (0x00, 0xA4))
        .expect("reopen must SELECT the applet again");
    let init_pos = instructions
        .iter()
        .position(|&pair| pair == (CLA, ins::INIT_SECURE_CHANNEL))
        .expect("reopen must run INIT_SECURE_CHANNEL");
    assert!(
        select_pos < init_pos,
        "SELECT must precede INIT_SECURE_CHANNEL on reopen: {instructions:02X?}"
    );
    assert!(client.pin_verified());
    assert!(!client.session_lost());
    assert_eq!(
        key.public,
        client.extended_key(&ACCOUNT, false).unwrap().public
    );
}

#[test]
fn sign_hash_re_derives_if_channel_is_lost_between_derive_and_sign() {
    let secp = Secp256k1::<All>::new();
    let seed = seed();
    struct DropOnSecond {
        card: MockCard,
        wrapped: usize,
        drop_at: usize,
    }
    impl CardTransport for DropOnSecond {
        fn transmit(
            &mut self,
            apdu: &[u8],
        ) -> Result<specte_smartcard::ApduResponse, specte_smartcard::TransportError> {
            if apdu.get(1) == Some(&ins::PROCESS_SECURE_CHANNEL) {
                self.wrapped += 1;
                if self.wrapped == self.drop_at {
                    // Simulate channel loss between derive and sign: card forgets both the
                    // channel and the RAM-staged key.
                    self.card.reset()?;
                    return Ok(specte_smartcard::ApduResponse::status(0x9C21));
                }
            }
            self.card.transmit(apdu)
        }
        fn reset(&mut self) -> Result<Vec<u8>, specte_smartcard::TransportError> {
            self.card.reset()
        }
    }

    let mut card = MockCard::v016_fresh();
    {
        let mut init = Satochip::new(&mut card, Counter(0));
        init.detect().unwrap();
        init.setup(b"1234", b"1234567890123456").unwrap();
        init.verify_pin(b"1234").unwrap();
        init.import_seed(&seed).unwrap();
    }
    let mut drop_card = DropOnSecond {
        card,
        wrapped: 0,
        drop_at: 0,
    };
    let mut client = Satochip::new(&mut drop_card, Counter(1));
    client.detect().unwrap();
    client.verify_pin(b"1234").unwrap();
    // Next wrapped #1 = extended_key(for_signing=true), #2 = sign_staged -> drop at #2.
    client.transport().wrapped = 0;
    client.transport().drop_at = 2;

    let digest = digest_of(b"re-stage after channel loss");
    let der = client.sign_hash(&ACCOUNT, &digest).unwrap();
    let expected = client.extended_key(&ACCOUNT, false).unwrap();
    let sig = Signature::from_der(&der).unwrap();
    secp.verify_ecdsa(&Message::from_digest(digest), &sig, &expected.public)
        .unwrap();
}
