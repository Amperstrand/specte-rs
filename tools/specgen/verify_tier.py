#!/usr/bin/env python3
"""Verify a generated tier: both models at every step, then every executor.

  .venv/bin/python tools/specgen/verify_tier.py                   # generate a tier, then the ladder
  .venv/bin/python tools/specgen/verify_tier.py --stories spec/stories/generated.json   # a tier that exists
  .venv/bin/python tools/specgen/verify_tier.py --build-sim       # build specte-sim first
  .venv/bin/python tools/specgen/verify_tier.py --out build/specgen/verify-<commit>

The ladder; each step writes <out>/<step>.log:

  1. generate    tools/specgen/explore.py: the tier, and what the model shows after every step
  2. validate    tools/validate_spec.py with the tier
  3. compile     tools/compile_spec.py: the tier goes into rust/model/spec.json
  4. rust        the Rust model against every step: the expectations of the stories (a message
                 is the exact text) and whole snapshots against the Python model
  5. gen_robot   tools/gen_robot.py
  6. mutants     with --defects FILE: which seeded defects the committed stories and the tier
                 notice (tools/specgen/mutate.py); reported, not judged
                 coverage (tools/coverage.py) is taken before the tier and with it
  7. robot       the firmware-replayable stories on the spec model, rust_sim and the firmware
  8. restore     the tree is put back, whatever happened above

Exit status: 0 when the stories replay in the Python model and both Rust comparisons are clean;
1 when a step did not run; 2 when a story does not replay in the Python model or the models
disagree. What the firmware shows is reported and
not judged: a difference between the spec model and the firmware is a finding, not a broken tier.

The ladder refuses a tree in which the files it regenerates carry changes. rust_sim starts the
specte-sim binary cargo built last into its target directory, whoever built it: the report
names the binary and says whether a source of the model or the simulator is newer than it.
Run it in the background: the firmware step takes about 13 seconds per story.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = str(ROOT / ".venv" / "bin" / "python")
TIER = ROOT / "spec" / "stories" / "generated.json"
SUITE = "tests/robot/generated/generated.robot"
TRACKED = ["rust/model/spec.json", "tests/robot/nightly/recorded_edges.robot"]
REGENERATED = TRACKED + [SUITE]
STAGED = ["generated_divergences.rs", "snapshot_parity.rs"]
SELECTION = ["--include", "generated", "--exclude", "spec-only", "--exclude", "model-only"]
SOURCES = ["rust/model/src", "rust/sim/src", "rust/model/Cargo.toml", "rust/sim/Cargo.toml", "rust/Cargo.toml", "rust/Cargo.lock"]


def stamp() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S")


def run(name: str, cmd: list[str], out: Path, env: dict | None = None, cwd: Path = ROOT) -> int:
    log = out / f"{name}.log"
    t0 = time.time()
    print(f"[{stamp()}] {name}: {' '.join(cmd[:6])}{' …' if len(cmd) > 6 else ''}", flush=True)
    with open(log, "w") as f:
        rc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=env, cwd=str(cwd)).returncode
    print(f"[{stamp()}] {name}: rc={rc} in {time.time() - t0:.0f} s", flush=True)
    return rc


def coverage_of(log: Path) -> dict | None:
    """What tools/coverage.py --json printed; warnings may come before or after the summary."""
    text = log.read_text() if log.is_file() else ""
    start = text.find("{")
    if start < 0:
        return None
    try:
        summary, _ = json.JSONDecoder().raw_decode(text, start)
    except json.JSONDecodeError:
        return None
    return {k: summary.get(k) for k in ("transitions_fired", "transitions_total", "transitions_simulator_fired",
                                        "transitions_simulator_testable", "states_seen", "states_total")}


def coverage_line(c: dict | None) -> str:
    if not c:
        return "not run"
    return (f"{c['transitions_fired']} of {c['transitions_total']} transitions "
            f"({c['transitions_simulator_fired']} of {c['transitions_simulator_testable']} simulator-testable), "
            f"{c['states_seen']} of {c['states_total']} states")


def robot_cmd(target: str, outdir: Path) -> tuple[list[str], dict]:
    env = dict(os.environ)
    cmd = [str(ROOT / ".venv" / "bin" / "robot"), "--pythonpath", "python", "--log", "NONE",
           "--report", "NONE", "--outputdir", str(outdir)]
    if target != "spec":
        cmd += ["--variable", f"SPECTER_TARGET:{target}"]
    cmd += [*SELECTION, "tests/robot/generated/generated.robot"]
    if target != "spec":
        cmd = ["tools/netns-exec", *cmd]
    if target == "legacy_sim":
        env.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    return cmd, env


def robot_result(outdir: Path) -> dict:
    xml = outdir / "output.xml"
    if not xml.is_file():
        return {"tests": 0, "passed": 0, "failed": 0, "failures": [], "error": "no output.xml"}
    res = {"tests": 0, "passed": 0, "failed": 0, "failures": []}
    for t in ET.parse(xml).getroot().iter("test"):
        res["tests"] += 1
        if t.find("status").get("status") == "PASS":
            res["passed"] += 1
            continue
        res["failed"] += 1
        kw = next((k for k in t.iter("kw") if k.find("status").get("status") == "FAIL"), None)
        lines = [l.strip() for l in (t.find("status").text or "").splitlines() if l.strip()]
        res["failures"].append({
            "id": t.get("name"),
            "keyword": kw.get("name") if kw is not None else None,
            "args": " ".join((a.text or "").strip()[:70] for a in kw.iter("arg")) if kw is not None else "",
            "message": " | ".join(l[:160] for l in lines[:3]),
        })
    return res


def count(path: Path, pattern: str) -> list[int]:
    if not path.is_file():
        return []
    m = re.search(pattern, path.read_text())
    return [int(x) for x in m.groups()] if m else []


def sim_report(out: Path, build: bool) -> dict:
    sys.path.insert(0, str(ROOT / "python"))
    from specter_harness.rust_sim import sim_binary  # noqa: E402
    if build:
        heavy = ["heavy"] if subprocess.run(["which", "heavy"], capture_output=True).returncode == 0 else []
        rc = run("build-sim", [*heavy, "cargo", "build", "-q", "-p", "specte-sim"], out, cwd=ROOT / "rust")
        if rc != 0:
            return {"error": f"cargo build rc={rc}"}
    try:
        binary = sim_binary()
    except RuntimeError as e:
        return {"error": str(e)}
    newer = [str(p.relative_to(ROOT)) for s in SOURCES if (ROOT / s).exists()
             for p in ([ROOT / s] if (ROOT / s).is_file() else (ROOT / s).rglob("*.rs"))
             if p.stat().st_mtime > binary.stat().st_mtime]
    return {"binary": str(binary), "built": datetime.datetime.fromtimestamp(binary.stat().st_mtime, datetime.timezone.utc)
            .strftime("%Y-%m-%d %H:%M:%S UTC"), "sources_newer_than_the_binary": newer}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stories", help="verify this tier instead of generating one")
    ap.add_argument("--out", help="where the logs and the report go")
    ap.add_argument("--build-sim", action="store_true", help="build specte-sim before the ladder")
    ap.add_argument("--exact-buttons", action="store_true", help="generate stories that compare the whole button list")
    ap.add_argument("--defects", default="", help="seeded-defect definitions (seeded_defects.py): which mutants the stories kill")
    ap.add_argument("--skip", default="", help="steps to skip, comma separated: generate,robot-spec,robot-rust_sim,robot-legacy_sim")
    args = ap.parse_args()
    skip = {s.strip() for s in args.skip.split(",") if s.strip()}
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=str(ROOT)).stdout.strip()
    out = Path(args.out).resolve() if args.out else ROOT / "build" / "specgen" / f"verify-{commit}"
    out.mkdir(parents=True, exist_ok=True)
    started = stamp()

    dirty = subprocess.run(["git", "status", "--short", "--", *REGENERATED], capture_output=True, text=True, cwd=str(ROOT)).stdout.splitlines()
    if dirty or TIER.exists():
        print("the tree carries files the ladder regenerates; put them back first:\n  " + "\n  ".join(dirty + ([str(TIER.relative_to(ROOT))] if TIER.exists() else [])))
        return 1

    if args.stories and not Path(args.stories).is_file():
        print(f"--stories {args.stories}: no such file")
        return 1

    report: dict = {"commit": commit, "started": started, "out": str(out.relative_to(ROOT)), "steps": {}}
    ran = True

    def step(name: str, cmd: list[str], env: dict | None = None, cwd: Path = ROOT, needed: bool = True) -> int:
        t0 = time.time()
        rc = run(name, cmd, out, env=env, cwd=cwd)
        report["steps"][name] = {"rc": rc, "seconds": round(time.time() - t0), "log": str((out / f"{name}.log").relative_to(ROOT))}
        if rc != 0 and needed:
            nonlocal ran
            ran = False
        return rc

    try:
        report["sim"] = sim_report(out, args.build_sim)
        if "error" in report["sim"] and not {"robot-rust_sim"} <= skip:
            print(f"rust_sim cannot run: {report['sim']['error']}")
            skip.add("robot-rust_sim")

        if step("coverage-committed", [PY, "tools/coverage.py", "--json"], needed=False) == 0:
            report["coverage"] = {"committed": coverage_of(out / "coverage-committed.log")}
        if args.stories:
            src = Path(args.stories)
            TIER.parent.mkdir(parents=True, exist_ok=True)
            TIER.write_bytes(src.read_bytes())
        elif "generate" not in skip:
            extra = ["--exact-buttons"] if args.exact_buttons else []
            if step("generate", [PY, "tools/specgen/explore.py", "--cache", "build/specgen/explore-cache.json", "--stories", str(TIER),
                                 "--snapshots", "build/specgen/python-snapshots.jsonl", "--json", "build/specgen/explore.json", *extra]) != 0:
                raise RuntimeError("generate")
        else:
            raise RuntimeError("--skip generate needs --stories")
        stories = json.loads(TIER.read_text())["stories"]
        # what the stories compare is read from them, not from the flag: a file given by --stories may carry either
        exact = any("buttons_exact" in (st.get("expect") or {}) for s in stories for st in s["steps"])
        if exact and "robot-legacy_sim" not in skip:
            print("note: the firmware step is on with whole button lists: the firmware lists the keys of its keyboards "
                  "among the buttons, so no story passes there, and its row is no result (tools/specgen/README.md)", flush=True)
        report["tier"] = {"stories": len(stories), "steps": sum(len(s["steps"]) for s in stories),
                      "buttons": "whole list" if exact else "subset",
                          "firmware-replayable": sum(1 for s in stories if s["tags"] == ["generated"]),
                          "model-only": sum(1 for s in stories if "model-only" in s["tags"]),
                          "spec-only": sum(1 for s in stories if "spec-only" in s["tags"])}
        if args.stories:
            code = ("import json,sys;sys.path[:0]=['tools/specgen','tools','python'];import explore;"
                    "from specter_harness.spec import load_spec;"
                    "explore.write_snapshots('build/specgen/python-snapshots.jsonl',"
                    "explore.snapshot_traces(load_spec(),json.load(open(sys.argv[1]))['stories']))")
            step("snapshots", [PY, "-c", code, str(TIER)])

        step("validate", [PY, "tools/validate_spec.py"])
        step("compile", [PY, "tools/compile_spec.py"])
        for name in STAGED:
            (ROOT / "rust" / "model" / "tests" / name).write_bytes((ROOT / "tools" / "specgen" / "rust" / name).read_bytes())
        # the two tests write their results to shared places: what an earlier run left there must
        # not be read as this run's, so it goes before the step, and both tests run whatever the
        # first one does (--no-fail-fast)
        for name in ("rust-divergences.txt", "snapshot-parity.txt"):
            (ROOT / "build/specgen" / name).unlink(missing_ok=True)
        rc = step("rust", ["cargo", "test", "-q", "--offline", "--no-fail-fast", "--test", "generated_divergences", "--test", "snapshot_parity"],
                  cwd=ROOT / "rust" / "model", needed=False)
        for name in ("rust-divergences.txt", "snapshot-parity.txt"):
            if not (ROOT / "build/specgen" / name).is_file():
                print(f"{name} was not written: the Rust step exited {rc}")
                ran = False
        log = (out / "validate.log").read_text() if (out / "validate.log").is_file() else ""
        m = re.search(r"integrity errors: (\d+), stories failed: (\d+)/(\d+)", log)
        report["validate"] = dict(zip(["integrity_errors", "stories_failed", "stories"], m.groups())) if m else None
        if report["validate"] is None:
            ran = False
        elif int(report["validate"]["integrity_errors"]) or int(report["validate"]["stories_failed"]):
            ran = False
        report["rust"] = {
            "expectations": dict(zip(["stories", "steps", "refused", "differing"],
                                     count(ROOT / "build/specgen/rust-divergences.txt", r"(\d+) stories, (\d+) steps, (\d+) refused actions, (\d+) differing"))),
            "snapshots": dict(zip(["stories", "snapshots", "refused", "differing", "stories_differing"],
                                   count(ROOT / "build/specgen/snapshot-parity.txt", r"(\d+) stories, (\d+) snapshots, (\d+) refused actions, (\d+) differing fields in (\d+) stories"))),
            "by_field": (ROOT / "build/specgen/snapshot-parity.txt").read_text().splitlines()[1].strip() if (ROOT / "build/specgen/snapshot-parity.txt").is_file() else "",
            # the frames shown while a host request is open (a line the parity writes since 12-08)
            "during": dict(zip(["frames", "differing", "stories_differing"],
                               count(ROOT / "build/specgen/snapshot-parity.txt", r"during host requests: (\d+) frames, (\d+) differing fields in (\d+) stories"))),
        }
        for name in ("rust-divergences.txt", "snapshot-parity.txt", "python-snapshots.jsonl"):
            if (ROOT / "build/specgen" / name).is_file():
                (out / name).write_bytes((ROOT / "build/specgen" / name).read_bytes())
        step("gen_robot", [PY, "tools/gen_robot.py"])
        if args.defects:
            if step("mutate", [PY, "tools/specgen/mutate.py", "--defects", str(Path(args.defects).resolve()),
                               "--json", str(out / "mutation.json")]) == 0:
                rows = [x for x in json.loads((out / "mutation.json").read_text()) if x["id"] != "none"]
                applied = [x for x in rows if "tiers" in x]
                report["mutants"] = {"definitions": len(rows), "applied": len(applied),
                                     "killed": {t: sum(1 for x in applied if x["tiers"][t]["killed_by"]) for t in ("committed", "generated")}}
        if "coverage" in report and step("coverage-tier", [PY, "tools/coverage.py", "--json"], needed=False) == 0:
            report["coverage"]["tier"] = coverage_of(out / "coverage-tier.log")

        jobs = []
        for target in ("spec", "rust_sim", "legacy_sim"):
            if f"robot-{target}" in skip:
                continue
            cmd, env = robot_cmd(target, out / f"robot-{target}")
            log = open(out / f"robot-{target}.log", "w")
            print(f"[{stamp()}] robot-{target}: {len(cmd)} args …", flush=True)
            jobs.append((target, time.time(), subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=env, cwd=str(ROOT)), log))
        for target, t0, proc, log in jobs:
            rc = proc.wait()
            log.close()
            report["steps"][f"robot-{target}"] = {"rc": rc, "seconds": round(time.time() - t0), "log": f"robot-{target}.log"}
            report.setdefault("robot", {})[target] = robot_result(out / f"robot-{target}")
            print(f"[{stamp()}] robot-{target}: rc={rc} in {time.time() - t0:.0f} s", flush=True)
    except RuntimeError as e:
        print(f"step {e} did not run")
        ran = False
    finally:
        subprocess.run(["git", "checkout", "--", *TRACKED], cwd=str(ROOT), capture_output=True)
        for p in [TIER, ROOT / SUITE] + [ROOT / "rust" / "model" / "tests" / n for n in STAGED]:
            p.unlink(missing_ok=True)
        left = subprocess.run(["git", "status", "--short", "--", *REGENERATED], capture_output=True, text=True, cwd=str(ROOT)).stdout.split()
        if left or TIER.exists() or any((ROOT / "rust" / "model" / "tests" / n).exists() for n in STAGED):
            print("the tree was not put back completely: " + " ".join(left), file=sys.stderr)

    v, r = report.get("validate"), report.get("rust", {})
    e, sn = r.get("expectations", {}), r.get("snapshots", {})
    replay = v is not None and v["integrity_errors"] == "0" and v["stories_failed"] == "0"
    parity = e.get("refused") == 0 and e.get("differing") == 0 and sn.get("refused") == 0 and sn.get("differing") == 0 \
        and sn.get("during", {}).get("differing", 0) == 0
    if not ran:
        report["verdict"] = "a step did not run"
    elif not replay:
        report["verdict"] = "a story does not replay in the Python model"
    elif not parity:
        report["verdict"] = "the models disagree"
    else:
        report["verdict"] = "clean"
    report["finished"] = stamp()
    (out / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    (out / "report.md").write_text(markdown(report))
    print("\n" + markdown(report))
    print(f"report: {out / 'report.md'}")
    return {"clean": 0, "a step did not run": 1}.get(report["verdict"], 2)


def markdown(report: dict) -> str:
    tier, r, sim = report.get("tier", {}), report.get("rust", {}), report.get("sim", {})
    v = report.get("validate")
    replay = f"{v['integrity_errors']} integrity errors, {v['stories_failed']} of {v['stories']} stories failed" if v else "not run"
    lines = [f"# Generated tier on {report['commit']} ({report['started']} to {report.get('finished', '?')} UTC)", "",
             f"Tier: {tier.get('stories', '?')} stories, {tier.get('steps', '?')} steps, buttons as {tier.get('buttons', '?')}; {tier.get('firmware-replayable', '?')} replayable on the firmware, "
             f"{tier.get('model-only', '?')} model-only, {tier.get('spec-only', '?')} spec-only.", "",
             "| check | result |", "|---|---|",
             f"| Python model, every story replays | {replay} |",
             f"| Rust model, the stories' expectations | {r.get('expectations') or 'not run'} |",
             f"| Rust model, whole snapshots against the Python model | {r.get('snapshots') or 'not run'}; {r.get('by_field', '')}"
             + (f"; during host requests: {r['during']}" if r.get("during") else "") + " |"]
    c = report.get("coverage")
    if c:
        lines.append(f"| What the stories fire (`tools/coverage.py`) | committed stories: {coverage_line(c.get('committed'))}; "
                     f"with the tier: {coverage_line(c.get('tier'))} |")
    m = report.get("mutants")
    if m:
        lines.append(f"| Seeded defects killed ({m['applied']} of {m['definitions']} definitions apply) | "
                     f"committed stories {m['killed']['committed']}, generated tier {m['killed']['generated']} |")
    for target, res in report.get("robot", {}).items():
        lines.append(f"| Robot {target}, firmware-replayable stories | {res['passed']} of {res['tests']} passed |")
    if sim:
        lines += ["", f"simulator: {sim.get('binary', sim.get('error'))}, built {sim.get('built', '?')}"
                  + (f"; newer than the binary: {', '.join(sim['sources_newer_than_the_binary'])}" if sim.get("sources_newer_than_the_binary") else "")]
    lines += ["", f"Verdict: {report['verdict']}.", ""]
    for target, res in report.get("robot", {}).items():
        if res["failures"]:
            lines += [f"## Robot {target}: {len(res['failures'])} failed", "",
                      "| story | failing keyword | what |", "|---|---|---|"]
            lines += [f"| {f['id']} | {f['keyword']} | {f['message'][:150].replace('|', '\\|')} |" for f in res["failures"]]
            lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
