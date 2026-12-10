"""E2: heap behaviour of one long legacy-simulator session (why the E1 walk died).

  Cycles of  Master public keys > Single key > Close > Back  (a fresh XPubScreen each time),
  heap read after an explicit gc.collect() at every return to the main menu.
  env: CYCLES (default 15), SPECTER_TAP_PRUNE=1 for the registry-pruning research tap.
"""
import json
import os
import sys
import time

import h
import rq

rq.use_research_tap()
spec = json.loads((h.WT / "rust" / "model" / "spec.json").read_text())
CYCLES = int(os.environ.get("CYCLES", "15"))
TAG = ("noretain" if os.environ.get("SPECTER_TAP_NORETAIN") else
       "prune" if os.environ.get("SPECTER_TAP_PRUNE") else "stock")
d = h.session(f"e2-{TAG}")
rows = []


def gc():
    d.gui.command({"cmd": "gc"}, timeout=10)
    time.sleep(0.1)
    s = d.current_screen(timeout=15)
    reg = s.get("regs") or {}
    return s.get("mem"), (reg.get("btns"), reg.get("lbls"), reg.get("cb1"), reg.get("cb2"))


def wait(quiet=0.5):
    last = None
    marker = d._marker()
    time.sleep(0.05)
    while True:
        ev = d.gui.wait_screen(None, timeout=3.0 if last is None else quiet, after_seq=marker)
        if ev is None:
            break
        last = ev
        marker = ev.get("seq", marker)
    return d.current_screen(timeout=15)


t0 = time.monotonic()
try:
    h.to_main_menu(d)
    m0 = gc()
    print(f"[{TAG}] after boot + PIN: mem={m0[0]} regs={m0[1]}  ({time.monotonic() - t0:.1f} s)")
    d.click("Enter recovery phrase")
    time.sleep(1.0)
    d.enter_mnemonic(spec["test_mnemonic"]["phrase"])
    time.sleep(0.4)
    d.press_key("<DONE>")
    time.sleep(1.0)
    s = wait()
    m1 = gc()
    print(f"[{TAG}] after key recovery: mem={m1[0]} regs={m1[1]} screen={s.get('title')!r}")
    for i in range(CYCLES):
        for lab in ("Master public keys", "Single key"):
            d.click(lab)
            s = wait()
        ok = s.get("screen") == "XPubScreen" and bool(s.get("buttons"))
        d.click("Close")
        wait()
        d.click("\uf053 Back")
        s = wait()
        m = gc()
        rows.append([i, m[0], m[1], ok, s.get("screen")])
        print(f"[{TAG}] cycle {i:2d}: mem={m[0]:>7} regs(btns,lbls,cb1,cb2)={m[1]} xpub_buttons_ok={ok} at={s.get('screen')}", flush=True)
        if not ok or s.get("screen") != "Menu":
            print(f"[{TAG}] navigation broken, stop")
            break
    mem = [r[1] for r in rows if r[1] is not None]
    if len(mem) > 2:
        print(f"[{TAG}] heap slope: {(mem[-1] - mem[0]) / (len(mem) - 1):+.0f} bytes/cycle over {len(mem)} cycles")
finally:
    d.close()
    (h.OUT / f"e2-{TAG}.json").write_text(json.dumps({"tag": TAG, "boot": m0, "rows": rows}, indent=1))
