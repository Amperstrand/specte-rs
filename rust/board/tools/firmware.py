#!/usr/bin/env python3
"""What the firmware says of an image, and of the build that made it: in Python.

The firmware digests its own flash at boot with the CRC unit of the chip and says the result
in `!identity` (`specte_device::identity`, `firmware/src/image.rs`). A host computes the same
two figures from an image file with `image_identity` here, and knows, without flashing
anything, whether the board in front of it runs that file. `manifest` writes down what a
build was: the commit, the tree, the toolchain, the lock file, the features and the figures
of the image.

    from firmware import image_identity, manifest
    image_identity(Path("specte-board.bin"))        # {"bytes": ..., "crc32": "0x..."}
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path

# The CRC unit of the STM32F4: polynomial 0x04C11DB7, first value 0xFFFFFFFF, most significant
# bit first, nothing added at the end. The table is one step of a byte, computed once.
POLYNOMIAL = 0x04C11DB7
FIRST = 0xFFFFFFFF
TABLE = []
for _index in range(256):
    _crc = _index << 24
    for _ in range(8):
        _crc = ((_crc << 1) ^ POLYNOMIAL) if _crc & 0x80000000 else (_crc << 1)
        _crc &= 0xFFFFFFFF
    TABLE.append(_crc)


def crc32_of_flash(data: bytes) -> int:
    """The unit's CRC over the bytes of an image, a last group short of four made up with zero
    bytes: the same as `specte_device::identity::crc32_of_flash`."""
    crc = FIRST
    for byte in data + b"\0" * (-len(data) % 4):
        crc = ((crc << 8) & 0xFFFFFFFF) ^ TABLE[((crc >> 24) ^ byte) & 0xFF]
    return crc


def image_identity(path: Path) -> dict:
    """What the board says of this image in `!identity`, computed from the file: its length
    and its CRC; the SHA-256 of the file is said too, for the records."""
    data = path.read_bytes()
    return {
        "bytes": len(data),
        "crc32": f"0x{crc32_of_flash(data):08x}",
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def _git(root: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else f"unknown ({out.stderr.strip()})"


def manifest(root: Path, image: Path, crate: str, features: list[str], toolchain: str) -> dict:
    """The build behind an image: the commit and the tree of the checkout, whether anything in
    it differs from the commit, the toolchain, the lock file, the crate and its features, and
    the figures of the image. A checkout that is not clean says so, and what differs."""
    rustc = subprocess.run(
        ["rustc", f"+{toolchain}", "--version"], capture_output=True, text=True
    )
    lock = root / "rust" / "board" / "Cargo.lock"
    return {
        "commit": _git(root, "rev-parse", "HEAD"),
        "tree": _git(root, "rev-parse", "HEAD^{tree}"),
        "differs": _git(root, "status", "--porcelain").splitlines(),
        "toolchain": rustc.stdout.strip() or rustc.stderr.strip(),
        "lock": hashlib.sha256(lock.read_bytes()).hexdigest(),
        "crate": crate,
        "features": features,
        "target": os.environ.get("CARGO_BUILD_TARGET", "thumbv7em-none-eabihf"),
        "image": image_identity(image),
    }
