#!/usr/bin/env python3
"""Cross-checks a live exploration against the behavioural catalogue of a wallet: which of its
records the real upstream showed, which it did not, and what it showed that the catalogue
does not have (WALLET-BEHAVIOR-08, leg 2 against leg 1: Amperstrand/amperstrand-ops #840).

The catalogue (``spec/catalogue/<wallet>.json``, schema ``wallet-catalogue/1``, written by the
inventory of leg 1) says what the upstream *can* do, read by its AST. The graphs of
``explore.py`` say what the upstream *did*, live. This tool joins them by name, from the
outside: it reads the catalogue and never writes it, and it reads the code that made it only
through the fields the records carry, by several keys, saying which one matched.

The classes of a record (D25 (4): a count is not a proof; ``verified`` is a comparison of two
recordings, which is what the ``verified`` flag of a graph's state is):

- ``exercised``: reached live, and at least one live state that shows it was verified by a
  second recording (its journey replayed with the same keys);
- ``reached-unverified``: reached live, and no second recording agreed (or none was made);
- ``named``: not reached live; the evidence file of the tree (the template) or a landed
  story names it;
- ``unreached``: in the catalogue, neither.

And what the live run reached that the catalogue does not have is ``live-only``: a state whose
page frame names no record of the catalogue; a page frame that is a symbol of the live stack
but not of the catalogue (a nested function, a function of the boot); a menu row offered on a
view's screen that is no control of that view; a transition observed live (a view, a row, the
view it led to) that the catalogue does not read.

How a state names the upstream (the Krux oracle, ``README.md`` there): ``obs.oracle.symbol`` is
``<module>.<page frame>``, ``obs.state`` is ``<page frame>/<waiting frame>`` and ``obs.screen``
the waiting frame. A page frame is matched by, strongest first: the exact name of a view
(``view:SettingsPage.category_setting``); the exact symbol at the module's path
(``sym:src/krux/pages/login.py#Login._load_key_from_words``, then the view of its class); the
enclosing symbol of a nested function (``SettingsPage.namespace.handler`` is no symbol of the
catalogue: its method is); the class alone; and, when the frame is a base class's runner
(``Page.run``, which names no page) or names nothing, the rows on the screen: the view of the
catalogue whose control labels are mostly among them, as ``engine.py``'s ``Card.recognizes``
does with all of them. The strength is reported per state.

    crosscheck.py --wallet krux --graph <dir>/graph.json [--graph name=<dir>/graph.json …] \\
                  --catalogue <krux.json> --out <dir> [--evidence-template <evidence/krux.json>] \\
                  [--executor "<text>"] [--top 40] [--evidence-mode union|live]

``journeys.jsonl`` is read beside every graph. Written under ``--out``: ``crosscheck.json``
(everything, machine-readable), ``crosscheck.md`` (the tables to read) and, with a template,
``evidence-<wallet>.live.json``: the shape of ``tools/wallets/evidence.py`` (what ``run.py
check`` validates and ``report.py`` reads), its verdicts in the vocabulary of that file
(``exercised`` there means *reached on a named executor*; the basis says whether a second
recording agreed: ``live-verified`` or ``live-reached``). One JSON line of counts is printed.

Exit 2 when the catalogue or a graph has none of the shapes this tool knows: the message names
what was missing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

CLASSES = ("exercised", "reached-unverified", "named", "unreached")
KINDS = ("views", "controls", "capabilities", "transitions", "settings", "security")
STRENGTHS = ("view", "symbol", "enclosing", "class", "labels", "none")
SPECIAL_TARGETS = {"home", "back", "exit", "stay", "pop", "unknown"}
# rows of a menu that are the device's, not a page's: never a control of the catalogue
NAV = {"back", "esc", "go", "yes", "no", "cancel", "close", "exit", "ok", "continue", "done", "<", ">"}
BIG = 10 ** 9
# what a strength means, in the order of STRENGTHS
MISS = {"view": "the exact name of a view", "symbol": "a method or function of the catalogue (a method: its class is the view)",
        "enclosing": "a nested function: its enclosing method is a symbol", "class": "the class alone",
        "labels": "a base class's frame (Page.run): the rows named the view", "none": "no record at all"}


class ShapeError(Exception):
    """A file that is not a shape this tool knows (exit 2)."""


# ----------------------------------------------------------------------------- text
def sha16(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def norm_label(text) -> str:
    """A label as it is compared: lower case, one space between the words, without the arrow a
    menu puts before Back (``engine.norm_label``)."""
    s = re.sub(r"\s+", " ", str(text or "")).strip().lower()
    while s[:1] in ("<", "«", "‹", ">"):
        s = s[1:].strip()
    return s


def name_of(cmd: dict | None) -> str:
    if not isinstance(cmd, dict):
        return "none"
    if cmd.get("cmd") == "click":
        return f"click:{cmd.get('text')}"
    return f"{cmd.get('cmd')}:{cmd.get('value')}"


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ----------------------------------------------------------------------------- the catalogue
class Index:
    """The catalogue by every key the records carry; tolerant to a field renamed, and saying which
    one it used (``shape``)."""

    def __init__(self, cat: dict):
        self.cat = cat
        self.shape: dict[str, str] = {}
        up = cat.get("upstream") if isinstance(cat.get("upstream"), dict) else {}
        self.sources = up.get("sources") or "src"
        self.modules = {m["path"] for m in cat.get("modules") or [] if isinstance(m, dict) and m.get("path")}
        self.views: dict[str, dict] = {}
        for v in cat.get("views") or []:
            vid = v.get("id") or ("view:" + str(v.get("name") or v.get("class") or v.get("qualname") or ""))
            if vid != "view:":
                self.views[vid] = {**v, "id": vid}
        self.shape["views"] = "id" if all(v.get("id") for v in cat.get("views") or []) else "id | view:<name|class|qualname>"
        self.controls: dict[str, dict] = {}
        for c in cat.get("controls") or []:
            label = c.get("label") if c.get("label") is not None else c.get("text")
            view = str(c.get("view") or "")
            cid = c.get("id") or (view + ":" + re.sub(r"[^0-9A-Za-z]+", "-", str(label)).strip("-").lower() if view and label else "")
            if cid:
                self.controls[cid] = {**c, "id": cid, "label": label}
        self.shape["controls"] = ("id | view+label" if any(not c.get("id") for c in cat.get("controls") or []) else "id") + \
            (" | label=text" if any(c.get("label") is None and c.get("text") is not None for c in cat.get("controls") or []) else "")
        for coll in ("transitions", "capabilities", "settings", "security"):
            n = sum(1 for r in cat.get(coll) or [] if isinstance(r, dict) and not r.get("id"))
            if n:
                self.shape[coll] = f"{n} records without an id are not classified"
        self.symbols: dict[str, dict] = {}
        self.by_path_qual: dict[tuple[str, str], dict] = {}
        self.by_qual: dict[str, list[dict]] = defaultdict(list)
        for s in cat.get("symbols") or []:
            sid = s.get("id") or (f"sym:{s.get('path')}#{s.get('qualname')}" if s.get("path") and s.get("qualname") else "")
            if not sid:
                continue
            rec = {**s, "id": sid}
            self.symbols[sid] = rec
            if s.get("path") and s.get("qualname"):
                self.by_path_qual[(s["path"], s["qualname"])] = rec
            if s.get("qualname"):
                self.by_qual[s["qualname"]].append(rec)
        self.shape["symbols"] = "id" if all(s.get("id") for s in cat.get("symbols") or []) else "id | sym:<path>#<qualname>"
        self.base_classes = {"Page"} | {b for v in self.views.values() for b in (v.get("bases") or []) if isinstance(b, str)}
        self.controls_of: dict[str, list[str]] = defaultdict(list)
        for v in self.views.values():
            for cid in v.get("controls") or []:
                if cid in self.controls and cid not in self.controls_of[v["id"]]:
                    self.controls_of[v["id"]].append(cid)
        for cid, c in self.controls.items():      # a view that does not list a control of its own
            if c.get("view") in self.views and cid not in self.controls_of[c["view"]]:
                self.controls_of[c["view"]].append(cid)

    def module_paths(self, module: str | None) -> list[str]:
        """The files a module can be: ``krux.pages.login`` -> ``src/krux/pages/login.py``,
        ``krux.pages`` -> ``src/krux/pages/__init__.py``; those the catalogue lists, else the first."""
        if not module:
            return []
        base = f"{self.sources}/{module.replace('.', '/')}"
        cands = [base + ".py", base + "/__init__.py"]
        return [c for c in cands if c in self.modules] or cands[:1]

    def symbol(self, module: str | None, qual: str | None) -> tuple[dict | None, str | None]:
        """The symbol a frame names, and by what: at the module's path (``exact``), else the one
        symbol of that name in the tree (``qualname``); None when there is none or several."""
        if not qual:
            return None, None
        for p in self.module_paths(module):
            rec = self.by_path_qual.get((p, qual)) or self.symbols.get(f"sym:{p}#{qual}")
            if rec is not None:
                return rec, "exact"
        same = self.by_qual.get(qual) or []
        if len(same) == 1:
            return same[0], "qualname"
        return None, None

    def control_labels(self, vid: str) -> set[str]:
        out = set()
        for cid in self.controls_of.get(vid) or []:
            c = self.controls[cid]
            out.add(norm_label(c.get("label")))
            out.update(norm_label(a) for a in c.get("label_alternatives") or [])
        out.discard("")
        return out

    def label_views(self, buttons: list[str]) -> list[tuple[str, int, float, list[str]]]:
        """The views whose control labels the rows on the screen mostly are (``Card.recognizes``
        needs all of them: a view of the Krux catalogue spans several menus, so that is never
        true). ``(view, hits, hits / rows, the labels)``; a view needs two hits and half the rows."""
        have = {norm_label(b) for b in buttons}
        rows = {b for b in have if b not in NAV}
        out = []
        if not rows:
            return out
        for vid, v in self.views.items():
            labels = self.control_labels(vid)
            if len(labels) < 2:
                continue
            hit = labels & have
            if len(hit) >= 2 and len(hit) * 2 >= len(rows):
                out.append((vid, len(hit), len(hit) / len(rows), sorted(hit)))
        out.sort(key=lambda x: (-x[1], -x[2], x[0]))
        return out


def catalogue_shape(cat) -> tuple[dict, list[str]]:
    """What of the known shapes a catalogue has, and what is missing (exit 2 when it is none).
    Known: the ``wallet-catalogue/1`` family (``tools/wallets/catalogue.py``): ``views`` as a
    list of records named ``view:<name>`` (or by ``name``), ``symbols`` named
    ``sym:<path>#<qualname>`` (or by ``path`` and ``qualname``), ``controls`` with a label."""
    missing = []
    if not isinstance(cat, dict):
        return {}, ["the catalogue is not a JSON object"]
    info = {"schema": cat.get("schema"), "wallet": cat.get("wallet")}
    views = cat.get("views")
    if not (isinstance(views, list) and views and all(isinstance(v, dict) for v in views)
            and all(v.get("id") or v.get("name") or v.get("class") or v.get("qualname") for v in views)):
        missing.append("views: a list of records with an id 'view:<name>' (or a name, a class, a qualname)")
    symbols = cat.get("symbols")
    sym_ok = isinstance(symbols, list) and all(isinstance(s, dict) for s in symbols) and \
        (not symbols or all(s.get("id") or (s.get("path") and s.get("qualname")) for s in symbols))
    if not sym_ok:
        missing.append("symbols: a list of records with an id 'sym:<path>#<qualname>' (or a path and a qualname)")
    if "controls" not in cat or not isinstance(cat.get("controls"), list):
        missing.append("controls: a list of records (it may be empty)")
    if not isinstance(cat.get("wallet"), str) or not cat.get("wallet"):
        missing.append("wallet: the wallet's id")
    if missing:
        info["known"] = "none"
        return info, missing
    idx = Index(cat)
    info.update(known="wallet-catalogue/1" if cat.get("schema") == "wallet-catalogue/1" else "by its keys (schema is not wallet-catalogue/1)",
                keys=idx.shape, collections={k: (len(cat.get(k)) if isinstance(cat.get(k), list) else None) for k in
                                             ("modules", "symbols", "views", "controls", "transitions", "capabilities", "settings", "security", "strings")})
    return info, []


# ----------------------------------------------------------------------------- the frames
def frames_of(obs: dict) -> dict:
    """What a state's observation names: the module, the page frame, the waiting frame."""
    sym = (obs.get("oracle") or {}).get("symbol")
    module = page = None
    if isinstance(sym, str) and sym:
        m = re.match(r"^(.*?)\.([A-Z_][\w]*(?:\.[\w]+)*)$", sym)   # the last part starts the qualname (a class, or boot's function)
        if m:
            module, page = m.group(1), m.group(2)
        else:
            module, page = sym.rsplit(".", 1)[0], sym.rsplit(".", 1)[1]
    state = obs.get("state") or ""
    screen = obs.get("screen") or ""
    waiter = None
    if "/" in state:
        p, waiter = state.split("/", 1)
        page = page or p
        if module is None:
            page = p
    elif state.startswith("boot."):
        page, waiter = (screen if screen and not screen.startswith("boot.") else None), None   # a final screen: the page is the last frame
    elif state:
        page = page or state
    else:
        page = page or (screen or None)
    return {"module": module, "page": page, "waiter": waiter, "symbol": sym, "boot_end": state.startswith("boot.")}


def resolve(idx: Index, fr: dict, buttons: list[str]) -> dict:
    """The catalogue records a page frame names, and by what (the strongest key first)."""
    out = {"page": fr["page"], "module": fr["module"], "waiter": fr.get("waiter"), "symbol": None, "symbol_via": None, "enclosing": None,
           "view": None, "view_via": None, "generic": False, "strength": "none", "waiter_symbol": None, "waiter_view": None,
           "labels": None, "labels_ambiguous": []}
    page, module = fr["page"], fr["module"]
    vid = f"view:{page}" if page else None
    if page and vid in idx.views:
        out.update(view=vid, view_via="exact-view", symbol=idx.views[vid].get("symbol"), symbol_via="exact")
    elif page:
        rec, how = idx.symbol(module, page)
        if rec is not None:
            out.update(symbol=rec["id"], symbol_via=how)
            cv = f"view:{page.split('.', 1)[0]}"
            if cv in idx.views:
                out.update(view=cv, view_via="class-of-frame")
            out["generic"] = page.split(".", 1)[0] in idx.base_classes and out["view"] is None
        else:
            parts = page.split(".")
            for i in range(len(parts) - 1, 0, -1):
                pre = ".".join(parts[:i])
                rec, how = idx.symbol(module, pre)
                if rec is not None:
                    cv = f"view:{parts[0]}"
                    out.update(symbol=rec["id"], symbol_via="enclosing", enclosing=page[len(pre):].lstrip("."))
                    if cv in idx.views:
                        out.update(view=cv, view_via="class-of-enclosing")
                    break
            else:
                cv = f"view:{parts[0]}"
                if cv in idx.views:
                    out.update(view=cv, view_via="class")
    if out["view"] is None or out["generic"] or out["view_via"] == "class":
        hits = idx.label_views(buttons)
        if hits:
            out.update(view=hits[0][0], view_via="labels", labels=hits[0][3])
            out["labels_ambiguous"] = [h[0] for h in hits[1:] if h[1] == hits[0][1]]
    if fr.get("waiter"):
        rec, _ = idx.symbol(None, fr["waiter"])
        if rec is not None:
            out["waiter_symbol"] = rec["id"]
        wv = f"view:{fr['waiter'].split('.', 1)[0]}"
        out["waiter_view"] = wv if wv in idx.views and wv != out["view"] else None
    if out["view_via"] == "exact-view":
        out["strength"] = "view"
    elif out["symbol_via"] == "exact" and out["symbol"] is not None:
        out["strength"] = "labels" if out["view_via"] == "labels" else "symbol"
    elif out["symbol_via"] == "enclosing":
        out["strength"] = "enclosing"
    elif out["view_via"] == "labels":
        out["strength"] = "labels"
    elif out["view"] is not None:
        out["strength"] = "class"
    else:
        out["strength"] = "none"
    return out


# ----------------------------------------------------------------------------- the graphs
def load_graph(path: Path, name: str | None, wallet: str) -> dict:
    path = Path(path)
    g = load_json(path)
    states = g.get("states") if isinstance(g, dict) else None
    if not isinstance(states, list) or not all(isinstance(s, dict) and isinstance(s.get("key"), str) and isinstance(s.get("obs"), dict)
                                               for s in states):
        raise ShapeError(f"{path}: not a graph of explore.py: 'states' must be a list of records with a 'key' and an 'obs'")
    journeys: dict[str, dict] = {}
    jp = path.parent / "journeys.jsonl"
    if jp.exists():
        for line in jp.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                journeys[d.get("id")] = d
    if name is None:
        name = path.parent.name
        if name.startswith(wallet + "-"):
            name = name[len(wallet) + 1:]
    return {"name": name or path.parent.name, "path": str(path), "sha256": sha16(path), "setup": g.get("setup") or [], "keys": g.get("keys"),
            "states": states, "edges": g.get("edges") or [], "journeys": journeys, "summary": g.get("summary") or {}}


def merge(graphs: list[dict]) -> tuple[dict[str, dict], dict[tuple[str, str], dict], list[dict]]:
    """Every reached state once per key (the union over the setups), every recording (a setup's
    state: the same key can be reached under another frame, a scan opened from two pages), and
    the edges over the keys."""
    reached: dict[str, dict] = {}
    recordings: dict[tuple[str, str], dict] = {}
    edges: list[dict] = []
    seen: set[tuple] = set()
    for g in graphs:
        by_id: dict[str, str] = {}
        for s in g["states"]:
            k = s["key"]
            o = s["obs"]
            orc = o.get("oracle") or {}
            st = reached.get(k)
            if st is None:
                st = reached[k] = {"key": k, "title": o.get("title") or "", "note": o.get("note") or "", "message": o.get("message") or "",
                                   "buttons": [b for b in (o.get("buttons") or []) if isinstance(b, str)],
                                   "labels": [t for t in (o.get("labels") or []) if isinstance(t, str)][:12],
                                   "recordings": [], "min_depth": BIG, "verified": False}
            j = g["journeys"].get(s["id"]) or {}
            rec = {"setup": g["name"], "id": s["id"], "key": k, "depth": s.get("depth"), "verified": bool(s.get("verified")),
                   "drift": s.get("drift"), "inputs": list(j.get("inputs") or []),
                   "obs": {"state": o.get("state") or "", "screen": o.get("screen") or "",
                           "oracle": {"symbol": orc.get("symbol"), "widget": orc.get("widget")}}}
            st["recordings"].append(rec)
            recordings[(g["name"], s["id"])] = rec
            st["min_depth"] = min(st["min_depth"], rec["depth"] if isinstance(rec["depth"], int) else BIG)
            st["verified"] = st["verified"] or rec["verified"]
            by_id[s["id"]] = k
        for e in g["edges"]:
            if e.get("from") not in by_id or (e.get("to") and e["to"] not in by_id):
                continue
            k = (by_id[e["from"]], name_of(e.get("input")), by_id.get(e["to"]) if e.get("to") else None, e.get("outcome"))
            if k in seen:
                continue
            seen.add(k)
            edges.append({"setup": g["name"], "from": by_id[e["from"]], "from_id": e["from"], "input": e.get("input"),
                          "outcome": e.get("outcome"), "to": by_id.get(e["to"]) if e.get("to") else None, "to_id": e.get("to"),
                          "error": e.get("error")})
    for st in reached.values():
        st["min_depth"] = None if st["min_depth"] == BIG else st["min_depth"]
    return reached, recordings, edges


def rank(strength: str) -> int:
    return STRENGTHS.index(strength)


def example_of(st: dict) -> dict:
    """The shortest journey that reached the state, a verified one first."""
    rec = min(st["recordings"], key=lambda r: (0 if r["verified"] else 1, r["depth"] if isinstance(r["depth"], int) else BIG, r["setup"]))
    m = rec["match"]
    return {"setup": rec["setup"], "id": rec["id"], "depth": rec["depth"], "verified": rec["verified"], "inputs": list(rec["inputs"]),
            "state": rec["obs"]["state"], "symbol": rec["obs"]["oracle"]["symbol"], "match": m["strength"]}


def short_states(st: dict, n: int = 12) -> list[str]:
    out = []
    for r in sorted(st["recordings"], key=lambda r: (0 if r["verified"] else 1, r["depth"] if isinstance(r["depth"], int) else BIG, r["setup"])):
        out.append(f"{r['setup']}:{r['id'][:8]}")
    return out[:n]


def order_states(sts) -> list[dict]:
    return sorted(sts, key=lambda s: (0 if s["verified"] else 1, s["min_depth"] if s["min_depth"] is not None else BIG, s["key"]))


# ----------------------------------------------------------------------------- the cross-check
def classify(reached: bool, verified: bool, template_verdict: str | None) -> str:
    if reached:
        return "exercised" if verified else "reached-unverified"
    if template_verdict in ("exercised", "named"):
        return "named"
    return "unreached"


def crosscheck(cat: dict, graphs: list[dict], template: dict | None, executor: str, top: int) -> dict:
    idx = Index(cat)
    shape, _ = catalogue_shape(cat)
    reached, recordings, edges = merge(graphs)
    tpl_reach = (template or {}).get("reach") or {}

    # -- every recording: the records its frames name, and the views its screen shows
    for rec in recordings.values():
        st = reached[rec["key"]]
        m = rec["match"] = resolve(idx, frames_of(rec["obs"]), st["buttons"])
        shown: dict[str, str] = {}
        if m["view"]:
            shown[m["view"]] = "rows" if m["view_via"] == "labels" else "shown"
        if m["waiter_view"]:
            shown[m["waiter_view"]] = "widget"
        hits = idx.label_views(st["buttons"])
        if hits and hits[0][0] not in shown and not m["generic"]:
            shown[hits[0][0]] = "rows"          # the menu is another view's: built by this frame, read by its rows
        rec["shown"] = shown
        rec["on_screen"] = ({norm_label(b) for b in st["buttons"]} | {norm_label(t) for t in st["labels"]}
                            | {norm_label(line) for part in (st["title"], st["message"]) for line in str(part).split("\n")}) - {""}
    for st in reached.values():
        best: dict[str, dict] = {}
        for rec in st["recordings"]:
            m = rec["match"]
            k = m["symbol"] or m["page"] or "?"
            if k not in best or rank(m["strength"]) < rank(best[k]["strength"]):
                best[k] = m
        ordered = sorted(best.values(), key=lambda m: (rank(m["strength"]), m["page"] or ""))
        st["match"] = ordered[0]
        st["variants"] = [{"symbol": m["symbol"], "page": m["page"], "strength": m["strength"]} for m in ordered]
        st["states"] = sorted({r["obs"]["state"] for r in st["recordings"]})
        st["symbols"] = sorted({r["obs"]["oracle"]["symbol"] for r in st["recordings"] if r["obs"]["oracle"]["symbol"]})
        shown: dict[str, list[str]] = {}
        for r in st["recordings"]:
            for vid, basis in r["shown"].items():
                if basis not in shown.setdefault(vid, []):
                    shown[vid].append(basis)
        st["shown"] = shown

    live: dict[str, dict] = {}        # rid -> what the live run has of it

    def mark(rid: str, rec: dict, basis: str) -> None:
        what = live.setdefault(rid, {"recordings": [], "states": [], "basis": []})
        if rec not in what["recordings"]:
            what["recordings"].append(rec)
        st = reached[rec["key"]]
        if st not in what["states"]:
            what["states"].append(st)
        if basis not in what["basis"]:
            what["basis"].append(basis)
        if rid.startswith("ctl:"):    # a capability is reached with its control (evidence.py)
            for cap in cat.get("capabilities") or []:
                if isinstance(cap, dict) and cap.get("control") == rid:
                    mark(cap["id"], rec, basis)

    live_symbols: dict[str, dict] = {}
    offered: dict[str, list[dict]] = defaultdict(list)
    unmatched: dict[tuple, dict] = {}
    live_only_states = []
    for rec in recordings.values():
        st = reached[rec["key"]]
        m = rec["match"]
        if m["symbol_via"] == "exact" and m["symbol"]:
            live_symbols.setdefault(m["symbol"], {"symbol": m["symbol"], "states": [], "roles": []})
            if st not in live_symbols[m["symbol"]]["states"]:
                live_symbols[m["symbol"]]["states"].append(st)
            if "page" not in live_symbols[m["symbol"]]["roles"]:
                live_symbols[m["symbol"]]["roles"].append("page")
        if m["waiter_symbol"]:
            live_symbols.setdefault(m["waiter_symbol"], {"symbol": m["waiter_symbol"], "states": [], "roles": []})
            if st not in live_symbols[m["waiter_symbol"]]["states"]:
                live_symbols[m["waiter_symbol"]]["states"].append(st)
            if "waiter" not in live_symbols[m["waiter_symbol"]]["roles"]:
                live_symbols[m["waiter_symbol"]]["roles"].append("waiter")
        if m["page"] and m["symbol_via"] == "enclosing":
            # the page frame itself is no symbol of the catalogue: a nested function (the catalogue
            # has none: pytree.symbols_of reads a class's body, not a function's)
            key = f"{m['module']}.{m['page']}" if m["module"] else str(m["page"])
            ent = live_symbols.setdefault(key, {"symbol": key, "states": [], "roles": ["page"], "not_in_catalogue": True, "enclosing": m["symbol"]})
            if st not in ent["states"]:
                ent["states"].append(st)
        if m["strength"] == "none":
            if st not in live_only_states:
                live_only_states.append(st)
        for vid, basis in rec["shown"].items():
            mark(vid, rec, basis)
        matched = set()
        for vid in rec["shown"]:
            for cid in idx.controls_of.get(vid) or []:
                c = idx.controls[cid]
                labels = {norm_label(c.get("label"))} | {norm_label(a) for a in c.get("label_alternatives") or []}
                labels.discard("")
                if labels & rec["on_screen"]:
                    matched |= labels & rec["on_screen"]
                    offered[cid].append(rec)
                    mark(cid, rec, "offered")
        if (m["waiter"] or "") == "Menu.run_loop":
            menu = next((vid for vid in rec["shown"] if idx.control_labels(vid) & rec["on_screen"]), m["view"] or "view:?")
            for b in st["buttons"]:
                nb = norm_label(b)
                if nb not in NAV and nb not in matched:
                    ent = unmatched.setdefault((menu, b), {"view": menu, "label": b, "states": []})
                    if st not in ent["states"]:
                        ent["states"].append(st)

    # -- the edges: the presses, the transitions
    by_from: dict[str, list[dict]] = defaultdict(list)
    for e in edges:
        by_from[e["from"]].append(e)
    for cid, recs in offered.items():
        labels = {norm_label(idx.controls[cid].get("label"))} | {norm_label(a) for a in idx.controls[cid].get("label_alternatives") or []}
        labels.discard("")
        for rec in recs:
            for e in by_from.get(rec["key"]) or []:
                if (e["setup"], e["from_id"]) != (rec["setup"], rec["id"]):
                    continue
                if isinstance(e["input"], dict) and e["input"].get("cmd") == "click" and norm_label(e["input"].get("text")) in labels \
                        and e["outcome"] in ("ok", "ended") and e["to"]:
                    mark(cid, rec, "pressed")
                    break
    transitions = [tr for tr in cat.get("transitions") or [] if isinstance(tr, dict) and tr.get("id")]
    ctl_by_label: dict[tuple, list[str]] = defaultdict(list)
    for cid, c in idx.controls.items():
        labels = {norm_label(c.get("label"))} | {norm_label(a) for a in c.get("label_alternatives") or []}
        labels.discard("")
        for lb in labels:
            ctl_by_label[(c.get("view"), lb)].append(cid)
    tr_observed: dict[str, list[dict]] = defaultdict(list)
    live_only_tr: dict[tuple, dict] = {}
    edge_kinds: Counter = Counter()
    stay_uncertain: set[str] = set()     # `stay` by a row pressed live, the destination one key under several pages
    stay_pressed: dict[str, str] = {}    # `stay` by a row pressed live whose handler led elsewhere and did not return in one input
    src_classes: dict[str, set] = defaultdict(set)      # a key -> the classes of the pages it was reached from
    for e in edges:
        if e["outcome"] in ("ok", "ended") and e["to"] and (e["setup"], e["from_id"]) in recordings:
            src_classes[e["to"]].add(recordings[(e["setup"], e["from_id"])]["match"]["page"].split(".", 1)[0])
    for e in edges:
        if e["outcome"] not in ("ok", "ended") or not isinstance(e["input"], dict) or e["input"].get("cmd") != "click" or not e["to"]:
            continue
        if (e["setup"], e["from_id"]) not in recordings or (e["setup"], e["to_id"]) not in recordings:
            continue
        src, dst = recordings[(e["setup"], e["from_id"])], recordings[(e["setup"], e["to_id"])]
        lb = norm_label(e["input"].get("text"))
        vf = next((v for v in src["shown"] if ctl_by_label.get((v, lb))), None)
        if vf is None:
            edge_kinds["navigation-or-no-control" if lb in NAV else "a row no view of this screen has as a control"] += 1
            continue
        cids = ctl_by_label[(vf, lb)]
        edge_kinds["a control of a view on the screen"] += 1
        vt = set(dst["shown"])
        if len(src_classes[dst["key"]]) > 1:
            # one key, several pages (a scan opened from either): the graph keeps one observation
            # for a key, so only what the waiting frame says is certain of the destination
            vt = {dst["match"]["waiter_view"]} - {None}
            edge_kinds["(a destination reached under several pages: its page frame is not certain)"] += 1
        ended = e["outcome"] == "ended" or dst["obs"]["state"].startswith("boot.")
        observed = vt | ({"exit"} if ended else set()) | ({"stay"} if vf in vt else set())
        says = {str(tr.get("to")) for tr in transitions if tr.get("from") == vf and tr.get("action") in cids}
        if len(src_classes[dst["key"]]) > 1 and "stay" in says:
            stay_uncertain.update(tr["id"] for tr in transitions if tr.get("from") == vf and tr.get("action") in cids and tr.get("to") == "stay")
        for tr in transitions:
            if tr.get("from") == vf and tr.get("action") in cids and str(tr.get("to")) in observed:
                tr_observed[tr["id"]].append({"setup": e["setup"], "from": reached[src["key"]], "input": e["input"], "to": reached[dst["key"]],
                                              "outcome": e["outcome"]})
                mark(tr["id"], src, "edge")
            elif tr.get("from") == vf and tr.get("action") in cids and tr.get("to") == "stay" and "stay" not in observed and len(src_classes[dst["key"]]) == 1:
                # the handler opened another page before the menu stays: the menu, shown again one input after
                for e2 in by_from.get(dst["key"]) or []:
                    if e2["outcome"] == "ok" and e2["to"] and (e2["setup"], e2["to_id"]) in recordings and \
                            vf in recordings[(e2["setup"], e2["to_id"])]["shown"]:
                        tr_observed[tr["id"]].append({"setup": e["setup"], "from": reached[src["key"]], "input": e["input"], "to": reached[dst["key"]],
                                                      "outcome": "ok, the menu again one input later"})
                        mark(tr["id"], src, "edge")
                        break
                else:
                    stay_pressed.setdefault(tr["id"], dst["obs"]["state"])
        for v in vt:
            if v not in says and not (v == vf and "stay" in says):   # the menu stayed: what the catalogue calls stay
                key = (vf, e["input"].get("text"), v)
                ent = live_only_tr.setdefault(key, {"from": vf, "label": e["input"].get("text"), "to": v, "catalogue_says": sorted(says),
                                                    "states": [], "recordings": []})
                if reached[src["key"]] not in ent["states"]:
                    ent["states"].append(reached[src["key"]])
                if len(ent["recordings"]) < 3:
                    ent["recordings"].append({"source": src, "input": e["input"], "target": dst["obs"]["state"]})

    # -- security: the text of a candidate on the screen; its symbol as a live frame
    sec_rows = [sec for sec in cat.get("security") or [] if isinstance(sec, dict) and sec.get("id")]
    sec_by_symbol: dict[str, list[dict]] = defaultdict(list)
    for sec in sec_rows:
        sec_by_symbol[sec.get("symbol")].append(sec)
    for rec in recordings.values():
        m = rec["match"]
        for sid in {m["symbol"], m["waiter_symbol"]} - {None}:
            for sec in sec_by_symbol.get(sid) or []:
                mark(sec["id"], rec, "frame")
        cls = (m["page"] or "").split(".", 1)[0] if m["page"] else None
        cls_rec, _ = idx.symbol(m["module"], cls) if cls else (None, None)
        for sec in sec_by_symbol.get(cls_rec["id"]) or [] if cls_rec else []:   # a candidate on the page's class itself (its def line)
            mark(sec["id"], rec, "class")
        for sec in sec_rows:
            if any(norm_label(t) and norm_label(t) in rec["on_screen"] for t in sec.get("texts") or []):
                mark(sec["id"], rec, "text")

    # -- the records, classified
    records: dict[str, list[dict]] = {}
    for kind in KINDS:
        rows = []
        for r in cat.get(kind) or []:
            if not isinstance(r, dict) or not r.get("id"):
                continue
            rid = r["id"]
            what = live.get(rid)
            sts = what["states"] if what else []
            verified = any(s["verified"] for s in sts)
            tpl = tpl_reach.get(rid) or {}
            cls = classify(bool(sts), verified, tpl.get("verdict"))
            best = order_states(sts)[0] if sts else None
            row = {"id": rid, "class": cls, "joinable": kind != "settings",
                   "why_not": "the record has no label: the screen shows labels only (Krux makes them in each namespace's label())" if kind == "settings" else None,
                   "basis": list(what["basis"]) if what else [], "verified": verified, "n_states": len(sts),
                   "states": short_states(best, 12) if best else [], "example": example_of(best) if best else None,
                   "match": ({"strength": best["match"]["strength"], "view_via": best["match"]["view_via"], "symbol_via": best["match"]["symbol_via"]}
                             if best and kind in ("views", "controls", "capabilities") else None),
                   "named_by": ({"verdict": tpl.get("verdict"), "executors": list(tpl.get("executors") or [])[:3],
                                 "stories": list(tpl.get("stories") or [])[:6], "basis": list(tpl.get("basis") or [])} if not sts and tpl else None)}
            for k in ("label", "kind", "rule", "path", "line", "from", "to", "effect", "view", "control", "namespace", "name", "doc"):
                if rec_val := r.get(k):
                    row[k] = rec_val
            if kind == "security" and r.get("symbol"):
                row["symbol"] = (idx.symbols.get(r["symbol"]) or {}).get("qualname") or r["symbol"]
            if r.get("texts"):
                row["texts"] = list(r["texts"])[:6]
            if kind == "views":
                row["path"] = r.get("path") or (idx.symbols.get(r.get("symbol")) or {}).get("path")
            if kind == "controls":
                row["path"] = str(r.get("menu") or "")[5:].split("#")[0] if r.get("menu") else (idx.views.get(r.get("view")) or {}).get("path")
            if kind == "capabilities":
                row["path"] = (idx.views.get(r.get("view")) or {}).get("path")
            if kind == "transitions" and rid in stay_uncertain:
                row["not_decidable"] = "the row was pressed live; the destination is one key reached under several pages (a scan): whether the menu stayed is not in the graph"
            elif kind == "transitions" and rid in stay_pressed:
                row["not_decidable"] = f"the row was pressed live; its handler led to {stay_pressed[rid]} and the menu was not shown again one input later: whether it stayed is not read"
            if kind == "transitions" and what:
                row["observed"] = [{"setup": o["setup"], "from": o["from"]["states"][0], "input": name_of(o["input"]),
                                    "to": o["to"]["states"][0], "verified": o["from"]["verified"] and o["to"]["verified"]}
                                   for o in tr_observed.get(rid, [])[:6]]
                row["verified"] = all(o["verified"] for o in row["observed"]) and bool(row["observed"])
                if not row["verified"]:
                    row["class"] = "reached-unverified"
            rows.append(row)
        records[kind] = rows
    per_kind = {}
    for kind in KINDS:
        c = Counter(r["class"] for r in records[kind])
        per_kind[kind] = {"total": len(records[kind]), **{cl: c.get(cl, 0) for cl in CLASSES}}
    classes_total = Counter(r["class"] for kind in KINDS for r in records[kind])
    sym_rows = []
    for sid, what in live_symbols.items():
        if what.get("not_in_catalogue"):
            continue
        sym_rows.append({"id": sid, "verified": any(s["verified"] for s in what["states"]), "n_states": len(what["states"]),
                         "roles": what["roles"], "kind": (idx.symbols.get(sid) or {}).get("kind"),
                         "states": short_states(order_states(what["states"])[0], 6) if what["states"] else []})

    state_rows = []
    for st in order_states(reached.values()):
        m = st["match"]
        state_rows.append({"key": st["key"], "states": st["states"], "symbols": st["symbols"], "title": st["title"], "note": st["note"],
                           "message": st["message"][:200], "buttons": st["buttons"], "labels": st["labels"],
                           "min_depth": st["min_depth"], "verified": st["verified"],
                           "drift": [f"{r['setup']}:{r['id'][:8]}: {r['drift']}" for r in st["recordings"] if r["drift"]],
                           "recordings": {f"{r['setup']}:{r['id'][:8]}": {"depth": r["depth"], "verified": r["verified"]} for r in st["recordings"]},
                           "example": example_of(st), "shown": st["shown"],
                           "match": {k: m[k] for k in ("strength", "view", "view_via", "symbol", "symbol_via", "enclosing", "generic",
                                                       "waiter", "waiter_symbol", "waiter_view")} | {"labels": m["labels"], "variants": st["variants"]}})
    miss: Counter = Counter()
    for st in reached.values():
        m = st["match"]
        miss[MISS.get(m["strength"], m["strength"])] += 1
        if m["labels_ambiguous"]:
            miss["(of which the rows named two views alike)"] += 1
    n_rec = len(recordings)
    return {
        "$comment": "Generated by tools/wallets/oracles/crosscheck.py: the live graphs against the catalogue, joined by name. A class here "
                    "is not 'verified': exercised says a live state showing the record was verified by a second recording (explore.py --verify).",
        "wallet": cat.get("wallet"), "executor": executor,
        "catalogue": {"schema": cat.get("schema"), "upstream": cat.get("upstream"), "shape": shape},
        "evidence_template": None,
        "graphs": [{"name": g["name"], "path": g["path"], "sha256": g["sha256"], "setup": g["setup"], "states": len(g["states"]),
                    "edges": len(g["edges"]), "summary": g["summary"]} for g in graphs],
        "summary": {
            "states": {"reached": len(reached), "verified": sum(1 for s in reached.values() if s["verified"]),
                       "unverified": sum(1 for s in reached.values() if not s["verified"]), "recordings": n_rec,
                       "recordings_verified": sum(1 for r in recordings.values() if r["verified"]),
                       "with_two_frames": sum(1 for s in reached.values() if len(s["symbols"]) > 1),
                       "by_setup": {g["name"]: len(g["states"]) for g in graphs},
                       "with_no_symbol": sum(1 for s in reached.values() if not s["symbols"]),
                       "on_a_base_class_frame": sum(1 for r in recordings.values() if r["match"]["generic"])},
            "match": {k: sum(1 for s in reached.values() if s["match"]["strength"] == k) for k in STRENGTHS},
            "match_reasons": dict(miss),
            "edges": {"total": len(edges), "by_outcome": dict(Counter(e["outcome"] for e in edges)), "clicks": dict(edge_kinds)},
            "classes": {cl: classes_total.get(cl, 0) for cl in CLASSES},
            "per_kind": per_kind,
            "symbols_reached": {"n": len(sym_rows), "of": len(cat.get("symbols") or []),
                                "as_page_frame": sum(1 for v in live_symbols.values() if "page" in v["roles"]),
                                "as_waiter": sum(1 for v in live_symbols.values() if "waiter" in v["roles"]),
                                "verified": sum(1 for r in sym_rows if r["verified"]),
                                "template_names": len(tpl_reach)},
            "live_only": {"states": len(live_only_states), "symbols": sum(1 for v in live_symbols.values() if v.get("not_in_catalogue")),
                          "controls": len(unmatched), "transitions": len(live_only_tr)},
        },
        "states": state_rows,
        "live_only": {
            "states": [{"states": s["states"], "symbols": s["symbols"], "min_depth": s["min_depth"], "verified": s["verified"],
                        "buttons": s["buttons"], "message": s["message"][:120], "example": example_of(s)} for s in order_states(live_only_states)[:60]],
            "symbols": [{"symbol": v["symbol"], "enclosing": v.get("enclosing"), "n_states": len(v["states"]),
                         "states": short_states(order_states(v["states"])[0], 4) if v["states"] else [],
                         "example": example_of(order_states(v["states"])[0]) if v["states"] else None}
                        for v in sorted(live_symbols.values(), key=lambda v: -len(v["states"])) if v.get("not_in_catalogue")],
            "controls": [{"view": v, "label": lb, "n_states": len(r["states"]), "states": short_states(order_states(r["states"])[0], 3),
                          "example": example_of(order_states(r["states"])[0])}
                         for (v, lb), r in sorted(unmatched.items(), key=lambda kv: (kv[0][0], -len(kv[1]["states"]), kv[0][1]))],
            "transitions": [{"from": r["from"], "label": r["label"], "to": r["to"], "catalogue_says": r["catalogue_says"],
                             "n_states": len(r["states"]), "verified": all(s["verified"] for s in r["states"]),
                             "examples": [{"setup": x["source"]["setup"], "journey": list(x["source"]["inputs"]), "then": name_of(x["input"]),
                                           "target": x["target"]} for x in r["recordings"]]}
                            for r in sorted(live_only_tr.values(), key=lambda r: (r["from"], r["label"], r["to"]))],
        },
        "symbols_reached": sym_rows,
        "records": records,
    }


# ----------------------------------------------------------------------------- the evidence file
def evidence_doc(result: dict, cat: dict, template: dict | None, inputs: list[dict], mode: str) -> dict:
    """The evidence file of leg 1's shape (``tools/wallets/evidence.py``), with the live verdicts in
    its vocabulary: ``exercised`` = reached on a named executor; the basis says ``live-verified`` or
    ``live-reached``. ``union`` keeps what the template reaches and adds the live run; ``live``
    has the live run alone."""
    executor = result["executor"]
    reach: dict[str, dict] = {}
    if template and mode == "union":
        for rid, rec in (template.get("reach") or {}).items():
            reach[rid] = {"stories": list(rec.get("stories") or []), "executors": list(rec.get("executors") or []),
                          "verdict": rec.get("verdict"), "basis": list(rec.get("basis") or [])}
    live_only_counts = Counter()
    for kind, rows in result["records"].items():
        for row in rows:
            if not row["basis"]:
                continue
            rec = reach.setdefault(row["id"], {"stories": [], "executors": [], "verdict": "unreached", "basis": []})
            basis = ["live-verified" if row["verified"] else "live-reached"] + [f"live:{b}" for b in row["basis"]]
            for b in basis:
                if b not in rec["basis"]:
                    rec["basis"].append(b)
            if executor not in rec["executors"]:
                rec["executors"].append(executor)
            for s in row["states"][:8]:
                s = "live:" + s
                if s not in rec["stories"]:
                    rec["stories"].append(s)
            rec["verdict"] = "exercised"
    colls = list((template or {}).get("summary") or {}) or list(KINDS)
    summary = {}
    for coll in colls:
        total = len([r for r in cat.get(coll) or [] if isinstance(r, dict)])
        c = Counter(reach.get(r.get("id"), {}).get("verdict", "unreached") for r in cat.get(coll) or [] if isinstance(r, dict))
        summary[coll] = {"total": total, "exercised": c.get("exercised", 0), "named": c.get("named", 0), "unreached": c.get("unreached", 0)}
    live = {row["id"]: {"class": row["class"], "basis": row["basis"], "states": row["states"]}
            for kind, rows in result["records"].items() for row in rows if row["basis"]}
    return {
        "$comment": (f"Generated by tools/wallets/oracles/crosscheck.py --evidence-template: the shape of tools/wallets/evidence.py with the "
                     f"verdicts of a LIVE exploration ({executor}). In this vocabulary 'exercised' means reached on a named executor; "
                     f"the basis says whether a second recording agreed (live-verified | live-reached) and what was seen (live:shown, "
                     f"live:widget, live:offered, live:pressed, live:frame, live:text). A verdict is never 'verified' here. Mode: {mode}."),
        "schema": (template or {}).get("schema") or cat.get("schema") or "wallet-catalogue/1",
        "kind": "evidence",
        "wallet": cat.get("wallet"),
        "upstream": {"commit": (cat.get("upstream") or {}).get("commit")},
        "inputs": inputs,
        "corpus": {"stories": sum(g["states"] for g in result["graphs"]), "steps": result["summary"]["edges"]["total"],
                   "with_observations": result["summary"]["states"]["reached"], "nodes": result["summary"]["states"]["reached"],
                   "edges": result["summary"]["edges"]["total"]},
        "summary": summary,
        "reach": dict(sorted(reach.items())),
        "divergences": (template or {}).get("divergences") if template else
                        {"ledger": None, "total": 0, "intentional": [], "open_findings": [], "named": [], "not_compared": [], "not_built": []},
        "live": {"executor": executor, "classes": result["summary"]["classes"], "per_kind": result["summary"]["per_kind"],
                 "states": result["summary"]["states"], "match": result["summary"]["match"], "records": live},
    }


# ----------------------------------------------------------------------------- the page to read
def _cell(x) -> str:
    s = str(x if x is not None else "")
    return s.replace("|", "\\|").replace("\n", " ")[:90]


def _table(head: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]
    return out


def _journey(ex: dict, then: str | None = None, n: int = 8) -> str:
    parts = [name_of(c) for c in (ex or {}).get("inputs", [])[:n]]
    if then:
        parts.append(then)
    return " > ".join(parts)[:90] if parts else "(the first screen)"


def render_md(res: dict, top: int) -> str:
    s = res["summary"]
    pk = s["per_kind"]
    out = [f"# Cross-check: {res['wallet']}, the live run against the catalogue", "",
           f"Executed by: {res['executor']}. Catalogue: schema {res['catalogue']['shape'].get('schema')}, pin "
           f"{(res['catalogue'].get('upstream') or {}).get('commit', '?')[:7]}, read {res['catalogue']['shape'].get('known')}.", "",
           "## Counts", ""]
    out += _table(["kind", "total", "exercised", "reached-unverified", "named", "unreached"],
                  [[k, v["total"], v["exercised"], v["reached-unverified"], v["named"], v["unreached"]] for k, v in pk.items()])
    st, m = s["states"], s["match"]
    out += ["", f"Reached states (the union of the setups, by key): {st['reached']}; verified by a second recording: {st['verified']}; not: "
           f"{st['unverified']}. Recordings: {st['recordings']}, verified {st['recordings_verified']}. Setups: " +
           ", ".join(f"{k} ({v})" for k, v in st["by_setup"].items()) + ".", "",
           "## How the reached states named a record of the catalogue", ""]
    out += _table(["match", "states", "what it means"], [[k, m[k], MISS[k]] for k in STRENGTHS])
    out += ["", f"States reached under two frames (one key, two pages: a scan opened from either): {st['with_two_frames']}. "
           f"Recordings on a base class's frame: {st['on_a_base_class_frame']}; states without a symbol (a final screen): {st['with_no_symbol']}."]
    if s["match_reasons"].get("(of which the rows named two views alike)"):
        out += ["", "The rows named two views alike in " + str(s["match_reasons"]["(of which the rows named two views alike)"]) + " states (the first was taken)."]
    out += ["", "## Edges", "", f"{s['edges']['total']} edges over the union; by outcome: " +
           ", ".join(f"{k} {v}" for k, v in s["edges"]["by_outcome"].items()) + ". Clicks that led somewhere: " +
           "; ".join(f"{k}: {v}" for k, v in s["edges"]["clicks"].items()) + ". A transition is observed when the click's own destination "
           "is the target view (or the same view, for `stay`; the end of the run, for `exit`); a target reached later in the journey is not counted.", ""]
    lo = res["live_only"]
    lc = s["live_only"]
    out += ["## Live-only: reached, and the catalogue does not have it", "",
            f"States with no record: {lc['states']}; page frames that are no symbol of the catalogue: {lc['symbols']}; "
            f"rows offered that are no control of any view on the screen: {lc['controls']}; transitions observed that the catalogue "
            f"does not read: {lc['transitions']}.", ""]
    out += ["### States", ""] + (_table(["states", "symbols", "depth", "verified", "rows / message"],
                                        [[r["states"], r["symbols"], r["min_depth"], r["verified"], (r["buttons"] or [r["message"]])[:5]] for r in lo["states"]])
                                 if lo["states"] else ["(none)"])
    out += ["", "### Page frames that are no symbol of the catalogue", ""] + \
           (_table(["live symbol", "the enclosing record", "states", "an example journey"],
                   [[r["symbol"], r["enclosing"], r["n_states"], _journey(r["example"])] for r in lo["symbols"]])
            if lo["symbols"] else ["(none)"])
    out += ["", "### Rows offered that are no control of any view on the screen", ""] + \
           (_table(["the view of the menu", "row", "states", "an example journey"],
                   [[r["view"], r["label"], r["n_states"], _journey(r["example"])] for r in lo["controls"][:top]])
            if lo["controls"] else ["(none)"])
    out += ["", "### Transitions observed that the catalogue does not read", ""] + \
           (_table(["from", "row", "led to", "the catalogue says", "verified", "an example journey"],
                   [[r["from"], r["label"], r["to"], ", ".join(r["catalogue_says"]) or "nothing by that row", r["verified"],
                     _journey({"inputs": r["examples"][0]["journey"]}, r["examples"][0]["then"])] for r in lo["transitions"][:top]])
            if lo["transitions"] else ["(none)"])

    def group(rows: list[dict]) -> list[str]:
        by = defaultdict(list)
        for r in rows:
            by[r.get("path") or "?"].append(r)
        lines = []
        for path in sorted(by):
            lines.append(f"- `{path}`: " + ", ".join(str(r["id"]).split(":", 1)[1] for r in sorted(by[path], key=lambda r: r.get("line") or 0)))
        return lines or ["(none)"]

    def detail(rows: list[dict], kind: str) -> list[list]:
        out = []
        for r in rows[:top]:
            what = r.get("label") or r.get("effect") or r.get("rule") or r.get("namespace") or ""
            if kind == "security":
                what = f"{r.get('kind')}: " + (" / ".join((r.get("texts") or [])[:2]) or str(r.get("symbol") or "?"))
            elif kind == "views":
                what = str(r.get("doc") or "")[:70]
            elif kind == "transitions":
                what = f"{str(r.get('from')).replace('view:', '')} --[{r.get('label')}]--> {str(r.get('to')).replace('view:', '')}: {r.get('effect')}"
            out.append([r["id"], r.get("path", ""), r.get("line", ""), what, (r.get("named_by") or {}).get("verdict", "")])
        return out

    out += ["", f"## Unreached records, by module (the top {top} of each in the tables)", ""]
    order = ["security", "views", "controls", "capabilities", "transitions", "settings"]
    for kind in order:
        rows = [r for r in res["records"][kind] if r["class"] == "unreached"]
        out += [f"### {kind}: {len(rows)} unreached of {pk[kind]['total']}", ""] + group(rows)
        if kind == "security":
            out += [""] + _table(["id", "module", "line", "kind: the texts the rule fired on, or the symbol it is named by"],
                                 detail(sorted(rows, key=lambda r: (r.get("kind"), r.get("path"), r.get("line") or 0)), kind))
        elif kind == "views":
            out += [""] + _table(["id", "module", "line", "doc"], detail(rows, kind))
        elif kind == "transitions":
            nd = [r for r in rows if r.get("not_decidable")]
            if nd:
                out += ["", f"{len(nd)} of them are `stay` by a row the live run pressed, and whether the menu stayed is not read from the graph:"] + \
                       [f"- {str(r['id']).split(':', 1)[1]} ({str(r.get('from')).replace('view:', '')} --[{r.get('label')}]): {r['not_decidable']}" for r in nd[:top]]
            out += [""] + _table(["id", "module", "", "what the AST read: from --[row]--> to"], detail(rows, kind))
        elif kind == "controls":
            out += [""] + _table(["id", "module", "line", "label"], detail(rows, kind))
        elif kind == "settings":
            out += ["", "Not joinable: a setting has no label in the catalogue, and the screen shows labels only (the live settings menus "
                    "are rows without a record: the table of live-only controls). Their class is the template's, or unreached.", ""]
    out += ["", "## Named (not reached live; the template names them)", ""]
    for kind in order:
        rows = [r for r in res["records"][kind] if r["class"] == "named"]
        out += [f"- {kind} ({len(rows)}): " + ", ".join(str(r["id"]).split(":", 1)[1] for r in rows[:60])]
    out += ["", "## Reached, not verified (reached-unverified)", ""]
    ru = [(k, r) for k in KINDS for r in res["records"][k] if r["class"] == "reached-unverified"]
    out += _table(["kind", "id", "basis", "states"], [[k, r["id"], ", ".join(r["basis"]), ", ".join(r["states"][:4])] for k, r in ru[:top]]) if ru else ["(none)"]
    unv = [r for r in res["states"] if not r["verified"]]
    out += ["", f"States not verified: {len(unv)}.", ""]
    out += _table(["states", "symbols", "depth", "drift"], [[r["states"], r["symbols"], r["min_depth"], "; ".join(r["drift"])[:120]] for r in unv[:top]])
    out += ["", "## Exercised (reached live and verified)", ""]
    for k in KINDS:
        rows = [r for r in res["records"][k] if r["class"] == "exercised"]
        out += [f"- {k} ({len(rows)}): " + ", ".join(f"{str(r['id']).split(':', 1)[1]} [{', '.join(r['basis'])}]" for r in rows[:40])]
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------------------- main
def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    p = argparse.ArgumentParser(description="Cross-checks live graphs of explore.py against the behavioural catalogue of a wallet.")
    p.add_argument("--wallet", required=True)
    p.add_argument("--graph", action="append", required=True, help="a graph.json of explore.py (journeys.jsonl beside it); NAME=PATH names the setup")
    p.add_argument("--catalogue", required=True, help="spec/catalogue/<wallet>.json (read only)")
    p.add_argument("--out", required=True)
    p.add_argument("--evidence-template", help="the evidence file of leg 1 (spec/catalogue/evidence/<wallet>.json): its verdicts name the "
                    "'named' records, its shape is the shape of evidence-<wallet>.live.json; default: beside the catalogue")
    p.add_argument("--executor", help="how the live executor is named in the evidence file")
    p.add_argument("--top", type=int, default=40, help="rows of a table (40)")
    p.add_argument("--evidence-mode", choices=("union", "live"), default="union",
                    help="union: the template's reach kept, the live run added (default); live: the live run alone")
    a = p.parse_args(argv)
    try:
        cat = load_json(Path(a.catalogue))
        shape, missing = catalogue_shape(cat)
        if missing:
            raise ShapeError(f"{a.catalogue}: not a catalogue of a known shape; missing: " + "; ".join(missing) +
                             f" (known: wallet-catalogue/1 of tools/wallets/catalogue.py)")
        graphs = []
        for g in a.graph:
            name, path = g.split("=", 1) if "=" in g and not g.startswith("/") else (None, g)
            graphs.append(load_graph(Path(path), name, a.wallet))
    except ShapeError as e:
        print(f"crosscheck: {e}", file=sys.stderr)
        return 2
    tpl_path = Path(a.evidence_template) if a.evidence_template else Path(a.catalogue).parent / "evidence" / f"{a.wallet}.json"
    template = load_json(tpl_path) if tpl_path.exists() else None
    executor = a.executor or f"{a.wallet} oracle (the live upstream at its pin; the graphs of explore.py: " + "+".join(g["name"] for g in graphs) + ")"
    res = crosscheck(cat, graphs, template, executor, a.top)
    res["evidence_template"] = {"path": str(tpl_path), "sha256": sha16(tpl_path)} if template else None
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "crosscheck.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "crosscheck.md").write_text(render_md(res, a.top), encoding="utf-8")
    if template:
        inputs = [{"path": g["path"], "sha256": g["sha256"], "role": "live graph (explore.py)", "records": g["states"]} for g in graphs]
        inputs.append({"path": str(Path(a.catalogue)), "sha256": sha16(Path(a.catalogue)), "role": "the catalogue", "records": sum(
            v["total"] for v in res["summary"]["per_kind"].values())})
        inputs.append({"path": str(tpl_path), "sha256": sha16(tpl_path), "role": "the evidence of the tree (the template)", "records": len(template.get("reach") or {})})
        doc = evidence_doc(res, cat, template, inputs, a.evidence_mode)
        (out / f"evidence-{a.wallet}.live.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    counts = {"wallet": a.wallet, "states": res["summary"]["states"]["reached"], "verified_states": res["summary"]["states"]["verified"],
              "match": res["summary"]["match"], "classes": res["summary"]["classes"], "per_kind": res["summary"]["per_kind"],
              "live_only": res["summary"]["live_only"], "out": str(out)}
    print(json.dumps(counts, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
