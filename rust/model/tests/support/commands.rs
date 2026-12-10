// The places of a session where a request of the host can arrive, and the eighteen commands
// of the spec's command table, one request each. One file for the tests of the model
// (rust/model/tests/session_authz.rs) and for those of the wallet
// (rust/crypto/tests/session_authz.rs): each includes it, so both send the same requests to
// the same places.
/// The PIN of the stories.
pub const PIN: &str = "1234";
/// What a device closed to its host answers, whichever wallet is behind it.
pub const REFUSAL: &str = "error: Device is locked";
/// The test mnemonic of the stories: the key of the tables of the spec.
pub const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
/// Another valid mnemonic (the key of all zeros), for a request that brings another key.
pub const OTHER_WORDS: &str = "zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong";
pub const FINGERPRINT: &str = "73c5da0a";
pub const XPUB: &str = "tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba";
/// An address of the test mnemonic on regtest, at `m/84h/1h/0h/0/0`. The tests of the
/// wallet name the address the real wallet answers instead.
#[allow(dead_code)]
pub const AN_ADDRESS: &str = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";
pub const SIGN: &str = "sign cHNidP8BAHECAAAAAQWaIPxj7qSA0cbaKKz5Lk43V/8/FZeQw+IQ2tV6eJnbAAAAAAD9////AgfVTQUAAAAAFgAUUzfXvW1SC/+493dPMkR+9Ua1+7mAlpgAAAAAABYAFCwSoUTerJLG437IpfbWF8DgWx6kAAAAAAABAR8Kl+YFAAAAABYAFC80qhzwClOwVaKRoDp9RfCmmItSIgYDXUnszVTQCZ5DZ2J3x6bUYl1hHaiKXfSb+VF6d5Gnd6UYc8XaClQAAIABAACAAAAAgAEAAAAAAAAAACICAzra7/AYOHv1KHXP0Kgv8paA8ELhUBDLW3FrKXZzZpg2GHPF2gpUAACAAQAAgAAAAIABAAAAAgAAAAAA";

/// Where the device is when the host asks.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Place {
    /// The first start: no PIN is set, the screen asks for one.
    NoPin,
    /// A start with a PIN set: the device is locked.
    PinSetLocked,
    /// The PIN was entered, the device has no key (the init menu).
    EnteredNoKey,
    /// A key is loaded and unlocked (the main menu).
    Unlocked,
    /// "Lock device" was tapped: the PIN is asked again.
    Locked,
    /// The PIN was entered again after the lock.
    UnlockedAgain,
    /// On the way to the export of the key: the keystore is locked and asks for the PIN.
    ExportPin,
    /// The device was wiped and started over.
    AfterReset,
}

pub const PLACES: [Place; 8] = [
    Place::NoPin,
    Place::PinSetLocked,
    Place::EnteredNoKey,
    Place::Unlocked,
    Place::Locked,
    Place::UnlockedAgain,
    Place::ExportPin,
    Place::AfterReset,
];

/// The places where the port is closed to its host: the four where the legacy has its hosts
/// disabled, and the PIN prompt of the export, where the keystore of the legacy is locked and
/// its hosts are on.
pub const CLOSED: [Place; 5] = [
    Place::NoPin,
    Place::PinSetLocked,
    Place::Locked,
    Place::ExportPin,
    Place::AfterReset,
];

pub fn slug(place: Place) -> &'static str {
    match place {
        Place::NoPin => "no PIN set",
        Place::PinSetLocked => "PIN set, locked",
        Place::EnteredNoKey => "PIN entered, no key",
        Place::Unlocked => "unlocked",
        Place::Locked => "locked by `Lock device`",
        Place::UnlockedAgain => "unlocked again",
        Place::ExportPin => "export of the key: PIN asked",
        Place::AfterReset => "after a wipe",
    }
}

/// The screen the device is on in a place.
pub fn state_of(place: Place) -> &'static str {
    match place {
        Place::NoPin | Place::AfterReset => "pin.setup.choose",
        Place::PinSetLocked | Place::Locked | Place::ExportPin => "pin.enter",
        Place::EnteredNoKey => "menu.init",
        Place::Unlocked | Place::UnlockedAgain => "menu.main",
    }
}

/// The eighteen commands, by the id the command table of the spec gives them, each with one
/// request. `first_address` is an address of the default wallet at index 0: the request that
/// verifies an address names it.
pub fn commands(first_address: &str) -> Vec<(&'static str, String)> {
    vec![
        ("fingerprint", "fingerprint".into()),
        ("xpub", "xpub m/44h/1h/0h".into()),
        ("listwallets", "listwallets".into()),
        ("addwallet", format!("addwallet Imported&wpkh([{FINGERPRINT}/44h/1h/0h]{XPUB}/0/*)")),
        ("sign", SIGN.into()),
        ("showaddr", "showaddr wpkh m/84h/1h/0h/0/0".into()),
        ("verify_address", format!("bitcoin:{first_address}?index=0")),
        ("signmessage", "signmessage m/84h/1h/0h/0/0 ascii:hello from the host".into()),
        ("getrandom", "getrandom 8".into()),
        ("getlabel", "getlabel".into()),
        ("setlabel", "setlabel Foo".into()),
        ("slip77", "slip77".into()),
        ("backup", format!("bip39: {WORDS}")),
        ("import_mnemonic", WORDS.into()),
        ("set_mnemonic", format!("set_mnemonic {WORDS}")),
        ("addasset", "addasset 00 Liquid".into()),
        ("dumpassets", "dumpassets".into()),
        (
            "coldcard / specter / bluewallet exports",
            format!("{{\"label\": \"Imported wallet\", \"descriptor\": \"wpkh([{FINGERPRINT}/44h/1h/0h]{XPUB}/0/*)\"}}"),
        ),
    ]
}

/// The label that takes a request of the host on: the prompts by Confirm, the screen of an
/// address by Close, as the legacy returns the address however that screen closes.
pub fn go(cmd: &str) -> &'static str {
    match cmd {
        "showaddr" | "verify_address" => "Close",
        _ => "Confirm",
    }
}

/// The label by which the user backs out of a request.
pub fn leave(cmd: &str) -> &'static str {
    match cmd {
        "showaddr" | "verify_address" => "Close",
        _ => "Cancel",
    }
}

/// A device on its first screen, with a PIN set or without one, and the clock of the caller
/// behind it. The PIN the device has is the one of the stories: a model started with a PIN
/// set and none stored would take only the empty PIN.
pub fn booted(
    pin_set: bool,
    crypto: Box<dyn specte_model::Crypto>,
    clock: fn() -> Box<dyn specte_model::Clock>,
) -> specte_model::Model {
    let spec = specte_model::Spec::load();
    let mut vars = std::collections::BTreeMap::new();
    vars.insert(
        "network".to_string(),
        specte_model::Var::Str("regtest".into()),
    );
    vars.insert("pin_set".to_string(), specte_model::Var::Bool(pin_set));
    vars.insert("pin".to_string(), specte_model::Var::Str(PIN.into()));
    vars.insert("first_boot".to_string(), specte_model::Var::Bool(true));
    specte_model::Model::with_crypto(spec, "boot", vars, clock(), crypto)
}

pub fn tap(model: &mut specte_model::Model, label: &str) {
    let said = specte_model::normalize_label(&specte_model::alias(label, &model.spec));
    model
        .act(&specte_model::Action::Click(said))
        .unwrap_or_else(|refused| panic!("{label}: {refused}"));
}

pub fn pin(model: &mut specte_model::Model, value: &str) {
    model
        .act(&specte_model::Action::Pin(value.into()))
        .unwrap_or_else(|refused| panic!("pin {value}: {refused}"));
}

fn typed(model: &mut specte_model::Model, words: &str) {
    model
        .act(&specte_model::Action::Mnemonic(words.into()))
        .unwrap_or_else(|refused| panic!("words: {refused}"));
}

/// The way to another smartcard: the storage of the card, then "Use a different card". The
/// device waits on the prompt of the switch, and nothing is closed yet.
pub fn to_card_switch(model: &mut specte_model::Model) {
    model.vars.insert(
        "keystore.storage_button".to_string(),
        specte_model::Var::Str("Smartcard storage".into()),
    );
    tap(model, "Settings");
    tap(model, "Smartcard storage");
    tap(model, "Use a different card");
}

/// The key of the stories, typed by the user on the recover screen: the device is at the init
/// menu, without a PIN, and ends on the main menu.
fn with_key(model: &mut specte_model::Model) {
    pin(model, PIN);
    pin(model, PIN);
    tap(model, "Enter recovery phrase");
    typed(model, WORDS);
    tap(model, "<DONE>");
}

/// The device brought to a place by what the user taps, with the wallet `wallet` behind it.
pub fn at(
    place: Place,
    wallet: &dyn Fn(&specte_model::Spec) -> Box<dyn specte_model::Crypto>,
    clock: fn() -> Box<dyn specte_model::Clock>,
) -> specte_model::Model {
    // the PIN is set on the way, so that the device has one to ask for after a lock
    let mut model = match place {
        Place::NoPin => booted(false, wallet(&specte_model::Spec::load()), clock),
        Place::PinSetLocked | Place::EnteredNoKey => {
            booted(true, wallet(&specte_model::Spec::load()), clock)
        }
        _ => {
            let mut model = booted(false, wallet(&specte_model::Spec::load()), clock);
            with_key(&mut model);
            model
        }
    };
    match place {
        Place::NoPin | Place::PinSetLocked | Place::Unlocked => {}
        Place::EnteredNoKey => pin(&mut model, PIN),
        Place::Locked => tap(&mut model, "Lock device"),
        Place::UnlockedAgain => {
            tap(&mut model, "Lock device");
            pin(&mut model, PIN);
        }
        Place::ExportPin => {
            tap(&mut model, "Settings");
            tap(&mut model, "Show recovery phrase");
            tap(&mut model, "Confirm");
        }
        Place::AfterReset => {
            tap(&mut model, "Settings");
            tap(&mut model, "Device settings");
            tap(&mut model, "Wipe the device");
            tap(&mut model, "Confirm");
        }
    }
    assert_eq!(
        model.state,
        state_of(place),
        "the device is not at {}",
        slug(place)
    );
    model
}

/// The answer to a request the user answers with `label`, and the first screen the request
/// opened, if any.
pub fn asked(
    model: &mut specte_model::Model,
    request: &str,
    label: &str,
) -> (Option<String>, String) {
    let was = model.state.clone();
    let screens = model.trace.len();
    if let Err(refused) = model.host(request, Some(label)) {
        return (None, format!("`{label}` is refused: {refused}"));
    }
    let screen = model.trace[screens..]
        .iter()
        .find(|snap| snap.state != was)
        .map(|snap| snap.state.clone());
    let answer = model
        .host_result
        .clone()
        .unwrap_or_else(|| format!("(no answer: the device waits on {})", model.state));
    (screen, answer)
}
