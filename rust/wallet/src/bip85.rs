//! BIP-85, as published (bip-0085.mediawiki) and as the legacy firmware derives it. The
//! `bip85` of the embit vendored in the firmware
//! (f469-disco/libs/common/embit/src/embit/bip85.py, at eb6104fd) is the published one: the
//! private key at `m/83696968h/<application>h/…h`, then `HMAC-SHA512(key =
//! "bip-entropy-from-k", message = that key)` (`derive_entropy`, :14-21). This module is
//! held to the test vectors of the BIP and to the answers of the firmware's own module for
//! the test mnemonic of the spec: the same words, keys and bytes.
//!
//! **Why code of our own** (AGENTS.md: a crate in use before code of our own, and an issue
//! that says why): #171. The crates of the ecosystem that derive BIP-85 cannot be taken by
//! the firmware: `bip85_extended` 1.1.0 needs an operating system (`std::fmt` of its own,
//! and `std` through what it depends on) and does not build for `thumbv7em-none-eabihf`;
//! `bip85` 0.1.1 is on another `bitcoin` than this crate. The
//! firmware has no operating system, so the composition stays, about sixty lines over the
//! crates' BIP-32 ([`HdKey`]), HMAC-SHA512 (`bitcoin::hashes`), words (`bip39`) and base58.
//! Where the tests run it is held to `bip85_extended` 1.1.0 (MIT): the host and the board
//! derive with the same lines, and the lines are asked to agree with the crate.
//!
//! Four derivations, as the BIP-85 app of the legacy saves them (`src/apps/bip85.py`): a
//! mnemonic of 12, 18 or 24 words (:107-109), a WIF private key (:146), a master private
//! key (:150) and raw entropy of 16 to 64 bytes (:167). What comes out is test material
//! when the root is: nothing here is a way to store a secret, only the legacy's own
//! derivation of it.

use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;

use bip39::{Language, Mnemonic};
use bitcoin::hex::{Case, DisplayHex};
use bitcoin::secp256k1::hashes::hmac::{Hmac, HmacEngine};
use bitcoin::secp256k1::hashes::{sha512, Hash, HashEngine};
use bitcoin::secp256k1::{Secp256k1, Signing};
use zeroize::Zeroizing;

use crate::{error::Error, key::HdKey, path::HARDENED};

/// The message every derivation of the firmware is keyed with (`BIP85_MAGIC`, :10).
const BIP85_MAGIC: &[u8] = b"bip-entropy-from-k";
/// The first step of the derivation of every application (`83696968'`, :19).
const BIP85_PURPOSE: u32 = 83696968;
/// The application numbers of the four derivations (`derive_mnemonic`, `derive_wif`,
/// `derive_xprv`, `derive_hex`).
const APP_MNEMONIC: u32 = 39;
const APP_WIF: u32 = 2;
const APP_XPRV: u32 = 32;
const APP_HEX: u32 = 128169;
/// The version bytes of a master private key on main, as the firmware writes one
/// whatever the network of the device (`HDKey.key` without a version, bip32.py:33-37).
const XPRV: [u8; 4] = [0x04, 0x88, 0xad, 0xe4];
/// The first byte of the WIF of a compressed key on main, for the same reason
/// (`PrivateKey.network`, ec.py:129-139).
const WIF_MAIN: u8 = 0x80;

/// `derive_entropy` of the BIP and of the firmware (:14-21): 64 bytes of HMAC-SHA512,
/// keyed with `bip-entropy-from-k` itself, over the 32 bytes of the private key at
/// `m/83696968h/<app>h/…h`. A step of the path from 2^31 on is a `ValueError`, as it is
/// there.
fn derive_entropy_with<C: Signing>(
    secp: &Secp256k1<C>,
    root: &HdKey,
    app: u32,
    path: &[u32],
) -> Result<Zeroizing<[u8; 64]>, Error> {
    if path.iter().any(|step| *step >= HARDENED) {
        return Err(Error::ValueError);
    }
    let mut derivation = vec![BIP85_PURPOSE + HARDENED, app + HARDENED];
    derivation.extend(path.iter().map(|step| step + HARDENED));
    let derived = root.derive_private_with(&derivation, secp)?;
    let secret = Zeroizing::new(derived.secret_key()?.secret_bytes());
    let mut engine = HmacEngine::<sha512::Hash>::new(BIP85_MAGIC);
    HashEngine::input(&mut engine, &secret[..]);
    Ok(Zeroizing::new(*Hmac::from_engine(engine).as_byte_array()))
}

#[cfg(test)]
fn derive_entropy(root: &HdKey, app: u32, path: &[u32]) -> Result<Zeroizing<[u8; 64]>, Error> {
    derive_entropy_with(&Secp256k1::signing_only(), root, app, path)
}

/// A mnemonic of `words` words (12, 18 or 24) at `index` (`derive_mnemonic`, :24-32): the
/// first third of the entropy in bytes that the words hold in bits.
pub fn derive_mnemonic(root: &HdKey, words: usize, index: u32) -> Result<String, Error> {
    derive_mnemonic_with(&Secp256k1::signing_only(), root, words, index)
}

/// The same, with a context of the caller.
pub fn derive_mnemonic_with<C: Signing>(
    secp: &Secp256k1<C>,
    root: &HdKey,
    words: usize,
    index: u32,
) -> Result<String, Error> {
    if !matches!(words, 12 | 18 | 24) {
        return Err(Error::ValueError);
    }
    let entropy = derive_entropy_with(secp, root, APP_MNEMONIC, &[0, words as u32, index])?;
    let mnemonic = Mnemonic::from_entropy_in(Language::English, &entropy[..words * 4 / 3])
        .map_err(|_| Error::ValueError)?;
    Ok(mnemonic.to_string())
}

/// A private key at `index` as WIF text (`derive_wif`, :35-37, then `str`, ec.py:153):
/// the first 32 bytes of the entropy, compressed, with the prefix of main.
pub fn derive_wif(root: &HdKey, index: u32) -> Result<String, Error> {
    derive_wif_with(&Secp256k1::signing_only(), root, index)
}

/// The same, with a context of the caller.
pub fn derive_wif_with<C: Signing>(
    secp: &Secp256k1<C>,
    root: &HdKey,
    index: u32,
) -> Result<String, Error> {
    let entropy = derive_entropy_with(secp, root, APP_WIF, &[index])?;
    let secret =
        bitcoin::secp256k1::SecretKey::from_slice(&entropy[..32]).map_err(|_| Error::ValueError)?;
    Ok(crate::key::Wif {
        secret,
        compressed: true,
        prefix: WIF_MAIN,
    }
    .to_string())
}

/// A master private key at `index`, base58 (`derive_xprv`, :40-42, then `str`,
/// bip32.py:94-102).
pub fn derive_xprv(root: &HdKey, index: u32) -> Result<String, Error> {
    derive_xprv_with(&Secp256k1::signing_only(), root, index)
}

/// The same, with a context of the caller.
pub fn derive_xprv_with<C: Signing>(
    secp: &Secp256k1<C>,
    root: &HdKey,
    index: u32,
) -> Result<String, Error> {
    let entropy = derive_entropy_with(secp, root, APP_XPRV, &[index])?;
    HdKey::from_raw(xprv_bytes(&entropy))?.to_base58(None)
}

/// The 78 bytes of the master private key the entropy of application 32' makes: the last
/// 32 bytes of the entropy are the key and the first 32 its chain code, at depth zero, a
/// master key of the version of main (the order of BIP-85, which reverses the one of
/// BIP-32).
fn xprv_bytes(entropy: &[u8; 64]) -> [u8; 78] {
    let mut raw = [0u8; 78];
    raw[..4].copy_from_slice(&XPRV);
    raw[13..45].copy_from_slice(&entropy[..32]);
    raw[46..78].copy_from_slice(&entropy[32..]);
    raw
}

/// `bytes` bytes of entropy at `index`, 16 to 64 (`derive_hex`, :45-53): the first bytes
/// of it.
pub fn derive_hex(root: &HdKey, bytes: usize, index: u32) -> Result<Vec<u8>, Error> {
    derive_hex_with(&Secp256k1::signing_only(), root, bytes, index)
}

/// The same, with a context of the caller.
pub fn derive_hex_with<C: Signing>(
    secp: &Secp256k1<C>,
    root: &HdKey,
    bytes: usize,
    index: u32,
) -> Result<Vec<u8>, Error> {
    if !(16..=64).contains(&bytes) {
        return Err(Error::ValueError);
    }
    let entropy = derive_entropy_with(secp, root, APP_HEX, &[bytes as u32, index])?;
    Ok(entropy[..bytes].to_vec())
}

/// `bytes` as the BIP-85 app writes them to the card: lowercase hex (`hexlify(raw).decode()`,
/// src/apps/bip85.py:168).
pub fn hex_text(bytes: &[u8]) -> String {
    bytes.to_hex_string(Case::Lower)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::mnemonic;

    /// The test mnemonic of the spec: public test material.
    const WORDS: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
    /// The root key of the first test vector of BIP-32: the key of every test vector of BIP-85.
    const BIP_ROOT: &str = "xprv9s21ZrQH143K2LBWUUQRFXhucrQqBpKdRRxNVq2zBqsx8HVqFk2uYo8kmbaLLHRdqtQpUm98uKfu3vca1LqdGhUtyoFnCNkfmXRyPXLjbKb";

    fn root() -> HdKey {
        mnemonic::root_key(WORDS, "").expect("root key")
    }

    fn bip_root() -> HdKey {
        HdKey::parse(BIP_ROOT).expect("the root of the vectors of the BIP")
    }

    /// The test vectors of BIP-85 itself (bip-0085.mediawiki, v2.1.1): the entropy of its
    /// two first cases, and the four applications the app of the legacy saves.
    #[test]
    fn the_vectors_of_the_bip() {
        let root = bip_root();
        for (index, entropy) in [
            (0, "efecfbccffea313214232d29e71563d941229afb4338c21f9517c41aaa0d16f00b83d2a09ef747e7a64e8e2bd5a14869e693da66ce94ac2da570ab7ee48618f7"),
            (1, "70c6e3e8ebee8dc4c0dbba66076819bb8c09672527c4277ca8729532ad711872218f826919f6b67218adde99018a6df9095ab2b58d803b5b93ec9802085a690e"),
        ] {
            let found = derive_entropy(&root, 0, &[index]).expect("entropy");
            assert_eq!(hex_text(&found[..]), entropy, "the entropy of the BIP at m/83696968h/0h/{index}h");
        }
        for (words, mnemonic) in [
            (12, "girl mad pet galaxy egg matter matrix prison refuse sense ordinary nose"),
            (18, "near account window bike charge season chef number sketch tomorrow excuse sniff circle vital hockey outdoor supply token"),
            (24, "puppy ocean match cereal symbol another shed magic wrap hammer bulb intact gadget divorce twin tonight reason outdoor destroy simple truth cigar social volcano"),
        ] {
            assert_eq!(derive_mnemonic(&root, words, 0).expect("mnemonic"), mnemonic, "{words} words at index 0");
        }
        assert_eq!(
            derive_wif(&root, 0).expect("wif"),
            "Kzyv4uF39d4Jrw2W7UryTHwZr1zQVNk4dAFyqE6BuMrMh1Za7uhp",
            "the WIF of the BIP"
        );
        assert_eq!(
            derive_xprv(&root, 0).expect("xprv"),
            "xprv9s21ZrQH143K2srSbCSg4m4kLvPMzcWydgmKEnMmoZUurYuBuYG46c6P71UGXMzmriLzCCBvKQWBUv3vPB3m1SATMhp3uEjXHJ42jFg7myX",
            "the xprv of the BIP"
        );
        assert_eq!(
            derive_hex(&root, 64, 0).as_ref().map(|found| hex_text(found)),
            Ok(String::from(
                "492db4698cf3b73a5a24998aa3e9d7fa96275d85724a91e71aa2d645442f878555d078fd1f1f67e368976f04137b1f7a0d19232136ca50c44614af72b5582a5c"
            )),
            "the 64 bytes of the BIP"
        );
    }

    /// What `embit.bip85` of the firmware gives for the test mnemonic of the spec: the
    /// published BIP-85, as the vectors above say. Each line was taken by running the
    /// module of the legacy's tree under CPython, not from this crate
    /// (`rust/board/tools/legacy_files.py`, which writes them with `--out`).
    #[test]
    fn the_answers_of_the_firmware_for_the_test_mnemonic() {
        let root = root();
        for (words, index, expected) in [
            (12, 0, "prosper short ramp prepare exchange stove life snack client enough purpose fold"),
            (12, 1, "sing slogan bar group gauge sphere rescue fossil loyal vital model desert"),
            (18, 0, "winter brother stamp provide uniform useful doctor prevent venue upper peasant auto view club next clerk tone fox"),
            (18, 1, "gadget keen satisfy behave taxi imitate under plunge place welcome ticket lyrics govern daring prosper ball easily opera"),
            (24, 0, "stick exact spice sock filter ginger museum horse kit multiply manual wear grief demand derive alert quiz fault december lava picture immune decade jaguar"),
            (24, 1, "trade clock mom turtle clutch love surge truth bus reward hover truck palm paddle fossil near group cactus alley gas borrow amateur learn leisure"),
        ] {
            assert_eq!(derive_mnemonic(&root, words, index).expect("mnemonic"), expected, "{words} words at {index}");
        }
        // (the order of the two halves of the xprv is held by the xprv of the two tests with
        // vectors: `the_vectors_of_the_bip` and `the_key_the_xprv_and_the_entropy_are_the_firmware_s`)
    }

    /// The WIF, the master private key and the entropy the firmware derives from the test
    /// mnemonic: the shapes of the BIP, with the prefixes of main on any network, as the
    /// firmware writes them (`HDKey.key` without a version, bip32.py:33-37;
    /// `PrivateKey.network`, ec.py:129-139). Taken like the words.
    #[test]
    fn the_key_the_xprv_and_the_entropy_are_the_firmware_s() {
        let root = root();
        for (index, wif, xprv) in [
            (0, "L5ZHSrU5auKHKJuK4KnyJM85gERCxjRnBTBe7ZTBdFmSCUjPNArr",
                "xprv9s21ZrQH143K378o2qoTfJeZGMSGHRkfuyoSebTPGQBH1dsMbt4tBWXVgLYbWkv7PK9C2RvYkJA3VfBjkgdS5rFSagbFicZunndqdRfmmmG"),
            (1, "L56n7eTvwZXAiSwCPbAbVCe6ocJVC8BdkoBJmTStyms8t4odFKKy",
                "xprv9s21ZrQH143K2uWC9i6HeggTxgWbisoNYNWxsds8kTtyNmmxS2P4szXENKY96gypzFvRNpud3mEquLj8jvgCLGQR3xL8s8QvDoFVPwG2AUD"),
        ] {
            assert_eq!(derive_wif(&root, index).expect("wif"), wif, "wif at {index}");
            assert_eq!(derive_xprv(&root, index).expect("xprv"), xprv, "xprv at {index}");
        }
        for (bytes, index, hex) in [
            (16, 0, "866a12e42e31a09aa8ca4f25a02e999e"),
            (32, 0, "e477d4694160a384b28ee2f72b54edcf0822fd6e1ee1780447455cdbed8f8c45"),
            (32, 1, "1cbcb9200cc786c83bc6307b112d113fb1f8426ca52aa1acdad4bb8b29a52169"),
            (64, 2, "42e2903174aaa69f66ec8dd26610bbf26a91925a6e813195a97c1e0149431c622a8ab0a8d874518b688de7b0b33a0f33c981e31b8b9aadf195db1628ab69f82b"),
        ] {
            assert_eq!(
                derive_hex(&root, bytes, index).as_ref().map(|found| hex_text(found)),
                Ok(String::from(hex)),
                "{bytes} bytes at {index}"
            );
        }
    }

    /// What the firmware refuses: a count of words BIP-39 has no mnemonic for, less than
    /// 16 or more than 64 bytes, and a step of the path from 2^31 on.
    #[test]
    fn what_the_firmware_refuses_is_refused() {
        let root = root();
        for words in [0, 15, 21, 36] {
            assert_eq!(
                derive_mnemonic(&root, words, 0),
                Err(Error::ValueError),
                "{words} words"
            );
        }
        for bytes in [0, 15, 65] {
            assert_eq!(
                derive_hex(&root, bytes, 0),
                Err(Error::ValueError),
                "{bytes} bytes"
            );
        }
        assert_eq!(derive_hex(&root, 16, 0).map(|bytes| bytes.len()), Ok(16));
        assert_eq!(derive_hex(&root, 64, 0).map(|bytes| bytes.len()), Ok(64));
        for words in [12usize, 18, 24] {
            let text = derive_mnemonic(&root, words, 0).expect("mnemonic");
            assert_eq!(text.split_whitespace().count(), words);
            assert!(crate::mnemonic::is_valid(&text), "{text}");
        }
        assert_eq!(derive_wif(&root, HARDENED), Err(Error::ValueError));
        assert_eq!(derive_mnemonic(&root, 12, HARDENED), Err(Error::ValueError));
    }

    /// One context of the caller serves the four applications: each form with a context
    /// gives what the form without one gives (which makes a context of its own per call),
    /// and refuses what it refuses.
    #[test]
    fn one_context_gives_what_a_context_per_call_gives() {
        let secp = Secp256k1::new();
        for root in [root(), bip_root()] {
            for index in 0..3u32 {
                assert_eq!(
                    derive_mnemonic_with(&secp, &root, 24, index),
                    derive_mnemonic(&root, 24, index),
                    "the mnemonic at {index}"
                );
                assert_eq!(
                    derive_wif_with(&secp, &root, index),
                    derive_wif(&root, index),
                    "the WIF at {index}"
                );
                assert_eq!(
                    derive_xprv_with(&secp, &root, index),
                    derive_xprv(&root, index),
                    "the xprv at {index}"
                );
                assert_eq!(
                    derive_hex_with(&secp, &root, 32, index),
                    derive_hex(&root, 32, index),
                    "the entropy at {index}"
                );
            }
            assert_eq!(
                derive_mnemonic_with(&secp, &root, 15, 0),
                Err(Error::ValueError),
                "15 words"
            );
            assert_eq!(
                derive_hex_with(&secp, &root, 65, 0),
                Err(Error::ValueError),
                "65 bytes"
            );
            assert_eq!(
                derive_wif_with(&secp, &root, HARDENED),
                Err(Error::ValueError),
                "an index from 2^31 on"
            );
        }
    }

    /// The crate of the ecosystem derives the same: `bip85_extended` 1.1.0 (MIT), on the
    /// two roots, every count of words, four lengths and four indices, and the entropy
    /// under each application read through the crate's own `derive` (which takes the path
    /// from the application on). It refuses what the
    /// module refuses. The crate needs an operating system, so this holds the composition
    /// to it where the tests run; the firmware links the composition alone (#171).
    #[cfg(feature = "std")]
    #[test]
    fn the_crate_of_the_ecosystem_derives_the_same() {
        use bitcoin::bip32::{ChildNumber, DerivationPath, Xpriv};
        use bitcoin::key::Secp256k1;
        use std::str::FromStr;

        let secp = Secp256k1::new();
        let hardened = |path: &[u32]| {
            DerivationPath::from(
                path.iter()
                    .map(|i| ChildNumber::from_hardened_idx(*i).expect("below 2^31"))
                    .collect::<Vec<_>>(),
            )
        };
        for root in [root(), bip_root()] {
            let theirs = Xpriv::from_str(&root.to_base58(None).expect("xprv"))
                .expect("the root, for the crate");
            for words in [12u32, 18, 24] {
                for index in 0..4u32 {
                    let mnemonic = bip85_extended::to_mnemonic(&secp, &theirs, words, index)
                        .expect("the crate's mnemonic")
                        .to_string();
                    assert_eq!(
                        derive_mnemonic(&root, words as usize, index).expect("ours"),
                        mnemonic,
                        "{words} words at {index}"
                    );
                }
            }
            for index in 0..4u32 {
                let wif = bip85_extended::to_wif(&secp, &theirs, index)
                    .expect("the crate's wif")
                    .to_string();
                assert_eq!(
                    derive_wif(&root, index).expect("ours"),
                    wif,
                    "wif at {index}"
                );
                let xprv = bip85_extended::to_xprv(&secp, &theirs, index)
                    .expect("the crate's xprv")
                    .to_string();
                assert_eq!(
                    derive_xprv(&root, index).expect("ours"),
                    xprv,
                    "xprv at {index}"
                );
                for bytes in [16u32, 24, 32, 64] {
                    let hex = bip85_extended::to_hex(&secp, &theirs, bytes, index)
                        .expect("the crate's hex");
                    assert_eq!(
                        derive_hex(&root, bytes as usize, index)
                            .as_ref()
                            .map(|found| hex_text(found)),
                        Ok(hex),
                        "{bytes} bytes at {index}"
                    );
                }
            }
            for (application, path) in [
                (39u32, vec![0, 12, 3]),
                (2, vec![3]),
                (32, vec![3]),
                (128169, vec![32, 3]),
            ] {
                let entropy = match application {
                    39 => derive_entropy(&root, APP_MNEMONIC, &path),
                    2 => derive_entropy(&root, APP_WIF, &path),
                    32 => derive_entropy(&root, APP_XPRV, &path),
                    _ => derive_entropy(&root, APP_HEX, &path),
                }
                .expect("entropy");
                // the crate's `derive` takes the path from the application on: m/<app>h/…h
                let full = [vec![application], path.clone()].concat();
                assert_eq!(
                    bip85_extended::derive(&secp, &theirs, &hardened(&full))
                        .expect("the crate's entropy"),
                    entropy.to_vec(),
                    "application {application}"
                );
            }
        }
        // what the firmware refuses, the crate refuses
        let root = root();
        let theirs =
            Xpriv::from_str(&root.to_base58(None).expect("xprv")).expect("the root, for the crate");
        assert!(
            bip85_extended::to_mnemonic(&secp, &theirs, 15, 0).is_err(),
            "15 words"
        );
        for bytes in [15u32, 65] {
            assert!(
                bip85_extended::to_hex(&secp, &theirs, bytes, 0).is_err(),
                "{bytes} bytes"
            );
        }
        assert!(
            bip85_extended::to_wif(&secp, &theirs, HARDENED).is_err(),
            "an index from 2^31 on"
        );
        assert!(
            bip85_extended::to_mnemonic(&secp, &theirs, 12, HARDENED).is_err(),
            "an index from 2^31 on"
        );
    }
}
