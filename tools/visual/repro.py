"""A repro package: the least that shows a cause again, with what to read beside it.

For a cause (causes.py): the member story with the fewest steps, cut at the screen where the
cause shows; the two panels and their difference around what was found; the thresholds of the
policy with their why; the symbols of the spec, of the port's map and of its obligations that
name the rows and the code; and one command that takes the capture again on the port only and
says whether the cause still shows (`tools/visual.py repro <id> --check`). A package is small
on purpose: it is what a session reads instead of the atlas.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from visual import tree as T

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "specte-visual-repro/1"
PAD = 40
MAX_WIDTH = 720                                     # the three crops side by side, at most


def _json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).is_file() else None


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:48]


def policy_of(policy) -> dict:
    """What decided the screen, and why it is what it is."""
    out = {"id": policy.id, "mode": policy.mode, "decides": policy.doc.get("kinds"), "thresholds": {}, "why": {}}
    for section in ("pixel", "layout", "color", "legibility", "repeatability"):
        node = policy.doc.get(section) or {}
        out["thresholds"][section] = {k: v for k, v in node.items() if not k.startswith("why")}
        out["why"][section] = {k[4:]: v for k, v in node.items() if k.startswith("why")}
    return out


def symbols_of(cause: dict, inv, out: Path) -> list[dict]:
    """Every symbol a cause names, with where it is: read from the navigation the tools make
    (`tools/obligations.py --locations`), else from where it lives by its name."""
    nav = _json(out / "navigation.json") or {}
    index = {str(v.get("id", k)) if isinstance(v, dict) else str(k): v for k, v in (nav.items() if isinstance(nav, dict) else [])}
    rows = []
    for sid in cause.get("symbols") or []:
        m = re.fullmatch(r"spec#screen\.([a-z_0-9]+)(?:\.row\.([a-z_0-9]+))?", sid)
        if m:
            template, role = m.group(1), m.group(2)
            where = f"spec/screens.json ({template}{', row ' + role if role else ''})"
            doc = inv.row_text(template, role) if role else next((v for k, v in (inv.screens.get(template) or {}).items()
                                                                  if k != "widgets" and isinstance(v, str)), None)
        elif sid.startswith("spec#theme"):
            where, doc = "rust/model/spec.json (theme)", None
        elif sid.startswith("rust#"):
            where, doc = f"rust/model/src/lib.rs ({sid.split('::')[-1]})", None
        else:
            where, doc = sid, None
        row = {"id": sid, "where": where}
        if doc:
            row["doc"] = str(doc)[:160]
        hit = index.get(sid) or index.get(sid.replace("spec#", "").replace("rust#", ""))
        if isinstance(hit, dict):
            row["location"] = {k: hit[k] for k in ("file", "line", "path", "crate", "module") if k in hit}
        rows.append(row)
    for oid in cause.get("obligations") or []:
        hit = (inv.ui.get(tuple(oid[3:].split(".row."))) if oid.startswith("UI.") and ".row." in oid else None) or []
        rows.append({"id": oid, "where": "port/obligations.json", "doc": f"the row's obligation ({len(hit)})"})
    for state in inv.rust_of(cause["templates"][0])[:3] if cause.get("templates") else []:
        rows.append({"id": f"port-map:{state['state']}", "where": state["source"] or state["rust"], "doc": f"renders {cause['templates'][0]} (rust: {state['rust']})"})
    return rows


def crop(rec: dict, out: Path, name: str) -> str | None:
    """The two panels and their difference around what was found, as one small image."""
    from PIL import Image

    triplet = out / rec["triplet"] if rec.get("triplet") else None
    if not triplet or not triplet.is_file():
        return None
    image = Image.open(triplet).convert("RGB")
    w = image.width // 3
    box = None
    for item in (rec.get("layout") or {}).get("items", []):
        if (item.get("a") or item.get("b") or {}).get("bbox") and item["status"] in rec.get("codes", []):
            box = (item.get("a") or item.get("b"))["bbox"]
            break
    if box:
        x0, y0, x1, y1 = (max(0, box[0] - PAD), max(0, box[1] - PAD), min(w, box[2] + PAD), min(image.height, box[3] + PAD))
    else:
        x0, y0, x1, y1 = 0, 0, w, image.height
    parts = [image.crop((x0 + k * w, y0, x1 + k * w, y1)) for k in range(3)]
    width = sum(p.width for p in parts) + 2 * (len(parts) - 1)
    if width > MAX_WIDTH:
        scale = MAX_WIDTH / width
        parts = [p.resize((max(1, int(p.width * scale)), max(1, int(p.height * scale))), Image.LANCZOS) for p in parts]
    joined = Image.new("RGB", (sum(p.width for p in parts) + 2 * (len(parts) - 1), max(p.height for p in parts)), (0, 0, 0))
    x = 0
    for p in parts:
        joined.paste(p, (x, 0))
        x += p.width + 2
    path = out / "repro" / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    joined.save(path, optimize=True)
    return f"repro/{name}.png"


def package(cause: dict, records: list[dict], out: Path, policy, inv, runs: dict) -> dict:
    """`records`: the screens of the cause's clusters; `runs`: executor -> run of the comparison."""
    of = {(r["story"], r["step"], r["phase"], r.get("k", 0)) for r in records}
    members = {(s, i, p, k) for c in cause["clusters"] for s, i, p, k in of} or of
    pick = sorted(members, key=lambda m: (m[1], m[0]))[0]
    rec = next(r for r in records if (r["story"], r["step"], r["phase"], r.get("k", 0)) == pick)
    from visual.stories import by_id

    story = by_id().get(rec["story"])
    # the steps up to the screen and no further: a capture's step 0 is the boot, and its step i is
    # what the i-th step with an action of the story led to (a step that only expects is not one)
    # (2026-12-26: one step too many led past the screen)
    steps = [{k: v for k, v in st.items() if k in ("action", "label", "value", "request", "confirm", "arg")}
             for st in (s for s in story["steps"] if "action" in s)] if story else []
    steps = steps[:rec["step"]]
    name = cause["id"]
    image = crop(rec, out, name)
    return {"schema": SCHEMA, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "id": name, "kind": cause["kind"],
            "title": cause["title"], "triage": cause["triage"], "where": cause["where"], "priority": cause["priority"],
            "screens": cause["screens"], "clusters": cause["clusters"], "templates": cause["templates"],
            "example": {"story": rec["story"], "step": rec["step"], "phase": rec["phase"], "template": rec["template"],
                        "class": rec["class"], "reasons": rec.get("reasons"), "findings": [f for f in rec.get("findings") or []][:6]},
            "steps": steps, "image": image, "policy": policy_of(policy), "symbols": symbols_of(cause, inv, out),
            "run": runs.get("rust_renderer"), "condition": condition(cause, rec),
            "reproduce": [f"tools/visual.py capture --stories {rec['story']} --run repro --repeat 1",
                          f"tools/visual.py compare --a legacy_sim@{runs['legacy_sim']} --b rust_renderer@{runs['rust_renderer']} --stories {rec['story']}",
                          f"tools/visual.py repro {name} --check"],
            "regression": {"command": f"tools/visual.py repro {name} --check", "expects": "persisting until the port draws or says it as the legacy does",
                           "last": None}}


TREE_KINDS = {"drawn_twice": "drawn_twice", "text_only_a": "text_only_on_a", "text_only_b": "text_only_on_b", "row_not_drawn": "text_only_on_a"}


def condition(cause: dict, rec: dict) -> dict:
    """What must be seen again for the cause to still show: its finding of the elements, by
    code, role and text. A cause the elements do not tell of is judged by the pixels."""
    code = TREE_KINDS.get(cause["kind"])
    f = next((f for f in rec.get("findings") or [] if f["measure"] == "tree" and f["code"] == code), None) if code else None
    return {"measure": "tree", "code": f["code"], "role": f.get("role"), "text": f.get("text")} if f else {}


def candidate(pkg: dict, out: Path) -> str:
    """The package's steps as a story a capture can take: a candidate under
    build/visual/stories (read with the stories of the spec, not one of them)."""
    from visual.stories import by_id

    sid = f"repro-{_slug(pkg['id'])}"
    extra = out / "stories"
    extra.mkdir(parents=True, exist_ok=True)
    # with the setup of the story the screen was met in: without it the steps lead to another screen
    # (2026-12-26: host_settings came out as an alert, and the alert of a key stored as the menu)
    story = {"id": sid, "title": f"repro of {pkg['id']}: {pkg['title'][:80]}", "tags": ["repro"],
             "setup": (by_id().get(pkg["example"]["story"]) or {}).get("setup"), "steps": pkg["steps"]}
    (extra / f"{sid}.json").write_text(json.dumps({"stories": [story]}, indent=1, ensure_ascii=False) + "\n")
    return sid


def judge(pkg: dict, out: Path, sid: str | None = None) -> dict:
    """Said after the candidate was captured again (run `repro`, the port only): does the
    cause still show on the screen the package names."""
    before = pkg["example"]
    run = pkg.get("run") or "t1"
    sid = sid or f"repro-{_slug(pkg['id'])}"
    new = _json(out / "captures" / "rust_renderer" / "repro" / sid / "manifest.json")
    if not new:
        return {"status": "error", "said": f"no capture of {sid} in run repro: run the command"}
    if new.get("error"):
        return {"status": "error", "said": new["error"]}
    steps = [st for st in new["steps"] if "action" in st]
    at = next((st for st in new["steps"] if st.get("i") == before["step"]), steps[-1] if steps else {})
    last = at.get("stable") or {}
    said = {"at": new.get("captured_at"), "template": last.get("template"), "class_before": before["class"]}
    if last.get("template") != before["template"]:
        return {**said, "status": "changed", "said": f"the port now shows {last.get('template')} where it showed {before['template']}"}
    cond = pkg.get("condition") or {}
    legacy = _json(out / "captures" / "legacy_sim" / run / before["story"] / "manifest.json")
    old = _json(out / "captures" / "rust_renderer" / run / before["story"] / "manifest.json")
    old_step = next((st for st in (old or {}).get("steps") or [] if st.get("i") == before["step"]), {})
    if cond.get("measure") == "tree" and legacy:
        was = next((st for st in legacy["steps"] if st.get("i") == before["step"]), {})
        fact = T.diff((was.get("stable") or {}).get("tree"), last.get("tree"), last.get("template"))
        found = [f for f in _tree_findings(fact) if f["code"] == cond["code"]
                 and (cond.get("role") is None or f.get("role") == cond["role"])
                 and (not cond.get("text") or str(cond["text"])[:12] in str(f.get("text") or ""))]
        return {**said, "status": "persisting" if found else "changed",
                "said": ("still: " + "; ".join(f["detail"][:120] for f in found[:3])) if found else "the elements no longer differ so"}
    same = bool(old_step) and last.get("pixels_sha256") == (old_step.get("stable") or {}).get("pixels_sha256")
    return {**said, "status": "persisting" if same else "changed",
            "said": "the port draws the same screen as before" if same else "the port draws another screen than before: compare it to be told"}


def _tree_findings(fact: dict | None) -> list[dict]:
    if not fact:
        return []
    out = [{"code": "drawn_twice", "detail": "drawn twice", "text": None, "role": None} for _ in fact.get("twice_b") or []]
    out += [{"code": f"text_only_on_{u['side']}", "detail": f"{u['side']}: {u['text'][:80]}", "text": u["text"], "role": u.get("role")}
            for u in T.unsaid(fact, [])]
    return out
