"""The scorecard of a run: what a parity session pays and what it gets, in one small file.

The same function reads a run before and a run after a change of the tooling, so the two are
comparable. Every number says where it comes from; none is typed by hand.

- time: the wall seconds of the capture (the log of its shards), of the compare and of the
  atlas, and what a second compare costs when nothing changed (its cache).
- inspection: the clusters by priority, the screens a reader must open to see the clusters
  of priority 0 and 2, and the root causes behind them.
- context: the bytes a reader reads for one cluster of priority 0 (its packet) and for one
  cause (its reproduction package).
- classifier: the self-check (defects put into captures on purpose), the calibration on
  the clusters of priority 0.
- exploration: the states of the spec, those the stories reach (the port map says), and
  those found anew.
- parity: the discrepancies whose cause is located, and those fixed.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "build" / "visual"
SCHEMA = "specte-visual-scorecard/1"
SECURITY = ("SECURITY_CRITICAL_DIFFERENCE",)
FUNCTIONAL = ("INVALID_CAPTURE", "FUNCTIONAL_DIFFERENCE", "MISSING_SCREEN", "UNMATCHED_STATE")
NONDET = ("NONDETERMINISTIC_CAPTURE",)
SEMANTIC = ("SEMANTIC_DIFFERENCE", "NEEDS_REVIEW")
COSMETIC = ("LAYOUT_DIFFERENCE", "COSMETIC_DIFFERENCE")
SAME = ("EXACT_MATCH", "WITHIN_TOLERANCE", "ACCEPTED_DIVERGENCE")


def _j(path: Path):
    return json.loads(path.read_text()) if path.is_file() else None


def _lines(path: Path) -> list[str]:
    return path.read_text().replace("\r", "\n").splitlines() if path.is_file() else []


def sides_of(results: Path) -> tuple[str, str]:
    stem = results.name[len("results-"):-len(".jsonl")]
    parts = stem.split("-", 2)
    return (re.sub(r"_(?=[^_]*$)", "@", parts[1]), re.sub(r"_(?=[^_]*$)", "@", parts[2]))


def revisions(build: Path, a: str, b: str) -> dict:
    """The commit of each implementation, read from one manifest of each side."""
    from visual.compare import manifest_path

    out = {}
    for side in (a, b):
        executor, run = side.split("@", 1)
        one = sorted((build / "captures" / executor / run).glob("*/manifest.json"))
        if one:
            m = _j(one[0])
            out[executor] = {"revision": (m.get("provenance") or {}).get("revision", "")[:12],
                             "binary": ((m.get("provenance") or {}).get("binary") or {}).get("sha256", "")[:12],
                             "capture_interface": m.get("capture_interface")}
    return out


def time_of(build: Path, results: Path) -> dict:
    out = {}
    logs = sorted(build.glob("capture*.log"), key=lambda q: q.stat().st_mtime) if build.is_dir() else []
    cap = next((l for q in reversed(logs) for l in _lines(q) if "story-runs in" in l), "")
    m = re.search(r"captured (\d+) story-runs in (\d+) s", cap)
    if m:
        out["capture_wall_s"] = int(m.group(2))
        out["capture_runs"] = int(m.group(1))
    side = _j(build / "runs" / f"{results.name[:-6]}.json")
    if side:
        out.update({"compare_s": side.get("seconds"), "compare_cached": side.get("cached"), "compare_computed": side.get("computed")})
        if side.get("seconds") and not side.get("computed"):
            out["incremental_s"] = side["seconds"]
    else:
        cmp_ = next((l for l in _lines(build / "compare-all.log") if "compared" in l), "")
        m = re.search(r"in (\d+) ?s", cmp_)
        if m:
            out["compare_s"] = int(m.group(1))
    atl = _j(build / "atlas" / "checkpoint.json")
    if atl:
        out["atlas_generated_at"] = atl.get("generated_at")
    return out


def inspection_of(build: Path, clusters: list[dict]) -> dict:
    def screens(cs):
        return {(x["story"], x["step"], x["phase"], x["k"]) for c in cs for x in c["members"]}

    p0 = [c for c in clusters if c["priority"] == 0]
    p2 = [c for c in clusters if c["priority"] == 2]
    doc = _j(build / "causes.json")
    every = (doc.get("causes") if isinstance(doc, dict) else None) or (list(doc.values()) if isinstance(doc, dict) and doc else doc) or []
    causes = [c for c in every if isinstance(c, dict) and c.get("triage") in ("fix", "review")]
    return {"clusters": len(clusters),
            "clusters_by_priority": dict(sorted(Counter(c["priority"] for c in clusters).items())),
            "clusters_by_status": dict(sorted(Counter(c["status"] for c in clusters).items())),
            "clusters_to_read_p0_p2": len(p0) + len(p2), "screens_p0": len(screens(p0)),
            "causes": len(causes) if doc else None, "roots": ((doc or {}).get("summary") or {}).get("roots") if isinstance(doc, dict) else None,
            "causes_p0_p1": sum(1 for c in causes if c.get("priority", 3) <= 1) if doc else None,
            "causes_p0_p2": sum(1 for c in causes if c.get("priority", 3) <= 2) if doc else None}


def context_of(build: Path, clusters: list[dict], tool: Path) -> dict:
    p0 = [c for c in clusters if c["priority"] == 0]
    sizes = []
    for c in p0:
        r = subprocess.run([sys.executable, str(tool), "packet", c["id"], "--each", "3"], capture_output=True, text=True)
        sizes.append(len(r.stdout.encode()))
    repro = [p for p in (build / "repro").glob("*.json")] if (build / "repro").is_dir() else []
    rs = [p.stat().st_size + sum(q.stat().st_size for q in p.with_suffix("").glob("*.png")) for p in repro]
    return {"packet_bytes_p0_total": sum(sizes), "packet_bytes_p0_mean": (sum(sizes) // len(sizes)) if sizes else None,
            "repro_packages": len(repro), "repro_bytes_mean": (sum(rs) // len(rs)) if rs else None}


def classifier_of(build: Path) -> dict:
    sc = _j(build / "self-check.json") or {}
    cal = _j(build / "calibration.json") if build.is_dir() else None
    out = {"self_check": {k: sc.get(k) for k in ("mutations", "passed", "failed", "skipped", "seconds") if k in sc}}
    if cal:
        out["calibration"] = {"expected": cal["passed"] + cal["failed"] + cal["skipped"], "checked": cal["passed"] + cal["failed"],
                              "agree": cal["passed"], "skipped": cal["skipped"], "by_category": cal.get("by_category")}
    elif _j(ROOT / "tools" / "visual" / "calibration.json"):
        out["calibration"] = {"expected": len(_j(ROOT / "tools" / "visual" / "calibration.json")["cases"]), "checked": 0, "agree": 0}
    return out


def exploration_of() -> dict:
    pm = _j(ROOT / "port" / "map.json")
    states = (pm or {}).get("states") or {}
    return {"states_in_spec": len(states), "states_exercised_by_stories": sum(1 for v in states.values() if v.get("exercised_by"))}


def main_results(build: Path = BUILD) -> Path:
    """The comparison of the two implementations that the run names; not a comparison of the
    self-check, nor a partial one."""
    files = sorted(build.glob("results-legacy_vs_port-legacy_sim_*.jsonl"))
    files = [f for f in files if "mut-" not in f.name and not f.name.endswith("-partial.jsonl")]
    return (files or [None])[-1]


def scorecard(build: Path = BUILD, results: Path | None = None, tool: Path | None = None) -> dict:
    from visual.compare import load_results

    results = results or main_results(build)
    clusters = _j(build / "atlas" / "clusters.json") or []
    records = load_results(results)
    a, b = sides_of(results)
    classes = Counter(r["class"] for r in records)
    card = {"schema": SCHEMA, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "results": results.name,
            "screens": len(records), "stories": len({r["story"] for r in records}),
            "revisions": revisions(build, a, b),
            "classes": {k: classes[k] for k in sorted(classes)},
            "metrics": {"security": sum(classes[k] for k in SECURITY), "functional": sum(classes[k] for k in FUNCTIONAL),
                        "nondeterministic": sum(classes[k] for k in NONDET), "semantic": sum(classes[k] for k in SEMANTIC),
                        "cosmetic": sum(classes[k] for k in COSMETIC), "same": sum(classes[k] for k in SAME)},
            "screens_to_inspect": sum(classes[k] for k in SECURITY + SEMANTIC + FUNCTIONAL),
            "time": time_of(build, results), "inspection": inspection_of(build, clusters),
            "context": context_of(build, clusters, tool or (ROOT / "tools" / "visual.py")),
            "classifier": classifier_of(build), "exploration": exploration_of()}
    return card


def table(card: dict) -> str:
    def row(name, value):
        return f"  {name:<34} {value}"

    t, ins, ctx, cls, exp = card["time"], card["inspection"], card["context"], card["classifier"], card["exploration"]
    m = card["metrics"]
    return "\n".join([
        f"scorecard of {card['results']} ({card['screens']} screens of {card['stories']} stories)",
        row("legacy / port revision", f"{card['revisions'].get('legacy_sim', {}).get('revision')} / "
                                      f"{card['revisions'].get('rust_renderer', {}).get('revision')}"),
        row("security / semantic / functional", f"{m['security']} / {m['semantic']} / {m['functional']}"),
        row("cosmetic / nondeterministic / same", f"{m['cosmetic']} / {m['nondeterministic']} / {m['same']}"),
        row("capture wall s", t.get("capture_wall_s")), row("compare s (full)", t.get("compare_s")),
        row("compare s (incremental)", t.get("incremental_s", "n/a: no cache")),
        row("compare cached / computed", f"{t.get('compare_cached', 'n/a')} / {t.get('compare_computed', 'n/a')}"),
        row("clusters (p0/p2/p3)", f"{ins['clusters']} ({ins['clusters_by_priority'].get(0, 0)}/{ins['clusters_by_priority'].get(2, 0)}/"
                                   f"{ins['clusters_by_priority'].get(3, 0)})"),
        row("root causes (to fix or review)", f"{ins['causes']} ({ins.get('roots')} roots)" if ins.get("causes") is not None else "n/a: clusters only"),
        row("causes of priority 0+1", ins.get("causes_p0_p1") if ins.get("causes") is not None else "n/a"),
        row("clusters to read, p0+p2", ins["clusters_to_read_p0_p2"]),
        row("screens to inspect (security/semantic)", f"{card['screens_to_inspect']} ({ins['screens_p0']} of priority 0)"),
        row("packet bytes, p0 total / mean", f"{ctx['packet_bytes_p0_total']} / {ctx['packet_bytes_p0_mean']}"),
        row("repro packages / mean bytes", f"{ctx['repro_packages']} / {ctx['repro_bytes_mean']}"),
        row("self-check passed/failed/skipped", "/".join(str(cls["self_check"].get(k, "n/a")) for k in ("passed", "failed", "skipped"))),
        row("calibration (agree/checked)", f"{cls['calibration']['agree']}/{cls['calibration']['checked']} of {cls['calibration']['expected']} cases "
                                           f"({cls['calibration']['skipped']} skipped)" if isinstance(cls.get("calibration"), dict) else "n/a: none"),
        row("spec states / reached by stories", f"{exp['states_in_spec']} / {exp['states_exercised_by_stories']}"),
        row("states found anew", card.get("exploration", {}).get("states_new", "n/a: no exploration")),
    ])
