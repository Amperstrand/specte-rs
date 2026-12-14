use super::*;

/// Every call reaches the wallet with what it came with, and answers what the wallet
/// answered; the figures say how long each took, and only those that were called.
#[test]
fn every_call_is_forwarded_and_timed() {
    let (mut wallet, stats, _) = harness(&[
        7, 5, // answer: began 7, ended 12: 5
        1, 30, // load_mnemonic: 30
        9, 40, // set_passphrase: 40
        2, 3, // show_message: 3
        6, 11, // show_address: 11
        8, 9, // wallet_address: 9
        4, 100, // sign: 100
    ]);
    assert_eq!(
        wallet.answer("fingerprint", "", "regtest"),
        Ok("answer".into())
    );
    assert!(wallet.load_mnemonic("abandon abandon about").is_ok());
    assert_eq!(
        wallet.set_passphrase("correct horse battery staple"),
        Err("correct horse battery staple".to_string())
    );
    assert_eq!(
        wallet.show_message("m/0 sign me", "regtest"),
        Err("refused".to_string())
    );
    assert_eq!(
        wallet.show_address("showaddr", "wpkh m/84h/1h/0h/0/0", "regtest"),
        Ok(None)
    );
    assert_eq!(
        wallet.wallet_address("Registered", 0, 0, "regtest"),
        Ok(None)
    );
    assert_eq!(wallet.sign(Sighash::Provided, [0; 32]), Ok("sign".into()));
    assert_eq!(stats.get(Method::ShowAddress).last_us, 11);
    assert_eq!(stats.get(Method::WalletAddress).calls, 1);
    assert_eq!(
        stats.get(Method::Answer),
        Figures {
            calls: 1,
            last_us: 5,
            worst_us: 5,
            total_us: 5
        }
    );
    assert_eq!(
        stats.get(Method::LoadMnemonic),
        Figures {
            calls: 1,
            last_us: 30,
            worst_us: 30,
            total_us: 30
        }
    );
    assert_eq!(stats.get(Method::Sign).worst_us, 100);
    assert_eq!(stats.get(Method::SetPassphrase).last_us, 40);
    // a method never called keeps its zeroes, and is not said
    assert_eq!(stats.get(Method::Review), Figures::default());
    let said = stats.json();
    let mut names: Vec<&str> = said
        .as_object()
        .unwrap()
        .keys()
        .map(String::as_str)
        .collect();
    names.sort_unstable();
    assert_eq!(
        names,
        [
            "answer",
            "load_mnemonic",
            "set_passphrase",
            "show_address",
            "show_message",
            "sign",
            "wallet_address"
        ]
    );
    assert_eq!(said["sign"]["worst_us"], json!(100));
    assert_eq!(said["answer"]["calls"], json!(1));
}

/// The worst and the total grow with every call; the last is the last.
#[test]
fn the_worst_and_the_total_add_up() {
    let (wallet, stats, _) = harness(&[0, 10, 0, 40, 0, 25]);
    let _ = wallet.phrase();
    let _ = wallet.phrase();
    let _ = wallet.phrase();
    assert_eq!(
        stats.get(Method::Phrase),
        Figures {
            calls: 3,
            last_us: 25,
            worst_us: 40,
            total_us: 75
        }
    );
}

/// The total outlives its 32 bits: what the low half carries goes to the high half, as a
/// device that signs for more than 71 minutes needs.
#[test]
fn the_total_carries_into_its_high_half() {
    let full = u64::from(u32::MAX);
    let (wallet, stats, _) = harness(&[0, full, 0, 10]);
    let _ = wallet.phrase();
    let _ = wallet.phrase();
    let figures = stats.get(Method::Phrase);
    assert_eq!(figures.total_us, full + 10);
    assert_eq!(figures.worst_us, full);
    assert_eq!(figures.last_us, 10);
}

/// The `crypto` field of a status line is said with a wallet and without one: `null`
/// without, so that a host meets no key on a board that the loopback never shows (#59).
#[test]
fn the_crypto_field_is_said_without_a_wallet_too() {
    assert_eq!(Stats::status_field(None), J::Null);
    let (wallet, stats, _) = harness(&[0, 10]);
    let _ = wallet.phrase();
    assert_eq!(
        Stats::status_field(Some(stats)),
        json!({"phrase": {"calls": 1, "last_us": 10, "worst_us": 10, "total_us": 10}})
    );
}
