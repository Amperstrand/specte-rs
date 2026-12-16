//! The authorization to sign. Nothing stands between the host's PSBT and the signing
//! key: `Signer` signs every input whose derivation names the root, whatever the
//! transaction does with the coins. This module is the step a device owes its user: the
//! request is read against the wallet's descriptor and limits, the user is shown what it
//! spends and where it goes, and only then does an `Authorization` exist, bound to the
//! exact bytes that were read. It is spent once, on signing.
//!
//! A request is denied, and nothing is signed, when an input is not the wallet's (unless
//! the policy allows foreign inputs), when a derivation names a key of the wallet's seed
//! that the descriptor does not place, when the script or the key a derivation names is
//! not the one the wallet derives there, when an input is already finalized, when an
//! input cannot be read as what it spends (it carries no utxo, or a `non_witness_utxo`
//! that is not the transaction it names, or two utxos that disagree, or a `witness_utxo`
//! on an input that is not SegWit: [`psbt::spent`]), when the fee or its rate is over a
//! limit, when an output claims to be change and pays another script, when an amount
//! does not add up, or when nothing of the wallet is there to sign. Taproot is outside
//! what the crate signs.
//!
//! An input is the wallet's when one of its derivations names a place of the descriptor. A
//! descriptor of bare keys, without an origin and without a path, has no such place: none of
//! its inputs is recognised, and every request for it is denied with `nothing-to-sign`.

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use bitcoin::absolute::LockTime;
use bitcoin::bip32::{ChildNumber, DerivationPath, Fingerprint};
use bitcoin::hashes::{sha256, Hash};
use bitcoin::psbt::Psbt;
use bitcoin::secp256k1;
use bitcoin::secp256k1::{Secp256k1, Signing, Verification};
use bitcoin::{Amount, Script, ScriptBuf, Sequence};
use core::fmt;

use crate::{
    descriptor::{Derived, Descriptor},
    error::Error,
    network::{self, Network},
    path::HARDENED,
    psbt::{self, HashSigner, Signed, Signer},
};

/// What a request may do. Built from the wallet, then narrowed by the user's limits.
#[derive(Clone)]
pub struct Policy<'a> {
    /// The wallet whose inputs are signed.
    pub descriptor: &'a Descriptor,
    /// The network its addresses are shown on. Not checked against the descriptor: its keys
    /// carry their own version bytes, and a policy of another network shows the addresses
    /// wrongly while the scripts stay the wallet's.
    pub network: Network,
    /// The largest fee a request may carry.
    pub max_fee: Option<Amount>,
    /// The largest fee rate a request may have, in satoshi per virtual byte.
    pub max_fee_rate: Option<u64>,
    /// Whether inputs of other wallets are accepted, for a request that needs this
    /// wallet's signatures next to theirs.
    pub allow_foreign_inputs: bool,
    /// The other wallets of the device, all from the seed of this wallet. An input that
    /// names the seed at a place one of them puts its keys is theirs: a warning, counted
    /// for the fee, and not signed here. Without the list such an input is denied, since
    /// the signer would sign with a key the descriptor does not place.
    pub other_wallets: &'a [&'a Descriptor],
    /// Whether an input of the wallet may name `SIGHASH_NONE`, `SIGHASH_SINGLE`, or one
    /// of the three with `ANYONECANPAY` added. Any other type is denied: the crate
    /// cannot sign it.
    pub allow_unusual_sighash: bool,
    /// Whether, where the unusual types are refused, an input of the wallet that carries
    /// one is left unsigned instead of stopping the request: the user chose to sign only
    /// with the default type. It warns and does nothing where [`Self::allow_unusual_sighash`]
    /// is set, and a type the crate cannot sign still stops the request.
    pub skip_unusual_sighash: bool,
    /// How many addresses of the change branch (the last branch of the descriptor) are
    /// looked at to recognise a change output that carries no derivation (the gap limit
    /// of BIP-44).
    pub gap_limit: u32,
}

impl fmt::Debug for Policy<'_> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        // Not the descriptor: it may carry a private key.
        f.debug_struct("Policy")
            .field("form", &self.descriptor.kind())
            .field("keys", &self.descriptor.keys().len())
            .field("network", &self.network)
            .field("max_fee", &self.max_fee)
            .field("max_fee_rate", &self.max_fee_rate)
            .field("allow_foreign_inputs", &self.allow_foreign_inputs)
            .field("other_wallets", &self.other_wallets.len())
            .field("allow_unusual_sighash", &self.allow_unusual_sighash)
            .field("skip_unusual_sighash", &self.skip_unusual_sighash)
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
            other_wallets: &[],
            allow_unusual_sighash: false,
            skip_unusual_sighash: false,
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
    /// An output with no derivation whose script is one of the first `gap_limit`
    /// addresses of the change branch.
    ChangeByScan,
    /// An address of another wallet, or of this one outside its change branch.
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
    /// The script paid.
    pub script: ScriptBuf,
    /// What it pays.
    pub amount: Amount,
}

/// What the request does, for the user to review before anything is signed.
#[derive(Clone, Debug)]
pub struct Summary {
    /// The value of the inputs of the wallet.
    pub spending: Amount,
    /// The value of the inputs of other wallets, when the policy allows them.
    pub theirs: Amount,
    /// What the inputs spend beyond the outputs.
    pub fee: Amount,
    /// The fee over the estimated size of the transaction once signed, in satoshi per
    /// virtual byte, rounded up. An estimate: the constants are in this file.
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
        write!(f, "spend {} sat", self.spending.to_sat())?;
        if self.theirs != Amount::ZERO {
            write!(f, " and {} sat of other wallets", self.theirs.to_sat())?;
        }
        write!(f, ", fee {} sat", self.fee.to_sat())?;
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
            // A script without an address form is shown as itself: it is not data.
            let paid = match (&payment.address, payment.destination) {
                (Some(address), _) => address.clone(),
                (None, Destination::OpReturn) => String::from("unspendable data"),
                (None, _) => format!("script {}", payment.script.to_hex_string()),
            };
            write!(f, "\n{paid} {} sat", payment.amount.to_sat())?;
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

/// An input of the wallet, with the keys of it the review accepted.
#[derive(Debug)]
struct Reviewed {
    index: usize,
    keys: Vec<secp256k1::PublicKey>,
}

/// A request that was read and checked. Nothing was signed yet.
#[derive(Debug)]
pub struct Request {
    psbt: Psbt,
    digest: [u8; 32],
    summary: Summary,
    ours: Vec<Reviewed>,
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
        Request::parse_with(&Secp256k1::new(), bytes, policy)
    }

    /// The same, with a context of the caller.
    pub fn parse_with<C: Signing + Verification>(
        secp: &Secp256k1<C>,
        bytes: &[u8],
        policy: &Policy<'_>,
    ) -> Result<Self, Error> {
        let psbt = psbt::decode(bytes)?;
        let descriptor = policy.descriptor;
        let roots = descriptor.root_fingerprints_with(secp);
        let mut summary = Summary {
            spending: Amount::ZERO,
            theirs: Amount::ZERO,
            fee: Amount::ZERO,
            fee_rate: None,
            change: Amount::ZERO,
            payments: Vec::new(),
            ours: 0,
            findings: Vec::new(),
        };
        let mut ours = Vec::new();
        let mut non_witness: u64 = 10;
        let mut witness: u64 = 0;
        let mut unknown_fee = false;
        let mut overflow = false;

        for (index, input) in psbt.inputs.iter().enumerate() {
            non_witness += 41;
            // what the input spends is read once, for the review and for the signature
            let spent = match psbt::spent(&psbt, index) {
                Ok(spent) => spent,
                Err(why) => {
                    // the fee of the request is not known while an input is not read
                    unknown_fee = true;
                    let (code, detail) = unread(index, why);
                    push(&mut summary, Severity::Deny, code, detail);
                    continue;
                }
            };
            let spent_script = spent.script_pubkey.as_script();
            if spent_script.is_p2tr() {
                push(
                    &mut summary,
                    Severity::Deny,
                    "taproot",
                    format!("input {index}: taproot is outside what this wallet signs"),
                );
            }
            let redeem = input.redeem_script.as_deref();
            let witness_script = input.witness_script.as_deref();
            let scripts = Scripts {
                spent: spent_script,
                redeem,
                witness: witness_script,
            };
            let (bytes, weight) = input_bytes(spent_script, redeem, witness_script);
            non_witness += bytes;
            witness += weight;

            // The derivations of the input, until one of them stops the request.
            let mut claimed = false;
            // The seed at a place another wallet of the device puts its keys.
            let mut elsewhere = false;
            let mut keys = Vec::new();
            for (pubkey, (fingerprint, derivation)) in &input.bip32_derivation {
                let Some((at, branch)) =
                    wallet_derivation_with(secp, descriptor, fingerprint, derivation)
                else {
                    // A key of the wallet's seed at a place the descriptor does not
                    // place: the signer would sign with it.
                    if roots.contains(fingerprint.as_bytes()) {
                        if policy.other_wallets.iter().any(|other| {
                            places_with(secp, other, fingerprint, derivation, pubkey, scripts)
                        }) {
                            elsewhere = true;
                            continue;
                        }
                        push(
                            &mut summary,
                            Severity::Deny,
                            "unknown-derivation",
                            format!(
                                "input {index}: names a key of the wallet's seed outside the descriptor, at {derivation}"
                            ),
                        );
                        break;
                    }
                    continue;
                };
                claimed = true;
                let Ok(derived) = descriptor.derive_with(at, branch, secp) else {
                    push(
                        &mut summary,
                        Severity::Deny,
                        "bad-derivation",
                        format!("input {index}: its derivation cannot be followed"),
                    );
                    break;
                };
                // The scripts the wallet derives must be the ones the input carries:
                // the signer refuses an input that lacks one of them.
                let same = scripts.same_as(&derived);
                if !same {
                    push(
                        &mut summary,
                        Severity::Deny,
                        "script-mismatch",
                        format!("input {index}: its derivation is the wallet's, its script is not"),
                    );
                    break;
                }
                if !names(signed_script(&derived), pubkey) {
                    push(
                        &mut summary,
                        Severity::Deny,
                        "key-mismatch",
                        format!(
                            "input {index}: the key of its derivation is not the one the wallet derives there"
                        ),
                    );
                    break;
                }
                keys.push(*pubkey);
            }
            let matches = !keys.is_empty();

            // The sighash type is this wallet's business on this wallet's inputs only.
            // One the user chose not to sign with leaves the input unsigned: it is
            // neither signed nor another wallet's, and costs the wallet nothing.
            let mut skipped = false;
            if matches {
                if let Some(found) = input.sighash_type {
                    let found = found.to_u32();
                    if found != 0 && found != psbt::SIGHASH_ALL.to_u32() {
                        let standard = matches!(found, 2 | 3 | 0x81 | 0x82 | 0x83);
                        skipped = standard
                            && !policy.allow_unusual_sighash
                            && policy.skip_unusual_sighash;
                        let severity = if (standard && policy.allow_unusual_sighash) || skipped {
                            Severity::Warn
                        } else {
                            Severity::Deny
                        };
                        let signable = if !standard {
                            String::from(", which this wallet cannot sign")
                        } else if skipped {
                            String::from(", left unsigned under this policy")
                        } else {
                            String::new()
                        };
                        push(
                            &mut summary,
                            severity,
                            "sighash",
                            format!("input {index}: sighash type {found}{signable}"),
                        );
                    }
                }
            }

            if matches && skipped {
                // left to the policy: nothing of it is signed
            } else if matches {
                if input.final_script_sig.is_some() || input.final_script_witness.is_some() {
                    push(
                        &mut summary,
                        Severity::Deny,
                        "finalized-input",
                        format!("input {index}: already finalized"),
                    );
                }
                ours.push(Reviewed { index, keys });
                overflow |= !more(&mut summary.spending, spent.value);
            } else if elsewhere {
                push(
                    &mut summary,
                    Severity::Warn,
                    "other-wallet",
                    format!("input {index}: another wallet of the device's"),
                );
                overflow |= !more(&mut summary.theirs, spent.value);
            } else if !claimed {
                let severity = if policy.allow_foreign_inputs {
                    Severity::Warn
                } else {
                    Severity::Deny
                };
                push(
                    &mut summary,
                    severity,
                    "foreign-input",
                    format!("input {index}: not this wallet's"),
                );
                overflow |= !more(&mut summary.theirs, spent.value);
            }
            if psbt.unsigned_tx.input[index].sequence.is_rbf() {
                push(
                    &mut summary,
                    Severity::Warn,
                    "replaceable",
                    format!("input {index} can be replaced (BIP-125)"),
                );
            }
        }
        if ours.is_empty() {
            push(
                &mut summary,
                Severity::Deny,
                "nothing-to-sign",
                String::from("no input is this wallet's"),
            );
        }

        let change_branch = descriptor.num_branches().saturating_sub(1) as u32;
        let mut window: Option<Vec<ScriptBuf>> = None;
        for (index, (input, output)) in psbt
            .outputs
            .iter()
            .zip(&psbt.unsigned_tx.output)
            .enumerate()
        {
            let script = output.script_pubkey.as_script();
            non_witness += 8 + varint(script.len()) + script.len() as u64;
            let amount = output.value;
            let address = policy
                .network
                .address(script)
                .ok()
                .map(|address| address.to_string());
            if script.is_op_return() {
                push(
                    &mut summary,
                    Severity::Warn,
                    "op-return",
                    format!("output {index}: unspendable data, {} sat", amount.to_sat()),
                );
                summary.payments.push(Payment {
                    destination: Destination::OpReturn,
                    address,
                    script: output.script_pubkey.clone(),
                    amount,
                });
                continue;
            }
            let mut claim = None;
            for (fingerprint, derivation) in input.bip32_derivation.values() {
                match wallet_derivation_with(secp, descriptor, fingerprint, derivation) {
                    Some(found) => {
                        claim = Some(found);
                        break;
                    }
                    None => {
                        // Shown as a payment, and said: it is this wallet's seed, at a
                        // place the descriptor does not place.
                        if roots.contains(fingerprint.as_bytes()) {
                            push(
                                &mut summary,
                                Severity::Warn,
                                "unknown-derivation",
                                format!(
                                    "output {index}: pays a key of the wallet's seed outside the descriptor"
                                ),
                            );
                            break;
                        }
                    }
                }
            }
            let destination = match claim {
                Some((at, branch)) => match descriptor.derive_with(at, branch, secp) {
                    Ok(derived) if derived.script_pubkey == output.script_pubkey => {
                        Destination::VerifiedChange
                    }
                    Ok(_) => {
                        push(
                            &mut summary,
                            Severity::Deny,
                            "false-change",
                            format!(
                                "output {index}: claims a derivation of the wallet, pays another script"
                            ),
                        );
                        Destination::External
                    }
                    Err(_) => {
                        push(
                            &mut summary,
                            Severity::Deny,
                            "bad-derivation",
                            format!("output {index}: its derivation cannot be followed"),
                        );
                        Destination::External
                    }
                },
                // The scan is the policy's work on the device: not done for a request that stops anyway.
                None if summary.denied().is_some() => Destination::External,
                None => {
                    if window.is_none() {
                        window = Some(change_window(
                            secp,
                            descriptor,
                            change_branch,
                            policy.gap_limit,
                        ));
                    }
                    if window
                        .as_ref()
                        .is_some_and(|scripts| scripts.contains(&output.script_pubkey))
                    {
                        Destination::ChangeByScan
                    } else {
                        Destination::External
                    }
                }
            };
            if destination == Destination::External && address.is_none() {
                push(
                    &mut summary,
                    Severity::Warn,
                    "unknown-script",
                    format!("output {index}: pays a script that has no address form"),
                );
            }
            if destination != Destination::External {
                overflow |= !more(&mut summary.change, amount);
            }
            summary.payments.push(Payment {
                destination,
                address,
                script: output.script_pubkey.clone(),
                amount,
            });
        }

        if overflow {
            push(
                &mut summary,
                Severity::Deny,
                "amount-overflow",
                String::from("an amount of the request does not add up"),
            );
        }
        if !unknown_fee {
            match psbt.fee() {
                Ok(fee) => {
                    summary.fee = fee;
                    if let Some(max_fee) = policy.max_fee {
                        if fee > max_fee {
                            push(
                                &mut summary,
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
                                &mut summary,
                                Severity::Deny,
                                "fee-rate-limit",
                                format!("fee rate {rate} sat/vB over the limit of {max_rate}"),
                            );
                        }
                    }
                }
                Err(bitcoin::psbt::Error::NegativeFee) => {
                    push(
                        &mut summary,
                        Severity::Deny,
                        "negative-fee",
                        String::from("the outputs spend more than the inputs"),
                    );
                }
                Err(_) => {
                    push(
                        &mut summary,
                        Severity::Deny,
                        "fee-overflow",
                        String::from("the fee of the request does not fit an amount"),
                    );
                }
            }
        }
        summary.ours = ours.len();
        let tx = &psbt.unsigned_tx;
        // A lock time holds only when an input lets it (BIP-68: a final sequence disables it).
        if tx.lock_time != LockTime::ZERO
            && tx.input.iter().any(|input| input.sequence != Sequence::MAX)
        {
            push(
                &mut summary,
                Severity::Info,
                "locktime",
                format!("locked until {}", tx.lock_time),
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

    /// The inputs the wallet signs, by index, in the order of the transaction. A request
    /// the policy denies lists the ones accepted before the finding that denied it.
    pub fn ours(&self) -> impl Iterator<Item = usize> + '_ {
        self.ours.iter().map(|reviewed| reviewed.index)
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

    /// Signs the inputs of this wallet and nothing else, then returns the PSBT as it
    /// was read, with a signature on every input of the wallet. `AppError` when an
    /// input of the wallet did not get a signature.
    pub fn sign<C: Signing + Verification>(
        self,
        signer: &Signer,
        secp: &Secp256k1<C>,
    ) -> Result<SignedTransaction, Error> {
        let mut psbt = self.request.psbt;
        let mut signatures = Vec::new();
        for reviewed in &self.request.ours {
            // The signer signs with every derivation that names its root. While the
            // input signs, it carries the keys the review accepted, and no other.
            let input = &mut psbt.inputs[reviewed.index];
            let derivations = core::mem::take(&mut input.bip32_derivation);
            input.bip32_derivation = derivations
                .iter()
                .filter(|(pubkey, _)| reviewed.keys.contains(pubkey))
                .map(|(pubkey, derivation)| (*pubkey, derivation.clone()))
                .collect();
            let before = signatures.len();
            let signed = signer.sign_input_with(secp, &mut psbt, reviewed.index, None);
            psbt.inputs[reviewed.index].bip32_derivation = derivations;
            // The policy has read the sighash types: every input signs with its own.
            signatures.extend(signed?);
            if signatures.len() == before {
                return Err(Error::AppError);
            }
        }
        Ok(SignedTransaction {
            psbt,
            signatures,
            digest: self.request.digest,
        })
    }

    /// Signs the inputs of this wallet and nothing else using an external [`HashSigner`],
    /// preserving the same review-bound key filtering as [`Self::sign`].
    pub fn sign_by<C: Verification, S: HashSigner>(
        self,
        signer: &mut S,
        secp: &Secp256k1<C>,
    ) -> Result<SignedTransaction, Error> {
        let mut psbt = self.request.psbt;
        let mut signatures = Vec::new();
        for reviewed in &self.request.ours {
            let input = &mut psbt.inputs[reviewed.index];
            let derivations = core::mem::take(&mut input.bip32_derivation);
            input.bip32_derivation = derivations
                .iter()
                .filter(|(pubkey, _)| reviewed.keys.contains(pubkey))
                .map(|(pubkey, derivation)| (*pubkey, derivation.clone()))
                .collect();
            let before = signatures.len();
            let signed = psbt::sign_input_by(secp, signer, &mut psbt, reviewed.index, None);
            psbt.inputs[reviewed.index].bip32_derivation = derivations;
            signatures.extend(signed?);
            if signatures.len() == before {
                return Err(Error::AppError);
            }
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

/// What the policy says of an input [`psbt::spent`] refuses: the reading is one, and its
/// reason is the finding.
fn unread(index: usize, why: psbt::Unread) -> (&'static str, String) {
    let (code, detail) = match why {
        psbt::Unread::Foreign => (
            "utxo-mismatch",
            format!(
                "input {index}: names a transaction that is not the one its output is spent from"
            ),
        ),
        psbt::Unread::Missing | psbt::Unread::NoOutput => (
            "no-utxo",
            format!("input {index}: the PSBT does not say what it spends"),
        ),
        psbt::Unread::Inconsistent { script: true } => (
            "utxo-inconsistent",
            format!(
                "input {index}: its witness_utxo and non_witness_utxo carry another script_pubkey"
            ),
        ),
        psbt::Unread::Inconsistent { script: false } => (
            "utxo-inconsistent",
            format!("input {index}: its witness_utxo and non_witness_utxo carry another value"),
        ),
        psbt::Unread::NotAWitnessInput => (
            "not-a-witness-input",
            format!(
                "input {index}: carries a witness_utxo, and spends an output that is not SegWit"
            ),
        ),
    };
    (code, detail)
}

/// The index and branch a derivation names in the descriptor, `None` for one of
/// another place.
fn wallet_derivation_with<C: Signing + Verification>(
    secp: &Secp256k1<C>,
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
    descriptor.check_derivation_with(secp, *fingerprint.as_bytes(), &path)
}

/// The output scripts of the first `gap` addresses of a branch.
fn change_window<C: Signing + Verification>(
    secp: &Secp256k1<C>,
    descriptor: &Descriptor,
    branch: u32,
    gap: u32,
) -> Vec<ScriptBuf> {
    (0..gap)
        .map(|at| descriptor.derive_with(at, branch, secp))
        .collect::<Result<Vec<_>, Error>>()
        .map(|derived| {
            derived
                .into_iter()
                .map(|output| output.script_pubkey)
                .collect()
        })
        .unwrap_or_default()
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

/// The scripts an input carries: the one it spends, and the redeem and witness scripts
/// it names. What the wallet derives has to be exactly these.
#[derive(Clone, Copy)]
struct Scripts<'a> {
    spent: &'a Script,
    redeem: Option<&'a Script>,
    witness: Option<&'a Script>,
}

impl Scripts<'_> {
    /// Whether an address the descriptor derives is the one the input carries.
    fn same_as(&self, derived: &Derived) -> bool {
        derived.script_pubkey.as_script() == self.spent
            && derived.redeem_script.as_deref() == self.redeem
            && derived.witness_script.as_deref() == self.witness
    }
}

/// Whether a descriptor places the key an input names where its derivation says it is:
/// the derivation follows the descriptor, the scripts the input carries are the ones
/// derived there, and the key is the one the descriptor derives.
fn places_with<C: Signing + Verification>(
    secp: &Secp256k1<C>,
    descriptor: &Descriptor,
    fingerprint: &Fingerprint,
    derivation: &DerivationPath,
    pubkey: &secp256k1::PublicKey,
    scripts: Scripts<'_>,
) -> bool {
    wallet_derivation_with(secp, descriptor, fingerprint, derivation)
        .and_then(|(at, branch)| descriptor.derive_with(at, branch, secp).ok())
        .is_some_and(|derived| scripts.same_as(&derived) && names(signed_script(&derived), pubkey))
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

/// Adds a value to a sum; false when the sum does not fit.
fn more(sum: &mut Amount, value: Amount) -> bool {
    match sum.checked_add(value) {
        Some(total) => {
            *sum = total;
            true
        }
        None => false,
    }
}

fn push(summary: &mut Summary, severity: Severity, code: &'static str, detail: String) {
    summary.findings.push(Finding {
        severity,
        code,
        detail,
    });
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
