//! The operations of the probe: each is one real call into the wallet stack, or a sequence a
//! device runs, kept alive with `black_box` until its line is printed. The names ending in
//! `-legacy` call the crate's context-free API, which builds a secp256k1 context per call;
//! the names ending in `-shared` call the API with the suffix `_with` on the one context
//! the device holds (made before anything is measured, so its cost is in no line).
//!
//! Every vector the operations compare against is from a public test vector file (BIP-39
//! vector 1, BIP-32 vector 1, BIP-84 vector 1), so a `pass` is the vector reproduced on the
//! Cortex-M4, not only on the host.
#![allow(clippy::missing_safety_doc)]

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use core::hint::black_box;

use bitcoin::absolute::LockTime;
use bitcoin::bip32::{ChildNumber, DerivationPath, Fingerprint};
use bitcoin::hex::{DisplayHex, FromHex};
use bitcoin::psbt::Psbt;
use bitcoin::secp256k1::ecdsa::Signature as DerSignature;
use bitcoin::secp256k1::{Message, Secp256k1};
use bitcoin::hashes::{Hash, sha256d};
use bitcoin::secp256k1::{All, AllPreallocated, Keypair, SignOnlyPreallocated, VerifyOnlyPreallocated, XOnlyPublicKey};
use bitcoin::transaction::Version;
use bitcoin::{Amount, OutPoint, PublicKey, ScriptBuf, Sequence, TxIn, TxOut, Txid, Transaction, Witness};

use specte_wallet::path::HARDENED;
use specte_wallet::descriptor::Descriptor;
use specte_wallet::psbt::{self, Signer};
use specte_wallet::signing::{Destination, Policy, Request};
use specte_wallet::{HdKey, Network, mnemonic, network, slip132};

/// A line's result: a short text, or the reason the operation failed.
pub type Note = Result<String, String>;

const MNEMONIC: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
/// BIP-39 vector 1: seed of `MNEMONIC` with the passphrase `TREZOR`.
const SEED_39: &str = "c55257c360c07c72029aebc1b53c05ed0362ada38ead3e3e9efa3708e53495531f09a6987599d18264c1e1c92f2cf141630c7a3c4ab7c81b2f001698e7463b04";
/// BIP-32 vector 1: seed, master `xprv`, and the key of `m/0h/1/2h/2/1000000000`.
const SEED_32: [u8; 16] = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15];
const MASTER_32: &str = "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi";
const MASTER_32_PUB: &str = "xpub661MyMwAqRbcFtXgS5sYJABqqG9YLmC4Q1Rdap9gSE8NqtwybGhePY2gZ29ESFjqJoCu1Rupje8YtGqsefD265TMg7usUDFdp6W1EGMcet8";
const CHAIN_32: [u32; 5] = [HARDENED, 1, HARDENED + 2, 2, 1_000_000_000];
const CHAIN_32_XPRV: &str = "xprvA41z7zogVVwxVSgdKUHDy1SKmdb533PjDz7J6N6mV6uS3ze1ai8FHa8kmHScGpWmj4WggLyQjgPie1rFSruoUihUZREPSL39UNdE3BBDu76";
/// BIP-84 vector 1: seed, root `zprv`, account `m/84h/0h/0h` `zprv` and `zpub`, first address.
const SEED_84: &str = "5eb00bbddcf069084889a8ab9155568165f5c453ccb85e70811aaed6f6da5fc19a5ac40b389cd370d086206dec8aa6c43daea6690f20ad3d8d48b2d2ce9e38e4";
const ROOT_84_ZPRV: &str = "zprvAWgYBBk7JR8Gjrh4UJQ2uJdG1r3WNRRfURiABBE3RvMXYSrRJL62XuezvGdPvG6GFBZduosCc1YP5wixPox7zhZLfiUm8aunE96BBa4Kei5";
/// The account `m/84h/0h/0h` and the first change address (`m/84h/0h/0h/1/0`) of the vector.
const ACCOUNT_84: [u32; 3] = [84 + HARDENED, HARDENED, HARDENED];
const FIRST_CHANGE: &str = "bc1q8c6fshw2dlwun7ekn9qwf37cu2rn755upcp6el";
const ACCOUNT_84_ZPRV: &str = "zprvAdG4iTXWBoARxkkzNpNh8r6Qag3irQB8PzEMkAFeTRXxHpbF9z4QgEvBRmfvqWvGp42t42nvgGpNgYSJA9iefm1yYNZKEm7z6qUWCroSQnE";
const ACCOUNT_84_ZPUB: &str = "zpub6rFR7y4Q2AijBEqTUquhVz398htDFrtymD9xYYfG1m4wAcvPhXNfE3EfH1r1ADqtfSdVCToUG868RvUUkgDKf31mGDtKsAYz2oz2AGutZYs";
const FIRST_ADDRESS: &str = "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu";
/// Sizes of secp256k1 contexts are counted in units of 16 bytes (`AlignedType` of
/// secp256k1-sys, private behind the context API).
const CONTEXT_UNIT: usize = 16;

fn digest() -> Message {
    Message::from_digest([0x42; 32])
}

fn said(error: impl ToString) -> String {
    error.to_string()
}

fn same(what: &str, got: impl AsRef<str>, want: &str) -> Note {
    if got.as_ref() == want {
        Ok(String::from("pass"))
    } else {
        Err(format!("{what}: got {}", got.as_ref()))
    }
}

/// The inputs of the operations, built before anything is measured.
struct Setup {
    root84: HdKey,
    /// The one secp256k1 context the device holds.
    secp: Secp256k1<All>,
    descriptor: Descriptor,
    descriptor_text: String,
    /// A PSBT spending two P2WPKH outputs of the wallet (10,000 sat each) into two change
    /// outputs (9,500 sat each), as the device receives it.
    psbt_bytes: Vec<u8>,
    /// The PSBT signed, and the signature of each input.
    signed: Psbt,
    signatures: Vec<(PublicKey, Vec<u8>)>,
    /// The transaction id of the signed PSBT once finalized and extracted.
    signed_txid: Txid,
    /// An ECDSA and a Schnorr signature of `DIGEST` by the root key.
    ecdsa: (PublicKey, DerSignature),
    schnorr: (XOnlyPublicKey, bitcoin::secp256k1::schnorr::Signature),
}

fn seed(text: &str) -> Result<[u8; 64], String> {
    let bytes = Vec::<u8>::from_hex(text).map_err(said)?;
    let mut seed = [0u8; 64];
    seed.copy_from_slice(&bytes);
    Ok(seed)
}

fn path(index: u32) -> [u32; 5] {
    [ACCOUNT_84[0], ACCOUNT_84[1], ACCOUNT_84[2], 0, index]
}

fn setup() -> Result<Setup, String> {
    let seed84 = seed(SEED_84)?;
    let mut root84 = HdKey::from_seed(&seed84).map_err(said)?;
    root84 = root84.with_version(slip132::version(Network::Main, "zprv").ok_or("no zprv version")?);
    let fingerprint = root84.my_fingerprint().map_err(said)?;
    let zpub = root84
        .derive(&ACCOUNT_84)
        .map_err(said)?
        .to_public()
        .map_err(said)?
        .to_base58(None).map_err(said)?;
    let descriptor_text = format!("wpkh([{}/84h/0h/0h]{zpub}/{{0,1}}/*)", fingerprint.to_lower_hex_string());
    let descriptor = Descriptor::parse(&descriptor_text).map_err(said)?;

    let mut unsigned = Transaction {
        version: Version::TWO,
        lock_time: LockTime::ZERO,
        input: Vec::new(),
        output: Vec::new(),
    };
    for index in 0..2u32 {
        unsigned.input.push(TxIn {
            previous_output: OutPoint {
                txid: Txid::from_raw_hash(sha256d::Hash::from_byte_array([0x21; 32])),
                vout: index,
            },
            script_sig: ScriptBuf::new(),
            sequence: Sequence::default(),
            witness: Witness::default(),
        });
    }
    for (branch, index) in [(1, 0), (1, 1)] {
        let address = descriptor
            .address(index, branch)
            .map_err(said)?
            .address(Network::Main)
            .map_err(said)?;
        unsigned.output.push(TxOut {
            value: Amount::from_sat(9_500),
            script_pubkey: address.script_pubkey(),
        });
    }
    let mut psbt = Psbt::from_unsigned_tx(unsigned).map_err(said)?;
    let mut keys = Vec::new();
    for index in 0..2u32 {
        let pubkey = root84.derive(&path(index)).map_err(said)?.public_key().map_err(said)?;
        psbt.inputs[index as usize].witness_utxo = Some(TxOut {
            value: Amount::from_sat(10_000),
            script_pubkey: network::p2wpkh(&pubkey),
        });
        psbt.inputs[index as usize].bip32_derivation.insert(
            pubkey.inner,
            (
                Fingerprint::from(fingerprint),
                DerivationPath::from_iter(path(index).map(ChildNumber::from)),
            ),
        );
        keys.push(pubkey);
    }
    for (position, (branch, index)) in [(1u32, 0u32), (1, 1)].into_iter().enumerate() {
        let key = root84
            .derive(&[ACCOUNT_84[0], ACCOUNT_84[1], ACCOUNT_84[2], branch, index])
            .map_err(said)?;
        psbt.outputs[position].bip32_derivation.insert(
            key.public_key().map_err(said)?.inner,
            (
                Fingerprint::from(fingerprint),
                DerivationPath::from_iter(
                    [ACCOUNT_84[0], ACCOUNT_84[1], ACCOUNT_84[2], branch, index].map(ChildNumber::from),
                ),
            ),
        );
    }
    let psbt_bytes = psbt.serialize();
    let signer = Signer::new(&root84).map_err(said)?;
    let mut signed = psbt;
    let signatures = signer
        .sign(&mut signed, None)
        .map_err(said)?
        .into_iter()
        .map(|one| (one.pubkey, one.signature))
        .collect();
    let signed_txid = psbt::extract(&psbt::finalize(&signed).map_err(said)?)
        .map_err(said)?
        .compute_txid();
    let secret = root84.secret_key().map_err(said)?;
    let ecdsa = {
        let secp = Secp256k1::signing_only();
        (
            PublicKey::new(secret.public_key(&secp)),
            secp.sign_ecdsa(&digest(), &secret),
        )
    };
    let schnorr = {
        let secp = Secp256k1::signing_only();
        let pair = Keypair::from_secret_key(&secp, &secret);
        (
            XOnlyPublicKey::from_keypair(&pair).0,
            secp.sign_schnorr_with_aux_rand(&digest(), &pair, &[7u8; 32]),
        )
    };
    Ok(Setup {
        root84,
        secp: Secp256k1::new(),
        descriptor,
        descriptor_text,
        psbt_bytes,
        signed,
        signatures,
        signed_txid,
        ecdsa,
        schnorr,
    })
}

// ---- the floor and the secp256k1 context ---------------------------------------------------

fn floor(_: &Setup) -> Note {
    black_box(0u32);
    Ok(String::from("nothing"))
}

fn ctx_size(_: &Setup) -> Note {
    let unit = CONTEXT_UNIT;
    Ok(format!(
        "all {} bytes, sign-only {}, verify-only {}",
        Secp256k1::<AllPreallocated<'static>>::preallocate_size() * unit,
        Secp256k1::<SignOnlyPreallocated<'static>>::preallocate_signing_size() * unit,
        Secp256k1::<VerifyOnlyPreallocated<'static>>::preallocate_verification_size() * unit,
    ))
}

fn ctx_new(_: &Setup) -> Note {
    let secp = Secp256k1::<All>::new();
    black_box(&secp);
    Ok(format!("{} bytes", Secp256k1::<AllPreallocated<'static>>::preallocate_size() * CONTEXT_UNIT))
}

fn ctx_sign_only(_: &Setup) -> Note {
    let secp = Secp256k1::signing_only();
    black_box(&secp);
    Ok(format!(
        "{} bytes",
        Secp256k1::<SignOnlyPreallocated<'static>>::preallocate_signing_size() * CONTEXT_UNIT
    ))
}

fn ctx_verify_only(_: &Setup) -> Note {
    let secp = Secp256k1::verification_only();
    black_box(&secp);
    Ok(format!(
        "{} bytes",
        Secp256k1::<VerifyOnlyPreallocated<'static>>::preallocate_verification_size() * CONTEXT_UNIT
    ))
}

// ---- keys and addresses ---------------------------------------------------------------------

fn bip39_seed(_: &Setup) -> Note {
    let seed = mnemonic::to_seed(MNEMONIC, "TREZOR").map_err(said)?;
    let got = seed.to_lower_hex_string();
    black_box(&seed);
    same("BIP-39 seed", got, SEED_39)
}

fn bip39_check(_: &Setup) -> Note {
    Ok(format!("valid: {}", mnemonic::is_valid(black_box(MNEMONIC))))
}

fn bip32_master(_: &Setup) -> Note {
    let master = HdKey::from_seed(&SEED_32).map_err(said)?;
    let got = master.to_base58(None).map_err(said)?;
    black_box(&master);
    same("BIP-32 master", got, MASTER_32)
}

fn bip32_chain_legacy(_: &Setup) -> Note {
    let master = HdKey::from_seed(&SEED_32).map_err(said)?;
    let key = master.derive(&CHAIN_32).map_err(said)?;
    let got = key.to_base58(None).map_err(said)?;
    black_box(&key);
    same("BIP-32 chain", got, CHAIN_32_XPRV)
}

fn bip32_xpub_legacy(_: &Setup) -> Note {
    let master = HdKey::from_seed(&SEED_32).map_err(said)?;
    let xpub = master.to_public().map_err(said)?;
    let got = xpub.to_base58(None).map_err(said)?;
    black_box(&xpub);
    same("BIP-32 xpub", got, MASTER_32_PUB)
}

fn bip84_account_legacy(s: &Setup) -> Note {
    let account = s.root84.derive(&ACCOUNT_84).map_err(said)?;
    let got = account.to_base58(None).map_err(said)?;
    black_box(&account);
    same("BIP-84 account", got, ACCOUNT_84_ZPRV)
}

fn fingerprint_legacy(s: &Setup) -> Note {
    let got = s.root84.my_fingerprint().map_err(said)?.to_lower_hex_string();
    black_box(&got);
    Ok(got)
}

fn descriptor_parse_legacy(s: &Setup) -> Note {
    let descriptor = Descriptor::parse(black_box(&s.descriptor_text)).map_err(said)?;
    let note = descriptor.to_string();
    black_box(&descriptor);
    Ok(note)
}

fn address_legacy(s: &Setup) -> Note {
    let mut first = String::new();
    for index in 0..20u32 {
        let address = s
            .descriptor
            .address(index, 0)
            .map_err(said)?
            .address(Network::Main)
            .map_err(said)?;
        if index == 0 {
            first = address.to_string();
        }
        black_box(&address);
    }
    let change = s
        .descriptor
        .address(0, 1)
        .map_err(said)?
        .address(Network::Main)
        .map_err(said)?;
    same("first of 20 addresses", first, FIRST_ADDRESS).and_then(|_| {
        if change.to_string() == FIRST_CHANGE {
            Ok(String::from("pass"))
        } else {
            Err(format!("first change address: got {change}"))
        }
    })
}

// ---- one transaction, as the device signs it ---------------------------------------------------

fn psbt_decode(s: &Setup) -> Note {
    let psbt = Psbt::deserialize(black_box(&s.psbt_bytes)).map_err(said)?;
    let note = format!("{} inputs, {} outputs", psbt.inputs.len(), psbt.outputs.len());
    black_box(&psbt);
    Ok(note)
}

fn signer_new_legacy(s: &Setup) -> Note {
    let signer = Signer::new(&s.root84).map_err(said)?;
    black_box(&signer);
    Ok(String::from("pass"))
}

fn psbt_sign_legacy(s: &Setup) -> Note {
    let signer = Signer::new(&s.root84).map_err(said)?;
    let mut psbt = Psbt::deserialize(&s.psbt_bytes).map_err(said)?;
    let signed = signer.sign(&mut psbt, None).map_err(said)?;
    black_box(&psbt);
    Ok(format!("{} signatures", signed.len()))
}

fn signature_verify_legacy(s: &Setup) -> Note {
    let mut verified = 0;
    for (index, (pubkey, signature)) in s.signatures.iter().enumerate() {
        if psbt::verify_signature(black_box(&s.signed), index, pubkey, signature).map_err(said)? {
            verified += 1;
        }
    }
    if verified == s.signatures.len() {
        Ok(format!("{verified} signatures verified"))
    } else {
        Err(format!("{verified} of {} signatures verified", s.signatures.len()))
    }
}

fn psbt_finalize_legacy(s: &Setup) -> Note {
    let finalized = psbt::finalize(black_box(&s.signed)).map_err(said)?;
    let note = format!("{} inputs finalized", finalized.inputs.len());
    black_box(&finalized);
    Ok(note)
}

fn psbt_extract_legacy(s: &Setup) -> Note {
    let finalized = psbt::finalize(black_box(&s.signed)).map_err(said)?;
    let transaction = psbt::extract(&finalized).map_err(said)?;
    let bytes = psbt::transaction_bytes(&transaction);
    let note = format!("{} bytes, txid {}", bytes.len(), transaction.compute_txid());
    black_box(&bytes);
    Ok(note)
}

fn psbt_encode_legacy(s: &Setup) -> Note {
    let psbt = Psbt::deserialize(&s.psbt_bytes).map_err(said)?;
    let bytes = psbt.serialize();
    let note = format!("{} bytes", bytes.len());
    black_box(&bytes);
    Ok(note)
}

// ---- the primitives on their own --------------------------------------------------------------

fn ecdsa_sign_legacy(s: &Setup) -> Note {
    let secp = Secp256k1::signing_only();
    let secret = s.root84.secret_key().map_err(said)?;
    let signature = secp.sign_ecdsa(&digest(), &secret);
    black_box(&signature);
    Ok(String::from("pass"))
}

fn ecdsa_verify_legacy(s: &Setup) -> Note {
    let secp = Secp256k1::verification_only();
    let (pubkey, signature) = &s.ecdsa;
    secp.verify_ecdsa(&digest(), signature, &pubkey.inner)
        .map_err(said)
        .map(|_| String::from("pass"))
}

fn schnorr_sign_legacy(s: &Setup) -> Note {
    let secp = Secp256k1::signing_only();
    let secret = s.root84.secret_key().map_err(said)?;
    let pair = Keypair::from_secret_key(&secp, &secret);
    let signature = secp.sign_schnorr_with_aux_rand(&digest(), &pair, &[7u8; 32]);
    black_box(&signature);
    Ok(String::from("pass"))
}

fn schnorr_verify_legacy(s: &Setup) -> Note {
    let secp = Secp256k1::verification_only();
    let (pubkey, signature) = &s.schnorr;
    secp.verify_schnorr(signature, &digest(), pubkey)
        .map_err(said)
        .map(|_| String::from("pass"))
}

// ---- the same calls on the one context of the device -------------------------------------------

fn bip84_root(s: &Setup) -> Note {
    let got = s.root84.to_base58(None).map_err(said)?;
    same("BIP-84 root", got, ROOT_84_ZPRV)
}

fn bip84_zpub(s: &Setup) -> Note {
    let version = slip132::version(Network::Main, "zpub").ok_or("no zpub version")?;
    let got = s
        .root84
        .derive_with(&ACCOUNT_84, &s.secp)
        .map_err(said)?
        .to_public_with(&s.secp)
        .map_err(said)?
        .with_version(version)
        .to_base58(None)
        .map_err(said)?;
    same("BIP-84 account zpub", got, ACCOUNT_84_ZPUB)
}

fn bip32_chain_shared(s: &Setup) -> Note {
    let master = HdKey::from_seed(&SEED_32).map_err(said)?;
    let key = master.derive_with(&CHAIN_32, &s.secp).map_err(said)?;
    let got = key.to_base58(None).map_err(said)?;
    black_box(&key);
    same("BIP-32 chain", got, CHAIN_32_XPRV)
}

fn bip32_xpub_shared(s: &Setup) -> Note {
    let master = HdKey::from_seed(&SEED_32).map_err(said)?;
    let xpub = master.to_public_with(&s.secp).map_err(said)?;
    let got = xpub.to_base58(None).map_err(said)?;
    black_box(&xpub);
    same("BIP-32 xpub", got, MASTER_32_PUB)
}

fn bip84_account_shared(s: &Setup) -> Note {
    let account = s.root84.derive_with(&ACCOUNT_84, &s.secp).map_err(said)?;
    let got = account.to_base58(None).map_err(said)?;
    black_box(&account);
    same("BIP-84 account", got, ACCOUNT_84_ZPRV)
}

fn fingerprint_shared(s: &Setup) -> Note {
    let got = s
        .root84
        .my_fingerprint_with(&s.secp)
        .map_err(said)?
        .to_lower_hex_string();
    black_box(&got);
    Ok(got)
}

fn descriptor_parse_shared(s: &Setup) -> Note {
    let descriptor = Descriptor::parse_with(&s.secp, black_box(&s.descriptor_text)).map_err(said)?;
    let note = descriptor.to_string();
    black_box(&descriptor);
    Ok(note)
}

fn address_shared(s: &Setup) -> Note {
    let mut first = String::new();
    for index in 0..20u32 {
        let address = s
            .descriptor
            .address_with(&s.secp, index, 0)
            .map_err(said)?
            .address(Network::Main)
            .map_err(said)?;
        if index == 0 {
            first = address.to_string();
        }
        black_box(&address);
    }
    same("first of 20 addresses", first, FIRST_ADDRESS)
}

// ---- one transaction with the one context -------------------------------------------------------

fn signer_new_shared(s: &Setup) -> Note {
    let signer = Signer::new_with(&s.secp, &s.root84).map_err(said)?;
    black_box(&signer);
    Ok(String::from("pass"))
}

fn psbt_sign_shared(s: &Setup) -> Note {
    let signer = Signer::new_with(&s.secp, &s.root84).map_err(said)?;
    let mut psbt = Psbt::deserialize(&s.psbt_bytes).map_err(said)?;
    let signed = signer.sign_with(&s.secp, &mut psbt, None).map_err(said)?;
    black_box(&psbt);
    // ECDSA of libsecp256k1 is deterministic: the signatures are those of the legacy path.
    let same_bytes = signed
        .iter()
        .zip(&s.signatures)
        .all(|(one, (pubkey, signature))| one.pubkey == *pubkey && one.signature == *signature);
    if same_bytes {
        Ok(format!("{} signatures, as legacy", signed.len()))
    } else {
        Err(format!("{} signatures, different from legacy", signed.len()))
    }
}

fn signature_verify_shared(s: &Setup) -> Note {
    let mut verified = 0;
    for (index, (pubkey, signature)) in s.signatures.iter().enumerate() {
        if psbt::verify_signature_with(&s.secp, black_box(&s.signed), index, pubkey, signature)
            .map_err(said)?
        {
            verified += 1;
        }
    }
    if verified == s.signatures.len() {
        Ok(format!("{verified} signatures verified"))
    } else {
        Err(format!("{verified} of {} signatures verified", s.signatures.len()))
    }
}

fn psbt_finalize_shared(s: &Setup) -> Note {
    let finalized = psbt::finalize_with(&s.secp, black_box(&s.signed)).map_err(said)?;
    let note = format!("{} inputs finalized", finalized.inputs.len());
    black_box(&finalized);
    Ok(note)
}

fn psbt_extract_shared(s: &Setup) -> Note {
    let finalized = psbt::finalize_with(&s.secp, black_box(&s.signed)).map_err(said)?;
    let transaction = psbt::extract(&finalized).map_err(said)?;
    let txid = transaction.compute_txid();
    let note = format!("{} bytes, txid {}", psbt::transaction_bytes(&transaction).len(), txid);
    black_box(&transaction);
    if txid == s.signed_txid {
        Ok(note)
    } else {
        Err(format!("txid {txid}, legacy {}", s.signed_txid))
    }
}

// ---- the review and the authorization ------------------------------------------------------------

/// The request as the user is shown it, on one line.
fn review(s: &Setup) -> Note {
    let policy = Policy::new(&s.descriptor, Network::Main);
    let request = Request::parse(black_box(&s.psbt_bytes), &policy).map_err(said)?;
    let text = request.summary().to_string().replace('\n', " | ");
    black_box(&request);
    Ok(text)
}

/// Review, authorize, sign the wallet's inputs, finalize, extract: the transaction is the
/// one the legacy path signs.
fn authorize_sign(s: &Setup) -> Note {
    let policy = Policy::new(&s.descriptor, Network::Main);
    let request = Request::parse(black_box(&s.psbt_bytes), &policy).map_err(said)?;
    let summary = request.summary().clone();
    let authorization = request.authorize().map_err(said)?;
    let signer = Signer::new_with(&s.secp, &s.root84).map_err(said)?;
    let signed = authorization.sign(&signer, &s.secp).map_err(said)?;
    let finalized = psbt::finalize_with(&s.secp, &signed.psbt).map_err(said)?;
    let transaction = psbt::extract(&finalized).map_err(said)?;
    let txid = transaction.compute_txid();
    black_box(&signed);
    let reviewed = summary.spending.to_sat() == 20_000
        && summary.fee.to_sat() == 1_000
        && summary.change.to_sat() == 19_000
        && summary.ours == 2
        && summary
            .payments
            .iter()
            .all(|payment| payment.destination == Destination::VerifiedChange);
    if reviewed && txid == s.signed_txid {
        Ok(format!("{} signatures, txid {}", signed.signatures.len(), txid))
    } else {
        Err(format!("review: {summary}"))
    }
}

/// The same request under a fee limit it does not meet: nothing is signed.
fn authorize_denied(s: &Setup) -> Note {
    let policy = Policy {
        max_fee: Some(Amount::from_sat(500)),
        ..Policy::new(&s.descriptor, Network::Main)
    };
    let request = Request::parse(black_box(&s.psbt_bytes), &policy).map_err(said)?;
    match request.authorize() {
        Err(denied) if denied.finding.code == "fee-limit" => Ok(denied.to_string()),
        Err(denied) => Err(format!("denied for another reason: {denied}")),
        Ok(_) => Err(String::from("authorized over the fee limit")),
    }
}

// ---- the table -----------------------------------------------------------------------------------

/// The operations, in the order a device runs them.
const OPERATIONS: &[(&str, fn(&Setup) -> Note)] = &[
    ("floor", floor),
    ("ctx-size", ctx_size),
    ("ctx-new", ctx_new),
    ("ctx-sign-only", ctx_sign_only),
    ("ctx-verify-only", ctx_verify_only),
    ("bip39-seed", bip39_seed),
    ("bip39-check", bip39_check),
    ("bip32-master", bip32_master),
    ("bip32-chain-legacy", bip32_chain_legacy),
    ("bip32-xpub-legacy", bip32_xpub_legacy),
    ("bip84-root", bip84_root),
    ("bip84-zpub", bip84_zpub),
    ("bip84-account-legacy", bip84_account_legacy),
    ("bip32-chain-shared", bip32_chain_shared),
    ("bip32-xpub-shared", bip32_xpub_shared),
    ("bip84-account-shared", bip84_account_shared),
    ("fingerprint-shared", fingerprint_shared),
    ("fingerprint-legacy", fingerprint_legacy),
    ("descriptor-parse-legacy", descriptor_parse_legacy),
    ("descriptor-parse-shared", descriptor_parse_shared),
    ("address-legacy", address_legacy),
    ("address-shared", address_shared),
    ("psbt-decode", psbt_decode),
    ("psbt-encode", psbt_encode_legacy),
    ("signer-new-legacy", signer_new_legacy),
    ("psbt-sign-legacy", psbt_sign_legacy),
    ("signer-new-shared", signer_new_shared),
    ("psbt-sign-shared", psbt_sign_shared),
    ("signature-verify-legacy", signature_verify_legacy),
    ("signature-verify-shared", signature_verify_shared),
    ("psbt-finalize-legacy", psbt_finalize_legacy),
    ("psbt-finalize-shared", psbt_finalize_shared),
    ("psbt-extract-legacy", psbt_extract_legacy),
    ("psbt-extract-shared", psbt_extract_shared),
    ("review", review),
    ("authorize-sign", authorize_sign),
    ("authorize-denied", authorize_denied),
    ("ecdsa-sign-legacy", ecdsa_sign_legacy),
    ("ecdsa-verify-legacy", ecdsa_verify_legacy),
    ("schnorr-sign-legacy", schnorr_sign_legacy),
    ("schnorr-verify-legacy", schnorr_verify_legacy),
];

/// Runs one operation, or all of them in order. Returns the number of failed operations.
pub fn run(operation: &[u8]) -> usize {
    if operation == b"list" {
        for (name, _) in OPERATIONS {
            crate::mcu::write(format!("{name}\n").as_bytes());
        }
        return 0;
    }
    let all = operation == b"all";
    if !all && !OPERATIONS.iter().any(|(name, _)| name.as_bytes() == operation) {
        crate::mcu::write(format!("unknown operation {operation:x?} (arg=list names them)\n").as_bytes());
        return 126;
    }
    let setup = match setup() {
        Ok(setup) => setup,
        Err(reason) => {
            crate::mcu::write(format!("setup failed: {reason}\n").as_bytes());
            return 125;
        }
    };
    let mut failures = 0;
    for (name, each) in OPERATIONS {
        if all || name.as_bytes() == operation {
            crate::mcu::reset();
            failures += crate::mcu::report(name, each(&setup));
        }
    }
    failures
}
