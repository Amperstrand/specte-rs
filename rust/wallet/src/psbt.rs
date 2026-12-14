//! No crate knows the checks the legacy makes before it signs, which key of the device
//! signs an input (the root fingerprint in the input derivations), or the descriptor
//! behind a spent script, and `bitcoin` 0.32 ships no PSBT finalizer at all; those
//! things are the code written here. Every other step is a call into a crate:
//! `bitcoin::Psbt` decodes and encodes, `Psbt::sighash_ecdsa` computes the digest,
//! `secp256k1::Secp256k1::sign_ecdsa_grind_r` signs with the nonce ground to a DER of 70
//! bytes at most, as the legacy `embit` does, `miniscript::Descriptor::get_satisfaction`
//! builds the final scripts and `Psbt::extract_tx` extracts the transaction.

use alloc::borrow::ToOwned;
use alloc::format;
use alloc::string::ToString;
use alloc::vec::Vec;

use bitcoin::bip32::ChildNumber;
use bitcoin::ecdsa::Signature;
use bitcoin::hashes::Hash;
use bitcoin::key::PublicKey;
use bitcoin::psbt::{Input, Output, Psbt, PsbtSighashType};
use bitcoin::secp256k1::{Message, Secp256k1, SecretKey, Signing, Verification};
use bitcoin::sighash::{EcdsaSighashType, SighashCache};
use bitcoin::{Script, ScriptBuf, Transaction, TxOut, WPubkeyHash, Witness};
use core::borrow::Borrow;
use core::str::FromStr;
use miniscript::{Descriptor as ScriptDescriptor, Legacy, Miniscript, ScriptContext, Segwitv0};

use crate::{error::Error, key::HdKey, network, path::HARDENED};

/// `SIGHASH_ALL`
pub const SIGHASH_ALL: EcdsaSighashType = EcdsaSighashType::All;
/// `SIGHASH_NONE`
pub const SIGHASH_NONE: EcdsaSighashType = EcdsaSighashType::None;
/// `SIGHASH_SINGLE`
pub const SIGHASH_SINGLE: EcdsaSighashType = EcdsaSighashType::Single;

/// The sighash type with `SIGHASH_ANYONECANPAY` added.
pub fn anyonecanpay(sighash_type: EcdsaSighashType) -> EcdsaSighashType {
    match sighash_type {
        SIGHASH_ALL => EcdsaSighashType::AllPlusAnyoneCanPay,
        SIGHASH_NONE => EcdsaSighashType::NonePlusAnyoneCanPay,
        SIGHASH_SINGLE => EcdsaSighashType::SinglePlusAnyoneCanPay,
        other => other,
    }
}

/// Whether a PSBT of version 0 carries the fields of PSBTv2: the legacy refuses them
/// (embit `V2_FIELDS`); the deserializer of rust-bitcoin keeps them as unknown keys.
pub(crate) fn has_v2_fields(psbt: &Psbt) -> bool {
    let in_range = |type_value: u8, low: u8, high: u8| (low..=high).contains(&type_value);
    psbt.unknown
        .keys()
        .any(|key| in_range(key.type_value, 0x02, 0x06))
        || psbt.inputs.iter().any(|input| {
            input
                .unknown
                .keys()
                .any(|key| in_range(key.type_value, 0x0e, 0x12))
        })
        || psbt.outputs.iter().any(|output| {
            output
                .unknown
                .keys()
                .any(|key| in_range(key.type_value, 0x03, 0x04))
        })
}

/// A PSBT from the bytes of BIP-174 the host hands over. Refuses what
/// [`decode_base64`] refuses, and bytes after the PSBT: the reader of rust-bitcoin stops
/// at the end of the PSBT and does not look at what follows.
pub fn decode(bytes: &[u8]) -> Result<Psbt, Error> {
    let mut rest: &[u8] = bytes;
    let psbt = Psbt::deserialize_from_reader(&mut rest).map_err(|_| Error::PSBTError)?;
    if !rest.is_empty() || has_v2_fields(&psbt) {
        return Err(Error::PSBTError);
    }
    Ok(psbt)
}

/// A PSBT as the bytes of BIP-174.
pub fn encode(psbt: &Psbt) -> Vec<u8> {
    psbt.serialize()
}

/// Strips a signed PSBT to the maps the legacy answers a `sign` with (#182): the port's
/// answer then leaves out what the legacy's leaves out.
///
/// The legacy signs through a compressed view and answers what `PSBTView.write_to` writes
/// with `CompressMode.PARTIAL` after `sign_psbtview` (`manager.py:1010-1037`, embit
/// `psbtview.py:897-943`):
///
/// - the global map as it came: the unsigned transaction, xpubs, unknown keys;
/// - of every input, what checks and finishes the signatures: `witness_utxo`, the partial
///   signatures, `sighash_type`, `redeem_script`, `witness_script` and the taproot
///   signatures, and nothing else. No `non_witness_utxo`, whatever the script of the input
///   is: the view reads one without keeping it (embit `psbt.py:315-317`), so a legacy P2PKH
///   input is answered with its signature alone. No derivation, no preimage, no taproot
///   spend data, no proprietary and no unknown key (`InputScope.clear_metadata`,
///   `psbt.py:206-223`).
/// - of every output, nothing (`OutputScope.clear_metadata`, `psbt.py:565-575`).
///
/// The final scripts and the signatures that were in the request stay, which the legacy's
/// answers never hold: its view reads an input without them (`psbt.py:336-338`,
/// `:381-383`, `:392-394`) and answers with the device's signatures alone. A PSBT of legacy
/// inputs is not final on its own once stripped: the host adds the signatures to its own
/// PSBT before it finalizes, as the legacy's client does (`hwidevice.py`, `sign_tx`).
///
/// Read on the legacy at `fa39eb7`: the answers of `proof.json` (2026-12-10) and, with its
/// embit, the 515 PSBTs of `vectors/legacy/signing.json`, where no non-witness UTXO (450)
/// and no derivation (2650) is answered and every witness UTXO, sighash type and script is.
pub fn strip_for_response(psbt: &mut Psbt) {
    for input in &mut psbt.inputs {
        *input = Input {
            witness_utxo: input.witness_utxo.take(),
            partial_sigs: core::mem::take(&mut input.partial_sigs),
            sighash_type: input.sighash_type.take(),
            redeem_script: input.redeem_script.take(),
            witness_script: input.witness_script.take(),
            final_script_sig: input.final_script_sig.take(),
            final_script_witness: input.final_script_witness.take(),
            tap_key_sig: input.tap_key_sig.take(),
            tap_script_sigs: core::mem::take(&mut input.tap_script_sigs),
            ..Input::default()
        };
    }
    for output in &mut psbt.outputs {
        *output = Output::default();
    }
}

/// A PSBT from the base64 text the host hands over.
#[cfg(feature = "std")]
pub fn decode_base64(text: &str) -> Result<Psbt, Error> {
    let psbt: Psbt = text.parse().map_err(|_| Error::PSBTError)?;
    if has_v2_fields(&psbt) {
        return Err(Error::PSBTError);
    }
    Ok(psbt)
}

/// A PSBT as base64 text.
#[cfg(feature = "std")]
pub fn encode_base64(psbt: &Psbt) -> String {
    psbt.to_string()
}

/// `SIGHASH_DEFAULT`: the number 0, which signs an input like `SIGHASH_ALL`.
pub const SIGHASH_DEFAULT: u32 = 0;

/// The sighash type of a number, as the legacy `SIGHASH.check` reads it: the six types
/// Bitcoin defines, and `DEFAULT` (0), which signs like `SIGHASH_ALL`. Any other number
/// is a `TransactionError`.
pub fn sighash_type(number: u32) -> Result<EcdsaSighashType, Error> {
    match EcdsaSighashType::from_standard(number) {
        Ok(sighash_type) => Ok(sighash_type),
        Err(_) if number == SIGHASH_DEFAULT => Ok(SIGHASH_ALL),
        Err(_) => Err(Error::TransactionError),
    }
}

/// The digest `Psbt::sighash_ecdsa` computes for an input and a sighash type. The type is
/// written into the input for the call and restored afterwards.
fn message<T: Borrow<Transaction>>(
    psbt: &mut Psbt,
    index: usize,
    cache: &mut SighashCache<T>,
    number: u32,
) -> Result<Message, Error> {
    let sighash_type = sighash_type(number)?;
    let saved = psbt.inputs.get(index).ok_or(Error::PSBTError)?.sighash_type;
    psbt.inputs[index].sighash_type = Some(PsbtSighashType::from(sighash_type));
    let message = psbt.sighash_ecdsa(index, cache).map(|(message, _)| message);
    psbt.inputs[index].sighash_type = saved;
    message.map_err(|_| Error::PSBTError)
}

/// Whether a signature (DER with its sighash byte) signs the digest of an input with a
/// public key, the digest being the one `Psbt::sighash_ecdsa` computes.
pub fn verify_signature(
    psbt: &Psbt,
    index: usize,
    pubkey: &PublicKey,
    signature: &[u8],
) -> Result<bool, Error> {
    verify_signature_with(
        &Secp256k1::verification_only(),
        psbt,
        index,
        pubkey,
        signature,
    )
}

/// The same, with a context of the caller.
pub fn verify_signature_with<C: Verification>(
    secp: &Secp256k1<C>,
    psbt: &Psbt,
    index: usize,
    pubkey: &PublicKey,
    signature: &[u8],
) -> Result<bool, Error> {
    let signature = Signature::from_slice(signature).map_err(|_| Error::PSBTError)?;
    let mut psbt = psbt.clone();
    let mut cache = SighashCache::new(psbt.unsigned_tx.clone());
    let message = message(
        &mut psbt,
        index,
        &mut cache,
        signature.sighash_type.to_u32(),
    )?;
    Ok(secp
        .verify_ecdsa(&message, &signature.signature, &pubkey.inner)
        .is_ok())
}

/// Why an input of a PSBT is not read ([`spent`]). Each is what the PSBT itself says, so
/// every reader of an input asks it the same questions and gets the same answer.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Unread {
    /// The input carries neither utxo.
    Missing,
    /// The transaction the input carries has no output at the `vout` of the input.
    NoOutput,
    /// The transaction the input carries is not the one the input names.
    Foreign,
    /// The input carries both utxos, and they do not describe one output. `script` is
    /// set when their `script_pubkey` differs, which is said first: the signature is made
    /// over that script. Otherwise their value differs.
    Inconsistent { script: bool },
    /// The input carries a `witness_utxo`, and the output it spends is not SegWit.
    NotAWitnessInput,
}

/// What an input of a PSBT spends: the output of the transaction the input names, as the
/// PSBT carries it. An input is read here once, for the review of the device, for the
/// policy of the signature and for the signer (#277): the amount on the panel and the
/// amount of the signature are one, or the request is refused before the panel. Before,
/// four readers each took the first utxo they looked at, and the panel could show what
/// the signature refused.
///
/// - A `non_witness_utxo` has to be the transaction the input names, with an output at
///   the `vout` of the input; the transaction is asked first. The legacy checks it for
///   every input before its confirmation (`verify` of embit, `psbt.py:279-299`, from
///   `manager.py:895`).
/// - Where the input carries both utxos they have to describe one output, by their value
///   and by their script. A PSBT alone cannot say which of the two is the one on chain,
///   and neither is preferred: the legacy reads `non_witness_utxo` and does not compare
///   (`psbt.py:257-264`), so it shows and signs a request whose two utxos disagree.
/// - A `witness_utxo` belongs to a SegWit input (BIP-174): an output that pays to a
///   witness program, or to P2SH whose redeem script the PSBT carries and that hashes to
///   it. On another input it is refused, alone or next to a `non_witness_utxo` that
///   agrees with it. The legacy shows the input and signs it.
/// - A SegWit input that carries its `witness_utxo` alone is read from it, as the legacy
///   reads it: nothing in a PSBT says whether the host told the truth about it.
///
/// Where both are carried and agree, the output is the one of the transaction the input
/// names.
pub fn spent(psbt: &Psbt, index: usize) -> Result<&TxOut, Unread> {
    let input = psbt.inputs.get(index).ok_or(Unread::Missing)?;
    let previous = psbt.unsigned_tx.input.get(index).ok_or(Unread::Missing)?;
    let non_witness = match &input.non_witness_utxo {
        Some(tx) => {
            // the transaction is named first, as the legacy does: an output of another
            // transaction is not what the input spends, whatever its `vout`
            if tx.compute_txid() != previous.previous_output.txid {
                return Err(Unread::Foreign);
            }
            let output = tx
                .output
                .get(previous.previous_output.vout as usize)
                .ok_or(Unread::NoOutput)?;
            Some(output)
        }
        None => None,
    };
    match (&input.witness_utxo, non_witness) {
        (None, None) => Err(Unread::Missing),
        (None, Some(output)) => Ok(output),
        (Some(witness), None) => segwit(input, &witness.script_pubkey)
            .then_some(witness)
            .ok_or(Unread::NotAWitnessInput),
        (Some(witness), Some(output)) => {
            if witness.script_pubkey != output.script_pubkey {
                return Err(Unread::Inconsistent { script: true });
            }
            if witness.value != output.value {
                return Err(Unread::Inconsistent { script: false });
            }
            segwit(input, &output.script_pubkey)
                .then_some(output)
                .ok_or(Unread::NotAWitnessInput)
        }
    }
}

/// Whether an input is SegWit: the script it spends pays to a witness program, or to P2SH
/// whose redeem script is one that the PSBT carries and that hashes to the script spent (a
/// SegWit input wrapped in P2SH). A redeem script that hashes to something else says
/// nothing about the output spent: any 22 or 34 bytes are a witness program, so the hash
/// is what makes it the redeem script of this input.
fn segwit(input: &Input, script: &Script) -> bool {
    script.is_witness_program()
        || (script.is_p2sh()
            && input.redeem_script.as_deref().is_some_and(|redeem| {
                (redeem.is_p2wpkh() || redeem.is_p2wsh())
                    && network::p2sh(redeem).as_script() == script
            }))
}

/// The scriptPubKey of the output an input spends, once the input is fit to be signed.
/// What the input spends is read once, by [`spent`]; BIP-174 adds the checks of a signer:
/// the redeem and witness scripts the PSBT carries must hash to the one spent. A v1
/// witness program is outside the first slice.
fn checked(psbt: &Psbt, index: usize) -> Result<ScriptBuf, Error> {
    let error = Error::PSBTError;
    let input = psbt.inputs.get(index).ok_or(error)?;
    let spent = spent(psbt, index).map_err(|unread| match unread {
        // the class embit reports when its input has no output at `vout` (`psbt.py:257-264`)
        Unread::NoOutput => Error::IndexError,
        _ => error,
    })?;
    let spent = spent.script_pubkey.as_script();
    if spent.is_witness_program() && !(spent.is_p2wpkh() || spent.is_p2wsh()) {
        return Err(Error::OutOfSlice);
    }
    let redeem = input.redeem_script.as_deref();
    let witness_script = input.witness_script.as_deref();
    // the script that is signed: the redeem script of a P2SH output, else the spent one
    let signed = if spent.is_p2sh() {
        redeem.ok_or(error)?
    } else {
        spent
    };
    if redeem.is_some_and(|script| !spent.is_p2sh() || network::p2sh(script).as_script() != spent) {
        return Err(error);
    }
    if witness_script
        .is_some_and(|script| !signed.is_p2wsh() || network::p2wsh(script).as_script() != signed)
    {
        return Err(error);
    }
    if signed.is_p2wsh() && witness_script.is_none() {
        return Err(error);
    }
    if input.witness_utxo.is_some() && !(signed.is_p2wpkh() || signed.is_p2wsh()) {
        return Err(error);
    }
    Ok(spent.to_owned())
}

/// The sighash type an input is signed with, as `PSBTView.sign_input` of the legacy
/// chooses it: the one the input names, else the one asked for, else `SIGHASH_ALL`;
/// `DEFAULT` signs like `SIGHASH_ALL`. An input that names another type than asked for
/// is left alone (`None`).
fn input_sighash_type(input: &Input, required: Option<u32>) -> Option<u32> {
    let required = required.map(|number| {
        if number == SIGHASH_DEFAULT {
            SIGHASH_ALL.to_u32()
        } else {
            number
        }
    });
    let mut found = input
        .sighash_type
        .map_or(SIGHASH_DEFAULT, |found| found.to_u32());
    if input.sighash_type.is_none() {
        found = required.unwrap_or(SIGHASH_DEFAULT);
    }
    if found == SIGHASH_DEFAULT {
        found = SIGHASH_ALL.to_u32();
    }
    required
        .is_none_or(|required| required == found)
        .then_some(found)
}

/// One signature the signer produced.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Signed {
    /// Index of the input that was signed.
    pub input: usize,
    /// The public key that signed.
    pub pubkey: PublicKey,
    /// Sighash type the signature was made for (its number, as the legacy appends it).
    pub sighash_type: u32,
    /// DER signature followed by its sighash byte.
    pub signature: Vec<u8>,
}

/// Secrets on their way to a signature: wiped when they are dropped, however the
/// signing ends.
struct Secrets(Vec<(SecretKey, PublicKey)>);

impl Drop for Secrets {
    fn drop(&mut self) {
        for (secret, _) in &mut self.0 {
            secret.non_secure_erase();
        }
    }
}

/// Signs the inputs of a PSBT as `PSBTView.sign_input` of the legacy does for the
/// device: with the keystore root, or with the one private key a wallet's descriptor
/// derives for the input.
///
/// The key is wiped when the signer is dropped. A clone of it is a key of its own,
/// wiped when it is dropped.
#[derive(Clone)]
pub struct Signer {
    root: Option<HdKey>,
    secret: SecretKey,
    key: PublicKey,
    fingerprint: Option<[u8; 4]>,
    grind: bool,
}

impl Drop for Signer {
    fn drop(&mut self) {
        self.secret.non_secure_erase();
    }
}

impl Signer {
    /// The keystore root: signs every input derivation that carries the root
    /// fingerprint, and any script naming the root's own key.
    pub fn new(root: &HdKey) -> Result<Self, Error> {
        Signer::new_with(&Secp256k1::signing_only(), root)
    }

    /// The same, with a context of the caller.
    pub fn new_with<C: Signing>(secp: &Secp256k1<C>, root: &HdKey) -> Result<Self, Error> {
        Ok(Self {
            root: Some(root.clone()),
            secret: root.secret_key()?,
            key: root.public_key_with(secp)?,
            fingerprint: Some(root.my_fingerprint_with(secp)?),
            grind: true,
        })
    }

    /// One private key, the key a wallet's descriptor derives for the input: signs the
    /// scripts naming its public key.
    pub fn from_secret(secret: &SecretKey) -> Result<Self, Error> {
        Signer::from_secret_with(&Secp256k1::signing_only(), secret)
    }

    /// The same, with a context of the caller.
    pub fn from_secret_with<C: Signing>(
        secp: &Secp256k1<C>,
        secret: &SecretKey,
    ) -> Result<Self, Error> {
        Ok(Self {
            root: None,
            secret: *secret,
            key: PublicKey::new(secret.public_key(secp)),
            fingerprint: None,
            grind: true,
        })
    }

    /// Signs without the grind, with the nonce of RFC 6979 alone (`Secp256k1::sign_ecdsa`),
    /// as `embit` does with `grind=False`.
    pub fn without_grinding(mut self) -> Self {
        self.grind = false;
        self
    }

    /// Signs every input; `required` is the sighash type asked for (`None` lets every
    /// input choose its own). The PSBT only changes once every input is signed.
    pub fn sign(&self, psbt: &mut Psbt, required: Option<u32>) -> Result<Vec<Signed>, Error> {
        self.sign_with(&Secp256k1::new(), psbt, required)
    }

    /// The same, with a context of the caller.
    pub fn sign_with<C: Signing + Verification>(
        &self,
        secp: &Secp256k1<C>,
        psbt: &mut Psbt,
        required: Option<u32>,
    ) -> Result<Vec<Signed>, Error> {
        let mut working = psbt.clone();
        let mut signed = Vec::new();
        for index in 0..working.inputs.len() {
            signed.extend(self.sign_input_with(secp, &mut working, index, required)?);
        }
        *psbt = working;
        Ok(signed)
    }

    /// Signs one input and returns the signatures it adds to the PSBT. An input the
    /// key has nothing to do with is left as it is.
    pub fn sign_input(
        &self,
        psbt: &mut Psbt,
        index: usize,
        required: Option<u32>,
    ) -> Result<Vec<Signed>, Error> {
        self.sign_input_with(&Secp256k1::new(), psbt, index, required)
    }

    /// The same, with a context of the caller.
    pub fn sign_input_with<C: Signing + Verification>(
        &self,
        secp: &Secp256k1<C>,
        psbt: &mut Psbt,
        index: usize,
        required: Option<u32>,
    ) -> Result<Vec<Signed>, Error> {
        let spent = checked(psbt, index)?;
        let Some(number) = input_sighash_type(&psbt.inputs[index], required) else {
            return Ok(Vec::new());
        };
        // held where they are wiped however the signing ends: the keys are read where they lie
        let pairs = self.signing_keys(secp, psbt, index, spent.as_script())?;
        let mut cache = SighashCache::new(psbt.unsigned_tx.clone());
        let message = message(psbt, index, &mut cache, number)?;
        let mut signed = Vec::new();
        for (secret, pubkey) in pairs.0.iter() {
            let signature = Signature {
                signature: if self.grind {
                    secp.sign_ecdsa_grind_r(&message, secret, 1)
                } else {
                    secp.sign_ecdsa(&message, secret)
                },
                sighash_type: sighash_type(number)?,
            };
            psbt.inputs[index].partial_sigs.insert(*pubkey, signature);
            let mut bytes = signature.signature.serialize_der().to_vec();
            bytes.push(number as u8);
            signed.push(Signed {
                input: index,
                pubkey: *pubkey,
                sighash_type: number,
                signature: bytes,
            });
        }
        Ok(signed)
    }

    /// The keys the legacy signs an input with: for a root, every input derivation that
    /// carries the root fingerprint (the key derived on its path must be the one the
    /// derivation names), and for any key the key itself when the script that is signed
    /// names its public key or its hash. Answered where they are wiped however they are
    /// used, also when the way to them is cut short.
    fn signing_keys<C: Signing + Verification>(
        &self,
        secp: &Secp256k1<C>,
        psbt: &Psbt,
        index: usize,
        spent: &Script,
    ) -> Result<Secrets, Error> {
        let input = &psbt.inputs[index];
        let mut pairs = Secrets(Vec::new());
        if let (Some(root), Some(fingerprint)) = (&self.root, self.fingerprint) {
            for (pubkey, (derivation_fingerprint, derivation)) in &input.bip32_derivation {
                if *derivation_fingerprint.as_bytes() != fingerprint {
                    continue;
                }
                let path: Vec<u32> = derivation
                    .into_iter()
                    .map(|step| match step {
                        ChildNumber::Normal { index } => *index,
                        ChildNumber::Hardened { index } => *index + HARDENED,
                    })
                    .collect();
                let child = root
                    .derive_with(&path, secp)
                    .map_err(|_| Error::PSBTError)?;
                let derived = child.public_key_with(secp).map_err(|_| Error::PSBTError)?;
                if derived.inner.x_only_public_key() != pubkey.x_only_public_key() {
                    return Err(Error::PSBTError);
                }
                let secret = child.secret_key().map_err(|_| Error::PSBTError)?;
                pairs.0.push((secret, PublicKey::new(*pubkey)));
            }
        }
        let script = input
            .witness_script
            .as_deref()
            .or(input.redeem_script.as_deref())
            .unwrap_or(spent);
        let sec = self.key.inner.serialize();
        let hash = network::hash160(&sec);
        if script.as_bytes().windows(33).any(|window| window == sec)
            || script.as_bytes().windows(20).any(|window| window == hash)
        {
            pairs.0.push((self.secret, self.key));
        }
        Ok(pairs)
    }
}

/// An external ECDSA signer whose private keys never leave its own hardware (such as a
/// Satochip smartcard).
pub trait HashSigner {
    fn fingerprint(&self) -> [u8; 4];
    fn sign_hash(
        &mut self,
        path: &[u32],
        pubkey: &PublicKey,
        digest: [u8; 32],
    ) -> Result<bitcoin::secp256k1::ecdsa::Signature, Error>;
}

/// Signs one input using an external [`HashSigner`], normalizing each signature to low-S
/// and verifying it against the derivation's public key before inserting it into the PSBT.
pub fn sign_input_by<C: Verification, S: HashSigner>(
    secp: &Secp256k1<C>,
    signer: &mut S,
    psbt: &mut Psbt,
    index: usize,
    required: Option<u32>,
) -> Result<Vec<Signed>, Error> {
    let _spent = checked(psbt, index)?;
    let Some(number) = input_sighash_type(&psbt.inputs[index], required) else {
        return Ok(Vec::new());
    };
    let fingerprint = signer.fingerprint();
    let targets: Vec<(bitcoin::secp256k1::PublicKey, Vec<u32>)> = psbt.inputs[index]
        .bip32_derivation
        .iter()
        .filter(|(_, (derivation_fingerprint, _))| {
            *derivation_fingerprint.as_bytes() == fingerprint
        })
        .map(|(pubkey, (_, derivation))| {
            let path = derivation
                .into_iter()
                .map(|step| match step {
                    ChildNumber::Normal { index } => *index,
                    ChildNumber::Hardened { index } => *index + HARDENED,
                })
                .collect();
            (*pubkey, path)
        })
        .collect();
    if targets.is_empty() {
        return Ok(Vec::new());
    }
    let mut cache = SighashCache::new(psbt.unsigned_tx.clone());
    let message = message(psbt, index, &mut cache, number)?;
    let digest: [u8; 32] = *message.as_ref();
    let mut signed = Vec::new();
    for (raw_pubkey, path) in targets {
        let pubkey = PublicKey::new(raw_pubkey);
        let mut sig = signer.sign_hash(&path, &pubkey, digest)?;
        sig.normalize_s();
        secp.verify_ecdsa(&message, &sig, &raw_pubkey)
            .map_err(|_| Error::PSBTError)?;
        let signature = Signature {
            signature: sig,
            sighash_type: sighash_type(number)?,
        };
        psbt.inputs[index].partial_sigs.insert(pubkey, signature);
        let mut bytes = signature.signature.serialize_der().to_vec();
        bytes.push(number as u8);
        signed.push(Signed {
            input: index,
            pubkey,
            sighash_type: number,
            signature: bytes,
        });
    }
    Ok(signed)
}

/// `k` and the keys of a bare `multi` script, `None` for any other script. Written here
/// because no crate function returns them from script bytes.
fn multisig(script: &Script) -> Option<(u32, Vec<PublicKey>)> {
    fn number(opcode: u8) -> Option<u32> {
        match opcode {
            0x51..=0x60 => Some(u32::from(opcode - 0x50)),
            _ => None,
        }
    }
    let bytes = script.as_bytes();
    let body = bytes.get(1..bytes.len().checked_sub(2)?)?;
    let count = number(*bytes.first()?)?;
    if body.is_empty()
        || body.len() % 34 != 0
        || number(*bytes.get(bytes.len() - 2)?) != Some((body.len() / 34) as u32)
    {
        return None;
    }
    let mut keys = Vec::new();
    for chunk in body.chunks(34) {
        if chunk[0] != 33 {
            return None;
        }
        keys.push(PublicKey::from_slice(&chunk[1..]).ok()?);
    }
    (count <= keys.len() as u32).then_some((count, keys))
}

/// `multi(k, keys)` of a bare multisig script, parsed by `miniscript` for the context the
/// spent output needs.
fn multiscript<Ctx>(script: &Script) -> Result<Miniscript<PublicKey, Ctx>, Error>
where
    Ctx: ScriptContext,
{
    let (count, keys) = multisig(script).ok_or(Error::PSBTError)?;
    let text = keys
        .iter()
        .map(ToString::to_string)
        .collect::<Vec<_>>()
        .join(",");
    Miniscript::<PublicKey, Ctx>::from_str(&format!("multi({count},{text})"))
        .map_err(|_| Error::PSBTError)
}

/// The key that signs a P2PKH (`legacy`) or P2WPKH script: the one among the input's
/// signatures whose key hash the script names. P2PKH is `OP_DUP OP_HASH160 <20 bytes>`,
/// P2WPKH is `OP_0 <20 bytes>`: the hash follows the push opcode.
fn key_of(script: &Script, input: &Input, legacy: bool) -> Result<PublicKey, Error> {
    let at = if legacy { 3 } else { 2 };
    let hash = script.as_bytes().get(at..at + 20).ok_or(Error::PSBTError)?;
    input
        .partial_sigs
        .keys()
        .find(|key| {
            let bytes = if legacy {
                network::hash160(&key.inner.serialize())
            } else {
                WPubkeyHash::hash(&key.inner.serialize()).to_byte_array()
            };
            bytes == hash
        })
        .copied()
        .ok_or(Error::PSBTError)
}

/// The descriptor that finalizes a spent output. Written here because no crate maps the
/// scripts of a PSBT input back to a descriptor.
fn final_descriptor(spent: &Script, input: &Input) -> Result<ScriptDescriptor<PublicKey>, Error> {
    let error = Error::PSBTError;
    if spent.is_p2wpkh() {
        return ScriptDescriptor::new_wpkh(key_of(spent, input, false)?).map_err(|_| error);
    }
    if spent.is_p2wsh() {
        let witness = input.witness_script.as_deref().ok_or(error)?;
        return ScriptDescriptor::new_wsh(multiscript::<Segwitv0>(witness)?).map_err(|_| error);
    }
    if spent.is_p2pkh() {
        return ScriptDescriptor::new_pkh(key_of(spent, input, true)?).map_err(|_| error);
    }
    if spent.is_p2pk() {
        let key =
            PublicKey::from_slice(spent.as_bytes().get(2..35).ok_or(error)?).map_err(|_| error)?;
        return Ok(ScriptDescriptor::new_pk(key));
    }
    if spent.is_p2sh() {
        let redeem = input.redeem_script.as_deref().ok_or(error)?;
        if network::p2sh(redeem).as_script() != spent {
            return Err(error);
        }
        if redeem.is_p2wpkh() {
            return ScriptDescriptor::new_sh_wpkh(key_of(redeem, input, false)?).map_err(|_| error);
        }
        if redeem.is_p2wsh() {
            let witness = input.witness_script.as_deref().ok_or(error)?;
            if network::p2wsh(witness).as_script() != redeem {
                return Err(error);
            }
            return ScriptDescriptor::new_sh_wsh(multiscript::<Segwitv0>(witness)?)
                .map_err(|_| error);
        }
        return ScriptDescriptor::new_sh(multiscript::<Legacy>(redeem)?).map_err(|_| error);
    }
    Err(error)
}

/// The final scripts of every input that is not final yet, built by `miniscript` from the
/// signatures the inputs carry; taproot inputs are `OutOfSlice`. Every signature that goes
/// into a final script is verified against its digest first.
pub fn finalize(psbt: &Psbt) -> Result<Psbt, Error> {
    finalize_with(&Secp256k1::verification_only(), psbt)
}

/// The same, with a context of the caller.
pub fn finalize_with<C: Verification>(secp: &Secp256k1<C>, psbt: &Psbt) -> Result<Psbt, Error> {
    let mut finalized = psbt.clone();
    let mut cache = SighashCache::new(&psbt.unsigned_tx);
    for index in 0..psbt.inputs.len() {
        let input = &psbt.inputs[index];
        if input.final_script_sig.is_some() || input.final_script_witness.is_some() {
            continue;
        }
        if psbt
            .spend_utxo(index)
            .map_err(|_| Error::PSBTError)?
            .script_pubkey
            .is_p2tr()
        {
            return Err(Error::OutOfSlice);
        }
        for (pubkey, signature) in &input.partial_sigs {
            let message = message(
                &mut finalized,
                index,
                &mut cache,
                signature.sighash_type.to_u32(),
            )?;
            secp.verify_ecdsa(&message, &signature.signature, &pubkey.inner)
                .map_err(|_| Error::PSBTError)?;
        }
        let spent = psbt
            .spend_utxo(index)
            .map_err(|_| Error::PSBTError)?
            .script_pubkey
            .clone();
        let descriptor = final_descriptor(&spent, input)?;
        let (witness, script_sig) = descriptor
            .get_satisfaction(input.partial_sigs.clone())
            .map_err(|_| Error::PSBTError)?;
        let input = &mut finalized.inputs[index];
        // BIP-174: only the utxos and the unknown fields stay in a finalized input
        let mut kept = Input {
            non_witness_utxo: input.non_witness_utxo.take(),
            witness_utxo: input.witness_utxo.take(),
            ..Default::default()
        };
        kept.unknown = core::mem::take(&mut input.unknown);
        kept.final_script_sig = (!script_sig.is_empty()).then_some(script_sig);
        kept.final_script_witness = (!witness.is_empty()).then_some(Witness::from_slice(&witness));
        *input = kept;
    }
    Ok(finalized)
}

/// The transaction of a PSBT once every input is final (`Psbt::extract_tx`).
pub fn extract(psbt: &Psbt) -> Result<Transaction, Error> {
    psbt.clone().extract_tx().map_err(|_| Error::PSBTError)
}

/// The transaction in the wire format the host gets back.
pub fn transaction_bytes(transaction: &Transaction) -> Vec<u8> {
    bitcoin::consensus::serialize(transaction)
}

#[cfg(test)]
mod tests {
    use super::*;
    use bitcoin::absolute::LockTime;
    use bitcoin::transaction::Version;
    use bitcoin::{Amount, OutPoint, PubkeyHash, Sequence, TxIn, TxOut, Txid};

    /// A PSBT with one P2PKH input funded by a made-up transaction (no coin exists).
    fn one_p2pkh_input(secret: &SecretKey, number: Option<u32>) -> Psbt {
        let key = PublicKey::new(secret.public_key(&Secp256k1::signing_only()));
        let spent = ScriptBuf::new_p2pkh(&PubkeyHash::hash(&key.inner.serialize()));
        let input = |txid, vout| TxIn {
            previous_output: OutPoint { txid, vout },
            script_sig: ScriptBuf::new(),
            sequence: Sequence::ENABLE_RBF_NO_LOCKTIME,
            witness: Witness::default(),
        };
        let output = |value| TxOut {
            value: Amount::from_sat(value),
            script_pubkey: spent.clone(),
        };
        let funding = Transaction {
            version: Version::TWO,
            lock_time: LockTime::ZERO,
            input: vec![input(Txid::all_zeros(), 0)],
            output: vec![output(10_000_000)],
        };
        let spend = Transaction {
            version: Version::TWO,
            lock_time: LockTime::ZERO,
            input: vec![input(funding.compute_txid(), 0)],
            output: vec![output(9_000_000)],
        };
        let mut psbt = Psbt::from_unsigned_tx(spend).expect("one input, one output");
        psbt.inputs[0].non_witness_utxo = Some(funding);
        psbt.inputs[0].sighash_type = number
            .map(|number| PsbtSighashType::from(sighash_type(number).expect("standard type")));
        psbt
    }

    /// The smallest case of ledger 1: one P2PKH input, signed, then finalized, for the
    /// six sighash types and for no type given (`SIGHASH_ALL`). The scriptSig is the
    /// signature with its sighash byte, then the key the script names.
    #[test]
    fn finalizes_one_p2pkh_input() {
        let secret = SecretKey::from_slice(&[0x07; 32]).expect("a key");
        let signer = Signer::from_secret(&secret).expect("signer");
        let key = PublicKey::new(secret.public_key(&Secp256k1::signing_only()));
        for number in [1, 2, 3, 0x81, 0x82, 0x83, 0] {
            let mut psbt = one_p2pkh_input(&secret, (number != 0).then_some(number));
            let signed = signer.sign(&mut psbt, None).expect("signed");
            assert_eq!(signed.len(), 1, "sighash type {number}");
            let finalized = finalize(&psbt).expect("finalized");
            let input = &finalized.inputs[0];
            let mut expected = vec![signed[0].signature.len() as u8];
            expected.extend_from_slice(&signed[0].signature);
            expected.extend_from_slice(&[0x21]);
            expected.extend_from_slice(&key.inner.serialize());
            assert_eq!(
                input
                    .final_script_sig
                    .as_ref()
                    .expect("scriptSig")
                    .as_bytes(),
                expected.as_slice(),
                "sighash type {number}"
            );
            assert!(input.final_script_witness.is_none());
            assert_eq!(input.non_witness_utxo, psbt.inputs[0].non_witness_utxo);
            assert!(input.partial_sigs.is_empty());
            let transaction = extract(&finalized).expect("transaction");
            assert_eq!(
                transaction.input[0].script_sig.as_bytes(),
                expected.as_slice()
            );
        }
    }

    /// The key of a signer is wiped when the signer is dropped, whichever way it goes
    /// out of scope; a copy taken before it still signs.
    #[test]
    fn a_dropped_signer_leaves_no_secret_behind() {
        let root = HdKey::from_seed(&[0x07; 64]).expect("root");
        let signer = Signer::new(&root).expect("signer");
        let before = signer.secret.secret_bytes();
        let mut slot = core::mem::MaybeUninit::<Signer>::uninit();
        let at = slot.as_mut_ptr();
        // SAFETY: `at` is valid for one `Signer`, written here and dropped in place.
        let copy = unsafe {
            at.write(signer);
            let copy = core::ptr::read(at);
            core::ptr::drop_in_place(at);
            let after = core::ptr::read_volatile(&(*at).secret).secret_bytes();
            assert_ne!(after, before, "the secret was not wiped");
            copy
        };
        let mut psbt = one_p2pkh_input(&root.secret_key().expect("the key of the root"), None);
        assert_eq!(copy.sign(&mut psbt, None).expect("signed").len(), 1);
    }

    fn key_source(
        fingerprint: [u8; 4],
        path: &[u32],
    ) -> (bitcoin::bip32::Fingerprint, bitcoin::bip32::DerivationPath) {
        (
            bitcoin::bip32::Fingerprint::from(fingerprint),
            path.iter().map(|&step| ChildNumber::from(step)).collect(),
        )
    }

    fn funded_psbt(spent: ScriptBuf, value: u64, with_witness_utxo: bool) -> Psbt {
        let tx_in = |txid, vout| TxIn {
            previous_output: OutPoint { txid, vout },
            script_sig: ScriptBuf::new(),
            sequence: Sequence::ENABLE_RBF_NO_LOCKTIME,
            witness: Witness::default(),
        };
        let tx_out = |sat, script| TxOut {
            value: Amount::from_sat(sat),
            script_pubkey: script,
        };
        let funding = Transaction {
            version: Version::TWO,
            lock_time: LockTime::ZERO,
            input: vec![tx_in(Txid::all_zeros(), 0)],
            output: vec![tx_out(value, spent.clone())],
        };
        let spend = Transaction {
            version: Version::TWO,
            lock_time: LockTime::ZERO,
            input: vec![tx_in(funding.compute_txid(), 0)],
            output: vec![tx_out(value - 1_000, spent.clone())],
        };
        let mut psbt = Psbt::from_unsigned_tx(spend).expect("psbt");
        psbt.inputs[0].non_witness_utxo = Some(funding);
        if with_witness_utxo {
            psbt.inputs[0].witness_utxo = Some(tx_out(value, spent));
        }
        psbt
    }

    /// The PSBT without its input and output maps: its global map.
    fn the_global_map(psbt: &Psbt) -> Psbt {
        let mut global = psbt.clone();
        global.inputs.clear();
        global.outputs.clear();
        global
    }

    /// The transaction a PSBT finalizes to, in the wire format.
    fn final_bytes(psbt: &Psbt) -> Vec<u8> {
        transaction_bytes(&extract(&finalize(psbt).expect("final")).expect("tx"))
    }

    /// The form of the transaction of the proof: a Segwit input whose request holds a
    /// non-witness UTXO, a witness UTXO, a derivation, a proprietary and an unknown key, in
    /// a PSBT with an xpub, an unknown key of the global map and an output map. The answer
    /// holds the witness UTXO, the signature and the sighash type, the global map that came
    /// and no output map, and it finalizes to the transaction the request does.
    #[test]
    fn strip_for_response_segwit_keeps_the_witness_utxo_and_the_signature() {
        let root = HdKey::from_seed(&[0x11; 64]).expect("root");
        let signer = Signer::new(&root).expect("signer");
        let fp = root.my_fingerprint().expect("fp");
        let path = [84 + HARDENED, 1 + HARDENED, HARDENED, 0, 0];
        let child = root.derive(&path).expect("child");
        let pubkey = child.public_key().expect("pubkey");
        let spent = network::p2wpkh(&pubkey);

        let mut psbt = funded_psbt(spent.clone(), 100_000, true);
        let xpub = bitcoin::bip32::Xpub::from_str(
            &root
                .to_public()
                .expect("xpub")
                .to_base58(None)
                .expect("b58"),
        )
        .expect("decode xpub");
        psbt.xpub.insert(xpub, key_source(fp, &[]));
        psbt.unknown.insert(
            bitcoin::psbt::raw::Key {
                type_value: 0x07,
                key: b"g".to_vec(),
            },
            b"global".to_vec(),
        );
        psbt.inputs[0].sighash_type = Some(PsbtSighashType::from(SIGHASH_ALL));
        psbt.inputs[0]
            .bip32_derivation
            .insert(pubkey.inner, key_source(fp, &path));
        psbt.inputs[0].proprietary.insert(
            bitcoin::psbt::raw::ProprietaryKey {
                prefix: b"test".to_vec(),
                subtype: 1,
                key: b"k".to_vec(),
            },
            b"v".to_vec(),
        );
        psbt.inputs[0].unknown.insert(
            bitcoin::psbt::raw::Key {
                type_value: 0xfe,
                key: b"u".to_vec(),
            },
            b"val".to_vec(),
        );
        psbt.outputs[0]
            .bip32_derivation
            .insert(pubkey.inner, key_source(fp, &path));
        psbt.outputs[0].redeem_script = Some(spent.clone());
        psbt.outputs[0].witness_script = Some(spent.clone());
        psbt.outputs[0].unknown.insert(
            bitcoin::psbt::raw::Key {
                type_value: 0xfe,
                key: b"o".to_vec(),
            },
            b"out".to_vec(),
        );

        assert_eq!(signer.sign(&mut psbt, None).expect("signed").len(), 1);
        let signed = psbt.clone();

        strip_for_response(&mut psbt);

        assert_eq!(the_global_map(&psbt), the_global_map(&signed));
        assert_eq!(psbt.outputs[0], Output::default());
        assert_eq!(
            psbt.inputs[0],
            Input {
                witness_utxo: Some(TxOut {
                    value: Amount::from_sat(100_000),
                    script_pubkey: spent,
                }),
                partial_sigs: signed.inputs[0].partial_sigs.clone(),
                sighash_type: Some(PsbtSighashType::from(SIGHASH_ALL)),
                ..Input::default()
            }
        );
        let roundtripped = decode(&encode(&psbt)).expect("decode");
        assert_eq!(final_bytes(&roundtripped), final_bytes(&signed));
    }

    /// A legacy input is answered with its signature alone: the legacy's view keeps no
    /// non-witness UTXO either. The answer is not final on its own; the host adds the
    /// signature to its own PSBT, as the legacy's client does (`hwidevice.py`, `sign_tx`),
    /// and that PSBT finalizes to the transaction the signed request does.
    #[test]
    fn strip_for_response_legacy_p2pkh_answers_the_signature_alone() {
        let root = HdKey::from_seed(&[0x22; 64]).expect("root");
        let signer = Signer::new(&root).expect("signer");
        let fp = root.my_fingerprint().expect("fp");
        let path = [44 + HARDENED, 1 + HARDENED, HARDENED, 0, 0];
        let pubkey = root
            .derive(&path)
            .expect("child")
            .public_key()
            .expect("pubkey");
        let spent = ScriptBuf::new_p2pkh(&PubkeyHash::hash(&pubkey.inner.serialize()));

        let mut request = funded_psbt(spent, 100_000, false);
        request.inputs[0]
            .bip32_derivation
            .insert(pubkey.inner, key_source(fp, &path));
        request.outputs[0]
            .bip32_derivation
            .insert(pubkey.inner, key_source(fp, &path));
        let mut psbt = request.clone();

        assert_eq!(signer.sign(&mut psbt, None).expect("signed").len(), 1);
        let signed = psbt.clone();

        strip_for_response(&mut psbt);

        assert_eq!(the_global_map(&psbt), the_global_map(&signed));
        assert_eq!(psbt.outputs[0], Output::default());
        assert_eq!(
            psbt.inputs[0],
            Input {
                partial_sigs: signed.inputs[0].partial_sigs.clone(),
                ..Input::default()
            }
        );
        assert!(
            finalize(&psbt).is_err(),
            "no utxo is left to finalize the input with"
        );

        let answer = decode(&encode(&psbt)).expect("decode");
        request.inputs[0].partial_sigs = answer.inputs[0].partial_sigs.clone();
        assert_eq!(final_bytes(&request), final_bytes(&signed));
    }

    /// A nested Segwit input (P2SH-P2WPKH): the answer keeps the witness UTXO, the redeem
    /// script and the signature, and finalizes to the transaction the request does.
    #[test]
    fn strip_for_response_p2sh_p2wpkh_keeps_the_redeem_script() {
        let root = HdKey::from_seed(&[0x33; 64]).expect("root");
        let signer = Signer::new(&root).expect("signer");
        let fp = root.my_fingerprint().expect("fp");
        let path = [49 + HARDENED, 1 + HARDENED, HARDENED, 0, 0];
        let pubkey = root
            .derive(&path)
            .expect("child")
            .public_key()
            .expect("pubkey");
        let redeem = network::p2wpkh(&pubkey);
        let spent = network::p2sh(&redeem);

        let mut psbt = funded_psbt(spent.clone(), 100_000, true);
        psbt.inputs[0].redeem_script = Some(redeem.clone());
        psbt.inputs[0]
            .bip32_derivation
            .insert(pubkey.inner, key_source(fp, &path));

        assert_eq!(signer.sign(&mut psbt, None).expect("signed").len(), 1);
        let signed = psbt.clone();

        strip_for_response(&mut psbt);

        assert_eq!(the_global_map(&psbt), the_global_map(&signed));
        assert_eq!(psbt.outputs[0], Output::default());
        assert_eq!(
            psbt.inputs[0],
            Input {
                witness_utxo: Some(TxOut {
                    value: Amount::from_sat(100_000),
                    script_pubkey: spent,
                }),
                partial_sigs: signed.inputs[0].partial_sigs.clone(),
                redeem_script: Some(redeem),
                ..Input::default()
            }
        );
        let roundtripped = decode(&encode(&psbt)).expect("decode");
        assert_eq!(final_bytes(&roundtripped), final_bytes(&signed));
    }

    /// A multisig input (P2WSH, 2 of 2): the PSBT of the second signer already holds the
    /// signature of the first, and the answer keeps both, with the witness UTXO and the
    /// witness script, and finalizes to the transaction the request does.
    #[test]
    fn strip_for_response_p2wsh_multisig_keeps_the_witness_script_and_both_signatures() {
        let root1 = HdKey::from_seed(&[0x44; 64]).expect("root1");
        let root2 = HdKey::from_seed(&[0x55; 64]).expect("root2");
        let path = [48 + HARDENED, 1 + HARDENED, HARDENED, 2 + HARDENED, 0, 0];
        let pk1 = root1.derive(&path).expect("c1").public_key().expect("pk1");
        let pk2 = root2.derive(&path).expect("c2").public_key().expect("pk2");
        let fp1 = root1.my_fingerprint().expect("fp1");
        let fp2 = root2.my_fingerprint().expect("fp2");

        let mut witness_bytes = Vec::new();
        witness_bytes.push(0x52);
        witness_bytes.push(33);
        witness_bytes.extend_from_slice(&pk1.inner.serialize());
        witness_bytes.push(33);
        witness_bytes.extend_from_slice(&pk2.inner.serialize());
        witness_bytes.push(0x52);
        witness_bytes.push(0xae);
        let witness_script = ScriptBuf::from_bytes(witness_bytes);
        let spent = network::p2wsh(&witness_script);

        let mut psbt = funded_psbt(spent.clone(), 100_000, true);
        psbt.inputs[0].witness_script = Some(witness_script.clone());
        psbt.inputs[0]
            .bip32_derivation
            .insert(pk1.inner, key_source(fp1, &path));
        psbt.inputs[0]
            .bip32_derivation
            .insert(pk2.inner, key_source(fp2, &path));

        assert_eq!(
            Signer::new(&root1)
                .expect("s1")
                .sign(&mut psbt, None)
                .expect("sign1")
                .len(),
            1
        );
        assert_eq!(
            Signer::new(&root2)
                .expect("s2")
                .sign(&mut psbt, None)
                .expect("sign2")
                .len(),
            1
        );
        let signed = psbt.clone();

        strip_for_response(&mut psbt);

        assert_eq!(the_global_map(&psbt), the_global_map(&signed));
        assert_eq!(psbt.outputs[0], Output::default());
        assert_eq!(
            psbt.inputs[0],
            Input {
                witness_utxo: Some(TxOut {
                    value: Amount::from_sat(100_000),
                    script_pubkey: spent,
                }),
                partial_sigs: signed.inputs[0].partial_sigs.clone(),
                witness_script: Some(witness_script),
                ..Input::default()
            }
        );
        let roundtripped = decode(&encode(&psbt)).expect("decode");
        assert_eq!(final_bytes(&roundtripped), final_bytes(&signed));
    }
}
