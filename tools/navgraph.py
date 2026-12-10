#!/usr/bin/env python3
"""Interactive navigation graph of a legacy-firmware crawl: crawl.json -> one HTML file.

The HTML is self-contained (inline SVG + vanilla JS, no network), so it opens from
file://. Nodes are screens, edges are transitions, dashed red edges are the ones the
crawler could not perform. With --base, a second crawl is overlaid to show what a new
crawl adds. With --portmap, the panel lists the spec rows no story exercises yet.

    .venv/bin/python tools/navgraph.py build/crawl/legacy_sim/crawl.json -o navgraph.html
    .venv/bin/python tools/navgraph.py NEW.json --base OLD.json --portmap port/map.json -o navgraph.html
    .venv/bin/python tools/navgraph.py build/crawl/legacy_sim/crawl.json --list
    .venv/bin/python tools/navgraph.py --selftest
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from collections import defaultdict, deque
from pathlib import Path

NODE_W, NODE_H, COL_GAP, ROW_GAP = 196, 44, 84, 30
CLASS_COLORS = {
    "Menu": "#3d6ea5", "Alert": "#a5473d", "Prompt": "#9a6a2b", "QRAlert": "#7a4ea5",
    "Progress": "#5d8a3a", "TransactionScreen": "#b0578f", "WalletScreen": "#2f8a83",
    "WalletInfoScreen": "#2f8a83", "XPubScreen": "#2f8a83", "PinScreen": "#6b6b6b",
    "HostSettings": "#8a6d3b", "InputScreen": "#557a2f", "DerivationScreen": "#557a2f",
    "NumericScreen": "#557a2f", "NewMnemonicScreen": "#2f6f8a", "RecoverMnemonicScreen": "#2f6f8a",
    "Bip85MnemonicScreen": "#2f6f8a",
}


def load(path: str | Path) -> dict:
    return json.loads(Path(path).read_text())


def short_title(node: dict, limit: int = 30) -> str:
    title = " / ".join(part.strip() for part in str(node.get("title") or "").splitlines() if part.strip())
    title = title.replace("#FF9A00 ", "").replace(" #", "").replace("#", "")
    return title if len(title) <= limit else title[: limit - 1] + "\u2026"


def subline(node: dict, cls: str) -> str:
    """Class name and the first buttons: most menus share the title 'What do you want to do?'."""
    buttons = [str(b.get("text")).replace("\uf053", "").replace("\uf054", "").replace("\uf00c", "").strip()
               for b in node.get("buttons", []) if b.get("text") and not b.get("key")]
    text = cls + (" +popup" if node.get("popup") else "") + (" \u00b7 " + ", ".join(buttons[:2]) if buttons else "")
    return text[:44]


def step_text(steps: list[dict]) -> str:
    parts = []
    for s in steps:
        label = s.get("label") if s.get("label") is not None else s.get("value")
        text = str(label).replace("\uf053", "<").replace("\uf054", ">").replace("\uf00c", "")
        parts.append(f"{s.get('do')}: {text.strip()}")
    return "; ".join(parts)


def edge_key(edge: dict) -> tuple:
    target = edge.get("to") if edge.get("to") is not None else "!" + str(edge.get("error"))[:80]
    return edge["from"], step_text(edge["steps"]), target


def sort_key(crawl: dict, sid: str) -> tuple:
    n = crawl["nodes"][sid]
    return (bool(n.get("popup")), n.get("screen") or "~", str(n.get("title") or ""))


def layered(crawl: dict) -> dict[str, tuple[int, int]]:
    """BFS depth from the boot screens; one column per depth, stable order inside a column."""
    nodes, edges = crawl["nodes"], crawl["edges"]
    depth: dict[str, int] = {}
    boot = [s for s in crawl.get("boot_sids") or [] if s in nodes]
    if not boot:
        targeted = {e["to"] for e in edges if e.get("to")}
        boot = [s for s in nodes if s not in targeted]
    if not boot:
        boot = [next(iter(nodes))]
    queue = deque((s, 0) for s in boot)
    for s in boot:
        depth[s] = 0
    while queue:
        sid, d = queue.popleft()
        for e in edges:
            to = e.get("to")
            if e["from"] == sid and to in nodes and to not in depth:
                depth[to] = d + 1
                queue.append((to, d + 1))
    for s in nodes:                      # unreachable from the boot screens: last column
        depth.setdefault(s, max(depth.values(), default=0) + 1)
    columns: dict[int, list[str]] = defaultdict(list)
    for sid in sorted(nodes, key=lambda s: sort_key(crawl, s)):
        columns[depth[sid]].append(sid)
    pos = {}
    for d, sids in columns.items():
        for row, sid in enumerate(sids):
            pos[sid] = (24 + d * (NODE_W + COL_GAP), 24 + row * (NODE_H + ROW_GAP))
    return pos


def dead_ends(crawl: dict) -> list[tuple[str, str]]:
    """Screens whose every outgoing edge failed: nothing behind them was ever seen."""
    out: list[tuple[str, str]] = []
    by_source = defaultdict(list)
    for e in crawl["edges"]:
        by_source[e["from"]].append(e)
    for sid, edges in by_source.items():
        if edges and all(e.get("error") for e in edges):
            n = crawl["nodes"][sid]
            out.append((f"{n.get('screen')}{' +popup' if n.get('popup') else ''} {short_title(n, 48)}",
                        str(edges[0].get("error"))[:90]))
    return sorted(out)


def coverage(portmap: dict | None) -> tuple[list[str], int, int]:
    if not portmap:
        return [], 0, 0
    states = portmap.get("states", {})
    rows = list(states.values()) if isinstance(states, dict) else states
    unexercised = sorted(k for k, r in states.items() if isinstance(r, dict) and not r.get("exercised_by"))
    rendered = sum(1 for r in rows if isinstance(r, dict) and r.get("rendered") is True)
    return unexercised, rendered, len(rows)


def svg_graph(crawl: dict, base: dict | None) -> tuple[str, int, int, int, int, int]:
    pos = layered(crawl)
    nodes, edges = crawl["nodes"], crawl["edges"]
    base_nodes = set(base["nodes"]) if base else set()
    base_edges = {edge_key(e) for e in base["edges"]} if base else set()
    parts, seen, n_err = [], set(), 0
    for i, e in enumerate(edges):
        key = edge_key(e)
        dup = key in seen
        seen.add(key)
        src = e["from"]
        x1, y1 = pos[src]
        failed = bool(e.get("error"))
        n_err += failed
        diff = "" if not base else (" new" if src not in base_nodes or key not in base_edges else "")
        tip = html.escape(f"{short_title(nodes[src], 60)}\n{step_text(e['steps'])}\n" +
                          (f"ERROR: {e.get('error')}" if failed else
                           f"-> {short_title(nodes[e['to']], 60) if e.get('to') in nodes else e.get('to')}"), quote=True)
        if failed or e.get("to") not in pos:
            # nothing was ever reached behind this edge: a stub that ends in a cross
            sx, sy = x1 + NODE_W, y1 + NODE_H / 2
            d = (f"M{sx},{sy} l46,0 M{sx + 40},{sy - 6} l12,12 M{sx + 40},{sy + 6} l12,-12")
            lx, ly = sx + 58, sy + 4
        elif e.get("to") == src:
            x1b, y1b = x1 + NODE_W - 26, y1
            d = (f"M{x1b},{y1b} c26,-30 60,-30 60,0 c0,22 -26,26 -46,20")
            lx, ly = x1 + NODE_W + 26, y1 - 40
        else:
            x2, y2 = pos[e["to"]]
            sx, sy = x1 + NODE_W, y1 + NODE_H / 2
            tx, ty = x2, y2 + NODE_H / 2
            bend = max(50.0, abs(tx - sx) * 0.5)
            if tx < sx:                      # back edge: loop around the outside
                up = ty < sy
                my = min(sy, ty) - 70 - (i % 4) * 14 if up else max(sy, ty) + 70 + (i % 4) * 14
                d = (f"M{sx},{sy} C{sx + bend},{sy} {tx - bend},{my} {(sx + tx) / 2},{my} "
                     f"S{tx - bend},{ty} {tx},{ty}")
                lx, ly = (sx + tx) / 2, my - 4
            else:
                d = f"M{sx},{sy} C{sx + bend},{sy} {tx - bend},{ty} {tx},{ty}"
                lx, ly = (sx + 3 * (sx + bend) + 3 * (tx - bend) + tx) / 8, (sy + 3 * sy + 3 * ty + ty) / 8
            d += f" M{tx - 9},{ty - 5} L{tx},{ty} L{tx - 9},{ty + 5}"
        label = html.escape(step_text(e["steps"])[:44], quote=True)
        shift = (i % 5) * 6 - 12
        parts.append(
            f'<g class="edge{diff}{" err" if failed else ""}{" dup" if dup else ""}" data-tip="{tip}">'
            f'<path class="hit" d="{d}"/><path class="line" d="{d}"/>'
            f'<text x="{lx:.0f}" y="{ly + shift:.0f}">{label}</text></g>')
    order = sorted(nodes, key=lambda s: (pos[s][0], pos[s][1]))
    for sid in order:
        n = nodes[sid]
        x, y = pos[sid]
        cls = n.get("screen") or "?"
        color = CLASS_COLORS.get(cls, "#666")
        popup = " popup" if n.get("popup") else ""
        diff = "" if not base else (" new" if sid not in base_nodes else " old")
        buttons = [str(b.get("text")).replace("\uf053", "< ").replace("\uf054", " >").replace("\uf00c", "")
                   for b in n.get("buttons", []) if b.get("text") and not b.get("key")]
        tip = html.escape(f"{cls}{' (popup)' if n.get('popup') else ''}\n{short_title(n, 200)}\n"
                          f"buttons: {', '.join(buttons) or '-'}", quote=True)
        parts.append(
            f'<g class="node{diff}{popup}" data-id="{html.escape(sid, quote=True)}" data-tip="{tip}" '
            f'transform="translate({x},{y})">'
            f'<title>{tip}</title>'
            f'<rect class="cls-{html.escape(cls)}" width="{NODE_W}" height="{NODE_H}" rx="7" fill="{color}"/>'
            f'<text class="t" x="8" y="17">{html.escape(short_title(n))}</text>'
            f'<text class="c" x="8" y="34">{html.escape(subline(n, cls))}</text>'
            f'<circle cx="{NODE_W - 11}" cy="11" r="9" fill="#ffffff"/>'
            f'<text class="n" x="{NODE_W - 11}" y="15">{len(buttons)}</text></g>')
    base_only_nodes = len(set(nodes) - base_nodes) if base else 0
    base_only_edges = len({edge_key(e) for e in edges} - base_edges) if base else 0
    return "".join(parts), len(nodes), len(edges), n_err, base_only_nodes, base_only_edges


HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Legacy crawl navigation graph</title>
<style>
:root{{color-scheme:dark}}
body{{margin:0;background:#12171f;color:#e6edf3;font:13px/1.45 system-ui,sans-serif;height:100vh;display:flex;flex-direction:column}}
header{{display:flex;gap:18px;align-items:center;padding:8px 14px;background:#1a212b;border-bottom:1px solid #2d3742;flex-wrap:wrap}}
header b{{font-size:14px}} header .stat{{color:#9fb0c3}}
header input[type=search]{{background:#0e1319;color:#e6edf3;border:1px solid #39434f;border-radius:5px;padding:4px 8px;width:230px}}
main{{display:flex;flex:1;min-height:0}}
#wrap{{flex:1;position:relative;overflow:hidden;cursor:grab}}
#wrap.drag{{cursor:grabbing}}
svg{{width:100%;height:100%;display:block}}
#legend{{position:absolute;left:10px;bottom:10px;background:#1a212bcc;border:1px solid #2d3742;border-radius:6px;padding:6px 8px;font-size:12px;max-height:38%;overflow:auto;columns:2;column-gap:18px}}
#legend label{{display:block;cursor:pointer}} #legend i{{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px}}
#panel{{width:360px;overflow:auto;border-left:1px solid #2d3742;background:#161c25;padding:10px 12px}}
#panel h3{{margin:0 0 6px;font-size:13px}} #panel h4{{margin:10px 0 4px;font-size:12px;color:#9fb0c3}}
#panel li{{margin:1px 0}} #panel .muted{{color:#8494a7}}
.node{{cursor:pointer}} .node rect{{stroke:#0b0e13;stroke-width:1}} .node.popup rect{{stroke-dasharray:5 3;stroke:#fff}}
.node text{{fill:#fff;font:600 11.5px system-ui,sans-serif;pointer-events:none}} .node text.c{{font:10px system-ui,sans-serif;opacity:.8}}
.node text.n{{fill:#12171f;font:700 10px system-ui,sans-serif}}
.edge .line{{fill:none;stroke:#8fa3bb;stroke-width:1.3}} .edge .hit{{fill:none;stroke:transparent;stroke-width:10}}
.edge text{{fill:#aab8c9;font:9.5px system-ui,sans-serif;paint-order:stroke;stroke:#12171f;stroke-width:3px;pointer-events:none}}
.edge.err .line{{stroke:#e5534b;stroke-dasharray:6 4}} .edge.err text{{fill:#e5534b}}
.edge.dup{{opacity:.55}}
svg.hide-err .edge.err{{display:none}}
.node.new rect{{stroke:#2fd07a;stroke-width:3}} .edge.new .line{{stroke:#2fd07a}} .edge.new text{{fill:#2fd07a}}
svg.diff .node:not(.new),svg.diff .edge:not(.new){{opacity:.10}}
.node.dim{{opacity:.10}}
#tip{{position:fixed;display:none;background:#0e1319;border:1px solid #39434f;border-radius:5px;padding:6px 8px;max-width:420px;white-space:pre-wrap;pointer-events:none;z-index:9;font-size:12px}}
table{{border-collapse:collapse;font-size:12px}} td{{border-top:1px solid #2d3742;padding:2px 6px;vertical-align:top}}
</style></head><body>
<header><b>Legacy crawl navigation graph</b><span class="stat">{stats}</span>
<input id="q" type="search" placeholder="filter: title, class, button text">
<label><input id="diffbox" type="checkbox" {diffdisabled}> only differences</label>
<label><input id="errbox" type="checkbox" checked> failed edges</label>
<button id="fit">Fit</button><span class="stat">drag = pan, wheel = zoom, click a screen for details</span></header>
<main><div id="wrap"><svg id="svg" xmlns="http://www.w3.org/2000/svg"><g id="g">{graph}</g></svg>
<div id="legend">{legend}</div></div>
<aside id="panel"><h3>Coverage</h3>{panel}</aside></main><div id="tip"></div>
<script>
const NODES={nodes_json}, FROM={from_json}, TO={to_json}, OUT={out_json}, IN={in_json};
const svg=document.getElementById('svg'), g=document.getElementById('g'), wrap=document.getElementById('wrap');
const tip=document.getElementById('tip');
let k=1,tx=0,ty=0;
function apply(){{g.setAttribute('transform',`translate(${{tx}},${{ty}}) scale(${{k}})`);}}
function fit(){{const b=g.getBBox(),W=wrap.clientWidth,H=wrap.clientHeight;
  k=Math.min(1,(W-20)/b.width,(H-20)/b.height); tx=10-b.x*k; ty=10-b.y*k; apply();}}
addEventListener('resize',fit); document.getElementById('fit').onclick=fit; setTimeout(fit,50);
wrap.addEventListener('wheel',e=>{{if(e.target.closest('#legend'))return;e.preventDefault();
  const r=wrap.getBoundingClientRect(),mx=e.clientX-r.left,my=e.clientY-r.top,f=e.deltaY<0?1.12:1/1.12,nk=Math.min(4,Math.max(.05,k*f));
  tx=mx-(mx-tx)*nk/k; ty=my-(my-ty)*nk/k; k=nk; apply();}},{{passive:false}});
let drag=null;
wrap.addEventListener('mousedown',e=>{{if(e.target.closest('#legend'))return;drag={{x:e.clientX,y:e.clientY,tx,ty}};wrap.classList.add('drag');}});
addEventListener('mousemove',e=>{{if(drag){{tx=drag.tx+e.clientX-drag.x;ty=drag.ty+e.clientY-drag.y;apply();}}
  const t=e.target.closest('[data-tip]');if(t&&!drag){{tip.style.display='block';tip.textContent=t.dataset.tip;
  tip.style.left=Math.min(innerWidth-440,e.clientX+14)+'px';tip.style.top=(e.clientY+14)+'px';}}else tip.style.display='none';}});
addEventListener('mouseup',()=>{{drag=null;wrap.classList.remove('drag');}});
svg.querySelectorAll('.node').forEach(el=>{{el.onclick=()=>{{
  const id=el.dataset.id,n=NODES[id],btn=(n.buttons||[]).filter(b=>b.text&&!b.key);
  const link=s=>`<span class="muted">${{esc(shortTitle(NODES[s]||{{}},46))}}</span>`;
  const od=[...new Set(OUT[id]||[])],ind=[...new Set(IN[id]||[])];
  document.getElementById('panel').innerHTML=`<h3>${{esc(n.screen)}}${{n.popup?' (popup)':''}}</h3>
   <div>${{esc(n.title||'')}}</div>${{n.note?`<div class="muted">${{esc(n.note)}}</div>`:''}}
   <h4>Buttons (${{btn.length}})</h4><ul>${{btn.map(b=>`<li>${{esc(String(b.text).trim())}}${{b.ina?' <span class=muted>(inactive)</span>':''}}</li>`).join('')}}</ul>
   <h4>Outgoing (${{od.length}})</h4><ul>${{od.map(o=>`<li>${{esc(o.s)}} ${{o.e?'<b style="color:#e5534b">FAILED</b>':'&rarr;'}} ${{o.e?esc(o.e):link(o.to)}}</li>`).join('')}}</ul>
   <h4>Incoming (${{ind.length}})</h4><ul>${{ind.map(i=>`<li>${{link(i.from)}}<br>&nbsp;&nbsp;${{esc(i.s)}}</li>`).join('')}}</ul>
   <h4>Visited in sessions</h4><div class="muted">${{(n.__sessions||[]).join(', ')||'-'}}</div>`;}};}});
const q=document.getElementById('q');
q.oninput=()=>{{const s=q.value.toLowerCase();svg.classList.toggle('filtering',!!s);
  svg.querySelectorAll('.node').forEach(el=>{{const n=NODES[el.dataset.id];
    const hit=!s||JSON.stringify([n.screen,n.title,n.note,(n.labels||[]),(n.buttons||[]).map(b=>b.text)]).toLowerCase().includes(s);
    el.classList.toggle('hit',hit);el.classList.toggle('dim',!hit);}});}};
document.querySelectorAll('#legend input').forEach(cb=>cb.onchange=()=>{{
  svg.querySelectorAll('.node').forEach(el=>{{if(NODES[el.dataset.id].screen===cb.dataset.cls)el.style.display=cb.checked?'':'none';}});}});
document.getElementById('diffbox').onchange=e=>svg.classList.toggle('diff',e.target.checked);
document.getElementById('errbox').onchange=e=>svg.classList.toggle('hide-err',!e.target.checked);
function esc(s){{const d=document.createElement('i');d.textContent=s==null?'':String(s);return d.innerHTML;}}
function shortTitle(n,l){{return String(n.title||'').split('\\n').map(x=>x.trim()).filter(Boolean).join(' / ').slice(0,l);}}
</script></body></html>
"""


def build(crawl: dict, base: dict | None, portmap: dict | None, names: str) -> str:
    graph, n_nodes, n_edges, n_err, new_nodes, new_edges = svg_graph(crawl, base)
    nodes = crawl["nodes"]
    visits: dict[str, list[int]] = defaultdict(list)
    out_edges: dict[str, list[dict]] = defaultdict(list)
    in_edges: dict[str, list[dict]] = defaultdict(list)
    for e in crawl["edges"]:
        out_edges[e["from"]].append({"s": step_text(e["steps"]), "to": e.get("to"), "e": e.get("error"),
                                     "session": e.get("session")})
        if e.get("to"):
            in_edges[e["to"]].append({"from": e["from"], "s": step_text(e["steps"])})
    for sid, lst in out_edges.items():
        visits[sid] = sorted({x["session"] for x in lst if x.get("session")})
    slim = {sid: {**{k: v for k, v in n.items() if k != "buttons"},
                  "buttons": [{"text": b.get("text"), "key": b.get("key"), "ina": b.get("ina")} for b in n.get("buttons", [])]}
            for sid, n in nodes.items()}
    classes = sorted({n.get("screen") or "?" for n in nodes.values()})
    legend = "".join(
        f'<label><input type="checkbox" checked data-cls="{html.escape(c)}">'
        f'<i style="background:{CLASS_COLORS.get(c, "#666")}"></i>{html.escape(c)} '
        f'<span class="muted">{sum(1 for n in nodes.values() if (n.get("screen") or "?") == c)}</span></label>'
        for c in classes)
    de = dead_ends(crawl)
    unexercised, rendered, total = coverage(portmap)
    panel = ["<h4>Dead ends (every outgoing edge failed)</h4>",
             "<ul>" + "".join(f"<li>{html.escape(a)}<br><span class='muted'>{html.escape(b)}</span></li>" for a, b in de) + "</ul>" if de else "<p>None.</p>"]
    if portmap:
        panel.append(f"<h4>Port map: spec states no story exercises ({len(unexercised)} of {total}; "
                     f"rendered {rendered}/{total})</h4><p class='muted'>" + ", ".join(html.escape(u) for u in unexercised) + "</p>")
    stats = (f"{html.escape(names)} &nbsp;|&nbsp; {n_nodes} screens, {n_edges} edges, {n_err} failed, "
             f"{len(crawl.get('sessions', []))} sessions, {crawl.get('seconds', '?')} s"
             + (f" &nbsp;|&nbsp; +{new_nodes} screens / +{new_edges} edges vs base" if base else ""))
    return (HTML.format(graph=graph, legend=legend, panel="".join(panel), stats=stats,
                        diffdisabled="" if base else "disabled",
                        nodes_json=json.dumps({**slim, **{sid: {**slim[sid], "__sessions": visits.get(sid, [])} for sid in slim}},
                                              ensure_ascii=False).replace("</", "<\\/"),
                        from_json="{}", to_json="{}",
                        out_json=json.dumps(out_edges, ensure_ascii=False).replace("</", "<\\/"),
                        in_json=json.dumps(in_edges, ensure_ascii=False).replace("</", "<\\/")))


def text_summary(crawl: dict, base: dict | None, portmap: dict | None) -> str:
    nodes, edges = crawl["nodes"], crawl["edges"]
    lines = [f"screens {len(nodes)}, edges {len(edges)}, failed edges {sum(1 for e in edges if e.get('error'))}, "
             f"sessions {len(crawl.get('sessions', []))}, {crawl.get('seconds', '?')} s"]
    if base:
        lines.append(f"vs base: +{len(set(nodes) - set(base['nodes']))} screens, "
                     f"+{len({edge_key(e) for e in edges} - {edge_key(e) for e in base['edges']})} edges")
    lines.append("dead ends:")
    lines += [f"  {a}  [{b}]" for a, b in dead_ends(crawl)]
    unexercised, rendered, total = coverage(portmap)
    if portmap:
        lines.append(f"port map: {len(unexercised)} of {total} states not exercised; rendered {rendered}")
    return "\n".join(lines)


def selftest() -> int:
    ids = ['["PinScreen", false, "Choose your PIN code", null, ["Next \\uf054"]]', '["Menu", false, "What do you want to do?", null, ["Device settings"]]',
           '["Menu", false, "Device settings", null, ["Back"]]']
    crawl = {"nodes": {ids[0]: {"screen": "PinScreen", "title": "Choose your PIN code", "buttons": [{"text": "Next"}]},
                       ids[1]: {"screen": "Menu", "title": "What do you want to do?", "buttons": [{"text": "Device settings"}]},
                       ids[2]: {"screen": "Menu", "title": "Device settings", "buttons": [{"text": "Back"}]}},
             "edges": [{"from": ids[0], "steps": [{"do": "pin", "value": "1234"}], "to": ids[1], "session": 1},
                       {"from": ids[1], "steps": [{"do": "click", "label": "Device settings"}], "to": ids[2], "session": 1},
                       {"from": ids[2], "steps": [{"do": "click", "label": "Reboot"}], "error": "[Errno 32] Broken pipe", "session": 2}],
             "boot_sids": [ids[0]], "sessions": [{"n": 1}, {"n": 2}], "seconds": 3}
    pos = layered(crawl)
    assert pos[ids[0]][0] < pos[ids[1]][0] < pos[ids[2]][0], "BFS depth must map to columns"
    assert [a for a, _ in dead_ends(crawl)] == ["Menu Device settings"], "a screen with only failed edges is a dead end"
    graph, n_nodes, n_edges, n_err, new_nodes, new_edges = svg_graph(crawl, crawl)
    assert (n_nodes, n_edges, n_err, new_nodes, new_edges) == (3, 3, 1, 0, 0)
    graph, *_ , new_nodes, new_edges = svg_graph(crawl, {"nodes": {ids[0]: crawl["nodes"][ids[0]]}, "edges": []})
    assert (new_nodes, new_edges) == (2, 3) and graph.count('class="node new') == 2, "difference marking"
    page = build(crawl, None, None, "selftest")
    assert page.count('class="node') == 3 and "<script>" in page
    print("navgraph selftest ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("crawl", nargs="?")
    ap.add_argument("--base", help="an older crawl.json: highlight what the new one adds")
    ap.add_argument("--portmap", help="port/map.json for the coverage panel")
    ap.add_argument("-o", "--output", default="navgraph.html")
    ap.add_argument("--list", action="store_true", help="text summary only")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.crawl:
        ap.error("crawl.json path required")
    crawl, base = load(args.crawl), (load(args.base) if args.base else None)
    portmap = load(args.portmap) if args.portmap else None
    if args.list:
        print(text_summary(crawl, base, portmap))
        return 0
    names = Path(args.crawl).name if not base else f"{Path(args.crawl).name} vs base {Path(args.base).name}"
    Path(args.output).write_text(build(crawl, base, portmap, names))
    print(f"wrote {args.output}: {text_summary(crawl, base, portmap).splitlines()[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
