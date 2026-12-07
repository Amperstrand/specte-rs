"""The migration map: what of the old repo exists in the new repo, and in which state.

Generated, never hand-written. Two kinds of input:

- the harness: every unit an axis config discovers, with the verdicts the ledger
  recorded for it (which gates ran, under which label);
- one annotations file, the only hand-written input: where something lives in the new
  repo, and what a person knows that the ledger cannot.

    rw map --spec map.toml          # regenerate the JSON, print the table
    rw map --check                  # exit 1 when the map contradicts the two repos
    rw map --list stuck             # one status in detail
    rw map --list not-started       # (not-started is listed only on request, or with --all)

A person can declare `done`, `stubbed`, `skipped` and `blocked`. `generated`, `stuck`
and `not-started` are what the ledger says and cannot be declared.
"""

from __future__ import annotations

import json
import os
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

STATUSES = ("done", "generated", "stubbed", "stuck", "blocked", "skipped", "not-started")
DECLARABLE = ("done", "stubbed", "skipped", "blocked")
NEEDS_TARGET = ("done", "stubbed")
MEANING = {
    "done": "in the new repo, and verified there",
    "generated": "passed every gate of its axis in the harness; not in the new repo",
    "stubbed": "a placeholder is in the new repo",
    "stuck": "attempted; the gates still fail",
    "blocked": "needs a decision or a person before anything can happen",
    "skipped": "not going to be migrated; the note says why",
    "not-started": "nothing done yet",
}
KINDS = {"python-rust": "module", "pytest-robot": "test-file"}


@dataclass
class Axis:
    name: str
    config: str
    description: str = ""


@dataclass
class MapSpec:
    path: Path
    source_repo: str
    source_root: Path
    target_repo: str
    target_root: Path
    annotations: Path | None = None
    out: Path | None = None
    axes: list[Axis] = field(default_factory=list)

    @property
    def dir(self) -> Path:
        return self.path.resolve().parent


def load_map_spec(path: Path | str) -> MapSpec:
    path = Path(path)
    with open(path, "rb") as f:
        data = tomllib.load(f)
    base = path.resolve().parent
    known = {"source_repo", "source_root", "target_repo", "target_root", "annotations", "out", "axis", "axes"}
    extra = sorted(set(data) - known)
    if extra:
        raise SystemExit(f"{path}: unknown key(s) {extra}")
    spec = MapSpec(
        path=path,
        source_repo=data.get("source_repo", ""),
        source_root=_path(base, data["source_root"]),
        target_repo=data.get("target_repo", ""),
        target_root=_path(base, data["target_root"]),
        annotations=_path(base, data["annotations"]) if data.get("annotations") else None,
        out=_path(base, data["out"]) if data.get("out") else None,
    )
    for ax in data.get("axis", []) + data.get("axes", []):
        bad = sorted(set(ax) - {"name", "config", "description"})
        if bad:
            raise SystemExit(f"{path}: unknown key(s) {bad} in an [[axis]]")
        spec.axes.append(Axis(ax["name"], ax["config"], ax.get("description", "")))
    if not spec.axes:
        raise SystemExit(f"{path}: no [[axis]]")
    names = [a.name for a in spec.axes]
    if len(set(names)) != len(names):
        raise SystemExit(f"{path}: duplicate axis name")
    return spec


def _path(base: Path, p: str) -> Path:
    q = Path(p)
    return q if q.is_absolute() else base / q


def load_annotations(path: Path | None) -> list[dict]:
    """The one hand-written input. Unknown keys and undeclarable statuses are refused."""
    if path is None:
        return []
    with open(path, "rb") as f:
        data = tomllib.load(f)
    if set(data) - {"entry", "entries"}:
        raise SystemExit(f"{path}: only [[entry]] tables are allowed")
    out = []
    for e in data.get("entry", []) + data.get("entries", []):
        bad = sorted(set(e) - {"legacy", "axis", "status", "target", "note", "kind", "label"})
        if bad:
            raise SystemExit(f"{path}: unknown key(s) {bad} in an [[entry]]: {e.get('legacy')}")
        if "legacy" not in e:
            raise SystemExit(f"{path}: an [[entry]] has no `legacy`: {e}")
        if "status" in e and e["status"] not in DECLARABLE:
            raise SystemExit(f"{path}: '{e['legacy']}' declares '{e['status']}'; a person can declare "
                             f"{DECLARABLE}, the rest is what the ledger says")
        out.append(e)
    return out


# --------------------------------------------------------------------------- #
# Evidence
# --------------------------------------------------------------------------- #

def _git_head(root: Path) -> str:
    try:
        return subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=20).stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _port_map(spec: MapSpec) -> dict:
    """The companion map of the new repo (port/map.json): spec row -> Rust module -> stories."""
    try:
        return json.loads((spec.target_root / "port" / "map.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _evidence(events: list[dict], unit_id: str) -> dict:
    """What the ledger says about one unit: every verdict in order, with the gates that ran."""
    history = []
    for v in events:
        if v.get("kind") != "verdict" or v.get("unit") != unit_id:
            continue
        label, n = v.get("label"), v.get("attempt", 0)
        rows = [e for e in events if e.get("kind") == "gate" and e.get("unit") == unit_id
                and e.get("label") == label and e.get("attempt") == n]
        failing = next(({"gate": e["gate"], "summary": e.get("summary", ""),
                         "violations": [x[:300] for x in e.get("violations", [])[:3]]}
                        for e in rows if not e.get("ok")), None)
        history.append({"label": label, "verdict": v.get("verdict"), "attempts": n + 1,
                        "gates": sorted({e["gate"] for e in rows}), "failing": failing,
                        "reason": v.get("reason")})
    return {"last": history[-1] if history else None,
            "best_done": next((h for h in history if h["verdict"] == "done"), None),
            "history": history}


def _tests(contract) -> int:
    from .migration import count_tests
    try:
        return int(count_tests(contract) or 0)
    except Exception:  # noqa: BLE001 - a contract without tests is not a reason to fail the map
        return 0


# --------------------------------------------------------------------------- #
# Build
# --------------------------------------------------------------------------- #

def build_map(spec: MapSpec) -> dict:
    from .config import load_config
    from .ledger import Ledger
    from .pipeline import discover

    notes = load_annotations(spec.annotations)
    port = _port_map(spec)
    entries: list[dict] = []
    claimed: set[int] = set()

    for axis in spec.axes:
        cfg = load_config(spec.dir / axis.config)
        state = cfg.resolved_state_dir()
        # events() is a lazy reader: materialize it once, every unit reads the same list
        events = list(Ledger(state / "ledger.jsonl").events()) if (state / "ledger.jsonl").exists() else []
        units, skipped = discover(cfg)
        kind = KINDS.get(cfg.migration, "unit")
        for rel, reason in skipped:
            entries.append(_entry(spec, axis.name, kind, rel, None, {"discovery": reason}, events, None, port))
        for u in units:
            e = _entry(spec, axis.name, kind, u.rel, u, {}, events, state, port)
            for i, n in enumerate(notes):
                if i not in claimed and n.get("axis") == axis.name and n["legacy"] == u.rel:
                    _apply_note(e, n)
                    _finish(e, spec, state, u, port)  # target and artifact follow the declared status
                    claimed.add(i)
            entries.append(e)

    # notes that name no discovered unit are entries of their own: features, flows, a
    # single test, anything a person wants to see on the map.
    for i, n in enumerate(notes):
        if i in claimed:
            continue
        if n.get("axis") and n["axis"] in {a.name for a in spec.axes}:
            raise SystemExit(f"annotation '{n['legacy']}' names axis '{n['axis']}' but no unit of "
                             f"that axis has that path")
        rel, _, symbol = n["legacy"].partition("::")
        e = _entry(spec, n.get("axis", "notes"), n.get("kind", "feature"), rel, None, {}, [], None, port)
        e["legacy"]["symbol"] = symbol or None
        _apply_note(e, n)
        _finish(e, spec, None, None, port)
        entries.append(e)

    entries.sort(key=lambda e: (e["axis"], e["legacy"]["path"], e["legacy"].get("symbol") or ""))
    by_status = {s: 0 for s in STATUSES}
    by_axis: dict[str, dict] = {}
    for e in entries:
        by_status[e["status"]] += 1
        a = by_axis.setdefault(e["axis"], {"entries": 0, "tests": 0, "by_status": {s: 0 for s in STATUSES}})
        a["entries"] += 1
        a["tests"] += e["legacy"].get("tests") or 0
        a["by_status"][e["status"]] += 1
    return {
        "schema_version": 1,
        "source": {"repo": spec.source_repo, "root": str(spec.source_root), "commit": _git_head(spec.source_root)},
        "target": {"repo": spec.target_repo, "root": str(spec.target_root), "commit": _git_head(spec.target_root)},
        "axes": {a.name: a.description for a in spec.axes} | {"notes": "declared by a person, not discovered by the harness"},
        "statuses": MEANING,
        "summary": {"entries": len(entries), "by_status": by_status, "by_axis": by_axis},
        "entries": entries,
    }


def _entry(spec: MapSpec, axis: str, kind: str, rel: str, unit, extra: dict, events: list[dict],
           state: Path | None, port: dict) -> dict:
    ev = _evidence(events, unit.id) if unit is not None else {"last": None, "best_done": None, "history": []}
    last = ev["last"]
    if unit is None or last is None:
        status, source = "not-started", "discovery"
    elif last["verdict"] == "done":
        status, source = "generated", "ledger"
    else:
        status, source = "stuck", "ledger"
    legacy = {"path": rel, "exists": (spec.source_root / rel).exists(), **extra}
    if unit is not None:
        legacy["tests"] = _tests(unit.contract)
        legacy["difficulty"] = unit.difficulty
        if unit.reasons:
            legacy["reasons"] = list(unit.reasons)
    target = {"path": unit.out_rel, "origin": "harness"} if unit is not None else {"path": None, "origin": None}
    e = {
        "id": f"{axis}:{rel}",
        "axis": axis,
        "kind": kind,
        "legacy": legacy,
        "status": status,
        "status_source": source,
        "target": target,
        "artifact": None,
        "evidence": ev,
        "notes": [],
    }
    _finish(e, spec, state, unit, port)
    return e


def _apply_note(e: dict, n: dict) -> None:
    if n.get("status"):
        e["status"], e["status_source"] = n["status"], "annotation"
    if n.get("target"):
        e["target"] = {"path": n["target"], "origin": "annotation"}
    if n.get("kind"):
        e["kind"] = n["kind"]
    if n.get("label"):
        e["label"] = n["label"]
    if n.get("note"):
        e["notes"].append(n["note"])


def _finish(e: dict, spec: MapSpec, state: Path | None, unit, port: dict) -> None:
    """Fields that depend on the final status and target; called again after an annotation."""
    t = e["target"].get("path")
    if t and t.startswith("spec:"):
        # a row of the new repo's spec, as port/map.json names it: spec:commands:sign
        parts = t.split(":", 2)
        rows = port.get(parts[1], {}) if len(parts) == 3 else {}
        e["target"]["exists_in_new_repo"] = len(parts) == 3 and parts[2] in rows
        e["target"]["port_map"] = rows.get(parts[2]) if len(parts) == 3 else None
    else:
        e["target"]["exists_in_new_repo"] = bool(t) and (spec.target_root / t).exists()
    e["artifact"] = None
    if e["status"] == "generated" and unit is not None and state is not None:
        p = state / "out" / unit.out_rel
        e["artifact"] = {"path": os.path.relpath(p, spec.dir), "exists": p.exists()}


# --------------------------------------------------------------------------- #
# Read
# --------------------------------------------------------------------------- #

def check_map(doc: dict) -> list[str]:
    """Where the map contradicts the two repos or its own rules."""
    out = []
    for e in doc["entries"]:
        lg, tg, st = e["legacy"], e["target"], e["status"]
        who = f"{e['axis']}: {lg['path']}" + (f"::{lg['symbol']}" if lg.get("symbol") else "")
        if not lg["exists"]:
            out.append(f"{who}: not in the old repo {doc['source']['root']}")
        if st in NEEDS_TARGET:
            # only a declaration claims that something exists in the new repo; a generated
            # entry names where its file would land, which is not a claim about the repo
            if not tg.get("path"):
                out.append(f"{who}: declares '{st}' but names no target in the new repo")
            elif not tg.get("exists_in_new_repo"):
                where = ("the port map of the new repo has no such row" if tg["path"].startswith("spec:")
                         else f"the new repo {doc['target']['root']}")
                out.append(f"{who}: target '{tg['path']}' does not exist in {where}")
        if st == "skipped" and not e["notes"]:
            out.append(f"{who}: skipped without a note saying why")
        if st == "generated" and e["artifact"] and not e["artifact"]["exists"]:
            out.append(f"{who}: generated, but the artifact {e['artifact']['path']} is gone; re-run the unit")
    return out


def _where(e: dict) -> str:
    t = e["target"].get("path")
    return t if t and t != e["legacy"]["path"] else "(same path)" if t else "(no target)"


def _detail(e: dict) -> str:
    bits = []
    if e["legacy"].get("tests"):
        bits.append(f"tests={e['legacy']['tests']}")
    if e["status"] in ("generated", "stuck") and e["evidence"]["last"]:
        last = e["evidence"]["last"]
        gates = ",".join(g for g in last["gates"] if g != "generate")
        bits.append(f"label={last['label']} attempts={last['attempts']} gates={gates or '-'}")
        if last["failing"]:
            bits.append(f"failing={last['failing']['gate']}: {last['failing']['summary'][:70]}")
    if e["status"] == "stubbed" and e["target"].get("origin") == "annotation":
        bits.append("placeholder")
    for n in e["notes"]:
        bits.append(f"note: {n[:137]}..." if len(n) > 140 else f"note: {n}")
    return "  ".join(bits)


def render_map(doc: dict, only: str | None = None, show_all: bool = False) -> str:
    s = doc["summary"]
    lines = [f"migration map  {doc['source']['repo']}@{doc['source']['commit']} -> "
             f"{doc['target']['repo']}@{doc['target']['commit']}",
             "",
             "axis             " + " ".join(f"{x:>11}" for x in STATUSES) + "  entries   tests"]
    for name, a in s["by_axis"].items():
        lines.append(f"{name[:16]:16} " + " ".join(f"{a['by_status'][x]:>11}" for x in STATUSES)
                     + f"  {a['entries']:>7}   {a['tests'] if a['tests'] else '-':>5}")
    lines.append(f"{'total':16} " + " ".join(f"{s['by_status'][x]:>11}" for x in STATUSES) + f"  {s['entries']:>7}")
    lines += ["",
              "tests = test functions of the legacy file; for module-ports, of the test files "
              "that import the module (the recorded oracle)."]
    for name in s["by_axis"]:
        reasons: dict[str, int] = {}
        for e in doc["entries"]:
            if e["axis"] == name and e["status"] == "not-started" and e["legacy"].get("discovery"):
                r = e["legacy"]["discovery"]
                reasons[r] = reasons.get(r, 0) + 1
        for r, n in sorted(reasons.items(), key=lambda kv: -kv[1])[:3]:
            lines.append(f"  {name}: {n} not-started because: {r[:110]}")
    lines += ["", "status        meaning"]
    for st in STATUSES:
        lines.append(f"{st:13} {MEANING[st]}")
    wanted = [only] if only else [x for x in STATUSES if x != "not-started"] + (["not-started"] if show_all else [])
    for st in wanted:
        group = [e for e in doc["entries"] if e["status"] == st]
        if not group:
            continue
        lines += ["", f"{st} ({len(group)})"]
        for e in group:
            sym = f"::{e['legacy']['symbol']}" if e["legacy"].get("symbol") else ""
            lines.append(f"  {e['axis'][:14]:14} {e['legacy']['path']}{sym} -> {_where(e)}")
            d = _detail(e)
            if d:
                lines.append(f"  {'':14} {d}")
    return "\n".join(lines)


def write_map(doc: dict, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
