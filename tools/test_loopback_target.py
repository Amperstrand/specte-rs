#!/usr/bin/env python3
"""The `loopback` target of the keywords: the Rust device application on the host.

  .venv/bin/python tools/test_loopback_target.py                           # the fake device only
  SPECTE_LOOPBACK=<built example> .venv/bin/python tools/test_loopback_target.py   # and the example

No cargo is needed for the first form: a fake device speaks the lines of the example over its
standard input and output, as the log of a run of the example shows them (the banner, a screen
event per screen with its sequence number, an acknowledgement per command that carries the
sequence number of its screen, the answer of a host request, and the end on `!wipe`). It does
what the example does on a wipe two ways: `!wipe` answers, says that the device starts over and
ends the process, while Confirm on the prompt of the device settings starts the session over in
place, the same process going on. The second form runs the same first steps on the example the
gate's step "Loopback:" built (`SPECTE_LOOPBACK`); without the variable those tests are skipped
with that reason, as the files that need the oracle are in mode `quick`.
"""
from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from specter_harness import device, loopback  # noqa: E402

MNEMONIC = "abandon " * 11 + "about"
_STORIES = json.loads((Path(__file__).resolve().parents[1] / "spec/stories/legacy_v1.json").read_text())["stories"]
SIGN = next(st for st in next(x for x in _STORIES if x["id"] == "host.sign_cancel")["steps"]
            if st.get("action") == "host")["request"]  # the story's own vector, whole
REAL_BINARY = os.environ.get("SPECTE_LOOPBACK")  # what the gate's step "Loopback:" built

# The fake device: the lines the example writes, read from the lines it is sent. The sequence
# number goes up by one per screen and per command, as the example's does.
FAKE = r'''
import base64, json, os, sys
seq = 0
state = "choose"
card = [a for a in sys.argv[1:] if a.startswith("--sd=")]
def say(text):
    print(text, flush=True)
def line(obj):
    say(json.dumps(obj))
def screen(title, template, buttons=(), popup=False, note=None):
    global seq
    seq += 1
    line({"event": "screen", "seq": seq, "screen": title.split("\n")[0][:20] + "Screen", "template": template,
          "title": title, "note": note, "popup": popup, "buttons": [{"text": t, "key": True} for t in buttons]})
def ack(cmd, ok=True, error=None, **more):
    line({"event": "ack", "cmd": cmd, "ok": ok, "error": error, "seq": seq, **more})
MENU = ("What do you want to do?", "menu", ["Wallets", "Master public keys", "Settings"])
PIN = ("Choose your PIN code", "pin", ["Next \uf054", "0", "1", "2"], False,
       "Remember these words,they will stay the same on this device.")
say("specte-device loopback: a device that is all console; console up")
screen(*PIN)
for raw in sys.stdin:
    text = raw.strip()
    if not text:
        continue
    if text == "!wipe":
        ack("wipe", wiping=True)
        say("(the device starts over; this loopback ends here)")
        sys.exit(0)
    if text == "!identity":
        line({"event": "identity", "board": "fake-loopback", "wallet": True, "spec": "fake", "sd": bool(card)})
        continue
    if text == "!status":
        line({"event": "status", "screen": state, "sd": bool(card), "seq": seq, "template": state})
        continue
    if text == "!fb":
        # one line of two black pixels, run-length coded: n, then the four bytes of the pixel
        line({"event": "fb", "w": 2, "lines": 1, "pitch": 8, "bpp": 4, "pf": "ARGB8888", "bg": "000000", "parts": 1})
        line({"event": "fb", "part": 1, "data": base64.b64encode(bytes([2, 0, 0, 0, 0])).decode()})
        ack("fb", parts=1)
        continue
    cmd = json.loads(text)
    name = cmd.get("cmd")
    if name == "screen":
        screen(*PIN) if state == "choose" else screen(*MENU)
        ack(name)
    elif name == "pin" and state == "choose" and cmd.get("value") == "1234":
        state = "confirm"
        screen("Confirm your PIN code", "pin", ["Next \uf054", "0", "1", "2"])
        ack(name)
    elif name == "pin" and state == "confirm" and cmd.get("value") == "1234":
        state = "menu"
        screen(*MENU)
        ack(name)
    elif name == "click" and state == "menu" and cmd.get("text") == "Settings":
        state = "settings"
        screen("Device settings", "menu", ["Wipe the device", "\uf053 Back"])
        ack(name)
    elif name == "click" and state == "settings" and cmd.get("text") == "Wipe the device":
        state = "wipe"
        screen("Wiping the device will erase everything in the internal storage!", "prompt", ["Cancel", "Confirm"])
        ack(name)
    elif name == "click" and state == "wipe" and cmd.get("text") == "Confirm":
        # in place: the session starts over, the process goes on (the example's own way)
        state = "choose"
        seq += 1
        screen(*PIN)
        ack(name)
    elif name == "host" and cmd.get("request") == "fingerprint":
        line({"event": "host", "seq": seq, "result": "73c5da0a"})
        ack(name)
    elif name == "host" and cmd.get("request") == "refuse-me":
        ack(name, False, "Device is busy")
    elif name == "host" and "confirm" in cmd:
        # driven by the device: every screen on the way, the answer, then the acknowledgement
        screen("Inputs:\n0.98999026 tBTC\nfrom \"Default\"", "transaction", ["Cancel", "Confirm"], popup=True)
        line({"event": "host", "seq": seq, "result": "error: User cancelled"})
        screen(*MENU)
        ack(name)
    elif name == "host":
        # waits for the user: the screen, the acknowledgement of the command, and the answer
        # only once `before_response` has tapped
        state = "host"
        screen("Inputs:\n0.98999026 tBTC\nfrom \"Default\"", "transaction", ["Cancel", "Confirm"], popup=True)
        ack(name)
    elif name == "click" and state == "host" and cmd.get("text") == "Cancel":
        state = "menu"
        line({"event": "host", "seq": seq, "result": "error: User cancelled"})
        screen(*MENU)
        ack(name)
    else:
        ack(name, False, "unknown command" if name not in ("click", "pin") else "no button with text %r" % cmd.get("text"))
'''

MENU_BUTTONS = ["Wallets", "Master public keys", "Settings"]


def _write_fake(folder: Path) -> Path:
    fake = folder / "fake-loopback.py"
    fake.write_text(f"#!{sys.executable}\n" + FAKE)
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    return fake


class _WithFake(unittest.TestCase):
    """A session on the fake device, with the program named the way the gate names the example."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="loopback-target-")
        self.folder = Path(self._tmp.name)
        self.fake = _write_fake(self.folder)
        self.sessions: list[device.DeviceSession] = []
        patcher = mock.patch.dict(os.environ, {"SPECTE_LOOPBACK": str(self.fake)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(self._close)

    def _close(self) -> None:
        for s in self.sessions:
            s.close()

    def session(self, **kw) -> device.DeviceSession:
        s = device.DeviceSession(target="loopback", artifacts=self.folder / "artifacts", **kw)
        self.sessions.append(s)
        return s

    @staticmethod
    def backend(s: device.DeviceSession) -> loopback.LoopbackDevice:
        assert isinstance(s._backend, loopback.LoopbackDevice)
        return s._backend


class TheTarget(_WithFake):
    def test_boots_to_the_first_screen_and_says_what_it_is(self) -> None:
        s = self.session()
        dev = self.backend(s)
        ev = s.current_screen()
        self.assertEqual((ev["title"], ev["template"]), ("Choose your PIN code", "pin"))
        self.assertEqual(dev.identity["board"], "fake-loopback")
        self.assertEqual(dev.status()["sd"], False)
        self.assertEqual(dev.starts, 1)
        self.assertFalse(dev.exited())

    def test_pin_flow_and_the_story_trace(self) -> None:
        s = self.session()
        s.enter_pin("1234")
        ev = s.wait_screen(title="Confirm your PIN code")
        self.assertEqual(ev["template"], "pin")
        s.enter_pin("1234")
        ev = s.wait_screen(title="What do you want to do?")
        self.assertEqual([b["text"] for b in ev["buttons"]], MENU_BUTTONS)
        s.click("Settings")
        self.assertEqual(s.wait_screen(title="Device settings")["template"], "menu")
        kinds = [(st["step"], st.get("kind") or st.get("title")) for st in s.trace.steps]
        self.assertEqual(kinds, [("action", "pin"), ("screen", "Confirm your PIN code"), ("action", "pin"),
                                 ("screen", "What do you want to do?"), ("action", "click"), ("screen", "Device settings")])
        # a command the device refuses is an assertion that names the command and the reason
        with self.assertRaisesRegex(AssertionError, "rejected command .*'cmd': 'set'.*unknown command"):
            s.set_value("x")

    def test_host_request_tapped_by_the_harness(self) -> None:
        """The keyword's way: no label, the harness taps. The device acknowledges the command when
        the request begins and answers once tapped; the answer reaches the keyword although the
        wait for the popup's end went through the same console."""
        s = self.session()
        self.assertEqual(s.host_query("fingerprint"), b"73c5da0a")
        seen: list[dict] = []

        def confirm() -> None:
            ev = s.wait_screen(timeout=5, popup=True)
            seen.append(ev)
            s.click("Cancel")
            # what Host Request And Confirm does after a tap: looks for a popup that follows
            with self.assertRaises(AssertionError):
                s.wait_screen(timeout=0.1, popup=True, after_seq=ev["seq"])
            s.current_screen()

        began = time.monotonic()
        self.assertEqual(s.host_query(SIGN, confirm=confirm), b"error: User cancelled")
        self.assertLess(time.monotonic() - began, 5)
        self.assertEqual(seen[0]["template"], "transaction")
        self.assertEqual(s.usb.last_ack["ok"], True)

    def test_host_request_driven_by_the_device(self) -> None:
        """The story tool's way: a label, the device taps itself; unchanged by the target."""
        s = self.session()
        s.usb.label = "Cancel"
        self.assertEqual(s.host_query(SIGN), b"error: User cancelled")

    def test_host_request_refused_is_empty_with_its_acknowledgement(self) -> None:
        s = self.session()
        self.assertEqual(s.host_query("refuse-me"), b"")
        self.assertEqual(s.usb.last_ack["ok"], False)
        self.assertEqual(s.usb.last_ack["error"], "Device is busy")

    def test_wipe_command_restarts_the_device_under_the_one_console(self) -> None:
        s = self.session()
        dev = self.backend(s)
        s.enter_pin("1234")
        s.wait_screen(title="Confirm your PIN code")
        old = dev.proc
        last = s._marker()
        s.gui.send_line("!wipe")
        ev = s.wait_screen(title="Choose your PIN code", timeout=10)
        self.assertEqual(dev.starts, 2)
        self.assertIsNotNone(old.poll())
        self.assertIsNot(dev.proc, old)
        self.assertFalse(dev.exited())
        self.assertGreater(ev["seq"], last)
        seqs = [e["seq"] for e in s.gui.trace if e.get("event") == "screen"]
        self.assertEqual(seqs, sorted(set(seqs)))
        self.assertEqual(s.current_screen()["title"], "Choose your PIN code")

    def test_wipe_through_the_ui_goes_on_in_place(self) -> None:
        """Confirm on the prompt of the device settings: the session starts over, the process
        does not end, and no device is started again."""
        s = self.session()
        dev = self.backend(s)
        s.enter_pin("1234")
        s.wait_screen(title="Confirm your PIN code")
        s.enter_pin("1234")
        s.wait_screen(title="What do you want to do?")
        s.click("Settings")
        s.click("Wipe the device")
        self.assertEqual(s.wait_screen(screen="prompt")["template"], "prompt")
        s.click("Confirm")
        self.assertEqual(s.wait_screen(title="Choose your PIN code")["title"], "Choose your PIN code")
        self.assertEqual(dev.starts, 1)
        self.assertFalse(dev.exited())

    def test_card_copy_per_device_and_the_log_on_stop(self) -> None:
        seed = self.folder / "card.img"
        seed.write_bytes(b"FAT" + b"\0" * 97)
        with mock.patch.dict(os.environ, {"SPECTE_LOOPBACK_SD": str(seed)}):
            s = self.session()
        dev = self.backend(s)
        given = next(a for a in dev.proc.args if a.startswith("--sd="))[5:]
        self.assertNotEqual(given, str(seed))
        self.assertEqual(Path(given).read_bytes(), seed.read_bytes())
        self.assertEqual(dev.identity["sd"], True)
        card = Path(given)
        s.close()
        self.sessions.remove(s)
        self.assertFalse(card.exists())
        log = (self.folder / "artifacts" / "loopback.log").read_text()
        self.assertIn("specte-device loopback: a device that is all console; console up", log)
        self.assertIn('"event": "identity"', log)

    def test_screenshots_by_the_framebuffer_dump(self) -> None:
        s = self.session(screenshots=True)
        path = s.capture("first")
        self.assertEqual(path.name, "first.png")
        self.assertEqual(path.stat().st_size > 0, True)

    def test_stop_ends_the_device(self) -> None:
        s = self.session()
        proc = self.backend(s).proc
        s.close()
        self.sessions.remove(s)
        self.assertIsNotNone(proc.poll())
        self.assertIsNone(s._backend)

    def test_the_example_is_built_for_the_host_with_the_lock(self) -> None:
        meta = json.dumps({"target_directory": "/t"})
        runs: list[list[str]] = []

        def run(cmd, **kw):
            runs.append(cmd)
            if cmd[0] == "cargo":
                self.assertEqual(kw.get("cwd"), loopback.BOARD)
            return mock.Mock(stdout=f"host: x86_64-unknown-linux-gnu\n" if cmd[0] == "rustc" else meta)

        binary = Path("/t/x86_64-unknown-linux-gnu/debug/examples/loopback")
        with mock.patch.object(loopback.subprocess, "run", run), \
                mock.patch.object(loopback.Path, "is_file", lambda self: self == binary):
            self.assertEqual(loopback.build_loopback(), binary)
        self.assertEqual(runs[1][:8], ["cargo", "build", "--locked", "-q", "-p", "specte-device", "--example", "loopback"])
        self.assertEqual(runs[1][8:], ["--target", "x86_64-unknown-linux-gnu"])

    def test_built_here_when_no_program_is_named(self) -> None:
        """No SPECTE_LOOPBACK (or an empty one): the example is built, and the device is that."""
        with mock.patch.dict(os.environ, {"SPECTE_LOOPBACK": ""}), \
                mock.patch.object(loopback, "build_loopback", return_value=self.fake) as build:
            s = self.session()
        build.assert_called_once_with()
        self.assertEqual(s._backend.binary, self.fake)
        self.assertEqual(s.current_screen()["template"], "pin")

    def test_the_unknown_target_names_it(self) -> None:
        with self.assertRaisesRegex(ValueError, "spec, legacy_sim, serial, loopback"):
            device.DeviceSession(target="board", artifacts=self.folder / "artifacts")


class TheExample(unittest.TestCase):
    """The example the gate built (`SPECTE_LOOPBACK`): the same first steps on the real wallet."""

    @classmethod
    def setUpClass(cls) -> None:
        if not REAL_BINARY:
            raise unittest.SkipTest("skipped, because SPECTE_LOOPBACK names no example built for the host")
        cls.binary = REAL_BINARY

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="loopback-example-")
        self.addCleanup(self._tmp.cleanup)
        patcher = mock.patch.dict(os.environ, {"SPECTE_LOOPBACK": self.binary})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.session = device.DeviceSession(target="loopback", artifacts=Path(self._tmp.name))
        self.addCleanup(self.session.close)

    def test_the_wallet_behind_the_example(self) -> None:
        dev = self.session._backend
        self.assertEqual(dev.identity["board"], "loopback")
        self.assertEqual(dev.identity["wallet"], True)
        self.assertRegex(dev.identity["spec"], r"^[0-9a-f]{40}$")  # the legacy commit its spec names

    def test_recover_then_a_signing_refused_by_the_user(self) -> None:
        """The first steps of `onboarding.recover` and of `host.sign_cancel`, the keyword's way."""
        s = self.session
        for _ in range(2):
            s.enter_pin("1234")
            s.wait_screen(timeout=10)
        s.click("Enter recovery phrase")
        self.assertEqual(s.wait_screen(title="Enter your recovery phrase")["template"], "mnemonic_recover")
        s.enter_mnemonic(MNEMONIC)
        s.click("<DONE>")
        s.wait_screen(title="What do you want to do?")
        self.assertEqual(s.host_query("fingerprint"), b"73c5da0a")

        def refuse() -> None:
            ev = s.wait_screen(timeout=10, popup=True)
            self.assertTrue(ev["title"].startswith("Inputs:"))
            s.click("Cancel")

        began = time.monotonic()
        self.assertEqual(s.host_query(SIGN, confirm=refuse), b"error: User cancelled")
        self.assertLess(time.monotonic() - began, 10)

    def test_wipe_command_restarts_the_example(self) -> None:
        s = self.session
        dev = s._backend
        old = dev.proc
        last = s._marker()
        s.gui.send_line("!wipe")
        ev = s.wait_screen(title="Choose your PIN code", timeout=20)
        self.assertIsNotNone(old.poll())
        self.assertEqual(dev.starts, 2)
        self.assertGreater(ev["seq"], last)
        self.assertEqual(s.current_screen()["template"], "pin")


if __name__ == "__main__":
    unittest.main(verbosity=2)
