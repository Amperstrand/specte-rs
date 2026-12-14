#!/usr/bin/env python3
"""The wallet's side of the camera: what a wallet shows, and what it reads back (#294).

`journey.py --journey qr-sign` drives it. For each of the three forms of the legacy
(`Base64QREncoder`, `LegacyBCUREncoder`, `CryptoPSBTEncoder`, src/qrencoder.py) a PSBT that
Bitcoin Core made on regtest is:

- shown as the wallet would show it: the codes are the legacy's own, made by its encoder
  classes under CPython (`LegacyQr`), and drawn with `qrencode` for the story;
- read by the device through the `qr` line of its console, one code at a time, as the scanner
  brings them to the camera host (`Model::scan_frame`); or, with `via="scanner"`, written to
  the source of codes of the loopback (`--scanner=<host>:<port>`, `scanner_source.py`), which
  hands them to the session through the arm the firmware's loop has for a frame of the module
  (`Scanner::read`): no line is sent on the console then, and the device says of each code
  (`{"event":"scanner","frame":N,"bytes":M}`) before what became of it;
- reviewed and confirmed on the panel, the outputs read from its pixels;
- read back from the panel of `alert.tx_signed` by two decoders (`zbarimg`, `zxing-cpp`) and
  assembled without a line of the port: the standard library for Text, `bcur.py` of the legacy
  for Legacy BC-UR, `microur` of the legacy for Crypto-psbt (`FrameAssembler`);
- judged by Core: finalized, taken to the mempool, mined.

The tree of the legacy is read where the other tools read it (`SPECTER_LEGACY_ROOT`,
`/root/src/specter-diy` by default) and never written; where it is not there the journey fails
saying so. The words are the test mnemonic of the stories: never a real key.

The devices draw the next part of an animated code on their own every 500 ms
(`Session::refresh`, #303), so the journey dumps the panel as it is without asking for
the screen between dumps.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import importlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import qr_evidence  # noqa: E402
import scanner_source  # noqa: E402

LEGACY_ROOT = Path(os.environ.get("SPECTER_LEGACY_ROOT", "/root/src/specter-diy"))
FORMATS = ("text", "bcur", "crypto")
PART_LEN = 300
MAX_SINGLE_LEN = 858
PSBT_MAGIC = b"psbt\xff"

PART_TEXT_RE = re.compile(r"^p(\d+)of(\d+) (.*)$", re.S)
BCUR_MULTI_RE = re.compile(r"^UR:BYTES/(\d+)OF(\d+)/([^/]+)/(.+)$", re.I | re.S)
BCUR_SINGLE_HASH_RE = re.compile(r"^UR:BYTES/([^/]+)/(.+)$", re.I | re.S)
BCUR_SINGLE_RE = re.compile(r"^UR:BYTES/([^/]+)$", re.I | re.S)
CRYPTO_RE = re.compile(r"^UR:CRYPTO-PSBT/(\d+)-(\d+)/(.+)$", re.I | re.S)
AMOUNT_LINE_RE = re.compile(r"(\d?)\.(\d{8})\s+t?B[IT]C", re.I)
RATE_MS = 500
POLL_S = 0.55
STALE_DUMPS = 3

DECODER_LINEAGE = {
    "text": "python-stdlib-base64",
    "bcur": "legacy-bcur",
    "crypto": "legacy-microur",
}


class QrSignError(Exception):
    """A host-side encoding, decoding, or camera-signing journey failure."""


class MpyStream:
    """Thin CPython adapter providing MicroPython's 2-arg `write(data, count)` and
    `readinto(buf, count)` on top of a standard Python binary or text stream."""

    def __init__(self, inner):
        self._inner = inner

    def write(self, data, count: int | None = None):
        if isinstance(data, str):
            data = data.encode("ascii")
        if count is not None:
            data = memoryview(data)[:count]
        return self._inner.write(data)

    def readinto(self, buf, count: int | None = None):
        if count is None:
            return self._inner.readinto(buf)
        chunk = self._inner.read(count)
        n = len(chunk)
        buf[:n] = chunk
        return n

    def read(self, n: int = -1):
        return self._inner.read(n)

    def seek(self, pos: int, whence: int = 0):
        return self._inner.seek(pos, whence)

    def tell(self):
        return self._inner.tell()

    def close(self):
        return self._inner.close()

    def getvalue(self):
        return self._inner.getvalue()

    def __enter__(self):
        self._inner.__enter__()
        return self

    def __exit__(self, *args):
        return self._inner.__exit__(*args)


def _b2a_base64_stream(sin, sout) -> int:
    """CPython stand-in for `helpers.b2a_base64_stream` (48-byte chunks, no newlines)."""
    total = 0
    while True:
        chunk = sin.read(48)
        if not chunk:
            break
        enc = binascii.b2a_base64(chunk).strip()
        sout.write(enc)
        total += len(enc)
    return total


def _read_write(fin, fout, chunk_size: int = 32) -> int:
    """CPython stand-in for `helpers.read_write`."""
    total = 0
    while True:
        chunk = fin.read(chunk_size)
        if not chunk:
            break
        fout.write(chunk)
        total += len(chunk)
    return total


def _mpy_open(path, mode: str = "r", *args, **kwargs):
    fh = open(path, mode, *args, **kwargs)
    if "b" in mode:
        return MpyStream(fh)
    return fh


class LegacyQr:
    """Legacy `specter-diy` QR encoders and UR/BC-UR decoders run directly under CPython."""

    def __init__(self, root: Path = LEGACY_ROOT):
        self.root = Path(root)
        common = self.root / "f469-disco" / "libs" / "common"
        embit = common / "embit" / "src"
        source = self.root / "src"
        required = (
            common / "bcur.py",
            common / "microur" / "encoder.py",
            common / "microur" / "decoder.py",
            common / "microur" / "util" / "cbor.py",
            source / "qrencoder.py",
        )
        missing = [str(p) for p in required if not p.is_file()]
        if missing:
            raise FileNotFoundError(f"legacy QR modules not found under {self.root}: {', '.join(missing)}")

        for entry in (str(source), str(embit), str(common)):
            if entry not in sys.path:
                sys.path.insert(0, entry)

        self.bcur = importlib.import_module("bcur")
        self.bcur.BytesIO = lambda data=b"": MpyStream(
            io.BytesIO(data.encode("ascii") if isinstance(data, str) else data)
        )
        self.URDecoder = importlib.import_module("microur.decoder").URDecoder
        self.cbor = importlib.import_module("microur.util.cbor")

        helpers_stub = types.ModuleType("helpers")
        helpers_stub.b2a_base64_stream = _b2a_base64_stream
        helpers_stub.read_write = _read_write

        prev_helpers = sys.modules.get("helpers")
        sys.modules["helpers"] = helpers_stub
        try:
            spec = importlib.util.spec_from_file_location("_legacy_qrencoder", source / "qrencoder.py")
            assert spec is not None and spec.loader is not None
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        finally:
            if prev_helpers is None:
                sys.modules.pop("helpers", None)
            else:
                sys.modules["helpers"] = prev_helpers

        mod.open = _mpy_open
        self.qrencoder = mod
        self._encoders = {
            "text": mod.Base64QREncoder,
            "bcur": mod.LegacyBCUREncoder,
            "crypto": mod.CryptoPSBTEncoder,
        }

    def encode_full(self, psbt_bytes: bytes, fmt: str, part_len: int = PART_LEN, max_len: int = MAX_SINGLE_LEN) -> str:
        """Single-frame encoding from the legacy encoder (`get_full(max_len)`), or empty string."""
        cls = self._encoder_class(fmt)
        with tempfile.TemporaryDirectory(prefix="specte-qr-enc-") as td:
            tf = str(Path(td) / "qrtmp")
            enc = cls(MpyStream(io.BytesIO(psbt_bytes)), part_len=part_len, tempfile=tf)
            if fmt == "crypto":
                enc.f = MpyStream(open(tf, "rb"))
            with enc:
                return enc.get_full(max_len)

    def encode(
        self,
        psbt_bytes: bytes,
        fmt: str,
        part_len: int = PART_LEN,
        fountain_count: int | None = None,
    ) -> list[str]:
        """Animated part frames from the legacy encoder (`enc[0]`, `enc[1]`, ...).

        For `text` and `bcur`, returns all `len(enc)` parts in order (`pMofN ...` or
        `UR:BYTES/mOFn/...`, or single `UR:BYTES/...` when `len(enc) == 1`).
        For `crypto`, returns `fountain_count` fountain frames (default `max(len(enc) * 3, len(enc) + 6)`).
        """
        cls = self._encoder_class(fmt)
        with tempfile.TemporaryDirectory(prefix="specte-qr-enc-") as td:
            tf = str(Path(td) / "qrtmp")
            enc = cls(MpyStream(io.BytesIO(psbt_bytes)), part_len=part_len, tempfile=tf)
            if fmt == "crypto":
                enc.f = MpyStream(open(tf, "rb"))
            with enc:
                count = len(enc) if fmt != "crypto" else (
                    fountain_count if fountain_count is not None else max(len(enc) * 3, len(enc) + 6)
                )
                return [enc[i] for i in range(count)]

    def iter_frames(self, psbt_bytes: bytes, fmt: str, part_len: int = PART_LEN):
        """Yield frames from the legacy encoder one by one (`enc[0]`, `enc[1]`, ...).

        Stops after `len(enc)` for finite formats (`text`, `bcur`), and continues indefinitely
        for the `crypto` fountain until the caller stops iterating.
        """
        cls = self._encoder_class(fmt)
        with tempfile.TemporaryDirectory(prefix="specte-qr-enc-") as td:
            tf = str(Path(td) / "qrtmp")
            enc = cls(MpyStream(io.BytesIO(psbt_bytes)), part_len=part_len, tempfile=tf)
            if fmt == "crypto":
                enc.f = MpyStream(open(tf, "rb"))
            with enc:
                if fmt == "crypto":
                    idx = 0
                    while True:
                        yield enc[idx]
                        idx += 1
                else:
                    for idx in range(len(enc)):
                        yield enc[idx]

    def decode_bcur(self, payload: str, checksum: str | None = None) -> bytes:
        """Decode a Legacy BC-UR payload using the legacy `bcur.bcur_decode`."""
        return bytes(self.bcur.bcur_decode(payload, checksum=checksum))

    def new_crypto_decoder(self):
        return self.URDecoder()

    def _encoder_class(self, fmt: str):
        if fmt not in self._encoders:
            raise QrSignError(f"unknown QR format {fmt!r}: expected one of {FORMATS}")
        return self._encoders[fmt]


def decode_text_frames(frames: list[str], require_psbt_magic: bool = True) -> bytes:
    """Assemble and base64-decode Text QR frame(s) using only Python's standard library."""
    if not frames:
        raise QrSignError("no Text frames to decode")
    first = frames[0].strip()
    match = PART_TEXT_RE.match(first)
    if not match:
        if len(frames) != 1:
            raise QrSignError(f"expected 1 single Text frame, got {len(frames)}")
        raw = base64.b64decode(first, validate=True)
    else:
        total = int(match.group(2))
        if total < 1:
            raise QrSignError(f"invalid Text part total: {total}")
        parts: dict[int, str] = {}
        for frame in frames:
            m = PART_TEXT_RE.match(frame.strip())
            if not m:
                raise QrSignError(f"non-part Text frame mixed into multi-part set: {frame[:40]!r}")
            idx, n, body = int(m.group(1)), int(m.group(2)), m.group(3)
            if n != total or idx < 1 or idx > total:
                raise QrSignError(f"bad Text part prefix p{idx}of{n} (expected total {total})")
            if idx in parts and parts[idx] != body:
                raise QrSignError(f"conflicting Text part {idx} of {total}")
            parts[idx] = body
        if len(parts) != total:
            raise QrSignError(f"incomplete Text code: got {len(parts)} of {total} parts")
        joined = "".join(parts[i] for i in range(1, total + 1))
        raw = base64.b64decode(joined, validate=True)
    if require_psbt_magic and not raw.startswith(PSBT_MAGIC):
        raise QrSignError(f"decoded Text bytes do not start with PSBT magic: {raw[:8].hex()}")
    return raw


def decode_bcur_frames(legacy: LegacyQr, frames: list[str], require_psbt_magic: bool = True) -> bytes:
    """Assemble and decode Legacy BC-UR frame(s) using legacy `bcur.bcur_decode`."""
    if not frames:
        raise QrSignError("no Legacy BC-UR frames to decode")
    first = frames[0].strip()
    multi = BCUR_MULTI_RE.match(first)
    if multi:
        total = int(multi.group(2))
        expected_hash = multi.group(3).upper()
        parts: dict[int, str] = {}
        for frame in frames:
            m = BCUR_MULTI_RE.match(frame.strip())
            if not m:
                raise QrSignError(f"non-multipart Legacy BC-UR frame: {frame[:50]!r}")
            idx, n, digest, body = int(m.group(1)), int(m.group(2)), m.group(3).upper(), m.group(4)
            if n != total or idx < 1 or idx > total:
                raise QrSignError(f"bad Legacy BC-UR part {idx}OF{n} (expected total {total})")
            if digest != expected_hash:
                raise QrSignError(f"Legacy BC-UR checksum mismatch: {digest} != {expected_hash}")
            if idx in parts and parts[idx] != body:
                raise QrSignError(f"conflicting Legacy BC-UR part {idx} of {total}")
            parts[idx] = body
        if len(parts) != total:
            raise QrSignError(f"incomplete Legacy BC-UR code: got {len(parts)} of {total} parts")
        joined = "".join(parts[i] for i in range(1, total + 1))
        raw = legacy.decode_bcur(joined, checksum=expected_hash)
    else:
        if len(frames) != 1:
            raise QrSignError(f"expected 1 single Legacy BC-UR frame, got {len(frames)}")
        m_hash = BCUR_SINGLE_HASH_RE.match(first)
        m_plain = BCUR_SINGLE_RE.match(first)
        if m_hash:
            raw = legacy.decode_bcur(m_hash.group(2), checksum=m_hash.group(1))
        elif m_plain:
            raw = legacy.decode_bcur(m_plain.group(1))
        else:
            raise QrSignError(f"not a Legacy BC-UR frame: {first[:50]!r}")
    if require_psbt_magic and not raw.startswith(PSBT_MAGIC):
        raise QrSignError(f"decoded Legacy BC-UR bytes do not start with PSBT magic: {raw[:8].hex()}")
    return raw


class FrameAssembler:
    """Stateful independent assembler for signed PSBT frames read from the device screen."""

    def __init__(self, fmt: str, legacy: LegacyQr | None = None, require_psbt_magic: bool = True):
        if fmt not in FORMATS:
            raise QrSignError(f"unknown QR format {fmt!r}")
        if fmt in ("bcur", "crypto") and legacy is None:
            raise QrSignError(f"format {fmt!r} requires a LegacyQr instance")
        self.fmt = fmt
        self.legacy = legacy
        self.require_psbt_magic = require_psbt_magic
        self.lineage = DECODER_LINEAGE[fmt]
        self.frames: list[str] = []
        self.unique_frames: list[str] = []
        self._seen: set[str] = set()
        self._parts: dict[int, str] = {}
        self._total: int | None = None
        self._bcur_hash: str | None = None
        self._ur_decoder = legacy.new_crypto_decoder() if fmt == "crypto" else None
        self._result: bytes | None = None

    @property
    def complete(self) -> bool:
        return self._result is not None

    @property
    def result_bytes(self) -> bytes:
        if self._result is None:
            raise QrSignError(f"{self.fmt} assembly is not complete")
        return self._result

    @property
    def result_base64(self) -> str:
        return base64.b64encode(self.result_bytes).decode("ascii")

    def feed(self, frame: str) -> bool:
        """Accept one decoded QR frame string; returns True once the full PSBT is assembled."""
        text = frame.strip()
        if not text:
            raise QrSignError("empty QR frame")
        self.frames.append(text)
        if text not in self._seen:
            self._seen.add(text)
            self.unique_frames.append(text)
        if self._result is not None:
            return True

        if self.fmt == "text":
            return self._feed_text(text)
        if self.fmt == "bcur":
            return self._feed_bcur(text)
        return self._feed_crypto(text)

    def _feed_text(self, text: str) -> bool:
        m = PART_TEXT_RE.match(text)
        if not m:
            self._result = decode_text_frames([text], require_psbt_magic=self.require_psbt_magic)
            self._total = 1
            return True
        idx, total, body = int(m.group(1)), int(m.group(2)), m.group(3)
        if self._total is None:
            self._total = total
        elif self._total != total:
            raise QrSignError(f"Text total changed from {self._total} to {total}")
        if idx < 1 or idx > total:
            raise QrSignError(f"Text part index out of range: {idx}/{total}")
        if idx in self._parts and self._parts[idx] != body:
            raise QrSignError(f"conflicting Text part {idx} of {total}")
        self._parts[idx] = body
        if len(self._parts) == total:
            ordered = [f"p{i}of{total} {self._parts[i]}" for i in range(1, total + 1)]
            self._result = decode_text_frames(ordered, require_psbt_magic=self.require_psbt_magic)
            return True
        return False

    def _feed_bcur(self, text: str) -> bool:
        assert self.legacy is not None
        m = BCUR_MULTI_RE.match(text)
        if not m:
            self._result = decode_bcur_frames(self.legacy, [text], require_psbt_magic=self.require_psbt_magic)
            self._total = 1
            return True
        idx, total, digest, body = int(m.group(1)), int(m.group(2)), m.group(3).upper(), m.group(4)
        if self._total is None:
            self._total = total
            self._bcur_hash = digest
        else:
            if self._total != total:
                raise QrSignError(f"Legacy BC-UR total changed from {self._total} to {total}")
            if self._bcur_hash != digest:
                raise QrSignError(f"Legacy BC-UR hash changed from {self._bcur_hash} to {digest}")
        if idx < 1 or idx > total:
            raise QrSignError(f"Legacy BC-UR part index out of range: {idx}/{total}")
        if idx in self._parts and self._parts[idx] != body:
            raise QrSignError(f"conflicting Legacy BC-UR part {idx} of {total}")
        self._parts[idx] = body
        if len(self._parts) == total:
            ordered = [f"UR:BYTES/{i}OF{total}/{self._bcur_hash}/{self._parts[i]}" for i in range(1, total + 1)]
            self._result = decode_bcur_frames(self.legacy, ordered, require_psbt_magic=self.require_psbt_magic)
            return True
        return False

    def _feed_crypto(self, text: str) -> bool:
        assert self.legacy is not None and self._ur_decoder is not None
        m = CRYPTO_RE.match(text)
        if not m:
            raise QrSignError(f"not a Crypto-psbt frame: {text[:50]!r}")
        self._total = int(m.group(2))
        self._ur_decoder.process_part(text)
        if self._ur_decoder.is_complete:
            with self._ur_decoder.result() as stream:
                length = self.legacy.cbor.read_bytes_len(stream)
                raw = bytes(stream.read(length))
            if self.require_psbt_magic and not raw.startswith(PSBT_MAGIC):
                raise QrSignError(f"decoded Crypto-psbt bytes do not start with PSBT magic: {raw[:8].hex()}")
            self._result = raw
            return True
        return False


def render_wallet_qr(frame: str, out_png: Path, module_px: int = 6, margin: int = 4) -> bool:
    """Render a wallet QR frame string to a PNG picture with `qrencode` if installed."""
    qrencode = shutil.which("qrencode")
    if not qrencode:
        return False
    out_png.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [qrencode, "-o", str(out_png), "-s", str(module_px), "-m", str(margin), "--", frame],
        capture_output=True,
        text=True,
        timeout=30,
    )
    return proc.returncode == 0 and out_png.is_file()


def decode_panel(picture: Path) -> dict:
    """Decode a QR picture with both `zbarimg` and `zxing-cpp` (reusing `qr_evidence`)."""
    from PIL import Image

    image = Image.open(picture).convert("RGBA").convert("RGB")
    reading = qr_evidence.decode(image, picture)
    zbar_found = reading["zbar"]["found"]
    zxing_found = reading["zxing"]["found"]
    zbar_text = zbar_found[0]["text"] if len(zbar_found) == 1 else None
    zxing_text = zxing_found[0]["text"] if len(zxing_found) == 1 else None
    agreed_text = zbar_text if (reading["agree"] == "agree" and zbar_text is not None) else None
    zxing_meta = zxing_found[0] if len(zxing_found) == 1 else {}
    return {
        "agree": reading["agree"],
        "text": agreed_text,
        "zbar_text": zbar_text,
        "zxing_text": zxing_text,
        "zbar_version": reading["zbar"].get("version"),
        "zxing_version": reading["zxing"].get("version"),
        "version": zxing_meta.get("version"),
        "ec_level": zxing_meta.get("ec_level"),
        "zbar": reading["zbar"],
        "zxing": reading["zxing"],
        "zbar_error": reading["zbar"].get("error"),
        "zxing_error": reading["zxing"].get("error"),
    }


def _ocr_similarity(ocr_text: str, expected: str) -> float:
    """Normalized edit similarity between OCR'd address glyphs and an expected bech32 address."""
    clean_ocr = re.sub(r"[^a-z0-9]", "", ocr_text.lower())
    clean_exp = re.sub(r"[^a-z0-9]", "", expected.lower())
    if not clean_exp:
        return 0.0
    if not clean_ocr:
        return 0.0
    # Levenshtein distance
    prev = list(range(len(clean_exp) + 1))
    for i, ca in enumerate(clean_ocr, 1):
        curr = [i]
        for j, cb in enumerate(clean_exp, 1):
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = curr
    dist = prev[-1]
    return max(0.0, 1.0 - dist / max(len(clean_ocr), len(clean_exp)))


def read_review_panel(picture: Path, expected_addresses: list[str] | None = None) -> dict:
    """Read amounts and address blocks from a `TransactionScreen` framebuffer PNG via tesseract.

    The amounts are read with a whitelist of digits and are exact. The addresses are read as
    well as tesseract reads the small type of the panel (it misreads some characters), so each
    expected address is given its similarity to every block read, and the similarity of the
    block that comes next: an address is told apart when the first is at least 0.65 and the
    next is at least 0.25 under it.
    """
    from PIL import Image
    import journey

    page = journey.read_page(picture)
    img = Image.open(picture)
    w, h = img.size
    rows: list[str] = []
    with tempfile.TemporaryDirectory(prefix="specte-review-ocr-") as td:
        line_png = Path(td) / "line.png"
        for top, bottom in journey.text_lines(picture, (0.02, 0.94)):
            if top < h * 0.18 or bottom > h * 0.86:
                continue
            box = (int(w * 0.02), max(0, top - 4), int(w * 0.94), min(h, bottom + 4))
            img.crop(box).resize(((box[2] - box[0]) * 3, (box[3] - box[1]) * 3), Image.LANCZOS).save(line_png)
            rows.append(journey.tesseract(line_png, "--psm", "7"))

    blocks: list[dict] = []
    i = 0
    while i < len(rows):
        m = AMOUNT_LINE_RE.search(rows[i])
        if not m:
            i += 1
            continue
        address_rows: list[str] = []
        j = i + 1
        while j < len(rows) and not AMOUNT_LINE_RE.search(rows[j]) and "fee" not in rows[j].lower() and "satoshi" not in rows[j].lower():
            address_rows.append(rows[j])
            j += 1
        blocks.append({"amount": f"{m.group(1) or '0'}.{m.group(2)}", "address_ocr": " ".join(address_rows)})
        i = j

    matches: list[dict] = []
    for address in expected_addresses or []:
        ranked = sorted((_ocr_similarity(block["address_ocr"], address) for block in blocks), reverse=True)
        best = ranked[0] if ranked else 0.0
        next_best = ranked[1] if len(ranked) > 1 else 0.0
        matches.append({
            "address": address,
            "read": next((b["address_ocr"] for b in blocks if _ocr_similarity(b["address_ocr"], address) == best), ""),
            "similarity": round(best, 3),
            "next_best": round(next_best, 3),
            "matched": best >= 0.65 and best - next_best >= 0.25,
        })

    return {
        "rows": rows,
        "amounts": [amt for _, amt in page["amounts"]],
        "blocks": blocks,
        "address_matches": matches,
    }


def _describe_psbt(core, psbt_b64: str) -> dict:
    """What Bitcoin Core says of a PSBT: the transaction, its inputs, its outputs."""
    decoded = core.ask("decodepsbt", psbt_b64)
    inputs = [
        f"{inp['witness_utxo']['amount']:.8f}" for inp in decoded.get("inputs", []) if "witness_utxo" in inp
    ]
    outputs = [
        {"amount": f"{vout['value']:.8f}", "address": vout.get("scriptPubKey", {}).get("address", "")}
        for vout in decoded.get("tx", {}).get("vout", [])
    ]
    return {"txid": decoded.get("tx", {}).get("txid"), "inputs": inputs, "outputs": outputs, "fee": decoded.get("fee")}


def _judge_with_height(core, signed_b64: str) -> dict:
    """What Core says of the signed transaction, with the block that holds it."""
    verdict = core.judge(signed_b64)
    if verdict.get("complete") and verdict.get("txid"):
        blockhash = core.ask("gettransaction", verdict["txid"], wallet="miner").get("blockhash")
        if blockhash:
            verdict["blockhash"] = blockhash
            verdict["blockheight"] = core.ask("getblockheader", blockhash).get("height")
    return verdict


def _sign_over_console(device, psbt_b64: str) -> str:
    """The same PSBT signed over the console (`sign`), confirmed as a user would; broadcast by nobody."""
    events, ack = device.ask(json.dumps({"cmd": "host", "request": "sign " + psbt_b64}), 120.0)
    if not ack or not ack.get("ok"):
        raise QrSignError(f"the device refused the sign request: {ack}")
    for _ in range(8):
        answers = [event for event in events if event.get("event") == "host"]
        if answers:
            if str(answers[-1].get("result", "")).startswith("error"):
                raise QrSignError(f"the console did not sign: {answers[-1]['result']}")
            return answers[-1]["result"]
        device.on_screen("Confirm")
        events, ack = device.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 120.0)
        if not ack or not ack.get("ok"):
            raise QrSignError(f"the confirmation over the console was refused: {ack}")
    raise QrSignError("eight taps of Confirm over the console, and sign is still waiting")


def _part_of(frame: str) -> str:
    """What part of its code a frame is, as the frame says itself."""
    for pattern, said in ((PART_TEXT_RE, "p{}of{}"), (BCUR_MULTI_RE, "{}OF{}"), (CRYPTO_RE, "{}-{}")):
        m = pattern.match(frame)
        if m:
            return said.format(m.group(1), m.group(2))
    return "the whole code"


def _shot(picture: Path | None) -> str:
    return picture.name if picture else ""


def _wallet_code(frame: str, out_dir: Path, beside: str, fmt: str, at: int) -> str:
    """The wallet's code drawn with `qrencode`, named with the number of the picture of the device
    it goes with; empty when it could not be drawn."""
    picture = out_dir / f"{beside[:2]}-wallet-{fmt}-code-{at:02d}.png"
    return picture.name if render_wallet_qr(frame, picture) else ""


def _checks_of_the_reads(rows: list[dict]) -> dict[str, bool]:
    return {
        "zbarimg_reads_the_code_of_the_answer": bool(rows) and all(row["zbarimg"] == "read" for row in rows),
        "zxing_cpp_reads_the_code_of_the_answer": bool(rows) and all(row["zxing_cpp"] == "read" for row in rows),
        "the_two_decoders_agree": bool(rows) and all(row["agreed"] for row in rows),
    }


def _said_of(decoder: dict) -> str:
    found = decoder.get("found") or []
    if len(found) == 1:
        return "read"
    return decoder.get("error") or ("not one code" if found else "nothing")


def _one_form(
    device,
    core,
    legacy: LegacyQr,
    fmt: str,
    out_dir: Path,
    files: Path,
    form: dict,
    fingerprint: str,
    xpub: str,
    *,
    frame_interval_s: float,
    poll_interval_s: float,
    max_codes: int,
    max_dumps: int,
    console: bool,
    ocr: bool,
    codes: bool,
    via: str,
    source: scanner_source.Source | None,
    sleep,
) -> dict[str, bool]:
    checks: dict[str, bool] = {}
    if via not in ("console", "scanner"):
        raise QrSignError(f"{fmt}: no road {via!r} for the codes: console or scanner")
    if via == "scanner" and source is None:
        raise QrSignError(f"{fmt}: the codes go to the source of the loopback, and the device was not started with "
                          f"{scanner_source.FLAG}=<host>:<port>")
    form["via"] = via
    form["funded"] = core.fund(fingerprint, xpub)
    psbt_b64 = core.psbt()
    psbt_bytes = base64.b64decode(psbt_b64)
    asked = _describe_psbt(core, psbt_b64)
    form["unsigned_psbt_bytes"] = len(psbt_bytes)
    form["unsigned_psbt_sha256"] = hashlib.sha256(psbt_bytes).hexdigest()
    form["outputs"] = asked["outputs"]
    (files / f"{fmt}-unsigned.psbt").write_bytes(psbt_bytes)

    # what the device counted of its scanner before this form, on the road of the source: the
    # device is the same from one form to the next, and goes on counting
    read_before = {}
    if via == "scanner":
        read_before = (device.control("!status").get("scanner") or {}).get("frames") or {}

    # the scan opens from the main menu
    scan = device.command(json.dumps({"cmd": "click", "text": "Scan QR code"}))
    opened = _shot(device.picture(f"qr-{fmt}-scan-open"))
    form["the_scan_opens"] = {"screen": scan, "picture": opened}
    checks["the_scan_opens_from_the_menu"] = (
        scan.get("template") == "progress" and scan.get("title") == "Scanning..."
    )

    # the wallet shows its codes one at a time; the device reads them through the camera host
    shown: list[dict] = []
    shown_text: list[str] = []
    read: list[dict] = []
    frames: list[str] = []
    scanner_says: list[dict] = []
    to_a_host = 0
    screen = scan
    review_shot: Path | None = None
    for at, frame in enumerate(legacy.iter_frames(psbt_bytes, fmt)):
        if at >= max_codes:
            raise QrSignError(f"{fmt}: the device still scans after {max_codes} codes")
        if at and frame_interval_s > 0:
            sleep(frame_interval_s)
        frames.append(frame)
        if via == "console":
            events, ack = device.ask(json.dumps({"cmd": "qr", "frame": frame}), 120.0)
        else:
            events, ack = scanner_source.said_of(device, source, frame, 120.0)
            scanner_says.append(events[0] if events else {})
        if not ack or not ack.get("ok"):
            raise QrSignError(f"{fmt}: the device refused code {at + 1}: {ack}")
        to_a_host += sum(1 for event in events if event.get("event") == "host")
        told = [event for event in events if event.get("event") == "screen"]
        if told:
            screen = told[-1]
        if screen.get("template") == "progress":
            picture = _shot(device.picture(f"qr-{fmt}-code-{at + 1:02d}"))
            read.append({"frame": frame, "screen": screen, "picture": picture})
        else:
            picture = _shot(device.picture(f"qr-{fmt}-review"))
            review_shot = out_dir / picture if picture else None
            form["the_review"] = {"screen": screen, "picture": picture}
            break
        if codes:
            code = _wallet_code(frame, out_dir, picture, fmt, at + 1)
            if code:
                shown.append({"screen": screen, "picture": code})
                shown_text.append(frame)
    else:
        raise QrSignError(f"{fmt}: the {len(frames)} codes of the wallet were read, and the scan is not over")

    if codes and review_shot is not None:
        code = _wallet_code(frame, out_dir, form["the_review"]["picture"], fmt, len(frames))
        if code:
            shown.append({"screen": screen, "picture": code})
            shown_text.append(frame)
    (files / f"{fmt}-wallet-frames.txt").write_text("\n".join(frames) + "\n", encoding="utf-8")
    form["codes"] = len(frames)
    form["the_wallet_shows"] = shown
    form["the_device_reads"] = read
    if via == "scanner":
        # the device said of each code its scanner read, and counted them: nothing of the codes
        # went over the console, so what reached the session came by the source
        form["the_scanner_says"] = scanner_says
        first = scanner_says[0].get("frame") if scanner_says else None
        checks["the_device_says_of_each_code_it_reads"] = (
            first is not None
            and [said.get("frame") for said in scanner_says] == list(range(first, first + len(scanner_says)))
            and all(
                said.get("event") == "scanner" and said.get("bytes") == len(frame.encode("utf-8"))
                for said, frame in zip(scanner_says, frames)
            )
        )
        counted = (device.control("!status").get("scanner") or {}).get("frames") or {}
        form["the_scanner_at_the_end"] = counted
        checks["the_device_counts_the_codes_it_read"] = (
            counted.get("read") == read_before.get("read", 0) + len(frames)
            and counted.get("handed") == read_before.get("handed", 0) + len(frames)
            and counted.get("too_long") == 0
            and counted.get("unreadable") == 0
        )
    again = FrameAssembler(fmt, legacy=legacy)
    for code in frames:
        again.feed(code)
    checks["the_codes_shown_are_the_psbt_core_made"] = again.complete and again.result_bytes == psbt_bytes
    if shown:
        read_back = [decode_panel(out_dir / code["picture"]) for code in shown]
        checks["the_two_decoders_read_the_wallet_s_codes"] = all(
            found["agree"] == "agree" and found["text"] == text
            for found, text in zip(read_back, shown_text)
        )

    # the pages before the review, if the device has any
    prompts: list[dict] = []
    for step in range(4):
        if screen.get("template") != "prompt":
            break
        prompts.append({"screen": screen, "picture": _shot(device.picture(f"qr-{fmt}-prompt-{step + 1}"))})
        screen = device.command(json.dumps({"cmd": "click", "text": "Confirm"}))
    if prompts:
        form["prompts"] = prompts

    # the review, as the console tells it and as the pixels read
    buttons = [button.get("text") for button in screen.get("buttons") or []]
    checks["the_code_opens_the_review_with_cancel_and_confirm"] = (
        screen.get("template") == "transaction"
        and screen.get("popup") is False
        and buttons == ["Cancel", "Confirm"]
        and str(screen.get("title") or "").startswith("Inputs:")
        and (not asked["inputs"] or asked["inputs"][0] in str(screen.get("title") or ""))
    )
    if ocr and review_shot is not None:
        seen = read_review_panel(review_shot, [output["address"] for output in asked["outputs"]])
        form["the_review_read_from_the_pixels"] = seen
        checks["the_review_shows_the_amounts_of_the_outputs"] = (
            bool(seen["amounts"]) and sorted(seen["amounts"]) == sorted(output["amount"] for output in asked["outputs"])
        )
        checks["the_review_shows_the_addresses_of_the_outputs"] = bool(seen["address_matches"]) and all(
            match["matched"] for match in seen["address_matches"]
        )

    # the confirmation: the answer is a code on the panel, and goes to no console
    device.on_screen("Confirm")
    events, ack = device.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 120.0)
    if not ack or not ack.get("ok"):
        raise QrSignError(f"{fmt}: the confirmation was refused: {ack}")
    to_a_host += sum(1 for event in events if event.get("event") == "host")
    told = [event for event in events if event.get("event") == "screen"]
    if not told:
        raise QrSignError(f"{fmt}: no screen after the confirmation: {ack}")
    signed_screen = told[-1]
    checks["the_signed_transaction_is_shown_as_a_code"] = (
        signed_screen.get("template") == "qr_alert" and signed_screen.get("title") == "Transaction is signed!"
    )

    # the wallet reads the panel, a dump after another, until the code is whole
    assembler = FrameAssembler(fmt, legacy=legacy)
    wallet_reads: list[dict] = []
    form["the_wallet_reads"] = wallet_reads
    opened_at = time.monotonic()
    previous: str | None = None
    same = 0
    unreadable = 0
    texts: list[str] = []
    for at in range(max_dumps):
        if at:
            sleep(poll_interval_s)
        picture = device.picture(f"qr-{fmt}-signed-{at + 1:02d}")
        if picture is None:
            raise QrSignError(f"{fmt}: the framebuffer could not be read at dump {at + 1}")
        decoded = decode_panel(picture)
        row = {
            "screen": signed_screen,
            "picture": picture.name,
            "after_ms": round((time.monotonic() - opened_at) * 1000),
            "zbarimg": _said_of(decoded["zbar"]),
            "zxing_cpp": _said_of(decoded["zxing"]),
            "agreed": decoded["agree"] == "agree" and decoded["text"] is not None,
            "part": _part_of(decoded["text"]) if decoded["text"] else "",
            "version": decoded["version"],
            "ec_level": decoded["ec_level"],
        }
        wallet_reads.append(row)
        texts.append(decoded["text"] or "")
        if decoded["text"] is None:
            unreadable += 1
            if unreadable >= STALE_DUMPS and unreadable == at + 1:
                raise QrSignError(f"{fmt}: the panel shows no code the two decoders read: {row}")
            continue
        same = same + 1 if decoded["text"] == previous else 0
        previous = decoded["text"]
        if assembler.feed(decoded["text"]):
            break
        if same + 1 >= STALE_DUMPS:
            raise QrSignError(
                f"{fmt}: the panel shows the same code ({row['part']}) at {STALE_DUMPS} dumps in a row: "
                "the panel did not advance to the next part of the animated code"
            )
    else:
        raise QrSignError(f"{fmt}: the code of the answer is not whole after {max_dumps} dumps")

    checks.update(_checks_of_the_reads(wallet_reads))
    checks["the_wallet_assembles_the_signed_psbt"] = assembler.complete
    signed_bytes = assembler.result_bytes
    signed_b64 = assembler.result_base64
    form["signed_psbt_bytes"] = len(signed_bytes)
    form["signed_psbt_sha256"] = hashlib.sha256(signed_bytes).hexdigest()
    (files / f"{fmt}-signed-from-screen.psbt").write_bytes(signed_bytes)
    (files / f"{fmt}-screen-frames.txt").write_text("\n".join(texts) + "\n", encoding="utf-8")
    checks["the_signed_transaction_is_the_one_that_was_sent"] = (
        core.ask("decodepsbt", signed_b64).get("tx", {}).get("txid") == asked["txid"]
    )

    closed = device.command(json.dumps({"cmd": "click", "text": "Close"}))
    checks["close_returns_to_the_main_menu"] = "Scan QR code" in [
        button.get("text") for button in closed.get("buttons") or []
    ]
    checks["the_answer_goes_to_the_camera_not_to_the_console"] = to_a_host == 0

    if console:
        over_the_console = _sign_over_console(device, psbt_b64)
        console_bytes = base64.b64decode(over_the_console)
        (files / f"{fmt}-signed-from-console.psbt").write_bytes(console_bytes)
        form["signed_over_the_console_sha256"] = hashlib.sha256(console_bytes).hexdigest()
        checks["the_same_bytes_as_over_the_console"] = console_bytes == signed_bytes

    judged = _judge_with_height(core, signed_b64)
    form["judged"] = judged
    checks["core_finalizes_it"] = judged.get("complete") is True
    checks["core_takes_it_to_its_mempool"] = judged.get("mempool") is True
    checks["core_mines_it"] = judged.get("confirmations", 0) >= 1 and judged.get("blockheight") is not None
    return checks


def run_form(
    device,
    core,
    legacy: LegacyQr,
    fmt: str,
    out_dir: Path,
    fingerprint: str,
    xpub: str,
    *,
    frame_interval_s: float = RATE_MS / 1000,
    poll_interval_s: float = POLL_S,
    max_codes: int = 120,
    max_dumps: int = 40,
    console: bool = False,
    ocr: bool = True,
    codes: bool = True,
    via: str = "console",
    source: scanner_source.Source | None = None,
    sleep=time.sleep,
) -> dict:
    """One signature by the camera, in form `fmt`. The record says what was shown, read and
    judged, and where the journey stopped when it did. `via` is the road the codes take to the
    device: `console`, the `qr` line; or `scanner`, the source of the loopback (`source`)."""
    began = time.monotonic()
    files = out_dir / "qr-sign"
    files.mkdir(parents=True, exist_ok=True)
    form: dict = {"format": fmt, "decoder_lineage": DECODER_LINEAGE[fmt]}
    checks: dict[str, bool] = {}
    try:
        checks = _one_form(
            device,
            core,
            legacy,
            fmt,
            out_dir,
            files,
            form,
            fingerprint,
            xpub,
            frame_interval_s=frame_interval_s,
            poll_interval_s=poll_interval_s,
            max_codes=max_codes,
            max_dumps=max_dumps,
            console=console,
            ocr=ocr,
            codes=codes,
            via=via,
            source=source,
            sleep=sleep,
        )
    except Exception as error:  # it goes on record whatever the device did
        form["error"] = f"{type(error).__name__}: {error}"
        form["where"] = traceback.format_exc().strip().splitlines()[-1]
        if form.get("the_wallet_reads"):
            checks.update(_checks_of_the_reads(form["the_wallet_reads"]))
    form["checks"] = checks
    form["seconds"] = round(time.monotonic() - began, 3)
    form["ok"] = "error" not in form and bool(checks) and all(checks.values())
    return form


def run_journey(
    device,
    core,
    out_dir: Path,
    fingerprint: str,
    xpub: str,
    *,
    formats: tuple[str, ...] = FORMATS,
    legacy_root: Path = LEGACY_ROOT,
    via: str = "console",
    source: scanner_source.Source | None = None,
) -> dict:
    """The journey `qr-sign`: every form of the legacy, one after the other, each judged by Core.
    A form that stops ends the journey there; what was read is on record. The codes reach the
    device by the `qr` line of the console, or, with `via="scanner"` and a `source`
    (`scanner_source.Source`), by the source of the loopback, as the scanner brings them on the
    board."""
    began = time.monotonic()
    record: dict = {
        "name": "qr-sign",
        "via": via,
        "formats": list(formats),
        "checks": {},
        "forms": {},
    }
    if via not in ("console", "scanner"):
        record["error"] = f"no road {via!r} for the codes: console or scanner"
        return record
    if via == "scanner" and source is None:
        record["error"] = (f"the codes go to the source of the loopback, and the device was not started with "
                           f"{scanner_source.FLAG}=<host>:<port>")
        return record
    if core is None:
        record["error"] = "the signature by the camera is judged by Bitcoin Core: the journey needs it"
        return record
    try:
        legacy = LegacyQr(legacy_root)
    except (FileNotFoundError, ImportError, OSError) as error:
        record["error"] = f"the encoders of the legacy are not there to make the wallet's codes: {error}"
        return record

    for fmt in formats:
        form = run_form(
            device,
            core,
            legacy,
            fmt,
            out_dir,
            fingerprint,
            xpub,
            console=(fmt == "text"),
            via=via,
            source=source,
        )
        record["forms"][fmt] = {key: value for key, value in form.items() if key != "checks"}
        record["checks"].update({f"{fmt}: {name}": ok for name, ok in form["checks"].items()})
        if form.get("error"):
            record["error"] = f"{fmt}: {form['error']}"
            record["where"] = form.get("where", "")
            break

    record["seconds"] = round(time.monotonic() - began, 3)
    files = out_dir / "qr-sign"
    (files / "qr-sign.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return record
