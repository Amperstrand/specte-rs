"""A Robot Framework library for the Krux frontend over the loopback.

The library of the Specter suites (``python/specter_harness``) drives the spec model, the
legacy simulator or a board; none of them runs the Krux session. This one runs the loopback
of ``specte-device`` built with the feature ``krux`` and speaks its console: one JSON line
in, events and acknowledgements out. It is written for the journeys of ``docs/krux.md`` and
reuses nothing of the protected library, which it does not change. The library of the
SeedSigner frontend (``tests/seedsigner``) is its model.

The binary is found from ``SPECTE_LOOPBACK`` (a path) or built on demand with cargo from
``rust/board`` when ``SPECTE_LOOPBACK_BUILD=1``.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import time
from pathlib import Path

from robot.api import logger
from robot.api.deco import keyword


class KruxLoopback:
    ROBOT_LIBRARY_SCOPE = "GLOBAL"
    ROBOT_LIBRARY_VERSION = "0.1"

    def __init__(self, binary: str | None = None, network: str = "regtest", artifacts: str = "artifacts"):
        self._binary = binary or os.environ.get("SPECTE_LOOPBACK")
        self._network = network
        self._artifacts = Path(artifacts)
        self._proc: subprocess.Popen | None = None
        self._seq = 0

    # ------------------------------------------------------------------ lifecycle
    @keyword("Start Krux Device")
    def start_device(self, fresh: bool = True, network: str | None = None) -> None:
        """Boot the loopback into the Krux frontend, on `network` (main, test or regtest; the library's otherwise).
        A fresh boot starts with the disclaimer up; the default wallet's network is the device's."""
        if self._proc is not None:
            self.stop_device()
        binary = self._binary or self._build()
        cmd = [binary, network or self._network, "--frontend=krux"]
        logger.info(f"Starting {shlex.join(cmd)}")
        self._proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
        first = self._read_until_event("screen", timeout=60)
        if not fresh:
            raise NotImplementedError("a boot is always fresh in the loopback: the settings are in memory")
        logger.info(f"Device up: {first.get('screen')}")
        self._seq = 0

    @keyword("Stop Krux Device")
    def stop_device(self) -> None:
        if self._proc is None:
            return
        try:
            self._proc.stdin.close()
            self._proc.wait(timeout=10)
        except Exception:  # noqa: BLE001
            self._proc.kill()
        self._proc = None

    def _build(self) -> str:
        root = Path(__file__).resolve().parents[2] / "rust" / "board"
        target = os.environ.get("CARGO_TARGET_DIR", root / "target")
        binary = Path(target) / "x86_64-unknown-linux-gnu" / "debug" / "examples" / "loopback"
        if os.environ.get("SPECTE_LOOPBACK_BUILD") == "1" or not binary.exists():
            subprocess.run(
                ["cargo", "build", "-p", "specte-device", "--features", "krux", "--example", "loopback", "--target", "x86_64-unknown-linux-gnu"],
                cwd=root,
                check=True,
            )
        if not binary.exists():
            raise RuntimeError(f"the loopback is not built: {binary}; set SPECTE_LOOPBACK or SPECTE_LOOPBACK_BUILD=1")
        return str(binary)

    # ------------------------------------------------------------------ the console
    def _say(self, line: str) -> list[dict]:
        assert self._proc and self._proc.stdin and self._proc.stdout
        self._proc.stdin.write(line + "\n")
        self._proc.stdin.flush()
        out = []
        deadline = time.time() + 20
        while time.time() < deadline:
            raw = self._proc.stdout.readline()
            if not raw:
                raise RuntimeError("the loopback closed its console")
            raw = raw.strip()
            if not raw.startswith("{"):
                continue
            event = json.loads(raw)
            out.append(event)
            if event.get("event") == "ack":
                return out
        raise TimeoutError(f"no acknowledgement of {line}")

    def _read_until_event(self, kind: str, timeout: float) -> dict:
        assert self._proc and self._proc.stdout
        deadline = time.time() + timeout
        while time.time() < deadline:
            raw = self._proc.stdout.readline()
            if not raw:
                raise RuntimeError("the loopback closed its console")
            raw = raw.strip()
            if raw.startswith("{"):
                event = json.loads(raw)
                if event.get("event") == kind:
                    return event
        raise TimeoutError(f"no {kind} event")

    @staticmethod
    def _screen_of(events: list[dict]) -> dict | None:
        for event in reversed(events):
            if event.get("event") == "screen":
                return event
        return None

    def _acked(self, line: str, what: str) -> list[dict]:
        events = self._say(line)
        ack = [e for e in events if e.get("event") == "ack"]
        if not ack or not ack[-1].get("ok"):
            raise AssertionError(f"{what} was refused: {ack[-1] if ack else events}")
        return events

    # ------------------------------------------------------------------ actions
    @keyword("Press Button")
    def press_button(self, name: str) -> None:
        """Press a button of the Amigo: PRESS (ENTER), KEY1 (PAGE), KEY2 (PAGE_PREV), or the same held (PRESS_LONG...)."""
        self._acked(json.dumps({"cmd": "button", "value": name.upper()}), f"button {name}")

    @keyword("Tap Button")
    def tap_button(self, label: str) -> None:
        """A tap on the panel, on the row labelled `label` (a click by its text)."""
        self._acked(json.dumps({"cmd": "click", "text": label}), f"click {label}")

    @keyword("Load Mnemonic")
    def load_mnemonic(self, phrase: str) -> None:
        """The words of a mnemonic, whole, as the console's shortcut takes them: a valid mnemonic is read into the wallet and the Home menu comes up; an invalid one is refused (D21)."""
        self._acked(json.dumps({"cmd": "mnemonic", "value": phrase}), "the mnemonic")

    @keyword("Scan Frame")
    def scan_frame(self, frame: str) -> None:
        """A frame the camera read, while the scan screen is up."""
        self._acked(json.dumps({"cmd": "qr", "frame": frame}), "the frame")

    # ------------------------------------------------------------------ observation
    @keyword("Device Should Show Screen")
    def device_should_show_screen(self, screen: str, title: str | None = None, note: str | None = None, buttons: list | None = None, message: str | None = None) -> None:
        """The screen up is the upstream's page `screen`, with `title`, `note` (how the focus is), `message` where given and `buttons` where given."""
        snap = self.current_screen()
        if snap.get("screen") != screen:
            raise AssertionError(f"screen is {snap.get('screen')!r}, not {screen!r}: {snap}")
        if title is not None and snap.get("title") != title:
            raise AssertionError(f"title is {snap.get('title')!r}, not {title!r}")
        if note is not None and not str(snap.get("note", "")).startswith(note):
            raise AssertionError(f"note is {snap.get('note')!r}, not starting with {note!r}")
        if message is not None and message not in str(snap.get("message", "")):
            raise AssertionError(f"message is {snap.get('message')!r}, which does not contain {message!r}")
        if buttons is not None:
            shown = [b.get("text") for b in snap.get("buttons", []) if not b.get("key")]
            if shown != buttons:
                raise AssertionError(f"buttons are {shown!r}, not {buttons!r}")

    @keyword("Current Screen")
    def current_screen(self) -> dict:
        events = self._say(json.dumps({"cmd": "screen"}))
        snap = self._screen_of(events)
        if snap is None:
            raise AssertionError("no screen event")
        self._seq += 1
        self._artifacts.mkdir(parents=True, exist_ok=True)
        (self._artifacts / f"screen-{self._seq:03}.json").write_text(json.dumps(snap, indent=1), encoding="utf-8")
        return snap

    @keyword("Button Label Should Start With")
    def button_label_should_start_with(self, index: int, prefix: str) -> None:
        """The `index`-th button of the screen starts with `prefix`: an address of the list with its number."""
        snap = self.current_screen()
        buttons = [b.get("text", "") for b in snap.get("buttons", [])]
        if index >= len(buttons) or not buttons[index].startswith(prefix):
            raise AssertionError(f"button {index} is {buttons[index] if index < len(buttons) else None!r}, not starting with {prefix!r}")

    @keyword("Line Should Be Refused")
    def line_should_be_refused(self, line: str, why: str) -> None:
        """The console line is refused and says `why`: a request of another frontend is never answered."""
        events = self._say(line)
        ack = [e for e in events if e.get("event") == "ack"]
        error = str(ack[-1].get("error", "")) if ack else ""
        if not ack or ack[-1].get("ok") or why not in error:
            raise AssertionError(f"{line} was not refused with {why!r}: {ack[-1] if ack else events}")

    @keyword("Frontend Should Be")
    def frontend_should_be(self, frontend: str) -> None:
        """The device booted into the frontend named: the Krux one shows the disclaimer of the upstream, which the Specter frontend never shows."""
        if frontend != "krux":
            raise AssertionError("this library runs the Krux frontend only")
        snap = self.current_screen()
        if snap.get("screen") != "Disclaimer.show":
            raise AssertionError(f"not the disclaimer of the Krux frontend: {snap}")

    # ------------------------------------------------------------------ end
    def close(self) -> None:
        self.stop_device()
