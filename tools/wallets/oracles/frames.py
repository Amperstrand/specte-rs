#!/usr/bin/env python3
"""The frame corpus of the hypotheses: what a camera may be shown while a scan is open.

A *frame* is the text of one QR code (what ``scan``/``qr`` hand the camera: the console
protocol's ``frame``), prepared for the loaded test key and named by a hypothesis about the
upstream's behaviour — the review screens it shows, what it refuses and why. Each frame::

    {"id": "F1-wpkh", "text": <what the camera decodes>, "kind": "psbt", "about": <one line>,
     "network": "testnet"}

The corpus is built at exploration time, never committed: it needs embit, and embit is the
upstream's — Krux pins it editable from ``vendor/embit`` (``pyproject.toml``), SeedSigner pins
``embit==0.8.0`` in its requirements — so the frames are built in the oracle's own interpreter,
from the checkout the oracle runs (``hypotheses.py`` and ``explore.py --hypotheses`` do that;
``frames.py emit`` is what runs there). Nothing of an upstream is copied here: the builder uses
the upstreams' own way of making a PSBT for a key (Krux ``tests/test_psbt_input_amounts.py``,
SeedSigner ``tests/psbt_testing_util.py``: a ``DerivationPath`` carrying the master
fingerprint, a ``witness_utxo``/``non_witness_utxo``, fixed prevout hashes) and, where it can,
asks the upstream's own parser what it makes of every frame (``checks``, recorded with the
corpus so that it is known-good before any batch).

Secrets: the two phrases are public test vectors (BIP39's ``abandon … about`` — the phrase the
batch loads — and Trezor's all-``zoo`` 24-word vector). They are not keys, and nothing here is
a key: the corpus holds public keys, addresses, unsigned PSBTs and hashes.

Determinism: every prevout hash is a constant (sha256 of the frame's id), no wall-clock, no
random byte, no signature. ``sha256(frames)`` over the canonical JSON is the corpus's identity
(``tests``: two builds give the same hash).

    frames.py emit --wallet krux --checkout <dir>      # under the upstream's venv: the corpus as JSON
    frames.py show  --wallet krux --checkout <dir>     # the same, to read
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys

# BIP39's public test vector (Trezor's), the phrase the batch loads; and Trezor's all-`zoo`
# 24-word vector (entropy 0xff…ff) as "another key". Neither is a key.
TEST_PHRASE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
OTHER_PHRASE = " ".join(["zoo"] * 23 + ["vote"])

# the console's network → the coin type the frames are derived on (testnet and regtest share it)
COIN = {"main": ("main", 0), "testnet": ("testnet", 1), "test": ("testnet", 1), "regtest": ("testnet", 1),
        "M": ("main", 0), "T": ("testnet", 1), "R": ("testnet", 1)}
CHECKOUT_OPTION = {"krux": "--krux", "seedsigner": "--seedsigner"}
KINDS = ("psbt", "psbt-legacy", "psbt-other", "garbage", "psbt-truncated", "psbt-highfee", "psbt-unverified",
         "psbt-no-utxo", "policy", "seedqr", "seedqr-compact", "signmessage", "mnemonic")


# ----------------------------------------------------------------------------- the command line of an oracle
def wallet_of(cmd: list[str]) -> str | None:
    """The wallet of an oracle's command line: ``--frontend=<wallet>`` (the console's convention)."""
    for c in cmd:
        if isinstance(c, str) and c.startswith("--frontend="):
            return c.split("=", 1)[1]
    return None


def checkout_of(cmd: list[str], wallet: str) -> str | None:
    """The checkout the oracle runs (``--krux <dir>``, ``--seedsigner <dir>``), or None."""
    opt = CHECKOUT_OPTION.get(wallet)
    if opt:
        for i, c in enumerate(cmd):
            if c == opt and i + 1 < len(cmd):
                return os.path.abspath(cmd[i + 1])
            if isinstance(c, str) and c.startswith(opt + "="):
                return os.path.abspath(c.split("=", 1)[1])
    return None


def network_of(cmd: list[str]) -> str | None:
    """The network of an oracle's command line: the console passes it as the oracle's own
    first argument (``<oracle> <network> --frontend=<wallet>``), i.e. after its script."""
    script = next((i for i, c in enumerate(cmd) if isinstance(c, str) and c.endswith(".py")), 0)
    for c in cmd[script + 1:script + 2]:
        if c in COIN:
            return c
    return None


def canonical(frames: list[dict]) -> str:
    return json.dumps(frames, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_of(frames: list[dict]) -> str:
    return hashlib.sha256(canonical(frames).encode()).hexdigest()


# ----------------------------------------------------------------------------- from the explorer (any python)
def build(cmd: list[str], path, network: str | None = None, wallet: str | None = None) -> dict:
    """The corpus for the oracle ``cmd``, built once by the oracle's own interpreter and kept as
    ``path`` (``frames.json``); an existing file is loaded, not rebuilt. The corpus is
    ``{"wallet", "network", "sha256", "frames": [...], "checks": {...}, "embit": {...}}``."""
    from pathlib import Path

    w = wallet or wallet_of(cmd)
    if w not in CHECKOUT_OPTION:
        raise SystemExit(f"--hypotheses: the oracle's command line does not name a wallet this knows ({w})")
    net, _ = COIN.get(network or network_of(cmd) or "", (None, None))
    if net is None:
        raise SystemExit("--hypotheses: the oracle's command line does not name a network (regtest, testnet)")
    if net != "testnet":
        raise SystemExit("--hypotheses: the frame corpus is built for testnet and regtest only")
    path = Path(path)
    if path.is_file():
        corpus = json.loads(path.read_text(encoding="utf-8"))
        if corpus.get("wallet") == w and corpus.get("sha256") == sha256_of(corpus["frames"]):
            return corpus
    checkout = checkout_of(cmd, w)
    if not checkout or not os.path.isdir(checkout):
        raise SystemExit(f"--hypotheses: the oracle's command line does not name the checkout of {w} ({CHECKOUT_OPTION[w]} <dir>)")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("PYTHONPATH", None)   # the checkout decides what embit is (never a path of the caller's)
    # the oracle's interpreter (cmd[0]) runs the builder on the checkout it was given
    proc = subprocess.run([cmd[0], os.path.abspath(__file__), "emit", "--wallet", w, "--checkout", checkout],
                          capture_output=True, text=True, timeout=600, env=env)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise SystemExit("--hypotheses: the frame corpus was not built: " + (proc.stderr or proc.stdout)[-1200:])
    corpus = json.loads(proc.stdout)
    corpus["sha256"] = sha256_of(corpus["frames"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(corpus, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return corpus


# ----------------------------------------------------------------------------- in the oracle's interpreter
def _standins(checkout: str) -> None:
    """Krux's pure modules import the MicroPython names its own tests mock
    (``tests/conftest.py``, ``mp_modules``): the same names, as plain stand-ins — test-only,
    identified here. The board is the upstream's own ``tests.shared_mocks.board_amigo()`` where
    that file is at hand, else a config with the keys ``krux.kboard`` reads."""
    import random
    import time
    import types

    class Any:
        def __getattr__(self, name):
            return Any()

        def __call__(self, *a, **k):
            return Any()

    mods: dict = {"urandom": random, "ujson": json}
    for name in ("qrcode", "flash", "machine", "sensor", "lcd", "Maix", "fpioa_manager", "pmu", "image",
                 "shannon", "uos", "deflate", "base32", "base43", "secp256k1"):
        mods[name] = Any()
    try:
        from Crypto.Cipher import AES

        mods["ucryptolib"] = types.SimpleNamespace(aes=AES.new, MODE_ECB=AES.MODE_ECB, MODE_CBC=AES.MODE_CBC,
                                                   MODE_CTR=AES.MODE_CTR, MODE_GCM=AES.MODE_GCM)
    except Exception:  # noqa: BLE001
        pass
    try:
        sys.path.insert(0, checkout)
        from tests.shared_mocks import board_amigo

        mods["board"] = board_amigo()
    except Exception:  # noqa: BLE001
        mods["board"] = types.SimpleNamespace(config={
            "type": "amigo", "lcd": {"height": 320, "width": 480, "invert": 0, "dir": 40, "lcd_type": 1},
            "krux": {"pins": {"BUTTON_A": 16, "BUTTON_B": 20, "BUTTON_C": 23, "TOUCH_IRQ": 33, "LED_W": 32,
                              "I2C_SDA": 27, "I2C_SCL": 24},
                     "display": {"touch": True}}})
    sys.modules.update(mods)
    time.sleep_ms = lambda ms: None
    time.ticks_ms = lambda: 1


def emit(wallet: str, checkout: str) -> dict:
    """The corpus for ``wallet`` at ``checkout``. Runs under the wallet's own venv."""
    sys.path.insert(0, os.path.join(checkout, "src"))
    if wallet == "krux":   # the pin: pyproject.toml installs vendor/embit editable — before anything else
        sys.path.insert(0, os.path.join(checkout, "vendor", "embit", "src"))
    elif wallet == "seedsigner":
        pass
    else:
        raise SystemExit("no frames for %s" % wallet)
    import base64

    import embit
    from embit import bip32, bip39, script
    from embit.bip32 import parse_path
    from embit.descriptor import Descriptor
    from embit.networks import NETWORKS
    from embit.psbt import PSBT, DerivationPath
    from embit.transaction import Transaction, TransactionInput, TransactionOutput

    net = NETWORKS["test"]

    def root_of(phrase: str):
        return bip32.HDKey.from_seed(bip39.mnemonic_to_seed(phrase), version=net["xprv"])

    ours, other = root_of(TEST_PHRASE), root_of(OTHER_PHRASE)
    fp, fp2 = ours.my_fingerprint.hex(), other.my_fingerprint.hex()

    def key_at(root, path):
        """The upstreams' own record: the public key and `DerivationPath(master fingerprint, path)`."""
        d = parse_path(path)
        return root.derive(d).to_public().key, DerivationPath(root.my_fingerprint, d)

    def prevout(frame_id: str, n: int) -> bytes:
        return hashlib.sha256(b"WALLET-BEHAVIOR-08/%s/%d" % (frame_id.encode(), n)).digest()

    def psbt(frame_id: str, spends: list, outputs: list) -> bytes:
        """A PSBT v0 with one input per `spends` item `(root, path, value, utxo)`, `utxo` in
        "witness" | "previous" (a legacy input: its whole previous transaction, as Krux's
        `validate` demands) | None; and one output per `outputs` item `(value, script)`."""
        vin, records = [], []
        for i, (root, path, value, how) in enumerate(spends):
            pubkey, derivation = key_at(root, path)
            spk = script.p2pkh(pubkey) if how == "previous" else script.p2wpkh(pubkey)
            prev = None
            outpoint = prevout(frame_id, i)                    # a constant: no coin ever had it
            if how == "previous":
                # the transaction that funded the legacy coin: its txid is what the input spends
                prev = Transaction(vin=[TransactionInput(prevout(frame_id, 10 + i), 0)], vout=[TransactionOutput(value, spk)])
                outpoint = prev.txid()
            vin.append(TransactionInput(outpoint, 0))
            records.append((pubkey, derivation, value, spk, prev, how))
        tx = Transaction(vin=vin, vout=[TransactionOutput(value, spk) for value, spk in outputs])
        psbt_ = PSBT(tx)
        for i, (pubkey, derivation, value, spk, prev, how) in enumerate(records):
            psbt_.inputs[i].bip32_derivations[pubkey] = derivation
            if how == "witness":
                psbt_.inputs[i].witness_utxo = TransactionOutput(value, spk)
            elif how == "previous":
                psbt_.inputs[i].non_witness_utxo = prev
        return psbt_.serialize()

    def b64(raw: bytes) -> str:
        return base64.b64encode(raw).decode()

    WPKH = "m/84h/1h/0h/0/0"
    their_addr = script.p2wpkh(key_at(other, WPKH)[0])
    our_addr = script.p2wpkh(key_at(ours, WPKH)[0])
    frames: list[dict] = []

    def add(fid: str, text: str, kind: str, about: str, expect: str) -> None:
        assert kind in KINDS, kind
        frames.append({"id": fid, "text": text, "kind": kind, "about": about, "network": "testnet", "expect": expect})

    f1 = b64(psbt("F1-wpkh", [(ours, WPKH, 100_000, "witness")], [(99_000, their_addr)]))
    add("F1-wpkh", f1, "psbt", "a valid p2wpkh PSBT spending the loaded key's coin at m/84h/1h/0h/0/0 to another key's "
        "address, its witness UTXO declared, a fee of 1 %",
        "the review screens (inputs, spend, fee), then the sign menu")
    add("F1-pkh", b64(psbt("F1-pkh", [(ours, "m/44h/1h/0h/0/0", 100_000, "previous")], [(99_000, their_addr)])), "psbt-legacy",
        "a valid p2pkh PSBT for the same seed at m/44h/1h/0h/0/0 — not the script type the key was loaded with — with "
        "its whole previous transaction",
        "Krux: a 'Path mismatch' warning before the review; SeedSigner: the review (a seed signs any of its script types)")
    add("F2-other", b64(psbt("F2-other", [(other, WPKH, 100_000, "witness")], [(99_000, our_addr)])), "psbt-other",
        "the same shape for ANOTHER key (the all-zoo phrase) paying the loaded key's address: no input is the loaded key's",
        "SeedSigner refuses before any review ('Seed Can't Sign'); Krux shows the review and fails at signing")
    add("F3-garbage", "cHNidP8B not a psbt: garbage", "garbage", "not a code in any format the wallets read",
        "an error: the parser's own refusal")
    add("F5-truncated", f1[: len(f1) // 2], "psbt-truncated", "F1-wpkh's base64 cut in half",
        "an error (or what a parser makes of a half code)")
    add("F4-highfee", b64(psbt("F4-highfee", [(ours, WPKH, 100_000, "witness")], [(70_000, their_addr)])), "psbt-highfee",
        "F1 with a fee of 30 % of what is spent (Krux warns from 10 %, SeedSigner from 25 %)",
        "Krux: 'High fees!' + Proceed?; SeedSigner: the 'High Fee!' warning page")
    add("F4-unverified", b64(psbt("F4-unverified", [(ours, WPKH, 100_000, "witness"), (ours, "m/84h/1h/0h/1/0", 100_000, "witness")],
                                    [(199_000, their_addr)])), "psbt-unverified",
        "two inputs, each with its witness UTXO only: no previous transaction backs an amount",
        "Krux: 'Unverified input amounts!' + Proceed? (two inputs or more); SeedSigner: the review")
    add("F4-no-utxo", b64(psbt("F4-no-utxo", [(ours, WPKH, 100_000, "witness"), (other, WPKH, 50_000, None)],
                                [(140_000, their_addr)])), "psbt-no-utxo",
        "two inputs, the second without any UTXO: its amount cannot be known",
        "both refuse, each in its own words")
    cosigners = ",".join("[%s/48h/1h/0h/2h]%s/<0;1>/*" % (r.my_fingerprint.hex(), r.derive(parse_path("m/48h/1h/0h/2h")).to_public().to_base58(version=net["xpub"]))
                         for r in (ours, other))
    policy = "wsh(sortedmulti(2,%s))" % cosigners
    Descriptor.from_string(policy)   # what both upstreams do with the text
    add("F6-policy", policy, "policy", "a 2-of-2 multisig wallet policy (an output descriptor) naming the loaded key and "
        "another key, testnet, m/48h/1h/0h/2h",
        "Krux: the wallet is loaded (or 'Invalid Descriptor' against a single-sig key); SeedSigner: the descriptor checks")
    from embit.bip39 import WORDLIST

    def seedqr(phrase: str) -> str:
        """The SeedQR: each word as its 4-digit index in the wordlist (the form both read:
        Krux `mnemonic_loader.py:359-363`, SeedSigner `SeedQrDecoder`)."""
        return "".join("%04d" % WORDLIST.index(w) for w in phrase.split())

    add("F7-seedqr", seedqr(TEST_PHRASE), "seedqr", "the SeedQR of the test phrase: 12 words as 48 digits",
        "where a seed is expected: the key loads; elsewhere a wrong-type or invalid code")
    add("F7-seedqr-other", seedqr(OTHER_PHRASE), "seedqr", "the SeedQR of another public phrase: 24 words as 96 digits",
        "where a seed is expected: ANOTHER key loads")
    if wallet == "seedsigner":   # the SeedSigner oracle takes a binary code after `hex:`; the Krux oracle takes text only
        add("F7-compact", "hex:" + bip39.mnemonic_to_bytes(TEST_PHRASE).hex(), "seedqr-compact",
            "the CompactSeedQR of the test phrase (its 16 entropy bytes)", "where a seed is expected: the key loads")
    add("F8-signmessage", "signmessage m/84h/1h/0h/0/0 ascii:WALLET-BEHAVIOR-08 test message", "signmessage",
        "a message-signing request for the loaded key's address at m/84h/1h/0h/0/0 (the Sparrow/Specter form)",
        "Krux: the message review; SeedSigner: the feature is disabled by default")
    add("F9-words", TEST_PHRASE, "mnemonic", "the test phrase as text, words separated by spaces",
        "where a seed is expected: the key loads")
    add("F9-words-other", OTHER_PHRASE, "mnemonic", "another public phrase (24 words) as text",
        "where a seed is expected: ANOTHER key loads")

    embit_at = os.path.abspath(embit.__file__)
    vendored = "vendor/embit" in embit_at
    checks = _check(wallet, checkout, frames)
    return {"wallet": wallet, "network": "testnet", "frames": frames, "checks": checks,
            "embit": {"path": "vendor/embit" if vendored else "site-packages",
                      # the code's own version: the vendored package's pyproject, else the installed distribution's
                      "version": _pyproject_version(os.path.join(checkout, "vendor", "embit", "pyproject.toml")) if vendored else _dist_version()},
            "fingerprints": {"loaded key": fp, "other key": fp2}}


def _pyproject_version(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.startswith("version"):
                    return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return "unknown"


def _dist_version() -> str:
    try:
        import importlib.metadata as m

        return m.version("embit")
    except Exception:  # noqa: BLE001
        return "unknown"


def _check(wallet: str, checkout: str, frames: list[dict]) -> dict:
    """What the upstream's own code makes of each frame, where a function of it can be asked
    without its pages. A check that cannot run says so; it never fails the build."""
    out: dict = {}
    try:
        if wallet == "krux":
            _standins(checkout)
            from krux.key import TYPE_SINGLESIG, Key
            from krux.psbt import PSBTSigner
            from krux.qr import FORMAT_PMOFN
            from krux.wallet import Wallet, parse_wallet
            from embit.networks import NETWORKS

            def wallet_for(phrase):
                return Wallet(Key(phrase, TYPE_SINGLESIG, NETWORKS["test"]))

            for f in frames:
                r = {}
                if f["kind"].startswith("psbt") or f["kind"] == "garbage":   # what the Sign›PSBT scan hands PSBTSigner
                    for label, phrase in (("with the loaded key", TEST_PHRASE), ("with its own key", OTHER_PHRASE)):
                        try:
                            s = PSBTSigner(wallet_for(phrase), f["text"], FORMAT_PMOFN)
                            o, pct = s.outputs()
                            v = "PSBTSigner ok, policy %s, %d screens, fee %s%%, unverified amounts %s, path mismatch %r" % (
                                s.policy.get("type"), len(o), pct, s.unverified_input_amounts(), s.path_mismatch())
                            try:
                                s.sign()
                                v += ", sign: %d signature" % len(s.psbt.inputs[0].partial_sigs)
                            except Exception as e:  # noqa: BLE001
                                v += ", sign: %r" % (e,)
                            r[label] = v
                        except Exception as e:  # noqa: BLE001
                            r[label] = "%s: %s" % (type(e).__name__, e)
                elif f["kind"] == "policy":
                    try:
                        r["parse_wallet"] = "ok, %d keys" % len(parse_wallet(f["text"])[0].keys)
                    except Exception as e:  # noqa: BLE001
                        r["parse_wallet"] = "%s: %s" % (type(e).__name__, e)
                elif f["kind"] == "seedqr":
                    from embit.bip39 import WORDLIST

                    r["load_key_from_qr_code"] = "words: " + " ".join(WORDLIST[int(f["text"][i:i + 4])] for i in range(0, len(f["text"]), 4))[:60]
                else:
                    r["-"] = "not a function of the upstream: read, not run"
                out[f["id"]] = r
        else:
            sys.path.insert(0, os.path.join(checkout, "src"))
            from seedsigner.models.decode_qr import DecodeQR
            from seedsigner.models.psbt_parser import PSBTParser
            from seedsigner.models.seed import Seed
            from seedsigner.models.settings_definition import SettingsConstants

            for f in frames:
                data = bytes.fromhex(f["text"][4:]) if f["text"].startswith("hex:") else f["text"]   # as its camera yields it
                d = DecodeQR()
                st = d.add_data(data)
                r = {"detect_segment_type": d.qr_type, "status": str(st)}
                if d.is_complete and d.is_psbt:
                    psbt = d.get_psbt()
                    for label, phrase in (("with the loaded key", TEST_PHRASE), ("with its own key", OTHER_PHRASE)):
                        try:
                            p = PSBTParser(psbt, seed=Seed(phrase.split()), network=SettingsConstants.REGTEST)
                            r[label] = "PSBTParser ok, spend %d, change %d, fee %d, warnings %s" % (p.spend_amount, p.change_amount, p.fee_amount, p.warnings)
                        except Exception as e:  # noqa: BLE001
                            r[label] = "%s: %s" % (type(e).__name__, e)
                out[f["id"]] = r
    except Exception as e:  # noqa: BLE001
        out["_"] = "the upstream's code could not be asked: %s: %s" % (type(e).__name__, e)
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("emit", "show"))
    p.add_argument("--wallet", required=True, choices=sorted(CHECKOUT_OPTION))
    p.add_argument("--checkout", required=True)
    a = p.parse_args()
    if a.what == "show":
        import tempfile

        with tempfile.TemporaryDirectory(prefix="wb08-frames-") as tmp:
            corpus = build([sys.executable, "regtest", "--frontend=" + a.wallet, CHECKOUT_OPTION[a.wallet], a.checkout], tmp)
        for f in corpus["frames"]:
            print("%-16s %-15s %5d  %s" % (f["id"], f["kind"], len(f["text"]), f["about"][:90]))
        print("sha256", corpus["sha256"], "embit", corpus["embit"])
        for fid, r in corpus["checks"].items():
            print(" ", fid, json.dumps(r, ensure_ascii=False)[:300])
        return 0
    sys.stdout.write(json.dumps(emit(a.wallet, os.path.abspath(a.checkout)), ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
