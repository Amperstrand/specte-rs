"""A4: tap fidelity. Does a REAL pointer click (XTest into the private Xvfb) do the same thing
as the tap's semantic click (registered callback / set_value)?

Target: Device settings > Communication > QR scanner > Confirm.
"""
import json
import subprocess
import sys
import time

import h

MODE = "real"
ITEM = sys.argv[2] if len(sys.argv) > 2 else "QR scanner"


def real_click(d, x, y, wait=0.35):
    disp = d._backend.xvfb.display
    env = dict(__import__("os").environ, DISPLAY=disp)
    env.pop("XAUTHORITY", None)
    subprocess.run(["xdotool", "mousemove", str(x), str(y), "click", "--delay", "60", "1"],
                   check=True, env=env)


def button_center(snap, text):
    for b in snap.get("buttons", []):
        if b.get("text") == text and b.get("g"):
            x, y, w, hh = b["g"]
            return x + w // 2, y + hh // 2
    raise SystemExit(f"no button {text!r}")


def go(d, *labels):
    for lab in labels:
        d.click(lab)
        snap = d.gui.wait_screen(None, timeout=10)
        print(f"   tap click {lab!r} -> {h.brief(snap)[:150]}")
    return snap


d = h.session(f"e3-{ITEM.split()[0].lower()}", screenshots=True)
try:
    s = d.current_screen(timeout=60)
    # onboarding through REAL clicks as well in "real" mode
    if MODE == "real":
        for lab in ("Next \uf054", "Next \uf054"):
            cx, cy = button_center(s, lab)
            d._mark()
            # a real keypad user types 1234 digit by digit: digits 0-9 are keys without geometry in the
            # snapshot, so type through the tap and press the real Next button
            d.enter_digits("1234")
            real_click(d, cx, cy)
            s = d.gui.wait_screen(None, timeout=10)
            print(f"   real Next -> {h.brief(s)[:150]}")
    else:
        s = h.to_main_menu(d)
    print("menu:", h.brief(s)[:200])
    print("screenshot:", d.capture(f"e3-{ITEM.split()[0].lower()}-menu"))
    for lab in ("Device settings", "Communication", ITEM):
        if MODE == "real":
            cx, cy = button_center(s, lab)
            d._mark()
            real_click(d, cx, cy)
            s = d.gui.wait_screen(None, timeout=10)
            print(f"   real click {lab!r} at {(cx, cy)} -> {h.brief(s)[:150]}")
        else:
            s = go(d, lab)
    print("settings switches:", [(w.get("role"), w.get("on")) for w in s.get("widgets", []) if w.get("t") == "sw"])
    print("screenshot:", d.capture(f"e3-{ITEM.split()[0].lower()}-qr-settings"))
    t = time.monotonic()
    if MODE == "real":
        # toggle "Enable QR scanner" ON first with a real click on the switch, then Confirm
        # the switches are not in the snapshot (tap blind spot); their centre is the centre of the
        # " OFF ... ON " label that HostSettings aligns on the switch (src/gui/screens/settings.py)
        sw = next(w for w in s.get("widgets", []) if str(w.get("text", "")).startswith(" OFF"))
        cx, cy = sw["x"] + sw["w"] // 2, sw["y"] + sw["h"] // 2
        d._mark()
        real_click(d, cx, cy)
        time.sleep(0.3)
        s = d.current_screen()
        print("   after real click on switch 1: (state not visible in the snapshot; see screenshot)")
        d._mark()
        cx, cy = button_center(s, "Confirm")
        real_click(d, cx, cy)
    else:
        d.click("Confirm")
    evs = []
    marker = d._marker_after_action()
    for _ in range(6):
        ev = d.gui.wait_screen(None, timeout=2.0 if not evs else 0.6, after_seq=marker)
        if ev is None:
            break
        evs.append(ev)
        marker = ev.get("seq", marker)
    for ev in evs:
        print(f"CONFIRM +{time.monotonic()-t:.2f}s -> {h.brief(ev)[:230]}")
        if ev.get("labels"):
            print("     labels:", json.dumps(ev["labels"], ensure_ascii=False)[:700])
    print("screenshot:", d.capture(f"e3-{ITEM.split()[0].lower()}-after-confirm"))
finally:
    d.close()
