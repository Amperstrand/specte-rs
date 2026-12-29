#!/usr/bin/env python3
"""The `browser` target of the keywords: the legacy firmware in the web simulator's browser build.

  .venv/bin/python tools/test_browser_target.py                       # the fake bridge only
  SPECTER_WEB_SIMULATOR=<built checkout> .venv/bin/python tools/test_browser_target.py
                                                                        # and the real build

No browser and no build are needed for the first form: a fake bridge speaks the contract of the
web simulator's web/tools/trace-bridge.mjs (one line of ports on stdout, then the unix simulator's
GUI and USB protocols on two TCP ports of 127.0.0.1) from a checkout made of the files the target
looks for. The second form runs the same first steps on the real build; without the variable
those tests are skipped with that reason. The generated trace console is checked here too: it
comes from trace_sim.py (gen_trace_browser.py), and when a checkout is named its committed copy
must be what the generator writes.
"""
from __future__ import annotations

import hashlib
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy_sim"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from specter_harness import browser, device  # noqa: E402
from specter_harness.expectations import snapshot_template  # noqa: E402
import gen_trace_browser  # noqa: E402

MNEMONIC = "abandon " * 11 + "about"
REAL = os.environ.get("SPECTER_WEB_SIMULATOR")
ARTIFACTS = ("micropython.wasm", "micropython.js", "micropython.data")

# The fake bridge: the contract, with a device of two screens behind it.
FAKE = r'''
import json, socket, sys, threading
seq = 0
state = "choose"
def serve(sock, on_line):
    def run():
        global seq
        conn, _ = sock.accept(); buf = b""
        def say(obj): conn.sendall((json.dumps(obj) + "\r\n").encode())
        say({"event": "console", "text": "[trace] console up"})
        seq += 1; say({"event": "screen", "seq": seq, "screen": "PinScreen", "title": "Choose your PIN code", "buttons": [{"text": "0"}, {"text": "Next \uf054"}]})
        while True:
            data = conn.recv(4096)
            if not data: return
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1); line = line.strip()
                if not line: continue
                on_line(line, say)
    threading.Thread(target=run, daemon=True).start()
gui = socket.socket(); gui.bind(("127.0.0.1", 0)); gui.listen(1)
usb = socket.socket(); usb.bind(("127.0.0.1", 0)); usb.listen(1)
def gui_line(line, say):
    global seq, state
    if line.startswith(b"!"):
        say({"event": "status", "seq": seq, "screen": state}); return
    cmd = json.loads(line); name = cmd.get("cmd")
    if name == "identity":
        say({"event": "identity", "code": "frozen", "specter": "specter.py", "commit": "unknown", "boot": {}, "sd": "present", "bridge": "browser-trace"})
    elif name == "screen":
        seq += 1
        title = {"choose": "Choose your PIN code", "confirm": "Confirm your PIN code"}.get(state, "What do you want to do?")
        say({"event": "screen", "seq": seq, "screen": "PinScreen" if state != "menu" else "Menu", "title": title, "buttons": [{"text": "0"}]})
    elif name == "pin" and state == "choose":
        state = "confirm"; seq += 1
        say({"event": "screen", "seq": seq, "screen": "PinScreen", "title": "Confirm your PIN code", "buttons": [{"text": "0"}]})
    elif name == "pin":
        state = "menu"; seq += 1
        say({"event": "screen", "seq": seq, "screen": "Menu", "title": "What do you want to do?", "buttons": [{"text": "Wallets"}, {"text": "Settings"}]})
    say({"event": "ack", "cmd": name, "ok": True, "error": None, "seq": seq})
def usb_run():
    while True:   # the harness probes the port before it connects: a connection is not the one
        conn, _ = usb.accept(); buf = b""
        while True:
            data = conn.recv(4096)
            if not data: break
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                conn.sendall(b"ACK\r\n"); conn.sendall(b"73c5da0a\r\n")
serve(gui, gui_line)
threading.Thread(target=usb_run, daemon=True).start()
print(json.dumps({"gui": gui.getsockname()[1], "usb": usb.getsockname()[1], "http": 1}), flush=True)
if "--log" in sys.argv:   # the bridge keeps a log of what it saw
    with open(sys.argv[sys.argv.index("--log") + 1], "a") as log:
        log.write(json.dumps({"dir": "device", "line": "[trace] console up"}) + "\n")
threading.Event().wait()
'''

BUILD_INFO = {"source": {"repository": "cryptoadvance/specter-diy", "commit": "d" * 40},
              "simulator": {"repository": "Amperstrand/specter-diy-web-simulator", "commit": "b" * 40},
              "toolchain": "Emscripten 3.1.74", "firmware_version": "1.10.5",
              "artifact_set_sha256": "0" * 64}


def _checkout(folder: Path, build: bool = True) -> Path:
    """A checkout of the web simulator as the target sees it: the page, the bridge, playwright's
    package, and the build that current.json names."""
    (folder / "web" / "tools").mkdir(parents=True)
    (folder / "web" / "node_modules" / "playwright").mkdir(parents=True)
    (folder / "web" / "index.html").write_text("<html></html>")
    (folder / "web" / "node_modules" / "playwright" / "package.json").write_text('{"name": "playwright"}')
    (folder / "web" / "tools" / "trace-bridge.mjs").write_text("// the fake stands in for this")
    if build:
        (folder / "web" / "browser").mkdir()
        (folder / "web" / "browser" / "current.json").write_text(json.dumps({"build": "builds/x/", "version": "v"}))
        (folder / "web" / "builds" / "x").mkdir(parents=True)
        (folder / "web" / "builds" / "x" / "build-info.json").write_text(json.dumps(BUILD_INFO))
        for name in ARTIFACTS:
            (folder / "web" / "builds" / "x" / name).write_bytes(name.encode())
    return folder


class _WithFake(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="browser-target-")
        self.addCleanup(self._tmp.cleanup)
        self.folder = Path(self._tmp.name)
        self.checkout = _checkout(self.folder / "sim")
        self.fake = self.folder / "fake-bridge.py"
        self.fake.write_text("#!" + sys.executable + "\n" + FAKE)
        self.sessions: list = []
        self.addCleanup(self._close)

    def _close(self) -> None:
        for s in self.sessions:
            s.close()

    def sim(self, **kw) -> browser.BrowserSim:
        sim = browser.BrowserSim(self.checkout, bridge=self.fake, node=sys.executable,
                                 log_path=self.folder / "browser.log", **kw)
        self.sessions.append(sim)
        return sim

    def session(self, **kw) -> device.DeviceSession:
        with mock.patch.dict(os.environ, {"SPECTER_WEB_SIMULATOR": str(self.checkout)}), \
                mock.patch.object(browser, "default_simulator_root", return_value=self.checkout), \
                mock.patch.object(browser.BrowserSim, "command",
                                  lambda me: [sys.executable, str(self.fake), "--web", "."]):
            s = device.DeviceSession(target="browser", artifacts=self.folder / "artifacts", **kw)
        self.sessions.append(s)
        return s


class TheTarget(_WithFake):
    def test_boots_and_reads_the_build_identity(self) -> None:
        s = self.session()
        sim = s._backend
        info = sim.identity_info
        self.assertEqual((info["code"], info["bridge"], info["sd"]), ("frozen", "browser-trace", "present"))
        self.assertEqual(info["application"]["commit"], "d" * 40)
        self.assertEqual(info["simulator"]["commit"], "b" * 40)
        self.assertEqual(info["artifacts"]["micropython.wasm"], hashlib.sha256(b"micropython.wasm").hexdigest())
        self.assertEqual(info["toolchain"], "Emscripten 3.1.74")
        self.assertEqual(s.current_screen()["title"], "Choose your PIN code")

    def test_pin_flow_and_the_story_trace(self) -> None:
        """As the keyword walks: after an action the screen it showed is re-read (the legacy's way:
        the screen comes before the acknowledgement, and the marker rises to it)."""
        s = self.session()

        def shown() -> dict:
            try:
                return s.wait_screen(timeout=2)
            except AssertionError:
                return s.current_screen(timeout=5)

        s.enter_pin("1234")
        self.assertEqual(snapshot_template(shown()), "pin")
        self.assertEqual(s.current_screen()["title"], "Confirm your PIN code")
        s.enter_pin("1234")
        self.assertEqual(snapshot_template(shown()), "menu")
        kinds = [(st["step"], st.get("kind") or st.get("title")) for st in s.trace.steps]
        self.assertEqual([k for k in kinds if k[0] == "action"], [("action", "pin"), ("action", "pin")])
        self.assertEqual(kinds[-1][1], "What do you want to do?")

    def test_host_request_through_the_usb_port(self) -> None:
        """The USB channel connects lazily to the bridge's second port, as to the simulator's."""
        s = self.session()
        self.assertFalse(s.usb.connected)
        self.assertEqual(s.host_query("fingerprint"), b"73c5da0a")
        self.assertTrue(s.usb.connected)

    def test_stop_ends_the_bridge_and_keeps_the_logs(self) -> None:
        s = self.session()
        sim = s._backend
        proc = sim.proc
        self.assertIsNone(proc.poll())
        s.close()
        self.sessions.remove(s)
        self.assertIsNotNone(proc.poll())
        self.assertIn("[trace] console up", (self.folder / "artifacts" / "browser.log.bridge").read_text())

    def test_what_is_missing_is_named(self) -> None:
        _checkout(self.folder / "empty", build=False)
        with self.assertRaisesRegex(RuntimeError, r"a build .*is missing: .*current\.json"):
            browser.BrowserSim(self.folder / "empty", bridge=self.fake).start()

    def test_no_simulator_named(self) -> None:
        with mock.patch.dict(os.environ, {"SPECTER_WEB_SIMULATOR": ""}), \
                mock.patch.object(browser.BrowserSim, "command", return_value=[sys.executable, str(self.fake)]):
            with self.assertRaisesRegex(RuntimeError, "SPECTER_WEB_SIMULATOR"):
                browser.BrowserSim().start()

    def test_without_a_card_the_bridge_is_told(self) -> None:
        commands = []
        with mock.patch.object(browser.BrowserSim, "command", lambda me: commands.append(me.sd) or []):
            browser.BrowserSim(self.checkout, bridge=self.fake, sd=False).command()
            browser.BrowserSim(self.checkout, bridge=self.fake).command()
        self.assertEqual(commands, [False, True])

    def test_the_bridge_log_path_is_absolute(self) -> None:
        """The bridge runs in the checkout's web/: a log path relative to the harness's cwd
        would be one it cannot write (its logger is silent about that)."""
        sim = browser.BrowserSim(self.checkout, bridge=self.fake, log_path=Path("artifacts/browser.log"))
        argv = sim.argv()
        self.assertTrue(Path(argv[argv.index("--log") + 1]).is_absolute())


class TheGeneratedConsole(unittest.TestCase):
    def test_it_is_the_launcher_s_with_the_bridge_transport(self) -> None:
        text, facts = gen_trace_browser.generate()
        self.assertIn("class TraceGUI(SpecterGUI):", text)
        self.assertIn('TRACE_IN = "/bridge/trace-in.bin"', text)
        self.assertIn("gui.specter.SpecterGUI = TraceGUI", text)
        self.assertIn('"bridge": "browser-trace"', text)
        self.assertNotIn("os.getenv(", text)              # the debug flag is a constant here
        self.assertNotIn("sys.exit(1)", text)             # no reset: quit is refused
        self.assertIn("async def bridge_loop(self):", text)   # the loop reads /bridge, not a socket
        self.assertIn("_read_in()", text)
        self.assertEqual(facts["debug"], 9)
        compile(text, "browser_trace.py", "exec")

    @unittest.skipUnless(REAL, "skipped, because SPECTER_WEB_SIMULATOR names no checkout")
    def test_the_committed_copy_is_what_the_generator_writes(self) -> None:
        text, _ = gen_trace_browser.generate()
        runtime = Path(REAL) / "web" / "browser" / "runtime"
        self.assertEqual((runtime / "browser_trace.py").read_text(), text)
        self.assertEqual((runtime / "trace-boot.py").read_text(), gen_trace_browser.BOOT)


class TheBuild(unittest.TestCase):
    """The real build (SPECTER_WEB_SIMULATOR): the first steps of the stories, the keyword's way."""

    @classmethod
    def setUpClass(cls) -> None:
        if not REAL:
            raise unittest.SkipTest("skipped, because SPECTER_WEB_SIMULATOR names no checkout")

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="browser-build-")
        self.addCleanup(self._tmp.cleanup)
        with mock.patch.dict(os.environ, {"SPECTER_WEB_SIMULATOR": REAL}):
            self.session = device.DeviceSession(target="browser", artifacts=Path(self._tmp.name))
        self.addCleanup(self.session.close)

    def test_recover_then_a_signing_refused_by_the_user(self) -> None:
        s = self.session
        for _ in range(2):
            s.enter_pin("1234")
            s.wait_screen(timeout=20)
        s.click("Enter recovery phrase")
        self.assertEqual(snapshot_template(s.wait_screen(title="Enter your recovery phrase")), "mnemonic_recover")
        s.enter_mnemonic(MNEMONIC)
        s.click("\uf00c Done")
        s.wait_screen(title="What do you want to do?")
        self.assertEqual(s.host_query("fingerprint"), b"73c5da0a")
        request = next(st for st in next(x for x in json.loads((Path(__file__).resolve().parents[1] /
                      "spec/stories/legacy_v1.json").read_text())["stories"] if x["id"] == "host.sign_cancel")["steps"]
                       if st.get("action") == "host")["request"]

        def refuse() -> None:
            ev = s.wait_screen(timeout=20, popup=True)
            self.assertTrue(ev["title"].startswith("Inputs:"))
            s.click("Cancel")

        began = time.monotonic()
        self.assertEqual(s.host_query(request, confirm=refuse), b"error: User cancelled")
        self.assertLess(time.monotonic() - began, 20)

    def test_the_identity_names_the_firmware_and_the_artifacts(self) -> None:
        info = self.session._backend.identity_info
        self.assertEqual(info["code"], "frozen")
        self.assertEqual(info["application"]["repository"], "cryptoadvance/specter-diy")
        self.assertEqual(len(info["application"]["commit"]), 40)
        self.assertEqual(set(info["artifacts"]), set(ARTIFACTS))

    def test_wipe_confirm_leaves_the_device_silent(self) -> None:
        """The one story the browser build fails today: its wipe is the hardware's (umount of
        /flash, pyb.Flash, then pyb.hard_reset), none of which the runtime has, and after Confirm
        the device answers nothing more. Turned into the reboot's test when the fork gives the
        page one (ops #562)."""
        s = self.session
        for _ in range(2):
            s.enter_pin("1234")
            s.wait_screen(timeout=20)
        s.click("Enter recovery phrase")
        s.wait_screen(title="Enter your recovery phrase")
        s.enter_mnemonic(MNEMONIC)
        s.click("\uf00c Done")
        s.wait_screen(title="What do you want to do?")
        s.click("Settings")
        s.click("Device settings")
        s.click("Wipe the device")
        self.assertEqual(snapshot_template(s.wait_screen(screen="prompt")), "prompt")
        s.gui.send_line(json.dumps({"cmd": "click", "text": "Confirm"}))
        with self.assertRaises(TimeoutError):
            s.gui.command({"cmd": "screen"}, timeout=5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
