#!/usr/bin/env python3
"""What each QR code must say, made with the legacy's `embit` and nothing of the port.

`qr_evidence.py expect` runs this file in a Python of its own, because `embit` is not a package of
`requirements.txt`: the harness takes it from the tree of the legacy, and so does this. It reads a
request on its standard input and writes the expectations on its standard output:

    <python of a venv> qr_expectations.py < request.json > expectations.json

    request.json = {"moments": [{"name": ..., "expect": {...}}, ...],
                    "words": {"test12": ..., "words24": ..., "port:generated": ..., "oracle:generated": ...},
                    "embit_src": "<the directory that holds embit/> or null",
                    "legacy_root": "<the tree of the legacy> or null"}

Where `embit` is looked for: `embit_src`, then the variable `SPECTER_QR_EMBIT_SRC`, then the
legacy tree (`<legacy_root>/f469-disco/libs/common/embit/src`). A venv is made so, outside the
checkout of the port, from the requirements of the legacy:

    uv venv ~/specte-virt/venv-qr-embit --python 3.12
    uv pip install --python ~/specte-virt/venv-qr-embit/bin/python -r <legacy tree>/requirements.txt

For every kind of moment the file says where the payload comes from: the line of the legacy that
decides it, and the call of `embit` that derives the keys. Nothing here is computed by the port,
and nothing here is taken from `journey.py`. What comes in the request is the words: those of the
public vectors (which `qr_evidence.py` holds from the constants of `journey.py`, and which the
first derivation is held to, `SELF_CHECK`), and those of a key a device made, which were read
from its panel and settled by the checksum of BIP-39 and by the fingerprint that device answers.
A wrong tree of embit stops the file before any expectation is written.
"""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
from binascii import hexlify
from pathlib import Path

# the public test vector of BIP-84 (the words "abandon" eleven times and "about"): what its
# account is on testnet, m/84h/1h/0h, and its first receiving address
SELF_CHECK = {"fingerprint": "73c5da0a",
              "xpub": "tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M",
              "address": "bcrt1q6rz28mcfaxtmd6v789l9rrlrusdprr9pz3cppk"}


def embit_at(src: str | None, legacy_root: str | None) -> tuple[object, Path]:
    """The `embit` of the legacy's tree, imported from where it is found."""
    places = [src, os.environ.get("SPECTER_QR_EMBIT_SRC")]
    if legacy_root:
        places += [str(Path(legacy_root) / "f469-disco" / "libs" / "common" / "embit" / "src"),
                   str(Path(legacy_root) / "f469-disco" / "libs" / "common" / "embit")]
    for place in places:
        if place and (Path(place) / "embit" / "__init__.py").is_file():
            sys.path.insert(0, place)
            return importlib.import_module("embit"), Path(place)
    raise SystemExit("embit was not found: pass embit_src, or set SPECTER_QR_EMBIT_SRC, or name the legacy tree")


def commit_of(src: Path) -> str | None:
    """The commit of the tree embit was taken from, when it is a git tree."""
    done = subprocess.run(["git", "-C", str(src), "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


class Keys:
    """The derivations the expectations need, all from `embit`."""

    def __init__(self, embit):
        self.bip32 = importlib.import_module("embit.bip32")
        self.bip39 = importlib.import_module("embit.bip39")
        self.bip85 = importlib.import_module("embit.bip85")
        self.script = importlib.import_module("embit.script")
        self.networks = importlib.import_module("embit.networks")
        self.descriptor = importlib.import_module("embit.descriptor")
        self.checksum = importlib.import_module("embit.descriptor.checksum")
        self.embit = embit
        self.network = self.networks.NETWORKS["regtest"]

    def root(self, words: str):
        return self.bip32.HDKey.from_seed(self.bip39.mnemonic_to_seed(words), version=self.network["xprv"])

    def xpub_forms(self, words: str, path: str) -> dict:
        """What the legacy's xpub screen can show (`show_xpub` and `XPubScreen` of
        src/apps/xpubs): the account's master public key in its canonical and its SLIP-132 form,
        each with and without the origin `[fingerprint/path]`."""
        root = self.root(words)
        pub = root.derive(path).to_public()
        canonical = pub.to_base58(self.network["xpub"])
        slip132 = pub.to_base58(self.bip32.detect_version(path, default="xpub", network=self.network))
        origin = "[%s%s]" % (root.my_fingerprint.hex(), path[1:])
        slip132 = slip132 if slip132 != canonical else None
        return {"fingerprint": root.my_fingerprint.hex(), "xpub": canonical, "slip132": slip132,
                "origin": origin,
                # both switches are on when the screen opens (src/apps/xpubs/screens.py:34,40)
                "both switches on": origin + (slip132 or canonical),
                "derivation path only": origin + canonical,
                "SLIP-132 only": slip132 or canonical,
                "neither switch": canonical}

    def address(self, words: str, path: str, index: int) -> str:
        """The receiving address `index` of the account: two steps down, the receiving chain,
        then the index (BIP-84); P2WPKH of it, in Bech32 of the network."""
        return self.script.p2wpkh(self.root(words).derive(path).to_public().derive([0, index])).address(self.network)


def expect(keys: Keys, spec: dict, words: dict) -> dict:
    kind = spec["kind"]
    if kind == "xpub":
        forms = keys.xpub_forms(words[spec["words"]], spec["path"])
        return {"kind": kind, **forms, "payload": forms["both switches on"],
                "from": "src/apps/xpubs/screens.py:8-27 (`XPubScreen`: the SLIP-132 key when the path has one, "
                        "with the origin before it; both switches are on at :35 and :43) and src/apps/xpubs/xpubs.py "
                        "(`show_xpub`: `detect_version`, then `[%s%s]` of the fingerprint and the path): embit "
                        "bip32.HDKey.from_seed(bip39.mnemonic_to_seed(words)).derive(path).to_public().to_base58(version)"}
    if kind == "address":
        return {"kind": kind, "payload": "bitcoin:" + keys.address(words[spec["words"]], spec["path"], spec["index"]),
                "from": "src/apps/wallets/screens.py:21 (`\"bitcoin:\" + addr`): embit script.p2wpkh(account/0/%d).address(regtest)"
                        % spec["index"]}
    if kind == "wallet_export":
        # the legacy's default wallet is made with the canonical key and both branches
        # (src/apps/wallets/manager.py:753-762, `create_default_wallet`), and exported as the JSON
        # of its first branch with the checksum and its name (src/apps/wallets/wallet.py:79-85)
        forms = keys.xpub_forms(words[spec["words"]], "m/84h/1h/0h")
        descriptor = keys.descriptor.Descriptor.from_string("wpkh(%s%s/{0,1}/*)" % (forms["origin"], forms["xpub"]))
        obj = {"descriptor": keys.checksum.add_checksum(str(descriptor.branch(0))), "label": spec["label"]}
        return {"kind": kind, "payload": json.dumps(obj),
                "from": "src/apps/wallets/wallet.py:79-85 (`{\"descriptor\": add_checksum(str(self.descriptor.branch(0))), "
                        "\"label\": self.name}`, `add_checksum` of embit.descriptor.checksum) on the descriptor of "
                        "src/apps/wallets/manager.py:753-762, with embit's Descriptor"}
    if kind == "mnemonic":
        phrase = words[spec["words"]]
        form = spec["form"]
        if form == "plain":  # src/keystore/ram.py:393-394
            return {"kind": kind, "payload": phrase, "bytes": len(phrase),
                    "from": "src/keystore/ram.py:393-395 (`qr_msg = self.mnemonic`): the words themselves"}
        if form == "seedqr":  # src/keystore/ram.py:388-390: the index of every word in four digits
            payload = "".join(("000" + str(keys.bip39.WORDLIST.index(word)))[-4:] for word in phrase.split())
            return {"kind": kind, "payload": payload, "bytes": len(payload),
                    "from": "src/keystore/ram.py:387-389 (the number of every word in the wordlist, four digits each): embit bip39.WORDLIST"}
        raw = keys.bip39.mnemonic_to_bytes(phrase)  # src/keystore/ram.py:391-392: the entropy itself
        return {"kind": kind, "payload": None, "hex": raw.hex(), "bytes": len(raw),
                "from": "src/keystore/ram.py:390-392 (`bip39.mnemonic_to_bytes`): embit's; the bytes are not text"}
    if kind == "bip85_mnemonic":
        return {"kind": kind, "payload": keys.bip85.derive_mnemonic(keys.root(words["test12"]), num_words=spec["words"], index=spec["index"]),
                "from": "src/apps/bip85.py:106-116 (`bip85.derive_mnemonic`, then `QRAlert(title, message=mnemonic)`): embit bip85"}
    if kind == "bip85_wif":
        return {"kind": kind, "payload": str(keys.bip85.derive_wif(keys.root(words["test12"]), index=spec["index"])),
                "from": "src/apps/bip85.py:144-147,172-174 (`str(bip85.derive_wif(root, index))`): embit bip85"}
    if kind == "bip85_xprv":
        return {"kind": kind, "payload": str(keys.bip85.derive_xprv(keys.root(words["test12"]), index=spec["index"])),
                "from": "src/apps/bip85.py:148-151,172-174 (`str(bip85.derive_xprv(root, index))`): embit bip85"}
    if kind == "bip85_entropy":
        raw = keys.bip85.derive_hex(keys.root(words["test12"]), num_bytes=spec["bytes"], index=spec["index"])
        return {"kind": kind, "payload": hexlify(raw).decode(),
                "from": "src/apps/bip85.py:152-174 (`hexlify(bip85.derive_hex(root, num_bytes, index))`): embit bip85"}
    if kind == "signed_psbt":
        return {"kind": kind, "payload": None,
                "from": "the signed PSBT the device answers (src/hosts/sd.py:114-142 `send_data`, src/hosts/qr.py:1071 "
                        "`send_data`): built by Bitcoin Core in regtest as `a_transaction_of_the_device` of journey.py "
                        "and judged by it; the bytes differ at every run"}
    raise SystemExit(f"unknown kind of expectation: {kind}")


def main() -> int:
    request = json.load(sys.stdin)
    embit, src = embit_at(request.get("embit_src"), request.get("legacy_root"))
    keys = Keys(embit)
    words = request["words"]
    forms = keys.xpub_forms(words["test12"], "m/84h/1h/0h")
    seen = {"fingerprint": forms["fingerprint"], "xpub": forms["xpub"],
            "address": keys.address(words["test12"], "m/84h/1h/0h", 0)}
    if seen != SELF_CHECK:
        raise SystemExit(f"embit at {src} does not derive the public vector of BIP-84: {seen}")
    out = {"embit": {"src": str(src), "commit": commit_of(src), "python": sys.version.split()[0]},
           "self_check": seen, "moments": {}}
    for m in request["moments"]:
        spec = dict(m["expect"])
        if m["name"] == "xpub.generated":
            # a key the device made: the words differ on the two sides, so the expectation of each
            # is made from the words its own panel showed (`payload` is the port's). Where they
            # could not be read, that side has none, and the line says why
            out["moments"][m["name"]] = {"kind": "xpub", "payload": None, "oracle_payload": None}
            for side in ("port", "oracle"):
                phrase = words.get(f"{side}:generated")
                if not phrase:
                    out["moments"][m["name"]].update({f"{side}_why": f"the words were not read from the panel of the {side}"})
                    continue
                expectation_ = expect(keys, {**spec, "words": f"{side}:generated"}, words)
                wanted = {f"{side}_payload": expectation_["payload"]}
                if side == "port":
                    wanted.update(expectation_)
                else:
                    wanted.update({"oracle_forms": {key: expectation_[key] for key in ("fingerprint", "xpub", "slip132", "origin")}})
                out["moments"][m["name"]].update(wanted)
        else:
            out["moments"][m["name"]] = expect(keys, spec, words)
    json.dump(out, indent=1, ensure_ascii=False, fp=sys.stdout)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
