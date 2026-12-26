"""The atlas: every screen of every story, side by side, with what was found; and the clusters.

One folder (build/visual/atlas/), opened by a browser from the disk: nothing is fetched, no
script is loaded from anywhere, and every image is reached by a path relative to the folder.
A reviewer, or a model with a viewer for images, starts at the clusters (what is different,
how often, where to look first), goes to the screens of one cluster, and from a screen to the
two originals at full size. The records (results.jsonl) and the clusters (clusters.json) are
there too for whatever reads JSON; the checkpoint (checkpoint.json) says where the work stands.

The same is printed in plain text by `tools/visual.py clusters` and `packet`: a page of the
atlas costs a picture, a cluster costs a line, and a line is read first."""

from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw


SCHEMA = "specte-visual-atlas/1"
BADGE = {"SECURITY_CRITICAL_DIFFERENCE": "P0 security", "FUNCTIONAL_DIFFERENCE": "P1 functional",
         "UNMATCHED_STATE": "P1 unmatched", "MISSING_SCREEN": "P1 missing", "INVALID_CAPTURE": "P1 invalid",
         "NONDETERMINISTIC_CAPTURE": "P1 nondeterministic", "SEMANTIC_DIFFERENCE": "P2 semantic",
         "LAYOUT_DIFFERENCE": "P2 layout", "NEEDS_REVIEW": "P2 review", "COSMETIC_DIFFERENCE": "P3 cosmetic",
         "ACCEPTED_DIVERGENCE": "accepted", "WITHIN_TOLERANCE": "within", "EXACT_MATCH": "exact"}

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Specte visual atlas</title>
<style>
:root { color-scheme: dark; }
body { margin: 0; background: #16181c; color: #d6d9de; font: 14px/1.45 system-ui, sans-serif; }
header { padding: 12px 18px; background: #1f2228; border-bottom: 1px solid #333; position: sticky; top: 0; z-index: 2; }
h1 { font-size: 17px; margin: 0 0 4px; } h2 { font-size: 15px; margin: 14px 0 6px; }
.summary { display: flex; gap: 16px; flex-wrap: wrap; font-size: 12.5px; color: #a9b0ba; }
.summary b { color: #e8ebef; }
nav { display: flex; gap: 12px; flex-wrap: wrap; align-items: center; margin-top: 8px; font-size: 12.5px; }
select, input { background: #0f1114; color: #d6d9de; border: 1px solid #3a4048; border-radius: 4px; padding: 3px 6px; font: inherit; }
button { background: #2a2f37; color: #d6d9de; border: 1px solid #3a4048; border-radius: 4px; padding: 3px 10px; cursor: pointer; }
main { display: grid; grid-template-columns: minmax(330px, 27%) 1fr; gap: 0; }
#clusters { border-right: 1px solid #333; max-height: calc(100vh - 118px); overflow: auto; }
.cluster { padding: 7px 12px; border-bottom: 1px solid #262a30; cursor: pointer; }
.cluster:hover, .cluster.sel { background: #22262d; }
.cluster .t { color: #e8ebef; } .cluster .m { color: #8d949e; font-size: 12px; }
.p0 { border-left: 3px solid #e5484d; } .p1 { border-left: 3px solid #f08c2e; } .p2 { border-left: 3px solid #e3c02a; }
.p3 { border-left: 3px solid #5b6270; } .ok { border-left: 3px solid #2f9e6e; }
#grid { padding: 10px 14px; }
.card { display: inline-block; vertical-align: top; width: 366px; margin: 0 10px 12px 0; cursor: pointer; }
.card img { width: 366px; display: block; border: 1px solid #333; border-radius: 3px; }
.card .c { font-size: 12px; color: #a9b0ba; margin-top: 2px; }
.badge { display: inline-block; border-radius: 3px; padding: 0 5px; font-size: 11px; margin-right: 4px; background: #2a2f37; }
#detail { position: fixed; inset: 0; background: rgba(10,11,13,.96); overflow: auto; padding: 16px 22px; display: none; z-index: 5; }
#detail img.big { width: 100%; max-width: 1466px; display: block; border: 1px solid #333; }
#detail pre { background: #0f1114; padding: 8px; border-radius: 4px; overflow: auto; max-height: 260px; font-size: 12px; }
.cols { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 14px; }
a { color: #7fb3ff; }
table { border-collapse: collapse; font-size: 12.5px; } td, th { padding: 2px 10px 2px 0; text-align: left; vertical-align: top; }
</style></head><body>
<header>
<h1>Specte visual atlas: the legacy's oracle against the port, screen by screen</h1>
<div class="summary" id="summary"></div>
<nav>
  <label>class <select id="f-class"></select></label>
  <label>measure <select id="f-measure"></select></label>
  <label>screen <select id="f-template"></select></label>
  <label>story <select id="f-story"></select></label>
  <label>text <input id="f-text" size="18" placeholder="reason, word, id"></label>
  <label><input type="checkbox" id="f-diff" checked> differences and findings only</label>
  <button id="clear">clear</button>
  <span id="count"></span>
  <span style="margin-left:auto"><a href="results.jsonl">results.jsonl</a> <a href="clusters.json">clusters.json</a> <a href="checkpoint.json">checkpoint.json</a></span>
</nav>
</header>
<main>
<div id="clusters"></div>
<div id="grid"></div>
</main>
<div id="detail" onclick="if(event.target===this)this.style.display='none'"><div id="detail-body"></div></div>
<script id="data" type="application/json">__DATA__</script>
<script>
const DATA = JSON.parse(document.getElementById('data').textContent);
const R = DATA.records, C = DATA.clusters;
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const memberKey = r => [r.story, r.step, r.phase, r.k || 0].join('/');
const clusterOf = {}; C.forEach(c => c.members.forEach(m => (clusterOf[memberKey(m)] = clusterOf[memberKey(m)] || []).push(c)));
const byKey = {}; R.forEach(r => byKey[memberKey(r)] = r);

$('summary').innerHTML = `<span><b>${DATA.summary.screens}</b> screens of <b>${DATA.summary.stories}</b> stories</span>`
  + Object.entries(DATA.summary.classes).sort().map(([k, v]) => `<span><b>${v}</b> ${k}</span>`).join('')
  + `<span><b>${C.length}</b> clusters (${['P0','P1','P2','P3'].map(p => p + ' ' + (DATA.summary.clusters_by_priority[p] || 0)).join(', ')})</span>`
  + `<span>${esc(DATA.a)} vs ${esc(DATA.b)} under ${esc(DATA.policy)} (${esc(DATA.kind)})</span>`;

function fill(id, values, all) { const s = $(id); s.innerHTML = `<option value="">${all}</option>` + values.map(v => `<option>${esc(v)}</option>`).join(''); }
fill('f-class', [...new Set(R.map(r => r.class))], 'all classes');
fill('f-measure', [...new Set(R.flatMap(r => (r.findings || []).map(f => f.measure)))], 'all measures');
fill('f-template', [...new Set(R.map(r => r.template).filter(Boolean))].sort(), 'all screens');
fill('f-story', [...new Set(R.map(r => r.story))].sort(), 'all stories');

let selected = null;
function renderClusters() {
  $('clusters').innerHTML = C.map((c, i) => `<div class="cluster ${c.priority >= 4 ? 'ok' : 'p' + c.priority} ${selected === i ? 'sel' : ''}" data-i="${i}">
    <div class="t">${esc(c.title)}</div>
    <div class="m">${c.screens} screens in ${c.stories.length} stories; ${esc(c.status)}${c.accepted ? ' (' + esc(c.accepted.id) + ')' : ''}${c.known && c.known.length ? '; recorded: ' + esc(c.known.slice(0, 2).map(k => k.id).join(', ')) : ''}${c.related && c.related.length ? '; related: ' + esc(c.related.slice(0, 2).map(k => k.id).join(', ')) : ''}</div>
    <div class="m">${esc((c.details || [])[0] || '')}</div></div>`).join('');
  [...document.querySelectorAll('.cluster')].forEach(el => el.onclick = () => { selected = selected === +el.dataset.i ? null : +el.dataset.i; renderClusters(); renderGrid(); });
}

function passes(r) {
  const sel = selected === null ? null : C[selected];
  if (sel && !(clusterOf[memberKey(r)] || []).includes(sel)) return false;
  if ($('f-diff').checked && r.class === 'EXACT_MATCH') return false;
  if ($('f-diff').checked && r.class === 'WITHIN_TOLERANCE' && !(r.findings || []).length) return false;
  if ($('f-class').value && r.class !== $('f-class').value) return false;
  if ($('f-measure').value && !(r.findings || []).some(f => f.measure === $('f-measure').value)) return false;
  if ($('f-template').value && r.template !== $('f-template').value) return false;
  if ($('f-story').value && r.story !== $('f-story').value) return false;
  const t = $('f-text').value.toLowerCase();
  if (t && !JSON.stringify([r.reasons, r.findings, r.story, r.title, r.template]).toLowerCase().includes(t)) return false;
  return true;
}

function renderGrid() {
  const rows = R.filter(passes);
  $('count').textContent = rows.length + ' screens';
  $('grid').innerHTML = rows.slice(0, 400).map(r => `<div class="card" data-k="${memberKey(r)}">
    <img loading="lazy" src="../${esc(r.triplet)}" alt="">
    <div class="c"><span class="badge">${esc(BADGE[r.class] || r.class)}</span><b>${esc(r.story)}</b> step ${r.step} ${r.phase}${r.phase === 'host' ? ' ' + r.k : ''} &middot; ${esc(r.template)}</div>
    <div class="c">${esc((r.reasons || [])[0] || '')}</div></div>`).join('')
    + (rows.length > 400 ? `<p>${rows.length - 400} more: narrow the filter.</p>` : '');
  [...document.querySelectorAll('.card')].forEach(el => el.onclick = () => openDetail(el.dataset.k));
}

function snap(s) { return s ? `<pre>${esc(JSON.stringify({title: s.title, note: s.note, message: s.message, labels: s.labels, buttons: (s.buttons || []).map(b => b.text)}, null, 1))}</pre>` : '<i>no snapshot on this side</i>'; }

function openDetail(k) {
  const r = byKey[k]; if (!r) return;
  const img = (s) => s && s.image ? `<div>A/B original: <a href="../captures/${esc(s.side.replace('@', '/'))}/${esc(r.story)}/${esc(s.image.png)}">${esc(s.image.png)}</a></div>` : '';
  $('detail-body').innerHTML = `<h2>${esc(r.story)} &middot; step ${r.step} &middot; ${r.phase}${r.phase === 'host' ? ' ' + r.k : ''} &middot; <span class="badge">${esc(r.class)}</span> ${esc(r.template || '')}</h2>
    <div>${esc(r.title)} &middot; action <code>${esc(r.action)} ${esc(r.arg)}</code></div>
    <div class="cols"><div><b>${esc(r.a.side)}</b>${img(r.a)}${snap(r.a.snapshot)}</div>
    <div><b>${esc(r.b.side)}</b>${img(r.b)}${snap(r.b.snapshot)}</div>
    <div><b>reasons</b><ul>${(r.reasons || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul>
    <b>findings</b><ul>${(r.findings || []).map(f => `<li>[${esc(f.measure)}${f.code !== f.measure ? ' ' + esc(f.code) : ''}] ${esc(f.detail)}</li>`).join('')}</ul>
    ${r.host_response ? `<b>host response</b> same: ${r.host_response.same}<pre>${esc(r.host_response.a)}</pre><pre>${esc(r.host_response.b)}</pre>` : ''}</div></div>
    <img class="big" src="../${esc(r.triplet)}" alt="">
    <table><tr><th></th><th>a</th><th>b</th></tr>
    <tr><td>image</td><td>${r.a.image ? `${r.a.image.colors} colours, sha ${esc((r.a.image.sha256_file || '').slice(0, 12))}` : 'none'}</td><td>${r.b.image ? `${r.b.image.colors} colours, sha ${esc((r.b.image.sha256_file || '').slice(0, 12))}` : 'none'}</td></tr>
    <tr><td>legibility</td><td>${esc(JSON.stringify(r.legibility && r.legibility.a))}</td><td>${esc(JSON.stringify(r.legibility && r.legibility.b))}</td></tr></table>
    <h2>measures</h2><pre>${esc(JSON.stringify({pixel: r.pixel, layout: r.layout && {a: r.layout.a, b: r.layout.b, counts: r.layout.counts}, color: r.color, qr: r.qr, repeat: r.repeat, left_out: r.left_out, semantic: r.semantic, field_diff: r.field_diff, expect_ok: r.expect_ok}, null, 1))}</pre>
    <p>Clusters: ${(clusterOf[k] || []).map(c => esc(c.title)).join(' | ') || 'none'}</p>`;
  $('detail').style.display = 'block'; $('detail').scrollTop = 0;
}
['f-class', 'f-measure', 'f-template', 'f-story', 'f-diff'].forEach(id => $(id).onchange = renderGrid);
$('f-text').oninput = renderGrid;
$('clear').onclick = () => { ['f-class', 'f-measure', 'f-template', 'f-story', 'f-text'].forEach(id => $(id).value = ''); $('f-diff').checked = true; selected = null; renderClusters(); renderGrid(); };
document.addEventListener('keydown', e => { if (e.key === 'Escape') $('detail').style.display = 'none'; });
renderClusters(); renderGrid();
</script></body></html>
"""


def contact_sheet(atlas: Path, out: Path, records: list[dict], story: str) -> Path | None:
    """One image with every screen of one story at rest, in order: the story at a glance
    (written under the atlas folder, where the page reaches it)."""
    stable = [r for r in records if r["story"] == story and r["phase"] == "stable" and r.get("triplet")]
    if not stable:
        return None
    tiles = []
    for r in stable:
        with Image.open(out / r["triplet"]) as im:
            tiles.append((f"{r['step']}", im.convert("RGB").copy()))
    if not tiles:
        return None
    w, h = int(tiles[0][1].width * 0.25), int(tiles[0][1].height * 0.25)
    columns = 3
    rows = (len(tiles) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * w, rows * h), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    for k, (label, im) in enumerate(tiles):
        x, y = (k % columns) * w, (k // columns) * h
        sheet.paste(im.resize((w, h), Image.LANCZOS), (x, y))
        draw.rectangle([x, y, x + 26, y + 13], fill=(0, 0, 0))
        draw.text((x + 3, y), label, fill=(255, 230, 0))
    path = atlas / "sheets" / f"{story}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)
    return path


def build(out: Path, records: list[dict], clusters: list[dict], summary: dict, a: str, b: str, policy: str,
          kind: str, log=print) -> Path:
    atlas = out / "atlas"
    atlas.mkdir(parents=True, exist_ok=True)
    began = time.time()
    (atlas / "results.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
    (atlas / "clusters.json").write_text(json.dumps(clusters, ensure_ascii=False, indent=1))
    (atlas / "p0-clusters.json").write_text(json.dumps([c for c in clusters if c["priority"] == 0],
                                                       ensure_ascii=False, indent=1) + "\n")
    sheets = {}
    for story in sorted({r["story"] for r in records}):
        path = contact_sheet(atlas, out, records, story)
        if path:
            sheets[story] = str(path.relative_to(atlas))
    for r in records:
        r["sheet"] = sheets.get(r["story"])
    data = json.dumps({"records": records, "clusters": clusters, "summary": summary, "a": a, "b": b,
                       "policy": policy, "kind": kind}, ensure_ascii=False).replace("</", "<\\/")
    (atlas / "index.html").write_text(PAGE.replace("__DATA__", data))
    captured = Counter()
    errors = Counter()
    for manifest in (out / "captures").glob("*/*/*/manifest.json"):
        try:
            m = json.loads(manifest.read_text())
        except ValueError:
            continue
        captured[f"{m.get('executor')}@{m.get('run')}"] += 1
        errors[f"{m.get('executor')}@{m.get('run')}"] += bool(m.get("error"))
    checkpoint = {"schema": SCHEMA, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                  "capture": {k: {"stories": v, "errors": errors.get(k, 0)} for k, v in sorted(captured.items())},
                  "compare": {"a": a, "b": b, "kind": kind, "policy": policy, "screens": summary["screens"],
                              "stories": summary["stories"], "classes": summary["classes"]},
                  "clusters": {"total": len(clusters), "by_priority": summary["clusters_by_priority"],
                               "by_status": summary["clusters_by_status"],
                               "open": [{"id": c["id"], "priority": c["priority"], "title": c["title"],
                                         "screens": c["screens"], "status": c["status"]} for c in clusters
                                        if c["status"] != "accepted"][:200]},
                  "next": "read the clusters top down (P0 first); for each, open its example in the atlas, "
                          "decide: a defect to file (new), a known one (cite the record), or an accepted "
                          "divergence (a decision with its reference in accepted-divergences.json)"}
    (atlas / "checkpoint.json").write_text(json.dumps(checkpoint, ensure_ascii=False, indent=1))
    log(f"visual: atlas of {len(records)} screens and {len(clusters)} clusters in {time.time() - began:.0f}s: {atlas / 'index.html'}")
    return atlas


def text_summary(clusters: list[dict], summary: dict, limit: int = 40) -> str:
    """The clusters as lines: what a reader reads first."""
    lines = [f"{summary['screens']} screens of {summary['stories']} stories; "
             + ", ".join(f"{n} {k}" for k, n in sorted(summary["classes"].items(), key=lambda kv: -kv[1]))
             + f"; {len(clusters)} clusters: "
             + ", ".join(f"{p} {n}" for p, n in sorted(summary["clusters_by_priority"].items()))
             + " (" + ", ".join(f"{n} {k}" for k, n in sorted(summary["clusters_by_status"].items())) + ")"]
    for c in clusters[:limit]:
        known = "; ".join(f"{m['where']}: {m['id']}" for m in (c.get("known") or [])[:2])
        if c.get("related"):
            known += ("; " if known else "") + "related: " + ", ".join(m["id"] for m in c["related"][:3])
        lines.append(f"  P{c['priority']} {c['screens']:4d} scr {len(c['stories']):3d} st  {c['title']}"
                     f"  [{c['status']}{'; ' + known if known else ''}]"
                     f"  e.g. {c['example']['story']} step {c['example']['step']} {c['example']['phase']}")
    if len(clusters) > limit:
        lines.append(f"  … {len(clusters) - limit} more (raise the limit or filter by measure)")
    return "\n".join(lines)


def packet_image(records: list[dict], path: Path, out: Path, sides: tuple[str, str] = ("legacy", "port"),
                 title: str = "") -> Path | None:
    """One image for a cluster or a story: for each screen, the legacy's and the port's crop
    of where the elements were not the same, and the class. Written to `path`; None when no
    screen of the list has a triplet."""
    from visual.metrics import PANEL

    w, h = PANEL
    header, gap = 18, 6
    rows, width = [], 0
    for r in records:
        if not r.get("triplet") or not (out / r["triplet"]).is_file():
            continue
        triplet = Image.open(out / r["triplet"]).convert("RGB")
        boxes = [side["bbox"] for it in (r.get("layout") or {}).get("items", []) if it.get("status") != "same"
                 for side in (it.get("a"), it.get("b")) if side]
        if boxes:
            x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
            x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
            box = (max(0, x0 - 30), max(0, y0 - 30), min(w, x1 + 30), min(h, y1 + 30))
        else:
            box = (0, 0, w, h)
        crop_a = triplet.crop((box[0], header + box[1], box[2], header + box[3]))
        crop_b = triplet.crop((w + gap + box[0], header + box[1], w + gap + box[2], header + box[3]))
        scale = min(2.0, 420.0 / max(crop_a.width, 1), 300.0 / max(crop_a.height, 1))
        size = (max(1, int(crop_a.width * scale)), max(1, int(crop_a.height * scale)))
        rows.append((r, crop_a.resize(size, Image.LANCZOS), crop_b.resize(size, Image.LANCZOS)))
        width = max(width, 2 * size[0] + gap)
    if not rows:
        return None
    canvas = Image.new("RGB", (width + 16, sum(im.height + 40 for _, im, _ in rows) + (24 if title else 0) + 8),
                       (24, 24, 24))
    draw = ImageDraw.Draw(canvas)
    y = 0
    if title:
        draw.text((8, 6), title[:150], fill=(255, 230, 120))
        y = 24
    for r, a, b in rows:
        head = f"{r['story']} step {r['step']} {r['phase']}  {r['template']}  {r['class']}"
        draw.text((8, y + 2), head, fill=(230, 230, 230))
        draw.text((8, y + 14), (r.get("reasons") or [""])[0][:160], fill=(190, 190, 190))
        draw.text((8, y + 26), sides[0], fill=(120, 200, 255))
        draw.text((8 + a.width + gap, y + 26), sides[1], fill=(120, 200, 255))
        canvas.paste(a, (8, y + 38))
        canvas.paste(b, (8 + a.width + gap, y + 38))
        y += a.height + 40
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path)
    return path
