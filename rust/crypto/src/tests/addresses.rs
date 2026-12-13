//! Address screen and verification tests: `wallet_address`, `showaddr`, and `verify_address`.

use super::*;

/// The descriptor of the wallet `Nested` of the legacy simulator's probe of
/// 2026-12-08: `sh(wpkh(key/49h/1h/0h/{0,1}/*))`.
const NESTED: &str =
    "sh(wpkh([73c5da0a/49h/1h/0h]tpubDD7tXK8KeQ3YY83yWq755fHY2JW8Ha8Q765tknUM5rSvjPcGWfUppDFMpQ1ScziKfW3ZNtZvAD7M3u7bSs7HofjTD3KP3YxPK7X6hwV8Rk2/{0,1}/*))";

/// The descriptor of the wallet `Legacy` of the same probe: `pkh(key/44h/1h/0h/0/*)`.
const LEGACY: &str =
    "pkh([73c5da0a/44h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/*)";

/// The first receiving address of the `Default` wallet of the test mnemonic on regtest.
const A0: &str = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk";

/// What an address screen says: wallet, index, branch, address, policy.
type Screen = Option<(String, u32, u32, String, String)>;

/// The same screen, in the shape the tests compare.
fn screen(wallet: &str, index: u32, branch: u32, address: &str, policy: &str) -> Screen {
    Some((
        wallet.to_string(),
        index,
        branch,
        address.to_string(),
        policy.to_string(),
    ))
}

/// A refusal line.
fn line(text: &str) -> Result<Screen, String> {
    Err(text.to_string())
}

/// The three wallets of the legacy simulator's probe of 2026-12-08, on regtest.
fn three_wallets() -> RealCrypto {
    let mut crypto = loaded(Network::Regtest);
    for (name, descriptor) in [("Nested", NESTED), ("Legacy", LEGACY)] {
        crypto.add_wallet(name, descriptor).expect("added");
    }
    crypto
}

/// What `show_address` shows, in the shape the tests compare.
fn showing(crypto: &RealCrypto, command: &str, args: &str) -> Result<Screen, String> {
    crypto.show_address(command, args, "regtest").map(|shown| {
        shown.map(|shown| {
            (
                shown.wallet,
                shown.index,
                shown.branch,
                shown.address,
                shown.policy,
            )
        })
    })
}

/// The address screens of the legacy simulator (probe of 2026-12-08, regtest): the
/// address of each index and branch, and the line the screen says of the wallet.
#[test]
fn the_address_screen_shows_what_the_legacy_shows() {
    let crypto = three_wallets();
    let wallet_address = |wallet: &str, index: u32, branch: u32| {
        crypto
            .wallet_address(wallet, index, branch, "regtest")
            .map(|shown| {
                shown.map(|shown| {
                    (
                        shown.wallet,
                        shown.index,
                        shown.branch,
                        shown.address,
                        shown.policy,
                    )
                })
            })
    };
    let single = "Native Segwit, single key";
    assert_eq!(
        wallet_address("Default", 0, 0),
        Ok(screen("Default", 0, 0, A0, single))
    );
    assert_eq!(
        wallet_address("Default", 1, 0),
        Ok(screen(
            "Default",
            1,
            0,
            "bcrt1qd7spv5q28348xl4myc8zmh983w5jx32cs707jh",
            single
        ))
    );
    assert_eq!(
        wallet_address("Default", 0, 1),
        Ok(screen(
            "Default",
            0,
            1,
            "bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw",
            single
        ))
    );
    assert_eq!(
        wallet_address("Nested", 0, 0),
        Ok(screen(
            "Nested",
            0,
            0,
            "2Mww8dCYPUpKHofjgcXcBCEGmniw9CoaiD2",
            "Nested Segwit, single key"
        ))
    );
    assert_eq!(
        wallet_address("Legacy", 0, 0),
        Ok(screen(
            "Legacy",
            0,
            0,
            "mkpZhYtJu2r87Js3pDiWJDmPte2NRZ8bJV",
            "Legacy, single key"
        ))
    );
    assert_eq!(
        wallet_address("Nope", 0, 0),
        line("error: Wallet not found")
    );
    assert_eq!(
        wallet_address("Default", 0, 2),
        line("error: Invalid branch index 2 - can be between 0 and 2")
    );
    // the count of the branches is what the line says, not the last of them
    assert_eq!(
        wallet_address("Legacy", 0, 1),
        line("error: Invalid branch index 1 - can be between 0 and 1")
    );
    assert_eq!(
        wallet_address("Default", 0x8000_0000, 0),
        line("error: Invalid index 2147483648")
    );
    assert_eq!(
        wallet_address("Default", u32::MAX, 0),
        line("error: Invalid index 4294967295")
    );
    // the branch is refused first
    assert_eq!(
        wallet_address("Default", u32::MAX, 9),
        line("error: Invalid branch index 9 - can be between 0 and 2")
    );
}

/// `showaddr` as the legacy simulator answers it: the address of the key of the device
/// at the path, and the wallet that owns it with the index and branch of the path.
#[test]
fn showaddr_answers_the_address_of_the_key_at_the_path() {
    let crypto = three_wallets();
    let single = "Native Segwit, single key";
    assert_eq!(
        showing(&crypto, "showaddr", "wpkh m/84h/1h/0h/0/0"),
        Ok(screen("Default", 0, 0, A0, single))
    );
    assert_eq!(
        showing(&crypto, "showaddr", "wpkh 73c5da0a/84h/1h/0h/0/0"),
        Ok(screen("Default", 0, 0, A0, single))
    );
    assert_eq!(
        showing(&crypto, "showaddr", "wpkh 73c5da0a/84h/1h/0h/1/0"),
        Ok(screen(
            "Default",
            0,
            1,
            "bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw",
            single
        ))
    );
    assert_eq!(
        showing(&crypto, "showaddr", "wpkh 73c5da0a/84h/1h/0h/0/1"),
        Ok(screen(
            "Default",
            1,
            0,
            "bcrt1qd7spv5q28348xl4myc8zmh983w5jx32cs707jh",
            single
        ))
    );
    assert_eq!(
        showing(&crypto, "showaddr", "sh-wpkh m/49h/1h/0h/0/0"),
        Ok(screen(
            "Nested",
            0,
            0,
            "2Mww8dCYPUpKHofjgcXcBCEGmniw9CoaiD2",
            "Nested Segwit, single key"
        ))
    );
    assert_eq!(
        showing(&crypto, "showaddr", "sh-wpkh 73c5da0a/49h/1h/0h/1/0"),
        Ok(screen(
            "Nested",
            0,
            1,
            "2MvdUi5o3f2tnEFh9yGvta6FzptTZtkPJC8",
            "Nested Segwit, single key"
        ))
    );
    assert_eq!(
        showing(&crypto, "showaddr", "pkh m/44h/1h/0h/0/0"),
        Ok(screen(
            "Legacy",
            0,
            0,
            "mkpZhYtJu2r87Js3pDiWJDmPte2NRZ8bJV",
            "Legacy, single key"
        ))
    );
}

/// `showaddr` for an address no wallet owns, or with what the legacy cannot read: the
/// line of its simulator, and no screen.
#[test]
fn showaddr_refuses_what_the_legacy_refuses() {
    let crypto = three_wallets();
    let refused = |args: &str| showing(&crypto, "showaddr", args);
    assert_eq!(refused("wpkh"), line("error: Too many arguments"));
    assert_eq!(refused("wpkh a b c d"), line("error: Too many arguments"));
    assert_eq!(
        refused("wpkh 73c5da0a/84h/1h/0h/0/0,m/84h/1h/0h/1/0"),
        line("error: Invalid number of paths, expected 1")
    );
    assert_eq!(
        refused("foo m/84h/1h/0h/0/0"),
        line("error: Unsupported script type: b'foo'")
    );
    assert_eq!(
        refused("wpkh m/84h/1h/0h/0/0 deadbeef"),
        line("error: Unsupported script type: b'wpkh'")
    );
    assert_eq!(
        refused("wpkh m/84h/1h/0h/0/0 zz"),
        line("error: Unknown error non-hex digit found")
    );
    assert_eq!(
        refused("wpkh m/84h/1h/0h/0/0, m/44h/1h/0h/0/0"),
        line("error: Unknown error odd-length string")
    );
    assert_eq!(
        refused("wpkh foo"),
        line("error: Unknown error odd-length string")
    );
    assert_eq!(
        refused("pkh m/84h/1h/0h/0/0"),
        line("error: Can't find wallet owning address mzYpQmSAGYWWyTLiLGbGaG8T3rHdjNcV11")
    );
    assert_eq!(
        refused("sh-wpkh m/84h/1h/0h/0/0"),
        line("error: Can't find wallet owning address 2NB84vJ7RpPfRKaQbByMUK4d49nge4GFyfM")
    );
    assert_eq!(
        refused("wpkh m/44h/1h/0h/0/0"),
        line(
            "error: Can't find wallet owning address bcrt1q8gk5z3dy7zv9ywe7synlrk58elz4hrnegvpv6m"
        )
    );
    assert_eq!(
        refused("wpkh 73c5da0a"),
        line(
            "error: Can't find wallet owning address bcrt1qw0za5zsr6tggqwmnruzzg2a5pnkjlzaucg7lgj"
        )
    );
    assert_eq!(
        refused("wpkh 73c5da0a/84h/1h/0h/1000001/0"),
        line(
            "error: Can't find wallet owning address bcrt1qlcxpqkt3rydaq3kgelvhj3gm0a2v9xgyw2vfgm"
        )
    );
    assert_eq!(
        refused("wsh m/84h/1h/0h/0/0 51201111111111111111111111111111111111111111111111111111111111111111"),
        line("error: Can't find wallet owning address bcrt1qaryc02tr48pttcumrdjpwdemnx0jm76vz2y94nex37slaa3tf2vsfp3e03")
    );
}

/// A request to verify an address as the legacy simulator answers it: the wallet that
/// owns the address at the index of the request; its refusals.
#[test]
fn verify_address_finds_the_wallet_at_the_index() {
    let crypto = three_wallets();
    let verify = |request: &str| showing(&crypto, "verify_address", request);
    let single = "Native Segwit, single key";
    let verified = || Ok(screen("Default", 0, 0, A0, single));
    assert_eq!(verify(&format!("bitcoin:{A0}?index=0")), verified());
    assert_eq!(verify(&format!("BITCOIN:{A0}?index=0")), verified());
    assert_eq!(verify(&format!("bitcoin:{A0}?foo=1&index=0")), verified());
    assert_eq!(verify(&format!("bitcoin:{A0}?index=0&index=1")), verified());
    assert_eq!(verify(&format!("bitcoin:{A0}?index=+0")), verified());
    assert_eq!(verify(&format!("bitcoin:bitcoin:{A0}?index=0")), verified());
    assert_eq!(
        verify("bitcoin:bcrt1qd7spv5q28348xl4myc8zmh983w5jx32cs707jh?index=1"),
        Ok(screen(
            "Default",
            1,
            0,
            "bcrt1qd7spv5q28348xl4myc8zmh983w5jx32cs707jh",
            single
        ))
    );
    assert_eq!(
        verify(&format!("bitcoin:{A0}?index=abc")),
        line("error: Unknown error invalid syntax for integer with base 10: 'abc'")
    );
    assert_eq!(
        verify(&format!("bitcoin:{A0}?index=")),
        line("error: Unknown error invalid syntax for integer with base 10: ''")
    );
    assert_eq!(
        verify(&format!("bitcoin:{A0}?a=1?index=0")),
        line("error: Unknown error too many values to unpack (expected 2)")
    );
    assert_eq!(
        verify(&format!("bitcoin:{A0}index=0")),
        line("error: Can't verify address with unknown index")
    );
    assert_eq!(
        verify(&format!("bitcoin:{A0}")),
        line("error: Can't verify address with unknown index")
    );
    assert_eq!(
        verify(&format!("bitcoin:{A0}?index=5")),
        line(&format!("error: Can't find wallet owning address {A0}"))
    );
    assert_eq!(
        verify(&format!("bitcoin:{A0}?index=-1")),
        line("error: Invalid index -1")
    );
    // an index of the hardened range or more is refused with its number, however
    // large, by the first wallet asked; the last index in range is looked for
    assert_eq!(
        verify(&format!("bitcoin:{A0}?index=2147483648")),
        line("error: Invalid index 2147483648")
    );
    assert_eq!(
        verify(&format!("bitcoin:{A0}?index=4294967296")),
        line("error: Invalid index 4294967296")
    );
    assert_eq!(
        verify(&format!("bitcoin:{A0}?index=99999999999999999999")),
        line("error: Invalid index 99999999999999999999")
    );
    assert_eq!(
        verify(&format!("bitcoin:{A0}?index=-2147483648")),
        line("error: Invalid index -2147483648")
    );
    assert_eq!(
        verify(&format!("bitcoin:{A0}?index=2147483647")),
        line(&format!("error: Can't find wallet owning address {A0}"))
    );
    // the number as the legacy prints it: no sign in front, no zeros in front
    assert_eq!(
        verify(&format!("bitcoin:{A0}?index=+2147483648")),
        line("error: Invalid index 2147483648")
    );
    assert_eq!(
        verify(&format!(
            "bitcoin:{A0}?index=000000000000000000000000000000002147483648"
        )),
        line("error: Invalid index 2147483648")
    );
    // with no wallet on the device no owner is found, whatever the index
    let empty = RealCrypto::new(Network::Regtest);
    assert_eq!(
        showing(&empty, "verify_address", &format!("bitcoin:{A0}?index=-1")),
        line(&format!("error: Can't find wallet owning address {A0}"))
    );
    assert_eq!(
        verify("bitcoin:bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw?index=0"),
        line(
            "error: Can't find wallet owning address bcrt1q9u62588spffmq4dzjxsr5l297znf3z6jkgnhsw"
        )
    );
}

/// The wallet `Shared` of the same probe: two account keys of the device in a
/// `wsh(sortedmulti(…))`, as its simulator was asked to add it.
const SHARED: &str =
    "wsh(sortedmulti(1,[73c5da0a/48h/1h/0h]tpubDCAEGbq3DZjU3xe5kuwhddqa4jQDUMw1bnWEL6RqH2LJVREpCZE9BZNHvzcoBEAKqApr85YWPSuvq9NCrCaTtr7rNWRzmJ2ri4CTqWnTH8Z/0/*,[73c5da0a/48h/1h/1h]tpubDCAEGbq3DZjU6kNtAZKFyA6JMSfdtntZisoY8Mjyv6aqtD8oHYRaezThEz8eSFTMn2RUFT8moAsAj41rt97Hoch3We5DjDqAnEcDz6qKXkm/0/*))";

/// The witness script of its first receiving output: the redeem script a host sends
/// with `showaddr wsh`.
const WITNESS: &str =
    "512103abd29bbe2031c3810e973178f5b4bb7dba7ccdb6cbcbe5345b07336630609acd2103bb1642713d9846723badcc8030aadb4073d24872973cd82a19437ef919f3d79a52ae";

/// The first receiving address of `Shared` on regtest.
const SHARED_A0: &str = "bcrt1q2ek00n3gkeytxg2val90zf3qfgl7lmw2d6evhr8mxjuspkcka65s8afzau";

/// `showaddr` with several paths and a redeem script, the way a host asks for the
/// address of a multisig wallet: the owner is looked for from the first of the
/// paths (`find_wallet_from_address`, `paths[0]`), so one whose first path is
/// another wallet's finds none. The lines are the ones of the legacy's simulator.
#[test]
fn showaddr_with_several_paths_looks_for_the_owner_from_the_first() {
    let mut crypto = three_wallets();
    // the two account keys, as the legacy's simulator answers them
    assert_eq!(
        crypto.answer("xpub", "m/48h/1h/0h", "").as_deref(),
        Ok("tpubDCAEGbq3DZjU3xe5kuwhddqa4jQDUMw1bnWEL6RqH2LJVREpCZE9BZNHvzcoBEAKqApr85YWPSuvq9NCrCaTtr7rNWRzmJ2ri4CTqWnTH8Z")
    );
    crypto.add_wallet("Shared", SHARED).expect("added");
    // the script the host sends is the one of the wallet's first output
    let shared = crypto
        .wallets
        .iter()
        .find(|wallet| wallet.name == "Shared")
        .expect("the wallet");
    assert_eq!(
        shared
            .descriptor
            .address_with(&Secp256k1::new(), 0, 0)
            .expect("derived")
            .witness_script
            .map(|script| script.as_bytes().to_lower_hex_string()),
        Some(WITNESS.to_string())
    );
    let multi = "Native Segwit, 1 of 2 multisig (sorted)";
    let wsh = |paths: &str| showing(&crypto, "showaddr", &format!("wsh {paths} {WITNESS}"));
    let mine = Ok(screen("Shared", 0, 0, SHARED_A0, multi));
    assert_eq!(wsh("73c5da0a/48h/1h/0h/0/0,73c5da0a/48h/1h/1h/0/0"), mine);
    assert_eq!(wsh("73c5da0a/48h/1h/0h/0/0"), mine);
    // the path of the second key places the wallet the same
    assert_eq!(wsh("73c5da0a/48h/1h/1h/0/0,73c5da0a/48h/1h/0h/0/0"), mine);
    // the first path is another wallet's: no owner, though the second is the wallet's
    let nobody = || {
        line(&format!(
            "error: Can't find wallet owning address {SHARED_A0}"
        ))
    };
    assert_eq!(
        wsh("73c5da0a/84h/1h/0h/0/0,73c5da0a/48h/1h/0h/0/0"),
        nobody()
    );
    assert_eq!(
        wsh("73c5da0a/49h/1h/0h/0/0,73c5da0a/49h/1h/0h/1/0"),
        nobody()
    );
    // nested, the script is no output of the wallet
    assert_eq!(
        showing(
            &crypto,
            "showaddr",
            &format!("sh-wsh 73c5da0a/48h/1h/0h/0/0,73c5da0a/48h/1h/1h/0/0 {WITNESS}")
        ),
        line("error: Can't find wallet owning address 2N91VK9pssYQcGucQUCoxwDdabtgD5taeZ4")
    );
    // the address verifies at its index
    assert_eq!(
        showing(
            &crypto,
            "verify_address",
            &format!("bitcoin:{SHARED_A0}?index=0")
        ),
        mine
    );
}
