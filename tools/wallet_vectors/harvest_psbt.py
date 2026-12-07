#!/usr/bin/env python3
"""Harvest pass H2 of the PSBTs: the test vectors of BIP-174 and of HWI's ``test_psbt.json``,
read from the pinned copies under the scratch directory. Nothing is typed: every PSBT, key
and result comes from the files, and the signatures a source names are read from its PSBTs
with the legacy's own PSBT reader (``embit``, read only).

A signing vector keeps the signatures of the source apart from ``expected`` (key
``signatures`` of the vector): nonces are not reproduced byte for byte, so the harness
compares them with the ``verify-signature`` rule, and what is signed, by which key and with
which sighash byte (``expected.signed``) with ``exact``.

From the worktree root::

    PYTHONDONTWRITEBYTECODE=1 python3 tools/wallet_vectors/harvest_psbt.py \\
        --upstream /tmp/opencode/specter-wallet/upstream --testbed /path/to/specter-diy-testbed
"""

import argparse
import base64
import hashlib
import json
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path

sys.dont_write_bytecode = True  # the legacy tree is only read

PINS = {
    "hwi": {
        "repo": "bitcoin-core/HWI",
        "commit": "e63a0af2bf5c7c60b8cc71d99aba59068e8be0f0",
        "path": "test/data/test_psbt.json",
        "stem": "hwi_psbt",
        "sha256": "0e7aa152b81eace8d636e53b9e304b38078cd36bacb2e63d46a15b4388402915",
    },
    "bip174": {
        "repo": "bitcoin/bips",
        "commit": "c597d68e983096f623817c9feb1692d46722eb89",
        "path": "bip-0174.mediawiki",
        "stem": "bip174",
        "sha256": "1c73b0d4afe3bf1805656968010261964a3657bf116aa371201dec6d0999047f",
    },
}


class Vectors:
    """The vector file of one source."""

    def __init__(self, name, raw):
        pin = PINS[name]
        digest = hashlib.sha256(raw).hexdigest()
        if digest != pin["sha256"]:
            raise SystemExit("%s: sha256 %s is not the pinned copy" % (pin["path"], digest))
        source = {"repo": pin["repo"], "commit": pin["commit"], "path": pin["path"]}
        source["url"] = "https://github.com/%s/blob/%s/%s" % (pin["repo"], pin["commit"], pin["path"])
        self.name, self.source = name, source
        self.counts, self.left_out = Counter(), Counter()
        self.document = {
            "schema": 1,
            "source": source,
            "upstream": {"path": Path(pin["path"]).name, "sha256": digest},
            "vectors": [],
        }

    def add(self, kind, given, expected, compare, tags=(), signatures=None, strict=False):
        if strict:
            # the source names its nonce generation: the crate must produce the same bytes
            expected = dict(expected, signatures=signatures)
            signatures = None
        self.counts[kind] += 1
        vector = OrderedDict(
            [
                ("schema", 1),
                ("id", "%s/%s-%03d" % (kind, self.name, self.counts[kind])),
                ("kind", kind),
                ("source", self.source),
                ("network", None),
                ("given", given),
                ("intermediary", {}),
                ("expected", expected),
                ("compare", list(compare)),
                ("tags", list(tags)),
            ]
        )
        if signatures is not None:
            vector["signatures"] = signatures
        self.document["vectors"].append(vector)

    def write(self, out):
        target = out / (PINS[self.name]["stem"] + ".json")
        with open(target, "w") as handle:
            json.dump(self.document, handle, indent=1)
            handle.write("\n")
        print("%s: %d vectors %s" % (target, len(self.document["vectors"]), dict(sorted(self.counts.items()))))


def signatures(psbt):
    """The signatures a PSBT carries: input, public key, sighash byte and DER."""
    found = [
        OrderedDict([("input", index), ("pubkey", pub.sec().hex()), ("sighash_type", sig[-1]), ("signature", bytes(sig).hex())])
        for index, scope in enumerate(psbt.inputs)
        for pub, sig in scope.partial_sigs.items()
    ]
    return sorted(found, key=lambda item: (item["input"], item["pubkey"]))


def signed(found):
    return [[item["input"], item["pubkey"], item["sighash_type"]] for item in found]


def slice_rule(raw):
    """The rule above, or ``None`` for bytes that do not even scan: a PSBT the crate
    rejects for its own reasons stays in the suite as it is."""
    try:
        return _slice_rule(raw)
    except (IndexError, KeyError):
        return None


def _slice_rule(raw):
    records, maps, pos = [], [], 5

    def count(data, pos):
        """A compact size number at ``pos`` of ``data``: the number and the position after it."""
        first = data[pos]
        if first < 0xFD:
            return first, pos + 1
        width = {0xFD: 2, 0xFE: 4, 0xFF: 8}[first]
        return int.from_bytes(data[pos + 1 : pos + 1 + width], "little"), pos + 1 + width

    def number():
        nonlocal pos
        value, pos = count(raw, pos)
        return value

    while pos < len(raw):
        size = number()
        if size == 0:
            maps.append(records)
            records = []
            continue
        key = raw[pos : pos + size]
        pos += size
        length = number()
        value = raw[pos : pos + length]
        pos += length
        records.append((key, value))
    maps.append(records)
    if maps[-1] == []:
        maps.pop()  # the separator that closes the last map opens an empty one
    globe, rest = maps[0], maps[1:]
    types = [key[0] for key, _ in globe]
    unsigned = next((value for key, value in globe if key == b"\x00"), None)
    if unsigned is None:
        # PSBT_GLOBAL_TX_VERSION, PSBT_GLOBAL_INPUT_COUNT, PSBT_GLOBAL_OUTPUT_COUNT
        return "PSBTv2" if 0x02 in types or 0x04 in types or 0x05 in types else None
    if any(len(key) == 79 and key[1:5] not in (b"\x04\x88\xb2\x1e", b"\x04\x35\x87\xcf") for key, _ in globe):
        return "a global xpub in another version"
    inputs, pos = count(unsigned, 4)
    for _ in range(inputs):
        length, pos = count(unsigned, pos + 36)
        pos += length + 4
    outputs, pos = count(unsigned, pos)
    if inputs + outputs != len(rest):
        return None
    # the maps of the inputs come first, then the ones of the outputs
    tap_input = any(0x13 <= key[0] <= 0x18 for scope in rest[:inputs] for key, _ in scope)
    tap_output = any(0x05 <= key[0] <= 0x07 for scope in rest[inputs:] for key, _ in scope)
    return "taproot fields" if tap_input or tap_output else None


def hwi(raw, out, psbt_reader):
    data = json.loads(raw)
    vectors = Vectors("hwi", raw)
    for name, compare in (("invalid", ["reject"]), ("valid", ["exact"])):
        for text in data[name]:
            rule = slice_rule(base64.b64decode(text))
            expected = {"error": "any"} if name == "invalid" else {"psbt_base64": text}
            # outside the slice whether HWI calls it valid or not: tagged, counted by the harness, not replayed
            vectors.add("psbt.parse", {"psbt_base64": text}, expected, compare, [name] + (["out of slice: " + rule] if rule else []))
            if rule:
                vectors.left_out["%s, %s" % (name, rule)] += 1
    for case in data["signer"]:
        found = signatures(psbt_reader(case["result"]))
        vectors.add(
            "psbt.sign",
            {"psbt_base64": case["psbt"], "keys": [{"wif": key} for key in case["privkeys"]], "sighash": 0},
            {"signed": signed(found)},
            ["exact", "verify-signature"],
            ["signer"],
            signatures=found,
        )
    for case in data["finalizer"]:
        vectors.add("psbt.finalize", {"psbt_base64": case["finalize"]}, {"psbt_base64": case["result"]}, ["exact"], ["finalizer"])
    for case in data["extractor"]:
        vectors.add("psbt.extract", {"psbt_base64": case["extract"]}, {"tx_hex": case["result"].lower()}, ["exact"], ["extractor"])
    for section in ("creator", "combiner", "locktimes", "conflicting_locktimes"):
        # PSBTv2 lists, and roles the crate does not have: counted, not harvested
        vectors.left_out[section] = len(data[section])
    vectors.write(out)


def bip174(raw, out, psbt_reader, key_reader, root_reader):
    lines = raw.decode().split("\n")
    records, keys, master = [], [], None
    section, case, current = "invalid", None, None
    for number, line in enumerate(lines[lines.index("==Test Vectors==") :], lines.index("==Test Vectors==") + 1):
        if line.startswith("Given these two PSBTs with unknown key-value pairs"):
            break
        for head, name in (
            ("The following are valid PSBTs", "valid"),
            ("Fails Signer checks", "signer checks"),
            ("The private keys in the tests below", "workflow"),
        ):
            if line.startswith(head):
                section, case = name, None
        found = re.match(r"\* Case: (.*)", line)
        if found:
            case = found.group(1).strip()
        found = re.match(r"\* Extended Private Key: <pre>([A-Za-z0-9]+)</pre>", line)
        if found:
            master = found.group(1)
        found = re.match(r"\* <tt>([A-Za-z0-9]+)</tt> \(<tt>(m/[^<]+)</tt>\)", line)
        if found:
            keys.append((number, found.group(1), found.group(2)))
        found = re.match(r"\*{1,2} Bytes in Hex: <pre>([0-9a-fA-F]+)</pre>", line)
        if found:
            current = {"line": number, "hex": found.group(1), "base64": None, "case": case, "section": section}
            records.append(current)
        found = re.match(r"\*{1,2} Base64 String: <pre>([A-Za-z0-9+/=]+)</pre>", line)
        if found and current is not None and current["base64"] is None:
            current["base64"] = found.group(1)
    for record in records:
        raw_bytes = bytes.fromhex(record["hex"])
        if record["base64"] is not None and base64.b64decode(record["base64"]) != raw_bytes:
            raise SystemExit("line %d: hex and base64 differ" % record["line"])
    flow = [record for record in records if record["section"] == "workflow"]
    creator, updater, updated, signer_a, signer_b, combined, final, extracted = flow
    # every key the text names is the master key on the path it names
    groups = [[key for key in keys if signer["line"] > key[0] > before["line"]] for before, signer in ((updated, signer_a), (signer_a, signer_b))]
    if any(len(group) != 2 for group in groups) or not master:
        raise SystemExit("the keys or the master key of the text were not found")
    for group in groups:
        for _, wif, path in group:
            if key_reader(wif).sec() != root_reader(master, path).sec():
                raise SystemExit("%s is not the master key on %s" % (wif, path))

    vectors = Vectors("bip174", raw)
    for record in records:
        kind, case = record["section"], record["case"]
        if kind == "invalid":
            vectors.add("psbt.parse", {"psbt_base64": record["base64"]}, {"error": "any"}, ["reject"], [kind, case])
        elif kind == "valid":
            vectors.add("psbt.parse", {"psbt_base64": record["base64"]}, {"psbt_base64": record["base64"]}, ["exact"], [kind, case])
        elif kind == "signer checks":
            # a signer must refuse these, whatever key it holds
            vectors.add(
                "psbt.sign",
                {"psbt_base64": record["base64"], "keys": [{"key": master}], "sighash": 0},
                {"error": "any"},
                ["reject"],
                ["fails " + kind, case],
            )
    for name, record in (("creator", creator), ("updater", updater), ("updater with SIGHASH_ALL", updated)):
        vectors.add("psbt.parse", {"psbt_base64": record["base64"]}, {"psbt_base64": record["base64"]}, ["exact"], ["workflow", name])
    for name, group, result in (("signer A", groups[0], signer_a), ("signer B", groups[1], signer_b)):
        found = signatures(psbt_reader(result["base64"]))
        vectors.add(
            "psbt.sign",
            {"psbt_base64": updated["base64"], "keys": [{"wif": wif} for _, wif, _ in group], "sighash": 0},
            {"signed": signed(found)},
            ["exact"],
            ["workflow", name],
            signatures=found,
            strict=True,
        )
    found = signatures(psbt_reader(combined["base64"]))
    vectors.add(
        "psbt.sign",
        {"psbt_base64": updated["base64"], "keys": [{"key": master}], "sighash": 0},
        {"signed": signed(found)},
        ["exact"],
        ["workflow", "signer A and B with the master key"],
        signatures=found,
        strict=True,
    )
    vectors.add("psbt.finalize", {"psbt_base64": combined["base64"]}, {"psbt_base64": final["base64"]}, ["exact"], ["workflow", "finalizer"])
    vectors.add("psbt.extract", {"psbt_base64": final["base64"]}, {"tx_hex": extracted["hex"].lower()}, ["exact"], ["workflow", "extractor"])
    vectors.left_out["combiner"] = 1
    vectors.write(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--upstream", required=True, help="directory of the pinned files")
    parser.add_argument("--testbed", required=True, help="the legacy checkout, read only (its embit reads the PSBTs)")
    parser.add_argument("--out", default="vectors/external", help="where the vector files go")
    args = parser.parse_args()

    sys.path.insert(0, str(Path(args.testbed).resolve() / "f469-disco/libs/common/embit/src"))
    from embit import bip32, ec
    from embit.psbt import PSBT

    hwi((Path(args.upstream) / "test_psbt.json").read_bytes(), Path(args.out), PSBT.from_base64)
    bip174(
        (Path(args.upstream) / "bip-0174.mediawiki").read_bytes(),
        Path(args.out),
        PSBT.from_base64,
        lambda wif: ec.PrivateKey.from_wif(wif).get_public_key(),
        lambda master, path: bip32.HDKey.from_base58(master).derive(path).get_public_key(),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
