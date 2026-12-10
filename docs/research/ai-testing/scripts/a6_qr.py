"""A6: QR input injection (scanner emulation, TCP 22849) and QR output capture (research tap).

  psbt     : a PSBT for the device key is scanned -> signing flow -> signed PSBT shown as QR
  garbage  : text the device does not understand
  wallet   : a descriptor is scanned -> add-wallet flow (if the legacy firmware supports it)
"""
import json
import sys
import time

import h
import rq

rq.use_research_tap()
from specter_harness.legacy_sim import LineChannel  # noqa: E402
from specter_harness.spec import normalize_label  # noqa: E402

spec = json.loads((h.WT / "rust" / "model" / "spec.json").read_text())
PSBT = spec["commands"]["sign"]["example"]["request"].split(" ", 1)[1]
MNEMONIC = spec["test_mnemonic"]["phrase"]
XPUB = spec["commands"]["xpub"]["example"]["response"]
MODE = sys.argv[1] if len(sys.argv) > 1 else "psbt"
DATA = {"psbt": PSBT, "garbage": "hello world, not a QR code the device understands",
        "wallet": "wpkh([73c5da0a/84h/1h/0h]%s/0/*)" % XPUB}[MODE]

d = h.session("a6-" + MODE, screenshots=True)
log = h.OUT / ("a6-" + MODE) / "sim.log"


def observe(quiet=0.8, first=6.0):
    marker = d._marker_after_action()
    last, out = None, []
    while True:
        ev = d.gui.wait_screen(None, timeout=first if last is None else quiet, after_seq=marker)
        if ev is None:
            break
        last = ev
        marker = ev.get("seq", marker)
        out.append(ev)
    if last is None:
        out.append(d.current_screen(timeout=15))
    return out


def show(tag, snaps):
    for s in snaps:
        print(f"  [{tag}] {h.brief(s)[:200]}")
        labs = [l for l in (s.get("labels") or []) if l]
        if labs:
            print("        labels:", json.dumps(labs, ensure_ascii=False)[:330])
        if s.get("qr"):
            print("        qr:", json.dumps(s["qr"], ensure_ascii=False)[:200])
            print("        screenshot with QR:", d.capture("a6-%s-qr" % MODE))
            (h.OUT / ("a6-%s-qr-payload.txt" % MODE)).write_text(s["qr"]["head"])


try:
    s = h.to_main_menu(d)
    d.click("Enter recovery phrase")
    observe()
    d.enter_mnemonic(MNEMONIC)
    d.press_key("<DONE>")
    show("menu", observe()[-1:])
    t = time.monotonic()
    d.click("Scan QR code")
    d.gui.wait_screen(None, timeout=10)
    assert d._backend.qr is not None, "no QR channel (port 22849 was not open at boot)"
    d._mark()
    d._backend.qr.send_line(DATA)
    s = observe(first=8.0)
    show(f"QR {MODE} injected ({len(DATA)} chars), first event +{time.monotonic()-t:.2f}s", s)
    cur = s[-1]
    for i in range(14):
        btns = [b.get("text") for b in cur.get("buttons", []) if b.get("text")]
        pick = next((b for b in btns if normalize_label(b) in ("Confirm", "Yes", "OK", "Next", "Continue")), None)
        if pick is None:
            print(f"  nothing to confirm on {h.brief(cur)[:120]}; stop")
            break
        d.click(pick)
        s = observe()
        show(f"click {pick!r}", s)
        cur = s[-1]
    time.sleep(0.8)
    resp = d.gui.command({"cmd": "qr"})
    data = (resp or {}).get("data")
    print(f"QR OUTPUT: {len(data) if data else 0} chars; head={str(data)[:160]!r}")
    if data:
        (h.OUT / ("a6-%s-qr-out.txt" % MODE)).write_text(data)
    print("screenshot:", d.capture(f"a6-{MODE}-final"))
finally:
    d.close()
print("--- firmware log lines 'QR on screen:':", sum(1 for l in log.read_text(errors='replace').splitlines() if l.startswith("QR on screen:")))
