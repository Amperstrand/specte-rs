use super::*;

/// The title names every wallet while they are few, and counts the rest: the title
/// stands above the page, and a title of many wallets would push its rows off the screen.
#[test]
fn the_title_names_four_wallets_at_most_and_counts_the_others() {
    fn wallet(name: &'static str) -> (Option<&'static str>, u64) {
        (Some(name), 100_000)
    }
    let unknown: (Option<&'static str>, u64) = (None, 100_000);
    assert_eq!(
        summary([wallet("Default")].into_iter(), false),
        "0.00100000 tBTC\nfrom \"Default\""
    );
    assert_eq!(
        summary([wallet("Default"), unknown].into_iter(), true),
        "0.00100000 BTC\nfrom \"Default\"\n0.00100000 BTC\nfrom \"Unknown wallet\""
    );
    let four = "0.00100000 tBTC\nfrom \"W1\"\n0.00100000 tBTC\nfrom \"W2\"\n0.00100000 tBTC\nfrom \"W3\"\n0.00100000 tBTC\nfrom \"W4\"";
    assert_eq!(
        summary(
            [wallet("W1"), wallet("W2"), wallet("W3"), wallet("W4")].into_iter(),
            false
        ),
        four
    );
    assert_eq!(
        summary(
            [
                wallet("W1"),
                wallet("W2"),
                wallet("W3"),
                wallet("W4"),
                unknown,
                wallet("W6")
            ]
            .into_iter(),
            false
        ),
        format!("{four}\n... and 2 more wallets")
    );
}

/// The formats of the legacy screens: amounts in coins, and the fee in percent of
/// what is sent with two decimals, as MicroPython prints it (`%.2f`, checked against
/// its interpreter on 27,698 pairs): 3.125 % and 0.125 % are rounded up on the
/// device, where Python on a host rounds them to the even digit.
#[test]
fn amounts_are_printed_as_the_legacy_prints_them() {
    assert_eq!(coins(0), "0.00000000");
    assert_eq!(coins(98_998_026), "0.98998026");
    assert_eq!(coins(21_000_000 * 100_000_000), "21000000.00000000");
    assert_eq!(hundredths(11_139, 10_000_000), "0.11%");
    assert_eq!(hundredths(1, 4), "25.00%");
    assert_eq!(hundredths(2, 3), "66.67%");
    assert_eq!(hundredths(1, 8), "12.50%");
    // the exact ties of the device
    assert_eq!(hundredths(1, 32), "3.13%");
    assert_eq!(hundredths(1, 800), "0.13%");
    assert_eq!(hundredths(1_000, 160_000), "0.63%");
    assert_eq!(hundredths(750, 1_000_000), "0.08%");
    // not exact in floating point: the float of the division rounds up where the
    // exact quotient would be a tie
    assert_eq!(hundredths(1, 4_000), "0.03%");
    assert_eq!(hundredths(1, 20_000), "0.01%");
    assert_eq!(hundredths(1, 2_400), "0.04%");
    for (part, whole, printed) in [
        (29, 3_000, "0.97%"),
        (1, 160_000, "0.00%"),
        (3, 400, "0.75%"),
        (1, 80, "1.25%"),
        (1, 110, "0.91%"),
        (11, 1_200, "0.92%"),
        (12_345, 999_999, "1.23%"),
        (1, 3, "33.33%"),
        (99_999, 100_000, "100.00%"),
        (1, 1 << 63, "0.00%"),
        (5, 7, "71.43%"),
        (2_100_000_000_000_000, 2_100_000_000_000_000, "100.00%"),
        (2_099_999_999_999_999, 2_100_000_000_000_000, "100.00%"),
        (123_456_789, 987_654_321, "12.50%"),
        (0, 5, "0.00%"),
    ] {
        assert_eq!(hundredths(part, whole), printed, "{part} of {whole}");
    }
    // nothing to measure the fee against: nothing in percent
    assert_eq!(hundredths(1, 0), "0.00%");
}

/// An address as the pages of the wallet write it: `format_addr` of the model (the legacy's
/// `format_addr`, src/gui/common.py:195-210) with the two numbers of the legacy, six characters
/// to a group and `words` groups to a line; the lines of one label, the last group and the last
/// line padded.
#[test]
fn addresses_are_grouped_as_the_legacy_groups_them() {
    let address = "bcrt1qvux25709r4uw6rzc8wyl7wwecjdhrx08uce287";
    assert_eq!(
        format_addr(address, 6, 3),
        format!(
            "bcrt1q vux257 09r4uw \n6rzc8w yl7wwe cjdhrx \n08uce2 87{}",
            " ".repeat(12)
        )
    );
    assert_eq!(
        format_addr(address, 6, 4),
        format!(
            "bcrt1q vux257 09r4uw 6rzc8w \nyl7wwe cjdhrx 08uce2 87{}",
            " ".repeat(5)
        )
    );
    assert_eq!(
        format_addr("6a0568656c6c6f", 6, 4),
        format!("6a0568 656c6c 6f{}", " ".repeat(12))
    );
    assert_eq!(
        format_addr("short", 6, 3),
        format!("short{}", " ".repeat(16))
    );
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
    // 0x100 units of 512 seconds: 131072 seconds, four parts, the last on its own line
    assert_eq!(
        relative_locktime(0x0040_0100),
        "1 day, 12 hours, 24 minutes,\n32 seconds"
    );
}

/// The dates the legacy prints for a locktime that is a timestamp.
#[test]
fn timestamps_are_dates() {
    assert_eq!(utc(0), "1970-01-01 00:00:00 UTC");
    assert_eq!(utc(500_000_000), "1985-11-05 00:53:20 UTC");
    assert_eq!(utc(1_000_000_000), "2001-09-09 01:46:40 UTC");
}
