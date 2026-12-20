//! The side of the port in the differential run (`tools/differential/`): one JSON case
//! per line of the standard input, one JSON answer per line of the standard output.
//!
//! A case is `{"id": <number>, "cmd": "<name>", ...}` and its answer is
//! `{"id": <number>, "answer": {...}}`. An answer is what a function of the port returns
//! for the case, a refusal `{"error": <class>, "message": <text>}`, `{"panic": <text>}`
//! where the port panics, `{"unreachable": <why>}` for an input the driver cannot read,
//! or `{"out_of_domain": <why>}` for an input the typed API of the port cannot take (a
//! key that is not 32 bytes): nothing of the port is asked then.
//!
//! Two layers, named by the command (`tools/differential/README.md` lists what each one
//! pairs with in the legacy):
//!
//! - the library: a function of `specte-wallet`, `specte-model::seal` or
//!   `specte-qr-encode` is called as it is. A refusal carries the class of the legacy
//!   exception the crate reports for it (`Error::class`), and that class is the contract
//!   of the crate: two sides that refuse with the same class are at parity there. The
//!   errors of the QR encoders carry no class of the legacy, so they give the name of
//!   their variant.
//! - the host surface (`host_*`): the line a host reads, as `specte-crypto` gives it
//!   behind the `Crypto` seam: `answer` for a table command, `sign_message`,
//!   `check_wallet` and then `add_wallet` for `addwallet`, the way the model drives them
//!   when the user taps Confirm. There the line is compared whole, an error line included.
//! - the doors of the model (`host_import_mnemonic`, `host_backup`): the request is asked
//!   of `Model::host_begin` itself, with the real wallet behind it, as a host sends it:
//!   the screen it opens and the words their table shows, the line the host reads once
//!   Confirm is tapped, and the key the device holds after it.
//!
//! Nothing here is a test of the port: a divergence is a finding to triage, and the ledger
//! of the tool (`known_divergences.json`) says which ones are known.

use std::cell::RefCell;
use std::collections::BTreeMap;
use std::io::{self, BufRead, BufWriter, Write};
use std::panic::{self, AssertUnwindSafe};

use bitcoin::hex::{Case, DisplayHex, FromHex};
use bitcoin::secp256k1::Secp256k1;
use serde_json::{json, Map, Value};
use specte_crypto::RealCrypto;
use specte_model::seal;
use specte_model::{Crypto, Model, Spec, SystemClock, Var};
use specte_qr_encode::{PsbtQr, QrFormat};
use specte_wallet::bip85;
use specte_wallet::descriptor::{Descriptor, Reading};
use specte_wallet::{mnemonic, path, slip132, xpub};
use specte_wallet::{Error, HdKey, Network};

type Fields = Map<String, Value>;

thread_local! {
    static PANIC: RefCell<String> = const { RefCell::new(String::new()) };
}

/// The master key of the last mnemonic the driver was asked for: the cases of a run come
/// sorted by kind, so one derivation of the seed serves many cases of a row.
#[derive(Default)]
struct Keys {
    words: String,
    passphrase: String,
    root: Option<Result<HdKey, Error>>,
}

impl Keys {
    fn root(&mut self, words: &str, passphrase: &str) -> Result<HdKey, Error> {
        if self.words != words || self.passphrase != passphrase {
            self.root = Some(mnemonic::root_key(words, passphrase));
            self.words = String::from(words);
            self.passphrase = String::from(passphrase);
        }
        match self.root.as_ref() {
            Some(Ok(root)) => Ok(root.clone()),
            Some(Err(error)) => Err(*error),
            None => Err(Error::KeyStoreError),
        }
    }
}

fn text<'a>(case: &'a Fields, key: &str) -> &'a str {
    case.get(key).and_then(Value::as_str).unwrap_or("")
}

fn number(case: &Fields, key: &str) -> Option<u64> {
    case.get(key).and_then(Value::as_u64)
}

fn network_of(case: &Fields) -> Option<Network> {
    match case.get("network") {
        Some(Value::String(name)) => Network::from_name(name),
        _ => None,
    }
}

fn refused(error: Error) -> Value {
    json!({ "error": error.class(), "message": error.to_string() })
}

fn seal_refused(error: seal::SealError) -> Value {
    json!({ "error": error.class(), "message": error.message() })
}

fn qr_refused(error: specte_qr_encode::Error) -> Value {
    json!({ "error": format!("{error:?}"), "message": error.to_string() })
}

fn hex(bytes: &[u8]) -> String {
    bytes.to_hex_string(Case::Lower)
}

fn unhex(text: &str) -> Option<Vec<u8>> {
    Vec::<u8>::from_hex(text).ok()
}

fn array<const N: usize>(case: &Fields, key: &str, what: &str) -> Result<[u8; N], Value> {
    let bytes = unhex(text(case, key))
        .ok_or_else(|| json!({ "unreachable": format!("{what} is not hex") }))?;
    bytes.try_into().map_err(|_| {
        // every caller of the legacy hands `aead_encrypt` a key of 32 bytes (the hashes of
        // helpers.py and the secrets of its keystores); a key of another length is of no
        // caller, and the port has no room for it
        json!({ "out_of_domain": format!("{what} is not {N} bytes: the API of the port takes no other length") })
    })
}

/// Every command the driver answers. `hello` says them: the orchestrator holds its own kinds
/// against them, so a driver built before a kind was added is refused at the start of a run,
/// not asked cases it answers as unknown.
const COMMANDS: &[&str] = &[
    "path_parse",
    "slip132",
    "mnemonic_is_valid",
    "seed",
    "root_key",
    "bip85_mnemonic",
    "bip85_wif",
    "bip85_xprv",
    "bip85_hex",
    "xpub_export",
    "descriptor_parse",
    "descriptor_wallet",
    "descriptor_address",
    "aead_encrypt",
    "aead_decrypt",
    "qr_text_parts",
    "qr_bcur_parts",
    "host_fingerprint",
    "host_xpub",
    "host_signmessage",
    "host_addwallet",
    "host_showaddr",
    "host_verify_address",
    "host_showaddr_multi",
    "host_verify_address_multi",
    "host_import_mnemonic",
    "host_backup",
];

/// The answer to one case, by its command.
fn answer(keys: &mut Keys, case: &Fields) -> Value {
    let (words, passphrase) = (text(case, "words"), text(case, "passphrase"));
    match text(case, "cmd") {
        "hello" => json!({ "commands": COMMANDS }),
        "mnemonic_is_valid" => json!({ "valid": mnemonic::is_valid(words) }),
        "seed" => match mnemonic::to_seed(words, passphrase) {
            Ok(seed) => json!({ "seed": hex(&seed) }),
            Err(error) => refused(error),
        },
        "root_key" => match keys
            .root(words, passphrase)
            .and_then(|root| root.to_base58(None))
        {
            Ok(xprv) => json!({ "xprv": xprv }),
            Err(error) => refused(error),
        },
        "bip85_mnemonic" => {
            let Some(num_words) = number(case, "num_words") else {
                return json!({ "unreachable": "num_words is a number" });
            };
            let index = match u32_index(case) {
                Ok(index) => index,
                Err(answer) => return answer,
            };
            match keys
                .root(words, passphrase)
                .and_then(|root| bip85::derive_mnemonic(&root, num_words as usize, index))
            {
                Ok(mnemonic) => json!({ "mnemonic": mnemonic }),
                Err(error) => refused(error),
            }
        }
        "bip85_wif" => {
            let index = match u32_index(case) {
                Ok(index) => index,
                Err(answer) => return answer,
            };
            match keys
                .root(words, passphrase)
                .and_then(|root| bip85::derive_wif(&root, index))
            {
                Ok(wif) => json!({ "wif": wif }),
                Err(error) => refused(error),
            }
        }
        "bip85_xprv" => {
            let index = match u32_index(case) {
                Ok(index) => index,
                Err(answer) => return answer,
            };
            match keys
                .root(words, passphrase)
                .and_then(|root| bip85::derive_xprv(&root, index))
            {
                Ok(xprv) => json!({ "xprv": xprv }),
                Err(error) => refused(error),
            }
        }
        "bip85_hex" => {
            let Some(num_bytes) = number(case, "num_bytes") else {
                return json!({ "unreachable": "num_bytes is a number" });
            };
            let index = match u32_index(case) {
                Ok(index) => index,
                Err(answer) => return answer,
            };
            match keys
                .root(words, passphrase)
                .and_then(|root| bip85::derive_hex(&root, num_bytes as usize, index))
            {
                Ok(bytes) => json!({ "hex": hex(&bytes) }),
                Err(error) => refused(error),
            }
        }
        "path_parse" => match path::parse(text(case, "path")) {
            Ok(steps) => json!({ "steps": steps }),
            Err(error) => refused(error),
        },
        "slip132" => {
            let network = match case.get("network") {
                None | Some(Value::Null) => None,
                Some(_) => match network_of(case) {
                    Some(network) => Some(network),
                    None => return json!({ "unreachable": "unknown network" }),
                },
            };
            match path::parse(text(case, "path"))
                .and_then(|steps| slip132::detect_version(&steps, text(case, "default"), network))
            {
                Ok(version) => json!({ "version": hex(&version) }),
                Err(error) => refused(error),
            }
        }
        "xpub_export" => {
            let Some(network) = network_of(case) else {
                return json!({ "unreachable": "a network is required" });
            };
            match keys.root(words, passphrase).and_then(|root| {
                let fingerprint = root.my_fingerprint()?;
                xpub::export(&root, text(case, "derivation"), network, fingerprint)
            }) {
                Ok(shown) => json!({
                    "derivation": shown.derivation,
                    "canonical": shown.canonical,
                    "slip132": shown.slip132,
                    "prefix": shown.prefix,
                }),
                Err(error) => refused(error),
            }
        }
        "descriptor_parse" | "descriptor_wallet" => {
            let strict = text(case, "cmd") == "descriptor_parse";
            let reading = if strict {
                Reading::Strict
            } else {
                Reading::Wallet
            };
            let raw = text(case, "descriptor");
            // the strict reading is `Descriptor.from_string`: no name comes before the descriptor
            let parsed = if strict {
                Descriptor::parse(raw).map(|descriptor| (String::new(), descriptor))
            } else {
                Descriptor::parse_named(raw, reading)
            };
            match parsed {
                Ok((name, descriptor)) => {
                    let mut answer = json!({
                        "policy": descriptor.policy(),
                        "multisig": descriptor.is_multisig(),
                        "k": descriptor.threshold(),
                        "n": descriptor.keys().len(),
                        "sorted": descriptor.is_sorted(),
                        "branches": descriptor.num_branches(),
                        "text": descriptor.to_string(),
                    });
                    if !strict {
                        answer["name"] = Value::String(name);
                    }
                    answer
                }
                Err(error) => refused(error),
            }
        }
        "descriptor_address" => {
            // the branch is 0 where the case names none, as `get_address` of the legacy
            // takes it by default (src/apps/wallets/wallet.py:147-160)
            let (Some(index), branch) =
                (number(case, "index"), number(case, "branch").unwrap_or(0))
            else {
                return json!({ "unreachable": "index and branch are numbers" });
            };
            let (Ok(index), Ok(branch)) = (u32::try_from(index), u32::try_from(branch)) else {
                return json!({ "out_of_domain": "the index and the branch are u32 in the port" });
            };
            let Some(network) = network_of(case) else {
                return json!({ "unreachable": "a network is required" });
            };
            let secp = Secp256k1::new();
            match Descriptor::parse_wallet(text(case, "descriptor"))
                .and_then(|descriptor| descriptor.address_with(&secp, index, branch))
                .and_then(|derived| derived.address(network))
            {
                Ok(address) => json!({ "address": address.to_string() }),
                Err(error) => refused(error),
            }
        }
        "aead_encrypt" => {
            let key = match array::<32>(case, "key", "the key") {
                Ok(key) => key,
                Err(error) => return error,
            };
            let iv = match array::<16>(case, "iv", "the IV") {
                Ok(iv) => iv,
                Err(error) => return error,
            };
            let (Some(adata), Some(plaintext)) =
                (unhex(text(case, "adata")), unhex(text(case, "plaintext")))
            else {
                return json!({ "unreachable": "adata and plaintext are hex" });
            };
            json!({ "data": hex(&seal::aead_encrypt(&key, &adata, &plaintext, &iv)) })
        }
        "aead_decrypt" => {
            let key = match array::<32>(case, "key", "the key") {
                Ok(key) => key,
                Err(error) => return error,
            };
            let Some(data) = unhex(text(case, "data")) else {
                return json!({ "unreachable": "data is hex" });
            };
            match seal::aead_decrypt(&data, &key) {
                Ok((adata, plaintext)) => {
                    json!({ "adata": hex(&adata), "plaintext": hex(&plaintext) })
                }
                Err(error) => seal_refused(error),
            }
        }
        "qr_text_parts" | "qr_bcur_parts" => {
            let Some(data) = unhex(text(case, "data")) else {
                return json!({ "unreachable": "data is hex" });
            };
            let Some(max_part_len) = number(case, "max_part_len") else {
                return json!({ "unreachable": "max_part_len is a number" });
            };
            let format = if text(case, "cmd") == "qr_text_parts" {
                QrFormat::Text
            } else {
                QrFormat::LegacyBcur
            };
            match PsbtQr::new(format, &data, max_part_len as usize) {
                Err(error) => qr_refused(error),
                Ok(qr) => {
                    let count = qr.seq_len();
                    let parts: Vec<String> = (0..count).map(|index| qr.part_at(index)).collect();
                    json!({ "seq_len": count, "parts": parts, "full": qr.full(None).unwrap_or_default() })
                }
            }
        }
        "host_fingerprint"
        | "host_xpub"
        | "host_signmessage"
        | "host_addwallet"
        | "host_showaddr"
        | "host_verify_address"
        | "host_showaddr_multi"
        | "host_verify_address_multi" => host(case),
        "host_import_mnemonic" | "host_backup" => doors(case),
        other => json!({ "unreachable": format!("unknown command {other:?}") }),
    }
}

/// The `index` of a case as the `u32` the port takes, or the answer that says it cannot.
fn u32_index(case: &Fields) -> Result<u32, Value> {
    match number(case, "index") {
        Some(index) => u32::try_from(index)
            .map_err(|_| json!({ "unreachable": "the index is a u32 in the port" })),
        None => Err(json!({ "unreachable": "index is a number" })),
    }
}

/// The line a host reads, behind the `Crypto` seam of the model, for a device that holds
/// the key of the case and whose user taps Confirm at every screen.
fn host(case: &Fields) -> Value {
    let network_name = match case.get("network") {
        None | Some(Value::Null) => "regtest",
        Some(Value::String(name)) => name.as_str(),
        Some(_) => return json!({ "unreachable": "network is a name" }),
    };
    let Some(network) = Network::from_name(network_name) else {
        return json!({ "unreachable": "unknown network" });
    };
    let mut crypto = RealCrypto::new(network);
    if let Err(why) = crypto.load_words(text(case, "words")) {
        return json!({ "unreachable": format!("no key: {why}") });
    }
    // the passphrase of the case is entered in the settings of the device, as the legacy
    // derives its key again with one
    let passphrase = text(case, "passphrase");
    if !passphrase.is_empty() {
        if let Err(why) = crypto.with_passphrase(passphrase) {
            return json!({ "unreachable": format!("no key: {why}") });
        }
    }
    let line = |result: Result<String, String>| result.unwrap_or_else(|refused| refused);
    let args = text(case, "args");
    match text(case, "cmd") {
        "host_fingerprint" => {
            json!({ "line": line(crypto.answer("fingerprint", "", network_name)) })
        }
        "host_xpub" => json!({ "line": line(crypto.answer("xpub", args, network_name)) }),
        "host_signmessage" => json!({ "line": line(crypto.sign_message(args, network_name)) }),
        "host_addwallet" => json!({
            "addwallet": wallet_added(&mut crypto, args),
            "listwallets": line(crypto.answer("listwallets", "", network_name)),
        }),
        "host_showaddr"
        | "host_verify_address"
        | "host_showaddr_multi"
        | "host_verify_address_multi" => {
            // a wallet the host added before the request, or none: the `Default` wallet is
            // there in both
            let added = match case.get("add").and_then(Value::as_str) {
                Some(add) => wallet_added(&mut crypto, add),
                None => String::from("none"),
            };
            let (word, request) = if text(case, "cmd").starts_with("host_showaddr") {
                ("showaddr", format!("showaddr {args}"))
            } else {
                // no command word: the wallets app reads the request as one to verify an
                // address when its first 40 bytes name an index, or under the scheme of
                // Bitcoin (`parse_stream`, src/apps/wallets/manager.py:196-203)
                let request = text(case, "request");
                let head = &request.as_bytes()[..request.len().min(40)];
                let names_an_index = head.windows(6).any(|window| window == b"index=");
                if !request.starts_with("bitcoin:")
                    && !request.starts_with("BITCOIN:")
                    && !names_an_index
                {
                    return json!({ "unreachable": "the wallets app does not read the request as one to verify an address" });
                }
                ("verify_address", request.to_string())
            };
            // `host_begin` of the model: one with its command word is what follows the word
            let asked = request
                .strip_prefix(&format!("{word} "))
                .unwrap_or(&request);
            // the host is answered the address `showaddr` shows, or success for one it
            // verified, when the screen closes (`wallet.address`, rust/model/src/host.rs)
            let answered =
                crypto
                    .show_address(word, asked, network_name)
                    .map(|shown| match (&shown, word) {
                        (_, "verify_address") => String::from("success"),
                        (Some(shown), _) => shown.address.clone(),
                        (None, _) => String::from("success"),
                    });
            json!({ "addwallet": added, "line": line(answered) })
        }
        _ => unreachable!("the caller names the host commands"),
    }
}

/// What the host reads for an `addwallet` request: the check of the model, then the adding.
fn wallet_added(crypto: &mut RealCrypto, args: &str) -> String {
    // `host_wallet` of the model (rust/model/src/host_answer.rs): the name is what stands
    // before the last `&`, trimmed, and `Untitled` where there is none or it is empty; the
    // rest is the descriptor
    let (name, descriptor) = match args.rsplit_once('&') {
        Some((name, descriptor)) => (name.trim(), descriptor),
        None => ("Untitled", args),
    };
    let name = if name.is_empty() { "Untitled" } else { name };
    match crypto.check_wallet(name, descriptor) {
        Err(refused) => refused,
        Ok(_) => match crypto.add_wallet(name, descriptor) {
            Ok(()) => String::from("success"),
            Err(refused) => refused,
        },
    }
}

/// The device the two doors of a mnemonic are asked of: a model on its main menu, so its
/// host is open (`host_closed` is false there), with the key of the case in its wallet
/// where the case names one and no key otherwise. The wallet is the real one, as on the
/// board.
fn device(case: &Fields, network_name: &str) -> Result<Model, String> {
    let network = Network::from_name(network_name).ok_or("unknown network")?;
    let mut crypto = RealCrypto::new(network);
    let words = text(case, "words");
    if !words.is_empty() {
        crypto
            .load_words(words)
            .map_err(|why| format!("no key: {why}"))?;
    }
    // the passphrase of the case is the one in the settings of the device, as the legacy
    // derives its key again with one
    let passphrase = text(case, "passphrase");
    if !passphrase.is_empty() {
        crypto
            .with_passphrase(passphrase)
            .map_err(|why| format!("no key: {why}"))?;
    }
    let mut variables = BTreeMap::new();
    variables.insert(
        String::from("network"),
        Var::Str(String::from(network_name)),
    );
    Ok(Model::with_crypto(
        Spec::load(),
        "menu.main",
        variables,
        Box::new(SystemClock),
        Box::new(crypto),
    ))
}

/// The two doors of a mnemonic of the model (`Model::host_begin`, rust/model/src/host.rs),
/// with the real wallet behind them: a bare text of words a host sends for an import, and
/// `bip39:` with a phrase for a backup. The request is asked of a model as a host sends
/// it: what screen it opens first and the words its table shows (`screen` and `words`,
/// both empty where none opens), and then the request asked again on a device of its own and
/// Confirm tapped at every screen of it, the line the host reads (`line`), followed by the
/// key the device holds after the request (`after`): the fingerprint as a host reads it, or `none` where
/// that request is refused, a device without a key refusing it in its own words on either
/// side (the line as it was read is `after_asked`).
fn doors(case: &Fields) -> Value {
    let network_name = match case.get("network") {
        None | Some(Value::Null) => "regtest",
        Some(Value::String(name)) => name.as_str(),
        Some(_) => return json!({ "unreachable": "network is a name" }),
    };
    let request = text(case, "request");
    if request.is_empty() {
        // the USB host of the legacy answers an empty line and asks no app
        // (`process_command`, src/hosts/usb.py:70-73): no door is asked on either side
        return json!({ "unreachable": "an empty request: the USB host answers an empty line and asks no app" });
    }
    let mut model = match device(case, network_name) {
        Ok(model) => model,
        Err(why) => return json!({ "unreachable": why }),
    };
    let (screen, words) = match model.host_begin(request) {
        Some(shown) => {
            let words = model.phrase_for(&shown.state);
            (shown.state, words)
        }
        None => (String::new(), String::new()),
    };
    // The request is asked again on a device of its own: one request at a time
    // (`Model::host_begin`), a request the first question left open would refuse the second
    // with `Device is busy`. Nothing of the first was confirmed, so the device holds what it
    // held.
    let mut model = match device(case, network_name) {
        Ok(model) => model,
        Err(why) => return json!({ "unreachable": why }),
    };
    let asked = model
        .host(request, Some("Confirm"))
        .map_err(|why| json!({ "error": "ModelError", "message": why }));
    if let Err(answer) = asked {
        return answer;
    }
    let line = model.host_result.take().unwrap_or_default();
    if let Err(why) = model.host("fingerprint", None) {
        return json!({ "error": "ModelError", "message": why });
    }
    let asked = model.host_result.take().unwrap_or_default();
    let after = if asked.starts_with("error:") {
        String::from("none")
    } else {
        asked.clone()
    };
    json!({ "screen": screen, "words": words, "line": line, "after": after, "after_asked": asked })
}

fn write_line(out: &mut impl Write, id: &Value, answer: &Value) {
    let _ = writeln!(out, "{}", json!({ "id": id, "answer": answer }));
    let _ = out.flush();
}

fn main() {
    panic::set_hook(Box::new(|info| {
        let text = info.to_string();
        PANIC.with(|held| *held.borrow_mut() = text);
    }));
    let stdin = io::stdin();
    let mut out = BufWriter::new(io::stdout().lock());
    let mut keys = Keys::default();
    for line in stdin.lock().lines() {
        let line = line.unwrap_or_default();
        if line.trim().is_empty() {
            continue;
        }
        let case: Value = match serde_json::from_str(&line) {
            Ok(case) => case,
            Err(why) => {
                write_line(
                    &mut out,
                    &Value::Null,
                    &json!({ "unreachable": format!("not JSON: {why}") }),
                );
                continue;
            }
        };
        let id = case.get("id").cloned().unwrap_or(Value::Null);
        let Some(map) = case.as_object() else {
            write_line(
                &mut out,
                &id,
                &json!({ "unreachable": "a case is an object" }),
            );
            continue;
        };
        let answer = panic::catch_unwind(AssertUnwindSafe(|| answer(&mut keys, map)))
            .unwrap_or_else(|_| {
                // a panic leaves the key of the driver in no known state
                keys = Keys::default();
                let text = PANIC.with(|held| held.borrow().clone());
                json!({ "panic": text })
            });
        write_line(&mut out, &id, &answer);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hello_names_every_command_the_driver_answers() {
        let hello = json!({ "cmd": "hello" });
        let said = answer(&mut Keys::default(), hello.as_object().unwrap());
        let said: Vec<&str> = said["commands"]
            .as_array()
            .expect("hello answers the commands")
            .iter()
            .map(|command| command.as_str().expect("a command is a word"))
            .collect();
        assert_eq!(said, COMMANDS);
        assert_eq!(
            said.len(),
            said.iter().collect::<std::collections::BTreeSet<_>>().len()
        );
        for command in COMMANDS {
            // a command of the list is one the match below answers: with no field of its own
            // it refuses or says the case unreachable, and never says the command unknown
            let case = json!({ "cmd": command });
            let answered = answer(&mut Keys::default(), case.as_object().unwrap());
            let unknown = match answered.get("unreachable").and_then(Value::as_str) {
                Some(text) => text.starts_with("unknown command"),
                None => false,
            };
            assert!(
                !unknown,
                "`{command}` is said by `hello` and answered by nobody"
            );
        }
    }
}
