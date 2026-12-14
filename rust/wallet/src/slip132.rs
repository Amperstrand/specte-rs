//! `bitcoin::bip32` (`=0.32.102`) decodes only the standard `x` and `t` extended key version
//! bytes. Evaluated for #74 (2026-12-14): `slip132` 0.10.2 (`BP-WG/descriptor-wallet`,
//! Apache-2.0) carries the 20 version magic constants, but requires `std` unconditionally (no
//! `no_std` feature), pulls `bitcoin ^0.29.2` with default (`std`) features alongside `=0.32.102`
//! plus `amplify ^3.14.2`, and does not zeroize extended private keys; `xyzpub` 0.3.0
//! (`bitcoin ^0.29.0`) and `slip132-parser` 0.1.0 (`bitcoin ^0.32`) likewise enable `bitcoin`'s
//! default `std` feature unconditionally. This module stays so the firmware keeps a zero-dependency
//! `no_std` version table and the legacy account-path rule (`detect_version`) under MIT.

use alloc::format;
use alloc::string::String;

use crate::{error::Error, network::Network, path::HARDENED};

#[derive(Clone, Copy)]
struct Version {
    name: &'static str,
    main: [u8; 4],
    test: [u8; 4],
}

const VERSIONS: [Version; 10] = [
    Version {
        name: "xprv",
        main: [0x04, 0x88, 0xad, 0xe4],
        test: [0x04, 0x35, 0x83, 0x94],
    },
    Version {
        name: "xpub",
        main: [0x04, 0x88, 0xb2, 0x1e],
        test: [0x04, 0x35, 0x87, 0xcf],
    },
    Version {
        name: "yprv",
        main: [0x04, 0x9d, 0x78, 0x78],
        test: [0x04, 0x4a, 0x4e, 0x28],
    },
    Version {
        name: "zprv",
        main: [0x04, 0xb2, 0x43, 0x0c],
        test: [0x04, 0x5f, 0x18, 0xbc],
    },
    Version {
        name: "Yprv",
        main: [0x02, 0x95, 0xb0, 0x05],
        test: [0x02, 0x42, 0x85, 0xb5],
    },
    Version {
        name: "Zprv",
        main: [0x02, 0xaa, 0x7a, 0x99],
        test: [0x02, 0x57, 0x50, 0x48],
    },
    Version {
        name: "ypub",
        main: [0x04, 0x9d, 0x7c, 0xb2],
        test: [0x04, 0x4a, 0x52, 0x62],
    },
    Version {
        name: "zpub",
        main: [0x04, 0xb2, 0x47, 0x46],
        test: [0x04, 0x5f, 0x1c, 0xf6],
    },
    Version {
        name: "Ypub",
        main: [0x02, 0x95, 0xb4, 0x3f],
        test: [0x02, 0x42, 0x89, 0xef],
    },
    Version {
        name: "Zpub",
        main: [0x02, 0xaa, 0x7e, 0xd3],
        test: [0x02, 0x57, 0x54, 0x83],
    },
];

/// All version names, private and public.
pub const NAMES: [&str; 10] = [
    "xprv", "xpub", "yprv", "zprv", "Yprv", "Zprv", "ypub", "zpub", "Ypub", "Zpub",
];

/// The BIP-32 version (`xprv`/`xpub`, `tprv`/`tpub`) of the network and kind of any version.
pub fn standard(version: [u8; 4]) -> Option<[u8; 4]> {
    for network in Network::ALL {
        for candidate in NAMES.iter().filter(|name| name.ends_with("prv")) {
            if self::version(network, candidate) == Some(version) {
                return self::version(network, "xprv");
            }
            let public = format!("{}pub", &candidate[..1]);
            if self::version(network, &public) == Some(version) {
                return self::version(network, "xpub");
            }
        }
    }
    None
}

/// Version bytes of a name on a network.
pub fn version(network: Network, name: &str) -> Option<[u8; 4]> {
    VERSIONS
        .iter()
        .find(|v| v.name == name)
        .map(|v| if network.is_main() { v.main } else { v.test })
}

/// The name of version bytes on a network.
pub fn name(network: Network, version: [u8; 4]) -> Option<&'static str> {
    VERSIONS
        .iter()
        .find(|v| {
            if network.is_main() {
                v.main == version
            } else {
                v.test == version
            }
        })
        .map(|v| v.name)
}

fn renamed(name: &str, first: u8) -> String {
    let mut bytes = name.as_bytes().to_vec();
    bytes[0] = first;
    String::from_utf8(bytes).unwrap_or_default()
}

/// The public version that belongs to a private one (`xprv` -> `xpub`), on any network.
pub fn pub_version_for_priv(priv_version: [u8; 4]) -> Option<[u8; 4]> {
    VERSIONS
        .iter()
        .filter(|v| v.name.ends_with("prv"))
        .find_map(|v| {
            for network in Network::ALL {
                if version(network, v.name) == Some(priv_version) {
                    let mut name = [0u8; 4];
                    name[0] = v.name.as_bytes()[0];
                    name[1..].copy_from_slice(b"pub");
                    return version(network, core::str::from_utf8(&name).ok()?);
                }
            }
            None
        })
}

/// The version the legacy picks for an account: `z` for BIP-84, `y` for BIP-49, `Y` and
/// `Z` for the two BIP-48 multisig account types, the default otherwise. Without a
/// network, the second step `1h` switches to testnet versions.
pub fn detect_version(
    path: &[u32],
    default: &str,
    network: Option<Network>,
) -> Result<[u8; 4], Error> {
    if path.is_empty() {
        // The legacy indexes the network table even when no network was passed.
        return network
            .ok_or(Error::ValueError)
            .and_then(|n| version(n, default).ok_or(Error::ValueError));
    }
    let first = match path[0] {
        x if x == 84 + HARDENED => Some(b'z'),
        x if x == 49 + HARDENED => Some(b'y'),
        x if x == 48 + HARDENED => match path.get(3) {
            Some(&v) if v == 1 + HARDENED => Some(b'Y'),
            Some(&v) if v == 2 + HARDENED => Some(b'Z'),
            _ => None,
        },
        _ => None,
    };
    let name = match first {
        Some(c) => renamed(default, c),
        None => String::from(default),
    };
    let network = match network {
        Some(n) => n,
        None if path.len() > 1 && path[1] == 1 + HARDENED => Network::Test,
        None => Network::Main,
    };
    version(network, &name).ok_or(Error::ValueError)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn all_twenty_version_bytes_round_trip_across_networks() {
        let expected: [(&str, [u8; 4], [u8; 4]); 10] = [
            ("xprv", [0x04, 0x88, 0xad, 0xe4], [0x04, 0x35, 0x83, 0x94]),
            ("xpub", [0x04, 0x88, 0xb2, 0x1e], [0x04, 0x35, 0x87, 0xcf]),
            ("yprv", [0x04, 0x9d, 0x78, 0x78], [0x04, 0x4a, 0x4e, 0x28]),
            ("zprv", [0x04, 0xb2, 0x43, 0x0c], [0x04, 0x5f, 0x18, 0xbc]),
            ("Yprv", [0x02, 0x95, 0xb0, 0x05], [0x02, 0x42, 0x85, 0xb5]),
            ("Zprv", [0x02, 0xaa, 0x7a, 0x99], [0x02, 0x57, 0x50, 0x48]),
            ("ypub", [0x04, 0x9d, 0x7c, 0xb2], [0x04, 0x4a, 0x52, 0x62]),
            ("zpub", [0x04, 0xb2, 0x47, 0x46], [0x04, 0x5f, 0x1c, 0xf6]),
            ("Ypub", [0x02, 0x95, 0xb4, 0x3f], [0x02, 0x42, 0x89, 0xef]),
            ("Zpub", [0x02, 0xaa, 0x7e, 0xd3], [0x02, 0x57, 0x54, 0x83]),
        ];

        for (label, main_bytes, test_bytes) in expected {
            assert_eq!(version(Network::Main, label), Some(main_bytes));
            assert_eq!(name(Network::Main, main_bytes), Some(label));
            for net in [Network::Test, Network::Signet, Network::Regtest] {
                assert_eq!(version(net, label), Some(test_bytes));
                assert_eq!(name(net, test_bytes), Some(label));
            }
            if label.ends_with("prv") {
                let pub_label = format!("{}pub", &label[..1]);
                assert_eq!(
                    pub_version_for_priv(main_bytes),
                    version(Network::Main, &pub_label)
                );
                assert_eq!(
                    pub_version_for_priv(test_bytes),
                    version(Network::Test, &pub_label)
                );
                assert_eq!(standard(main_bytes), version(Network::Main, "xprv"));
                assert_eq!(standard(test_bytes), version(Network::Test, "xprv"));
            } else {
                assert_eq!(pub_version_for_priv(main_bytes), None);
                assert_eq!(pub_version_for_priv(test_bytes), None);
                assert_eq!(standard(main_bytes), version(Network::Main, "xpub"));
                assert_eq!(standard(test_bytes), version(Network::Test, "xpub"));
            }
        }
        assert_eq!(version(Network::Main, "tpub"), None);
        assert_eq!(standard([0, 0, 0, 0]), None);
    }

    #[test]
    fn detect_version_picks_slip132_bytes_for_legacy_account_paths() {
        let h = |n: u32| n + HARDENED;
        assert_eq!(
            detect_version(&[h(84), h(0), h(0)], "xpub", Some(Network::Main)),
            Ok([0x04, 0xb2, 0x47, 0x46])
        );
        assert_eq!(
            detect_version(&[h(49), h(0), h(0)], "xpub", Some(Network::Main)),
            Ok([0x04, 0x9d, 0x7c, 0xb2])
        );
        assert_eq!(
            detect_version(&[h(48), h(0), h(0), h(1)], "xpub", Some(Network::Main)),
            Ok([0x02, 0x95, 0xb4, 0x3f])
        );
        assert_eq!(
            detect_version(&[h(48), h(0), h(0), h(2)], "xpub", Some(Network::Main)),
            Ok([0x02, 0xaa, 0x7e, 0xd3])
        );
        assert_eq!(
            detect_version(&[h(44), h(0), h(0)], "xpub", Some(Network::Main)),
            Ok([0x04, 0x88, 0xb2, 0x1e])
        );
        assert_eq!(
            detect_version(&[h(84), h(1), h(0)], "xpub", None),
            Ok([0x04, 0x5f, 0x1c, 0xf6])
        );
        assert_eq!(
            detect_version(&[h(84), h(0), h(0)], "xprv", None),
            Ok([0x04, 0xb2, 0x43, 0x0c])
        );
        assert_eq!(detect_version(&[], "xpub", None), Err(Error::ValueError));
        assert_eq!(
            detect_version(&[], "xpub", Some(Network::Signet)),
            Ok([0x04, 0x35, 0x87, 0xcf])
        );
    }
}
