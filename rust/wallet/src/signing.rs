//! The authorization to sign. Nothing stands between the host's PSBT and the signing
//! key: `Signer` signs every input whose derivation names the root, whatever the
//! transaction does with the coins. This module is the step a device owes its user: the
//! request is read against the wallet's descriptor and limits, the user is shown what it
//! spends and where it goes, and only then does an `Authorization` exist, bound to the
//! exact bytes that were read. It is spent once, on signing.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use bitcoin::absolute::LockTime;
use bitcoin::bip32::{ChildNumber, DerivationPath, Fingerprint};
use bitcoin::hashes::{sha256, Hash};
use bitcoin::psbt::Psbt;
use bitcoin::secp256k1;
use bitcoin::secp256k1::{Secp256k1, Signing, Verification};
use bitcoin::{Amount, Script, Sequence, TxOut};
use core::fmt;

use crate::{
    descriptor::{Derived, Descriptor},
    error::Error,
    network::{self, Network},
    path::HARDENED,
    psbt::{self, Signed, Signer},
};

/// What a request may do. Built from the wallet, then narrowed by the user's limits.
#[derive(Clone)]
pub struct Policy<'a> {
    /// The wallet whose inputs are signed.
    pub descriptor: &'a Descriptor,
    /// The network its addresses are shown on.
    pub network: Network,
    /// The largest fee a request may carry.
    pub max_fee: Option<Amount>,
    /// The largest fee rate a request may have, in satoshi per virtual byte.
    pub max_fee_rate: Option<u64>,
    /// Whether inputs of other wallets are accepted, for a request that needs this
    /// wallet's signatures next to theirs.
    pub allow_foreign_inputs: bool,
    /// Whether an input may name a sighash type other than `SIGHASH_ALL`.
    pub allow_unusual_sighash: bool,
    /// How many unused addresses in a row are looked at to recognise a change output
    /// that carries no derivation (the gap limit of BIP-44).
    pub gap_limit: u32,
}

impl fmt::Debug for Policy<'_> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("Policy")
            .field("descriptor", &self.descriptor.to_string())
            .field("network", &self.network)
            .field("max_fee", &self.max_fee)
            .field("max_fee_rate", &self.max_fee_rate)
            .field("allow_foreign_inputs", &self.allow_foreign_inputs)
            .field("allow_unusual_sighash", &self.allow_unusual_sighash)
            .field("gap_limit", &self.gap_limit)
            .finish()
    }
}

impl<'a> Policy<'a> {
    /// The policy of a wallet that signs nothing foreign and nothing unusual.
    pub fn new(descriptor: &'a Descriptor, network: Network) -> Self {
        Policy {
            descriptor,
            network,
            max_fee: None,
            max_fee_rate: None,
            allow_foreign_inputs: false,
            allow_unusual_sighash: false,
            gap_limit: 100,
        }
    }
}

/// How much a finding of the policy matters.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Severity {
    /// The request is not signed.
    Deny,
    /// The request is signed, but the user should know.
    Warn,
    /// Nothing to decide.
    Info,
}

/// One thing the policy found in a request.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Finding {
    /// What the finding costs the request.
    pub severity: Severity,
    /// A stable name, for a host that shows or logs it.
    pub code: &'static str,
    /// What was found, in words.
    pub detail: String,
}

/// How an output relates to the wallet.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Destination {
    /// Change the PSBT names a derivation for, and the wallet confirms the script.
    VerifiedChange,
    /// An output with no derivation whose script is one of the next addresses.
    ChangeByScan,
    /// An address of another wallet.
    External,
    /// Unspendable data.
    OpReturn,
}

/// One output of the request.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Payment {
    /// How the output relates to the wallet.
    pub destination: Destination,
    /// The address paid, when the script has one.
    pub address: Option<String>,
    /// What it pays.
    pub amount: Amount,
}

/// What the request does, for the user to review before anything is signed.
#[derive(Clone, Debug)]
pub struct Summary {
    /// The value of the inputs.
    pub spending: Amount,
    /// What the inputs spend beyond the outputs.
    pub fee: Amount,
    /// The fee over the size of the transaction once signed, in satoshi per virtual
    /// byte, rounded up.
    pub fee_rate: Option<u64>,
    /// What goes back to the wallet.
    pub change: Amount,
    /// The outputs.
    pub payments: Vec<Payment>,
    /// The inputs this wallet signs.
    pub ours: usize,
    /// Everything the policy found.
    pub findings: Vec<Finding>,
}

impl Summary {
    /// The first finding that stops the request, when there is one.
    pub fn denied(&self) -> Option<&Finding> {
        self.findings
            .iter()
            .find(|finding| finding.severity == Severity::Deny)
    }
}

impl fmt::Display for Summary {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            f,
            "spend {} sat, fee {} sat",
            self.spending.to_sat(),
            self.fee.to_sat()
        )?;
        if let Some(rate) = self.fee_rate {
            write!(f, " ({rate} sat/vB)")?;
        }
        write!(f, ", change {} sat", self.change.to_sat())?;
        for payment in &self.payments {
            if payment.destination == Destination::VerifiedChange
                || payment.destination == Destination::ChangeByScan
            {
                continue;
            }
            write!(
                f,
                "\n{} {} sat",
                payment.address.as_deref().unwrap_or("op_return"),
                payment.amount.to_sat()
            )?;
        }
        for finding in self
            .findings
            .iter()
            .filter(|finding| finding.severity != Severity::Info)
        {
            write!(f, "\n{:?}: {}", finding.severity, finding.detail)?;
        }
        Ok(())
    }
}

/// A request that was read and checked. Nothing was signed yet.
#[derive(Clone, Debug)]
pub struct Request {
    psbt: Psbt,
    digest: [u8; 32],
    summary: Summary,
    ours: Vec<usize>,
}

/// Why a request stops: the finding that denied it, with everything that was read.
#[derive(Clone, Debug)]
pub struct Denied {
    /// The first finding with `Deny`.
    pub finding: Finding,
    /// The rest of what was read.
    pub summary: Summary,
}

impl fmt::Display for Denied {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}: {}", self.finding.code, self.finding.detail)
    }
}

impl Request {
    /// Reads the bytes the host sent and checks them against the policy. A PSBT that
    /// cannot be read is an error; a request the policy denies is a request with a
    /// `Deny` finding in its summary.
    pub fn parse(bytes: &[u8], policy: &Policy<'_>) -> Result<Self, Error> {
        let psbt = Psbt::deserialize(bytes).map_err(|_| Error::PSBTError)?;
        let mut summary = Summary {
            spending: Amount::ZERO,
            fee: Amount::ZERO,
            fee_rate: None,
            change: Amount::ZERO,
            payments: Vec::new(),
            ours: 0,
            findings: Vec::new(),
        };
        let descriptor = policy.descriptor;
        let mut push = |severity: Severity, code: &'static str, detail: String| {
            summary.findings.push(Finding {
                severity,
                code,
                detail,
            });
        };
        let mut ours = Vec::new();
        let mut non_witness: u64 = 10;
        let mut witness: u64 = 0;
        let mut spending: u64 = 0;
        let mut unknown_fee = false;

        for (index, input) in psbt.inputs.iter().enumerate() {
            non_witness += 41;
            let Some(spent) = spent_output(&psbt, index) else {
                unknown_fee = true;
                push(
                    Severity::Deny,
                    "no-utxo",
                    format!("input {index}: the PSBT does not say what it spends"),
                );
                continue;
            };
            let spent_script = spent.script_pubkey.as_script();
            spending += spent.value.to_sat();
            if spent_script.is_p2tr() {
                push(
                    Severity::Deny,
                    "taproot",
                    format!("input {index}: taproot is outside what this wallet signs"),
                );
            }
            let redeem = input.redeem_script.as_deref();
            let witness_script = input.witness_script.as_deref();
            let (bytes, weight) = input_bytes(spent_script, redeem, witness_script);
            non_witness += bytes;
            witness += weight;

            let mut claimed = false;
            let mut matches = false;
            for (pubkey, (fingerprint, derivation)) in &input.bip32_derivation {
                let Some((at, branch)) = wallet_derivation(descriptor, fingerprint, derivation)
                else {
                    continue;
                };
                claimed = true;
                let derived = descriptor.derive(at, branch)?;
                let signed = signed_script(&derived);
                let same = derived.script_pubkey.as_script() == spent_script
                    && redeem.is_none_or(|script| Some(script) == derived.redeem_script.as_deref())
                    && witness_script
                        .is_none_or(|script| Some(script) == derived.witness_script.as_deref());
                if !same {
                    push(
                        Severity::Deny,
                        "script-mismatch",
                        format!("input {index}: its derivation is the wallet's, its script is not"),
                    );
                }
                if !names(signed, pubkey) {
                    push(
                        Severity::Deny,
                        "key-mismatch",
                        format!("input {index}: the key of its derivation is not the one the wallet derives there"),
                    );
                }
                matches |= same && names(signed, pubkey);
            }
            if matches {
                ours.push(index);
            } else if !claimed {
                let severity = if policy.allow_foreign_inputs {
                    Severity::Warn
                } else {
                    Severity::Deny
                };
                push(
                    severity,
                    "foreign-input",
                    format!("input {index}: not this wallet's"),
                );
            }
            if let Some(found) = input.sighash_type {
                if found.to_u32() != psbt::SIGHASH_ALL.to_u32() && found.to_u32() != 0 {
                    let severity = if policy.allow_unusual_sighash {
                        Severity::Warn
                    } else {
                        Severity::Deny
                    };
                    push(
                        severity,
                        "sighash",
                        format!("input {index}: sighash type {}", found.to_u32()),
                    );
                }
            }
            if psbt.unsigned_tx.input[index].sequence < Sequence::ENABLE_RBF_NO_LOCKTIME {
                push(
                    Severity::Warn,
                    "replaceable",
                    format!("input {index} can be replaced (BIP-125)"),
                );
            }
        }
        if ours.is_empty() {
            push(
                Severity::Deny,
                "nothing-to-sign",
                String::from("no input is this wallet's"),
            );
        }

        for (index, (input, output)) in psbt
            .outputs
            .iter()
            .zip(&psbt.unsigned_tx.output)
            .enumerate()
        {
            let script = output.script_pubkey.as_script();
            non_witness += 8 + varint(script.len()) + script.len() as u64;
            let amount = output.value;
            if script.is_op_return() {
                push(
                    Severity::Warn,
                    "op-return",
                    format!("output {index}: unspendable data, {} sat", amount.to_sat()),
                );
                summary.payments.push(Payment {
                    destination: Destination::OpReturn,
                    address: None,
                    amount,
                });
                continue;
            }
            let mut claim = None;
            for (fingerprint, derivation) in input.bip32_derivation.values() {
                if let Some((at, branch)) = wallet_derivation(descriptor, fingerprint, derivation) {
                    claim = Some((at, branch));
                    break;
                }
            }
            let destination = match claim {
                Some((at, branch)) => {
                    let derived = descriptor.derive(at, branch)?;
                    if derived.script_pubkey == output.script_pubkey {
                        Destination::VerifiedChange
                    } else {
                        push(
                            Severity::Deny,
                            "false-change",
                            format!("output {index}: claims a derivation of the wallet, pays another script"),
                        );
                        Destination::External
                    }
                }
                None => {
                    let mut found = false;
                    'branches: for branch in 0..descriptor.num_branches() {
                        for at in 0..policy.gap_limit {
                            if descriptor.derive(at, branch as u32)?.script_pubkey
                                == output.script_pubkey
                            {
                                found = true;
                                break 'branches;
                            }
                        }
                    }
                    if found {
                        Destination::ChangeByScan
                    } else {
                        Destination::External
                    }
                }
            };
            if destination != Destination::External {
                summary.change += amount;
            }
            summary.payments.push(Payment {
                destination,
                address: policy
                    .network
                    .address(script)
                    .ok()
                    .map(|address| address.to_string()),
                amount,
            });
        }

        if !unknown_fee {
            if let Ok(fee) = psbt.fee() {
                summary.fee = fee;
                if let Some(max_fee) = policy.max_fee {
                    if fee > max_fee {
                        push(
                            Severity::Deny,
                            "fee-limit",
                            format!(
                                "fee {} sat over the limit of {} sat",
                                fee.to_sat(),
                                max_fee.to_sat()
                            ),
                        );
                    }
                }
                if witness > 0 {
                    witness += 2;
                }
                let vsize = (4 * non_witness + witness).div_ceil(4);
                let rate = fee.to_sat().div_ceil(vsize);
                summary.fee_rate = Some(rate);
                if let Some(max_rate) = policy.max_fee_rate {
                    if rate > max_rate {
                        push(
                            Severity::Deny,
                            "fee-rate-limit",
                            format!("fee rate {rate} sat/vB over the limit of {max_rate}"),
                        );
                    }
                }
            } else {
                push(
                    Severity::Deny,
                    "negative-fee",
                    String::from("the outputs spend more than the inputs"),
                );
            }
        }
        summary.spending = Amount::from_sat(spending);
        summary.ours = ours.len();
        if psbt.unsigned_tx.lock_time != LockTime::ZERO {
            push(
                Severity::Info,
                "locktime",
                format!("locked until {}", psbt.unsigned_tx.lock_time),
            );
        }
        Ok(Request {
            digest: sha256::Hash::hash(bytes).to_byte_array(),
            psbt,
            summary,
            ours,
        })
    }

    /// The digest of the exact bytes that were read.
    pub fn digest(&self) -> [u8; 32] {
        self.digest
    }

    /// What the request does.
    pub fn summary(&self) -> &Summary {
        &self.summary
    }

    /// The PSBT as it was read.
    pub fn psbt(&self) -> &Psbt {
        &self.psbt
    }

    /// Whether the request passed the policy.
    pub fn allowed(&self) -> bool {
        self.summary.denied().is_none()
    }

    /// Turns a request the policy allows into the authorization to sign it, bound to
    /// the bytes that were read. A denied request gives the finding that denied it.
    // The error carries the summary, 144 bytes on the stack of a device: cheaper than
    // an allocation for something that must be shown either way.
    #[allow(clippy::result_large_err)]
    pub fn authorize(self) -> Result<Authorization, Denied> {
        match self.summary.denied() {
            Some(finding) => Err(Denied {
                finding: finding.clone(),
                summary: self.summary,
            }),
            None => Ok(Authorization { request: self }),
        }
    }
}

/// The right to sign one request, once. It cannot be copied: signing consumes it.
#[derive(Debug)]
pub struct Authorization {
    request: Request,
}

impl Authorization {
    /// The digest of the bytes that were read and checked.
    pub fn digest(&self) -> [u8; 32] {
        self.request.digest
    }

    /// What the request does.
    pub fn summary(&self) -> &Summary {
        &self.request.summary
    }

    /// Whether `bytes` are the bytes that were read: SHA-256 of them is the digest.
    pub fn signs(&self, bytes: &[u8]) -> bool {
        sha256::Hash::hash(bytes).to_byte_array() == self.request.digest
    }

    /// Signs the inputs of this wallet and nothing else, then returns the PSBT with
    /// its signatures. `AppError` when an input of the wallet did not get a signature.
    pub fn sign<C: Signing + Verification>(
        self,
        signer: &Signer,
        secp: &Secp256k1<C>,
    ) -> Result<SignedTransaction, Error> {
        let mut psbt = self.request.psbt;
        let mut signatures = Vec::new();
        // The policy has read the sighash types: every input signs with its own.
        for &index in &self.request.ours {
            signatures.extend(signer.sign_input_with(secp, &mut psbt, index, None)?);
        }
        if self
            .request
            .ours
            .iter()
            .any(|&index| psbt.inputs[index].partial_sigs.is_empty())
        {
            return Err(Error::AppError);
        }
        Ok(SignedTransaction {
            psbt,
            signatures,
            digest: self.request.digest,
        })
    }

    /// Gives the authorization up. Nothing is signed.
    pub fn cancel(self) {}
}

/// A PSBT with the signatures of this wallet, and the digest of the request it answers.
#[derive(Clone, Debug)]
pub struct SignedTransaction {
    /// The PSBT as it was read, with a signature on every input of the wallet.
    pub psbt: Psbt,
    /// The signatures, as `Signer::sign` lists them.
    pub signatures: Vec<Signed>,
    /// The digest of the bytes the host sent.
    pub digest: [u8; 32],
}

/// The output an input spends, as the PSBT names it.
fn spent_output(psbt: &Psbt, index: usize) -> Option<TxOut> {
    let input = psbt.inputs.get(index)?;
    if let Some(witness) = &input.witness_utxo {
        return Some(witness.clone());
    }
    let vout = psbt.unsigned_tx.input.get(index)?.previous_output.vout as usize;
    input.non_witness_utxo.as_ref()?.output.get(vout).cloned()
}

/// The index and branch a derivation names in the descriptor, `None` for one of
/// another wallet.
fn wallet_derivation(
    descriptor: &Descriptor,
    fingerprint: &Fingerprint,
    derivation: &DerivationPath,
) -> Option<(u32, u32)> {
    let path: Vec<u32> = derivation
        .into_iter()
        .map(|step| match step {
            ChildNumber::Normal { index } => *index,
            ChildNumber::Hardened { index } => *index + HARDENED,
        })
        .collect();
    descriptor.check_derivation(*fingerprint.as_bytes(), &path)
}

/// The script the wallet's key signs for a derived output: the witness script, else
/// the redeem script, else the output script.
fn signed_script(derived: &Derived) -> &Script {
    derived
        .witness_script
        .as_deref()
        .or(derived.redeem_script.as_deref())
        .unwrap_or_else(|| derived.script_pubkey.as_script())
}

/// Whether a script names a public key: as a compressed key, or by its hash.
fn names(script: &Script, pubkey: &secp256k1::PublicKey) -> bool {
    let key = pubkey.serialize();
    let bytes = script.as_bytes();
    bytes.windows(33).any(|window| window == key)
        || bytes
            .windows(20)
            .any(|window| window == network::hash160(&key))
}

/// The length prefix of a script of `len` bytes.
fn varint(len: usize) -> u64 {
    match len {
        0..=0xfc => 1,
        0xfd..=0xffff => 3,
        _ => 5,
    }
}

/// The signatures a multisig script asks for: its first opcode, one for any other script.
fn signatures(script: &Script) -> u64 {
    match script.as_bytes().first() {
        Some(opcode @ 0x51..=0x60) => u64::from(opcode - 0x50),
        _ => 1,
    }
}

/// The bytes an input adds to the transaction once signed: those outside the witness,
/// and those in it. A signature counts as 73 bytes (DER with its sighash byte and the
/// push), a compressed key as 34.
fn input_bytes(
    spent: &Script,
    redeem: Option<&Script>,
    witness_script: Option<&Script>,
) -> (u64, u64) {
    let script = |bytes: u64| varint(bytes as usize) + bytes;
    if spent.is_p2sh() {
        return match redeem {
            Some(redeem) if redeem.is_p2wsh() => {
                let witness = witness_script.unwrap_or(redeem);
                (
                    script(redeem.len() as u64),
                    2 + 73 * signatures(witness) + script(witness.len() as u64),
                )
            }
            Some(redeem) if redeem.is_witness_program() => (script(redeem.len() as u64), 108),
            Some(redeem) => (1 + 73 * signatures(redeem) + script(redeem.len() as u64), 0),
            None => (0, 0),
        };
    }
    if spent.is_p2wpkh() {
        return (0, 108);
    }
    if spent.is_p2wsh() {
        let witness = witness_script.unwrap_or(spent);
        return (
            0,
            2 + 73 * signatures(witness) + script(witness.len() as u64),
        );
    }
    if spent.is_p2pkh() {
        return (107, 0);
    }
    if spent.is_p2pk() {
        return (74, 0);
    }
    (0, 0)
}

#[cfg(test)]
mod tests;
