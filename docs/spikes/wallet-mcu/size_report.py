#!/usr/bin/env python3
"""Flash of the probe per crate: sums the symbols of `arm-none-eabi-nm --size-sort -S`
over code and read-only data, by the crate their demangled name names.

    arm-none-eabi-nm --size-sort -S -C <elf> | python3 size_report.py
"""

import re
import sys

CRATES = {
    "rustsecp256k1": "secp256k1-sys (C)",
    "secp256k1": "secp256k1",
    "specte_wallet": "specte-wallet",
    "miniscript": "miniscript",
    "bitcoin::": "bitcoin",
    "bitcoin_hashes": "bitcoin_hashes",
    "bitcoin_internals": "bitcoin-internals",
    "bitcoin_io": "bitcoin-io",
    "bip39": "bip39",
    "unicode_normalization": "unicode-normalization",
    "tiny_keccak": "tiny-keccak",
    "base58ck": "base58ck",
    "bech32": "bech32",
    "hex_conservative": "hex-conservative",
    "core::": "core",
    "alloc::": "alloc",
    "compiler_builtins": "compiler_builtins",
    "wallet_probe": "wallet-probe",
    "__": "compiler_builtins",
}

SYMBOL = re.compile(r"^([0-9a-f]+) ([0-9a-f]+) (\w) (.+)$")


def crate_of(name: str) -> str:
    for needle, crate in CRATES.items():
        if needle in name:
            return crate
    return "other"


def main() -> None:
    totals: dict[str, int] = {}
    count = 0
    for line in sys.stdin:
        found = SYMBOL.match(line.rstrip("\n"))
        if not found:
            continue
        _address, size, kind, name = found.groups()
        if kind not in "tTrRdD":
            continue
        totals[crate_of(name)] = totals.get(crate_of(name), 0) + int(size, 16)
        count += 1
    grand = sum(totals.values())
    print(f"{'crate':44} {'bytes':>9} {'share':>6}")
    for crate, size in sorted(totals.items(), key=lambda item: -item[1]):
        print(f"{crate:44} {size:9d} {100 * size / grand:5.1f}%")
    print(f"{'total':44} {grand:9d}   ({count} symbols)")


if __name__ == "__main__":
    main()
