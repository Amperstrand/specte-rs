#!/usr/bin/env python3
"""The differential run: the port against the legacy on the same cases.

  .venv/bin/python tools/differential/orchestrator.py run [--cases-per-kind N] [--seed S]
        [--kinds a,b,...] [--lenient] [--out rows.jsonl] [--summary summary.json]
  .venv/bin/python tools/differential/orchestrator.py replay <cases.jsonl> [...]
  .venv/bin/python tools/differential/orchestrator.py replay-bundle <fuzz-results.jsonl> [...]

Two processes answer every case, one JSON line each:

- the port: `rust/fuzz-driver` (built by `cargo build -p specte-fuzz-driver`), the crates of
  the workspace behind their own functions and the `Crypto` seam;
- the legacy: `mp_oracle.py`, running inside the MicroPython of the oracle
  (`bin/micropython_unix` of the legacy tree) over the legacy modules unmodified. The tree
  is `SPECTER_LEGACY_ROOT`, or the one `spec/legacy/inventory.json` names. Without the
  binary the run fails: a case is never compared against an emulation.

The cases are generated from a seed, a fixed count per kind (`KINDS`, each with what it
pairs on the two sides), so a run is reproduced by its seed and its counts, and a finding by
`replay` on the row of it.

A verdict is one of:

- `parity`: the two answers are the same, or both refuse with the same class (the QR
  encoders carry no class of the legacy: both refusing is parity there);
- `class-mismatch`, `value-mismatch`, `port-refuses`, `legacy-refuses`: what it says;
- `line-mismatch`: a host command answers another line (the port refuses where the legacy
  answers, or the reverse);
- `screen-mismatch`: a door of a mnemonic opens another screen, or a table of other
  words (the port refuses where the device asks to confirm, or the reverse);
- `refusal-text`: a host command is refused on both sides, with another text;
- `port-panic`, `port-crashed`, `legacy-crashed`: a process died on the case;
- `out-of-domain`: the typed API of the port has no room for the input (a key that is
  not 32 bytes): nothing of the port is asked, counted and not a finding;
- `driver-gap`, `oracle-gap`: one side cannot be asked the case although its API has
  room: the tool is missing a pairing, a finding against the tool;
- `unreachable-input`: neither side can be asked the case (no key of these words, for
  one): nothing to compare, counted and not a finding.

With `--lenient`, both refusing is parity, whatever the class or the text.

A divergence that `known_divergences.json` claims becomes `known` and carries the id of its
entry. An entry is `accepted` (a decision or a scope the owner closed) or `open` (an issue
waits for a decision); the summary counts both apart. The run ends with 1 when a case ends
on any verdict other than `parity`, `known`, `unreachable-input` and `out-of-domain`, so a
new divergence is never quiet; with `--fail-on-open`, an entry still open fails the run too.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import hmac
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import doors

ROOT = Path(__file__).resolve().parents[2]
# where the tools of the tree build (`tools/regen.py`, `tools/obligations.py`): `build/cargo-target`
# of the tree, or what `CARGO_TARGET_DIR` names; never the shared target directory of a host
DRIVER = Path(os.getenv("CARGO_TARGET_DIR") or ROOT / "build" / "cargo-target") / "debug" / "specte-fuzz-driver"
LEDGER = Path(__file__).with_name("known_divergences.json")

TEST_WORDS = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
FINGERPRINT = "73c5da0a"
NETWORKS = ["main", "test", "regtest", "signet"]
COIN = {"main": "0", "test": "1", "regtest": "1", "signet": "1"}

# The extended keys of the test mnemonic, by the coin of the network (0: main, 1: the
# rest), in their canonical and their SLIP-132 forms: inputs of the descriptor cases only.
KEYS = {
    ("0", "84h/0h/0h"): ("xpub6CatWdiZiodmUeTDp8LT5or8nmbKNcuyvz7WyksVFkKB4RHwCD3XyuvPEbvqAQY3rAPshWcMLoP2fMFMKHPJ4ZeZXYVUhLv1VMrjPC7PW6V",
                         "zpub6rFR7y4Q2AijBEqTUquhVz398htDFrtymD9xYYfG1m4wAcvPhXNfE3EfH1r1ADqtfSdVCToUG868RvUUkgDKf31mGDtKsAYz2oz2AGutZYs"),
    ("0", "49h/0h/0h"): ("xpub6C6nQwHaWbSrzs5tZ1q7m5R9cPK9eYpNMFesiXsYrgc1P8bvLLAet9JfHjYXKjToD8cBRswJXXbbFpXgwsswVPAZzKMa1jUp2kVkGVUaJa7",
                         "ypub6Ww3ibxVfGzLrAH1PNcjyAWenMTbbAosGNB6VvmSEgytSER9azLDWCxoJwW7Ke7icmizBMXrzBx9979FfaHxHcrArf3zbeJJJUZPf663zsP"),
    ("0", "48h/0h/0h/2h"): ("xpub6DkFAXWQ2dHxq2vatrt9qyA3bXYU4ToWQwCHbf5XB2mSTexcHZCeKS1VZYcPoBd5X8yVcbXFHJR9R8UCVpt82VX1VhR28mCyxUFL4r6KFrf",
                            "Zpub74Jru6aftwwHxCUCWEvP6DgrfFsdA4U6ZRtQ5i8qJpMcC39yZGv3egBhQfV3MS9pZtH5z8iV5qWkJsK6ESs6mSzt4qvGhzJxPeeVS2e1zUG"),
    ("0", "86h/0h/0h"): ("xpub6BgBgsespWvERF3LHQu6CnqdvfEvtMcQjYrcRzx53QJjSxarj2afYWcLteoGVky7D3UKDP9QyrLprQ3VCECoY49yfdDEHGCtMMj92pReUsQ",
                         "xpub6BgBgsespWvERF3LHQu6CnqdvfEvtMcQjYrcRzx53QJjSxarj2afYWcLteoGVky7D3UKDP9QyrLprQ3VCECoY49yfdDEHGCtMMj92pReUsQ"),
    ("0", "0"): ("xpub68jrRzQfUmwSaf5Y37Yd5uwfnMRxiR14M3HBonDr91GB7GKEh7R9Mvu2UeCtbASfXZ9FdNo9FwFx6a37HNXUDiXVQFXuadXmevRBa3y7rL8",
                 "xpub68jrRzQfUmwSaf5Y37Yd5uwfnMRxiR14M3HBonDr91GB7GKEh7R9Mvu2UeCtbASfXZ9FdNo9FwFx6a37HNXUDiXVQFXuadXmevRBa3y7rL8"),
    ("1", "84h/1h/0h"): ("xpub6Bm9M1SxZdzL3TxdNV8897FgtTLBgehR1wVNnMyJ5VLRK5n3tFqXxrCVnVQj4zooN4eFSkf6Sma84reWc5ZCXMxPbLXQs3BcaBdTd4YQa3B",
                         "vpub5Y6cjg78GGuNLsaPhmYsiw4gYX3HoQiRBiSwDaBXKUafCt9bNwWQiitDk5VZ5BVxYnQdwoTyXSs2JHRPAgjAvtbBrf8ZhDYe2jWAqvZVnsc"),
    ("1", "49h/1h/0h"): ("xpub6CkG15Jdw866GKs84e7ysjxAhBQUJBdLZTVbQERCjwh2z6wZSSdjfmaXaMvf6Vm5sbWemK43d7HJMicz41G3vEHA9Sa5N2J9j9vgwyiHdMj",
                         "upub5EFU65HtV5TeiSHmZZm7FUffBGy8UKeqp7vw43jYbvZPpoVsgU93oac7Wk3u6moKegAEWtGNF8DehrnHtv21XXEMYRUocHqguyjknFHYfgY"),
    ("1", "48h/1h/0h/2h"): ("xpub6EuX7TBEwhFgifQY24vFeMRqeWHGyGCupztDxk7G2ECAqGQ22Fik8E811p8GrM2LfajQzLidXy4qECxhdcxChkjiKhnq2fiVMVjdfSoZQwg",
                            "Vpub5n95dMZrDHj6SeBgJ1oz4Fae2N2eJNuWK3VTKDb2dzGpMFLUHLmtyDfen7AaQxwQ5mZnMyXdVrkEaoMLVTH8FmVBRVWPGFYWhmtDUGehGmq"),
    ("1", "86h/1h/0h"): ("xpub6DJJUToomnxLc192dPF1RhY1YYYrc5BhnvoQmnM5CZH4ygBqaYWaMrNMLThrkYwsRGsjn3x5Aj9Yt8vrkDyUCwuBpjdscoqAqsPq2kz4rf8",
                         "xpub6DJJUToomnxLc192dPF1RhY1YYYrc5BhnvoQmnM5CZH4ygBqaYWaMrNMLThrkYwsRGsjn3x5Aj9Yt8vrkDyUCwuBpjdscoqAqsPq2kz4rf8"),
    ("1", "0"): ("tpubD97UxEEMC3ttrTGPVJXiHqH37UXchoW7tfsVALGzUv24rYywmLGEWNZrigHg7fPuKTgAExK1o35znkXigENi79ynTrHDGAC1Et1bL71jboa",
                 "tpubD97UxEEMC3ttrTGPVJXiHqH37UXchoW7tfsVALGzUv24rYywmLGEWNZrigHg7fPuKTgAExK1o35znkXigENi79ynTrHDGAC1Et1bL71jboa"),
}

NUMBERS = [
    "0", "1", "2", "84", "49", "48", "86", "100", "2147483647", "2147483648", "4294967295",
    "4294967296", "4294967300", "18446744073709551616", "-1", "-2147483648", "+1", "007",
    "0x10", "0X10", "0b11", "0o17", "1_0", "_1", "1_", "1__0", "1.0", "1e3", "h", "0x", "\uff11",
    "", " 1", "1 ", "1\x0b", "\x0b1", "1\x0c", "\u0661", "0xg", "\u200b1",
]
HARDENED = ["", "h", "H", "'"]
SPACES = [" ", "\t", "\n", "\r\n", " \t", "\x0b", "\x0c", "\xa0", "\u3000", "\x200b", "  "]


def hexes(rng: random.Random, count: int) -> str:
    return rng.randbytes(count).hex()


def pick(rng: random.Random, items, weights=None):
    return rng.choices(items, weights=weights, k=1)[0] if weights else rng.choice(items)


def path_of(rng: random.Random) -> str:
    """A derivation path: the forms a host sends, and the forms only a fuzzer sends."""
    roll = rng.random()
    if roll < 0.04:
        return pick(rng, ["", "/", "m", "M", "m/", "/0", "m//", "m//0", "m/0/", "m/0//", "m /0", " m/0",
                          "m/0 ", "m/0h/1'", "m/0h/1'/2H", "m/84h/1h/0h", "m/84h/1h/0h/", "m/48h/1h/0h/2h"])
    steps = []
    for _ in range(pick(rng, [1, 1, 2, 2, 3, 3, 4, 8])):
        steps.append(pick(rng, NUMBERS) + pick(rng, HARDENED))
    text = pick(rng, ["m", "m", "m", "M", ""]) + "/" + "/".join(steps)
    if rng.random() < 0.12:
        text += rng.choice(["/", "//", " ", "\t"])
    if rng.random() < 0.06:
        text = pick(rng, SPACES) + text
    if rng.random() < 0.06:
        text += pick(rng, SPACES)
    if rng.random() < 0.04:
        text = text.replace("/", pick(rng, SPACES) + "/" + pick(rng, SPACES), 1)
    return text


def network_of(rng: random.Random) -> str:
    return pick(rng, NETWORKS, [1, 1, 6, 1])


# The addresses of the device, as the networks write them: the prefix of Bech32, and the
# version byte of an address of P2PKH and of P2SH.
HRP = {"main": "bc", "test": "tb", "regtest": "bcrt", "signet": "tb"}
P2PKH_VERSION = {"main": 0x00, "test": 0x6F, "regtest": 0x6F, "signet": 0x6F}
P2SH_VERSION = {"main": 0x05, "test": 0xC4, "regtest": 0xC4, "signet": 0xC4}
XPUB_VERSION = bytes.fromhex("0488b21e")
TPUB_VERSION = bytes.fromhex("043587cf")
_CURVE_P = 2 ** 256 - 2 ** 32 - 977
_CURVE_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
_CURVE_G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
            0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)


def _point_add(one, other):
    """The sum of two points of secp256k1, `None` being the point at infinity."""
    if one is None:
        return other
    if other is None:
        return one
    if one[0] == other[0]:
        if (one[1] + other[1]) % _CURVE_P == 0:
            return None
        slope = 3 * one[0] * one[0] * pow(2 * one[1], -1, _CURVE_P) % _CURVE_P
    else:
        slope = (other[1] - one[1]) * pow(other[0] - one[0], -1, _CURVE_P) % _CURVE_P
    x = (slope * slope - one[0] - other[0]) % _CURVE_P
    return (x, (slope * (one[0] - x) - one[1]) % _CURVE_P)


def _point_mul_by_hand(number: int):
    """`number` times the generator, a bit at a time: what [`_point_mul`] is read against."""
    result, base = None, _CURVE_G
    while number:
        if number & 1:
            result = _point_add(result, base)
        base = _point_add(base, base)
        number >>= 1
    return result


_WINDOWS = None


def _windows():
    """What a multiplication reads: sixty-four windows, each the fifteen multiples
    `(16 ** window) * j` of the generator, `j` from 1 to 15. Built once."""
    global _WINDOWS
    if _WINDOWS is None:
        table, base = [], _CURVE_G
        for _ in range(64):
            multiples, point = [], None
            for _ in range(15):
                point = _point_add(point, base)
                multiples.append(point)
            table.append(multiples)
            for _ in range(4):
                base = _point_add(base, base)
        _WINDOWS = table
    return _WINDOWS


def _point_mul(number: int):
    """`number` times the generator: four bits at a time from the windows, and the sum kept
    in Jacobian coordinates, so that the inversion is made once at the end and not at each
    addition. An address of the test mnemonic is derived in 3.4 ms where the sum a bit at a
    time took 29 ms (2026-12-18), and the cases of the two commands that carry an address
    are the better part of what a run spends before it asks. `_point_mul_by_hand` is the
    measure of it."""
    number %= _CURVE_N
    p = _CURVE_P
    x = y = z = None
    for window, multiples in enumerate(_windows()):
        value = (number >> (4 * window)) & 15
        if not value:
            continue
        mx, my = multiples[value - 1]
        if z is None:
            x, y, z = mx, my, 1
            continue
        zz = z * z % p
        u = mx * zz % p
        s = my * z % p * zz % p
        h = (u - x) % p
        if not h:
            # the sum and the multiple are one point or two opposite ones
            inverse = pow(z, -1, p)
            inverse2 = inverse * inverse % p
            return _point_add((x * inverse2 % p, y * inverse2 % p * inverse % p), (mx, my))
        hh = h * h % p
        i = 4 * hh % p
        j = h * i % p
        r = 2 * (s - y) % p
        v = x * i % p
        added = (r * r - j - 2 * v) % p
        x, y, z = added, (r * (v - added) - 2 * y * j) % p, (z + h) * (z + h) % p
        z = (z - zz - hh) % p
    if z is None:
        return None
    inverse = pow(z, -1, p)
    inverse2 = inverse * inverse % p
    return (x * inverse2 % p, y * inverse2 % p * inverse % p)


def _hash160(data: bytes) -> bytes:
    return hashlib.new("ripemd160", hashlib.sha256(data).digest()).digest()


def _steps_of(path: str) -> list:
    """The steps of a path the tool writes itself (`m/84h/1h/0h/0/5`)."""
    steps = []
    for body in path.strip("/").split("/"):
        if not body or body == "m":
            continue
        hardened = body[-1] in "hH'"
        steps.append(int(body.rstrip("hH'") if hardened else body) + (0x80000000 if hardened else 0))
    return steps


def _public_key(words: str, passphrase: str, path: str, root: tuple = None) -> bytes:
    """The compressed public key at the path, from BIP-39 and BIP-32 as the device reads
    them: a third derivation, asked of neither side, for the requests that carry an
    address."""
    return _compressed(_derived(words, passphrase, path, root)[0])


def _compressed(key: int) -> bytes:
    x, y = _point_mul(key)
    return (b"\x02" if y % 2 == 0 else b"\x03") + x.to_bytes(32, "big")


def _root(words: str, passphrase: str) -> tuple[int, bytes]:
    """The key and the chain code of the master key of the mnemonic: BIP-39, then BIP-32."""
    seed = hashlib.pbkdf2_hmac("sha512", words.encode(), ("mnemonic" + passphrase).encode(), 2048)
    derived = hmac.new(b"Bitcoin seed", seed, hashlib.sha512).digest()
    return int.from_bytes(derived[:32], "big"), derived[32:]


def _derived(words: str, passphrase: str, path: str, root: tuple = None) -> tuple[int, bytes]:
    """The key and its chain code at the path, from the mnemonic or from its root already
    read: the mnemonic is read once where many keys of it are asked."""
    key, chain = _root(words, passphrase) if root is None else root
    for step in _steps_of(path):
        if step >= 0x80000000:
            data = b"\x00" + key.to_bytes(32, "big") + step.to_bytes(4, "big")
        else:
            data = _compressed(key) + step.to_bytes(4, "big")
        derived = hmac.new(chain, data, hashlib.sha512).digest()
        key = (int.from_bytes(derived[:32], "big") + key) % _CURVE_N
        chain = derived[32:]
    return key, chain


def xpub_of(words: str, passphrase: str, path: str, coin: str = "0", root: tuple = None) -> str:
    """The extended public key at the path, as a host writes it in a descriptor: the bytes
    of BIP-32 under the version of the coin (`xpub` for the coin 0, `tpub` for the rest:
    the wallets app refuses a key of another network, src/apps/wallets/manager.py:777),
    the fingerprint of the key before and the number of the last step."""
    key, chain = _derived(words, passphrase, path, root)
    steps = _steps_of(path)
    parent = (_hash160(_public_key(words, passphrase, path.rsplit("/", 1)[0], root))[:4]
              if steps and "/" in path else bytes(4))
    return _base58check((XPUB_VERSION if coin == "0" else TPUB_VERSION) + bytes([len(steps)]) + parent
                        + (steps[-1] if steps else 0).to_bytes(4, "big") + chain + _compressed(key))


def fingerprint_of(words: str, passphrase: str, root: tuple = None) -> str:
    """The fingerprint of the master key of a mnemonic (four bytes, eight characters), as the
    device answers `fingerprint`."""
    return _hash160(_public_key(words, passphrase, "m", root))[:4].hex()


def _bech32(prefix: str, program: bytes) -> str:
    charset = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"

    def polymod(values):
        generators = [0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3]
        check = 1
        for value in values:
            top = check >> 25
            check = (check & 0x1FFFFFF) << 5 ^ value
            for i in range(5):
                check ^= generators[i] if (top >> i) & 1 else 0
        return check

    grouped, acc, bits = [0], 0, 0
    for value in program:
        acc = (acc << 8) | value
        bits += 8
        while bits >= 5:
            bits -= 5
            grouped.append((acc >> bits) & 31)
    if bits:
        grouped.append((acc << (5 - bits)) & 31)
    expanded = [ord(char) >> 5 for char in prefix] + [0] + [ord(char) & 31 for char in prefix]
    check = polymod(expanded + grouped + [0] * 6) ^ 1
    return prefix + "1" + "".join(charset[value] for value in grouped + [(check >> 5 * (5 - i)) & 31 for i in range(6)])


def _base58check(payload: bytes) -> str:
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    payload += hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    number, text = int.from_bytes(payload, "big"), ""
    while number:
        number, rest = divmod(number, 58)
        text = alphabet[rest] + text
    return "1" * (len(payload) - len(payload.lstrip(b"\x00"))) + text


def address_of(words: str, passphrase: str, path: str, script_type: str, network: str) -> str:
    """The address of the key of the device at the path, as `showaddr` answers it."""
    digest = _hash160(_public_key(words, passphrase, path))
    if script_type == "wpkh":
        return _bech32(HRP[network], digest)
    if script_type == "sh-wpkh":
        return _base58check(bytes([P2SH_VERSION[network]]) + _hash160(b"\x00\x14" + digest))
    if script_type == "pkh":
        return _base58check(bytes([P2PKH_VERSION[network]]) + digest)
    raise ValueError("no address of this form: %r" % script_type)


def _mp_int(text: str):
    """`int()` of MicroPython, as the legacy reads the index of a request (`int(arg[6:])`,
    src/apps/wallets/manager.py:267): or `None` where it raises. As its simulator reads it
    (measured, 2026-12-18): the whitespace of ASCII is stepped over at the two ends only,
    and a no-break space is not one of it; underscores are skipped anywhere, and alone they
    are 0, where nothing at all raises; `0x`, `0X`, `0b`, `0B`, `0o` and `0O` at the start
    set the radix; only the digits and the letters of ASCII are read."""
    body = text.strip(" \t\n\r\x0b\x0c")
    sign = 1
    if body[:1] in ("+", "-"):
        sign, body = (-1 if body[0] == "-" else 1), body[1:]
    allowed, radix = "0123456789", 10
    for prefix, base in (("0x", 16), ("0X", 16), ("0b", 2), ("0B", 2), ("0o", 8), ("0O", 8)):
        if body.startswith(prefix):
            body, radix = body[2:], base
            allowed = "0123456789abcdefABCDEF"[:base]
            break
    digits = body.replace("_", "")
    if not digits:
        return 0 if body else None
    if not all(char in allowed for char in digits):
        return None
    return sign * int(digits, radix)


def mnemonic_of(rng: random.Random, whitespace: bool = True) -> tuple[str, str]:
    """A mnemonic with its passphrase: valid ones, and the ways a host can mistype one.
    With `whitespace`, the ways one is written with other blanks than one space: they are
    for the kinds of the mnemonic itself, as the two sides read them apart from everything
    else (`mnemonic_is_valid`)."""
    from mnemonic import Mnemonic

    valid = TEST_WORDS if rng.random() < 0.4 else Mnemonic("english").to_mnemonic(
        rng.randbytes(pick(rng, [16, 20, 24, 28, 32])))
    words = valid.split(" ")
    if not whitespace and rng.random() < 0.12:
        return " ".join(words[:-1] + [pick(rng, ["abandons", "zoo", ""])]), ""
    roll = rng.random() if whitespace else 0
    if roll < 0.45:
        return valid, pick(rng, ["", "", "", "TREZOR", "pass phrase", " leading", "trailing ", "\xe9t\xe9", "x" * 100])
    if roll < 0.55:
        return pick(rng, SPACES).join(words), ""
    if roll < 0.62:
        return pick(rng, SPACES) + valid + pick(rng, SPACES), ""
    if roll < 0.70:
        return " ".join(words[:-1] + [pick(rng, ["abandons", "zoo", "AbOut", "", "abou", "123"])]), ""
    if roll < 0.76:
        return " ".join(words + words[: pick(rng, [1, 3, 6])]), ""
    if roll < 0.82:
        return " ".join(words[:-1]), ""
    if roll < 0.88:
        return " ".join(word.upper() if rng.random() < 0.5 else word.capitalize() for word in words), ""
    if roll < 0.94:
        return " ".join(words[:-3]), ""
    return pick(rng, ["", " ", "not a mnemonic", "abandon", "abandon " * 11 + "abandon", ",".join(words)]), ""


def descriptor_of(rng: random.Random) -> str:
    """A wallet descriptor: the forms the wallet of the port reads, and the forms near them."""
    origin = FINGERPRINT
    (_, derivation), (plain, slip) = pick(rng, list(KEYS.items()))
    keys = []
    for _ in range(pick(rng, [1, 1, 1, 1, 2, 3, 4])):
        kind = rng.random()
        if kind < 0.7:
            key = pick(rng, [plain, slip, "xpub6CatWdiZiodmUeTDp8LT5or8nmbKNcuyvz7WyksVFkKB4RHwCD3XyuvPEbvqAQY3rAPshWcMLoP2fMFMKHPJ4ZeZXYVUhLv1VMrjPC7PW6V"])
            tail = pick(rng, ["/0/*", "/{0,1}/*", "/*", "", "/0/1", "/0/* ", "/*'", "/2147483648/*"])
            keys.append("[%s/%s]%s%s" % (origin, derivation, key, tail))
        elif kind < 0.8:
            keys.append(pick(rng, [plain, slip]) + pick(rng, ["/0/*", "/*", ""]))
        elif kind < 0.9:
            keys.append("[%s/%s]%s" % (origin, pick(rng, ["84h/0h/0h", "84h/1h/0h", "49h/0h/0h", "0"]), pick(rng, [plain, slip])))
        else:
            keys.append("02" + hexes(rng, 32))
    roll = rng.random()
    if roll < 0.3:
        text = "wpkh(%s)" % keys[0]
    elif roll < 0.45:
        text = "pkh(%s)" % keys[0]
    elif roll < 0.56:
        text = "sh(wpkh(%s))" % keys[0]
    elif roll < 0.72:
        count = max(2, len(keys))
        text = "wsh(multi(%d,%s))" % (pick(rng, [1, 2, count, count + 1]), ",".join(keys[:count]))
    elif roll < 0.82:
        count = max(2, len(keys))
        text = "sh(wsh(sortedmulti(%d,%s)))" % (min(2, count), ",".join(keys[:count]))
    elif roll < 0.9:
        other = keys[0] if len(keys) < 2 else keys[1]
        text = pick(rng, ["tr(%s/0/*)" % keys[0], "combo(%s)" % keys[0], "pk(%s)" % keys[0], "addr(bc1qqq)",
                          "raw(deadbeef)", "sh(wsh(multi(2,%s,%s)))" % (keys[0], other)])
    else:
        text = pick(rng, ["", " ", "wpkh(", "wpkh()", "multi(2,xpub)", "wpkh(xpub6CatWdiZiodmUeTDp8LT5or8nmbKNcuyvz7WyksVFkKB4RHwCD3XyuvPEbvqAQY3rAPshWcMLoP2fMFMKHPJ4ZeZXYVUhLv1VMrjPC7PW6V#abc)",
                          "wpkh([73c5da0a]xpub6CatWdiZiodmUeTDp8LT5or8nmbKNcuyvz7WyksVFkKB4RHwCD3XyuvPEbvqAQY3rAPshWcMLoP2fMFMKHPJ4ZeZXYVUhLv1VMrjPC7PW6V)"])
    if rng.random() < 0.08:
        text = " " + text + " "
    if rng.random() < 0.06:
        text += pick(rng, ["#abc", "#", "# " + hexes(rng, 8)])
    if rng.random() < 0.05:
        text = text.replace("/", "//", 1)
    return text


def message_of(rng: random.Random) -> str:
    roll = rng.random()
    if roll < 0.5:
        text = pick(rng, ["hello", "", " ", "a b c", "h\xe9llo", "\n", "\x00", "\x7f", "x" * 200, "unicode \U0001d54d", "0x10", "\x0b"])
        return "ascii:" + text
    raw = base64.b64encode(rng.randbytes(pick(rng, [0, 1, 5, 20, 40]))).decode()
    if rng.random() < 0.3:
        raw = pick(rng, [raw[:-1], raw + "=", raw + "==", raw + "!", raw + raw, raw[: len(raw) // 2] + pick(rng, ["\n", " ", "\t", "\r\n"]) + raw[len(raw) // 2:],
                         "===", "!!!!", "=", "AYQ==", "gYQ=", "8PY=", raw[:1] + "!!" + raw[2:]])
    return "base64:" + raw


def signmessage_of(rng: random.Random) -> str:
    roll = rng.random()
    if roll < 0.1:
        return pick(rng, ["", "m/0", "m/0 ", " m/0 ascii:hi", "m/0  ascii:hi", "73c5da0a ascii:hi", "73c5da/0 ascii:hi",
                          "abc/0 ascii:hi", "73c5da0b/0 ascii:hi", "73c5da0a/0 ascii:hi", "73c5da0a0/0 ascii:hi", "m/0 hex:68656c6c6f",
                          "m/0 ASCII:hello", "m/0 base64:", "m/0 ascii:"])
    return path_of(rng) + " " + message_of(rng)


SHOWADDR_SCRIPTS = ["wpkh", "wpkh", "wpkh", "wpkh", "sh-wpkh", "pkh", "wsh", "sh-wsh", "sh", "WPKH", "", "tr"]
ACCOUNTS = ["84h", "84h", "84h", "84h", "49h", "44h", "48h", "86h", "0"]


def showaddr_args_of(rng: random.Random, coin: str, fingerprint: str):
    """`<script type> <path>[,<path>...][ <redeem script>]`, as the legacy `showaddr` reads
    it (`WalletManager.process_host_command`, src/apps/wallets/manager.py:275-286), and
    whether a wallet of the device owns the address it names (the `Default` wallet:
    `wpkh`, `84h`, the coin of the network, the branches 0 and 1)."""
    script_type = pick(rng, SHOWADDR_SCRIPTS)
    if script_type in ("wsh", "sh-wsh", "sh"):
        return script_type + " " + pick(rng, ["m/0", "m", "", fingerprint]) + " " + pick(
            rng, [hexes(rng, 35), hexes(rng, 34), hexes(rng, 64), "", "zz", hexes(rng, 35)[:-1], "00"]), False
    if rng.random() < 0.5:
        # the path of a wallet of the device: `m` or the fingerprint of the key ahead of it
        ahead = pick(rng, ["m", "m", "m", fingerprint])
        path = ahead + "/84h/%sh/0h%s" % (coin, pick(rng, ["/0/0", "/0/1", "/1/0", "/0/5", "/1/1000", "/0/2147483647"]))
        owned = script_type == "wpkh"
    else:
        account = pick(rng, ACCOUNTS)
        ahead = pick(rng, ["m", fingerprint, "73c5da0b", "", "M", "m/"])
        rest = pick(rng, ["/0/0", "/0/", "/0", "/", "", "/0/2147483648", "/0/-1", "/0/0x10", "/0/0h", "/0/1_0", "//0", "/2/0", "/0/0'"])
        path = ahead + "/" + account + "/%sh/0h" % coin + rest if account != "0" else ahead + "/0" + rest
        owned = False
    if rng.random() < 0.1:
        # two paths: the legacy wants one
        path += pick(rng, [",m/0", "," + path, ",m/84h/%sh/0h/0/0" % coin])
        owned = False
    args = script_type + " " + path
    if rng.random() < 0.06:
        # a blank ahead, or a word the legacy reads as the type of the script: no wallet then
        args = pick(rng, [" ", "", "  wpkh m/84h/%sh/0h/0/0" % coin]) + args
        owned = False
    return args, owned


def _index_text(rng: random.Random, number: int) -> str:
    """The index of a request to verify an address, as a host writes it and as one writes
    it wrong: four times in five the number, then what MicroPython reads otherwise."""
    return pick(rng, ["%d" % number, "%d" % number, "%d" % number, "  %d " % number, "+%d" % number, "0%03d" % number,
                      "0x%x" % number, "1_0", "2147483647", "2147483648", "-1", "0x10", "1h", "", "1.0", "1\x0b", "\x0b1", "00x10"])


def verify_request_of(rng: random.Random, words: str, passphrase: str, network: str):
    """A request to verify an address, as a host sends it (`<address>?index=<n>`, under the
    scheme of Bitcoin or not; `VERIFY_ADDRESS`, src/apps/wallets/manager.py:260-273), and
    whether the address is the one of the `Default` wallet at the index the request names
    (its branch 0: the legacy asks the first wallet for the address at the index before any
    is compared, `find_wallet_from_address`)."""
    coin = COIN[network]
    number = pick(rng, [0, 1, 5, 1000])
    index = _index_text(rng, number)
    read = _mp_int(index)
    branch = pick(rng, ["0", "0", "0", "0", "1"])
    # the address of the request: the one of the device at the index (the wallet is `wpkh`),
    # or another one (another index, another form, the test mnemonic instead of the words)
    shape = rng.random()
    if shape < 0.12:
        path, said, form = "m/84h/%sh/0h/%s/%d" % (coin, branch, number + 1), words, "wpkh"
    elif shape < 0.16:
        path, said, form = "m/84h/%sh/0h/%s/%d" % (coin, branch, number), TEST_WORDS, "wpkh"
    elif shape < 0.2:
        path, said, form = "m/84h/%sh/0h/%s/%d" % (coin, branch, number), words, pick(rng, ["sh-wpkh", "pkh"])
    else:
        path, said, form = "m/84h/%sh/0h/%s/%d" % (coin, branch, number), words, "wpkh"
    address = address_of(said, passphrase if said is words else "", path, form, network)
    owned = shape >= 0.2 and branch == "0" and read == number
    # the wallets app knows a request without the scheme of Bitcoin by the index in its
    # first 40 bytes (`parse_stream`, manager.py:196-203), and an address fills them: a host
    # puts the scheme ahead
    roll = rng.random()
    request = ("BITCOIN:" if roll < 0.12 else "bitcoin:") + "%s?index=%s" % (address, index)
    if 0.12 <= roll < 0.22:
        request += pick(rng, ["&foo=bar", "&index=1", "&", "&index="])
    elif 0.22 <= roll < 0.26:
        # the index named another way, or not at all: a refusal on both sides
        ahead = "bitcoin:" + address
        request = pick(rng, [ahead + "?", ahead + "?foo=1", ahead + "?INDEX=1", ahead + "?index" + index,
                             ahead + "?index=1?index=2", ahead + "?index=5&bitcoin:x"])
        owned = False
    return request, owned


MULTI_WRAPPERS = ("wsh", "sh-wsh", "sh")


def _script_address(script: bytes, wrapper: str, network: str) -> str:
    """The address of a redeem script under the wrapper the request names, as `showaddr`
    computes it (manager.py:710-716): `wsh` is P2WSH, `sh-wsh` the P2SH of that script,
    `sh` the P2SH of the redeem script."""
    if wrapper == "wsh":
        return _bech32(HRP[network], hashlib.sha256(script).digest())
    inner = b"\x00\x20" + hashlib.sha256(script).digest() if wrapper == "sh-wsh" else script
    return _base58check(bytes([P2SH_VERSION[network]]) + _hash160(inner))


def multisig_of(rng: random.Random, words: str, passphrase: str, network: str, root: tuple = None) -> dict:
    """A wallet of the device with a policy of m-of-n, and what the host asks of it.

    The keys are the device's own, one account each (`48h/<coin>/<n>h`, the derivation of
    BIP-48, or the one of BIP-84), on one branch or on the two of the device. The script is
    the one of the wallet at an index of a branch, as `showaddr` reads a redeem script
    (`WalletManager.showaddr`, src/apps/wallets/manager.py:683-724).
    """
    coin = COIN[network]
    root = _root(words, passphrase) if root is None else root
    count = pick(rng, [2, 2, 2, 3])
    needed = 1 if count == 2 and rng.random() < 0.2 else (2 if count == 2 else pick(rng, [1, 2, 3]))
    purpose = pick(rng, ["48", "48", "84"])
    accounts = sorted(rng.sample(range(4), count))
    branches = pick(rng, [[0], [0], [0, 1]])
    multi = {
        "fingerprint": fingerprint_of(words, passphrase, root),
        "needed": needed,
        "count": count,
        "ordered": rng.random() < 0.5,
        "wrapper": pick(rng, MULTI_WRAPPERS),
        "branches": branches,
        "index": pick(rng, [0, 1, 2, 5]),
        "branch": pick(rng, branches),
        "derivations": ["%sh/%sh/%dh" % (purpose, coin, account) for account in accounts],
        "keys": [],
        "own": [],
    }
    for derivation in multi["derivations"]:
        xpub = xpub_of(words, passphrase, "m/" + derivation, coin, root)
        # the fingerprint of the key itself: what a short derivation path names
        multi["own"].append(_hash160(_public_key(words, passphrase, "m/" + derivation, root))[:4].hex())
        multi["keys"].append("[%s/%s]%s%s/*" % (multi["fingerprint"], derivation, xpub,
                                                "/{0,1}" if len(branches) == 2 else "/0"))
    return multi


def _descriptor_of(multi: dict, origin: str = None) -> str:
    """The descriptor of the wallet, its keys under the fingerprint of the mnemonic or
    under another one."""
    keys = [key if origin is None else key.replace("[%s/" % multi["fingerprint"], "[%s/" % origin, 1)
            for key in multi["keys"]]
    inner = "%s(%d,%s)" % ("sortedmulti" if multi["ordered"] else "multi", multi["needed"], ",".join(keys))
    return {"wsh": "wsh(%s)", "sh-wsh": "sh(wsh(%s))", "sh": "sh(%s)"}[multi["wrapper"]] % inner


def _multisig_script(multi: dict, words: str, passphrase: str, index=None, branch=None, swapped=False,
                     root: tuple = None) -> bytes:
    """The redeem script of the wallet at the index of the branch: `m`, the keys pushed one
    after the other, `n CHECKMULTISIG`; the keys in the order of their bytes where the
    wallet sorts them. Swapped, the first two change places: the script of no wallet that
    does not sort."""
    index = multi["index"] if index is None else index
    branch = multi["branch"] if branch is None else branch
    keys = [_public_key(words, passphrase, "m/%s/%d/%d" % (derivation, branch, index), root)
            for derivation in multi["derivations"]]
    if multi["ordered"]:
        keys.sort()
    if swapped:
        keys[0], keys[1] = keys[1], keys[0]
    return (bytes([0x50 + multi["needed"]]) + b"".join(b"\x21" + key for key in keys)
            + bytes([0x50 + multi["count"], 0xae]))


def _placing_path(rng: random.Random, multi: dict, index: int, branch: int) -> str:
    """A path a wallet is looked for with (`find_wallet_from_address`, manager.py:801-824):
    the whole derivation of one of its keys, behind `m` or behind the fingerprint of the
    mnemonic, or the short one behind the fingerprint of the key itself."""
    rest = "/%d/%d" % (branch, index)
    which = rng.randrange(len(multi["derivations"]))
    form = pick(rng, ["m", "m", "fp", "own"])
    ahead = {"m": "m", "fp": multi["fingerprint"]}.get(form)
    if ahead is None:
        return multi["own"][which] + rest
    return ahead + "/" + multi["derivations"][which] + rest


def addwallet_of(rng: random.Random) -> str:
    roll = rng.random()
    if roll < 0.08:
        return pick(rng, ["", "wpkh(", "&wpkh([73c5da0a/84h/1h/0h]vpub5Y6cjg78GGuNLsaPhmYsiw4gYX3HoQiRBiSwDaBXKUafCt9bNwWQiitDk5VZ5BVxYnQdwoTyXSs2JHRPAgjAvtbBrf8ZhDYe2jWAqvZVnsc/0/*)",
                          "&", "a&", "a&&b", "  &wpkh(x)"])
    name = pick(rng, ["", "Default", "mine", "a&b", "  spaced  ", "\xe9t\xe9", "x" * 100, "line\nname", "?", "0", "*"])
    return name + "&" + descriptor_of(rng)


def path_tags(text: str) -> set:
    """What is odd in the steps of a path: the features the ledger names its entries by."""
    tags = set()
    for token in re.split(r"[/ ]+", text):
        if "\x0b" in token:
            tags.add("path:vtab")
        token = token.strip("\t\r\n\x0b\x0c'\"")
        if token and token[-1] in "hH":
            token = token[:-1]
        body = token.strip("\x0b")
        if not body or body in ("m", "M"):
            continue
        if len(body) > 2 and body[:2].lower() in ("0x", "0b", "0o") and all(c in "0123456789abcdefABCDEF" for c in body[2:]):
            tags.add("path:radix")
            continue
        if "_" in body:
            tags.add("path:underscore")
        digits = body[1:] if body[:1] in "+-" else body
        if digits.isdigit():
            if body[:1] == "-":
                tags.add("path:negative")
            if int(digits) >= 2 ** 31:
                tags.add("path:range")
        elif not re.fullmatch(r"[+\-]?[0-9a-fA-F_]+", body):
            tags.add("path:garbage")
    return tags


def index_tags(request: str) -> set:
    """The features of the index a request to verify an address names (the first argument
    called `index`, as the two sides read it)."""
    digits = next((part[6:] for part in request.split("?")[-1].split("&") if part.startswith("index=")), None)
    if digits is None:
        return set()
    if re.fullmatch(r"\s*[-+]?[0-9]+\s*", digits):
        return set()
    return {"index:radix" if _mp_int(digits) is not None else "index:invalid"}


def tags(case: dict) -> set:
    """The features of a case the ledger can name (`when.tag`)."""
    kind = case["cmd"]
    found = set()
    if "path" in case or "derivation" in case:
        found |= path_tags(case.get("path", case.get("derivation", "")))
    if kind in ("host_xpub", "host_signmessage"):
        text = case.get("args", "")
        if kind == "host_signmessage":
            text = re.split(r" (?:ascii|base64|hex):", text, maxsplit=1)[0]
            if " base64:" in case.get("args", ""):
                found.add("msg:base64")
        found |= path_tags(text)
    if "descriptor" in case or kind == "host_addwallet":
        if "tr(" in case.get("descriptor", case.get("args", "")):
            found.add("desc:taproot")
    if kind == "host_addwallet":
        args = case.get("args", "")
        name = args.split("&", 1)[0]
        if "&" not in args:
            found.add("name:none")
        if args.startswith("&"):
            found.add("name:empty")
        if args.count("&") >= 2:
            found.add("name:ampersand")
        if name != name.strip(" \t\r\n\x0b\x0c"):
            found.add("name:blanks")
        if not args.isascii():
            found.add("name:non-ascii")
    if kind in ("host_showaddr", "host_showaddr_multi", "host_verify_address", "host_verify_address_multi"):
        found.add("addr:owned" if case.get("owned") else "addr:unowned")
        if "multi(" in case.get("add", ""):
            found.add("addr:multi")
        if kind in ("host_showaddr", "host_showaddr_multi"):
            parts = case.get("args", "").split(" ")
            found |= path_tags(parts[1] if len(parts) > 1 else "")
            if parts[0] in ("wsh", "sh-wsh", "sh"):
                found.add("addr:redeem")
        else:
            found |= index_tags(case.get("request", ""))
    if kind == "qr_bcur_parts" and case.get("data") == "":
        found.add("qr:empty")
    if kind in ("mnemonic_is_valid", "seed", "root_key"):
        words = case.get("words", "")
        if words != " ".join(words.split()):
            found.add("mnemonic:blanks")
    if kind in ("host_import_mnemonic", "host_backup"):
        found |= door_tags(case)
    return found


def g_path_parse(rng):
    return {"cmd": "path_parse", "path": path_of(rng)}


def g_slip132(rng):
    # the device asks one way only: `detect_version(derivation, default="xpub", network=net)`
    # (src/apps/xpubs/xpubs.py:285)
    return {"cmd": "slip132", "path": path_of(rng), "default": "xpub", "network": network_of(rng)}


def g_xpub_export(rng):
    words, passphrase = mnemonic_of(rng, whitespace=False)
    return {"cmd": "xpub_export", "words": words, "passphrase": passphrase, "derivation": path_of(rng), "network": network_of(rng)}


def g_host_xpub(rng):
    words, _ = mnemonic_of(rng, whitespace=False)
    return {"cmd": "host_xpub", "words": words, "network": network_of(rng), "args": path_of(rng)}


def g_host_fingerprint(rng):
    return {"cmd": "host_fingerprint", "words": mnemonic_of(rng, whitespace=False)[0], "network": network_of(rng)}


def g_host_signmessage(rng):
    words, passphrase = mnemonic_of(rng, whitespace=False)
    return {"cmd": "host_signmessage", "words": words, "passphrase": passphrase, "network": network_of(rng), "args": signmessage_of(rng)}


def g_host_addwallet(rng):
    words, _ = mnemonic_of(rng, whitespace=False)
    return {"cmd": "host_addwallet", "words": words, "network": network_of(rng), "args": addwallet_of(rng)}


# ---------------------------------------------------------------- the doors of a mnemonic
# the blanks the device strips with `str.strip()` (measured on its simulator: the six of
# ASCII), and the others, which it leaves where they stand
DEVICE_BLANKS = " \t\n\r\x0b\x0c"
OTHER_BLANKS = ["\xa0", "\u3000", "\x200b"]
# what the model reads in the first 40 bytes of a request whose first word is no command
# (`cmd_of`, rust/model/src/host.rs:64-78), as the wallets app reads it where the device
# sends one there (`doors.py`); and the first words of these cases, none a command
SHAPED_TAILS = [" index=0", " index=abc", " bitcoin:bc1qqq", " BITCOIN:BC1QQQ", " cHNidP8B", " &wpkh(x)",
                " tr(x)", " sh(wsh(", " wsh(multi(2,x,x))"]
SHAPED_HEADS = ["abandon", "zoo", "x", "My wallet", "abandonn", "123", "0x10"]
# words that are commands of the table of the model and the prefix of no app of the device
# (`cmd_of`, rust/model/src/host.rs:43-63): the model answers them, the device does not
WORDED_HEADS = ["import_mnemonic", "verify_address", "backup", "set_mnemonic"]


def _english():
    """The word list of BIP-39, read once."""
    global _WORDLIST
    try:
        return _WORDLIST
    except NameError:
        from mnemonic import Mnemonic
        _WORDLIST = Mnemonic("english")
        return _WORDLIST


def _is_mnemonic(text: str) -> bool:
    """Whether a phrase is a mnemonic as the device judges one (`bip39.mnemonic_is_valid`):
    words of its list between single blanks, and the checksum; the checksum is asked of the
    `mnemonic` package."""
    words = text.split(" ")
    if len(words) not in (12, 15, 18, 21, 24) or any(word not in _english().wordlist for word in words):
        return False
    return _english().check(text)


def valid_words_of(rng: random.Random):
    """A mnemonic the key of a device is made of: the test words, or one made of entropy
    of the seed."""
    if rng.random() < 0.4:
        return TEST_WORDS
    return _english().to_mnemonic(rng.randbytes(pick(rng, [16, 20, 24, 28, 32])))


def digital_of(rng: random.Random, valid: str) -> str:
    """The digital form of a device (src/specter.py:662-665): four digits a word, the index
    of the word in the list; sometimes a word outside the list, sometimes another
    checksum."""
    index_of = {word: i for i, word in enumerate(_english().wordlist)}
    digits = ["%04d" % index_of[word] for word in valid.split(" ")]
    roll = rng.random()
    if roll < 0.7:
        return "".join(digits)
    if roll < 0.85:
        digits[pick(rng, range(len(digits)))] = pick(rng, ["9999", "2048", "abcd", "-001"])
        return "".join(digits)
    digits[-1] = "%04d" % ((int(digits[-1]) + pick(rng, [1, 2, 3])) % 2048)
    return "".join(digits)


def raw_of(rng: random.Random) -> str:
    """The raw form of a device (src/specter.py:666-668): 16 to 32 bytes, in the characters
    a case can carry (a request is a text). The door makes a mnemonic of a multiple of 4
    bytes only (`mnemonic_from_bytes`, embit bip39.py:99-101): 18 and 30 make none."""
    return rng.randbytes(pick(rng, [8, 10, 12, 16, 9, 15])).hex()


def import_request_of(rng: random.Random) -> str:
    """A request a host sends where a mnemonic could be: a line of words, of which the door
    of the device reads the first line (src/specter.py:668-671); the other forms the device
    knows, digital and raw; a first word that is no command followed by what the model
    reads as a wallet to add or an address to verify; or a word that is a command of the
    model and the prefix of no app."""
    roll = rng.random()
    if roll < 0.62:
        text, _ = mnemonic_of(rng, whitespace=True)
        if rng.random() < 0.05:
            # past the 240 bytes the door reads (src/specter.py:654): what stands after them
            # is what the device prints of the request when it refuses it
            text += " " * pick(rng, [200, 250])
        # the USB host answers an empty request itself (src/hosts/usb.py:70-73)
        return text or " "
    if roll < 0.74:
        return digital_of(rng, valid_words_of(rng))
    if roll < 0.82:
        return raw_of(rng)
    if roll < 0.92:
        return pick(rng, SHAPED_HEADS) + pick(rng, SHAPED_TAILS)
    head = pick(rng, WORDED_HEADS)
    if rng.random() < 0.15:
        return head
    return head + " " + pick(rng, [valid_words_of(rng), mnemonic_of(rng, whitespace=False)[0], "not a mnemonic"])


def backup_request_of(rng: random.Random) -> str:
    """A request of the backup app: `bip39:` and a phrase, as a file of a backup names it
    and as it is mistyped. The app claims the request by its first word (`bip39:` alone)
    and strips the phrase with `str.strip()` of the device (src/apps/backup.py:20-23): the
    blanks of ASCII at its ends go, the others stay and make the phrase no mnemonic. With
    another blank than the space after the colon, no app claims the request: the door of
    the import reads it."""
    valid = valid_words_of(rng)
    words = valid.split(" ")
    roll = rng.random()
    if roll < 0.55:
        body = valid
    elif roll < 0.62:
        body = pick(rng, [" ", "  ", "\t", " \t"]).join(words)
    elif roll < 0.70:
        body = pick(rng, ["\n", "\r\n", " \n", "\n ", "\r", "\x0b", "\x0c"]).join(words)
    elif roll < 0.74:
        body = " ".join(words[:-1] + [pick(rng, ["abandons", "zoo", "AbOut", "", "abou", "123"])])
    elif roll < 0.80:
        body = " ".join(words + words[: pick(rng, [1, 3, 12])])
    elif roll < 0.86:
        body = " ".join(words[:-1])
    elif roll < 0.92:
        body = " ".join(word.upper() if rng.random() < 0.5 else word.capitalize() for word in words)
    else:
        body = pick(rng, ["", "not a mnemonic", "abandon", ",".join(words)])
    around = pick(rng, ["", "", "", " ", "  ", "\t", "\r\n", " \t", "\x0b", "\x0c",
                        "\xa0", "\u3000", "\x200b", " \xa0", "\xa0 "])
    request = "bip39:" + pick(rng, [" ", " ", " ", "  ", "", "\t"]) + body + around
    if rng.random() < 0.05:
        request += pick(rng, ["\n", "\r\n"]) + pick(rng, ["", "x"])
    return request


def key_before(rng: random.Random) -> dict:
    """The key the device holds before the request, or none: a device waits for a mnemonic
    as often as it holds one."""
    if rng.random() < 0.5:
        return {}
    # a key that is one: words that make no key would ask nothing of either side
    _, passphrase = mnemonic_of(rng, whitespace=False)
    return {"words": valid_words_of(rng), "passphrase": passphrase}


def g_host_import_mnemonic(rng):
    request = import_request_of(rng)
    while doors.claimed_elsewhere(request.encode()):
        request = import_request_of(rng)
    return {"cmd": "host_import_mnemonic", "request": request, "network": network_of(rng), **key_before(rng)}


def g_host_backup(rng):
    return {"cmd": "host_backup", "request": backup_request_of(rng), "network": network_of(rng), **key_before(rng)}


def door_tags(case: dict) -> set:
    """What a request of a door of a mnemonic is, as the two sides read it apart from the
    doors themselves: the form the door of the device takes it in (`maybe_import_mnemonic`,
    src/specter.py:654-671: `text`, `digital`, `binary`); the app of the backup where its
    first word is `bip39:` (`app`); what the model reads by the shape of the request where
    the device reads none (`shaped`, the device needing no first word: `get_prefix`,
    src/app.py:36-46) or by a word that is a command of its table alone (`worded`); the
    blanks of ASCII it carries, and the others; and the key the device holds before."""
    request = case.get("request", "")
    raw = request.encode()[:240]
    found = {"key:none" if "words" not in case else "key:before"}
    stripped = raw.strip(DEVICE_BLANKS.encode())
    if 48 <= len(stripped) <= 96 and len(stripped) % 12 == 0 and b" " not in stripped:
        found |= {"door:digital", "door:other-form"}
    elif 16 <= len(raw) <= 32:
        found |= {"door:binary", "door:other-form"}
    else:
        found.add("door:text")
    if request.split(" ")[0] == "bip39:":
        found.add("door:app")
    head = raw[:40]
    marked = (head.startswith(b"cHNi") or head.startswith(b"UR:BYTES/")
              or ((b"&" in head or b"tr(" in head or b"wsh(" in head or b"sh(" in head) and b"?" not in head)
              or b"bitcoin:" in head or b"BITCOIN:" in head or b"index=" in head)
    if marked and (b" " in raw[:20] or len(raw) < 20) and doors.claimed_elsewhere(raw) is None:
        found.add("door:shaped")
    # `backup` and `set_mnemonic` are refused by the model as by the device; the two others
    # are answered by it
    if request.split(" ")[0] in ("import_mnemonic", "verify_address"):
        found.add("door:worded")
    if "door:text" in found and "door:app" not in found:
        line = raw.decode("utf-8", "replace").split("\r")[0].split("\n")[0]
        if _is_mnemonic(line):
            found.add("door:words-valid")
        else:
            found.add("door:words-invalid")
        if line.strip(DEVICE_BLANKS) != line or "  " in line or any(c in line for c in "\t\x0b\x0c"):
            found.add("door:blank-ascii")
        if any(blank in line for blank in OTHER_BLANKS):
            found.add("door:blank-other")
    if "door:app" in found:
        phrase = request[len("bip39:"):]
        stripped = phrase.strip(DEVICE_BLANKS)
        found.add("door:words-valid" if _is_mnemonic(stripped) else "door:words-invalid")
        # `bip39: ` and the words is the form of a backup: more blanks at the ends is a case
        # of blanks, and a blank inside the phrase stays there
        if phrase not in (stripped, " " + stripped) or "  " in stripped or any(c in stripped for c in "\t\n\r\x0b\x0c"):
            found.add("door:blank-ascii")
        if any(blank in phrase for blank in OTHER_BLANKS):
            found.add("door:blank-other")
    return found


def g_host_showaddr(rng):
    """`showaddr`, with a wallet the host added before it three times in ten or without
    one: the `Default` wallet of the device is there in both."""
    words, passphrase = mnemonic_of(rng, whitespace=False)
    network = network_of(rng)
    args, owned = showaddr_args_of(rng, COIN[network], fingerprint_of(words, passphrase))
    case = {"cmd": "host_showaddr", "words": words, "network": network, "args": args, "owned": owned}
    if passphrase:
        case["passphrase"] = passphrase
    if rng.random() < 0.3:
        # the name has no `&`: the two sides read one name alike
        case["add"] = "mine&" + descriptor_of(rng)
    return case


def g_host_verify_address(rng):
    """A request to verify an address: no command word, the wallets app knows it by its
    shape (the first 40 bytes name an index, or the scheme of Bitcoin comes first)."""
    words, passphrase = mnemonic_of(rng, whitespace=False)
    network = network_of(rng)
    request, owned = verify_request_of(rng, words, passphrase, network)
    case = {"cmd": "host_verify_address", "words": words, "network": network, "request": request, "owned": owned}
    if passphrase:
        case["passphrase"] = passphrase
    if rng.random() < 0.3:
        case["add"] = "mine&" + descriptor_of(rng)
    return case


def g_host_showaddr_multi(rng):
    """`showaddr` with the redeem script of a wallet of the device with a policy of m-of-n,
    which the host added before the request (`add`): three cases in four are answered the
    address of the wallet at the index the path places; near them a request that names no
    address of the wallet (another index, the keys in another order, another wrapper), and
    one whose wallet has the fingerprint of another key in the origin of its keys."""
    words, passphrase = mnemonic_of(rng, whitespace=False)
    network = network_of(rng)
    root = _root(words, passphrase)
    multi = multisig_of(rng, words, passphrase, network, root)
    index, placed, wrapper, origin, swapped = multi["index"], multi["index"], multi["wrapper"], None, False
    owned = True
    roll = rng.random()
    if roll < 0.12:
        # the path places another index than the one of the script
        placed, owned = placed + 1, False
    elif roll < 0.2 and not multi["ordered"] and multi["count"] > 1:
        swapped, owned = True, False
    elif roll < 0.27:
        # the address is computed under another wrapper than the one of the wallet
        wrapper, owned = pick(rng, [form for form in MULTI_WRAPPERS if form != wrapper]), False
    elif roll < 0.34:
        origin = "73c5da0b" if multi["fingerprint"] != "73c5da0b" else "73c5da0a"
    path = _placing_path(rng, multi, placed, multi["branch"])
    script = _multisig_script(multi, words, passphrase, index, multi["branch"], swapped, root)
    if origin is not None:
        # behind `m` or the fingerprint of the mnemonic no key of the wallet is placed;
        # behind the fingerprint of a key one still is
        owned = path[:8] in multi["own"]
    case = {"cmd": "host_showaddr_multi", "words": words, "network": network,
            "args": "%s %s %s" % (wrapper, path, script.hex()),
            "add": "Multi&" + _descriptor_of(multi, origin), "owned": owned}
    if owned:
        case["expected"] = _script_address(script, multi["wrapper"], network)
    if passphrase:
        case["passphrase"] = passphrase
    return case


def g_host_verify_address_multi(rng):
    """A request to verify an address of a wallet of the device with a policy of m-of-n,
    which the host added before the request (`add`): a case in three names plainly the index
    of the address of the wallet, on its first branch, and is verified; the others carry the
    index as a host writes it wrong, or the address of the second branch (the wallets app
    verifies the first only) or of another index."""
    words, passphrase = mnemonic_of(rng, whitespace=False)
    network = network_of(rng)
    root = _root(words, passphrase)
    multi = multisig_of(rng, words, passphrase, network, root)
    number = pick(rng, [0, 1, 5])
    index, branch = number, 0
    roll = rng.random()
    if roll < 0.12 and len(multi["branches"]) == 2:
        branch = 1
    elif roll < 0.2:
        index = number + 1
    text = _index_text(rng, number)
    address = _script_address(_multisig_script(multi, words, passphrase, index, branch, False, root),
                              multi["wrapper"], network)
    request = pick(rng, ["bitcoin:", "BITCOIN:"]) + "%s?index=%s" % (address, text)
    if rng.random() < 0.1:
        request += pick(rng, ["&foo=bar", "&index=1", "&", "&index="])
    # the wallets app verifies the address of the wallet at the index it reads, on the first
    # branch: the request is verified where that index is the one of its address
    case = {"cmd": "host_verify_address_multi", "words": words, "network": network, "request": request,
            "owned": branch == 0 and _mp_int(text) == index, "add": "Multi&" + _descriptor_of(multi)}
    if passphrase:
        case["passphrase"] = passphrase
    return case


def g_mnemonic_is_valid(rng):
    return {"cmd": "mnemonic_is_valid", "words": mnemonic_of(rng)[0]}


def g_seed(rng):
    words, passphrase = mnemonic_of(rng)
    return {"cmd": "seed", "words": words, "passphrase": passphrase}


def g_root_key(rng):
    words, passphrase = mnemonic_of(rng)
    return {"cmd": "root_key", "words": words, "passphrase": passphrase}


def _index(rng):
    return pick(rng, [0, 1, 2, 1000, 2**31 - 1, 2**31, 2**32 - 1, rng.randrange(2**32)])


def g_bip85_mnemonic(rng):
    return {"cmd": "bip85_mnemonic", "words": mnemonic_of(rng, whitespace=False)[0], "num_words": pick(rng, [12, 18, 24, 12, 15, 20, 0, 24]),
            "index": _index(rng)}


def g_bip85_wif(rng):
    return {"cmd": "bip85_wif", "words": mnemonic_of(rng, whitespace=False)[0], "index": _index(rng)}


def g_bip85_xprv(rng):
    return {"cmd": "bip85_xprv", "words": mnemonic_of(rng, whitespace=False)[0], "index": _index(rng)}


def g_bip85_hex(rng):
    return {"cmd": "bip85_hex", "words": mnemonic_of(rng, whitespace=False)[0], "num_bytes": pick(rng, [16, 17, 20, 32, 33, 63, 64, 0, 8, 15, 65, 100]),
            "index": _index(rng)}


def g_descriptor_parse(rng):
    return {"cmd": "descriptor_parse", "descriptor": descriptor_of(rng)}


def g_descriptor_wallet(rng):
    return {"cmd": "descriptor_wallet", "descriptor": descriptor_of(rng)}


def g_descriptor_address(rng):
    return {"cmd": "descriptor_address", "descriptor": descriptor_of(rng), "index": _index(rng),
            "branch": pick(rng, [0, 0, 1, 1, 2, 3]), "network": network_of(rng)}


def g_aead_encrypt(rng):
    return {"cmd": "aead_encrypt", "key": hexes(rng, 32), "adata": hexes(rng, pick(rng, [0, 1, 16, 40])),
            "plaintext": hexes(rng, pick(rng, [0, 1, 15, 16, 17, 32, 80])), "iv": hexes(rng, 16)}


def g_aead_decrypt(rng):
    case = {"cmd": "aead_decrypt", "key": hexes(rng, 32), "data": hexes(rng, pick(rng, [0, 16, 32, 48, 64, 80]))}
    if rng.random() < 0.5 and BLOBS:
        blob = bytearray(pick(rng, BLOBS))
        key = BLOB_KEYS[BLOBS.index(bytes(blob))] if bytes(blob) in BLOBS else None
        for _ in range(pick(rng, [0, 1, 1, 2, 5])):
            what = rng.random()
            if what < 0.3 and blob:
                blob[rng.randrange(len(blob))] ^= 1 << rng.randrange(8)
            elif what < 0.5 and blob:
                del blob[rng.randrange(len(blob))]
            elif what < 0.7:
                blob.append(rng.randrange(256))
            else:
                blob[16 + rng.randrange(16) if len(blob) > 32 else rng.randrange(len(blob))] = pick(rng, [0x80, 0, 0x7f])
        if key and rng.random() < 0.8:
            case["key"] = key
        case["data"] = bytes(blob).hex()
    return case


def g_qr_text_parts(rng):
    return {"cmd": "qr_text_parts", "data": hexes(rng, pick(rng, [0, 1, 2, 3, 10, 50, 100, 150, 300, 301, 1000])),
            "max_part_len": pick(rng, [1, 2, 3, 5, 10, 50, 100, 150, 200, 300, 301, 500, 1000])}


def g_qr_bcur_parts(rng):
    # a part of one to four characters makes hundreds of parts of a large payload: beyond
    # the heap of the oracle, not of the encoder
    case = g_qr_text_parts(rng)
    case["cmd"] = "qr_bcur_parts"
    case["max_part_len"] = max(case["max_part_len"], 5)
    return case


BLOBS: list[bytes] = []
BLOB_KEYS: list[str] = []


class Kind:
    def __init__(self, name, generate, pairs, legacy_class=True):
        self.name = name
        self.generate = generate
        self.pairs = pairs
        # whether a refusal of the port claims the class the legacy raises
        self.legacy_class = legacy_class


KINDS = {
    kind.name: kind
    for kind in [
        Kind("path_parse", g_path_parse, "`path::parse` and `bip32.parse_path` (embit bip32.py:292-299)"),
        Kind("slip132", g_slip132, "`slip132::detect_version` and `bip32.detect_version` (bip32.py:257-283)"),
        Kind("mnemonic_is_valid", g_mnemonic_is_valid, "`mnemonic::is_valid` and `bip39.mnemonic_is_valid`"),
        Kind("seed", g_seed, "`mnemonic::to_seed` and `RAMKeyStore.set_mnemonic` (src/keystore/ram.py:54-62)"),
        Kind("root_key", g_root_key, "`mnemonic::root_key` and the `root` of `RAMKeyStore.set_mnemonic`"),
        Kind("bip85_mnemonic", g_bip85_mnemonic, "`bip85::derive_mnemonic` and `bip85.derive_mnemonic`"),
        Kind("bip85_wif", g_bip85_wif, "`bip85::derive_wif` and `bip85.derive_wif`"),
        Kind("bip85_xprv", g_bip85_xprv, "`bip85::derive_xprv` and `bip85.derive_xprv`"),
        Kind("bip85_hex", g_bip85_hex, "`bip85::derive_hex` and `bip85.derive_hex`"),
        Kind("xpub_export", g_xpub_export, "`xpub::export` and `XpubApp.show_xpub` (src/apps/xpubs/xpubs.py:280-296)"),
        Kind("descriptor_parse", g_descriptor_parse, "`Descriptor::parse` and `Descriptor.from_string`"),
        Kind("descriptor_wallet", g_descriptor_wallet, "`Descriptor::parse_named` and `Wallet.parse` (src/apps/wallets/wallet.py:297-336)"),
        Kind("descriptor_address", g_descriptor_address, "`Descriptor::address` and `Wallet.get_address` (wallet.py:147-160)"),
        Kind("aead_encrypt", g_aead_encrypt, "`seal::aead_encrypt` and `helpers.aead_encrypt` (src/helpers.py:70-82)"),
        Kind("aead_decrypt", g_aead_decrypt, "`seal::aead_decrypt` and `helpers.aead_decrypt` (helpers.py:85-106)"),
        Kind("qr_text_parts", g_qr_text_parts, "`PsbtQr` (text) and `Base64QREncoder` (src/qrencoder.py:73-82)", legacy_class=False),
        Kind("qr_bcur_parts", g_qr_bcur_parts, "`PsbtQr` (legacy BC-UR) and `LegacyBCUREncoder` (qrencoder.py:84-104)", legacy_class=False),
        Kind("host_showaddr_multi", g_host_showaddr_multi,
                     "`RealCrypto::show_address(\"showaddr\")` on a wallet with a policy, added by `ADD_WALLET`, and `DERIVE_ADDRESS` on it (manager.py:275-286, `showaddr` :683-724)"),
        Kind("host_verify_address_multi", g_host_verify_address_multi,
                     "`RealCrypto::show_address(\"verify_address\")` on a wallet with a policy, added by `ADD_WALLET`, and `VERIFY_ADDRESS` on it (manager.py:260-273)"),
        Kind("host_fingerprint", g_host_fingerprint, "`RealCrypto::answer(\"fingerprint\")` and `XpubApp.process_host_command` (xpubs.py:257-266)"),
        Kind("host_xpub", g_host_xpub, "`RealCrypto::answer(\"xpub\")` and the `xpub` branch of `XpubApp.process_host_command` (xpubs.py:268-277)"),
        Kind("host_signmessage", g_host_signmessage, "`RealCrypto::sign_message` and `MessageApp.process_host_command` (src/apps/signmessage/signmessage.py:26-93)"),
        Kind("host_addwallet", g_host_addwallet, "`check_wallet` then `add_wallet` and `listwallets` of `RealCrypto`, and `ADD_WALLET` in `WalletManager.process_host_command` (src/apps/wallets/manager.py)"),
        Kind("host_showaddr", g_host_showaddr, "`RealCrypto::show_address(\"showaddr\")` and `DERIVE_ADDRESS` in `WalletManager.process_host_command` (src/apps/wallets/manager.py:275-286, `showaddr` :683-724)"),
        Kind("host_verify_address", g_host_verify_address, "`RealCrypto::show_address(\"verify_address\")` and `VERIFY_ADDRESS` in `WalletManager.process_host_command` (src/apps/wallets/manager.py:260-273)"),
        Kind("host_import_mnemonic", g_host_import_mnemonic,
             "`Model::host_begin` with the real wallet for a bare text of words, and `Specter.process_host_request` falling to `maybe_import_mnemonic` (src/specter.py:650-677, :679-729)"),
        Kind("host_backup", g_host_backup,
             "`Model::host_begin` with the real wallet for `bip39:` and a phrase, and `process_host_command` of the backup app (src/apps/backup.py:17-33)"),
    ]
}

HOST_FIELDS = {
    "host_addwallet": ["addwallet", "listwallets"],
    "host_showaddr": ["line"],
    "host_verify_address": ["line"],
    "host_showaddr_multi": ["line"],
    "host_verify_address_multi": ["line"],
    "host_import_mnemonic": ["screen", "words", "line", "after"],
    "host_backup": ["screen", "words", "line", "after"],
}

# the screen a door of the legacy opens, named by the state of the model that is its pair
SCREEN_OF = {"MnemonicPrompt": "mnemonic.imported", "Prompt": "prompt.backup"}


def wire(case: dict) -> str:
    """The line a case is written as: JSON with the characters as they are (UTF-8).

    The JSON of MicroPython reads an escaped pair of surrogates (`\\ud835\\udcd4`, what
    `json.dumps` writes for a character beyond the BMP) as two lone surrogates, and a host
    sends the bytes of UTF-8, which the legacy decodes as one character. A case written in
    the escaped form reached the legacy as another request than the one sent (2026-12-18:
    a signature of a message holding U+1D54D).
    """
    return json.dumps(case, ensure_ascii=False)


class Side:
    """One process answering cases: a JSON line in, a JSON line out."""

    def __init__(self, name, command, env=None, cwd=None):
        self.name = name
        self.command = command
        self.env = env
        self.cwd = cwd
        self.process = None
        self.deaths = 0

    def start(self):
        self.process = subprocess.Popen(
            self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env={**os.environ, **(self.env or {})}, cwd=self.cwd, text=True, encoding="utf-8")

    def stop(self):
        """Ends the process, and closes what joined it to the run."""
        if self.process is None:
            return
        for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
            with contextlib.suppress(OSError, ValueError, AttributeError):
                stream.close()
        self.process.kill()
        self.process.wait()
        self.process = None

    def restart(self):
        self.stop()
        self.start()

    def ask(self, case: dict):
        """The answer of one case, or a dict saying the process is gone."""
        if self.process is None:
            return {"unreachable": "%s is not running" % self.name}
        if self.process.poll() is not None:
            # it died between two cases
            return {"crashed": self.tail()}
        try:
            self.process.stdin.write(wire(case) + "\n")
            self.process.stdin.flush()
            line = self.process.stdout.readline()
        except (BrokenPipeError, OSError, ValueError) as error:
            return {"unreachable": "%s broke the pipe: %s" % (self.name, error)}
        if not line:
            self.deaths += 1
            why = self.tail()
            self.process.wait()
            self.process = None
            return {"crashed": why}
        try:
            return json.loads(line, strict=False).get("answer")
        except ValueError as error:
            return {"unreachable": "%s did not answer JSON: %s" % (self.name, error)}


    def tail(self):
        """The end of what the process wrote on its error output."""
        try:
            return (self.process.stderr.read() if self.process.stderr else "")[-2000:]
        except (OSError, ValueError):
            return ""


class Port(Side):
    def __init__(self, driver: Path):
        super().__init__("the port", [str(driver)])

    def start(self):
        super().start()
        # a driver built before a kind was added answers the kind as an unknown command: said
        # here, once, before a case is asked
        said = self.ask({"id": 0, "cmd": "hello"})
        commands = said.get("commands") if isinstance(said, dict) else None
        if not isinstance(commands, list):
            self.stop()
            raise SystemExit("the driver at %s does not answer `hello`: an old build? "
                             "cargo build -p specte-fuzz-driver" % self.command[0])
        missing = sorted(kind for kind in KINDS if kind not in commands)
        if missing:
            self.stop()
            raise SystemExit("the driver at %s was built before there were %s: "
                             "cargo build -p specte-fuzz-driver" % (self.command[0], ", ".join(missing)))

    def ask(self, case):
        answer = super().ask(case)
        return answer if isinstance(answer, dict) else {"unreachable": "the port answered %r" % (answer,)}


class Legacy(Side):
    def __init__(self, root: Path, scratch: Path):
        binary = root / "bin" / "micropython_unix"
        if not binary.is_file():
            raise SystemExit("no oracle binary at %s: build the legacy tree first (docs/development.md); "
                             "a case is never compared against an emulation" % binary)
        self.binary = binary
        super().__init__(
            "the legacy", [str(binary), str(ROOT / "tools" / "differential" / "mp_oracle.py")],
            env={"SPECTER_LEGACY_ROOT": str(root), "SPECTER_DIFF_SCRATCH": str(scratch)}, cwd=str(root))

    def ask(self, case, again=True):
        """The answer of the oracle. Its heap is small and fragments over thousands of
        cases (its collector does not compact): where it runs out of memory, or dies on
        it between two lines, the case is asked again of a fresh process; the limit of the
        build is reported where the fresh one fails as well."""
        answer = super().ask(case)
        if again and self.out_of_memory(answer):
            self.restart()
            return self.ask(case, again=False)
        if self.out_of_memory(answer):
            return {"unreachable": "the legacy ran out of memory: %s" % next(
                (str(answer[key]) for key in ("message", "unreachable", "crashed") if key in answer), "")}
        if isinstance(answer, dict):
            for key in [key for key in answer if key.startswith("exception") or key.startswith("list_exception")]:
                del answer[key]
            return answer
        return {"unreachable": "the legacy answered %r" % (answer,)}

    @staticmethod
    def out_of_memory(answer) -> bool:
        if not isinstance(answer, dict):
            return False
        if answer.get("error") == "MemoryError":
            return True
        return "MemoryError" in str(answer.get("crashed", "")) or "did not answer JSON" in str(answer.get("unreachable", ""))


def status(answer) -> str:
    if "crashed" in answer:
        return "crashed"
    if "panic" in answer:
        return "panic"
    if "unreachable" in answer:
        return "unreachable"
    if "error" in answer:
        return "refused"
    return "ok"


def refused_line(text) -> bool:
    return isinstance(text, str) and text.startswith("error:")


def verdict_of(kind: str, port: dict, legacy: dict, lenient: bool) -> str:
    kind_ = KINDS[kind]
    port_status, legacy_status = status(port), status(legacy)
    if port_status == "crashed" or legacy_status == "crashed":
        return "port-crashed" if port_status == "crashed" else "legacy-crashed"
    if port_status == "panic":
        return "port-panic"
    if "out_of_domain" in port:
        # an input the typed API of the port cannot take: nothing of the port is asked
        return "out-of-domain"
    if port_status == "unreachable" and legacy_status == "unreachable":
        return "unreachable-input"
    if port_status == "unreachable":
        return "driver-gap"
    if legacy_status == "unreachable":
        return "oracle-gap"
    if kind.startswith("host_"):
        fields = HOST_FIELDS.get(kind, ["line"])
        if "screen" in fields:
            # a door of a mnemonic: the legacy names the screen by its class
            legacy = dict(legacy, screen=SCREEN_OF.get(legacy.get("screen"), legacy.get("screen")))
        differing = [field for field in fields if port.get(field) != legacy.get(field)]
        if not differing:
            return "parity"
        if "screen" in differing or "words" in differing:
            return "screen-mismatch"
        if all(refused_line(port.get(field)) and refused_line(legacy.get(field)) for field in differing):
            return "parity" if lenient else "refusal-text"
        return "line-mismatch"
    if port_status == legacy_status == "ok":
        return "parity" if port == legacy else "value-mismatch"
    if port_status == legacy_status == "refused":
        if kind_.legacy_class and not lenient and port["error"] != legacy["error"]:
            return "class-mismatch"
        return "parity"
    if port_status == "refused":
        return "port-refuses"
    return "legacy-refuses"


def claimed(entry: dict, kind: str, case: dict, port: dict, legacy: dict, verdict: str) -> bool:
    """Whether an entry of the ledger is this divergence."""
    if kind not in entry["kinds"] and "*" not in entry["kinds"]:
        return False
    when = entry.get("when", {})
    if "verdict" in when and verdict not in when["verdict"]:
        return False
    if "tag" in when and when["tag"] not in tags(case):
        return False
    for side, answer in (("port", port), ("legacy", legacy)):
        if side + "_error" in when and answer.get("error") != when[side + "_error"]:
            return False
        if side + "_status" in when and status(answer) != when[side + "_status"]:
            return False
        for field in HOST_FIELDS.get(kind, ["line"]):
            prefix = when.get(side + "_" + field + "_prefix")
            if prefix is not None and not str(answer.get(field, "")).startswith(prefix):
                return False
    return True


def load_ledger(path: Path = LEDGER) -> list[dict]:
    return json.loads(path.read_text()) if path.is_file() else []


def compare(kind: str, case: dict, port: dict, legacy: dict, lenient: bool, ledger: list[dict]):
    """The verdict of a case, and the entry of the ledger that claims it (or `None`)."""
    verdict = verdict_of(kind, port, legacy, lenient)
    if verdict in ("parity", "unreachable-input"):
        return verdict, None
    for entry in ledger:
        if claimed(entry, kind, case, port, legacy, verdict):
            return verdict, entry
    return verdict, None


def generate(seed: str, per_kind: int, kinds: list[str]) -> list[dict]:
    cases = []
    identifier = 0
    for kind in kinds:
        rng = random.Random("%s:%s" % (seed, kind))
        seen = set()
        made = 0
        while made < per_kind:
            case = KINDS[kind].generate(rng)
            text = json.dumps(case, sort_keys=True)
            if text in seen:
                continue
            seen.add(text)
            identifier += 1
            made += 1
            cases.append({"id": identifier, **case})
    return cases


def seed_blobs(port: Side, rng: random.Random) -> None:
    """Valid seals for the decrypt cases, made by the port: inputs only, both sides read them."""
    global BLOBS, BLOB_KEYS
    BLOBS, BLOB_KEYS = [], []
    for _ in range(12):
        case = g_aead_encrypt(rng)
        answer = port.ask(case)
        if status(answer) == "ok":
            BLOBS.append(bytes.fromhex(answer["data"]))
            BLOB_KEYS.append(case["key"])


def adapt(case: dict) -> dict:
    """A case of the first run (another agent's `fuzz/orchestrator.py`) in the fields of this one."""
    renames = {"data_hex": "data", "key_hex": "key", "adata_hex": "adata", "plaintext_hex": "plaintext",
               "iv_hex": "iv", "ciphertext_hex": "data"}
    case = {renames.get(key, key): value for key, value in case.items()}
    if case.get("cmd") == "xpub_export":
        case.setdefault("derivation", case.pop("path"))
    if case.get("cmd") == "descriptor_policy":
        case["cmd"] = "descriptor_wallet"
    if case.get("cmd") == "signmessage":
        case["cmd"] = "host_signmessage"
        case["network"] = case.get("network", "regtest")
    return case


def run(cases: list[dict], port: Side, legacy: Side, lenient: bool, ledger: list[dict], out, summary_path, seed: str):
    rows = {"parity": 0}
    by_kind: dict[str, dict[str, int]] = {}
    known: dict[str, dict[str, int]] = {}
    started = time.time()
    unexplained = []
    for case in cases:
        kind = case["cmd"]
        if kind not in KINDS:
            raise SystemExit("unknown kind %r" % kind)
        port_answer = port.ask(case)
        legacy_answer = legacy.ask(case)
        verdict, entry = compare(kind, case, port_answer, legacy_answer, lenient, ledger)
        final = "parity" if verdict == "parity" else ("known" if entry else verdict)
        rows[final] = rows.get(final, 0) + 1
        by_kind.setdefault(kind, {})
        by_kind[kind][final] = by_kind[kind].get(final, 0) + 1
        if entry:
            hit = known.setdefault(entry["id"], {"state": entry.get("state", "open"), "cases": 0})
            hit["cases"] += 1
        elif final not in ("parity", "unreachable-input", "out-of-domain"):
            unexplained.append(case["id"])
        row = {"id": case["id"], "kind": kind, "case": {key: value for key, value in case.items() if key != "cmd"},
               "port": port_answer, "legacy": legacy_answer, "verdict": verdict}
        if entry:
            row["known"] = entry["id"]
        out.write(json.dumps(row) + "\n")
        if port.process is None:
            port.start()
        if legacy.process is None:
            legacy.start()
    out.flush()
    summary = {
        "seed": seed,
        "cases": len(cases),
        "mode": "lenient" if lenient else "strict",
        "seconds": round(time.time() - started, 1),
        "verdicts": rows,
        "by_kind": by_kind,
        "known": known,
        "unexplained": len(unexplained),
        "unexplained_ids": unexplained,
        "process_deaths": {"port": port.deaths, "legacy": legacy.deaths},
        "port_binary_sha256": hashlib.sha256(Path(port.command[0]).read_bytes()).hexdigest(),
        "legacy_binary_sha256": hashlib.sha256(legacy.binary.read_bytes()).hexdigest(),
    }
    if summary_path:
        Path(summary_path).write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    return summary


def print_summary(summary: dict) -> None:
    print("%d cases in %s s, %s mode" % (summary["cases"], summary["seconds"], summary["mode"]))
    width = max(len(kind) for kind in summary["by_kind"]) if summary["by_kind"] else 4
    print("%-*s  %s" % (width, "kind", "verdicts"))
    for kind in sorted(summary["by_kind"]):
        counts = summary["by_kind"][kind]
        print("%-*s  %s" % (width, kind, ", ".join("%s %d" % (name, counts[name]) for name in sorted(counts))))
    print("total: " + ", ".join("%s %d" % (name, summary["verdicts"][name]) for name in sorted(summary["verdicts"])))
    for identifier, hit in sorted(summary.get("known", {}).items()):
        print("known %-34s %-8s %d" % (identifier, hit["state"], hit["cases"]))
    if summary["unexplained"]:
        print("unexplained: %d (ids in the summary)" % summary["unexplained"])


def default_legacy_root() -> Path:
    if os.getenv("SPECTER_LEGACY_ROOT"):
        return Path(os.getenv("SPECTER_LEGACY_ROOT"))
    inventory = ROOT / "spec" / "legacy" / "inventory.json"
    if inventory.is_file():
        named = json.loads(inventory.read_text()).get("legacy_root")
        if named:
            return Path(named)
    raise SystemExit("no legacy tree: set SPECTER_LEGACY_ROOT")


def read_cases(paths: list[str]) -> list[dict]:
    cases = []
    for path in paths:
        for line in Path(path).read_text().splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if "kind" in row:
                # a row of a run of this tool: the case, with its kind and its number again
                cases.append({"id": row["id"], "cmd": row["kind"], **row["case"]})
            elif "case" in row:
                # a row of the first run (another agent's `fuzz/orchestrator.py`): its
                # mismatches only, in the fields of this one
                if row.get("verdict") != "match":
                    cases.append(adapt(row["case"]))
            elif "cmd" in row and "verdict" not in row:
                cases.append(adapt(row))
            # else the compact row of the first run, (cmd, id, verdict): nothing to replay
    return cases


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--driver", type=Path, default=DRIVER, help="the binary of the port (default: %s)" % DRIVER)
    parser.add_argument("--legacy-root", type=Path, default=None, help="the legacy tree (default: SPECTER_LEGACY_ROOT, or what spec/legacy/inventory.json names)")
    parser.add_argument("--lenient", action="store_true", help="both refusing is parity, whatever the class or the text")
    parser.add_argument("--fail-on-open", action="store_true", help="end with 1 when a case lands on an entry of the ledger still open")
    parser.add_argument("--out", type=Path, default=None, help="the rows, one JSON per line")
    parser.add_argument("--summary", type=Path, default=None, help="the summary, JSON")
    parser.add_argument("--seed", default="2026-12-17")
    parser.add_argument("--cases-per-kind", type=int, default=200)
    parser.add_argument("--kinds", default=None, help="a comma-separated list (default: every kind)")
    parser.add_argument("command", choices=["run", "replay", "replay-bundle"])
    parser.add_argument("paths", nargs="*", help="replay: files of cases, or of rows")
    args = parser.parse_args(argv)

    if not args.driver.is_file():
        raise SystemExit("no driver at %s: cargo build -p specte-fuzz-driver" % args.driver)
    kinds = args.kinds.split(",") if args.kinds else list(KINDS)
    for kind in kinds:
        if kind not in KINDS:
            raise SystemExit("unknown kind %r" % kind)
    if args.command == "run":
        cases = generate(args.seed, args.cases_per_kind, kinds)
    else:
        cases = read_cases(args.paths)
    if not cases:
        raise SystemExit("no case to run")

    root = args.legacy_root or default_legacy_root()
    # the files of the legacy oracle (its wallets, its QR codes) live as long as the run
    with tempfile.TemporaryDirectory(prefix="specte-diff-") as held:
        port, legacy = Port(args.driver), Legacy(root, Path(held))
        try:
            port.start()
            legacy.start()
            if "aead_decrypt" in {case["cmd"] for case in cases}:
                seed_blobs(port, random.Random("%s:blobs" % args.seed))
            with contextlib.ExitStack() as stack:
                out = args.out.open("w") if args.out else stack.enter_context(contextlib.nullcontext(sys.stdout))
                summary = run(cases, port, legacy, args.lenient, load_ledger(), out, args.summary, args.seed)
        finally:
            for side in (port, legacy):
                side.stop()
    if args.out:
        print_summary(summary)
    open_hit = any(hit["state"] != "accepted" for hit in summary["known"].values())
    return 1 if summary["unexplained"] or (args.fail_on_open and open_hit) else 0


if __name__ == "__main__":
    sys.exit(main())
