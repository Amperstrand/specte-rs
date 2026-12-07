#!/usr/bin/env python3
"""Collect the IMP-020 evidence from scratch into the experiment folder.

  python3 collect_evidence.py <scratch dir> <worktree> <artifacts dir>
"""
import json
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

scratch, wt, out = (Path(a) for a in sys.argv[1:4])
out.mkdir(parents=True, exist_ok=True)


def sh(*args: str, cwd: Path, check: bool = True) -> str:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=check).stdout


def robot_results(xml: Path) -> list[dict]:
    rows = []
    for tc in ET.parse(xml).iter("test"):
        st = tc.find("status")
        rows.append({"name": tc.get("name"), "status": st.get("status"), "message": " ".join((st.text or "").split())})
    return rows


# 1. the change itself: tracked files, then the two new files (index untouched)
patch = sh("git", "diff", cwd=wt)
for rel in ("spec/stories/divergences_v1.json", "tests/robot/generated/divergences_v1.robot"):
    r = subprocess.run(["git", "diff", "--no-index", "--", "/dev/null", rel], cwd=wt, capture_output=True, text=True)
    if r.returncode not in (0, 1):
        raise SystemExit(r.stderr)
    patch += r.stdout
(out / "imp-020.patch").write_text(patch)
print("imp-020.patch", len(patch.splitlines()), "lines;", "applies cleanly:", end=" ")
chk = subprocess.run(["git", "apply", "--check", "--reverse", str(out / "imp-020.patch")], cwd=wt, capture_output=True, text=True)
print(chk.returncode == 0, "" if chk.returncode == 0 else chk.stderr[:200])

# 2. the gate tier on the three executors
gate = {"note": "The gate's Robot step run by hand from the worktree on 2026-12-06 (gate.sh itself was not run, "
                "build/gate.log was not written, port/map.json was not regenerated). tests/robot/generated: "
                "divergences_v1 6, legacy_v1 17, recorded 38 stories.",
        "spec": {"binary": "spec model (python/specter_harness)", "seconds": 2, "results": robot_results(scratch / "gateout-spec/output.xml")},
        "rust_sim": {"binary": "specte-sim built from the worktree with CARGO_TARGET_DIR in scratch, named by SPECTER_RUST_SIM "
                               "(an earlier run without it took a binary of another lane from the shared /root/.cargo-target and showed the old behaviour)",
                     "seconds": 5, "results": robot_results(scratch / "gateout-rust/output.xml")},
        "legacy_sim": {"binary": "legacy simulator, /root/src/specter-diy at 8eab8c3", "seconds": 78,
                       "results": robot_results(scratch / "gateout-legacy/output.xml")}}
for k in ("spec", "rust_sim", "legacy_sim"):
    rs = gate[k]["results"]
    gate[k]["passed"] = sum(r["status"] == "PASS" for r in rs)
    gate[k]["failed"] = sum(r["status"] != "PASS" for r in rs)
    gate[k]["results"] = [r for r in rs if r["status"] != "PASS"] or "all passed"
(out / "imp-020-gate-tier.json").write_text(json.dumps(gate, indent=1, ensure_ascii=False) + "\n")
print("imp-020-gate-tier.json", {k: (gate[k]["passed"], gate[k]["failed"]) for k in ("spec", "rust_sim", "legacy_sim")})

# 3. the firmware's own traces of the six new stories
traces = {}
for f in sorted((scratch / "gateout-legacy/traces/legacy_sim").glob("divergence.*.json")):
    traces[f.stem] = json.loads(f.read_text())
(out / "imp-020-story-traces-firmware.json").write_text(json.dumps(traces, indent=1, ensure_ascii=False) + "\n")
print("imp-020-story-traces-firmware.json", len(traces), "stories")

# 4. the probe rounds: what the firmware said, and what the model said where it was asked
rounds = [
    ("round 1", "firmware and spec model; steps without expectations on every step", "probe-out-legacy/output.xml", "probe-out-spec/output.xml"),
    ("round 2", "firmware; first item, same network, storage menu, next twice, Save key", "probe2-out-legacy/output.xml", None),
    ("round 3", "firmware; expectation on every step", "probe3-out-legacy/output.xml", None),
    ("round 4", "firmware; the saved file is chosen", "probe4-out-legacy/output.xml", None),
    ("final", "firmware and spec model; the final spec; expectation on every step", "probe-final-out-legacy/output.xml", None),
]
doc = {"note": "A probe is a temporary Robot suite written for one question and generated into scratch with the "
               "generator's renderer (imp-020-make_probes.py). The model column of the final round is the output of "
               "imp-020-run_probes_in_model.py, in which a click on a saved file is the model's select action."}
for name, what, fw, model in rounds:
    doc[name] = {"what": what, "firmware": robot_results(scratch / fw)}
    if model:
        doc[name]["spec model"] = robot_results(scratch / model)
final_model = sh(".venv/bin/python", "-B", str(scratch / "run_probes_in_model.py"), "final", cwd=wt)
doc["final"]["spec model (final spec)"] = [
    {"name": line.split()[0], "status": line.split()[1], "message": ""} for line in final_model.splitlines() if line.startswith("probe.")]
for line in final_model.splitlines():
    if line.startswith("   ") and doc["final"]["spec model (final spec)"]:
        doc["final"]["spec model (final spec)"][-1]["message"] += line.strip() + " "
(out / "imp-020-probe-rounds.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
(out / "imp-020-probes.robot").write_text((scratch / "probe-final/zz_probe.robot").read_text())
print("imp-020-probe-rounds.json:", {n: sum(r["status"] == "PASS" for r in doc[n]["firmware"]) for n, *_ in rounds})

# 5. the scripts, with imports that do not depend on the scratch path
probes = (scratch / "make_probes.py").read_text()
(out / "imp-020-make_probes.py").write_text(probes)
runner = (scratch / "run_probes_in_model.py").read_text().replace(
    'sys.path.insert(0, "/tmp/opencode/specte-imp020")\n', 'sys.path.insert(0, str(Path(__file__).resolve().parent))\n')
runner = runner.replace("make_probes.py", "imp-020-make_probes.py").replace("import sys\n", "import sys\nfrom pathlib import Path\n", 1)
(out / "imp-020-run_probes_in_model.py").write_text(runner)
(out / "imp-020-trace-story.py").write_text((scratch / "trace_story.py").read_text())
print("scripts copied;", time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()))
