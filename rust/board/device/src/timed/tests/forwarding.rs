use super::*;

/// What came back whole: the answer of the wallet, as it was.
fn ok<T: std::fmt::Debug + PartialEq>(got: Result<T, String>, wanted: T) {
    assert_eq!(got, Ok(wanted));
}

/// What came back whole: the refusal of the wallet, as it was said.
fn no<T: std::fmt::Debug + PartialEq>(got: Result<T, String>, wanted: &str) {
    assert_eq!(got, Err(wanted.to_string()));
}

/// Every method of `Crypto` asked once through the wrapper, in the order of
/// `Method::ALL`: what the wallet must be told for each, and what its answer must
/// come back as. The arguments differ from one another, so that two of them swapped
/// in a forward are seen. The list is as long as `Method::ALL`: a method added there
/// does not compile without a row here.
type Asked = (&'static str, fn(&mut TimedCrypto));

const ASKED: [Asked; Method::ALL.len()] = [
    (r#"answer "fingerprint" "the args" "regtest""#, |wallet| {
        ok(
            wallet.answer("fingerprint", "the args", "regtest"),
            "answer".into(),
        )
    }),
    (r#"sign_message "m/0 sign me" "main""#, |wallet| {
        ok(
            wallet.sign_message("m/0 sign me", "main"),
            "sign_message".into(),
        )
    }),
    (r#"show_message "m/84h/0h sign this" "testnet""#, |wallet| {
        no(
            wallet.show_message("m/84h/0h sign this", "testnet"),
            "refused",
        )
    }),
    (r#"wallet_address "Registered" 3 1 "signet""#, |wallet| {
        ok(wallet.wallet_address("Registered", 3, 1, "signet"), None)
    }),
    (
        r#"show_address "showaddr" "wpkh m/84h/1h/0h/0/0" "regtest""#,
        |wallet| {
            ok(
                wallet.show_address("showaddr", "wpkh m/84h/1h/0h/0/0", "regtest"),
                None,
            )
        },
    ),
    (r#"slip77"#, |wallet| ok(wallet.slip77(), "slip77".into())),
    (
        r#"check_wallet "Cold storage" "wpkh([73c5da0a/84h/1h/0h])""#,
        |wallet| {
            ok(
                wallet.check_wallet("Cold storage", "wpkh([73c5da0a/84h/1h/0h])"),
                true,
            )
        },
    ),
    (
        r#"add_wallet "Savings" "wpkh([73c5da0a/84h/0h/0h])""#,
        |wallet| {
            ok(
                wallet.add_wallet("Savings", "wpkh([73c5da0a/84h/0h/0h])"),
                (),
            )
        },
    ),
    (r#"rename_wallet "Savings" "Spending""#, |wallet| {
        wallet.rename_wallet("Savings", "Spending")
    }),
    (r#"remove_wallet "Spending""#, |wallet| {
        wallet.remove_wallet("Spending")
    }),
    (r#"generate 24"#, |wallet| {
        no(wallet.generate(24), "no entropy")
    }),
    (r#"phrase"#, |wallet| ok(wallet.phrase(), "phrase".into())),
    (
        r#"load_mnemonic "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about""#,
        |wallet| {
            ok(
                wallet.load_mnemonic(
                    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about",
                ),
                (),
            )
        },
    ),
    (
        r#"set_passphrase "correct horse battery staple""#,
        |wallet| {
            no(
                wallet.set_passphrase("correct horse battery staple"),
                "correct horse battery staple",
            )
        },
    ),
    (
        r#"mnemonic_is_valid "zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong""#,
        |wallet| {
            assert!(wallet.mnemonic_is_valid("zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong"))
        },
    ),
    (r#"load_kept "wallets/default.json""#, |wallet| {
        ok(wallet.load_kept("wallets/default.json"), ())
    }),
    (r#"unload"#, |wallet| wallet.unload()),
    (r#"lock"#, |wallet| wallet.lock()),
    (r#"unlock"#, |wallet| wallet.unlock()),
    (r#"is_locked"#, |wallet| assert!(!wallet.is_locked())),
    (r#"review "cHNidP8BAAA=" "regtest""#, |wallet| {
        ok(wallet.review("cHNidP8BAAA=", "regtest"), Review::default())
    }),
    (r#"sign Provided"#, |wallet| {
        ok(wallet.sign(Sighash::Provided, [0; 32]), "sign".into())
    }),
    (r#"cancel"#, |wallet| wallet.cancel()),
    (r#"seed_qr compact"#, |wallet| {
        ok(
            wallet.seed_qr(SeedQr::Compact),
            Some(("compact".to_string(), b"compact".to_vec())),
        )
    }),
    (r#"bip85 Wif 3"#, |wallet| {
        ok(wallet.bip85(Bip85::Wif, 3), Some("wif".into()))
    }),
    (r#"wallet_export "Default""#, |wallet| {
        ok(
            wallet.wallet_export("Default"),
            Some("wallet_export".into()),
        )
    }),
    (r#"xpub_export "m/84h/1h/0h" "regtest""#, |wallet| {
        ok(wallet.xpub_export("m/84h/1h/0h", "regtest"), None)
    }),
];

/// Every method of the wallet reaches it once, with what it came with: the method and
/// each of its arguments, in the order they were given; its answer comes back whole;
/// and every call is counted under its own method and said under its name. A forward
/// that swaps two arguments, that loses an answer, or that counts a call under
/// another method, fails here, where it compiled and passed before (#59).
#[test]
fn every_method_reaches_the_wallet_with_what_it_came_with() {
    let (mut wallet, stats, kept) = harness(&[]);
    for (_, ask) in ASKED {
        ask(&mut wallet);
    }
    let told = told(&kept);
    assert_eq!(told.len(), ASKED.len(), "every method is asked once");
    for (at, (said, (wanted, _))) in told.iter().zip(&ASKED).enumerate() {
        assert_eq!(said, wanted, "the call {}, from zero", at);
    }
    for (method, (said, _)) in Method::ALL.iter().zip(ASKED) {
        assert_eq!(
            stats.get(*method).calls,
            1,
            "the figures of {}",
            method.name()
        );
        assert!(
            said.starts_with(method.name()),
            "{said} is not a call of {}",
            method.name()
        );
    }
    let said = stats.json();
    let mut names: Vec<&str> = said
        .as_object()
        .unwrap()
        .keys()
        .map(String::as_str)
        .collect();
    names.sort_unstable();
    let mut wanted: Vec<&str> = Method::ALL.iter().map(|method| method.name()).collect();
    wanted.sort_unstable();
    assert_eq!(names, wanted);
}
