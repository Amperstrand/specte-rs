//! The warning of the legacy on an output derived beyond the gap of its wallet
//! (`fill_output_metadata`, src/apps/wallets/manager.py:611-620), and the gaps the wallet
//! keeps for the session as the legacy keeps them (`Wallet.GAP_LIMIT`, `Wallet.gaps` and
//! `update_gaps`, src/apps/wallets/wallet.py:26-38, 187-205; `sign_psbtview`,
//! manager.py:1010-1016).
//!
//! A wallet of the legacy starts with a gap of twenty over each of its branches. While a
//! transaction is read, a copy of the gaps of every wallet that spends in it is raised over
//! the indices its inputs name, on their branch alone (manager.py:920-933), and every
//! output the wallet places is held against that copy, or against the wallet's own gaps
//! where the wallet does not spend in the transaction: at the gap or beyond, the line of
//! the legacy says by how much, and what the last used index was. Once the user confirmed,
//! the gaps of the wallets that spend in it move over every input and output the wallet
//! places, before anything is signed.
//!
//! The unit tests are of logic and text, never of pixels. The table at the end holds the
//! port to the legacy on the same PSBTs: what the wallets app of the legacy put on its
//! confirmation and the gaps it kept once it signed are in `legacy_rows.tsv`, written by
//! `legacy_probe.py` next to it from the code of the legacy itself, on its interpreter
//! built for a host.

use bitcoin::hashes::{sha256d, Hash};
use bitcoin::key::Secp256k1;
use bitcoin::psbt::{Input, Psbt};
use bitcoin::secp256k1::SecretKey;
use bitcoin::{Amount, OutPoint, PublicKey, ScriptBuf, Sequence, Transaction, TxIn, TxOut, Txid};
use specte_crypto::{OsEntropy, RealCrypto};
use specte_model::{Crypto, Review, Sighash, WARNED};
use specte_wallet::network::{self, Network};
use specte_wallet::path::HARDENED;
use specte_wallet::psbt;

/// The test mnemonic of the spec.
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

/// The fingerprint of the test mnemonic, as the stories record it.
const FINGERPRINT: &str = "73c5da0a";

/// The mnemonic of the wallet the device cannot sign for: a second mnemonic of the tests.
const WATCH_WORDS: &str = "zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong";

/// The account of the default wallet, `84h/1h/0h`.
const DEFAULT: [u32; 3] = [84 + HARDENED, 1 + HARDENED, HARDENED];

/// The account of the wallet `Second`, `84h/1h/1h`.
const SECOND: [u32; 3] = [84 + HARDENED, 1 + HARDENED, 1 + HARDENED];

/// The account key of `Second` at `m/84h/1h/1h`, as the keystore of the legacy gives it
/// for the test mnemonic on regtest (`META` of `legacy_probe.out`).
const SECOND_TPUB: &str = "tpubDC8msFGeGuwnP2xwTZBBZSie1BLgRAkJhgzpFYTdpGgZNzguXQhNDVWp7mJbHJUjQQvV2myLU9dkx67a7VAUnzY7yT7nvhHj7FgS4oNivvq";

/// The fingerprint and the account key of the wallet `Watch` at `m/84h/1h/0h`, as the
/// legacy gives them for its mnemonic on regtest (`META` of `legacy_probe.out`).
const WATCH_FINGERPRINT: &str = "3f635a63";
const WATCH_TPUB: &str = "tpubDCgYNDYFCZpc5H8LExm81BQd8YcpJndx14YXjFV5XZrFxexwZKMVAycjDvmdLJELb6NgeVAM4UyGbqVqqdATXQh5FnYkS4C9DkzmFc9A86Z";

/// The gap limit of a wallet of the legacy (`Wallet.GAP_LIMIT`, wallet.py:26).
const GAP_LIMIT: u32 = 20;

/// The line of the legacy when no input got a signature (manager.py:1034).
const NOTHING_SIGNED: &str =
    "We didn't add any signatures!\n\nMaybe you forgot to import the wallet?\n\nScan the wallet descriptor to import it.";

/// What the legacy answered, one line per PSBT: the case, the step of it (its PSBTs run in
/// order on one device), `signed` or the line it refused with (`\n` written as two
/// characters), the label, the change flag and the warnings of every output of its
/// confirmation as one JSON value, the gaps of every wallet once it answered as one JSON
/// value, and the PSBT. A first line says with which PSBTs the gaps are read. Written by
/// `legacy_probe.py` next to this file in
/// `docs/research/experiments/2026-12-12-index-warning/`.
const LEGACY_ROWS: &str =
    include_str!("../../../docs/research/experiments/2026-12-12-index-warning/legacy_rows.tsv");

/// The wallet with the key of the test mnemonic, on regtest as the stories are.
fn wallet() -> RealCrypto {
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(OsEntropy));
    crypto.load_words(WORDS).expect("loaded");
    crypto
}

/// The wallets of the table of the legacy: the one it makes with a new key, a second
/// account of the device, and a wallet of another seed the device cannot sign for.
fn device() -> RealCrypto {
    let mut crypto = wallet();
    crypto
        .add_wallet(
            "Second",
            &format!("wpkh([{FINGERPRINT}/84h/1h/1h]{SECOND_TPUB}/{{0,1}}/*)"),
        )
        .expect("Second is added");
    crypto
        .add_wallet(
            "Watch",
            &format!("wpkh([{WATCH_FINGERPRINT}/84h/1h/0h]{WATCH_TPUB}/{{0,1}}/*)"),
        )
        .expect("Watch is added");
    crypto
}

/// An input of a request: what it spends, and the derivation it names.
#[derive(Clone)]
struct Spend {
    /// The script the spent output pays to.
    script: ScriptBuf,
    /// The key the script is paid to.
    key: PublicKey,
    /// The fingerprint the derivation names for the key.
    fingerprint: [u8; 4],
    /// The derivation from the fingerprint to the key.
    path: Vec<u32>,
    /// The value of the spent output, in satoshi.
    sat: u64,
}

/// An address of an account of the key of the device, at `branch/index`.
fn spend(crypto: &RealCrypto, account: &[u32], branch: u32, index: u32, sat: u64) -> Spend {
    let mut path = account.to_vec();
    path.extend([branch, index]);
    let key = crypto
        .key()
        .expect("key")
        .derive(&path)
        .expect("derived")
        .public_key_with(&Secp256k1::new())
        .expect("public key");
    Spend {
        script: network::p2wpkh(&key),
        key,
        fingerprint: crypto.key().expect("key").fingerprint(),
        path,
        sat,
    }
}

/// An address of the wallet `Watch`, of the seed of its mnemonic, at `branch/index` of
/// `m/84h/1h/0h`.
fn watch(branch: u32, index: u32, sat: u64) -> Spend {
    let secp = Secp256k1::new();
    let seed = specte_wallet::mnemonic::to_seed(WATCH_WORDS, "").expect("a seed");
    let root = specte_wallet::HdKey::from_seed(&seed).expect("the root of the key");
    let mut path = DEFAULT.to_vec();
    path.extend([branch, index]);
    let key = root
        .derive_private_with(&path, &secp)
        .expect("derived")
        .public_key_with(&secp)
        .expect("public key");
    Spend {
        script: network::p2wpkh(&key),
        key,
        fingerprint: root.my_fingerprint_with(&secp).expect("fingerprint"),
        path,
        sat,
    }
}

/// The derivation of a [`Spend`] as the wire has it.
fn derivation(spend: &Spend) -> (bitcoin::bip32::Fingerprint, bitcoin::bip32::DerivationPath) {
    (
        spend.fingerprint.into(),
        spend
            .path
            .iter()
            .map(|index| bitcoin::bip32::ChildNumber::from(*index))
            .collect(),
    )
}

/// A transaction of one coin of the device or of `Watch`: the input is the coin, one
/// payment goes outside, and the rest to the addresses `outputs` name, each with the
/// derivation of the wallet it pays, as a host that knows the wallet sends it. The output
/// at `0` is the payment; `outputs[j]` is the output at `j + 1`.
fn transaction(coin: &Spend, outputs: &[&Spend]) -> String {
    let mut pays = vec![outside(40_000)];
    pays.extend(outputs.iter().map(|output| TxOut {
        value: Amount::from_sat(output.sat),
        script_pubkey: output.script.clone(),
    }));
    let tx = Transaction {
        version: bitcoin::transaction::Version::TWO,
        lock_time: bitcoin::absolute::LockTime::ZERO,
        input: vec![TxIn {
            previous_output: OutPoint {
                txid: Txid::from_raw_hash(sha256d::Hash::hash(&[0x10; 32])),
                vout: 0,
            },
            script_sig: ScriptBuf::new(),
            sequence: Sequence::MAX,
            witness: bitcoin::Witness::default(),
        }],
        output: pays,
    };
    let mut psbt = Psbt::from_unsigned_tx(tx).expect("psbt");
    psbt.inputs[0] = Input {
        witness_utxo: Some(TxOut {
            value: Amount::from_sat(coin.sat),
            script_pubkey: coin.script.clone(),
        }),
        ..Input::default()
    };
    psbt.inputs[0]
        .bip32_derivation
        .insert(coin.key.inner, derivation(coin));
    for (at, output) in outputs.iter().enumerate() {
        psbt.outputs[at + 1]
            .bip32_derivation
            .insert(output.key.inner, derivation(output));
    }
    psbt::encode_base64(&psbt)
}

/// An output to an address nobody of the device knows: never change.
fn outside(sat: u64) -> TxOut {
    let secret = SecretKey::from_slice(&[9; 32]).expect("a secret key");
    let key = PublicKey::new(bitcoin::secp256k1::PublicKey::from_secret_key(
        &Secp256k1::new(),
        &secret,
    ));
    TxOut {
        value: Amount::from_sat(sat),
        script_pubkey: network::p2wpkh(&key),
    }
}

/// Signs what the wallet read last, as a caller that has no confirmation of its own names
/// it: by the digest the review gave ([`RealCrypto::held`]).
fn sign(crypto: &mut RealCrypto) -> Result<String, String> {
    crypto.sign(Sighash::Provided, crypto.held().unwrap_or([0; 32]))
}

/// The lines of the second page that are of the outputs, from its line `N OUTPUTS` on.
fn outputs_of(review: &Review) -> &[String] {
    let from = review
        .page2
        .iter()
        .position(|line| line.ends_with(" OUTPUT") || line.ends_with(" OUTPUTS"))
        .expect("the outputs of the second page");
    &review.page2[from + 1..]
}

/// What the second page warns of one output: the lines the wallet marks as warnings under
/// its address, as the `warnings` of the output on the legacy (transaction.py): from the
/// line of the output up to the line of the next one.
fn warned(review: &Review, at: usize) -> Vec<String> {
    let head = format!("{at}: ");
    let next = format!("{}: ", at + 1);
    let mut lines = outputs_of(review)
        .iter()
        .skip_while(|line| !line.starts_with(&head))
        .skip(1);
    let mut found = Vec::new();
    for line in lines.by_ref() {
        if line.starts_with(&next) {
            break;
        }
        if let Some(text) = line.strip_prefix(WARNED) {
            found.push(text.to_string());
        }
    }
    found
}

/// The label of the output `at` of the second page, as the legacy writes it: nothing after
/// `to` where the output is of no wallet of the device.
fn labelled(review: &Review, at: usize) -> String {
    let head = format!("{at}: ");
    outputs_of(review)
        .iter()
        .find(|line| line.starts_with(&head))
        .unwrap_or_else(|| panic!("the output {at} is on the second page"))
        .rsplit_once(" tBTC to ")
        .expect("a line of an output")
        .1
        .to_string()
}

/// The line of the legacy on an output derived at `index`, held against the gap `allowed`
/// of its branch (manager.py:618-619).
fn line(index: u32, allowed: u32) -> String {
    format!(
        "Derivation index is by {} larger than last known used index {}!",
        index - allowed + GAP_LIMIT,
        allowed - GAP_LIMIT
    )
}

#[test]
fn an_output_within_the_gap_of_its_wallet_is_said_nothing_about_and_one_beyond_it_carries_the_line()
{
    // the wallet spends its first address: the copy of its gap is 21 there (0 + 20 + 1)
    for (index, said) in [
        (0, None),
        (19, None),
        (20, None),
        (21, Some(line(21, 21))),
        (100, Some(line(100, 21))),
    ] {
        let mut crypto = wallet();
        let coin = spend(&crypto, &DEFAULT, 0, 0, 100_000);
        let output = spend(&crypto, &DEFAULT, 0, index, 59_000);
        let review = crypto
            .review(&transaction(&coin, &[&output]), "regtest")
            .expect("reviewed");
        let row = format!("the output at {index}");
        assert_eq!(
            warned(&review, 1),
            said.iter().map(|text| text.to_string()).collect::<Vec<_>>(),
            "{row}: the second page"
        );
        // the first page carries the same line under WARNING!, and only where there is one
        let on_the_page: Vec<&str> = review
            .page
            .iter()
            .filter(|line| line.contains("Derivation index"))
            .map(String::as_str)
            .collect();
        match said {
            Some(text) => assert_eq!(
                on_the_page,
                [format!("{WARNED}WARNING! {text}").as_str()],
                "{row}"
            ),
            None => assert!(on_the_page.is_empty(), "{row}: {on_the_page:?}"),
        }
        // the label is the one of the legacy, whatever is said of the index
        assert_eq!(
            labelled(&review, 1),
            format!("This wallet (Default) #{index}"),
            "{row}"
        );
        // the line is of the output alone: the transaction is warned about nothing
        assert!(review.warnings.is_empty(), "{row}");
    }
}

#[test]
fn the_inputs_of_the_wallet_raise_what_its_outputs_are_held_against_on_their_branch_alone() {
    let mut crypto = wallet();
    let coin = spend(&crypto, &DEFAULT, 0, 5, 100_000);
    let held = spend(&crypto, &DEFAULT, 0, 25, 19_000);
    let beyond = spend(&crypto, &DEFAULT, 0, 26, 40_000);
    let review = crypto
        .review(&transaction(&coin, &[&held, &beyond]), "regtest")
        .expect("reviewed");
    assert!(
        warned(&review, 1).is_empty(),
        "the input at 5 makes the gap 26"
    );
    assert_eq!(warned(&review, 2), [line(26, 26)]);

    // the change branch is not raised by an input of the receiving branch
    let mut crypto = wallet();
    let coin = spend(&crypto, &DEFAULT, 0, 5, 100_000);
    let change = spend(&crypto, &DEFAULT, 1, 20, 59_000);
    let review = crypto
        .review(&transaction(&coin, &[&change]), "regtest")
        .expect("reviewed");
    assert_eq!(labelled(&review, 1), "Default change #20");
    assert_eq!(warned(&review, 1), [line(20, 20)]);
    // a change output that is warned about is on the first page too (transaction.py:74-81)
    assert!(review
        .page
        .contains(&format!("{WARNED}WARNING! {}", line(20, 20))));
    assert!(review.page.contains(&"Default change #20".to_string()));
}

#[test]
fn the_signature_moves_the_gaps_of_the_wallet_and_the_warning_leaves_until_the_new_edge() {
    let mut crypto = wallet();
    let coin = spend(&crypto, &DEFAULT, 0, 0, 100_000);
    let far = spend(&crypto, &DEFAULT, 0, 100, 59_000);
    let first = transaction(&coin, &[&far]);
    let review = crypto.review(&first, "regtest").expect("reviewed");
    assert_eq!(warned(&review, 1), [line(100, 21)]);
    sign(&mut crypto).expect("signed");

    // the wallet used the index: the same transaction is said nothing about
    let review = crypto.review(&first, "regtest").expect("reviewed");
    assert!(warned(&review, 1).is_empty());
    assert_eq!(labelled(&review, 1), "This wallet (Default) #100");

    // 120 is within the gap the signature moved (100 + 20 + 1), 121 is its edge
    let within = spend(&crypto, &DEFAULT, 0, 120, 30_000);
    let edge = spend(&crypto, &DEFAULT, 0, 121, 29_000);
    let review = crypto
        .review(&transaction(&coin, &[&within, &edge]), "regtest")
        .expect("reviewed");
    assert!(warned(&review, 1).is_empty());
    assert_eq!(warned(&review, 2), [line(121, 121)]);
}

#[test]
fn a_wallet_that_does_not_spend_keeps_its_own_gaps_until_it_spends() {
    let mut crypto = device();
    // `Default` spends; the output of `Second` is held against the gaps of `Second` alone
    let coin = spend(&crypto, &DEFAULT, 0, 0, 100_000);
    let output = spend(&crypto, &SECOND, 0, 30, 59_000);
    let review = crypto
        .review(&transaction(&coin, &[&output]), "regtest")
        .expect("reviewed");
    assert_eq!(labelled(&review, 1), "This wallet (Second) #30");
    assert_eq!(warned(&review, 1), [line(30, 20)]);
    sign(&mut crypto).expect("signed");

    // `Second` did not spend there: its gaps are what they were, its own input raising the copy
    let coin = spend(&crypto, &SECOND, 0, 0, 100_000);
    let review = crypto
        .review(&transaction(&coin, &[&output]), "regtest")
        .expect("reviewed");
    assert_eq!(warned(&review, 1), [line(30, 21)]);
    sign(&mut crypto).expect("signed");

    // it used the index: said nothing about
    let review = crypto
        .review(&transaction(&coin, &[&output]), "regtest")
        .expect("reviewed");
    assert!(warned(&review, 1).is_empty());
}

#[test]
fn a_wallet_that_signs_nothing_moves_its_gaps_all_the_same() {
    let mut crypto = device();
    // the device cannot sign for `Watch`: the review is shown, and the signature fails with
    // the line of the legacy, its gaps having moved as the legacy moves them first
    let coin = watch(0, 0, 100_000);
    let far = watch(0, 100, 59_000);
    let first = transaction(&coin, &[&far]);
    let review = crypto.review(&first, "regtest").expect("reviewed");
    assert_eq!(
        warned(&review, 1),
        [line(100, 21), "Watch-only wallet!".to_string()]
    );
    assert_eq!(sign(&mut crypto), Err(format!("error: {NOTHING_SIGNED}")));

    let within = watch(0, 120, 30_000);
    let edge = watch(0, 121, 29_000);
    let review = crypto
        .review(&transaction(&coin, &[&within, &edge]), "regtest")
        .expect("reviewed");
    assert_eq!(warned(&review, 1), ["Watch-only wallet!"]);
    assert_eq!(
        warned(&review, 2),
        [line(121, 121), "Watch-only wallet!".to_string()]
    );
}

/// One PSBT of the table of the legacy, and what the legacy answered.
struct Step {
    /// `signed`, or the line it refused with.
    outcome: String,
    /// For every output: its label, whether the legacy took it for change, and its warnings.
    outputs: Vec<(String, bool, Vec<String>)>,
    /// The gaps of every wallet of the device once the legacy answered.
    gaps: Vec<(String, Vec<u32>)>,
    /// The PSBT the legacy was given.
    psbt: String,
}

/// The table: for every wallet the two PSBTs its gaps are read with (the output derived
/// far beyond any used index, on each branch), and the cases with their PSBTs in order.
fn table() -> (Vec<(String, [String; 2])>, Vec<(String, Vec<Step>)>) {
    let mut lines = LEGACY_ROWS.lines().filter(|line| !line.is_empty());
    let first: Vec<&str> = lines
        .next()
        .expect("the line of the measure")
        .split('\t')
        .collect();
    assert_eq!(first.len(), 6, "six cells to a line");
    assert_eq!(first[0], "measure");
    let measure: Vec<(String, [String; 2])> = serde_json::from_str::<serde_json::Value>(first[4])
        .expect("the PSBTs of the measure")
        .as_object()
        .expect("a wallet to a pair of PSBTs")
        .iter()
        .map(|(name, psbts)| {
            let psbts = psbts.as_array().expect("two PSBTs");
            assert_eq!(psbts.len(), 2, "{name}");
            (
                name.clone(),
                [
                    psbts[0].as_str().expect("a PSBT").to_string(),
                    psbts[1].as_str().expect("a PSBT").to_string(),
                ],
            )
        })
        .collect();
    let mut cases: Vec<(String, Vec<Step>)> = Vec::new();
    for (at, line) in lines.enumerate() {
        let cells: Vec<&str> = line.split('\t').collect();
        assert_eq!(cells.len(), 6, "line {}: six cells to a line", at + 2);
        let (case, step, outcome, outputs, gaps, psbt) = (
            cells[0].to_string(),
            cells[1].parse::<usize>().expect("the step of the case"),
            cells[2].to_string(),
            cells[3],
            cells[4],
            cells[5].to_string(),
        );
        let outputs: Vec<(String, bool, Vec<String>)> =
            serde_json::from_str::<serde_json::Value>(outputs)
                .expect("the outputs of the legacy")
                .as_array()
                .expect("the outputs")
                .iter()
                .map(|output| {
                    (
                        output["label"].as_str().unwrap_or("").to_string(),
                        output["change"].as_bool().unwrap_or(false),
                        output["warnings"]
                            .as_array()
                            .expect("the warnings of the output")
                            .iter()
                            .map(|warning| warning.as_str().expect("a warning").to_string())
                            .collect(),
                    )
                })
                .collect();
        let mut gaps: Vec<(String, Vec<u32>)> = serde_json::from_str::<serde_json::Value>(gaps)
            .expect("the gaps of the legacy")
            .as_object()
            .expect("a wallet to its gaps")
            .iter()
            .map(|(name, gaps)| {
                (
                    name.clone(),
                    gaps.as_array()
                        .expect("the gaps of a wallet")
                        .iter()
                        .map(|gap| gap.as_u64().expect("a gap") as u32)
                        .collect(),
                )
            })
            .collect();
        gaps.sort();
        match cases.last_mut() {
            Some((name, steps)) if *name == case => {
                assert_eq!(steps.len(), step, "{case}: the steps are in order");
                steps.push(Step {
                    outcome,
                    outputs,
                    gaps,
                    psbt,
                });
            }
            _ => {
                assert_eq!(step, 0, "{case} begins at its first step");
                cases.push((
                    case,
                    vec![Step {
                        outcome,
                        outputs,
                        gaps,
                        psbt,
                    }],
                ));
            }
        }
    }
    (measure, cases)
}

/// The gaps of every wallet, read the way the legacy's own review reads them and the
/// device's review reads them: each PSBT of the measure pays an output of the wallet
/// derived far beyond any index it used, from its other branch, and the line of the legacy
/// carries the last used index, the gap less the gap limit. A review that is not signed
/// moves nothing.
fn gaps_of(crypto: &mut RealCrypto, measure: &[(String, [String; 2])]) -> Vec<(String, Vec<u32>)> {
    let mut read = Vec::new();
    for (name, psbts) in measure {
        let mut kept = Vec::new();
        for psbt in psbts.iter() {
            let review = crypto.review(psbt, "regtest").expect("reviewed");
            let line = warned(&review, 1)
                .into_iter()
                .find(|line| line.starts_with("Derivation index is by "))
                .unwrap_or_else(|| {
                    panic!("{name}: the line of the legacy on an output far beyond the gap")
                });
            let last: u32 = line
                .split("last known used index ")
                .nth(1)
                .expect("the last used index in the line")
                .trim_end_matches('!')
                .parse()
                .expect("a number");
            kept.push(last + GAP_LIMIT);
        }
        read.push((name.clone(), kept));
    }
    read.sort();
    read
}

/// Every PSBT the legacy was given is given to the port on a device with the same wallets,
/// in the same order: the port says of every output what the legacy said, puts on the first
/// page what the legacy put there, answers as the legacy answered, and keeps the gaps the
/// legacy kept.
#[test]
fn the_port_says_of_every_output_what_the_legacy_said_and_keeps_the_gaps_it_kept() {
    let (measure, cases) = table();
    assert_eq!(measure.len(), 3, "the wallets of the table");
    assert_eq!(cases.len(), 12, "the cases of the table");
    let mut rows = 0;
    for (case, steps) in &cases {
        // the PSBTs of a case run in order on one device, as they ran on one legacy
        let mut crypto = device();
        for (at, step) in steps.iter().enumerate() {
            let row = format!("{case}, step {at}");
            let review = crypto.review(&step.psbt, "regtest").expect("reviewed");
            for (index, (label, change, warnings)) in step.outputs.iter().enumerate() {
                assert_eq!(
                    labelled(&review, index),
                    *label,
                    "{row}: the label of the output {index}"
                );
                assert_eq!(
                    warned(&review, index),
                    *warnings,
                    "{row}: the output {index} on the second page"
                );
                // the first page: every output is there but a change output nothing is warned
                // about (transaction.py:74-81), under WARNING! where its first warning is
                let shown = !(*change && warnings.is_empty());
                if !label.is_empty() {
                    let on_the_page = review.page.iter().any(|line| line == label);
                    assert_eq!(
                        on_the_page, shown,
                        "{row}: the output {index} on the first page"
                    );
                }
                if shown {
                    for (position, warning) in warnings.iter().enumerate() {
                        let line = if position == 0 {
                            format!("{WARNED}WARNING! {warning}")
                        } else {
                            format!("{WARNED}{warning}")
                        };
                        assert!(
                            review.page.contains(&line),
                            "{row}: the output {index}: {line:?} is not on the first page"
                        );
                    }
                }
            }
            let answered = sign(&mut crypto);
            if step.outcome == "signed" {
                assert!(answered.is_ok(), "{row}: the port answered {answered:?}");
            } else {
                assert_eq!(
                    answered,
                    Err(format!("error: {}", step.outcome.replace("\\n", "\n"))),
                    "{row}: what the port answered"
                );
            }
            assert_eq!(
                gaps_of(&mut crypto, &measure),
                step.gaps,
                "{row}: the gaps of the wallets"
            );
            rows += 1;
        }
    }
    assert_eq!(rows, 19, "the PSBTs the legacy was given");
}
