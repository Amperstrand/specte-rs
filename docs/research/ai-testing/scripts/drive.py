"""Drive a fresh legacy device from the command line and print every screen.

  netns-exec python drive.py [STEP ...]      STEP = click:<label> | pin:<digits> | text:<s> | key:<k> | qr:<data>
                                            usb:<request> | confirm:<label>... | shot:<name> | wait:<s> | raw

Every step is followed by a dump of the screens observed within ~1.5 s.
"""
import json
import sys
import time

import h


def dump(tag, snaps):
    for s in snaps:
        extra = ""
        if s.get("labels"):
            extra += " labels=" + json.dumps(s["labels"], ensure_ascii=False)[:300]
        if s.get("message"):
            extra += f" message={s['message']!r}"
        print(f"  [{tag}] {h.brief(s)}{extra}", flush=True)


def observe(d, quiet=0.6):
    marker = d._marker_after_action()
    last, snaps = None, []
    for _ in range(8):
        ev = d.gui.wait_screen(None, timeout=3.0 if last is None else quiet, after_seq=marker)
        if ev is None:
            break
        last = ev
        marker = ev.get("seq", marker)
        snaps.append(ev)
    if last is None:
        snaps.append(d.current_screen(timeout=15))
    return snaps


d = h.session("drive")
try:
    s = d.current_screen(timeout=60)
    dump("boot", [s])
    for st in sys.argv[1:]:
        kind, _, arg = st.partition(":")
        t = time.monotonic()
        if kind == "click":
            d.click(arg)
        elif kind == "pin":
            d.enter_pin(arg)
        elif kind == "text":
            d.type_text(arg)
        elif kind == "key":
            d.press_key(arg)
        elif kind == "mnemonic":
            d.enter_mnemonic(arg)
        elif kind == "qr":
            if d._backend.qr is None:
                d._backend.qr = __import__("specter_harness.legacy_sim", fromlist=["x"]).LineChannel(22849)
            d._backend.qr.send_line(arg)
        elif kind == "usb":
            resp = d.host_query(arg)
            print(f"  usb {arg!r} -> {resp[:300]!r}", flush=True)
        elif kind == "confirm":
            for _ in range(6):
                ev = d.gui.wait_screen(lambda e: bool(e.get("popup")), timeout=3.0)
                if ev is None:
                    break
                dump("popup", [ev])
                d.click(arg)
        elif kind == "shot":
            print("  screenshot:", d.capture(arg), flush=True)
            continue
        elif kind == "wait":
            time.sleep(float(arg))
        elif kind == "raw":
            print("  RAW", json.dumps(d.current_screen(), ensure_ascii=False)[:3000])
            continue
        else:
            print("unknown step", st)
            break
        snaps = observe(d)
        dump(f"{st} +{time.monotonic()-t:.2f}s", snaps)
finally:
    cwd = d._backend.cwd if d._backend is not None else None
    fs = cwd / "fs" if cwd else None
    if fs and fs.exists():
        for p in sorted(fs.rglob("*")):
            print("  fs:", p.relative_to(fs), p.stat().st_size if p.is_file() else "")
    d.close()
