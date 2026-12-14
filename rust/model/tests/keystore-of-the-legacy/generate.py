"""Generate or verify the golden /flash/keystore folder using the legacy Specter-DIY code.

Generate:
    <legacy>/bin/micropython_unix -X heapsize=64M generate.py <scratch_dir> generate <out_dir> <legacy_root>

Verify (for slice S3 test B against files written by the port):
    <legacy>/bin/micropython_unix -X heapsize=64M generate.py <scratch_dir> verify <keystore_dir> <pin> <key_name> <legacy_root>

The first argument is always a scratch directory because the legacy simulator's
src/config_default.py:9-10 reads sys.argv[1] as config.storage_root. The legacy
checkout is read, never changed.

Every random byte comes from the fixed deterministic byte sequence
`bytes((offset + i) & 0xff for i in range(n))` starting at offset 0. The words
are the repository's synthetic test mnemonic (BIP-39 all-zero entropy vector,
regtest only).
"""

import sys
import os
import json
import hashlib
from binascii import hexlify

if len(sys.argv) < 5:
    raise SystemExit(
        "usage: generate.py <scratch_dir> generate <out_dir> <legacy_root>\n"
        "   or: generate.py <scratch_dir> verify <keystore_dir> <pin> <key_name> <legacy_root>"
    )

SCRATCH = sys.argv[1]
MODE = sys.argv[2]
if MODE == "generate":
    OUT_DIR = sys.argv[3]
    ROOT = sys.argv[4]
elif MODE == "verify":
    if len(sys.argv) < 7:
        raise SystemExit(
            "usage: generate.py <scratch_dir> verify <keystore_dir> <pin> <key_name> <legacy_root>"
        )
    VERIFY_SRC = sys.argv[3]
    VERIFY_PIN = sys.argv[4]
    VERIFY_KEY_NAME = sys.argv[5]
    ROOT = sys.argv[6]
else:
    raise SystemExit("unknown mode: %s" % MODE)

for i, part in enumerate(
    (
        "src",
        "f469-disco/libs/common/embit/src",
        "f469-disco/libs/common",
        "f469-disco/libs/unix",
        "f469-disco/usermods/udisplay_f469/display_unixport",
        "f469-disco/tests",
    )
):
    path = ROOT + "/" + part
    if path not in sys.path:
        sys.path.insert(i, path)


_rng_offset = [0]
_rng_draws = []


def fixed_random(n):
    start = _rng_offset[0]
    out = bytes([(start + i) & 0xFF for i in range(n)])
    _rng_draws.append(
        {
            "index": len(_rng_draws),
            "offset": start,
            "len": n,
            "hex": hexlify(out).decode(),
        }
    )
    _rng_offset[0] = start + n
    return out


import rng  # noqa: E402

rng.get_random_bytes = fixed_random

import asyncio  # noqa: E402
import helpers  # noqa: E402
import platform  # noqa: E402
import keystore.ram as ram_mod  # noqa: E402
import keystore.flash as flash_mod  # noqa: E402
from keystore.flash import FlashKeyStore  # noqa: E402

assert helpers.rng.get_random_bytes is fixed_random
assert ram_mod.get_random_bytes is fixed_random
assert flash_mod.get_random_bytes is fixed_random

TEST_MNEMONIC = (
    "abandon abandon abandon abandon abandon abandon "
    "abandon abandon abandon abandon abandon about"
)
TEST_PIN = "1234"
KEY_NAME = "abandon"
FILE_ORDER = ("secret", "pin", "enc_secret", "reckless." + KEY_NAME)
DRAW_PURPOSES = (
    "secret (32 random bytes in clear, ram.py:158)",
    "iv for initial empty pin file (flash.py:75, helpers.py:41)",
    "iv for pin file written by _set_pin before _unlock (flash.py:180)",
    "enc_secret (32 random bytes, flash.py:183)",
    "iv for enc_secret file (flash.py:184-186)",
    "iv for pin file after attempt decrement in _unlock (flash.py:118)",
    "iv for final pin file after attempt reset in _unlock (flash.py:137)",
    "iv for reckless.abandon key file (flash.py:238)",
)


def hx(data):
    return hexlify(data).decode()


def sha256_hex(data):
    return hx(hashlib.sha256(data).digest())


def read_legacy_commit(root):
    head_path = root + "/.git/HEAD"
    try:
        with open(head_path, "r") as f:
            head = f.read().strip()
        if head.startswith("ref: "):
            ref_path = root + "/.git/" + head[5:]
            with open(ref_path, "r") as f:
                return f.read().strip()
        return head
    except Exception:
        return "unknown"


def pretty(value, depth=0):
    pad = " " * depth
    if isinstance(value, dict):
        if not value:
            return "{}"
        items = []
        for k in sorted(value.keys()):
            v = value[k]
            items.append(pad + "  " + json.dumps(k) + ": " + pretty(v, depth + 2))
        return "{\n" + ",\n".join(items) + "\n" + pad + "}"
    if isinstance(value, list):
        if not value:
            return "[]"
        if all(not isinstance(v, (dict, list)) for v in value):
            return "[" + ", ".join(pretty(v, depth) for v in value) + "]"
        items = [pad + "  " + pretty(v, depth + 2) for v in value]
        return "[\n" + ",\n".join(items) + "\n" + pad + "]"
    return json.dumps(value)


def copy_dir_files(src_dir, dst_dir):
    platform.maybe_mkdir(dst_dir)
    for entry in os.ilistdir(src_dir):
        name = entry[0]
        if name in (".", ".."):
            continue
        with open(src_dir + "/" + name, "rb") as src_f:
            content = src_f.read()
        with open(dst_dir + "/" + name, "wb") as dst_f:
            dst_f.write(content)


def verify_keystore_dir(src_dir, pin, key_name, work_dir):
    try:
        platform.delete_recursively(work_dir)
    except Exception:
        pass
    copy_dir_files(src_dir, work_dir)
    FlashKeyStore.path = work_dir
    ks = FlashKeyStore()
    ks.show_loader = lambda *a, **kw: None
    try:
        ks.load_secret(ks.path)
        ks.load_state()
        ks.initialized = True
        before = {
            "is_pin_set": ks.is_pin_set,
            "is_locked": ks.is_locked,
            "pin_attempts_left": ks.pin_attempts_left,
            "pin_attempts_max": ks.pin_attempts_max,
        }
        ks._unlock(pin)
        fullpath = "%s/%s.%s" % (ks.flashpath, ks.fileprefix(ks.flashpath), key_name)
        loaded = asyncio.run(ks.load_mnemonic(fullpath))
        assert loaded is True
        return {
            "ok": True,
            "is_pin_set": before["is_pin_set"],
            "is_locked_before_unlock": before["is_locked"],
            "pin_attempts_left_before_unlock": before["pin_attempts_left"],
            "pin_attempts_max": before["pin_attempts_max"],
            "unlocked": not ks.is_locked,
            "pin_attempts_left_after_unlock": ks.pin_attempts_left,
            "fingerprint": hx(ks.fingerprint),
            "words_sha256": sha256_hex(ks.mnemonic.encode()),
            "words_len": len(ks.mnemonic.encode()),
        }
    except Exception as e:
        return {
            "ok": False,
            "class": type(e).__name__,
            "message": str(e),
        }


def run_generate():
    ks_path = platform.fpath("/flash/keystore")
    try:
        platform.delete_recursively(ks_path)
    except Exception:
        pass
    FlashKeyStore.path = ks_path
    ks = FlashKeyStore()
    ks.show_loader = lambda *a, **kw: None

    async def fixed_get_input(suggestion=None):
        assert suggestion == KEY_NAME
        return KEY_NAME

    ks.get_input = fixed_get_input

    platform.maybe_mkdir(ks.path)
    ks.load_secret(ks.path)
    ks.load_state()
    ks.initialized = True

    ks._set_pin(TEST_PIN)
    ks.set_mnemonic(TEST_MNEMONIC, "")
    saved_name = asyncio.run(ks.save_mnemonic())
    assert saved_name == KEY_NAME

    assert len(_rng_draws) == len(DRAW_PURPOSES), len(_rng_draws)
    draws = []
    for draw, purpose in zip(_rng_draws, DRAW_PURPOSES):
        row = {
            "index": draw["index"],
            "offset": draw["offset"],
            "len": draw["len"],
            "purpose": purpose,
            "hex": draw["hex"],
        }
        draws.append(row)

    _, pin_plain = ks.load_aead(ks.path + "/pin", ks.secret)
    pin_json_text = pin_plain.decode()

    out_ks = OUT_DIR + "/keystore"
    platform.maybe_mkdir(OUT_DIR)
    platform.maybe_mkdir(out_ks)
    present = sorted(e[0] for e in os.ilistdir(ks.path) if e[0] not in (".", ".."))
    assert present == sorted(FILE_ORDER), present

    files_meta = {}
    for name in FILE_ORDER:
        with open(ks.path + "/" + name, "rb") as f:
            raw = f.read()
        with open(out_ks + "/" + name, "wb") as f:
            f.write(raw)
        files_meta[name] = {
            "len": len(raw),
            "sha256": sha256_hex(raw),
        }

    verified = verify_keystore_dir(
        out_ks, TEST_PIN, KEY_NAME, SCRATCH + "/verify_copy"
    )
    assert verified["ok"] is True, verified
    assert verified["fingerprint"] == hx(ks.fingerprint)
    assert verified["words_sha256"] == sha256_hex(TEST_MNEMONIC.encode())

    legacy_commit = read_legacy_commit(ROOT)
    fixture = {
        "$comment": (
            "Golden /flash/keystore written by the legacy Specter-DIY ("
            + legacy_commit[:7]
            + ") on its own simulator: generate.py, run with "
            + "bin/micropython_unix -X heapsize=64M. "
            + "All random bytes come from the fixed sequence in generate.py "
            + "and the words are the repository's synthetic test mnemonic "
            + "(regtest only). Never edit by hand: run generate.py again."
        ),
        "legacy_commit": legacy_commit,
        "network": "regtest",
        "pin": TEST_PIN,
        "key_name": KEY_NAME,
        "key_file": "reckless." + KEY_NAME,
        "fingerprint": hx(ks.fingerprint),
        "pin_attempts_max": ks.pin_attempts_max,
        "pin_attempts_left": ks.pin_attempts_left,
        "words_sha256": sha256_hex(TEST_MNEMONIC.encode()),
        "words_len": len(TEST_MNEMONIC.encode()),
        "pin_verifier": hx(ks.pin),
        "pin_json": pin_json_text,
        "random_sequence": {
            "rule": "bytes((offset + i) & 0xff for i in range(n)), starting at offset 0",
            "draws": draws,
        },
        "files": files_meta,
        "verified_by_legacy": verified,
    }

    with open(OUT_DIR + "/fixture.json", "w") as f:
        f.write(pretty(fixture) + "\n")


if MODE == "generate":
    run_generate()
elif MODE == "verify":
    res = verify_keystore_dir(
        VERIFY_SRC, VERIFY_PIN, VERIFY_KEY_NAME, SCRATCH + "/verify_copy"
    )
    print(pretty(res))
    if not res["ok"]:
        raise SystemExit(1)
