#!/usr/bin/env python3
"""The content of each flash sector before and after a command, from two readbacks.

usage: flash_sectors.py <readback before, 2 MiB> <readback after, 2 MiB>

The sector map is that of the STM32F469 (2 MiB, two banks of the same layout): sectors 0-3 of 16 KiB,
sector 4 of 64 KiB, sectors 5-11 of 128 KiB (the first megabyte), then sectors 12-15 of 16 KiB,
sector 16 of 64 KiB, sectors 17-23 of 128 KiB (the second megabyte). A sector "has content" when
one of its 1024-byte blocks is not erased.
"""

from __future__ import annotations

import sys

BASE = 0x08000000
BLOCK = 0x400
BANK = [0x0, 0x4000, 0x8000, 0xC000, 0x10000] + [0x20000 * i for i in range(1, 9)]
BOUNDS = BANK + [0x100000 + o for o in BANK[1:]]
SECTORS = len(BOUNDS) - 1


def spans(sectors: list[int]) -> str:
    out: list[str] = []
    for s in sectors:
        if out and s == out[-1][1] + 1:
            out[-1][1] = s
        else:
            out.append([s, s])
    return ", ".join(str(a) if a == b else f"{a} to {b}" for a, b in out)


def has_content(data: bytes, start: int, end: int) -> bool:
    return any(not all(x == 0xFF for x in data[o:o + BLOCK]) for o in range(start, end, BLOCK))


def main() -> None:
    before = open(sys.argv[1], "rb").read()
    after = open(sys.argv[2], "rb").read()
    assert len(before) == len(after) == BOUNDS[-1], "two readbacks of the whole flash"
    b = [i for i in range(SECTORS) if has_content(before, BOUNDS[i], BOUNDS[i + 1])]
    a = [i for i in range(SECTORS) if has_content(after, BOUNDS[i], BOUNDS[i + 1])]
    print(f"sectors with content before: {spans(b)}")
    print(f"sectors with content after:  {spans(a)}")
    gone = [i for i in b if i not in a]
    print(f"sectors the command emptied: {spans(gone)} (0x{BASE + BOUNDS[gone[0]]:08x}..0x{BASE + BOUNDS[gone[-1] + 1]:08x})" if gone else "sectors the command emptied: none")
    print(f"sectors that kept their content: {spans(a)}")
    print("sector  start       size  before: blocks with content   after")
    for i in sorted(set(b) | set(a)):
        nb = sum(1 for o in range(BOUNDS[i], BOUNDS[i + 1], BLOCK) if not all(x == 0xFF for x in before[o:o + BLOCK]))
        na = sum(1 for o in range(BOUNDS[i], BOUNDS[i + 1], BLOCK) if not all(x == 0xFF for x in after[o:o + BLOCK]))
        print(f"{i:>6}  0x{BASE + BOUNDS[i]:08x}  {BOUNDS[i + 1] - BOUNDS[i] >> 10:>4}K  {nb:>22}   {na:>5}")


if __name__ == "__main__":
    main()
