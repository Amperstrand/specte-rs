#!/usr/bin/env python3
"""Host-side wallet encoder, camera feeder, and panel reader for QR PSBT signing (#294).

Plays the wallet side of an end-to-end camera signing journey against the device over its
console, in all three formats of the legacy firmware (`specter-diy`):

- `text`: base64 PSBT (`Base64QREncoder`, `p<m>of<n> <chunk>` parts or one raw base64 code)
- `bcur`: Legacy BC-UR (`LegacyBCUREncoder`, `UR:BYTES/<m>OF<n>/<hash>/<chunk>` or `UR:BYTES/<data>`)
- `crypto`: Crypto-psbt fountain (`CryptoPSBTEncoder`, `UR:CRYPTO-PSBT/<seq>-<seq_len>/<data>`)

Nothing here uses Rust code from the port to encode wallet frames or to decode the device's
panel:

- Wallet frames are generated verbatim by the legacy firmware's own encoder classes
  (`src/qrencoder.py`, `f469-disco/libs/common/bcur.py`, `f469-disco/libs/common/microur/`)
  run under CPython through a small MicroPython-stream adapter (`MpyStream`) and pure-CPython
  stream helpers. The legacy tree (`/root/src/specter-diy` or `SPECTER_LEGACY_ROOT`) is only
  read, never modified.
- Each framebuffer capture from the device is decoded from pixels by two independent QR
  decoders (`zbarimg` and `zxing-cpp`, via `qr_evidence.read_zbar` and `qr_evidence.read_zxing`),
  requiring both to read and agree.
- Multi-frame answers from `alert.tx_signed` are assembled without port code: Python stdlib
  (`base64`) for `text`, legacy `bcur.bcur_decode` for `bcur`, and legacy
  `microur.decoder.URDecoder` + `microur.util.cbor` for `crypto`.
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
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import qr_evidence  # noqa: E402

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
    """Read amounts and address blocks from a `TransactionScreen` framebuffer PNG via tesseract."""
    from PIL import Image
    import journey

    page = journey.read_page(picture)
    img = Image.open(picture)
    w, h = img.size
    unclipped_rows: list[str] = []
    with tempfile.TemporaryDirectory(prefix="specte-review-ocr-") as td:
        line_png = Path(td) / "line.png"
        for top, bottom in journey.text_lines(picture, (0.02, 0.94)):
            if top < h * 0.18 or bottom > h * 0.86:
                continue
            box = (int(w * 0.02), max(0, top - 4), int(w * 0.94), min(h, bottom + 4))
            img.crop(box).resize(((box[2] - box[0]) * 3, (box[3] - box[1]) * 3), Image.LANCZOS).save(line_png)
            unclipped_rows.append(journey.tesseract(line_png, "--psm", "7"))

    blocks: list[dict] = []
    i = 0
    while i < len(unclipped_rows):
        m = AMOUNT_LINE_RE.search(unclipped_rows[i])
        if m:
            amount = f"{m.group(1) or '0'}.{m.group(2)}"
            addr_lines: list[str] = []
            j = i + 1
            while j < len(unclipped_rows):
                row = unclipped_rows[j]
                if AMOUNT_LINE_RE.search(row) or "fee" in row.lower() or "satoshi" in row.lower():
                    break
                addr_lines.append(row)
                j += 1
            blocks.append({"amount": amount, "address_ocr": " ".join(addr_lines)})
            i = j
        else:
            i += 1

    address_matches: list[dict] = []
    if expected_addresses:
        for addr in expected_addresses:
            best = max(
                (_ocr_similarity(b["address_ocr"], addr) for b in blocks),
                default=0.0,
            )
            address_matches.append({"address": addr, "similarity": round(best, 3), "matched": best >= 0.65})

    return {
        "rows": unclipped_rows,
        "amounts": [amt for _, amt in page["amounts"]],
        "blocks": blocks,
        "address_matches": address_matches,
    }


def _describe_psbt(core, psbt_b64: str) -> dict:
    """Extract input/output amounts and recipient addresses from Bitcoin Core's `decodepsbt`."""
    decoded = core.ask("decodepsbt", psbt_b64)
    in_amounts = [
        f"{inp['witness_utxo']['amount']:.8f}"
        for inp in decoded.get("inputs", [])
        if "witness_utxo" in inp
    ]
    outputs = []
    for vout in decoded.get("tx", {}).get("vout", []):
        outputs.append({
            "amount": f"{vout['value']:.8f}",
            "address": vout.get("scriptPubKey", {}).get("address", ""),
        })
    return {
        "input_amounts": in_amounts,
        "outputs": outputs,
        "fee": f"{decoded.get('fee', 0):.8f}" if "fee" in decoded else None,
    }


def _judge_with_height(core, signed_b64: str) -> dict:
    """Finalize, test mempool acceptance, broadcast, mine, and record block height + hash."""
    verdict = core.judge(signed_b64)
    if verdict.get("complete") and verdict.get("txid"):
        tx_info = core.ask("gettransaction", verdict["txid"], wallet="miner")
        blockhash = tx_info.get("blockhash")
        if blockhash:
            header = core.ask("getblockheader", blockhash)
            verdict["blockhash"] = blockhash
            verdict["blockheight"] = header.get("height")
    return verdict


def _sign_over_console(device, psbt_b64: str) -> str:
    """Sign the same PSBT over the USB console host command without broadcasting."""
    events, _ = device.ask(json.dumps({"cmd": "host", "request": "sign " + psbt_b64}), 120.0)
    taps = 0
    while not any(event.get("event") == "host" for event in events):
        if taps >= 8:
            raise QrSignError("eight taps of Confirm over console, and sign is still waiting")
        events, _ = device.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 120.0)
        taps += 1
    signed = [event for event in events if event.get("event") == "host"][-1]["result"]
    if signed.startswith("error"):
        raise QrSignError(f"console sign refused: {signed}")
    return signed


def run_form(
    device,
    core,
    legacy: LegacyQr,
    fmt: str,
    out_dir: Path,
    fingerprint: str,
    xpub: str,
    *,
    frame_interval_s: float = 0.5,
    poll_interval_s: float = 0.55,
    max_in_frames: int = 120,
    max_out_frames: int = 40,
    compare_console: bool = False,
    render_wallet_pictures: bool = True,
    ocr_review: bool = True,
    sleep=time.sleep,
) -> dict:
    """Drive one end-to-end camera signing journey in format `fmt` (`text`, `bcur`, or `crypto`).

    Every device screen capture is paired with its exact `screen` console event dict (`screen` +
    `screen_picture`) so `story_report.py` places every frame on its exact console step.
    """
    began = time.monotonic()
    checks: dict[str, bool] = {}
    record: dict = {
        "format": fmt,
        "decoder_lineage": DECODER_LINEAGE[fmt],
        "checks": checks,
    }

    funded = core.fund(fingerprint, xpub)
    psbt_b64 = core.psbt()
    psbt_bytes = base64.b64decode(psbt_b64)
    psbt_info = _describe_psbt(core, psbt_b64)
    record["funded"] = funded
    record["unsigned_psbt_bytes"] = len(psbt_bytes)
    record["unsigned_psbt_sha256"] = hashlib.sha256(psbt_bytes).hexdigest()
    record["psbt_info"] = psbt_info

    wallet_dir = out_dir / f"wallet-{fmt}"
    wallet_dir.mkdir(parents=True, exist_ok=True)
    (wallet_dir / "unsigned.psbt.b64").write_text(psbt_b64 + "\n", encoding="utf-8")
    (wallet_dir / "unsigned.psbt").write_bytes(psbt_bytes)

    # 1. Open camera scan from main menu.
    scan_open = device.command(json.dumps({"cmd": "click", "text": "Scan QR code"}))
    scan_open_pic = device.picture(f"qr-{fmt}-scan-open")
    record["scan_open"] = {
        "screen": scan_open,
        "screen_picture": scan_open_pic.name if scan_open_pic else "",
    }
    checks["scan_screen_opened"] = (
        scan_open.get("template") == "progress"
        and scan_open.get("title") == "Scanning..."
    )

    # 2. Wallet generates frames with the legacy encoder and feeds them at ~500 ms cadence.
    frames_in: list[str] = []
    wallet_pictures: list[str] = []
    scan_progress_capture: dict | None = None
    review_events: list[dict] = []
    host_events_seen = 0
    last_screen = scan_open

    for idx, frame in enumerate(legacy.iter_frames(psbt_bytes, fmt, part_len=PART_LEN)):
        if idx >= max_in_frames:
            raise QrSignError(f"{fmt}: device still scanning after {max_in_frames} wallet frames")
        if idx > 0 and frame_interval_s > 0:
            sleep(frame_interval_s)
        frames_in.append(frame)
        (wallet_dir / f"frame-in-{idx + 1:02d}.txt").write_text(frame + "\n", encoding="utf-8")
        if render_wallet_pictures:
            pic_path = wallet_dir / f"frame-in-{idx + 1:02d}.png"
            if render_wallet_qr(frame, pic_path):
                wallet_pictures.append(str(pic_path.relative_to(out_dir)))

        events, ack = device.ask(json.dumps({"cmd": "qr", "frame": frame}), 120.0)
        if ack is None or not ack.get("ok"):
            raise QrSignError(f"{fmt}: qr frame {idx + 1} was refused: {ack}")
        host_events_seen += sum(1 for ev in events if ev.get("event") == "host")
        screens = [ev for ev in events if ev.get("event") == "screen"]
        if screens:
            last_screen = screens[-1]
        if last_screen.get("template") == "progress":
            if scan_progress_capture is None:
                prog_pic = device.picture(f"qr-{fmt}-scan-progress")
                scan_progress_capture = {
                    "frame_index": idx + 1,
                    "screen": last_screen,
                    "screen_picture": prog_pic.name if prog_pic else "",
                }
        else:
            review_events = screens
            break

    (wallet_dir / "frames-in.json").write_text(json.dumps(frames_in, indent=2) + "\n", encoding="utf-8")
    # Independent check that every fed frame is byte-identical to a fresh legacy encoder run.
    expected_in = legacy.encode(psbt_bytes, fmt, part_len=PART_LEN, fountain_count=len(frames_in))
    checks["wallet_frames_exact_legacy_encoder"] = frames_in == expected_in and len(frames_in) > 0
    record["frames_in_count"] = len(frames_in)
    record["frames_in"] = frames_in
    record["wallet_pictures"] = wallet_pictures
    if scan_progress_capture is not None:
        record["scan_progress"] = scan_progress_capture

    # 3. Walk any pre-review prompts (if present) and verify TransactionScreen review.
    prompts_passed: list[dict] = []
    screen = last_screen
    for step in range(4):
        if screen.get("template") != "prompt":
            break
        prompt_pic = device.picture(f"qr-{fmt}-prompt-{step + 1}")
        prompts_passed.append({
            "screen": screen,
            "screen_picture": prompt_pic.name if prompt_pic else "",
        })
        events, ack = device.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 120.0)
        if ack is None or not ack.get("ok"):
            raise QrSignError(f"{fmt}: prompt Confirm refused: {ack}")
        host_events_seen += sum(1 for ev in events if ev.get("event") == "host")
        screens = [ev for ev in events if ev.get("event") == "screen"]
        if screens:
            screen = screens[-1]

    if prompts_passed:
        record["prompts"] = prompts_passed

    review_pic = device.picture(f"qr-{fmt}-review")
    record["review"] = {
        "screen": screen,
        "screen_picture": review_pic.name if review_pic else "",
    }
    expected_input = psbt_info["input_amounts"][0] if psbt_info["input_amounts"] else ""
    expected_out_amounts = sorted(o["amount"] for o in psbt_info["outputs"])
    expected_out_addrs = [o["address"] for o in psbt_info["outputs"] if o["address"]]
    review_buttons = [b.get("text") for b in (screen.get("buttons") or [])]

    checks["review_screen_is_transaction"] = (
        screen.get("template") == "transaction"
        and screen.get("popup") is False
        and review_buttons == ["Cancel", "Confirm"]
        and (not expected_input or expected_input in str(screen.get("title", "")))
    )

    if ocr_review and review_pic is not None:
        review_ocr = read_review_panel(review_pic, expected_out_addrs)
        record["review_ocr"] = review_ocr
        checks["review_amounts_on_panel"] = sorted(review_ocr["amounts"]) == expected_out_amounts
        checks["review_addresses_on_panel"] = bool(review_ocr["address_matches"]) and all(
            m["matched"] for m in review_ocr["address_matches"]
        )

    # 4. User taps Confirm -> alert.tx_signed with signed PSBT QR code (no host event).
    events, ack = device.ask(json.dumps({"cmd": "click", "text": "Confirm"}), 120.0)
    if ack is None or not ack.get("ok"):
        raise QrSignError(f"{fmt}: review Confirm refused: {ack}")
    host_events_seen += sum(1 for ev in events if ev.get("event") == "host")
    screens = [ev for ev in events if ev.get("event") == "screen"]
    signed_screen = screens[-1] if screens else {}

    checks["no_host_event_on_camera_path"] = host_events_seen == 0
    checks["signed_alert_shown"] = (
        signed_screen.get("template") == "qr_alert"
        and signed_screen.get("title") == "Transaction is signed!"
    )

    # 5. Read signed PSBT QR frames from the device framebuffer (!fb), stepping time >= 550 ms.
    assembler = FrameAssembler(fmt, legacy=legacy)
    frames_out: list[dict] = []
    all_zbar_ok = True
    all_zxing_ok = True
    all_decoders_agree = True

    cur_screen = signed_screen
    for out_idx in range(max_out_frames):
        if out_idx > 0:
            if poll_interval_s > 0:
                sleep(poll_interval_s)
            cur_screen = device.command(json.dumps({"cmd": "screen"}))
        pic = device.picture(f"qr-{fmt}-signed-{out_idx + 1:02d}")
        if pic is None:
            raise QrSignError(f"{fmt}: framebuffer could not be read on signed frame {out_idx + 1}")
        decoded = decode_panel(pic)
        frame_rec = {
            "index": out_idx + 1,
            "screen": cur_screen,
            "screen_picture": pic.name,
            "agree": decoded["agree"],
            "text": decoded["text"],
            "zbar_text": decoded["zbar_text"],
            "zxing_text": decoded["zxing_text"],
            "zbar_version": decoded["zbar_version"],
            "zxing_version": decoded["zxing_version"],
            "version": decoded["version"],
            "ec_level": decoded["ec_level"],
        }
        frames_out.append(frame_rec)
        all_zbar_ok = all_zbar_ok and (decoded["zbar_text"] is not None)
        all_zxing_ok = all_zxing_ok and (decoded["zxing_text"] is not None)
        all_decoders_agree = all_decoders_agree and (decoded["agree"] == "agree" and decoded["text"] is not None)
        if decoded["text"] is None:
            raise QrSignError(
                f"{fmt}: panel frame {out_idx + 1} ({pic.name}) not decoded with agreement: "
                f"agree={decoded['agree']} zbar={decoded['zbar_text']!r} zxing={decoded['zxing_text']!r}"
            )
        if assembler.feed(decoded["text"]):
            break

    record["frames_out_count"] = len(frames_out)
    record["frames_out_unique"] = len(assembler.unique_frames)
    record["frames_out"] = frames_out
    checks["screen_read_by_zbarimg"] = all_zbar_ok and len(frames_out) > 0
    checks["screen_read_by_zxing_cpp"] = all_zxing_ok and len(frames_out) > 0
    checks["both_decoders_agree"] = all_decoders_agree and len(frames_out) > 0
    checks["signed_psbt_assembled"] = assembler.complete
    if not assembler.complete:
        raise QrSignError(f"{fmt}: signed PSBT not assembled after {len(frames_out)} screen frames")

    signed_bytes = assembler.result_bytes
    signed_b64 = assembler.result_base64
    (wallet_dir / "signed-from-screen.psbt").write_bytes(signed_bytes)
    (wallet_dir / "signed-from-screen.psbt.b64").write_text(signed_b64 + "\n", encoding="utf-8")
    (wallet_dir / "frames-out.json").write_text(
        json.dumps([f["text"] for f in frames_out], indent=2) + "\n",
        encoding="utf-8",
    )
    record["signed_psbt_bytes"] = len(signed_bytes)
    record["signed_psbt_sha256"] = hashlib.sha256(signed_bytes).hexdigest()

    # 6. Close alert.tx_signed and return to main menu.
    closed = device.command(json.dumps({"cmd": "click", "text": "Close"}))
    record["closed_title"] = closed.get("title")
    checks["returned_to_main_menu"] = closed.get("template") == "menu" and any(
        b.get("text") == "Scan QR code" for b in (closed.get("buttons") or [])
    )

    # 7. Optional byte-for-byte check against `sign` over the console (RFC 6979 deterministic).
    if compare_console:
        console_signed_b64 = _sign_over_console(device, psbt_b64)
        console_signed_bytes = base64.b64decode(console_signed_b64)
        (wallet_dir / "signed-from-console.psbt").write_bytes(console_signed_bytes)
        (wallet_dir / "signed-from-console.psbt.b64").write_text(console_signed_b64 + "\n", encoding="utf-8")
        record["console_signed_bytes"] = len(console_signed_bytes)
        record["console_signed_sha256"] = hashlib.sha256(console_signed_bytes).hexdigest()
        checks["byte_for_byte_equal_to_console_sign"] = (
            signed_bytes == console_signed_bytes and signed_b64 == console_signed_b64
        )

    # 8. Bitcoin Core finalizes, tests mempool acceptance, broadcasts, and mines the transaction.
    judged = _judge_with_height(core, signed_b64)
    record["judged"] = judged
    checks["core_finalized"] = bool(judged.get("complete"))
    checks["core_mempool"] = bool(judged.get("mempool"))
    checks["core_mined"] = int(judged.get("confirmations", 0)) >= 1
    record["seconds"] = round(time.monotonic() - began, 3)
    record["ok"] = all(checks.values())
    return record


def run_journey(
    device,
    core,
    out_dir: Path,
    fingerprint: str,
    xpub: str,
    *,
    formats: tuple[str, ...] = FORMATS,
    legacy_root: Path = LEGACY_ROOT,
    frame_interval_s: float = 0.5,
    poll_interval_s: float = 0.55,
) -> dict:
    """Run the `qr-sign` journey across `formats` and return a `journey.py` record."""
    began = time.monotonic()
    record: dict = {
        "name": "qr-sign",
        "formats": list(formats),
        "checks": {},
        "forms": {},
    }
    if core is None:
        record["error"] = "QR signing is judged by Bitcoin Core: the journey needs it (omit --no-core)"
        return record
    try:
        legacy = LegacyQr(legacy_root)
    except (FileNotFoundError, ImportError, OSError) as error:
        record["error"] = f"legacy QR encoders are unavailable: {error}"
        return record

    for fmt in formats:
        form_rec = run_form(
            device,
            core,
            legacy,
            fmt,
            out_dir,
            fingerprint,
            xpub,
            frame_interval_s=frame_interval_s,
            poll_interval_s=poll_interval_s,
            compare_console=(fmt == "text"),
        )
        record["forms"][fmt] = form_rec
        for key, value in form_rec["checks"].items():
            record["checks"][f"{fmt}_{key}"] = value

    record["seconds"] = round(time.monotonic() - began, 3)
    (out_dir / "result.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record
