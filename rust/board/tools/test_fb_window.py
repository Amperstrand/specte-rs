#!/usr/bin/env python3
"""Independent tests for the desktop framebuffer window (`examples/window.rs`).

  .venv/bin/python rust/board/tools/test_fb_window.py

Runs under a private Xvfb display:
1. Starts `window --dump DIR`, drives it via stdin (`digits 1234`, `pin 1234`), and compares
   the dumped PNG pixel-for-pixel with `tools/fb.py --loopback` for the same state.
2. When `xdotool` is installed, sends a mouse click to the window and verifies that the
   pointer events (`down`, `up` with `tap: true`) reach `Session::touch` and appear on the
   console log.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
BOARD = HERE.parent


def pick_free_display(start: int = 90, limit: int = 120) -> str:
    for num in range(start, limit):
        if not Path(f"/tmp/.X11-unix/X{num}").exists() and not Path(f"/tmp/.X{num}-lock").exists():
            return f":{num}"
    raise RuntimeError(f"no free X display in :{start}..:{limit - 1}")


def cargo_target_dir() -> Path:
    """Where cargo builds for this crate, asked of cargo itself.

    `CARGO_TARGET_DIR` when it is set, and otherwise what a config says: `build.target-dir`
    of a config above this tree too (`~/.cargo/config.toml` on a shared host pins it), which
    a guess of `rust/board/target` does not see: the build then says `Finished` where the
    binary is not looked for (#298).
    """
    done = subprocess.run(
        ["cargo", "metadata", "--format-version", "1", "--no-deps"],
        cwd=BOARD,
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return Path(json.loads(done.stdout)["target_directory"])


def read_until_event(proc: subprocess.Popen, event_name: str, timeout: float = 10.0) -> list[dict]:
    deadline = time.monotonic() + timeout
    events: list[dict] = []
    assert proc.stdout is not None
    while time.monotonic() < deadline:
        line = proc.stdout.readline()
        if not line:
            break
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        events.append(ev)
        if ev.get("event") == event_name:
            return events
    raise AssertionError(f"timed out waiting for event {event_name!r}; got {events!r}")


class FramebufferWindowTest(unittest.TestCase):
    xvfb: subprocess.Popen | None = None
    display: str = ""
    window_bin: str = ""
    loopback_bin: str = ""

    @classmethod
    def setUpClass(cls) -> None:
        if shutil.which("Xvfb") is None:
            raise unittest.SkipTest("Xvfb not installed")
        cls.display = pick_free_display()
        cls.xvfb = subprocess.Popen(
            ["Xvfb", cls.display, "-screen", "0", "1280x1024x24", "-nolisten", "tcp"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.5)
        if cls.xvfb.poll() is not None:
            raise RuntimeError(f"Xvfb failed to start on {cls.display}")

        cls.window_bin = os.environ.get("SPECTE_WINDOW", "")
        cls.loopback_bin = os.environ.get("SPECTE_LOOPBACK", "")
        if not cls.window_bin or not cls.loopback_bin:
            target_dir = cargo_target_dir()
            subprocess.run(
                [
                    "cargo",
                    "build",
                    "--target",
                    "x86_64-unknown-linux-gnu",
                    "-p",
                    "specte-device",
                    "--example",
                    "loopback",
                    "--example",
                    "window",
                ],
                cwd=BOARD,
                check=True,
            )
            examples = Path(target_dir) / "x86_64-unknown-linux-gnu" / "debug" / "examples"
            cls.window_bin = cls.window_bin or str(examples / "window")
            cls.loopback_bin = cls.loopback_bin or str(examples / "loopback")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.xvfb is not None:
            cls.xvfb.terminate()
            try:
                cls.xvfb.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.xvfb.kill()
                cls.xvfb.wait(timeout=5)
            cls.xvfb = None

    def test_dumped_png_matches_loopback_fb_pixel_for_pixel(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            dump_dir = tmp_path / "dump"
            fb_png = tmp_path / "loopback.png"
            env = {**os.environ, "DISPLAY": self.display}

            proc = subprocess.Popen(
                [self.window_bin, "regtest", "--scale", "2", "--dump", str(dump_dir)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
            )
            try:
                read_until_event(proc, "screen")
                assert proc.stdin is not None
                for cmd in (
                    '{"cmd":"digits","value":"1234"}',
                    '{"cmd":"pin","value":"1234"}',
                    '{"cmd":"pin","value":"1234"}',
                ):
                    proc.stdin.write(cmd + "\n")
                    proc.stdin.flush()
                    read_until_event(proc, "ack")
                proc.stdin.close()
                rc = proc.wait(timeout=10)
                stderr = proc.stderr.read() if proc.stderr else ""
                self.assertEqual(rc, 0, f"window exited {rc}: {stderr}")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)

            frames = sorted(dump_dir.glob("frame-*.png"))
            self.assertGreaterEqual(len(frames), 2, f"expected >=2 dumped frames, got {frames}")
            window_png = frames[-1]

            fb_env = {**os.environ, "SPECTE_LOOPBACK": self.loopback_bin}
            subprocess.run(
                [
                    sys.executable,
                    str(HERE / "fb.py"),
                    "--loopback",
                    "--out",
                    str(fb_png),
                    '{"cmd":"digits","value":"1234"}',
                    '{"cmd":"pin","value":"1234"}',
                    '{"cmd":"pin","value":"1234"}',
                ],
                env=fb_env,
                check=True,
                capture_output=True,
                text=True,
            )

            win_img = Image.open(window_png).convert("RGB")
            fb_img = Image.open(fb_png).convert("RGB")
            self.assertEqual(win_img.size, (480, 800))
            self.assertEqual(fb_img.size, (480, 800))
            self.assertEqual(
                win_img.tobytes(),
                fb_img.tobytes(),
                f"pixel mismatch between {window_png} and {fb_png}",
            )

    def test_xdotool_click_reaches_touch_seam(self) -> None:
        if shutil.which("xdotool") is None:
            self.skipTest("xdotool not installed")

        env = {**os.environ, "DISPLAY": self.display}
        proc = subprocess.Popen(
            [self.window_bin, "regtest", "--scale", "2"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        try:
            read_until_event(proc, "screen")

            wid = ""
            for _ in range(30):
                res = subprocess.run(
                    ["xdotool", "search", "--name", "specte-rs"],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                lines = [l.strip() for l in res.stdout.splitlines() if l.strip()]
                if lines:
                    wid = lines[-1]
                    break
                time.sleep(0.1)
            self.assertTrue(wid, "could not find specte-rs window via xdotool")

            # Click in the middle of the PIN keypad (panel ~(240, 480) -> window ~(120, 240) at scale 2)
            subprocess.run(
                [
                    "xdotool",
                    "mousemove",
                    "--window",
                    wid,
                    "120",
                    "240",
                    "mousedown",
                    "1",
                    "sleep",
                    "0.12",
                    "mouseup",
                    "1",
                ],
                env=env,
                check=True,
            )

            down_ev = read_until_event(proc, "pointer")
            up_ev = read_until_event(proc, "pointer")
            pointers = [e for e in down_ev + up_ev if e.get("event") == "pointer"]
            self.assertTrue(any(e.get("phase") == "down" for e in pointers), f"no down event in {pointers}")
            self.assertTrue(
                any(e.get("phase") == "up" and e.get("tap") is True for e in pointers),
                f"no tap up event in {pointers}",
            )

            assert proc.stdin is not None
            proc.stdin.close()
            rc = proc.wait(timeout=10)
            self.assertEqual(rc, 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
