#!/usr/bin/env python3
"""What the harness waits for instead of sleeping: the end of a simulator, its ports, and the
ack of the first command it is given.

  .venv/bin/python tools/test_harness_waits.py

No simulator is needed: the processes are children of the test, and the ports are fakes.
"""
from __future__ import annotations

import contextlib
import json
import queue
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from specter_harness import device, keywords, legacy_sim  # noqa: E402

NO_SUCH_PID = 4194303  # above every pid of Linux, so that a signal to it is refused and caught


class StopWaitsForTheEnd(unittest.TestCase):
    def simulator_with(self, *command: str) -> legacy_sim.LegacySim:
        sim = legacy_sim.LegacySim()
        sim.proc = subprocess.Popen(command, start_new_session=True)
        self.addCleanup(sim.proc.kill)
        return sim

    def test_one_that_ends_on_its_own_is_not_waited_for(self):
        sim = self.simulator_with("sleep", "0.05")
        time.sleep(0.08)
        began = time.monotonic()
        sim.stop()
        self.assertLess(time.monotonic() - began, 0.25)
        self.assertIsNotNone(sim.proc.poll())

    def test_one_that_does_not_end_gets_the_time_it_always_got_and_is_killed(self):
        sim = self.simulator_with("sleep", "5")
        began = time.monotonic()
        sim.stop()
        self.assertLess(time.monotonic() - began, 0.9)
        self.assertIsNotNone(sim.proc.poll())

    def test_stop_asks_the_process_every_five_milliseconds(self):
        sim = legacy_sim.LegacySim()
        sim.proc = mock.Mock(pid=NO_SUCH_PID)
        sim.proc.poll.side_effect = [None, None, 0]
        with mock.patch.object(legacy_sim.time, "sleep") as sleep:
            sim.stop()
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [0.005, 0.005])
        sim.proc.wait.assert_called_once_with(timeout=5)


class APortIsAskedOften(unittest.TestCase):
    def refused_twice_then_open(self, sim, module):
        sim.proc = mock.Mock(pid=NO_SUCH_PID)
        sim.proc.poll.return_value = None
        answers = [OSError("refused"), OSError("refused"), mock.MagicMock()]
        with mock.patch.object(module.time, "sleep") as sleep, \
                mock.patch.object(module.socket, "create_connection", side_effect=answers) as connect:
            sim._wait_port(1)
        self.assertEqual(connect.call_count, 3)
        return [call.args[0] for call in sleep.call_args_list]

    def test_the_legacy_simulator_every_ten_milliseconds(self):
        self.assertEqual(self.refused_twice_then_open(legacy_sim.LegacySim(), legacy_sim), [0.01, 0.01])


class _Clock:
    """A monotonic clock that moves only where the event queue of the test takes it."""

    def __init__(self):
        self.now = 0.0


class _AcksOnTheClock(queue.Queue):
    """The event queue of a GUI channel, read by the clock of the test: the ack of the command
    asked comes `after` seconds later where the wait is that long, and the wait is empty otherwise."""

    def __init__(self, clock: _Clock, after: float | None):
        super().__init__()
        self.clock = clock
        self.after = after
        self.asked: dict = {}

    def get(self, timeout: float | None = None) -> dict:
        if self.queue:
            return super().get_nowait()
        if self.after is None or self.after > timeout:
            self.clock.now += timeout
            raise queue.Empty
        self.clock.now += self.after
        return {"event": "ack", "cmd": self.asked["cmd"], "ok": True}


class _ChannelOnTheClock(legacy_sim.GuiChannel):
    """A GUI channel with no socket and no thread: nothing it is sent leaves the test, and what it
    answers is the clock's to say. Its command() is the channel's own. The identity the simulator
    gives is in its trace from the start."""

    def __init__(self, events: _AcksOnTheClock):
        self.events = events
        self.trace = [{"event": "identity", "code": "source", "specter": "/legacy/src/specter.py",
                       "commit": "0" * 40, "boot": {}, "sd": "present"}]
        self.lock = threading.Lock()
        self.timeout = 15.0
        self.sent: list[str] = []
        self.quit_asked = False

    def send_line(self, data) -> None:
        self.sent.append(data)
        if data == "quit":
            self.quit_asked = True
        else:
            self.events.asked = json.loads(data)

    def close(self) -> None:
        pass


def _on_the_clock(clock: _Clock):
    """A patch under which the harness reads this clock."""
    return mock.patch.object(legacy_sim.time, "monotonic", side_effect=lambda: clock.now)


def _launching(proc) -> types.ModuleType:
    """The subprocess module as legacy_sim sees it: what it launches is a process already there."""
    module = types.ModuleType("subprocess")
    module.__dict__.update(vars(subprocess))
    module.Popen = mock.Mock(return_value=proc)
    return module


class FirstAckOfASimulator(unittest.TestCase):
    """The first command of a simulator that has just started is its identity. A loaded host can
    be slow to ack it, so that one wait is sixty seconds and the log says how long the ack took;
    every other command keeps its ten seconds, the device being up (#512)."""

    def simulator(self, ack_after: float | None):
        """A simulator of a temporary legacy root, not started: the ack of a command it is given
        comes `ack_after` seconds of the clock later, or never. Returns the simulator, its GUI
        channel and the clock."""
        root = Path(tempfile.mkdtemp(prefix="specter-sim-first-ack-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        (root / "bin").mkdir()
        (root / "bin" / "micropython_unix").write_bytes(b"a stand-in: nothing is launched")
        clock = _Clock()
        gui = _ChannelOnTheClock(_AcksOnTheClock(clock, ack_after))
        return legacy_sim.LegacySim(legacy_root=root, code="source"), gui, clock

    def launch(self, sim: legacy_sim.LegacySim, gui: _ChannelOnTheClock) -> list[str]:
        """start() with nothing launched, no port asked and no channel opened: returns what the
        harness logged while the simulator started."""
        proc = mock.Mock(pid=NO_SUCH_PID)
        proc.poll.side_effect = lambda: 0 if gui.quit_asked else None
        no_socket = mock.patch.object(legacy_sim.socket, "create_connection", return_value=mock.MagicMock())
        with contextlib.ExitStack() as stand_ins:
            stand_ins.enter_context(_on_the_clock(gui.events.clock))
            stand_ins.enter_context(mock.patch.object(legacy_sim, "port_free", return_value=True))
            stand_ins.enter_context(mock.patch.object(legacy_sim, "GuiChannel", return_value=gui))
            stand_ins.enter_context(mock.patch.object(legacy_sim, "LineChannel"))
            stand_ins.enter_context(mock.patch.object(legacy_sim, "subprocess", _launching(proc)))
            stand_ins.enter_context(no_socket)
            with self.assertLogs(legacy_sim.__name__, level="INFO") as said:
                sim.start()
        self.addCleanup(sim.stop)
        return [record.getMessage() for record in said.records]

    def test_the_first_identity_is_answered_after_more_than_ten_seconds(self):
        sim, gui, clock = self.simulator(ack_after=30.0)
        said = self.launch(sim, gui)
        self.assertEqual(clock.now, 30.0)
        self.assertEqual(sim.identity_info["code"], "source")
        self.assertEqual(said, ["the simulator answered {'cmd': 'identity'} 30.00 s after it was asked (bound 60 s)"])

    def test_no_first_ack_in_sixty_seconds_is_refused_and_the_identity_is_not_asked_twice(self):
        sim, gui, clock = self.simulator(ack_after=None)
        with self.assertRaisesRegex(TimeoutError, r"no ack for command \{'cmd': 'identity'\}"):
            self.launch(sim, gui)
        self.assertEqual(clock.now, 60.0)
        self.assertEqual([json.loads(line) for line in gui.sent if line != "quit"], [{"cmd": "identity"}])

    def test_a_command_to_a_device_that_is_up_keeps_its_ten_seconds(self):
        sim, gui, clock = self.simulator(ack_after=30.0)
        self.launch(sim, gui)
        gui.events.after = 30.0
        with _on_the_clock(clock), mock.patch.object(legacy_sim.log, "info") as info:
            with self.assertRaisesRegex(TimeoutError, r"no ack for command \{'cmd': 'click', 'text': 'Settings'\}"):
                gui.command({"cmd": "click", "text": "Settings"})
            self.assertEqual(clock.now, 40.0)
            with self.assertRaisesRegex(TimeoutError, r"no ack for command \{'cmd': 'identity'\}"):
                sim.identity()
            self.assertEqual(clock.now, 50.0)
            info.assert_not_called()


def _screen(seq: int, cls: str, title: str, buttons: list[str]) -> dict:
    return {
        "event": "screen",
        "seq": seq,
        "screen": cls,
        "popup": False,
        "title": title,
        "note": "",
        "message": "",
        "labels": [],
        "buttons": [{"text": b} for b in buttons],
    }


class _FakeTraceSim:
    def __init__(self, handler):
        self._handler = handler
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", 0))
        self.port = self._srv.getsockname()[1]
        self._srv.listen(1)
        self._stop = threading.Event()
        self._conn = None
        self._send_lock = threading.Lock()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def send(self, obj: dict) -> None:
        raw = (json.dumps(obj) + "\r\n").encode()
        with self._send_lock:
            if self._conn is not None and not self._stop.is_set():
                try:
                    self._conn.sendall(raw)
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
                    line = line.strip()
                    if line:
                        self._handler(self, json.loads(line))
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def close(self) -> None:
        self._stop.set()
        try:
            self._srv.close()
        except OSError:
            pass
        if self._conn is not None:
            try:
                self._conn.close()
            except OSError:
                pass
        self._thread.join(timeout=2.0)


def _legacy_session(gui: legacy_sim.GuiChannel) -> device.DeviceSession:
    session = device.DeviceSession.__new__(device.DeviceSession)
    session.target = "legacy_sim"
    session.trace = device.StoryTrace()
    session._backend = None
    session.gui = gui
    session.usb = None
    return session


class TapWaitsForTheNextScreen(unittest.TestCase):
    def _connect(self, handler):
        srv = _FakeTraceSim(handler)
        self.addCleanup(srv.close)
        gui = legacy_sim.GuiChannel(port=srv.port)
        self.addCleanup(gui.close)
        return srv, gui, _legacy_session(gui)

    def test_back_to_back_taps_wait_for_screen_after_second_tap(self):
        state = {"seq": 1, "on": "wallet"}

        def handle(srv: _FakeTraceSim, cmd: dict) -> None:
            if cmd["cmd"] == "click" and cmd["text"] == "\uf013 Settings":
                srv.send({"event": "ack", "cmd": "click", "ok": True, "seq": state["seq"]})

                def open_menu():
                    time.sleep(0.06)
                    state["seq"] += 1
                    state["on"] = "default"
                    srv.send(_screen(state["seq"], "Menu", "Default", ["Export wallet descriptor"]))

                threading.Thread(target=open_menu, daemon=True).start()
            elif cmd["cmd"] == "click" and cmd["text"] == "Export wallet descriptor":
                if state["on"] != "default":
                    srv.send({"event": "ack", "cmd": "click", "ok": False, "error": "no button with text", "seq": state["seq"]})
                    return
                srv.send({"event": "ack", "cmd": "click", "ok": True, "seq": state["seq"]})

                def open_export():
                    time.sleep(0.15)
                    state["seq"] += 1
                    state["on"] = "export"
                    srv.send(_screen(state["seq"], "Menu", "Export wallet Default", ["Show QR code"]))

                threading.Thread(target=open_export, daemon=True).start()

        srv, gui, session = self._connect(handle)
        lib = keywords.SpecterLibrary()
        lib.session = session
        lib.target = "legacy_sim"
        time.sleep(0.03)
        srv.send(_screen(1, "WalletScreen", "Default", ["\uf013 Settings"]))
        self.assertIsNotNone(gui.wait_screen(timeout=1.0))

        lib.click_button("<SETTINGS>")
        lib.click_button("Export wallet descriptor")
        lib.device_should_show(screen="menu", title="Export wallet Default", buttons=["Show QR code"], timeout=1.5)

    def test_slow_transition_beyond_quiet_does_not_skip_screen_arriving_before_second_wait(self):
        state = {"seq": 1}
        probed = threading.Event()

        def handle(srv: _FakeTraceSim, cmd: dict) -> None:
            if cmd["cmd"] == "click":
                srv.send({"event": "ack", "cmd": "click", "ok": True, "seq": state["seq"]})
            elif cmd["cmd"] == "screen":
                state["seq"] += 1
                probed.set()
                srv.send(_screen(state["seq"], "Menu", "Default", ["Export wallet descriptor"]))
                srv.send({"event": "ack", "cmd": "screen", "ok": True, "seq": state["seq"]})

        srv, gui, session = self._connect(handle)
        lib = keywords.SpecterLibrary()
        lib.session = session
        lib.target = "legacy_sim"
        time.sleep(0.03)
        srv.send(_screen(1, "Menu", "Default", ["Export wallet descriptor"]))
        self.assertIsNotNone(gui.wait_screen(timeout=1.0))

        orig_check = keywords.check_expectation

        def deliver_before_second_wait(ev, expect):
            errors = orig_check(ev, expect)
            if errors and probed.is_set() and state["seq"] == 2:
                state["seq"] = 3
                srv.send(_screen(3, "Menu", "Export wallet Default", ["Show QR code"]))
                deadline = time.monotonic() + 1.0
                while time.monotonic() < deadline:
                    with gui.lock:
                        if any(e.get("seq") == 3 for e in gui.trace):
                            break
                    time.sleep(0.005)
            return errors

        lib.click_button("Export wallet descriptor")
        with mock.patch.object(keywords, "QUIET", 0.05), \
                mock.patch.object(keywords, "check_expectation", side_effect=deliver_before_second_wait):
            lib.device_should_show(screen="menu", title="Export wallet Default", buttons=["Show QR code"], timeout=0.6)

    def test_concurrent_previous_screen_before_ack_is_not_mistaken_for_post_tap_screen(self):
        def handle(srv: _FakeTraceSim, cmd: dict) -> None:
            if cmd["cmd"] == "click" and cmd["text"] == "Export wallet descriptor":
                srv.send(_screen(2, "Menu", "Default", ["Export wallet descriptor"]))
                srv.send({"event": "ack", "cmd": "click", "ok": True, "seq": 2})

                def open_export():
                    time.sleep(0.08)
                    srv.send(_screen(3, "Menu", "Export wallet Default", ["Show QR code"]))

                threading.Thread(target=open_export, daemon=True).start()

        srv, gui, session = self._connect(handle)
        time.sleep(0.03)
        srv.send(_screen(1, "WalletScreen", "Default", ["\uf013 Settings"]))
        self.assertIsNotNone(gui.wait_screen(timeout=1.0))

        session.click("Export wallet descriptor")
        ev = session.wait_screen(timeout=1.5)
        self.assertEqual(ev["title"], "Export wallet Default")
        self.assertEqual(ev["seq"], 3)

    def test_wait_screen_zero_timeout_returns_promptly(self):
        _, gui, _ = self._connect(lambda srv, cmd: None)
        began = time.monotonic()
        self.assertIsNone(gui.wait_screen(timeout=0.0))
        self.assertLess(time.monotonic() - began, 0.2)


if __name__ == "__main__":
    unittest.main()
