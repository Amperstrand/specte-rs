//! BIP-85 the way the legacy firmware derives it: the `bip85` of the embit vendored in the
//! firmware (f469-disco/libs/common/embit/src/embit/bip85.py, at eb6104fd), which is the
//! draft BIP-85 was before it was finished, and **not** BIP-85 as published.
//!
//! The two do not give the same words for any key and index. The published one derives
//! `HMAC-SHA512(key = the root key, "bip-entropy-from-k" ‖ index)`. The firmware derives
//! `m/83696968h/<application>h/…h` first, and takes `HMAC-SHA512(key = "bip-entropy-from-k",
//! the private key there)` (`derive_entropy`, :14-21). For the test mnemonic of the spec, a
//! 12-word mnemonic at index 1: the firmware gives `sing slogan bar group …`, the published
//! BIP-85 `mirror gap margin pear …`. The firmware is the oracle, so this is what the
//! device derives.
//!
//! **Why code of our own** (AGENTS.md: a crate in use before code of our own, and an issue
//! that says why): the crates of the ecosystem that derive BIP-85 (`bip85`, `bip85_extended`)
//! derive the published one, and none derives the firmware's. Issue: #171. The primitives
//! are the crates': BIP-32 is [`HdKey`], HMAC-SHA512 is `bitcoin::hashes`, the words are the
//! `bip39` crate's, the text of a key is base58.
//!
//! Four derivations, as the BIP-85 app of the legacy saves them (`src/apps/bip85.py`): a
//! mnemonic of 12, 18 or 24 words (:107-109), a WIF private key (:146), a master private
//! key (:150) and raw entropy of 16 to 64 bytes (:167). What comes out is test material
//! when the root is: nothing here is a way to store a secret, only the legacy's own
//! derivation of it.

use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;

use bitcoin::hex::{Case, DisplayHex};
use bitcoin::secp256k1::hashes::hmac::{Hmac, HmacEngine};
use bitcoin::secp256k1::hashes::{sha512, Hash, HashEngine};
use bip39::{Language, Mnemonic};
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

/// `derive_entropy` of the firmware (:14-21): 64 bytes of HMAC-SHA512, keyed with
/// `bip-entropy-from-k` itself, over the 32 bytes of the private key at
/// `m/83696968h/<app>h/…h`. A step of the path from 2^31 on is a `ValueError`, as it is
/// there.
fn derive_entropy(root: &HdKey, app: u32, path: &[u32]) -> Result<Zeroizing<[u8; 64]>, Error> {
    if path.iter().any(|step| *step >= HARDENED) {
        return Err(Error::ValueError);
    }
    let mut derivation = vec![BIP85_PURPOSE + HARDENED, app + HARDENED];
    derivation.extend(path.iter().map(|step| step + HARDENED));
    let derived = root.derive(&derivation)?;
    let secret = Zeroizing::new(derived.secret_key()?.secret_bytes());
    let mut engine = HmacEngine::<sha512::Hash>::new(BIP85_MAGIC);
    HashEngine::input(&mut engine, &secret[..]);
    Ok(Zeroizing::new(*Hmac::from_engine(engine).as_byte_array()))
}

/// A mnemonic of `words` words (12, 18 or 24) at `index` (`derive_mnemonic`, :24-32): the
/// first third of the entropy in bytes that the words hold in bits.
pub fn derive_mnemonic(root: &HdKey, words: usize, index: u32) -> Result<String, Error> {
    if !matches!(words, 12 | 18 | 24) {
        return Err(Error::ValueError);
    }
    let entropy = derive_entropy(root, APP_MNEMONIC, &[0, words as u32, index])?;
    let mnemonic = Mnemonic::from_entropy_in(Language::English, &entropy[..words * 4 / 3])
        .map_err(|_| Error::ValueError)?;
    Ok(mnemonic.to_string())
}

/// A private key at `index` as WIF text (`derive_wif`, :35-37, then `str`, ec.py:153):
/// the first 32 bytes of the entropy, compressed, with the prefix of main.
pub fn derive_wif(root: &HdKey, index: u32) -> Result<String, Error> {
    let entropy = derive_entropy(root, APP_WIF, &[index])?;
    let secret = bitcoin::secp256k1::SecretKey::from_slice(&entropy[..32])
        .map_err(|_| Error::ValueError)?;
    Ok(crate::key::Wif { secret, compressed: true, prefix: WIF_MAIN }.to_string())
}

/// A master private key at `index`, base58 (`derive_xprv`, :40-42, then `str`,
/// bip32.py:94-102): the last 32 bytes of the entropy are the key and the first 32 its
/// chain code, at depth zero, a master key of the version of main.
pub fn derive_xprv(root: &HdKey, index: u32) -> Result<String, Error> {
    let entropy = derive_entropy(root, APP_XPRV, &[index])?;
    let mut raw = [0u8; 78];
    raw[..4].copy_from_slice(&XPRV);
    raw[13..45].copy_from_slice(&entropy[..32]);
    raw[46..78].copy_from_slice(&entropy[32..]);
    HdKey::from_raw(raw)?.to_base58(None)
}

/// `bytes` bytes of entropy at `index`, 16 to 64 (`derive_hex`, :45-53): the first bytes
/// of it.
pub fn derive_hex(root: &HdKey, bytes: usize, index: u32) -> Result<Vec<u8>, Error> {
    if !(16..=64).contains(&bytes) {
        return Err(Error::ValueError);
    }
    let entropy = derive_entropy(root, APP_HEX, &[bytes as u32, index])?;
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

    fn root() -> HdKey {
        mnemonic::root_key(WORDS, "").expect("root key")
    }

    /// What `embit.bip85` of the firmware gives for the test mnemonic. Each line was taken
    /// by running the module of the legacy's tree under CPython, not from this crate
    /// (`legacy_expectations.py`, docs/research/experiments/2026-12-10-storage/): the
    /// oracle of this module.
    #[test]
    fn the_words_are_the_firmware_s_not_the_published_bip85() {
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
        // the published BIP-85 gives other words for the same key and index: the module
        // does not derive that one
        let published = |index: u32| {
            let mut engine = HmacEngine::<sha512::Hash>::new(
                &root.secret_key().expect("private").secret_bytes(),
            );
            HashEngine::input(&mut engine, b"bip-entropy-from-k");
            HashEngine::input(&mut engine, &index.to_be_bytes());
            let hmac = Hmac::from_engine(engine);
            let entropy = hmac.as_byte_array();
            Mnemonic::from_entropy_in(Language::English, &entropy[..16]).expect("mnemonic").to_string()
        };
        assert_eq!(
            published(1),
            "mirror gap margin pear dignity robot property amount depend slim casino idle"
        );
        assert_ne!(published(1), derive_mnemonic(&root, 12, 1).expect("mnemonic"));
    }

    /// The WIF, the master private key and the entropy the firmware derives from the test
    /// mnemonic: its own shapes, with the prefixes of main on any network. Taken like the
    /// words.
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
        // the key of the xprv is the second half of the entropy, its chain code the first
        let entropy = derive_entropy(&root, APP_XPRV, &[1]).expect("entropy");
        let mut raw = [0u8; 78];
        raw[..4].copy_from_slice(&XPRV);
        raw[13..45].copy_from_slice(&entropy[..32]);
        raw[46..78].copy_from_slice(&entropy[32..]);
        assert_eq!(HdKey::from_raw(raw).expect("key"), HdKey::parse(&derive_xprv(&root, 1).expect("xprv")).expect("parsed"));
    }

    /// What the firmware refuses: a count of words BIP-39 has no mnemonic for, less than
    /// 16 or more than 64 bytes, and a step of the path from 2^31 on.
    #[test]
    fn what_the_firmware_refuses_is_refused() {
        let root = root();
        for words in [0, 15, 21, 36] {
            assert_eq!(derive_mnemonic(&root, words, 0), Err(Error::ValueError), "{words} words");
        }
        for bytes in [0, 15, 65] {
            assert_eq!(derive_hex(&root, bytes, 0), Err(Error::ValueError), "{bytes} bytes");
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
}
