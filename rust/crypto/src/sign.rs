//! The review of a transaction and its signature. The PSBT the host sends is read once
//! per wallet of the device that has an input in it, each read against that wallet's
//! descriptor with the policy of the device flow; the lines of the two pages of the
//! confirmation are made from what was read; and the signature is given only to bytes
//! that were read again, the way they were read before the user saw them.
//!
//! What is shown follows the legacy `TransactionScreen`: the title says what each
//! wallet spends, the first page where the coins go and the fee, the second the inputs
//! and then the outputs in detail.

use alloc::collections::BTreeSet;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use bitcoin::psbt::Psbt;
use bitcoin::secp256k1::Secp256k1;
use bitcoin::Sequence;
use specte_model::{Review, Sighash};
use specte_wallet::descriptor::Descriptor;
use specte_wallet::network::Network;
use specte_wallet::psbt::{self, Signer};
use specte_wallet::signing::{Destination, Policy, Request};

use crate::{base64, refused, Loaded, Wallet};

/// A transaction read for the signature, bound to the bytes that were read.
pub struct Pending {
    /// The bytes of the PSBT as they were read.
    bytes: Vec<u8>,
    /// The network the request names, as the review read it.
    network: Network,
    /// The wallets that have an input in it, by name.
    wallets: Vec<String>,
    /// Every input was already signed when it came: the answer is the PSBT as it came.
    done: bool,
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

/// Reads the PSBT the host sent and makes what the screens before the signature show.
/// A request the device refuses to sign is an `Err`: an input of no wallet of the device,
/// one the wallet cannot read or sign, a type of sighash Bitcoin does not define.
pub fn review(
    wallets: &[Wallet],
    network: Network,
    text: &str,
) -> Result<(Review, Pending), String> {
    let bytes = base64::decode(text).ok_or_else(|| refused("PSBTError", "Invalid PSBT"))?;
    let psbt = psbt::decode(&bytes).map_err(|_| refused("PSBTError", "Invalid PSBT"))?;
    let inputs = psbt.inputs.len();
    if inputs == 0 {
        return Err(refused("WalletError", "No inputs!"));
    }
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
        only_custom_sighash: custom.len() == inputs,
        sighash_list: custom
            .iter()
            .map(|(index, name)| format!("Input {index}: {name}"))
            .collect::<Vec<_>>()
            .join("\n"),
        ..Review::default()
    };
    if signed == inputs {
        // the legacy asks whether to go on, and answers the PSBT as it came
        return Ok((
            review,
            Pending {
                bytes,
                network,
                wallets: Vec::new(),
                done: true,
            },
        ));
    }

    let secp = Secp256k1::new();
    let mut read = Vec::new();
    for wallet in wallets {
        let others = others_of(wallet, wallets);
        // at the review every standard type goes on: the user is asked, and the choice
        // is the policy at the signature
        let request = Request::parse_with(
            &secp,
            &bytes,
            &policy(&wallet.descriptor, &others, network, Sighash::Provided),
        )
        .map_err(|e| refused(e.class(), "Invalid PSBT"))?;
        // a wallet with no input in the transaction is not part of it, whatever it
        // would find in the outputs
        if request.summary().ours == 0 {
            continue;
        }
        if let Some(finding) = request.summary().denied() {
            return Err(refused(
                "WalletError",
                format!("{}: {}", finding.code, finding.detail),
            ));
        }
        read.push((wallet, request));
    }
    if read.is_empty() {
        return Err(refused(
            "WalletError",
            "nothing-to-sign: no input is the device's",
        ));
    }
    let known: BTreeSet<usize> = read
        .iter()
        .flat_map(|(_, request)| request.ours())
        .collect();
    review.unknown_wallet = (0..inputs).any(|index| !known.contains(&index));

    let unit = if network.is_main() { "BTC" } else { "tBTC" };
    let mut title = Vec::new();
    let mut ours = 0u64;
    for (wallet, request) in &read {
        let spending = request.summary().spending.to_sat();
        ours += spending;
        title.push(format!(
            "{} {unit}\nfrom \"{}\"",
            coins(spending),
            wallet.name
        ));
    }
    if review.unknown_wallet {
        let total: u64 = (0..inputs).filter_map(|index| spent(&psbt, index)).sum();
        title.push(format!(
            "{} {unit}\nfrom \"Unknown wallet\"",
            coins(total - ours)
        ));
    }
    review.summary = title.join("\n");

    let fee = read[0].1.summary().fee;
    let fee_text = fee.to_sat();
    let mut page = Vec::new();
    let mut sent = 0u64;
    for (index, output) in psbt.unsigned_tx.output.iter().enumerate() {
        // change of any wallet of the device needs no confirmation
        if read.iter().any(|(_, request)| {
            request.summary().payments[index].destination != Destination::External
        }) {
            continue;
        }
        sent += output.value.to_sat();
        page.push(format!("{} {unit} to", coins(output.value.to_sat())));
        page.push(paid(network, &psbt, index));
    }
    let percent = if sent > 0 {
        format!(" ({})", hundredths(fee_text, sent))
    } else {
        String::new()
    };
    page.push(format!("Fee: {fee_text} satoshi{percent}"));

    let mut page2 = Vec::new();
    page2.push(format!(
        "{} {}",
        inputs,
        if inputs == 1 { "INPUT" } else { "INPUTS" }
    ));
    for index in 0..inputs {
        let name = read
            .iter()
            .find(|(_, request)| request.ours().any(|ours| ours == index))
            .map(|(wallet, _)| wallet.name.as_str())
            .unwrap_or("Unknown wallet");
        let value = spent(&psbt, index)
            .ok_or_else(|| refused("WalletError", "Invalid PSBT: an input spends nothing known"))?;
        page2.push(format!("{index}: {} {unit} from {name}", coins(value)));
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
    let outputs = psbt.unsigned_tx.output.len();
    page2.push(format!(
        "{} {}",
        outputs,
        if outputs == 1 { "OUTPUT" } else { "OUTPUTS" }
    ));
    for (index, output) in psbt.unsigned_tx.output.iter().enumerate() {
        page2.push(format!(
            "{index}: {} {unit} to {}",
            coins(output.value.to_sat()),
            paid(network, &psbt, index)
        ));
    }
    page2.push(format!("Fee:  {fee_text} satoshi{percent}"));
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
    Ok((
        review,
        Pending {
            bytes,
            network,
            wallets: read.iter().map(|(wallet, _)| wallet.name.clone()).collect(),
            done: false,
        },
    ))
}

/// Signs the transaction that was read, under what the user chose: the PSBT as it was
/// read, with a signature on every input of every wallet of the device, base64. It is
/// the serialization of the `bitcoin` crate, not the one of the legacy (which strips what
/// it does not need): the signatures are the same.
pub fn sign(
    key: &Loaded,
    wallets: &[Wallet],
    pending: Pending,
    sighash: Sighash,
) -> Result<String, String> {
    if pending.done {
        return Ok(base64::encode(&pending.bytes));
    }
    let secp = Secp256k1::new();
    let signer =
        Signer::new_with(&secp, &key.root).map_err(|e| refused(e.class(), "Keystore error"))?;
    let Pending {
        bytes,
        network,
        wallets: names,
        ..
    } = pending;
    let mut bytes = bytes;
    let mut signatures = 0;
    for name in &names {
        let Some(wallet) = wallets.iter().find(|wallet| &wallet.name == name) else {
            continue;
        };
        // read again, against the bytes as they are now: the signature is bound to what
        // the review read (the first wallet signs the bytes the host sent, and the
        // next ones what the earlier ones signed, each against its own policy)
        let others = others_of(wallet, wallets);
        let request = Request::parse_with(
            &secp,
            &bytes,
            &policy(&wallet.descriptor, &others, network, sighash),
        )
        .map_err(|e| refused(e.class(), "Invalid PSBT"))?;
        if let Some(finding) = request.summary().denied() {
            // "Only sign ALL" took every input of this wallet: nothing of it is signed
            if finding.code == "nothing-to-sign" {
                continue;
            }
            return Err(refused(
                "WalletError",
                format!("{}: {}", finding.code, finding.detail),
            ));
        }
        let signed = request
            .authorize()
            .map_err(|denied| {
                refused(
                    "WalletError",
                    format!("{}: {}", denied.finding.code, denied.finding.detail),
                )
            })?
            .sign(&signer, &secp)
            .map_err(|_| refused("AppError", "We didn't add any signatures!"))?;
        signatures += signed.signatures.len();
        bytes = psbt::encode(&signed.psbt);
    }
    if signatures == 0 {
        return Err(refused("WalletError", "We didn't add any signatures!\n\nMaybe you forgot to import the wallet?\n\nScan the wallet descriptor to import it."));
    }
    Ok(base64::encode(&bytes))
}

/// The other wallets of the device, for the policy of one of them.
fn others_of<'a>(wallet: &'a Wallet, wallets: &'a [Wallet]) -> Vec<&'a Descriptor> {
    wallets
        .iter()
        .filter(|other| !core::ptr::eq(&other.descriptor, &wallet.descriptor))
        .map(|other| &other.descriptor)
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
                0 | 1 => continue,
                2 => "NONE",
                3 => "SINGLE",
                0x81 => "ALL | ANYONECANPAY",
                0x82 => "NONE | ANYONECANPAY",
                0x83 => "SINGLE | ANYONECANPAY",
                _ => {
                    return Err(refused(
                        "WalletError",
                        format!("Unknown sighash type: {found}!"),
                    ))
                }
            };
            custom.push((index, name));
        }
    }
    Ok(custom)
}

/// What an input spends, from the utxo the PSBT names for it.
fn spent(psbt: &Psbt, index: usize) -> Option<u64> {
    let input = &psbt.inputs[index];
    if let Some(output) = &input.witness_utxo {
        return Some(output.value.to_sat());
    }
    let previous = psbt.unsigned_tx.input[index].previous_output.vout as usize;
    input
        .non_witness_utxo
        .as_ref()?
        .output
        .get(previous)
        .map(|output| output.value.to_sat())
}

/// An amount in coins, with the eight decimals of the legacy.
fn coins(sat: u64) -> String {
    format!("{}.{:08}", sat / 100_000_000, sat % 100_000_000)
}

/// `part` of `whole` in percent, with two decimals, the way the legacy prints the fee.
fn hundredths(part: u64, whole: u64) -> String {
    let percent = (u128::from(part) * 10_000 * 2 + u128::from(whole)) / (u128::from(whole) * 2);
    format!("{}.{:02}%", percent / 100, percent % 100)
}

/// Where an output goes, as the legacy prints it: the address, or the script when it has
/// none, or that it is data.
fn paid(network: Network, psbt: &Psbt, index: usize) -> String {
    let script = &psbt.unsigned_tx.output[index].script_pubkey;
    if let Ok(address) = network.address(script) {
        return address.to_string();
    }
    if script.is_op_return() {
        return String::from("unspendable data");
    }
    format!("script {}", script.to_hex_string())
}

/// What a sequence number means, as the legacy prints it under an input.
fn sequence_text(sequence: u32, version: i32) -> &'static str {
    match sequence {
        0xFFFF_FFFF => "Locktime disabled",
        0xFFFF_FFFE => "RBF \"disabled\"",
        0xFFFF_FFFD => "RBF enabled",
        _ if is_relative_locktime(sequence, version) => "Relative Locktime",
        _ => "Non-standard",
    }
}

/// Whether a sequence number is a relative locktime (BIP-68): only from version 2 of
/// the transaction on, and without its most significant bit.
fn is_relative_locktime(sequence: u32, version: i32) -> bool {
    version >= 2 && sequence <= 0xEFFF_FFFF && (sequence | 0x0040_FFFF) == 0x0040_FFFF
}

/// A relative locktime in words, as the legacy prints it: in blocks, or in units of 512
/// seconds, the days, hours, minutes and seconds it is.
fn relative_locktime(sequence: u32) -> String {
    if sequence & 0x0040_0000 == 0 {
        return format!(
            "{sequence} {}",
            if sequence == 1 { "block" } else { "blocks" }
        );
    }
    let seconds = u64::from(sequence & 0xFFFF) * 512;
    let parts = [
        (seconds / 86_400, "day"),
        ((seconds / 3_600) % 24, "hour"),
        ((seconds / 60) % 60, "minute"),
        (seconds % 60, "second"),
    ]
    .into_iter()
    .filter(|(amount, _)| *amount > 0)
    .map(|(amount, unit)| format!("{amount} {unit}{}", if amount == 1 { "" } else { "s" }))
    .collect::<Vec<_>>();
    match parts.as_slice() {
        [first @ .., last] if first.len() >= 3 => format!("{}\n{last}", first.join(", ")),
        _ => parts.join(", "),
    }
}

/// A Unix timestamp as the legacy prints a locktime: `YYYY-MM-DD HH:MM:SS UTC`, with
/// the calendar of the days from 1970 (Howard Hinnant's `civil_from_days`).
fn utc(seconds: u32) -> String {
    let (days, of_day) = (i64::from(seconds / 86_400), seconds % 86_400);
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1_460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = yoe + era * 400 + i64::from(month <= 2);
    format!(
        "{year:04}-{month:02}-{day:02} {:02}:{:02}:{:02} UTC",
        of_day / 3_600,
        (of_day / 60) % 60,
        of_day % 60
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The formats of the legacy screens.
    #[test]
    fn amounts_are_printed_as_the_legacy_prints_them() {
        assert_eq!(coins(0), "0.00000000");
        assert_eq!(coins(98_998_026), "0.98998026");
        assert_eq!(coins(21_000_000 * 100_000_000), "21000000.00000000");
        assert_eq!(hundredths(11_139, 10_000_000), "0.11%");
        assert_eq!(hundredths(1, 4), "25.00%");
        assert_eq!(hundredths(2, 3), "66.67%");
        assert_eq!(hundredths(1, 8), "12.50%");
    }

    /// The sequence numbers the legacy names, and the relative locktimes in words.
    #[test]
    fn sequences_are_named() {
        assert_eq!(sequence_text(0xFFFF_FFFF, 2), "Locktime disabled");
        assert_eq!(sequence_text(0xFFFF_FFFE, 2), "RBF \"disabled\"");
        assert_eq!(sequence_text(0xFFFF_FFFD, 2), "RBF enabled");
        assert_eq!(sequence_text(0x0040_0001, 2), "Relative Locktime");
        // not before version 2 of the transaction
        assert_eq!(sequence_text(0x0040_0001, 1), "Non-standard");
        assert_eq!(sequence_text(1, 2), "Relative Locktime");
        assert_eq!(sequence_text(0x8000_0001, 2), "Non-standard");
        assert_eq!(relative_locktime(0x0040_0001), "8 minutes, 32 seconds");
        assert_eq!(relative_locktime(10), "10 blocks");
        assert_eq!(relative_locktime(1), "1 block");
        // 0x100 units of 512 seconds: 131072 seconds, four parts over two lines
        assert_eq!(
            relative_locktime(0x0040_0100),
            "1 day, 12 hours, 24 minutes\n32 seconds"
        );
    }

    /// The dates the legacy prints for a locktime that is a timestamp.
    #[test]
    fn timestamps_are_dates() {
        assert_eq!(utc(0), "1970-01-01 00:00:00 UTC");
        assert_eq!(utc(500_000_000), "1985-11-05 00:53:20 UTC");
        assert_eq!(utc(1_000_000_000), "2001-09-09 01:46:40 UTC");
    }

    /// The policy of the device flow, under both choices.
    #[test]
    fn the_policy_follows_the_choice() {
        let descriptor = Descriptor::parse_wallet(&format!("wpkh({}/0/*)", crate::tests::TPUB44))
            .expect("descriptor");
        let both = policy(&descriptor, &[], Network::Regtest, Sighash::Provided);
        assert!(
            both.allow_foreign_inputs && both.allow_unusual_sighash && !both.skip_unusual_sighash
        );
        assert!(both.other_wallets.is_empty());
        let only_all = policy(&descriptor, &[], Network::Regtest, Sighash::DefaultOnly);
        assert!(
            only_all.allow_foreign_inputs
                && !only_all.allow_unusual_sighash
                && only_all.skip_unusual_sighash
        );
    }
}
