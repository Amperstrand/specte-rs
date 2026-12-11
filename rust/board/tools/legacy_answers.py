#!/usr/bin/env python3
"""What the legacy answers on the wire, kept as vectors for the crates of the port: the
signature on every input (#181) and the PSBT it answers a `sign` with (#182).

    # the oracle alone, in a network namespace (its three ports are fixed)
    <netns> .venv/bin/python rust/board/tools/legacy_answers.py record --out <dir>

The oracle is the legacy simulator with the test mnemonic of the stories at its main menu,
regtest (`usb_wire.Oracle`). A node of Bitcoin Core of the run builds the transactions as the
proof of the wire builds them (`journey.Core`, `a_transaction_of_the_device`), and the tool
writes a few from what Core built: a second input, an output of the device's wallet with its
derivation, a sighash type on an input, unknown keys in the three maps, a global xpub after
the version, an unknown global key before the transaction, and coins of two other forms of
wallet, P2SH-P2WPKH and P2PKH, whose wallets are added first as a host adds them. Every
request goes on the wire in the framing of the proof, a tap on `Confirm` signs, and what the
oracle answered is kept byte for byte. Nothing of the port is in this file.

`record` writes `rust/wallet/src/signing/oracle_answers.json` (the vectors
`rust/wallet/src/signing/oracle.rs` and `rust/crypto/src/sign.rs` replay: by case, the request
in base64, the answer of the oracle, the `addwallet` requests the device had before it, and a
row by input) and, under `--out`, `transcript.txt` (what was written and read, exchange by
exchange), `simulator.log` and `sources.json` (the oracle, Core, the packages, the hour). The test of the tools, `test_legacy_answers.py`, needs no oracle: it
holds the reader of the maps and the shape of the vectors file.

The digests and the first nonce of every signature are read with `embit` of PyPI (with the
binding of libsecp256k1 it ships), never with the port, so the vectors say of themselves what
the port has to reproduce:

    uv pip install --python .venv/bin/python embit

`grinds` of an input is the counter the legacy needed: 0 when its first nonce already gave an
R under 2^225, else the counter whose extra nonce gave the signature the oracle answered
(embit `ec.py:218-232`).
"""

from __future__ import annotations

import argparse
import base64
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))

import journey  # noqa: E402
import usb_wire  # noqa: E402

VECTORS = ROOT / "rust" / "wallet" / "src" / "signing" / "oracle_answers.json"
ABOUT = ("What the legacy simulator (the oracle, fa39eb7) answered on its USB wire to `sign <psbt>`, "
         "for transactions of the test mnemonic of the stories on regtest, with for every input "
         "the digest, the derivation and the DER signature of the oracle. Replayed against the "
         "signer of the port by rust/wallet/src/signing/oracle.rs. Made by "
         "rust/board/tools/legacy_answers.py record.")
# the chain of the oracle's tree to the embit it froze: specter-diy fa39eb7, its submodule
# f469-disco ada1de2, and in it libs/common/embit eb6104f (diybitcoinhardware/embit)
LEGACY = {
    "tree": "fa39eb7f9787c59a2a7f47e7970b2f281be606cd",
    "f469-disco": "ada1de273a08701a7c504d6b348677246c48f957",
    "embit": "eb6104fd85d3becabba628756cd5e1b75619f3a1",
    "the grind": "src/embit/ec.py:218-232 (PrivateKey.sign)",
    "the answer": "src/embit/psbtview.py:897-943 (PSBTView.write_to with CompressMode.PARTIAL); "
                  "src/apps/wallets/manager.py:850-987 (preprocess_psbt), :1010-1037 (sign_psbtview)",
}
SINGLES = 40  # one input each: about half grind, as a signer that renounces a high R needs
CONFIRM = "Confirm"
HARDENED = 0x80000000


# The maps of a PSBT, as bytes. The tool moves two pairs of the global map of a request the
# legacy has to copy as it came; it judges nothing here.


def read_varint(buf: bytes, at: int) -> tuple[int, int]:
    first = buf[at]
    at += 1
    if first == 0xfd:
        return int.from_bytes(buf[at:at + 2], "little"), at + 2
    if first == 0xfe:
        return int.from_bytes(buf[at:at + 4], "little"), at + 4
    if first == 0xff:
        return int.from_bytes(buf[at:at + 8], "little"), at + 8
    return first, at


def varint(n: int) -> bytes:
    if n < 0xfd:
        return bytes([n])
    if n <= 0xffff:
        return b"\xfd" + n.to_bytes(2, "little")
    if n <= 0xffffffff:
        return b"\xfe" + n.to_bytes(4, "little")
    return b"\xff" + n.to_bytes(8, "little")


MAGIC = b"psbt\xff"


def maps_of(raw: bytes) -> list[list[tuple[bytes, bytes]]]:
    """The maps of a PSBT in bytes: the global map, then one by input, then one by output.
    Each is a list of (key, value) in the order of the bytes."""
    if raw[:5] != MAGIC:
        raise ValueError("not a PSBT: no magic")
    at = 5
    maps: list[list[tuple[bytes, bytes]]] = []
    while at < len(raw):
        pairs: list[tuple[bytes, bytes]] = []
        while True:
            length, at = read_varint(raw, at)
            key = raw[at:at + length]
            at += length
            if key == b"":
                break
            length, at = read_varint(raw, at)
            value = raw[at:at + length]
            at += length
            pairs.append((key, value))
        maps.append(pairs)
    return maps


def bytes_of(maps: list[list[tuple[bytes, bytes]]]) -> bytes:
    out = bytearray(MAGIC)
    for pairs in maps:
        for key, value in pairs:
            out += varint(len(key)) + key + varint(len(value)) + value
        out += b"\x00"
    return bytes(out)


def counts(global_map: list[tuple[bytes, bytes]]) -> tuple[int, int]:
    """The inputs and the outputs of the unsigned transaction of the global map: past its
    version, the count of the inputs, each (its 36 bytes, its empty script, its sequence),
    then the count of the outputs."""
    tx = dict(global_map)[b"\x00"]
    at = 4
    inputs, at = read_varint(tx, at)
    for _ in range(inputs):
        at += 36
        length, at = read_varint(tx, at)
        at += length + 4
    outputs, _ = read_varint(tx, at)
    return inputs, outputs


def moved(raw: bytes, first: str) -> bytes:
    """The same PSBT with its global map reordered: the pairs whose key type is `first` (two
    hex digits) come before the others."""
    maps = maps_of(raw)
    chosen = [pair for pair in maps[0] if pair[0][:1].hex() == first]
    maps[0] = chosen + [pair for pair in maps[0] if pair[0][:1].hex() != first]
    return bytes_of(maps)


def fields(pairs: list[tuple[bytes, bytes]]) -> list[str]:
    """The key types of a map as two hex digits each, in the order of the bytes."""
    return [key[:1].hex() for key, _ in pairs]


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def unb64(text: str) -> bytes:
    return base64.b64decode("".join(text.split()))


# The keys, under embit: never under the port.


class Keys:
    """The test mnemonic under embit: the root, and what the vectors read from it."""

    def __init__(self):
        from embit import bip32, bip39  # embit of PyPI, in the venv (the docstring of the file)

        self.words = journey.TEST_WORDS
        self.root = bip32.HDKey.from_seed(bip39.mnemonic_to_seed(self.words))
        self.fingerprint = self.root.child(0).fingerprint
        if self.fingerprint.hex() != journey.TEST_FINGERPRINT:
            raise ValueError(f"the test mnemonic gives the fingerprint {self.fingerprint.hex()}, "
                             f"the stories say {journey.TEST_FINGERPRINT}")

    def account(self, purpose: int) -> tuple[str, list[int]]:
        """The account at `m/<purpose>h/1h/0h`: its key as the wire names it
        (`[fingerprint/path]tpub`), and its derivation."""
        derivation = [purpose | HARDENED, 1 | HARDENED, 0 | HARDENED]
        xpub = self.root.derive(derivation).to_public().to_base58(bytes.fromhex("043587cf"))
        return f"[{self.fingerprint.hex()}/{purpose}h/1h/0h]{xpub}", derivation

    def private(self, derivation: list[int]):
        """The private key at a derivation (a hardened step counts from 0x80000000)."""
        return self.root.derive(derivation).key

    def public(self, derivation: list[int]):
        """The public key at a derivation."""
        return self.root.derive(derivation).to_public().key

    @staticmethod
    def signature(digest: bytes, key, counter: int) -> bytes:
        """The DER signature of libsecp256k1 for a digest: with the RFC6979 nonce alone for 0,
        and from 1 with the counter in 32 bytes little-endian as the extra nonce data, which
        is what embit's `PrivateKey.sign` asks for (`ec.py:218-232`)."""
        from embit import ec
        from embit.misc import secp256k1  # the binding of libsecp256k1 that embit ships

        if counter == 0:
            sig = secp256k1.ecdsa_sign(digest, key._secret)
        else:
            sig = secp256k1.ecdsa_sign(digest, key._secret, None, counter.to_bytes(32, "little"))
        return bytes(ec.Signature(sig).serialize())


def path_text(derivation: list[int]) -> str:
    return "m" + "".join(f"/{step & 0x7fffffff}{'h' if step & HARDENED else ''}" for step in derivation)


def inputs_of(keys: Keys, request: str, answer: str) -> list[dict]:
    """A row by input of a request the oracle signed, with the derivation the request names
    for the device's fingerprint: the digest of the input and the signature the oracle
    answered, with the counter that gave it."""
    from embit.psbt import PSBT

    asked, got = PSBT.from_base64(request), PSBT.from_base64(answer)
    rows = []
    for index, (inp, signed) in enumerate(zip(asked.inputs, got.inputs)):
        mine = [(pub, der) for pub, der in inp.bip32_derivations.items()
                if der.fingerprint == keys.fingerprint and pub in signed.partial_sigs]
        if not mine:
            continue
        sighash = inp.sighash_type if inp.sighash_type is not None else 1
        digest = bytes(asked.sighash(index, sighash=sighash))
        for pub, der in mine:
            signature = bytes(signed.partial_sigs[pub])
            if len(signature) < 66 or signature[-1] != sighash:
                raise ValueError(f"input {index}: not a signature with its sighash byte")
            der_bytes = signature[:-1]
            if len(der_bytes) > 70:
                raise ValueError(f"input {index}: the oracle answered a signature over 70 bytes")
            key = keys.private(der.derivation)
            row = {
                "index": index,
                "path": path_text(der.derivation),
                "fingerprint": der.fingerprint.hex(),
                "pubkey": pub.sec().hex(),
                "sighash": sighash,
                "digest": digest.hex(),
                "der": der_bytes.hex(),
                "first_nonce_bytes": len(keys.signature(digest, key, 0)),
                "grinds": 0,
            }
            if keys.signature(digest, key, 0) != der_bytes:
                # the first nonce gave a high R: the counter whose nonce gave the oracle's
                for counter in range(1, 201):
                    if keys.signature(digest, key, counter) == der_bytes:
                        row["grinds"] = counter
                        break
                else:
                    raise ValueError(f"input {index}: no counter of 1 to 200 gives the oracle's signature")
            rows.append(row)
    if not rows:
        raise ValueError("no input of the request names the device's key with a signature in the answer")
    return rows


# record: the oracle makes the vectors.


def version_of(program: str) -> str:
    try:
        said = subprocess.run([program, "-version"], capture_output=True, text=True, timeout=20)
        return (said.stdout or said.stderr).splitlines()[0].strip()
    except (OSError, IndexError, subprocess.SubprocessError):
        return "unknown"


def package_version(name: str) -> str:
    try:
        from importlib.metadata import version

        return version(name)
    except Exception:
        return "unknown"


def record(args) -> int:
    """The oracle on every case; the vectors are what it answered."""
    from embit import script
    from embit.descriptor.checksum import checksum
    from embit.psbt import PSBT, DerivationPath
    from embit.transaction import SIGHASH

    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    transcript = out / "transcript.txt"
    transcript.write_text("", encoding="utf-8")
    began = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    keys = Keys()
    oracle = usb_wire.Oracle(out)
    cases: list[dict] = []

    def say(text: str) -> None:
        print(text, flush=True)
        with open(transcript, "a", encoding="utf-8") as kept:
            kept.write(text + "\n")

    def tap_when_shown(text: str) -> None:
        """A tap once the screen has the button: a wallet to confirm takes longer to show
        than a tap of the proof of the wire waits."""
        for _ in range(50):
            shown = oracle.session.current_screen()
            if any(button.get("text") == text for button in shown.get("buttons") or []):
                break
            time.sleep(0.1)
        else:
            raise ValueError(f"the oracle shows no button {text!r}: {json.dumps(shown)[:400]}")
        oracle.tap(text)

    def ask(name: str, request: bytes, tap: str | None = CONFIRM) -> bytes:
        writes = usb_wire.reads_of(request)
        answer = usb_wire.ask(usb_wire.ORACLE, writes, tap=(lambda: tap_when_shown(tap)) if tap else None,
                              tap_name=tap, pause=usb_wire.PAUSE if len(writes) < 3 else 0.1)
        got = usb_wire.exchanges_of(answer)
        say("\n".join(usb_wire.lines_of(name, answer)))
        for exchange in got:
            say(f"    answer: {exchange['reply'][:240]!r}")
        if len(got) != 1:
            raise ValueError(f"{name}: {len(got)} exchanges where one was meant")
        return usb_wire.body({**answer, "exchanges": got})

    added: list[str] = []  # the wallets the host added before the cases that need them

    def signed(name: str, shape: str, psbt: str) -> None:
        said = ask(name, b"sign " + psbt.encode("ascii") + b"\r\n")
        text = said.decode("ascii")
        if not text.startswith("cHNi"):
            raise ValueError(f"{name}: the oracle refused: {text[:200]!r}")
        case = {"name": name, "shape": shape, "request": psbt, "oracle": text,
                "wallets": list(added), "inputs": inputs_of(keys, psbt, text)}
        cases.append(case)
        say(f"    inputs: {[(row['path'], row['grinds']) for row in case['inputs']]}")

    def wallet_of_core(core: journey.Core, name: str, descriptor: str) -> None:
        """A wallet of Core that watches a ranged descriptor (without its checksum)."""
        core.call("createwallet", name, "true")
        core.call("importdescriptors", json.dumps([{"desc": f"{descriptor}#{checksum(descriptor)}",
                                                      "timestamp": 0}]), wallet=name)

    def address_of(core: journey.Core, descriptor: str) -> str:
        """The first address a single (not ranged) descriptor derives."""
        return core.ask("deriveaddresses", f"{descriptor}#{checksum(descriptor)}")[0]

    def unspent(core: journey.Core, wallet: str, at_least: int = 1) -> list[dict]:
        coins = sorted(core.ask("listunspent", "1", wallet=wallet), key=lambda c: (c["txid"], c["vout"]))
        if len(coins) < at_least:
            raise ValueError(f"{wallet}: Core sees {len(coins)} coin(s) where {at_least} were sent")
        return coins

    def psbt_of(core: journey.Core, wallet: str, coins: list[dict], amount: str) -> str:
        """A transaction of the coins to an address of the miner, the change to another, as
        `journey.Core.psbt` builds one."""
        to = core.call("getnewaddress", wallet="miner")
        options = {"includeWatching": True, "changeAddress": core.call("getnewaddress", wallet="miner"),
                   "subtractFeeFromOutputs": [0]}
        return core.ask("walletcreatefundedpsbt",
                        json.dumps([{"txid": coin["txid"], "vout": coin["vout"]} for coin in coins]),
                        json.dumps([{to: amount}]), "0", json.dumps(options), wallet=wallet)["psbt"]

    core = journey.Core(args.bitcoind)
    try:
        account, derivation = keys.account(84)
        # 1. one input, native Segwit, as the proof of the wire builds it
        for n in range(args.singles):
            signed(f"single {n + 1}", "one input of the Default wallet, the change to the host",
                   journey.a_transaction_of_the_device(core) or "")
        # 2. two inputs of the Default wallet, one output
        wallet_of_core(core, "two", f"wpkh({account}/0/*)")
        core.call("sendtoaddress", address_of(core, f"wpkh({account}/0/0)"), "0.5", wallet="miner")
        core.call("sendtoaddress", address_of(core, f"wpkh({account}/0/0)"), "0.5", wallet="miner")
        core.mine(1)
        signed("two inputs", "two inputs of the Default wallet, one output",
               psbt_of(core, "two", unspent(core, "two", 2)[:2], "0.9"))
        # 3. an output of the device's wallet with its derivation: the change of the host is paid
        #    to the first receiving address of the wallet instead (the scope holds the output:
        #    the transaction of a PSBT is made of the scopes when it is written)
        base = journey.a_transaction_of_the_device(core) or ""
        change = PSBT.from_base64(base)
        at = [84 | HARDENED, 1 | HARDENED, 0 | HARDENED, 0, 0]
        change.outputs[1].script_pubkey = script.p2wpkh(keys.public(at))
        change.outputs[1].bip32_derivations[keys.public(at)] = DerivationPath(keys.fingerprint, at)
        signed("change output", "one input; the second output pays the wallet at its first address and names its derivation",
               change.to_base64())
        # 4. a sighash type on the input
        typed = PSBT.from_base64(base)
        typed.inputs[0].sighash_type = SIGHASH.ALL
        signed("sighash type", "the input names SIGHASH_ALL (01) as its type", typed.to_base64())
        # 5. unknown keys in the three maps
        unknowns = PSBT.from_base64(base)
        unknowns.unknown[b"\x07unknown-global"] = b"the global map is copied as it came"
        unknowns.inputs[0].unknown[b"\x09unknown-input"] = b"dropped from the input"
        unknowns.outputs[0].unknown[b"\x0bunknown-output"] = b"dropped from the output"
        signed("unknown keys", "an unknown key in the global map, in the input and in the first output",
               unknowns.to_base64())
        # 6. a global xpub, after the version (the order Core and embit write is before it)
        xpubbed = PSBT.from_base64(base)
        xpubbed.xpubs[keys.root.derive(derivation).to_public()] = DerivationPath(keys.fingerprint, derivation)
        signed("xpub after the version", "a global xpub after the version field",
               b64(moved(unb64(xpubbed.to_base64()), "01")))
        # 7. an unknown global key before the transaction
        early = PSBT.from_base64(base)
        early.unknown[b"\x08unknown-global"] = b"before the transaction"
        signed("unknown global first", "an unknown key of the global map before the unsigned transaction",
               b64(moved(unb64(early.to_base64()), "08")))
        # 8. two other forms of wallet: their coins, their wallets added as a host adds them
        for name, form, purpose, shape in (
            ("Wrapped", "sh(wpkh({account}/{{0,1}}/*))", 49, "P2SH-P2WPKH, a nested Segwit input"),
            ("Legacy", "pkh({account}/{{0,1}}/*)", 44, "P2PKH, a legacy input"),
        ):
            account_key, _ = keys.account(purpose)
            descriptor = form.format(account=account_key)
            request = f"{name}&{descriptor}#{checksum(descriptor)}"
            said = ask(f"addwallet {name}", f"addwallet {request}".encode("ascii") + b"\r\n")
            if said != b"success":
                raise ValueError(f"addwallet {name}: the oracle answered {said[:200]!r}")
            added.append(request)
            single = descriptor.replace("{0,1}", "0")
            wallet_of_core(core, name.lower(), single)
            core.call("sendtoaddress", address_of(core, single.replace("/*", "/0")), "0.5", wallet="miner")
            core.mine(1)
            signed(shape, f"a coin of the wallet {name} of the device, added by the host: {descriptor}",
                   psbt_of(core, name.lower(), unspent(core, name.lower())[:1], "0.4"))
    except Exception as error:
        say(f"STOPPED: {error!r}")
        raise
    finally:
        core.stop()
        oracle.close()

    said = oracle.say()
    sources = {
        "began": began, "ended": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "oracle": said, "core": version_of(args.bitcoind), "bitcoind": args.bitcoind,
        "embit": package_version("embit"), "secp256k1": package_version("secp256k1"),
        "singles": args.singles, "cases": len(cases),
        "inputs": sum(len(case["inputs"]) for case in cases),
        "that grind": sum(row["grinds"] > 0 for case in cases for row in case["inputs"]),
    }
    (out / "sources.json").write_text(json.dumps(sources, indent=1) + "\n", encoding="utf-8")
    vectors = {
        "about": ABOUT, "legacy": LEGACY,
        "oracle": {**said, "recorded": sources["ended"]},
        "cases": cases,
    }
    args.vectors.parent.mkdir(parents=True, exist_ok=True)
    args.vectors.write_text(json.dumps(vectors, indent=1) + "\n", encoding="utf-8")
    say(f"wrote {args.vectors} ({len(cases)} cases, {sources['inputs']} inputs, "
        f"{sources['that grind']} that grind)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("what", choices=("record",))
    parser.add_argument("--out", type=Path, required=True, help="where the transcript goes")
    parser.add_argument("--vectors", type=Path, default=VECTORS,
                        help="record: the vectors file that is written")
    parser.add_argument("--singles", type=int, default=SINGLES, help="how many transactions of one input")
    parser.add_argument("--bitcoind", default=shutil.which("bitcoind") or "bitcoind")
    args = parser.parse_args()
    try:
        from embit import bip32  # noqa: F401  (embit of PyPI: the docstring of the file says how)
    except ImportError as error:
        parser.error(f"the recorder reads the digests with embit of PyPI, which is not in this venv "
                     f"(uv pip install --python .venv/bin/python embit): {error}")
    return record(args)


if __name__ == "__main__":
    sys.exit(main())
