#!/usr/bin/env python3
"""What a readback of the bench board's flash holds against an image and a backup.

usage: flash_readback.py <readback of the flash, 2 MiB> <image.bin> <backup of the flash, 2 MiB>

Prints: whether the image's own range equals the image, where it does not, and the ranges above
the image that are not erased, with how many of their blocks equal the backup's; and where the
content of each of the two readbacks ends.
"""

from __future__ import annotations

import sys

BASE = 0x08000000
BLOCK = 0x400


def content_blocks(data: bytes, start: int, end: int) -> list[int]:
    return [o for o in range(start, min(end, len(data)), BLOCK) if not all(x == 0xFF for x in data[o:o + BLOCK])]


def content_end(data: bytes) -> int:
    """Address after the last byte that is neither erased nor zero."""
    end = len(data)
    while end > 0 and data[end - 1] in (0xFF, 0x00):
        end -= 1
    return BASE + end


def ranges(offsets: list[int]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for o in offsets:
        if out and o == out[-1][1]:
            out[-1] = (out[-1][0], o + BLOCK)
        else:
            out.append((o, o + BLOCK))
    return out


def main() -> None:
    flash = open(sys.argv[1], "rb").read()
    image = open(sys.argv[2], "rb").read()
    backup = open(sys.argv[3], "rb").read()
    n = len(image)
    print(f"flash read: {len(flash)} bytes, its content ends at 0x{content_end(flash):08x}; image: {n} bytes "
          f"(0x{BASE:08x}..0x{BASE + n:08x}); backup: {len(backup)} bytes, its content ends at 0x{content_end(backup):08x}")
    differ = [i for i in range(n) if flash[i] != image[i]]
    print(f"bytes inside the image's range that differ from the image: {len(differ)}")
    if differ:
        lo, hi = differ[0], differ[-1]
        print(f"  from 0x{BASE + lo:08x} to 0x{BASE + hi:08x}")
    above = content_blocks(flash, n, len(flash))
    print(f"blocks of {BLOCK} bytes above the image that are not erased: {len(above)}")
    for a, b in ranges(above):
        print(f"  0x{BASE + a:08x}..0x{BASE + b:08x}")
    same = sum(1 for o in above if flash[o:o + BLOCK] == backup[o:o + BLOCK])
    print(f"of these, blocks equal to the backup's: {same}")
    backup_above = content_blocks(backup, n, len(backup))
    print(f"blocks above the image's size in the backup: {len(backup_above)}, from 0x{BASE + backup_above[0]:08x}" if backup_above
          else "the backup holds nothing above the image's size")


if __name__ == "__main__":
    main()
