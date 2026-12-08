#!/usr/bin/env python3
"""Round trips of the framebuffer dump, with the code the board runs.

  .venv/bin/python tools/legacy_sim/test_fb_dump.py

The board side is the FRAMEBUFFER text of gen_trace_board.py: fb_dump() and
what it calls. It runs here in bin/micropython_unix of the legacy tree
(SPECTER_LEGACY_ROOT), over images laid out like the panel's framebuffer, with
the registers of the display controller replaced by a table. The lines it
writes are read the way the harness reads a console, decoded and rendered by
python/specter_harness/serial_board.py.

The unix build does not cover what is specific to the board: the UART and the
time a dump takes. Its integers are 64-bit, so the stub hands a register over
signed, as machine.mem32 does on the board (build M read the framebuffer address
0xC0000000 as -1073741824). An image can lie at the board's framebuffer address,
0xC0000000, served by the stub; otherwise the SDRAM is the range of the image on
this host, so that a framebuffer address outside it is still refused.

On the board the dump failed twice (build N) with "memory allocation failed,
allocating 856 bytes" while 28 KB were free: the heap was fragmented, not
empty. Since then the dump takes its two buffers once, after a collection,
smaller ones if the large pair does not fit, and encodes base64 itself instead
of asking binascii for a new bytes object. The scenario "small heap" refuses
every buffer above 200 bytes and expects the fallback to parts of 75 bytes.
What the unix build cannot show: the cost of an object on the board's nearly
full heap, and that a slice of a memoryview is a view on the board but a copy
here, so the run search takes another route there than it looks.
"""

from __future__ import annotations

import base64
import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "python"))
sys.path.insert(0, str(HERE))

import gen_trace_board  # noqa: E402
from specter_harness.legacy_sim import default_legacy_root  # noqa: E402
from specter_harness.serial_board import decode_frame, frame_to_image  # noqa: E402

W, H, PITCH, BPP = 480, 800, 1920, 4
BACKGROUND_ARGB = 0x00FFFF
CR, WHPCR, PFCR, CFBAR, CFBLR, CFBLNR, BCCR = 0x40016884, 0x40016888, 0x40016894, 0x400168AC, 0x400168B0, 0x400168B4, 0x4001682C

UNIX = '''
import binascii, builtins, gc, json, sys, time, uctypes

real_bytearray = bytearray

def small_bytearray(*args):
    if len(args) == 1 and isinstance(args[0], int) and args[0] > 200:
        raise MemoryError
    return real_bytearray(*args)

class Registers:
    def __init__(self, table):
        self.table = table
    def __getitem__(self, addr):
        v = self.table[addr]
        return v - (1 << 32) if (1 << 31) <= v < (1 << 32) else v

class Machine:
    def __init__(self):
        self.mem32 = Registers({})

class Uart:
    @staticmethod
    def write(data):
        sys.stdout.write(data)

machine = Machine()
sys.modules["machine"] = machine
addressof = uctypes.addressof
real_bytearray_at = uctypes.bytearray_at

class Images:
    def __init__(self):
        self.windows = []
    def bytearray_at(self, addr, size):
        for base, buf in self.windows:
            if base <= addr and addr + size <= base + len(buf):
                return buf[addr - base:addr - base + size]
        return real_bytearray_at(addr, size)

uctypes = Images()
exec(open(sys.argv[1]).read())
for spec in json.load(open(sys.argv[2])):
    image = bytearray(open(spec["file"], "rb").read())
    addr = addressof(image)
    table = {int(k): v for k, v in spec["registers"].items()}
    if table[0x400168AC] is None:
        table[0x400168AC] = addr
        SDRAM_START, SDRAM_END = addr & ~0xFFFF, addr + len(image) + 0x10000
        uctypes.windows = []
    else:
        where = 0xC0000000 if table[0x400168AC] == "image" else table[0x400168AC]
        table[0x400168AC] = where
        SDRAM_START, SDRAM_END = 0xC0000000, 0xC1000000
        uctypes.windows = [(where, image)]
    machine.mem32.table = table
    builtins.bytearray = small_bytearray if spec.get("small heap") else real_bytearray
    print(json.dumps({"event": "scenario", "name": spec["name"]}))
    try:
        fb_dump(Uart, lambda obj: print(json.dumps(obj)))
    except (ValueError, MemoryError) as e:
        print(json.dumps({"event": "error", "where": "fb", "error": str(e)}))
'''


def bgra(b: int, g: int, r: int, a: int = 255) -> bytes:
    return bytes((b, g, r, a))


def channels() -> bytes:
    """Four rows of 480 pixels, all different from their neighbours: in each row one byte of the pixel counts up,
    the other three stay 0, so a run search that ignores a byte merges pixels here."""
    return b"".join(b"".join(bytes(v if k == lane else 0 for k in range(4)) for v in list(range(240)) * 2)
                    for lane in range(4))


def panel(frame: bytes, lines: int = H, pitch: int = PITCH, bpp: int = BPP, pf: int = 0, at=None) -> dict:
    """An image with the registers that describe it.

    BACKGROUND_ARGB is the background colour of the controller, ARGB. CFBAR None
    means: the address of the image on this host; "image": the image lies at the
    board's framebuffer address, 0xC0000000.
    """
    width = pitch // bpp
    return {"frame": frame, "lines": lines, "pitch": pitch, "bpp": bpp, "pf": pf, "w": width,
            "registers": {CR: 1, WHPCR: (43 + width - 1) << 16 | 43, PFCR: pf, CFBAR: at,
                          CFBLR: pitch << 16 | width * bpp + 3, CFBLNR: lines, BCCR: BACKGROUND_ARGB}}


def images() -> dict[str, dict]:
    """Images by what they exercise: one colour, one colour per row, short runs among long ones, no runs at all,
    pixels that differ in one byte only, runs at the length where the record changes shape, pixels with alpha."""
    rng = random.Random(7)
    white, dark = bgra(255, 255, 255), bgra(0x1B, 0x2A, 0x33)
    text = []
    for y in range(H):
        x = 0
        while x < W:
            run = min(rng.choice([1, 1, 2, 3, 6, 40, 90]), W - x)
            ink = 100 < y < 300 and 40 < x < 440
            text += [dark if ink else white] * run
            x += run
    stair, colours = [], 0
    while len(stair) < W * 20:
        for run in range(1, 81):
            stair += [bgra(colours, 255 - colours, colours * 7 & 255)] * run
            colours += 1
    return {
        "solid": panel(white * W * H),
        "stair": panel(b"".join(stair[:W * 20]), lines=20),
        "channels": panel(channels(), lines=4),
        "one run": panel(white * W, lines=1),
        "two runs": panel(white * (W // 2) + dark * (W - W // 2), lines=1),
        "three runs": panel(b"".join(bgra(y, 0, 0) * (W // 3) for y in range(3)) + white * (W - 3 * (W // 3)),
                            lines=1),
        "rows": panel(b"".join(bgra(y & 255, y * 7 & 255, y * 13 & 255) * W for y in range(H))),
        "text": panel(b"".join(text)),
        "noise": panel(b"".join(rng.randbytes(4) for _ in range(W * 40)), lines=40),
        "254": panel(b"".join(bgra(y, 0, 0) * 254 for y in range(3)), lines=3, pitch=254 * 4),
        "255": panel(b"".join(bgra(0, y, 0) * 255 for y in range(3)), lines=3, pitch=255 * 4),
        "alpha": panel(b"".join(bgra(255, 0, 0, 255) + bgra(0, 0, 255, 128) + bgra(0, 255, 0, 0) for _ in range(160)),
                       lines=1),
        "at 0xC0000000": panel(b"".join(bgra(y, 0, 0) * W for y in range(3)), lines=3, at="image"),
    }


def small_heap() -> dict[str, dict]:
    """An image dumped with the bytearray builtin refusing more than 200 bytes at once."""
    image = panel(b"".join(bgra(y, 0, 0) * W for y in range(40)), lines=40)
    return {"small heap": dict(image, **{"small heap": True})}


def rejected() -> dict[str, dict]:
    """Geometries the dump must refuse instead of reading: a 2-byte pixel among them, which only the host renders."""
    solid = images()["solid"]

    def variant(*changes: tuple[int, int]) -> dict:
        return dict(solid, registers=solid["registers"] | dict(changes))

    return {
        "layer off": variant((CR, 0)),
        "odd pitch": variant((CFBLR, (PITCH + 2) << 16 | W * BPP + 3)),
        "outside the SDRAM": variant((CFBAR, 0x20000000)),
        "rgb565": variant((PFCR, 2), (CFBLR, 960 << 16 | W * 2 + 3)),
    }


def run_count(frame: bytes, bpp: int) -> int:
    """The runs of equal pixels in a frame."""
    return 1 + sum(frame[i:i + bpp] != frame[i - bpp:i] for i in range(bpp, len(frame), bpp))


def parse_console(out: bytes) -> dict[str, dict]:
    """The console lines of the unix run, grouped by scenario: header, parts by number, last record."""
    groups, current = {}, None
    for raw in out.decode().splitlines():
        if not raw.strip():
            continue
        ev = json.loads(raw)
        if ev.get("event") == "scenario":
            current = groups.setdefault(ev["name"], {"header": None, "parts": {}, "last": None})
        elif current is None:
            raise AssertionError(f"a line before the first scenario: {raw[:80]}")
        elif ev.get("event") == "fb" and "part" in ev:
            current["parts"][ev["part"]] = ev["data"]
        elif ev.get("event") == "fb":
            current["header"] = ev
        else:
            current["last"] = ev
    return groups


def dumps(scenarios: dict[str, dict], workdir: Path) -> dict[str, dict]:
    """fb_dump of every image on the unix build of the firmware.

    Its default heap, 1 MiB, is smaller than one image, hence heapsize=64M.
    """
    spec = []
    for name, image in scenarios.items():
        file = workdir / (name.replace(" ", "_") + ".bin")
        file.write_bytes(image["frame"])
        spec.append({"name": name, "file": str(file), "registers": {str(k): v for k, v in image["registers"].items()},
                     "small heap": image.get("small heap", False)})
    spec_path = workdir / "spec.json"
    spec_path.write_text(json.dumps(spec))
    source, script = workdir / "framebuffer.py", workdir / "run.py"
    source.write_text(gen_trace_board.FRAMEBUFFER)
    script.write_text(UNIX)
    mp = default_legacy_root() / "bin" / "micropython_unix"
    out = subprocess.run([str(mp), "-X", "heapsize=64M", str(script), str(source), str(spec_path)],
                         capture_output=True, check=True).stdout
    return parse_console(out)


class FramebufferDump(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.images = images()
        cls.tmp = tempfile.TemporaryDirectory(prefix="fb-dump-")
        cls.dumps = dumps({**cls.images, **rejected(), **small_heap()}, Path(cls.tmp.name))

    def test_every_dump_ends_in_an_ack(self):
        for name, dump in self.dumps.items():
            if name not in rejected():
                last = dump["last"]
                self.assertEqual((last["event"], last["cmd"], last["ok"]), ("ack", "fb", True), f"{name}: {last}")
                self.assertIsNotNone(dump["header"], name)

    def test_every_image_round_trips(self):
        for name, image in self.images.items():
            frame = decode_frame(self.dumps[name]["header"], self.dumps[name]["parts"])
            self.assertEqual((len(frame), frame), (image["pitch"] * image["lines"], image["frame"]), name)

    def test_header_describes_the_registers(self):
        for name, image in self.images.items():
            header = self.dumps[name]["header"]
            self.assertEqual({k: header[k] for k in ("lines", "pitch", "bpp", "pf", "w")},
                             {k: image[k] for k in ("lines", "pitch", "bpp", "pf", "w")}, name)
            self.assertEqual((header["bg"], header["pixels"], header["fmt"]),
                             (hex(BACKGROUND_ARGB), image["w"] * image["lines"], "rle"), name)
        # the board hands 0xC0000000 over as -1073741824
        self.assertEqual(self.dumps["at 0xC0000000"]["header"]["base"], "0xc0000000")

    def test_runs_and_parts(self):
        """The records follow the record shape: 384000 pixels of one colour are five records of 65536 and one
        of 56320, all six escaped at 7 bytes; a row of 480 pixels is one escaped record; 254 pixels are not
        escaped and 255 are; a part of one-pixel records holds 120 of them."""
        solid = self.dumps["solid"]["last"]
        self.assertEqual((solid["runs"], solid["bytes"], solid["parts"]), (6, 42, 1))
        self.assertEqual((self.dumps["rows"]["last"]["runs"], self.dumps["rows"]["last"]["bytes"]), (H, H * 7))
        for name, size in (("254", 5), ("255", 7)):
            last = self.dumps[name]["last"]
            self.assertEqual((last["runs"], last["bytes"]), (3, 3 * size), name)
        noise = self.dumps["noise"]["last"]
        self.assertEqual((noise["runs"], noise["bytes"], noise["parts"]), (W * 40, W * 40 * 5, W * 40 * 5 // 600))

    def test_part_lines_stay_short_and_unwrapped(self):
        for name, dump in self.dumps.items():
            for number, data in dump["parts"].items():
                self.assertEqual(data, "".join(data.split()), f"{name}: part {number} has whitespace")
                self.assertLessEqual(len(data), 808, f"{name}: part {number}")

    def test_parts_grow_to_the_limit_before_they_are_sent(self):
        """Nothing but the last part of a dump is shorter than part_bytes."""
        for name, dump in self.dumps.items():
            if name in rejected():
                continue
            last = dump["last"]
            size = last["part_bytes"]
            self.assertGreaterEqual(size, 75, name)
            self.assertEqual(sorted(dump["parts"]), list(range(1, last["parts"] + 1)), name)
            sent = [len(base64.b64decode(dump["parts"][k])) for k in range(1, last["parts"])]
            self.assertTrue(all(size <= n <= size + 6 for n in sent), f"{name}: {sent[:12]}")
            self.assertEqual(sum(sent) + len(base64.b64decode(dump["parts"][last["parts"]])), last["bytes"], name)

    def test_small_heap_falls_back_to_short_parts(self):
        dump = self.dumps["small heap"]
        last = dump["last"]
        self.assertEqual((last["event"], last.get("ok"), last.get("part_bytes"), last.get("parts")), ("ack", True, 75, 4))
        self.assertEqual(decode_frame(dump["header"], dump["parts"]), small_heap()["small heap"]["frame"])
        self.assertEqual({d["last"]["part_bytes"] for n, d in self.dumps.items() if n not in rejected()} - {75}, {600})

    def test_staircase_of_run_lengths(self):
        """Every run length from 1 to 80 is found, across the 16 pixels tested byte by byte."""
        last = self.dumps["stair"]["last"]
        image = self.images["stair"]
        frame = decode_frame(self.dumps["stair"]["header"], self.dumps["stair"]["parts"])
        self.assertEqual(frame, image["frame"])
        self.assertEqual(last["runs"], run_count(image["frame"], image["bpp"]))
    def test_rejected_geometry_is_an_error_not_a_dump(self):
        for name in rejected():
            dump = self.dumps[name]
            self.assertEqual((dump["parts"], dump["header"]), ({}, None), name)
            self.assertEqual((dump["last"]["event"], dump["last"]["where"]), ("error", "fb"), name)
            self.assertTrue(dump["last"]["error"], name)

    def test_decoder_refuses_corruption(self):
        header, parts = self.dumps["text"]["header"], self.dumps["text"]["parts"]
        self.assertGreater(len(parts), 2)
        with self.assertRaisesRegex(ValueError, "decode to"):
            decode_frame(header, {k: v for k, v in parts.items() if k != 2})
        with self.assertRaisesRegex(ValueError, "decode to"):
            decode_frame(dict(header, lines=header["lines"] + 1), parts)
        for cut in (parts[1][:-4], base64.b64encode(b"\0" + base64.b64decode(parts[1])[1:]).decode(),
                    base64.b64encode(base64.b64decode(parts[1])[:-1]).decode()):
            with self.assertRaisesRegex(ValueError, "bad record"):
                decode_frame(header, dict(parts) | {1: cut})

    def test_image_shows_the_pixels(self):
        for name in ("solid", "rows", "text", "stair", "one run", "two runs", "three runs", "at 0xC0000000"):
            frame = decode_frame(self.dumps[name]["header"], self.dumps[name]["parts"])
            png = frame_to_image(self.dumps[name]["header"], frame)
            rgb = bytes(c for i in range(0, len(frame), 4) for c in (frame[i + 2], frame[i + 1], frame[i]))
            self.assertEqual((png.mode, png.size), ("RGB", (self.images[name]["w"], self.images[name]["lines"])), name)
            self.assertEqual(png.tobytes(), rgb, name)
        with self.assertRaisesRegex(ValueError, "only ARGB8888"):
            frame_to_image(dict(self.dumps["solid"]["header"], bpp=2), b"\0" * (960 * 20))

    def test_image_blends_alpha_over_the_background(self):
        """The pixels of the row are blue, red at alpha 128 (R=255*128/255, G=B=255*127/255 over the
        background), and a transparent one, which shows the background."""
        header, parts = self.dumps["alpha"]["header"], self.dumps["alpha"]["parts"]
        png = frame_to_image(header, decode_frame(header, parts))
        self.assertEqual([png.getpixel((x, 0)) for x in range(3)], [(0, 0, 255), (128, 127, 127), (0, 255, 255)])


def load() -> unittest.TestSuite:
    return unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])


if __name__ == "__main__":
    unittest.main(verbosity=1)
