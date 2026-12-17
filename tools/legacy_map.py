#!/usr/bin/env python3
"""Legacy -> port map (generated status, never hand-written).

  python3 tools/legacy_map.py            # summary
  python3 tools/legacy_map.py --list     # every item that is not `ported`, with what is open
  python3 tools/legacy_map.py --write    # regenerate spec/legacy-map.json
  python3 tools/legacy_map.py --check    # exit 1 when the committed map is stale

Legacy-first. Every screen class, app class and menu method of the legacy firmware
(`spec/legacy/inventory.json`) is one item. A class is told apart by its file and its
name: five apps of the legacy are named App (backup, bip85, compatibility, getrandom,
label), and a map that knew the name alone had one item for the five, and counted the
rows of the spec that cite bip85.py and backup.py for the label app (#442). The spec
cites the legacy tree in every `source` field (`src/specter.py:243 (Specter.initmenu)`);
each citation is resolved to the class and the method that contain that line, so every
item knows which spec states, transitions, menus and screen templates stand for it. A
host command is an app's two ways: by the line its row cites, and by the app its row
names (`app`), which is the `name` the class of the legacy declares (`name = "random"`
in src/apps/getrandom.py) and by which the firmware's root knows which app takes a
request. The stories are then replayed through the spec model (as `tools/coverage.py`
does) to learn which of those are actually exercised, the commands a story sends among
them. Then the new repo is read for the same item: `port/map.json` names the Rust
module, the UI element and the story of each of its spec rows, and `spec/screens.json`
lists the widget types its screen templates need.

The map covers the UX surface only: the classes, their menus and the commands of the
host. The functions behind them (miniscript, BIP85, ...) are planned areas and stay
"not inventoried" until they get a generator.

Besides the items, the block `screens` accounts for every call of the legacy that opens a
screen (`python3 tools/legacy_map.py --list --screens`): the inventory tells 210 GUI calls
apart as 163 that open a screen, 41 that only present a screen built at another call and 6
that call another app. Each of the 163 is one row: where it is, the screen it opens and the
literal texts it passes (what the legacy shows there), the spec states cited in the function
it is in, the stories that show one of them, and whether a state of the spec shows the same
words (title, note, message: compared without case, whitespace or end punctuation; a
placeholder of the spec agrees with anything). A screen the spec has no state for is
`uncited`, or `cited` when the function is cited by a menu or a transition only; the 29
loaders (`show_loader`) are told apart, as the spec has two progress states.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import validate_spec  # noqa: E402
from coverage import hardware_transition, key  # noqa: E402
from port_map import MAP as PORT_MAP  # noqa: E402
from port_map import row_status  # noqa: E402
from specter_harness.spec import load_spec  # noqa: E402
from status import rendered as panel_draws  # noqa: E402

OUT = ROOT / "spec" / "legacy-map.json"
SCREEN_BASE, APP_BASE = "Screen", "BaseApp"
CITATION = re.compile(r"^(?P<path>[^:(]+):(?P<line>\d+)(?:\s*\((?P<sym>[^)]*)\))?")
LEGEND = {
    "ported": "finished in the new repo: at least one story proves it (the stories pass on the spec model, "
              "on the legacy simulator and on the Rust model: tools/gate.sh), every screen template it uses "
              "is drawn completely by the panel's renderer (`specte-render`), and port/map.json names a Rust module, a UI element "
              "and a story for each of its spec rows",
    "stubbed": "proven by stories on the Rust model, but not finished there: a screen template is missing "
               "or needs a widget type the renderer does not have yet, or its port/map.json row is unfilled. "
               "The behaviour is there; the screen is a stand-in",
    "specified": "the spec mirrors it, no story exercises it yet (unverified)",
    "hardware-only": "specified, but everything attributed to it needs hardware the simulator does not have "
                     "(SD card, camera, smartcard, printer)",
    "missing": "present in the legacy firmware, no spec item cites it",
}
STATUSES = tuple(LEGEND)
PROVEN = ("ported", "stubbed")
SCREEN_LEGEND = {
    "reached": "a story shows one of the spec states cited in the function the call is in",
    "specified": "the function is cited by spec states, and no story shows one of them",
    "cited": "the spec cites the function by a menu, a transition, a template or a command only: "
             "no state stands for the screen",
    "uncited": "no row of the spec cites the function the call is in",
    "template": "the GUI layer's own implementation of a screen (src/gui): what a screen template "
                "mirrors, not a screen of an app",
    "out of scope": "Liquid (src/apps/wallets/liquid): not in this build (D14)",
}
SCREEN_STATUSES = tuple(SCREEN_LEGEND)
OUT_OF_SCOPE = ("src/apps/wallets/liquid/",)
ROLES = ("title", "note", "message")


def class_key(path: str, name: str) -> str:
    """A class of the legacy, told apart by its file and its name (five apps are named App)."""
    return f"{path}:{name}"


def descendants(classes: dict, base: str) -> set[str]:
    """Keys of the classes that descend from the class named `base`: a base is given by its name."""
    out, frontier = set(), {base}
    while frontier:
        named = {classes[k]["name"] for k in out} | frontier
        frontier = {k for k, c in classes.items() if any(b in named for b in c["bases"])} - out
        out |= frontier
    return out


def legacy_items(inventory: dict) -> tuple[list[dict], dict]:
    """(items, index) from the AST inventory: a screen class, an app class or a menu method each."""
    by_file = {m["path"]: m for m in inventory["modules"]}
    classes: dict[str, dict] = {}
    for m in inventory["modules"]:
        cs = sorted(m.get("classes", []), key=lambda c: c["line"])
        for i, c in enumerate(cs):
            end = cs[i + 1]["line"] if i + 1 < len(cs) else m["lines"] + 1
            methods = sorted(c.get("methods", []), key=lambda x: x["line"])
            for j, x in enumerate(methods):
                x["end"] = methods[j + 1]["line"] if j + 1 < len(methods) else end
            k = class_key(m["path"], c["name"])
            classes[k] = {"name": c["name"], "file": m["path"], "line": c["line"], "end": end,
                          "bases": c.get("bases", []), "attributes": c.get("attributes", {}), "methods": methods}
    screens, apps = descendants(classes, SCREEN_BASE), descendants(classes, APP_BASE)
    items: list[dict] = []
    for k in sorted(screens | apps, key=lambda k: (classes[k]["name"], k)):
        c = classes[k]
        items.append({"id": k, "kind": "screen" if k in screens else "app", "class": c,
                      "legacy": {"file": c["file"], "line": c["line"], "bases": c["bases"],
                                 "leaf": not any(c["name"] in classes[o]["bases"] for o in classes)}})
    for k in sorted(classes, key=lambda k: (classes[k]["name"], k)):
        c = classes[k]
        for x in c["methods"]:
            if "menu" in x["name"].lower():
                items.append({"id": f"{k}.{x['name']}", "kind": "menu", "class": c, "method": x,
                              "legacy": {"file": c["file"], "line": x["line"], "class": c["name"], "method": x["name"]}})
    return items, {"by_file": by_file, "classes": classes, "screens": screens, "apps": apps}


def resolve(citation: str, index: dict) -> tuple[dict | None, dict | None]:
    """(class, method) containing a cited line, or (None, None) when the citation leaves the inventory.
    The class is the one of the file the citation names, whatever other class has its name."""
    m = CITATION.match(citation or "")
    if not m:
        return None, None
    mod = index["by_file"].get(m["path"])
    if mod is None:
        return None, None
    line = int(m["line"])
    cs = sorted(mod.get("classes", []), key=lambda c: c["line"])
    cls = next((index["classes"].get(class_key(m["path"], c["name"])) for i, c in enumerate(cs)
                if c["line"] <= line < (cs[i + 1]["line"] if i + 1 < len(cs) else mod["lines"] + 1)), None)
    if cls is None:
        return None, None
    meth = next((x for x in cls["methods"] if x["line"] <= line < x["end"]), None)
    if meth is None and m["sym"]:
        sym = m["sym"].split(".")[-1]
        meth = next((x for x in cls["methods"] if x["name"] == sym), None)
    return cls, meth


class Recording(validate_spec.SpecModel):
    """SpecModel that records every transition it fires and every row of the command table a
    request of the host takes (same trick as tools/coverage.py)."""

    def _find_transition(self, action):  # type: ignore[override]
        t = super()._find_transition(action)
        if t is not None:
            self.fired.append(t)
        return t

    def _host_command(self, request: str) -> str:  # type: ignore[override]
        cmd = super()._host_command(request)
        self.sent.append(cmd)
        return cmd


def replay_all(spec: dict) -> dict:
    """What each story does in the spec model: the transition keys it fires, the state names it
    sees, and the rows of the command table its requests of the host take."""
    orig = validate_spec.SpecModel
    fired: dict[str, set] = {}
    seen: dict[str, set] = {}
    sent: dict[str, set] = {}
    for story in spec["stories"]:
        recs: list = []
        cmds: list = []

        def factory(*a, **k):
            model = Recording(*a, **k)
            model.fired = recs
            model.sent = cmds
            return model

        validate_spec.SpecModel = factory
        try:
            validate_spec.replay(spec, story)
        finally:
            validate_spec.SpecModel = orig
        fired[story["id"]] = {key(t) for t in recs}
        states = {"boot"}
        for t in recs:
            states.add(t["from"])
            for nxt in (t.get("to"), t.get("push")):
                if nxt and not str(nxt).startswith("$"):
                    states.add(nxt)
        seen[story["id"]] = states
        sent[story["id"]] = set(cmds)
    return {"fired": fired, "seen": seen, "sent": sent}


def replay_stories(spec: dict) -> tuple[dict, dict]:
    """(transition keys fired per story, state names seen per story)."""
    r = replay_all(spec)
    return r["fired"], r["seen"]


def norm(text: str | None) -> str:
    """A text as the words of it: one space between the words, no case, no end punctuation."""
    return re.sub(r"[\s?!.]+$", "", " ".join((text or "").split())).lower()


def shown_by(sid: str, spec: dict) -> dict:
    """What a state of the spec shows: its title, note and message -- and for a menu state, which has
    no title of its own, the title and the note of its menu (spec/menus.json)."""
    st = spec["states"].get(sid) or {}
    texts = {r: st.get(r) for r in ROLES if st.get(r)}
    menu = spec["menus"]["menus"].get(st.get("menu")) if st.get("menu") else None
    if menu:
        for r in ("title", "note"):
            texts.setdefault(r, menu.get(r))
    return {r: v for r, v in texts.items() if v}


def texts_match(texts: dict, states: list, menus: list, spec: dict) -> bool | None:
    """Whether a state or a menu cited in the same function as the call shows the texts the call
    passes, role by role (title, note, message). True: one does; False: none does; None: nothing to
    compare."""
    roles = {r: texts[r] for r in ROLES if texts.get(r)}
    if not roles or not (states or menus):
        return None
    candidates = [shown_by(sid, spec) for sid in states]
    candidates += [{r: v for r, v in (spec["menus"]["menus"].get(mid) or {}).items() if r in ROLES and v}
                   for mid in menus]
    verdicts = []
    for cand in candidates:
        shared = [r for r in roles if cand.get(r)]
        if shared:
            verdicts.append(all("{{" in cand[r] or norm(cand[r]) == norm(roles[r]) for r in shared))
    return any(verdicts) if verdicts else None


def screen_rows(inventory: dict, cites: dict, spec: dict, stories_of_state: dict) -> dict:
    """The block `screens` of the map: one row for each call of the legacy that opens a screen.
    `cites` is what the spec cites, by the function it cites: (file, class or None, function)."""
    spec_states = spec["states"]
    holders: list[tuple[str, str | None, dict]] = []
    for mod in inventory["modules"]:
        holders += [(mod["path"], c["name"], mt) for c in mod.get("classes", []) for mt in c.get("methods", [])]
        holders += [(mod["path"], None, f) for f in mod.get("functions", [])]
    rows: list[dict] = []
    for path, cls, fn in holders:
        for g in fn.get("gui_calls", []):
            if g.get("kind", "screen") != "screen":
                continue
            c = cites.get((path, cls, fn["name"]), {})
            states, menus = sorted(set(c.get("state", []))), sorted(set(c.get("menu", [])))
            stories = sorted({sid for s in states for sid in stories_of_state.get(s, [])})
            if path.startswith(OUT_OF_SCOPE):
                status = "out of scope"
            elif path.startswith("src/gui/"):
                status = "template"
            elif stories:
                status = "reached"
            elif states:
                status = "specified"
            elif any(c.get(k) for k in ("menu", "transition", "template", "command")):
                status = "cited"
            else:
                status = "uncited"
            rows.append({
                "file": path, "line": g["line"], "call": g["call"], "screen": g.get("screen"),
                "loader": g.get("screen") == "show_loader",
                "in": f"{path}:{cls + '.' if cls else ''}{fn['name']}",
                "texts": g.get("texts", {}), "states": states, "menus": menus, "stories": stories,
                "status": status, "texts_match": texts_match(g.get("texts", {}), states, menus, spec),
            })
    rows.sort(key=lambda r: (r["file"], r["line"], r["call"]))
    by_status = {s: sum(1 for r in rows if r["status"] == s) for s in SCREEN_STATUSES}
    loaders = [r for r in rows if r["loader"]]
    verdicts = Counter(r["texts_match"] for r in rows)
    return {
        "legend": SCREEN_LEGEND, "total": len(rows), "by_status": by_status,
        "loaders": {"total": len(loaders), "by_status": {s: sum(1 for r in loaders if r["status"] == s) for s in SCREEN_STATUSES}},
        "texts": {"comparable": verdicts[True] + verdicts[False], "match": verdicts[True],
                  "differ": verdicts[False], "not_comparable": verdicts[None]},
        "rows": rows,
    }


def build() -> dict:
    inventory = json.loads((ROOT / "spec" / "legacy" / "inventory.json").read_text(encoding="utf-8"))
    spec = load_spec()
    # What the new repo holds for the spec rows: the port map, and what the renderer can draw.
    port_map = json.loads(PORT_MAP.read_text(encoding="utf-8"))
    story_ids = {s["id"] for s in spec["stories"]}
    # what the panel draws of each template (port/rendered.json): a screen with a type pending is not fully drawn
    panel = panel_draws()
    pending = {tid: list(t["pending"]) for tid, t in panel.items()}
    tables = (("states", set(spec["states"])), ("menus", set(spec["menus"]["menus"])), ("commands", set(spec["commands"])))
    rows_all = Counter(row_status(port_map.get(table, {}).get(i), story_ids) for table, ids in tables for i in ids)

    items, index = legacy_items(inventory)
    replay = replay_all(spec)
    fired, seen, sent = replay["fired"], replay["seen"], replay["sent"]
    transition_by_key = {key(t): t for t in spec["transitions"]}
    stories_of_t: dict = {}
    stories_of_s: dict = {}
    stories_of_c: dict = {}
    for sid, ks in fired.items():
        for k in ks:
            stories_of_t.setdefault(k, []).append(sid)
    for sid, ss in seen.items():
        for s in ss:
            stories_of_s.setdefault(s, []).append(sid)
    for sid, cs in sent.items():
        for c in cs:
            stories_of_c.setdefault(c, []).append(sid)

    def menu_stories(mid: str) -> set[str]:
        out = {sid for sid, ks in fired.items() if any(transition_by_key.get(k, {}).get("push") == mid for k in ks)}
        out |= {sid for sid, ss in seen.items() if any(spec["states"].get(x, {}).get("menu") == mid for x in ss)}
        return out

    cited: list[tuple[str, str, str, object]] = []  # (citation, collection, spec item id, replay handle)
    for sid, st in spec["states"].items():
        cited.append((st.get("source", ""), "state", sid, sid))
    for t in spec["transitions"]:
        cited.append((t.get("source", ""), "transition", f"{t['from']}: {t.get('do')} {t.get('arg')}", key(t)))
    for mid, menu in spec["menus"]["menus"].items():
        cited.append((menu.get("source", ""), "menu", mid, mid))
    for tid, tpl in spec["screens"]["screens"].items():
        cited.append((tpl.get("source", ""), "template", tid, None))
    for cid, cmd in spec["commands"].items():
        cited.append((cmd.get("source", ""), "command", cid, cid))

    attr: dict[str, dict[str, list]] = {it["id"]: {"state": [], "transition": [], "menu": [], "template": [], "command": []}
                                        for it in items}
    # what the spec cites, for every function of the legacy and not the items' alone (the screens)
    cites: dict[tuple, dict[str, list]] = {}
    for citation, collection, iid, handle in cited:
        cls, meth = resolve(citation, index)
        if cls is None:
            continue
        c = cites.setdefault((cls["file"], cls["name"], meth["name"] if meth else None),
                             {"state": [], "transition": [], "menu": [], "template": [], "command": []})
        c[collection].append(iid)
        for target in (class_key(cls["file"], cls["name"]),
                       f"{class_key(cls['file'], cls['name'])}.{meth['name']}" if meth else None):
            if target in attr:
                attr[target][collection].append((iid, handle))
    # A template names the legacy class it mirrors; its citation line can sit above the
    # class statement (a decorator, a comment), so trust the name over the line.
    for tid, tpl in spec["screens"]["screens"].items():
        explicit = class_key(tpl.get("module"), tpl.get("legacy_class"))
        if explicit in attr:
            attr[explicit]["template"].append((tid, None))
    # A host command names the app that takes it (`app`), and that is the `name` the class of
    # the legacy declares: the root of the firmware asks each app by that (src/app.py,
    # `prefixes`; src/specter.py, `process_host_request`). A row that cites no line of its own
    # (the compatibility app, detected by what the payload looks like) is an app's this way alone.
    by_app_name = {c["attributes"]["name"]: k for k, c in index["classes"].items() if c["attributes"].get("name")}
    for cid, cmd in spec["commands"].items():
        k = by_app_name.get(cmd.get("app"))
        if k in attr and not any(iid == cid for iid, _ in attr[k]["command"]):
            attr[k]["command"].append((cid, cid))

    result: list[dict] = []
    summary: dict[str, dict[str, int]] = {}
    for it in items:
        a = attr[it["id"]]
        uniq = lambda c: sorted({iid for iid, _ in a[c]})  # noqa: E731
        states, menus, templates, commands = uniq("state"), uniq("menu"), uniq("template"), uniq("command")
        t_pairs = sorted(set(a["transition"]), key=lambda p: str(p[0]))
        transitions = [iid for iid, _ in t_pairs]
        stories = {sid for _, h in t_pairs for sid in stories_of_t.get(h, [])}
        stories |= {sid for s in states for sid in stories_of_s.get(s, [])}
        stories |= {sid for m in menus for sid in menu_stories(m)}
        stories |= {sid for c in commands for sid in stories_of_c.get(c, [])}
        stories |= {sid for t in templates for sid in seen
                    if any(spec["states"].get(x, {}).get("screen") == t for x in seen[sid])}
        hw = [1 for _, h in t_pairs
              if hardware_transition(transition_by_key.get(h, {"from": "", "to": None}), spec["states"])]
        hw += [1 for s in states if hardware_transition({"from": s, "to": None}, spec["states"])]
        behavioural = transitions + states + menus + commands

        # The same item in the new repo: the port map rows of its spec items, and its screen templates.
        own_rows = [("states", s) for s in states] + [("menus", m) for m in menus] + [("commands", c) for c in commands]
        rows = {f"{table}:{i}": row_status(port_map.get(table, {}).get(i), story_ids) for table, i in own_rows}
        modules = sorted({port_map[table][i]["rust"] for table, i in own_rows
                          if port_map.get(table, {}).get(i, {}).get("rust")})
        tmpl_pending = {t: pending[t] for t in templates if pending.get(t)}
        lacks = sorted({k for v in tmpl_pending.values() for k in v})
        proven = bool(stories)
        rendered = bool(templates) and not tmpl_pending
        mapped = bool(rows) and all(v == "done" for v in rows.values())
        if not (behavioural or templates):
            status = "missing"
        elif proven and rendered and mapped:
            status = "ported"
        elif proven:
            status = "stubbed"
        elif behavioural and len(hw) == len(behavioural):
            status = "hardware-only"
        else:
            status = "specified"
        open_points: list[str] = []
        if status == "stubbed":
            if not templates:
                open_points.append("no screen template in the spec")
            elif not rendered:
                open_points.append("widget types the panel's renderer does not draw yet: " + ", ".join(lacks))
            if not rows:
                open_points.append("no port/map.json row for its spec items")
            elif not mapped:
                open_points.append("port/map.json: " + ", ".join(
                    f"{n} {v}" for v, n in sorted(Counter(rows.values()).items()) if v != "done"))

        quirks = sum(1 for m in menus if any("legacy_quirk" in i for i in spec["menus"]["menus"].get(m, {}).get("items", [])))
        notes = [spec["states"][s]["note"] for s in states if spec["states"].get(s, {}).get("note")]
        result.append({
            "id": it["id"], "kind": it["kind"], "status": status, "legacy": it["legacy"],
            "spec": {"templates": templates, "menus": menus, "states": states, "transitions": transitions,
                     "commands": commands, "stories": sorted(stories)},
            "new": {"model": "rust/model" if (states or transitions or commands) else None,
                    "modules": modules,
                    "renderer": {"specte-render": "rendered" if rendered else ("partial" if templates else "none"),
                                 "pending_widget_types": lacks},
                    "port_map": rows},
            "open": open_points,
            "legacy_quirks": quirks, "notes": notes,
        })
        row = summary.setdefault(it["kind"], {s: 0 for s in STATUSES})
        row[status] += 1
    for row in summary.values():
        row["total"] = sum(row[s] for s in STATUSES)
    total = {s: sum(row[s] for row in summary.values()) for s in STATUSES}
    total["total"] = sum(total.values())
    exercised_t = {k for ks in fired.values() for k in ks}
    exercised_s = {x for ss in seen.values() for x in ss} & set(spec["states"])
    screens = screen_rows(inventory, cites, spec, stories_of_s)
    return {
        "$comment": "Generated by tools/legacy_map.py; do not edit. Legacy UX surface -> spec items -> stories "
                    "-> new repo (Rust model, renderer, port map).",
        "legend": LEGEND,
        "legacy": {"commit": inventory["legacy_commit"], "screens": len(index["screens"]), "apps": len(index["apps"])},
        "summary": {"by_kind": summary, "total": total, "stories": len(spec["stories"]),
                    "states": len(spec["states"]), "states_exercised": len(exercised_s),
                    "transitions": len(spec["transitions"]), "transitions_exercised": len(exercised_t),
                    "renderer": {"templates": len(panel), "rendered_completely": sum(1 for v in pending.values() if not v),
                                 "drawn_widget_types": sorted({k for t in panel.values() for k in t["drawn"]}),
                                 "pending_widget_types": sorted({k for v in pending.values() for k in v})},
                    "port_map": dict(sorted(rows_all.items(), key=lambda p: -p[1]))},
        "areas": {"ux": result},
        "screens": screens,   # after the items: the ledger (tools/obligations.py) holds the line of each item
        "planned_areas": [{"id": "tests", "status": "not inventoried"},
                          {"id": "features", "status": "not inventoried", "examples": ["miniscript", "bip85"]}],
    }


def render(m: dict) -> str:
    return json.dumps(m, indent=1, ensure_ascii=False) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--screens", action="store_true", help="with --list: the screens alone, those that are open")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    m = build()
    text = render(m)
    t = m["summary"]["total"]
    print(f"legacy {m['legacy']['commit']}: {t['total']} UX items -> "
          + ", ".join(f"{s} {t[s]}" for s in STATUSES))
    for kind, row in sorted(m["summary"]["by_kind"].items()):
        print(f"  {kind:<7} total {row['total']:<3} " + " ".join(f"{s} {row[s]}" for s in STATUSES))
    r, p = m["summary"]["renderer"], m["summary"]["port_map"]
    drawn = panel_draws()
    print(f"  new repo: screen templates rendered completely by the panel's renderer (specte-render) "
          f"{r['rendered_completely']}/{r['templates']} (pending widget types: {', '.join(r['pending_widget_types']) or 'none'}); "
          f"label rows no state of the spec gives their text: {sum(len(t['rows_not_drawn']) for t in drawn.values())} "
          f"over {sum(1 for t in drawn.values() if t['rows_not_drawn'])} templates "
          "(read from port/rendered.json, written by the test `rendered` of specte-render); "
          f"port/map.json rows: " + ", ".join(f"{n} {s}" for s, n in p.items()))
    sc = m["screens"]
    print(f"  screens: {sc['total']} calls of the legacy open a screen -> "
          + ", ".join(f"{s} {n}" for s, n in sc["by_status"].items())
          + f"; loaders {sc['loaders']['total']} (" + ", ".join(f"{s} {n}" for s, n in sc["loaders"]["by_status"].items() if n)
          + f"); texts: {sc['texts']['match']} of {sc['texts']['comparable']} comparable agree with a state of the spec, "
          f"{sc['texts']['differ']} differ, {sc['texts']['not_comparable']} have no literal text or no state")
    if args.list and args.screens:
        for r in sc["rows"]:
            if r["status"] in ("reached", "template", "out of scope") and r["texts_match"] is not False:
                continue
            shown = ", ".join(f"{role} {v!r}" for role, v in r["texts"].items())
            verdict = {True: "the words of a state of the spec", False: "no state of its function shows these words",
                       None: "no literal text to compare"}[r["texts_match"]]
            print(f"  {r['status']:<13} {r['file'].replace('src/', '')}:{r['line']:<4} {r['call']} ({r['screen']}) in {r['in'].split(':', 1)[1]}"
                  f"  {shown or '(texts are variables)'} | states: {', '.join(r['states']) or 'none'}"
                  f"{' (loader)' if r['loader'] else ''} | stories: {len(r['stories'])} | {verdict}")
    elif args.list:
        for it in m["areas"]["ux"]:
            if it["status"] == "ported":
                continue
            p = it["spec"]
            parts = [(k, n) for k, n in (("states", len(p["states"])), ("transitions", len(p["transitions"])),
                                          ("menus", len(p["menus"])), ("commands", len(p["commands"])),
                                          ("templates", len(p["templates"]))) if n]
            have = ", ".join(f"{n} {k}" for k, n in parts) or "nothing in the spec"
            tail = f"; open: {'; '.join(it['open'])}" if it["open"] else ""
            print(f"  {it['status']:<13} {it['kind']:<6} {it['id']}  ({have}; stories: {len(p['stories'])}){tail}")
    if args.write:
        OUT.write_text(text, encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)}")
    if args.check and (not OUT.exists() or OUT.read_text(encoding="utf-8") != text):
        print(f"STALE: {OUT.relative_to(ROOT)} differs from the legacy tree and the spec; run tools/legacy_map.py --write")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
