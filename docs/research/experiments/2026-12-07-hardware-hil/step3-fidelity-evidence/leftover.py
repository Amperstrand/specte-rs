#!/usr/bin/env python3
"""The bytes of one image that a later readback of the flash still holds above another image.

usage: leftover.py <readback of the flash, 2 MiB> <the earlier image, a file>

Prints from where to the image's end the readback equals the image byte for byte, and what the
readback holds before that: how many bytes differ there, and the printable strings that tell
whose image they are: paths of a Rust build (the cargo registry, files ending in .rs). The
counts for the image's own first part stand next to them.
"""

from __future__ import annotations

import hashlib
import re
import sys

BASE = 0x08000000
BLOCK = 0x400
PRINTABLE = re.compile(rb"[ -~]{8,}")
WORDS = ("cargo/registry", ".rs")


def counts(data: bytes) -> list[int]:
    strings = [m.group() for m in PRINTABLE.finditer(data)]
    return [sum(1 for s in strings if w.encode() in s) for w in WORDS]


def main() -> None:
    flash = open(sys.argv[1], "rb").read()
    image = open(sys.argv[2], "rb").read()
    assert len(flash) == 0x200000, "a whole-flash readback"
    print(f"readback: {len(flash)} bytes, sha256 {hashlib.sha256(flash).hexdigest()}")
    print(f"image: {len(image)} bytes (0x{BASE:08x}..0x{BASE + len(image):08x}), sha256 {hashlib.sha256(image).hexdigest()[:16]}")
    k = len(image)
    while k > 0 and flash[k - 1] == image[k - 1]:
        k -= 1
    if k == len(image):
        print("the readback does not end with the image's last byte")
        return
    print(f"the readback equals the image, byte for byte, from 0x{BASE + k:08x} to the image's end: {len(image) - k} bytes")
    print(f"before that, {k} bytes in which the readback differs from the image in {sum(1 for i in range(k) if flash[i] != image[i])}")
    for word, a, b in zip(WORDS, counts(flash[:k]), counts(image[:k])):
        print(f"strings with '{word}': readback {a}, image {b}")
    last = [m for m in PRINTABLE.finditer(flash[:k]) if b"cargo/registry" in m.group() or b".rs" in m.group()]
    if last:
        print(f"the last of them in the readback ends at 0x{BASE + last[-1].end():08x}: {last[-1].group()[-70:].decode()}")
    runs: list[list[int]] = []
    for o in range(0, k - BLOCK + 1, BLOCK):
        if all(x == 0xFF for x in flash[o:o + BLOCK]):
            continue
        if runs and o == runs[-1][1]:
            runs[-1][1] = o + BLOCK
        else:
            runs.append([o, o + BLOCK])
    print("content of the readback before that (runs of 1024-byte blocks that are not all 0xFF): "
          + ", ".join(f"0x{BASE + a:08x}..0x{BASE + b:08x}" for a, b in runs))


if __name__ == "__main__":
    main()
