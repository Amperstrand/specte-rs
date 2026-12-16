//! A PSBT in Legacy BC-UR over USB, read as the wallets app of the legacy reads it
//! (`SIGN_BCUR`, src/apps/wallets/manager.py:226-248): a code its decoder decodes is
//! decoded, a code it refuses is refused with the line of the host, and the PSBT is reviewed
//! and signed as the same PSBT in base64 is, on the same pages, with the signature the legacy
//! recorded. What the wallet makes of each request of the table below is what the code of the
//! legacy made of it, run read-only on the same requests for this review (its `bcur.py`,
//! under MicroPython and under CPython). The code the panel of the legacy showed is in the
//! atlas (`rust/qr-encode/tests/support/legacy_frames.rs`), and is read here as it is.

#[allow(dead_code)]
mod atlas {
    include!("../../qr-encode/tests/support/legacy_frames.rs");
}
#[allow(dead_code)]
mod support {
    include!("../../model/tests/support/commands.rs");
}

use base64::engine::general_purpose::STANDARD;
use base64::Engine as _;
use bitcoin::psbt::Psbt;
use specte_crypto::{OsEntropy, RealCrypto};
use specte_model::{Clock, Crypto, Sighash, Spec, SystemClock};
use specte_qr_encode::{CryptoPsbtEncoder, LegacyBcurEncoder, PsbtQrDecoder};
use specte_wallet::network::Network;
use specte_wallet::psbt;
use support::{asked, at, Place};

/// The spec of the model, where the recorded answers are.
const SPEC: &str = include_str!("../../model/spec.json");

/// The test mnemonic of the spec.
const WORDS: &str =
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

/// The code the encoder of the legacy makes for the PSBT of the example of `sign`, without
/// `UR:BYTES/` (`bcur_encode`, f469-disco/libs/common/bcur.py:237-245).
const LEGACY_CODE: &str = concat!(
    "TYQ3WURNVF607QGQWYPQQQQQQYZE5G8UV0H2FQX3CMDZ3T8E9E8RW4LL8U2E0YXRUGGD44T60ZVA",
    "KQQQQQQQPL0LLLLSYP74F5ZSQQQQQQTQQ9ZNXLTM6M2JP0LM3AMHFUEYGLH4G66LHWVQJ6VQQQQQ",
    "QQQPVQQ59SF2Z3X74JFVDCM7EZJLD4SHCRS9K84YQQQQQQQQQYQ37Z5HUCZSQQQQQQTQQ9P0XJ4P",
    "EUQ22WC9TG535QA8630S56VGK53ZQCP46J0VE42DQZV7GDNKYA785M2XYHTPRK5G5H05N0U4Z7NH",
    "JXNH0FGCW0ZA5ZJ5QQQGQQGQQZQQQQQQSQQSQQQQQQQQQQQQYGPQXWK6ALCPSWRM7558TN7S4QHL",
    "995Q7PPWZ5QSEDDHZ6EFWEEKDXPKRPEUTKS22SQQPQQPQQQGQQQQQZQQZQQQQQPQQQQQQQQQRMUS",
    "Z6",
);

/// The digest the legacy makes with it.
const LEGACY_DIGEST: &str = "C2T6E7JWR743HTHXTEHLE6UMAY3FKXRLSH7ZK69YWHJ2P37XUPDSCPC6AY";

/// The `request` of the example of `sign`: the PSBT in base64.
fn request() -> String {
    let spec = serde_json::from_str::<serde_json::Value>(SPEC).expect("spec");
    spec["commands"]["sign"]["example"]["request"]
        .as_str()
        .expect("request")
        .strip_prefix("sign ")
        .expect("the command word")
        .to_string()
}

/// The `response` of the example of `sign`: what the legacy answered.
fn recorded() -> String {
    let spec = serde_json::from_str::<serde_json::Value>(SPEC).expect("spec");
    spec["commands"]["sign"]["example"]["response"]
        .as_str()
        .expect("response")
        .to_string()
}

/// The wallet with the key of the test mnemonic, on regtest as the stories are.
fn wallet() -> RealCrypto {
    let mut crypto = RealCrypto::with_entropy(Network::Regtest, Box::new(OsEntropy));
    crypto.load_words(WORDS).expect("loaded");
    crypto
}

/// Signs what the wallet read last, as a caller that has no confirmation of its own names
/// it: by the digest the review gave.
fn sign(crypto: &mut RealCrypto, sighash: Sighash) -> Result<String, String> {
    crypto.sign(sighash, crypto.held().unwrap_or([0; 32]))
}

fn read(base64: &str) -> Psbt {
    psbt::decode_base64(base64).expect("a PSBT in base64")
}

/// The signatures of the inputs of a PSBT, in their order.
fn signatures(psbt: &Psbt) -> Vec<Vec<bitcoin::ecdsa::Signature>> {
    psbt.inputs
        .iter()
        .map(|input| input.partial_sigs.values().cloned().collect())
        .collect()
}

fn unhex(text: &str) -> Vec<u8> {
    text.as_bytes()
        .chunks(2)
        .map(|pair| {
            u8::from_str_radix(std::str::from_utf8(pair).expect("hex"), 16)
                .expect("a byte is two hex digits")
        })
        .collect()
}

fn real(_: &Spec) -> Box<dyn Crypto> {
    Box::new(RealCrypto::with_entropy(
        Network::Regtest,
        Box::new(OsEntropy),
    ))
}

fn clock() -> Box<dyn Clock> {
    Box::new(SystemClock)
}

/// The code with its last character changed for another of the code: a code read wrong.
fn flip_last(code: &str) -> String {
    let mut code = code.to_string();
    let last = code.pop().expect("a code is not empty");
    code.push(if last == 'Q' { 'P' } else { 'Q' });
    code
}

/// What the wallets app of the legacy makes of a request, as its own code answered when it
/// was run read-only on the request.
#[derive(Debug)]
enum Legacy {
    /// Its decoder wrote these bytes.
    Decoded(Vec<u8>),
    /// Its decoder raised: the host answers without the text of it.
    Refused,
}

/// A row of the table: what the request is; what comes between `UR:BYTES/` and the code;
/// where the code starts and how much of it the request has; where something is put in it,
/// and what; what comes after it; and the case of the code (as it is, lower, or one
/// character of each).
type Row<'a> = (
    &'a str,
    &'a str,
    usize,
    usize,
    usize,
    &'a str,
    &'a str,
    u8,
    Legacy,
);

/// The request of a row.
fn request_of(row: &Row<'_>) -> String {
    let (_, before, skip, take, at, put, after, case, _) = row;
    // the last part of a code in parts is shorter than the others
    let rest = &LEGACY_CODE[*skip..];
    let part = &rest[..(*take).min(rest.len())];
    let part = match case {
        1 => part.to_ascii_lowercase(),
        2 => part
            .char_indices()
            .map(|(i, c)| {
                if i % 2 == 1 {
                    c.to_ascii_lowercase()
                } else {
                    c
                }
            })
            .collect::<String>(),
        _ => part.to_string(),
    };
    format!(
        "UR:BYTES/{before}{}{put}{}{after}",
        &part[..*at],
        &part[*at..]
    )
}

/// Every request of the table is one the wallets app of the legacy takes as a code
/// (`parse_stream`, src/apps/wallets/manager.py:170-174), and the wallet makes of it what
/// the wallets app made: the PSBT where its decoder wrote the PSBT, and `Unknown error`
/// where its decoder raised, whatever it raised.
#[test]
fn the_wallet_makes_of_a_request_what_the_wallets_app_of_the_legacy_makes() {
    let psbt = STANDARD.decode(request()).expect("base64");
    let table: Vec<Row<'_>> = vec![
        // what the request is, what comes before the code, where the code starts, how much
        // of it there is, where something is put in it, what is put in, what comes after, and
        // the case of the code (0 as it is, 1 lower, 2 one of each)
        (
            "the code",
            "",
            0,
            458,
            0,
            "",
            "",
            0,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "the code and the digest of the whole before it",
            "C2T6E7JWR743HTHXTEHLE6UMAY3FKXRLSH7ZK69YWHJ2P37XUPDSCPC6AY/",
            0,
            458,
            0,
            "",
            "",
            0,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "a slash alone before the code (no digest)",
            "/",
            0,
            458,
            0,
            "",
            "",
            0,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "the digest of other bytes before the code",
            "CF6VSP428PWGAA5NCF7FFZN0X2GRRGY3HQPN4LAUHN0KLU3R80TQP6NYRJ/",
            0,
            458,
            0,
            "",
            "",
            0,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "a digest that is no bech32 (b, 58 times) before the code",
            "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb/",
            0,
            458,
            0,
            "",
            "",
            0,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "a digest that is no bech32 (1, 58 times) before the code",
            "1111111111111111111111111111111111111111111111111111111111/",
            0,
            458,
            0,
            "",
            "",
            0,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "69 characters before the code: the slash is the 70th byte after UR:BYTES/",
            "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb/",
            0,
            458,
            0,
            "",
            "",
            0,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "70 characters before the code: the slash is the 71st byte after UR:BYTES/",
            "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb/",
            0,
            458,
            0,
            "",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "80 characters before the code",
            "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb/",
            0,
            458,
            0,
            "",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "the digest alone",
            "C2T6E7JWR743HTHXTEHLE6UMAY3FKXRLSH7ZK69YWHJ2P37XUPDSCPC6AY",
            0,
            0,
            0,
            "",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "the digest, a slash, and nothing after",
            "C2T6E7JWR743HTHXTEHLE6UMAY3FKXRLSH7ZK69YWHJ2P37XUPDSCPC6AY/",
            0,
            0,
            0,
            "",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "the code in lower case",
            "",
            0,
            458,
            0,
            "",
            "",
            1,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "the code in lower and upper case",
            "",
            0,
            458,
            0,
            "",
            "",
            2,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "a trailing LF",
            "",
            0,
            458,
            0,
            "",
            "\n",
            0,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "a trailing CRLF",
            "",
            0,
            458,
            0,
            "",
            "\r\n",
            0,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "a trailing CR",
            "",
            0,
            458,
            0,
            "",
            "\r",
            0,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "two trailing LFs",
            "",
            0,
            458,
            0,
            "",
            "\n\n",
            0,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "a trailing LF and the beginning of another request",
            "",
            0,
            458,
            0,
            "",
            "\nUR:BYTES/",
            0,
            Legacy::Decoded(psbt.clone()),
        ),
        (
            "a trailing space",
            "",
            0,
            458,
            0,
            "",
            " ",
            0,
            Legacy::Refused,
        ),
        (
            "a trailing tab",
            "",
            0,
            458,
            0,
            "",
            "\t",
            0,
            Legacy::Refused,
        ),
        (
            "a trailing character of the charset",
            "",
            0,
            458,
            0,
            "",
            "x",
            0,
            Legacy::Refused,
        ),
        (
            "three trailing characters of the charset",
            "",
            0,
            458,
            0,
            "",
            "XYZ",
            0,
            Legacy::Refused,
        ),
        (
            "six trailing characters of the charset, none of them of it",
            "",
            0,
            458,
            0,
            "",
            "abcdef",
            0,
            Legacy::Refused,
        ),
        ("a trailing 0", "", 0, 458, 0, "", "0", 0, Legacy::Refused),
        (
            "a trailing NUL",
            "",
            0,
            458,
            0,
            "",
            "\0",
            0,
            Legacy::Refused,
        ),
        (
            "a trailing byte that is no ASCII",
            "",
            0,
            458,
            0,
            "",
            "\u{e9}",
            0,
            Legacy::Refused,
        ),
        (
            "a trailing character of the charset after a digest too",
            "C2T6E7JWR743HTHXTEHLE6UMAY3FKXRLSH7ZK69YWHJ2P37XUPDSCPC6AY/",
            0,
            458,
            0,
            "",
            "a",
            0,
            Legacy::Refused,
        ),
        (
            "an LF after the character 1 of the code",
            "",
            0,
            458,
            1,
            "\n",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "an LF after the character 7 of the code",
            "",
            0,
            458,
            7,
            "\n",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "an LF after the character 8 of the code",
            "",
            0,
            458,
            8,
            "\n",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "an LF after the character 9 of the code",
            "",
            0,
            458,
            9,
            "\n",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "an LF after the character 15 of the code",
            "",
            0,
            458,
            15,
            "\n",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "an LF after the character 16 of the code",
            "",
            0,
            458,
            16,
            "\n",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "an LF after the character 17 of the code",
            "",
            0,
            458,
            17,
            "\n",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "an LF after the character 229 of the code",
            "",
            0,
            458,
            229,
            "\n",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "an LF after the character 451 of the code",
            "",
            0,
            458,
            451,
            "\n",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "an LF after the character 457 of the code",
            "",
            0,
            458,
            457,
            "\n",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a CRLF after the character 8 of the code",
            "",
            0,
            458,
            8,
            "\r\n",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a CR after the character 8 of the code",
            "",
            0,
            458,
            8,
            "\r",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a CRLF after the character 229 of the code",
            "",
            0,
            458,
            229,
            "\r\n",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a CR after the character 229 of the code",
            "",
            0,
            458,
            229,
            "\r",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a space inside the code (after its character 229)",
            "",
            0,
            458,
            229,
            " ",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a tab inside the code (after its character 229)",
            "",
            0,
            458,
            229,
            "\t",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a b inside the code (after its character 229)",
            "",
            0,
            458,
            229,
            "b",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a 1 inside the code (after its character 229)",
            "",
            0,
            458,
            229,
            "1",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "an o inside the code (after its character 229)",
            "",
            0,
            458,
            229,
            "o",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "an i inside the code (after its character 229)",
            "",
            0,
            458,
            229,
            "i",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a dash inside the code (after its character 229)",
            "",
            0,
            458,
            229,
            "-",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "an underscore inside the code (after its character 229)",
            "",
            0,
            458,
            229,
            "_",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "an exclamation mark inside the code (after its character 229)",
            "",
            0,
            458,
            229,
            "!",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a NUL inside the code (after its character 229)",
            "",
            0,
            458,
            229,
            "\0",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a slash inside the code (after its character 229)",
            "",
            0,
            458,
            229,
            "/",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a character of the charset inside the code (after its character 229)",
            "",
            0,
            458,
            229,
            "a",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "the code its last character left out",
            "",
            0,
            457,
            0,
            "",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "the code cut six characters short",
            "",
            0,
            452,
            0,
            "",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "the code cut seven characters short",
            "",
            0,
            451,
            0,
            "",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "the code cut to 20 characters",
            "",
            0,
            20,
            0,
            "",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "the code cut to 13 characters",
            "",
            0,
            13,
            0,
            "",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "1 character of the charset put before the checksum of the code",
            "",
            0,
            458,
            452,
            "a",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "3 characters of the charset put before the checksum of the code",
            "",
            0,
            458,
            452,
            "aaa",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "8 characters of the charset put before the checksum of the code",
            "",
            0,
            458,
            452,
            "aaaaaaaa",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a character of the charset before the code",
            "",
            0,
            458,
            0,
            "a",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "the part 1 of 6 of a code in parts (UR:BYTES/1OF6/<digest>/<part>)",
            "1OF6/C2T6E7JWR743HTHXTEHLE6UMAY3FKXRLSH7ZK69YWHJ2P37XUPDSCPC6AY/",
            0,
            77,
            0,
            "",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "the part 3 of 6 of a code in parts (UR:BYTES/3OF6/<digest>/<part>)",
            "3OF6/C2T6E7JWR743HTHXTEHLE6UMAY3FKXRLSH7ZK69YWHJ2P37XUPDSCPC6AY/",
            154,
            77,
            0,
            "",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "the part 6 of 6 of a code in parts (UR:BYTES/6OF6/<digest>/<part>)",
            "6OF6/C2T6E7JWR743HTHXTEHLE6UMAY3FKXRLSH7ZK69YWHJ2P37XUPDSCPC6AY/",
            385,
            77,
            0,
            "",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a part 1 of 1 (UR:BYTES/1OF1/<digest>/<code>)",
            "1OF1/C2T6E7JWR743HTHXTEHLE6UMAY3FKXRLSH7ZK69YWHJ2P37XUPDSCPC6AY/",
            0,
            458,
            0,
            "",
            "",
            0,
            Legacy::Refused,
        ),
        (
            "a part 2 of 6 in lower case, cut to 40 characters",
            "2of6/C2T6E7JWR743HTHXTEHLE6UMAY3FKXRLSH7ZK69YWHJ2P37XUPDSCPC6AY/",
            77,
            40,
            0,
            "",
            "",
            1,
            Legacy::Refused,
        ),
    ];
    for row in &table {
        let request = request_of(row);
        let got = specte_crypto::psbt_bytes(&request);
        match &row.8 {
            Legacy::Decoded(bytes) => assert_eq!(got, Ok(bytes.clone()), "{}: {request}", row.0),
            Legacy::Refused => assert_eq!(
                got.err().as_deref(),
                Some("error: Unknown error"),
                "{}: {request}",
                row.0
            ),
        }
    }
    // the code the panel of the legacy showed for a PSBT it had signed, and the same in
    // lower case: read as the decoder of the legacy read them
    let shown = unhex(atlas::BCUR_PSBT_HEX);
    assert_eq!(specte_crypto::psbt_bytes(atlas::BCUR), Ok(shown.clone()));
    assert_eq!(
        specte_crypto::psbt_bytes(&format!(
            "UR:BYTES/{}",
            atlas::BCUR
                .to_ascii_lowercase()
                .trim_start_matches("ur:bytes/")
        )),
        Ok(shown)
    );
}

/// The forms the wallet reads over USB are reviewed and signed as the same PSBT in base64
/// is. The digest before the code is skipped as the legacy skips it, and never checked
/// (`src/apps/wallets/manager.py:229-235`): a digest that is not the digest of the code
/// changes nothing.
#[test]
fn a_psbt_in_bc_ur_is_reviewed_and_signed_as_the_same_in_base64() {
    let request = request();
    let psbt = STANDARD.decode(&request).expect("base64");
    // the code the encoder of this crate makes is the code the legacy makes
    let encoder = LegacyBcurEncoder::new(&psbt, 10_000);
    assert_eq!(
        encoder.full(None).as_deref(),
        Some(format!("UR:BYTES/{LEGACY_CODE}").as_str())
    );
    assert_eq!(encoder.enc_hash(), LEGACY_DIGEST);
    let code = LEGACY_CODE;
    let of_digest = "b".repeat(58);
    let expected = signatures(&read(&recorded()));

    let mut base = wallet();
    let of_base64 = base
        .review(&request, "regtest")
        .expect("reviewed in base64");
    for (form, request) in [
        ("UR:BYTES/<code>", format!("UR:BYTES/{code}")),
        (
            "UR:BYTES/<digest>/<code>",
            format!("UR:BYTES/{LEGACY_DIGEST}/{code}"),
        ),
        (
            "the code in lower case",
            format!("UR:BYTES/{}", code.to_ascii_lowercase()),
        ),
        (
            "UR:BYTES/<code> and a trailing LF",
            format!("UR:BYTES/{code}\n"),
        ),
        (
            "UR:BYTES/<digest that is not the one of the code>/<code>",
            format!("UR:BYTES/{of_digest}/{code}"),
        ),
    ] {
        let mut crypto = wallet();
        let review = crypto
            .review(&request, "regtest")
            .unwrap_or_else(|refused| panic!("{form} is refused: {refused}"));
        assert_eq!(review.inputs, of_base64.inputs, "{form}");
        assert_eq!(review.signed, of_base64.signed, "{form}");
        assert_eq!(review.summary, of_base64.summary, "{form}");
        assert_eq!(review.page, of_base64.page, "{form}");
        assert_eq!(review.page2, of_base64.page2, "{form}");
        assert!(
            !review.custom_sighash && !review.only_custom_sighash && !review.unknown_wallet,
            "{form}"
        );
        let signed = sign(&mut crypto, Sighash::Provided)
            .unwrap_or_else(|refused| panic!("{form} is not signed: {refused}"));
        assert_eq!(signatures(&read(&signed)), expected, "{form}");
    }
}

/// The request of a host with no command word, as the request of the legacy is for a code
/// in BC-UR (`parse_stream`, src/apps/wallets/manager.py:170-174): the device opens the
/// confirmation of the transaction, and the host gets the PSBT the legacy recorded.
#[test]
fn a_bare_bcur_request_opens_the_confirmation_and_is_answered_with_the_signed_psbt() {
    let psbt = STANDARD.decode(request()).expect("base64");
    let code = LegacyBcurEncoder::new(&psbt, 10_000)
        .full(None)
        .expect("a code in one frame");
    assert!(code.starts_with("UR:BYTES/"));

    let mut model = at(Place::Unlocked, &real, clock);
    let (screen, answer) = asked(&mut model, &code, "Confirm");
    assert_eq!(screen.as_deref(), Some("tx.confirm"), "{answer}");
    assert_eq!(signatures(&read(&answer)), signatures(&read(&recorded())));
}

/// A code the scanner reads in parts, in both forms that have parts: the reader of this
/// port makes the PSBT of them however their frames come, and the wallet reviews and signs
/// that PSBT.
#[test]
fn a_psbt_read_in_parts_is_reviewed_and_signed() {
    let psbt = STANDARD.decode(request()).expect("base64");
    let expected = signatures(&read(&recorded()));

    // Legacy BC-UR: the last part first, the first twice
    let parts = LegacyBcurEncoder::new(&psbt, 120);
    assert!(parts.len() > 1, "the code has parts");
    let mut decoder = PsbtQrDecoder::new();
    let mut made = None;
    for i in (0..parts.len()).rev() {
        if let Some(bytes) = decoder.receive(&parts.part(i)).expect("a part is read") {
            made = Some(bytes);
        }
    }
    assert_eq!(made, Some(psbt.clone()));
    // as the camera host of the legacy hands what it read to the wallets: the digest, then
    // the parts in the order of the code (`process_bcur`, src/hosts/qr.py:914-985)
    let whole = format!("UR:BYTES/{}/{}", parts.enc_hash(), parts.payload());
    let mut crypto = wallet();
    crypto.review(&whole, "regtest").expect("reviewed");
    let signed = sign(&mut crypto, Sighash::Provided).expect("signed");
    assert_eq!(signatures(&read(&signed)), expected);

    // Crypto-psbt: a fountain with every other frame left out
    let fountain = CryptoPsbtEncoder::new(&psbt, 80).expect("a fountain");
    assert!(fountain.seq_len() > 1, "the code is a fountain");
    let mut decoder = PsbtQrDecoder::new();
    let mut made = None;
    for idx in (0..200).step_by(2) {
        if let Some(bytes) = decoder
            .receive(&fountain.frame(idx))
            .expect("a frame is read")
        {
            made = Some(bytes);
            break;
        }
    }
    let made = made.expect("the fountain is read whole");
    assert_eq!(made, psbt);
    // the PSBT the reader made goes to the wallet in the form it reads
    let mut crypto = wallet();
    crypto
        .review(&STANDARD.encode(&made), "regtest")
        .expect("reviewed");
    let signed = sign(&mut crypto, Sighash::Provided).expect("signed");
    assert_eq!(signatures(&read(&signed)), expected);
}

/// What the wallet refuses over USB, and the line it answers.
#[test]
fn what_is_refused_over_usb_is_refused_with_the_line_of_the_legacy() {
    let psbt = STANDARD.decode(request()).expect("base64");
    let code = LEGACY_CODE;
    let no_psbt = LegacyBcurEncoder::new(b"no psbt here", 1000)
        .full(None)
        .expect("a code in one frame");
    let of_ur = CryptoPsbtEncoder::new(&psbt, 10_000).expect("a code in one frame");
    let no_psbt_ur = CryptoPsbtEncoder::new(b"no psbt here", 1000)
        .expect("a code in one frame")
        .frame(0);
    let fountain = CryptoPsbtEncoder::new(&psbt, 80).expect("a fountain");
    let in_lines = code
        .as_bytes()
        .chunks(40)
        .map(|c| std::str::from_utf8(c).expect("the code is ASCII"))
        .collect::<Vec<_>>()
        .join("\n");
    let mut crypto = wallet();

    // a code the decoder of the legacy fails on: an error that is not one of its own, which
    // its host answers without the text of it (src/hosts/usb.py:173-178). (A space within the
    // first 20 bytes of a request makes the wallets app of the legacy let it go altogether,
    // `get_prefix`, src/app.py:32-43; the wallet, asked of it, answers the same line.)
    for unreadable in [
        format!("UR:BYTES/{}", flip_last(code)),
        format!("UR:BYTES/{code} "),
        format!("UR:BYTES/{code}\t"),
        format!("UR:BYTES/{}{}{}", &code[..229], "\n", &code[229..]),
        format!("UR:BYTES/{in_lines}"),
        format!("UR:BYTES/{}", &code[..20]),
        format!("UR:BYTES/1OF1/{LEGACY_DIGEST}/{code}"),
        format!("UR:BYTES/ {code}"),
    ] {
        assert_eq!(
            crypto.review(&unreadable, "regtest").err().as_deref(),
            Some("error: Unknown error"),
            "{unreadable}"
        );
    }
    assert_eq!(
        sign(&mut crypto, Sighash::Provided),
        Err("error: Nothing to sign".to_string())
    );

    // a code that decodes to what is no PSBT: the line of the PSBT reader
    {
        let not_a_psbt = &no_psbt;
        assert_eq!(
            crypto.review(not_a_psbt, "regtest").err().as_deref(),
            Some("error: Invalid PSBT:\n\nthe bytes are not a PSBT"),
            "{not_a_psbt}"
        );
    }

    // what is not the form: the line of the magic (`src/apps/wallets/manager.py:209-216`),
    // the line the legacy answers when the word `sign` says a PSBT of the raw or the base64
    // form. `UR:CRYPTO-PSBT/…` is a form of the camera host of the legacy
    // (`process_bcur2`, src/hosts/qr.py:901-912), not of its wallets app, and `ur:bytes/…`
    // in lower case is no form of it at all (`:170-174`).
    for no_magic in [
        format!("ur:bytes/{code}"),
        format!("Ur:Bytes/{code}"),
        format!("UR:BYTES{code}"),
        format!("UR:BYTE/{code}"),
        of_ur.frame(0),
        fountain.frame(0),
        "UR:CRYPTO-HDKEY/OTADTPD".to_string(),
        no_psbt_ur,
        "not base64".to_string(),
        "AAAA".to_string(),
    ] {
        assert_eq!(
            crypto.review(&no_magic, "regtest").err().as_deref(),
            Some("error: Invalid PSBT magic!"),
            "{no_magic}"
        );
    }
}

/// What the legacy answers when no input could be signed, as `recorded.rs` has it.
const NOTHING_SIGNED: &str = "error: We didn't add any signatures!\n\nMaybe you forgot to import the wallet?\n\nScan the wallet descriptor to import it.";

/// The code the panel of the legacy showed for a PSBT it had signed (`sd.psbt.bcur` of the
/// atlas): read as the decoder of the legacy read it. The transaction is of the key of the
/// card the legacy ran with, of no wallet here: it is shown, as the legacy shows a
/// transaction it cannot sign, and the signature is refused with the line the legacy has
/// when it signed nothing.
#[test]
fn the_code_the_legacy_showed_is_read_and_reviewed() {
    let shown = Psbt::deserialize(&unhex(atlas::BCUR_PSBT_HEX)).expect("the PSBT the code says");
    assert_eq!(shown.inputs.len(), 1);
    assert_eq!(signatures(&shown).len(), 1);
    let mut crypto = wallet();
    let review = crypto.review(atlas::BCUR, "regtest").expect("reviewed");
    assert_eq!(review.inputs, 1);
    assert!(
        !review.page.is_empty() && !review.page2.is_empty(),
        "{:?}",
        review.page
    );
    assert_eq!(
        sign(&mut crypto, Sighash::Provided),
        Err(NOTHING_SIGNED.to_string())
    );
}

/// A code under the command word: the model names the command by the word and hands the
/// wallet what follows it, for a code as for a PSBT in base64 (`cmd_of` and `host_begin`,
/// rust/model/src/lib.rs:2494-2514 and :2581-2587), so the wallet reads the code, and the
/// host gets the PSBT the legacy recorded. The legacy answers `Invalid PSBT magic!` there:
/// for it the word says a PSBT of the raw or the base64 form (`SIGN_PSBT`,
/// src/apps/wallets/manager.py:157-158 and :209-216), and only a request without the word is
/// a code (`:170-174`). It is the difference that stays between the wallet and the legacy
/// over USB (`rust/crypto/README.md`), and this test says so.
#[test]
fn a_code_under_the_command_word_is_signed_too_where_the_legacy_refuses_it() {
    let code = format!("UR:BYTES/{LEGACY_CODE}");
    let mut model = at(Place::Unlocked, &real, clock);
    let (screen, answer) = asked(&mut model, &format!("sign {code}"), "Confirm");
    assert_eq!(screen.as_deref(), Some("tx.confirm"), "{answer}");
    assert_eq!(signatures(&read(&answer)), signatures(&read(&recorded())));

    // under the word a prefix in lower case is no code for the wallet either
    let mut model = at(Place::Unlocked, &real, clock);
    let (screen, answer) = asked(
        &mut model,
        &format!("sign {}", code.to_ascii_lowercase()),
        "Confirm",
    );
    assert_eq!(screen, None);
    assert_eq!(answer, "error: Invalid PSBT magic!");
}
