//! The requests of the host: how one is named, what is refused before any screen, what a request reports, and how it leaves the device.

use super::*;

/// A wallet that answers every review with the warning it was made with, signs, and
/// answers every other call with nothing.
struct Warned(bool);

impl Crypto for Warned {
    fn answer(&self, _command: &str, _args: &str, _network: &str) -> Result<String, String> {
        Ok(String::new())
    }
    fn sign_message(&self, _request: &str, _network: &str) -> Result<String, String> {
        Ok(String::new())
    }
    fn show_message(&self, _request: &str, _network: &str) -> Result<ShownMessage, String> {
        Ok(ShownMessage {
            path: String::new(),
            message: String::new(),
        })
    }
    fn wallet_address(
        &self,
        _wallet: &str,
        _index: u32,
        _branch: u32,
        _network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        Ok(None)
    }
    fn show_address(
        &self,
        _command: &str,
        _args: &str,
        _network: &str,
    ) -> Result<Option<ShownAddress>, String> {
        Ok(None)
    }
    fn slip77(&self) -> Result<String, String> {
        Ok(String::new())
    }
    fn check_wallet(&self, _name: &str, _descriptor: &str) -> Result<bool, String> {
        Ok(false)
    }
    fn add_wallet(&mut self, _name: &str, _descriptor: &str) -> Result<(), String> {
        Ok(())
    }
    fn rename_wallet(&mut self, _from: &str, _to: &str) {}
    fn remove_wallet(&mut self, _name: &str) {}
    fn generate(&mut self, _words: usize) -> Result<String, String> {
        Ok(String::new())
    }
    fn phrase(&self) -> Result<String, String> {
        Ok(String::new())
    }
    fn load_mnemonic(&mut self, _words: &str) -> Result<(), String> {
        Ok(())
    }
    fn set_passphrase(&mut self, _passphrase: &str) -> Result<bool, String> {
        Ok(false)
    }
    fn mnemonic_is_valid(&self, _words: &str) -> bool {
        true
    }
    fn load_kept(&mut self, _from: &str) -> Result<(), String> {
        Ok(())
    }
    fn unload(&mut self) {}
    fn lock(&mut self) {}
    fn unlock(&mut self) {}
    fn is_locked(&self) -> bool {
        false
    }
    fn review(&mut self, _psbt: &str, _network: &str) -> Result<Review, String> {
        Ok(Review {
            inputs: 1,
            unknown_wallet: self.0,
            ..Review::default()
        })
    }
    fn sign(&mut self, _sighash: Sighash, _confirmed: [u8; 32]) -> Result<String, String> {
        Ok("signed".into())
    }
    fn cancel(&mut self) {}
}

/// How a request of the host is named: as the host of the legacy names it (#88), and
/// which requests name nothing (#506). The first word is what the 20 first bytes of the
/// request hold before a blank, or the whole of a request shorter than 20 bytes with no
/// blank (`get_prefix`, src/app.py:32-43); a word no app has is no command, and nothing
/// more is read of the request. A request with no first word is read by its first 40
/// bytes, and by nothing else (`parse_stream`); `set_mnemonic` is a call between apps,
/// and no app of the host has the prefix (`cross_app_communicate`,
/// src/specter.py:224-237).
#[test]
fn a_request_is_named_as_the_host_of_the_legacy_names_it() {
    let model = model_with("menu.main", Box::new(Warned(false)));
    let good = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
    let far = "x".repeat(45);
    let long = "x".repeat(24);
    let cases: Vec<(String, &str)> = vec![
        // said by its first word, as each app compares it for equality
        ("fingerprint".into(), "fingerprint"),
        ("xpub m/84h/1h/0h".into(), "xpub"),
        ("getrandom 8".into(), "getrandom"),
        ("bip39:".into(), "backup"),
        ("bip39: x".into(), "backup"),
        // a longer word, or one no app has: no command, and nothing more is read
        ("addwalletXYZ".into(), "import_mnemonic"),
        ("backup".into(), "import_mnemonic"),
        ("backup bip39: x".into(), "import_mnemonic"),
        // a call between apps: the request of no app
        ("set_mnemonic".into(), "import_mnemonic"),
        (format!("set_mnemonic {good}"), "import_mnemonic"),
        // the two rows the table detects by the payload are not said by their name
        (format!("import_mnemonic {good}"), "import_mnemonic"),
        (
            "verify_address bitcoin:bc1qxy?index=0".into(),
            "import_mnemonic",
        ),
        // a first word that is no command, with what a request without a word would have
        // named behind it: the first word names nothing, and nothing more is read
        ("My wallet&wpkh(x)".into(), "import_mnemonic"),
        ("foo sh(x)#abc".into(), "import_mnemonic"),
        ("foo bitcoin:bc1qxy?index=0".into(), "import_mnemonic"),
        ("foo cHNidP8BAAAAAAAAAAAA".into(), "import_mnemonic"),
        ("name index=3".into(), "import_mnemonic"),
        // no first word: 20 bytes or more with no blank in their 20 first bytes. `UR:BYTES/`,
        // or the base64 prefix of a PSBT: a request to sign
        ("UR:BYTES/1/of_x/LB/am".into(), "sign"),
        ("UR:crypto-abc-0000000000".into(), "import_mnemonic"),
        ("cHNidP8BAAAAAAAAAAAA".into(), "sign"),
        // a marker of a descriptor in the first 40 bytes, with no `?` there: a wallet to add
        ("tr(xyzabcdefghi)#abc".into(), "addwallet"),
        (format!("{long}sh(x)#abc"), "addwallet"),
        ("bc1qxy2kgdygjrsqtzq?x&y".into(), "import_mnemonic"),
        (format!("{far}&wpkh(x)"), "import_mnemonic"),
        (format!("{far}?index=3"), "import_mnemonic"),
        // the scheme of an address, or `index=` in the first 40 bytes: an address to verify
        ("bitcoin:bc1qxy2kgdygjr".into(), "verify_address"),
        ("BITCOIN:BC1QXY2KGDYGJR".into(), "verify_address"),
        ("bc1qxy2kgdygjrsqtzq2?index=3".into(), "verify_address"),
        // under 20 bytes with no blank, the request is its own word: one no app has
        ("UR:BYTES/1/of_x".into(), "import_mnemonic"),
        ("cHNidP8BAAAAAAAA".into(), "import_mnemonic"),
        ("tr(x)#abc".into(), "import_mnemonic"),
        ("bc1q?x&y".into(), "import_mnemonic"),
        ("bitcoin:bc1qxy".into(), "import_mnemonic"),
        ("BITCOIN:BC1Q".into(), "import_mnemonic"),
    ];
    for (request, named) in cases {
        assert_eq!(model.cmd_of(&request), named, "{request:?}");
    }
}

/// `set_mnemonic` from a host: refused as the legacy refuses what no app knows, with no
/// screen and no frame (#88).
#[test]
fn a_host_set_mnemonic_is_refused_as_what_no_app_knows() {
    // the wallet the stories run with: thirteen words make no key (`Warned` says yes to
    // every text, which is what it is for)
    let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
    let request = "set_mnemonic abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
    assert!(model.host_begin(request).is_none());
    assert_eq!(model.host_result, Some(Model::no_app_knows(request)));
    assert_eq!(model.state, "menu.main");
    assert!(model.stack.is_empty());
}

/// `import_mnemonic` is the name of a row the table detects by the payload, not a word an
/// app has: a host that says it is refused as what no app knows, and the words behind it
/// are not read as a mnemonic on their own (#506).
#[test]
fn a_request_saying_import_mnemonic_is_refused_word_and_all() {
    let good = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
    let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
    let request = format!("import_mnemonic {good}");
    assert!(model.host_begin(&request).is_none());
    assert_eq!(model.host_result, Some(Model::no_app_knows(&request)));
    // the words on their own open the import
    assert_eq!(
        model.host_begin(good).expect("the screen").state,
        "mnemonic.imported"
    );
}

#[test]
fn words_that_make_no_key_are_refused_as_the_legacy_refuses_them() {
    // src/apps/backup.py:23-25: the app judges the words before it makes a screen;
    // src/hosts/usb.py:169-170 answers "error: " and the message of the error alone. The
    // wallet the stories run with judges by the count of the words, so twelve with no
    // checksum pass it: that is not asked of it here
    for request in ["bip39: zebra", "bip39:"] {
        let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
        assert!(
            model.host_begin(request).is_none(),
            "{request}: no screen opens"
        );
        assert_eq!(
            model.host_result.as_deref(),
            Some("error: Invalid mnemonic!"),
            "{request}"
        );
        assert_eq!(model.state, "menu.main", "{request}");
        assert!(model.stack.is_empty(), "{request}");
    }
}

/// A label that is nothing, or only space, is refused before any screen, as the legacy
/// refuses it: the label is read after the prefix and stripped, and one that is nothing
/// raises before the Prompt is made (src/apps/label.py:33-35); the USB host answers
/// "error: " and the message of the error alone (src/hosts/usb.py:169-170). A request of
/// the word alone is left at its end by `get_prefix` (src/app.py): there is no label to read.
#[test]
fn a_label_that_is_nothing_is_refused_before_any_screen() {
    for request in ["setlabel", "setlabel ", "setlabel    "] {
        let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
        let label_before = model.str_var("label");
        assert!(
            model.host_begin(request).is_none(),
            "{request:?}: no screen opens"
        );
        assert_eq!(
            model.host_result.as_deref(),
            Some("error: Device label cannot be empty"),
            "{request:?}"
        );
        assert_eq!(model.state, "menu.main", "{request:?}");
        assert!(model.stack.is_empty(), "{request:?}");
        assert_eq!(
            model.str_var("label"),
            label_before,
            "{request:?}: the label is not touched"
        );
    }
}

/// A count of bytes that the legacy refuses is refused before any screen, and the line of a
/// negative count carries the count (src/apps/getrandom.py:31-40: negative, or over 1000;
/// a count that is no number leaves the default of 32 bytes). The USB host answers "error: "
/// and the message of the error alone (src/hosts/usb.py:169-170).
#[test]
fn a_count_of_bytes_the_app_refuses_is_refused_before_any_screen() {
    let refused = [
        ("getrandom -1", "error: Seriously? -1 bytes? No..."),
        ("getrandom -5", "error: Seriously? -5 bytes? No..."),
        ("getrandom 1001", "error: Sorry, 1k bytes max."),
    ];
    for (request, line) in refused {
        let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
        assert!(
            model.host_begin(request).is_none(),
            "{request:?}: no screen opens"
        );
        assert_eq!(model.host_result.as_deref(), Some(line), "{request:?}");
        assert_eq!(model.state, "menu.main", "{request:?}");
        assert!(model.stack.is_empty(), "{request:?}");
    }
    // what the app does not refuse is not refused by the model
    for request in [
        "getrandom",
        "getrandom 32",
        "getrandom 1000",
        "getrandom 0",
        "getrandom abc",
    ] {
        let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
        assert!(model.host_begin(request).is_none(), "{request:?}");
        let answered = model.host_result.unwrap_or_default();
        assert!(!answered.starts_with("error:"), "{request:?}: {answered}");
    }
}

#[test]
fn a_message_request_the_app_refuses_is_refused_before_any_screen() {
    let refused = [
        (
            "signmessage 00000000/84h/1h/0h/0/0 ascii:hello specter",
            "error: Not my fingerprint",
        ),
        (
            "signmessage 00000000/84h/1h/0h/0/0 hello specter",
            "error: Not my fingerprint",
        ),
        (
            "signmessage m/84h/1h/0h/0/0 hello specter",
            "error: Invalid message encoding!",
        ),
        (
            "signmessage 73c5da0a/84h/1h/0h/0/0 hello specter",
            "error: Invalid message encoding!",
        ),
    ];
    for (request, line) in refused {
        let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
        assert!(
            model.host_begin(request).is_none(),
            "{request:?}: no screen opens"
        );
        assert_eq!(model.host_result.as_deref(), Some(line), "{request:?}");
        assert_eq!(model.state, "menu.main", "{request:?}");
        assert!(model.stack.is_empty(), "{request:?}");
    }
    let accepted = [
        "signmessage m/84h/1h/0h/0/0 ascii:hello specter",
        "signmessage m/84h/1h/0h/0/0 base64:aGVsbG8=",
        "signmessage 73c5da0a/84h/1h/0h/0/0 ascii:hello specter",
    ];
    for request in accepted {
        let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
        let snap = model.host_begin(request).expect("prompt opens");
        assert_eq!(snap.state, "prompt.signmessage", "{request:?}");
    }
}

/// The snapshot a host request reports is the first popup of that request, not that of an
/// earlier request of the same kind in the story (#93). The story `host.setlabel` asks
/// `setlabel Foo` and confirms, then `setlabel Bar` and cancels; the title of the prompt
/// carries the requested label and its message the current one (`src/apps/label.py:36-39`).
#[test]
fn a_request_made_again_reports_its_own_popup() {
    let mut model = Model::new(Spec::load(), "menu.main", BTreeMap::new());
    let first = model
        .host("setlabel Foo", Some("Confirm"))
        .expect("answered");
    assert!(first.title.contains("Foo"), "{:?}", first.title);
    assert_eq!(model.host_result.as_deref(), Some("Foo"));
    let second = model
        .host("setlabel Bar", Some("Cancel"))
        .expect("answered");
    assert!(
        second.title.contains("Bar"),
        "the popup reported is that of the second request: {:?}",
        second.title
    );
    assert!(
        second.message.contains("Foo"),
        "its message names the label as it is: {:?}",
        second.message
    );
    assert_eq!(model.host_result.as_deref(), Some("error: User cancelled"));
}

/// The flags of a review go with the request they were read for, turned down or
/// signed: nothing is left that the rows of a later screen could ask about, or that
/// could be signed.
#[test]
fn the_flags_of_a_review_do_not_outlive_its_request() {
    let mut model = model_with("menu.main", Box::new(Warned(true)));
    assert_eq!(
        model.host_begin("sign psbt").expect("a screen").state,
        "prompt.unknown_wallet"
    );
    assert!(!model.host_flags.is_empty());
    model
        .act(&Action::Click("Cancel".into()))
        .expect("cancelled");
    assert!(model.host_flags.is_empty(), "nothing left to warn about");
    assert!(!model.review_open, "nothing left to sign");
    assert!(!model.vars.contains_key("num_inputs"));

    let mut model = model_with("menu.main", Box::new(Warned(true)));
    assert_eq!(
        model.host_begin("sign psbt").expect("a screen").state,
        "prompt.unknown_wallet"
    );
    assert!(!model.host_flags.is_empty());
    model
        .act(&Action::Click("Confirm".into()))
        .expect("through the warning");
    assert_eq!(model.state, "tx.confirm");
    assert!(
        !model.host_flags.is_empty(),
        "the screens of the request still ask"
    );
    model.act(&Action::Click("Confirm".into())).expect("signed");
    assert_eq!(model.state, "alert.tx_signed");
    assert_eq!(model.host_result.as_deref(), Some("signed"));
    assert!(!model.review_open);
    // the user closes the alert: the request is over, and answers with what was signed
    model.act(&Action::Click("Close".into())).expect("closed");
    assert!(model.host_flags.is_empty());
    assert!(!model.vars.contains_key("num_inputs"));
    assert_eq!(model.host_result.as_deref(), Some("signed"), "not a cancel");
}

/// Over USB the signature comes back with the PSBT itself: the alert that says the
/// transaction is signed does not stay up, and the screen the request opened over is back.
#[test]
fn a_signature_asked_over_usb_leaves_no_alert_on_the_screen() {
    let (wallet, asked) = Bound::new();
    let mut model = model_with("menu.main", Box::new(wallet));
    model.host("sign psbt-a", Some("Confirm")).expect("signed");
    assert_eq!(
        *asked.lock().unwrap(),
        [digest("psbt-a")],
        "the wallet is asked with the digest the review gave"
    );
    assert_eq!(model.host_result.as_deref(), Some("signed"));
    assert_eq!(
        model.state, "menu.main",
        "no alert of the signature stays up"
    );
    assert!(!model.in_host_request);
}

/// A signature the user backs out of over USB leaves the device as it was, and the screen
/// under the request is shown once: nothing is popped a second time.
#[test]
fn a_signature_backed_out_of_over_usb_shows_the_screen_under_it_once() {
    let (wallet, asked) = Bound::new();
    let mut model = model_with("menu.main", Box::new(wallet));
    model
        .host("sign psbt-a", Some("Cancel"))
        .expect("cancelled");
    assert_eq!(model.host_result.as_deref(), Some("error: User cancelled"));
    assert!(
        asked.lock().unwrap().is_empty(),
        "the wallet is asked for nothing"
    );
    assert_eq!(model.state, "menu.main");
    assert_eq!(
        model
            .trace
            .iter()
            .map(|s| s.state.clone())
            .collect::<Vec<_>>(),
        ["menu.main", "tx.confirm", "menu.main"]
    );
}

/// The label of the device is not touched by a request the user backs out of, a
/// transaction's included; the label the user backs out of is not the label, and the one
/// confirmed is.
#[test]
fn a_request_backed_out_of_leaves_the_label_of_the_device_alone() {
    let (wallet, _) = Bound::new();
    let mut model = model_with("menu.main", Box::new(wallet));
    model.set("label", Var::Str("Specter of the test".into()));
    model
        .host("sign psbt-a", Some("Cancel"))
        .expect("cancelled");
    assert_eq!(
        model.str_var("label"),
        "Specter of the test",
        "a signature backed out of touches no label"
    );
    model
        .host("setlabel New", Some("Cancel"))
        .expect("cancelled");
    assert_eq!(
        (
            model.str_var("label").as_str(),
            model.host_result.as_deref()
        ),
        ("Specter of the test", Some("error: User cancelled"))
    );
    model
        .host("setlabel Newer", Some("Confirm"))
        .expect("confirmed");
    assert_eq!(
        (
            model.str_var("label").as_str(),
            model.host_result.as_deref()
        ),
        ("Newer", Some("Newer"))
    );
}
