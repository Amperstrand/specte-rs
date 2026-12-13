//! The screen of a master public key: its switches, its captions and its code.

use super::*;

/// The forms of the key of the test mnemonic on the screen of Single key, as the legacy
/// simulator showed them (#199): the canonical key, its SLIP-132 form, and the origin.
fn xpub_forms() -> (String, String, String) {
    let spec = Spec::load();
    let shown = &spec.test_mnemonic["xpub screens"]["regtest/m/84h/1h/0h"];
    let text = |key: &str| shown[key].as_str().expect("the recorded forms").to_string();
    (text("canonical"), text("slip132"), text("origin"))
}

/// The screen of a master public key of Single key, as the legacy opens it
/// (src/apps/xpubs/screens.py:8-54): the title, under the code the caption that is also
/// the code (the origin before the key in its SLIP-132 form), the two captions of the
/// switches, both switches on, and the three buttons.
#[test]
fn xpub_screen_qr_switches_and_captions() {
    let (_canonical, slip132, origin) = xpub_forms();
    let vars = BTreeMap::from([("network".to_string(), Var::Str("regtest".into()))]);
    let mut model = Model::new(Spec::load(), "xpubs.menu", vars);
    let shown = model
        .act(&Action::Click("Single key".into()))
        .expect("Single key");
    assert_eq!(shown.state, "xpub.show");
    assert_eq!(shown.message, format!("{origin}{slip132}"));
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(vm.template, "xpub");
    // title, the caption under the code, then the two captions of the switches (left
    // aligned in their boxes, the body font)
    let texts: Vec<(i64, i64, i64, i64, bool, &str)> = vm
        .labels
        .iter()
        .map(|l| (l.x, l.y, l.w, l.h, l.center, l.text.as_str()))
        .collect();
    let caption = format!("{origin}{slip132}");
    assert_eq!(texts.len(), 4);
    assert_eq!(texts[0], (20, 20, 440, 31, true, "Your master public key"));
    assert_eq!(texts[1], (20, 420, 440, 48, true, caption.as_str()));
    // the caption has no space to break at: it wraps anywhere, like lv.label breaks a word longer than its line
    assert_eq!((vm.labels[1].wrap, vm.labels[1].char_wrap), (true, true));
    // the captions run from their box up to their switch (370), so the 22 px text is not elided
    assert_eq!(
        &texts[2..],
        &[
            (40, 500, 330, 24, false, "Show derivation path"),
            (40, 560, 330, 24, false, "Use SLIP-132")
        ]
    );
    // two switches in their spec boxes, both on as the legacy opens the screen, and a tap on
    // each sends its caption
    let switches: Vec<(i64, i64, i64, i64, bool, &str)> = vm
        .switches
        .iter()
        .map(|s| (s.x, s.y, s.w, s.h, s.on, s.action.as_str()))
        .collect();
    assert_eq!(
        switches,
        [
            (370, 497, 60, 30, true, "Show derivation path"),
            (370, 557, 60, 30, true, "Use SLIP-132")
        ]
    );
    // one code of the caption in the 320 px box the legacy passes (qr_width=320): 131 bytes
    // need version 8 (49 modules), with the quiet zone 57 modules of 5 px = 285 px, centred
    assert_eq!(vm.qrs.len(), 1);
    let qr = &vm.qrs[0];
    assert_eq!((qr.x, qr.y, qr.w, qr.h), (80, 80, 320, 320));
    assert_eq!(qr.text, caption);
    assert_eq!(qr.payload, caption.as_bytes());
    assert_eq!(
        (
            qr.n,
            qr.modules.len(),
            qr.zoom,
            qr.quiet,
            qr.mx,
            qr.my,
            qr.ms
        ),
        (49, 2401, 5, 4, 97, 97, 285)
    );
    // the three buttons of the state fill the three button boxes of the template
    let buttons: Vec<(i64, i64, i64, i64, &str)> = vm
        .buttons
        .iter()
        .map(|b| (b.x, b.y, b.w, b.h, b.text.as_str()))
        .collect();
    assert_eq!(
        buttons,
        [
            (20, 610, 210, 70, "Save to SD"),
            (250, 610, 210, 70, "Create wallet"),
            (20, 700, 440, 70, "Close")
        ]
    );
    // the origin and the form follow the derivation the user chose: Show more keys > Single
    // Nested Segwit is m/49h/1h/0h, where the legacy showed the key in the form of a nested
    // account (the recorded answers hold what the spec records for that derivation too)
    let (nested, _) = xpub_at("Show more keys", "Single Nested Segwit\nm/49h/1h/0h");
    assert_eq!(nested.snapshot().message, "[73c5da0a/49h/1h/0h]upub5EFU65HtV5TeiSHmZZm7FUffBGy8UKeqp7vw43jYbvZPpoVsgU93oac7Wk3u6moKegAEWtGNF8DehrnHtv21XXEMYRUocHqguyjknFHYfgY");
}

/// The rows of the flows that open the screen of a master public key with the forms of a key
/// hold the same three forms as the test mnemonic of the spec (`test_mnemonic["xpub screens"]`),
/// which the recorded answers read: the same legacy text in two places, held equal here.
#[test]
fn the_forms_of_the_key_of_the_stories_are_the_same_in_the_flows_and_in_the_test_mnemonic() {
    let spec = Spec::load();
    let screens = spec.test_mnemonic["xpub screens"]
        .as_object()
        .expect("the xpub screens of the test mnemonic");
    let mut held = BTreeMap::new();
    for t in spec
        .transitions
        .iter()
        .filter(|t| t.to.as_deref() == Some("xpub.show"))
    {
        let text = |key: &str| {
            t.set
                .iter()
                .find(|op| op["op"] == "set" && op["key"] == key)
                .and_then(|op| op["value"].as_str())
                .unwrap_or_default()
                .to_string()
        };
        let origin = text("xpub.origin");
        if origin.is_empty() {
            continue;
        }
        held.insert(origin, (text("xpub.canonical"), text("xpub.slip132")));
    }
    assert_eq!(
        held.len(),
        screens.len() - 1,
        "every derivation of the test mnemonic has its row: {held:?}"
    );
    for (where_, forms) in screens
        .iter()
        .filter(|(where_, _)| !where_.starts_with('$'))
    {
        let text = |key: &str| forms[key].as_str().expect("a text").to_string();
        assert_eq!(
            held.get(&text("origin")),
            Some(&(text("canonical"), text("slip132"))),
            "{where_}"
        );
    }
}

/// The model on the screen of a master public key, reached through the menu.
fn xpub_at(entry: &str, key: &str) -> (Model, ScreenWidgets) {
    let vars = BTreeMap::from([("network".to_string(), Var::Str("regtest".into()))]);
    let mut model = Model::new(Spec::load(), "xpubs.menu", vars);
    if entry == "Show more keys" {
        model
            .act(&Action::Click(entry.into()))
            .expect("Show more keys");
    }
    model.act(&Action::Click(key.into())).expect("the key");
    assert_eq!(model.state, "xpub.show");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    (model, vm)
}

/// The four positions of the two switches of the screen of a master public key, as the
/// legacy's simulator showed them (#199, a finger on each switch; `toggle_event`,
/// src/apps/xpubs/screens.py:66-73): the caption and the code say the same thing at each,
/// the screen stays, and each switch stands where its caption's last tap put it.
#[test]
fn xpub_screen_four_positions_of_the_switches() {
    let (canonical, slip132, origin) = xpub_forms();
    let (mut model, vm) = xpub_at("", "Single key");
    // (what the caption says, what the code holds, where the switches stand)
    let shown = |model: &Model| {
        let snap = model.snapshot();
        let vm = snapshot_widgets(&model.spec, model, &snap);
        assert_eq!(model.state, "xpub.show", "the screen stays");
        assert_eq!(
            snap.message, vm.qrs[0].text,
            "the caption and the code say the same thing"
        );
        let switches: Vec<(bool, String)> = vm
            .switches
            .iter()
            .map(|s| (s.on, s.action.clone()))
            .collect();
        (snap.message, vm.qrs[0].payload.clone(), switches)
    };
    let both = || {
        vec![
            (true, "Show derivation path".to_string()),
            (true, "Use SLIP-132".to_string()),
        ]
    };
    let path_only = || {
        vec![
            (true, "Show derivation path".to_string()),
            (false, "Use SLIP-132".to_string()),
        ]
    };
    let slip_only = || {
        vec![
            (false, "Show derivation path".to_string()),
            (true, "Use SLIP-132".to_string()),
        ]
    };
    // both on, as the legacy opens the screen
    let (text, payload, switches) = shown(&model);
    assert_eq!(
        (text.as_str(), payload, switches),
        (
            format!("{origin}{slip132}").as_str(),
            format!("{origin}{slip132}").into_bytes(),
            both()
        )
    );
    // "Use SLIP-132" off: the canonical key under the origin
    model
        .act(&Action::Click("Use SLIP-132".into()))
        .expect("the switch of SLIP-132");
    let (text, payload, switches) = shown(&model);
    assert_eq!(
        (text.as_str(), payload, switches),
        (
            format!("{origin}{canonical}").as_str(),
            format!("{origin}{canonical}").into_bytes(),
            path_only()
        )
    );
    // "Show derivation path" off too: the canonical key alone
    model
        .act(&Action::Click("Show derivation path".into()))
        .expect("the switch of the path");
    let (text, payload, switches) = shown(&model);
    let none = || {
        vec![
            (false, "Show derivation path".to_string()),
            (false, "Use SLIP-132".to_string()),
        ]
    };
    assert_eq!(
        (text.as_str(), payload, switches),
        (canonical.as_str(), canonical.clone().into_bytes(), none())
    );
    // "Use SLIP-132" on again: the key in its SLIP-132 form alone
    model
        .act(&Action::Click("Use SLIP-132".into()))
        .expect("the switch of SLIP-132");
    let (text, payload, switches) = shown(&model);
    assert_eq!(
        (text.as_str(), payload, switches),
        (slip132.as_str(), slip132.clone().into_bytes(), slip_only())
    );
    // "Show derivation path" on again: the screen is as it opened
    model
        .act(&Action::Click("Show derivation path".into()))
        .expect("the switch of the path");
    assert_eq!(shown(&model).0, format!("{origin}{slip132}"));
    assert_eq!(
        vm.qrs[0].modules,
        snapshot_widgets(&model.spec, &model, &model.snapshot()).qrs[0].modules,
        "the code of the first position, module for module"
    );
    // nothing of the switches is kept for the next visit: the screen opens with both on
    model
        .act(&Action::Click("Use SLIP-132".into()))
        .expect("the switch of SLIP-132");
    model.act(&Action::Click("Close".into())).expect("Close");
    model
        .act(&Action::Click("Single key".into()))
        .expect("Single key, again");
    assert_eq!(model.snapshot().message, format!("{origin}{slip132}"));
}

/// Where the path has no SLIP-132 form the screen has no switch for it, as the legacy's
/// (`if slip132 is not None`, src/apps/xpubs/screens.py:38-44): on Single Taproot only the
/// switch of the path is drawn, and a click on "Use SLIP-132" is refused.
#[test]
fn xpub_screen_without_a_slip132_form_has_no_switch_for_it() {
    let (mut model, vm) = xpub_at("Show more keys", "Single Taproot\nm/86h/1h/0h");
    let switches: Vec<(bool, &str)> = vm
        .switches
        .iter()
        .map(|s| (s.on, s.action.as_str()))
        .collect();
    assert_eq!(switches, [(true, "Show derivation path")]);
    let texts: Vec<&str> = vm.labels.iter().map(|l| l.text.as_str()).collect();
    assert_eq!(texts, ["Your master public key", "[73c5da0a/86h/1h/0h]tpubDDfvzhdVV4unsoKt5aE6dcsNsfeWbTgmLZPi8LQDYU2xixrYemMfWJ3BaVneH3u7DBQePdTwhpybaKRU95pi6PMUtLPBJLVQRpzEnjfjZzX", "Show derivation path"]);
    let line = "no transition for \"click\" in state \"xpub.show\"";
    assert_eq!(
        model.act(&Action::Click("Use SLIP-132".into())),
        Err(line.into())
    );
    // the switch of the path turns all the same: the key alone
    let shown = model
        .act(&Action::Click("Show derivation path".into()))
        .expect("the switch of the path");
    assert_eq!(shown.message, "tpubDDfvzhdVV4unsoKt5aE6dcsNsfeWbTgmLZPi8LQDYU2xixrYemMfWJ3BaVneH3u7DBQePdTwhpybaKRU95pi6PMUtLPBJLVQRpzEnjfjZzX");
}

/// The code and the caption of the screen of a master public key follow the forms the
/// wallet answers, not the recorded ones: another key's forms are shown as they are
/// given, and a wallet that refuses the derivation leaves no key.
#[test]
fn xpub_screen_code_follows_the_key_of_the_model() {
    struct Forms(Option<ShownXpub>);
    impl Crypto for Forms {
        fn answer(&self, _command: &str, _args: &str, _network: &str) -> Result<String, String> {
            Ok(String::new())
        }
        fn sign_message(&self, _request: &str, _network: &str) -> Result<String, String> {
            Ok(String::new())
        }
        fn show_message(&self, _request: &str, _network: &str) -> Result<ShownMessage, String> {
            Err("refused".into())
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
            Err("refused".into())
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
            Ok(Review::default())
        }
        fn sign(&mut self, _sighash: Sighash, _confirmed: [u8; 32]) -> Result<String, String> {
            Ok(String::new())
        }
        fn cancel(&mut self) {}
        fn xpub_export(
            &self,
            _derivation: &str,
            _network: &str,
        ) -> Result<Option<ShownXpub>, String> {
            self.0
                .clone()
                .map(Some)
                .ok_or_else(|| "error: Unknown error".into())
        }
    }
    let other = "tpubDCAEGbq3DZjU3xe5kuwhddqa4jQDUMw1bnWEL6RqH2LJVREpCZE9BZNHvzcoBEAKqApr85YWPSuvq9NCrCaTtr7rNWRzmJ2ri4CTqWnTH8Z";
    let vars = BTreeMap::from([("network".to_string(), Var::Str("regtest".into()))]);
    // a wallet that answered the forms of another key: the code is the key in its SLIP-132
    // form under the origin the wallet gave
    let forms = ShownXpub {
        canonical: other.into(),
        slip132: String::new(),
        origin: "[deadbeef/84h/1h/0h]".into(),
    };
    let mut model = Model::with_crypto(
        Spec::load(),
        "xpubs.menu",
        vars.clone(),
        Box::new(SystemClock),
        Box::new(Forms(Some(forms))),
    );
    model
        .act(&Action::Click("Single key".into()))
        .expect("the key");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert_eq!(vm.qrs.len(), 1);
    assert_eq!(vm.qrs[0].text, format!("[deadbeef/84h/1h/0h]{other}"));
    assert_eq!(vm.labels[1].text, format!("[deadbeef/84h/1h/0h]{other}"));
    // a wallet that refuses the derivation: no code, and the caption without a key
    let mut model = Model::with_crypto(
        Spec::load(),
        "xpubs.menu",
        vars,
        Box::new(SystemClock),
        Box::new(Forms(None)),
    );
    model
        .act(&Action::Click("Single key".into()))
        .expect("the key");
    let vm = snapshot_widgets(&model.spec, &model, &model.snapshot());
    assert!(vm.qrs.is_empty());
    // the title, and the caption of the switch of the path alone: no form, no switch of SLIP-132
    let texts: Vec<&str> = vm.labels.iter().map(|l| l.text.as_str()).collect();
    assert_eq!(texts, ["Your master public key", "Show derivation path"]);
}
