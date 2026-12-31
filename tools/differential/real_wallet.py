#!/usr/bin/env python3
"""The host side of the real wallet behind `boot.wallet = "real"` (SPECTER-DIFF-FUZZ,
specte-rs#442 c8249448863; amperstrand-ops#761).

The touch driver (`rust/board/device/examples/touch_seq.rs`) boots a case with the real
wallet (`RealCrypto`, the wallet of the `loopback` example's `--wallet=real`) and a key made in
memory from the case id. This module derives the same key here, from the same spec, written a
second time — so a run can say ahead of it what the driver will carry for the key, and check
after it that the driver carried that and nothing more:

    entropy   HMAC-SHA256(key=b"specter-diff-fuzz", msg=<case id as UTF-8>)[0:16]
              (the id as text: a JSON string as it is, anything else as JSON writes it — `0`)
    words     BIP-39 English, 12 words, from the 16 bytes (checksum: the first 4 bits of SHA-256)
    seed      PBKDF2-HMAC-SHA512(words, "mnemonic" + passphrase, 2048 rounds, 64 bytes)
    master    BIP-32 from the seed: HMAC-SHA512(key=b"Bitcoin seed", seed) -> key = [0:32], chain = [32:64]
    xpub      base-58 (check) of version(4) depth(1) parent-fingerprint(4) child(4) chain(32) | 33

The words need the repository's `mnemonic` package (requirements.txt, as `corpus.py` reads it
for its guard); the seed, the keys and the digests need the standard library alone.
[`fingerprint`] is what the driver carries for a text: `{"len", "sha256"}` of the text, never
the text — its redaction, computed ahead of the run. With no text it is the canonical xpub
of the case's key at `m/84h/<coin>h`; [`driver_check`] holds a driver binary to it.
"""

import hashlib
import hmac
import json
import os
import subprocess
import unicodedata

DERIVATION_KEY = b"specter-diff-fuzz"
WORDS = 12
# the version bytes of an extended public key, as BIP-32 names them (regtest shares testnet's
# in rust-bitcoin; SLIP-132's own names of an account are not made here)
XPUB_VERSIONS = {"main": 0x0488B21E, "test": 0x043587CF, "signet": 0x043587CF, "regtest": 0x043587CF}
COINS = {"main": 0, "test": 1, "signet": 1, "regtest": 1}
# the default location of the driver, as `tools/differential/touch.py` builds it
DRIVER = os.path.join(os.getenv("CARGO_TARGET_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "build", "cargo-target"),
                      "x86_64-unknown-linux-gnu", "debug", "examples", "touch_seq")

# secp256k1
P = 2 ** 256 - 2 ** 32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)


def case_id_text(case_id) -> str:
    """The id of a case as the driver reads it: a string as it is, anything else as JSON writes it."""
    return case_id if isinstance(case_id, str) else json.dumps(case_id, separators=(",", ":"))


def case_entropy(case_id) -> bytes:
    """The 16 bytes of BIP-39 entropy a case id derives: HMAC-SHA256 under the fixed key, cut."""
    return hmac.new(DERIVATION_KEY, case_id_text(case_id).encode("utf-8"), hashlib.sha256).digest()[:16]


def _mnemonic():
    """The repository's `mnemonic` package, or None where it is not installed."""
    try:
        from mnemonic import Mnemonic
        return Mnemonic("english")
    except Exception:
        return None


def words_of(case_id) -> str:
    """The 12 BIP-39 words of a case's key, as the device shows a key it makes (`generate`)."""
    english = _mnemonic()
    if english is None:
        raise RuntimeError("the `mnemonic` package is not installed (requirements.txt of the repository)")
    return english.to_mnemonic(case_entropy(case_id))


def seed_of(words: str, passphrase: str = "") -> bytes:
    """The BIP-39 seed of words and a passphrase (NFKD, "mnemonic" before the passphrase, 2048 rounds)."""
    salt = "mnemonic" + unicodedata.normalize("NFKD", passphrase)
    return hashlib.pbkdf2_hmac("sha512", unicodedata.normalize("NFKD", words).encode("utf-8"), salt.encode("utf-8"), 2048)


def fingerprint_text(text: str) -> dict:
    """What the driver carries for a text it will not say: its length in characters and its SHA-256."""
    return {"redacted": True, "len": len(text), "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}


# ----------------------------------------------------------------- the digests the key needs

def _ripemd160(data: bytes) -> bytes:
    """RIPEMD-160 in the standard library alone (Dobbertin, Bosselaers, Preneel, 1996): OpenSSL 3
    does not always give it to `hashlib` (it sits in its legacy provider)."""
    left_r = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 7, 4, 13, 1, 10, 6, 15, 3, 12, 0, 9, 5, 2, 14, 11, 8,
              3, 10, 14, 4, 9, 15, 8, 1, 2, 7, 0, 6, 13, 11, 5, 12, 1, 9, 11, 10, 0, 8, 12, 4, 13, 3, 7, 15, 14, 5, 6, 2,
              4, 0, 5, 9, 7, 12, 2, 10, 14, 1, 3, 8, 11, 6, 15, 13]
    right_r = [5, 14, 7, 0, 9, 2, 11, 4, 13, 6, 15, 8, 1, 10, 3, 12, 6, 11, 3, 7, 0, 13, 5, 10, 14, 15, 8, 12, 4, 9, 1, 2,
               15, 5, 1, 3, 7, 14, 6, 9, 11, 8, 12, 2, 10, 0, 4, 13, 8, 6, 4, 1, 3, 11, 15, 0, 5, 12, 2, 13, 9, 7, 10, 14,
               12, 15, 10, 4, 1, 5, 8, 7, 6, 2, 13, 14, 0, 3, 9, 11]
    left_s = [11, 14, 15, 12, 5, 8, 7, 9, 11, 13, 14, 15, 6, 7, 9, 8, 7, 6, 8, 13, 11, 9, 7, 15, 7, 12, 15, 9, 11, 7, 13, 12,
              11, 13, 6, 7, 14, 9, 13, 15, 14, 8, 13, 6, 5, 12, 7, 5, 11, 12, 14, 15, 14, 15, 9, 8, 9, 14, 5, 6, 8, 6, 5, 12,
              9, 15, 5, 11, 6, 8, 13, 12, 5, 12, 13, 14, 11, 8, 5, 6]
    right_s = [8, 9, 9, 11, 13, 15, 15, 5, 7, 7, 8, 11, 14, 14, 12, 6, 9, 13, 15, 7, 12, 8, 9, 11, 7, 7, 12, 7, 6, 15, 13, 11,
               9, 7, 15, 11, 8, 6, 6, 14, 12, 13, 5, 14, 13, 13, 7, 5, 15, 5, 8, 11, 14, 14, 6, 14, 6, 9, 12, 9, 12, 5, 15, 8,
               8, 5, 12, 9, 12, 5, 14, 6, 8, 13, 6, 5, 15, 13, 11, 11]
    left_k = [0x00000000, 0x5A827999, 0x6ED9EBA1, 0x8F1BBCDC, 0xA953FD4E]
    right_k = [0x50A28BE6, 0x5C4DD124, 0x6D703EF3, 0x7A6D76E9, 0x00000000]
    mask = 0xFFFFFFFF

    def f(j, x, y, z):
        if j < 16:
            return x ^ y ^ z
        if j < 32:
            return (x & y) | ((~x) & z)
        if j < 48:
            return (x | ((~y) & mask)) ^ z
        if j < 64:
            return (x & z) | (y & ((~z) & mask))
        return x ^ (y | ((~z) & mask))

    def rol(x, n):
        return ((x << n) | (x >> (32 - n))) & mask

    message = bytearray(data)
    message.append(0x80)
    while len(message) % 64 != 56:
        message.append(0)
    message += (8 * len(data)).to_bytes(8, "little")
    h = [0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0]
    for offset in range(0, len(message), 64):
        x = [int.from_bytes(message[offset + 4 * i: offset + 4 * i + 4], "little") for i in range(16)]
        a, b, c, d, e = h
        aa, bb, cc, dd, ee = h
        for j in range(80):
            t = rol((a + f(j, b, c, d) + x[left_r[j]] + left_k[j // 16]) & mask, left_s[j])
            a, e, d, c, b = e, d, rol(c, 10), b, (t + e) & mask
            t = rol((aa + f(79 - j, bb, cc, dd) + x[right_r[j]] + right_k[j // 16]) & mask, right_s[j])
            aa, ee, dd, cc, bb = ee, dd, rol(cc, 10), bb, (t + ee) & mask
        t = (h[1] + c + dd) & mask
        h[1] = (h[2] + d + ee) & mask
        h[2] = (h[3] + e + aa) & mask
        h[3] = (h[4] + a + bb) & mask
        h[4] = (h[0] + b + cc) & mask
        h[0] = t
    return b"".join(word.to_bytes(4, "little") for word in h)


def ripemd160(data: bytes) -> bytes:
    """RIPEMD-160: OpenSSL's where `hashlib` has it, the library's own otherwise."""
    try:
        return hashlib.new("ripemd160", data).digest()
    except (ValueError, TypeError):
        return _ripemd160(data)


def hash160(data: bytes) -> bytes:
    return ripemd160(hashlib.sha256(data).digest())


def _point_add(p, q):
    if p is None:
        return q
    if q is None:
        return p
    (x1, y1), (x2, y2) = p, q
    if x1 == x2 and (y1 + y2) % P == 0:
        return None
    if p == q:
        slope = (3 * x1 * x1) * pow(2 * y1, -1, P) % P
    else:
        slope = (y2 - y1) * pow(x2 - x1, -1, P) % P
    x3 = (slope * slope - x1 - x2) % P
    return (x3, (slope * (x1 - x3) - y1) % P)


def _point_mul(scalar: int, point):
    result = None
    while scalar:
        if scalar & 1:
            result = _point_add(result, point)
        point = _point_add(point, point)
        scalar >>= 1
    return result


def public_key(secret: int) -> bytes:
    """The 33-byte compressed public key of a secret on secp256k1."""
    x, y = _point_mul(secret % N, G)
    return (b"\x02" if y % 2 == 0 else b"\x03") + x.to_bytes(32, "big")


def _base58(data: bytes) -> str:
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    number = int.from_bytes(data, "big")
    out = ""
    while number:
        number, digit = divmod(number, 58)
        out = alphabet[digit] + out
    return "1" * (len(data) - len(data.lstrip(b"\x00"))) + out


def base58check(data: bytes) -> str:
    return _base58(data + hashlib.sha256(hashlib.sha256(data).digest()).digest()[:4])


def _parse_path(path: str):
    """`m/84h/0h` (or `m/84'/0'`, `m/84H`) as BIP-32 child numbers."""
    numbers = []
    for step in path.strip().strip("/").split("/"):
        if step in ("m", ""):
            continue
        hardened = step[-1:] in ("h", "H", "'")
        numbers.append(int(step[:-1] if hardened else step) | (0x80000000 if hardened else 0))
    return numbers


def master_of(seed: bytes):
    """(secret, chain code) of the BIP-32 master key of a seed: HMAC-SHA512 under "Bitcoin seed"
    (BIP-32), the key the first 32 bytes and the chain code the last."""
    digest = hmac.new(b"Bitcoin seed", seed, hashlib.sha512).digest()
    secret = int.from_bytes(digest[:32], "big")
    if secret == 0 or secret >= N:
        raise ValueError("the seed makes no BIP-32 key")
    return secret, digest[32:64]


def xpub_from_seed(seed: bytes, path: str = "m", network: str = "main") -> str:
    """The canonical extended public key (BIP-32's own version byte, base-58 with the check
    sum) of a seed at a path — the `canonical` of what the device's screen of a master public
    key shows (`xpub_export` of `specte-wallet`). Hardened steps only where the path says so."""
    numbers = _parse_path(path)
    secret, chain = master_of(seed)
    parent = b"\x00\x00\x00\x00"
    child = 0
    for child in numbers:
        parent = hash160(public_key(secret))[:4]
        data = (b"\x00" + secret.to_bytes(32, "big") if child >= 0x80000000 else public_key(secret)) + child.to_bytes(4, "big")
        digest = hmac.new(chain, data, hashlib.sha512).digest()
        secret = (int.from_bytes(digest[:32], "big") + secret) % N
        chain = digest[32:]
    body = XPUB_VERSIONS[network].to_bytes(4, "big") + bytes([len(numbers)]) + parent + child.to_bytes(4, "big") + chain + public_key(secret)
    return base58check(body)


def master_fingerprint(case_id, passphrase: str = "") -> str:
    """The fingerprint of the master key of a case's wallet as the host reads it: eight lowercase hex characters."""
    secret, _ = master_of(seed_of(words_of(case_id), passphrase))
    return hash160(public_key(secret))[:4].hex()


def canonical_xpub(case_id, path: str = None, network: str = "main", passphrase: str = "") -> str:
    """The canonical xpub of a case's wallet; the path defaults to the account `m/84h/<coin>h`."""
    if path is None:
        path = "m/84h/%dh" % COINS[network]
    return xpub_from_seed(seed_of(words_of(case_id), passphrase), path, network)


def fingerprint(case_id, path: str = None, network: str = "main", text: str = None) -> dict:
    """`{"len", "sha256"}` of what the driver would carry for the xpub of a case's wallet — the
    canonical xpub at `path`, or of `text` where one is given. Never the text."""
    return fingerprint_text(text if text is not None else canonical_xpub(case_id, path, network))


# ----------------------------------------------------------------- held to the driver

def _ask(driver: str, case: dict) -> dict:
    said = subprocess.run([driver], input=json.dumps(case) + "\n", capture_output=True, text=True, timeout=120).stdout
    lines = [line for line in said.splitlines() if line.strip()]
    if len(lines) != 1:
        raise RuntimeError("the driver at %s answered %d lines for one case" % (driver, len(lines)))
    return json.loads(lines[0])


def driver_check(case_id, driver: str = None, state: str = "pin.enter") -> dict:
    """The driver held to this module: `hello` offers the real wallet; the boot entry of a case
    with `wallet: real` carries the fingerprint of the master key this module derives (as its
    digest — that is all the trace may carry); every text area is redacted with a digest; and
    no word of the key and no text shaped like a key is anywhere in the answer."""
    driver = driver or DRIVER
    if not os.path.isfile(driver):
        return {"skipped": "no driver at %s" % driver}
    hello = _ask(driver, {"id": 0, "cmd": "hello"})
    if "real" not in (hello["answer"].get("wallet") or []) or "touch_seq" not in hello["answer"].get("commands", []):
        raise AssertionError("the driver does not offer the real wallet: %s" % json.dumps(hello)[:300])
    words = words_of(case_id)
    events = [{"t": "poll"}, {"t": "clock", "ns": 450000000}, {"t": "host", "line": "fingerprint"}]
    the_case = {"id": case_id, "cmd": "touch_seq", "v": 1, "boot": {"state": state, "vars": {}, "wallet": "real", "clock_ns": 0}, "events": events}
    answer = _ask(driver, the_case)["answer"]
    if "trace" not in answer:
        raise AssertionError("the driver did not boot the real wallet: %s" % json.dumps(answer)[:300])
    said_words = answer["trace"][0]["event"]["wallet_up"].get("words")
    if said_words != fingerprint_text(words):
        raise AssertionError("the words the driver derives are not this module's: %s vs %s" % (json.dumps(said_words), json.dumps(fingerprint_text(words))))
    said = answer["trace"][0]["event"]["wallet_up"]["fingerprint"]
    if said != fingerprint_text(master_fingerprint(case_id)):
        raise AssertionError("the driver's fingerprint of the master key is not this module's: %s vs %s" % (json.dumps(said), json.dumps(fingerprint_text(master_fingerprint(case_id)))))
    texts = _strings(answer)
    # a word of the key the screen says with the recorded answers too is a label, not the key
    the_case["boot"]["wallet"] = "vector"
    labels = set(piece for text in _strings(_ask(driver, the_case)["answer"]) for piece in text.replace("_", " ").split())
    for word in words.split():
        if word in labels:
            continue
        if any(word in text.replace("_", " ").split() for text in texts):
            raise AssertionError("a word of the key is in the answer of the driver: %r" % word)
    for text in texts:
        if len(text) >= 26 and any(c.isdigit() for c in text) and any(c.isalpha() for c in text) and " " not in text:
            raise AssertionError("a text shaped like a key is in the answer of the driver: %r" % text[:40])
    for step in answer["trace"]:
        for area in step["widgets"]["areas"]:
            if area.get("redacted") is not True or len(area.get("sha256", "")) != 64:
                raise AssertionError("an area is not redacted: %s" % json.dumps(area))
    return {"hello_wallet": hello["answer"]["wallet"], "fingerprint": said, "areas": sum(len(s["widgets"]["areas"]) for s in answer["trace"])}


def _strings(value, out=None):
    out = [] if out is None else out
    if isinstance(value, dict):
        for key, item in value.items():
            if key != "sha256":
                _strings(item, out)
    elif isinstance(value, list):
        for item in value:
            _strings(item, out)
    elif isinstance(value, str):
        out.append(value)
    return out


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("case_id", help="the id of a case, as the driver reads it")
    parser.add_argument("--path", help="the derivation of the xpub (default: the account m/84h/<coin>h)")
    parser.add_argument("--network", default="main", choices=sorted(XPUB_VERSIONS))
    parser.add_argument("--driver", help="hold the driver binary at this path to the module")
    args = parser.parse_args()
    said = {"id": args.case_id, "entropy": fingerprint_text(case_entropy(args.case_id).hex()), "master_fingerprint": fingerprint_text(master_fingerprint(args.case_id)),
            "xpub": fingerprint(args.case_id, args.path, args.network)}
    if args.driver:
        said["driver"] = driver_check(args.case_id, args.driver)
    print(json.dumps(said, indent=1, sort_keys=True))
