#!/usr/bin/env python3
"""Firmware atlas: one generated page that joins what is known about every state.

  python3 tools/atlas.py --out build/atlas

For each state of the spec: its transitions and guards, the stories that reach
it (hand-written, recorded gate, recorded nightly), its port row, whether the
Slint window draws its template, the legacy source line it was taken from, the
commit and unit that added it, and what the legacy recording holds for it.
Everything on the page is computed from the files of the checkout and from git;
nothing is typed by hand. One HTML file with no external assets.

Optional local inputs, marked absent when missing: the legacy recording
(build/crawl/legacy_sim) and the supervisor ledger (build/supervisor/ledger.jsonl).
"""
from __future__ import annotations

import argparse
import collections
import html
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

HW = re.compile(r"(^|\.|_)(sd|qrcode|qr|scan|camera|smartcard|javacard|card|printer|memorycard)(_|\.|$)")
STATUS_WIDGET_TYPES = {"label", "btn", "page"}
ALL_WIDGET_TYPES = ["label", "page", "btn", "sw", "ta", "btnm", "table", "qrcode", "arc", "mbox"]
def window_types(root: Path) -> set:
    """Widget types the Rust renderer has an arm for, read from its source: the model builds the
    view-model of the screen (rust/model/src/lib.rs, match on the widget's type), the Slint window
    draws it. Labels and the page frame are drawn without an arm. A constant here would go stale
    the way the status line's did."""
    src = root / "rust/model/src/lib.rs"
    if not src.exists():
        return {"label", "btn", "page"}
    text = src.read_text(encoding="utf-8")
    return {"label", "page"} | {t for t in ALL_WIDGET_TYPES if re.search(r'\("' + re.escape(t) + r'",\s*_\)', text)}
LEGACY_FORK = "https://github.com/Amperstrand/specter-diy"
CSS = """
body{background:#0d1117;color:#e6edf3;font:14px system-ui,sans-serif;margin:0;padding:16px}
h1{font:20px system-ui;margin:0 0 4px} h2{font-size:16px;margin:28px 0 8px} a{color:#58a6ff}
code{color:#9cb8d6} .meta{color:#8b949e}
.tiles{display:flex;flex-wrap:wrap;gap:10px;margin:14px 0}
.tile{background:#161b22;border:1px solid #21262d;border-radius:6px;padding:8px 12px;min-width:150px}
.tile b{font-size:20px;display:block} .tile span{color:#8b949e;font-size:12px}
table{border-collapse:collapse;width:100%;font-size:13px} th,td{padding:5px 8px;border-bottom:1px solid #21262d;text-align:left;vertical-align:top}
th{color:#8b949e;cursor:pointer;position:sticky;top:0;background:#0d1117} tr.sel{background:#1f2b3d}
.gate{color:#3fb950} .nightly{color:#58a6ff} .none{color:#ffb347} .hw{color:#8b949e} .bad{color:#ff5b9f} .ok{color:#3fb950}
.pill{display:inline-block;border-radius:9px;padding:0 7px;font-size:11px;background:#21262d;color:#8b949e}
.pill.gate{background:#12291a;color:#3fb950} .pill.nightly{background:#0d2137;color:#58a6ff} .pill.none{background:#2d2110;color:#ffb347}
.pill.ported{background:#12291a;color:#3fb950} .pill.stubbed{background:#2d2110;color:#ffb347} .pill.missing{background:#2d1118;color:#ff5b9f} .pill.specified{background:#0d2137;color:#58a6ff}
#map{overflow:auto;border:1px solid #21262d;border-radius:6px;background:#0d1117;max-height:560px}
#map svg text{fill:#e6edf3;font:11px system-ui} #map svg rect{fill:#161b22;stroke:#30363d}
#map svg rect.gate{stroke:#3fb950} #map svg rect.nightly{stroke:#58a6ff} #map svg rect.none{stroke:#ffb347} #map svg rect.hw{stroke:#484f58;stroke-dasharray:3 2}
#map svg path{fill:none;stroke-width:1.2;opacity:.55} #map svg path.gate{stroke:#3fb950;opacity:.75}
#map svg path.nightly{stroke:#58a6ff} #map svg path.none{stroke:#ffb347} #map svg path.hw{stroke:#484f58;stroke-dasharray:4 3}
#detail{background:#161b22;border:1px solid #21262d;border-radius:6px;padding:12px;margin-top:10px;display:flex;gap:16px;flex-wrap:wrap}
#detail img{width:192px;height:320px;background:#000;border:1px solid #30363d} #detail ul{margin:4px 0;padding-left:18px}
input[type=search]{background:#161b22;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:5px 8px;width:220px}
.shots img{width:120px;height:200px;margin:4px;border:1px solid #30363d}
.gap{background:#161b22;border:1px solid #21262d;border-radius:6px;padding:10px 14px;margin:8px 0}
"""
JS = """
const D=JSON.parse(document.getElementById('data').textContent);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function show(id){const s=D.states[id];if(!s)return;let h='<img alt="no wireframe" src="'+(s.svg||'data:image/gif;base64,R0lGODlhAQABAAAAACw=">')+'">';
h+='<div><b>'+esc(id)+'</b> '+esc(s.screen||'')+' <span class="meta">'+esc(s.file)+'</span><ul>';
for(const t of s.out)h+='<li>'+esc(t.do)+' '+esc(t.arg||'')+(t.when?' <span class="meta">when '+esc(t.when)+'</span>':'')+' &rarr; <a href="#" onclick="show(\''+(D.states[t.to]?t.to:'')+'\');return false">'+esc(t.to||'')+'</a>'+(t.push?' (push '+esc(t.push)+')':'')+'</li>';
h+='</ul><p class="meta">reached from</p><ul>';for(const f of s.in)h+='<li><a href="#" onclick="show(\''+f+'\');return false">'+esc(f)+'</a></li>';h+='</ul>';
h+='<p class="meta">source '+esc(s.source)+' &middot; first commit '+esc(s.first.commit)+' '+esc(s.first.time)+' &middot; '+esc(s.first.unit)+'</p></div>';
document.getElementById('detail').innerHTML=h;}
document.querySelectorAll('th.sort').forEach(th=>th.onclick=()=>{const tb=th.closest('table'),i=[...th.parentNode.children].indexOf(th),rows=[...tb.tBodies[0].rows];
const up=th.dataset.dir!=='up';th.dataset.dir=up?'up':'down';rows.sort((a,b)=>{const x=a.cells[i].dataset.v||a.cells[i].textContent,y=b.cells[i].dataset.v||b.cells[i].textContent;return(up?1:-1)*(parseFloat(x)||x).toString().localeCompare((parseFloat(y)||y).toString(),undefined,{numeric:true})});rows.forEach(r=>tb.tBodies[0].appendChild(r))});
const filter=()=>{const q=document.getElementById('q').value.toLowerCase();document.querySelectorAll('#states tr').forEach(r=>r.hidden=q&&!r.textContent.toLowerCase().includes(q))};
function flow(f){document.querySelectorAll('[data-flow]').forEach(e=>{e.style.opacity=(!f||e.dataset.flow===f)?1:.08})}
"""


def sh(cmd: list[str]) -> str:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=120).stdout


def esc(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def tkey(t: dict) -> tuple:
    return (t["from"], t.get("do"), t.get("arg"))


def tier(story: dict) -> str:
    tags = story.get("tags") or []
    return "hand" if "recorded" not in tags else ("nightly" if "edge" in tags else "gate")


def replay_all(spec: dict) -> list[dict]:
    """Every story through the spec model: the transitions it fires and the host commands it sends."""
    class Recording(SpecModel):
        fired: list

        def _find_transition(self, action):  # type: ignore[override]
            t = super()._find_transition(action)
            if t is not None:
                self.fired.append(t)
            return t

    out = []
    for story in spec["stories"]:
        recs: list = []

        def factory(*a, **k):
            m = Recording(*a, **k)
            m.fired = recs
            return m

        orig = validate_spec.SpecModel
        validate_spec.SpecModel = factory
        try:
            errors = validate_spec.replay(spec, story)
        finally:
            validate_spec.SpecModel = orig
        cmds = {s["request"].split(" ")[0].split("&")[0] for s in story["steps"] if s.get("action") == "host"}
        out.append({"story": story, "tier": tier(story), "fired": [tkey(t) for t in recs], "cmds": cmds, "errors": errors})
    return out


def kind_of(subject: str) -> str:
    if subject.startswith("agent: "):
        unit = subject[7:].rsplit(" (attempt", 1)[0]
        return unit.split(":")[0] if ":" in unit else unit
    if subject.startswith("supervisor:"):
        return "supervisor"
    return "other"


def history(spec: dict, templates) -> tuple[dict, list]:
    """The first commit that names each state, command and template, and every commit of the spec."""
    known = {("state", s) for s in spec["states"]} | {("command", c) for c in spec["commands"]} | {("template", t) for t in templates}
    first: dict = {}
    timeline = []
    for line in sh(["git", "log", "--reverse", "--format=%h%x01%ct%x01%an%x01%s", "--", "spec/", ":(exclude)spec/stories"]).splitlines():
        h, ct, author, subject = line.split("\x01")
        when = datetime.fromtimestamp(int(ct), tz=timezone.utc).strftime("%Y-%m-%d %H:%MZ")
        diff = sh(["git", "show", "--format=", "--unified=0", h, "--", "spec/", ":(exclude)spec/stories"])
        for m in re.finditer(r'^\+\s*"?([A-Za-z0-9_.\-]+)"?\s*:\s*\{', diff, re.M):
            for kind in ("state", "command", "template"):
                if (kind, m.group(1)) in known:
                    first.setdefault((kind, m.group(1)), {"commit": h, "time": when, "author": author, "subject": subject, "unit": kind_of(subject)})
        timeline.append({"commit": h, "time": when, "author": author, "subject": subject, "unit": kind_of(subject),
                         "added": [k[1] for k, v in first.items() if v["commit"] == h and k[0] == "state"]})
    return first, timeline


def template_status(screens: dict, theme: dict, root: Path) -> dict:
    """Per template: the widget types the status line counts as pending (its fixed set), and the
    ones the Rust renderer has no arm or no theme entry for (a static reading, not a screenshot)."""
    window = window_types(root)
    layout = theme.get("layout") or {}
    out = {}
    for tid, t in screens.items():
        types = sorted({w["type"] for w in t.get("widgets", [])})
        lacks = [x for x in types if x not in window]
        if "ta" in types and tid not in (layout.get("text_areas") or {}):
            lacks.append("ta:theme")
        if "btnm" in types and tid not in (layout.get("keypads") or {}):
            lacks.append("btnm:theme")
        out[tid] = {"types": types, "status_pending": [x for x in types if x not in STATUS_WIDGET_TYPES], "window_lacks": lacks}
    out["(window types)"] = window
    return out


def recording(root: Path, spec: dict) -> dict | None:
    path = root / "build/crawl/legacy_sim/crawl.json"
    if not path.exists():
        return None
    j = json.loads(path.read_text())
    by_title: dict = {}
    for sid, st in spec["states"].items():
        t = st.get("title")
        if t and "{{" not in t and st.get("screen"):
            by_title.setdefault((st["screen"], mask(t.strip())), []).append(sid)
    arrivals: dict = collections.defaultdict(list)
    for e in j.get("edges", []):
        snap = e.get("snap")
        if not snap:
            continue
        cands = by_title.get((snapshot_template(snap), mask((snap.get("title") or "").strip())))
        key = cands[0] if cands else None
        arrivals[key if key else "(unmatched)"].append(e)
    return {"age_s": int(time.time() - path.stat().st_mtime), "nodes": len(j.get("nodes", {})), "edges": len(j.get("edges", [])),
            "sessions": len(j.get("sessions", [])), "seconds": j.get("seconds"), "stale_paths": j.get("stale_paths"),
            "arrivals": {k: len(v) for k, v in arrivals.items()},
            "unmatched_titles": sorted({f"{snapshot_template(e['snap'])} / {mask((e['snap'].get('title') or '').strip())}"
                                        for e in arrivals.get("(unmatched)", [])})}


def layout_graph(spec: dict, fired_by: dict, states: dict) -> dict:
    """States in columns by their distance from boot; one edge per concrete target."""
    S = spec["states"]
    succ: dict = collections.defaultdict(list)
    for t in spec["transitions"]:
        for tgt in (t.get("to"), t.get("push")):
            if tgt in S and tgt != t["from"]:
                succ[t["from"]].append(tgt)
    dist = {"boot": 0}
    queue = collections.deque(["boot"])
    while queue:
        s = queue.popleft()
        for n in succ[s]:
            if n not in dist:
                dist[n] = dist[s] + 1
                queue.append(n)
    far = max(dist.values(), default=0) + 1
    for s in S:
        dist.setdefault(s, far)
    layers: dict = collections.defaultdict(list)
    for s, d in dist.items():
        layers[d].append(s)
    pos = {}
    for d, members in layers.items():
        for i, s in enumerate(sorted(members)):
            pos[s] = (d * 232, i * 28 + 8)
    W, H = (len(layers)) * 232 + 20, max(len(m) for m in layers.values()) * 28 + 20
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">']
    seen = set()
    for t in spec["transitions"]:
        for tgt, style in ((t.get("to"), ""), (t.get("push"), " (push)")):
            if tgt not in S or tgt == t["from"] or (t["from"], tgt) in seen:
                continue
            seen.add((t["from"], tgt))
            (x1, y1), (x2, y2) = pos[t["from"]], pos[tgt]
            k = tkey(t)
            cls = "gate" if fired_by.get(k, {}).get("gate") else "nightly" if fired_by.get(k, {}).get("nightly") else "hw" if states[t["from"]]["hardware_only"] else "none"
            bend = 60 if x2 <= x1 else 90
            parts.append(f'<path data-flow="{esc(t.get("file"))}" class="{cls}" d="M{x1 + 204},{y1 + 11} C{x1 + 204 + bend},{y1 + 11} {x2 - bend},{y2 + 11} {x2 - 4},{y2 + 11}">'
                         f'<title>{esc(t["from"])} -- {esc(t.get("do"))} {esc(t.get("arg"))}{" when " + str(t.get("when")) if t.get("when") else ""} --&gt; {esc(tgt)}{style} [{esc(t.get("file"))}]</title></path>')
    for s, (x, y) in pos.items():
        cls = "gate" if states[s]["proof"]["gate"] else "nightly" if states[s]["proof"]["nightly"] else "hw" if states[s]["hardware_only"] else "none"
        parts.append(f'<a href="#" onclick="show(\'{esc(s)}\');return false" data-flow="{esc(S[s].get("file"))}">'
                     f'<rect class="{cls}" x="{x}" y="{y}" width="208" height="22" rx="4"><title>{esc(s)}: {esc(states[s]["proof_text"])}</title></rect>'
                     f'<text x="{x + 6}" y="{y + 15}">{esc(s)}</text></a>')
    parts.append("</svg>")
    return {"svg": "".join(parts), "flows": sorted({S[s].get("file") or "?" for s in S}), "layers": len(layers)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-wireframes", action="store_true")
    ap.add_argument("--root", help="checkout to read (default: the one this file is in)")
    args = ap.parse_args()
    t0 = time.monotonic()
    root = Path(args.root).resolve() if args.root else ROOT
    globals()["ROOT"] = root
    sys.path.insert(0, str(root / "python"))
    sys.path.insert(0, str(root / "tools"))
    import validate_spec
    from crawl_legacy import mask
    from specter_harness.expectations import snapshot_template
    from specter_harness.spec import SpecModel, load_spec
    globals().update(SpecModel=SpecModel, load_spec=load_spec, mask=mask, snapshot_template=snapshot_template, validate_spec=validate_spec)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    spec = load_spec()
    S = spec["states"]
    port = json.loads((root / "port/map.json").read_text(encoding="utf-8")) if (root / "port/map.json").exists() else {"states": {}, "commands": {}, "menus": {}, "evidence": {}}
    legacy = json.loads((root / "spec/legacy-map.json").read_text(encoding="utf-8")) if (root / "spec/legacy-map.json").exists() else {"areas": {"ux": []}, "legacy": {}, "summary": {}}
    screens = json.loads((root / "spec/screens.json").read_text(encoding="utf-8"))["screens"]
    tstat = template_status(screens, spec.get("theme") or json.loads((root / "spec/theme.json").read_text(encoding="utf-8")), root)
    window = tstat.pop("(window types)")
    replays = replay_all(spec)
    fired_by: dict = collections.defaultdict(lambda: {"gate": [], "nightly": [], "hand": []})
    cmd_by: dict = collections.defaultdict(lambda: {"gate": [], "nightly": [], "hand": []})
    for r in replays:
        for k in r["fired"]:
            fired_by[k][r["tier"] if r["tier"] != "hand" else "hand"].append(r["story"]["id"])
        for c in r["cmds"]:
            cmd_by[c][r["tier"] if r["tier"] != "hand" else "hand"].append(r["story"]["id"])
    for k, v in fired_by.items():
        v["gate"] = sorted(set(v["gate"] + v["hand"]))
    for k, v in cmd_by.items():
        v["gate"] = sorted(set(v["gate"] + v["hand"]))
    seen: dict = collections.defaultdict(lambda: {"gate": [], "nightly": []})
    by_key = {tkey(t): t for t in spec["transitions"]}
    for k, v in fired_by.items():
        t = by_key.get(k)
        if not t:
            continue
        for s in [t["from"]] + [x for x in (t.get("to"), t.get("push")) if x in S]:
            seen[s]["nightly"].extend(v["nightly"])
            seen[s]["gate"].extend(v["gate"])
    seen["boot"]["gate"].append("start")
    first, timeline = history(spec, screens)
    rec = recording(root, spec)
    ledger = [json.loads(l) for l in (root / "build/supervisor/ledger.jsonl").read_text().splitlines() if l.strip()] if (root / "build/supervisor/ledger.jsonl").exists() else []
    mism = json.loads((root / "build/crawl/legacy_sim/mismatches.json").read_text()) if (root / "build/crawl/legacy_sim/mismatches.json").exists() else None
    head = sh(["git", "log", "--oneline", "-1"]).strip() or "(no commits)"
    dirty = [l for l in sh(["git", "status", "--short"]).splitlines() if l.strip()]
    ux = legacy.get("areas", {}).get("ux", [])
    legacy_commit = legacy.get("legacy", {}).get("commit")

    def proof(sid: str) -> dict:
        return {"gate": sorted(set(seen[sid]["gate"])), "nightly": sorted(set(seen[sid]["nightly"]))}

    states = {}
    for sid, st in S.items():
        p = proof(sid)
        row = port.get("states", {}).get(sid, {})
        f = first.get(("state", sid), {"commit": "-", "time": "-", "unit": "-", "author": "-", "subject": "-"})
        tpl = st.get("screen")
        arrivals = [n for k, n in (rec or {}).get("arrivals", {}).items() if k == sid]
        states[sid] = {"screen": tpl, "file": st.get("file"), "source": st.get("source"), "title": st.get("title"), "note": st.get("note"),
                       "buttons": st.get("buttons"), "proof": p,
                       "proof_text": (f"{len(p['gate'])} gate, {len(p['nightly'])} nightly" if p["gate"] or p["nightly"] else "reached by no story"),
                       "hardware_only": bool(HW.search(sid)), "ui": row.get("ui"), "rust": row.get("rust"),
                       "rendered": row.get("rendered"), "tests": row.get("tests") or [],
                       "lacks": tstat.get(tpl, {}).get("window_lacks", ["no template"]),
                       "first": f, "recorded": arrivals[0] if arrivals else 0,
                       "svg": f"wireframes/{sid}.svg" if (root / "wireframes" / f"{sid}.svg").exists() else None,
                       "out": [t for t in spec["transitions"] if t["from"] == sid], "in": sorted({t["from"] for t in spec["transitions"] if sid in (t.get("to"), t.get("push")) and t["from"] != sid})}
    for t in spec["transitions"]:
        fired_by[tkey(t)]
    graph = layout_graph(spec, fired_by, states)
    if not args.no_wireframes and (root / "wireframes").exists():
        (out / "wireframes").mkdir(exist_ok=True)
        for f in (root / "wireframes").glob("*.svg"):
            shutil.copy(f, out / "wireframes" / f.name)
    shots = sorted((root / "tests/baselines/legacy_sim").glob("*.png")) if (root / "tests/baselines/legacy_sim").exists() else []
    if shots:
        (out / "shots").mkdir(exist_ok=True)
        for f in shots:
            shutil.copy(f, out / "shots" / f.name)

    def badge(p: dict) -> str:
        if p["gate"]:
            return f'<span class="pill gate">{len(p["gate"])} gate</span>'
        return f'<span class="pill nightly">{len(p["nightly"])} nightly</span>' if p["nightly"] else '<span class="pill none">no story</span>'

    def src_link(source: str | None) -> str:
        m = re.match(r"([\w/\-.]+\.py):(\d+)(?:\s*\((.*)\))?", source or "")
        if not m:
            return esc(source) or "-"
        text = f"{m.group(1)}:{m.group(2)}" + (f" ({m.group(3)})" if m.group(3) else "")
        if legacy_commit:
            return f'<a href="{LEGACY_FORK}/blob/{legacy_commit}/{m.group(1)}#L{m.group(2)}" target="_blank" rel="noopener">{esc(text)}</a>'
        return esc(text)

    def cls_for(p: dict) -> str:
        return "gate" if p["gate"] else "nightly" if p["nightly"] else "none"

    n_states, n_trans = len(S), len(spec["transitions"])
    hw_states = [s for s in S if HW.search(s)]
    seen_any = [s for s in S if seen[s]["gate"] or seen[s]["nightly"]]
    sim_unseen = [s for s in S if not (seen[s]["gate"] or seen[s]["nightly"]) and not HW.search(s)]
    trans_fired = {k for k, v in fired_by.items() if v["gate"] or v["nightly"] or v["hand"]}
    hw_trans = [t for t in spec["transitions"] if HW.search(t["from"]) or HW.search(str(t.get("to"))) or HW.search(str(t.get("push")))]
    sim_keys = {tkey(t) for t in spec["transitions"]} - {tkey(t) for t in hw_trans}
    cmd_hit = {c for c, v in cmd_by.items() if v["gate"] or v["nightly"]}
    outc = collections.Counter(r["outcome"] for r in ledger)
    greens = sorted(r["ts"] for r in ledger if r["outcome"] == "green")
    hours = (datetime.fromisoformat(ledger[-1]["ts"]) - datetime.fromisoformat(ledger[0]["ts"])).total_seconds() / 3600 if len(ledger) > 1 else 0
    stale_svg = sorted(f.stem for f in (root / "wireframes").glob("*.svg") if f.stem not in S) if (root / "wireframes").exists() else []
    ux_status = collections.Counter(u.get("status") for u in ux)
    full_static = [t for t, v in tstat.items() if not v["window_lacks"]]
    full_status = [t for t, v in tstat.items() if not v["status_pending"]]

    h = [f"<!doctype html><meta charset='utf-8'><title>specte-rs firmware atlas</title><style>{CSS}</style>",
         f"<h1>Firmware atlas</h1><p class='meta'>generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%SZ')} from {esc(head)}"
         f"{f'; {len(dirty)} uncommitted path(s)' if dirty else ''}; {time.monotonic() - t0:.1f} s; every number is computed, none typed</p>",
         "<div class='tiles'>",
         f"<div class='tile'><b>{len(seen_any)}/{n_states}</b><span>states reached by a story ({len(hw_states)} hardware-only)</span></div>",
         f"<div class='tile'><b>{len(trans_fired & sim_keys)}/{len(sim_keys)}</b><span>simulator-testable transitions fired ({len(spec['transitions']) - len(sim_keys)} need hardware)</span></div>",
         f"<div class='tile'><b>{len(cmd_hit)}/{len(spec['commands'])}</b><span>host commands sent by a story</span></div>",
         f"<div class='tile'><b>{len(replays)}</b><span>stories: {sum(r['tier'] == 'hand' for r in replays)} hand-written, {sum(r['tier'] == 'gate' for r in replays)} recorded gate, {sum(r['tier'] == 'nightly' for r in replays)} nightly; {sum(1 for r in replays if r['errors'])} do not replay</span></div>",
         f"<div class='tile'><b>{len(full_static)}/{len(screens)}</b><span>templates whose widget types the window handles (static reading); the status line says {len(full_status)}</span></div>",
         f"<div class='tile'><b>{len(ux)}</b><span>legacy UX items: " + ", ".join(f"{k} {v}" for k, v in sorted(ux_status.items(), key=lambda x: -x[1])) + "</span></div>"]
    if rec:
        h.append(f"<div class='tile'><b>{rec['edges']}</b><span>recorded edges, {rec['nodes']} screens, {rec['sessions']} sessions in {rec['seconds']} s, {rec['age_s'] // 60} min old</span></div>")
    if ledger:
        h.append(f"<div class='tile'><b>{outc['green']}</b><span>green units of {len(ledger)} ledger rows in {hours:.1f} h ({outc['red']} red, {outc['parked']} parked); last green {esc(greens[-1][11:16] if greens else '-')}Z</span></div>")
    if mism is not None:
        h.append(f"<div class='tile'><b>{len(mism)}</b><span>recorded paths the spec model does not replay (work list)</span></div>")
    h.append("</div>")

    h.append("<h2>Flow map</h2><p class='meta'>Columns = distance from boot. Green: reached by a gate story; blue: only by nightly; amber: no story, simulator-testable; grey: hardware-only. Lines follow the colour of their transition. Hover for guards. Click a state for its detail.</p>")
    h.append("<p>" + " ".join(f"<label><input type='radio' name='flow' onclick=\"flow('{esc(f)}')\"> {esc(f)}</label>" for f in graph["flows"]) + " <label><input type='radio' name='flow' onclick=\"flow('')\" checked> all</label></p>")
    h.append(f"<div id='map'>{graph['svg']}</div><div id='detail'><p class='meta'>Click a state in the map or a table row.</p></div>")

    h.append("<h2>States</h2><p><input id='q' type='search' oninput='filter()' placeholder='filter states'></p>"
             "<table id='states'><thead><tr><th class='sort'>state</th><th class='sort'>proof</th><th class='sort'>flow file</th><th class='sort'>template drawn</th>"
             "<th class='sort'>port row</th><th class='sort'>legacy source</th><th class='sort'>added by</th><th class='sort'>recording</th></tr></thead><tbody>")
    for sid in sorted(states):
        s = states[sid]
        lacks = "" if not s["lacks"] else " <span class=none>lacks " + esc(", ".join(s["lacks"])) + "</span>"
        undrawn = " <span class=none>not fully drawn</span>" if s["rendered"] is False else ""
        h.append(f"<tr onclick=\"show('{esc(sid)}');document.querySelectorAll('#states tr').forEach(r=>r.classList.remove('sel'));this.classList.add('sel')\">"
                 f"<td><a href='#' onclick=\"show('{esc(sid)}');return false\"><code>{esc(sid)}</code></a>{' <span class=\"pill\">hardware</span>' if s['hardware_only'] else ''}</td>"
                 f"<td data-v='{len(s['proof']['gate']) * 1000 + len(s['proof']['nightly'])}'>{badge(s['proof'])}</td><td>{esc(s['file'])}</td>"
                 f"<td data-v='{len(s['lacks'])}'>{esc(s['screen'] or '-')}{lacks}</td>"
                 f"<td>{esc(s['ui'] or s['rust'] or '-')}{undrawn} <span class='meta'>{len(s['tests'])} gate test(s)</span></td>"
                 f"<td>{src_link(s['source'])}</td><td><code>{esc(s['first']['commit'])}</code> <span class='meta'>{esc(s['first']['time'])} {esc(s['first']['unit'])}</span></td>"
                 f"<td data-v='{s['recorded']}'>{s['recorded'] or '-'}</td></tr>")
    h.append("</tbody></table>")

    h.append("<h2>Transitions</h2><table><thead><tr><th class='sort'>from</th><th class='sort'>action</th><th class='sort'>guard</th><th class='sort'>to</th><th class='sort'>proof</th><th class='sort'>flow file</th></tr></thead><tbody>")
    for t in sorted(spec["transitions"], key=lambda t: (t.get("file") or "", t["from"], str(t.get("do")), str(t.get("arg")))):
        p = fired_by[tkey(t)]
        to = t.get("to") if t.get("to") in S else esc(str(t.get("to")))
        h.append(f"<tr><td><code>{esc(t['from'])}</code></td><td>{esc(t.get('do'))} {esc(t.get('arg'))}</td><td class='meta'>{esc(t.get('when'))}</td>"
                 f"<td>{to}{'' if not t.get('push') else ' push ' + esc(t['push'])}</td><td data-v='{len(p['gate']) * 1000 + len(p['nightly'])}'>{badge(p)}</td><td>{esc(t.get('file'))}</td></tr>")
    h.append("</tbody></table>")

    h.append("<h2>Host commands</h2><p class='meta'>The Rust model answers a command without a first screen from the spec tables (lib.rs, table_answer); none is computed from key material.</p>"
             "<table><thead><tr><th class='sort'>command</th><th class='sort'>proof</th><th class='sort'>port row</th><th>request</th><th>example response</th><th class='sort'>legacy source</th></tr></thead><tbody>")
    for cid, c in sorted(spec["commands"].items()):
        row = port.get("commands", {}).get(cid, {})
        h.append(f"<tr><td><code>{esc(cid)}</code></td><td data-v='{len(cmd_by[cid]['gate']) * 1000 + len(cmd_by[cid]['nightly'])}'>{badge(cmd_by[cid])}</td>"
                 f"<td>{esc(row.get('rust') or '-')} / {esc(row.get('ui') or '-')} <span class='meta'>{len(row.get('tests') or [])} gate test(s)</span></td>"
                 f"<td><code>{esc(c.get('request'))}</code></td><td><code>{esc(str(c.get('example', {}).get('response'))[:60])}</code></td><td>{src_link(c.get('source'))}</td></tr>")
    h.append("</tbody></table>")

    h.append("<h2>Screen templates</h2><table><thead><tr><th class='sort'>template</th><th class='sort'>drawn (static reading)</th><th class='sort'>status line</th><th>widget types</th><th>states</th><th class='sort'>legacy source</th></tr></thead><tbody>")
    for tid in sorted(tstat, key=lambda k: len(tstat[k]["window_lacks"])):
        v = tstat[tid]
        users = sorted(s for s, st in S.items() if st.get("screen") == tid)
        src = screens[tid].get("source") or screens[tid].get("module")
        h.append(f"<tr><td><code>{esc(tid)}</code></td><td data-v='{len(v['window_lacks'])}'>{'' if not v['window_lacks'] else '<span class=none>lacks ' + esc(', '.join(v['window_lacks'])) + '</span>'}</td>"
                 f"<td data-v='{len(v['status_pending'])}'>{'' if not v['status_pending'] else '<span class=none>pending ' + esc(', '.join(v['status_pending'])) + '</span>'}</td>"
                 f"<td>{esc(', '.join(v['types']))}</td><td>{len(users)} <span class='meta'>{esc(', '.join(users[:6]))}{' ...' if len(users) > 6 else ''}</span></td><td>{src_link(src)}</td></tr>")
    h.append("</tbody></table>")

    h.append(f"<h2>Legacy firmware, module by module</h2><p class='meta'>{esc(str(legacy.get('legacy', {})))}</p>"
             "<table><thead><tr><th class='sort'>legacy item</th><th class='sort'>kind</th><th class='sort'>status</th><th>legacy source</th><th>spec rows</th><th>new repo</th><th>open</th></tr></thead><tbody>")
    for u in sorted(ux, key=lambda u: (str(u.get("status")), str(u.get("id")))):
        lg, sp, nw = u.get("legacy", {}), u.get("spec", {}), u.get("new", {})
        lg_src = f"{lg.get('file')}:{lg.get('line')}"
        h.append(f"<tr><td><code>{esc(u.get('id'))}</code></td><td>{esc(u.get('kind'))}</td><td><span class='pill {esc(u.get('status'))}'>{esc(u.get('status'))}</span></td>"
                 f"<td>{src_link(lg_src)}</td>"
                 f"<td>{len(sp.get('states') or [])} states, {len(sp.get('transitions') or [])} transitions, {len(sp.get('stories') or [])} stories</td>"
                 f"<td>{esc(nw.get('model') or 'rust/model')}; {esc(', '.join(nw.get('modules') or []))}; slint {esc((nw.get('renderer') or {}).get('slint'))}"
                 f"{'' if not (nw.get('renderer') or {}).get('pending_widget_types') else ' (' + esc(', '.join(nw['renderer']['pending_widget_types'])) + ')'}</td>"
                 f"<td class='meta'>{esc('; '.join(map(str, (u.get('open') or []))))[:300]}</td></tr>")
    h.append("</tbody></table>")

    h.append("<h2>History of the spec</h2><table><thead><tr><th>commit</th><th>time</th><th>unit kind</th><th>subject</th><th>states first named here</th></tr></thead><tbody>")
    for c in reversed(timeline[-60:]):
        h.append(f"<tr><td><code>{esc(c['commit'])}</code></td><td>{esc(c['time'])}</td><td>{esc(c['unit'])}</td><td>{esc(c['subject'])}</td><td class='meta'>{esc(', '.join(c['added']))}</td></tr>")
    h.append("</tbody></table>")

    h.append("<h2>What is missing</h2>")
    h.append(f"<div class='gap'><b>{len(sim_unseen)} simulator-testable states reached by no story:</b> {esc(', '.join(sorted(sim_unseen)))}</div>")
    h.append(f"<div class='gap'><b>{len(spec['commands']) - len(cmd_hit)} host commands sent by no story:</b> {esc(', '.join(sorted(set(spec['commands']) - cmd_hit)))}</div>")
    h.append(f"<div class='gap'><b>Templates the window does not draw completely (static reading):</b> {esc(', '.join(t for t in tstat if tstat[t]['window_lacks']))}. "
             f"The status line counts {len(full_status)} of {len(screens)} as complete, from a fixed set of three widget types in tools/status.py; the window handles {len(window)}.</div>")
    h.append(f"<div class='gap'><b>Wireframes without a state:</b> {esc(', '.join(stale_svg)) or 'none'}; <b>states without a wireframe:</b> {esc(', '.join(sorted(s for s in S if not states[s]['svg'])))}</div>")
    if rec:
        h.append(f"<div class='gap'><b>Recorded screens that match no spec state by template and title</b> ({rec['arrivals'].get('(unmatched)', 0)} arriving edges): {esc('; '.join(rec['unmatched_titles']))}</div>")
    if shots:
        h.append("<div class='gap'><b>Legacy screenshots:</b> " + " ".join(f"<a href='shots/{esc(f.name)}'>{esc(f.stem)}</a>" for f in shots)
                 + ". They are named by story step, so no state can be linked to its picture.</div>")
    h.append("<div class='shots'>" + "".join(f"<a href='shots/{esc(f.name)}'><img loading='lazy' src='shots/{esc(f.name)}' alt='{esc(f.stem)}'></a>" for f in shots) + "</div>")

    data = {"states": {k: {"screen": v["screen"], "file": v["file"], "out": [{kk: t.get(kk) for kk in ("do", "arg", "when", "to", "push")} for t in v["out"]], "in": v["in"], "source": v["source"], "first": v["first"], "svg": v["svg"]} for k, v in states.items()}}
    h.append(f"<script type='application/json' id='data'>{json.dumps(data, ensure_ascii=False).replace('</', '<\\/')}</script><script>{JS}</script>")
    (out / "atlas.html").write_text("".join(h), encoding="utf-8")
    print(f"atlas: {out / 'atlas.html'} ({(out / 'atlas.html').stat().st_size // 1024} KB) in {time.monotonic() - t0:.1f} s")
    print(f"  states {len(seen_any)}/{n_states} reached; transitions {len(trans_fired & sim_keys)}/{len(sim_keys)} simulator-testable fired; "
          f"commands {len(cmd_hit)}/{len(spec['commands'])}; templates drawn (static) {len(full_static)}/{len(screens)} vs status line {len(full_status)}; "
          f"history {len(timeline)} commits, {sum(1 for (k, _), v in first.items() if k == 'state')} of {n_states} states dated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
