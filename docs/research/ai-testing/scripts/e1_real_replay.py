"""E1: cross-check the tap-driven walk of the legacy UI with REAL pointer input (XTest into the private Xvfb).

  tap    : DFS over click-only edges with the tap, recording every screen's button geometry
  real   : the same DFS with every press done by a real pointer click; buttons outside the display
           are counted as unreachable-without-scroll and skipped
  + scroll test (real drag on the screen with the most off-screen buttons)
  + toggles: Communication > USB / QR / SD with the switch flipped ON by a real click, Confirm by real click
"""
import json
import os
import subprocess
import sys
import time

import h
import rq

rq.use_research_tap()
from specter_harness.spec import normalize_label  # noqa: E402

MODE = sys.argv[1] if len(sys.argv) > 1 else "tap"     # tap | real
MAXD = int(os.environ.get("E1_DEPTH", "3"))
MAXE = int(os.environ.get("E1_EDGES", "150"))
SKIP = ("back", "cancel", "reboot", "wipe", "lock", "delete", "remove", "reset", "generate new",
        "change pin", "enter recovery", "import recovery", "load key", "confirm", "next", "yes", "no", "ok",
        "scan qr", "open sd", "apply", "save",
        "change account number", "export multiple accounts")   # NumericScreen has no cancel: dead end
BACK = ("back", "cancel", "ok", "close", "no")
spec = json.loads((h.WT / "rust" / "model" / "spec.json").read_text())
MNEMONIC = spec["test_mnemonic"]["phrase"]

d = h.session(f"e1-{MODE}", screenshots=True)
screens, edges, offscreen = {}, {}, {}
T0 = time.monotonic()


def kOf(s):
    return (s.get("screen"), s.get("title"))


def bt(s):
    return frozenset(b.get("text") for b in s.get("buttons", []) if b.get("text"))


def same(btns, s):
    """Same screen? class/title alone is ambiguous (many menus are 'What do you want to do?'),
    and button lists can grow after async loading -> compare button sets by overlap."""
    a, b = btns, bt(s)
    return bool(a | b) and len(a & b) >= 0.5 * len(a | b)


def matches(s, hop):
    return kOf(s) == hop[1] and same(hop[2], s)


def visible(g):
    return bool(g) and g[0] >= 0 and g[1] >= 0 and g[0] + g[2] <= 480 and g[1] + g[3] <= 800


def xdo(*args):
    env = dict(os.environ, DISPLAY=d._backend.xvfb.display)
    env.pop("XAUTHORITY", None)
    subprocess.run(["xdotool", *args], check=True, env=env)


def real_geometry(label, s):
    """Geometry of a plain (non-keyboard) button with this label, None when it has none or is off the display."""
    for b in s["buttons"]:
        if b.get("text") == label and not b.get("key") and visible(b.get("g")):
            return b["g"]
    return None


def press(label, s):
    """Perform one press. Returns None or 'offscreen' (real mode, button not on the display)."""
    if MODE == "tap":
        d.click(label)
        return None
    g = real_geometry(label, s)
    if g is None:
        return "offscreen"
    xdo("mousemove", str(g[0] + g[2] // 2), str(g[1] + g[3] // 2), "click", "--delay", "60", "1")
    return None


def collect(marker, first=6.0, quiet=0.45):
    last = None
    while True:
        ev = d.gui.wait_screen(None, timeout=first if last is None else quiet, after_seq=marker)
        if ev is None:
            break
        last = ev
        marker = ev.get("seq", marker)
    time.sleep(0.1)
    return d.current_screen(timeout=15)


def press_wait(label, s, first=6.0, quiet=0.45):
    marker = d._marker()
    st = press(label, s)
    if st:
        return st, s
    return None, collect(marker, first, quiet)


def back_label(s):
    c = []
    for b in s.get("buttons", []):
        n = normalize_label(b.get("text") or "").lower()
        if n in BACK or (b.get("key") and n == "\uf053"):
            c.append(b["text"])
    return c[-1] if c else None


FALLBACK = []      # real mode: back controls without geometry (keyboard keys) -> the tap had to be used


def back_press(cur):
    """One 'back' navigation press: real click when the control has geometry, else the tap."""
    lab = back_label(cur)
    if lab is None:
        return None, cur
    marker = d._marker()
    if MODE == "real" and real_geometry(lab, cur) is None:
        FALLBACK.append([list(kOf(cur)), lab])
        d.click(lab)
        return None, collect(marker)
    st = press(lab, cur)
    if st:
        return st, cur
    return None, collect(marker)


def rec(s, path):
    k = kOf(s)
    variants = screens.setdefault(k, [])
    btns = [{"text": b.get("text"), "g": b.get("g"), "ina": bool(b.get("ina")), "key": bool(b.get("key"))}
            for b in s.get("buttons", []) if b.get("text")]
    if any([b["text"] for b in v["buttons"]] == [b["text"] for b in btns] for v in variants):
        return
    variants.append({"path": [hp[0] for hp in path], "buttons": btns, "popup": bool(s.get("popup"))})
    off = [b["text"] for b in btns if b["g"] and not visible(b["g"])]
    if off:
        offscreen.setdefault(k, []).extend(t for t in off if t not in offscreen[k])


def children(s):
    return [b["text"] for b in s.get("buttons", [])
            if b.get("text") and not b.get("key") and not b.get("ina")
            and normalize_label(b["text"]).lower() not in SKIP]


def goto(path):
    """Get back to the screen at the end of `path`: walk up to the root with back-like buttons,
    then replay the hops. None if any hop lands somewhere else."""
    cur = d.current_screen()
    for _ in range(12):
        if matches(cur, (None, ROOT_K, ROOT_BT)):
            break
        lab = back_label(cur)
        if lab is None:
            print(f"      nav: no back-like button on {kOf(cur)} {sorted(bt(cur))[:4]}", flush=True)
            return None
        st, cur = back_press(cur)
        if st:
            return None
    else:
        return None
    for hop in path:
        st, cur = press_wait(hop[0], cur)
        if st or not matches(cur, hop):
            print(f"      nav: hop {hop[0]!r} expected {hop[1]} got {kOf(cur)} {sorted(bt(cur))[:4]}", flush=True)
            return None
    return cur


def dfs(s, path, depth):
    k, sb = kOf(s), bt(s)
    rec(s, path)
    if depth >= MAXD:
        return
    for lab in children(s):
        if (k, lab) in edges:
            continue
        cur = d.current_screen()
        if not (kOf(cur) == k and same(sb, cur)):
            s2 = goto(path)
            if s2 is None:
                raise RuntimeError(f"lost navigation, cannot return to {k}")
            s = s2
        try:
            st, f = press_wait(lab, s)
        except AssertionError as e:      # device rejected the command
            edges[(k, lab)] = ("Error", str(e)[-70:])
            print(f"{len(edges):3d} {'  ' * depth}{(k[1] or k[0])[:30]} | {lab[:26]} -> REJECTED {str(e)[-60:]}", flush=True)
            continue
        dst = "offscreen" if st else kOf(f)
        edges[(k, lab)] = dst
        shown = "offscreen" if st else ((dst[1] or dst[0]) + ("" if dst != k else f" / {[t for t in bt(f) - bt(s)][:1]}"))
        print(f"{len(edges):3d} {'  ' * depth}{(k[1] or k[0])[:30]} | {lab[:26]} -> {shown[:60]}", flush=True)
        if len(edges) >= MAXE:
            return
        if not st and not same(sb, f) and f.get("screen") != "Alert":
            dfs(f, path + [(lab, kOf(f), bt(f))], depth + 1)
        cur = d.current_screen()
        if kOf(cur) == k and same(sb, cur):
            s = cur
            continue
        s2 = back_press(cur)[1]
        if s2 is None or not (kOf(s2) == k and same(sb, s2)):
            s2 = goto(path)
            if s2 is None:
                raise RuntimeError(f"lost navigation after {lab!r}")
        s = s2


def scroll_test():
    if not offscreen:
        print("scroll test: no screen with off-screen buttons")
        return
    k = max(offscreen, key=lambda x: len(offscreen[x]))
    s = goto(screens[k][0]["path"])
    print(f"\nscroll test on {k} off-screen={offscreen[k]}")
    print("  screenshot before:", d.capture(f"e1-{MODE}-scroll-before"))
    xdo("mousemove", "240", "640", "mousedown", "1", "sleep", "0.15")
    for i in range(1, 21):
        xdo("mousemove", "240", str(640 - 22 * i), "sleep", "0.02")
    xdo("mouseup", "1")
    time.sleep(0.6)
    s2 = d.current_screen()
    geo = {b["text"]: b.get("g") for b in s2["buttons"] if b.get("g")}
    print("  geometry after drag:", json.dumps(geo)[:600])
    print("  screenshot after:", d.capture(f"e1-{MODE}-scroll-after"))
    now = [t for t in offscreen[k] if visible(geo.get(t))]
    print("  formerly off-screen buttons now on the display:", now)
    if now:
        st, f = press_wait(now[-1], s2)
        print(f"  real click on {now[-1]!r} -> {kOf(f)}  screenshot:", d.capture(f"e1-{MODE}-scroll-click"))


def toggles():
    out = {}
    for item in ("USB communication", "QR scanner", "SD card"):
        s = goto(["Settings", "Communication", item])
        if s is None:
            print(f"toggles: cannot reach {item}")
            continue
        sw = next(w for w in s.get("widgets", []) if str(w.get("text", "")).startswith(" OFF"))
        x, y = sw["x"] + sw["w"] // 2, sw["y"] + sw["h"] // 2
        shot = d.capture(f"e1-{MODE}-{item.split()[0].lower()}-off")
        marker = d._marker()
        xdo("mousemove", str(x), str(y), "click", "--delay", "60", "1")
        d.gui.wait_screen(None, timeout=1.0, after_seq=marker)
        time.sleep(0.3)
        s = d.current_screen()
        shot2 = d.capture(f"e1-{MODE}-{item.split()[0].lower()}-on")
        _, f = press_wait("Confirm", s)
        out[item] = {"after": kOf(f), "labels": (f.get("labels") or [])[:6], "shots": [str(shot), str(shot2),
                      str(d.capture(f"e1-{MODE}-{item.split()[0].lower()}-confirm"))]}
        print(f"toggle {item!r} ON by real click + real Confirm -> {kOf(f)} labels={out[item]['labels']}")
    return out


ROOT_K = ROOT_BT = None
res = {"mode": MODE, "depth": MAXD}
try:
    h.to_main_menu(d)
    d.click("Enter recovery phrase")
    time.sleep(1.2)
    d.enter_mnemonic(MNEMONIC)
    time.sleep(0.5)
    d.press_key("<DONE>")
    time.sleep(1.2)
    s = d.current_screen(timeout=15)
    ROOT_K, ROOT_BT = kOf(s), bt(s)
    print("root:", ROOT_K, sorted(ROOT_BT), flush=True)
    t = time.monotonic()
    try:
        dfs(s, [], 0)
    except RuntimeError as e:
        print("WALK ABORTED:", e)
        res["aborted"] = str(e)
    res["walk_seconds"] = round(time.monotonic() - t, 1)
    res["fallback"] = FALLBACK
    print(f"walk: {len(screens)} screens, {len(edges)} edges, {res['walk_seconds']} s; "
          f"screens with off-screen buttons: {len(offscreen)}")
    for k, v in offscreen.items():
        print(f"   off-screen on {k[1] or k[0]}: {v}")
    if MODE == "real":
        scroll_test()
        res["toggles"] = toggles()
finally:
    d.close()
    res.update({"root": ROOT_K, "screens": [[list(k), v] for k, v in screens.items()],
                "edges": [[list(k), lab, list(v) if v != "offscreen" else v] for (k, lab), v in edges.items()],
                "offscreen": [[list(k), v] for k, v in offscreen.items()]})
    (h.OUT / f"e1-{MODE}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(f"total {time.monotonic() - T0:.1f} s -> {h.OUT / f'e1-{MODE}.json'}")
