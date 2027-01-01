"""The evidence of a wallet: which stories and recordings reach which records of its catalogue.

The catalogue says what the upstream can do. The evidence says what this repository has *seen*
of it, from what is in the tree, joined by name and never guessed:

* the stories of the wallet (``spec/stories``, ``spec/seedsigner/stories``,
  ``spec/krux/stories``) and the recordings in the tree (``spec/seedsigner/recorded``: the
  Rust device's own screens), replayed as traces (``taps.py``): a view is *exercised* when a
  recorded screen is recognized as it, a control when a recorded screen offers its label or a
  story pressed it there;
* for specter-diy, ``spec/legacy-map.json`` (which GUI call site a story reaches, made by the
  gate's own tools) and the ledger of the port (``port/ledger.json``);
* for krux, ``docs/krux-inventory.json`` (the inventory the Krux campaign made from the
  frontend's menus and its recordings), joined by the source file of a menu and by its labels
  (the menu site of that file whose labels are the inventory's; a match by label alone, across
  files, is not made);
* the divergences: the ledger for specter-diy; the "Known divergences" of ``docs/seedsigner.md``
  and ``docs/krux.md`` for the two others, read as they are written (their names, their first
  words), classed only where the text says it (a boundary that is not compared, a feature not
  built); none is called intentional unless its text says so.

Verdicts: ``exercised`` (reached by a story or a recording on a named executor), ``named`` (an
inventory says it exists under that label), ``unreached`` (nothing in the tree reaches it).
The ``basis`` of a record says on what its verdict rests: ``shown`` (a screen was seen that
is this view), ``offered`` (a screen a story reaches shows this control; nothing says it was
pressed), ``pressed`` (a story or a recording took it), ``inventory`` (a named match).
A verdict is never ``verified`` here: verification is a comparison of two recordings, which
``tools/krux/compare.py`` and the SeedSigner comparison make, and whose summaries are not in the
tree.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import catalogue  # noqa: E402
import engine  # noqa: E402
import taps  # noqa: E402

ROOT = catalogue.ROOT
COLLECTIONS_OF_INTEREST = ("views", "controls", "capabilities", "transitions", "settings", "security")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class Evidence:
    def __init__(self, wallet: str, root: Path = ROOT):
        self.wallet, self.root = wallet, root
        self.cat = (json.loads((root / "spec" / "catalogue" / f"{wallet}.json").read_text(encoding="utf-8"))
                    if (root / "spec" / "catalogue" / f"{wallet}.json").exists() else None)
        if self.cat is None:
            raise SystemExit(f"{wallet}: no catalogue; run: tools/wallets/run.py inventory --write --wallet {wallet}")
        self.reach: dict[str, dict] = {}
        self.inputs: list[dict] = []
        self.card = taps.card_for(wallet)

    def mark(self, rid: str, story: str | None, executor: str, verdict: str, basis: str = "") -> None:
        rec = self.reach.setdefault(rid, {"stories": [], "executors": [], "verdict": verdict, "basis": []})
        if basis and basis not in rec["basis"]:
            rec["basis"].append(basis)
        order = {"exercised": 0, "named": 1, "unreached": 2}
        if order[verdict] < order[rec["verdict"]]:
            rec["verdict"] = verdict
        if story and story not in rec["stories"]:
            rec["stories"].append(story)
        if executor and executor not in rec["executors"]:
            rec["executors"].append(executor)
        if rid.startswith("ctl:"):   # a capability is reached with its control
            for cap in self.cat["capabilities"]:
                if cap["control"] == rid:
                    self.mark(cap["id"], story, executor, verdict, basis)

    def input(self, path: Path, role: str, records: int) -> None:
        if path.exists():
            self.inputs.append({"path": str(path.relative_to(self.root)) if path.is_relative_to(self.root) else str(path),
                                "sha256": sha256(path), "role": role, "records": records})

    # ------------------------------------------------------------------ the traces in the tree
    def corpus(self) -> dict:
        traces = taps.traces_for(self.wallet, self.card, self.root)
        graphs, with_obs, steps = [], 0, 0
        views_by_id = {v["id"]: v for v in self.cat["views"]}
        controls_by_id = {c["id"]: c for c in self.cat["controls"]}
        for t in traces:
            steps += len(t.steps)
            if not any(o is not None for _, o in t.steps):
                continue
            with_obs += 1
            tg = engine.graph_from_trace(self.card, t.name, t.steps, t.setup, t.boot_obs, t.origin)
            graphs.append(tg)
            for node in tg.nodes.values():
                for vid in node.views:
                    self.mark(vid, t.name, "recording", "exercised", "shown")
            for e in tg.edges.values():
                node = tg.nodes.get(e.frm)
                if e.obs is None or node is None:
                    continue
                label = e.action.label
                if label is None and e.action.do == "button" and (e.action.value or "").upper() == "PRESS":
                    label = focused_label(node.obs)   # the joystick's press chooses the focused option
                if label is None:
                    continue
                for vid in node.views:
                    for cid in views_by_id.get(vid, {}).get("controls", []):
                        if controls_by_id[cid]["label"] == label:
                            self.mark(cid, t.name, "recording", "exercised", "pressed")
        g = engine.merge_graphs(graphs, self.wallet) if graphs else engine.Graph(self.wallet)
        for p in sorted({str(t.origin) for t in traces}):
            self.input(Path(p) if p.startswith("/") else self.root / p, "stories-or-recordings",
                       sum(1 for t in traces if str(t.origin) == p))
        return {"stories": len(traces), "steps": steps, "with_observations": with_obs, "nodes": len(g.nodes), "edges": len(g.edges)}

    def _story_files(self) -> list[Path]:
        if self.wallet == "specter-diy":
            return sorted((self.root / "spec" / "stories").glob("*.json"))
        return sorted((self.root / "spec" / self.wallet).rglob("*.json"))

    # ------------------------------------------------------------------ what the tree says per wallet
    def join_specter(self) -> None:
        path = self.root / "spec" / "legacy-map.json"
        if not path.exists():
            return
        data = _load(path)
        rows = data.get("screens", {}).get("rows", [])
        self.input(path, "legacy map: GUI call sites and the stories that reach them", len(rows))
        views_by_id = {v["id"]: v for v in self.cat["views"]}
        controls_by_id = {c["id"]: c for c in self.cat["controls"]}
        for row in rows:
            vid = f"view:{row['file']}#{row['line']}"
            if vid not in views_by_id:
                continue
            stories = row.get("stories") or []
            for s in stories:
                self.mark(vid, s, "legacy_sim, spec (the suites of the gate)", "exercised", "shown")
            texts = json.dumps(row.get("texts") or {})
            for cid in views_by_id[vid].get("controls", []):
                if stories and controls_by_id[cid]["label"] in texts:   # the screen shows it; a press is not shown here
                    for s in stories:
                        self.mark(cid, s, "legacy_sim, spec", "exercised", "offered")

    def join_krux(self) -> None:
        path = self.root / "docs" / "krux-inventory.json"
        if not path.exists():
            return
        data = _load(path)
        menus = data.get("menus", [])
        items = [i for m in menus for i in m.get("items", [])]
        self.input(path, "the Krux campaign's inventory (the frontend's menus, its recordings)", len(items))
        executor = "rust (the frontend's recordings)"
        # the catalogue's menu sites by file: menu:<file>#<line> -> its controls
        sites: dict[str, dict[str, list[dict]]] = {}
        for c in self.cat["controls"]:
            site = c.get("menu") or ""
            if site.startswith("menu:"):
                sites.setdefault(site[5:].split("#", 1)[0], {}).setdefault(site, []).append(c)

        for menu in menus:
            m = re.match(r"^(.+?):", menu.get("source") or "")
            if not m:
                continue
            want = {i.get("label") for i in menu.get("items", [])}
            # the menu site of that file whose labels are this menu's (the inventory's lines
            # do not always match the tree: a file and its labels are what is joined)
            best, best_score = [], -1.0
            for controls in sites.get(m.group(1), {}).values():
                have = {c["label"] for c in controls}
                score = len(want & have) - 0.25 * len(have - want)
                if score > best_score:
                    best, best_score = controls, score
            if best_score <= 0:
                continue
            for s in menu.get("reached_in") or []:
                for vid in sorted({c["view"] for c in best}):
                    self.mark(vid, s, executor, "exercised", "shown")
            for item in menu.get("items", []):
                for ctl in best:
                    if ctl["label"] != item.get("label"):
                        continue
                    taken = item.get("taken_in") or []
                    if taken and item.get("status") == "built":
                        for s in taken:
                            self.mark(ctl["id"], s, executor, "exercised", "pressed")
                    elif item.get("status") == "built":
                        self.mark(ctl["id"], None, "rust", "named", "inventory")

    def join_divergences(self) -> dict:
        out = {"ledger": None, "total": 0, "intentional": [], "open_findings": [], "named": [], "not_compared": [], "not_built": []}
        if self.wallet == "specter-diy":
            path = self.root / "port" / "ledger.json"
            if path.exists():
                divs = _load(path).get("divergences", [])
                out["ledger"] = "port/ledger.json"
                out["total"] = len(divs)
                out["intentional"] = [d["id"] for d in divs if d.get("kind") == "decision"]
                out["open_findings"] = [d["id"] for d in divs if d.get("kind") == "finding" and d.get("status") == "open"]
                self.input(path, "the ledger of the port: its divergences", len(divs))
        else:
            doc = self.root / "docs" / f"{self.wallet}.md"
            if doc.exists():
                items = divergences_of_doc(doc.read_text(encoding="utf-8"))
                out["ledger"] = str(doc.relative_to(self.root)) + " (Known divergences)"
                out["total"] = len(items)
                for name, text in items:
                    low = text.lower()
                    if "not compared" in low or "not a divergence" in low or "boundary" in low:
                        out["not_compared"].append(name)
                    elif "not built" in low or "no counterpart" in low or "not copied" in low or "not mirrored" in low:
                        out["not_built"].append(name)
                    else:
                        out["named"].append(name)
        return out

    # ------------------------------------------------------------------ the file
    def build(self) -> dict:
        # the records of the tree's own tools and campaigns first (they name the executor), then
        # the corpus, replayed
        if self.wallet == "specter-diy":
            self.join_specter()
        elif self.wallet == "krux":
            self.join_krux()
        corpus = self.corpus()
        summary = {}
        for name in COLLECTIONS_OF_INTEREST:
            total = len(self.cat.get(name, []))
            counted = {"exercised": 0, "named": 0, "unreached": 0}
            for rec in self.cat.get(name, []):
                counted[self.reach.get(rec["id"], {}).get("verdict", "unreached")] += 1
            summary[name] = {"total": total, **counted}
        return {
            "$comment": f"Generated by tools/wallets/run.py coverage --write --wallet {self.wallet}; do not edit. What the tree "
                        f"reaches of the catalogue of {self.wallet}, joined by name (docs/wallets.md). A verdict here is never "
                        f"'verified': that is a comparison of two recordings.",
            "schema": catalogue.SCHEMA,
            "kind": "evidence",
            "wallet": self.wallet,
            "upstream": {"commit": self.cat["upstream"]["commit"]},
            "inputs": self.inputs,
            "corpus": corpus,
            "summary": summary,
            "reach": dict(sorted(self.reach.items())),
            "divergences": self.join_divergences(),
        }


def focused_label(obs) -> str | None:
    """The option a list has the focus on (``note`` says ``focus=N``), else its first control."""
    m = re.search(r"focus=(\d+)", str(getattr(obs, "note", "") or ""))
    controls = obs.controls() if hasattr(obs, "controls") else []
    if m and int(m.group(1)) < len(controls):
        return controls[int(m.group(1))]
    return controls[0] if controls else None


def divergences_of_doc(text: str) -> list[tuple[str, str]]:
    """The numbered items of the 'Known divergences' section of a page: (the bold name or the first
    words, the item's text)."""
    out = []
    lines = text.split("\n")
    inside = False
    for i, line in enumerate(lines):
        if line.startswith("###") or line.startswith("## "):
            inside = bool(re.search(r"^###?#?\s*Known divergences", line))
            continue
        if not inside:
            continue
        m = re.match(r"^(\d+)\.\s+(.*)", line)
        if not m:
            if out and line.startswith("   ") and out:
                out[-1] = (out[-1][0], out[-1][1] + " " + line.strip())
            continue
        body = m.group(2)
        bold = re.match(r"\*\*(.+?)\*\*", body)
        name = bold.group(1).strip().rstrip(".") if bold else body.strip().rstrip(".")[:60]
        out.append((name, re.sub(r"\*\*", "", body).strip()))
    return out


def path_of(wallet: str) -> Path:
    return ROOT / "spec" / "catalogue" / "evidence" / f"{wallet}.json"


def write(wallet: str, root: Path = ROOT) -> Path:
    data = Evidence(wallet, root).build()
    path = (root / "spec" / "catalogue" / "evidence" / f"{wallet}.json") if root == ROOT else path_of(wallet)
    catalogue.dump(path, data)
    return path
