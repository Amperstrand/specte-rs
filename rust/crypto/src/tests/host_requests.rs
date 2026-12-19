//! Host command table tests: `xpub`, `getrandom`, and requests outside the table.

use super::*;

/// The extended key is read at the path the host sends, in the version of the network
/// of the request; the notation with `'` is the one with `h`.
#[test]
fn the_xpub_is_read_at_the_path_with_the_version_of_the_network() {
    let crypto = loaded(Network::Regtest);
    assert_eq!(
        said(crypto.answer("xpub", "m/44h/1h/0h", "regtest")),
        ok(TPUB44)
    );
    assert_eq!(
        said(crypto.answer("xpub", "m/44'/1'/0'", "regtest")),
        ok(TPUB44)
    );
    assert_eq!(
        said(crypto.answer("xpub", "44h/1h/0h", "regtest")),
        ok(TPUB44)
    );
    assert_eq!(said(crypto.answer("xpub", "m/44h/1h/0h", "")), ok(TPUB44));
    // the request is stripped as the legacy strips bytes: the whitespace of ASCII,
    // a vertical tab included
    assert_eq!(
        said(crypto.answer("xpub", " m/44h/1h/0h \n", "")),
        ok(TPUB44)
    );
    assert_eq!(
        said(crypto.answer("xpub", "\x0bm/44h/1h/0h\x0c", "")),
        ok(TPUB44)
    );
    // a space that is not of ASCII is not stripped, and makes the path invalid
    assert_eq!(
        said(crypto.answer("xpub", "\u{a0}m/44h/1h/0h", "")),
        err("error: Invalid path: \"\u{a0}m/44h/1h/0h\"")
    );
    // the same key with the version of mainnet: the account key with the four
    // version bytes of `xpub`, encoded with `base58check` in Python
    assert_eq!(
        said(crypto.answer("xpub", "m/44h/1h/0h", "main")),
        ok("xpub6BhcvYN2qwQKRviMKKBTfRcK1RmCTmM7JHsg67r3rwvymhUEt8gPHhnkugQaQ7UN8M5FfhEUfyVuSaK5fQzfUpvAcCxN4bAT9jyySbPGsTs")
    );
    assert_eq!(
        said(crypto.answer("xpub", "m/44x", "regtest")),
        err("error: Invalid path: \"m/44x\"")
    );
    // the device says whether it is locked before it reads the path, as the legacy does
    let locked = RealCrypto::new(Network::Regtest);
    assert_eq!(
        said(locked.answer("xpub", "m/44x", "regtest")),
        err("error: Device is locked")
    );
}

/// `getrandom` answers what the source gives, in hex: 32 bytes by default, a thousand at most.
#[test]
fn getrandom_answers_hex_within_the_limits() {
    let crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(Fixed((0u8..=32).collect())));
    assert_eq!(
        said(crypto.answer("getrandom", "", "")),
        ok("000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f")
    );
    assert_eq!(said(crypto.answer("getrandom", "4", "")), ok("00010203"));
    assert_eq!(said(crypto.answer("getrandom", "0", "")), ok(""));
    assert_eq!(
        said(crypto.answer("getrandom", "-1", "")),
        err("error: Seriously? -1 bytes? No...")
    );
    assert_eq!(
        said(crypto.answer("getrandom", "1001", "")),
        err("error: Sorry, 1k bytes max.")
    );
    // what is not a count asks for the default, as the legacy reads it
    let default = said(crypto.answer("getrandom", "", "")).1;
    assert_eq!(said(crypto.answer("getrandom", "lots", "")), ok(&default));
    assert_eq!(said(crypto.answer("getrandom", "5.5", "")), ok(&default));
    // a number too long for any count is past a limit, and over the negative one
    // keeps its digits in the line
    let long = "9".repeat(40);
    assert_eq!(
        said(crypto.answer("getrandom", &long, "")),
        err("error: Sorry, 1k bytes max.")
    );
    assert_eq!(
        said(crypto.answer("getrandom", &format!("-{long}"), "")),
        err(&format!("error: Seriously? -{long} bytes? No..."))
    );
    assert_eq!(
        said(crypto.answer("getrandom", " 12 ", "")),
        ok(&default[..24])
    );
    assert_eq!(
        said(RealCrypto::new(Network::Regtest).answer("getrandom", "", "")),
        err("error: Device has no source of entropy")
    );
}

/// What has a screen the model opens is not answered from the table; what is of
/// another build is refused by name; what no app knows is the legacy's own refusal.
#[test]
fn the_requests_outside_the_table_are_refused() {
    let crypto = loaded(Network::Regtest);
    for command in ["signmessage", "slip77", "showaddr", "verify_address"] {
        assert_eq!(
            said(crypto.answer(command, "", "")),
            err("error: the device asks before it answers this"),
            "{command}"
        );
    }
    for command in ["set_mnemonic", "addasset", "dumpassets"] {
        assert_eq!(
            said(crypto.answer(command, "", "")),
            err("error: not in this build"),
            "{command}"
        );
    }
    // the backup is the model's (it loads the words itself): the wallet knows no
    // command of that name
    assert_eq!(
        said(crypto.answer("backup", "", "")),
        err("error: Can't find matching app for this request:\n\n b''")
    );
    // no app knows it: the legacy says so, and shows what is left of the request after
    // its door of the mnemonic read 240 bytes (src/specter.py:653, :707)
    assert_eq!(
        said(crypto.answer("nonsense", "", "")),
        err("error: Can't find matching app for this request:\n\n b''")
    );
    assert_eq!(
        said(crypto.answer("sign", "cHNidP8B", "")),
        err("error: Can't find matching app for this request:\n\n b''")
    );
    // the request is made one again, as the host sent it: the hundred bytes that follow
    // its 240th
    assert_eq!(
        said(crypto.answer("nonsense", &format!("{}left of it", "x".repeat(231)), "")),
        err("error: Can't find matching app for this request:\n\n b'left of it'")
    );
}
