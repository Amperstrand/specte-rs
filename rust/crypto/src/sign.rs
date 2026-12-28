//! The review of a transaction and its signature. The PSBT the host sends is read once
//! per wallet of the device, each read against that wallet's descriptor with the policy
//! of the device flow; the lines of the two pages of the confirmation are made as the
//! legacy makes them; and the signature is given only to bytes that were read again, the
//! way they were read before the user saw them.
//!
//! What is shown follows the legacy `TransactionScreen`: the title says what each
//! wallet spends, the first page where the coins go and the fee, the second the inputs
//! and then the outputs in detail. An input is a wallet's when that wallet places it, the
//! way the legacy `fill_scope` decides: a derivation of the input follows the descriptor
//! and the scripts spent are the ones derived there. A wallet the device cannot sign for
//! is shown with its inputs, and is not signed.
//!
//! What an input spends is read once, by [`specte_wallet::psbt::spent`], before the panel:
//! the amount shown is the amount read, and the policy and the signer read the same output
//! at the signature. An input that cannot be read is refused before the panel, with the
//! line of the legacy where the legacy refuses it too (#277).

mod format;

use alloc::boxed::Box;
use alloc::collections::BTreeMap;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use core::cell::RefCell;

use bitcoin::bip32::{ChildNumber, DerivationPath, Fingerprint};
use bitcoin::hashes::{sha256, Hash};
use bitcoin::psbt::Psbt;
use bitcoin::secp256k1::{All, PublicKey, Secp256k1};
use bitcoin::{ScriptBuf, Sequence, TxOut};
use specte_model::{format_addr, Review, Sighash, WARNED};
use specte_wallet::descriptor::Descriptor;
use specte_wallet::error::Error as WalletError;
use specte_wallet::network::Network;
use specte_wallet::psbt::{self, HashSigner, Signer};
use specte_wallet::signing::{Policy, Request};

use crate::{base64, refused, Loaded, RemoteKey, Wallet};
use format::{
    coins, hundredths, is_relative_locktime, paid, relative_locktime, sequence_text, utc,
};

/// How many wallets the title of the review names, two lines each. The title stands above the
/// page and pushes it down: four leave the page twelve rows on the panel of the board. The
/// wallets beyond are counted on a last line, and every input is on the second page with its
/// wallet.
const NAMED_WALLETS: usize = 4;

/// The title of the review: what the inputs spend, a wallet at a time (`<amount> tBTC`, then
/// `from "<wallet>"`), in the order the inputs name them; `None` is the inputs of no wallet of
/// the device. At most [`NAMED_WALLETS`] wallets are named.
fn summary<'a>(spent: impl Iterator<Item = (Option<&'a str>, u64)>, main: bool) -> String {
    let unit = if main { "BTC" } else { "tBTC" };
    let mut lines: Vec<String> = spent
        .map(|(wallet, amount)| {
            format!(
                "{} {unit}\nfrom \"{}\"",
                coins(amount),
                wallet.unwrap_or("Unknown wallet")
            )
        })
        .collect();
    if lines.len() > NAMED_WALLETS {
        let more = lines.len() - NAMED_WALLETS;
        lines.truncate(NAMED_WALLETS);
        lines.push(format!("... and {more} more wallets"));
    }
    lines.join("\n")
}

/// How many addresses in a row a wallet of the legacy looks past the last one it used
/// (`Wallet.GAP_LIMIT`, src/apps/wallets/wallet.py:26): the gap of a branch.
pub(crate) const GAP_LIMIT: u32 = 20;

/// A transaction read for the signature, bound to the bytes that were read.
pub struct Pending {
    /// The bytes of the PSBT as they were read.
    bytes: Vec<u8>,
    /// The network the request names, as the review read it.
    network: Network,
    /// The descriptors of the wallets that sign, as they were read.
    signers: Vec<Descriptor>,
    /// Every input was already signed when it came: the answer is the PSBT as it came.
    done: bool,
    /// Every input and output the wallets that spend in the transaction placed: the wallet,
    /// and the index and the branch it was derived at. The gaps of those wallets move over
    /// them once the user confirmed (`update_gaps` of the legacy, wallet.py:187-205).
    used: Vec<(usize, u32, u32)>,
}

impl Pending {
    /// The transaction by the digest of the bytes that will be signed: what the
    /// confirmation of the user names.
    pub fn digest(&self) -> [u8; 32] {
        sha256::Hash::hash(&self.bytes).to_byte_array()
    }

    /// Moves the gaps of the wallets that spend in the transaction as the legacy moves them
    /// once the user confirmed, before anything is signed (`sign_psbtview`,
    /// manager.py:1010-1016): over every input and output the wallet placed, the gap of a
    /// branch is the index and the gap limit over it, where that is more than it was.
    pub(crate) fn moves_gaps(&self, wallets: &mut [Wallet]) {
        for (at, index_of, branch) in &self.used {
            let gap = &mut wallets[*at].gaps[*branch as usize];
            if index_of + GAP_LIMIT > *gap {
                *gap = index_of + GAP_LIMIT + 1;
            }
        }
    }
}

/// The policy of the device flow for one wallet: the inputs of other wallets are shown
/// and signed next to (the model asks about the ones of no wallet of the device, and the
/// other wallets of the device are named to it), and the sighash types are what the user
/// chose on the prompt.
fn policy<'a>(
    descriptor: &'a Descriptor,
    others: &'a [&'a Descriptor],
    network: Network,
    sighash: Sighash,
) -> Policy<'a> {
    let mut policy = Policy::new(descriptor, network);
    policy.allow_foreign_inputs = true;
    policy.other_wallets = others;
    policy.allow_unusual_sighash = sighash == Sighash::Provided;
    policy.skip_unusual_sighash = sighash == Sighash::DefaultOnly;
    policy
}

/// The PSBT a request carries, read as the legacy reads the request before it looks at
/// what the PSBT holds. Two forms, and the lines the legacy answers when it reads no PSBT:
///
/// - a PSBT in base64 (`cHNi…`), its whitespace not kept, as the port read it before it
///   read the other form;
/// - a code in Legacy BC-UR, when the request begins with `UR:BYTES/` as it came: in upper
///   case, and with nothing stripped of it. That is the form the wallets app of the legacy
///   takes without a command word (`SIGN_BCUR`, `src/apps/wallets/manager.py`:226-248), which
///   sees it in the first nine bytes of the request (`:170-174`). What follows them up to
///   the first `/` of the next seventy bytes is skipped and never checked: it is the digest
///   of the whole, and the legacy does not look at it (`:229-235`). The rest is decoded by
///   its decoder, [`specte_qr_encode::decode_legacy_bcur_stream`]. A code it refuses is an
///   error the legacy does not call its own, and its host answers `Unknown error`
///   (`src/hosts/usb.py`:173-178);
/// - any other request has the line of the magic (`Invalid PSBT magic!`,
///   `src/apps/wallets/manager.py`:209-216). `UR:CRYPTO-PSBT/…` is a form of the camera host
///   of the legacy and not of its wallets app (`src/hosts/qr.py`:895-912), and `ur:bytes/…`
///   in lower case is no form of it at all.
pub fn psbt_bytes(text: &str) -> Result<Vec<u8>, String> {
    let invalid = || refused("Invalid PSBT:\n\nthe bytes are not a PSBT");
    let magic = || refused("Invalid PSBT magic!");
    if let Some(after) = text.as_bytes().strip_prefix(b"UR:BYTES/") {
        // the request as it came: nothing is stripped of it before this
        let d = &after[..after.len().min(70)];
        let code = match d.iter().position(|&b| b == b'/') {
            Some(pos) => &after[pos + 1..],
            None => after,
        };
        return specte_qr_encode::decode_legacy_bcur_stream(code)
            .map_err(|_| refused("Unknown error"));
    }
    let text = base64::without_whitespace(text);
    if !text.starts_with("cHNi") {
        return Err(magic());
    }
    base64::decode(&text).ok_or_else(invalid)
}

/// Reads the PSBT the host sends and makes what the screens before the signature show.
/// A request the wallet cannot read, or a type of sighash Bitcoin does not define, is an
/// `Err`. A transaction none of whose inputs the device can sign is shown as the legacy
/// shows it, and the signature fails when it is asked for, with the line the legacy has
/// when it signed nothing.
pub fn review(
    secp: &Secp256k1<All>,
    wallets: &[Wallet],
    fingerprint: [u8; 4],
    derive_pubkey: &mut dyn FnMut(&[u32]) -> Result<bitcoin::PublicKey, String>,
    network: Network,
    text: &str,
) -> Result<(Review, Pending), String> {
    // the legacy reads the prefix of the request before it decodes anything
    let bytes = psbt_bytes(text)?;
    let invalid = || refused("Invalid PSBT:\n\nthe bytes are not a PSBT");
    let mut psbt = psbt::decode(&bytes).map_err(|_| invalid())?;
    // what the device filled is what the user reads, and what is signed
    let bytes = if fill_zero_fingerprints(&mut psbt, fingerprint, derive_pubkey) {
        psbt::encode(&psbt)
    } else {
        bytes
    };
    let inputs = psbt.inputs.len();
    let signed = psbt
        .inputs
        .iter()
        .filter(|input| input.final_script_sig.is_some() || input.final_script_witness.is_some())
        .count();
    let custom = custom_sighash(&psbt)?;
    let mut review = Review {
        inputs,
        signed,
        custom_sighash: !custom.is_empty(),
        only_custom_sighash: !custom.is_empty() && custom.len() == inputs,
        sighash_list: custom
            .iter()
            .map(|(index, name)| format!("Input {index}: {name}"))
            .collect::<Vec<_>>()
            .join("\n"),
        ..Review::default()
    };
    // every input is read once, here, before anything is shown: what it spends is the
    // amount of the panel, and the policy and the signer read the same at the signature
    // or refuse. Before the panels, and for a PSBT whose inputs are final too.
    let amounts = amounts(&psbt)?;
    let used = screens(
        &psbt,
        secp,
        wallets,
        network,
        &amounts,
        &custom,
        &mut review,
    );
    if signed == inputs {
        // the legacy asks whether to go on, and answers the PSBT as it came; its inputs
        // were read like those of any other, and refused the same when they cannot be
        return Ok((
            review,
            Pending {
                bytes,
                network,
                signers: Vec::new(),
                done: true,
                used,
            },
        ));
    }

    let mut signers = Vec::new();
    for wallet in wallets {
        let others = others_of(wallet, wallets);
        // at the review every standard type goes on: the user is asked, and the choice
        // is the policy at the signature
        let request = Request::parse_with(
            secp,
            &bytes,
            &policy(&wallet.descriptor, &others, network, Sighash::Provided),
        )
        .map_err(|_| invalid())?;
        if let Some(finding) = request.summary().denied() {
            // a wallet without an input of its own has nothing to sign: that is not
            // about the transaction
            if finding.code != "nothing-to-sign" {
                return Err(refused(format!("{}: {}", finding.code, finding.detail)));
            }
        }
        // a wallet whose keys are not the device's is shown, and signs nothing (the
        // legacy counts a wallet it cannot sign for as watch-only)
        if request.summary().ours > 0 && wallet.signable {
            signers.push(wallet.descriptor.clone());
        }
    }
    Ok((
        review,
        Pending {
            bytes,
            network,
            signers,
            done: false,
            used,
        },
    ))
}

/// Which key signs a reviewed transaction: a local software key or an external hardware card.
pub enum SignWith<'a> {
    Local(&'a Loaded),
    Card {
        fingerprint: [u8; 4],
        card: &'a RefCell<Box<dyn RemoteKey>>,
    },
}

struct CardHashSigner<'a> {
    fingerprint: [u8; 4],
    card: &'a RefCell<Box<dyn RemoteKey>>,
    /// What the card said when it refused to sign (a card that is not there, one that lost
    /// its session): the answer of the request, and not the line of a wallet without a key
    /// ([`sign`]).
    said: Option<String>,
}

impl HashSigner for CardHashSigner<'_> {
    fn fingerprint(&self) -> [u8; 4] {
        self.fingerprint
    }

    fn sign_hash(
        &mut self,
        path: &[u32],
        _pubkey: &bitcoin::PublicKey,
        digest: [u8; 32],
    ) -> Result<bitcoin::secp256k1::ecdsa::Signature, WalletError> {
        self.card
            .borrow_mut()
            .sign_hash(path, &digest)
            .map_err(|said| {
                self.said = Some(said);
                WalletError::PSBTError
            })
    }
}

/// Signs the transaction that was read, under what the user chose: the PSBT with a
/// signature on every input of the wallets of the device the wallet crate can sign for,
/// with the maps the legacy answers with ([`psbt::strip_for_response`]: no non-witness
/// UTXO, no derivation, no output map), base64. Without a single signature it is the line
/// the legacy has when it signed nothing. A PSBT whose every input was signed already is
/// answered as it came.
pub fn sign(
    secp: &Secp256k1<All>,
    with: SignWith<'_>,
    pending: Pending,
    sighash: Sighash,
) -> Result<String, String> {
    if pending.done {
        return Ok(base64::encode(&pending.bytes));
    }
    let Pending {
        bytes,
        network,
        signers,
        ..
    } = pending;
    let local_signer = match with {
        SignWith::Local(key) => {
            Some(Signer::new_with(secp, &key.root).map_err(|_| refused("Unknown error"))?)
        }
        SignWith::Card { .. } => None,
    };
    let mut current =
        psbt::decode(&bytes).map_err(|_| refused("Invalid PSBT:\n\nthe bytes are not a PSBT"))?;
    let mut signatures = 0;
    for descriptor in &signers {
        let others: Vec<&Descriptor> = signers
            .iter()
            .filter(|other| !core::ptr::eq(*other, descriptor))
            .collect();
        // read again, against the bytes as they are now: the signature is bound to what
        // the review read (the first wallet signs the bytes the host sent, and the
        // next ones what the earlier ones signed, each against its own policy)
        let bytes = psbt::encode(&current);
        let request =
            Request::parse_with(secp, &bytes, &policy(descriptor, &others, network, sighash))
                .map_err(|_| refused("Invalid PSBT:\n\nthe bytes are not a PSBT"))?;
        if let Some(finding) = request.summary().denied() {
            // "Only sign ALL" took every input of this wallet: nothing of it is signed
            if finding.code == "nothing-to-sign" {
                continue;
            }
            return Err(refused(format!("{}: {}", finding.code, finding.detail)));
        }
        // another wallet of the device that places the same inputs signed them already
        if request
            .ours()
            .all(|index| !current.inputs[index].partial_sigs.is_empty())
        {
            continue;
        }
        // a wallet that cannot sign what the review accepted adds nothing: the signatures
        // of the others are counted, and without any the request fails as in the legacy
        let auth = request.authorize().map_err(|denied| {
            refused(format!(
                "{}: {}",
                denied.finding.code, denied.finding.detail
            ))
        })?;
        let signed = match (&local_signer, &with) {
            (Some(signer), _) => auth.sign(signer, secp),
            (None, SignWith::Card { fingerprint, card }) => {
                let mut card_signer = CardHashSigner {
                    fingerprint: *fingerprint,
                    card,
                    said: None,
                };
                let signed = auth.sign_by(&mut card_signer, secp);
                // The card refused: nothing of ours was signed because of it, and the host
                // is told what the card said (a card that left while the transaction was on
                // screen, one that lost its session), not that the wallet has no key
                if let Some(said) = card_signer.said {
                    return Err(said);
                }
                signed
            }
            (None, SignWith::Local(_)) => unreachable!(),
        };
        let Ok(signed) = signed else {
            continue;
        };
        signatures += signed.signatures.len();
        current = signed.psbt;
    }
    if signatures == 0 {
        return Err(refused("We didn't add any signatures!\n\nMaybe you forgot to import the wallet?\n\nScan the wallet descriptor to import it."));
    }
    psbt::strip_for_response(&mut current);
    Ok(base64::encode(&psbt::encode(&current)))
}

/// The other wallets of the device, for the policy of one of them.
fn others_of<'a>(wallet: &'a Wallet, wallets: &'a [Wallet]) -> Vec<&'a Descriptor> {
    wallets
        .iter()
        .filter(|other| !core::ptr::eq(&other.descriptor, &wallet.descriptor))
        .map(|other| &other.descriptor)
        .collect()
}

/// What the transaction spends and what it costs.
struct Amounts<'a> {
    /// What every input spends, in the order of the transaction: the output the PSBT
    /// carries for it, read once ([`psbt::spent`]).
    inputs: Vec<&'a TxOut>,
    /// What the inputs spend less what the outputs pay, in satoshi.
    fee: u64,
}

/// The inputs and the fee, from the one reading of an input ([`psbt::spent`]): the policy
/// and the signer read it again at the signature, and cannot read another. An input that
/// is not read is refused here, before the panel, whatever is final in the PSBT; and the
/// transaction cannot pay more than it spends.
fn amounts(psbt: &Psbt) -> Result<Amounts<'_>, String> {
    let inputs = (0..psbt.inputs.len())
        .map(|index| psbt::spent(psbt, index).map_err(|why| unread(index, why)))
        .collect::<Result<Vec<_>, String>>()?;
    let taken: u128 = inputs
        .iter()
        .map(|output| u128::from(output.value.to_sat()))
        .sum();
    let paid: u128 = psbt
        .unsigned_tx
        .output
        .iter()
        .map(|output| u128::from(output.value.to_sat()))
        .sum();
    // what is spent and what is paid are shown as one number each, and the totals of the
    // wallets are sums of parts of what is spent: a request whose sums do not fit is
    // refused here, with the line the policy gives it, before its totals could wrap
    let fits = |sum: u128| {
        u64::try_from(sum)
            .map_err(|_| refused("amount-overflow: an amount of the request does not add up"))
    };
    let taken = fits(taken)?;
    let paid = fits(paid)?;
    let fee = taken
        .checked_sub(paid)
        .ok_or_else(|| refused("Invalid PSBT:\n\nit pays more than it spends"))?;
    Ok(Amounts { inputs, fee })
}

/// The line of the legacy's host for an input that cannot be read, answered before the
/// panel. A `non_witness_utxo` of another transaction is the legacy's own refusal
/// (`manager.py:315`, the message of embit `psbt.py:296`). Two utxos that disagree, and a
/// `witness_utxo` on an input that is not SegWit, the legacy shows and signs: the port
/// refuses them on the owner's word (#277).
fn unread(index: usize, why: psbt::Unread) -> String {
    let reason = match why {
        psbt::Unread::Foreign => String::from("Previous txid doesn't match non_witness_utxo txid"),
        psbt::Unread::Inconsistent { script: true } => format!(
            "witness_utxo and non_witness_utxo carry another script_pubkey on input {index}"
        ),
        psbt::Unread::Inconsistent { script: false } => {
            format!("witness_utxo and non_witness_utxo carry another value on input {index}")
        }
        psbt::Unread::NotAWitnessInput => {
            format!("witness_utxo on input {index}, which is not a SegWit input")
        }
        psbt::Unread::Missing | psbt::Unread::NoOutput => {
            String::from("an input spends nothing known")
        }
    };
    refused(format!("Invalid PSBT:\n\n{reason}"))
}

/// An output of the transaction as the pages name it.
struct Output {
    label: String,
    change: bool,
    /// What is warned about it, under the page's lines of the output.
    warnings: Vec<String>,
}

/// The title and the two pages of the confirmation, as the legacy makes them: who spends
/// (each input is the first wallet of the device that places it, `Unknown wallet` where
/// none does; in the order of the first input that spends from each), where the coins go,
/// the fee, the inputs and the outputs in detail. What is answered is every input and
/// output the wallets that spend here placed: the gaps of those wallets move over them
/// once the user confirmed.
fn screens(
    psbt: &Psbt,
    secp: &Secp256k1<All>,
    wallets: &[Wallet],
    network: Network,
    amounts: &Amounts<'_>,
    custom: &[(usize, &'static str)],
    review: &mut Review,
) -> Vec<(usize, u32, u32)> {
    let (inputs, fee) = (&amounts.inputs, amounts.fee);
    let count = psbt.inputs.len();
    // what the outputs of every wallet are held against (`fill_output_metadata` of the
    // legacy, manager.py:611-615): a copy of the gaps of every wallet. The copy of a wallet
    // that spends in the transaction is raised over the index of each of its inputs, on the
    // branch the input names and on no other (manager.py:920-933).
    let mut allowed: Vec<Vec<u32>> = wallets.iter().map(|wallet| wallet.gaps.clone()).collect();
    // The first wallet that places an input is the one it counts for, so an input is one
    // wallet's or nobody's (`None`). The wallets that placed an input before are asked
    // first, as the legacy does: most transactions spend from one wallet.
    let mut detected: Vec<usize> = Vec::new();
    let mut places_input = |index: usize, script: &ScriptBuf| {
        let input = &psbt.inputs[index];
        let found = detected
            .iter()
            .copied()
            .chain(0..wallets.len())
            .find_map(|at| {
                places(
                    secp,
                    &wallets[at].descriptor,
                    &input.bip32_derivation,
                    script,
                )
                .map(|derived| (at, derived))
            });
        if let Some((at, _)) = found {
            if !detected.contains(&at) {
                detected.push(at);
            }
        }
        found
    };
    // every input and output the wallets that spend here placed: the wallet, and the index
    // and the branch it was derived at. The script an input spends is the one of the output
    // that was read for its amount.
    let mut used: Vec<(usize, u32, u32)> = Vec::new();
    let mut spends: Vec<Option<usize>> = Vec::with_capacity(count);
    for (index, input) in inputs.iter().enumerate() {
        let placed = places_input(index, &input.script_pubkey).map(|(at, (index_of, branch))| {
            let gap = &mut allowed[at][branch as usize];
            *gap = (*gap).max(index_of + GAP_LIMIT + 1);
            used.push((at, index_of, branch));
            at
        });
        spends.push(placed);
    }
    let mut order: Vec<Option<usize>> = Vec::new();
    let mut spent: Vec<u64> = Vec::new();
    for (who, output) in spends.iter().zip(inputs) {
        let at = match order.iter().position(|bucket| bucket == who) {
            Some(at) => at,
            None => {
                order.push(*who);
                spent.push(0);
                order.len() - 1
            }
        };
        spent[at] += output.value.to_sat();
    }
    let unit = if network.is_main() { "BTC" } else { "tBTC" };
    review.summary = summary(
        order
            .iter()
            .zip(&spent)
            .map(|(bucket, amount)| (bucket.map(|at| wallets[at].name.as_str()), *amount)),
        network.is_main(),
    );
    review.unknown_wallet = order.contains(&None);
    // the warnings of the transaction (`add_warnings` of the legacy, manager.py:989-1008):
    // the inputs come from more than one wallet, or more than one of them is the input of
    // no wallet of the device, so they cannot be told to be one wallet's
    let warning = if order.len() > 1 {
        Some("Mixed inputs from different wallets!")
    } else if order == [None] && count > 1 {
        Some("Multiple unknown inputs may be from different wallets!")
    } else {
        None
    };
    review.warnings = warning.into_iter().map(ToString::to_string).collect();

    // what the outputs are labelled with, and which of them is change: what a single
    // wallet of the transaction pays to the second branch of its descriptor
    // (`get_output_status` of the legacy)
    // (`get_output_status` and `fill_output_metadata` of the legacy, manager.py:506-627)
    let outputs: Vec<Output> = (0..psbt.unsigned_tx.output.len())
        .map(|index| {
            let (label, change, warnings) = match psbt.outputs.get(index) {
                None => (String::new(), false, Vec::new()),
                Some(output) => {
                    // the wallets that placed an input before are asked first; an output
                    // does not make a wallet one of them
                    let script = &psbt.unsigned_tx.output[index].script_pubkey;
                    let placed = detected.iter().copied().chain(0..wallets.len()).find_map(|at| {
                        places(secp, &wallets[at].descriptor, &output.bip32_derivation, script)
                            .map(|derived| (at, derived))
                    });
                    let Some((at, (index_of, branch))) = placed else {
                        return Output {
                            label: String::new(),
                            change: false,
                            warnings: Vec::new(),
                        };
                    };
                    let wallet = &wallets[at];
                    // the wallets that placed an input are the ones the gaps are kept for in
                    // the transaction: what they placed counts for them once the user confirmed
                    if detected.contains(&at) {
                        used.push((at, index_of, branch));
                    }
                    // the index the output was derived at, held against the gap of its branch
                    // (manager.py:611-620): at the gap or beyond it, by how much, and what
                    // the last used index was
                    let gap = allowed[at][branch as usize];
                    let beyond = (gap <= index_of).then(|| {
                        format!(
                            "Derivation index is by {} larger than last known used index {}!",
                            index_of - gap + GAP_LIMIT,
                            gap - GAP_LIMIT
                        )
                    });
                    let mut warnings = Vec::new();
                    if order == [Some(at)] && wallet.descriptor.num_branches() == 2 && branch == 1 {
                        warnings.extend(beyond);
                        (format!("{} change #{index_of}", wallet.name), true, warnings)
                    } else {
                        // what is on the change branch of the wallet is not change while an
                        // input is nobody's: it could not be checked to be the wallet's own
                        if order.contains(&None) && wallet.descriptor.num_branches() == 2 && branch == 1 {
                            warnings.push(format!(
                                "This output goes to your wallet's change address (branch {branch}, #{index_of}), but the transaction contains unknown inputs. It is being treated as a regular wallet output because it cannot be verified as change. Review the destination."
                            ));
                        }
                        warnings.extend(beyond);
                        // a wallet the device cannot sign for is said so
                        if !wallet.signable {
                            warnings.push("Watch-only wallet!".to_string());
                        }
                        let branch_text = if branch == 0 {
                            String::new()
                        } else {
                            format!("branch {branch} ")
                        };
                        (
                            format!("This wallet ({}) {}#{index_of}", wallet.name, branch_text),
                            false,
                            warnings,
                        )
                    }
                }
            };
            Output {
                label,
                change,
                warnings,
            }
        })
        .collect();
    let value_of = |index: usize| psbt.unsigned_tx.output[index].value.to_sat();
    // the legacy leaves a change output out of what the fee is measured against
    let sent: u64 = outputs
        .iter()
        .enumerate()
        .filter(|(_, output)| !output.change)
        .map(|(index, _)| value_of(index))
        .sum();
    let percent = if sent > 0 {
        format!(" ({})", hundredths(fee, sent))
    } else {
        String::new()
    };
    // both pages start with the warnings of the transaction under a line "WARNING!"
    // (transaction.py:68-72, 97-99)
    let mut page = Vec::new();
    let mut page2 = Vec::new();
    if !review.warnings.is_empty() {
        for page in [&mut page, &mut page2] {
            page.push(format!("{WARNED}WARNING!"));
            page.extend(review.warnings.iter().map(|w| format!("{WARNED}{w}")));
        }
    }
    for (index, output) in outputs.iter().enumerate() {
        // a change output nothing is warned about needs no confirmation: it stays on the
        // page of the details (transaction.py:74-81)
        if output.change && output.warnings.is_empty() {
            continue;
        }
        page.push(format!("{} {unit} to", coins(value_of(index))));
        if !output.label.is_empty() {
            page.push(output.label.clone());
        }
        // the legacy groups the address in six characters, four groups to a line under a
        // label, three without one
        page.push(format_addr(
            &paid(network, &psbt.unsigned_tx.output[index].script_pubkey),
            6,
            if output.label.is_empty() { 3 } else { 4 },
        ));
        page.extend(output.warnings.iter().enumerate().map(|(at, warning)| {
            format!(
                "{WARNED}{}",
                if at == 0 {
                    format!("WARNING! {warning}")
                } else {
                    warning.clone()
                }
            )
        }));
    }
    if fee > 0 {
        page.push(format!("Fee: {fee} satoshi{percent}"));
    }

    page2.push(format!(
        "{} {}",
        count,
        if count == 1 { "INPUT" } else { "INPUTS" }
    ));
    for index in 0..count {
        let name = match spends[index] {
            Some(at) if wallets[at].signable => wallets[at].name.to_string(),
            Some(at) => format!("{} (watch-only)", wallets[at].name),
            None => String::from("Unknown wallet"),
        };
        page2.push(format!(
            "{index}: {} {unit} from {name}",
            coins(inputs[index].value.to_sat())
        ));
        let sequence = psbt.unsigned_tx.input[index].sequence.0;
        let version = psbt.unsigned_tx.version.0;
        page2.push(format!(
            "Seq: 0x{sequence:08X} ({})",
            sequence_text(sequence, version)
        ));
        if is_relative_locktime(sequence, version) {
            page2.push(relative_locktime(sequence));
        }
        if let Some((_, name)) = custom.iter().find(|(at, _)| *at == index) {
            page2.push((*name).to_string());
        }
    }
    let outputs_count = outputs.len();
    page2.push(format!(
        "{} {}",
        outputs_count,
        if outputs_count == 1 {
            "OUTPUT"
        } else {
            "OUTPUTS"
        }
    ));
    for (index, output) in outputs.iter().enumerate() {
        page2.push(format!(
            "{index}: {} {unit} to {}",
            coins(value_of(index)),
            output.label
        ));
        page2.push(format_addr(
            &paid(network, &psbt.unsigned_tx.output[index].script_pubkey),
            6,
            4,
        ));
        page2.extend(
            output
                .warnings
                .iter()
                .map(|warning| format!("{WARNED}{warning}")),
        );
    }
    if fee > 0 {
        page2.push(format!("Fee:  {fee} satoshi{percent}"));
    }
    page2.push(format!(
        "Transaction Version: {}",
        psbt.unsigned_tx.version.0
    ));
    let locktime = psbt.unsigned_tx.lock_time.to_consensus_u32();
    let every = psbt
        .unsigned_tx
        .input
        .iter()
        .all(|input| input.sequence == Sequence::MAX);
    if every {
        page2.push(format!("Locktime: {locktime}"));
        page2.push("All inputs have locktime disabled!".to_string());
    } else if locktime <= 499_999_999 {
        page2.push(format!("Locktime: {locktime} (Block Height)"));
    } else {
        page2.push(format!("Locktime: {locktime} (Timestamp)"));
        page2.push(utc(locktime));
    }
    review.page = page;
    review.page2 = page2;
    used
}

/// Blue Wallet names the keys of its wallets by a fingerprint of zeroes. The legacy
/// replaces it with the fingerprint of the device where the key is the device's at that
/// derivation (`fill_zero_fingerprint`), in the inputs and in the outputs: whether
/// anything was filled.
fn fill_zero_fingerprints(
    psbt: &mut Psbt,
    fingerprint: [u8; 4],
    derive_pubkey: &mut dyn FnMut(&[u32]) -> Result<bitcoin::PublicKey, String>,
) -> bool {
    let zero = Fingerprint::from([0; 4]);
    let mine = Fingerprint::from(fingerprint);
    let mut filled = false;
    for derivations in psbt
        .inputs
        .iter_mut()
        .map(|input| &mut input.bip32_derivation)
        .chain(
            psbt.outputs
                .iter_mut()
                .map(|output| &mut output.bip32_derivation),
        )
    {
        for (pubkey, (fp, derivation)) in derivations.iter_mut() {
            if *fp != zero {
                continue;
            }
            let derived = derive_pubkey(&steps(derivation));
            if derived.is_ok_and(|derived| derived.inner == *pubkey) {
                *fp = mine;
                filled = true;
            }
        }
    }
    filled
}

/// Whether a wallet places a scope of the PSBT (an input or an output) the way the legacy
/// `fill_scope` decides it: a derivation of the scope follows one of its keys, and the
/// script spent or paid is the one derived there. Answers the index and the branch.
fn places(
    secp: &Secp256k1<All>,
    descriptor: &Descriptor,
    derivations: &BTreeMap<PublicKey, (Fingerprint, DerivationPath)>,
    script: &ScriptBuf,
) -> Option<(u32, u32)> {
    derivations.values().find_map(|(fingerprint, derivation)| {
        let (index, branch) =
            descriptor.check_derivation_with(secp, fingerprint.to_bytes(), &steps(derivation))?;
        let derived = descriptor.derive_with(index, branch, secp).ok()?;
        (derived.script_pubkey == *script).then_some((index, branch))
    })
}

/// A derivation path as the device derives keys: hardened steps count from `0x80000000`.
fn steps(derivation: &DerivationPath) -> Vec<u32> {
    derivation
        .into_iter()
        .map(|step| match step {
            ChildNumber::Normal { index } => *index,
            ChildNumber::Hardened { index } => *index + 0x8000_0000,
        })
        .collect()
}

/// The inputs that carry a sighash type other than the default, with the name the legacy
/// gives the type; a type Bitcoin does not define is refused.
fn custom_sighash(psbt: &Psbt) -> Result<Vec<(usize, &'static str)>, String> {
    let mut custom = Vec::new();
    for (index, input) in psbt.inputs.iter().enumerate() {
        if let Some(found) = input.sighash_type {
            let found = found.to_u32();
            let name = match found {
                1 => continue,
                2 => "NONE",
                3 => "SINGLE",
                0x81 => "ALL | ANYONECANPAY",
                0x82 => "NONE | ANYONECANPAY",
                0x83 => "SINGLE | ANYONECANPAY",
                _ => return Err(refused(format!("Unknown sighash type: {found}!"))),
            };
            custom.push((index, name));
        }
    }
    Ok(custom)
}

#[cfg(test)]
mod tests;
