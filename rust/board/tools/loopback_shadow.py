#!/usr/bin/env python3
"""Every story file on the device of the loopback, beside the gate's own verdicts.

    .venv/bin/python rust/board/tools/loopback_shadow.py \\
        --loopback <built loopback binary> \\
        --sd <raw FAT card image> \\
        --gate-dir build \\
        --out build/loopback-shadow

Runs every story file under spec/stories/ on the loopback with the real wallet, a card in
every device and `--pacing events`, in shards (reusing `loopback_shard.py`), reads the gate's
verdicts from `build/robot-{spec,legacy}/output.xml`, the two Robot executors of the gate (the
spec model and the legacy simulator), or `--port-map port/map.json` when `--port-map` is given,
prints a line that names the executors it compared with, the file-by-file table and any failures
or disagreements, and writes `result.json` under `--out`. The gate runs no leg of rust_sim since
2026-12-13: a `robot-rust/output.xml` an earlier gate left there is read no further.

Two flags are for a tier that no gate judged (the ladder of tools/specgen/verify_tier.py):
`--only ID ...` runs those stories of the files alone, and `--no-gate` runs them with no verdicts
of the gate beside them: `result.json` is written with no gate (`"gate": null` for every story)
and the exit status is 1 when a story failed or was not judged, 0 otherwise.

Exit codes:
  0  every story passes on the loopback and agrees with the gate
  1  a story fails on the loopback (`; failed: <story>: <reason>`)
  2  the verdicts disagree (`; differs: <story>: gate <pass|fail> on <executors>, loopback <pass|fail>`)
  3  not a run (nothing to compare with, a loopback missing, a card missing): nothing written
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))

import loopback_shard as ls  # noqa: E402
import sdcard  # noqa: E402

STORY_FILES = (
    "recorded.json",
    "recorded_edges.json",
    "wallet_types_v1.json",
    "ways_back_v1.json",
    "legacy_v1.json",
    "divergences_v1.json",
    "qr_payloads_v1.json",
    "research.json",
    "sd_host_v1.json",
)
EXECUTORS = (("spec", "spec"), ("legacy", "legacy_sim"))


def compared_with() -> str:
    """The executors of the gate the loopback is compared with, by name and by their output."""
    return ", ".join(name for _, name in EXECUTORS)


def missing_outputs(gate_dir: Path) -> list[str]:
    """The outputs of the two Robot executors of the gate that are not under `gate_dir`."""
    return [f"robot-{folder}/output.xml" for folder, _ in EXECUTORS
            if not (gate_dir / f"robot-{folder}" / "output.xml").is_file()]
DEFAULT_SPEC = "fa39eb7f9787c59a2a7f47e7970b2f281be606cd"


def read_gate_verdicts(gate_dir: Path) -> dict[str, dict[str, str]] | None:
    """Read per-story verdicts from `gate_dir/robot-{spec,legacy}/output.xml`. None when one of
    the two is missing: the gate did not run, and there is nothing to compare with."""
    per: dict[str, dict[str, str]] = {}
    for folder, name in EXECUTORS:
        xml_path = gate_dir / f"robot-{folder}" / "output.xml"
        if not xml_path.is_file():
            return None
        root = ET.parse(xml_path).getroot()
        for test in root.iter("test"):
            sid = test.get("name")
            st = test.find("status")
            if not sid or st is None:
                continue
            raw = (st.get("status") or "").upper()
            verdict = {"PASS": "pass", "FAIL": "fail", "SKIP": "skip"}.get(raw, raw.lower())
            per.setdefault(sid, {})[name] = verdict
    return per


def read_port_map_verdicts(port_map: Path) -> tuple[dict[str, dict[str, str]], dict] | None:
    """Read proven stories from a committed `port/map.json`, when `--port-map` is given: a story
    is proven there when it passed on the spec model, on the loopback and on the legacy simulator,
    so its pass is said here of the two Robot executors the tool compares with."""
    if not port_map.is_file():
        return None
    data = json.loads(port_map.read_text(encoding="utf-8"))
    proven: set[str] = set()
    for section in ("states", "transitions", "menus", "commands"):
        entries = data.get(section)
        if isinstance(entries, dict):
            for entry in entries.values():
                if isinstance(entry, dict):
                    for sid in entry.get("tests") or ():
                        proven.add(str(sid))
    exec_names = [name for _, name in EXECUTORS]
    per = {sid: {name: "pass" for name in exec_names} for sid in sorted(proven)}
    meta = {
        "source": "port_map",
        "path": str(port_map),
        "gate_run": data.get("evidence", {}).get("gate_run"),
        "proven_stories": len(per),
    }
    return per, meta


def loopback_verdict(entry: dict | None) -> tuple[str, str]:
    """Return `(status, reason)` for one story entry from `run_stories.py`."""
    if not isinstance(entry, dict):
        return "not_judged", "missing from shard summary"
    ok = entry.get("ok")
    if ok is True:
        return "pass", ""
    if ok == "skip":
        reason = entry.get("reason") or "skipped"
        step = entry.get("skipped_at")
        return "skip", f"step {step} {reason}" if step is not None else str(reason)
    if ok is False:
        errors = entry.get("errors") or ["failed"]
        step = entry.get("failed_step")
        action = entry.get("action") or ""
        prefix = f"step {step} {action}: ".strip() + " " if step is not None else ""
        return "fail", f"{prefix}{errors[0]}".strip()
    return "not_judged", str(entry.get("error") or "not judged")


def gate_overall(exec_verdicts: dict[str, str]) -> tuple[str, list[str]]:
    """Collapse per-executor gate verdicts into `(status, executors)`."""
    failed = sorted(name for name, status in exec_verdicts.items() if status == "fail")
    if failed:
        return "fail", failed
    passed = sorted(name for name, status in exec_verdicts.items() if status == "pass")
    if passed and len(passed) == len(exec_verdicts):
        return "pass", passed
    skipped = sorted(name for name, status in exec_verdicts.items() if status == "skip")
    if skipped:
        return "skip", skipped
    return "unknown", sorted(exec_verdicts)


def compare(
    files_runs: list[dict],
    gate_verdicts: dict[str, dict[str, str]],
) -> dict:
    """Compare loopback results against gate verdicts; return structured summary and exit code."""
    failures: list[dict] = []
    disagreements: list[dict] = []
    rows: list[dict] = []
    stories_out: dict[str, dict] = {}

    for run in files_runs:
        file_name = run["file"]
        ids = run["ids"]
        judged = run["judged"]
        lb_stories = judged.get("stories", {})
        counts = {"pass": 0, "skip": 0, "fail": 0, "not_judged": 0}
        gate_counts = {"in_gate": 0, "pass": 0, "fail": 0, "skip": 0, "agree": 0, "differ": 0}

        for sid in ids:
            lb_status, lb_reason = loopback_verdict(lb_stories.get(sid))
            counts[lb_status] = counts.get(lb_status, 0) + 1
            if lb_status in ("fail", "not_judged"):
                failures.append({
                    "story": sid,
                    "file": file_name,
                    "status": lb_status,
                    "reason": lb_reason,
                    "line": f"; failed: {sid}: {lb_reason}",
                })

            g_execs = gate_verdicts.get(sid)
            g_status = None
            g_who: list[str] = []
            agrees = None
            if g_execs is not None:
                gate_counts["in_gate"] += 1
                g_status, g_who = gate_overall(g_execs)
                if g_status in gate_counts:
                    gate_counts[g_status] += 1
                agrees = (lb_status == g_status)
                if agrees:
                    gate_counts["agree"] += 1
                else:
                    gate_counts["differ"] += 1
                    line = f"; differs: {sid}: gate {g_status} on {', '.join(g_who)}, loopback {lb_status}"
                    disagreements.append({
                        "story": sid,
                        "file": file_name,
                        "gate": g_status,
                        "gate_executors": g_who,
                        "gate_detail": g_execs,
                        "loopback": lb_status,
                        "loopback_reason": lb_reason,
                        "line": line,
                    })

            stories_out[sid] = {
                "file": file_name,
                "loopback": lb_status,
                "loopback_reason": lb_reason,
                "gate": g_status,
                "gate_executors": g_who,
                "agrees": agrees,
            }

        rows.append({
            "file": file_name,
            "stories": len(ids),
            "loopback": counts,
            "gate": gate_counts,
            "seconds": round(run["seconds"], 2),
            "pacing": judged.get("pacing", []),
            "shard_codes": run["codes"],
        })

    if failures:
        exit_code = 1
    elif disagreements:
        exit_code = 2
    else:
        exit_code = 0

    return {
        "files": rows,
        "stories": stories_out,
        "failures": failures,
        "disagreements": disagreements,
        "exit_code": exit_code,
    }


def format_table(result: dict) -> str:
    """Format the file-by-file comparison table."""
    header = (
        f"{'file':<24} {'stories':>7}  {'lb_pass':>7} {'lb_skip':>7} {'lb_fail':>7}  "
        f"{'gate_in':>7} {'g_pass':>6} {'g_fail':>6} {'differ':>6}  {'secs':>6}"
    )
    lines = [header, "-" * len(header)]
    tot = {"stories": 0, "pass": 0, "skip": 0, "fail": 0, "in_gate": 0, "g_pass": 0, "g_fail": 0, "differ": 0, "secs": 0.0}
    for row in result["files"]:
        lb = row["loopback"]
        g = row["gate"]
        lb_fail = lb["fail"] + lb.get("not_judged", 0)
        lines.append(
            f"{row['file']:<24} {row['stories']:>7}  {lb['pass']:>7} {lb['skip']:>7} {lb_fail:>7}  "
            f"{g['in_gate']:>7} {g['pass']:>6} {g['fail']:>6} {g['differ']:>6}  {row['seconds']:>6.1f}"
        )
        tot["stories"] += row["stories"]
        tot["pass"] += lb["pass"]
        tot["skip"] += lb["skip"]
        tot["fail"] += lb_fail
        tot["in_gate"] += g["in_gate"]
        tot["g_pass"] += g["pass"]
        tot["g_fail"] += g["fail"]
        tot["differ"] += g["differ"]
        tot["secs"] += row["seconds"]
    lines.append("-" * len(header))
    lines.append(
        f"{'TOTAL':<24} {tot['stories']:>7}  {tot['pass']:>7} {tot['skip']:>7} {tot['fail']:>7}  "
        f"{tot['in_gate']:>7} {tot['g_pass']:>6} {tot['g_fail']:>6} {tot['differ']:>6}  {tot['secs']:>6.1f}"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="every story file on the loopback, beside the gate's verdicts")
    parser.add_argument("--loopback", type=Path, required=True, help="the loopback example built for the host")
    parser.add_argument("--sd", type=Path, required=True, help="raw FAT card image (sdcard.py make); every device gets a copy")
    parser.add_argument("--spec", default=DEFAULT_SPEC, help="the legacy commit the stories were recorded against")
    parser.add_argument("--gate-dir", type=Path,
                        help="directory containing robot-{spec,legacy}/output.xml, the two Robot executors of the gate (default: build)")
    parser.add_argument("--port-map", type=Path, help="instead of a gate directory: read proven stories from a committed port/map.json")
    parser.add_argument("--no-gate", action="store_true",
                        help="run the stories with no verdicts of the gate beside them (a tier that no gate judged): "
                             "result.json is written with no gate; exit 1 when a story failed or was not judged, else 0")
    parser.add_argument("--stories", type=Path, nargs="+", help="story files to run (default: all spec/stories/*.json)")
    parser.add_argument("--only", nargs="+", metavar="ID",
                        help="run only these stories of the files (default: every story of each file)")
    parser.add_argument("--shards", type=int, default=4, help="how many loopbacks at once")
    parser.add_argument("--base-port", type=int, default=7251, help="the first port tried for a console")
    parser.add_argument("--pacing", choices=("quiet", "events"), default="events", help="story tool pacing")
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "loopback-shadow", help="output directory")
    args = parser.parse_args(argv)

    # Pre-run checks: exit 3 and write nothing if anything required is missing.
    if not args.loopback.is_file():
        print(f"not a run: loopback missing: {args.loopback}", file=sys.stderr)
        return 3
    if not args.sd.is_file() or not sdcard.is_volume(args.sd):
        print(f"not a run: card image missing or not a FAT volume: {args.sd}", file=sys.stderr)
        return 3

    if args.no_gate and (args.gate_dir is not None or args.port_map is not None):
        parser.error("--no-gate goes with neither --gate-dir nor --port-map")
    gate_dir = args.gate_dir if args.gate_dir is not None else ROOT / "build"
    if args.port_map is not None:
        loaded = read_port_map_verdicts(args.port_map)
        if loaded is None:
            print(f"not a run: port map missing: {args.port_map}", file=sys.stderr)
            return 3
        gate_verdicts, gate_meta = loaded
        said = f"compared with: {compared_with()} (the proven stories of {args.port_map})"
    elif args.no_gate:
        gate_verdicts, gate_meta = {}, {"source": "none", "stories": 0}
        said = "compared with: none (--no-gate)"
    else:
        missing = missing_outputs(gate_dir)
        if missing:
            print(f"not a run: gate output.xml missing under {gate_dir} ({', '.join(missing)}): "
                  f"the gate did not run on {compared_with()}", file=sys.stderr)
            return 3
        gate_verdicts = read_gate_verdicts(gate_dir)
        gate_meta = {"source": "robot_xml", "gate_dir": str(gate_dir), "stories": len(gate_verdicts),
                     "executors": [name for _, name in EXECUTORS]}
        said = (f"compared with: {compared_with()} "
                f"({', '.join(f'robot-{folder}/output.xml' for folder, _ in EXECUTORS)} under {gate_dir})")

    if args.stories:
        story_paths = list(args.stories)
    else:
        story_paths = [ROOT / "spec" / "stories" / name for name in STORY_FILES]

    missing_files = [p for p in story_paths if not p.is_file()]
    if missing_files:
        print(f"not a run: story file missing: {missing_files[0]}", file=sys.stderr)
        return 3

    chosen = set(args.only or ())
    if chosen:
        unknown = sorted(chosen - {sid for p in story_paths for sid in ls.story_ids(p)})
        if unknown:
            print(f"not a run: --only names stories that are in none of the files: {' '.join(unknown)}", file=sys.stderr)
            return 3

    began = time.time()
    files_runs: list[dict] = []
    for path in story_paths:
        ids = ls.story_ids(path)
        if chosen:
            ids = [sid for sid in ids if sid in chosen]
        suite_out = args.out / "shards" / path.stem
        judged, took, codes = ls.run_suite(
            args.loopback, path.stem, args.spec, ids, args.shards, True,
            suite_out, args.base_port, None, args.pacing, sd=args.sd, stories=path,
        )
        files_runs.append({
            "file": path.name,
            "path": str(path),
            "ids": ids,
            "judged": judged,
            "seconds": took,
            "codes": codes,
        })

    result = compare(files_runs, gate_verdicts)
    result["total_seconds"] = round(time.time() - began, 2)
    result["gate_source"] = gate_meta
    result["pacing"] = args.pacing
    result["shards"] = args.shards
    result["sd"] = str(args.sd)
    result["compared_with"] = [] if args.no_gate else [name for _, name in EXECUTORS]

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    print(said, flush=True)
    print(format_table(result), flush=True)
    for item in result["failures"]:
        print(item["line"], flush=True)
    for item in result["disagreements"]:
        print(item["line"], flush=True)
    print(f"total {result['total_seconds']:.1f} s, exit {result['exit_code']}", flush=True)
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
