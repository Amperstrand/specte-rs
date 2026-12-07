//! `bitcoin::bip32` knows only the `x` and `t` version bytes of extended keys. No crate
//! carries the other SLIP-132 names the device shows, or the rule it uses to pick one
//! for an account path, so this module lists them.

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
