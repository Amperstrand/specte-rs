#!/usr/bin/env python3
"""Harvest pass H1: the public test vectors of BIP-32, BIP-39, BIP-49 and BIP-84, read
from the upstream files at pinned commits.

  python3 tools/wallet_vectors/harvest_external.py [--upstream DIR] [--out vectors] [--fetch]

Reads, with the SHA-256 checked before anything is parsed (--fetch downloads a missing
file from the pinned commit):
  bip-0032.mediawiki, bip-0049.mediawiki, bip-0084.mediawiki
                          bitcoin/bips@c597d68e983096f623817c9feb1692d46722eb89
  vectors.json (kept locally as mnemonic_vectors.json)
                          trezor/python-mnemonic@b57a5ad77a981e743f4167ab2f7927a55c1e82a8
Writes:
  vectors/external/bip32.json, bip39.json, bip49.json, bip84.json

Nothing is typed by hand: every number comes out of a file that the vector names. The
BIP-49 and BIP-84 files print a mnemonic and no seed; their seed is the BIP-39 seed of
that mnemonic without passphrase (PBKDF2-HMAC-SHA512, 2048 rounds), computed here.
"""

import argparse
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

BIPS_COMMIT = "c597d68e983096f623817c9feb1692d46722eb89"
MNEMONIC_COMMIT = "b57a5ad77a981e743f4167ab2f7927a55c1e82a8"

# upstream path -> (repository, commit, sha256 of the file, local file name)
FILES = {
    "bip-0032.mediawiki": (
        "bitcoin/bips",
        BIPS_COMMIT,
        "e5e00a8289db2f681052cf24a745320afc225e66b25d1e489a7c884d2fc7f11f",
        "bip-0032.mediawiki",
    ),
    "bip-0049.mediawiki": (
        "bitcoin/bips",
        BIPS_COMMIT,
        "307b62faf7b9927233b5112e93d591272ba0c48303b5dbb6f0bbfbaf2347e695",
        "bip-0049.mediawiki",
    ),
    "bip-0084.mediawiki": (
        "bitcoin/bips",
        BIPS_COMMIT,
        "1900feec6cafca65b8c09906ca0658d2d742b4c9b44cb15678996985b6bfe627",
        "bip-0084.mediawiki",
    ),
    "vectors.json": (
        "trezor/python-mnemonic",
        MNEMONIC_COMMIT,
        "fa3b937b7cff9c9b8ecd3aa011faeb8d6dd67993174b72326e83f4de8fdb30f8",
        "mnemonic_vectors.json",
    ),
}
RAW_URL = {
    "bitcoin/bips": "https://raw.githubusercontent.com/bitcoin/bips/{commit}/{path}",
    "trezor/python-mnemonic": "https://raw.githubusercontent.com/trezor/python-mnemonic/{commit}/{path}",
}


def load(upstream, path, fetch):
    """Text of an upstream file, after its SHA-256 was compared with the pinned one."""
    repo, commit, digest, local_name = FILES[path]
    local = upstream / local_name
    if not local.exists():
        if not fetch:
            sys.exit(f"missing {local} (use --fetch to download {repo}@{commit}:{path})")
        url = RAW_URL[repo].format(commit=commit, path=path)
        request = urllib.request.Request(url, headers={"User-Agent": "specte-wallet-vectors"})
        local.write_bytes(urllib.request.urlopen(request, timeout=60).read())
    found = hashlib.sha256(local.read_bytes()).hexdigest()
    if found != digest:
        sys.exit(f"sha256 mismatch for {local}: {found} is not the pinned {digest}")
    return local.read_text(encoding="utf-8")


def source(path):
    repo, commit, _, _ = FILES[path]
    return {
        "repo": repo,
        "commit": commit,
        "path": path,
        "url": f"https://github.com/{repo}/blob/{commit}/{path}",
    }


def vector(vid, kind, origin, network, given, expected, compare, tags):
    return {
        "schema": 1,
        "id": vid,
        "kind": kind,
        "source": origin,
        "network": network,
        "given": given,
        "intermediary": {},
        "expected": expected,
        "compare": compare,
        "tags": tags,
    }


BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def version_of(key):
    """The four version bytes of an extended key, read off the key itself."""
    number = 0
    for character in key:
        number = number * 58 + BASE58.index(character)
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big")
    return raw[:4].hex()


def seed_of(mnemonic):
    """BIP-39 seed of a mnemonic without passphrase."""
    return hashlib.pbkdf2_hmac("sha512", mnemonic.encode("utf-8"), b"mnemonic", 2048).hex()


def write(out, name, origin, vectors):
    if not vectors:
        sys.exit(f"no vectors for {name}")
    path = out / "external" / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": 1, "source": origin, "vectors": vectors}, indent=1) + "\n", encoding="utf-8")
    print(f"{path}: {len(vectors)} vectors")


def parse_bip32(text):
    """Test vectors 1 to 4 as (vector, seed, path, xprv, xpub); test vector 5 as (key, reason) to reject."""
    seeds = {}
    chains = []
    invalid = []
    section = None
    chain = None
    for line in text.splitlines():
        heading = re.match(r"^===Test vector (\d)===", line)
        if heading:
            section = int(heading.group(1))
            chain = None
            continue
        seed = re.match(r"^Seed \(hex\): ([0-9a-fA-F]+)", line)
        if seed:
            seeds[section] = seed.group(1).lower()
            continue
        head = re.match(r"^\* Chain (\S+)$", line)
        if head and section < 5:
            chain = {"path": head.group(1).replace("<sub>H</sub>", "h"), "prv": None, "pub": None}
            chains.append((section, chain))
            continue
        pub = re.match(r"^\*\* ext pub: (\S+)$", line)
        prv = re.match(r"^\*\* ext prv: (\S+)$", line)
        if pub and chain is not None:
            chain["pub"] = pub.group(1)
        if prv and chain is not None:
            chain["prv"] = prv.group(1)
        key = re.match(r"^\* ([1-9A-HJ-NP-Za-km-z]{111})\s*\((.*)\)\s*$", line)
        if key and section == 5:
            invalid.append((key.group(1), key.group(2).strip()))
    for section, chain in chains:
        if chain["prv"] is None or chain["pub"] is None or section not in seeds:
            sys.exit(f"incomplete chain in BIP-32 test vector {section}: {chain}")
    return seeds, chains, invalid


def bip32_vectors(origin, text):
    seeds, chains, invalid = parse_bip32(text)
    vectors = []
    counts = {}
    for section, chain in chains:
        counts[section] = counts.get(section, 0) + 1
        vectors.append(
            vector(
                f"bip32.derive/bip32-{section}-{counts[section]:02d}",
                "bip32.derive",
                origin,
                "main",
                {"seed": seeds[section], "path": chain["path"]},
                {"xprv": chain["prv"], "xpub": chain["pub"]},
                ["exact"],
                ["bip32", f"test-vector-{section}"],
            )
        )
    for index, (key, reason) in enumerate(invalid, start=1):
        vectors.append(
            vector(
                f"bip32.parse/bip32-5-{index:02d}",
                "bip32.parse",
                origin,
                None,
                {"key": key},
                {"error": "any", "reason": reason},
                ["reject"],
                ["bip32", "test-vector-5", "invalid"],
            )
        )
    return vectors, len(chains), len(invalid)


def bip39_vectors(origin, data):
    """English vectors: seed with passphrase TREZOR, and the master key of that seed."""
    english = [entry for entry in data["english"] if len(entry) == 4]
    to_seed = []
    derive = []
    for index, (_, mnemonic, seed, xprv) in enumerate(english, start=1):
        given = {"mnemonic": mnemonic, "passphrase": "TREZOR"}
        tags = ["bip39", f"{len(mnemonic.split())}-words"]
        to_seed.append(vector(f"bip39.to_seed/mnemonic-{index:02d}", "bip39.to_seed", origin, None, given, {"seed": seed}, ["exact"], tags))
        derive.append(
            vector(
                f"bip32.derive/mnemonic-{index:02d}",
                "bip32.derive",
                origin,
                "main",
                dict(given, path="m"),
                {"xprv": xprv},
                ["exact"],
                ["bip32", "bip39-seed"] + tags[1:],
            )
        )
    return to_seed + derive, len(english)


def clean(text):
    """The value right of the last ` = `, without `0x` and without `(testnet)`."""
    value = text.rsplit(" = ", 1)[-1].strip()
    value = re.sub(r"\s*\(testnet\)\s*$", "", value)
    return value[2:] if value.startswith("0x") else value


def parse_assignments(text):
    """(name, value, path) of every `name = value` line of a BIP file, the path being the
    one of the `// ... = m/...` comment above it (`m` up to the first comment)."""
    entries = []
    path = "m"
    for line in text.splitlines():
        comment = re.match(r"^\s*//.*?=\s*(m(?:/[\dhH']+)+|m)\s*$", line)
        if comment:
            path = comment.group(1).replace("'", "h")
            continue
        if re.match(r"^\s*//", line):
            continue
        assignment = re.match(r"^\s*([A-Za-z0-9]+)\s*=\s*(.+?)\s*$", line)
        if assignment:
            name, value = assignment.groups()
            entries.append((name, clean(value), path))
    return entries


def value(entries, name, path=None):
    """The value of `name`, at `path` when given."""
    found = [item for item in entries if item[0] == name and (path is None or item[2] == path)]
    if len(found) != 1:
        sys.exit(f"expected one line {name}{' at ' + path if path else ''}, found {len(found)}")
    return found[0][1]


def leaf(entries, path, name):
    """The value of `name` at a leaf path, the three BIP files name one line per leaf."""
    return value(entries, name, path)


def bip49_vectors(origin, text):
    entries = parse_assignments(text)
    seed = seed_of(value(entries, "masterseedWords"))
    account = next(item[2] for item in entries if item[0] == "account0Xpriv")
    leaf_path = next(item[2] for item in entries if item[0] == "account0recvPrivateKey")
    xpub = value(entries, "account0Xpub")
    prv_version = version_of(value(entries, "masterseed"))
    pub_version = version_of(xpub)
    tags = ["bip49", "testnet"]
    return [
        vector(
            "bip32.derive/bip49-01",
            "bip32.derive",
            origin,
            "test",
            {"seed": seed, "path": "m", "version_prv": prv_version},
            {"xprv": value(entries, "masterseed")},
            ["exact"],
            tags + ["uprv"],
        ),
        vector(
            "bip32.derive/bip49-02",
            "bip32.derive",
            origin,
            "test",
            {"seed": seed, "path": account, "version_prv": prv_version, "version_pub": pub_version},
            {"xprv": value(entries, "account0Xpriv"), "xpub": xpub},
            ["exact"],
            tags + ["account"],
        ),
        vector(
            "bip32.derive/bip49-03",
            "bip32.derive",
            origin,
            "test",
            {"seed": seed, "path": leaf_path, "network": "test"},
            {"wif": value(entries, "account0recvPrivateKey"), "pubkey": value(entries, "account0recvPublicKeyHex")},
            ["exact"],
            tags + ["leaf"],
        ),
        vector(
            "address.encode/bip49-01",
            "address.encode",
            origin,
            "test",
            {"script_pubkey": "a914" + value(entries, "addressBytes") + "87", "network": "test"},
            {"address": value(entries, "address")},
            ["exact"],
            tags,
        ),
        vector(
            "descriptor.derive/bip49-01",
            "descriptor.derive",
            origin,
            "test",
            {"descriptor": f"sh(wpkh({xpub}/{{0,1}}/*))", "network": "test", "index": 0, "branch": 0},
            {"address": value(entries, "address")},
            ["exact"],
            tags + ["sh-wpkh"],
        ),
    ]


def bip84_vectors(origin, text):
    entries = parse_assignments(text)
    seed = seed_of(value(entries, "mnemonic"))
    account = next(item[2] for item in entries if item[0] == "xpriv")
    xpub = value(entries, "xpub")
    tags = ["bip84"]
    vectors = [
        vector(
            "bip32.derive/bip84-01",
            "bip32.derive",
            origin,
            "main",
            {"seed": seed, "path": "m", "version_prv": "zprv", "version_pub": "zpub"},
            {"xprv": value(entries, "rootpriv"), "xpub": value(entries, "rootpub")},
            ["exact"],
            tags + ["root"],
        ),
        vector(
            "bip32.derive/bip84-02",
            "bip32.derive",
            origin,
            "main",
            {"seed": seed, "path": account, "version_prv": "zprv", "version_pub": "zpub"},
            {"xprv": value(entries, "xpriv"), "xpub": xpub},
            ["exact"],
            tags + ["account"],
        ),
    ]
    leaves = [item[2] for item in entries if item[0] == "privkey"]
    for index, path in enumerate(leaves, start=1):
        if path.count("/") != 5:
            sys.exit(f"unexpected BIP-84 leaf path {path}")
        _, _, _, _, branch, child = path.split("/")
        vectors.append(
            vector(
                f"bip32.derive/bip84-{index + 2:02d}",
                "bip32.derive",
                origin,
                "main",
                {"seed": seed, "path": path, "network": "main"},
                {"wif": leaf(entries, path, "privkey"), "pubkey": leaf(entries, path, "pubkey")},
                ["exact"],
                tags + ["leaf"],
            )
        )
        vectors.append(
            vector(
                f"descriptor.derive/bip84-{index:02d}",
                "descriptor.derive",
                origin,
                "main",
                {"descriptor": f"wpkh({xpub}/{{0,1}}/*)", "network": "main", "index": int(child), "branch": int(branch)},
                {"address": leaf(entries, path, "address")},
                ["exact"],
                tags + ["wpkh"],
            )
        )
    return vectors, len(leaves)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--upstream", default="/tmp/opencode/specter-wallet/upstream", type=Path)
    parser.add_argument("--out", default="vectors", type=Path)
    parser.add_argument("--fetch", action="store_true", help="download a missing upstream file")
    args = parser.parse_args()

    origin = source("bip-0032.mediawiki")
    vectors, chains, invalid = bip32_vectors(origin, load(args.upstream, "bip-0032.mediawiki", args.fetch))
    write(args.out, "bip32", origin, vectors)

    origin = source("vectors.json")
    vectors, english = bip39_vectors(origin, json.loads(load(args.upstream, "vectors.json", args.fetch)))
    write(args.out, "bip39", origin, vectors)

    origin = source("bip-0049.mediawiki")
    vectors = bip49_vectors(origin, load(args.upstream, "bip-0049.mediawiki", args.fetch))
    write(args.out, "bip49", origin, vectors)

    origin = source("bip-0084.mediawiki")
    vectors, leaves = bip84_vectors(origin, load(args.upstream, "bip-0084.mediawiki", args.fetch))
    write(args.out, "bip84", origin, vectors)

    print(
        f"H1 harvest: one parse of four pinned files -> bip32 {chains} chains + {invalid} keys to reject, "
        f"bip39 {english} English entries x 2, bip49 5 vectors, bip84 {2 + 2 * leaves} vectors ({leaves} leaves)"
    )


if __name__ == "__main__":
    main()
