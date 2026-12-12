#!/usr/bin/env python3
"""Unit and loopback tests for sparrow_card.py (no Sparrow binary required)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import journey  # noqa: E402
import sdcard  # noqa: E402
import sparrow_card  # noqa: E402
from console import LoopbackPort, wait_for_boot  # noqa: E402
from test_sdcard import tools_there  # noqa: E402

SAMPLE_PSBT = HERE.parents[2] / "docs" / "research" / "experiments" / "2026-12-11-sparrow-end-to-end" / "psbt" / "sparrow-round1.psbt"


def _word(text: str, left: int, top: int, width: int = 50, height: int = 16) -> dict:
    return {
        "text": text,
        "left": left,
        "top": top,
        "width": width,
        "height": height,
        "cx": left + width // 2,
        "cy": top + height // 2,
    }


class PureHelpersTest(unittest.TestCase):
    def test_sparrow_config_uses_loopback_only(self):
        cfg = sparrow_card.sparrow_config(18573)
        self.assertEqual(cfg["mode"], "ONLINE")
        self.assertEqual(cfg["serverType"], "BITCOIN_CORE")
        self.assertEqual(cfg["coreServer"], "http://127.0.0.1:18573")
        self.assertEqual(cfg["coreAuthType"], "USERPASS")
        self.assertFalse(cfg["useLegacyCoreWallet"])
        self.assertEqual(cfg["bitcoinUnit"], "BTC")

    def test_check_prereqs_reports_missing_sparrow_and_tools(self):
        with mock.patch("shutil.which", return_value=None):
            missing = sparrow_card.check_prereqs(None)
        self.assertIn("Sparrow (--sparrow or SPARROW_BIN)", missing)
        self.assertIn("bitcoind", missing)
        self.assertIn("Xvfb", missing)

    def test_find_phrase_respects_row_exclude_and_bounds(self):
        words = [
            _word("Specter", 500, 400),
            _word("DIY", 560, 400),
            _word("Specter", 500, 460),
            _word("DIY", 560, 460),
            _word("Multisig", 620, 460),
        ]
        hit = sparrow_card.find_phrase(words, "Specter DIY", row_exclude="Multisig")
        self.assertIsNotNone(hit)
        self.assertEqual(hit[1], 408)
        miss = sparrow_card.find_phrase(words, "Specter DIY", y_min=440, row_exclude="Multisig")
        self.assertIsNone(miss)

    def test_find_filename_handles_ocr_confusions(self):
        words = [
            _word("card-exchange", 40, 120),
            _word("73cSda0a-84h-1h-Oh.txt", 220, 140, width=160),
            _word("sparrow.signed.73cSdaOa.psbt", 220, 180, width=200),
        ]
        hit1 = sparrow_card.find_filename(words, "73c5da0a-84h-1h-0h.txt", x_min=160)
        self.assertIsNotNone(hit1)
        self.assertEqual(hit1[1], 148)
        hit2 = sparrow_card.find_filename(words, "sparrow.signed.73c5da0a.psbt", x_min=160)
        self.assertIsNotNone(hit2)
        self.assertEqual(hit2[1], 188)

    def test_judge_transaction_accepts_exact_match_and_rejects_mismatch(self):
        raw_hex = "02000000" + "aa" * 100
        tx_verbose = {
            "txid": "b" * 64,
            "blockhash": "c" * 64,
            "confirmations": 1,
            "vin": [{"txid": "a" * 64, "vout": 0, "txinwitness": ["30" * 71, "02" * 33]}],
            "vout": [
                {"value": 0.49999859, "scriptPubKey": {"address": "bcrt1qchange"}},
                {"value": 0.5, "scriptPubKey": {"address": "bcrt1qrecipient"}},
            ],
        }
        verdict = sparrow_card.judge_transaction(
            raw_hex=raw_hex,
            tx_verbose=tx_verbose,
            finalized={"complete": True, "hex": raw_hex},
            fund_txid="a" * 64,
            recipient_addr="bcrt1qrecipient",
        )
        self.assertTrue(verdict["exact_match_with_device_psbt"])
        self.assertEqual(verdict["witness_lengths"], [71, 33])

        with self.assertRaises(sparrow_card.StepError) as ctx:
            sparrow_card.judge_transaction(
                raw_hex=raw_hex,
                tx_verbose=tx_verbose,
                finalized={"complete": True, "hex": raw_hex + "00"},
                fund_txid="a" * 64,
                recipient_addr="bcrt1qrecipient",
            )
        self.assertEqual(ctx.exception.step, 6)

    def test_cli_exits_2_when_sparrow_missing(self):
        with tempfile.TemporaryDirectory(prefix="sparrow-card-cli-") as tmp:
            res = subprocess.run(
                [sys.executable, str(HERE / "sparrow_card.py"), "--sparrow", "/nonexistent/Sparrow", "--out", tmp],
                capture_output=True,
                text=True,
            )
        self.assertEqual(res.returncode, 2)
        self.assertIn("missing prerequisites", res.stderr)

    def test_signal_handler_raises_interrupted_and_restores(self):
        import os
        import signal

        prev = sparrow_card._install_signal_handlers()
        try:
            with self.assertRaises(InterruptedError):
                os.kill(os.getpid(), signal.SIGTERM)
        finally:
            sparrow_card._restore_signal_handlers(prev)
        self.assertEqual(signal.getsignal(signal.SIGTERM), prev[1])

    def test_run_e2e_records_stopped_step_and_cleans_up_on_error(self):
        with tempfile.TemporaryDirectory(prefix="sparrow-card-fail-") as tmp:
            out_dir = Path(tmp) / "out"
            fake_sparrow = Path(tmp) / "Sparrow"
            fake_sparrow.write_text("#!/bin/sh\n", encoding="utf-8")
            fake_port = mock.MagicMock()
            fake_dev = mock.MagicMock()
            with (
                mock.patch.object(sparrow_card, "check_prereqs", return_value=[]),
                mock.patch.object(sparrow_card.sdcard, "make"),
                mock.patch.object(sparrow_card, "LoopbackPort", return_value=fake_port),
                mock.patch.object(sparrow_card.journey, "Device", return_value=fake_dev),
                mock.patch.object(sparrow_card, "wait_for_boot", return_value=True),
                mock.patch.object(sparrow_card, "step1_device_export", return_value=("73c5da0a-84h-1h-0h.txt", b"x")),
                mock.patch.object(sparrow_card, "RegtestNode", side_effect=sparrow_card.StepError(2, "boom")),
            ):
                res = sparrow_card.run_e2e(sparrow_bin=str(fake_sparrow), out_dir=out_dir)
            self.assertFalse(res.ok)
            self.assertEqual(res.steps_completed, [1])
            self.assertEqual(res.stopped_at, 2)
            self.assertEqual(res.error, "boom")
            fake_port.send.assert_called_with("quit")
            fake_port.close.assert_called_once()
            saved = json.loads((out_dir / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["stopped_at"], 2)


class DeviceCardStepsTest(unittest.TestCase):
    """Steps 1 and 4 against the real loopback device on one FAT card image (no Sparrow)."""

    @classmethod
    def setUpClass(cls):
        if not tools_there():
            raise unittest.SkipTest("mkfs.vfat, mtools and fsck.fat are needed")
        if not SAMPLE_PSBT.is_file():
            raise unittest.SkipTest(f"sample PSBT fixture missing: {SAMPLE_PSBT}")

    def test_step1_export_and_step4_menu_sign_on_shared_card(self):
        import base64

        tmp = Path(tempfile.mkdtemp(prefix="sparrow-card-dev-"))
        port = None
        dev = None
        try:
            card_img = tmp / "card.img"
            card_dir = tmp / "exchange"
            dev_out = tmp / "device"
            card_dir.mkdir()
            dev_out.mkdir()
            sdcard.make(card_img, mib=4)

            port = LoopbackPort("regtest", more=["--wallet=real", f"--sd={card_img}"])
            dev = journey.Device(port, dev_out)
            self.assertTrue(wait_for_boot(port, 30))

            export_name, export_bytes = sparrow_card.step1_device_export(dev, card_img, card_dir)
            self.assertEqual(export_name, f"{journey.TEST_FINGERPRINT}-84h-1h-0h.txt")
            self.assertTrue(export_bytes.startswith(b"[73c5da0a/84h/1h/0h]vpub"))

            b64_psbt = base64.b64encode(SAMPLE_PSBT.read_bytes())
            sdcard.put(card_img, "sparrow.psbt", b64_psbt)

            signed_name, signed_bytes, info = sparrow_card.step4_device_sign_on_card(dev, card_img, card_dir)
            self.assertEqual(signed_name, f"sparrow.signed.{journey.TEST_FINGERPRINT}.psbt")
            self.assertTrue(signed_bytes.startswith(b"cHNi"))
            self.assertIn("sparrow.psbt", info["list_buttons"])
            self.assertIn("Default", info["review_title"])
            self.assertEqual(sdcard.fsck(card_img)[0], 0)
            self.assertTrue(any(dev_out.glob("*step4-02-tx-review.png")))
        finally:
            if dev is not None:
                try:
                    dev.log.close()
                except Exception:
                    pass
            if port is not None:
                try:
                    port.send("quit")
                except Exception:
                    pass
                try:
                    port.close()
                except Exception:
                    pass
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
