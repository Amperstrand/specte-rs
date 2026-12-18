#!/usr/bin/env python3
"""The keyword that confirms a request of the host taps at each screen the request shows.

  .venv/bin/python tools/test_harness_confirm.py

No simulator is needed: a fake loopback device speaks the two protocols of the simulators,
the screen events of the GUI channel and the lines of the USB channel (request, `ACK`,
answer). The screens of a request are each shown for their own tap, as the legacy shows the
warning that no key is the device's and then the confirmation of the wallet
(`confirm_new_wallet`, src/apps/wallets/manager.py:671-681).
"""
from __future__ import annotations

import json
import socket
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from specter_harness import device, keywords, legacy_sim  # noqa: E402
from test_harness_waits import _FakeTraceSim, _legacy_session, _screen  # noqa: E402

REQUEST = "addwallet Foreign&wpkh([73c5da0a/84h/1h/0h]tpubDC5FSnBiZDMmhiuCmWAYsLwgLYrrT9rAqvTySfuCCrgsWz8wxMXUS9Tb9iVMvcRbvFcAHGkMD5Kx8koh4GquNGNTfohfk7pgjhaPCdXpoba/0/*)"
WARNING = ("Prompt", "Warning!", ["Cancel", "Confirm"])
WALLET = ("ConfirmWalletScreen", 'Add wallet "Foreign"?', ["Cancel", "Confirm"])
MENU = ("Menu", "What do you want to do?", ["Wallets", "Settings"])


class _FakeUsbSim(_FakeTraceSim):
    """The USB channel of the fake device: its lines are not JSON, as on the simulators."""

    def send_line(self, line: bytes) -> None:
        with self._send_lock:
            if self._conn is not None and not self._stop.is_set():
                try:
                    self._conn.sendall(line + b"\r\n")
                except OSError:
                    pass

    def _serve(self) -> None:
        self._srv.settimeout(2.0)
        try:
            conn, _ = self._srv.accept()
        except OSError:
            return
        self._conn = conn
        conn.settimeout(0.2)
        buf = b""
        try:
            while not self._stop.is_set():
                try:
                    chunk = conn.recv(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if line.strip():
                        self._handler(self, line.strip())
        finally:
            try:
                conn.close()
            except OSError:
                pass


class _FakeDevice:
    """Answers one request of the host with its popups, each for its own tap.

    A popup nobody taps is answered `error: Device is busy` after `watchdog` seconds, as the
    first Rust executor answered after sixty (`rust/sim`, deleted since: D16). The last tap is
    answered `answer`; `later` is a popup shown after that answer, as an alert that follows
    a request; `refused` is an answer given with no screen at all."""

    def __init__(self, popups, answer=b"success", later=None, refused=None, watchdog=0.4):
        self.popups = popups
        self.answer = answer
        self.later = later
        self.refused = refused
        self.watchdog = watchdog
        self.clicks: list[str] = []
        self.seq = 0
        self.opened = 0
        self.tapped = 0
        self._armed: threading.Timer | None = None
        self.gui = _FakeTraceSim(self._on_gui)
        self.usb = _FakeUsbSim(self._on_usb)

    def close(self) -> None:
        if self._armed is not None:
            self._armed.cancel()
        self.gui.close()
        self.usb.close()

    def _show(self, screen, popup: bool) -> None:
        self.seq += 1
        self.gui.send(dict(_screen(self.seq, *screen), popup=popup))

    def _on_usb(self, srv: _FakeUsbSim, line: bytes) -> None:
        srv.send_line(b"ACK")
        if self.refused is not None:
            srv.send_line(self.refused)
            return
        self._open()

    def _open(self) -> None:
        self.opened += 1
        self._show(self.popups[self.opened - 1], True)
        self._armed = threading.Timer(self.watchdog, self.usb.send_line, args=(b"error: Device is busy",))
        self._armed.daemon = True
        self._armed.start()

    def _on_gui(self, srv: _FakeTraceSim, cmd: dict) -> None:
        if cmd.get("cmd") != "click":
            return
        self.clicks.append(cmd["text"])
        srv.send({"event": "ack", "cmd": "click", "ok": True, "seq": self.seq})
        if self._armed is not None:
            self._armed.cancel()
            self._armed = None
        self.tapped += 1
        self._show(MENU, False)
        if self.tapped < len(self.popups):
            self._open()
            return
        timer = threading.Timer(0.05, self.usb.send_line, args=(self.answer,))
        timer.daemon = True
        timer.start()
        if self.later is not None:
            later = threading.Timer(1.5, self._show, args=(self.later, True))
            later.daemon = True
            later.start()


def _session(dev: _FakeDevice, lazy: bool = False) -> device.DeviceSession:
    gui = legacy_sim.GuiChannel(port=dev.gui.port)
    session = _legacy_session(gui)
    if lazy:
        sim = mock.Mock(usb_port=dev.usb.port)
        sim._wait_port.return_value = None
        session.usb = legacy_sim.LazyUsbChannel(sim)
    else:
        session.usb = legacy_sim.UsbChannel(port=dev.usb.port)
    return session


def _library(session: device.DeviceSession) -> keywords.SpecterLibrary:
    lib = keywords.SpecterLibrary()
    lib.session = session
    lib.target = session.target
    return lib


class HostRequestAndConfirm(unittest.TestCase):
    def fake_device(self, **scenario) -> _FakeDevice:
        dev = _FakeDevice(**scenario)
        self.addCleanup(dev.close)
        return dev

    def confirm(self, dev: _FakeDevice, button: str = "Confirm", response: str | None = "success",
                timeout: float = 2.0, lazy: bool = False) -> str:
        session = _session(dev, lazy)
        self.addCleanup(session.gui.close)
        self.addCleanup(session.usb.close)
        lib = _library(session)
        return lib.host_request_and_confirm(REQUEST, button, screen="prompt", title="Warning!",
                                            response=response, timeout=timeout)

    def test_one_tap_ends_a_request_that_one_screen_answers(self):
        dev = self.fake_device(popups=[WARNING])
        self.assertEqual(self.confirm(dev), "success")
        self.assertEqual(dev.clicks, ["Confirm"])

    def test_nothing_is_tapped_once_the_host_has_its_answer(self):
        dev = self.fake_device(popups=[WARNING], later=("Alert", "Transaction is signed!", ["Confirm"]))
        began = time.monotonic()
        self.assertEqual(self.confirm(dev, timeout=5.0), "success")
        self.assertLess(time.monotonic() - began, 1.0)
        time.sleep(1.7)
        self.assertEqual(dev.clicks, ["Confirm"])

    def test_two_taps_when_the_device_shows_two_screens(self):
        dev = self.fake_device(popups=[WARNING, WALLET])
        self.assertEqual(self.confirm(dev), "success")
        self.assertEqual(dev.clicks, ["Confirm", "Confirm"])

    def test_two_taps_through_the_lazy_channel_of_the_legacy_simulator(self):
        dev = self.fake_device(popups=[WARNING, WALLET])
        self.assertEqual(self.confirm(dev, lazy=True), "success")
        self.assertEqual(dev.clicks, ["Confirm", "Confirm"])

    def test_a_next_screen_without_the_button_ends_the_taps(self):
        dev = self.fake_device(popups=[WARNING, ("Alert", "Loading...", ["Close"])])
        with self.assertRaisesRegex(AssertionError, "got 'error: Device is busy'"):
            self.confirm(dev)
        self.assertEqual(dev.clicks, ["Confirm"])

    def test_three_taps_at_most(self):
        dev = self.fake_device(popups=[WARNING, WALLET, ("Prompt", "Once more", ["Cancel", "Confirm"]),
                                  ("Prompt", "And again", ["Cancel", "Confirm"])])
        with self.assertRaisesRegex(AssertionError, "got 'error: Device is busy'"):
            self.confirm(dev)
        self.assertEqual(dev.clicks, ["Confirm"] * 3)

    def test_no_tap_when_the_device_refuses_the_request(self):
        dev = self.fake_device(popups=[WARNING], refused=b"error: Device is locked")
        with self.assertRaisesRegex(AssertionError, "no screen matching"):
            self.confirm(dev, timeout=0.5)
        self.assertEqual(dev.clicks, [])

    def test_no_further_tap_when_the_request_is_refused_on_its_screen(self):
        dev = self.fake_device(popups=[WARNING], answer=b"error: User cancelled")
        self.assertEqual(self.confirm(dev, button="Cancel", response="error: User cancelled"),
                         "error: User cancelled")
        self.assertEqual(dev.clicks, ["Cancel"])

    def test_the_spec_model_is_asked_once_where_one_tap_ends_the_request(self):
        session = device.DeviceSession(target="spec")
        self.addCleanup(session.close)
        lib = keywords.SpecterLibrary()
        lib.session = session
        lib.target = "spec"
        session.enter_pin("1234")
        session.enter_pin("1234")
        session.click("Enter recovery phrase")
        session.enter_mnemonic("abandon " * 11 + "about")
        session.click("\uf00c Done")

        def taps() -> int:
            return sum(1 for st in session.trace.steps if st.get("step") == "action" and st.get("kind") == "click")

        before = taps()
        self.assertEqual(lib.host_request_and_confirm("setlabel Foo", "Confirm", response="Foo", timeout=2.0), "Foo")
        self.assertEqual(taps() - before, 1)

    def test_the_spec_model_names_a_wallet_the_host_adds_as_the_port_does(self):
        # `Wallet.parse` of the device: the name stands before the last `&`, `Untitled` without
        # one (src/apps/wallets/wallet.py:298-306). The port trims the name and gives `Untitled`
        # to an empty one: two documented divergences (#470, #489), and the model follows the port.
        session = device.DeviceSession(target="spec")
        self.addCleanup(session.close)
        lib = keywords.SpecterLibrary()
        lib.session = session
        lib.target = "spec"
        session.enter_pin("1234")
        session.enter_pin("1234")
        session.click("Enter recovery phrase")
        session.enter_mnemonic("abandon " * 11 + "about")
        session.click("\uf00c Done")
        descriptor = "wpkh([73c5da0a/44h/1h/0h]" + REQUEST.split("]", 1)[1]
        listed = json.loads(session.host_query("listwallets").decode())
        for payload, name in [
            ("Tom & Jerry&" + descriptor, "Tom & Jerry"),
            ("a&b&" + descriptor, "a&b"),
            ("  spaced  &" + descriptor, "spaced"),
            ("&" + descriptor, "Untitled"),
            (descriptor, "Untitled"),
        ]:
            self.assertEqual(lib.host_request_and_confirm("addwallet " + payload, "Confirm", response="success", timeout=2.0), "success", payload)
            listed.append(name)
            self.assertEqual(session.host_query("listwallets").decode(), json.dumps(listed), payload)


if __name__ == "__main__":
    unittest.main()
