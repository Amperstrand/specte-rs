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
    """Rendering QR frames via `qrencode` and decoding back from PNG with zbarimg + zxing-cpp,
    and the outputs of a review read from the pixels of a screen."""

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
    """`run_form` end to end against a device of no port: the screens of the journey, with a
    panel that advances on its own clock (no `screen` command asked), and a stale panel that
    ends the journey."""

    SIGNED_HEX = "CRYPTO_PSBT_HEX"

    @classmethod
    def setUpClass(cls) -> None:
        if not legacy_available():
            raise unittest.SkipTest(f"legacy tree not found at {qr_sign.LEGACY_ROOT}")
        if not shutil.which("qrencode") or not shutil.which("zbarimg"):
            raise unittest.SkipTest("qrencode and zbarimg are required")
        cls.legacy = qr_sign.LegacyQr()
        cls.vectors = parse_legacy_vectors()

    def fake(self, out: Path, fmt: str, autoredraw: bool = True):
        legacy = self.legacy
        vectors = self.vectors
        signed_raw = bytes.fromhex(self.vectors[self.SIGNED_HEX])
        whole = legacy.encode_full(signed_raw, fmt)
        state = {"ticks": 0}

        class FakeDevice:
            def __init__(self):
                self.seq = 0
                self.pictures = 0
                self.state = "menu"
                self.screen: dict = {}
                self.in_asm = qr_sign.FrameAssembler(fmt, legacy=legacy)
                self.out_frames = [whole] if whole else legacy.encode(signed_raw, fmt, fountain_count=64)
                self.shown = 0
                self.screen_cmds = 0

            def advance_clock(self, _seconds: float) -> None:
                state["ticks"] += 1
                if autoredraw and self.state == "signed":
                    self.shown += 1

            def _screen(self, template, title, buttons, popup=False, message=""):
                self.seq += 1
                self.screen = {
                    "event": "screen",
                    "seq": self.seq,
                    "screen": template,
                    "template": template,
                    "title": title,
                    "note": "",
                    "message": message,
                    "labels": [],
                    "buttons": [{"text": b, "value": None} for b in buttons],
                    "popup": popup,
                }
                return self.screen

            def ask(self, line: str, timeout: float = 60.0):
                cmd = json.loads(line)
                state["ticks"] += 1
                kind = cmd["cmd"]
                ack = {"event": "ack", "cmd": kind, "ok": True}
                if kind == "click":
                    text = cmd["text"]
                    if text == "Scan QR code":
                        self.state = "scan"
                        sc = self._screen("progress", "Scanning...", ["Cancel"], popup=True)
                    elif text == "Confirm" and self.state == "review":
                        self.state = "signed"
                        self.shown = 0
                        sc = self._screen("qr_alert", "Transaction is signed!", ["Close"])
                    elif text == "Confirm" and self.state == "console":
                        self.state = "menu"
                        sc = self._screen("menu", "What do you want to do?", ["Scan QR code"])
                        return [sc, {"event": "host", "seq": self.seq, "result": self.console_answer}], ack
                    elif text == "Close":
                        self.state = "menu"
                        sc = self._screen("menu", "What do you want to do?", ["Scan QR code"])
                    else:
                        raise AssertionError(f"unexpected tap {text}")
                    return [sc], ack
                if kind == "qr":
                    done = self.in_asm.feed(cmd["frame"])
                    if done:
                        self.state = "review"
                        sc = self._screen("transaction", 'Inputs:\n0.50000000 tBTC\nfrom "Default"', ["Cancel", "Confirm"])
                    else:
                        sc = self._screen("progress", "Scanning...", ["Cancel"], popup=True)
                    return [sc], ack
                if kind == "screen":
                    self.screen_cmds += 1
                    raise AssertionError("qr_sign must not ask {\"cmd\":\"screen\"} between dumps")
                if kind == "host":
                    self.state = "console"
                    sc = self._screen("transaction", 'Inputs:\n0.50000000 tBTC\nfrom "Default"', ["Cancel", "Confirm"], popup=True)
                    return [sc], ack
                raise AssertionError(f"unexpected line {line[:60]}")

            def command(self, line: str, timeout: float = 60.0) -> dict:
                sent = json.loads(line)
                if sent.get("cmd") == "click":
                    self.on_screen(sent["text"])
                events, ack = self.ask(line, timeout)
                assert ack["ok"]
                return [event for event in events if event.get("event") == "screen"][-1]

            def on_screen(self, text: str) -> None:
                shown = [button["text"] for button in self.screen.get("buttons") or []]
                assert not shown or text in shown, (text, self.screen)

            def picture(self, name: str) -> Path:
                self.pictures += 1
                path = out / f"{self.pictures:02d}-{name}.png"
                if self.state == "signed":
                    frame = self.out_frames[min(self.shown, len(self.out_frames) - 1)]
                    assert qr_sign.render_wallet_qr(frame, path), name
                else:
                    from PIL import Image

                    Image.new("RGB", (480, 800), (0, 0, 0)).save(path)
                return path

        class FakeCore:
            height = 101

            def fund(self, fingerprint, xpub, path=None, wallet=None):
                return {"address": "bcrt1qfake", "amount": 0.5}

            def psbt(self):
                return base64.b64encode(bytes.fromhex(vectors["TEXT_PSBT_HEX"])).decode("ascii")

            def ask(self, *args, wallet=None):
                if args[0] == "decodepsbt":
                    return {"tx": {"txid": "aa" * 32}, "fee": 0.00000141}
                if args[0] == "gettransaction":
                    return {"blockhash": "00" * 32, "confirmations": 1}
                if args[0] == "getblockheader":
                    return {"height": self.height}
                raise AssertionError(f"unexpected ask {args[:1]}")

            def judge(self, signed):
                assert base64.b64decode(signed) == signed_raw
                self.height += 1
                return {"complete": True, "mempool": True, "txid": "bb" * 32, "confirmations": 1}

        device = FakeDevice()
        device.console_answer = base64.b64encode(signed_raw).decode("ascii")
        return device, FakeCore(), signed_raw

    def test_the_three_forms_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory(prefix="specte-qr-fake-") as td:
            out = Path(td)
            for fmt in qr_sign.FORMATS:
                device, core, signed_raw = self.fake(out, fmt)
                form = qr_sign.run_form(
                    device,
                    core,
                    self.legacy,
                    fmt,
                    out,
                    "73c5da0a",
                    "tpubtest",
                    sleep=device.advance_clock,
                    ocr=False,
                    console=(fmt == "text"),
                )
                self.assertEqual(device.screen_cmds, 0, fmt)
                self.assertTrue(form["ok"], f"{fmt}: {form.get('error')} {form['checks']}")
                self.assertFalse(any(not ok for ok in form["checks"].values()), fmt)
                files = out / "qr-sign"
                self.assertEqual((files / f"{fmt}-signed-from-screen.psbt").read_bytes(), signed_raw, fmt)
                self.assertEqual(len((files / f"{fmt}-wallet-frames.txt").read_text().splitlines()), form["codes"], fmt)
                self.assertEqual(len(form["the_wallet_shows"]), form["codes"], fmt)
                for row in form["the_wallet_shows"]:
                    self.assertTrue((out / row["picture"]).is_file(), (fmt, row["picture"]))
                    self.assertEqual(row["picture"][:2], device_picture_of(form, row, out)[:2], fmt)
                if fmt == "crypto":
                    parts = [row["part"] for row in form["the_wallet_reads"]]
                    self.assertEqual(len(parts), 2, parts)
                    self.assertTrue(all(part.endswith("-2") for part in parts), parts)
                    self.assertNotEqual(parts[0], parts[1], parts)
                if fmt == "text":
                    self.assertEqual(
                        (files / "text-signed-from-console.psbt").read_bytes(), signed_raw
                    )
                    self.assertTrue(form["checks"]["the_same_bytes_as_over_the_console"])

    def test_a_panel_nobody_redraws_is_shown_and_ends_the_journey(self) -> None:
        with tempfile.TemporaryDirectory(prefix="specte-qr-fake-") as td:
            out = Path(td)
            device, core, _ = self.fake(out, "crypto", autoredraw=False)
            form = qr_sign.run_form(
                device, core, self.legacy, "crypto", out, "73c5da0a", "tpubtest", sleep=device.advance_clock, ocr=False
            )
            self.assertFalse(form["ok"])
            self.assertIn("the same code", form["error"])
            rows = form["the_wallet_reads"]
            self.assertEqual(len(rows), qr_sign.STALE_DUMPS)
            self.assertEqual(len({row["part"] for row in rows}), 1, rows)
            self.assertTrue(form["checks"]["zbarimg_reads_the_code_of_the_answer"])
            self.assertTrue(form["checks"]["the_two_decoders_agree"])
            self.assertNotIn("core_finalizes_it", form["checks"])

    def test_without_core_or_legacy_the_journey_says_why(self) -> None:
        here = Path(".")
        without_core = qr_sign.run_journey(None, None, here, "73c5da0a", "tpubtest", legacy_root=Path("/nonexistent"))
        self.assertIn("needs it", without_core["error"])
        without_legacy = qr_sign.run_journey(None, object(), here, "73c5da0a", "tpubtest", legacy_root=Path("/nonexistent"))
        self.assertIn("not there", without_legacy["error"])
        self.assertEqual(without_legacy["checks"], {})


def device_picture_of(form: dict, row: dict, out: Path) -> str:
    """The picture of the device the wallet's code goes with: the row told of the same screen."""
    for read in form["the_device_reads"] + [form["the_review"]]:
        if read["screen"]["seq"] == row["screen"]["seq"]:
            return read["picture"]
    raise AssertionError("no picture of the device for that screen")


class JourneyRegistration(unittest.TestCase):
    """`qr-sign` is registered in `journey.py` and accepted by `--journey` / `--probe`."""

    def test_qr_sign_in_probes_registry(self) -> None:
        import journey

        self.assertIn("qr-sign", journey.PROBES)
        self.assertTrue(callable(journey.journey_qr_sign))


if __name__ == "__main__":
    unittest.main()
