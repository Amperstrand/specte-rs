#!/usr/bin/env python3
"""The host side of the real wallet behind `boot.wallet = "real"`, held to recorded vectors
and to the driver itself (SPECTER-DIFF-FUZZ, specte-rs#442 c8249448863; amperstrand-ops#761).

    python3 tools/differential/test_real_wallet.py -v

Nothing here was run where it was written (x280 authors, the HP executes), so the vectors
below were recorded by hand from the documents that define them, and what cannot be recorded
by hand — the HMAC-SHA256 of a case id and the twelve words it makes — is held to structural
properties here and to the driver in `TestDriver` (skipped where the binary is not built;
`TOUCH_SEQ_BIN` names it):

- SHA-256("abc") = ba7816bf…15ad (FIPS 180-2); RIPEMD-160("") = 9c1185a5…8d31,
  RIPEMD-160("abc") = 8eb208f7…0bfc, RIPEMD-160("message digest") = 5d0689ef…5f36 (Dobbertin,
  Bosselaers, Preneel, 1996): the pure-Python RIPEMD-160 against them, and against the
  OpenSSL one wherever `hashlib` has it;
- BIP-32 test vector 1: the seed 000102030405060708090a0b0c0d0e0f gives the master xpub
  xpub661MyMwAqRbcFtXgS5sYJABqqG9YLmC4Q1Rdap9gSE8NqtwybGhePY2gZ29ESFjqJoCu1Rupje8YtGqsefD265TMg7usUDFdp6W1EGMcet8;
- BIP-39 (the vectors of Trezor): "abandon abandon abandon abandon abandon abandon abandon
  abandon abandon abandon abandon about" with the passphrase "TREZOR" gives the seed
  c55257c360c07c72029aebc1b53c05ed0362ada38ead3e3e9efa3708e53495531f09a6987599d18264c1e1c92f2cf141630c7a3c4ab7c81b2f001698e7463b04;
- the rest: determinism (the same id the same everything, another id another) and shapes.
"""

import hashlib
import hmac
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import real_wallet as rw  # noqa: E402

SHA256_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
RIPEMD_VECTORS = {
    b"": "9c1185a5c5e9fc54612808977ee8f548b2258d31",
    b"abc": "8eb208f7e05d987a9b044a8e98c6b087f15a0bfc",
    b"message digest": "5d0689ef49d2fae572b881b123a85ffa21595f36",
    b"a" * 200: None,  # more than one block, against OpenSSL alone
}
BIP32_SEED = bytes(range(16))
BIP32_MASTER_XPUB = "xpub661MyMwAqRbcFtXgS5sYJABqqG9YLmC4Q1Rdap9gSE8NqtwybGhePY2gZ29ESFjqJoCu1Rupje8YtGqsefD265TMg7usUDFdp6W1EGMcet8"
ABANDON = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
ABANDON_TREZOR_SEED = "c55257c360c07c72029aebc1b53c05ed0362ada38ead3e3e9efa3708e53495531f09a6987599d18264c1e1c92f2cf141630c7a3c4ab7c81b2f001698e7463b04"


def _openssl_ripemd(data):
    try:
        return hashlib.new("ripemd160", data).digest()
    except (ValueError, TypeError):
        return None


def _unbase58(text):
    """The 82 bytes of an extended key (78 and its check sum); no leading zero byte in an xpub."""
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    number = 0
    for char in text:
        number = number * 58 + alphabet.index(char)
    return number.to_bytes(82, "big")


def _on_curve(point_x: int, point_y: int) -> bool:
    return (point_y * point_y - (point_x ** 3 + 7)) % rw.P == 0


class TestDigests(unittest.TestCase):
    def test_ripemd160_against_the_vectors_and_openssl(self):
        for data, said in RIPEMD_VECTORS.items():
            ours = rw._ripemd160(data).hex()
            openssl = _openssl_ripemd(data)
            if said is not None:
                self.assertEqual(ours, said, data[:20])
            if openssl is not None:
                self.assertEqual(ours, openssl.hex(), data[:20])
            self.assertEqual(rw.ripemd160(data).hex(), ours)

    def test_fingerprint_text_is_the_redaction_of_the_driver(self):
        self.assertEqual(rw.fingerprint_text("abc"), {"redacted": True, "len": 3, "sha256": SHA256_ABC})
        self.assertEqual(rw.fingerprint_text("é")["len"], 1)


class TestBip32Bip39(unittest.TestCase):
    def test_bip32_vector_1_master(self):
        said = rw.xpub_from_seed(BIP32_SEED, "m", "main")
        self.assertEqual(said, BIP32_MASTER_XPUB)
        raw = _unbase58(said)
        self.assertEqual(raw[0:4], bytes.fromhex("0488b21e"), "the version of a mainnet xpub")
        self.assertEqual(raw[4], 0, "the master key has depth 0")
        self.assertEqual(raw[5:13], b"\x00" * 8, "no parent, child number 0")
        self.assertIn(raw[45], (2, 3), "a compressed public key")
        self.assertTrue(_on_curve(int.from_bytes(raw[46:78], "big"), _y_of(raw)))

    def test_bip39_seed_vector_with_a_passphrase(self):
        self.assertEqual(rw.seed_of(ABANDON, "TREZOR").hex(), ABANDON_TREZOR_SEED)
        self.assertEqual(len(rw.seed_of(ABANDON)), 64)

    def test_a_hardened_account_is_a_public_key_on_the_curve(self):
        said = rw.xpub_from_seed(BIP32_SEED, "m/84h/0h", "main")
        raw = _unbase58(said)
        self.assertEqual(raw[4], 2)
        self.assertEqual(raw[9:13], (0x80000000).to_bytes(4, "big"))
        self.assertIn(raw[45], (2, 3))
        self.assertEqual(len(said), 111)
        self.assertEqual(rw.xpub_from_seed(BIP32_SEED, "m/84'/0'", "main"), said)
        self.assertNotEqual(rw.xpub_from_seed(BIP32_SEED, "m", "test")[0:4], "xpub")


class TestDerivation(unittest.TestCase):
    def test_entropy_is_deterministic_and_sixteen_bytes(self):
        self.assertEqual(len(rw.case_entropy("touch-a")), 16)
        self.assertEqual(rw.case_entropy("touch-a"), rw.case_entropy("touch-a"))
        self.assertNotEqual(rw.case_entropy("touch-a"), rw.case_entropy("touch-b"))
        self.assertEqual(rw.case_id_text(0), "0")
        self.assertEqual(rw.case_id_text("0"), "0")
        self.assertEqual(rw.case_entropy(0), rw.case_entropy("0"))
        self.assertEqual(len(rw.case_entropy("")), 16)
        # the vector both sides are held to: HMAC-SHA256(specter-diff-fuzz, the id)[:16], as OpenSSL
        # gives it (the driver's test `the_derivation_is_the_documented_one_on_both_sides` says the same)
        self.assertEqual(rw.case_entropy("touch-2026-12-31-0001").hex(), "3428d69ff1e27cebbe18c11539194ceb")
        self.assertEqual(rw.case_entropy("0").hex(), "2a323ec912a997949465da91f78884eb")
        said = hmac.new(b"key", b"The quick brown fox jumps over the lazy dog", hashlib.sha256).hexdigest()
        self.assertEqual(said, "f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8")

    def test_words_seed_and_key_when_the_package_is_there(self):
        english = rw._mnemonic()
        if english is None:
            self.skipTest("the `mnemonic` package is not installed (requirements.txt)")
        words = rw.words_of("touch-2026-12-31-0001")
        self.assertEqual(len(words.split()), 12)
        self.assertTrue(english.check(words))
        self.assertEqual(words, rw.words_of("touch-2026-12-31-0001"))
        self.assertNotEqual(words, rw.words_of("touch-2026-12-31-0002"))
        self.assertTrue(all(word in english.wordlist for word in words.split()))
        master = rw.master_fingerprint("touch-2026-12-31-0001")
        self.assertEqual(len(master), 8)
        self.assertEqual(master, rw.master_fingerprint("touch-2026-12-31-0001"))
        self.assertNotEqual(master, rw.master_fingerprint("touch-2026-12-31-0002"))
        said = rw.fingerprint("touch-2026-12-31-0001")
        self.assertEqual(said["len"], 111)
        self.assertEqual(len(said["sha256"]), 64)
        self.assertEqual(said, rw.fingerprint("touch-2026-12-31-0001"))
        self.assertNotEqual(said, rw.fingerprint("touch-2026-12-31-0002"))
        # the key behind the xpub is on the curve, and the account is hardened
        raw = _unbase58(rw.canonical_xpub("touch-2026-12-31-0001"))
        self.assertEqual(raw[4], 2)
        self.assertEqual(raw[9:13], (0x80000000).to_bytes(4, "big"))
        self.assertTrue(_on_curve(int.from_bytes(raw[46:78], "big"), _y_of(raw)))


def _y_of(raw):
    """The y of a compressed public key: the even or the odd root of x³+7."""
    x = int.from_bytes(raw[46:78], "big")
    y = pow((x ** 3 + 7) % rw.P, (rw.P + 1) // 4, rw.P)
    if y % 2 != raw[45] % 2:
        y = rw.P - y
    return y


class TestDriver(unittest.TestCase):
    """The driver held to the module: skipped where the binary is not built."""

    def test_the_driver_boots_this_wallet_and_says_nothing_of_it(self):
        if rw._mnemonic() is None:
            self.skipTest("the `mnemonic` package is not installed")
        driver = os.getenv("TOUCH_SEQ_BIN") or rw.DRIVER
        if not os.path.isfile(driver):
            self.skipTest("no driver at %s (TOUCH_SEQ_BIN names it)" % driver)
        said = rw.driver_check("touch-2026-12-31-0001", driver)
        self.assertNotIn("skipped", said, said)
        self.assertEqual(said["hello_wallet"], ["vector", "real"])
        self.assertGreater(said["areas"], 0)
        self.assertEqual(rw.driver_check(0, driver)["fingerprint"]["len"], 8)


if __name__ == "__main__":
    unittest.main()
