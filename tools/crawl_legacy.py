#!/usr/bin/env python3
"""Record the legacy firmware by walking it (device-guided crawl).

  tools/netns-exec .venv/bin/python tools/crawl_legacy.py crawl [--sessions N] [--seconds S] [--resume]
  tools/netns-exec .venv/bin/python tools/crawl_legacy.py host  [--resume]
  .venv/bin/python tools/crawl_legacy.py stories [--max N] [--out FILE]
  .venv/bin/python tools/crawl_legacy.py verify [--in FILE]

The hand-written stories follow the spec. The crawler does not: at every screen
it reads the buttons the device itself reports and presses each enabled one,
recording where the user lands. So it discovers screens and transitions the
spec does not know about, and the recorded paths become stories whose
expectations are the legacy firmware's own output (the oracle).

Each session boots a fresh device, replays a known path to a screen that still
has unpressed buttons and continues from there. Screens are identified by
class, title, note and button list with volatile text (fingerprints, mnemonics,
addresses) masked, so a path recorded in one session replays in the next.

Output: build/crawl/legacy_sim/crawl.json (nodes, edges, skipped buttons) and
host.json (every host command, confirmed and declined). `stories` selects a
small path cover and writes spec/stories/recorded.json; `verify` replays the
recorded stories through the spec model and reports where the spec diverges.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

OUT_DIR = ROOT / "build" / "crawl" / "legacy_sim"
CRAWL_FILE = OUT_DIR / "crawl.json"
HOST_FILE = OUT_DIR / "host.json"
STORY_FILE = ROOT / "spec" / "stories" / "recorded.json"
EDGE_FILE = ROOT / "spec" / "stories" / "recorded_edges.json"   # nightly tier, see gen_robot.py
NIGHTLY_TAG = "edge"
PHRASE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon about abandon about"
PIN = "1234"
NETWORK = "regtest"  # DeviceSession default network of the legacy simulator
WRONG_PIN = "9999"
MAX_DEPTH = 40

from specter_harness.device import DeviceSession, key_name  # noqa: E402
from specter_harness.expectations import LEGACY_CLASS_TO_TEMPLATE, snapshot_template  # noqa: E402
from specter_harness.device import key_name  # noqa: E402
from specter_harness.spec import load_spec, normalize_label  # noqa: E402

LETTERS = {chr(c) for c in range(ord("a"), ord("z") + 1)} | {chr(c) for c in range(ord("A"), ord("Z") + 1)}
BACK_LIKE = {"Back", "Cancel", "Close", "No", "Done", "Abort"}
DESTRUCTIVE = ("Wipe", "Delete", "Remove", "Reboot", "Generate", "Recover", "Reset", "Restore", "Lock",
               "Change", "Factory", "Forget", "Erase", "Overwrite")
CONFIRM_LIKE = ("Confirm", "Yes", "Next", "Save", "OK", "Done")


# ------------------------------------------------------------------ identity
def mask(text: str | None) -> str | None:
    """Replace volatile text (fingerprints, mnemonics, xpubs, paths, counters)."""
    if not text:
        return text
    text = re.sub(r"(Firmware version )\S+", r"\1<ver>", text)  # unix build says "unknown", devices say 1.10.5
    # a session's network is changed by whatever ran before in it (a device recorded on Liquid
    # Regtest, a simulator on regtest): the label names that hidden state, so it is volatile
    text = re.sub(r"Switch network \([^)]*\)", "Switch network (<network>)", text)
    text = re.sub(r"\b[0-9a-fA-F]{6,}\b", "<hex>", text)
    text = re.sub(r"[1-9A-HJ-NP-Za-km-z]{20,}", "<b58>", text)
    text = re.sub(r"m/(?:\d+h?/){1,}[\d*h*/]*", "<path>", text)
    text = re.sub(r"\b\d{2,}\b", "<n>", text)
    text = re.sub(r"(?:[a-z]{3,8}\s+){5,}[a-z]{3,8}", "<words>", text)
    return text


def sid_of(snap: dict) -> str:
    buttons = [normalize_label(b.get("text", "")) for b in snap.get("buttons", [])
               if not b.get("key") and not b.get("ina")]
    return json.dumps([snap.get("screen"), bool(snap.get("popup")), mask(snap.get("title")),
                       mask(snap.get("note")), buttons], ensure_ascii=False)


def trim(snap: dict) -> dict:
    out = {k: snap.get(k) for k in ("screen", "popup", "title", "note", "labels", "message", "network")}
    out["buttons"] = [{k: b.get(k) for k in ("text", "has_value", "value", "ina", "key")} for b in snap.get("buttons", [])]
    return out


def short(snap: dict | None) -> str:
    if not snap:
        return "?"
    return f"{snap.get('screen')}{'+popup' if snap.get('popup') else ''} {str(snap.get('title'))[:44]!r}"


def is_back(label: str) -> bool:
    n = normalize_label(label)
    return n in BACK_LIKE or n.startswith("Back")


def is_destructive(label: str) -> bool:
    return any(w.lower() in label.lower() for w in DESTRUCTIVE)


# ----------------------------------------------------------------- candidates
def key_step(snap: dict, name: str) -> dict | None:
    """A confirm key of a btnm keyboard/keypad, if it is active."""
    want = key_name(name)
    for b in snap.get("buttons", []):
        if b.get("key") and b.get("text") == want and not b.get("ina"):
            return {"do": "key", "value": name}
    return None


def skipped_buttons(snap: dict) -> list[str]:
    """Buttons the crawler refuses to press (confirming a reboot kills the simulator)."""
    if not snap.get("popup"):
        return []
    if "reboot" not in json.dumps([snap.get("title"), snap.get("labels")]).lower():
        return []
    return [b["text"] for b in snap.get("buttons", []) if b.get("text") and not b.get("ina") and not is_back(b["text"])]


def candidates(snap: dict) -> list[dict]:
    """What a user can do on this screen. One candidate = a small script of steps."""
    cls = snap.get("screen")
    btns = snap.get("buttons", [])
    keys = [b for b in btns if b.get("key")]
    active = [b for b in btns if not b.get("key") and not b.get("ina") and b.get("text")]
    if cls == "RecoverMnemonicScreen":
        steps = [{"do": "mnemonic", "value": PHRASE}]
        k = key_step(snap, "<OK>")
        if k:
            steps.append(k)
        return [{"steps": steps}]
    if cls == "NewMnemonicScreen":
        return [{"steps": [{"do": "key", "value": "<DONE>"}]}]
    if cls == "PINScreen":
        return [{"steps": [{"do": "pin", "value": PIN}]}, {"steps": [{"do": "pin", "value": WRONG_PIN}]}]
    if keys:
        texts = [k["text"] for k in keys]
        if sum(t in "0123456789" for t in texts) >= 8 and not any(t in LETTERS for t in texts):
            steps = [{"do": "digits", "value": "1"}]
        else:
            steps = [{"do": "type", "value": "crawl"}]
        for name in ("<DONE>", "<OK>"):
            k = key_step(snap, name)
            if k:
                steps.append(k)
                break
        return [{"steps": steps}]
    out = []
    skip = set(skipped_buttons(snap))
    for i, b in enumerate(active):
        if b["text"] in skip:
            continue
        out.append({"steps": [{"do": "click", "label": b["text"]}], "order": (is_back(b["text"]), is_destructive(b["text"]), i)})
    out.sort(key=lambda c: c["order"])
    for c in out:
        c.pop("order")
    return out


def ckey(steps: list[dict]) -> str:
    return json.dumps(steps, ensure_ascii=False)


# --------------------------------------------------------------------- device
class SessionDead(Exception):
    pass


DEAD = (BrokenPipeError, ConnectionError, TimeoutError, OSError)


def perform(d: DeviceSession, steps: list[dict]) -> None:
    for st in steps:
        if st["do"] == "click":
            d.click(st["label"])
        elif st["do"] == "key":
            d.press_key(st["value"])
        elif st["do"] == "pin":
            d.enter_pin(st["value"])
        elif st["do"] in ("text", "type", "digits", "mnemonic"):
            # the stories say "text" (the spec's action); the crawler's own scripts say "type"
            getattr(d, {"text": "type_text", "type": "type_text", "digits": "enter_digits",
                        "mnemonic": "enter_mnemonic"}[st["do"]])(st["value"])
        else:
            raise ValueError(f"unknown step {st}")


def observe(d: DeviceSession, quiet: float = 0.8) -> dict:
    """Screens shown after an action; returns the last one (or the unchanged screen)."""
    marker = d._marker_after_action()
    last = None
    for _ in range(8):
        ev = d.gui.wait_screen(None, timeout=3.0 if last is None else quiet, after_seq=marker)
        if ev is None:
            break
        last = ev
        marker = ev.get("seq", marker)
        d.trace.add_screen(ev)
    if last is None:
        last = d.current_screen(timeout=15)
    return last


def boot(d: DeviceSession, ctx: dict) -> dict:
    """Fresh device: set a PIN, land on the initial menu. The screens seen are the boot identity."""
    ctx.setdefault("boot_screens", [])
    snap = d.current_screen(timeout=60)
    ctx["boot_sids"].add(sid_of(snap))
    if not ctx["boot_screens"]:
        ctx["boot_screens"].append(trim(snap))
    d.enter_pin(PIN)
    snap = observe(d)
    ctx["boot_sids"].add(sid_of(snap))
    if len(ctx["boot_screens"]) < 2:
        ctx["boot_screens"].append(trim(snap))
    d.enter_pin(PIN)
    snap = observe(d, quiet=1.2)
    if len(ctx["boot_screens"]) < 3:
        ctx["boot_screens"].append(trim(snap))
    return snap


def bfs_paths(ctx: dict, root: str) -> dict[str, list[dict]]:
    """Shortest list of edges from `root` to every node reached so far."""
    parent: dict[str, tuple[str, dict] | None] = {root: None}
    queue = [root]
    while queue:
        cur = queue.pop(0)
        for e in ctx["edges"]:
            if e["from"] == cur and e.get("to") and e["to"] not in parent:
                parent[e["to"]] = (cur, e)
                queue.append(e["to"])
    paths = {}
    for node in parent:
        path = []
        cur = node
        while parent[cur] is not None:
            prev, e = parent[cur]
            path.append(e)
            cur = prev
        paths[node] = list(reversed(path))
    return paths


def fresh_candidates(ctx: dict, node: str) -> list[dict]:
    snap = ctx["nodes"].get(node)
    if snap is None:
        return []
    return [c for c in candidates(snap) if (node, ckey(c["steps"])) not in ctx["tried"]]


def remember_node(ctx: dict, node: str, snap: dict) -> None:
    if node not in ctx["nodes"]:
        ctx["nodes"][node] = trim(snap)
        seen = {(s["node"], s["label"]) for s in ctx["skipped"]}
        for label in skipped_buttons(snap):
            if (node, label) not in seen:
                ctx["skipped"].append({"node": node, "label": label, "screen": short(snap)})


def explore(d: DeviceSession, ctx: dict, snap: dict, deadline: float, log) -> None:
    depth = 0
    cur = sid_of(snap)
    while depth < MAX_DEPTH and time.monotonic() < deadline:
        remember_node(ctx, cur, snap)
        fresh = fresh_candidates(ctx, cur)
        if not fresh:
            # walk back through a known back button to continue elsewhere in this session
            back = None
            for b in snap.get("buttons", []):
                if not b.get("ina") and b.get("text") and is_back(b["text"]):
                    e = ctx["tried"].get((cur, ckey([{"do": "click", "label": b["text"]}])))
                    if e and e.get("to") and e["to"] != cur:
                        back = (b["text"], e)
                        break
            if back is None:
                return
            label, e = back
            try:
                d.click(label)
                snap = observe(d)
            except Exception as ex:  # noqa: BLE001
                raise SessionDead(str(ex))
            if sid_of(snap) in ctx["boot_sids"] or sid_of(snap) != e["to"]:
                return
            cur = sid_of(snap)
            depth += 1
            continue
        c = fresh[0]
        edge = {"from": cur, "steps": c["steps"], "to": None, "snap": None, "session": ctx["session"]}
        ctx["tried"][(cur, ckey(c["steps"]))] = edge
        ctx["edges"].append(edge)
        what = c["steps"][-1].get("label") or c["steps"][-1].get("value")
        try:
            perform(d, c["steps"])
            snap = observe(d)
        except Exception as ex:  # noqa: BLE001
            msg = str(ex)
            edge["error"] = msg[:300]
            log(f"  ! {short(ctx['nodes'][cur])} {what!r}: {type(ex).__name__} {msg[:110]}")
            if isinstance(ex, DEAD) or "did not answer" in msg:
                raise SessionDead(msg)
            try:
                snap = d.current_screen(timeout=8)
            except Exception as ex2:  # noqa: BLE001
                raise SessionDead(str(ex2))
            cur = sid_of(snap)
            continue
        new = sid_of(snap)
        edge["to"] = new
        edge["snap"] = trim(snap)
        remember_node(ctx, new, snap)
        log(f"  {short(ctx['nodes'][cur])} --{what}--> {short(snap)}")
        if new in ctx["boot_sids"]:
            return  # the device was wiped or reset: nothing of this session is left
        cur = new
        depth += 1


def replay(d: DeviceSession, ctx: dict, path: list[dict], log) -> dict | None:
    if not path:
        return d.current_screen(timeout=15)
    for e in path:
        try:
            perform(d, e["steps"])
            snap = observe(d)
        except Exception as ex:  # noqa: BLE001
            if isinstance(ex, DEAD):
                raise SessionDead(str(ex))
            log(f"  replay failed at {short(ctx['nodes'].get(e['from']))}: {type(ex).__name__} {str(ex)[:110]}")
            return None
        if sid_of(snap) != e["to"]:
            log(f"  replay diverged at {short(ctx['nodes'].get(e['from']))}: got {short(snap)}, recorded {short(e.get('snap'))}")
            return None
    return snap


def new_session() -> DeviceSession:
    return DeviceSession(target="legacy_sim", fresh=True, artifacts=str(OUT_DIR / "sessions"))


def save(ctx: dict) -> None:
    done = {k: v for k, v in ctx.items() if k != "tried"}
    done["boot_sids"] = sorted(ctx["boot_sids"])
    CRAWL_FILE.write_text(json.dumps(done, indent=1, ensure_ascii=False))


def crawl(args) -> int:
    ctx = {"nodes": {}, "edges": [], "tried": {}, "skipped": [], "boot_sids": set(), "sessions": [], "boot_screens": []}
    if CRAWL_FILE.exists() and args.resume:
        old = json.loads(CRAWL_FILE.read_text())
        for k in ("nodes", "edges", "skipped", "boot_screens"):
            ctx[k] = old.get(k, [])
        ctx["boot_sids"] = set(old.get("boot_sids", []))
        ctx["tried"] = {(e["from"], ckey(e["steps"])): e for e in ctx["edges"]}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    logf = open(OUT_DIR / "crawl.log", "a" if args.resume else "w")

    def log(msg: str) -> None:
        logf.write(msg + "\n")
        logf.flush()

    deadline = time.monotonic() + args.seconds
    started = time.monotonic()
    session = 0
    stale = 0
    while session < args.sessions and time.monotonic() < deadline:
        paths = bfs_paths(ctx, ctx.get("root") or "")
        target = None
        for node, path in sorted(paths.items(), key=lambda kv: len(kv[1])):
            if node != ctx.get("root") and node in ctx["boot_sids"]:
                continue
            if fresh_candidates(ctx, node):
                target = (node, path)
                break
        if target is None and ctx.get("root"):
            break
        session += 1
        ctx["session"] = session
        d = None
        try:
            d = new_session()
            snap = boot(d, ctx)
            root = sid_of(snap)
            if not ctx.get("root"):
                ctx["root"] = root
                log(f"root: {short(snap)}")
            if root != ctx["root"]:
                log(f"session {session}: unexpected boot screen {short(snap)}")
                continue
            if target is None:
                log(f"session {session}: first pass from the root")
                explore(d, ctx, snap, min(deadline, time.monotonic() + 240), log)
                continue
            node, path = target
            log(f"session {session}: target {short(ctx['nodes'][node])} via {len(path)} steps")
            snap = replay(d, ctx, path, log)
            if snap is None:
                stale += 1
                for e in path:
                    if e.get("to") == node:
                        e["to"] = None  # the path no longer holds: route around it
                continue
            explore(d, ctx, snap, min(deadline, time.monotonic() + 240), log)
        except SessionDead as ex:
            log(f"session {session}: device died: {str(ex)[:120]}")
        except Exception as ex:  # noqa: BLE001
            log(f"session {session}: {type(ex).__name__}: {str(ex)[:200]}")
        finally:
            if d is not None:
                try:
                    d.close()
                except Exception:  # noqa: BLE001
                    pass
            ctx["sessions"].append({"n": session, "edges": len(ctx["edges"]), "nodes": len(ctx["nodes"])})
            ctx["seconds"] = round(time.monotonic() - started)
            save(ctx)
    ctx["stale_paths"] = ctx.get("stale_paths", 0) + stale
    save(ctx)
    print(f"crawl: {len(ctx['edges'])} edges, {len(ctx['nodes'])} screens, {len(ctx['skipped'])} skipped buttons, "
          f"{session} sessions, {ctx['seconds']} s, {stale} stale paths")
    return 0


# ----------------------------------------------------------------------- host
def host_requests() -> list[tuple[str, str, bool]]:
    spec = load_spec()
    out = []
    for cid, c in spec["commands"].items():
        ex = (c.get("example") or {}).get("request")
        if ex:
            out.append((cid, ex, cid in ("setlabel", "import_mnemonic", "set_mnemonic", "addwallet")))
    extra = [
        ("getrandom", "getrandom", False),
        ("getlabel", "getlabel", False),
        ("setlabel", "setlabel Crawl", True),
        ("signmessage", "signmessage m/44h/1h/0h/0 ascii:hello", False),
        ("slip77", "slip77 Default", False),
        ("backup", "backup", False),
        ("import_mnemonic", "import_mnemonic " + PHRASE, True),
        ("set_mnemonic", "set_mnemonic " + PHRASE, True),
        ("showaddr", "showaddr Default 0", False),
        ("verify_address", "verify_address Default 0", False),
    ]
    have = {c for c, *_ in out}
    for s in spec["stories"]:
        for st in s["steps"]:
            if st.get("action") == "host" and st["request"].startswith("addwallet") and "addwallet" not in have:
                out.append(("addwallet", st["request"], True))
                have.add("addwallet")
    out += [e for e in extra if e[0] not in have]
    return out


def crawl_host(args) -> int:
    """Every host command from the main menu, once confirmed and once declined."""
    ctx = json.loads(CRAWL_FILE.read_text())
    results: list[dict] = []
    if HOST_FILE.exists() and args.resume:
        results = json.loads(HOST_FILE.read_text())
    done = {(r["cmd"], r["variant"]) for r in results}

    def find(label: str, frm: str | None = None, do: str = "click") -> dict | None:
        for e in ctx["edges"]:
            if e.get("to") and len(e["steps"]) == 1 and e["steps"][0]["do"] == do and \
                    (frm is None or e["from"] == frm) and e["steps"][0].get("label") == label or \
                    (e.get("to") and len(e["steps"]) == 1 and frm and e["from"] == frm and do == "key" and e["steps"][0]["do"] == do and e["steps"][0].get("value") == label):
                return e
        return None

    usb = [e for e in ctx["edges"] if e.get("to") and len(e["steps"]) == 1 and e["steps"][0]["do"] == "click"
           and normalize_label(e["steps"][0]["label"]) == "USB"]
    gen = next((e for e in ctx["edges"] if e.get("to") and len(e["steps"]) == 1
                and e["steps"][0].get("label") == "Generate new key"), None)
    done_edge = next((e for e in ctx["edges"] if gen and e["from"] == gen["to"] and e.get("to")), None) if gen else None
    if not (usb and gen and done_edge):
        print("host crawl: the menu crawl has not yet found 'Generate new key', its Done button and the USB toggle")
        return 1
    paths = bfs_paths(ctx, done_edge["to"])
    to_usb = next((p for node, p in paths.items() if p and p[-1] in usb), None)
    if to_usb is None:
        print("host crawl: no path from the main menu to the USB toggle")
        return 1

    def pick(ev: dict, variant: str) -> str | None:
        active = [b["text"] for b in ev.get("buttons", []) if b.get("text") and not b.get("ina")]
        if variant == "cancel":
            for t in active:
                if is_back(t):
                    return t
            return active[0] if active else None
        best = None
        for t in active:
            n = normalize_label(t)
            for i, w in enumerate(CONFIRM_LIKE):
                if n == w or n.endswith(w):
                    if best is None or i < best[0]:
                        best = (i, t)
        return best[1] if best else (active[-1] if active else None)

    def to_main_menu(d: DeviceSession, snap: dict) -> dict:
        for _ in range(6):
            if snap.get("screen") == "Menu" and not snap.get("popup") and any(
                    normalize_label(b.get("text", "")) == "Wallets" for b in snap.get("buttons", [])):
                return snap
            backs = [b["text"] for b in snap.get("buttons", []) if b.get("text") and not b.get("ina") and is_back(b["text"])]
            if not backs:
                return snap
            d.click(backs[0])
            snap = observe(d)
        return snap

    for cmd, request, _stateful in host_requests():
        for variant in ("confirm", "cancel"):
            if (cmd, variant) in done:
                continue
            rec = {"cmd": cmd, "request": request, "variant": variant, "popups": [], "response": None, "error": None}
            d = None
            try:
                d = new_session()
                boot(d, {"boot_sids": set()})
                snap = replay(d, ctx, [gen, done_edge], lambda m: None)
                if snap is None:
                    raise RuntimeError("could not generate a key")
                snap = replay(d, ctx, to_usb, lambda m: None)
                if snap is None:
                    raise RuntimeError("could not reach the USB toggle")
                d.click(to_usb[-1]["steps"][0]["label"])
                snap = observe(d)
                snap = to_main_menu(d, snap)
                if not any(normalize_label(b.get("text", "")) == "Wallets" for b in snap.get("buttons", [])):
                    raise RuntimeError(f"not at the main menu after enabling USB: {short(snap)}")

                def confirm() -> None:
                    for _ in range(12):
                        marker = d._marker()
                        ev = d.gui.wait_screen(lambda e: bool(e.get("popup")), timeout=4.0, after_seq=marker)
                        if ev is None:
                            return
                        rec["popups"].append(trim(ev))
                        label = pick(ev, variant)
                        if label is None:
                            return
                        d.click(label)
                        time.sleep(0.2)

                resp = d.host_query(request, confirm=confirm)
                rec["response"] = resp.decode("utf-8", "replace")
            except Exception as ex:  # noqa: BLE001
                rec["error"] = f"{type(ex).__name__}: {str(ex)[:200]}"
            finally:
                if d is not None:
                    try:
                        d.close()
                    except Exception:  # noqa: BLE001
                        pass
            results.append(rec)
            HOST_FILE.write_text(json.dumps(results, indent=1, ensure_ascii=False))
            print(f"host {cmd} [{variant}]: {len(rec['popups'])} popups, {(rec['response'] or rec['error'] or '')[:70]!r}")
    return 0


# --------------------------------------------------------------------- stories
def expect_from(snap: dict) -> dict:
    e: dict = {}
    known = set(LEGACY_CLASS_TO_TEMPLATE.values())
    tpl = snapshot_template(snap)
    if tpl in known:
        e["screen"] = tpl
    for field in ("title", "note"):
        val = snap.get(field)
        if not val:
            continue
        if mask(val) == val:
            e[field] = val
        else:
            prefix = ""  # dynamic text: assert the part before the first volatile token
            for a, b in zip(val, mask(val)):
                if a != b:
                    break
                prefix += a
            if len(prefix.strip()) >= 4:
                e[field + "_prefix"] = prefix.strip()
    static = [b["text"] for b in snap.get("buttons", []) if b.get("text") and not b.get("key")
              and mask(b["text"]) == b["text"]]
    if static:
        e["buttons"] = static
    return e


def recorded_stories(ctx: dict, max_stories: int = 40, max_edges: int = 60) -> tuple[list[dict], dict]:
    """Every candidate story the recording yields: `crawl.NNN` (one story per screen,
    shortest path to it) then `edge.NNN` (one per recorded edge on no shortest path).
    Deterministic for a recording, so an id names the same path here as in the suites
    and in the work list; tools/divergence_context.py rebuilds a diverging path by id
    through this. Returns the stories and what the `stories` command reports."""
    paths = bfs_paths(ctx, ctx["root"])
    edges = ctx["edges"]
    uncovered = {id(e) for e in edges if e.get("to")}
    cover: list[list[dict]] = []
    options = sorted((p for p in paths.values() if p), key=len, reverse=True)
    while uncovered and len(cover) < max_stories:
        best, best_gain = None, 0
        for p in options:
            gain = sum(1 for e in p if id(e) in uncovered)
            if gain > best_gain:
                best, best_gain = p, gain
        if best is None:
            break
        cover.append(best)
        uncovered -= {id(e) for e in best}
    boot = ctx.get("boot_screens", [])

    def to_steps(path: list[dict]) -> list[dict]:
        steps = [{"action": "pin", "value": PIN}]
        if len(boot) > 1:
            steps[-1]["expect"] = expect_from(boot[1])
        steps.append({"action": "pin", "value": PIN, "expect": expect_from(boot[2]) if len(boot) > 2 else {}})
        for e in path:
            group = []
            for st in e["steps"]:
                if st["do"] == "key":
                    # device key names -> what every executor understands: a bare symbol is a key
                    # press ("<OK>" -> "\uf00c"), a symbol with text is a button ("<DONE>" -> "\uf00c Done")
                    kv = key_name(st["value"])
                    group.append({"action": "click", "label": kv} if len(kv) > 1 else {"action": "key", "value": kv})
                    continue
                group.append({"action": "text" if st["do"] == "type" else st["do"],
                              **{k: v for k, v in st.items() if k != "do"}})
            group[-1]["expect"] = expect_from(e["snap"])
            steps.extend(group)
        return steps

    def story(sid: str, path: list[dict], tags: list[str]) -> dict:
        last = path[-1]["snap"]
        return {
            "id": sid,
            "title": f"Recorded: {last.get('title') or last.get('screen')}"[:90],
            "tags": tags,
            # the crawler drives the simulator on regtest; the model must start from the same network
            "setup": {"state": "boot", "vars": {"network": NETWORK}},
            "steps": to_steps(path),
        }

    # tier 1: one story per screen (shortest recorded path to it)
    stories_out = [story(f"crawl.{n:03d}", p, ["recorded", "legacy_sim"]) for n, p in enumerate(cover, 1)]
    # tier 2: one story per recorded edge that is on no shortest path (dismissals, toggles,
    # alternative entries); longer and more numerous, so they run in the nightly suite only
    covered = {id(e) for p in cover for e in p}
    edge_out = []
    for e in edges:
        if len(edge_out) >= max_edges:
            break
        src = paths.get(e["from"])
        if id(e) in covered or not e.get("to") or src is None:
            continue
        edge_out.append(story(f"edge.{len(edge_out) + 1:03d}", src + [e], ["recorded", "legacy_sim", "edge"]))

    return stories_out + edge_out, {"edges": len(edges), "uncovered": len(uncovered), "nodes": len(ctx["nodes"])}


def stories(args) -> int:
    ctx = json.loads((Path(args.in_) if args.in_ else CRAWL_FILE).read_text())
    candidates, info = recorded_stories(ctx, args.max, args.edge_max)
    stories_out = [s for s in candidates if s["id"].startswith("crawl.")]
    edge_out = [s for s in candidates if s["id"].startswith("edge.")]
    import validate_spec
    spec0 = load_spec()
    mismatches: list[dict] = []

    def keep_green(candidates: list[dict]) -> list[dict]:
        """Only recorded paths the spec model replays enter a suite; the rest are the work list."""
        passing = []
        for st in candidates:
            errs = validate_spec.replay(dict(spec0, stories=[st]), st)
            (mismatches.append({"id": st["id"], "errors": errs}) if errs else passing.append(st))
        return passing

    tier1 = stories_out if args.all else keep_green(stories_out)
    tier2 = edge_out if args.all else keep_green(edge_out)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "mismatches.json").write_text(json.dumps(mismatches, indent=1, ensure_ascii=False) + "\n")
    header = {"description": "Stories recorded from the legacy simulator by tools/crawl_legacy.py. "
                             "Expectations are the firmware's own output; regenerate, never hand-edit.",
              "source": {"crawl": "build/crawl/legacy_sim/crawl.json", "edges": info["edges"], "screens": info["nodes"]}}
    target = Path(args.out) if args.out else STORY_FILE
    target.write_text(json.dumps({**header, "stories": tier1}, indent=1, ensure_ascii=False) + "\n")
    etarget = Path(args.edges_out) if args.edges_out else EDGE_FILE
    if True:
        etarget.write_text(json.dumps({**header, "tier": "edges: nightly suite (tests/robot/nightly)",
                                       "stories": tier2}, indent=1, ensure_ascii=False) + "\n")
    print(f"stories: {len(stories_out)} covering {info["edges"] - info["uncovered"]} of {info["edges"]} edges, "
          f"{len(tier1)} replay in the spec model -> {target}")
    print(f"edge stories: {len(edge_out)} candidates, {len(tier2)} replay -> {etarget}; "
          f"{len(mismatches)} diverge (build/crawl/legacy_sim/mismatches.json)")
    return 0


def verify(args) -> int:
    import validate_spec
    data = json.loads((Path(args.in_) if args.in_ else STORY_FILE).read_text())
    spec = load_spec()
    spec["stories"] = data["stories"]
    report = []
    for story in data["stories"]:
        errs = validate_spec.replay(spec, story)
        if errs:
            report.append({"id": story["id"], "errors": errs})
    (OUT_DIR / "verify.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    failed = len(report)
    print(f"recorded stories: {len(data['stories']) - failed}/{len(data['stories'])} replay in the spec model; "
          f"{failed} diverge (build/crawl/legacy_sim/verify.json)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("crawl")
    c.add_argument("--sessions", type=int, default=80)
    c.add_argument("--seconds", type=int, default=1500)
    c.add_argument("--resume", action="store_true")
    c.set_defaults(fn=crawl)
    h = sub.add_parser("host")
    h.add_argument("--resume", action="store_true")
    h.set_defaults(fn=crawl_host)
    s = sub.add_parser("stories")
    s.add_argument("--all", action="store_true", help="also keep stories the spec model cannot replay (red mode)")
    s.add_argument("--edge-max", type=int, default=60, help="tier 2: one story per uncovered recorded edge, at most this many")
    s.add_argument("--edges-out", default=None, help="tier 2 story file (default spec/stories/recorded_edges.json)")
    s.add_argument("--max", type=int, default=60)
    s.add_argument("--in", dest="in_")
    s.add_argument("--out")
    s.set_defaults(fn=stories)
    v = sub.add_parser("verify")
    v.add_argument("--in", dest="in_")
    v.set_defaults(fn=verify)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
