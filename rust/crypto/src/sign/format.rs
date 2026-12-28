use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;

use bitcoin::ScriptBuf;
use specte_wallet::network::Network;

/// An amount in coins, with the eight decimals of the legacy.
pub(super) fn coins(sat: u64) -> String {
    format!("{}.{:08}", sat / 100_000_000, sat % 100_000_000)
}

/// `part` of `whole` in percent, with two decimals the way the legacy prints the fee on
/// its screen: `%.2f` of MicroPython on the float Python's division makes (`fee * 100 /
/// amount`). MicroPython makes the digits one by one from the float and rounds what is
/// left after the last one up when it is a half or more, where Python on a host rounds an
/// exact half to the even digit: 3.125 is `3.13` on the device.
pub(super) fn hundredths(part: u64, whole: u64) -> String {
    let percent = if whole == 0 {
        0.0
    } else {
        (u128::from(part) * 100) as f64 / whole as f64
    };
    format!("{}%", printed(percent))
}

/// The powers of ten MicroPython scales a float with (`g_pos_pow`, `g_neg_pow` of its
/// `formatfloat.c`), with the bit of the decimal exponent each one stands for.
const POWERS: [(f64, f64, i32); 9] = [
    (1e256, 1e-256, 256),
    (1e128, 1e-128, 128),
    (1e64, 1e-64, 64),
    (1e32, 1e-32, 32),
    (1e16, 1e-16, 16),
    (1e8, 1e-8, 8),
    (1e4, 1e-4, 4),
    (1e2, 1e-2, 2),
    (1e1, 1e-1, 1),
];

/// `%.2f` of MicroPython for a float that is zero or more (`mp_format_float` of its
/// `formatfloat.c`): the same operations in the same order, so the figure is the one the
/// device prints. Up to the percent of `u64::MAX` satoshi in one: 22 digits before the
/// point.
fn printed(f: f64) -> String {
    if f == 0.0 {
        return String::from("0.00");
    }
    let mut out = [0u8; 40];
    let mut at = 0usize;
    // the decimal exponent, where the point goes, and how many digits follow the first
    let mut f = f;
    let (e, dec, digits): (i32, i32, i32) = if f < 1.0 {
        // the digit before the point is a zero, or a one for what rounds to one
        let first = if f >= 0.999_999_999_995 { b'1' } else { b'0' };
        let mut e = 0;
        for (pos, neg, bit) in POWERS {
            if neg > f {
                e += bit;
                f *= pos;
            }
        }
        if f < 1.0 {
            if f >= 0.999_999_999_995 {
                f = 1.0;
            } else {
                e += 1;
                f *= 10.0;
            }
        }
        out[at] = first;
        at += 1;
        out[at] = b'.';
        at += 1;
        // the zeros between the point and the first digit take digits away
        let mut digits = 2;
        loop {
            e -= 1;
            if e == 0 || digits == 0 {
                break;
            }
            out[at] = b'0';
            at += 1;
            digits -= 1;
        }
        (e, -1, digits)
    } else {
        let mut e = 0;
        for (pos, neg, bit) in POWERS {
            if pos <= f {
                e += bit;
                f *= neg;
            }
        }
        // a float on the edge of a power of ten may still be ten or more
        if f as i32 >= 10 {
            e += 1;
            f *= 0.1;
        }
        (e, e, 2 + e + 1)
    };
    let mut dec = dec;
    // the digits: one out of the float at a time, the point where it falls
    for _ in 0..digits {
        let digit = f as i32;
        out[at] = b'0' + digit as u8;
        at += 1;
        if dec == 0 {
            out[at] = b'.';
            at += 1;
        }
        dec -= 1;
        f -= digit as f64;
        f *= 10.0;
    }
    // what is left rounds the last digit up when it is a half or more
    if e <= digits && f >= 5.0 {
        let mut i = at - 1;
        loop {
            if out[i] == b'.' {
                i -= 1;
                continue;
            }
            if out[i] < b'9' {
                out[i] += 1;
                break;
            }
            out[i] = b'0';
            if i == 0 {
                break;
            }
            i -= 1;
        }
        if out[i] == b'0' {
            // carried past the first digit: a one goes before it
            out.copy_within(i..at, i + 1);
            out[i] = b'1';
            at += 1;
        }
    }
    String::from_utf8(out[..at].to_vec()).expect("digits")
}

/// An address or a script as the legacy writes it (`separate` and `format_addr` of its GUI,
/// src/gui/common.py:195-210): in groups of six characters, `words` groups to a line, the lines
/// of one label, the last group and the last line padded with spaces to their length. It is
/// one line of the page, which breaks it where it carries a line break ([`page_rows`]): what
/// the device says of the screen is the label the legacy's simulator lists.
pub(super) fn format_addr(text: &str, words: usize) -> String {
    fn separate(text: &str, letters: usize, separator: &str) -> String {
        let chars: Vec<char> = text.chars().collect();
        let letters = letters.max(1);
        let mut out = chars
            .chunks(letters)
            .map(|group| group.iter().collect::<String>())
            .collect::<Vec<_>>()
            .join(separator);
        let rest = chars.len() % letters;
        if rest > 0 {
            out.push_str(&" ".repeat(letters - rest));
        }
        out
    }
    separate(&separate(text, 6, " "), words * 7, "\n")
}

/// Where an output goes, as the legacy prints it: the address, or the bytes of the
/// script where it has none.
pub(super) fn paid(network: Network, script: &ScriptBuf) -> String {
    match network.address(script) {
        Ok(address) => address.to_string(),
        Err(_) => script.to_hex_string(),
    }
}

/// What a sequence number means, as the legacy prints it under an input.
pub(super) fn sequence_text(sequence: u32, version: i32) -> &'static str {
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
pub(super) fn is_relative_locktime(sequence: u32, version: i32) -> bool {
    version >= 2 && sequence <= 0xEFFF_FFFF && (sequence | 0x0040_FFFF) == 0x0040_FFFF
}

/// A relative locktime in words, as the legacy prints it: in blocks, or in units of 512
/// seconds, the days, hours, minutes and seconds it are, over two lines where there are
/// all four.
pub(super) fn relative_locktime(sequence: u32) -> String {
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
    if parts.len() < 4 {
        parts.join(", ")
    } else {
        format!("{},\n{}", parts[..3].join(", "), parts[3..].join(", "))
    }
}

/// A Unix timestamp as the legacy prints a locktime: `YYYY-MM-DD HH:MM:SS UTC`, with
/// the calendar of the days from 1970 (Howard Hinnant's `civil_from_days`).
pub(super) fn utc(seconds: u32) -> String {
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
