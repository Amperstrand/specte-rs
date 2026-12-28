//! The screens of a wallet: the line of the policy on an address, on the information and on the confirmation, and the code of an address.

use super::*;

/// The line of the policy the spec records for the wallet the test mnemonic makes
/// (`test_mnemonic["wallet policy"]`): once a key came, the recorded answers say it of the
/// default wallet and give no address, so the screen of an address carries it as its
/// label, as the legacy's does (`add_label(wallet.policy)`, src/apps/wallets/screens.py:
/// 27). A wallet the device does not have is refused, as the wallet of a key refuses it:
/// nothing is said of it, so that a model asking at the wrong place cannot pass for one
/// asking at the screen (#179).
#[test]
fn the_recorded_answers_say_the_policy_the_spec_records() {
    let spec = Spec::load();
    let said = spec.test_mnemonic["wallet policy"]["value"]
        .as_str()
        .expect("the policy is recorded")
        .to_string();
    assert_eq!(said, "Native Segwit, single key");
    let mut crypto = VectorCrypto::new(&spec);
    assert_eq!(
        crypto.wallet_address("Default", 0, 0, "regtest"),
        Err(String::from("error: Wallet not found"))
    );
    crypto
        .load_mnemonic("")
        .expect("every way a key comes is taken");
    let shown = crypto
        .wallet_address("Default", 0, 0, "regtest")
        .expect("nothing is refused")
        .expect("the policy is said");
    assert_eq!(
        (shown.policy.as_str(), shown.address.as_str()),
        (said.as_str(), "")
    );
    assert_eq!(
        crypto.wallet_address("Savings", 0, 0, "regtest"),
        Err(String::from("error: Wallet not found"))
    );
    crypto.rename_wallet("Default", "Savings");
    let said_by = |crypto: &VectorCrypto, wallet: &str| {
        crypto
            .wallet_address(wallet, 0, 0, "regtest")
            .map(|shown| shown.map(|shown| shown.policy))
    };
    assert_eq!(said_by(&crypto, "Savings"), Ok(Some(said.clone())));
    crypto.unload();
    assert_eq!(
        said_by(&crypto, "Savings"),
        Err(String::from("error: Wallet not found"))
    );
    let vars = BTreeMap::from([
        ("network".to_string(), Var::Str("regtest".into())),
        (
            "wallets".to_string(),
            Var::List(vec!["Default".to_string()]),
        ),
    ]);
    let mut model = Model::new(Spec::load(), "wallets.list", vars);
    model.crypto.load_mnemonic("").expect("a key came");
    let shown = model
        .act(&Action::Click("Default".into()))
        .expect("the wallet");
    assert_eq!(shown.state, "wallet.address");
    assert_eq!(shown.labels, [said]);
}

/// The stories of a wallet's address that were written by hand expect the line of the
/// policy on every screen of an address they reach (#179): the expectation is what makes a
/// model that stops asking the wallet fail there, where before only the count of stand-ins
/// saw it. The stories the crawler recorded are not among them yet: a line in a file the
/// crawler writes again is the owner's to allow.
#[test]
fn the_stories_of_an_address_expect_the_line_of_the_policy() {
    let spec = Spec::load();
    let policy = spec.test_mnemonic["wallet policy"]["value"]
        .as_str()
        .expect("the policy is recorded");
    let mut expected = 0;
    for story in spec.stories.iter().filter(|s| {
        matches!(
            s.id.as_str(),
            "wallets.browse_default" | "wallets.rename" | "divergence.wallet_address_after_info"
        )
    }) {
        for step in &story.steps {
            let screen = step
                .get("expect")
                .and_then(|e| e.get("screen"))
                .and_then(|s| s.as_str());
            if screen == Some("wallet_address") {
                assert_eq!(
                    step["expect"]["message"].as_str(),
                    Some(policy),
                    "{} on its screen of an address",
                    story.id
                );
                expected += 1;
            }
        }
    }
    assert_eq!(expected, 10);
}

#[test]
fn wallet_address_qr_code() {
    let (mut model, _) = vm_of("wallet.address");
    // the placeholder of an address nothing holds is no payload: no code is drawn of it
    assert!(snapshot_widgets(&model.spec, &model, &model.snapshot())
        .qrs
        .is_empty());
    model.vars.insert(
        "address".into(),
        Var::Str("bcrt1qw508d6qejxtdg4y5r3zarvary0c5xw7kygt080".into()),
    );
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(vm.template, "wallet_address");
    // one code in the box of the qr row (src/apps/wallets/screens.py:22 qr_width=350):
    // the payload of the row, in the white card of the legacy QRCode component with dark modules
    assert_eq!(vm.qrs.len(), 1);
    let qr = &vm.qrs[0];
    assert_eq!((qr.x, qr.y, qr.w, qr.h), (65, 113, 350, 350));
    assert_eq!(
        qr.text,
        "bitcoin:bcrt1qw508d6qejxtdg4y5r3zarvary0c5xw7kygt080"
    );
    assert_eq!(qr.payload, qr.text.as_bytes());
    assert_eq!(
        (qr.card.as_str(), qr.module.as_str(), qr.radius),
        ("#FFFFFF", "#000000", 10)
    );
    // 51 bytes fit version 4 (33 modules); with the quiet zone of 4 that is 41 modules of
    // 8 px = 328 px, centred in the 350 px box
    assert_eq!((qr.n, qr.modules.len()), (33, 1089));
    assert_eq!(
        (qr.zoom, qr.quiet, qr.mx, qr.my, qr.ms),
        (8, 4, 76, 124, 328)
    );
    // the code changes with the payload: another address is another code in the same box
    let mut model = model;
    model.vars.insert(
        "address".into(),
        Var::Str("bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk".into()),
    );
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(
        vm.qrs[0].text,
        "bitcoin:bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk"
    );
    assert_ne!(vm.qrs[0].modules, qr.modules);
    assert_eq!(
        (vm.qrs[0].x, vm.qrs[0].y, vm.qrs[0].w, vm.qrs[0].h),
        (65, 113, 350, 350)
    );
}

#[test]
fn wallet_policy_label_keeps_prefix_on_confirm_and_info_and_not_on_address() {
    let spec = Spec::load();
    let said = spec.test_mnemonic["wallet policy"]["value"]
        .as_str()
        .expect("the policy is recorded")
        .to_string();
    let prefixed = format!("Policy: {said}");
    let vars = BTreeMap::from([
        ("network".to_string(), Var::Str("regtest".into())),
        (
            "wallets".to_string(),
            Var::List(vec!["Default".to_string()]),
        ),
    ]);
    let mut model = Model::new(spec, "wallets.list", vars);
    model.crypto.load_mnemonic("").expect("a key came");

    let addr = model
        .act(&Action::Click("Default".into()))
        .expect("the wallet");
    assert_eq!(addr.state, "wallet.address");
    // the stand-in wallet gives no address here, so the policy is said alone; the line of an
    // address is judged in `wallet_address_line` and in `tests/crypto.rs`
    assert_eq!(addr.labels, [said.clone()]);
    let addr_vm = snapshot_widgets(&model.spec, &model, &addr);
    assert!(addr_vm.labels.iter().any(|l| l.text == said));
    assert!(addr_vm
        .labels
        .iter()
        .all(|l| !l.text.starts_with("Policy: ")));

    model
        .act(&Action::Click("\u{F013} Settings".into()))
        .expect("wallet menu");
    let info = model
        .act(&Action::Click("Show detailed information".into()))
        .expect("wallet info");
    assert_eq!(info.state, "wallet.info");
    assert_eq!(info.labels, [prefixed.clone()]);
    let info_vm = snapshot_widgets(&model.spec, &model, &info);
    assert_eq!(
        info_vm
            .labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        ["Default", prefixed.as_str()]
    );

    let back = model
        .act(&Action::Click("\u{F053} Back".into()))
        .expect("back to address");
    assert_eq!(back.state, "wallet.address");
    assert_eq!(back.labels, [said.clone()]);

    let confirm = model
        .host_begin("addwallet Savings&wpkh([73c5da0a/44h/1h/0h]tpubDC5/0/*)")
        .expect("confirm wallet");
    assert_eq!(confirm.state, "wallet.confirm");
    assert_eq!(confirm.labels, [prefixed.clone()]);
    let confirm_vm = snapshot_widgets(&model.spec, &model, &confirm);
    assert_eq!(
        confirm_vm
            .labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        ["Add wallet \"Savings\"?", prefixed.as_str()]
    );
}

/// A wallet the host asks about says its line of policy before the screen that asks to
/// confirm it opens (`confirm_new_wallet`, src/apps/wallets/manager.py:671-681): with
/// the recorded answers it is the policy the spec records for the wallet the test
/// mnemonic makes, and no screen of an address has to come first for it to be there.
/// A wallet whose keys are not the device's shows the warning first, and its line on
/// the screen of confirmation that follows. What the screen under the request said of
/// its own wallet is back when the request is over.
#[test]
fn a_wallet_asked_about_shows_its_policy_on_the_screen_of_confirmation() {
    let spec = Spec::load();
    let said = spec.test_mnemonic["wallet policy"]["value"]
        .as_str()
        .expect("the policy is recorded")
        .to_string();
    let vars = BTreeMap::from([
        ("network".to_string(), Var::Str("regtest".into())),
        (
            "wallets".to_string(),
            Var::List(vec!["Default".to_string()]),
        ),
    ]);
    let mut model = Model::new(spec, "wallets.list", vars);
    model.crypto.load_mnemonic("").expect("a key came");
    assert_eq!(model.str_var("policy"), "");
    // the line of the wallet the screen under is at, as its screen of address left it
    model.set("policy", Var::Str("Earlier".into()));

    let confirm = model
        .host_begin("addwallet Savings&wpkh([73c5da0a/44h/1h/0h]tpubDC5/0/*)")
        .expect("confirm wallet");
    assert_eq!(confirm.state, "wallet.confirm");
    assert_eq!(confirm.labels, [format!("Policy: {said}")]);
    let confirm_vm = snapshot_widgets(&model.spec, &model, &confirm);
    assert_eq!(
        confirm_vm
            .labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        [
            "Add wallet \"Savings\"?",
            format!("Policy: {said}").as_str()
        ]
    );
    model.act(&Action::Click("Confirm".into())).expect("added");
    assert_eq!(
        (model.state.as_str(), model.str_var("policy").as_str()),
        ("wallets.list", "Earlier")
    );

    // the keys are not the device's: the warning comes first, then the same screen
    let warned = model
        .host_begin("addwallet Watch&wpkh([73c5da0a/84h/1h/0h]tpubDC5/0/*)")
        .expect("no key of the device");
    assert_eq!(warned.state, "prompt.wallet_nokey");
    let confirm = model
        .act(&Action::Click("Confirm".into()))
        .expect("the screen of confirmation");
    assert_eq!(confirm.state, "wallet.confirm");
    assert_eq!(confirm.labels, [format!("Policy: {said}")]);
}

#[test]
fn a_wallet_made_on_the_device_shows_its_policy_and_is_kept() {
    let spec = Spec::load();
    let vars = BTreeMap::from([
        ("network".to_string(), Var::Str("regtest".into())),
        (
            "wallets".to_string(),
            Var::List(vec!["Default".to_string()]),
        ),
    ]);
    let mut model = Model::new(spec, "xpubs.menu", vars);
    model.crypto.load_mnemonic("").expect("a key came");
    model
        .act(&Action::Click("Single key".into()))
        .expect("single key");
    model
        .act(&Action::Click("\u{F067} Create wallet".into()))
        .expect("create wallet");
    model
        .act(&Action::Click("Nested Segwit".into()))
        .expect("choose type");
    model.act(&Action::Text("OnDevice".into())).expect("name");
    let confirm = model
        .act(&Action::Click("\u{F00C} Done".into()))
        .expect("confirm screen");
    assert_eq!(confirm.state, "wallet.confirm");
    assert_eq!(confirm.labels, ["Policy: Nested Segwit, single key"]);
    let confirm_vm = snapshot_widgets(&model.spec, &model, &confirm);
    assert_eq!(
        confirm_vm
            .labels
            .iter()
            .map(|l| l.text.as_str())
            .collect::<Vec<_>>(),
        [
            "Add wallet \"OnDevice\"?",
            "Policy: Nested Segwit, single key"
        ]
    );
    model
        .act(&Action::Click("Confirm".into()))
        .expect("confirmed");
    assert_eq!(
        model
            .storage
            .read("specte-rs/73c5da0a/regtest/0/meta")
            .expect("meta written"),
        b"{\"name\": \"OnDevice\"}"
    );
    let desc = String::from_utf8(
        model
            .storage
            .read("specte-rs/73c5da0a/regtest/0/descriptor")
            .expect("descriptor written"),
    )
    .expect("utf8");
    assert!(desc.starts_with("sh(wpkh([73c5da0a/84h/1h/0h]"), "{desc}");
    assert!(desc.ends_with("/{0,1}/*))"), "{desc}");
}
