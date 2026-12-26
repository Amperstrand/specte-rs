"""What a dump of the panel would cost, and whether it compares: the firmware's `!fb` read without a board.

The firmware answers `!fb` with its framebuffer as the display controller scans it out
(`rust/board/firmware/src/main.rs`, `framebuffer`): a header, then the pixels run-length coded,
in parts (`python/specter_harness/serial_board.py`, `decode_frame`). A capture of the port is
the same framebuffer rendered on the host. This module encodes a capture the way the firmware
sends its frame, decodes it with the harness's own decoder, and says two things: that the
frame, once on the wire and back, compares as the same screen (so a `board_serial` executor
would need no measure of its own, only the two existing ends), and what a screen costs in
bytes and in seconds of the console at a baud rate. Nothing here opens a port.

What no board-less run can show: the frame as the controller really scans it (alpha over the
background colour, a pitch with a blanking), and the time the SDRAM read takes on the device.
"""
from __future__ import annotations

import base64
import io
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image

from visual import metrics as M

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "specte-visual-framebuffer/1"
BAUDS = (115200, 1_000_000)
PART = 2048                                                  # the console hands over lines of two kilobytes


def encode(rgb: bytes, bpp: int = 4) -> list[dict[int, str]]:
    """The pixels run-length coded as the firmware sends them, in base64 parts."""
    px = [rgb[i:i + bpp] for i in range(0, len(rgb), bpp)]
    records = []
    i = 0
    while i < len(px):
        n = 1
        while i + n < len(px) and px[i + n] == px[i] and n < 65536:
            n += 1
        records.append((bytes([n]) if n < 255 else bytes([255, (n - 1) & 255, ((n - 1) >> 8) & 255])) + px[i])
        i += n
    parts, buf = [], bytearray()                              # a record is never cut in two by a part
    for r in records:
        if buf and len(buf) + len(r) > PART:
            parts.append(bytes(buf))
            buf = bytearray()
        buf += r
    if buf:
        parts.append(bytes(buf))
    return {k: base64.b64encode(p).decode() for k, p in enumerate(parts)}


def as_frame(png: Path) -> tuple[dict, bytes]:
    """The header and the pixels of a capture, as the controller would hold them (ARGB8888, BGRA in memory)."""
    img = Image.open(png).convert("RGB")
    rgb = img.tobytes()
    frame = bytearray()
    for i in range(0, len(rgb), 3):
        frame += bytes((rgb[i + 2], rgb[i + 1], rgb[i], 255))
    return {"w": img.width, "lines": img.height, "pitch": img.width * 4, "bpp": 4, "pf": 2, "bg": "0x000000"}, bytes(frame)


def of_capture(png: Path) -> dict:
    from specter_harness.serial_board import decode_frame, frame_to_image

    header, frame = as_frame(png)
    parts = encode(frame)
    began = time.time()
    back = frame_to_image(header, decode_frame(header, parts))
    ms = round((time.time() - began) * 1000, 1)
    a, b = M.load(png), np.array(back.convert("RGB"))
    changed, count, _ = M.perceptual_diff(a, b, 1, True)
    raw = sum(len(base64.b64decode("".join(p.split()))) for p in parts.values())
    return {"screen": png.name, "bytes": raw, "parts": len(parts), "raw_frame_bytes": len(frame),
            "seconds_on_the_console": {str(baud): round(raw * 10 / baud, 2) for baud in BAUDS},
            "decode_ms": ms, "differs_after_the_wire": int(count), "same": count == 0}


def of_run(out: Path, run: str, stories: list[str], executor: str = "rust_renderer") -> dict:
    rows = []
    for sid in stories:
        manifest = json.loads((out / "captures" / executor / run / sid / "manifest.json").read_text(encoding="utf-8"))
        for st in manifest.get("steps") or []:
            ref = st.get("stable") or {}
            if ref.get("png"):
                rows.append(of_capture(out / "captures" / executor / run / sid / ref["png"]))
    raw = [r["bytes"] for r in rows]
    return {"schema": SCHEMA, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "run": run, "screens": len(rows),
            "bytes_mean": sum(raw) // len(raw) if raw else None, "bytes_max": max(raw) if raw else None,
            "seconds_on_the_console": {str(baud): round(sum(raw) / len(raw) * 10 / baud, 2) for baud in BAUDS} if raw else {},
            "all_the_same_after_the_wire": all(r["same"] for r in rows), "screens_differing": sum(1 for r in rows if not r["same"]),
            "rows": rows}


def said(rep: dict) -> str:
    return "\n".join([
        f"framebuffer: {rep['screens']} screens of {rep['run']} encoded as the firmware sends a frame and decoded again: "
        f"{rep['screens_differing']} differ after the wire",
        f"  a screen on the console: {rep['bytes_mean']} B mean, {rep['bytes_max']} B max; "
        + ", ".join(f"{s} s at {b} baud" for b, s in rep["seconds_on_the_console"].items()),
        "  (the console's own baud rate, the SDRAM read on the device and a pixel with alpha are known on a board only)",
    ])
