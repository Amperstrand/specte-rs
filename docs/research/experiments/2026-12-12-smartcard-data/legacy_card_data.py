"""What the legacy Specter-DIY puts on its smartcard, taken from the legacy's own code.

    <legacy>/bin/micropython_unix -X heapsize=64M legacy_card_data.py <scratch dir> <out.json> <legacy root> [<card transcript>]

The legacy checkout is read, never changed. The first argument is a scratch directory: the
simulator of the legacy keeps its files under it (`storage_root`, src/platform.py:122-127).

The script imports the legacy's modules the way the legacy's own native tests import them
(test/run_native_tests.py), with the unix shims of the legacy for the modules the board has
(`pyb`, `uscard`, `asyncio`), and runs:

- `src/helpers.py`: `tagged_hash`, `encrypt`, `decrypt`, `aead_encrypt`, `aead_decrypt`;
- `src/keystore/memorycard.py`: `MemoryCard.serialize_data`, `MemoryCard.parse_data`, `hexid`;
- `src/keystore/javacard/applets/securechannel.py`: `SecureChannel.get_card_pubkey`, the form
  of the public key of the card the legacy keeps and hashes for its fingerprint;
- `embit/bip39.py`: `mnemonic_to_bytes`, `mnemonic_from_bytes`; `embit/compact.py`: `to_bytes`.

The random bytes of a save are the one thing the legacy takes from its entropy source: the
IV of every encryption. `helpers.rng` is replaced by a fixed one here, so that the output can
be compared byte for byte. The device secret is 32 random bytes the legacy keeps in
`/flash/keystore/secret` (src/keystore/ram.py:155-163): an input here, not derived.
"""

import sys
import json
import hmac
from binascii import hexlify, unhexlify

# The legacy's simulator keeps its files under its first argument (config.storage_root,
# src/platform.py:122-127): a scratch directory, never the legacy checkout.
OUT = sys.argv[2]
ROOT = sys.argv[3]
TRANSCRIPT = sys.argv[4] if len(sys.argv) > 4 else None
for part in (
    "src",
    "f469-disco/libs/common/embit/src",
    "f469-disco/libs/common",
    "f469-disco/libs/unix",
    "f469-disco/usermods/udisplay_f469/display_unixport",
    "f469-disco/tests",
):
    path = ROOT + "/" + part
    if path not in sys.path:
        sys.path.append(path)

import helpers  # noqa: E402
import secp256k1  # noqa: E402
import ucryptolib  # noqa: E402
from embit import bip39, compact  # noqa: E402
from helpers import aead_decrypt, aead_encrypt, decrypt, encrypt, tagged_hash  # noqa: E402
from keystore.core import KeyStoreError  # noqa: E402,F401
from keystore.javacard.applets.securechannel import SecureChannel  # noqa: E402
from keystore.memorycard import MemoryCard  # noqa: E402


def hx(data):
    return hexlify(data).decode()


def rev(data):
    """The bytes the other way round (MicroPython has no slice with a step)."""
    return bytes([data[i] for i in range(len(data) - 1, -1, -1)])


def pretty(value, depth=0):
    """The file, indented: MicroPython's json has no indent."""
    pad = " " * depth
    if isinstance(value, dict):
        return "{}" if not value else "{\n" + ",\n".join(pad + "  " + json.dumps(k) + ": " + pretty(v, depth + 2) for k, v in value.items()) + "\n" + pad + "}"
    if isinstance(value, list):
        if not value:
            return "[]"
        if all(not isinstance(v, (dict, list)) for v in value):
            return "[" + ", ".join(pretty(v, depth) for v in value) + "]"
        return "[\n" + ",\n".join(pad + "  " + pretty(v, depth + 2) for v in value) + "\n" + pad + "]"
    return json.dumps(value)


def rec(tag, value):
    """A record as the legacy writes it: the tag, the length, the value."""
    return bytes([tag, len(value)]) + value


class FixedRng:
    """The 16 bytes of every IV below, always the same."""

    def __init__(self, iv):
        self.iv = iv
        self.calls = 0

    def get_random_bytes(self, n):
        self.calls += 1
        return self.iv[:n]


IV = bytes(range(0xA0, 0xB0))
rng = FixedRng(IV)
helpers.rng = rng


def caught(fn):
    """What the legacy raises, by class and message, or what it returns."""
    try:
        return {"ok": fn()}
    except Exception as e:  # noqa: BLE001
        return {"class": type(e).__name__, "message": str(e)}


def outcome(fn, show):
    """`caught` for the file: the value through `show`, the error as it is."""
    got = caught(fn)
    if "ok" in got:
        return {"ok": show(got["ok"])}
    return got


def records_of(d):
    return [{"k": hx(k), "v": hx(v)} for k, v in d.items()]


def parsed(fn):
    """`parse_data` for the file: its records and whether they were encrypted."""
    return outcome(fn, lambda got: [records_of(got[0]), got[1]])


S1 = bytes(range(0x00, 0x20))  # the device secret of the device that wrote the data
S2 = bytes(range(0x20, 0x40))  # the device secret of another device
MAGIC = MemoryCard.MAGIC
SCENC = tagged_hash("scenc", S1)
SCID = tagged_hash("scid", S1)[:4]
PLAIN_KEY = b"\xcc" * 32
K3 = b"\x11" * 32
K4 = bytes(range(0x40, 0x60))
A1 = MAGIC + SCID
A2 = MAGIC + b"\x00" * 4

WORDS12 = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
WORDS24 = " ".join(["abandon"] * 23 + ["art"])
E12 = bip39.mnemonic_to_bytes(WORDS12)
E24 = bip39.mnemonic_to_bytes(WORDS24)
E15 = bytes(range(0x10, 0x24))
E18 = bytes(range(0x24, 0x3C))
E21 = bytes(range(0x3C, 0x58))
C32 = bytes(range(0x80, 0xA0))

# ---------------------------------------------------------------- the AEAD of the legacy
PLAINTEXTS = [
    ("the entropy of twelve words", rec(2, E12)),
    ("the entropy of twenty-four words", rec(2, E24)),
    ("an enc key and the entropy of twelve words", rec(1, C32) + rec(2, E12)),
    ("nothing", b""),
    ("one byte", b"\x00"),
    ("fifteen bytes: the 0x80 fills the block", bytes(15)),
    ("sixteen bytes: the 0x80 opens a block of its own", bytes(16)),
    ("a record of a 255-byte value", rec(2, bytes(range(255)))),
    ("0x80 inside the plaintext", rec(2, b"\x80\x80\x00\x80\x01")),
]
AEAD = [("the device's key, its magic and id, " + name, SCENC, A1, plain) for name, plain in PLAINTEXTS]
AEAD += [
    ("the key of the plain form, the magic and four zero bytes", PLAIN_KEY, A2, rec(2, E12)),
    ("another key, no associated data", K3, b"", rec(2, E12)),
    ("another key, 300 bytes of associated data", K3, bytes(range(256)) + bytes(44), rec(2, E12)),
    ("a fourth key, the magic and the id of the device", K4, A1, rec(1, C32) + rec(2, E12)),
]

aead = []
for name, key, adata, plain in AEAD:
    rng.calls = 0
    ct = aead_encrypt(key, adata, plain)
    assert rng.calls == (1 if len(plain) else 0), "an IV for each encryption, none without a plaintext"
    back = caught(lambda: aead_decrypt(ct, key))
    assert "ok" in back and back["ok"] == (adata, plain), name
    aead.append(
        {
            "name": name,
            "key": hx(key),
            "adata": hx(adata),
            "plaintext": hx(plain),
            "ciphertext": hx(ct),
            "adata_back": hx(back["ok"][0]),
            "plaintext_back": hx(back["ok"][1]),
        }
    )

first = unhexlify(aead[0]["ciphertext"])
hmac_key = tagged_hash("hmac", K3)
aes_key = tagged_hash("aes", K3)


def mac(data):
    return hmac.new(hmac_key, data, digestmod="sha256").digest()


def sealed(ct):
    """Associated data of no byte, then `ct`, under the MAC of the legacy."""
    return b"\x00" + ct + mac(b"\x00" + ct)


BLOCKS = [
    ("a block that decrypts to zeros", bytes(16)),
    ("a block without the 0x80", bytes([0x01] * 16)),
    ("a byte after the 0x80", b"ab\x80\x01" + bytes(12)),
    ("zeros before the 0x80", b"ab\x00\x80" + bytes(12)),
    ("0x80 in the data", b"a\x80b\x80" + bytes(12)),
]
REFUSED_AEAD = [
    ("the last byte of the MAC flipped", first[:-1] + bytes([first[-1] ^ 1]), SCENC),
    ("the first byte of the data flipped", bytes([first[0] ^ 1]) + first[1:], SCENC),
    ("a byte of the ciphertext flipped", first[:40] + bytes([first[40] ^ 1]) + first[41:], SCENC),
    ("a MAC of 31 bytes", first[:-1], SCENC),
    ("nothing", b"", SCENC),
    ("a length that says more than there is", b"\x10abcd" + mac(b"\x10abcd"), K3),
    ("no data at all, a MAC over nothing", mac(b""), K3),
    ("no associated data, an IV alone", sealed(bytes(range(16))), K3),
    ("no associated data, a ciphertext not a multiple of 16", sealed(bytes(17)), K3),
    ("no associated data, nothing encrypted", sealed(b""), K3),
]
# a cipher of its own for each block: CBC carries its state from one call to the next
CRAFTED = [(name, bytes(range(16)) + ucryptolib.aes(aes_key, 2, bytes(range(16))).encrypt(block)) for name, block in BLOCKS]
REFUSED_AEAD += [(name, sealed(ct), K3) for name, ct in CRAFTED]
for name, data, key in REFUSED_AEAD:
    aead.append(
        {
            "name": name,
            "refused": True,
            "key": hx(key),
            "ciphertext": hx(data),
            "then": outcome(lambda: aead_decrypt(data, key), lambda got: [hx(got[0]), hx(got[1])]),
        }
    )

# `decrypt` alone: the IV is the first 16 bytes, the padding is checked after
decrypts = []
DECRYPTS = [
    ("what encrypt makes of sixteen bytes", encrypt(bytes(range(16)), K4), K4),
    ("what encrypt makes of nothing", encrypt(b"", K4), K4),
    ("an IV alone", bytes(range(16)), K4),
    ("a ciphertext of 15 bytes", bytes(31), K4),
    ("a ciphertext of 17 bytes", bytes(33), K4),
    ("two bytes", b"\x01\x02", K4),
    ("nothing", b"", K4),
    ("fifteen bytes", bytes(15), K4),
    ("an IV and a byte too many", bytes(49), K4),
    ("a key that is not one", bytes(range(16)), bytes(16)),
]
DECRYPTS += [(name, ct, aes_key) for name, ct in CRAFTED]
for name, ct, key in DECRYPTS:
    decrypts.append({"name": name, "key": hx(key), "ciphertext": hx(ct), "then": outcome(lambda: decrypt(ct, key), hx)})

# ---------------------------------------------------------------- the records of the keystore
mc = MemoryCard()
mc.secret = S1
OBJECTS = [
    ("the entropy of twelve words", {"entropy": E12}),
    ("the entropy of twenty-four words", {"entropy": E24}),
    ("the entropy of fifteen words", {"entropy": E15}),
    ("the entropy of eighteen words", {"entropy": E18}),
    ("the entropy of twenty-one words", {"entropy": E21}),
    ("an enc key alone", {"enc": C32}),
    ("an enc key and the entropy of twelve words", {"enc": C32, "entropy": E12}),
    ("nothing", {}),
]
records = []
for name, obj in OBJECTS:
    for encrypted in (True, False):
        rng.calls = 0
        data = mc.serialize_data(obj, encrypted)
        same = parsed(lambda: mc.parse_data(data))
        mc.secret = S2
        other = parsed(lambda: mc.parse_data(data))
        mc.secret = S1
        records.append(
            {
                "name": name + (", encrypted" if encrypted else ", in the plain form"),
                "secret": hx(S1),
                "encrypt": encrypted,
                "object": records_of(obj),
                "data": hx(data),
                "parsed": same,
                "other_device": other,
            }
        )
encrypted_first = unhexlify(records[0]["data"])
plain_first = unhexlify(records[1]["data"])
other = MemoryCard()
other.secret = S2

REFUSED_RECORDS = [
    ("nothing on the card", b""),
    ("five bytes", b"\x09sdiy"),
    ("a length that is not nine", b"\x08" + encrypted_first[1:]),
    ("four bytes that are not the id of the device", b"\x09sdiy\x00\xff\xff\xff\xff" + encrypted_first[10:]),
    ("the id of the device over the body of the plain form", b"\x09sdiy\x00" + SCID + plain_first[10:]),
    ("four zero bytes over the body of the encrypted form", b"\x09sdiy\x00\x00\x00\x00\x00" + encrypted_first[10:]),
    ("the MAC flipped", encrypted_first[:-1] + bytes([encrypted_first[-1] ^ 1])),
    ("a byte of the IV flipped", encrypted_first[:12] + bytes([encrypted_first[12] ^ 1]) + encrypted_first[13:]),
    ("the same records, written by another device", other.serialize_data({"entropy": E12}, True)),
]
refused = [{"name": name, "secret": hx(S1), "data": hx(data), "then": parsed(lambda: mc.parse_data(data))} for name, data in REFUSED_RECORDS]
# what the legacy raises when it is asked for what it cannot write
TOO_LONG = [
    ("an entropy of 256 bytes", {"entropy": bytes(256)}),
    ("an enc key of 300 bytes", {"enc": bytes(300)}),
]
not_written = [
    {"name": name + (", encrypted" if encrypted else ", in the plain form"), "object": records_of(obj), "encrypt": encrypted, "then": caught(lambda: mc.serialize_data(obj, encrypted))}
    for name, obj in TOO_LONG
    for encrypted in (True, False)
]

# records the legacy never writes, and reads anyway, packed here with the legacy's own aead_encrypt
ODD = [
    ("a record of a tag the legacy does not know, then the entropy", b"\x7f\x04dead" + rec(2, E12)),
    ("a record of a tag the legacy does not know, alone", b"\x03\x02ab"),
    ("a cut record", b"\x02\x10" + E12[:15]),
    ("a tag without its length", b"\x02"),
    ("a length of 255 and 200 bytes", b"\x02\xff" + bytes(200)),
    ("an entropy of no byte", b"\x02\x00"),
    ("the entropy twice: the last one counts", rec(2, E12) + rec(2, E24)),
    ("the entropy, then a stray byte", rec(2, E12) + b"\x05"),
    ("an entropy of 17 bytes", b"\x02\x11" + bytes(17)),
    ("an entropy of 0x80 bytes", rec(2, b"\x80" * 16)),
]
odd = []
for name, plain in ODD:
    data = aead_encrypt(SCENC, A1, plain)
    raw = caught(lambda: mc.parse_data(data))
    got = outcome(lambda: mc.parse_data(data), lambda got: [records_of(got[0]), got[1]])
    words = None
    if "ok" in raw and "entropy" in raw["ok"][0]:
        words = caught(lambda: bip39.mnemonic_from_bytes(raw["ok"][0]["entropy"]))
    odd.append({"name": name, "plaintext": hx(plain), "data": hx(data), "then": got, "words": ({"ok": words["ok"]} if "ok" in words else words) if words else None})

# ---------------------------------------------------------------- the compact length
compact_lengths = [[n, hx(compact.to_bytes(n))] for n in (0, 1, 9, 252, 253, 254, 65535, 65536, 65541, 1 << 32, (1 << 32) + 5, 1 << 40, (1 << 64) - 1)]

# ---------------------------------------------------------------- the phrase and its entropy
PHRASES = [WORDS12, WORDS24] + [bip39.mnemonic_from_bytes(bytes(range(n * 4 // 3))) for n in (12, 15, 18, 21, 24)]
mnemonics = [{"words": w, "entropy": hx(bip39.mnemonic_to_bytes(w))} for w in PHRASES]
PHRASES_REFUSED = [
    ("two words", "abandon abandon"),
    ("a word that is not in the list", " ".join(["abandon"] * 11 + ["zzzz"])),
    ("twelve words, a checksum that does not match", " ".join(["abandon"] * 12)),
    ("thirteen words", " ".join(["abandon"] * 12) + " about"),
    ("nothing", ""),
    ("two words between two of the words", WORDS12.replace("abandon abandon", "abandon  abandon", 1)),
    ("a word with a capital letter", "Abandon" + WORDS12[7:]),
    ("words with ends of line", " abandon " + WORDS12[8:-5] + " about\n"),
]
phrase_refused = [{"name": name, "words": w, "then": caught(lambda: bip39.mnemonic_to_bytes(w))} for name, w in PHRASES_REFUSED]
from_bytes_refused = [
    {"name": "%d bytes" % n, "then": outcome(lambda: bip39.mnemonic_from_bytes(bytes(n)), hx)} for n in (0, 1, 12, 17, 33, 36, 64)
]

# ---------------------------------------------------------------- the fingerprint of the card


class StubApplet:
    """An applet that answers `GET_PUBKEY` with the key of the card."""

    def __init__(self, sec):
        self.sec = sec

    def request(self, apdu, retry=True):
        return self.sec


class WithCardKey:
    """What `MemoryCard.hexid` reads: `self.applet.card_pubkey`."""

    def __init__(self, held):
        self.card_pubkey = held


def fingerprint_of(sec):
    """The legacy's channel parses the key of the card; the legacy's keystore names it."""
    sc = SecureChannel(StubApplet(sec))
    sc.get_card_pubkey()
    held = sc.card_pubkey
    mc.applet = WithCardKey(held)
    x, y = sec[1:33], sec[33:65]
    return {
        "sec": hx(sec),
        "held": hx(held),
        "x_then_y_little_endian": hx(rev(x) + rev(y)),
        "held_is_x_then_y_little_endian": held == rev(x) + rev(y),
        "hexid": mc.hexid,
        "hexid_of_the_65_bytes": hx(tagged_hash("smartcard/pubkey", sec)[:4]),
    }


def storage_10x26(x_le):
    """The eight words of 32 bits in which libsecp256k1 keeps a field element on a 32-bit
    host (field_10x26_impl.h:1137-1149), computed from the 256 bits of the element."""
    x = int.from_bytes(x_le, "little")
    a = [(x >> (26 * i)) & 0x3FFFFFF for i in range(10)]
    n = [
        a[0] | a[1] << 26,
        a[1] >> 6 | a[2] << 20,
        a[2] >> 12 | a[3] << 14,
        a[3] >> 18 | a[4] << 8,
        a[4] >> 24 | a[5] << 2 | a[6] << 28,
        a[6] >> 4 | a[7] << 22,
        a[7] >> 10 | a[8] << 16,
        a[8] >> 16 | a[9] << 10,
    ]
    return b"".join((v & 0xFFFFFFFF).to_bytes(4, "little") for v in n)


SECS = []
if TRANSCRIPT:
    with open(TRANSCRIPT, "rb") as f:
        recorded = json.loads(f.read())
    SECS.append(("the card of the transcript of 2026-12-10 (a J3R180)", unhexlify(recorded["exchanges"][1]["response"])))
for name, seed in (("a key of 1..32", bytes(range(1, 33))), ("a key of 0x0f, 32 times", b"\x0f" * 32)):
    SECS.append((name, secp256k1.ec_pubkey_serialize(secp256k1.ec_pubkey_create(seed), secp256k1.EC_UNCOMPRESSED)))
fingerprints = [dict(name=name, **fingerprint_of(sec)) for name, sec in SECS]
layouts = []
for fp in fingerprints:
    x, y = unhexlify(fp["sec"])[1:33], unhexlify(fp["sec"])[33:65]
    rows = {
        "name": fp["name"],
        "x_then_y_little_endian": hx(rev(x) + rev(y)),
        "unix": fp["held"],
        "board": hx(storage_10x26(rev(x)) + storage_10x26(rev(y))),
    }
    rows["same"] = rows["x_then_y_little_endian"] == rows["unix"] == rows["board"]
    layouts.append(rows)

pubkeys_refused = [
    {"name": "65 bytes that are not a point", "then": caught(lambda: secp256k1.ec_pubkey_parse(bytes(65)))},
    {"name": "64 bytes", "then": caught(lambda: secp256k1.ec_pubkey_parse(bytes(64)))},
    {"name": "a private key that is not one", "then": caught(lambda: secp256k1.ec_pubkey_create(b"\xff" * 32))},
]
tagged = [
    ["scenc", hx(S1), hx(tagged_hash("scenc", S1))],
    ["scid", hx(S1), hx(tagged_hash("scid", S1))],
    ["aes", hx(SCENC), hx(tagged_hash("aes", SCENC))],
    ["hmac", hx(SCENC), hx(tagged_hash("hmac", SCENC))],
    ["smartcard/pubkey", "", hx(tagged_hash("smartcard/pubkey", b""))],
    ["", hx(S1), hx(tagged_hash("", S1))],
    ["userkey", hx(S1 + unhexlify(fingerprints[0]["held"])), hx(tagged_hash("userkey", S1 + unhexlify(fingerprints[0]["held"])))],
]

out = {
    "$comment": "What the legacy Specter-DIY (fa39eb7) puts on its smartcard, computed by its own code on its own simulator: legacy_card_data.py, run with bin/micropython_unix -X heapsize=64M. The tests of rust/smartcard read this file and answer the same bytes. Never edit it by hand: run the script again.",
    "iv": hx(IV),
    "tagged_hash": tagged,
    "compact_lengths": compact_lengths,
    "aead": aead,
    "decrypt": decrypts,
    "records": records,
    "refused": refused,
    "odd_records": odd,
    "mnemonics": mnemonics,
    "phrase_refused": phrase_refused,
    "from_bytes_refused": from_bytes_refused,
    "fingerprints": fingerprints,
    "pubkeys_refused": pubkeys_refused,
    "not_written": not_written,
    "pubkey_layouts": layouts,
}
COUNTS = {
    "tagged_hash": tagged,
    "compact_lengths": compact_lengths,
    "aead": aead,
    "decrypt": decrypts,
    "records": records,
    "refused": refused,
    "odd_records": odd,
    "mnemonics": mnemonics,
    "fingerprints": fingerprints,
    "pubkeys_refused": pubkeys_refused,
    "not_written": not_written,
    "phrase_refused": phrase_refused,
    "from_bytes_refused": from_bytes_refused,
}
out["counts"] = [[k, len(v)] for k, v in COUNTS.items()]
with open(OUT, "w") as f:
    f.write(pretty(out))
    f.write("\n")
print(" ".join("%s %d" % (k, len(v)) for k, v in COUNTS.items()))