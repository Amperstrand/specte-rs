#!/usr/bin/env python3
"""Tests for rust/board/tools/story_report.py (#273).

    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python rust/board/tools/test_story_report.py -v

Uses synthetic run directories in temporary folders; needs no board, Sparrow, or legacy tree.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from PIL import Image, ImageDraw
from robot.result import ExecutionResult

import story_report as sr


def write_png(path: Path, size: tuple[int, int] = (480, 800), color: tuple[int, int, int] = (20, 40, 80)) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", size, color)
    img.save(path, "PNG")
    return path.read_bytes()


def make_journey_run(root: Path, *, fail_step: bool = False, board_target: bool = False) -> Path:
    run = root / "journey-run"
    run.mkdir(parents=True, exist_ok=True)
    write_png(run / "01-confirmation.png", (480, 800), (15, 60, 120))
    write_png(run / "02-export.png", (480, 800), (30, 110, 70))

    tx_screen = {
        "event": "screen",
        "screen": "TransactionScreen",
        "template": "transaction",
        "title": 'Inputs:\n0.50000000 tBTC\nfrom "Default"',
        "message": "",
        "note": "",
        "popup": True,
        "seq": 5,
        "buttons": [{"text": "Cancel", "value": None}, {"text": "Confirm", "value": None}],
        "labels": [],
    }
    xpub_screen = {
        "event": "screen",
        "screen": "XPubScreen",
        "template": "xpub",
        "title": "Your master public key",
        "message": "",
        "note": "",
        "popup": False,
        "seq": 7,
        "buttons": [{"text": "Close", "value": None}],
        "labels": [],
    }
    menu_screen = {
        "event": "screen",
        "screen": "Menu",
        "template": "menu",
        "title": "What do you want to do?",
        "message": "",
        "note": "",
        "popup": False,
        "seq": 6,
        "buttons": [{"text": "Master public keys", "value": "app:xpub"}],
        "labels": [],
    }
    identity_evt = {
        "event": "identity",
        "board": "STM32F469I-DISCO" if board_target else "loopback",
        "crypto": "specte-wallet",
        "entropy": "stm32-rng" if board_target else "host-urandom",
        "renderer": "embedded-graphics",
        "version": "0.1.0",
        "wallet": True,
    }
    xpub = "tpubDC8msFGeGuwnKG9Upg7DM2b4DaRqg3CUZa5g8v2SRQ6K4NSkxUgd7HsL2XVWbVm39yBA4LAxysQAm397zwQSQoQgewGiYZqrA9DsP4zbQ1M"

    log_lines = [
        "< specte-device boot banner",
        "> !identity",
        "< " + json.dumps(identity_evt),
        '> {"cmd": "pin", "value": "1234"}',
        '< {"cmd": "pin", "error": null, "event": "ack", "ok": true, "seq": 2}',
        '> {"cmd": "host", "request": "fingerprint"}',
        '< {"event": "host", "result": "73c5da0a", "seq": 4}',
        '< {"cmd": "host", "error": null, "event": "ack", "ok": true, "seq": 4}',
        '> {"cmd": "host", "request": "sign cHNidP8="}',
        "< " + json.dumps(tx_screen),
        '< {"cmd": "host", "error": null, "event": "ack", "ok": true, "seq": 5}',
        '! framebuffer captured',
        '> {"cmd": "click", "text": "Confirm"}',
        "< " + json.dumps(menu_screen),
        '< {"event": "host", "result": "cHNidP8signed=", "seq": 6}',
        '< {"cmd": "click", "error": null, "event": "ack", "ok": true, "seq": 6}',
        '> {"cmd": "click", "text": "Single key"}',
        "< " + json.dumps(xpub_screen),
        '< {"cmd": "click", "error": null, "event": "ack", "ok": true, "seq": 7}',
        '> {"cmd": "click", "text": "Close"}',
        "< " + json.dumps(menu_screen),
        '< {"cmd": "click", "error": null, "event": "ack", "ok": true, "seq": 8}',
        '> {"cmd": "host", "request": "xpub m/84h/1h/0h"}',
        "< " + json.dumps({"event": "host", "result": xpub, "seq": 8}),
    ]
    if fail_step:
        log_lines.append('< {"cmd": "host", "error": "boom: refused", "event": "ack", "ok": false, "seq": 8}')
    else:
        log_lines.append('< {"cmd": "host", "error": null, "event": "ack", "ok": true, "seq": 8}')

    (run / "console.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    journey_doc = {
        "began": "2026-12-12T10:00:00Z",
        "target": "rfc2217://secret-bench-host:34029" if board_target else "loopback",
        "ok": not fail_step,
        "identity": identity_evt,
        "journeys": [
            {
                "name": "identity",
                "seconds": 0,
                "checks": {"board": True, "wallet": True},
                "said": identity_evt,
                "ok": True,
            },
            {
                "name": "recover",
                "seconds": 2.4,
                "checks": {"fingerprint": True, "core_mined": True},
                "said": {"fingerprint": "73c5da0a"},
                "confirmation": tx_screen,
                "confirmation_picture": str(run / "01-confirmation.png"),
                "ok": True,
            },
            {
                "name": "export",
                "seconds": 1.6,
                "checks": {"xpub_matches": not fail_step},
                "said": xpub,
                "picture": "02-export.png",
                "ok": not fail_step,
                **({"error": "host refused xpub"} if fail_step else {}),
            },
        ],
    }
    (run / "journey.json").write_text(json.dumps(journey_doc, indent=2) + "\n", encoding="utf-8")
    return run


def make_wallet_run(root: Path) -> Path:
    """The journey run above with what `qr_sign.py` adds to a run: the code the wallet shows the
    device, drawn beside the picture of the device it goes with (`_wallet_code`:
    `NN-wallet-<form>-code-MM.png`, `NN` the number of that picture), and its row in the record."""
    run = make_journey_run(root)
    lines = (run / "console.log").read_text(encoding="utf-8").splitlines()
    shown = next(json.loads(line[2:]) for line in lines if '"XPubScreen"' in line)
    write_png(run / "02-wallet-text-code-01.png", (378, 378), (255, 255, 255))
    doc = json.loads((run / "journey.json").read_text(encoding="utf-8"))
    doc["journeys"][-1]["the_wallet_shows"] = [{"screen": shown, "picture": "02-wallet-text-code-01.png"}]
    (run / "journey.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return run


def make_sparrow_run(root: Path, *, stopped_at: int | None = None) -> Path:
    run = root / "sparrow-run"
    for sub in ("device", "sparrow", "card", "core"):
        (run / sub).mkdir(parents=True, exist_ok=True)

    write_png(run / "device" / "01-step1-export-saved.png", (480, 800), (20, 80, 40))
    write_png(run / "sparrow" / "step2-01-import-ready.png", (1400, 900), (30, 30, 50))
    write_png(run / "sparrow" / "step3-01-funded.png", (1400, 900), (40, 40, 60))
    (run / "card" / "73c5da0a-84h-1h-0h.txt").write_text("wpkh([73c5da0a/84h/1h/0h]tpub...)\n", encoding="utf-8")
    (run / "card" / "sparrow.psbt").write_text("cHNidP8BAHECAAAA\n", encoding="utf-8")

    dev_log = [
        '> {"cmd": "pin", "value": "1234"}',
        '< {"cmd": "pin", "error": null, "event": "ack", "ok": true, "seq": 2}',
        '> {"cmd": "click", "text": "Save to SD"}',
        '< {"buttons":[{"text":"OK","value":null}],"event":"screen","labels":[],"message":"73c5da0a-84h-1h-0h.txt","note":"","popup":false,"screen":"Alert","seq":3,"template":"alert","title":"Saved!"}',
        '< {"cmd": "click", "error": null, "event": "ack", "ok": true, "seq": 3}',
    ]

    if stopped_at is None:
        write_png(run / "device" / "02-step4-01-sd-list.png", (480, 800), (50, 50, 90))
        write_png(run / "device" / "03-step4-02-tx-review.png", (480, 800), (80, 50, 40))
        write_png(run / "device" / "04-step4-03-signed-saved.png", (480, 800), (40, 90, 40))
        write_png(run / "sparrow" / "step5-01-broadcast.png", (1400, 900), (50, 60, 70))
        write_png(run / "sparrow" / "step6-01-sparrow-history.png", (1400, 900), (60, 70, 80))
        (run / "card" / "sparrow.signed.73c5da0a.psbt").write_text("cHNidP8signed\n", encoding="utf-8")
        (run / "core" / "judge.txt").write_text(
            "txid=abcd1234\nfinalizepsbt_complete=True\nexact_byte_match=True\nconfirmations=1\n",
            encoding="utf-8",
        )
        dev_log.extend(
            [
                '> {"cmd": "click", "text": "Open SD card file"}',
                '< {"buttons":[{"text":"sparrow.psbt","value":null},{"text":"Cancel","value":null}],"event":"screen","labels":[],"message":"","note":"","popup":false,"screen":"Menu","seq":4,"template":"menu","title":"Select a file"}',
                '< {"cmd": "click", "error": null, "event": "ack", "ok": true, "seq": 4}',
                '> {"cmd": "click", "text": "sparrow.psbt"}',
                '< {"buttons":[{"text":"Cancel","value":null},{"text":"Confirm","value":null}],"event":"screen","labels":[],"message":"","note":"","popup":false,"screen":"TransactionScreen","seq":5,"template":"transaction","title":"Inputs:\\n0.50000000 tBTC"}',
                '< {"cmd": "click", "error": null, "event": "ack", "ok": true, "seq": 5}',
                '> {"cmd": "click", "text": "Confirm"}',
                '< {"buttons":[{"text":"Cancel","value":null},{"text":"Confirm","value":null}],"event":"screen","labels":[],"message":"Saved to sparrow.signed.73c5da0a.psbt","note":"","popup":false,"screen":"Prompt","seq":6,"template":"prompt","title":"Success!"}',
                '< {"cmd": "click", "error": null, "event": "ack", "ok": true, "seq": 6}',
            ]
        )
        res = {
            "ok": True,
            "steps_completed": [1, 2, 3, 4, 5, 6],
            "stopped_at": None,
            "error": None,
            "step4": {
                "list_buttons": ["sparrow.psbt", "Cancel"],
                "review_title": "Inputs:\n0.50000000 tBTC",
                "saved_title": "Success!",
                "saved_message": "sparrow.signed.73c5da0a.psbt",
            },
            "verdict": {"finalizepsbt_complete": True, "exact_byte_match": True, "confirmations": 1},
        }
    else:
        write_png(run / "sparrow" / f"failure-step{stopped_at}.png", (1400, 900), (160, 30, 40))
        res = {
            "ok": False,
            "steps_completed": list(range(1, stopped_at)),
            "stopped_at": stopped_at,
            "error": f"synthetic failure at step {stopped_at}",
            "step4": None,
            "verdict": None,
        }

    (run / "device" / "console.log").write_text("\n".join(dev_log) + "\n", encoding="utf-8")
    (run / "result.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    return run


class StoryReportTests(unittest.TestCase):
    def test_console_log_cut_into_steps(self) -> None:
        raw = "\n".join(
            [
                "< boot line 1",
                "< boot line 2",
                "> !identity",
                '< {"event": "identity", "board": "loopback"}',
                "! tool note here",
                '> {"cmd": "host", "request": "fingerprint"}',
                '< {"event": "host", "result": "error: Device is locked", "seq": 2}',
                '< {"cmd": "host", "error": null, "event": "ack", "ok": true, "seq": 2}',
            ]
        )
        pieces = sr.cut_console(raw)
        self.assertEqual(len(pieces), 3)
        self.assertIsNone(pieces[0]["sent"])
        self.assertEqual(pieces[0]["log"], ["boot line 1", "boot line 2"])
        self.assertEqual(pieces[1]["sent"], "!identity")
        self.assertEqual(pieces[1]["notes"], ["tool note here"])
        st2 = sr.device_step(pieces[2])
        self.assertEqual(st2.status, sr.PASS)
        self.assertTrue(any("error: Device is locked" in n for n in st2.notes))

    def test_step_with_error_fails_report_and_robot(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = make_journey_run(Path(td), fail_step=True)
            res = sr.build_report(run, video=False, rebot=True)
            tl = json.loads(res["timeline_json"].read_text(encoding="utf-8"))
            self.assertEqual(tl["status"], sr.FAIL)
            self.assertEqual(tl["statistics"]["steps_fail"], 1)
            self.assertEqual(tl["statistics"]["checks_fail"], 1)

            failed = [s for s in tl["steps"] if s["status"] == sr.FAIL]
            self.assertEqual(len(failed), 1)
            self.assertIn("boom: refused", failed[0]["error"])

            html_text = res["index_html"].read_text(encoding="utf-8")
            self.assertIn("boom: refused", html_text)
            self.assertIn("FAIL", html_text)

            robot_res = ExecutionResult(res["output_xml"])
            self.assertEqual(robot_res.suite.status, "FAIL")
            self.assertGreaterEqual(robot_res.statistics.total.failed, 1)
            self.assertTrue((res["out"] / "robot" / "log.html").is_file())
            self.assertTrue((res["out"] / "robot" / "report.html").is_file())

    def test_expected_refusal_in_passing_journey_stays_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "refusal-pass"
            run.mkdir()
            ack = {"cmd": "slide", "error": "no page on this screen", "event": "ack", "ok": False, "seq": 8}
            (run / "console.log").write_text(
                '> {"cmd": "slide", "rows": 3}\n< ' + json.dumps(ack) + "\n",
                encoding="utf-8",
            )
            (run / "journey.json").write_text(
                json.dumps(
                    {
                        "target": "loopback",
                        "ok": True,
                        "journeys": [
                            {
                                "name": "slide",
                                "ok": True,
                                "seconds": 0.5,
                                "checks": {"refused_without_a_page": True},
                                "slides": [{"rows": 3, "ack": ack}],
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            res = sr.build_report(run, video=False)
            tl = json.loads(res["timeline_json"].read_text(encoding="utf-8"))
            self.assertEqual(tl["status"], sr.PASS)
            self.assertEqual(tl["statistics"]["steps_fail"], 0)
            self.assertTrue(any("expected refusal" in n for n in tl["steps"][0]["notes"]))

    def test_order_across_devices_and_statistics_sparrow(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = make_sparrow_run(Path(td), stopped_at=None)
            orig_shot = run / "sparrow" / "step2-01-import-ready.png"
            orig_sha = hashlib.sha256(orig_shot.read_bytes()).hexdigest()

            res = sr.build_report(run, video=False, rebot=True)
            tl = json.loads(res["timeline_json"].read_text(encoding="utf-8"))
            self.assertEqual(tl["status"], sr.PASS)
            self.assertEqual(tl["statistics"]["device_frames"], 4)
            self.assertEqual(tl["statistics"]["host_screens"], 4)
            self.assertEqual(tl["statistics"]["checks_total"], 3)
            self.assertEqual(tl["statistics"]["checks_pass"], 3)
            self.assertIsNone(tl["statistics"]["duration_seconds"])

            devices_seen: list[str] = []
            for st in tl["steps"]:
                if not devices_seen or devices_seen[-1] != st["device"]:
                    devices_seen.append(st["device"])
            self.assertEqual(
                devices_seen,
                [
                    "the device",
                    "the SD card",
                    "Sparrow Desktop",
                    "the SD card",
                    "the device",
                    "the SD card",
                    "Sparrow Desktop",
                    "Bitcoin Core",
                    "Sparrow Desktop",
                ],
            )

            self.assertEqual(hashlib.sha256(orig_shot.read_bytes()).hexdigest(), orig_sha)
            html_text = res["index_html"].read_text(encoding="utf-8")
            self.assertIn("not in the run directory", html_text)
            self.assertIn("../sparrow/step2-01-import-ready.png", html_text)
            m = re.search(r"data:image/jpeg;base64,([A-Za-z0-9+/=]+)", html_text)
            self.assertIsNotNone(m)
            scaled = Image.open(io.BytesIO(base64.b64decode(m.group(1))))
            self.assertLessEqual(scaled.width, sr.MAX_INLINE_WIDTH)

    def test_sparrow_stopped_marks_fail_and_skip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = make_sparrow_run(Path(td), stopped_at=4)
            res = sr.build_report(run, video=False, rebot=True)
            tl = json.loads(res["timeline_json"].read_text(encoding="utf-8"))
            self.assertEqual(tl["status"], sr.FAIL)
            statuses = [ch["status"] for ch in tl["chapters"]]
            self.assertEqual(statuses, [sr.PASS, sr.PASS, sr.PASS, sr.FAIL, sr.SKIP, sr.SKIP])

            robot_res = ExecutionResult(res["output_xml"])
            self.assertEqual(robot_res.suite.status, "FAIL")
            self.assertEqual(robot_res.statistics.total.skipped, 2)
            self.assertGreaterEqual(robot_res.statistics.total.failed, 1)

    def test_board_target_redaction_and_robot_readback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = make_journey_run(Path(td), fail_step=False, board_target=True)
            res = sr.build_report(run, video=False, rebot=True)
            tl = json.loads(res["timeline_json"].read_text(encoding="utf-8"))
            self.assertEqual(tl["status"], sr.PASS)
            self.assertEqual(tl["executor"], "board")
            self.assertEqual(tl["statistics"]["checks_total"], 5)
            self.assertEqual(tl["statistics"]["checks_pass"], 5)
            self.assertAlmostEqual(tl["statistics"]["duration_seconds"], 4.0, places=3)

            for artifact in (res["index_html"], res["output_xml"], res["timeline_json"]):
                content = artifact.read_text(encoding="utf-8")
                self.assertNotIn("secret-bench-host", content)
                self.assertNotIn("rfc2217://", content)

            robot_res = ExecutionResult(res["output_xml"])
            self.assertEqual(robot_res.suite.status, "PASS")
            self.assertEqual(robot_res.statistics.total.failed, 0)
            self.assertGreater(robot_res.statistics.total.passed, 5)
            self.assertEqual(res["rebot"]["rc"], 0)
            self.assertTrue((res["out"] / "robot" / "log.html").is_file())
            self.assertTrue((res["out"] / "robot" / "report.html").is_file())

    def test_video_skipped_without_ffmpeg(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = make_journey_run(Path(td), fail_step=False)
            with mock.patch.object(sr.shutil, "which", return_value=None):
                res = sr.build_report(run, video=True, rebot=False)
            self.assertIsNone(res["video"]["file"])
            self.assertFalse((res["out"] / "story.mp4").exists())
            tl = json.loads(res["timeline_json"].read_text(encoding="utf-8"))
            self.assertIsNone(tl["video"]["file"])
            self.assertIn("ffmpeg", tl["video"]["reason"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_video_generated_with_ffmpeg_and_frames_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = make_journey_run(Path(td), fail_step=False)
            p1 = run / "01-confirmation.png"
            sha_before = hashlib.sha256(p1.read_bytes()).hexdigest()

            res = sr.build_report(run, video=True, rebot=False)
            mp4 = res["out"] / "story.mp4"
            self.assertTrue(mp4.is_file())
            raw = mp4.read_bytes()
            self.assertGreater(len(raw), 1000)
            self.assertIn(b"ftyp", raw[:32])
            self.assertEqual(res["video"]["slides"], 2)
            self.assertEqual(res["video"]["sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual(hashlib.sha256(p1.read_bytes()).hexdigest(), sha_before)

    def _run_main(self, argv: list[str]) -> tuple[int, str, str]:
        out_buf = io.StringIO()
        err_buf = io.StringIO()
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            rc = sr.main(argv)
        return rc, out_buf.getvalue(), err_buf.getvalue()

    def test_exit_code_zero_on_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = make_journey_run(Path(td), fail_step=False)
            rc, out, err = self._run_main([str(run), "--no-video"])
            self.assertEqual(rc, 0)
            self.assertEqual(err, "")
            self.assertTrue(out.startswith("PASS: "))
            self.assertTrue((run / "report" / "index.html").is_file())

    def test_exit_code_one_on_fail_journey_and_sparrow(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            jrun = make_journey_run(Path(td), fail_step=True)
            rc_j, out_j, err_j = self._run_main([str(jrun), "--no-video"])
            self.assertEqual(rc_j, 1)
            self.assertEqual(err_j, "")
            self.assertTrue(out_j.startswith("FAIL: "))

            srun = make_sparrow_run(Path(td), stopped_at=4)
            rc_s, out_s, err_s = self._run_main([str(srun), "--no-video"])
            self.assertEqual(rc_s, 1)
            self.assertEqual(err_s, "")
            self.assertTrue(out_s.startswith("FAIL: "))

    def test_exit_code_two_on_unreadable_or_unparseable_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)

            empty = base / "empty-dir"
            empty.mkdir()
            rc, out, err = self._run_main([str(empty), "--no-video"])
            self.assertEqual(rc, 2)
            self.assertEqual(out, "")
            self.assertIn("journey.json", err)
            self.assertIn("result.json", err)
            self.assertIn("console.log", err)
            self.assertFalse((empty / "report").exists())

            missing = base / "no-such-dir"
            out_missing = base / "out-missing"
            rc_m, out_m, err_m = self._run_main([str(missing), "--out", str(out_missing), "--no-video"])
            self.assertEqual(rc_m, 2)
            self.assertEqual(out_m, "")
            self.assertIn("does not exist", err_m)
            self.assertFalse(out_missing.exists())

            bad_json = base / "bad-journey"
            bad_json.mkdir()
            (bad_json / "journey.json").write_text("{not valid json", encoding="utf-8")
            rc_b, out_b, err_b = self._run_main([str(bad_json), "--no-video"])
            self.assertEqual(rc_b, 2)
            self.assertEqual(out_b, "")
            self.assertIn("journey.json", err_b)
            self.assertFalse((bad_json / "report").exists())

            bad_res = base / "bad-result"
            bad_res.mkdir()
            (bad_res / "result.json").write_text("[1, 2, 3]\n", encoding="utf-8")
            rc_r, out_r, err_r = self._run_main([str(bad_res), "--no-video"])
            self.assertEqual(rc_r, 2)
            self.assertEqual(out_r, "")
            self.assertIn("result.json", err_r)
            self.assertFalse((bad_res / "report").exists())

            bad_log = base / "bad-log"
            bad_log.mkdir()
            (bad_log / "console.log").write_bytes(b"\xff\xfe\x00\x01")
            rc_l, out_l, err_l = self._run_main([str(bad_log), "--no-video"])
            self.assertEqual(rc_l, 2)
            self.assertEqual(out_l, "")
            self.assertIn("console.log", err_l)
            self.assertFalse((bad_log / "report").exists())

    def test_aborted_journey_line_and_page_counters(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "aborted-sd-host"
            run.mkdir()
            identity_evt = {"event": "identity", "board": "loopback", "wallet": True}
            (run / "console.log").write_text(
                "\n".join(
                    [
                        "> !identity",
                        "< " + json.dumps(identity_evt),
                        '> {"cmd": "host", "request": "fingerprint"}',
                        '< {"event": "host", "result": "73c5da0a", "seq": 2}',
                        '< {"cmd": "host", "error": null, "event": "ack", "ok": true, "seq": 2}',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            (run / "journey.json").write_text(
                json.dumps(
                    {
                        "began": "2026-12-12T10:00:00Z",
                        "target": "loopback",
                        "ok": False,
                        "identity": identity_evt,
                        "journeys": [
                            {"name": "identity", "seconds": 0, "checks": {"board": True}, "said": identity_evt, "ok": True},
                            {"name": "recover", "seconds": 1.2, "checks": {"fingerprint": True}, "said": {"fingerprint": "73c5da0a"}, "ok": True},
                            {
                                "name": "sd-host",
                                "checks": {},
                                "error": "DosFailed: mtype could not read fingerprint.completed.txt on /tmp/card.img: File not found\nstderr second line",
                                "where": 'File "journey.py", line 1400',
                                "ok": False,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            rc, out, err = self._run_main([str(run), "--no-video"])
            self.assertEqual(rc, 1)
            self.assertEqual(err, "")
            first_line = out.splitlines()[0]
            self.assertTrue(first_line.startswith("FAIL: identity, recover, sd-host on loopback — "))
            self.assertIn("2 steps (2 PASS, 0 FAIL, 0 SKIP)", first_line)
            self.assertIn("; failed: sd-host: DosFailed: mtype could not read fingerprint.completed.txt", first_line)
            self.assertNotIn("stderr second line", first_line)
            self.assertTrue(first_line.endswith("…"))

            html_text = (run / "report" / "index.html").read_text(encoding="utf-8")
            self.assertIn("<b>Journeys</b>2 PASS / 1 FAIL / 0 SKIP (3 total)", html_text)
            self.assertIn("sd-host: DosFailed: mtype could not read fingerprint.completed.txt", html_text)

            tl = json.loads((run / "report" / "timeline.json").read_text(encoding="utf-8"))
            self.assertEqual(tl["statistics"]["journeys_total"], 3)
            self.assertEqual(tl["statistics"]["journeys_pass"], 2)
            self.assertEqual(tl["statistics"]["journeys_fail"], 1)

            robot_res = ExecutionResult(run / "report" / "output.xml")
            self.assertEqual(robot_res.suite.status, "FAIL")
            self.assertEqual(robot_res.statistics.total.failed, 1)

    def test_console_only_directory_gives_no_verdict_never_pass(self) -> None:
        m2_dir = sr.ROOT / "docs" / "research" / "experiments" / "2026-12-10-m2-story-suites-on-the-board"
        self.assertTrue(m2_dir.is_dir())
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "report"
            rc, out, err = self._run_main([str(m2_dir), "--out", str(out_dir), "--no-video", "--rebot"])
            self.assertEqual(rc, 1)
            self.assertEqual(err, "")
            first_line = out.splitlines()[0]
            self.assertTrue(first_line.startswith("NO VERDICT: "))
            self.assertNotIn("PASS", first_line)
            self.assertIn("2 steps (2 NO VERDICT, 0 FAIL, 0 SKIP)", first_line)

            tl = json.loads((out_dir / "timeline.json").read_text(encoding="utf-8"))
            self.assertEqual(tl["status"], sr.NO_VERDICT)
            self.assertEqual(tl["statistics"]["steps_total"], 2)
            self.assertEqual(tl["statistics"]["steps_pass"], 0)
            self.assertEqual(tl["statistics"]["steps_fail"], 0)
            self.assertEqual(tl["statistics"]["steps_no_verdict"], 2)
            self.assertEqual([s["sent"] for s in tl["steps"]], ["!identity", "!identity"])
            self.assertTrue(all(len(s["log"]) == 1 for s in tl["steps"]))

            html_text = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn('<span class="badge NO-VERDICT">NO VERDICT</span>', html_text)
            self.assertIn("2 NO VERDICT / 0 FAIL / 0 SKIP (2 total)", html_text)
            self.assertNotIn('<span class="badge PASS">', html_text)

            robot_res = ExecutionResult(out_dir / "output.xml")
            self.assertEqual(robot_res.suite.status, "SKIP")
            self.assertNotEqual(robot_res.suite.status, "PASS")
            self.assertEqual(robot_res.suite.metadata.get("verdict"), sr.NO_VERDICT)
            self.assertIn(sr.NO_VERDICT, robot_res.suite.message)
            self.assertEqual(robot_res.statistics.total.passed, 0)
            self.assertEqual(robot_res.statistics.total.failed, 0)
            self.assertEqual(robot_res.statistics.total.skipped, 2)
            self.assertTrue((out_dir / "robot" / "log.html").is_file())
            self.assertTrue((out_dir / "robot" / "report.html").is_file())

    def test_console_only_with_device_error_is_fail(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "console-err"
            run.mkdir()
            (run / "console.log").write_text(
                "\n".join(
                    [
                        "> !identity",
                        '< {"event": "identity", "board": "loopback"}',
                        '> {"cmd": "pin", "value": "9999"}',
                        '< {"cmd": "pin", "error": "wrong pin", "event": "ack", "ok": false, "seq": 2}',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            rc, out, err = self._run_main([str(run), "--no-video", "--rebot"])
            self.assertEqual(rc, 1)
            self.assertEqual(err, "")
            first_line = out.splitlines()[0]
            self.assertTrue(first_line.startswith("FAIL: "))
            self.assertIn("; failed: console: device refused command: wrong pin", first_line)

            tl = json.loads((run / "report" / "timeline.json").read_text(encoding="utf-8"))
            self.assertEqual(tl["status"], sr.FAIL)
            self.assertEqual(tl["statistics"]["steps_fail"], 1)
            self.assertEqual(tl["statistics"]["steps_no_verdict"], 1)

            robot_res = ExecutionResult(run / "report" / "output.xml")
            self.assertEqual(robot_res.suite.status, "FAIL")
            self.assertEqual(robot_res.statistics.total.failed, 1)


class TheOriginOfAFrame(unittest.TestCase):
    """A frame is labelled by where it was taken (#304): the panel of the device is `the device`,
    a picture the wallet's side drew is `the wallet`. On `main` every frame is the device's."""

    def test_two_of_the_device_and_one_of_the_wallet(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = make_wallet_run(Path(td))
            res = sr.build_report(run, video=False)
            stats = res["stats"]
            self.assertEqual((stats["device_frames"], stats["wallet_frames"]), (2, 1))
            self.assertIn("2 device frames, 1 wallet frames", sr.format_summary_line(res["story"], stats))
            html_text = res["index_html"].read_text(encoding="utf-8")
            self.assertIn("<b>Frames</b>2 device, 1 wallet, 0 host", html_text)
            self.assertIn('"caption": "the wallet: 02-wallet-text-code-01.png"', html_text)
            tl = json.loads(res["timeline_json"].read_text(encoding="utf-8"))
            frames = sorted((f["file"], f["device"]) for st in tl["steps"] for f in st["frames"])
            self.assertEqual(
                frames,
                [
                    ("01-confirmation.png", "the device"),
                    ("02-export.png", "the device"),
                    ("02-wallet-text-code-01.png", "the wallet"),
                ],
            )
            xml_text = res["output_xml"].read_text(encoding="utf-8")
            self.assertIn("the wallet: 02-wallet-text-code-01.png", xml_text)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_the_band_of_the_video_names_the_wallet(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run = make_wallet_run(Path(td))
            with mock.patch.object(ImageDraw.ImageDraw, "text", autospec=True) as text:
                sr.build_report(run, video=True)
        bands = [call.args[2] for call in text.call_args_list if call.args[1] == (10, 31)]
        self.assertEqual(len(bands), 3)
        self.assertRegex(bands[1], r"\| device \| 02-export\.png \| ")
        self.assertRegex(bands[2], r"\| the wallet \| 02-wallet-text")

    def test_the_run_of_qr_sign_left_on_disk_is_read_as_it_was_taken(self) -> None:
        run = sr.ROOT / "docs" / "research" / "experiments" / "2026-12-12-qr-sign" / "loopback-qr-sign"
        self.assertTrue(run.is_dir())
        record = json.loads((run / "journey.json").read_text(encoding="utf-8"))
        shown, of_the_device = [], []
        for journey in record["journeys"]:
            for form in journey.get("forms", {}).values():
                shown += [row["picture"] for row in form["the_wallet_shows"]]
                of_the_device.append(form["the_scan_opens"]["picture"])
                of_the_device.append(form["the_review"]["picture"])
                for key in ("the_device_reads", "the_wallet_reads"):
                    of_the_device += [row["picture"] for row in form[key]]
        self.assertEqual(len(shown), 8)
        for name in shown:
            self.assertEqual(sr.origin_of(run / name), sr.WALLET, name)
        for name in of_the_device:
            self.assertEqual(sr.origin_of(run / name), sr.DEVICE, name)
        with tempfile.TemporaryDirectory() as td:
            res = sr.build_report(run, out_dir=Path(td) / "report", video=False)
        self.assertEqual((res["stats"]["device_frames"], res["stats"]["wallet_frames"]), (16, 8))


if __name__ == "__main__":
    unittest.main()
