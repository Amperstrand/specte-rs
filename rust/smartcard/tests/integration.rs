use secp256k1::{PublicKey, Secp256k1, SecretKey};
use specte_smartcard::apdu::{
    ApduResponse, CardTransport, TranscriptExchange, TranscriptTransport, TransportError,
    ERR_LOCKED, ERR_NO_ATTEMPTS_LEFT, ERR_WRONG_PIN,
};
use specte_smartcard::channel::{
    decrypt_frame, derive_keys, derive_master_secret, ecdh_x, encrypt_frame, hmac_sha256_trunc14,
    ChannelError,
};
use specte_smartcard::{ClientError, MemoryCardClient, PinState, PinStatus, VirtualMemoryCard};

fn from_hex(s: &str) -> Vec<u8> {
    assert!(s.len().is_multiple_of(2));
    (0..s.len())
        .step_by(2)
        .map(|i| u8::from_str_radix(&s[i..i + 2], 16).unwrap())
        .collect()
}

#[test]
fn cross_oracle_python_securechannel_vectors() {
    let secp = Secp256k1::new();
    let host_prv = SecretKey::from_slice(&[0x11; 32]).unwrap();
    let card_prv = SecretKey::from_slice(&[0x22; 32]).unwrap();
    let host_pub = PublicKey::from_secret_key(&secp, &host_prv);
    let card_pub = PublicKey::from_secret_key(&secp, &card_prv);
    let card_nonce = [0x33u8; 32];

    assert_eq!(
        host_pub.serialize_uncompressed().as_slice(),
        from_hex("044f355bdcb7cc0af728ef3cceb9615d90684bb5b2ca5f859ab0f0b704075871aa385b6b1b8ead809ca67454d9683fcf2ba03456d6fe2c4abe2b07f0fbdbb2f1c1").as_slice()
    );
    assert_eq!(
        card_pub.serialize_uncompressed().as_slice(),
        from_hex("04466d7fcae563e5cb09a0d1870bb580344804617879a14949cf22285f1bae3f276728176c3c6431f8eeda4538dc37c865e2784f3a9e77d044f33e407797e1278a").as_slice()
    );

    let shared_x = ecdh_x(&secp, &host_prv, &card_pub).unwrap();
    assert_eq!(
        shared_x.as_slice(),
        from_hex("77e0510d5042e2f5e9e59c977b81eeed590cf7d20c1c51da451a8eaa9fdc45ff").as_slice()
    );

    let master = derive_master_secret(&shared_x, &card_nonce);
    assert_eq!(
        master.as_slice(),
        from_hex("98961bc10283ce45a6989c0628cc6c61ba811b1e1836abe67498256351917219").as_slice()
    );

    let keys = derive_keys(&master);
    assert_eq!(
        keys.host_aes_key.as_slice(),
        from_hex("f08abca3116ab68193c9dc1602c83cea8f8a0955ae146ba11bfef23f65f37dc2").as_slice()
    );
    assert_eq!(
        keys.card_aes_key.as_slice(),
        from_hex("7336c3b860b7e11d3f36fa7da67dc205b618d949f88a22a6dcca0f3dbdffbe24").as_slice()
    );
    assert_eq!(
        keys.host_mac_key.as_slice(),
        from_hex("9961df2e9c28a5603d3d37d31f91f3347b6e501eb64b2244814d24115db89578").as_slice()
    );
    assert_eq!(
        keys.card_mac_key.as_slice(),
        from_hex("bfc2c366531a2e210807a92415f0ae39672dcd199eb9b866df1223d77eb50643").as_slice()
    );
    assert_eq!(
        keys.shared_fingerprint.as_slice(),
        from_hex("451388a8").as_slice()
    );

    let handshake_mac = hmac_sha256_trunc14(&keys.card_mac_key, &[&card_nonce]);
    assert_eq!(
        handshake_mac.as_slice(),
        from_hex("2415db1a3cea07cbc7a0d8904489").as_slice()
    );

    let ct_ping =
        encrypt_frame(&keys.host_aes_key, &keys.host_mac_key, 0, b"\x00\x00ping").unwrap();
    assert_eq!(
        ct_ping,
        from_hex("f2681d5499a3399562bc7405bb2c7c4297ca1dce67c18ce98f1cf65050b8")
    );
    let dec_ping = decrypt_frame(&keys.host_aes_key, &keys.host_mac_key, 0, &ct_ping).unwrap();
    assert_eq!(dec_ping.as_slice(), b"\x00\x00ping");

    let ct_resp =
        encrypt_frame(&keys.card_aes_key, &keys.card_mac_key, 0, b"\x90\x00ping").unwrap();
    assert_eq!(
        ct_resp,
        from_hex("0bdaa8b6f01713ef2e8721cfc4c1f3a6dcc3ddfc10402d2ed08e91a45506")
    );

    let payload_15: Vec<u8> = (0u8..15).collect();
    let ct_15 = encrypt_frame(&keys.host_aes_key, &keys.host_mac_key, 1, &payload_15).unwrap();
    assert_eq!(
        ct_15,
        from_hex("0e55739b8beed66a41adf5a4eb97c1d189dcc1fdff2270379d1dd4891bee")
    );
    let dec_15 = decrypt_frame(&keys.host_aes_key, &keys.host_mac_key, 1, &ct_15).unwrap();
    assert_eq!(dec_15.as_slice(), payload_15.as_slice());
}

#[test]
fn transcript_transport_verifies_real_j3r180_fixture() {
    let fixture = include_str!("../../board/tools/fixtures/card-j3r180-50920920.json");
    let root: serde_json::Value = serde_json::from_str(fixture).unwrap();
    let atr = from_hex(root["card"]["atr"].as_str().unwrap());
    let exchanges: Vec<TranscriptExchange> = root["exchanges"]
        .as_array()
        .unwrap()
        .iter()
        .map(|ex| TranscriptExchange {
            request: from_hex(ex["request"].as_str().unwrap()),
            response: from_hex(ex["response"].as_str().unwrap()),
            sw: u16::from_str_radix(ex["sw"].as_str().unwrap(), 16).unwrap(),
        })
        .collect();

    let transport = TranscriptTransport::new(atr.clone(), exchanges);
    let mut client = MemoryCardClient::new(transport);
    assert_eq!(client.reset().unwrap(), atr);
    client.select().unwrap();
    let pubkey = client.get_pubkey().unwrap();
    assert_eq!(
        pubkey.serialize_uncompressed().as_slice(),
        from_hex("045A5B5731D0481B55D5D582079273064D970E1B2A8CF208DCA5A1E71D77B390C386CA43BE8BC463BA455A379CA5C366E153890B644992A56B7AE02B60F3150885").as_slice()
    );
    assert_eq!(client.transport().remaining(), 0);
}

#[test]
fn virtual_memory_card_end_to_end_lifecycle() {
    let card_secret = SecretKey::from_slice(&[0x42; 32]).unwrap();
    let host_ephemeral = SecretKey::from_slice(&[0x24; 32]).unwrap();
    let card = VirtualMemoryCard::new(card_secret, [0x99; 32], 3);
    let expected_pubkey = card.card_pubkey();

    let mut client = MemoryCardClient::new(card);
    client.select().unwrap();
    let pk = client.get_pubkey().unwrap();
    assert_eq!(pk, expected_pubkey);

    client.open_channel(&host_ephemeral).unwrap();
    assert!(client.channel().is_open());

    client.ping().unwrap();
    let r1 = client.get_random().unwrap();
    let r2 = client.get_random().unwrap();
    assert_ne!(r1, r2);

    assert_eq!(
        client.pin_status().unwrap(),
        PinStatus {
            attempts_left: 3,
            attempts_max: 3,
            state: PinState::NoPin,
        }
    );

    client.set_pin("1234").unwrap();
    assert_eq!(
        client.pin_status().unwrap(),
        PinStatus {
            attempts_left: 3,
            attempts_max: 3,
            state: PinState::Locked,
        }
    );

    assert_eq!(
        client.get_data(),
        Err(ClientError::Channel(ChannelError::CardError(ERR_LOCKED)))
    );

    assert_eq!(
        client.unlock("0000"),
        Err(ClientError::Channel(ChannelError::CardError(ERR_WRONG_PIN)))
    );
    assert_eq!(client.pin_status().unwrap().attempts_left, 2);

    client.unlock("1234").unwrap();
    assert_eq!(
        client.pin_status().unwrap(),
        PinStatus {
            attempts_left: 3,
            attempts_max: 3,
            state: PinState::Unlocked,
        }
    );

    let secret_payload = b"synthetic-entropy-payload-for-test";
    let echoed = client.set_data(secret_payload).unwrap();
    assert_eq!(echoed.as_slice(), secret_payload);
    assert_eq!(client.get_data().unwrap().as_slice(), secret_payload);

    client.change_pin("1234", "5678").unwrap();
    assert_eq!(client.pin_status().unwrap().state, PinState::Locked);
    client.unlock("5678").unwrap();
    assert_eq!(client.get_data().unwrap().as_slice(), secret_payload);

    client.lock().unwrap();
    assert_eq!(
        client.unlock("wrong1"),
        Err(ClientError::Channel(ChannelError::CardError(ERR_WRONG_PIN)))
    );
    assert_eq!(
        client.unlock("wrong2"),
        Err(ClientError::Channel(ChannelError::CardError(ERR_WRONG_PIN)))
    );
    assert_eq!(
        client.unlock("wrong3"),
        Err(ClientError::Channel(ChannelError::CardError(
            ERR_NO_ATTEMPTS_LEFT
        )))
    );

    assert_eq!(
        client.pin_status().unwrap(),
        PinStatus {
            attempts_left: 0,
            attempts_max: 3,
            state: PinState::Bricked,
        }
    );
    assert_eq!(client.transport().stored_data_len(), 0);
    assert_eq!(
        client.get_data(),
        Err(ClientError::Channel(ChannelError::CardError(
            ERR_NO_ATTEMPTS_LEFT
        )))
    );

    client.close_channel().unwrap();
    assert!(!client.channel().is_open());
}

struct TamperingTransport {
    inner: VirtualMemoryCard,
    flip_last_byte: bool,
}

impl CardTransport for TamperingTransport {
    fn transmit(&mut self, apdu: &[u8]) -> Result<ApduResponse, TransportError> {
        let mut resp = self.inner.transmit(apdu)?;
        if self.flip_last_byte && !resp.data.is_empty() {
            let last = resp.data.len() - 1;
            resp.data[last] ^= 0x01;
        }
        Ok(resp)
    }

    fn reset(&mut self) -> Result<Vec<u8>, TransportError> {
        self.inner.reset()
    }
}

#[test]
fn tampered_mac_and_wrong_signature_are_rejected() {
    let card_secret = SecretKey::from_slice(&[0x55; 32]).unwrap();
    let host_ephemeral = SecretKey::from_slice(&[0x66; 32]).unwrap();

    // 1. Tampered signature during open_channel
    let transport = TamperingTransport {
        inner: VirtualMemoryCard::new(card_secret, [0x77; 32], 3),
        flip_last_byte: false,
    };
    let mut client = MemoryCardClient::new(transport);
    client.select().unwrap();
    client.get_pubkey().unwrap();
    client.transport_mut().flip_last_byte = true;
    assert_eq!(
        client.open_channel(&host_ephemeral),
        Err(ClientError::Channel(ChannelError::InvalidSignature))
    );

    // 2. Open cleanly, then tamper MAC on secure message response
    client.transport_mut().flip_last_byte = false;
    client.open_channel(&host_ephemeral).unwrap();
    client.transport_mut().flip_last_byte = true;
    assert_eq!(
        client.ping(),
        Err(ClientError::Channel(ChannelError::InvalidMac))
    );
}
