#!/usr/bin/env python3
"""The flash of the board as read back, against the image that was written to it.

usage: readback_check.py <image.bin> <readback.bin>

An image of the device is in two parts with the flash filesystem between them (the head up to
its last byte that is neither erased nor zero, the tail after the filesystem up to its last such
byte): tools/bundle_identity.py names both ends. The filesystem is the firmware's to format, so
only the two parts are compared, byte for byte, and what lies behind the image must be erased.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "tools"))
import bundle_identity  # noqa: E402

image, readback = Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).read_bytes()
ident = bundle_identity.firmware_identity(image)
head_end = int(ident["head_end"], 16) - 0x08000000
tail_end = int(ident["tail_end"], 16) - 0x08000000 + 1
fs_start, fs_end = 0x8000, 0x20000
rows = {
    "head [0, head_end)": "identical" if readback[:head_end] == image[:head_end] else "DIFFERS",
    "tail [filesystem end, tail_end)": "identical" if readback[fs_end:tail_end] == image[fs_end:tail_end] else "DIFFERS",
    "filesystem [0x8000, 0x20000)": f"image {sum(b != 255 for b in image[fs_start:fs_end])} bytes not 0xff, "
                                    f"flash {sum(b != 255 for b in readback[fs_start:fs_end])} (the firmware formats it)",
    "behind tail_end up to the end of the image file": f"{sum(b != 255 for b in image[tail_end:])} bytes not 0xff in the image, "
                                                      f"{sum(b != 255 for b in readback[tail_end:len(image)])} in the flash",
    "behind the image": f"{sum(b != 255 for b in readback[len(image):])} bytes not 0xff of {len(readback) - len(image)}",
}
print(f"image {len(image)} bytes, firmware {ident['firmware'][:16]}, head_end {ident['head_end']}, tail_end {ident['tail_end']}, "
      f"image_end {ident['image_end']}; read back {len(readback)} bytes")
for name, verdict in rows.items():
    print(f"  {name}: {verdict}")
ok = rows["head [0, head_end)"] == "identical" and rows["tail [filesystem end, tail_end)"] == "identical"
print("VERDICT:", "the board's flash holds the image" if ok else "THE FLASH DOES NOT HOLD THE IMAGE")
sys.exit(0 if ok else 1)
