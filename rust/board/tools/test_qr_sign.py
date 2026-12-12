#!/usr/bin/env python3
"""Independent tests for `qr_sign.py` (legacy QR encoder adapter, independent decoders,
panel dual-decoding, review OCR, and the host-side camera-signing driver).

    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python rust/board/tools/test_qr_sign.py

Nothing here calls Rust code from the port: the legacy encoder vectors are read from
`rust/qr-encode/tests/support/legacy_frames.rs` (captured directly from `specter-diy` at
`fa39eb7f9787` / `f469-disco` at `6388913bad68`), and panel decoding exercises `qrencode` +
`zbarimg` + `zxing-cpp` end to end.
"""

from __future__ import annotations

import base64
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))

import qr_sign  # noqa: E402

LEGACY_VECTORS_RS = ROOT / "rust" / "qr-encode" / "tests" / "support" / "legacy_frames.rs"
SAMPLE_REVIEW_PNG = (
    ROOT
    / "docs"
    / "research"
    / "experiments"
    / "2026-12-12-story-report"
    / "loopback-sd-host"
    / "02-sd-host-review.png"
)


def parse_legacy_vectors() -> dict:
    """Parse string and string-array constants directly from `legacy_frames.rs`."""
    src = LEGACY_VECTORS_RS.read_text(encoding="utf-8")
    out: dict = {}
    for m in re.finditer(r'pub const (\w+): &str = "([^"]+)";', src):
        out[m.group(1)] = m.group(2)
    for m in re.finditer(r"pub const (\w+): \[&str; \d+\] = \[(.*?)\];", src, re.S):
        out[m.group(1)] = re.findall(r'"([^"]+)"', m.group(2))
    return out


def legacy_available() -> bool:
    return (qr_sign.LEGACY_ROOT / "src" / "qrencoder.py").is_file()


class LegacyEncoderVectors(unittest.TestCase):
    """Legacy encoders under CPython match every vector in `legacy_frames.rs` byte-for-byte."""

    @classmethod
    def setUpClass(cls) -> None:
        if not legacy_available():
            raise unittest.SkipTest(f"legacy tree not found at {qr_sign.LEGACY_ROOT}")
        cls.legacy = qr_sign.LegacyQr()
        cls.vectors = parse_legacy_vectors()

    def test_single_code_text_and_bcur(self) -> None:
        text_raw = bytes.fromhex(self.vectors["TEXT_PSBT_HEX"])
        bcur_raw = bytes.fromhex(self.vectors["BCUR_PSBT_HEX"])
        self.assertEqual(self.legacy.encode_full(text_raw, "text"), self.vectors["TEXT"])
        self.assertEqual(self.legacy.encode_full(bcur_raw, "bcur"), self.vectors["BCUR"])

    def test_short_crypto_fountain_14_frames(self) -> None:
        raw = bytes.fromhex(self.vectors["CRYPTO_PSBT_HEX"])
        frames = self.legacy.encode(raw, "crypto", fountain_count=len(self.vectors["CRYPTO"]))
        self.assertEqual(frames, self.vectors["CRYPTO"])

    def test_long_psbt_all_three_forms(self) -> None:
        raw = bytes.fromhex(self.vectors["LONG_PSBT_HEX"])
        self.assertEqual(self.legacy.encode(raw, "text"), self.vectors["LONG_TEXT"])
        self.assertEqual(self.legacy.encode(raw, "bcur"), self.vectors["LONG_BCUR"])
        self.assertEqual(
            self.legacy.encode(raw, "crypto", fountain_count=len(self.vectors["LONG_CRYPTO"])),
            self.vectors["LONG_CRYPTO"],
        )

    def test_iter_frames_matches_encode(self) -> None:
        raw = bytes.fromhex(self.vectors["LONG_PSBT_HEX"])
        self.assertEqual(list(self.legacy.iter_frames(raw, "text")), self.vectors["LONG_TEXT"])
        self.assertEqual(list(self.legacy.iter_frames(raw, "bcur")), self.vectors["LONG_BCUR"])
        it = self.legacy.iter_frames(raw, "crypto")
        got = [next(it) for _ in range(len(self.vectors["LONG_CRYPTO"]))]
        self.assertEqual(got, self.vectors["LONG_CRYPTO"])


class IndependentDecoders(unittest.TestCase):
    """Other-lineage assemblers decode every form (single, multi-part, reordered, dropped fountain)."""

    @classmethod
    def setUpClass(cls) -> None:
        if not legacy_available():
            raise unittest.SkipTest(f"legacy tree not found at {qr_sign.LEGACY_ROOT}")
        cls.legacy = qr_sign.LegacyQr()
        cls.vectors = parse_legacy_vectors()

    def test_text_single_and_multipart_stdlib_only(self) -> None:
        short_raw = bytes.fromhex(self.vectors["TEXT_PSBT_HEX"])
        asm = qr_sign.FrameAssembler("text")
        self.assertEqual(asm.lineage, "python-stdlib-base64")
        self.assertTrue(asm.feed(self.vectors["TEXT"]))
        self.assertEqual(asm.result_bytes, short_raw)

        long_raw = bytes.fromhex(self.vectors["LONG_PSBT_HEX"])
        asm2 = qr_sign.FrameAssembler("text")
        # Feed out of order with a duplicate.
        order = [2, 0, 2, 3, 1]
        for pos, idx in enumerate(order):
            done = asm2.feed(self.vectors["LONG_TEXT"][idx])
            self.assertEqual(done, pos == len(order) - 1)
        self.assertEqual(asm2.result_bytes, long_raw)

    def test_bcur_single_and_multipart_legacy_decoder(self) -> None:
        short_raw = bytes.fromhex(self.vectors["BCUR_PSBT_HEX"])
        asm = qr_sign.FrameAssembler("bcur", legacy=self.legacy)
        self.assertEqual(asm.lineage, "legacy-bcur")
        self.assertTrue(asm.feed(self.vectors["BCUR"]))
        self.assertEqual(asm.result_bytes, short_raw)

        long_raw = bytes.fromhex(self.vectors["LONG_PSBT_HEX"])
        asm2 = qr_sign.FrameAssembler("bcur", legacy=self.legacy)
        for idx, frame in enumerate(reversed(self.vectors["LONG_BCUR"])):
            done = asm2.feed(frame)
            self.assertEqual(done, idx == len(self.vectors["LONG_BCUR"]) - 1)
        self.assertEqual(asm2.result_bytes, long_raw)

    def test_crypto_fountain_short_and_long_with_dropped_frame(self) -> None:
        short_raw = bytes.fromhex(self.vectors["CRYPTO_PSBT_HEX"])
        asm = qr_sign.FrameAssembler("crypto", legacy=self.legacy)
        self.assertEqual(asm.lineage, "legacy-microur")
        for frame in self.vectors["CRYPTO"]:
            if asm.feed(frame):
                break
        self.assertTrue(asm.complete)
        self.assertEqual(asm.result_bytes, short_raw)

        long_raw = bytes.fromhex(self.vectors["LONG_PSBT_HEX"])
        asm2 = qr_sign.FrameAssembler("crypto", legacy=self.legacy)
        # Drop frame index 1 (2-4) to exercise fountain recovery beyond sequential frames.
        for idx, frame in enumerate(self.vectors["LONG_CRYPTO"]):
            if idx == 1:
                continue
            if asm2.feed(frame):
                break
        self.assertTrue(asm2.complete)
        self.assertEqual(asm2.result_bytes, long_raw)

    def test_malformed_frames_are_refused(self) -> None:
        with self.assertRaises(qr_sign.QrSignError):
            qr_sign.decode_text_frames([base64.b64encode(b"not-a-psbt").decode()])
        with self.assertRaises(qr_sign.QrSignError):
            qr_sign.FrameAssembler("crypto", legacy=self.legacy).feed("UR:BYTES/NOTCRYPTO")
        with self.assertRaises(qr_sign.QrSignError):
            qr_sign.FrameAssembler("text").feed("")


class PanelDualDecodeAndOcr(unittest.TestCase):
    """Rendering QR frames via `qrencode` and decoding back from PNG with zbarimg + zxing-cpp."""

    @classmethod
    def setUpClass(cls) -> None:
        if not legacy_available():
            raise unittest.SkipTest(f"legacy tree not found at {qr_sign.LEGACY_ROOT}")
        if not shutil.which("qrencode") or not shutil.which("zbarimg"):
            raise unittest.SkipTest("qrencode and zbarimg are required")
        cls.legacy = qr_sign.LegacyQr()
        cls.vectors = parse_legacy_vectors()

    def test_roundtrip_qr_png_dual_decode_all_three_forms(self) -> None:
        with tempfile.TemporaryDirectory(prefix="specte-qr-png-") as td:
            root = Path(td)
            cases = [
                ("text", [self.vectors["TEXT"]], bytes.fromhex(self.vectors["TEXT_PSBT_HEX"])),
                ("bcur", [self.vectors["BCUR"]], bytes.fromhex(self.vectors["BCUR_PSBT_HEX"])),
                ("crypto", self.vectors["CRYPTO"][:2], bytes.fromhex(self.vectors["CRYPTO_PSBT_HEX"])),
            ]
            for fmt, frames, expected_raw in cases:
                asm = qr_sign.FrameAssembler(fmt, legacy=self.legacy)
                for i, frame in enumerate(frames):
                    png = root / f"{fmt}-{i}.png"
                    self.assertTrue(qr_sign.render_wallet_qr(frame, png))
                    decoded = qr_sign.decode_panel(png)
                    self.assertEqual(decoded["agree"], "agree", fmt)
                    self.assertEqual(decoded["text"], frame, fmt)
                    self.assertEqual(decoded["zbar_text"], frame, fmt)
                    self.assertEqual(decoded["zxing_text"], frame, fmt)
                    asm.feed(decoded["text"])
                self.assertTrue(asm.complete, fmt)
                self.assertEqual(asm.result_bytes, expected_raw, fmt)

    def test_review_panel_ocr_reads_sample_screen(self) -> None:
        if not SAMPLE_REVIEW_PNG.is_file() or not shutil.which("tesseract"):
            self.skipTest("sample review PNG or tesseract not available")
        res = qr_sign.read_review_panel(SAMPLE_REVIEW_PNG)
        self.assertEqual(sorted(res["amounts"]), ["0.10000000", "0.39999859"])
        self.assertEqual(len(res["blocks"]), 2)


class RunFormStateMachine(unittest.TestCase):
    """Exercise `run_form` end-to-end against a fake device + Core with real QR PNGs."""

    @classmethod
    def setUpClass(cls) -> None:
        if not legacy_available():
            raise unittest.SkipTest(f"legacy tree not found at {qr_sign.LEGACY_ROOT}")
        if not shutil.which("qrencode") or not shutil.which("zbarimg"):
            raise unittest.SkipTest("qrencode and zbarimg are required")
        cls.legacy = qr_sign.LegacyQr()
        cls.vectors = parse_legacy_vectors()

    def test_run_form_all_three_formats_with_fake_device(self) -> None:
        psbt_raw = bytes.fromhex(self.vectors["TEXT_PSBT_HEX"])
        psbt_b64 = base64.b64encode(psbt_raw).decode("ascii")
        signed_raw = bytes.fromhex(self.vectors["CRYPTO_PSBT_HEX"])
        signed_b64 = base64.b64encode(signed_raw).decode("ascii")

        class FakeCore:
            def __init__(self):
                self.height = 101

            def fund(self, fp, xpub):
                return {"wallet": "device1", "address": "bcrt1qtest", "btc": "0.50000000"}

            def psbt(self):
                return psbt_b64

            def ask(self, *args, wallet=None):
                cmd = args[0]
                if cmd == "decodepsbt":
                    return {
                        "inputs": [{"witness_utxo": {"amount": 0.5}}],
                        "tx": {
                            "vout": [
                                {"value": 0.39999859, "scriptPubKey": {"address": "bcrt1qout1"}},
                                {"value": 0.1, "scriptPubKey": {"address": "bcrt1qout2"}},
                            ]
                        },
                        "fee": 0.00000141,
                    }
                if cmd == "gettransaction":
                    return {"blockhash": "00" * 32, "confirmations": 1}
                if cmd == "getblockheader":
                    return {"height": self.height}
                raise AssertionError(f"unexpected ask: {args}")

            def judge(self, signed):
                assert signed == signed_b64
                self.height += 1
                return {"complete": True, "mempool": True, "txid": "aa" * 32, "confirmations": 1}

        class FakeDevice:
            def __init__(self, out: Path, fmt: str, legacy: qr_sign.LegacyQr):
                self.out = out
                self.fmt = fmt
                self.legacy = legacy
                self.seq = 1
                self.state = "menu"
                self.in_asm = qr_sign.FrameAssembler(fmt, legacy=legacy)
                self.out_frames = (
                    [legacy.encode_full(signed_raw, fmt)]
                    if fmt in ("text", "bcur") and legacy.encode_full(signed_raw, fmt)
                    else legacy.encode(signed_raw, fmt, fountain_count=6)
                )
                self.out_tick = 0
                self.pics = 0
                self.console_pending = False

            def _screen(self, template, title, buttons, popup=False):
                self.seq += 1
                return {
                    "event": "screen",
                    "seq": self.seq,
                    "screen": template,
                    "template": template,
                    "title": title,
                    "note": "",
                    "message": "",
                    "labels": [],
                    "buttons": [{"text": b, "value": None} for b in buttons],
                    "popup": popup,
                }

            def ask(self, line: str, timeout: float = 60.0):
                cmd = json.loads(line)
                kind = cmd["cmd"]
                if kind == "click":
                    text = cmd["text"]
                    if text == "Scan QR code":
                        self.state = "scan"
                        sc = self._screen("progress", "Scanning...", ["Cancel"])
                    elif text == "Confirm" and self.console_pending:
                        self.console_pending = False
                        self.state = "menu"
                        sc = self._screen("menu", "What do you want to do?", ["Scan QR code"])
                        return [sc, {"event": "host", "seq": self.seq, "result": signed_b64}], {"event": "ack", "cmd": "click", "ok": True}
                    elif text == "Confirm":
                        self.state = "signed"
                        self.out_tick = 0
                        sc = self._screen("qr_alert", "Transaction is signed!", ["Close"])
                    elif text == "Close":
                        self.state = "menu"
                        sc = self._screen("menu", "What do you want to do?", ["Scan QR code"])
                    else:
                        raise AssertionError(f"unexpected click {text}")
                    return [sc], {"event": "ack", "cmd": "click", "ok": True}
                if kind == "qr":
                    done = self.in_asm.feed(cmd["frame"])
                    if not done:
                        sc = self._screen("progress", "Scanning...", ["Cancel"])
                    else:
                        self.state = "review"
                        sc = self._screen("transaction", 'Inputs:\n0.50000000 tBTC\nfrom "Default"', ["Cancel", "Confirm"])
                    return [sc], {"event": "ack", "cmd": "qr", "ok": True}
                if kind == "screen":
                    if self.state == "signed":
                        self.out_tick += 1
                        sc = self._screen("qr_alert", "Transaction is signed!", ["Close"])
                    else:
                        sc = self._screen("menu", "What do you want to do?", ["Scan QR code"])
                    return [sc], {"event": "ack", "cmd": "screen", "ok": True}
                if kind == "host":
                    self.console_pending = True
                    sc = self._screen("transaction", 'Inputs:\n0.50000000 tBTC\nfrom "Default"', ["Cancel", "Confirm"], popup=True)
                    return [sc], {"event": "ack", "cmd": "host", "ok": True}
                raise AssertionError(f"unexpected cmd {cmd}")

            def command(self, line: str, timeout: float = 60.0):
                events, ack = self.ask(line, timeout)
                assert ack["ok"]
                return [e for e in events if e.get("event") == "screen"][-1]

            def picture(self, name: str) -> Path:
                self.pics += 1
                path = self.out / f"{self.pics:02d}-{name}.png"
                if self.state == "signed":
                    frame = self.out_frames[min(self.out_tick, len(self.out_frames) - 1)]
                    assert qr_sign.render_wallet_qr(frame, path)
                else:
                    # Simple valid PNG placeholder for non-QR steps in unit test
                    from PIL import Image
                    Image.new("RGB", (64, 64), (20, 20, 20)).save(path)
                return path

        with tempfile.TemporaryDirectory(prefix="specte-qr-fake-") as td:
            out = Path(td)
            core = FakeCore()
            for fmt in qr_sign.FORMATS:
                dev = FakeDevice(out, fmt, self.legacy)
                rec = qr_sign.run_form(
                    dev,
                    core,
                    self.legacy,
                    fmt,
                    out,
                    "73c5da0a",
                    "tpubtest",
                    frame_interval_s=0.0,
                    poll_interval_s=0.0,
                    compare_console=(fmt == "text"),
                    ocr_review=False,
                )
                self.assertTrue(rec["ok"], f"{fmt}: {rec['checks']}")
                self.assertEqual(rec["judged"]["blockheight"], core.height)
                if fmt == "text":
                    self.assertTrue(rec["checks"]["byte_for_byte_equal_to_console_sign"])


class JourneyRegistration(unittest.TestCase):
    """`qr-sign` is registered in `journey.py` and accepted by `--journey` / `--probe`."""

    def test_qr_sign_in_probes_registry(self) -> None:
        import journey

        self.assertIn("qr-sign", journey.PROBES)
        self.assertTrue(callable(journey.journey_qr_sign))


if __name__ == "__main__":
    unittest.main()
