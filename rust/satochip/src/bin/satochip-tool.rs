//! `satochip-tool`: a Satochip card from a host, for what the device does not do itself:
//! setting a card up, putting a seed on it, wiping it, changing and unblocking the PIN. It
//! is also a relay (`serve`): the device on a host reaches the card through a socket.
//!
//!     satochip-tool [--reader NAME | --sim HOST:PORT] status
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

use std::process::ExitCode;

use secp256k1::{ecdsa::Signature, Message, Secp256k1};
use specte_satochip::pcsc::PcscCard;
use specte_satochip::sim::SimCard;
use specte_satochip::unix;
use specte_satochip::{Error, Satochip};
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
        const FLAGS: [&str; 3] = ["yes", "testnet", "slip132"];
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

fn open(reader: Option<&str>, sim: Option<&str>, socket: Option<&str>) -> Result<Client, Error> {
    if let Some(path) = socket {
        let card = unix::UnixCard::connect(path)
            .map_err(|_| specte_smartcard::TransportError::CardAbsent)?;
        println!("socket: {path}");
        return Ok(Satochip::new(Box::new(card), Random));
    }
    if let Some(address) = sim {
        let card = SimCard::connect(address)?;
        println!("simulator: {}", card.address());
        return Ok(Satochip::new(Box::new(card), Random));
    }
    let card = PcscCard::open(reader)?;
    println!("reader: {}", card.reader());
    Ok(Satochip::new(Box::new(card), Random))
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
    let mut client = open(reader.as_deref(), args.get("sim"), args.get("socket"))?;
    let pin = |args: &Args| args.need("pin").map(|pin| pin.as_bytes().to_vec());
    let puk = |args: &Args| args.need("puk").map(|puk| puk.as_bytes().to_vec());
    match command {
        "status" => {
            let status = client.detect()?;
            println!("status: {status}");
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
