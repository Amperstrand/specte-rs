#!/usr/bin/env python3
"""Autonomous time-driven redraw of animated QR codes on loopback and desktop window (#303).

  PYTHONDONTWRITEBYTECODE=1 .venv/bin/python rust/board/tools/test_animated_redraw.py

Tests on the real host device binaries (no model shortcuts, judged from rendered pixels):
1. Stepped clock (`--clock=step`) on `alert.tx_signed` with a Crypto-psbt fountain code:
   three `tick`s of 500 ms produce three different fountain frames from `!fb` with zero
   `{"cmd":"screen"}` commands, both `zbarimg` and `zxing-cpp` agreeing on every frame.
2. Wall clock (`!identity` says `"clock": "wall"`) on `loopback`: three `!fb` dumps 550 ms
   apart after `Confirm` produce three different fountain frames with zero `screen` and
   zero `tick` commands, both decoders agreeing. (Fails on `main` prior to #303.)
3. Wall clock on desktop `window` under Xvfb (`--dump DIR`): after `Confirm`, waiting 1.3 s
   with zero `screen` and zero `tick` commands dumps at least three distinct fountain frames.
4. Loopback turn count (`--count-turns`): while animating on the wall clock for 1.6 s, the
   loopback wakes at the 500 ms frame boundaries (not 50 Hz) while still advancing the panel;
   under `--clock=step` on the same animated screen it incurs zero timeout wake-ups.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import journey  # noqa: E402
import qr_sign  # noqa: E402
from console import LoopbackPort, event_of  # noqa: E402
from fb import decode as decode_frame, framebuffer, to_image  # noqa: E402
from test_fb_window import cargo_target_dir, pick_free_display, read_until_event  # noqa: E402

QUIET = 0.2
FIXTURE = HERE / "fixtures" / "seven-payment.psbt.base64"
ZBAR = shutil.which("zbarimg")


def scan_crypto_and_confirm(device: journey.Device, legacy: qr_sign.LegacyQr) -> list[str]:
    journey.unlock_with(device, journey.TEST_WORDS)
    device.command(json.dumps({"cmd": "click", "text": "Scan QR code"}))
    assert device.screen.get("template") == "progress", device.screen
    raw = base64.b64decode(FIXTURE.read_text(encoding="utf-8").strip(), validate=True)
    sent: list[str] = []
    for frame in legacy.iter_frames(raw, "crypto"):
        sent.append(frame)
        _, ack = device.ask(json.dumps({"cmd": "qr", "frame": frame}))
        assert ack and ack.get("ok"), ack
        if ack.get("complete"):
            break
        assert len(sent) < 64, "fountain scan did not complete"
    assert device.screen.get("template") == "transaction", device.screen
    device.command(json.dumps({"cmd": "click", "text": "Confirm"}))
    assert (device.screen.get("template"), device.screen.get("title")) == (
        "qr_alert",
        "Transaction is signed!",
    ), device.screen
    return sent


class AutonomousAnimatedRedraw(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not FIXTURE.is_file():
            raise unittest.SkipTest(f"missing fixture {FIXTURE}")
        if not (qr_sign.LEGACY_ROOT / "src" / "qrencoder.py").is_file():
            raise unittest.SkipTest(f"legacy tree not found at {qr_sign.LEGACY_ROOT}")
        if ZBAR is None:
            raise unittest.SkipTest("zbarimg is required")
        cls.legacy = qr_sign.LegacyQr()
        cls.built_loopback = os.environ.get("SPECTE_LOOPBACK")
        if cls.built_loopback is None:
            from loopback_console import build_loopback

            os.environ["SPECTE_LOOPBACK"] = build_loopback()[0]

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.built_loopback is None:
            os.environ.pop("SPECTE_LOOPBACK", None)

    def _start_loopback(self, stepped: bool, out_dir: Path | None = None) -> journey.Device:
        port = LoopbackPort("regtest", quiet_seconds=QUIET, more=["--clock=step"] if stepped else [])
        if out_dir is None:
            out = Path(tempfile.mkdtemp(prefix="animated-redraw-"))
            self.addCleanup(shutil.rmtree, out, True)
        else:
            out = out_dir
            out.mkdir(parents=True, exist_ok=True)
        device = journey.Device(port, out)

        def end() -> None:
            device.log.close()
            port.close()
            port.child.stdout.close()

        self.addCleanup(end)
        while device.screen is None:
            raw = port.readline()
            self.assertIsNotNone(raw, "loopback did not send opening screen")
            ev = event_of(raw)
            if ev is not None and ev.get("event") == "screen":
                device.screen = ev
        return device

    def test_stepped_clock_fountain_three_ticks_give_three_distinct_frames_without_screen(self) -> None:
        device = self._start_loopback(stepped=True)
        identity = device.control("!identity")
        self.assertEqual(identity.get("clock"), "step", identity)
        scan_crypto_and_confirm(device, self.legacy)

        def dump_one(name: str) -> tuple[bytes, dict]:
            header, dump, _ = framebuffer(device.port)
            raw = decode_frame(header, dump)
            png = device.out / name
            to_image(header, raw).save(png)
            return raw, qr_sign.decode_panel(png)

        raw0, dec0 = dump_one("fountain-00.png")
        self.assertEqual(dec0["agree"], "agree", dec0)
        self.assertTrue(dec0["text"].upper().startswith("UR:CRYPTO-PSBT/1-"), dec0)

        tick_frames: list[bytes] = []
        tick_texts: list[str] = []
        for idx in range(1, 4):
            _, ack = device.ask(json.dumps({"cmd": "tick", "ms": 500}))
            self.assertTrue(ack["ok"], ack)
            self.assertEqual(ack.get("part"), idx + 1, ack)
            raw, dec = dump_one(f"fountain-{idx:02d}.png")
            self.assertEqual(dec["agree"], "agree", dec)
            self.assertTrue(dec["text"].upper().startswith(f"UR:CRYPTO-PSBT/{idx + 1}-"), dec)
            tick_frames.append(raw)
            tick_texts.append(dec["text"])

        self.assertEqual(len(set(tick_frames)), 3, "three ticks must produce three distinct panels")
        self.assertEqual(len(set(tick_texts)), 3, "three ticks must produce three distinct QR texts")
        self.assertNotIn(raw0, tick_frames)
        self.assertNotIn(dec0["text"], tick_texts)

        device.log.flush()
        log_text = (device.out / "console.log").read_text(encoding="utf-8")
        self.assertNotIn('"cmd": "screen"', log_text)
        self.assertNotIn('"cmd":"screen"', log_text)

    def test_wall_clock_loopback_three_dumps_550ms_apart_advance_without_screen_or_tick(self) -> None:
        kept = os.environ.get("SPECTE_ANIMATED_OUT")
        out_dir = Path(kept) if kept else None
        device = self._start_loopback(stepped=False, out_dir=out_dir)
        identity = device.control("!identity")
        self.assertEqual(identity.get("clock"), "wall", identity)
        scan_crypto_and_confirm(device, self.legacy)

        opened_at = time.monotonic()
        frames: list[bytes] = []
        rows: list[dict] = []
        for idx in range(3):
            if idx:
                time.sleep(0.55)
            header, dump, _ = framebuffer(device.port)
            raw = decode_frame(header, dump)
            png_name = f"wall-dump-{idx + 1:02d}.png"
            png = device.out / png_name
            to_image(header, raw).save(png)
            dec = qr_sign.decode_panel(png)
            self.assertEqual(dec["agree"], "agree", dec)
            self.assertIsNotNone(dec["text"], dec)
            frames.append(raw)
            rows.append({
                "picture": png_name,
                "after_ms": round((time.monotonic() - opened_at) * 1000),
                "part": qr_sign._part_of(dec["text"]),
                "text": dec["text"],
                "sha256": hashlib.sha256(raw).hexdigest(),
                "zbarimg": "read",
                "zxing_cpp": "read",
                "agreed": True,
                "version": dec["version"],
                "ec_level": dec["ec_level"],
            })

        self.assertEqual(len(set(frames)), 3, f"expected 3 distinct panels, got {[r['part'] for r in rows]}")
        self.assertEqual(
            len({r["text"] for r in rows}),
            3,
            f"expected 3 distinct QR frames, got {[r['part'] for r in rows]}",
        )
        device.log.flush()
        log_text = (device.out / "console.log").read_text(encoding="utf-8")
        self.assertNotIn('"cmd": "screen"', log_text)
        self.assertNotIn('"cmd":"screen"', log_text)
        self.assertNotIn('"cmd": "tick"', log_text)
        self.assertNotIn('"cmd":"tick"', log_text)

        if kept:
            record = {
                "loopback": identity,
                "dumps": rows,
                "distinct_frames": len(set(frames)),
                "distinct_texts": len({r["text"] for r in rows}),
                "screen_commands_sent": 0,
                "tick_commands_sent": 0,
            }
            (device.out / "result.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")

    def test_an_idle_loopback_sleeps_until_an_animated_code_is_up(self) -> None:
        device = self._start_loopback(stepped=False)
        pid = device.port.child.pid

        def cpu_ms() -> int:
            with open(f"/proc/{pid}/stat", encoding="utf-8") as stat:
                fields = stat.read().rsplit(")", 1)[1].split()
            ticks = os.sysconf("SC_CLK_TCK")
            return (int(fields[11]) + int(fields[12])) * 1000 // ticks

        before = cpu_ms()
        time.sleep(1.5)
        idle = cpu_ms() - before
        self.assertLess(idle, 50, f"an idle device must sleep, it used {idle} ms of processor")

        scan_crypto_and_confirm(device, self.legacy)
        first = decode_frame(*framebuffer(device.port)[:2])
        time.sleep(1.0)
        second = decode_frame(*framebuffer(device.port)[:2])
        self.assertNotEqual(
            hashlib.sha256(first).hexdigest(),
            hashlib.sha256(second).hexdigest(),
            "the panel moved on while nothing was asked",
        )

    def test_window_wall_clock_dumps_distinct_animated_frames_without_screen_or_tick(self) -> None:
        if shutil.which("Xvfb") is None:
            self.skipTest("Xvfb not installed")
        window_bin = os.environ.get("SPECTE_WINDOW", "")
        if not window_bin:
            target_dir = cargo_target_dir()
            for profile in ("release", "debug"):
                cand = target_dir / "x86_64-unknown-linux-gnu" / profile / "examples" / "window"
                if cand.is_file():
                    window_bin = str(cand)
                    break
        if not window_bin or not Path(window_bin).is_file():
            self.skipTest("SPECTE_WINDOW binary not built")

        display = pick_free_display()
        xvfb = subprocess.Popen(
            ["Xvfb", display, "-screen", "0", "1280x1024x24", "-nolisten", "tcp"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            time.sleep(0.5)
            if xvfb.poll() is not None:
                self.skipTest(f"Xvfb failed on {display}")
            with tempfile.TemporaryDirectory(prefix="window-animated-") as td:
                dump_dir = Path(td) / "dump"
                env = {**os.environ, "DISPLAY": display}
                proc = subprocess.Popen(
                    [window_bin, "regtest", "--scale", "2", "--dump", str(dump_dir)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    env=env,
                )
                try:
                    read_until_event(proc, "screen")
                    assert proc.stdin is not None

                    def send(obj: dict) -> list[dict]:
                        proc.stdin.write(json.dumps(obj) + "\n")
                        proc.stdin.flush()
                        return read_until_event(proc, "ack", timeout=30.0)

                    for cmd in (
                        {"cmd": "digits", "value": "1234"},
                        {"cmd": "pin", "value": "1234"},
                        {"cmd": "pin", "value": "1234"},
                        {"cmd": "click", "text": "Enter recovery phrase"},
                        {"cmd": "mnemonic", "value": journey.TEST_WORDS},
                        {"cmd": "click", "text": journey.DONE},
                        {"cmd": "click", "text": "Scan QR code"},
                    ):
                        evs = send(cmd)
                        self.assertTrue(evs[-1].get("ok"), (cmd, evs))
                    raw = base64.b64decode(FIXTURE.read_text(encoding="utf-8").strip(), validate=True)
                    completed = False
                    for at, frame in enumerate(self.legacy.iter_frames(raw, "crypto")):
                        self.assertLess(at, 64, "fountain scan did not complete")
                        evs = send({"cmd": "qr", "frame": frame})
                        self.assertTrue(evs[-1].get("ok"), evs)
                        if evs[-1].get("complete"):
                            completed = True
                            break
                    self.assertTrue(completed)
                    evs = send({"cmd": "click", "text": "Confirm"})
                    self.assertTrue(evs[-1].get("ok"), evs)
                    time.sleep(1.3)
                    proc.stdin.close()
                    rc = proc.wait(timeout=10)
                    stderr = proc.stderr.read() if proc.stderr else ""
                    self.assertEqual(rc, 0, f"window exited {rc}: {stderr}")
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=5)
                    if proc.stdout is not None:
                        proc.stdout.close()
                    if proc.stderr is not None:
                        proc.stderr.close()

                qr_texts: list[str] = []
                for png in sorted(dump_dir.glob("frame-*.png")):
                    out = subprocess.run(
                        [ZBAR, "--raw", "-q", str(png)],
                        capture_output=True,
                        text=True,
                    ).stdout.strip()
                    if out.upper().startswith("UR:CRYPTO-PSBT/"):
                        qr_texts.append(out)
                self.assertGreaterEqual(
                    len(set(qr_texts)),
                    3,
                    f"expected >=3 distinct autonomous window QR frames, got {qr_texts}",
                )
        finally:
            xvfb.terminate()
            try:
                xvfb.wait(timeout=5)
            except subprocess.TimeoutExpired:
                xvfb.kill()
                xvfb.wait(timeout=5)

    def test_animating_loopback_wakes_at_frame_boundaries_not_50_hz(self) -> None:
        """How the wake-ups are counted: by the loopback itself. Started with `--count-turns`,
        it says on its error stream, as it ends, how many turns its loop made and how many of
        them ended without a line (`timeouts`: the wait for the next frame that ran out)."""
        def counted(stepped: bool, wait_s: float) -> tuple[dict, str, str]:
            more = ["--count-turns", *(["--clock=step"] if stepped else [])]
            port = LoopbackPort("regtest", quiet_seconds=QUIET, more=more, stderr=subprocess.PIPE)
            proc = port.child
            out = Path(tempfile.mkdtemp(prefix="animated-turns-"))
            device = journey.Device(port, out)
            try:
                while device.screen is None:
                    raw = port.readline()
                    self.assertIsNotNone(raw, "loopback did not send opening screen")
                    ev = event_of(raw)
                    if ev is not None and ev.get("event") == "screen":
                        device.screen = ev
                scan_crypto_and_confirm(device, self.legacy)

                def panel(name: str) -> str:
                    header, dump, _ = framebuffer(device.port)
                    png = out / name
                    to_image(header, decode_frame(header, dump)).save(png)
                    decoded = qr_sign.decode_panel(png)
                    self.assertEqual(decoded["agree"], "agree", decoded)
                    return decoded["text"]

                before = panel("before.png")
                time.sleep(wait_s)
                after = panel("after.png")

                device.log.close()
                port.close()
                said = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
                stats = [
                    ev
                    for ev in map(event_of, said.splitlines())
                    if ev is not None and ev.get("event") == "loop_stats"
                ]
                self.assertEqual(len(stats), 1, f"the loopback did not say its turns: {said!r}")
                return stats[0], before, after
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)
                for stream in (proc.stdout, proc.stderr):
                    if stream is not None and not stream.closed:
                        stream.close()
                shutil.rmtree(out, ignore_errors=True)

        # Wall clock over 1.6 s (three boundaries of 500 ms at least): one wake at each, never
        # the fifty a second of a fixed 20 ms wait, and the code on the panel moves on.
        wall_stats, wall_before, wall_after = counted(stepped=False, wait_s=1.6)
        self.assertNotEqual(wall_before, wall_after, "the panel must move over 1.6 s on the wall clock")
        self.assertGreaterEqual(wall_stats["timeouts"], 2, wall_stats)
        self.assertLessEqual(
            wall_stats["timeouts"],
            10,
            f"the animating loopback woke too often (one wake a boundary was wanted): {wall_stats}",
        )

        # The clock a line steps: nothing is due until a line says so, so no wake at all.
        step_stats, step_before, step_after = counted(stepped=True, wait_s=0.8)
        self.assertEqual(step_before, step_after, "a stepped clock does not move without a tick")
        self.assertEqual(step_stats["timeouts"], 0, step_stats)


if __name__ == "__main__":
    unittest.main(verbosity=2)
