"""A1: boot the legacy simulator once, time every phase, print what the tap reports."""
import json
import time

import h

t0 = time.monotonic()
d = h.session("a1")
t_create = time.monotonic() - t0
s, t_first = h.timed(d.current_screen, timeout=60)
print(f"start+first screen: create {t_create:.2f}s, first snapshot {t_first:.2f}s  (t=+{time.monotonic()-t0:.2f}s)")
print("  ", h.brief(s))
print("   labels:", s.get("labels"))
print("   widgets:", len(s.get("widgets", [])), "keys:", sorted(s.keys()))
print("   first widgets:", json.dumps(s.get("widgets", [])[:4]))
d.enter_pin(h.PIN)
s, t1 = h.timed(d.gui.wait_screen, None, timeout=15)
print(f"after PIN #1 (+{time.monotonic()-t0:.2f}s): {h.brief(s)}")
d.enter_pin(h.PIN)
s, t2 = h.timed(d.gui.wait_screen, None, timeout=15)
print(f"after PIN #2 (+{time.monotonic()-t0:.2f}s): {h.brief(s)}")
s, t3 = h.timed(d.current_screen)
print(f"re-emit snapshot: {t3*1000:.1f} ms, bytes={len(json.dumps(s))}")
s, t4 = h.timed(d.click, "Settings")
s, t5 = h.timed(d.gui.wait_screen, None, timeout=10)
print(f"click 'Settings': cmd {t4*1000:.0f} ms, screen event {t5*1000:.0f} ms -> {h.brief(s)}")
# timing precision: how long between click and the screen event for 10 clicks back and forth
lat = []
for i in range(5):
    ta = time.monotonic()
    d.click("Back")
    d.gui.wait_screen(None, timeout=10)
    tb = time.monotonic()
    d.click("Settings")
    d.gui.wait_screen(None, timeout=10)
    tc = time.monotonic()
    lat += [(tb - ta) * 1000, (tc - tb) * 1000]
print(f"click->screen latency ms (10 transitions): min {min(lat):.0f} median {sorted(lat)[len(lat)//2]:.0f} max {max(lat):.0f}")
_, t_stop = h.timed(d.close)
print(f"stop: {t_stop:.2f}s")
print("cwd leftovers:", sorted(p.name for p in __import__('pathlib').Path('/tmp').glob('specter-sim-*'))[:5])
