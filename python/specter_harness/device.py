"""DeviceSession: the target-agnostic core behind the Robot keywords.

A target only has to provide:
  gui.command(dict) -> ack dict
  gui.wait_screen(predicate, timeout, after_seq) -> snapshot | None
  gui.trace                                  (list of every event seen)
  usb.query(bytes, before_response) -> bytes (optional)
  capture(path) -> Path                      (optional)
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .browser import BrowserSim
from .expectations import snapshot_template
from .images import ImageDiff, compare_images
from .legacy_sim import LegacySim
from .loopback import LoopbackDevice
from .serial_board import SerialBoard
from .spec_driver import SpecBackend

# special keys accepted by Press Key (LVGL symbols live in a private use area)
KEYS = {
    "<OK>": "\uf00c",
    "<CLOSE>": "\uf00d",
    "<LEFT>": "\uf053",
    "<RIGHT>": "\uf054",
    "<UP>": "\uf077",
    "<DOWN>": "\uf078",
    "<BACK>": "\uf053 Back",
    "<DONE>": "\uf00c Done",
    "<SPACE>": "[    space    ]",
}


def key_name(key: str) -> str:
    return KEYS.get(key, key)


@dataclass
class StoryTrace:
    steps: list[dict] = field(default_factory=list)

    def add_action(self, kind: str, **kw: Any) -> None:
        self.steps.append({"step": "action", "kind": kind, **kw})

    def add_screen(self, snap: dict) -> None:
        self.steps.append({"step": "screen", **snap})


def screen_summary(snap: dict) -> str:
    parts = [snap.get("screen", "?")]
    if snap.get("popup"):
        parts.append("(popup)")
    if snap.get("title"):
        parts.append(repr(snap["title"]))
    return " ".join(parts)


def button_texts(snap: dict) -> list[str]:
    return [b.get("text") for b in snap.get("buttons", [])]


def _same_screen(a: dict, b: dict) -> bool:
    """Two snapshots describe the same observed screen (ignore seq and widget geometry)."""
    keys = ("screen", "popup", "title", "note")
    return all(a.get(k) == b.get(k) for k in keys) and button_texts(a) == button_texts(b)


def normalize_trace(steps: list[dict], masks: list[str] | None = None, with_layout: bool = False) -> list[dict]:
    """Reduce a story trace to the comparable essence: screens, texts, buttons.

    masks: regexes replaced by <masked> in every string field (random words,
    mnemonics, fingerprints...). With with_layout the flat widget list is kept
    (role, type, geometry, text, font, color) for layout baselines.
    """
    masks = [re.compile(m) for m in (masks or [])]

    def m(s):
        if isinstance(s, str):
            for rx in masks:
                s = rx.sub("<masked>", s)
        return s

    out = []
    for st in steps:
        if st.get("step") == "action":
            out.append({"step": "action", "kind": st.get("kind"),
                        **{k: m(v) for k, v in st.items() if k not in ("step", "kind")}})
            continue
        rec = {"screen": st.get("screen"), "popup": bool(st.get("popup")),
               "title": m(st.get("title")), "note": m(st.get("note")),
               "buttons": [m(t) for t in button_texts(st)]}
        if st.get("legacy_name_only"):
            rec["legacy_name_only"] = True
        if with_layout:
            rec["widgets"] = [
                {k: w[k] for k in ("role", "t", "x", "y", "w", "h", "text", "font", "color", "bg", "hidden", "ina", "style")
                 if k in w and not (k == "text" and w.get("t") == "ta")}
                for w in st.get("widgets", [])]
        out.append(rec)
    return out


def diff_traces(live: list[dict], base: list[dict], start: int = 0, end: int | None = None,
                layout_tolerance: int = 0) -> list[str]:
    """Compare two normalized traces slice by slice; returns human-readable differences."""
    live = live[start:end]
    base = base[start:end]
    diffs = []
    n = max(len(live), len(base))
    for i in range(n):
        if i >= len(live):
            diffs.append(f"step {i}: baseline has {base[i]} but the device trace ended")
            continue
        if i >= len(base):
            diffs.append(f"step {i}: device has {live[i]} but the baseline ended")
            continue
        a, b = live[i], base[i]
        for k in ("step", "kind", "screen", "popup", "title", "note", "buttons"):
            if a.get(k) != b.get(k):
                diffs.append(f"step {i}: {k}: baseline {b.get(k)!r} != device {a.get(k)!r}")
        if "widgets" in b or "widgets" in a:
            diffs.extend(_diff_widgets(a.get("widgets", []), b.get("widgets", []), i, layout_tolerance))
    return diffs


def _diff_widgets(live: list[dict], base: list[dict], step: int, tol: int) -> list[str]:
    out = []
    key = lambda w: (w.get("role"), w.get("t"), w.get("text"))
    live_by = {}
    for w in live:
        live_by.setdefault(key(w), []).append(w)
    used = set()
    for w in base:
        cands = [c for c in live_by.get(key(w), []) if id(c) not in used]
        if not cands:
            out.append(f"step {step}: widget missing on device: {key(w)}")
            continue
        c = min(cands, key=lambda c: sum(abs((c.get(k) or 0) - (w.get(k) or 0)) for k in ("x", "y")))
        used.add(id(c))
        for k in ("x", "y", "w", "h"):
            if k in w and abs((c.get(k) or 0) - (w.get(k) or 0)) > tol:
                out.append(f"step {step}: widget {key(w)} {k}: baseline {w.get(k)} != device {c.get(k)}")
        for k in ("font", "color", "bg", "hidden", "ina"):
            if w.get(k) != c.get(k):
                out.append(f"step {step}: widget {key(w)} {k}: baseline {w.get(k)!r} != device {c.get(k)!r}")
    for w in live:
        if id(w) not in used:
            out.append(f"step {step}: extra widget on device: {key(w)}")
    return out


class DeviceSession:
    """One running device plus the story trace being recorded."""

    def __init__(self, target: str = "legacy_sim", legacy_root=None, network: str = "regtest",
                 fresh: bool = True, screenshots: bool = False, log_path: Path | None = None,
                 artifacts: Path | str = "artifacts", legacy_code: str | None = None):
        self.target = target
        self.artifacts = Path(artifacts)
        self.artifacts.mkdir(parents=True, exist_ok=True)
        self.trace = StoryTrace()
        self.baseline_dir: Path = self.artifacts / "baselines"
        self._backend = None
        self._reboot_marker: int | None = None
        if target == "legacy_sim":
            sim = LegacySim(legacy_root=legacy_root, network=network, fresh=fresh, screenshots=screenshots,
                            log_path=log_path or (self.artifacts / "legacy-sim.log"), code=legacy_code)
            sim.start()
            self._backend = sim
            self.gui = sim.gui
            self.usb = sim.usb
        elif target == "spec":
            # the spec model: no firmware needed, same protocol
            backend = SpecBackend(network=network, fresh=fresh)
            backend.start()
            self._backend = backend
            self.gui = backend.gui
            self.usb = backend.usb
        elif target == "serial":
            # the legacy firmware on a board, over the trace console of its serial line
            board = SerialBoard(fresh=fresh, screenshots=screenshots,
                                log_path=log_path or (self.artifacts / "board.log"))
            board.start()
            self._backend = board
            self.gui = board.gui
            self.usb = board.usb
        elif target == "loopback":
            # the Rust device application on the host: the example that is all console behind
            # its standard input and output (no port, no board); SPECTE_LOOPBACK names the
            # program, SPECTE_LOOPBACK_SD a card every device gets a copy of
            dev = LoopbackDevice(binary=os.environ.get("SPECTE_LOOPBACK"), network=network, fresh=fresh,
                                 screenshots=screenshots,
                                 log_path=log_path or (self.artifacts / "loopback.log"),
                                 sd=os.environ.get("SPECTE_LOOPBACK_SD"))
            dev.start()
            self._backend = dev
            self.gui = dev.gui
            self.usb = dev.usb
        elif target == "browser":
            # the legacy firmware in the web simulator's browser build, through its trace
            # bridge: the channels of the legacy simulator on two free ports of 127.0.0.1
            # (python/specter_harness/browser.py); SPECTER_WEB_SIMULATOR names the checkout,
            # SPECTER_BROWSER_SD=absent takes the card out
            sim = BrowserSim(network=network, fresh=fresh, screenshots=screenshots,
                             log_path=log_path or (self.artifacts / "browser.log"),
                             sd=os.environ.get("SPECTER_BROWSER_SD", "present") != "absent")
            sim.start()
            self._backend = sim
            self.gui = sim.gui
            self.usb = sim.usb
        else:
            raise ValueError(f"unknown target {target!r}; implemented: spec, legacy_sim, serial, loopback, browser")

    # ------------------------------------------------------------------ core
    def close(self) -> None:
        if self._backend is not None:
            self._backend.stop()
            self._backend = None

    def _cmd(self, cmd: dict, retry_until_ready: bool = False, timeout: float = 10.0) -> dict:
        """Send one command. With retry_until_ready a rejection caused by the
        previous screen still being up ('no button with text', 'not a ... screen')
        is retried until the new screen is loaded, like a user waiting for it."""
        deadline = time.monotonic() + timeout
        while True:
            try:
                ack = self.gui.command(cmd)
            except (TimeoutError, OSError):
                # a command that makes the firmware reboot (wipe) is delivered, but its ack is lost
                if not self._rebooted():
                    raise
                return {"ok": True, "cmd": cmd.get("cmd"), "rebooted": True}
            if ack.get("ok"):
                if self.target in ("legacy_sim", "browser") and isinstance(ack.get("seq"), int) \
                        and getattr(self, "_action_marker", None) is not None:
                    self._action_marker = max(self._action_marker, ack["seq"])
                return ack
            err = str(ack.get("error"))
            transient = retry_until_ready and ("no button with text" in err or "not a" in err
                                               or "no active screen" in err or "has no" in err)
            if not transient or time.monotonic() > deadline:
                raise AssertionError(f"device rejected command {cmd}: {err}")
            time.sleep(0.1)
            if getattr(self, "_action_marker", None) is not None:
                self._mark()

    def _marker(self) -> int:
        """seq of the last screen event consumed so far (new screens have seq > marker)."""
        with self.gui.lock:
            seqs = [e.get("seq", 0) for e in self.gui.trace if e.get("event") == "screen"]
        return seqs[-1] if seqs else 0

    # -------------------------------------------------------------- actions
    # Every action remembers the seq of the last screen event seen BEFORE it
    # was issued; the next wait_screen() only accepts events after that marker.
    # (A synchronous target such as the spec model emits the new screen inside
    # the command itself, so the marker must not be taken afterwards.)
    def _mark(self) -> None:
        self._action_marker = self._marker()

    def _marker_after_action(self) -> int:
        marker = getattr(self, "_action_marker", None)
        self._action_marker = None
        return self._marker() if marker is None else marker

    def _marker_after_reboot(self) -> int:
        """Where a wait resumes after the device started over: at the last screen the console saw
        when the new device comes back under it (the loopback numbers its screens after them),
        at nothing when a new console comes with the new device (the legacy simulator)."""
        marker, self._reboot_marker = self._reboot_marker, None
        return self._marker() if marker is None else marker

    def _rebooted(self) -> bool:
        """A reboot ends the legacy simulator process (platform.reboot is sys.exit there), so a
        wipe looks like a dead device. Boot the same storage again, as the firmware does. The
        loopback ends on a wipe the same way and comes back under the same console: the marker
        is taken before it does, so its first screen is never one the marker already counts."""
        sim = self._backend
        if sim is None:
            return False
        if self.target == "legacy_sim" and sim.exited():
            sim.restart()
            self.gui, self.usb = sim.gui, sim.usb
            self._action_marker = None
            self._reboot_marker = None
            return True
        if self.target == "browser" and sim.exited():
            # the browser build has no reboot: this is a bridge that ended (a crashed page)
            sim.restart()
            self.gui, self.usb = sim.gui, sim.usb
            self._action_marker = None
            self._reboot_marker = None
            return True
        if self.target == "loopback" and sim.exited():
            self._reboot_marker = self._marker()
            sim.restart()
            self.gui, self.usb = sim.gui, sim.usb
            self._action_marker = None
            return True
        return False

    def click(self, text: str, value: Any = None) -> None:
        self._mark()
        if value is None:
            self._cmd({"cmd": "click", "text": text}, retry_until_ready=True)
        else:
            self._cmd({"cmd": "set", "value": value})
        self.trace.add_action("click", text=text)

    def set_value(self, value: Any) -> None:
        self._mark()
        self._cmd({"cmd": "set", "value": value})
        self.trace.add_action("set", value=value)

    def enter_pin(self, pin: str) -> None:
        self._mark()
        self._cmd({"cmd": "pin", "value": pin}, retry_until_ready=True)
        self.trace.add_action("pin", value="<pin>")

    def cancel_pin(self) -> None:
        self._mark()
        self._cmd({"cmd": "cancel"})
        self.trace.add_action("cancel_pin")

    def type_text(self, text: str) -> None:
        self._mark()
        self._cmd({"cmd": "type", "value": text}, retry_until_ready=True)
        self.trace.add_action("type", value=text)

    def enter_mnemonic(self, phrase: str) -> None:
        self._mark()
        self._cmd({"cmd": "mnemonic", "value": phrase}, retry_until_ready=True)
        self.trace.add_action("mnemonic", value=phrase)

    def enter_digits(self, digits: str) -> None:
        self._mark()
        self._cmd({"cmd": "digits", "value": digits}, retry_until_ready=True)
        self.trace.add_action("digits", value=digits)

    def press_key(self, key: str) -> None:
        self._mark()
        self._cmd({"cmd": "key", "value": key_name(key)}, retry_until_ready=True)
        self.trace.add_action("key", value=key)

    def host_query(self, data: str | bytes, confirm: Callable[[], None] | None = None) -> bytes:
        self._mark()
        resp = self.usb.query(data, before_response=confirm)
        self.trace.add_action("host", request=data if isinstance(data, str) else data.decode("latin1"),
                              response=resp.decode("utf-8", "replace"))
        return resp

    # ---------------------------------------------------------- observation
    def wait_screen(self, screen: str | None = None, title: str | None = None, popup: bool | None = None,
                    timeout: float = 10.0, after_seq: int | None = None) -> dict:
        if after_seq is None:
            marker = self._marker_after_action()
        else:
            self._action_marker = None
            marker = after_seq

        def pred(ev):
            if screen and snapshot_template(ev) != screen:
                return False
            if title is not None and ev.get("title") != title:
                return False
            if popup is not None and bool(ev.get("popup")) != popup:
                return False
            return True

        # short slices: a reboot (wipe) ends the process, the wait then continues on the new boot
        deadline = time.monotonic() + timeout
        ev = None
        while ev is None:
            ev = self.gui.wait_screen(pred, timeout=max(0.0, min(0.5, deadline - time.monotonic())),
                                      after_seq=marker)
            if ev is None and self._rebooted():
                marker, deadline = self._marker_after_reboot(), time.monotonic() + timeout
            if ev is None and time.monotonic() > deadline:
                break
        if ev is None:
            last = self._last_screen()
            raise AssertionError(
                f"no screen matching screen={screen!r} title={title!r} popup={popup!r} within {timeout}s; "
                f"last screen seen: {screen_summary(last) if last else None}")
        self.trace.add_screen(ev)
        return ev

    def _last_screen(self) -> dict | None:
        with self.gui.lock:
            for ev in reversed(self.gui.trace):
                if ev.get("event") == "screen":
                    return ev
        return None

    def current_screen(self, timeout: float = 30.0) -> dict:
        """Ask the device to re-emit a snapshot of the active screen.

        Retries while the device has no active screen yet (boot). The
        snapshot is appended to the story trace unless it is identical to the
        last recorded screen, so observing the same screen twice is idempotent.
        """
        deadline = time.monotonic() + timeout
        while True:
            self._rebooted()
            marker = self._marker()
            try:
                ack = self.gui.command({"cmd": "screen"}, timeout=5)
            except (TimeoutError, OSError):
                ack = None
            if ack is not None and ack.get("ok"):
                # only the snapshot answer counts: a re-emitted screen left in the
                # queue by an earlier request must not be mistaken for the current one
                ev = self.gui.wait_screen(None, timeout=5, after_seq=marker)
                if ev is not None:
                    self._record_screen(ev)
                    return ev
            if time.monotonic() > deadline:
                raise AssertionError("device did not answer a screen request")
            time.sleep(0.2)

    def _record_screen(self, ev: dict) -> None:
        last = self.trace.steps[-1] if self.trace.steps else None
        if last is not None and last.get("step") == "screen" and _same_screen(last, ev):
            return
        self.trace.add_screen(ev)

    def buttons(self) -> list[str]:
        return button_texts(self.current_screen())

    def capture(self, name: str) -> Path:
        path = self.artifacts / "screens" / f"{name}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        backend = self._backend
        # legacy_sim needs Xvfb; the board dumps its panel on demand (the screenshots flag only gates the intent)
        if backend is None or not hasattr(backend, "capture") or (
                getattr(backend, "xvfb", None) is None and not getattr(backend, "screenshots", False)):
            raise AssertionError("this target cannot capture screenshots (start it with screenshots=True)")
        backend.capture(path)
        return path

    # ------------------------------------------------------------ baselines
    def save_trace(self, path: Path, masks: list[str] | None = None, with_layout: bool = True) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"target": self.target, "steps": normalize_trace(self.trace.steps, masks, with_layout)}
        path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
        return path

    def check_trace(self, path: Path, masks: list[str] | None = None, with_layout: bool = False,
                    layout_tolerance: int = 2) -> list[str]:
        base = json.loads(Path(path).read_text())
        live = normalize_trace(self.trace.steps, masks, with_layout)
        return diff_traces(live, base["steps"], layout_tolerance=layout_tolerance)

    def check_screenshot(self, name: str, max_percent: float = 0.5, channel_threshold: int = 32) -> ImageDiff:
        live = self.capture(name)
        base = self.baseline_dir / "screens" / f"{name}.png"
        if not base.exists():
            raise AssertionError(f"no screenshot baseline for {name!r} at {base} (record one first)")
        diff = compare_images(base, live, channel_threshold, self.artifacts / "diffs" / f"{name}.png")
        if diff.percent > max_percent:
            raise AssertionError(f"screenshot {name!r} differs from baseline in {diff.percent:.3f}% of pixels "
                                 f"(max {max_percent}%); diff image: {self.artifacts / 'diffs' / f'{name}.png'}")
        return diff
