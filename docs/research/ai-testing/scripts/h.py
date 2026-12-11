"""Shared helpers for the research experiments (scratch; not part of the repo)."""
import json
import os
import sys
import time
from pathlib import Path

WT = Path(os.environ.get("RESEARCH_WT", "/root/src/worktrees/specte-rs-research"))
OUT = Path(os.environ.get("RESEARCH_OUT", "/tmp/opencode/specte-research/out"))
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(WT / "python"))
sys.path.insert(0, str(WT / "tools"))

from specter_harness.device import DeviceSession  # noqa: E402

PIN = "1234"


def session(name, target="legacy_sim", screenshots=False, fresh=True):
    d = DeviceSession(target=target, fresh=fresh, screenshots=screenshots,
                      artifacts=str(OUT / name), log_path=OUT / name / "sim.log")
    return d


def timed(fn, *a, **kw):
    t = time.monotonic()
    r = fn(*a, **kw)
    return r, time.monotonic() - t


def brief(snap):
    btns = [b.get("text") for b in snap.get("buttons", [])]
    return f"{snap.get('screen')}{' +popup' if snap.get('popup') else ''} title={snap.get('title')!r} note={snap.get('note')!r} buttons={btns}"


def to_main_menu(d, pin=PIN):
    """Fresh device: choose PIN twice, land on the initial menu (same as the crawler's boot())."""
    s = d.current_screen(timeout=60)
    d.enter_pin(pin)
    s = d.gui.wait_screen(None, timeout=15)
    d.enter_pin(pin)
    s = d.gui.wait_screen(None, timeout=15)
    return s
