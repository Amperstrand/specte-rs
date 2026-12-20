#!/usr/bin/env python3
"""What the legacy firmware does with a finger that is down when a request of the host comes (#515).

The legacy simulator of the oracle is driven by a real pointer, not by the `click` command of the
trace console (which calls the callback of a button and never holds a finger): SDL 1.2 gets the
button and motion events that xdotool sends to its window on a private X server, and they reach
LVGL 6.0.2 the way the touch controller's readings do on the board.

Three requests of the host, one simulator (a fresh boot, a PIN chosen, a key generated, the
main menu):

  probe    a request comes, the place of its Confirm button is read from the screen the trace
           console describes, and the request is turned down from the console;
  rest     the pointer comes down on the home screen where Confirm will be and stays there; the
           request comes up under it; the pointer is lifted. The answer of the host is recorded;
  press    a request comes first, then the pointer goes down on Confirm and up: the control that
           the pointer's events reach the firmware and that the place is the right one.

The request is one the legacy asks the user to confirm, with an answer that tells the two ends
apart: `setlabel <name>` (`apps/label.py`) shows a prompt as a popup over the menu; confirmed, the
host gets the name back; turned down, `error: User cancelled`.

Run it inside a network namespace, from the root of the repository:

  tools/netns-exec .venv/bin/python \
      docs/research/experiments/2026-12-20-gesture-across-screens/measure_legacy.py

Writes result.json next to itself. Needs xdotool and Xvfb.
"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "python"))
from specter_harness.legacy_sim import LegacySim  # noqa: E402

ORACLE = os.environ.get("SPECTER_LEGACY_ROOT", "/root/src/worktrees/specter-diy-oracle-fa39eb7")
ANSWERED_IN = 8.0


def log(*a):
    print(*a, file=sys.stderr, flush=True)


class Pointer:
    """The pointer of the X server the simulator's window is on."""

    def __init__(self, display):
        self.env = dict(os.environ, DISPLAY=display)
        self.origin = (0, 0)
        windows = self.x("search", "--onlyvisible", "--name", ".").split()
        for w in windows:
            name = self.x("getwindowname", w).strip()
            log(f"window {w}: {name!r}")
            if name == "TFT Simulator":
                g = dict(l.split("=", 1) for l in self.x("getwindowgeometry", "--shell", w).splitlines())
                self.origin = (int(g["X"]), int(g["Y"]))
                self.window = w
        self.x("windowfocus", self.window)

    def x(self, *args):
        r = subprocess.run(["xdotool", *args], env=self.env, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"xdotool {args}: {r.stderr.strip()}")
        return r.stdout

    def move_to(self, x, y):
        self.x("mousemove", str(self.origin[0] + x), str(self.origin[1] + y))

    def down(self):
        self.x("mousedown", "1")

    def up(self):
        self.x("mouseup", "1")


def centre(button):
    x, y, w, h = button["g"]
    return x + w // 2, y + h // 2


def main():
    sim = LegacySim(legacy_root=ORACLE, screenshots=True, log_path=HERE / "legacy-sim.log")
    sim.start()
    result = {"legacy": sim.identity(), "scenarios": [], "screens": []}
    gui = sim.gui
    try:
        # a fresh boot: a PIN is chosen, the main menu comes up, and the USB host is enabled there
        gui.wait_screen(lambda e: "PIN" in str(e.get("title")), timeout=60)
        for title in ("Choose your PIN code", "Confirm your PIN code"):
            e = gui.wait_screen(lambda e, t=title: e.get("title") == t, timeout=30)
            time.sleep(0.5)
            assert gui.command({"cmd": "pin", "value": "1234"})["ok"]
        # a key of its own: the USB host is enabled by the main menu, which comes with a key
        gui.wait_screen(lambda e: e.get("screen") == "Menu" and not e.get("popup"), timeout=60)
        time.sleep(0.5)
        assert gui.command({"cmd": "click", "text": "Generate new key"})["ok"]
        gui.wait_screen(lambda e: e.get("title") == "Your recovery phrase:", timeout=30)
        time.sleep(0.5)
        ack = gui.command({"cmd": "click", "text": "\uf00c Done"})
        assert ack["ok"], f"Done was not pressed: {ack}"
        menu = gui.wait_screen(lambda e: e.get("screen") == "Menu" and not e.get("popup")
                               and any(b["text"] == "Settings" for b in e.get("buttons", [])), timeout=60)
        result["screens"].append(menu)
        home = [(b["text"], b["g"]) for b in menu["buttons"]]
        log("menu", home)
        time.sleep(2.0)
        pointer = Pointer(sim.xvfb.display)
        result["window_origin"] = pointer.origin

        def request(label):
            """One request of the host in a thread of its own: the answer is what the thread returns."""
            box = {}

            def run():
                try:
                    box["answer"] = sim.usb.query(f"setlabel {label}").decode()
                except Exception as e:  # the answer did not come: recorded as such
                    box["answer"] = f"no answer: {type(e).__name__}: {e}"
            t = threading.Thread(target=run, daemon=True)
            t.start()
            return t, box

        def prompt(after):
            e = gui.wait_screen(lambda e: str(e.get("title", "")).strip().startswith("Set device label to:"), timeout=30,
                                after_seq=after)
            if e is None:
                with gui.lock:
                    seen = gui.trace[-12:]
                raise AssertionError(f"the confirmation did not come up; the console said: {seen}")
            return e

        def seq():
            with gui.lock:
                return [e.get("seq", 0) for e in gui.trace if e.get("event") == "screen"][-1]

        # ---- probe: where Confirm is
        mark = seq()
        result["label_before"] = sim.usb.query("getlabel").decode()
        t, box = request("probe")
        e = prompt(mark)
        confirm = next(b for b in e["buttons"] if b["text"] == "Confirm")
        x, y = centre(confirm)
        result["confirm"] = {"g": confirm["g"], "at": [x, y], "popup": e.get("popup")}
        result["screens"].append(e)
        log("prompt", [(b["text"], b["g"]) for b in e["buttons"]], "popup:", e.get("popup"))
        time.sleep(0.5)
        assert gui.command({"cmd": "click", "text": "Cancel"})["ok"]
        t.join(ANSWERED_IN)
        result["scenarios"].append({"name": "probe", "answer": box.get("answer")})
        log("probe", box)
        gui.wait_screen(lambda e, m=seq(): e.get("screen") == "Menu" and e.get("seq", 0) > m, timeout=30)
        time.sleep(1.5)

        # ---- rest: the pointer is down on the home screen, the request comes up under it
        under = [b for b in home if b[1][0] <= x < b[1][0] + b[1][2] and b[1][1] <= y < b[1][1] + b[1][3]]
        mark = seq()
        t0 = time.monotonic()
        pointer.move_to(x, y)
        time.sleep(0.3)
        pointer.down()
        rest = {"name": "rest", "down_on": "Menu", "at": [x, y], "home_button_under_the_pointer": under}
        time.sleep(0.8)
        assert seq() == mark, "the home screen changed under the pointer before the request"
        t, box = request("rest")
        e = prompt(mark)
        rest["request_up_after_down_s"] = round(time.monotonic() - t0 - 1.1, 3)
        time.sleep(1.0)
        with gui.lock:
            rest["trace"] = [(g.get("seq"), g.get("event"), g.get("screen") or g.get("cmd"), g.get("text", "")) for g in gui.trace if g.get("seq", 0) >= mark]
        pointer.up()
        rest["up_after_request_s"] = 1.0
        t.join(ANSWERED_IN)
        rest["answered_in_8s"] = not t.is_alive()
        time.sleep(0.5)
        if t.is_alive():
            # nothing confirmed it: the request is turned down from the console
            rest["answer"] = None
            gui.command({"cmd": "click", "text": "Cancel"})
            t.join(ANSWERED_IN)
            rest["after_cancel"] = box.get("answer")
        else:
            rest["answer"] = box.get("answer")
        result["scenarios"].append(rest)
        log("rest", rest)
        gui.wait_screen(lambda e, m=seq(): e.get("screen") == "Menu" and e.get("seq", 0) > m and not e.get("popup"), timeout=30)
        time.sleep(1.5)

        # ---- press: the request is up, then the pointer goes down on Confirm and up
        mark = seq()
        t, box = request("press")
        e = prompt(mark)
        press = {"name": "press", "down_on": e.get("screen"), "at": [x, y]}
        time.sleep(0.8)
        pointer.move_to(x, y)
        time.sleep(0.2)
        pointer.down()
        time.sleep(0.15)
        pointer.up()
        t.join(ANSWERED_IN)
        press["answered_in_8s"] = not t.is_alive()
        press["answer"] = box.get("answer")
        result["label_after"] = sim.usb.query("getlabel").decode()
        if t.is_alive():
            gui.command({"cmd": "click", "text": "Cancel"})
            t.join(ANSWERED_IN)
        result["scenarios"].append(press)
        log("press", press)
    finally:
        with gui.lock:
            result["console"] = [dict(e) if isinstance(e, dict) else e for e in gui.trace]
        sim.stop()
    (HERE / "result.json").write_text(json.dumps(result, indent=1, default=str) + "\n")
    for s in result["scenarios"]:
        print(json.dumps({k: v for k, v in s.items() if k != "trace"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
