#!/usr/bin/env python3
"""Identity of an installed firmware image, as the board answers it with `!identity`.

  .venv/bin/python tools/bundle_identity.py path/to/specter-diy.bin

The board hashes its own flash: both loadable parts of the image, each one up to
its last byte that is neither erased (0xff) nor zero, so that the gap behind the
vector table and the flash filesystem area between the two parts never enter the
value. This tool computes the same value from the image file, so that a test
knows what the board has to answer before it talks to it:

- `firmware`: what a board running this image reports for `!identity` without
  arguments;
- `tail_end`: where the board's image ends. A board that reports a later address
  carries stale data behind its image and is flashed with an erase first.

A bundle that installs files onto the board's filesystems names their trees as
arguments of `!identity`; every file under them enters the value by path and
content, and a tree that is missing enters the value as `missing:<tree>` and is
reported under `missing`, so that an absent part never passes as installed. The
legacy firmware bundle installs no files: its image is the whole of it.

The definition is shared with the generator of the board's console
(tools/legacy_sim/gen_trace_board.py); the two are changed together.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

FLASH_BASE = 0x08000000
FLASH_END = 0x08200000
FS_START = 0x08008000
FS_END = 0x08020000
IDENTITY_DOMAIN = b"specter-bundle-v1"


def content_end(data: bytes) -> int:
    """Index after the last byte of data that is neither erased nor zero."""
    n = len(data)
    while n and data[n - 1] in (0, 255):
        n -= 1
    return n


def firmware_identity(image: bytes) -> dict:
    """The firmware identity of an image as it is flashed, at FLASH_BASE."""
    if len(image) > FLASH_END - FLASH_BASE:
        raise ValueError(f"an image of {len(image)} bytes does not fit the flash")
    head = image[: FS_START - FLASH_BASE]
    tail = image[FS_END - FLASH_BASE:]
    head_end = content_end(head)
    tail_end = content_end(tail)
    digest = hashlib.sha256(IDENTITY_DOMAIN + head[:head_end] + tail[:tail_end]).hexdigest()
    return {"firmware": digest, "head_end": hex(FLASH_BASE + head_end), "tail_end": hex(FS_END + tail_end),
            "image_end": hex(FLASH_BASE + len(image))}


def main() -> int:
    ap = argparse.ArgumentParser(description="identity of a firmware image as the board reports it")
    ap.add_argument("image", type=Path, help="firmware image as flashed at 0x08000000 (specter-diy.bin)")
    args = ap.parse_args()
    print(json.dumps(firmware_identity(args.image.read_bytes())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
