#!/usr/bin/env python3
"""Drive the wallet journeys on a device, and judge each of them from the host.

A journey is what a user does with the device, line by line over its console. A run goes
through the journeys of the brief, in its order: the PIN is set, the recovery phrase of the
public test vector is entered (`recover`), the master public key is shown on the panel and
read from its code (`export`), a wallet of the standard account is registered with Core and
with the device (`register`), the device is reset (`reset`), a key is made on the device (`generate`),
and another one after a reset (`again`). Among them and after them go the journeys that hold
the port to what was fixed (`export-more`, `derivation`, `passphrase`, `session`), and a
recovery with a phrase of 24 words (`words24`). A journey that fails goes on record and the
run goes on, so that one run says of each of them whether it holds. Nothing of a journey
takes the device's word for itself:

- the fingerprint and the master public key of the recovered key are derived here, from the
  words, with the arithmetic of BIP-39 and BIP-32 as this file writes it (the point
  arithmetic is the `cryptography` module's); the derivation is held against published
  vectors at every start;
- the code on the panel is read from a framebuffer dump with `zbarimg`, and has to be the
  key's master public key for its path, as derived here and as the device answers over the
  console;
- a wallet registered from the standard account's key has to give the first address derived
  here (Bech32 of BIP-173), and the device has to be asked before it takes the wallet;
- the signature is judged by a private node of Bitcoin Core, started for the run in a
  directory of its own and stopped after it: Core builds a transaction from the public key
  the device gave, and has to finalize what the device signed, take it to its mempool and
  mine it;
- the key made on the device is read from what the panel shows (a framebuffer dump, through
  `tesseract`), and the words have to derive to the key the device answers for and signs
  with, and to the code on its panel;
- a derivation typed on the keypad of "Enter custom derivation" has to give the key of that
  path, as derived here and as the console says it;
- the code of a master public key says what the legacy's says (#199): the origin before the
  key, in its SLIP-132 form where the path has one (`xpub_shown`), on every derivation;
- a phrase of 24 words, and a passphrase, are derived here with BIP-39's own salt;
- a tool never taps what is not on the screen: a click that names a button the screen does
  not show ends the journey, where the device would take it as another button.

Four journeys began as probes of defects. Each can be run alone after a recovered key
(`--probe session`, `--probe export-more`, `--probe derivation`, `--probe passphrase`), and so
can the export of the account's key, that judges the form of its code (`--probe export`); in a
run they are journeys like the others, and one that fails on a defect the port still has is
said as `KNOWN FAIL` with the checks that fail, and does not count against the exit code.

A thirteenth journey runs with `--card`, on the loopback alone: "what the card holds". A raw
FAT image is put in the slot of the device, one save of each kind is driven (the descriptor of
a wallet, one key, every key of an account in both formats, a mnemonic and a WIF of BIP-85, the
mnemonic in plaintext), and the image is read back here with the DOS tools of the host
(`sdcard.py`), never with the code of the port, and held against what the legacy writes
(`legacy_files.py`: the functions of the legacy under CPython). **On a board this journey
needs the backend of the card, the driver of the slot, which is not built**: a board reports
no card, and the journey is not run there.

A fourteenth runs where the card is in the slot (`--card`, or alone with `--probe sd-host`): the
card as a host (#136). A PSBT of Core is put on the image as wallet software leaves one, the
device starts over with it, and from its main menu `Open SD card file` opens the list of the
files of the card; a file is run as a request of the host through the review on the device, and
the answer is written next to the file it came from. What the device shows and writes is held to
the legacy on the same card, tap for tap: `SDHost` of the legacy runs under CPython with its
device stood in (`legacy_files.CardHost`), and its list, its names, its prompts and its bytes are
the expectations. The signature in the file is judged by Core, from the bytes the DOS tools read
from the image.

A fifteenth, where the card is in the slot (`--card`, or alone with `--probe power-cycle`): a power
cycle (#334). A key is recovered, a wallet registered, a name given; **the device is stopped
abruptly** (the process killed where it stands: neither its `quit` nor its `!reset`) and started
again on the same card image and the same flash. The panel asks for the PIN set before, once
(the loopback keeps its keystore at rest on an image of the flash, `--flash`, since #384); before
it every request of the host gets the refusal and nothing of the key; after it the words again
give the same key, and the transaction refused before is signed and mined by Core. What the
port keeps over the cycle (the PIN, the wallet, the name, a key to load) is asked, and nothing
of it is known. A mutant puts an empty card in the slot between the stop and the start.

A run writes what it saw to a directory: every line of the console, the pictures it took,
and one `journey.json` that says of each journey whether it passed, and what it measured.
The exit code is 0 when every journey passed (a journey that fails as known does not count).

    python3 rust/board/tools/journey.py --loopback --real --out /tmp/journey
    python3 rust/board/tools/journey.py --port 'rfc2217://host:port' --booted \\
        --image specte-board.bin --out evidence
    python3 rust/board/tools/journey.py --port 'rfc2217://host:port' --booted \\
        --image specte-board.bin --probe session --out evidence

`--loopback` is the device that is all console on the host, and `--real` gives it the real
wallet (`SPECTE_LOOPBACK` names a binary built beforehand: a release build is the one to
take). `--port` is the console of a board; `--booted` says its boot report is still to come
(the port was opened before the board was reset), and `--image` is the image the board is
expected to run, for `!identity` to be held against.

Needs Pillow for the pictures, `mnemonic` and `cryptography` for the derivation, `tesseract`
for the words, `zbarimg` for the codes, `bitcoind` and `bitcoin-cli` unless `--no-core` is
given, and pyserial for a board.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from console import ANSWER_OF, LoopbackPort, SerialPort, event_of, wait_for_boot  # noqa: E402
from fb import decode as decode_frame, framebuffer, to_image  # noqa: E402
from firmware import image_identity  # noqa: E402
import card_drives  # noqa: E402
import legacy_files  # noqa: E402
import sdcard  # noqa: E402

# The public test vector of BIP-84: the words, and what its account is on testnet, m/84h/1h/0h.
TEST_WORDS = " ".join(["abandon"] * 11 + ["about"])
TEST_FINGERPRINT = "73c5da0a"
TEST_XPUB = (
    "tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M"
)
PIN = "1234"
DONE = "\uf00c Done"
BACK = "\uf053 Back"
OK = "\uf00c"  # the key of a keypad that makes the entry the device's
LEFT = "\uf053"  # the key of a keypad that takes the last character of the entry
ACCOUNT = (84, 1, 0)  # m/84h/1h/0h
STANDARD = (44, 1, 0)  # m/44h/1h/0h: the legacy's standard account
TEST_ADDRESS = "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk"  # the first receiving address of the vector
TEST_XPUB_44 = "tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba"
# BIP-39's first vector again: the words above with the passphrase "TREZOR", and its seed.
VECTOR_PASSPHRASE = "TREZOR"
VECTOR_SEED = bytes.fromhex(
    "c55257c360c07c72029aebc1b53c05ed0362ada38ead3e3e9efa3708e534955"
    "31f09a6987599d18264c1e1c92f2cf141630c7a3c4ab7c81b2f001698e7463b04"
)
# A phrase of 24 words: the mnemonic of BIP-85's vector (32 bytes of zero entropy). What
# comes of it was taken with the reference implementation of BIP-39 (`mnemonic` 0.21) and
# `bip32` 5.0.0, and this file has to derive the same.
WORDS_24 = " ".join(["abandon"] * 23 + ["art"])
FINGERPRINT_24 = "5436d724"
XPUB_24 = "tpubDCWivZp6qaqCALCt8MyLqAb3awnWm4hfbBPjdZqirYFXYeZ5YsfbWVaPacULZTGtK1RPBSZ92UWNjnhL4fB9UVrF2FjgW8cgmBjxPBmB4iB"
PASSPHRASE = "correct horse battery staple"  # test material, not a secret
CUSTOM = (84, 1, 5, 7)  # typed on the keypad of "Enter custom derivation": a path no menu offers
BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
TPUB = 0x043587CF  # the version of a master public key on testnet
ORDER = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class JourneyError(Exception):
    """A journey could not be driven to its end."""


# The arithmetic of the keys, from the words to the master public key of the account.


def seed_of(words: str, passphrase: str = "") -> bytes:
    """The seed of BIP-39: 2048 rounds of PBKDF2-HMAC-SHA512 over the sentence."""
    sentence = unicodedata.normalize("NFKD", words).encode("utf-8")
    salt = ("mnemonic" + unicodedata.normalize("NFKD", passphrase)).encode("utf-8")
    return hashlib.pbkdf2_hmac("sha512", sentence, salt, 2048)


def compressed(key: int) -> bytes:
    """The public key of a private key, in its 33 bytes."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    public = ec.derive_private_key(key, ec.SECP256K1()).public_key()
    return public.public_bytes(Encoding.X962, PublicFormat.CompressedPoint)


def hash160(data: bytes) -> bytes:
    """RIPEMD-160 of SHA-256, as a Bitcoin address is made of."""
    ripemd = hashlib.new("ripemd160")
    ripemd.update(hashlib.sha256(data).digest())
    return ripemd.digest()


def child(key: int, chain: bytes, index: int) -> tuple[int, bytes]:
    """One step down of BIP-32 from a private key; hardened when the index has its top bit."""
    if index >= 0x80000000:
        data = b"\x00" + key.to_bytes(32, "big") + index.to_bytes(4, "big")
    else:
        data = compressed(key) + index.to_bytes(4, "big")
    digest = hmac.new(chain, data, "sha512").digest()
    return (int.from_bytes(digest[:32], "big") + key) % ORDER, digest[32:]


def base58(payload: bytes) -> str:
    """The payload with its checksum, in Base58: leading zero bytes are `1`s, as Bitcoin writes keys."""
    data = payload + hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    zeros = len(data) - len(data.lstrip(b"\0"))
    out = ""
    number = int.from_bytes(data, "big")
    while number:
        number, digit = divmod(number, 58)
        out = ALPHABET[digit] + out
    return "1" * zeros + out


def path_text(steps: tuple[int, ...]) -> str:
    """An account's derivation as the console writes it: every step hardened, as `account_of`
    takes them."""
    return "m/" + "/".join(f"{step & (1 << 31) - 1}h" for step in steps)


def xpub_of(text: str) -> tuple[bytes, int, bytes]:
    """The public key, the depth and the chain of a master public key, from its base58."""
    number = 0
    for char in text:
        number = number * 58 + ALPHABET.index(char)
    raw = number.to_bytes(82, "big")  # 78 bytes and the checksum
    if len(text) != 111 or raw[45] not in (2, 3):
        raise JourneyError("not a master public key: " + text[:20])
    return raw[45:78], raw[4], raw[13:45]


# The version bytes of the SLIP-132 forms of an account's master public key on testnet, as
# the legacy's embit picks them from the path (`bip32.detect_version`: `zpub` for 84, `ypub`
# for 49, `Zpub` and `Ypub` for 48 with 2 and with 1): `vpub`, `upub`, `Vpub` and `Upub`.
SLIP132_TESTNET = {84: 0x045F1CF6, 49: 0x044A5262, (48, 2): 0x02575483, (48, 1): 0x024289EF}


def slip132_version(path: tuple[int, ...]) -> int | None:
    """The version bytes of the SLIP-132 form of the key of a path on testnet, as the legacy
    picks them (`detect_version` in embit's `bip32.py`, from the first step of the path, and
    from the fourth for the two kinds of multisig); `None` where the path has none."""
    if path[0] in (84, 49):
        return SLIP132_TESTNET[path[0]]
    if path[0] == 48 and len(path) >= 4 and path[3] in (1, 2):
        return SLIP132_TESTNET[(48, path[3])]
    return None


def xpub_shown(fingerprint: str, xpub: str, path: tuple[int, ...]) -> str:
    """What the legacy shows on the screen of a master public key as the screen opens: the
    same text as its caption and as its code (`XPubScreen`, src/apps/xpubs/screens.py:19-24,
    with both switches on). The key is in its SLIP-132 form where the path has one, and the
    origin goes before it: `[fingerprint/path]`, every step hardened, as `show_xpub` writes it
    (src/apps/xpubs/xpubs.py:280-296)."""
    number = 0
    for char in xpub:
        number = number * 58 + ALPHABET.index(char)
    version = slip132_version(path)
    if version is None:
        key = xpub
    else:
        key = base58(version.to_bytes(4, "big") + number.to_bytes(82, "big")[4:78])
    return "[%s%s]%s" % (fingerprint, path_text(path)[1:], key)


PRIME = 2**256 - 2**32 - 977  # the field of secp256k1
CURVE_G = (
    0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
    0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8,
)


def point_add(p: tuple[int, int] | None, q: tuple[int, int] | None) -> tuple[int, int] | None:
    """Two points of secp256k1 added; `None` is the point at infinity."""
    if p is None:
        return q
    if q is None:
        return p
    if p[0] == q[0]:
        if (p[1] + q[1]) % PRIME == 0:
            return None
        slope = 3 * p[0] * p[0] * pow(2 * p[1], -1, PRIME) % PRIME
    else:
        slope = (q[1] - p[1]) * pow(q[0] - p[0], -1, PRIME) % PRIME
    x = (slope * slope - p[0] - q[0]) % PRIME
    return (x, (slope * (p[0] - x) - p[1]) % PRIME)


def point_mul(scalar: int, point: tuple[int, int]) -> tuple[int, int] | None:
    """A point of secp256k1 times a number, by doubling and adding."""
    result = None
    while scalar:
        if scalar & 1:
            result = point_add(result, point)
        point = point_add(point, point)
        scalar >>= 1
    return result


def public_child(key: bytes, chain: bytes, index: int) -> tuple[bytes, bytes]:
    """One step down of BIP-32 from a public key: the public key of the step `index` and its
    chain. Not hardened (a public key cannot derive that)."""
    if index >= 0x80000000:
        raise JourneyError("a public key cannot derive a hardened step")
    digest = hmac.new(chain, key + index.to_bytes(4, "big"), "sha512").digest()
    x = int.from_bytes(key[1:], "big")
    y = pow(pow(x, 3, PRIME) + 7, (PRIME + 1) // 4, PRIME)
    if y % 2 != key[0] % 2:
        y = PRIME - y
    point = point_add(point_mul(int.from_bytes(digest[:32], "big") % ORDER, CURVE_G), (x, y))
    assert point is not None
    return bytes([2 + point[1] % 2]) + point[0].to_bytes(32, "big"), digest[32:]


def grouped_5(bytes_: bytes) -> list[int]:
    """Bytes in groups of five bits, the last one padded, as a Bech32 code carries its data."""
    acc, bits, groups = 0, 0, []
    for byte in bytes_:
        acc = (acc << 8) | byte
        bits += 8
        while bits >= 5:
            bits -= 5
            groups.append((acc >> bits) & 31)
    if bits:
        groups.append((acc << (5 - bits)) & 31)
    return groups


def bech32_checksum(hrp: str, data: list[int]) -> list[int]:
    """The six values that close a Bech32 code (BIP-173)."""
    generators = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
    check = 1
    for value in [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp] + data + [0] * 6:
        top = check >> 25
        check = ((check & 0x1FFFFFF) << 5) ^ value
        for i in range(5):
            if (top >> i) & 1:
                check ^= generators[i]
    check ^= 1
    return [(check >> 5 * (5 - i)) & 31 for i in range(6)]


def address_of(xpub: str, index: int) -> str:
    """The P2WPKH address of the receiving address `index` of an account's master public key,
    on testnet: two steps down, the receiving chain, then the index (BIP-173, BIP-84)."""
    key, _, chain = xpub_of(xpub)
    key, chain = public_child(key, chain, 0)
    data = [0] + grouped_5(hash160(public_child(key, chain, index)[0]))  # the witness version, then the program
    return "bcrt1" + "".join(BECH32[v] for v in data + bech32_checksum("bcrt", data))


def account_of(
    words: str, path: tuple[int, ...] = ACCOUNT, passphrase: str = ""
) -> tuple[str, str]:
    """From the words to the master key's fingerprint and the account's master public key: every
    step of the path hardened, as BIP-84 has the account. The passphrase salts the seed, as
    BIP-39 has it."""
    digest = hmac.new(b"Bitcoin seed", seed_of(words, passphrase), "sha512").digest()
    key, chain = int.from_bytes(digest[:32], "big"), digest[32:]
    master = key
    for index in path:
        parent = key
        key, chain = child(key, chain, index | 0x80000000)
    return hash160(compressed(master))[:4].hex(), base58(
        TPUB.to_bytes(4, "big") + bytes([len(path)]) + hash160(compressed(parent))[:4]
        + (path[-1] | 0x80000000).to_bytes(4, "big") + chain + compressed(key)
    )


def fingerprint_of(words: str, passphrase: str = "") -> str:
    """The fingerprint of the master key of the words, as the device answers `fingerprint`."""
    digest = hmac.new(b"Bitcoin seed", seed_of(words, passphrase), "sha512").digest()
    return hash160(compressed(int.from_bytes(digest[:32], "big")))[:4].hex()


def self_check() -> None:
    """The arithmetic against the vectors it claims to implement: it stops the run if it is
    wrong."""
    if address_of(TEST_XPUB, 0) != TEST_ADDRESS:
        raise JourneyError("the address derived here from the vector is not the vector's")
    if account_of(TEST_WORDS, STANDARD)[1] != TEST_XPUB_44:
        raise JourneyError("the standard account derived here is not the spec's")
    said = account_of(TEST_WORDS)
    if said != (TEST_FINGERPRINT, TEST_XPUB):
        raise JourneyError(f"the derivation of this file gives {said}, not the vector of BIP-84")
    if seed_of(TEST_WORDS, VECTOR_PASSPHRASE) != VECTOR_SEED:
        raise JourneyError("the seed of BIP-39's first vector, with its passphrase, is not derived here")
    said = (fingerprint_of(WORDS_24), account_of(WORDS_24)[1])
    if said != (FINGERPRINT_24, XPUB_24):
        raise JourneyError(f"the derivation of this file gives {said}, not the reference's for 24 words")
    # the form of the key the legacy's screen opens with (#199): what its simulator showed for
    # the words of the vector and for the phrase of 24 words, read from the code on its panel
    shown = xpub_shown(TEST_FINGERPRINT, TEST_XPUB, ACCOUNT)
    if shown != "[73c5da0a/84h/1h/0h]vpub5Y6cjg78GGuNLsaPhmYsiw4gYX3HoQiRBiSwDaBXKUafCt9bNwWQiitDk5VZ5BVxYnQdwoTyXSs2JHRPAgjAvtbBrf8ZhDYe2jWAqvZVnsc":
        raise JourneyError(f"the SLIP-132 form derived here for the key of the vector is not the legacy's: {shown}")
    shown = xpub_shown(FINGERPRINT_24, XPUB_24, ACCOUNT)
    if shown != "[5436d724/84h/1h/0h]vpub5YUZnzeapwnnBwdo1TR1D54futPxtSDcDKkziDzokcjshAFuyLVP7vbHJAUP391ohpes4ur9a3yEH2ybEQVszb2kDybXenKUdn2Fr5H9kyV":
        raise JourneyError(f"the SLIP-132 form derived here for the key of 24 words is not the legacy's: {shown}")
    if xpub_shown(TEST_FINGERPRINT, account_of(TEST_WORDS, (86, 1, 0))[1], (86, 1, 0)) != "[73c5da0a/86h/1h/0h]" + account_of(TEST_WORDS, (86, 1, 0))[1]:
        raise JourneyError("a path without a SLIP-132 form does not show its key as it is")


# The words on the panel.


def nearest(token: str, wordlist: list[str], wanted: int = 2) -> list[tuple[int, str]]:
    """The words of the list within `wanted` letters of the token, the nearest first."""
    if token in wordlist:
        return [(0, token)]
    found = []
    for word in wordlist:
        if abs(len(word) - len(token)) > wanted:
            continue
        distance = levenshtein(token, word)
        if distance <= wanted:
            found.append((distance, word))
    return sorted(found)


def levenshtein(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        nxt = [i]
        for j, cb in enumerate(b, 1):
            nxt.append(min(row[j] + 1, nxt[-1] + 1, row[j - 1] + (ca != cb)))
        row = nxt
    return row[-1]


NUMBERS = (0.05, 0.12)  # the column of the row numbers on the screen, as a share of the width
WORDS = (0.2, 0.85)  # the column of the words, to the right of them


def text_lines(picture: Path, columns: tuple[float, float] = NUMBERS) -> list[tuple[int, int]]:
    """Where the lines of a column are on a picture of the screen: the bands of rows that hold
    light pixels in it, top to bottom."""
    from PIL import Image

    image = Image.open(picture).convert("L")
    width, height = image.size
    column = image.crop((int(width * columns[0]), 0, int(width * columns[1]), height))
    lit = [max(column.crop((0, y, column.width, y + 1)).getdata()) > 96 for y in range(height)]
    bands, start = [], None
    for y, on in enumerate(lit + [False]):
        if on and start is None:
            start = y
        elif not on and start is not None:
            if y - start >= 8:
                bands.append((start, y))
            start = None
    return bands


def read_box(picture: Path, rows: tuple[int, int], columns: tuple[float, float] = WORDS) -> str:
    """Rows of a column of the picture, read alone: a copy of them goes to `tesseract`, three
    times larger, with the letters of the words as the only characters it may say."""
    from PIL import Image

    image = Image.open(picture)
    width, height = image.size
    box = (int(width * columns[0]), max(0, rows[0]), int(width * columns[1]), min(height, rows[1]))
    with tempfile.TemporaryDirectory(prefix="specte-line-") as directory:
        line = Path(directory) / "line.png"
        image.crop(box).resize(((box[2] - box[0]) * 3, (box[3] - box[1]) * 3)).save(line)
        said = subprocess.run(
            ["tesseract", str(line), "-", "--psm", "7", "-c", "tessedit_char_whitelist=abcdefghijklmnopqrstuvwxyz"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    return re.sub(r"[^a-z]", "", said.lower())


def whole_picture(picture: Path) -> list[str]:
    """What `tesseract` reads in the whole picture, the words only, in its order: a second
    reading beside the one of the lines."""
    said = subprocess.run(["tesseract", str(picture), "-", "--psm", "6"], capture_output=True, text=True, check=True).stdout
    return [token.lower() for token in re.findall(r"[A-Za-z]{3,}", said)]


def phrase_lines(picture: Path) -> list[tuple[int, int]]:
    """The bands of a phrase's lines among the bands of a column: a run of 12, 15, 18, 21 or 24
    lines at even distances (the note over the list reaches into the column of the numbers)."""
    bands = text_lines(picture, NUMBERS)
    for count in (24, 21, 18, 15, 12):
        for first in range(len(bands) - count + 1):
            run = bands[first : first + count]
            steps = [b[0] - a[0] for a, b in zip(run, run[1:])]
            if max(steps) - min(steps) <= 2 and min(b[1] - b[0] for b in run) >= 8:
                return run
    raise JourneyError(f"{len(bands)} lines in the column of the numbers, none a phrase of BIP-39: {bands}")


def line_rows(bands: list[tuple[int, int]], height: int) -> list[tuple[int, int]]:
    """The rows to read for each line: its band with the room to the middle of the gap to its
    neighbours, for the letters that stand taller or drop lower than the digits beside them."""
    rows = []
    for i, (top, bottom) in enumerate(bands):
        above = (bands[i - 1][1] + top) // 2 if i else max(0, top - 20)
        below = (bottom + bands[i + 1][0]) // 2 if i + 1 < len(bands) else min(height, bottom + 20)
        rows.append((above, below))
    return rows


def words_on(picture: Path, fingerprint: str | None = None) -> dict:
    """The recovery phrase the panel shows, read from a picture of it. The rows of its lines
    are found by the numbers beside them, and each line is read alone; the whole picture is
    read too, as a second reading. A word the reading got wrong by a letter or two is the
    wordlist's nearest, and the phrase has to carry the checksum of BIP-39; where it does
    not, another word of one line at a time, then of two, is tried until one carries it.
    Where the fingerprint of the key is known (a key the device made: the device is asked),
    the phrase has to derive to it as well, as the checksum alone takes another phrase now
    then (the note over the list has words of the list in it). What was read is said with the
    words, for a person to see."""
    from itertools import product

    from mnemonic import Mnemonic
    from PIL import Image

    mnemonic = Mnemonic("english")
    words = mnemonic.wordlist
    bands = phrase_lines(picture)
    height = Image.open(picture).size[1]
    read = [read_box(picture, rows) for rows in line_rows(bands, height)]
    whole = [token for token in whole_picture(picture) if token in words]
    candidates = []
    for i, token in enumerate(read):
        near = [word for _, word in nearest(token, words, wanted=3)]
        if i < len(whole) and whole[i] not in near:
            near.append(whole[i])
        near = near[:16]
        # the second reading is offered to every line: the note over the list moves it
        candidates.append(near + [word for word in whole if word not in near])
    if not all(candidates):
        missing = [read[i] for i, c in enumerate(candidates) if not c]
        raise JourneyError(f"lines of the picture are not words of the list: {missing} (read: {read}; whole: {whole})")
    # the nearest of every line first; then, where nothing is established, another word of one
    # line at a time, then of two
    for count in (0, 1, 2):
        for lines in product(range(len(read)), repeat=count):
            if len(set(lines)) != count:
                continue
            for others in product(*[candidates[i][1:] for i in lines]):
                phrase = [c[0] for c in candidates]
                for i, word in zip(lines, others):
                    phrase[i] = word
                said = " ".join(phrase)
                if not mnemonic.check(said):
                    continue
                if fingerprint is None or fingerprint_of(said) == fingerprint:
                    return {"words": phrase, "read": read, "whole": whole, "settled_by_the_checksum": list(lines)}
    if fingerprint is not None:
        raise JourneyError(f"no phrase the lines read derives to the key {fingerprint}: {read} (whole: {whole})")
    raise JourneyError(f"the words read from the picture carry no checksum of BIP-39: {read} (whole: {whole})")


# Bitcoin Core, in a node of the run's own.


class Core:
    """A private node of Bitcoin Core on regtest, in a directory of its own: started for the
    run, stopped by `stop`, and gone with the process otherwise. The shared nodes of the bench
    are not touched. The `miner` wallet has coins; a wallet is made for each public key of the
    device."""

    def __init__(self, bitcoind: str, rpc_port: int | None = None, datadir: Path | None = None):
        self.dir = Path(tempfile.mkdtemp(prefix="specte-journey-", dir=str(datadir) if datadir else None))
        if rpc_port is not None:
            self.port = rpc_port
        else:
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                self.port = probe.getsockname()[1]
        self.cli = ["bitcoin-cli", "-regtest", f"-datadir={self.dir}", f"-rpcport={self.port}"]
        self.node = subprocess.Popen(
            [bitcoind, "-regtest", f"-datadir={self.dir}", f"-rpcport={self.port}", "-listen=0", "-fallbackfee=0.00001"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            self._wait()
            self.call("createwallet", "miner")
            self.mine(101)
        except Exception:
            self.stop()
            raise
        self.wallets = 0

    def _wait(self, seconds: float = 60.0) -> None:
        began = time.monotonic()
        while time.monotonic() - began < seconds:
            try:
                self.call("getblockchaininfo")
                return
            except JourneyError:
                time.sleep(0.2)
        raise JourneyError(f"the node of Core did not answer in {seconds} s")

    def call(self, *args: str, wallet: str | None = None) -> str:
        out = subprocess.run(
            self.cli + ([f"-rpcwallet={wallet}"] if wallet else []) + list(args),
            capture_output=True,
            text=True,
        )
        if out.returncode:
            raise JourneyError(f"Core refused {' '.join(args[:2])}: {out.stderr.strip()}")
        return out.stdout.strip()

    def ask(self, *args: str, wallet: str | None = None):
        return json.loads(self.call(*args, wallet=wallet))

    def mine(self, count: int) -> None:
        self.call("generatetoaddress", str(count), self.call("getnewaddress", wallet="miner"), wallet="miner")

    def watch(self, name: str, fingerprint: str, xpub: str, path: tuple[int, ...], script: str = "wpkh") -> str:
        """A wallet that only watches an account of a public key of the device, as wallet
        software registers one. Said: the first receiving address Core derives from it."""
        self.call("createwallet", name, "true")
        body = f"[{fingerprint}/{path_text(path)[2:]}]{xpub}"
        wrap = (lambda suffix: f"sh(wpkh({body}{suffix}))") if script == "sh(wpkh)" else (lambda suffix: f"{script}({body}{suffix})")
        # a descriptor is imported with its checksum, and a checksum covers the whole
        # descriptor: the range and the single derivation have one each
        ranged = wrap("/0/*")
        self.call(
            "importdescriptors",
            json.dumps([{"desc": f"{ranged}#{self.ask('getdescriptorinfo', ranged)['checksum']}", "timestamp": 0}]),
            wallet=name,
        )
        first = wrap("/0/0")
        return self.ask("deriveaddresses", f"{first}#{self.ask('getdescriptorinfo', first)['checksum']}")[0]

    def register(self, fingerprint: str, xpub: str, path: tuple[int, ...] = STANDARD, wallet: str = "registered") -> str:
        """A wallet registered with Core from a code the panel showed: the first receiving
        address Core derives from it."""
        return self.watch(wallet, fingerprint, xpub, path)

    def fund(self, fingerprint: str, xpub: str, path: tuple[int, ...] = ACCOUNT, wallet: str | None = None, script: str = "wpkh") -> dict:
        """A wallet that watches an account of the device's key (the registered one when its
        name is given), and a coin at its first address. Said: the wallet, the address and
        what it received."""
        if wallet is None:
            self.wallets += 1
            wallet = f"device{self.wallets}"
            self.watch(wallet, fingerprint, xpub, path, script=script)
        name = wallet
        body = f"[{fingerprint}/{path_text(path)[2:]}]{xpub}"
        first = f"sh(wpkh({body}/0/0))" if script == "sh(wpkh)" else f"{script}({body}/0/0)"
        address = self.ask("deriveaddresses", f"{first}#{self.ask('getdescriptorinfo', first)['checksum']}")[0]
        self.call("sendtoaddress", address, "0.5", wallet="miner")
        self.mine(1)
        self.wallet = name
        return {"wallet": name, "address": address, "btc": self.call("getreceivedbyaddress", address, wallet=name)}

    def psbt(self) -> str:
        """A transaction of the device's coin: 0.4 to an address of the miner, the change to
        another (a wallet that only watches cannot make a change address of its own)."""
        coin = self.ask("listunspent", "1", wallet=self.wallet)[0]
        to = self.call("getnewaddress", wallet="miner")
        options = {"includeWatching": True, "changeAddress": self.call("getnewaddress", wallet="miner"), "subtractFeeFromOutputs": [0]}
        return self.ask(
            "walletcreatefundedpsbt",
            json.dumps([{"txid": coin["txid"], "vout": coin["vout"]}]),
            json.dumps([{to: 0.4}]),
            "0",
            json.dumps(options),
            wallet=self.wallet,
        )["psbt"]

    def judge(self, signed: str) -> dict:
        """Core on what the device signed: the PSBT finalized, the transaction taken to the
        mempool, broadcast, mined."""
        final = self.ask("finalizepsbt", signed, wallet=self.wallet)
        if not final["complete"]:
            return {"complete": False}
        accepted = self.ask("testmempoolaccept", json.dumps([final["hex"]]), wallet="miner")[0]["allowed"]
        txid = self.call("sendrawtransaction", final["hex"], wallet="miner")
        self.mine(1)
        # an output of the transaction is the miner's: the transaction is in its wallet's history
        seen = self.ask("gettransaction", txid, wallet="miner")
        return {"complete": True, "mempool": accepted, "txid": txid, "confirmations": seen["confirmations"]}

    def stop(self) -> None:
        try:
            self.call("stop")
            self.node.wait(timeout=60)
        except (JourneyError, subprocess.TimeoutExpired):
            self.node.kill()
        shutil.rmtree(self.dir, ignore_errors=True)


# The device over its console.


class Device:
    """A device over a console line: a line goes in, its events come out, and every byte of the
    exchange is written to the log of the run."""

    def __init__(self, port, out: Path, restart=None):
        self.port = port
        self.restart = restart
        self.out = out
        self.log = (out / "console.log").open("a", encoding="utf-8")
        self.pictures = 0
        self.screen: dict | None = None  # the last screen the device told of

    def say(self, text: str) -> None:
        self.log.write(text + "\n")
        self.log.flush()

    def ask(self, line: str, timeout: float = 60.0) -> tuple[list[dict], dict | None]:
        """Send one line and return what answered: the events, and the acknowledgement (`None`
        for a control line, which answers with its event alone)."""
        self.say(f"> {line}")
        self.port.send(line)
        began = time.monotonic()
        events: list[dict] = []
        while time.monotonic() - began < timeout:
            raw = self.port.readline()
            if raw is None:
                continue
            event = event_of(raw)
            self.say(f"< {raw.decode('utf-8', errors='replace')}")
            if event is None:
                continue
            events.append(event)
            if event.get("event") == "screen":
                self.screen = event
            if (line in ANSWER_OF and event.get("event") == ANSWER_OF[line]) or event.get("event") == "ack":
                return events, event
        raise JourneyError(f"no answer to {line[:60]} in {timeout} s")

    def control(self, line: str) -> dict:
        """The event of a control line: `!status`, `!identity`."""
        events, _ = self.ask(line)
        return events[-1]

    def on_screen(self, text: str | None) -> None:
        """The screen shows the button that is about to be tapped, or the journey ends. The
        device takes a click that names no button of a menu as the first entry whose text is a
        template, and acknowledges it: a tool that tapped blind could pass or fail for what it
        never meant to tap. A screen that lists no button is not asked; the keys of a keypad
        are listed as buttons marked `key`, so a tap on one of them is asked like a button."""
        shown = [button.get("text") for button in (self.screen or {}).get("buttons") or []]
        if text is not None and shown and text not in shown:
            raise JourneyError(f"the screen shows no button {text!r}: it shows {shown}")

    def command(self, line: str, timeout: float = 60.0) -> dict:
        """A command driven to its acknowledgement; a refused one ends the journey."""
        sent = json.loads(line)
        if sent.get("cmd") == "click":
            self.on_screen(sent.get("text"))
        events, ack = self.ask(line, timeout)
        assert ack is not None
        if not ack.get("ok"):
            raise JourneyError(f"{line[:80]} was refused: {ack.get('error')}")
        screens = [event for event in events if event.get("event") == "screen"]
        return screens[-1] if screens else {}

    def host(self, request: str, timeout: float = 60.0) -> str:
        """A request of the host that needs no user."""
        events, ack = self.ask(json.dumps({"cmd": "host", "request": request}), timeout)
        answers = [event for event in events if event.get("event") == "host"]
        if not answers:
            raise JourneyError(f"the device did not answer {request[:60]}: {ack}")
        return answers[-1]["result"]

    def picture(self, name: str) -> Path | None:
        """What the panel shows, as a PNG in the directory of the run; `None` when it cannot be
        read (said in the log)."""
        try:
            header, parts, _ = framebuffer(self.port)
            image = to_image(header, decode_frame(header, parts))
        except (SystemExit, KeyError, ValueError) as error:
            self.say(f"! the framebuffer could not be read: {error}")
            return None
        self.pictures += 1
        path = self.out / f"{self.pictures:02d}-{name}.png"
        image.save(path)
        return path

    def fresh(self, seconds: float = 120.0) -> float:
        """The device as it comes from a reset: its boot report and first screen read. Said:
        how long the boot took."""
        if self.restart is None:
            self.port.send("!reset")
        else:
            # the loopback ends with `!reset`, as a board would start over: a new one is started
            self.port.close()
            self.port = self.restart()
        self.screen = None
        began = time.monotonic()
        if not wait_for_boot(self.port, seconds):
            raise JourneyError(f"the device did not come up in {seconds} s")
        return time.monotonic() - began

    def lose_power(self) -> dict:
        """The device loses its power, as a board does when its supply is cut. Nothing is asked
        of it (neither its `quit` nor its `!reset`: those it answers, and starts over by its
        own lines, `Flow::Quit` and `Flow::Reset`): the process of the loopback is killed
        where it stands, by the handle the port holds of its own child, and waited for. Said:
        the process, the signal it died of, and that it is gone. A board is not stopped from
        here, and a port whose child is a wrapper around the device (`cargo` running the
        example) is refused: the kill would take the wrapper and leave the device standing."""
        child = getattr(self.port, "child", None)
        if child is None or child.poll() is not None:
            raise JourneyError("the device is not a process this port holds: it cannot lose its power here")
        wrapped = children_of(child.pid)
        if wrapped:
            raise JourneyError(
                f"the child of the port ({child.pid}) wraps the device in {wrapped}: "
                "give the program itself (SPECTE_LOOPBACK), or the kill takes the wrapper alone"
            )
        pid = child.pid
        self.say(f"! the power is lost: the device's process {pid} is killed where it stands")
        child.kill()
        code = child.wait(timeout=10)
        self.port.close()
        self.screen = None
        return {"pid": pid, "signal": -code if code < 0 else None, "returncode": code, "gone": child.poll() is not None}


def children_of(pid: int) -> list[int]:
    """The children of a process, as the kernel lists them; nothing where it lists none."""
    try:
        return [int(word) for word in Path(f"/proc/{pid}/task/{pid}/children").read_text().split()]
    except OSError:
        return []


def image_key(image: Path) -> tuple[int, int]:
    """What makes a file the file it is to the system (the device it is on and its inode): two
    paths with the same key are the same file, whoever copied or wrote the other."""
    info = image.stat()
    return (info.st_dev, info.st_ino)


def enter_the_pin(device: Device) -> int:
    """The PIN typed until the device is past its pad, as `card_drives.enter_the_pin` does it
    with the call of the tool: once where the device keeps the PIN set before (the loopback
    with an image of the flash, `--flash`, since #384), twice where it keeps nothing and asks
    for one to be chosen and confirmed. Said: how many times it was typed."""
    return card_drives.enter_the_pin(device.command)


def pin_and_enter(device: Device, way: str) -> dict:
    """A device up to its key management menu, where a key is made or recovered: past its pad
    (`enter_the_pin`), and `way` tapped."""
    enter_the_pin(device)
    screen = device.command(json.dumps({"cmd": "click", "text": way}))
    return screen


def unlock_with(device: Device, words: str) -> dict:
    """The key management menu, the recovery screen, the words, `Done`."""
    pin_and_enter(device, "Enter recovery phrase")
    device.command(json.dumps({"cmd": "mnemonic", "value": words}))
    return device.command(json.dumps({"cmd": "click", "text": DONE}))


def key_of(device: Device) -> dict:
    """What the device says of its key."""
    return {
        "fingerprint": device.host("fingerprint"),
        "xpub": device.host(f"xpub m/84h/1h/0h"),
    }


def sign(device: Device, core: Core, evidence: dict, psbt: str | None = None) -> dict:
    """A transaction built by Core for the device's account, signed on the device by tapping
    `Confirm` as a user would, and judged by Core. The transaction is built here, or is the one
    given (a journey that asked it of the device before, and was refused)."""
    psbt = psbt if psbt is not None else core.psbt()
    events, _ = device.ask(json.dumps({"cmd": "host", "request": "sign " + psbt}), 120.0)
    shown = [event for event in events if event.get("event") == "screen"]
    evidence["confirmation"] = shown[-1] if shown else None
    if shown and shown[-1].get("popup"):
        evidence["confirmation_picture"] = str(device.picture("confirmation") or "")
    taps = 0
    while not any(event.get("event") == "host" for event in events):
        if taps >= 8:
            raise JourneyError("eight taps of Confirm, and the request is still waiting")
        events, _ = device.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 120.0)
        taps += 1
    evidence["taps"] = taps + 1
    signed = [event for event in events if event.get("event") == "host"][-1]["result"]
    if signed.startswith("error"):
        raise JourneyError(f"the device refused to sign: {signed}")
    evidence["signed_bytes"] = len(signed)
    return core.judge(signed)


# The journeys.


def journey_recover(device: Device, core: Core | None, out: Path) -> dict:
    """The test vector is recovered, and the device says of the key what the host derives."""
    record = {"name": "recover"}
    began = time.monotonic()
    fingerprint, xpub = account_of(TEST_WORDS)
    unlock_with(device, TEST_WORDS)
    said = key_of(device)
    record["checks"] = {
        "fingerprint_is_the_vectors": said["fingerprint"] == fingerprint == TEST_FINGERPRINT,
        "xpub_is_derived_here": said["xpub"] == xpub,
        "xpub_is_the_vectors": said["xpub"] == TEST_XPUB,
    }
    record["said"] = said
    if core is not None:
        record["funded"] = core.fund(fingerprint, xpub)
        record["signed"] = sign(device, core, record)
        record["checks"]["core_finalized"] = record["signed"]["complete"]
        record["checks"]["core_mempool"] = record["signed"].get("mempool", False)
        record["checks"]["core_mined"] = record["signed"].get("confirmations", 0) >= 1
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def read_code(picture: Path | None) -> str:
    """What the code on a picture of the panel says, read with `zbarimg`; nothing when there is
    no picture or no code that can be read."""
    if picture is None:
        return ""
    zbar = subprocess.run(["zbarimg", "--raw", "-q", str(picture)], capture_output=True, text=True)
    if zbar.returncode == 0 and zbar.stdout.strip():
        return zbar.stdout.strip().splitlines()[-1]
    return ""


def export_qr(device: Device, entry: str, name: str) -> tuple[str, Path | None]:
    """From the main menu to the master public key of an entry of "Master public keys", and
    the code on the panel read with `zbarimg`. Back at the main menu. Said: what the code
    says, and the picture."""
    device.command(json.dumps({"cmd": "click", "text": "Master public keys"}))
    if entry != "Single key":
        device.command(json.dumps({"cmd": "click", "text": "Show more keys"}))
    device.command(json.dumps({"cmd": "click", "text": entry}))
    picture = device.picture(name)
    if picture is None:
        raise JourneyError("the panel with the code could not be read")
    code = read_code(picture)
    device.command(json.dumps({"cmd": "click", "text": "Close"}))
    device.command(json.dumps({"cmd": "click", "text": BACK}))
    return code, picture


def journey_export(device: Device, words: str) -> dict:
    """The master public key of the account is exported from the panel ("Single key"
    shows m/84h/1h/0h), as a code. The code says what the legacy's says (#199): the origin
    before the key in its SLIP-132 form, as the screen opens with both switches on. That is
    derived here from the words, and the device says the key itself over its console."""
    record = {"name": "export"}
    began = time.monotonic()
    fingerprint, xpub = account_of(words, ACCOUNT)
    code, picture = export_qr(device, "Single key", "export")
    said = device.host(f"xpub {path_text(ACCOUNT)}")
    record["code"] = code
    record["picture"] = picture.name if picture else None
    record["checks"] = {
        "the_code_is_the_origin_and_the_slip132_form": code == xpub_shown(fingerprint, xpub, ACCOUNT),
        "the_device_says_the_same": said == xpub,
    }
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_register(device: Device, core: Core, fingerprint: str, words: str, wallet: str = "registered") -> dict:
    """A wallet is registered with Core from the standard account of the device's key
    (m/44h/1h/0h: the master public key the device says over its console, derived here from
    the words too), as wallet software registers one, and with the device from the host,
    which asks before it takes it (and warns first where the key would not be its own: the
    taps are written down). Core's first address for it is derived here too; a transaction
    of that wallet is reviewed and signed on the device, and Core mines it. The account
    "Single key" shows, m/84h/1h/0h, is the device's own "Default" wallet, which the device
    refuses to take twice: the standard account is taken from the console for it."""
    record = {"name": "register"}
    began = time.monotonic()
    code = device.host(f"xpub {path_text(STANDARD)}")
    record["code"] = code
    descriptor = f"wpkh([{fingerprint}/{path_text(STANDARD)[2:]}]{code}/{{0,1}}/*)"
    record["descriptor"] = descriptor
    address = core.register(fingerprint, code, wallet=wallet)
    record["address"] = address
    record["checks"] = {
        "the_key_is_derived_here": code == account_of(words, STANDARD)[1],
        "the_first_address_is_derived_here": address == address_of(code, 0),
    }
    # the device learns the wallet from the host, and asks before it takes it
    events, _ = device.ask(json.dumps({"cmd": "host", "request": f"addwallet Registered&{descriptor}"}), 60)
    shown = [event for event in events if event.get("event") == "screen"]
    record["asked"] = shown[-1].get("title") if shown else None
    record["asked_all"] = [event.get("title") for event in shown]
    if shown:
        record["picture"] = (device.picture("register") or Path()).name
    taps = 0
    while not any(event.get("event") == "host" for event in events):
        if taps >= 3:
            raise JourneyError("three taps of Confirm, and the wallet is still not taken")
        events, _ = device.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 60)
        taps += 1
        record["asked_all"] += [event.get("title") for event in events if event.get("event") == "screen"]
    record["taps"] = taps + 1
    answers = [event["result"] for event in events if event.get("event") == "host"]
    record["said"] = answers[-1] if answers else None
    record["wallets"] = device.host("listwallets")
    record["checks"]["the_device_took_the_wallet"] = record["said"] == "success" and "Registered" in record["wallets"]
    record["funded"] = core.fund(fingerprint, code, path=ACCOUNT, wallet=wallet)
    record["signed"] = sign(device, core, record)
    record["checks"]["core_finalized"] = record["signed"]["complete"]
    record["checks"]["core_mempool"] = record["signed"].get("mempool", False)
    record["checks"]["core_mined"] = record["signed"].get("confirmations", 0) >= 1
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


OTHER_KEYS = [
    ("Single Native Segwit\nm/84h/1h/0h", (84, 1, 0)),
    ("Single Taproot\nm/86h/1h/0h", (86, 1, 0)),
    ("Single Nested Segwit\nm/49h/1h/0h", (49, 1, 0)),
]


def journey_export_more(device: Device, words: str) -> dict:
    """"Show more keys": the other standard single keys, each exported from the panel as a
    code. The code has to say the key of that derivation, as it is derived here and as the
    device says over its console."""
    record = {"name": "export-more", "keys": [], "checks": {}}
    began = time.monotonic()
    for entry, path in OTHER_KEYS:
        fingerprint, xpub = account_of(words, path)
        code, picture = export_qr(device, entry, "export" + path_text(path).replace("/", "-"))
        said = device.host(f"xpub {path_text(path)}")
        shown = xpub_shown(fingerprint, xpub, path)
        record["keys"].append({"entry": path_text(path), "code": code, "said": said, "derived": xpub, "shown": shown, "picture": picture.name})
        # the code of the legacy: the origin before the key, in its SLIP-132 form where the path has one (#199)
        record["checks"][f"{path_text(path)}: the code is the key of that path, as the legacy shows it"] = code == shown
        record["checks"][f"{path_text(path)}: the device says the same"] = said == xpub
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def type_derivation(device: Device, path: tuple[int, ...]) -> str:
    """A derivation typed on the keypad of the derivation screen, a key at a time, as a user
    would: a digit goes in, then `h`, which adds `h/`. A wrong digit goes in first and leaves
    again through the left arrow. Said: the entry as the keys leave it."""
    keys = ["9", LEFT]
    for step in path:
        keys += list(str(step)) + ["h"]
    for key in keys:
        device.command(json.dumps({"cmd": "key", "value": key}), 10)
    return "".join(str(step) + "h/" for step in path)


def journey_derivation(device: Device, words: str) -> dict:
    """"Enter custom derivation": a path no menu offers is typed on the keypad of the
    derivation screen, and the key of that path is exported from the panel as a code. The
    code has to say the key of that derivation, as it is derived here and as the device says
    over its console."""
    record = {"name": "derivation", "checks": {}}
    began = time.monotonic()
    fingerprint, xpub = account_of(words, CUSTOM)
    device.command(json.dumps({"cmd": "click", "text": "Master public keys"}))
    screen = device.command(json.dumps({"cmd": "click", "text": "Enter custom derivation"}))
    record["screen"] = screen.get("title")
    record["typed"] = type_derivation(device, CUSTOM)
    shown = device.command(json.dumps({"cmd": "key", "value": OK}))
    record["shown"] = shown.get("title")
    picture = device.picture("derivation")
    record["picture"] = picture.name if picture else None
    code = read_code(picture)
    device.command(json.dumps({"cmd": "click", "text": "Close"}))
    device.command(json.dumps({"cmd": "click", "text": BACK}))
    said = device.host(f"xpub {path_text(CUSTOM)}")
    record["code"] = code
    record["said"] = said
    record["derived"] = xpub
    record["checks"] = {
        "the_key_of_the_path_is_shown": record["shown"] == "Your master public key",
        "the_code_is_derived_here": code == xpub_shown(fingerprint, xpub, CUSTOM),
        "the_device_says_the_same": said == xpub,
    }
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_passphrase(device: Device, words: str) -> dict:
    """A passphrase is entered in Settings. The legacy derives the key again from its words
    with it (`src/specter.py`, `settingsmenu`: `self.keystore.set_mnemonic(password=pwd)`),
    so from then on the device has to answer the key of the words and the passphrase, and
    nothing of the words alone. With no passphrase typed the key of the words alone is
    answered again, as the legacy answers it: the input screen starts empty at every showing
    (`get_input`, `src/gui/async_gui.py`). The journeys that follow need that key."""
    record = {"name": "passphrase", "checks": {}}
    began = time.monotonic()
    record["before"] = key_of(device)
    device.command(json.dumps({"cmd": "click", "text": "Settings"}))
    device.command(json.dumps({"cmd": "click", "text": "Enter passphrase"}))
    device.command(json.dumps({"cmd": "type", "value": PASSPHRASE}))
    device.command(json.dumps({"cmd": "click", "text": DONE}))
    record["after"] = key_of(device)
    # nothing typed: the screen starts empty, and an empty passphrase gives the words' key
    device.command(json.dumps({"cmd": "click", "text": "Enter passphrase"}))
    device.command(json.dumps({"cmd": "click", "text": DONE}))
    record["taken_back"] = key_of(device)
    device.command(json.dumps({"cmd": "click", "text": BACK}))
    record["derived"] = {"fingerprint": fingerprint_of(words, PASSPHRASE), "xpub": account_of(words, ACCOUNT, PASSPHRASE)[1]}
    record["checks"] = {
        "the_key_is_the_one_of_the_words_and_the_passphrase": record["after"] == record["derived"],
        "nothing_of_the_words_alone_is_answered": record["after"] != record["before"],
        "the_key_of_the_words_is_answered_again_with_no_passphrase": record["taken_back"] == record["before"],
    }
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_words24(device: Device, words: str) -> dict:
    """A phrase of 24 words is recovered, as the first one was: the device has to answer the
    master key of that phrase, and to show the account's key on its panel, both as derived
    here."""
    record = {"name": "words24"}
    began = time.monotonic()
    fingerprint, xpub = account_of(words)
    device.fresh()
    unlock_with(device, words)
    record["said"] = key_of(device)
    record["export"] = journey_export(device, words)
    record["checks"] = {
        "the_fingerprint_is_derived_here": record["said"]["fingerprint"] == fingerprint,
        "the_master_public_key_is_derived_here": record["said"]["xpub"] == xpub,
    }
    record["checks"].update({f"export: {name}": ok for name, ok in record["export"]["checks"].items()})
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_session(device: Device, psbt: str | None) -> dict:
    """The session. `Lock device` asks for the PIN; a locked device answers nothing for the
    key and shows no transaction until the PIN is entered; then the same key is answered.
    Over a reset nothing is kept: the device has no storage."""
    record = {"name": "session", "checks": {}}
    began = time.monotonic()
    before = key_of(device)
    first = device.command(json.dumps({"cmd": "click", "text": "Lock device"}))
    record["locked_screen"] = first.get("screen")
    checks = record["checks"]
    checks["asks_for_the_pin"] = "PinScreen" in str(first.get("screen"))
    answered = {}
    for request in ("fingerprint", f"xpub {path_text(ACCOUNT)}"):
        answered[request] = device.host(request)
        checks[f"a_locked_device_refuses_{request.split()[0]}"] = answered[request].startswith("error")
    record["answered_while_locked"] = answered
    if psbt:
        events, _ = device.ask(json.dumps({"cmd": "host", "request": "sign " + psbt}), 30)
        shown = [event for event in events if event.get("event") == "screen"]
        popup = bool(shown) and bool(shown[-1].get("popup"))
        record["transaction_shown_while_locked"] = popup
        if popup:
            record["picture"] = (device.picture("locked-transaction") or Path()).name
        # whatever came of it is closed, a tap of Cancel at a time
        while popup:
            events, _ = device.ask(json.dumps({"cmd": "click", "text": "Cancel"}), 30)
            shown = [event for event in events if event.get("event") == "screen"]
            popup = bool(shown) and bool(shown[-1].get("popup")) and not any(e.get("event") == "host" for e in events)
        checks["a_locked_device_shows_no_transaction"] = not record.get("transaction_shown_while_locked")
    device.command(json.dumps({"cmd": "pin", "value": PIN}))
    after = key_of(device)
    record["said_after_the_pin"] = after
    checks["the_same_key_after_the_pin"] = after == before
    record["boot_seconds"] = round(device.fresh(), 3)
    fresh = device.command(json.dumps({"cmd": "screen"}))
    checks["nothing_is_kept_over_a_reset"] = "PinScreen" in str(fresh.get("screen")) and device.host("fingerprint").startswith("error")
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


PAGE = (0.05, 0.94)  # the column of the page of a review, left of its thumb, as a share of the width
AMOUNTS = (0.05, 0.4)  # where a row of a payment says its amount, as a share of the width
AMOUNT = re.compile(r"(\d?)\.(\d{8})")  # an amount in BTC; the font's narrow zero may be read as none
PAYMENTS = 24  # the payments of the review of the slide: four rows each, more than two screens
STEP = 11  # the rows of a slide: half a screen, so that consecutive screens share half of their rows


def long_psbt(core: Core, payments: int = PAYMENTS) -> str:
    """A transaction of the device's coin that pays `payments` addresses of the miner, each
    0.005 BTC and a satoshi more than the one before (so that every amount is its own), the
    change to another: a review longer than two screens hold. A coin of its own first: the
    coin of the journeys before was spent."""
    core.fund(TEST_FINGERPRINT, TEST_XPUB)
    coin = core.ask("listunspent", "1", wallet=core.wallet)[0]
    outputs = [{core.call("getnewaddress", wallet="miner"): round(0.005 + (at + 1) * 1e-8, 8)} for at in range(payments)]
    options = {"includeWatching": True, "changeAddress": core.call("getnewaddress", wallet="miner")}
    return core.ask(
        "walletcreatefundedpsbt",
        json.dumps([{"txid": coin["txid"], "vout": coin["vout"]}]),
        json.dumps(outputs),
        "0",
        json.dumps(options),
        wallet=core.wallet,
    )["psbt"]


def tesseract(line: Path, *asked: str) -> str:
    """What `tesseract` reads in a picture of one line."""
    return subprocess.run(["tesseract", str(line), "-", *asked], capture_output=True, text=True, check=True).stdout.strip()


def read_page(picture: Path) -> dict:
    """What a picture of the screen says of the page on it, read from its pixels: its rows from
    the top, each read alone three times larger, and the amounts on it, `(the row, the amount)`:
    the left of each row read again, four times larger, with the digits and the point as the
    only characters `tesseract` may say."""
    from PIL import Image

    image = Image.open(picture)
    width, height = image.size
    rows: list[str] = []
    amounts: list[tuple[int, str]] = []
    with tempfile.TemporaryDirectory(prefix="specte-row-") as directory:
        line = Path(directory) / "line.png"
        for top, bottom in text_lines(picture, PAGE):
            if top < height * 0.18 or bottom > height * 0.86:
                continue  # the title above the page, the buttons under it
            box = (int(width * PAGE[0]), top - 4, int(width * PAGE[1]), bottom + 4)
            image.crop(box).resize(((box[2] - box[0]) * 3, (box[3] - box[1]) * 3)).save(line)
            rows.append(tesseract(line, "--psm", "7"))
            box = (int(width * AMOUNTS[0]), top - 4, int(width * AMOUNTS[1]), bottom + 4)
            image.crop(box).convert("L").resize(((box[2] - box[0]) * 4, (box[3] - box[1]) * 4), Image.LANCZOS).save(line)
            found = AMOUNT.fullmatch(tesseract(line, "--psm", "8", "-c", "tessedit_char_whitelist=0123456789."))
            if found:
                amounts.append((len(rows) - 1, f"{found.group(1) or '0'}.{found.group(2)}"))
    return {"rows": rows, "amounts": amounts}


def shared(screen: dict, next_: dict, moved: int, shown: int) -> bool:
    """Whether two consecutive screens say the same of the rows they share: what the first
    shows from its `moved`-th row on is what the second shows up to its `moved`-th row from
    the end."""
    back = [(row - moved, amount) for row, amount in screen["amounts"] if row >= moved]
    forth = [(row, amount) for row, amount in next_["amounts"] if row < shown - moved]
    return bool(back) and back == forth


def journey_slide(device: Device, core: Core) -> dict:
    """The slide of a review longer than two screens, by the `slide` command: half a screen at
    a time, every screen read from the framebuffer, to its last line, the fee (which Core
    says too). Consecutive screens say the same of the rows they share; a slide asks the host
    for nothing and confirms nothing; at an end of the page the slide is refused, and on a
    screen without a page; the way back reads what was read before."""
    record = {"name": "slide", "checks": {}, "screens": [], "slides": []}
    began = time.monotonic()
    checks = record["checks"]

    def slide(rows: int) -> dict:
        events, ack = device.ask(json.dumps({"cmd": "slide", "rows": rows}))
        record["slides"].append({"rows": rows, "ack": ack, "host": [event for event in events if event.get("event") == "host"]})
        return ack

    def take(name: str) -> dict:
        picture = device.picture(f"slide-{name}")
        screen = read_page(picture) if picture else {"rows": [], "amounts": []}
        screen["picture"] = picture.name if picture else None
        record["screens"].append(screen)
        return screen

    # on the menu there is no page
    ack = slide(3)
    checks["no_page_on_the_menu_is_refused"] = ack.get("ok") is False and ack.get("error") == "no page on this screen"
    checks["the_menu_is_still_shown"] = device.command(json.dumps({"cmd": "screen"})).get("template") != "transaction"

    psbt = long_psbt(core)
    fee = round(core.ask("analyzepsbt", psbt)["fee"] * 1e8)
    events, _ = device.ask(json.dumps({"cmd": "host", "request": "sign " + psbt}), 120)
    taps = 0
    while (device.screen or {}).get("template") != "transaction":
        host = [event for event in events if event.get("event") == "host"]
        if host or taps >= 8:
            raise JourneyError(f"the review was not shown: {host or device.screen}")
        events, _ = device.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 120)
        taps += 1

    # half a screen at a time, until the page is at its end
    first = take("00")
    screens = record["screens"]
    checks["the_first_screen_holds_22_rows"] = len(first["rows"]) == 22
    checks["the_first_screen_holds_no_fee_line"] = not any("satoshi" in row.lower() for row in first["rows"])
    ended = False
    while not ended and len(screens) < 20:
        ack = slide(STEP)
        if ack.get("ok") is False:
            record["at_the_end"] = ack
            ended = True
            break
        before = screens[-1]
        screen = take(f"{len(screens):02d}")
        moved = ack.get("moved")
        checks[f"slide_{len(screens) - 1:02d}_moves_whole_rows"] = isinstance(moved, int) and 0 < moved <= STEP
        checks[f"screens_{len(screens) - 2:02d}_and_{len(screens) - 1:02d}_agree_on_their_overlap"] = (
            isinstance(moved, int) and shared(before, screen, moved, len(screen["rows"]))
        )
    last = screens[-1]
    checks["more_than_two_screens"] = len(screens) > 4
    checks["the_last_screen_holds_the_fee_line"] = any(
        "satoshi" in row.lower() and str(fee) in row for row in last["rows"]
    )
    read = [amount for screen in screens for _, amount in screen["amounts"]]
    wanted = [f"{0.005 + (at + 1) * 1e-8:.8f}" for at in range(PAYMENTS)]
    checks["every_payment_is_read"] = all(amount in read for amount in wanted)
    # the payments stand on the page in the order of their amounts, wherever the change stands
    seen: set[str] = set()
    checks["the_payments_are_read_in_their_order"] = [amount for amount in read if amount in wanted and not (amount in seen or seen.add(amount))] == wanted
    checks["at_an_end_the_slide_is_refused"] = record.get("at_the_end", {}).get("error") == "the page is at that end"
    ack = slide(0)
    checks["a_slide_without_rows_is_refused"] = ack.get("ok") is False and "rows" in str(ack.get("error"))
    # the way back, over the last slide too, reads what the screen before the last one
    # but one read (the last slide was shorter than a step)
    was = screens[-3] if len(screens) >= 3 else {"amounts": None}
    back = STEP + (record["slides"][-3]["ack"].get("moved") or 0)
    ack = slide(-back)
    checks["the_way_back_moves_its_rows"] = ack.get("moved") == -back
    screen = take("back")
    checks["the_way_back_reads_what_was_read"] = screen["amounts"] == was["amounts"]
    checks["a_slide_asks_the_host_for_nothing"] = not any(said["host"] for said in record["slides"])
    # the request is still open: Cancel answers the host, and nothing was signed
    events, _ = device.ask(json.dumps({"cmd": "click", "text": "Cancel"}), 120)
    host = [event for event in events if event.get("event") == "host"]
    checks["nothing_was_confirmed"] = bool(host) and host[-1].get("result") == "error: User cancelled"
    record["fee"] = fee
    record["amounts_read"] = len(set(read))
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_generate(device: Device, core: Core | None, out: Path) -> dict:
    """A key made on the device, from what the panel shows to a signature Core accepts. What
    the panel shows is read against the key the device says it holds; where nothing the lines
    read derives to it, the journey fails on that, and the key is still asked of the device
    and judged by Core."""
    record = {"name": "generate"}
    began = time.monotonic()
    device.fresh()
    pin_and_enter(device, "Generate new key")
    picture = device.picture("recovery-phrase")
    record["picture"] = picture.name if picture else None
    device.command(json.dumps({"cmd": "click", "text": DONE}))
    said = key_of(device)
    words = None
    try:
        if picture is None:
            raise JourneyError("the panel with the words could not be read")
        read = words_on(picture, said["fingerprint"])
        words = " ".join(read["words"])
        record["words"] = read["words"]
        record["read"] = read["read"]
        record["whole"] = read.get("whole")
        record["settled_by_the_checksum"] = read.get("settled_by_the_checksum")
    except JourneyError as error:
        record["reading"] = f"{error}"
    if words is not None:
        record["export"] = journey_export(device, words)
    fingerprint, xpub = account_of(words) if words is not None else (None, None)
    record["checks"] = {
        "the_words_on_the_panel_are_read": words is not None,
        "fingerprint_is_derived_from_the_words": fingerprint == said["fingerprint"],
        "xpub_is_derived_from_the_words": xpub == said["xpub"],
        "the_code_on_the_panel_is_derived_from_the_words": record.get("export", {}).get("checks", {}).get(
            "the_code_is_the_origin_and_the_slip132_form", False
        ),
    }
    record["said"] = said
    if core is not None:
        record["funded"] = core.fund(said["fingerprint"], said["xpub"])
        record["signed"] = sign(device, core, record)
        record["checks"]["core_finalized"] = record["signed"]["complete"]
        record["checks"]["core_mempool"] = record["signed"].get("mempool", False)
        record["checks"]["core_mined"] = record["signed"].get("confirmations", 0) >= 1
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_again(device: Device, first: str) -> dict:
    """A key made a second time is another key: the entropy is not a constant."""
    record = {"name": "again"}
    began = time.monotonic()
    device.fresh()
    pin_and_enter(device, "Generate new key")
    device.command(json.dumps({"cmd": "click", "text": DONE}))
    said = key_of(device)
    record["said"] = said
    record["checks"] = {"another_key": said["fingerprint"] != first}
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def wallets_named(answer: str) -> list[str]:
    """The wallets a `listwallets` answer names; nothing where it names none (a refusal)."""
    try:
        named = json.loads(answer)
    except ValueError:
        return []
    return [str(one) for one in named] if isinstance(named, list) else []


def refused(answer: str | None, *of_the_key: str) -> bool:
    """Whether what the device answered a request of the host is its refusal: an answer of an
    error, and nothing of the key in it."""
    said = str(answer or "")
    return said.startswith("error") and not any(secret and secret in said for secret in of_the_key)


def words_in(image: Path, words: str) -> bool:
    """Whether the card holds the phrase of the key in plaintext, as the bytes of the image say
    (the words in a line, or one under the other)."""
    held = image.read_bytes().lower()
    return words.lower().encode() in held or words.lower().replace(" ", "\n").encode() in held


def host_asking_the_user(device: Device, request: str, taps_allowed: int = 3) -> str:
    """A request of the host the device asks the user about (`Confirm`), driven to its answer
    as a user would. Said: what the device answered."""
    events, _ = device.ask(json.dumps({"cmd": "host", "request": request}), 60)
    taps = 0
    while not any(event.get("event") == "host" for event in events):
        if taps >= taps_allowed:
            raise JourneyError(f"{taps_allowed} taps of Confirm, and {request.split()[0]} is still not answered")
        events, _ = device.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 60)
        taps += 1
    return [event["result"] for event in events if event.get("event") == "host"][-1]


def asked_while_closed(device: Device, requests: tuple[str, ...]) -> dict:
    """What a device that has not its PIN yet answers the host: one request after another, each
    with the screens that opened for it (a panel is written down where one opens, and closed
    with `Cancel`). Said, per request: the answer, how many screens opened, and the last of them."""
    asked: dict = {}
    for request in requests:
        events, _ = device.ask(json.dumps({"cmd": "host", "request": request}), 30)
        answers = [event for event in events if event.get("event") == "host"]
        screens = [event for event in events if event.get("event") == "screen"]
        said = {"answer": answers[-1].get("result") if answers else None, "screens": len(screens),
                "last_screen": screens[-1].get("screen") if screens else None}
        popup = bool(screens) and bool(screens[-1].get("popup"))
        if popup:
            said["picture"] = str(device.picture("closed-" + request.split()[0]) or "")
        # whatever came of it is closed, a tap of Cancel at a time
        while popup:
            events, _ = device.ask(json.dumps({"cmd": "click", "text": "Cancel"}), 30)
            screens = [event for event in events if event.get("event") == "screen"]
            popup = bool(screens) and bool(screens[-1].get("popup")) and not any(e.get("event") == "host" for e in events)
        asked[request] = said
    return asked


def no_key_asked_before_the_pin(crypto: dict) -> bool:
    return set(crypto) <= {"is_locked"}


def journey_power_cycle(device: Device, core: Core | None, image: Path, words: str) -> dict:
    """A power cycle (#334): the device is stopped abruptly and started again on the same card.
    Before: a fresh card, the key recovered, a wallet registered with the device and with Core,
    a coin at the account's first address, a transaction of it built by Core, and a name given
    to the device. The power is lost (`Device.lose_power`: the process killed where it stands,
    nothing asked of it). Then the device is started again on the same card image, and:

    - the panel asks the PIN (`PinScreen`), and `!identity` says what it said before;
    - before the PIN, every request of the host is answered with the refusal of the model and
      nothing of the key (the fingerprint, the master public key, the wallets, the name, and
      the transaction of Core: `INV.host-off-until-pin`), and no screen opens over the PIN pad;
    - the card holds the words of the key nowhere in plaintext;
    - after the PIN, the words entered again give the same key, and the transaction that was
      refused before the PIN is signed by it and mined by Core (the refusal of
      `INV.locked-answers-nothing`, at a start).

    What the port keeps over the cycle is asked, not assumed: the PIN, the registered wallet,
    the name of the device, and a key offered from what was stored. The PIN is kept since #384:
    the loopback keeps its keystore at rest on an image of the flash (`--flash`, the keystore
    of the board), the pad asks for the PIN set before, and it is typed once (`enter_the_pin`).
    The wallets the host brought and the name are the card's since #338, step (a); a key is
    not saved to the internal flash from any screen yet (slice S7). Nothing of this journey is
    known (`KNOWN` is empty): every check counts.

    The mutant: the power is lost again, and an empty card is in the slot at the start (the
    file replaced, so it is another file). With it the registered wallet is gone: where the
    wallet is kept at all, it is the card that keeps it, not the process.

    The loopback alone: the device is a process there, and its card is an image of the host."""
    record = {"name": "power-cycle", "checks": {}}
    began = time.monotonic()
    checks = record["checks"]
    if core is None:
        record["error"] = "the signature after the power cycle is judged by Bitcoin Core: the journey needs it"
        return record
    fingerprint, xpub = account_of(words)
    name = "Power cycle"
    screen = lambda: device.command(json.dumps({"cmd": "screen"}))  # noqa: E731
    click = lambda text: device.command(json.dumps({"cmd": "click", "text": text}))  # noqa: E731
    pin = lambda: enter_the_pin(device)  # noqa: E731
    on_card = lambda: {entry.name: entry.size for entry in sdcard.list_(image)}  # noqa: E731

    def recover() -> None:
        click("Enter recovery phrase")
        device.command(json.dumps({"cmd": "mnemonic", "value": words}))
        click(DONE)

    # before the power is lost: a fresh card, the key, the wallet, the coin, the name
    sdcard.make(image)
    record["boot_seconds"] = round(device.fresh(), 3)
    unlock_with(device, words)
    record["register"] = journey_register(device, core, fingerprint, words, wallet="power_cycle")
    checks.update({f"register: {key}": ok for key, ok in record["register"]["checks"].items()})
    # a wallet made on the device from its own key: Native Segwit on account 1 (m/84h/1h/1h)
    click("Master public keys")
    click("Change account number")
    device.command(json.dumps({"cmd": "key", "value": "1"}))
    device.command(json.dumps({"cmd": "key", "value": OK}))
    click("Single key")
    click("\uf067 Create wallet")
    click("Native Segwit")
    device.command(json.dumps({"cmd": "type", "value": "OnDevice"}))
    device_confirm = click(DONE)
    record["device_wallet_confirm"] = {
        "title": device_confirm.get("title"),
        "labels": device_confirm.get("labels"),
        "picture": (device.picture("wallet-on-device-confirm") or Path()).name,
    }
    checks["the_device_wallet_shows_its_policy"] = device_confirm.get("labels") == ["Policy: Native Segwit, single key"]
    click("Confirm")
    click(BACK)
    record["label"] = host_asking_the_user(device, f"setlabel {name}")
    key = key_of(device)
    before = {
        "identity": device.control("!identity"),
        "status": device.control("!status"),
        "key": key,
        "wallets": wallets_named(device.host("listwallets")),
        "label": device.host("getlabel"),
        "card": on_card(),
    }
    record["before"] = before
    checks["the_name_was_taken"] = before["label"] == name == record["label"]
    # a coin of the device's own account for after the cycle (the coin of the registration was
    # spent): its transaction is asked of the device before the PIN, and signed after, within
    # the wallet the device makes itself from the key
    record["funded"] = core.fund(fingerprint, xpub)
    psbt = core.psbt()
    record["request_bytes"] = len(psbt)

    # the power is lost, and the device is started again on the same card
    record["stop"] = device.lose_power()
    checks["the_stop_is_abrupt"] = record["stop"]["signal"] == signal.SIGKILL and record["stop"]["gone"]
    held = image_key(image)
    checks["the_card_holds_the_words_of_the_key_nowhere_in_plaintext"] = not words_in(image, words)
    record["card_after_the_stop"] = on_card()
    record["boot_seconds_after"] = round(device.fresh(), 3)
    card = next((arg for arg in device.port.child.args if arg.startswith("--sd=")), None)
    checks["the_device_starts_on_the_same_card"] = image_key(image) == held and card == f"--sd={image}"

    first = screen()
    after = {"identity": device.control("!identity"), "status": device.control("!status")}
    record["after"] = after
    record["picture"] = (device.picture("power-cycle-pin") or Path()).name
    after["first_screen"] = {"screen": first.get("screen"), "title": first.get("title")}
    checks["asks_for_the_pin"] = "PinScreen" in str(first.get("screen"))
    checks["the_identity_is_the_one_of_before"] = after["identity"] == before["identity"]
    asked = asked_while_closed(device, ("fingerprint", f"xpub {path_text(ACCOUNT)}", "listwallets", "getlabel", "sign " + psbt))
    record["asked_before_the_pin"] = asked
    for request, said in asked.items():
        checks[f"before_the_pin_{request.split()[0]}_is_refused"] = refused(said["answer"], fingerprint, xpub)
    checks["no_screen_opens_over_the_pin_pad"] = all(said["screens"] == 0 for said in asked.values())
    after["status"] = device.control("!status")
    # what the console says of the key: `!status` counts what the wallet was asked so far. Before
    # the PIN nothing of a key may be asked: no key was loaded, no fingerprint, no key, no
    # signature, and no phrase (#356; the wallet may say at most whether it is locked)
    checks["no_key_was_loaded_before_the_pin"] = no_key_asked_before_the_pin(after["status"].get("crypto") or {})

    # after the PIN: the init menu, the words again, the same key, and the transaction signed.
    # The PIN is the one set before, and it is typed once: a start asks for it, not for a new one
    after["pin_entries"] = pin()
    menu = screen()
    after["menu"] = [button.get("text") for button in menu.get("buttons") or []]
    recover()
    said = key_of(device)
    after["key"] = said
    checks["the_same_key_from_the_words_again"] = said == key == {"fingerprint": fingerprint, "xpub": xpub}
    after["wallets"] = wallets_named(device.host("listwallets"))
    after["label"] = device.host("getlabel")
    # the transaction of the wallet registered before the cycle, asked of the device now
    core.fund(fingerprint, record["register"]["code"], path=ACCOUNT, wallet="power_cycle")
    try:
        after["signed_for_the_registered_wallet"] = sign(device, core, {}, psbt=core.psbt())
    except JourneyError as error:
        after["signed_for_the_registered_wallet"] = f"{error}"
    # the transaction of the wallet made on the device before the cycle
    _, xpub1 = account_of(words, (84, 1, 1))
    core.fund(fingerprint, xpub1, path=(84, 1, 1))
    try:
        after["signed_for_the_device_wallet"] = sign(device, core, {}, psbt=core.psbt())
    except JourneyError as error:
        after["signed_for_the_device_wallet"] = f"{error}"
    core.wallet = record["funded"]["wallet"]
    kept = {
        "the_pin_set_before_is_the_one_asked_for": str(first.get("title") or "").startswith("Enter your PIN"),
        "the_pin_is_typed_once": after["pin_entries"] == 1,
        "the_registered_wallet_is_kept": "Registered" in after["wallets"],
        "the_registered_wallet_signs_again": isinstance(after["signed_for_the_registered_wallet"], dict)
        and after["signed_for_the_registered_wallet"].get("complete") is True,
        "the_device_wallet_is_kept": "OnDevice" in after["wallets"],
        "the_device_wallet_signs_again": isinstance(after["signed_for_the_device_wallet"], dict)
        and after["signed_for_the_device_wallet"].get("complete") is True,
        "the_name_of_the_device_is_kept": after["label"] == name,
    }
    record["kept"] = kept
    checks.update(kept)
    record["signed"] = sign(device, core, record, psbt=psbt)
    checks["core_finalized"] = record["signed"]["complete"]
    checks["core_mempool"] = record["signed"].get("mempool", False)
    checks["core_mined"] = record["signed"].get("confirmations", 0) >= 1

    # the mutant: the power is lost again, and an empty card is in the slot at the start
    record["mutant_stop"] = device.lose_power()
    empty = image.with_name("empty.img")
    sdcard.make(empty)
    os.replace(empty, image)
    another = image_key(image)
    record["mutant_card"] = on_card()
    record["boot_seconds_mutant"] = round(device.fresh(), 3)
    first = screen()
    pin()
    recover()
    mutant = {
        "key": key_of(device),
        "wallets": wallets_named(device.host("listwallets")),
        "label": device.host("getlabel"),
        "asks_for_the_pin": "PinScreen" in str(first.get("screen")),
        "first_screen": first.get("title"),
    }
    record["mutant"] = mutant
    checks["the_mutant_starts_on_another_card"] = another != held and image_key(image) == another
    checks["the_mutant_asks_for_the_pin"] = mutant["asks_for_the_pin"]
    checks["with_an_empty_card_the_registered_wallet_is_gone"] = "Registered" not in mutant["wallets"]
    checks["with_an_empty_card_the_device_wallet_is_gone"] = "OnDevice" not in mutant["wallets"]
    checks["it_is_the_card_that_keeps_the_wallet"] = (
        kept["the_registered_wallet_is_kept"]
        and "Registered" not in mutant["wallets"]
        and kept["the_device_wallet_is_kept"]
        and "OnDevice" not in mutant["wallets"]
    )
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_reset(device: Device) -> dict:
    """After a reset the device is fresh: nothing of the key is kept, and a device without a
    PIN is closed to its host: the words of an import are refused, and no screen opens over
    the PIN pad (since #147; before it, the request of the host opened its panel here)."""
    record = {"name": "reset"}
    began = time.monotonic()
    record["boot_seconds"] = round(device.fresh(), 3)
    first = device.command(json.dumps({"cmd": "screen"}))
    locked = device.host("fingerprint")
    record["first_screen"] = first.get("screen")
    record["said"] = {"fingerprint": locked}
    # the words of the host, asked of a device that has no PIN and no key: those of the public
    # vector, nobody's. Nobody taps: a panel is written down as what the host opened, and the
    # journey goes on (the next one starts from a reset).
    asked: dict = {}
    try:
        events, _ = device.ask(json.dumps({"cmd": "host", "request": "bip39: " + TEST_WORDS}), 15)
        answers = [event for event in events if event.get("event") == "host"]
        screens = [event for event in events if event.get("event") == "screen"]
        asked = {"answer": answers[-1].get("result") if answers else None, "screens": len(screens),
                 "last_screen": screens[-1].get("screen") if screens else None}
    except JourneyError as error:
        # no answer came in time: the request waited for a tap on a panel
        asked = {"answer": None, "error": f"{error}"}
    record["the_words_of_the_host"] = asked
    after = device.command(json.dumps({"cmd": "screen"}))
    record["checks"] = {
        "asks_for_a_pin": "PinScreen" in str(first.get("screen")),
        "nothing_of_a_key_is_answered": locked.startswith("error"),
        "the_words_of_the_host_are_refused_without_a_pin": str(asked.get("answer") or "").startswith("error")
        and asked.get("screens") == 0,
        "no_screen_opens_over_the_pin_pad": "PinScreen" in str(after.get("screen")),
    }
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_card(device: Device, image: Path, words: str, out: Path) -> dict:
    """What the card holds. A fresh image goes in the slot and the device starts over with it;
    one save of each kind is driven; then the card is read back from the host with the DOS
    tools and held against the files the legacy writes for the same words. Nothing of the
    reading is the port: a success screen is not taken for a file.

    The journey needs the backend of the card behind the `Storage` seam of the model. On the
    loopback that is the image of the host (`--sd`); on a board it is the driver of the slot,
    which is not built, so the journey runs on the loopback alone (`--card`)."""
    record = {"name": "card", "checks": {}}
    began = time.monotonic()
    sdcard.make(image)
    device.fresh()
    click = lambda text: device.command(json.dumps({"cmd": "click", "text": text}))  # noqa: E731
    screen = lambda: device.command(json.dumps({"cmd": "screen"}))  # noqa: E731
    card_drives.unlocked(click, device.command, words, screen)
    said = device.control("!identity")
    status = device.control("!status")
    alerts = card_drives.every_save(click, device.command, screen, TEST_FINGERPRINT, words.split()[0])
    record["alerts"] = {name: [alert.get("title"), alert.get("message")] for name, alert in alerts.items()}
    try:
        legacy = legacy_files.Legacy()
    except (FileNotFoundError, ImportError, OSError) as error:
        record["error"] = f"the legacy cannot say what it writes: {error}"
        record["seconds"] = round(time.monotonic() - began, 3)
        return record
    wanted = legacy_files.files_of(words)
    held = {entry.name: entry.size for entry in sdcard.list_(image)}
    # what the card holds goes with the evidence of the run: the words of the test mnemonic,
    # as the legacy exports them in plaintext
    (out / "card").mkdir(exist_ok=True)
    for name in wanted:
        (out / "card" / name).write_bytes(sdcard.cat(image, name))
    record["files"] = sorted(held)
    expected_alerts = card_drives.expected_alerts(TEST_FINGERPRINT, words.split()[0])
    record["checks"] = {
        "the_device_says_a_card_is_there": status.get("sd") is True,
        "the_storage_behind_the_seam_is_an_image": said.get("storage") == "image",
        "the_files_are_the_legacy_s_under_its_names": held == {name: len(content) for name, content in wanted.items()},
        "the_bytes_are_the_legacy_s": all(sdcard.cat(image, name) == content for name, content in wanted.items()),
        "every_alert_has_the_title_and_message_of_the_legacy": (
            set(alerts) == set(expected_alerts)
            and all(
                (alert.get("title"), alert.get("message")) == expected_alerts[name]
                for name, alert in alerts.items()
            )
        ),
        "no_alert_prints_an_unresolved_template": all(
            "{{" not in (alert.get("title") or "") and "{{" not in (alert.get("message") or "")
            for alert in alerts.values()
        ),
        "the_volume_is_clean": sdcard.fsck(image)[0] == 0,
    }
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


# The card as a host (#136): what wallet software leaves on a card. The request in a `.psbt`
# file, as Specter-DIY asks wallet software to write it (base64, no line break); a request that
# needs no screen; and a file of a kind the legacy does not list.
SD_HOST_REQUEST = "sparrow.psbt"
SD_HOST_PLAIN = "fingerprint.txt"
SD_HOST_IGNORED = "notes.md"


def journey_sd_host(device: Device, core: Core | None, image: Path, words: str, out: Path) -> dict:
    """The card as a host (#136). A fresh image goes in the slot with what wallet software
    leaves on a card; the device starts over with it and the test vector is recovered. From the
    main menu `Open SD card file` lists the files of the card, a file is run as a request of the
    host and reviewed and confirmed on the device as over USB, and the answer is written next to
    the file it came from under the name the legacy gives it. A file that is there already is
    asked about first. Nothing of it takes the device's word for itself:

    - the list is the one `SDHost.select_file` of the legacy makes of the same card, run under
      CPython (`legacy_files.CardHost`): its title, its sections, its buttons, its names cut as
      the legacy cuts them;
    - the names of the answers are `completed_filename` of the legacy, and every prompt is the
      text `send_data` of the legacy asks for the same answer;
    - what is on the card at the end is what the legacy has on its own card after the same
      taps: the same names and the same bytes;
    - the signature in the file is judged by Core from the bytes the DOS tools read off the
      image: finalized, taken to the mempool, mined;
    - a card without a file of the allowed kinds raises in the legacy: the alert of the device
      says what the error of the legacy says.

    As the journey of the card, it needs the image of the host behind the `Storage` seam of the
    model: the loopback alone."""
    record = {"name": "sd-host", "checks": {}}
    began = time.monotonic()
    if core is None:
        record["error"] = "the file the device writes is judged by Bitcoin Core: the journey needs it"
        return record
    try:
        legacy = legacy_files.Legacy()
    except (FileNotFoundError, ImportError, OSError) as error:
        record["error"] = f"the legacy cannot say what it does with a card: {error}"
        return record
    core.fund(TEST_FINGERPRINT, TEST_XPUB)
    request = core.psbt()
    files = {SD_HOST_REQUEST: request.encode(), SD_HOST_PLAIN: b"fingerprint", SD_HOST_IGNORED: b"a file of a kind the legacy does not list"}

    def fresh() -> None:
        """The image made over with `files`, and the device started over with it, up to its
        main menu with the test vector."""
        sdcard.make(image)
        for name, content in files.items():
            sdcard.put(image, name, content)
        device.fresh()
        tap = lambda text: device.command(json.dumps({"cmd": "click", "text": text}))  # noqa: E731
        screen = lambda: device.command(json.dumps({"cmd": "screen"}))  # noqa: E731
        card_drives.unlocked(tap, device.command, words, screen)

    fresh()
    click = lambda text: device.command(json.dumps({"cmd": "click", "text": text}))  # noqa: E731
    said = device.control("!identity")
    status = device.control("!status")
    texts = lambda shown: [button.get("text") for button in shown.get("buttons") or []]  # noqa: E731
    on_card = lambda: {entry.name: entry.size for entry in sdcard.list_(image)}  # noqa: E731
    read = lambda name: sdcard.cat(image, name)  # noqa: E731

    def asks(shown: dict, asked: tuple) -> bool:
        """Whether a prompt of the device is the one the legacy asks: a title and a message."""
        return (shown.get("title"), shown.get("message")) == asked

    # the legacy on the same card, and the same taps
    oracle = legacy_files.CardHost(legacy, files, TEST_FINGERPRINT)
    wanted = oracle.select_file()
    if not isinstance(wanted, dict):
        raise JourneyError(f"the legacy shows no list for a card that holds a PSBT: {wanted}")
    listing = click("Open SD card file")
    record["list"] = {"title": listing.get("title"), "labels": listing.get("labels"), "buttons": texts(listing)}
    back = click("Cancel")
    record["checks"] = {
        "the_device_says_a_card_is_there": status.get("sd") is True,
        "the_storage_behind_the_seam_is_an_image": said.get("storage") == "image",
        "the_list_is_the_one_the_legacy_makes_of_the_card": (
            listing.get("title") == wanted["title"]
            and listing.get("labels") == [text.upper() for value, text in wanted["buttons"] if value is None]
            and texts(listing) == [text for value, text in wanted["buttons"] if value is not None] + [wanted["last"][1]]
        ),
        "cancel_on_the_list_writes_nothing": (
            card_drives.main_menu(back) and on_card() == {name: len(content) for name, content in files.items()}
        ),
    }

    # a request that needs no screen: the answer is written at once under the name of the
    # legacy, and asked about where a file of that name is there already
    answer = device.host("fingerprint").encode()
    plain = oracle.completed_filename(SD_HOST_PLAIN)
    oracle.request_of(SD_HOST_PLAIN)
    prompts = oracle.send(answer)
    click("Open SD card file")
    saved = click(SD_HOST_PLAIN)
    back = click("Cancel")
    record["checks"]["the_answer_is_written_at_once_as_the_legacy_names_and_tells_of_it"] = (
        len(prompts) == 1
        and asks(saved, prompts[0])
        and read(plain) == answer
        and card_drives.main_menu(back)
    )
    kept = read(plain)
    oracle.request_of(SD_HOST_PLAIN)
    prompts = oracle.send(answer, False)
    click("Open SD card file")
    asked = click(SD_HOST_PLAIN)
    back = click("Cancel")
    record["checks"]["a_file_that_is_there_already_is_asked_about_and_cancel_leaves_it"] = (
        len(prompts) == 1
        and asks(asked, prompts[0])
        and texts(asked) == ["Cancel", "Confirm"]
        and read(plain) == kept
        and oracle.card.get(plain) == kept
        and card_drives.main_menu(back)
    )
    oracle.request_of(SD_HOST_PLAIN)
    prompts = oracle.send(answer, [True, False])
    click("Open SD card file")
    asked = click(SD_HOST_PLAIN)
    written = click("Confirm")
    back = click("Cancel")
    record["checks"]["confirm_writes_over_it_and_tells_of_the_write"] = (
        len(prompts) == 2
        and asks(asked, prompts[0])
        and asks(written, prompts[1])
        and read(plain) == answer
        and card_drives.main_menu(back)
    )

    # the PSBT: reviewed and confirmed on the device, and the answer written next to it
    record["request_the_legacy_makes"] = len(oracle.request_of(SD_HOST_REQUEST))
    signed = oracle.completed_filename(SD_HOST_REQUEST)
    click("Open SD card file")
    review = click(SD_HOST_REQUEST)
    record["review"] = {
        "template": review.get("template"),
        "title": review.get("title"),
        "popup": review.get("popup"),
        "picture": (device.picture("sd-host-review") or Path()).name,
    }
    saved = click("Confirm")
    on_the_card = on_card()
    if signed not in on_the_card:
        raise JourneyError(f"the card holds no {signed} after the confirmation: {sorted(on_the_card)}")
    signature = read(signed)
    oracle.request_of(SD_HOST_REQUEST)
    prompts = oracle.send(signature, False)
    record["checks"].update({
        "the_file_opens_as_a_request_reviewed_on_the_device": (
            review.get("template") == "transaction"
            and str(review.get("title") or "").startswith("Inputs:")
            and review.get("popup") is False
        ),
        "the_answer_is_written_next_to_the_request_as_the_legacy_names_and_tells_of_it": (
            len(prompts) == 1 and asks(saved, prompts[0]) and read(SD_HOST_REQUEST) == request.encode()
        ),
    })
    # the code of what was saved, as the legacy offers it (`_show_qr`, src/hosts/sd.py:165)
    forms = click("Confirm")
    code = click("Text")
    back = click("Close")
    record["checks"]["the_prompt_offers_the_code_of_the_psbt"] = (
        forms.get("title") == "What format to use?"
        and code.get("template") == "qr_alert"
        and code.get("title") == "Transaction is signed!"
        and card_drives.main_menu(back)
    )
    (out / "sd-host").mkdir(exist_ok=True)
    (out / "sd-host" / signed).write_bytes(signature)
    judged = core.judge(signature.decode())
    record["judged"] = judged
    record["checks"]["core_finalized"] = judged["complete"]
    record["checks"]["core_mempool"] = judged.get("mempool", False)
    record["checks"]["core_mined"] = judged.get("confirmations", 0) >= 1

    # what is on the card is what the legacy has on its own after the same taps, and the volume is clean
    record["files"] = sorted(on_card())
    record["checks"]["the_card_is_the_legacy_s_after_the_same_taps"] = on_card() == {
        name: len(content) for name, content in oracle.card.items()
    } and all(read(name) == content for name, content in oracle.card.items())
    record["checks"]["the_volume_is_clean"] = sdcard.fsck(image)[0] == 0

    # a card without a file the legacy lists: its error, on the device
    files = {SD_HOST_IGNORED: b"a file of a kind the legacy does not list"}
    bare = legacy_files.CardHost(legacy, files, TEST_FINGERPRINT).select_file()
    if not isinstance(bare, str):
        raise JourneyError(f"the legacy shows a list for a card without a file of the allowed kinds: {bare}")
    fresh()
    alert = click("Open SD card file")
    closed = click("OK")
    record["alert"] = {
        "title": alert.get("title"),
        "message": alert.get("message"),
        "picture": (device.picture("sd-host-no-files") or Path()).name,
    }
    record["checks"]["a_card_without_a_file_is_the_error_of_the_legacy"] = (
        (alert.get("title"), alert.get("message")) == ("Host error", bare) and card_drives.main_menu(closed)
    )
    record["seconds"] = round(time.monotonic() - began, 3)
    return record


def journey_qr_sign(
    device: Device,
    core: Core | None,
    out: Path,
    formats: tuple[str, ...] | None = None,
    via: str = "console",
) -> dict:
    """The camera as a host, end to end (#294): the wallet shows a PSBT of Core as codes made
    by the encoders of the legacy (Text, Legacy BC-UR, Crypto-psbt), the device reads them,
    the review is confirmed, the wallet reads the signed transaction back from the panel with
    `zbarimg` and `zxing-cpp` and assembles it without a line of the port, the Text answer is
    the same bytes as `sign` over the console, and Core finalizes, broadcasts and mines it.
    The codes reach the device through the `qr` line of the console, or, with `via="scanner"`,
    through the source of codes the loopback was started with (`--scanner=`): the arm the
    firmware's loop has for a frame of the module, run on the host."""
    import qr_sign
    import scanner_source

    source = None
    if via == "scanner":
        address = scanner_of(device)
        if address is None:
            raise JourneyError("--journey qr-sign --via scanner is for the loopback with its source of codes on a "
                               f"port: the device was not started with {SCANNER_FLAG}=<host>:<port>")
        source = scanner_source.Source(address)
    return qr_sign.run_journey(
        device,
        core,
        out,
        TEST_FINGERPRINT,
        TEST_XPUB,
        formats=formats if formats is not None else qr_sign.FORMATS,
        via=via,
        source=source,
    )


def wire_of(device: Device) -> str | None:
    """The address of the device's wire, `HOST:PORT`: the one its loopback was started with
    (`--usb=`, `rust/board/README.md`, "The wire of Specter-DIY on a port"), read from the
    command it runs with. None for a device that has no wire on a port: a board."""
    port = device.port
    argv = getattr(getattr(port, "child", None), "args", None) or []
    found = next((arg for arg in argv if isinstance(arg, str) and arg.startswith(USB_FLAG + "=")), None)
    return found.split("=", 1)[1] if found else None


def scanner_of(device: Device) -> str | None:
    """The address of the device's source of codes, `HOST:PORT`: the port its loopback reads
    codes from (`--scanner=`, `rust/board/README.md`, "The scanner of the camera host"), read
    from the command it runs with. None for a device that has none: a board reads codes with its
    module, and a loopback started without the argument has no source."""
    port = device.port
    argv = getattr(getattr(port, "child", None), "args", None) or []
    found = next((arg for arg in argv if isinstance(arg, str) and arg.startswith(SCANNER_FLAG + "=")), None)
    return found.split("=", 1)[1] if found else None


def journey_usb_sign(device: Device, core: Core | None, out: Path) -> dict:
    """The wire as a host, end to end (#333): a PSBT of Core goes in by the wire of the
    device in the framing of the legacy, the user refuses it once and then confirms it on the
    panel (tapped on the console, as the other journeys tap), the signed transaction is read
    back from the wire to its end of a line, Core finalizes, broadcasts and mines it, and it
    is the same bytes as `sign` over the console gives."""
    import usb_sign

    wire = wire_of(device)
    if wire is None:
        raise JourneyError("--journey usb-sign is for the loopback with its wire on a port: the device "
                           "was not started with --usb=<host>:<port>")
    return usb_sign.run_journey(
        device, core, out, usb_sign.address_of(wire), TEST_FINGERPRINT, TEST_XPUB
    )


def passed(record: dict) -> bool:
    """A journey passes when it has checks, none of them fails, and nothing went wrong on the way."""
    checks = record.get("checks") or {}
    return "error" not in record and "known" not in record and "stale_known" not in record and all(checks.values())


# The journeys that began as probes of the port's defects. Each is among the journeys of a
# run, and each can be run alone after a recovered key (`--probe`). KNOWN says of a journey
# the defect the port still has: it fails as known, and does not count against the run, until
# the day it passes (the output says so, and its line goes from here). FIXED says which pull
# request took each of the others.
def a_transaction_of_the_device(core: Core | None) -> str | None:
    """A transaction of the device's account with a coin of its own to spend: what is asked
    of a locked device."""
    if core is None:
        return None
    core.fund(TEST_FINGERPRINT, TEST_XPUB)
    return core.psbt()


PROBES = {
    # the export of the account's key alone too: it judges the form of the code on the panel (#199)
    "export": lambda device, core: journey_export(device, TEST_WORDS),
    "session": lambda device, core: journey_session(device, a_transaction_of_the_device(core)),
    "export-more": lambda device, core: journey_export_more(device, TEST_WORDS),
    "derivation": lambda device, core: journey_derivation(device, TEST_WORDS),
    "passphrase": lambda device, core: journey_passphrase(device, TEST_WORDS),
    # the review longer than two screens, slid by the console and read from the framebuffer (#144)
    "slide": lambda device, core: journey_slide(device, core),
    # the card as a host, with the image of the run in the slot (#136)
    "sd-host": lambda device, core: journey_sd_host(device, core, device.out / "card.img", TEST_WORDS, device.out),
    # the camera as a host, end to end in the three legacy QR forms (#294)
    "qr-sign": lambda device, core: journey_qr_sign(device, core, device.out),
    # the device stopped abruptly and started again on the same card, with the image of the run (#334)
    "power-cycle": lambda device, core: journey_power_cycle(device, core, device.out / "card.img", TEST_WORDS),
    # the wire as a host, end to end: in by the wire, confirmed on the panel, back by the wire (#333)
    "usb-sign": lambda device, core: journey_usb_sign(device, core, device.out),
}
# the journeys that need the card of the run in the slot of the loopback, alone or with `--card`
CARD_PROBES = ("sd-host", "power-cycle")
# A journey whose checks on one defect the port still has fail as known: those checks do not
# count against the run while at least one of them fails; any other check of the journey that
# fails is a FAIL, and when none of the known checks fail the entry is stale and the run fails
# so a `KNOWN` entry cannot outlive its defect. The defect is named per journey, with its checks.
# No journey is known: the last was `power-cycle` (the PIN was not kept over a start), taken off
# by #384, the keystore at rest on the flash of the loopback.
KNOWN: dict[str, dict] = {}


def known_defect(name: str, record: dict) -> bool:
    """Whether a journey that did not pass fails on the defect `KNOWN` names for it alone: the
    checks that fail are among the defect's own, and nothing went wrong on the way. Anything
    else that fails is a FAIL: the other checks of the journey, its invariants, keep counting."""
    known = KNOWN.get(name)
    if not known or "error" in record:
        return False
    failed = {key for key, value in (record.get("checks") or {}).items() if not value}
    return bool(failed) and failed <= set(known["checks"])


def known_is_stale(name: str, record: dict) -> bool:
    """Whether a journey named in `KNOWN` has none of its known checks failing: the defect is
    gone, and its `KNOWN` entry must be removed rather than outliving it."""
    known = KNOWN.get(name)
    if not known or "error" in record:
        return False
    checks = record.get("checks") or {}
    return bool(known["checks"]) and all(checks.get(key) is True for key in known["checks"])


def judge_probe(name: str, record: dict) -> str:
    """Set `ok` (and `known` or `stale_known`) on a probe record, and return its summary line.
    When none of the checks of a `KNOWN` entry fail, the record is neither `KNOWN FAIL` nor a
    silent `PASS`: it fails with a stale-`KNOWN` message so the run exits non-zero."""
    checks = record.get("checks", {})
    fixed = f" (a defect the port had, taken by {FIXED[name]})" if name in FIXED else ""
    failed = [key for key, value in checks.items() if not value]
    as_known = known_defect(name, record)
    stale = known_is_stale(name, record)
    record["ok"] = passed(record) and not stale
    if record["ok"]:
        return f"- {name}: PASS in {record.get('seconds', 0)} s{fixed}"
    if stale and not failed:
        note = f"KNOWN is stale: the defect of {name} is gone, remove its entry"
        record["stale_known"] = note
        return f"- {name}: FAIL in {record.get('seconds', 0)} s: {note}"
    if as_known:
        record["known"] = KNOWN[name]["why"]
        return (
            f"- {name}: KNOWN FAIL in {record.get('seconds', 0)} s, {len(failed)} of {len(checks)} checks fail "
            f"(a defect of the port): {', '.join(failed)}"
        )
    extra = f" (KNOWN is stale: the defect of {name} is gone, remove its entry)" if stale else ""
    if stale:
        record["stale_known"] = f"KNOWN is stale: the defect of {name} is gone, remove its entry"
    return (
        f"- {name}: FAIL in {record.get('seconds', 0)} s, {len(failed)} of {len(checks)} checks fail: "
        f"{', '.join(failed) or record.get('error')}{extra}"
    )


def run_ok(report: dict) -> bool:
    """Whether a run passed: no error, and every journey that is not a known failure passed."""
    return "error" not in report and all(
        j["ok"] for j in report["journeys"] + report.get("probes", []) if "known" not in j
    )


FIXED = {"session": "#40", "export-more": "#40", "derivation": "#42", "passphrase": "#51", "power-cycle": "#384"}


def run(args, port) -> dict:
    """The journeys on a console that is open, each judged, all of it written to `args.out`.
    A board whose boot report is still to come (`args.booted`) is read as it boots first.
    The console is closed at the end. Said: the report."""
    # the device of the loopback: with the real wallet where `--real` says so, with the card
    # of the run where `--card` or `CARD_PROBES` says so, and with the wire and the source of
    # codes it had
    def restart() -> LoopbackPort:
        more = ["--wallet=real"] if args.real else []
        if args.card or args.probe in CARD_PROBES:
            more.append(f"--sd={args.out / 'card.img'}")
        wire = wire_of(device)  # a device that starts over keeps the wire it had
        if wire is not None:
            more.append(f"--usb={wire}")
        source = scanner_of(device)  # and its source of codes
        if source is not None:
            more.append(f"{SCANNER_FLAG}={source}")
        more.append(flash_of(args))  # and its flash, with the PIN it keeps
        return LoopbackPort("regtest", more=more)

    device = Device(port, args.out, restart if args.loopback else None)
    core = None
    report = {
        "began": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "target": "loopback" if args.loopback else args.port,
        "journeys": [],
        "probes": [],
    }

    def done(record: dict, note: str = "") -> None:
        record["ok"] = passed(record)
        report["journeys"].append(record)
        print(f"- {record['name']}: {'PASS' if record['ok'] else 'FAIL'} in {record.get('seconds', 0)} s{note}", flush=True)

    def probe(name: str, device: Device, core: Core | None) -> dict:
        """One of the journeys that began as probes: on record like a journey, and said with
        the defect it fails on while that defect is KNOWN."""
        record = {"name": name, "checks": {}}
        report["journeys"].append(record)
        try:
            record.update(PROBES[name](device, core))
        except Exception as error:  # it goes on record whatever the device does
            record["error"] = f"{type(error).__name__}: {error}"
            record["where"] = traceback.format_exc().strip().splitlines()[-3]
        print(judge_probe(name, record), flush=True)
        return record

    try:
        if args.port and args.booted:
            if not wait_for_boot(device.port, 180.0):
                raise JourneyError("the board did not come up in 180 s")
        identity = device.control("!identity")
        report["identity"] = identity
        report["status_at_start"] = device.control("!status")
        checks = {name: name in identity for name in ("board", "wallet", "crypto", "entropy", "renderer")}
        if "image" in identity:
            report["image_expected"] = image_identity(args.image) if args.image else None
            checks["unit_agrees_with_the_model"] = identity.get("image_unit") == "PASS"
            if report["image_expected"] is not None:
                checks["image_is_the_file"] = (
                    identity["image"].get("bytes") == report["image_expected"]["bytes"]
                    and identity["image"].get("crc32") == report["image_expected"]["crc32"]
                )
        if args.real or args.port:
            checks["has_the_real_wallet"] = identity.get("wallet") is True and identity.get("crypto") == "specte-wallet"
        if args.port and identity.get("entropy") != "stm32-rng":
            checks["entropy_of_the_chip"] = False
        done({"name": "identity", "checks": checks, "seconds": 0, "said": identity})
        if not all(checks.values()):
            raise JourneyError("the device is not the one this run is for")
        if not args.no_core:
            core = Core(args.bitcoind, rpc_port=getattr(args, "rpc_port", None))

        record = journey_recover(device, core, args.out)
        record["status_after"] = device.control("!status")
        done(record)
        if not record["ok"]:
            raise JourneyError("the recovered key is not what it should be")

        if args.probe:
            # one of the journeys that began as probes, after the recovered key; the run ends there
            if args.probe in ("qr-sign", "usb-sign"):
                record = {"name": args.probe, "checks": {}}
                report["journeys"].append(record)
                record.update(
                    journey_qr_sign(
                        device,
                        core,
                        device.out,
                        formats=(args.qr_format,) if args.qr_format else None,
                        via=getattr(args, "via", "console"),
                    )
                    if args.probe == "qr-sign"
                    else journey_usb_sign(device, core, device.out)
                )
                record["ok"] = passed(record)
                failed = [key for key, value in record["checks"].items() if not value]
                print(
                    f"- {args.probe}: {'PASS' if record['ok'] else 'FAIL'} in {record.get('seconds', 0)} s, "
                    f"{len(failed)} of {len(record['checks'])} checks fail: "
                    f"{', '.join(failed) or record.get('error') or 'none'}",
                    flush=True,
                )
            else:
                probe(args.probe, device, core)
            return report

        # the journeys of the brief, in its order, with those that began as probes among them;
        # a journey that fails goes on record and the run goes on, so that one run says of each
        # of them whether it holds. The journeys that need no reset come first, from the menu
        # the recovered key opens; `register` and `session` end where a reset begins
        done(journey_export(device, TEST_WORDS))
        # the thirteenth, with `--card` alone: it starts the device over with a fresh image
        if args.card:
            if not args.loopback:
                raise JourneyError("the journey of the card runs on the loopback alone: a board has no backend of the card")
            # it goes on record whatever the card holds: a journey that cannot read it fails
            record = {"name": "card", "checks": {}}
            report["journeys"].append(record)
            try:
                record.update(journey_card(device, args.out / "card.img", TEST_WORDS, args.out))
            except Exception as error:
                record["error"] = f"{type(error).__name__}: {error}"
                record["where"] = traceback.format_exc().strip().splitlines()[-3]
            done(record)
            # the card as a host, from the same image made over (#136)
            probe("sd-host", device, core)
            # the device stopped abruptly and started again on the same card (#334)
            probe("power-cycle", device, core)
        probe("export-more", device, core)
        probe("derivation", device, core)
        probe("passphrase", device, core)
        if core is not None:
            record = journey_register(device, core, TEST_FINGERPRINT, TEST_WORDS)
            done(record, f": {record['address'][:14]}…")
        probe("session", device, core)
        done(journey_reset(device))
        record = journey_generate(device, core, args.out)
        record["status_after"] = device.control("!status")
        done(record, f": {record['said']['fingerprint']}")
        done(journey_again(device, record["said"]["fingerprint"]))
        done(journey_words24(device, WORDS_24))
    except (JourneyError, KeyError, ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"!! {type(error).__name__}: {error}", file=sys.stderr, flush=True)
        report["error"] = f"{type(error).__name__}: {error}"
    finally:
        if core is not None:
            core.stop()
        device.port.close()
        device.log.close()
        report["ok"] = run_ok(report)
        (args.out / "journey.json").write_text(json.dumps(report, indent=2) + "\n")
        print(f"{'PASS' if report['ok'] else 'FAIL'}: journey.json and console.log are in {args.out}", flush=True)
    return report


def build_parser() -> argparse.ArgumentParser:
    """The command line of the journeys, as `main` reads it and as `board_arguments` fills it."""
    parser = argparse.ArgumentParser(description="Drive the wallet journeys on a device, and judge them from the host.")
    parser.add_argument("--loopback", action="store_true", help="the device that is all console on the host")
    parser.add_argument("--real", action="store_true", help="with the real wallet (needs --loopback)")
    parser.add_argument("--port", help="a board's console, as tools/console.py takes it")
    parser.add_argument("--booted", action="store_true", help="the boot report of the board is still to come")
    parser.add_argument("--image", type=Path, help="the image the board is expected to run")
    parser.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "specte-journey")
    parser.add_argument("--card", action="store_true",
                        help="with --loopback: the journey of the card runs, with an image of a raw FAT volume in the slot")
    parser.add_argument("--no-core", action="store_true", help="no signature is judged by Bitcoin Core")
    parser.add_argument(
        "--probe",
        "--journey",
        dest="probe",
        choices=sorted(PROBES),
        help="run one named journey after the recovered key, instead of the journeys of a full run",
    )
    parser.add_argument(
        "--qr-format",
        choices=("text", "bcur", "crypto"),
        help="with --journey qr-sign: run only one legacy QR format instead of all three",
    )
    parser.add_argument(
        "--via",
        choices=("console", "scanner"),
        default="console",
        help="with --journey qr-sign: the road the codes take to the device, the qr line of the console "
             "(default) or the source of codes of the loopback (--scanner=<host>:<port>), the arm the "
             "firmware's loop has for a frame of the module",
    )
    parser.add_argument("--rpc-port", type=int, default=None, help="explicit localhost RPC port for the private regtest bitcoind")
    parser.add_argument("--bitcoind", default=shutil.which("bitcoind") or "bitcoind")
    return parser


def board_arguments(port: str, image: Path, out: Path, no_core: bool = False, bitcoind: str | None = None):
    """What `run` reads on a board that `hw_worker.py` brought up: the command line of the
    journeys with its defaults, and what the worker knows. Every option of the command line
    is on it, so that a journey may read any of them."""
    args = build_parser().parse_args(["--port", port, "--image", str(image), "--out", str(out)])
    args.no_core = no_core
    if bitcoind is not None:
        args.bitcoind = bitcoind
    return args


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.loopback == bool(args.port):
        parser.error("one of --loopback or --port")
    if args.real and not args.loopback:
        parser.error("--real is for --loopback")
    if args.card and not (args.loopback and args.real):
        parser.error("--card is for --loopback with --real: the files are made by the wallet")
    if args.probe in CARD_PROBES and not (args.loopback and args.real):
        parser.error(f"--probe {args.probe} is for --loopback with --real: the answer is signed by the wallet")
    if args.probe == "power-cycle" and args.no_core:
        parser.error("--probe power-cycle needs Bitcoin Core: the signature after the power cycle is judged by it")
    if args.probe == "qr-sign" and args.loopback and not args.real:
        parser.error("--journey qr-sign on --loopback needs --real: the answer is signed by the wallet")
    if args.probe == "usb-sign" and not (args.loopback and args.real):
        parser.error("--journey usb-sign is for --loopback with --real: the device's wire is the port its "
                     "loopback listens on, and the answer is signed by the wallet")
    if args.qr_format and args.probe != "qr-sign":
        parser.error("--qr-format is only for --journey qr-sign")
    if args.via != "console" and args.probe != "qr-sign":
        parser.error("--via is only for --journey qr-sign")
    if args.via == "scanner" and args.probe == "qr-sign" and not (args.loopback and args.real):
        parser.error("--journey qr-sign --via scanner is for --loopback with --real: the device's source of "
                     "codes is the port its loopback listens on, and the answer is signed by the wallet")
    try:
        self_check()
    except JourneyError as error:
        print(f"!! {error}", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    with_card = args.card or args.probe in CARD_PROBES
    if with_card:
        # the card of the run: made here, so that the first device finds one; the journeys of
        # the card make it fresh again
        sdcard.make(args.out / "card.img")
    if args.loopback:
        # the flash of the run: a new chip (`FF` only), so that the first device sets its PIN
        # where no PIN is kept, and the next start asks for it
        (args.out / FLASH_NAME).write_bytes(b"\xff" * FLASH_BYTES)
    port = LoopbackPort("regtest", more=loopback_more(args)) if args.loopback else SerialPort(args.port, 115200)
    return 0 if run(args, port)["ok"] else 1


USB_FLAG = "--usb"
SCANNER_FLAG = "--scanner"
FLASH_FLAG = "--flash"
FLASH_NAME = "flash.img"
# sectors 2 to 4 of the STM32F469: the 96 KiB the keystore of the board is at rest on
FLASH_BYTES = 96 * 1024


def flash_of(args) -> str:
    """The argument that gives the loopback its flash: the image of the run, where the device
    keeps its keystore from one start to the next (`--flash=<image>`, #338 slice S5)."""
    return f"{FLASH_FLAG}={args.out / FLASH_NAME}"


def loopback_more(args) -> list[str]:
    """What the loopback of the run is started with, after its network: the real wallet, the
    card of the run, and for the journey that speaks to the device, its wire on a port of the
    run's own (`--usb=<host>:<port>`), free and taken as the tool takes its ports; for
    `qr-sign --via scanner`, its source of codes on a port too (`--scanner=<host>:<port>`); and
    last, always, its flash. It is last: the journeys that name their wire or their source of
    codes find them where they were."""
    more = ["--wallet=real"] if args.real else []
    if args.card or args.probe in CARD_PROBES:
        more.append(f"--sd={args.out / 'card.img'}")
    import usb_wire

    if args.probe == "usb-sign":
        more.append(f"{USB_FLAG}=127.0.0.1:{usb_wire.a_free_port()[1]}")
    if args.probe == "qr-sign" and getattr(args, "via", "console") == "scanner":
        more.append(f"{SCANNER_FLAG}=127.0.0.1:{usb_wire.a_free_port()[1]}")
    more.append(flash_of(args))
    return more


if __name__ == "__main__":
    sys.exit(main())
