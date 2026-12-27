//! `satochip-tool`: a Satochip card from a host, for what the device does not do itself:
//! setting a card up, putting a seed on it, wiping it, changing and unblocking the PIN. It
//! is also a relay (`serve`): the device on a host reaches the card through a socket.
//!
//!     satochip-tool [--reader NAME | --sim HOST:PORT | --socket PATH] status [--json]
//!     satochip-tool setup --pin 1234 --puk 1234567890123456 --mnemonic "abandon ... about"
//!     satochip-tool info --pin 1234
//!     satochip-tool xpub --pin 1234 --path m/84h/0h/0h [--testnet]
//!     satochip-tool sign --pin 1234 --path m/84h/0h/0h/0/0 --hash <64 hex digits>
//!     satochip-tool import-seed --pin 1234 --mnemonic "..."
//!     satochip-tool change-pin --old 1234 --new 5678
//!     satochip-tool unblock --puk 1234567890123456 [--new-pin 1234]
//!     satochip-tool reset-seed --pin 1234
//!     satochip-tool factory-reset --yes
//!     satochip-tool serve --socket /run/satochip.sock
//!
//! `status --json` answers one line of JSON and nothing else: the reader and the ATR as
//! pcscd gave them (`null` for a card reached otherwise), then what `GET STATUS` said. It
//! is for a tool that reads the slot (`rust/board/tools/jcslot/`), and is written by hand:
//! nine fields of numbers and two strings are less than a dependency of the tool on serde.

use std::process::ExitCode;

use secp256k1::{ecdsa::Signature, Message, Secp256k1};
use specte_satochip::pcsc::PcscCard;
use specte_satochip::sim::SimCard;
use specte_satochip::unix;
use specte_satochip::{Error, Satochip, Status};
use specte_smartcard::CardTransport;
use specte_wallet::{key::HdKey, mnemonic, network::Network, path, slip132};

/// The entropy of the host, for the handshakes.
struct Random;

impl specte_model::RandomBytes for Random {
    fn fill(&mut self, bytes: &mut [u8]) -> bool {
        getrandom(bytes)
    }
}

fn getrandom(bytes: &mut [u8]) -> bool {
    use std::io::Read;
    std::fs::File::open("/dev/urandom")
        .and_then(|mut file| file.read_exact(bytes))
        .is_ok()
}

fn use_error(message: impl Into<String>) -> Error {
    Error::Use(message.into())
}

fn fail(error: impl std::fmt::Display) -> ExitCode {
    eprintln!("error: {error}");
    ExitCode::FAILURE
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|byte| format!("{byte:02x}")).collect()
}

fn from_hex(text: &str) -> Result<Vec<u8>, Error> {
    if !text.len().is_multiple_of(2) {
        return Err(use_error("an even number of hex digits is needed"));
    }
    (0..text.len() / 2)
        .map(|at| {
            u8::from_str_radix(&text[2 * at..2 * at + 2], 16)
                .map_err(|_| use_error("not hex digits"))
        })
        .collect()
}

/// The arguments after the command, by name.
struct Args {
    values: Vec<(String, String)>,
    flags: Vec<String>,
}

impl Args {
    fn parse(argv: &[String]) -> Result<(Option<String>, Option<&str>, Self), Error> {
        // the command stands anywhere among the options
        const FLAGS: [&str; 4] = ["yes", "testnet", "slip132", "json"];
        let mut reader = None;
        let mut command = None;
        let mut values = Vec::new();
        let mut flags = Vec::new();
        let mut at = 0;
        while let Some(word) = argv.get(at) {
            at += 1;
            if !word.starts_with("--") {
                if command.replace(word.as_str()).is_some() {
                    return Err(use_error(format!("two commands: {word}")));
                }
                continue;
            }
            let (name, value) = match word[2..].split_once('=') {
                Some((name, value)) => (name, Some(value.to_string())),
                None => (&word[2..], None),
            };
            let value = match value {
                Some(value) => value,
                None if FLAGS.contains(&name) => {
                    flags.push(name.to_string());
                    continue;
                }
                None => {
                    let Some(value) = argv.get(at) else {
                        return Err(use_error(format!("--{name} wants a value")));
                    };
                    at += 1;
                    value.clone()
                }
            };
            if name == "reader" {
                reader = Some(value);
            } else {
                values.push((name.to_string(), value));
            }
        }
        Ok((reader, command, Args { values, flags }))
    }

    fn get(&self, name: &str) -> Option<&str> {
        self.values
            .iter()
            .find(|(key, _)| key == name)
            .map(|(_, value)| value.as_str())
    }

    fn need(&self, name: &str) -> Result<&str, Error> {
        self.get(name)
            .ok_or_else(|| use_error(format!("--{name} is needed")))
    }

    fn has(&self, name: &str) -> bool {
        self.flags.iter().any(|flag| flag == name)
    }
}

/// A card of the tool: behind a reader of pcscd, or a simulator (`--sim HOST:PORT`).
type Card = Box<dyn CardTransport>;
type Client = Satochip<Card, Random>;

/// The card the tool took, as `open` found it: a line for the user, and for a card behind
/// pcscd its reader and the ATR pcscd gave at the connect.
struct Taken {
    said: String,
    reader: Option<String>,
    atr: Option<Vec<u8>>,
}

impl Taken {
    fn said(line: String) -> Self {
        Taken {
            said: line,
            reader: None,
            atr: None,
        }
    }
}

fn open(
    reader: Option<&str>,
    sim: Option<&str>,
    socket: Option<&str>,
) -> Result<(Client, Taken), Error> {
    if let Some(path) = socket {
        let card = unix::UnixCard::connect(path)
            .map_err(|_| specte_smartcard::TransportError::CardAbsent)?;
        return Ok((
            Satochip::new(Box::new(card), Random),
            Taken::said(format!("socket: {path}")),
        ));
    }
    if let Some(address) = sim {
        let card = SimCard::connect(address)?;
        let taken = Taken::said(format!("simulator: {}", card.address()));
        return Ok((Satochip::new(Box::new(card), Random), taken));
    }
    let card = PcscCard::open(reader)?;
    let atr = card.atr().ok();
    let name = card.reader();
    let taken = Taken {
        said: format!("reader: {name}"),
        reader: Some(name),
        atr,
    };
    Ok((Satochip::new(Box::new(card), Random), taken))
}

/// A string of JSON: the two characters JSON escapes, and a control character as `uXXXX`.
fn json_string(text: &str) -> String {
    let mut out = String::from("\"");
    for ch in text.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            control if (control as u32) < 0x20 => {
                out.push_str(&format!("\\u{:04x}", control as u32))
            }
            other => out.push(other),
        }
    }
    out.push('"');
    out
}

/// A JSON object from its fields in order: a name as written, a value as given (a string
/// already through [`json_string`], a number, `null`).
fn object(fields: &[(&str, String)]) -> String {
    let joined = fields
        .iter()
        .map(|(name, value)| format!("{}:{}", json_string(name), value))
        .collect::<Vec<_>>()
        .join(",");
    format!("{{{joined}}}")
}

/// The line of `status --json`: the reader and the ATR, then what `GET STATUS` said.
fn status_json(taken: &Taken, status: &Status) -> String {
    let reader = taken
        .reader
        .as_deref()
        .map(json_string)
        .unwrap_or_else(|| "null".to_string());
    let atr = taken
        .atr
        .as_deref()
        .map(|atr| json_string(&hex(atr)))
        .unwrap_or_else(|| "null".to_string());
    object(&[
        ("reader", reader),
        ("atr", atr),
        (
            "protocol",
            format!("[{},{}]", status.protocol.0, status.protocol.1),
        ),
        (
            "applet",
            format!("[{},{}]", status.applet.0, status.applet.1),
        ),
        ("pin_tries", status.pin_tries.to_string()),
        ("puk_tries", status.puk_tries.to_string()),
        ("needs_2fa", status.needs_2fa.to_string()),
        ("seeded", status.seeded.to_string()),
        ("setup_done", status.setup_done.to_string()),
    ])
}

/// The key of the card at a path as an extended key in base58: the card is asked for the
/// parent too, for the fingerprint of it that the key carries.
fn extended(
    client: &mut Client,
    path_text: &str,
    slip132: bool,
    testnet: bool,
) -> Result<(String, [u8; 4]), Error> {
    let secp = Secp256k1::new();
    let derivation =
        path::parse(path_text).map_err(|_| Error::Protocol("a path that does not parse"))?;
    let master = client.extended_key(&[], false)?;
    let fingerprint = public_key(&master, 0, [0; 4], 0)
        .my_fingerprint_with(&secp)
        .map_err(|_| Error::Protocol("a key that is not on the curve"))?;
    let (depth, parent) = match derivation.last() {
        None => (0u8, [0u8; 4]),
        Some(_) => {
            let parent = if derivation.len() == 1 {
                master.clone()
            } else {
                client.extended_key(&derivation[..derivation.len() - 1], false)?
            };
            (
                derivation.len() as u8,
                public_key(&parent, 0, [0; 4], 0)
                    .my_fingerprint_with(&secp)
                    .map_err(|_| Error::Protocol("a key that is not on the curve"))?,
            )
        }
    };
    let key = if derivation.is_empty() {
        master
    } else {
        client.extended_key(&derivation, false)?
    };
    let child = derivation.last().copied().unwrap_or(0);
    let xpub = public_key(&key, depth, parent, child);
    let network = if testnet {
        Network::Test
    } else {
        Network::Main
    };
    let version = if slip132 {
        slip132::detect_version(&derivation, "xpub", Some(network))
            .map_err(|_| Error::Protocol("a path with no slip132 version"))?
    } else {
        slip132::version(network, "xpub").expect("xpub version")
    };
    let text = xpub
        .with_version(version)
        .to_base58(None)
        .map_err(|_| Error::Protocol("a key that does not serialize"))?;
    Ok((text, fingerprint))
}

/// The 78 bytes of an extended public key, around a key of the card.
fn public_key(key: &specte_satochip::ExtendedKey, depth: u8, parent: [u8; 4], child: u32) -> HdKey {
    let mut raw = [0u8; 78];
    raw[..4].copy_from_slice(&[0x04, 0x88, 0xB2, 0x1E]);
    raw[4] = depth;
    raw[5..9].copy_from_slice(&parent);
    raw[9..13].copy_from_slice(&child.to_be_bytes());
    raw[13..45].copy_from_slice(&key.chaincode);
    raw[45..78].copy_from_slice(&key.public.serialize());
    HdKey::from_raw(raw).expect("a key of the curve")
}

fn seed_of(args: &Args) -> Result<Option<[u8; 64]>, Error> {
    if let Some(words) = args.get("mnemonic") {
        return mnemonic::to_seed(words, "")
            .map(Some)
            .map_err(|_| use_error("words that are not a mnemonic"));
    }
    match args.get("seed-hex") {
        Some(text) => {
            let seed = from_hex(text)?;
            let bytes: [u8; 64] = seed
                .clone()
                .try_into()
                .map_err(|_| use_error("a seed of 64 bytes is needed"))?;
            Ok(Some(bytes))
        }
        None => Ok(None),
    }
}

fn info(client: &mut Client, args: &Args) -> Result<(), Error> {
    let status = client.detect()?;
    println!("status: {status}");
    if status.needs_2fa {
        return Err(Error::TwoFactor);
    }
    if !status.setup_done {
        return Ok(());
    }
    if let Some(pin) = args.get("pin") {
        client.verify_pin(pin.as_bytes())?;
        println!("PIN: verified, {} tries left", client.status().pin_tries);
    }
    let authentikey = client.get_authentikey()?;
    println!("authentikey: {}", hex(&authentikey.serialize()));
    if client.status().seeded && client.pin_verified() {
        let (xpub, fingerprint) = extended(client, "m", false, false)?;
        println!("master fingerprint: {}", hex(&fingerprint));
        println!("master xpub: {xpub}");
    }
    Ok(())
}

fn run() -> Result<(), Error> {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    let (reader, command, args) = Args::parse(&argv)?;
    let Some(command) = command else {
        return Err(use_error("no command: status, info, setup, import-seed, unlock, xpub, sign, change-pin, unblock, reset-seed, factory-reset, selftest, serve"));
    };
    if command == "readers" {
        for name in PcscCard::readers()? {
            println!("{name}");
        }
        return Ok(());
    }
    if command == "serve" {
        let socket = args.need("socket")?;
        let listener = unix::listen(socket)
            .map_err(|error| use_error(format!("the socket cannot be listened on: {error}")))?;
        println!("serving {socket}");
        let card: Card = match args.get("sim") {
            Some(address) => Box::new(SimCard::connect(address)?),
            None => Box::new(PcscCard::open(reader.as_deref())?),
        };
        unix::serve(card, listener)
            .map_err(|error| use_error(format!("the relay failed: {error}")))?;
        return Ok(());
    }
    let (mut client, taken) = open(reader.as_deref(), args.get("sim"), args.get("socket"))?;
    // `status --json` is one line and nothing before it
    let json = command == "status" && args.has("json");
    if !json {
        println!("{}", taken.said);
    }
    let pin = |args: &Args| args.need("pin").map(|pin| pin.as_bytes().to_vec());
    let puk = |args: &Args| args.need("puk").map(|puk| puk.as_bytes().to_vec());
    match command {
        "status" => {
            let status = client.detect()?;
            if json {
                println!("{}", status_json(&taken, &status));
            } else {
                println!("status: {status}");
            }
        }
        "info" => info(&mut client, &args)?,
        "setup" => {
            let pin = pin(&args)?;
            let puk = puk(&args)?;
            let status = client.detect()?;
            if status.setup_done {
                return Err(Error::AlreadySetUp);
            }
            client.setup(&pin, &puk)?;
            println!("set up: PIN and PUK of the card are set");
            if let Some(seed) = seed_of(&args)? {
                client.verify_pin(&pin)?;
                let authentikey = client.import_seed(&seed)?;
                println!(
                    "seed imported, authentikey {}",
                    hex(&authentikey.serialize())
                );
                let (xpub, fingerprint) = extended(&mut client, "m", false, false)?;
                println!("master fingerprint: {}", hex(&fingerprint));
                println!("master xpub: {xpub}");
            }
        }
        "import-seed" => {
            let pin = pin(&args)?;
            let seed =
                seed_of(&args)?.ok_or_else(|| use_error("--mnemonic or --seed-hex is needed"))?;
            client.detect()?;
            client.verify_pin(&pin)?;
            let authentikey = client.import_seed(&seed)?;
            println!(
                "seed imported, authentikey {}",
                hex(&authentikey.serialize())
            );
            let (xpub, fingerprint) = extended(&mut client, "m", false, false)?;
            println!("master fingerprint: {}", hex(&fingerprint));
            println!("master xpub: {xpub}");
        }
        "unlock" => {
            let pin = pin(&args)?;
            client.detect()?;
            client.verify_pin(&pin)?;
            println!("PIN verified, {} tries left", client.status().pin_tries);
        }
        "xpub" => {
            let path_text = args.need("path")?;
            let testnet = args.has("testnet");
            client.detect()?;
            if let Some(pin) = args.get("pin") {
                client.verify_pin(pin.as_bytes())?;
            }
            let (xpub, fingerprint) =
                extended(&mut client, path_text, args.has("slip132"), testnet)?;
            println!("fingerprint: {}", hex(&fingerprint));
            println!("{path_text}: {xpub}");
        }
        "sign" => {
            let pin = pin(&args)?;
            let path_text = args.need("path")?;
            let digest = from_hex(args.need("hash")?)?;
            let digest: [u8; 32] = digest
                .try_into()
                .map_err(|_| use_error("a digest of 32 bytes is needed"))?;
            let derivation =
                path::parse(path_text).map_err(|_| use_error("a path that does not parse"))?;
            client.detect()?;
            client.verify_pin(&pin)?;
            let started = std::time::Instant::now();
            let der = client.sign_hash(&derivation, &digest)?;
            println!("signature: {}", hex(&der));
            println!(
                "verified against the key of the card, {} ms",
                started.elapsed().as_millis()
            );
        }
        "change-pin" => {
            let old = args.need("old")?;
            let new = args.need("new")?;
            client.detect()?;
            client.change_pin(old.as_bytes(), new.as_bytes())?;
            println!("PIN changed");
        }
        "unblock" => {
            let puk = puk(&args)?;
            client.detect()?;
            client.unblock_pin(&puk, args.get("new-pin").map(str::as_bytes))?;
            println!("PIN unblocked: {} tries", client.status().pin_tries);
        }
        "reset-seed" => {
            let pin = pin(&args)?;
            client.detect()?;
            client.reset_seed(&pin)?;
            println!("the seed is wiped from the card");
        }
        "factory-reset" => {
            if !args.has("yes") {
                return Err(use_error(
                    "--yes is needed: the seed, the PIN and the PUK of the card go",
                ));
            }
            client.detect()?;
            client.factory_reset()?;
            let status = client.detect()?;
            println!("the card is as it was installed: {status}");
        }
        "selftest" => {
            // rounds of a derivation and a signature, each verified here against the key
            let pin = pin(&args)?;
            let rounds: usize = args
                .get("rounds")
                .and_then(|rounds| rounds.parse().ok())
                .unwrap_or(5);
            client.detect()?;
            client.verify_pin(&pin)?;
            let secp = Secp256k1::new();
            let mut digest = [0u8; 32];
            let started = std::time::Instant::now();
            for round in 0..rounds {
                getrandom(&mut digest);
                let derivation = path::parse(&format!("m/84h/0h/0h/0/{round}"))
                    .map_err(|_| use_error("a path that does not parse"))?;
                let der = client.sign_hash(&derivation, &digest)?;
                let signature = Signature::from_der(&der)
                    .map_err(|_| use_error("a signature that does not parse"))?;
                secp.verify_ecdsa(
                    &Message::from_digest(digest),
                    &signature,
                    &client.extended_key(&derivation, false)?.public,
                )
                .map_err(|_| use_error("a signature that does not verify"))?;
                println!("round {round}: {}", hex(&der[..8]));
            }
            println!(
                "{rounds}/{rounds} signatures verified, {} ms",
                started.elapsed().as_millis()
            );
        }
        _ => return Err(use_error("unknown command")),
    }
    Ok(())
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => fail(error),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const CARD_OF_THE_BENCH: [u8; 12] = [
        0x00, 0x0E, 0x00, 0x02, 0x05, 0x03, 0x05, 0x03, 0x00, 0x01, 0x01, 0x01,
    ];
    // a fresh install of v0.16-0.2 (the card of the F469): what `GET STATUS` answered
    const FRESH_0_16: [u8; 12] = [
        0x00, 0x10, 0x00, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01,
    ];
    // the Gemalto of the bench with the applet v0.14-0.2: what pcscd said of it
    const ATR: [u8; 15] = [
        0x3B, 0xD5, 0x18, 0xFF, 0x81, 0x91, 0xFE, 0x1F, 0xC3, 0x80, 0x73, 0xC8, 0x21, 0x10, 0x0A,
    ];

    #[test]
    fn a_json_string_escapes_what_json_escapes_and_nothing_more() {
        assert_eq!(json_string("SatochipSim 00 00"), "\"SatochipSim 00 00\"");
        assert_eq!(
            json_string("Gemalto PC Twin Reader (BCF852F0) 00 00"),
            "\"Gemalto PC Twin Reader (BCF852F0) 00 00\""
        );
        assert_eq!(
            json_string("a\"b\\c\n\r\t\u{1}é"),
            "\"a\\\"b\\\\c\\n\\r\\t\\u0001é\""
        );
        assert_eq!(json_string(""), "\"\"");
    }

    #[test]
    fn the_status_of_the_card_of_the_bench_is_one_line_of_json() {
        let status = Status::parse(&CARD_OF_THE_BENCH).unwrap();
        let taken = Taken {
            said: String::new(),
            reader: Some("Gemalto PC Twin Reader (BCF852F0) 00 00".to_string()),
            atr: Some(ATR.to_vec()),
        };
        let line = status_json(&taken, &status);
        assert_eq!(line.lines().count(), 1);
        let value: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(value["reader"], "Gemalto PC Twin Reader (BCF852F0) 00 00");
        assert_eq!(value["atr"], "3bd518ff8191fe1fc38073c821100a");
        assert_eq!(value["protocol"], serde_json::json!([0, 14]));
        assert_eq!(value["applet"], serde_json::json!([0, 2]));
        assert_eq!(value["pin_tries"], 5);
        assert_eq!(value["puk_tries"], 3);
        assert_eq!(value["needs_2fa"], false);
        assert_eq!(value["seeded"], true);
        assert_eq!(value["setup_done"], true);
        assert_eq!(
            line,
            "{\"reader\":\"Gemalto PC Twin Reader (BCF852F0) 00 00\",\"atr\":\"3bd518ff8191fe1fc38073c821100a\",\
             \"protocol\":[0,14],\"applet\":[0,2],\"pin_tries\":5,\"puk_tries\":3,\"needs_2fa\":false,\
             \"seeded\":true,\"setup_done\":true}"
        );
    }

    #[test]
    fn a_card_taken_otherwise_has_no_reader_and_no_atr() {
        let status = Status::parse(&FRESH_0_16).unwrap();
        let line = status_json(
            &Taken::said("socket: /tmp/satochip.sock".to_string()),
            &status,
        );
        let value: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert!(value["reader"].is_null());
        assert!(value["atr"].is_null());
        assert_eq!(value["protocol"], serde_json::json!([0, 16]));
        assert_eq!(value["applet"], serde_json::json!([0, 2]));
        assert_eq!(
            (value["pin_tries"].as_u64(), value["puk_tries"].as_u64()),
            (Some(0), Some(0))
        );
        assert_eq!(value["seeded"], false);
        assert_eq!(value["setup_done"], false);
    }

    /// The command line read, with the command owned: the words of the test live one statement.
    fn parsed(list: &[&str]) -> (Option<String>, Option<String>, Args) {
        let argv = list.iter().map(|word| word.to_string()).collect::<Vec<_>>();
        let (reader, command, args) = Args::parse(&argv).unwrap();
        (reader, command.map(str::to_string), args)
    }

    #[test]
    fn json_is_a_flag_wherever_it_stands() {
        let (_, command, args) = parsed(&["status", "--json"]);
        assert_eq!(command.as_deref(), Some("status"));
        assert!(args.has("json") && !args.has("yes"));
        let (reader, command, args) = parsed(&["--json", "--reader", "SatochipSim", "status"]);
        assert_eq!(reader.as_deref(), Some("SatochipSim"));
        assert_eq!(command.as_deref(), Some("status"));
        assert!(args.has("json"));
        // the value of another option is not taken for the flag, as before
        let (_, _, args) = parsed(&["xpub", "--path", "--json"]);
        assert_eq!(args.get("path"), Some("--json"));
        assert!(!args.has("json"));
    }
}
